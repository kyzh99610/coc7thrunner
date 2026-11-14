from __future__ import annotations

from html import escape
from typing import Any, Mapping


def keeper_tool_defaults(
    snapshot: Mapping[str, Any], *, pending_checks: bool = False,
    investigation_feedback: bool = False, npc_feedback: bool = False,
) -> dict[str, bool]:
    """Choose disclosures only; availability and adjudication remain in the forms."""
    combat = (snapshot.get("combat_context") or {}).get("status") == "active"
    chase = (snapshot.get("chase_context") or {}).get("status") in {
        "setup", "active", "awaiting_keeper_resolution",
    }
    states = list((snapshot.get("character_states") or {}).values())
    urgent_wounds = any(
        state.get("current_hit_points") == 0
        or any(state.get(key) for key in (
            "heavy_wound_active", "is_unconscious", "is_dying", "rescue_window_open",
            "pending_damage_context",
        ))
        for state in states
    )
    sanity = any(
        (state.get("sanity_condition") or {}).get("phase") in {"bout", "underlying"}
        for state in states
    ) or any(
        prompt.get("category") == "san_aftermath"
        and prompt.get("status") in {"pending", "acknowledged"}
        for prompt in (snapshot.get("progress_state") or {}).get("queued_kp_prompts") or []
    )
    return {
        "investigation": investigation_feedback or (
            snapshot.get("status") == "active" and not (combat or chase)
        ),
        "checks": pending_checks,
        "npcs": npc_feedback,
        "party": snapshot.get("status") == "planned",
        "combat": combat,
        "chase": chase,
        "time": False,
        "ending": snapshot.get("status") == "completed",
        "wounds": combat or urgent_wounds,
        "sanity": sanity,
    }


def render_keeper_tool_group(
    key: str, title: str, description: str, body_html: str, *, expanded: bool = False,
) -> str:
    return (
        f'<details id="keeper-tools-{escape(key, quote=True)}" '
        f'class="surface collapsible-surface keeper-tool-group" data-keeper-tool'
        f'{" open" if expanded else ""}>'
        '<summary class="collapsible-summary"><span>'
        f'<strong>{escape(title)}</strong><span class="keeper-tool-caption">'
        f'{escape(description)}</span></span></summary>'
        f'<div class="collapsible-body keeper-tool-grid">{body_html}</div></details>'
    )


KEEPER_TOOLS_SCRIPT = r"""
(() => {
  const reveal = target => {
    if (!target?.closest('[data-keeper-tool]')) return false;
    let changed = false;
    for (let parent = target?.parentElement; parent; parent = parent.parentElement) {
      if (parent.matches('details') && !parent.open) {
        parent.open = true;
        changed = true;
      }
    }
    return changed;
  };
  window.CocKeeperTools = {reveal};
  const fromHash = (hash, clicked = false) => {
    if (!hash || hash === '#') return;
    let target;
    try { target = document.getElementById(decodeURIComponent(hash.slice(1))); }
    catch { return; }
    if (!target?.closest('[data-keeper-tool]')) return;
    // A group itself may be linked, not just a field inside it.
    let changed = false;
    if (target.matches('details[data-keeper-tool]') && !target.open) {
      target.open = true;
      changed = true;
    }
    if (reveal(target) || changed || clicked) target.scrollIntoView({block: 'start'});
  };
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey
        || event.shiftKey || event.altKey) return;
    const link = event.target.closest?.('a[href]');
    if (!link || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
    const url = new URL(link.href, window.location.href);
    if (url.origin === window.location.origin && url.pathname === window.location.pathname
        && url.search === window.location.search) fromHash(url.hash, true);
  });
  window.addEventListener('hashchange', () => fromHash(window.location.hash));
  window.addEventListener('pageshow', () => fromHash(window.location.hash));
  fromHash(window.location.hash);
})();
"""
