"""One optional, explicitly delivered update before a companion finishes a search."""
from __future__ import annotations

from hashlib import sha256

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, ParticipantAttendanceStatus, ParticipantKind, SessionEvent, SessionState,
    VisibilityScope,
)
from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes
from coc_runner.domain.npc_investigation import (
    MidwayReply, NpcInvestigation, available_npc_for_investigation, partner_blocker, require_investigation_promise,
)


MIDWAY_KIND = "keeper_npc_midway_message"
REPLY_KIND = "keeper_npc_midway_response"
DECISIONS = {"missed": "未送达", "delivered": "已送达", "helped": "送达并帮上了忙"}


def contact_blocker(session: SessionState, task: NpcInvestigation, actor: str) -> str:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if (task.status != "pending" or not clock or not clock.clock_configured
            or not task.in_midway_window(clock.elapsed_minutes_total)):
        return "已不在途中报信时段。若只是暂停，可等续办后再核对。"
    try:
        require_investigation_promise(session, task.source_plan_id)
        if actor not in midway_recipients(session, task):
            return "请先核对回信人是否在场、仍认识这位同伴。"
    except (ValueError, LookupError) as exc:
        return str(exc)
    return ""


def review_evidence(reply: MidwayReply, letter_id: str, event: SessionEvent) -> dict[str, str]:
    return reply.evidence(letter_id) | {
        "decision": reply.decision, "event": event.event_id,
        "feedback_digest": sha256(event.text.encode()).hexdigest(),
    }


def reset_stale_replies(current: SessionState, restored: SessionState) -> None:
    # Rewinding a scene is not permission to reuse a changed, withdrawn or already judged note.
    live = {t.midway_receipt.event_id: t.midway_receipt.replies
            for t in current.npc_investigations if t.midway_receipt}
    for task in restored.npc_investigations:
        if letter := task.midway_receipt:
            for actor, reply in list(letter.replies.items()):
                if reply.decision == "pending" and live.get(letter.event_id, {}).get(actor) != reply:
                    del letter.replies[actor]


def midway_text(npc_name: str, message: str) -> str:
    return f"{npc_name} · 中途来信：{message}"


def midway_recipients(session: SessionState, task: NpcInvestigation) -> list[str]:
    """Do not introduce an unknown NPC, even via a private message."""
    if blocker := partner_blocker(session, task):
        raise ValueError(blocker)
    runtime = available_npc_for_investigation(session, task.npc_id)
    if not runtime.present_in_scene or runtime.active_scene_id != task.scene_id:
        raise ValueError("同伴已经不在查访地点，请先核对去向。")
    if not runtime.known_to_investigators:
        return []
    return [
        actor.actor_id for actor in session.participants
        if (actor.actor_id not in session.participant_attendance
            or session.participant_attendance[actor.actor_id].status == ParticipantAttendanceStatus.PRESENT)
        and (runtime.visibility_scope == CanonicalVisibilityScope.PUBLIC
             or runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET
             and actor.actor_id in runtime.visible_to)
    ]


