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
        raise ValueError("请使用主持人的人物资料表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 32 * 1024:
            raise ValueError("人物资料内容过长，未保存。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=48)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("人物资料编码或字段数量无效，未保存。") from exc
    if (len({key for key, _ in pairs}) != len(pairs)
            or any(key not in LIMITS or len(value) > LIMITS[key] for key, value in pairs)):
        raise ValueError("人物资料含重复、不支持或过长字段，未保存。")
    return dict(pairs)


def profile_request(values: Mapping[str, str]) -> KeeperNpcProfileRequest:
    profile = parse_npc_profile_fields({key: values.get(f"npc_1_{key}", "").strip()
                                        for key in NPC_COMBAT_FIELDS}, 1)
    if profile is None:
        raise ValueError("请填写并启用战斗资料；本页不能删除既有资料。")
    return KeeperNpcProfileRequest(
        operator_id=values.get("operator_id", ""),
        expected_state_version=int(values.get("expected_state_version") or 0),
        combat_profile=profile, reason=values.get("reason", ""),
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
        raise LookupError("本团没有这个 NPC，不会新建同名替身。")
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
                       '<p>这是当时的只读回执，刷新不会再次保存；下方表单显示最新资料。</p>'
                       f'<p>HP：{escape(str(before.get("current_hit_points", "未登记")))} → '
                       f'{escape(str(after.get("current_hit_points", "未登记")))}</p>'
                       f'<p>Keeper 依据：{escape(str(payload.get("reason") or ""))}</p></section>')
        else:
            receipt = '<p class="notice">这条回执已不在本局有效记录中，可能已回滚；没有重新应用资料。</p>'
    blocker = profile_revision_blocker(session)
    if runtime is None:
        blocker = "原人物运行状态缺失，不能猜测初始化；请核对存档。"
    resources = (f'<p>当前已保存 HP：{runtime.current_hit_points if runtime.current_hit_points is not None else "未登记"} / {runtime.max_hit_points if runtime.max_hit_points is not None else "未登记"}；'
                 f'装填 / 备用：{runtime.firearm_loaded_ammo if runtime.firearm_loaded_ammo is not None else "未登记"} / '
                 f'{runtime.firearm_reserve_ammo if runtime.firearm_reserve_ammo is not None else "未登记"}。'
                 '这些是当前资源，不是下方枪械初始配置；保存不会回满、补弹或清除故障。</p>') if runtime else ''
    form = f'<p class="notice">{escape(blocker)}</p>' if blocker else f'''
      <form class="form-stack" method="post" action="{escape(npc_profile_href(session.session_id, npc_id), quote=True)}">
        <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(values.get('expected_state_version', session.state_version) if values is not None else session.state_version), quote=True)}" />
        {render_npc_profile_editor(fields, 1, revision=True)}
        {('<label>首次登记的当前生命值（可选）<input type="number" name="initial_hit_points" min="0" max="99" value="'
          + escape(values.get('initial_hit_points', '') if values else '', quote=True)
          + '" /></label><p>留空表示你确认按体质与体型计算的满 HP；人物已受伤时请填当前值，不能超过上限。已有记录不显示此项，零 HP 不自动代表死亡。</p>') if npc.combat_profile is None else ''}
        <label>本次核对依据（仅 Keeper）<textarea name="reason" minlength="5" maxlength="300" required>{escape(values.get('reason', '') if values else '')}</textarea></label>
        <label class="checkbox-row"><input type="checkbox" name="profile_confirmed" value="true" required />我已核对原人物身份与本次战斗资料</label>
        <label class="checkbox-row"><input type="checkbox" name="resources_confirmed" value="true" required />我确认首次初始化值；已有生命值、弹药、故障与伤势不重置</label>
        <button type="submit" class="button-button">保存原 NPC 战斗资料</button>
      </form>'''
    failure = (f'<p class="notice">修改尚未保存，填写文字保留在本页；确认项必须重新勾选。'
               f'<a href="{escape(npc_profile_href(session.session_id, npc_id), quote=True)}" target="_blank" rel="noopener">'
               '在新页核对最新资料（保留本页文字）</a>。不会自动更新旧版本或再次提交。</p>') if values is not None else ''
    return (f'<section class="surface"><p class="eyebrow">仅 Keeper · 原人物资料</p><h1>{escape(title)}</h1>'
            '<p>为临场冲突补齐或修正资料，不新建同名 NPC，不改变所在地、态度、知情范围或旧记录。'
            '数值由 Keeper 明确填写；不会自动开战、掷骰或调用 AI。枪械换装不在本页进行。</p>'
            '<p class="helper">依据：COC7th核心规则书v1.2.1 第三章与第六章；COC七版规则空白卡.xlsx；house_rules.md §3、§8。</p>'
            + f'<a class="button-link ghost" href="{escape(back, quote=True)}">返回 NPC 与对话</a>'
            + receipt + resources + failure + form + '</section>')
