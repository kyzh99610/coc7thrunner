from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.api.web_companion_care import render_companion_care
from coc_runner.api.web_npc_midway import midway_field, render_midway
from coc_runner.domain.companion_care import CompanionCare
from coc_runner.domain.check_difficulty import difficulty_label, difficulty_target, investigation_roll_note
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_attitude import npc_attitude_text
from coc_runner.domain.npc_conversation import NpcConversationRecord, STATUS_LABELS
from coc_runner.domain.npc_investigation import (
    MAX_NPC_INVESTIGATIONS, MAX_REPLY_DELAY, NpcInvestigation, NpcInvestigationPlan, NpcInvestigationSpec,
    investigation_branch_blocker, investigation_briefing, investigation_promise_blocker, next_investigation_pause,
    npc_investigation_is_due,
)
from coc_runner.domain.world_time import MINUTES_PER_DAY, format_elapsed_minutes, format_world_time


BRANCH_LABELS = {"met": "达到难度后", "missed": "没掷过的话", "either": "掷完骰就行，成败都可以"}


def _clock(snapshot: Mapping[str, Any]) -> WorldTimeState | None:
    value = (snapshot.get("canonical_state") or {}).get("world_time_state")
    return WorldTimeState.model_validate(value) if value else None


def departure_warnings(session: SessionState) -> dict[str, str]:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not clock or not clock.clock_configured:
        return {}
    return {
        npc: f"离开会暂停查访，还需 {format_elapsed_minutes(task.due_elapsed - clock.elapsed_minutes_total)}，回到原地后可续办。"
        for npc, task in session.active_npc_searches.items() if not npc_investigation_is_due(clock, task)
    }


def npc_investigation_attention(snapshot: Mapping[str, Any]) -> int:
    if snapshot.get("status") not in {"active", "paused"} or not snapshot.get("npc_investigations"):
        return 0
    clock = _clock(snapshot)
    return sum((task.status == "rolled" and not task.letter and not task.seek and not task.awaiting_reply(clock))
               or npc_investigation_is_due(clock, task)
               or task.can_send_midway(clock)
               or bool(task.midway_receipt and task.midway_receipt.has_pending)
               or (task.status == "suspended" and snapshot.get("resume_blockers", {}).get(task.task_id, True) is None)
               for task in map(NpcInvestigation.model_validate, snapshot["npc_investigations"]))


def render_npc_investigation_notice(count: int, agenda: Mapping[str, Any] | None = None) -> str:
    ready = sum(row["priority"] and not row["blocker"] for row in (agenda or {}).values())
    notice = (f'<p>{count} 件查访等你处理。 '
              '<a href="#keeper-npc-investigation">看分头调查</a></p>') if count else ""
    if ready:
        notice += f'<p>{ready} 件急事可以出发了。<a href="#keeper-npc-agenda">看同伴安排</a></p>'
    return f'<aside class="surface" role="status">{notice}</aside>' if notice else ""


def render_investigation_clock_hint(snapshot: Mapping[str, Any]) -> str:
    """Surface the nearest decision before the Keeper advances the shared clock."""
    clock = _clock(snapshot)
    if not clock or not clock.clock_configured or snapshot.get("status") not in {"active", "paused"}:
        return ""
    plans = [NpcInvestigationPlan.model_validate(row)
             for row in (snapshot.get("scenario") or {}).get("npc_investigation_plans") or []]
    tasks = [NpcInvestigation.model_validate(row) for row in snapshot.get("npc_investigations") or []]
    registered = {task.source_plan_id: task for task in tasks if task.source_plan_id}
    names = {p.plan_id: p.title for p in plans}
    now = clock.elapsed_minutes_total
    points: list[tuple[int, str, str, str]] = []
    for plan in plans:
        if plan.plan_id in registered or investigation_branch_blocker(plan, registered, clock=clock):
            continue
        target = f"npc-plan-{plan.plan_id}"
        if plan.earliest_start and plan.earliest_start != plan.latest_start and plan.earliest_start.elapsed_at(clock) > now:
            points.append((plan.earliest_start.elapsed_at(clock), target, plan.title, "最早出发"))
        if plan.latest_start and plan.latest_start.elapsed_at(clock) >= now:
            label = "只能这时出发" if plan.earliest_start == plan.latest_start else "最晚出发"
            points.append((plan.latest_start.elapsed_at(clock), target, plan.title, label))
    for task in tasks:
        title = names.get(task.source_plan_id or "", "临场查访")
        points.extend((at, task.task_id, title, label) for at, label in task.timing_points(now))
    priority = snapshot.get("npc_priority_stop", {})
    if priority and not any(at == now + priority["minutes"] for at, *_ in points):
        points.append((now + priority["minutes"], "keeper-npc-agenda", priority["title"], priority["reason"]))
    due = sum(at <= now for at, *_ in points)
    hint = (f'<p class="helper"><a href="#keeper-npc-investigation">{due} 件查访到时间了，或快来不及了</a>。</p>'
            if due else "")
    if any(t.midway_receipt and t.midway_receipt.has_pending and t.status == "pending"
           and t.in_midway_window(now) for t in tasks):
        hint += ('<p class="helper"><a href="#keeper-npc-investigation">还有调查员的回信没处理</a>。'
                 '要让他收到，得赶在查访结束之前。</p>')
    joint_ids = snapshot.get("joint_search_ids", ())
    if any(t.source_plan_id in joint_ids and t.status == "pending" and t.due_elapsed == now for t in tasks):
        hint += ('<p class="helper">几条线都到时间了。想同时揭晓，先'
                 '<a href="#keeper-manual-narration">看在场小组决定</a>。</p>')
    nearest = min((at for at, *_ in points if at > now), default=None)
    if nearest is None:
        return hint
    days, minute = divmod(clock.minute_of_day + nearest - now, MINUTES_PER_DAY)
    when = format_world_time(game_day=clock.game_day + days, minute_of_day=minute)
    links = "、".join(f'<a href="#{anchor}">{escape(title)} · {label}</a>'
                     for at, anchor, title, label in points if at == nearest)
    if priority.get("minutes") == nearest - now:
        note = '这是你<a href="#keeper-npc-agenda">记着先办的事</a>。'
    elif nearest - now in (snapshot.get("joint_pause_minutes"), next_investigation_pause(clock, tasks)):
        note = "别直接走过去，会错过。"
    else:
        note = ""
    return (hint + f'<p class="helper">{when}（{format_elapsed_minutes(nearest - now)}后）：{links}。{note}</p>')


