from __future__ import annotations

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.investigator_location import investigators_at_scene
from coc_runner.domain.models import (
    ActorType, AuthoritativeAction, AuthoritativeActionSource,
    KeeperNarrationNpcOutcome, KeeperPromptStatus, NpcStateEffect, QueuedKPPrompt,
    SessionState, VisibilityScope,
)
from coc_runner.domain.npc_attitude import same_attitude


NARRATION_NPC_OUTCOME_KEY = "keeper_narration_npc_outcome_confirmed"


def is_remote_npc_reminder(session: SessionState, prompt: QueuedKPPrompt) -> bool:
    """Only ordinary reminders elsewhere may wait during an unchanged local introduction."""
    if (
        prompt.status not in {KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED}
        or prompt.category not in {"npc_pressure", "npc_reaction"}
        or prompt.scene_id == session.current_scene.scene_id
        or prompt.scene_id not in {scene.scene_id for scene in session.scenario.scenes}
        or prompt.assigned_to not in {None, session.keeper_id}
    ):
        return False
    # A narrative category cannot disguise a structured rules follow-up.
    return not any(
        value is not None for name, value in prompt.model_dump().items()
        if name.startswith(("san_", "combat_"))
        or name in {"wound_consciousness_pending", "aftermath_label", "duration_rounds"}
    )


def is_keeper_npc_outcome(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type") == "keeper_narration"
        and action.structured_action.get(NARRATION_NPC_OUTCOME_KEY) is True
    )


def is_initial_local_npc_introduction(
    session: SessionState, outcome: KeeperNarrationNpcOutcome,
    scope: VisibilityScope, visible_to: list[str],
) -> bool:
    """Introducing a local speaker need not finish the questions awaiting that speaker."""
    runtime = session.canonical_state.npc_runtime.get(outcome.npc_id) if session.canonical_state else None
    if runtime is None or not outcome.update_confirmed or scope == VisibilityScope.KP_ONLY:
        return False
    audience = ({actor.actor_id for actor in session.participants}
                if scope == VisibilityScope.PUBLIC else set(visible_to))
    return bool(
        audience and audience <= set(investigators_at_scene(session))
        and not runtime.known_to_investigators
        and runtime.visibility_scope == CanonicalVisibilityScope.KP_ONLY
        and not runtime.visible_to
        and outcome.present_in_current_scene
        and runtime.active_scene_id in {None, session.current_scene.scene_id}
        and (outcome.introduction_only or same_attitude(outcome.stance, runtime.stance))
    )


def narration_npc_effect(
    session: SessionState, outcome: KeeperNarrationNpcOutcome,
    scope: VisibilityScope, visible_to: list[str],
) -> NpcStateEffect:
    if not outcome.update_confirmed:
        raise ValueError("请确认将人物结果与本次叙事一起保存。")
    runtime = session.canonical_state.npc_runtime.get(outcome.npc_id) if session.canonical_state else None
    if runtime is None or not any(npc.npc_id == outcome.npc_id for npc in session.scenario.npcs):
        raise LookupError("没有找到这个人物。")
    if outcome.introduction_only and not is_initial_local_npc_introduction(session, outcome, scope, visible_to):
        raise ValueError("写下他现在怎样。只有第一次介绍就在这里的人，才能空着。")
    participants = [actor.actor_id for actor in session.participants]
    audience = (
        set(participants) if scope == VisibilityScope.PUBLIC else
        set() if scope == VisibilityScope.KP_ONLY else set(visible_to)
    )
    known = set()
    if runtime.known_to_investigators:
        known = set(runtime.visible_to) if runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET else set(participants)
    if not known <= audience:
        raise ValueError("还有认识他的人听不到这段叙述，不能悄悄改掉他们知道的事。请让他们也看到，或者这次先不改他。")
    return NpcStateEffect(
        npc_id=outcome.npc_id, stance=runtime.stance if outcome.introduction_only else outcome.stance,
        known_to_investigators=bool(audience),
        known_to_actor_ids=[actor_id for actor_id in participants if actor_id in audience] or None,
        present_in_current_scene=outcome.present_in_current_scene,
    )
