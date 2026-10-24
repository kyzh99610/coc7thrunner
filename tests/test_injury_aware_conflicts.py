from __future__ import annotations

from datetime import timedelta
import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.chase import ChaseActionType, ChaseFirearmMode, ChaseRulesProfile
from coc_runner.domain.dice import roll_d100
from coc_runner.domain.combat_investigation import ordinary_combat_action_slot
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_activity import InvestigatorActionUnavailable
from coc_runner.domain.models import (
    InvestigatorChaseActionRequest, InvestigatorFirearmAimRequest, InvestigatorFirearmReloadRequest,
    InvestigatorNpcFirearmAttackRequest, InvestigatorNpcMeleeAttackRequest,
    InvestigatorNpcFightingManeuverRequest, KeeperNpcMeleeDefenseRequest,
    KeeperNpcFightingManeuverDefenseRequest,
    QueuedKPPrompt, StartChaseRequest, InvestigatorChaseNpcMeleeAttackRequest,
    KeeperChaseNpcMeleeDefenseRequest,
)
from coc_runner.domain.pending_attack_cancellation import (
    KeeperPendingAttackCancelRequest, pending_attack_choices, validate_pending_attack_cancellation,
)
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_positioned_chase_firearm_conflict import (
    _prepare_active_chase, _declare as _declare_chase, _resolve as _resolve_chase,
    _start_active_session as _start_chase_session, NPC_ID as CHASE_NPC,
)
from tests.test_positioned_chase_melee_conflict import _reach_quarry_with_one_action, NPC_ID as MELEE_QUARRY
from tests.test_web_session_role_access import LOCAL_ORIGIN
from tests.test_wound_consciousness import ACTOR, NPC, _check, _injure, _roller


def _combat(table: Table, monkeypatch: pytest.MonkeyPatch, condition: str) -> str:
    pid = _injure(table, monkeypatch)
    for _ in range(6):
        if _state(table).combat_context.current_actor_id == ACTOR:
            break
        assert _submit(table, 'combat/advance', {}).status_code == 303
    assert _state(table).combat_context.current_actor_id == ACTOR
    if condition != 'pending':
        _roller(table, 7 if condition == 'awake' else 1)
        assert _check(table, pid).status_code == 303
    return pid


def _request(table: Table, **changes: object) -> KeeperPendingAttackCancelRequest:
    state = _state(table)
    choice = pending_attack_choices(state)[0]
    return KeeperPendingAttackCancelRequest(**(dict(choice['binding']) | {
        'operator_id': state.keeper_id, 'expected_state_version': state.state_version,
        'cancel_confirmed': True, 'reason': 'KEEPER_CANCEL_REASON_角色伤势变化，先撤回未掷骰声明。',
    } | changes))


def _declare(table: Table, kind: str) -> None:
    service = table[0].state.session_service
    values = dict(actor_id=ACTOR, target_npc_id=NPC, expected_state_version=_state(table).state_version)
    if kind == 'melee':
        service.declare_investigator_npc_melee_attack(table[3], InvestigatorNpcMeleeAttackRequest(**values))
    else:
        service.declare_investigator_npc_fighting_maneuver(table[3], InvestigatorNpcFightingManeuverRequest(
            effect='knock_down', **values))


def _collapse(table: Table) -> None:
    state = _state(table)
    version = state.state_version
    state.character_states[ACTOR].is_unconscious = True
    state.state_version += 1
    table[0].state.session_service.repository.save(state, expected_version=version, reason='test_interrupted_attack')


@pytest.mark.parametrize('condition', ['pending', 'asleep'])
@pytest.mark.parametrize('kind', ['aim', 'reload', 'firearm', 'melee', 'maneuver', 'ordinary-slot'])
def test_combat_actions_respect_saved_condition_before_spending_or_rolling(
    table: Table, monkeypatch: pytest.MonkeyPatch, condition: str, kind: str,
) -> None:
    _combat(table, monkeypatch, condition)
    before = _state(table)
    calls = _roller(table, 7)
    service = table[0].state.session_service
    common = dict(actor_id=ACTOR, expected_state_version=before.state_version)
    weapon = before.participants[0].character.weapons[0].weapon_id
    expected_error = (InvestigatorActionUnavailable, ValueError) if kind == 'ordinary-slot' else InvestigatorActionUnavailable
    with pytest.raises(expected_error):
        if kind == 'aim':
            service.aim_investigator_firearm(table[3], InvestigatorFirearmAimRequest(
                target_npc_id=NPC, weapon_id=weapon, **common))
        elif kind == 'reload':
            service.reload_investigator_firearm(table[3], InvestigatorFirearmReloadRequest(weapon_id=weapon, **common))
        elif kind == 'firearm':
            service.perform_investigator_npc_firearm_attack(table[3], InvestigatorNpcFirearmAttackRequest(
                target_npc_id=NPC, weapon_id=weapon, **common))
        elif kind in {'melee', 'maneuver'}:
            _declare(table, kind)
        else:
            ordinary_combat_action_slot(before, ACTOR)
    assert calls == [] and _state(table) == before


