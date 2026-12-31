"""Dice thrown for their own sake: how much change is in the drawer, how far the lamp rolls."""
from __future__ import annotations

from dataclasses import dataclass
from random import Random
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TABLE_DICE = "table_dice"
HIDDEN_CHECK = "keeper_hidden_check"
MOST_DICE = 20
_TERM = re.compile(r"([+-])(?:(\d{0,2})d(\d{1,4})|(\d{1,4}))")
HOW_TO_WRITE = "骰子要写成 1d6、2d6+1 或 1d100 这样。"


def _terms(expression: str) -> list[tuple[int, int, int]]:
    """(sign, how many dice, faces); a plain number is (sign, 0, number)."""
    written = "+" + expression
    found = list(_TERM.finditer(written))
    if not found or len(found) > 6 or "".join(match[0] for match in found) != written:
        raise ValueError(HOW_TO_WRITE)
    terms = [(-1 if sign == "-" else 1, int(count or 1) if faces else 0, int(faces or plain or 0))
             for sign, count, faces, plain in (match.groups() for match in found)]
    dice = [(count, faces) for _, count, faces in terms if faces and count]
    if not dice or any(match[2] == "0" or match[2] == "00" for match in found):
        raise ValueError(HOW_TO_WRITE)
    if sum(count for count, _ in dice) > MOST_DICE:
        raise ValueError(f"一次最多掷 {MOST_DICE} 颗骰子。")
    if any(not 2 <= faces <= 1000 for _, faces in dice):
        raise ValueError("骰子的面数要在 2 到 1000 之间。")
    return terms


def normal_expression(written: str) -> str:
    """「D６＋1」 and 「1d6+1」 are the same throw."""
    text = "".join(chr(ord(mark) - 0xFEE0) if "！" <= mark <= "～" else mark for mark in written)
    text = re.sub(r"(?<!\d)d", "1d", re.sub(r"\s+", "", text).lower())
    _terms(text)
    return text


@dataclass(frozen=True, slots=True)
class TableThrow:
    expression: str
    faces: tuple[int, ...]
    working: str
    total: int


def throw_table_dice(expression: str, source: Random) -> TableThrow:
    faces: list[int] = []
    working, total = "", 0
    for sign, count, value in _terms(expression):
        thrown = [source.randint(1, value) for _ in range(count)] if count else [value]
        faces += thrown if count else []
        total += sign * sum(thrown)
        for face in thrown:
            working += ("－" if sign < 0 else "＋" if working else "") + str(face)
    return TableThrow(expression, tuple(faces), working, total)


class TableDiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    actor_id: str = Field(min_length=1, max_length=80)
    expression: str = Field(min_length=1, max_length=40)
    reason: str = Field(default="", max_length=120)
    audience: Literal["table", "keeper"] = "table"
    # One page shows one key, so pressing twice still throws once.
    throw_key: str = Field(pattern=r"^[0-9a-f]{32}$")

    @field_validator("expression")
    @classmethod
    def readable(cls, value: str) -> str:
        return normal_expression(value)
