from __future__ import annotations

from html import escape
from typing import Any


def render_pending_declaration_conflict(view: dict[str, Any], actor_id: str) -> str:
    actions = [action for action in (view.get("player_turn_status") or {}).get("pending_actions") or []
               if action.get("actor_id") == actor_id]
    if len(actions) <= 1:
        return ""
    scopes = {"public": "全桌可见", "investigator_private": "仅本人和 Keeper", "shared_subset": "原接收小组"}
    cards = "".join(
        '<li class="list-card"><strong>第 ' + str(index) + ' 条 · '
        + scopes.get(str(action.get("visibility_scope")), '接收范围待核对')
        + '</strong><p style="white-space:pre-wrap;overflow-wrap:anywhere">' + escape(str(action.get("text") or ""))
        + '</p><p class="helper" style="overflow-wrap:anywhere">提交时间：' + escape(str(action.get("created_at") or '未记录')) + '</p></li>'
        for index, action in enumerate(actions, start=1)
    )
    return f'''<article id="investigator-turn-status" class="investigator-first-turn-card">
      <p class="eyebrow">恢复后的行动待办</p><h3>有多条待裁定声明</h3>
      <p>存档保留了你的 {len(actions)} 条声明。系统不会猜选、合并或丢弃其中一条；请与 Keeper 核对并逐条裁定。</p>
      <ol>{cards}</ol>
      <p>普通技能或属性检定暂不自动关联。Keeper 指定的检定仍按其明确来源处理；未产生规则后果的误填声明可在下方明确选择后撤回。</p>
    </article>'''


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
                reason = str((option or {}).get("block_reason") or "当前不能撤回，请交给 Keeper 核对。")
                locked.append(f'<li>{escape(label)}：{escape(reason)}</li>')
        locked_html = '<ul>' + ''.join(locked) + '</ul>' if locked else ''
        if not choices:
            return '<p id="investigator-withdrawal-locked">这些声明当前不能撤回。</p>' + locked_html + unsaved_reason
        selection = ('<label>选择要撤回的一条声明<select name="source_player_action_id" required>'
                     '<option value="" selected disabled>请明确选择，不默认选取</option>'
                     + ''.join(choices) + '</select></label>' + locked_html)
        after_copy = "只处理所选的一条；仍有其他待办时，不能重新声明。"
    else:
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
        selection = f'<input type="hidden" name="source_player_action_id" value="{escape(source_id, quote=True)}" />'
        after_copy = "撤回后可重新声明。"
    return f"""
      <article id="investigator-action-withdrawal" class="list-card">
        <details {'open' if draft_reason is not None else ''}>
          <summary>误填或改变主意？撤回未裁定行动</summary>
          <p>只撤回你的待办声明，不删除原文，也不能撤回其他人已经看过的信息。{after_copy}不会替队友行动、改变线索或调用 AI。</p>
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(actor_id, quote=True)}/action/withdraw">
            {selection}
            <input type="hidden" name="expected_state_version" value="{int(view['state_version'])}" />
            <label>撤回原因<textarea name="reason" aria-label="撤回原因" {('data-live-retain="true"' if draft_reason is not None else '')} rows="2" maxlength="300" required>{escape(draft_reason or '')}</textarea></label>
            <label class="checkbox-row"><input type="checkbox" name="withdrawal_confirmed" value="true" required /> 我确认只撤回未裁定声明，原文与原因保留在原可见范围内</label>
            <button class="button-button secondary" type="submit">撤回这条声明</button>
          </form>
        </details>
      </article>
    """
