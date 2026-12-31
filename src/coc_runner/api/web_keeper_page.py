"""Layout of the Keeper's table: what needs doing now on top, one tool tab below."""
from __future__ import annotations

from html import escape
import json
from typing import Any, Mapping
from urllib.parse import quote


def render_keeper_tool(
    title: str, body_html: str, *, hint: str = "", count: int = 0, expanded: bool = False, anchor: str = "",
    fuller: bool = False,
) -> str:
    """A closed drawer with one job. Nothing is drawn when the tool does not apply.

    ``fuller`` tools are rarely needed and stay out of the way at the simple level, unless something in them waits.
    """
    if not body_html.strip():
        return ""
    badge = f'<span class="tab-count" aria-label="{count} 项待处理">{count}</span>' if count else ""
    return (
        f'<details{f" id={chr(34)}{escape(anchor, quote=True)}{chr(34)}" if anchor else ""} class="keeper-tool{" fuller" if fuller and not (expanded or count) else ""}"{" open" if expanded or count else ""}><summary><strong>{escape(title)}</strong>{badge}'
        + (f'<span class="helper">{escape(hint)}</span>' if hint else "")
        + f'</summary><div class="keeper-tool-body">{body_html}</div></details>'
    )


def render_keeper_entry(
    title: str, body_html: str, *, summary: str = "", tags: str = "", css: str = "", anchor: str = "",
    data: Mapping[str, str] | None = None, expanded: bool = False,
) -> str:
    """One person, place or clue inside a drawer: a single line until it is opened."""
    attributes = "".join(f' data-{key}="{escape(value, quote=True)}"' for key, value in (data or {}).items())
    if anchor:
        attributes += f' id="{escape(anchor, quote=True)}"'
    return (
        f'<details class="keeper-entry {css}"{attributes}{" open" if expanded else ""}>'
        f'<summary><strong>{escape(title)}</strong>'
        + (f'<span class="helper">{escape(summary)}</span>' if summary else "")
        + f'{tags}</summary><div class="keeper-entry-body">{body_html}</div></details>'
    )


def default_keeper_tab(
    snapshot: Mapping[str, Any], *, pending_checks: bool = False, npc_feedback: bool = False,
    time_feedback: bool = False, wound_feedback: bool = False, reference_feedback: bool = False,
) -> str:
    """Which tab opens first. It never decides what may be submitted."""
    if npc_feedback:
        return "keeper-tools-npcs"
    if snapshot.get("status") == "completed":
        return "keeper-tools-module" if reference_feedback else "keeper-tools-ending"
    if time_feedback:
        return "keeper-tools-time"
    if wound_feedback:
        return "keeper-tools-wounds"
    if reference_feedback:
        return "keeper-tools-module"
    if urgent_actor_ids(snapshot):
        return "keeper-tools-wounds"
    if pending_checks:
        return "keeper-tools-checks"
    return "keeper-tools-investigation"


def urgent_actor_ids(snapshot: Mapping[str, Any]) -> list[str]:
    """Investigators whose injuries the Keeper must look at."""
    return [
        actor_id for actor_id, state in (snapshot.get("character_states") or {}).items()
        if not state.get("death_confirmed") and (
            state.get("current_hit_points") == 0 or any(state.get(key) for key in (
                "is_unconscious", "is_dying", "rescue_window_open", "pending_damage_context",
            ))
        )
    ]


def waiting_sanity_count(snapshot: Mapping[str, Any]) -> int:
    return sum(
        prompt.get("category") == "san_aftermath" and prompt.get("status") in {"pending", "acknowledged"}
        for prompt in (snapshot.get("progress_state") or {}).get("queued_kp_prompts") or []
    )


