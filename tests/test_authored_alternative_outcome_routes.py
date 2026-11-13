from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.scenario_beat_outcome import KEEPER_CONFIRMED_BEAT_KEY
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_keeper_outcome import payload, record
from tests.test_authored_npc_schedule import clock, state
from tests.test_authored_timed_plot_ending import conclude, discover_clue, ending_card
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload


OUTCOMES = {
    3: "守住灯火", 7: "送出现场信号", 9: "驾驶接应船", 12: "使用备用航道",
}


def routes_payload() -> dict[str, Any]:
    data = payload()
    data["keeper_outcomes"] = [
        {"key": key, "title": title, "scene": 1, "keeper_note": f"仅 Keeper 核对「{title}」实际发生"}
        for key, title in OUTCOMES.items()
    ]
    data["endings"][0].update(required_outcomes=[3], alternative_outcome_routes=[[7, 9], [12]])
    return data


def start(client: TestClient, *, data: dict[str, Any] | None = None, count: int = 1) -> str:
    authored = ScenarioAuthoringDraft.model_validate(routes_payload() if data is None else data)
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(authored))
    assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = state(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303
    return sid


def confirm(
    client: TestClient, session: SessionState, key: int, *, recipient: str = "investigator-1",
) -> None:
    result = record(
        client, session, confirmed_beat_id=f"{session.scenario.scenario_id}.outcome.{key}",
        visibility_scope="investigator_private", recipient_actor_id=recipient, recipient_actor_ids=[],
        narration_text="Keeper 已核对并向当事调查员交代实际结果。",
    )
    assert result.status_code == 201, result.status_code


@pytest.mark.parametrize("routes", [
    [[]], [[7]], [[7], [7]], [[7, 7], [12]], [[7], [7, 9]], [[7], [3]], [[7], [32]],
    [[True], [12]], [["7"], [12]], [[7], [8], [9], [10], [11]],
])
def test_bad_alternative_routes_are_not_imported(routes: list[list[object]]) -> None:
    data = routes_payload()
    data["endings"][0]["alternative_outcome_routes"] = routes
    with pytest.raises(ValidationError, match="alternative_outcome_routes|替代结果路径"):
        ScenarioAuthoringDraft.model_validate(data)


def test_editor_workcopy_run_sheet_and_compiled_round_trip(client: TestClient) -> None:
    authored = ScenarioAuthoringDraft.model_validate(routes_payload())
    fields = draft_form_values(authored)
    assert fields["ending_1_alternative_outcome_routes"] == "7,9;12"
    assert parse_draft(fields | {"ending_1_alternative_outcome_routes": "7、9；12"}) == authored
    for invalid in ("7,9；", "7,,9；12", "7；十二", "1" * 161):
        with pytest.raises(ValueError, match="替代结果路径"):
            parse_draft(fields | {"ending_1_alternative_outcome_routes": invalid})
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("routes.json", authored.model_dump_json().encode(), "application/json"),
    })
    assert imported.status_code == 200
    assert "送出现场信号 ＋ 驾驶接应船" in imported.text and "任意一条路径" in imported.text
    saved = client.post("/app/scenarios/workcopies/save", data=EditorForm(imported.text).values)
    assert saved.status_code == 200
    assert parse_draft(EditorForm(saved.text).values) == authored
    module = authored.compile("a" * 32)
    assert ScenarioScaffold.model_validate_json(module.model_dump_json()) == module
    tampered = module.model_dump(mode="json")
    tampered["conclusions"][0]["alternative_keeper_outcome_routes"][0] = [module.beats[0].beat_id]
    with pytest.raises(ValidationError, match="只能引用已定义"):
        ScenarioScaffold.model_validate(tampered)
    assert "alternative_outcome_routes" not in ScenarioAuthoringDraft.model_validate(payload()).model_dump_json()


