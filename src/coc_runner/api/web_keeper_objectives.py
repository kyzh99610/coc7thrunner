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
        raise ValueError("请使用主持台中的调查目标表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise ValueError("目标依据过长，未提交任何变更。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=8)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("目标表单编码或字段数量无效，未提交任何变更。") from exc
    if (len({key for key, _ in pairs}) != len(pairs)
            or any(key not in limits or len(value) > limits[key] for key, value in pairs)):
        raise ValueError("目标表单含重复、不支持或过长字段，未提交任何变更。")
    return dict(pairs)


def objective_request(values: Mapping[str, str]) -> KeeperObjectiveControlRequest:
    version = values.get("expected_state_version", "")
    if not version.isascii() or not version.isdecimal():
        raise ValueError("请刷新主持台并核对当前版本；没有变更调查目标。")
    return KeeperObjectiveControlRequest(
        operator_id=values.get("operator_id", ""), expected_state_version=int(version),
        reason=values.get("reason", ""), objective_confirmed=values.get("objective_confirmed") == "true",
    )


def objective_creation_request(values: Mapping[str, str]) -> KeeperObjectiveCreateRequest:
    version = values.get("expected_state_version", "")
    if not version.isascii() or not version.isdecimal():
        raise ValueError("请刷新主持台并核对当前版本；没有登记目标。")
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
            return (f'<section class="list-card" id="keeper-objective-unsent-registration"><h4>未提交的临场调查目标</h4>'
                    '<p>本局当前不能登记目标；文字仅在当前返回页保留，不写入存档。</p>'
                    f'<label>原目标（只读）<textarea readonly>{escape(values.get("objective_text", ""))}</textarea></label>'
                    f'<label>原依据（只读，仅 Keeper 可见）<textarea readonly>{escape(values.get("reason", ""))}</textarea></label></section>')
        return ""
    selected = values.get("target_scene_id", str((snapshot.get("current_scene") or {}).get("scene_id", "")))
    options = "".join(
        f'<option value="{escape(str(scene["scene_id"]), quote=True)}"'
        f'{" selected" if scene["scene_id"] == selected else ""}>{escape(str(scene["title"]))}</option>'
        for scene in scenes
    )
    return f"""<details id="keeper-objective-registration"{' open' if values else ''}>
      <summary>登记临场调查目标（仅 Keeper）</summary>
      <p class="helper">记录玩家新提出的调查方向，不预设答案。登记不会公开目标或地点，不会完成玩家行动、推进节点、消耗时间或发放线索。</p>
      <form class="form-stack" method="post" action="/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper/objectives">
        <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
        <label>目标所属地点<select name="target_scene_id" required>{options}</select></label>
        <label>临场调查目标<textarea name="objective_text" rows="3" maxlength="400" required>{escape(values.get('objective_text', ''))}</textarea></label>
        <label>登记依据（仅 Keeper 可见）<textarea name="reason" rows="2" minlength="5" maxlength="300" required>{escape(values.get('reason', ''))}</textarea></label>
        <label class="checkbox-row"><input type="checkbox" name="registration_confirmed" value="true" required />我确认只登记此调查目标，不替玩家行动或认定调查结论</label>
        <button class="button-button secondary" type="submit">登记临场调查目标</button>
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
        operation = {"complete": "确认目标完成", "reopen": "重新打开目标"}.get(values.get("operation", ""), "未识别的目标操作")
        unsent = (f'<section class="list-card" id="keeper-objective-unsent-reason"><h4>未提交的目标依据</h4>'
                  f'<p>原操作：{escape(operation)}。当前目标状态或可操作范围已经变化；原提交没有执行。</p>'
                  f'<label>原依据（只读，仅 Keeper 可见）<textarea rows="3" readonly>{escape(values["reason"])}</textarea></label>'
                  '<p class="helper">文字只在当前返回页保留；刷新或离开会丢弃，不写入存档，不自动填入相反操作。'
                  '请先核对当前目标，再决定是否填写新的依据并重新确认。</p></section>')
    pending: list[str] = []
    completed: list[str] = []
    for objective in objectives:
        resolved = bool(objective.get("resolved"))
        operation = "reopen" if resolved else "complete"
        objective_id = str(objective["objective_id"])
        label = "重新打开目标" if resolved else "确认目标完成"
        confirmation = "重新打开此目标" if resolved else "标记此目标完成"
        reason = values.get("reason", "") if enabled and (values.get("objective_id"), values.get("operation")) == (objective_id, operation) else ""
        card = f"""<article class="list-card" data-objective-id="{escape(objective_id, quote=True)}">
          <div class="list-head"><h4>{escape(str(objective['text']))}</h4><span class="tag">{'已完成' if resolved else '待核对'}</span></div>
          <p class="helper">地点：{escape(str(scenes.get(objective.get('scene_id'), '当前调查')))}</p>
          <form class="form-stack" method="post" action="/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper/objectives/{quote(objective_id, safe='')}/{operation}">
            <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
            <fieldset{' disabled' if not enabled else ''}>
              <label>目标依据（仅 Keeper 可见）<textarea name="reason" rows="2" minlength="5" maxlength="300" required>{escape(reason)}</textarea></label>
              <label class="checkbox-row"><input type="checkbox" name="objective_confirmed" value="true" required />我已核对实际调查经过，确认{confirmation}</label>
              <button class="button-button secondary" type="submit">{label}</button>
            </fieldset>
          </form></article>"""
        (completed if resolved else pending).append(card)
    expanded = values.get("operation") == "reopen" or any(
        objective.get("resolved") and objective["objective_id"] == values.get("objective_id") for objective in objectives
    )
    completed_html = (f'<details{" open" if expanded else ""}><summary>已完成的目标（{len(completed)}）</summary>'
                      f'<div class="form-stack">{"".join(completed)}</div></details>') if completed else ""
    availability = "" if enabled else '<p class="helper">本局未开始或已经结束，目标仅供查看；不会修改旧案或已创建的后续场次。</p>'
    return (f'<article class="list-card" id="keeper-objectives"><h3>调查目标与进度</h3>'
            f'<p>待核对 {len(pending)} 项 · 已完成 {len(completed)} 项</p>'
            '<p class="helper">发现线索不等于已完成调查目标。请根据实际经过逐项核对。'
            '这里不公开线索、不替玩家完成行动，也不撤销已发生的剧情后果；依据只向 Keeper 显示。</p>'
            + unsent + availability + registration + '<div class="form-stack">' + ''.join(pending) + '</div>' + completed_html + '</article>')
