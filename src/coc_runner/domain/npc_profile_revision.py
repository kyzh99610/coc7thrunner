from __future__ import annotations

from pydantic import ConfigDict, Field, StrictBool

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.models import KeeperLiveControlRequest, SessionState
from coc_runner.domain.npc_combat_profile import NpcCombatPreparation
from coc_runner.domain.npc_health import npc_health_status


NPC_PROFILE_REVISION = "keeper_npc_combat_profile_revision"


class KeeperNpcProfileRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    combat_profile: NpcCombatPreparation
    initial_hit_points: int | None = Field(default=None, ge=0, le=99)
    reason: str = Field(min_length=5, max_length=300)
    profile_confirmed: StrictBool
    resources_confirmed: StrictBool


def profile_revision_blocker(session: SessionState) -> str | None:
    if session.status not in {"planned", "active", "paused"}:
        return "已结束的会话不能修改 NPC 战斗资料。"
    if (session.combat_context and session.combat_context.status == "active"
            or session.chase_context and session.chase_context.status in {"setup", "active", "awaiting_keeper_resolution"}):
        return "请先结算并结束战斗或追逐，再修改战斗资料；不会更换正在使用的判定数值。"
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        return "仍有待结算伤害，请先处理，不能跨过未确定的后果。"
    return None


def plan_npc_profile_revision(
    session: SessionState, npc_id: str, request: KeeperNpcProfileRequest,
) -> NpcRuntimeState:
    """Update a definition without refilling or replacing its saved resources."""
    blocker = profile_revision_blocker(session)
    if blocker:
        raise ValueError(blocker)
    if not request.profile_confirmed or not request.resources_confirmed:
        raise ValueError("请单独确认人物资料与资源保留方式；不会自动补数值或重置伤势。")
    npc = next((item for item in session.scenario.npcs if item.npc_id == npc_id), None)
    saved = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc is None or saved is None or saved.npc_id != npc_id:
        raise ValueError("原 NPC 或已保存的运行状态缺失；不能猜测重建。")
    old, new = npc.combat_profile, request.combat_profile
    if old == new:
        raise ValueError("资料没有变化，无需重复保存；本页不会重置资源。")
    updated = saved.model_copy(deep=True)
    if old is None:
        if (saved.combat_capable or saved.max_hit_points is not None
                or saved.current_hit_points is not None or saved.combat_status is not None
                or saved.fighting_maneuver_effects):
            raise ValueError("人物已有伤势或战斗状态却缺少原资料；不能作为新人物回满生命值。")
        updated.combat_capable = True
        updated.max_hit_points = new.max_hit_points
        hp = new.max_hit_points if request.initial_hit_points is None else request.initial_hit_points
        if hp > new.max_hit_points:
            raise ValueError("首次登记的当前生命值不能超过核对后的上限。")
        updated.current_hit_points = hp
        updated.combat_status = npc_health_status(hp, new.max_hit_points)
    else:
        if request.initial_hit_points is not None:
            raise ValueError("人物已有生命值记录，不能再次初始化；请使用 NPC 生命值裁定。")
        hp = saved.current_hit_points
        if (not saved.combat_capable or saved.max_hit_points != old.max_hit_points or hp is None
                or not 0 <= hp <= old.max_hit_points
                or saved.combat_status != npc_health_status(hp, old.max_hit_points)):
            raise ValueError("原生命值记录缺失或矛盾；不能从初始资料猜测恢复。")
        if hp > new.max_hit_points:
            raise ValueError("新生命值上限低于当前生命值。请先核对并使用 NPC 生命值裁定，不会自动扣血。")
        updated.max_hit_points = new.max_hit_points
        updated.combat_status = npc_health_status(hp, new.max_hit_points)
    old_gun = old.firearm_profile if old else None
    new_gun = new.firearm_profile
    if old_gun is not None:
        if new_gun is None or old_gun.weapon_id != new_gun.weapon_id:
            raise ValueError("不能通过修改资料移除或替换既有枪械，避免丢弃弹药与故障记录。")
        if (new_gun.starting_loaded_ammo != old_gun.starting_loaded_ammo
                or new_gun.starting_reserve_ammo != old_gun.starting_reserve_ammo):
            raise ValueError("既有枪械的初始弹药配置不可在这里改写；当前弹药不会按初始值重发。")
        if (saved.firearm_loaded_ammo is None or saved.firearm_reserve_ammo is None
                or saved.firearm_loaded_ammo > old_gun.magazine_capacity):
            raise ValueError("原弹药记录缺失或矛盾，不能猜测补满。")
        if saved.firearm_loaded_ammo > new_gun.magazine_capacity:
            raise ValueError("新装弹容量低于当前装填量；本页不会自动丢弃弹药。")
    else:
        if (saved.firearm_loaded_ammo is not None or saved.firearm_reserve_ammo is not None
                or saved.firearm_malfunctioned or saved.firearm_repair_actions_remaining is not None
                or saved.firearm_aimed_target_actor_id is not None):
            raise ValueError("人物缺少原枪械资料却已有弹药或故障记录，不能重新初始化。")
        if new_gun is not None:
            updated.firearm_loaded_ammo = new_gun.starting_loaded_ammo
            updated.firearm_reserve_ammo = new_gun.starting_reserve_ammo
    return updated
