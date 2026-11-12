from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest, SessionState, SessionStatus, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, discover_clue, ending_card
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _source
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload


TITLE = "实地确认 <失踪者获救>"
NOTE = "仅在失踪者已经到达安全处时确认 <不可公开的依据>"
RESULT_TEXT = "两名调查员一起将失踪者扶上了安全的站台。"


def payload() -> dict[str, Any]:
    data = draft_payload()
    data["scenes"][1]["entry_policy"] = "open"
    data["keeper_outcomes"] = [
        {"key": 3, "title": TITLE, "scene": 2, "keeper_note": NOTE},
        {"key": 7, "title": "核实现场信号", "scene": 2, "keeper_note": "两处观察记录一致。"},
    ]
    data["endings"][0]["required_outcomes"] = [3, 7]
    data["endings"].append({"key": 2, "title": "撤离", "outcome": "abandoned", "epilogue": "大家一起先撤回去。"})
    return data


def start(client: TestClient, count: int = 4) -> SessionState:
    authored = ScenarioAuthoringDraft.model_validate(payload())
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(authored))
    assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = state(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text
    return state(client, sid)


def record(client: TestClient, current: SessionState, index: int = 0, **changes: Any) -> Response:
    return client.post(f"/sessions/{current.session_id}/keeper/narration", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "narration_text": RESULT_TEXT, "narration_confirmed": True, "visibility_scope": "shared_subset",
        "recipient_actor_ids": ["investigator-2", "investigator-4"],
        "confirmed_beat_id": current.scenario.conclusions[0].required_completed_beat_ids[index],
        "beat_outcome_confirmed": True, **changes,
    })


@pytest.mark.parametrize("refs", [[1], [3, 3], ["3"], [True], [33]])
def test_unknown_duplicate_and_noninteger_outcome_references_are_rejected(refs: list[object]) -> None:
    data = payload()
    data["endings"][0]["required_outcomes"] = refs
    with pytest.raises(ValidationError, match="required_outcomes|必要重大结果"):
        ScenarioAuthoringDraft.model_validate(data)


def test_import_preview_workcopy_and_export_keep_outcome_requirements(client: TestClient) -> None:
    data = payload()
    authored = ScenarioAuthoringDraft.model_validate(data)
    assert parse_draft(draft_form_values(authored) | {"ending_1_required_outcomes": "3、7"}) == authored
    data["keeper_outcomes"][0]["scene"] = 9
    with pytest.raises(ValidationError, match="未填写的场景"):
        ScenarioAuthoringDraft.model_validate(data)
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("result.json", authored.model_dump_json().encode(), "application/json")})
    assert imported.status_code == 200
    assert "必要重大结果（须由 Keeper 确认）" in imported.text
    assert "实地确认 &lt;失踪者获救&gt;" in imported.text
    assert "仅在失踪者已经到达安全处时确认 &lt;不可公开的依据&gt;" in imported.text
    values = EditorForm(imported.text).values
    saved = client.post("/app/scenarios/workcopies/save", data=values)
    assert saved.status_code == 200
    assert parse_draft(EditorForm(saved.text).values) == authored
    assert not client.app.state.session_service.repository.list_sessions()
    current = start(client)
    export = client.get(f"/app/sessions/{current.session_id}/keeper/module/export")
    assert export.status_code == 200 and export.json() == authored.model_dump(mode="json")
    assert "keeper_confirmed_beat_id" not in export.text
    assert "keeper_outcomes" not in ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump_json()


