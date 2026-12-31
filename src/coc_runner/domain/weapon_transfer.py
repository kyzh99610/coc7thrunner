from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
from typing import Literal

from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.character_creation import effective_investigator_skill_scores, untrained_weapon_value
from coc_runner.domain.combat import (
    CombatActorKind, CombatStatus, FightingManeuverEffect,
    resolve_investigator_firearm_skill_value,
    resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    CharacterMeleeWeaponProfile, CharacterWeaponProfile, ParticipantAttendanceStatus, ParticipantKind,
    SessionParticipant, SessionState, SessionStatus, SessionWeaponState,
)


WEAPON_TRANSFER = "keeper_supervised_weapon_transfer"
COMBAT_WEAPON_TRANSFER_REFERENCE = (
    "COC7th核心规则书v1.2.1 PDF p84-85（声明行动与战斗轮）；"
    "本次交接按主持人确认的整行动裁定，不是通用免费动作规则。"
)
WeaponKind = Literal["firearm", "melee"]


@dataclass(frozen=True, slots=True)
class WeaponTransferPlan:
    source: SessionParticipant
    destination: SessionParticipant
    weapon: CharacterWeaponProfile | CharacterMeleeWeaponProfile
    weapon_state: SessionWeaponState | None
    destination_skill_value: int
    combat_action_actor_id: str | None = None
    combat_round_number: int | None = None


