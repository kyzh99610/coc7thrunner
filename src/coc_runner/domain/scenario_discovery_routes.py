from __future__ import annotations

from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.clue_discovery import (
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
    ClueDiscoveryOutcomeKind,
)
from coc_runner.domain.models import (
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE, ActorType, AuthoritativeActionSource, EventType, ParticipantKind,
    SessionEvent, SessionState, SessionStatus, ViewerRole, VisibilityScope,
)
from coc_runner.domain.scenario_runtime import satisfied_scene_clue_routes
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator
from coc_runner.domain.secrets import is_clue_known_to_investigator, is_visible_to_viewer


_FULL_OUTCOMES = {
    ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY,
    ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP,
    ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS,
    ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR,
}


def discovery_route_recipients(session: SessionState, event_id: str) -> dict[str, tuple[str, ...]]:
    """Offer an introduction only to witnesses who each know a complete evidence route."""
    event = _keeper_receipt(session, event_id)
    if event is None:
        return {}
    payload = event.structured_payload
    clue_id = payload.get("clue_id")
    outcome = payload.get("outcome")
    if (payload.get("type") != KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
            or not isinstance(outcome, str) or outcome not in _FULL_OUTCOMES
            or not isinstance(clue_id, str)):
        return {}
    witnesses = [person.actor_id for person in session.participants
                 if person.kind == ParticipantKind.HUMAN and is_visible_to_viewer(
                     visibility_scope=event.visibility_scope, visible_to=event.visible_to,
                     viewer_id=person.actor_id, viewer_role=ViewerRole.INVESTIGATOR,
                 )]
    return _route_recipients(session, clue_id, witnesses)


def clue_share_route_recipients(session: SessionState, event_id: str) -> dict[str, tuple[str, ...]]:
    """Resolve a saved delivery, not an inbound request or the sender's knowledge."""
    event = _keeper_receipt(session, event_id)
    if event is None or event.visibility_scope != VisibilityScope.SHARED_SUBSET:
        return {}
    payload = event.structured_payload
    if payload.get("type") != KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE or payload.get("decision") != "approve":
        return {}
    clue_id, recipients = payload.get("clue_id"), payload.get("target_actor_ids")
    source = payload.get("source_actor_id")
    if (not isinstance(clue_id, str) or not isinstance(source, str) or not isinstance(recipients, list)
            or not recipients or any(not isinstance(actor, str) for actor in recipients)
            or len(set(recipients)) != len(recipients) or source in recipients
            or set(event.visible_to) != {source, *recipients}):
        return {}
    action_id = payload.get("authoritative_action_id")
    action = next((item for item in session.authoritative_actions if item.action_id == action_id), None)
    if (action is None or action.invalidated_by_rollback_version is not None or action.actor_id != session.keeper_id
            or action.actor_type != ActorType.KEEPER or action.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
            or action.visibility_scope != event.visibility_scope or set(action.visible_to) != set(event.visible_to)
            or any(action.structured_action.get(key) != payload.get(key) for key in (
                "type", "decision", "clue_id", "target_actor_ids", "source_actor_id", "clue_share_request_action_id",
            ))
            or not any(effect.clue_id == clue_id and effect.visibility_scope == VisibilityScope.SHARED_SUBSET
                       and set(effect.add_visible_to) == set(recipients) for effect in action.effects.clue_state_effects)):
        return {}
    humans = {person.actor_id for person in session.participants if person.kind == ParticipantKind.HUMAN}
    return _route_recipients(session, clue_id, [actor for actor in recipients if actor in humans])


def _keeper_receipt(session: SessionState, event_id: str) -> SessionEvent | None:
    if session.status != SessionStatus.ACTIVE:
        return None
    event = next((item for item in session.timeline if item.event_id == event_id), None)
    if (event is None or not event.is_authoritative or event.event_type != EventType.MANUAL_ACTION
            or event.actor_type != ActorType.KEEPER or event.actor_id != session.keeper_id):
        return None
    return event


def _route_recipients(session: SessionState, clue_id: str, candidates: list[str]) -> dict[str, tuple[str, ...]]:
    if not candidates:
        return {}
    clues = {clue.clue_id: clue for clue in session.scenario.clues}
    introductions: dict[str, tuple[str, ...]] = {}
    for scene in session.scenario.scenes:
        if scene.visibility_scope != VisibilityScope.PUBLIC:
            continue
        gate = session.canonical_state.scene_gate_runtime.get(scene.scene_id)
        if gate is None or gate.status not in {CanonicalSceneGateStatus.AVAILABLE, CanonicalSceneGateStatus.COMPLETED}:
            continue
        routes = tuple(route for route in satisfied_scene_clue_routes(scene, session.scenario) if clue_id in route)
        if not routes:
            continue
        eligible = tuple(actor for actor in candidates
                         if not is_scene_known_to_investigator(scene, actor)
                         and any(all(is_clue_known_to_investigator(clues[ref], actor_id=actor) for ref in route)
                                 for route in routes))
        if eligible:
            introductions[scene.scene_id] = eligible
    return introductions