def _progress_row(task: NpcInvestigation, now: int, name: str, label: str) -> tuple[int, str]:
    at, step = next(task.timing_points(now), (now, ""))
    minutes = task.worked_minutes(now)
    detail = " · 途中已报信" if task.midway_receipt else ""
    if at > now:
        detail += f'<br>{format_elapsed_minutes(at - now)}后{step}'
    row = (f'<li style="margin-bottom:0.8rem"><a href="#{task.task_id}">{escape(name)}</a>'
           f'<div class="meta-line">{label}{detail}</div>'
           f'<div style="display:flex;align-items:center;gap:0.5rem">'
           f'<progress aria-label="{escape(name)}的查访用时" value="{minutes}" max="{task.duration_minutes}" '
           f'style="flex:1;min-width:0;accent-color:var(--accent-2)"></progress>'
           f'<span style="white-space:nowrap">{minutes}/{task.duration_minutes} 分钟</span></div></li>')
    return at, row


def _options(values: Mapping[str, str], selected: str) -> str:
    return "".join(f'<option value="{escape(key, quote=True)}" {"selected" if key == selected else ""}>'
                   f'{escape(label)}</option>' for key, label in values.items())


_CONFIRMED = '<input type="hidden" name="confirmed" value="true" />'


def _dice_note(modifier: int) -> str:
    return f" · {abs(modifier)} 个{'奖励骰' if modifier > 0 else '惩罚骰'}" if modifier else ""


def _check_parameters(spec: NpcInvestigationSpec) -> str:
    note = (investigation_roll_note(spec.investigation_rule, spec.roll.total if spec.roll else None)
            if isinstance(spec, NpcInvestigation) else "")
    delay = f' · 办完后等回信 {format_elapsed_minutes(spec.reply_delay_minutes)}' if spec.reply_delay_minutes else ""
    adjustment = ""
    if isinstance(spec, NpcInvestigation) and spec.effective_modifier != spec.dice_modifier:
        adjustment = "（用上回信，多 1 个奖励骰）"
    return (f'{spec.duration_minutes} 分钟{delay} · {escape(spec.skill)} {spec.skill_value} · '
            f'{difficulty_label(spec.difficulty)}（{difficulty_target(spec.skill_value, spec.difficulty)} 以内）'
            + _dice_note(spec.dice_modifier) + adjustment + (f' · {note}' if note else ''))


def briefing_options(paths: tuple[tuple[str, ...], ...], titles: Mapping[str, str]) -> str:
    return " 或 ".join(" + ".join(f'「{escape(titles[key])}」' for key in path) for path in paths)


