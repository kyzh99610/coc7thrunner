from __future__ import annotations

import re
from dataclasses import dataclass


COC7_DEVELOPMENT_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.11 经验奖励：幕间成长（PDF p79 / 印刷页71）"
)
COC7_LUCK_RECOVERY_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 可选规则：幸运恢复（PDF p83 / 印刷页75）"
)
COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE = (
    "COC七版规则空白卡.xlsx · 人物卡技能成长栏 / 技能增长 / 幸运"
)

_SKILL_NAME_SEPARATOR_PATTERN = re.compile(r"[\s()（）·._\-/]+")
_DEVELOPMENT_EXCLUDED_SKILL_KEYS = frozenset(
    {
        "信用评级",
        "信用",
        "creditrating",
        "克苏鲁神话",
        "cthulhumythos",
    }
)
_CTHULHU_MYTHOS_SKILL_KEYS = frozenset({"克苏鲁神话", "cthulhumythos"})


@dataclass(frozen=True)
class SkillDevelopmentResolution:
    improvement_succeeded: bool
    skill_before: int
    skill_increase: int
    skill_after: int


@dataclass(frozen=True)
class LuckRecoveryResolution:
    recovery_succeeded: bool
    luck_before: int
    luck_increase_rolled: int
    luck_recovered: int
    luck_after: int


@dataclass(frozen=True)
class SkillMasterySanityResolution:
    mastery_reached: bool
    sanity_before: int
    sanity_increase_rolled: int
    sanity_recovered: int
    sanity_after: int
    maximum_sanity: int


def normalize_development_skill_name(skill_name: str) -> str:
    return _SKILL_NAME_SEPARATOR_PATTERN.sub("", skill_name.strip().casefold())


def is_development_excluded_skill(skill_name: str) -> bool:
    return normalize_development_skill_name(skill_name) in _DEVELOPMENT_EXCLUDED_SKILL_KEYS


def skill_development_mark_eligibility(
    *,
    skill_name: str,
    check_succeeded: bool,
    bonus_dice: int,
) -> tuple[bool, str]:
    if not check_succeeded:
        return False, "check_failed"
    if bonus_dice < 0:
        raise ValueError("bonus_dice must be non-negative")
    if bonus_dice > 0:
        return False, "bonus_dice_used"
    if is_development_excluded_skill(skill_name):
        return False, "skill_excluded"
    return True, "eligible"


def resolve_skill_development(
    *,
    current_skill: int,
    improvement_roll: int,
    increase_roll: int | None,
) -> SkillDevelopmentResolution:
    if current_skill < 0:
        raise ValueError("current_skill must be non-negative")
    if not 1 <= improvement_roll <= 100:
        raise ValueError("improvement_roll must be between 1 and 100")
    improvement_succeeded = improvement_roll > current_skill or improvement_roll >= 96
    if improvement_succeeded:
        if increase_roll is None or not 1 <= increase_roll <= 10:
            raise ValueError("successful improvement requires an increase_roll between 1 and 10")
    elif increase_roll is not None:
        raise ValueError("failed improvement must not include an increase_roll")
    applied_increase = increase_roll or 0
    return SkillDevelopmentResolution(
        improvement_succeeded=improvement_succeeded,
        skill_before=current_skill,
        skill_increase=applied_increase,
        skill_after=current_skill + applied_increase,
    )


def resolve_luck_recovery(
    *,
    current_luck: int,
    recovery_roll: int,
    increase_roll: int | None,
) -> LuckRecoveryResolution:
    if not 0 <= current_luck <= 99:
        raise ValueError("current_luck must be between 0 and 99")
    if not 1 <= recovery_roll <= 100:
        raise ValueError("recovery_roll must be between 1 and 100")
    recovery_succeeded = recovery_roll > current_luck
    if recovery_succeeded:
        if increase_roll is None or not 1 <= increase_roll <= 10:
            raise ValueError("successful Luck recovery requires an increase_roll between 1 and 10")
    elif increase_roll is not None:
        raise ValueError("failed Luck recovery must not include an increase_roll")
    rolled_increase = increase_roll or 0
    luck_after = min(99, current_luck + rolled_increase) if recovery_succeeded else current_luck
    return LuckRecoveryResolution(
        recovery_succeeded=recovery_succeeded,
        luck_before=current_luck,
        luck_increase_rolled=rolled_increase,
        luck_recovered=luck_after - current_luck,
        luck_after=luck_after,
    )


def skill_mastery_sanity_award_required(*, skill_before: int, skill_after: int) -> bool:
    return skill_before < 90 <= skill_after


def resolve_skill_mastery_sanity(
    *,
    skill_before: int,
    skill_after: int,
    current_sanity: int,
    cthulhu_mythos: int,
    sanity_die_results: tuple[int, ...],
) -> SkillMasterySanityResolution:
    if not 0 <= current_sanity <= 99:
        raise ValueError("current_sanity must be between 0 and 99")
    if not 0 <= cthulhu_mythos <= 99:
        raise ValueError("cthulhu_mythos must be between 0 and 99")
    mastery_reached = skill_mastery_sanity_award_required(
        skill_before=skill_before,
        skill_after=skill_after,
    )
    if mastery_reached:
        if len(sanity_die_results) != 2 or any(not 1 <= value <= 6 for value in sanity_die_results):
            raise ValueError("mastery SAN award requires exactly two d6 results")
    elif sanity_die_results:
        raise ValueError("mastery SAN dice are only valid when a skill first reaches 90")
    maximum_sanity = 99 - cthulhu_mythos
    rolled_increase = sum(sanity_die_results)
    sanity_after = min(maximum_sanity, current_sanity + rolled_increase) if mastery_reached else current_sanity
    sanity_after = max(current_sanity, sanity_after)
    return SkillMasterySanityResolution(
        mastery_reached=mastery_reached,
        sanity_before=current_sanity,
        sanity_increase_rolled=rolled_increase,
        sanity_recovered=sanity_after - current_sanity,
        sanity_after=sanity_after,
        maximum_sanity=maximum_sanity,
    )


def cthulhu_mythos_skill_value(skills: dict[str, int]) -> int:
    for skill_name, value in skills.items():
        if normalize_development_skill_name(skill_name) in _CTHULHU_MYTHOS_SKILL_KEYS:
            return max(0, min(99, int(value)))
    return 0
