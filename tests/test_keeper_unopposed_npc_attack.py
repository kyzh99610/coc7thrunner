from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import hashlib

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, roll_d100
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.unopposed_npc_attack import KeeperUnopposedNpcAttackRequest, unopposed_attack_choices
from tests.test_injury_aware_defense import _condition, _declared, _cancel_request
from tests.test_keeper_supervised_npc_combat import _use_rolls
from tests.test_keeper_supervised_npc_firearm_combat import (
    _start_active_session, _scenario, _reveal_and_start_combat,
)
from tests.test_keeper_supervised_automatic_fire import _automatic_npc_firearm
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_web_session_role_access import LOCAL_ORIGIN
from tests.test_wound_consciousness import _injure, _check, _roller, NPC as FOG_NPC


ACTOR = 'investigator-1'


def _request(client: TestClient, sid: str, **changes: object) -> KeeperUnopposedNpcAttackRequest:
    state = client.app.state.session_service.repository.get(sid)
    combat = state.combat_context
    pending = combat.pending_npc_attack
    source = next((e.event_id for e in state.timeline if pending and e.created_at == pending.created_at
                   and e.structured_payload.get('control_type') == 'keeper_npc_attack_declaration'), None)
    values = dict(operator_id=state.keeper_id, expected_state_version=state.state_version,
        context_id=combat.started_at.isoformat(), round_number=combat.round_number,
        npc_id=combat.current_actor_id, target_actor_id=ACTOR, source_declaration_event_id=source,
        attack_mode=pending.attack_mode if pending else 'melee',
        firing_mode=pending.firing_mode if pending else 'discrete', shot_count=pending.shot_count if pending else 1,
        automatic_rounds=pending.automatic_rounds if pending else None,
        unable_defense_confirmed=True, attack_confirmed=True,
        reason='UNOPPOSED_PRIVATE 主持人核对当前昏迷状态并明确处理这次攻击。')
    return KeeperUnopposedNpcAttackRequest(**(values | changes))


@pytest.mark.parametrize('kind', ('melee', 'firearm', 'automatic'))
def test_pending_attack_can_be_resolved_without_inventing_a_player_defense(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    sid = _declared(client, kind)
    _condition(client, sid, 'unconscious')
    service = client.app.state.session_service
    before = service.repository.get(sid)
    calls: list[int] = []
    def roll(value: int, **kwargs: object) -> D100Roll:
        calls.append(value)
        return roll_d100(value, **(kwargs | {'seed': 7}))
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 1)
    result = service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid))
    after = service.repository.get(sid)
    assert result.defense_roll is None and len(calls) == 1
    assert result.final_damage > 0 and after.character_states[ACTOR].is_unconscious
    assert after.character_states[ACTOR].current_hit_points == result.hp_after
    assert after.combat_context.pending_npc_attack is None and after.combat_context.current_turn_action_recorded
    assert after.timeline[:len(before.timeline)] == before.timeline
    receipt = after.timeline[-1]
    assert receipt.actor_id == after.keeper_id and receipt.actor_type == 'keeper'
    assert receipt.structured_payload['player_decision_made'] is False
    assert receipt.structured_payload['defense_roll'] is None
    assert 'UNOPPOSED_PRIVATE' not in receipt.model_dump_json()
    assert '"target":' not in receipt.model_dump_json()


@pytest.mark.parametrize('total,hit', ((95, True), (100, False)))
def test_helpless_melee_roll_still_reports_real_grade_but_only_fumble_misses(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, hit: bool,
) -> None:
    sid = _declared(client, 'melee')
    _condition(client, sid, 'unconscious')
    _use_rolls(client, total)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 2)
    result = client.app.state.session_service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid))
    assert result.strikes[0].attack_roll.total == total and result.success is hit
    assert result.final_damage == (2 if hit else 0)
    assert result.strikes[0].bullets_fired == 0 and result.strikes[0].bullets_hit == 0


def test_keeper_can_waive_only_melee_attack_roll_without_fabricating_success_grade(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _declared(client, 'melee')
    _condition(client, sid, 'unconscious')
    def no_roll(*args: object, **kwargs: object) -> object:
        raise AssertionError('No attack or defense dice permitted in this explicit Keeper mode')
    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=no_roll)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 2)
    result = client.app.state.session_service.resolve_keeper_unopposed_npc_attack(sid,
        _request(client, sid, attack_roll_mode='keeper_no_roll'))
    assert result.success and result.strikes[0].attack_roll is None
    assert not result.strikes[0].extreme_damage_applied and result.final_damage == 2


