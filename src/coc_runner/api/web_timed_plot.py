from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.investigator_location import (
    investigator_scene, personal_timed_plot_recipients, present_investigators_at_scene,
)
from coc_runner.domain.models import ScenarioScaffold, SessionState
from coc_runner.domain.npc_investigation import NpcInvestigation, next_investigation_pause
from coc_runner.domain.npc_schedule import NpcScheduleEntry, next_schedule_stop, npc_schedule_is_due_at
from coc_runner.domain.scenario_authoring_limits import MAX_PERSONAL_ENDING_GROUP
from coc_runner.domain.scenario_investigator_tracks import MAX_INVESTIGATOR_TRACK_VALUE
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
    return "发布时游戏内时间：" + format_world_time(
        game_day=position.game_day, minute_of_day=position.minute_of_day, calendar_date=position.calendar_date,
    )


def _branch_fields(values: Mapping[str, str], prefix: str, track_keys: list[int], *, shared: bool = False) -> str:
    label = "全桌计量" if shared else "个人计量"
    kind = "shared" if shared else "track"
    if shared:
        prefix += "shared_"
    selected = values.get(prefix + "track_key", "")
    has_values = selected or any(values.get(prefix + field) for field in ("threshold", "below_note", "reached_note"))
    if not track_keys and not has_values:
        return ""
    hint = ("按首次发布时的全桌数值提示，逐人发布也共用这一数值。" if shared
            else "请勾选逐人私下发布。按每人发布时的数值提示。")
    options = "".join(
        f'<option value="{key}" {"selected" if str(key) == selected else ""}>'
        f'{label} {key} · {escape(values.get(f"{kind}_{key}_title") or "待填写")}</option>'
        for key in track_keys
    )
    opened = " open" if has_values else ""
    return f"""
      <details class="list-card"{opened}>
        <summary>按{label}分支 · 仅 Keeper（可选）</summary>
        <p class="helper">{hint}不自动发消息、不改变计量。取消分支请清空这四项。</p>
        <label>{label}<select name="{prefix}track_key"><option value="">不分支</option>{options}</select></label>
        <label>分支阈值<input type="number" name="{prefix}threshold" min="1" max="{MAX_INVESTIGATOR_TRACK_VALUE}"
          value="{escape(values.get(prefix + 'threshold', ''), quote=True)}" /></label>
        <label>低于阈值时的主持提示<textarea name="{prefix}below_note" rows="2" maxlength="400">{escape(values.get(prefix + 'below_note', ''))}</textarea></label>
        <label>达到或超过阈值时的主持提示<textarea name="{prefix}reached_note" rows="2" maxlength="400">{escape(values.get(prefix + 'reached_note', ''))}</textarea></label>
      </details>
    """


