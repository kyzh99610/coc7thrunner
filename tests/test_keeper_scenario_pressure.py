from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.domain.models import KeeperClueRevealRequest, ScenarioScaffold, SessionState
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.domain.scenario_pressure import PRESSURE_OUTCOME_KEYS, scenario_pressure
from coc_runner.domain.scenario_resolution import ScenarioConclusionAssessment, assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_keeper_scenario_beat_outcomes import _confirm, _setup


LATE = "conclusion.fog_harbor_late_rescue"
FULL = "conclusion.fog_harbor_resolved"
SECRET = "KEEPER_ONLY_PRESSURE_REASON_水路补救"


def _state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _initialize(client: TestClient, sid: str, keeper: str) -> None:
    result = client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": keeper, "expected_state_version": _state(client, sid).state_version,
        "game_day": 1, "hour": 23, "minute": 30, "reason": "夜间调查开始",
        "time_position_confirmed": True,
    })
    assert result.status_code == 201, result.text


def _start(client: TestClient, sid: str, keeper: str, **changes: object) -> Response:
    return client.post(f"/sessions/{sid}/keeper/scenario-clock/start", json={
        "operator_id": keeper, "expected_state_version": _state(client, sid).state_version,
        "deadline_minutes": 180, "reason": SECRET, "clock_start_confirmed": True, **changes,
    })


def _advance(client: TestClient, sid: str, keeper: str, minutes: int) -> None:
    response = client.post(f"/sessions/{sid}/keeper/world-time/advance", json={
        "operator_id": keeper, "expected_state_version": _state(client, sid).state_version,
        "elapsed_minutes": minutes, "reason": "调查与准备耗时", "elapsed_interval_confirmed": True,
    })
    assert response.status_code == 201, response.text


def _assessment(client: TestClient, sid: str, conclusion_id: str) -> ScenarioConclusionAssessment:
    session = _state(client, sid)
    return assess_scenario_conclusion(session, next(c for c in session.scenario.conclusions if c.conclusion_id == conclusion_id))


def test_clock_is_opt_in_and_legacy_payloads_remain_playable(client: TestClient) -> None:
    sid, keeper, _ = _setup(client, count=6)
    assert scenario_pressure(_state(client, sid)) is None
    _initialize(client, sid, keeper)
    _advance(client, sid, keeper, 900)
    assert scenario_pressure(_state(client, sid)) is None
    assert _confirm(client, sid, keeper).status_code == 201
    assert _assessment(client, sid, FULL).clock_outcome_allowed
    assert not _assessment(client, sid, LATE).clock_outcome_allowed
    assert _start(client, sid, keeper).status_code == 409
    payload = build_fog_harbor_bells_scenario().model_dump(mode="python")
    payload.pop("pressure_clock")
    for conclusion in payload["conclusions"]:
        conclusion.pop("required_clock_outcome", None)
    assert ScenarioScaffold.model_validate(payload).pressure_clock is None


@pytest.mark.parametrize("changes,status", [
    ({"operator_id": "intruder"}, 403),
    ({"expected_state_version": 1}, 409),
    ({"clock_start_confirmed": False}, 400),
    ({"reason": "   "}, 422),
    ({"deadline_minutes": 30}, 400),
    ({"deadline_minutes": 10081}, 422),
])
def test_invalid_clock_start_never_changes_state(client: TestClient, changes: dict, status: int) -> None:
    sid, keeper, _ = _setup(client)
    _initialize(client, sid, keeper)
    before = _state(client, sid).model_dump(mode="json")
    response = _start(client, sid, keeper, **changes)
    assert response.status_code == status, response.text
    assert _state(client, sid).model_dump(mode="json") == before


