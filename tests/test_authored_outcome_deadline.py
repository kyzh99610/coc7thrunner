from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import OUTCOME_DEADLINE_RECEIPT_KEY, keeper_confirmed_beat_ids
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_schedule import state
from tests.test_authored_split_group_decisions import SEATS, payload as split_payload, send
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_web_session_role_access import _network_client


PRIVATE = "入场核查 <仅主持时点>"
EARLY = "第一组收到取消回执。"
LATE = "第二组已经清空等候区。"


def payload() -> dict[str, Any]:
    data = split_payload()
    data["timed_plot"][0]["title"] = PRIVATE
    data["keeper_outcomes"][0]["deadline_timed_event"] = 1
    data["endings"][0].update(title="按时确认", required_outcomes=[1], required_timed_events=[])
    data["endings"].append({
        "key": 2, "title": "换走撤离路线", "outcome": "partial", "epilogue": "众人安全离开。",
        "required_outcomes": [2], "excluded_outcomes": [1],
    })
    return data


def clock(client: TestClient, sid: str) -> None:
    now = state(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": now.keeper_id, "expected_state_version": now.state_version, "game_day": 3,
        "hour": 20, "minute": 0, "reason": "本案从第三天晚间开始。", "time_position_confirmed": True,
    })
    assert response.status_code == 201, response.text
    assert state(client, sid).timed_plot[0].game_day == 3


def option(client: TestClient, snapshot: SessionState) -> str:
    beat, = snapshot.scenario.conclusions[0].required_completed_beat_ids
    html = client.get(f"/app/sessions/{snapshot.session_id}/keeper").text
    return html.split(f'<option value="{beat}"', 1)[1].split("</option>", 1)[0]


def test_deadline_is_editable_private_and_round_trips(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("deadline.json", draft.portable_json(), "application/json"),
    })
    assert imported.status_code == 200
    assert "必须早于固定事件（选填编号）" in imported.text
    assert "入场核查 &lt;仅主持时点&gt;（本案第 1 天 20:15）" in imported.text
    fields = EditorForm(imported.text).values
    assert fields["result_1_deadline_timed_event"] == "1"
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    sid = start(client, data=payload(), count=2)
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.status_code == 200 and ScenarioAuthoringDraft.model_validate_json(exported.content) == draft
    assert OUTCOME_DEADLINE_RECEIPT_KEY not in exported.text
    snapshot = state(client, sid)
    raw = snapshot.scenario.model_dump()
    raw["beats"][-2]["keeper_outcome"]["deadline_timed_plot_id"] = "missing.event"
    with pytest.raises(ValidationError, match="截止时间引用了不存在"):
        ScenarioScaffold.model_validate(raw)
    legacy = ScenarioAuthoringDraft.model_validate(split_payload())
    assert "deadline_timed_event" not in legacy.model_dump_json()
    assert "deadline_timed_plot_id" not in legacy.compile("a" * 32).model_dump_json()


@pytest.mark.parametrize("invalid", [True, "1", 0, 129, 2])
def test_deadline_requires_existing_numeric_event(invalid: object) -> None:
    data = payload()
    data["keeper_outcomes"][0]["deadline_timed_event"] = invalid
    with pytest.raises(ValidationError, match="deadline_timed_event|未填写的固定事件"):
        ScenarioAuthoringDraft.model_validate(data)


@pytest.mark.parametrize("invalid", ["1,2", "明早", "+1", "1" * 40])
def test_editor_rejects_malformed_deadline_references(invalid: str) -> None:
    fields = draft_form_values(ScenarioAuthoringDraft.model_validate(payload()))
    with pytest.raises(ValueError, match="截止时间请填写一个固定事件编号"):
        parse_draft(fields | {"result_1_deadline_timed_event": invalid})


