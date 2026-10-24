from __future__ import annotations

import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import hashlib
import json
from datetime import timedelta
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.combat import FirearmDefenseChoice
from coc_runner.domain.dice import roll_d100
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorNpcDefenseRequest, InvestigatorNpcFightingManeuverDefenseRequest,
    InvestigatorNpcFirearmResponseRequest, InvestigatorNpcAutomaticFireResponseRequest,
    KeeperNpcAttackDeclarationRequest, QueuedKPPrompt, ViewerRole,
)
from coc_runner.domain.npc_attack_cancellation import (
    KeeperNpcAttackCancelRequest, npc_attack_cancellation_choices,
)
from coc_runner.domain.wound_consciousness import KeeperWoundConsciousnessRequest
from tests.test_keeper_supervised_npc_combat import (
    NPC_ID, _declare_attack, _reveal_npc, _start_active_session, _start_combat,
)
from tests.test_keeper_supervised_npc_automatic_fire_sweep import (
    _declaration_request, _respond, _start_sweep_session,
)
from tests.test_keeper_supervised_npc_firearm_combat import (
    NPC_ID as FIREARM_NPC, _start_active_session as _firearm_session,
    _reveal_and_start_combat, _scenario as _firearm_scenario,
)
from tests.test_keeper_supervised_automatic_fire import _automatic_npc_firearm
from tests.test_keeper_supervised_npc_fighting_maneuvers import _start_npc_turn_session, _declare_npc_maneuver
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_web_session_role_access import LOCAL_ORIGIN


ACTOR = 'investigator-1'
KINDS = ('melee', 'maneuver', 'firearm', 'automatic', 'sweep')


def _declared(client: TestClient, kind: str) -> str:
    service = client.app.state.session_service
    if kind == 'melee':
        sid = _start_active_session(client)
        _reveal_npc(client, sid)
        _start_combat(client, sid, starting_actor_id=NPC_ID)
        _declare_attack(client, sid, ACTOR)
    elif kind == 'maneuver':
        sid, version = _start_npc_turn_session(client)
        _declare_npc_maneuver(client, sid, version)
    elif kind == 'sweep':
        sid, version = _start_sweep_session(client)
        service.declare_keeper_npc_automatic_fire_sweep(sid, _declaration_request(version))
    else:
        automatic = kind == 'automatic'
        scenario = _firearm_scenario(firearm_profile=_automatic_npc_firearm()) if automatic else _firearm_scenario()
        sid = _firearm_session(client, scenario=scenario)
        version = _reveal_and_start_combat(client, sid)
        service.declare_keeper_npc_attack(sid, KeeperNpcAttackDeclarationRequest(operator_id='keeper-1',
            npc_id=FIREARM_NPC, target_actor_id=ACTOR, attack_mode='firearm',
            firing_mode='full_auto' if automatic else 'discrete', automatic_rounds=4 if automatic else None,
            expected_state_version=version, declaration_confirmed=True))
    return sid


def _respond_current(client: TestClient, sid: str, kind: str) -> object:
    service = client.app.state.session_service
    common = {'actor_id': ACTOR, 'expected_state_version': service.repository.get(sid).state_version}
    if kind == 'melee':
        return service.resolve_investigator_npc_defense(sid, InvestigatorNpcDefenseRequest(defense_mode='dodge', **common))
    if kind == 'maneuver':
        return service.resolve_investigator_npc_fighting_maneuver_defense(sid,
            InvestigatorNpcFightingManeuverDefenseRequest(defense_mode='counterattack', **common))
    if kind == 'firearm':
        return service.resolve_investigator_npc_firearm_response(sid,
            InvestigatorNpcFirearmResponseRequest(response_mode='do_not_dive', **common))
    if kind == 'automatic':
        return service.resolve_investigator_npc_automatic_fire_response(sid,
            InvestigatorNpcAutomaticFireResponseRequest(response_mode='dive_for_cover', **common))
    return _respond(client, sid, actor_id=ACTOR, response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
        state_version=common['expected_state_version'])


