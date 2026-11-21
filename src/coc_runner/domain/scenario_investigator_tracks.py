from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


MAX_INVESTIGATOR_TRACKS = 8
MAX_INVESTIGATOR_TRACK_VALUE = 999
TrackKey = Annotated[int, Field(ge=1, le=MAX_INVESTIGATOR_TRACKS, strict=True)]
TrackValue = Annotated[int, Field(ge=0, le=MAX_INVESTIGATOR_TRACK_VALUE, strict=True)]


class ScenarioInvestigatorTrack(BaseModel):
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
            raise ValueError("个人计量的初值不能超过上限。")
        return self


class InvestigatorTrackView(BaseModel):
    """Only the assigned investigator sees their own value and its player-facing label."""

    key: TrackKey
    title: str
    value: TrackValue
    maximum: TrackValue


def investigator_track_views(
    specs: Sequence[ScenarioInvestigatorTrack], values: Mapping[int, int],
) -> list[InvestigatorTrackView]:
    return [InvestigatorTrackView(key=spec.key, title=spec.title, value=values.get(spec.key, spec.initial),
                                  maximum=spec.maximum) for spec in specs]
