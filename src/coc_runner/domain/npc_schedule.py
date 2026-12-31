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
            raise ValueError("出发地和目的地不能一样。")
        return self


def validate_npc_schedule_templates(
    plans: list[NpcScheduleTemplate], *, scene_ids: set[str], initial_locations: dict[str, str | None],
) -> None:
    if len({plan.plan_id for plan in plans}) != len(plans):
        raise ValueError("剧本人物日程编号不能重复。")
    positions = dict(initial_locations)
    occupied: set[tuple[str, int, int]] = set()
    for plan in sorted(plans, key=lambda p: (p.game_day, p.minute_of_day, p.plan_id)):
        if plan.npc_id not in initial_locations:
            raise ValueError("行程里的人物还没写。")
        if plan.target_scene_id not in scene_ids or (plan.expected_origin_scene_id is not None and plan.expected_origin_scene_id not in scene_ids):
            raise ValueError("行程里的地点还没写。")
        slot = (plan.npc_id, plan.game_day, plan.minute_of_day)
        if slot in occupied:
            raise ValueError("同一个人在同一时间有两段行程。")
        occupied.add(slot)
        if positions[plan.npc_id] != plan.expected_origin_scene_id:
            raise ValueError("行程的出发地和他当时在的地方对不上。")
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
            raise ValueError("他到了之后才能交谈。")
        if self.expected_origin_scene_id == self.target_scene_id:
            raise ValueError("出发地和目的地不能一样。")
        if self.status == "pending":
            if any(value is not None for value in (self.resolved_at, self.resolution_event_id, self.resolution_reason)):
                raise ValueError("待执行日程不能含已处理记录。")
        elif self.resolved_at is None or not self.resolution_event_id or not self.resolution_reason:
            raise ValueError("已处理日程要保留时间、理由与正式记录。")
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
        raise ValueError("先开场并设好时间，再安排行程。")
    if len(session.npc_schedule) >= MAX_NPC_SCHEDULE_ENTRIES:
        raise ValueError("行程最多 128 段，已经满了。")
    scene_ids = {scene.scene_id for scene in session.scenario.scenes}
    if entry.npc_id not in {npc.npc_id for npc in session.scenario.npcs}:
        raise ValueError("没有找到这个人物。")
    if entry.target_scene_id not in scene_ids or (entry.expected_origin_scene_id is not None and entry.expected_origin_scene_id not in scene_ids):
        raise ValueError("没有找到这个地点。")
    if (entry.game_day, entry.minute_of_day) < (clock.game_day, clock.minute_of_day):
        raise ValueError("这个时间已经过了。已经发生的移动，请直接改他的位置。")
    if any(old.npc_id == entry.npc_id and old.status != "cancelled"
           and (old.game_day, old.minute_of_day) == (entry.game_day, entry.minute_of_day) for old in session.npc_schedule):
        raise ValueError("他那时已经有安排了，请先取消原来的。")


def require_due_npc_schedule(
    session: SessionState, *, schedule_id: str, npc_id: str, target_scene_id: str, origin_scene_id: str | None,
) -> NpcScheduleEntry:
    if session.status.value not in {"active", "paused"}:
        raise ValueError("开场之后才能安排行程。")
    entry = next((item for item in session.npc_schedule if item.schedule_id == schedule_id), None)
    if entry is None:
        raise LookupError("找不到本局这条人物日程。")
    if entry.status != "pending":
        raise ValueError("这段行程已经处理过了。")
    if entry.npc_id != npc_id or entry.target_scene_id != target_scene_id:
        raise ValueError("人物或目的地和原来的行程对不上。")
    if not npc_schedule_is_due(session, entry):
        raise ValueError("还没到时间。请先推进时间。")
    if any(old.schedule_id != schedule_id and old.npc_id == npc_id and old.status == "pending"
           and (old.game_day, old.minute_of_day) <= (entry.game_day, entry.minute_of_day) for old in session.npc_schedule):
        raise ValueError("他还有更早的行程没处理，请先处理或取消。")
    if origin_scene_id != entry.expected_origin_scene_id:
        raise ValueError("他现在不在出发地。请取消这段，或重新安排。")
    return entry
