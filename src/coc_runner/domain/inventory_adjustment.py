from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from coc_runner.compat import StrEnum


KEEPER_INVENTORY_ADJUSTMENT_ACTION_TYPE = "keeper_supervised_inventory_adjustment"
COC7_INVENTORY_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · 人物卡/简化卡的随身物品与状态/部位栏"
)
INVENTORY_ADJUSTMENT_HOUSE_RULE_REFERENCE = "house_rules.md · 3, 11.3, 13"
MAX_RUNTIME_INVENTORY_ITEMS = 100


class InventoryAdjustmentOperation(StrEnum):
    ADD = "add"
    REMOVE = "remove"
    TRANSFER = "transfer"


class InventoryAdjustmentValidationError(ValueError):
    def __init__(self, code: str, **context: object) -> None:
        super().__init__(code)
        self.code = code
        self.context = context


@dataclass(frozen=True, slots=True)
class InventoryAdjustmentPlan:
    operation: InventoryAdjustmentOperation
    item_name: str
    primary_add_items: tuple[str, ...]
    primary_remove_items: tuple[str, ...]
    destination_actor_id: str | None
    destination_add_items: tuple[str, ...]


def _matching_inventory_items(
    inventory: Sequence[str],
    item_name: str,
) -> tuple[str, ...]:
    match_key = item_name.casefold()
    return tuple(
        item
        for item in inventory
        if item.strip() and item.strip().casefold() == match_key
    )


def _resolve_single_source_item(
    inventory: Sequence[str],
    item_name: str,
) -> str:
    matches = _matching_inventory_items(inventory, item_name)
    if not matches:
        raise InventoryAdjustmentValidationError(
            "item_missing",
            item_name=item_name,
        )
    if len(matches) > 1:
        raise InventoryAdjustmentValidationError(
            "item_ambiguous",
            item_name=item_name,
        )
    return matches[0]


def plan_inventory_adjustment(
    *,
    operation: InventoryAdjustmentOperation,
    item_name: str,
    primary_actor_id: str,
    primary_inventory: Sequence[str],
    destination_actor_id: str | None,
    destination_inventory: Sequence[str] | None,
) -> InventoryAdjustmentPlan:
    normalized_item = item_name.strip()
    if not normalized_item:
        raise InventoryAdjustmentValidationError("item_blank")
    if len(normalized_item) > 120:
        raise InventoryAdjustmentValidationError("item_too_long", maximum=120)

    normalized_destination = (
        destination_actor_id.strip() if destination_actor_id is not None else None
    )
    if normalized_destination == "":
        normalized_destination = None

    if operation != InventoryAdjustmentOperation.TRANSFER:
        if normalized_destination is not None:
            raise InventoryAdjustmentValidationError("destination_not_allowed")
        if operation == InventoryAdjustmentOperation.ADD:
            matches = _matching_inventory_items(primary_inventory, normalized_item)
            if matches:
                raise InventoryAdjustmentValidationError(
                    "item_exists",
                    item_name=matches[0],
                )
            if len(primary_inventory) >= MAX_RUNTIME_INVENTORY_ITEMS:
                raise InventoryAdjustmentValidationError(
                    "inventory_full",
                    maximum=MAX_RUNTIME_INVENTORY_ITEMS,
                )
            return InventoryAdjustmentPlan(
                operation=operation,
                item_name=normalized_item,
                primary_add_items=(normalized_item,),
                primary_remove_items=(),
                destination_actor_id=None,
                destination_add_items=(),
            )

        source_item = _resolve_single_source_item(
            primary_inventory,
            normalized_item,
        )
        return InventoryAdjustmentPlan(
            operation=operation,
            item_name=source_item.strip(),
            primary_add_items=(),
            primary_remove_items=(source_item,),
            destination_actor_id=None,
            destination_add_items=(),
        )

    if normalized_destination is None:
        raise InventoryAdjustmentValidationError("destination_required")
    if normalized_destination == primary_actor_id:
        raise InventoryAdjustmentValidationError("same_actor_transfer")
    if destination_inventory is None:
        raise InventoryAdjustmentValidationError("destination_missing")

    source_item = _resolve_single_source_item(
        primary_inventory,
        normalized_item,
    )
    canonical_item = source_item.strip()
    destination_matches = _matching_inventory_items(
        destination_inventory,
        canonical_item,
    )
    if destination_matches:
        raise InventoryAdjustmentValidationError(
            "destination_item_exists",
            item_name=destination_matches[0],
        )
    if len(destination_inventory) >= MAX_RUNTIME_INVENTORY_ITEMS:
        raise InventoryAdjustmentValidationError(
            "destination_inventory_full",
            maximum=MAX_RUNTIME_INVENTORY_ITEMS,
        )
    return InventoryAdjustmentPlan(
        operation=operation,
        item_name=canonical_item,
        primary_add_items=(),
        primary_remove_items=(source_item,),
        destination_actor_id=normalized_destination,
        destination_add_items=(canonical_item,),
    )