def _cancel_request(client: TestClient, sid: str) -> KeeperNpcAttackCancelRequest:
    state = client.app.state.session_service.repository.get(sid)
    return KeeperNpcAttackCancelRequest(**npc_attack_cancellation_choices(state)[0]['binding'],
        operator_id=state.keeper_id, expected_state_version=state.state_version, cancel_confirmed=True,
        reason='NPC_WITHDRAWAL_PRIVATE 伤势变化后由 Keeper 重新安排现场。')


def _condition(client: TestClient, sid: str, condition: str) -> None:
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    health = state.character_states[ACTOR]
    if condition == 'pending':
        health.current_hit_points = 5
        health.heavy_wound_active = True
        state.progress_state.queued_kp_prompts.append(QueuedKPPrompt(
            prompt_text='伤势变化后先核对意识。', category='combat_follow_up',
            assigned_to=state.keeper_id, combat_actor_id=ACTOR, wound_consciousness_pending=True))
    elif condition == 'unconscious':
        health.is_unconscious = True
    elif condition == 'dying':
        health.is_dying = True
    elif condition == 'rescue':
        health.rescue_window_open = True
    elif condition == 'zero-hp':
        health.current_hit_points = 0
    elif condition == 'dead':
        health.death_confirmed = True
    else:
        raise AssertionError(condition)
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_interrupted_defense')


def _rolls(client: TestClient) -> list[int]:
    calls: list[int] = []
    def roll(target: int, **kwargs: object) -> object:
        calls.append(target)
        return roll_d100(target, **(kwargs | {'seed': 7}))
    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    return calls


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('condition', ('pending', 'unconscious', 'dying', 'rescue', 'zero-hp', 'dead'))
def test_injury_blocks_defense_before_any_dice(client: TestClient, kind: str, condition: str) -> None:
    sid = _declared(client, kind)
    _condition(client, sid, condition)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    calls = _rolls(client)
    with pytest.raises(ConflictError):
        _respond_current(client, sid, kind)
    assert calls == [] and service.repository.get(sid) == before


@pytest.mark.parametrize('kind', KINDS)
def test_keeper_can_withdraw_interrupted_attack_without_changing_health_or_resources(
    client: TestClient, kind: str,
) -> None:
    sid = _declared(client, kind)
    _condition(client, sid, 'unconscious')
    service = client.app.state.session_service
    before = service.repository.get(sid)
    calls = _rolls(client)
    request = _cancel_request(client, sid)
    service.cancel_keeper_npc_attack(sid, request)
    after = service.repository.get(sid)
    assert not npc_attack_cancellation_choices(after)
    assert after.state_version == before.state_version + 1
    assert after.character_states == before.character_states and after.canonical_state == before.canonical_state
    assert after.timeline[:-1] == before.timeline
    assert not after.timeline[-1].structured_payload['attack_dice_rolled']
    assert 'NPC_WITHDRAWAL_PRIVATE' not in after.timeline[-1].model_dump_json()
    expected = before.combat_context.model_copy(deep=True)
    if kind == 'maneuver': expected.pending_npc_fighting_maneuver = None
    else: expected.pending_npc_attack = None
    assert after.combat_context == expected and calls == []
    request.expected_state_version = after.state_version
    with pytest.raises(ConflictError):
        service.cancel_keeper_npc_attack(sid, request)
    assert service.repository.get(sid) == after


