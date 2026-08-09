from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator

from coc_runner.domain.models import CharacterAttributes


class OccupationPointFormula(StrEnum):
    EDUCATION_X4 = "education_x4"
    EDUCATION_X2_PLUS_ATTRIBUTE_X2 = "education_x2_plus_attribute_x2"


class OccupationBonusAttribute(StrEnum):
    EDUCATION = "education"
    STRENGTH = "strength"
    DEXTERITY = "dexterity"
    APPEARANCE = "appearance"
    POWER = "power"


class SkillPointBudgetStatus(StrEnum):
    WITHIN_BUDGET = "within_budget"
    OVER_BUDGET = "over_budget"
    KEEPER_OVERRIDE = "keeper_override"


class SkillBaseValueRule(StrEnum):
    FIXED = "fixed"
    DEXTERITY_HALF = "dexterity_half"
    EDUCATION = "education"
    SPECIALIZATION = "specialization"


class SkillBaseValueIssueKind(StrEnum):
    MISMATCH = "mismatch"
    UNRECOGNIZED = "unrecognized"


class SkillBaseValueReviewStatus(StrEnum):
    VERIFIED = "verified"
    REQUIRES_KEEPER_OVERRIDE = "requires_keeper_override"
    KEEPER_OVERRIDE = "keeper_override"


OCCUPATION_POINT_FORMULA_LABELS: dict[OccupationPointFormula, str] = {
    OccupationPointFormula.EDUCATION_X4: "教育 EDU × 4",
    OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2: (
        "教育 EDU × 2 + 职业指定属性 × 2"
    ),
}

OCCUPATION_BONUS_ATTRIBUTE_LABELS: dict[OccupationBonusAttribute, str] = {
    OccupationBonusAttribute.EDUCATION: "教育 EDU",
    OccupationBonusAttribute.STRENGTH: "力量 STR",
    OccupationBonusAttribute.DEXTERITY: "敏捷 DEX",
    OccupationBonusAttribute.APPEARANCE: "外貌 APP",
    OccupationBonusAttribute.POWER: "意志 POW",
}


_WHITESPACE_PATTERN = re.compile(r"\s+")


def _skill_key(skill_name: str) -> str:
    return (
        _WHITESPACE_PATTERN.sub("", skill_name)
        .translate(
            str.maketrans(
                {
                    "(": "（",
                    ")": "）",
                    ":": "：",
                    "／": "/",
                }
            )
        )
        .casefold()
    )


# Fixed initial values transcribed from the repository blank character sheet.
# Attribute-derived and specialization skills are resolved separately below.
STANDARD_SKILL_FIXED_BASE_VALUES: dict[str, int] = {
    _skill_key(name): value
    for name, value in {
        "会计": 5,
        "人类学": 1,
        "估价": 5,
        "考古学": 1,
        "取悦": 15,
        "攀爬": 20,
        "计算机使用": 5,
        "计算机使用 Ω": 5,
        "信用评级": 0,
        "克苏鲁神话": 0,
        "Cthulhu Mythos": 0,
        "乔装": 5,
        "汽车驾驶": 20,
        "驾驶（汽车）": 20,
        "电气维修": 10,
        "电子学": 1,
        "电子学 Ω": 1,
        "话术": 5,
        "格斗（斗殴）": 25,
        "射击（手枪）": 20,
        "急救": 30,
        "历史": 5,
        "恐吓": 15,
        "跳跃": 20,
        "法律": 5,
        "图书馆使用": 20,
        "聆听": 20,
        "锁匠": 1,
        "机械维修": 10,
        "医学": 1,
        "博物学": 10,
        "导航": 10,
        "神秘学": 5,
        "操作重型机械": 1,
        "说服": 10,
        "精神分析": 1,
        "心理学": 10,
        "骑术": 5,
        "妙手": 10,
        "侦查": 25,
        "潜行": 20,
        "游泳": 20,
        "投掷": 20,
        "追踪": 10,
        "驯兽": 5,
        "潜水": 1,
        "爆破": 1,
        "读唇": 1,
        "催眠": 1,
        "炮术": 1,
    }.items()
}

