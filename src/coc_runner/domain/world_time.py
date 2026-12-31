from __future__ import annotations

import re

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.game_calendar import CalendarDate


MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR
MAX_KEEPER_TIME_ADVANCE_MINUTES = 7 * MINUTES_PER_DAY


class PendingClockPlan(BaseModel):
    """Only the unspent portion of an explicitly confirmed Keeper clock plan."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=120)
    planned_minutes: int = Field(ge=2, le=MAX_KEEPER_TIME_ADVANCE_MINUTES, strict=True)
    remaining_minutes: int = Field(ge=1, lt=MAX_KEEPER_TIME_ADVANCE_MINUTES, strict=True)

    @model_validator(mode="after")
    def requires_partial_progress(self) -> "PendingClockPlan":
        if self.remaining_minutes >= self.planned_minutes:
            raise ValueError("A pending clock plan must have elapsed at least one minute.")
        return self


class RecordedWorldTime(BaseModel):
    """The confirmed clock position when a record entered play."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    game_day: int = Field(ge=1, strict=True)
    minute_of_day: int = Field(ge=0, lt=MINUTES_PER_DAY, strict=True)
    calendar_date: CalendarDate | None = Field(default=None, exclude_if=lambda value: value is None)


def continue_confirmed_campaign_time(
    *, previous: WorldTimeState, initial: WorldTimeState, recorded_at: datetime, reason: str,
) -> WorldTimeState:
    """Carry confirmed chronology, not scene state or an invented inter-session interval."""
    if not previous.clock_configured:
        return initial.model_copy(deep=True)
    return WorldTimeState.model_validate({
        **initial.model_dump(),
        "clock_configured": True,
        "game_day": previous.game_day,
        "minute_of_day": previous.minute_of_day,
        "calendar_day_one": previous.calendar_day_one,
        "elapsed_minutes_total": previous.elapsed_minutes_total,
        "last_advance_minutes": 0,
        "clock_last_changed_at": recorded_at,
        "last_advance_reason": reason,
    })


@dataclass(frozen=True, slots=True)
class WorldTimeAdvanceResolution:
    game_day_before: int
    minute_of_day_before: int
    game_day_after: int
    minute_of_day_after: int
    elapsed_minutes: int
    elapsed_minutes_total_before: int
    elapsed_minutes_total_after: int


def clock_time(text: str) -> tuple[int, int]:
    """Hours and minutes from a browser time field."""
    found = re.fullmatch(r"([01][0-9]|2[0-3]):([0-5][0-9])", text.strip())
    if not found:
        raise ValueError("几点几分没有写对，例如 08:30。")
    return int(found[1]), int(found[2])


def validate_world_time_position(*, game_day: int, hour: int, minute: int) -> int:
    if game_day < 1:
        raise ValueError("game_day must be at least 1")
    if hour < 0 or hour > 23:
        raise ValueError("hour must be between 0 and 23")
    if minute < 0 or minute > 59:
        raise ValueError("minute must be between 0 and 59")
    return hour * MINUTES_PER_HOUR + minute


def resolve_world_time_advance(
    *,
    game_day: int,
    minute_of_day: int,
    elapsed_minutes_total: int,
    elapsed_minutes: int,
) -> WorldTimeAdvanceResolution:
    if game_day < 1:
        raise ValueError("game_day must be at least 1")
    if minute_of_day < 0 or minute_of_day >= MINUTES_PER_DAY:
        raise ValueError("minute_of_day must be between 0 and 1439")
    if elapsed_minutes_total < 0:
        raise ValueError("elapsed_minutes_total must not be negative")
    if elapsed_minutes < 1 or elapsed_minutes > MAX_KEEPER_TIME_ADVANCE_MINUTES:
        raise ValueError(
            "elapsed_minutes must be between 1 and "
            f"{MAX_KEEPER_TIME_ADVANCE_MINUTES}"
        )

    absolute_minutes = minute_of_day + elapsed_minutes
    day_delta, minute_after = divmod(absolute_minutes, MINUTES_PER_DAY)
    return WorldTimeAdvanceResolution(
        game_day_before=game_day,
        minute_of_day_before=minute_of_day,
        game_day_after=game_day + day_delta,
        minute_of_day_after=minute_after,
        elapsed_minutes=elapsed_minutes,
        elapsed_minutes_total_before=elapsed_minutes_total,
        elapsed_minutes_total_after=elapsed_minutes_total + elapsed_minutes,
    )


def sighting_stamp(*, game_day: int, minute_of_day: int, calendar_date: str | None = None, brief: bool = False) -> str:
    """When something was seen, as saved next to a quote and compared letter by letter. Never reword it."""
    hour, minute = divmod(minute_of_day, MINUTES_PER_HOUR)
    day = f"第 {game_day} 日"
    if calendar_date is not None:
        day = calendar_date if brief else f"{calendar_date} · {day}"
    return f"{day} {hour:02d}:{minute:02d}"


def shown_stamp(stamp: str) -> str:
    """The same stamp in the words the rest of the table uses."""
    stamp = re.sub(r"第 (\d+) 日", r"第 \1 天", stamp)
    stamp = re.sub(r"复核 (\d+)$", r"第 \1 次再查", stamp)
    return stamp.replace("未能核实", "没能查清").replace("与先前相符", "和先前一样")


def format_world_time(*, game_day: int, minute_of_day: int, zh_cn: bool = True,
                      calendar_date: str | None = None) -> str:
    if game_day < 1:
        raise ValueError("game_day must be at least 1")
    if minute_of_day < 0 or minute_of_day >= MINUTES_PER_DAY:
        raise ValueError("minute_of_day must be between 0 and 1439")
    hour, minute = divmod(minute_of_day, MINUTES_PER_HOUR)
    prefix = f"{calendar_date} · " if calendar_date is not None else ""
    day = f"第 {game_day} 天" if zh_cn else f"Day {game_day}"
    return f"{prefix}{day} {hour:02d}:{minute:02d}"


def format_elapsed_minutes(elapsed_minutes: int, *, zh_cn: bool = True) -> str:
    if elapsed_minutes < 0:
        raise ValueError("elapsed_minutes must not be negative")
    hours, minutes = divmod(elapsed_minutes, MINUTES_PER_HOUR)
    if zh_cn:
        if hours and minutes:
            return f"{hours} 小时 {minutes} 分钟"
        if hours:
            return f"{hours} 小时"
        return f"{minutes} 分钟"
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"
