from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.models import SessionState
from coc_runner.domain.sanity_condition import KIND_LABELS, PHASE_LABELS, SanityCondition, eligible_insanity_kinds
from coc_runner.domain.sanity_treatment import require_monthly_recovery_record


def render_sanity_condition(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">尚无 Keeper 确认的疯狂状态；短期表现标签不等于诊断。</p>'
    condition = SanityCondition.model_validate(payload)
    duration = f"原记录时长 {condition.temporary_hours} 小时；复发不重置。" if condition.temporary_hours else ""
    boundary = (
        "永久性疯狂不适用普通康复或复发流程。" if condition.kind == "permanent" else
        "发作期间不再扣 SAN；结束发作后仍需单独确认康复。" if condition.phase == "bout" else
        "潜在疯狂再损失 SAN 时需 Keeper 裁定复发；换场景、重启、新游戏日不会自动治愈。"
        if condition.phase == "underlying" else "仅解除此疯狂状态，不恢复 SAN 或重置累计损失。"
    )
    permanent = "需 Keeper 与玩家处理退场／交接；本工具不会自动退场、换人格或解除永久性疯狂。" if condition.kind == "permanent" else ""
    phase_label = "待人工退场／交接" if condition.kind == "permanent" else PHASE_LABELS[condition.phase]
    return (
        '<div data-sanity-condition="true">'
        f'<p><strong>{KIND_LABELS[condition.kind]} · {phase_label}</strong></p>'
        f'<p>已确认表现：{escape(condition.manifestation)}</p><p>裁定原因：{escape(condition.reason)}</p>'
        f'<p class="helper">{duration}{boundary}{permanent}</p></div>'
    )


def _form(*, session: SessionState, actor_id: str, operation: str, fields: str, label: str) -> str:
    condition = session.character_states[actor_id].sanity_condition
    return f"""
      <form class="stack-form" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/investigators/{escape(actor_id, quote=True)}/sanity-condition">
        <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{session.state_version}" />
        <input type="hidden" name="expected_condition_id" value="{escape(condition.condition_id if condition else '', quote=True)}" />
        <input type="hidden" name="operation" value="{operation}" />
        {fields}
        <label>本次裁定依据<input name="reason" minlength="5" maxlength="300" required /></label>
        <label class="check-line"><input type="checkbox" name="condition_confirmed" value="true" required />我已核对来源、表现与依据，明确确认本裁定。</label>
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
                        '<p class="helper">确认后同时结束这条冲击的待裁定提醒，不会另外添加一份按回合计时的表现；结束提醒不代表康复。</p>'
                        f'<input type="hidden" name="source_prompt_id" value="{escape(prompt.prompt_id, quote=True)}" />'
                        f'<input type="hidden" name="kind" value="{kind}" />'
                        '<label>Keeper 确认的本次表现<input name="manifestation" maxlength="300" required /></label>'
                    )
                    if kind == "temporary":
                        duration = condition.temporary_hours if condition and condition.phase != "recovered" else None
                        fields += (f'<p>复发沿用原时长 {duration} 小时，不重新掷骰。</p>' if duration else
                                   '<label>桌面 1D10 结果／明确人工裁定（小时）<input type="number" name="temporary_hours" min="1" max="10" required /></label>')
                    if kind == "indefinite":
                        fields += '<label class="check-line"><input type="checkbox" name="game_day_confirmed" value="true" required />我已确认累计损失所对应的游戏日边界。</label>'
                    forms.append(_form(session=session, actor_id=participant.actor_id, operation="confirm",
                                       fields=fields, label=f"确认{KIND_LABELS[kind]}／复发"))
            if condition and condition.phase == "bout":
                forms.append(_form(session=session, actor_id=participant.actor_id, operation="finish_bout",
                                   fields='<p>发作回合或总结症状已结束；原疯狂时长不重置。</p>', label="结束发作（仍未康复）"))
            if condition and condition.phase == "underlying" and condition.kind != "permanent":
                if condition.kind == "temporary":
                    fields = '<label>康复依据<select name="recovery_basis"><option value="elapsed_duration">已满原记录时长</option><option value="safe_night_rest">安全地点的一夜充分休息</option></select></label><label>从最初发生起已过小时<input type="number" name="elapsed_hours" min="0" max="8760" step="0.1" value="0" /></label><label class="check-line"><input type="checkbox" name="safe_rest_confirmed" value="true" />确认一夜充分休息且没有持续威胁</label>'
                else:
                    fields = '<input type="hidden" name="recovery_basis" value="keeper_ruling" /><p>不定性疯狂须明确人工裁定康复，如模组结束或下一调查阶段；月度治疗在下方单独结算。</p>'
                forms.append(_form(session=session, actor_id=participant.actor_id, operation="recover", fields=fields, label="确认康复（不恢复 SAN）"))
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
                                  f'<p>{escape(record.month)} 护理成功，康复 SAN 骰 {record.resolution.recovery_roll}。不重复增加 SAN。</p>')
                        forms.append(_form(session=session, actor_id=participant.actor_id, operation="recover",
                                           fields=fields, label="根据护理回执确认康复"))
        cards.append(f'<article class="list-card"><h4>{escape(participant.display_name)}</h4>'
                     + render_sanity_condition(condition.model_dump(mode="json") if condition else None)
                     + ''.join(forms) + '</article>')
    return (
        '<section id="keeper-sanity-conditions"><h3>疯狂状态与康复</h3>'
        '<p class="helper">只有 Keeper 确认才生效，资料仅本人和 Keeper 可见。'
        '发作回合与临时疯狂的 1D10 小时不同；结束短期表现不等于康复。'
        '不会自动改变人物背景、神话技能、秘密或玩家行动。</p>'
        f'<div class="card-list">{"".join(cards)}</div></section>'
    )
