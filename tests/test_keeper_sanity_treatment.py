from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperSanityTreatmentRequest, KeeperSanityTreatmentRulingRequest, ViewerRole
from coc_runner.main import create_app
from tests.test_keeper_sanity_condition import _setup, _confirm, _transition
from tests.test_supervised_san_check_workflow import _create_active_session, _snapshot, _session, _request_san_check
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _request(client, sid, keeper, **extra):
    return KeeperSanityTreatmentRequest.model_validate({
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "method": "psychoanalysis", "month": "1987-11", "month_confirmed": True, "treatment_confirmed": True,
        "therapist_id": "私密医生甲", "therapist_skill": 50, "dice_source": "table", "roll_total": 20,
        "effect_roll": 3, "reason": "人工确认本游戏月完整的私密疗程", **extra,
    })


def _treat(client, sid, keeper, actor, **extra):
    client.app.state.session_service.record_keeper_sanity_treatment(sid, actor, _request(client, sid, keeper, **extra))


def _care(client, sid, keeper, actor, **extra):
    _treat(client, sid, keeper, actor, **{"method": "private_care", "therapist_id": None, "therapist_skill": None,
           "effect_roll": None, "recovery_roll": 1, **extra})


def _indefinite(client, monkeypatch):
    sid, keeper, actors, prompt = _setup(client, monkeypatch, "indefinite")
    _confirm(client, sid, keeper, actors[0], prompt, "indefinite")
    _transition(client, sid, keeper, actors[0], operation="finish_bout")
    return sid, keeper, actors


def test_therapy_is_private_caps_san_and_does_not_trigger_other_world_effects(client):
    sid, keeper, actors = _create_active_session(client, 4)
    before = _snapshot(client, sid)
    _treat(client, sid, keeper, actors[0], reason='<script>完整的私密疗程</script>')
    after = _snapshot(client, sid)
    state = after["character_states"][actors[0]]
    assert state["current_sanity"] == before["character_states"][actors[0]]["current_sanity"] + 3
    assert len(state["sanity_treatment"]["history"]) == 1
    for key in ("scenario", "canonical_state", "progress_state", "draft_actions", "reviewed_actions", "behavior_memory"):
        assert after[key] == before[key]
    assert after["character_states"][actors[1]] == before["character_states"][actors[1]]
    receipt = after["authoritative_actions"][-1]
    assert receipt["visibility_scope"] == "investigator_private" and receipt["visible_to"] == [actors[0]]
    assert receipt["applied_effects"] == [] and receipt["applied_beat_transitions"] == []
    assert "sanity_loss_period" not in state
    assert "&lt;script&gt;" in client.get(f"/app/sessions/{sid}/keeper").text
    assert '<script>完整的私密疗程</script>' not in client.get(f"/app/sessions/{sid}/keeper").text
    for actor in actors[1:]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert "私密医生甲" not in view.model_dump_json()
        assert "完整的私密疗程" not in client.get(f"/app/sessions/{sid}/investigator/{actor}").text
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, sid) == after
        with pytest.raises(ValueError):
            _treat(restarted, sid, keeper, actors[0])


