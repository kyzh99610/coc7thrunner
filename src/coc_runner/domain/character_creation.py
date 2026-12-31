from __future__ import annotations

import re
from collections.abc import Mapping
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


class CreditRatingIssueKind(StrEnum):
    MISSING = "missing"
    DUPLICATE = "duplicate"
    BELOW_OCCUPATION_MINIMUM = "below_occupation_minimum"
    ABOVE_OCCUPATION_MAXIMUM = "above_occupation_maximum"
    MINIMUM_NOT_PAID_WITH_OCCUPATION_POINTS = (
        "minimum_not_paid_with_occupation_points"
    )


class CreditRatingReviewStatus(StrEnum):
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
_STANDARD_SKILL_BASES_BY_NAME: dict[str, int] = {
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
}
STANDARD_SKILL_FIXED_BASE_VALUES: dict[str, int] = {
    _skill_key(name): value for name, value in _STANDARD_SKILL_BASES_BY_NAME.items()
}

_ERA_SPECIFIC_OR_ALIAS_SKILLS = frozenset(
    {
        "Cthulhu Mythos",
        "克苏鲁神话",
        "计算机使用",
        "计算机使用 Ω",
        "电子学",
        "电子学 Ω",
        "驾驶（汽车）",
    }
)


def effective_skill_key(skill_name: str) -> str:
    key = _skill_key(skill_name)
    if key == "驾驶（汽车）":
        return "汽车驾驶"
    if key.startswith(("射击（", "格斗（")) and key.endswith("）"):
        key = key[3:-1]
    return "手枪" if key == "handgun" else key


