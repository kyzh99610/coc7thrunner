"""Personal promises are made by a player and witnessed twice by the Keeper."""
from __future__ import annotations

from datetime import datetime

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import (
    ActorType, AuthoritativeAction, AuthoritativeActionSource, EventType, KeeperNpcDialogueResolutionRequest,
    SessionEvent, SessionState, VisibilityScope,
)
from coc_runner.domain.npc_conversation import (
    KIND_LABELS, NpcConversationFollowUp, NpcConversationKind, NpcConversationRecord, NpcConversationStatus,
    follow_up_npc_conversation,
)
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration


def referenced_pledge(session: SessionState, source: AuthoritativeAction) -> NpcConversationRecord | None:
    quote = source.structured_action.get("npc_conversation_reference")
    if not isinstance(quote, dict):
        return None
    return next((r for r in session.npc_conversations
                 if r.record_id == quote.get("record_id") and r.pledged_words), None)


def check_pledge_recipient(session: SessionState, source: AuthoritativeAction, npc_id: str, scene_id: str) -> None:
    target = source.structured_action.get("pledge_to")
    prior = referenced_pledge(session, source)
    if not target and not prior:
        return
    npc = next((p for p in session.scenario.npcs if p.npc_id == npc_id), None)
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if (not npc or not runtime or runtime.combat_status == NpcCombatStatus.DEFEATED or runtime.current_hit_points == 0
            or not is_authenticated_player_declaration(session, source)
            or source.visible_to != [source.actor_id]
            or (target and target != {"npc_id": npc_id, "name": npc.name, "scene_id": scene_id})
            or (prior and (prior.npc_id != npc_id or prior.npc_name != npc.name
                           or prior.heard_by_actor_ids != [source.actor_id]))):
        raise ValueError("请由本人在原约定对象面前继续，不能代为履约或改换对象。")


def decide_pledge(
    session: SessionState, source: AuthoritativeAction, request: KeeperNpcDialogueResolutionRequest, now: datetime,
) -> dict[str, str]:
    """Update a previous promise only inside the transaction recording this private answer."""
    decision = request.pledge_decision
    if not decision:
        return {}
    if request.clue_seen or request.investigation_plan_id:
        raise ValueError("个人约定不能同时派发查访或确认材料。")
    if decision == "accept":
        if not source.structured_action.get("pledge_to") or request.kind != NpcConversationKind.PROMISE:
            raise ValueError("只有本人明确提出的私下承诺才能登记为个人约定。")
        return {"pledged_words": source.text, "pledged_by": source.actor_id}
    prior = referenced_pledge(session, source)
    if (not prior or prior.status != NpcConversationStatus.OPEN or request.kind != NpcConversationKind.STATEMENT
            or source.created_at < prior.created_at):
        raise ValueError("请引用本人尚未了结的原约定，不能重复裁定。")
    updated = follow_up_npc_conversation(prior, NpcConversationFollowUp(
        session_id=session.session_id, operator_id=request.operator_id,
        status=NpcConversationStatus(decision), note=request.text, created_at=now,
    ))
    session.npc_conversations[session.npc_conversations.index(prior)] = updated
    return {"pledge_outcome": decision}


def answered_invitation(
    session: SessionState, source: AuthoritativeAction, scene_id: str,
) -> NpcConversationRecord | None:
    """Only the original listener can take up an offer, not a recipient of a retelling."""
    quote = source.structured_action.get("npc_conversation_reference")
    if (not isinstance(quote, dict) or not is_authenticated_player_declaration(session, source)
            or source.visible_to != [source.actor_id] or source.visibility_scope not in {
                VisibilityScope.SHARED_SUBSET, VisibilityScope.INVESTIGATOR_PRIVATE,
            }):
        return None
    return next((r for r in session.npc_conversations if r.approach_plan_id
                 and r.record_id == quote.get("record_id") and r.npc_id == quote.get("npc_id")
                 and r.source_scene_id == scene_id and r.heard_by_actor_ids == [source.actor_id]
                 and r.text == quote.get("text") and r.created_at <= source.created_at), None)