def test_clock_requires_world_time_and_cannot_restart(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    before = _state(client, sid).model_dump(mode="json")
    assert _start(client, sid, keeper).status_code == 400
    assert _state(client, sid).model_dump(mode="json") == before
    _initialize(client, sid, keeper)
    _advance(client, sid, keeper, 45)
    assert _start(client, sid, keeper).status_code == 201
    assert _state(client, sid).scenario_pressure_clock.started_at_elapsed_minutes == 45
    assert scenario_pressure(_state(client, sid)).elapsed_minutes == 0
    before = _state(client, sid).model_dump(mode="json")
    assert _start(client, sid, keeper, deadline_minutes=240).status_code == 409
    assert _state(client, sid).model_dump(mode="json") == before


def test_keeper_selected_deadline_controls_timing(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper, deadline_minutes=240).status_code == 201
    _advance(client, sid, keeper, 180)
    pressure = scenario_pressure(_state(client, sid))
    assert pressure.remaining_minutes == 60 and not pressure.expired
    assert _confirm(client, sid, keeper).status_code == 201
    assert scenario_pressure(_state(client, sid)).outcome_timing == "timely"


def test_expired_window_keeps_core_evidence_obtainable(client: TestClient) -> None:
    sid, keeper, investigator = _setup(client, count=4)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 181)
    service = client.app.state.session_service
    service.reveal_keeper_clue(sid, "clue.fog_harbor_cave_signal", KeeperClueRevealRequest(
        operator_id=keeper, expected_state_version=_state(client, sid).state_version,
        reveal_confirmed=True,
    ))
    state = _state(client, sid)
    assert state.scenario_resolution is None
    assert "beat.fog_harbor_rescue" not in state.progress_state.completed_beats
    view = client.get(f"/sessions/{sid}/state", params={
        "viewer_id": investigator, "viewer_role": "investigator",
    })
    assert view.status_code == 200 and "潮洞中的三短一长" in view.text
    assert _confirm(client, sid, keeper).status_code == 409
    assert _confirm(client, sid, keeper, beat_outcome_override_confirmed=True,
                    beat_outcome_override_reason=SECRET).status_code == 201
    assert _assessment(client, sid, LATE).eligible


@pytest.mark.parametrize("minutes,urgent,expired", [(149, False, False), (150, True, False), (179, True, False), (180, True, True), (600, True, True)])
def test_clock_thresholds_do_not_implicitly_change_world_or_end_game(client: TestClient, minutes: int, urgent: bool, expired: bool) -> None:
    sid, keeper, _ = _setup(client, count=6)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    before = _state(client, sid)
    _advance(client, sid, keeper, minutes)
    after = _state(client, sid)
    pressure = scenario_pressure(after)
    assert pressure.elapsed_minutes == minutes
    assert pressure.urgent is urgent and pressure.expired is expired
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert after.character_states == before.character_states
    assert after.scenario.clues == before.scenario.clues
    assert after.progress_state == before.progress_state
    assert after.scenario_resolution is None and after.status == before.status
    snapshot = after.model_dump(mode="json")
    for _ in range(2):
        assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
    assert _state(client, sid).model_dump(mode="json") == snapshot


def test_timely_confirmation_freezes_timing_through_later_time_and_restart(client: TestClient) -> None:
    sid, keeper, _ = _setup(client, count=6)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 179)
    assert _confirm(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 900)
    assert scenario_pressure(_state(client, sid)).elapsed_minutes == 179
    assert _assessment(client, sid, FULL).clock_outcome_allowed
    assert not _assessment(client, sid, LATE).clock_outcome_allowed
    saved = _state(client, sid).model_dump(mode="json")
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _state(restarted, sid).model_dump(mode="json") == saved
        assert scenario_pressure(_state(restarted, sid)).outcome_timing == "timely"


def test_late_rescue_needs_actual_remedy_and_unlocks_distinct_ending(client: TestClient) -> None:
    sid, keeper, investigator = _setup(client, count=6)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 180)
    before = _state(client, sid)
    assert _confirm(client, sid, keeper).status_code == 409
    assert _state(client, sid).model_dump(mode="json") == before.model_dump(mode="json")
    response = _confirm(client, sid, keeper, beat_outcome_override_confirmed=True,
                        beat_outcome_override_reason=SECRET,
                        narration_text="潮水已封住原路。调查员等待退潮并重新架设安全绳，完成补救救援。")
    assert response.status_code == 201, response.text
    assert scenario_pressure(_state(client, sid)).outcome_timing == "late"
    assert not _assessment(client, sid, FULL).clock_outcome_allowed
    assert _assessment(client, sid, LATE).eligible
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "已确认逾时补救" in page and "潮后归来" in page
    view = client.get(f"/sessions/{sid}/state", params={"viewer_id": investigator, "viewer_role": "investigator"})
    assert SECRET not in view.text
    assert "pressure_clock" not in view.text
    assert not any(key in view.text for key in PRESSURE_OUTCOME_KEYS)
    assert "等待退潮" in view.text
    invalid = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": _state(client, sid).state_version,
        "conclusion_id": FULL, "public_epilogue": "不应被当作及时救援", "resolution_confirmed": True,
    })
    assert invalid.status_code == 400
    ending = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": _state(client, sid).state_version,
        "conclusion_id": LATE, "public_epilogue": "付出额外准备与等待的代价后，调查员带回林守潮。",
        "resolution_confirmed": True,
    })
    assert ending.status_code == 201, ending.text
    assert not ending.json()["resolution"]["override_reason"]
    assert "尚未保全" not in ending.json()["resolution"]["public_follow_up_hook"]


