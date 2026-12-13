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
                '只处理同伴这颗骰，不改变原检定成败。</p>')
        if pending.total < 100:
            if marks + 1 == rule.threshold:
                body += (f'<p><strong>再记一次就要休息。</strong>轻伤次数归零，'
                         f'预计 {_recovery(clock, REST_MINUTES)} 恢复。</p>')
            else:
                body += f'<p>记伤后为 {marks + 1}/{rule.threshold}，无需休息。</p>'
            option = '<option value="mark">记一次轻伤</option>'
        else:
            if rule != CompanionRestRule.THREE_DIRECT:
                body += '<p>请先按模组判定特殊后果。只有重摔才休息；留守岗位、线索或警觉变化选不记伤，后果另行处理。</p>'
            else:
                body += '<p>本团约定掷出 100 直接休息；如需例外，请注明原因。</p>'
            body += f'<p>若判重摔，保留已有轻伤次数，预计 {_recovery(clock, REST_MINUTES)} 恢复。</p>'
            option = '<option value="rest">重摔，休息两小时</option>'
        controls = (f'<input type="hidden" name="evidence_id" value="{escape(pending.evidence_id, quote=True)}">'
                    '<label>这次怎么处理？<select name="choice" required><option value="">请选择</option>'
                    + option + '<option value="waive">不记伤，另行处理</option></select></label>'
                    '<label>裁定说明（不记伤时必填）<input name="reason" maxlength="300"></label>')
    else:
        if remaining:
            body = f'<p>休息中 · 还剩 {format_elapsed_minutes(remaining)}，预计 {_recovery(clock, remaining)} 恢复。</p>'
        elif condition.rest_until is not None:
            body = '<p>休息已结束。请核对人物所在地与当前任务，再安排协查。</p>'
        else:
            body = '<p>未在休息。</p>'
        if remaining or marks:
            controls = ('<input type="hidden" name="choice" value="clear">'
                        '<label>提前解除休息并清零轻伤的原因<input name="reason" maxlength="300" required></label>')
    if active and controls:
        button = "确认本次裁定" if pending else "解除休息并清零轻伤"
        form = (f'<form method="post" action="{prefix}/care" class="form-stack">{hidden}'
                f'<input type="hidden" name="npc_id" value="{escape(npc_id, quote=True)}">{controls}'
                '<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>'
                '我已核对规则，确认从当前团内时刻生效</label>'
                f'<button class="button-button secondary" type="submit">{button}</button></form>')
        body += form if pending else f'<details><summary>人工调整</summary>{form}</details>'
    return (f'<article class="list-card"><h4>{escape(condition.name)} · 轻伤 {marks}/{rule.threshold}'
            f'{" · 待裁定" if pending else ""}</h4>{body}</article>')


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
        body += f"<p>模组建议：{REST_LABELS[suggestion]}。以本团确认的约定为准。</p>"
    if care:
        body += "".join(_condition_card(npc_id, condition, care.rule, clock, prefix=prefix, hidden=hidden, active=active)
                        for npc_id, condition in care.conditions.items())
    if active and (not care or care.can_change_rule(clock.elapsed_minutes_total)):
        body += (f'<form class="form-stack" method="post" action="{prefix}/rest-rule">{hidden}'
                 '<label>本团约定<select name="rule"><option value="off">关闭</option>'
                 + rest_rule_options(selected) + '</select></label>'
                 '<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>'
                 '从下一次检定起使用，续案沿用。不追溯旧骰点。</label>'
                 '<button type="submit" class="button-button secondary">确认同伴休息规则</button></form>')
    elif active:
        body += '<p>请先处理待裁定、轻伤与休息，再更换本团约定。</p>'
    return (f'<details id="keeper-companion-care" class="list-card"{" open" if care else ""}>'
            f'<summary>同伴伤势与休息 · {title}</summary>'
            '<p>只看调查中同伴自己的大失败。累计达到上限时清零轻伤并休息两小时。'
            '待裁定或休息中不能协查、查访或回报。不扣 HP，不移动人物，不代替主持人叙述。</p>'
            + body + '</details>')
