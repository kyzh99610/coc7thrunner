from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote


def render_keeper_local_turn_draft(snapshot: dict[str, Any]) -> str:
    if snapshot.get("status") != "active":
        return ""
    turn = snapshot.get("player_turn_status") or {}
    blocked = set(turn.get("pending_draft_source_ids") or []) | set(turn.get("pending_check_source_ids") or [])
    names = {person["actor_id"]: person["display_name"] for person in snapshot.get("participants") or []}
    actions = [action for action in turn.get("pending_actions") or [] if action["action_id"] not in blocked]
    if not actions:
        return ""
    choices = "".join(
        '<label class="checkbox-row"><input type="radio" name="source_player_action_id" required '
        f'value="{escape(action["action_id"], quote=True)}" />'
        f'<span><strong>{escape(names.get(action["actor_id"], action["actor_id"]))}</strong>：'
        f'{escape(action["text"][:180])}</span></label>' for action in actions
    )
    sid = quote(snapshot["session_id"], safe="")
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(snapshot["keeper_id"], quote=True)}" />'
              f'<input type="hidden" name="expected_state_version" value="{snapshot["state_version"]}" />')
    return f'''<article id="keeper-offline-turn-draft" class="list-card">
      <h3>整理一条离线待审草稿</h3>
      <p>不需要模型。先整理选中的玩家声明和同一批接收人可见的规则结果，再由 Keeper 写下实际后果。</p>
      <form method="post" action="/app/sessions/{sid}/keeper/offline-turn-draft" class="form-stack">
        {hidden}
        <fieldset><legend>选择本次整理的声明</legend>{choices}</fieldset>
        <label class="checkbox-row"><input type="checkbox" name="prepare_confirmed" value="true" required /> 我确认只准备一份待审稿，保留原声明的可见范围。</label>
        <button type="submit" class="button-button secondary">准备离线待审草稿</button>
      </form>
      <p class="helper">退回后原声明仍待裁定；只有 Keeper 最终确认的正文进入正式记录。草稿不会自动发布、发放线索或修改规则数值。</p>
    </article><article id="keeper-local-turn-draft" class="list-card">
      <h3>用本地 AI 准备行动叙事草稿</h3>
      <p><a href="/app/local-ai">连接或停用本地模型</a> · 不用 AI 也可继续人工主持。</p>
      <p>选择一条待办，每次仅请求一次本地模型。只提供接收者共同可见的材料，不替玩家行动或修改规则回执。</p>
      <p class="helper">本次草稿会参考共同已知的 NPC 证言与约定，优先保留引用原话和相关人物记录。线索按本次声明选取，并保留部分理解标记。证言不等于事实，约定不等于履行；不会补入他人的私密追问。</p>
      <form method="post" action="/app/sessions/{sid}/keeper/local-turn-draft" class="form-stack">
        {hidden}
        <fieldset><legend>选择本次回应的声明</legend>{choices}</fieldset>
        <label class="checkbox-row"><input type="checkbox" name="authorize_local_generation" value="true" required /> 我确认本次单次本地模型请求，并将在现有审稿区核对、编辑或退回。</label>
        <button type="submit" class="button-button secondary">生成一次待审叙事草稿</button>
      </form>
      <p class="helper">模型须已配置并运行；不会自动启动、重试或改用其他 provider。草稿不附加线索、移动或数值效果，批准前不关闭声明。不可用时继续使用下方人工裁定。</p>
    </article>'''
