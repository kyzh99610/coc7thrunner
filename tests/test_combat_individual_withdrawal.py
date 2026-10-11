from __future__ import annotations

from datetime import datetime, timezone
from itertools import permutations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.combat_withdrawal import plan_combat_withdrawal
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, KeeperCombatWithdrawalRequest, KeeperInvestigatorSceneRequest,
    KeeperNpcAttackDeclarationRequest, PendingDamageContext, SessionState, StartCombatContextRequest,
)
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_npc_combat import _scenario, _reveal_npc, NPC_ID, NPC_SECRET, SCENE_ID
from tests.test_session_import import KEEPER_ID


EXIT = 'scene.exit'
PRIVATE_EXIT = 'PRIVATE_EXIT_DETAIL'


def _start(client: TestClient, *, count: int = 4, npc: bool = False,
           start: str = 'investigator-1', hidden: bool = False) -> str:
    scenario = _scenario()
    scenario['scenes'].append({
        'scene_id': EXIT, 'title': 'SECRET_DESTINATION' if hidden else '岸边避风处',
        'summary': 'SECRET_ROOM_TRUTH' if hidden else '远离战斗的安全地点。',
        'revealed': not hidden, 'visibility_scope': 'kp_only' if hidden else 'public',
    })
    result = client.post('/sessions/start', json={
        'keeper_name': 'Keeper', 'keeper_id': KEEPER_ID, 'scenario': scenario,
        'participants': [make_participant(f'investigator-{i}', f'调查员{i}') for i in range(1, count + 1)],
    })
    assert result.status_code == 201, result.text
    sid = result.json()['session_id']
    assert client.post(f'/playtest/sessions/{sid}/keeper/lifecycle', data={
        'operator_id': KEEPER_ID, 'target_status': 'active',
    }).status_code == 200
    if npc:
        _reveal_npc(client, sid)
    service = client.app.state.session_service
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        starting_actor_id=start, npc_actor_ids=[NPC_ID] if npc else [],
        npc_distance_feet={NPC_ID: 30} if npc else {},
    ))
    return sid


def _request(client: TestClient, sid: str, **changes: object) -> KeeperCombatWithdrawalRequest:
    state = client.app.state.session_service.repository.get(sid)
    return KeeperCombatWithdrawalRequest.model_validate({
        'operator_id': KEEPER_ID, 'expected_state_version': state.state_version,
        'actor_ids': [state.combat_context.current_actor_id], 'target_scene_id': EXIT,
        'reason': PRIVATE_EXIT, 'transition_confirmed': True, **changes,
    })


def _view(client: TestClient, sid: str, actor: str) -> dict:
    response = client.get(f'/sessions/{sid}/state', params={
        'viewer_id': actor, 'viewer_role': 'investigator',
    })
    assert response.status_code == 200
    return response.json()


def test_one_retires_others_continue_and_only_departing_actor_sees_destination(client: TestClient) -> None:
    sid = _start(client, npc=True)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    event = service.withdraw_keeper_combat_investigator(sid, _request(client, sid))
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert after.current_scene == before.current_scene
    assert after.character_states == before.character_states
    assert after.combat_context.status.value == 'active'
    assert after.combat_context.current_actor_id == 'investigator-2'
    assert 'investigator-1' not in after.combat_context.participant_actor_ids
    assert 'investigator-1' not in after.combat_context.observer_actor_ids
    assert 'investigator-1' not in after.combat_context.participant_npc_distance_feet
    assert investigator_scene(after, 'investigator-1').scene_id == EXIT
    assert all(investigator_scene(after, f'investigator-{i}').scene_id == SCENE_ID for i in (2, 3, 4))
    assert after.timeline[:len(before.timeline)] == before.timeline
    assert event.visible_to == ['investigator-1']
    own = _view(client, sid, 'investigator-1')
    assert own['combat_context'] is None
    assert PRIVATE_EXIT in str(own)
    for i in (2, 3, 4):
        peer = _view(client, sid, f'investigator-{i}')
        assert peer['combat_context']['current_actor_id'] == 'investigator-2'
        assert PRIVATE_EXIT not in str(peer)
        assert NPC_SECRET not in str(peer)
    page = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert PRIVATE_EXIT in page
    assert '/combat/npc-melee' not in page
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _view(resumed, sid, 'investigator-1')['current_scene']['scene_id'] == EXIT
        assert _view(resumed, sid, 'investigator-1')['combat_context'] is None
        assert _view(resumed, sid, 'investigator-2')['combat_context']['current_actor_id'] == 'investigator-2'


