from __future__ import annotations

from datetime import datetime, timezone
from itertools import permutations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.combat_withdrawal import combat_rescue_candidates, plan_combat_withdrawal
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    KeeperCombatWithdrawalRequest, ParticipantAttendanceState, ParticipantKind, SceneState, SessionState,
)
from coc_runner.main import create_app
from tests.test_combat_individual_withdrawal import EXIT, PRIVATE_EXIT, _request, _start, _view
from tests.test_keeper_supervised_npc_combat import NPC_ID, NPC_SECRET, SCENE_ID
from tests.test_session_import import KEEPER_ID


def _injure(client: TestClient, sid: str, actor_id: str = 'investigator-2', **changes: object) -> None:
    service = client.app.state.session_service
    state = service.repository.get(sid)
    for field, value in {'current_hit_points': 0, 'is_unconscious': True, **changes}.items():
        setattr(state.character_states[actor_id], field, value)
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason='synthetic_injury_fixture', expected_version=version)


def _rescue_request(client: TestClient, sid: str, **changes: object) -> KeeperCombatWithdrawalRequest:
    return _request(client, sid, assisted_actor_id='investigator-2', rescue_confirmed=True, **changes)


def test_rescue_moves_only_two_and_preserves_health_pending_peers_and_restart(client: TestClient) -> None:
    sid = _start(client, npc=True)
    _injure(client, sid, is_dying=True, heavy_wound_active=True, rescue_window_open=True)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    event = service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid))
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert after.character_states == before.character_states
    assert after.current_scene == before.current_scene
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert after.combat_context.current_actor_id == 'investigator-3'
    assert after.combat_context.status.value == 'active'
    assert after.timeline[:len(before.timeline)] == before.timeline
    assert event.visible_to == ['investigator-1', 'investigator-2']
    assert event.visibility_scope.value == 'shared_subset'
    assert event.structured_payload['control_type'] == 'combat_rescue_arrival'
    assert '伤势与昏迷、濒死状态仍需另行处理' in event.text
    for actor_id in ('investigator-1', 'investigator-2'):
        assert investigator_scene(after, actor_id).scene_id == EXIT
        assert actor_id not in after.combat_context.participant_actor_ids
        assert actor_id not in after.combat_context.observer_actor_ids
        assert actor_id not in after.combat_context.participant_npc_distance_feet
        assert _view(client, sid, actor_id)['combat_context'] is None
        assert PRIVATE_EXIT in str(_view(client, sid, actor_id))
    for actor_id in ('investigator-3', 'investigator-4'):
        assert investigator_scene(after, actor_id).scene_id == SCENE_ID
        view = _view(client, sid, actor_id)
        assert PRIVATE_EXIT not in str(view) and NPC_SECRET not in str(view)
        assert '协助调查员2撤离战斗' in str(view)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after
        assert _view(resumed, sid, 'investigator-2')['current_scene']['scene_id'] == EXIT
        assert _view(resumed, sid, 'investigator-3')['combat_context']['current_actor_id'] == 'investigator-3'


@pytest.mark.parametrize('npc', [False, True])
def test_last_pair_resolves_combat_without_defeating_npc(client: TestClient, npc: bool) -> None:
    sid = _start(client, count=2, npc=npc)
    _injure(client, sid, current_hit_points=3, is_unconscious=False)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid))
    after = service.repository.get(sid)
    SessionState.model_validate_json(after.model_dump_json())
    assert after.combat_context.status.value == 'resolved'
    assert after.combat_context.end_reason.value == 'investigators_withdrew'
    assert after.combat_context.current_actor_id is None
    assert after.character_states == before.character_states
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime


@pytest.mark.parametrize('changes', [
    {'assisted_actor_id': 'investigator-2'},
    {'assisted_actor_id': 'investigator-1', 'rescue_confirmed': True},
    {'assisted_actor_id': ' ', 'rescue_confirmed': True},
    {'rescue_confirmed': True},
    {'actor_ids': ['investigator-1', 'investigator-2']},
])
def test_schema_requires_explicit_one_companion_and_rescue_confirmation(client: TestClient, changes: dict) -> None:
    sid = _start(client)
    with pytest.raises(ValidationError):
        _request(client, sid, **changes)


