from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.document_consultation import (
    MAX_STEPS, ConsultationStep, Counterquote, OriginalQuote, advance_consultation, consultation_history,
    may_pass, personal_observations,
)
from coc_runner.domain.models import AuditActionType, ParticipantKind
from coc_runner.domain.notebook_communication import MAX_COMMUNICATIONS
from coc_runner.domain.scenario_handouts import investigator_originals

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def submit_consultation(
    service: SessionService, session_id: str, step: ConsultationStep, *, version: int, keeper: bool,
) -> None:
    if not service.has_role_isolation(session_id):
        raise PermissionError("摘句求助需要以本人身份加入。")
    session = service._notebook_share_context(session_id, version)
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    if keeper:
        service._authorize_operator(session, operator_id=step.actor, language=session.language_preference)
    elif step.actor not in humans:
        raise PermissionError("请用本人身份处理摘句求助。")
    if keeper != (step.choice in {"show", "reject", "relay", "return"}):
        raise PermissionError("请核对本次操作与身份。")

    threads = consultation_history(session)
    current = threads.get(step.thread)
    if not step.passage and (not current or step.choice not in current.choices(step.actor, session.keeper_id)):
        raise ValueError("没有可处理的摘句求助，请刷新后核对。")
    if current and step.choice in {"show", "relay", "reply"} and not may_pass(session, current):
        raise ValueError("请在双方都能当面交流时再试；出示前还需要核对原件。")
    uses_original = isinstance(step.counterquote, OriginalQuote) or (step.passage and not step.passage.observed_at)
    originals = investigator_originals(session, step.actor) if uses_original else {}
    citing = isinstance(step.counterquote, Counterquote) or (step.passage and step.passage.observed_at)
    observations = personal_observations(session, step.actor) if citing else {}
    thread = advance_consultation(threads, step, session.keeper_id, humans, originals, observations)
    if step.passage and not may_pass(session, thread):
        raise ValueError("只有在场且能当面交流的两人可发起摘句求助。")

    # Keep a slot for ending each outstanding request, including declining after a returned answer.
    reserved = sum({"pending": 3, "open": 1, "answering": 2}.get(t.status, 0) for t in threads.values())
    if len(session.document_consultations) + 1 + reserved > MAX_STEPS:
        raise ValueError("本场摘句记录空间不足，已保留旧记录。")
    now = datetime.now(timezone.utc)
    receipt = None
    if step.choice in {"show", "relay"}:
        receipt = thread.receipt(session, step, now)
        if any(len(session.notebook_communications.get(a, [])) >= MAX_COMMUNICATIONS for a in thread.audience):
            raise ValueError("一方的交流记录已满，未向任何人交付。")
        for actor in thread.audience:
            session.notebook_communications.setdefault(actor, []).append(receipt.model_copy(deep=True))
    session.document_consultations.append(step)
    service._append_audit_log(
        session, action=AuditActionType.DOCUMENT_CONSULTATION, actor_id=step.actor,
        subject_id=thread.identity, current_time=now, details=step.evidence(receipt),
    )
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="document_consultation",
                          language=session.language_preference)
