from __future__ import annotations

from html import escape
from typing import Any, Literal
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.domain.investigator_notebook import InvestigatorNotebookEntry
from coc_runner.domain.notebook_communication import NotebookShareRecord, SharedNotebookExcerpt

STATUS_LABELS = {"pending": "等主持人同意", "approved": "告诉了", "rejected": "主持人没同意", "cancelled": "撤回了"}


async def read_notebook_share_form(request: Request, mode: Literal["request", "decision", "withdraw"]) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 32 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=14)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    limits = {"expected_state_version": 12}
    limits |= {
        "request": {"source_revision": 2, "title": 80, "text": 600, "share_confirmed": 5},
        "decision": {"operator_id": 80, "decision": 7, "title": 80, "text": 600, "reason": 400, "decision_confirmed": 5},
        "withdraw": {"withdrawal_confirmed": 5},
    }[mode]
    if len(set(key for key, _ in pairs)) != len(pairs):
        raise ValueError("这次没有保存。请刷新页面再试。")
    for key, value in pairs:
        target = mode == "request" and key.startswith("share_target__") and 0 < len(key.removeprefix("share_target__")) <= 80
        if (key not in limits and not target) or len(value) > (5 if target else limits.get(key, 0)):
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
        if (target or key.endswith("_confirmed")) and value != "true":
            raise ValueError("请选好给谁看，并勾选确认。")
    return dict(pairs)


def share_version(form: dict[str, str], key: str = "expected_state_version") -> int:
    value = form.get(key, "")
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 10**12:
        raise ValueError("页面过期了，请刷新再试。")
    return int(value)


def _hidden(version: int) -> str:
    return f'<input type="hidden" name="expected_state_version" value="{version}" />'


def _text(content: Any) -> str:
    return f'<h4>{escape(content.title)}</h4><blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(content.text)}</blockquote>'


def notebook_share_form(session_id: str, actor_id: str, view: dict[str, Any], entry: InvestigatorNotebookEntry) -> str:
    if view.get("session_status") != "active" or not view.get("notebook_share_targets"):
        return ''
    participants = {item["actor_id"]: item for item in view["participants"]}
    targets = "".join(
        f'<label><input type="checkbox" name="share_target__{escape(actor, quote=True)}" value="true" />'
        f'{escape(participants[actor]["display_name"])}{("（AI 测试角色）" if participants[actor]["kind"] == "ai" else "")}</label>'
        for actor in view["notebook_share_targets"]
    )
    path = f'/app/sessions/{quote(session_id, safe="")}/investigator/{quote(actor_id, safe="")}/notebook-shares/{quote(entry.note_id, safe="")}'
    # Never prefill an excerpt from the private source or carry consent across failed submissions.
    return f'''<details><summary>告诉队友</summary>
      <p>写下你要告诉他们的话。整条笔记不会给他们看。</p>
      <form class="form-stack notebook-share-form" method="post" action="{escape(path, quote=True)}">
      {_hidden(view["state_version"])}<input type="hidden" name="source_revision" value="{len(entry.revisions)}" />
      <label>标题<input name="title" aria-label="交流摘要标题" maxlength="80" required /></label>
      <label>要说的话<textarea name="text" aria-label="可交流摘要" rows="3" maxlength="600" required></textarea></label>
      <fieldset><legend>告诉谁</legend>{targets}</fieldset>
      <input type="hidden" name="share_confirmed" value="true" />
      <button type="submit" class="button-button secondary">告诉他们（要主持人同意）</button></form></details>'''


