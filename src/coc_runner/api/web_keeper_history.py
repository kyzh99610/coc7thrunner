from __future__ import annotations

from html import escape
from typing import Literal
from urllib.parse import quote, urlencode

from coc_runner.domain.models import SessionEvent, SessionState, ViewerRole, VisibilityScope
from coc_runner.domain.secrets import is_visible_to_viewer
from coc_runner.domain.session_record import session_history_category
from coc_runner.api.web_recovery_receipts import recovery_receipt_href
from coc_runner.api.web_timed_plot import event_recorded_time_label


HistoryKind = Literal["all", "opening", "declaration", "operation", "rule", "result"]
HistoryScope = Literal["all", "public", "restricted"]
_KINDS = {
    "all": "全部类型", "opening": "开场", "declaration": "玩家声明",
    "operation": "玩家操作", "rule": "规则结果", "result": "正式结果",
}
_SCOPES = {"all": "全部可见范围", "public": "全桌公开", "restricted": "受限记录"}


def keeper_history_href(session_id: str) -> str:
    return f"/app/sessions/{quote(session_id, safe='')}/keeper/history"


def _public(event: SessionEvent) -> bool:
    return is_visible_to_viewer(visibility_scope=event.visibility_scope, visible_to=event.visible_to,
                                viewer_id=None, viewer_role=ViewerRole.INVESTIGATOR)


def _audience(event: SessionEvent, names: dict[str, str]) -> str:
    if _public(event):
        return "全桌公开"
    if event.visibility_scope == VisibilityScope.KP_ONLY:
        return "仅 Keeper"
    recipients = "、".join(names.get(actor, "旧角色") for actor in event.visible_to)
    return f"指定可见：{recipients}（Keeper 可见）" if recipients else "受限记录（未列出接收人）"


def _options(values: dict[str, str], selected: str) -> str:
    return "".join(
        f'<option value="{escape(value, quote=True)}"{" selected" if value == selected else ""}>{escape(label)}</option>'
        for value, label in values.items()
    )


def render_keeper_history(
    session: SessionState, *, query: str = "", actor_id: str = "", kind: HistoryKind = "all",
    scope: HistoryScope = "all", page: int = 1,
) -> str:
    names = {person.actor_id: person.display_name for person in session.participants}
    names[session.keeper_id] = session.keeper_name
    if actor_id and actor_id not in names:
        raise ValueError("所选记录者不在当前人物列表；请清除筛选后重试。")
    query = query.strip()
    needle = query.casefold()
    matches = []
    for event in reversed(session.timeline):
        category = session_history_category(event)
        if category is None or not is_visible_to_viewer(
            visibility_scope=event.visibility_scope, visible_to=event.visible_to,
            viewer_id=None, viewer_role=ViewerRole.KEEPER,
        ):
            continue
        if actor_id and event.actor_id != actor_id:
            continue
        if kind != "all" and category != _KINDS[kind]:
            continue
        if scope != "all" and _public(event) != (scope == "public"):
            continue
        if needle not in event.text.casefold():
            continue
        matches.append((event, category))
    page_count = max(1, (len(matches) + 19) // 20)
    selected_page = min(max(1, page), page_count)
    cards = []
    for event, category in matches[(selected_page - 1) * 20:selected_page * 20]:
        author = names.get(event.actor_id, "桌面记录" if event.actor_id is None else "旧角色")
        receipt = recovery_receipt_href(session.session_id, event)
        receipt_html = (f'<a class="button-link ghost" href="{escape(receipt, quote=True)}">查看恢复回执</a>'
                        if receipt else '')
        time_label = event_recorded_time_label(event.recorded_world_time, event.created_at.isoformat())
        cards.append(
            '<article class="list-card">'
            f'<div class="list-head"><h3>{escape(category)} · {escape(author)}</h3>'
            f'<span class="tag">{escape(_audience(event, names))}</span></div>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(event.text)}</p>'
            f'<p class="list-meta">{escape(time_label)}</p>{receipt_html}</article>'
        )
    filtered = bool(query or actor_id or kind != "all" or scope != "all")
    empty = "没有匹配的正式记录；可调整关键词或清除筛选。" if filtered else "本局还没有可查阅的正式记录。"
    base = keeper_history_href(session.session_id)
    filters = {key: value for key, value in {"q": query, "actor_id": actor_id,
               "kind": kind if kind != "all" else "", "scope": scope if scope != "all" else ""}.items() if value}
    links = "".join(
        '<a class="button-link ghost" href="'
        + escape(base + "?" + urlencode({**filters, "page": number}) + "#keeper-history-results", quote=True)
        + f'">{label}</a>'
        for label, number, available in (
            ("较新的记录", selected_page - 1, selected_page > 1),
            ("较早的记录", selected_page + 1, selected_page < page_count),
        ) if available
    )
    return f"""
      <section class="surface" id="keeper-history-search">
        <h2>查找本局旧记录</h2>
        <p>搜索所有正式历史的正文，不限于最近几条。不搜索人物秘密字段、私人笔记、内部数据或未审草稿。</p>
        <p class="helper">这里是正式玩法记录；导入、回滚等管理事件仍在回顾高级区查阅。</p>
        <form method="get" action="{escape(base, quote=True)}#keeper-history-results" role="search" aria-label="搜索本局完整记录">
          <label>关键词<input name="q" type="search" maxlength="120" value="{escape(query, quote=True)}" placeholder="例如：证人姓名、脚印、侦查"></label>
          <div class="inline-form-grid">
            <label>记录者<select name="actor_id">{_options({'': '全部记录者', **names}, actor_id)}</select></label>
            <label>记录类型<select name="kind">{_options(_KINDS, kind)}</select></label>
            <label>可见范围<select name="scope">{_options(_SCOPES, scope)}</select></label>
          </div>
          <div class="toolbar"><button class="button-button" type="submit">查找记录</button>
            <a class="button-link ghost" href="{escape(base, quote=True)}#keeper-history-search">清除筛选</a></div>
        </form>
      </section>
      <section class="surface" id="keeper-history-results" aria-label="本局记录结果">
        <div class="surface-header"><div><h2>本局完整记录</h2>
          <p>声明只代表尝试，骰点只代表规则结果；以 Keeper 确认的最终结果为准。NPC 说法不等于已证实事实。</p>
        </div><span class="tag">第 {selected_page} / {page_count} 页 · {len(matches)} 条{"匹配记录" if filtered else "记录"}</span></div>
        <div class="card-list">{"".join(cards) or f'<p class="empty" role="status">{empty}</p>'}</div>
        <div class="toolbar">{links}</div>
      </section>
    """
