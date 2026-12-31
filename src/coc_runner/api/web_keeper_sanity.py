"""What a shock does to an investigator: a moment's lapse, madness, or nothing after all."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.api.web_san_int import render_keeper_san_int
from coc_runner.api.web_sanity_condition import render_condition_confirm_form, render_keeper_sanity_conditions
from coc_runner.api.web_sanity_loss import render_sanity_loss_summary
from coc_runner.domain.models import (
    KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE, KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE, SessionState,
)


def active_lapses(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Short lapses the Keeper decided on and has not ended yet."""
    def details(action: dict[str, Any]) -> dict[str, Any]:
        value = action.get("structured_action")
        return value if isinstance(value, dict) else {}

    ended = {str(details(action).get("resolution_action_id") or "") for action in actions
             if details(action).get("type") == KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE}
    lapses: list[dict[str, Any]] = []
    for action in actions:
        found, action_id = details(action), str(action.get("action_id") or "")
        if (found.get("type") != KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE or not action_id or action_id in ended
                or action.get("source_type") != "manual_operator" or action.get("actor_type") != "keeper"):
            continue
        texts = {key: str(found.get(key) or "").strip()
                 for key in ("target_actor_id", "target_actor_name", "aftermath_label", "temporary_condition")}
        rounds = str(found.get("duration_rounds") or "")
        if all(texts.values()) and rounds.isdigit() and int(rounds) > 0:
            lapses.append({"action_id": action_id, **texts, "duration_rounds": int(rounds)})
    return lapses


def _path(snapshot: Mapping[str, Any], *parts: str) -> str:
    return escape("/".join(("/app/sessions", str(snapshot.get("session_id") or ""), "keeper", *parts)), quote=True)


def _hidden(snapshot: Mapping[str, Any]) -> str:
    return (f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
            f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">')


def _lapse_forms(snapshot: Mapping[str, Any], prompt_id: str, suggestions: list[dict[str, Any]]) -> str:
    url = _path(snapshot, "san-aftermath", prompt_id, "resolve")
    ideas = "".join(
        f'<form method="post" action="{url}">{_hidden(snapshot)}'
        f'<input type="hidden" name="aftermath_label" value="{escape(str(item["label"]), quote=True)}">'
        f'<input type="hidden" name="duration_rounds" value="{int(item["duration_rounds"])}">'
        f'<button class="button-button ghost" type="submit">{escape(str(item["label"]))} · {int(item["duration_rounds"])} 回合</button></form>'
        for item in suggestions if str(item.get("label") or "").strip() and int(item.get("duration_rounds") or 0) > 0)
    return f'''{f'<div class="toolbar">{ideas}</div>' if ideas else ""}
        <form class="form-stack" method="post" action="{url}">{_hidden(snapshot)}
          <div class="field-grid"><label>自己写一个表现<input name="aftermath_label" maxlength="80" required placeholder="例如：盯着水面发呆"></label>
            <label>持续几回合<input type="number" name="duration_rounds" min="1" max="100" value="1" required></label></div>
          <button class="button-button secondary" type="submit">就这样</button></form>'''


def _shock(session: SessionState, snapshot: Mapping[str, Any], prompt: dict[str, Any], suggestions: list[dict[str, Any]]) -> str:
    prompt_id, actor_id = str(prompt.get("prompt_id") or ""), str(prompt.get("san_actor_id") or "")
    state = (snapshot.get("character_states") or {}).get(actor_id) or {}
    choices = ""
    if session.status != "completed":
        madness = render_condition_confirm_form(session, prompt_id) if session.status in {"active", "paused"} else ""
        choices = f'''{madness}
          <details{"" if madness else " open"}><summary>只是一阵失态</summary>{_lapse_forms(snapshot, prompt_id, suggestions)}</details>
          <form method="post" action="{_path(snapshot, "prompts", prompt_id, "status")}">{_hidden(snapshot)}
            <button class="button-button ghost" type="submit" name="status" value="dismissed">这次没有后果</button></form>'''
    return f'''<article class="list-card"><div class="list-head">
          <h4>{escape(str(prompt.get("san_actor_name") or "调查员"))}失去了 {escape(str(prompt.get("san_loss_applied") or 0))} 点理智</h4>
          <span class="tag warn">理智 {escape(str(prompt.get("san_previous_sanity")))} → {escape(str(prompt.get("san_current_sanity")))}</span></div>
        <p>{escape(str(prompt.get("san_source_label") or ""))}</p>{render_sanity_loss_summary(prompt.get("san_loss_period"))}
        {render_keeper_san_int(session_id=str(snapshot.get("session_id") or ""), prompt=prompt, operator_id=str(snapshot.get("keeper_id") or ""),
            state_version=int(snapshot.get("state_version") or 0), session_status=str(snapshot.get("status") or ""),
            actions=snapshot.get("authoritative_actions") or [], condition=state.get("sanity_condition"))}
        {choices}</article>'''


def render_keeper_sanity(snapshot: Mapping[str, Any], suggestions: Mapping[str, list[dict[str, Any]]]) -> str:
    """Fresh shocks first, then lapses still running, then everyone who is mad."""
    session = SessionState.model_validate(snapshot)
    shocks = [prompt for prompt in (snapshot.get("progress_state") or {}).get("queued_kp_prompts") or []
              if prompt.get("category") == "san_aftermath" and prompt.get("status") in {"pending", "acknowledged"}]
    cards = [_shock(session, snapshot, prompt, suggestions.get(str(prompt.get("prompt_id"))) or []) for prompt in shocks]
    for lapse in active_lapses(snapshot.get("authoritative_actions") or []):
        end = (f'<form method="post" action="{_path(snapshot, "san-aftermath", lapse["action_id"], "clear")}">{_hidden(snapshot)}'
               '<button class="button-button secondary" type="submit">已经过去了</button></form>' if session.status != "completed" else "")
        cards.append(f'<article class="list-card"><div class="list-head"><h4>{escape(lapse["target_actor_name"])} · '
                     f'{escape(lapse["aftermath_label"])}</h4><span class="tag">{lapse["duration_rounds"]} 回合</span></div>{end}</article>')
    madness = render_keeper_sanity_conditions(session)
    empty = "" if cards or madness else '<p class="empty">现在没有人受到冲击，也没有人疯狂。</p>'
    return (f'<section id="keeper-san-aftermath">{empty}<div class="card-list">{"".join(cards)}</div></section>' + madness)
