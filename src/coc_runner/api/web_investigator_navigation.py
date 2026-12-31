from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote, urlencode

from coc_runner.api.web_clue_reference import render_clue_action_reference
from coc_runner.api.web_clue_handouts import render_clue_handout
from coc_runner.api.web_navigation import (
    nav_group, nav_link, render_seat_links, seen_by_keeper, session_path, status_label, status_pill,
)
from coc_runner.api.web_timed_plot import event_time_html
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS, read_clue_reference
from coc_runner.api.web_archived_clue_reference import render_archived_clue_reference
from coc_runner.domain.archived_clue_reference import archived_clue_reference_payload


def investigator_href(session_id: str, viewer_id: str) -> str:
    return f"/app/sessions/{quote(session_id, safe='')}/investigator/{quote(viewer_id, safe='')}"


def render_investigator_sidebar(
    *, session_id: str, viewer_id: str, view: dict[str, Any], active_section: str,
) -> str:
    workspace = investigator_href(session_id, viewer_id)
    title = str((view.get("scenario") or {}).get("title") or "我的团")
    scene = str((view.get("current_scene") or {}).get("title") or "还没开场")
    status = view.get("session_status") or view.get("status")
    links = [
        ("我的调查员", workspace, "investigator"),
        ("调查回顾", workspace + "/recap", "recap"),
        ("找线索", workspace + "/recap#investigator-recap-clues", "clues"),
        ("调查关系图", workspace + "/investigation-map", "investigation-map"),
        ("往期案件", workspace + "/case-history", "case-history"),
    ]
    keeper = seen_by_keeper.get()
    players = [person for person in view.get("participants") or []
               if isinstance(person, dict) and person.get("kind") == "human"]
    return (
        f'<div class="nav-case"><p>{status_label(status)}</p>'
        f"<strong>{escape(title)}</strong><p>{escape(scene)}</p></div>"
        + (nav_group("主持", [nav_link("← 回到主持台", session_path(session_id, "keeper"))], label="主持导航")
           + render_seat_links(session_id, players, current=viewer_id) if keeper else "")
        + nav_group("调查", [
            nav_link(label, href, active=key == active_section) for label, href, key in links
        ], label="调查员导航")
        + nav_group("跑团桌", [
            nav_link("我的团", "/app/sessions", active=active_section == "sessions"),
            *([] if keeper else [nav_link("切换或退出角色", session_path(session_id, "join"), active=active_section == "access")]),
        ], label="主要导航")
    )


def render_investigator_directory_sidebar() -> str:
    return nav_group("跑团桌", [nav_link("我的团", "/app/sessions", active=True)], label="调查员导航")


def render_investigator_session_card(entry: dict[str, str]) -> str:
    workspace = escape(investigator_href(entry["session_id"], entry["viewer_id"]), quote=True)
    label = {"completed": "看看经过", "planned": "进去等开场", "paused": "回到桌边"}.get(entry["status"], "继续调查")
    return f"""
      <article class="list-card investigator-session-card">
        <div class="list-head"><h3>{escape(entry['title'])}</h3>{status_pill(entry["status"])}</div>
        <p>{escape(entry['display_name'])} · {escape(entry['scene_title'])}</p>
        <div class="toolbar">
          <a class="button-link" href="{workspace}">{label}</a>
          <a class="button-link ghost" href="{workspace}/recap">调查回顾</a>
        </div>
      </article>
    """


def tells_the_story(event: Mapping[str, Any]) -> bool:
    """False for the steps between a Keeper's call for a check and its roll: the call and the roll already say it all."""
    return not (event.get("structured_payload") or {}).get("check_call_action_id")


