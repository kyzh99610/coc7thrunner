from __future__ import annotations

from html import escape
from typing import Any, Mapping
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
        raise ValueError("请使用主持台的伤势治疗表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise ValueError("治疗表单过长，未提交治疗。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), errors="strict", keep_blank_values=True, max_num_fields=20)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("治疗表单编码或字段数量无效。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in TREATMENT_FORM_LIMITS or len(value) > TREATMENT_FORM_LIMITS[key] for key, value in pairs
    ):
        raise ValueError("治疗表单含重复、不支持或过长字段，未提交治疗。")
    return dict(pairs)


def render_treatment_working_copy(
    snapshot: Mapping[str, Any], working_copy: tuple[str, Mapping[str, str]] | None,
) -> str:
    if working_copy is None:
        return ""
    actor_id, values = working_copy
    people = {str(p["actor_id"]): str(p.get("display_name") or p["actor_id"])
              for p in snapshot.get("participants") or []}
    if actor_id not in people:
        return ""
    labels = {
        "expected_state_version": "原提交版本", "method": "处理方式", "caregiver_actor_id": "原选治疗者",
        "injury_age_minutes": "距受伤分钟数", "treatment_minutes": "完整治疗分钟数",
        "same_day": "受伤当天开始", "stability_elapsed_minutes": "稳定后累计分钟数",
        "dice_source": "骰点来源", "roll_total": "原填桌面 D100", "healing_roll": "原填医学 1D3",
        "reason": "原填写治疗依据／推动风险", "pushed": "原提交推动选择",
        "cooperative_first_aid": "原提交协作急救选择",
    }
    def display(key: str, value: str) -> str:
        if key == "method":
            return METHOD_LABELS.get(value, value)
        if key == "caregiver_actor_id":
            return people.get(value, value)
        if key == "dice_source":
            return {"server": "系统掷骰", "table": "桌面骰"}.get(value, value)
        if key in {"same_day", "pushed", "cooperative_first_aid"}:
            return {"true": "是", "false": "否"}.get(value, value)
        return value

    rows = "".join(
        f'<dt>{label}</dt><dd style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(display(key, value))}</dd>'
        for key, label in labels.items()
        if isinstance((value := values.get(key)), str) and value and len(value) <= TREATMENT_FORM_LIMITS[key]
    )
    return (
        '<article id="wound-treatment-working-copy" class="list-card" role="status" style="grid-column:1/-1">'
        f'<h3>未提交的治疗记录 · {escape(people[actor_id])}</h3>'
        '<p>此次治疗没有保存。填写副本仅留在本页，不是正式骰点或治疗回执，也不会自动重发。</p>'
        f'<p>当前版本：{int(snapshot.get("state_version") or 0)}。请先核对最新伤势、治疗者和游戏时间；'
        '新表单不自动沿用旧出目、推动选择或确认勾选。刷新或离开前，可自行保留需要的文字。</p>'
        f'<dl>{rows}</dl></article>'
    )


def treatment_summary(state: dict[str, Any]) -> str:
    treatment = state.get("wound_treatment") or {}
    rows = []
    if treatment.get("needs_medical_care"):
        rows.append('<p class="helper">急救只临时稳定：这 1 HP 不是已完成治疗，仍需医学；每小时由 Keeper 复查，不自动判死。</p>')
    if treatment.get("medical_recovery_bonus_available") and state.get("heavy_wound_active"):
        rows.append('<p class="helper">成功医学已为下一次每周重伤恢复准备医学奖励骰；结算一次后消费。</p>')
    for record in (treatment.get("history") or [])[-3:]:
        rows.append('<p class="helper">已保存治疗：' + escape(
            f"{METHOD_LABELS.get(record.get('method'), '治疗')} · {record.get('roll_total')}/{record.get('skill_value')} · "
            f"HP {record.get('hp_before')} → {record.get('hp_after')} · {'成功' if record.get('success') else '失败'}"
        ) + '</p>')
    return "".join(rows)


