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
        content = '<p class="meta-line">还没开始计时。先设好游戏里的时间。</p>'
        if can_start:
            content += f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/scenario-clock/start">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <label>还有多少时间救援（游戏里的分钟）<input type="number" name="deadline_minutes" min="{spec.warning_remaining_minutes + 1}" max="10080" value="{spec.deadline_minutes}" required /></label>
                <label>为什么从现在开始计时（只有主持人看得到）<input name="reason" maxlength="200" required /></label>
                <input type="hidden" name="clock_start_confirmed" value="true" />
                <button type="submit" class="button-button secondary">开始计时</button>
              </form>
            """
    else:
        if pressure.outcome_timing is not None:
            label = "救得及时" if pressure.outcome_timing == "timely" else "晚了，但补救了"
            guidance = "救援的时间已经记下，之后不会变。"
        elif pressure.expired:
            label, guidance = "救援窗口已过", spec.overdue_guidance
        elif pressure.urgent:
            label, guidance = "救援窗口临近", spec.urgent_guidance
        else:
            label, guidance = "计时进行中", "先查还是先救，由玩家决定。真的花了时间，再让剧情时间往前走。"
        content = f"""
          <p class="meta-line"><strong>{escape(label)}</strong> · 已经过 {pressure.elapsed_minutes} 分钟 · 剩余 {pressure.remaining_minutes} 分钟</p>
          <p class="helper">{escape(guidance)}</p>
          <p><a href="#keeper-world-time">记录实际经过时间</a> · <a href="#keeper-manual-narration">处理行动和结果</a> · <a href="#keeper-scenario-resolution">选择本局结局</a></p>
        """
    return f"""
      <article id="keeper-scenario-pressure" class="list-card">
        <div class="list-head"><h3>{escape(spec.title)}</h3><span class="tag">只给主持人</span></div>
        <p class="helper">剧本里的倒计时，默认 {spec.deadline_minutes} 分钟，按游戏里的时间走。超时也不会自动失败，代价由你决定。</p>
        {content}
      </article>
    """
