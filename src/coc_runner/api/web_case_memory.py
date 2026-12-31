from __future__ import annotations

from collections.abc import Callable
from html import escape
from typing import Any
from urllib.parse import quote, urlencode

from coc_runner.domain.archived_clue_reference import archived_clue_source
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS


CASE_HISTORY_PAGE_SIZE = 8
OUTCOME_LABELS = {"resolved": "已解决", "partial": "部分解决", "failed": "没能解决", "abandoned": "暂时离开"}
FINDING_LABELS = {
    "partial_fail_forward": "发现了一部分",
    "no_new_information": "没有新发现",
    "private_to_investigator": "个人发现",
    "shared_with_party": "全队都知道",
    "shared_with_selected_investigators": "部分队友知道",
}


def _clue_summary(value: Any, *, full_text: bool) -> str:
    text = " ".join(str(value or "").split())
    return text if full_text or len(text) <= 420 else text[:419].rstrip() + "…"


def _clue_document(clue: dict[str, Any], *, expanded: bool, query: str) -> str:
    original = clue.get("full_text")
    if not expanded:
        return f'<span>{escape(_clue_summary(clue.get("summary"), full_text=False))}</span>'
    if not isinstance(original, str) or not original.strip():
        return (
            f'<span>{escape(_clue_summary(clue.get("summary"), full_text=True))}</span>'
            ''
        )
    matched = bool(query and query.casefold() in " ".join(original.split()).casefold())
    return (
        f'<span>{escape(_clue_summary(clue.get("summary"), full_text=False))}</span>'
        f'<details{" open" if matched else ""} class="case-memory-original">'
        '<summary>看全文</summary>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(original)}</p></details>'
    )


def _clue_row(
    memory: dict[str, Any], clue: dict[str, Any], *, full_text: bool, query: str,
    action_workspace: str | None,
) -> str:
    reference = archived_clue_source(memory, clue) if action_workspace is not None else None
    action_link = (
        f'<a class="button-link ghost" href="{escape(action_workspace + "?" + urlencode({"archived_clue_key": reference.reference_key}), quote=True)}#investigator-free-action">用这条线索行动</a>'
        if reference is not None else ''
    )
    handout = clue.get("player_handout")
    handout_html = ""
    if full_text and isinstance(handout, str) and handout.strip():
        matched = bool(query and query.casefold() in " ".join(handout.split()).casefold())
        handout_html = (
            f'<details class="case-memory-handout"{" open" if matched else ""}>'
            '<summary>看玩家资料</summary>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(handout)}</p></details>'
        )
    return (
        '<li>' + f'<span class="tag {"success" if clue.get("shared_with_party") else ""}">'
        f'{"全队都知道" if clue.get("shared_with_party") else "个人记忆"}</span> '
        f'<strong>{escape(str(clue.get("title") or "未命名线索"))}</strong> '
        f'<span class="tag">{CLUE_STATUS_LABELS.get(clue.get("status"), "已发现")}</span> '
        + _clue_document(clue, expanded=full_text, query=query) + handout_html + action_link + '</li>'
    )


def render_case_memory_cards(
    history: list[dict[str, Any]], *, limit: int,
    include_source_recap_link: bool, full_text: bool = False,
    query: str = "",
    action_workspace: str | None = None,
    personal_source_recap: Callable[[str], str | None] | None = None,
) -> str:
    cards = []
    for memory in reversed(history[-limit:]):
        clue_rows = "".join(
            _clue_row(memory, clue, full_text=full_text, query=query, action_workspace=action_workspace)
            for clue in memory.get("known_clues") or [] if isinstance(clue, dict)
        )
        findings = "".join(
            '<li>'
            f'<span class="tag">{escape(FINDING_LABELS.get(str(finding.get("outcome")), "结果"))}</span> '
            f'<span class="tag">{"全队都知道" if finding.get("shared_with_party") else "部分人知道"}</span> '
            f'<span>{escape(str(finding.get("summary") or ""))}</span>'
            + (f'<p class="helper"><strong>后来更正：</strong>{escape(str(finding["correction_summary"]))}</p>'
               if finding.get("correction_summary") else '') + '</li>'
            for finding in memory.get("investigation_findings") or [] if isinstance(finding, dict)
        )
        findings_section = (
            '<h5>查到过什么</h5>'
            f'<ul class="meta-list case-memory-findings">{findings}</ul>' if findings else ""
        )
        ending_rows = "".join(
            f'<li style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</li>'
            for text in memory.get("personal_endings") or [] if isinstance(text, str)
        )
        personal_section = (
            '<h5>个人结局</h5>'
            f'<ul class="meta-list case-memory-personal-endings">{ending_rows}</ul>' if ending_rows else ""
        )
        follow_up = str(memory.get("public_follow_up_hook") or "").strip()
        source_id = str(memory.get("source_session_id") or "")
        source_link = (
            f'<a class="button-link ghost" href="/app/sessions/{quote(source_id, safe="")}/recap">看那场的回顾</a>'
            if source_id and include_source_recap_link else ""
        )
        personal_href = personal_source_recap(source_id) if source_id and personal_source_recap is not None else None
        if personal_href is not None:
            source_link += (
                f'<a class="button-link ghost" href="{escape(personal_href, quote=True)}" '
                'target="_blank" rel="noopener noreferrer">看那场我的回顾</a>'
            )
        outcome = OUTCOME_LABELS.get(str(memory.get("outcome")), "已结束")
        cards.append(f"""
          <article class="list-card case-memory-card">
            <div class="list-head">
              <h4>第 {escape(str(memory.get('campaign_sequence_number') or '—'))} 场 · {escape(str(memory.get('scenario_title') or '未命名案件'))}</h4>
              <span class="tag">{escape(outcome)}</span>
            </div>
            <p><strong>{escape(str(memory.get('conclusion_title') or '已结束'))}</strong></p>
            <p>{escape(str(memory.get('public_epilogue') or ''))}</p>
            {f'<p class="meta-line"><strong>之后：</strong>{escape(follow_up)}</p>' if follow_up else ''}
            <h5>知道的线索</h5>
            <ul class="meta-list case-memory-clues">{clue_rows or '<li>没有留下线索。</li>'}</ul>
            {personal_section}{findings_section}{source_link}
          </article>
        """)
    return "".join(cards)


