from __future__ import annotations

from html import escape

from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_attitude import npc_attitude_text


def render_keeper_npc_outcome_fields(session: SessionState) -> str:
    if not session.scenario.npcs:
        return ""
    options = ['<option value="">不改，只发叙述</option>']
    for npc in session.scenario.npcs:
        runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
        state = runtime.stance if runtime else npc.initial_attitude
        options.append(
            f'<option value="{escape(npc.npc_id, quote=True)}">'
            f'{escape(npc.name)} · 现在：{escape(npc_attitude_text(state))}</option>'
        )
    return f"""
      <fieldset id="keeper-narration-npc-outcome">
        <legend>随叙事同步人物结果（可选）</legend>
        <p class="helper">例如把“被困”改成“已脱险，愿意配合”。第一次见面，态度可以不改。</p>
        <p class="helper">第一次见面、态度没变，就不用先处理别的行动。</p>
        <label>涉及哪个人物<select name="npc_outcome_id">{''.join(options)}</select></label>
        <label class="checkbox-row"><input type="checkbox" name="npc_introduction_only" value="true" /> 只介绍他登场，态度不变</label>
        <p class="helper">玩家会看到他现在的态度，先看看里面有没有秘密。</p>
        <label>收到的人知道他现在怎样<input name="npc_outcome_stance" maxlength="120" placeholder="例如：已脱险，疲惫但愿意配合" /></label>
        <label class="checkbox-row"><input type="checkbox" name="npc_outcome_present" value="true" /> 他在这里（不勾选表示他走了）</label>
        <label class="checkbox-row"><input type="checkbox" name="npc_outcome_confirmed" value="true" /> 把他的状态和这段叙述一起保存，并介绍给看得到的人</label>
        <p class="helper">他的数值和原话要另外改。</p>
      </fieldset>
    """
