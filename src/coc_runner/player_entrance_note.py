"""A note from the launcher to the Keeper's service: which campaign other devices can reach now, and where."""

from __future__ import annotations

import json
import os
from pathlib import Path

from coc_runner.table_address import table_path


NOTE = "entrance.json"


def leave_note(folder: Path, *, session_id: str, invite_url: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    fresh = folder / (NOTE + ".new")
    fresh.write_text(json.dumps({"session_id": session_id, "invite_url": invite_url}), encoding="utf-8")
    os.replace(fresh, folder / NOTE)


def clear_note(folder: Path) -> None:
    (folder / NOTE).unlink(missing_ok=True)


def invite_url_for(folder: Path | None, session_id: str) -> str:
    """The join address other devices can open, or nothing when this campaign is not open to them."""
    if folder is None:
        return ""
    try:
        note = json.loads((folder / NOTE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(note, dict) or note.get("session_id") != session_id:
        return ""
    url = str(note.get("invite_url") or "")
    return url if url.startswith("https://") and url.endswith(table_path(session_id, "join")) else ""
