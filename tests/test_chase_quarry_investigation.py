from __future__ import annotations

import pytest
import re
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AuthoritativeAction, InvestigatorSkillCheckRequest, InvestigatorAttributeCheckRequest,
    KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest, KeeperChaseDecisionRequest,
    PlayerActionRequest, InvestigatorSkillCheckResponse, InvestigatorAttributeCheckResponse,
)
from coc_runner.domain.chase_quarry import InvestigatorQuarryChaseActionRequest
from coc_runner.domain.chase_course import KeeperChaseObstaclePlacementRequest
from coc_runner.domain.chase_investigation import validate_chase_action_reservation
from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.main import create_app
from tests.test_chase_quarry_course import _human_target, _state
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_session_import import KEEPER_ID
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action


def _prompt(client: TestClient, sid: str, **changes: object) -> tuple[str, AuthoritativeAction]:
    source = _declare_action(client, sid, actor_id='investigator-2', text='我停下来检查侧门锁扣，寻找脱身路线。')
    values = dict(operator_id=KEEPER_ID, target_actor_id='investigator-2', source_player_action_id=source,
                  check_kind='skill', check_name='侦查', difficulty='hard', chase_action_point_cost=1,
                  expected_state_version=_state(client, sid).state_version)
    return source, client.app.state.session_service.request_investigator_check(
        sid, KeeperCheckPromptRequest(**(values | changes)))


def _roll(client: TestClient, sid: str, source: str, prompt: AuthoritativeAction) -> InvestigatorSkillCheckResponse | InvestigatorAttributeCheckResponse:
    args = dict(actor_id='investigator-2', source_player_action_id=source,
                check_prompt_action_id=prompt.action_id, expected_state_version=_state(client, sid).state_version,
                bonus_dice=prompt.structured_action['bonus_dice'], penalty_dice=prompt.structured_action['penalty_dice'])
    service = client.app.state.session_service
    if prompt.structured_action['check_kind'] == 'skill':
        return service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            skill_name=prompt.structured_action['check_name'], **args))
    return service.perform_investigator_attribute_check(sid, InvestigatorAttributeCheckRequest(
        attribute_name=prompt.structured_action['check_name'], **args))


def _cancel(client: TestClient, sid: str, prompt: AuthoritativeAction) -> AuthoritativeAction:
    return client.app.state.session_service.cancel_investigator_check(sid, prompt.action_id,
        KeeperCheckPromptCancelRequest(operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version))


def _close(client: TestClient, sid: str, source: str, *, expected: int = 201) -> None:
    response = client.post(f'/sessions/{sid}/keeper/narration', json={
        'operator_id': KEEPER_ID, 'expected_state_version': _state(client, sid).state_version,
        'narration_text': '锁扣尚未打开；你找到了还可以继续调查的侧窗，没有自动开放线索。',
        'visibility_scope': 'public', 'source_player_action_ids': [source], 'narration_confirmed': True,
    })
    assert response.status_code == expected


def _end(client: TestClient, sid: str) -> None:
    state = _state(client, sid)
    client.app.state.session_service.perform_quarry_chase_action(sid, InvestigatorQuarryChaseActionRequest(
        actor_id='investigator-2', chase_id=state.chase_context.chase_id,
        expected_state_version=state.state_version, action_type='end_turn', positions_to_move=0))


def test_human_quarry_can_reserve_its_current_ap_for_an_investigation(client: TestClient) -> None:
    sid = _human_target(client)
    before = _state(client, sid)
    _, prompt = _prompt(client, sid)
    after = _state(client, sid)
    slot = prompt.structured_action['chase_action_context']
    assert slot['actor_id'] == 'investigator-2' and slot['position'] == before.chase_context.quarry_position
    assert after.chase_context.quarry_turn.movement_actions_remaining == before.chase_context.quarry_turn.movement_actions_remaining - 1
    assert after.chase_context.quarry_position == before.chase_context.quarry_position


