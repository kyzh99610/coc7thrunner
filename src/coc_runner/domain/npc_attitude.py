from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_social import PersonalNpcAttitude
from coc_runner.domain.scenario_runtime import campaign_npc_archive_audience, is_npc_known_to_investigator


# Codes written by early built-in modules. New modules store the Chinese wording itself.
_ATTITUDE_CODES = {
    "neutral": "中立", "guarded": "戒备", "friendly": "友善", "hostile": "敌对", "suspicious": "怀疑",
    "cooperative": "愿意配合", "cautious": "谨慎", "distressed": "心神不宁", "nervous": "紧张", "wary": "提防",
    "anxious": "焦急", "protective": "护着旧事，不愿多说", "helpful_but_nervous": "愿意帮忙，但很紧张",
    "trapped_but_alert": "被困，但还清醒", "hostile_and_cornered": "敌对，已无退路",
    "cautiously_cooperative": "谨慎地愿意配合", "defensive": "防备",
}


def npc_attitude_text(stance: str) -> str:
    return _ATTITUDE_CODES.get(stance, stance)


def same_attitude(one: str | None, other: str | None) -> bool:
    """Forms show the Chinese wording, so a code from an old module can come back translated."""
    if one is None or other is None:
        return one is other
    return npc_attitude_text(one) == npc_attitude_text(other)


@dataclass(frozen=True)
class NpcAttitudePlan:
    runtime: NpcRuntimeState
    witnesses: tuple[str, ...]


@dataclass(frozen=True)
class PriorAttitude:
    source_session_id: str
    scenario_title: str
    stance: str


def prior_attitude_options(session: SessionState) -> dict[str, dict[str, PriorAttitude]]:
    """An old acquaintance is an option for the Keeper, never an introduction."""
    if (not session.continuity or not session.canonical_state
            or session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}):
        return {}
    # An explicit reset in this case is just as final as a newly ruled stance.
    decided = {
        (change.npc_id, change.investigator_id)
        for event in session.timeline if (change := event.personal_npc_attitude) is not None
    }
    # The newest encounter supersedes older ones even if it has no personal exceptions.
    latest = {
        memory.source_npc_id: (archive, memory)
        for archive in session.campaign_world_memory_history for memory in archive.npc_memories
    }
    actors = [p.actor_id for p in session.participants]
    continuing = set(session.continuity.carried_actor_ids)
    options: dict[str, dict[str, PriorAttitude]] = {}
    for npc in session.scenario.npcs:
        runtime = session.canonical_state.npc_runtime.get(npc.npc_id)
        if not runtime or npc.npc_id not in latest:
            continue
        archive, memory = latest[npc.npc_id]
        if (not memory.keeper_npc_definition or not memory.keeper_personal_stances
                or " ".join(npc.name.split()).casefold() != memory.name.casefold()):
            continue
        known = campaign_npc_archive_audience(runtime, actors) or []
        for actor in known:
            if actor not in continuing or (npc.npc_id, actor) in decided:
                continue
            stance = memory.keeper_personal_stances.get(actor)
            if stance and actor in (memory.known_to_actor_ids or ()) and not same_attitude(stance, runtime.stance):
                options.setdefault(npc.npc_id, {})[actor] = PriorAttitude(
                    archive.source_session_id, archive.scenario_title, stance,
                )
    return options


def plan_prior_attitude(
    session: SessionState, *, npc_id: str, investigator_id: str, source_session_id: str,
) -> PersonalNpcAttitude:
    option = prior_attitude_options(session).get(npc_id, {}).get(investigator_id)
    if not option or option.source_session_id != source_session_id:
        raise ValueError("旧交情已经用不上了，请重新选。")
    return PersonalNpcAttitude(
        npc_id=npc_id, investigator_id=investigator_id, previous=None, stance=option.stance,
        reason=f"主持人确认沿用《{option.scenario_title}》结案时对本人的态度。",
    )


def plan_personal_attitude(
    session: SessionState, *, npc_id: str, investigator_id: str, stance: str | None, reason: str,
) -> PersonalNpcAttitude:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("请在本局开始后、结案前调整个人态度。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or not any(npc.npc_id == npc_id for npc in session.scenario.npcs):
        raise LookupError("本局没有这个人物。")
    if not is_npc_known_to_investigator(runtime, investigator_id):
        raise ValueError("请先介绍人物，个人态度不能代替见面。")
    current = session.personal_npc_attitudes().get(npc_id, {}).get(investigator_id)
    if same_attitude(current, stance) or (current is None and same_attitude(runtime.stance, stance)):
        raise ValueError("什么都没有改。")
    if stance is not None and (
        not runtime.present_in_scene or runtime.active_scene_id != session.current_scene.scene_id
        or investigator_id not in present_investigators_at_scene(session, session.current_scene.scene_id)
    ):
        raise ValueError("两个人要在同一个地方才行。")
    return PersonalNpcAttitude(
        npc_id=npc_id, investigator_id=investigator_id, previous=current, stance=stance, reason=reason,
    )


def plan_npc_attitude(
    session: SessionState, *, npc_id: str, stance: str, public_note: str | None,
) -> NpcAttitudePlan:
    """Change observable attitude only, without relocating or introducing anyone."""
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("开局之后才能调整人物态度。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc_id not in {npc.npc_id for npc in session.scenario.npcs} or runtime is None:
        raise LookupError("所选人物不存在，请刷新后重选。")
    if same_attitude(runtime.stance, stance):
        raise ValueError("什么都没有改。")
    scene_id = (runtime.active_scene_id or session.current_scene.scene_id) if runtime.present_in_scene else None
    if scene_id is not None and scene_id not in {scene.scene_id for scene in session.scenario.scenes}:
        raise ValueError("这个人在哪里读不出来，请先检查存档。")
    witnesses = tuple(
        actor for actor in present_investigators_at_scene(session, scene_id)
        if is_npc_known_to_investigator(runtime, actor)
    ) if scene_id else ()
    if witnesses and public_note is None:
        raise ValueError("所在地有已认识此人的在场调查员，请填写并确认现场可见说明。")
    if public_note is not None and not witnesses:
        raise ValueError("那里没有认识他的调查员，请把说明留空。")
    updated = runtime.model_copy(deep=True)
    updated.stance = stance
    return NpcAttitudePlan(updated, witnesses)
