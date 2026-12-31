"""The Keeper's own key. The launcher keeps it beside the saves, so any browser it opens is recognised.

Without it the Keeper's right to a campaign would live only in one browser's cookies.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlencode


HOST_KEY_VARIABLE = "COC_RUNNER_HOST_KEY"
OPEN_PATH = "/app/open"
TICKET_SECONDS = 10 * 60


def _sign(key: str, text: str) -> str:
    return hmac.new(key.encode("ascii"), text.encode("utf-8"), hashlib.sha256).hexdigest()


def is_key(value: str) -> bool:
    return re.fullmatch(r"[0-9a-f]{64}", value) is not None


def keep_host_key(path: Path) -> str:
    """Read the key, or write a new one when there is none that can be used."""
    try:
        saved = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        saved = ""
    if is_key(saved):
        return saved
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_hex(32)
    fresh = path.with_suffix(".new")
    fresh.write_text(key, encoding="ascii")
    os.replace(fresh, path)
    return key


def browser_token(key: str) -> str:
    """What a recognised browser holds."""
    return _sign(key, "browser-v1")


def writer_token_for(key: str) -> str:
    """One shelf of drafts for every browser the launcher opens."""
    return _sign(key, "writer-v1")


def open_path(key: str, path: str, *, now: float | None = None) -> str:
    """The address the launcher opens: good for a few minutes, once, and for this page only."""
    stamp, nonce = str(int(time.time() if now is None else now)), secrets.token_hex(12)
    ticket = f"{stamp}.{nonce}.{_sign(key, f'open-v1:{stamp}:{nonce}:{path}')}"
    return f"{OPEN_PATH}?{urlencode({'to': path, 'ticket': ticket})}"


class Tickets:
    """Checks the launcher's addresses and lets each one work once."""

    def __init__(self, key: str) -> None:
        self._key = key
        self._used: dict[str, float] = {}

    def accept(self, ticket: str, path: str, *, now: float | None = None) -> bool:
        moment = time.time() if now is None else now
        found = re.fullmatch(r"([0-9]{1,12})\.([0-9a-f]{24})\.([0-9a-f]{64})", ticket)
        if not found:
            return False
        stamp, nonce, signature = found.groups()
        if not hmac.compare_digest(signature, _sign(self._key, f"open-v1:{stamp}:{nonce}:{path}")):
            return False
        if not -60 <= moment - int(stamp) <= TICKET_SECONDS or nonce in self._used:
            return False
        self._used = {seen: until for seen, until in self._used.items() if until > moment}
        self._used[nonce] = moment + 2 * TICKET_SECONDS
        return True