def test_actual_consciousness_result_reenables_current_combat_action(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid = _combat(table, monkeypatch, 'pending')
    _roller(table, 7)
    assert _check(table, pid).status_code == 303
    assert _state(table).character_states[ACTOR].heavy_wound_active
    calls = _roller(table, 7)
    _declare(table, 'melee')
    assert _state(table).combat_context.pending_investigator_npc_melee_attack is not None
    assert calls == []


@pytest.mark.parametrize('kind', ['melee', 'maneuver'])
def test_actor_collapsing_after_declaration_can_be_cancelled_without_hiding_history(
    table: Table, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, kind)
    _collapse(table)
    before = _state(table)
    service = table[0].state.session_service
    calls = _roller(table, 7)
    with pytest.raises(InvestigatorActionUnavailable):
        if kind == 'melee':
            service.resolve_keeper_npc_melee_defense(table[3], KeeperNpcMeleeDefenseRequest(
                operator_id=before.keeper_id, npc_id=NPC, defense_mode='dodge', response_confirmed=True,
                expected_state_version=before.state_version))
        else:
            service.resolve_keeper_npc_fighting_maneuver_defense(table[3], KeeperNpcFightingManeuverDefenseRequest(
                operator_id=before.keeper_id, npc_id=NPC, defense_mode='dodge', response_confirmed=True,
                expected_state_version=before.state_version))
    assert _state(table) == before and calls == []
    request = _request(table)
    service.cancel_keeper_pending_attack(table[3], request)
    after = _state(table)
    assert pending_attack_choices(after) == []
    assert after.timeline[:-1] == before.timeline and after.character_states == before.character_states
    assert after.canonical_state == before.canonical_state
    expected_combat = before.combat_context.model_copy(deep=True)
    field = 'pending_investigator_npc_melee_attack' if kind == 'melee' else 'pending_investigator_npc_fighting_maneuver'
    setattr(expected_combat, field, None)
    assert after.combat_context == expected_combat
    assert 'KEEPER_CANCEL_REASON' not in after.timeline[-1].model_dump_json()
    assert after.audit_log[-1].details['reason'] == request.reason
    with pytest.raises(ConflictError):
        service.cancel_keeper_pending_attack(table[3], request)
    assert _state(table) == after and calls == []
    assert _submit(table, 'combat/advance', {}).status_code == 303
    assert _state(table).combat_context.current_actor_id != ACTOR


@pytest.mark.parametrize('change', ['version', 'timestamp', 'actor', 'confirmation', 'extra-field'])
def test_cancel_form_binding_is_exact_and_cannot_change_any_other_state(
    table: Table, monkeypatch: pytest.MonkeyPatch, change: str,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, 'melee')
    request = _request(table)
    values = request.model_dump(mode='json', exclude_none=True)
    if change == 'version': values['expected_state_version'] = 1
    elif change == 'timestamp': values['declared_at'] = (request.declared_at + timedelta(seconds=1)).isoformat()
    elif change == 'actor': values['actor_id'] = 'investigator-2'
    elif change == 'confirmation': values['cancel_confirmed'] = False
    else: values['roll_total'] = 1
    before = _state(table)
    response = _submit(table, 'conflict-action/cancel', values)
    assert response.status_code in {400, 409}
    assert _state(table) == before


def test_cancel_is_keeper_only_refresh_safe_and_reason_never_reaches_players(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, 'melee')
    payload = _request(table).model_dump(mode='json', exclude_none=True)
    table[1].get(f'/app/sessions/{table[3]}/keeper')
    denied = table[1].post(f'/app/sessions/{table[3]}/keeper/conflict-action/cancel', data=payload,
        headers={'origin': 'https://untrusted.invalid'}, follow_redirects=False)
    assert denied.status_code == 403
    for i, player in enumerate(table[2], 1):
        player.get(f'/app/sessions/{table[3]}/investigator/investigator-{i}')
        denied = player.post(f'/app/sessions/{table[3]}/keeper/conflict-action/cancel', data=payload,
            headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert denied.status_code == 403
    result = _submit(table, 'conflict-action/cancel', payload)
    assert result.status_code == 303
    state = _state(table)
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    for _ in range(2):
        page = table[1].get(result.headers['location'])
        assert page.status_code == 200
        assert '尚未掷骰的攻击声明；原声明和历史仍保留' in page.text
    assert _state(table) == state and hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    for i, player in enumerate(table[2], 1):
        page = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{i}')
        assert 'KEEPER_CANCEL_REASON' not in page.text


def test_mid_chase_collapse_blocks_movement_and_cancels_unrolled_firearm_without_ap_refund(client: TestClient) -> None:
    sid, version = _prepare_active_chase(client)
    _declare_chase(client, sid, version, mode=ChaseFirearmMode.STOP_AND_SHOOT)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[ACTOR].is_unconscious = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_chase_injury')
    before = service.repository.get(sid)
    def no_dice(*args: object, **kwargs: object) -> object:
        raise AssertionError('An incapacitated actor must not roll')
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=no_dice)
    with pytest.raises(InvestigatorActionUnavailable):
        _resolve_chase(client, sid, before.state_version)
    choice = pending_attack_choices(before)[0]['binding']
    service.cancel_keeper_pending_attack(sid, KeeperPendingAttackCancelRequest(**choice,
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        cancel_confirmed=True, reason='伤者先接受救助，不再执行未掷骰射击。'))
    after = service.repository.get(sid)
    assert after.chase_context.pending_investigator_npc_firearm_attack is None
    assert after.chase_context.pursuers == before.chase_context.pursuers
    assert after.character_states == before.character_states
    with pytest.raises((ValueError, InvestigatorActionUnavailable)):
        service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(actor_id=ACTOR,
            action_type=ChaseActionType.MOVE, expected_state_version=after.state_version))
    assert service.repository.get(sid) == after


