from __future__ import annotations

from html import escape
import re
from typing import Any
from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_notebook_communication import notebook_share_form, render_notebook_communications

from coc_runner.domain.investigator_notebook import (
    InvestigatorNotebookEntry, NOTEBOOK_STATUS_LABELS, NotebookStatus,
)
from coc_runner.domain.notebook_evidence import (
    EVIDENCE_KIND_LABELS, EVIDENCE_RELATION_LABELS, MAX_NOTEBOOK_EVIDENCE,
    EvidenceRelation, NotebookEvidenceLink, NotebookEvidenceSelection, NotebookEvidenceSource,
)


def read_notebook_evidence_form(form: dict[str, str]) -> list[NotebookEvidenceSelection] | None:
    if form.get("evidence_form_present") != "true":
        if any(re.fullmatch(r"evidence_(?:relation_)?\d+", key) for key in form):
            raise ValueError("笔记没有存上，请刷新后再试。")
        return None
    if any((match := re.fullmatch(r"evidence_(?:relation_)?(\d+)", key))
           and not 1 <= int(match.group(1)) <= MAX_NOTEBOOK_EVIDENCE for key in form):
        raise ValueError("每条笔记最多选 4 条依据。")
    return [NotebookEvidenceSelection(
        evidence_key=form[f"evidence_{i}"], relation=form.get(f"evidence_relation_{i}") or "follow_up",
    ) for i in range(1, MAX_NOTEBOOK_EVIDENCE + 1) if form.get(f"evidence_{i}")]


def _evidence_body(links: list[NotebookEvidenceLink], session_id: str) -> str:
    if not links:
        return ""
    items = []
    for link in links:
        provenance = "本场" if link.source_session_id == session_id else f"上一场：{link.source_scenario_title}"
        status_label = {"discovered": "已发现", "shared_with_party": "全队都知道", "private_to_actor": "只有你知道"}.get(link.source_status, link.source_status)
        items.append(
            f'<li><span class="tag">{EVIDENCE_RELATION_LABELS[link.relation]}</span> '
            f'<strong>{escape(link.title)}</strong><p class="meta-line">'
            f'{EVIDENCE_KIND_LABELS[link.kind]} · {escape(provenance)} · {escape(status_label)}</p>'
            f'<details><summary>看原文</summary><blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">'
            f'{escape(link.text)}</blockquote></details></li>'
        )
    return (
        '<section class="notebook-evidence"><h4>用到的线索和话</h4>'
        f'<ol>{"".join(items)}</ol></section>'
    )


def _evidence_form(
    sources: list[NotebookEvidenceSource] | None, entry: InvestigatorNotebookEntry | None,
    draft: dict[str, str] | None,
) -> str:
    previous = entry.latest.evidence_links if entry else []
    if sources is None:
        fields = '<input type="hidden" name="evidence_form_present" value="true" />'
        for index, link in enumerate(previous, 1):
            fields += (f'<input type="hidden" name="evidence_{index}" value="{link.evidence_key}" />'
                       f'<input type="hidden" name="evidence_relation_{index}" value="{link.relation.value}" />')
        return fields
    allowed = {source.evidence_key: source for source in [*sources, *previous]}
    current_keys = {source.evidence_key for source in sources}
    rows = []
    for index in range(1, MAX_NOTEBOOK_EVIDENCE + 1):
        old = previous[index - 1] if index <= len(previous) else None
        key = draft.get(f"evidence_{index}", "") if draft is not None and draft.get("evidence_form_present") == "true" else old.evidence_key if old else ""
        relation = draft.get(f"evidence_relation_{index}", "follow_up") if draft is not None and draft.get("evidence_form_present") == "true" else old.relation if old else EvidenceRelation.FOLLOW_UP
        options = '<option value="">不选</option>'
        for candidate_key, source in allowed.items():
            old_label = "（旧）" if candidate_key not in current_keys else ""
            label = f"{EVIDENCE_KIND_LABELS[source.kind]}：{source.title}{old_label}"
            options += f'<option value="{candidate_key}" {"selected" if key == candidate_key else ""}>{escape(label)}</option>'
        relations = "".join(
            f'<option value="{value.value}" {"selected" if relation == value else ""}>{label}</option>'
            for value, label in EVIDENCE_RELATION_LABELS.items()
        )
        rows.append(
            f'<div class="form-grid"><label>依据 {index}<select name="evidence_{index}" '
            f'aria-label="依据 {index}">{options}</select></label>'
            f'<label>它说明<select name="evidence_relation_{index}" '
            f'aria-label="依据 {index} 与想法的关系">{relations}</select></label></div>'
        )
    return (
        '<input type="hidden" name="evidence_form_present" value="true" />'
        '<details><summary>附上线索或别人说过的话（最多 4 条）</summary>'
        + "".join(rows) + '</details>'
    )


