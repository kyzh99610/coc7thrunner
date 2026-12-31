from __future__ import annotations

from html import escape

from coc_runner.api.web_keeper_page import render_keeper_tool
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
        content = "" if can_start else '<p class="empty">还没开始计时。先设好剧情时间。</p>'
        if can_start:
            content += f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/scenario-clock/start">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <div class="field-grid"><label>还剩多少分钟<input type="number" name="deadline_minutes" min="{spec.warning_remaining_minutes + 1}" max="10080" value="{spec.deadline_minutes}" required /></label>
                <label>为什么从现在开始（可以不写）<input name="reason" maxlength="200" /></label></div>
                <input type="hidden" name="clock_start_confirmed" value="true" />
                <button type="submit" class="button-button secondary">开始计时</button>
              </form>
            """
    else:
        if pressure.outcome_timing is not None:
            label = "救得及时" if pressure.outcome_timing == "timely" else "晚了，但补救了"
            guidance = "救援的时间已经记下，之后不会变。"
        elif pressure.expired:
            label, guidance = "时间已经过了", spec.overdue_guidance
        elif pressure.urgent:
            label, guidance = "快没时间了", spec.urgent_guidance
        else:
            label, guidance = "正在计时", "做什么由玩家决定。真的花了时间，再让剧情时间往前走。"
        content = f"""
          <p class="meta-line"><strong>{escape(label)}</strong> · 过了 {pressure.elapsed_minutes} 分钟，还剩 {pressure.remaining_minutes} 分钟</p>
          <p class="helper">{escape(guidance)}</p>
          <p><a href="#keeper-manual-narration">写结果</a> · <a href="#keeper-scenario-resolution">选结局</a></p>
        """
    return render_keeper_tool(spec.title, f"""<section id="keeper-scenario-pressure">
        <p class="helper">剧本里的倒计时，跟着剧情时间走。超时不会自动失败，代价由你决定。</p>{content}</section>
    """, hint="倒计时，只有你看得到", expanded=pressure is not None and pressure.outcome_timing is None)
