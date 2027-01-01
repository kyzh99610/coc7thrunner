"""Navigation for the keeper's side of the app. Players use web_investigator_navigation."""

from __future__ import annotations

from collections.abc import Mapping
from contextvars import ContextVar
from html import escape
from typing import Any
from urllib.parse import quote, urlencode

from coc_runner.api.web_investigation_map import investigation_map_href
from coc_runner.api.web_keeper_history import keeper_history_href
from coc_runner.domain.models import SessionStatus


STATUS_LABELS: dict[str, str] = {
    SessionStatus.PLANNED.value: "准备开场",
    SessionStatus.ACTIVE.value: "进行中",
    SessionStatus.PAUSED.value: "休息中",
    SessionStatus.COMPLETED.value: "已结束",
}
_STATUS_TONES: dict[str, str] = {
    SessionStatus.PLANNED.value: " warn",
    SessionStatus.ACTIVE.value: " success",
}


# Set for each request by the trust boundary: the host may open a player's page and needs a way back.
seen_by_keeper: ContextVar[bool] = ContextVar("seen_by_keeper", default=False)


def session_path(session_id: str, *parts: str) -> str:
    return "/".join(["/app/sessions", *(quote(part, safe="") for part in (session_id, *parts))])


def status_label(status: object) -> str:
    return STATUS_LABELS.get(str(status or ""), "状态待确认")


def status_pill(status: object) -> str:
    return f'<span class="status-pill{_STATUS_TONES.get(str(status or ""), "")}">{status_label(status)}</span>'


def nav_link(label: str, href: str, *, active: bool = False, meta: str = "", fuller: bool = False) -> str:
    """``fuller`` links wait behind "more" at the simple level, except on their own page."""
    current = ' aria-current="page"' if active else ""
    note = f'<span class="nav-meta">{escape(meta)}</span>' if meta else ""
    return (f'<a class="nav-link{" active" if active else " fuller" if fuller else ""}" href="{escape(href, quote=True)}"{current}>'
            f'<span class="nav-label">{escape(label)}</span>{note}</a>')


def nav_group(heading: str, links: list[str], *, label: str) -> str:
    return (f'<nav class="nav-group" aria-label="{escape(label, quote=True)}"><h2>{escape(heading)}</h2>'
            f'<div class="nav-stack">{"".join(links)}</div></nav>')


def render_table_sidebar(*, active_section: str, session_id: str = "", at_table: bool = False) -> str:
    """Links that make sense whether or not a campaign is open. ``at_table``: one is, so only the way home stays in sight."""
    at_table = at_table or bool(session_id)
    query = "?" + urlencode({"session_id": session_id}) if session_id else ""
    return nav_group("跑团桌" if at_table else "开始", [
        nav_link("我的团", "/app/sessions", active=active_section == "sessions" and not session_id),
        nav_link("开新团", "/app/setup", active=active_section == "setup", fuller=at_table),
        nav_link("人物卡与资料", f"/app/knowledge{query}", active=active_section == "knowledge", fuller=at_table),
        nav_link("我的剧本", "/app/scenarios/workcopies", active=active_section == "scenarios", fuller=at_table),
        nav_link("本地 AI", "/app/local-ai", active=active_section == "local_ai", meta="可选", fuller=at_table),
        nav_link("QQ 群", "/app/chat", active=active_section == "chat", meta="可选", fuller=at_table),
    ], label="主要导航")


def render_seat_links(session_id: str, players: list[dict[str, Any]], *, current: str = "") -> str:
    if not players:
        return ""
    return nav_group("查看玩家视角", [
        nav_link(str(person.get("display_name") or "调查员"),
                 session_path(session_id, "investigator", str(person.get("actor_id") or "")),
                 active=bool(current) and person.get("actor_id") == current)
        for person in players
    ], label="玩家视角")


def render_keeper_sidebar(
    snapshot: Mapping[str, Any] | None, *, active_section: str,
) -> str:
    session_id = str((snapshot or {}).get("session_id") or "")
    if not snapshot or not session_id:
        return render_table_sidebar(active_section=active_section)
    title = str((snapshot.get("scenario") or {}).get("title") or "未命名的团")
    scene = str((snapshot.get("current_scene") or {}).get("title") or "还没开场")
    players = [
        person for person in snapshot.get("participants") or []
        if isinstance(person, dict) and person.get("kind") == "human" and person.get("actor_id") != snapshot.get("keeper_id")
    ]
    case = (
        f'<div class="nav-case"><p>{status_label(snapshot.get("status"))}</p>'
        f"<strong>{escape(title)}</strong><p>{escape(scene)}</p></div>"
    )
    keeper = nav_group("主持", [
        nav_link("主持台", session_path(session_id, "keeper"), active=active_section == "keeper"),
        nav_link("团概况与邀请", session_path(session_id), active=active_section == "sessions"),
        nav_link("主持手册", session_path(session_id, "keeper", "module"), active=active_section == "module"),
        nav_link("调查关系图", investigation_map_href(session_id), active=active_section == "investigation-map", fuller=True),
        nav_link("公开回顾", session_path(session_id, "recap"), active=active_section == "recap", fuller=True),
        nav_link("完整记录", keeper_history_href(session_id), active=active_section == "history", fuller=True),
    ], label="主持导航")
    seats = render_seat_links(session_id, players)
    return case + keeper + seats + render_table_sidebar(active_section=active_section, session_id=session_id)
