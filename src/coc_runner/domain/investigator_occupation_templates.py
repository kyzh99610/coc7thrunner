"""Original quick-start occupations used by the manual investigator builder.

These are project templates, not a transcription of published occupations.
"""

from dataclasses import dataclass
from typing import Literal

from coc_runner.domain.character_creation import (
    InvestigatorSkillAllocation,
    OccupationBonusAttribute,
    OccupationPointFormula,
)


@dataclass(frozen=True)
class OccupationTemplate:
    template_id: str
    occupation: str
    formula: OccupationPointFormula
    bonus_attribute: OccupationBonusAttribute | None
    credit_minimum: int
    credit_maximum: int
    occupation_skills: frozenset[str]


ORIGINAL_OCCUPATION_TEMPLATES: dict[str, OccupationTemplate] = {
    "field_investigator": OccupationTemplate(
        "field_investigator", "现场调查员",
        OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
        OccupationBonusAttribute.DEXTERITY, 9, 30,
        frozenset({"图书馆使用", "侦查", "聆听", "心理学", "话术", "闪避", "格斗（斗殴）", "急救", "信用评级"}),
    ),
    "archive_researcher": OccupationTemplate(
        "archive_researcher", "档案研究员",
        OccupationPointFormula.EDUCATION_X4, None, 20, 70,
        frozenset({"图书馆使用", "历史", "心理学", "侦查", "母语", "说服", "神秘学", "信用评级"}),
    ),
    "field_medic": OccupationTemplate(
        "field_medic", "急救医师",
        OccupationPointFormula.EDUCATION_X4, None, 30, 80,
        frozenset({"图书馆使用", "急救", "医学", "心理学", "侦查", "聆听", "说服", "科学（生物学）", "信用评级"}),
    ),
    "mechanic_driver": OccupationTemplate(
        "mechanic_driver", "机械技师",
        OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
        OccupationBonusAttribute.DEXTERITY, 30, 60,
        frozenset({"图书馆使用", "机械维修", "电气维修", "驾驶（汽车）", "侦查", "聆听", "格斗（斗殴）", "攀爬", "信用评级"}),
    ),
}


@dataclass(frozen=True)
class OccupationTemplateReview:
    status: Literal["verified", "requires_keeper_override", "keeper_override", "custom_keeper_review"]
    template_id: str | None
    allowed_skills: tuple[str, ...]
    issues: tuple[str, ...]

    @property
    def save_allowed(self) -> bool:
        return self.status != "requires_keeper_override"


def review_occupation_template(
    *,
    template_id: str | None,
    occupation: str,
    formula: OccupationPointFormula,
    bonus_attribute: OccupationBonusAttribute | None,
    credit_minimum: int,
    credit_maximum: int,
    allocations: list[InvestigatorSkillAllocation],
    keeper_override_used: bool,
) -> OccupationTemplateReview:
    if template_id is None:
        return OccupationTemplateReview("custom_keeper_review", None, (), ())
    template = ORIGINAL_OCCUPATION_TEMPLATES.get(template_id)
    if template is None:
        raise ValueError("没有这个职业，请重新选。")
    issues: list[str] = []
    if occupation != template.occupation:
        issues.append(f"职业不是“{template.occupation}”，就不能照它算点。请在“怎么算点”里选“自己定”。")
    if formula != template.formula or bonus_attribute != template.bonus_attribute:
        issues.append(f"算职业点的方法和“{template.occupation}”不一样。")
    if (credit_minimum, credit_maximum) != (
        template.credit_minimum, template.credit_maximum
    ):
        issues.append(f"信用评级的范围和“{template.occupation}”不一样。")
    disallowed = sorted(
        allocation.skill_name
        for allocation in allocations
        if allocation.occupation_points > 0
        and allocation.skill_name not in template.occupation_skills
    )
    if disallowed:
        issues.append(f"这些不是本职技能，不能加职业点：{'、'.join(disallowed)}。")
    status = (
        "keeper_override" if keeper_override_used else "requires_keeper_override"
    ) if issues else "verified"
    return OccupationTemplateReview(
        status, template_id, tuple(sorted(template.occupation_skills)), tuple(issues)
    )
