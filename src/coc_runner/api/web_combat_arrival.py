from __future__ import annotations

from html import escape
from typing import Any


def render_keeper_combat_arrivals(session_id: str, snapshot: dict[str, Any]) -> str:
    combat = snapshot.get('combat_context') or {}
    if combat.get('status') != 'active':
        return ''
    if (any(combat.get(field) for field in ('pending_npc_attack', 'pending_npc_fighting_maneuver',
            'pending_investigator_npc_melee_attack', 'pending_investigator_npc_fighting_maneuver'))
            or (snapshot.get('player_turn_status') or {}).get('combat_investigation_pending')):
        return '<p class="helper">先处理当前攻击回应、伤害或调查后果，再确认增援入场。</p>'
    participants = snapshot.get('participants') or []
    states = snapshot.get('character_states') or {}
    attendance = snapshot.get('participant_attendance') or {}
    if any(state.get('pending_damage_context') for state in states.values()):
        return '<p class="helper">先结算待处理伤害，再确认增援入场。</p>'
    names = {p['npc_id']: p['name'] for p in (snapshot.get('scenario') or {}).get('npcs') or []}
    scene = snapshot.get('current_scene') or {}
    turn = snapshot.get('player_turn_status') or {}
    forms: list[str] = []
    for participant in participants:
        actor = str(participant['actor_id'])
        state = states.get(actor) or {}
        if (participant.get('kind') != 'human' or actor in (combat.get('participant_actor_ids') or [])
                or state.get('current_hit_points', 0) == 0 or state.get('is_unconscious')
                or state.get('is_dying') or state.get('death_confirmed')
                or (attendance.get(actor) or {}).get('status', 'present') != 'present'):
            continue
        dexterity = int(((participant.get('character') or {}).get('attributes') or {}).get('dexterity') or 0)
        ties = [entry for entry in combat.get('turn_order') or [] if entry['dexterity'] == dexterity]
        tie_options = ''.join(f'<option value="{escape(entry["actor_id"], quote=True)}">排在 {escape(entry["display_name"])} 之前</option>'
                              for entry in ties)
        sources = ''.join(
            f'<label class="checkbox-row"><input type="checkbox" name="resolve_player_action__{escape(source["action_id"], quote=True)}" value="true">{escape(source["text"])}</label>'
            for source in turn.get('pending_actions') or [] if source['actor_id'] == actor)
        distances = ''.join(
            f'<label>到 {escape(names.get(npc_id, npc_id))} 的距离（英尺）<input type="number" name="arrival_npc_distance__{escape(npc_id, quote=True)}" min="0" max="12000" required></label>'
            for npc_id in combat.get('selected_npc_ids') or [])
        tie_fields = (f'<label>同敏捷先后<select name="tie_before_actor_id"><option value="">同敏捷组末尾</option>{tie_options}</select></label>'
                      '<label class="checkbox-row"><input type="checkbox" name="tie_order_confirmed" value="true" required>已按战斗技能核对同敏捷先后，并确认所选位置</label>') if ties else ''
        origin = (snapshot.get('investigator_scenes') or {}).get(actor, scene)
        forms.append(f'''<details class="subsection"><summary>确认 {escape(participant['display_name'])} 增援入场</summary>
          <p>当前所在：{escape(str(origin.get('title') or '已登记地点'))} · 敏捷 {dexterity}。只处理此调查员，不移动同伴。</p>
          {f'<p class="helper">先前寻找掩护仍欠 {int(combat["departed_action_debts"][actor])} 次行动；入场后按顺序跳过，不会因离场清零。</p>' if actor in (combat.get('departed_action_debts') or {}) else ''}
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/combat/arrive">
            <input type="hidden" name="operator_id" value="{escape(str(snapshot.get('keeper_id') or ''), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot.get('state_version') or 0)}">
            <input type="hidden" name="actor_id" value="{escape(actor, quote=True)}">
            <input type="hidden" name="target_scene_id" value="{escape(str(scene.get('scene_id') or ''), quote=True)}">
            <label>首次行动时机<select name="arrival_timing"><option value="next_round">下一轮起按顺序行动</option><option value="remaining_round">本轮尚未经过的行动位</option></select></label>
            <p class="helper">到达时机与路上耗费由 Keeper 裁定。已经过的行动位不会重放；本轮已撤离或被救出的角色只能从下一轮起行动。不会自动经过游戏时间或恢复资源。</p>
            {tie_fields}{distances}
            <label class="checkbox-row"><input type="checkbox" name="npc_introductions_confirmed" value="true">确认向来者介绍当前对手的公开身份；不共享旧证言、离场期间事件或 Keeper 秘密</label>
            <fieldset><legend>随入场收束此调查员的待处理声明（若有必须核对）</legend>{sources or '<p>此调查员没有待处理声明。</p>'}</fieldset>
            <label>入场者可见的地点名称（隐藏地点必填）<input name="public_title" maxlength="120"></label>
            <label>入场者可见的环境（隐藏地点必填）<textarea name="public_summary" maxlength="600" rows="2"></textarea></label>
            <label>入场说明（仅此调查员与 Keeper 可见）<textarea name="reason" maxlength="200" required rows="2"></textarea></label>
            <label class="checkbox-row"><input type="checkbox" name="keeper_override_confirmed" value="true">已明确确认通过尚未开放的入口</label>
            <label class="checkbox-row"><input type="checkbox" name="transition_confirmed" value="true" required>玩家选择到达并参与战斗，路线风险、首次行动轮与先后位置已裁定</label>
            <button class="button-button secondary" type="submit">确认此调查员入场</button>
          </form></details>''')
    return ('<section id="keeper-combat-arrivals"><h4>分队增援 / 重新入场</h4>'
            '<p>保留当前行动者、已用行动、伤势与弹药；后来者不会获得离场期间的私人信息。</p>'
            + (''.join(forms) or '<p>当前没有尚未加入战斗且可自行入场的调查员。</p>') + '</section>')
