from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from html import escape
import re
from typing import Any
from urllib.parse import parse_qsl, quote

from fastapi import Request
from pydantic import ValidationError

from coc_runner.domain.scenario_epilogue import (
    MAX_EPILOGUE_ACTOR_ID_LENGTH, MAX_PERSONAL_EPILOGUE_LENGTH, MAX_PERSONAL_EPILOGUES,
)
from coc_runner.domain.scenario_resolution import AfterwordSuggestion


_PERSONAL_PREFIX = 'personal_epilogue__'
_PERSONAL_COPY_LIMIT = 2048
_TEXT_FIELDS = {
    'public_epilogue': ('未提交的公开尾声', 2048),
    'keeper_note': ('未提交的 Keeper 私密备注', 2048),
    'override_reason': ('未提交的 override 理由', 1024),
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
            f'<p class="meta-line">据本人已确认的选择：{escape(choice.choice_title)}</p>'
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
    tip = ('<p class="helper">草稿仅供参考。只发送下方各人文本框中的定稿，留空不发送。</p>' if count else '')
    return f'''<details class="web-shell-advanced" data-personal-epilogue-fields>
      <summary>个人尾声（可选，仅对应调查员和 Keeper 可见）{badge}</summary>
      <p class="helper">只写对应调查员本人知道的收束。确认结案时随公开尾声一并保存，不进入全桌公开记录，也不会带入下一场或改动人物卡。</p>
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
    return (f'<details class="web-shell-advanced"><summary>已保存的个人尾声（非公开）</summary>'
            f'<ul class="meta-list">{cards}</ul></details>') if cards else ''


async def read_keeper_ending_form(request: Request) -> dict[str, str]:
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/x-www-form-urlencoded':
        raise ValueError('请使用主持台的结局表单；未结束本局。')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 160 * 1024:
            raise ValueError('输入超出副本保留上限，未结束本局；请返回原页检查文字。')
        body.extend(chunk)
    try:
        text = body.decode('utf-8')
        if re.search(r'%(?![0-9a-fA-F]{2})', text):
            raise ValueError('Invalid percent encoding')
        pairs = parse_qsl(text, keep_blank_values=True, errors='strict', max_num_fields=len(_LIMITS) + MAX_PERSONAL_EPILOGUES)
    except (ValueError, UnicodeError) as exc:
        raise ValueError('结局表单编码或字段数量无效，未结束本局；请返回原页检查文字。') from exc
    if (len({key for key, _ in pairs}) != len(pairs)
            or sum(key not in _LIMITS for key, _ in pairs) > MAX_PERSONAL_EPILOGUES
            or any(len(value) > _LIMITS.get(key, _PERSONAL_COPY_LIMIT if _personal_recipient(key) is not None else -1)
                   for key, value in pairs)):
        raise ValueError('结局表单有重复、不支持或超长字段，未结束本局；请返回原页检查文字。')
    return dict(pairs)


def keeper_ending_validation_message(exc: ValidationError) -> str:
    labels = {'public_epilogue': '公开尾声', 'keeper_note': 'Keeper 私密备注',
              'override_reason': 'override 理由', 'conclusion_id': '结局选择',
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
            message = f'请重新核对{label}。'
        if message not in messages:
            messages.append(message)
    return '；'.join(messages) or '请重新核对结局填写内容。'


@dataclass(frozen=True, slots=True)
class KeeperEndingWorkingCopy:
    conclusion_id: str
    submitted_version: str
    public_epilogue: str
    keeper_note: str
    override_reason: str
    personal_epilogues: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_form(cls, form: Mapping[str, str]) -> KeeperEndingWorkingCopy | None:
        personal = personal_epilogues_from_form(form, trim=False)
        if not personal and not any(form.get(key) for key in _TEXT_FIELDS):
            return None
        return cls(form.get('conclusion_id', '').strip(), form.get('expected_state_version', ''),
                   *(form.get(key, '') for key in _TEXT_FIELDS), personal_epilogues=personal)


def render_keeper_ending_working_copy(
    copy: KeeperEndingWorkingCopy | None, *, snapshot: Mapping[str, Any],
) -> str:
    if copy is None:
        return ''
    conclusion = next((item for item in (snapshot.get('scenario') or {}).get('conclusions', [])
                       if item.get('conclusion_id') == copy.conclusion_id), None)
    available = snapshot.get('status') == 'active' and not snapshot.get('scenario_resolution') and conclusion is not None
    fields = ''.join(
        f'<label>{label}<textarea rows="4" readonly data-ending-copy-field="{key}">\n'
        f'{escape(getattr(copy, key))}</textarea></label>'
        for key, (label, _) in _TEXT_FIELDS.items() if getattr(copy, key)
    )
    recipients = human_ending_recipients(snapshot)
    fields += ''.join(
        f'<label>{escape(recipients[actor_id])} 未提交的个人尾声'
        f'<textarea rows="4" readonly data-ending-copy-field="{_personal_field(actor_id)}">\n'
        f'{escape(value)}</textarea></label>'
        for actor_id, value in copy.personal_epilogues.items() if actor_id in recipients
    )
    if copy.personal_epilogues.keys() - recipients.keys():
        fields += '<p>已省略不属于本团真人调查员的个人尾声。</p>'
    title = str(conclusion.get('title') or copy.conclusion_id) if conclusion else '原结局已不可选'
    restore = ('<button type="button" class="button-button secondary" data-ending-copy-restore>'
               '仅填回本结局文字，重新审阅</button>' if available else '')
    href = f"/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper#keeper-scenario-resolution"
    return f'''<section id="keeper-ending-working-copy" class="surface" data-ending-copy
        data-ending-conclusion-id="{escape(copy.conclusion_id, quote=True)}">
      <h2>未提交的结局文字已保留</h2>
      <p>原结局：{escape(title)}；原提交版本：{escape(copy.submitted_version or '未提供')}；
        当前版本：{int(snapshot.get('state_version') or 0)}。</p>
      <p>{'可填回同一结局的文字，再核对当前证据、尾声与人工确认。' if available else '会话不在进行中、已经结案或原结局不再可选。副本仅供复制参考，不能套用到其他结局或场次。'}</p>
      <p class="helper">只在当前 Keeper 页面保留，未写入历史、存档、草稿或行为记忆；刷新或关闭会丢失。
        不会自动重试、结束本局，也不会恢复旧版本或确认勾选。个人尾声、私密备注与 override 理由不会变成公开尾声。</p>
      {fields}
      <div class="toolbar">{restore}
        <button type="button" class="button-button ghost" data-ending-copy-discard>放弃这份未提交的结局副本</button>
        <a href="{escape(href, quote=True)}" target="_blank" rel="noopener noreferrer">另开最新主持台，保留本页文字</a>
      </div>
      <p class="helper" role="status" aria-live="polite" data-ending-copy-status></p>
      <noscript>可以手动复制文字；请重新核对结局和所有确认。副本未保存，不会自动提交。</noscript>
    </section>'''


KEEPER_AFTERWORD_SCRIPT = r"""
for (const button of document.querySelectorAll('#keeper-scenario-resolution [data-append-afterword]')) {
  const recipient = button.closest('[data-afterword-recipient]');
  const field = recipient.querySelector('textarea');
  const status = recipient.querySelector('[data-afterword-status]');
  const text = button.closest('[data-afterword-draft]').querySelector('[data-afterword-text]').textContent;
  button.hidden = false;
  button.addEventListener('click', () => {
    if (field.value.includes(text)) {
      status.textContent = '这段文字已在个人尾声中，未重复添加。';
      return;
    }
    const next = field.value ? field.value + '\n' + text : text;
    if (next.length > field.maxLength) {
      status.textContent = '加上这段将超过字数上限，已保留原文。请删减或手动摘录。';
      return;
    }
    field.value = next;
    for (const box of button.form.querySelectorAll('input[type=checkbox]')) box.checked = false;
    field.dispatchEvent(new Event('input', {bubbles:true}));
    status.textContent = '已追加到本人的文本框，尚未发送。请审阅后重新确认。';
    field.focus();
  });
}
"""


KEEPER_ENDING_COPY_SCRIPT = r"""
(() => {
  const copy = document.querySelector('[data-ending-copy]');
  if (!copy) return;
  const forms = Array.from(document.querySelectorAll('#keeper-scenario-resolution form'));
  const form = forms.find(item => item.elements.namedItem('conclusion_id')?.value === copy.dataset.endingConclusionId);
  const fields = Array.from(copy.querySelectorAll('[data-ending-copy-field]'));
  const output = copy.querySelector('[data-ending-copy-status]');
  let adopted = false, leaving = false;
  const pending = () => !copy.hidden;
  copy.querySelector('[data-ending-copy-restore]')?.addEventListener('click', () => {
    if (!form) return;
    if (fields.some(source => {
      const target = form.elements.namedItem(source.dataset.endingCopyField);
      return !target || target.tagName !== 'TEXTAREA' ||
        (target.value !== target.defaultValue && target.value !== source.value);
    })) {
      output.textContent = '表单已有不同编辑，或当前结局字段已变化，未覆盖。请先复制、处理当前文字，再决定是否采用副本。';
      return;
    }
    for (const input of form.elements) {
      if (input.type === 'checkbox' || input.type === 'radio') input.checked = false;
    }
    for (const source of fields) {
      const target = form.elements.namedItem(source.dataset.endingCopyField);
      target.value = source.value;
      const section = target.closest?.('[data-personal-epilogue-fields]');
      if (section) section.open = true;
    }
    adopted = true;
    output.textContent = '只填回了本结局的文字，尚未提交。请核对最新证据条件、公开与私密范围，并重新勾选确认；override 仍须单独审阅。';
    window.CocKeeperTools?.reveal(form);
    form.scrollIntoView({block: 'center'});
    form.elements.namedItem('public_epilogue').focus();
  });
  copy.querySelector('[data-ending-copy-discard]')?.addEventListener('click', () => {
    copy.replaceChildren(); copy.hidden = true;
  });
  document.addEventListener('submit', event => {
    if (event.defaultPrevented || !(event.target instanceof HTMLFormElement) ||
        (event.target.getAttribute('method') || 'get').toLowerCase() !== 'post') return;
    if (pending() && (event.target !== form || !adopted)) {
      event.preventDefault(); event.stopImmediatePropagation();
      output.textContent = '还有未提交的结局副本。请先填回本结局并重新审阅，或明确放弃副本，再执行其他操作。';
      copy.scrollIntoView({block: 'center'});
      return;
    }
    leaving = true;
    queueMicrotask(() => { if (event.defaultPrevented) leaving = false; });
  }, true);
  window.addEventListener('beforeunload', event => {
    if (!leaving && pending()) { event.preventDefault(); event.returnValue = ''; }
  });
  window.addEventListener('pageshow', () => { leaving = false; });
})();
"""
