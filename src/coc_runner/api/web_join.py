"""Seats and join codes: taking a seat, giving it up, and handing out new codes. Both games use these pages."""

from __future__ import annotations

from collections.abc import Sequence
import hashlib
import hmac
from html import escape
import re

from fastapi import Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from coc_runner.api.host_access import is_host
from coc_runner.api.local_web_trust import (
    clear_session_role_cookie, session_role_cookie_value, session_role_from_request, set_session_role_cookie,
)
from coc_runner.api.web_app_layout import render_message_page, render_web_app_shell
from coc_runner.api.web_forms import read_form_payload
from coc_runner.api.web_investigator_navigation import render_investigator_directory_sidebar
from coc_runner.api.web_navigation import render_table_sidebar
from coc_runner.api.web_session_lobby import render_access_codes
from coc_runner.table_address import seat_path, table_path

_CODE = re.compile(r"[0-9a-f]{64}")


def login_marker(request: Request, session_id: str) -> str:
    """Which login a page was drawn for, so an old page cannot end a newer one."""
    return hashlib.sha256(session_role_cookie_value(request, session_id).encode()).hexdigest()


def show_join_page(request: Request, session_id: str, *, left: bool = False, can_continue: bool = False) -> HTMLResponse:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id):
        return render_message_page("这个加入码用不了，请向主持人要一份新的。", status_code=404)
    role = session_role_from_request(request, access, session_id)
    player_only = getattr(request.state, "investigator_guest", False)
    return render_join_page(session_id, current_role=None if player_only and role == "keeper" else role, login_marker=login_marker(request, session_id),
                            left=left, player_only=player_only, always_keeper=role == "keeper" and is_host(request), can_continue=can_continue)


