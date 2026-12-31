from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.models import VisibilityScope


def render_investigator_places(view: dict[str, Any], *, can_plan: bool = False) -> str:
    """Render only an already scoped view, without deriving routes or live positions."""
    current = view.get("current_scene") or {}
    current_id = current.get("scene_id")
    scenes = [item for item in (view.get("scenario") or {}).get("scenes") or []
              if isinstance(item, dict)]
    places = [current] if current_id else []
    places.extend(item for item in scenes if item.get("scene_id") != current_id)
    clues = {item.get("clue_id"): str(item.get("title") or "已知线索")
             for item in (view.get("scenario") or {}).get("clues") or []
             if isinstance(item, dict)}
    cards: list[str] = []
    for index, place in enumerate(places):
        here = place.get("scene_id") == current_id
        title = str(place.get("title") or "已知地点")
        summary = str(place.get("summary") or "")
        related = [clues[key] for key in place.get("linked_clue_ids") or [] if key in clues]
        related_html = (
            f'<p class="helper">相关线索：{escape("、".join(related))}</p>'
            if related else ""
        )
        plan = ""
        if can_plan and not here:
            source_id = f"investigator-place-plan-{index}"
            scene_id = place.get("scene_id")
            structured = (
                place.get("visibility_scope") == VisibilityScope.PUBLIC
                and isinstance(scene_id, str) and bool(scene_id)
            )
            destination = f' data-adopt-travel-destination="{escape(scene_id, quote=True)}"' if structured else ""
            caption = "写进行动框"
            plan = f"""
              <details><summary>去这里</summary>
                <label>会写进行动框的话<textarea id="{source_id}" rows="2" readonly>我想去{escape(title)}。</textarea></label>
                <button type="button" class="button-button secondary"
                  data-adopt-source="{source_id}" data-adopt-target="investigator-action-text"
                  data-adopt-mode="append" data-adopt-status="investigator-places-status" data-adopt-private-action="true"{destination}
                  data-adopt-status-text="已经写进行动框。补上你去做什么，再交给主持人。">{caption}</button>
              </details>
            """
        cards.append(f"""
          <article class="list-card investigator-known-place">
            <div class="list-head"><h3>{escape(title)}</h3>{'<span class="tag">你在这里</span>' if here else ''}</div>
            <p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(summary)}</p>
            {related_html}{plan}
          </article>
        """)
    content = "".join(cards) or '<p class="empty">还不知道别的地方。</p>'
    return f"""
      <section id="investigator-known-places" class="surface">
        <h2>知道的地方</h2>
        <div class="surface-grid">{content}</div>
        <p id="investigator-places-status" class="helper" role="status" aria-live="polite"></p>
      </section>
    """