def _body(entry: InvestigatorNotebookEntry, session_id: str) -> str:
    latest = entry.latest
    history = "".join(
        f'<li><strong>{escape(revision.title)}</strong> · {NOTEBOOK_STATUS_LABELS[revision.status]}'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(revision.text)}</blockquote>{_evidence_body(revision.evidence_links, session_id)}<span class="meta-line">{local_time(revision.created_at.isoformat())}</span></li>'
        for revision in entry.revisions[:-1]
    )
    provenance = "本场" if entry.source_session_id == session_id else f"上一场：{entry.source_scenario_title}"
    return (
        f'<div class="list-head"><h3>{escape(latest.title)}</h3><span class="tag">{NOTEBOOK_STATUS_LABELS[latest.status]}</span></div>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(latest.text)}</blockquote><p class="meta-line">{escape(provenance)} · 自己的笔记</p>'
        + _evidence_body(latest.evidence_links, session_id)
        + (f'<details><summary>查看旧版本（{len(entry.revisions) - 1}）</summary><ol>{history}</ol></details>' if history else "")
    )


def _form(
    session_id: str, actor_id: str, version: int, entry: InvestigatorNotebookEntry | None = None,
    draft: dict[str, str] | None = None,
    sources: list[NotebookEvidenceSource] | None = None,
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
        <label>标题<input name="title" aria-label="笔记标题" maxlength="80" required value="{escape(title, quote=True)}" /></label>
        <label>内容<textarea name="text" aria-label="笔记内容" maxlength="1200" rows="4" required>{escape(text)}</textarea></label>
        <label>这是<select name="status" aria-label="个人跟进状态">{options}</select></label>
        {_evidence_form(sources, entry, draft)}
        <button class="button-button secondary" type="submit">保存笔记</button>
      </form>
    """


def render_investigator_notebook(
    session_id: str, actor_id: str, view: dict[str, Any], *, draft: dict[str, str] | None = None,
    edit_note_id: str | None = None,
) -> str:
    entries = [InvestigatorNotebookEntry.model_validate(item)
               for item in (view.get("visible_investigator_notebooks") or {}).get(actor_id, [])]
    actor = next((actor for actor in view.get("participants") or [] if actor["actor_id"] == actor_id), {})
    editable = actor.get("kind") == "human" and view.get("session_status") in {"planned", "active", "paused"} and not view.get("keeper_viewing")
    version = int(view.get("state_version") or 0)
    sources = [NotebookEvidenceSource.model_validate(item) for item in view.get("notebook_evidence_options") or []]
    cards = []
    for entry in reversed(entries):
        edit_draft = draft if draft and draft.get("note_id") == entry.note_id else None
        full_editor = bool(edit_draft or edit_note_id == entry.note_id)
        edit = (
            f'<details {"open" if full_editor else ""}><summary>修改</summary>{_form(session_id, actor_id, version, entry, edit_draft, sources if full_editor else None)}</details>'
            f'<a target="_blank" rel="noopener" href="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(actor_id, quote=True)}?notebook_edit_id={escape(entry.note_id, quote=True)}#investigator-notebook">换附上的线索</a>'
            if editable else ""
        )
        share = notebook_share_form(session_id, actor_id, view, entry) if editable else ""
        cards.append(f'<article class="list-card" data-note-id="{escape(entry.note_id, quote=True)}">{_body(entry, session_id)}{edit}{share}</article>')
    creation = (
        f'<details id="investigator-new-note" {"open" if draft and not draft.get("note_id") else ""}><summary>写一条笔记</summary>{_form(session_id, actor_id, version, draft=draft if draft and not draft.get("note_id") else None, sources=sources)}</details>'
        if editable else ''
    )
    return (
        '<section id="investigator-notebook" class="surface"><h2>我的笔记</h2>'
        '<p>只有你和主持人看得到。</p>'
        + ('<p class="helper" role="status">笔记没有存上，你写的字还在下面。看一眼再存。</p>' if draft else '')
        + creation
        + f'<div class="card-list">{"".join(cards) or "<p class=\"empty\">还没有笔记。</p>"}</div></section>'
        + render_notebook_communications(session_id, {**view, "viewer_id": actor_id})
    )


def render_keeper_notebooks(session_id: str, snapshot: dict[str, Any]) -> str:
    notebooks = snapshot.get("investigator_notebooks") or {}
    if not notebooks:
        return ""
    names = {actor["actor_id"]: actor["display_name"] for actor in snapshot.get("participants") or []}
    groups = "".join(
        f'<details><summary>{escape(names[actor])} （{len(entries)} 条）</summary><div class="card-list">'
        + "".join(f'<article class="list-card">{_body(InvestigatorNotebookEntry.model_validate(entry), session_id)}</article>' for entry in reversed(entries))
        + '</div></details>'
        for actor, entries in notebooks.items()
    )
    return (
        '<article id="keeper-investigator-notebooks" class="list-card"><h3>调查员的笔记</h3>'
        + groups + '</article>'
    )
