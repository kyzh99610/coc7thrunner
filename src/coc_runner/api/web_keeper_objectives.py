from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.domain.models import KeeperObjectiveControlRequest, KeeperObjectiveCreateRequest


FORM_LIMITS = {"operator_id": 80, "expected_state_version": 12, "reason": 300, "objective_confirmed": 5}
REGISTRATION_LIMITS = {
    "operator_id": 80, "expected_state_version": 12, "reason": 300,
    "target_scene_id": 160, "objective_text": 400, "registration_confirmed": 5,
}


async def read_objective_form(request: Request, *, registration: bool = False) -> dict[str, str]:
    limits = REGISTRATION_LIMITS if registration else FORM_LIMITS
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=8)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if (len({key for key, _ in pairs}) != len(pairs)
            or any(key not in limits or len(value) > limits[key] for key, value in pairs)):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


def objective_request(values: Mapping[str, str]) -> KeeperObjectiveControlRequest:
    version = values.get("expected_state_version", "")
    if not version.isascii() or not version.isdecimal():
        raise ValueError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
    return KeeperObjectiveControlRequest(
        operator_id=values.get("operator_id", ""), expected_state_version=int(version),
        reason=values.get("reason", ""), objective_confirmed=values.get("objective_confirmed") == "true",
    )


def objective_creation_request(values: Mapping[str, str]) -> KeeperObjectiveCreateRequest:
    version = values.get("expected_state_version", "")
    if not version.isascii() or not version.isdecimal():
        raise ValueError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
    return KeeperObjectiveCreateRequest(
        operator_id=values.get("operator_id", ""), expected_state_version=int(version),
        target_scene_id=values.get("target_scene_id", ""), objective_text=values.get("objective_text", ""),
        reason=values.get("reason", ""), registration_confirmed=values.get("registration_confirmed") == "true",
    )


def _registration_form(snapshot: Mapping[str, Any], values: Mapping[str, str]) -> str:
    scenes = (snapshot.get("scenario") or {}).get("scenes") or []
    values = values if values.get("operation") == "register" else {}
    if snapshot.get("status") not in {"active", "paused"} or not scenes:
        if values.get("objective_text", "").strip() or values.get("reason", "").strip():
            return (f'<section class="list-card" id="keeper-objective-unsent-registration"><h4>没有保存的目标</h4>'
                    '<p>现在不能加目标。</p>'
                    f'<label>原来的目标<textarea readonly>{escape(values.get("objective_text", ""))}</textarea></label>'
                    f'<label>原依据（只读，只有主持人看得到）<textarea readonly>{escape(values.get("reason", ""))}</textarea></label></section>')
        return ""
    selected = values.get("target_scene_id", str((snapshot.get("current_scene") or {}).get("scene_id", "")))
    options = "".join(
        f'<option value="{escape(str(scene["scene_id"]), quote=True)}"'
        f'{" selected" if scene["scene_id"] == selected else ""}>{escape(str(scene["title"]))}</option>'
        for scene in scenes
    )
    return f"""<details id="keeper-objective-registration"{' open' if values else ''}>
      <summary>加一个目标</summary>
      <p class="helper">玩家想出了新方向时记在这里，只有你看得到。</p>
      <form class="form-stack" method="post" action="/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper/objectives">
        <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
        <label>在哪个地点<select name="target_scene_id" required>{options}</select></label>
        <label>目标<textarea name="objective_text" rows="3" maxlength="400" required>{escape(values.get('objective_text', ''))}</textarea></label>
        <label>为什么加（只给主持人）<textarea name="reason" rows="2" minlength="5" maxlength="300" required>{escape(values.get('reason', ''))}</textarea></label>
        <input type="hidden" name="registration_confirmed" value="true" />
        <button class="button-button secondary" type="submit">加入</button>
      </form></details>"""


def render_keeper_objectives(
    snapshot: Mapping[str, Any], *, values: Mapping[str, str] | None = None,
) -> str:
    objectives = (snapshot.get("progress_state") or {}).get("active_scene_objectives") or []
    values = values or {}
    registration = _registration_form(snapshot, values)
    if not objectives and not registration and not values.get("reason", "").strip():
        return ""
    scenes = {scene["scene_id"]: scene["title"] for scene in (snapshot.get("scenario") or {}).get("scenes") or []}
    enabled = snapshot.get("status") in {"active", "paused"}
    matching_intent = any(
        objective["objective_id"] == values.get("objective_id")
        and ("reopen" if objective.get("resolved") else "complete") == values.get("operation")
        for objective in objectives
    )
    unsent = ""
    if values.get("operation") != "register" and values.get("reason", "").strip() and not (enabled and matching_intent):
        operation = {"complete": "确认目标完成", "reopen": "重新打开目标"}.get(values.get("operation", ""), "没有这个操作")
        unsent = (f'<section class="list-card" id="keeper-objective-unsent-reason"><h4>没有保存的依据</h4>'
                  f'<p>原操作：{escape(operation)}。目标刚刚变了，这次没有保存。</p>'
                  f'<label>原依据（只读，只有主持人看得到）<textarea rows="3" readonly>{escape(values["reason"])}</textarea></label>'
                  '<p class="helper">写的字还在这一页。请看看现在的目标再提交。</p></section>')
    pending: list[str] = []
    completed: list[str] = []
    for objective in objectives:
        resolved = bool(objective.get("resolved"))
        operation = "reopen" if resolved else "complete"
        objective_id = str(objective["objective_id"])
        label = "重新打开目标" if resolved else "确认目标完成"
        confirmation = "重新打开" if resolved else "完成"
        reason = values.get("reason", "") if enabled and (values.get("objective_id"), values.get("operation")) == (objective_id, operation) else ""
        card = f"""<article class="list-card" data-objective-id="{escape(objective_id, quote=True)}">
          <div class="list-head"><h4>{escape(str(objective['text']))}</h4><span class="tag">{'已完成' if resolved else '等你看'}</span></div>
          <p class="helper">地点：{escape(str(scenes.get(objective.get('scene_id'), '正在查')))}</p>
          <form class="form-stack" method="post" action="/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper/objectives/{quote(objective_id, safe='')}/{operation}">
            <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
            <fieldset{' disabled' if not enabled else ''}>
              <label>依据（只有主持人看得到）<textarea name="reason" rows="2" minlength="5" maxlength="300" required>{escape(reason)}</textarea></label>
              <input type="hidden" name="objective_confirmed" value="true" />
              <button class="button-button secondary" type="submit">{label}</button>
            </fieldset>
          </form></article>"""
        (completed if resolved else pending).append(card)
    expanded = values.get("operation") == "reopen" or any(
        objective.get("resolved") and objective["objective_id"] == values.get("objective_id") for objective in objectives
    )
    completed_html = (f'<details{" open" if expanded else ""}><summary>已完成的目标（{len(completed)}）</summary>'
                      f'<div class="form-stack">{"".join(completed)}</div></details>') if completed else ""
    availability = "" if enabled else '<p class="helper">开场之后、结束之前才能改目标。</p>'
    return (f'<article class="list-card" id="keeper-objectives">'
            f'<p>等你看 {len(pending)} 项 · 已完成 {len(completed)} 项</p>'
            '<p class="helper">找到线索不一定就算完成目标，由你判断。</p>'
            + unsent + availability + registration + '<div class="form-stack">' + ''.join(pending) + '</div>' + completed_html + '</article>')