def test_successful_care_requires_separate_source_bound_keeper_recovery(client, monkeypatch):
    sid, keeper, actors = _indefinite(client, monkeypatch)
    before = _snapshot(client, sid)["character_states"][actors[0]]
    _care(client, sid, keeper, actors[0])
    after = _snapshot(client, sid)["character_states"][actors[0]]
    assert after["current_sanity"] == before["current_sanity"] + 3
    assert after["sanity_loss_period"] == before["sanity_loss_period"]
    assert after["sanity_condition"] == before["sanity_condition"]
    record = after["sanity_treatment"]["history"][-1]
    assert "根据护理回执确认康复" in client.get(f"/app/sessions/{sid}/keeper").text
    with pytest.raises(ValueError):
        _transition(client, sid, keeper, actors[0], operation="recover", recovery_basis="monthly_care", treatment_record_id="missing")
    _transition(client, sid, keeper, actors[0], operation="recover", recovery_basis="monthly_care", treatment_record_id=record["record_id"])
    final = _snapshot(client, sid)["character_states"][actors[0]]
    assert final["current_sanity"] == after["current_sanity"]
    assert final["sanity_condition"]["phase"] == "recovered"
    assert final["sanity_condition"]["recovery_basis"] == "monthly_care"
    owner_page = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text
    assert "本次康复检定成功（以当前疯狂状态为准）" in owner_page
    assert "康复检定成功，仍待 Keeper 确认" not in owner_page
    with pytest.raises(ValueError):
        _transition(client, sid, keeper, actors[0], operation="recover", recovery_basis="monthly_care", treatment_record_id=record["record_id"])


def test_therapy_never_cures_indefinite_and_invalidates_old_care_check(client, monkeypatch):
    sid, keeper, actors = _indefinite(client, monkeypatch)
    _care(client, sid, keeper, actors[0])
    record = _snapshot(client, sid)["character_states"][actors[0]]["sanity_treatment"]["history"][-1]
    _treat(client, sid, keeper, actors[0])
    assert _snapshot(client, sid)["character_states"][actors[0]]["sanity_condition"]["phase"] == "underlying"
    with pytest.raises(ValueError):
        _transition(client, sid, keeper, actors[0], operation="recover", recovery_basis="monthly_care", treatment_record_id=record["record_id"])


def test_care_refusal_next_month_and_third_month(client, monkeypatch):
    sid, keeper, actors = _indefinite(client, monkeypatch)
    _treat(client, sid, keeper, actors[0], method="private_care", therapist_id=None, therapist_skill=None, roll_total=96, effect_roll=6)
    loss = _snapshot(client, sid)["character_states"][actors[0]]["sanity_loss_period"]["loss_total"]
    _care(client, sid, keeper, actors[0], month="1987-12", recovery_roll=None)
    state = _snapshot(client, sid)["character_states"][actors[0]]
    assert not state["sanity_treatment"]["history"][-1]["resolution"]["recovery_check_allowed"]
    assert state["sanity_loss_period"]["loss_total"] == loss
    _care(client, sid, keeper, actors[0], month="1988-01")
    assert _snapshot(client, sid)["character_states"][actors[0]]["sanity_treatment"]["history"][-1]["resolution"]["clinical_recovery_suggested"]


def test_institution_refusal_requires_explicit_override_and_preserves_record(client, monkeypatch):
    sid, keeper, actors = _indefinite(client, monkeypatch)
    _treat(client, sid, keeper, actors[0], method="institution", therapist_id=None, therapist_skill=None, roll_total=100, effect_roll=6)
    before = _snapshot(client, sid)["character_states"][actors[0]]
    with pytest.raises(ValueError):
        _treat(client, sid, keeper, actors[0], month="1987-12")
    request = KeeperSanityTreatmentRulingRequest(operator_id=keeper,
                expected_state_version=_snapshot(client, sid)["state_version"], ruling_confirmed=True,
                reason="团内人工明确例外裁定更换护理方案后允许继续恢复")
    client.app.state.session_service.override_keeper_sanity_treatment_suspension(sid, actors[0], request)
    after = _snapshot(client, sid)["character_states"][actors[0]]
    assert after["current_sanity"] == before["current_sanity"]
    assert after["sanity_condition"] == before["sanity_condition"]
    assert after["sanity_treatment"]["history"] == before["sanity_treatment"]["history"]
    assert not after["sanity_treatment"]["recovery_suspended"]
    with pytest.raises(ValueError):
        _care(client, sid, keeper, actors[0])
    _treat(client, sid, keeper, actors[0], month="1987-12")


