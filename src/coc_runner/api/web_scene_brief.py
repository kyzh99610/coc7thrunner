"""What the Keeper needs to know about the place being played, without opening the manual."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.models import ClueProgressState, SessionStatus

NARRATION_BOX = "keeper-narration-text"
_FOUND = {
    ClueProgressState.SHARED_WITH_PARTY: "大家都知道", ClueProgressState.DISCOVERED: "有人发现了",
    ClueProgressState.PRIVATE_TO_ACTOR: "有人知道", ClueProgressState.PARTIALLY_UNDERSTOOD: "知道一部分",
}


def can_narrate(snapshot: Mapping[str, Any]) -> bool:
    """There is nothing to tell before the game starts and after it ends, so the box is not there either."""
    return snapshot.get("status") in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}


def clue_anchor(clue_id: object) -> str:
    return f"keeper-clue-{clue_id}"


def render_scene_brief(snapshot: Mapping[str, Any]) -> str:
    """The text to read out, the secrets, the clues with what became of them, and who is standing here."""
    scenario = snapshot.get("scenario") or {}
    here = str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    scene = next((one for one in scenario.get("scenes") or [] if one.get("scene_id") == here), None)
    if scene is None:
        return ""
    summary = str(scene.get("summary") or "").strip()
    read = f'<p class="read-aloud">{escape(summary)}</p>' if summary else ""
    if summary and can_narrate(snapshot):
        read += f'<p class="quick"><button type="button" data-put="{escape(summary, quote=True)}" data-into="{NARRATION_BOX}">放进叙述框</button></p>'
    notes = "".join(f'<p class="keeper-only">{escape(str(note))}</p>' for note in scene.get("keeper_notes") or [] if str(note).strip())
    return read + notes + _clues(scenario, scene) + _people(snapshot, here)


def _clues(scenario: Mapping[str, Any], scene: Mapping[str, Any]) -> str:
    linked = {str(key) for key in scene.get("linked_clue_ids") or []}
    rows = []
    for clue in scenario.get("clues") or []:
        if str(clue.get("clue_id")) not in linked:
            continue
        found = _FOUND.get(clue.get("status"), "")
        ways = "；".join(str(path) for path in clue.get("alternate_paths") or [])
        tag = f'<span class="tag success">{found}</span>' if found else '<span class="tag warn">核心</span>' if clue.get("core_clue_flag") else ""
        link = ("" if clue.get("status") == ClueProgressState.SHARED_WITH_PARTY
                else f'<a href="#{escape(quote(clue_anchor(clue["clue_id"]), safe=""), quote=True)}">公开</a>')
        rows.append(f'<li class="{"found" if found else ""}"><p><b>{escape(str(clue.get("title") or ""))}</b> {tag}{link}</p>'
                    f'<p>{escape(str(clue.get("text") or ""))}</p>' + (f'<p class="helper">{escape(ways)}</p>' if ways and not found else "") + "</li>")
    return f'<h3>这里的线索</h3><ul class="brief-list">{"".join(rows)}</ul>' if rows else ""


def _people(snapshot: Mapping[str, Any], here: str) -> str:
    runtime = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    present = [
        npc for npc in (snapshot.get("scenario") or {}).get("npcs") or []
        if (state := runtime.get(npc.get("npc_id")) or {}).get("present_in_scene") and state.get("active_scene_id") in {None, here}
    ]
    links = "".join(
        f'<a href="#{escape(quote(f"keeper-npc-card-{npc["npc_id"]}", safe=""), quote=True)}">{escape(str(npc.get("name") or ""))}</a>' for npc in present)
    return f'<h3>谁在这里</h3><p class="quick">{links}</p>' if links else ""
