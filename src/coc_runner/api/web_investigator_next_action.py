from __future__ import annotations

from collections.abc import Sequence
from html import escape
from typing import Any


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
