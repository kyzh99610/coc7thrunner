from __future__ import annotations

import re
from typing import Any

import pytest

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.push_check_workflow import pending_push_check_authorizations
from coc_runner.domain.first_aid import validate_emergency_first_aid
from coc_runner.domain.investigator_activity import InvestigatorCheckUnavailable, active_check_block_reason
from coc_runner.domain.models import (
    InvestigatorAttributeCheckRequest, InvestigatorCombinedSkillCheckRequest,
    InvestigatorOpposedCheckRequest, InvestigatorPromptedOpposedCheckRequest,
    InvestigatorPushedCheckExecutionRequest, InvestigatorSkillCheckRequest,
    InvestigatorPushCheckRequest, KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest,
    KeeperCombinedSkillCheckPromptRequest, KeeperOpposedCheckPromptRequest,
    KeeperPushCheckDecisionRequest,
)
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_web_session_role_access import LOCAL_ORIGIN
from tests.test_wound_consciousness import ACTOR, _check, _injure, _roller


def _declare(table: Table, index: int = 0) -> str:
    player = table[2][index]
    actor = f'investigator-{index + 1}'
    player.get(f'/app/sessions/{table[3]}/investigator/{actor}')
    response = player.post(f'/app/sessions/{table[3]}/investigator/{actor}/action', data={
        'expected_state_version': _state(table).state_version, 'private_action': 'true', 'keep_action_draft': 'true',
        'action_text': '我恢复行动后想核对码头的登记资料，请 Keeper 先确认当前能否进行。',
    }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303
    return next(a.action_id for a in inspect_player_turn(_state(table)).source_actions if a.actor_id == actor)


def _wound(table: Table, monkeypatch: pytest.MonkeyPatch, condition: str) -> str:
    pid = _injure(table, monkeypatch)
    if condition == 'asleep':
        _roller(table, 1)
        assert _check(table, pid).status_code == 303
    assert _submit(table, 'combat/end', {'end_reason': 'deescalated'}).status_code == 303
    return pid


@pytest.mark.parametrize('condition', ['pending', 'asleep'])
@pytest.mark.parametrize('kind', ['skill', 'attribute', 'combined', 'opposed', 'prompted-opposed', 'pushed'])
def test_active_check_families_reject_before_dice_without_consuming_state(
    table: Table, monkeypatch: pytest.MonkeyPatch, condition: str, kind: str,
) -> None:
    _wound(table, monkeypatch, condition)
    source = _declare(table)
    before = _state(table)
    version = before.state_version
    service = table[0].state.session_service
    cases: dict[str, tuple[Any, Any]] = {
        'skill': (service.perform_investigator_skill_check, InvestigatorSkillCheckRequest(actor_id=ACTOR,
            skill_name='侦查', expected_state_version=version, source_player_action_id=source)),
        'attribute': (service.perform_investigator_attribute_check, InvestigatorAttributeCheckRequest(actor_id=ACTOR,
            attribute_name='intelligence', expected_state_version=version, source_player_action_id=source)),
        'combined': (service.perform_investigator_combined_skill_check, InvestigatorCombinedSkillCheckRequest(actor_id=ACTOR,
            skill_names=['侦查', '聆听'], resolution_mode='any_success', expected_state_version=version)),
        'opposed': (service.perform_investigator_opposed_check, InvestigatorOpposedCheckRequest(actor_id=ACTOR,
            actor_label='侦查', actor_target_value=50, opponent_label='躲藏者', opponent_target_value=40)),
        'prompted-opposed': (service.perform_investigator_prompted_opposed_check, InvestigatorPromptedOpposedCheckRequest(
            actor_id=ACTOR, opposed_check_prompt_action_id='pending-opposed', expected_state_version=version)),
        'pushed': (service.perform_investigator_pushed_check, InvestigatorPushedCheckExecutionRequest(actor_id=ACTOR,
            push_authorization_action_id='pending-push', expected_state_version=version)),
    }
    calls = _roller(table, 7)
    execute, payload = cases[kind]
    with pytest.raises(InvestigatorCheckUnavailable):
        execute(table[3], payload)
    assert _state(table) == before and calls == []


@pytest.mark.parametrize('condition', ['pending', 'asleep'])
def test_web_checks_and_working_view_explain_own_injury_only(
    table: Table, monkeypatch: pytest.MonkeyPatch, condition: str,
) -> None:
    _wound(table, monkeypatch, condition)
    _declare(table)
    before = _state(table)
    calls = _roller(table, 7)
    player = table[2][0]
    for leaf, values in [('skill-check', {'skill_name': '侦查'}), ('attribute-check', {'attribute_name': 'intelligence'})]:
        player.get(f'/app/sessions/{table[3]}/investigator/{ACTOR}')
        result = player.post(f'/app/sessions/{table[3]}/investigator/{ACTOR}/{leaf}',
            data={'expected_state_version': before.state_version, **values}, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert result.status_code == 303 and 'investigator-check-unavailable' in result.headers['location']
        page = player.get(result.headers['location'])
        assert '主动检定暂不可执行' in page.text
        assert ('重伤意识尚待 Keeper 裁定' if condition == 'pending' else '你当前处于昏迷') in page.text
        assert not re.search(r'<form[^>]+action="[^"]+/(?:skill-check|attribute-check)"', page.text)
        assert '先由 Keeper 核对伤势与行动能力' in page.text
        assert '先完成 Keeper 指定的检定' not in page.text
        assert not re.search(r'<form[^>]+action="[^"]+/first-aid"', page.text)
    for i, other in enumerate(table[2][1:], 2):
        page = other.get(f'/app/sessions/{table[3]}/investigator/investigator-{i}')
        assert '你当前处于昏迷' not in page.text and '你的重伤意识尚待' not in page.text
    assert _state(table) == before and calls == []


def test_uninjured_party_member_can_act_while_target_waits(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    _wound(table, monkeypatch, 'asleep')
    source = _declare(table, 1)
    calls = _roller(table, 7)
    before = _state(table)
    result = table[0].state.session_service.perform_investigator_skill_check(table[3], InvestigatorSkillCheckRequest(
        actor_id='investigator-2', skill_name='侦查', source_player_action_id=source, expected_state_version=before.state_version))
    assert result.authoritative_action is not None and len(calls) == 1
    assert _state(table).character_states[ACTOR] == before.character_states[ACTOR]


@pytest.mark.parametrize('condition', ['pending', 'asleep'])
def test_dedicated_wound_resolution_or_treatment_reenables_existing_intent(
    table: Table, monkeypatch: pytest.MonkeyPatch, condition: str,
) -> None:
    pid = _wound(table, monkeypatch, condition)
    source = _declare(table)
    if condition == 'pending':
        _roller(table, 7)
        assert _check(table, pid).status_code == 303
        assert _state(table).character_states[ACTOR].heavy_wound_active
    else:
        _roller(table, 7)
        assert _submit(table, f'wounds/{ACTOR}/treat', {'method': 'first_aid', 'caregiver_actor_id': 'investigator-2',
            'timing_confirmed': 'true', 'treatment_confirmed': 'true', 'injury_age_minutes': 5,
            'treatment_minutes': 1, 'reason': '同伴在冲突结束后立即包扎并照护伤者。'}).status_code == 303
    assert active_check_block_reason(_state(table), ACTOR) is None
    calls = _roller(table, 7)
    result = table[0].state.session_service.perform_investigator_skill_check(table[3], InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name='侦查', source_player_action_id=source, expected_state_version=_state(table).state_version))
    assert result.authoritative_action is not None and len(calls) == 1


@pytest.mark.parametrize('flag', ['is_unconscious', 'is_dying', 'death_confirmed', 'rescue_window_open', 'zero-hp', 'missing-state'])
def test_eligibility_uses_saved_health_not_injury_words(table: Table, flag: str) -> None:
    state = _state(table)
    if flag == 'missing-state':
        del state.character_states[ACTOR]
    elif flag == 'zero-hp':
        state.character_states[ACTOR].current_hit_points = 0
    else:
        setattr(state.character_states[ACTOR], flag, True)
    assert active_check_block_reason(state, ACTOR)
    assert active_check_block_reason(state, 'investigator-2') is None


@pytest.mark.parametrize('kind', ['skill', 'attribute', 'combined', 'opposed'])
def test_real_keeper_request_survives_injury_and_executes_once_after_recovery(
    table: Table, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    wound_prompt = _wound(table, monkeypatch, 'pending')
    source = _declare(table)
    service = table[0].state.session_service
    common = dict(operator_id=_state(table).keeper_id, target_actor_id=ACTOR,
                  source_player_action_id=source, expected_state_version=_state(table).state_version)
    if kind in {'skill', 'attribute'}:
        name = '侦查' if kind == 'skill' else 'intelligence'
        prompt_id = service.request_investigator_check(table[3], KeeperCheckPromptRequest(
            check_kind=kind, check_name=name, **common,
        )).action_id
        execute = service.perform_investigator_skill_check if kind == 'skill' else service.perform_investigator_attribute_check
        payload = (InvestigatorSkillCheckRequest(actor_id=ACTOR, skill_name=name, check_prompt_action_id=prompt_id,
                       source_player_action_id=source, expected_state_version=_state(table).state_version)
                   if kind == 'skill' else InvestigatorAttributeCheckRequest(actor_id=ACTOR, attribute_name=name,
                       check_prompt_action_id=prompt_id, source_player_action_id=source,
                       expected_state_version=_state(table).state_version))
    elif kind == 'combined':
        prompt_id = service.request_investigator_combined_skill_check(table[3], KeeperCombinedSkillCheckPromptRequest(
            skill_names=['侦查', '聆听'], resolution_mode='any_success', **common,
        )).authoritative_action.action_id
        execute = service.perform_investigator_combined_skill_check
        payload = InvestigatorCombinedSkillCheckRequest(actor_id=ACTOR, combined_skill_prompt_action_id=prompt_id,
            expected_state_version=_state(table).state_version)
    else:
        prompt_id = service.request_investigator_opposed_check_prompt(table[3], KeeperOpposedCheckPromptRequest(
            actor_check_kind='skill', actor_check_name='侦查', opponent_label='躲藏者',
            opponent_goal='避开调查员的视线', opponent_target_value=40, **common,
        )).opposed_check_prompt_action_id
        execute = service.perform_investigator_prompted_opposed_check
        payload = InvestigatorPromptedOpposedCheckRequest(actor_id=ACTOR,
            opposed_check_prompt_action_id=prompt_id, expected_state_version=_state(table).state_version)
    calls = _roller(table, 7)
    before = _state(table)
    with pytest.raises(InvestigatorCheckUnavailable):
        execute(table[3], payload)
    assert calls == [] and _state(table) == before
    if kind in {'skill', 'attribute'}:
        player = table[2][0]
        player.get(f'/app/sessions/{table[3]}/investigator/{ACTOR}')
        rejected = player.post(f'/app/sessions/{table[3]}/investigator/{ACTOR}/requested-check',
            data={'expected_state_version': before.state_version, 'check_prompt_action_id': prompt_id},
            headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert rejected.status_code == 409 and '原检定请求仍保留' in rejected.text
        assert '确认执行 Keeper 检定' not in rejected.text or 'disabled' in rejected.text
        assert [p.action_id for p in pending_check_prompts(_state(table))] == [prompt_id]
        assert calls == [] and _state(table) == before
    assert _check(table, wound_prompt).status_code == 303
    calls.clear()
    payload.expected_state_version = _state(table).state_version
    result = execute(table[3], payload)
    assert result.authoritative_action is not None and calls
    after = _state(table)
    count = len(calls)
    with pytest.raises((ValueError, RuntimeError)):
        execute(table[3], payload)
    assert len(calls) == count and _state(table) == after


def test_keeper_can_cancel_a_check_while_its_actor_waits_for_treatment(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _wound(table, monkeypatch, 'asleep')
    source = _declare(table)
    service = table[0].state.session_service
    prompt = service.request_investigator_check(table[3], KeeperCheckPromptRequest(
        operator_id=_state(table).keeper_id, target_actor_id=ACTOR, source_player_action_id=source,
        check_kind='skill', check_name='侦查', expected_state_version=_state(table).state_version,
    ))
    calls = _roller(table, 7)
    service.cancel_investigator_check(table[3], prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=_state(table).keeper_id, expected_state_version=_state(table).state_version,
    ))
    assert pending_check_prompts(_state(table)) == () and calls == []
    assert _state(table).character_states[ACTOR].is_unconscious


def test_approved_push_is_not_consumed_by_injury_and_resumes_after_first_aid(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _declare(table)
    service = table[0].state.session_service
    _roller(table, 1)
    failed = service.perform_investigator_skill_check(table[3], InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name='侦查', source_player_action_id=source,
        expected_state_version=_state(table).state_version,
    ))
    assert not failed.success
    requested = service.request_investigator_pushed_check(table[3], InvestigatorPushCheckRequest(
        actor_id=ACTOR, rule_check_receipt_action_id=failed.authoritative_action.action_id,
        justification='等 Keeper 确认可行动后，借同伴灯光重新检查。',
        expected_state_version=_state(table).state_version,
    ))
    authorization = service.decide_investigator_pushed_check(table[3], KeeperPushCheckDecisionRequest(
        operator_id=_state(table).keeper_id, decision='approve', failure_consequence='惊动附近的巡夜人。',
        expected_state_version=_state(table).state_version,
    ), push_request_action_id=requested.push_request_action_id).authoritative_action
    _wound(table, monkeypatch, 'asleep')
    before = _state(table)
    calls = _roller(table, 7)
    payload = InvestigatorPushedCheckExecutionRequest(actor_id=ACTOR,
        push_authorization_action_id=authorization.action_id, expected_state_version=before.state_version)
    with pytest.raises(InvestigatorCheckUnavailable):
        service.perform_investigator_pushed_check(table[3], payload)
    assert _state(table) == before and calls == []
    assert [a.action_id for a in pending_push_check_authorizations(before.authoritative_actions)] == [authorization.action_id]
    page = table[2][0].get(f'/app/sessions/{table[3]}/investigator/{ACTOR}')
    assert '原失败回执与已批准请求，仍保留且未执行' in page.text
    assert _submit(table, f'wounds/{ACTOR}/treat', {
        'method': 'first_aid', 'caregiver_actor_id': 'investigator-2', 'injury_age_minutes': 5,
        'treatment_minutes': 1, 'timing_confirmed': 'true', 'treatment_confirmed': 'true',
        'reason': '同伴包扎并协助清醒后再核对待办。',
    }).status_code == 303
    calls.clear()
    payload.expected_state_version = _state(table).state_version
    service.perform_investigator_pushed_check(table[3], payload)
    assert len(calls) == 1
    assert pending_push_check_authorizations(_state(table).authoritative_actions) == ()


def test_treatment_before_consciousness_check_does_not_leave_an_impossible_pending_gate(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid = _wound(table, monkeypatch, 'pending')
    _declare(table)
    calls = _roller(table, 7)
    assert _submit(table, f'wounds/{ACTOR}/treat', {
        'method': 'first_aid', 'caregiver_actor_id': 'investigator-2', 'injury_age_minutes': 5,
        'treatment_minutes': 1, 'timing_confirmed': 'true', 'treatment_confirmed': 'true',
        'reason': '同伴先完成包扎，Keeper 核对达到解除重伤的生命阈值。',
    }).status_code == 303
    state = _state(table)
    assert state.character_states[ACTOR].current_hit_points == 6
    assert not state.character_states[ACTOR].heavy_wound_active
    assert active_check_block_reason(state, ACTOR) is None
    prompt = next(p for p in state.progress_state.queued_kp_prompts if p.prompt_id == pid)
    assert prompt.status == 'completed' and prompt.wound_consciousness_pending is False
    assert state.timeline[-1].structured_payload['resolved_consciousness_prompt_ids'] == [pid]
    assert len(calls) == 1
    assert _check(table, pid).status_code == 400
    assert _state(table) == state and len(calls) == 1


def test_pending_wound_actor_cannot_be_used_as_the_caregiver(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _wound(table, monkeypatch, 'pending')
    before = _state(table)
    calls = _roller(table, 7)
    with pytest.raises(ValueError, match='重伤意识尚待'):
        validate_emergency_first_aid(before, healer=before.participants[0], target=before.participants[1], skill_name='急救')
    result = _submit(table, 'wounds/investigator-2/treat', {
        'method': 'first_aid', 'caregiver_actor_id': ACTOR, 'injury_age_minutes': 5,
        'treatment_minutes': 1, 'timing_confirmed': 'true', 'treatment_confirmed': 'true',
        'reason': '尚待裁定的伤者不能先给同伴掷急救骰。',
    })
    assert result.status_code == 400 and calls == [] and _state(table) == before
    assert '治疗者的伤势或重伤意识尚待裁定' in result.text
