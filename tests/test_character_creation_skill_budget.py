from __future__ import annotations

import pytest

from coc_runner.domain.character_creation import (
    InvestigatorSkillAllocation,
    OccupationBonusAttribute,
    OccupationPointFormula,
    SkillBaseValueReviewStatus,
    SkillBaseValueRule,
    SkillPointBudgetStatus,
    calculate_investigator_skill_point_budget,
    calculate_occupation_skill_point_budget,
    calculate_personal_interest_skill_point_budget,
    resolve_expected_skill_base_value,
    review_investigator_skill_base_values,
    suggested_investigator_skill_names,
)
from coc_runner.domain.models import CharacterAttributes


def _attributes() -> CharacterAttributes:
    return CharacterAttributes(
        strength=50,
        constitution=55,
        size=60,
        dexterity=65,
        appearance=45,
        intelligence=70,
        power=60,
        education=75,
    )


def _allocation(
    name: str,
    *,
    base: int = 0,
    occupation: int = 0,
    interest: int = 0,
) -> InvestigatorSkillAllocation:
    return InvestigatorSkillAllocation(
        skill_name=name,
        base_value=base,
        occupation_points=occupation,
        personal_interest_points=interest,
    )


def test_coc7e_creation_budgets_follow_selected_occupation_formula_and_int_x2() -> None:
    attributes = _attributes()

    assert calculate_occupation_skill_point_budget(
        attributes,
        formula=OccupationPointFormula.EDUCATION_X4,
        bonus_attribute=None,
    ) == 300
    assert calculate_occupation_skill_point_budget(
        attributes,
        formula=OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
        bonus_attribute=OccupationBonusAttribute.DEXTERITY,
    ) == 280
    assert calculate_occupation_skill_point_budget(
        attributes,
        formula=OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
        bonus_attribute=OccupationBonusAttribute.EDUCATION,
    ) == 300
    assert calculate_personal_interest_skill_point_budget(attributes) == 140


def test_exact_boundary_allocation_is_deterministically_accepted() -> None:
    budget = calculate_investigator_skill_point_budget(
        attributes=_attributes(),
        formula=OccupationPointFormula.EDUCATION_X4,
        bonus_attribute=None,
        allocations=[
            _allocation("职业一", occupation=100),
            _allocation("职业二", occupation=100),
            _allocation("职业三", occupation=100),
            _allocation("兴趣一", interest=100),
            _allocation("兴趣二", interest=40),
        ],
    )

    assert budget.occupation_remaining == 0
    assert budget.personal_interest_remaining == 0
    assert budget.status == SkillPointBudgetStatus.WITHIN_BUDGET
    assert budget.within_budget is True
    assert budget.save_allowed is True


def test_over_budget_allocation_requires_explicit_keeper_override() -> None:
    allocations = [
        _allocation("技能一", occupation=80),
        _allocation("技能二", occupation=80),
        _allocation("技能三", occupation=80),
        _allocation("技能四", occupation=80),
    ]

    blocked = calculate_investigator_skill_point_budget(
        attributes=_attributes(),
        formula=OccupationPointFormula.EDUCATION_X4,
        bonus_attribute=None,
        allocations=allocations,
    )
    overridden = calculate_investigator_skill_point_budget(
        attributes=_attributes(),
        formula=OccupationPointFormula.EDUCATION_X4,
        bonus_attribute=None,
        allocations=allocations,
        keeper_override_used=True,
    )

    assert blocked.occupation_remaining == -20
    assert blocked.status == SkillPointBudgetStatus.OVER_BUDGET
    assert blocked.save_allowed is False
    assert overridden.status == SkillPointBudgetStatus.KEEPER_OVERRIDE
    assert overridden.save_allowed is True


