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
from coc_runner.domain.npc_conversation import NpcConversationRecord, STATUS_LABELS
from coc_runner.domain.npc_investigation import (
    MAX_NPC_INVESTIGATIONS, MAX_REPLY_DELAY, NpcInvestigation, NpcInvestigationPlan, NpcInvestigationSpec,
    investigation_branch_blocker, investigation_briefing, investigation_promise_blocker, next_investigation_pause,
    npc_investigation_is_due,
)
from coc_runner.domain.world_time import MINUTES_PER_DAY, format_elapsed_minutes, format_world_time


BRANCH_LABELS = {"met": "达到难度后", "missed": "未达到难度后", "either": "检定结算后，不限成败"}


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
    notice = (f'<p>{count} 项 NPC 调查待核对：续办、中途报信、回信、结算或回报。 '
              '<a href="#keeper-npc-investigation">核对分头调查</a></p>') if count else ""
    if ready:
        notice += f'<p>{ready} 项优先待办可以出发。<a href="#keeper-npc-agenda">核对同伴安排</a></p>'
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
            label = "仅此时可出发" if plan.earliest_start == plan.latest_start else "最晚出发"
            points.append((plan.latest_start.elapsed_at(clock), target, plan.title, label))
    for task in tasks:
        title = names.get(task.source_plan_id or "", "临场查访")
        points.extend((at, task.task_id, title, label) for at, label in task.timing_points(now))
    priority = snapshot.get("npc_priority_stop", {})
    if priority and not any(at == now + priority["minutes"] for at, *_ in points):
        points.append((now + priority["minutes"], "keeper-npc-agenda", priority["title"], priority["reason"]))
    due = sum(at <= now for at, *_ in points)
    hint = (f'<p class="helper"><a href="#keeper-npc-investigation">{due} 项查访已到点或即将截止</a>，'
            '请先核对。</p>' if due else "")
    if any(t.midway_receipt and t.midway_receipt.has_pending and t.status == "pending"
           and t.in_midway_window(now) for t in tasks):
        hint += ('<p class="helper"><a href="#keeper-npc-investigation">还有调查员的回信待裁定</a>。'
                 '若要送达，请在推进到查访结束前处理。</p>')
    joint_ids = snapshot.get("joint_search_ids", ())
    if any(t.source_plan_id in joint_ids and t.status == "pending" and t.due_elapsed == now for t in tasks):
        hint += ('<p class="helper">多线协同已到点：若要同步，请在结算或继续推进前'
                 '<a href="#keeper-beat-outcomes">核对现场小组决定</a>。</p>')
    nearest = min((at for at, *_ in points if at > now), default=None)
    if nearest is None:
        return hint
    days, minute = divmod(clock.minute_of_day + nearest - now, MINUTES_PER_DAY)
    when = format_world_time(game_day=clock.game_day + days, minute_of_day=minute)
    links = "、".join(f'<a href="#{anchor}">{escape(title)} · {label}</a>'
                     for at, anchor, title, label in points if at == nearest)
    if priority.get("minutes") == nearest - now:
        note = '按计划推进会在这里停下，<a href="#keeper-npc-agenda">核对优先待办</a>；不会自动派人。'
    elif snapshot.get("joint_pause_minutes") == nearest - now:
        note = "按计划推进会在多线协同时刻停下；直接推进可能错过同步。"
    elif next_investigation_pause(clock, tasks) == nearest - now:
        note = "按计划推进会在这里停下；直接推进可能错过报信。"
    else:
        note = "仅提醒，不会自动停表。"
    return (hint + f'<p class="helper">查访提醒 · {when}（还差 {format_elapsed_minutes(nearest - now)}）：'
            f'{links}。{note}</p>')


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
           f'style="flex:1;min-width:0;accent-color:#235f59"></progress>'
           f'<span style="white-space:nowrap">{minutes}/{task.duration_minutes} 分钟</span></div></li>')
    return at, row


def _options(values: Mapping[str, str], selected: str) -> str:
    return "".join(f'<option value="{escape(key, quote=True)}" {"selected" if key == selected else ""}>'
                   f'{escape(label)}</option>' for key, label in values.items())


def _confirm(label: str) -> str:
    return f'<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required />{label}</label>'


