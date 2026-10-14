from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.api.web_check_prompt import ATTRIBUTE_LABELS


def quarry_form_parameters(form: dict[str, Any], *, keeper: bool) -> dict[str, Any]:
    name = None
    kind = 'skill'
    if keeper:
        if form.get('use_obstacle_check') == 'true':
            name = str(form.get('check_name') or '').strip() or None
            kind = str(form.get('check_kind') or 'skill')
    else:
        selection = str(form.get('check_selection') or '')
        if selection:
            kind, name = selection.split(':', 1)
    return dict(chase_id=str(form.get('chase_id') or ''), expected_state_version=int(form.get('expected_state_version') or 0),
        action_type=str(form.get('action_type') or 'move'), positions_to_move=int(form.get('positions_to_move') or 0),
        cautious_action_points=int(form.get('cautious_action_points') or 0), check_name=name, check_kind=kind)


def _render_quarry_turn(session_id: str, snapshot: dict[str, Any], *, keeper: bool, participant: dict[str, Any] | None = None) -> str:
    chase = snapshot.get('chase_context') or {}
    turn = chase.get('quarry_turn')
    title = '目标遇障处理' if keeper else '你的脱身行动'
    if not turn or chase.get('current_turn_actor_id') != chase.get('quarry_id') or chase.get('status') != 'active':
        return '' if keeper else '<section id="investigator-chase-control" class="surface"><h2>你的脱身行动</h2><p>你是被追逐的调查员；等待轮到本人，不由系统或 Keeper 代替你移动。</p></section>'
    position = int(chase['quarry_position'])
    remaining = int(turn['movement_actions_remaining'])
    obstacles = [o for o in chase.get('obstacles') or [] if not o.get('removed') and position < int(o['position']) <= position + remaining]
    obstacles.sort(key=lambda o: int(o['position']))
    url = (f'/app/sessions/{session_id}/keeper/chase/quarry/action' if keeper else
           f'/app/sessions/{session_id}/investigator/{chase["quarry_id"]}/chase/quarry-action')
    hidden = (f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}">'
              f'<input type="hidden" name="chase_id" value="{escape(chase["chase_id"], quote=True)}">'
              + (f'<input type="hidden" name="operator_id" value="{escape(snapshot["keeper_id"], quote=True)}">' if keeper else ''))
    parts = [f'<section id="{"keeper-quarry-turn" if keeper else "investigator-chase-control"}" class="surface"><h2>{title}</h2>'
        f'<p>{escape(chase["quarry_name"])} · 位置 {position} · 剩余 {remaining} AP · 待偿延迟 {int(chase.get("quarry_delayed_movement_actions") or 0)} AP</p>'
        '<p>一次最多处理一个场地要素。失败按险境／障碍规则处理位置与 1D3 AP 延迟；伤害与剧情后果仍由 Keeper 另行确认。不能孤注一掷。</p>']
    if (snapshot.get('session_status') or snapshot.get('status')) != 'active':
        return ''.join(parts) + '<p>请先恢复进行中的会话。</p></section>'
    if not keeper:
        parts.append('<p>也可先声明调查、交涉或开锁，由 Keeper 指定检定并预留 AP；不会免费掷骰或自动开门。</p>'
                     '<a href="#investigator-free-action">声明其他追逐操作</a>')
        task = snapshot.get('player_turn_status') or {}
        if task.get('chase_investigation_pending'):
            waiting = any((p.get('structured_action') or {}).get('chase_action_context')
                          for p in task.get('ordinary_check_prompts') or [])
            parts.append('<p>操作已预留 AP，请执行指定检定，再等待 Keeper 裁定后果。</p><a href="#investigator-requested-checks">查看指定检定</a>'
                         if waiting else '<p>检定已经完成，本次操作 AP 已消耗；等待 Keeper 裁定后果，不要重复掷骰。</p>')
            return ''.join(parts) + '<p>确认前不能继续移动或结束本轮。</p></section>'
    if remaining == 0:
        return ''.join(parts) + (f'<p>本轮 AP 已用完；结束行动后才轮到下一位。</p>'
            f'<form method="post" action="{escape(url, quote=True)}">{hidden}'
            '<input type="hidden" name="action_type" value="end_turn"><input type="hidden" name="positions_to_move" value="0">'
            '<button type="submit">完成操作，结束本轮追逐行动</button></form></section>')
    if obstacles:
        o = obstacles[0]
        parts.append(f'<p>前方：{escape(o["label"])} · 位置 {int(o["position"])} · {escape(o["kind"])} · {escape(o["difficulty"])}</p>')
    cautious_options = '<option value="0">0</option>' + ''.join(
        f'<option value="{n}">{n}</option>' for n in range(1, min(2, max(0, remaining - 1)) + 1))
    parts.append(f'<form class="form-stack" method="post" action="{escape(url, quote=True)}">{hidden}'
        '<input type="hidden" name="action_type" value="move">'
        f'<label>目标前进位置数<input name="positions_to_move" type="number" min="1" max="{remaining}" value="1" required></label>'
        f'<label>目标谨慎投入 AP<select name="cautious_action_points">{cautious_options}</select></label>')
    if keeper:
        parts.append('<label><input type="checkbox" name="use_obstacle_check" value="true">本次跨越场地要素，需要检定</label>'
            '<label>目标检定名称<input name="check_name" maxlength="80" placeholder="例如：攀爬或敏捷"></label>'
            '<label>目标检定类别<select name="check_kind"><option value="skill">技能</option><option value="attribute">属性</option></select></label>'
            '<label>已核对的 NPC 检定值<input name="verified_target_value" type="number" min="1" max="99"></label>'
            '<label><input type="checkbox" name="value_verified" value="true">我已按模组／桌面资料核对 NPC 数值，不由 AI 猜测</label>')
    else:
        character = (participant or {}).get('character') or {}
        skills = dict(character.get('skills') or {})
        skills.update(((snapshot.get('character_states') or {}).get(chase['quarry_id']) or {}).get('skill_baseline') or {})
        skills.update((snapshot.get('own_character_state') or {}).get('skill_baseline') or {})
        options = ['<option value="">无检定：不跨越场地要素</option>']
        for kind, scores in (('skill', skills), ('attribute', character.get('attributes') or {})):
            for name, value in scores.items():
                if isinstance(value, int) and value > 0:
                    label = ATTRIBUTE_LABELS.get(name, name) if kind == 'attribute' else name
                    options.append(f'<option value="{escape(kind + ":" + name, quote=True)}">{escape(label)} · {value}</option>')
        parts.append('<label>跨越场地要素使用<select name="check_selection">' + ''.join(options) + '</select></label>')
    parts.append('<button type="submit">执行目标追逐行动</button></form>'
        f'<form method="post" action="{escape(url, quote=True)}">{hidden}'
        '<input type="hidden" name="action_type" value="end_turn"><input type="hidden" name="positions_to_move" value="0">'
        f'<button type="submit">结束目标本轮行动（放弃 {remaining} AP）</button></form></section>')
    return ''.join(parts)


def render_keeper_quarry_turn(session_id: str, snapshot: dict[str, Any]) -> str:
    if (snapshot.get('chase_context') or {}).get('quarry_kind') != 'npc':
        return ''
    return _render_quarry_turn(session_id, snapshot, keeper=True)


def render_investigator_quarry_turn(session_id: str, view: dict[str, Any], participant: dict[str, Any]) -> str:
    return _render_quarry_turn(session_id, view, keeper=False, participant=participant)
