from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.check_difficulty import CheckDifficulty
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperWoundTreatmentRequest, KeeperWoundRecoveryRequest
from coc_runner.domain.wound_treatment import (
    WOUND_TREATMENT_RECEIPT, WoundTreatmentState, plan_wound_treatment, resolve_wound_treatment,
)
from tests.test_first_aid_receipts import _setup, _form
from tests.test_gameplay_submission_navigation import _snapshot
from tests.test_high_risk_gameplay_receipts import _assert_reads_only, _result


def _plan(state: WoundTreatmentState | None = None, **changes: Any) -> Any:
    data = dict(method="medicine", hp=3, maximum=12, dying=False, dead=False, game_minute=None,
                injury_age_minutes=60, same_day=True, treatment_minutes=60, pushed=False, timing_confirmed=True)
    if changes.get("method") == "stability_check":
        data["hp"] = 1
    return plan_wound_treatment(state or WoundTreatmentState(), **(data | changes))


@pytest.mark.parametrize("age,allowed", [(0, True), (59, True), (60, True), (61, False)])
def test_first_aid_one_hour_boundary(age: int, allowed: bool) -> None:
    if not allowed:
        with pytest.raises(ValueError, match="一小时"):
            _plan(method="first_aid", injury_age_minutes=age, treatment_minutes=0)
    else:
        plan = _plan(method="first_aid", injury_age_minutes=age, treatment_minutes=0)
        assert plan.difficulty == CheckDifficulty.REGULAR


@pytest.mark.parametrize("same_day,total,success", [(True, 50, True), (False, 50, False), (False, 30, True), (False, 1, True)])
def test_medicine_difficulty_grades_against_full_skill(same_day: bool, total: int, success: bool) -> None:
    state = WoundTreatmentState()
    plan = _plan(state, same_day=same_day)
    result = resolve_wound_treatment(plan, state=state, hp=3, maximum=12, dying=False, skill_value=60,
                                    roll_total=total, healing_roll=3 if success else None)
    assert result.success == success and result.hp_after == (6 if success else 3)
    assert plan.difficulty == (CheckDifficulty.REGULAR if same_day else CheckDifficulty.HARD)


@pytest.mark.parametrize("changes", [
    {"timing_confirmed": False}, {"dead": True}, {"hp": 12}, {"dying": True},
    {"treatment_minutes": 59}, {"injury_age_minutes": 59}, {"injury_age_minutes": None}, {"same_day": None},
])
def test_invalid_treatment_plan_is_pure(changes: dict[str, Any]) -> None:
    state = WoundTreatmentState()
    before = state.model_dump()
    with pytest.raises(ValueError):
        _plan(state, **changes)
    assert state.model_dump() == before


def test_world_clock_enforces_age_day_and_new_medicine_interval() -> None:
    state = WoundTreatmentState(injured_game_minute=1430)
    # Started on the injury day, finished after midnight: still regular.
    plan = _plan(state, game_minute=1490, injury_age_minutes=None, same_day=False)
    assert plan.difficulty == CheckDifficulty.REGULAR and plan.injury_age_minutes == 60
    assert _plan(state, game_minute=1600, injury_age_minutes=None).difficulty == CheckDifficulty.HARD
    with pytest.raises(ValueError, match="不一致"):
        _plan(state, game_minute=1600, injury_age_minutes=60)
    state.medicine_attempted = True
    state.last_medicine_game_minute = 1490
    with pytest.raises(ValueError, match="已经结算"):
        _plan(state, game_minute=1500, injury_age_minutes=None, pushed=True)
    assert _plan(state, game_minute=1550, injury_age_minutes=None, pushed=True)


@pytest.mark.parametrize("method", ["first_aid", "medicine"])
def test_success_once_per_injury_and_failed_retry_requires_push(method: str) -> None:
    state = WoundTreatmentState()
    setattr(state, method + "_succeeded", True)
    with pytest.raises(ValueError, match="已经接受"):
        _plan(state, method=method)
    setattr(state, method + "_succeeded", False)
    setattr(state, method + "_attempted", True)
    with pytest.raises(ValueError, match="推动"):
        _plan(state, method=method)
    assert _plan(state, method=method, pushed=True)