def render_npc_investigation_plan(
    plan: NpcInvestigationPlan, *, npcs: Mapping[str, str], place: str, clue: str | None, titles: Mapping[str, str],
    clue_titles: Mapping[str, str], clock: WorldTimeState | None = None,
) -> str:
    npc = npcs[plan.npc_id]
    condition = '<li>要他当面亲口答应，光有好感不算。</li>' if plan.requires_witnessed_promise else ""
    if plan.partner_id:
        condition += f'<li>{escape(npcs[plan.partner_id])}一起去。两人都要在那里，谁先走了就停下。</li>'
    if plan.briefing_paths:
        condition += f'<li>出发前要给{escape(npc)}看{briefing_options(plan.briefing_paths, clue_titles)}。</li>'
    replies = ""
    if plan.ready_reply:
        replies = ('<details><summary>他会怎么回答</summary>'
                   f'<p>还没看过材料：{escape(plan.guarded_reply)}</p><p>看过之后：{escape(plan.ready_reply)}</p></details>')
    if plan.approach:
        stance = plan.approach.personal_stance
        if plan.personal_invitation:
            extra = '、也给他看过材料' if plan.briefing_paths else ''
            condition += (f'<li>{plan.approach.wait_minutes} 分钟后，他会私下找一个守过约{extra}的调查员。对方接了话才算答应')
        else:
            condition += f'<li>看过材料 {plan.approach.wait_minutes} 分钟后，他可能私下找给他看的人'
        condition += (f'，只找他「{escape(stance)}」的人' if stance else '') + '。</li>'
    if plan.midway_message:
        replies += (f'<details><summary>走了 {plan.halfway_minutes} 分钟后能捎句话回来</summary>'
                    f'<blockquote>{escape(plan.midway_message)}</blockquote></details>')
    route = ""
    if plan.previous_plan_id and plan.after_result:
        prior = escape(titles[plan.previous_plan_id])
        route = f'<li>在「{prior}」之后（{BRANCH_LABELS[plan.after_result]}）。</li>'
    bounds = [f"{label} {point.label(clock)}" for label, point in
              (("最早", plan.earliest_start), ("最晚", plan.latest_start)) if point]
    window = f'<li>出发时间：{"，".join(bounds)}。</li>' if bounds else ""
    conditions = f'<ul class="meta-list">{route}{window}{condition}</ul>' if route or window or condition else ""
    return (f'<p class="meta-line">{escape(npc)} · {escape(place)} · {_check_parameters(plan)}'
            f'{f" · 可能查到「{escape(clue)}」" if clue else ""}</p>'
            f'<p class="keeper-only">{escape(plan.assignment)}</p>{conditions}{replies}')


def _promise_link(record: NpcConversationRecord) -> str:
    return (f'<p><a href="#npc-conversation-{escape(record.record_id, quote=True)}">看原约定与跟进</a>'
            f' · {STATUS_LABELS[record.status]}</p>'
            f'<blockquote style="margin-inline:0;overflow-wrap:anywhere">{escape(record.text)}</blockquote>')


def _priority_form(action: str, hidden: str, previous: str | None, selected: bool) -> str:
    step = "unprioritize" if selected else "prioritize"
    button = "不提醒了" if selected else f"换成先办这件（现在是「{escape(previous)}」）" if previous else "记着先办这件"
    return (f'<form method="post" action="{action}/{step}">{hidden}{_CONFIRMED}'
            f'<button class="button-button ghost" type="submit">{button}</button></form>')


def _favor_links(snapshot: Mapping[str, Any]) -> dict[str, str]:
    people = {row["actor_id"]: row["display_name"] for row in snapshot.get("participants") or []}
    accepted = {r["record_id"]: r for r in snapshot.get("npc_conversations") or [] if r["status"] == "open"}
    links = {}
    for event in snapshot.get("timeline") or []:
        choice = event.get("npc_search_choice") or {}
        if record := accepted.get(choice.get("favor_record_id")):
            actor = record["heard_by_actor_ids"][0]
            links[choice["plan_id"]] = (
                f'<p>私下委托人：<a href="#npc-conversation-{escape(record["record_id"])}">'
                f'{escape(people[actor])} · 看原答复</a>。</p>'
            )
    return links


def _agenda(
    rows: Mapping[str, Any], plans: Mapping[str, NpcInvestigationPlan], npcs: Mapping[str, str],
    scenes: Mapping[str, Any], *, prefix: str, hidden: str, favors: Mapping[str, str],
) -> str:
    if not rows:
        return ""
    items = []
    for plan_id, row in rows.items():
        plan = plans[plan_id]
        name = npcs[plan.npc_id]
        title = plan.title if plan.title.startswith(name) else f"{name} · {plan.title}"
        pair = f'和{escape(npcs[plan.partner_id])}一起' if plan.partner_id else ''
        status = f'<strong>{escape(row["blocker"])}</strong>' if row["blocker"] else ""
        select = ("" if row["blocker"] else
                  f'<label class="checkbox-line"><input type="checkbox" name="assign__{escape(plan_id)}" value="true" />'
                  f'让{escape(name)}{pair}出发</label>')
        items.append(f'<li><a href="#npc-plan-{escape(plan_id)}">{escape(title)}</a>'
                     f'<div>{escape(scenes[plan.scene_id]["title"])} · {format_elapsed_minutes(plan.duration_minutes)}'
                     f' · {escape(row["reason"])}</div>{status}'
                     f'{favors.get(plan_id, "")}'
                     f'<details><summary>看安排与检定</summary><p>{escape(plan.assignment)}</p>'
                     f'<p>{_check_parameters(plan)}</p></details>{select}</li>')
    choices = '<ul class="assignment-list">' + "".join(items) + '</ul>'
    if any(not row["blocker"] for row in rows.values()):
        choices = (f'<form class="form-stack" method="post" action="{prefix}/dispatch" data-npc-dispatch>'
                   + hidden + choices + _CONFIRMED
                   + '<button class="button-button" type="submit">选中的人出发</button></form>')
    return ('<section id="keeper-npc-agenda" aria-label="记着先办的事" style="overflow-wrap:anywhere"><h4>记着先办的事</h4>'
            + choices + '</section>')