_STANDARD_SPECIALIZATION_BASE_VALUES: dict[str, dict[str, int]] = {
    "格斗": {
        "斗殴": 25,
        "鞭子": 5,
        "电锯": 10,
        "斧": 15,
        "剑": 20,
        "绞具": 15,
        "链枷": 10,
        "矛": 20,
    },
    "射击": {
        "手枪": 20,
        "步枪/霰弹枪": 25,
        "冲锋枪": 15,
        "弓术": 15,
        "喷射器": 10,
        "机枪": 10,
        "重武器": 10,
    },
}


class InvestigatorSkillBaseValueExpectation(BaseModel):
    expected_base_value: int = Field(ge=0, le=100)
    rule: SkillBaseValueRule
    rule_label: str


class InvestigatorSkillBaseValueIssue(BaseModel):
    skill_name: str
    submitted_base_value: int = Field(ge=0, le=100)
    expected_base_value: int | None = Field(default=None, ge=0, le=100)
    issue_kind: SkillBaseValueIssueKind
    expected_rule: SkillBaseValueRule | None = None


class InvestigatorSkillBaseValueReview(BaseModel):
    status: SkillBaseValueReviewStatus
    checked_skill_count: int = Field(ge=0)
    verified_skill_count: int = Field(ge=0)
    mismatch_count: int = Field(ge=0)
    unrecognized_count: int = Field(ge=0)
    issues: list[InvestigatorSkillBaseValueIssue] = Field(default_factory=list)
    all_verified: bool
    keeper_override_used: bool
    save_allowed: bool


class InvestigatorSkillAllocation(BaseModel):
    skill_name: str = Field(min_length=1, max_length=120)
    base_value: int = Field(ge=0, le=100)
    occupation_points: int = Field(ge=0, le=100)
    personal_interest_points: int = Field(ge=0, le=100)

    @field_validator("skill_name", mode="before")
    @classmethod
    def normalize_skill_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_final_score(self) -> "InvestigatorSkillAllocation":
        if self.final_score > 100:
            raise ValueError(
                f"技能“{self.skill_name}”的基础、职业与兴趣点合计不能超过 100。"
            )
        if self.skill_name.casefold() in {"克苏鲁神话", "cthulhu mythos"} and (
            self.occupation_points or self.personal_interest_points
        ):
            raise ValueError("创建调查员时不能向克苏鲁神话分配职业点或兴趣点。")
        return self

    @property
    def final_score(self) -> int:
        return self.base_value + self.occupation_points + self.personal_interest_points


def _skill_specialization(skill_key: str, prefix: str) -> str | None:
    normalized_prefix = _skill_key(prefix)
    parenthesized_prefix = f"{normalized_prefix}（"
    if skill_key.startswith(parenthesized_prefix) and skill_key.endswith("）"):
        specialization = skill_key[len(parenthesized_prefix) : -1]
        return specialization or None
    colon_prefix = f"{normalized_prefix}："
    if skill_key.startswith(colon_prefix):
        specialization = skill_key[len(colon_prefix) :]
        return specialization or None
    return None