def _searchable_case_text(memory: dict[str, Any]) -> str:
    # Search only the already-scoped archive, never the source scenario or snapshot.
    values = [memory.get(key) for key in (
        "scenario_title", "conclusion_title", "public_epilogue", "public_follow_up_hook",
    )]
    for clue in memory.get("known_clues") or []:
        if isinstance(clue, dict):
            values.extend((clue.get("title"), clue.get("summary")))
            values.extend(clue[key] for key in ("full_text", "player_handout") if isinstance(clue.get(key), str))
    for finding in memory.get("investigation_findings") or []:
        if isinstance(finding, dict):
            values.extend((finding.get("summary"), finding.get("correction_summary")))
    values.extend(text for text in memory.get("personal_endings") or [] if isinstance(text, str))
    return "\n".join(" ".join(str(value or "").split()) for value in values).casefold()


def render_case_history_archive(
    history: list[dict[str, Any]], *, base_href: str, query: str, page: int,
    actor_options: list[tuple[str, str]] | None = None, selected_actor_id: str | None = None,
    action_workspace: str | None = None,
    personal_source_recap: Callable[[str], str | None] | None = None,
) -> str:
    query = " ".join(query.split())
    matches = [memory for memory in history if not query or query.casefold() in _searchable_case_text(memory)]
    page_count = max(1, (len(matches) + CASE_HISTORY_PAGE_SIZE - 1) // CASE_HISTORY_PAGE_SIZE)
    selected_page = min(max(page, 1), page_count)
    newest = list(reversed(matches))
    start = (selected_page - 1) * CASE_HISTORY_PAGE_SIZE
    items = newest[start:start + CASE_HISTORY_PAGE_SIZE]
    # Stored history and the shared card renderer both use chronological input.
    cards = render_case_memory_cards(list(reversed(items)), limit=CASE_HISTORY_PAGE_SIZE,
                                     include_source_recap_link=False, full_text=True, query=query,
                                     action_workspace=action_workspace, personal_source_recap=personal_source_recap)
    params = {"actor_id": selected_actor_id} if selected_actor_id is not None else {}
    clear_href = base_href + ("?" + urlencode(params) if params else "")
    actor_selector = ""
    if actor_options is not None:
        options = "".join(
            f'<option value="{escape(actor_id, quote=True)}"{" selected" if actor_id == selected_actor_id else ""}>{escape(name)}</option>'
            for actor_id, name in actor_options
        )
        actor_selector = f'<label>调查员<select name="actor_id">{options}</select></label>'
    links = "".join(
        f'<a class="button-link ghost" href="{escape(base_href + "?" + urlencode({**params, "q": query, "page": number}), quote=True)}#case-history-results">{label}</a>'
        for label, number, available in (
            ("较新的案件", selected_page - 1, selected_page > 1),
            ("较早的案件", selected_page + 1, selected_page < page_count),
        ) if available
    )
    empty = ("没有找到。换个词试试。" if query
             else "还没有往期案件。用同一位调查员开下一场后，这里就会有记录。")
    return f"""
      <section class="surface">
        <form method="get" action="{escape(base_href, quote=True)}" class="form-grid">
          {actor_selector}
          <label>搜索往期案件<input type="search" name="q" value="{escape(query, quote=True)}" maxlength="120" placeholder="剧本、线索或调查记录"></label>
          <div class="toolbar"><button class="button-button" type="submit">查找</button>
            <a class="button-link ghost" href="{escape(clear_href, quote=True)}">清空</a></div>
        </form>
      </section>
      <section id="case-history-results" class="surface">
        <div class="surface-header"><h2>{len(matches)} 场</h2>
          {f'<span class="tag">第 {selected_page}/{page_count} 页</span>' if page_count > 1 else ''}</div>
        <div class="card-list">{cards or f'<p class="empty" role="status">{empty}</p>'}</div>
        <nav class="toolbar" aria-label="往期案件翻页">{links}</nav>
      </section>
    """