def test_therapy_fumble_queues_source_bound_int_and_terminates_therapist(client, monkeypatch):
    from tests.test_supervised_san_int_check import _post, _use_fixed_san_roll
    sid, keeper, actors = _create_active_session(client, 2)
    _treat(client, sid, keeper, actors[0], roll_total=100, effect_roll=6)
    snapshot = _snapshot(client, sid)
    prompt = snapshot["progress_state"]["queued_kp_prompts"][-1]
    assert prompt["san_loss_applied"] == 6
    assert prompt["source_action_id"] == snapshot["authoritative_actions"][-1]["action_id"]
    _use_fixed_san_roll(client, monkeypatch, total=20, loss=6)
    assert _post(client, sid, prompt["prompt_id"], actors[0]).status_code == 303
    _confirm(client, sid, keeper, actors[0], prompt, "temporary")
    with pytest.raises(ValueError):
        _treat(client, sid, keeper, actors[0], month="1987-12")


def test_treatment_int_fact_never_changes_world_pressure_or_reveals_wildcard_clues(client, monkeypatch):
    from coc_runner.domain.models import ScenarioClue, ClueDiscoveryTrigger
    from tests.test_supervised_san_int_check import _post, _use_fixed_san_roll
    sid, keeper, actors = _create_active_session(client, 2)
    _treat(client, sid, keeper, actors[0], roll_total=100, effect_roll=6)
    service = client.app.state.session_service
    session = _session(client, sid)
    version = session.state_version
    session.scenario.clues.append(ScenarioClue(
        clue_id="unrelated-treatment-evidence", title="与治疗无关的隐藏证据", text="不可因规则回执公开。",
        discovery_triggers=[ClueDiscoveryTrigger(action_types=[], reveal_to="party")],
    ))
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_unrelated_hidden_clue")
    before = _snapshot(client, sid)
    prompt = before["progress_state"]["queued_kp_prompts"][-1]
    _use_fixed_san_roll(client, monkeypatch, total=20, loss=6)
    assert _post(client, sid, prompt["prompt_id"], actors[0]).status_code == 303
    after = _snapshot(client, sid)
    for key in ("canonical_state", "progress_state", "scenario", "character_states", "draft_actions", "reviewed_actions", "behavior_memory"):
        assert after[key] == before[key], key
    assert after["authoritative_actions"][-1]["applied_effects"] == []
    assert after["authoritative_actions"][-1]["applied_beat_transitions"] == []


@pytest.mark.parametrize("variant", ["wrong_keeper", "stale", "unconfirmed", "month_unconfirmed", "pending_san", "self_therapy", "actor_skill"])
def test_preflight_failures_do_not_save_or_roll(client, monkeypatch, variant):
    sid, keeper, actors = _create_active_session(client, 2)
    if variant == "pending_san":
        _request_san_check(client, sid, keeper, actors[0])
    extra = {"dice_source": "server", "roll_total": None, "effect_roll": None}
    extra.update({
        "wrong_keeper": {"operator_id": actors[1]}, "stale": {"expected_state_version": 1},
        "unconfirmed": {"treatment_confirmed": False}, "month_unconfirmed": {"month_confirmed": False},
        "self_therapy": {"therapist_id": actors[0]}, "actor_skill": {"therapist_id": actors[1], "therapist_skill": 99},
    }.get(variant, {}))
    before = _snapshot(client, sid)
    def forbidden_roll(*args):
        pytest.fail("preflight must not roll dice")
    monkeypatch.setattr(client.app.state.session_service, "_roll_development_die", forbidden_roll)
    with pytest.raises((ValueError, PermissionError, ConflictError)):
        _treat(client, sid, keeper, actors[0], **extra)
    assert _snapshot(client, sid) == before


@pytest.mark.parametrize("kind", ["temporary", "indefinite", "permanent"])
def test_bout_or_permanent_blocks_treatment(client, monkeypatch, kind):
    sid, keeper, actors, prompt = _setup(client, monkeypatch, kind)
    _confirm(client, sid, keeper, actors[0], prompt, kind)
    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        _treat(client, sid, keeper, actors[0])
    assert _snapshot(client, sid) == before


