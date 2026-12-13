from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.scenario_investigator_tracks import (
    MAX_INVESTIGATOR_TRACK_VALUE, ScenarioInvestigatorTrack, TrackKey, TrackValue,
)
from coc_runner.domain.world_time import MAX_KEEPER_TIME_ADVANCE_MINUTES, MINUTES_PER_DAY

if TYPE_CHECKING:
    from coc_runner.domain.canonical_state import WorldTimeState
    from coc_runner.domain.models import SessionState


MAX_TIMED_PLOT_ENTRIES = 128
TIMED_PLOT_RESOLUTION = "keeper_timed_plot_resolution"
TIMED_PLOT_NARRATION = "keeper_timed_plot_narration"
TIMED_PLOT_PRIVATE_NARRATION = "keeper_timed_plot_private_narration"

RecipientId = Annotated[str, Field(min_length=1, max_length=80)]
ReceiptId = Annotated[str, Field(min_length=1, max_length=160)]


class TimedTrackBranch(BaseModel):
    """Keeper prompts only. Neither branch is a player-facing message or an automatic effect."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    track_key: TrackKey
    threshold: int = Field(ge=1, le=MAX_INVESTIGATOR_TRACK_VALUE, strict=True)
    below_note: str = Field(min_length=1, max_length=400)
    reached_note: str = Field(min_length=1, max_length=400)

    @field_validator("below_note", "reached_note", mode="before")
    @classmethod
    def normalize_line_endings(cls, value: object) -> object:
        return value.replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else value

    def track(self, specs: Sequence[ScenarioInvestigatorTrack]) -> ScenarioInvestigatorTrack:
        spec = next((item for item in specs if item.key == self.track_key), None)
        if spec is None:
            raise ValueError("固定事件分支引用了未填写的个人计量。")
        if self.threshold > spec.maximum:
            raise ValueError("固定事件分支的阈值不能超过个人计量上限。")
        return spec

    def current_value(self, session: SessionState, actor: str) -> int:
        source = session.scenario.authoring_source
        spec = self.track(source.investigator_tracks if source else ())
        return session.investigator_track_values.get(actor, {}).get(spec.key, spec.initial)

    def note_for(self, value: int) -> str:
        return self.reached_note if value >= self.threshold else self.below_note


class TimedPlotPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    plan_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$")
    game_day: int = Field(ge=1, le=9999, strict=True)
    minute_of_day: int = Field(ge=0, le=1439, strict=True)
    scene_id: str | None = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)
    clock_checkpoint: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    individual_narration: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    track_branch: TimedTrackBranch | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def private_branch(self) -> Self:
        if self.track_branch and not self.individual_narration:
            raise ValueError("按个人计量分支的固定事件必须勾选逐人私下发布。")
        return self


def validate_timed_plot_plans(
    plans: list[TimedPlotPlan], *, scene_ids: set[str], tracks: Sequence[ScenarioInvestigatorTrack],
) -> None:
    if len({plan.plan_id for plan in plans}) != len(plans):
        raise ValueError("固定事件编号不能重复。")
    if any(plan.scene_id is not None and plan.scene_id not in scene_ids for plan in plans):
        raise ValueError("固定事件引用了未填写的场景。")
    for plan in plans:
        if plan.track_branch:
            plan.track_branch.track(tracks)


class TimedPlotEntry(TimedPlotPlan):
    """Session copy; its game day is absolute within the campaign clock."""

    game_day: int = Field(ge=1, strict=True)
    status: Literal["pending", "narrated", "skipped"] = "pending"
    resolution_event_id: str | None = Field(default=None, min_length=1, max_length=160)
    personal_receipts: dict[RecipientId, ReceiptId] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    track_at_delivery: dict[RecipientId, TrackValue] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )

    @model_validator(mode="after")
    def consistent_receipt(self) -> Self:
        if (self.status == "pending") != (self.resolution_event_id is None):
            raise ValueError("固定事件的处理状态与回执不一致。")
        if set(self.track_at_delivery) != (set(self.personal_receipts) if self.track_branch else set()):
            raise ValueError("固定事件的发布时计量与个人回执不一致。")
        receipts = set(self.personal_receipts.values())
        if (len(receipts) != len(self.personal_receipts) or (receipts and not self.individual_narration)
                or (self.individual_narration and self.status == "narrated" and self.resolution_event_id not in receipts)
                or (self.status == "skipped" and self.resolution_event_id in receipts)):
            raise ValueError("个人固定事件的处理状态与接收回执不一致。")
        return self


def timed_plot_is_due(clock: WorldTimeState | None, entry: TimedPlotEntry) -> bool:
    return bool(entry.status == "pending" and clock and clock.clock_configured
                and (clock.game_day, clock.minute_of_day) >= (entry.game_day, entry.minute_of_day))


@dataclass(frozen=True, slots=True)
class TimedPlotStop:
    game_day: int
    minute_of_day: int
    elapsed_minutes: int
    event_count: int
    checkpoint_count: int = 0


def _earliest_pending_stop(clock: WorldTimeState | None, entries: Sequence[TimedPlotEntry]) -> TimedPlotStop | None:
    if clock is None or not clock.clock_configured:
        return None
    pending = [entry for entry in entries if entry.status == "pending"]
    if not pending:
        return None
    day, minute = min((entry.game_day, entry.minute_of_day) for entry in pending)
    advance = (day - clock.game_day) * MINUTES_PER_DAY + minute - clock.minute_of_day
    at_stop = [entry for entry in pending if (entry.game_day, entry.minute_of_day) == (day, minute)]
    return TimedPlotStop(day, minute, advance, len(at_stop), sum(entry.clock_checkpoint for entry in at_stop))


def next_timed_plot_stop(clock: WorldTimeState | None, entries: Sequence[TimedPlotEntry]) -> TimedPlotStop | None:
    """Stop before the next unresolved scene changes could be overlooked."""
    stop = _earliest_pending_stop(clock, entries)
    return stop if stop is not None and 1 <= stop.elapsed_minutes <= MAX_KEEPER_TIME_ADVANCE_MINUTES else None


def next_clock_checkpoint(clock: WorldTimeState | None, entries: Sequence[TimedPlotEntry]) -> TimedPlotStop | None:
    """An unresolved authored checkpoint blocks passage, including if it is already due."""
    return _earliest_pending_stop(clock, [entry for entry in entries if entry.clock_checkpoint])