def test_temporary_stability_check_consumes_only_temporary_hp_and_never_confirms_death() -> None:
    state = WoundTreatmentState(temporary_hit_point=True, needs_medical_care=True, stabilized_game_minute=100)
    with pytest.raises(ValueError, match="完整小时"):
        _plan(state, method="stability_check", game_minute=159)
    plan = _plan(state, method="stability_check", game_minute=160)
    result = resolve_wound_treatment(plan, state=state, hp=1, maximum=12, dying=False,
                                    skill_value=50, roll_total=95, healing_roll=None)
    assert result.hp_after == 0 and result.dying_after and not result.temporary_hit_point
    assert result.needs_medical_care
    state.stability_checked_elapsed_minutes = 60
    with pytest.raises(ValueError, match="完整小时"):
        _plan(state, method="stability_check", game_minute=160)


def _prepare(client: TestClient, *, count: int = 4, hp: int = 3) -> tuple[str, list[int]]:
    sid, calls = _setup(client, count=count)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    before = session.state_version
    state = session.character_states["investigator-1"]
    state.current_hit_points = hp
    state.is_dying = state.is_unconscious = state.rescue_window_open = False
    state.heavy_wound_active = False
    state.wound_treatment = WoundTreatmentState()
    session.state_version += 1
    service.repository.save(session, expected_version=before, reason="synthetic_treatment")
    return sid, calls


def _data(client: TestClient, sid: str, *, method: str = "medicine", **changes: Any) -> dict[str, Any]:
    data = dict(operator_id="keeper-1", expected_state_version=_snapshot(client, sid)["state_version"], method=method,
                caregiver_actor_id="investigator-2", timing_confirmed="true", treatment_confirmed="true",
                injury_age_minutes=60, same_day="true", treatment_minutes=60,
                reason="合成角色在安全地点接受完整治疗", dice_source="table", roll_total=20)
    if method == "medicine":
        data["healing_roll"] = 3
    if method == "stability_check":
        data.pop("caregiver_actor_id")
        data["stability_elapsed_minutes"] = 60
    return data | changes


def _url(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/wounds/investigator-1/treat"


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_keeper_treatment_survives_refresh_restart_scope_and_does_not_repeat(client: TestClient, count: int) -> None:
    sid, calls = _prepare(client, count=count)
    data = _data(client, sid)
    if count == 1:
        data["caregiver_actor_id"] = "investigator-1"
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    assert saved["character_states"]["investigator-1"]["current_hit_points"] == 6
    assert saved["timeline"][-1]["structured_payload"]["control_type"] == WOUND_TREATMENT_RECEIPT
    assert saved["canonical_state"] == before["canonical_state"] and saved["draft_actions"] == before["draft_actions"]
    assert calls == []  # Table dice never invoke a backend.
    location = response.headers["location"]
    _assert_reads_only(client, sid, location, "已保存的伤势治疗回执")
    assert "HP：3 → 6" in _result(client.get(location))
    assert client.post(_url(sid), data=data, follow_redirects=False).status_code == 409
    assert _snapshot(client, sid) == saved
    duplicate = client.post(_url(sid), data=_data(client, sid, caregiver_actor_id=data["caregiver_actor_id"]), follow_redirects=False)
    assert duplicate.status_code == 400 and "已经接受" in duplicate.text
    for index in range(3, count + 1):
        html = client.get(f"/app/sessions/{sid}/investigator/investigator-{index}").text
        assert "HP 3 → 6" not in html and "合成角色在安全地点接受完整治疗" not in html
    assert _snapshot(client, sid) == saved


@pytest.mark.parametrize("changes", [
    {"timing_confirmed": "false"}, {"treatment_confirmed": "false"}, {"treatment_minutes": 59},
    {"injury_age_minutes": 30}, {"operator_id": "impostor"}, {"expected_state_version": 1},
    {"caregiver_actor_id": "missing"}, {"dice_source": "server", "roll_total": 50},
])
def test_bad_treatment_is_atomic_and_no_rng(client: TestClient, changes: dict[str, Any]) -> None:
    sid, calls = _prepare(client)
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=_data(client, sid, **changes), follow_redirects=False)
    assert response.status_code in {400, 403, 409}
    assert _snapshot(client, sid) == before and calls == []


