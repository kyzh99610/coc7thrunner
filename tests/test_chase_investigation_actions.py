from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.push_check_workflow import pushable_rule_check_receipts
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.chase_investigation import ordinary_chase_action_slot, validate_chase_action_reservation
from coc_runner.domain.models import (
    InvestigatorAttributeCheckRequest, InvestigatorChaseActionRequest,
    InvestigatorSkillCheckRequest, KeeperChaseDecisionRequest,
    KeeperChaseParticipantExitRequest, KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest,
)
from coc_runner.main import create_app
from tests.test_positioned_chase_firearm_conflict import _prepare_active_chase
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action
from tests.test_session_import import KEEPER_ID


def _state(client: TestClient, sid: str):
    return client.app.state.session_service.repository.get(sid)


def _prompt(client: TestClient, sid: str, *, actor: str = 'investigator-1', kind: str = 'skill', cost: int = 1):
    source = _declare_action(client, sid, actor_id=actor, text='我停在当前追逐位置，检查侧门的锁扣。')
    prompt = client.app.state.session_service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=KEEPER_ID, target_actor_id=actor, source_player_action_id=source,
        check_kind=kind, check_name='侦查' if kind == 'skill' else 'dexterity',
        difficulty='hard', chase_action_point_cost=cost, expected_state_version=_state(client, sid).state_version,
    ))
    return source, prompt


def _roll(client: TestClient, sid: str, source: str, prompt, kind: str = 'skill'):
    service = client.app.state.session_service
    args = dict(actor_id='investigator-1', source_player_action_id=source,
                check_prompt_action_id=prompt.action_id, expected_state_version=_state(client, sid).state_version)
    if kind == 'skill':
        return service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(skill_name='侦查', **args))
    return service.perform_investigator_attribute_check(sid, InvestigatorAttributeCheckRequest(attribute_name='dexterity', **args))


def _narrate(client: TestClient, sid: str, source: str) -> None:
    response = client.post(f'/sessions/{sid}/keeper/narration', json={
        'operator_id': KEEPER_ID, 'expected_state_version': _state(client, sid).state_version,
        'narration_text': '锁扣尚待进一步处理，Keeper 保留从侧窗继续调查的机会；没有自动打开障碍。',
        'visibility_scope': 'public', 'source_player_action_ids': [source], 'narration_confirmed': True,
    })
    assert response.status_code == 201, response.text


@pytest.mark.parametrize('actor', ['investigator-1', 'investigator-2'])
def test_positioned_chase_disallows_free_ordinary_roll_before_rng(client: TestClient, actor: str) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError, PermissionError)):
        service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id=actor, skill_name='侦查', expected_state_version=before.state_version,
        ))
    assert not backend.requests and _state(client, sid) == before


@pytest.mark.parametrize('kind,total,cost', [('skill', 20, 1), ('skill', 90, 1), ('attribute', 20, 2), ('attribute', 90, 2)])
def test_bound_task_reserves_ap_once_and_does_not_move_or_change_world(
    client: TestClient, kind: str, total: int, cost: int,
) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(total)
    service.dice_execution_backend = backend
    before = _state(client, sid)
    source, prompt = _prompt(client, sid, kind=kind, cost=cost)
    reserved = _state(client, sid)
    assert reserved.chase_context.pursuers[0].movement_actions_remaining == 2 - cost
    assert reserved.chase_context.current_turn_actor_id == 'investigator-1'
    assert not backend.requests
    assert prompt.structured_action['chase_action_context']['action_point_cost'] == cost
    result = _roll(client, sid, source, prompt, kind)
    after = _state(client, sid)
    assert after.chase_context == reserved.chase_context
    assert after.current_scene == before.current_scene and after.canonical_state == before.canonical_state
    for actor in before.character_states:
        for field in ('current_hit_points', 'current_sanity', 'current_magic_points', 'current_luck', 'weapon_states'):
            assert getattr(after.character_states[actor], field) == getattr(before.character_states[actor], field)
    assert result.authoritative_action.structured_action['chase_action_consumed'] is True
    assert result.authoritative_action.structured_action['chase_action_context'] == prompt.structured_action['chase_action_context']
    assert not pending_check_prompts(after) and len(backend.requests) == 1
    assert result.authoritative_action.action_id not in {a.action_id for a in pushable_rule_check_receipts(after.authoritative_actions)}
    with pytest.raises((ValueError, ConflictError, PermissionError)):
        _roll(client, sid, source, prompt, kind)
    assert len(backend.requests) == 1 and _state(client, sid) == after


