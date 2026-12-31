from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.companion_care import REST_MINUTES, CompanionCare, CompanionCondition, CompanionRestRule
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time, resolve_world_time_advance


REST_LABELS = {
    CompanionRestRule.TWO: "累计 2 次轻伤；100 另行判定",
    CompanionRestRule.THREE: "累计 3 次轻伤；100 另行判定",
    CompanionRestRule.THREE_DIRECT: "累计 3 次轻伤；100 直接休息",
}


def rest_rule_options(selected: str) -> str:
    return "".join(f'<option value="{rule.value}"{" selected" if rule == selected else ""}>{label}</option>'
                   for rule, label in REST_LABELS.items())


def pending_care_count(snapshot: Mapping[str, Any]) -> int:
    if snapshot.get("status") not in {"active", "paused"}:
        return 0
    entries = (snapshot.get("companion_care") or {}).get("conditions", {})
    return sum(bool(c.get("pending")) for c in entries.values())


def _recovery(clock: WorldTimeState, minutes: int) -> str:
    result = resolve_world_time_advance(
        game_day=clock.game_day, minute_of_day=clock.minute_of_day,
        elapsed_minutes_total=clock.elapsed_minutes_total, elapsed_minutes=minutes,
    )
    return format_world_time(game_day=result.game_day_after, minute_of_day=result.minute_of_day_after)


def _condition_card(
    npc_id: str, condition: CompanionCondition, rule: CompanionRestRule, clock: WorldTimeState,
    *, prefix: str, hidden: str, active: bool,
) -> str:
    marks = condition.marks
    pending = condition.pending
    remaining = condition.remaining(clock.elapsed_minutes_total)
    body = ""
    controls = ""
    if pending:
        source = {"independent": "分头查访", "relief": "补位", "delegate": "代掷", "together": "一起掷"}
        body = (f'<p>{source[pending.source]} · {escape(pending.skill)} · 同伴掷出 {pending.total}（大失败）。'
                '</p>')
        if pending.total < 100:
            if marks + 1 == rule.threshold:
                body += (f'<p><strong>再记一次就要休息。</strong>轻伤次数归零，'
                         f'预计 {_recovery(clock, REST_MINUTES)} 恢复。</p>')
            else:
                body += f'<p>记伤后为 {marks + 1}/{rule.threshold}，不用休息。</p>'
            option = '<option value="mark">记一次轻伤</option>'
        else:
            if rule != CompanionRestRule.THREE_DIRECT:
                body += '<p>先看剧本怎么写。只有摔得重才要休息，其他情况选“不记伤”，后果另外处理。</p>'
            else:
                body += '<p>本团约定掷出 100 直接休息；如需例外，请注明原因。</p>'
            body += f'<p>如果算重摔，预计 {_recovery(clock, REST_MINUTES)} 恢复。</p>'
            option = '<option value="rest">重摔，休息两小时</option>'
        controls = (f'<input type="hidden" name="evidence_id" value="{escape(pending.evidence_id, quote=True)}">'
                    '<label>这次怎么处理？<select name="choice" required><option value="">请选择</option>'
                    + option + '<option value="waive">不记伤，另行处理</option></select></label>'
                    '<label>怎么处理的（不记伤时要写）<input name="reason" maxlength="300"></label>')
    else:
        if remaining:
            body = f'<p>休息中 · 还剩 {format_elapsed_minutes(remaining)}，预计 {_recovery(clock, remaining)} 恢复。</p>'
        elif condition.rest_until is not None:
            body = '<p>休息好了，可以再安排协查。</p>'
        else:
            body = '<p>未在休息。</p>'
        if remaining or marks:
            controls = ('<input type="hidden" name="choice" value="clear">'
                        '<label>提前解除休息并清零轻伤的原因<input name="reason" maxlength="300" required></label>')
    if active and controls:
        button = "确认" if pending else "解除休息并清零轻伤"
        form = (f'<form method="post" action="{prefix}/care" class="form-stack">{hidden}'
                f'<input type="hidden" name="npc_id" value="{escape(npc_id, quote=True)}">{controls}'
                '<input type="hidden" name="confirmed" value="true" />'
                f'<button class="button-button secondary" type="submit">{button}</button></form>')
        body += form if pending else f'<details><summary>你自己调整</summary>{form}</details>'
    return (f'<article class="list-card"><h4>{escape(condition.name)} · 轻伤 {marks}/{rule.threshold}'
            f'{" · 等你决定" if pending else ""}</h4>{body}</article>')


def render_companion_care(
    care: CompanionCare | None, suggestion: str, clock: WorldTimeState | None,
    *, prefix: str, hidden: str, active: bool,
) -> str:
    if not clock or not clock.clock_configured:
        return '<p>使用同伴伤势与休息规则前，请先设置团内时钟。</p>' if suggestion else ""
    selected = care.rule if care else suggestion
    title = REST_LABELS[care.rule] if care else "未启用"
    body = ""
    if suggestion in REST_LABELS and (not care or suggestion != care.rule):
        body += f"<p>剧本建议：{REST_LABELS[suggestion]}。按本团的约定来。</p>"
    if care:
        body += "".join(_condition_card(npc_id, condition, care.rule, clock, prefix=prefix, hidden=hidden, active=active)
                        for npc_id, condition in care.conditions.items())
    if active and (not care or care.can_change_rule(clock.elapsed_minutes_total)):
        body += (f'<form class="form-stack" method="post" action="{prefix}/rest-rule">{hidden}'
                 '<label>本团约定<select name="rule"><option value="off">关闭</option>'
                 + rest_rule_options(selected) + '</select></label>'
                 '<input type="hidden" name="confirmed" value="true" />'
                 '<button type="submit" class="button-button secondary">用这个约定</button></form>')
    elif active:
        body += '<p>先处理完轻伤和休息，再换约定。</p>'
    return (f'<details id="keeper-companion-care" class="list-card"{" open" if care else ""}>'
            f'<summary>同伴伤势与休息 · {title}</summary>'
            '<p>同伴自己大失败才算轻伤。攒满了就休息两小时，期间不能帮忙。</p>'
            + body + '</details>')