def effective_investigator_skill_scores(
    *,
    attributes: CharacterAttributes | None,
    listed_skills: Mapping[str, int],
    current_skills: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """Resolve ordinary sheet bases without inventing era-specific training."""
    scores = (
        {
            name: value
            for name, value in _STANDARD_SKILL_BASES_BY_NAME.items()
            if value > 0 and name not in _ERA_SPECIFIC_OR_ALIAS_SKILLS
        }
        if attributes is not None
        else {}
    )
    if attributes is not None:
        scores["闪避"] = attributes.dexterity // 2
        scores["母语"] = attributes.education
    for source in (listed_skills, current_skills or {}):
        for name, value in source.items():
            # A differently punctuated card label still replaces the same base skill.
            key = effective_skill_key(name)
            for previous in tuple(scores):
                if effective_skill_key(previous) == key:
                    del scores[previous]
            scores[name] = int(value)
    return scores


def weapon_skill_value(skill_name: str, *, attributes: CharacterAttributes, skills: Mapping[str, int]) -> int | None:
    """What this card scores with a weapon: its own skill line, or the untrained value."""
    key = effective_skill_key(skill_name)
    for name, value in skills.items():
        if effective_skill_key(name) == key:
            return value
    expected = resolve_expected_skill_base_value(skill_name, attributes=attributes)
    return expected.expected_base_value if expected else untrained_weapon_value(skill_name)


def untrained_weapon_value(skill_name: str, skills: Mapping[str, int] | None = None) -> int | None:
    """Anybody may swing an axe. Cards write 「斧」, 「格斗（斧）」 or 「弓」 for the same line of the rules.

    A card that has the skill speaks for itself, even when it says nought.
    """
    key = effective_skill_key(skill_name)
    if any(effective_skill_key(name) == key for name in skills or {}):
        return None
    key = {"弓": "弓术", "鞭": "鞭子", "步枪": "步枪/霰弹枪", "霰弹枪": "步枪/霰弹枪"}.get(key, key)
    for values in _STANDARD_SPECIALIZATION_BASE_VALUES.values():
        if key in values:
            return values[key]
    return STANDARD_SKILL_FIXED_BASE_VALUES.get(key)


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


def reading_language_score(skills: Mapping[str, int], language: str) -> int | None:
    """Only named languages count. An unspecialized native language is not evidence."""
    target = _skill_key(language)
    tagged = {"外语", "母语", "其他语言"}
    matches = [score for name, score in skills.items()
               if any(_skill_specialization(_skill_key(name), tag) == target for tag in tagged)]
    return max(matches, default=None)


def suggested_investigator_skill_names(*, modern_era: bool) -> tuple[str, ...]:
    names = set(_STANDARD_SKILL_BASES_BY_NAME) - {
        "Cthulhu Mythos",
        "克苏鲁神话",
        "计算机使用",
        "电子学",
    }
    if not modern_era:
        names -= {"计算机使用 Ω", "电子学 Ω"}
    names.update(
        {"闪避", "母语", "外语（拉丁语）", "科学（生物学）", "艺术/手艺（摄影）"}
    )
    names.update(
        f"{prefix}（{specialization}）"
        for prefix, specializations in _STANDARD_SPECIALIZATION_BASE_VALUES.items()
        for specialization in specializations
    )
    return tuple(sorted(names))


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


class InvestigatorCreditRatingIssue(BaseModel):
    issue_kind: CreditRatingIssueKind
    message_zh: str


class InvestigatorCreditRatingReview(BaseModel):
    status: CreditRatingReviewStatus
    occupation_minimum: int = Field(ge=0, le=99)
    occupation_maximum: int = Field(ge=0, le=99)
    allocation_count: int = Field(ge=0)
    credit_rating: int | None = Field(default=None, ge=0, le=100)
    occupation_points: int | None = Field(default=None, ge=0, le=100)
    personal_interest_points: int | None = Field(default=None, ge=0, le=100)
    issues: list[InvestigatorCreditRatingIssue] = Field(default_factory=list)
    keeper_override_used: bool
    save_allowed: bool


def review_investigator_credit_rating(
    *,
    allocations: list[InvestigatorSkillAllocation],
    occupation_minimum: int,
    occupation_maximum: int,
    keeper_override_used: bool = False,
) -> InvestigatorCreditRatingReview:
    if not 0 <= occupation_minimum <= occupation_maximum <= 99:
        raise ValueError("职业信用评级范围要满足 0 ≤ 下限 ≤ 上限 ≤ 99。")

    credit_allocations = [
        item
        for item in allocations
        if _skill_key(item.skill_name) == _skill_key("信用评级")
    ]
    issues: list[InvestigatorCreditRatingIssue] = []
    if not credit_allocations:
        issues.append(
            InvestigatorCreditRatingIssue(
                issue_kind=CreditRatingIssueKind.MISSING,
                message_zh="人物卡要写信用评级。",
            )
        )
    elif len(credit_allocations) > 1:
        issues.append(
            InvestigatorCreditRatingIssue(
                issue_kind=CreditRatingIssueKind.DUPLICATE,
                message_zh="信用评级只能填写一次。",
            )
        )

    allocation = credit_allocations[0] if len(credit_allocations) == 1 else None
    if allocation is not None:
        if allocation.final_score < occupation_minimum:
            issues.append(
                InvestigatorCreditRatingIssue(
                    issue_kind=CreditRatingIssueKind.BELOW_OCCUPATION_MINIMUM,
                    message_zh=(
                        f"信用评级 {allocation.final_score} 低于职业下限 "
                        f"{occupation_minimum}。"
                    ),
                )
            )
        if allocation.final_score > occupation_maximum:
            issues.append(
                InvestigatorCreditRatingIssue(
                    issue_kind=CreditRatingIssueKind.ABOVE_OCCUPATION_MAXIMUM,
                    message_zh=(
                        f"信用评级 {allocation.final_score} 高于职业上限 "
                        f"{occupation_maximum}。"
                    ),
                )
            )
        if (
            allocation.personal_interest_points > 0
            and allocation.occupation_points < occupation_minimum
        ):
            issues.append(
                InvestigatorCreditRatingIssue(
                    issue_kind=(
                        CreditRatingIssueKind.MINIMUM_NOT_PAID_WITH_OCCUPATION_POINTS
                    ),
                    message_zh=(
                        "要先用职业技能点把信用评级加到职业下限，"
                        "才能再投兴趣点。"
                    ),
                )
            )

    can_override = allocation is not None
    if not issues:
        status = CreditRatingReviewStatus.VERIFIED
    elif keeper_override_used and can_override:
        status = CreditRatingReviewStatus.KEEPER_OVERRIDE
    else:
        status = CreditRatingReviewStatus.REQUIRES_KEEPER_OVERRIDE
    return InvestigatorCreditRatingReview(
        status=status,
        occupation_minimum=occupation_minimum,
        occupation_maximum=occupation_maximum,
        allocation_count=len(credit_allocations),
        credit_rating=allocation.final_score if allocation is not None else None,
        occupation_points=(
            allocation.occupation_points if allocation is not None else None
        ),
        personal_interest_points=(
            allocation.personal_interest_points if allocation is not None else None
        ),
        issues=issues,
        keeper_override_used=keeper_override_used,
        save_allowed=not issues or (keeper_override_used and can_override),
    )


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
            rule_label="敏捷敏捷 ÷ 2，向下取整",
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
        raise ValueError("使用 EDU × 2 + 属性 × 2 时要选择职业加成属性。")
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
