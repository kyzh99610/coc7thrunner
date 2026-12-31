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
    ("starting_luck", "幸运幸运", 3, 0),
)
D6 = Annotated[int, Field(strict=True, ge=1, le=6)]


class InitialInvestigatorLuckRoll(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    method: Literal["coc7_initial_luck_roll_v1"] = "coc7_initial_luck_roll_v1"
    generation_status: Literal["generated_draft"] = "generated_draft"
    dice: tuple[D6, ...] = Field(min_length=3, max_length=3)
    verification_tag: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @property
    def starting_luck(self) -> int:
        return sum(self.dice) * 5

    def as_external_reference(self) -> "InitialInvestigatorLuckRoll":
        return self.model_copy(update={"verification_tag": None})


def validate_initial_luck_sources(
    local: InitialInvestigatorLuckRoll | None,
    external: InitialInvestigatorLuckRoll | None, *, has_standard: bool,
) -> None:
    if local is not None and external is not None:
        raise ValueError("幸运不能既算在这里掷的，又算带来的。")
    if (local is not None or external is not None) and has_standard:
        raise ValueError("掷出来的属性已经带了幸运，不用再掷。")
    if local is not None and local.verification_tag is None:
        raise ValueError("幸运的掷骰记录对不上，请重新掷。")
    if external is not None and external.verification_tag is not None:
        raise ValueError("幸运不能既算在这里掷的，又算带来的。")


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