def test_sequential_retreats_end_only_when_last_investigator_leaves(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    for index in range(1, 5):
        service.withdraw_keeper_combat_investigator(sid, _request(client, sid))
        state = service.repository.get(sid)
        SessionState.model_validate_json(state.model_dump_json())
        assert (state.combat_context.status.value == 'resolved') is (index == 4)
        if index < 4:
            assert state.combat_context.current_actor_id == f'investigator-{index + 1}'
        else:
            assert state.combat_context.end_reason.value == 'investigators_withdrew'
            assert state.combat_context.turn_order == []
            assert state.combat_context.current_actor_id is None
            assert state.combat_context.resolved_by_operator_id == KEEPER_ID
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=state.state_version,
        actor_ids=['investigator-1'], target_scene_id=SCENE_ID,
        reason='确认威胁解除后返回', transition_confirmed=True,
    ))


def test_last_investigator_leaves_npc_alive_and_history_intact(client: TestClient) -> None:
    sid = _start(client, count=1, npc=True)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    service.withdraw_keeper_combat_investigator(sid, _request(client, sid))
    after = service.repository.get(sid)
    assert after.combat_context.status.value == 'resolved'
    assert after.canonical_state.npc_runtime[NPC_ID] == before.canonical_state.npc_runtime[NPC_ID]
    assert after.combat_context.selected_npc_ids == [NPC_ID]


def test_departed_actor_cannot_be_attacked_and_cannot_hear_later_combat(client: TestClient) -> None:
    sid = _start(client, npc=True)
    service = client.app.state.session_service
    service.withdraw_keeper_combat_investigator(sid, _request(client, sid))
    state = service.repository.get(sid)
    prior_ids = {e.event_id for e in state.timeline}
    for _ in range(5):
        if service.repository.get(sid).combat_context.current_actor_id == NPC_ID:
            break
        service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        ))
    before_attack = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.declare_keeper_npc_attack(sid, KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID, npc_id=NPC_ID, target_actor_id='investigator-1',
            expected_state_version=before_attack.state_version, declaration_confirmed=True,
        ))
    assert service.repository.get(sid) == before_attack
    service.declare_keeper_npc_attack(sid, KeeperNpcAttackDeclarationRequest(
        operator_id=KEEPER_ID, npc_id=NPC_ID, target_actor_id='investigator-2',
        expected_state_version=before_attack.state_version, declaration_confirmed=True,
    ))
    added_ids = {e.event_id for e in service.repository.get(sid).timeline} - prior_ids
    assert not added_ids.intersection({e['event_id'] for e in _view(client, sid, 'investigator-1')['visible_events']})
    assert added_ids.intersection({e['event_id'] for e in _view(client, sid, 'investigator-2')['visible_events']})


@pytest.mark.parametrize('change,kind', [
    ({'operator_id': 'intruder'}, PermissionError),
    ({'actor_ids': ['investigator-2']}, ValueError),
    ({'transition_confirmed': False}, ValueError),
    ({'target_scene_id': SCENE_ID}, ValueError),
    ({'target_scene_id': 'missing'}, ValueError),
])
def test_invalid_retreat_is_atomic(client: TestClient, change: dict, kind: type[Exception]) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(kind):
        service.withdraw_keeper_combat_investigator(sid, _request(client, sid, **change))
    assert service.repository.get(sid) == before


