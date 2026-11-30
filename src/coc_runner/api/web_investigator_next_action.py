from __future__ import annotations

from collections.abc import Sequence
from html import escape
from typing import Any
from urllib.parse import quote


def _render_paused_own_work(view: dict[str, Any], viewer_id: str) -> str:
    turn = view.get('player_turn_status') or {}
    actions = [action for action in turn.get('pending_actions') or []
               if isinstance(action, dict) and action.get('actor_id') == viewer_id and action.get('action_id')]
    if not actions:
        return ''

    sources = {action['action_id'] for action in actions}
    markers: list[str] = []
    if sources.intersection(turn.get('pending_draft_source_ids') or []):
        markers.append('关联草稿待 Keeper 审查')
    if any(isinstance(receipt, dict) and receipt.get('actor_id') == viewer_id
           and (receipt.get('structured_action') or {}).get('source_player_action_id') in sources
           for receipt in turn.get('rule_check_receipts') or []):
        markers.append('检定结果已保存，不必重掷')
    if any(isinstance(prompt, dict) and (payload := prompt.get('structured_action') or {}).get('target_actor_id') == viewer_id
           and payload.get('source_player_action_id') in sources for prompt in turn.get('ordinary_check_prompts') or []):
        markers.append('指定检定尚未掷骰，恢复后核对')
    text = str(actions[-1].get('text') or '')
    excerpt = text if len(text) <= 220 else text[:219] + '…'
    details = f'<p class="helper">{escape("；".join(markers))}。</p>' if markers else ''
    return (f'<p><strong>自己的声明已保存：</strong>{len(actions)} 条待裁定，不必重复提交。</p>'
            f'<blockquote>{escape(excerpt)}</blockquote>{details}')


def render_investigator_lifecycle_next_action(
    *, viewer_id: str, view: dict[str, Any], card_id: str = "investigator-next-action",
) -> str:
    """Show the actual non-playing stage without changing rules or role credentials."""
    status = view.get("session_status") or view.get("status") or "planned"
    if status == "active":
        return ""
    recap = (
        f"/app/sessions/{quote(str(view.get('session_id') or ''), safe='')}"
        f"/investigator/{quote(viewer_id, safe='')}/recap"
    )
    links = [("查看本局回顾", recap)]
    phase = view.get("active_development_phase") or {}
    own = view.get("own_character_state") or {}
    targets = [entry for entry in view.get("own_follow_up_sessions") or [] if entry.get("actor_id") == viewer_id]
    if status == "completed" and targets:
        title = "下一场已准备好"
        if any(entry.get("previous_browser_join_allowed") for entry in targets):
            description = "你的人物卡已带到下一场。Keeper 允许留队角色在原浏览器确认接续；如换过加入码，请向 Keeper 领取新码。"
        else:
            description = "你的人物卡已由 Keeper 携带到下一场。向 Keeper 领取该场的角色加入码，再进入加入页；旧场权限不会自动转移。"
        links = [
            (f"前往第 {entry['sequence_number']} 场加入页", f"/app/sessions/{quote(str(entry['session_id']), safe='')}/join")
            for entry in targets
        ] + links
    elif phase.get("status") == "open" and status in {"paused", "completed"}:
        if viewer_id not in (phase.get("eligible_actor_ids") or []):
            title = "等待 Keeper 处理幕间阶段"
            description = "本次成长阶段不包含你的角色；可以回看自己的记录，不提交新的调查行动。"
        else:
            marks = len(own.get("skill_development_marks") or [])
            luck_pending = phase.get("luck_recovery_enabled") and viewer_id not in (phase.get("luck_recovery_completed_actor_ids") or [])
            if marks or luck_pending:
                title = "处理本次幕间成长"
                description = f"你还有 {marks} 项技能成长待处理" + ("，以及本次幸运恢复。" if luck_pending else "。")
                links.insert(0, ("查看我的成长事项", "#investigator-development-phase"))
            else:
                title = "你的幕间事项已完成"
                description = "本阶段没有待你处理的成长或幸运检定；等待同伴与 Keeper 收束，不能重复掷骰。"
                links.insert(0, ("查看幕间记录", "#investigator-development-phase"))
    elif status == "completed":
        title = "本局已结束，等待 Keeper 安排"
        description = "当前不再接受新的调查行动；幕间成长和下一场由 Keeper 明确安排。"
    elif status == "paused":
        title = "本局已暂停，等待 Keeper 恢复本局"
        description = "暂停期间可以回看已保存记录；恢复后再继续行动。"
    else:
        title = "等待 Keeper 开始本局"
        description = "可以先阅读角色和公开场景；开局后再声明调查行动。"
    is_status = card_id == "investigator-turn-status"
    paused_work = _render_paused_own_work(view, viewer_id) if status == 'paused' else ''
    if is_status:
        links = [("查看本局回顾", recap)]
    elif paused_work:
        links.append(('查看保存的声明', '#investigator-turn-status'))
    card_class = "investigator-first-turn-card" + ("" if is_status else " investigator-next-action-card")
    eyebrow = "本局状态" if is_status else "当前可以做什么"
    navigation = "".join(
        f'<a class="button-link" href="{escape(href, quote=True)}">{escape(label)}</a>'
        for label, href in links
    )
    return f"""
      <article id="{escape(card_id, quote=True)}" class="{card_class}">
        <p class="eyebrow">{eyebrow}</p>
        <h3>{escape(title)}</h3><p>{escape(description)}</p>
        {paused_work if is_status else ''}
        <div class="toolbar">{navigation}</div>
      </article>
    """