def validate_dialogue_receipt(
    session: SessionState, record: NpcConversationRecord, event: SessionEvent, *,
    actions: dict[str, AuthoritativeAction], events: dict[str, SessionEvent],
    positions: dict[str, int], used: set[str],
) -> AuthoritativeAction:
    payload = event.structured_payload
    ids = payload.get("source_player_action_ids")
    if not isinstance(ids, list) or len(ids) != 1 or not isinstance(ids[0], str) or ids[0] in used:
        raise ValueError("个人约定必须对应唯一声明。")
    used.add(ids[0])
    source = actions.get(ids[0])
    question = events.get(source.canonical_event_id or "") if source else None
    answer = actions.get(str(payload.get("authoritative_action_id")))
    actor = record.heard_by_actor_ids[0]
    seen = "已看过出示的材料，" if record.briefed_clue_id else ""
    if (not source or not question or not is_authenticated_player_declaration(session, source)
            or source.actor_id != actor or question.actor_id != actor or question.actor_type != ActorType.INVESTIGATOR
            or question.event_type != EventType.PLAYER_ACTION or not question.is_authoritative
            or question.structured_payload.get("authoritative_action_id") != source.action_id
            or question.text != source.text or question.created_at != source.created_at or positions[question.event_id] >= positions[event.event_id]
            or not answer or answer.created_at != event.created_at or answer.actor_id != session.keeper_id or answer.actor_type != ActorType.KEEPER
            or answer.canonical_event_id != event.event_id or answer.invalidated_by_rollback_version is not None
            or answer.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
            or event.actor_id != session.keeper_id or not event.is_authoritative
            or event.event_type != EventType.MANUAL_ACTION or event.created_at != record.created_at
            or event.text != answer.text or event.text != f"{record.npc_name} {seen}回应 · {KIND_LABELS[record.kind]}：{record.text}"
            or any(a.visible_to != [actor] or a.visibility_scope not in {
                VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET,
            } for a in (source, question, answer, event))):
        raise ValueError("个人约定的参与人、回答或可见范围不符。")
    expected = {"source_player_action_ids": ids, "source_actor_id": actor, "npc_id": record.npc_id,
                "npc_conversation_record_id": record.record_id, "control_type": "resolve_npc_dialogue",
                "pledge_decision": record.pledge_outcome or ("accept" if record.pledged_words else None)}
    if any(data.get(k) != v for data in (payload, answer.structured_action) for k, v in expected.items()):
        raise ValueError("个人约定与主持人确认不符。")
    if answer.structured_action.get("favor_response") != payload.get("favor_response"):
        raise ValueError("委托答复与主持人确认不符。")
    return source


def _validate_receipt(
    session: SessionState, record: NpcConversationRecord, event: SessionEvent, *,
    actions: dict[str, AuthoritativeAction], events: dict[str, SessionEvent],
    positions: dict[str, int], used: set[str],
) -> None:
    source = validate_dialogue_receipt(session, record, event, actions=actions, events=events,
                                       positions=positions, used=used)
    question = events[source.canonical_event_id]
    answer = actions[event.structured_payload["authoritative_action_id"]]
    if record.recognition or record.encounter:
        quote = source.structured_action.get("npc_conversation_reference")
        prior = next((r for r in session.npc_conversations if r.record_id == record.reply_to_record_id), None)
        if (not prior or not isinstance(quote, dict) or quote.get("record_id") != prior.record_id
                or quote.get("text") != prior.text or quote.get("npc_id") != record.npc_id
                or quote != question.structured_payload.get("npc_conversation_reference")
                or record.recognition and answer.structured_action.get("recognition_change") != "recognized"
                or record.encounter and (answer.structured_action.get("npc_encounter") != record.encounter.model_dump()
                                         or quote.get("encounter") != record.encounter.model_dump())):
            raise ValueError("相认答复没有引用原来亲耳听到的那句话。")
    elif record.investigation_plan_id:
        invitation = answered_invitation(session, source, record.source_scene_id)
        if (not invitation or invitation.approach_plan_id != record.investigation_plan_id
                or invitation.record_id != record.reply_to_record_id or invitation.npc_id != record.npc_id
                or positions.get(invitation.source_event_id, len(events)) >= positions[question.event_id]
                or source.structured_action["npc_conversation_reference"]
                != question.structured_payload.get("npc_conversation_reference")):
            raise ValueError("查访约定缺少守约者本人对邀约的回应。")
    elif record.pledged_words:
        target = {"npc_id": record.npc_id, "name": record.npc_name, "scene_id": record.source_scene_id}
        if record.pledged_words != source.text or any(
            data.get("pledge_to") != target for data in (source.structured_action, question.structured_payload)
        ):
            raise ValueError("登记的承诺并非原声明。")
    else:
        parent = referenced_pledge(session, source)
        quote = source.structured_action.get("npc_conversation_reference")
        if (not parent or parent.record_id != record.reply_to_record_id
                or parent.follow_ups[0].operator_id != session.keeper_id
                or quote != question.structured_payload.get("npc_conversation_reference")
                or quote.get("npc_id") != record.npc_id or quote.get("text") != parent.text
                or quote.get("status") != "open" or source.created_at < parent.created_at):
            raise ValueError("履约人没有引用原约定。")


