"""Private pre-game exchanges. Only an explicit Keeper recall is a story event."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, ParticipantAttendanceStatus, ParticipantKind, SessionEvent,
    SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.personal_memory import MEMORY_RECALL, PersonalMemory, memory_window_open

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def _store(service: SessionService, session: SessionState, owner: str, memory: PersonalMemory,
           *, writer: str, now: datetime) -> None:
    session.personal_memories[owner] = memory
    service._append_audit_log(
        session, action=AuditActionType.PERSONAL_MEMORY, actor_id=writer, subject_id=owner,
        current_time=now, details=memory.evidence(),
    )


def link_recall(
    service: SessionService, session: SessionState, owner: str, revision: str, event: SessionEvent,
    *, plan_id: str | None = None,
) -> None:
    """Link the original consent to one private delivery in the same save as its narration."""
    memory = session.personal_memories.get(owner)
    if (not service.has_role_isolation(session.session_id) or event.actor_id != session.keeper_id
            or event.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or event.visible_to != [owner]):
        raise PermissionError("回忆只能由主持人发回本人。")
    if not memory or memory.revision != revision or memory.status != "offered":
        raise ConflictError("这段回忆已经撤回或用过了，请重新选。")
    if not memory.can_recall_at(plan_id):
        raise ConflictError("本人只同意在指定的个人事件中重现这段回忆。")
    if (session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}
            or (owner in session.participant_attendance
                and session.participant_attendance[owner].status != ParticipantAttendanceStatus.PRESENT)):
        raise ValueError("等开场了、本人也在的时候再用。")
    _store(service, session, owner, memory.recall(event.event_id), writer=session.keeper_id, now=event.created_at)


def change_memory(
    service: SessionService, session_id: str, *, version: int, actor: str, owner: str,
    choice: str, revision: str = "", question: str = "", subject: str = "", detail: str = "", narration: str = "",
    recall_plan_id: str | None = None,
) -> None:
    if not service.has_role_isolation(session_id):
        raise PermissionError("请使用独立身份进入本团。")
    session = service.repository.get(session_id)
    if session is None:
        raise LookupError("没有找到这个团。")
    service._resolve_mutation_expected_version(session, version, language=session.language_preference)
    if session.status == SessionStatus.COMPLETED:
        raise ConflictError("本场已结束，不能再改动回忆。")
    if owner not in {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}:
        raise PermissionError("请重新选调查员。")
    if choice in {"ask", "recall"}:
        service._authorize_operator(session, operator_id=actor, language=session.language_preference)
    elif actor != owner or choice not in {"offer", "decline"}:
        raise PermissionError("想不想得起来由本人决定。")

    current = session.personal_memories.get(owner)
    now = datetime.now(timezone.utc)
    if choice == "ask":
        if current:
            raise ConflictError("本场已经问过这名调查员。")
        if recall_plan_id is not None and not memory_window_open(session, owner, recall_plan_id):
            raise ConflictError("没有这段伏笔，或已经错过了，请重新选。")
        invitation = PersonalMemory.ask(question, recall_plan_id=recall_plan_id)
        _store(service, session, owner, invitation, writer=actor, now=now)
    elif not current or current.revision != revision:
        raise ConflictError("这段回忆改过了，请再看一眼。")
    elif choice == "recall":
        if not 1 <= len(narration.strip()) <= 1200:
            raise ValueError("请写下 1 至 1200 字的现场叙事。")
        event = SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=actor, actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[owner],
            text=narration.strip(), structured_payload={"type": MEMORY_RECALL},
            is_authoritative=True, language_preference=session.language_preference, created_at=now,
        )
        link_recall(service, session, owner, revision, event)
        session.timeline.append(event)
    else:
        if choice == "offer" and current.recall_plan_id and not memory_window_open(session, owner, current.recall_plan_id):
            raise ConflictError("这次邀请已经结束，不再接收回忆。")
        updated = current.respond(decline=choice == "decline", subject=subject, detail=detail)
        _store(service, session, owner, updated, writer=actor, now=now)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="personal_memory",
                          language=session.language_preference)