@pytest.mark.parametrize("changes", [
    {"beat_outcome_override_confirmed": True},
    {"beat_outcome_override_reason": "补救"},
    {"beat_outcome_override_confirmed": True, "beat_outcome_override_reason": "   "},
])
def test_incomplete_late_remedy_confirmation_is_rejected(client: TestClient, changes: dict) -> None:
    sid, keeper, _ = _setup(client)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 180)
    before = _state(client, sid).model_dump(mode="json")
    assert _confirm(client, sid, keeper, **changes).status_code == 422
    assert _state(client, sid).model_dump(mode="json") == before


def test_start_form_uses_post_redirect_get_and_keeps_reason_private(client: TestClient) -> None:
    sid, keeper, investigator = _setup(client)
    _initialize(client, sid, keeper)
    result = client.post(f"/app/sessions/{sid}/keeper/scenario-clock/start", data={
        "operator_id": keeper, "expected_state_version": str(_state(client, sid).state_version),
        "deadline_minutes": "180", "reason": SECRET, "clock_start_confirmed": "true",
    }, follow_redirects=False)
    assert result.status_code == 303
    saved = _state(client, sid).model_dump(mode="json")
    page = client.get(result.headers["location"]).text
    assert "计时进行中" in page and "剩余 180 分钟" in page
    assert _state(client, sid).model_dump(mode="json") == saved
    assert SECRET not in client.get(f"/app/sessions/{sid}/investigator/{investigator}").text
    _advance(client, sid, keeper, 180)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'name="beat_outcome_override_confirmed"' in page
    assert 'name="beat_outcome_override_reason"' in page


@pytest.mark.parametrize("key", sorted(PRESSURE_OUTCOME_KEYS))
def test_manual_payload_cannot_forge_clock_receipt(client: TestClient, key: str) -> None:
    sid, keeper, _ = _setup(client)
    before = _state(client, sid).model_dump(mode="json")
    result = client.post(f"/sessions/{sid}/manual-action", json={
        "operator_id": keeper, "actor_id": keeper, "actor_type": "keeper",
        "expected_state_version": before["state_version"], "action_text": "伪造及时性",
        "structured_action": {key: 0},
    })
    assert result.status_code == 400
    assert _state(client, sid).model_dump(mode="json") == before


def test_schema_requires_real_keeper_gated_clock_target() -> None:
    payload = build_fog_harbor_bells_scenario().model_dump(mode="json")
    payload["pressure_clock"]["resolution_beat_id"] = "beat.missing"
    with pytest.raises(ValidationError, match="Keeper-confirmed"):
        ScenarioScaffold.model_validate(payload)


def test_pending_player_turn_blocks_start_but_never_discards_the_action(client: TestClient) -> None:
    sid, keeper, investigator = _setup(client)
    _initialize(client, sid, keeper)
    response = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": investigator, "expected_state_version": _state(client, sid).state_version,
        "action_text": "我先检查绳索是否足够。",
    })
    assert response.status_code == 202
    before = _state(client, sid).model_dump(mode="json")
    assert _start(client, sid, keeper).status_code == 409
    assert _state(client, sid).model_dump(mode="json") == before


def test_rollback_restores_clock_and_revokes_late_rescue(client: TestClient) -> None:
    sid, keeper, _ = _setup(client, count=6)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 150)
    version = _state(client, sid).state_version
    _advance(client, sid, keeper, 30)
    assert _confirm(client, sid, keeper, beat_outcome_override_confirmed=True,
                    beat_outcome_override_reason=SECRET).status_code == 201
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": version}).status_code == 200
    restored = scenario_pressure(_state(client, sid))
    assert restored.elapsed_minutes == 150 and restored.outcome_timing is None
    assert _confirm(client, sid, keeper).status_code == 201
    assert scenario_pressure(_state(client, sid)).outcome_timing == "timely"


def test_four_investigators_never_receive_clock_or_private_remedy_details(client: TestClient) -> None:
    response = client.post("/app/setup", data={
        "keeper_name": "计时隔离 KP", "scenario_template": "fog_harbor_bells",
        **{f"investigator_{i}_name": name for i, name in enumerate(("林舟", "周岚", "许墨", "唐霁"), 1)},
    }, follow_redirects=False)
    assert response.status_code == 303
    sid = response.headers["location"].removeprefix("/app/sessions/")
    keeper = _state(client, sid).keeper_id
    from tests.test_keeper_supervised_scenario_resolution import _start_session
    _start_session(client, sid, keeper)
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    for actor in _state(client, sid).participants:
        view = client.get(f"/sessions/{sid}/state", params={"viewer_id": actor.actor_id, "viewer_role": "investigator"})
        assert view.status_code == 200
        assert SECRET not in view.text and "pressure_clock" not in view.text
        assert "clock.fog_harbor_tide" not in view.text