def weapon_transfer_block_reason(session: SessionState) -> str | None:
    if session.status != SessionStatus.ACTIVE:
        return "请先开始或继续本局，再确认武器交接。"
    if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
        return "战斗中不能使用幕外武器交接；请使用战斗装备交接并消耗完整行动。"
    if session.chase_context is not None and session.chase_context.status in {
        ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        return "追逐中不能使用幕外武器交接；请先结束追逐。"
    return None


def recipient_weapon_skill(
    weapon: CharacterWeaponProfile | CharacterMeleeWeaponProfile,
    skills: Mapping[str, int],
) -> int:
    untrained = untrained_weapon_value(weapon.skill_name, skills)
    try:
        if isinstance(weapon, CharacterWeaponProfile):
            return resolve_investigator_firearm_skill_value(
                skill_name=weapon.skill_name, skills=skills,
                card_skill_value=untrained,
            )
        return resolve_investigator_melee_weapon_skill_value(
            skill_name=weapon.skill_name, skills=skills,
            card_skill_value=untrained or 0,
        )
    except ValueError as exc:
        raise ValueError(
            f"对方的人物卡上没有{weapon.skill_name}这项技能，请先补上。"
        ) from exc


def plan_weapon_transfer(
    session: SessionState, *, source_actor_id: str, destination_actor_id: str,
    weapon_kind: WeaponKind, weapon_id: str,
) -> WeaponTransferPlan:
    block_reason = weapon_transfer_block_reason(session)
    if block_reason:
        raise ValueError(block_reason)
    return _plan_weapon_transfer(
        session, source_actor_id=source_actor_id, destination_actor_id=destination_actor_id,
        weapon_kind=weapon_kind, weapon_id=weapon_id,
    )


def _plan_weapon_transfer(
    session: SessionState, *, source_actor_id: str, destination_actor_id: str,
    weapon_kind: WeaponKind, weapon_id: str,
) -> WeaponTransferPlan:
    participants = {p.actor_id: p for p in session.participants}
    source = participants.get(source_actor_id)
    destination = participants.get(destination_actor_id)
    if source is None or destination is None:
        raise ValueError("找不到武器交接双方的调查员。")
    if source.kind != ParticipantKind.HUMAN or destination.kind != ParticipantKind.HUMAN:
        raise ValueError("武器只能在调查员之间交接。")
    if source_actor_id == destination_actor_id:
        raise ValueError("不能把武器交给自己。")
    if investigator_scene(session, source_actor_id).scene_id != investigator_scene(session, destination_actor_id).scene_id:
        raise ValueError("当面交接武器要求双方在同一地点，请先汇合。")
    if weapon_kind not in {"firearm", "melee"}:
        raise ValueError("请选择枪械或近战武器。")
    field = "weapons" if weapon_kind == "firearm" else "melee_weapons"
    weapons = getattr(source.character, field)
    weapon = next((w for w in weapons if w.weapon_id == weapon_id), None)
    if weapon is None:
        raise ValueError("原持有者已不再持有这件武器，请刷新页面。")
    if len(getattr(destination.character, field)) >= 12:
        raise ValueError("对方这类武器已经拿满了，先整理一下人物卡。")
    if source_actor_id not in session.character_states or destination_actor_id not in session.character_states:
        raise ValueError("人物状态还没初始化，不能安全交接武器。")
    runtime = None
    if weapon_kind == "firearm":
        runtime = session.character_states[source_actor_id].weapon_states.get(weapon_id)
        if runtime is None or runtime.loaded_ammo > weapon.magazine_capacity:
            raise ValueError("弹药记录对不上，请检查存档。")
    return WeaponTransferPlan(
        source=source, destination=destination, weapon=weapon.model_copy(deep=True),
        weapon_state=runtime.model_copy(deep=True) if runtime is not None else None,
        destination_skill_value=recipient_weapon_skill(weapon, effective_investigator_skill_scores(
            attributes=destination.character.attributes, listed_skills=destination.character.skills,
            current_skills=session.character_states[destination_actor_id].skill_baseline,
        )),
    )


def plan_combat_weapon_transfer(
    session: SessionState, *, source_actor_id: str, destination_actor_id: str,
    weapon_kind: WeaponKind, weapon_id: str, combat_action_actor_id: str,
    reach_confirmed: bool, full_action_confirmed: bool,
) -> WeaponTransferPlan:
    """Validate a Keeper-adjudicated full action without moving or rolling anything."""
    combat = session.combat_context
    if session.status != SessionStatus.ACTIVE or combat is None or combat.status != CombatStatus.ACTIVE:
        raise ValueError("这条交接路径只用于进行中的战斗。")
    if session.chase_context is not None and session.chase_context.status in {
        ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        raise ValueError("请先结束追逐，不能通过武器交接跳过追逐动作。")
    if session.active_development_phase is not None:
        raise ValueError("请先完成幕间成长，再进行战斗交接。")
    if not reach_confirmed or not full_action_confirmed:
        raise ValueError("两个人要能碰到，还要用掉一个行动。")
    if combat_action_actor_id not in {source_actor_id, destination_actor_id}:
        raise ValueError("要由交出者递交或由接收者取用，不能消耗第三人的行动。")
    if (combat.current_actor_id != combat_action_actor_id
            or not 0 <= combat.current_turn_index < len(combat.turn_order)
            or combat.turn_order[combat.current_turn_index].actor_id != combat_action_actor_id
            or combat.turn_order[combat.current_turn_index].actor_kind != CombatActorKind.INVESTIGATOR):
        raise ValueError("战斗交接须等待行动的人自己的调查员行动位。")
    if combat.current_turn_action_recorded or combat.forfeited_action_counts.get(combat_action_actor_id, 0):
        raise ValueError("这一轮的行动已经用掉了，不能交接。")
    if any((combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
            combat.pending_investigator_npc_melee_attack,
            combat.pending_investigator_npc_fighting_maneuver)):
        raise ValueError("还有攻击没处理完，先处理它。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("还有伤害没算，算完再交接武器。")
    plan = _plan_weapon_transfer(
        session, source_actor_id=source_actor_id, destination_actor_id=destination_actor_id,
        weapon_kind=weapon_kind, weapon_id=weapon_id,
    )
    for actor_id in (source_actor_id, destination_actor_id):
        if (actor_id not in combat.participant_actor_ids
                or investigator_scene(session, actor_id).scene_id != session.current_scene.scene_id):
            raise ValueError("两个人都要在战斗里，才能交接。")
        attendance = session.participant_attendance.get(actor_id)
        if attendance is not None and attendance.status == ParticipantAttendanceStatus.ABSENT:
            raise ValueError("缺席调查员不能参加这次战斗武器交接。")
    # A conscious receiver may take an incapacitated companion's accessible weapon.
    for actor_id in {combat_action_actor_id, destination_actor_id}:
        state = session.character_states[actor_id]
        if (state.current_hit_points <= 0 or state.is_unconscious
                or state.is_dying or state.death_confirmed):
            raise ValueError("行动者与接收者要能够行动，不能替失能调查员递交武器。")
        if any(effect.effect == FightingManeuverEffect.RESTRAIN for effect in state.fighting_maneuver_effects):
            raise ValueError("行动者或接收者仍被束缚，请先由主持人处理。")
    if any(effect.effect == FightingManeuverEffect.DISARM
           for effect in session.character_states[source_actor_id].fighting_maneuver_effects):
        raise ValueError("这把武器刚被打落，请主持人先决定它在哪。")
    return WeaponTransferPlan(
        source=plan.source, destination=plan.destination, weapon=plan.weapon,
        weapon_state=plan.weapon_state, destination_skill_value=plan.destination_skill_value,
        combat_action_actor_id=combat_action_actor_id, combat_round_number=combat.round_number,
    )
