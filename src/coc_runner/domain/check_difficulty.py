from __future__ import annotations

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import D100Roll, InvestigationRule, RollOutcome, evaluate_d100_roll


class CheckDifficulty(StrEnum):
    REGULAR = "regular"
    HARD = "hard"
    EXTREME = "extreme"


def difficulty_target(value: int, difficulty: CheckDifficulty | str) -> int:
    """Keep the full score for roll grading; this is only the task threshold."""
    if value < 1:
        raise ValueError("check value must be positive")
    divisor = {CheckDifficulty.REGULAR: 1, CheckDifficulty.HARD: 2,
               CheckDifficulty.EXTREME: 5}[CheckDifficulty(difficulty)]
    return max(1, value // divisor)


def meets_difficulty(outcome: RollOutcome | str, difficulty: CheckDifficulty | str) -> bool:
    rank = {RollOutcome.FUMBLE: 0, RollOutcome.FAILURE: 0,
            RollOutcome.SUCCESS: 1, RollOutcome.HARD_SUCCESS: 2,
            RollOutcome.EXTREME_SUCCESS: 3, RollOutcome.CRITICAL_SUCCESS: 4}
    required = {CheckDifficulty.REGULAR: 1, CheckDifficulty.HARD: 2,
                CheckDifficulty.EXTREME: 3}
    return rank[RollOutcome(outcome)] >= required[CheckDifficulty(difficulty)]


def rolled_against(roll: D100Roll, difficulty: CheckDifficulty | str) -> D100Roll:
    """The roll as this task sees it: a harder task widens the fumble, not the skill."""
    return roll.needing(difficulty_target(roll.target, difficulty))


def outcomes_against(
    total: int, target: int, difficulty: CheckDifficulty | str, *, rule: InvestigationRule = InvestigationRule.STANDARD,
) -> set[RollOutcome]:
    """What a saved check may say; older saves called a 96 on a hard task a plain failure."""
    needed = difficulty_target(target, difficulty)
    return {evaluate_d100_roll(total, target, rule=rule), evaluate_d100_roll(total, target, rule=rule, needed=needed)}


def difficulty_label(difficulty: CheckDifficulty | str, language: str = "zh-CN") -> str:
    value = CheckDifficulty(difficulty)
    if language == "zh-CN":
        return {CheckDifficulty.REGULAR: "常规", CheckDifficulty.HARD: "困难",
                CheckDifficulty.EXTREME: "极难"}[value]
    return value.value


def investigation_roll_note(
    rule: InvestigationRule | str | None, total: int | None, *,
    opponent_total: int | None = None, language: str = "zh-CN",
) -> str:
    if rule != InvestigationRule.WIDE:
        return ""
    zh = language == "zh-CN"
    notes = ["本团自然 01–05 大成功，96–100 大失败，优先于阈值" if zh else
             "Natural 01–05 critical and 96–100 fumble override thresholds"]
    if opponent_total is not None:
        notes.append("01 优先于 02–05" if zh else "01 outranks 02–05")
    if total is not None and total >= 96:
        notes.append("不能花幸运或孤注一掷" if zh else "no Luck spending or pushing")
    if 1 in (total, opponent_total):
        notes.append("01 大成功·极：可以给一点额外的好处" if zh else "01: Keeper checks extra benefits")
    if 100 in (total, opponent_total):
        notes.append("100：可以加一点额外的代价" if zh else "100: Keeper checks extra costs")
    return ("；" if zh else "; ").join(notes)
