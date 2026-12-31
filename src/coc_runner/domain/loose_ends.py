"""What the table has not found yet, and how long it has gone without a step forward. For the Keeper only."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    AuthoritativeActionSource, ClueProgressState, ParticipantKind, ScenarioClue, SessionState, SessionStatus,
)
from coc_runner.domain.player_declaration import withdrawn_player_action_ids
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.turn_evidence import PLAYER_DECLARATION_ACTION_TYPE

_STEPS = {"keeper_scene_transition", "investigator_scene_assignment", "resolve_clue_discovery", "reveal_clue"}


@dataclass(frozen=True, slots=True)
class Lead:
    """One thing still worth finding."""

    clue: ScenarioClue
    here: tuple[str, ...]  # Investigators standing where it can be found.
    places: tuple[str, ...]
    closed_places: tuple[str, ...]
    known_to: tuple[str, ...]  # Those who have it already while the others do not.


def _investigators(session: SessionState) -> list[str]:
    absent = {actor for actor, record in session.participant_attendance.items() if record.status == "absent"}
    return [person.actor_id for person in session.participants if person.kind == ParticipantKind.HUMAN
            and person.actor_id not in absent and not (
                (state := session.character_states.get(person.actor_id)) and state.death_confirmed)]


def leads(session: SessionState) -> list[Lead]:
    """Core clues first, and what is within reach before what is behind a closed door."""
    people = _investigators(session)
    standing = {actor: investigator_scene(session, actor).scene_id for actor in people}
    gates = session.canonical_state.scene_gate_runtime if session.canonical_state else {}

    def open_now(scene_id: str, revealed: bool) -> bool:
        gate = gates.get(scene_id)
        return gate.status != CanonicalSceneGateStatus.LOCKED if gate else revealed

    found: list[Lead] = []
    for clue in session.scenario.clues:
        known = tuple(actor for actor in people if is_clue_known_to_investigator(clue, actor_id=actor))
        unseen = clue.status in {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
        if not unseen and len(known) == len(people):
            continue
        scenes = [scene for scene in session.scenario.scenes if clue.clue_id in scene.linked_clue_ids]
        found.append(Lead(
            clue=clue, here=tuple(actor for actor, scene_id in standing.items() if scene_id in {s.scene_id for s in scenes}),
            places=tuple(s.title for s in scenes if open_now(s.scene_id, s.revealed)),
            closed_places=tuple(s.title for s in scenes if not open_now(s.scene_id, s.revealed)),
            known_to=() if unseen else known,
        ))
    return sorted(found, key=lambda lead: (bool(lead.known_to), not lead.clue.core_clue_flag, not lead.here, not lead.places))


def last_step(session: SessionState) -> datetime | None:
    """When the table last found something, went somewhere new or reached a goal."""
    moments = [clue.last_updated_at for clue in session.scenario.clues if clue.status != ClueProgressState.UNDISCOVERED]
    moments += [record.completed_at for record in session.progress_state.completed_objective_history]
    moments += [event.created_at for event in session.timeline if event.structured_payload.get("control_type") in _STEPS]
    moments += [action.created_at for action in session.authoritative_actions
                if action.applied_beat_transitions and action.invalidated_by_rollback_version is None]
    return max(moments, default=None)


def quiet_declarations(session: SessionState) -> int:
    """How many things players have tried since that step."""
    last, withdrawn = last_step(session), withdrawn_player_action_ids(session)
    return sum(
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER and action.invalidated_by_rollback_version is None
        and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE and action.action_id not in withdrawn
        and (last is None or action.created_at > last)
        for action in session.authoritative_actions)


def seems_stuck(session: SessionState) -> bool:
    if session.status != SessionStatus.ACTIVE or not any(
            lead.clue.status == ClueProgressState.UNDISCOVERED for lead in leads(session)):
        return False
    if session.combat_context and session.combat_context.status == "active":
        return False
    if session.chase_context and session.chase_context.status in {"setup", "active", "awaiting_keeper_resolution"}:
        return False
    return quiet_declarations(session) >= max(4, 2 * len(_investigators(session)) + 1)
