from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode

from pydantic import ValidationError

from coc_runner.domain.models import MagicPointRecoveryRecord, SessionEvent, WoundRecoveryRecord


RECOVERY_CONTROL_RECEIPTS = {
    "keeper-wound-recovery-recorded": (frozenset({"keeper_wound_recovery"}), "休养之后"),
    "keeper-magic-point-recovery-recorded": (frozenset({"keeper_magic_point_recovery"}), "休息之后"),
}
_OUTCOMES = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
             "success": "成功", "failure": "失败", "fumble": "大失败"}


def recovery_receipt_lines(payload: dict[str, Any], *, result: str) -> list[str] | None:
    wound = result == "keeper-wound-recovery-recorded"
    if result not in RECOVERY_CONTROL_RECEIPTS:
        return None
    elapsed_key, resource = ("elapsed_days", "hp") if wound else ("elapsed_hours", "mp")
    keys = (elapsed_key, f"{resource}_before", f"{resource}_recovered", f"{resource}_after")
    if any(type(payload.get(key)) is not int or payload[key] < 0 for key in keys):
        return None
    if payload[elapsed_key] < 1 or payload[keys[3]] - payload[keys[1]] != payload[keys[2]]:
        return None
    lines: list[str] = []
    if "recovery" in payload:
        raw = payload["recovery"]
        if not isinstance(raw, dict) or not raw.get("recovery_id"):
            return None
        try:
            record = WoundRecoveryRecord.model_validate(raw) if wound else MagicPointRecoveryRecord.model_validate(raw)
        except ValidationError:
            return None
        if (record.recovery_id != payload.get("recovery_id")
                or any(getattr(record, key) != payload[key] for key in keys)
                or record.world_clock_bound != payload.get("world_clock_bound")
                or any(getattr(record, key) != payload.get(key) for key in (
                    "world_time_accounted_from_elapsed_minute", "world_time_accounted_through_elapsed_minute"))):
            return None
        if isinstance(record, WoundRecoveryRecord):
            if record.track.value != payload.get("track"):
                return None
            weekly = record.track.value == "major_weekly"
            if weekly and record.constitution_roll is None:
                return None
            for label, roll in (("医学照护", record.medical_skill_roll), ("体质检定", record.constitution_roll)):
                if roll is not None:
                    who = f"（{record.medical_caregiver_name}）" if label == "医学照护" and record.medical_caregiver_name else ""
                    lines.append(f"{label}{who}：{roll.total}/{roll.target}，{_OUTCOMES.get(roll.outcome.value, roll.outcome.value)}。")
            dice = [f"{count} 个{name}" for count, name in ((record.bonus_dice, "奖励骰"), (record.penalty_dice, "惩罚骰")) if count]
            if dice:
                lines.append(f"体质检定有{'、'.join(dice)}。")
            if record.recovery_dice_expression:
                lines.append(f"恢复骰 {record.recovery_dice_expression}：{'、'.join(map(str, record.recovery_die_results))}。")
    if payload.get("world_clock_bound") is True:
        start, end = (payload.get(f"world_time_accounted_{side}_elapsed_minute") for side in ("from", "through"))
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            return None
    return lines


def recovery_receipt_href(session_id: str, event: SessionEvent) -> str | None:
    if (event.event_type.value != "manual_action" or event.actor_type.value != "keeper"
            or not event.is_authoritative):
        return None
    payload = event.structured_payload or {}
    control_type = payload.get("control_type")
    if not isinstance(control_type, str):
        return None
    result = next((key for key, (types, _) in RECOVERY_CONTROL_RECEIPTS.items()
                   if control_type in types), None)
    if result is None or recovery_receipt_lines(payload, result=result) is None:
        return None
    return (f"/app/sessions/{quote(session_id, safe='')}/keeper?"
            + urlencode({"done": result, "receipt_event_id": event.event_id})
            + "#keeper-recovery-receipt")
