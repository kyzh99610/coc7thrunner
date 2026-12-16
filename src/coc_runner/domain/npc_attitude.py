from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_social import PersonalNpcAttitude
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator


@dataclass(frozen=True)
class NpcAttitudePlan:
    runtime: NpcRuntimeState
    witnesses: tuple[str, ...]


def plan_personal_attitude(
    session: SessionState, *, npc_id: str, investigator_id: str, stance: str | None, reason: str,
) -> PersonalNpcAttitude:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("请在本局开始后、结案前调整个人态度。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or not any(npc.npc_id == npc_id for npc in session.scenario.npcs):
        raise LookupError("本案找不到此人物。")
    if not is_npc_known_to_investigator(runtime, investigator_id):
        raise ValueError("请先介绍人物，个人态度不能代替见面。")
    current = session.personal_npc_attitudes().get(npc_id, {}).get(investigator_id)
    if current == stance or (current is None and runtime.stance == stance):
        raise ValueError("对本人的态度没有变化，无需重复登记。")
    if stance is not None and (
        not runtime.present_in_scene or runtime.active_scene_id != session.current_scene.scene_id
        or investigator_id not in present_investigators_at_scene(session, session.current_scene.scene_id)
    ):
        raise ValueError("请确认人物与该调查员在主持视角的同一地点且未离桌。")
    return PersonalNpcAttitude(
        npc_id=npc_id, investigator_id=investigator_id, previous=current, stance=stance, reason=reason,
    )


def plan_npc_attitude(
    session: SessionState, *, npc_id: str, stance: str, public_note: str | None,
) -> NpcAttitudePlan:
    """Change observable attitude only, without relocating or introducing anyone."""
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("只有进行中或已暂停的会话才能调整 NPC 态度。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc_id not in {npc.npc_id for npc in session.scenario.npcs} or runtime is None:
        raise LookupError("所选 NPC 不存在，请刷新后重选。")
    if runtime.stance == stance:
        raise ValueError("NPC 态度没有变化，无需重复保存；单独言行请使用正式叙事。")
    scene_id = (runtime.active_scene_id or session.current_scene.scene_id) if runtime.present_in_scene else None
    if scene_id is not None and scene_id not in {scene.scene_id for scene in session.scenario.scenes}:
        raise ValueError("NPC 所在地点无效，请先检查存档，不能猜测目击范围。")
    witnesses = tuple(
        actor for actor in present_investigators_at_scene(session, scene_id)
        if is_npc_known_to_investigator(runtime, actor)
    ) if scene_id else ()
    if witnesses and public_note is None:
        raise ValueError("所在地有已认识此人的在场调查员，请填写并确认现场可见说明。")
    if public_note is not None and not witnesses:
        raise ValueError("所在地没有已认识此人的在场调查员，请留空现场说明；不会自动介绍人物。")
    updated = runtime.model_copy(deep=True)
    updated.stance = stance
    return NpcAttitudePlan(updated, witnesses)
