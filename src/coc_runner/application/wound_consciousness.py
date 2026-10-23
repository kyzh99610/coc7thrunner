from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.application.dice_execution import DiceCheckKind
from coc_runner.domain.models import (
    ActorType, AuditActionType, AuditLogEntry, EventType, KeeperPromptStatus, SessionEvent, VisibilityScope,
)
from coc_runner.domain.wound_consciousness import (
    RULE_REFERENCE, WOUND_CONSCIOUSNESS_RECEIPT, KeeperWoundConsciousnessRequest,
    consciousness_after_check, validate_consciousness_check,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_keeper_wound_consciousness(
    service: SessionService, session_id: str, actor_id: str, request: KeeperWoundConsciousnessRequest,
) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    version = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if not request.check_confirmed:
        raise ValueError('请先确认本次重伤意识检定；没有掷骰或改变伤势。')
    prompt = validate_consciousness_check(session, actor_id, request.prompt_id)
    target = service._get_participant(session, actor_id, language=language)
    state = session.character_states[actor_id]
    roll = service._execute_dice_check(
        session_id=session_id, actor_id=actor_id, check_kind=DiceCheckKind.ATTRIBUTE,
        label='重伤意识（体质）', target_value=target.character.attributes.constitution, language=language,
    ).roll
    unconscious = consciousness_after_check(roll.outcome)
    now = datetime.now(timezone.utc)
    service._apply_humane_wound_state(
        state, heavy_wound=True, unconscious=unconscious, dying=False, stable=unconscious,
        rescue_window_open=False, death_confirmed=False, current_time=now,
    )
    result = '陷入昏迷，仍需照护' if unconscious else '保持清醒，仍处于重伤状态'
    text = f'{target.display_name}重伤意识检定：体质 {roll.total}/{roll.target}，{result}。HP 仍为 {state.current_hit_points}，没有治疗、额外伤害或死亡判定。'
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[actor_id],
        text=text, structured_payload={
            'control_type': WOUND_CONSCIOUSNESS_RECEIPT, 'prompt_id': prompt.prompt_id,
            'target_actor_id': actor_id, 'target_actor_name': target.display_name,
            'roll': roll.model_dump(mode='json'), 'unconscious': unconscious,
            'hp_before': state.current_hit_points, 'hp_after': state.current_hit_points,
            'rules_reference': RULE_REFERENCE,
        }, is_authoritative=True, language_preference=language, created_at=now,
    )
    session.timeline.append(event)
    prompt.wound_consciousness_pending = False
    prompt.notes.append(text)
    service._transition_keeper_prompt(prompt, status=KeeperPromptStatus.COMPLETED,
                                     current_time=now, language=language)
    session.audit_log.append(AuditLogEntry(
        action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=request.operator_id, subject_id=prompt.prompt_id,
        session_version=version + 1, details={'control_type': WOUND_CONSCIOUSNESS_RECEIPT,
            'target_actor_id': actor_id, 'receipt_event_id': event.event_id}, created_at=now,
    ))
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason=WOUND_CONSCIOUSNESS_RECEIPT, language=language)
    return event.event_id
