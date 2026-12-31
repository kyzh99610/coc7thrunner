from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.sanity_loss import SanityLossPeriod


REST_FIELD = "rested__"


def render_sanity_loss_summary(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">今天还没有失去理智。</p>'
    period = SanityLossPeriod.model_validate(payload)
    warning = (
        '<p class="feedback-panel warn"><strong>一天内失去的理智够多了，可能陷入不定性疯狂。</strong>'
        '由主持人决定后果。</p>'
        if period.indefinite_review_suggested else ""
    )
    provenance = (
        "从第一次有记录的检定算起，更早的可能没算。"
        if period.baseline_source == "first_tracked_check" else ""
    )
    return (
        f'<p class="meta-line">今天开始时理智 {period.baseline_sanity}，'
        f'已经失去 {period.loss_total}。失去 {period.review_threshold} 就可能陷入不定性疯狂。</p>'
        + (f'<p class="helper">{provenance}</p>' if provenance else "") + warning
    )


def render_keeper_sanity_periods(*, session_id: str, snapshot: dict[str, Any]) -> str:
    """What everyone has lost today, and one button for the whole party's next morning."""
    editable = snapshot.get("status") in {"active", "paused"}
    rows: list[str] = []
    for participant in snapshot.get("participants") or []:
        actor_id = str(participant["actor_id"])
        state = (snapshot.get("character_states") or {}).get(actor_id)
        if state is None:
            continue
        name = escape(str(participant.get("display_name") or "调查员"))
        summary = render_sanity_loss_summary(state.get("sanity_loss_period"))
        rows.append(f"""<div class="checked-person" data-sanity-actor="{escape(actor_id, quote=True)}">
            <label class="checkbox-row"><input type="checkbox" name="{REST_FIELD}{escape(actor_id, quote=True)}" value="true"{
            " checked" if editable and int(state.get("current_sanity") or 0) > 0 else " disabled"}><strong>{name}</strong></label>{summary}</div>""")
    form = "".join(rows)
    if editable:
        form = f"""<form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/sanity-period">
            <input type="hidden" name="operator_id" value="{escape(str(snapshot.get('keeper_id') or ''), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
            {form}<div class="toolbar"><button class="button-button secondary" type="submit">新的一天，重新累计</button></div></form>"""
    return (
        '<section id="keeper-sanity-periods">'
        '<p class="helper">一天之内失去五分之一理智，会陷入不定性疯狂。游戏里过了一天就按一次，理智不会因此恢复。</p>'
        f'{form}</section>'
    )
