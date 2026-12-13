from __future__ import annotations

from typing import TYPE_CHECKING, Literal, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.canonical_state import NpcRuntimeState, WorldTimeState
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.check_difficulty import CheckDifficulty, meets_difficulty
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.dice import D100Roll, InvestigationRule, evaluate_d100_roll
from coc_runner.domain.npc_conversation import NpcConversationKind, NpcConversationRecord, NpcConversationStatus

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


MAX_NPC_INVESTIGATIONS = 128


class NpcInvestigationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    npc_id: str = Field(min_length=1, max_length=160)
    assignment: str = Field(min_length=1, max_length=600)
    skill: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=99, strict=True)
    difficulty: CheckDifficulty
    dice_modifier: int = Field(default=0, ge=-2, le=2, strict=True)
    duration_minutes: int = Field(ge=1, le=1440, strict=True)
    clue_id: str | None = Field(default=None, min_length=1, max_length=160)


class NpcInvestigationPlan(NpcInvestigationSpec):
    """Private module preparation, not a registered or timed task."""

    plan_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$")
    scene_id: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=120)
    requires_witnessed_promise: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)


def validate_promise_assignment(
    session: SessionState, plan_id: str, *, npc_id: str, kind: NpcConversationKind, witnesses: list[str],
) -> None:
    plan = next((plan for plan in session.scenario.npc_investigation_plans if plan.plan_id == plan_id), None)
    if not plan or not plan.requires_witnessed_promise or plan.npc_id != npc_id:
        raise ValueError("请选择这位 NPC 在本场需要当面约定的查访方案。")
    if kind != NpcConversationKind.PROMISE or not witnesses:
        raise ValueError("请将本人答复记为约定，并确认有调查员在场听到；证言或私档不能授权查访。")
    if any(record.investigation_plan_id == plan_id for record in session.npc_conversations):
        raise ValueError("本次查访已有约定，请在原记录下跟进，不要重复登记。")


def investigation_promise_blocker(plan: NpcInvestigationPlan, record: NpcConversationRecord | None) -> str | None:
    if not plan.requires_witnessed_promise:
        return None
    if record is None or record.investigation_plan_id != plan.plan_id or record.npc_id != plan.npc_id:
        return "等待 NPC 当面答应这项查访"
    if record.status != NpcConversationStatus.OPEN:
        return "原约定已结束或已履行，请先核对当事人意愿并跟进原约定"
    return None


def require_investigation_promise(session: SessionState, plan_id: str | None) -> None:
    if plan_id is None:
        return
    plan = next((p for p in session.scenario.npc_investigation_plans if p.plan_id == plan_id), None)
    if plan is None:
        raise ValueError("找不到这次查访的原方案。")
    record = next((r for r in session.npc_conversations if r.investigation_plan_id == plan_id), None)
    if blocker := investigation_promise_blocker(plan, record):
        raise ValueError(blocker + "。")


def check_independent_investigation(
    plans: list[NpcInvestigationPlan], spec: NpcInvestigationSpec, scene_id: str,
) -> None:
    """An improvised task must not silently replace a reserved clue search."""
    for plan in plans:
        if not plan.requires_witnessed_promise or plan.npc_id != spec.npc_id or plan.scene_id != scene_id:
            continue
        if ((plan.clue_id is not None and spec.clue_id == plan.clue_id)
                or "".join(spec.assignment.split()) == "".join(plan.assignment.split())):
            raise ValueError("该人物在此地的这项查访或指定线索已有当面约定要求，请按原方案登记。")


def validate_npc_investigation_plans(
    plans: list[NpcInvestigationPlan], *, npc_ids: set[str], scene_clue_ids: dict[str, set[str]],
) -> None:
    if len({plan.plan_id for plan in plans}) != len(plans):
        raise ValueError("NPC 查访方案编号不能重复。")
    for plan in plans:
        if plan.npc_id not in npc_ids or plan.scene_id not in scene_clue_ids:
            raise ValueError("NPC 查访方案须引用本剧本已登记的人物和场景。")
        if plan.clue_id is not None and plan.clue_id not in scene_clue_ids[plan.scene_id]:
            raise ValueError("NPC 查访方案关联的线索须在该场景已有查访路径。")


class NpcInvestigation(NpcInvestigationSpec):
    investigation_rule: InvestigationRule = Field(
        default=InvestigationRule.STANDARD, exclude_if=lambda value: value == InvestigationRule.STANDARD,
    )
    task_id: str = Field(default_factory=lambda: f"npc-search-{uuid4().hex}", pattern=r"^npc-search-[0-9a-f]{32}$")
    scene_id: str = Field(min_length=1, max_length=160)
    start_elapsed: int = Field(ge=0, strict=True)
    due_day: int = Field(ge=1, strict=True)
    due_minute: int = Field(ge=0, le=1439, strict=True)
    status: Literal["pending", "rolled", "reported", "cancelled", "withheld"] = "pending"
    roll: D100Roll | None = None
    resolution_event_id: str | None = Field(default=None, min_length=1, max_length=160)
    report_event_id: str | None = Field(default=None, min_length=1, max_length=160)
    source_plan_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$", exclude_if=lambda value: value is None)
    withheld_event_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def consistent_result(self) -> Self:
        if ((self.roll is not None) != (self.status in {"rolled", "reported", "withheld"})
                or (self.resolution_event_id is not None) != (self.status != "pending")
                or (self.report_event_id is not None) != (self.status == "reported")
                or (self.withheld_event_id is not None) != (self.status == "withheld")):
            raise ValueError("NPC 调查的状态与回执不一致。")
        if self.roll and (self.roll.target != self.skill_value
                          or self.roll.bonus_dice != max(0, self.dice_modifier)
                          or self.roll.penalty_dice != max(0, -self.dice_modifier)
                          or self.roll.outcome != evaluate_d100_roll(
                              self.roll.total, self.skill_value, rule=self.investigation_rule)):
            raise ValueError("NPC 调查的骰点与已登记的检定不一致。")
        return self

    @property
    def succeeded(self) -> bool:
        return self.roll is not None and meets_difficulty(self.roll.outcome, self.difficulty)


def npc_investigation_is_due(clock: WorldTimeState | None, task: NpcInvestigation) -> bool:
    return bool(task.status == "pending" and clock and clock.clock_configured
                and clock.elapsed_minutes_total >= task.start_elapsed + task.duration_minutes)


def available_npc_for_investigation(session: SessionState, npc_id: str) -> NpcRuntimeState:
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or not any(npc.npc_id == npc_id for npc in session.scenario.npcs):
        raise LookupError("找不到本局已登记的 NPC。")
    if session.companion_care and (condition := session.companion_care.conditions.get(npc_id)):
        clock = session.canonical_state.world_time_state
        if not clock.clock_configured or condition.unavailable(clock.elapsed_minutes_total):
            raise ValueError("同伴正在休息或等待主持人裁定伤势，暂不能查访或回报。")
    combat, chase = session.combat_context, session.chase_context
    if (runtime.combat_status is not None and runtime.combat_status.value == "defeated"
            or combat is not None and combat.status == CombatStatus.ACTIVE
            and (npc_id in combat.selected_npc_ids or any(entry.actor_id == npc_id for entry in combat.turn_order))
            or chase is not None and chase.quarry_id == npc_id
            and chase.status in {ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION}):
        raise ValueError("此 NPC 正在冲突中或已失去行动能力，不能进行调查或回报。")
    return runtime