@pytest.mark.parametrize("path", [(7, 9), (12,)])
def test_either_full_path_can_end_the_same_case_only_after_shared_conditions(client: TestClient, path: tuple[int, ...]) -> None:
    sid = start(client)
    before = state(client, sid)
    title = before.scenario.conclusions[0].title
    private_panel = ending_card(client, before)
    assert "替代路径 1 仍缺：送出现场信号、驾驶接应船" in private_panel
    assert "替代路径 2 仍缺：使用备用航道" in private_panel
    assert conclude(client, before).status_code == 400
    for key in path:
        confirm(client, state(client, sid), key)
    route_done = state(client, sid)
    assessment = assess_scenario_conclusion(route_done, route_done.scenario.conclusions[0])
    route_number = 1 if path == (7, 9) else 2
    assert assessment.satisfied_outcome_route_numbers == (route_number,)
    assert not assessment.missing_alternative_outcome_routes
    assert assessment.missing_keeper_confirmed_beat_ids and assessment.missing_discovered_clue_ids
    assert conclude(client, route_done).status_code == 400
    confirm(client, route_done, 3)
    discover_clue(client, sid)
    ready = state(client, sid)
    assert ready.scenario_resolution is None
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert "条件已满足" in ending_card(resumed, ready)
        safe_view = resumed.app.state.session_service.get_session_view(
            sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        assert all(marker not in safe_view for marker in ("alternative_keeper_outcome_routes", "使用备用航道", title))
        assert conclude(resumed, ready).status_code == 201
        after = state(resumed, sid)
        assert after.scenario_resolution.eligibility_met and not after.scenario_resolution.override_reason
        assert after.scenario_resolution.satisfied_outcome_route_numbers == [route_number]
        assert f"结案时已满足的替代路径：{route_number}" in resumed.get(f"/app/sessions/{sid}/keeper").text
        player = resumed.get(f"/app/sessions/{sid}/investigator/investigator-1/recap").text
        assert "结案时已满足的替代路径" not in player and "satisfied_outcome_route_numbers" not in player


def test_partial_route_and_rollback_do_not_unlock_the_ending(client: TestClient) -> None:
    sid = start(client)
    discover_clue(client, sid)
    confirm(client, state(client, sid), 3)
    confirm(client, state(client, sid), 7)
    partial = state(client, sid)
    assert "替代路径 1 仍缺：驾驶接应船" in ending_card(client, partial)
    assert conclude(client, partial).status_code == 400
    confirm(client, partial, 9)
    ready = state(client, sid)
    assert assess_scenario_conclusion(ready, ready.scenario.conclusions[0]).eligible
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": partial.state_version}).status_code == 200
    rolled_back = state(client, sid)
    assert not assess_scenario_conclusion(rolled_back, rolled_back.scenario.conclusions[0]).eligible
    assert conclude(client, rolled_back).status_code == 400


def test_route_requires_both_progress_and_authorized_keeper_receipt(client: TestClient) -> None:
    sid = start(client)
    initial = state(client, sid)
    prefix = initial.scenario.scenario_id
    scene_beat = f"{prefix}.outcome.12"
    initial.progress_state.completed_beats.append(scene_beat)
    forged_progress = assess_scenario_conclusion(initial, initial.scenario.conclusions[0])
    assert not forged_progress.satisfied_outcome_route_numbers
    assert scene_beat in forged_progress.missing_alternative_outcome_routes[1]

    confirm(client, state(client, sid), 12)
    confirmed = state(client, sid)
    assert assess_scenario_conclusion(confirmed, confirmed.scenario.conclusions[0]).satisfied_outcome_route_numbers == (2,)
    missing_progress = confirmed.model_copy(deep=True)
    missing_progress.progress_state.completed_beats.remove(scene_beat)
    assert not assess_scenario_conclusion(missing_progress, missing_progress.scenario.conclusions[0]).satisfied_outcome_route_numbers

    receipt = next(action for action in confirmed.authoritative_actions
                   if action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY) == scene_beat)
    receipt.actor_id = "another-keeper"
    assert not assess_scenario_conclusion(confirmed, confirmed.scenario.conclusions[0]).satisfied_outcome_route_numbers


def test_completed_alternative_does_not_replace_required_timed_event(client: TestClient) -> None:
    data = routes_payload()
    data["timed_plot"] = [{
        "key": 5, "scene": None, "game_day": 1, "hour": 8, "minute": 0,
        "title": "潮水转向", "keeper_note": "先核实潮水转向，再发布公开消息。",
    }]
    data["endings"][0]["required_timed_events"] = [5]
    sid = start(client, data=data)
    discover_clue(client, sid)
    confirm(client, state(client, sid), 3)
    confirm(client, state(client, sid), 12)
    assert clock(client, sid).status_code == 201
    due = state(client, sid)
    assessment = assess_scenario_conclusion(due, due.scenario.conclusions[0])
    assert assessment.satisfied_outcome_route_numbers == (2,)
    assert assessment.missing_narrated_timed_plot_ids == (due.timed_plot[0].plan_id,)
    assert conclude(client, due).status_code == 400
    assert client.post(event_path(due, 0), json=request_data(due, text="主持人向全桌确认潮水已经转向。")).status_code == 201
    ready = state(client, sid)
    assert assess_scenario_conclusion(ready, ready.scenario.conclusions[0]).eligible
    assert conclude(client, ready).status_code == 201


def test_four_investigators_can_finish_one_route_from_two_locations(client: TestClient) -> None:
    data = routes_payload()
    data["keeper_outcomes"][2]["scene"] = 2
    sid = start(client, data=data, count=4)
    discover_clue(client, sid)
    original = state(client, sid)
    move(client, original, "investigator-4", 1)
    moved = state(client, sid)
    confirm(client, moved, 3)
    confirm(client, state(client, sid), 7, recipient="investigator-2")
    pending = state(client, sid)
    branch_action = f"{pending.scenario.scenario_id}.outcome.9"
    wrong_recipient = record(
        client, pending, confirmed_beat_id=branch_action, visibility_scope="investigator_private",
        recipient_actor_id="investigator-2", recipient_actor_ids=[],
    )
    assert wrong_recipient.status_code == 400
    assert state(client, sid) == pending
    confirm(client, pending, 9, recipient="investigator-4")
    ready = state(client, sid)
    assert ready.investigator_scenes == moved.investigator_scenes
    assert assess_scenario_conclusion(ready, ready.scenario.conclusions[0]).satisfied_outcome_route_numbers == (1,)
    assert conclude(client, ready).status_code == 201
    for actor_number in range(1, 5):
        projection = client.app.state.session_service.get_session_view(
            sid, viewer_id=f"investigator-{actor_number}", viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        assert "调查员核对了本桌可以公开的经过。" in projection
        assert branch_action not in projection and "satisfied_outcome_route_numbers" not in projection
