from __future__ import annotations

from typing import NamedTuple, TypedDict

from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.canonical_state import (
    CanonicalSceneGateStatus,
    CanonicalVisibilityScope,
    NpcRuntimeState,
)
from coc_runner.domain.clue_discovery import ClueDiscoveryOutcomeKind
from coc_runner.domain.models import (
    AuthoritativeAction, ParticipantAttendanceStatus, ParticipantKind, SceneState, SessionState, SessionStatus,
    VisibilityScope,
)
from coc_runner.domain.scene_knowledge import has_manual_entry_permission
from coc_runner.domain.timed_plot import TimedPlotEntry


def investigator_scene(session: SessionState, actor_id: str) -> SceneState:
    if actor_id not in {participant.actor_id for participant in session.participants}:
        raise ValueError("investigator_scene_unknown_actor")
    return session.investigator_scenes.get(actor_id, session.current_scene).model_copy(deep=True)


def investigators_at_scene(session: SessionState, scene_id: str | None = None) -> tuple[str, ...]:
    target = scene_id or session.current_scene.scene_id
    return tuple(
        participant.actor_id for participant in session.participants
        if investigator_scene(session, participant.actor_id).scene_id == target
    )


def present_investigators_at_scene(session: SessionState, scene_id: str) -> list[str]:
    return [actor for actor in investigators_at_scene(session, scene_id)
            if actor not in session.participant_attendance
            or session.participant_attendance[actor].status == ParticipantAttendanceStatus.PRESENT]


def personal_timed_plot_recipients(session: SessionState, entry: TimedPlotEntry) -> list[str]:
    witnesses = set(present_investigators_at_scene(session, entry.scene_id)) if entry.scene_id is not None else None
    return [
        actor for participant in session.participants
        if participant.kind == ParticipantKind.HUMAN
        and (actor := participant.actor_id) not in entry.personal_receipts
        and (actor not in session.participant_attendance
             or session.participant_attendance[actor].status == ParticipantAttendanceStatus.PRESENT)
        and (witnesses is None or actor in witnesses)
    ]


class SceneEventAudience(TypedDict):
    visibility_scope: VisibilityScope
    visible_to: list[str]


class _SceneConflict(NamedTuple):
    engaged: set[str]
    observers: list[str] | None
    movement_error: str


