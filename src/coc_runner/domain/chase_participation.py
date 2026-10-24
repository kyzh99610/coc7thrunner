from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.chase import ChaseRulesProfile, ChaseStatus
from coc_runner.domain.combat import FightingManeuverEffect
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_activity import require_active_investigator_action
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import (
    ChaseContext, KeeperChaseParticipantExitRequest, ParticipantKind, SessionState, SessionStatus,
)


def active_chase_actor_ids(chase: ChaseContext) -> set[str]:
    return {entry.actor_id for entry in chase.pursuers} - set(chase.withdrawn_actor_ids)


def validate_chase_investigator(session: SessionState, actor_id: str) -> None:
    actor = next((p for p in session.participants if p.actor_id == actor_id), None)
    if actor is None or actor.kind != ParticipantKind.HUMAN:
        raise ValueError("追逐参与者必须是真人调查员。")
    if actor_id not in present_investigators_at_scene(session, session.current_scene.scene_id):
        raise ValueError("调查员不在当前地点或已经离席，请由 Keeper 确认退出；不会替玩家行动。")
    state = session.character_states[actor_id]
    if state.current_hit_points == 0 or state.is_unconscious or state.is_dying or state.death_confirmed:
        raise ValueError("调查员已经失去行动能力，请先处理伤势或由 Keeper 确认退出追逐。")
    require_active_investigator_action(session, actor_id)
    if state.pending_damage_context is not None:
        raise ValueError("请先结算调查员待处理的伤害，再继续追逐。")
    if any(effect.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
           for effect in state.fighting_maneuver_effects):
        raise ValueError("请先处理束缚或倒地状态，再继续追逐。")


@dataclass(frozen=True, slots=True)
class ChaseExitPlan:
    stop_chase: bool
    complete_setup: bool
    complete_round: bool
    advance_turn: bool


def plan_chase_participant_exit(
    session: SessionState, request: KeeperChaseParticipantExitRequest,
) -> ChaseExitPlan:
    chase = session.chase_context
    if session.status != SessionStatus.ACTIVE or chase is None or chase.status not in {ChaseStatus.SETUP, ChaseStatus.ACTIVE}:
        raise ValueError("个人退出只用于准备中或进行中的追逐；已有结局候选时请先裁定。")
    if chase.chase_id != request.chase_id:
        raise ConflictError("这份表单属于另一场追逐，请刷新后核对。")
    if not request.exit_confirmed:
        raise ValueError("请先核对玩家意愿、出席或失能状态与退出后果，并明确确认。")
    if request.actor_id in chase.withdrawn_actor_ids:
        raise ConflictError("这名调查员已退出本场追逐，不能重复退出。")
    remaining = active_chase_actor_ids(chase)
    if request.actor_id not in remaining:
        raise ValueError("所选调查员不是本场追逐参与者。")
    if chase.pending_investigator_npc_melee_attack or chase.pending_investigator_npc_firearm_attack:
        raise ConflictError("请先完成当前追逐攻击的回应，不能通过退出跳过待结算攻击。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("请先结算待处理伤害，再确认个人退出追逐。")
    remaining.remove(request.actor_id)
    positioned = chase.rules_profile == ChaseRulesProfile.POSITIONED_COC7
    stop = not remaining or (positioned and chase.status == ChaseStatus.ACTIVE
                            and not any(entry.qualified and entry.actor_id in remaining for entry in chase.pursuers))
    return ChaseExitPlan(
        stop_chase=stop,
        complete_setup=not stop and chase.status == ChaseStatus.SETUP
        and all(entry.speed_check_roll is not None for entry in chase.pursuers if entry.actor_id in remaining),
        complete_round=not stop and not positioned and remaining.issubset(chase.acted_actor_ids),
        advance_turn=not stop and positioned and chase.status == ChaseStatus.ACTIVE
        and chase.current_turn_actor_id == request.actor_id,
    )
