from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal, NamedTuple, Self
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.world_time import MINUTES_PER_DAY

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState
    from coc_runner.domain.canonical_state import WorldTimeState


MAX_NPC_SCHEDULE_ENTRIES = 128


class NpcScheduleTemplate(BaseModel):
    """Private module plan; days are relative to this case's first confirmed clock."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    plan_id: str = Field(min_length=1, max_length=160)
    npc_id: str = Field(min_length=1, max_length=160)
    expected_origin_scene_id: str | None = Field(max_length=160)
    target_scene_id: str = Field(min_length=1, max_length=160)
    game_day: int = Field(ge=1, le=9999, strict=True)
    minute_of_day: int = Field(ge=0, le=1439, strict=True)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def distinct_endpoints(self) -> Self:
        if self.expected_origin_scene_id == self.target_scene_id:
            raise ValueError("日程出发地和目的地不能相同。")
        return self


def validate_npc_schedule_templates(
    plans: list[NpcScheduleTemplate], *, scene_ids: set[str], initial_locations: dict[str, str | None],
) -> None:
    if len({plan.plan_id for plan in plans}) != len(plans):
        raise ValueError("模组 NPC 日程编号不能重复。")
    positions = dict(initial_locations)
    occupied: set[tuple[str, int, int]] = set()
    for plan in sorted(plans, key=lambda p: (p.game_day, p.minute_of_day, p.plan_id)):
        if plan.npc_id not in initial_locations:
            raise ValueError("模组日程引用了未填写的 NPC。")
        if plan.target_scene_id not in scene_ids or (plan.expected_origin_scene_id is not None and plan.expected_origin_scene_id not in scene_ids):
            raise ValueError("模组日程引用了未填写的场景。")
        slot = (plan.npc_id, plan.game_day, plan.minute_of_day)
        if slot in occupied:
            raise ValueError("同一 NPC 在同一时刻不能有两条日程。")
        occupied.add(slot)
        if positions[plan.npc_id] != plan.expected_origin_scene_id:
            raise ValueError("模组 NPC 日程出发地与初始驻留或前一条日程目的地不一致。")
        positions[plan.npc_id] = plan.target_scene_id


class NpcScheduleEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schedule_id: str = Field(default_factory=lambda: f"npc-schedule-{uuid4().hex}", pattern=r"^npc-schedule-[0-9a-f]{32}$")
    source_plan_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda value: value is None)
    npc_id: str = Field(min_length=1, max_length=160)
    expected_origin_scene_id: str | None = Field(max_length=160)
    target_scene_id: str = Field(min_length=1, max_length=160)
    game_day: int = Field(ge=1, le=9999, strict=True)
    minute_of_day: int = Field(ge=0, le=1439, strict=True)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)
    status: Literal["pending", "executed", "cancelled"] = "pending"
    created_at: AwareDatetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: AwareDatetime | None = None
    resolution_event_id: str | None = Field(default=None, max_length=160)
    resolution_reason: str | None = Field(default=None, min_length=1, max_length=300)
    arrival_record_id: str | None = Field(
        default=None, pattern=r"^npc-conversation-[0-9a-f]{32}$", exclude_if=lambda v: v is None,
    )

    @model_validator(mode="after")
    def consistent_resolution(self) -> Self:
        if self.arrival_record_id and self.status != "executed":
            raise ValueError("只有已执行的日程可以关联到场交谈。")
        if self.expected_origin_scene_id == self.target_scene_id:
            raise ValueError("日程出发地和目的地不能相同。")
        if self.status == "pending":
            if any(value is not None for value in (self.resolved_at, self.resolution_event_id, self.resolution_reason)):
                raise ValueError("待执行日程不能含已处理回执。")
        elif self.resolved_at is None or not self.resolution_event_id or not self.resolution_reason:
            raise ValueError("已处理日程必须保留时间、理由与正式回执。")
        return self


def npc_schedule_is_due(session: SessionState, entry: NpcScheduleEntry) -> bool:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    return npc_schedule_is_due_at(clock, entry)


def npc_schedule_is_due_at(clock: WorldTimeState | None, entry: NpcScheduleEntry) -> bool:
    return bool(entry.status == "pending" and clock and clock.clock_configured
                and (clock.game_day, clock.minute_of_day) >= (entry.game_day, entry.minute_of_day))


class ScheduleStop(NamedTuple):
    minutes: int
    entries: tuple[NpcScheduleEntry, ...]


def next_schedule_stop(clock: WorldTimeState | None, entries: list[NpcScheduleEntry]) -> ScheduleStop | None:
    """Stop once per future instant, even if the Keeper leaves earlier moves pending."""
    if not clock or not clock.clock_configured:
        return None
    future = [
        (entry, (entry.game_day - clock.game_day) * MINUTES_PER_DAY + entry.minute_of_day - clock.minute_of_day)
        for entry in entries if entry.status == "pending"
    ]
    first = min((minutes for _, minutes in future if minutes > 0), default=None)
    if first is None:
        return None
    return ScheduleStop(first, tuple(entry for entry, minutes in future if minutes == first))


def validate_npc_schedule_registration(session: SessionState, entry: NpcScheduleEntry) -> None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if session.status.value not in {"active", "paused"} or not clock or not clock.clock_configured:
        raise ValueError("请先开始本局并设置游戏内时钟，再登记 NPC 日程。")
    if len(session.npc_schedule) >= MAX_NPC_SCHEDULE_ENTRIES:
        raise ValueError("本局 NPC 日程记录已达 128 项，请分成连续团后续案件；不会清除历史记录。")
    scene_ids = {scene.scene_id for scene in session.scenario.scenes}
    if entry.npc_id not in {npc.npc_id for npc in session.scenario.npcs}:
        raise ValueError("日程人物必须是本局已登记 NPC。")
    if entry.target_scene_id not in scene_ids or (entry.expected_origin_scene_id is not None and entry.expected_origin_scene_id not in scene_ids):
        raise ValueError("日程去向必须使用本局已登记的场景。")
    if (entry.game_day, entry.minute_of_day) < (clock.game_day, clock.minute_of_day):
        raise ValueError("不能登记早于当前游戏时钟的日程；已发生的移动请使用即时地点安排。")
    if any(old.npc_id == entry.npc_id and old.status != "cancelled"
           and (old.game_day, old.minute_of_day) == (entry.game_day, entry.minute_of_day) for old in session.npc_schedule):
        raise ValueError("该 NPC 在此时刻已有日程，请先核对或取消原安排，不能同时前往两个地点。")


def require_due_npc_schedule(
    session: SessionState, *, schedule_id: str, npc_id: str, target_scene_id: str, origin_scene_id: str | None,
) -> NpcScheduleEntry:
    if session.status.value not in {"active", "paused"}:
        raise ValueError("请先开始本局；已结束或尚未开始的案件不能执行 NPC 日程。")
    entry = next((item for item in session.npc_schedule if item.schedule_id == schedule_id), None)
    if entry is None:
        raise LookupError("找不到本局这条 NPC 日程。")
    if entry.status != "pending":
        raise ValueError("此日程已经处理，不能重复执行。")
    if entry.npc_id != npc_id or entry.target_scene_id != target_scene_id:
        raise ValueError("人物或目的地与已登记日程不一致，请重新核对。")
    if not npc_schedule_is_due(session, entry):
        raise ValueError("此日程尚未到点；请先确认实际经过的游戏时间，不会提前执行。")
    if any(old.schedule_id != schedule_id and old.npc_id == npc_id and old.status == "pending"
           and (old.game_day, old.minute_of_day) <= (entry.game_day, entry.minute_of_day) for old in session.npc_schedule):
        raise ValueError("该 NPC 还有更早的未处理日程，请按顺序核对，或明确取消已不适用的安排。")
    if origin_scene_id != entry.expected_origin_scene_id:
        raise ValueError("NPC 实际位置已偏离日程出发地；请取消或重新登记，不能按旧计划传送人物。")
    return entry
