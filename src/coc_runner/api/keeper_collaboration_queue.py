from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import parse_qsl, quote, urlencode

from fastapi import Request
from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_clue_handouts import render_clue_handout
from coc_runner.api.web_clue_share_scene import SCENE_FIELD_PREFIX, render_clue_remote_contact, render_clue_share_scene_choices
from coc_runner.domain.clue_discovery import CLUE_CONTACT_CHANNEL_LABELS

from coc_runner.domain.models import (
    INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE, KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
)
from coc_runner.domain.npc_conversation import STATUS_LABELS as NPC_STATUS_LABELS
from coc_runner.domain.scene_knowledge import requested_scene_introduction_ids


COLLABORATION_LABELS = {"clue_share": "线索分享", "npc_share": "NPC 证言转述", "notebook_share": "笔记摘要交流"}
DECISION_LABELS = {"pending": "等待人工决定", "approve": "已批准", "approved": "已批准",
                   "reject": "未批准", "rejected": "未批准", "cancelled": "本人已撤回"}


def collaboration_queue_items(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Project existing requests into the Keeper inbox; never create synthetic prompts or decisions."""
    names = {p["actor_id"]: p["display_name"] for p in snapshot.get("participants", [])}
    items: list[dict[str, Any]] = []

    def add(kind: str, identity: str, source: str, targets: list[str], title: str, text: str,
            decision: str, created: str, *, scene: str | None = None, **data: Any) -> None:
        requester = names.get(source, data.get("source_name") or source)
        recipients = "、".join(names.get(actor, actor) for actor in targets)
        items.append({"prompt_id": f"{kind}:{identity}", "collaboration_kind": kind, "collaboration_id": identity,
            "prompt_text": f"{requester} · {title}", "trigger_reason": f"{COLLABORATION_LABELS[kind]} → {recipients}",
            "category": kind, "priority": "medium", "scene_id": scene, "created_at": created,
            "status": "pending" if decision == "pending" else "completed" if decision in {"approve", "approved"} else "dismissed",
            "decision_label": DECISION_LABELS.get(decision, "待核对的旧决定"), "notes": [text, *data.get("search_notes", [])],
            "source_text": text, **data})

    actions = snapshot.get("authoritative_actions") or []
    decisions = {a["structured_action"]["clue_share_request_action_id"]: a for a in actions
        if (a.get("structured_action") or {}).get("type") in {
            KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE, KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE}
        and (a.get("structured_action") or {}).get("clue_share_request_action_id")}
    share_receipts = {
        payload.get("authoritative_action_id"): event.get("event_id")
        for event in snapshot.get("timeline") or []
        if (payload := event.get("structured_payload") or {}).get("type") == KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE
    }
    clues = {c["clue_id"]: c for c in (snapshot.get("scenario") or {}).get("clues", [])}
    for action in actions:
        request = action.get("structured_action") or {}
        if request.get("type") != INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE:
            continue
        decision_action = decisions.get(action["action_id"], {})
        outcome = decision_action.get("structured_action") or {}
        clue = clues.get(request.get("clue_id"), {})
        add("clue_share", action["action_id"], action["actor_id"], request.get("target_actor_ids", []),
            request.get("clue_title") or clue.get("title") or "待核对线索", request.get("share_note") or "没有附加说明。",
            outcome.get("decision") or "pending", action.get("created_at", ""),
            clue_id=request.get("clue_id"), clue_text=clue.get("text", ""), keeper_note=outcome.get("keeper_note") or "",
            source_actor_id=action["actor_id"], target_actor_ids=list(request.get("target_actor_ids") or []),
            requested_scene_ids=requested_scene_introduction_ids(request),
            remote_contact_channel=outcome.get("remote_contact_channel"),
            share_receipt_event_id=share_receipts.get(decision_action.get("action_id")),
            introduced_scene_ids=list(outcome.get("introduced_scene_ids") or []),
            search_notes=[outcome.get("keeper_note") or ""], updated_at=decision_action.get("created_at", ""))
    for record in snapshot.get("npc_conversations") or []:
        for share in record.get("shares", []):
            copy = share["snapshot"]
            add("npc_share", share["share_id"], share["source_actor_id"], share["target_actor_ids"],
                f'{copy["npc_name"]}的说法', copy["text"], share["decision"], share["created_at"],
                scene=record["source_scene_id"], record_id=record["record_id"], snapshot=copy,
                source_name=share["source_actor_name"], updated_at=share.get("decided_at") or "")
    for record in snapshot.get("notebook_share_requests") or []:
        final = record.get("final") or {}
        add("notebook_share", record["share_id"], record["actor_id"], record["target_actor_ids"], record["title"],
            record["text"], record["status"], record["requested_at"], source_snapshot=record["source_snapshot"],
            source_revision=record["source_revision"], excerpt_title=record["title"], final=final, reason=record.get("reason") or "",
            search_notes=[final.get("text", ""), record.get("reason") or ""], updated_at=record.get("decided_at") or "")
    return items


def render_collaboration_detail(session_id: str, snapshot: Mapping[str, Any], item: Mapping[str, Any],
                                query: Mapping[str, Any], *, read_only: bool) -> str:
    kind = item["collaboration_kind"]
    identity = quote(item["collaboration_id"], safe="")
    root = f'/app/sessions/{quote(session_id, safe="")}/keeper'
    endpoint = {"clue_share": f"{root}/clue-share-requests/{identity}/decision",
        "npc_share": f'{root}/npc-conversations/{quote(str(item.get("record_id", "")), safe="")}/shares/{identity}/decision',
        "notebook_share": f"{root}/notebook-shares/{identity}/decision"}[kind]
    action = endpoint + "?" + urlencode({**query, "return_to_queue": "true", "prompt": item["prompt_id"]})
    proof = ""
    explanation = {
        "clue_share": "只交付调查员已知的这条线索，不转移所有权，不发放其他线索。单独交付的附页不随线索转发。",
        "npc_share": "交付申请时的证言副本，不包含未来跟进或 NPC 私密动机；人物说法不等于事实。",
        "notebook_share": "只交付下方最终摘要。原笔记不公开；这仍是个人意见，不会授予线索或替玩家行动。",
    }[kind]
    if kind == "clue_share":
        proof = '<h3>将交付的既有线索</h3>' + _paragraph(item.get("clue_text") or "来源线索不可用，请返回主持台核对。")
        proof += render_clue_handout((snapshot.get("authored_clue_handouts") or {}).get(item.get("clue_id")), keeper_preview=True)
        if contact := CLUE_CONTACT_CHANNEL_LABELS.get(item.get("remote_contact_channel")):
            proof += _paragraph(f"已核实异地交接：{contact[0]}。")
        introductions = [event for event in snapshot.get("timeline") or []
                         if (event.get("structured_payload") or {}).get("type") == "keeper_scene_introduction"
                         and (event.get("structured_payload") or {}).get("scene_id") in item.get("introduced_scene_ids", [])
                         and (event.get("structured_payload") or {}).get("clue_share_request_action_id") == item["collaboration_id"]]
        if introductions:
            proof += '<h3>本次一并介绍的地点（已保存原文）</h3>' + ''.join(_paragraph(event["text"]) for event in introductions)
        if item["status"] == "completed" and (receipt := item.get("share_receipt_event_id")):
            href = root + "?" + urlencode({"demo_result": "clue-share-approved", "receipt_event_id": receipt})
            proof += (f'<p><a class="button-link ghost" href="{escape(href, quote=True)}#keeper-clue-share-receipt">'
                      '查看交接回执与可介绍的地点</a></p>')
    elif kind == "npc_share":
        copy = item["snapshot"]
        proof = '<h3>申请时的证言副本</h3>' + _paragraph(copy["text"])
        proof += _paragraph("申请时的核验状态：" + NPC_STATUS_LABELS.get(copy.get("status"), "未登记"))
        proof += '<ul>' + ''.join(f'<li>{escape(str(note))}</li>' for note in copy.get("follow_up_notes", [])) + '</ul>'
    else:
        source = item["source_snapshot"]
        proof = (f'<details><summary>核对申请时私人来源（第 {item["source_revision"]} 版，仅 Keeper 与本人可见）</summary>'
                 f'<h3>{escape(source["title"])}</h3>{_paragraph(source["text"])}</details>')
        if item.get("final"):
            proof += '<h3>已交付的最终摘要</h3>' + _paragraph(item["final"]["title"]) + _paragraph(item["final"]["text"])
    for key in ["keeper_note", "reason"]:
        if item.get(key): proof += '<p>Keeper 原因 / 备注：</p>' + _paragraph(item[key])
    detail = '<p><strong>' + escape(item["decision_label"]) + '</strong></p><h3>调查员申请</h3>' + _paragraph(item["source_text"]) + proof + '<p class="helper">' + explanation + '</p>'
    allowed = snapshot.get("status") == "active" or kind != "clue_share" and snapshot.get("status") == "paused"
    if item["status"] != "pending" or read_only or not allowed:
        return detail + '<p class="helper">这里只回顾保存的申请与决定；当前不能再次交付。</p>'
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(str(snapshot["keeper_id"]), quote=True)}" />'
              f'<input type="hidden" name="expected_state_version" value="{snapshot["state_version"]}" />')
    fields = ('<label>Keeper 备注（可选）<textarea name="keeper_note" maxlength="300" rows="3"></textarea></label>' if kind == "clue_share" else '')
    if kind == "notebook_share":
        title = item["excerpt_title"]
        fields = (f'<label>最终摘要标题<input name="title" aria-label="最终摘要标题" maxlength="80" required value="{escape(title, quote=True)}" /></label>'
                  f'<label>最终交流文本<textarea name="text" aria-label="最终交流文本" maxlength="600" rows="4" required>{escape(item["source_text"])}</textarea></label>')
    consent = '<label><input type="checkbox" name="decision_confirmed" value="true" required />我已核对接收人和最终交付内容，确认本次决定</label>'
    scenes = ""
    if kind == "clue_share":
        source_actor_id = str(item.get("source_actor_id") or "")
        target_actor_ids = list(item.get("target_actor_ids") or [])
        scenes = render_clue_remote_contact(snapshot, source_actor_id=source_actor_id, target_actor_ids=target_actor_ids)
        scenes += render_clue_share_scene_choices(snapshot, source_actor_id=source_actor_id,
                                                 target_actor_ids=target_actor_ids,
                                                 requested_scene_ids=item.get("requested_scene_ids"))
    approve = f'<form class="form-stack collaboration-approval" method="post" action="{escape(action, quote=True)}">{hidden}{fields}{scenes}{consent}<button class="button-button" type="submit" name="decision" value="approve">批准本次交流</button></form>'
    reason = '<label>不批准原因<textarea name="reason" aria-label="不批准原因" maxlength="400" required></textarea></label>' if kind == "notebook_share" else fields if kind == "clue_share" else ''
    reject = f'<details><summary>不批准这次交流</summary><form class="form-stack collaboration-rejection" method="post" action="{escape(action, quote=True)}">{hidden}{reason}{consent}<button class="button-button secondary" type="submit" name="decision" value="reject">不批准本次交流</button></form></details>'
    if kind == "clue_share" and (source_actor_id, item.get("clue_id")) in snapshot.get("missing_originals", ()):
        approve = "<p>请先找回原件，再批准整份分享。</p>"
    return detail + approve + reject


def _paragraph(text: str) -> str:
    return f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</p>'


async def read_collaboration_queue_form(request: Request, kind: str) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用完整待办中的交流审阅表单。")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 32 * 1024: raise ValueError("交流表单过长，尚未保存。")
    try:
        pairs = parse_qsl(data.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=22 if kind == "clue_share" else 8)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("交流表单编码或字段数量无效。") from exc
    limits = {"operator_id": 80, "expected_state_version": 12, "decision": 7, "decision_confirmed": 5}
    limits |= {"clue_share": {"keeper_note": 300}, "npc_share": {}, "notebook_share": {"title": 80, "text": 600, "reason": 400}}[kind]
    if kind == "clue_share":
        limits["scene_introductions_confirmed"] = 5
        limits.update(remote_contact_channel=12, remote_contact_confirmed=5)
        limits.update({key: 5 for key, _ in pairs if key.startswith(SCENE_FIELD_PREFIX)
                       and 0 < len(key) - len(SCENE_FIELD_PREFIX) <= 120})
    if len({key for key, _ in pairs}) != len(pairs) or any(key not in limits or len(value) > limits[key] for key, value in pairs):
        raise ValueError("交流表单含重复、不支持的字段或过长文本。")
    form = dict(pairs)
    if form.get("decision_confirmed") != "true":
        raise ValueError("请明确核对对象与本次交流决定。")
    keeper_prompt_version(form)
    return form
