from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.san_int import SAN_INT_RECEIPT_TYPE
from coc_runner.domain.sanity_condition import SANITY_CONDITION_RECEIPT


def _has_keeper_ruling(payload: dict[str, Any], actions: list[dict[str, Any]]) -> bool:
    source_id = payload.get("source_san_receipt_action_id")
    actor_id = payload.get("target_actor_id")
    return bool(source_id and actor_id) and any(
        action.get("source_type") == "manual_operator" and action.get("actor_type") == "keeper"
        and (record := action.get("structured_action", {})).get("type") == SANITY_CONDITION_RECEIPT
        and record.get("operation") == "confirm" and record.get("keeper_confirmed") is True
        and record.get("source_san_receipt_action_id") == source_id
        and record.get("target_actor_id") == actor_id
        for action in actions
    )


def render_san_int_result(payload: dict[str, Any], *, reviewed: bool = False) -> str:
    verdict = (
        "INT 成功：临时疯狂待人工裁定"
        if payload.get("int_success") else "INT 失败：此次未触发临时疯狂"
    )
    if reviewed:
        verdict = ("INT 成功" if payload.get("int_success") else "INT 失败") + "：本次理智后续已由 Keeper 裁定"
    return (
        f'<p class="feedback-panel"><strong>{verdict}</strong><br />'
        f'骰点 {escape(str(payload.get("roll_total")))} / 智力 {escape(str(payload.get("intelligence")))}。'
        '不会自动赋予状态、恢复 SAN 或取消累计损失审查。</p>'
    )


def render_san_int_form(
    *, session_id: str, prompt_id: str, actor_id: str,
    state_version: int, keeper: bool,
) -> str:
    role_path = "keeper" if keeper else f"investigator/{escape(actor_id, quote=True)}"
    operator = (
        f'<input type="hidden" name="operator_id" value="{escape(actor_id, quote=True)}" />'
        if keeper else ""
    )
    label = "Keeper 代掷本次 INT 检定" if keeper else "执行本次 INT 检定"
    return f"""
      <form class="stack-form" method="post" action="/app/sessions/{escape(session_id, quote=True)}/{role_path}/san-aftermath/{escape(prompt_id, quote=True)}/int-check">
        {operator}
        <input type="hidden" name="expected_state_version" value="{state_version}" />
        <p class="helper">单次 SAN 损失至少 5 点才需要此检定。智力来自人物卡：成功理解冲击，临时疯狂待裁定；失败不会触发此次临时疯狂。不能在这里重掷、推动或消耗幸运。</p>
        <button class="button-button secondary" type="submit">{label}</button>
      </form>
    """


def render_keeper_san_int(
    *, session_id: str, prompt: dict[str, Any], operator_id: str,
    state_version: int, session_status: str, actions: list[dict[str, Any]],
    condition: dict[str, Any] | None = None,
) -> str:
    if int(prompt.get("san_loss_applied") or 0) < 5:
        return '<p class="helper">单次损失少于 5 点，无需临时疯狂 INT 检定；累计阈值仍独立审查。</p>'
    receipt = next((a.get("structured_action") for a in actions
                    if a.get("structured_action", {}).get("type") == SAN_INT_RECEIPT_TYPE
                    and a["structured_action"].get("san_aftermath_prompt_id") == prompt["prompt_id"]), None)
    if receipt:
        return render_san_int_result(receipt, reviewed=_has_keeper_ruling(receipt, actions))
    if condition and condition.get("phase") != "recovered":
        return '<p class="helper">已有未康复的疯狂状态，请在“疯狂状态与康复”核对复发，不做新的临时疯狂 INT 检定。</p>'
    if int(prompt.get("san_current_sanity") or 0) <= 0:
        return '<p class="helper">本次 SAN 已归零，请由 Keeper 处理角色状态；不再进行临时疯狂 INT 检定。</p>'
    if not prompt.get("source_action_id"):
        return '<p class="helper">旧记录没有可靠关联的原始 SAN 回执，请人工核对 INT；系统不会猜测补链。</p>'
    if session_status != "active":
        return '<p class="helper">继续会话后可执行本次 INT 检定。</p>'
    return render_san_int_form(
        session_id=session_id, prompt_id=str(prompt["prompt_id"]), actor_id=operator_id,
        state_version=state_version, keeper=True,
    )


def render_investigator_san_int(*, session_id: str, actor_id: str, view: dict[str, Any]) -> str:
    cards: list[str] = []
    for item in view.get("own_san_int_opportunities") or []:
        form = (
            render_san_int_form(
                session_id=session_id, prompt_id=item["prompt_id"], actor_id=actor_id,
                state_version=int(view["state_version"]), keeper=False,
            ) if view.get("session_status") == "active" else
            '<p class="helper">继续会话后可执行本次 INT 检定。</p>'
        )
        cards.append(f'<article class="list-card"><h4>{escape(item["source_label"])}</h4>'
                     f'<p>本次已损失 SAN {int(item["loss_applied"])}。</p>{form}</article>')
    actions = view.get("visible_authoritative_actions") or []
    receipts = [a["structured_action"] for a in actions
                if a.get("structured_action", {}).get("type") == SAN_INT_RECEIPT_TYPE
                and a["structured_action"].get("target_actor_id") == actor_id]
    cards.extend(render_san_int_result(item, reviewed=_has_keeper_ruling(item, actions)) for item in receipts[-5:])
    if not cards:
        return ""
    return '<section id="investigator-san-int"><h4>理智冲击后的智力检定</h4>' + "".join(cards) + '</section>'
