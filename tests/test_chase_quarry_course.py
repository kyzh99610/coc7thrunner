from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.chase_course import KeeperChaseObstaclePlacementRequest, KeeperChaseObstacleRemovalRequest
from coc_runner.domain.chase_quarry import KeeperQuarryChaseActionRequest, InvestigatorQuarryChaseActionRequest
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ChaseObstacleState, InvestigatorChaseActionRequest, KeeperChaseDecisionRequest,
    StartChaseRequest, InvestigatorSkillCheckRequest,
    SessionStatus,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_positioned_chase_firearm_conflict import _prepare_active_chase
from tests.test_session_import import KEEPER_ID


def _state(client: TestClient, sid: str):
    return client.app.state.session_service.repository.get(sid)


def test_target_stops_for_keeper_instead_of_automatically_crossing_future_barrier(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    state = _state(client, sid)
    version = state.state_version
    position = state.chase_context.quarry_position
    state.chase_context.obstacles.append(ChaseObstacleState(label='前方锁门', kind='barrier', position=position + 1))
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_future_course')
    for actor in ('investigator-1', 'investigator-2'):
        service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
            actor_id=actor, expected_state_version=_state(client, sid).state_version,
            action_type='end_turn', positions_to_move=0))
    after = _state(client, sid)
    assert after.chase_context.quarry_position == position
    assert after.chase_context.current_turn_actor_id == after.chase_context.quarry_id
    assert '目标遇障处理' in client.get(f'/app/sessions/{sid}/keeper').text


def test_keeper_can_place_a_new_public_course_element_ahead(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    state = _state(client, sid)
    r = client.post(f'/app/sessions/{sid}/keeper/chase/obstacle/place', data={
        'operator_id': KEEPER_ID, 'expected_state_version': state.state_version,
        'chase_id': state.chase_context.chase_id, 'label': '前方湿滑台阶',
        'position': state.chase_context.quarry_position + 1, 'kind': 'hazard',
        'difficulty': 'hard', 'placement_confirmed': 'true',
    }, follow_redirects=False)
    assert r.status_code == 303
    assert len(_state(client, sid).chase_context.obstacles) == 2
    after = _state(client, sid)
    page = client.get(r.headers['location'])
    assert '追逐场地已布置' in page.text
    assert '这条回执已不在' not in page.text
    assert _state(client, sid) == after


def _place(client: TestClient, sid: str, *, kind: str = 'barrier', position: int | None = None, **changes: object):
    current = _state(client, sid)
    request = dict(operator_id=KEEPER_ID, expected_state_version=current.state_version,
        chase_id=current.chase_context.chase_id, label='新路线 <门> & 台阶',
        position=position or current.chase_context.quarry_position + 1, kind=kind, placement_confirmed=True)
    return client.app.state.session_service.place_keeper_chase_obstacle(sid,
        KeeperChaseObstaclePlacementRequest(**(request | changes)))


def _wait_for_target(client: TestClient, sid: str) -> None:
    service = client.app.state.session_service
    for _ in range(4):
        current = _state(client, sid)
        actor = current.chase_context.current_turn_actor_id
        if actor == current.chase_context.quarry_id:
            return
        service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
            actor_id=actor, expected_state_version=current.state_version, action_type='end_turn', positions_to_move=0))
    raise AssertionError('Target turn not reached')


def _npc_request(client: TestClient, sid: str, **changes: object):
    current = _state(client, sid)
    return KeeperQuarryChaseActionRequest(**(dict(operator_id=KEEPER_ID,
        expected_state_version=current.state_version, chase_id=current.chase_context.chase_id,
        action_type='move', positions_to_move=1, check_kind='attribute', check_name='敏捷',
        verified_target_value=50, value_verified=True) | changes))


