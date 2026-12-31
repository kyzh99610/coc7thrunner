"""Recognises the browser that the launcher opened: it belongs to the Keeper of every campaign in this folder."""

from __future__ import annotations

import hashlib
import hmac

from fastapi import FastAPI, Request
from fastapi.responses import Response

from coc_runner.host_key import Tickets, browser_token, is_key, writer_token_for


# Browsers keep a cookie for at most 400 days.
LONG_COOKIE_SECONDS = 400 * 24 * 60 * 60


def know_the_host(app: FastAPI, key: str) -> None:
    """Only the service the launcher starts for the Keeper calls this. The players' entrance never does."""
    if is_key(key):
        app.state.host_key = key
        app.state.host_tickets = Tickets(key)


def _key(request: Request) -> str:
    return str(getattr(request.app.state, "host_key", ""))


def _cookie_name(request: Request) -> str:
    """Two copies of the program share 127.0.0.1, and each has its own key."""
    return "coc_runner_host_" + hashlib.sha256(f"name:{_key(request)}".encode("ascii")).hexdigest()[:16]


def is_host(request: Request) -> bool:
    key = _key(request)
    if not key or getattr(request.state, "investigator_guest", False):
        return False
    return hmac.compare_digest(request.cookies.get(_cookie_name(request), "").encode(), browser_token(key).encode())


def host_writer_token(request: Request) -> str:
    return writer_token_for(_key(request)) if is_host(request) else ""


def new_host_writer_token(request: Request) -> str:
    return writer_token_for(_key(request))


def let_the_host_in(request: Request, response: Response) -> None:
    response.set_cookie(
        _cookie_name(request), browser_token(_key(request)), max_age=LONG_COOKIE_SECONDS, httponly=True,
        secure=request.url.scheme == "https", samesite="strict", path="/",
    )