@pytest.mark.parametrize('case', ['healthy', 'dead', 'remote', 'absent', 'ai', 'not_in_combat', 'restrained'])
def test_ineligible_companion_is_rejected_atomically(client: TestClient, case: str) -> None:
    from coc_runner.domain.canonical_state import FightingManeuverEffectState

    sid = _start(client)
    _injure(client, sid)
    state = client.app.state.session_service.repository.get(sid)
    target = state.character_states['investigator-2']
    if case == 'healthy':
        target.current_hit_points = state.participants[1].character.max_hit_points
        target.is_unconscious = False
    elif case == 'dead':
        target.death_confirmed = True
    elif case == 'remote':
        state.investigator_scenes = {p.actor_id: state.current_scene.model_copy(deep=True) for p in state.participants}
        state.investigator_scenes['investigator-2'] = SceneState(scene_id=EXIT, title='远处', summary='不在现场')
    elif case == 'absent':
        state.participant_attendance['investigator-2'] = ParticipantAttendanceState(
            actor_id='investigator-2', status='absent', absence_reason='synthetic absence',
            updated_by_operator_id=KEEPER_ID,
        )
    elif case == 'ai':
        state.participants[1].kind = ParticipantKind.AI
    elif case == 'not_in_combat':
        state.combat_context.turn_order = [e for e in state.combat_context.turn_order if e.actor_id != 'investigator-2']
    else:
        target.fighting_maneuver_effects = [FightingManeuverEffectState(
            effect_id='restrained', effect='restrain', effect_label='束缚', source_actor_id=NPC_ID,
            source_actor_name='对手', applied_round=1, applied_at=datetime.now(timezone.utc),
        )]
    before = state.model_dump_json()
    assert combat_rescue_candidates(state, 'investigator-1') == ()
    with pytest.raises(ValueError, match='只能救援'):
        plan_combat_withdrawal(state, actor_id='investigator-1', assisted_actor_id='investigator-2',
                               operator_id=KEEPER_ID, current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before


@pytest.mark.parametrize('changes', [
    {'current_hit_points': 0}, {'is_unconscious': True}, {'is_dying': True}, {'death_confirmed': True},
])
def test_incapacitated_rescuer_cannot_consume_a_rescue(client: TestClient, changes: dict) -> None:
    sid = _start(client)
    _injure(client, sid)
    state = client.app.state.session_service.repository.get(sid)
    for key, value in changes.items():
        setattr(state.character_states['investigator-1'], key, value)
    before = state.model_dump_json()
    with pytest.raises(ValueError, match='失去行动能力'):
        plan_combat_withdrawal(state, actor_id='investigator-1', assisted_actor_id='investigator-2',
                               operator_id=KEEPER_ID, current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before


def test_two_moving_declarations_need_binding_and_peer_declaration_stays_pending(client: TestClient) -> None:
    from coc_runner.application.player_turn_resolution import inspect_player_turn

    sid = _start(client)
    ids = []
    for index in (1, 2, 3):
        result = client.post(f'/sessions/{sid}/player-action', json={
            'actor_id': f'investigator-{index}', 'action_text': '沿退路扶着同伴离开。',
        })
        assert result.status_code == 202, result.text
        ids.append(result.json()['authoritative_action']['action_id'])
    _injure(client, sid)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    for sources in ([], ids[:1]):
        with pytest.raises(ConflictError, match='未裁定声明'):
            service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid, source_player_action_ids=sources))
        assert service.repository.get(sid) == before
    with pytest.raises(ValueError, match='所选调查员'):
        service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid, source_player_action_ids=ids))
    event = service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid, source_player_action_ids=ids[:2]))
    assert event.structured_payload['source_actor_ids'] == ['investigator-1', 'investigator-2']
    assert [a.action_id for a in inspect_player_turn(service.repository.get(sid)).source_actions] == ids[2:]


