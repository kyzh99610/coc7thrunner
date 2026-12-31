from __future__ import annotations

from typing import Mapping
from urllib.parse import parse_qsl

from fastapi import Request


FORM_LIMITS = {
    'operator_id': 80, 'expected_state_version': 12, 'status': 24,
    'note': 4000, 'aftermath_label': 80, 'duration_rounds': 3,
}


async def read_keeper_prompt_form(request: Request, *, allow_priority: bool = False) -> dict[str, str]:
    if request.headers.get('content-type', '').split(';', 1)[0] != 'application/x-www-form-urlencoded':
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 64 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode('utf-8'), keep_blank_values=True, errors='strict', max_num_fields=8)
    except (UnicodeError, ValueError) as exc:
        raise ValueError('没有保存，请刷新后再试。') from exc
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError('没有保存，请刷新后再试。')
    limits = FORM_LIMITS | ({'priority': 24} if allow_priority else {})
    if any(key not in limits or len(value) > limits[key] for key, value in pairs):
        raise ValueError('内容太长，没有保存。')
    return dict(pairs)


def keeper_prompt_version(form: Mapping[str, str]) -> int:
    value = form.get('expected_state_version', '')
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 10**12:
        raise ValueError('页面不是最新的，没有保存。请刷新后再试。')
    return int(value)