def test_partial_sweep_withdrawal_preserves_private_rolls_and_forfeited_action(client: TestClient) -> None:
    sid = _declared(client, 'sweep')
    service = client.app.state.session_service
    calls = _rolls(client)
    result = _respond_current(client, sid, 'sweep')
    assert not result.resolution_completed and len(calls) == 1
    _condition(client, sid, 'unconscious')
    before = service.repository.get(sid)
    retained = before.combat_context.pending_npc_attack.sweep_targets[0].model_dump(mode='json')
    service.cancel_keeper_npc_attack(sid, _cancel_request(client, sid))
    after = service.repository.get(sid)
    assert after.timeline[:len(before.timeline)] == before.timeline and after.character_states == before.character_states
    assert after.combat_context.forfeited_action_counts == before.combat_context.forfeited_action_counts
    assert after.combat_context.forfeited_action_counts[ACTOR] == 1
    assert after.audit_log[-1].details['retained_defense_responses'] == [retained]
    assert len(calls) == 1
    peer = service.get_session_view(sid, viewer_id='investigator-2', viewer_role=ViewerRole.INVESTIGATOR)
    owner = service.get_session_view(sid, viewer_id=ACTOR, viewer_role=ViewerRole.INVESTIGATOR)
    assert 'retained_defense_responses' not in peer.model_dump_json()
    assert 'NPC_WITHDRAWAL_PRIVATE' not in peer.model_dump_json()
    assert not any(e.structured_payload.get('control_type') == 'investigator_npc_automatic_fire_sweep_response_pending'
                   for e in peer.visible_events)
    assert any(e.structured_payload.get('control_type') == 'investigator_npc_automatic_fire_sweep_response_pending'
               for e in owner.visible_events)
    saved = [e for e in owner.visible_events
             if e.structured_payload.get('control_type') == 'keeper_withdrawn_npc_defense_record']
    assert len(saved) == 1 and saved[0].structured_payload['dodge_roll'] == retained['dodge_roll']
    assert not any(e.structured_payload.get('control_type') == 'keeper_withdrawn_npc_defense_record'
                   for e in peer.visible_events)


def test_successful_wound_con_check_reenables_original_defense(client: TestClient) -> None:
    sid = _declared(client, 'melee')
    _condition(client, sid, 'pending')
    service = client.app.state.session_service
    before = service.repository.get(sid)
    calls = _rolls(client)
    prompt = next(p for p in before.progress_state.queued_kp_prompts if p.wound_consciousness_pending)
    service.record_keeper_wound_consciousness(sid, ACTOR, KeeperWoundConsciousnessRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        prompt_id=prompt.prompt_id, check_confirmed=True))
    current = service.repository.get(sid)
    assert not current.character_states[ACTOR].is_unconscious
    assert current.character_states[ACTOR].heavy_wound_active
    assert current.combat_context.pending_npc_attack == before.combat_context.pending_npc_attack
    _respond_current(client, sid, 'melee')
    assert len(calls) == 3
    assert service.repository.get(sid).combat_context.pending_npc_attack is None


@pytest.mark.parametrize('corruption', ('missing-source', 'ambiguous-source'))
def test_withdrawal_does_not_guess_missing_or_ambiguous_npc_source(client: TestClient, corruption: str) -> None:
    sid = _declared(client, 'melee')
    service = client.app.state.session_service
    request = _cancel_request(client, sid)
    state = service.repository.get(sid)
    source = next(e for e in state.timeline if e.created_at == request.declared_at)
    if corruption == 'missing-source': state.timeline.remove(source)
    else: state.timeline.append(source.model_copy(update={'event_id': 'event-ambiguous-npc'}, deep=True))
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_inconsistent_npc_source')
    before = service.repository.get(sid)
    request.expected_state_version = before.state_version
    with pytest.raises(ConflictError, match='唯一核对'):
        service.cancel_keeper_npc_attack(sid, request)
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('change', ('version', 'context', 'time', 'target', 'npc', 'confirmation'))
def test_withdrawal_requires_exact_declaration_binding(client: TestClient, change: str) -> None:
    sid = _declared(client, 'melee')
    request = _cancel_request(client, sid)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    if change == 'version': request.expected_state_version = 1
    elif change == 'context': request.context_id = 'different-combat'
    elif change == 'time': request.declared_at += timedelta(seconds=1)
    elif change == 'target': request.target_actor_ids = ['investigator-2']
    elif change == 'npc': request.npc_id = 'npc.wrong'
    else: request.cancel_confirmed = False
    with pytest.raises((ValueError, ConflictError)):
        service.cancel_keeper_npc_attack(sid, request)
    assert service.repository.get(sid) == before


