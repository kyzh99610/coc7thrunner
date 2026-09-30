from __future__ import annotations

from html import escape
from typing import Any


def render_declaration_withdrawal(
    session_id: str, actor_id: str, view: dict[str, Any], *, draft_reason: str | None = None,
) -> str:
    turn = view.get("player_turn_status") or {}
    draft_action = escape(f"/app/sessions/{session_id}/investigator/{actor_id}/action/withdraw", quote=True)
    unsaved_reason = (
        '<article id="investigator-withdrawal-unsaved" class="list-card">'
        '<h3>撤回未完成</h3><p>下方原因没有提交，保留在此页供你核对；不会据此修改声明或骰点。</p>'
        '<label>未提交的撤回原因<textarea aria-label="未提交的撤回原因" rows="2" readonly '
        f'data-live-draft-action="{draft_action}" data-live-draft-name="reason">'
        + escape(draft_reason) + '</textarea></label></article>'
        if draft_reason is not None else ""
    )
    source_id = turn.get("own_pending_action_id")
    if not source_id:
        return unsaved_reason
    option = (turn.get("withdrawal_options") or {}).get(source_id)
    if option is None:
        return unsaved_reason
    if option["block_reason"]:
        return (
            '<p id="investigator-withdrawal-locked" class="helper">行动改口：'
            + escape(option["block_reason"]) + '</p>' + unsaved_reason
        )
    return f"""
      <article id="investigator-action-withdrawal" class="list-card">
        <details {'open' if draft_reason is not None else ''}>
          <summary>误填或改变主意？撤回未裁定行动</summary>
          <p>只撤回你的待办声明，不删除原文，也不能撤回其他人已经看过的信息。撤回后可重新声明；不会替队友行动、改变线索或调用 AI。</p>
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(actor_id, quote=True)}/action/withdraw">
            <input type="hidden" name="source_player_action_id" value="{escape(source_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{int(view['state_version'])}" />
            <label>撤回原因<textarea name="reason" aria-label="撤回原因" {('data-live-retain="true"' if draft_reason is not None else '')} rows="2" maxlength="300" required>{escape(draft_reason or '')}</textarea></label>
            <label class="checkbox-row"><input type="checkbox" name="withdrawal_confirmed" value="true" required /> 我确认只撤回未裁定声明，原文与原因保留在原可见范围内</label>
            <button class="button-button secondary" type="submit">撤回这条声明</button>
          </form>
        </details>
      </article>
    """
