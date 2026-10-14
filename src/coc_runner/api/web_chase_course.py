from __future__ import annotations

from html import escape
from typing import Any


def chase_obstacle_summary(chase: dict[str, Any]) -> str:
    obstacles = chase.get('obstacles') or []
    if not obstacles:
        return f"{chase.get('obstacle_label') or '—'} · {chase.get('difficulty') or 'regular'}"
    return '；'.join(f"{o['label']} · {o['kind']} · 位置 {o['position']} · 难度 {o['difficulty']}"
                     + (' · 已移除' if o.get('removed') else '') for o in obstacles)


def render_keeper_chase_course(session_id: str, snapshot: dict[str, Any]) -> str:
    chase = snapshot.get('chase_context') or {}
    if chase.get('rules_profile') != 'positioned_coc7' or chase.get('status') != 'active':
        return ''
    blocked = (snapshot.get('status') != 'active'
               or (snapshot.get('player_turn_status') or {}).get('chase_investigation_pending')
               or chase.get('pending_investigator_npc_melee_attack')
               or chase.get('pending_investigator_npc_firearm_attack')
               or any(s.get('pending_damage_context') for s in (snapshot.get('character_states') or {}).values()))
    parts = ['<section id="keeper-chase-course"><h4>场地要素处置</h4>'
             '<p>翻过障碍只表示该调查员通过，不代表门已打开。只有桌面上实际开门、移走路障或排除险境后，'
             '才确认全体后续通过不再检定它。不会自动扣减或返还 AP、移动人物、结算伤害或收束声明。</p>'
             '<p>规则依据：核心规则书第七章障碍与移除（PDF p119-120）。已经花费的 AP、延迟与旧回执保持原样。</p>']
    if blocked:
        parts.append('<p>请先恢复进行中的会话，并完成待执行追逐操作、后果裁定或攻击伤害结算，再处置场地。</p>')
    else:
        for obstacle in chase.get('obstacles') or []:
            if obstacle.get('removed'):
                continue
            parts.append(f'''<form method="post" class="list-card form-stack"
                action="/app/sessions/{escape(session_id, quote=True)}/keeper/chase/obstacle/remove">
                <h5>{escape(obstacle['label'])} · 位置 {int(obstacle['position'])}</h5>
                <input type="hidden" name="operator_id" value="{escape(snapshot['keeper_id'], quote=True)}">
                <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
                <input type="hidden" name="chase_id" value="{escape(chase['chase_id'], quote=True)}">
                <input type="hidden" name="obstacle_id" value="{escape(obstacle['obstacle_id'], quote=True)}">
                <label>处置依据（仅 Keeper 可见）<textarea name="reason" maxlength="300" required></textarea></label>
                <label><input type="checkbox" name="removal_confirmed" value="true" required>
                    我确认此场地要素已被移除，而不只是某人成功越过</label>
                <button type="submit">确认移除场地要素</button></form>''')
    return ''.join(parts) + '</section>'
