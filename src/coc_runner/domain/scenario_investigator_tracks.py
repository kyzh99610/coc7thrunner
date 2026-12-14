from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


MAX_INVESTIGATOR_TRACKS = 8
MAX_INVESTIGATOR_TRACK_VALUE = 999
TrackKey = Annotated[int, Field(ge=1, le=MAX_INVESTIGATOR_TRACKS, strict=True)]
TrackValue = Annotated[int, Field(ge=0, le=MAX_INVESTIGATOR_TRACK_VALUE, strict=True)]


class ScenarioTrack(BaseModel):
    """An authored, case-local counter; changing it never executes a rule."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    key: TrackKey
    title: str = Field(min_length=1, max_length=60)
    maximum: TrackValue = Field(ge=1)
    initial: TrackValue = 0
    keeper_note: str = Field(default="", max_length=600, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def bounded_initial_value(self) -> Self:
        if self.initial > self.maximum:
            raise ValueError("计量的初值不能超过上限。")
        return self


class ScenarioInvestigatorTrack(ScenarioTrack):
    """Each investigator starts with a separate value."""


class ScenarioSharedTrack(ScenarioTrack):
    """One value across the table. Disclosure is an explicit module authoring decision."""

    maximum: int = Field(ge=1, le=MAX_INVESTIGATOR_TRACK_VALUE, strict=True)
    public: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)


TrackScope = Literal["personal", "keeper", "public"]


class NarrationTrackChange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scope: TrackScope
    actor_id: str | None = Field(default=None, min_length=1, max_length=80)
    track_key: TrackKey
    expected_value: TrackValue
    delta: int = Field(ge=-MAX_INVESTIGATOR_TRACK_VALUE, le=MAX_INVESTIGATOR_TRACK_VALUE, strict=True)
    confirmed: bool = Field(strict=True)

    @model_validator(mode="after")
    def check_target(self) -> Self:
        if (self.scope == "personal") != (self.actor_id is not None):
            raise ValueError("只有个人计量需要指定调查员。")
        if not self.confirmed or not self.delta:
            raise ValueError("请填写非零增减量并逐项确认，不改的计量留空。")
        return self


class NarrationTrackSettlement(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    changes: list[NarrationTrackChange] = Field(min_length=1, max_length=5 * MAX_INVESTIGATOR_TRACKS)
    keeper_reason: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def unique_targets(self) -> Self:
        if len({(item.actor_id, item.track_key) for item in self.changes}) != len(self.changes):
            raise ValueError("同一人或全桌的同一项计量只能结算一次。")
        return self


class InvestigatorTrackView(BaseModel):
    """Only player-facing fields of an already scoped track."""

    key: TrackKey
    title: str
    value: TrackValue
    maximum: TrackValue


def investigator_track_views(
    specs: Sequence[ScenarioTrack], values: Mapping[int, int],
) -> list[InvestigatorTrackView]:
    return [InvestigatorTrackView(key=spec.key, title=spec.title, value=values.get(spec.key, spec.initial),
                                  maximum=spec.maximum) for spec in specs]
