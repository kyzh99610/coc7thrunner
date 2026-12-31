from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError

from coc_runner.api.web_app_layout import local_time
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.investigator_location import (
    investigator_scene, personal_timed_plot_recipients, present_investigators_at_scene,
)
from coc_runner.domain.models import ScenarioScaffold, SessionState
from coc_runner.domain.npc_investigation import NpcInvestigation, next_investigation_pause
from coc_runner.domain.npc_schedule import NpcScheduleEntry, next_schedule_stop, npc_schedule_is_due_at
from coc_runner.domain.timed_plot import (
    TimedPlotEntry, TimedPlotPlan, TimedPlotStop, next_clock_checkpoint, next_timed_plot_stop, timed_plot_is_due,
)
from coc_runner.domain.world_time import PendingClockPlan, RecordedWorldTime, format_elapsed_minutes, format_world_time


def event_recorded_time_label(value: object, fallback: str) -> str:
    if value is None:
        return fallback
    try:
        position = RecordedWorldTime.model_validate(value)
    except ValidationError:
        return fallback
    return "剧情时间 " + format_world_time(
        game_day=position.game_day, minute_of_day=position.minute_of_day, calendar_date=position.calendar_date,
    )


def event_time_html(item: Mapping[str, object]) -> str:
    """When it happened in the story, or the reader's local time when the story has no clock."""
    recorded = event_recorded_time_label(item.get("recorded_world_time"), "")
    return escape(recorded) if recorded else local_time(str(item.get("created_at") or ""))


def _when(plan: TimedPlotPlan, day_one: str | None = None) -> str:
    return format_world_time(game_day=plan.game_day, minute_of_day=plan.minute_of_day,
                             calendar_date=game_calendar_date(day_one, plan.game_day))


def missing_timed_plot_reason(entry: TimedPlotEntry | None, clock: WorldTimeState | None) -> str:
    if entry is None:
        return "还没载入，请先设剧情时间"
    if entry.status == "skipped":
        return "已跳过，不能走这个结局"
    if entry.status == "narrated":
        return "没有找到发布记录"
    if timed_plot_is_due(clock, entry):
        return "到时间了，还没发布"
    return f"还没到点（{_when(entry, clock.calendar_day_one if clock else None)}）"


def _audience(plan: TimedPlotPlan, scenes: Mapping[str, str]) -> str:
    if plan.individual_narration:
        location = "、".join(scenes.get(place, "指定场景") for place in plan.delivery_scenes) or "不限地点"
        prompt = (f"。个人抉择「{plan.decision_group}」：写一个问题给他。等他私下回应后，再写叙述。" if plan.decision_group else "")
        if plan.additional_decision_scene_ids:
            prompt += " 分队时每人只问一次，按当时所在的地点处理。"
        if plan.memory_question:
            prompt += f" · 私人伏笔 · 开场建议问：{plan.memory_question}"
        return f"{location} · 分别私下告诉每个人，每人一次{prompt}"
    return f'{scenes.get(plan.scene_id, "指定场景")} · 只告诉当时在场的人' if plan.scene_id else "全桌消息（不限地点）"


def _checkpoint_note(plan: TimedPlotPlan) -> str:
    return '<p class="helper">到了这个时间会停下来，发布或跳过之后才能继续。</p>' if plan.clock_checkpoint else ""


def _branch_guide(plan: TimedPlotPlan, scenario: ScenarioScaffold) -> str:
    source = scenario.authoring_source
    if not source:
        return ""
    parts = []
    for branch, specs, when in (
        (plan.shared_branch, source.shared_tracks, "第一次发布时的全桌计数"),
        (plan.track_branch, source.investigator_tracks, "私发时的个人计数"),
    ):
        if branch:
            title = escape(branch.track(specs).title)
            parts.append(f'<p>只有主持人看得到 · 按{when}「{title}」分支</p><ul>'
                         f'<li>低于 {branch.threshold}：{escape(branch.below_note)}</li>'
                         f'<li>达到 {branch.threshold} 或以上：{escape(branch.reached_note)}</li></ul>')
    return "".join(parts)


