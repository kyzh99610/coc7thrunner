from __future__ import annotations

from datetime import datetime
from collections.abc import Mapping
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


BACKGROUND_LABELS = {
    "personal_description": "个人描述",
    "social_background": "社会背景",
    "core_motivation": "核心动机",
    "ideology_and_beliefs": "思想与信念",
    "significant_people": "重要之人",
    "meaningful_locations": "意义非凡之地",
    "treasured_possessions": "宝贵之物",
    "traits": "特质",
    "fears_and_weaknesses": "心理弱点 / 恐惧",
}

CREATION_BACKGROUND_REQUIRED_FIELDS = (
    "social_background", "core_motivation", "ideology_and_beliefs",
    "significant_people", "meaningful_locations", "treasured_possessions",
    "traits", "fears_and_weaknesses",
)


def missing_creation_background(values: Mapping[str, object]) -> list[str]:
    """House-rule completeness only; never infer a person's motives or secrets."""
    return [BACKGROUND_LABELS[key] for key in CREATION_BACKGROUND_REQUIRED_FIELDS
            if not isinstance(values.get(key), str) or not str(values[key]).strip()]


def validate_creation_background(
    values: Mapping[str, object], *, override_confirmed: bool, override_reason: str | None,
) -> None:
    missing = missing_creation_background(values)
    if override_confirmed:
        if len((override_reason or "").strip()) < 8:
            raise ValueError("请写明为什么可以不填完背景（至少 8 个字）。")
    elif missing:
        raise ValueError("人物背景还缺：" + "、".join(missing)
                         + "。没写完可以先留着草稿。")
    elif override_reason:
        raise ValueError("写了理由，还要勾选确认。")


class CharacterBackground(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    personal_description: str = Field(default="", max_length=600)
    social_background: str = Field(default="", max_length=600)
    core_motivation: str = Field(default="", max_length=600)
    ideology_and_beliefs: str = Field(default="", max_length=600)
    significant_people: str = Field(default="", max_length=600)
    meaningful_locations: str = Field(default="", max_length=600)
    treasured_possessions: str = Field(default="", max_length=600)
    traits: str = Field(default="", max_length=600)
    fears_and_weaknesses: str = Field(default="", max_length=600)

    @field_validator("*", mode="before")
    @classmethod
    def trim(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class BackgroundAmendmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    final: CharacterBackground
    reason: str = Field(min_length=5, max_length=500)
    player_agreement_confirmed: bool = False
    amendment_confirmed: bool = False

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class BackgroundRevision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    revision_id: str = Field(default_factory=lambda: f"background-{uuid4().hex}")
    session_id: str = Field(min_length=1, max_length=80)
    scenario_title: str = Field(min_length=1, max_length=160)
    operator_id: str = Field(min_length=1, max_length=80)
    created_at: datetime
    language_preference: Literal["zh-CN", "en-US"] = "zh-CN"
    final: CharacterBackground
    reason: str = Field(min_length=5, max_length=500)
    player_agreement_confirmed: Literal[True] = True


class BackgroundDossier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    initial: CharacterBackground = Field(default_factory=CharacterBackground)
    revisions: list[BackgroundRevision] = Field(default_factory=list, max_length=128)

    @property
    def current(self) -> CharacterBackground:
        return self.revisions[-1].final if self.revisions else self.initial

    @model_validator(mode="after")
    def validate_history(self) -> "BackgroundDossier":
        previous = self.initial
        times = [item.created_at for item in self.revisions]
        if any(time.utcoffset() is None for time in times) or times != sorted(times):
            raise ValueError("背景修订时间要带时区，并按先后保留。")
        if len({item.revision_id for item in self.revisions}) != len(self.revisions):
            raise ValueError("背景修订记录不能重复。")
        for revision in self.revisions:
            if previous == revision.final:
                raise ValueError("背景修订要包含实际变化。")
            previous = revision.final
        return self


def amend_background(
    dossier: BackgroundDossier | None, request: BackgroundAmendmentRequest, *,
    session_id: str, scenario_title: str, now: datetime, language: str,
) -> tuple[BackgroundDossier, BackgroundRevision, list[str]]:
    if not request.player_agreement_confirmed or not request.amendment_confirmed:
        raise ValueError("要先和玩家说好，再勾选确认。")
    original = dossier or BackgroundDossier()
    changed = [field for field in BACKGROUND_LABELS
               if getattr(original.current, field) != getattr(request.final, field)]
    if not changed:
        raise ValueError("背景没有变化，未写入新修订。")
    if len(original.revisions) >= 128:
        raise ValueError("背景改过太多次了，不能再改。")
    revision = BackgroundRevision(
        session_id=session_id, scenario_title=scenario_title, operator_id=request.operator_id,
        created_at=now, language_preference=language, final=request.final, reason=request.reason,
    )
    updated = BackgroundDossier(initial=original.initial, revisions=[*original.revisions, revision])
    return updated, revision, changed