def test_server_dice_are_bounded_and_duplicate_does_not_roll_again(client, monkeypatch):
    sid, keeper, actors = _create_active_session(client, 1)
    calls = []
    def fixed(sides):
        calls.append(sides)
        return 20 if sides == 100 else 3
    monkeypatch.setattr(client.app.state.session_service, "_roll_development_die", fixed)
    _treat(client, sid, keeper, actors[0], dice_source="server", roll_total=None, effect_roll=None)
    assert calls == [100, 3]
    with pytest.raises(ValueError):
        _treat(client, sid, keeper, actors[0], dice_source="server", roll_total=None, effect_roll=None)
    assert calls == [100, 3]


def test_concurrent_month_consumed_once_and_failed_save_is_atomic(client, monkeypatch):
    sid, keeper, actors = _create_active_session(client, 1)
    service = client.app.state.session_service
    request = _request(client, sid, keeper)
    before = _snapshot(client, sid)
    original = service.repository.save
    barrier = Barrier(2)
    def simultaneous_save(*args, **kwargs):
        barrier.wait(timeout=15)
        return original(*args, **kwargs)
    monkeypatch.setattr(service.repository, "save", simultaneous_save)
    def submit():
        try:
            service.record_keeper_sanity_treatment(sid, actors[0], request)
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == ["conflict", "saved"]
    monkeypatch.setattr(service.repository, "save", original)
    after = _snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["authoritative_actions"]) == len(before["authoritative_actions"]) + 1
    def fail_save(*args, **kwargs):
        raise ConflictError("injected conflict")
    monkeypatch.setattr(service.repository, "save", fail_save)
    with pytest.raises(ConflictError):
        _treat(client, sid, keeper, actors[0], month="1987-12")
    assert _snapshot(client, sid) == after


def test_real_network_role_gate_form_and_private_error_page(client):
    sid, keeper, actors = _create_active_session(client, 2)
    path = f"/app/sessions/{sid}/keeper/investigators/{actors[0]}/sanity-treatment"
    data = _request(client, sid, keeper).model_dump(exclude_none=True)
    data.update(month_confirmed="true", treatment_confirmed="true")
    with closing(_network_client(client.app)) as peer:
        assert peer.get(f"/app/sessions/{sid}/join").status_code == 200
        assert peer.post(f"/app/sessions/{sid}/join", data={"code": client.app.state.session_role_access.code_for(sid, actors[1])},
                         headers={"Origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        forbidden = peer.post(path, data=data, headers={"Origin": LOCAL_ORIGIN})
        assert forbidden.status_code == 403 and "私密医生甲" not in forbidden.text
    assert client.post(path, data={**data, "expected_state_version": ""}).status_code in {400, 409, 422}
    assert client.post(path, data=data, follow_redirects=False).status_code == 303
    assert client.post(path, data=data, follow_redirects=False).status_code == 409


def test_treatment_month_and_restrictions_follow_up_and_restart(client, monkeypatch):
    from tests.test_keeper_supervised_follow_up_session import _create_source, _follow_up_payload, _resolve_source, KEEPER_ID
    from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest, KeeperPromptStatus, UpdateKeeperPromptRequest
    sid = _create_source(client, include_ai=False)
    _treat(client, sid, KEEPER_ID, "investigator-1", roll_total=100, effect_roll=6)
    treatment = _snapshot(client, sid)["character_states"]["investigator-1"]["sanity_treatment"]
    prompt = _snapshot(client, sid)["progress_state"]["queued_kp_prompts"][-1]
    client.app.state.session_service.update_keeper_prompt_status(sid, prompt["prompt_id"], UpdateKeeperPromptRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client, sid)["state_version"], status=KeeperPromptStatus.DISMISSED,
    ))
    source = _resolve_source(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/follow-up", json=_follow_up_payload(source))
    assert response.status_code == 201, response.text
    child = response.json()["session_id"]
    state = _snapshot(client, child)
    assert state["character_states"]["investigator-1"]["sanity_treatment"] == treatment
    client.app.state.session_service.update_keeper_session_lifecycle(child, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, expected_state_version=state["state_version"], target_status=SessionStatus.ACTIVE))
    with TestClient(create_app(client.app.state.settings)) as restarted:
        with pytest.raises(ValueError):
            _treat(restarted, child, KEEPER_ID, "investigator-1", month="1987-12")


