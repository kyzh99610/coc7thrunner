from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.development import (
    COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
    COC7_DEVELOPMENT_RULE_REFERENCE,
)
from coc_runner.domain.joint_resolution import FrontProgress, assess_fronts, confirmed_together
from coc_runner.domain.models import (
    ActorType,
    AuditActionType,
    ClueProgressState,
    EventType,
    ScenarioConclusion,
    ScenarioResolutionRecord,
    ScenarioResolutionView,
    SessionState,
)
from coc_runner.domain.scenario_beat_outcome import (
    afterword_declarants,
    keeper_confirmed_beat_ids,
    requires_keeper_outcome,
)
from coc_runner.domain.scenario_pressure import clock_outcome_allowed
from coc_runner.domain.timed_plot import TIMED_PLOT_NARRATION, TIMED_PLOT_RESOLUTION


KEEPER_SCENARIO_RESOLUTION_ACTION_TYPE = "keeper_supervised_scenario_resolution"
EXCLUDED_OUTCOME_BLOCKER_PREFIX = "confirmed_excluded_outcome:"
SCENARIO_RESOLUTION_HOUSE_RULE_REFERENCE = (
    "house_rules.md · 11.1 / 11.3 结局走向必须由 Keeper 人工确认"
)


@dataclass(frozen=True, slots=True)
class ScenarioConclusionAssessment:
    conclusion_id: str
    eligible: bool
    missing_completed_beat_ids: tuple[str, ...]
    missing_discovered_clue_ids: tuple[str, ...]
    current_scene_allowed: bool
    blocker_codes: tuple[str, ...]
    missing_keeper_confirmed_beat_ids: tuple[str, ...] = ()
    clock_outcome_allowed: bool = True
    missing_narrated_timed_plot_ids: tuple[str, ...] = ()
    missing_alternative_outcome_routes: tuple[tuple[str, ...], ...] = ()
    satisfied_outcome_route_numbers: tuple[int, ...] = ()
    confirmed_excluded_outcome_ids: tuple[str, ...] = ()
    missing_required_player_consensus: bool = False
    missing_scene_player_consensus: bool = False
    missing_simultaneous_outcomes: bool = False
    joint_progress: tuple[FrontProgress, ...] = ()

    @property
    def incomplete_fronts(self) -> bool:
        return any(not front.satisfied for front in self.joint_progress)


@dataclass(frozen=True, slots=True)
class AfterwordSuggestion:
    choice_title: str
    text: str


def unconditional_first_choice(endings: list[ScenarioConclusion]) -> ScenarioConclusion | None:
    """Warn authors about an unconditional option shadowing a later recommendation."""
    ranked = sorted((e for e in endings if e.recommendation_priority is not None),
                    key=lambda e: e.recommendation_priority)
    return next((e for e in ranked[:-1] if not (
        e.required_completed_beat_ids or e.required_discovered_clue_ids or e.required_narrated_timed_plot_ids
        or e.alternative_keeper_outcome_routes or e.excluded_keeper_outcome_ids
        or e.required_current_scene_ids or e.required_clock_outcome
    )), None)


def keeper_ending_options(session: SessionState) -> list[tuple[ScenarioConclusion, ScenarioConclusionAssessment]]:
    """Rank only explicitly ordered, eligible endings. Preserve other cards in authored order."""
    options = [(ending, assess_scenario_conclusion(session, ending)) for ending in session.scenario.conclusions]
    return sorted(options, key=lambda pair: (
        pair[0].recommendation_priority if pair[1].eligible and pair[0].recommendation_priority is not None
        else float("inf")
    ))


def keeper_afterword_suggestions(
    session: SessionState, ending: ScenarioConclusion,
) -> dict[str, list[AfterwordSuggestion]]:
    declarants = afterword_declarants(session, set(ending.afterword_by_beat_id))
    if not declarants:
        return {}
    titles = {beat.beat_id: beat.title for beat in session.scenario.beats}
    suggestions: dict[str, list[AfterwordSuggestion]] = {}
    for key, text in ending.afterword_by_beat_id.items():
        for actor in declarants.get(key, ()):
            suggestions.setdefault(actor, []).append(AfterwordSuggestion(titles[key], text))
    return suggestions


