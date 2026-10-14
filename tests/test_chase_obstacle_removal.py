from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.chase import ChaseObstacleKind
from coc_runner.domain.chase_course import KeeperChaseObstacleRemovalRequest, plan_chase_obstacle_removal
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ChaseObstacleState, InvestigatorChaseActionRequest
from coc_runner.main import create_app
from tests.test_chase_investigation_actions import _prompt, _roll, _narrate
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_positioned_chase_firearm_conflict import _prepare_active_chase
from tests.test_session_import import KEEPER_ID


def _state(client: TestClient, sid: str):
    return client.app.state.session_service.repository.get(sid)


def _request(client: TestClient, sid: str, **changes: object):
    state = _state(client, sid)
    return dict(operator_id=KEEPER_ID, expected_state_version=state.state_version,
                chase_id=state.chase_context.chase_id,
                obstacle_id=state.chase_context.obstacles[0].obstacle_id,
                reason='PRIVATE_COURSE_REASON: 锁扣已经由桌面裁定打开。',
                removal_confirmed='true') | changes


def test_keeper_can_remove_shared_obstacle_without_spending_or_refunding_ap(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    before = _state(client, sid)
    response = client.post(f'/app/sessions/{sid}/keeper/chase/obstacle/remove', data=_request(client, sid), follow_redirects=False)
    assert response.status_code == 303
    after = _state(client, sid)
    assert after.chase_context.obstacles[0].removed is True
    assert len(after.chase_context.obstacles) == len(before.chase_context.obstacles)
    assert after.chase_context.pursuers == before.chase_context.pursuers
    assert after.chase_context.movement_history == before.chase_context.movement_history
    assert after.chase_context.current_turn_actor_id == before.chase_context.current_turn_actor_id
    assert after.canonical_state == before.canonical_state
    assert after.character_states == before.character_states


def test_course_ui_has_explicit_removal_and_preserves_private_reason_scope(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    keeper = client.get(f'/app/sessions/{sid}/keeper').text
    assert '场地要素处置' in keeper
    assert '确认移除场地要素' in keeper
    client.post(f'/app/sessions/{sid}/keeper/chase/obstacle/remove', data=_request(client, sid))
    for actor in ('investigator-1', 'investigator-2'):
        own = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
        assert '已移除' in own
        assert 'PRIVATE_COURSE_REASON' not in own


def _remove(client: TestClient, sid: str):
    return client.app.state.session_service.remove_keeper_chase_obstacle(
        sid, KeeperChaseObstacleRemovalRequest(**_request(client, sid)))


def _move(client: TestClient, sid: str, actor: str, *, end: bool = False):
    return client.app.state.session_service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
        actor_id=actor, expected_state_version=_state(client, sid).state_version,
        action_type='end_turn' if end else 'move', positions_to_move=0 if end else 1))


def test_all_later_pursuers_cross_removed_obstacle_without_extra_dice(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    original = _state(client, sid)
    obstacle_position = original.chase_context.obstacles[0].position
    _remove(client, sid)
    _move(client, sid, 'investigator-1')
    _move(client, sid, 'investigator-1', end=True)
    _move(client, sid, 'investigator-2')
    _move(client, sid, 'investigator-1', end=True)
    _move(client, sid, 'investigator-2')
    after = _state(client, sid)
    assert not backend.requests
    assert all(p.position >= obstacle_position for p in after.chase_context.pursuers)
    assert not after.chase_context.obstacles[0].cleared_by_actor_ids
    assert all(m.obstacle_id is None for m in after.chase_context.movement_history)


def test_removal_preserves_failed_crossing_delay_and_does_not_refund_ap(client: TestClient, monkeypatch) -> None:
    import coc_runner.application.session_service as module
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    state = _state(client, sid)
    version = state.state_version
    state.chase_context.obstacles[0].kind = ChaseObstacleKind.BARRIER
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_barrier')
    service.dice_execution_backend = RecordingDiceBackend(90)
    monkeypatch.setattr(module, 'roll_damage_expression', lambda expression: 3)
    service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
        actor_id='investigator-1', action_type='move', skill_name='跳跃', positions_to_move=1,
        expected_state_version=_state(client, sid).state_version))
    before = _state(client, sid)
    assert before.chase_context.movement_history[-1].barrier_blocked
    assert before.chase_context.pursuers[0].delayed_movement_actions > 0
    _remove(client, sid)
    after = _state(client, sid)
    assert before.chase_context.pursuers == after.chase_context.pursuers
    assert before.chase_context.movement_history == after.chase_context.movement_history