def test_emergency_rescue_then_medicine_then_recovery_without_state_shortcuts(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid), follow_redirects=False)
    assert response.status_code == 303
    snapshot = _snapshot(client, sid)
    state = snapshot["character_states"]["investigator-1"]
    assert state["current_hit_points"] == 1 and state["wound_treatment"]["temporary_hit_point"]
    assert state["is_unconscious"] and state["is_stable"] and not state["is_dying"]
    with pytest.raises(ValueError, match="临时稳定"):
        service.record_keeper_wound_recovery(sid, "investigator-1", KeeperWoundRecoveryRequest(
            operator_id="keeper-1", expected_state_version=snapshot["state_version"], elapsed_days=7, elapsed_interval_confirmed=True,
        ))
    medicine = client.post(_url(sid), data=_data(client, sid), follow_redirects=False)
    assert medicine.status_code == 303, medicine.text
    current = _snapshot(client, sid)["character_states"]["investigator-1"]
    assert current["current_hit_points"] == 4 and not current["is_unconscious"]
    assert current["heavy_wound_active"] and not current["wound_treatment"]["needs_medical_care"]
    assert current["wound_treatment"]["medical_recovery_bonus_available"]
    assert "HP：0 → 1" in _result(client.get(response.headers["location"]))
    assert calls == [20]
    monkeypatch.setattr("coc_runner.application.session_service.roll_damage_expression", lambda expression: 2)
    healed = service.record_keeper_wound_recovery(sid, "investigator-1", KeeperWoundRecoveryRequest(
        operator_id="keeper-1", expected_state_version=_snapshot(client, sid)["state_version"], elapsed_days=7, elapsed_interval_confirmed=True,
    ))
    assert healed.recovery.bonus_dice == 1
    assert not _snapshot(client, sid)["character_states"]["investigator-1"]["wound_treatment"]["medical_recovery_bonus_available"]


def test_stability_failure_and_repeat_review_are_safe(client: TestClient) -> None:
    sid, _ = _setup(client)
    assert client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid)).status_code == 200
    response = client.post(_url(sid), data=_data(client, sid, method="stability_check", roll_total=95), follow_redirects=False)
    assert response.status_code == 303, response.text
    state = _snapshot(client, sid)["character_states"]["investigator-1"]
    assert state["current_hit_points"] == 0 and state["is_dying"] and state["rescue_window_open"]
    assert not state["death_confirmed"]
    before = _snapshot(client, sid)
    assert client.post(_url(sid), data=_data(client, sid, method="stability_check", roll_total=95), follow_redirects=False).status_code == 400
    assert _snapshot(client, sid) == before


