from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
from typing import Literal

from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.character_creation import effective_investigator_skill_scores
from coc_runner.domain.combat import (
    CombatStatus,
    resolve_investigator_firearm_skill_value,
    resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    CharacterMeleeWeaponProfile, CharacterWeaponProfile, ParticipantKind,
    SessionParticipant, SessionState, SessionStatus, SessionWeaponState,
)


WEAPON_TRANSFER = "keeper_supervised_weapon_transfer"
WeaponKind = Literal["firearm", "melee"]


@dataclass(frozen=True, slots=True)
class WeaponTransferPlan:
    source: SessionParticipant
    destination: SessionParticipant
    weapon: CharacterWeaponProfile | CharacterMeleeWeaponProfile
    weapon_state: SessionWeaponState | None
    destination_skill_value: int


def weapon_transfer_block_reason(session: SessionState) -> str | None:
    if session.status != SessionStatus.ACTIVE:
        return "请先开始或继续本局，再确认武器交接。"
    if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
        return "战斗中不能使用幕外武器交接；请先结束战斗，不能绕过行动消耗。"
    if session.chase_context is not None and session.chase_context.status in {
        ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        return "追逐中不能使用幕外武器交接；请先结束追逐。"
    return None


def recipient_weapon_skill(
    weapon: CharacterWeaponProfile | CharacterMeleeWeaponProfile,
    skills: Mapping[str, int],
) -> int:
    try:
        if isinstance(weapon, CharacterWeaponProfile):
            return resolve_investigator_firearm_skill_value(
                skill_name=weapon.skill_name, skills=skills,
                card_skill_value=None,
            )
        return resolve_investigator_melee_weapon_skill_value(
            skill_name=weapon.skill_name, skills=skills,
            card_skill_value=0,
        )
    except ValueError as exc:
        raise ValueError(
            f"请先在接收者人物卡确认{weapon.skill_name}技能；不能继承原持有者的技能值。"
        ) from exc


def plan_weapon_transfer(
    session: SessionState, *, source_actor_id: str, destination_actor_id: str,
    weapon_kind: WeaponKind, weapon_id: str,
) -> WeaponTransferPlan:
    block_reason = weapon_transfer_block_reason(session)
    if block_reason:
        raise ValueError(block_reason)
    participants = {p.actor_id: p for p in session.participants}
    source = participants.get(source_actor_id)
    destination = participants.get(destination_actor_id)
    if source is None or destination is None:
        raise ValueError("找不到武器交接双方的调查员。")
    if source.kind != ParticipantKind.HUMAN or destination.kind != ParticipantKind.HUMAN:
        raise ValueError("武器交接双方必须是真人调查员。")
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
        raise ValueError("接收者该类武器栏已满，请先整理人物卡。")
    if source_actor_id not in session.character_states or destination_actor_id not in session.character_states:
        raise ValueError("人物状态尚未初始化，不能安全交接武器。")
    runtime = None
    if weapon_kind == "firearm":
        runtime = session.character_states[source_actor_id].weapon_states.get(weapon_id)
        if runtime is None or runtime.loaded_ammo > weapon.magazine_capacity:
            raise ValueError("枪械弹药记录缺失或不一致，不能自动补弹后交接。")
    return WeaponTransferPlan(
        source=source, destination=destination, weapon=weapon.model_copy(deep=True),
        weapon_state=runtime.model_copy(deep=True) if runtime is not None else None,
        destination_skill_value=recipient_weapon_skill(weapon, effective_investigator_skill_scores(
            attributes=destination.character.attributes, listed_skills=destination.character.skills,
            current_skills=session.character_states[destination_actor_id].skill_baseline,
        )),
    )