@pytest.mark.parametrize("event", ["no_clock", "pending", "narrated", "skipped"])
def test_uninitialized_or_reached_deadline_preserves_work_and_supports_another_branch(client: TestClient, event: str) -> None:
    sid = start(client, data=payload(), count=2)
    move(client, state(client, sid), SEATS[1], 1)
    if event != "no_clock":
        clock(client, sid)
        if event == "skipped":
            current = state(client, sid)
            assert client.post(event_path(current, 0), json=request_data(current, decision="skip")).status_code == 201
        _advance(client, sid, minutes=15)
        if event == "narrated":
            current = state(client, sid)
            assert client.post(event_path(current, 0), json=request_data(current)).status_code == 201
    source = submit_choice(client, sid, SEATS[0], "我去核对取消回执。")
    before = state(client, sid)
    expected_copy = "尚未确认游戏时钟" if event == "no_clock" else "已到结果截止时间"
    assert "disabled" in option(client, before) and expected_copy in option(client, before)
    rejected = send(client, before, 0, [source], SEATS[:1], narration_text=EARLY)
    assert rejected.status_code == 409 and expected_copy in str(rejected.json())
    assert state(client, sid) == before
    assert send(client, before, 0, [source], SEATS[:1], confirmed_beat_id=None,
                beat_outcome_confirmed=False, narration_text="核对没有取得按时回执。").status_code == 201
    other = submit_choice(client, sid, SEATS[1], "我在另一地点引导撤离。")
    snapshot = state(client, sid)
    beat = snapshot.scenario.conclusions[1].required_completed_beat_ids[0]
    assert send(client, snapshot, 0, [other], SEATS[1:2], confirmed_beat_id=beat, narration_text=LATE).status_code == 201
    ready = state(client, sid)
    assert all(assess_scenario_conclusion(ready, ending).eligible == (i == 1)
               for i, ending in enumerate(ready.scenario.conclusions))
    assert conclude(client, ready, 1).status_code == 201


def test_last_minute_confirmation_keeps_private_evidence_through_later_clock_and_restore(tmp_path: Path) -> None:
    home = tmp_path / "before"
    path = home / "local-data" / "campaigns.sqlite"
    path.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as keeper:
        sid = start(keeper, data=payload(), count=4)
        clock(keeper, sid)
        for actor in SEATS[2:]:
            move(keeper, state(keeper, sid), actor, 1)
        _advance(keeper, sid, minutes=14)
        sources = [submit_choice(keeper, sid, actor, "我核对这组现场的回执。") for actor in SEATS[:2]]
        before = state(keeper, sid)
        assert "disabled" not in option(keeper, before)
        assert send(keeper, before, 0, sources, SEATS[:2], narration_text=EARLY).status_code == 201
        recorded = state(keeper, sid)
        beat, = recorded.scenario.conclusions[0].required_completed_beat_ids
        receipt = recorded.authoritative_actions[-1].structured_action[OUTCOME_DEADLINE_RECEIPT_KEY]
        assert receipt == {"plan_id": recorded.timed_plot[0].plan_id, "game_day": 3, "minute_of_day": 20 * 60 + 14}
        _advance(keeper, sid, minutes=1)
        late = state(keeper, sid)
        assert beat in keeper_confirmed_beat_ids(late)
        assert assess_scenario_conclusion(late, late.scenario.conclusions[0]).eligible
        for value in [None, receipt | {"minute_of_day": 20 * 60 + 15},
                      receipt | {"game_day": True}, receipt | {"plan_id": "wrong.event"}]:
            changed = late.model_copy(deep=True)
            changed.authoritative_actions[-1].structured_action[OUTCOME_DEADLINE_RECEIPT_KEY] = value
            assert beat not in keeper_confirmed_beat_ids(changed)
            assert not assess_scenario_conclusion(changed, changed.scenario.conclusions[0]).eligible
    archive = export_campaign_bundle(home, tmp_path / "deadline.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, archive) as review:
        db_path = review.restore().restored_path
    with TestClient(create_app(settings.model_copy(update={"db_url": f"sqlite:///{db_path.as_posix()}"}))) as keeper:
        assert state(keeper, sid) == late
        for i, actor in enumerate(SEATS):
            with _network_client(keeper.app) as player:
                _join(player, actor, sid)
                recap = player.get(f"/app/sessions/{sid}/investigator/{actor}/recap")
                assert recap.status_code == 200 and (EARLY in recap.text) == (i < 2)
                view = keeper.app.state.session_service.session_projection_service.build_view(
                    session=late, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
                ).model_dump_json()
                for text in (recap.text, view):
                    assert PRIVATE not in text and OUTCOME_DEADLINE_RECEIPT_KEY not in text
        assert conclude(keeper, late).status_code == 201


def test_cannot_forge_a_deadline_receipt_on_direct_action_routes(client: TestClient) -> None:
    sid = start(client, data=payload(), count=2)
    before = state(client, sid)
    payload_value = {OUTCOME_DEADLINE_RECEIPT_KEY: {"plan_id": "other", "game_day": 1, "minute_of_day": 0}}
    manual = client.post(f"/sessions/{sid}/manual-action", json={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "action_text": "伪造凭据", "structured_action": payload_value,
    })
    assert manual.status_code == 400, manual.text
    forged = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": SEATS[0], "expected_state_version": before.state_version, "action_text": "伪造凭据",
        "structured_action": payload_value,
    })
    assert forged.status_code == 400 and "时钟凭据" in forged.text, forged.text
    assert state(client, sid) == before
