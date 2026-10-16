from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.combat import NpcCombatStatus


NPC_HEALTH_RULING = "keeper_npc_health_ruling"
NpcHealthRulingKind = Literal["treatment", "rest", "injury", "correction"]
KIND_LABELS = {"treatment": "治疗结果", "rest": "休养结果", "injury": "额外伤害", "correction": "人工修正"}
STATUS_LABELS = {"ready": "仍可战斗", "wounded": "已受伤", "defeated": "失去战斗能力"}
RULE_REFERENCE = "Keeper 人工裁定；house_rules.md §3、§8.3。不是自动急救、医学或恢复检定。"


class NpcHealthRulingRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str = Field(default_factory=lambda: f"npc-health-{uuid4().hex}")
    npc_id: str = Field(min_length=1)
    npc_name: str = Field(min_length=1, max_length=80)
    operator_id: str = Field(min_length=1, max_length=80)
    kind: NpcHealthRulingKind
    hp_before: int = Field(ge=0, le=99)
    hp_after: int = Field(ge=0, le=99)
    max_hit_points: int = Field(ge=1, le=99)
    status_before: NpcCombatStatus
    status_after: NpcCombatStatus
    reason: str = Field(min_length=5, max_length=300)
    survival_confirmed: bool
    recorded_at: datetime

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        return " ".join(value.split()) if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_recorded_transition(self) -> NpcHealthRulingRecord:
        if (self.hp_before > self.max_hit_points or self.hp_after > self.max_hit_points
                or self.hp_before == self.hp_after
                or self.status_before != npc_health_status(self.hp_before, self.max_hit_points)
                or self.status_after != npc_health_status(self.hp_after, self.max_hit_points)
                or self.hp_before == 0 and self.hp_after > 0 and not self.survival_confirmed):
            raise ValueError("NPC health ruling record is inconsistent")
        return self


def npc_health_status(hit_points: int, maximum: int) -> NpcCombatStatus:
    return (NpcCombatStatus.DEFEATED if hit_points == 0 else
            NpcCombatStatus.WOUNDED if hit_points < maximum else NpcCombatStatus.READY)


@dataclass(frozen=True)
class NpcHealthRulingPlan:
    runtime: NpcRuntimeState
    hp_before: int
    status_before: NpcCombatStatus


def plan_npc_health_ruling(
    runtime: NpcRuntimeState, *, maximum: int, hit_points: int,
    kind: NpcHealthRulingKind, ruling_confirmed: bool, survival_confirmed: bool,
) -> NpcHealthRulingPlan:
    """Record an explicit human ruling, without guessing treatment or death."""
    if not ruling_confirmed:
        raise ValueError("NPC 生命值变化必须由 Keeper 明确确认。")
    previous = runtime.current_hit_points
    if (not runtime.combat_capable or runtime.max_hit_points != maximum or previous is None
            or not 0 <= previous <= maximum or runtime.combat_status != npc_health_status(previous, maximum)):
        raise ValueError("NPC 原始生命值记录缺失或矛盾，不能按默认值补全。")
    if not 0 <= hit_points <= maximum:
        raise ValueError("生命值必须在 0 与已登记上限之间；不会修改人物上限。")
    if hit_points == previous:
        raise ValueError("生命值没有变化，不需要重复裁定；说明请使用正式叙事。")
    if kind not in KIND_LABELS:
        raise ValueError("请选择有效的生命值裁定类型。")
    if ((kind in {"treatment", "rest"} and hit_points < previous)
            or (kind == "injury" and hit_points > previous)):
        raise ValueError("裁定类型与数值变化方向不一致；如需修正记录，请明确选择人工修正。")
    if previous == 0 and hit_points > 0 and not survival_confirmed:
        raise ValueError("零生命值恢复须另行确认人物仍存活，并已处理恢复行动能力所需条件。")
    updated = runtime.model_copy(deep=True)
    updated.current_hit_points = hit_points
    updated.combat_status = npc_health_status(hit_points, maximum)
    if hit_points == 0:
        updated.firearm_aimed_target_actor_id = None
    return NpcHealthRulingPlan(updated, previous, runtime.combat_status)
