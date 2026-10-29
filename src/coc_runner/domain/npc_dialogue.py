from __future__ import annotations

from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
from coc_runner.domain.models import AuthoritativeAction, ParticipantKind, SessionState, VisibilityScope
from coc_runner.domain.npc_conversation import npc_conversation_witnesses


KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE = "keeper_supervised_npc_dialogue_resolution"


def npc_dialogue_witnesses(
    session: SessionState, source: AuthoritativeAction, npc_id: str,
) -> list[str]:
    """A reply stays within both the original question audience and present witnesses."""
    actor = next((actor for actor in session.participants if actor.actor_id == source.actor_id), None)
    if actor is None or actor.kind != ParticipantKind.HUMAN:
        raise ValueError("只能回应真人调查员的待裁定声明。")
    if not npc_id.strip():
        raise ValueError("请选择实际回应的人物；回答尚未保存。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or npc_id not in {npc.npc_id for npc in session.scenario.npcs}:
        raise ValueError("当前案件没有这个 NPC；前案人物需先带回。")
    scene_id = investigator_scene(session, source.actor_id).scene_id
    if not runtime.present_in_scene or (runtime.active_scene_id or session.current_scene.scene_id) != scene_id:
        raise ValueError("NPC 不在提问者当前地点；请先会合，不能远程代答。")
    present = present_investigators_at_scene(session, scene_id)
    if source.actor_id not in present:
        raise ValueError("提问者不在场；请先恢复其出席，或另用 Keeper 叙事处理。")
    if source.visibility_scope == VisibilityScope.PUBLIC:
        original = {actor.actor_id for actor in session.participants}
    elif source.visibility_scope in {VisibilityScope.SHARED_SUBSET, VisibilityScope.INVESTIGATOR_PRIVATE}:
        original = {source.actor_id, *source.visible_to}
    else:
        raise ValueError("这条声明没有调查员可见范围，不能登记公开对话。")
    witnesses = npc_conversation_witnesses(
        runtime, current_scene_id=scene_id,
        scene_witness_ids=[actor_id for actor_id in present if actor_id in original],
    )
    if source.actor_id not in witnesses:
        raise ValueError("提问者尚未认识此 NPC；请先单独介绍人物。")
    return witnesses
