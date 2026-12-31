from __future__ import annotations

from html import escape
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException
from starlette.requests import Request

from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.api.web_app_layout import render_message_page, render_web_app_shell
from coc_runner.api.web_navigation import render_table_sidebar
from coc_runner.api.web_session_autosaves import autosaves_href
from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.error_details import build_structured_error_detail, shape_validation_error_items


def build_request_validation_detail(
    exc: RequestValidationError,
) -> dict[str, Any]:
    return build_structured_error_detail(
        code="request_validation_failed",
        message="请求参数校验失败",
        scope="request_validation",
        errors=shape_validation_error_items(exc.errors()),
    )


def _reads_as_page(request: Request) -> bool:
    """Someone is looking at this in a browser, so answer with a page instead of JSON."""
    path = request.url.path
    return (path == "/" or path == "/app" or path.startswith("/app/")) and "text/html" in request.headers.get("accept", "")


def _page(message: str, *, status_code: int, title: str = "") -> Response:
    response = render_message_page(message, status_code=status_code, title=title)
    response.headers.update({"Cache-Control": "no-store", "Vary": "Cookie"})
    return response


async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> Response:
    if _reads_as_page(request):
        return _page("有一项没填，或者填的格式不对。请返回上一页检查一下。", status_code=422, title="没有成功")
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(build_request_validation_detail(exc))},
    )


async def missing_page_handler(request: Request, exc: HTTPException) -> Response:
    if exc.status_code not in {404, 405} or not _reads_as_page(request):
        return await http_exception_handler(request, exc)
    return _page("这个地址没有内容，可能是链接旧了或少复制了几个字。", status_code=exc.status_code)


async def unexpected_error_handler(request: Request, exc: Exception) -> Response:
    # Starlette still raises the exception afterwards, so the log keeps the full trace.
    del exc
    if not _reads_as_page(request):
        return PlainTextResponse("Internal Server Error", status_code=500)
    return _page("程序出错了。已经保存的内容都在，请返回重新打开一次；如果还是这样，可以先从自动存档恢复。",
                 status_code=500, title="出错了")


async def stored_session_unreadable_handler(request: Request, exc: StoredSessionUnreadable) -> Response:
    headers = {"Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "no-referrer"}
    path = request.url.path
    if not path.startswith("/app/") or path.endswith(("/live", "/export")):
        return JSONResponse({"detail": {"code": "stored_session_unreadable", "message": str(exc)}},
                            status_code=409, headers=headers)

    sid = request.path_params.get("session_id")
    access = getattr(request.app.state, "session_role_access", None)
    keeper = (
        isinstance(sid, str) and sid == exc.session_id and access is not None
        and "viewer_id" not in request.path_params
        and not getattr(request.state, "investigator_guest", False)
        and (not access.is_protected(sid) or session_role_from_request(request, access, sid) == "keeper")
    )
    if keeper:
        recover = escape(autosaves_href(exc.session_id), quote=True)
        guidance = (
            '<p>可以从自动存档恢复成一个新团，原来的团不会动。没有能用的自动存档，就在启动器里找备份。</p>'
            f'<div class="toolbar"><a class="button-link" href="{recover}">从自动存档恢复</a>'
            '<a class="button-link ghost" href="/app/sessions">← 回到我的团</a></div>'
        )
    else:
        guidance = ('<p>请告诉主持人。恢复成新团后，要用新的加入码。</p>'
                    '<div class="toolbar"><a class="button-link ghost" href="/app/sessions">← 回到我的团</a></div>')
    body = (
        '<section id="stored-session-unreadable" class="page-head"><h1>存档现在读不出来</h1>'
        + guidance + "</section>"
    )
    response = render_web_app_shell(title="存档现在读不出来", sidebar_html=render_table_sidebar(active_section="") if keeper else "",
                                    body_html=body, status_code=409)
    response.headers.update(headers)
    return response
