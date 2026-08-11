from __future__ import annotations

from collections.abc import Iterable

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
    KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
)


def pending_clue_share_requests(
    actions: Iterable[AuthoritativeAction],
) -> tuple[AuthoritativeAction, ...]:
    action_list = tuple(actions)
    decided_request_ids = {
        _linked_action_id(action, "clue_share_request_action_id")
        for action in action_list
        if _is_clue_share_decision(action)
    }
    return tuple(
        action
        for action in action_list
        if _is_clue_share_request(action)
        and action.action_id not in decided_request_ids
    )


def matching_pending_clue_share_request(
    actions: Iterable[AuthoritativeAction],
    *,
    actor_id: str,
    clue_id: str,
    target_actor_ids: Iterable[str],
) -> AuthoritativeAction | None:
    target_key = _actor_id_key(target_actor_ids)
    return next(
        (
            action
            for action in pending_clue_share_requests(actions)
            if action.actor_id == actor_id
            and str(action.structured_action.get("clue_id") or "") == clue_id
            and _actor_id_key(
                action.structured_action.get("target_actor_ids") or []
            )
            == target_key
        ),
        None,
    )


def require_pending_clue_share_request(
    actions: Iterable[AuthoritativeAction],
    *,
    clue_share_request_action_id: str,
) -> AuthoritativeAction:
    action_list = tuple(actions)
    request_action = next(
        (
            action
            for action in action_list
            if action.action_id == clue_share_request_action_id
            and _is_clue_share_request(action)
        ),
        None,
    )
    if request_action is None:
        raise ValueError("clue_share_request_not_found")
    if request_action not in pending_clue_share_requests(action_list):
        raise ConflictError("clue_share_request_already_decided")
    return request_action


def _is_clue_share_request(action: AuthoritativeAction) -> bool:
    payload = action.structured_action
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and payload.get("type") == INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE
        and bool(str(payload.get("clue_id") or "").strip())
        and bool(_actor_id_key(payload.get("target_actor_ids") or []))
    )


def _is_clue_share_decision(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        in {
            KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
            KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
        }
        and bool(_linked_action_id(action, "clue_share_request_action_id"))
    )


def _actor_id_key(value: object) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple, set, frozenset)):
        return ()
    normalized = {
        item.strip()
        for item in value
        if isinstance(item, str) and item.strip()
    }
    return tuple(sorted(normalized))


def _linked_action_id(action: AuthoritativeAction, field: str) -> str:
    return str(action.structured_action.get(field) or "").strip()
