from __future__ import annotations

from html import escape
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.requests import Request

from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.api.web_app_layout import render_web_app_shell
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


async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    del request
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(build_request_validation_detail(exc))},
    )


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
            '<p>可以先预览历史自动存档。确认后只会创建独立恢复副本，不会覆盖或删除原团。</p>'
            f'<p><a class="button-link primary" href="{recover}">查看历史并安全恢复</a></p>'
            '<p>如果没有可用的历史时点，请在启动器里核对团备份。</p>'
        )
    else:
        guidance = '<p>请联系主持人检查存档。恢复为新会话后，请使用主持人发给你的新角色加入码。</p>'
    body = (
        '<section id="stored-session-unreadable" class="surface"><h1>会话存档暂时无法读取</h1>'
        '<p>没有修改本局，也没有自动重试。</p>' + guidance
        + '<p><a class="button-link ghost" href="/app/sessions">返回我的会话</a></p></section>'
    )
    response = render_web_app_shell(title="会话存档暂时无法读取", sidebar_html="<h2>本地跑团工作台</h2>",
                                    body_html=body, status_code=409)
    response.headers.update(headers)
    return response
