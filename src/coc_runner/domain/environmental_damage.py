from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.models import (
    KeeperLiveControlRequest, ParticipantAttendanceStatus, ParticipantKind, SessionParticipant, SessionState, SessionStatus,
)


ENVIRONMENTAL_DAMAGE = "keeper_environmental_damage"
RULE_REFERENCE = "COC7th核心规则书v1.2.1.pdf PDF 102–103 / 6.6；house_rules.md 8.3、11.3"
_FORMULA = re.compile(r"(?:(?P<count>[1-9][0-9]?)d(?P<sides>[1-9][0-9]{0,2})|(?P<fixed>[0-9]{1,3}))(?P<modifier>[+-][0-9]{1,2})?")


def damage_range(expression: str) -> tuple[int, int]:
    match = _FORMULA.fullmatch(expression)
    if match is None:
        raise ValueError("伤害公式只支持固定值或有界骰式，例如 2、1d3、2d6+1；不含伤害加值 DB。")
    modifier = int(match["modifier"] or 0)
    if match["fixed"] is not None:
        low = high = int(match["fixed"]) + modifier
    else:
        count, sides = int(match["count"]), int(match["sides"])
        if count > 20 or not 2 <= sides <= 100:
            raise ValueError("伤害骰最多 20 颗，每颗 2–100 面。")
        low, high = count + modifier, count * sides + modifier
    if high > 2000:
        raise ValueError("本次伤害公式的最大值不能超过 2000。")
    return max(0, low), max(0, high)


class KeeperEnvironmentalDamageRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    target_actor_id: str = Field(min_length=1, max_length=80)
    source_player_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    damage_label: str = Field(min_length=1, max_length=120)
    damage_expression: str = Field(min_length=1, max_length=40)
    armor_mode: Literal["apply", "ignore"]
    dice_source: Literal["server", "table"] = "server"
    damage_total: int | None = Field(default=None, ge=0, le=2000, strict=True)
    reason: str = Field(min_length=5, max_length=300)
    damage_confirmed: bool = Field(strict=True)

    @field_validator("damage_expression", mode="before")
    @classmethod
    def normalize_expression(cls, value: object) -> object:
        return value.strip().lower().replace(" ", "") if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_damage(self) -> "KeeperEnvironmentalDamageRequest":
        low, high = damage_range(self.damage_expression)
        if not self.damage_confirmed:
            raise ValueError("请确认实际环境事故、伤害公式与护甲处理；不会根据失败检定自动受伤。")
        if self.dice_source == "server" and self.damage_total is not None:
            raise ValueError("系统掷骰时请留空桌面伤害出目。")
        if self.dice_source == "table" and (self.damage_total is None or not low <= self.damage_total <= high):
            raise ValueError("桌面伤害出目必须落在所选公式的范围内。")
        return self


@dataclass(frozen=True)
class EnvironmentalDamagePlan:
    target: SessionParticipant
    armor_value: int
    minimum: int
    maximum: int


def plan_environmental_damage(session: SessionState, request: KeeperEnvironmentalDamageRequest) -> EnvironmentalDamagePlan:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or session.active_development_phase is not None:
        raise ValueError("只能在进行中或暂停的案件内结算环境事故；幕间成长时不能使用。")
    target = next((p for p in session.participants if p.actor_id == request.target_actor_id), None)
    if target is None or target.kind != ParticipantKind.HUMAN or target.actor_id not in session.character_states:
        raise ValueError("请选择本局有当前人物卡的真人调查员。")
    state = session.character_states[target.actor_id]
    attendance = session.participant_attendance.get(target.actor_id)
    if state.death_confirmed or state.current_hit_points == 0 or attendance and attendance.status == ParticipantAttendanceStatus.ABSENT:
        raise ValueError("调查员已离席、HP 为零或已确认死亡；请先核对伤势，不能在此追加事故伤害。")
    combat = session.combat_context
    target_pending_hit = any(s.pending_damage_context and target.actor_id in {
        s.pending_damage_context.source_actor_id, s.pending_damage_context.target_actor_id,
    } for s in session.character_states.values())
    in_combat = combat and combat.status == "active" and target.actor_id in combat.participant_actor_ids
    if target_pending_hit or in_combat and any((
        combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
        combat.pending_investigator_npc_melee_attack, combat.pending_investigator_npc_fighting_maneuver,
    )):
        raise ValueError("请先处理已有攻击／伤害待办；环境伤害不能替代武器命中或防御结算。")
    low, high = damage_range(request.damage_expression)
    return EnvironmentalDamagePlan(target, target.character.armor_value if request.armor_mode == "apply" else 0, low, high)


def environmental_damage_source_ids(session: SessionState) -> frozenset[str]:
    return frozenset(str(source) for event in session.timeline
        if event.is_authoritative and event.actor_id == session.keeper_id and event.actor_type == "keeper"
        and event.event_type == "manual_action" and event.structured_payload.get("control_type") == ENVIRONMENTAL_DAMAGE
        and (source := event.structured_payload.get("source_player_action_id")))
