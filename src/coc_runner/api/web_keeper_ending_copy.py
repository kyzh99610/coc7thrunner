from __future__ import annotations

from collections.abc import Mapping
from html import escape
import re
from typing import Any
from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.domain.scenario_epilogue import (
    MAX_EPILOGUE_ACTOR_ID_LENGTH, MAX_PERSONAL_EPILOGUE_LENGTH, MAX_PERSONAL_EPILOGUES,
)
from coc_runner.domain.scenario_resolution import AfterwordSuggestion


_PERSONAL_PREFIX = 'personal_epilogue__'
_PERSONAL_COPY_LIMIT = 2048
_TEXT_FIELDS = {
    'public_epilogue': ('没有保存的公开尾声', 2048),
    'keeper_note': ('没有保存的备注', 2048),
    'override_reason': ('没有保存的破例理由', 1024),
}
_LIMITS = {
    **{key: limit for key, (_, limit) in _TEXT_FIELDS.items()},
    'operator_id': 80, 'expected_state_version': 12, 'conclusion_id': 120,
    'resolution_confirmed': 5, 'override_confirmed': 5,
}


def _personal_field(actor_id: str) -> str:
    return _PERSONAL_PREFIX + actor_id.encode('utf-8').hex()


def _personal_recipient(name: str) -> str | None:
    if not name.startswith(_PERSONAL_PREFIX):
        return None
    encoded = name.removeprefix(_PERSONAL_PREFIX)
    if not 2 <= len(encoded) <= MAX_EPILOGUE_ACTOR_ID_LENGTH * 8 or not re.fullmatch(r'[0-9a-f]+', encoded):
        return None
    try:
        actor_id = bytes.fromhex(encoded).decode('utf-8')
    except ValueError:
        return None
    return actor_id if len(actor_id) <= MAX_EPILOGUE_ACTOR_ID_LENGTH and actor_id == actor_id.strip() else None


def personal_epilogues_from_form(form: Mapping[str, str], *, trim: bool = True) -> dict[str, str]:
    return {
        actor_id: value.strip() if trim else value
        for key, value in form.items()
        if (actor_id := _personal_recipient(key)) is not None and value.strip()
    }


def render_personal_epilogue_fields(
    investigators: Mapping[str, str], suggestions: Mapping[str, list[AfterwordSuggestion]],
) -> str:
    if not investigators:
        return ''
    fields = []
    count = 0
    for actor_id, name in investigators.items():
        choices = suggestions.get(actor_id, [])
        count += len(choices)
        drafts = ''.join(
            '<div data-afterword-draft>'
            f'<p class="meta-line">按他自己的选择：{escape(choice.choice_title)}</p>'
            f'<p class="personal-epilogue-prose" data-afterword-text>{escape(choice.text)}</p>'
            f'<button type="button" hidden class="button-button secondary" data-append-afterword>'
            f'追加到{escape(name)}的个人尾声</button></div>' for choice in choices
        )
        fields.append(
            f'<div data-afterword-recipient>{drafts}'
            f'<label>{escape(name)} 的个人尾声'
            f'<textarea name="{_personal_field(actor_id)}" rows="3" maxlength="{MAX_PERSONAL_EPILOGUE_LENGTH}"></textarea></label>'
            + ('<p role="status" class="helper" data-afterword-status></p>' if drafts else '') + '</div>'
        )
    badge = f' · {count} 条后日谈草稿' if count else ''
    tip = ('<p class="helper">只会发出下面框里的字，留空就不发。</p>' if count else '')
    return f'''<details class="web-shell-advanced" data-personal-epilogue-fields>
      <summary>给每个人单独写几句（可不写）{badge}</summary>
      <p class="helper">只有这位玩家和你看得到，不写就不发。</p>
      {tip}{''.join(fields)}
    </details>'''


def human_ending_recipients(snapshot: Mapping[str, Any]) -> dict[str, str]:
    return {
        actor_id: str(item.get('display_name') or actor_id)
        for item in snapshot.get('participants') or []
        if isinstance(item, dict) and item.get('kind') == 'human'
        and isinstance(actor_id := item.get('actor_id'), str) and actor_id != snapshot.get('keeper_id')
    }


def render_saved_personal_epilogues(epilogues: object, investigators: Mapping[str, str]) -> str:
    if not isinstance(epilogues, dict):
        return ''
    cards = ''.join(
        f'<li><strong>{escape(name)}</strong><p class="personal-epilogue-prose">{escape(text)}</p></li>'
        for actor_id, name in investigators.items()
        if isinstance(text := epilogues.get(actor_id), str) and text
    )
    return (f'<details class="web-shell-advanced"><summary>个人尾声（私下）</summary>'
            f'<ul class="meta-list">{cards}</ul></details>') if cards else ''


async def read_keeper_ending_form(request: Request) -> dict[str, str]:
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/x-www-form-urlencoded':
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 160 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
        body.extend(chunk)
    try:
        text = body.decode('utf-8')
        if re.search(r'%(?![0-9a-fA-F]{2})', text):
            raise ValueError('Invalid percent encoding')
        pairs = parse_qsl(text, keep_blank_values=True, errors='strict', max_num_fields=len(_LIMITS) + MAX_PERSONAL_EPILOGUES)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if (len({key for key, _ in pairs}) != len(pairs)
            or sum(key not in _LIMITS for key, _ in pairs) > MAX_PERSONAL_EPILOGUES
            or any(len(value) > _LIMITS.get(key, _PERSONAL_COPY_LIMIT if _personal_recipient(key) is not None else -1)
                   for key, value in pairs)):
        raise ValueError("这次没有保存。请刷新页面再试。")
    return dict(pairs)


def keeper_ending_validation_message(exc: ValidationError) -> str:
    labels = {'public_epilogue': '公开尾声', 'keeper_note': '主持人私密备注',
              'override_reason': '破例理由', 'conclusion_id': '结局选择',
              'operator_id': '主持人身份', 'expected_state_version': '页面版本'}
    messages = []
    for error in exc.errors(include_input=False, include_url=False):
        path = error.get('loc') or ()
        label = ('个人尾声' if path and path[0] == 'personal_epilogues'
                 else labels.get(str(path[-1]), '结局填写内容') if path else '结局填写内容')
        if error['type'] == 'string_too_long':
            message = f"{label}不能超过 {error['ctx']['max_length']} 字。"
        elif error['type'] == 'string_too_short':
            message = f"{label}至少需要 {error['ctx']['min_length']} 字。"
        else:
            message = f'请重新检查{label}。'
        if message not in messages:
            messages.append(message)
    return '；'.join(messages) or '结局没有写好，请检查。'
