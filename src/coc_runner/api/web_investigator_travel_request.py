from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from html import escape
from typing import Any

from coc_runner.domain.investigator_travel_request import (
    can_use_direct_travel_confirmation, recorded_travel_request,
)
from coc_runner.domain.models import SessionState, VisibilityScope


def render_travel_request_selector(scenes: Sequence[dict[str, Any]], *, current_scene_id: str) -> str:
    options = "".join(
        f'<option value="{escape(scene["scene_id"], quote=True)}">{escape(scene["title"])}</option>'
        for scene in scenes
        if scene.get("visibility_scope") == VisibilityScope.PUBLIC
        and isinstance(scene.get("scene_id"), str) and scene["scene_id"] != current_scene_id
        and isinstance(scene.get("title"), str)
    )
    if not options:
        return ""
    return f"""
      <label>请求前往已知地点（可选）
        <select name="travel_destination_scene_id"><option value="">不指定目的地</option>{options}</select>
        <span class="helper">请在上方写你想怎么走。选择地点后，这条声明仅你和 Keeper 可见，不会立即移动。探索未知地点或引用材料时，只写自由行动，不选择此项。</span>
      </label>
    """


def render_pending_travel_reference(pending: dict[str, Any]) -> str:
    reference = recorded_travel_request(pending)
    if reference is None:
        return ""
    return (f'<p class="helper">请求前往：<strong>{escape(reference["destination_title"])}</strong>'
            '。Keeper 确认前，你仍在原地点。</p>')


def render_keeper_travel_requests(session: SessionState, turn_status: dict[str, Any]) -> str:
    pending = turn_status.get("pending_actions") or []
    blocked = set(turn_status.get("pending_draft_source_ids") or []) | set(turn_status.get("pending_check_source_ids") or [])
    pending_counts = Counter(row["actor_id"] for row in pending)
    names = {person.actor_id: person.display_name for person in session.participants}
    cards: list[str] = []
    for row in pending:
        reference = recorded_travel_request(row)
        actor_id = row["actor_id"]
        if reference is None or actor_id not in names:
            continue
        action_id = row["action_id"]
        scene_id = reference["destination_scene_id"]
        title = escape(reference["destination_title"])
        details = f'<strong>{escape(names[actor_id])} 请求前往 {title}</strong><p>{escape(row["text"])}</p>'
        ready = (
            pending_counts[actor_id] == 1 and action_id not in blocked
            and can_use_direct_travel_confirmation(session, actor_id, scene_id)
        )
        if ready:
            details += f"""
              <form method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/travel-request/confirm" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <input type="hidden" name="source_player_action_id" value="{escape(action_id, quote=True)}" />
                <label>抵达说明（仅该调查员可见）<input name="reason" required maxlength="200" /></label>
                <label class="checkbox-row"><input type="checkbox" name="transition_confirmed" value="true" required />我已裁定此人的请求，只移动这名调查员</label>
                <button type="submit" class="button-button secondary">确认按请求抵达</button>
              </form>
            """
        else:
            details += '<p class="helper">暂不能按原请求直接抵达；请先核对地点、待裁定行动或冲突，再用下方手动处理。</p>'
        cards.append(f'<article class="list-card">{details}</article>')
    if not cards:
        return ""
    return f"""
      <div id="keeper-travel-requests">
        <h5>调查员的前往请求</h5>
        <p class="helper">以下都是私下提交给 Keeper 的声明。确认只移动这一人，不替其他调查员或同伴决定。</p>
        {"".join(cards)}
      </div>
    """