def test_hidden_destination_remains_private_and_html_is_escaped(client: TestClient) -> None:
    sid = _start(client, hidden=True)
    _injure(client, sid)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    for changes in ({}, {'keeper_override_confirmed': True}):
        with pytest.raises(ValueError):
            service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid, **changes))
        assert service.repository.get(sid) == before
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert '协助受伤或失能同伴撤离' in page.text
    assert '不会自动检定、治疗、唤醒或稳定濒死状态' in page.text
    assert '<option value="investigator-2">调查员2</option>' in page.text
    assert '<option value="investigator-3">调查员3</option>' not in page.text.split('name="assisted_actor_id"')[1].split('</select>')[0]
    request = _rescue_request(client, sid, keeper_override_confirmed=True, public_title='陌生走廊',
                              public_summary='墙边暂时避开视线。', reason='<script>PRIVATE_EXIT_DETAIL</script>')
    data = {key: value for key, value in request.model_dump().items()
            if key not in {'actor_ids', 'source_player_action_ids', 'accompanying_npc_ids'} and value is not None}
    data.update(actor_id='investigator-1', transition_confirmed='true', rescue_confirmed='true',
                keeper_override_confirmed='true')
    response = client.post(f'/app/sessions/{sid}/keeper/combat/withdraw', data=data)
    assert response.status_code == 200, response.text
    for i in range(1, 5):
        page = client.get(f'/app/sessions/{sid}/investigator/investigator-{i}').text
        assert 'SECRET_DESTINATION' not in page and 'SECRET_ROOM_TRUTH' not in page
        assert (PRIVATE_EXIT in page) is (i in (1, 2))
        assert '<script>PRIVATE_EXIT_DETAIL</script>' not in page
    after = service.repository.get(sid)
    assert client.post(f'/app/sessions/{sid}/keeper/combat/withdraw', data=data).status_code == 409
    assert service.repository.get(sid) == after


def test_missing_confirmation_route_does_not_move_either_investigator(client: TestClient) -> None:
    sid = _start(client)
    _injure(client, sid)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    response = client.post(f'/app/sessions/{sid}/keeper/combat/withdraw', data={
        'operator_id': KEEPER_ID, 'expected_state_version': before.state_version,
        'actor_id': 'investigator-1', 'assisted_actor_id': 'investigator-2',
        'target_scene_id': EXIT, 'reason': '带走同伴', 'transition_confirmed': 'true',
    })
    assert response.status_code == 400
    assert '请确认同伴救援意愿' in response.text
    assert service.repository.get(sid) == before


def test_save_race_cannot_partially_move_pair(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _start(client)
    _injure(client, sid)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    request = _rescue_request(client, sid)
    with pytest.raises(ConflictError):
        service.withdraw_keeper_combat_investigator(sid, request.model_copy(update={
            'expected_state_version': request.expected_state_version - 1,
        }))

    def fail_save(*args: object, **kwargs: object) -> None:
        raise ConflictError('synthetic concurrent save')

    with monkeypatch.context() as patch:
        patch.setattr(service.repository, 'save', fail_save)
        with pytest.raises(ConflictError):
            service.withdraw_keeper_combat_investigator(sid, request)
    assert service.repository.get(sid) == before


def test_rescue_turn_removal_respects_all_orders_and_round_wrap(client: TestClient) -> None:
    sid = _start(client)
    source = client.app.state.session_service.repository.get(sid)
    # All 24 orders x 4 rescuers x 3 companions; no DB writes or dice.
    for order in permutations(source.combat_context.turn_order):
        for index, rescuer in enumerate(order):
            for target in order:
                if target == rescuer:
                    continue
                state = source.model_copy(deep=True)
                state.character_states[target.actor_id].is_unconscious = True
                combat = state.combat_context
                combat.turn_order = list(order)
                combat.participant_actor_ids = [e.actor_id for e in order]
                combat.current_actor_id = rescuer.actor_id
                combat.current_turn_index = index
                offset = 1
                while order[(index + offset) % 4] in (target, rescuer):
                    offset += 1
                expected = order[(index + offset) % 4]
                planned, skipped = plan_combat_withdrawal(
                    state, actor_id=rescuer.actor_id, assisted_actor_id=target.actor_id,
                    operator_id=KEEPER_ID, current_time=datetime.now(timezone.utc),
                )
                assert planned.current_actor_id == expected.actor_id
                assert planned.round_number == 1 + (index + offset) // 4
                assert len(planned.turn_order) == 2
                assert not skipped


def test_rescue_clears_both_departing_aims_but_preserves_remaining_investigator_aim(client: TestClient) -> None:
    from coc_runner.domain.models import SessionWeaponState

    sid = _start(client, npc=True)
    _injure(client, sid)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    for index in (1, 2, 3):
        state.character_states[f'investigator-{index}'].weapon_states = {
            'synthetic-pistol': SessionWeaponState(weapon_id='synthetic-pistol', loaded_ammo=5,
                                                  aimed_target_npc_id=NPC_ID),
        }
    state.canonical_state.npc_runtime[NPC_ID].firearm_aimed_target_actor_id = 'investigator-2'
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason='synthetic_aim_fixture', expected_version=version)
    service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid))
    after = service.repository.get(sid)
    for index in (1, 2):
        weapon = after.character_states[f'investigator-{index}'].weapon_states['synthetic-pistol']
        assert weapon.aimed_target_npc_id is None and weapon.loaded_ammo == 5
    assert after.character_states['investigator-3'] == state.character_states['investigator-3']
    assert after.canonical_state.npc_runtime[NPC_ID].firearm_aimed_target_actor_id is None


