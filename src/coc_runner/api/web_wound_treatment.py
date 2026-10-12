from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.wound_treatment import METHOD_LABELS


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
) -> str:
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
