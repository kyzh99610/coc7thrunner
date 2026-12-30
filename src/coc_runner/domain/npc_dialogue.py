from __future__ import annotations

from coc_runner.domain.clue_action_reference import ClueRecipient, clue_action_reference, read_clue_reference
from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
from coc_runner.domain.models import (
    ActorType, AuthoritativeAction, AuthoritativeActionSource, EventType, ParticipantKind, SessionState, VisibilityScope,
)
from coc_runner.domain.npc_conversation import KIND_LABELS, NpcConversationRecord, npc_conversation_witnesses
from coc_runner.domain.npc_pledge import check_pledge_recipient


KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE = "keeper_supervised_npc_dialogue_resolution"


def private_listeners(session: SessionState, npc_id: str, *, scene_id: str | None = None) -> list[str]:
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if not runtime or session.status.value not in {"active", "paused"}:
        return []
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    scene_id = scene_id or session.current_scene.scene_id
    if (runtime.active_scene_id or session.current_scene.scene_id) != scene_id:
        return []
    local = [actor for actor in present_investigators_at_scene(session, scene_id) if actor in humans]
    try:
        return npc_conversation_witnesses(runtime, current_scene_id=scene_id, scene_witness_ids=local)
    except ValueError:
        return []


def validate_private_addresses(session: SessionState, records: list[NpcConversationRecord], origins: set[str]) -> None:
    events = {event.event_id: event for event in session.timeline}
    for record in records:
        event = events.get(record.source_event_id)
        if (not event or record.source_session_id not in origins or event.actor_id != session.keeper_id
                or event.actor_type != ActorType.KEEPER or event.event_type != EventType.MANUAL_ACTION
                or not event.is_authoritative or event.created_at != record.created_at
                or event.visibility_scope != VisibilityScope.SHARED_SUBSET or event.visible_to != record.heard_by_actor_ids
                or event.structured_payload.get("record_id") != record.record_id
                or event.structured_payload.get("npc_id") != record.npc_id
                or event.text != f"{record.npc_name} · {KIND_LABELS[record.kind]}：{record.text}"
                or event.structured_payload.get("control_type") != (
                    "record_npc_approach" if record.approach_plan_id else "record_npc_conversation"
                )
                or event.structured_payload.get("private_address") is not True):
            raise ValueError("单独交谈的听众、人物或原始记录不符。")


def clue_recipient(session: SessionState, actor_id: str, npc_id: str) -> ClueRecipient:
    scene_id = investigator_scene(session, actor_id).scene_id
    npc = next((item for item in session.scenario.npcs if item.npc_id == npc_id), None)
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    # Do not distinguish an undisclosed character from a guessed or absent one.
    if (npc and runtime and (runtime.active_scene_id or session.current_scene.scene_id) == scene_id
            and actor_id in present_investigators_at_scene(session, scene_id)):
        try:
            npc_conversation_witnesses(runtime, current_scene_id=scene_id, scene_witness_ids=[actor_id])
        except ValueError:
            pass
        else:
            return ClueRecipient(npc_id=npc_id, name=npc.name, scene_id=scene_id)
    raise ValueError("请选择你在这里已经认识且在场的人物。")


def confirmed_briefing(session: SessionState, source: AuthoritativeAction, npc_id: str) -> tuple[str, ...]:
    quote = read_clue_reference(source.structured_action)
    if (not quote or not quote.show_to or quote.show_to.npc_id != npc_id
            or source.source_type != AuthoritativeActionSource.HUMAN_PLAYER
            or source.visibility_scope != VisibilityScope.SHARED_SUBSET or source.visible_to != [source.actor_id]):
        raise ValueError("只有调查员主动向此人出示线索时，才能确认对方看过。")
    current, _ = clue_action_reference(
        session.scenario.clues, clue_id=quote.clue_id, actor_id=source.actor_id, candidate_witness_ids=[],
        comparison_clue_ids=[item.clue_id for item in quote.comparison_clues],
    )
    if any(now.text_is_excerpt or (then.title, then.text) != (now.title, now.text)
           for then, now in zip(quote.materials, current.materials, strict=True)):
        raise ValueError("出示的材料已更正，请先核对原声明，再由玩家重新出示。")
    return tuple(item.clue_id for item in quote.materials)


