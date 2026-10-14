from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.combat_time_action import KeeperCombatNoRollActionRequest, plan_no_roll_combat_action
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, KeeperNarrationRequest, EndCombatContextRequest,
    KeeperCheckPromptCancelRequest, KPDraftRequest, ManualActionRequest,
    PlayerActionRequest, ParticipantAttendanceState, SessionStatus, VisibilityScope,
    InvestigatorNpcMeleeAttackRequest,
)
from coc_runner.main import create_app
from tests.test_combat_individual_withdrawal import _start
from tests.test_combat_investigation_actions import _prompt, _roll, _state
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_npc_combat import NPC_SECRET, NPC_ID
from tests.test_session_import import KEEPER_ID
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action


def _setup(client: TestClient) -> tuple[str, str]:
    sid = _start(client)
    return sid, _declare_action(client, sid, actor_id='investigator-1', text='我把外套下摆扎进腰带，避免继续绊住自己。')


def _request(client: TestClient, sid: str, source: str, **changes: object) -> KeeperCombatNoRollActionRequest:
    state = _state(client, sid)
    data = dict(operator_id=KEEPER_ID, expected_state_version=state.state_version,
        combat_started_at=state.combat_context.started_at, combat_round_number=state.combat_context.round_number,
        source_player_action_ids=[source], narration_confirmed=True,
        narration_text='你在原地整理好了外套；这一行动位没有攻击、移动或获得新线索。')
    return KeeperCombatNoRollActionRequest(**(data | changes))


def test_no_roll_task_closes_one_source_and_spends_current_action_atomically(client: TestClient) -> None:
    sid, source = _setup(client)
    before = _state(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(90)
    service.dice_execution_backend = backend
    result = service.record_combat_no_roll_action(sid, _request(client, sid, source))
    after = _state(client, sid)
    expected_combat = before.combat_context.model_copy(deep=True)
    expected_combat.current_turn_action_recorded = True
    assert after.combat_context == expected_combat
    assert after.combat_context.current_actor_id == 'investigator-1'
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert result.authoritative_action.structured_action['no_roll_combat_task'] is True
    assert result.authoritative_action.structured_action['combat_action_consumed'] is True
    assert result.authoritative_action.structured_action['combat_action_context'] == {
        'started_at': before.combat_context.started_at.isoformat(), 'round_number': 1, 'actor_id': 'investigator-1'}
    assert source not in inspect_player_turn(after).source_action_ids
    assert not backend.requests and not any(result.authoritative_action.effects.model_dump().values())
    assert after.character_states == before.character_states
    assert after.canonical_state == before.canonical_state and after.current_scene == before.current_scene
    with pytest.raises((ValueError, ConflictError)):
        service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == after and not backend.requests
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(operator_id=KEEPER_ID, expected_state_version=after.state_version))
    assert _state(client, sid).combat_context.current_actor_id == 'investigator-2'
    assert not _state(client, sid).combat_context.current_turn_action_recorded


@pytest.mark.parametrize('changes', [
    {'narration_confirmed': False}, {'operator_id': 'investigator-1'},
    {'source_player_action_ids': ['missing']}, {'expected_state_version': 1},
    {'combat_round_number': 2},
])
def test_wrong_confirmation_role_source_version_or_round_leaves_state_unchanged(client: TestClient, changes: dict) -> None:
    sid, source = _setup(client)
    before = _state(client, sid)
    with pytest.raises((PermissionError, ValueError, ConflictError)):
        client.app.state.session_service.record_combat_no_roll_action(sid, _request(client, sid, source, **changes))
    assert _state(client, sid) == before


@pytest.mark.parametrize('changes', [
    {'source_player_action_ids': []}, {'source_player_action_ids': ['one', 'two']},
    {'combat_round_number': True}, {'combat_round_number': '1'}, {'combat_round_number': 0},
    {'combat_started_at': '2026-10-14T08:00:00'}, {'combat_started_at': 'not-a-date'},
    {'effects': {'character_stat_effects': []}}, {'chase_action_point_cost': 1},
    {'confirmed_beat_id': 'beat', 'beat_outcome_confirmed': True},
])
def test_schema_rejects_missing_binding_coercion_or_additional_state_effects(client: TestClient, changes: dict) -> None:
    sid, source = _setup(client)
    before = _state(client, sid)
    with pytest.raises(ValidationError):
        _request(client, sid, source, **changes)
    assert _state(client, sid) == before


def test_old_battle_form_with_fresh_version_cannot_spend_another_battle(client: TestClient) -> None:
    sid, source = _setup(client)
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        client.app.state.session_service.record_combat_no_roll_action(sid, _request(client, sid, source,
            combat_started_at=before.combat_context.started_at - timedelta(hours=1)))
    assert _state(client, sid) == before


