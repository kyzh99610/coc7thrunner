from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from coc_runner.domain.dice import InvestigationRule, RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    COMPANION_RELIEF_RECEIPT,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
    KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
)


def pushable_rule_check_receipts(
    actions: Iterable[AuthoritativeAction],
    *,
    actor_id: str | None = None,
) -> tuple[AuthoritativeAction, ...]:
    action_list = tuple(actions)
    closed_receipt_ids = {
        _linked_action_id(action, "rule_check_receipt_action_id")
        for action in action_list
        if _is_push_request(action) or _is_final_adjustment(action)
    }
    return tuple(
        action
        for action in action_list
        if _is_pushable_rule_check_receipt(action)
        and action.action_id not in closed_receipt_ids
        and (actor_id is None or action.actor_id == actor_id)
    )


def pending_push_check_requests(
    actions: Iterable[AuthoritativeAction],
) -> tuple[AuthoritativeAction, ...]:
    action_list = tuple(actions)
    decided_request_ids = {
        _linked_action_id(action, "push_request_action_id")
        for action in action_list
        if _is_push_decision(action)
    }
    return tuple(
        action
        for action in action_list
        if _is_push_request(action) and action.action_id not in decided_request_ids
    )


def pending_push_check_authorizations(
    actions: Iterable[AuthoritativeAction],
) -> tuple[AuthoritativeAction, ...]:
    action_list = tuple(actions)
    consumed_authorization_ids = {
        _linked_action_id(action, "push_authorization_action_id")
        for action in action_list
        if _is_pushed_rule_check_receipt(action)
        or _is_push_authorization_cancellation(action)
    }
    return tuple(
        action
        for action in action_list
        if _is_push_authorization(action)
        and action.action_id not in consumed_authorization_ids
    )


def require_pushable_rule_check_receipt(
    actions: Iterable[AuthoritativeAction],
    *,
    receipt_action_id: str,
    actor_id: str,
) -> AuthoritativeAction:
    action_list = tuple(actions)
    receipt = next(
        (
            action
            for action in action_list
            if action.action_id == receipt_action_id
            and _is_rule_check_receipt(action)
        ),
        None,
    )
    if receipt is None:
        raise ValueError("push_check_receipt_not_found")
    if receipt.actor_id != actor_id:
        raise PermissionError("push_check_receipt_actor_mismatch")
    if not _is_pushable_rule_check_receipt(receipt):
        raise ValueError("push_check_receipt_not_eligible")
    if any(
        (_is_push_request(action) or _is_final_adjustment(action))
        and _linked_action_id(action, "rule_check_receipt_action_id")
        == receipt_action_id
        for action in action_list
    ):
        if any(
            _is_final_adjustment(action)
            and _linked_action_id(action, "rule_check_receipt_action_id")
            == receipt_action_id
            for action in action_list
        ):
            raise ValueError("push_check_receipt_not_eligible")
        raise ConflictError("push_check_already_requested")
    return receipt


def require_pending_push_check_request(
    actions: Iterable[AuthoritativeAction],
    *,
    push_request_action_id: str,
) -> AuthoritativeAction:
    action_list = tuple(actions)
    request_action = next(
        (
            action
            for action in action_list
            if action.action_id == push_request_action_id and _is_push_request(action)
        ),
        None,
    )
    if request_action is None:
        raise ValueError("push_check_request_not_found")
    if request_action not in pending_push_check_requests(action_list):
        raise ConflictError("push_check_request_already_decided")
    return request_action


def require_pending_push_check_authorization(
    actions: Iterable[AuthoritativeAction],
    *,
    authorization_action_id: str,
    actor_id: str | None = None,
) -> AuthoritativeAction:
    action_list = tuple(actions)
    authorization = next(
        (
            action
            for action in action_list
            if action.action_id == authorization_action_id
            and _is_push_authorization(action)
        ),
        None,
    )
    if authorization is None:
        raise ValueError("push_check_authorization_not_found")
    if (
        actor_id is not None
        and authorization.structured_action.get("target_actor_id") != actor_id
    ):
        raise PermissionError("push_check_authorization_actor_mismatch")
    if authorization not in pending_push_check_authorizations(action_list):
        raise ConflictError("push_check_authorization_already_consumed")
    return authorization


def rule_check_receipt_by_id(
    actions: Iterable[AuthoritativeAction],
    receipt_action_id: str,
) -> AuthoritativeAction:
    receipt = next(
        (
            action
            for action in actions
            if action.action_id == receipt_action_id
            and _is_rule_check_receipt(action)
        ),
        None,
    )
    if receipt is None:
        raise ValueError("push_check_receipt_not_found")
    return receipt


def effective_rule_check_receipt(
    actions: Iterable[AuthoritativeAction],
    initial_receipt: AuthoritativeAction,
) -> AuthoritativeAction:
    replacement_receipts = [
        action
        for action in actions
        if (_is_pushed_rule_check_receipt(action) or _is_final_adjustment(action))
        and _linked_action_id(action, "rule_check_receipt_action_id")
        == initial_receipt.action_id
    ]
    if len(replacement_receipts) > 1:
        raise ConflictError("rule_check_duplicate_resolution_receipt")
    return replacement_receipts[0] if replacement_receipts else initial_receipt


def has_open_push_check_workflow(
    actions: Iterable[AuthoritativeAction],
) -> bool:
    action_list = tuple(actions)
    return bool(
        pending_push_check_requests(action_list)
        or pending_push_check_authorizations(action_list)
    )


def rebasable_push_check_action_count(
    actions: Iterable[AuthoritativeAction],
) -> int:
    return sum(
        (
            _is_push_request(action)
            or _is_push_decision(action)
            or _is_push_authorization_cancellation(action)
            or _is_pushed_rule_check_receipt(action)
        )
        and _has_no_state_effect(action)
        for action in actions
    )


def _is_rule_check_receipt(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
    )


def _is_pushable_rule_check_receipt(action: AuthoritativeAction) -> bool:
    return _is_rule_check_receipt(action) and push_allowed_for_result(action.structured_action)


def push_allowed_for_result(payload: dict[str, Any]) -> bool:
    return (
        payload.get("check_kind") in {"skill", "attribute"}
        and payload.get("companion_choice") != "delegate"
        and not (payload.get("investigation_rule") == InvestigationRule.WIDE
                 and (payload.get("roll") or {}).get("outcome") == RollOutcome.FUMBLE)
        and not bool(payload.get("success"))
        and not bool(payload.get("pushed"))
        and not bool(payload.get("combat_action_consumed"))
        and not bool(payload.get("chase_action_consumed"))
    )


def _is_push_request(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        == INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE
        and bool(_linked_action_id(action, "rule_check_receipt_action_id"))
    )


def _is_push_decision(action: AuthoritativeAction) -> bool:
    return _is_push_authorization(action) or _is_push_rejection(action)


def _is_push_authorization(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        == KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE
        and bool(_linked_action_id(action, "push_request_action_id"))
    )


def _is_push_authorization_cancellation(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        == KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE
        and bool(_linked_action_id(action, "push_authorization_action_id"))
    )


def _is_push_rejection(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        == KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE
        and bool(_linked_action_id(action, "push_request_action_id"))
    )


def _is_pushed_rule_check_receipt(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        == DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
        and bool(_linked_action_id(action, "push_authorization_action_id"))
    )


def _is_final_adjustment(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        in {DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT}
        and bool(_linked_action_id(action, "rule_check_receipt_action_id"))
    )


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


def _linked_action_id(action: AuthoritativeAction, field: str) -> str:
    return str(action.structured_action.get(field) or "").strip()
