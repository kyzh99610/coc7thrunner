from __future__ import annotations

from html import escape
from typing import Any


def render_keeper_pending_attack_cancellations(session_id: str, snapshot: dict[str, Any]) -> str:
    choices = snapshot.get('pending_attack_cancellation_choices') or []
    if not choices:
        return ''
    parts = ['<section id="keeper-pending-attack-cancellations" class="surface">'
             '<h3>尚未掷骰的攻击声明</h3><p>角色伤势或现场安排变化时，可由 Keeper 明确撤回。'
             '仅移除待执行声明，不改旧骰点、不删除历史，也不返还已使用的行动或追逐 AP。</p>']
    labels = {'melee': '近战攻击', 'maneuver': '战技', 'firearm': '火器攻击'}
    for choice in choices:
        binding = choice['binding']
        hidden = ''.join(f'<input type="hidden" name="{escape(key, quote=True)}" value="{escape(str(value), quote=True)}">'
                         for key, value in binding.items())
        parts.append(f'''<article class="list-card"><h4>{escape(str(choice['actor_name']))} → {escape(str(choice['target_name']))}：{labels[binding['attack_kind']]}</h4>
          {f'<p>行动能力待核对：{escape(str(choice["blocked_reason"]))}</p>' if choice.get('blocked_reason') else ''}
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/conflict-action/cancel">
            {hidden}<input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            <label>撤回原因（仅 Keeper 可见）<textarea name="reason" minlength="5" maxlength="300" required></textarea></label>
            <label><input type="checkbox" name="cancel_confirmed" value="true" required>确认只撤回这条尚未掷骰的攻击声明</label>
            <button class="button-button secondary" type="submit">撤回未掷骰声明</button>
          </form></article>''')
    return ''.join(parts) + '</section>'