def keeper_narrated_timed_plot_ids(session: SessionState) -> set[str]:
    # Rollback retains audit history. A matching narration must still exist in the restored timeline.
    narrations = {
        event.event_id for event in session.timeline
        if event.event_type == EventType.MANUAL_ACTION and event.is_authoritative
        and event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
        and event.structured_payload.get("type") == TIMED_PLOT_NARRATION
    }
    confirmed = {
        (entry.plan_id, entry.resolution_event_id) for entry in session.timed_plot
        if not entry.individual_narration and entry.status == "narrated" and entry.resolution_event_id in narrations
    }
    return {
        plan_id for audit in session.audit_log
        if audit.action == AuditActionType.KEEPER_LIVE_CONTROL and audit.actor_id == session.keeper_id
        and (plan_id := audit.subject_id) is not None
        and audit.details.get("control_type") == TIMED_PLOT_RESOLUTION and audit.details.get("decision") == "narrate"
        and isinstance(event_id := audit.details.get("event_id"), str) and (plan_id, event_id) in confirmed
    }


def find_scenario_conclusion(
    session: SessionState,
    conclusion_id: str,
) -> ScenarioConclusion:
    conclusion = next(
        (
            candidate
            for candidate in session.scenario.conclusions
            if candidate.conclusion_id == conclusion_id
        ),
        None,
    )
    if conclusion is None:
        raise LookupError(f"scenario conclusion {conclusion_id} was not found")
    return conclusion


