from __future__ import annotations

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import RollOutcome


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


def difficulty_label(difficulty: CheckDifficulty | str, language: str = "zh-CN") -> str:
    value = CheckDifficulty(difficulty)
    if language == "zh-CN":
        return {CheckDifficulty.REGULAR: "常规", CheckDifficulty.HARD: "困难",
                CheckDifficulty.EXTREME: "极难"}[value]
    return value.value
