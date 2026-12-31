"""What a crowded fight does to the dice: ganging up on someone, and shooting into a brawl."""
from __future__ import annotations

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import CombatContext, SessionState


ARM_REACH_FEET = 10


def outnumbered_bonus(combat: CombatContext, defender_id: str, *, reactions_per_round: int = 1) -> int:
    """Everyone after the first has an easier time: this defender already dodged or hit back this round."""
    return int(combat.melee_reactions.get(defender_id, 0) >= reactions_per_round)


def note_melee_exchange(combat: CombatContext, *, investigator_id: str, npc_id: str, reacted_id: str | None) -> None:
    """``reacted_id``: whoever dodged or hit back; nobody, when the blow was never seen coming."""
    if reacted_id is not None:
        combat.melee_reactions[reacted_id] = combat.melee_reactions.get(reacted_id, 0) + 1
    combat.melee_contacts.setdefault(npc_id, {})[investigator_id] = combat.round_number


def may_strike_again(combat: CombatContext, *, blows_per_round: int) -> bool:
    """A creature with several attacks keeps its turn until they are spent on melee."""
    return 0 < combat.npc_blows_struck < blows_per_round


def net_dice(bonus: int, penalty: int) -> dict[str, int]:
    """Bonus and penalty dice cancel one for one, and two of either is the most anyone rolls."""
    balance = max(-2, min(2, bonus - penalty))
    return {"bonus_dice": max(0, balance), "penalty_dice": max(0, -balance)}


def _still_brawling(session: SessionState, combat: CombatContext, investigator_id: str, npc_id: str) -> bool:
    last = combat.melee_contacts.get(npc_id, {}).get(investigator_id)
    if last is None or combat.round_number - last > 1 or investigator_id not in combat.participant_actor_ids:
        return False
    distance = combat.participant_npc_distance_feet.get(investigator_id, {}).get(npc_id)
    if distance is not None and distance > ARM_REACH_FEET:
        return False
    state = session.character_states.get(investigator_id)
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    return bool(state and not state.is_unconscious and not state.death_confirmed
                and runtime and runtime.combat_status != NpcCombatStatus.DEFEATED)


def investigators_brawling_with(session: SessionState, npc_id: str, *, besides: str | None = None) -> list[str]:
    """Teammates a bullet meant for this opponent could find; the unluckiest first."""
    combat = session.combat_context
    if combat is None:
        return []
    close = [actor for actor in combat.melee_contacts.get(npc_id, {})
             if actor != besides and _still_brawling(session, combat, actor, npc_id)]
    return sorted(close, key=lambda actor: (session.character_states[actor].current_luck, actor))


def npcs_brawling_with(session: SessionState, investigator_id: str, *, besides: str | None = None) -> list[str]:
    combat = session.combat_context
    if combat is None:
        return []
    return [npc_id for npc_id in combat.selected_npc_ids
            if npc_id != besides and _still_brawling(session, combat, investigator_id, npc_id)]
