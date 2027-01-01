"""Playing from a QQ group: which way in, and which group belongs to which campaign. The host's computer only."""
from __future__ import annotations

from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_forms import read_form_payload
from coc_runner.application.chat_runner import ChatConfiguration, ChatRunner
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.infrastructure.chat_connectors import onebot_address

HERE = "/app/chat"
router = APIRouter(prefix=HERE, tags=["web-app"])
_KINDS = {"official": "QQ 官方机器人", "onebot": "自己装的协议端（OneBot v11）"}
_KEPT = "已经存着，不改就空着"


def _secret(name: str, label: str, kept: bool) -> str:
    return (f'<label>{label}<input type="password" name="{name}" maxlength="200" autocomplete="off"'
            f' placeholder="{_KEPT if kept else ""}" /></label>')


def _line(runner: ChatRunner, active: ChatConfiguration) -> str:
    if active.kind == "off":
        return "<h2>现在没有接</h2><p>选一种填好，就能在群里玩。</p>"
    status = runner.status
    again = "" if status.on and not status.trouble else '<button name="operation" value="again" type="submit" class="button-button secondary">再连一次</button>'
    return (f"<h2>{_KINDS[active.kind]}</h2><p{' role=\"alert\"' if status.trouble else ''}>{escape(status.doing)}</p>"
            f'<form class="toolbar" method="post" action="{HERE}">{again}'
            '<button name="operation" value="off" type="submit" class="button-button ghost">断开，不接了</button></form>')


def _tables(runner: ChatRunner, sessions: list[SessionState]) -> str:
    if not sessions:
        return '<section class="surface"><h2>哪个团在群里玩</h2><p class="empty">还没有正在玩的克苏鲁团。</p></section>'
    cards = []
    for session in sessions:
        found = runner.table.room_of(session.session_id)
        called = {person.actor_id: person.display_name for person in session.participants}
        if found:
            seated = "、".join(called[actor] for actor in found[1].chairs if actor in called)
            inside = (f"<p>已经接着一个群。{f'坐下的人物：{escape(seated)}。' if seated else '还没有人坐下。'}</p>"
                      f'<form method="post" action="{HERE}"><input type="hidden" name="session_id" value="{escape(session.session_id, quote=True)}" />'
                      '<button name="operation" value="leave" type="submit" class="button-button ghost">和这个群断开</button></form>')
        else:
            inside = f'<p>在群里发：<strong class="preserve-lines">开桌 {runner.table.open_code(session.session_id)}</strong></p><p class="helper">半小时内有效，用一次就换。</p>'
        cards.append(f'<article class="list-card"><h3>{escape(session.scenario.title)}</h3>{inside}</article>')
    return f'<section class="surface"><h2>哪个团在群里玩</h2><div class="card-list">{"".join(cards)}</div></section>'