def assess_scenario_conclusion(
    session: SessionState,
    conclusion: ScenarioConclusion,
) -> ScenarioConclusionAssessment:
    completed_beat_ids = set(session.progress_state.completed_beats)
    # A fallback hint can unlock investigation without proving an ending's facts.
    ready_clue_ids = {
        clue.clue_id
        for clue in session.scenario.clues
        if clue.status in {
            ClueProgressState.DISCOVERED,
            ClueProgressState.SHARED_WITH_PARTY,
            ClueProgressState.PRIVATE_TO_ACTOR,
        }
    }

    missing_beat_ids = tuple(
        beat_id
        for beat_id in conclusion.required_completed_beat_ids
        if beat_id not in completed_beat_ids
    )
    missing_clue_ids = tuple(
        clue_id
        for clue_id in conclusion.required_discovered_clue_ids
        if clue_id not in ready_clue_ids
    )
    current_scene_allowed = (
        not conclusion.required_current_scene_ids
        or session.current_scene.scene_id in conclusion.required_current_scene_ids
    )
    confirmed_ids = keeper_confirmed_beat_ids(session)
    ready_outcomes = completed_beat_ids & confirmed_ids
    unconfirmed_party_consensus = {
        beat.beat_id for beat in session.scenario.beats
        if beat.keeper_outcome is not None and beat.keeper_outcome.requires_all_player_declarations
        and beat.beat_id not in ready_outcomes
    }
    unconfirmed_scene_consensus = {
        beat.beat_id for beat in session.scenario.beats
        if beat.keeper_outcome is not None and beat.keeper_outcome.requires_scene_player_declarations
        and beat.beat_id not in ready_outcomes
    }
    unconfirmed_consensus_outcomes = unconfirmed_party_consensus | unconfirmed_scene_consensus
    routes = conclusion.alternative_keeper_outcome_routes
    missing_required_player_consensus = (
        bool(unconfirmed_consensus_outcomes.intersection(conclusion.required_completed_beat_ids))
        or (bool(routes) and all(unconfirmed_consensus_outcomes.intersection(route) for route in routes))
    )
    missing_scene_player_consensus = (
        bool(unconfirmed_scene_consensus.intersection(conclusion.required_completed_beat_ids))
        or (bool(routes) and all(unconfirmed_consensus_outcomes.intersection(route) for route in routes)
            and any(unconfirmed_scene_consensus.intersection(route) for route in routes))
    )
    # A confirmed choice still rules out an ending if the derived progress marker is missing.
    excluded_outcomes = tuple(
        beat_id for beat_id in conclusion.excluded_keeper_outcome_ids if beat_id in confirmed_ids
    )
    route_deficits = tuple(
        tuple(beat_id for beat_id in route if beat_id not in ready_outcomes)
        for route in conclusion.alternative_keeper_outcome_routes
    )
    satisfied_routes = tuple(i for i, deficit in enumerate(route_deficits, 1) if not deficit)
    missing_routes = route_deficits if not satisfied_routes else ()
    relevant_ids = completed_beat_ids | set(conclusion.required_completed_beat_ids)
    missing_confirmation_ids = tuple(
        beat.beat_id
        for beat in session.scenario.beats
        if beat.beat_id in relevant_ids
        and requires_keeper_outcome(session, beat)
        and beat.beat_id not in confirmed_ids
    )
    clock_allowed = clock_outcome_allowed(session, conclusion.required_clock_outcome)
    required_events = conclusion.required_narrated_timed_plot_ids
    confirmed_events = keeper_narrated_timed_plot_ids(session) if required_events else set()
    missing_events = tuple(plan_id for plan_id in required_events if plan_id not in confirmed_events)
    progress = assess_fronts(session, conclusion.joint_fronts) if conclusion.joint_fronts else ()
    missing_batch = bool(conclusion.simultaneous_beat_ids) and not confirmed_together(
        session, conclusion.simultaneous_beat_ids,
    )
    blocker_codes = (
        *(("missing_simultaneous_outcomes",) if missing_batch else ()),
        *(f"unconfirmed_joint_front:{row.plan_id}" for row in progress if not row.satisfied),
        *(EXCLUDED_OUTCOME_BLOCKER_PREFIX + beat_id for beat_id in excluded_outcomes),
        *(("no_confirmed_outcome_route",) if missing_routes else ()),
        *((f"scenario_clock_outcome:{conclusion.required_clock_outcome}",) if not clock_allowed else ()),
        *(f"missing_completed_beat:{beat_id}" for beat_id in missing_beat_ids),
        *(f"missing_keeper_beat_outcome:{beat_id}" for beat_id in missing_confirmation_ids),
        *(f"missing_discovered_clue:{clue_id}" for clue_id in missing_clue_ids),
        *(f"missing_narrated_timed_plot:{plan_id}" for plan_id in missing_events),
        *(
            ()
            if current_scene_allowed
            else (f"current_scene_not_allowed:{session.current_scene.scene_id}",)
        ),
    )
    return ScenarioConclusionAssessment(
        conclusion_id=conclusion.conclusion_id,
        eligible=not blocker_codes,
        missing_completed_beat_ids=missing_beat_ids,
        missing_discovered_clue_ids=missing_clue_ids,
        current_scene_allowed=current_scene_allowed,
        blocker_codes=tuple(blocker_codes),
        missing_keeper_confirmed_beat_ids=missing_confirmation_ids,
        clock_outcome_allowed=clock_allowed,
        missing_narrated_timed_plot_ids=missing_events,
        missing_alternative_outcome_routes=missing_routes,
        satisfied_outcome_route_numbers=satisfied_routes,
        confirmed_excluded_outcome_ids=excluded_outcomes,
        missing_required_player_consensus=missing_required_player_consensus,
        missing_scene_player_consensus=missing_scene_player_consensus,
        missing_simultaneous_outcomes=missing_batch,
        joint_progress=progress,
    )


def build_public_scenario_resolution_view(
    resolution: ScenarioResolutionRecord | None,
    *,
    investigator_id: str | None = None,
) -> ScenarioResolutionView | None:
    if resolution is None:
        return None
    return ScenarioResolutionView(
        resolution_id=resolution.resolution_id,
        conclusion_id=resolution.conclusion_id,
        conclusion_title=resolution.conclusion_title,
        outcome=resolution.outcome,
        public_epilogue=resolution.public_epilogue,
        own_personal_epilogue=resolution.personal_epilogues.get(investigator_id) if investigator_id is not None else None,
        public_follow_up_hook=resolution.public_follow_up_hook,
        resolved_at=resolution.resolved_at,
        development_rule_reference=COC7_DEVELOPMENT_RULE_REFERENCE,
        character_sheet_reference=COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
    )
