from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator


@dataclass(frozen=True)
class NpcRelocationPlan:
    runtime: NpcRuntimeState
    origin_scene_id: str | None
    departure_witnesses: tuple[str, ...]
    arrival_witnesses: tuple[str, ...]


def require_local_npc_state_update(runtime: NpcRuntimeState, current_scene_id: str) -> None:
    """Presence controls are not an implicit relocation command."""
    if runtime.present_in_scene and runtime.active_scene_id not in {None, current_scene_id}:
        raise ValueError("NPC 已在另一地点；请先切换主持视角。只改态度请使用态度调整，移动请使用安排 NPC 去向。")


def relocation_witnesses(
    session: SessionState, runtime: NpcRuntimeState, scene_id: str | None,
) -> tuple[str, ...]:
    if scene_id is None:
        return ()
    return tuple(actor for actor in present_investigators_at_scene(session, scene_id)
                 if is_npc_known_to_investigator(runtime, actor))


def plan_npc_relocation(
    session: SessionState,
    *,
    npc_id: str,
    target_scene_id: str,
    departure_note: str | None = None,
    arrival_note: str | None = None,
) -> NpcRelocationPlan:
    """Place an NPC independently, without changing knowledge or physical condition."""
    if session.status == SessionStatus.COMPLETED:
        raise ValueError("已结束的会话不能调度 NPC。")
    if session.status == SessionStatus.PLANNED and (departure_note or arrival_note):
        raise ValueError("尚未开场，只能调整幕后位置；开场后再记录目击说明。")
    if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
        raise ValueError("战斗尚未结束，请先完成战斗裁定，不能用地点调度脱离战斗。")
    if session.chase_context is not None and session.chase_context.status in {
        ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        raise ValueError("追逐尚未结束，请先完成追逐裁定，不能用地点调度改变追逐位置。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("尚有伤害待结算，请先完成裁定再调度 NPC。")
    scene_ids = {scene.scene_id for scene in session.scenario.scenes}
    if target_scene_id not in scene_ids:
        raise ValueError("NPC 目的地必须是本局已登记地点。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc_id not in {npc.npc_id for npc in session.scenario.npcs} or runtime is None:
        raise LookupError("所选 NPC 不存在，请刷新后重选。")
    origin = (runtime.active_scene_id or session.current_scene.scene_id) if runtime.present_in_scene else None
    if origin is not None and origin not in scene_ids:
        raise ValueError("NPC 原地点无效，请先检查存档，不能猜测其出发位置。")
    if origin == target_scene_id:
        raise ValueError("NPC 已在所选地点，无需重复调度。")

    departure = relocation_witnesses(session, runtime, origin)
    arrival = relocation_witnesses(session, runtime, target_scene_id)
    if departure_note and not departure:
        raise ValueError("出发地点没有已认识此 NPC 的在场调查员，请留空离场说明。")
    if arrival_note and not arrival:
        raise ValueError("目的地没有已认识此 NPC 的在场调查员，请留空到场说明；介绍新人物须另行确认。")
    updated = runtime.model_copy(deep=True)
    updated.active_scene_id = target_scene_id
    updated.present_in_scene = True
    return NpcRelocationPlan(updated, origin, departure, arrival)


def require_report_meeting(
    session: SessionState, *, runtime: NpcRuntimeState, scene_id: str, recipients: list[str],
) -> None:
    if not runtime.present_in_scene or not runtime.active_scene_id:
        raise ValueError("请先确认同伴在场及出发位置，再安排碰面。")
    if any(item.npc_id == runtime.npc_id and item.status == "pending" for item in session.npc_investigations):
        raise ValueError("同伴另有查访未结算，暂不能离开。请先处理该查访，或改用已建立的远程联络。")
    if not set(recipients) <= set(present_investigators_at_scene(session, scene_id)):
        raise ValueError("接收者须全部在选中的碰面地点。请刷新并核对队伍位置。")


def plan_accompanying_npcs(
    session: SessionState,
    *,
    actor_ids: tuple[str, ...],
    npc_ids: tuple[str, ...],
    target_scene_id: str,
    confirmed: bool,
) -> dict[str, NpcRuntimeState]:
    """Plan explicit travel only; preserve knowledge, motives and physical condition."""
    if not npc_ids:
        if confirmed:
            raise ValueError("请先勾选实际同行的 NPC，再确认同行安排。")
        return {}
    if not confirmed:
        raise ValueError("请单独确认所选 NPC 的同行或护送安排。")
    participants = {participant.actor_id for participant in session.participants}
    if not actor_ids or not set(actor_ids).issubset(participants):
        raise ValueError("同行安排必须绑定本局的移动调查员。")
    if len(npc_ids) != len(set(npc_ids)) or len(npc_ids) > 16:
        raise ValueError("同行 NPC 不可重复，且一次最多选择 16 名。")
    if target_scene_id not in {scene.scene_id for scene in session.scenario.scenes}:
        raise ValueError("同行目的地必须是已登记场景。")
    scenario_npcs = {npc.npc_id for npc in session.scenario.npcs}
    runtime_by_id = session.canonical_state.npc_runtime if session.canonical_state else {}
    planned: dict[str, NpcRuntimeState] = {}
    for npc_id in npc_ids:
        runtime = runtime_by_id.get(npc_id)
        if npc_id not in scenario_npcs or runtime is None:
            raise ValueError("所选同行 NPC 不存在，请刷新后重选。")
        origin = runtime.active_scene_id or session.current_scene.scene_id
        present_movers = set(present_investigators_at_scene(session, origin)).intersection(actor_ids)
        if not runtime.present_in_scene or not present_movers or origin == target_scene_id:
            raise ValueError("同行 NPC 必须仍在移动者的出发地点；不能从远处传送人物。")
        if any(not is_npc_known_to_investigator(runtime, actor_id) for actor_id in actor_ids):
            raise ValueError("移动者尚未全部认识这名 NPC；请先明确介绍人物，或缩小移动分组。")
        updated = runtime.model_copy(deep=True)
        updated.active_scene_id = target_scene_id
        updated.present_in_scene = True
        planned[npc_id] = updated
    return planned
