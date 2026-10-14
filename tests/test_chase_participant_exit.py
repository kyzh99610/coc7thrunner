from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain import models
from coc_runner.domain.chase import ChaseActionType, ChaseStatus
from coc_runner.domain.chase_participation import plan_chase_participant_exit
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.main import create_app
from tests.test_escape_chase_workflow import _prepare, _request, _act, _decision
from tests.test_positioned_chase_workflow import (
    _start_active_session, _start_positioned_chase, _speed_check, _fixed_rolls, _roll,
)
from tests.test_session_import import KEEPER_ID


def _exit(client: TestClient, sid: str, actor: str, **changes: object) -> models.SessionEvent:
    service = client.app.state.session_service
    state = service.repository.get(sid)
    request = models.KeeperChaseParticipantExitRequest.model_validate({
        'operator_id': KEEPER_ID, 'expected_state_version': state.state_version,
        'chase_id': state.chase_context.chase_id, 'actor_id': actor,
        'reason': 'PRIVATE_EXIT_REASON', 'exit_confirmed': True, **changes,
    })
    return service.exit_keeper_chase_participant(sid, request)


def _positioned(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> str:
    sid, version = _start_active_session(client)
    _start_positioned_chase(client, sid, version, quarry_dexterity=30)
    _fixed_rolls(monkeypatch, iter([_roll(40, RollOutcome.SUCCESS), _roll(40, RollOutcome.SUCCESS)]))
    service = client.app.state.session_service
    for actor in ('investigator-1', 'investigator-2'):
        _speed_check(client, sid, actor, service.repository.get(sid).state_version)
    return sid


def test_missing_investigator_can_exit_without_aborting_the_rest(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    before = service.repository.get(sid)
    event = _exit(client, sid, 'investigator-2')
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert after.chase_context.status == ChaseStatus.ACTIVE
    assert after.chase_context.withdrawn_actor_ids == ['investigator-2']
    assert after.chase_context.current_gap == before.chase_context.current_gap
    assert after.chase_context.action_history == before.chase_context.action_history
    assert after.character_states == before.character_states
    assert after.investigator_scenes == before.investigator_scenes
    assert after.canonical_state == before.canonical_state
    assert event.visible_to == ['investigator-2']
    for actor in ('investigator-1', 'investigator-2', 'investigator-4'):
        page = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
        assert ('PRIVATE_EXIT_REASON' in page) is (actor == 'investigator-2')
    with pytest.raises((PermissionError, ValueError, ConflictError)):
        _act(client, sid, 'investigator-2')
    assert service.repository.get(sid) == after


@pytest.mark.parametrize('state_field,value', [('current_hit_points', 0), ('is_unconscious', True), ('is_dying', True), ('death_confirmed', True)])
def test_incapacitated_pursuer_cannot_roll_to_catch_target(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, state_field: str, value: object,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid, direction='pursuit'))
    state = service.repository.get(sid)
    version = state.state_version
    setattr(state.character_states['investigator-1'], state_field, value)
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_incapacitated_chase_actor')
    before = service.repository.get(sid)
    monkeypatch.setattr(service, '_execute_dice_check', lambda **kwargs: pytest.fail('Incapacitated actor rolled'))
    with pytest.raises(ValueError):
        _act(client, sid)
    assert service.repository.get(sid) == before
    _exit(client, sid, 'investigator-1')
    assert service.repository.get(sid).chase_context.status == ChaseStatus.ACTIVE


def test_exit_closes_completed_simplified_round_without_rerolling(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS)]))
    _act(client, sid)
    before = service.repository.get(sid)
    _exit(client, sid, 'investigator-2')
    chase = service.repository.get(sid).chase_context
    assert chase.round_number == 2 and chase.acted_actor_ids == []
    assert chase.current_gap == before.chase_context.current_gap
    assert chase.action_history == before.chase_context.action_history


def test_exit_at_round_limit_waits_for_keeper_not_automatic_escape(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid, max_rounds=1))
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS)]))
    _act(client, sid)
    _exit(client, sid, 'investigator-2')
    chase = service.repository.get(sid).chase_context
    assert chase.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert chase.outcome_candidate.value == 'unresolved'
    _decision(client, sid, 'continue')
    state = service.repository.get(sid)
    assert state.chase_context.withdrawn_actor_ids == ['investigator-2']
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS)]))
    _act(client, sid)
    chase = service.repository.get(sid).chase_context
    assert chase.round_number == 2 and chase.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert chase.outcome_candidate.value == 'unresolved'


