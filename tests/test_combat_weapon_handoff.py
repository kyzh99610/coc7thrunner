from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.canonical_state import FightingManeuverEffectState
from coc_runner.domain.combat import CombatActorKind
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, KeeperCombatWeaponTransferRequest, ParticipantAttendanceState,
    InvestigatorNpcFirearmAttackRequest, InvestigatorFirearmReloadRequest, KeeperNpcStateRequest,
    PendingDamageContext, PendingNpcAttack, SessionStatus, StartCombatContextRequest, ViewerRole,
)
from coc_runner.domain.weapon_transfer import WEAPON_TRANSFER, plan_combat_weapon_transfer
from coc_runner.main import create_app
from tests.test_keeper_weapon_transfer import (
    DEST, MELEE_ID, PEER, SOURCE, WEAPON_ID, _request, _setup,
)
from tests.test_session_import import KEEPER_ID
from tests.test_keeper_supervised_firearm_combat import NPC_ID
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _start(client: TestClient, *, acting: str = SOURCE) -> str:
    sid = _setup(client, same_template=True, second_scene=True)
    service = client.app.state.session_service
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        starting_actor_id=acting,
    ))
    return sid


def _combat_request(client: TestClient, sid: str, **changes: Any) -> dict[str, Any]:
    state = client.app.state.session_service.repository.get(sid)
    return {
        **_request(client, sid), 'source_actor_id': SOURCE,
        'combat_action_actor_id': state.combat_context.current_actor_id,
        'reach_confirmed': True, 'full_action_confirmed': True,
        'reason': '玩家声明取用或递交同伴武器，Keeper 已确认可直接接触并占用完整行动。',
        **changes,
    }


def _transfer(client: TestClient, sid: str, **changes: Any) -> Any:
    return client.post(f'/sessions/{sid}/keeper/combat/weapon-transfer',
                       json=_combat_request(client, sid, **changes))