def validate_personal_pledges(session: SessionState) -> None:
    personal = {p.plan_id for p in session.scenario.npc_investigation_plans if p.personal_invitation}
    promises = [r for r in session.npc_conversations if r.investigation_plan_id in personal]
    exchanges = [r for r in session.npc_conversations if r.is_pledge_exchange]
    reminders = [r for r in session.npc_conversations if (r.recognition or r.encounter) and r.reply_to_record_id]
    receipts = {e.event_id for e in session.timeline if e.actor_type == ActorType.KEEPER
                and e.structured_payload.get("pledge_decision") is not None}
    if not exchanges and not receipts and not promises and not reminders:
        return
    # Prior cases carry the actual conversations but not their old timeline or actions.
    archives = {m.source_session_id for m in session.campaign_world_memory_history}
    origins = {session.session_id}
    origins.update(e.structured_payload["original_session_id"] for e in session.timeline
                   if e.event_type == EventType.IMPORT and e.actor_type == ActorType.SYSTEM
                   and isinstance(e.structured_payload.get("original_session_id"), str))
    actions = {a.action_id: a for a in session.authoritative_actions}
    events = {e.event_id: e for e in session.timeline}
    positions = {key: i for i, key in enumerate(events)}
    opened: dict[str, NpcConversationRecord] = {}
    settled: set[str] = set()
    used: set[str] = set()
    for record in reminders:
        if record.source_session_id in origins:
            event = events.get(record.source_event_id)
            if not event:
                raise ValueError("相认经过缺少本人声明的答复。")
            _validate_receipt(session, record, event, actions=actions, events=events, positions=positions, used=used)
    for record in exchanges:
        if record.pledged_words:
            opened[record.record_id] = record
        else:
            parent = opened.get(record.reply_to_record_id or "")
            if (not parent or parent.record_id in settled or parent.heard_by_actor_ids != record.heard_by_actor_ids
                    or parent.npc_id != record.npc_id or parent.npc_name != record.npc_name
                    or not parent.follow_ups or parent.status.value != record.pledge_outcome
                    or parent.follow_ups[0].note != record.text or parent.follow_ups[0].created_at != record.created_at
                    or parent.follow_ups[0].session_id != record.source_session_id):
                raise ValueError("履约答复与原约定不一致。")
            settled.add(parent.record_id)
        if record.source_session_id not in origins:
            if record.source_session_id not in archives:
                raise ValueError("个人约定缺少前案来源。")
            continue
        event = events.get(record.source_event_id)
        if not event or event.event_id not in receipts:
            raise ValueError("个人约定缺少主持人的裁定。")
        receipts.remove(event.event_id)
        _validate_receipt(session, record, event, actions=actions, events=events, positions=positions, used=used)
    if receipts or settled != {r.record_id for r in opened.values() if r.follow_ups}:
        raise ValueError("个人约定缺少配对记录。")
    for promise in promises:
        event = events.get(promise.source_event_id)
        if not event or len(promise.heard_by_actor_ids) != 1:
            raise ValueError("查访约定缺少本场单独交谈。")
        _validate_receipt(session, promise, event, actions=actions, events=events, positions=positions, used=used)
