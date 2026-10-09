from __future__ import annotations

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator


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
