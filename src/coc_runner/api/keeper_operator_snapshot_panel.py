from __future__ import annotations

from html import escape
from typing import Any


def _render_operator_snapshot_values(
    values: list[Any],
    *,
    empty_text: str,
    limit: int = 5,
) -> str:
    normalized = [
        str(value)
        for value in values
        if value is not None and str(value) != ""
    ]
    if not normalized:
        return f'<p class="empty-state">{escape(empty_text)}</p>'
    items = "".join(
        f'<li><span class="mono">{escape(value)}</span></li>'
        for value in normalized[:limit]
    )
    overflow = len(normalized) - limit
    return (
        f"<ul>{items}</ul>"
        + (
            f'<p class="meta-line">另有 {escape(str(overflow))} 项未展开。</p>'
            if overflow > 0
            else ""
        )
    )


def render_keeper_operator_turn_snapshot_panel(keeper_view: dict[str, Any] | None) -> str:
    current_view = keeper_view or {}
    canonical_projection = current_view.get("canonical_projection") or {}
    operator_snapshot = canonical_projection.get("keeper_operator_turn_snapshot")
    if not isinstance(operator_snapshot, dict):
        return """
      <section class="panel" id="keeper-operator-turn-snapshot">
        <h2>Keeper Operator Turn Snapshot</h2>
        <p class="empty-state">当前没有可用的 keeper operator turn snapshot。</p>
      </section>
        """

    suggested_actions = operator_snapshot.get("suggested_operator_next_actions") or []
    suggested_action_items = "".join(
        f'<li><span class="mono">{escape(str(action))}</span></li>'
        for action in suggested_actions[:6]
    )
    suggested_action_block = (
        f"<ul>{suggested_action_items}</ul>"
        if suggested_action_items
        else '<p class="empty-state">当前没有建议的下一步入口。</p>'
    )
    pending_draft_ids = operator_snapshot.get("latest_pending_draft_ids") or []
    recent_event_ids = operator_snapshot.get("recent_event_ids") or []
    rollback_candidates = operator_snapshot.get("rollback_target_version_candidates") or []
    owner_kinds = operator_snapshot.get("coverage_owner_kinds_present") or []

    return f"""
      <section class="panel" id="keeper-operator-turn-snapshot">
        <h2>Keeper Operator Turn Snapshot</h2>
        <p class="help">KP 首屏概览：当前局面、待审草稿和下一步入口优先显示；内部版本与索引信息以弱化诊断形式保留。</p>
        <div class="summary-grid">
          <details class="summary-card debug-card">
            <summary>State identity · 诊断详情</summary>
            <ul>
              <li>session_id：<code>{escape(str(operator_snapshot.get('session_id') or '—'))}</code></li>
              <li>state_version：<span class="mono">{escape(str(operator_snapshot.get('state_version') or '—'))}</span></li>
              <li>projection_from_version：<span class="mono">{escape(str(operator_snapshot.get('projection_generated_from_version') or '—'))}</span></li>
              <li>language：<span class="mono">{escape(str(operator_snapshot.get('language') or '—'))}</span></li>
            </ul>
          </details>
          <article class="summary-card">
            <h3>Current situation</h3>
            <ul>
              <li>scene：{escape(str(operator_snapshot.get('current_scene_title') or operator_snapshot.get('active_scene_id') or '无'))}</li>
              <li>beat：{escape(str(operator_snapshot.get('current_beat_title') or operator_snapshot.get('active_beat_id') or '无'))}</li>
              <li>open objectives：<span class="mono">{escape(str(operator_snapshot.get('open_objective_count') or 0))}</span></li>
              <li>unresolved consequences：<span class="mono">{escape(str(operator_snapshot.get('unresolved_consequence_count') or 0))}</span></li>
              <li>keeper-only / hidden：<span class="mono">{escape(str(operator_snapshot.get('hidden_or_keeper_only_consequence_count') or 0))}</span></li>
            </ul>
          </article>
          <article class="summary-card">
            <h3>Pending review</h3>
            <ul>
              <li>pending drafts：<span class="mono">{escape(str(operator_snapshot.get('pending_draft_action_count') or 0))}</span></li>
              <li>pending reviews：<span class="mono">{escape(str(operator_snapshot.get('pending_review_count') or 0))}</span></li>
              <li>needs approval：<span class="mono">{escape(str(operator_snapshot.get('needs_explicit_approval_count') or 0))}</span></li>
              <li>stale drafts：<span class="mono">{escape(str(operator_snapshot.get('stale_draft_count') or 0))}</span></li>
            </ul>
            {_render_operator_snapshot_values(pending_draft_ids, empty_text='当前没有 pending draft id。', limit=3)}
          </article>
          <details class="summary-card debug-card">
            <summary>Consequence & coverage · 诊断详情</summary>
            <ul>
              <li>bucket coverage：<span class="mono">{escape(str(bool(operator_snapshot.get('has_bucket_coverage'))).lower())}</span></li>
              <li>membership coverage：<span class="mono">{escape(str(bool(operator_snapshot.get('has_membership_coverage'))).lower())}</span></li>
              <li>edge coverage：<span class="mono">{escape(str(bool(operator_snapshot.get('has_edge_coverage'))).lower())}</span></li>
              <li>owner kinds：{escape(', '.join(str(kind) for kind in owner_kinds) or '无')}</li>
            </ul>
            <h4>Top source keys</h4>
            {_render_operator_snapshot_values(operator_snapshot.get('top_source_index_keys') or [], empty_text='当前没有 top source index key。', limit=3)}
            <h4>Top relation keys</h4>
            {_render_operator_snapshot_values(operator_snapshot.get('top_relation_keys') or [], empty_text='当前没有 top relation key。', limit=3)}
            <h4>Top coverage keys</h4>
            {_render_operator_snapshot_values(operator_snapshot.get('top_coverage_keys') or [], empty_text='当前没有 top coverage key。', limit=3)}
            <h4>Affected owners</h4>
            {_render_operator_snapshot_values(operator_snapshot.get('affected_owner_keys') or [], empty_text='当前没有 affected owner key。', limit=3)}
            <h4>Unresolved keys</h4>
            {_render_operator_snapshot_values(operator_snapshot.get('top_unresolved_consequence_keys') or [], empty_text='当前没有 top unresolved consequence key。', limit=3)}
          </details>
          <article class="summary-card">
            <h3>Recent timeline</h3>
            <ul>
              <li>recent events：<span class="mono">{escape(str(operator_snapshot.get('recent_event_count') or 0))}</span></li>
              <li>latest change version：<span class="mono">{escape(str(operator_snapshot.get('latest_canonical_change_version') or '—'))}</span></li>
            </ul>
            <p>{escape(str(operator_snapshot.get('latest_event_summary') or '当前没有最近事件摘要。'))}</p>
            {_render_operator_snapshot_values(recent_event_ids, empty_text='当前没有 recent event id。', limit=3)}
          </article>
          <article class="summary-card">
            <h3>Recovery / next actions</h3>
            <ul>
              <li>can rollback：<span class="mono">{escape(str(bool(operator_snapshot.get('can_rollback'))).lower())}</span></li>
              <li>latest checkpoint：<span class="mono">{escape(str(operator_snapshot.get('latest_checkpoint_id') or '无'))}</span></li>
              <li>checkpoint count：<span class="mono">{escape(str(operator_snapshot.get('checkpoint_count') or 0))}</span></li>
            </ul>
            {_render_operator_snapshot_values(rollback_candidates, empty_text='当前没有 rollback candidate。', limit=3)}
            <h4>Suggested actions</h4>
            {suggested_action_block}
          </article>
        </div>
      </section>
    """
