from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.models import CharacterAttributes


# Before age adjustment; the teenage second Luck roll belongs to age adjustment.
STANDARD_CHARACTERISTIC_ROLLS: tuple[tuple[str, str, int, int], ...] = (
    ("strength", "力量 STR", 3, 0),
    ("constitution", "体质 CON", 3, 0),
    ("size", "体型 SIZ", 2, 6),
    ("dexterity", "敏捷 DEX", 3, 0),
    ("appearance", "外貌 APP", 3, 0),
    ("intelligence", "智力 INT", 2, 6),
    ("power", "意志 POW", 3, 0),
    ("education", "教育 EDU", 2, 6),
    ("starting_luck", "幸运 Luck", 3, 0),
)
D6 = Annotated[int, Field(strict=True, ge=1, le=6)]


class StandardInvestigatorRoll(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    method: Literal["coc7_standard_roll_v1"] = "coc7_standard_roll_v1"
    generation_status: Literal["generated_draft"] = "generated_draft"
    dice: tuple[D6, ...] = Field(min_length=24, max_length=24)

    def results(self) -> dict[str, int]:
        offset = 0
        values: dict[str, int] = {}
        for name, _, count, bonus in STANDARD_CHARACTERISTIC_ROLLS:
            values[name] = (sum(self.dice[offset:offset + count]) + bonus) * 5
            offset += count
        return values

    @property
    def attributes(self) -> CharacterAttributes:
        values = self.results()
        del values["starting_luck"]
        return CharacterAttributes.model_validate(values)

    @property
    def starting_luck(self) -> int:
        return self.results()["starting_luck"]


def roll_standard_investigator(roll_d6: Callable[[], int]) -> StandardInvestigatorRoll:
    return StandardInvestigatorRoll(dice=tuple(roll_d6() for _ in range(24)))
