from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.models import SessionState
from coc_runner.domain.sanity_treatment import METHOD_LABELS, SanityTreatmentState


def render_sanity_treatment(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">尚无月度治疗记录；换场景或现实时间流逝不会自动恢复理智。</p>'
    treatment = SanityTreatmentState.model_validate(payload)
    entries: list[str] = []
    for record in reversed(treatment.history[-5:]):
        result = record.resolution
        consequence = "本次康复检定成功（以当前疯狂状态为准）" if result.clinical_recovery_suggested else "本次未产生康复检定成功结果"
        if result.therapist_terminated:
            consequence += "；与该治疗者的疗程终止"
        if result.recovery_suspended:
            consequence += "；当时触发 SAN 恢复暂停"
        entries.append(f'<li>{escape(record.month)} · {METHOD_LABELS[result.method]}：'
                       f'SAN {result.sanity_before} → {result.sanity_after}，疗效骰 {result.roll_total}。'
                       f'{consequence}<br />依据：{escape(record.reason)}</li>')
    restriction = ('<p class="helper">SAN 恢复已暂停；更换护理方式、跨场次或刷新不能绕过，'
                   'Keeper 可单独记录人工例外裁定。</p>' if treatment.recovery_suspended else '')
    return f'<div data-sanity-treatment="true">{restriction}<ul>{"".join(entries)}</ul></div>'


def render_keeper_sanity_treatments(*, snapshot: dict[str, Any]) -> str:
    session = SessionState.model_validate(snapshot)
    cards: list[str] = []
    for participant in session.participants:
        state = session.character_states.get(participant.actor_id)
        if state is None:
            continue
        actor = escape(participant.actor_id, quote=True)
        base = f'/app/sessions/{escape(session.session_id, quote=True)}/keeper/investigators/{actor}'
        hidden = (f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />'
                  f'<input type="hidden" name="expected_state_version" value="{session.state_version}" />')
        forms: list[str] = []
        treatment = state.sanity_treatment
        editable = session.status in {"active", "paused"}
        if editable and not (treatment and treatment.recovery_suspended):
            for method, label in METHOD_LABELS.items():
                fields = ('<label>治疗者稳定标识（姓名或调查员 ID）<input name="therapist_id" maxlength="80" required /></label>'
                          '<label>治疗者精神分析技能<input type="number" name="therapist_skill" min="1" max="99" required /></label>'
                          '<label>治疗条件<select name="difficulty"><option value="regular">标准治疗（普通）</option>'
                          '<option value="hard">断续治疗（困难）</option></select></label>' if method == "psychoanalysis" else
                          '<p class="helper">仅适用于已确认的不定性疯狂；不能用护理表解除临时或永久性疯狂。</p>')
                forms.append(f'''<details><summary>{label} · 按月结算</summary>
                  <form class="stack-form" method="post" action="{base}/sanity-treatment">
                    {hidden}<input type="hidden" name="method" value="{method}" />
                    <label>游戏年月<input type="month" name="month" required /></label>{fields}
                    <label>骰点来源<select name="dice_source"><option value="server">系统掷骰并按规则结算</option>
                    <option value="table">录入已核对的桌面骰</option></select></label>
                    <details><summary>仅桌面骰模式填写</summary>
                      <label>疗效百分骰<input type="number" name="roll_total" min="1" max="100" /></label>
                      <label>疗效骰（成功 1D3／不良 1D6；私人护理成功不填）<input type="number" name="effect_roll" min="1" max="6" /></label>
                      <label>康复 SAN 骰（护理成功且可康复时填写）<input type="number" name="recovery_roll" min="1" max="100" /></label>
                    </details>
                    <label>治疗与时间依据<input name="reason" minlength="5" maxlength="300" required /></label>
                    <label class="check-line"><input type="checkbox" name="month_confirmed" value="true" required />确认此游戏年月的完整疗程，不能凭刷新重掷或换护理方式重复结算。</label>
                    <label class="check-line"><input type="checkbox" name="treatment_confirmed" value="true" required />明确同意依规则结算 SAN；不会自动改变表现、人格、秘密或玩家行动。</label>
                    <button class="button-button secondary" type="submit">确认{label}月度结算</button>
                  </form></details>''')
        elif editable:
            forms.append(f'''<form class="stack-form" method="post" action="{base}/sanity-treatment-ruling">
              {hidden}<label>人工例外裁定依据<input name="reason" minlength="5" maxlength="300" required /></label>
              <label class="check-line"><input type="checkbox" name="ruling_confirmed" value="true" required />明确另行裁定允许今后恢复 SAN；不增加 SAN、不治愈、不清空月份或终止记录。</label>
              <button class="button-button secondary" type="submit">记录恢复暂停的人工例外</button></form>''')
        cards.append(f'<article class="list-card"><h4>{escape(participant.display_name)}</h4>'
                     + render_sanity_treatment(treatment.model_dump(mode="json") if treatment else None)
                     + ''.join(forms) + '</article>')
    return ('<section id="keeper-sanity-treatments"><h3>月度治疗与理智恢复</h3>'
            '<p class="helper">游戏规则辅助，不是现实医疗建议。精神分析成功恢复 1D3 SAN，失败无恢复，大失败损失 1D6 且终止与该治疗者的疗程。'
            '标准治疗为普通难度，断续治疗为困难。SAN 增加不超过 99 − 克苏鲁神话；不会降低已有超额值。'
            '精神分析不会直接治愈疯狂；护理康复骰使用增加后的 SAN，成功仍需单独确认。'
            '私人护理不良结果还禁止下个月康复；机构不良结果暂停后续 SAN 恢复，只有明确人工裁定可例外。'
            '游戏年月由 Keeper 核对，不把任意 30 天或现实时间当作一个月。记录仅本人和 Keeper 可见。</p>'
            f'<div class="card-list">{"".join(cards)}</div></section>')