def test_stale_and_duplicate_retreat_does_not_move_next_actor(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    request = _request(client, sid)
    with pytest.raises(ConflictError):
        service.withdraw_keeper_combat_investigator(sid, request.model_copy(update={
            'expected_state_version': request.expected_state_version - 1,
        }))
    service.withdraw_keeper_combat_investigator(sid, request)
    after = service.repository.get(sid)
    with pytest.raises(ConflictError):
        service.withdraw_keeper_combat_investigator(sid, request)
    assert service.repository.get(sid) == after


@pytest.mark.parametrize('field,value', [
    ('is_unconscious', True), ('is_dying', True), ('death_confirmed', True),
    ('pending_damage_context', PendingDamageContext(
        source_actor_id=NPC_ID, target_actor_id='investigator-1', target_display_name='调查员1',
        attack_mode='melee', attack_label='未结算攻击', damage_expression='1d3',
    )),
])
def test_incapacity_and_damage_block_retreat_without_mutation(client: TestClient, field: str, value: object) -> None:
    sid = _start(client)
    state = client.app.state.session_service.repository.get(sid)
    setattr(state.character_states['investigator-1'], field, value)
    before = state.model_dump_json()
    with pytest.raises(ValueError):
        plan_combat_withdrawal(state, actor_id='investigator-1', operator_id=KEEPER_ID,
                               current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before


def test_turn_spent_or_owed_cannot_be_reused_for_retreat(client: TestClient) -> None:
    sid = _start(client)
    state = client.app.state.session_service.repository.get(sid)
    for spent in (True, False):
        state.combat_context.current_turn_action_recorded = spent
        state.combat_context.forfeited_action_counts = {} if spent else {'investigator-1': 1}
        with pytest.raises(ValueError):
            plan_combat_withdrawal(state, actor_id='investigator-1', operator_id=KEEPER_ID,
                                   current_time=datetime.now(timezone.utc))


def test_round_wrap_and_forfeited_next_action_are_preserved(client: TestClient) -> None:
    sid = _start(client, start='investigator-4')
    state = client.app.state.session_service.repository.get(sid)
    state.combat_context.forfeited_action_counts = {'investigator-1': 1}
    before = state.model_dump_json()
    result, skipped = plan_combat_withdrawal(
        state, actor_id='investigator-4', operator_id=KEEPER_ID, current_time=datetime.now(timezone.utc),
    )
    assert result.current_actor_id == 'investigator-2'
    assert result.round_number == 2
    assert result.forfeited_action_counts == {}
    assert skipped == ['investigator-1']
    assert state.model_dump_json() == before


def test_all_turn_permutations_keep_the_immediate_next_slot(client: TestClient) -> None:
    sid = _start(client)
    source = client.app.state.session_service.repository.get(sid)
    # 24 orders x 4 current slots: bounded state-machine coverage, with no writes.
    for order in permutations(source.combat_context.turn_order):
        for index, entry in enumerate(order):
            state = source.model_copy(deep=True)
            combat = state.combat_context
            combat.turn_order = list(order)
            combat.participant_actor_ids = [e.actor_id for e in order]
            combat.current_turn_index = index
            combat.current_actor_id = entry.actor_id
            next_entry = order[(index + 1) % 4]
            result, skipped = plan_combat_withdrawal(
                state, actor_id=entry.actor_id, operator_id=KEEPER_ID, current_time=datetime.now(timezone.utc),
            )
            assert result.current_actor_id == next_entry.actor_id
            assert result.round_number == 1 + (index == 3)
            assert len(result.turn_order) == 3
            assert not skipped


def test_own_pending_declaration_requires_explicit_binding_and_peer_stays_pending(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    actions = []
    for i in (1, 2):
        result = client.post(f'/sessions/{sid}/player-action', json={
            'actor_id': f'investigator-{i}', 'action_text': '我沿来路撤离，避开洞口的对手。',
        })
        assert result.status_code == 202, result.text
        actions.append(result.json()['authoritative_action']['action_id'])
    request = _request(client, sid)
    before = service.repository.get(sid)
    with pytest.raises(ConflictError, match='未裁定声明'):
        service.withdraw_keeper_combat_investigator(sid, request)
    with pytest.raises(ValueError, match='所选调查员'):
        service.withdraw_keeper_combat_investigator(sid, request.model_copy(update={
            'source_player_action_ids': actions,
        }))
    assert service.repository.get(sid) == before
    service.withdraw_keeper_combat_investigator(sid, request.model_copy(update={
        'source_player_action_ids': [actions[0]],
    }))
    from coc_runner.application.player_turn_resolution import inspect_player_turn
    assert {a.action_id for a in inspect_player_turn(service.repository.get(sid)).source_actions} == {actions[1]}


def test_schema_rejects_group_retreat_and_implicit_npc_travel(client: TestClient) -> None:
    sid = _start(client)
    for changes in ({'actor_ids': ['investigator-1', 'investigator-2']}, {'accompanying_npc_ids': [NPC_ID]}):
        with pytest.raises(ValidationError):
            _request(client, sid, **changes)


def test_keeper_form_and_post_keep_review_and_safe_html_boundary(client: TestClient) -> None:
    sid = _start(client)
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert '确认个人撤离' in page.text
    assert '玩家选择撤离，风险已裁定' in page.text
    assert '系统不会自动判定逃跑成功' in page.text
    request = _request(client, sid, reason='<script>PRIVATE_EXIT_DETAIL</script>')
    data = {key: value for key, value in request.model_dump().items()
            if key not in {'actor_ids', 'source_player_action_ids', 'accompanying_npc_ids'} and value is not None}
    data.update(actor_id='investigator-1', transition_confirmed='true')
    response = client.post(f'/app/sessions/{sid}/keeper/combat/withdraw', data=data)
    assert response.status_code == 200, response.text
    state = client.app.state.session_service.repository.get(sid)
    assert state.combat_context.current_actor_id == 'investigator-2'
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert '&lt;script&gt;PRIVATE_EXIT_DETAIL&lt;/script&gt;' in own
    assert '<script>PRIVATE_EXIT_DETAIL</script>' not in own
    peer = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert PRIVATE_EXIT not in peer
    duplicate = client.post(f'/app/sessions/{sid}/keeper/combat/withdraw', data=data)
    assert duplicate.status_code == 409
    assert '会话状态版本冲突，请重新加载后再试' in duplicate.text
    assert client.app.state.session_service.repository.get(sid) == state


def test_fog_harbor_stale_withdrawal_has_readable_message_and_no_mutation(client: TestClient) -> None:
    from tests.test_fog_harbor_demo_play_loop import _create_fog_harbor_session, _start_session

    sid, keeper_id, actor_id = _create_fog_harbor_session(client)
    _start_session(client, sid, keeper_id)
    service = client.app.state.session_service
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=keeper_id, expected_state_version=service.repository.get(sid).state_version,
        starting_actor_id=actor_id,
    ))
    before = service.repository.get(sid)
    response = client.post(f'/app/sessions/{sid}/keeper/combat/withdraw', data={
        'operator_id': keeper_id, 'expected_state_version': before.state_version - 1,
        'actor_id': actor_id, 'target_scene_id': EXIT, 'reason': '确认退路',
        'transition_confirmed': 'true',
    })
    assert response.status_code == 409
    assert '本局状态已更新，个人撤离没有再次执行' in response.text
    assert 'demo_play_loop_stale_state' not in response.text
    assert service.repository.get(sid) == before


def test_hidden_locked_destination_needs_override_and_safe_framing(client: TestClient) -> None:
    sid = _start(client, hidden=True)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    for changes in ({}, {'keeper_override_confirmed': True}):
        with pytest.raises(ValueError):
            service.withdraw_keeper_combat_investigator(sid, _request(client, sid, **changes))
        assert service.repository.get(sid) == before
    service.withdraw_keeper_combat_investigator(sid, _request(
        client, sid, keeper_override_confirmed=True, public_title='一条陌生走廊',
        public_summary='墙边能暂时避开对手的视线。',
    ))
    for i in range(1, 5):
        view = str(_view(client, sid, f'investigator-{i}'))
        assert 'SECRET_DESTINATION' not in view
        assert 'SECRET_ROOM_TRUTH' not in view
        assert ('一条陌生走廊' in view) is (i == 1)


def test_pending_attack_cannot_be_erased_by_retreat(client: TestClient) -> None:
    sid = _start(client, npc=True, start=NPC_ID)
    service = client.app.state.session_service
    service.declare_keeper_npc_attack(sid, KeeperNpcAttackDeclarationRequest(
        operator_id=KEEPER_ID, npc_id=NPC_ID, target_actor_id='investigator-1',
        expected_state_version=service.repository.get(sid).state_version, declaration_confirmed=True,
    ))
    state = service.repository.get(sid)
    # Even a malformed/stale turn cursor must not clear an outstanding response.
    state.combat_context.current_actor_id = 'investigator-1'
    state.combat_context.current_turn_index = next(
        i for i, entry in enumerate(state.combat_context.turn_order) if entry.actor_id == 'investigator-1'
    )
    before = state.model_dump_json()
    with pytest.raises(ValueError, match='待回应'):
        plan_combat_withdrawal(state, actor_id='investigator-1', operator_id=KEEPER_ID,
                               current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before


@pytest.mark.parametrize('effect', ['restrain', 'knock_down'])
def test_maneuver_restrictions_cannot_be_cleared_by_retreat(client: TestClient, effect: str) -> None:
    from coc_runner.domain.canonical_state import FightingManeuverEffectState

    sid = _start(client)
    state = client.app.state.session_service.repository.get(sid)
    state.character_states['investigator-1'].fighting_maneuver_effects = [FightingManeuverEffectState(
        effect_id='effect-test', effect=effect, effect_label='需要处理的战技影响',
        source_actor_id=NPC_ID, source_actor_name='贺凛', applied_round=1,
        applied_at=datetime.now(timezone.utc),
    )]
    before = state.model_dump_json()
    with pytest.raises(ValueError, match='束缚或倒地'):
        plan_combat_withdrawal(state, actor_id='investigator-1', operator_id=KEEPER_ID,
                               current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before


def test_save_conflict_does_not_partially_store_departure_or_location(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    request = _request(client, sid)

    def concurrent_save(*args: object, **kwargs: object) -> None:
        raise ConflictError('synthetic concurrent write')

    with monkeypatch.context() as patch:
        patch.setattr(service.repository, 'save', concurrent_save)
        with pytest.raises(ConflictError):
            service.withdraw_keeper_combat_investigator(sid, request)
    assert service.repository.get(sid) == before


def test_paused_session_cannot_withdraw(client: TestClient) -> None:
    sid = _start(client)
    assert client.post(f'/playtest/sessions/{sid}/keeper/lifecycle', data={
        'operator_id': KEEPER_ID, 'target_status': 'paused',
    }).status_code == 200
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match='进行中的会话'):
        service.withdraw_keeper_combat_investigator(sid, _request(client, sid))
    assert service.repository.get(sid) == before


def test_corrupt_turn_cursor_fails_closed(client: TestClient) -> None:
    sid = _start(client)
    state = client.app.state.session_service.repository.get(sid)
    state.combat_context.current_turn_index = 2
    with pytest.raises(ValueError, match='记录不一致'):
        plan_combat_withdrawal(state, actor_id='investigator-1', operator_id=KEEPER_ID,
                               current_time=datetime.now(timezone.utc))


def test_no_next_able_actor_requires_keeper_to_close_combat(client: TestClient) -> None:
    sid = _start(client)
    state = client.app.state.session_service.repository.get(sid)
    for i in (2, 3, 4):
        state.character_states[f'investigator-{i}'].is_unconscious = True
    before = state.model_dump_json()
    with pytest.raises(ValueError, match='战斗收尾'):
        plan_combat_withdrawal(state, actor_id='investigator-1', operator_id=KEEPER_ID,
                               current_time=datetime.now(timezone.utc))
    assert state.model_dump_json() == before
