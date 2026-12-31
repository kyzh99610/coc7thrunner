from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_schedule import NpcScheduleEntry, npc_schedule_is_due_at
from coc_runner.domain.world_time import format_world_time


HERE = "@now"  # wherever this person is when the plan is made


def _entries(snapshot: dict[str, Any]) -> list[NpcScheduleEntry]:
    return [NpcScheduleEntry.model_validate(item) for item in snapshot.get("npc_schedule") or []]


def _clock(snapshot: dict[str, Any]) -> WorldTimeState:
    return WorldTimeState.model_validate((snapshot.get("canonical_state") or {}).get("world_time_state") or {})


def whereabouts(session: SessionState, npc_id: str) -> str | None:
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or not runtime.present_in_scene:
        return None
    return runtime.active_scene_id or session.current_scene.scene_id


def npc_schedule_due_count(snapshot: dict[str, Any]) -> int:
    clock = _clock(snapshot)
    return sum(npc_schedule_is_due_at(clock, entry) for entry in _entries(snapshot))


def render_npc_schedule_notice(snapshot: dict[str, Any]) -> str:
    count = npc_schedule_due_count(snapshot)
    if not count or snapshot.get("status") not in {"active", "paused"}:
        return ""
    return (f'<aside class="surface" role="status"><strong>{count} 个人物的日程到点了。</strong>'
            '<p>请到「时间」里逐条处理。</p>'
            '<a class="button-link secondary" href="#keeper-npc-schedule">看到点的人物日程</a></aside>')


def _arrival_conversation(
    choices: list[str] | None, names: Mapping[str, str], working: Mapping[str, str],
) -> str:
    text = escape(working.get("arrival_words", ""))
    if not choices:
        if text:
            return f'<label>没有合适的人听，话没有传到<textarea readonly>{text}</textarea></label>'
        return ('<p class="helper">那里没有认识他的调查员，不能单独说话。</p>'
                if choices is not None else '')
    selected = working.get("arrival_listener_id")
    options = ''.join(
        f'<option value="{escape(key)}" {"selected" if selected == key else ""}>{escape(label)}</option>'
        for key, label in names.items() if key in choices
    )
    return (
        f'<details class="arrival-aside" {"open" if text or selected else ""}>'
        '<summary>到了以后单独跟一个人说话</summary><div class="form-stack">'
        '<label>跟谁说<select name="arrival_listener_id">'
        f'<option value="">不说</option>{options}</select></label>'
        f'<label>说什么<textarea name="arrival_words" maxlength="600" rows="3">{text}</textarea></label>'
        '</div></details>'
    )


