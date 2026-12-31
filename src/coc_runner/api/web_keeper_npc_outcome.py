from __future__ import annotations

from html import escape

from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_attitude import npc_attitude_text


def render_keeper_npc_outcome_fields(session: SessionState) -> str:
    if not session.scenario.npcs:
        return ""
    options = ['<option value="">没有</option>']
    for npc in session.scenario.npcs:
        runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
        state = runtime.stance if runtime else npc.initial_attitude
        options.append(
            f'<option value="{escape(npc.npc_id, quote=True)}">'
            f'{escape(npc.name)} · 现在：{escape(npc_attitude_text(state))}</option>'
        )
    return f"""
      <fieldset id="keeper-narration-npc-outcome">
        <legend>人物变化</legend>
        <label>谁登场了，或者变了<select name="npc_outcome_id">{''.join(options)}</select></label>
        <div class="form-stack" data-when="npc_outcome_id!=">
          <div class="field-grid">
            <label>他现在怎样（玩家看得到）<input name="npc_outcome_stance" maxlength="120" placeholder="例如：脱险了，很累，但愿意帮忙" /></label>
            <label>他在哪里<select name="npc_outcome_present"><option value="true">就在这里</option><option value="false">已经走了</option></select></label>
          </div>
          <p class="helper">第一次介绍他，可以不写他怎样。听到这段叙述的人就认识他了。</p>
        </div>
      </fieldset>
    """