def _maximum_hit_points(character: Mapping[str, Any]) -> int:
    if character.get("max_hit_points") is not None:
        return int(character["max_hit_points"])
    attributes = character.get("attributes") or {}
    return max(1, (int(attributes.get("constitution") or 0) + int(attributes.get("size") or 0)) // 10)


_CONDITIONS = (
    ("death_confirmed", "已死亡", "danger"), ("is_dying", "濒死", "danger"), ("is_unconscious", "昏迷", "danger"),
    ("heavy_wound_active", "重伤", "warn"), ("pending_damage_context", "伤害还没算", "warn"),
)


def fill_with(**values: str) -> str:
    """Attribute for a link to a form: these fields are chosen on arrival. It only fills in, it never sends."""
    return f' data-fill="{escape(json.dumps(values, ensure_ascii=False), quote=True)}"'


def bar(kind: str, value: Any, top: Any) -> str:
    share = max(0.0, min(1.0, int(value or 0) / int(top))) if top else 0.0
    return f'<span class="bar {kind}" style="--v:{share:.2f}"></span>'


def render_party(
    snapshot: Mapping[str, Any], prompted: Mapping[str, str] | None = None, *, linked: bool = True, desk: bool = False,
) -> str:
    """Who is where, in what shape, and whether they have spoken this round. ``desk``: the forms are on this very page."""
    session_id = quote(str(snapshot.get("session_id") or ""), safe="")
    turn = snapshot.get("player_turn_status") or {}
    active = snapshot.get("status") == "active"
    submitted = {str(action.get("actor_id")) for action in turn.get("pending_actions") or []}
    waiting = {str(actor) for actor in turn.get("waiting_actor_ids") or []}
    asked = {str(call["target_actor_id"]): str(call["check_label"]) for call in turn.get("check_calls") or []}
    asked |= {str(prompt["structured_action"]["target_actor_id"]): str(prompt["structured_action"]["check_label"])
              for prompt in turn.get("ordinary_check_prompts") or []} | dict(prompted or {})
    attendance = snapshot.get("participant_attendance") or {}
    # Where somebody is only matters once they are not all in the same place.
    apart = len({str(place.get("title")) for place in (snapshot.get("investigator_scenes") or {}).values()}) > 1
    cards = []
    for person in snapshot.get("participants") or []:
        actor_id = str(person.get("actor_id") or "")
        state = (snapshot.get("character_states") or {}).get(actor_id)
        if state is None or person.get("kind") == "keeper":
            continue
        scene = (snapshot.get("investigator_scenes") or {}).get(actor_id) or snapshot.get("current_scene") or {}
        tags = [(label, tone) for key, label, tone in _CONDITIONS if state.get(key)]
        phase = (state.get("sanity_condition") or {}).get("phase")
        if phase in {"bout", "underlying"}:
            tags.append(("疯狂发作" if phase == "bout" else "潜伏疯狂", "danger" if phase == "bout" else "warn"))
        if (attendance.get(actor_id) or {}).get("status") == "absent":
            tags.append(("暂时缺席", ""))
        elif active and actor_id in asked:
            tags.append((f"等掷{asked[actor_id]}", "warn"))
        elif active and actor_id in submitted:
            tags.append(("已行动", "success"))
        elif active and actor_id in waiting:
            tags.append(("还没行动", ""))
        character = person.get("character") or {}
        name = escape(str(person.get("display_name") or actor_id))
        if linked:
            name = f'<a href="/app/sessions/{session_id}/investigator/{quote(actor_id, safe="")}">{name}</a>'
        life, most = state.get("current_hit_points"), _maximum_hit_points(character)
        callable_now = active and (turn.get("check_call_candidates") or {}).get(actor_id, "no") in {None, ""}
        shortcuts = (
            (f'<a href="#keeper-check-call"{fill_with(**{f"call_actor__{actor_id}": "true"})}>检定</a>' if callable_now else "")
            + (f'<a href="#keeper-person-{escape(actor_id, quote=True)}">调整</a>')
        ) if desk and snapshot.get("status") != "completed" else ""
        cards.append(
            '<article class="party-card">'
            f'<div class="list-head"><h3>{name}</h3>'
            + (f'<span class="helper">{escape(str(scene.get("title") or ""))}</span>' if apart else "") + "</div>"
            '<p class="party-stats">'
            f'<span>生命 <b>{escape(str(life))}<small>/{most}</small></b></span>'
            f'<span>理智 <b>{escape(str(state.get("current_sanity")))}</b></span>'
            f'<span>魔法 <b>{escape(str(state.get("current_magic_points")))}</b></span>'
            f'<span>幸运 <b>{escape(str(state.get("current_luck")))}</b></span></p>'
            + bar("life", life, most)
            + '<div class="party-foot">' + "".join(f'<span class="tag {tone}">{escape(label)}</span>' for label, tone in tags)
            + (f'<span class="party-do">{shortcuts}</span>' if shortcuts else "") + "</div></article>"
        )
    return f'<section class="party" aria-label="调查员状态">{"".join(cards)}</section>' if cards else ""


def render_agenda(items: list[str]) -> str:
    """Everything else that is due. Each item is a finished fragment with its own link."""
    shown = [item for item in items if item.strip()]
    if not shown:
        return ""
    return f'<section class="surface keeper-agenda" id="keeper-agenda"><h2>别忘了</h2><div>{"".join(shown)}</div></section>'


def render_next_step(heading: str, detail: str, actions_html: str = "", *, eyebrow: str = "下一步") -> str:
    return (
        '<section id="keeper-next-step" class="surface keeper-next-step">'
        f'<p class="eyebrow">{escape(eyebrow)}</p><h2>{escape(heading)}</h2>'
        + (f"<p>{escape(detail)}</p>" if detail else "")
        + (f'<div class="toolbar">{actions_html}</div>' if actions_html else "")
        + "</section>"
    )
