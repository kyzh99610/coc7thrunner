from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import parse_qsl

from fastapi import Request

from coc_runner.domain.wound_treatment import METHOD_LABELS


TREATMENT_FORM_LIMITS = {
    "operator_id": 80, "expected_state_version": 12, "method": 20, "caregiver_actor_id": 80,
    "injury_age_minutes": 6, "treatment_minutes": 4, "same_day": 5, "stability_elapsed_minutes": 6,
    "dice_source": 6, "roll_total": 3, "healing_roll": 1, "reason": 300,
    "pushed": 5, "cooperative_first_aid": 5, "timing_confirmed": 5, "treatment_confirmed": 5,
    "language_preference": 10,
}


async def read_treatment_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), errors="strict", keep_blank_values=True, max_num_fields=20)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in TREATMENT_FORM_LIMITS or len(value) > TREATMENT_FORM_LIMITS[key] for key, value in pairs
    ):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


def treatment_summary(state: dict[str, Any]) -> str:
    treatment = state.get("wound_treatment") or {}
    rows = []
    if treatment.get("needs_medical_care"):
        rows.append('<p class="helper">只是暂时稳住，还需要医学治疗。</p>')
    if treatment.get("medical_recovery_bonus_available") and state.get("heavy_wound_active"):
        rows.append('<p class="helper">医学治疗成功过，下次每周恢复加 1 个奖励骰。</p>')
    for record in (treatment.get("history") or [])[-3:]:
        rows.append('<p class="helper">' + escape(
            f"{METHOD_LABELS.get(record.get('method'), '治疗')} · {record.get('roll_total')}/{record.get('skill_value')} · "
            f"生命 {record.get('hp_before')} → {record.get('hp_after')} · {'成功' if record.get('success') else '失败'}"
        ) + '</p>')
    return "".join(rows)