def _page(request: Request, sessions: list[SessionState], *, problem: str = "", chosen: str = "", status_code: int = 200) -> HTMLResponse:
    from coc_runner.api.routes.web_app import _render_sidebar

    runner: ChatRunner = request.app.state.chat
    active = runner.store.configuration()
    open_now = chosen or active.kind
    body = f"""<header class="page-head"><h1>在 QQ 群里玩</h1><p>群里说的话就是行动，主持人讲的结果发回群里，只给一个人看的私聊他。规则和骰子还是这台电脑在算。</p></header>
      {f'<section class="detail-error" role="alert"><h2>没有成功</h2><p>{escape(problem)}</p></section>' if problem else ""}
      <section class="surface">{_line(runner, active)}</section>
      {_tables(runner, sessions) if active.kind != "off" else ""}
      <section class="surface"><h2>{"换一种接法" if active.kind != "off" else "选一种接法"}</h2>
        <p class="helper">接上以后，这个群的对话会经过腾讯的服务器。不接就什么都不会发出去。</p>
        <details{" open" if open_now == "official" else ""}><summary>QQ 官方机器人（推荐）</summary>
          <p>到 QQ 开放平台（q.qq.com）建一个机器人，把它的编号和密钥填在这里。个人建的机器人，只能进你自己当群主或管理员的群。群里要 @ 它，它才听得见。</p>
          <form method="post" action="{HERE}" class="form-stack"><input type="hidden" name="kind" value="official" />
            <div class="field-grid"><label>机器人编号（AppID）<input name="app_id" inputmode="numeric" maxlength="40" value="{escape(active.app_id, quote=True)}" required /></label>
            {_secret("secret", "密钥（AppSecret）", bool(active.secret))}</div>
            <button name="operation" value="connect" type="submit" class="button-button">存好，连上</button></form></details>
        <details{" open" if open_now == "onebot" else ""}><summary>自己装的协议端（OneBot v11）</summary>
          <p>用小号登录的那种，比如 NapCat。腾讯不允许这样用，账号可能被封，别拿大号试。群里 @ 它，或者用“。”开头，它才当成行动。</p>
          <form method="post" action="{HERE}" class="form-stack"><input type="hidden" name="kind" value="onebot" />
            <div class="field-grid"><label>协议端的地址（只能是这台电脑）<input name="address" maxlength="120" value="{escape(active.address or "ws://127.0.0.1:3001", quote=True)}" required /></label>
            {_secret("token", "口令（没设就空着）", bool(active.token))}</div>
            <button name="operation" value="connect" type="submit" class="button-button secondary">存好，连上</button></form></details>
      </section>"""
    return render_web_app_shell(title="在 QQ 群里玩", sidebar_html=_render_sidebar(active_section="chat"), body_html=body, status_code=status_code)


def _playing(request: Request) -> list[SessionState]:
    sessions = request.app.state.session_service
    found = []
    for session_id in sessions.list_session_ids():
        try:
            session = sessions.repository.get(session_id)
        except ValueError:  # Cannot be read; the campaign list says so.
            continue
        if session and session.status != SessionStatus.COMPLETED:
            found.append(session)
    return sorted(found, key=lambda session: session.updated_at, reverse=True)[:8]


@router.get("", response_class=HTMLResponse)
def chat_page(request: Request) -> HTMLResponse:
    return _page(request, _playing(request))


@router.post("", response_class=HTMLResponse)
async def chat_submit(request: Request) -> Response:
    form = await read_form_payload(request)
    runner: ChatRunner = request.app.state.chat
    before, operation, kind = runner.store.configuration(), form.get("operation"), form.get("kind") or ""
    try:
        if operation == "leave":
            await run_in_threadpool(runner.table.leave, form.get("session_id") or "")
            return RedirectResponse(HERE, status_code=303)
        if operation == "off":
            wanted = before.model_copy(update={"kind": "off"})
        elif operation == "again":
            wanted = before
        elif operation == "connect" and kind == "official":
            wanted = ChatConfiguration(**{**before.model_dump(), "kind": kind, "app_id": form.get("app_id") or "", "secret": form.get("secret") or before.secret})
        elif operation == "connect" and kind == "onebot":
            wanted = ChatConfiguration(**{**before.model_dump(), "kind": kind, "address": onebot_address(form.get("address") or ""), "token": form.get("token") or before.token})
        else:
            raise ValueError("没有这个操作，什么都没有改。")
        await run_in_threadpool(runner.store.configure, wanted)
        await run_in_threadpool(runner.start)
        return RedirectResponse(HERE, status_code=303)
    except ValueError as exc:
        problem = "编号只有数字，密钥和口令里不能有空格或汉字。" if isinstance(exc, ValidationError) and "complete" not in str(exc) and "请填" not in str(exc) else (
            "请填机器人编号和密钥。" if isinstance(exc, ValidationError) else str(exc))
        return await run_in_threadpool(lambda: _page(request, _playing(request), problem=problem, chosen=kind, status_code=400))