def render_notebook_communications(session_id: str, view: dict[str, Any]) -> str:
    version = view["state_version"]
    actor_id = view.get("viewer_id", "")
    receipts = [SharedNotebookExcerpt.model_validate(item) for item in view.get("visible_notebook_communications", [])]
    received = []
    for item in reversed(receipts):
        provenance = "这一场" if item.source_session_id == session_id else "以前"
        received.append(f'<article class="list-card" data-communication-id="{escape(item.share_id, quote=True)}">'
            f'<p class="eyebrow">{escape(item.source_actor_name)} · {provenance}</p>{_text(item)}</article>')
    records = [NotebookShareRecord.model_validate(item) for item in view.get("visible_notebook_shares", [])]
    requests = []
    names = {item["actor_id"]: item["display_name"] for item in view.get("participants", [])}
    for record in reversed(records):
        targets = "、".join(names.get(target, target) for target in record.target_actor_ids)
        withdrawal = ""
        if record.status == "pending" and view.get("session_status") in {"active", "paused"}:
            path = f'/app/sessions/{quote(session_id, safe="")}/investigator/{quote(actor_id, safe="")}/notebook-shares/{quote(record.share_id, safe="")}/withdraw'
            withdrawal = f'''<form method="post" action="{escape(path, quote=True)}">{_hidden(version)}
              <input type="hidden" name="withdrawal_confirmed" value="true" />
              <button type="submit" class="button-button secondary">撤回</button></form>'''
        requests.append(f'<article class="list-card" data-share-id="{escape(record.share_id, quote=True)}">'
            f'<h4>{STATUS_LABELS[record.status]} · {escape(targets)}</h4>{_text(record)}'
            + (_text(record.final) if record.final else "")
            + (f'<p>主持人：{escape(record.reason)}</p>' if record.reason else "") + withdrawal + '</article>')

    def history(cards: list[str]) -> str:
        return "".join(cards[:8]) + (f'<details><summary>更早的 {len(cards)-8} 条</summary>{"".join(cards[8:])}</details>' if len(cards) > 8 else "")

    if not received and not requests:
        return ""
    return ('<section id="investigator-notebook-communications" class="surface"><h2>队友之间说的话</h2>'
        + history(received)
        + ('<details><summary>我说过的</summary>' + history(requests) + '</details>' if requests else '') + '</section>')


def render_keeper_notebook_shares(session_id: str, snapshot: dict[str, Any]) -> str:
    records = [NotebookShareRecord.model_validate(item) for item in snapshot.get("notebook_share_requests", [])]
    if not records:
        return ""
    names = {actor["actor_id"]: actor["display_name"] for actor in snapshot["participants"]}
    notes = {entry["note_id"]: entry for entries in snapshot.get("investigator_notebooks", {}).values() for entry in entries}
    cards = []
    for record in records:
        if record.status != "pending":
            continue
        newer = len(notes[record.source_note_id]["revisions"]) > record.source_revision
        targets = "、".join(names[actor] for actor in record.target_actor_ids)
        path = f'/app/sessions/{quote(session_id, safe="")}/keeper/notebook-shares/{quote(record.share_id, safe="")}/decision'
        forms = ""
        if snapshot["status"] in {"active", "paused"}:
            hidden = _hidden(snapshot["state_version"]) + f'<input type="hidden" name="operator_id" value="{escape(snapshot["keeper_id"], quote=True)}" />'
            forms = f'''<form class="form-stack notebook-share-approval" method="post" action="{escape(path, quote=True)}">{hidden}
              <input type="hidden" name="decision" value="approve" />
              <label>标题<input name="title" aria-label="最终摘要标题" maxlength="80" required value="{escape(record.title, quote=True)}" /></label>
              <label>内容（可以改）<textarea name="text" aria-label="最终交流文本" rows="4" maxlength="600" required>{escape(record.text)}</textarea></label>
              <input type="hidden" name="decision_confirmed" value="true" />
              <button type="submit" class="button-button">告诉他们</button></form>
              <details><summary>不同意</summary><form class="form-stack" method="post" action="{escape(path, quote=True)}">{hidden}
              <input type="hidden" name="decision" value="reject" />
              <label>原因<textarea name="reason" aria-label="不批准原因" maxlength="400" required></textarea></label>
              <input type="hidden" name="decision_confirmed" value="true" />
              <button type="submit" class="button-button secondary">不同意</button></form></details>'''
        cards.append(f'<article class="list-card" data-share-id="{escape(record.share_id, quote=True)}">'
            f'<h4>{escape(names[record.actor_id])} → {escape(targets)}</h4>{_text(record)}'
            f'<details><summary>看原笔记（只有主持人和本人看得到）</summary>{_text(record.source_snapshot)}</details>'
            + ('<p class="helper">原笔记后来又改过。</p>' if newer else '') + forms + '</article>')
    return ('<article id="keeper-notebook-shares" class="list-card"><h3>调查员想互相说的话</h3>'
        + ("".join(cards) or '<p>没有待处理的。</p>') + '</article>')
