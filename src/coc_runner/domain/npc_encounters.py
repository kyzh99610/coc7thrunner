"""A witnessed change of behaviour has a direction and a limited audience."""
from __future__ import annotations

from hashlib import sha256
from json import dumps
from typing import Iterable, TypeVar

from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    ActorType, AuditActionType, AuthoritativeAction, EventType, KeeperNpcConversationRequest, SessionState, VisibilityScope,
)
from coc_runner.domain.npc_conversation import (
    KIND_LABELS, NpcConversationKind, NpcConversationRecord, NpcEncounter, VisibleNpcConversation,
)
from coc_runner.domain.npc_dialogue import private_listeners
from coc_runner.domain.npc_investigation import available_npc_for_investigation
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration


Line = TypeVar("Line", NpcConversationRecord, VisibleNpcConversation)


def encounter_history(records: Iterable[Line]) -> dict[tuple[str, str], tuple[Line | None, Line]]:
    """Last familiar words and last appearance, within the supplied witness's history only."""
    result: dict[tuple[str, str], tuple[Line | None, Line]] = {}
    for record in records:
        if encounter := record.encounter:
            key = record.npc_id, encounter.peer_id
            prior = result.get(key)
            known = prior[0] if prior else None
            if known and (known.npc_name != record.npc_name or not known.encounter
                          or known.encounter.peer_name != encounter.peer_name):
                known = None
            result[key] = (record if encounter.manner == "familiar" else known, record)
    return result


def available_people(session: SessionState, scene_id: str) -> dict[str, list[str]]:
    people = {}
    for npc in session.scenario.npcs:
        try:
            available_npc_for_investigation(session, npc.npc_id)
        except (LookupError, ValueError):
            continue
        witnesses = private_listeners(session, npc.npc_id, scene_id=scene_id)
        if witnesses:
            people[npc.npc_id] = witnesses
    return people


def observe_encounter(session: SessionState, speaker: str, request: KeeperNpcConversationRequest) -> NpcEncounter:
    choice = request.encounter
    if (not choice or not choice.confirmed or speaker == choice.peer_npc_id
            or request.kind != NpcConversationKind.STATEMENT or request.publish_to_witnesses
            or request.private_listener_id or request.recognition or request.recognition_confirmed
            or request.investigation_plan_id or request.approach_plan_id):
        raise ValueError("请单独确认两名不同人物的碰面，不要同时登记其他对话。")
    people = available_people(session, session.current_scene.scene_id)
    witnesses = set(choice.witnesses)
    if (len(witnesses) != len(choice.witnesses)
            or not witnesses.issubset(people.get(speaker, []))
            or not witnesses.issubset(people.get(choice.peer_npc_id, []))):
        raise ValueError("两人须能在现场回应。请只选择在场、认识双方的目击者，不要重复。")
    peer = next(n for n in session.scenario.npcs if n.npc_id == choice.peer_npc_id)
    return NpcEncounter(peer_id=peer.npc_id, peer_name=peer.name, manner=choice.manner)


def _contrast(
    records: list[NpcConversationRecord], source: AuthoritativeAction, speaker: str,
) -> tuple[NpcConversationRecord, NpcConversationRecord] | None:
    quote = source.structured_action.get("npc_conversation_reference")
    if not isinstance(quote, dict) or source.visible_to != [source.actor_id]:
        return None
    history = encounter_history(r for r in records if source.actor_id in r.heard_by_actor_ids)
    for old, last in history.values():
        if (old and old.npc_id == speaker and old.record_id == quote.get("record_id")
                and last.encounter and last.encounter.manner == "stranger"
                and last.created_at <= source.created_at):
            return old, last
    return None


def reunion_candidate(
    session: SessionState, source: AuthoritativeAction, speaker: str,
) -> tuple[NpcConversationRecord, NpcConversationRecord] | None:
    pair = _contrast(session.npc_conversations, source, speaker)
    if not pair or not is_authenticated_player_declaration(session, source):
        return None
    old, _ = pair
    if not (encounter := old.encounter):
        return None
    scene_id = investigator_scene(session, source.actor_id).scene_id
    people = available_people(session, scene_id)
    names = {npc.npc_id: npc.name for npc in session.scenario.npcs}
    if (source.actor_id not in people.get(speaker, []) or source.actor_id not in people.get(encounter.peer_id, [])
            or names.get(speaker) != old.npc_name or names.get(encounter.peer_id) != encounter.peer_name):
        return None
    return pair