@pytest.mark.parametrize('acting', [SOURCE, DEST])
@pytest.mark.parametrize('kind,weapon_id', [('firearm', WEAPON_ID), ('melee', MELEE_ID)])
def test_give_or_take_consumes_only_declaring_actors_full_action_and_is_restart_safe(
    client: TestClient, acting: str, kind: str, weapon_id: str,
) -> None:
    sid = _start(client, acting=acting)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    result = _transfer(client, sid, weapon_kind=kind, weapon_id=weapon_id)
    assert result.status_code == 201, result.text
    after = service.repository.get(sid)
    expected_combat = before.combat_context.model_copy(update={'current_turn_action_recorded': True})
    assert after.combat_context == expected_combat
    assert after.state_version == before.state_version + 1
    assert result.json()['combat_action_consumed'] is True
    assert result.json()['combat_action_actor_id'] == acting
    assert result.json()['combat_round_number'] == 1
    assert '完整行动' in result.json()['message']
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert after.timeline[-1].structured_payload['combat_action_actor_id'] == acting
    assert after.timeline[-1].visible_to == [SOURCE, DEST]
    assert after.canonical_state == before.canonical_state
    assert after.investigator_scenes == before.investigator_scenes
    for actor in (SOURCE, DEST, PEER, 'investigator-4'):
        assert after.character_states[actor].current_hit_points == before.character_states[actor].current_hit_points
        assert after.character_states[actor].inventory == before.character_states[actor].inventory
    if kind == 'firearm':
        moved = after.character_states[DEST].weapon_states[result.json()['destination_weapon_id']]
        assert (moved.loaded_ammo, moved.reserve_ammo, moved.malfunctioned) == (3, 2, True)
        assert moved.aimed_target_npc_id is None
        assert after.character_states[DEST].weapon_states[WEAPON_ID] == before.character_states[DEST].weapon_states[WEAPON_ID]
    assert _transfer(client, sid).status_code == 400
    assert service.repository.get(sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after


def test_receiver_can_take_unconscious_companions_gun_without_healing_or_clearing_fault(client: TestClient) -> None:
    sid = _start(client, acting=DEST)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[SOURCE].is_unconscious = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_companion_unconscious')
    result = _transfer(client, sid)
    assert result.status_code == 201, result.text
    after = service.repository.get(sid)
    assert after.character_states[SOURCE].is_unconscious
    assert '从 调查员1 处取用' in after.timeline[-1].text
    assert after.character_states[DEST].weapon_states[result.json()['destination_weapon_id']].malfunctioned
    assert after.combat_context.current_actor_id == DEST
    assert after.combat_context.current_turn_action_recorded


@pytest.mark.parametrize('changes,status', [
    ({'reach_confirmed': False}, 400), ({'full_action_confirmed': False}, 400),
    ({'transfer_confirmed': False}, 400), ({'combat_action_actor_id': PEER}, 400),
    ({'combat_action_actor_id': DEST}, 400), ({'destination_actor_id': SOURCE}, 400),
    ({'operator_id': SOURCE}, 403), ({'expected_state_version': 1}, 409),
    ({'reason': '   '}, 422),
])
def test_confirmation_wrong_actor_stale_and_missing_reason_leave_state_unchanged(
    client: TestClient, changes: dict[str, Any], status: int,
) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert _transfer(client, sid, **changes).status_code == status
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('case', [
    'used', 'forfeited', 'bad_index', 'npc_slot', 'observer', 'other_scene',
    'absent_source', 'absent_dest', 'unconscious_source', 'unconscious_dest',
    'zero_hp', 'restrain', 'disarm', 'damage', 'pending_attack', 'inactive',
])
def test_combat_plan_rejects_unavailable_or_inconsistent_state_without_mutation(client: TestClient, case: str) -> None:
    sid = _start(client)
    state = client.app.state.session_service.repository.get(sid)
    combat = state.combat_context
    if case == 'used':
        combat.current_turn_action_recorded = True
    elif case == 'forfeited':
        combat.forfeited_action_counts[SOURCE] = 1
    elif case == 'bad_index':
        combat.current_turn_index = len(combat.turn_order)
    elif case == 'npc_slot':
        combat.turn_order[combat.current_turn_index].actor_kind = CombatActorKind.NPC
    elif case == 'observer':
        combat.participant_actor_ids.remove(DEST)
    elif case == 'other_scene':
        state.investigator_scenes[DEST] = state.scenario.scenes[1].model_copy(deep=True)
    elif case in {'absent_source', 'absent_dest'}:
        actor = SOURCE if case == 'absent_source' else DEST
        state.participant_attendance[actor] = ParticipantAttendanceState(
            actor_id=actor, status='absent', absence_reason='测试缺席', updated_by_operator_id=KEEPER_ID,
        )
    elif case in {'unconscious_source', 'unconscious_dest'}:
        state.character_states[SOURCE if case == 'unconscious_source' else DEST].is_unconscious = True
    elif case == 'zero_hp':
        state.character_states[SOURCE].current_hit_points = 0
    elif case in {'restrain', 'disarm'}:
        state.character_states[SOURCE].fighting_maneuver_effects = [FightingManeuverEffectState(
            effect_id='effect-block', effect=case, effect_label='测试状态',
            subject_label='测试武器' if case == 'disarm' else None,
            source_actor_id=PEER, source_actor_name='同伴', applied_round=1,
            applied_at=datetime.now(timezone.utc),
        )]
    elif case == 'damage':
        state.character_states[PEER].pending_damage_context = PendingDamageContext(
            source_actor_id=SOURCE, target_actor_id=PEER, target_display_name='同伴',
            attack_mode='melee', attack_label='待结算伤害',
        )
    elif case == 'pending_attack':
        combat.pending_npc_attack = PendingNpcAttack(
            npc_id='npc-test', npc_display_name='对手', target_actor_id=SOURCE,
            target_display_name='调查员1', attack_label='斗殴', declared_by_operator_id=KEEPER_ID, round_number=1,
        )
    else:
        state.status = SessionStatus.PAUSED
    before = state.model_dump_json()
    with pytest.raises(ValueError):
        plan_combat_weapon_transfer(
            state, source_actor_id=SOURCE, destination_actor_id=DEST,
            weapon_kind='firearm', weapon_id=WEAPON_ID, combat_action_actor_id=SOURCE,
            reach_confirmed=True, full_action_confirmed=True,
        )
    assert state.model_dump_json() == before


def test_chase_and_no_battle_fail_closed(client: TestClient) -> None:
    sid = _setup(client)
    state = client.app.state.session_service.repository.get(sid)
    with pytest.raises(ValueError, match='战斗'):
        plan_combat_weapon_transfer(
            state, source_actor_id=SOURCE, destination_actor_id=DEST,
            weapon_kind='firearm', weapon_id=WEAPON_ID, combat_action_actor_id=SOURCE,
            reach_confirmed=True, full_action_confirmed=True,
        )
    from tests.test_supervised_chase_workflow import _start_active_chase_session, _start_chase
    chase_sid, version = _start_active_chase_session(client)
    _start_chase(client, chase_sid, version)
    state.chase_context = client.app.state.session_service.repository.get(chase_sid).chase_context
    combat_sid = _start(client)
    state.combat_context = client.app.state.session_service.repository.get(combat_sid).combat_context
    with pytest.raises(ValueError, match='追逐'):
        plan_combat_weapon_transfer(
            state, source_actor_id=SOURCE, destination_actor_id=DEST,
            weapon_kind='firearm', weapon_id=WEAPON_ID, combat_action_actor_id=SOURCE,
            reach_confirmed=True, full_action_confirmed=True,
        )


def test_only_current_action_is_consumed_and_keeper_must_advance_before_next_action(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    payload = _combat_request(client, sid)
    assert _transfer(client, sid).status_code == 201
    after = service.repository.get(sid)
    assert client.post(f'/sessions/{sid}/keeper/combat/weapon-transfer', json=payload).status_code == 409
    html = client.get(f'/app/sessions/{sid}/keeper').text
    assert '战斗装备交接' in html and '本次战斗行动已经使用' in html
    assert f'action="/app/sessions/{sid}/keeper/combat/weapon-transfer"' not in html
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
        operator_id=KEEPER_ID, expected_state_version=after.state_version,
    ))
    advanced = service.repository.get(sid)
    assert not advanced.combat_context.current_turn_action_recorded
    assert advanced.combat_context.current_actor_id != SOURCE