@pytest.mark.parametrize('condition', ('awake', 'pending', 'dead', 'zero-hp'))
def test_pending_consciousness_is_not_a_license_to_skip_player_defense(
    client: TestClient, condition: str,
) -> None:
    sid = _declared(client, 'melee')
    if condition != 'awake': _condition(client, sid, condition)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ConflictError):
        service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('change', ({'attack_confirmed': False}, {'unable_defense_confirmed': False},
    {'expected_state_version': 1}, {'context_id': 'different-battle'}, {'target_actor_id': 'investigator-2'},
    {'source_declaration_event_id': None}, {'round_number': 99}, {'npc_id': 'npc.wrong'}))
def test_unopposed_resolution_requires_current_exact_binding(client: TestClient, change: dict[str, object]) -> None:
    sid = _declared(client, 'melee')
    _condition(client, sid, 'unconscious')
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises((ValueError, ConflictError)):
        service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid, **change))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('mode,shots,rounds', (('discrete', 3, None), ('burst', 1, 3), ('full_auto', 1, 8)))
def test_fresh_unopposed_firearm_attack_uses_card_rate_ammo_and_no_defense(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, mode: str, shots: int, rounds: int | None,
) -> None:
    firearm = _automatic_npc_firearm(rate='1(3)or3连射or全自动')
    sid = _start_active_session(client, scenario=_scenario(firearm_profile=firearm))
    _reveal_and_start_combat(client, sid)
    _condition(client, sid, 'unconscious')
    _use_rolls(client, 30, 30, 30)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 1)
    service = client.app.state.session_service
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert ('name="shot_count"' in page) and ('name="automatic_rounds" min="3" max="20"' in page)
    request = _request(client, sid, attack_mode='firearm', firing_mode=mode, shot_count=shots, automatic_rounds=rounds)
    result = service.resolve_keeper_unopposed_npc_attack(sid, request)
    after = service.repository.get(sid)
    assert result.rounds_fired == (shots if mode == 'discrete' else rounds)
    assert after.canonical_state.npc_runtime[request.npc_id].firearm_loaded_ammo == 20 - result.rounds_fired
    assert result.defense_roll is None and after.character_states[ACTOR].is_unconscious
    with pytest.raises(ConflictError):
        service.resolve_keeper_unopposed_npc_attack(sid, request)


def test_reaching_zero_hp_opens_keeper_rescue_without_auto_death_or_impossible_con(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _declared(client, 'melee')
    _condition(client, sid, 'pending')
    _condition(client, sid, 'unconscious')
    _use_rolls(client, 30)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 7)
    service = client.app.state.session_service
    result = service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid))
    state = service.repository.get(sid)
    health = state.character_states[ACTOR]
    assert result.hp_after == 0 and health.is_unconscious and health.is_dying and health.rescue_window_open
    assert not health.death_confirmed and not state.progress_state.queued_kp_prompts[-1].wound_consciousness_pending


def test_cancel_and_unopposed_resolution_from_two_keeper_tabs_cannot_both_run(client: TestClient) -> None:
    sid = _declared(client, 'melee')
    _condition(client, sid, 'unconscious')
    service = client.app.state.session_service
    cancel = _cancel_request(client, sid)
    attack = _request(client, sid)
    before = service.repository.get(sid)
    _use_rolls(client, 100)
    barrier = Barrier(2)
    def run(resolve: bool) -> bool:
        barrier.wait(timeout=10)
        try:
            if resolve: service.resolve_keeper_unopposed_npc_attack(sid, attack)
            else: service.cancel_keeper_npc_attack(sid, cancel)
            return True
        except (ValueError, ConflictError):
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, (True, False)))
    assert sum(results) == 1 and service.repository.get(sid).state_version == before.state_version + 1


