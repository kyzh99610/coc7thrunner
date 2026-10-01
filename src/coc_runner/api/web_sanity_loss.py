from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.sanity_loss import SanityLossPeriod


def render_sanity_loss_summary(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">尚未开始累计统计。首次 SAN 检定会建立基准，不追溯猜测旧损失。</p>'
    period = SanityLossPeriod.model_validate(payload)
    warning = (
        '<p class="feedback-panel warn"><strong>累计损失达到不定性疯狂审查阈值。</strong>'
        '请由 Keeper 确认游戏日边界与后续；系统不会自动赋予疯狂状态。</p>'
        if period.indefinite_review_suggested else ""
    )
    provenance = (
        "基准来自首次已记录检定；此前损失可能未计入，请由 Keeper 核对。"
        if period.baseline_source == "first_tracked_check" else
        "基准已由 Keeper 确认。"
    )
    return (
        f'<p class="meta-line">周期基准 SAN {period.baseline_sanity} · '
        f'累计损失 {period.loss_total} · 审查阈值 {period.review_threshold} · '
        f'已记录 {period.entry_count} 次结算</p>'
        f'<p class="helper">{provenance} 午夜、换场景和重启不会自动清零。</p>{warning}'
    )


def render_keeper_sanity_periods(*, session_id: str, snapshot: dict[str, Any]) -> str:
    cards: list[str] = []
    for participant in snapshot.get("participants") or []:
        actor_id = str(participant["actor_id"])
        state = (snapshot.get("character_states") or {}).get(actor_id) or {}
        form = ""
        if snapshot.get("status") in {"active", "paused"}:
            form = f"""
              <details><summary>确认新的游戏日 / 充分休息</summary>
                <form class="stack-form" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/investigators/{escape(actor_id, quote=True)}/sanity-period">
                  <input type="hidden" name="operator_id" value="{escape(str(snapshot.get('keeper_id') or ''), quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
                  <label>划定新周期的原因<input name="reason" minlength="5" maxlength="300" required placeholder="例如：已在安全住处充分休息" /></label>
                  <label class="check-line"><input type="checkbox" name="period_confirmed" value="true" required />我确认充分休息或人工划定了新的游戏日；这不是疯狂状态康复。</label>
                  <button class="button-button secondary" type="submit">开始新统计周期</button>
                </form>
              </details>
            """
        cards.append(
            f'<article class="list-card" data-sanity-actor="{escape(actor_id, quote=True)}">'
            f'<h4>{escape(str(participant.get("display_name") or "调查员"))}</h4>'
            f'{render_sanity_loss_summary(state.get("sanity_loss_period"))}{form}</article>'
        )
    return (
        '<section id="keeper-sanity-periods"><h3>理智累计损失</h3>'
        '<p class="helper">游戏中的“一天”由 Keeper 按休息与剧情划定。'
        '新周期以当前 SAN 为基准；不会恢复 SAN、取消待裁定提醒或结束已有状态。'
        '一次损失至少 5 点时，临时疯狂还需按规则进行智力检定与人工裁定。</p>'
        f'<div class="card-list">{"".join(cards)}</div></section>'
    )
