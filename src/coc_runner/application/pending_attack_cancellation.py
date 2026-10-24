from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import ActorType, AuditActionType, AuditLogEntry, EventType, SessionEvent
from coc_runner.domain.pending_attack_cancellation import (
    CANCELLATION_RECEIPT, KeeperPendingAttackCancelRequest, PENDING_ATTACK_FIELDS,
    validate_pending_attack_cancellation,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_pending_attack_cancellation(service: SessionService, session_id: str,
                                      request: KeeperPendingAttackCancelRequest) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    field = validate_pending_attack_cancellation(session, request)
    context = session.combat_context if request.context_kind == 'combat' else session.chase_context
    pending = getattr(context, field)
    source_type = PENDING_ATTACK_FIELDS[(request.context_kind, request.attack_kind)][1]
    source = next(e for e in session.timeline if e.actor_id == request.actor_id and e.created_at == request.declared_at
                  and e.structured_payload.get('control_type') == source_type
                  and e.structured_payload.get('target_npc_id') == request.target_npc_id)
    setattr(context, field, None)
    now = datetime.now(timezone.utc)
    event = SessionEvent(event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id,
        actor_type=ActorType.KEEPER, visibility_scope=source.visibility_scope, visible_to=list(source.visible_to),
        text=f'Keeper 撤回了 {pending.actor_display_name} 对 {pending.target_npc_display_name} 尚未掷骰的攻击声明；原声明和历史仍保留，未消耗新资源，也未返还已使用的行动或 AP。',
        structured_payload={'control_type': CANCELLATION_RECEIPT, 'source_declaration_event_id': source.event_id,
            'context_kind': request.context_kind, 'attack_kind': request.attack_kind, 'actor_id': request.actor_id,
            'target_npc_id': request.target_npc_id, 'dice_rolled': False, 'resources_refunded': False},
        is_authoritative=True, language_preference=language, created_at=now)
    session.timeline.append(event)
    session.state_version += 1
    session.updated_at = now
    session.audit_log.append(AuditLogEntry(action=AuditActionType.KEEPER_LIVE_CONTROL,
        actor_id=request.operator_id, subject_id=source.event_id, session_version=session.state_version,
        details={'control_type': CANCELLATION_RECEIPT, 'receipt_event_id': event.event_id, 'reason': request.reason},
        created_at=now))
    service._save_session(session, expected_version=expected, reason=CANCELLATION_RECEIPT, language=language)
    return event.event_id