@pytest.mark.parametrize('corruption', ['missing-source', 'ambiguous-source'])
def test_cancellation_never_guesses_a_missing_or_ambiguous_declaration(
    table: Table, monkeypatch: pytest.MonkeyPatch, corruption: str,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, 'melee')
    request = _request(table)
    state = _state(table)
    source = next(e for e in state.timeline if e.created_at == request.declared_at and e.actor_id == ACTOR)
    if corruption == 'missing-source':
        state.timeline.remove(source)
    else:
        state.timeline.append(source.model_copy(update={'event_id': 'event-ambiguous-declaration'}, deep=True))
    with pytest.raises(ConflictError, match='唯一核对'):
        validate_pending_attack_cancellation(state, request)


def test_old_binding_with_fresh_version_cannot_cancel_a_new_attack(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, 'melee')
    request = _request(table)
    service = table[0].state.session_service
    service.cancel_keeper_pending_attack(table[3], request)
    _declare(table, 'melee')
    before = _state(table)
    request.expected_state_version = before.state_version
    with pytest.raises(ConflictError, match='声明或冲突轮次已经变化'):
        service.cancel_keeper_pending_attack(table[3], request)
    assert _state(table) == before


def test_cancellation_receipt_uses_exact_target_even_with_same_timestamp(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, 'melee')
    request = _request(table)
    service = table[0].state.session_service
    state = _state(table)
    source = next(e for e in state.timeline if e.created_at == request.declared_at and e.actor_id == ACTOR)
    decoy = source.model_copy(update={
        'event_id': 'event-other-target-same-time',
        'structured_payload': source.structured_payload | {'target_npc_id': 'npc-other-target'},
    }, deep=True)
    state.timeline.insert(state.timeline.index(source), decoy)
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_same_time_other_target')
    request.expected_state_version = state.state_version
    service.cancel_keeper_pending_attack(table[3], request)
    receipt = _state(table).timeline[-1]
    assert receipt.structured_payload['source_declaration_event_id'] == source.event_id
    assert receipt.visibility_scope == source.visibility_scope
    assert receipt.visible_to == source.visible_to


