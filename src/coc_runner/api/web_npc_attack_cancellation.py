from __future__ import annotations

from html import escape
import json
from typing import Any


def render_keeper_npc_attack_cancellations(session_id: str, snapshot: dict[str, Any]) -> str:
    choices = snapshot.get('npc_attack_cancellation_choices') or []
    if not choices:
        return ''
    parts = ['<section id="keeper-npc-attack-cancellations" class="surface">'
        '<h3>尚未结算的 NPC 攻击</h3><p>伤势或现场安排改变时，由 Keeper 明确撤回。'
        '不会代替玩家闪避、反击或选择不卧倒；不会自动判定命中。已有防御骰、选择、历史和已用行动保留，'
        '不会返还瞄准或其他资源。无法防御时的攻击如何处理，仍需 Keeper 按规则另行裁定。</p>']
    labels = {'melee': '近战攻击', 'firearm': '枪械攻击', 'sweep': '多目标扫射', 'maneuver': '战技'}
    for choice in choices:
        binding = choice['binding']
        if binding is None:
            parts.append(f'<article class="list-card"><h4>{escape(str(choice["npc_name"]))}</h4>'
                         f'<p>{escape(str(choice["availability_error"]))}</p></article>')
            continue
        hidden = ''.join(
            f'<input type="hidden" name="{escape(key, quote=True)}" value="{escape(json.dumps(value, ensure_ascii=False) if isinstance(value, list) else str(value), quote=True)}">'
            for key, value in binding.items())
        names = '、'.join(str(name) for name in choice['target_names'])
        reasons = ''.join(f'<p>{escape(str(reason))}</p>' for reason in choice.get('blocked_reasons') or [])
        parts.append(f'''<article class="list-card"><h4>{escape(str(choice['npc_name']))} → {escape(names)}：{labels[binding['attack_kind']]}</h4>
          {reasons}<p>已有 {int(choice['recorded_response_count'])} 条扫射防御回应；撤回不删除这些记录或退还已用行动。</p>
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/npc-conflict-action/cancel">
            {hidden}<input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            <label>NPC 撤回原因（仅 Keeper 可见）<textarea name="reason" minlength="5" maxlength="300" required></textarea></label>
            <label><input type="checkbox" name="cancel_confirmed" value="true" required>确认撤回这条尚未结算的 NPC 声明，保留已有防御与消耗</label>
            <button class="button-button secondary" type="submit">撤回待结算 NPC 声明</button>
          </form></article>''')
    return ''.join(parts) + '</section>'
