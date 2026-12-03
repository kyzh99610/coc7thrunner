from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import AfterValidator, Field


def _validate_date(value: str) -> str:
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("请填写实际存在的公历日期（YYYY-MM-DD）。") from exc
    return value


CalendarDate = Annotated[
    str, Field(strict=True, min_length=10, max_length=10, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    AfterValidator(_validate_date),
]


def calendar_day_one(current_date: str, game_day: int) -> str:
    """Map an explicitly confirmed date on game day N to the date of game day 1."""
    ordinal = date.fromisoformat(current_date).toordinal() - (game_day - 1)
    if game_day < 1 or ordinal < 1:
        raise ValueError("该游戏日和日期无法对应到有效的第 1 日，请核对后重试。")
    return date.fromordinal(ordinal).isoformat()


def game_calendar_date(day_one: str | None, game_day: int) -> str | None:
    """Return only the optional display date; an out-of-range calendar never blocks time."""
    if day_one is None or game_day < 1:
        return None
    ordinal = date.fromisoformat(day_one).toordinal() + game_day - 1
    return date.fromordinal(ordinal).isoformat() if ordinal <= date.max.toordinal() else None
