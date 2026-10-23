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
        return '<p class="helper">这条重伤待办的当前状态不适用保持清醒检定，请先核对伤势与抢救流程。</p>'
    return (f'<form class="form-stack" method="post" action="/app/sessions/{quote(session_id, safe="")}/keeper/wounds/{quote(actor, safe="")}/consciousness">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot["keeper_id"]), quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />'
        f'<input type="hidden" name="prompt_id" value="{escape(str(prompt["prompt_id"]), quote=True)}" />'
        '<h3>重伤后的意识</h3><p class="helper">本次体质检定只决定保持清醒或昏迷；不恢复 HP，不解除重伤，不自动判死。'
        '倒地和现场照护仍由 Keeper 处理。不能孤注一掷或重复提交重掷。'
        '本入口按不花费幸运的一次检定结算；可选的幸运改骰不在此入口处理，使用前请由 Keeper 另行核对。</p>'
        '<label class="checkbox-line"><input type="checkbox" name="check_confirmed" value="true" required />'
        '已核对该调查员本次重伤，确认进行一次体质检定</label>'
        '<button class="button-button secondary" type="submit">确认并进行重伤意识检定</button></form>')
