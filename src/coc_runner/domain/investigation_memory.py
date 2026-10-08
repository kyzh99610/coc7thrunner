from __future__ import annotations

from collections import Counter

from coc_runner.domain.clue_discovery import (
    ClueDiscoveryOutcomeKind,
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
)
from coc_runner.domain.models import (
    ActorType,
    ArchivedInvestigationFinding,
    AuthoritativeActionSource,
    EventType,
    SessionState,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.investigator_location import clue_discovery_audience
from coc_runner.domain.secrets import is_visible_to_viewer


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
    action_counts = Counter(
        action.canonical_event_id for action in session.authoritative_actions
        if action.invalidated_by_rollback_version is None
    )
    source_actions = {action.action_id: action for action in session.authoritative_actions}
    findings: list[ArchivedInvestigationFinding] = []
    for event in session.timeline:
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
                "source_player_action_ids", "rule_check_receipt_action_id")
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
        try:
            audience = clue_discovery_audience(
                source, outcome,
                audience_expansion_confirmed=action.structured_action.get("audience_expansion_confirmed") is True,
            )
        except ValueError:
            continue
        if (event.visibility_scope != audience["visibility_scope"]
                or set(event.visible_to) != set(audience["visible_to"])):
            continue
        findings.append(ArchivedInvestigationFinding(
            source_event_id=event.event_id,
            outcome=outcome,
            summary=summary,
            shared_with_party=event.visibility_scope == VisibilityScope.PUBLIC,
        ))
    return findings