def render_timed_plot_fields(
    values: Mapping[str, str], number: int, *, scene_keys: list[int], track_keys: list[int], shared_keys: list[int],
) -> str:
    prefix = f"timed_{number}_"
    selected = values.get(prefix + "scene", "")
    scenes = {str(key): f"场景 {key} · {values.get(f'scene_{key}_title') or '待填写'}" for key in scene_keys}
    choices = {"": "请选择地点范围", **scenes, "table": "不限地点"}
    options = "".join(f'<option value="{key}" {"selected" if key == selected else ""}>{escape(label)}</option>'
                      for key, label in choices.items())
    title = escape(values.get(prefix + "title", ""), quote=True)
    note = escape(values.get(prefix + "keeper_note", ""))
    checked = " checked" if values.get(prefix + "clock_checkpoint") == "true" else ""
    individual = " checked" if values.get(prefix + "individual_narration") == "true" else ""
    decision = escape(values.get(prefix + "decision_group", ""), quote=True)
    places = escape(values.get(prefix + "additional_decision_scenes", ""), quote=True)
    question = escape(values.get(prefix + "memory_question", ""))
    decision_field = '<p class="helper">勾选逐人私下发布，保存草稿或更新预览后可预埋私人伏笔、关联个人结局组。</p>'
    if individual or decision or question or places:
        decision_field = (
            f'<label>私人伏笔 · 开场时问角色的一件小事（可选）<textarea name="{prefix}memory_question" '
            f'maxlength="240" rows="2" placeholder="不写这场戏的时间、地点或谜底。">{question}</textarea></label>'
            '<p class="helper">每案只选一幕。守秘人逐人改写并确认提问，玩家可以不答。到这一幕时，再决定是否私下唤起。</p>'
            f'<label>请本人抉择 · 对应个人结局组（可选）<input name="{prefix}decision_group" '
            f'maxlength="{MAX_PERSONAL_ENDING_GROUP}" value="{decision}" /></label>'
            '<p class="helper">填入个人结局组名，并勾选逐人私下发布。留空则照常发布。</p>'
            f'<label>分队地点（其他场景编号，可选）<input name="{prefix}additional_decision_scenes" '
            f'maxlength="160" placeholder="例如 2、3" value="{places}" /></label>'
            '<p class="helper">不重复填主场景。每个地点都要写同组的个人结局。每人只问一次，'
            '只能用本人的私下回应确认收到问题时所在地点的分支。</p>'
        )
    numbers = "".join(
        f'<label>{label}<input type="number" name="{prefix}{key}" min="{minimum}" max="{maximum}" '
        f'value="{escape(values.get(prefix + key, str(minimum)), quote=True)}" /></label>'
        for key, label, minimum, maximum in (("game_day", "本案第几日", 1, 9999), ("hour", "小时", 0, 23), ("minute", "分钟", 0, 59))
    )
    return (f'<label>仅 Keeper：事件标题<input name="{prefix}title" maxlength="120" value="{title}" /></label>'
            f'<label>叙事地点<select name="{prefix}scene">{options}</select></label>{numbers}'
            f'<label class="checkbox-row"><input type="checkbox" name="{prefix}clock_checkpoint" value="true"{checked} />'
            '到点必须停：处理事件前不能继续推进时钟（不会自动发布）</label>'
            f'<label class="checkbox-row"><input type="checkbox" name="{prefix}individual_narration" value="true"{individual} />'
            '逐人私下发布：每次只发给一名在场真人。选定地点时，接收者也须在该处。</label>'
            f'{decision_field}'
            f'<label>仅 Keeper：发生条件、取消条件与临场提示<textarea name="{prefix}keeper_note" '
            f'maxlength="600" rows="3">{note}</textarea></label>'
            '<p class="helper">要按数值分支，请先增加<a href="#authoring-track">个人计量</a>或'
            '<a href="#authoring-shared">全桌计量</a>，再回到此处填写提示。</p>'
            + _branch_fields(values, prefix, track_keys)
            + _branch_fields(values, prefix, shared_keys, shared=True))


def _when(plan: TimedPlotPlan, day_one: str | None = None) -> str:
    return format_world_time(game_day=plan.game_day, minute_of_day=plan.minute_of_day,
                             calendar_date=game_calendar_date(day_one, plan.game_day))


def missing_timed_plot_reason(entry: TimedPlotEntry | None, clock: WorldTimeState | None) -> str:
    if entry is None:
        return "尚未载入，请核对本案游戏时钟"
    if entry.status == "skipped":
        return "已跳过，不满足此结局"
    if entry.status == "narrated":
        return "缺少有效的 Keeper 发布回执"
    if timed_plot_is_due(clock, entry):
        return "已到点，等待 Keeper 发布"
    return f"尚未到点（{_when(entry, clock.calendar_day_one if clock else None)}）"


def _audience(plan: TimedPlotPlan, scenes: Mapping[str, str]) -> str:
    if plan.individual_narration:
        location = "、".join(scenes.get(place, "指定场景") for place in plan.delivery_scenes) or "不限地点"
        prompt = (f"。个人抉择「{plan.decision_group}」：写给本人一个问题，不代替玩家作答。"
                  "收到私下回应后，在正式叙事中单独确认。" if plan.decision_group else "")
        if plan.additional_decision_scene_ids:
            prompt += " 分队时每人只问一次，按收到问题时所在的地点裁定。"
        if plan.memory_question:
            prompt += f" · 私人伏笔 · 开场建议问：{plan.memory_question}"
        return f"{location} · 逐人私下发布，每名真人只收一次{prompt}"
    return f'{scenes.get(plan.scene_id, "指定场景")} · 仅确认时在场的调查员' if plan.scene_id else "全桌消息（不限地点）"


def _checkpoint_note(plan: TimedPlotPlan) -> str:
    return '<p class="helper">剧情停点：到点后须先发布或跳过，才能继续推进。</p>' if plan.clock_checkpoint else ""


