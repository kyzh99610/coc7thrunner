"""An NPC's scheduled arrival can start one private conversation at the destination."""
from __future__ import annotations

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.models import ActorType, EventType, ParticipantKind, SessionState, SessionStatus, VisibilityScope
from coc_runner.domain.npc_scene_travel import relocation_witnesses
from coc_runner.domain.npc_schedule import NpcScheduleEntry, npc_schedule_is_due


def arrival_listeners(session: SessionState, entry: NpcScheduleEntry) -> list[str]:
    if session.status != SessionStatus.ACTIVE or not npc_schedule_is_due(session, entry):
        return []
    runtime = session.canonical_state.npc_runtime.get(entry.npc_id)
    if (not runtime or runtime.combat_status == NpcCombatStatus.DEFEATED or runtime.current_hit_points == 0
            or len(session.npc_conversations) >= 512
            or any(task.npc_id == entry.npc_id and task.status == "pending" for task in session.npc_investigations)):
        return []
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    return [
        actor for actor in relocation_witnesses(session, runtime, entry.target_scene_id)
        if actor in humans and not active_action_block_reason(session, actor)
    ]


def scheduled_audiences(session: SessionState, *, isolated: bool) -> dict[str, dict[str, list[str]]]:
    result: dict[str, dict[str, list[str]]] = {}
    for entry in session.npc_schedule:
        if not npc_schedule_is_due(session, entry):
            continue
        runtime = session.canonical_state.npc_runtime.get(entry.npc_id)
        if runtime:
            result[entry.schedule_id] = {
                "departure": list(relocation_witnesses(session, runtime, entry.expected_origin_scene_id)),
                "arrival": list(relocation_witnesses(session, runtime, entry.target_scene_id)),
                **({"listeners": arrival_listeners(session, entry)} if isolated else {}),
            }
    return result


def validate_arrival_conversations(session: SessionState) -> None:
    """Match the Keeper-only movement to the frozen address, not to today's locations."""
    visits = [entry for entry in session.npc_schedule if entry.arrival_record_id]
    moves = {event.event_id: event for event in session.timeline
             if event.structured_payload.get("type") == "keeper_npc_relocation"
             and "arrival_listener_id" in event.structured_payload}
    if not visits and not moves:
        return
    records = {record.record_id: record for record in session.npc_conversations if record.private_address}
    for visit in visits:
        move = moves.pop(visit.resolution_event_id, None)
        record = records.pop(visit.arrival_record_id, None)
        if (not move or not record or not move.is_authoritative or move.actor_type != ActorType.KEEPER
                or move.actor_id != session.keeper_id or move.event_type != EventType.MANUAL_ACTION
                or move.visibility_scope != VisibilityScope.KP_ONLY or record.approach_plan_id
                or move.created_at != visit.resolved_at or record.created_at != visit.resolved_at
                or visit.npc_id != record.npc_id or visit.target_scene_id != record.source_scene_id
                or move.structured_payload.get("schedule_id") != visit.schedule_id
                or move.structured_payload.get("npc_id") != visit.npc_id
                or move.structured_payload.get("target_scene_id") != visit.target_scene_id
                or move.structured_payload.get("origin_scene_id") != visit.expected_origin_scene_id
                or record.heard_by_actor_ids != [move.structured_payload.get("arrival_listener_id")]):
            raise ValueError("到场交谈与实际日程、地点或听众不一致。")
    if moves:
        raise ValueError("日程中的到场交谈缺少原始记录。")
