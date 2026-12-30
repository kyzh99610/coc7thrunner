from __future__ import annotations

from dataclasses import dataclass
from html import escape
import re
from typing import Any, Literal, Mapping
from urllib.parse import parse_qsl

from fastapi import Request

from coc_runner.domain.npc_conversation import KIND_LABELS, STATUS_LABELS


NpcConversationOperation = Literal["record", "reply", "follow_up"]
COMMON_LIMITS = {"operator_id": 80, "expected_state_version": 12, "language_preference": 10}
WITNESS_FIELDS = tuple(f"witness_{i}" for i in range(1, 5))
ENCOUNTER_FIELDS = {"peer_npc_id": 120, "encounter_manner": 12, "encounter_confirmed": 5,
                    **dict.fromkeys(WITNESS_FIELDS, 80)}
FORM_LIMITS = {
    "record": {**COMMON_LIMITS, **ENCOUNTER_FIELDS, "npc_id": 120, "kind": 20, "text": 600,
               "publish_to_witnesses": 5, "record_confirmed": 5, "investigation_plan_id": 160,
               "private_listener_id": 80, "approach_plan_id": 160, "recognition_change": 16,
               "memory_record_id": 80, "recognition_confirmed": 5},
    "reply": {**COMMON_LIMITS, "npc_id": 120, "source_player_action_id": 80,
              "favor_plan_id": 160,
              "pledge_stance": 120, "pledge_stance_confirmed": 5,
              "kind": 20, "text": 600, "dialogue_confirmed": 5, "investigation_plan_id": 160, "clue_seen": 5},
    "follow_up": {**COMMON_LIMITS, "status": 20, "note": 600, "follow_up_confirmed": 5},
}


@dataclass(frozen=True)
class NpcConversationWorkingCopy:
    operation: NpcConversationOperation
    values: Mapping[str, str]
    record_id: str | None = None


async def read_npc_conversation_form(
    request: Request, operation: NpcConversationOperation,
) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用主持台的 NPC 对话表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16384:
            raise ValueError("NPC 对话表单过长，未提交记录。")
    try:
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError("Invalid percent encoding")
        pairs = parse_qsl(encoded, errors="strict", keep_blank_values=True, max_num_fields=13)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("NPC 对话表单编码或字段数量无效。") from exc
    limits = FORM_LIMITS[operation]
    if any(key == "clue_seen" and value not in {"true", "false"} for key, value in pairs):
        raise ValueError("出示确认无效。请重新核对材料。")
    values = dict(pairs)
    if operation == "record" and ENCOUNTER_FIELDS.keys() & values.keys():
        if (not values.get("peer_npc_id") or not values.get("encounter_manner")
                or not values.get("encounter_confirmed")
                or values.keys() - ENCOUNTER_FIELDS.keys() - COMMON_LIMITS.keys()
                - {"npc_id", "kind", "text", "record_confirmed"}):
            raise ValueError("请使用独立的碰面表单，核对双方、目击者与当时的表现。")
    elif len(pairs) > 10:
        raise ValueError("NPC 对话表单编码或字段数量无效。")
    recognition = {"recognition_change", "recognition_confirmed", "memory_record_id"}
    if operation == "record" and recognition & values.keys() and not all(values.get(k) for k in recognition):
        raise ValueError("请核对相认的旧话和本人意愿。")
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in limits or len(value) > limits[key] for key, value in pairs
    ):
        raise ValueError("NPC 对话表单含重复、不支持或过长字段，未提交记录。")
    return dict(pairs)


def render_npc_conversation_working_copy(
    snapshot: Mapping[str, Any], working_copy: NpcConversationWorkingCopy | None,
) -> str:
    if working_copy is None:
        return ""
    values, operation = working_copy.values, working_copy.operation
    limits = FORM_LIMITS[operation]
    labels = {
        "expected_state_version": "原提交版本", "npc_id": "原选人物", "kind": "原选记录类型",
        "source_player_action_id": "原提问声明", "status": "原选跟进状态",
        "text": "未提交的原话 / 回答", "note": "未提交的证据或处理说明",
        "publish_to_witnesses": "原拟发布给现场听众",
        "private_listener_id": "原拟单独交谈对象",
        "peer_npc_id": "当面遇见", "encounter_manner": "当时的表现",
        **dict.fromkeys(WITNESS_FIELDS, "原拟目击者"),
        "investigation_plan_id": "原选查访方案",
        "favor_plan_id": "原拟优先查访",
        "approach_plan_id": "原选主动搭话",
        "pledge_stance": "原拟调整的个人态度",
    }
    names = {str(npc["npc_id"]): str(npc["name"])
             for npc in (snapshot.get("scenario") or {}).get("npcs") or []}

    def display(key: str, value: str) -> str:
        if key in {"npc_id", "peer_npc_id"}:
            return names.get(value, value)
        if key == "encounter_manner":
            return {"familiar": "认得", "stranger": "没认出"}.get(value, value)
        if key == "private_listener_id" or key in WITNESS_FIELDS:
            return next((p["display_name"] for p in snapshot["participants"] if p["actor_id"] == value), "对象已不可用")
        if key in {"investigation_plan_id", "approach_plan_id", "favor_plan_id"}:
            return next((plan["title"] for plan in (snapshot.get("scenario") or {}).get("npc_investigation_plans") or []
                         if plan["plan_id"] == value), "方案已不可用")
        if key == "kind":
            return {"reunite": "当面认出另一人", "accept": "接下私约", "closed": "解除私约", "fulfilled": "已兑现",
                    "broken": "失约"}.get(value, KIND_LABELS.get(value, value))
        if key == "status":
            return STATUS_LABELS.get(value, value)
        if key == "publish_to_witnesses":
            return "是" if value == "true" else "否，仅 Keeper"
        return value

    rows = "".join(
        f'<dt>{label}</dt><dd style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(display(key, value))}</dd>'
        for key, label in labels.items()
        if key in limits and isinstance((value := values.get(key)), str) and value and len(value) <= limits[key]
    )
    if working_copy.record_id and len(working_copy.record_id) <= 80:
        rows = f'<dt>原跟进记录</dt><dd>{escape(working_copy.record_id)}</dd>' + rows
    title = {"record": "未提交的对话登记", "reply": "未提交的 NPC 回答", "follow_up": "未提交的对话跟进"}[operation]
    return (
        '<article id="npc-conversation-working-copy" class="list-card" role="status" style="grid-column:1/-1">'
        f'<h3>{title}</h3>'
        '<p>本次操作没有保存。文字副本仅留在本页，不是正式证言或核验结果，不会自动重发。</p>'
        f'<p>当前版本：{int(snapshot.get("state_version") or 0)}。请核对最新人物、原提问、听众与跟进状态；'
        '新表单不会沿用旧文字、发布选择或确认勾选。刷新或离开前，可自行保留需要的文字。</p>'
        f'<dl>{rows}</dl></article>'
    )
