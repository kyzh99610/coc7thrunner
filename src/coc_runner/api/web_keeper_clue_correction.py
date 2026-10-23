from __future__ import annotations

from html import escape
from typing import Mapping
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.domain.clue_correction import CLUE_CORRECTION, MAX_CLUE_CORRECTION_TEXT, clue_correction_audience
from coc_runner.domain.models import ActorType, SessionState, SessionStatus, VisibilityScope


def clue_correction_href(session_id: str, clue_id: str) -> str:
    return f'/app/sessions/{quote(session_id, safe="")}/keeper/clues/{quote(clue_id, safe="")}/correction'


def render_clue_correction(
    session: SessionState, clue_id: str, *, saved_event: str = "", working_copy: Mapping[str, str] | None = None,
) -> str:
    matches = [clue for clue in session.scenario.clues if clue.clue_id == clue_id]
    if len(matches) != 1:
        raise LookupError("此线索不在当前案件中或身份不唯一；请返回主持台重新选择。")
    clue = matches[0]
    scope, audience = clue_correction_audience(clue, [p.actor_id for p in session.participants])
    names = {p.actor_id: p.display_name for p in session.participants}
    recipients = ("全桌公开" if scope == VisibilityScope.PUBLIC else "仅 Keeper（线索尚未交付调查员）"
                  if scope == VisibilityScope.KP_ONLY else "Keeper 与原知情者：" + "、".join(names[a] for a in audience))
    events = [event for event in session.timeline if event.is_authoritative and not event.hallucination_flag
              and event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
              and event.structured_payload.get("type") == CLUE_CORRECTION
              and event.structured_payload.get("clue_id") == clue_id]
    saved = '<p role="status">更正已保存。刷新不会重复提交；旧历史仍保留。</p>' if any(e.event_id == saved_event for e in events) else ''
    rows: list[str] = []
    for event in reversed(events):
        proofs = [entry for entry in session.audit_log if entry.actor_id == session.keeper_id and entry.subject_id == clue_id
                  and entry.details.get('control_type') == CLUE_CORRECTION and entry.details.get('event_id') == event.event_id]
        audit = (f'<details><summary>校对原文与原因（仅 Keeper）</summary><p>更正前：{escape(str(proofs[0].details.get("previous_text") or ""))}</p>'
                 f'<p>原因：{escape(str(proofs[0].details.get("reason") or ""))}</p></details>') if len(proofs) == 1 else ''
        rows.append(f'<li><p>{escape(event.created_at.isoformat())}</p><p>{escape(event.text)}</p>{audit}</li>')
    history = ''.join(rows)
    form = '<p>本局已结束，只能回顾，不能再更正正文。</p>'
    if session.status != SessionStatus.COMPLETED:
        copy = working_copy or {}
        form = f'''<form class="form-stack" method="post" action="{escape(clue_correction_href(session.session_id, clue_id), quote=True)}">
          <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{session.state_version}" />
          <label>更正后的完整正文<textarea name="text" rows="8" maxlength="{MAX_CLUE_CORRECTION_TEXT}" required>{escape(copy.get('text', clue.text))}</textarea></label>
          <p class="helper">最多 {MAX_CLUE_CORRECTION_TEXT:,} 字，保留段落与换行。不会自动截断正文。</p>
          <label>更正原因（仅 Keeper 保存）<textarea name="reason" rows="3" maxlength="400" required>{escape(copy.get('reason', ''))}</textarea></label>
          <label class="checkbox-line"><input type="checkbox" name="correction_confirmed" value="true" required /><span>我已核对完整正文和原知情范围，确认更正当前线索，不改写旧历史</span></label>
          <button class="button-button" type="submit">确认更正线索正文</button></form>'''
    return f'''<section class="hero"><p>Keeper 人工校对</p><h1>更正线索正文</h1>
      <p>用于纠正误读、笔误或主持人明确修订的信息。人物证言和旧历史不会被自动改写，线索归属与公开范围不变。</p>
      <a class="button-link secondary" href="/app/sessions/{quote(session.session_id, safe='')}/keeper#keeper-clue-reveal-control">返回主持台</a></section>
      <section class="surface" id="clue-correction-editor"><h2>{escape(clue.title)}</h2>{saved}
      <h3>当前存档正文</h3><p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(clue.text)}</p>
      <p><strong>更正通知：</strong>{escape(recipients)}</p>
      <p>不会重新发放线索，不改变核心线索、替代路径或模组触发规则，不结算其他玩家声明，也不推进时间、掷骰或修改人物卡。</p>
      {'<p role="alert">本次文本尚未保存；下方保留你的输入。请对照上方最新存档，重新核对并明确确认。</p>' if working_copy else ''}
      {form}</section><section class="surface"><h2>已保存的更正</h2><ol>{history}</ol>
      {'' if events else '<p>当前没有更正记录。</p>'}</section>'''


async def read_clue_correction_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用线索更正表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 128 * 1024:
            raise ValueError("更正表单过长，尚未保存。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=5)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("更正表单编码或字段数量无效。") from exc
    limits = {"operator_id": 80, "expected_state_version": 12, "text": MAX_CLUE_CORRECTION_TEXT, "reason": 400, "correction_confirmed": 5}
    if len({key for key, _ in pairs}) != len(pairs) or any(key not in limits or len(value) > limits[key] for key, value in pairs):
        raise ValueError("表单含重复、额外字段或过长内容，尚未保存。")
    form = dict(pairs)
    if form.get("correction_confirmed") != "true":
        raise ValueError("请明确确认更正正文和原知情范围。")
    keeper_prompt_version(form)
    return form
