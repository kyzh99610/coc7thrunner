"""Derive NPC exchange times from the Keeper's confirmed game clock."""
from __future__ import annotations

from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.models import ActorType, EventType, SessionState
from coc_runner.domain.world_time import MINUTES_PER_DAY, RecordedWorldTime


def dialogue_time(session: SessionState) -> RecordedWorldTime | None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not clock or not clock.clock_configured:
        return None
    return RecordedWorldTime(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                             calendar_date=game_calendar_date(clock.calendar_day_one, clock.game_day))


def absolute_minute(time: RecordedWorldTime) -> int:
    return (time.game_day - 1) * MINUTES_PER_DAY + time.minute_of_day


def event_minutes(session: SessionState, now: RecordedWorldTime, ids: set[str]) -> dict[str, int]:
    return case_chronology(session, now, ids)[1]


def case_chronology(session: SessionState, now: RecordedWorldTime, ids: set[str]) -> tuple[int, dict[str, int]]:
    """Absolute midnight of this case's first day and the selected event times."""
    # Unstamped older exchanges still have a position between Keeper clock advances.
    # Rewind only this case, not elapsed time carried over from a previous one.
    minute = absolute_minute(now)
    times: dict[str, int] = {}
    for event in reversed(session.timeline):
        if event.event_id in ids:
            if event.recorded_world_time and absolute_minute(event.recorded_world_time) != minute:
                raise ValueError("主动搭话、出示材料或中途报信的时间与游戏时钟不符。")
            times[event.event_id] = minute
        elif (event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
              and event.is_authoritative and event.event_type == EventType.MANUAL_ACTION
              and event.structured_payload.get("control_type") == "keeper_world_time_advanced"):
            elapsed = event.structured_payload.get("elapsed_minutes")
            if type(elapsed) is not int or not 0 < elapsed <= minute:
                raise ValueError("无法核对人物交谈前后的游戏时间。")
            minute -= elapsed
    return minute - minute % MINUTES_PER_DAY, times
