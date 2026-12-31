from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import quote


def render_wound_consciousness(
    session_id: str, snapshot: Mapping[str, Any], prompt: Mapping[str, Any],
) -> str:
    if (prompt.get('wound_consciousness_pending') is not True
            or prompt.get('status') not in {'pending', 'acknowledged'}):
        return ''
    actor = str(prompt.get('combat_actor_id') or '')
    state = (snapshot.get('character_states') or {}).get(actor) or {}
    if not actor or not state.get('heavy_wound_active') or not state.get('current_hit_points') or any(
        state.get(key) for key in ('is_unconscious', 'is_dying', 'death_confirmed', 'rescue_window_open')
    ):
        return '<p class="helper">现在不用做这个检定，先处理伤势。</p>'
    return (f'<form class="form-stack" method="post" action="/app/sessions/{quote(session_id, safe="")}/keeper/wounds/{quote(actor, safe="")}/consciousness">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot["keeper_id"]), quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />'
        f'<input type="hidden" name="prompt_id" value="{escape(str(prompt["prompt_id"]), quote=True)}" />'
        '<h3>重伤后的意识</h3><p class="helper">掷体质看他会不会昏过去。只掷一次，不能重掷，也不能花幸运。</p>'
        '<input type="hidden" name="check_confirmed" value="true" />'
        '<button class="button-button secondary" type="submit">确认并进行重伤意识检定</button></form>')
