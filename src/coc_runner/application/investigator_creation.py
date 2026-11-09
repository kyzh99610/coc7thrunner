from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import (
    BaseModel,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from coc_runner.domain.character_background import validate_creation_background
from coc_runner.domain.character_point_buy import InvestigatorPointBuy, POINT_BUY_RULE_REFERENCE
from coc_runner.domain.character_creation import (
    InvestigatorCreditRatingReview,
    InvestigatorFinancialEra,
    InvestigatorFinancialProfile,
    InvestigatorSkillAllocation,
    InvestigatorSkillBaseValueReview,
    InvestigatorSkillPointBudget,
    OccupationBonusAttribute,
    OccupationPointFormula,
    calculate_investigator_financial_profile,
    calculate_investigator_skill_point_budget,
    review_investigator_credit_rating,
    review_investigator_skill_base_values,
)
from coc_runner.domain.investigator_finances import (
    COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
)
from coc_runner.domain.character_rolls import (
    InitialInvestigatorLuckRoll, StandardInvestigatorRoll, validate_initial_luck_sources,
)
from coc_runner.domain.investigator_occupation_templates import (
    OccupationTemplateReview,
    review_occupation_template,
)
from coc_runner.domain.dice import compute_damage_bonus_expression
from coc_runner.domain.combat import (
    format_melee_damage_profile,
    parse_melee_damage_profile,
)
from coc_runner.domain.firearm_profiles import (
    format_firearm_damage_profile,
    parse_firearm_damage_profile,
)
from coc_runner.domain.models import (
    Character,
    CharacterAttributes,
    CharacterMeleeWeaponProfile,
    CharacterWeaponProfile,
    LanguagePreference,
    VisibilityScope,
)
from coc_runner.error_details import build_structured_error_detail
from knowledge.schemas import (
    CharacterImportReview,
    CharacterSheetExtraction,
    ImportFieldProvenance,
    KnowledgeSourceFormat,
    KnowledgeSourceKind,
    KnowledgeSourceState,
)


MANUAL_INVESTIGATOR_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第三章（PDF p23-28 / 印刷页15-20）"
)
MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第3.2-3.3节（PDF p27-32 / 印刷页19-24）"
)
MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE = (
    COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE
)
MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE = "COC七版规则空白卡.xlsx"
MANUAL_INVESTIGATOR_PROFILE = "manual_web_builder_v1"
MANUAL_INVESTIGATOR_SOURCE_PREFIX = "manual-character-"
_CREATION_REQUEST_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")
_CREATION_FINGERPRINT_PATTERN = re.compile(r"^[a-f0-9]{64}$")
_MANUAL_BACKGROUND_FIELDS: tuple[tuple[str, str], ...] = (
    ("personal_description", "个人描述"),
    ("social_background", "社会背景"),
    ("core_motivation", "核心动机"),
    ("ideology_and_beliefs", "思想与信念"),
    ("significant_people", "重要之人"),
    ("meaningful_locations", "意义非凡之地"),
    ("treasured_possessions", "宝贵之物"),
    ("traits", "特质"),
)


