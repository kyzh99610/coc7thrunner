from __future__ import annotations

from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.api.web_narration_tracks import MAX_TRACK_FIELDS, TRACK_FIELDS


_SOURCE_PREFIX = "resolve_player_action__"
_TEXT_FIELDS = {
    "narration_text": 8192,
    "beat_outcome_override_reason": 2048,
    "beat_report_note": 2048,
    "npc_outcome_stance": 512,
    "track_reason": 1024,
}
_FORM_FIELDS = {
    *_TEXT_FIELDS, "operator_id", "expected_state_version", "visibility_scope",
    "recipient_actor_id", "narration_confirmed", "audience_expansion_confirmed",
    "confirmed_beat_id", "beat_outcome_confirmed", "beat_outcome_override_confirmed",
    "beat_report_receiver", "beat_report_confirmed",
    "npc_outcome_id", "npc_outcome_present", "npc_outcome_confirmed", "npc_introduction_only",
}
_VALIDATION_MESSAGES = {
    "keeper narration text must not be blank": "请写下结果。",
    "keeper narration source action IDs must be 1-120 characters": "那条行动已经处理了，请重新选。",
    "keeper narration source action IDs must be unique": "同一条行动选了两次。",
    "unsupported keeper narration audience": "请选择谁能看到。",
    "group narration must not also name a private recipient": "告诉几个人时，不用再选单独告诉谁。",
    "group narration requires 2-4 unique investigators": "小组叙事至少选择 2 名、最多 4 名不同调查员。",
    "invalid group narration recipient": "请重新选择告诉哪几个人。",
    "only group narration may specify multiple recipients": "选了「其中几个人」才需要勾选名字。",
    "private keeper narration requires one recipient": "请选择告诉谁。",
    "private keeper narration may resolve at most one player action": "私下的话只能回应一条行动。",
    "public or Keeper-only narration must not name a recipient": "选了「只告诉一个人」才需要选是谁。",
    "Keeper-only narration must not resolve player actions": "只给自己看的记录不能了结玩家的行动，请重新选谁能看到。",
}


def keeper_narration_validation_message(exc: ValidationError) -> str:
    labels = {
        "narration_text": "叙述", "npc_outcome": "人物结果", "stance": "人物状态文字",
        "beat_outcome_override_reason": "剧情结果例外说明", "visibility_scope": "谁能看到",
        "recipient_actor_id": "私语目标", "recipient_actor_ids": "小组接收者",
        "receiver_actor_id": "回报接收者", "keeper_note": "消息怎么来的", "keeper_reason": "计数原因",
        "source_player_action_ids": "玩家的行动", "operator_id": "主持人身份",
    }
    messages: list[str] = []
    # Never echo the submitted dict, internal model name, or validation-library URL.
    for error in exc.errors(include_input=False, include_url=False):
        path = error.get("loc") or ()
        label = labels.get(str(path[-1]), "写的内容") if path else "写的内容"
        kind = error["type"]
        if kind == "value_error":
            message = error["msg"].removeprefix("Value error, ")
            message = _VALIDATION_MESSAGES.get(message, message)
        elif path == ("expected_state_version",):
            message = "页面不是最新的，请重新打开主持台。"
        elif kind == "string_too_long":
            message = f"{label}不能超过 {error['ctx']['max_length']} 字。"
        elif kind == "string_too_short":
            message = f"请填写{label}。"
        else:
            message = f"请重新检查{label}。"
        if message not in messages:
            messages.append(message)
    return "；".join(messages) or "没有写好，请检查。"


async def read_keeper_narration_form(request: Request) -> dict[str, str]:
    """Bound the failed-form echo and reject ambiguous duplicate selections."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        raise ValueError("没有发布，请从主持台提交。")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 65536:
            raise ValueError("文字太长，没有发布。请返回上一页缩短。")
        body.extend(chunk)
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict",
                         max_num_fields=48 + MAX_TRACK_FIELDS)
        track_fields = sum(key.startswith(TRACK_FIELDS) for key, _ in pairs)
        if track_fields > MAX_TRACK_FIELDS or len(pairs) - track_fields > 48:
            raise ValueError("too many fields")
    except (ValueError, UnicodeError) as exc:
        raise ValueError("没有发布，请返回上一页再试。") from exc
    form: dict[str, str] = {}
    for key, value in pairs:
        if key in form:
            raise ValueError("没有发布，请返回上一页再试。")
        if (
            len(key) > 256 or len(value) > _TEXT_FIELDS.get(key, 256)
            or not (key in _FORM_FIELDS or key.startswith((_SOURCE_PREFIX, "narration_recipient__", *TRACK_FIELDS)))
        ):
            raise ValueError("文字太长，没有发布。请返回上一页缩短。")
        form[key] = value
    return form
