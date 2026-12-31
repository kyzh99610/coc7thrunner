"""One campaign at a glance: getting ready before it starts, a summary afterwards."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from html import escape
from typing import Any

from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_navigation import session_path
from coc_runner.table_address import is_dnd, seat_path, table_path


def render_invites(
    session_id: str, seats: Sequence[tuple[str, str, str]], codes: Mapping[str, str], *, played_by_ai: Collection[str] = (),
) -> str:
    """seats are (actor id, name, occupation); codes are only passed to the keeper. Nobody is invited to a seat the AI plays.

    The invite link carries the code in the address fragment, so no server ever sees or logs it.
    """
    join = table_path(session_id, "join")
    rows = "".join(
        f"""
        <div class="invite-row">
          <div><strong>{escape(name)}</strong> <span class="helper">{escape(occupation)}</span></div>
          <div class="toolbar">
            <button class="button-button secondary" type="button" data-invite-code="{escape(codes[actor_id], quote=True)}"
              data-invite-path="{escape(join, quote=True)}" data-invite-name="{escape(name, quote=True)}">复制加入链接</button>
            <a class="button-link ghost" href="{escape(seat_path(session_id, actor_id), quote=True)}">看看玩家页</a>
          </div>
          <details><summary>手动加入</summary>
            <p class="helper">打开 <code>{escape(join)}</code>，输入：</p>
            <code class="role-code" data-actor-id="{escape(actor_id, quote=True)}">{escape(codes[actor_id])}</code></details>
        </div>"""
        for actor_id, name, occupation in seats if actor_id in codes and actor_id not in played_by_ai
    ) + "".join(
        f'''<div class="invite-row"><div><strong>{escape(name)}</strong> <span class="helper">{escape(occupation)}</span></div>
          <div class="toolbar"><span class="tag">由 AI 来玩</span></div></div>'''
        for actor_id, name, occupation in seats if actor_id in played_by_ai
    )
    if all(actor_id in played_by_ai for actor_id, _, _ in seats):
        return rows
    return f"""
      {rows}
      <p id="invite-status" class="helper" role="status" style="margin-top:10px"></p>
      <p class="helper">链接里带着本人的加入码，一人发一条，别发到群里。
        <a href="{escape(table_path(session_id, 'access'), quote=True)}">所有加入码，也可以换新的</a></p>
      <p class="helper">玩家用手机或别的电脑时，先在启动器窗口点“开放…”，再复制链接。</p>"""


def render_lobby(
    *, session_id: str, snapshot: Mapping[str, Any], seats: Sequence[tuple[str, str, str]],
    codes: Mapping[str, str], start_form: str, can_swap_cards: bool,
    played_by_ai: Collection[str] = (),
) -> str:
    cards = (f'<p style="margin-top:10px"><a href="{escape(session_path(session_id, "keeper", "setup-cards"), quote=True)}">'
             '给他们换上做好的人物卡</a></p>' if can_swap_cards else "")
    scenario = snapshot.get("scenario") or {}
    invites = (
        render_invites(session_id, seats, codes, played_by_ai=played_by_ai) if codes else
        '<p class="helper">这个团没有启用加入码，本机浏览器可以直接打开每位调查员的页面。'
        f'<a href="{escape(session_path(session_id, "access"), quote=True)}">启用加入码</a></p>'
    )
    return f"""
      <ol class="lobby-steps">
        <li class="surface" id="lobby-invite"><h2>请玩家入座</h2>{invites}
          {cards}</li>
        <li class="surface" id="lobby-prepare"><h2>翻一遍主持手册</h2>
          <p>{escape(str(scenario.get("hook") or ""))}</p>
          <p class="helper">{"这一桌由 AI 主持。手册里写着真相，自己也要玩的话就别翻。" if (snapshot.get("auto_table") or {}).get("keeper") else
            "手册里有真相、每个地点的线索和人物的打算，只有你能看到。"}</p>
          <div class="toolbar"><a class="button-link secondary" href="{escape(session_path(session_id, 'keeper', 'module'), quote=True)}">打开主持手册</a></div></li>
        <li class="surface" id="lobby-start"><h2>人到齐了就开场</h2>
          <p class="helper">开场后，玩家页会出现第一幕和行动框。随时可以暂停，进度自动保存。</p>
          {start_form}</li>
      </ol>"""


def render_public_events(events: Sequence[Mapping[str, Any]], *, limit: int = 5) -> str:
    rows = "".join(
        f'<li>{escape(str(event.get("text") or ""))} <span class="helper">{local_time(str(event.get("created_at") or ""))}</span></li>'
        for event in list(events)[:limit]
    )
    return f'<ul class="meta-list">{rows}</ul>' if rows else '<p class="empty">还没有公开的进展。</p>'


def render_access_codes(session_id: str, people: Sequence[tuple[str, str, str]]) -> str:
    """people are (role, name, code), the keeper first."""
    join = escape(table_path(session_id, "join"), quote=True)
    rotate = escape(table_path(session_id, "access", "rotate"), quote=True)
    cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head"><h3>{escape(name)}</h3><span class="tag">{"主持人" if role == "keeper" else "玩家" if is_dnd(session_id) else "调查员"}</span></div>
          <code class="role-code" data-actor-id="{escape(role, quote=True)}">{escape(code)}</code>
          <div class="toolbar"><button class="button-button secondary" type="button" data-invite-code="{escape(code, quote=True)}"
            data-invite-path="{join}" data-invite-name="{escape(name, quote=True)}">复制加入链接</button></div>
          <details><summary>换一个新的</summary>
            <p class="helper">旧的马上失效，用旧码进来的浏览器也会退出。{"这个浏览器不受影响。" if role == "keeper" else ""}</p>
            <form method="post" action="{rotate}">
              <input type="hidden" name="role" value="{escape(role, quote=True)}" />
              <input type="hidden" name="expected_code" value="{escape(code, quote=True)}" />
              <input type="hidden" name="revoke_confirmed" value="true" />
              <button class="button-button danger" type="submit" data-confirm="再点一次就换">换新的</button>
            </form></details>
        </article>"""
        for role, name, code in people
    )
    return f"""
      <section class="surface" id="session-role-access">
        <div class="surface-grid">{cards}</div>
        <p id="invite-status" class="helper" role="status"></p>
        <p class="helper">也可以打开 <a href="{join}">加入页</a>，把加入码填进去。</p>
      </section>"""


def render_delete_campaign(session_id: str, *, running: bool) -> str:
    return f"""
      <details class="surface" id="delete-campaign"><summary>删除这个团</summary>
        <p>{"这一局还没结束。" if running else ""}进度、存档和加入码都会删掉，不能恢复。人物卡和剧本会留下。</p>
        <form action="{escape(session_path(session_id, "delete"), quote=True)}" method="post">
          <button class="button-button danger" type="submit" data-confirm>删除</button></form></details>"""