def test_pending_companion_damage_must_be_settled_before_rescue(client: TestClient) -> None:
    from coc_runner.domain.models import PendingDamageContext

    sid = _start(client)
    _injure(client, sid, pending_damage_context=PendingDamageContext(
        source_actor_id=NPC_ID, target_actor_id='investigator-2', target_display_name='调查员2',
        attack_mode='melee', attack_label='尚未结算的打击',
    ))
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match='待处理伤害'):
        service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid))
    assert service.repository.get(sid) == before


def test_unknown_companion_cannot_be_moved(client: TestClient) -> None:
    sid = _start(client, count=1)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match='只能救援'):
        service.withdraw_keeper_combat_investigator(sid, _request(
            client, sid, assisted_actor_id='unknown', rescue_confirmed=True,
        ))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('draft_actor_type', ['keeper', 'investigator'])
def test_only_keeper_consequence_draft_blocks_companion_rescue(client: TestClient, draft_actor_type: str) -> None:
    from coc_runner.application.player_turn_resolution import inspect_player_turn
    from coc_runner.domain.models import ActorType, DraftAction, VisibilityScope

    sid = _start(client)
    response = client.post(f'/sessions/{sid}/player-action', json={
        'actor_id': 'investigator-2', 'action_text': '我请求同伴帮我离开。',
    })
    assert response.status_code == 202
    source_id = response.json()['authoritative_action']['action_id']
    _injure(client, sid)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    state.draft_actions.append(DraftAction(
        actor_id=state.keeper_id if draft_actor_type == 'keeper' else 'investigator-2',
        actor_type=ActorType(draft_actor_type),
        visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=['investigator-2'],
        draft_text='仍待 Keeper 复核的结果',
        structured_action={'source_player_action_id': source_id},
    ))
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason='synthetic_pending_draft', expected_version=version)
    before = service.repository.get(sid)
    if draft_actor_type == 'keeper':
        with pytest.raises(ConflictError, match='待审草稿'):
            service.withdraw_keeper_combat_investigator(sid, _rescue_request(
                client, sid, source_player_action_ids=[source_id],
            ))
        assert service.repository.get(sid) == before
    else:
        assert source_id not in inspect_player_turn(before).pending_draft_source_ids
        service.withdraw_keeper_combat_investigator(sid, _rescue_request(
            client, sid, source_player_action_ids=[source_id],
        ))
        after = service.repository.get(sid)
        assert investigator_scene(after, 'investigator-2').scene_id == EXIT
        assert source_id not in inspect_player_turn(after).source_action_ids
        assert after.draft_actions[-1].review_status == 'pending'


def test_absent_rescuer_cannot_move_present_companion(client: TestClient) -> None:
    sid = _start(client)
    _injure(client, sid)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    state.participant_attendance['investigator-1'] = ParticipantAttendanceState(
        actor_id='investigator-1', status='absent', absence_reason='临时离席',
        updated_by_operator_id=KEEPER_ID,
    )
    before = state.model_dump_json()
    with pytest.raises(ValueError, match='缺席'):
        plan_combat_withdrawal(state, actor_id='investigator-1', assisted_actor_id='investigator-2',
                               operator_id=KEEPER_ID, current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before
