from __future__ import annotations

from collections.abc import Sequence

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.combat import FightingManeuverEffect, NpcCombatStatus
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import ParticipantKind, SessionState


def validate_escape_chase(
    session: SessionState, *, actor_ids: Sequence[str], opponent_id: str,
) -> None:
    """Validate a conscious on-site human group fleeing a publicly identified NPC."""
    if not any(npc.npc_id == opponent_id for npc in session.scenario.npcs):
        raise ValueError("追兵要选本局的人物，请重新选。")
    if any(actor.actor_id == opponent_id for actor in session.participants):
        raise ValueError("脱身追逐不能把调查员当作人物追兵。")
    runtime = session.canonical_state.npc_runtime.get(opponent_id)
    if (runtime is None or not runtime.known_to_investigators
            or runtime.visibility_scope != CanonicalVisibilityScope.PUBLIC):
        raise ValueError("玩家还不认识追兵，请先公开他。")
    if (not runtime.present_in_scene
            or runtime.active_scene_id not in {None, session.current_scene.scene_id}):
        raise ValueError("追兵不在你正在主持的地点，不能参加这场追逐。")
    if runtime.combat_status == NpcCombatStatus.DEFEATED or runtime.current_hit_points == 0:
        raise ValueError("已失去行动能力的人物不能作为追兵。")
    if any(effect.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
           for effect in runtime.fighting_maneuver_effects):
        raise ValueError("请先处理追兵的束缚或倒地状态。")
    present = set(present_investigators_at_scene(session, session.current_scene.scene_id))
    participants = {participant.actor_id: participant for participant in session.participants}
    for actor_id in actor_ids:
        actor = participants.get(actor_id)
        if actor is None or actor.kind != ParticipantKind.HUMAN or actor_id not in present:
            raise ValueError("被追的人要是在场的调查员。")
        state = session.character_states[actor_id]
        if state.current_hit_points == 0 or state.is_unconscious or state.is_dying or state.death_confirmed:
            raise ValueError("他动不了，不能自己逃。")
        if state.pending_damage_context is not None:
            raise ValueError("先算完脱身的人受的伤害。")
        if any(effect.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
               for effect in state.fighting_maneuver_effects):
            raise ValueError("请先处理脱身者的束缚或倒地状态。")