@pytest.mark.parametrize('change', [
    {'removal_confirmed': False}, {'chase_id': 'old-chase'}, {'obstacle_id': 'unknown-obstacle'},
    {'operator_id': 'investigator-1'},
])
def test_invalid_removal_does_not_mutate_state(client: TestClient, change: dict[str, object]) -> None:
    sid, _ = _prepare_active_chase(client)
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError, PermissionError)):
        client.app.state.session_service.remove_keeper_chase_obstacle(
            sid, KeeperChaseObstacleRemovalRequest(**_request(client, sid, **change)))
    assert _state(client, sid) == before


@pytest.mark.parametrize('mode', ['paused', 'setup', 'legacy', 'awaiting', 'aborted'])
def test_removal_requires_active_positioned_chase(client: TestClient, mode: str) -> None:
    sid, _ = _prepare_active_chase(client)
    current = _state(client, sid)
    before = current.model_copy(deep=True)
    if mode == 'paused':
        current.status = 'paused'
    elif mode == 'legacy':
        current.chase_context.rules_profile = 'legacy_gap'
    else:
        current.chase_context.status = 'awaiting_keeper_resolution' if mode == 'awaiting' else mode
    with pytest.raises(ConflictError):
        plan_chase_obstacle_removal(current, KeeperChaseObstacleRemovalRequest(**_request(client, sid)))
    assert _state(client, sid) == before


def test_duplicate_and_stale_removal_have_no_new_receipts(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    request = KeeperChaseObstacleRemovalRequest(**_request(client, sid))
    service = client.app.state.session_service
    service.remove_keeper_chase_obstacle(sid, request)
    after = _state(client, sid)
    for retry in (request, request.model_copy(update={'expected_state_version': after.state_version})):
        with pytest.raises(ConflictError):
            service.remove_keeper_chase_obstacle(sid, retry)
        assert _state(client, sid) == after
    receipts = [e for e in after.timeline if e.structured_payload.get('control_type') == 'chase_obstacle_removal_receipt']
    assert len(receipts) == 1
    assert receipts[0].structured_payload['before']['removed'] is False
    assert receipts[0].structured_payload['after']['removed'] is True


def test_concurrent_removal_saves_once(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    request = KeeperChaseObstacleRemovalRequest(**_request(client, sid))
    service = client.app.state.session_service
    barrier = Barrier(4)

    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.remove_keeper_chase_obstacle(sid, request)
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(4))).count(True) == 1
    assert _state(client, sid).state_version == request.expected_state_version + 1


@pytest.mark.parametrize('rolled', [False, True])
def test_unresolved_chase_task_blocks_removal_until_consequence(client: TestClient, rolled: bool) -> None:
    sid, _ = _prepare_active_chase(client)
    source, prompt = _prompt(client, sid)
    if rolled:
        client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(20)
        _roll(client, sid, source, prompt)
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        _remove(client, sid)
    assert _state(client, sid) == before
    assert '确认移除场地要素' not in client.get(f'/app/sessions/{sid}/keeper').text
    if rolled:
        _narrate(client, sid, source)
        _remove(client, sid)
        assert _state(client, sid).chase_context.obstacles[0].removed


def test_pending_firearm_exchange_blocks_removal(client: TestClient) -> None:
    from coc_runner.domain.chase import ChaseFirearmMode
    from tests.test_positioned_chase_firearm_conflict import _declare
    sid, _ = _prepare_active_chase(client)
    _declare(client, sid, _state(client, sid).state_version, mode=ChaseFirearmMode.SHOOT_WHILE_MOVING)
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        _remove(client, sid)
    assert _state(client, sid) == before


def test_restart_keeps_removal_and_old_schema_defaults_to_present(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    old = _state(client, sid).chase_context.obstacles[0].model_dump(mode='json', exclude={'removed'})
    assert ChaseObstacleState.model_validate(old).removed is False
    _remove(client, sid)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == before
        assert '已移除' in resumed.get(f'/app/sessions/{sid}/investigator/investigator-2').text


def test_removal_plan_is_pure_and_reason_is_required(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    before = _state(client, sid)
    plan = plan_chase_obstacle_removal(before, KeeperChaseObstacleRemovalRequest(**_request(client, sid)))
    assert plan.removed and not before.chase_context.obstacles[0].removed
    assert _state(client, sid) == before
    with pytest.raises(ValueError):
        KeeperChaseObstacleRemovalRequest(**_request(client, sid, reason='   '))


def test_cautious_bonus_cannot_be_bought_for_removed_hazard(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    _remove(client, sid)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    client.app.state.session_service.dice_execution_backend = backend
    with pytest.raises(ValueError):
        client.app.state.session_service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
            actor_id='investigator-1', action_type='move', positions_to_move=1, cautious_action_points=1,
            expected_state_version=before.state_version))
    assert not backend.requests and _state(client, sid) == before