def render_investigator_history(
    *, session_id: str, viewer_id: str, view: dict[str, Any], page: int, query: str = "", clue_query: str = "",
) -> str:
    query = query.strip()
    needle = query.casefold()

    def searchable_text(event: dict[str, Any]) -> str:
        reference = read_clue_reference(event.get("structured_payload") or {})
        materials = reference.materials if reference else ()
        archived = archived_clue_reference_payload(event.get("structured_payload") or {}).get("archived_clue_reference") or {}
        return "\n".join(str(value or "") for value in (
            event.get("text"),
            *(field for quote in materials for field in (quote.title, quote.text)),
            archived.get("title"), archived.get("text"), archived.get("source_scenario_title"),
        )).casefold()

    events = [event for event in reversed(view.get("visible_events") or [])
              if event.get("is_authoritative") is True and tells_the_story(event)
              and needle in searchable_text(event)]
    page_size = 20
    page_count = max(1, (len(events) + page_size - 1) // page_size)
    selected_page = min(max(1, page), page_count)
    items = events[(selected_page - 1) * page_size:selected_page * page_size]
    cards = "".join(
        '<article class="list-card">'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(str(event["text"]))}</p>'
        f'{render_clue_action_reference(event.get("structured_payload") or {})}'
        f'{render_archived_clue_reference(event.get("structured_payload") or {})}'
        f'<p class="list-meta">{event_time_html(event)}'
        f'{"" if event.get("visibility_scope") == "public" else " · 不是全桌都知道"}</p></article>'
        for event in items
    )
    if not cards:
        message = "没有找到。换个词试试，或清空搜索。" if query else "还没有记录。"
        cards = f'<p class="empty" role="status">{message}</p>'
    recap = investigator_href(session_id, viewer_id) + "/recap"
    clue_filter = {"clue_q": clue_query} if clue_query else {}
    cleared_history = recap + ("?" + urlencode(clue_filter) if clue_filter else "")
    clue_filter_input = (
        f'<input type="hidden" name="clue_q" value="{escape(clue_query, quote=True)}">'
        if clue_query else ""
    )
    clear = (
        f'<a class="button-link ghost" href="{escape(cleared_history, quote=True)}#investigator-recap-history">清空搜索</a>'
        if query else ""
    )
    links = "".join(
        '<a class="button-link ghost" href="'
        + escape(recap + "?" + urlencode({"page": number, **({"q": query} if query else {}), **clue_filter}), quote=True)
        + f'#investigator-recap-history">{label}</a>'
        for label, number, available in (
            ("较新的记录", selected_page - 1, selected_page > 1),
            ("较早的记录", selected_page + 1, selected_page < page_count),
        ) if available
    )
    return f"""
      <section id="investigator-recap-history" class="surface">
        <div class="surface-header"><h2>发生过的事</h2><span class="tag">{len(events)} 条{f" · 第 {selected_page}/{page_count} 页" if page_count > 1 else ""}</span></div>
        <form method="get" action="{escape(recap, quote=True)}#investigator-recap-history" role="search" aria-label="搜索发生过的事">
          {clue_filter_input}
          <label class="sr-only" for="investigator-history-query">搜索发生过的事</label>
          <input id="investigator-history-query" name="q" type="search" maxlength="120" value="{escape(query, quote=True)}"
                 placeholder="例如：钟楼、目击时间、侦查">
          <div class="toolbar"><button class="button-button" type="submit">查找</button>{clear}</div>
        </form>
        <div class="card-list">{cards}</div><div class="toolbar">{links}</div>
      </section>
    """


def render_investigator_clues(
    clues: list[dict[str, Any]], *, recap_href: str, query: str = "", history_query: str = "", history_page: int = 1,
    handouts: Mapping[str, str] | None = None,
) -> str:
    """Search only the clue projection already granted to this investigator."""
    query = query.strip()
    needle = query.casefold()
    handouts = handouts or {}
    matches = [clue for clue in clues if any(needle in str(text or "").casefold() for text in (
        clue.get("title"), clue.get("text"), handouts.get(clue.get("clue_id")),
    ))]
    cards = "".join(
        f'<details class="list-card"{" open" if len(matches) == 1 and query else ""}><summary>'
        f'{escape(str(clue.get("title") or "已知线索"))}</summary>'
        f'<p class="helper">{CLUE_STATUS_LABELS.get(clue.get("status"), "已知")}</p>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(str(clue.get("text") or ""))}</p>'
        f'{render_clue_handout(handouts.get(clue.get("clue_id")))}'
        '</details>'
        for clue in matches
    )
    if not cards:
        message = "没有找到。换个词试试，或清空搜索。" if query else "还没有线索。"
        cards = f'<p class="empty" role="status">{message}</p>'
    history_filters: dict[str, str | int] = {}
    if history_query:
        history_filters["q"] = history_query
    if history_page > 1:
        history_filters["page"] = history_page
    hidden_history = "".join(
        f'<input type="hidden" name="{key}" value="{escape(str(value), quote=True)}">'
        for key, value in history_filters.items()
    )
    cleared_clues = recap_href + ("?" + urlencode(history_filters) if history_filters else "")
    clear = (
        f'<a class="button-link ghost" href="{escape(cleared_clues, quote=True)}#investigator-recap-clues">清空搜索</a>'
        if query else ""
    )
    return (
        '<section id="investigator-recap-clues" class="surface"><h2>我知道的线索</h2>'
        f'<form method="get" action="{escape(recap_href, quote=True)}#investigator-recap-clues"'
        ' role="search" aria-label="搜索我知道的线索">'
        f'{hidden_history}<label for="investigator-clue-query">按标题或内容查找</label>'
        f'<input id="investigator-clue-query" name="clue_q" type="search" maxlength="120" value="{escape(query, quote=True)}"'
        ' placeholder="例如：潮汐记录、信封、目击者">'
        f'<div class="toolbar"><button class="button-button" type="submit">查找</button>{clear}</div></form>'
        f'<p class="helper" role="status">{"找到 " if query else "共 "}{len(matches)} 条线索。</p>'
        f'<div class="card-list">{cards}</div></section>'
    )
