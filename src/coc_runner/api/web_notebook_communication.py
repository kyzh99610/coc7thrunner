from __future__ import annotations

from html import escape
from typing import Any, Literal
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.domain.investigator_notebook import InvestigatorNotebookEntry
from coc_runner.domain.notebook_communication import NotebookShareRecord, SharedNotebookExcerpt

STATUS_LABELS = {"pending": "等待 Keeper 审阅", "approved": "已交付最终摘要", "rejected": "未批准", "cancelled": "本人已撤回"}


async def read_notebook_share_form(request: Request, mode: Literal["request", "decision", "withdraw"]) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用笔记交流表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 32 * 1024:
            raise ValueError("交流表单过长，尚未保存。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=14)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("交流表单编码或字段数量无效。") from exc
    limits = {"expected_state_version": 12}
    limits |= {
        "request": {"source_revision": 2, "title": 80, "text": 600, "share_confirmed": 5},
        "decision": {"operator_id": 80, "decision": 7, "title": 80, "text": 600, "reason": 400, "decision_confirmed": 5},
        "withdraw": {"withdrawal_confirmed": 5},
    }[mode]
    if len(set(key for key, _ in pairs)) != len(pairs):
        raise ValueError("交流表单字段重复，请刷新后重新核对。")
    for key, value in pairs:
        target = mode == "request" and key.startswith("share_target__") and 0 < len(key.removeprefix("share_target__")) <= 80
        if (key not in limits and not target) or len(value) > (5 if target else limits.get(key, 0)):
            raise ValueError("交流表单含不支持的字段或过长内容。")
        if (target or key.endswith("_confirmed")) and value != "true":
            raise ValueError("请明确核对交流对象和确认项。")
    return dict(pairs)


def share_version(form: dict[str, str], key: str = "expected_state_version") -> int:
    value = form.get(key, "")
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 10**12:
        raise ValueError("交流页面版本缺失或无效，请刷新并重新核对；不会自动重试。")
    return int(value)


def _hidden(version: int) -> str:
    return f'<input type="hidden" name="expected_state_version" value="{version}" />'


def _text(content: Any) -> str:
    return f'<h4>{escape(content.title)}</h4><blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(content.text)}</blockquote>'


def notebook_share_form(session_id: str, actor_id: str, view: dict[str, Any], entry: InvestigatorNotebookEntry) -> str:
    if view.get("session_status") != "active" or not view.get("notebook_share_targets"):
        return '<p class="helper">交流需本场进行中，且有同地点、在场的队友。</p>'
    participants = {item["actor_id"]: item for item in view["participants"]}
    targets = "".join(
        f'<label><input type="checkbox" name="share_target__{escape(actor, quote=True)}" value="true" />'
        f'{escape(participants[actor]["display_name"])}{("（AI 测试角色）" if participants[actor]["kind"] == "ai" else "")}</label>'
        for actor in view["notebook_share_targets"]
    )
    path = f'/app/sessions/{quote(session_id, safe="")}/investigator/{quote(actor_id, safe="")}/notebook-shares/{quote(entry.note_id, safe="")}'
    # Never prefill an excerpt from the private source or carry consent across failed submissions.
    return f'''<details><summary>申请向同地点队友交流摘要</summary>
      <p>只交流你在下方另写的摘要，不分享整本笔记。Keeper 可删改后交付；这仍是个人意见，不是已证实事实。</p>
      <form class="form-stack notebook-share-form" method="post" action="{escape(path, quote=True)}">
      {_hidden(view["state_version"])}<input type="hidden" name="source_revision" value="{len(entry.revisions)}" />
      <label>交流摘要标题<input name="title" aria-label="交流摘要标题" maxlength="80" required /></label>
      <label>可交流摘要<textarea name="text" aria-label="可交流摘要" rows="3" maxlength="600" required></textarea></label>
      <fieldset><legend>选择在场队友</legend>{targets}</fieldset>
      <label><input type="checkbox" name="share_confirmed" value="true" required />我确认只申请向所选队友交流这段摘要</label>
      <button type="submit" class="button-button secondary">申请交流（等待 Keeper）</button></form></details>'''


def render_notebook_communications(session_id: str, view: dict[str, Any]) -> str:
    version = view["state_version"]
    actor_id = view.get("viewer_id", "")
    receipts = [SharedNotebookExcerpt.model_validate(item) for item in view.get("visible_notebook_communications", [])]
    received = []
    for item in reversed(receipts):
        provenance = "本场" if item.source_session_id == session_id else "前场保留"
        received.append(f'<article class="list-card" data-communication-id="{escape(item.share_id, quote=True)}">'
            f'<p class="eyebrow">{escape(item.source_actor_name)} · {provenance} · 个人意见，未经证实</p>{_text(item)}'
            '<p class="helper">你可以自行据此追问或提出行动；摘要不会自动授予线索或替你行动。</p></article>')
    records = [NotebookShareRecord.model_validate(item) for item in view.get("visible_notebook_shares", [])]
    requests = []
    names = {item["actor_id"]: item["display_name"] for item in view.get("participants", [])}
    for record in reversed(records):
        targets = "、".join(names.get(target, target) for target in record.target_actor_ids)
        withdrawal = ""
        if record.status == "pending" and view.get("session_status") in {"active", "paused"}:
            path = f'/app/sessions/{quote(session_id, safe="")}/investigator/{quote(actor_id, safe="")}/notebook-shares/{quote(record.share_id, safe="")}/withdraw'
            withdrawal = f'''<form method="post" action="{escape(path, quote=True)}">{_hidden(version)}
              <label><input type="checkbox" name="withdrawal_confirmed" value="true" required />确认撤回，所选队友将不会收到此申请</label>
              <button type="submit" class="button-button secondary">撤回待审交流</button></form>'''
        requests.append(f'<article class="list-card" data-share-id="{escape(record.share_id, quote=True)}">'
            f'<h4>{STATUS_LABELS[record.status]} · 给{escape(targets)}</h4>{_text(record)}'
            + (_text(record.final) if record.final else "")
            + (f'<p>Keeper 原因：{escape(record.reason)}</p>' if record.reason else "") + withdrawal + '</article>')

    def history(cards: list[str]) -> str:
        return "".join(cards[:8]) + (f'<details><summary>查看更早记录（{len(cards)-8}）</summary>{"".join(cards[8:])}</details>' if len(cards) > 8 else "")

    return ('<section id="investigator-notebook-communications" class="surface"><h2>队友交流的调查想法</h2>'
        + (history(received) or '<p class="empty">尚未收到经过 Keeper 审阅的笔记摘要。</p>')
        + ('<details><summary>我的交流申请</summary>' + history(requests) + '</details>' if requests else '') + '</section>')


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
              <label>最终摘要标题<input name="title" aria-label="最终摘要标题" maxlength="80" required value="{escape(record.title, quote=True)}" /></label>
              <label>最终交流文本<textarea name="text" aria-label="最终交流文本" rows="4" maxlength="600" required>{escape(record.text)}</textarea></label>
              <label><input type="checkbox" name="decision_confirmed" value="true" required />确认只向所选队友交付以上最终文本，不公开私人原文</label>
              <button type="submit" class="button-button">批准交流最终摘要</button></form>
              <details><summary>不批准这次交流</summary><form class="form-stack" method="post" action="{escape(path, quote=True)}">{hidden}
              <input type="hidden" name="decision" value="reject" />
              <label>不批准原因<textarea name="reason" aria-label="不批准原因" maxlength="400" required></textarea></label>
              <label><input type="checkbox" name="decision_confirmed" value="true" required />确认不交付此申请</label>
              <button type="submit" class="button-button secondary">不批准交流</button></form></details>'''
        cards.append(f'<article class="list-card" data-share-id="{escape(record.share_id, quote=True)}">'
            f'<h4>{escape(names[record.actor_id])} → {escape(targets)}</h4><p>申请交流的摘要：</p>{_text(record)}'
            f'<details><summary>核对申请时的私人来源（第 {record.source_revision} 版，仅 Keeper 与本人可见）</summary>{_text(record.source_snapshot)}</details>'
            + ('<p class="helper">原笔记已有更新；本次申请仍引用旧版本，不会自动公开新修订。</p>' if newer else '') + forms + '</article>')
    return ('<article id="keeper-notebook-shares" class="list-card"><h3>审阅调查员笔记交流</h3>'
        '<p>只批准真实发生的交流，不核实猜想。最终摘要仍标为个人意见；原笔记不发送给队友。</p>'
        + ("".join(cards) or '<p>没有待审笔记交流。</p>') + '</article>')
