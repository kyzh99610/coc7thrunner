from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote, urlencode

from coc_runner.api.web_clue_reference import render_clue_action_reference
from coc_runner.api.web_clue_handouts import render_clue_handout
from coc_runner.api.web_timed_plot import event_recorded_time_label
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS, read_clue_reference
from coc_runner.api.web_archived_clue_reference import render_archived_clue_reference
from coc_runner.domain.archived_clue_reference import archived_clue_reference_payload


def investigator_href(session_id: str, viewer_id: str) -> str:
    return f"/app/sessions/{quote(session_id, safe='')}/investigator/{quote(viewer_id, safe='')}"


def render_investigator_sidebar(
    *, session_id: str, viewer_id: str, view: dict[str, Any], active_section: str,
) -> str:
    workspace = investigator_href(session_id, viewer_id)
    own_name = next(
        (str(p.get("display_name") or viewer_id) for p in view.get("participants") or []
         if p.get("actor_id") == viewer_id),
        viewer_id,
    )
    title = str((view.get("scenario") or {}).get("title") or "我的本地团")
    scene = str((view.get("current_scene") or {}).get("title") or "等待主持人开场")
    links = [
        ("我的会话", "/app/sessions", "sessions"),
        ("我的调查员", workspace, "investigator"),
        ("我的调查回顾", workspace + "/recap", "recap"),
        ("往期案件", workspace + "/case-history", "case-history"),
        ("已知线索", workspace + "/recap#investigator-recap-clues", "clues"),
        ("已知地点", workspace + "#investigator-known-places", "places"),
        ("调查关系图", workspace + "/investigation-map", "investigation-map"),
        ("切换或退出角色", f"/app/sessions/{quote(session_id, safe='')}/join", "access"),
    ]
    nav = "".join(
        f'<a class="nav-link{" active" if key == active_section else ""}" '
        f'href="{escape(href, quote=True)}"><span class="nav-label">{escape(label)}</span></a>'
        for label, href, key in links
    )
    return f"""
      <section class="brand">
        <p class="brand-kicker">Investigator · 我的角色</p>
        <h1>本地跑团工作台</h1>
        <p>从行动、已知线索和调查回顾继续自己的调查。</p>
      </section>
      <nav class="nav-group" aria-label="调查员导航">
        <h2>我的工作区</h2><div class="nav-stack">{nav}</div>
      </nav>
      <section class="context-card">
        <h2>当前会话</h2>
        <p><strong>{escape(title)}</strong></p>
        <p>我的角色：{escape(own_name)}</p>
        <p>当前场景：{escape(scene)}</p>
        <p class="helper">只展示你已获知的信息；主持人资料不在此导航中。</p>
      </section>
    """


def render_investigator_directory_sidebar() -> str:
    return """
      <section class="brand"><p class="brand-kicker">Investigator</p>
        <h1>本地跑团工作台</h1><p>继续已加入的角色与会话。</p>
      </section>
      <nav class="nav-group" aria-label="调查员导航"><h2>我的工作区</h2>
        <a class="nav-link active" href="/app/sessions">我的会话</a>
      </nav>
    """


