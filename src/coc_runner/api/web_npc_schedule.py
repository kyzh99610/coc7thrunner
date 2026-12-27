from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.npc_schedule import NpcScheduleEntry, npc_schedule_is_due_at
from coc_runner.domain.world_time import format_world_time


def _entries(snapshot: dict[str, Any]) -> list[NpcScheduleEntry]:
    return [NpcScheduleEntry.model_validate(item) for item in snapshot.get("npc_schedule") or []]


def _clock(snapshot: dict[str, Any]) -> WorldTimeState:
    return WorldTimeState.model_validate((snapshot.get("canonical_state") or {}).get("world_time_state") or {})


def npc_schedule_due_count(snapshot: dict[str, Any]) -> int:
    clock = _clock(snapshot)
    return sum(npc_schedule_is_due_at(clock, entry) for entry in _entries(snapshot))


def render_npc_schedule_notice(snapshot: dict[str, Any]) -> str:
    count = npc_schedule_due_count(snapshot)
    if not count or snapshot.get("status") not in {"active", "paused"}:
        return ""
    return (f'<aside class="surface" role="status"><strong>{count} 条 NPC 日程已到点，等待 Keeper 核对。</strong>'
            '<p>时钟不会自动移动人物。请在“时间与成长”中逐项执行或取消不适用的安排。</p>'
            '<a class="button-link secondary" href="#keeper-npc-schedule">核对到期 NPC 日程</a></aside>')


def _arrival_conversation(
    choices: list[str] | None, names: Mapping[str, str], working: Mapping[str, str],
) -> str:
    text = escape(working.get("arrival_words", ""))
    if not choices:
        if text:
            return f'<label>已无合适听众，原话未交付<textarea readonly>{text}</textarea></label>'
        return ('<p class="helper">当前不能单独搭话。请核对人物状态、查访以及目的地是否有人在场并认识此人。</p>'
                if choices is not None else '')
    selected = working.get("arrival_listener_id")
    options = ''.join(
        f'<option value="{escape(key)}" {"selected" if selected == key else ""}>{escape(label)}</option>'
        for key, label in names.items() if key in choices
    )
    return (
        f'<details class="arrival-aside" {"open" if text or selected else ""}>'
        '<summary>抵达后单独搭话（可选）</summary><div class="form-stack">'
        '<p class="helper">只有选中的人会收到原话，可自行决定是否回应。</p>'
        '<label>只对谁说<select name="arrival_listener_id">'
        f'<option value="">只移动，不搭话</option>{options}</select></label>'
        f'<label>到场后说的原话<textarea name="arrival_words" maxlength="600" rows="3">{text}</textarea></label>'
        '<label class="checkbox-row"><input type="checkbox" name="arrival_conversation_confirmed" value="true">'
        '我确认只对这名调查员说。</label></div></details>'
    )


def _witness_note(
    kind: str, audience: list[str], names: Mapping[str, str], working: Mapping[str, str],
) -> str:
    label = "出发地目击说明" if kind == "departure" else "目的地目击说明"
    text = working.get(f"{kind}_note", "")
    recipients = "、".join(names[key] for key in audience if key in names)
    if not recipients and not text:
        return f'<p class="helper">{label}：当地没有已认识此人的目击者。</p>'
    return (
        f'<label>{label}（可空）<span class="helper">接收者：{escape(recipients) or "已无目击者，请清空说明"}</span>'
        f'<textarea name="{kind}_note" maxlength="300" rows="2">{escape(text)}</textarea></label>'
    )