def _prepared_cards(
    plans: Mapping[str, NpcInvestigationPlan], used: Mapping[str, NpcInvestigation], *, prefix: str, hidden: str,
    clock: WorldTimeState | None, can_start: bool, placed: dict[str, str], runtime: Mapping[str, Any], npcs: Mapping[str, str],
    scenes: Mapping[str, Any], clues: Mapping[str, Any], values: Mapping[str, str],
    promises: Mapping[str, NpcConversationRecord], notes: Mapping[str, list[str]], recovering: set[str],
    briefings: list[NpcConversationRecord], agenda: Mapping[str, Any], active: bool, partner_blocks: Mapping[str, str],
) -> str:
    if not plans:
        return ""
    titles = {key: plan.title for key, plan in plans.items()}
    clue_titles = {key: clue["title"] for key, clue in clues.items()}
    priorities = {plans[key].npc_id: key for key, row in agenda.items() if row["priority"]}
    cards = []
    for plan in plans.values():
        promise = promises.get(plan.plan_id)
        proof = investigation_briefing(plan, briefings)
        blocker = (plan.start_blocker(clock) or investigation_branch_blocker(plan, used, plans=plans, clock=clock)
                   or investigation_promise_blocker(plan, promise))
        if plan.plan_id in used:
            label = "已经去过了"
        elif plan.npc_id in recovering:
            label = "同伴在休息，或伤势还没处理"
        elif proof.missing:
            label = "要先给他看材料"
        elif blocker:
            label = blocker
        elif not can_start:
            label = "先设好剧情时间"
        elif runtime.get(plan.npc_id, {}).get("active_scene_id") != plan.scene_id:
            label = f"等{npcs[plan.npc_id]}到{scenes.get(plan.scene_id, {}).get('title', '那里')}"
        elif plan.npc_id not in placed:
            label = "他手上还有事"
        elif plan.plan_id in partner_blocks:
            label = partner_blocks[plan.plan_id]
        else:
            label = ""
        allowed = not label
        label = label or "可以出发"
        plan_id = quote(plan.plan_id, safe="")
        button = (
            f'<form method="post" action="{prefix}/{plan_id}/prepared" class="form-stack">{hidden}'
            + _CONFIRMED + f'<button type="submit" class="button-button">让{escape(npcs[plan.npc_id])}出发</button></form>'
            if allowed else ""
        )
        detail = render_npc_investigation_plan(
            plan, npcs=npcs, place=scenes.get(plan.scene_id, {}).get("title", "指定地点"),
            clue=clues.get(plan.clue_id, {}).get("title") if plan.clue_id else None, titles=titles, clock=clock,
            clue_titles=clue_titles,
        )
        for number, record_id in enumerate(proof.record_ids, start=1):
            detail += f'<p><a href="#npc-conversation-{escape(record_id)}">他看过材料了，看当时的对话{number if len(proof.record_ids) > 1 else ""}</a></p>'
        if proof.missing:
            if proof.record_ids:
                detail += f'<p>还差：{briefing_options(proof.missing, clue_titles)}。</p>'
            detail += '<p class="helper">玩家在行动里选「给他看」，你在回答时勾上「他看过了」就行。</p>'
        if not blocker and plan.plan_id not in used and runtime.get(plan.npc_id, {}).get("active_scene_id") != plan.scene_id:
            detail += f'<p><a href="#keeper-npc-card-{escape(plan.npc_id)}">去移动他</a></p>'
        if plan.partner_id and plan.plan_id not in used:
            detail += (f'<p><a href="#keeper-npc-card-{escape(plan.partner_id)}">'
                       f'看{escape(npcs[plan.partner_id])}在哪里</a></p>')
        if plan.requires_witnessed_promise:
            stance = runtime.get(plan.npc_id, {}).get("stance")
            if stance and stance != "neutral":
                detail += f'<p>他现在{escape(npc_attitude_text(stance))}。</p>'
            if reminders := notes.get(plan.npc_id):
                detail += f'<p class="keeper-only">{escape("；".join(reminders))}</p>'
            detail += (_promise_link(promise) if promise else
                       '<p class="helper">他答应了的话，<a href="#keeper-npc-conversations">记一个约定</a>，选这件事。</p>')
        opened = "open" if allowed or values.get("task_id") == plan.plan_id else ""
        if active and plan.plan_id not in used:
            prior = priorities.get(plan.npc_id)
            detail += _priority_form(f"{prefix}/{plan_id}", hidden, titles.get(prior or ""), prior == plan.plan_id)
        cards.append((not allowed, f'<details class="keeper-entry" id="npc-plan-{plan_id}" {opened}>'
                     f'<summary><strong>{escape(plan.title)}</strong><span class="tag{" success" if allowed else ""}">{escape(label)}</span></summary>'
                     f'<div class="keeper-entry-body">{detail}{button}</div></details>'))
    return '<h4>剧本里准备好的</h4>' + "".join(card for _, card in sorted(cards, key=lambda item: item[0]))


