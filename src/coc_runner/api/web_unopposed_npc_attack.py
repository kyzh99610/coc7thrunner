from __future__ import annotations

from html import escape
from typing import Any



def render_unopposed_npc_attacks(session_id: str, snapshot: dict[str, Any]) -> str:
    choices = snapshot.get('unopposed_npc_attack_choices') or []
    if not choices:
        return ''
    cards: list[str] = []
    for choice in choices:
        binding = dict(choice['binding'])
        melee = binding['attack_mode'] == 'melee'
        locked = choice['locked_declaration']
        fields: list[str] = []
        for key, value in binding.items():
            if not locked and not melee and (key == 'shot_count' and binding['firing_mode'] == 'discrete'
                                            or key == 'automatic_rounds' and binding['firing_mode'] == 'full_auto'):
                continue
            fields.append(f'<input type="hidden" name="{escape(key, quote=True)}" value="{escape(str(value), quote=True)}">')
        if not locked and not melee and binding['firing_mode'] == 'discrete':
            fields.append('<label>打几发<select name="shot_count">' + ''.join(
                f'<option value="{i}">{i} 发</option>' for i in range(1, int(choice['maximum_shots']) + 1)) + '</select></label>')
        if not locked and binding['firing_mode'] == 'full_auto':
            fields.append('<label>全自动打几发<input type="number" name="automatic_rounds" min="3" '
                          f'max="{int(choice["loaded_ammo"])}" value="3" required></label>')
        if melee:
            fields.append('<label>攻击骰怎么算<select name="attack_roll_mode">'
                '<option value="roll">掷攻击（对方没法防御，近战只有大失败才会落空）</option>'
                '<option value="keeper_no_roll">不用掷命中，伤害照常掷</option></select></label>')
        cards.append(f'''<details class="list-card" {'open' if locked else ''}><summary>{escape(str(choice['npc_name']))} → {escape(str(choice['target_name']))} · {escape(str(choice['mode_label']))}</summary>
          <p>昏迷中 · 生命 {int(choice['hp'])} · 人物卡护甲 {int(choice['armor'])}。{'照原来的射击方式和发数。' if locked else '这是他这一轮的攻击。'}</p>
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/combat/unopposed-attack">
            {''.join(fields)}<input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            <label>为什么这样攻击（只有主持人看得到）<textarea name="reason" minlength="5" maxlength="300" required></textarea></label>
            <label><input type="checkbox" name="unable_defense_confirmed" value="true" required>目标昏迷了，不能闪避、反击或躲藏</label>
            <input type="hidden" name="attack_confirmed" value="true" />
            <button class="button-button" type="submit">对方没法防</button>
          </form></details>''')
    return ('<section id="keeper-unopposed-attacks" class="surface"><h3>主持人决定：对方没法防</h3>'
        '<p>照常掷命中、算故障和弹药。生命到 0 就停。扫射和战技不能在这里做。</p>'
        + ''.join(cards) + '</section>')
