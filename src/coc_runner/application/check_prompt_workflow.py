from __future__ import annotations

from coc_runner.application.player_turn_resolution import (
    PlayerTurnBatch, inspect_player_turn, action_resolved_player_action_ids,
    finalized_rule_check_receipt_ids, pending_draft_rule_check_receipt_ids,
)
from coc_runner.domain.companion_check import (
    ReliefOffer, can_receive_relief, companion_candidates, relief_day, spent_relief,
)
from coc_runner.domain.investigator_activity import active_check_block_reason
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE, AuthoritativeAction, AuthoritativeActionSource,
    SessionState, SessionStatus,
)
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.chase import ChaseStatus


CHECK_PROMPT = "keeper_ordinary_check_prompt"
CHECK_CANCEL = "keeper_ordinary_check_cancel"


def relief_options(
    session: SessionState, batch: PlayerTurnBatch, *, actor_id: str,
) -> dict[str, ReliefOffer]:
    """Only a still-open original failure may use its own Keeper-authorized fallback."""
    day = relief_day(session)
    if day is None or session.status != SessionStatus.ACTIVE:
        return {}
    failures = [r for r in batch.rule_check_receipts if r.actor_id == actor_id and can_receive_relief(r)]
    if not failures:
        return {}
    blocked = finalized_rule_check_receipt_ids(session) | pending_draft_rule_check_receipt_ids(session)
    pushes = {a.structured_action.get("rule_check_receipt_action_id") for a in session.authoritative_actions
              if a.structured_action.get("type") == INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE}
    spent = spent_relief(session)
    prompts = {a.action_id: a.structured_action for a in session.authoritative_actions
               if a.invalidated_by_rollback_version is None
               and a.source_type == AuthoritativeActionSource.MANUAL_OPERATOR and a.actor_id == session.keeper_id
               and a.structured_action.get("type") == CHECK_PROMPT and "relief_offer" in a.structured_action}
    sources = {a.action_id: a for a in batch.source_actions}
    options: dict[str, ReliefOffer] = {}
    for receipt in failures:
        if receipt.action_id in blocked or receipt.action_id in pushes or active_check_block_reason(session, receipt.actor_id):
            continue
        payload = receipt.structured_action
        prompt = prompts.get(payload["check_prompt_action_id"])
        source = sources.get(payload["source_player_action_id"])
        if (not prompt or not source or prompt["target_actor_id"] != receipt.actor_id
                or prompt["source_player_action_id"] != source.action_id or prompt["check_kind"] != "skill"
                or prompt["check_name"] != payload["check_label"] or prompt["difficulty"] != payload["difficulty"]):
            continue
        offer = ReliefOffer.model_validate(prompt["relief_offer"])
        if (offer.game_day != day or offer.scene_id != session.current_scene.scene_id
                or offer.npc_id in spent or offer.npc_id == (payload.get("companion_result") or {}).get("npc_id")
                or companion_candidates(session, source).get(offer.npc_id) != offer.npc_name):
            continue
        options[receipt.action_id] = offer
    return options


def unresolved_chase_check_sources(session: SessionState) -> frozenset[str]:
    chase = session.chase_context
    if chase is None or chase.status != ChaseStatus.ACTIVE:
        return frozenset()
    sources = set(inspect_player_turn(session).source_action_ids)
    cancelled = {a.structured_action.get('check_prompt_action_id') for a in session.authoritative_actions
                 if a.structured_action.get('type') == CHECK_CANCEL}
    return frozenset(str(a.structured_action['source_player_action_id'])
        for a in session.authoritative_actions
        if a.structured_action.get('type') in {CHECK_PROMPT, 'deterministic_rule_check_receipt'}
        and ((a.structured_action.get('type') == CHECK_PROMPT and a.source_type.value == 'manual_operator')
             or (a.structured_action.get('type') == 'deterministic_rule_check_receipt' and a.source_type.value == 'human_player'))
        and a.action_id not in cancelled
        and a.structured_action.get('source_player_action_id') in sources
        and (a.structured_action.get('chase_action_context') or {}).get('chase_id') == chase.chase_id)


def require_no_unresolved_chase_task(session: SessionState) -> None:
    if unresolved_chase_check_sources(session):
        raise ConflictError("追逐操作仍待指定检定或 Keeper 裁定后果；请先处理，未掷骰的请求可取消。")


def require_chase_task_roll_before_closure(session: SessionState, action: AuthoritativeAction) -> None:
    resolving = set(action_resolved_player_action_ids(action))
    if any(p.structured_action.get('chase_action_context')
           and p.structured_action.get('source_player_action_id') in resolving
           for p in pending_check_prompts(session)):
        raise ConflictError("这条追逐操作尚未完成指定检定；请先执行或取消请求，不能直接收束声明。")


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