def _check_parameters(spec: NpcInvestigationSpec) -> str:
    note = (investigation_roll_note(spec.investigation_rule, spec.roll.total if spec.roll else None)
            if isinstance(spec, NpcInvestigation) else "")
    delay = f' · 办完后等回信 {format_elapsed_minutes(spec.reply_delay_minutes)}' if spec.reply_delay_minutes else ""
    adjustment = ""
    if isinstance(spec, NpcInvestigation) and spec.effective_modifier != spec.dice_modifier:
        adjustment = f' → {spec.effective_modifier:+}（采纳回信，奖励一骰）'
    return (f'{spec.duration_minutes} 分钟{delay} · {escape(spec.skill)} {spec.skill_value} · '
            f'{difficulty_label(spec.difficulty)}（阈值 {difficulty_target(spec.skill_value, spec.difficulty)}） · '
            f'净奖惩骰 {spec.dice_modifier:+}{adjustment}' + (f' · {note}' if note else ''))


def briefing_options(paths: tuple[tuple[str, ...], ...], titles: Mapping[str, str]) -> str:
    return " 或 ".join(" + ".join(f'「{escape(titles[key])}」' for key in path) for path in paths)


def render_npc_investigation_plan(
    plan: NpcInvestigationPlan, *, npcs: Mapping[str, str], place: str, clue: str | None, titles: Mapping[str, str],
    clue_titles: Mapping[str, str], clock: WorldTimeState | None = None,
) -> str:
    npc = npcs[plan.npc_id]
    condition = '<p>须当面约定：本人须在本场向调查员明确答应此事。好感与社交检定不能代替约定。</p>' if plan.requires_witnessed_promise else ""
    if plan.partner_id:
        condition += (f'<p><strong>双人查访 · {escape(npcs[plan.partner_id])}协作</strong>。两人都要在场，'
                      f'任一人提前离开就暂停。只由{escape(npc)}检定和回报。</p>')
    if plan.briefing_paths:
        condition += f'<p>出发前须向{escape(npc)}当面出示{briefing_options(plan.briefing_paths, clue_titles)}。</p>'
    if plan.ready_reply:
        condition += ('<details><summary>仅 Keeper · 交涉备选回答</summary>'
                      f'<p>材料不足：{escape(plan.guarded_reply)}</p><p>材料齐备：{escape(plan.ready_reply)}</p></details>')
    if plan.approach:
        stance = plan.approach.personal_stance
        if plan.personal_invitation:
            extra = '并亲自出示过齐备组合中的材料' if plan.briefing_paths else ''
            condition += (f'<p>只找本案中向此人兑现过私约{extra}的调查员。'
                          f'条件满足后等 {plan.approach.wait_minutes} 分钟，再核对「NPC 主动搭话」。'
                          '等本人在此地引用邀约私下回应，才可另记人物答应查访。')
        else:
            condition += f'<p>看齐材料 {plan.approach.wait_minutes} 分钟后，可主动找出示者私下交谈。'
        condition += (f'仅对个人态度为「{escape(stance)}」的人。' if stance else '') + '</p>'
    if plan.midway_message:
        condition += (f'<details><summary>出发 {plan.halfway_minutes} 分钟后可报信 · 仅主持人</summary>'
                      f'<blockquote>{escape(plan.midway_message)}</blockquote></details>')
    route = ""
    if plan.previous_plan_id and plan.after_result:
        prior = escape(titles[plan.previous_plan_id])
        route = f'<p><strong>接续「{prior}」</strong> · {BRANCH_LABELS[plan.after_result]}</p>'
    bounds = [f"{label} {point.label(clock)}" for label, point in
              (("最早", plan.earliest_start), ("最晚", plan.latest_start)) if point]
    window = f'<p>出发时段：{"，".join(bounds)}（含当分钟）</p>' if bounds else ""
    return (f'{route}{window}<p>{escape(npc)} · {escape(place)} · {_check_parameters(plan)}</p>'
            f'<p>关联线索：{escape(clue or "无，按实际情况回报")}</p>'
            f'<p>仅 Keeper：{escape(plan.assignment)}</p>{condition}')


