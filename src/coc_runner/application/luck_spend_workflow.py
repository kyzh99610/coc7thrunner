from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    COMPANION_RELIEF_RECEIPT,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
)


@dataclass(frozen=True, slots=True)
class LuckSpendOpportunity:
    receipt: AuthoritativeAction
    luck_cost: int
    original_roll_total: int
    target_value: int


def luck_spend_opportunities(
    actions: Iterable[AuthoritativeAction],
    *,
    actor_id: str | None = None,
) -> tuple[LuckSpendOpportunity, ...]:
    action_list = tuple(actions)
    closed_receipt_ids = _closed_rule_check_receipt_ids(action_list)
    opportunities: list[LuckSpendOpportunity] = []
    for action in action_list:
        opportunity = _build_luck_spend_opportunity(action)
        if opportunity is None:
            continue
        if action.action_id in closed_receipt_ids:
            continue
        if actor_id is not None and action.actor_id != actor_id:
            continue
        opportunities.append(opportunity)
    return tuple(opportunities)


def require_luck_spend_opportunity(
    actions: Iterable[AuthoritativeAction],
    *,
    receipt_action_id: str,
    actor_id: str,
    current_luck: int,
) -> LuckSpendOpportunity:
    action_list = tuple(actions)
    receipt = next(
        (
            action
            for action in action_list
            if action.action_id == receipt_action_id
            and _is_initial_rule_check_receipt(action)
        ),
        None,
    )
    if receipt is None:
        raise ValueError("luck_spend_receipt_not_found")
    if receipt.actor_id != actor_id:
        raise PermissionError("luck_spend_receipt_actor_mismatch")
    opportunity = _build_luck_spend_opportunity(receipt)
    if opportunity is None:
        raise ValueError("luck_spend_receipt_not_eligible")
    if receipt_action_id in _closed_rule_check_receipt_ids(action_list):
        raise ConflictError("luck_spend_receipt_already_resolved")
    if current_luck < opportunity.luck_cost:
        raise ValueError("luck_spend_insufficient_luck")
    return opportunity


def rebasable_luck_spend_action_count(
    actions: Iterable[AuthoritativeAction],
) -> int:
    """Count deterministic Luck receipts that peers may safely rebase around."""

    return sum(_is_luck_spend_receipt(action) for action in actions)


def _build_luck_spend_opportunity(
    action: AuthoritativeAction,
) -> LuckSpendOpportunity | None:
    if not _is_initial_rule_check_receipt(action):
        return None
    payload = action.structured_action
    if (
        payload.get("check_kind") not in {"skill", "attribute"}
        or payload.get("companion_choice") == "delegate"
        or bool(payload.get("success"))
        or bool(payload.get("pushed"))
    ):
        return None
    roll = payload.get("roll")
    if not isinstance(roll, dict) or str(roll.get("outcome") or "") not in {
        "failure", "success", "hard_success", "extreme_success",
    }:
        return None
    roll_total = int(roll.get("total") or 0)
    target_value = int(payload.get("required_target", payload.get("target_value")) or 0)
    luck_cost = roll_total - target_value
    if not 1 <= target_value <= 100 or not 1 <= luck_cost <= 99:
        return None
    return LuckSpendOpportunity(
        receipt=action,
        luck_cost=luck_cost,
        original_roll_total=roll_total,
        target_value=target_value,
    )


def _closed_rule_check_receipt_ids(
    actions: Iterable[AuthoritativeAction],
) -> set[str]:
    return {
        linked_id
        for action in actions
        if (
            _is_luck_spend_receipt(action)
            or action.structured_action.get("type") == COMPANION_RELIEF_RECEIPT
            or _is_push_request(action)
            or _is_pushed_rule_check_receipt(action)
        )
        if (
            linked_id := str(
                action.structured_action.get("rule_check_receipt_action_id") or ""
            ).strip()
        )
    }


def _is_initial_rule_check_receipt(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
    )


def _is_luck_spend_receipt(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        == DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE
        and bool(action.structured_action.get("rule_check_receipt_action_id"))
    )


def _is_push_request(action: AuthoritativeAction) -> bool:
    return (
        action.structured_action.get("type")
        == INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE
        and bool(action.structured_action.get("rule_check_receipt_action_id"))
    )


def _is_pushed_rule_check_receipt(action: AuthoritativeAction) -> bool:
    return (
        action.structured_action.get("type")
        == DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
        and bool(action.structured_action.get("rule_check_receipt_action_id"))
    )
