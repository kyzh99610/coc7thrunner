from __future__ import annotations

from coc_runner.domain.canonical_state import CanonicalSceneGateSource, CanonicalSceneGateStatus
from coc_runner.domain.clue_discovery import (
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
    ClueDiscoveryOutcomeKind,
)
from coc_runner.domain.models import (
    ActorType, EventType, ParticipantKind, SessionState, SessionStatus, ViewerRole, VisibilityScope,
)
from coc_runner.domain.scenario_runtime import scene_entry_source
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator
from coc_runner.domain.secrets import is_clue_known_to_investigator, is_visible_to_viewer


_FULL_OUTCOMES = {
    ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY,
    ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP,
    ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS,
    ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR,
}


def discovery_route_recipients(session: SessionState, event_id: str) -> dict[str, tuple[str, ...]]:
    """Offer an introduction only to witnesses who already know all entry clues."""
    if session.status != SessionStatus.ACTIVE:
        return {}
    event = next((item for item in session.timeline if item.event_id == event_id), None)
    if (event is None or not event.is_authoritative or event.event_type != EventType.MANUAL_ACTION
            or event.actor_type != ActorType.KEEPER or event.actor_id != session.keeper_id):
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
    if not witnesses:
        return {}
    clues = {clue.clue_id: clue for clue in session.scenario.clues}
    introductions: dict[str, tuple[str, ...]] = {}
    for scene in session.scenario.scenes:
        if scene.visibility_scope != VisibilityScope.PUBLIC or clue_id not in scene.entry_clue_ids:
            continue
        gate = session.canonical_state.scene_gate_runtime.get(scene.scene_id)
        if gate is None or gate.status not in {CanonicalSceneGateStatus.AVAILABLE, CanonicalSceneGateStatus.COMPLETED}:
            continue
        source, required_clue_ids = scene_entry_source(scene, session.scenario)
        if source != CanonicalSceneGateSource.CLUE_DISCOVERY:
            continue
        eligible = tuple(actor for actor in witnesses
                         if not is_scene_known_to_investigator(scene, actor)
                         and all(is_clue_known_to_investigator(clues[ref], actor_id=actor)
                                 for ref in required_clue_ids))
        if eligible:
            introductions[scene.scene_id] = eligible
    return introductions