def _branch_guide(plan: TimedPlotPlan, scenario: ScenarioScaffold) -> str:
    source = scenario.authoring_source
    if not source:
        return ""
    parts = []
    for branch, specs, when in (
        (plan.shared_branch, source.shared_tracks, "首次发布时的全桌计量"),
        (plan.track_branch, source.investigator_tracks, "私发时的个人计量"),
    ):
        if branch:
            title = escape(branch.track(specs).title)
            parts.append(f'<p>仅 Keeper · 按{when}「{title}」分支</p><ul>'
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
        f'<p>{escape(_audience(plan, scenes))}</p>{_checkpoint_note(plan)}<p>仅 Keeper：{escape(plan.keeper_note)}</p>'
        f'{_branch_guide(plan, scenario)}</article>'
        for plan in sorted(scenario.timed_plot, key=lambda plan: (plan.game_day, plan.minute_of_day, plan.plan_id))
    )
    return ('<section class="surface"><h3>固定剧情事件 · 仅 Keeper</h3>'
            f'<p>下列时点相对于本案起始游戏日；如有日期，为剧本预览。'
            f'普通事件只提醒；无论哪种，到点都须由 Keeper 核对并决定是否发布。</p>{cards}</section>')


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
        return (f'<p class="helper">已到剧情停点 {label}。'
                '<a href="#keeper-timed-plot">先发布或跳过停点事件</a>，再推进时钟。</p>')
    return (f'<p class="helper">本次最多先到剧情停点 {label}'
            f'（还差 {escape(format_elapsed_minutes(stop.elapsed_minutes))}）。到点不会自动发布。</p>')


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
    talk = ('<p><a href="#keeper-npc-approaches">核对人物交谈机会</a>，也可以跳过。</p>'
            if snapshot.get("npc_approach_html") else "")
    if plan is None and (advance_blocked or due or (checkpoint is None and pause is None and not stop and not approach and not visit)):
        return talk
    reminder = ""
    limits = [n for n in (pause, approach, visit, stop.minutes if stop else None, checkpoint.elapsed_minutes if checkpoint else None,
                          plan.remaining_minutes if plan else None) if n is not None]
    first = min(limits, default=None)
    if approach and first == approach:
        reminder = (f'<p class="helper">{format_elapsed_minutes(approach)}后停表，核对'
                    '<a href="#keeper-npc-approaches">NPC 主动搭话</a>。不会自动发言。</p>')
    if visit and first == visit:
        reminder += (f'<p class="helper">{format_elapsed_minutes(visit)}后停表，核对'
                     '<a href="#keeper-npc-investigation">同伴找人</a>。不会自动移动或交付回报。</p>')
    if pause is not None and pause == first:
        reason = (f'<a href="#keeper-npc-agenda">优先待办：{escape(priority["title"])}</a> · '
                  f'{escape(priority["reason"])}。停下后请核对条件，不自动出发。'
                  if priority.get("minutes") == pause else
                  '有中途报信的查访会在过半、到点及回信时提醒，不自动发信或掷骰。')
        if joint == pause:
            reason = (reason if priority.get("minutes") == pause else "") + (
                '多线协同：到点先核对<a href="#keeper-beat-outcomes">现场决定</a>或同伴回信。不会自动结算。')
        reminder += f'<p class="helper">下一个查访停点在 {format_elapsed_minutes(pause)}后。{reason}</p>'
    if not approach or first != approach:
        reminder += talk
    if stop and stop.minutes == first:
        when = stop.entries[0]
        stamp = format_world_time(game_day=when.game_day, minute_of_day=when.minute_of_day)
        titles = "、".join(escape(row.title) for row in stop.entries)
        reminder += (f'<p class="helper">人物日程停点：{stamp}（{format_elapsed_minutes(stop.minutes)}后）'
                     f' · <a href="#keeper-npc-schedule">{titles}</a>。只停表，不自动移动或搭话。</p>')
    if any(npc_schedule_is_due_at(clock, move) for move in moves):
        reminder += ('<p><a href="#keeper-npc-schedule">核对已到点的人物日程</a>。'
                     '可以先不处理；继续推进时不会在同一时刻重复停下。</p>')
    if any(task.can_send_midway(clock) for task in tasks):
        reminder += ('<p><a href="#keeper-npc-investigation">核对中途报信</a> · 可不发。'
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
            <p class="helper">只推进到本次计划的末尾或最早的停点。未经过的时长会留到下次确认，不会结算调查员的行动。</p>
            {reminder}
            {form}<input type="hidden" name="decision" value="start" />
              <label>仅 Keeper 可见的计划名称<input name="label" maxlength="120" required /></label>
              <div class="field-grid compact">
                <label>计划小时<input type="number" name="hours" value="0" min="0" max="168" required /></label>
                <label>额外分钟<input type="number" name="minutes" value="0" min="0" max="59" required /></label>
              </div>
              <label class="checkbox-row">{confirm}我确认推进到计划结束或下一个停点，以先到者为准</label>
              <button class="button-button secondary" type="submit">按计划推进</button>
            </form>
          </details>
        """
    if advance_blocked:
        resume = '<p class="helper">时钟暂不可推进；你仍可以放弃尚未经过的时长。</p>'
    elif due:
        resume = '<p class="helper"><a href="#keeper-timed-plot">处理剧情停点</a>后才能继续这一计划。</p>'
    else:
        resume = (f'{form}<input type="hidden" name="decision" value="resume" />'
                  f'<label class="checkbox-row">{confirm}我确认按剩余计划继续，遇到下一停点仍先停下</label>'
                  '<button class="button-button secondary" type="submit">继续剩余计划</button></form>')
    return f"""
      <section class="list-card" id="keeper-clock-plan">
        <h4>待继续的时间计划 · 仅 Keeper</h4>
        <p><strong>{escape(plan.label)}</strong> · 还剩 {escape(format_elapsed_minutes(plan.remaining_minutes))}（原计划 {escape(format_elapsed_minutes(plan.planned_minutes))}）</p>
        <p class="helper">后续不再按原计划行动时，可放弃剩余时长；不会退回已经过的时间，也不会改变待裁定行动。</p>
        {reminder}
        {resume}
        {form}<input type="hidden" name="decision" value="discard" />
          <label class="checkbox-row">{confirm}我确认放弃剩余时长，不修改当前时钟</label>
          <button class="button-button secondary" type="submit">放弃剩余计划</button>
        </form>
      </section>
    """


def render_clock_plan_completion_notice(snapshot: Mapping[str, Any]) -> str:
    if snapshot.get("status") not in {"active", "paused"} or not snapshot.get("pending_clock_plan"):
        return ""
    return ('<p class="helper">结案前请先<a href="#keeper-clock-plan">继续或放弃剩余时间计划</a>。'
            '未经过的时间不会记入正式时钟。</p>')


def render_next_timed_plot_advance(session_id: str, snapshot: Mapping[str, Any], *, operator_id: str) -> str:
    entries, clock = _read_runtime(snapshot)
    due = [entry for entry in entries if timed_plot_is_due(clock, entry)]
    if due:
        manual = '' if any(entry.clock_checkpoint for entry in due) else '仍可手动推进时间。'
        return ('<p class="helper">先处理<a href="#keeper-timed-plot">已到点的固定事件</a>，'
                f'再使用下一个时点快捷入口。{manual}</p>')
    stop = next_timed_plot_stop(clock, entries)
    if stop is None:
        return ""
    pending = bool(inspect_player_turn(SessionState.model_validate(snapshot)).source_actions)
    if pending and not stop.checkpoint_count:
        return ('<p class="helper">还有<a href="#keeper-first-turn-surface">调查员声明等待裁定</a>，'
                '暂不可快捷跳时。若已确认当下经过的时间，仍可手动推进。</p>')
    action = f'/app/sessions/{quote(session_id, safe="")}/keeper/world-time/advance-to-next-event'
    label = _stop_label(stop, clock)
    keep_pending = (
        '<label class="checkbox-row"><input type="checkbox" name="keep_pending_actions_confirmed" value="true" required />'
        '只推进到停点；所有待裁定行动继续保留，不结算或发布</label>' if pending else ''
    )
    return f"""
      <details class="list-card" id="keeper-next-timed-plot">
        <summary>推进到下一个固定事件时点</summary>
        <p>下一时点：<strong>{escape(label)}</strong> · 经过 {escape(format_elapsed_minutes(stop.elapsed_minutes))} · {stop.event_count} 条待核对事件。</p>
        <p class="helper">全桌只会看到新的游戏时间，不会看到幕后事件。到点后仍需分别核对现场和接收者。需要先处理其他行动时，请改用手动推进。</p>
        <form method="post" action="{action}" class="form-stack">
          <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />
          <label class="checkbox-row"><input type="checkbox" name="advance_confirmed" value="true" required />我确认桌上已经过这段时间，可以停在该时点</label>
          {keep_pending}
          <button type="submit" class="button-button secondary">确认推进时钟至此</button>
        </form>
      </details>
    """


def render_timed_plot_notice(count: int) -> str:
    if not count:
        return ""
    return (f'<section class="surface" role="status"><p>{count} 条固定剧情事件已到点，尚未发布。</p>'
            '<div class="toolbar"><a class="button-link ghost" href="#keeper-timed-plot">'
            '核对、发布或跳过</a></div></section>')


def _individual_forms(
    session: SessionState, entry: TimedPlotEntry, recipients: list[str], names: Mapping[str, str],
    action: str, hidden: str, values: Mapping[str, str],
) -> str:
    branch = entry.track_branch
    source = session.scenario.authoring_source
    if branch and not source:
        return ""
    track = branch.track(source.investigator_tracks) if branch and source else None
    intro = "按发布时的个人计量提示。" if branch else ""
    parts = [f'<p class="helper">{intro}请每次只写一人，发送后页面会刷新。主持提示不会发出。</p>']
    if values.get("decision") == "narrate" and values.get("text"):
        parts.append('<details open><summary>上次未送出的草稿 · 请重新核对接收人和提示</summary>'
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
            comparison = "达到" if value >= branch.threshold else "低于"
            title += f" · {escape(track.title)} {value}（{comparison}阈值 {branch.threshold}）"
            note = f'<p>仅 Keeper：{escape(branch.note_for(value))}</p>'
            track_field = f'<input type="hidden" name="expected_track_value" value="{value}" />'
        memory = session.personal_memories.get(actor)
        if memory and memory.can_recall_at(entry.plan_id):
            note += (f'<p><a href="/app/sessions/{quote(session.session_id, safe="")}/keeper/memories">'
                     f'先核对{name}的私人伏笔</a>。正文只写此刻的情景。</p>')
            recall_field = (f'<label class="checkbox-row"><input type="checkbox" name="recall_revision" '
                            f'value="{memory.revision}">一并唤起回忆（仅一次）</label>')
            if memory.recall_plan_id:
                recall_field += '<p class="helper">不勾选就只发叙事，之后不能再用这段回忆。</p>'
        elif entry.memory_question:
            status = ("还没问过" if not memory else
                      {"asked": "尚未答复", "declined": "本人不提供", "recalled": "已经用过"}.get(memory.status, "本幕不使用"))
            note += f'<p class="helper">私人伏笔：{status}。可以只发现场叙事。</p>'
        confirm = "已核对分支和接收人，只发给" if branch else "确认只发给"
        parts.append(f"""
          <article class="list-card">
            <h4>{title}</h4>
            {note}
            <form method="post" action="{action}" class="form-stack">
              {hidden}
              <input type="hidden" name="decision" value="narrate" />
              <input type="hidden" name="recipient_actor_id" value="{escape(actor, quote=True)}" />
              {track_field}
              <label>仅 {name} 可见的叙事<textarea name="text" maxlength="1200" rows="3" required></textarea></label>
              {recall_field}
              <label class="checkbox-row"><input type="checkbox" name="confirmed" value="true" required />{confirm} {name}</label>
              <button type="submit" class="button-button secondary">私下发布给 {name}</button>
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
    intro = ('<section class="list-card" id="keeper-timed-plot"><h3>固定剧情事件 · 仅 Keeper</h3>'
             '<p>时钟不会触发叙事、移动人物或发放线索。先核对幕后条件，再自行撰写玩家可见文字；已改变的计划可跳过。</p>')
    if not entries:
        return intro + '<p>确认本案起始时钟后载入事件。</p></section>'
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
            label = "已关闭其余发布"
        current = values.get("plan_id") == entry.plan_id
        action = f'/app/sessions/{quote(session_id, safe="")}/keeper/timed-plot/{quote(entry.plan_id, safe="")}'
        hidden = (f'<input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />'
                  f'<input type="hidden" name="expected_state_version" value="{version}" />')
        forms = []
        audience_html = ""
        endings = required_by.get(entry.plan_id, [])
        ending_notice = (f'<p>以下结局要求发布此事件：{escape("、".join(endings))}。'
                         '跳过不会满足这些结局的条件。</p>' if endings else '')
        witnesses: list[str] | None = None
        if entry.individual_narration:
            if entry.memory_question and entry.status == "pending" and snapshot.get("memory_link"):
                audience_html += (f'<p><a href="/app/sessions/{quote(session_id, safe="")}/keeper/memories">'
                                  '逐人核对私人伏笔</a> · 只用本人愿意提供的细节。跳过即结束余下邀请。</p>')
            if entry.personal_receipts:
                sent = "、".join(
                    names.get(actor, actor) + (f"（{scenes[entry.decision_locations[actor]]}）"
                                              if entry.additional_decision_scene_ids else "")
                    for actor in entry.personal_receipts
                )
                audience_html += f'<p>已私下发布给：{escape(sent)}。</p>'
                if entry.track_branch:
                    for actor, value in entry.track_at_delivery.items():
                        note = entry.track_branch.note_for(value)
                        audience_html += (f'<p>仅 Keeper · {escape(names.get(actor, actor))} 发布时计量 {value}：'
                                          f'{escape(note)}</p>')
            if session is not None and due:
                witnesses = personal_timed_plot_recipients(session, entry)
                if not witnesses:
                    audience_html += '<p>当前没有尚未接收的在场真人。可等待归队，或关闭其余发布。</p>'
        elif session is not None and entry.scene_id is not None and due:
            witnesses = present_investigators_at_scene(session, entry.scene_id)
            audience_html = ('<p>当前接收者：' + escape("、".join(names.get(actor, actor) for actor in witnesses)) + '</p>'
                             if witnesses else '<p>当前无人可接收现场叙事。请暂留待处理，或确认跳过。</p>')
        shared_field = ""
        if entry.shared_branch and session and (due or entry.shared_at_delivery is not None):
            source = session.scenario.authoring_source
            spec = entry.shared_branch.track(source.shared_tracks if source else ())
            reading = entry.shared_reading(session)
            if reading is not None:
                label_time = "首次发布时" if entry.shared_at_delivery is not None else "当前"
                comparison = "达到" if reading >= entry.shared_branch.threshold else "低于"
                audience_html += (f'<p>仅 Keeper · {label_time}全桌计量「{escape(spec.title)}」{reading}'
                                  f'（{comparison}阈值 {entry.shared_branch.threshold}）：'
                                  f'{escape(entry.shared_branch.note_for(reading))}</p>')
                if entry.shared_at_delivery is None:
                    audience_html += '<p><a href="#keeper-shared-tracks">核对全桌计量</a> · 以首次发布为准，不自动发出提示。</p>'
                elif due:
                    audience_html += '<p class="helper">余下接收者沿用首次发布时的全桌数值。</p>'
                shared_field = f'<input type="hidden" name="expected_shared_value" value="{reading}" />'
        if controls_allowed and entry.status == "pending":
            for decision, heading, confirmation, button in (
                ("narrate", "玩家可见的叙事", "我已核对现场与接收范围，确认发布此文字", "发布事件叙事"),
                ("skip", "仅 Keeper：跳过理由", "我确认跳过，不发布给玩家", "跳过此事件"),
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
                    recipient_field = ('<label>仅发送给<select name="recipient_actor_id" required>'
                                       f'<option value="">请选择一名调查员</option>{options}</select></label>')
                    heading, confirmation, button = (
                        "这名调查员可见的叙事", "我已核对这名接收者，确认只向该调查员发布", "私下发布给这名调查员",
                    )
                if entry.personal_receipts and decision == "skip":
                    heading, confirmation, button = (
                        "仅 Keeper：不再发布给其余调查员的理由",
                        "我确认关闭余下发布，保留已送达的私密叙事", "关闭其余发布",
                    )
                forms.append(f'<form method="post" action="{action}" class="form-stack">{fields}'
                             f'<input type="hidden" name="decision" value="{decision}" />'
                             f'{recipient_field}'
                             f'<label>{heading}<textarea name="text" maxlength="1200" rows="3" required>{escape(draft)}</textarea></label>'
                             f'<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required />{confirmation}</label>'
                             f'<button type="submit" class="button-button secondary"{disabled}>{button}</button></form>')
        cards.append(f'<details class="list-card" {"open" if current or (due and controls_allowed) else ""}>'
                     f'<summary>{escape(_when(entry, clock.calendar_day_one if clock else None))} · {escape(entry.title)} · {label}</summary>'
                     f'<p>{escape(_audience(entry, scenes))}</p>{_checkpoint_note(entry)}{audience_html}{ending_notice}'
                     f'<p>仅 Keeper：{escape(entry.keeper_note)}</p>'
                     f'{"".join(forms)}</details>')
    return intro + "".join(cards) + '</section>'