def test_formula_shape_and_forbidden_mythos_allocation_fail_closed() -> None:
    with pytest.raises(ValueError, match="使用 EDU × 2 \\+ 属性 × 2 时要选择职业加成属性。"):
        calculate_occupation_skill_point_budget(
            _attributes(),
            formula=OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
            bonus_attribute=None,
        )
    with pytest.raises(ValueError, match="不应再选择"):
        calculate_occupation_skill_point_budget(
            _attributes(),
            formula=OccupationPointFormula.EDUCATION_X4,
            bonus_attribute=OccupationBonusAttribute.POWER,
        )
    with pytest.raises(ValueError, match="克苏鲁神话"):
        _allocation("克苏鲁神话", occupation=1)


@pytest.mark.parametrize(
    ("skill_name", "expected_base", "expected_rule"),
    [
        ("侦查", 25, SkillBaseValueRule.FIXED),
        ("图书馆使用", 20, SkillBaseValueRule.FIXED),
        ("心理学", 10, SkillBaseValueRule.FIXED),
        ("闪避", 32, SkillBaseValueRule.DEXTERITY_HALF),
        ("母语（中文）", 75, SkillBaseValueRule.EDUCATION),
        ("科学（数学）", 10, SkillBaseValueRule.SPECIALIZATION),
        ("科学（生物学）", 1, SkillBaseValueRule.SPECIALIZATION),
        ("格斗（剑）", 20, SkillBaseValueRule.SPECIALIZATION),
        ("射击（步枪／霰弹枪）", 25, SkillBaseValueRule.SPECIALIZATION),
        ("驾驶（汽车）", 20, SkillBaseValueRule.FIXED),
    ],
)
def test_blank_card_skill_base_values_are_resolved_deterministically(
    skill_name: str,
    expected_base: int,
    expected_rule: SkillBaseValueRule,
) -> None:
    expectation = resolve_expected_skill_base_value(
        skill_name,
        attributes=_attributes(),
    )

    assert expectation is not None
    assert expectation.expected_base_value == expected_base
    assert expectation.rule == expected_rule


def test_unknown_or_unsupported_specialization_has_no_guessed_base_value() -> None:
    assert resolve_expected_skill_base_value(
        "自定义调查术",
        attributes=_attributes(),
    ) is None
    assert resolve_expected_skill_base_value(
        "格斗（自创兵器）",
        attributes=_attributes(),
    ) is None


@pytest.mark.parametrize("modern_era", [False, True])
def test_skill_suggestions_only_include_recognized_allocatable_names(
    modern_era: bool,
) -> None:
    names = suggested_investigator_skill_names(modern_era=modern_era)

    assert names == tuple(sorted(set(names)))
    assert {"会计", "聆听", "法律", "闪避", "母语", "科学（生物学）"} <= set(
        names
    )
    assert "克苏鲁神话" not in names
    assert "Cthulhu Mythos" not in names
    assert ("计算机使用 Ω" in names) is modern_era
    assert ("电子学 Ω" in names) is modern_era
    for name in names:
        assert (
            resolve_expected_skill_base_value(name, attributes=_attributes())
            is not None
        )


def test_skill_base_review_blocks_mismatch_and_unknown_until_keeper_override() -> None:
    allocations = [
        _allocation("侦查", base=99),
        _allocation("心理学", base=10),
        _allocation("自定义调查术", base=1),
    ]

    blocked = review_investigator_skill_base_values(
        attributes=_attributes(),
        allocations=allocations,
    )
    overridden = review_investigator_skill_base_values(
        attributes=_attributes(),
        allocations=allocations,
        keeper_override_used=True,
    )

    assert blocked.status == SkillBaseValueReviewStatus.REQUIRES_KEEPER_OVERRIDE
    assert blocked.verified_skill_count == 1
    assert blocked.mismatch_count == 1
    assert blocked.unrecognized_count == 1
    assert blocked.save_allowed is False
    assert [issue.skill_name for issue in blocked.issues] == [
        "侦查",
        "自定义调查术",
    ]
    assert blocked.issues[0].expected_base_value == 25
    assert blocked.issues[1].expected_base_value is None
    assert overridden.status == SkillBaseValueReviewStatus.KEEPER_OVERRIDE
    assert overridden.save_allowed is True
