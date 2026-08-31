from __future__ import annotations

from collections.abc import Iterable

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
)


def pending_san_check_prompts(
    actions: Iterable[AuthoritativeAction],
    *,
    target_actor_id: str | None = None,
) -> tuple[AuthoritativeAction, ...]:
    action_list = tuple(actions)
    closed_prompt_ids = _closed_san_check_prompt_ids(action_list)
    return tuple(
        action
        for action in action_list
        if _is_keeper_san_check_prompt(action)
        and action.action_id not in closed_prompt_ids
        and (
            target_actor_id is None
            or action.structured_action.get("target_actor_id") == target_actor_id
        )
    )


def require_pending_san_check_prompt(
    actions: Iterable[AuthoritativeAction],
    *,
    prompt_action_id: str,
    target_actor_id: str | None = None,
) -> AuthoritativeAction:
    action_list = tuple(actions)
    prompt = next(
        (
            action
            for action in action_list
            if action.action_id == prompt_action_id
            and _is_keeper_san_check_prompt(action)
        ),
        None,
    )
    if prompt is None:
        raise ValueError("san_check_prompt_not_found")
    if (
        target_actor_id is not None
        and prompt.structured_action.get("target_actor_id") != target_actor_id
    ):
        raise PermissionError("san_check_prompt_target_mismatch")
    if prompt_action_id in _closed_san_check_prompt_ids(action_list):
        raise ConflictError("san_check_prompt_already_closed")
    return prompt


def is_rebasable_pending_san_check_prompt(action: AuthoritativeAction) -> bool:
    if not _is_keeper_san_check_prompt(action):
        return False
    return _has_no_state_effect(action)


def rebasable_san_check_action_count(
    actions: Iterable[AuthoritativeAction],
) -> int:
    """Count prompt lifecycle actions that cannot change tabletop state."""

    action_list = tuple(actions)
    prompts_by_id = {
        action.action_id: action
        for action in action_list
        if _is_keeper_san_check_prompt(action)
    }
    resolved_prompt_ids = {
        prompt_action_id
        for action in action_list
        if action.structured_action.get("type")
        == DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE
        if (
            prompt_action_id := str(
                action.structured_action.get("san_check_prompt_action_id") or ""
            ).strip()
        )
    }
    rebasable_prompt_count = sum(
        prompt_action_id not in resolved_prompt_ids
        and _has_no_state_effect(prompt_action)
        for prompt_action_id, prompt_action in prompts_by_id.items()
    )
    rebasable_cancellation_count = sum(
        _is_keeper_san_check_cancellation(action)
        and str(
            action.structured_action.get("san_check_prompt_action_id") or ""
        ).strip()
        in prompts_by_id
        and str(
            action.structured_action.get("san_check_prompt_action_id") or ""
        ).strip()
        not in resolved_prompt_ids
        and _has_no_state_effect(action)
        for action in action_list
    )
    return rebasable_prompt_count + rebasable_cancellation_count


def _has_no_state_effect(action: AuthoritativeAction) -> bool:
    effects = action.effects
    return not any(
        (
            effects.scene_transitions,
            effects.clue_state_effects,
            effects.character_stat_effects,
            effects.inventory_effects,
            effects.visibility_effects,
            effects.status_effects,
            effects.location_state_effects,
            action.applied_effects,
            action.applied_beat_transitions,
        )
    )


def _closed_san_check_prompt_ids(
    actions: Iterable[AuthoritativeAction],
) -> set[str]:
    closed_ids: set[str] = set()
    for action in actions:
        action_type = action.structured_action.get("type")
        if action_type not in {
            DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
            KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
        }:
            continue
        prompt_action_id = str(
            action.structured_action.get("san_check_prompt_action_id") or ""
        ).strip()
        if prompt_action_id:
            closed_ids.add(prompt_action_id)
    return closed_ids


def _is_keeper_san_check_prompt(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        == KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE
        and bool(action.structured_action.get("target_actor_id"))
    )


def _is_keeper_san_check_cancellation(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        == KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE
        and bool(action.structured_action.get("san_check_prompt_action_id"))
    )
