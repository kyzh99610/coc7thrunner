"""Match the human group's ruling to real, concurrently staffed companion fronts."""
from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.joint_fronts import JointFronts
from coc_runner.domain.models import ActorType, AuditActionType, EventType, SessionEvent, SessionState, VisibilityScope
from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes
from coc_runner.domain.npc_investigation import NpcInvestigation
from coc_runner.domain.scenario_beat_outcome import KEEPER_CONFIRMED_BEAT_KEY, action_confirms_beat


@dataclass(frozen=True)
class FrontProgress:
    plan_id: str
    required_success: bool
    status: str
    satisfied: bool = False


def _keeper_event(session: SessionState, event: SessionEvent, kind: str) -> bool:
    return (event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
            and event.event_type == EventType.MANUAL_ACTION and event.is_authoritative
            and event.structured_payload.get("type") == kind)


def confirmed_together(session: SessionState, beat_ids: list[str]) -> bool:
    """A matching clock minute is not evidence of one simultaneous publication."""
    actions = {a.action_id: a for a in session.authoritative_actions}
    events = {e.event_id: e for e in session.timeline}
    for entry in reversed(session.audit_log):
        if (entry.action != AuditActionType.SIMULTANEOUS_OUTCOMES or entry.actor_id != session.keeper_id
                or entry.subject_id != session.session_id or entry.session_version > session.state_version):
            continue
        links = entry.details.get("results")
        if not isinstance(links, dict) or not set(beat_ids) <= links.keys() or not 2 <= len(links) <= 4:
            continue
        # Rollback preserves old audit entries. Rejoin all members of the batch on the live branch.
        actors: set[str] = set()
        for beat_id, key in links.items():
            action = actions.get(key) if isinstance(key, str) else None
            if (not action or action.created_at != entry.created_at or not action_confirms_beat(session, action, beat_id)
                    or not action.visible_to or actors.intersection(action.visible_to)):
                break
            event = events.get(action.canonical_event_id or "")
            if (not event or not _keeper_event(session, event, "keeper_narration")
                    or event.created_at != entry.created_at or event.text != action.text
                    or event.visibility_scope != action.visibility_scope or event.visible_to != action.visible_to
                    or event.structured_payload.get("authoritative_action_id") != key
                    or event.structured_payload.get(KEEPER_CONFIRMED_BEAT_KEY) != beat_id
                    or event.structured_payload.get("source_player_action_ids") != action.structured_action.get("source_player_action_ids")):
                break
            actors.update(action.visible_to)
        else:
            return True
    return False


def _on_duty(
    task: NpcInvestigation, *, at: int, minute: int, order: dict[str, int], start: SessionEvent,
) -> bool:
    # Equal-minute starts, interruptions, and rulings are ordered by the case timeline.
    if order[start.event_id] >= at or not task.start_elapsed <= minute <= task.due_elapsed:
        return False
    if task.resolution_event_id and order.get(task.resolution_event_id, -1) <= at:
        return False
    for gap in task.breaks:
        if order.get(gap.stop_event_id, -1) < at and (
            not gap.resume_event_id or order.get(gap.resume_event_id, at) >= at
        ):
            return False
    return True


