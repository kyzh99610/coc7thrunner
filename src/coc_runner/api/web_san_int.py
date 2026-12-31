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
        "智力成功：可能临时疯狂，等你决定"
        if payload.get("int_success") else "智力失败：没有陷入临时疯狂"
    )
    if reviewed:
        verdict = ("智力成功" if payload.get("int_success") else "智力失败") + "：主持人已经处理了"
    return (
        f'<p class="feedback-panel"><strong>{verdict}</strong><br />'
        f'骰点 {escape(str(payload.get("roll_total")))} / 智力 {escape(str(payload.get("intelligence")))}。'
        '</p>'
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
    label = "主持人代掷智力检定" if keeper else "掷智力检定"
    return f"""
      <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/{role_path}/san-aftermath/{escape(prompt_id, quote=True)}/int-check">
        {operator}
        <input type="hidden" name="expected_state_version" value="{state_version}" />
        <p class="helper">一次失去 5 点以上理智，要掷智力。成功表示他明白了发生的事，可能临时疯狂。失败就没事。不能重掷，也不能花幸运。</p>
        <button class="button-button secondary" type="submit">{label}</button>
      </form>
    """


def render_keeper_san_int(
    *, session_id: str, prompt: dict[str, Any], operator_id: str,
    state_version: int, session_status: str, actions: list[dict[str, Any]],
    condition: dict[str, Any] | None = None,
) -> str:
    if int(prompt.get("san_loss_applied") or 0) < 5:
        return '<p class="helper">这次损失不到 5 点，不用做智力检定。</p>'
    receipt = next((a.get("structured_action") for a in actions
                    if a.get("structured_action", {}).get("type") == SAN_INT_RECEIPT_TYPE
                    and a["structured_action"].get("san_aftermath_prompt_id") == prompt["prompt_id"]), None)
    if receipt:
        return render_san_int_result(receipt, reviewed=_has_keeper_ruling(receipt, actions))
    if condition and condition.get("phase") != "recovered":
        return '<p class="helper">他已经有疯狂状态了，不用再掷。</p>'
    if int(prompt.get("san_current_sanity") or 0) <= 0:
        return '<p class="helper">理智已经是 0，不用再掷。</p>'
    if not prompt.get("source_action_id"):
        return '<p class="helper">找不到那次理智损失，请手动处理。</p>'
    if session_status != "active":
        return '<p class="helper">继续本局后可掷智力检定。</p>'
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
            '<p class="helper">继续本局后可掷智力检定。</p>'
        )
        cards.append(f'<article class="list-card"><h4>{escape(item["source_label"])}</h4>'
                     f'<p>已经损失理智 {int(item["loss_applied"])}。</p>{form}</article>')
    actions = view.get("visible_authoritative_actions") or []
    receipts = [a["structured_action"] for a in actions
                if a.get("structured_action", {}).get("type") == SAN_INT_RECEIPT_TYPE
                and a["structured_action"].get("target_actor_id") == actor_id]
    cards.extend(render_san_int_result(item, reviewed=_has_keeper_ruling(item, actions)) for item in receipts[-5:])
    if not cards:
        return ""
    return '<section id="investigator-san-int"><h4>理智冲击后的智力检定</h4>' + "".join(cards) + '</section>'