def _break_history(task: NpcInvestigation, clock: WorldTimeState | None) -> str:
    if not task.breaks or not clock:
        return ""

    def stamp(at: int) -> str:
        days, minute = divmod(clock.minute_of_day + at - clock.elapsed_minutes_total, MINUTES_PER_DAY)
        return format_world_time(game_day=clock.game_day + days, minute_of_day=minute)

    rows = []
    for gap in task.breaks:
        resumed = f'，{stamp(gap.resumed_at)} 续办' if gap.resumed_at is not None else ""
        rows.append(f'<li>{stamp(gap.stopped_at)} 暂停{resumed}：{escape(gap.reason)}</li>')
    opened = "open" if task.status == "suspended" else ""
    return (f'<details {opened}><summary>中间停过</summary>'
            f'<ul style="overflow-wrap:anywhere">{"".join(rows)}</ul></details>')


def _suspend_form(action: str, hidden: str, current: Mapping[str, str]) -> str:
    editing = current.get("step") == "suspend"
    reason = escape(current.get("reason", "")) if editing else ""
    return (f'<details {"open" if editing else ""}><summary>暂停，稍后接着查</summary>'
            f'<form method="post" action="{action}/suspend" class="form-stack" data-suspend-search>{hidden}'
            f'<label>为什么停（可以不写）<input name="reason" maxlength="300" value="{reason}" /></label>'
            '<p class="helper">查过的时间会留着。要接着查，得先回到那里。</p>'
            + _CONFIRMED + '<button type="submit" class="button-button secondary">停下</button></form></details>')


def _close_form(action: str, hidden: str, current: Mapping[str, str], *, withhold: bool = False) -> str:
    step = "withhold" if withhold else "cancel"
    summary, button = ("不告诉玩家", "只留给自己") if withhold else ("不查了", "取消查访")
    active = current.get("step") == step
    reason_value = escape(current.get("reason", ""), quote=True) if active else ""
    return (f'<details {"open" if active else ""}><summary>{summary}</summary>'
            f'<form method="post" action="{action}/{step}" class="form-stack">{hidden}'
            f'<label>为什么（可以不写）<input name="reason" maxlength="300" value="{reason_value}" /></label>'
            + _CONFIRMED + f'<button type="submit" class="button-button secondary">{button}</button></form></details>')


def render_reply_delay(field: str, value: str) -> str:
    return (f'<label>办完后还要等多久回信（分钟，可以不填）<input type="number" name="{escape(field)}" min="0" '
            f'max="{MAX_REPLY_DELAY}" value="{escape(value)}" placeholder="例如：1080 就是 18 小时" /></label>')


def _start_form(prefix: str, hidden: str, placed: dict[str, str], clues: dict[str, str], values: Mapping[str, str]) -> str:
    def value(key: str, default: str = "") -> str:
        return escape(values.get(key, default), quote=True)

    return (
        f'<details class="list-card" {"open" if values else ""}><summary>让一个人去查点什么</summary>'
        f'<form method="post" action="{prefix}/start" class="form-stack">{hidden}{_CONFIRMED}'
        '<div class="field-grid">'
        f'<label>谁去<select name="npc_id" required>{_options({"": "请选择", **placed}, values.get("npc_id", ""))}</select></label>'
        f'<label>要多久（分钟）<input type="number" name="duration_minutes" min="1" max="1440" value="{value("duration_minutes", "30")}" required /></label>'
        f'<label>可能查到<select name="clue_id">{_options({"": "没有指定的线索", **clues}, values.get("clue_id", ""))}</select></label></div>'
        f'<label>去做什么<textarea name="assignment" rows="2" maxlength="600" required>{value("assignment")}</textarea></label>'
        '<div class="field-grid">'
        f'<label>用什么技能<input name="skill" maxlength="80" value="{value("skill")}" required /></label>'
        f'<label>他的技能值<input type="number" name="skill_value" min="1" max="99" value="{value("skill_value")}" required /></label>'
        f'<label>难度<select name="difficulty">{_options({"regular": "常规", "hard": "困难", "extreme": "极难"}, values.get("difficulty", "regular"))}</select></label>'
        f'<label>奖励骰或惩罚骰<select name="dice_modifier">{_options({"0": "没有", "1": "1 个奖励骰", "2": "2 个奖励骰", "-1": "1 个惩罚骰", "-2": "2 个惩罚骰"}, values.get("dice_modifier", "0"))}</select></label></div>'
        f'<details{" open" if values.get("midway_message") or values.get("reply_delay_minutes") else ""}><summary>捎话和回信</summary>'
        + midway_field("midway_message", values.get("midway_message", ""))
        + render_reply_delay("reply_delay_minutes", values.get("reply_delay_minutes", ""))
        + '</details><button type="submit" class="button-button secondary">出发</button></form></details>'
    )


