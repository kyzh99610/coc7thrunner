from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
import re
from typing import Any
from urllib.parse import parse_qsl, quote

from fastapi import Request
from pydantic import ValidationError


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


async def read_keeper_ending_form(request: Request) -> dict[str, str]:
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/x-www-form-urlencoded':
        raise ValueError('请使用主持台的结局表单；未结束本局。')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 65536:
            raise ValueError('输入超出副本保留上限，未结束本局；请返回原页检查文字。')
        body.extend(chunk)
    try:
        text = body.decode('utf-8')
        if re.search(r'%(?![0-9a-fA-F]{2})', text):
            raise ValueError('Invalid percent encoding')
        pairs = parse_qsl(text, keep_blank_values=True, errors='strict', max_num_fields=len(_LIMITS))
    except (ValueError, UnicodeError) as exc:
        raise ValueError('结局表单编码或字段数量无效，未结束本局；请返回原页检查文字。') from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in _LIMITS or len(value) > _LIMITS[key] for key, value in pairs
    ):
        raise ValueError('结局表单有重复、不支持或超长字段，未结束本局；请返回原页检查文字。')
    return dict(pairs)


def keeper_ending_validation_message(exc: ValidationError) -> str:
    labels = {'public_epilogue': '公开尾声', 'keeper_note': 'Keeper 私密备注',
              'override_reason': 'override 理由', 'conclusion_id': '结局选择',
              'operator_id': '主持人身份', 'expected_state_version': '页面版本'}
    messages = []
    for error in exc.errors(include_input=False, include_url=False):
        path = error.get('loc') or ()
        label = labels.get(str(path[-1]), '结局填写内容') if path else '结局填写内容'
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

    @classmethod
    def from_form(cls, form: Mapping[str, str]) -> KeeperEndingWorkingCopy | None:
        if not any(form.get(key) for key in _TEXT_FIELDS):
            return None
        return cls(form.get('conclusion_id', '').strip(), form.get('expected_state_version', ''),
                   *(form.get(key, '') for key in _TEXT_FIELDS))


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
        不会自动重试、结束本局，也不会恢复旧版本或确认勾选。私密备注与 override 理由不会变成公开尾声。</p>
      {fields}
      <div class="toolbar">{restore}
        <button type="button" class="button-button ghost" data-ending-copy-discard>放弃这份未提交的结局副本</button>
        <a href="{escape(href, quote=True)}" target="_blank" rel="noopener noreferrer">另开最新主持台，保留本页文字</a>
      </div>
      <p class="helper" role="status" aria-live="polite" data-ending-copy-status></p>
      <noscript>可以手动复制文字；请重新核对结局和所有确认。副本未保存，不会自动提交。</noscript>
    </section>'''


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
    for (const source of fields) form.elements.namedItem(source.dataset.endingCopyField).value = source.value;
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
