from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictStr, model_validator

from coc_runner.domain.character_rolls import (
    InitialInvestigatorLuckRoll, StandardInvestigatorRoll, validate_initial_luck_sources,
)


MAX_CHARACTER_WORKCOPY_BYTES = 128 * 1024
CHARACTER_WORKCOPY_LIMITS = {
    **dict.fromkeys((
        "preset_id", "occupation_template_id", "investigator_name", "player_name",
        "occupation", "era", "sex", "residence", "hometown",
        "occupation_point_formula", "occupation_bonus_attribute", "skill_entry_mode",
    ), 120),
    **dict.fromkeys((
        "age", "starting_luck", "age_strength_loss", "age_constitution_loss",
        "age_dexterity_loss", "age_size_loss", "age_adjustment_applied",
        "age_adjustment_applied_age", "occupation_credit_rating_minimum",
        "occupation_credit_rating_maximum", "skill_grid_row_count",
    ), 16),
    **dict.fromkeys((f"attribute_{name}" for name in (
        "strength", "constitution", "size", "dexterity", "appearance",
        "intelligence", "power", "education",
    )), 16),
    **dict.fromkeys((
        "personal_description", "ideology_and_beliefs", "significant_people",
        "meaningful_locations", "treasured_possessions", "traits",
        "social_background", "core_motivation", "fears_and_weaknesses",
        "keeper_background_override_reason",
        "point_buy_minimum_exception_reason", "point_buy_current_values_reason",
        "keeper_skill_rule_override_reason",
    ), 600),
    "player_private_notes": 1200, "keeper_secret": 1200,
    "creation_request_id": 32, "standard_roll_receipt": 2000,
    "external_roll_reference": 2000,
    "luck_roll_receipt": 500, "external_luck_reference": 500,
    "point_buy_allocation": 3000, "point_buy_budget": 16,
    "age_adjustment_before": 2000, "skills_text": 4000,
    "inventory_text": 2400, "weapons_text": 4000, "melee_weapons_text": 3000,
    **{f"skill_row_{index}_{field}": 120 if field == "name" else 16
       for index in range(60) for field in ("name", "base", "occupation", "interest")},
}
CHARACTER_CONFIRMATIONS = frozenset({
    "keeper_review_confirmed", "keeper_skill_rule_override_confirmed", "roll_replace_confirmed",
    "keeper_background_override_confirmed",
    "keeper_point_buy_review_confirmed", "point_buy_replace_confirmed",
    "luck_replace_confirmed",
})


class InvestigatorWorkCopy(BaseModel):
    """Incomplete private editor content, never a reviewed character or session."""

    model_config = ConfigDict(extra="forbid")
    format: Literal["coc-investigator-workcopy/v1"] = "coc-investigator-workcopy/v1"
    fields: dict[str, StrictStr]

    @model_validator(mode="after")
    def validate_fields(self) -> Self:
        for key, value in self.fields.items():
            if key not in CHARACTER_WORKCOPY_LIMITS or len(value) > CHARACTER_WORKCOPY_LIMITS[key]:
                raise ValueError("人物草稿字段无效或过长；未保存。")
        if re.fullmatch(r"[a-f0-9]{32}", self.fields.get("creation_request_id", "")) is None:
            raise ValueError("人物草稿标识无效；请从创建人物卡入口开始。")
        if self.fields.get("external_roll_reference"):
            StandardInvestigatorRoll.model_validate_json(self.fields["external_roll_reference"])
            if self.fields.get("standard_roll_receipt"):
                raise ValueError("不能同时保存本机骰点凭据和外来骰点参考。")
        local_luck = (InitialInvestigatorLuckRoll.model_validate_json(self.fields["luck_roll_receipt"])
                      if self.fields.get("luck_roll_receipt") else None)
        external_luck = (InitialInvestigatorLuckRoll.model_validate_json(self.fields["external_luck_reference"])
                         if self.fields.get("external_luck_reference") else None)
        validate_initial_luck_sources(local_luck, external_luck,
            has_standard=bool(self.fields.get("standard_roll_receipt") or self.fields.get("external_roll_reference")))
        if self.fields.get("point_buy_allocation"):
            from coc_runner.domain.character_point_buy import InvestigatorPointBuy
            InvestigatorPointBuy.model_validate_json(self.fields["point_buy_allocation"])
            if self.fields.get("standard_roll_receipt") or self.fields.get("external_roll_reference"):
                raise ValueError("购点草案不能同时保留原始掷骰记录。")
        count = self.fields.get("skill_grid_row_count", "")
        if count and (not count.isascii() or not count.isdecimal() or not 0 <= int(count) <= 60):
            raise ValueError("技能行数无效；未保存。")
        row_indexes = [int(key.split("_")[2]) for key in self.fields if key.startswith("skill_row_")]
        if row_indexes:
            needed = max(row_indexes) + 1
            if count and int(count) < needed:
                raise ValueError("技能行数与已填写内容不符；未保存。")
            if not count:
                self.fields["skill_grid_row_count"] = str(needed)
        if len(json.dumps({"format": self.format, "fields": self.fields}, ensure_ascii=False).encode("utf-8")) > MAX_CHARACTER_WORKCOPY_BYTES:
            raise ValueError("人物草稿过大；未保存。")
        return self

    @classmethod
    def import_archive(cls, content: bytes, *, creation_request_id: str) -> Self:
        if len(content) > MAX_CHARACTER_WORKCOPY_BYTES:
            raise ValueError("人物草稿备份不能超过 128 KiB。")

        def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
            if len({key for key, _ in pairs}) != len(pairs):
                raise ValueError("人物草稿备份含重复字段；未载入。")
            return dict(pairs)

        try:
            payload = json.loads(content.decode("utf-8-sig"), object_pairs_hook=unique_object)
        except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError("请选择有效的 UTF-8 人物草稿备份。") from exc
        if not isinstance(payload, dict) or payload.get("format") != "coc-investigator-workcopy/v1":
            raise ValueError("此文件不是支持的人物草稿备份版本。")
        original = cls.model_validate(payload)
        fields = dict(original.fields, creation_request_id=creation_request_id)
        # A portable file cannot attest to local randomness or carry local identity.
        raw_receipt = fields.pop("standard_roll_receipt", "")
        if raw_receipt:
            fields["external_roll_reference"] = StandardInvestigatorRoll.model_validate_json(raw_receipt).model_dump_json()
        local_luck = fields.pop("luck_roll_receipt", "")
        if local_luck:
            fields["external_luck_reference"] = InitialInvestigatorLuckRoll.model_validate_json(local_luck).as_external_reference().model_dump_json()
        return cls(fields=fields)


class SavedInvestigatorWorkCopy(BaseModel):
    draft_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(ge=1)
    content: InvestigatorWorkCopy
    created_at: datetime
    updated_at: datetime

    @property
    def title(self) -> str:
        return self.content.fields.get("investigator_name", "").strip() or "未命名调查员"
