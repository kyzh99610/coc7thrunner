from __future__ import annotations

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
        markers.append('主持人正在写结果')
    if any(isinstance(receipt, dict) and receipt.get('actor_id') == viewer_id
           and (receipt.get('structured_action') or {}).get('source_player_action_id') in sources
           for receipt in turn.get('rule_check_receipts') or []):
        markers.append('掷骰结果已经记下，不用重掷')
    if any(isinstance(prompt, dict) and (payload := prompt.get('structured_action') or {}).get('target_actor_id') == viewer_id
           and payload.get('source_player_action_id') in sources for prompt in turn.get('ordinary_check_prompts') or []):
        markers.append('还有一次检定没掷，继续后再掷')
    text = str(actions[-1].get('text') or '')
    excerpt = text if len(text) <= 220 else text[:219] + '…'
    details = f'<p class="helper">{escape("；".join(markers))}。</p>' if markers else ''
    return (f'<p>你的行动已经交给主持人，不用再交一次。</p>'
            f'<blockquote>{escape(excerpt)}</blockquote>{details}')


def render_investigator_lifecycle_next_action(
    *, viewer_id: str, view: dict[str, Any], card_id: str = "investigator-turn-status",
) -> str:
    """Show the actual non-playing stage without changing rules or role credentials."""
    status = view.get("session_status") or view.get("status") or "planned"
    if status == "active":
        return ""
    recap = (
        f"/app/sessions/{quote(str(view.get('session_id') or ''), safe='')}"
        f"/investigator/{quote(viewer_id, safe='')}/recap"
    )
    links = [("看本局回顾", recap)]
    phase = view.get("active_development_phase") or {}
    own = view.get("own_character_state") or {}
    targets = [entry for entry in view.get("own_follow_up_sessions") or [] if entry.get("actor_id") == viewer_id]
    if status == "completed" and targets:
        title = "下一场已准备好"
        if any(entry.get("previous_browser_join_allowed") for entry in targets):
            description = "你的人物卡已经带到下一场，在这个浏览器里就能继续。进不去的话，向主持人要新的加入码。"
        else:
            description = "你的人物卡已经带到下一场。向主持人要加入码，就能继续。"
        links = [
            (f"进入第 {entry['sequence_number']} 场", f"/app/sessions/{quote(str(entry['session_id']), safe='')}/join")
            for entry in targets
        ] + links
    elif phase.get("status") == "open" and status in {"paused", "completed"}:
        if viewer_id not in (phase.get("eligible_actor_ids") or []):
            title = "幕间成长"
            description = "这次成长没有你的份，等其他人处理完。"
        else:
            marks = len(own.get("skill_development_marks") or [])
            luck_pending = phase.get("luck_recovery_enabled") and viewer_id not in (phase.get("luck_recovery_completed_actor_ids") or [])
            if marks or luck_pending:
                title = "来做幕间成长"
                description = f"有 {marks} 项技能可以试着提高" + ("，还可以恢复一次幸运。" if luck_pending else "。")
                links.insert(0, ("开始", "#investigator-development-phase"))
            else:
                title = "你的成长做完了"
                description = "等其他人做完。"
                links.insert(0, ("看结果", "#investigator-development-phase"))
    elif status == "completed":
        title = "本局已结束"
        description = "接下来的成长和下一场，听主持人安排。"
    elif status == "paused":
        title = "本局暂停中"
        description = "主持人继续之后再行动。"
    else:
        title = "等主持人开场"
        description = "可以先看看人物卡。"
    paused_work = _render_paused_own_work(view, viewer_id) if status == "paused" else ""
    if status == "planned":
        links = []
    navigation = "".join(
        f'<a class="button-link secondary" href="{escape(target, quote=True)}">{escape(label)}</a>'
        for label, target in links
    )
    return (
        f'<article id="{escape(card_id, quote=True)}" class="notice-panel"><h2>{escape(title)}</h2>'
        f"<p>{escape(description)}</p>{paused_work}"
        + (f'<div class="toolbar">{navigation}</div>' if navigation else "") + "</article>"
    )


def render_active_investigator_next_action(*, viewer_id: str, view: dict[str, Any]) -> str:
    """Point at what is holding this player up. Silent when they can simply act."""
    if (view.get("session_status") or view.get("status")) != "active":
        return ""
    state = view.get("own_character_state") or {}
    link: tuple[str, str] | None = None
    if ((view.get("participant_attendance") or {}).get(viewer_id) or {}).get("status") == "absent":
        return ""
    if view.get("active_check_block_reason"):
        title, description = "现在还不能掷骰", str(view["active_check_block_reason"])
    elif any(state.get(key) for key in ("death_confirmed", "is_dying", "is_unconscious")):
        title, description = "你现在动不了", "等主持人或队友处理。"
    elif (state.get("sanity_condition") or {}).get("phase") == "bout":
        title, description = "疯狂发作中", "等主持人结束发作。这段时间不会再扣理智。"
        link = ("看理智状态", "#investigator-sanity")
    else:
        return ""
    return (
        '<article id="investigator-next-action" class="notice-panel warn">'
        f"<h2>{escape(title)}</h2>" + (f"<p>{escape(description)}</p>" if description else "")
        + (f'<div class="toolbar"><a class="button-link" href="{link[1]}">{link[0]}</a></div>' if link else "")
        + "</article>"
    )