def test_keeper_can_see_the_quarrys_pending_investigation_form(client: TestClient) -> None:
    sid = _human_target(client)
    _declare_action(client, sid, actor_id='investigator-2', text='我停下来检查侧门锁扣。')
    html = client.get(f'/app/sessions/{sid}/keeper').text
    assert 'name="chase_action_point_cost"' in html
    assert 'target_actor_id" value="investigator-2"' in html


@pytest.mark.parametrize('kind,name,total', [('skill', '侦查', 20), ('skill', '侦查', 90),
                                         ('attribute', 'dexterity', 20), ('attribute', 'dexterity', 90)])
def test_quarry_task_rolls_once_and_preserves_position_world_and_resources(
    client: TestClient, kind: str, name: str, total: int,
) -> None:
    sid = _human_target(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(total)
    service.dice_execution_backend = backend
    before = _state(client, sid)
    source, prompt = _prompt(client, sid, check_kind=kind, check_name=name)
    reserved = _state(client, sid)
    receipt = _roll(client, sid, source, prompt).authoritative_action
    after = _state(client, sid)
    assert after.chase_context == reserved.chase_context
    assert after.chase_context.quarry_turn.movement_actions_remaining == 0
    assert after.chase_context.current_turn_actor_id == 'investigator-2'
    assert after.current_scene == before.current_scene and after.canonical_state == before.canonical_state
    for actor in before.character_states:
        for field in ('current_hit_points', 'current_sanity', 'current_magic_points', 'current_luck', 'weapon_states'):
            assert getattr(after.character_states[actor], field) == getattr(before.character_states[actor], field)
    assert receipt.structured_action['success'] == (total == 20)
    assert receipt.structured_action['chase_action_context'] == prompt.structured_action['chase_action_context']
    assert receipt.structured_action['chase_action_consumed'] is True
    assert not pending_check_prompts(after) and len(backend.requests) == 1
    with pytest.raises((ConflictError, ValueError)):
        _roll(client, sid, source, prompt)
    with pytest.raises(ConflictError):
        _cancel(client, sid, prompt)
    assert len(backend.requests) == 1 and _state(client, sid) == after


def test_quarry_task_blocks_movement_abort_and_new_course_until_manual_closure(client: TestClient) -> None:
    sid = _human_target(client)
    service = client.app.state.session_service
    source, prompt = _prompt(client, sid)
    _close(client, sid, source, expected=409)
    for rolled in (False, True):
        if rolled:
            service.dice_execution_backend = RecordingDiceBackend(90)
            _roll(client, sid, source, prompt)
        before = _state(client, sid)
        for action_type, steps in (('move', 1), ('end_turn', 0)):
            with pytest.raises(ConflictError):
                service.perform_quarry_chase_action(sid, InvestigatorQuarryChaseActionRequest(
                    actor_id='investigator-2', chase_id=before.chase_context.chase_id,
                    expected_state_version=before.state_version, action_type=action_type, positions_to_move=steps))
        with pytest.raises(ConflictError):
            service.decide_chase_outcome(sid, KeeperChaseDecisionRequest(operator_id=KEEPER_ID,
                expected_state_version=before.state_version, decision='abort'))
        with pytest.raises(ConflictError):
            service.place_keeper_chase_obstacle(sid, KeeperChaseObstaclePlacementRequest(operator_id=KEEPER_ID,
                expected_state_version=before.state_version, chase_id=before.chase_context.chase_id,
                label='前方未确认的门', position=before.chase_context.quarry_position + 2, placement_confirmed=True))
        assert _state(client, sid) == before
        own = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
        assert '等待 Keeper 裁定' in own or '再等待 Keeper 裁定' in own
        assert '/investigator/investigator-2/chase/quarry-action' not in own
    _close(client, sid, source)
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert '完成操作，结束本轮追逐行动' in own and 'max="0"' not in own
    _end(client, sid)
    assert _state(client, sid).chase_context.quarry_turn is None
    assert _state(client, sid).chase_context.current_turn_actor_id != 'investigator-2'


def test_cancel_refunds_only_the_quarry_pool_without_dice_or_reusing_prompt(client: TestClient) -> None:
    sid = _human_target(client)
    before = _state(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    source, prompt = _prompt(client, sid)
    _cancel(client, sid, prompt)
    after = _state(client, sid)
    assert after.chase_context == before.chase_context and not backend.requests
    with pytest.raises(ConflictError):
        _cancel(client, sid, prompt)
    with pytest.raises(ConflictError):
        _roll(client, sid, source, prompt)
    assert _state(client, sid) == after and not backend.requests


def test_incapacitated_quarry_cannot_roll_but_keeper_can_return_unrolled_reservation(client: TestClient) -> None:
    sid = _human_target(client)
    source, prompt = _prompt(client, sid)
    service = client.app.state.session_service
    current = _state(client, sid)
    version = current.state_version
    current.character_states['investigator-2'].is_unconscious = True
    current.state_version += 1
    service.repository.save(current, expected_version=version, reason='synthetic_quarry_task_incapacitated')
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    with pytest.raises((ValueError, ConflictError)):
        _roll(client, sid, source, prompt)
    assert not backend.requests and _state(client, sid) == before
    _cancel(client, sid, prompt)
    assert _state(client, sid).chase_context.quarry_turn.movement_actions_remaining == 1


@pytest.mark.parametrize('rolled', [False, True])
def test_restart_preserves_quarry_reservation_and_manual_closure(client: TestClient, rolled: bool) -> None:
    sid = _human_target(client)
    source, prompt = _prompt(client, sid)
    if rolled:
        client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(20)
        _roll(client, sid, source, prompt)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == before
        if not rolled:
            resumed.app.state.session_service.dice_execution_backend = RecordingDiceBackend(20)
            _roll(resumed, sid, source, prompt)
        _close(resumed, sid, source)
        _end(resumed, sid)
        assert _state(resumed, sid).chase_context.current_turn_actor_id != 'investigator-2'


def test_excessive_cost_and_wrong_action_slot_do_not_reserve_quarry_ap(client: TestClient) -> None:
    sid = _human_target(client)
    service = client.app.state.session_service
    source = _declare_action(client, sid, actor_id='investigator-2')
    before = _state(client, sid)
    request = dict(operator_id=KEEPER_ID, target_actor_id='investigator-2', source_player_action_id=source,
                   check_kind='skill', check_name='侦查', expected_state_version=before.state_version)
    with pytest.raises(ValueError):
        service.request_investigator_check(sid, KeeperCheckPromptRequest(**request, chase_action_point_cost=2))
    assert _state(client, sid) == before
    _end(client, sid)
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.request_investigator_check(sid, KeeperCheckPromptRequest(**(request | {'expected_state_version': before.state_version})))
    assert _state(client, sid) == before


def test_concurrent_quarry_reservation_consumes_once(client: TestClient) -> None:
    sid = _human_target(client)
    source = _declare_action(client, sid, actor_id='investigator-2')
    before = _state(client, sid)
    service = client.app.state.session_service
    request = KeeperCheckPromptRequest(operator_id=KEEPER_ID, target_actor_id='investigator-2',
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
        assert list(pool.map(attempt, range(4))).count(True) == 1
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert after.chase_context.quarry_turn.movement_actions_remaining == 0


def test_concurrent_quarry_check_executes_one_roll(client: TestClient) -> None:
    sid = _human_target(client)
    source, prompt = _prompt(client, sid)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    client.app.state.session_service.dice_execution_backend = backend
    barrier = Barrier(4)
    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            _roll(client, sid, source, prompt)
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(4))).count(True) == 1
    assert len(backend.requests) == 1 and _state(client, sid).state_version == before.state_version + 1


def test_protected_quarry_requested_check_requires_personal_confirmation(client: TestClient) -> None:
    sid = _human_target(client)
    _, prompt = _prompt(client, sid)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    client.app.state.session_service.dice_execution_backend = backend
    origin = 'http://127.0.0.1:8765'
    access = client.app.state.session_role_access
    access.reserve(sid)
    path = f'/app/sessions/{sid}/investigator/investigator-2/requested-check'
    data = dict(check_prompt_action_id=prompt.action_id, expected_state_version=before.state_version)
    for role in ('keeper', 'investigator-1', 'investigator-2'):
        with TestClient(client.app, base_url=origin, client=('127.0.0.1', 42000)) as actor:
            join = f'/app/sessions/{sid}/join'
            assert actor.get(join).status_code == 200
            assert actor.post(join, data={'code': access.code_for(sid, role)},
                headers={'origin': origin}, follow_redirects=False).status_code == 303
            client.app.state.session_service.dice_execution_backend = backend
            response = actor.post(path, data=data, headers={'origin': origin}, follow_redirects=False)
            if role == 'investigator-2':
                assert response.status_code == 303 and len(backend.requests) == 1
                assert '本次操作消耗 1 AP' in actor.get(response.headers['location']).text
            else:
                assert response.status_code == 403 and not backend.requests
                assert _state(client, sid) == before


@pytest.mark.parametrize('kind,name', [('skill', '侦查'), ('attribute', 'dexterity')])
def test_historical_quarry_check_shows_ap_cost_after_closure_and_restart(client: TestClient, kind: str, name: str) -> None:
    sid = _human_target(client)
    source, prompt = _prompt(client, sid, check_kind=kind, check_name=name)
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(90)
    receipt = _roll(client, sid, source, prompt).authoritative_action
    _close(client, sid, source)
    _end(client, sid)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        page = resumed.get(f'/app/sessions/{sid}/investigator/investigator-2', params={
            'demo_result': 'rule-check-recorded', 'receipt_action_id': receipt.action_id})
        panel = re.search(r'<h2>最近一次(?:技能|属性)检定</h2>.*?</section>', page.text, flags=re.S)
        assert panel is not None and '本次操作消耗 1 AP' in panel.group(0)
        assert '要求困难' in panel.group(0)
        assert _state(resumed, sid) == before


def test_private_quarry_task_does_not_leak_to_other_players(client: TestClient) -> None:
    sid = _human_target(client)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(actor_id='investigator-2',
        action_text='PRIVATE_QUARRY_TASK: 我辨认自己的私人暗号。', visibility_scope='investigator_private',
        visible_to=['investigator-2'], expected_state_version=_state(client, sid).state_version)).authoritative_action
    prompt = service.request_investigator_check(sid, KeeperCheckPromptRequest(operator_id=KEEPER_ID,
        target_actor_id='investigator-2', source_player_action_id=source.action_id, check_kind='skill', check_name='侦查',
        expected_state_version=_state(client, sid).state_version))
    service.dice_execution_backend = RecordingDiceBackend(20)
    receipt = _roll(client, sid, source.action_id, prompt).authoritative_action
    peer = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert 'PRIVATE_QUARRY_TASK' not in peer and prompt.action_id not in peer and receipt.action_id not in peer
    response = client.post(f'/sessions/{sid}/keeper/narration', json={
        'operator_id': KEEPER_ID, 'expected_state_version': _state(client, sid).state_version,
        'narration_text': 'PRIVATE_QUARRY_OUTCOME: 你认出了这枚暗号，仍需下一步调查。',
        'visibility_scope': 'investigator_private', 'recipient_actor_id': 'investigator-2',
        'source_player_action_ids': [source.action_id], 'narration_confirmed': True,
    })
    assert response.status_code == 201
    assert 'PRIVATE_QUARRY_OUTCOME' not in client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert 'PRIVATE_QUARRY_OUTCOME' in client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    _end(client, sid)


@pytest.mark.parametrize('field,value', [('action_point_cost', True), ('action_point_cost', '1'),
                                      ('position', -1), ('actor_id', 'investigator-1'), ('chase_id', 'old-chase')])
def test_malformed_or_mismatched_quarry_reservation_fails_closed(client: TestClient, field: str, value: object) -> None:
    sid = _human_target(client)
    _, prompt = _prompt(client, sid)
    before = _state(client, sid)
    slot = dict(prompt.structured_action['chase_action_context'])
    slot[field] = value
    with pytest.raises(ConflictError):
        validate_chase_action_reservation(before, 'investigator-2', slot)
    assert _state(client, sid) == before
