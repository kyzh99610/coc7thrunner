from __future__ import annotations

from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, EndCombatContextRequest, KeeperCombatArrivalRequest,
    KeeperInvestigatorSceneRequest, StartCombatContextRequest, SessionState,
    SessionEvent, EventType, ActorType, VisibilityScope, KeeperNpcAttackDeclarationRequest,
    ViewerRole,
)
from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.combat_arrival import plan_combat_arrival
from coc_runner.main import create_app
from coc_runner.domain.errors import ConflictError
from tests.test_combat_individual_withdrawal import _start, _request as _retreat, EXIT, SCENE_ID
from tests.test_keeper_supervised_npc_combat import NPC_ID, NPC_SECRET
from tests.test_session_import import KEEPER_ID


def _prepare(client: TestClient, *, dexterity: int = 65) -> str:
    sid = _start(client, npc=True)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    service.end_combat_context(sid, EndCombatContextRequest(
        operator_id=KEEPER_ID, expected_state_version=state.state_version, end_reason='deescalated',
    ))
    state = service.repository.get(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=state.state_version,
        actor_ids=['investigator-3', 'investigator-4'], target_scene_id=EXIT,
        reason='两名同伴先去查看避风处', transition_confirmed=True,
    ))
    state = service.repository.get(sid)
    if dexterity != 65:
        version = state.state_version
        state.participants[2].character.attributes.dexterity = dexterity
        state.state_version += 1
        service.repository.save(state, expected_version=version, reason='synthetic_arrival_dexterity')
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        starting_actor_id='investigator-1', npc_actor_ids=[NPC_ID], npc_distance_feet={NPC_ID: 12},
    ))
    return sid


def _request(client: TestClient, sid: str, **changes: object) -> KeeperCombatArrivalRequest:
    state = client.app.state.session_service.repository.get(sid)
    return KeeperCombatArrivalRequest.model_validate({
        'operator_id': KEEPER_ID, 'expected_state_version': state.state_version,
        'actor_ids': ['investigator-3'], 'target_scene_id': SCENE_ID,
        'reason': 'ARRIVAL_PRIVATE_ROUTE', 'transition_confirmed': True,
        'arrival_timing': 'next_round', 'tie_order_confirmed': True,
        'npc_distance_feet': {NPC_ID: 18}, **changes,
    })


def test_arrival_preserves_current_turn_and_resources_and_only_moves_selected_actor(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    event = service.arrive_keeper_combat_investigator(sid, _request(client, sid))
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert after.current_scene == before.current_scene
    assert after.canonical_state.model_dump(exclude={'npc_last_seen_by_actor'}) == before.canonical_state.model_dump(exclude={'npc_last_seen_by_actor'})
    assert after.canonical_state.npc_last_seen_by_actor.get('investigator-4') == before.canonical_state.npc_last_seen_by_actor.get('investigator-4')
    assert after.character_states == before.character_states
    assert after.investigator_scenes['investigator-3'].scene_id == SCENE_ID
    assert after.investigator_scenes['investigator-4'].scene_id == EXIT
    assert after.combat_context.current_actor_id == before.combat_context.current_actor_id
    assert after.combat_context.round_number == before.combat_context.round_number
    assert after.combat_context.current_turn_action_recorded == before.combat_context.current_turn_action_recorded
    assert after.combat_context.action_available_from_round == {'investigator-3': 2}
    assert after.combat_context.participant_npc_distance_feet['investigator-3'] == {NPC_ID: 18}
    assert after.combat_context.participant_npc_distance_feet['investigator-1'] == {NPC_ID: 12}
    assert event.visible_to == ['investigator-3']
    assert after.timeline[:len(before.timeline)] == before.timeline
    for actor in ('investigator-1', 'investigator-3', 'investigator-4'):
        page = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
        assert ('ARRIVAL_PRIVATE_ROUTE' in page) is (actor == 'investigator-3')
        assert NPC_SECRET not in page


@pytest.mark.parametrize('timing,expected_round', [('next_round', 2), ('remaining_round', 1)])
def test_newcomer_waits_for_confirmed_action_round(client: TestClient, timing: str, expected_round: int) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.arrive_keeper_combat_investigator(sid, _request(client, sid, arrival_timing=timing))
    visited = []
    for _ in range(10):
        state = service.repository.get(sid)
        if state.combat_context.current_actor_id == 'investigator-3':
            assert state.combat_context.round_number == expected_round
            break
        visited.append((state.combat_context.current_actor_id, state.combat_context.round_number))
        service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID, expected_state_version=state.state_version,
        ))
    else:
        raise AssertionError('Newcomer never received an action')
    assert ('investigator-3', 1) not in visited
    SessionState.model_validate_json(service.repository.get(sid).model_dump_json())


def test_higher_dexterity_slot_cannot_be_replayed_in_current_round(client: TestClient) -> None:
    sid = _prepare(client, dexterity=80)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.arrive_keeper_combat_investigator(sid, _request(client, sid, arrival_timing='remaining_round'))
    assert service.repository.get(sid) == before
    service.arrive_keeper_combat_investigator(sid, _request(client, sid))
    after = service.repository.get(sid)
    assert after.combat_context.turn_order[0].actor_id == 'investigator-3'
    assert after.combat_context.current_turn_index == 1
    assert after.combat_context.current_actor_id == 'investigator-1'


