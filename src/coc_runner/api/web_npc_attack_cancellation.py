from __future__ import annotations

from html import escape
import json
from typing import Any


def render_keeper_npc_attack_cancellations(session_id: str, snapshot: dict[str, Any]) -> str:
    choices = snapshot.get('npc_attack_cancellation_choices') or []
    if not choices:
        return ''
    parts = ['<section id="keeper-npc-attack-cancellations" class="surface">'
        '<h3>人物的攻击还没处理完</h3><p>情况变了可以收回这次攻击。用掉的行动不会退回。</p>']
    labels = {'melee': '近战攻击', 'firearm': '开枪', 'sweep': '扫射', 'maneuver': '战技'}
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
        count = int(choice['recorded_response_count'])
        answered = f'<p>{count} 个人已经选好怎么防了。</p>' if count else ''
        reasons = ''.join(f'<p>{escape(str(reason))}</p>' for reason in choice.get('blocked_reasons') or [])
        parts.append(f'''<article class="list-card"><h4>{escape(str(choice['npc_name']))} → {escape(names)}：{labels[binding['attack_kind']]}</h4>
          {reasons}{answered}
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/npc-conflict-action/cancel">
            {hidden}<input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            <label>为什么收回（只有主持人看得到）<textarea name="reason" minlength="5" maxlength="300" required></textarea></label>
            <input type="hidden" name="cancel_confirmed" value="true" />
            <button class="button-button secondary" type="submit">收回攻击</button>
          </form></article>''')
    return ''.join(parts) + '</section>'
