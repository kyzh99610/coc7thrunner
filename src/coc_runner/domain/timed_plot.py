from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.scenario_authoring_limits import MAX_PERSONAL_ENDING_GROUP
from coc_runner.domain.scenario_investigator_tracks import (
    MAX_INVESTIGATOR_TRACK_VALUE, ScenarioInvestigatorTrack, ScenarioSharedTrack, ScenarioTrack, TrackKey, TrackValue,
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
DecisionSceneId = Annotated[str, Field(min_length=1, max_length=160)]


class _TrackBranch(BaseModel):
    """Keeper prompts only. Neither branch is a player-facing message or an automatic effect."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    label: ClassVar[str]
    track_key: TrackKey
    threshold: int = Field(ge=1, le=MAX_INVESTIGATOR_TRACK_VALUE, strict=True)
    below_note: str = Field(min_length=1, max_length=400)
    reached_note: str = Field(min_length=1, max_length=400)

    @field_validator("below_note", "reached_note", mode="before")
    @classmethod
    def normalize_line_endings(cls, value: object) -> object:
        return value.replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else value

    def track(self, specs: Sequence[ScenarioTrack]) -> ScenarioTrack:
        spec = next((item for item in specs if item.key == self.track_key), None)
        if spec is None:
            raise ValueError(f"固定事件分支引用了未填写的{self.label}。")
        if self.threshold > spec.maximum:
            raise ValueError(f"固定事件分支的阈值不能超过{self.label}上限。")
        return spec

    def note_for(self, value: int) -> str:
        return self.reached_note if value >= self.threshold else self.below_note


class TimedTrackBranch(_TrackBranch):
    label = "个人计量"

    def current_value(self, session: SessionState, actor: str) -> int:
        source = session.scenario.authoring_source
        spec = self.track(source.investigator_tracks if source else ())
        return session.investigator_track_values.get(actor, {}).get(spec.key, spec.initial)


class TimedSharedBranch(_TrackBranch):
    label = "全桌计量"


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
    decision_group: str = Field(default="", strict=True, max_length=MAX_PERSONAL_ENDING_GROUP, exclude_if=lambda v: not v)
    additional_decision_scene_ids: list[DecisionSceneId] = Field(
        default_factory=list, max_length=31, exclude_if=lambda v: not v,
    )
    memory_question: str = Field(default="", strict=True, max_length=240, exclude_if=lambda v: not v)
    track_branch: TimedTrackBranch | None = Field(default=None, exclude_if=lambda value: value is None)
    shared_branch: TimedSharedBranch | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def delivery_scenes(self) -> tuple[str, ...]:
        return (self.scene_id, *self.additional_decision_scene_ids) if self.scene_id else ()

    @model_validator(mode="after")
    def private_branch(self) -> Self:
        if self.decision_group and (not self.individual_narration or not self.scene_id):
            raise ValueError("个人抉择须选定地点并勾选逐人私下发布。")
        if self.additional_decision_scene_ids and not self.decision_group:
            raise ValueError("只有关联个人抉择的事件可以增加分队地点。")
        if len(set(self.delivery_scenes)) != len(self.delivery_scenes):
            raise ValueError("个人抉择的分队地点不能重复或包含主场景。")
        if self.memory_question and not self.individual_narration:
            raise ValueError("私人伏笔只能用于逐人私下发布的事件。")
        if self.track_branch and not self.individual_narration:
            raise ValueError("按个人计量分支的固定事件必须勾选逐人私下发布。")
        return self


def validate_decision_groups(
    plans: Sequence[TimedPlotPlan], outcomes: Iterable[tuple[str, str, str | None]],
) -> None:
    """One private encounter per choice group, at the place where the answer can be judged."""
    linked = [p for p in plans if p.decision_group]
    if not linked:
        return
    if len({p.decision_group for p in linked}) != len(linked):
        raise ValueError("同一组个人结局只能关联一次个人抉择。")
    rows = list(outcomes)
    times = {p.plan_id: (p.game_day, p.minute_of_day) for p in plans}
    for plan in linked:
        branches = [(scene, deadline) for group, scene, deadline in rows if group == plan.decision_group]
        if {scene for scene, _ in branches} != set(plan.delivery_scenes):
            raise ValueError("个人抉择须关联已填写的个人结局组，且各发布地点与该组分支的地点须完全对应。")
        if any(key in times and times[key] <= times[plan.plan_id] for _, key in branches if key):
            raise ValueError("个人抉择须安排在关联分支的截止时间之前。")


def private_plot_scopes(
    plans: Sequence[TimedPlotPlan], *, opening_day: int = 1,
) -> dict[str, tuple[str, str, tuple[str, ...], int, int]]:
    return {p.plan_id: (p.decision_group, p.memory_question, p.delivery_scenes, opening_day + p.game_day - 1, p.minute_of_day)
            for p in plans if p.decision_group or p.memory_question}


def validate_memory_prompt(plans: Sequence[TimedPlotPlan]) -> None:
    if sum(bool(p.memory_question) for p in plans) > 1:
        raise ValueError("每人每案只问一件小事，私人伏笔只能关联一次。")


def branch_scopes(plans: Sequence[TimedPlotPlan]) -> dict[str, tuple[TimedTrackBranch | None, TimedSharedBranch | None, bool, str | None]]:
    return {
        plan.plan_id: (plan.track_branch, plan.shared_branch, plan.individual_narration, plan.scene_id)
        for plan in plans if plan.track_branch or plan.shared_branch
    }


def validate_timed_plot_plans(
    plans: list[TimedPlotPlan], *, scene_ids: set[str], tracks: Sequence[ScenarioInvestigatorTrack],
    shared_tracks: Sequence[ScenarioSharedTrack] = (),
) -> None:
    if len({plan.plan_id for plan in plans}) != len(plans):
        raise ValueError("固定事件编号不能重复。")
    validate_memory_prompt(plans)
    if any(scene not in scene_ids for plan in plans for scene in plan.delivery_scenes):
        raise ValueError("固定事件引用了未填写的场景。")
    for plan in plans:
        if plan.track_branch:
            plan.track_branch.track(tracks)
        if plan.shared_branch:
            plan.shared_branch.track(shared_tracks)


class TimedPlotEntry(TimedPlotPlan):
    """Session copy; its game day is absolute within the campaign clock."""

    game_day: int = Field(ge=1, strict=True)
    status: Literal["pending", "narrated", "skipped"] = "pending"
    resolution_event_id: str | None = Field(default=None, min_length=1, max_length=160)
    personal_receipts: dict[RecipientId, ReceiptId] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    decision_locations: dict[RecipientId, DecisionSceneId] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda v: not v,
    )
    track_at_delivery: dict[RecipientId, TrackValue] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    shared_at_delivery: TrackValue | None = Field(default=None, exclude_if=lambda value: value is None)

    def decision_scene_for(self, actor: str) -> str | None:
        return self.decision_locations.get(actor) if self.additional_decision_scene_ids else self.scene_id

    def shared_reading(self, session: SessionState) -> int | None:
        # A single event can be delivered to different seats over several saves.
        if not self.shared_branch or self.shared_at_delivery is not None:
            return self.shared_at_delivery
        source = session.scenario.authoring_source
        track = self.shared_branch.track(source.shared_tracks if source else ())
        return session.shared_track_values.get(track.key, track.initial)

    @model_validator(mode="after")
    def consistent_receipt(self) -> Self:
        if (self.status == "pending") != (self.resolution_event_id is None):
            raise ValueError("固定事件的处理状态与回执不一致。")
        if set(self.track_at_delivery) != (set(self.personal_receipts) if self.track_branch else set()):
            raise ValueError("固定事件的发布时计量与个人回执不一致。")
        if (set(self.decision_locations) != (set(self.personal_receipts) if self.additional_decision_scene_ids else set())
                or any(place not in self.delivery_scenes for place in self.decision_locations.values())):
            raise ValueError("个人抉择的地点与接收回执不一致。")
        delivered = self.status == "narrated" or bool(self.personal_receipts)
        if (self.shared_at_delivery is not None) != (self.shared_branch is not None and delivered):
            raise ValueError("固定事件的全桌计量与发布记录不一致。")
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
