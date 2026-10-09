from __future__ import annotations

from html import escape

from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.scenario_beat_outcome import keeper_confirmed_beat_ids
from coc_runner.domain.scenario_pressure import scenario_pressure


def render_keeper_scenario_pressure(session: SessionState) -> str:
    spec = session.scenario.pressure_clock
    if spec is None:
        return ""
    pressure = scenario_pressure(session)
    content = ""
    if pressure is None:
        can_start = (
            session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}
            and session.canonical_state is not None
            and session.canonical_state.world_time_state.clock_configured
            and spec.resolution_beat_id not in keeper_confirmed_beat_ids(session)
        )
        content = '<p class="meta-line">尚未启用。请先设置游戏内时钟，并在调查开始前确认计时窗口。</p>'
        if can_start:
            content += f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/scenario-clock/start">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <label>救援窗口（游戏内分钟）<input type="number" name="deadline_minutes" min="{spec.warning_remaining_minutes + 1}" max="10080" value="{spec.deadline_minutes}" required /></label>
                <label>Keeper 计时依据（仅主持人可见）<input name="reason" maxlength="200" required /></label>
                <label class="checkbox-row"><input type="checkbox" name="clock_start_confirmed" value="true" required /> 我确认从当前游戏内时间开始计时；之后不重置期限</label>
                <button type="submit" class="button-button secondary">开始模组计时</button>
              </form>
            """
    else:
        if pressure.outcome_timing is not None:
            label = "已确认及时救援" if pressure.outcome_timing == "timely" else "已确认逾时补救"
            guidance = "计时结果已随实际救援确认保存，之后推进时间不会改变这次救援的及时性。请按真实结果选择结局。"
        elif pressure.expired:
            label, guidance = "救援窗口已过", spec.overdue_guidance
        elif pressure.urgent:
            label, guidance = "救援窗口临近", spec.urgent_guidance
        else:
            label, guidance = "计时进行中", "继续调查或先行救援由玩家选择；请在实际耗时发生后推进游戏内时间。"
        content = f"""
          <p class="meta-line"><strong>{escape(label)}</strong> · 已经过 {pressure.elapsed_minutes} 分钟 · 剩余 {pressure.remaining_minutes} 分钟</p>
          <p class="helper">{escape(guidance)}</p>
          <p><a href="#keeper-world-time">记录实际经过时间</a> · <a href="#keeper-manual-narration">裁定行动与实际结果</a> · <a href="#keeper-scenario-resolution">选择本局结局</a></p>
        """
    return f"""
      <article id="keeper-scenario-pressure" class="list-card">
        <div class="list-head"><h3>{escape(spec.title)}</h3><span class="tag">Keeper 模组裁定</span></div>
        <p class="helper">这是模组节奏窗口，不是 CoC 通用规则或现实倒计时。默认 {spec.deadline_minutes} 分钟，可在启用前调整；只累计 Keeper 确认的游戏内耗时，页面停留、刷新和 AI 草稿不会耗时。</p>
        <p class="helper">逾时不自动扣数值、杀死 NPC、关闭核心线索或选择结局。逾时救援须在正式叙事中确认补救与代价；具体影响仍用对应控件裁定。本面板与计时依据仅 Keeper 可见。</p>
        {content}
      </article>
    """