def test_chase_setup_waits_for_wound_check_without_blocking_a_healthy_companion(client: TestClient) -> None:
    sid, version = _start_chase_session(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, StartChaseRequest(operator_id='keeper-1', quarry_id=CHASE_NPC,
        quarry_movement_rate=7, pursuer_actor_ids=[ACTOR, 'investigator-2'],
        rules_profile=ChaseRulesProfile.POSITIONED_COC7, expected_state_version=version))
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[ACTOR].current_hit_points = 5
    state.character_states[ACTOR].heavy_wound_active = True
    prompt = QueuedKPPrompt(prompt_text='先核对伤势再决定能否起跑。', category='combat_follow_up',
        assigned_to=state.keeper_id, combat_actor_id=ACTOR, wound_consciousness_pending=True)
    state.progress_state.queued_kp_prompts.append(prompt)
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_pending_wound_during_chase_setup')
    calls = []
    def roll(target: int, **kwargs: object) -> object:
        calls.append(target)
        return roll_d100(target, **(kwargs | {'seed': 7}))
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    before = service.repository.get(sid)
    with pytest.raises(InvestigatorActionUnavailable):
        service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(actor_id=ACTOR,
            action_type=ChaseActionType.SPEED_CHECK, expected_state_version=before.state_version))
    assert calls == [] and service.repository.get(sid) == before
    service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(actor_id='investigator-2',
        action_type=ChaseActionType.SPEED_CHECK, expected_state_version=before.state_version))
    assert len(calls) == 1
    current = service.repository.get(sid)
    result = client.post(f'/app/sessions/{sid}/keeper/wounds/{ACTOR}/consciousness', data={
        'operator_id': current.keeper_id, 'prompt_id': prompt.prompt_id,
        'expected_state_version': current.state_version, 'check_confirmed': 'true',
    }, follow_redirects=False)
    assert result.status_code == 303
    current = service.repository.get(sid)
    service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(actor_id=ACTOR,
        action_type=ChaseActionType.SPEED_CHECK, expected_state_version=current.state_version))
    assert len(calls) == 3


def test_contact_melee_declaration_can_be_cancelled_without_erasing_caught_candidate(client: TestClient) -> None:
    sid, version = _reach_quarry_with_one_action(client)
    service = client.app.state.session_service
    service.declare_investigator_chase_npc_melee_attack(sid, InvestigatorChaseNpcMeleeAttackRequest(
        actor_id=ACTOR, expected_state_version=version))
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[ACTOR].is_unconscious = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_chase_contact_injury')
    before = service.repository.get(sid)
    with pytest.raises(InvestigatorActionUnavailable):
        service.resolve_keeper_chase_npc_melee_defense(sid, KeeperChaseNpcMeleeDefenseRequest(
            operator_id=before.keeper_id, npc_id=MELEE_QUARRY, defense_mode='dodge',
            response_confirmed=True, expected_state_version=before.state_version))
    binding = pending_attack_choices(before)[0]['binding']
    service.cancel_keeper_pending_attack(sid, KeeperPendingAttackCancelRequest(**binding,
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        cancel_confirmed=True, reason='先照护受伤调查员，追上候选仍由 Keeper 后续决定。'))
    expected = before.chase_context.model_copy(deep=True)
    expected.pending_investigator_npc_melee_attack = None
    assert service.repository.get(sid).chase_context == expected


def test_cancel_and_resolution_from_competing_keeper_tabs_cannot_both_execute(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _combat(table, monkeypatch, 'awake')
    _declare(table, 'melee')
    service = table[0].state.session_service
    request = _request(table)
    before = _state(table)
    calls = _roller(table, 7)
    barrier = Barrier(2)
    def act(cancel: bool) -> bool:
        barrier.wait(timeout=10)
        try:
            if cancel:
                service.cancel_keeper_pending_attack(table[3], request)
            else:
                service.resolve_keeper_npc_melee_defense(table[3], KeeperNpcMeleeDefenseRequest(
                    operator_id=before.keeper_id, npc_id=NPC, defense_mode='dodge', response_confirmed=True,
                    expected_state_version=before.state_version))
            return True
        except (ValueError, ConflictError):
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(act, (True, False)))
    assert sum(results) == 1
    after = _state(table)
    assert after.state_version == before.state_version + 1
    assert pending_attack_choices(after) == []
    assert len(calls) == (0 if results[0] else 2)