def keeper_treatment_form(
    *, session_id: str, actor_id: str, operator_id: str, state_version: int,
    state: dict[str, Any], participants: dict[str, dict[str, Any]], world_time: dict[str, Any],
    session_status: str,
) -> str:
    if session_status not in {"active", "paused"}:
        explanation = ("本局尚未开始；请先在会话控制中开始本局，再确认实际治疗。"
                       if session_status == "planned" else "本局已结束；伤势记录保留，后续治疗请在下一场进行。")
        return (f'<section id="wound-treatment-{escape(actor_id)}"><h4>伤势治疗 · 急救 / 医学</h4>'
                f'{treatment_summary(state)}<p class="helper">{explanation}</p></section>')
    if state.get("death_confirmed"):
        return ""
    treatment = state.get("wound_treatment") or {}
    now = (int(world_time.get("game_day") or 1) - 1) * 1440 + int(world_time.get("minute_of_day") or 0)
    injury_minute = treatment.get("injured_game_minute")
    clock_bound = bool(world_time.get("clock_configured")) and injury_minute is not None
    timing = (f'<p class="helper">游戏时钟：距受伤 {max(0, now - int(injury_minute))} 分钟；不能改写时间锚点。</p>'
              if clock_bound else '<label>距受伤的游戏内分钟数（旧伤势由 Keeper 确认）<input name="injury_age_minutes" type="number" min="0" max="525600" /></label>')
    options = '<option value="">稳定复查不选治疗者</option>' + "".join(
        f'<option value="{escape(key)}">{escape(str(p.get("display_name") or key))}</option>'
        for key, p in participants.items() if p.get("kind") == "human"
    )
    due = ""
    if treatment.get("temporary_hit_point") and treatment.get("stabilized_game_minute") is not None and world_time.get("clock_configured"):
        elapsed = now - int(treatment["stabilized_game_minute"])
        if elapsed >= int(treatment.get("stability_checked_elapsed_minutes") or 0) + 60:
            due = '<p class="helper">临时稳定已到复查时点：由 Keeper 结算体质复查或完成医学；页面不会自动恶化、扣 HP 或判死。</p>'
    return f"""
      <section id="wound-treatment-{escape(actor_id)}">
        <h4>伤势治疗 · 急救 / 医学</h4>
        {treatment_summary(state)}{due}
        <p class="helper">急救在受伤一小时内成功恢复 1 HP（濒死抢救例外）；医学完整治疗至少一小时，成功恢复 1D3 HP，非受伤当天开始须困难成功。每次伤势各只能成功治疗一次；新伤害才开启新的治疗记录。HP 达到上限一半后解除重伤。</p>
        <p class="helper">战斗现场的急救只能在治疗者尚未使用的行动位结算；成功或失败均消耗本次完整行动。先处理待回应的攻击与伤害。撤离到别处后的急救不消耗留守者行动；医学仍须先结束战斗并完成疗程。</p>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/treat">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{state_version}" />
          <label>处理方式<select name="method"><option value="medicine">医学治疗</option><option value="first_aid">急救</option><option value="stability_check">临时稳定体质复查</option></select></label>
          <label>治疗者<select name="caregiver_actor_id">{options}</select></label>
          {timing}
          <label>本次完整治疗分钟数（医学至少 60；急救／复查填 0）<input name="treatment_minutes" type="number" value="60" min="0" max="1440" required /></label>
          <label>是否在受伤当天开始治疗<select name="same_day"><option value="true">是</option><option value="false">否，医学需困难成功</option></select></label>
          <label>自临时稳定起累计分钟数（未设置时钟时复查填写）<input name="stability_elapsed_minutes" type="number" min="60" max="525600" /></label>
          <label>骰点来源<select name="dice_source"><option value="server">系统掷骰</option><option value="table">Keeper 录入桌面骰</option></select></label>
          <label>桌面 D100 出目（系统骰留空）<input name="roll_total" type="number" min="1" max="100" /></label>
          <label>成功医学的桌面 1D3 出目（系统骰／失败留空）<input name="healing_roll" type="number" min="1" max="3" /></label>
          <label>公开安全的治疗依据／推动风险<input name="reason" minlength="5" maxlength="300" required /></label>
          <label class="checkbox-row"><input type="checkbox" name="pushed" value="true" /> 普通治疗失败后明确推动；失败后果另行裁定</label>
          <label class="checkbox-row"><input type="checkbox" name="cooperative_first_aid" value="true" /> 第二名调查员在同一时点协作急救（不能与推动混用）</label>
          <label class="checkbox-row"><input type="checkbox" name="timing_confirmed" value="true" required /> Keeper 确认游戏内时间；医学疗程完整，抢救重试前已确认上一轮仍存活</label>
          <label class="checkbox-row"><input type="checkbox" name="treatment_confirmed" value="true" required /> Keeper 明确结算；严重后果和死亡不会自动生效</label>
          <button class="button-button secondary" type="submit">结算伤势治疗</button>
        </form>
      </section>
    """