def test_failed_save_cannot_leave_hp_history_or_skill_mark(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, calls = _prepare(client)
    before = _snapshot(client, sid)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("synthetic treatment save race")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    response = client.post(_url(sid), data=_data(client, sid), follow_redirects=False)
    assert response.status_code == 409 and "location" not in response.headers
    assert _snapshot(client, sid) == before and calls == []


def test_new_damage_resets_eligibility_without_deleting_historical_receipt(client: TestClient) -> None:
    sid, _ = _prepare(client)
    response = client.post(_url(sid), data=_data(client, sid), follow_redirects=False)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    original = deepcopy(session.character_states["investigator-1"].wound_treatment)
    version = session.state_version
    session.character_states["investigator-1"].current_hit_points -= 1
    service._anchor_wound_recovery_to_current_world_time(session=session, character_state=session.character_states["investigator-1"])
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_new_damage")
    new = _snapshot(client, sid)["character_states"]["investigator-1"]["wound_treatment"]
    assert new["injury_id"] != original.injury_id and not new["medicine_succeeded"]
    assert "HP：3 → 6" in _result(client.get(response.headers["location"]))


def test_server_and_table_dice_cannot_be_mixed() -> None:
    with pytest.raises(ValueError):
        KeeperWoundTreatmentRequest(operator_id="keeper", expected_state_version=1, method="medicine",
            caregiver_actor_id="healer", timing_confirmed=True, treatment_confirmed=True, reason="测试不混合出目", roll_total=20)


def test_server_rolls_once_and_never_rolls_a_d3_for_failed_hard_medicine(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, calls = _prepare(client)
    dice: list[int] = []

    def die(sides: int) -> int:
        dice.append(sides)
        return 2

    monkeypatch.setattr(client.app.state.session_service, "_roll_development_die", die)
    data = _data(client, sid, dice_source="server")
    data.pop("roll_total")
    data.pop("healing_roll")
    response = client.post(_url(sid), data=data, follow_redirects=False)
    assert response.status_code == 303 and calls == [20] and dice == [3]
    assert _snapshot(client, sid)["character_states"]["investigator-1"]["current_hit_points"] == 5
    assert client.post(_url(sid), data=data, follow_redirects=False).status_code == 409
    assert calls == [20] and dice == [3]
    sid2, calls2 = _prepare(client)
    state = client.app.state.session_service.repository.get(sid2)
    from coc_runner.application.dice_execution import LocalDiceExecutionBackend
    from coc_runner.domain.dice import D100Roll, evaluate_d100_roll

    def failed_roll(target: int, **kwargs: Any) -> D100Roll:
        calls2.append(50)
        return D100Roll(target=target, total=50, unit_die=0, selected_tens=5, tens_dice=[5], outcome=evaluate_d100_roll(50, target))

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=failed_roll)
    data2 = _data(client, sid2, dice_source="server", same_day="false")
    data2.pop("roll_total")
    data2.pop("healing_roll")
    response = client.post(_url(sid2), data=data2, follow_redirects=False)
    assert response.status_code == 303 and calls2 == [50] and dice == [3]
    assert _snapshot(client, sid2)["character_states"]["investigator-1"]["current_hit_points"] == state.character_states["investigator-1"].current_hit_points


def test_world_clock_treatment_cannot_backdate_or_bypass_the_post_rescue_hour(client: TestClient) -> None:
    sid, _ = _setup(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    before = session.state_version
    clock = session.canonical_state.world_time_state
    clock.clock_configured, clock.game_day, clock.minute_of_day = True, 1, 1430
    session.character_states["investigator-1"].wound_treatment = WoundTreatmentState(injured_game_minute=1430)
    session.state_version += 1
    service.repository.save(session, expected_version=before, reason="synthetic_treatment_clock")
    rescue = client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid), follow_redirects=False)
    assert rescue.status_code == 303
    data = _data(client, sid)
    data.pop("injury_age_minutes")
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=data, follow_redirects=False)
    assert response.status_code == 400 and _snapshot(client, sid) == before
    session = service.repository.get(sid)
    version = session.state_version
    clock = session.canonical_state.world_time_state
    clock.game_day, clock.minute_of_day, clock.elapsed_minutes_total = 2, 50, 60
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_full_medicine_hour")
    data = _data(client, sid)
    data.pop("injury_age_minutes")
    response = client.post(_url(sid), data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    record = _snapshot(client, sid)["character_states"]["investigator-1"]["wound_treatment"]["history"][-1]
    assert record["difficulty"] == "regular" and record["game_minute"] == 1490


def test_keeper_explicit_stabilization_remains_a_manual_override_not_fake_medicine(client: TestClient) -> None:
    from coc_runner.domain.models import KeeperWoundResolutionRequest

    sid, _ = _setup(client)
    client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid))
    service = client.app.state.session_service
    response = service.resolve_keeper_wound_status(sid, "investigator-1", KeeperWoundResolutionRequest(
        operator_id="keeper-1", resolution="stabilize_unconscious",
    ))
    state = _snapshot(client, sid)["character_states"]["investigator-1"]
    assert state["current_hit_points"] == 1 and not state["wound_treatment"]["needs_medical_care"]
    assert not state["wound_treatment"]["medicine_succeeded"] and "人工伤势裁定" in response.message


def test_healing_or_import_anchor_does_not_open_new_treatment_allowance(client: TestClient) -> None:
    sid, _ = _prepare(client)
    client.post(_url(sid), data=_data(client, sid))
    service = client.app.state.session_service
    session = service.repository.get(sid)
    state = session.character_states["investigator-1"]
    old_id = state.wound_treatment.injury_id
    state.current_hit_points += 1
    service._anchor_wound_recovery_to_current_world_time(session=session, character_state=state, new_injury=False)
    assert state.wound_treatment.injury_id == old_id and state.wound_treatment.medicine_succeeded