def render_keeper_npc_schedule(
    session_id: str, snapshot: dict[str, Any], *, values: Mapping[str, str] | None = None,
    movement_blocker: str | None = None,
) -> str:
    values = values or {}
    clock = _clock(snapshot)
    scenario = snapshot.get("scenario") or {}
    template_count = len(scenario.get("npc_schedule") or [])
    npcs = {npc["npc_id"]: npc for npc in scenario.get("npcs") or []}
    names = {actor["actor_id"]: f'{actor["display_name"]}（{i} 号位）'
             for i, actor in enumerate(snapshot.get("participants") or [], 1)}
    scenes = {scene["scene_id"]: scene["title"] for scene in scenario.get("scenes") or []}
    runtimes = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    prefix = f'/app/sessions/{quote(session_id, safe="")}/keeper'
    editable = snapshot.get("status") in {"active", "paused"}
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
              f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">')

    def origin(npc_id: str) -> str | None:
        runtime = runtimes.get(npc_id) or {}
        return (runtime.get("active_scene_id") or (snapshot.get("current_scene") or {}).get("scene_id")) if runtime.get("present_in_scene") else None

    def location(scene_id: str | None) -> str:
        return str(scenes.get(scene_id, "未安置在场景"))

    def control(name: str, label: str, *, default: str = "", limit: int = 120, large: bool = False) -> str:
        value = escape(values.get(name, default), quote=True)
        element = (f'<textarea name="{name}" maxlength="{limit}" rows="3" required>{value}</textarea>' if large else
                   f'<input name="{name}" value="{value}" maxlength="{limit}" required>')
        return f'<label>{label}{element}</label>'

    def options(choices: dict[str, str], selected: str) -> str:
        return ''.join(f'<option value="{escape(key, quote=True)}" {"selected" if key == selected else ""}>{escape(label)}</option>'
                       for key, label in choices.items())

    rows = []
    entries = sorted(_entries(snapshot), key=lambda entry: (entry.game_day, entry.minute_of_day, entry.created_at))
    for entry in entries:
        due = npc_schedule_is_due_at(clock, entry)
        label = "到点待核对" if due else {"pending": "尚未到点", "executed": "已执行", "cancelled": "已取消"}[entry.status]
        npc_name = str((npcs.get(entry.npc_id) or {}).get("name") or "原登记人物")
        summary = (f'{format_world_time(game_day=entry.game_day, minute_of_day=entry.minute_of_day)} · {entry.title} · {label}')
        body = (f'<p>{escape(npc_name)}：{escape(location(entry.expected_origin_scene_id))} → {escape(location(entry.target_scene_id))}</p>'
                f'<p>仅 Keeper：{escape(entry.keeper_note)}</p>')
        working = values if values.get("execute_schedule_id") == entry.schedule_id else {}
        executable = False
        if entry.status == "pending" and editable:
            mismatch = origin(entry.npc_id) != entry.expected_origin_scene_id
            older = any(old.status == "pending" and old.npc_id == entry.npc_id and old.schedule_id != entry.schedule_id
                        and (old.game_day, old.minute_of_day) <= (entry.game_day, entry.minute_of_day) for old in entries)
            body += f'<p>人物当前在：{escape(location(origin(entry.npc_id)))}。执行前会重新核对。</p>'
            if due and not mismatch and not older and not movement_blocker:
                executable = True
                audience = snapshot.get("schedule_audiences", {}).get(entry.schedule_id, {})
                body += (f'<form class="form-stack" method="post" action="{prefix}/npcs/{quote(entry.npc_id, safe="")}/location">{hidden}'
                         f'<input type="hidden" name="schedule_id" value="{entry.schedule_id}">'
                         f'<input type="hidden" name="target_scene_id" value="{escape(entry.target_scene_id, quote=True)}">'
                         f'<label>仅 Keeper：本次执行理由<input name="reason" value="{escape(working.get("reason", ""), quote=True)}" maxlength="300" required></label>'
                         f'{_witness_note("departure", audience.get("departure", []), names, working)}'
                         f'{_witness_note("arrival", audience.get("arrival", []), names, working)}'
                         '<label class="checkbox-row"><input type="checkbox" name="witness_notes_confirmed" value="true">'
                         '我已核对目击说明和名单（留空不勾选）。</label>'
                         f'{_arrival_conversation(audience.get("listeners"), names, working)}'
                         '<label class="checkbox-row"><input type="checkbox" name="relocation_confirmed" value="true" required>我确认实际位置、时间与此日程仍一致，现在执行 NPC 移动</label>'
                         f'{escape(snapshot.get("departure_warnings", {}).get(entry.npc_id, ""))}'
                         '<button class="button-button" type="submit">核对后执行此日程</button></form>')
            elif due:
                warning = "人物位置已偏离计划，请取消并重新安排。" if mismatch else "请先处理同一 NPC 更早的日程。" if older else str(movement_blocker)
                body += f'<p class="helper">暂不执行：{escape(warning)}</p>'
            reason = values.get("reason", "") if values.get("cancel_schedule_id") == entry.schedule_id else ""
            body += (f'<details><summary>取消这条日程（保留历史）</summary><form class="form-stack" method="post" action="{prefix}/npc-schedule/{entry.schedule_id}/cancel">{hidden}'
                     f'<label>仅 Keeper：取消理由<input name="reason" value="{escape(reason, quote=True)}" maxlength="300" required></label>'
                     '<label class="checkbox-row"><input type="checkbox" name="cancellation_confirmed" value="true" required>确认取消，不移动人物、不删除历史</label>'
                     '<button class="button-button secondary">确认取消日程</button></form></details>')
        elif entry.status != "pending":
            body += f'<p>处理理由（仅 Keeper）：{escape(entry.resolution_reason or "")}</p>'
            if entry.arrival_record_id:
                body += f'<a href="#npc-conversation-{escape(entry.arrival_record_id)}">查看到场时的单独交谈</a>'
        if working and not executable:
            body += ('<details open><summary>本次未执行的说明（仅 Keeper）</summary><p>状态已变化，请先保留文字并重新核对；不会自动重试。</p>'
                     + ''.join(f'<label>{label}<textarea readonly>{escape(working.get(field, ""))}</textarea></label>'
                              for field,label in (("reason","执行理由"),("departure_note","离场说明副本"),
                                                  ("arrival_note","到场说明副本"),("arrival_words","单独交谈副本")))
                     + '</details>')
        rows.append(f'<details class="list-card" {"open" if working or due and editable else ""}><summary>{escape(summary)}</summary>{body}</details>')

    if not editable or not clock.clock_configured:
        registration = '<p>先开始本局并设置游戏内时钟，再登记 NPC 日程；已结束案件只保留回顾，不会补执行。</p>'
    elif not npcs or len(entries) >= 128:
        registration = '<p>请先登记 NPC；本局最多保留 128 项日程记录，不会清除已处理历史。</p>'
    else:
        registration = (f'<details class="list-card" {"open" if values else ""}><summary>登记新的 NPC 日程</summary>'
            f'<form class="form-stack" method="post" action="{prefix}/npc-schedule">{hidden}'
            + control("title", "日程标题（仅 Keeper）")
            + f'<label>人物与当前现址<select name="npc_id" required>{options({key: str(npc["name"]) + " · 当前 " + location(origin(key)) for key,npc in npcs.items()}, values.get("npc_id", ""))}</select></label>'
            + f'<label>届时应在的出发地<select name="expected_origin_scene_id">{options({"": "尚未安置在场景", **scenes}, values.get("expected_origin_scene_id", ""))}</select></label>'
            + f'<label>目的地<select name="target_scene_id" required>{options(scenes, values.get("target_scene_id", ""))}</select></label>'
            + '<div class="field-grid compact">'
            + ''.join(f'<label>{label}<input type="number" name="{name}" value="{escape(values.get(name, str(default)), quote=True)}" min="{minimum}" max="{maximum}" required></label>'
                      for name,label,default,minimum,maximum in (("game_day","游戏日",clock.game_day,1,9999),("hour","小时",clock.minute_of_day//60,0,23),("minute","分钟",clock.minute_of_day%60,0,59)))
            + '</div>' + control("keeper_note", "仅 Keeper：日程原因与临场调整提示", limit=600, large=True)
            + '<p class="helper">可以提前安排多日路线；出发地指届时应在的位置，不会现在搬动人物。日程不是已发生事实；到点后仍须逐项核对，未介绍人物不会自动公开。</p>'
            + '<label class="checkbox-row"><input type="checkbox" name="registration_confirmed" value="true" required>我已核对时间、人物与路线，只登记计划，不立即执行</label>'
            + '<button class="button-button secondary">登记 NPC 日程</button></form></details>')
    return ('<article class="list-card" id="keeper-npc-schedule"><h3>NPC 日程与到点去向</h3>'
            '<p>仅 Keeper 可见。时钟推进只更新到期提示，不自动移动人物、公开秘密或替玩家行动；不依赖真实时间、后台任务或本地模型。</p>'
            + ('<p><a href="#keeper-clock-plan">返回剩余时间计划</a>，处理完同一时刻的日程后再继续。</p>'
               if snapshot.get("pending_clock_plan") else '')
            + (f'<p>本模组含 {template_count} 条私有日程。首次设置游戏时钟时，以所选游戏日作为本案第 1 日载入计划；当天已过的时刻也只提示待核对，不补移人物。</p>'
               if template_count and not clock.clock_configured else '')
            + ''.join(rows) + registration + '</article>')
