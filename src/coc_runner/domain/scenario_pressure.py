from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_beat_outcome import action_confirms_beat


CLOCK_ELAPSED_KEY = "keeper_beat_outcome_clock_elapsed_minutes"
CLOCK_START_KEY = "keeper_beat_outcome_clock_start_event_id"
OUTCOME_OVERRIDE_KEY = "keeper_beat_outcome_override_reason"
PRESSURE_OUTCOME_KEYS = frozenset({CLOCK_ELAPSED_KEY, CLOCK_START_KEY, OUTCOME_OVERRIDE_KEY})


@dataclass(frozen=True, slots=True)
class ScenarioPressure:
    elapsed_minutes: int
    remaining_minutes: int
    expired: bool
    urgent: bool
    outcome_timing: Literal["timely", "late"] | None


def scenario_pressure(session: SessionState) -> ScenarioPressure | None:
    spec = session.scenario.pressure_clock
    clock = session.scenario_pressure_clock
    if spec is None or clock is None:
        return None
    if clock.clock_id != spec.clock_id or session.canonical_state is None:
        raise ValueError("scenario pressure clock does not match the saved scenario")
    world = session.canonical_state.world_time_state
    elapsed = world.elapsed_minutes_total - clock.started_at_elapsed_minutes
    if not world.clock_configured or elapsed < 0:
        raise ValueError("scenario pressure clock has no valid world-time anchor")
    timing = None
    for action in session.authoritative_actions:
        if not action_confirms_beat(session, action, spec.resolution_beat_id):
            continue
        recorded = action.structured_action.get(CLOCK_ELAPSED_KEY)
        if (
            action.structured_action.get(CLOCK_START_KEY) == clock.start_event_id
            and type(recorded) is int and recorded >= 0
        ):
            elapsed = recorded
            timing = "late" if elapsed >= clock.deadline_minutes else "timely"
            break
    remaining = max(0, clock.deadline_minutes - elapsed)
    return ScenarioPressure(
        elapsed_minutes=elapsed,
        remaining_minutes=remaining,
        expired=elapsed >= clock.deadline_minutes,
        urgent=remaining <= spec.warning_remaining_minutes,
        outcome_timing=timing,
    )


def clock_outcome_allowed(session: SessionState, required: str | None) -> bool:
    if required is None:
        return True
    pressure = scenario_pressure(session)
    if pressure is None:
        # Untimed play remains available, but cannot claim measured lateness.
        return required == "timely"
    return pressure.outcome_timing == required
