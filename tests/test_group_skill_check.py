from __future__ import annotations

import pytest

from coc_runner.domain.group_skill_check import (
    GroupSkillCheckResolutionMode,
    evaluate_group_skill_check,
)


def test_any_success_group_check_accepts_one_success() -> None:
    assert evaluate_group_skill_check(
        mode=GroupSkillCheckResolutionMode.ANY_SUCCESS,
        participant_successes=[False, True, False],
    )


def test_all_succeed_group_check_requires_every_success() -> None:
    assert evaluate_group_skill_check(
        mode=GroupSkillCheckResolutionMode.ALL_SUCCEED,
        participant_successes=[True, True],
    )
    assert not evaluate_group_skill_check(
        mode=GroupSkillCheckResolutionMode.ALL_SUCCEED,
        participant_successes=[True, False],
    )


@pytest.mark.parametrize("participant_successes", [[], [True], [True] * 5])
def test_group_check_rejects_participant_counts_outside_two_to_four(
    participant_successes: list[bool],
) -> None:
    with pytest.raises(ValueError, match="2-4"):
        evaluate_group_skill_check(
            mode=GroupSkillCheckResolutionMode.ANY_SUCCESS,
            participant_successes=participant_successes,
        )