def validate_midway_messages(session: SessionState) -> None:
    receipts = [task for task in session.npc_investigations if task.midway_receipt]
    events = [e for e in session.timeline if e.actor_type == ActorType.KEEPER
              and e.structured_payload.get("type") == MIDWAY_KIND]
    responses = [e for e in session.timeline if e.structured_payload.get("type") == REPLY_KIND]
    if not receipts and not events and not responses:
        return
    now = dialogue_time(session)
    if not now or not session.canonical_state:
        raise ValueError("中途报信缺少游戏时钟。")
    by_id = {e.event_id: e for e in events}
    ids = {task.midway_receipt.event_id for task in receipts}
    if len(events) != len(receipts) or len(ids) != len(receipts) or ids != by_id.keys():
        raise ValueError("中途报信与查访记录必须一一对应。")
    names = {n.npc_id: n.name for n in session.scenario.npcs}
    actors = {p.actor_id for p in session.participants}
    order = {event.event_id: i for i, event in enumerate(session.timeline)}
    departures = {str(e.structured_payload.get("task_id")): e for e in session.timeline
                  if e.structured_payload.get("type") == "keeper_npc_investigation_started"
                  and e.actor_type == ActorType.KEEPER and e.actor_id == session.keeper_id
                  and e.visibility_scope == VisibilityScope.KP_ONLY and e.is_authoritative}
    times = event_minutes(session, now, ids | {event.event_id for event in departures.values()}
                          | {event.event_id for event in responses})
    origin = absolute_minute(now) - session.canonical_state.world_time_state.elapsed_minutes_total
    for task in receipts:
        receipt = task.midway_receipt
        event = by_id[receipt.event_id]
        start = departures.get(task.task_id)
        if (not start or times[start.event_id] - origin != task.start_elapsed
                or order[start.event_id] >= order[event.event_id]
                or task.resolution_event_id and order[event.event_id] >= order.get(task.resolution_event_id, -1)
                or not event.recorded_world_time or times[event.event_id] - origin != receipt.elapsed):
            raise ValueError("中途报信须在登记查访之后、结算或取消之前，且与原时钟一致。")
        if (event.actor_id != session.keeper_id or event.event_type != EventType.MANUAL_ACTION
                or not event.is_authoritative or event.visibility_scope != VisibilityScope.SHARED_SUBSET
                or not actors.issuperset(receipt.recipients) or tuple(event.visible_to) != receipt.recipients
                or task.npc_id not in names or event.text != midway_text(names[task.npc_id], receipt.text)
                or event.structured_payload != {"type": MIDWAY_KIND}):
            raise ValueError("中途报信的人物、原话或听众与查访不符。")
    _validate_responses(session, responses, times, order, origin)


def _validate_responses(
    session: SessionState, responses: list[SessionEvent], times: dict[str, int], order: dict[str, int], origin: int,
) -> None:
    remaining = {event.event_id: event for event in responses}
    if len(remaining) != len(responses):
        raise ValueError("同一封回信不能重复处理。")
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    audits = [a for a in session.audit_log if a.action == AuditActionType.NPC_MIDWAY_REPLY]
    submissions = [a for a in audits if a.actor_id != session.keeper_id]
    latest = {(a.actor_id, a.subject_id): a for a in submissions}
    # A restored, already decided branch may predate another submission to the same letter.
    originals = {(a.actor_id, a.subject_id, a.details["revision"]): a for a in submissions
                 if isinstance(a.details.get("revision"), str)}
    decisions = {a.subject_id: a for a in audits if a.actor_id == session.keeper_id}
    for task in session.npc_investigations:
        if not (letter := task.midway_receipt):
            continue
        for actor, reply in letter.replies.items():
            sent = originals.get((actor, letter.event_id, reply.revision))
            if not sent or actor not in humans or sent.details != reply.evidence(letter.event_id):
                raise ValueError("回信与收信人确认的原文不符。")
            proof = decisions.get(reply.revision)
            if reply.decision == "pending":
                if proof or latest.get((actor, letter.event_id)) != sent:
                    raise ValueError("已处理或失效的回信不能重新待审。")
                continue
            event = remaining.pop(reply.event_id, None)
            if (not event or not proof or proof.session_version <= sent.session_version
                    or proof.details != review_evidence(reply, letter.event_id, event)
                    or event.created_at != proof.created_at or not event.recorded_world_time
                    or event.actor_id != session.keeper_id or event.actor_type != ActorType.KEEPER
                    or not event.is_authoritative or event.event_type != EventType.MANUAL_ACTION
                    or event.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or event.visible_to != [actor]
                    or event.structured_payload != {"type": REPLY_KIND} or order[event.event_id] <= order[letter.event_id]):
                raise ValueError("回信结果必须由守秘人单独回复原作者。")
            if reply.decision != "missed" and (
                not task.in_midway_window(times[event.event_id] - origin)
                or task.resolution_event_id and order[event.event_id] >= order.get(task.resolution_event_id, -1)
                or any(order.get(g.stop_event_id, -1) < order[event.event_id] < order.get(g.resume_event_id, len(order))
                       for g in task.breaks)
            ):
                raise ValueError("回信只能在查访途中送达。")
    if remaining:
        raise ValueError("回信结果缺少收信人原文。")