@pytest.mark.parametrize('blocker', ['spent', 'unconscious', 'absent', 'paused', 'action_debt', 'later_round'])
def test_unavailable_combat_slot_cannot_be_used_for_a_no_roll_task(client: TestClient, blocker: str) -> None:
    sid, source = _setup(client)
    service = client.app.state.session_service
    current = _state(client, sid)
    version = current.state_version
    if blocker == 'spent':
        current.combat_context.current_turn_action_recorded = True
    elif blocker == 'unconscious':
        current.character_states['investigator-1'].is_unconscious = True
    elif blocker == 'absent':
        current.participant_attendance['investigator-1'] = ParticipantAttendanceState(
            actor_id='investigator-1', status='absent', updated_by_operator_id=KEEPER_ID, absence_reason='合成用例临时离席')
    elif blocker == 'paused':
        current.status = SessionStatus.PAUSED
    elif blocker == 'action_debt':
        current.combat_context.forfeited_action_counts['investigator-1'] = 1
    else:
        current.combat_context.action_available_from_round['investigator-1'] = 2
        with pytest.raises((ValueError, ConflictError)):
            plan_no_roll_combat_action(current, actor_id='investigator-1', request=_request(client, sid, source))
        assert _state(client, sid).state_version == version
        return
    current.state_version += 1
    service.repository.save(current, expected_version=version, reason='synthetic_blocked_no_roll_task')
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_other_players_declaration_does_not_spend_the_current_actors_turn(client: TestClient) -> None:
    sid = _start(client)
    source = _declare_action(client, sid, actor_id='investigator-2')
    before = _state(client, sid)
    with pytest.raises(ValueError):
        client.app.state.session_service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


@pytest.mark.parametrize('rolled', [False, True])
def test_pending_or_executed_check_cannot_be_replaced_by_no_roll_ruling(client: TestClient, rolled: bool) -> None:
    sid = _start(client)
    source, prompt = _prompt(client, sid)
    service = client.app.state.session_service
    if rolled:
        service.dice_execution_backend = RecordingDiceBackend(90)
        _roll(client, sid, source, prompt)
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_cancel_unrolled_check_then_explicitly_choose_no_roll_outcome(client: TestClient) -> None:
    sid = _start(client)
    source, prompt = _prompt(client, sid)
    service = client.app.state.session_service
    service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version))
    backend = RecordingDiceBackend(50)
    service.dice_execution_backend = backend
    service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid).combat_context.current_turn_action_recorded and not backend.requests


def test_pending_draft_cannot_be_bypassed_by_no_roll_task(client: TestClient) -> None:
    sid, source = _setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(draft_text='待审叙事。', expected_state_version=_state(client, sid).state_version,
        structured_action={'type': 'generic_supervised_outcome', 'source_player_action_ids': [source]}))
    before = _state(client, sid)
    with pytest.raises(ConflictError):
        service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_spent_no_roll_action_cannot_attack_spend_again_or_be_refunded_as_a_check(client: TestClient) -> None:
    sid = _start(client, npc=True)
    source = _declare_action(client, sid, actor_id='investigator-1')
    service = client.app.state.session_service
    result = service.record_combat_no_roll_action(sid, _request(client, sid, source))
    before = _state(client, sid)
    backend = RecordingDiceBackend(50)
    service.dice_execution_backend = backend
    with pytest.raises(ConflictError):
        service.declare_investigator_npc_melee_attack(sid, InvestigatorNpcMeleeAttackRequest(
            actor_id='investigator-1', target_npc_id=NPC_ID, expected_state_version=before.state_version))
    with pytest.raises(ConflictError):
        service.cancel_investigator_check(sid, result.authoritative_action.action_id,
            KeeperCheckPromptCancelRequest(operator_id=KEEPER_ID, expected_state_version=before.state_version))
    assert _state(client, sid) == before and not backend.requests
    second = _declare_action(client, sid, actor_id='investigator-1', text='我还想整理一次外套。')
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.record_combat_no_roll_action(sid, _request(client, sid, second))
    assert _state(client, sid) == before and not backend.requests


def test_ended_battle_cannot_spend_action_using_old_battle_binding(client: TestClient) -> None:
    sid, source = _setup(client)
    service = client.app.state.session_service
    service.end_combat_context(sid, EndCombatContextRequest(operator_id=KEEPER_ID,
        expected_state_version=_state(client, sid).state_version, end_reason='deescalated'))
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_failed_save_does_not_partially_spend_action_or_resolve_source(client: TestClient, monkeypatch) -> None:
    sid, source = _setup(client)
    service = client.app.state.session_service
    before = _state(client, sid)
    def reject_save(*args, **kwargs) -> None:
        raise ConflictError('synthetic_save_failure')
    monkeypatch.setattr(service.repository, 'save', reject_save)
    with pytest.raises(ConflictError):
        service.record_combat_no_roll_action(sid, _request(client, sid, source))
    assert _state(client, sid) == before


