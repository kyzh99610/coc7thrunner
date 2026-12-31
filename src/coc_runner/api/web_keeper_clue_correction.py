from __future__ import annotations

from html import escape
from typing import Mapping
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_app_layout import local_time
from coc_runner.domain.clue_correction import CLUE_CORRECTION, MAX_CLUE_CORRECTION_TEXT, clue_correction_audience
from coc_runner.domain.models import ActorType, SessionState, SessionStatus, VisibilityScope


def clue_correction_href(session_id: str, clue_id: str) -> str:
    return f'/app/sessions/{quote(session_id, safe="")}/keeper/clues/{quote(clue_id, safe="")}/correction'


def render_clue_correction(
    session: SessionState, clue_id: str, *, saved_event: str = "", working_copy: Mapping[str, str] | None = None,
) -> str:
    matches = [clue for clue in session.scenario.clues if clue.clue_id == clue_id]
    if len(matches) != 1:
        raise LookupError("没有找到这条线索，请回到主持台重新选。")
    clue = matches[0]
    scope, audience = clue_correction_audience(clue, [p.actor_id for p in session.participants])
    names = {p.actor_id: p.display_name for p in session.participants}
    recipients = ("全桌公开" if scope == VisibilityScope.PUBLIC else "只有主持人看得到（线索还没给出调查员）"
                  if scope == VisibilityScope.KP_ONLY else "主持人与原知情者：" + "、".join(names[a] for a in audience))
    events = [event for event in session.timeline if event.is_authoritative and not event.hallucination_flag
              and event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
              and event.structured_payload.get("type") == CLUE_CORRECTION
              and event.structured_payload.get("clue_id") == clue_id]
    saved = '<p role="status">改好了。以前的记录还在。</p>' if any(e.event_id == saved_event for e in events) else ''
    rows: list[str] = []
    for event in reversed(events):
        proofs = [entry for entry in session.audit_log if entry.actor_id == session.keeper_id and entry.subject_id == clue_id
                  and entry.details.get('control_type') == CLUE_CORRECTION and entry.details.get('event_id') == event.event_id]
        audit = (f'<details><summary>校对原文与原因（只有主持人看得到）</summary><p>更正前：{escape(str(proofs[0].details.get("previous_text") or ""))}</p>'
                 f'<p>原因：{escape(str(proofs[0].details.get("reason") or ""))}</p></details>') if len(proofs) == 1 else ''
        rows.append(f'<li><p>{local_time(event.created_at.isoformat())}</p><p>{escape(event.text)}</p>{audit}</li>')
    history = ''.join(rows)
    form = '<p>本局已结束，不能再改。</p>'
    if session.status != SessionStatus.COMPLETED:
        copy = working_copy or {}
        form = f'''<form class="form-stack" method="post" action="{escape(clue_correction_href(session.session_id, clue_id), quote=True)}">
          <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{session.state_version}" />
          <label>更正后的完整正文<textarea name="text" rows="8" maxlength="{MAX_CLUE_CORRECTION_TEXT}" required>{escape(copy.get('text', clue.text))}</textarea></label>
          <p class="helper">最多 {MAX_CLUE_CORRECTION_TEXT:,} 字，保留段落与换行。</p>
          <label>更正原因（只有主持人看得到）<textarea name="reason" rows="3" maxlength="400" required>{escape(copy.get('reason', ''))}</textarea></label>
          <input type="hidden" name="correction_confirmed" value="true" />
          <button class="button-button" type="submit">保存更正</button></form>'''
    return f'''<section class="page-head"><p>主持人看过</p><h1>更正线索正文</h1>
      <p>改错字或写错的内容。知道这条线索的人会看到新的版本。</p>
      <a class="button-link secondary" href="/app/sessions/{quote(session.session_id, safe='')}/keeper#keeper-clue-reveal-control">返回主持台</a></section>
      <section class="surface" id="clue-correction-editor"><h2>{escape(clue.title)}</h2>{saved}
      <h3>现在的正文</h3><p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(clue.text)}</p>
      <p><strong>更正通知：</strong>{escape(recipients)}</p>

      {'<p role="alert">没有保存。你写的字在下面，请对照上面的最新内容再试。</p>' if working_copy else ''}
      {form}</section><section class="surface"><h2>已保存的更正</h2><ol>{history}</ol>
      {'' if events else '<p>没有改过。</p>'}</section>'''


async def read_clue_correction_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 128 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=5)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    limits = {"operator_id": 80, "expected_state_version": 12, "text": MAX_CLUE_CORRECTION_TEXT, "reason": 400, "correction_confirmed": 5}
    if len({key for key, _ in pairs}) != len(pairs) or any(key not in limits or len(value) > limits[key] for key, value in pairs):
        raise ValueError("内容太长，没有保存。")
    form = dict(pairs)
    if form.get("correction_confirmed") != "true":
        raise ValueError("请看过正文，再确认知道的人不变。")
    keeper_prompt_version(form)
    return form
