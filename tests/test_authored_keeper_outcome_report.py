from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import KEEPER_OUTCOME_REPORT_KEY
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_keeper_outcome import payload, record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _source
from tests.test_keeper_timed_plot import move
from tests.test_original_scenario_authoring import create, form_payload


REPORTER = "负责回报的守灯人 <不公开>"
PUBLIC_NARRATION = "约定的信号从远处传来：灯已亮稳，返航方向可以辨认。"
PRIVATE_NOTE = "Keeper 核对灯室仪器记录与报告人的口令 <私有记录>"


def report_payload(*, on_site: bool = True) -> dict[str, Any]:
    data = payload()
    data["npcs"][0].update(name=REPORTER, initial_scene=2 if on_site else 1)
    data["keeper_outcomes"][0]["reporter_npc"] = data["npcs"][0]["key"]
    data["scenes"].append({
        **data["scenes"][1], "key": max(scene["key"] for scene in data["scenes"]) + 1,
        "title": "另一处候船点", "entry_policy": "open",
    })
    data["endings"][0]["required_outcomes"] = [3]
    data["endings"][0]["required_clues"] = []
    return data


def start(client: TestClient, *, on_site: bool = True, count: int = 1) -> SessionState:
    draft = ScenarioAuthoringDraft.model_validate(report_payload(on_site=on_site))
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(draft))
    assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = state(client, sid)
    started = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert started.status_code == 303, started.text[:500]
    return state(client, sid)


def report_options(**changes: object) -> dict[str, Any]:
    return {
        "narration_text": PUBLIC_NARRATION, "visibility_scope": "investigator_private",
        "recipient_actor_ids": [], "recipient_actor_id": "investigator-1",
        "beat_outcome_report": {"receiver_actor_id": "investigator-1", "keeper_note": PRIVATE_NOTE, "confirmed": True},
        **changes,
    }


def test_authoring_reporter_is_optional_and_uses_a_valid_authored_npc(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(report_payload())
    assert parse_draft(draft_form_values(draft)) == draft
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("report.json", draft.model_dump_json().encode(), "application/json"),
    })
    assert imported.status_code == 200
    assert "可核实的异地回报人：负责回报的守灯人 &lt;不公开&gt;" in imported.text
    assert 'name="result_3_reporter_npc"' in imported.text
    invalid = report_payload()
    invalid["keeper_outcomes"][0]["reporter_npc"] = 32
    with pytest.raises(ValidationError, match="回报人指向了未填写"):
        ScenarioAuthoringDraft.model_validate(invalid)
    assert "reporter_npc" not in ScenarioAuthoringDraft.model_validate(payload()).model_dump_json()