def _active_conflicts(session: SessionState) -> list[_SceneConflict]:
    groups: list[_SceneConflict] = []
    combat = session.combat_context
    if combat is not None and combat.status == CombatStatus.ACTIVE:
        groups.append(_SceneConflict(
            {*combat.participant_actor_ids, *(entry.actor_id for entry in combat.turn_order), *combat.selected_npc_ids},
            combat.observer_actor_ids,
            "keeper_scene_transition_combat_active",
        ))
    chase = session.chase_context
    if chase is not None and chase.status in {
        ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        groups.append(_SceneConflict(
            ({chase.quarry_id, *(pursuer.actor_id for pursuer in chase.pursuers)} - set(chase.withdrawn_actor_ids)),
            chase.observer_actor_ids,
            "keeper_scene_transition_chase_active",
        ))
    return groups


def investigator_movement_blocker(
    session: SessionState, *, actor_ids: tuple[str, ...], target_scene_id: str,
) -> str | None:
    """Separate groups can travel; entering/leaving an ongoing conflict needs its own workflow."""
    selected = set(actor_ids)
    # Keeper focus is anchored while a conflict is open. Include roster locations too,
    # so an inconsistent/legacy split save cannot move a conflict participant indirectly.
    participant_ids = {person.actor_id for person in session.participants}
    npc_runtime = session.canonical_state.npc_runtime if session.canonical_state else {}
    for engaged, _, code in _active_conflicts(session):
        conflict_scenes = {session.current_scene.scene_id}
        conflict_scenes.update(investigator_scene(session, actor).scene_id
            for actor in engaged if actor in participant_ids)
        conflict_scenes.update(npc_runtime[actor].active_scene_id
            for actor in engaged if actor in npc_runtime and npc_runtime[actor].active_scene_id is not None)
        if (selected.intersection(engaged) or target_scene_id in conflict_scenes
                or any(investigator_scene(session, actor).scene_id in conflict_scenes for actor in actor_ids)):
            return code
    if any(state.pending_damage_context is not None
           for actor, state in session.character_states.items() if actor in selected):
        return "keeper_scene_transition_pending_damage"
    return None


def can_confirm_local_outcome_during_conflict(session: SessionState, scene_id: str) -> bool:
    """Require a recorded split and a consistent, anchored conflict roster."""
    groups = _active_conflicts(session)
    if not groups:
        return False
    focus_id = session.current_scene.scene_id
    witnesses = tuple(present_investigators_at_scene(session, scene_id))
    locations = session.investigator_scenes
    if not witnesses or scene_id == focus_id or any(actor not in locations for actor in witnesses):
        return False
    if investigator_movement_blocker(session, actor_ids=witnesses, target_scene_id=scene_id):
        return False

    investigators = {participant.actor_id for participant in session.participants}
    npc_runtime = session.canonical_state.npc_runtime if session.canonical_state else {}
    for engaged, observers, _ in groups:
        anchored = engaged & investigators
        if not anchored or not observers or not anchored.issubset(observers):
            return False
        if any(actor not in locations or locations[actor].scene_id != focus_id for actor in anchored):
            return False
        if any(npc_runtime[actor].active_scene_id not in {None, focus_id} for actor in engaged & npc_runtime.keys()):
            return False
    return True


def player_declaration_audience(
    session: SessionState, actor_id: str, *, private_to_keeper: bool = False,
) -> SceneEventAudience:
    """Freeze witnesses, allowing the player to narrow a declaration to themselves."""
    scene = investigator_scene(session, actor_id)
    if private_to_keeper:
        return {"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "visible_to": [actor_id]}
    if not session.investigator_scenes:
        return {"visibility_scope": VisibilityScope.PUBLIC, "visible_to": []}
    return {
        "visibility_scope": VisibilityScope.SHARED_SUBSET,
        "visible_to": list(investigators_at_scene(session, scene.scene_id)),
    }


def scene_event_audience(
    session: SessionState, *, scene_id: str | None = None,
) -> SceneEventAudience:
    """Freeze witnesses at the selected place, never recompute historical audiences."""
    witnesses = list(investigators_at_scene(session, scene_id))
    if not witnesses:
        return {"visibility_scope": VisibilityScope.KP_ONLY, "visible_to": []}
    if len(witnesses) == len(session.participants):
        return {"visibility_scope": VisibilityScope.PUBLIC, "visible_to": []}
    return {"visibility_scope": VisibilityScope.SHARED_SUBSET, "visible_to": witnesses}


def clue_discovery_audience(
    source_action: AuthoritativeAction,
    outcome: ClueDiscoveryOutcomeKind,
    *,
    audience_expansion_confirmed: bool = False,
    recipient_actor_ids: tuple[str, ...] = (),
    participant_actor_ids: tuple[str, ...] = (),
) -> SceneEventAudience:
    """Keep investigation results scoped unless the Keeper explicitly publishes them."""
    if outcome == ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS:
        recipients = list(recipient_actor_ids)
        if (any(not isinstance(actor, str) or not actor.strip() or actor != actor.strip()
                or len(actor) > 80 for actor in recipients)
                or not 2 <= len(recipients) <= 4 or len(set(recipients)) != len(recipients)
                or source_action.actor_id not in recipients
                or not set(recipients).issubset(participant_actor_ids)
                or source_action.visibility_scope not in {
                    VisibilityScope.PUBLIC, VisibilityScope.SHARED_SUBSET, VisibilityScope.INVESTIGATOR_PRIVATE,
                }
                or (source_action.visibility_scope == VisibilityScope.SHARED_SUBSET
                    and source_action.actor_id not in source_action.visible_to)):
            raise ValueError("clue_discovery_recipients_invalid")
        original = (
            set(participant_actor_ids) if source_action.visibility_scope == VisibilityScope.PUBLIC
            else {source_action.actor_id} if source_action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
            else set(source_action.visible_to) if source_action.visibility_scope == VisibilityScope.SHARED_SUBSET
            else set()
        )
        if not set(recipients).issubset(original) and not audience_expansion_confirmed:
            raise ValueError("clue_discovery_audience_expansion_unconfirmed")
        return {"visibility_scope": VisibilityScope.SHARED_SUBSET, "visible_to": recipients}
    if recipient_actor_ids:
        raise ValueError("clue_discovery_recipients_invalid")
    if outcome == ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY:
        if source_action.visibility_scope != VisibilityScope.PUBLIC and not audience_expansion_confirmed:
            raise ValueError("clue_discovery_audience_expansion_unconfirmed")
        return {"visibility_scope": VisibilityScope.PUBLIC, "visible_to": []}
    if outcome == ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR:
        return {"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "visible_to": [source_action.actor_id]}
    if outcome == ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP:
        witnesses = list(dict.fromkeys(source_action.visible_to))
        if (
            source_action.visibility_scope != VisibilityScope.SHARED_SUBSET
            or len(witnesses) < 2
            or source_action.actor_id not in witnesses
        ):
            raise ValueError("clue_discovery_original_group_required")
        return {"visibility_scope": VisibilityScope.SHARED_SUBSET, "visible_to": witnesses}
    return {
        "visibility_scope": source_action.visibility_scope,
        "visible_to": list(source_action.visible_to),
    }


def npc_interaction_audience(
    session: SessionState,
    source_action: AuthoritativeAction,
    npc_runtime: NpcRuntimeState,
) -> SceneEventAudience:
    if not npc_runtime.known_to_investigators:
        return {"visibility_scope": VisibilityScope.KP_ONLY, "visible_to": []}
    if source_action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE:
        if (npc_runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET
                and source_action.actor_id not in npc_runtime.visible_to):
            return {"visibility_scope": VisibilityScope.KP_ONLY, "visible_to": []}
        return {"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "visible_to": [source_action.actor_id]}
    if npc_runtime.visibility_scope != CanonicalVisibilityScope.SHARED_SUBSET:
        return {
            "visibility_scope": source_action.visibility_scope,
            "visible_to": list(source_action.visible_to),
        }
    original_audience = (
        source_action.visible_to
        if source_action.visibility_scope == VisibilityScope.SHARED_SUBSET
        else [participant.actor_id for participant in session.participants]
    )
    known_witnesses = [actor_id for actor_id in original_audience if actor_id in npc_runtime.visible_to]
    if not known_witnesses:
        return {"visibility_scope": VisibilityScope.KP_ONLY, "visible_to": []}
    return {"visibility_scope": VisibilityScope.SHARED_SUBSET, "visible_to": known_witnesses}


def plan_investigator_locations(
    session: SessionState,
    *,
    actor_ids: tuple[str, ...],
    target_scene_id: str,
    visible_title: str | None = None,
    visible_summary: str | None = None,
    keeper_override_confirmed: bool = False,
    confirmed_travel_actor_ids: frozenset[str] = frozenset(),
) -> dict[str, SceneState]:
    """Build a complete replacement without moving peers or revealing scene truth."""
    participant_ids = {participant.actor_id for participant in session.participants}
    if not actor_ids or len(actor_ids) != len(set(actor_ids)):
        raise ValueError("investigator_scene_invalid_selection")
    if not set(actor_ids).issubset(participant_ids):
        raise ValueError("investigator_scene_unknown_actor")
    target = next(
        (scene for scene in session.scenario.scenes if scene.scene_id == target_scene_id),
        None,
    )
    if target is None:
        raise ValueError("investigator_scene_unknown_scene")
    gate = (
        session.canonical_state.scene_gate_runtime.get(target_scene_id)
        if session.canonical_state is not None else None
    )
    accessible = (
        gate.status in {CanonicalSceneGateStatus.AVAILABLE, CanonicalSceneGateStatus.COMPLETED}
        if gate is not None else target.revealed
    )
    if not accessible and not keeper_override_confirmed:
        if (session.status != SessionStatus.ACTIVE or not set(actor_ids) <= confirmed_travel_actor_ids
                or not all(has_manual_entry_permission(session, target, actor_id) for actor_id in actor_ids)):
            raise ValueError("investigator_scene_gate_locked")
    title = (visible_title or "").strip()
    summary = (visible_summary or "").strip()
    if target.visibility_scope == VisibilityScope.PUBLIC:
        title = title or target.title
        summary = summary or target.summary
    elif not title or not summary:
        raise ValueError("investigator_scene_private_framing_required")
    placement = SceneState(
        scene_id=target_scene_id,
        title=title,
        summary=summary,
        phase=target.phase if target.visibility_scope == VisibilityScope.PUBLIC else "investigation",
    )
    # Materialize peers too: a later change of Keeper focus cannot drag them along.
    locations = {
        participant.actor_id: investigator_scene(session, participant.actor_id)
        for participant in session.participants
    }
    if all(locations[actor_id] == placement for actor_id in actor_ids):
        raise ValueError("investigator_scene_already_there")
    for actor_id in actor_ids:
        locations[actor_id] = placement.model_copy(deep=True)
    return locations
