from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode

from pydantic import ValidationError

from coc_runner.domain.models import MagicPointRecoveryRecord, SessionEvent, WoundRecoveryRecord


RECOVERY_CONTROL_RECEIPTS = {
    "keeper-wound-recovery-recorded": (frozenset({"keeper_wound_recovery"}), "伤势恢复已保存"),
    "keeper-magic-point-recovery-recorded": (frozenset({"keeper_magic_point_recovery"}), "魔法值恢复已保存"),
}
_OUTCOMES = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
             "success": "成功", "failure": "失败", "fumble": "大失败"}


def recovery_receipt_lines(payload: dict[str, Any], *, result: str) -> list[str] | None:
    wound = result == "keeper-wound-recovery-recorded"
    if result not in RECOVERY_CONTROL_RECEIPTS:
        return None
    unit, elapsed_key, resource = ("天", "elapsed_days", "hp") if wound else ("小时", "elapsed_hours", "mp")
    keys = (elapsed_key, f"{resource}_before", f"{resource}_recovered", f"{resource}_after")
    if any(type(payload.get(key)) is not int or payload[key] < 0 for key in keys):
        return None
    if payload[elapsed_key] < 1 or payload[keys[3]] - payload[keys[1]] != payload[keys[2]]:
        return None
    lines = [f"当时 {resource.upper()}：{payload[keys[1]]} → {payload[keys[3]]}；恢复 {payload[keys[2]]}；已确认 {payload[elapsed_key]} {unit}。"]
    if "recovery" not in payload:
        lines.append("早期记录未保存详细骰点快照；只显示当时已保存的结果，不从当前人物卡补写。")
    else:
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
            lines.append("每周重伤恢复" if weekly else "普通伤势自然恢复（无恢复检定）")
            for label, roll in (("医学照护", record.medical_skill_roll), ("体质检定", record.constitution_roll)):
                if roll is not None:
                    lines.append(f"{label}：{roll.total}/{roll.target}，{_OUTCOMES.get(roll.outcome.value, roll.outcome.value)}。")
            if record.medical_caregiver_name:
                lines.append(f"当时护理者：{record.medical_caregiver_name}")
            lines.append(f"当时奖惩骰：奖励 {record.bonus_dice}；惩罚 {record.penalty_dice}。")
            if record.recovery_dice_expression:
                lines.append(f"恢复骰：{record.recovery_dice_expression}；出目：{'、'.join(map(str, record.recovery_die_results))}。")
            lines.append(f"当时重伤状态：{'仍为重伤' if record.heavy_wound_after else '无重伤标记'}。")
        else:
            lines.append(f"当时 POW：{record.power}；每小时 {record.recovery_rate_per_hour} MP；自然上限 {record.natural_max_magic_points} MP。")
    if payload.get("world_clock_bound") is True:
        start, end = (payload.get(f"world_time_accounted_{side}_elapsed_minute") for side in ("from", "through"))
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            return None
        lines.append(f"已绑定游戏内时钟：累计第 {start} → {end} 分钟；不会再次消耗这段时间。")
    lines.append("原可见范围不变；回看不会再次恢复、掷骰、推进时钟或调用 AI。")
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
            + urlencode({"demo_result": result, "receipt_event_id": event.event_id})
            + "#keeper-recovery-receipt")
