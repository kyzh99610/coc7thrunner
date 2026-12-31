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
        raise ValueError("他在别的地方，请先换到那里，或先移动他。")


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
        raise ValueError("已结束的团不能调度人物。")
    if session.status == SessionStatus.PLANNED and (departure_note or arrival_note):
        raise ValueError("还没开局，说明请留空。")
    if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
        raise ValueError("战斗还没结束，不能移动他。")
    if session.chase_context is not None and session.chase_context.status in {
        ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        raise ValueError("追逐还没结束，不能移动他。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("还有一次命中没有算伤害，先处理它。")
    scene_ids = {scene.scene_id for scene in session.scenario.scenes}
    if target_scene_id not in scene_ids:
        raise ValueError("没有这个地点，请重新选。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc_id not in {npc.npc_id for npc in session.scenario.npcs} or runtime is None:
        raise LookupError("所选人物不存在，请刷新后重选。")
    origin = (runtime.active_scene_id or session.current_scene.scene_id) if runtime.present_in_scene else None
    if origin is not None and origin not in scene_ids:
        raise ValueError("这个人原来在哪里读不出来，请先检查存档。")
    if origin == target_scene_id:
        raise ValueError("他已经在那里了。")

    departure = relocation_witnesses(session, runtime, origin)
    arrival = relocation_witnesses(session, runtime, target_scene_id)
    if departure_note and not departure:
        raise ValueError("他离开的地方没有认识他的调查员，没人看得到。把离开那句删掉就行。")
    if arrival_note and not arrival:
        raise ValueError("他要去的地方没有认识他的调查员，没人看得到。把到达那句删掉就行。")
    updated = runtime.model_copy(deep=True)
    updated.active_scene_id = target_scene_id
    updated.present_in_scene = True
    return NpcRelocationPlan(updated, origin, departure, arrival)


def require_report_meeting(
    session: SessionState, *, runtime: NpcRuntimeState, scene_id: str, recipients: list[str],
) -> None:
    if not runtime.present_in_scene or not runtime.active_scene_id:
        raise ValueError("请先确认同伴在场及出发位置，再安排碰面。")
    if runtime.npc_id in session.active_npc_searches:
        raise ValueError("他还有一次查访没处理，暂时不能走。")
    if not set(recipients) <= set(present_investigators_at_scene(session, scene_id)):
        raise ValueError("有人不在那个地方，请重新选。")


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
            raise ValueError("请先勾选实际同行的人物，再确认同行安排。")
        return {}
    if not confirmed:
        raise ValueError("没有保存，请再确认一次。")
    participants = {participant.actor_id for participant in session.participants}
    if not actor_ids or not set(actor_ids).issubset(participants):
        raise ValueError("同行安排要绑定本局的移动调查员。")
    if len(npc_ids) != len(set(npc_ids)) or len(npc_ids) > 16:
        raise ValueError("同行人物不可重复，且一次最多选择 16 名。")
    if target_scene_id not in {scene.scene_id for scene in session.scenario.scenes}:
        raise ValueError("没有这个地点，请重新选。")
    scenario_npcs = {npc.npc_id for npc in session.scenario.npcs}
    runtime_by_id = session.canonical_state.npc_runtime if session.canonical_state else {}
    planned: dict[str, NpcRuntimeState] = {}
    for npc_id in npc_ids:
        runtime = runtime_by_id.get(npc_id)
        if npc_id not in scenario_npcs or runtime is None:
            raise ValueError("所选同行人物不存在，请刷新后重选。")
        origin = runtime.active_scene_id or session.current_scene.scene_id
        present_movers = set(present_investigators_at_scene(session, origin)).intersection(actor_ids)
        if not runtime.present_in_scene or not present_movers or origin == target_scene_id:
            raise ValueError("有人不在出发的地方，不能一起走。")
        if any(not is_npc_known_to_investigator(runtime, actor_id) for actor_id in actor_ids):
            raise ValueError("有调查员还不认识他，请先介绍。")
        updated = runtime.model_copy(deep=True)
        updated.active_scene_id = target_scene_id
        updated.present_in_scene = True
        planned[npc_id] = updated
    return planned
