from __future__ import annotations

from html import escape

from coc_runner.domain.models import SessionState


def render_keeper_npc_outcome_fields(session: SessionState) -> str:
    if not session.scenario.npcs:
        return ""
    options = ['<option value="">不更新 NPC，仅保存叙事</option>']
    for npc in session.scenario.npcs:
        runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
        state = runtime.stance if runtime else npc.initial_attitude
        options.append(
            f'<option value="{escape(npc.npc_id, quote=True)}">'
            f'{escape(npc.name)} · 当前：{escape(state)}</option>'
        )
    return f"""
      <fieldset id="keeper-narration-npc-outcome">
        <legend>随叙事同步 NPC 结果（可选）</legend>
        <p class="helper">例如救援后将“被困”改为“已脱险，愿意配合”。只有明确选人、填写状态并确认才会更新；不从文字或 AI 草稿猜测结果。</p>
        <p class="helper">首次向当前地点的调查员介绍尚未公开的 NPC，且保持原态度时，可保留未决声明继续交谈；不会替他们结清行动。其他地点的普通人物提醒仍保留，不阻挡首次介绍；本地、全局与规则后续提示仍须处理。实质状态变化、救援结果与剧情确认仍需先处理对应流程。</p>
        <label>本次涉及的 NPC<select name="npc_outcome_id">{''.join(options)}</select></label>
        <label>本次接收者可知的状态 / 态度<input name="npc_outcome_stance" maxlength="120" placeholder="例如：已脱险，疲惫但愿意配合" /></label>
        <label class="checkbox-row"><input type="checkbox" name="npc_outcome_present" value="true" /> 该 NPC 实际位于 Keeper 当前地点（不勾选表示离场，不会移动调查员）</label>
        <label class="checkbox-row"><input type="checkbox" name="npc_outcome_confirmed" value="true" /> 我确认将此状态和本次叙事一起保存，并向本次接收者介绍该 NPC；已认识此人的调查员不能被漏掉</label>
        <p class="helper">叙事与 NPC 状态同成同败，重启后仍保留。不修改 HP、死亡、SAN、时钟或证言；具体数值与 NPC 原话仍需对应控件确认。仅 Keeper 可见的结果不会介绍给玩家。</p>
      </fieldset>
    """
