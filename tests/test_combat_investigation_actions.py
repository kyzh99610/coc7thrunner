from __future__ import annotations

import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from fastapi.testclient import TestClient

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.push_check_workflow import pushable_rule_check_receipts
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, EndCombatContextRequest, InvestigatorAttributeCheckRequest,
    InvestigatorSkillCheckRequest, KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest,
    InvestigatorCombinedSkillCheckRequest, InvestigatorOpposedCheckRequest,
    ParticipantAttendanceState,
)
from coc_runner.main import create_app
from tests.test_combat_individual_withdrawal import _start, _request as _withdrawal_request
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action
from tests.test_session_import import KEEPER_ID


def _state(client: TestClient, sid: str):
    return client.app.state.session_service.repository.get(sid)


def _prompt(client: TestClient, sid: str, *, actor: str = 'investigator-1', kind: str = 'skill'):
    source = _declare_action(client, sid, actor_id=actor, text='我在同伴牵制对手时检查门边的锁扣。')
    prompt = client.app.state.session_service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=KEEPER_ID, target_actor_id=actor, source_player_action_id=source,
        check_kind=kind, check_name='侦查' if kind == 'skill' else 'dexterity',
        difficulty='hard', expected_state_version=_state(client, sid).state_version,
    ))
    return source, prompt


def _roll(client: TestClient, sid: str, source: str, prompt, *, kind: str = 'skill'):
    service = client.app.state.session_service
    args = dict(actor_id='investigator-1', source_player_action_id=source,
                check_prompt_action_id=prompt.action_id, expected_state_version=_state(client, sid).state_version)
    if kind == 'skill':
        return service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(skill_name='侦查', **args))
    return service.perform_investigator_attribute_check(sid, InvestigatorAttributeCheckRequest(attribute_name='dexterity', **args))


@pytest.mark.parametrize('actor', ['investigator-1', 'investigator-2'])
def test_combat_ordinary_roll_needs_keeper_slot_before_rng(client: TestClient, actor: str) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    before = _state(client, sid)
    with pytest.raises((ValueError, ConflictError, PermissionError)):
        service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id=actor, skill_name='侦查', expected_state_version=before.state_version,
        ))
    assert not backend.requests and _state(client, sid) == before


@pytest.mark.parametrize('kind,total', [('skill', 20), ('skill', 90), ('attribute', 20), ('attribute', 90)])
def test_bound_investigation_spends_one_combat_action_without_world_effects(
    client: TestClient, kind: str, total: int,
) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(total)
    service.dice_execution_backend = backend
    before = _state(client, sid)
    source, prompt = _prompt(client, sid, kind=kind)
    waiting = _state(client, sid)
    assert waiting.combat_context.current_turn_action_recorded
    assert 'combat_action_context' in prompt.structured_action
    assert not backend.requests
    result = _roll(client, sid, source, prompt, kind=kind)
    after = _state(client, sid)
    assert after.combat_context.current_actor_id == before.combat_context.current_actor_id
    assert after.combat_context.current_turn_action_recorded
    assert after.current_scene == before.current_scene and after.scenario == before.scenario
    assert after.canonical_state == before.canonical_state
    assert result.authoritative_action.structured_action['combat_action_consumed'] is True
    assert result.authoritative_action.structured_action['combat_action_context'] == prompt.structured_action['combat_action_context']
    assert not pending_check_prompts(after)
    assert len(backend.requests) == 1
    with pytest.raises((ValueError, ConflictError, PermissionError)):
        _roll(client, sid, source, prompt, kind=kind)
    assert len(backend.requests) == 1 and _state(client, sid) == after


def test_prompt_and_unresolved_consequence_block_advance_and_end_until_keeper_narrates(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(90)
    source, prompt = _prompt(client, sid)
    for rolled in (False, True):
        if rolled:
            _roll(client, sid, source, prompt)
        before = _state(client, sid)
        with pytest.raises((ValueError, ConflictError)):
            service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID, expected_state_version=before.state_version,
            ))
        with pytest.raises((ValueError, ConflictError)):
            service.end_combat_context(sid, EndCombatContextRequest(
                operator_id=KEEPER_ID, expected_state_version=before.state_version, end_reason='deescalated',
            ))
        assert _state(client, sid) == before
    closed = client.post(f'/sessions/{sid}/keeper/narration', json={
        'operator_id': KEEPER_ID, 'expected_state_version': before.state_version,
        'narration_text': '锁扣一时打不开；你看见侧边松动的铰链，仍可尝试其他退路。',
        'visibility_scope': 'public', 'source_player_action_ids': [source], 'narration_confirmed': True,
    })
    assert closed.status_code == 201, closed.text
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
    ))
    assert _state(client, sid).combat_context.current_actor_id == 'investigator-2'


def test_cancel_releases_only_the_reserved_action_without_rolling(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    source, prompt = _prompt(client, sid)
    cancelled = service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
    ))
    after = _state(client, sid)
    assert not after.combat_context.current_turn_action_recorded
    assert cancelled.structured_action['combat_action_released'] is True
    with pytest.raises((ValueError, ConflictError)):
        _roll(client, sid, source, prompt)
    assert _state(client, sid) == after
    service.withdraw_keeper_combat_investigator(sid, _withdrawal_request(client, sid,
        source_player_action_ids=[source]))
    assert _state(client, sid).combat_context.current_actor_id == 'investigator-2'