def render_timed_plot_run_sheet(scenario: ScenarioScaffold) -> str:
    if not scenario.timed_plot:
        return ""
    scenes = {scene.scene_id: scene.title for scene in scenario.scenes}
    day_one = scenario.authoring_source.suggested_opening_date if scenario.authoring_source else None
    cards = "".join(
        f'<article class="list-card"><h4>{escape(_when(plan, day_one))} · {escape(plan.title)}</h4>'
        f'<p>{escape(_audience(plan, scenes))}</p>{_checkpoint_note(plan)}<p class="keeper-only">{escape(plan.keeper_note)}</p>'
        f'{_branch_guide(plan, scenario)}</article>'
        for plan in sorted(scenario.timed_plot, key=lambda plan: (plan.game_day, plan.minute_of_day, plan.plan_id))
    )
    return f'<h3>定时事件</h3><p class="helper">到点会提醒你，由你决定要不要发布。</p><div class="card-list">{cards}</div>'


def _read_runtime(snapshot: Mapping[str, Any]) -> tuple[list[TimedPlotEntry], WorldTimeState | None]:
    entries = [TimedPlotEntry.model_validate(row) for row in snapshot.get("timed_plot") or []]
    raw_clock = (snapshot.get("canonical_state") or {}).get("world_time_state")
    return entries, WorldTimeState.model_validate(raw_clock) if raw_clock else None


def timed_plot_due_count(snapshot: Mapping[str, Any]) -> int:
    if snapshot.get("status") not in {"active", "paused"}:
        return 0
    entries, clock = _read_runtime(snapshot)
    return sum(timed_plot_is_due(clock, entry) for entry in entries)


def _stop_label(stop: TimedPlotStop, clock: WorldTimeState | None) -> str:
    return format_world_time(game_day=stop.game_day, minute_of_day=stop.minute_of_day,
                             calendar_date=game_calendar_date(clock.calendar_day_one, stop.game_day) if clock else None)


def render_clock_checkpoint_hint(snapshot: Mapping[str, Any]) -> str:
    entries, clock = _read_runtime(snapshot)
    stop = next_clock_checkpoint(clock, entries)
    if stop is None:
        return ""
    label = escape(_stop_label(stop, clock))
    if stop.elapsed_minutes <= 0:
        return (f'<p class="helper">到了要停下来的时间 {label}。'
                '<a href="#keeper-timed-plot">先发布或跳过这件事</a>，再推进时钟。</p>')
    return (f'<p class="helper">最多先走到 {label}'
            f'（还差 {escape(format_elapsed_minutes(stop.elapsed_minutes))}）。</p>')