def validate_clue_briefings(
    session: SessionState, records: list[NpcConversationRecord], origins: set[str],
) -> None:
    """Check the original private exchange, not current presence or a later correction."""
    actions = {a.action_id: a for a in session.authoritative_actions}
    events = {e.event_id: e for e in session.timeline}
    indices = {key: i for i, key in enumerate(events)}
    npcs = {npc.npc_id for npc in session.scenario.npcs}
    clues = {clue.clue_id for clue in session.scenario.clues}
    seen: set[str] = set()
    for record in records:
        reply = events.get(record.source_event_id)
        data = reply.structured_payload if reply else {}
        keys = data.get("source_player_action_ids")
        if not isinstance(keys, list) or len(keys) != 1 or not isinstance(keys[0], str):
            raise ValueError("出示记录缺少原始声明。")
        source = actions.get(keys[0])
        question = events.get(source.canonical_event_id) if source and source.canonical_event_id else None
        quote = read_clue_reference(source.structured_action) if source else None
        witness = record.heard_by_actor_ids
        if (not source or not question or not reply or not quote or not quote.show_to
                or source.action_id in seen or record.source_session_id not in origins
                or record.npc_id not in npcs or not clues.issuperset(record.briefed_clue_ids)
                or tuple(item.clue_id for item in quote.materials) != record.briefed_clue_ids
                or quote.show_to.npc_id != record.npc_id
                or quote.show_to.scene_id != record.source_scene_id or quote.show_to.name != record.npc_name):
            raise ValueError("出示记录与调查员的原始材料或人物不符。")
        if (source.source_type != AuthoritativeActionSource.HUMAN_PLAYER
                or source.actor_type != ActorType.INVESTIGATOR or source.structured_action.get("type") != "free_text_action"
                or source.actor_id != question.actor_id or witness != [source.actor_id]
                or question.actor_type != ActorType.INVESTIGATOR or question.event_type != EventType.PLAYER_ACTION
                or question.structured_payload.get("authoritative_action_id") != source.action_id
                or question.structured_payload.get("clue_reference") != source.structured_action.get("clue_reference")
                or not question.is_authoritative or not reply.is_authoritative
                or indices[question.event_id] >= indices[reply.event_id]
                or any(item.visibility_scope != VisibilityScope.SHARED_SUBSET or item.visible_to != witness
                       for item in (source, question, reply))):
            raise ValueError("出示记录缺少对应的调查员私下声明。")
        answer = actions.get(str(data.get("authoritative_action_id")))
        if (not answer or answer.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
                or answer.canonical_event_id != reply.event_id or answer.actor_id != session.keeper_id
                or answer.visibility_scope != VisibilityScope.SHARED_SUBSET or answer.visible_to != witness
                or any(answer.structured_action.get(k) != data.get(k) for k in (
                    "briefed_clue_id", "additional_briefed_clue_ids", "npc_id", "type",
                    "source_player_action_ids", "npc_conversation_record_id"))
                or data.get("additional_briefed_clue_ids", []) != record.additional_briefed_clue_ids
                or reply.actor_id != session.keeper_id or reply.actor_type != ActorType.KEEPER
                or reply.event_type != EventType.MANUAL_ACTION or reply.created_at != record.created_at
                or data.get("type") != KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE
                or data.get("npc_id") != record.npc_id or data.get("npc_conversation_record_id") != record.record_id
                or data.get("briefed_clue_id") != record.briefed_clue_id):
            raise ValueError("出示记录与调查员的原始材料或 Keeper 确认不符。")
        seen.add(source.action_id)


def npc_dialogue_witnesses(
    session: SessionState, source: AuthoritativeAction, npc_id: str,
) -> list[str]:
    """A reply stays within both the original question audience and present witnesses."""
    actor = next((actor for actor in session.participants if actor.actor_id == source.actor_id), None)
    if actor is None or actor.kind != ParticipantKind.HUMAN:
        raise ValueError("只能回应真人调查员的待裁定声明。")
    if not npc_id.strip():
        raise ValueError("请选择实际回应的人物；回答尚未保存。")
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or npc_id not in {npc.npc_id for npc in session.scenario.npcs}:
        raise ValueError("当前案件没有这个 NPC；前案人物需先带回。")
    scene_id = investigator_scene(session, source.actor_id).scene_id
    check_pledge_recipient(session, source, npc_id, scene_id)
    if "favor_to" in source.structured_action:
        from coc_runner.domain.npc_favor import check_recipient

        check_recipient(session, source, npc_id)
    quote = read_clue_reference(source.structured_action)
    if quote and quote.show_to and (npc_id != quote.show_to.npc_id or scene_id != quote.show_to.scene_id):
        raise ValueError("只能由调查员指定的人物在原地点回应出示请求。")
    if not runtime.present_in_scene or (runtime.active_scene_id or session.current_scene.scene_id) != scene_id:
        raise ValueError("NPC 不在提问者当前地点；请先会合，不能远程代答。")
    present = present_investigators_at_scene(session, scene_id)
    if source.actor_id not in present:
        raise ValueError("提问者不在场；请先恢复其出席，或另用 Keeper 叙事处理。")
    if source.visibility_scope == VisibilityScope.PUBLIC:
        original = {actor.actor_id for actor in session.participants}
    elif source.visibility_scope in {VisibilityScope.SHARED_SUBSET, VisibilityScope.INVESTIGATOR_PRIVATE}:
        original = {source.actor_id, *source.visible_to}
    else:
        raise ValueError("这条声明没有调查员可见范围，不能登记公开对话。")
    witnesses = npc_conversation_witnesses(
        runtime, current_scene_id=scene_id,
        scene_witness_ids=[actor_id for actor_id in present if actor_id in original],
    )
    if source.actor_id not in witnesses:
        raise ValueError("提问者尚未认识此 NPC；请先单独介绍人物。")
    return witnesses
