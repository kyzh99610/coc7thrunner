from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.models import CharacterAttributes


POINT_BUY_RULE_REFERENCE = "核心规则书 3.7 方案四（PDF p39 / 印刷页31）；house_rules.md 5.1"


class InvestigatorPointBuy(BaseModel):
    """Pre-age allocation, not an attestation of later human-edited values."""

    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")
    method: Literal["coc7_point_buy_v1"] = "coc7_point_buy_v1"
    generation_status: Literal["generated_draft"] = "generated_draft"
    budget: int = Field(default=460, strict=True, ge=120, le=720)
    attributes: CharacterAttributes
    minimum_exception_reason: str | None = Field(default=None, max_length=600)

    @field_validator("attributes", mode="before")
    @classmethod
    def require_integer_values(cls, value: object) -> object:
        raw = value.model_dump() if isinstance(value, CharacterAttributes) else value
        if isinstance(raw, dict) and any(type(item) is not int for item in raw.values()):
            raise ValueError("属性要填整数。")
        if isinstance(raw, dict) and set(raw) != set(CharacterAttributes.model_fields):
            raise ValueError("八项属性都要填，幸运不能用点数买。")
        if isinstance(raw, dict) and any(not 15 <= item <= 90 for item in raw.values()):
            raise ValueError("每项属性要在 15 到 90 之间。")
        return value

    @field_validator("minimum_exception_reason", mode="before")
    @classmethod
    def trim_reason(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_allocation(self) -> Self:
        values = self.attributes.model_dump()
        if any(not 15 <= value <= 90 for value in values.values()):
            raise ValueError("每项属性要在 15 到 90 之间。")
        spent = sum(values.values())
        if spent != self.budget:
            raise ValueError(f"用了 {spent} 点，预算是 {self.budget} 点。请正好用完（不算幸运）。")
        low = self.attributes.intelligence < 40 or self.attributes.size < 40
        if low and len(self.minimum_exception_reason or "") < 8:
            raise ValueError("智力或 SIZ 低于 40，要填写至少 8 个字的主持人特例理由。")
        if not low and self.minimum_exception_reason:
            raise ValueError("智力和体型都不低于 40，不用写低于下限的理由，请清空。")
        return self

    @property
    def allocated(self) -> int:
        return sum(self.attributes.model_dump().values())
