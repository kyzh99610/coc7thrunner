from __future__ import annotations

from coc_runner.domain.models import ClueProgressState, ScenarioScaffold, SessionState
from coc_runner.domain.secrets import is_clue_known_to_investigator


def authored_clue_handouts(scenario: ScenarioScaffold) -> dict[str, str]:
    """Keep handout text in the private source, out of generic clue models and prompts."""
    if (draft := scenario.authoring_source) is None:
        return {}
    return {f"{scenario.scenario_id}.clue.{clue.key}": clue.player_handout
            for clue in draft.clues if clue.player_handout}


def investigator_clue_handouts(session: SessionState, *, actor_id: str) -> dict[str, str]:
    if actor_id not in {person.actor_id for person in session.participants}:
        return {}
    handouts = authored_clue_handouts(session.scenario)
    if not handouts:
        return {}
    return {clue.clue_id: handouts[clue.clue_id] for clue in session.scenario.clues
            if clue.clue_id in handouts
            and clue.status not in {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
            and is_clue_known_to_investigator(clue, actor_id=actor_id)}
