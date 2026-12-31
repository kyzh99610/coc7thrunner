from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from coc_runner.application.player_turn_resolution import (
    KEEPER_NARRATION_ACTION_TYPE, normalized_player_turn_version,
)
from coc_runner.domain.turn_evidence import action_resolved_player_action_ids
from coc_runner.domain.models import (
    ActionEffects, ActorType, AuthoritativeAction, AuthoritativeActionSource, InvestigatorView,
    ParticipantKind, ScenarioBeatTransitionType, SessionState, VisibilityScope,
)
from coc_runner.domain.scenario_beat_outcome import (
    KEEPER_CONFIRMED_BEAT_KEY, REMOTE_NARRATION_REBASE_KEY, is_authenticated_player_declaration,
)


ViewForActor = Callable[[str], InvestigatorView]


@dataclass(frozen=True)
class PrivateNarrationBaseline:
    version: int
    action_count: int
    event_count: int
    rule_context: dict[str, Any]
    views: dict[str, dict[str, Any]]


def _rule_context(session: SessionState) -> dict[str, Any]:
    return session.model_dump(include={
        "status": True, "current_scene": True, "investigator_scenes": True,
        "participants": True, "participant_attendance": True, "character_states": True,
        "combat_context": True, "chase_context": True, "active_development_phase": True,
        "pending_clock_plan": True, "scenario_pressure_clock": True, "campaign_settings": True,
        "progress_state": {"queued_kp_prompts"},
        "canonical_state": {"world_time_state", "scene_runtime", "scene_gate_runtime", "clue_runtime", "npc_runtime"},
    })


def _view_content(view: InvestigatorView) -> dict[str, Any]:
    return view.model_dump(exclude={"state_version", "updated_at"})


def capture_private_narration_baseline(
    session: SessionState, result: AuthoritativeAction, view_for_actor: ViewForActor,
) -> PrivateNarrationBaseline | None:
    if (result.source_type != AuthoritativeActionSource.MANUAL_OPERATOR or result.actor_type != ActorType.KEEPER
            or result.actor_id != session.keeper_id or result.structured_action.get("type") != KEEPER_NARRATION_ACTION_TYPE
            or session.scenario.authoring_source is None or result.effects != ActionEffects()
            or result.visibility_scope not in {VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET}):
        return None
    recipients = set(result.visible_to)
    locations = session.investigator_scenes
    if not recipients or recipients - locations.keys():
        return None
    places = {locations[actor].scene_id for actor in recipients}
    if len(places) != 1:
        return None
    beat_id = result.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY)
    if beat_id is not None and not any(
        beat.beat_id == beat_id and beat.keeper_outcome is not None
        and beat.keeper_outcome.requires_scene_player_declarations
        and beat.keeper_outcome.scene_id in places and not beat.consequences
        for beat in session.scenario.beats
    ):
        return None
    source_ids = set(action_resolved_player_action_ids(result))
    sources = [action for action in session.authoritative_actions if action.action_id in source_ids]
    if not sources or len(sources) != len(source_ids) or any(
        source.actor_id not in recipients or not is_authenticated_player_declaration(session, source)
        or source.visibility_scope not in {VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET}
        for source in sources
    ):
        return None
    candidates = [
        person.actor_id for person in session.participants
        if person.kind == ParticipantKind.HUMAN and person.actor_id not in recipients
        and person.actor_id in locations and locations[person.actor_id].scene_id not in places
        and all(person.actor_id not in source.visible_to for source in sources)
    ]
    if not candidates:
        return None
    return PrivateNarrationBaseline(
        normalized_player_turn_version(session), len(session.authoritative_actions), len(session.timeline),
        _rule_context(session), {actor: _view_content(view_for_actor(actor)) for actor in candidates},
    )


def record_private_narration_rebase(
    session: SessionState, result: AuthoritativeAction, baseline: PrivateNarrationBaseline, view_for_actor: ViewForActor,
) -> None:
    beat_id = result.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY)
    transitions = result.applied_beat_transitions
    if (result.effects != ActionEffects() or result.applied_effects
            or len(transitions) != int(beat_id is not None)
            or any(item.transition != ScenarioBeatTransitionType.COMPLETED or item.beat_id != beat_id for item in transitions)
            or _rule_context(session) != baseline.rule_context
            or len(session.authoritative_actions) != baseline.action_count + 1
            or len(session.timeline) != baseline.event_count + 1):
        return
    # Include the new revision and the pending records that just stopped contributing to normal rebasing.
    discount = 1 + normalized_player_turn_version(session) - baseline.version
    if not 1 <= discount <= 9:
        return
    actors = [actor for actor, original in baseline.views.items() if _view_content(view_for_actor(actor)) == original]
    if actors:
        result.structured_action[REMOTE_NARRATION_REBASE_KEY] = {"actor_ids": actors, "discount": discount}
