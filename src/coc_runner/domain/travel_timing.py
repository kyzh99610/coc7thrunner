from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.scenario_authoring_limits import ROW_LIMITS
from coc_runner.domain.timed_plot import TimedPlotEntry
from coc_runner.domain.world_time import MINUTES_PER_DAY, resolve_world_time_advance


MAX_TRAVEL_ESTIMATES = 128
MAX_TRAVEL_ESTIMATES_TEXT = MAX_TRAVEL_ESTIMATES * 20
MAX_TRAVEL_MINUTES = MINUTES_PER_DAY


class AuthoredTravelEstimate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    origin_scene: int = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    destination_scene: int = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    estimated_minutes: int = Field(ge=1, le=MAX_TRAVEL_MINUTES, strict=True)

    @model_validator(mode="after")
    def require_different_places(self) -> Self:
        if self.origin_scene == self.destination_scene:
            raise ValueError("路程的出发地和目的地必须不同。")
        return self


def validate_travel_estimates(entries: Sequence[AuthoredTravelEstimate], *, scene_keys: set[int]) -> None:
    routes = {(entry.origin_scene, entry.destination_scene) for entry in entries}
    if len(routes) != len(entries):
        raise ValueError("同一个方向的路程不能填写两次；反向路程可单独填写。")
    if any(origin not in scene_keys or destination not in scene_keys for origin, destination in routes):
        raise ValueError("路程引用了未填写的场景。")


def parallel_travel_minutes(estimates: Iterable[int | None]) -> int | None:
    """All travelers leave at the same clock position; missing routes cannot be estimated."""
    routes = tuple(estimates)
    if not routes or any(minutes is None for minutes in routes):
        return None
    return max(minutes for minutes in routes if minutes is not None)


@dataclass(frozen=True, slots=True)
class TravelArrivalEstimate:
    game_day: int
    minute_of_day: int
    pending_before_arrival: int


def forecast_travel_arrival(
    clock: WorldTimeState | None, elapsed_minutes: int, events: Iterable[TimedPlotEntry],
) -> TravelArrivalEstimate | None:
    if clock is None or not clock.clock_configured:
        return None
    change = resolve_world_time_advance(
        game_day=clock.game_day, minute_of_day=clock.minute_of_day,
        elapsed_minutes_total=clock.elapsed_minutes_total, elapsed_minutes=elapsed_minutes,
    )
    arrival = (change.game_day_after, change.minute_of_day_after)
    unresolved = sum(row.status == "pending" and (row.game_day, row.minute_of_day) <= arrival for row in events)
    return TravelArrivalEstimate(*arrival, unresolved)
