from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.models import SessionState
from coc_runner.domain.sanity_condition import KIND_LABELS, PHASE_LABELS, SanityCondition, eligible_insanity_kinds
from coc_runner.domain.sanity_treatment import require_monthly_recovery_record


def render_sanity_condition(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">没有疯狂状态。</p>'
    condition = SanityCondition.model_validate(payload)
    duration = f"一共 {condition.temporary_hours} 小时。" if condition.temporary_hours else ""
    boundary = (
        "这位调查员不会再好起来了。" if condition.kind == "permanent" else
        "发作期间不再扣理智。" if condition.phase == "bout" else
        "再失去理智时，由主持人决定会不会复发。"
        if condition.phase == "underlying" else "只解除这次疯狂，理智不会恢复。"
    )
    permanent = "和玩家商量怎么退场、交接。" if condition.kind == "permanent" else ""
    phase_label = "等着退场或交接" if condition.kind == "permanent" else PHASE_LABELS[condition.phase]
    return (
        '<div data-sanity-condition="true">'
        f'<p><strong>{KIND_LABELS[condition.kind]} · {phase_label}</strong></p>'
        f'<p>表现：{escape(condition.manifestation)}</p><p>原因：{escape(condition.reason)}</p>'
        f'<p class="helper">{duration}{boundary}{permanent}</p></div>'
    )


_NOTE = '<label>备注（可以不写）<input name="reason" maxlength="300" /></label>'


def _form(*, session: SessionState, actor_id: str, operation: str, fields: str, label: str) -> str:
    condition = session.character_states[actor_id].sanity_condition
    return f"""
      <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/investigators/{escape(actor_id, quote=True)}/sanity-condition">
        <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{session.state_version}" />
        <input type="hidden" name="expected_condition_id" value="{escape(condition.condition_id if condition else '', quote=True)}" />
        <input type="hidden" name="operation" value="{operation}" />
        {fields}
        <input type="hidden" name="condition_confirmed" value="true" />
        <button class="button-button secondary" type="submit">{label}</button>
      </form>
    """


def render_condition_confirm_form(session: SessionState, prompt_id: str) -> str:
    """Every kind of madness this one shock could mean, or nothing."""
    prompt = next(p for p in session.progress_state.queued_kp_prompts if p.prompt_id == prompt_id)
    actor_id = str(prompt.san_actor_id)
    try:
        kinds = eligible_insanity_kinds(session, prompt)
    except (ValueError, KeyError, TypeError):
        return ""
    forms: list[str] = []
    for kind in kinds:
        condition = session.character_states[actor_id].sanity_condition
        lasting = condition.temporary_hours if condition and condition.phase != "recovered" else None
        fields = (
            f'<input type="hidden" name="source_prompt_id" value="{escape(prompt.prompt_id, quote=True)}" />'
            f'<input type="hidden" name="kind" value="{kind}" />'
            '<label>发作的样子<input name="manifestation" maxlength="300" required placeholder="例如：抱着头缩在墙角，谁也认不出来" /></label>'
            '<div class="field-grid"><label>因为什么<input name="reason" minlength="5" maxlength="300" required value="'
            f'{escape(f"{prompt.san_source_label}（失去 {prompt.san_loss_applied} 点理智）", quote=True)}" /></label>'
        )
        if kind == "temporary":
            fields += ("" if lasting else
                       '<label>持续几小时（掷 1D10，或自己定）<input type="number" name="temporary_hours" min="1" max="10" required /></label>')
        fields += "</div>"
        if kind == "temporary" and lasting:
            fields += f'<p class="helper">这是复发，时长还是 {lasting} 小时。</p>'
        if kind == "indefinite":
            fields += '<input type="hidden" name="game_day_confirmed" value="true" />'
        forms.append(_form(session=session, actor_id=actor_id, operation="confirm", fields=fields, label=f"陷入{KIND_LABELS[kind]}"))
    return "".join(forms)


def _recovery_forms(session: SessionState, actor_id: str) -> list[str]:
    state = session.character_states[actor_id]
    condition = state.sanity_condition
    if condition is None or condition.kind == "permanent" or condition.phase == "recovered":
        return []
    if condition.phase == "bout":
        return [_form(session=session, actor_id=actor_id, operation="finish_bout", fields=_NOTE, label="发作结束（疯狂还没过去）")]
    if condition.kind == "temporary":
        fields = f'''<label>怎么好的<select name="recovery_basis"><option value="elapsed_duration">时间到了</option>
            <option value="safe_night_rest">在安全的地方好好睡了一夜</option></select></label>
          <label data-when="recovery_basis=elapsed_duration">过了几小时<input type="number" name="elapsed_hours"
            min="0" max="8760" step="0.1" value="{condition.temporary_hours or 0}" /></label>
          <span data-when="recovery_basis=safe_night_rest"><input type="hidden" name="safe_rest_confirmed" value="true" /></span>'''
        return [_form(session=session, actor_id=actor_id, operation="recover", fields=fields + _NOTE, label="康复了（理智不会恢复）")]
    fields = ('<input type="hidden" name="recovery_basis" value="keeper_ruling" />'
              '<p class="helper">什么时候好由你决定，比如剧本结束时。也可以靠每月的疗养。</p>')
    forms = [_form(session=session, actor_id=actor_id, operation="recover", fields=fields + _NOTE, label="康复了（理智不会恢复）")]
    if state.sanity_treatment and state.sanity_treatment.history:
        try:
            record = require_monthly_recovery_record(
                state.sanity_treatment, record_id=state.sanity_treatment.history[-1].record_id,
                condition_id=condition.condition_id, condition_updated_at=condition.updated_at,
                current_sanity=state.current_sanity,
            )
        except ValueError:
            return forms
        fields = ('<input type="hidden" name="recovery_basis" value="monthly_care" />'
                  f'<input type="hidden" name="treatment_record_id" value="{escape(record.record_id, quote=True)}" />'
                  f'<p>{escape(record.month)} 护理成功，康复骰 {record.resolution.recovery_roll}，也过了。</p>' + _NOTE)
        forms.append(_form(session=session, actor_id=actor_id, operation="recover", fields=fields, label="护理有效，康复了"))
    return forms


def render_keeper_sanity_conditions(session: SessionState) -> str:
    """Everyone who is mad, or whose lapse turned out to be madness. Nothing when nobody is."""
    cards: list[str] = []
    editable = session.status in {"active", "paused"}
    for participant in session.participants:
        state = session.character_states.get(participant.actor_id)
        if state is None:
            continue
        condition = state.sanity_condition
        # A shock already told as a lapse can still turn into madness; open shocks offer it on their own card.
        late = "".join(
            render_condition_confirm_form(session, prompt.prompt_id) for prompt in session.progress_state.queued_kp_prompts
            if prompt.category == "san_aftermath" and prompt.san_actor_id == participant.actor_id
            and prompt.status not in {"pending", "acknowledged"}) if editable else ""
        if not late and (condition is None or condition.phase == "recovered"):
            continue
        cards.append(
            f'<article class="list-card"><h4>{escape(participant.display_name)}</h4>'
            + (render_sanity_condition(condition.model_dump(mode="json")) if condition else "")
            + ("".join(_recovery_forms(session, participant.actor_id)) if editable else "")
            + (f"<details><summary>刚才那阵失态，其实是疯了</summary>{late}</details>" if late else "") + "</article>")
    if not cards:
        return ""
    return ('<section id="keeper-sanity-conditions"><h3>疯狂</h3>'
            '<p class="helper">只有本人和你看得到。发作结束后，临时疯狂还会持续 1D10 小时。</p>'
            f'<div class="card-list">{"".join(cards)}</div></section>')
