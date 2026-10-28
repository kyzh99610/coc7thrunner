from __future__ import annotations

from collections import Counter

from coc_runner.domain.clue_discovery import (
    ClueDiscoveryOutcomeKind,
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
)
from coc_runner.domain.clue_correction import CLUE_CORRECTION, MAX_CLUE_CORRECTION_TEXT
from coc_runner.domain.models import (
    ActorType,
    AuditActionType,
    ArchivedInvestigationFinding,
    AuthoritativeActionSource,
    EventType,
    SessionState,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.investigator_location import clue_discovery_audience
from coc_runner.domain.secrets import is_clue_known_to_investigator, is_visible_to_viewer


def _scoped_corrections(
    session: SessionState, actor_id: str, event_counts: Counter[str],
) -> dict[str, tuple[int, str]]:
    """Only annotate with a linked, visible, current Keeper correction, never hidden clue text."""
    clue_counts = Counter(clue.clue_id for clue in session.scenario.clues)
    clues = {clue.clue_id: clue for clue in session.scenario.clues if clue_counts[clue.clue_id] == 1
             and is_clue_known_to_investigator(clue, actor_id=actor_id)}
    audit = [entry for entry in session.audit_log if entry.action == AuditActionType.KEEPER_LIVE_CONTROL
             and entry.actor_id == session.keeper_id and entry.details.get("control_type") == CLUE_CORRECTION]
    audit_counts = Counter(entry.details.get("event_id") for entry in audit)
    by_event = {entry.details.get("event_id"): entry for entry in audit}
    corrections: dict[str, tuple[int, str]] = {}
    for index, event in enumerate(session.timeline):
        payload = event.structured_payload
        clue_id = payload.get("clue_id")
        clue = clues.get(clue_id) if isinstance(clue_id, str) else None
        proof = by_event.get(event.event_id)
        if (clue is None or proof is None or event_counts[event.event_id] != 1 or audit_counts[event.event_id] != 1
                or event.event_type != EventType.MANUAL_ACTION or event.actor_id != session.keeper_id
                or event.actor_type != ActorType.KEEPER or not event.is_authoritative or event.hallucination_flag
                or payload.get("type") != CLUE_CORRECTION or payload.get("text") != clue.text
                or not 0 < len(clue.text) <= MAX_CLUE_CORRECTION_TEXT or proof.subject_id != clue_id
                or proof.details.get("text") != clue.text or proof.created_at != event.created_at
                or not is_visible_to_viewer(visibility_scope=event.visibility_scope, visible_to=event.visible_to,
                    viewer_id=actor_id, viewer_role=ViewerRole.INVESTIGATOR)):
            continue
        text = " ".join(clue.text.split())
        corrections[clue_id] = (index, text if len(text) <= 600 else text[:599].rstrip() + "…")
    return corrections


def archive_investigation_findings(
    session: SessionState, *, actor_id: str,
) -> list[ArchivedInvestigationFinding]:
    """Carry reviewed visible narration, never the underlying hidden clue/action."""
    actions = {
        action.canonical_event_id: action
        for action in session.authoritative_actions
        if action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.actor_id == session.keeper_id
        and action.invalidated_by_rollback_version is None
        and action.structured_action.get("type") == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
    }
    event_counts = Counter(event.event_id for event in session.timeline)
    corrections = _scoped_corrections(session, actor_id, event_counts)
    action_counts = Counter(
        action.canonical_event_id for action in session.authoritative_actions
        if action.invalidated_by_rollback_version is None
    )
    source_actions = {action.action_id: action for action in session.authoritative_actions}
    findings: list[ArchivedInvestigationFinding] = []
    for event_index, event in enumerate(session.timeline):
        action = actions.get(event.event_id)
        payload = event.structured_payload
        if (
            action is None
            or event_counts[event.event_id] != 1
            or action_counts[event.event_id] != 1
            or event.event_type != EventType.MANUAL_ACTION
            or event.actor_type != ActorType.KEEPER
            or event.actor_id != session.keeper_id
            or not event.is_authoritative
            or event.hallucination_flag
            or event.visibility_scope == VisibilityScope.KP_ONLY
            or payload.get("type") != KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
            or payload.get("keeper_decided") is not True
            or not is_visible_to_viewer(
                visibility_scope=event.visibility_scope,
                visible_to=event.visible_to,
                viewer_id=actor_id,
                viewer_role=ViewerRole.INVESTIGATOR,
            )
        ):
            continue
        # A linked final action must agree with the public-safe event projection.
        keys = ("outcome", "result_narration", "source_actor_id",
                "source_player_action_ids", "rule_check_receipt_action_id", "recipient_actor_ids")
        if any(payload.get(key) != action.structured_action.get(key) for key in keys):
            continue
        summary = payload.get("result_narration")
        if not isinstance(summary, str) or not summary.strip() or len(summary) > 600:
            continue
        try:
            outcome = ClueDiscoveryOutcomeKind(payload.get("outcome"))
        except (ValueError, TypeError):
            continue
        source_ids = payload.get("source_player_action_ids")
        if not isinstance(source_ids, list) or len(source_ids) != 1 or not isinstance(source_ids[0], str):
            continue
        source = source_actions.get(source_ids[0])
        if (source is None or source.invalidated_by_rollback_version is not None
                or source.source_type != AuthoritativeActionSource.HUMAN_PLAYER
                or source.actor_type != ActorType.INVESTIGATOR
                or source.actor_id != payload.get("source_actor_id")):
            continue
        recipients = action.structured_action.get("recipient_actor_ids") or []
        if not isinstance(recipients, list):
            continue
        try:
            audience = clue_discovery_audience(
                source, outcome,
                audience_expansion_confirmed=action.structured_action.get("audience_expansion_confirmed") is True,
                recipient_actor_ids=tuple(recipients),
                participant_actor_ids=tuple(person.actor_id for person in session.participants),
            )
        except ValueError:
            continue
        if (event.visibility_scope != audience["visibility_scope"]
                or set(event.visible_to) != set(audience["visible_to"])):
            continue
        correction = corrections.get(action.structured_action.get("clue_id"))
        findings.append(ArchivedInvestigationFinding(
            source_event_id=event.event_id,
            outcome=outcome,
            summary=summary,
            correction_summary=correction[1] if correction is not None and correction[0] > event_index else None,
            shared_with_party=event.visibility_scope == VisibilityScope.PUBLIC,
        ))
    return findings
