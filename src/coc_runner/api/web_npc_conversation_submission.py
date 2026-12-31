from __future__ import annotations

import re
from typing import Literal
from urllib.parse import parse_qsl

from fastapi import Request


NpcConversationOperation = Literal["record", "reply", "follow_up"]
COMMON_LIMITS = {"operator_id": 80, "expected_state_version": 12, "language_preference": 10}
WITNESS_FIELDS = tuple(f"witness_{i}" for i in range(1, 5))
ENCOUNTER_FIELDS = {"peer_npc_id": 120, "encounter_manner": 12, "encounter_confirmed": 5,
                    **dict.fromkeys(WITNESS_FIELDS, 80)}
FORM_LIMITS = {
    "record": {**COMMON_LIMITS, **ENCOUNTER_FIELDS, "npc_id": 120, "kind": 20, "text": 600,
               "publish_to_witnesses": 5, "record_confirmed": 5, "investigation_plan_id": 160,
               "private_listener_id": 80, "heard_by": 80, "approach_plan_id": 160, "recognition_change": 16,
               "memory_record_id": 80, "recognition_confirmed": 5},
    "reply": {**COMMON_LIMITS, "npc_id": 120, "source_player_action_id": 80,
              "favor_plan_id": 160,
              "pledge_stance": 120, "pledge_stance_confirmed": 5,
              "kind": 20, "text": 600, "dialogue_confirmed": 5, "investigation_plan_id": 160, "clue_seen": 5},
    "follow_up": {**COMMON_LIMITS, "status": 20, "note": 600, "follow_up_confirmed": 5},
}


async def read_npc_conversation_form(
    request: Request, operation: NpcConversationOperation,
) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16384:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError("Invalid percent encoding")
        pairs = parse_qsl(encoded, errors="strict", keep_blank_values=True, max_num_fields=13)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    limits = FORM_LIMITS[operation]
    if any(key == "clue_seen" and value not in {"true", "false"} for key, value in pairs):
        raise ValueError("请重新选要给对方看的东西。")
    values = dict(pairs)
    if operation == "record" and ENCOUNTER_FIELDS.keys() & values.keys():
        if (not values.get("peer_npc_id") or not values.get("encounter_manner")
                or not values.get("encounter_confirmed")
                or values.keys() - ENCOUNTER_FIELDS.keys() - COMMON_LIMITS.keys()
                - {"npc_id", "kind", "text", "record_confirmed"}):
            raise ValueError("这次没有保存。请刷新页面再试。")
    elif len(pairs) > 10:
        raise ValueError("这次没有保存。请刷新页面再试。")
    recognition = {"recognition_change", "recognition_confirmed", "memory_record_id"}
    if operation == "record" and recognition & values.keys() and not all(values.get(k) for k in recognition):
        raise ValueError("请重新选相认时提到的旧话。")
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in limits or len(value) > limits[key] for key, value in pairs
    ):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)
