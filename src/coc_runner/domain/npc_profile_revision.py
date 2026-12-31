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
    initial_hit_points: int | None = Field(default=None, ge=0, le=999)
    reason: str = Field(min_length=1, max_length=300)
    profile_confirmed: StrictBool
    resources_confirmed: StrictBool


def profile_revision_blocker(session: SessionState) -> str | None:
    if session.status not in {"planned", "active", "paused"}:
        return "已结束的团不能修改人物战斗资料。"
    if (session.combat_context and session.combat_context.status == "active"
            or session.chase_context and session.chase_context.status in {"setup", "active", "awaiting_keeper_resolution"}):
        return "战斗或追逐结束之后，才能改战斗资料。"
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        return "还有伤害没算，先算完再改。"
    return None


def plan_npc_profile_revision(
    session: SessionState, npc_id: str, request: KeeperNpcProfileRequest,
) -> NpcRuntimeState:
    """Update a definition without refilling or replacing its saved resources."""
    blocker = profile_revision_blocker(session)
    if blocker:
        raise ValueError(blocker)
    if not request.profile_confirmed or not request.resources_confirmed:
        raise ValueError("没有保存，请再确认一次。")
    npc = next((item for item in session.scenario.npcs if item.npc_id == npc_id), None)
    saved = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc is None or saved is None or saved.npc_id != npc_id:
        raise ValueError("没有找到这个人物。")
    old, new = npc.combat_profile, request.combat_profile
    if old == new:
        raise ValueError("什么都没有改。")
    updated = saved.model_copy(deep=True)
    if old is None:
        if (saved.combat_capable or saved.max_hit_points is not None
                or saved.current_hit_points is not None or saved.combat_status is not None
                or saved.fighting_maneuver_effects):
            raise ValueError("他已经受过伤，但没有战斗资料，请先处理伤势。")
        updated.combat_capable = True
        updated.max_hit_points = new.max_hit_points
        hp = new.max_hit_points if request.initial_hit_points is None else request.initial_hit_points
        if hp > new.max_hit_points:
            raise ValueError("生命值超过上限了，请检查。")
        updated.current_hit_points = hp
        updated.combat_status = npc_health_status(hp, new.max_hit_points)
    else:
        if request.initial_hit_points is not None:
            raise ValueError("他已经有生命值了，请用“改生命值”。")
        hp = saved.current_hit_points
        if (not saved.combat_capable or saved.max_hit_points != old.max_hit_points or hp is None
                or not 0 <= hp <= old.max_hit_points
                or saved.combat_status != npc_health_status(hp, old.max_hit_points)):
            raise ValueError("生命值记录对不上，请检查存档。")
        if hp > new.max_hit_points:
            raise ValueError("新上限比现在的生命值低，请先改生命值。")
        updated.max_hit_points = new.max_hit_points
        updated.combat_status = npc_health_status(hp, new.max_hit_points)
    old_gun = old.firearm_profile if old else None
    new_gun = new.firearm_profile
    if old_gun is not None:
        if new_gun is None or old_gun.weapon_id != new_gun.weapon_id:
            raise ValueError("已有的枪不能在这里删掉或换掉。")
        if (new_gun.starting_loaded_ammo != old_gun.starting_loaded_ammo
                or new_gun.starting_reserve_ammo != old_gun.starting_reserve_ammo):
            raise ValueError("已有的枪不能在这里改弹药。")
        if (saved.firearm_loaded_ammo is None or saved.firearm_reserve_ammo is None
                or saved.firearm_loaded_ammo > old_gun.magazine_capacity):
            raise ValueError("弹药记录对不上，请检查存档。")
        if saved.firearm_loaded_ammo > new_gun.magazine_capacity:
            raise ValueError("新的弹仓比现在装的子弹还少，请检查。")
    else:
        if (saved.firearm_loaded_ammo is not None or saved.firearm_reserve_ammo is not None
                or saved.firearm_malfunctioned or saved.firearm_repair_actions_remaining is not None
                or saved.firearm_aimed_target_actor_id is not None):
            raise ValueError("枪的记录对不上，请检查存档。")
        if new_gun is not None:
            updated.firearm_loaded_ammo = new_gun.starting_loaded_ammo
            updated.firearm_reserve_ammo = new_gun.starting_reserve_ammo
    return updated
