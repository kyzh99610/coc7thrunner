from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.application.dice_execution import DiceCheckKind
from coc_runner.domain.check_difficulty import CheckDifficulty, meets_difficulty
from coc_runner.domain.dying import DYING_ROLL_RECEIPT, DyingRoll, combat_round, require_dying_roll
from coc_runner.domain.models import (
    ActorType, AuditActionType, AuditLogEntry, EventType, KeeperDyingRollRequest, SessionEvent, SessionStatus, VisibilityScope,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_dying_roll(service: SessionService, session_id: str, actor_id: str, request: KeeperDyingRollRequest) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    version = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("开场之后才能掷。")
    target = service._get_participant(session, actor_id, language=language)
    state = session.character_states[actor_id]
    require_dying_roll(session, state)
    roll = service._execute_dice_check(
        session_id=session_id, actor_id=actor_id, check_kind=DiceCheckKind.ATTRIBUTE, label="濒死（体质）",
        target_value=target.character.attributes.constitution, language=language,
    ).roll
    held_on = meets_difficulty(roll.outcome, CheckDifficulty.REGULAR)
    now = datetime.now(timezone.utc)
    state.dying_roll = DyingRoll(held_on=held_on, combat_round=combat_round(session))
    state.last_updated_at = now
    text = f"{target.display_name}濒死时掷体质：{roll.total}/{roll.target}，{'又撑过了一轮' if held_on else '没撑住'}。"
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[actor_id], text=text,
        structured_payload={"control_type": DYING_ROLL_RECEIPT, "target_actor_id": actor_id, "held_on": held_on,
                            "roll": roll.model_dump(mode="json")},
        is_authoritative=True, language_preference=language, created_at=now,
    )
    session.timeline.append(event)
    session.audit_log.append(AuditLogEntry(
        action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=request.operator_id, subject_id=actor_id, session_version=version + 1,
        details={"control_type": DYING_ROLL_RECEIPT, "receipt_event_id": event.event_id}, created_at=now,
    ))
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason=DYING_ROLL_RECEIPT, language=language)
    return event.event_id
