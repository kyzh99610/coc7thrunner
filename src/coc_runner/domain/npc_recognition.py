"""Private changes in recognition never erase a witness, a promise or a person's motives."""
from __future__ import annotations

from hashlib import sha256
from json import dumps

from coc_runner.domain.models import (
    ActorType, AuditActionType, AuthoritativeAction, EventType, KeeperNpcConversationRequest,
    KeeperNpcDialogueResolutionRequest, SessionState,
)
from coc_runner.domain.npc_conversation import NpcConversationKind, NpcConversationRecord, RecognitionBeat
from coc_runner.domain.npc_investigation import available_npc_for_investigation
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration


def recognition_gaps(session: SessionState) -> dict[tuple[str, str], NpcConversationRecord]:
    gaps = {}
    for record in session.npc_conversations:
        if change := record.recognition:
            key = (record.npc_id, record.heard_by_actor_ids[0])
            if change.kind == "recognized":
                gaps.pop(key, None)
            else:
                gaps[key] = record
    return gaps


def forgot_listener(gap: NpcConversationRecord | None) -> bool:
    return bool(gap and gap.recognition and gap.recognition.kind == "forgot_you")


def firsthand(record: NpcConversationRecord, actor: str) -> bool:
    return (actor in record.heard_by_actor_ids and not record.recognition
            and not record.encounter and not record.report_delivery)


def _verify_change(
    previous: NpcConversationRecord | None, memory: NpcConversationRecord | None, change: RecognitionBeat,
    npc_id: str, name: str, actor: str,
) -> None:
    if (not memory or not firsthand(memory, actor) or memory.npc_id != npc_id or memory.npc_name != name):
        raise ValueError("只能用本人和这位在场人物之间的旧话，不能用转述或远程回报。")
    if change.kind == "recognized":
        if not previous or not previous.recognition or previous.recognition.memory_id != memory.record_id:
            raise ValueError("没有与这段旧话相符的待相认经历。")
    elif previous:
        raise ValueError("两人之间已有待相认经历，请先处理原来的变化。")


def check_encounter(session: SessionState, npc_id: str, name: str, request: KeeperNpcConversationRequest) -> None:
    change = request.recognition
    actor = request.private_listener_id
    if (not change or not actor or not request.recognition_confirmed or request.kind != NpcConversationKind.STATEMENT
            or request.approach_plan_id or request.investigation_plan_id or request.publish_to_witnesses):
        raise ValueError("请单独确认双方的相认经过，不能同时登记邀约、任务或公开对话。")
    available_npc_for_investigation(session, npc_id)
    memory = next((r for r in session.npc_conversations if r.record_id == change.memory_id), None)
    _verify_change(recognition_gaps(session).get((npc_id, actor)), memory, change, npc_id, name, actor)


def reminder_matches(gap: NpcConversationRecord | None, source: AuthoritativeAction) -> bool:
    quote = source.structured_action.get("npc_conversation_reference")
    return bool(gap and gap.recognition and isinstance(quote, dict)
                and source.actor_id in gap.heard_by_actor_ids and source.visible_to == [source.actor_id]
                and gap.created_at <= source.created_at and quote.get("record_id") == gap.recognition.memory_id
                and quote.get("npc_id") == gap.npc_id and quote.get("npc_name") == gap.npc_name)


def recognition_reply(
    session: SessionState, npc_id: str, source: AuthoritativeAction, request: KeeperNpcDialogueResolutionRequest,
) -> RecognitionBeat | None:
    gap = recognition_gaps(session).get((npc_id, source.actor_id))
    if forgot_listener(gap) and (request.pledge_decision in {"fulfilled", "broken", "closed"}
                                 or request.investigation_plan_id and any(
                                     p.plan_id == request.investigation_plan_id and p.personal_invitation
                                     for p in session.scenario.npc_investigation_plans)):
        raise ValueError("人物还没有认出对方，不能凭旧交情处理私约或个人邀约。请先核对相认经过。")
    if not request.restore_recognition:
        return None
    if (not gap or not gap.recognition or not reminder_matches(gap, source)
            or not is_authenticated_player_declaration(session, source)
            or request.kind != NpcConversationKind.STATEMENT or request.pledge_decision
            or request.investigation_plan_id or request.clue_seen):
        raise ValueError("相认需要本人在事后私下引用当时的旧话，不能同时改变约定或登记出示。")
    available_npc_for_investigation(session, npc_id)
    return RecognitionBeat(kind="recognized", memory_id=gap.recognition.memory_id)


