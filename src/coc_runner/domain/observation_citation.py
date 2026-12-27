"""Bind a private declaration to a reviewed pair without copying the exchange into the timeline."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from coc_runner.domain.document_consultation import Consultation
    from coc_runner.domain.models import SessionState


def can_cite(thread: Consultation | None, actor: str) -> bool:
    return bool(thread and actor in thread.audience and thread.status == "answered"
                and thread.passage.observed_at and thread.counterquote)


def validate_citations(session: SessionState, threads: dict[str, Consultation]) -> None:
    from coc_runner.domain.models import (
        ActionEffects, ActorType, AuditActionType, AuthoritativeActionSource, EventType, VisibilityScope,
    )
    from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF

    citations = session.observation_citations
    records = [(i, r) for i, r in enumerate(session.audit_log) if r.action == AuditActionType.OBSERVATION_CITED]
    if not citations and not records:
        return
    actions = {a.action_id: a for a in session.authoritative_actions}
    events = {e.event_id: e for e in session.timeline}
    if any(r.action == AuditActionType.ROLLBACK for r in session.audit_log):
        # Rollback keeps the audit trail but removes declarations from the abandoned branch.
        records = [(i, r) for i, r in records if r.subject_id in actions]
    if len(records) != len(citations) or {r.subject_id for _, r in records} != citations.keys():
        raise ValueError("现场对照引用记录不完整。")
    relays = {step.step_id: step.thread for step in session.document_consultations if step.choice == "relay"}
    delivered = {relays[r.details["step_id"]]: i for i, r in enumerate(session.audit_log)
                 if r.action == AuditActionType.DOCUMENT_CONSULTATION and r.details.get("step_id") in relays}
    for index, record in records:
        source = actions.get(record.subject_id)
        thread = citations[record.subject_id]
        if (not source or not can_cite(threads.get(thread), source.actor_id)
                or record.details != {"thread": thread} or record.actor_id != source.actor_id
                or record.created_at != source.created_at or delivered.get(thread, index) >= index
                or source.source_type != AuthoritativeActionSource.HUMAN_PLAYER
                or source.actor_type != ActorType.INVESTIGATOR
                or source.structured_action != {"type": "free_text_action", PLAYER_DECLARATION_ROLE_PROOF: True}
                or source.effects != ActionEffects()
                or source.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE
                or source.visible_to != [source.actor_id] or source.applied_effects or source.applied_beat_transitions):
            raise ValueError("只有参与对照的调查员才能在双方记录交付后私下引用。")
        event = events.get(source.canonical_event_id)
        if (not event or not event.is_authoritative or event.event_type != EventType.PLAYER_ACTION
                or event.created_at != source.created_at or event.actor_id != source.actor_id
                or event.visibility_scope != source.visibility_scope or event.visible_to != source.visible_to
                or event.text != source.text or event.structured_payload.get("authoritative_action_id") != source.action_id):
            raise ValueError("现场对照声明与原始事件不符。")
