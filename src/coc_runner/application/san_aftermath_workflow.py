from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
)


@dataclass(frozen=True, slots=True)
class ActiveSanAftermathResolution:
    action: AuthoritativeAction
    target_actor_id: str
    target_actor_name: str
    aftermath_label: str
    duration_rounds: int
    temporary_condition: str


def build_san_aftermath_condition(
    *,
    aftermath_label: str,
    duration_rounds: int,
) -> str:
    return f"理智后续：{aftermath_label}（{duration_rounds} 回合）"


def active_san_aftermath_resolutions(
    actions: Iterable[AuthoritativeAction],
    *,
    target_actor_id: str | None = None,
) -> tuple[ActiveSanAftermathResolution, ...]:
    action_list = tuple(actions)
    cleared_resolution_ids = {
        str(action.structured_action.get("resolution_action_id") or "")
        for action in action_list
        if _is_san_aftermath_clear(action)
    }
    resolutions: list[ActiveSanAftermathResolution] = []
    for action in action_list:
        resolution = _parse_san_aftermath_resolution(action)
        if resolution is None or action.action_id in cleared_resolution_ids:
            continue
        if target_actor_id is not None and resolution.target_actor_id != target_actor_id:
            continue
        resolutions.append(resolution)
    return tuple(resolutions)


def require_active_san_aftermath_resolution(
    actions: Iterable[AuthoritativeAction],
    *,
    resolution_action_id: str,
) -> ActiveSanAftermathResolution:
    action_list = tuple(actions)
    action = next(
        (item for item in action_list if item.action_id == resolution_action_id),
        None,
    )
    if action is None or _parse_san_aftermath_resolution(action) is None:
        raise ValueError("san_aftermath_resolution_not_found")
    active = next(
        (
            item
            for item in active_san_aftermath_resolutions(action_list)
            if item.action.action_id == resolution_action_id
        ),
        None,
    )
    if active is None:
        raise ConflictError("san_aftermath_resolution_already_cleared")
    return active


def _parse_san_aftermath_resolution(
    action: AuthoritativeAction,
) -> ActiveSanAftermathResolution | None:
    payload = action.structured_action
    if (
        action.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
        or action.actor_type != ActorType.KEEPER
        or payload.get("type") != KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE
    ):
        return None
    target_actor_id = str(payload.get("target_actor_id") or "").strip()
    target_actor_name = str(payload.get("target_actor_name") or "").strip()
    aftermath_label = str(payload.get("aftermath_label") or "").strip()
    temporary_condition = str(payload.get("temporary_condition") or "").strip()
    try:
        duration_rounds = int(payload.get("duration_rounds") or 0)
    except (TypeError, ValueError):
        return None
    if (
        not target_actor_id
        or not target_actor_name
        or not aftermath_label
        or not temporary_condition
        or duration_rounds < 1
    ):
        return None
    return ActiveSanAftermathResolution(
        action=action,
        target_actor_id=target_actor_id,
        target_actor_name=target_actor_name,
        aftermath_label=aftermath_label,
        duration_rounds=duration_rounds,
        temporary_condition=temporary_condition,
    )


def _is_san_aftermath_clear(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.structured_action.get("type")
        == KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE
        and bool(action.structured_action.get("resolution_action_id"))
    )