def recognition_proof(record: NpcConversationRecord, memory: NpcConversationRecord) -> str:
    # Bind the original words, not their mutable verification status or later follow-ups.
    assert record.recognition
    identity = [
        record.record_id, record.source_event_id, record.source_scene_id, record.source_session_id,
        record.npc_id, record.npc_name, record.heard_by_actor_ids, record.text,
        record.recognition.kind, record.reply_to_record_id,
        memory.record_id, memory.source_event_id, memory.heard_by_actor_ids, memory.text,
    ]
    return sha256(dumps(identity, separators=(",", ":")).encode()).hexdigest()


def recognition_audit(session: SessionState, record: NpcConversationRecord) -> dict[str, str]:
    if not record.recognition:
        return {}
    memory = next(r for r in session.npc_conversations if r.record_id == record.recognition.memory_id)
    return {"recognition_proof": recognition_proof(record, memory)}


def validate_recognition(session: SessionState) -> None:
    changes = [r for r in session.npc_conversations if r.recognition]
    marks = {e.event_id: e for e in session.timeline if e.actor_type == ActorType.KEEPER
             and e.structured_payload.get("recognition_change") is not None}
    proofs = {a.subject_id: a for a in session.audit_log if a.action == AuditActionType.KEEPER_LIVE_CONTROL
              and a.actor_id == session.keeper_id and a.details.get("recognition_proof")}
    if not changes and not marks and not proofs:
        return
    origins = {session.session_id}
    origins.update(e.structured_payload.get("original_session_id") for e in session.timeline
                   if e.actor_type == ActorType.SYSTEM and e.event_type == EventType.IMPORT
                   and isinstance(e.structured_payload.get("original_session_id"), str))
    archives = {m.source_session_id for m in session.campaign_world_memory_history}
    positions = {event.event_id: i for i, event in enumerate(session.timeline)}
    questions = {a.action_id: a for a in session.authoritative_actions}
    seen: dict[str, NpcConversationRecord] = {}
    gaps: dict[tuple[str, str], NpcConversationRecord] = {}
    personal = {p.plan_id for p in session.scenario.npc_investigation_plans if p.personal_invitation}
    last = -1
    for record in session.npc_conversations:
        current = record.source_session_id in origins
        if current and (record.pledge_outcome or record.approach_plan_id in personal
                        or record.investigation_plan_id in personal):
            if any(forgot_listener(gaps.get((record.npc_id, actor))) for actor in record.heard_by_actor_ids):
                raise ValueError("这次私约或邀约发生在认出本人之前。")
        if change := record.recognition:
            actor, = record.heard_by_actor_ids
            key = (record.npc_id, actor)
            memory = seen.get(change.memory_id)
            _verify_change(gaps.get(key), memory, change, record.npc_id, record.npc_name, actor)
            if current:
                event = marks.pop(record.source_event_id, None)
                proof = proofs.pop(record.record_id, None)
                if (not event or not proof or proof.created_at != record.created_at
                        or not memory or memory.created_at > record.created_at
                        or positions.get(memory.source_event_id, -1) >= positions[event.event_id]
                        or positions[event.event_id] <= last or record.private_address == bool(record.reply_to_record_id)
                        or event.structured_payload["recognition_change"] != change.kind
                        or proof.details["recognition_proof"] != recognition_proof(record, memory)):
                    raise ValueError("相认经过与主持人确认的原话、顺序或听众不符。")
                if record.reply_to_record_id:
                    source = questions.get(str(proof.details.get("source_player_action_id")))
                    if (not source or not reminder_matches(gaps[key], source)
                            or event.structured_payload.get("source_player_action_ids") != [source.action_id]
                            or positions.get(source.canonical_event_id, -1) <= positions.get(gaps[key].source_event_id, -1)):
                        raise ValueError("不能用相认变故之前的旧声明代替本人回应。")
                last = positions[event.event_id]
            elif record.source_session_id not in archives:
                raise ValueError("相认经过缺少前案来源。")
            if change.kind == "recognized":
                del gaps[key]
            else:
                gaps[key] = record
        seen[record.record_id] = record
    if marks or proofs and not any(a.action == AuditActionType.ROLLBACK for a in session.audit_log):
        raise ValueError("相认经过缺少对应的单独对话。")
