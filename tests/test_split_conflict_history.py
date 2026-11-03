from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, EndCombatContextRequest, InvestigatorNpcDefenseRequest,
    KeeperInvestigatorSceneRequest, KeeperSceneTransitionRequest,
    InvestigatorChaseActionRequest, StartChaseRequest, KeeperChaseDecisionRequest,
)
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_npc_combat import (
    _scenario, _reveal_npc, _start_combat, _declare_attack, _use_rolls, NPC_ID,
)
from tests.test_session_import import KEEPER_ID


def _split_session(
    client: TestClient, distant_count: int, *, introduce_before_split: bool = False,
) -> str:
    scenario = _scenario()
    scenario['scenes'].append({
        'scene_id': 'scene.archive', 'title': '档案室',
        'summary': '远离潮洞的档案室。', 'revealed': True,
    })
    result = client.post('/sessions/start', json={
        'keeper_name': 'Keeper', 'keeper_id': KEEPER_ID, 'scenario': scenario,
        'participants': [make_participant(f'investigator-{i}', f'调查员{i}') for i in range(1, 5)],
    })
    assert result.status_code == 201, result.text
    sid = result.json()['session_id']
    activated = client.post(f'/playtest/sessions/{sid}/keeper/lifecycle', data={
        'operator_id': KEEPER_ID, 'target_status': 'active',
    })
    assert activated.status_code == 200
    service = client.app.state.session_service
    if introduce_before_split:
        _reveal_npc(client, sid)
    if distant_count:
        service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
            actor_ids=[f'investigator-{i}' for i in range(1, distant_count + 1)],
            target_scene_id='scene.archive', reason='分头调查', transition_confirmed=True,
        ))
    if not introduce_before_split:
        _reveal_npc(client, sid)
    return sid


@pytest.mark.parametrize('distant_count', [0, 1, 3])
def test_combat_history_keeps_original_witnesses_after_reunion_and_restart(
    client: TestClient, distant_count: int,
) -> None:
    sid = _split_session(client, distant_count)
    service = client.app.state.session_service
    _start_combat(client, sid, starting_actor_id=NPC_ID)
    prior_ids = {event.event_id for event in service.repository.get(sid).timeline}
    _declare_attack(client, sid, 'investigator-4')
    _use_rolls(client, 40, 30)
    service.resolve_investigator_npc_defense(sid, InvestigatorNpcDefenseRequest(
        actor_id='investigator-4', defense_mode='dodge',
        expected_state_version=service.repository.get(sid).state_version,
    ))
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
    ))
    service.end_combat_context(sid, EndCombatContextRequest(
        operator_id=KEEPER_ID, end_reason='deescalated',
        expected_state_version=service.repository.get(sid).state_version,
    ))
    added = [e for e in service.repository.get(sid).timeline if e.event_id not in prior_ids]
    receipts = [e for e in added if e.structured_payload.get('type') == 'keeper_conflict_control_receipt']
    assert len(receipts) == 2
    assert {e.structured_payload['kind'] for e in receipts} == {'combat_advance', 'combat_end'}
    for receipt in receipts:
        assert receipt.actor_id == KEEPER_ID and receipt.actor_type.value == 'keeper'
        assert receipt.is_authoritative and receipt.visibility_scope.value == 'kp_only'
        assert receipt.visible_to == []
    receipt_ids = {e.event_id for e in receipts}
    events = [e for e in added if e.event_id not in receipt_ids]
    assert len(events) >= 3
    for event in events:
        assert event.visibility_scope.value == ('shared_subset' if distant_count else 'public')
        assert event.visible_to == (
            [f'investigator-{i}' for i in range(distant_count + 1, 5)] if distant_count else []
        )
    event_ids = {e.event_id for e in events}

    def verify(c: TestClient) -> None:
        for index in range(1, 5):
            view = c.get(f'/sessions/{sid}/state', params={
                'viewer_id': f'investigator-{index}', 'viewer_role': 'investigator',
            })
            assert view.status_code == 200
            visible_ids = {e['event_id'] for e in view.json()['visible_events']}
            assert (view.json()['combat_context'] is not None) is (index > distant_count)
            assert (event_ids <= visible_ids) is (index > distant_count)
            assert not receipt_ids.intersection(visible_ids)
            if index <= distant_count:
                assert not event_ids.intersection(visible_ids)
        keeper_view = c.get(f'/sessions/{sid}/state', params={
            'viewer_id': KEEPER_ID, 'viewer_role': 'keeper',
        })
        assert keeper_view.status_code == 200
        assert receipt_ids <= {e['event_id'] for e in keeper_view.json()['visible_events']}
        if distant_count:
            recap = c.get(f'/app/sessions/{sid}/recap').text
            public = recap.split('id="session-public-recap"', 1)[1].split('</section>', 1)[0]
            assert events[0].text not in public

    verify(client)
    service.transition_keeper_scene(sid, KeeperSceneTransitionRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        target_scene_id='scene.archive', reason='冲突结束后全队汇合', transition_confirmed=True,
    ))
    verify(client)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        verify(resumed)