def render_join_page(
    session_id: str,
    *,
    invalid_code: bool = False,
    current_role: str | None = None,
    login_marker: str = "",
    left: bool = False,
    player_only: bool = False,
    can_continue: bool = False,
    always_keeper: bool = False,
) -> HTMLResponse:
    """Where somebody takes a seat with a code, sees which seat this browser has, or gives it up."""
    join_href = table_path(session_id, "join")
    current_access = ""
    if current_role:
        destination = seat_path(session_id, current_role)
        # The browser that the launcher opened is always the Keeper's: there is nothing to leave.
        leave = "" if always_keeper else f"""
            <form method="post" action="{escape(join_href, quote=True)}" class="form-stack">
              <input type="hidden" name="intent" value="logout" />
              <input type="hidden" name="expected_role" value="{escape(current_role, quote=True)}" />
              <input type="hidden" name="login_marker" value="{escape(login_marker, quote=True)}" />
              <button class="button-button secondary" type="submit">退出</button>
            </form>
            <p class="helper">只退出这个浏览器，存档不受影响。</p>"""
        current_access = f"""
          <section class="surface" id="current-session-role">
            <h2>你已经在这一团里{'（主持人）' if current_role == 'keeper' else ''}</h2>
            <a class="button-link" href="{escape(destination, quote=True)}">回到我的页面</a>
            {leave}
          </section>
        """
    if player_only:
        note = "如果浏览器提示证书不受信任，先别填。请主持人把证书发给你，装上再打开。"
    elif current_role == "keeper":
        note = "这里是给玩家入座的。你填了玩家的加入码，这个浏览器就换成那位玩家；" + (
            "想变回主持人，从启动器再打开一次。" if always_keeper else "想变回主持人，再填自己的加入码。")
    else:
        note = "加入码由主持人发给你，每人一个。"
    carry_on = f"""
          <section class="surface keeper-next-step" id="continue-investigator-seat">
            <h2>继续我原来的调查员</h2>
            <p>你上一场的调查员可以直接接着玩这一场，不用加入码。</p>
            <form method="post" action="{escape(join_href, quote=True)}">
              <button class="button-button" name="intent" value="continue-previous" type="submit">进入我的下一场</button>
            </form>
          </section>
        """ if can_continue else ""
    body = (
        f"""<section class="page-head"><h1>入座</h1>
          <p>{"" if can_continue else "向主持人要你自己的加入码。"}每位玩家用自己的设备或浏览器。</p>
          {"" if player_only else '<div class="toolbar"><a class="button-link ghost" href="/app/sessions">← 回到我的团</a></div>'}</section>"""
        + (
            '<p class="notice warn">加入码不对，或不是这个团的。请再问主持人。</p>'
            if invalid_code
            else ""
        )
        + ('<p class="notice">已退出。存档不受影响，用加入码可以再进来。</p>' if left else "")
        + current_access + carry_on
        + f"""
        <section class="surface">
          <form method="post" action="{escape(join_href, quote=True)}" class="form-stack">
            <label>加入码
              <input name="code" type="password" autocomplete="off" minlength="64" maxlength="64" required title="加入码不完整，请整段复制。" />
            </label>
            <button class="button-button" type="submit">入座</button>
          </form>
          <p class="helper">{note}</p>
        </section>
        """
    )
    response = render_web_app_shell(
        title="入座",
        sidebar_html=render_investigator_directory_sidebar() if player_only else render_table_sidebar(active_section="sessions"),
        body_html=body,
        status_code=status.HTTP_403_FORBIDDEN if invalid_code else status.HTTP_200_OK,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def leave_seat(request: Request, session_id: str, form: dict[str, str]) -> Response:
    access = request.app.state.session_role_access
    role = session_role_from_request(request, access, session_id)
    submitted = str(form.get("login_marker") or "")
    if (not role or (getattr(request.state, "investigator_guest", False) and role == "keeper") or form.get("expected_role") != role
            or not _CODE.fullmatch(submitted) or not hmac.compare_digest(login_marker(request, session_id), submitted)):
        return render_message_page("身份刚刚变了，没有退出。请刷新后再看。", status_code=409)
    response = RedirectResponse(f"{table_path(session_id, 'join')}?left=1", status_code=303)
    clear_session_role_cookie(response, request=request, access=access, session_id=session_id)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def render_access_page(session_id: str, people: Sequence[tuple[str, str, str]], *, sidebar_html: str, notice: str = "") -> HTMLResponse:
    """people are (role, name, code), the keeper first."""
    body = f"""
      <section class="page-head"><h1>加入码</h1><p>每人一个，私下发给本人。换了设备或浏览器，用它就能回来。</p>
        <div class="toolbar"><a class="button-link ghost" href="{escape(seat_path(session_id, 'keeper'), quote=True)}">← 回到主持台</a></div></section>
      {f'<section class="notice-panel success" data-flash><p>{escape(notice)}</p></section>' if notice else ""}
      {render_access_codes(session_id, people)}"""
    return render_web_app_shell(title="加入码", sidebar_html=sidebar_html, body_html=body)


async def rotate_join_code(request: Request, session_id: str, player_roles: Sequence[str]) -> Response:
    access = request.app.state.session_role_access
    if session_role_from_request(request, access, session_id) != "keeper":
        return render_message_page("只有主持人能换加入码。", status_code=403)
    form = await read_form_payload(request)
    role, expected = form.get("role") or "", form.get("expected_code") or ""
    if role not in {"keeper", *player_roles} or form.get("revoke_confirmed") != "true" or not _CODE.fullmatch(expected):
        return render_message_page("加入码没有换。请回到邀请页，选好是谁的再换。", status_code=400)
    page = table_path(session_id, "access")
    try:
        replacement = await run_in_threadpool(access.rotate_code, session_id, role, expected)
    except ValueError:
        return render_message_page("加入码刚刚已经换过了，没有再换一次。", status_code=409, links=(("看最新的加入码", page),))
    response = RedirectResponse(f"{page}?access_updated=1", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    if role == "keeper":
        set_session_role_cookie(response, access=access, request=request, session_id=session_id, role=role,
                                secure=request.url.scheme == "https", issued_code=replacement)
    return response
