"""One Keeper-offered, investigator-chosen companion for one ordinary skill check."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.check_difficulty import CheckDifficulty, difficulty_target, meets_difficulty
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.dice import D100Roll, InvestigationRule, opposed_success_rank
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import AuthoritativeAction, CompanionCheckSpec, SessionState, VisibilityScope
from coc_runner.domain.npc_investigation import available_npc_for_investigation


class CompanionOffer(CompanionCheckSpec):
    npc_name: str
    scene_id: str


def companion_candidates(session: SessionState, source: AuthoritativeAction) -> dict[str, str]:
    """Check the entire receipt audience, not just the private prompt recipient."""
    if (session.combat_context and session.combat_context.status == CombatStatus.ACTIVE
            or session.chase_context and session.chase_context.status in {
                ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION
            }):
        return {}
    scene_id = session.current_scene.scene_id
    if source.actor_id not in present_investigators_at_scene(session, scene_id):
        return {}
    busy = {task.npc_id for task in session.npc_investigations if task.status == "pending"}
    candidates: dict[str, str] = {}
    for npc in session.scenario.npcs:
        if npc.npc_id in busy:
            continue
        try:
            runtime = available_npc_for_investigation(session, npc.npc_id)
        except (LookupError, ValueError):
            continue
        if not (runtime.present_in_scene and runtime.active_scene_id == scene_id
                and runtime.known_to_investigators):
            continue
        if runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET:
            if (source.visibility_scope not in {VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET}
                    or not {source.actor_id, *source.visible_to}.issubset(runtime.visible_to)):
                continue
        elif runtime.visibility_scope != CanonicalVisibilityScope.PUBLIC:
            continue
        candidates[npc.npc_id] = npc.name
    return candidates


def lock_companion(
    session: SessionState, source: AuthoritativeAction, spec: CompanionCheckSpec,
) -> CompanionOffer:
    name = companion_candidates(session, source).get(spec.npc_id)
    if not name:
        raise ValueError("companion_unavailable")
    return CompanionOffer(**spec.model_dump(), npc_name=name, scene_id=session.current_scene.scene_id)


def chosen_companion(
    session: SessionState, prompt: AuthoritativeAction | None, choice: str | None,
) -> CompanionOffer | None:
    payload = prompt.structured_action if prompt else {}
    if "companion_offer" not in payload:
        if choice is not None:
            raise ValueError("companion_not_offered")
        return None
    if choice == "solo":
        return None
    offer = CompanionOffer.model_validate(payload["companion_offer"])
    if choice != "together" and not (choice == "delegate" and offer.allow_delegation):
        raise ValueError("companion_choice_required")
    source = next(a for a in session.authoritative_actions if a.action_id == payload["source_player_action_id"])
    if (offer.scene_id != session.current_scene.scene_id
            or companion_candidates(session, source).get(offer.npc_id) != offer.npc_name):
        raise ValueError("companion_unavailable")
    return offer


class CompanionResult(BaseModel):
    npc_id: str
    name: str
    roll: D100Roll
    required_target: int
    companion_met: bool
    investigator_met: bool | None
    best: Literal["investigator", "companion", "tie"]

    @property
    def succeeded(self) -> bool:
        return self.companion_met or self.investigator_met is True


def task_resolution_payload(receipt: AuthoritativeAction) -> dict[str, Any]:
    """Clue and dialogue adjudication use the winning die; personal Luck never does."""
    payload = receipt.structured_action
    partner = payload.get("companion_result")
    if (payload.get("companion_choice") == "together" and partner and partner["best"] == "companion"
            and "effective_roll_total" not in payload):
        return {**payload, "roll": partner["roll"], "target_value": partner["roll"]["target"],
                "required_target": partner["required_target"]}
    return payload


def companion_result(
    offer: CompanionOffer, companion: D100Roll, investigator: D100Roll | None, *,
    difficulty: CheckDifficulty, rule: InvestigationRule,
) -> CompanionResult:
    # Compare grades, not raw totals: the two skill values can be very different.
    other = opposed_success_rank(companion, rule)
    own = opposed_success_rank(investigator, rule) if investigator is not None else -1
    return CompanionResult(
        npc_id=offer.npc_id, name=offer.npc_name, roll=companion,
        required_target=difficulty_target(companion.target, difficulty),
        companion_met=meets_difficulty(companion.outcome, difficulty),
        investigator_met=meets_difficulty(investigator.outcome, difficulty) if investigator is not None else None,
        best="investigator" if own > other else "companion" if other > own else "tie",
    )
