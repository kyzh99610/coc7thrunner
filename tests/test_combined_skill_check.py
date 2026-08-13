from __future__ import annotations

import pytest

from coc_runner.domain.combined_skill_check import (
    CombinedSkillCheckResolutionMode,
    combined_skill_check_target,
    evaluate_combined_skill_check,
)
from coc_runner.domain.dice import RollOutcome


def test_any_success_uses_one_roll_against_each_skill() -> None:
    result = evaluate_combined_skill_check(
        mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
        skills=[("侦查", 70), ("心理学", 35)],
        roll_total=50,
    )

    assert result.roll_total == 50
    assert result.aggregate_target == 70
    assert result.aggregate_success is True
    assert [item.outcome for item in result.skill_results] == [
        RollOutcome.SUCCESS,
        RollOutcome.FAILURE,
    ]
    assert [item.success for item in result.skill_results] == [True, False]


def test_all_succeed_uses_the_same_roll_and_requires_every_skill() -> None:
    failed = evaluate_combined_skill_check(
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
        skills=[("机械维修", 65), ("电气维修", 40)],
        roll_total=50,
    )
    succeeded = evaluate_combined_skill_check(
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
        skills=[("机械维修", 65), ("电气维修", 40)],
        roll_total=30,
    )

    assert failed.aggregate_target == 40
    assert failed.aggregate_success is False
    assert succeeded.aggregate_success is True
    assert combined_skill_check_target(
        mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
        skills=[("机械维修", 65), ("电气维修", 40)],
    ) == 65
    assert combined_skill_check_target(
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
        skills=[("机械维修", 65), ("电气维修", 40)],
    ) == 40


@pytest.mark.parametrize(
    "skills, message",
    [
        ([("侦查", 70)], "2-4"),
        ([("侦查", 70)] * 5, "2-4"),
        ([("侦查", 70), ("侦查", 70)], "unique"),
        ([("", 70), ("心理学", 35)], "blank"),
        ([("克苏鲁神话", 0), ("心理学", 35)], "between 1 and 100"),
    ],
)
def test_combined_skill_check_rejects_ambiguous_or_unsupported_skills(
    skills: list[tuple[str, int]],
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        evaluate_combined_skill_check(
            mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
            skills=skills,
            roll_total=30,
        )


@pytest.mark.parametrize("roll_total", [0, 101])
def test_combined_skill_check_rejects_invalid_roll_total(roll_total: int) -> None:
    with pytest.raises(ValueError, match="between 1 and 100"):
        evaluate_combined_skill_check(
            mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
            skills=[("侦查", 70), ("心理学", 35)],
            roll_total=roll_total,
        )