def test_browser_path_requires_keeper_and_never_replays_on_refresh(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = _injure(table, monkeypatch)
    for _ in range(6):
        if _state(table).combat_context.round_number == 2 and _state(table).combat_context.current_actor_id == FOG_NPC:
            break
        assert _submit(table, 'combat/advance', {}).status_code == 303
    assert _submit(table, 'combat/npc-attack/declare', {'npc_id': FOG_NPC,
        'target_actor_id': ACTOR, 'declaration_confirmed': 'true'}).status_code == 303
    _roller(table, 1)
    assert _check(table, pid).status_code == 303
    request = _request(table[1], table[3], attack_roll_mode='keeper_no_roll')
    payload = request.model_dump(mode='json', exclude_none=True)
    page = table[1].get(f'/app/sessions/{table[3]}/keeper')
    assert '主持人决定：对方没法防' in page.text
    assert '对方没法防，先处理这次攻击' in page.text
    assert '调查员1 尚需回应已保存的攻击或战技' not in page.text
    path = f'/app/sessions/{table[3]}/keeper/combat/unopposed-attack'
    before = _state(table)
    for player in table[2]:
        assert player.post(path, data=payload, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 403
    denied = table[1].post(path, data=payload, headers={'origin': 'https://untrusted.invalid'}, follow_redirects=False)
    assert denied.status_code == 403 and _state(table) == before
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 1)
    response = _submit(table, 'combat/unopposed-attack', payload)
    assert response.status_code == 303
    after = _state(table)
    assert after.character_states[ACTOR].current_hit_points == 4
    assert after.character_states[ACTOR].is_unconscious
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    for _ in range(2):
        page = table[1].get(response.headers['location'])
        assert page.status_code == 200
    assert _state(table) == after and hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    for index, player in enumerate(table[2], 1):
        page = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}')
        assert 'UNOPPOSED_PRIVATE' not in page.text
        assert 'keeper/combat/unopposed-attack' not in page.text


@pytest.mark.parametrize('total,expected,extra', ((30, 3, False), (5, 7, True)))
def test_npc_melee_armor_and_extreme_damage_apply_on_ordinary_defense_path(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, expected: int, extra: bool,
) -> None:
    sid = _declared(client, 'melee')
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.participants[0].character.armor_value = 2
    npc = next(n for n in state.scenario.npcs if n.npc_id == state.combat_context.current_actor_id)
    npc.combat_profile.damage_expression = '1d4+db'
    npc.combat_profile.melee_impaling = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_reviewed_npc_knife_and_armor')
    damage_calls: list[str] = []
    def damage(expression: str, **kwargs: object) -> int:
        damage_calls.append(expression)
        return 1 if expression == '1d4' else 5
    monkeypatch.setattr(service_module, 'roll_damage_expression', damage)
    _use_rolls(client, total, 99)
    from coc_runner.domain.models import InvestigatorNpcDefenseRequest
    result = service.resolve_investigator_npc_defense(sid, InvestigatorNpcDefenseRequest(
        actor_id=ACTOR, defense_mode='dodge', expected_state_version=state.state_version))
    assert result.final_damage == expected
    assert result.extreme_damage_applied is extra and result.impaling_extra_damage_applied is extra
    assert damage_calls == (['1d4'] if extra else ['1d4+db'])


def test_new_hit_does_not_clear_an_existing_major_wound(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _declared(client, 'melee')
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[ACTOR].heavy_wound_active = True
    state.character_states[ACTOR].current_hit_points = 5
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_existing_major_wound')
    _use_rolls(client, 30, 99)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: 1)
    from coc_runner.domain.models import InvestigatorNpcDefenseRequest
    service.resolve_investigator_npc_defense(sid, InvestigatorNpcDefenseRequest(
        actor_id=ACTOR, defense_mode='dodge', expected_state_version=state.state_version))
    after = service.repository.get(sid).character_states[ACTOR]
    assert after.current_hit_points == 4 and after.heavy_wound_active


@pytest.mark.parametrize('total,malfunction', ((95, False), (100, True)))
def test_unopposed_firearm_failure_is_not_an_automatic_hit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, malfunction: bool,
) -> None:
    sid = _declared(client, 'firearm')
    _condition(client, sid, 'unconscious')
    _use_rolls(client, total)
    def no_damage(*args: object, **kwargs: object) -> int:
        raise AssertionError('A missed or malfunctioning firearm must not roll damage')
    monkeypatch.setattr(service_module, 'roll_damage_expression', no_damage)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    result = service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid))
    after = service.repository.get(sid)
    runtime = after.canonical_state.npc_runtime[after.combat_context.current_actor_id]
    assert not result.success and result.final_damage == 0 and result.rounds_fired == 1
    assert result.malfunctioned is malfunction and runtime.firearm_malfunctioned is malfunction
    assert runtime.firearm_loaded_ammo == 5
    assert after.character_states[ACTOR].current_hit_points == before.character_states[ACTOR].current_hit_points


