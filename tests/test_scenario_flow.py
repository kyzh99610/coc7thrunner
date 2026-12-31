"""Every bundled scenario can be walked to its endings, and no single missed clue shuts the story down."""
from __future__ import annotations

from collections.abc import Callable

import pytest

from coc_runner.api.setup_scenarios import SETUP_SCENARIOS
from coc_runner.domain.models import BeatCondition, ScenarioScaffold


def _met(condition: BeatCondition | None, clues: set[str], scenes: set[str], beats: set[str], named: Callable[[str | None], str | None]) -> bool:
    if condition is None:
        return True
    if condition.all_of:
        return all(_met(part, clues, scenes, beats, named) for part in condition.all_of)
    if condition.any_of:
        return any(_met(part, clues, scenes, beats, named) for part in condition.any_of)
    if clue := condition.clue_discovered or condition.clue_state or condition.clue_visible_to_actor or condition.actor_owns_clue:
        return (clue.clue_id or named(clue.clue_title)) in clues
    if condition.scene_is and condition.scene_is.scene_id:
        return condition.scene_is.scene_id in scenes
    if condition.current_scene_in and condition.current_scene_in.scene_ids:
        return bool(set(condition.current_scene_in.scene_ids) & scenes)
    return condition.beat_status_is is None or condition.beat_status_is.beat_id in beats


def walk(scenario: ScenarioScaffold, *, missed: str = "") -> tuple[set[str], set[str], set[str], set[str]]:
    """Scenes, clues, beats and endings a table can get to when it never finds the clue it missed."""
    named = {clue.title: clue.clue_id for clue in scenario.clues}.get
    scenes = {scene.scene_id for scene in scenario.scenes if scene.revealed or scene.entry_policy != "clues"}
    scenes.add(scenario.start_scene_id or scenario.scenes[0].scene_id)
    clues: set[str] = set()
    open_beats, done = {beat.beat_id for beat in scenario.beats if beat.start_unlocked}, set()
    size = None
    while size != (size := (len(scenes), len(clues), len(open_beats), len(done))):
        scenes |= {scene.scene_id for scene in scenario.scenes if scene.entry_policy == "clues" and set(scene.entry_clue_ids) <= clues
                   and (not scene.entry_clue_routes or any(set(route) <= clues for route in scene.entry_clue_routes))}
        clues |= {clue for scene in scenario.scenes if scene.scene_id in scenes for clue in scene.linked_clue_ids}
        for beat in scenario.beats:
            if beat.unlock_conditions is not None and _met(beat.unlock_conditions, clues, scenes, done, named):
                open_beats.add(beat.beat_id)
            outcome = beat.keeper_outcome
            finished = (outcome.scene_id in scenes and set(outcome.required_evidence_clue_ids) <= clues if outcome
                        else _met(beat.complete_conditions, clues, scenes, done, named))
            if beat.beat_id not in open_beats or not finished:
                continue
            done.add(beat.beat_id)
            open_beats |= set(beat.next_beats)
            for consequence in beat.consequences:
                open_beats |= set(consequence.unlock_beat_ids)
                clues |= {clue.clue_id or str(named(clue.clue_title)) for clue in consequence.reveal_clues}
                scenes |= {str(scene.scene_id or scene.scene_ref) for scene in consequence.reveal_scenes}
        clues.discard(missed)
    endings = {ending.conclusion_id for ending in scenario.conclusions
               if set(ending.required_completed_beat_ids) <= done and set(ending.required_discovered_clue_ids) <= clues
               and (not ending.required_current_scene_ids or set(ending.required_current_scene_ids) & scenes)
               and (not ending.alternative_keeper_outcome_routes
                    or any(set(route) <= done for route in ending.alternative_keeper_outcome_routes))}
    return scenes, clues, done, endings


@pytest.fixture(params=SETUP_SCENARIOS, ids=lambda item: item.template_id)
def scenario(request: pytest.FixtureRequest) -> ScenarioScaffold:
    built = request.param.build("a" * 32)
    return ScenarioScaffold.model_validate(built.model_dump() if hasattr(built, "model_dump") else built)


def test_every_place_clue_step_and_ending_can_be_reached(scenario: ScenarioScaffold) -> None:
    scenes, clues, beats, endings = walk(scenario)
    assert {scene.scene_id for scene in scenario.scenes} <= scenes
    assert {clue.clue_id for clue in scenario.clues} <= clues
    assert {beat.beat_id for beat in scenario.beats} <= beats
    assert {ending.conclusion_id for ending in scenario.conclusions} == endings and endings


def test_missing_any_one_clue_still_leaves_an_ending(scenario: ScenarioScaffold) -> None:
    for clue in scenario.clues:
        assert walk(scenario, missed=clue.clue_id)[3], f"没有“{clue.title}”就走不到任何结局"


def test_core_clues_can_be_given_when_nobody_finds_them(scenario: ScenarioScaffold) -> None:
    core = [clue for clue in scenario.clues if clue.core_clue_flag]
    assert core
    for clue in core:
        assert clue.fail_forward_text and clue.alternate_paths, clue.title
