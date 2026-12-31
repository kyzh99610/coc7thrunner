from __future__ import annotations

from html import escape
from typing import Any


def render_keeper_pending_attack_cancellations(session_id: str, snapshot: dict[str, Any]) -> str:
    choices = snapshot.get('pending_attack_cancellation_choices') or []
    if not choices:
        return ''
    parts = ['<section id="keeper-pending-attack-cancellations" class="surface">'
             '<h3>还没掷骰的攻击</h3><p>情况变了可以收回这次攻击。用掉的行动不会退回。</p>']
    labels = {'melee': '近战攻击', 'maneuver': '战技', 'firearm': '开枪'}
    for choice in choices:
        binding = choice['binding']
        hidden = ''.join(f'<input type="hidden" name="{escape(key, quote=True)}" value="{escape(str(value), quote=True)}">'
                         for key, value in binding.items())
        parts.append(f'''<article class="list-card"><h4>{escape(str(choice['actor_name']))} → {escape(str(choice['target_name']))}：{labels[binding['attack_kind']]}</h4>
          {f'<p>他现在的状况：{escape(str(choice["blocked_reason"]))}</p>' if choice.get('blocked_reason') else ''}
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/conflict-action/cancel">
            {hidden}<input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            <label>为什么收回（只有主持人看得到）<textarea name="reason" minlength="5" maxlength="300" required></textarea></label>
            <input type="hidden" name="cancel_confirmed" value="true" />
            <button class="button-button secondary" type="submit">收回攻击</button>
          </form></article>''')
    return ''.join(parts) + '</section>'