def render_active_investigator_next_action(
    *,
    viewer_id: str,
    view: dict[str, Any],
    action_block_reason: str | None,
    requested_checks: Sequence[tuple[str, str]] = (),
    push_workflow: dict[str, list[dict[str, Any]]] | None = None,
) -> str:
    """Navigate an already scoped view; links never execute or authorize actions."""
    state = view.get("own_character_state") or {}
    attendance = (view.get("participant_attendance") or {}).get(viewer_id) or {}
    workflow = push_workflow or {}
    links: Sequence[tuple[str, str]] = (("查看本轮状态", "#investigator-turn-status"),)
    helper = "这里只有导航；检定仍需你明确点击，叙事后果仍由 Keeper 裁定。"
    if attendance.get("status") == "absent":
        title = "暂时缺席，等待恢复在场"
        description = "返回后请让 Keeper 恢复你的在场状态；系统不会替你声明行动。"
    elif view.get("active_check_block_reason"):
        title = "先由 Keeper 核对伤势与行动能力"
        description = str(view["active_check_block_reason"])
        links = (("查看伤势与保留的检定", "#investigator-action-tools"),)
        helper = "没有掷骰或消耗已有请求。仍可留下待恢复后的意图；同伴可继续救助，专用伤势裁定不受限制。"
    elif any(state.get(key) for key in ("death_confirmed", "is_dying", "is_unconscious")):
        title = "当前无法行动，请等待 Keeper 处理"
        description = "请先确认伤势与角色状态，不要重新声明或重复检定。"
    elif (state.get("sanity_condition") or {}).get("phase") == "bout":
        title = "理智发作处理中，等待 Keeper"
        description = "发作期间不再扣 SAN；具体表现与结束由 Keeper 明确确认。"
        links = (("查看理智状态", "#investigator-sanity-check"),)
    elif requested_checks:
        title = "先完成 Keeper 指定的检定"
        description = "参数已经锁定。选择对应入口，核对后执行一次；不要另选技能重复掷骰。"
        links = requested_checks
        helper += " 桌面有新情况且你正在输入时，请先核对新情况并更新操作区。"
    elif any(item.get("actor_id") == viewer_id for item in workflow.get("pending_authorizations") or []):
        title = "Keeper 已允许一次孤注一掷"
        description = "先阅读锁定的失败后果，再由你决定是否执行；这里只打开已批准的请求。"
        links = (("核对孤注一掷请求", "#investigator-push-check-control"),)
    elif any(item.get("actor_id") == viewer_id for item in workflow.get("pending_requests") or []):
        title = "孤注一掷请求已提交，等待 Keeper"
        description = "当前尚未重掷；批准或退回前不能自行重试。"
        links = (("查看孤注一掷进度", "#investigator-push-check-control"),)
    elif (view.get("combat_context") or {}).get("status") == "active":
        title = "战斗进行中，先查看本轮待办"
        description = "按行动顺序和待处理防御继续；不在你的回合时不要替其他角色行动。"
        links = (("查看战斗待办", "#investigator-combat-controls"),)
    elif (view.get("chase_context") or {}).get("status") in {"setup", "active"}:
        title = "追逐进行中，先查看当前进度"
        description = "核对准备检定、行动顺序与剩余行动点，再选择自己的行动。"
        links = (("查看追逐待办", "#investigator-chase-control"),)
    elif action_block_reason:
        title = "行动已提交，等待 Keeper 裁定"
        description = action_block_reason
        links = (
            ("查看本轮状态", "#investigator-turn-status"),
            ("整理私人调查笔记", "#investigator-notebook"),
        )
        helper = "队友仍可独立行动。你可以整理疑问，但不会自动提交新行动、掷骰或调用 AI。"
    else:
        title = "声明下一步行动"
        description = "描述你要调查、询问、移动或使用的技能；提交后仍需 Keeper 处理。"
        links = (("声明下一步行动", "#investigator-action-tools"),)
        helper = "不会自动调用 provider，也不会替 Keeper 决定结果。"
    navigation = "".join(
        f'<a class="button-link" href="{escape(href, quote=True)}">{escape(label)}</a>'
        for label, href in links
    )
    return f"""
      <article id="investigator-next-action" class="investigator-first-turn-card investigator-next-action-card">
        <p class="eyebrow">当前可以做什么</p>
        <h3>{escape(title)}</h3><p>{escape(description)}</p>
        <div class="toolbar">{navigation}</div>
        <p class="helper">{escape(helper)}</p>
      </article>
    """
