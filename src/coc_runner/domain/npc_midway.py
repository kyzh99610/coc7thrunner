"""One optional, explicitly delivered update before a companion finishes a search."""
from __future__ import annotations

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.models import (
    ActorType, EventType, ParticipantAttendanceStatus, SessionState, VisibilityScope,
)
from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes
from coc_runner.domain.npc_investigation import NpcInvestigation, available_npc_for_investigation


MIDWAY_KIND = "keeper_npc_midway_message"


def midway_text(npc_name: str, message: str) -> str:
    return f"{npc_name} · 中途来信：{message}"


def midway_recipients(session: SessionState, task: NpcInvestigation) -> list[str]:
    """Do not introduce an unknown NPC, even via a private message."""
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
    if not receipts and not events:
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
    times = event_minutes(session, now, ids | {event.event_id for event in departures.values()})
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
