from __future__ import annotations

import re
import secrets

from fastapi import Request
from fastapi.responses import Response

from coc_runner.api.host_access import host_writer_token


WRITER_COOKIE = "coc_runner_scenario_writer"


def writer_token(request: Request) -> str:
    if shared := host_writer_token(request):
        return shared
    value = request.cookies.get(WRITER_COOKIE, "")
    return value if re.fullmatch(r"[0-9a-f]{64}", value) else ""


def where_drafts_are(request: Request) -> str:
    if host_writer_token(request):
        return "草稿和存档放在一起，备份时也会带上。"
    return "草稿只有这个浏览器看得到，换浏览器前先下载备份。"


def ensure_writer_cookie(request: Request, response: Response, token: str | None = None) -> Response:
    if not writer_token(request):
        response.set_cookie(WRITER_COOKIE, token or secrets.token_hex(32),
            max_age=365 * 24 * 60 * 60, httponly=True, secure=request.url.scheme == "https",
            samesite="strict", path="/app")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response