def render_keeper_clock_plan(
    session_id: str, snapshot: Mapping[str, Any], *, operator_id: str, advance_blocked: bool = False,
) -> str:
    entries, clock = _read_runtime(snapshot)
    checkpoint = next_clock_checkpoint(clock, entries)
    raw_plan = snapshot.get("pending_clock_plan")
    plan = PendingClockPlan.model_validate(raw_plan) if raw_plan else None
    tasks = [NpcInvestigation.model_validate(row) for row in snapshot.get("npc_investigations") or []]
    priority = snapshot.get("npc_priority_stop", {})
    joint = snapshot.get("joint_pause_minutes")
    pause = next_investigation_pause(clock, tasks, priority_minutes=priority.get("minutes"), joint_minutes=joint)
    moves = [NpcScheduleEntry.model_validate(row) for row in snapshot.get("npc_schedule") or []]
    stop = next_schedule_stop(clock, moves)
    approach = snapshot.get("npc_approach_pause")
    visit = snapshot.get("npc_visit_pause")
    due = checkpoint is not None and checkpoint.elapsed_minutes <= 0
    talk = ('<p><a href="#keeper-npc-approaches">看人物交谈机会</a>，也可以跳过。</p>'
            if snapshot.get("npc_approach_html") else "")
    if plan is None and (advance_blocked or due or (checkpoint is None and pause is None and not stop and not approach and not visit)):
        return talk
    reminder = ""
    limits = [n for n in (pause, approach, visit, stop.minutes if stop else None, checkpoint.elapsed_minutes if checkpoint else None,
                          plan.remaining_minutes if plan else None) if n is not None]
    first = min(limits, default=None)
    if approach and first == approach:
        reminder = (f'<p class="helper">{format_elapsed_minutes(approach)}后停表，看'
                    '<a href="#keeper-npc-approaches">人物主动搭话</a>。</p>')
    if visit and first == visit:
        reminder += (f'<p class="helper">{format_elapsed_minutes(visit)}后停表，看'
                     '<a href="#keeper-npc-investigation">同伴找人</a>。</p>')
    if pause is not None and pause == first:
        reason = (f'<a href="#keeper-npc-agenda">优先待办：{escape(priority["title"])}</a> · '
                  f'{escape(priority["reason"])}。'
                  if priority.get("minutes") == pause else
                  '')
        if joint == pause:
            reason = (reason if priority.get("minutes") == pause else "") + (
                '几条线同时进行：到时间先处理<a href="#keeper-manual-narration">现场决定</a>或同伴回信。')
        reminder += f'<p class="helper">下一个查访停点在 {format_elapsed_minutes(pause)}后。{reason}</p>'
    if not approach or first != approach:
        reminder += talk
    if stop and stop.minutes == first:
        when = stop.entries[0]
        stamp = format_world_time(game_day=when.game_day, minute_of_day=when.minute_of_day)
        titles = "、".join(escape(row.title) for row in stop.entries)
        reminder += (f'<p class="helper">人物日程停点：{stamp}（{format_elapsed_minutes(stop.minutes)}后）'
                     f' · <a href="#keeper-npc-schedule">{titles}</a>。</p>')
    if any(npc_schedule_is_due_at(clock, move) for move in moves):
        reminder += ('<p><a href="#keeper-npc-schedule">看已到点的人物日程</a>。'
                     '可以先不处理，再往前走不会在这里停第二次。</p>')
    if any(task.can_send_midway(clock) for task in tasks):
        reminder += ('<p><a href="#keeper-npc-investigation">看中途报信</a> · 可不发。'
                     '继续到查访结束后，将不能补发。</p>')
    action = f'/app/sessions/{quote(session_id, safe="")}/keeper/world-time/plan'
    fields = (f'<input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />'
              f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />')
    form = f'<form class="form-stack" method="post" action="{action}">{fields}'
    confirm = '<input type="checkbox" name="confirmed" value="true" required />'
    if plan is None:
        return f"""
          <details class="list-card" id="keeper-clock-plan">
            <summary>按计划耗时推进，遇到剧情、查访或人物日程可续办</summary>
            <p class="helper">只走到计划结束或下一件事发生。剩下的时间留到下次。</p>
            {reminder}
            {form}<input type="hidden" name="decision" value="start" />
              <label>只有主持人看得到的计划名称<input name="label" maxlength="120" required /></label>
              <div class="field-grid compact">
                <label>计划小时<input type="number" name="hours" value="0" min="0" max="168" required /></label>
                <label>分钟<input type="number" name="minutes" value="0" min="0" max="59" required /></label>
              </div>
              <label class="checkbox-row">{confirm}往前走，到计划结束或下一件事为止</label>
              <button class="button-button secondary" type="submit">按计划推进</button>
            </form>
          </details>
        """
    if advance_blocked:
        resume = '<p class="helper">现在不能推进时间，但可以放弃剩下的。</p>'
    elif due:
        resume = '<p class="helper"><a href="#keeper-timed-plot">处理到时间的事</a>后才能继续这一计划。</p>'
    else:
        resume = (f'{form}<input type="hidden" name="decision" value="resume" />'
                  f'<label class="checkbox-row">{confirm}接着走剩下的时间，遇到下一件事再停</label>'
                  '<button class="button-button secondary" type="submit">继续剩余计划</button></form>')
    return f"""
      <section class="list-card" id="keeper-clock-plan">
        <h4>待继续的时间计划 · 只有主持人看得到</h4>
        <p><strong>{escape(plan.label)}</strong> · 还剩 {escape(format_elapsed_minutes(plan.remaining_minutes))}（原计划 {escape(format_elapsed_minutes(plan.planned_minutes))}）</p>
        <p class="helper">不想继续就放弃剩下的时间。已经过去的不会退回。</p>
        {reminder}
        {resume}
        {form}<input type="hidden" name="decision" value="discard" />
          <label class="checkbox-row">{confirm}剩下的时间不走了</label>
          <button class="button-button secondary" type="submit">放弃剩余计划</button>
        </form>
      </section>
    """


def render_clock_plan_completion_notice(snapshot: Mapping[str, Any]) -> str:
    if snapshot.get("status") not in {"active", "paused"} or not snapshot.get("pending_clock_plan"):
        return ""
    return ('<p class="helper">结案前请先<a href="#keeper-clock-plan">继续或放弃剩余时间计划</a>。'
            '没走的时间不算。</p>')


def render_next_timed_plot_advance(session_id: str, snapshot: Mapping[str, Any], *, operator_id: str) -> str:
    entries, clock = _read_runtime(snapshot)
    due = [entry for entry in entries if timed_plot_is_due(clock, entry)]
    if due:
        manual = '' if any(entry.clock_checkpoint for entry in due) else '仍可手动推进时间。'
        return ('<p class="helper">先处理<a href="#keeper-timed-plot">已到点的定时事件</a>，'
                f'再使用下一个时点快捷入口。{manual}</p>')
    stop = next_timed_plot_stop(clock, entries)
    if stop is None:
        return ""
    pending = bool(inspect_player_turn(SessionState.model_validate(snapshot)).source_actions)
    if pending and not stop.checkpoint_count:
        return ('<p class="helper"><a href="#keeper-manual-narration">还有行动等你处理</a>，'
                '处理完再跳到下一个时间点。也可以手动推进时间。</p>')
    action = f'/app/sessions/{quote(session_id, safe="")}/keeper/world-time/advance-to-next-event'
    label = _stop_label(stop, clock)
    keep_pending = (
        '<input type="hidden" name="keep_pending_actions_confirmed" value="true" />' if pending else ''
    )
    return f"""
      <details class="list-card" id="keeper-next-timed-plot">
        <summary>推进到下一个定时事件时点</summary>
        <p>下一时点：<strong>{escape(label)}</strong> · 经过 {escape(format_elapsed_minutes(stop.elapsed_minutes))} · {stop.event_count} 条等你看事件。</p>
        <p class="helper">玩家只会看到新的时间，看不到幕后的事。</p>
        <form method="post" action="{action}" class="form-stack">
          <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />
          <input type="hidden" name="advance_confirmed" value="true" />
          {keep_pending}
          <button type="submit" class="button-button secondary">走到这个时间</button>
        </form>
      </details>
    """


def render_timed_plot_notice(count: int) -> str:
    if not count:
        return ""
    return (f'<section class="surface" role="status"><p>{count} 件事到时间了，还没发布。</p>'
            '<div class="toolbar"><a class="button-link ghost" href="#keeper-timed-plot">'
            '看、发布或跳过</a></div></section>')


def _individual_forms(
    session: SessionState, entry: TimedPlotEntry, recipients: list[str], names: Mapping[str, str],
    action: str, hidden: str, values: Mapping[str, str],
) -> str:
    branch = entry.track_branch
    source = session.scenario.authoring_source
    if branch and not source:
        return ""
    track = branch.track(source.investigator_tracks) if branch and source else None
    intro = "按当时的个人计数来定。" if branch else ""
    parts = [f'<p class="helper">{intro}请每次只写一人，发送后页面会刷新。主持提示不会发出。</p>']
    if values.get("decision") == "narrate" and values.get("text"):
        parts.append('<details open><summary>上次没发出去的草稿 · 再看一遍告诉谁</summary>'
                     f'<p>{escape(values["text"])}</p></details>')
    for actor in recipients:
        name = escape(names[actor])
        title = name
        if entry.additional_decision_scene_ids:
            place = investigator_scene(session, actor).scene_id
            title += " · " + escape(next(s.title for s in session.scenario.scenes if s.scene_id == place))
        note = track_field = recall_field = ""
        if branch and track:
            value = branch.current_value(session, actor)
            comparison = "达到" if value >= branch.threshold else "不到"
            title += f" · {escape(track.title)} {value}（{comparison} {branch.threshold}）"
            note = f'<p>只给主持人看：{escape(branch.note_for(value))}</p>'
            track_field = f'<input type="hidden" name="expected_track_value" value="{value}" />'
        memory = session.personal_memories.get(actor)
        if memory and memory.can_recall_at(entry.plan_id):
            note += (f'<p><a href="/app/sessions/{quote(session.session_id, safe="")}/keeper/memories">'
                     f'先看{name}的私人伏笔</a>。正文只写此刻的情景。</p>')
            recall_field = (f'<label class="checkbox-row"><input type="checkbox" name="recall_revision" '
                            f'value="{memory.revision}">同时想起以前的事（只有一次）</label>')
            if memory.recall_plan_id:
                recall_field += '<p class="helper">不勾选就只发叙事，之后不能再用这段回忆。</p>'
        elif entry.memory_question:
            status = ("还没问过" if not memory else
                      {"asked": "还没答复", "declined": "本人不提供", "recalled": "已经用过"}.get(memory.status, "本幕不使用"))
            note += f'<p class="helper">私人伏笔：{status}。可以只发现场叙事。</p>'
        confirm = "只发给" if branch else "确认只发给"
        parts.append(f"""
          <article class="list-card">
            <h4>{title}</h4>
            {note}
            <form method="post" action="{action}" class="form-stack">
              {hidden}
              <input type="hidden" name="decision" value="narrate" />
              <input type="hidden" name="recipient_actor_id" value="{escape(actor, quote=True)}" />
              {track_field}
              <label>只告诉 {name} 的话<textarea name="text" maxlength="1200" rows="3" required></textarea></label>
              {recall_field}
              <input type="hidden" name="confirmed" value="true" />
              <button type="submit" class="button-button secondary">私下发给 {name}</button>
            </form>
          </article>
        """)
    return "".join(parts)


def render_keeper_timed_plot(
    session_id: str, snapshot: Mapping[str, Any], *, operator_id: str, values: Mapping[str, str] | None = None,
) -> str:
    entries, clock = _read_runtime(snapshot)
    scenario = snapshot.get("scenario") or {}
    if not entries and not scenario.get("timed_plot"):
        return ""
    intro = ('<section class="list-card" id="keeper-timed-plot"><h3>定时事件 · 只有主持人看得到</h3>'
             '<p>到点只会提醒你。先看幕后条件，再写给玩家看的文字。用不上就跳过。</p>')
    if not entries:
        return intro + '<p>设好剧情时间后，会载入剧本里的事件。</p></section>'
    scenes = {scene["scene_id"]: scene["title"] for scene in scenario.get("scenes", [])}
    controls_allowed = snapshot.get("status") in {"active", "paused"}
    session = SessionState.model_validate(snapshot) if any(
        entry.shared_branch or (controls_allowed and (entry.scene_id is not None or entry.individual_narration)
                                and timed_plot_is_due(clock, entry)) for entry in entries
    ) else None
    names = {participant["actor_id"]: participant["display_name"] for participant in snapshot.get("participants", [])}
    required_by: dict[str, list[str]] = {}
    for ending in scenario.get("conclusions") or []:
        for ref in ending.get("required_narrated_timed_plot_ids", []):
            required_by.setdefault(ref, []).append(ending["title"])
    version = int(snapshot.get("state_version") or 0)
    values = values or {}
    cards = []
    for entry in sorted(entries, key=lambda row: (row.game_day, row.minute_of_day, row.plan_id)):
        due = timed_plot_is_due(clock, entry)
        label = {"narrated": "已发布", "skipped": "已跳过", "pending": "已到点" if due else "未到点"}[entry.status]
        if entry.status == "skipped" and entry.personal_receipts:
            label = "其他人不再收到"
        current = values.get("plan_id") == entry.plan_id
        action = f'/app/sessions/{quote(session_id, safe="")}/keeper/timed-plot/{quote(entry.plan_id, safe="")}'
        hidden = (f'<input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />'
                  f'<input type="hidden" name="expected_state_version" value="{version}" />')
        forms = []
        audience_html = ""
        endings = required_by.get(entry.plan_id, [])
        ending_notice = (f'<p>这些结局需要先发布它：{escape("、".join(endings))}。'
                         '跳过的话，这些结局就走不了。</p>' if endings else '')
        witnesses: list[str] | None = None
        if entry.individual_narration:
            if entry.memory_question and entry.status == "pending" and snapshot.get("memory_link"):
                audience_html += (f'<p><a href="/app/sessions/{quote(session_id, safe="")}/keeper/memories">'
                                  '逐个看私人伏笔</a> · 只用玩家愿意说的细节。跳过就不再问其他人。</p>')
            if entry.personal_receipts:
                sent = "、".join(
                    names.get(actor, actor) + (f"（{scenes[entry.decision_locations[actor]]}）"
                                              if entry.additional_decision_scene_ids else "")
                    for actor in entry.personal_receipts
                )
                audience_html += f'<p>已私下发给：{escape(sent)}。</p>'
                if entry.track_branch:
                    for actor, value in entry.track_at_delivery.items():
                        note = entry.track_branch.note_for(value)
                        audience_html += (f'<p>只有主持人看得到 · {escape(names.get(actor, actor))} 发布时计数 {value}：'
                                          f'{escape(note)}</p>')
            if session is not None and due:
                witnesses = personal_timed_plot_recipients(session, entry)
                if not witnesses:
                    audience_html += '<p>在场的人都收到了。可以等别人回来，或关闭其余的。</p>'
        elif session is not None and entry.scene_id is not None and due:
            witnesses = present_investigators_at_scene(session, entry.scene_id)
            audience_html = ('<p>告诉谁：' + escape("、".join(names.get(actor, actor) for actor in witnesses)) + '</p>'
                             if witnesses else '<p>现在没有人在场。先留着，或者跳过。</p>')
        shared_field = ""
        if entry.shared_branch and session and (due or entry.shared_at_delivery is not None):
            source = session.scenario.authoring_source
            spec = entry.shared_branch.track(source.shared_tracks if source else ())
            reading = entry.shared_reading(session)
            if reading is not None:
                label_time = "首次发布时" if entry.shared_at_delivery is not None else "现在"
                comparison = "达到" if reading >= entry.shared_branch.threshold else "不到"
                audience_html += (f'<p>只有主持人看得到 · {label_time}全桌计数「{escape(spec.title)}」{reading}'
                                  f'（{comparison} {entry.shared_branch.threshold}）：'
                                  f'{escape(entry.shared_branch.note_for(reading))}</p>')
                if entry.shared_at_delivery is None:
                    audience_html += '<p><a href="#keeper-shared-tracks">看全桌计数</a> </p>'
                elif due:
                    audience_html += '<p class="helper">其他人也按第一次发布时的全桌计数。</p>'
                shared_field = f'<input type="hidden" name="expected_shared_value" value="{reading}" />'
        if controls_allowed and entry.status == "pending":
            for decision, heading, confirmation, button in (
                ("narrate", "讲给玩家听的话", "收到的人选对了，发出去", "发布"),
                ("skip", "只给主持人看：跳过理由", "跳过，不告诉玩家", "跳过此事件"),
            ):
                if decision == "narrate" and not due:
                    continue
                fields = hidden + shared_field if decision == "narrate" else hidden
                has_memory = entry.individual_narration and session and any(
                    actor in (witnesses or ()) and memory.can_recall_at(entry.plan_id)
                    for actor, memory in session.personal_memories.items()
                )
                if decision == "narrate" and (
                    entry.track_branch or entry.memory_question or entry.additional_decision_scene_ids or has_memory
                ):
                    if session is not None:
                        forms.append(_individual_forms(session, entry, witnesses or [], names, action, fields,
                                                       values if current else {}))
                    continue
                draft = values.get("text", "") if current and values.get("decision") == decision else ""
                disabled = ' disabled' if decision == "narrate" and witnesses == [] else ''
                recipient_field = ""
                if entry.individual_narration and decision == "narrate":
                    options = "".join(
                        f'<option value="{escape(actor, quote=True)}">{escape(names.get(actor, actor))}</option>'
                        for actor in witnesses or []
                    )
                    recipient_field = ('<label>只发给<select name="recipient_actor_id" required>'
                                       f'<option value="">请选择一名调查员</option>{options}</select></label>')
                    heading, confirmation, button = (
                        "只告诉他的话", "只发给这位调查员", "私下告诉他",
                    )
                if entry.personal_receipts and decision == "skip":
                    heading, confirmation, button = (
                        "为什么不发给其他人（只有主持人看得到）",
                        "不再发给其他人，已经发出的保留", "不再告诉其他人",
                    )
                forms.append(f'<form method="post" action="{action}" class="form-stack">{fields}'
                             f'<input type="hidden" name="decision" value="{decision}" />'
                             f'{recipient_field}'
                             f'<label>{heading}<textarea name="text" maxlength="1200" rows="3" required>{escape(draft)}</textarea></label>'
                             f'<input type="hidden" name="confirmed" value="true" />'
                             f'<button type="submit" class="button-button secondary"{disabled}>{button}</button></form>')
        cards.append(f'<details class="list-card" {"open" if current or (due and controls_allowed) else ""}>'
                     f'<summary>{escape(_when(entry, clock.calendar_day_one if clock else None))} · {escape(entry.title)} · {label}</summary>'
                     f'<p>{escape(_audience(entry, scenes))}</p>{_checkpoint_note(entry)}{audience_html}{ending_notice}'
                     f'<p>只给主持人看：{escape(entry.keeper_note)}</p>'
                     f'{"".join(forms)}</details>')
    return intro + "".join(cards) + '</section>'
