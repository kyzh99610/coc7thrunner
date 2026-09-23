from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from coc_runner.domain.character_creation import (
    InvestigatorSkillAllocation,
    SkillBaseValueRule,
    resolve_expected_skill_base_value,
)
from coc_runner.domain.models import CharacterAttributes


@dataclass(frozen=True)
class InvestigatorAgeAdjustmentBand:
    education_checks: int
    physical_loss: int
    appearance_loss: int
    teenage_strength_size_loss: int = 0
    teenage_education_loss: int = 0


@dataclass(frozen=True)
class EducationImprovementRoll:
    percentile: int
    gain: int
    education_after: int


@dataclass(frozen=True)
class InvestigatorAgeAdjustmentResult:
    attributes: CharacterAttributes
    starting_luck: int
    education_rolls: tuple[EducationImprovementRoll, ...]
    alternate_luck_roll: int | None


def investigator_age_adjustment_band(age: int) -> InvestigatorAgeAdjustmentBand:
    if 15 <= age <= 19:
        return InvestigatorAgeAdjustmentBand(
            education_checks=0,
            physical_loss=0,
            appearance_loss=0,
            teenage_strength_size_loss=5,
            teenage_education_loss=5,
        )
    if 20 <= age <= 39:
        return InvestigatorAgeAdjustmentBand(1, 0, 0)
    if 40 <= age <= 49:
        return InvestigatorAgeAdjustmentBand(2, 5, 5)
    if 50 <= age <= 59:
        return InvestigatorAgeAdjustmentBand(3, 10, 10)
    if 60 <= age <= 69:
        return InvestigatorAgeAdjustmentBand(4, 20, 15)
    if 70 <= age <= 79:
        return InvestigatorAgeAdjustmentBand(4, 40, 20)
    if 80 <= age <= 89:
        return InvestigatorAgeAdjustmentBand(4, 80, 25)
    raise ValueError("自动年龄补正只支持 15–89 岁；其他年龄须由 Keeper 手动裁定。")


def _checked_roll(roller: Callable[[], int], *, sides: int) -> int:
    result = roller()
    if not isinstance(result, int) or isinstance(result, bool) or not 1 <= result <= sides:
        raise ValueError(f"年龄补正骰点必须在 1–{sides} 之间。")
    return result


def apply_investigator_age_adjustment(
    *,
    age: int,
    attributes: CharacterAttributes,
    starting_luck: int,
    strength_loss: int,
    constitution_loss: int,
    dexterity_loss: int,
    size_loss: int,
    roll_percentile: Callable[[], int],
    roll_d10: Callable[[], int],
    roll_d6: Callable[[], int],
) -> InvestigatorAgeAdjustmentResult:
    band = investigator_age_adjustment_band(age)
    losses = (strength_loss, constitution_loss, dexterity_loss, size_loss)
    if any(not isinstance(loss, int) or isinstance(loss, bool) or loss < 0 for loss in losses):
        raise ValueError("年龄补正减点必须是非负整数。")
    if not 0 <= starting_luck <= 99:
        raise ValueError("当前幸运必须在 0–99 之间。")
    if age < 20:
        valid_distribution = (
            strength_loss + size_loss == band.teenage_strength_size_loss
            and constitution_loss == dexterity_loss == 0
        )
    else:
        valid_distribution = (
            strength_loss + constitution_loss + dexterity_loss == band.physical_loss
            and size_loss == 0
        )
    if not valid_distribution:
        raise ValueError("年龄补正减点合计或分配属性不符合当前年龄段。")

    adjusted = attributes.model_dump()
    for name, loss in (
        ("strength", strength_loss),
        ("constitution", constitution_loss),
        ("dexterity", dexterity_loss),
        ("size", size_loss),
        ("appearance", band.appearance_loss),
        ("education", band.teenage_education_loss),
    ):
        if adjusted[name] - loss < 1:
            raise ValueError(f"年龄补正后 {name} 不得低于 1；请调整原始属性或由 Keeper 裁定。")
        adjusted[name] -= loss

    education_rolls: list[EducationImprovementRoll] = []
    for _ in range(band.education_checks):
        percentile = _checked_roll(roll_percentile, sides=100)
        gain = 0
        if percentile > adjusted["education"]:
            gain = min(
                _checked_roll(roll_d10, sides=10),
                99 - adjusted["education"],
            )
            adjusted["education"] += gain
        education_rolls.append(
            EducationImprovementRoll(
                percentile=percentile,
                gain=gain,
                education_after=adjusted["education"],
            )
        )

    alternate_luck_roll: int | None = None
    if age < 20:
        alternate_luck_roll = sum(
            _checked_roll(roll_d6, sides=6) for _ in range(3)
        ) * 5
    return InvestigatorAgeAdjustmentResult(
        attributes=CharacterAttributes.model_validate(adjusted),
        starting_luck=(
            max(starting_luck, alternate_luck_roll)
            if alternate_luck_roll is not None
            else starting_luck
        ),
        education_rolls=tuple(education_rolls),
        alternate_luck_roll=alternate_luck_roll,
    )


def rebase_age_derived_skill_allocations(
    allocations: list[InvestigatorSkillAllocation],
    *,
    original_attributes: CharacterAttributes,
    adjusted_attributes: CharacterAttributes,
) -> list[InvestigatorSkillAllocation]:
    rebased: list[InvestigatorSkillAllocation] = []
    for allocation in allocations:
        old_base = resolve_expected_skill_base_value(
            allocation.skill_name, attributes=original_attributes
        )
        new_base = resolve_expected_skill_base_value(
            allocation.skill_name, attributes=adjusted_attributes
        )
        if (
            old_base is not None
            and new_base is not None
            and old_base.rule in {SkillBaseValueRule.DEXTERITY_HALF, SkillBaseValueRule.EDUCATION}
            and allocation.base_value == old_base.expected_base_value
        ):
            allocation = InvestigatorSkillAllocation(
                skill_name=allocation.skill_name,
                base_value=new_base.expected_base_value,
                occupation_points=allocation.occupation_points,
                personal_interest_points=allocation.personal_interest_points,
            )
        rebased.append(allocation)
    return rebased
