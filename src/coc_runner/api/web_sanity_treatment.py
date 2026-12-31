from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.models import SessionState
from coc_runner.domain.sanity_treatment import METHOD_LABELS, SanityTreatmentState


def render_sanity_treatment(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">还没有疗养过。</p>'
    treatment = SanityTreatmentState.model_validate(payload)
    entries: list[str] = []
    for record in reversed(treatment.history[-5:]):
        result = record.resolution
        consequence = "康复检定成功" if result.clinical_recovery_suggested else "康复检定没有成功"
        if result.therapist_terminated:
            consequence += "；和这位医生的疗程结束了"
        if result.recovery_suspended:
            consequence += "；当时触发理智恢复暂停"
        entries.append(f'<li>{escape(record.month)} · {METHOD_LABELS[result.method]}：'
                       f'理智 {result.sanity_before} → {result.sanity_after}，疗效骰 {result.roll_total}。'
                       f'{consequence}<br />依据：{escape(record.reason)}</li>')
    restriction = ('<p class="helper">理智暂时不能恢复，换治疗方式也没用。主持人可以破例。</p>' if treatment.recovery_suspended else '')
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
                fields = ('<label>治疗者<input name="therapist_id" maxlength="80" required /></label>'
                          '<label>治疗者的精神分析技能<input type="number" name="therapist_skill" min="1" max="99" required /></label>'
                          '<label>治疗条件<select name="difficulty"><option value="regular">稳定治疗（普通难度）</option>'
                          '<option value="hard">时断时续（困难）</option></select></label>' if method == "psychoanalysis" else
                          '<p class="helper">只对不定性疯狂有效。</p>')
                forms.append(f'''<details><summary>{label} · 每月一次</summary>
                  <form class="form-stack" method="post" action="{base}/sanity-treatment">
                    {hidden}<input type="hidden" name="method" value="{method}" />
                    <label>游戏年月<input type="month" name="month" required /></label>{fields}
                    <label>怎么掷的<select name="dice_source"><option value="server">系统掷</option>
                    <option value="table">我在桌上掷</option></select></label>
                    <details><summary>填桌上掷出的点数</summary>
                      <label>疗效百分骰<input type="number" name="roll_total" min="1" max="100" /></label>
                      <label>疗效骰（成功 1D3／不良 1D6；私人护理成功不填）<input type="number" name="effect_roll" min="1" max="6" /></label>
                      <label>康复理智骰（护理成功且可康复时填写）<input type="number" name="recovery_roll" min="1" max="100" /></label>
                    </details>
                    <label>备注<input name="reason" minlength="5" maxlength="300" required /></label>
                    <input type="hidden" name="month_confirmed" value="true" />
                    <input type="hidden" name="treatment_confirmed" value="true" />
                    <button class="button-button secondary" type="submit">确认{label}结算</button>
                  </form></details>''')
        elif editable:
            forms.append(f'''<form class="form-stack" method="post" action="{base}/sanity-treatment-ruling">
              {hidden}<label>破例的原因<input name="reason" minlength="5" maxlength="300" required /></label>
              <input type="hidden" name="ruling_confirmed" value="true" />
              <button class="button-button secondary" type="submit">这次破例继续恢复</button></form>''')
        cards.append(f'<article class="list-card"><h4>{escape(participant.display_name)}</h4>'
                     + render_sanity_treatment(treatment.model_dump(mode="json") if treatment else None)
                     + ''.join(forms) + '</article>')
    return ('<section id="keeper-sanity-treatments">'
            '<p class="helper">每疗养一个月算一次。精神分析成功恢复 1D3 理智，大失败失去 1D6，而且不能再找这位治疗者。治好疯狂要靠私人护理或机构护理。</p>'
            f'<div class="card-list">{"".join(cards)}</div></section>')