def resolve_expected_skill_base_value(
    skill_name: str,
    *,
    attributes: CharacterAttributes,
) -> InvestigatorSkillBaseValueExpectation | None:
    skill_key = _skill_key(skill_name)
    if skill_key in STANDARD_SKILL_FIXED_BASE_VALUES:
        return InvestigatorSkillBaseValueExpectation(
            expected_base_value=STANDARD_SKILL_FIXED_BASE_VALUES[skill_key],
            rule=SkillBaseValueRule.FIXED,
            rule_label="空白人物卡固定初始值",
        )
    if skill_key == _skill_key("闪避"):
        return InvestigatorSkillBaseValueExpectation(
            expected_base_value=attributes.dexterity // 2,
            rule=SkillBaseValueRule.DEXTERITY_HALF,
            rule_label="敏捷 DEX ÷ 2，向下取整",
        )
    if skill_key == _skill_key("母语") or _skill_specialization(
        skill_key,
        "母语",
    ):
        return InvestigatorSkillBaseValueExpectation(
            expected_base_value=attributes.education,
            rule=SkillBaseValueRule.EDUCATION,
            rule_label="教育 EDU",
        )

    for prefix in ("艺术", "艺术与手艺", "艺术/手艺"):
        if _skill_specialization(skill_key, prefix):
            return InvestigatorSkillBaseValueExpectation(
                expected_base_value=5,
                rule=SkillBaseValueRule.SPECIALIZATION,
                rule_label="艺术/手艺专业化初始值 5",
            )
    for prefix, base_value in (("外语", 1), ("生存", 10), ("学问", 1)):
        if _skill_specialization(skill_key, prefix):
            return InvestigatorSkillBaseValueExpectation(
                expected_base_value=base_value,
                rule=SkillBaseValueRule.SPECIALIZATION,
                rule_label=f"{prefix}专业化初始值 {base_value}",
            )

    science_specialization = _skill_specialization(skill_key, "科学")
    if science_specialization:
        base_value = 10 if science_specialization == _skill_key("数学") else 1
        return InvestigatorSkillBaseValueExpectation(
            expected_base_value=base_value,
            rule=SkillBaseValueRule.SPECIALIZATION,
            rule_label=f"科学专业化初始值 {base_value}",
        )

    driving_specialization = _skill_specialization(skill_key, "驾驶")
    if driving_specialization:
        base_value = 20 if driving_specialization == _skill_key("汽车") else 1
        return InvestigatorSkillBaseValueExpectation(
            expected_base_value=base_value,
            rule=SkillBaseValueRule.SPECIALIZATION,
            rule_label=f"驾驶专业化初始值 {base_value}",
        )

    for prefix, specializations in _STANDARD_SPECIALIZATION_BASE_VALUES.items():
        specialization = _skill_specialization(skill_key, prefix)
        if specialization is None:
            continue
        base_value = specializations.get(specialization)
        if base_value is None:
            return None
        return InvestigatorSkillBaseValueExpectation(
            expected_base_value=base_value,
            rule=SkillBaseValueRule.SPECIALIZATION,
            rule_label=f"{prefix}专业化初始值 {base_value}",
        )
    return None


def review_investigator_skill_base_values(
    *,
    attributes: CharacterAttributes,
    allocations: list[InvestigatorSkillAllocation],
    keeper_override_used: bool = False,
) -> InvestigatorSkillBaseValueReview:
    issues: list[InvestigatorSkillBaseValueIssue] = []
    for allocation in allocations:
        expectation = resolve_expected_skill_base_value(
            allocation.skill_name,
            attributes=attributes,
        )
        if expectation is None:
            issues.append(
                InvestigatorSkillBaseValueIssue(
                    skill_name=allocation.skill_name,
                    submitted_base_value=allocation.base_value,
                    issue_kind=SkillBaseValueIssueKind.UNRECOGNIZED,
                )
            )
            continue
        if allocation.base_value != expectation.expected_base_value:
            issues.append(
                InvestigatorSkillBaseValueIssue(
                    skill_name=allocation.skill_name,
                    submitted_base_value=allocation.base_value,
                    expected_base_value=expectation.expected_base_value,
                    issue_kind=SkillBaseValueIssueKind.MISMATCH,
                    expected_rule=expectation.rule,
                )
            )
    mismatch_count = sum(
        issue.issue_kind == SkillBaseValueIssueKind.MISMATCH for issue in issues
    )
    unrecognized_count = sum(
        issue.issue_kind == SkillBaseValueIssueKind.UNRECOGNIZED for issue in issues
    )
    all_verified = not issues
    if all_verified:
        status = SkillBaseValueReviewStatus.VERIFIED
    elif keeper_override_used:
        status = SkillBaseValueReviewStatus.KEEPER_OVERRIDE
    else:
        status = SkillBaseValueReviewStatus.REQUIRES_KEEPER_OVERRIDE
    return InvestigatorSkillBaseValueReview(
        status=status,
        checked_skill_count=len(allocations),
        verified_skill_count=len(allocations) - len(issues),
        mismatch_count=mismatch_count,
        unrecognized_count=unrecognized_count,
        issues=issues,
        all_verified=all_verified,
        keeper_override_used=keeper_override_used,
        save_allowed=all_verified or keeper_override_used,
    )


