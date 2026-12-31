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
        consequence = ("康复检定成功" if result.clinical_recovery_suggested
                       else "康复检定没有成功" if result.recovery_check_allowed else "")
        if result.therapist_terminated:
            consequence += "不能再找这位治疗者了"
        if result.recovery_suspended:
            consequence += "理智暂时不能恢复"
        entries.append(f'<li>{escape(record.month)} · {METHOD_LABELS[result.method]}：'
                       f'理智 {result.sanity_before} → {result.sanity_after}，疗效骰 {result.roll_total}。'
                       + (f'{consequence}。' if consequence else "") + f'<br />{escape(record.reason)}</li>')
    restriction = ('<p class="helper">理智暂时不能恢复，换治疗方式也没用。主持人可以破例。</p>' if treatment.recovery_suspended else '')
    return f'<div data-sanity-treatment="true">{restriction}<ul>{"".join(entries)}</ul></div>'


def _next_month(treatment: SanityTreatmentState | None) -> str:
    """The month after the last one treated, so a long stay is one click a month."""
    if not treatment or not treatment.history:
        return ""
    year, month = map(int, treatment.history[-1].month.split("-"))
    return f"{year + month // 12:04d}-{month % 12 + 1:02d}"


def _treatment_form(base: str, hidden: str, treatment: SanityTreatmentState | None) -> str:
    methods = "".join(f'<option value="{method}">{label}{note}</option>' for (method, label), note in zip(
        METHOD_LABELS.items(), ("", "（治不定性疯狂）", "（治不定性疯狂）"), strict=True))
    return f'''<details><summary>疗养一个月</summary>
      <form class="form-stack" method="post" action="{base}/sanity-treatment">{hidden}
        <div class="field-grid"><label>怎么治<select name="method">{methods}</select></label>
          <label>哪个月<input type="month" name="month" value="{_next_month(treatment)}" required></label></div>
        <div class="field-grid" data-when="method=psychoanalysis">
          <label>治疗者<input name="therapist_id" maxlength="80" required></label>
          <label>治疗者的精神分析<input type="number" name="therapist_skill" min="1" max="99" required></label>
          <label>治疗情况<select name="difficulty"><option value="regular">稳定</option>
            <option value="hard">时断时续（困难）</option></select></label></div>
        <label>谁来掷骰<select name="dice_source"><option value="server">系统掷</option>
          <option value="table">我在桌上掷</option></select></label>
        <div class="field-grid" data-when="dice_source=table">
          <label>百分骰<input type="number" name="roll_total" min="1" max="100" required></label>
          <label>疗效骰（没有就空着）<input type="number" name="effect_roll" min="1" max="6"></label>
          <label data-when="method!=psychoanalysis">康复骰（没有就空着）<input type="number" name="recovery_roll" min="1" max="100"></label></div>
        <p class="helper" data-when="dice_source=table">疗效骰：成功掷 1D3，结果恶化掷 1D6；私人护理成功固定恢复 3 点，不用掷。康复骰：护理成功后再掷一次理智。</p>
        <label>备注（可以不写）<input name="reason" maxlength="300"></label>
        <input type="hidden" name="month_confirmed" value="true"><input type="hidden" name="treatment_confirmed" value="true">
        <button class="button-button secondary" type="submit">算这个月的疗养</button>
      </form></details>'''


def render_keeper_sanity_treatments(*, snapshot: dict[str, Any]) -> str:
    session = SessionState.model_validate(snapshot)
    editable = session.status in {"active", "paused"}
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}">'
              f'<input type="hidden" name="expected_state_version" value="{session.state_version}">')
    cards: list[str] = []
    for participant in session.participants:
        state = session.character_states.get(participant.actor_id)
        if state is None:
            continue
        base = (f'/app/sessions/{escape(session.session_id, quote=True)}/keeper/investigators/'
                f'{escape(participant.actor_id, quote=True)}')
        treatment = state.sanity_treatment
        form = ""
        if editable and treatment and treatment.recovery_suspended:
            form = f'''<form class="form-stack" method="post" action="{base}/sanity-treatment-ruling">{hidden}
              <label>为什么可以继续恢复<input name="reason" minlength="5" maxlength="300" required placeholder="例如：换了一家可靠的疗养院"></label>
              <input type="hidden" name="ruling_confirmed" value="true">
              <button class="button-button secondary" type="submit">破例让他们继续恢复</button></form>'''
        elif editable:
            form = _treatment_form(base, hidden, treatment)
        cards.append(f'<article class="list-card"><h4>{escape(participant.display_name)}</h4>'
                     + render_sanity_treatment(treatment.model_dump(mode="json") if treatment else None) + form + '</article>')
    return ('<section id="keeper-sanity-treatments">'
            '<p class="helper">每疗养一个月算一次。精神分析恢复 1D3 理智，大失败会失去 1D6，也不能再找同一位治疗者。</p>'
            f'<div class="card-list">{"".join(cards)}</div></section>')
