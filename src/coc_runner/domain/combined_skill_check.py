from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import InvestigationRule, RollOutcome, evaluate_d100_roll


COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.9 组合技能检定"
    "（书页 70 / PDF 78）"
)
COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE = "COC七版规则空白卡.xlsx · 人物卡技能字段"
COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE = "house_rules.md 4.2, 6.1-6.5"


class CombinedSkillCheckResolutionMode(StrEnum):
    ANY_SUCCESS = "any_success"
    ALL_SUCCEED = "all_succeed"


@dataclass(frozen=True, slots=True)
class CombinedSkillCheckSkillResult:
    skill_name: str
    skill_value: int
    outcome: RollOutcome
    success: bool


@dataclass(frozen=True, slots=True)
class CombinedSkillCheckResult:
    resolution_mode: CombinedSkillCheckResolutionMode
    roll_total: int
    aggregate_target: int
    aggregate_success: bool
    skill_results: tuple[CombinedSkillCheckSkillResult, ...]


def combined_skill_check_target(
    *,
    mode: CombinedSkillCheckResolutionMode,
    skills: Sequence[tuple[str, int]],
) -> int:
    normalized = _validate_combined_skills(skills)
    values = [skill_value for _skill_name, skill_value in normalized]
    if mode == CombinedSkillCheckResolutionMode.ANY_SUCCESS:
        return max(values)
    if mode == CombinedSkillCheckResolutionMode.ALL_SUCCEED:
        return min(values)
    raise ValueError(f"unsupported combined skill check mode: {mode}")


def evaluate_combined_skill_check(
    *,
    mode: CombinedSkillCheckResolutionMode,
    skills: Sequence[tuple[str, int]],
    roll_total: int,
    rule: InvestigationRule = InvestigationRule.STANDARD,
) -> CombinedSkillCheckResult:
    normalized = _validate_combined_skills(skills)
    if not 1 <= roll_total <= 100:
        raise ValueError("combined skill check roll must be between 1 and 100")
    skill_results = tuple(
        _evaluate_skill(skill_name, skill_value, roll_total=roll_total, rule=rule)
        for skill_name, skill_value in normalized
    )
    if mode == CombinedSkillCheckResolutionMode.ANY_SUCCESS:
        aggregate_success = any(result.success for result in skill_results)
    elif mode == CombinedSkillCheckResolutionMode.ALL_SUCCEED:
        aggregate_success = all(result.success for result in skill_results)
    else:
        raise ValueError(f"unsupported combined skill check mode: {mode}")
    return CombinedSkillCheckResult(
        resolution_mode=mode,
        roll_total=roll_total,
        aggregate_target=combined_skill_check_target(mode=mode, skills=normalized),
        aggregate_success=aggregate_success,
        skill_results=skill_results,
    )


def _validate_combined_skills(
    skills: Sequence[tuple[str, int]],
) -> tuple[tuple[str, int], ...]:
    normalized = tuple((str(name).strip(), int(value)) for name, value in skills)
    if not 2 <= len(normalized) <= 4:
        raise ValueError("combined skill checks require 2-4 skills")
    if any(not name for name, _value in normalized):
        raise ValueError("combined skill check names must not be blank")
    if len({name.casefold() for name, _value in normalized}) != len(normalized):
        raise ValueError("combined skill check names must be unique")
    if any(not 1 <= value <= 100 for _name, value in normalized):
        raise ValueError("combined skill check values must be between 1 and 100")
    return normalized


def _evaluate_skill(
    skill_name: str,
    skill_value: int,
    *,
    roll_total: int,
    rule: InvestigationRule,
) -> CombinedSkillCheckSkillResult:
    outcome = evaluate_d100_roll(roll_total, skill_value, rule=rule)
    return CombinedSkillCheckSkillResult(
        skill_name=skill_name,
        skill_value=skill_value,
        outcome=outcome,
        success=outcome not in {RollOutcome.FAILURE, RollOutcome.FUMBLE},
    )