def test_last_exit_aborts_without_catch_escape_or_scene_movement(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    before = service.repository.get(sid)
    _exit(client, sid, 'investigator-1')
    _exit(client, sid, 'investigator-2')
    after = service.repository.get(sid)
    assert after.chase_context.status == ChaseStatus.ABORTED
    assert after.chase_context.outcome_candidate is None
    assert after.chase_context.resolved_by_operator_id == KEEPER_ID
    assert after.investigator_scenes == before.investigator_scenes
    assert after.character_states == before.character_states
    assert after.canonical_state == before.canonical_state
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after


def test_current_positioned_pursuer_exits_without_resetting_other_action_points(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _positioned(client, monkeypatch)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert before.chase_context.current_turn_actor_id == 'investigator-1'
    _exit(client, sid, 'investigator-1')
    after = service.repository.get(sid)
    assert after.chase_context.current_turn_actor_id == 'investigator-2'
    assert after.chase_context.round_number == 1
    assert after.chase_context.pursuers[1] == before.chase_context.pursuers[1]
    assert after.chase_context.pursuers[0].movement_actions_remaining == 0
    assert after.chase_context.speed_check_history == before.chase_context.speed_check_history
    assert after.chase_context.quarry_movement_history == before.chase_context.quarry_movement_history
    for _ in range(2):
        state = service.repository.get(sid)
        service.perform_investigator_chase_action(sid, models.InvestigatorChaseActionRequest(
            actor_id='investigator-2', action_type=ChaseActionType.END_TURN,
            positions_to_move=0,
            expected_state_version=state.state_version,
        ))
        after = service.repository.get(sid)
        assert after.chase_context.current_turn_actor_id != 'investigator-1'
        assert after.chase_context.pursuers[0].movement_actions_remaining == 0
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after


def test_setup_exit_does_not_require_missing_players_speed_roll(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, version = _start_active_session(client)
    service = client.app.state.session_service
    _start_positioned_chase(client, sid, version, quarry_dexterity=30)
    _fixed_rolls(monkeypatch, iter([_roll(40, RollOutcome.SUCCESS)]))
    _speed_check(client, sid, 'investigator-1', service.repository.get(sid).state_version)
    _exit(client, sid, 'investigator-2')
    after = service.repository.get(sid)
    assert after.chase_context.status == ChaseStatus.ACTIVE
    assert after.chase_context.current_turn_actor_id == 'investigator-1'
    assert 'investigator-2' not in after.chase_context.turn_order_actor_ids
    assert len(after.chase_context.speed_check_history) == 1


@pytest.mark.parametrize('changes,error', [
    ({'operator_id': 'intruder'}, PermissionError), ({'exit_confirmed': False}, ValueError),
    ({'actor_id': 'investigator-4'}, ValueError), ({'chase_id': 'old-chase'}, ConflictError),
])
def test_invalid_exit_is_atomic(client: TestClient, changes: dict[str, object], error: type[Exception]) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    before = service.repository.get(sid)
    with pytest.raises(error):
        _exit(client, sid, 'investigator-1', **changes)
    assert service.repository.get(sid) == before


def test_duplicate_and_concurrent_exit_have_one_effect(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    before = service.repository.get(sid)
    barrier = Barrier(4)

    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            _exit(client, sid, 'investigator-2', expected_state_version=before.state_version)
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(4))).count(True) == 1
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    with pytest.raises(ConflictError):
        _exit(client, sid, 'investigator-2')
    assert service.repository.get(sid) == after


def test_web_exit_requires_confirmation_and_saved_receipt_is_read_only(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    before = service.repository.get(sid)
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert '个人退出追逐' in page
    assert service.repository.get(sid) == before
    form = {'operator_id': KEEPER_ID, 'chase_id': before.chase_context.chase_id,
            'actor_id': 'investigator-2', 'expected_state_version': before.state_version,
            'reason': 'WEB_EXIT_PRIVATE', 'exit_confirmed': 'true'}
    response = client.post(f'/app/sessions/{sid}/keeper/chase/participant-exit', data=form, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = service.repository.get(sid)
    assert client.get(response.headers['location']).status_code == 200
    assert service.repository.get(sid) == after
    page = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert '你已退出本场追逐' in page
    assert 'chase/action' not in page
    assert 'WEB_EXIT_PRIVATE' in page
    assert 'WEB_EXIT_PRIVATE' not in client.get(f'/app/sessions/{sid}/investigator/investigator-1').text


def test_domain_exit_plan_is_pure_and_legacy_save_remains_unchanged(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    state = service.repository.get(sid)
    data = state.model_dump_json()
    assert 'withdrawn_actor_ids' not in data
    request = models.KeeperChaseParticipantExitRequest(
        operator_id=KEEPER_ID, expected_state_version=state.state_version,
        chase_id=state.chase_context.chase_id, actor_id='investigator-1', reason='本人停止追逐', exit_confirmed=True,
    )
    plan = plan_chase_participant_exit(state, request)
    assert not plan.stop_chase and not plan.complete_round
    assert state.model_dump_json() == data
    assert models.SessionState.model_validate_json(data) == state


def test_pending_firearm_exchange_cannot_be_discarded_by_exit(client: TestClient) -> None:
    from coc_runner.domain.chase import ChaseFirearmMode
    from tests.test_positioned_chase_firearm_conflict import _prepare_active_chase, _declare
    sid, version = _prepare_active_chase(client)
    _declare(client, sid, version, mode=ChaseFirearmMode.STOP_AND_SHOOT)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ConflictError):
        _exit(client, sid, 'investigator-1')
    assert service.repository.get(sid) == before
    assert '确认 林舟 退出追逐' not in client.get(f'/app/sessions/{sid}/keeper').text


def test_pending_damage_must_be_settled_before_exit(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states['investigator-1'].pending_damage_context = models.PendingDamageContext(
        source_actor_id='npc.test', target_actor_id='investigator-1', target_display_name='调查员1',
        attack_mode='melee', attack_label='棍击',
    )
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_pending_chase_damage')
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match='伤害'):
        _exit(client, sid, 'investigator-2')
    assert service.repository.get(sid) == before


def test_absent_pursuer_does_not_roll_and_keeper_can_remove_wait(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid, direction='pursuit'))
    state = service.repository.get(sid)
    version = state.state_version
    state.participant_attendance['investigator-2'] = models.ParticipantAttendanceState(
        actor_id='investigator-2', status='absent', absence_reason='PRIVATE_DISCONNECT', updated_by_operator_id=KEEPER_ID,
    )
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_chase_disconnect')
    before = service.repository.get(sid)
    monkeypatch.setattr(service, '_execute_dice_check', lambda **kwargs: pytest.fail('Absent actor rolled'))
    with pytest.raises(ValueError):
        _act(client, sid, 'investigator-2')
    assert service.repository.get(sid) == before
    _exit(client, sid, 'investigator-2')
    peer_page = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert 'PRIVATE_DISCONNECT' not in peer_page


def test_incapacitated_investigator_cannot_start_chase(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states['investigator-1'].is_unconscious = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_chase_start_incapacitated')
    before = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.start_chase_context(sid, _request(client, sid, direction='pursuit'))
    assert service.repository.get(sid) == before


def test_non_current_positioned_exit_does_not_move_quarry_or_restart_turn(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _positioned(client, monkeypatch)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    _exit(client, sid, 'investigator-2')
    after = service.repository.get(sid)
    assert after.chase_context.current_turn_actor_id == 'investigator-1'
    assert after.chase_context.pursuers[0] == before.chase_context.pursuers[0]
    assert after.chase_context.quarry_movement_history == before.chase_context.quarry_movement_history
    assert after.chase_context.round_number == before.chase_context.round_number


def test_setup_exit_before_any_speed_roll_still_allows_remaining_player_to_start(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, version = _start_active_session(client)
    service = client.app.state.session_service
    _start_positioned_chase(client, sid, version, quarry_dexterity=30)
    _exit(client, sid, 'investigator-2')
    assert service.repository.get(sid).chase_context.status == ChaseStatus.SETUP
    _fixed_rolls(monkeypatch, iter([_roll(40, RollOutcome.SUCCESS)]))
    _speed_check(client, sid, 'investigator-1', service.repository.get(sid).state_version)
    after = service.repository.get(sid)
    assert after.chase_context.status == ChaseStatus.ACTIVE
    assert after.chase_context.current_turn_actor_id == 'investigator-1'
    assert after.chase_context.pursuers[1].movement_actions_remaining == 0
    models.SessionState.model_validate_json(after.model_dump_json())
