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
        summary = str(place.get("summary") or "暂无已公开的地点描述。")
        related = [clues[key] for key in place.get("linked_clue_ids") or [] if key in clues]
        related_html = (
            f'<p class="helper">你已知的关联线索：{escape("、".join(related))}</p>'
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
            caption = "填入前往请求（不提交）" if structured else "加入私密行动文字（不提交）"
            plan = f"""
              <details><summary>提出前往：{escape(title)}</summary>
                <p>这是可修改的行动意图，不是移动结果。请补充你的目的与做法。</p>
                <label>前往意图草稿<textarea id="{source_id}" rows="2" readonly>我想前往{escape(title)}，先确认路线与进入条件，再决定如何调查。</textarea></label>
                <button type="button" class="button-button secondary"
                  data-adopt-source="{source_id}" data-adopt-target="investigator-action-text"
                  data-adopt-mode="append" data-adopt-status="investigator-places-status" data-adopt-private-action="true"{destination}
                  data-adopt-status-text="已填入私密行动文字，原输入保留；尚未提交或移动。">{caption}</button>
                <noscript>可以把这段意图写入下方自由行动，勾选「仅我与 Keeper 可见」后再自行提交。</noscript>
              </details>
            """
        cards.append(f"""
          <article class="list-card investigator-known-place">
            <div class="list-head"><h3>{escape(title)}</h3><span class="tag">{'你在这里' if here else '已获知地点'}</span></div>
            <p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(summary)}</p>
            {related_html}{plan}
          </article>
        """)
    content = "".join(cards) or '<p class="empty">尚未获知其他地点；可向 Keeper 询问或在行动中提出调查方向。</p>'
    return f"""
      <section id="investigator-known-places" class="surface">
        <div class="surface-header"><div>
          <p class="eyebrow">我的调查地点</p><h2>已知地点</h2>
          <p>回看已公开的地点与线索，再决定下一步。已知不等于安全或可以直接进入；路线、移动和后果仍由 Keeper 确认。</p>
        </div></div>
        <div class="surface-grid">{content}</div>
        <p id="investigator-places-status" class="helper" role="status" aria-live="polite">{'可把前往意图加入行动文字，不会自动提交；原输入不会被覆盖。' if can_plan else '当前仅回看地点信息；等待本局与本轮允许行动后，再提出前往意图。'}</p>
      </section>
    """