def test_task_blocks_chase_progress_exit_and_abort_until_keeper_adjudicates(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(90)
    source, prompt = _prompt(client, sid, cost=2)
    for rolled in (False, True):
        if rolled:
            _roll(client, sid, source, prompt)
        before = _state(client, sid)
        with pytest.raises((ValueError, ConflictError)):
            service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
                actor_id='investigator-1', action_type='end_turn', positions_to_move=0,
                expected_state_version=before.state_version,
            ))
        with pytest.raises((ValueError, ConflictError)):
            service.decide_chase_outcome(sid, KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID, expected_state_version=before.state_version, decision='abort',
            ))
        with pytest.raises((ValueError, ConflictError)):
            service.exit_keeper_chase_participant(sid, KeeperChaseParticipantExitRequest(
                operator_id=KEEPER_ID, expected_state_version=before.state_version,
                chase_id=before.chase_context.chase_id, actor_id='investigator-1',
                reason='停止追逐', exit_confirmed=True,
            ))
        assert _state(client, sid) == before
    _narrate(client, sid, source)
    service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
        actor_id='investigator-1', action_type='end_turn', positions_to_move=0,
        expected_state_version=_state(client, sid).state_version,
    ))
    assert _state(client, sid).chase_context.current_turn_actor_id == 'investigator-2'


def test_cancelling_unrolled_task_refunds_only_reserved_ap(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    source, prompt = _prompt(client, sid)
    cancelled = service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
    ))
    after = _state(client, sid)
    assert after.chase_context.pursuers[0].movement_actions_remaining == 2
    assert cancelled.structured_action['chase_action_released'] is True
    assert not backend.requests
    with pytest.raises((ValueError, ConflictError)):
        _roll(client, sid, source, prompt)
    with pytest.raises((ValueError, ConflictError)):
        service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
            operator_id=KEEPER_ID, expected_state_version=after.state_version,
        ))
    assert _state(client, sid) == after


