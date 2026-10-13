from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import KeeperMagicPointRecoveryRequest, KeeperWoundRecoveryRequest
from coc_runner.domain.models import KeeperScenarioClockStartRequest
from coc_runner.domain.scenario_pressure import scenario_pressure
from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.world_time import continue_confirmed_campaign_time
from coc_runner.domain.wound_treatment import WoundTreatmentState
from tests.helpers import make_participant
from tests.test_keeper_supervised_campaign_world_memory import KEEPER_ID, _follow_up, _resolve, _start_source
from tests.test_keeper_supervised_campaign_world_time import _activate, _advance_clock, _initialize_clock, _snapshot


def _clocked_source(client: TestClient, count: int = 2, *, mp_cursor: int = 1440) -> dict[str, Any]:
    sid = _start_source(client, participant_count=count)
    _initialize_clock(client, sid, game_day=3, hour=0, minute=0)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    version = session.state_version
    for participant in session.participants:
        state = session.character_states[participant.actor_id]
        state.current_hit_points = participant.character.max_hit_points - 4
        state.current_magic_points = 2
        state.wound_treatment = WoundTreatmentState(injured_game_minute=2880)
        state.wound_recovery_accounted_through_elapsed_minutes = 60
        state.magic_point_recovery_accounted_through_elapsed_minutes = mp_cursor
        state.skill_baseline['医学'] = 60
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason='synthetic_clocked_injury_fixture')
    _advance_clock(client, sid, expected_state_version=session.state_version, elapsed_minutes=1500,
                   reason='已明确经过的跨日休养')
    return _resolve(client, sid)


@pytest.mark.parametrize('count', [1, 2, 3, 4])
def test_follow_up_preserves_confirmed_time_and_unclaimed_recovery_without_automatic_healing(
    client: TestClient, count: int,
) -> None:
    source = _clocked_source(client, count)
    before = deepcopy(source)
    for path in ('keeper', 'keeper/follow-up/scenario'):
        page = client.get(f"/app/sessions/{source['session_id']}/{path}")
        assert page.status_code == 200
        assert '接续时刻：第 4 日 01:00' in page.text
        assert '未结算的恢复进度' in page.text
    child = _follow_up(client, source)
    clock = child['canonical_state']['world_time_state']
    assert clock['clock_configured'] is True
    assert (clock['game_day'], clock['minute_of_day'], clock['elapsed_minutes_total']) == (4, 60, 1500)
    assert clock['last_advance_minutes'] == 0 and clock['scene_transition_count'] == 0
    assert clock['last_advance_reason'] != '已明确经过的跨日休养'
    for actor, original in source['character_states'].items():
        state = child['character_states'][actor]
        for key in ('current_hit_points', 'current_magic_points', 'wound_treatment',
                    'wound_recovery_accounted_through_elapsed_minutes',
                    'magic_point_recovery_accounted_through_elapsed_minutes'):
            assert state[key] == original[key]
        assert len(state['wound_recovery_history']) == len(original['wound_recovery_history'])
        page = client.get(f"/app/sessions/{child['session_id']}/investigator/{actor}")
        assert page.status_code == 200 and '第 4 日 01:00' in page.text
    assert _snapshot(client, source['session_id']) == before
    assert _follow_up(client, source) == child
    assert 'session.confirmed_campaign_clock_and_recovery_cursors' in child['continuity']['carried_fields']
    assert 'world_time_recovery_cursor' not in child['continuity']['reset_fields']


