from __future__ import annotations

from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from html import escape
import json
import re

from fastapi.responses import HTMLResponse

from coc_runner.api.web_app_assets import asset_href


PRODUCT_NAME = "跑团桌"
# Runs before the first paint, so nothing flashes. Without scripts there is no level, and everything shows.
_EARLY_SCRIPT = (
    'const r=document.documentElement;r.dataset.detail="simple";'
    'try{const t=localStorage.getItem("coc-theme");if(t==="light"||t==="dark")r.dataset.theme=t;'
    'if(localStorage.getItem("coc-detail")==="full")r.dataset.detail="full"}catch(_){}'
)
# Which game this page belongs to, set for each request from its address: it decides how the table looks.
game_on_table: ContextVar[str] = ContextVar("game_on_table", default="")

@dataclass(frozen=True, slots=True)
class LiveTable:
    """One open page: where it hears about changes, and what deserves the reader's attention."""

    changes_href: str
    version: int
    rejoin_href: str
    news: Sequence[tuple[str, str]] = ()

    def attributes(self) -> str:
        news = json.dumps(list(self.news), ensure_ascii=False, separators=(",", ":"))
        return (
            f' data-watch="{escape(self.changes_href, quote=True)}" data-version="{self.version}"'
            f' data-rejoin="{escape(self.rejoin_href, quote=True)}" data-attention="{escape(news, quote=True)}"'
        )


@dataclass(frozen=True)
class PageTab:
    """One tab. Its panel keeps the id that saved links and redirects point at."""

    key: str
    title: str
    body_html: str
    count: int = 0
    icon: str = ""
    full_title: str = ""


def render_tabs(tabs: list[PageTab], *, group_id: str, label: str, default: str, keep: bool = True) -> str:
    """``keep``: come back to the tab that was open last time."""
    return (
        f'<div id="{escape(group_id, quote=True)}" data-tabs data-tab-default="{escape(default, quote=True)}"{"" if keep else " data-tab-fresh"}>'
        f'{_tab_bar(tabs, label=label)}{"".join(map(_tab_panel, tabs))}</div>'
    )


_FINDER = ('<div class="finder" data-finder><input type="search" autocomplete="off" placeholder="找工具，写一两个字" '
           'aria-label="找工具" title="Ctrl+K" /></div>')


def render_desk(
    top_html: str, now: PageTab, tabs: list[PageTab], *, group_id: str, label: str, default: str, finder: bool = False,
) -> str:
    """A place to play at. What is happening lies on the left, and a binder with everything else stands beside it.

    On a narrow screen ``now`` is simply the first tab, and the tabs move to the bottom edge.
    """
    return (
        f'<div class="desk" id="{escape(group_id, quote=True)}" data-tabs data-desk="{escape(now.key, quote=True)}" data-tab-default="{escape(default, quote=True)}">'
        f'<div class="desk-story">{top_html}{_tab_panel(now)}</div>'
        f'<div class="desk-dock">{_tab_bar([now, *tabs], label=label)}'
        f'<div class="desk-pages">{_FINDER if finder else ""}{"".join(map(_tab_panel, tabs))}</div></div></div>'
    )


def _tab_panel(tab: PageTab) -> str:
    return (f'<section class="tab-panel" id="{escape(tab.key, quote=True)}" data-tab-panel="{escape(tab.key, quote=True)}" '
            f'aria-label="{escape(tab.full_title or tab.title, quote=True)}">{tab.body_html}</section>')


def _tab_bar(tabs: list[PageTab], *, label: str) -> str:
    items = "".join(
        f'<a class="tab-link" data-tab-link="{escape(tab.key, quote=True)}" href="#{escape(tab.key, quote=True)}"'
        + (f' title="{escape(tab.full_title, quote=True)}"' if tab.full_title else "") + ">"
        + (f'<i class="icon i-{escape(tab.icon, quote=True)}"></i>' if tab.icon else "") + f"<span>{escape(tab.title)}</span>"
        + (f'<span class="tab-count" aria-label="{tab.count} 项待处理">{tab.count}</span>' if tab.count else "")
        + "</a>"
        for tab in tabs
    )
    return f'<nav class="tab-bar" aria-label="{escape(label, quote=True)}">{items}</nav>'


# The browser presses the first button of a form when somebody types Enter. In a form with one-tap buttons this one
# stands first, so that Enter still sends what the fields say.
ENTER_BUTTON = '<button type="submit" hidden></button>'


def local_time(value: str) -> str:
    """A saved UTC time that the browser rewrites in the reader's own time zone."""
    readable = value.replace("T", " ")[:16]
    if re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:.]+", value):
        value += "Z"  # The database gives times back without saying they are UTC.
    return f'<time data-local datetime="{escape(value, quote=True)}">{escape(readable)}</time>'


def render_web_app_shell(
    *,
    title: str,
    sidebar_html: str,
    body_html: str,
    status_code: int = 200,
    live: LiveTable | None = None,
) -> HTMLResponse:
    lamp = '<p id="table-link" class="table-link" data-state="on"><i></i><span>实时更新中</span></p>' if live else ""
    game = game_on_table.get()
    html = f"""<!doctype html>
    <html lang="zh-CN"{f' data-game="{game}"' if game else ""}>
      <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <title>{escape(title)} · {PRODUCT_NAME}</title>
        <link rel="icon" href="{asset_href('icon.ico')}" />
        <script>{_EARLY_SCRIPT}</script>
        <link rel="stylesheet" href="{asset_href('app.css')}" />
        <script src="{asset_href('app.js')}" defer></script>
      </head>
      <body>
        <a class="skip-link" href="#main-content">跳到正文</a>
        <div class="shell">
          <header class="sidebar">
            <a class="brand-mark" href="/app/sessions">{PRODUCT_NAME}</a>
            <input class="nav-toggle" id="nav-toggle" type="checkbox" aria-label="展开菜单" />
            <label class="nav-toggle-label" for="nav-toggle">菜单</label>
            <div class="sidebar-body">{sidebar_html}</div>
            <footer class="nav-foot">{lamp}
              <button type="button" data-toggle-detail title="简洁只留常用的；完整把每一样工具和选项都摊开">界面 <b>简洁</b></button>
              <button type="button" data-toggle-theme>外观 <b>跟随系统</b></button>
              <button type="button" data-toggle-sound>提示音 <b>开</b></button>
            </footer>
          </header>
          <main class="content" id="main-content"{live.attributes() if live else ""}>{body_html}</main>
        </div>
      </body>
    </html>
    """
    # Pages carry private notes and join codes: never cached, never leaked as a referrer.
    return HTMLResponse(content=html, status_code=status_code,
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "same-origin"})


def render_message_page(
    message: str, *, status_code: int, title: str = "", links: Sequence[tuple[str, str]] = (("← 回到我的团", "/app/sessions"),),
) -> HTMLResponse:
    """A whole page for one refusal: what is wrong, and somewhere to go from here."""
    heading = title or ("没有成功" if status_code in {400, 409} else "打不开这个页面")
    buttons = "".join(
        f'<a class="button-link{" ghost" if place else ""}" href="{escape(href, quote=True)}">{escape(label)}</a>'
        for place, (label, href) in enumerate(links)
    )
    page = render_web_app_shell(
        title=heading, sidebar_html="", status_code=status_code,
        body_html=f'<section class="page-head" role="alert" data-refusal><h1>{escape(heading)}</h1>'
                  f'<p class="summary">{escape(message)}</p><div class="toolbar">{buttons}</div></section>',
    )
    page.headers["Referrer-Policy"] = "no-referrer"
    return page