def test_positioned_chase_speed_receipt_is_not_broadcast_to_distant_group(client: TestClient) -> None:
    sid = _split_session(client, 1)
    service = client.app.state.session_service
    service.start_chase_context(sid, StartChaseRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        quarry_id=NPC_ID, pursuer_actor_ids=['investigator-2', 'investigator-3'],
        quarry_movement_rate=7, rules_profile='positioned_coc7',
    ))
    result = service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
        actor_id='investigator-2', action_type='speed_check',
        expected_state_version=service.repository.get(sid).state_version,
    ))
    assert result is not None
    records = service.repository.get(sid).authoritative_actions
    receipt = records[-1]
    assert receipt.visibility_scope.value == 'shared_subset'
    assert receipt.visible_to == ['investigator-2', 'investigator-3', 'investigator-4']

    def verify(c: TestClient) -> None:
        for actor, expected in [('investigator-1', False), ('investigator-4', True)]:
            view = c.get(f'/sessions/{sid}/state', params={'viewer_id': actor, 'viewer_role': 'investigator'}).json()
            assert (receipt.action_id in {a['action_id'] for a in view['visible_authoritative_actions']}) is expected
            assert (view['chase_context'] is not None) is expected

    verify(client)
    service.decide_chase_outcome(sid, KeeperChaseDecisionRequest(
        operator_id=KEEPER_ID, decision='abort',
        expected_state_version=service.repository.get(sid).state_version,
    ))
    service.transition_keeper_scene(sid, KeeperSceneTransitionRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        target_scene_id='scene.archive', reason='追逐中止后汇合', transition_confirmed=True,
    ))
    verify(client)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        verify(resumed)


def test_scene_audience_with_no_investigator_is_keeper_only(client: TestClient) -> None:
    from coc_runner.domain.investigator_location import scene_event_audience

    sid = _split_session(client, 4, introduce_before_split=True)
    session = client.app.state.session_service.repository.get(sid)
    before = session.model_dump_json()
    assert scene_event_audience(session) == {'visibility_scope': 'kp_only', 'visible_to': []}
    assert session.model_dump_json() == before


def test_split_npc_card_retains_identity_but_not_remote_live_state(client: TestClient) -> None:
    sid = _split_session(client, 1, introduce_before_split=True)

    def verify(c: TestClient) -> None:
        for actor, onsite in [('investigator-1', False), ('investigator-4', True)]:
            view = c.get(f'/sessions/{sid}/state', params={
                'viewer_id': actor, 'viewer_role': 'investigator',
            }).json()
            npc = next(n for n in view['canonical_projection']['npcs'] if n['npc_id'] == NPC_ID)
            assert npc['name'] == '贺凛'
            assert npc['known_to_investigators'] is True
            assert npc['present_in_scene'] is onsite
            if not onsite:
                assert npc['active_scene_id'] is None
                assert npc['stance'] == '当前地点尚未确认'
                assert not npc.get('combat_status')
                assert not npc.get('combat_capable')
                assert not npc.get('fighting_maneuver_effects')
            html = c.get(f'/app/sessions/{sid}/investigator/{actor}').text
            card = html.split('class="list-card investigator-known-npc-card"', 1)[1].split('</article>', 1)[0]
            assert ('当前场景在场' in card) is onsite
            assert ('可见战斗状态' in card) is onsite

    verify(client)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        verify(resumed)