def test_keeper_web_withdrawal_is_scoped_and_refresh_safe(table: Table) -> None:
    assert _submit(table, 'npcs/npc.fog_harbor.he/state', {'stance': '守住窄道',
        'known_to_investigators': 'true', 'present_in_current_scene': 'true',
        'public_note': '贺凛举棍拦路。', 'update_confirmed': 'true'}).status_code == 303
    assert _submit(table, 'combat/start', {'npc_actor_id': 'npc.fog_harbor.he',
        'npc_distance_feet': 3, 'starting_actor_id': 'npc.fog_harbor.he'}).status_code == 303
    assert _submit(table, 'combat/npc-attack/declare', {'npc_id': 'npc.fog_harbor.he',
        'target_actor_id': ACTOR, 'declaration_confirmed': 'true'}).status_code == 303
    _condition(table[1], table[3], 'pending')
    request = _cancel_request(table[1], table[3])
    values = request.model_dump(mode='json', exclude_none=True)
    values['target_actor_ids'] = json.dumps(values['target_actor_ids'])
    before = _state(table)
    calls = _rolls(table[1])
    for index, player in enumerate(table[2], 1):
        player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}')
        denied = player.post(f'/app/sessions/{table[3]}/keeper/npc-conflict-action/cancel', data=values,
            headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert denied.status_code == 403
    own = table[2][0].get(f'/app/sessions/{table[3]}/investigator/{ACTOR}')
    assert '当前无法提交战斗防御' in own.text
    assert '/npc-defense"' not in own.text
    bad_origin = table[1].post(f'/app/sessions/{table[3]}/keeper/npc-conflict-action/cancel',
        data=values, headers={'origin': 'https://untrusted.invalid'}, follow_redirects=False)
    assert bad_origin.status_code == 403 and _state(table) == before
    response = _submit(table, 'npc-conflict-action/cancel', values)
    assert response.status_code == 303
    after = _state(table)
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    for _ in range(2):
        page = table[1].get(response.headers['location'])
        assert page.status_code == 200 and '原声明与已有防御记录保留' in page.text
    assert _state(table) == after and hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    assert calls == []
    for index, player in enumerate(table[2], 1):
        page = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}')
        assert 'NPC_WITHDRAWAL_PRIVATE' not in page.text


def test_keeper_cancel_competing_with_defense_can_only_execute_once(client: TestClient) -> None:
    sid = _declared(client, 'melee')
    request = _cancel_request(client, sid)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    calls = _rolls(client)
    barrier = Barrier(2)
    def run(cancel: bool) -> bool:
        barrier.wait(timeout=10)
        try:
            if cancel: service.cancel_keeper_npc_attack(sid, request)
            else: _respond_current(client, sid, 'melee')
            return True
        except (ValueError, ConflictError):
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, (True, False)))
    assert sum(results) == 1
    assert service.repository.get(sid).state_version == before.state_version + 1
    assert len(calls) == (0 if results[0] else 2)


def test_legacy_naive_declaration_stays_readable_without_guessing_a_timestamp(client: TestClient) -> None:
    sid = _declared(client, 'melee')
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    pending = state.combat_context.pending_npc_attack
    pending.created_at = pending.created_at.replace(tzinfo=None)
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_legacy_naive_npc_declaration')
    before = service.repository.get(sid)
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert page.status_code == 200 and '原声明时间缺少时区' in page.text
    assert '/keeper/npc-conflict-action/cancel"' not in page.text
    assert service.repository.get(sid) == before


def test_last_sweep_response_rechecks_an_earlier_defender_before_new_dice(client: TestClient) -> None:
    sid, version = _start_sweep_session(client)
    service = client.app.state.session_service
    service.declare_keeper_npc_automatic_fire_sweep(sid, _declaration_request(version))
    calls = _rolls(client)
    for actor in ('investigator-1', 'investigator-2'):
        result = _respond(client, sid, actor_id=actor, response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=service.repository.get(sid).state_version)
        assert not result.resolution_completed
    _condition(client, sid, 'unconscious')
    before = service.repository.get(sid)
    with pytest.raises(ConflictError):
        _respond(client, sid, actor_id='investigator-3', response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
            state_version=before.state_version)
    assert calls == [] and service.repository.get(sid) == before
