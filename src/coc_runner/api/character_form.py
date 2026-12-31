"""The character form: its fields, its starting points, and what still stops the card from being saved."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import json
import re
from secrets import randbelow
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from coc_runner.api.campaign_setup import _get_playtest_investigator_profile
from coc_runner.api.web_problems import explain
from coc_runner.application.investigator_creation import (
    ManualInvestigatorDraft, build_manual_investigator_source, format_manual_melee_weapon_lines,
    format_manual_skill_allocation_lines, format_manual_weapon_lines, manual_investigator_creation_fingerprint,
    manual_investigator_draft_from_source, parse_manual_inventory_lines, parse_manual_melee_weapon_lines,
    parse_manual_skill_allocation_lines, parse_manual_weapon_lines,
)
from coc_runner.domain.character_age_adjustment import (
    apply_investigator_age_adjustment, rebase_age_derived_skill_allocations,
)
from coc_runner.domain.character_background import missing_creation_background
from coc_runner.domain.character_creation import (
    InvestigatorSkillAllocation, InvestigatorSkillPointBudget, OccupationBonusAttribute, OccupationPointFormula,
    SkillBaseValueIssueKind, SkillBaseValueRule, calculate_investigator_skill_point_budget, calculate_occupation_skill_point_budget,
    resolve_expected_skill_base_value, review_investigator_credit_rating, review_investigator_skill_base_values,
    weapon_skill_value,
)
from coc_runner.domain.character_point_buy import InvestigatorPointBuy
from coc_runner.domain.character_rolls import InitialInvestigatorLuckRoll, StandardInvestigatorRoll
from coc_runner.domain.dice import compute_damage_bonus_expression
from coc_runner.domain.investigator_finances import (
    InvestigatorFinancialEra, InvestigatorFinancialProfile, calculate_investigator_financial_profile,
)
from coc_runner.domain.investigator_occupation_templates import (
    ORIGINAL_OCCUPATION_TEMPLATES, OccupationTemplateReview, review_occupation_template,
)
from coc_runner.domain.models import Character, CharacterAttributes
from coc_runner.error_details import build_structured_error_detail
from knowledge.schemas import KnowledgeSourceState


ATTRIBUTE_LABELS: tuple[tuple[str, str], ...] = (
    ("strength", "力量 STR"),
    ("constitution", "体质 CON"),
    ("size", "体型 SIZ"),
    ("dexterity", "敏捷 DEX"),
    ("appearance", "外貌 APP"),
    ("intelligence", "智力 INT"),
    ("power", "意志 POW"),
    ("education", "教育 EDU"),
)


_ANY_ATTRIBUTES = CharacterAttributes(**{name: 50 for name, _ in ATTRIBUTE_LABELS})
TEXT_FIELDS: tuple[str, ...] = (
    "point_buy_allocation", "point_buy_budget", "point_buy_minimum_exception_reason",
    "keeper_point_buy_review_confirmed", "point_buy_current_values_reason", "point_buy_replace_confirmed",
    "creation_request_id",
    "character_workcopy_id",
    "character_workcopy_revision",
    "preset_id",
    "occupation_template_id",
    "investigator_name",
    "player_name",
    "occupation",
    "era",
    "age",
    "sex",
    "residence",
    "hometown",
    "starting_luck",
    "standard_roll_receipt",
    "external_roll_reference",
    "luck_roll_receipt", "external_luck_reference", "luck_replace_confirmed",
    "roll_replace_confirmed",
    "age_strength_loss",
    "age_constitution_loss",
    "age_dexterity_loss",
    "age_size_loss",
    "age_adjustment_applied",
    "age_adjustment_applied_age",
    "age_adjustment_before",
    "occupation_point_formula",
    "occupation_bonus_attribute",
    "occupation_credit_rating_minimum",
    "occupation_credit_rating_maximum",
    "skill_entry_mode",
    "skill_grid_row_count",
    "skills_text",
    "inventory_text",
    "weapons_text",
    "melee_weapons_text",
    "personal_description",
    "social_background",
    "core_motivation",
    "fears_and_weaknesses",
    "keeper_background_override_confirmed",
    "keeper_background_override_reason",
    "ideology_and_beliefs",
    "significant_people",
    "meaningful_locations",
    "treasured_possessions",
    "traits",
    "player_private_notes",
    "keeper_secret",
    "keeper_skill_rule_override_confirmed",
    "keeper_skill_rule_override_reason",
    "keeper_review_confirmed",
)


_PRESET_INVENTORY: dict[str, list[str]] = {
    "field_investigator": ["笔记本", "手电筒", "便携相机"],
    "archive_researcher": ["档案手套", "放大镜", "笔记本"],
    "field_medic": ["急救包", "听诊器", "绷带"],
    "mechanic_driver": ["便携工具包", "手电筒", "折叠绳"],
}


_PRESET_WEAPONS: dict[str, str] = {
    "field_investigator": (
        ".32 左轮手枪 | 射击（手枪） |  | 1d8 | 15 | 是 | 1(3) | 6 | 100 | 6"
    ),
}


_PRESET_POINT_FORMULAS: dict[
    str,
    tuple[OccupationPointFormula, OccupationBonusAttribute | None],
] = {
    template_id: (template.formula, template.bonus_attribute)
    for template_id, template in ORIGINAL_OCCUPATION_TEMPLATES.items()
}


def _preset_skill_allocations(
    *,
    preset_id: str,
    profile: Mapping[str, Any],
) -> list[InvestigatorSkillAllocation]:
    formula, bonus_attribute = _PRESET_POINT_FORMULAS[preset_id]
    attributes = CharacterAttributes(**profile["attributes"])
    occupation_remaining = calculate_occupation_skill_point_budget(
        attributes,
        formula=formula,
        bonus_attribute=bonus_attribute,
    )
    credit_range = profile["credit_rating_range"]
    reserved_credit_points = int(credit_range["minimum"])
    credit_rating = int(profile["skills"].get("信用评级", -1))
    if credit_rating < reserved_credit_points:
        raise ValueError("预设信用评级要达到职业范围下限。")
    occupation_remaining -= reserved_credit_points
    if occupation_remaining < 0:
        raise ValueError("预设职业技能点预算不足以达到信用评级下限。")
    allocations: list[InvestigatorSkillAllocation] = []
    for skill_name, final_score in profile["skills"].items():
        expectation = resolve_expected_skill_base_value(
            skill_name,
            attributes=attributes,
        )
        if expectation is None:
            raise ValueError(f"预设技能“{skill_name}”找不到初始值。")
        base_value = expectation.expected_base_value
        improvement = max(0, int(final_score) - base_value)
        required_credit_points = (
            reserved_credit_points if skill_name == "信用评级" else 0
        )
        additional_improvement = improvement - required_credit_points
        if additional_improvement < 0:
            raise ValueError("信用评级用的职业点太少了。")
        occupation_points = required_credit_points + min(
            additional_improvement,
            occupation_remaining,
        )
        personal_interest_points = improvement - occupation_points
        occupation_remaining -= occupation_points - required_credit_points
        allocations.append(
            InvestigatorSkillAllocation(
                skill_name=skill_name,
                base_value=base_value,
                occupation_points=occupation_points,
                personal_interest_points=personal_interest_points,
            )
        )
    return allocations


def form_error(
    *,
    code: str,
    message: str,
    field_name: str | None = None,
) -> dict[str, Any]:
    return build_structured_error_detail(
        code=code,
        message=message,
        scope="manual_investigator_creation",
        field_name=field_name,
    )


def default_form_values(
    *,
    preset_id: str = "field_investigator",
) -> dict[str, str]:
    profile = _get_playtest_investigator_profile(preset_id)
    if profile is None:
        preset_id = "field_investigator"
        profile = _get_playtest_investigator_profile(preset_id)
    assert profile is not None
    occupation_formula, occupation_bonus_attribute = (
        _PRESET_POINT_FORMULAS[preset_id]
    )
    skill_allocations = _preset_skill_allocations(
        preset_id=preset_id,
        profile=profile,
    )
    credit_rating_range = profile["credit_rating_range"]
    values = {
        "creation_request_id": uuid4().hex,
        "character_workcopy_id": uuid4().hex,
        "character_workcopy_revision": "0",
        "preset_id": preset_id,
        "occupation_template_id": preset_id,
        "investigator_name": "",
        "player_name": "",
        "occupation": str(profile["occupation"]),
        "era": "1920s",
        "age": str(profile["age"]),
        "sex": "",
        "residence": "",
        "hometown": "",
        "starting_luck": "50",
        "age_strength_loss": "0",
        "age_constitution_loss": "0",
        "age_dexterity_loss": "0",
        "age_size_loss": "0",
        "age_adjustment_applied": "",
        "age_adjustment_applied_age": "",
        "age_adjustment_before": "",
        "occupation_point_formula": occupation_formula.value,
        "occupation_bonus_attribute": (
            occupation_bonus_attribute.value
            if occupation_bonus_attribute is not None
            else ""
        ),
        "occupation_credit_rating_minimum": str(
            credit_rating_range["minimum"]
        ),
        "occupation_credit_rating_maximum": str(
            credit_rating_range["maximum"]
        ),
        "skill_entry_mode": "grid",
        "skill_grid_row_count": "",
        "skills_text": format_manual_skill_allocation_lines(skill_allocations),
        "inventory_text": "\n".join(
            _PRESET_INVENTORY.get(preset_id, [])
        ),
        "weapons_text": _PRESET_WEAPONS.get(preset_id, ""),
        "melee_weapons_text": "",
        "personal_description": "",
        "luck_roll_receipt": "", "external_luck_reference": "", "luck_replace_confirmed": "",
        "point_buy_allocation": "", "point_buy_budget": "460", "point_buy_minimum_exception_reason": "",
        "keeper_point_buy_review_confirmed": "", "point_buy_current_values_reason": "", "point_buy_replace_confirmed": "",
        "social_background": "",
        "core_motivation": "",
        "fears_and_weaknesses": "",
        "keeper_background_override_confirmed": "",
        "keeper_background_override_reason": "",
        "ideology_and_beliefs": "",
        "significant_people": "",
        "meaningful_locations": "",
        "treasured_possessions": "",
        "traits": "",
        "player_private_notes": "",
        "keeper_secret": "",
        "keeper_skill_rule_override_confirmed": "",
        "keeper_skill_rule_override_reason": "",
        "keeper_review_confirmed": "",
    }
    for attribute_name, _ in ATTRIBUTE_LABELS:
        values[f"attribute_{attribute_name}"] = str(
            profile["attributes"][attribute_name]
        )
    return values


def form_values_from_source(
    source: KnowledgeSourceState,
) -> tuple[dict[str, str], str, bool]:
    draft = manual_investigator_draft_from_source(source)
    fingerprint = manual_investigator_creation_fingerprint(source)
    values = {
        "creation_request_id": draft.creation_request_id,
        "preset_id": "",
        "occupation_template_id": draft.occupation_template_id or "",
        "investigator_name": draft.investigator_name,
        "player_name": draft.player_name or "",
        "occupation": draft.occupation,
        "era": draft.era.value,
        "age": str(draft.age),
        "sex": draft.sex or "",
        "residence": draft.residence or "",
        "hometown": draft.hometown or "",
        "starting_luck": str(draft.starting_luck),
        "standard_roll_receipt": (
            draft.standard_roll_receipt.model_dump_json()
            if draft.standard_roll_receipt is not None else ""
        ),
        "external_roll_reference": (
            draft.external_roll_reference.model_dump_json()
            if draft.external_roll_reference is not None else ""
        ),
        "age_strength_loss": "0",
        "age_constitution_loss": "0",
        "age_dexterity_loss": "0",
        "age_size_loss": "0",
        "age_adjustment_applied": "",
        "age_adjustment_applied_age": "",
        "age_adjustment_before": "",
        "occupation_point_formula": draft.occupation_point_formula.value,
        "occupation_bonus_attribute": (
            draft.occupation_bonus_attribute.value
            if draft.occupation_bonus_attribute is not None
            else ""
        ),
        "occupation_credit_rating_minimum": str(
            draft.occupation_credit_rating_minimum
        ),
        "occupation_credit_rating_maximum": str(
            draft.occupation_credit_rating_maximum
        ),
        "skill_entry_mode": "grid",
        "skill_grid_row_count": "",
        "skills_text": format_manual_skill_allocation_lines(
            draft.skill_allocations
        ),
        "inventory_text": "\n".join(draft.starting_inventory),
        "weapons_text": format_manual_weapon_lines(draft.weapons),
        "melee_weapons_text": format_manual_melee_weapon_lines(
            draft.melee_weapons
        ),
        "personal_description": draft.personal_description or "",
        "luck_roll_receipt": draft.luck_roll_receipt.model_dump_json() if draft.luck_roll_receipt else "",
        "external_luck_reference": draft.external_luck_reference.model_dump_json() if draft.external_luck_reference else "",
        "luck_replace_confirmed": "",
        "point_buy_allocation": draft.point_buy_allocation.model_dump_json() if draft.point_buy_allocation else "",
        "point_buy_budget": str(draft.point_buy_allocation.budget) if draft.point_buy_allocation else "460",
        "point_buy_minimum_exception_reason": (draft.point_buy_allocation.minimum_exception_reason or "") if draft.point_buy_allocation else "",
        "keeper_point_buy_review_confirmed": "", "point_buy_replace_confirmed": "",
        "point_buy_current_values_reason": draft.point_buy_current_values_reason or "",
        "social_background": draft.social_background or "",
        "core_motivation": draft.core_motivation or "",
        "fears_and_weaknesses": draft.fears_and_weaknesses or "",
        "keeper_background_override_confirmed": "",
        "keeper_background_override_reason": draft.keeper_background_override_reason or "",
        "ideology_and_beliefs": draft.ideology_and_beliefs or "",
        "significant_people": draft.significant_people or "",
        "meaningful_locations": draft.meaningful_locations or "",
        "treasured_possessions": draft.treasured_possessions or "",
        "traits": draft.traits or "",
        "player_private_notes": draft.player_private_notes or "",
        "keeper_secret": draft.keeper_secret or "",
        "keeper_skill_rule_override_confirmed": "",
        "keeper_skill_rule_override_reason": draft.keeper_skill_rule_override_reason or "",
        "keeper_review_confirmed": "",
    }
    for attribute_name, _ in ATTRIBUTE_LABELS:
        values[f"attribute_{attribute_name}"] = str(
            getattr(draft.attributes, attribute_name)
        )
    previous_override_used = (
        source.source_metadata.get("skill_rule_override_used") == "true"
    )
    return values, fingerprint, previous_override_used


def normalize_form_values(
    form: Mapping[str, str],
) -> dict[str, str]:
    values = {
        field_name: str(form.get(field_name) or "")
        for field_name in TEXT_FIELDS
    }
    for attribute_name, _ in ATTRIBUTE_LABELS:
        values[f"attribute_{attribute_name}"] = str(
            form.get(f"attribute_{attribute_name}") or ""
        )
    grid_indexes: set[int] = set()
    for field_name, raw_value in form.items() if values["skill_entry_mode"] == "grid" else ():
        match = re.fullmatch(
            r"skill_row_(\d+)_(name|base|occupation|interest)", field_name
        )
        if match is None:
            continue
        raw_index = match.group(1)
        row_index = int(raw_index) if len(raw_index) <= 2 else 60
        if row_index < 60:
            values[field_name] = str(raw_value or "")
            grid_indexes.add(row_index)
        else:
            values["skill_grid_overflow"] = "true"
    if grid_indexes:
        values["skill_grid_row_count"] = str(max(grid_indexes) + 1)
        unresolved = _fill_skill_bases(
            values, grid_indexes
        )
        if unresolved:
            values["skill_grid_unresolved_base"] = "、".join(unresolved[:5])
        values["skills_text"] = skill_grid_text(values)
    return values


def _fill_skill_bases(
    values: dict[str, str], row_indexes: set[int]
) -> list[str]:
    try:
        attributes = CharacterAttributes.model_validate(
            {
                name: int(values[f"attribute_{name}"])
                for name, _ in ATTRIBUTE_LABELS
            }
        )
    except (KeyError, TypeError, ValueError, ValidationError):
        return []
    unresolved: list[str] = []
    for index in sorted(row_indexes):
        name = values.get(f"skill_row_{index}_name", "").strip()
        base_key = f"skill_row_{index}_base"
        if not name:
            continue
        for field in ("occupation", "interest"):
            points_key = f"skill_row_{index}_{field}"
            if not values.get(points_key, "").strip():
                values[points_key] = "0"
        if values.get(base_key, "").strip():
            continue
        expectation = resolve_expected_skill_base_value(
            name, attributes=attributes
        )
        if expectation is None:
            unresolved.append(name[:120])
        else:
            values[base_key] = str(expectation.expected_base_value)
    return unresolved


def skill_grid_text(values: Mapping[str, str]) -> str:
    row_count = min(60, int(values.get("skill_grid_row_count") or "0"))
    lines: list[str] = []
    for index in range(row_count):
        name = str(values.get(f"skill_row_{index}_name") or "").strip()
        base = str(values.get(f"skill_row_{index}_base") or "").strip()
        occupation = str(values.get(f"skill_row_{index}_occupation") or "").strip()
        interest = str(values.get(f"skill_row_{index}_interest") or "").strip()
        if not name and all(value in {"", "0"} for value in (base, occupation, interest)):
            continue
        if name:
            occupation = occupation or "0"
            interest = interest or "0"
        lines.append(f"{name}={base}+{occupation}+{interest}")
    return "\n".join(lines)


def skill_grid_rows(
    values: Mapping[str, str],
) -> list[dict[str, str]]:
    posted_rows = any(key.startswith("skill_row_") for key in values)
    if posted_rows:
        row_count = min(60, int(values.get("skill_grid_row_count") or "0"))
        rows = [
            {
                field: str(values.get(f"skill_row_{index}_{field}") or "")
                for field in ("name", "base", "occupation", "interest")
            }
            for index in range(row_count)
        ]
    else:
        # Taken as written: an unfinished line is shown for a person to finish, never dropped.
        rows = []
        for line in str(values.get("skills_text") or "").replace("：", "=").replace(":", "=").splitlines():
            name, _, points = line.partition("=")
            base, occupation, interest, *_ = [*(part.strip() for part in points.split("+")), "", "", ""]
            if name.strip():
                rows.append({"name": name.strip(), "base": base, "occupation": occupation, "interest": interest})
        del rows[60:]
    try:
        requested_count = int(values.get("skill_grid_row_count") or "0")
    except ValueError:
        requested_count = 0
    target_count = min(60, max(len(rows) + (0 if posted_rows else 3), requested_count))
    rows.extend(
        {"name": "", "base": "", "occupation": "", "interest": ""}
        for _ in range(target_count - len(rows))
    )
    return rows


def parse_integer(
    values: Mapping[str, str],
    *,
    field_name: str,
    label: str,
    minimum: int,
    maximum: int,
) -> int:
    raw_value = str(values.get(field_name) or "").strip()
    if not raw_value.isdigit():
        raise ValueError(
            form_error(
                code="manual_character_integer_required",
                message=f"{label} 请填整数。",
                field_name=field_name,
            )
        )
    parsed = int(raw_value)
    if not minimum <= parsed <= maximum:
        raise ValueError(
            form_error(
                code="manual_character_integer_out_of_range",
                message=f"{label}要在 {minimum} 到 {maximum} 之间。",
                field_name=field_name,
            )
        )
    return parsed


def _roll_age_percentile() -> int:
    return randbelow(100) + 1


def _roll_age_d10() -> int:
    return randbelow(10) + 1


def _roll_age_d6() -> int:
    return randbelow(6) + 1


def apply_age_adjustment(
    values: dict[str, str], *, roll: Callable[[int], int] | None = None,
) -> str:
    if values.get("age_adjustment_applied") == "confirmed":
        raise ValueError("年龄已经调整过了。要重来，先点“撤销年龄调整”。")
    age = parse_integer(
        values, field_name="age", label="年龄", minimum=15, maximum=99
    )
    original_attributes = CharacterAttributes.model_validate(
        {
            name: parse_integer(
                values,
                field_name=f"attribute_{name}",
                label=label,
                minimum=1,
                maximum=99,
            )
            for name, label in ATTRIBUTE_LABELS
        }
    )
    result = apply_investigator_age_adjustment(
        age=age,
        attributes=original_attributes,
        starting_luck=parse_integer(
            values,
            field_name="starting_luck",
            label="幸运",
            minimum=0,
            maximum=99,
        ),
        strength_loss=parse_integer(
            values, field_name="age_strength_loss", label="力量减点", minimum=0, maximum=99
        ),
        constitution_loss=parse_integer(
            values, field_name="age_constitution_loss", label="体质减点", minimum=0, maximum=99
        ),
        dexterity_loss=parse_integer(
            values, field_name="age_dexterity_loss", label="敏捷减点", minimum=0, maximum=99
        ),
        size_loss=parse_integer(
            values, field_name="age_size_loss", label="体型减点", minimum=0, maximum=99
        ),
        roll_percentile=(lambda: roll(100)) if roll is not None else _roll_age_percentile,
        roll_d10=(lambda: roll(10)) if roll is not None else _roll_age_d10,
        roll_d6=(lambda: roll(6)) if roll is not None else _roll_age_d6,
    )
    original_skills_text = values.get("skills_text") or ""
    updated_allocations = rebase_age_derived_skill_allocations(
        parse_manual_skill_allocation_lines(original_skills_text),
        original_attributes=original_attributes,
        adjusted_attributes=result.attributes,
    )

    values["age_adjustment_before"] = json.dumps(
        {
            "attributes": original_attributes.model_dump(),
            "starting_luck": values["starting_luck"],
            "skills_text": original_skills_text,
        },
        ensure_ascii=False,
    )
    for name, _ in ATTRIBUTE_LABELS:
        values[f"attribute_{name}"] = str(getattr(result.attributes, name))
    values["starting_luck"] = str(result.starting_luck)
    values["skills_text"] = format_manual_skill_allocation_lines(updated_allocations)
    values["age_adjustment_applied"] = "confirmed"
    values["age_adjustment_applied_age"] = str(age)
    values["keeper_review_confirmed"] = ""
    values["keeper_point_buy_review_confirmed"] = ""
    if values.get("point_buy_allocation") and not values.get("point_buy_current_values_reason"):
        values["point_buy_current_values_reason"] = "按年龄规则做了调整。"
    clear_skill_rows(values)
    roll_summary = "、".join(
        f"{item.percentile}（教育 +{item.gain}）" for item in result.education_rolls
    )
    luck_summary = (
        f"；幸运又掷了一次 {result.alternate_luck_roll}，取高的"
        if result.alternate_luck_roll is not None
        else ""
    )
    return "按年龄调整好了。" + (f"教育成长掷出 {roll_summary}{luck_summary}。" if roll_summary else f"{luck_summary[1:]}。" if luck_summary else "")


def undo_age_adjustment(values: dict[str, str]) -> str:
    if values.get("age_adjustment_applied") != "confirmed":
        raise ValueError("还没有按年龄调整过。")
    try:
        before = json.loads(values.get("age_adjustment_before") or "")
        attributes = CharacterAttributes.model_validate(before["attributes"])
        starting_luck = int(before["starting_luck"])
        skills_text = str(before["skills_text"])
        if not 0 <= starting_luck <= 99:
            raise ValueError("invalid luck")
        parse_manual_skill_allocation_lines(skills_text)
    except (TypeError, KeyError, ValueError, ValidationError) as exc:
        raise ValueError("调整前的数值读不出来，没有撤销。") from exc
    for name, _ in ATTRIBUTE_LABELS:
        values[f"attribute_{name}"] = str(getattr(attributes, name))
    values["starting_luck"] = str(starting_luck)
    values["skills_text"] = skills_text
    values["age_adjustment_applied"] = ""
    values["age_adjustment_applied_age"] = ""
    values["age_adjustment_before"] = ""
    values["keeper_review_confirmed"] = ""
    values["keeper_point_buy_review_confirmed"] = ""
    values["point_buy_current_values_reason"] = ""
    clear_skill_rows(values)
    return "撤销了。属性、幸运和技能都回到调整前。"


def draft_from_form(
    values: Mapping[str, str],
) -> ManualInvestigatorDraft:
    point_buy = (InvestigatorPointBuy.model_validate_json(values["point_buy_allocation"])
                 if values.get("point_buy_allocation") else None)
    if point_buy is None and values.get("point_buy_minimum_exception_reason"):
        raise ValueError("写了低于 40 的理由，但还没点“就按上面的属性买”。")
    if point_buy is not None:
        if values.get("point_buy_budget") and int(values["point_buy_budget"]) != point_buy.budget:
            raise ValueError("总点数改过了，请再点一次“就按上面的属性买”。")
        if str(values.get("point_buy_minimum_exception_reason") or "").strip() != (point_buy.minimum_exception_reason or ""):
            raise ValueError("低于 40 的理由改过了，请再点一次“就按上面的属性买”。")
    if values.get("skill_grid_overflow") == "true":
        raise ValueError(
            form_error(
                code="manual_character_skill_grid_overflow",
                message="技能最多 60 项，请删掉一些。",
                field_name="skill_grid_row_count",
            )
        )
    if values.get("skill_grid_unresolved_base"):
        raise ValueError(
            form_error(
                code="manual_character_skill_base_not_recognized",
                message=(
                    "这些技能的初始值认不出来："
                    f"{values['skill_grid_unresolved_base']}。请填上初始值。"
                ),
                field_name="skills_text",
            )
        )
    if (
        values.get("age_adjustment_applied") == "confirmed"
        and values.get("age_adjustment_applied_age") != values.get("age")
    ):
        raise ValueError("年龄改过了，请撤销年龄调整再做一次。")
    attributes = {
        attribute_name: parse_integer(
            values,
            field_name=f"attribute_{attribute_name}",
            label=attribute_label,
            minimum=1,
            maximum=99,
        )
        for attribute_name, attribute_label in ATTRIBUTE_LABELS
    }
    skill_allocations = parse_manual_skill_allocation_lines(
        str(values.get("skills_text") or "")
    )
    raw_bonus_attribute = str(
        values.get("occupation_bonus_attribute") or ""
    ).strip()

    def armed(name: str) -> str:
        return complete_weapon_lines(
            str(values.get(name) or ""), attributes=CharacterAttributes.model_validate(attributes),
            skills={item.skill_name: item.final_score for item in skill_allocations},
        )

    return ManualInvestigatorDraft(
        creation_request_id=str(values.get("creation_request_id") or ""),
        investigator_name=str(values.get("investigator_name") or ""),
        player_name=str(values.get("player_name") or ""),
        occupation=str(values.get("occupation") or ""),
        occupation_template_id=str(values.get("occupation_template_id") or ""),
        era=str(values.get("era") or "1920s"),
        age=parse_integer(
            values,
            field_name="age",
            label="年龄",
            minimum=15,
            maximum=99,
        ),
        sex=str(values.get("sex") or ""),
        residence=str(values.get("residence") or ""),
        hometown=str(values.get("hometown") or ""),
        attributes=attributes,
        point_buy_allocation=point_buy,
        keeper_point_buy_review_confirmed=values.get("keeper_point_buy_review_confirmed") == "confirmed",
        point_buy_current_values_reason=str(values.get("point_buy_current_values_reason") or ""),
        standard_roll_receipt=(
            StandardInvestigatorRoll.model_validate_json(values["standard_roll_receipt"])
            if values.get("standard_roll_receipt") else None
        ),
        external_roll_reference=(
            StandardInvestigatorRoll.model_validate_json(values["external_roll_reference"])
            if values.get("external_roll_reference") else None
        ),
        luck_roll_receipt=(InitialInvestigatorLuckRoll.model_validate_json(values["luck_roll_receipt"])
                           if values.get("luck_roll_receipt") else None),
        external_luck_reference=(InitialInvestigatorLuckRoll.model_validate_json(values["external_luck_reference"])
                                if values.get("external_luck_reference") else None),
        starting_luck=parse_integer(
            values,
            field_name="starting_luck",
            label="幸运",
            minimum=0,
            maximum=99,
        ),
        occupation_point_formula=OccupationPointFormula(
            str(
                values.get("occupation_point_formula")
                or OccupationPointFormula.EDUCATION_X4.value
            )
        ),
        occupation_bonus_attribute=(
            OccupationBonusAttribute(raw_bonus_attribute)
            if raw_bonus_attribute
            else None
        ),
        occupation_credit_rating_minimum=parse_integer(
            values,
            field_name="occupation_credit_rating_minimum",
            label="职业信用评级下限",
            minimum=0,
            maximum=99,
        ),
        occupation_credit_rating_maximum=parse_integer(
            values,
            field_name="occupation_credit_rating_maximum",
            label="职业信用评级上限",
            minimum=0,
            maximum=99,
        ),
        skill_allocations=skill_allocations,
        # Writing the reason is the decision. A separate tick only lost people's reasons.
        keeper_skill_rule_override=(
            values.get("keeper_skill_rule_override_confirmed") == "confirmed"
            or bool(str(values.get("keeper_skill_rule_override_reason") or "").strip())
        ),
        keeper_skill_rule_override_reason=str(
            values.get("keeper_skill_rule_override_reason") or ""
        ),
        starting_inventory=parse_manual_inventory_lines(
            str(values.get("inventory_text") or "")
        ),
        weapons=parse_manual_weapon_lines(armed("weapons_text")),
        melee_weapons=parse_manual_melee_weapon_lines(armed("melee_weapons_text")),
        personal_description=str(values.get("personal_description") or ""),
        social_background=str(values.get("social_background") or ""),
        core_motivation=str(values.get("core_motivation") or ""),
        fears_and_weaknesses=str(values.get("fears_and_weaknesses") or ""),
        keeper_background_override=(
            values.get("keeper_background_override_confirmed") == "confirmed"
            or bool(str(values.get("keeper_background_override_reason") or "").strip())
        ),
        keeper_background_override_reason=str(values.get("keeper_background_override_reason") or ""),
        ideology_and_beliefs=str(values.get("ideology_and_beliefs") or ""),
        significant_people=str(values.get("significant_people") or ""),
        meaningful_locations=str(values.get("meaningful_locations") or ""),
        treasured_possessions=str(values.get("treasured_possessions") or ""),
        traits=str(values.get("traits") or ""),
        player_private_notes=str(values.get("player_private_notes") or ""),
        keeper_secret=str(values.get("keeper_secret") or ""),
        keeper_review_confirmed=(
            str(values.get("keeper_review_confirmed") or "") == "confirmed"
        ),
    )


# What a starting point brings along. Name, story and player are the person's own and stay as they are.
_PRESET_FIELDS = (
    "preset_id", "occupation_template_id", "occupation", "occupation_point_formula", "occupation_bonus_attribute",
    "occupation_credit_rating_minimum", "occupation_credit_rating_maximum", "inventory_text", "weapons_text",
    "melee_weapons_text", "skills_text",
)


def apply_preset(values: dict[str, str], preset_id: str) -> None:
    """Start over from another occupation. Rolled or bought attributes are kept, points are given out anew."""
    fresh = default_form_values(preset_id=preset_id)
    kept = any(values.get(key) for key in (
        "standard_roll_receipt", "external_roll_reference", "point_buy_allocation", "age_adjustment_applied"))
    values.update({key: fresh[key] for key in _PRESET_FIELDS})
    if not kept:
        values.update({key: value for key, value in fresh.items() if key.startswith("attribute_")})
    clear_skill_rows(values)
    if kept and (attributes := read_attributes(values)) is not None:
        values["skills_text"] = format_manual_skill_allocation_lines([
            allocation.model_copy(update={
                "base_value": expected.expected_base_value, "occupation_points": 0, "personal_interest_points": 0})
            if (expected := resolve_expected_skill_base_value(allocation.skill_name, attributes=attributes))
            else allocation
            for allocation in parse_manual_skill_allocation_lines(values["skills_text"])
        ])


def clear_skill_rows(values: dict[str, str]) -> None:
    """The table is drawn again from ``skills_text``."""
    for key in tuple(values):
        if key.startswith("skill_row_"):
            del values[key]
    values["skill_grid_row_count"] = ""


_FOLLOWS_ATTRIBUTES = {SkillBaseValueRule.DEXTERITY_HALF, SkillBaseValueRule.EDUCATION}


def follows_attributes(skill_name: str) -> bool:
    """Dodge and the native language start from an attribute, so their base moves with it."""
    known = resolve_expected_skill_base_value(skill_name, attributes=_ANY_ATTRIBUTES)
    return known is not None and known.rule in _FOLLOWS_ATTRIBUTES


def values_from_draft(fields: Mapping[str, str]) -> dict[str, str]:
    """An unfinished form as it was left, whichever way its skills were written down."""
    values = default_form_values() | dict(fields)
    if values["skill_entry_mode"] != "grid":
        clear_skill_rows(values)
        values["skill_entry_mode"] = "grid"
    return normalize_form_values(values)


def correct_skill_bases(values: dict[str, str], *, only_derived: bool = False) -> None:
    """Put the value the rules give next to every skill they know."""
    if (attributes := read_attributes(values)) is None:
        return
    if not any(key.startswith("skill_row_") for key in values):
        rows = skill_grid_rows(values)
        values["skill_grid_row_count"] = str(len(rows))
        values |= {f"skill_row_{index}_{field}": text for index, row in enumerate(rows) for field, text in row.items()}
    for key in [key for key in values if re.fullmatch(r"skill_row_\d+_name", key)]:
        expected = resolve_expected_skill_base_value(values[key], attributes=attributes)
        if expected and (not only_derived or expected.rule in _FOLLOWS_ATTRIBUTES):
            values[key.removesuffix("name") + "base"] = str(expected.expected_base_value)
    values["skills_text"] = skill_grid_text(values)


def read_attributes(values: Mapping[str, str]) -> CharacterAttributes | None:
    try:
        return CharacterAttributes.model_validate(
            {name: int(values[f"attribute_{name}"]) for name, _ in ATTRIBUTE_LABELS})
    except (KeyError, TypeError, ValueError):
        return None


def complete_weapon_lines(raw: str, *, attributes: CharacterAttributes, skills: Mapping[str, int]) -> str:
    """Empty cells mean the ordinary thing: the skill on this card, one shot a round, hardly ever jams."""
    lines = []
    for line in raw.splitlines():
        parts = [part.strip() for part in line.replace("｜", "|").split("|")]
        if len(parts) > 2 and parts[1] and not parts[2]:
            value = weapon_skill_value(parts[1], attributes=attributes, skills=skills)
            parts[2] = "" if value is None else str(value)
        usual = {5: "是", 6: "1", 8: "100", 9: "0"} if len(parts) > 5 else {4: "否"}
        for index, value in usual.items():
            if index < len(parts) and not parts[index]:
                parts[index] = value
        lines.append(" | ".join(parts))
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class CardProblem:
    text: str
    anchor: str = ""
    # A form intent that puts it right with one press, when there is only one right answer.
    fix: str = ""


@dataclass(slots=True)
class CardSoFar:
    """Everything the unfinished form already says about this person."""

    derived: dict[str, str] = field(default_factory=dict)
    budget: InvestigatorSkillPointBudget | None = None
    occupation: OccupationTemplateReview | None = None
    finances: InvestigatorFinancialProfile | None = None
    problems: list[CardProblem] = field(default_factory=list)
    excused: list[str] = field(default_factory=list)


def _said(exc: BaseException) -> str:
    answer = explain(exc)
    return str(answer.get("message") or "") if isinstance(answer, dict) else answer


def card_so_far(values: Mapping[str, str]) -> CardSoFar:
    """Read as much as possible, and say what is still missing with a link to where it is written."""
    card = CardSoFar()

    def wrong(text: str, anchor: str, fix: str = "") -> None:
        if text and all(item.text != text for item in card.problems):
            card.problems.append(CardProblem(text, anchor, fix))

    for name, label, anchor in (
        ("investigator_name", "名字还没写。", "character-name"), ("occupation", "职业还没写。", "character-occupation"),
    ):
        if not str(values.get(name) or "").strip():
            wrong(label, anchor)
    for name, label, low, high, anchor in (
        ("age", "年龄", 15, 99, "character-age"),
        *((f"attribute_{name}", label, 1, 99, "character-attributes") for name, label in ATTRIBUTE_LABELS),
        ("starting_luck", "幸运", 0, 99, "character-attributes"),
    ):
        try:
            parse_integer(values, field_name=name, label=label, minimum=low, maximum=high)
        except ValueError as exc:
            wrong(_said(exc), anchor)
    attributes = read_attributes(values)
    excused = bool(str(values.get("keeper_skill_rule_override_reason") or "").strip())
    if attributes is not None:
        _read_skills(values, attributes, card, wrong, excused=excused)
    rolled = values.get("standard_roll_receipt") or values.get("luck_roll_receipt")
    if (rolled or values.get("point_buy_allocation")) and values.get("age_adjustment_applied") != "confirmed" and not (
            values.get("editing")):
        wrong("还没按年龄调整属性。", "character-age-adjustment")
    missing = missing_creation_background(values)
    if missing and not str(values.get("keeper_background_override_reason") or "").strip():
        wrong(f"背景还有 {len(missing)} 项没写：{'、'.join(missing)}。", "character-background")
    if not card.problems:
        try:
            build_manual_investigator_source(draft_from_form({**values, "keeper_review_confirmed": "confirmed"}))
        except (ValueError, ValidationError) as exc:
            wrong(_said(exc), "")
    return card


def _read_skills(
    values: Mapping[str, str], attributes: CharacterAttributes, card: CardSoFar,
    wrong: Callable[..., None], *, excused: bool,
) -> None:
    def rule(text: str, fix: str = "") -> None:
        if excused:
            card.excused.append(text)
        else:
            wrong(text, "character-skills", fix)

    try:
        person = Character(
            id="character-draft", name="草稿", occupation="草稿", age=int(values.get("age") or 0), attributes=attributes,
            skills={}, starting_luck=int(values.get("starting_luck") or 0))
        card.derived = {
            "生命": str(person.max_hit_points), "魔法": str(person.max_magic_points), "理智": str(person.starting_sanity),
            "移动力": str(person.movement_rate),
            "伤害加值": compute_damage_bonus_expression(strength=attributes.strength, size=attributes.size),
        }
    except (ValueError, ValidationError):
        pass
    if values.get("skill_grid_unresolved_base"):
        wrong(f"不认识这些技能，请填上初始值：{values['skill_grid_unresolved_base']}。", "character-skills")
        return
    try:
        allocations = parse_manual_skill_allocation_lines(str(values.get("skills_text") or ""))
        formula = OccupationPointFormula(str(values.get("occupation_point_formula") or ""))
        bonus = OccupationBonusAttribute(values["occupation_bonus_attribute"]) if values.get("occupation_bonus_attribute") else None
        low, high = (parse_integer(values, field_name=f"occupation_credit_rating_{end}", label=label, minimum=0, maximum=99)
                     for end, label in (("minimum", "信用评级下限"), ("maximum", "信用评级上限")))
        budget = card.budget = calculate_investigator_skill_point_budget(
            attributes=attributes, formula=formula, bonus_attribute=bonus, allocations=allocations)
        occupation = card.occupation = review_occupation_template(
            template_id=values.get("occupation_template_id") or None, occupation=str(values.get("occupation") or ""),
            formula=formula, bonus_attribute=bonus, credit_minimum=low, credit_maximum=high,
            allocations=allocations, keeper_override_used=False)
        credit = review_investigator_credit_rating(allocations=allocations, occupation_minimum=low, occupation_maximum=high)
        bases = review_investigator_skill_base_values(attributes=attributes, allocations=allocations)
    except (ValueError, ValidationError) as exc:
        wrong(_said(exc), "character-skills")
        return
    for spent, total, label in (
        (budget.occupation_spent, budget.occupation_budget, "职业点"),
        (budget.personal_interest_spent, budget.personal_interest_budget, "兴趣点"),
    ):
        if spent > total:
            rule(f"{label}多用了 {spent - total} 点。")
    for issue in occupation.issues:
        rule(issue)
    for issue in bases.issues:
        if issue.issue_kind == SkillBaseValueIssueKind.MISMATCH:
            rule(f"{issue.skill_name}的初始值应该是 {issue.expected_base_value}，现在写的是 {issue.submitted_base_value}。",
                 "correct_skill_bases")
        else:
            rule(f"不认识“{issue.skill_name}”，要主持人破例才能用。")
    for issue in credit.issues:
        rule(issue.message_zh)
    if credit.credit_rating is not None and credit.credit_rating <= 99:
        try:
            card.finances = calculate_investigator_financial_profile(
                credit_rating=credit.credit_rating, era=InvestigatorFinancialEra(values.get("era") or "1920s"))
        except ValueError:
            pass
    skills = {item.skill_name: item.final_score for item in allocations}
    for text, parse in (
        (values.get("weapons_text") or "", parse_manual_weapon_lines),
        (values.get("melee_weapons_text") or "", parse_manual_melee_weapon_lines),
    ):
        try:
            parse(complete_weapon_lines(text, attributes=attributes, skills=skills))
        except (ValueError, ValidationError) as exc:
            wrong(_said(exc), "character-gear")
