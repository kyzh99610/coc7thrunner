from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE = (
    "keeper_supervised_character_state_adjustment"
)

COC7_CHARACTER_STATE_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 人物当前 HP / SAN / MP / Luck 与 Keeper 裁定"
)
COC7_CHARACTER_STATE_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · 状态、理智、魔法、幸运与自定义状态字段"
)
CHARACTER_STATE_ADJUSTMENT_HOUSE_RULE_REFERENCE = (
    "house_rules.md · 3, 8.3, 11.1, 11.3, 13"
)

MANAGED_WOUND_STATUS_LABELS = frozenset({"重伤", "已死亡"})
MANAGED_WOUND_TEMPORARY_CONDITION_LABELS = frozenset(
    {"昏迷", "濒死", "已稳定", "短时可救"}
)
MANAGED_SAN_AFTERMATH_PREFIX = "理智后续："
MANAGED_WOUND_STATE_FIELDS = (
    "heavy_wound_active",
    "is_unconscious",
    "is_dying",
    "is_stable",
    "rescue_window_open",
    "death_confirmed",
)


def character_state_label_is_reserved(label: str) -> bool:
    normalized = label.strip()
    return (
        normalized in MANAGED_WOUND_STATUS_LABELS
        or normalized in MANAGED_WOUND_TEMPORARY_CONDITION_LABELS
        or normalized.startswith(MANAGED_SAN_AFTERMATH_PREFIX)
    )


class CharacterStateAdjustmentValidationError(ValueError):
    def __init__(self, code: str, **context: object) -> None:
        super().__init__(code)
        self.code = code
        self.context = context


@dataclass(frozen=True, slots=True)
class CharacterStateAdjustmentPlan:
    changed_fields: tuple[str, ...]
    current_hit_points: int | None
    current_magic_points: int | None
    current_sanity: int | None
    current_luck: int | None
    add_status_effect: str | None
    remove_status_effect: str | None
    add_temporary_condition: str | None
    remove_temporary_condition: str | None


def plan_character_state_adjustment(
    *,
    current_hit_points: int,
    max_hit_points: int,
    current_magic_points: int,
    max_magic_points: int,
    current_sanity: int,
    maximum_sanity: int,
    current_luck: int,
    status_effects: Sequence[str],
    temporary_conditions: Sequence[str],
    target_hit_points: int,
    target_magic_points: int,
    target_sanity: int,
    target_luck: int,
    add_status_effect: str | None,
    remove_status_effect: str | None,
    add_temporary_condition: str | None,
    remove_temporary_condition: str | None,
    hp_change_blocked_by_pending_damage: bool,
    hp_change_blocked_by_wound_workflow: bool,
    san_change_blocked_by_pending_check: bool,
) -> CharacterStateAdjustmentPlan:
    if target_hit_points > max_hit_points:
        raise CharacterStateAdjustmentValidationError(
            "hp_above_max",
            maximum=max_hit_points,
        )
    if target_magic_points > max_magic_points:
        raise CharacterStateAdjustmentValidationError(
            "mp_above_max",
            maximum=max_magic_points,
        )
    if target_sanity > maximum_sanity:
        raise CharacterStateAdjustmentValidationError(
            "san_above_max",
            maximum=maximum_sanity,
        )

    hp_changed = target_hit_points != current_hit_points
    san_changed = target_sanity != current_sanity
    if hp_changed and hp_change_blocked_by_pending_damage:
        raise CharacterStateAdjustmentValidationError("pending_damage")
    if hp_changed and hp_change_blocked_by_wound_workflow:
        raise CharacterStateAdjustmentValidationError("wound_workflow_active")
    if hp_changed and target_hit_points == 0:
        raise CharacterStateAdjustmentValidationError(
            "zero_hp_requires_wound_workflow"
        )
    if san_changed and san_change_blocked_by_pending_check:
        raise CharacterStateAdjustmentValidationError("pending_san")

    labels = (
        add_status_effect,
        remove_status_effect,
        add_temporary_condition,
        remove_temporary_condition,
    )
    reserved_label = next(
        (
            label
            for label in labels
            if label is not None and character_state_label_is_reserved(label)
        ),
        None,
    )
    if reserved_label is not None:
        raise CharacterStateAdjustmentValidationError(
            "reserved_label",
            label=reserved_label,
        )
    if add_status_effect is not None and add_status_effect == remove_status_effect:
        raise CharacterStateAdjustmentValidationError("same_status_operation")
    if (
        add_temporary_condition is not None
        and add_temporary_condition == remove_temporary_condition
    ):
        raise CharacterStateAdjustmentValidationError("same_condition_operation")
    if add_status_effect is not None and add_status_effect in status_effects:
        raise CharacterStateAdjustmentValidationError(
            "status_exists",
            label=add_status_effect,
        )
    if remove_status_effect is not None and remove_status_effect not in status_effects:
        raise CharacterStateAdjustmentValidationError(
            "status_missing",
            label=remove_status_effect,
        )
    if (
        add_temporary_condition is not None
        and add_temporary_condition in temporary_conditions
    ):
        raise CharacterStateAdjustmentValidationError(
            "condition_exists",
            label=add_temporary_condition,
        )
    if (
        remove_temporary_condition is not None
        and remove_temporary_condition not in temporary_conditions
    ):
        raise CharacterStateAdjustmentValidationError(
            "condition_missing",
            label=remove_temporary_condition,
        )

    changed_fields: list[str] = []
    if hp_changed:
        changed_fields.append("current_hit_points")
    if target_magic_points != current_magic_points:
        changed_fields.append("current_magic_points")
    if san_changed:
        changed_fields.append("current_sanity")
    if target_luck != current_luck:
        changed_fields.append("current_luck")
    if add_status_effect is not None or remove_status_effect is not None:
        changed_fields.append("status_effects")
    if add_temporary_condition is not None or remove_temporary_condition is not None:
        changed_fields.append("temporary_conditions")
    if not changed_fields:
        raise CharacterStateAdjustmentValidationError("unchanged")

    return CharacterStateAdjustmentPlan(
        changed_fields=tuple(changed_fields),
        current_hit_points=target_hit_points if hp_changed else None,
        current_magic_points=(
            target_magic_points
            if target_magic_points != current_magic_points
            else None
        ),
        current_sanity=target_sanity if san_changed else None,
        current_luck=target_luck if target_luck != current_luck else None,
        add_status_effect=add_status_effect,
        remove_status_effect=remove_status_effect,
        add_temporary_condition=add_temporary_condition,
        remove_temporary_condition=remove_temporary_condition,
    )