def test_partial_recovery_time_carries_and_already_accounted_time_cannot_be_used_again(client: TestClient) -> None:
    source = _clocked_source(client, mp_cursor=1470)
    child = _follow_up(client, source)
    sid = child['session_id']
    _activate(client, sid)
    service = client.app.state.session_service

    def mp() -> Any:
        return service.record_keeper_magic_point_recovery(sid, 'investigator-1', KeeperMagicPointRecoveryRequest(
            operator_id=KEEPER_ID, expected_state_version=_snapshot(client, sid)['state_version'],
            elapsed_hours=1, elapsed_interval_confirmed=True, use_world_clock=True,
        ))

    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        mp()  # Only half an hour was still unclaimed at the end of the source case.
    assert _snapshot(client, sid) == before
    _advance_clock(client, sid, expected_state_version=before['state_version'], elapsed_minutes=30,
                   reason='接续前案尚未结算的半小时休息')
    mp()
    saved = _snapshot(client, sid)
    assert saved['character_states']['investigator-1']['current_magic_points'] == 3
    assert saved['character_states']['investigator-1']['magic_point_recovery_accounted_through_elapsed_minutes'] == 1530
    with pytest.raises(ValueError):
        mp()
    assert _snapshot(client, sid) == saved

    service.record_keeper_wound_recovery(sid, 'investigator-1', KeeperWoundRecoveryRequest(
        operator_id=KEEPER_ID, expected_state_version=saved['state_version'],
        elapsed_days=1, elapsed_interval_confirmed=True, use_world_clock=True,
    ))
    saved = _snapshot(client, sid)
    assert saved['character_states']['investigator-1']['current_hit_points'] == source['character_states']['investigator-1']['current_hit_points'] + 1
    with pytest.raises(ValueError):
        service.record_keeper_wound_recovery(sid, 'investigator-1', KeeperWoundRecoveryRequest(
            operator_id=KEEPER_ID, expected_state_version=saved['state_version'],
            elapsed_days=1, elapsed_interval_confirmed=True, use_world_clock=True,
        ))
    assert _snapshot(client, sid) == saved
    assert _snapshot(client, source['session_id']) == source


def test_old_injury_stays_old_for_first_aid_and_medicine_after_follow_up(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _clocked_source(client)
    child = _follow_up(client, source)
    sid = child['session_id']
    _activate(client, sid)
    service = client.app.state.session_service

    def no_rng(**kwargs: Any) -> Any:
        raise AssertionError('Invalid treatment must not roll')

    monkeypatch.setattr(service, '_execute_dice_check', no_rng)
    endpoint = f'/app/sessions/{sid}/keeper/wounds/investigator-1/treat'
    form = {'operator_id': KEEPER_ID, 'expected_state_version': _snapshot(client, sid)['state_version'],
            'caregiver_actor_id': 'investigator-2', 'method': 'first_aid', 'dice_source': 'server',
            'treatment_minutes': 0, 'reason': '跨场次后核对同一处旧伤',
            'timing_confirmed': 'true', 'treatment_confirmed': 'true'}
    before = _snapshot(client, sid)
    assert client.post(endpoint, data=form, follow_redirects=False).status_code == 400
    assert _snapshot(client, sid) == before
    form.update(method='medicine', dice_source='table', roll_total=50, treatment_minutes=60, same_day='true')
    response = client.post(endpoint, data=form, follow_redirects=False)
    assert response.status_code == 303, response.text
    saved = _snapshot(client, sid)
    record = saved['character_states']['investigator-1']['wound_treatment']['history'][-1]
    assert record['difficulty'] == 'hard' and record['success'] is False
    assert record['injury_age_minutes'] == 1500 and record['game_minute'] == 4380
    assert saved['character_states']['investigator-1']['current_hit_points'] == before['character_states']['investigator-1']['current_hit_points']
    receipt = response.headers['location']
    assert '已保存的伤势治疗回执' in client.get(receipt).text
    assert _snapshot(client, sid) == saved

    closed = client.post(f'/sessions/{sid}/keeper/scenario-resolution', json={
        'operator_id': KEEPER_ID, 'expected_state_version': saved['state_version'],
        'conclusion_id': saved['scenario']['conclusions'][0]['conclusion_id'],
        'public_epilogue': '合成用例明确收束本场，继续核对同一处伤势的跨场治疗。',
        'resolution_confirmed': True, 'override_confirmed': True,
        'override_reason': '本用例仅验证三场之间的治疗时间，不声称完成了该模组调查。',
    })
    assert closed.status_code == 201
    second = _snapshot(client, sid)
    third = _follow_up(client, second)
    third_id = third['session_id']
    _activate(client, third_id)
    current = _snapshot(client, third_id)
    assert current['canonical_state']['world_time_state']['elapsed_minutes_total'] == 1500
    assert current['character_states']['investigator-1']['wound_treatment'] == saved['character_states']['investigator-1']['wound_treatment']
    _advance_clock(client, third_id, expected_state_version=current['state_version'], elapsed_minutes=60,
                   reason='在新场完成新的完整医学疗程')
    form.update(expected_state_version=_snapshot(client, third_id)['state_version'], pushed='true', roll_total=20, healing_roll=2)
    response = client.post(f'/app/sessions/{third_id}/keeper/wounds/investigator-1/treat', data=form, follow_redirects=False)
    assert response.status_code == 303
    current = _snapshot(client, third_id)
    treatment = current['character_states']['investigator-1']['wound_treatment']
    assert len(treatment['history']) == 2
    assert treatment['history'][-1]['difficulty'] == 'hard' and treatment['history'][-1]['success']
    assert treatment['history'][-1]['injury_age_minutes'] == 1560
    assert _snapshot(client, sid) == second


def test_new_investigators_do_not_inherit_rest_from_before_joining(client: TestClient) -> None:
    source = _clocked_source(client, 1)
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json={
        'operator_id': KEEPER_ID, 'expected_state_version': source['state_version'],
        'scenario': source['scenario'], 'carryover_confirmed': True,
        'new_participants': [make_participant('investigator-new', '新加入角色')], 'roster_change_confirmed': True,
    })
    assert response.status_code == 201, response.text
    child = _snapshot(client, response.json()['session_id'])
    fresh = child['character_states']['investigator-new']
    assert fresh['wound_recovery_accounted_through_elapsed_minutes'] == 1500
    assert fresh['magic_point_recovery_accounted_through_elapsed_minutes'] == 1500
    assert child['character_states']['investigator-1']['magic_point_recovery_accounted_through_elapsed_minutes'] == 1440