def render_investigator_session_card(entry: dict[str, str]) -> str:
    workspace = investigator_href(entry["session_id"], entry["viewer_id"])
    resume_label = {
        "completed": "查看本局记录", "planned": "查看开场准备", "paused": "返回休息中的调查",
    }.get(entry["status"], "继续我的调查")
    status_label = {
        "planned": "等待开场", "active": "调查进行中", "paused": "暂时休息",
        "completed": "本局已结束",
    }.get(entry["status"], "等待主持人确认")
    return f"""
      <article class="list-card investigator-session-card">
        <div class="list-head"><h3>{escape(entry['title'])}</h3>
          <span class="tag">{escape(status_label)}</span></div>
        <p>我的角色：{escape(entry['display_name'])}</p>
        <p>当前场景：{escape(entry['scene_title'])}</p>
        <div class="toolbar">
          <a class="button-link" href="{escape(workspace, quote=True)}">{resume_label}</a>
          <a class="button-link ghost" href="{escape(workspace, quote=True)}/recap">查看我的调查回顾</a>
        </div>
      </article>
    """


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
              if event.get("is_authoritative") is True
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
        f'<p class="list-meta">{escape(event_recorded_time_label(event.get("recorded_world_time"), str(event.get("created_at") or "")))} · '
        f'{"团队公开" if event.get("visibility_scope") == "public" else "已授权可见"}</p></article>'
        for event in items
    )
    if not cards:
        message = "没有找到匹配的可见记录；可换个关键词，或清空搜索查看全部历史。" if query else "还没有可见记录；等待开场或主持人裁定。"
        cards = f'<p class="empty" role="status">{message}</p>'
    recap = investigator_href(session_id, viewer_id) + "/recap"
    clue_filter = {"clue_q": clue_query} if clue_query else {}
    cleared_history = recap + ("?" + urlencode(clue_filter) if clue_filter else "")
    clue_filter_input = (
        f'<input type="hidden" name="clue_q" value="{escape(clue_query, quote=True)}">'
        if clue_query else ""
    )
    clear = (
        f'<a class="button-link ghost" href="{escape(cleared_history, quote=True)}#investigator-recap-history">清空历史搜索</a>'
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
        <div class="surface-header"><div><h2>我的可见历史</h2>
          <p>行动声明和骰点是已记录的尝试，不等同成功；以主持人确认的结果为准。未批准草稿不会进入此回顾。</p>
        </div><span class="tag">第 {selected_page} / {page_count} 页 · {len(events)} 条{"匹配记录" if query else ""}</span></div>
        <form method="get" action="{escape(recap, quote=True)}#investigator-recap-history" role="search" aria-label="搜索我的可见历史">
          {clue_filter_input}
          <label for="investigator-history-query">查找旧发言或裁定</label>
          <p class="helper" id="investigator-history-search-help">按正文及提交时引用的线索搜索本局所有可见历史，而不只当前页；不会搜索未获知信息或未审草稿。</p>
          <input id="investigator-history-query" name="q" type="search" maxlength="120" value="{escape(query, quote=True)}"
                 placeholder="例如：钟楼、目击时间、侦查" aria-describedby="investigator-history-search-help">
          <div class="toolbar"><button class="button-button" type="submit">查找记录</button>{clear}</div>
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
        f'<p class="helper">{CLUE_STATUS_LABELS.get(clue.get("status"), "已知材料，内容仍可核对")}</p>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(str(clue.get("text") or ""))}</p>'
        f'{render_clue_handout(handouts.get(clue.get("clue_id")))}'
        '</details>'
        for clue in matches
    )
    if not cards:
        message = "没有匹配的已知线索。可换个关键词，或清空线索搜索。" if query else "目前还没有获知线索。"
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
        f'<a class="button-link ghost" href="{escape(cleared_clues, quote=True)}#investigator-recap-clues">清空线索搜索</a>'
        if query else ""
    )
    return (
        '<section id="investigator-recap-clues" class="surface"><h2>我已知的线索</h2>'
        '<p>包含已公开和明确分享给你的线索；个人获知不代表全队已经知道。展开可阅读完整正文。</p>'
        + ('<p>也可查找已随线索交付的玩家资料。</p>' if handouts else '')
        + f'<form method="get" action="{escape(recap_href, quote=True)}#investigator-recap-clues"'
        ' role="search" aria-label="搜索我的已知线索">'
        f'{hidden_history}<label for="investigator-clue-query">按线索标题或正文查找</label>'
        f'<input id="investigator-clue-query" name="clue_q" type="search" maxlength="120" value="{escape(query, quote=True)}"'
        ' placeholder="例如：潮汐记录、信封、目击者">'
        f'<div class="toolbar"><button class="button-button" type="submit">查找线索</button>{clear}</div></form>'
        f'<p class="helper" role="status">{"找到 " if query else "已获知 "}{len(matches)} 条线索。</p>'
        f'<div class="card-list">{cards}</div></section>'
    )