def _promise_link(record: NpcConversationRecord) -> str:
    return (f'<p><a href="#npc-conversation-{escape(record.record_id, quote=True)}">核对原约定与跟进</a>'
            f' · {STATUS_LABELS[record.status]}</p>'
            f'<blockquote style="margin-inline:0;overflow-wrap:anywhere">{escape(record.text)}</blockquote>')


def _priority_form(action: str, hidden: str, previous: str | None, selected: bool) -> str:
    step = "unprioritize" if selected else "prioritize"
    button = "撤下优先待办" if selected else "设为优先待办"
    note = f"替换「{escape(previous)}」" if previous and not selected else "调整待办与计时提醒"
    return (f'<details><summary>{button}</summary>'
            f'<form class="form-stack" method="post" action="{action}/{step}">{hidden}'
            + _confirm(f"{note}，不代表同伴已答应或出发")
            + f'<button class="button-button secondary" type="submit">{button}</button></form></details>')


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
                f'{escape(people[actor])} · 核对原答复</a>。回报前另行确认听众。</p>'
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
                     f'<details><summary>核对安排与检定</summary><p>{escape(plan.assignment)}</p>'
                     f'<p>{_check_parameters(plan)}</p></details>{select}</li>')
    choices = '<ul class="assignment-list">' + "".join(items) + '</ul>'
    if any(not row["blocker"] for row in rows.values()):
        choices = (f'<form class="form-stack" method="post" action="{prefix}/dispatch" data-npc-dispatch>'
                   + hidden + choices + _confirm("我已核对所选同伴的意愿、地点与任务，从现在起各自计时")
                   + '<button class="button-button" type="submit">确认所选同伴出发</button></form>')
    return ('<section id="keeper-npc-agenda" aria-label="同伴下一步" style="overflow-wrap:anywhere"><h4>同伴下一步</h4>'
            '<p class="helper">每人只建议一项。按计划推进会在优先待办的出发时段起止时提醒，直接推进不会停。'
            '暂时办不了时，仍可手动安排别的查访。</p>'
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
            label = "本场已登记"
        elif plan.npc_id in recovering:
            label = "同伴休息中或伤势待裁定"
        elif proof.missing:
            label = "等待当面出示材料"
        elif blocker:
            label = blocker
        elif not can_start:
            label = "当前不能登记：核对本场状态与游戏时钟"
        elif runtime.get(plan.npc_id, {}).get("active_scene_id") != plan.scene_id:
            label = "等 NPC 实际到达查访地点"
        elif plan.npc_id not in placed:
            label = "等 NPC 可用并完成手头查访"
        elif plan.plan_id in partner_blocks:
            label = partner_blocks[plan.plan_id]
        else:
            label = "可核对后登记"
        allowed = label == "可核对后登记"
        plan_id = quote(plan.plan_id, safe="")
        confirm = "我已核对人物地点和查访条件，确认按剧本参数登记"
        if plan.partner_id:
            confirm = f"我已确认{escape(npcs[plan.npc_id])}和{escape(npcs[plan.partner_id])}都在场，愿意一起查访"
        button = (
            f'<form method="post" action="{prefix}/{plan_id}/prepared" class="form-stack">{hidden}'
            + _confirm(confirm)
            + '<button type="submit" class="button-button secondary">按方案登记查访</button></form>'
            if allowed else ""
        )
        detail = render_npc_investigation_plan(
            plan, npcs=npcs, place=scenes.get(plan.scene_id, {}).get("title", "指定地点"),
            clue=clues.get(plan.clue_id, {}).get("title") if plan.clue_id else None, titles=titles, clock=clock,
            clue_titles=clue_titles,
        )
        for number, record_id in enumerate(proof.record_ids, start=1):
            detail += f'<p><a href="#npc-conversation-{escape(record_id)}">已看过材料 · 核对当面问答 {number}</a></p>'
        if proof.missing:
            detail += f'<p>还需出示：{briefing_options(proof.missing, clue_titles)}。</p>'
            detail += ('<p>请让持有材料的调查员在行动中选择线索和出示对象。'
                       '<a href="#keeper-npc-conversations">回应时确认对方确实看过</a>；只引用材料不算。</p>')
        if not blocker and plan.plan_id not in used and runtime.get(plan.npc_id, {}).get("active_scene_id") != plan.scene_id:
            detail += f'<p><a href="#keeper-npc-card-{escape(plan.npc_id)}">核对人物位置与行程</a></p>'
        if plan.partner_id and plan.plan_id not in used:
            detail += (f'<p><a href="#keeper-npc-card-{escape(plan.partner_id)}">'
                       f'核对{escape(npcs[plan.partner_id])}的去向与意愿</a></p>')
        if plan.requires_witnessed_promise:
            stance = runtime.get(plan.npc_id, {}).get("stance")
            if stance and stance != "neutral":
                detail += f'<p>当前态度：{escape(stance)}</p>'
            if reminders := notes.get(plan.npc_id):
                detail += '<p>仅 Keeper · 动机与底线：' + escape("；".join(reminders)) + '</p>'
            detail += (_promise_link(promise) if promise else
                       '<p><a href="#keeper-npc-conversations">回应提问或登记现场约定</a>，选中这项查访。</p>')
        opened = "open" if allowed or values.get("task_id") == plan.plan_id else ""
        if active and plan.plan_id not in used:
            prior = priorities.get(plan.npc_id)
            detail += _priority_form(f"{prefix}/{plan_id}", hidden, titles.get(prior or ""), prior == plan.plan_id)
        cards.append(f'<details class="list-card" id="npc-plan-{plan_id}" {opened}>'
                     f'<summary>{escape(plan.title)} · {escape(label)}</summary>{detail}{button}</details>')
    return ('<h4>模组预备查访</h4><p>方案只作准备，地点、时间和动机仍按本场实际情况核对。'
            '有前置查访或当面约定的任务，请用原方案登记；其他任务可另填临场查访。</p>' + "".join(cards))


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
    return (f'<details {opened}><summary>中断经过 · 仅 Keeper</summary>'
            f'<ul style="overflow-wrap:anywhere">{"".join(rows)}</ul></details>')


def _suspend_form(action: str, hidden: str, current: Mapping[str, str]) -> str:
    editing = current.get("step") == "suspend"
    reason = escape(current.get("reason", "")) if editing else ""
    return (f'<details {"open" if editing else ""}><summary>暂停，稍后接着查</summary>'
            f'<form method="post" action="{action}/suspend" class="form-stack" data-suspend-search>{hidden}'
            f'<label>中断原因（仅 Keeper）<input name="reason" maxlength="300" value="{reason}" required /></label>'
            '<p class="helper">保留已经查过的时间。同伴可以先做别的事，原查访需回到这里再续办。</p>'
            + _confirm("只暂停这项查访，不推进时间")
            + '<button type="submit" class="button-button secondary">暂停查访</button></form></details>')


def _close_form(action: str, hidden: str, current: Mapping[str, str], *, withhold: bool = False) -> str:
    step = "withhold" if withhold else "cancel"
    summary, reason, confirm, button = (
        ("仅留私档，不回报", "留档理由", "我确认保留已掷骰结果，不向玩家发送，也不发放线索", "确认仅留私档")
        if withhold else ("取消未结算任务", "取消理由", "我确认取消，不掷骰或回报", "确认取消 NPC 调查")
    )
    active = current.get("step") == step
    reason_value = escape(current.get("reason", ""), quote=True) if active else ""
    return (f'<details {"open" if active else ""}><summary>{summary}</summary>'
            f'<form method="post" action="{action}/{step}" class="form-stack">{hidden}'
            f'<label>仅 Keeper：{reason}<input name="reason" maxlength="300" value="{reason_value}" required /></label>'
            + _confirm(confirm) + f'<button type="submit" class="button-button secondary">{button}</button></form></details>')


def render_reply_delay(field: str, value: str) -> str:
    return (f'<label>办完后等回信（游戏分钟，可空）<input type="number" name="{escape(field)}" min="0" '
            f'max="{MAX_REPLY_DELAY}" value="{escape(value)}" placeholder="0" /></label>'
            '<p class="helper">如寄信后等 18 小时，填 1080。按办完时刻算，等待期间同伴可另办事。'
            '收到回信后再由主持人选择是否转述。</p>')


def _start_form(prefix: str, hidden: str, placed: dict[str, str], clues: dict[str, str], values: Mapping[str, str]) -> str:
    def value(key: str, default: str = "") -> str:
        return escape(values.get(key, default), quote=True)

    return (
        f'<details class="list-card" {"open" if values else ""}><summary>登记新的分头调查</summary>'
        f'<form method="post" action="{prefix}/start" class="form-stack">{hidden}'
        f'<label>执行 NPC<select name="npc_id" required>{_options({"": "请选择在调查地点的 NPC", **placed}, values.get("npc_id", ""))}</select></label>'
        f'<label>仅 Keeper：查访内容<textarea name="assignment" rows="3" maxlength="600" required>{value("assignment")}</textarea></label>'
        f'<label>技能名称<input name="skill" maxlength="80" value="{value("skill")}" required /></label>'
        f'<label>NPC 技能值<input type="number" name="skill_value" min="1" max="99" value="{value("skill_value")}" required /></label>'
        f'<label>难度<select name="difficulty">{_options({"regular": "常规", "hard": "困难", "extreme": "极难"}, values.get("difficulty", "regular"))}</select></label>'
        f'<label>净奖惩骰<select name="dice_modifier">{_options({"0": "无", "1": "奖励 1", "2": "奖励 2", "-1": "惩罚 1", "-2": "惩罚 2"}, values.get("dice_modifier", "0"))}</select></label>'
        f'<label>调查耗时（游戏分钟）<input type="number" name="duration_minutes" min="1" max="1440" value="{value("duration_minutes", "30")}" required /></label>'
        + midway_field("midway_message", values.get("midway_message", ""))
        + render_reply_delay("reply_delay_minutes", values.get("reply_delay_minutes", ""))
        + f'<label>关联现有线索<select name="clue_id">{_options({"": "不关联，只记录叙事", **clues}, values.get("clue_id", ""))}</select></label>'
        '<p>关联线索须在 NPC 当前场景已有查访路径。登记不会改变时钟、人物位置或玩家行动。</p>'
        + _confirm("我确认 NPC 按自己的动机执行这项查访，并核对了地点与检定条件")
        + '<button type="submit" class="button-button secondary">登记 NPC 调查</button></form></details>'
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
            label = f'{participant["display_name"]} · {scenes.get(scene_id, "位置待核对")}'
            if npc_scene and npc_scene == scene_id:
                label += "（同伴当前所在处）"
            elif npc_scene and scene_id in scenes:
                meetings.setdefault(scene_id, []).append(participant["display_name"])
            labels.append(f'<label class="checkbox-line"><input type="checkbox" name="{escape(field, quote=True)}" '
                          f'value="true" {"checked" if values.get(field) == "true" else ""} />{escape(label)}</label>')
    if not labels:
        return '<p>还没有能接收回报的调查员。请先确认人物已介绍、且有可联系的调查员。</p>'
    options = {"": "请选择", "in_person": "当面回报", "remote": "已建立远程联络"}
    meeting = ""
    if meetings and busy:
        meeting = '<p class="helper">另有查访未结算，暂不能赶去碰面。</p>'
    elif meetings:
        for scene_id, names in meetings.items():
            options[f"rendezvous:{scene_id}"] = f'赶到{scenes[scene_id]}碰面 · {"、".join(names)}'
        meeting = (
            '<p class="helper">同伴可以主动来找调查员。选择碰面后，只勾选该地点的听众。'
            '其他认识同伴的在场者能见到人，但不会收到谈话内容。</p>'
            '<label class="checkbox-line"><input type="checkbox" name="arrival_confirmed" value="true" '
            + ('checked ' if values.get("arrival_confirmed") == "true" else '')
            + '/>仅碰面时勾选：同伴知道去向且路程已走完，确认移动同伴，不移动调查员、不自动走时</label>'
        )
    share = ""
    if task.succeeded and clue:
        checked = "checked" if values.get("share_linked_clue") == "true" else ""
        share = (f'<label class="checkbox-line"><input type="checkbox" name="share_linked_clue" value="true" {checked} />'
                 f'同时把完整线索「{escape(clue["title"])}」交给选中的调查员</label>')
    fallback = ""
    if not task.succeeded:
        suggestion = f' 备选提示（仅 Keeper）：{escape(str(clue["fail_forward_text"]))}' if clue and clue.get("fail_forward_text") else ""
        fallback = f'<p>未达到本次难度。请回报观察到的方向或付出的代价；原核心线索仍可通过其他路径调查。{suggestion}</p>'
    return (
        f'{fallback}<form method="post" action="{action}/report" class="form-stack">{hidden}'
        f'<label>回报方式<select name="delivery" required>{_options(options, values.get("delivery", ""))}</select></label>'
        f'{meeting}'
        f'<fieldset><legend>本次接收者（仅已认识 NPC 的在场玩家）</legend>{"".join(labels)}</fieldset>'
        f'<label>给玩家的回报<textarea name="narration" maxlength="1200" rows="3" required>{escape(values.get("narration", ""))}</textarea></label>'
        '<label class="checkbox-line"><input type="checkbox" name="record_statement" value="true" '
        f'{"checked" if values.get("record_statement") == "true" else ""} />'
        '这是同伴亲口说的原话，给接收者记为待核验证言</label>'
        '<p class="helper">勾选时只写当面或通话中的原话（最多 600 字）。调查员可据此追问或申请转述。'
        '仅描述经过、代传消息或递交书信时不要勾选。</p>'
        + share + _confirm("我已核对联络方式、接收者和可交付的内容，只向选中调查员回报")
        + '<button type="submit" class="button-button secondary">确认发送 NPC 回报</button></form>'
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
    labels = {"rolled": "已结算，未回报", "reported": "已回报", "cancelled": "已取消", "withheld": "仅留私档",
              "suspended": "已暂停"}
    statements = {r["source_event_id"]: r["record_id"] for r in snapshot.get("npc_conversations") or []
                  if r.get("report_delivery")}
    outcomes = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
                "success": "普通成功", "failure": "失败", "fumble": "大失败"}
    cards = []
    progress = []
    for task in reversed(tasks):
        due = npc_investigation_is_due(clock, task)
        label = labels.get(task.status, "已到点，待结算" if due else "调查中")
        waiting = task.status == "rolled" and task.awaiting_reply(clock)
        if task.status == "rolled" and task.reply_delay_minutes:
            label = "等待回信" if waiting else "回信已到，待核对"
        plan = plans_by_id.get(task.source_plan_id or "")
        promise = promises.get(task.source_plan_id or "")
        blocker = investigation_promise_blocker(plan, promise) if plan and task.status in {"pending", "rolled"} else None
        if task.npc_id in recovering and task.status in {"pending", "rolled"} and not task.letter:
            blocker = "同伴休息中或伤势待裁定"
            label = "伤势暂停 · " + label
        elif blocker:
            label = "约定暂停 · " + label
        elif task.task_id in snapshot.get("active_partner_blockers", {}):
            blocker = snapshot["active_partner_blockers"][task.task_id]
            label = "待核对协作人 · " + label
        current = values if values.get("task_id") == task.task_id else {}
        clue = clues.get(task.clue_id) if task.clue_id else None
        action = f"{prefix}/{task.task_id}"
        midway = task.can_send_midway(clock)
        if midway and not blocker:
            label = "可中途报信"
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
                     f'<p>仅 Keeper：{escape(task.assignment)}</p>')
        task_info += _break_history(task, clock)
        if task.partner_id:
            task_info += (f'<p>执行人：{escape(npcs[task.npc_id])} · '
                          f'<a href="#keeper-npc-card-{escape(task.partner_id)}">'
                          f'协作人：{escape(npcs[task.partner_id])}</a></p>')
        if task.reply_delay_minutes and task.status not in {"cancelled", "suspended"}:
            task_info += f'<p>预计回信：{task.reply_label()}。</p>'
            if waiting and clock:
                left = format_elapsed_minutes(task.reply_elapsed - clock.elapsed_minutes_total)
                task_info += f'<p>还需 {left}。可另行安排同伴；依赖这封回信的查访暂不能开始。</p>'
        task_info += favors.get(task.source_plan_id or "", "")
        if promise:
            task_info += _promise_link(promise)
        task_info += render_midway(task, snapshot, clock, action=action, hidden=hidden, current=current,
                                   enabled=active and task.status == "pending" and not blocker)
        if record_id := statements.get(task.report_event_id):
            task_info += f'<p><a href="#npc-conversation-{escape(record_id, quote=True)}">回看原话与核验记录</a></p>'
        if blocker:
            task_info += f'<p>{escape(blocker)}。不会重掷或自动发出回报。</p>'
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
                                  + '。请核对到场和约定后另行登记，不必先公开本次发现。</p>')
        if active and task.status == "pending":
            if not due and clock and clock.clock_configured:
                task_info += _suspend_form(action, hidden, current)
            if due and not blocker:
                task_info += (f'<form method="post" action="{action}/roll" class="form-stack">{hidden}'
                              + _confirm("我确认 NPC 实际完成这段查访，现在只结算一次检定，不公开结果")
                              + '<button type="submit" class="button-button secondary">结算 NPC 调查检定</button></form>')
            task_info += _close_form(action, hidden, current)
        if active and task.status == "suspended":
            reason = snapshot.get("resume_blockers", {}).get(task.task_id, "请刷新后核对同伴近况。")
            if reason:
                task_info += (f'<p>{escape(reason)} '
                              f'<a href="#keeper-npc-card-{escape(task.npc_id)}">核对同伴去向</a></p>')
            else:
                who = "两位同伴都" if task.partner_id else "同伴"
                task_info += (f'<form method="post" action="{action}/resume" class="form-stack" data-resume-search>{hidden}'
                              + _confirm(f"已核对{who}回到{escape(place)}，愿意接着查。{at}。")
                              + '<button type="submit" class="button-button secondary">续办查访</button></form>')
            task_info += _close_form(action, hidden, current)
        if task.letter:
            label = "已留信 · 等待本人领取" if task.status == "rolled" else "留信已签收"
        task_info += (snapshot.get("npc_letter_controls") or {}).get(task.task_id, "")
        task_info += (snapshot.get("npc_visit_controls") or {}).get(task.task_id, "")
        if task.seek:
            label = ("已当面交谈" if task.status == "reported" else
                     "等本人回应" if task.seek.invitation else "同伴找人")
        if active and task.status == "rolled" and not waiting and not task.letter and not task.seek:
            if not blocker:
                report_values = current if current.get("step") == "report" else {}
                task_info += _report_form(action, hidden, task, snapshot, runtime.get(task.npc_id, {}), report_values, clue)
            task_info += _close_form(action, hidden, current, withhold=True)
        correspondence = task.midway_receipt
        show_replies = False
        if active and correspondence and correspondence.replies:
            if correspondence.has_pending:
                label += " · 有回信待裁定"
            elif task.status == "pending":
                label += " · 回信已裁定"
            show_replies = correspondence.has_pending or task.status == "pending"
        opened = "open" if current or show_replies or (active and (midway or due or task.status in {"rolled", "suspended"})) else ""
        title = plan.title if plan else None
        npc_name = npcs.get(task.npc_id, "NPC")
        name = npc_name
        if title:
            name = title if title.startswith(npc_name) else f"{npc_name} · {title}"
        if active and clock and clock.clock_configured and task.status in {"pending", "rolled", "suspended"}:
            progress.append(_progress_row(task, clock.elapsed_minutes_total, name, label))
        cards.append(f'<details class="list-card" id="{task.task_id}" {opened}>'
                     f'<summary>{escape(name)} · {escape(at)} · {label}</summary>{task_info}</details>')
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
    elif active:
        start = '<p>先确认游戏内时钟，并安排可用 NPC 到调查地点。每位 NPC 同时只登记一项待结算调查。</p>'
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
        timeline = ('<nav aria-label="分头查访进度"><h4>分头查访进度</h4><ol>'
                    + "".join(row for _, row in sorted(progress, key=lambda item: item[0]))
                    + '</ol><a href="#keeper-world-time">核对游戏时钟与剩余计划</a></nav>')
    return (panel + '<section class="list-card" id="keeper-npc-investigation"><h3>NPC 分头调查与回报 · 仅 Keeper</h3>'
            '<p>可在玩家查访其他地点时，让同伴按自己的动机调查。到点后仍由 Keeper 确认掷骰，回报和交付线索另行确认。</p>'
            + timeline + _agenda(agenda, plans_by_id, npcs, scenes, prefix=prefix, hidden=hidden, favors=favors)
            + prepared + start + "".join(cards) + '</section>')
