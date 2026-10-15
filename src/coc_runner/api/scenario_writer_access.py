from __future__ import annotations

import re
import secrets

from fastapi import Request
from fastapi.responses import Response


WRITER_COOKIE = "coc_runner_scenario_writer"


def writer_token(request: Request) -> str:
    value = request.cookies.get(WRITER_COOKIE, "")
    return value if re.fullmatch(r"[0-9a-f]{64}", value) else ""


def ensure_writer_cookie(request: Request, response: Response, token: str | None = None) -> Response:
    if not writer_token(request):
        response.set_cookie(WRITER_COOKIE, token or secrets.token_hex(32),
            max_age=365 * 24 * 60 * 60, httponly=True, secure=request.url.scheme == "https",
            samesite="strict", path="/app")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response
