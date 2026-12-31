"""Where a table lives. The two games share join codes, live updates and the players' entrance, but not their pages."""

from __future__ import annotations

from urllib.parse import quote

DND_PREFIX = "dnd-"


def is_dnd(table_id: str) -> bool:
    return table_id.startswith(DND_PREFIX)


def game_at(path: str) -> str:
    """Which game a page belongs to. Pages that serve both have none."""
    if path.startswith("/app/dnd/"):
        return "dnd"
    return "coc" if path == "/app/setup" or path.startswith("/app/sessions/") else ""


def table_path(table_id: str, *parts: str) -> str:
    return "/".join([f"/app/{'dnd' if is_dnd(table_id) else 'sessions'}", *(quote(part, safe="") for part in (table_id, *parts))])


def seat_path(table_id: str, role: str, *parts: str) -> str:
    """The page of whoever holds this role: the keeper's desk, or a player's own page."""
    if role == "keeper":
        return table_path(table_id) if is_dnd(table_id) else table_path(table_id, "keeper")
    return table_path(table_id, "player" if is_dnd(table_id) else "investigator", role, *parts)
