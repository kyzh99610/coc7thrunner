from __future__ import annotations

from urllib.parse import parse_qsl

from fastapi import Request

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
    "confirmed_beat_id", "beat_report_receiver", "npc_outcome_id", "npc_outcome_present",
}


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
