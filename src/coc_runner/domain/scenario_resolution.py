from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.development import (
    COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
    COC7_DEVELOPMENT_RULE_REFERENCE,
)
from coc_runner.domain.models import (
    ClueProgressState,
    ScenarioConclusion,
    ScenarioResolutionRecord,
    ScenarioResolutionView,
    SessionState,
)
from coc_runner.domain.scenario_beat_outcome import (
    keeper_confirmed_beat_ids,
    requires_keeper_outcome,
)
from coc_runner.domain.scenario_pressure import clock_outcome_allowed


KEEPER_SCENARIO_RESOLUTION_ACTION_TYPE = "keeper_supervised_scenario_resolution"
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
    relevant_ids = completed_beat_ids | set(conclusion.required_completed_beat_ids)
    missing_confirmation_ids = tuple(
        beat.beat_id
        for beat in session.scenario.beats
        if beat.beat_id in relevant_ids
        and requires_keeper_outcome(session, beat)
        and beat.beat_id not in confirmed_ids
    )
    clock_allowed = clock_outcome_allowed(session, conclusion.required_clock_outcome)
    blocker_codes = (
        *((f"scenario_clock_outcome:{conclusion.required_clock_outcome}",) if not clock_allowed else ()),
        *(f"missing_completed_beat:{beat_id}" for beat_id in missing_beat_ids),
        *(f"missing_keeper_beat_outcome:{beat_id}" for beat_id in missing_confirmation_ids),
        *(f"missing_discovered_clue:{clue_id}" for clue_id in missing_clue_ids),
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
    )


def build_public_scenario_resolution_view(
    resolution: ScenarioResolutionRecord | None,
) -> ScenarioResolutionView | None:
    if resolution is None:
        return None
    return ScenarioResolutionView(
        resolution_id=resolution.resolution_id,
        conclusion_id=resolution.conclusion_id,
        conclusion_title=resolution.conclusion_title,
        outcome=resolution.outcome,
        public_epilogue=resolution.public_epilogue,
        public_follow_up_hook=resolution.public_follow_up_hook,
        resolved_at=resolution.resolved_at,
        development_rule_reference=COC7_DEVELOPMENT_RULE_REFERENCE,
        character_sheet_reference=COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
    )