def test_returning_after_retreat_does_not_restore_spent_action(client: TestClient) -> None:
    sid = _start(client, npc=True)
    service = client.app.state.session_service
    service.withdraw_keeper_combat_investigator(sid, _retreat(client, sid))
    before = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.arrive_keeper_combat_investigator(sid, _request(client, sid,
            actor_ids=['investigator-1'], arrival_timing='remaining_round'))
    assert service.repository.get(sid) == before
    service.arrive_keeper_combat_investigator(sid, _request(client, sid, actor_ids=['investigator-1']))
    assert service.repository.get(sid).combat_context.action_available_from_round['investigator-1'] == 2


@pytest.mark.parametrize('change,error', [
    ({'operator_id': 'intruder'}, PermissionError), ({'transition_confirmed': False}, ValueError),
    ({'actor_ids': ['investigator-1']}, ValueError), ({'target_scene_id': EXIT}, ValueError),
    ({'tie_order_confirmed': False}, ValueError), ({'tie_before_actor_id': NPC_ID}, ValueError),
    ({'npc_distance_feet': {}}, ValueError),
])
def test_invalid_arrival_is_atomic(client: TestClient, change: dict, error: type[Exception]) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(error):
        service.arrive_keeper_combat_investigator(sid, _request(client, sid, **change))
    assert service.repository.get(sid) == before


def test_duplicate_and_stale_arrival_cannot_duplicate_participant(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    request = _request(client, sid)
    service.arrive_keeper_combat_investigator(sid, request)
    after = service.repository.get(sid)
    with pytest.raises(ConflictError):
        service.arrive_keeper_combat_investigator(sid, request)
    assert service.repository.get(sid) == after
    assert after.combat_context.participant_actor_ids.count('investigator-3') == 1


def test_old_save_has_no_arrival_schedule_or_automatic_write(client: TestClient) -> None:
    sid = _prepare(client)
    before = client.app.state.session_service.repository.get(sid)
    assert 'action_available_from_round' not in before.combat_context.model_dump()
    assert SessionState.model_validate_json(before.model_dump_json()) == before


def test_request_does_not_allow_implicit_companion_or_npc_movement(client: TestClient) -> None:
    sid = _prepare(client)
    with pytest.raises(ValidationError):
        _request(client, sid, actor_ids=['investigator-3', 'investigator-4'])
    with pytest.raises(ValidationError):
        _request(client, sid, accompanying_npc_ids=[NPC_ID], npc_travel_confirmed=True)


def test_next_actor_and_withdrawal_skip_newcomer_until_eligible_round(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.arrive_keeper_combat_investigator(sid, _request(client, sid))
    state = service.repository.get(sid)
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(operator_id=KEEPER_ID, expected_state_version=state.state_version))
    state = service.repository.get(sid)
    assert state.combat_context.current_actor_id == 'investigator-2'
    assert state.combat_context.next_actor_id == NPC_ID
    service.withdraw_keeper_combat_investigator(sid, _retreat(client, sid))
    state = service.repository.get(sid)
    assert state.combat_context.current_actor_id == NPC_ID and state.combat_context.round_number == 1
    assert state.combat_context.action_available_from_round == {'investigator-3': 2}
    service.declare_keeper_npc_attack(sid, KeeperNpcAttackDeclarationRequest(
        operator_id=KEEPER_ID, expected_state_version=state.state_version, npc_id=NPC_ID,
        target_actor_id='investigator-3', declaration_confirmed=True,
    ))
    assert service.repository.get(sid).combat_context.pending_npc_attack.target_actor_id == 'investigator-3'


def test_scoped_npc_identity_needs_explicit_intro_without_sharing_old_events(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    npc = state.canonical_state.npc_runtime[NPC_ID]
    npc.visibility_scope = CanonicalVisibilityScope.SHARED_SUBSET
    npc.visible_to = ['investigator-1', 'investigator-2']
    state.timeline.append(SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=KEEPER_ID, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.SHARED_SUBSET, visible_to=['investigator-1', 'investigator-2'],
        text='BEFORE_JOIN_PRIVATE_STATEMENT', created_at=datetime.now(timezone.utc),
    ))
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_scoped_encounter')
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match="战斗里有他不认识的人"):
        service.arrive_keeper_combat_investigator(sid, _request(client, sid))
    assert service.repository.get(sid) == before
    service.arrive_keeper_combat_investigator(sid, _request(client, sid, npc_introductions_confirmed=True))
    after = service.repository.get(sid)
    assert after.canonical_state.npc_runtime[NPC_ID].visible_to == ['investigator-1', 'investigator-2', 'investigator-3']
    for actor in ('investigator-1', 'investigator-3', 'investigator-4'):
        page = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
        assert ('BEFORE_JOIN_PRIVATE_STATEMENT' in page) is (actor == 'investigator-1')
        assert NPC_SECRET not in page


