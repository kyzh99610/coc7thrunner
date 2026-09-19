from __future__ import annotations

import pytest

from coc_runner.domain.group_skill_check import (
    GroupSkillCheckResolutionMode,
    GroupSkillCheckSkillMode,
    evaluate_group_skill_check,
    validate_group_skill_names,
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


def test_group_skill_modes_distinguish_shared_and_complementary_skills() -> None:
    assert validate_group_skill_names(
        mode=GroupSkillCheckSkillMode.SHARED_SKILL,
        skill_names=["图书馆使用", "图书馆使用"],
    ) == ("图书馆使用", "图书馆使用")
    assert validate_group_skill_names(
        mode=GroupSkillCheckSkillMode.COMPLEMENTARY_SKILLS,
        skill_names=["魅惑", "恐吓"],
    ) == ("魅惑", "恐吓")


@pytest.mark.parametrize(
    ("mode", "skills"),
    [
        (GroupSkillCheckSkillMode.SHARED_SKILL, ["魅惑", "恐吓"]),
        (GroupSkillCheckSkillMode.COMPLEMENTARY_SKILLS, ["侦查", "侦查"]),
    ],
)
def test_group_skill_modes_reject_ambiguous_skill_relationships(
    mode: GroupSkillCheckSkillMode,
    skills: list[str],
) -> None:
    with pytest.raises(ValueError):
        validate_group_skill_names(mode=mode, skill_names=skills)
