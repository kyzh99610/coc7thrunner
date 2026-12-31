"""The app's own stylesheet, scripts and icon, read once from ``static/`` and served under a content hash."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import Response


ASSET_PREFIX = "/app/assets/"
_STATIC = Path(__file__).with_name("static")
STYLE_FILES = ("look.css", "app.css", "desk.css")
# table.js starts the page once every other script has registered itself, so it comes last.
SCRIPT_FILES = ("core.js", "aids.js", "player.js", "keeper.js", "lobby.js", "scenario.js", "character.js", "map.js", "pictures.js", "autosave.js", "table.js")


def static_text(*names: str) -> str:
    return "\n".join((_STATIC / name).read_text(encoding="utf-8") for name in names)


_ASSETS: dict[str, tuple[bytes, str]] = {
    "app.css": (static_text(*STYLE_FILES).encode("utf-8"), "text/css; charset=utf-8"),
    "app.js": (static_text(*SCRIPT_FILES).encode("utf-8"), "text/javascript; charset=utf-8"),
    "icon.ico": ((_STATIC / "icon.ico").read_bytes(), "image/x-icon"),
}
_VERSION = sha256(b"".join(body for body, _ in _ASSETS.values())).hexdigest()[:12]

router = APIRouter()


def asset_href(name: str) -> str:
    return f"{ASSET_PREFIX}{_VERSION}/{name}"


@router.get(ASSET_PREFIX + "{version}/{name}", include_in_schema=False)
def web_app_asset(version: str, name: str) -> Response:
    if name not in _ASSETS:
        return Response(status_code=404)
    body, media_type = _ASSETS[name]
    # An old page may still ask for its old address; it gets today's file but must not keep it.
    cache = "public, max-age=31536000, immutable" if version == _VERSION else "no-store"
    return Response(body, media_type=media_type, headers={
        "Cache-Control": cache, "X-Content-Type-Options": "nosniff",
    })
