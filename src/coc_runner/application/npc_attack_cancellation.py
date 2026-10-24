from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import ActorType, AuditActionType, AuditLogEntry, EventType, SessionEvent, VisibilityScope
from coc_runner.domain.npc_attack_cancellation import (
    KeeperNpcAttackCancelRequest, NPC_CANCELLATION_RECEIPT, validate_npc_attack_cancellation,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_npc_attack_cancellation(
    service: SessionService, session_id: str, request: KeeperNpcAttackCancelRequest,
) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    field, source = validate_npc_attack_cancellation(session, request)
    combat = session.combat_context
    assert combat is not None
    pending = getattr(combat, field)
    # A sweep may already contain private cover rolls. Retain their complete
    # provenance for Keeper audit; never publish them in the shared receipt.
    responses = [target.model_dump(mode='json') for target in getattr(pending, 'sweep_targets', [])
                 if target.response_mode is not None]
    setattr(combat, field, None)
    now = datetime.now(timezone.utc)
    for response in responses:
        session.timeline.append(SessionEvent(event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id,
            actor_type=ActorType.KEEPER, visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
            visible_to=[response['target_actor_id']],
            text='Keeper 已撤回本次 NPC 扫射；你此前的防御回应与骰点仍保留，已使用的下一次行动不会返还。这不是攻击或伤害结算。',
            structured_payload={'control_type': 'keeper_withdrawn_npc_defense_record',
                'source_declaration_event_id': source.event_id, **response, 'attack_resolved': False},
            is_authoritative=True, language_preference=language, created_at=now))
    event = SessionEvent(event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id,
        actor_type=ActorType.KEEPER, visibility_scope=source.visibility_scope, visible_to=list(source.visible_to),
        text=f'Keeper 撤回了 {pending.npc_display_name} 尚未结算的攻击声明；原声明与已有防御记录保留，不新增攻击骰、耗弹或伤害，也不返还已用行动。',
        structured_payload={'control_type': NPC_CANCELLATION_RECEIPT,
            'source_declaration_event_id': source.event_id, 'npc_id': request.npc_id,
            'attack_kind': request.attack_kind, 'attack_dice_rolled': False, 'resources_refunded': False},
        is_authoritative=True, language_preference=language, created_at=now)
    session.timeline.append(event)
    session.state_version += 1
    session.updated_at = now
    session.audit_log.append(AuditLogEntry(action=AuditActionType.KEEPER_LIVE_CONTROL,
        actor_id=request.operator_id, subject_id=source.event_id, session_version=session.state_version,
        details={'control_type': NPC_CANCELLATION_RECEIPT, 'receipt_event_id': event.event_id,
                 'reason': request.reason, 'retained_defense_responses': responses}, created_at=now))
    service._save_session(session, expected_version=expected, reason=NPC_CANCELLATION_RECEIPT, language=language)
    return event.event_id
