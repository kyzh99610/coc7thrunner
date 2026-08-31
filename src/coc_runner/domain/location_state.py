from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from coc_runner.compat import StrEnum


COC7_KEEPER_LOCATION_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 第10章 主持游戏："
    "Keeper 负责呈现谜题并裁定当前世界状况"
)
COC7_KEEPER_LOCATION_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · HP、SAN、MP、Luck、技能、状态、"
    "资产与随身物品字段保持独立"
)


class LocationAccessState(StrEnum):
    UNKNOWN = "unknown"
    OPEN = "open"
    RESTRICTED = "restricted"
    CLOSED = "closed"
    DESTROYED = "destroyed"


class LocationStateSource(StrEnum):
    MANUAL = "manual"
    CAMPAIGN_MEMORY = "campaign_memory"


def _normalize_location_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("location state text must not be blank")
    return normalized


class LocationStateEffect(BaseModel):
    scene_id: str = Field(min_length=1, max_length=120)
    scene_title: str = Field(min_length=1, max_length=120)
    access_state: LocationAccessState
    keeper_condition: str = Field(min_length=1, max_length=600)
    known_to_investigators: bool = False
    public_summary: str | None = Field(default=None, min_length=1, max_length=400)
    source: LocationStateSource = LocationStateSource.MANUAL
    campaign_source_session_id: str | None = Field(
        default=None,
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    updated_by_operator_id: str = Field(min_length=1, max_length=80)

    @field_validator(
        "scene_id",
        "scene_title",
        "keeper_condition",
        "public_summary",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            return value
        return _normalize_location_text(value)

    @model_validator(mode="after")
    def validate_boundaries(self) -> "LocationStateEffect":
        if self.known_to_investigators != (self.public_summary is not None):
            raise ValueError(
                "public location state requires a public summary, and hidden state forbids it"
            )
        has_campaign_source = self.campaign_source_session_id is not None
        if has_campaign_source != (self.source == LocationStateSource.CAMPAIGN_MEMORY):
            raise ValueError(
                "campaign location source and campaign source session must be declared together"
            )
        return self


class SessionLocationState(BaseModel):
    scene_id: str = Field(min_length=1, max_length=120)
    scene_title: str = Field(min_length=1, max_length=120)
    access_state: LocationAccessState
    keeper_condition: str = Field(min_length=1, max_length=600)
    known_to_investigators: bool = False
    public_summary: str | None = Field(default=None, min_length=1, max_length=400)
    source: LocationStateSource = LocationStateSource.MANUAL
    campaign_source_session_id: str | None = Field(
        default=None,
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    updated_by_operator_id: str = Field(min_length=1, max_length=80)
    updated_at: datetime
    rules_reference: str = Field(
        default=COC7_KEEPER_LOCATION_RULE_REFERENCE,
        min_length=1,
        max_length=240,
    )
    character_sheet_reference: str = Field(
        default=COC7_KEEPER_LOCATION_SHEET_REFERENCE,
        min_length=1,
        max_length=240,
    )

    @field_validator(
        "scene_id",
        "scene_title",
        "keeper_condition",
        "public_summary",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            return value
        return _normalize_location_text(value)

    @model_validator(mode="after")
    def validate_boundaries(self) -> "SessionLocationState":
        LocationStateEffect(
            scene_id=self.scene_id,
            scene_title=self.scene_title,
            access_state=self.access_state,
            keeper_condition=self.keeper_condition,
            known_to_investigators=self.known_to_investigators,
            public_summary=self.public_summary,
            source=self.source,
            campaign_source_session_id=self.campaign_source_session_id,
            updated_by_operator_id=self.updated_by_operator_id,
        )
        return self


class VisibleLocationState(BaseModel):
    scene_id: str = Field(min_length=1, max_length=120)
    scene_title: str = Field(min_length=1, max_length=120)
    access_state: LocationAccessState
    public_summary: str = Field(min_length=1, max_length=400)
    updated_at: datetime


def build_session_location_state(
    effect: LocationStateEffect,
    *,
    current_time: datetime,
) -> SessionLocationState:
    return SessionLocationState(
        **effect.model_dump(),
        updated_at=current_time,
    )


def project_visible_location_state(
    state: SessionLocationState,
) -> VisibleLocationState | None:
    if not state.known_to_investigators or state.public_summary is None:
        return None
    return VisibleLocationState(
        scene_id=state.scene_id,
        scene_title=state.scene_title,
        access_state=state.access_state,
        public_summary=state.public_summary,
        updated_at=state.updated_at,
    )