def test_loss_to_zero_has_private_permanent_handoff_not_negative_san(client, monkeypatch):
    sid, keeper, actors = _create_active_session(client, 1)
    service = client.app.state.session_service
    session = _session(client, sid)
    old_version = session.state_version
    session.character_states[actors[0]].current_sanity = 2
    session.state_version += 1
    service.repository.save(session, expected_version=old_version, reason="test_low_san")
    _treat(client, sid, keeper, actors[0], roll_total=100, effect_roll=6)
    snapshot = _snapshot(client, sid)
    prompt = snapshot["progress_state"]["queued_kp_prompts"][-1]
    assert prompt["san_loss_applied"] == 2 and prompt["san_current_sanity"] == 0
    _confirm(client, sid, keeper, actors[0], prompt, "permanent")
    assert _snapshot(client, sid)["character_states"][actors[0]]["sanity_condition"]["kind"] == "permanent"


def test_institution_success_failure_and_no_effect_remain_distinct(client, monkeypatch):
    sid, keeper, actors = _indefinite(client, monkeypatch)
    _treat(client, sid, keeper, actors[0], method="institution", therapist_id=None, therapist_skill=None,
           roll_total=50, effect_roll=2, recovery_roll=100)
    state = _snapshot(client, sid)["character_states"][actors[0]]
    assert state["sanity_condition"]["phase"] == "underlying"
    assert not state["sanity_treatment"]["history"][-1]["resolution"]["clinical_recovery_suggested"]
    _treat(client, sid, keeper, actors[0], method="institution", therapist_id=None, therapist_skill=None,
           month="1987-12", roll_total=51, effect_roll=None)
    after = _snapshot(client, sid)["character_states"][actors[0]]
    assert after["current_sanity"] == state["current_sanity"]
    assert after["sanity_treatment"]["history"][-1]["resolution"]["outcome"] == "no_effect"


def test_skill_mastery_cannot_bypass_suspended_san_recovery(client):
    from coc_runner.application.dice_execution import LocalDiceExecutionBackend
    from coc_runner.domain.sanity_treatment import SanityTreatmentState
    from coc_runner.domain.models import InvestigatorSkillCheckRequest, InvestigatorSkillDevelopmentRequest
    from tests.test_investigator_development_workflow import (
        _start_session, _scripted_roller, _scripted_development_roller, _pause_session, _open_phase,
    )
    sid = _start_session(client, mastery_skill=True)
    service = client.app.state.session_service
    session = _session(client, sid)
    version = session.state_version
    session.character_states["investigator-1"].sanity_treatment = SanityTreatmentState(recovery_suspended=True)
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_confirmed_recovery_suspension")
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([20]))
    service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="密码分析", expected_state_version=session.state_version))
    _pause_session(client, sid)
    opened = _open_phase(client, sid)
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([97]))
    service.development_die_roller = _scripted_development_roller([(10, 3), (6, 4), (6, 5)])
    grown = service.perform_investigator_skill_development(sid, InvestigatorSkillDevelopmentRequest(
        actor_id="investigator-1", skill_name="密码分析", expected_state_version=opened.state_version))
    assert grown.record.skill_after == 92 and grown.record.sanity_recovered == 0
    assert _snapshot(client, sid)["character_states"]["investigator-1"]["current_sanity"] == 60