def test_atomic_save_failure_and_concurrent_transfer_do_not_split_custody_and_action(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    request = KeeperCombatWeaponTransferRequest(**_combat_request(client, sid))
    before = service.repository.get(sid)
    save = service._save_session
    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError('synthetic_save_failure')
    monkeypatch.setattr(service, '_save_session', fail)
    with pytest.raises(RuntimeError, match='synthetic_save_failure'):
        service.transfer_keeper_combat_weapon(sid, request)
    assert service.repository.get(sid) == before
    barrier = Barrier(2)
    def synchronize(*args: Any, **kwargs: Any):
        barrier.wait(timeout=10)
        return save(*args, **kwargs)
    monkeypatch.setattr(service, '_save_session', synchronize)
    def transfer() -> str:
        try:
            service.transfer_keeper_combat_weapon(sid, request)
            return 'saved'
        except ConflictError:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: transfer(), range(2))) == ['conflict', 'saved']
    after = service.repository.get(sid)
    assert after.combat_context.current_turn_action_recorded
    assert not after.participants[0].character.weapons
    assert len(after.participants[1].character.weapons) == 2
    assert len([a for a in after.authoritative_actions if a.structured_action.get('type') == WEAPON_TRANSFER]) == 1


def test_web_form_is_explicit_escaped_and_keeps_private_receipt_scoped(client: TestClient) -> None:
    sid = _start(client, acting=DEST)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.participants[0].character.weapons[0].name = '<script>secret_weapon</script>'
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_escaping')
    html = client.get(f'/app/sessions/{sid}/keeper').text
    assert '战斗装备交接' in html and '从 调查员1 处取用' in html
    assert '&lt;script&gt;secret_weapon&lt;/script&gt;' in html
    assert '<script>secret_weapon' not in html
    for name in ('reach_confirmed', 'full_action_confirmed', 'transfer_confirmed'):
        assert f'name="{name}" value="true" required' in html
    payload = _combat_request(client, sid)
    for name in ('reach_confirmed', 'full_action_confirmed', 'transfer_confirmed'):
        payload[name] = 'true'
    response = client.post(f'/app/sessions/{sid}/keeper/combat/weapon-transfer', data=payload)
    assert response.status_code == 200, response.text
    assert '已占用第 1 轮完整行动' in response.text
    after = service.repository.get(sid)
    for actor in (SOURCE, DEST, PEER, 'investigator-4'):
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        visible_ids = {event.event_id for event in view.visible_events}
        assert (after.timeline[-1].event_id in visible_ids) == (actor in {SOURCE, DEST})
        if actor in {PEER, 'investigator-4'}:
            assert 'secret_weapon' not in view.model_dump_json()


