from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.unopposed_npc_attack import UNOPPOSED_RULE_REFERENCE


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
            fields.append('<label>明确声明射击发数<select name="shot_count">' + ''.join(
                f'<option value="{i}">{i} 发</option>' for i in range(1, int(choice['maximum_shots']) + 1)) + '</select></label>')
        if not locked and binding['firing_mode'] == 'full_auto':
            fields.append(f'<label>明确声明全自动弹数<input type="number" name="automatic_rounds" min="3" '
                          f'max="{int(choice["loaded_ammo"])}" value="3" required></label>')
        if melee:
            fields.append('<label>攻击骰裁定<select name="attack_roll_mode">'
                '<option value="roll">进行攻击检定；无法防御近战仅大失败落空</option>'
                '<option value="keeper_no_roll">Keeper 明确裁定无需攻击骰；仍按普通伤害骰</option></select></label>')
        cards.append(f'''<details class="list-card" {'open' if locked else ''}><summary>{escape(str(choice['npc_name']))} → {escape(str(choice['target_name']))} · {escape(str(choice['mode_label']))}</summary>
          <p>已确认昏迷 · HP {int(choice['hp'])} · 人物卡护甲 {int(choice['armor'])}。{'锁定原攻击声明的模式与弹数。' if locked else '这是本 NPC 当前行动位的一次新攻击。'}</p>
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/combat/unopposed-attack">
            {''.join(fields)}<input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            <label>本次攻击裁定依据（仅 Keeper 可见）<textarea name="reason" minlength="5" maxlength="300" required></textarea></label>
            <label><input type="checkbox" name="unable_defense_confirmed" value="true" required>我已核对目标当前昏迷，不能闪避、反击或寻找掩护；不是仅缺席或意识待判</label>
            <label><input type="checkbox" name="attack_confirmed" value="true" required>确认执行本次 NPC 攻击和确定性伤害；可能加重伤势，但不会自动确认死亡</label>
            <button class="button-button" type="submit">由 Keeper 确认无法防御攻击</button>
          </form></details>''')
    return ('<section id="keeper-unopposed-attacks" class="surface"><h3>Keeper 裁定：目标无法防御</h3>'
        '<p>这里不会替玩家选择防御，也不伪造防御骰。枪械仍正常判命中、射程、故障和耗弹；'
        '近战按无法防御规则处理。HP 到零后停止后续普通攻击，严重后果与死亡仍需人工另行裁定。'
        '多目标扫射和战技不能从这里跳过其他回应。</p>'
        f'<p class="helper">{escape(UNOPPOSED_RULE_REFERENCE)}</p>' + ''.join(cards) + '</section>')