def test_four_investigators_confirm_only_on_site_and_require_explicit_ending(client: TestClient) -> None:
    sid = start(client).session_id
    discover_clue(client, sid)
    before = state(client, sid)
    assert before.progress_state.current_beat is None
    assert 'href="#keeper-beat-outcomes"' in ending_card(client, before)
    assert "该场景没有在场调查员" in client.get(f"/app/sessions/{sid}/keeper").text
    assert conclude(client, before).status_code == 400
    assert record(client, before).status_code == 400
    assert state(client, sid) == before
    move(client, before, "investigator-2", 1)
    move(client, state(client, sid), "investigator-4", 1)
    _submit(client, sid, "investigator-1", "我留在开场地点核对今天的记录。")
    unrelated = state(client, sid)
    offsite = _source(client, sid, "investigator-1")
    rejected = record(client, unrelated, visibility_scope="public", recipient_actor_ids=[],
                      audience_expansion_confirmed=True, source_player_action_ids=[offsite])
    assert rejected.status_code == 400 and "只能关联指定场景" in rejected.text
    assert state(client, sid) == unrelated
    ordinary = record(client, unrelated, recipient_actor_ids=["investigator-1", "investigator-3"],
                      source_player_action_ids=[offsite], confirmed_beat_id=None, beat_outcome_confirmed=False,
                      narration_text="整理完开场的记录，但没有确认任何现场结果。")
    assert ordinary.status_code == 201, ordinary.text
    after_ordinary = state(client, sid)
    assert conclude(client, after_ordinary).status_code == 400

    _submit(client, sid, "investigator-2", "我确认失踪者能站稳，再和同伴一起扶他上站台。")
    pending = state(client, sid)
    assert pending.current_scene.scene_id != pending.scenario.scenes[1].scene_id
    source = _source(client, sid, "investigator-2")
    for invalid in (
        {"recipient_actor_ids": ["investigator-1", "investigator-2"]},
        {"beat_outcome_confirmed": False},
        {"visibility_scope": "public", "recipient_actor_ids": []},
    ):
        assert record(client, pending, source_player_action_ids=[source], **invalid).status_code in (400, 422)
        assert state(client, sid) == pending
    first = record(client, pending, source_player_action_ids=[source])
    assert first.status_code == 201, first.text
    one_done = state(client, sid)
    assert one_done.status == SessionStatus.ACTIVE
    assert not assess_scenario_conclusion(one_done, one_done.scenario.conclusions[0]).eligible
    assert record(client, one_done).status_code == 409
    assert record(client, pending, 1).status_code == 409
    result = client.post(f"/app/sessions/{sid}/keeper/narration", data={
        "operator_id": one_done.keeper_id, "expected_state_version": one_done.state_version,
        "narration_text": "两边的信号都已经核实。", "narration_confirmed": "true", "visibility_scope": "shared_subset",
        "narration_recipient__investigator-2": "true", "narration_recipient__investigator-4": "true",
        "confirmed_beat_id": one_done.scenario.conclusions[0].required_completed_beat_ids[1],
        "beat_outcome_confirmed": "true",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text[:500]
    ready = state(client, sid)
    assert ready.scenario_resolution is None and ready.status == SessionStatus.ACTIVE
    assert "条件已满足" in ending_card(client, ready)
    assert ready.character_states == one_done.character_states
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == ready
        for i in range(1, 5):
            actor = f"investigator-{i}"
            view = resumed.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
            for rendered in (view.model_dump_json(), resumed.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
                assert (RESULT_TEXT in rendered) == (i in {2, 4})
                assert all(text not in rendered for text in (TITLE, "不可公开的依据",
                    *ready.scenario.conclusions[0].required_completed_beat_ids, "keeper_confirmed_beat_id"))
        result = conclude(resumed, ready)
        assert result.status_code == 201, result.text
        assert state(resumed, sid).scenario_resolution.eligibility_met


def test_rollback_relocks_an_outcome_without_clock_and_allows_withdrawal(client: TestClient) -> None:
    initial = start(client, count=1)
    sid = initial.session_id
    move(client, initial, "investigator-1", 1)
    before = state(client, sid)
    assert not before.canonical_state.world_time_state.clock_configured
    response = record(client, before, visibility_scope="public", recipient_actor_ids=[])
    assert response.status_code == 201, response.text
    assert before.scenario.conclusions[0].required_completed_beat_ids[0] in state(client, sid).progress_state.completed_beats
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    restored = state(client, sid)
    assert assess_scenario_conclusion(restored, restored.scenario.conclusions[0]).missing_keeper_confirmed_beat_ids == tuple(
        before.scenario.conclusions[0].required_completed_beat_ids
    )
    assert conclude(client, restored, 1).status_code == 201
    assert state(client, sid).scenario_resolution.eligibility_met


def test_sharing_confirmed_result_beyond_witnesses_requires_explicit_consent(client: TestClient) -> None:
    initial = start(client, count=2)
    move(client, initial, "investigator-2", 1)
    before = state(client, initial.session_id)
    public = {"visibility_scope": "public", "recipient_actor_ids": []}
    response = record(client, before, **public)
    assert response.status_code == 400 and "接收范围超出结果发生地点" in response.text
    assert state(client, initial.session_id) == before
    response = record(client, before, **public, audience_expansion_confirmed=True)
    assert response.status_code == 201, response.text
    after = state(client, initial.session_id)
    assert after.authoritative_actions[-1].structured_action["audience_expansion_confirmed"] is True
    view = client.app.state.session_service.get_session_view(
        initial.session_id, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()
    assert RESULT_TEXT in view and TITLE not in view and NOTE not in view


def test_authored_outcome_leaves_another_scene_pending_but_ending_does_not(client: TestClient) -> None:
    sid = start(client).session_id
    discover_clue(client, sid)
    move(client, state(client, sid), "investigator-2", 1)
    move(client, state(client, sid), "investigator-4", 1)
    _submit(client, sid, "investigator-1", "我留在调度室，继续等待记录员回话。")
    _submit(client, sid, "investigator-2", "我在站台确认失踪者已经脱离危险。")
    _submit(client, sid, "investigator-4", "我在同一站台核对受困者是否需要搀扶。")
    pending = state(client, sid)
    remote = _source(client, sid, "investigator-1")
    local = _source(client, sid, "investigator-2")
    other_local = _source(client, sid, "investigator-4")
    assert pending.current_scene.scene_id != pending.scenario.scenes[1].scene_id

    blocked = record(client, pending, source_player_action_ids=[local])
    assert blocked.status_code == 409 and "本场景还有未裁定" in blocked.text
    crossed = record(client, pending, visibility_scope="public", recipient_actor_ids=[],
                     audience_expansion_confirmed=True, source_player_action_ids=[local, other_local, remote])
    assert crossed.status_code == 400 and "只能关联指定场景" in crossed.text
    assert state(client, sid) == pending

    page = client.get(f"/app/sessions/{sid}/keeper").text
    narration_form = page.split(f'action="/app/sessions/{sid}/keeper/narration"', 1)[1].split("</form>", 1)[0]
    for action_id, scene in ((remote, pending.scenario.scenes[0]), (local, pending.scenario.scenes[1])):
        checkbox = narration_form.split(f'name="resolve_player_action__{action_id}"', 1)[1].split("</label>", 1)[0]
        assert f"所在地点：{scene.title}" in checkbox
    assert "本场景 2 条待裁定声明" in narration_form

    result = record(client, pending, source_player_action_ids=[local, other_local])
    assert result.status_code == 201, result.text
    one_done = state(client, sid)
    assert inspect_player_turn(one_done).source_action_ids == (remote,)
    assert record(client, pending, 1).status_code == 409
    assert record(client, one_done, 1, narration_text="现场的信号已经核实。").status_code == 201
    ready = state(client, sid)
    assert inspect_player_turn(ready).source_action_ids == (remote,)
    assert assess_scenario_conclusion(ready, ready.scenario.conclusions[0]).eligible
    premature = conclude(client, ready)
    assert premature.status_code == 409 and "unresolved_player_turn" in premature.text
    assert state(client, sid) == ready

    for i in range(1, 5):
        actor = f"investigator-{i}"
        recap = client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text
        assert (RESULT_TEXT in recap) is (i in {2, 4})
        assert TITLE not in recap and NOTE not in recap

    ordinary = record(client, ready, recipient_actor_ids=["investigator-1", "investigator-3"],
                      source_player_action_ids=[remote], confirmed_beat_id=None, beat_outcome_confirmed=False,
                      narration_text="调度室终于核对清楚了记录。")
    assert ordinary.status_code == 201, ordinary.text
    assert conclude(client, state(client, sid)).status_code == 201


def test_authored_outcome_does_not_bypass_an_unrolled_local_check(client: TestClient) -> None:
    sid = start(client).session_id
    move(client, state(client, sid), "investigator-2", 1)
    _submit(client, sid, "investigator-1", "我留在原地继续看登记。")
    _submit(client, sid, "investigator-2", "我想查验现场受困者的安全。")
    pending = state(client, sid)
    source = _source(client, sid, "investigator-2")
    service = client.app.state.session_service
    prompt = service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=pending.keeper_id, expected_state_version=pending.state_version,
        target_actor_id="investigator-2", source_player_action_id=source, check_kind="skill", check_name="侦查",
    ))
    prompted = state(client, sid)
    request_fields = {
        "source_player_action_ids": [source], "visibility_scope": "investigator_private",
        "recipient_actor_ids": [], "recipient_actor_id": "investigator-2",
    }
    blocked = record(client, prompted, **request_fields)
    assert blocked.status_code == 409 and "待执行检定" in blocked.text
    assert state(client, sid) == prompted
    service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=prompted.keeper_id, expected_state_version=prompted.state_version,
    ))
    assert record(client, state(client, sid), **request_fields).status_code == 201
    assert inspect_player_turn(state(client, sid)).submitted_actor_ids == ("investigator-1",)