def _witness_note(
    kind: str, audience: list[str], names: Mapping[str, str], working: Mapping[str, str],
) -> str:
    label = "走的时候，那里的人看到什么" if kind == "departure" else "到的时候，那里的人看到什么"
    text = working.get(f"{kind}_note", "")
    recipients = "、".join(names[key] for key in audience if key in names)
    if not recipients and not text:
        return ''
    return (
        f'<label>{label}（可以不写）<span class="helper">{f"{escape(recipients)}会看到" if recipients else "那里没人看到了，请把字清空"}</span>'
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
        return str(scenes.get(scene_id, "还没安排地点"))

    def options(choices: dict[str, str], selected: str) -> str:
        return ''.join(f'<option value="{escape(key, quote=True)}" {"selected" if key == selected else ""}>{escape(label)}</option>'
                       for key, label in choices.items())

    rows = []
    entries = sorted(_entries(snapshot), key=lambda entry: (entry.game_day, entry.minute_of_day, entry.created_at))
    for entry in entries:
        due = npc_schedule_is_due_at(clock, entry)
        label = "到点了" if due else {"pending": "还没到点", "executed": "去过了", "cancelled": "已取消"}[entry.status]
        npc_name = str((npcs.get(entry.npc_id) or {}).get("name") or "原来的人物")
        summary = (f'{format_world_time(game_day=entry.game_day, minute_of_day=entry.minute_of_day)} · {entry.title} · {label}')
        body = (f'<p>{escape(npc_name)}：{escape(location(entry.expected_origin_scene_id))} → {escape(location(entry.target_scene_id))}</p>'
                f'<p class="keeper-only">{escape(entry.keeper_note)}</p>')
        working = values if values.get("execute_schedule_id") == entry.schedule_id else {}
        executable = False
        if entry.status == "pending" and editable:
            mismatch = origin(entry.npc_id) != entry.expected_origin_scene_id
            older = any(old.status == "pending" and old.npc_id == entry.npc_id and old.schedule_id != entry.schedule_id
                        and (old.game_day, old.minute_of_day) <= (entry.game_day, entry.minute_of_day) for old in entries)
            body += f'<p>他现在在：{escape(location(origin(entry.npc_id)))}。</p>'
            if due and not mismatch and not older and not movement_blocker:
                executable = True
                audience = snapshot.get("schedule_audiences", {}).get(entry.schedule_id, {})
                body += (f'<form class="form-stack" method="post" action="{prefix}/npcs/{quote(entry.npc_id, safe="")}/location">{hidden}'
                         f'<input type="hidden" name="schedule_id" value="{entry.schedule_id}">'
                         f'<input type="hidden" name="target_scene_id" value="{escape(entry.target_scene_id, quote=True)}">'
                         f'<label>为什么（可以不写）<input name="reason" value="{escape(working.get("reason", ""), quote=True)}" maxlength="300"></label>'
                         f'{_witness_note("departure", audience.get("departure", []), names, working)}'
                         f'{_witness_note("arrival", audience.get("arrival", []), names, working)}'
                         f'{_arrival_conversation(audience.get("listeners"), names, working)}'
                         '<input type="hidden" name="relocation_confirmed" value="true" />'
                         f'{escape(snapshot.get("departure_warnings", {}).get(entry.npc_id, ""))}'
                         '<button class="button-button" type="submit">他去了</button></form>')
            elif due:
                warning = "他已经不在计划的地方了，请取消后重新安排。" if mismatch else "先处理他更早的日程。" if older else str(movement_blocker)
                body += f'<p class="helper">先不做：{escape(warning)}</p>'
            reason = values.get("reason", "") if values.get("cancel_schedule_id") == entry.schedule_id else ""
            body += (f'<details><summary>不去了</summary><form class="form-stack" method="post" action="{prefix}/npc-schedule/{entry.schedule_id}/cancel">{hidden}'
                     f'<label>为什么（可以不写）<input name="reason" value="{escape(reason, quote=True)}" maxlength="300"></label>'
                     '<input type="hidden" name="cancellation_confirmed" value="true" />'
                     '<button class="button-button secondary">取消这条日程</button></form></details>')
        elif entry.status != "pending":
            body += f'<p>为什么：{escape(entry.resolution_reason or "")}</p>'
            if entry.arrival_record_id:
                body += f'<a href="#npc-conversation-{escape(entry.arrival_record_id)}">看到场时说的话</a>'
        if working and not executable:
            body += ('<details open><summary>情况变了，没有记下来</summary><p>你写的字还在这里。</p>'
                     + ''.join(f'<label>{label}<textarea readonly>{escape(working.get(field, ""))}</textarea></label>'
                              for field,label in (("reason","理由"),("departure_note","离场说明"),
                                                  ("arrival_note","到场说明"),("arrival_words","单独谈话")))
                     + '</details>')
        rows.append(f'<details class="list-card" {"open" if working or due and editable else ""}><summary>{escape(summary)}</summary>{body}</details>')

    if not editable or not clock.clock_configured:
        registration = '<p class="empty">开场并设好剧情时间之后才能安排。</p>'
    elif not npcs or len(entries) >= 128:
        registration = '<p>请先加人物。日程最多 128 条。</p>'
    else:
        registration = (f'<details class="list-card" {"open" if values else ""}><summary>安排一条日程</summary>'
            f'<form class="form-stack" method="post" action="{prefix}/npc-schedule">{hidden}'
            + '<div class="field-grid">' + f'<label>什么事<input name="title" value="{escape(values.get("title", ""), quote=True)}" maxlength="120" required></label>'
            + f'<label>谁<select name="npc_id" required>{options({key: str(npc["name"]) + "（现在在：" + location(origin(key)) + "）" for key,npc in npcs.items()}, values.get("npc_id", ""))}</select></label>'
            + f'<label>从哪里出发<select name="expected_origin_scene_id">{options({HERE: "他现在的地方", **scenes, "": "哪里都不在"}, values.get("expected_origin_scene_id", HERE))}</select></label>'
            + f'<label>去哪<select name="target_scene_id" required>{options(scenes, values.get("target_scene_id", ""))}</select></label>'
            + f'<label>第几天<input type="number" name="game_day" value="{escape(values.get("game_day", str(clock.game_day)), quote=True)}" min="1" max="9999" required></label>'
            + f'<label>几点<input type="time" name="time" value="{escape(values.get("time", f"{clock.minute_of_day // 60:02d}:{clock.minute_of_day % 60:02d}"), quote=True)}" required></label>'
            + '</div>' + f'<label>为什么去，情况变了怎么办（只给主持人，可以不写）<textarea name="keeper_note" maxlength="600" rows="2">{escape(values.get("keeper_note", ""))}</textarea></label>'
            + '<input type="hidden" name="registration_confirmed" value="true" />'
            + '<button class="button-button secondary">排上</button></form></details>')
    return ('<section id="keeper-npc-schedule">'
            '<p class="helper">安排谁几点去哪里。到点会提醒你，去没去成由你决定。</p>'
            + ('<p><a href="#keeper-clock-plan">还有没走完的时间</a>，处理完日程再接着走。</p>'
               if snapshot.get("pending_clock_plan") else '')
            + (f'<p class="empty">剧本里有 {template_count} 条日程，设好剧情时间就会排上。</p>'
               if template_count and not clock.clock_configured else '')
            + ''.join(rows) + registration + '</section>')
