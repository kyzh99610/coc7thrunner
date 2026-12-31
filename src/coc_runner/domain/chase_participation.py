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
        raise ValueError("参加追逐的要是玩家的调查员。")
    if actor_id not in present_investigators_at_scene(session, session.current_scene.scene_id):
        raise ValueError("他不在这里，请主持人让他退出追逐。")
    state = session.character_states[actor_id]
    if state.current_hit_points == 0 or state.is_unconscious or state.is_dying or state.death_confirmed:
        raise ValueError("调查员已经失去行动能力，请先处理伤势或由主持人确认退出追逐。")
    require_active_investigator_action(session, actor_id)
    if state.pending_damage_context is not None:
        raise ValueError("还有伤害没算，算完再继续追逐。")
    if any(effect.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
           for effect in state.fighting_maneuver_effects):
        raise ValueError("他被抓住或倒在地上，先处理。")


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
        raise ValueError("追逐已经要出结果了，先决定结果。")
    if chase.chase_id != request.chase_id:
        raise ConflictError("这是上一场追逐的页面，请刷新。")
    if not request.exit_confirmed:
        raise ValueError("没有保存，请再确认一次。")
    if request.actor_id in chase.withdrawn_actor_ids:
        raise ConflictError("这名调查员已退出本场追逐，不能重复退出。")
    remaining = active_chase_actor_ids(chase)
    if request.actor_id not in remaining:
        raise ValueError("他不在这场追逐里。")
    if chase.pending_investigator_npc_melee_attack or chase.pending_investigator_npc_firearm_attack:
        raise ConflictError("先处理完这次攻击，再退出追逐。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("还有伤害没算，算完再退出追逐。")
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