def test_no_clock_in_source_means_no_invented_clock_in_child(client: TestClient) -> None:
    sid = _start_source(client)
    source = _resolve(client, sid)
    child = _follow_up(client, source)
    assert child['canonical_state']['world_time_state']['clock_configured'] is False
    assert _snapshot(client, sid) == source


def test_new_case_crisis_clock_is_not_started_or_expired_by_old_campaign_time(client: TestClient) -> None:
    source = _clocked_source(client)
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json={
        'operator_id': KEEPER_ID, 'expected_state_version': source['state_version'],
        'scenario': source['scenario'], 'carryover_confirmed': True,
    })
    assert response.status_code == 201
    sid = response.json()['session_id']
    active = _activate(client, sid)
    service = client.app.state.session_service
    assert active.get('scenario_pressure_clock') is None
    service.start_keeper_scenario_clock(sid, KeeperScenarioClockStartRequest(
        operator_id=KEEPER_ID, expected_state_version=active['state_version'],
        deadline_minutes=180, reason='Keeper 在新案明确启用三小时救援窗口', clock_start_confirmed=True,
    ))
    before = service.repository.get(sid)
    assert before.scenario_pressure_clock.started_at_elapsed_minutes == 1500
    assert scenario_pressure(before).elapsed_minutes == 0 and not scenario_pressure(before).expired
    _advance_clock(client, sid, expected_state_version=before.state_version, elapsed_minutes=30,
                   reason='只推进新案实际经过的三十分钟')
    result = scenario_pressure(service.repository.get(sid))
    assert result.elapsed_minutes == 30 and result.remaining_minutes == 150 and not result.expired


@pytest.mark.parametrize('configured', [False, True])
def test_clock_copy_is_pure_and_does_not_copy_case_phase_or_previous_reason(configured: bool) -> None:
    previous = WorldTimeState(clock_configured=configured, game_day=8, minute_of_day=300,
                             elapsed_minutes_total=1000, scene_transition_count=9,
                             current_phase='old-case-only-phase', last_advance_reason='old-case-only-reason')
    initial = WorldTimeState(current_phase='new-case-phase')
    before, initial_before = previous.model_dump(), initial.model_dump()
    result = continue_confirmed_campaign_time(previous=previous, initial=initial,
        recorded_at=datetime.now(timezone.utc), reason='Keeper confirmed continuation')
    assert previous.model_dump() == before and initial.model_dump() == initial_before
    assert result is not previous and result is not initial
    assert result.current_phase == 'new-case-phase' and result.scene_transition_count == 0
    assert 'old-case-only' not in result.model_dump_json()
    assert result.clock_configured is configured
    if configured:
        assert (result.game_day, result.minute_of_day, result.elapsed_minutes_total) == (8, 300, 1000)
    else:
        assert result == initial
