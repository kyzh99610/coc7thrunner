from __future__ import annotations

from collections.abc import Iterator
from html import escape
from typing import Any

from coc_runner.api.web_app_layout import local_time
from coc_runner.domain.archived_clue_reference import (
    ArchivedClueActionReference, archived_clue_source, archived_clue_reference_payload,
)
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS


ARCHIVED_CLUE_PICKER_PAGE_SIZE = 6


def _archived_documents(
    history: list[dict[str, Any]],
) -> Iterator[tuple[ArchivedClueActionReference, dict[str, Any]]]:
    for memory in reversed(history):
        for clue in memory.get("known_clues") or []:
            if (source := archived_clue_source(memory, clue)) is not None:
                yield source, clue


def archived_handout_text(history: list[dict[str, Any]], reference_key: str) -> str | None:
    matches = [clue.get("player_handout") for source, clue in _archived_documents(history)
               if source.reference_key == reference_key]
    if len(matches) == 1 and isinstance(matches[0], str) and matches[0].strip():
        return matches[0]
    return None


def archived_clue_picker_page(
    history: list[dict[str, Any]], query: str, page: int, *, reference_key: str | None = None,
    search_handouts: bool = False,
) -> dict[str, Any]:
    normalized = " ".join(query.split()).casefold() if reference_key is None else ""
    matches: dict[str, dict[str, Any]] = {}
    for source, clue in _archived_documents(history):
        key = source.reference_key
        if key in matches or (reference_key is not None and key != reference_key):
            continue
        original = clue.get("full_text")
        handout = clue.get("player_handout") if search_handouts else None
        has_handout = isinstance(handout, str) and bool(handout.strip())
        searchable = " ".join((source.source_scenario_title, source.title,
                               original if isinstance(original, str) and original.strip() else source.text,
                               handout if has_handout else ""))
        if normalized and normalized not in " ".join(searchable.split()).casefold():
            continue
        status = CLUE_STATUS_LABELS.get(source.status, "旧线索")
        matches[key] = {
            "key": key, "title": source.title, "case": source.source_scenario_title,
            "text": source.text, "status": status, "summary_only": source.summary_only, "excerpt": source.text_is_excerpt,
        }
        if has_handout:
            matches[key]["handout_available"] = True
    pages = max(1, (len(matches) + ARCHIVED_CLUE_PICKER_PAGE_SIZE - 1) // ARCHIVED_CLUE_PICKER_PAGE_SIZE)
    page = min(max(page, 1), pages)
    start = (page - 1) * ARCHIVED_CLUE_PICKER_PAGE_SIZE
    return {"items": list(matches.values())[start:start + ARCHIVED_CLUE_PICKER_PAGE_SIZE],
            "page": page, "pages": pages, "total": len(matches)}


def render_archived_clue_selector(
    history: list[dict[str, Any]], *, archive_href: str, selected_key: str | None = None,
) -> str:
    sources = {}
    for memory in history:
        for clue in memory.get("known_clues") or []:
            reference = archived_clue_source(memory, clue)
            if reference is not None:
                sources[reference.reference_key] = reference
    if not sources:
        return '<p class="helper">你没有这条以前的线索。</p>' if selected_key else ''
    recent = list(reversed(list(sources)))[0:24]
    if selected_key in sources and selected_key not in recent:
        recent.insert(0, selected_key)
    options = "".join(
        f'<option value="{key}"{" selected" if key == selected_key else ""}>'
        f'{escape(sources[key].source_scenario_title)} · {escape(sources[key].title)} · '
        f'{CLUE_STATUS_LABELS.get(sources[key].status, "旧线索")}</option>' for key in recent
    )
    return (
        '<label>用到以前的哪条线索'
        f'<select name="archived_clue_key" aria-label="用到以前的线索">'
        f'<option value=""{" selected" if selected_key not in sources else ""}>不用旧线索</option>{options}</select></label>'
        + ('<p class="helper">你的档案里没有刚才那条旧线索，请重新选。</p>'
           if selected_key is not None and selected_key not in sources else '')
        + f'<details class="list-card" data-archived-clue-picker data-url="{escape(archive_href, quote=True)}">'
        '<summary>找更早的线索</summary>'
        '<label>搜索往期线索<input type="search" maxlength="120" data-archive-query placeholder="线索、手稿原文或案件名"></label>'
        '<button type="button" class="button-button secondary" data-archive-load>查找</button>'
        '<p role="status" aria-live="polite" data-archive-status>留空就看最近的。</p>'
        '<div class="card-list" data-archive-results></div>'
        '<div class="toolbar"><button type="button" class="button-button ghost" data-archive-prev hidden>上一页</button> '
        '<button type="button" class="button-button ghost" data-archive-next hidden>下一页</button></div>'
        f'<p><a href="{escape(archive_href, quote=True)}" target="_blank" rel="noopener noreferrer">'
        '打开往期案件</a></p></details>'
    )


def render_archived_clue_reference(structured_action: dict[str, Any]) -> str:
    payload = archived_clue_reference_payload(structured_action)
    if not payload:
        return ""
    reference = payload["archived_clue_reference"]
    status_label = CLUE_STATUS_LABELS.get(reference["status"], "没有记录核实到哪一步")
    return (
        '<details class="archived-clue-action-reference"><summary>用到的往期线索 · '
        f'{escape(reference["title"])}</summary><p class="helper">来自：{escape(reference["source_scenario_title"])} · '
        f'{local_time(reference["archived_at"])} · {status_label}</p>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(reference["text"])}</blockquote>'
        + ('<p class="helper">以前只存了摘要，没有全文。</p>' if reference["summary_only"] else '')
        + ('<p class="helper">内容太长，这里只显示开头。</p>' if reference["text_is_excerpt"] else '')
        + '<p class="helper">以后线索改了，这里还是你交出去时的样子。</p></details>'
    )
