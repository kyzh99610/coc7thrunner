"""Keep interruption history private and reconcile it with the shared game clock."""
from __future__ import annotations

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.models import ActorType, EventType, SessionState, VisibilityScope
from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes
from coc_runner.domain.npc_investigation import (
    InvestigationBreak, NpcInvestigation, available_npc_for_investigation, partner_blocker, require_investigation_promise,
)
from coc_runner.domain.world_time import MINUTES_PER_DAY


INTERRUPT = "keeper_npc_investigation_suspended"
CONTINUE = "keeper_npc_investigation_resumed"


def break_payload(task: NpcInvestigation, kind: str) -> dict[str, str | int]:
    return {"type": kind, "task_id": task.task_id, "npc_id": task.npc_id, "scene_id": task.scene_id,
            "started": task.start_elapsed, "duration": task.duration_minutes,
            **({"partner_id": task.partner_id} if task.partner_id else {})}


def interrupt(
    task: NpcInvestigation, clock: WorldTimeState, *, reason: str, event_id: str,
) -> NpcInvestigation:
    now = clock.elapsed_minutes_total
    if not clock.clock_configured or task.status != "pending" or not task.start_elapsed <= now < task.due_elapsed:
        raise ValueError("只能暂停正在进行、尚未到点的查访。")
    gap = InvestigationBreak(stopped_at=now, stop_event_id=event_id, reason=reason)
    return NpcInvestigation.model_validate({
        **task.model_dump(), "breaks": (*task.breaks, gap), "status": "suspended",
    })


def resume_blocker(session: SessionState, task: NpcInvestigation) -> str | None:
    if task.npc_id in session.active_npc_searches:
        return "同伴另有查访在进行，请先暂停、结算或取消那一项。"
    try:
        runtime = available_npc_for_investigation(session, task.npc_id)
        require_investigation_promise(session, task.source_plan_id)
    except (ValueError, LookupError) as exc:
        return str(exc)
    if not runtime.present_in_scene or runtime.active_scene_id != task.scene_id:
        return "同伴尚未回到原查访地点，请先核对实际地点。"
    return partner_blocker(session, task)


def resume(session: SessionState, task: NpcInvestigation, *, event_id: str) -> NpcInvestigation:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if task.status != "suspended" or not clock or not clock.clock_configured:
        raise ValueError("请选择已暂停的查访，并先确认游戏内时钟。")
    if reason := resume_blocker(session, task):
        raise ValueError(reason)
    now = clock.elapsed_minutes_total
    gap = InvestigationBreak.model_validate({
        **task.breaks[-1].model_dump(), "resumed_at": now, "resume_event_id": event_id,
    })
    remaining = task.duration_minutes - task.worked_minutes(now)
    days, minute = divmod(clock.minute_of_day + remaining, MINUTES_PER_DAY)
    return NpcInvestigation.model_validate({
        **task.model_dump(), "breaks": (*task.breaks[:-1], gap), "status": "pending",
        "due_day": clock.game_day + days, "due_minute": minute,
    })


def validate_team_departures(session: SessionState) -> None:
    teams = {t.task_id: t for t in session.npc_investigations if t.partner_id}
    starts = [e for e in session.timeline if e.structured_payload.get("type") == "keeper_npc_investigation_started"
              and ("partner_id" in e.structured_payload or str(e.structured_payload.get("task_id")) in teams)]
    if not starts and not teams:
        return
    now = dialogue_time(session)
    if not now or not session.canonical_state or len(starts) != len(teams):
        raise ValueError("双人查访须逐项核对出发记录与游戏时钟。")
    origin = absolute_minute(now) - session.canonical_state.world_time_state.elapsed_minutes_total
    order = {e.event_id: i for i, e in enumerate(session.timeline)}
    times = event_minutes(session, now, {e.event_id for e in starts})
    for event in starts:
        payload = event.structured_payload
        task = teams.pop(str(payload.get("task_id")), None)
        if (not task or event.actor_type != ActorType.KEEPER or event.actor_id != session.keeper_id
                or not event.is_authoritative or event.event_type != EventType.MANUAL_ACTION
                or event.visibility_scope != VisibilityScope.KP_ONLY or event.visible_to
                or not event.recorded_world_time or times[event.event_id] - origin != task.start_elapsed
                or payload.get("source_plan_id") != task.source_plan_id or payload.get("scene_id") != task.scene_id
                or payload.get("npc_id") != task.npc_id or payload.get("partner_id") != task.partner_id
                or task.breaks and order[event.event_id] >= order[task.breaks[0].stop_event_id]
                or task.resolution_event_id and order[event.event_id] >= order.get(task.resolution_event_id, -1)):
            raise ValueError("双人查访与主持人确认的人物、地点或出发时间不符。")


def validate_investigation_breaks(session: SessionState) -> None:
    tasks = [task for task in session.npc_investigations if task.breaks]
    events = [e for e in session.timeline if e.actor_type == ActorType.KEEPER
              and e.structured_payload.get("type") in (INTERRUPT, CONTINUE)]
    if not events and not tasks:
        return
    now = dialogue_time(session)
    if not now or not session.canonical_state:
        raise ValueError("中断查访缺少游戏时钟。")
    origin = absolute_minute(now) - session.canonical_state.world_time_state.elapsed_minutes_total
    event_ids = {e.event_id for e in events}
    resolutions = {t.resolution_event_id for t in tasks if t.resolution_event_id}
    times = event_minutes(session, now, event_ids | resolutions)
    order = {e.event_id: i for i, e in enumerate(session.timeline)}
    pending = {e.event_id: e for e in events}
    if len(events) != len(pending):
        raise ValueError("查访中断回执重复。")
    for task in tasks:
        end = order.get(task.resolution_event_id, -1) if task.resolution_event_id else len(session.timeline)
        letter = order.get(task.midway_receipt.event_id, -1) if task.midway_receipt else -1
        previous = -1
        for gap in task.breaks:
            for kind, event_id, timestamp, text in (
                (INTERRUPT, gap.stop_event_id, gap.stopped_at, f"暂停查访：{gap.reason}"),
                (CONTINUE, gap.resume_event_id, gap.resumed_at, "已确认同伴回到原地，继续剩余查访。"),
            ):
                if event_id is None:
                    continue
                event = pending.pop(event_id, None)
                if (not event or not previous < order[event_id] < end or not event.recorded_world_time
                        or times[event_id] - origin != timestamp or event.actor_id != session.keeper_id
                        or not event.is_authoritative or event.event_type != EventType.MANUAL_ACTION
                        or event.visibility_scope != VisibilityScope.KP_ONLY or event.visible_to
                        or event.text != text or event.structured_payload != break_payload(task, kind)):
                    raise ValueError("查访中断或续办记录与本场时间、顺序或私档不符。")
                previous = order[event_id]
            if order[gap.stop_event_id] < letter < order.get(gap.resume_event_id, end):
                raise ValueError("查访暂停期间不能报信。")
        if task.roll and times[task.resolution_event_id] - origin < task.due_elapsed:
            raise ValueError("查访中断后不能提前结算。")
    if pending:
        raise ValueError("查访中断回执缺少对应记录。")
