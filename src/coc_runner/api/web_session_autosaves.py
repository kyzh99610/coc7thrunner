"""Every automatic save of one campaign: find the moment, look at it, carry on from it."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from urllib.parse import quote, urlencode

from coc_runner.application.session_autosaves import AutosavePage, AutosavePreview
from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_keeper_conflict_guidance import keeper_conflict_guidance
from coc_runner.api.web_keeper_page import render_party
from coc_runner.api.web_navigation import status_pill
from coc_runner.api.web_session_restore_copy import render_restore_copy_identity
from coc_runner.domain.models import ReviewStatus
from coc_runner.domain.investigator_activity import active_defense_block_reason


def autosaves_href(session_id: str, **query: str) -> str:
    base = f"/app/sessions/{quote(session_id, safe='')}/keeper/autosaves"
    return base + ("?" + urlencode(query) if query else "")


def render_unreadable_sessions(session_ids: list[str]) -> str:
    if not session_ids:
        return ""
    cards = "".join(
        '<article class="list-card" style="overflow-wrap:anywhere">'
        f'<h3>这个团现在读不出来</h3>'
        '<p>记录没有丢。可以从自动存档里挑一份，恢复成一个新团。</p>'
        f'<a class="button-link secondary" href="{autosaves_href(session_id)}">看看自动存档</a></article>'
        for session_id in session_ids
    )
    return f'<section class="surface" id="session-recovery-needed"><h2>需要检查的存档（{len(session_ids)}）</h2><div class="card-list">{cards}</div></section>'


def _saved_at(preview_time: datetime) -> str:
    value = preview_time.replace(tzinfo=timezone.utc) if preview_time.tzinfo is None else preview_time
    return local_time(value.astimezone(timezone.utc).isoformat())


def _quiet_change(reason: str) -> str:
    """What a save was about when nothing was added to the story."""
    if "draft" in reason:
        return "写了草稿"
    if "review" in reason:
        return "看过草稿"
    if "note" in reason:
        return "改了笔记"
    if "withdrawn" in reason:
        return "玩家收回了行动"
    if "player_action" in reason:
        return "玩家写了行动"
    return "改了些设置"


def _render_moments(session_id: str, page: AutosavePage, *, before: str | None, selected: str | None) -> str:
    paging = {"before": before} if before else {}
    rows = []
    for index, item in enumerate(page.items):
        older = page.items[index + 1] if index + 1 < len(page.items) else None
        repeats = older is not None and older.last_event_id == item.last_event_id
        what = item.last_event if item.last_event and not repeats else _quiet_change(item.reason)
        href = autosaves_href(session_id, **paging, selected=item.snapshot_id) + "#autosave-preview"
        rows.append(
            f'<li{" aria-current=true" if item.snapshot_id == selected else ""}>'
            f'<a href="{escape(href, quote=True)}">{escape(what[:90] + ("…" if len(what) > 90 else ""))}</a> '
            f'<span class="helper">{_saved_at(item.created_at)}</span></li>'
        )
    return f'<ol class="event-list">{"".join(rows)}</ol>' if rows else '<p class="empty">还没有自动存档。</p>'


def _render_preview(session_id: str, preview: AutosavePreview) -> str:
    state = preview.session
    snapshot = state.model_dump(mode="json")
    pending = sum(draft.review_status == ReviewStatus.PENDING for draft in state.draft_actions)
    events = "".join(f"<li>{escape(event.text)}</li>" for event in state.timeline[-4:])
    return f"""
      <section class="surface" id="autosave-preview" style="overflow-wrap:anywhere">
        <div class="surface-header"><h2>那时的样子</h2>{status_pill(state.status.value)}</div>
        <p class="case-facts"><span>{_saved_at(preview.summary.created_at)}</span>
          <span>{escape(state.scenario.title)}</span><span>地点 <b>{escape(state.current_scene.title)}</b></span>
          {f'<span>{pending} 份草稿等着看</span>' if pending else ''}</p>
        {render_party(snapshot, linked=False)}
        <h3>刚发生的事</h3><ol class="event-list">{events}</ol>
        {_historical_conflict(preview)}
        <form class="form-stack" method="post" style="margin-top:14px"
          action="{escape(autosaves_href(session_id), quote=True)}/{quote(preview.summary.snapshot_id, safe='')}/restore">
          {render_restore_copy_identity(preview.summary.snapshot_id)}
          <input type="hidden" name="expected_snapshot_version" value="{preview.summary.version}" />
          <input type="hidden" name="restore_as_new_session_confirmed" value="true" />
          <p>会多出一个新团，人物、线索和进度都回到那时。现在这个团不变。</p>
          <button class="button-button" type="submit">从这里另开一个团</button>
        </form>
      </section>
    """


def render_autosaves(
    session_id: str, page: AutosavePage | None = None,
    *, preview: AutosavePreview | None = None, error: str | None = None, before: str | None = None,
) -> str:
    keeper_href = f"/app/sessions/{quote(session_id, safe='')}/keeper"
    pages = "".join(
        f'<a class="button-link ghost" href="{escape(href, quote=True)}">{label}</a>' for href, label in (
            (autosaves_href(session_id) if before else "", "最新的"),
            (autosaves_href(session_id, before=page.next_before) if page and page.next_before else "", "更早的自动存档"),
        ) if href
    )
    moments = _render_moments(
        session_id, page, before=before, selected=preview.summary.snapshot_id if preview else None,
    ) if page else ""
    return f"""
      <section class="page-head"><h1>自动存档</h1>
        <p>每次有变化都会存一份。点一个时间，看看那时的样子，再决定要不要从那里接着玩。</p>
        <div class="toolbar"><a class="button-link ghost" href="{keeper_href}#keeper-checkpoints">← 回到主持台</a></div></section>
      {'<p role="alert" class="notice danger">' + escape(error) + '</p>' if error else ''}
      {_render_preview(session_id, preview) if preview is not None else ''}
      {f'<section class="surface"><h2>选一个时间</h2>{moments}<div class="toolbar">{pages}</div></section>' if page else
       f'<p><a href="{autosaves_href(session_id)}">看看别的自动存档</a></p>'}
    """


def _historical_conflict(preview: AutosavePreview) -> str:
    snapshot = preview.session.model_dump(mode="json")
    snapshot['defense_blocked_actor_ids'] = [person.actor_id for person in preview.session.participants
        if active_defense_block_reason(preview.session, person.actor_id)]
    guidance = keeper_conflict_guidance(snapshot, include_paused=True)
    if guidance is None:
        return ""
    return (
        '<div class="feedback-panel" id="autosave-conflict-preview"><h3>那时没处理完的</h3>'
        f'<p>{escape(guidance.phase)} · {escape(guidance.actor_name)} · {escape(guidance.focus_label)}</p>'
        f'<p><strong>{escape(guidance.heading)}</strong></p><p>{escape(guidance.description)}</p></div>'
    )