def test_out_of_turn_and_excessive_cost_cannot_reserve_ap(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    source = _declare_action(client, sid, actor_id='investigator-2')
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        service.request_investigator_check(sid, KeeperCheckPromptRequest(
            operator_id=KEEPER_ID, target_actor_id='investigator-2', source_player_action_id=source,
            check_kind='skill', check_name='侦查', expected_state_version=before.state_version,
        ))
    assert _state(client, sid) == before
    source = _declare_action(client, sid, actor_id='investigator-1')
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        service.request_investigator_check(sid, KeeperCheckPromptRequest(
            operator_id=KEEPER_ID, target_actor_id='investigator-1', source_player_action_id=source,
            check_kind='skill', check_name='侦查', chase_action_point_cost=3,
            expected_state_version=before.state_version,
        ))
    assert _state(client, sid) == before


def test_restart_keeps_reserved_cost_and_current_turn(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    source, prompt = _prompt(client, sid)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        service = resumed.app.state.session_service
        assert service.repository.get(sid) == before
        service.dice_execution_backend = RecordingDiceBackend(20)
        _roll(resumed, sid, source, prompt)
        assert _state(resumed, sid).chase_context.pursuers[0].movement_actions_remaining == 1


def test_concurrent_task_requests_deduct_once(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    source = _declare_action(client, sid, actor_id='investigator-1')
    before = _state(client, sid)
    request = KeeperCheckPromptRequest(operator_id=KEEPER_ID, target_actor_id='investigator-1',
        source_player_action_id=source, check_kind='skill', check_name='侦查', expected_state_version=before.state_version)
    barrier = Barrier(4)
    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.request_investigator_check(sid, request)
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt,range(4))).count(True) == 1
    after = _state(client,sid)
    assert after.state_version == before.state_version + 1
    assert after.chase_context.pursuers[0].movement_actions_remaining == 1


def test_web_guidance_and_zero_ap_end_turn_remain_usable(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    source, prompt = _prompt(client,sid,cost=2)
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(90)
    keeper = client.get(f'/app/sessions/{sid}/keeper').text
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert '追逐中的其他行动' in keeper
    assert '预留 2 AP' in own
    assert f'/keeper/chase/decision' not in keeper
    assert f'/keeper/chase/participant-exit' not in keeper
    assert f'/investigator/investigator-1/chase/action' not in own
    _roll(client,sid,source,prompt)
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert '等待 Keeper 裁定' in own
    assert '本次操作消耗 2 AP' in own
    _narrate(client,sid,source)
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert '完成操作，结束本轮追逐行动' in own


def test_unrolled_task_cannot_be_silently_finalized_as_narration(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    source, _ = _prompt(client,sid)
    before = _state(client,sid)
    response = client.post(f'/sessions/{sid}/keeper/narration',json={
        'operator_id': KEEPER_ID, 'expected_state_version': before.state_version,
        'narration_text': '直接收束尚未执行的操作。', 'visibility_scope':'public',
        'source_player_action_ids':[source], 'narration_confirmed':True,
    })
    assert response.status_code == 409
    assert _state(client,sid) == before


def test_old_prompt_cannot_be_used_as_free_chase_task(client: TestClient) -> None:
    from coc_runner.domain.models import KeeperChaseDecisionRequest, StartChaseRequest
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    service.decide_chase_outcome(sid,KeeperChaseDecisionRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client,sid).state_version, decision='abort'))
    source,prompt = _prompt(client,sid)
    assert 'chase_action_context' not in prompt.structured_action
    state = _state(client,sid)
    service.start_chase_context(sid,StartChaseRequest(
        operator_id=KEEPER_ID,expected_state_version=state.state_version, quarry_id=state.chase_context.quarry_id,
        quarry_movement_rate=7,pursuer_actor_ids=['investigator-1','investigator-2'],rules_profile='positioned_coc7',
        starting_lead=3,escape_threshold=10))
    before=_state(client,sid)
    service.dice_execution_backend=RecordingDiceBackend(20)
    with pytest.raises((ValueError,ConflictError)):
        _roll(client,sid,source,prompt)
    assert _state(client,sid)==before


def test_reservation_plan_is_pure_and_private_prompt_not_visible_to_peer(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    before=_state(client,sid)
    planned=ordinary_chase_action_slot(before,'investigator-1',cost=2)
    assert planned['action_points_after']==0
    assert _state(client,sid)==before
    source,prompt=_prompt(client,sid,cost=2)
    peer=client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert prompt.action_id not in peer
    assert '预留 2 AP' not in peer


def test_incapacitation_does_not_prevent_cancel_and_return_of_unrolled_reservation(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service=client.app.state.session_service
    source,prompt=_prompt(client,sid)
    state=_state(client,sid)
    version=state.state_version
    state.character_states['investigator-1'].is_unconscious=True
    state.state_version+=1
    service.repository.save(state,expected_version=version,reason='synthetic_chase_task_incapacitated')
    before=_state(client,sid)
    backend=RecordingDiceBackend(20)
    service.dice_execution_backend=backend
    with pytest.raises((ValueError,ConflictError)):
        _roll(client,sid,source,prompt)
    assert not backend.requests and _state(client,sid)==before
    service.cancel_investigator_check(sid,prompt.action_id,KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID,expected_state_version=before.state_version))
    assert _state(client,sid).chase_context.pursuers[0].movement_actions_remaining==2


def test_task_cannot_be_bypassed_with_firearm_declaration(client: TestClient) -> None:
    from coc_runner.domain.chase import ChaseFirearmMode
    from tests.test_positioned_chase_firearm_conflict import _declare
    sid, _ = _prepare_active_chase(client)
    _prompt(client,sid)
    before=_state(client,sid)
    with pytest.raises(ConflictError):
        _declare(client,sid,before.state_version,mode=ChaseFirearmMode.SHOOT_WHILE_MOVING)
    assert _state(client,sid)==before


def test_luck_adjustment_keeps_chase_cost_without_repeating_rng(client: TestClient) -> None:
    from coc_runner.domain.models import InvestigatorLuckSpendRequest
    sid,_=_prepare_active_chase(client)
    service=client.app.state.session_service
    backend=RecordingDiceBackend(50)
    service.dice_execution_backend=backend
    source,prompt=_prompt(client,sid)
    receipt=_roll(client,sid,source,prompt).authoritative_action
    assert not receipt.structured_action['success']
    service.spend_investigator_luck(sid,InvestigatorLuckSpendRequest(
        actor_id='investigator-1',rule_check_receipt_action_id=receipt.action_id,
        expected_state_version=_state(client,sid).state_version))
    assert _state(client,sid).chase_context.pursuers[0].movement_actions_remaining==1
    assert len(backend.requests)==1
    before=_state(client,sid)
    with pytest.raises(ConflictError):
        service.perform_investigator_chase_action(sid,InvestigatorChaseActionRequest(
            actor_id='investigator-1',action_type='end_turn',positions_to_move=0,expected_state_version=before.state_version))
    assert _state(client,sid)==before
    _narrate(client,sid,source)


def test_private_task_declaration_and_receipt_do_not_leak_to_other_pursuers(client: TestClient) -> None:
    from coc_runner.domain.models import PlayerActionRequest
    sid,_=_prepare_active_chase(client)
    service=client.app.state.session_service
    declaration=service.submit_player_action(sid,PlayerActionRequest(
        actor_id='investigator-1',action_text='PRIVATE_CHASE_TASK: 我核对不愿告诉同伴的符号。',
        visibility_scope='investigator_private',visible_to=['investigator-1'],
        expected_state_version=_state(client,sid).state_version)).authoritative_action
    prompt=service.request_investigator_check(sid,KeeperCheckPromptRequest(
        operator_id=KEEPER_ID,target_actor_id='investigator-1',source_player_action_id=declaration.action_id,
        check_kind='skill',check_name='侦查',expected_state_version=_state(client,sid).state_version))
    service.dice_execution_backend=RecordingDiceBackend(20)
    receipt=_roll(client,sid,declaration.action_id,prompt).authoritative_action
    peer=client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert 'PRIVATE_CHASE_TASK' not in peer and receipt.action_id not in peer
    assert prompt.action_id not in peer
    assert 'PRIVATE_CHASE_TASK' in client.get(f'/app/sessions/{sid}/investigator/investigator-1').text


@pytest.mark.parametrize('value', [None, True, '1', -1, 99])
def test_malformed_saved_cost_cannot_release_or_consume_ap(client: TestClient, value: object) -> None:
    sid,_=_prepare_active_chase(client)
    _,prompt=_prompt(client,sid)
    state=_state(client,sid)
    slot=dict(prompt.structured_action['chase_action_context'])
    slot['action_point_cost']=value
    with pytest.raises(ConflictError):
        validate_chase_action_reservation(state,'investigator-1',slot)
    assert _state(client,sid)==state
