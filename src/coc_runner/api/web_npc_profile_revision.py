from __future__ import annotations

from html import escape
from typing import Mapping
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.web_scenario_npc_profile import (
    npc_profile_form_values, parse_npc_profile_fields, render_npc_profile_editor,
)
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_profile_revision import (
    NPC_PROFILE_REVISION, KeeperNpcProfileRequest, profile_revision_blocker,
)
from coc_runner.domain.scenario_workcopy import NPC_COMBAT_FIELDS, NPC_COMBAT_LIMITS


LIMITS = {"operator_id": 80, "expected_state_version": 12, "reason": 300,
          "initial_hit_points": 12,
          "profile_confirmed": 5, "resources_confirmed": 5,
          **{f"npc_1_{field}": limit for field, limit in NPC_COMBAT_LIMITS.items()}}


def npc_profile_href(session_id: str, npc_id: str) -> str:
    return f"/app/sessions/{quote(session_id, safe='')}/keeper/npcs/{quote(npc_id, safe='')}/combat-profile"


async def read_profile_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 32 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=48)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if (len({key for key, _ in pairs}) != len(pairs)
            or any(key not in LIMITS or len(value) > LIMITS[key] for key, value in pairs)):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


def profile_request(values: Mapping[str, str]) -> KeeperNpcProfileRequest:
    profile = parse_npc_profile_fields({key: values.get(f"npc_1_{key}", "").strip()
                                        for key in NPC_COMBAT_FIELDS}, 1, alone=True)
    if profile is None:
        raise ValueError("请填好战斗资料。已有的资料不能删掉。")
    return KeeperNpcProfileRequest(
        operator_id=values.get("operator_id", ""),
        expected_state_version=int(values.get("expected_state_version") or 0),
        combat_profile=profile, reason=values.get("reason", "").strip() or "主持人调整了战斗资料",
        initial_hit_points=int(values["initial_hit_points"]) if values.get("initial_hit_points", "").strip() else None,
        profile_confirmed=values.get("profile_confirmed") == "true",
        resources_confirmed=values.get("resources_confirmed") == "true",
    )


def render_keeper_npc_profile(
    session: SessionState, npc_id: str, *, values: Mapping[str, str] | None = None,
    receipt_event_id: str | None = None,
) -> str:
    npc = next((item for item in session.scenario.npcs if item.npc_id == npc_id), None)
    if npc is None:
        raise LookupError("没有找到这个人物。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    title = f"{npc.name} · 战斗资料"
    back = f"/app/sessions/{quote(session.session_id, safe='')}/keeper#keeper-tools-npcs"
    fields = {f"npc_1_{key}": value for key, value in npc_profile_form_values(npc.combat_profile).items()}
    if values is not None:
        fields.update({key: value for key, value in values.items() if key.startswith("npc_1_") and key in LIMITS})
    receipt = ""
    if receipt_event_id is not None:
        event = next((item for item in session.timeline if item.event_id == receipt_event_id), None)
        payload = event.structured_payload if event else {}
        audit = next((item for item in session.audit_log
                      if item.action == "keeper_live_control" and item.subject_id == npc_id
                      and item.details.get("control_type") == NPC_PROFILE_REVISION
                      and item.details.get("event_id") == receipt_event_id), None)
        if (event and event.is_authoritative and event.actor_type == "keeper"
                and event.visibility_scope == "kp_only" and payload.get("control_type") == NPC_PROFILE_REVISION
                and payload.get("npc_id") == npc_id and audit is not None and audit.actor_id == event.actor_id):
            before, after = payload.get("runtime_before") or {}, payload.get("runtime_after") or {}
            receipt = (f'<section class="feedback-panel" id="npc-profile-receipt"><h2>人物资料已保存</h2>'
                       '<p>下方表单显示最新资料。</p>'
                       f'<p>生命：{escape(str(before.get("current_hit_points", "没有记录")))} → '
                       f'{escape(str(after.get("current_hit_points", "没有记录")))}</p>'
                       f'<p>主持人依据：{escape(str(payload.get("reason") or ""))}</p></section>')
        else:
            receipt = '<p class="notice">这条记录已经不在了，以现在的状态为准。</p>'
    blocker = profile_revision_blocker(session)
    if runtime is None:
        blocker = "这个人物的状态不见了，请检查存档。"
    resources = (f'<p>现在的生命：{runtime.current_hit_points if runtime.current_hit_points is not None else "没有记录"} / {runtime.max_hit_points if runtime.max_hit_points is not None else "没有记录"}；'
                 f'装填 / 备用：{runtime.firearm_loaded_ammo if runtime.firearm_loaded_ammo is not None else "没有记录"} / '
                 f'{runtime.firearm_reserve_ammo if runtime.firearm_reserve_ammo is not None else "没有记录"}。这是现在的情况，保存不会补满。</p>') if runtime else ''
    form = f'<p class="notice">{escape(blocker)}</p>' if blocker else f'''
      <form class="form-stack" method="post" action="{escape(npc_profile_href(session.session_id, npc_id), quote=True)}">
        <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(values.get('expected_state_version', session.state_version) if values is not None else session.state_version), quote=True)}" />
        {render_npc_profile_editor(fields, 1, revision=True)}
        {('<label>现在的生命（可以不写）<input type="number" name="initial_hit_points" min="0" max="999" value="'
          + escape(values.get('initial_hit_points', '') if values else '', quote=True)
          + '" /></label><p class="helper">不填就按满生命算。</p>') if npc.combat_profile is None else ''}
        <label>为什么改（可以不写）<input name="reason" maxlength="300" value="{escape(values.get('reason', '') if values else '', quote=True)}" /></label>
        <input type="hidden" name="profile_confirmed" value="true" />
        <input type="hidden" name="resources_confirmed" value="true" />
        <button type="submit" class="button-button">保存战斗资料</button>
      </form>'''
    failure = (f'<p class="notice">没有保存，写的字还在。再交一次就行。'
               f'<a href="{escape(npc_profile_href(session.session_id, npc_id), quote=True)}" target="_blank" rel="noopener">'
               '在新页看最新资料</a></p>') if values is not None else ''
    return (f'<section class="surface"><p class="eyebrow">只有主持人看得到 · 原人物资料</p><h1>{escape(title)}</h1>'
            '<p>枪不在这里改。</p>'
            + f'<a class="button-link ghost" href="{escape(back, quote=True)}">← 回到人物</a>'
            + receipt + resources + failure + form + '</section>')