def _creation_error(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return build_structured_error_detail(
        code=code,
        message=message,
        scope="manual_investigator_creation",
        **extra,
    )


class ManualInvestigatorDraft(BaseModel):
    creation_request_id: str = Field(min_length=32, max_length=32)
    investigator_name: str = Field(min_length=1, max_length=80)
    player_name: str | None = Field(default=None, max_length=80)
    occupation: str = Field(min_length=1, max_length=80)
    occupation_template_id: str | None = Field(default=None, max_length=60)
    era: InvestigatorFinancialEra = InvestigatorFinancialEra.NINETEEN_TWENTIES
    age: int = Field(ge=15, le=99)
    sex: str | None = Field(default=None, max_length=40)
    residence: str | None = Field(default=None, max_length=120)
    hometown: str | None = Field(default=None, max_length=120)
    attributes: CharacterAttributes
    starting_luck: int = Field(ge=0, le=99)
    standard_roll_receipt: StandardInvestigatorRoll | None = None
    external_roll_reference: StandardInvestigatorRoll | None = None
    luck_roll_receipt: InitialInvestigatorLuckRoll | None = None
    external_luck_reference: InitialInvestigatorLuckRoll | None = None
    point_buy_allocation: InvestigatorPointBuy | None = None
    keeper_point_buy_review_confirmed: bool = False
    point_buy_current_values_reason: str | None = Field(default=None, max_length=600)
    occupation_point_formula: OccupationPointFormula
    occupation_bonus_attribute: OccupationBonusAttribute | None = None
    occupation_credit_rating_minimum: int = Field(ge=0, le=99)
    occupation_credit_rating_maximum: int = Field(ge=0, le=99)
    skill_allocations: list[InvestigatorSkillAllocation] = Field(
        min_length=3,
        max_length=60,
    )
    keeper_skill_rule_override: bool = False
    keeper_skill_rule_override_reason: str | None = Field(
        default=None,
        max_length=600,
    )
    starting_inventory: list[str] = Field(default_factory=list, max_length=30)
    weapons: list[CharacterWeaponProfile] = Field(default_factory=list, max_length=12)
    melee_weapons: list[CharacterMeleeWeaponProfile] = Field(
        default_factory=list,
        max_length=12,
    )
    personal_description: str | None = Field(default=None, max_length=600)
    social_background: str | None = Field(default=None, max_length=600)
    core_motivation: str | None = Field(default=None, max_length=600)
    fears_and_weaknesses: str | None = Field(default=None, max_length=600)
    keeper_background_override: bool = False
    keeper_background_override_reason: str | None = Field(default=None, max_length=600)
    ideology_and_beliefs: str | None = Field(default=None, max_length=600)
    significant_people: str | None = Field(default=None, max_length=600)
    meaningful_locations: str | None = Field(default=None, max_length=600)
    treasured_possessions: str | None = Field(default=None, max_length=600)
    traits: str | None = Field(default=None, max_length=600)
    player_private_notes: str | None = Field(default=None, max_length=1200)
    keeper_secret: str | None = Field(default=None, max_length=1200)
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    keeper_review_confirmed: bool = False

    @field_validator("creation_request_id")
    @classmethod
    def validate_creation_request_id(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _CREATION_REQUEST_ID_PATTERN.fullmatch(normalized):
            raise ValueError("creation_request_id must be 32 lowercase hexadecimal characters")
        return normalized

    @field_validator(
        "investigator_name",
        "occupation",
        "era",
        mode="before",
    )
    @classmethod
    def normalize_required_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator(
        "player_name",
        "occupation_template_id",
        "sex",
        "residence",
        "hometown",
        "personal_description",
        "social_background",
        "core_motivation",
        "fears_and_weaknesses",
        "keeper_background_override_reason",
        "point_buy_current_values_reason",
        "ideology_and_beliefs",
        "significant_people",
        "meaningful_locations",
        "treasured_possessions",
        "traits",
        "player_private_notes",
        "keeper_secret",
        "keeper_skill_rule_override_reason",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_skill_allocation_review(self) -> "ManualInvestigatorDraft":
        if self.standard_roll_receipt is not None and self.external_roll_reference is not None:
            raise ValueError("不能把外来骰点参考同时标成本机掷骰凭据。")
        validate_initial_luck_sources(
            self.luck_roll_receipt, self.external_luck_reference,
            has_standard=self.standard_roll_receipt is not None or self.external_roll_reference is not None,
        )
        if self.point_buy_allocation is not None and (self.standard_roll_receipt is not None or self.external_roll_reference is not None):
            raise ValueError("购点基准不能与原始掷骰记录混用；请明确选择建卡方式。")
        if self.point_buy_allocation is None and (self.keeper_point_buy_review_confirmed or self.point_buy_current_values_reason):
            raise ValueError("尚未建立购点基准，请先建立草案或清空未使用的购点复核说明；没有丢弃你的文字。")
        if (
            self.occupation_credit_rating_minimum
            > self.occupation_credit_rating_maximum
        ):
            raise ValueError("职业信用评级下限不能高于上限。")
        skill_names = [item.skill_name for item in self.skill_allocations]
        if len(skill_names) != len(set(skill_names)):
            duplicates = sorted(
                name for name in set(skill_names) if skill_names.count(name) > 1
            )
            raise ValueError(f"技能名称重复：{'、'.join(duplicates)}")
        if self.keeper_skill_rule_override and (
            self.keeper_skill_rule_override_reason is None
            or len(self.keeper_skill_rule_override_reason) < 8
        ):
            raise ValueError("Keeper 覆盖技能规则时必须填写至少 8 个字的理由。")
        if (
            not self.keeper_skill_rule_override
            and self.keeper_skill_rule_override_reason is not None
        ):
            raise ValueError("填写 Keeper 覆盖理由前必须先勾选技能规则覆盖。")
        calculate_investigator_skill_point_budget(
            attributes=self.attributes,
            formula=self.occupation_point_formula,
            bonus_attribute=self.occupation_bonus_attribute,
            allocations=self.skill_allocations,
            keeper_override_used=self.keeper_skill_rule_override,
        )
        review_investigator_skill_base_values(
            attributes=self.attributes,
            allocations=self.skill_allocations,
            keeper_override_used=self.keeper_skill_rule_override,
        )
        review_investigator_credit_rating(
            allocations=self.skill_allocations,
            occupation_minimum=self.occupation_credit_rating_minimum,
            occupation_maximum=self.occupation_credit_rating_maximum,
            keeper_override_used=self.keeper_skill_rule_override,
        )
        review_occupation_template(
            template_id=self.occupation_template_id,
            occupation=self.occupation,
            formula=self.occupation_point_formula,
            bonus_attribute=self.occupation_bonus_attribute,
            credit_minimum=self.occupation_credit_rating_minimum,
            credit_maximum=self.occupation_credit_rating_maximum,
            allocations=self.skill_allocations,
            keeper_override_used=self.keeper_skill_rule_override,
        )
        return self

    @property
    def skills(self) -> dict[str, int]:
        return {
            item.skill_name: item.final_score
            for item in self.skill_allocations
        }

    @field_validator("starting_inventory")
    @classmethod
    def normalize_inventory(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for raw_item in value:
            item = raw_item.strip()
            if item and item not in normalized:
                normalized.append(item)
        return normalized


class ManualInvestigatorPreview(BaseModel):
    source_id: str
    character: Character
    derived_stats: dict[str, int | str]
    skill_allocations: list[InvestigatorSkillAllocation]
    skill_point_budget: InvestigatorSkillPointBudget
    skill_base_value_review: InvestigatorSkillBaseValueReview
    credit_rating_review: InvestigatorCreditRatingReview
    occupation_template_review: OccupationTemplateReview
    financial_profile: InvestigatorFinancialProfile | None = None
    skill_count: int = Field(ge=3)
    inventory_count: int = Field(ge=0)
    weapon_count: int = Field(default=0, ge=0)
    melee_weapon_count: int = Field(default=0, ge=0)
    public_background: str | None = None
    player_private_notes_present: bool = False
    keeper_secret_present: bool = False
    point_buy_summary: dict[str, Any] | None = None
    initial_luck_summary: dict[str, Any] | None = None
    rules_reference: str = MANUAL_INVESTIGATOR_RULE_REFERENCE
    skill_point_rules_reference: str = MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE
    financial_rules_reference: str = MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE
    template_reference: str = MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE


class ManualInvestigatorCreationResult(BaseModel):
    source: KnowledgeSourceState
    preview: ManualInvestigatorPreview
    created: bool


class ManualInvestigatorUpdateResult(BaseModel):
    source: KnowledgeSourceState
    preview: ManualInvestigatorPreview
    previous_fingerprint: str
    updated: bool


def parse_manual_skill_lines(raw_value: str) -> dict[str, int]:
    skills: dict[str, int] = {}
    for line_number, raw_line in enumerate(raw_value.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        separator = next((item for item in ("=", "：", ":") if item in line), None)
        if separator is None:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_line_invalid",
                    f"技能第 {line_number} 行缺少“=”或冒号，例如：侦查=60。",
                    line_number=line_number,
                )
            )
        raw_name, raw_score = line.split(separator, maxsplit=1)
        name = raw_name.strip()
        score_text = raw_score.strip()
        if not name or not score_text.isdigit():
            raise ValueError(
                _creation_error(
                    "manual_character_skill_line_invalid",
                    f"技能第 {line_number} 行必须是“技能名=0到100的整数”。",
                    line_number=line_number,
                )
            )
        if name in skills:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_duplicate",
                    f"技能“{name}”填写了多次，请只保留一行。",
                    skill_name=name,
                )
            )
        score = int(score_text)
        if not 0 <= score <= 100:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_out_of_range",
                    f"技能“{name}”必须在 0 到 100 之间。",
                    skill_name=name,
                )
            )
        skills[name] = score
    if len(skills) < 3:
        raise ValueError(
            _creation_error(
                "manual_character_skills_too_few",
                "至少填写 3 项可用于调查的技能。",
                skill_count=len(skills),
            )
        )
    if len(skills) > 60:
        raise ValueError(
            _creation_error(
                "manual_character_skills_too_many",
                "人物卡最多保存 60 项技能。",
                skill_count=len(skills),
            )
        )
    return skills


