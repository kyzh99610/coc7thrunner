from __future__ import annotations

from html import escape

from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_beat_outcome import (
    keeper_confirmed_beat_ids,
    requires_keeper_outcome,
)
from coc_runner.domain.scenario_pressure import scenario_pressure


def render_keeper_beat_outcome_fields(session: SessionState) -> str:
    beats = [beat for beat in session.scenario.beats if requires_keeper_outcome(session, beat)]
    if not beats:
        return ""
    confirmed = keeper_confirmed_beat_ids(session)
    available = {
        *session.progress_state.unlocked_beats,
        *session.progress_state.completed_beats,
        session.progress_state.current_beat,
    }
    options = ['<option value="">不确认剧情节点，仅记录叙事</option>']
    records: list[str] = []
    for beat in beats:
        title = escape(beat.title)
        outcome = beat.keeper_outcome
        if beat.beat_id in confirmed:
            records.append(f"<li>{title}：已由 Keeper 确认实际结果</li>")
            continue
        legacy = beat.beat_id in session.progress_state.completed_beats
        status = "旧记录待人工复核" if legacy else "尚待实际结果确认"
        disabled = " disabled" if beat.beat_id not in available else ""
        if disabled:
            status = "前序调查尚未完成"
        if outcome is not None:
            scene = next(scene for scene in session.scenario.scenes if scene.scene_id == outcome.scene_id)
            if not present_investigators_at_scene(session, outcome.scene_id):
                status = "该场景没有在场调查员"
                disabled = " disabled"
            records.append(f"<li><strong>{title}</strong> · {escape(scene.title)} · {status}"
                           f"<p>仅 Keeper 确认依据：{escape(outcome.keeper_note)}</p></li>")
        options.append(
            f'<option value="{escape(beat.beat_id, quote=True)}"{disabled}>'
            f"{title} · {status}</option>"
        )
    controls = ""
    if len(options) > 1:
        controls = f"""
          <label>要确认的重大剧情结果（可选）
            <select name="confirmed_beat_id">{''.join(options)}</select>
          </label>
          <label class="checkbox-row"><input type="checkbox" name="beat_outcome_confirmed" value="true" /> 我已核对实际行动与结果，确认所选节点已经完成，而不只是发现相关线索</label>
        """
        pressure = scenario_pressure(session)
        if pressure is not None and pressure.expired and pressure.outcome_timing is None:
            controls += """
              <p class="helper">救援窗口已过：不能把求救线索或原有方案当作及时救援。请在叙事中记录真实补救结果。</p>
              <label>逾时补救与代价说明（仅 Keeper 可见）<textarea name="beat_outcome_override_reason" maxlength="600"></textarea></label>
              <label class="checkbox-row"><input type="checkbox" name="beat_outcome_override_confirmed" value="true" /> 我确认已实际完成逾时补救，且在叙事中说明经过与代价；不是自动无代价成功</label>
            """
    return f"""
      <fieldset id="keeper-beat-outcomes">
        <legend>重大剧情结果确认</legend>
        <p class="helper">发现线索不代表已完成对应行动，例如听到求救信号不代表已经救出失踪者。请在下方正式叙事中写明实际经过与结果，再选择节点并单独确认；AI 草稿和公开线索不会代替这次决定。</p>
        <p class="helper">确认会完成对应剧情节点与模组预设的后续条件，但不会自动移动 NPC、改变人物数值或公开未选择的私密内容。可在本次叙事中单独确认同步 NPC 结果，也可使用 NPC 控件另行核对。</p>
        {f'<ul class="meta-list">{"".join(records)}</ul>' if records else ''}
        {controls}
      </fieldset>
    """