def test_treatment_role_and_origin_guard_blocks_other_investigator_without_mutation(client: TestClient) -> None:
    from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

    sid, calls = _prepare(client)
    access = client.app.state.session_role_access
    data = _data(client, sid)
    before = _snapshot(client, sid)
    with _network_client(client.app) as network:
        network.get(f"/app/sessions/{sid}/join")
        network.post(f"/app/sessions/{sid}/join", data={"code": access.code_for(sid, "investigator-3")}, headers={"origin": LOCAL_ORIGIN})
        assert network.post(_url(sid), data=data, headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert network.post(_url(sid), data=data, headers={"origin": "https://foreign.invalid"}).status_code == 403
    assert _snapshot(client, sid) == before and calls == []


def test_two_helpers_can_cooperate_once_but_cannot_farm_first_aid(client: TestClient) -> None:
    sid, calls = _prepare(client)
    first = _data(client, sid, method="first_aid", treatment_minutes=0, roll_total=95)
    assert client.post(_url(sid), data=first).status_code == 200
    before = _snapshot(client, sid)
    for helper, age in [("investigator-2", 60), ("investigator-3", 59)]:
        bad = _data(client, sid, method="first_aid", treatment_minutes=0, cooperative_first_aid="true",
                    caregiver_actor_id=helper, injury_age_minutes=age)
        assert client.post(_url(sid), data=bad).status_code == 400
        assert _snapshot(client, sid) == before
    second = _data(client, sid, method="first_aid", treatment_minutes=0, cooperative_first_aid="true",
                   caregiver_actor_id="investigator-3")
    assert client.post(_url(sid), data=second).status_code == 200
    state = _snapshot(client, sid)["character_states"]["investigator-1"]
    assert state["current_hit_points"] == 4
    assert state["wound_treatment"]["history"][-1]["cooperative_first_aid"]
    before = _snapshot(client, sid)
    third = _data(client, sid, method="first_aid", treatment_minutes=0, cooperative_first_aid="true",
                  caregiver_actor_id="investigator-4")
    assert client.post(_url(sid), data=third).status_code == 400
    assert _snapshot(client, sid) == before and calls == []


def test_medicine_clears_major_wound_at_half_hp_and_caps_healing(client: TestClient) -> None:
    sid, _ = _prepare(client, hp=10)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    version = session.state_version
    target = session.participants[0]
    state = session.character_states["investigator-1"]
    state.current_hit_points = target.character.max_hit_points - 1
    state.heavy_wound_active = True
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_high_hp_major_wound")
    assert client.post(_url(sid), data=_data(client, sid)).status_code == 200
    healed = _snapshot(client, sid)["character_states"]["investigator-1"]
    assert healed["current_hit_points"] == target.character.max_hit_points and not healed["heavy_wound_active"]
    assert healed["wound_treatment"]["history"][-1]["hp_delta"] == 1


def test_weekly_extreme_recovery_clears_major_wound_even_below_half_hp() -> None:
    from coc_runner.domain.dice import RollOutcome
    from coc_runner.domain.recovery import resolve_wound_recovery

    result = resolve_wound_recovery(current_hit_points=1, max_hit_points=20, heavy_wound_active=True,
                                    elapsed_days=7, constitution_outcome=RollOutcome.EXTREME_SUCCESS,
                                    recovery_die_results=(1, 1))
    assert result.hp_after == 3 and result.heavy_wound_cleared


def test_legacy_full_hp_major_wound_can_complete_recovery_review(client: TestClient) -> None:
    sid, _ = _prepare(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    version = session.state_version
    target = session.participants[0]
    state = session.character_states["investigator-1"]
    state.current_hit_points = target.character.max_hit_points
    state.heavy_wound_active = True
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_legacy_full_hp")
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert f'action="/app/sessions/{sid}/keeper/wounds/investigator-1/recover"' in keeper
    result = service.record_keeper_wound_recovery(sid, "investigator-1", KeeperWoundRecoveryRequest(
        operator_id="keeper-1", expected_state_version=session.state_version, elapsed_days=7, elapsed_interval_confirmed=True,
    ))
    assert result.recovery.hp_recovered == 0 and not result.recovery.heavy_wound_after


def test_each_missed_stability_hour_requires_its_own_review(client: TestClient) -> None:
    sid, _ = _setup(client)
    assert client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid)).status_code == 200
    for expected in [60, 120]:
        data = _data(client, sid, method="stability_check", roll_total=20, stability_elapsed_minutes=120)
        assert client.post(_url(sid), data=data).status_code == 200
        state = _snapshot(client, sid)["character_states"]["investigator-1"]
        assert state["wound_treatment"]["stability_checked_elapsed_minutes"] == expected
    before = _snapshot(client, sid)
    assert client.post(_url(sid), data=_data(client, sid, method="stability_check", roll_total=20,
                                          stability_elapsed_minutes=120)).status_code == 400
    assert _snapshot(client, sid) == before