def test_out_of_turn_keeper_request_cannot_reserve_someone_elses_slot(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    source = _declare_action(client, sid, actor_id='investigator-2')
    before = _state(client, sid)
    with pytest.raises((ValueError, PermissionError, ConflictError)):
        service.request_investigator_check(sid, KeeperCheckPromptRequest(
            operator_id=KEEPER_ID, target_actor_id='investigator-2', source_player_action_id=source,
            check_kind='skill', check_name='侦查', expected_state_version=before.state_version,
        ))
    assert _state(client, sid) == before


def test_departed_investigator_can_investigate_elsewhere_without_spending_remaining_party_action(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    service.withdraw_keeper_combat_investigator(sid, _withdrawal_request(client, sid))
    before = _state(client, sid)
    service.dice_execution_backend = RecordingDiceBackend(20)
    result = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id='investigator-1', skill_name='侦查', expected_state_version=before.state_version,
    ))
    assert 'combat_action_context' not in result.authoritative_action.structured_action
    assert _state(client, sid).combat_context == before.combat_context


def test_web_explains_reserved_action_and_hides_advance_before_adjudication(client: TestClient) -> None:
    sid = _start(client)
    source, prompt = _prompt(client, sid)
    keeper = client.get(f'/app/sessions/{sid}/keeper').text
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert '战斗中的其他行动' in keeper and '预留本次完整行动' in own
    assert f'/keeper/combat/advance' not in keeper
    assert f'/keeper/combat/end' not in keeper
    assert prompt.action_id not in client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(90)
    receipt = _roll(client, sid, source, prompt).authoritative_action
    own = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    assert '本次完整行动已使用' in own
    assert f'/keeper/combat/advance' not in client.get(f'/app/sessions/{sid}/keeper').text
    assert receipt.action_id not in {a.action_id for a in pushable_rule_check_receipts(_state(client, sid).authoritative_actions)}


@pytest.mark.parametrize('kind', ['combined', 'opposed'])
def test_alternate_ordinary_entrypoints_do_not_bypass_the_slot(client: TestClient, kind: str) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    before = _state(client, sid)
    with pytest.raises((ValueError, PermissionError, ConflictError)):
        if kind == 'combined':
            service.perform_investigator_combined_skill_check(sid, InvestigatorCombinedSkillCheckRequest(
                actor_id='investigator-2', skill_names=['侦查', '心理学'], resolution_mode='all_succeed',
                keeper_instruction_confirmed=True, expected_state_version=before.state_version,
            ))
        else:
            service.perform_investigator_opposed_check(sid, InvestigatorOpposedCheckRequest(
                actor_id='investigator-2', actor_label='争取机会', actor_target_value=60,
                opponent_label='对手', opponent_target_value=40,
            ))
    assert not backend.requests and _state(client, sid) == before


@pytest.mark.parametrize('change', ['round', 'actor', 'incapacitated', 'absent'])
def test_reserved_check_refuses_changed_context_before_rng(client: TestClient, change: str) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    source, prompt = _prompt(client, sid)
    changed = _state(client, sid)
    version = changed.state_version
    if change == 'round':
        changed.combat_context.round_number += 1
    elif change == 'actor':
        changed.combat_context.current_turn_index = 1
        changed.combat_context.current_actor_id = 'investigator-2'
        changed.combat_context.next_actor_id = 'investigator-3'
    elif change == 'incapacitated':
        changed.character_states['investigator-1'].is_unconscious = True
    else:
        changed.participant_attendance['investigator-1'] = ParticipantAttendanceState(
            actor_id='investigator-1', status='absent', updated_by_operator_id=KEEPER_ID,
            absence_reason='合成用例中的暂时离线',
        )
    changed.state_version += 1
    service.repository.save(changed, expected_version=version, reason='synthetic_changed_combat_context')
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    with pytest.raises((ValueError, PermissionError, ConflictError)):
        _roll(client, sid, source, prompt)
    assert not backend.requests and _state(client, sid) == before


def test_restart_keeps_reservation_and_failed_check_until_keeper_closes_it(client: TestClient) -> None:
    sid = _start(client)
    source, prompt = _prompt(client, sid)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == before
        resumed.app.state.session_service.dice_execution_backend = RecordingDiceBackend(90)
        _roll(resumed, sid, source, prompt)
        after = _state(resumed, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == after
        with pytest.raises(ConflictError):
            resumed.app.state.session_service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID, expected_state_version=after.state_version,
            ))
        assert _state(resumed, sid) == after


def test_concurrent_same_prompt_rolls_only_once_in_local_runtime(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    source, prompt = _prompt(client, sid)
    before = _state(client, sid)
    request = InvestigatorSkillCheckRequest(
        actor_id='investigator-1', skill_name='侦查', source_player_action_id=source,
        check_prompt_action_id=prompt.action_id, expected_state_version=before.state_version,
    )
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    barrier = Barrier(4)

    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            service.perform_investigator_skill_check(sid, request)
            return True
        except (ValueError, ConflictError):
            return False

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(attempt, range(4)))
    assert results.count(True) == 1 and len(backend.requests) == 1
    assert _state(client, sid).state_version == before.state_version + 1
