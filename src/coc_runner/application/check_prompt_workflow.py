from __future__ import annotations

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import AuthoritativeAction, SessionState
from coc_runner.domain.combat import CombatStatus


CHECK_PROMPT = "keeper_ordinary_check_prompt"
CHECK_CANCEL = "keeper_ordinary_check_cancel"


def unresolved_combat_check_sources(session: SessionState) -> frozenset[str]:
    combat = session.combat_context
    if combat is None or combat.status != CombatStatus.ACTIVE:
        return frozenset()
    pending_sources = set(inspect_player_turn(session).source_action_ids)
    cancelled = {a.structured_action.get("check_prompt_action_id") for a in session.authoritative_actions
                 if a.structured_action.get("type") == CHECK_CANCEL}
    return frozenset(
        str(a.structured_action["source_player_action_id"])
        for a in session.authoritative_actions
        if a.structured_action.get("type") in {CHECK_PROMPT, "deterministic_rule_check_receipt"}
        and a.action_id not in cancelled
        and a.structured_action.get("source_player_action_id") in pending_sources
        and (a.structured_action.get("combat_action_context") or {}).get("started_at") == combat.started_at.isoformat()
    )


def pending_check_prompts(session: SessionState) -> tuple[AuthoritativeAction, ...]:
    batch = inspect_player_turn(session)
    closed = {
        str(action.structured_action.get("check_prompt_action_id") or "")
        for action in session.authoritative_actions
        if action.structured_action.get("type") in {
            CHECK_CANCEL, "deterministic_rule_check_receipt",
        }
    }
    sources = set(batch.source_action_ids) - set(batch.rule_check_source_ids)
    return tuple(
        action for action in session.authoritative_actions
        if action.source_type.value == "manual_operator"
        and action.structured_action.get("type") == CHECK_PROMPT
        and action.action_id not in closed
        and action.structured_action.get("source_player_action_id") in sources
    )


def require_check_prompt(
    session: SessionState, *, actor_id: str, prompt_id: str | None,
    source_id: str | None, check_kind: str, check_name: str,
    bonus_dice: int, penalty_dice: int, pushed: bool,
) -> AuthoritativeAction | None:
    prompts = [p for p in pending_check_prompts(session)
               if p.structured_action.get("target_actor_id") == actor_id]
    if not prompt_id and not prompts:
        return None
    prompt = next((p for p in prompts if p.action_id == prompt_id), None)
    if prompt is None:
        raise ConflictError("check_prompt_missing_or_closed")
    payload = prompt.structured_action
    expected = (payload["source_player_action_id"], payload["check_kind"],
                payload["check_name"], payload["bonus_dice"], payload["penalty_dice"], False)
    if (source_id, check_kind, check_name, bonus_dice, penalty_dice, pushed) != expected:
        raise ValueError("check_prompt_parameters_locked")
    if source_id in inspect_player_turn(session).pending_draft_source_ids:
        raise ConflictError("check_prompt_draft_pending")
    return prompt
