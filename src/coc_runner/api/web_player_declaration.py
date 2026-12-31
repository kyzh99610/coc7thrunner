from __future__ import annotations

from html import escape
from typing import Any


def render_pending_declaration_conflict(view: dict[str, Any], actor_id: str) -> str:
    actions = [action for action in (view.get("player_turn_status") or {}).get("pending_actions") or []
               if action.get("actor_id") == actor_id]
    if len(actions) <= 1:
        return ""
    scopes = {"public": "全桌看得到", "investigator_private": "只有你和主持人知道", "shared_subset": "部分队友看得到"}
    cards = "".join(
        '<li class="list-card"><strong>第 ' + str(index) + ' 条 · '
        + scopes.get(str(action.get("visibility_scope")), '')
        + '</strong><p style="white-space:pre-wrap;overflow-wrap:anywhere">' + escape(str(action.get("text") or ""))
        + '</p></li>'
        for index, action in enumerate(actions, start=1)
    )
    return f'''<article id="investigator-turn-status" class="notice-panel warn">
      <h2>你有 {len(actions)} 条行动在等结果</h2>
      <p>和主持人说好先处理哪一条。多写的可以撤回。</p>
      <ol>{cards}</ol>
    </article>'''


def render_declaration_withdrawal(
    session_id: str, actor_id: str, view: dict[str, Any], *, draft_reason: str | None = None,
) -> str:
    turn = view.get("player_turn_status") or {}
    draft_action = escape(f"/app/sessions/{session_id}/investigator/{actor_id}/action/withdraw", quote=True)
    unsaved_reason = (
        '<article id="investigator-withdrawal-unsaved" class="list-card">'
        '<h3>没有撤回成功</h3>'
        '<label>你写的原因<textarea aria-label="未提交的撤回原因" rows="2" readonly '
        f'data-live-draft-action="{draft_action}" data-live-draft-name="reason">'
        + escape(draft_reason) + '</textarea></label></article>'
        if draft_reason is not None else ""
    )
    actions = [action for action in turn.get("pending_actions") or [] if action.get("actor_id") == actor_id]
    if len(actions) > 1:
        options = turn.get("withdrawal_options") or {}
        choices: list[str] = []
        locked: list[str] = []
        for index, action in enumerate(actions, start=1):
            source_id = str(action.get("action_id") or "")
            option = options.get(source_id)
            label = f"第 {index} 条：{str(action.get('text') or '')[:160]}"
            if option is not None and option["block_reason"] is None:
                choices.append(f'<option value="{escape(source_id, quote=True)}">{escape(label)}</option>')
            else:
                reason = str((option or {}).get("block_reason") or "现在不能撤回，请找主持人。")
                locked.append(f'<li>{escape(label)}：{escape(reason)}</li>')
        locked_html = '<ul>' + ''.join(locked) + '</ul>' if locked else ''
        if not choices:
            return '<p id="investigator-withdrawal-locked">这些行动现在不能撤回。</p>' + locked_html + unsaved_reason
        selection = ('<label>撤回哪一条<select name="source_player_action_id" required>'
                     '<option value="" selected disabled>选一条</option>'
                     + ''.join(choices) + '</select></label>' + locked_html)
    else:
        source_id = turn.get("own_pending_action_id")
        if not source_id:
            return unsaved_reason
        option = (turn.get("withdrawal_options") or {}).get(source_id)
        if option is None:
            return unsaved_reason
        if option["block_reason"]:
            return (
                '<p id="investigator-withdrawal-locked" class="helper">'
                + escape(option["block_reason"]) + '</p>' + unsaved_reason
            )
        selection = f'<input type="hidden" name="source_player_action_id" value="{escape(source_id, quote=True)}" />'
    return f"""
      <div id="investigator-action-withdrawal">
        <details {'open' if draft_reason is not None else ''}>
          <summary>改主意了？撤回这次行动</summary>
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(actor_id, quote=True)}/action/withdraw">
            {selection}
            <input type="hidden" name="expected_state_version" value="{int(view['state_version'])}" />
            <label>为什么（主持人看得到）<textarea name="reason" aria-label="撤回原因" rows="2" maxlength="300" required>{escape(draft_reason or '改主意了')}</textarea></label>
            <input type="hidden" name="withdrawal_confirmed" value="true" />
            <button class="button-button secondary" type="submit">撤回</button>
          </form>
        </details>
      </div>
    """
