from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.error_details import extract_error_detail


FORM_LIMITS = {
    'operator_id': 80, 'expected_state_version': 12, 'status': 24,
    'note': 4000, 'aftermath_label': 80, 'duration_rounds': 3,
}


async def read_keeper_prompt_form(request: Request, *, allow_priority: bool = False) -> dict[str, str]:
    if request.headers.get('content-type', '').split(';', 1)[0] != 'application/x-www-form-urlencoded':
        raise ValueError('请使用主持台的待办处理表单。')
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 64 * 1024:
            raise ValueError('待办处理内容过长，尚未保存。')
    try:
        pairs = parse_qsl(body.decode('utf-8'), keep_blank_values=True, errors='strict', max_num_fields=8)
    except (UnicodeError, ValueError) as exc:
        raise ValueError('待办表单编码或字段数量无效，尚未保存。') from exc
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError('待办表单含重复字段，尚未保存；请刷新页面后重新核对。')
    limits = FORM_LIMITS | ({'priority': 24} if allow_priority else {})
    if any(key not in limits or len(value) > limits[key] for key, value in pairs):
        raise ValueError('待办表单含不支持的字段或过长内容，尚未保存。')
    return dict(pairs)


def keeper_prompt_version(form: Mapping[str, str]) -> int:
    value = form.get('expected_state_version', '')
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 10**12:
        raise ValueError('待办页面版本缺失或无效，尚未保存；请刷新主持台、核对当前待办后再提交。')
    return int(value)


def keeper_prompt_error(exc: Exception, form: Mapping[str, str]) -> dict[str, Any]:
    detail = extract_error_detail(exc) if not isinstance(exc, ValidationError) else {
        'message': '待办尚未保存，请核对处理状态、备注和理智后续裁定的填写内容。',
    }
    result = dict(detail) if isinstance(detail, dict) else {'message': str(detail)}
    # Retain text only on this error page, never replay a decision against a newer version.
    note = form.get('note', '')
    if note and len(note) <= FORM_LIMITS['note']:
        result['errors'] = [*result.get('errors', []), {
            'message': '未保存的 Keeper 备注（仅此页保留，未写入历史）：' + note,
        }, {'message': '请先核对当前待办，再手动填写备注并选择处理状态；不会自动重试。'}]
    return result