def _report_form(
    action: str, hidden: str, task: NpcInvestigation, snapshot: Mapping[str, Any], runtime: Mapping[str, Any],
    values: Mapping[str, str], clue: Mapping[str, Any] | None,
) -> str:
    audience = set(runtime.get("visible_to") or ()) if runtime.get("visibility_scope") == "shared_subset" else None
    attendance = snapshot.get("participant_attendance") or {}
    positions = snapshot.get("investigator_scenes") or {}
    default_scene = (snapshot.get("current_scene") or {}).get("scene_id")
    scenes = {s["scene_id"]: s["title"] for s in snapshot["scenario"].get("scenes") or []}
    meetings: dict[str, list[str]] = {}
    npc_scene = runtime.get("active_scene_id") if runtime.get("present_in_scene") else None
    busy = any(task.npc_id in (other["npc_id"], other.get("partner_id")) and other["status"] == "pending"
               for other in snapshot.get("npc_investigations") or [])
    labels = []
    if runtime.get("known_to_investigators"):
        for participant in snapshot.get("participants") or []:
            actor = participant["actor_id"]
            if (audience is not None and actor not in audience) or attendance.get(actor, {}).get("status") == "absent":
                continue
            field = f"recipient__{actor}"
            scene_id = positions.get(actor, {}).get("scene_id", default_scene)
            label = f'{participant["display_name"]} · {scenes.get(scene_id, "不知道在哪里")}'
            if npc_scene and npc_scene == scene_id:
                label += "（同一个地方）"
            elif npc_scene and scene_id in scenes:
                meetings.setdefault(scene_id, []).append(participant["display_name"])
            labels.append(f'<label class="checkbox-line"><input type="checkbox" name="{escape(field, quote=True)}" '
                          f'value="true" {"checked" if values.get(field) == "true" else ""} />{escape(label)}</label>')
    if not labels:
        return '<p>还没有调查员认识他，先介绍一下。</p>'
    options = {"": "请选择", "in_person": "当面说", "remote": "打电话、写信"}
    meeting = ""
    if meetings and busy:
        meeting = '<p class="helper">他手上还有事，赶不过来。</p>'
    elif meetings:
        for scene_id, names in meetings.items():
            options[f"rendezvous:{scene_id}"] = f'去{scenes[scene_id]}找{"、".join(names)}'
        meeting = (
            '<p class="helper">去找人的话，只勾那个地方的人。旁边认识他的人看得到他，听不到说什么。</p>'
        )
    share = ""
    if task.succeeded and clue:
        checked = "checked" if values.get("share_linked_clue") == "true" else ""
        share = (f'<label class="checkbox-line"><input type="checkbox" name="share_linked_clue" value="true" {checked} />'
                 f'把线索「{escape(clue["title"])}」也给他们</label>')
    fallback = ""
    if not task.succeeded:
        suggestion = f'<p class="keeper-only">{escape(str(clue["fail_forward_text"]))}</p>' if clue and clue.get("fail_forward_text") else ""
        fallback = f'<p>没查到。写下他看到的方向，或付出的代价。</p>{suggestion}'
    return (
        f'{fallback}<form method="post" action="{action}/report" class="form-stack">{hidden}{_CONFIRMED}'
        f'<label>怎么告诉他们<select name="delivery" required>{_options(options, values.get("delivery", ""))}</select></label>'
        f'{meeting}'
        f'<fieldset><legend>告诉谁</legend>{"".join(labels)}</fieldset>'
        f'<label>他怎么说<textarea name="narration" maxlength="1200" rows="3" required>{escape(values.get("narration", ""))}</textarea></label>'
        '<label class="checkbox-line"><input type="checkbox" name="record_statement" value="true" '
        f'{"checked" if values.get("record_statement") == "true" else ""} />'
        '这是他的原话，玩家以后可以追问（最多 600 字）</label>'
        + share + '<button type="submit" class="button-button">告诉他们</button></form>'
    )


