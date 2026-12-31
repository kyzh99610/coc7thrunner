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
        rows.append('<p class="helper">急救只是暂时稳住，还需要医学治疗。</p>')
    if treatment.get("medical_recovery_bonus_available") and state.get("heavy_wound_active"):
        rows.append('<p class="helper">医学治疗成功过，下次每周恢复加 1 个奖励骰。</p>')
    for record in (treatment.get("history") or [])[-3:]:
        rows.append('<p class="helper">已经治疗：' + escape(
            f"{METHOD_LABELS.get(record.get('method'), '治疗')} · {record.get('roll_total')}/{record.get('skill_value')} · "
            f"生命 {record.get('hp_before')} → {record.get('hp_after')} · {'成功' if record.get('success') else '失败'}"
        ) + '</p>')
    return "".join(rows)


def keeper_treatment_form(
    *, session_id: str, actor_id: str, operator_id: str, state_version: int,
    state: dict[str, Any], participants: dict[str, dict[str, Any]], world_time: dict[str, Any],
    session_status: str,
) -> str:
    if session_status not in {"active", "paused"}:
        explanation = ("还没开局，不能治疗。"
                       if session_status == "planned" else "本局已结束。接下来的治疗在下一场进行。")
        return (f'<section id="wound-treatment-{escape(actor_id)}"><h4>伤势治疗 · 急救 / 医学</h4>'
                f'{treatment_summary(state)}<p class="helper">{explanation}</p></section>')
    if state.get("death_confirmed"):
        return ""
    treatment = state.get("wound_treatment") or {}
    now = (int(world_time.get("game_day") or 1) - 1) * 1440 + int(world_time.get("minute_of_day") or 0)
    injury_minute = treatment.get("injured_game_minute")
    clock_bound = bool(world_time.get("clock_configured")) and injury_minute is not None
    timing = (f'<p class="helper">游戏时钟：距受伤 {max(0, now - int(injury_minute))} 分钟。</p>'
              if clock_bound else '<label>受伤后过了多少分钟（剧情时间）<input name="injury_age_minutes" type="number" min="0" max="525600" /></label>')
    options = '<option value="">稳定复查不选治疗者</option>' + "".join(
        f'<option value="{escape(key)}">{escape(str(p.get("display_name") or key))}</option>'
        for key, p in participants.items() if p.get("kind") == "human"
    )
    due = ""
    if treatment.get("temporary_hit_point") and treatment.get("stabilized_game_minute") is not None and world_time.get("clock_configured"):
        elapsed = now - int(treatment["stabilized_game_minute"])
        if elapsed >= int(treatment.get("stability_checked_elapsed_minutes") or 0) + 60:
            due = '<p class="helper">该再看一次伤势了：掷体质，或者完成医学治疗。</p>'
    return f"""
      <section id="wound-treatment-{escape(actor_id)}">
        <h4>伤势治疗 · 急救 / 医学</h4>
        {treatment_summary(state)}{due}
        <p class="helper">急救：受伤一小时内，成功恢复 1 点生命。医学：至少一小时，成功恢复 1D3 点，隔天以后难度变成困难。每次伤各只能成功一次。生命回到一半以上，重伤就解除。</p>
        <p class="helper">战斗中急救会用掉这一轮的行动，成败都算。医学要等战斗结束。</p>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/treat">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{state_version}" />
          <label>处理方式<select name="method"><option value="medicine">医学治疗</option><option value="first_aid">急救</option><option value="stability_check">临时稳定体质复查</option></select></label>
          <label>治疗者<select name="caregiver_actor_id">{options}</select></label>
          {timing}
          <label>用了多少分钟（医学至少 60；急救和复查填 0）<input name="treatment_minutes" type="number" value="60" min="0" max="1440" required /></label>
          <label>是受伤当天开始治的吗<select name="same_day"><option value="true">是</option><option value="false">否，医学需困难成功</option></select></label>
          <label>稳住之后过了多少分钟（没设剧情时间时填）<input name="stability_elapsed_minutes" type="number" min="60" max="525600" /></label>
          <label>怎么掷的<select name="dice_source"><option value="server">系统掷骰</option><option value="table">主持人录入桌面骰</option></select></label>
          <label>桌面 D100 出目（系统骰留空）<input name="roll_total" type="number" min="1" max="100" /></label>
          <label>成功医学的桌面 1D3 出目（系统骰／失败留空）<input name="healing_roll" type="number" min="1" max="3" /></label>
          <label>公开安全的治疗依据／推动风险<input name="reason" minlength="5" maxlength="300" required /></label>
          <label class="checkbox-row"><input type="checkbox" name="pushed" value="true" /> 治疗失败后再试一次（孤注一掷）</label>
          <label class="checkbox-row"><input type="checkbox" name="cooperative_first_aid" value="true" /> 第二名调查员在同一时点协作急救（不能与推动混用）</label>
          <label class="checkbox-row"><input type="checkbox" name="timing_confirmed" value="true" required /> 时间对得上。如果是接着抢救，他撑过了上一轮</label>
          <input type="hidden" name="treatment_confirmed" value="true" />
          <button class="button-button secondary" type="submit">治疗</button>
        </form>
      </section>
    """
