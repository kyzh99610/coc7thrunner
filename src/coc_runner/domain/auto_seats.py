"""Which places at one table the local AI has taken over. Off unless the host switches it on."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from zlib import crc32

from pydantic import BaseModel, ConfigDict, Field

ANY_TEMPER = "any"
TEMPERS = ("careful", "blunt", "passionate", "empathetic", "curious", "skeptical")  # How they play is in the prompt files.


class AutoTable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keeper: bool = False
    seats: list[str] = Field(default_factory=list, max_length=4)
    tempers: dict[str, str] = Field(default_factory=dict, max_length=4, exclude_if=lambda value: not value)  # by seat
    # Failed rolls their owners have settled for, so the Keeper need not wait for a pushed roll or Luck.
    settled: list[str] = Field(default_factory=list, max_length=64, exclude_if=lambda value: not value)
    # What was said across the table and has been answered, or needed no answer.
    heard: list[str] = Field(default_factory=list, max_length=64, exclude_if=lambda value: not value)
    along: list[str] = Field(default_factory=list, max_length=8, exclude_if=lambda value: not value)  # who from the story walks with the players

    @property
    def on(self) -> bool:
        return self.keeper or bool(self.seats)


def give_tempers(seats: Sequence[str], wanted: Mapping[str, str], before: Mapping[str, str]) -> dict[str, str]:
    """The temper the host chose, the one they had, or one that nobody else at the table has yet."""
    given = {seat: temper for seat in seats if (temper := wanted.get(seat) or before.get(seat)) in TEMPERS}
    for seat in seats:
        if seat not in given:
            free: Iterable[str] = [temper for temper in TEMPERS if temper not in given.values()] or TEMPERS
            given[seat] = min(free, key=lambda temper: crc32(f"{seat}:{temper}".encode()))
    return given
