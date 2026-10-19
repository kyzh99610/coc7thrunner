from __future__ import annotations

from html import escape
import re
from typing import Any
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
            raise ValueError("依据表单不完整，请刷新笔记后重新核对。")
        return None
    if any((match := re.fullmatch(r"evidence_(?:relation_)?(\d+)", key))
           and not 1 <= int(match.group(1)) <= MAX_NOTEBOOK_EVIDENCE for key in form):
        raise ValueError("每条笔记最多关联 4 条依据。")
    return [NotebookEvidenceSelection(
        evidence_key=form[f"evidence_{i}"], relation=form.get(f"evidence_relation_{i}") or "follow_up",
    ) for i in range(1, MAX_NOTEBOOK_EVIDENCE + 1) if form.get(f"evidence_{i}")]


def _evidence_body(links: list[NotebookEvidenceLink], session_id: str) -> str:
    if not links:
        return ""
    items = []
    for link in links:
        provenance = "本场" if link.source_session_id == session_id else f"前案：{link.source_scenario_title}"
        status_label = {"discovered": "已发现", "shared_with_party": "已向全桌公开", "private_to_actor": "个人已知"}.get(link.source_status, link.source_status)
        items.append(
            f'<li><span class="tag">{EVIDENCE_RELATION_LABELS[link.relation]}</span> '
            f'<strong>{escape(link.title)}</strong><p class="meta-line">'
            f'{EVIDENCE_KIND_LABELS[link.kind]} · {escape(provenance)} · 记录时：{escape(status_label)}</p>'
            f'<details><summary>查看记录时的依据</summary><blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">'
            f'{escape(link.text)}</blockquote></details></li>'
        )
    return (
        '<section class="notebook-evidence"><h4>关联依据 · 个人推理</h4>'
        '<p class="helper">以下是保存时已知内容的快照，关系由你判断，不代表事实已证实。'
        '后续更正请以线索与证言区为准；修订笔记时可明确换用新记录。</p>'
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
        return fields + f'<p class="helper">本次保留原有 {len(previous)} 条依据；添加或替换依据请先打开本条笔记的关联入口。</p>'
    allowed = {source.evidence_key: source for source in [*sources, *previous]}
    current_keys = {source.evidence_key for source in sources}
    rows = []
    for index in range(1, MAX_NOTEBOOK_EVIDENCE + 1):
        old = previous[index - 1] if index <= len(previous) else None
        key = draft.get(f"evidence_{index}", "") if draft is not None and draft.get("evidence_form_present") == "true" else old.evidence_key if old else ""
        relation = draft.get(f"evidence_relation_{index}", "follow_up") if draft is not None and draft.get("evidence_form_present") == "true" else old.relation if old else EvidenceRelation.FOLLOW_UP
        options = '<option value="">不关联依据</option>'
        for candidate_key, source in allowed.items():
            old_label = " · 已保留的旧记录" if candidate_key not in current_keys else ""
            label = f"{EVIDENCE_KIND_LABELS[source.kind]}：{source.title}{old_label}"
            options += f'<option value="{candidate_key}" {"selected" if key == candidate_key else ""}>{escape(label)}</option>'
        relations = "".join(
            f'<option value="{value.value}" {"selected" if relation == value else ""}>{label}</option>'
            for value, label in EVIDENCE_RELATION_LABELS.items()
        )
        retain = ' data-live-retain="true"' if draft is not None else ""
        rows.append(
            f'<div class="form-grid"><label>依据 {index}<select name="evidence_{index}" '
            f'aria-label="依据 {index}"{retain}>{options}</select></label>'
            f'<label>依据 {index} 与想法的关系<select name="evidence_relation_{index}" '
            f'aria-label="依据 {index} 与想法的关系"{retain}>{relations}</select></label></div>'
        )
    return (
        '<input type="hidden" name="evidence_form_present" value="true" />'
        '<details><summary>关联已知线索或 NPC 原话（可选，最多 4 条）</summary>'
        '<p class="helper">只可选择你已经知道的记录。支持、矛盾与追问只是个人判断；'
        '保存不会公开线索、替你提交行动、修改 NPC 或发给 AI。原文快照会随笔记保留到下一场。</p>'
        + "".join(rows) + '</details>'
    )


def _body(entry: InvestigatorNotebookEntry, session_id: str) -> str:
    latest = entry.latest
    history = "".join(
        f'<li><strong>{escape(revision.title)}</strong> · {NOTEBOOK_STATUS_LABELS[revision.status]}'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(revision.text)}</blockquote>{_evidence_body(revision.evidence_links, session_id)}<span class="meta-line">{escape(revision.created_at.isoformat())}</span></li>'
        for revision in entry.revisions[:-1]
    )
    provenance = "本场" if entry.source_session_id == session_id else f"前案：{entry.source_scenario_title}"
    return (
        f'<div class="list-head"><h3>{escape(latest.title)}</h3><span class="tag">{NOTEBOOK_STATUS_LABELS[latest.status]}</span></div>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(latest.text)}</blockquote><p class="meta-line">{escape(provenance)} · 个人记录，不等同已确认事实</p>'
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
        <label>笔记标题<input name="title" aria-label="笔记标题" {('data-live-retain="true"' if draft is not None else '')} maxlength="80" required value="{escape(title, quote=True)}" /></label>
        <label>笔记内容<textarea name="text" aria-label="笔记内容" {('data-live-retain="true"' if draft is not None else '')} maxlength="1200" rows="4" required>{escape(text)}</textarea></label>
        <label>个人跟进状态<select name="status" aria-label="个人跟进状态" {('data-live-retain="true"' if draft is not None else '')}>{options}</select></label>
        {_evidence_form(sources, entry, draft)}
        <button class="button-button secondary" type="submit">{'保存修订（保留旧版本）' if entry else '保存笔记（不提交行动）'}</button>
      </form>
    """


def render_investigator_notebook(
    session_id: str, actor_id: str, view: dict[str, Any], *, draft: dict[str, str] | None = None,
    edit_note_id: str | None = None,
) -> str:
    entries = [InvestigatorNotebookEntry.model_validate(item)
               for item in (view.get("visible_investigator_notebooks") or {}).get(actor_id, [])]
    actor = next((actor for actor in view.get("participants") or [] if actor["actor_id"] == actor_id), {})
    editable = actor.get("kind") == "human" and view.get("session_status") in {"planned", "active", "paused"}
    version = int(view.get("state_version") or 0)
    sources = [NotebookEvidenceSource.model_validate(item) for item in view.get("notebook_evidence_options") or []]
    cards = []
    for entry in reversed(entries):
        edit_draft = draft if draft and draft.get("note_id") == entry.note_id else None
        full_editor = bool(edit_draft or edit_note_id == entry.note_id)
        edit = (
            f'<details {"open" if full_editor else ""}><summary>修订这条笔记</summary>{_form(session_id, actor_id, version, entry, edit_draft, sources if full_editor else None)}</details>'
            f'<a target="_blank" rel="noopener" href="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(actor_id, quote=True)}?notebook_edit_id={escape(entry.note_id, quote=True)}#investigator-notebook">为本条笔记选择 / 更新关联依据（新页，不丢本页输入）</a>'
            if editable else ""
        )
        share = notebook_share_form(session_id, actor_id, view, entry) if editable else ""
        cards.append(f'<article class="list-card" data-note-id="{escape(entry.note_id, quote=True)}">{_body(entry, session_id)}{edit}{share}</article>')
    creation = (
        f'<details id="investigator-new-note" {"open" if draft and not draft.get("note_id") else ""}><summary>新增私人笔记</summary>{_form(session_id, actor_id, version, draft=draft if draft and not draft.get("note_id") else None, sources=sources)}</details>'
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