def render_keeper_npc_investigations(
    session_id: str, snapshot: Mapping[str, Any], *, operator_id: str, values: Mapping[str, str] | None,
) -> str:
    scenario = snapshot.get("scenario") or {}
    npcs = {row["npc_id"]: row["name"] for row in scenario.get("npcs") or []}
    if not npcs:
        return ""
    runtime = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    scenes = {row["scene_id"]: row for row in scenario.get("scenes") or []}
    clues = {row["clue_id"]: row for row in scenario.get("clues") or []}
    clock = _clock(snapshot)
    active = snapshot.get("status") in {"active", "paused"}
    version = int(snapshot.get("state_version") or 0)
    prefix = f'/app/sessions/{quote(session_id, safe="")}/keeper/npc-investigation'
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />'
              f'<input type="hidden" name="expected_state_version" value="{version}" />')
    values = values or {}
    tasks = [NpcInvestigation.model_validate(row) for row in snapshot.get("npc_investigations") or []]
    favors = _favor_links(snapshot)
    plans = [NpcInvestigationPlan.model_validate(row) for row in scenario.get("npc_investigation_plans") or []]
    plans_by_id = {plan.plan_id: plan for plan in plans}
    registered = {task.source_plan_id: task for task in tasks if task.source_plan_id}
    promises = {row["investigation_plan_id"]: NpcConversationRecord.model_validate(row)
                for row in snapshot.get("npc_conversations") or []
                if row.get("investigation_plan_id")}
    notes = {row["npc_id"]: row.get("keeper_notes") or [] for row in scenario.get("npcs") or []}
    pending_npcs = {npc for task in tasks if task.status == "pending" for npc in task.npc_ids}
    care = CompanionCare.model_validate(snapshot["companion_care"]) if snapshot.get("companion_care") else None
    recovering = {key for key, condition in care.conditions.items()
                  if not clock or condition.unavailable(clock.elapsed_minutes_total)} if care else set()
    placed = {npc: f'{name} · {scenes[runtime[npc]["active_scene_id"]]["title"]}' for npc, name in npcs.items()
              if npc in runtime and runtime[npc].get("active_scene_id") in scenes and npc not in pending_npcs
              and runtime[npc].get("combat_status") != "defeated" and npc not in recovering}
    labels = {"rolled": "查完了，还没说", "reported": "说过了", "cancelled": "已取消", "withheld": "没告诉玩家",
              "suspended": "已暂停"}
    statements = {r["source_event_id"]: r["record_id"] for r in snapshot.get("npc_conversations") or []
                  if r.get("report_delivery")}
    outcomes = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
                "success": "普通成功", "failure": "失败", "fumble": "大失败"}
    cards = []
    progress = []
    for task in reversed(tasks):
        due = npc_investigation_is_due(clock, task)
        label = labels.get(task.status, "到时间了" if due else "调查中")
        waiting = task.status == "rolled" and task.awaiting_reply(clock)
        if task.status == "rolled" and task.reply_delay_minutes:
            label = "等待回信" if waiting else "回信到了"
        plan = plans_by_id.get(task.source_plan_id or "")
        promise = promises.get(task.source_plan_id or "")
        blocker = investigation_promise_blocker(plan, promise) if plan and task.status in {"pending", "rolled"} else None
        if task.npc_id in recovering and task.status in {"pending", "rolled"} and not task.letter:
            blocker = "他在休息，或伤势还没处理"
            label = "因伤停下了"
        elif blocker:
            label = "约定变了，停下了"
        elif task.task_id in snapshot.get("active_partner_blockers", {}):
            blocker = snapshot["active_partner_blockers"][task.task_id]
            label = "搭档不在，停下了"
        current = values if values.get("task_id") == task.task_id else {}
        clue = clues.get(task.clue_id) if task.clue_id else None
        action = f"{prefix}/{task.task_id}"
        midway = task.can_send_midway(clock)
        if midway and not blocker:
            label = "能捎句话回来"
        at = format_world_time(game_day=task.due_day, minute_of_day=task.due_minute)
        if task.status == "suspended" and clock:
            remaining = format_elapsed_minutes(task.duration_minutes - task.worked_minutes(clock.elapsed_minutes_total))
            at = f"还需 {remaining}"
        elif task.status == "cancelled" and task.breaks:
            at = "不再计时"
        if task.status == "rolled" and task.reply_delay_minutes:
            at = task.reply_label()
        place = scenes.get(task.scene_id, {}).get("title", "原调查地点")
        task_info = (f'<p>{escape(place)} · {_check_parameters(task)}</p>'
                     f'<p class="keeper-only">{escape(task.assignment)}</p>')
        task_info += _break_history(task, clock)
        if task.partner_id:
            task_info += (f'<p>和<a href="#keeper-npc-card-{escape(task.partner_id)}">{escape(npcs[task.partner_id])}</a>一起。</p>')
        if task.reply_delay_minutes and task.status not in {"cancelled", "suspended"}:
            task_info += f'<p>预计回信：{task.reply_label()}。</p>'
            if waiting and clock:
                left = format_elapsed_minutes(task.reply_elapsed - clock.elapsed_minutes_total)
                task_info += f'<p>还要等 {left}。</p>'
        task_info += favors.get(task.source_plan_id or "", "")
        if promise:
            task_info += _promise_link(promise)
        task_info += render_midway(task, snapshot, clock, action=action, hidden=hidden, current=current,
                                   enabled=active and task.status == "pending" and not blocker)
        if record_id := statements.get(task.report_event_id):
            task_info += f'<p><a href="#npc-conversation-{escape(record_id, quote=True)}">看原话</a></p>'
        if blocker:
            task_info += f'<p>{escape(blocker)}。</p>'
        if task.roll:
            task_info += (f'<p>骰点 {task.roll.total} · {outcomes[task.roll.outcome.value]} · '
                          f'{"达到难度" if task.succeeded else "未达到难度"}</p>')
            if plan and not waiting:
                next_steps = [
                    f'<a href="#npc-plan-{quote(step.plan_id, safe="")}">{escape(step.title)}</a>'
                    for step in plans if step.previous_plan_id == plan.plan_id
                    and step.plan_id not in registered and not investigation_branch_blocker(step, registered, clock=clock)
                    and not step.start_blocker(clock)
                ]
                if next_steps:
                    task_info += ('<p>后续方向：' + "、".join(next_steps)
                                  + '。等他到场再记录，不用先公开查到了什么。</p>')
        if active and task.status == "pending":
            if not due and clock and clock.clock_configured:
                task_info += _suspend_form(action, hidden, current)
            if due and not blocker:
                task_info += (f'<form method="post" action="{action}/roll" class="form-stack">{hidden}'
                              + _CONFIRMED + '<button type="submit" class="button-button">查完了，掷骰</button></form>')
            task_info += _close_form(action, hidden, current)
        if active and task.status == "suspended":
            reason = snapshot.get("resume_blockers", {}).get(task.task_id, "请刷新后看看同伴。")
            if reason:
                task_info += (f'<p>{escape(reason)} '
                              f'<a href="#keeper-npc-card-{escape(task.npc_id)}">看他在哪里</a></p>')
            else:
                task_info += (f'<form method="post" action="{action}/resume" class="form-stack" data-resume-search>{hidden}'
                              + _CONFIRMED + f'<button type="submit" class="button-button">接着查（{at}）</button></form>')
            task_info += _close_form(action, hidden, current)
        if task.letter:
            label = "留了信，等他来取" if task.status == "rolled" else "信取走了"
        task_info += (snapshot.get("npc_letter_controls") or {}).get(task.task_id, "")
        task_info += (snapshot.get("npc_visit_controls") or {}).get(task.task_id, "")
        if task.seek:
            label = ("说过了" if task.status == "reported" else
                     "等他回应" if task.seek.invitation else "在找人")
        if active and task.status == "rolled" and not waiting and not task.letter and not task.seek:
            if not blocker:
                report_values = current if current.get("step") == "report" else {}
                task_info += _report_form(action, hidden, task, snapshot, runtime.get(task.npc_id, {}), report_values, clue)
            task_info += _close_form(action, hidden, current, withhold=True)
        correspondence = task.midway_receipt
        show_replies = False
        if active and correspondence and correspondence.replies:
            if correspondence.has_pending:
                label += "，有回信"
            elif task.status == "pending":
                label += "，回信看过了"
            show_replies = correspondence.has_pending or task.status == "pending"
        opened = "open" if current or show_replies or (active and (midway or due or task.status in {"rolled", "suspended"})) else ""
        title = plan.title if plan else None
        npc_name = npcs.get(task.npc_id, "他")
        name = npc_name
        if title:
            name = title if title.startswith(npc_name) else f"{npc_name} · {title}"
        if active and clock and clock.clock_configured and task.status in {"pending", "rolled", "suspended"}:
            progress.append(_progress_row(task, clock.elapsed_minutes_total, name, label))
        cards.append(f'<details class="keeper-entry" id="{task.task_id}" {opened}>'
                     f'<summary><strong>{escape(name)}</strong><span class="helper">{escape(at)}</span><span class="tag">{label}</span></summary>'
                     f'<div class="keeper-entry-body">{task_info}</div></details>')
    start = ""
    can_start = bool(active and clock and clock.clock_configured and len(tasks) < MAX_NPC_INVESTIGATIONS)
    if can_start and placed:
        clue_places: dict[str, list[str]] = {}
        for scene_id in dict.fromkeys(runtime[npc]["active_scene_id"] for npc in placed):
            for clue_id in scenes[scene_id].get("linked_clue_ids") or []:
                if clue_id in clues:
                    clue_places.setdefault(clue_id, []).append(scenes[scene_id]["title"])
        clue_options = {key: f'{clues[key]["title"]} · {" / ".join(places)}' for key, places in clue_places.items()}
        start = _start_form(prefix, hidden, placed, clue_options, values if values.get("step") == "start" else {})
    elif can_start:
        start = '<p class="helper">现在没有人能出去查。先在上面的「登场人物」里给他安排一个地点。</p>'
    elif active and len(tasks) < MAX_NPC_INVESTIGATIONS:
        start = '<p class="helper">先<a href="#keeper-world-time">设好剧情时间</a>，再让人出去查。每人一次只能查一件事。</p>'
    agenda = snapshot.get("npc_search_agenda", {}) if active else {}
    prepared = _prepared_cards(plans_by_id, registered, clock=clock, prefix=prefix, hidden=hidden, can_start=can_start, placed=placed,
                               agenda=agenda, active=active, partner_blocks=snapshot.get("npc_partner_blockers", {}),
                               runtime=runtime, npcs=npcs, scenes=scenes, clues=clues, values=values,
                               promises=promises, notes=notes, recovering=recovering,
                               briefings=[NpcConversationRecord.model_validate(row)
                                          for row in snapshot.get("npc_conversations") or [] if row.get("briefed_clue_id")])
    suggestion = (scenario.get("authoring_source") or {}).get("suggested_companion_rest") or ""
    panel = render_companion_care(care, suggestion, clock, prefix=prefix, hidden=hidden, active=active)
    timeline = ""
    if progress:
        timeline = ('<nav aria-label="正在外面查的"><h4>正在外面查的</h4><ol>'
                    + "".join(row for _, row in sorted(progress, key=lambda item: item[0]))
                    + '</ol><a href="#keeper-world-time">推进时间</a></nav>')
    return (panel + '<section id="keeper-npc-investigation">' + timeline + _agenda(agenda, plans_by_id, npcs, scenes, prefix=prefix, hidden=hidden, favors=favors)
            + "".join(cards) + prepared + start + '</section>')