def test_concurrent_confirmation_spends_one_action_and_appends_one_outcome(client: TestClient) -> None:
    sid, source = _setup(client)
    service = client.app.state.session_service
    before = _state(client, sid)
    request = _request(client, sid, source)
    barrier = Barrier(4)
    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.record_combat_no_roll_action(sid, request)
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(4))).count(True) == 1
    assert _state(client, sid).state_version == before.state_version + 1
    assert len(_state(client, sid).authoritative_actions) == len(before.authoritative_actions) + 1


def test_generic_narration_and_manual_receipts_cannot_accidentally_change_action_budget(client: TestClient) -> None:
    sid, source = _setup(client)
    service = client.app.state.session_service
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.submit_manual_action(sid, ManualActionRequest(operator_id=KEEPER_ID,
            expected_state_version=before.state_version, action_text='伪造占用',
            structured_action={'type': 'keeper_narration', 'no_roll_combat_task': True}))
    assert _state(client, sid) == before
    service.record_keeper_narration(sid, KeeperNarrationRequest.model_validate(
        _request(client, sid, source).model_dump(exclude={'combat_started_at', 'combat_round_number'})))
    assert _state(client, sid).combat_context == before.combat_context


def test_web_form_and_historical_receipt_survive_restart_without_auto_advance(client: TestClient) -> None:
    sid, source = _setup(client)
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert '无骰战斗操作' in page and '确认无骰操作并占用完整行动' in page
    request = _request(client, sid, source)
    data = request.model_dump(mode='json')
    data['source_player_action_id'] = data.pop('source_player_action_ids')[0]
    data['narration_confirmed'] = 'true'
    data = {key: value for key, value in data.items() if value is not None and not isinstance(value, list)}
    response = client.post(f'/app/sessions/{sid}/keeper/combat/no-roll-action', data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = _state(client, sid)
    assert after.combat_context.current_actor_id == 'investigator-1' and after.combat_context.current_turn_action_recorded
    assert '本次完整战斗行动已使用' in client.get(response.headers['location']).text
    assert '本次完整战斗行动已使用' in client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == after
        assert '本次完整战斗行动已使用' in resumed.get(response.headers['location']).text
        assert '确认无骰操作并占用完整行动' not in resumed.get(f'/app/sessions/{sid}/keeper').text
        resumed.app.state.session_service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID, expected_state_version=after.state_version))
        assert _state(resumed, sid).combat_context.current_actor_id == 'investigator-2'


def test_private_no_roll_outcome_and_binding_are_not_relayed_to_other_investigators(client: TestClient) -> None:
    sid = _start(client, npc=True)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(actor_id='investigator-1',
        action_text='PRIVATE_COMBAT_TIMED_INTENT: 我整理自己的私人资料。', visibility_scope='investigator_private',
        visible_to=['investigator-1'], expected_state_version=_state(client, sid).state_version)).authoritative_action
    request = _request(client, sid, source.action_id, narration_text='PRIVATE_COMBAT_TIMED_RESULT: 资料已经放好，不向同伴公开。')
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.record_combat_no_roll_action(sid, request)
    assert _state(client, sid) == before
    result = service.record_combat_no_roll_action(sid, request.model_copy(update={
        'visibility_scope': VisibilityScope.INVESTIGATOR_PRIVATE, 'recipient_actor_id': 'investigator-1'}))
    for actor in ('investigator-2', 'investigator-3', 'investigator-4'):
        page = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
        assert 'PRIVATE_COMBAT_TIMED' not in page and result.authoritative_action.action_id not in page and NPC_SECRET not in page
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert 'PRIVATE_COMBAT_TIMED_RESULT' in own and '本次完整战斗行动已使用' in own and NPC_SECRET not in own


def test_protected_endpoint_requires_actual_keeper_role_not_forged_operator_id(client: TestClient) -> None:
    sid, source = _setup(client)
    before = _state(client, sid)
    request = _request(client, sid, source)
    access = client.app.state.session_role_access
    access.reserve(sid)
    origin = 'http://127.0.0.1:8765'
    for role in ('investigator-1', 'investigator-2', 'keeper'):
        with TestClient(client.app, base_url=origin, client=('127.0.0.1', 42000)) as actor:
            join = f'/app/sessions/{sid}/join'
            assert actor.get(join).status_code == 200
            assert actor.post(join, data={'code': access.code_for(sid, role)}, headers={'origin': origin}, follow_redirects=False).status_code == 303
            response = actor.post(f'/sessions/{sid}/keeper/combat/no-roll-action',
                json=request.model_dump(mode='json'), headers={'origin': origin})
            assert response.status_code == (201 if role == 'keeper' else 403)
            if role != 'keeper':
                assert _state(client, sid) == before
