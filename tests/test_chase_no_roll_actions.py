from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.chase_investigation import chase_action_point_pool
from coc_runner.domain.chase_time_action import KeeperChaseNoRollActionRequest, plan_no_roll_chase_action
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest, KeeperNarrationRequest,
    ManualActionRequest, PlayerActionRequest, InvestigatorChaseActionRequest, SessionStatus, VisibilityScope, KPDraftRequest,
)
from coc_runner.domain.chase_quarry import InvestigatorQuarryChaseActionRequest
from coc_runner.main import create_app
from tests.test_chase_quarry_course import _human_target, _state
from tests.test_chase_investigation_actions import _prompt, _roll
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_positioned_chase_firearm_conflict import _prepare_active_chase
from tests.test_session_import import KEEPER_ID
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action


def _setup(client: TestClient, *, quarry: bool = False) -> tuple[str, str, str]:
    sid = _human_target(client) if quarry else _prepare_active_chase(client)[0]
    actor = 'investigator-2' if quarry else 'investigator-1'
    source = _declare_action(client, sid, actor_id=actor, text='我停下来系紧松开的鞋带，再继续跑。')
    return sid, actor, source


def _request(client: TestClient, sid: str, source: str, **changes: object) -> KeeperChaseNoRollActionRequest:
    state = _state(client, sid)
    values = dict(operator_id=KEEPER_ID, expected_state_version=state.state_version,
        chase_id=state.chase_context.chase_id, chase_action_point_cost=1,
        source_player_action_ids=[source], narration_confirmed=True,
        narration_text='你在原地系好了鞋带；没有发生移动，也没有获得新的线索。')
    return KeeperChaseNoRollActionRequest(**(values | changes))


@pytest.mark.parametrize('quarry,cost', [(False, 1), (False, 2), (True, 1)])
def test_timed_action_atomically_closes_declaration_and_charges_only_actor_ap(
    client: TestClient, quarry: bool, cost: int,
) -> None:
    sid, actor, source = _setup(client, quarry=quarry)
    before = _state(client, sid)
    backend = RecordingDiceBackend(50)
    service = client.app.state.session_service
    service.dice_execution_backend = backend
    result = service.record_chase_no_roll_action(sid, _request(client, sid, source, chase_action_point_cost=cost))
    after = _state(client, sid)
    expected_chase = before.chase_context.model_copy(deep=True)
    chase_action_point_pool(expected_chase, actor).movement_actions_remaining -= cost
    assert after.chase_context == expected_chase
    assert after.chase_context.current_turn_actor_id == actor
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert source not in inspect_player_turn(after).source_action_ids
    assert result.authoritative_action.structured_action['no_roll_chase_task'] is True
    assert result.authoritative_action.structured_action['chase_action_context']['action_point_cost'] == cost
    assert not backend.requests and not any(result.authoritative_action.effects.model_dump().values())
    assert after.character_states == before.character_states
    assert after.canonical_state == before.canonical_state and after.current_scene == before.current_scene
    with pytest.raises((ConflictError, ValueError)):
        service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == after


@pytest.mark.parametrize('changes', [
    {'chase_action_point_cost': 3}, {'chase_id': 'old-chase'}, {'narration_confirmed': False},
    {'operator_id': 'investigator-1'}, {'source_player_action_ids': ['missing-source']},
    {'expected_state_version': 1},
])
def test_invalid_authorization_source_version_or_cost_never_charges_ap(client: TestClient, changes: dict) -> None:
    sid, _, source = _setup(client)
    before = _state(client, sid)
    with pytest.raises((PermissionError, ValueError, ConflictError)):
        client.app.state.session_service.record_chase_no_roll_action(sid, _request(client, sid, source, **changes))
    assert _state(client, sid) == before


@pytest.mark.parametrize('changes', [
    {'chase_action_point_cost': 0}, {'chase_action_point_cost': -1}, {'chase_action_point_cost': 1.5},
    {'chase_action_point_cost': True}, {'chase_action_point_cost': '1'},
    {'source_player_action_ids': []}, {'source_player_action_ids': ['one', 'two']},
    {'confirmed_beat_id': 'beat', 'beat_outcome_confirmed': True},
    {'effects': {'scene_transitions': []}},
])
def test_request_schema_does_not_allow_free_actions_coercion_or_effect_injection(client: TestClient, changes: dict) -> None:
    sid, _, source = _setup(client)
    before = _state(client, sid)
    with pytest.raises(ValidationError):
        _request(client, sid, source, **changes)
    assert _state(client, sid) == before