def parse_manual_skill_allocation_lines(
    raw_value: str,
) -> list[InvestigatorSkillAllocation]:
    allocations: list[InvestigatorSkillAllocation] = []
    seen_names: set[str] = set()
    for line_number, raw_line in enumerate(raw_value.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        separator = next((item for item in ("=", "：", ":") if item in line), None)
        if separator is None:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_allocation_line_invalid",
                    (
                        f"技能第 {line_number} 行缺少“=”，例如："
                        "侦查=25+45+0。"
                    ),
                    line_number=line_number,
                )
            )
        raw_name, raw_components = line.split(separator, maxsplit=1)
        name = raw_name.strip()
        components = [item.strip() for item in raw_components.split("+")]
        if not name or len(components) != 3 or not all(
            item.isdigit() for item in components
        ):
            raise ValueError(
                _creation_error(
                    "manual_character_skill_allocation_line_invalid",
                    (
                        f"技能第 {line_number} 行必须是“技能名=基础值+职业点+兴趣点”，"
                        "例如：侦查=25+45+0。"
                    ),
                    line_number=line_number,
                )
            )
        if name in seen_names:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_duplicate",
                    f"技能“{name}”填写了多次，请只保留一行。",
                    skill_name=name,
                )
            )
        base_value, occupation_points, personal_interest_points = (
            int(item) for item in components
        )
        try:
            allocation = InvestigatorSkillAllocation(
                skill_name=name,
                base_value=base_value,
                occupation_points=occupation_points,
                personal_interest_points=personal_interest_points,
            )
        except ValueError as exc:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_allocation_invalid",
                    str(exc),
                    line_number=line_number,
                    skill_name=name,
                )
            ) from exc
        allocations.append(allocation)
        seen_names.add(name)
    if len(allocations) < 3:
        raise ValueError(
            _creation_error(
                "manual_character_skills_too_few",
                "至少填写 3 项可用于调查的技能。",
                skill_count=len(allocations),
            )
        )
    if len(allocations) > 60:
        raise ValueError(
            _creation_error(
                "manual_character_skills_too_many",
                "人物卡最多保存 60 项技能。",
                skill_count=len(allocations),
            )
        )
    return allocations


def format_manual_skill_allocation_lines(
    allocations: list[InvestigatorSkillAllocation],
) -> str:
    return "\n".join(
        (
            f"{item.skill_name}={item.base_value}+"
            f"{item.occupation_points}+{item.personal_interest_points}"
        )
        for item in allocations
    )


def parse_manual_inventory_lines(raw_value: str) -> list[str]:
    inventory: list[str] = []
    for raw_line in raw_value.splitlines():
        item = raw_line.strip().lstrip("-•").strip()
        if item and item not in inventory:
            inventory.append(item)
    if len(inventory) > 30:
        raise ValueError(
            _creation_error(
                "manual_character_inventory_too_many",
                "开局装备最多保存 30 项。",
                inventory_count=len(inventory),
            )
        )
    return inventory


def parse_manual_weapon_lines(raw_value: str) -> list[CharacterWeaponProfile]:
    """Parse reviewed weapon rows in the same order as the repository blank card."""

    weapons: list[CharacterWeaponProfile] = []
    for line_number, raw_line in enumerate(raw_value.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) not in {9, 10}:
            raise ValueError(
                _creation_error(
                    "manual_character_weapon_line_invalid",
                    (
                        f"武器第 {line_number} 行必须按空白卡顺序填写 9 或 10 列："
                        "名称 | 技能 | 成功率 | 伤害 | 射程 | 贯穿 | 每轮 | 装弹量 | 故障值"
                        " | 备用弹药。"
                    ),
                    line_number=line_number,
                )
            )
        (
            name,
            skill_name,
            skill_value_text,
            damage_expression,
            range_text,
            impaling_text,
            attacks_per_round,
            capacity_text,
            malfunction_text,
            *reserve_parts,
        ) = parts
        numeric_values = (
            skill_value_text,
            capacity_text,
            malfunction_text,
            reserve_parts[0] if reserve_parts else "0",
        )
        if not name or not skill_name or not all(value.isdigit() for value in numeric_values):
            raise ValueError(
                _creation_error(
                    "manual_character_weapon_line_invalid",
                    f"武器第 {line_number} 行缺少名称、技能或整数规则字段。",
                    line_number=line_number,
                )
            )
        normalized_impaling = impaling_text.casefold()
        if normalized_impaling not in {"是", "否", "yes", "no", "true", "false", "1", "0"}:
            raise ValueError(
                _creation_error(
                    "manual_character_weapon_impaling_invalid",
                    f"武器第 {line_number} 行的贯穿字段必须填写“是”或“否”。",
                    line_number=line_number,
                )
            )
        try:
            damage_profile = parse_firearm_damage_profile(
                damage_notation=damage_expression,
                range_notation=range_text,
            )
            weapons.append(
                CharacterWeaponProfile(
                    weapon_id=f"manual-weapon-{line_number}",
                    name=name,
                    skill_name=skill_name,
                    card_skill_value=int(skill_value_text),
                    damage_expression=damage_profile.damage_expression,
                    base_range_yards=damage_profile.base_range_yards,
                    range_damage_bands=list(damage_profile.range_damage_bands),
                    impaling=normalized_impaling in {"是", "yes", "true", "1"},
                    attacks_per_round=attacks_per_round,
                    magazine_capacity=int(capacity_text),
                    malfunction_threshold=int(malfunction_text),
                    starting_reserve_ammo=int(reserve_parts[0]) if reserve_parts else 0,
                    source_anchor=f"manual_weapon_line_{line_number}",
                )
            )
        except ValueError as exc:
            raise ValueError(
                _creation_error(
                    "manual_character_weapon_rule_invalid",
                    f"武器第 {line_number} 行不符合人物卡武器字段约束。",
                    line_number=line_number,
                )
            ) from exc
    if len(weapons) > 12:
        raise ValueError(
            _creation_error(
                "manual_character_weapons_too_many",
                "人物卡最多保存 12 项武器。",
                weapon_count=len(weapons),
            )
        )
    return weapons