@pytest.mark.parametrize('kind,total,passes,moved', [
    ('hazard', 20, True, 1), ('hazard', 90, False, 1),
    ('barrier', 20, True, 1), ('barrier', 90, False, 0),
])
def test_npc_crossing_has_one_deterministic_roll_and_correct_barrier_or_hazard_effect(
    client: TestClient, monkeypatch, kind: str, total: int, passes: bool, moved: int,
) -> None:
    import coc_runner.application.session_service as module
    sid, _ = _prepare_active_chase(client)
    _place(client, sid, kind=kind)
    _wait_for_target(client, sid)
    before = _state(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(total)
    service.dice_execution_backend = backend
    monkeypatch.setattr(module, 'roll_damage_expression', lambda _: 3)
    request = _npc_request(client, sid)
    service.perform_quarry_chase_action(sid, request)
    after = _state(client, sid)
    record = after.chase_context.quarry_action_history[-1]
    assert record.position_after == before.chase_context.quarry_position + moved
    assert record.effective_success == passes
    assert record.barrier_blocked == (kind == 'barrier' and not passes)
    assert record.delay_actions == (0 if passes else 3)
    assert after.chase_context.quarry_delayed_movement_actions == (0 if passes else 3)
    assert after.character_states == before.character_states and after.canonical_state == before.canonical_state
    assert after.chase_context.pursuers == before.chase_context.pursuers or after.chase_context.round_number > before.chase_context.round_number
    assert len(backend.requests) == 1
    with pytest.raises(ConflictError):
        service.perform_quarry_chase_action(sid, request)
    assert len(backend.requests) == 1 and _state(client, sid) == after


@pytest.mark.parametrize('change', [
    {'value_verified': False}, {'verified_target_value': None}, {'operator_id': 'investigator-1'},
    {'positions_to_move': 2}, {'chase_id': 'old-chase'}, {'cautious_action_points': 1},
])
def test_invalid_npc_choices_are_rejected_before_rng(client: TestClient, change: dict[str, object]) -> None:
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service = client.app.state.session_service
    service.dice_execution_backend = backend
    with pytest.raises((ConflictError, ValueError, PermissionError)):
        service.perform_quarry_chase_action(sid, _npc_request(client, sid, **change))
    assert not backend.requests and _state(client, sid) == before


def test_target_can_end_turn_without_a_roll_and_keeps_the_barrier(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service = client.app.state.session_service
    service.dice_execution_backend = backend
    service.perform_quarry_chase_action(sid, _npc_request(client, sid,
        action_type='end_turn', positions_to_move=0, check_name=None, verified_target_value=None, value_verified=False))
    after = _state(client, sid)
    assert not backend.requests and after.chase_context.quarry_position == before.chase_context.quarry_position
    assert after.chase_context.round_number == before.chase_context.round_number + 1
    assert not after.chase_context.obstacles[-1].removed


def test_removing_waited_barrier_allows_plain_target_movement_without_rng(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    service = client.app.state.session_service
    before = _state(client, sid)
    service.remove_keeper_chase_obstacle(sid, KeeperChaseObstacleRemovalRequest(
        operator_id=KEEPER_ID, expected_state_version=before.state_version, chase_id=before.chase_context.chase_id,
        obstacle_id=before.chase_context.obstacles[-1].obstacle_id, reason='桌面确认门已打开', removal_confirmed=True))
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    service.perform_quarry_chase_action(sid, _npc_request(client, sid, check_name=None, verified_target_value=None))
    assert not backend.requests
    assert _state(client, sid).chase_context.quarry_position == before.chase_context.quarry_position + 1


@pytest.mark.parametrize('change', [{'placement_confirmed': False}, {'chase_id': 'old'}, {'label': '  '}])
def test_invalid_placement_is_atomic(client: TestClient, change: dict[str, object]) -> None:
    sid, _ = _prepare_active_chase(client)
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        _place(client, sid, **change)
    assert _state(client, sid) == before


def test_placement_is_forward_only_and_cannot_duplicate_existing_position(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    before = _state(client, sid)
    with pytest.raises(ValueError):
        _place(client, sid, position=before.chase_context.quarry_position)
    assert _state(client, sid) == before
    _place(client, sid)
    after = _state(client, sid)
    with pytest.raises(ValueError):
        _place(client, sid)
    assert _state(client, sid) == after


def test_concurrent_npc_execution_spends_once_and_rolls_once(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    request = _npc_request(client, sid)
    barrier = Barrier(4)

    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.perform_quarry_chase_action(sid, request)
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(4))).count(True) == 1
    assert len(backend.requests) == 1
    assert len(_state(client, sid).chase_context.quarry_action_history) == 1


def test_pending_target_turn_survives_restart_and_scoped_views_hide_keeper_truth(client: TestClient) -> None:
    from tests.test_positioned_chase_firearm_conflict import NPC_SECRET
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == before
        html = resumed.get(f'/app/sessions/{sid}/keeper').text
        assert '目标遇障处理' in html and '新路线 &lt;门&gt; &amp; 台阶' in html
        for actor in ('investigator-1', 'investigator-2'):
            own = resumed.get(f'/app/sessions/{sid}/investigator/{actor}').text
            assert NPC_SECRET not in own and '/keeper/chase/quarry/action' not in own


def _human_target(client: TestClient, before_start: Callable[[str], None] | None = None) -> str:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    service.decide_chase_outcome(sid, KeeperChaseDecisionRequest(operator_id=KEEPER_ID, decision='abort',
        expected_state_version=_state(client, sid).state_version))
    if before_start is not None:
        before_start(sid)
    service.start_chase_context(sid, StartChaseRequest(operator_id=KEEPER_ID,
        expected_state_version=_state(client, sid).state_version, rules_profile='positioned_coc7',
        quarry_id='investigator-2', quarry_movement_rate=8, quarry_dexterity=50,
        pursuer_actor_ids=['investigator-1'], starting_lead=3, escape_threshold=10))
    service.dice_execution_backend = RecordingDiceBackend(30)
    service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(actor_id='investigator-1',
        action_type='speed_check', expected_state_version=_state(client, sid).state_version))
    _wait_for_target(client, sid)
    return sid


def test_human_quarry_is_not_moved_automatically_and_keeper_cannot_act_for_them(client: TestClient) -> None:
    sid = _human_target(client)
    before = _state(client, sid)
    assert before.chase_context.current_turn_actor_id == 'investigator-2'
    with pytest.raises(PermissionError):
        client.app.state.session_service.perform_quarry_chase_action(sid, _npc_request(client, sid))
    assert _state(client, sid) == before
    html = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert '你的脱身行动' in html and '/investigator/investigator-2/chase/quarry-action' in html
    join = f'/app/sessions/{sid}/join'
    assert client.get(join).status_code == 200
    code = client.app.state.session_role_access.code_for(sid, 'investigator-2')
    assert client.post(join, data={'code': code}, follow_redirects=False).status_code == 303
    response = client.post(f'/app/sessions/{sid}/investigator/investigator-2/chase/quarry-action', data={
        'expected_state_version': before.state_version, 'chase_id': before.chase_context.chase_id,
        'action_type': 'move', 'positions_to_move': 1}, follow_redirects=False)
    assert response.status_code == 303
    assert _state(client, sid).chase_context.quarry_position == before.chase_context.quarry_position + 1
    after = _state(client, sid)
    page = client.get(response.headers['location'])
    assert '目标追逐行动已保存' in page.text
    assert '这条回执已不在' not in page.text
    assert _state(client, sid) == after


def test_npc_movement_receipt_is_visible_and_refresh_never_rolls_again(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    request = _npc_request(client, sid)
    response = client.post(f'/app/sessions/{sid}/keeper/chase/quarry/action', data={
        **request.model_dump(exclude={'language_preference'}), 'use_obstacle_check': 'true', 'value_verified': 'true',
    }, follow_redirects=False)
    assert response.status_code == 303
    after = _state(client, sid)
    for _ in range(2):
        page = client.get(response.headers['location'])
        assert '目标追逐行动已保存' in page.text and '20/50' in page.text
        assert '这条回执已不在' not in page.text
        assert len(backend.requests) == 1 and _state(client, sid) == after


def test_npc_check_values_are_keeper_only_but_crossing_position_is_public(client: TestClient) -> None:
    from coc_runner.domain.models import ViewerRole
    from coc_runner.domain.secrets import filter_session_for_viewer
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(20)
    service.perform_quarry_chase_action(sid, _npc_request(client, sid))
    saved = _state(client, sid)
    for actor in ('investigator-1', 'investigator-2'):
        view = filter_session_for_viewer(saved, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        type(view).model_validate(view.model_dump(mode='json'))
        record = view.chase_context.quarry_action_history[-1]
        assert record.position_after == saved.chase_context.quarry_position
        assert record.skill_value is None and record.roll is None
        assert not any(a.structured_action.get('type') == 'deterministic_quarry_chase_movement_receipt'
                       for a in view.visible_authoritative_actions)
        assert not any(e.structured_payload.get('type') == 'deterministic_quarry_chase_movement_receipt'
                       for e in view.visible_events)
    assert saved.chase_context.quarry_action_history[-1].skill_value == 50
    assert saved.chase_context.quarry_action_history[-1].roll.total == 20


def test_human_quarry_cannot_use_free_ordinary_rolls_outside_its_ap_flow(client: TestClient) -> None:
    sid = _human_target(client)
    before = _state(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    with pytest.raises((ValueError, ConflictError)):
        service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id='investigator-2', skill_name='侦查', expected_state_version=before.state_version))
    assert not backend.requests and _state(client, sid) == before


@pytest.mark.parametrize('kind,name', [('skill', '跳跃'), ('attribute', 'dexterity')])
def test_human_target_uses_own_character_values_for_obstacle_check(client: TestClient, kind: str, name: str) -> None:
    sid = _human_target(client)
    _place(client, sid)
    service = client.app.state.session_service
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    request = InvestigatorQuarryChaseActionRequest(actor_id='investigator-2', chase_id=before.chase_context.chase_id,
        expected_state_version=before.state_version, check_kind=kind, check_name=name)
    service.perform_quarry_chase_action(sid, request)
    after = _state(client, sid)
    record = after.chase_context.quarry_action_history[-1]
    participant = next(p for p in before.participants if p.actor_id == 'investigator-2')
    assert record.skill_value == (participant.character.skills[name] if kind == 'skill'
                                 else participant.character.attributes.dexterity)
    assert len(backend.requests) == 1 and record.roll.target == record.skill_value
    assert record.effective_success
    with pytest.raises(ValueError):
        InvestigatorQuarryChaseActionRequest(**request.model_dump(), verified_target_value=99)


def test_peer_cannot_execute_human_target_action(client: TestClient) -> None:
    sid = _human_target(client)
    before = _state(client, sid)
    with pytest.raises(PermissionError):
        client.app.state.session_service.perform_quarry_chase_action(sid, InvestigatorQuarryChaseActionRequest(
            actor_id='investigator-1', chase_id=before.chase_context.chase_id, expected_state_version=before.state_version))
    assert _state(client, sid) == before


def test_protected_human_target_route_requires_the_players_own_role(client: TestClient) -> None:
    sid = _human_target(client)
    before = _state(client, sid)
    access = client.app.state.session_role_access
    access.reserve(sid)
    origin = 'http://127.0.0.1:8765'
    path = f'/app/sessions/{sid}/investigator/investigator-2/chase/quarry-action'
    payload = dict(expected_state_version=before.state_version,
                   chase_id=before.chase_context.chase_id, action_type='move', positions_to_move=1)
    for role in ('keeper', 'investigator-1', 'investigator-2'):
        with TestClient(client.app, base_url=origin, client=('127.0.0.1', 42000)) as actor:
            join = f'/app/sessions/{sid}/join'
            assert actor.get(join).status_code == 200
            assert actor.post(join, data={'code': access.code_for(sid, role)},
                headers={'origin': origin}, follow_redirects=False).status_code == 303
            response = actor.post(path, data=payload, headers={'origin': origin}, follow_redirects=False)
            if role != 'investigator-2':
                assert response.status_code == 403
                assert _state(client, sid) == before
            else:
                assert response.status_code == 303
                assert _state(client, sid).chase_context.quarry_position == before.chase_context.quarry_position + 1


def test_failed_target_delay_is_paid_before_ap_becomes_available_in_later_rounds(client: TestClient, monkeypatch) -> None:
    import coc_runner.application.session_service as module
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    current = _state(client, sid)
    version = current.state_version
    current.chase_context.max_rounds = 8
    current.state_version += 1
    service.repository.save(current, expected_version=version, reason='synthetic_delay_window')
    _place(client, sid)
    _wait_for_target(client, sid)
    position = _state(client, sid).chase_context.quarry_position
    service.dice_execution_backend = RecordingDiceBackend(90)
    monkeypatch.setattr(module, 'roll_damage_expression', lambda _: 3)
    service.perform_quarry_chase_action(sid, _npc_request(client, sid))
    for expected_debt in (2, 1, 0):
        before_round = _state(client, sid).chase_context.round_number
        for _ in range(4):
            current = _state(client, sid)
            if current.chase_context.round_number > before_round:
                break
            actor = current.chase_context.current_turn_actor_id
            assert actor != current.chase_context.quarry_id
            service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
                actor_id=actor, expected_state_version=current.state_version, action_type='end_turn', positions_to_move=0))
        after = _state(client, sid)
        assert after.chase_context.quarry_position == position
        assert after.chase_context.quarry_delayed_movement_actions == expected_debt
    _wait_for_target(client, sid)
    assert _state(client, sid).chase_context.quarry_turn.movement_actions_remaining == 1


def test_placement_is_blocked_by_unresolved_investigation_task(client: TestClient) -> None:
    from tests.test_chase_investigation_actions import _prompt
    sid, _ = _prepare_active_chase(client)
    _prompt(client, sid)
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        _place(client, sid)
    assert _state(client, sid) == before


def test_placement_preserves_history_and_enforces_course_capacity(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    service = client.app.state.session_service
    original = _state(client, sid)
    for offset in range(1, 20):
        _place(client, sid, position=original.chase_context.quarry_position + offset)
    before = _state(client, sid)
    with pytest.raises(ValueError):
        _place(client, sid, position=original.chase_context.quarry_position + 20)
    assert _state(client, sid) == before
    assert before.chase_context.pursuers == original.chase_context.pursuers
    assert before.chase_context.speed_check_history == original.chase_context.speed_check_history


def test_inactive_session_cannot_execute_waiting_target_turn(client: TestClient) -> None:
    sid, _ = _prepare_active_chase(client)
    _place(client, sid)
    _wait_for_target(client, sid)
    service = client.app.state.session_service
    current = _state(client, sid)
    version = current.state_version
    current.status = SessionStatus.PAUSED
    current.state_version += 1
    service.repository.save(current, expected_version=version, reason='synthetic_pause')
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    with pytest.raises(ConflictError):
        service.perform_quarry_chase_action(sid, _npc_request(client, sid))
    assert not backend.requests and _state(client, sid) == before


def test_pre_chase_check_prompt_cannot_bypass_human_quarry_action_cost(client: TestClient) -> None:
    from coc_runner.domain.models import KeeperCheckPromptRequest
    from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action
    service = client.app.state.session_service
    saved = {}

    def prepare(sid: str) -> None:
        saved['source'] = _declare_action(client, sid, actor_id='investigator-2')
        saved['prompt'] = service.request_investigator_check(sid, KeeperCheckPromptRequest(
            operator_id=KEEPER_ID, target_actor_id='investigator-2', source_player_action_id=saved['source'],
            check_kind='skill', check_name='侦查', expected_state_version=_state(client, sid).state_version))

    sid = _human_target(client, before_start=prepare)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    with pytest.raises(ConflictError):
        service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(actor_id='investigator-2',
            skill_name='侦查', source_player_action_id=saved['source'], check_prompt_action_id=saved['prompt'].action_id,
            expected_state_version=before.state_version))
    assert not backend.requests and _state(client, sid) == before