def test_other_turn_and_paused_session_are_rejected(client: TestClient) -> None:
    sid, _, _ = _setup(client)
    source = _declare_action(client, sid, actor_id='investigator-2')
    before = _state(client, sid)
    with pytest.raises(ValueError):
        client.app.state.session_service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before
    version = before.state_version
    before.status = SessionStatus.PAUSED
    before.state_version += 1
    client.app.state.session_service.repository.save(before, expected_version=version, reason='synthetic_pause')
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        client.app.state.session_service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


@pytest.mark.parametrize('rolled', [False, True])
def test_reserved_or_rolled_task_cannot_be_charged_again(client: TestClient, rolled: bool) -> None:
    sid, _ = _prepare_active_chase(client)
    source, prompt = _prompt(client, sid)
    if rolled:
        client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(20)
        _roll(client, sid, source, prompt)
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        client.app.state.session_service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_cancelled_unrolled_check_may_be_replaced_with_explicit_no_roll_outcome(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    source, prompt = _prompt(client, sid)
    service = client.app.state.session_service
    service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version))
    service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid).chase_context.pursuers[0].movement_actions_remaining == 1


def test_save_failure_does_not_partially_consume_ap_or_close_source(client: TestClient, monkeypatch) -> None:
    sid, _, source = _setup(client)
    service = client.app.state.session_service
    before = _state(client, sid)
    def reject_save(*args, **kwargs) -> None:
        raise ConflictError('synthetic_save_conflict')
    monkeypatch.setattr(service.repository, 'save', reject_save)
    with pytest.raises(ConflictError):
        service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_concurrent_confirmations_consume_once_and_stale_form_cannot_replay(client: TestClient) -> None:
    sid, _, source = _setup(client)
    request = _request(client, sid, source)
    before = _state(client, sid)
    service = client.app.state.session_service
    barrier = Barrier(4)
    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.record_chase_no_roll_action(sid, request)
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(4))).count(True) == 1
    assert _state(client, sid).state_version == before.state_version + 1
    assert _state(client, sid).chase_context.pursuers[0].movement_actions_remaining == 1


def test_generic_manual_action_cannot_forge_no_roll_receipt(client: TestClient) -> None:
    sid, _, _ = _setup(client)
    before = _state(client, sid)
    with pytest.raises(ValueError):
        client.app.state.session_service.submit_manual_action(sid, ManualActionRequest(
            operator_id=KEEPER_ID, expected_state_version=before.state_version, action_text='伪造扣费',
            structured_action={'type': 'keeper_narration', 'no_roll_chase_task': True}))
    assert _state(client, sid) == before


def test_normal_narration_does_not_turn_instant_speech_into_paid_actions(client: TestClient) -> None:
    sid, _, source = _setup(client)
    before = _state(client, sid)
    request = _request(client, sid, source)
    client.app.state.session_service.record_keeper_narration(sid, KeeperNarrationRequest.model_validate(
        request.model_dump(exclude={'chase_id', 'chase_action_point_cost'})))
    assert _state(client, sid).chase_context == before.chase_context


@pytest.mark.parametrize('mutation', ['inactive_chase', 'simplified_chase', 'unconscious', 'empty_ap'])
def test_non_actionable_chase_or_actor_cannot_pay_for_a_no_roll_task(client: TestClient, mutation: str) -> None:
    from coc_runner.domain.chase import ChaseStatus, ChaseRulesProfile
    sid, actor, source = _setup(client)
    current = _state(client, sid)
    version = current.state_version
    if mutation == 'inactive_chase':
        current.chase_context.status = ChaseStatus.AWAITING_KEEPER_RESOLUTION
    elif mutation == 'simplified_chase':
        current.chase_context.rules_profile = ChaseRulesProfile.LEGACY_GAP
    elif mutation == 'unconscious':
        current.character_states[actor].is_unconscious = True
    else:
        chase_action_point_pool(current.chase_context, actor).movement_actions_remaining = 0
    if mutation in {'inactive_chase', 'simplified_chase'}:
        with pytest.raises((ValueError, ConflictError)):
            plan_no_roll_chase_action(current, actor_id=actor, chase_id=current.chase_context.chase_id, cost=1)
        assert _state(client, sid).state_version == version
        return
    current.state_version += 1
    client.app.state.session_service.repository.save(current, expected_version=version, reason='synthetic_no_roll_blocker')
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        client.app.state.session_service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_pending_draft_must_be_reviewed_before_the_no_roll_ruling(client: TestClient) -> None:
    sid, _, source = _setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(draft_text='尚未审阅的候选结果。',
        expected_state_version=_state(client, sid).state_version,
        structured_action={'type': 'generic_supervised_outcome', 'source_player_action_ids': [source]}))
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        service.record_chase_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_group_declaration_web_form_preserves_the_original_recipients(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(actor_id='investigator-1',
        action_text='我停下来给同伴示意停步。', visibility_scope='shared_subset',
        visible_to=['investigator-1', 'investigator-2'], expected_state_version=_state(client, sid).state_version)).authoritative_action
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert 'name="narration_recipient__investigator-1"' in page.text
    response = client.post(f'/app/sessions/{sid}/keeper/chase/no-roll-action', data={
        'operator_id': KEEPER_ID, 'expected_state_version': _state(client, sid).state_version,
        'chase_id': _state(client, sid).chase_context.chase_id, 'chase_action_point_cost': 1,
        'source_player_action_id': source.action_id, 'narration_text': '你的同伴看到了手势，但尚未移动。',
        'narration_confirmed': 'true', 'visibility_scope': 'shared_subset',
        'narration_recipient__investigator-1': 'true', 'narration_recipient__investigator-2': 'true',
    }, follow_redirects=False)
    assert response.status_code == 303
    action = _state(client, sid).authoritative_actions[-1]
    assert action.visibility_scope == VisibilityScope.SHARED_SUBSET
    assert set(action.visible_to) == {'investigator-1', 'investigator-2'}