@pytest.mark.parametrize("method", ["first_aid", "medicine"])
def test_only_one_push_after_a_failed_ordinary_treatment(client: TestClient, method: str) -> None:
    sid, calls = _prepare(client)
    def data(*, age: int, pushed: bool) -> dict[str, Any]:
        values = _data(client, sid, method=method, injury_age_minutes=age, roll_total=95,
                       treatment_minutes=60 if method == "medicine" else 0, pushed=str(pushed).lower())
        values.pop("healing_roll", None)
        return values
    before = _snapshot(client, sid)
    assert client.post(_url(sid), data=data(age=60, pushed=True)).status_code == 400
    assert _snapshot(client, sid) == before
    assert client.post(_url(sid), data=data(age=60, pushed=False)).status_code == 200
    assert client.post(_url(sid), data=data(age=120 if method == "medicine" else 60, pushed=True)).status_code == 200
    before = _snapshot(client, sid)
    assert client.post(_url(sid), data=data(age=180 if method == "medicine" else 60, pushed=True)).status_code == 400
    assert _snapshot(client, sid) == before and calls == []


def test_manual_injury_time_cannot_reuse_pre_rescue_minutes_for_medicine(client: TestClient) -> None:
    sid, _ = _setup(client)
    first = _data(client, sid, method="first_aid", injury_age_minutes=61, treatment_minutes=0)
    assert client.post(_url(sid), data=first).status_code == 200
    before = _snapshot(client, sid)
    assert client.post(_url(sid), data=_data(client, sid, injury_age_minutes=61)).status_code == 400
    assert _snapshot(client, sid) == before
    assert client.post(_url(sid), data=_data(client, sid, injury_age_minutes=121)).status_code == 200


def test_two_simultaneous_treatments_save_only_one_complete_result(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    sid, calls = _prepare(client)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    load = service._load_keeper_live_control_context
    barrier = Barrier(2)

    def concurrent_load(*args: Any, **kwargs: Any) -> Any:
        result = load(*args, **kwargs)
        barrier.wait(timeout=5)
        return result

    monkeypatch.setattr(service, "_load_keeper_live_control_context", concurrent_load)
    request = KeeperWoundTreatmentRequest(operator_id="keeper-1", expected_state_version=before["state_version"],
        method="medicine", caregiver_actor_id="investigator-2", timing_confirmed=True, treatment_confirmed=True,
        injury_age_minutes=60, same_day=True, treatment_minutes=60, reason="合成并发治疗验证", dice_source="table",
        roll_total=20, healing_roll=3)

    def treat(_: int) -> str:
        try:
            service.record_keeper_wound_treatment(sid, "investigator-1", request)
            return "saved"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(treat, [1, 2])) == ["conflict", "saved"]
    after = _snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["timeline"]) == len(before["timeline"]) + 1
    state = after["character_states"]["investigator-1"]
    assert state["current_hit_points"] == 6 and len(state["wound_treatment"]["history"]) == 1
    assert after["canonical_state"] == before["canonical_state"] and calls == []


def test_saved_treatment_projection_discards_unallowlisted_private_payload(client: TestClient) -> None:
    from coc_runner.api.routes.web_app import _saved_wound_treatment_receipt

    sid, _ = _prepare(client)
    client.post(_url(sid), data=_data(client, sid))
    event = deepcopy(_snapshot(client, sid)["timeline"][-1])
    event["structured_payload"]["private_patient_truth"] = "PRIVATE_SENTINEL"
    event["structured_payload"]["record"]["raw_context"] = "PRIVATE_SENTINEL"
    result = _saved_wound_treatment_receipt([event], event_id=event["event_id"])
    assert result is not None and "PRIVATE_SENTINEL" not in repr(result)
    for invalid in (event | {"is_authoritative": False}, event | {"actor_type": "investigator"},
                    event | {"event_type": "draft_action"}):
        assert _saved_wound_treatment_receipt([invalid], event_id=event["event_id"]) is None