def assess_fronts(session: SessionState, fronts: JointFronts) -> tuple[FrontProgress, ...]:
    tasks = {task.source_plan_id: task for task in session.npc_investigations
             if task.source_plan_id in fronts.searches}
    events = {event.event_id: event for event in session.timeline}
    order = {event_id: index for index, event_id in enumerate(events)}
    starts = {e.structured_payload["task_id"]: e for e in session.timeline
              if _keeper_event(session, e, "keeper_npc_investigation_started")
              and e.visibility_scope == VisibilityScope.KP_ONLY and not e.visible_to
              and isinstance(e.structured_payload.get("task_id"), str)}
    # A player-facing report deliberately has no task ID. Join through the private audit trail.
    receipts = {
        entry.details["event_id"]: entry for entry in session.audit_log
        if entry.action == AuditActionType.KEEPER_LIVE_CONTROL and entry.actor_id == session.keeper_id
        and isinstance(entry.details.get("event_id"), str)
    }
    action = next((a for a in session.authoritative_actions if action_confirms_beat(session, a, fronts.scene_beat_id)), None)
    ruling = events.get(action.canonical_event_id or "") if action else None
    now = dialogue_time(session)
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not now or not clock:
        return tuple(FrontProgress(key, result == "met", "先确认游戏时钟") for key, result in fronts.searches.items())
    ids = {key for t in tasks.values() for key in (t.resolution_event_id, t.report_event_id, t.withheld_event_id)
           if key}
    ids.update(starts[t.task_id].event_id for t in tasks.values() if t.task_id in starts)
    if ruling:
        ids.add(ruling.event_id)
    origin = absolute_minute(now) - clock.elapsed_minutes_total
    try:
        minutes = {key: value - origin for key, value in event_minutes(session, now, ids).items()}
    except ValueError:
        return tuple(FrontProgress(key, result == "met", "无法核对游戏时间") for key, result in fronts.searches.items())

    def assess(key: str, success: bool) -> FrontProgress:
        def waiting(reason: str) -> FrontProgress:
            return FrontProgress(key, success, reason)

        if action and (not ruling or not _keeper_event(session, ruling, "keeper_narration")
                       or ruling.visibility_scope != action.visibility_scope or ruling.visible_to != action.visible_to
                       or ruling.structured_payload.get("authoritative_action_id") != action.action_id
                       or ruling.structured_payload.get(KEEPER_CONFIRMED_BEAT_KEY) != fronts.scene_beat_id):
            return waiting("无法核对现场裁定原件")
        task = tasks.get(key)
        if not task:
            return waiting("现场裁定时未出发，不能事后补派" if action else "请先安排同伴出发")
        if task.status == "cancelled":
            return waiting("已取消，不计作检定未达标")
        start = starts.get(task.task_id)
        if (not start or start.structured_payload.get("source_plan_id") != key
                or minutes[start.event_id] != task.start_elapsed):
            return waiting("无法核对出发记录")
        if not ruling:
            if task.status == "suspended":
                return waiting("已暂停，先回原地续办")
            if task.status != "pending" or clock.elapsed_minutes_total > task.due_elapsed:
                return waiting("已结束，错过同步时机")
            return waiting("在岗，可核对现场声明；请在结算同伴前确认")
        if not _on_duty(task, at=order[ruling.event_id], minute=minutes[ruling.event_id], order=order, start=start):
            return waiting("现场裁定时不在岗，不能补记")
        if task.status == "suspended":
            return waiting("当时在岗，现已暂停，请续办")
        if not task.roll:
            return waiting("当时在岗，等查访到点后结算")
        roll = events.get(task.resolution_event_id or "")
        if (not roll or not _keeper_event(session, roll, "keeper_npc_investigation_rolled")
                or roll.visibility_scope != VisibilityScope.KP_ONLY or roll.visible_to
                or roll.structured_payload.get("task_id") != task.task_id
                or roll.structured_payload.get("source_plan_id") != key
                or roll.structured_payload.get("roll_total") != task.roll.total
                or minutes[roll.event_id] < task.due_elapsed):
            return waiting("无法核对同伴检定")
        if task.awaiting_reply(clock):
            return waiting("等待回信，暂不判定战果")
        if task.status == "rolled":
            return waiting("请先回报，或确认仅留私档")
        report = events.get(task.report_event_id or task.withheld_event_id or "")
        shared = task.status == "reported"
        kind = "keeper_npc_investigation_report" if shared else "keeper_npc_investigation_withheld"
        receipt = receipts.get(report.event_id) if report else None
        if (not report or not _keeper_event(session, report, kind) or not receipt
                or receipt.subject_id != task.task_id or receipt.details.get("npc_id") != task.npc_id
                or receipt.details.get("control_type") != kind
                or report.visibility_scope != (VisibilityScope.SHARED_SUBSET if shared else VisibilityScope.KP_ONLY)
                or bool(report.visible_to) != shared or minutes[report.event_id] < task.reply_elapsed
                or order[report.event_id] <= order[roll.event_id]):
            return waiting("无法核对回报或留档")
        result = "已达标" if task.succeeded else "未达标"
        if task.succeeded != success:
            return waiting(f"实际{result}，请核对其他结局")
        return FrontProgress(key, success, f"同步成立 · {result}", True)

    return tuple(assess(key, result == "met") for key, result in fronts.searches.items())