@pytest.mark.parametrize('quarry', [False, True])
def test_web_form_result_and_restart_preserve_no_roll_cost_and_manual_end(client: TestClient, quarry: bool) -> None:
    sid, actor, source = _setup(client, quarry=quarry)
    before = _state(client, sid)
    cost = chase_action_point_pool(before.chase_context, actor).movement_actions_remaining
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert '无骰追逐操作' in page.text and '确认无骰操作并扣除 AP' in page.text
    data = _request(client, sid, source, chase_action_point_cost=cost).model_dump()
    data['source_player_action_id'] = data.pop('source_player_action_ids')[0]
    data['narration_confirmed'] = 'true'
    data = {key: value for key, value in data.items() if value is not None and not isinstance(value, list)}
    response = client.post(f'/app/sessions/{sid}/keeper/chase/no-roll-action', data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = _state(client, sid)
    assert f'本次操作消耗 {cost} AP' in client.get(response.headers['location']).text
    own = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
    assert f'本次操作消耗 {cost} AP' in own
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == after
        assert f'本次操作消耗 {cost} AP' in resumed.get(response.headers['location']).text
        service = resumed.app.state.session_service
        args = dict(actor_id=actor, expected_state_version=after.state_version, action_type='end_turn', positions_to_move=0)
        if quarry:
            service.perform_quarry_chase_action(sid, InvestigatorQuarryChaseActionRequest(
                chase_id=after.chase_context.chase_id, **args))
        else:
            service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(**args))
        assert _state(resumed, sid).chase_context.current_turn_actor_id != actor


def test_private_result_does_not_relay_to_peer_without_explicit_sharing(client: TestClient) -> None:
    sid = _human_target(client)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(actor_id='investigator-2',
        action_text='PRIVATE_TIMED_INTENT: 我整理自己的私人物品。', visibility_scope='investigator_private',
        visible_to=['investigator-2'], expected_state_version=_state(client, sid).state_version)).authoritative_action
    request = _request(client, sid, source.action_id, narration_text='PRIVATE_TIMED_RESULT: 你整理好了私人物品。')
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.record_chase_no_roll_action(sid, request)
    assert _state(client, sid) == before
    service.record_chase_no_roll_action(sid, request.model_copy(update={
        'visibility_scope': VisibilityScope.INVESTIGATOR_PRIVATE, 'recipient_actor_id': 'investigator-2'}))
    peer = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert 'PRIVATE_TIMED_INTENT' not in peer and 'PRIVATE_TIMED_RESULT' not in peer
    assert 'PRIVATE_TIMED_RESULT' in own and '本次操作消耗 1 AP' in own


def test_only_authenticated_keeper_may_confirm_the_players_no_roll_action(client: TestClient) -> None:
    sid, _, source = _setup(client)
    before = _state(client, sid)
    request = _request(client, sid, source)
    access = client.app.state.session_role_access
    access.reserve(sid)
    origin = 'http://127.0.0.1:8765'
    for role in ('investigator-1', 'investigator-2', 'keeper'):
        with TestClient(client.app, base_url=origin, client=('127.0.0.1', 42000)) as actor:
            join = f'/app/sessions/{sid}/join'
            assert actor.get(join).status_code == 200
            assert actor.post(join, data={'code': access.code_for(sid, role)},
                headers={'origin': origin}, follow_redirects=False).status_code == 303
            result = actor.post(f'/sessions/{sid}/keeper/chase/no-roll-action',
                json=request.model_dump(mode='json'), headers={'origin': origin})
            assert result.status_code == (201 if role == 'keeper' else 403)
            if role != 'keeper':
                assert _state(client, sid) == before