def test_hidden_battle_scene_requires_fresh_player_safe_framing(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    scene = next(scene for scene in state.scenario.scenes if scene.scene_id == SCENE_ID)
    scene.visibility_scope = VisibilityScope.KP_ONLY
    scene.title, scene.summary = 'HIDDEN_BATTLE_TITLE', 'HIDDEN_BATTLE_TRUTH'
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_hidden_arrival')
    before = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.arrive_keeper_combat_investigator(sid, _request(client, sid))
    assert service.repository.get(sid) == before
    service.arrive_keeper_combat_investigator(sid, _request(client, sid,
        public_title='两道铁门之间', public_summary='你听见同伴与对手的脚步声。'))
    _, view = service.get_investigator_workspace(sid, viewer_id='investigator-3')
    assert view.current_scene.title == '两道铁门之间'
    response = client.get(f'/app/sessions/{sid}/investigator/investigator-3')
    assert response.status_code == 200
    page = response.text
    assert '两道铁门之间' in page
    assert 'HIDDEN_BATTLE' not in page


def test_tie_choice_and_domain_plan_are_explicit_and_pure(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    request = _request(client, sid, tie_before_actor_id='investigator-2', arrival_timing='remaining_round')
    planned = plan_combat_arrival(before, request)
    assert service.repository.get(sid) == before
    assert before.combat_context.participant_actor_ids == ['investigator-1', 'investigator-2', NPC_ID]
    assert planned.participant_actor_ids == ['investigator-1', 'investigator-3', 'investigator-2', NPC_ID]
    service.arrive_keeper_combat_investigator(sid, request)
    after = service.repository.get(sid)
    assert after.combat_context.next_actor_id == 'investigator-3'
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after
        assert '<strong>调查员3</strong>' in resumed.get(f'/app/sessions/{sid}/investigator/investigator-3').text


def test_web_confirmation_is_read_only_until_keeper_submits_and_get_receipt_does_not_repeat(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert '<summary>让调查员3加入战斗</summary>' in page
    assert service.repository.get(sid) == before
    form = {'operator_id': KEEPER_ID, 'expected_state_version': before.state_version, 'actor_id': 'investigator-3',
            'target_scene_id': SCENE_ID, 'reason': 'WEB_ARRIVAL_PRIVATE', 'arrival_timing': 'next_round',
            'tie_order_confirmed': 'true', 'arrival_npc_distance__' + NPC_ID: '18', 'transition_confirmed': 'true'}
    response = client.post(f'/app/sessions/{sid}/keeper/combat/arrive', data=form, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = service.repository.get(sid)
    assert client.get(response.headers['location']).status_code == 200
    assert client.get(response.headers['location']).status_code == 200
    assert service.repository.get(sid) == after
    assert '第 2 轮才能行动' in client.get(f'/app/sessions/{sid}/investigator/investigator-3').text


def test_rescued_cover_debt_survives_departure_and_is_consumed_after_reentry(client: TestClient) -> None:
    sid = _start(client, npc=True)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states['investigator-2'].current_hit_points -= 1
    state.combat_context.forfeited_action_counts = {'investigator-2': 1}
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_cover_before_rescue')
    service.withdraw_keeper_combat_investigator(sid, _retreat(client, sid,
        assisted_actor_id='investigator-2', rescue_confirmed=True))
    state = service.repository.get(sid)
    assert state.combat_context.departed_action_debts == {'investigator-2': 1}
    peer_view = service.get_session_view(sid, viewer_id='investigator-3', viewer_role=ViewerRole.INVESTIGATOR)
    assert not peer_view.combat_context.departed_action_debts
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(operator_id=KEEPER_ID, expected_state_version=state.state_version))
    state = service.repository.get(sid)
    assert state.combat_context.departed_action_debts == {'investigator-2': 1}
    service.arrive_keeper_combat_investigator(sid, _request(client, sid, actor_ids=['investigator-2']))
    state = service.repository.get(sid)
    assert state.combat_context.forfeited_action_counts == {'investigator-2': 1}
    assert not state.combat_context.departed_action_debts
    for _ in range(15):
        state = service.repository.get(sid)
        if state.combat_context.current_actor_id == 'investigator-2':
            assert state.combat_context.round_number == 3
            assert not state.combat_context.forfeited_action_counts
            break
        service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID, expected_state_version=state.state_version))
    else:
        raise AssertionError('Returning investigator never received their action')


def test_arrival_does_not_reset_current_used_action(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.combat_context.current_turn_action_recorded = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_spent_turn_before_arrival')
    service.arrive_keeper_combat_investigator(sid, _request(client, sid))
    after = service.repository.get(sid)
    assert after.combat_context.current_actor_id == 'investigator-1'
    assert after.combat_context.current_turn_action_recorded
    assert after.combat_context.round_number == 1


def test_concurrent_arrivals_have_one_versioned_effect(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    request = _request(client, sid)
    before = service.repository.get(sid)
    barrier = Barrier(4)

    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.arrive_keeper_combat_investigator(sid, request)
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=4) as executor:
        assert list(executor.map(attempt, range(4))).count(True) == 1
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert after.combat_context.participant_actor_ids.count('investigator-3') == 1