def encounter_receipt(records: Iterable[NpcConversationRecord]) -> dict[str, str]:
    """An independent consistency check for a single observation or an ordered handoff."""
    rows = [
        [r.record_id, r.source_session_id, r.source_scene_id, r.source_event_id, r.created_at.isoformat(),
         r.npc_id, r.npc_name, r.encounter.peer_id, r.encounter.peer_name, r.encounter.manner,
         r.heard_by_actor_ids, r.text, r.reply_to_record_id]
        for r in records if r.encounter
    ]
    return {"encounter_digest": sha256(dumps(rows, separators=(",", ":")).encode()).hexdigest()} if rows else {}


def validate_encounters(session: SessionState) -> None:
    events = {e.event_id: e for e in session.timeline
              if e.actor_type == ActorType.KEEPER and "npc_encounter" in e.structured_payload}
    records = [r for r in session.npc_conversations if r.encounter]
    receipts = [a for a in session.audit_log if a.action == AuditActionType.KEEPER_LIVE_CONTROL
                and a.actor_id == session.keeper_id and "encounter_digest" in a.details]
    if not records and not events and not receipts:
        return
    origins = {session.session_id}
    origins.update(e.structured_payload.get("original_session_id") for e in session.timeline
                   if e.actor_type == ActorType.SYSTEM and e.event_type == EventType.IMPORT
                   and isinstance(e.structured_payload.get("original_session_id"), str))
    archives = {m.source_session_id for m in session.campaign_world_memory_history}
    # A follow-up inherits observations but not the old session's timeline or audit log.
    inherited = encounter_receipt(r for r in records if r.source_session_id not in origins)
    handoff = [a.details["encounter_digest"] for a in receipts if a.details.get("control_type") == "follow_up_session_started"]
    if handoff != list(inherited.values()):
        raise ValueError("前案移交的碰面经过与目击者不符。")
    proofs = {a.subject_id: a for a in receipts if a.details.get("control_type") != "follow_up_session_started"}
    positions = {e.event_id: i for i, e in enumerate(session.timeline)}
    names = {n.npc_id: n.name for n in session.scenario.npcs}
    actions = {a.action_id: a for a in session.authoritative_actions}
    last = -1
    for i, record in enumerate(records):
        if record.source_session_id not in origins:
            if record.source_session_id not in archives or last >= 0:
                raise ValueError("人物碰面缺少前案来源或顺序不符。")
            continue
        event = events.pop(record.source_event_id, None)
        encounter = record.encounter
        proof = proofs.pop(record.record_id, None)
        if (not event or not encounter or event.actor_id != session.keeper_id
                or not proof or proof.created_at != record.created_at
                or proof.details["encounter_digest"] != encounter_receipt([record])["encounter_digest"]
                or event.event_type != EventType.MANUAL_ACTION or not event.is_authoritative
                or event.visibility_scope != VisibilityScope.SHARED_SUBSET or event.visible_to != record.heard_by_actor_ids
                or positions[event.event_id] <= last or event.created_at != record.created_at
                or names.get(encounter.peer_id) != encounter.peer_name or names.get(record.npc_id) != record.npc_name
                or event.structured_payload.get("npc_encounter") != encounter.model_dump()
                or event.structured_payload.get("npc_id") != record.npc_id):
            raise ValueError("碰面的两人、先后顺序或目击者与主持人确认不符。")
        last = positions[event.event_id]
        payload = event.structured_payload
        if record.reply_to_record_id:
            # The shared private-dialogue validator checks both action receipts and the exact quotation.
            ids = payload.get("source_player_action_ids")
            source = actions.get(ids[0]) if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) else None
            pair = _contrast(records[:i], source, record.npc_id) if source else None
            if (not source or not pair or pair[0].encounter != encounter
                    or positions.get(source.canonical_event_id, -1) <= positions.get(pair[1].source_event_id, -1)):
                raise ValueError("相认须由目击者在两次碰面后引用旧话。")
        elif (payload.get("control_type") != "record_npc_conversation" or payload.get("record_id") != record.record_id
              or event.text != f"{record.npc_name} · {KIND_LABELS[record.kind]}：{record.text}"):
            raise ValueError("人物碰面缺少当时的原话。")
    if events or (proofs and not any(a.action == AuditActionType.ROLLBACK for a in session.audit_log)):
        raise ValueError("缺少守秘人已确认的人物碰面记录。")
