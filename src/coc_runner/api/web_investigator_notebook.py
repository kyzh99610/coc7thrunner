from __future__ import annotations

from html import escape
from typing import Any
from coc_runner.api.web_notebook_communication import notebook_share_form, render_notebook_communications

from coc_runner.domain.investigator_notebook import (
    InvestigatorNotebookEntry, NOTEBOOK_STATUS_LABELS, NotebookStatus,
)


def _body(entry: InvestigatorNotebookEntry, session_id: str) -> str:
    latest = entry.latest
    history = "".join(
        f'<li><strong>{escape(revision.title)}</strong> · {NOTEBOOK_STATUS_LABELS[revision.status]}'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(revision.text)}</blockquote><span class="meta-line">{escape(revision.created_at.isoformat())}</span></li>'
        for revision in entry.revisions[:-1]
    )
    provenance = "本场" if entry.source_session_id == session_id else f"前案：{entry.source_scenario_title}"
    return (
        f'<div class="list-head"><h3>{escape(latest.title)}</h3><span class="tag">{NOTEBOOK_STATUS_LABELS[latest.status]}</span></div>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(latest.text)}</blockquote><p class="meta-line">{escape(provenance)} · 个人记录，不等同已确认事实</p>'
        + (f'<details><summary>查看旧版本（{len(entry.revisions) - 1}）</summary><ol>{history}</ol></details>' if history else "")
    )


def _form(
    session_id: str, actor_id: str, version: int, entry: InvestigatorNotebookEntry | None = None,
    draft: dict[str, str] | None = None,
) -> str:
    suffix = f"/{escape(entry.note_id, quote=True)}" if entry else ""
    current = entry.latest if entry else None
    title = draft.get("title", "") if draft is not None else current.title if current else ""
    text = draft.get("text", "") if draft is not None else current.text if current else ""
    selected_status = draft.get("status", "question") if draft is not None else current.status if current else NotebookStatus.QUESTION
    options = "".join(
        f'<option value="{status.value}" {"selected" if selected_status == status else ""}>{label}</option>'
        for status, label in NOTEBOOK_STATUS_LABELS.items()
    )
    return f"""
      <form class="form-stack investigator-notebook-form" method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(actor_id, quote=True)}/notebook{suffix}">
        <input type="hidden" name="expected_state_version" value="{version}" />
        <label>笔记标题<input name="title" aria-label="笔记标题" {('data-live-retain="true"' if draft is not None else '')} maxlength="80" required value="{escape(title, quote=True)}" /></label>
        <label>笔记内容<textarea name="text" aria-label="笔记内容" {('data-live-retain="true"' if draft is not None else '')} maxlength="1200" rows="4" required>{escape(text)}</textarea></label>
        <label>个人跟进状态<select name="status" aria-label="个人跟进状态" {('data-live-retain="true"' if draft is not None else '')}>{options}</select></label>
        <button class="button-button secondary" type="submit">{'保存修订（保留旧版本）' if entry else '保存笔记（不提交行动）'}</button>
      </form>
    """


def render_investigator_notebook(
    session_id: str, actor_id: str, view: dict[str, Any], *, draft: dict[str, str] | None = None,
) -> str:
    entries = [InvestigatorNotebookEntry.model_validate(item)
               for item in (view.get("visible_investigator_notebooks") or {}).get(actor_id, [])]
    actor = next((actor for actor in view.get("participants") or [] if actor["actor_id"] == actor_id), {})
    editable = actor.get("kind") == "human" and view.get("session_status") in {"planned", "active", "paused"}
    version = int(view.get("state_version") or 0)
    cards = []
    for entry in reversed(entries):
        edit_draft = draft if draft and draft.get("note_id") == entry.note_id else None
        edit = (
            f'<details {"open" if edit_draft else ""}><summary>修订这条笔记</summary>{_form(session_id, actor_id, version, entry, edit_draft)}</details>'
            if editable else ""
        )
        share = notebook_share_form(session_id, actor_id, view, entry) if editable else ""
        cards.append(f'<article class="list-card" data-note-id="{escape(entry.note_id, quote=True)}">{_body(entry, session_id)}{edit}{share}</article>')
    creation = (
        f'<details id="investigator-new-note" {"open" if draft and not draft.get("note_id") else ""}><summary>新增私人笔记</summary>{_form(session_id, actor_id, version, draft=draft if draft and not draft.get("note_id") else None)}</details>'
        if editable else '<p class="helper">本场笔记只读；继续下一场后可保留旧版本并修订。</p>'
    )
    return (
        '<section id="investigator-notebook" class="surface"><div class="surface-header"><div>'
        '<p class="eyebrow">仅你与 Keeper 可见</p><h2>私人调查笔记</h2>'
        '<p>记录疑问、猜想与下一步调查思路，不占用行动轮。笔记不会变成世界事实，不自动分享或送给 AI。</p>'
        '</div></div>'
        + ('<p class="helper" role="status">这次笔记尚未保存。你的输入仍在下方，请核对最新版本后再手动保存。</p>' if draft else '')
        + creation
        + f'<div class="card-list">{"".join(cards) or "<p class=\"empty\">尚无私人调查笔记。</p>"}</div></section>'
        + render_notebook_communications(session_id, {**view, "viewer_id": actor_id})
    )


def render_keeper_notebooks(session_id: str, snapshot: dict[str, Any]) -> str:
    notebooks = snapshot.get("investigator_notebooks") or {}
    if not notebooks:
        return ""
    names = {actor["actor_id"]: actor["display_name"] for actor in snapshot.get("participants") or []}
    groups = "".join(
        f'<details><summary>{escape(names[actor])} 的私人笔记（{len(entries)}）</summary><div class="card-list">'
        + "".join(f'<article class="list-card">{_body(InvestigatorNotebookEntry.model_validate(entry), session_id)}</article>' for entry in reversed(entries))
        + '</div></details>'
        for actor, entries in notebooks.items()
    )
    return (
        '<article id="keeper-investigator-notebooks" class="list-card"><h3>调查员的私人调查笔记</h3>'
        '<p>以下是玩家自行保存的猜想，不等同世界事实；只读，不替玩家改写，也不自动提交行动或分享给队友。</p>'
        + groups + '</article>'
    )
