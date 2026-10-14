from __future__ import annotations

from html import escape
from typing import Any


def render_keeper_chase_exits(session_id: str, snapshot: dict[str, Any]) -> str:
    chase = snapshot.get('chase_context') or {}
    if chase.get('status') not in {'setup', 'active'}:
        return ''
    if (snapshot.get('player_turn_status') or {}).get('chase_investigation_pending'):
        return '<p class="helper">先完成追逐操作的指定检定与后果裁定，再确认个人退出。</p>'
    if (chase.get('pending_investigator_npc_melee_attack')
            or chase.get('pending_investigator_npc_firearm_attack')
            or any(state.get('pending_damage_context') for state in (snapshot.get('character_states') or {}).values())):
        return '<p class="helper">先完成追逐攻击回应或待处理伤害，再确认个人退出。</p>'
    withdrawn = set(chase.get('withdrawn_actor_ids') or [])
    forms = []
    for entry in chase.get('pursuers') or []:
        actor = str(entry['actor_id'])
        if actor in withdrawn:
            continue
        forms.append(f'''<details class="subsection"><summary>确认 {escape(str(entry['display_name']))} 退出追逐</summary>
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/participant-exit">
            <input type="hidden" name="operator_id" value="{escape(str(snapshot.get('keeper_id') or ''), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot.get('state_version') or 0)}">
            <input type="hidden" name="chase_id" value="{escape(str(chase.get('chase_id') or ''), quote=True)}">
            <input type="hidden" name="actor_id" value="{escape(actor, quote=True)}">
            <label>退出原因与后果（仅本人和 Keeper 可见）<textarea name="reason" maxlength="200" rows="2" required></textarea></label>
            <label class="checkbox-row"><input type="checkbox" name="exit_confirmed" value="true" required>我已核对玩家意愿、离席或失能状态与退出后果，确认只停止此人的追逐参与</label>
            <button class="button-button secondary" type="submit">确认此人退出追逐</button>
          </form></details>''')
    return ('<section id="keeper-chase-participant-exits"><h4>个人退出追逐</h4>'
            '<p>有人离席、负伤或决定停止追逐时，只停止这名成员，其他人可以继续。退出不是成功脱身、被捕或瞬移；具体处境与后果仍须分别裁定。</p>'
            '<p class="helper">保留原骰点、位置、延误与历史，不恢复行动点或人物资源。本场不能重新加入；无人仍可参与时仅中止追逐，不替任何人决定结局。</p>'
            + ''.join(forms) + '</section>')
