from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.clue_correction import CLUE_CORRECTION, KeeperClueCorrectionRequest, plan_clue_correction
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ActorType, AuditActionType, EventType, SessionEvent

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def correct_keeper_clue(
    service: SessionService, session_id: str, clue_id: str, request: KeeperClueCorrectionRequest,
) -> SessionEvent:
    loaded, language, _ = service._load_keeper_live_control_context(session_id, request)
    version = service._resolve_mutation_expected_version(loaded, request.expected_state_version, language=language)
    # Persist only the saved state, not incidental legacy read-projection repairs.
    session = service.repository.get(session_id)
    if session is None or session.state_version != version:
        raise ConflictError("存档已变化，请刷新后重新核对线索。")
    now = datetime.now(timezone.utc)
    plan = plan_clue_correction(session, clue_id, request, now=now)
    previous = next(clue for clue in session.scenario.clues if clue.clue_id == clue_id)
    session.scenario.clues = [plan.clue if clue.clue_id == clue_id else clue for clue in session.scenario.clues]
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=plan.visibility_scope, visible_to=plan.visible_to,
        text=f"线索更正 · {plan.clue.title}：{plan.clue.text}",
        structured_payload={"type": CLUE_CORRECTION, "clue_id": clue_id, "text": plan.clue.text},
        language_preference=language, created_at=now,
    )
    session.timeline.append(event)
    service._append_audit_log(
        session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=request.operator_id,
        subject_id=clue_id, current_time=now,
        details={"control_type": CLUE_CORRECTION, "previous_text": previous.text,
                 "text": plan.clue.text, "reason": request.reason, "event_id": event.event_id},
    )
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason=CLUE_CORRECTION, language=language)
    return event