@pytest.mark.parametrize('total,damage,expected_rounds', ((30, 20, 1), (100, 1, 1)))
def test_discrete_sequence_stops_at_zero_hp_or_malfunction(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, damage: int, expected_rounds: int,
) -> None:
    sid = _start_active_session(client)
    _reveal_and_start_combat(client, sid)
    _condition(client, sid, 'unconscious')
    _use_rolls(client, total)
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *args, **kwargs: damage)
    service = client.app.state.session_service
    result = service.resolve_keeper_unopposed_npc_attack(sid,
        _request(client, sid, attack_mode='firearm', shot_count=3))
    state = service.repository.get(sid)
    assert result.rounds_fired == expected_rounds and len(result.strikes) == 1
    assert state.canonical_state.npc_runtime[state.combat_context.current_actor_id].firearm_loaded_ammo == 5
    assert not state.character_states[ACTOR].death_confirmed


@pytest.mark.parametrize('invalid', ('waive-gun-roll', 'ammo', 'range', 'missing-distance', 'hidden-npc', 'absent-target'))
def test_invalid_fresh_attack_fails_before_any_dice(client: TestClient, invalid: str) -> None:
    from coc_runner.domain.models import ParticipantAttendanceState
    sid = _start_active_session(client)
    _reveal_and_start_combat(client, sid)
    _condition(client, sid, 'unconscious')
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    npc_id = state.combat_context.current_actor_id
    runtime = state.canonical_state.npc_runtime[npc_id]
    if invalid == 'ammo':
        runtime.firearm_loaded_ammo = 0
    elif invalid == 'range':
        state.combat_context.participant_npc_distance_feet[ACTOR][npc_id] = 12000
    elif invalid == 'missing-distance':
        state.combat_context.participant_npc_distance_feet[ACTOR].pop(npc_id)
    elif invalid == 'hidden-npc':
        runtime.known_to_investigators = False
        runtime.visible_to = []
    elif invalid == 'absent-target':
        state.participant_attendance[ACTOR] = ParticipantAttendanceState(actor_id=ACTOR, status='absent',
            updated_by_operator_id=state.keeper_id, absence_reason='本次玩家缺席')
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='test_invalid_unopposed_attack')
    def no_roll(*args: object, **kwargs: object) -> object:
        raise AssertionError('Invalid requests must not reach the dice backend')
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=no_roll)
    before = service.repository.get(sid)
    with pytest.raises((ValueError, ConflictError)):
        service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid, attack_mode='firearm',
            attack_roll_mode='keeper_no_roll' if invalid == 'waive-gun-roll' else 'roll'))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('kind', ('sweep', 'maneuver'))
def test_individual_unopposed_attack_cannot_bypass_other_pending_responses(client: TestClient, kind: str) -> None:
    sid = _declared(client, kind)
    _condition(client, sid, 'unconscious')
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert unopposed_attack_choices(before) == []
    with pytest.raises(ConflictError):
        service.resolve_keeper_unopposed_npc_attack(sid, _request(client, sid))
    assert service.repository.get(sid) == before


def test_explicit_impaling_profile_survives_editor_workcopy_and_export() -> None:
    from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
    from coc_runner.domain.scenario_authoring import export_authored_draft
    from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
    from tests.test_authored_npc_combat_preparation import authored
    draft = authored('unarmed')
    draft.npcs[0].combat_profile.damage_expression = '1d4+db'
    draft.npcs[0].combat_profile.melee_impaling = True
    fields = draft_form_values(draft)
    assert fields['npc_1_melee_impaling'] == 'true'
    workcopy = ScenarioWorkCopy.model_validate_json(ScenarioWorkCopy(fields=fields).model_dump_json())
    restored = parse_draft(workcopy.fields)
    assert restored == draft
    assert export_authored_draft(restored.compile('e' * 32)) == draft
    assert restored.npcs[0].combat_profile.melee_impaling_extra_expression == '1d4'


def test_impaling_cannot_be_inferred_from_name_or_constant_damage() -> None:
    from pydantic import ValidationError
    from coc_runner.domain.npc_combat_profile import ScenarioNpcCombatProfile
    from tests.test_authored_npc_combat_preparation import authored
    payload = authored('unarmed').npcs[0].combat_profile.model_dump(exclude_computed_fields=True)
    payload['attack_label'] = '匕首'
    assert not ScenarioNpcCombatProfile.model_validate(payload).melee_impaling
    with pytest.raises(ValidationError):
        ScenarioNpcCombatProfile.model_validate(payload | {'melee_impaling': True, 'damage_expression': '3+db'})
