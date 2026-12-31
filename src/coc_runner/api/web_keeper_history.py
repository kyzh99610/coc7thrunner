from __future__ import annotations

from html import escape
from typing import Literal
from urllib.parse import quote, urlencode

from coc_runner.domain.models import SessionEvent, SessionState, ViewerRole, VisibilityScope
from coc_runner.domain.secrets import is_visible_to_viewer
from coc_runner.domain.session_record import session_history_category
from coc_runner.api.web_recovery_receipts import recovery_receipt_href
from coc_runner.api.web_timed_plot import event_time_html


HistoryKind = Literal["all", "opening", "declaration", "operation", "rule", "result"]
HistoryScope = Literal["all", "public", "restricted"]
_KINDS = {
    "all": "全部类型", "opening": "开场", "declaration": "玩家的行动",
    "operation": "玩家操作", "rule": "规则结果", "result": "正式结果",
}
_SCOPES = {"all": "不管谁能看到", "public": "全桌公开", "restricted": "不是全桌都知道的"}


def keeper_history_href(session_id: str) -> str:
    return f"/app/sessions/{quote(session_id, safe='')}/keeper/history"


def _public(event: SessionEvent) -> bool:
    return is_visible_to_viewer(visibility_scope=event.visibility_scope, visible_to=event.visible_to,
                                viewer_id=None, viewer_role=ViewerRole.INVESTIGATOR)


def _audience(event: SessionEvent, names: dict[str, str]) -> str:
    if _public(event):
        return "全桌公开"
    if event.visibility_scope == VisibilityScope.KP_ONLY:
        return "只有主持人看得到"
    recipients = "、".join(names.get(actor, "以前的角色") for actor in event.visible_to)
    return f"只有{recipients}看得到" if recipients else "只有部分人看得到"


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
        raise ValueError("没有这个人，请清除筛选再试。")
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
        author = names.get(event.actor_id, "系统" if event.actor_id is None else "以前的角色")
        receipt = recovery_receipt_href(session.session_id, event)
        receipt_html = (f'<a href="{escape(receipt, quote=True)}">查看恢复记录</a>'
                        if receipt else '')
        audience = "" if _public(event) else f'<span class="tag warn">{escape(_audience(event, names))}</span> '
        cards.append(
            f'<li><p class="preserve-lines">{escape(event.text)}</p>'
            f'<p class="helper">{audience}{event_time_html(event.model_dump(mode="json"))} · '
            f'{escape(category)} · {escape(author)}</p>{receipt_html}</li>'
        )
    filtered = bool(query or actor_id or kind != "all" or scope != "all")
    empty = "没有找到。换个词，或清空筛选。" if filtered else "还没有记录。"
    base = keeper_history_href(session.session_id)
    filters = {key: value for key, value in {"q": query, "actor_id": actor_id,
               "kind": kind if kind != "all" else "", "scope": scope if scope != "all" else ""}.items() if value}
    links = "".join(
        '<a class="button-link ghost" href="'
        + escape(base + "?" + urlencode({**filters, "page": number}) + "#keeper-history-results", quote=True)
        + f'">{label}</a>'
        for label, number, available in (
            ("更新的", selected_page - 1, selected_page > 1),
            ("更早的", selected_page + 1, selected_page < page_count),
        ) if available
    )
    return f"""
      <section class="surface" id="keeper-history-search">
        <form method="get" action="{escape(base, quote=True)}#keeper-history-results" role="search" aria-label="搜索完整记录">
          <div class="form-line"><label><input name="q" type="search" maxlength="120" value="{escape(query, quote=True)}"
              aria-label="找什么" placeholder="找一个词，例如：脚印、侦查、某人的名字"></label>
            <button class="button-button secondary" type="submit">查找</button>
            {f'<a class="button-link ghost" href="{escape(base, quote=True)}">看全部</a>' if filtered else ''}</div>
          <details{" open" if actor_id or kind != "all" or scope != "all" else ""}><summary>更多条件</summary>
            <div class="field-grid">
              <label>谁做的<select name="actor_id">{_options({'': '所有人', **names}, actor_id)}</select></label>
              <label>哪一类<select name="kind">{_options(_KINDS, kind)}</select></label>
              <label>谁看得到<select name="scope">{_options(_SCOPES, scope)}</select></label>
            </div></details>
        </form>
      </section>
      <section class="surface" id="keeper-history-results" aria-label="记录">
        <div class="surface-header"><h2>{"找到" if filtered else "一共"} {len(matches)} 条</h2>
          {f'<span class="helper">第 {selected_page} / {page_count} 页</span>' if page_count > 1 else ''}</div>
        {f'<ol class="event-list">{"".join(cards)}</ol>' if cards else f'<p class="empty" role="status">{empty}</p>'}
        <div class="toolbar">{links}</div>
      </section>
    """