def test_solo_web_report_is_confirmed_without_moving_the_player_and_persists(client: TestClient) -> None:
    current = start(client)
    sid = current.session_id
    beat_id, = current.scenario.conclusions[0].required_completed_beat_ids
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "无调查员在场，可核实 NPC 回报" in page and "实际接到回报的调查员" in page
    no_receipt = record(client, current, confirmed_beat_id=None, beat_outcome_confirmed=False,
                        beat_outcome_report=None, visibility_scope="public", recipient_actor_ids=[],
                        narration_text="有人声称灯已经亮了，但还未核对。")
    assert no_receipt.status_code == 201, no_receipt.text
    pre_confirmation = state(client, sid)
    assert not assess_scenario_conclusion(pre_confirmation, pre_confirmation.scenario.conclusions[0]).eligible
    assert record(client, pre_confirmation, **report_options(beat_outcome_report=None)).status_code == 400
    assert state(client, sid) == pre_confirmation

    result = client.post(f"/app/sessions/{sid}/keeper/narration", data={
        "operator_id": pre_confirmation.keeper_id, "expected_state_version": pre_confirmation.state_version,
        "narration_text": PUBLIC_NARRATION, "narration_confirmed": "true", "visibility_scope": "investigator_private",
        "recipient_actor_id": "investigator-1", "confirmed_beat_id": beat_id, "beat_outcome_confirmed": "true",
        "beat_report_receiver": "investigator-1", "beat_report_note": PRIVATE_NOTE, "beat_report_confirmed": "true",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text[:900]
    finished = state(client, sid)
    assert finished.state_version == pre_confirmation.state_version + 1
    assert finished.investigator_scenes == pre_confirmation.investigator_scenes
    assert finished.current_scene == pre_confirmation.current_scene
    assert finished.canonical_state.npc_runtime == pre_confirmation.canonical_state.npc_runtime
    report = finished.authoritative_actions[-1].structured_action[KEEPER_OUTCOME_REPORT_KEY]
    assert report == {
        "reporter_npc_id": finished.scenario.npcs[0].npc_id, "receiver_actor_id": "investigator-1",
        "origin_scene_id": finished.scenario.scenes[1].scene_id, "receiving_scene_id": finished.scenario.scenes[0].scene_id,
        "keeper_note": PRIVATE_NOTE,
    }
    assert record(client, pre_confirmation, **report_options()).status_code == 409
    assert record(client, finished, **report_options()).status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == finished
        keeper = resumed.get(f"/app/sessions/{sid}/keeper").text
        assert "已核实 NPC 回报" in keeper and "Keeper 核对灯室仪器记录" in keeper
        view = resumed.app.state.session_service.get_session_view(
            sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        recap = resumed.get(f"/app/sessions/{sid}/investigator/investigator-1/recap").text
        assert all(PUBLIC_NARRATION in rendered for rendered in (view, recap))
        for rendered in (view, recap):
            assert all(x not in rendered for x in (PRIVATE_NOTE, "Keeper 核对灯室", KEEPER_OUTCOME_REPORT_KEY, REPORTER, beat_id))
        assert conclude(resumed, finished).status_code == 201


@pytest.mark.parametrize(("on_site", "changes", "status", "message"), [
    (False, {}, 400, "不在结果发生地点"),
    (True, {"recipient_actor_id": "investigator-2"}, 400, "必须交付给所选"),
    (True, {"visibility_scope": "public", "recipient_actor_id": None}, 400, "超出回报接收地点"),
    (True, {"visibility_scope": "kp_only", "recipient_actor_id": None}, 422, "仅 Keeper 的记录不能代替交付"),
    (True, {"beat_outcome_report": {"receiver_actor_id": "investigator-1", "keeper_note": PRIVATE_NOTE,
                                   "confirmed": True, "reporter_npc_id": "other"}}, 422, "extra_forbidden"),
    (True, {"beat_outcome_report": {"receiver_actor_id": "investigator-1", "keeper_note": PRIVATE_NOTE, "confirmed": False}}, 422, "明确核实回报"),
])
def test_bad_report_never_changes_state(client: TestClient, on_site: bool, changes: dict[str, Any],
                                       status: int, message: str) -> None:
    initial = start(client, on_site=on_site, count=2)
    move(client, initial, "investigator-2", len(initial.scenario.scenes) - 1)
    current = state(client, initial.session_id)
    result = record(client, current, **report_options(**changes))
    assert result.status_code == status and message in result.text, result.text[:900]
    assert state(client, initial.session_id) == current


def test_report_never_closes_origin_actions_or_publishes_private_receipt(client: TestClient) -> None:
    initial = start(client, count=2)
    sid = initial.session_id
    move(client, initial, "investigator-2", 1)
    _submit(client, sid, "investigator-2", "我仍在现场核对灯是否真的亮了。")
    pending = state(client, sid)
    blocked = record(client, pending, **report_options())
    assert blocked.status_code == 409 and "不能用异地回报替代现场裁定" in blocked.text
    assert state(client, sid) == pending

    assert record(client, pending, confirmed_beat_id=None, beat_outcome_confirmed=False,
                  visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id="investigator-2",
                  source_player_action_ids=[_source(client, sid, "investigator-2")],
                  narration_text="先记下现场的灯光准备，不记录重大结果。").status_code == 201
    _submit(client, sid, "investigator-1", "我在码头等约定好的灯塔回报。")
    heard = state(client, sid)
    assert record(client, heard, source_player_action_ids=[_source(client, sid, "investigator-1")], **report_options()).status_code == 201
    verified = state(client, sid)
    assert not inspect_player_turn(verified).source_actions
    for index in (1, 2):
        actor = f"investigator-{index}"
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text
        assert (PUBLIC_NARRATION in page) is (index == 1)
        assert KEEPER_OUTCOME_REPORT_KEY not in page and PRIVATE_NOTE not in page
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": heard.state_version}).status_code == 200
    restored = state(client, sid)
    assert not assess_scenario_conclusion(restored, restored.scenario.conclusions[0]).eligible