def test_network_role_and_origin_cannot_be_bypassed_by_confirmations(client: TestClient) -> None:
    sid = _start(client)
    app = client.app
    access = app.state.session_role_access
    access.reserve(sid)
    before = app.state.session_service.repository.get(sid)
    with ExitStack() as stack:
        keeper, player, stranger = [stack.enter_context(_network_client(app)) for _ in range(3)]
        for browser, role in ((keeper, 'keeper'), (player, SOURCE)):
            assert browser.get(f'/app/sessions/{sid}/join').status_code == 200
            assert browser.post(f'/app/sessions/{sid}/join', data={'code': access.code_for(sid, role)},
                                headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        endpoint = f'/sessions/{sid}/keeper/combat/weapon-transfer'
        payload = _combat_request(client, sid)
        for browser, origin in ((player, LOCAL_ORIGIN), (stranger, LOCAL_ORIGIN),
                                (keeper, 'http://attacker.invalid'), (keeper, 'null')):
            assert browser.post(endpoint, json=payload, headers={'origin': origin}).status_code == 403
        assert app.state.session_service.repository.get(sid) == before
        assert keeper.post(endpoint, json=payload, headers={'origin': LOCAL_ORIGIN}).status_code == 201


def test_taken_gun_cannot_fire_in_same_action_and_uses_receivers_skill_next_round(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[SOURCE].weapon_states[WEAPON_ID].malfunctioned = False
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_serviceable_weapon')
    service.update_keeper_npc_state(sid, NPC_ID, KeeperNpcStateRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        stance='敌对', known_to_investigators=True, present_in_current_scene=True,
        public_note='持械嫌疑人在走廊另一侧。', update_confirmed=True,
    ))
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=KEEPER_ID, starting_actor_id=DEST, npc_actor_ids=[NPC_ID],
        npc_distance_feet={NPC_ID: 30}, expected_state_version=service.repository.get(sid).state_version,
    ))
    targets: list[int] = []
    def roll(target: int, **kwargs: Any) -> D100Roll:
        targets.append(target)
        return D100Roll(target=target, total=60, unit_die=0, selected_tens=6,
                        tens_dice=[6], outcome=evaluate_d100_roll(60, target))
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    transferred = _transfer(client, sid)
    assert transferred.status_code == 201, transferred.text
    weapon_id = transferred.json()['destination_weapon_id']
    after = service.repository.get(sid)
    with pytest.raises(ConflictError, match='行动位已经完成'):
        service.perform_investigator_npc_firearm_attack(sid, InvestigatorNpcFirearmAttackRequest(
            actor_id=DEST, target_npc_id=NPC_ID, weapon_id=weapon_id, expected_state_version=after.state_version,
        ))
    with pytest.raises(ConflictError, match='行动位已经完成'):
        service.reload_investigator_firearm(sid, InvestigatorFirearmReloadRequest(
            actor_id=DEST, weapon_id=weapon_id, expected_state_version=after.state_version,
        ))
    assert targets == [] and service.repository.get(sid) == after
    for _ in range(len(after.combat_context.turn_order)):
        state = service.repository.get(sid)
        service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID, expected_state_version=state.state_version,
        ))
    state = service.repository.get(sid)
    assert state.combat_context.current_actor_id == DEST and state.combat_context.round_number == 2
    service.perform_investigator_npc_firearm_attack(sid, InvestigatorNpcFirearmAttackRequest(
        actor_id=DEST, target_npc_id=NPC_ID, weapon_id=weapon_id, expected_state_version=state.state_version,
    ))
    assert targets == [25]
    assert service.repository.get(sid).character_states[DEST].weapon_states[weapon_id].loaded_ammo == 2


def test_rollback_restores_both_weapon_custody_and_unused_action(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert _transfer(client, sid).status_code == 201
    result = client.post(f'/sessions/{sid}/rollback', json={'target_version': before.state_version})
    assert result.status_code == 200, result.text
    after = service.repository.get(sid)
    assert after.participants == before.participants
    assert after.character_states == before.character_states
    assert after.combat_context == before.combat_context
    assert _transfer(client, sid).status_code == 201
