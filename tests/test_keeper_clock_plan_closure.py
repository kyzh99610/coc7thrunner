from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.domain.models import ScenarioScaffold, SessionStatus, StartCombatContextRequest
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.conftest import client
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, ending_card
from tests.test_keeper_clock_plan import PRIVATE_PLAN, plan
from tests.test_keeper_timed_plot import draft_data
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form


def lifecycle(client: TestClient, sid: str, target: str) -> Response:
    current = state(client, sid)
    return client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": target,
    }, follow_redirects=False)


def prepare(client: TestClient, *, legacy: bool = False) -> str:
    data = draft_data()
    data["timed_plot"][0]["clock_checkpoint"] = True
    data["endings"][0]["required_clues"] = []
    sid = create(client, form_payload() | draft_form_values(ScenarioAuthoringDraft.model_validate(data)))
    if legacy:
        initial = state(client, sid)
        initial.scenario = ScenarioScaffold.model_validate(
            initial.scenario.model_dump() | {"authoring_source": None, "conclusions": []},
        )
        old = initial.state_version
        initial.state_version += 1
        client.app.state.session_service.repository.save(initial, expected_version=old, reason="test_legacy_no_endings")
    assert lifecycle(client, sid, "active").status_code == 303
    current = state(client, sid)
    started = client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "game_day": 1, "hour": 23, "minute": 30, "calendar_date": "1984-02-29",
        "reason": "核对开场时间", "time_position_confirmed": True,
    })
    assert started.status_code == 201, started.text
    result = plan(client, sid, "start", hours=10, minutes=20, label=PRIVATE_PLAN)
    assert result.status_code == 303, result.text
    assert state(client, sid).pending_clock_plan.remaining_minutes == 110
    return sid


def test_structured_ending_then_next_case_only_carries_elapsed_time(client: TestClient) -> None:
    sid = prepare(client)
    held = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'href="#keeper-clock-plan">继续或放弃剩余时间计划' in page
    assert "disabled" in ending_card(client, held)
    forbidden = conclude(client, held, override_confirmed=True, override_reason="不要绕过待续计划。")
    assert forbidden.status_code == 409 and "继续或放弃剩余时长" in forbidden.text
    assert state(client, sid) == held
    assert plan(client, sid, "discard").status_code == 303
    cleared = state(client, sid)
    assert cleared.canonical_state == held.canonical_state and cleared.timeline == held.timeline
    assert cleared.timed_plot == held.timed_plot
    finished = conclude(client, cleared)
    assert finished.status_code == 201, finished.text
    final = state(client, sid)
    assert final.scenario_resolution.eligibility_met and final.scenario_resolution.override_reason is None
    assert final.pending_clock_plan is None
    assert PRIVATE_PLAN not in final.timeline[-1].model_dump_json()
    child = _create_follow_up(client, sid, _form(client, sid))
    next_case = state(client, child)
    assert next_case.pending_clock_plan is None
    now = next_case.canonical_state.world_time_state
    assert (now.game_day, now.minute_of_day, now.calendar_day_one, now.elapsed_minutes_total) == (2, 480, "1984-02-29", 510)
    assert state(client, sid) == final


def test_pause_preserves_remaining_time_and_legacy_end_requires_a_decision(client: TestClient) -> None:
    sid = prepare(client, legacy=True)
    held = state(client, sid)
    assert lifecycle(client, sid, "paused").status_code == 303
    paused = state(client, sid)
    assert paused.status == SessionStatus.PAUSED and paused.pending_clock_plan == held.pending_clock_plan
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'href="#keeper-clock-plan">继续或放弃剩余时间计划' in page
    assert 'name="target_status" value="completed"' not in page
    assert lifecycle(client, sid, "completed").status_code == 409 and state(client, sid) == paused
    assert plan(client, sid, "discard").status_code == 303
    assert lifecycle(client, sid, "completed").status_code == 303
    complete = state(client, sid)
    assert complete.pending_clock_plan is None and complete.status == SessionStatus.COMPLETED
    assert complete.canonical_state.world_time_state.elapsed_minutes_total == 510


def test_discard_during_combat_keeps_combat_and_clock_unchanged(client: TestClient) -> None:
    sid = prepare(client)
    held = state(client, sid)
    service = client.app.state.session_service
    service.start_combat_context(sid, StartCombatContextRequest(operator_id=held.keeper_id))
    combat = state(client, sid)
    resume = plan(client, sid, "resume")
    assert resume.status_code == 400 and "战斗尚未结束" in resume.text
    assert 'name="decision" value="discard"' in resume.text
    assert 'name="decision" value="resume"' not in resume.text
    assert state(client, sid) == combat
    assert plan(client, sid, "discard").status_code == 303
    discarded = state(client, sid)
    assert discarded.pending_clock_plan is None and discarded.status == SessionStatus.ACTIVE
    assert discarded.combat_context == combat.combat_context
    assert discarded.canonical_state == combat.canonical_state and discarded.timeline == combat.timeline
