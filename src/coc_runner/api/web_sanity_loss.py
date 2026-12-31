from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.sanity_loss import SanityLossPeriod


def render_sanity_loss_summary(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">还没有理智损失。</p>'
    period = SanityLossPeriod.model_validate(payload)
    warning = (
        '<p class="feedback-panel warn"><strong>一天内丢掉的理智够多了，可能陷入不定性疯狂。</strong>'
        '请主持人看看是不是同一天，再决定后果。</p>'
        if period.indefinite_review_suggested else ""
    )
    provenance = (
        "从第一次有记录的检定算起，更早的可能没算。"
        if period.baseline_source == "first_tracked_check" else ""
    )
    return (
        f'<p class="meta-line">这一天开始时理智 {period.baseline_sanity}，'
        f'已经丢掉 {period.loss_total}。丢到 {period.review_threshold} 要当心不定性疯狂。</p>'
        + (f'<p class="helper">{provenance}</p>' if provenance else "") + warning
    )


def render_keeper_sanity_periods(*, session_id: str, snapshot: dict[str, Any]) -> str:
    cards: list[str] = []
    for participant in snapshot.get("participants") or []:
        actor_id = str(participant["actor_id"])
        state = (snapshot.get("character_states") or {}).get(actor_id) or {}
        form = ""
        if snapshot.get("status") in {"active", "paused"}:
            form = f"""
              <details><summary>新的一天</summary>
                <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/investigators/{escape(actor_id, quote=True)}/sanity-period">
                  <input type="hidden" name="operator_id" value="{escape(str(snapshot.get('keeper_id') or ''), quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
                  <label>怎么休息的<input name="reason" minlength="5" maxlength="300" required placeholder="例如：已在安全住处充分休息" /></label>
                  <input type="hidden" name="period_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">重新计算</button>
                </form>
              </details>
            """
        cards.append(
            f'<article class="list-card" data-sanity-actor="{escape(actor_id, quote=True)}">'
            f'<h4>{escape(str(participant.get("display_name") or "调查员"))}</h4>'
            f'{render_sanity_loss_summary(state.get("sanity_loss_period"))}{form}</article>'
        )
    return (
        '<section id="keeper-sanity-periods">'
        '<p class="helper">一天之内丢掉五分之一理智，会陷入不定性疯狂。游戏里过了一天就点「新的一天」。</p>'
        f'<div class="card-list">{"".join(cards)}</div></section>'
    )
