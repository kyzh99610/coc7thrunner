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
    duration = f"原记录时长 {condition.temporary_hours} 小时；复发不重置。" if condition.temporary_hours else ""
    boundary = (
        "永久性疯狂不适用普通康复或复发流程。" if condition.kind == "permanent" else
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


def _form(*, session: SessionState, actor_id: str, operation: str, fields: str, label: str) -> str:
    condition = session.character_states[actor_id].sanity_condition
    return f"""
      <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/investigators/{escape(actor_id, quote=True)}/sanity-condition">
        <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{session.state_version}" />
        <input type="hidden" name="expected_condition_id" value="{escape(condition.condition_id if condition else '', quote=True)}" />
        <input type="hidden" name="operation" value="{operation}" />
        {fields}
        <label>为什么<input name="reason" minlength="5" maxlength="300" required /></label>
        <input type="hidden" name="condition_confirmed" value="true" />
        <button class="button-button secondary" type="submit">{label}</button>
      </form>
    """


def render_keeper_sanity_conditions(*, snapshot: dict[str, Any]) -> str:
    session = SessionState.model_validate(snapshot)
    cards: list[str] = []
    editable = session.status in {"active", "paused"}
    for participant in session.participants:
        state = session.character_states.get(participant.actor_id)
        if state is None:
            continue
        condition = state.sanity_condition
        forms: list[str] = []
        if editable:
            for prompt in session.progress_state.queued_kp_prompts:
                if prompt.category != "san_aftermath" or prompt.san_actor_id != participant.actor_id:
                    continue
                try:
                    kinds = eligible_insanity_kinds(session, prompt)
                except (ValueError, KeyError, TypeError):
                    kinds = ()
                for kind in kinds:
                    fields = (
                        f'<p>来源：{escape(str(prompt.san_source_label))}；实际损失 {prompt.san_loss_applied}。</p>'
                        '<p class="helper">确认后，这条提醒也会一起处理掉。</p>'
                        f'<input type="hidden" name="source_prompt_id" value="{escape(prompt.prompt_id, quote=True)}" />'
                        f'<input type="hidden" name="kind" value="{kind}" />'
                        '<label>发作的样子<input name="manifestation" maxlength="300" required /></label>'
                    )
                    if kind == "temporary":
                        duration = condition.temporary_hours if condition and condition.phase != "recovered" else None
                        fields += (f'<p>复发沿用原时长 {duration} 小时，不重新掷骰。</p>' if duration else
                                   '<label>持续几小时（1D10，或自己定）<input type="number" name="temporary_hours" min="1" max="10" required /></label>')
                    if kind == "indefinite":
                        fields += '<input type="hidden" name="game_day_confirmed" value="true" />'
                    forms.append(_form(session=session, actor_id=participant.actor_id, operation="confirm",
                                       fields=fields, label=f"确认{KIND_LABELS[kind]}／复发"))
            if condition and condition.phase == "bout":
                forms.append(_form(session=session, actor_id=participant.actor_id, operation="finish_bout",
                                   fields='<p>发作结束了，但这段疯狂还没有过去。</p>', label="发作结束（还没康复）"))
            if condition and condition.phase == "underlying" and condition.kind != "permanent":
                if condition.kind == "temporary":
                    fields = '<label>康复依据<select name="recovery_basis"><option value="elapsed_duration">已满原记录时长</option><option value="safe_night_rest">安全地点的一夜充分休息</option></select></label><label>从发生到现在过了几小时<input type="number" name="elapsed_hours" min="0" max="8760" step="0.1" value="0" /></label><label class="checkbox-line"><input type="checkbox" name="safe_rest_confirmed" value="true" />安稳睡了一夜，周围也没有危险</label>'
                else:
                    fields = '<input type="hidden" name="recovery_basis" value="keeper_ruling" /><p>不定性疯狂由你决定什么时候好，例如剧本结束。每月的治疗在下面。</p>'
                forms.append(_form(session=session, actor_id=participant.actor_id, operation="recover", fields=fields, label="确认康复（不恢复理智）"))
                if condition.kind == "indefinite" and state.sanity_treatment and state.sanity_treatment.history:
                    try:
                        record = require_monthly_recovery_record(
                            state.sanity_treatment, record_id=state.sanity_treatment.history[-1].record_id,
                            condition_id=condition.condition_id, condition_updated_at=condition.updated_at,
                            current_sanity=state.current_sanity,
                        )
                    except ValueError:
                        record = None
                    if record:
                        fields = ('<input type="hidden" name="recovery_basis" value="monthly_care" />'
                                  f'<input type="hidden" name="treatment_record_id" value="{escape(record.record_id, quote=True)}" />'
                                  f'<p>{escape(record.month)} 护理成功，康复理智骰 {record.resolution.recovery_roll}。不重复增加理智。</p>')
                        forms.append(_form(session=session, actor_id=participant.actor_id, operation="recover",
                                           fields=fields, label="根据护理记录确认康复"))
        cards.append(f'<article class="list-card"><h4>{escape(participant.display_name)}</h4>'
                     + render_sanity_condition(condition.model_dump(mode="json") if condition else None)
                     + ''.join(forms) + '</article>')
    return (
        '<section id="keeper-sanity-conditions">'
        '<p class="helper">只有本人和你看得到。发作结束后，临时疯狂还会持续 1D10 小时。</p>'
        f'<div class="card-list">{"".join(cards)}</div></section>'
    )