def format_manual_weapon_lines(weapons: list[CharacterWeaponProfile]) -> str:
    rows: list[str] = []
    for weapon in weapons:
        damage_notation, range_notation = format_firearm_damage_profile(
            damage_expression=weapon.damage_expression,
            base_range_yards=weapon.base_range_yards,
            range_damage_bands=weapon.range_damage_bands,
        )
        rows.append(
            " | ".join(
                (
                    weapon.name,
                    weapon.skill_name,
                    str(weapon.card_skill_value),
                    damage_notation,
                    range_notation,
                    "是" if weapon.impaling else "否",
                    weapon.attacks_per_round,
                    str(weapon.magazine_capacity),
                    str(weapon.malfunction_threshold),
                    str(weapon.starting_reserve_ammo),
                )
            )
        )
    return "\n".join(rows)


def parse_manual_melee_weapon_lines(
    raw_value: str,
) -> list[CharacterMeleeWeaponProfile]:
    """Parse reviewed melee rows using the blank-card public fields."""

    weapons: list[CharacterMeleeWeaponProfile] = []
    for line_number, raw_line in enumerate(raw_value.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 5:
            raise ValueError(
                _creation_error(
                    "manual_character_melee_weapon_line_invalid",
                    (
                        f"近战武器第 {line_number} 行必须填写 5 列："
                        "名称 | 技能 | 成功率 | 伤害 | 贯穿。"
                    ),
                    line_number=line_number,
                )
            )
        name, skill_name, skill_value_text, damage_notation, impaling_text = parts
        if not name or not skill_name or not skill_value_text.isdigit():
            raise ValueError(
                _creation_error(
                    "manual_character_melee_weapon_line_invalid",
                    f"近战武器第 {line_number} 行缺少名称、技能或整数成功率。",
                    line_number=line_number,
                )
            )
        normalized_impaling = impaling_text.casefold()
        if normalized_impaling not in {
            "是",
            "否",
            "yes",
            "no",
            "true",
            "false",
            "1",
            "0",
        }:
            raise ValueError(
                _creation_error(
                    "manual_character_melee_weapon_impaling_invalid",
                    f"近战武器第 {line_number} 行的贯穿字段必须填写“是”或“否”。",
                    line_number=line_number,
                )
            )
        try:
            damage_profile = parse_melee_damage_profile(damage_notation)
            weapons.append(
                CharacterMeleeWeaponProfile(
                    weapon_id=f"manual-melee-weapon-{line_number}",
                    name=name,
                    skill_name=skill_name,
                    card_skill_value=int(skill_value_text),
                    damage_expression=damage_profile.damage_expression,
                    damage_bonus_mode=damage_profile.damage_bonus_mode,
                    impaling=normalized_impaling in {"是", "yes", "true", "1"},
                    source_anchor=f"manual_melee_weapon_line_{line_number}",
                )
            )
        except ValueError as exc:
            raise ValueError(
                _creation_error(
                    "manual_character_melee_weapon_rule_invalid",
                    (
                        f"近战武器第 {line_number} 行含有未实现的伤害语义；"
                        "当前只接受普通伤害骰、常数、DB 或半DB。"
                    ),
                    line_number=line_number,
                )
            ) from exc
    if len(weapons) > 12:
        raise ValueError(
            _creation_error(
                "manual_character_melee_weapons_too_many",
                "人物卡最多保存 12 项近战武器。",
                weapon_count=len(weapons),
            )
        )
    return weapons


def format_manual_melee_weapon_lines(
    weapons: list[CharacterMeleeWeaponProfile],
) -> str:
    return "\n".join(
        " | ".join(
            (
                weapon.name,
                weapon.skill_name,
                str(weapon.card_skill_value),
                format_melee_damage_profile(
                    damage_expression=weapon.damage_expression,
                    damage_bonus_mode=weapon.damage_bonus_mode,
                ),
                "是" if weapon.impaling else "否",
            )
        )
        for weapon in weapons
    )


def compose_manual_public_background(draft: ManualInvestigatorDraft) -> str | None:
    lines = [
        f"{label}：{getattr(draft, field_name)}"
        for field_name, label in _MANUAL_BACKGROUND_FIELDS
        if getattr(draft, field_name)
    ]
    return "\n".join(lines) if lines else None


def manual_investigator_creation_fingerprint(
    source: KnowledgeSourceState,
) -> str:
    fingerprint = str(source.source_metadata.get("creation_fingerprint") or "")
    if not _CREATION_FINGERPRINT_PATTERN.fullmatch(fingerprint):
        raise ValueError(
            _creation_error(
                "manual_character_edit_fingerprint_missing",
                "这张人物卡缺少可验证的编辑版本，当前不会覆盖原记录。",
                source_id=source.source_id,
            )
        )
    return fingerprint


def _manual_background_values(
    extraction: CharacterSheetExtraction,
) -> dict[str, str | None]:
    serialized = extraction.source_metadata.get("background_sections_json")
    if serialized:
        try:
            payload = json.loads(serialized)
        except json.JSONDecodeError as exc:
            raise ValueError(
                _creation_error(
                    "manual_character_edit_background_invalid",
                    "已保存人物卡的背景字段无法安全还原，当前不会覆盖原记录。",
                )
            ) from exc
        if not isinstance(payload, dict):
            raise ValueError(
                _creation_error(
                    "manual_character_edit_background_invalid",
                    "已保存人物卡的背景字段无法安全还原，当前不会覆盖原记录。",
                )
            )
        values: dict[str, str | None] = {}
        for field_name, _ in _MANUAL_BACKGROUND_FIELDS:
            raw_value = payload.get(field_name)
            if raw_value is None or raw_value == "":
                values[field_name] = None
                continue
            if not isinstance(raw_value, str):
                raise ValueError(
                    _creation_error(
                        "manual_character_edit_background_invalid",
                        "已保存人物卡的背景字段无法安全还原，当前不会覆盖原记录。",
                    )
                )
            values[field_name] = raw_value.strip() or None
        return values

    background = extraction.background_traits or ""
    if not background:
        return {field_name: None for field_name, _ in _MANUAL_BACKGROUND_FIELDS}
    marker_pattern = re.compile(
        "|".join(
            rf"^(?P<{field_name}>{re.escape(label)}：)"
            for field_name, label in _MANUAL_BACKGROUND_FIELDS
        ),
        re.MULTILINE,
    )
    matches = list(marker_pattern.finditer(background))
    if not matches:
        return {
            **{
                field_name: None
                for field_name, _ in _MANUAL_BACKGROUND_FIELDS
            },
            "personal_description": background,
        }
    values = {field_name: None for field_name, _ in _MANUAL_BACKGROUND_FIELDS}
    for index, match in enumerate(matches):
        field_name = next(
            name for name, value in match.groupdict().items() if value is not None
        )
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(background)
        values[field_name] = background[start:end].strip() or None
    return values


def manual_investigator_draft_from_source(
    source: KnowledgeSourceState,
) -> ManualInvestigatorDraft:
    extraction = source.character_sheet_extraction
    if (
        source.source_metadata.get("creation_origin") != "manual_web_builder"
        or not source.source_id.startswith(MANUAL_INVESTIGATOR_SOURCE_PREFIX)
        or extraction is None
        or extraction.template_profile != MANUAL_INVESTIGATOR_PROFILE
    ):
        raise ValueError(
            _creation_error(
                "manual_character_edit_source_not_supported",
                "只有由本地人物卡创建器保存的调查员卡可以在这里编辑。",
                source_id=source.source_id,
            )
        )
    creation_request_id = source.source_id.removeprefix(
        MANUAL_INVESTIGATOR_SOURCE_PREFIX
    )
    if not _CREATION_REQUEST_ID_PATTERN.fullmatch(creation_request_id):
        raise ValueError(
            _creation_error(
                "manual_character_edit_source_id_invalid",
                "人物卡来源 ID 无法安全还原，当前不会覆盖原记录。",
                source_id=source.source_id,
            )
        )
    manual_investigator_creation_fingerprint(source)
    raw_allocations = extraction.source_metadata.get("skill_allocations_json")
    try:
        allocation_payload = json.loads(raw_allocations or "")
        allocations = [
            InvestigatorSkillAllocation.model_validate(item)
            for item in allocation_payload
        ]
    except (json.JSONDecodeError, TypeError, ValidationError) as exc:
        raise ValueError(
            _creation_error(
                "manual_character_edit_allocations_invalid",
                "已保存人物卡缺少可验证的技能点分配，当前不会覆盖原记录。",
                source_id=source.source_id,
            )
        ) from exc
    metadata = extraction.source_metadata
    try:
        formula = OccupationPointFormula(metadata["occupation_point_formula"])
        raw_bonus_attribute = metadata.get("occupation_bonus_attribute") or ""
        bonus_attribute = (
            OccupationBonusAttribute(raw_bonus_attribute)
            if raw_bonus_attribute
            else None
        )
        starting_luck = int(extraction.derived_stats["luck"])
        credit_minimum = int(metadata["credit_rating_occupation_minimum"])
        credit_maximum = int(metadata["credit_rating_occupation_maximum"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            _creation_error(
                "manual_character_edit_metadata_invalid",
                "已保存人物卡缺少创建规则元数据，当前不会覆盖原记录。",
                source_id=source.source_id,
            )
        ) from exc
    background_values = _manual_background_values(extraction)
    return ManualInvestigatorDraft(
        creation_request_id=creation_request_id,
        investigator_name=extraction.investigator_name,
        player_name=extraction.player_name,
        occupation=extraction.occupation or "",
        occupation_template_id=metadata.get("occupation_template_id") or None,
        era=extraction.era,
        age=extraction.age,
        sex=extraction.sex,
        residence=extraction.residence,
        hometown=extraction.hometown,
        attributes=CharacterAttributes.model_validate(extraction.core_stats),
        starting_luck=starting_luck,
        standard_roll_receipt=(
            StandardInvestigatorRoll.model_validate_json(metadata["standard_roll_receipt_json"])
            if metadata.get("standard_roll_receipt_json") else None
        ),
        external_roll_reference=(
            StandardInvestigatorRoll.model_validate_json(metadata["external_roll_reference_json"])
            if metadata.get("external_roll_reference_json") else None
        ),
        luck_roll_receipt=(InitialInvestigatorLuckRoll.model_validate_json(metadata["luck_roll_receipt_json"])
                           if metadata.get("luck_roll_receipt_json") else None),
        external_luck_reference=(InitialInvestigatorLuckRoll.model_validate_json(metadata["external_luck_reference_json"])
                                if metadata.get("external_luck_reference_json") else None),
        point_buy_allocation=(
            InvestigatorPointBuy.model_validate_json(metadata["point_buy_allocation_json"])
            if metadata.get("point_buy_allocation_json") else None
        ),
        point_buy_current_values_reason=metadata.get("point_buy_current_values_reason") or None,
        occupation_point_formula=formula,
        occupation_bonus_attribute=bonus_attribute,
        occupation_credit_rating_minimum=credit_minimum,
        occupation_credit_rating_maximum=credit_maximum,
        skill_allocations=allocations,
        keeper_skill_rule_override=False,
        starting_inventory=list(extraction.starting_inventory),
        weapons=list(extraction.weapons),
        melee_weapons=list(extraction.melee_weapons),
        player_private_notes=extraction.campaign_notes,
        keeper_secret=extraction.secrets,
        keeper_review_confirmed=False,
        fears_and_weaknesses=metadata.get("background_fears_and_weaknesses") or None,
        keeper_background_override_reason=metadata.get("background_override_reason") or None,
        **background_values,
    )


def manual_investigator_source_id(creation_request_id: str) -> str:
    return f"{MANUAL_INVESTIGATOR_SOURCE_PREFIX}{creation_request_id}"


def _draft_fingerprint(draft: ManualInvestigatorDraft) -> str:
    excluded = {"keeper_review_confirmed", "keeper_point_buy_review_confirmed"}
    for field in ("luck_roll_receipt", "external_luck_reference"):
        if getattr(draft, field) is None:
            excluded.add(field)
    for field in ("point_buy_allocation", "point_buy_current_values_reason"):
        if getattr(draft, field) is None:
            excluded.add(field)
    for field in ("social_background", "core_motivation", "fears_and_weaknesses",
                  "keeper_background_override", "keeper_background_override_reason"):
        if not getattr(draft, field):
            excluded.add(field)
    if draft.standard_roll_receipt is None:
        excluded.add("standard_roll_receipt")
    if draft.external_roll_reference is None:
        excluded.add("external_roll_reference")
    payload = draft.model_dump(
        mode="json",
        exclude=excluded,
    )
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def build_manual_investigator_preview(
    draft: ManualInvestigatorDraft,
) -> ManualInvestigatorPreview:
    initial_luck = draft.luck_roll_receipt or draft.external_luck_reference
    public_background = compose_manual_public_background(draft)
    skill_point_budget = calculate_investigator_skill_point_budget(
        attributes=draft.attributes,
        formula=draft.occupation_point_formula,
        bonus_attribute=draft.occupation_bonus_attribute,
        allocations=draft.skill_allocations,
        keeper_override_used=draft.keeper_skill_rule_override,
    )
    skill_base_value_review = review_investigator_skill_base_values(
        attributes=draft.attributes,
        allocations=draft.skill_allocations,
        keeper_override_used=draft.keeper_skill_rule_override,
    )
    credit_rating_review = review_investigator_credit_rating(
        allocations=draft.skill_allocations,
        occupation_minimum=draft.occupation_credit_rating_minimum,
        occupation_maximum=draft.occupation_credit_rating_maximum,
        keeper_override_used=draft.keeper_skill_rule_override,
    )
    occupation_template_review = review_occupation_template(
        template_id=draft.occupation_template_id,
        occupation=draft.occupation,
        formula=draft.occupation_point_formula,
        bonus_attribute=draft.occupation_bonus_attribute,
        credit_minimum=draft.occupation_credit_rating_minimum,
        credit_maximum=draft.occupation_credit_rating_maximum,
        allocations=draft.skill_allocations,
        keeper_override_used=draft.keeper_skill_rule_override,
    )
    financial_profile = (
        calculate_investigator_financial_profile(
            credit_rating=credit_rating_review.credit_rating,
            era=draft.era,
        )
        if credit_rating_review.credit_rating is not None
        and credit_rating_review.credit_rating <= 99
        else None
    )
    character = Character(
        id=f"character-manual-{draft.creation_request_id}",
        name=draft.investigator_name,
        occupation=draft.occupation,
        age=draft.age,
        language_preference=draft.language_preference,
        attributes=draft.attributes,
        skills=dict(draft.skills),
        weapons=list(draft.weapons),
        melee_weapons=list(draft.melee_weapons),
        starting_luck=draft.starting_luck,
        notes=public_background,
    )
    derived_stats: dict[str, int | str] = {
        "hp": character.max_hit_points,
        "mp": character.max_magic_points,
        "san": character.starting_sanity,
        "luck": character.starting_luck,
        "movement_rate": character.movement_rate,
        "damage_bonus": compute_damage_bonus_expression(
            strength=character.attributes.strength,
            size=character.attributes.size,
        ),
    }
    return ManualInvestigatorPreview(
        source_id=manual_investigator_source_id(draft.creation_request_id),
        character=character,
        derived_stats=derived_stats,
        skill_allocations=list(draft.skill_allocations),
        skill_point_budget=skill_point_budget,
        skill_base_value_review=skill_base_value_review,
        credit_rating_review=credit_rating_review,
        occupation_template_review=occupation_template_review,
        financial_profile=financial_profile,
        skill_count=len(draft.skills),
        inventory_count=len(draft.starting_inventory),
        weapon_count=len(draft.weapons),
        melee_weapon_count=len(draft.melee_weapons),
        public_background=public_background,
        player_private_notes_present=bool(draft.player_private_notes),
        keeper_secret_present=bool(draft.keeper_secret),
        initial_luck_summary=({
            "record_kind": "external_unverified" if draft.external_luck_reference is not None else "local_receipt",
            "dice": list(initial_luck.dice), "original_luck": initial_luck.starting_luck,
            "current_luck": draft.starting_luck,
            "current_values_differ": initial_luck.starting_luck != draft.starting_luck,
        } if initial_luck is not None else None),
        point_buy_summary=({
            "budget": draft.point_buy_allocation.budget,
            "allocated": draft.point_buy_allocation.allocated,
            "base_attributes": draft.point_buy_allocation.attributes.model_dump(),
            "current_values_differ": draft.attributes != draft.point_buy_allocation.attributes,
            "minimum_exception_used": bool(draft.point_buy_allocation.minimum_exception_reason),
            "rules_reference": POINT_BUY_RULE_REFERENCE,
        } if draft.point_buy_allocation is not None else None),
    )


def build_manual_investigator_source(
    draft: ManualInvestigatorDraft,
) -> tuple[KnowledgeSourceState, ManualInvestigatorPreview]:
    if not draft.keeper_review_confirmed:
        raise ValueError(
            _creation_error(
                "manual_character_keeper_confirmation_required",
                "保存前必须由 Keeper 确认属性、技能、背景和私密字段已经复核。",
            )
        )
    preview = build_manual_investigator_preview(draft)
    if not preview.skill_point_budget.save_allowed:
        budget = preview.skill_point_budget
        raise ValueError(
            _creation_error(
                "manual_character_skill_budget_exceeded",
                (
                    "技能点超出规则预算；请调整职业/兴趣分配，或由 Keeper "
                    "勾选覆盖并填写理由。"
                ),
                occupation_budget=budget.occupation_budget,
                occupation_spent=budget.occupation_spent,
                personal_interest_budget=budget.personal_interest_budget,
                personal_interest_spent=budget.personal_interest_spent,
            )
        )
    if not preview.skill_base_value_review.save_allowed:
        base_review = preview.skill_base_value_review
        raise ValueError(
            _creation_error(
                "manual_character_skill_base_value_unverified",
                (
                    "技能基础值与空白人物卡不一致或无法识别；请修正基础值，"
                    "或由 Keeper 勾选技能规则覆盖并填写理由。"
                ),
                mismatch_count=base_review.mismatch_count,
                unrecognized_count=base_review.unrecognized_count,
                affected_skills=[issue.skill_name for issue in base_review.issues],
            )
        )
    if not preview.credit_rating_review.save_allowed:
        credit_review = preview.credit_rating_review
        raise ValueError(
            _creation_error(
                "manual_character_credit_rating_unverified",
                (
                    "信用评级不符合职业范围或职业点投入顺序；请修正分配，"
                    "或由 Keeper 勾选技能规则覆盖并填写理由。"
                ),
                occupation_minimum=credit_review.occupation_minimum,
                occupation_maximum=credit_review.occupation_maximum,
                credit_rating=credit_review.credit_rating,
                issues=[issue.issue_kind.value for issue in credit_review.issues],
            )
        )
    if not preview.occupation_template_review.save_allowed:
        raise ValueError(
            _creation_error(
                "manual_character_occupation_template_unverified",
                "职业点与原创职业模板不一致；请修正分配，或由 Keeper 明确覆盖并填写理由。",
                issues=list(preview.occupation_template_review.issues),
            )
        )
    if preview.financial_profile is None:
        raise ValueError(
            _creation_error(
                "manual_character_financial_profile_unavailable",
                "无法从信用评级生成财务资料，人物卡不能保存。",
            )
        )
    validate_creation_background(
        draft.model_dump(), override_confirmed=draft.keeper_background_override,
        override_reason=draft.keeper_background_override_reason,
    )
    if draft.point_buy_allocation is not None:
        allocation = InvestigatorPointBuy.model_validate(draft.point_buy_allocation.model_dump())
        if not draft.keeper_point_buy_review_confirmed:
            raise ValueError("购点卡定稿前，须由 Keeper 明确核对本团预算、最低属性特例与当前最终数值。")
        if draft.attributes != allocation.attributes and len(draft.point_buy_current_values_reason or "") < 8:
            raise ValueError("当前属性与购点基准不同；请填写至少 8 个字的年龄补正或人工修改说明，并重新复核。")
    fingerprint = _draft_fingerprint(draft)
    financial_profile = preview.financial_profile
    public_background = preview.public_background
    provenance_base = {
        "source_workbook": "manual_web_builder",
        "source_sheet": "原创调查员表单",
    }
    provenance: dict[str, ImportFieldProvenance] = {
        "investigator_name": ImportFieldProvenance(
            **provenance_base,
            source_anchor="investigator_name",
        ),
        "occupation": ImportFieldProvenance(
            **provenance_base,
            source_anchor="occupation",
        ),
        "starting_inventory": ImportFieldProvenance(
            **provenance_base,
            source_anchor="starting_inventory",
        ),
        "weapons": ImportFieldProvenance(
            **provenance_base,
            source_anchor="weapons",
        ),
        "melee_weapons": ImportFieldProvenance(
            **provenance_base,
            source_anchor="melee_weapons",
        ),
        "derived_stats.hp": ImportFieldProvenance(
            **provenance_base,
            source_anchor="attributes.constitution+attributes.size",
        ),
        "derived_stats.mp": ImportFieldProvenance(
            **provenance_base,
            source_anchor="attributes.power",
        ),
        "derived_stats.san": ImportFieldProvenance(
            **provenance_base,
            source_anchor="attributes.power",
        ),
        "derived_stats.luck": ImportFieldProvenance(
            **provenance_base,
            source_anchor="starting_luck",
        ),
    }
    for allocation in draft.skill_allocations:
        provenance[f"skills.{allocation.skill_name}"] = ImportFieldProvenance(
            **provenance_base,
            source_anchor=f"skill_allocations.{allocation.skill_name}",
        )
    for stat_name in CharacterSheetExtraction.REQUIRED_CORE_STATS:
        provenance[f"core_stats.{stat_name}"] = ImportFieldProvenance(
            **provenance_base,
            source_anchor=f"attributes.{stat_name}",
        )
    extraction = CharacterSheetExtraction(
        character_id=preview.character.id,
        investigator_name=draft.investigator_name,
        player_name=draft.player_name,
        occupation=draft.occupation,
        era=draft.era,
        age=draft.age,
        sex=draft.sex,
        residence=draft.residence,
        hometown=draft.hometown,
        core_stats=draft.attributes.model_dump(mode="json"),
        derived_stats=dict(preview.derived_stats),
        skills=dict(draft.skills),
        weapons=list(draft.weapons),
        melee_weapons=list(draft.melee_weapons),
        starting_inventory=list(draft.starting_inventory),
        background_traits=public_background,
        secrets=draft.keeper_secret,
        campaign_notes=draft.player_private_notes,
        template_profile=MANUAL_INVESTIGATOR_PROFILE,
        source_metadata={
            "creation_origin": "manual_web_builder",
            "creation_status": "keeper_confirmed",
            "creation_fingerprint": fingerprint,
            **({"standard_roll_receipt_json": draft.standard_roll_receipt.model_dump_json()}
               if draft.standard_roll_receipt is not None else {}),
            **({"external_roll_reference_json": draft.external_roll_reference.model_dump_json(),
                "external_roll_reference_verified": "false"}
               if draft.external_roll_reference is not None else {}),
            **({"luck_roll_receipt_json": draft.luck_roll_receipt.model_dump_json()}
               if draft.luck_roll_receipt is not None else {}),
            **({"external_luck_reference_json": draft.external_luck_reference.model_dump_json(),
                "external_luck_reference_verified": "false"}
               if draft.external_luck_reference is not None else {}),
            "rules_reference": MANUAL_INVESTIGATOR_RULE_REFERENCE,
            "skill_point_rules_reference": (
                MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE
            ),
            "financial_rules_reference": (
                MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE
            ),
            "template_reference": MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
            "financial_era": financial_profile.era.value,
            "credit_rating": str(financial_profile.credit_rating),
            "credit_rating_occupation_minimum": str(
                preview.credit_rating_review.occupation_minimum
            ),
            "credit_rating_occupation_maximum": str(
                preview.credit_rating_review.occupation_maximum
            ),
            "credit_rating_review_status": (
                preview.credit_rating_review.status.value
            ),
            "living_standard": financial_profile.living_standard.value,
            "living_standard_label": financial_profile.living_standard_label,
            "cash_cents": str(financial_profile.cash_cents),
            "cash_label": financial_profile.cash_label,
            "other_assets_cents": str(financial_profile.other_assets_cents),
            "other_assets_label": financial_profile.other_assets_label,
            "other_assets_open_ended": str(
                financial_profile.other_assets_open_ended
            ).lower(),
            "spending_level_cents": str(financial_profile.spending_level_cents),
            "spending_level_label": financial_profile.spending_level_label,
            "occupation_point_formula": draft.occupation_point_formula.value,
            "occupation_template_id": draft.occupation_template_id or "",
            "occupation_template_review_status": (
                preview.occupation_template_review.status
            ),
            "occupation_bonus_attribute": (
                draft.occupation_bonus_attribute.value
                if draft.occupation_bonus_attribute is not None
                else ""
            ),
            "occupation_point_budget": str(preview.skill_point_budget.occupation_budget),
            "occupation_points_spent": str(preview.skill_point_budget.occupation_spent),
            "personal_interest_point_budget": str(
                preview.skill_point_budget.personal_interest_budget
            ),
            "personal_interest_points_spent": str(
                preview.skill_point_budget.personal_interest_spent
            ),
            "skill_point_budget_status": preview.skill_point_budget.status.value,
            "skill_base_value_review_status": (
                preview.skill_base_value_review.status.value
            ),
            "skill_base_value_mismatch_count": str(
                preview.skill_base_value_review.mismatch_count
            ),
            "skill_base_value_unrecognized_count": str(
                preview.skill_base_value_review.unrecognized_count
            ),
            "skill_rule_override_used": str(
                draft.keeper_skill_rule_override
            ).lower(),
            "skill_rule_override_reason_sha256": (
                hashlib.sha256(
                    draft.keeper_skill_rule_override_reason.encode("utf-8")
                ).hexdigest()
                if draft.keeper_skill_rule_override_reason
                else ""
            ),
            "skill_allocations_json": json.dumps(
                [
                    {
                        "skill_name": item.skill_name,
                        "base_value": item.base_value,
                        "occupation_points": item.occupation_points,
                        "personal_interest_points": item.personal_interest_points,
                        "final_score": item.final_score,
                    }
                    for item in draft.skill_allocations
                ],
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "background_sections_json": json.dumps(
                {
                    field_name: getattr(draft, field_name)
                    for field_name, _ in _MANUAL_BACKGROUND_FIELDS
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "background_fears_and_weaknesses": draft.fears_and_weaknesses or "",
            **({
                "point_buy_allocation_json": draft.point_buy_allocation.model_dump_json(),
                "point_buy_current_values_reason": draft.point_buy_current_values_reason or "",
            } if draft.point_buy_allocation is not None else {}),
            "background_override_used": str(draft.keeper_background_override).lower(),
            "background_override_reason": draft.keeper_background_override_reason or "",
            "manual_revision": "1",
            "weapon_count": str(len(draft.weapons)),
            "melee_weapon_count": str(len(draft.melee_weapons)),
        },
        field_provenance=provenance,
        extraction_confidence=1.0,
        ambiguous_fields=[],
    )
    reliable_fields = [
        "investigator_name",
        "occupation",
        "age",
        "core_stats",
        "derived_stats",
        "skills",
        "weapons",
        "melee_weapons",
    ]
    for field_name in (
        "player_name",
        "sex",
        "residence",
        "hometown",
        "starting_inventory",
        "background_traits",
        "secrets",
        "campaign_notes",
    ):
        if getattr(extraction, field_name):
            reliable_fields.append(field_name)
    review = CharacterImportReview(
        template_profile_used=MANUAL_INVESTIGATOR_PROFILE,
        reliably_extracted_fields=reliable_fields,
        ambiguous_fields=[],
        manual_review_required=False,
        warnings=(
            ["Keeper 已明确覆盖技能点、基础值或信用评级规则；原始理由仅以 SHA-256 指纹留档。"]
            if draft.keeper_skill_rule_override
            else []
        ) + (["外来骰点记录仅作未验证参考；最终人物数值由 Keeper 人工确认，不代表本机验骰。"]
             if draft.external_roll_reference is not None else [])
        + (["外来初始幸运仅作未验证参考；当前幸运须由 Keeper 核对，不代表本机验骰。"]
           if draft.external_luck_reference is not None else [])
        + (["Keeper 已按本团人工裁定确认背景例外；理由仅 Keeper 可见，重新定稿须再次确认。"]
           if draft.keeper_background_override else []),
    )
    source = KnowledgeSourceState(
        source_id=preview.source_id,
        source_kind=KnowledgeSourceKind.CHARACTER_SHEET,
        source_format=KnowledgeSourceFormat.JSON,
        document_identity=f"manual-investigator:{draft.creation_request_id}",
        source_title_zh=f"{draft.investigator_name} 人物卡",
        source_metadata={
            "card_category": "investigator",
            **({"initial_luck_record_kind": str(preview.initial_luck_summary["record_kind"]),
                "initial_luck_original": str(preview.initial_luck_summary["original_luck"]),
                "initial_luck_current": str(draft.starting_luck)} if preview.initial_luck_summary else {}),
            **({
                "point_buy_budget": str(draft.point_buy_allocation.budget),
                "point_buy_allocated": str(draft.point_buy_allocation.allocated),
                "point_buy_current_values_differ": str(draft.attributes != draft.point_buy_allocation.attributes).lower(),
                "point_buy_minimum_exception_used": str(bool(draft.point_buy_allocation.minimum_exception_reason)).lower(),
            } if draft.point_buy_allocation is not None else {}),
            "creation_origin": "manual_web_builder",
            "creation_status": "keeper_confirmed",
            "creation_fingerprint": fingerprint,
            "player_private_notes_present": str(
                bool(draft.player_private_notes)
            ).lower(),
            "keeper_secret_present": str(bool(draft.keeper_secret)).lower(),
            "rules_reference": MANUAL_INVESTIGATOR_RULE_REFERENCE,
            "skill_point_rules_reference": (
                MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE
            ),
            "financial_rules_reference": (
                MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE
            ),
            "template_reference": MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
            "financial_era": financial_profile.era.value,
            "credit_rating": str(financial_profile.credit_rating),
            "credit_rating_occupation_minimum": str(
                preview.credit_rating_review.occupation_minimum
            ),
            "credit_rating_occupation_maximum": str(
                preview.credit_rating_review.occupation_maximum
            ),
            "credit_rating_review_status": (
                preview.credit_rating_review.status.value
            ),
            "living_standard": financial_profile.living_standard.value,
            "living_standard_label": financial_profile.living_standard_label,
            "cash_label": financial_profile.cash_label,
            "other_assets_label": financial_profile.other_assets_label,
            "spending_level_label": financial_profile.spending_level_label,
            "occupation_point_formula": draft.occupation_point_formula.value,
            "occupation_template_id": draft.occupation_template_id or "",
            "occupation_template_review_status": (
                preview.occupation_template_review.status
            ),
            "occupation_point_budget": str(preview.skill_point_budget.occupation_budget),
            "occupation_points_spent": str(preview.skill_point_budget.occupation_spent),
            "personal_interest_point_budget": str(
                preview.skill_point_budget.personal_interest_budget
            ),
            "personal_interest_points_spent": str(
                preview.skill_point_budget.personal_interest_spent
            ),
            "skill_point_budget_status": preview.skill_point_budget.status.value,
            "skill_base_value_review_status": (
                preview.skill_base_value_review.status.value
            ),
            "skill_base_value_mismatch_count": str(
                preview.skill_base_value_review.mismatch_count
            ),
            "skill_base_value_unrecognized_count": str(
                preview.skill_base_value_review.unrecognized_count
            ),
            "skill_rule_override_used": str(
                draft.keeper_skill_rule_override
            ).lower(),
            "skill_rule_override_reason_present": str(
                bool(draft.keeper_skill_rule_override_reason)
            ).lower(),
            "manual_revision": "1",
        },
        default_visibility=VisibilityScope.KP_ONLY,
        is_authoritative=True,
        character_sheet_extraction=extraction,
        character_sheet_review=review,
    )
    return source, preview