class InvestigatorSkillPointBudget(BaseModel):
    occupation_formula: OccupationPointFormula
    occupation_formula_label: str
    occupation_bonus_attribute: OccupationBonusAttribute | None = None
    occupation_bonus_attribute_label: str | None = None
    occupation_budget: int = Field(ge=0)
    occupation_spent: int = Field(ge=0)
    occupation_remaining: int
    personal_interest_budget: int = Field(ge=0)
    personal_interest_spent: int = Field(ge=0)
    personal_interest_remaining: int
    status: SkillPointBudgetStatus
    within_budget: bool
    keeper_override_used: bool
    save_allowed: bool


def calculate_occupation_skill_point_budget(
    attributes: CharacterAttributes,
    *,
    formula: OccupationPointFormula,
    bonus_attribute: OccupationBonusAttribute | None,
) -> int:
    if formula == OccupationPointFormula.EDUCATION_X4:
        if bonus_attribute is not None:
            raise ValueError("使用 EDU × 4 时不应再选择职业加成属性。")
        return attributes.education * 4
    if bonus_attribute is None:
        raise ValueError("使用 EDU × 2 + 属性 × 2 时必须选择职业加成属性。")
    return attributes.education * 2 + getattr(attributes, bonus_attribute.value) * 2


def calculate_personal_interest_skill_point_budget(
    attributes: CharacterAttributes,
) -> int:
    return attributes.intelligence * 2


def calculate_investigator_skill_point_budget(
    *,
    attributes: CharacterAttributes,
    formula: OccupationPointFormula,
    bonus_attribute: OccupationBonusAttribute | None,
    allocations: list[InvestigatorSkillAllocation],
    keeper_override_used: bool = False,
) -> InvestigatorSkillPointBudget:
    occupation_budget = calculate_occupation_skill_point_budget(
        attributes,
        formula=formula,
        bonus_attribute=bonus_attribute,
    )
    personal_interest_budget = calculate_personal_interest_skill_point_budget(attributes)
    occupation_spent = sum(item.occupation_points for item in allocations)
    personal_interest_spent = sum(item.personal_interest_points for item in allocations)
    within_budget = (
        occupation_spent <= occupation_budget
        and personal_interest_spent <= personal_interest_budget
    )
    status = (
        SkillPointBudgetStatus.WITHIN_BUDGET
        if within_budget
        else (
            SkillPointBudgetStatus.KEEPER_OVERRIDE
            if keeper_override_used
            else SkillPointBudgetStatus.OVER_BUDGET
        )
    )
    return InvestigatorSkillPointBudget(
        occupation_formula=formula,
        occupation_formula_label=OCCUPATION_POINT_FORMULA_LABELS[formula],
        occupation_bonus_attribute=bonus_attribute,
        occupation_bonus_attribute_label=(
            OCCUPATION_BONUS_ATTRIBUTE_LABELS[bonus_attribute]
            if bonus_attribute is not None
            else None
        ),
        occupation_budget=occupation_budget,
        occupation_spent=occupation_spent,
        occupation_remaining=occupation_budget - occupation_spent,
        personal_interest_budget=personal_interest_budget,
        personal_interest_spent=personal_interest_spent,
        personal_interest_remaining=personal_interest_budget - personal_interest_spent,
        status=status,
        within_budget=within_budget,
        keeper_override_used=keeper_override_used,
        save_allowed=within_budget or keeper_override_used,
    )
