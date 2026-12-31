"""Players pass things to whoever stands next to them, or put them away for good. The Keeper sees it and can put it right."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.inventory_adjustment import MAX_RUNTIME_INVENTORY_ITEMS
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import investigator_movement_blocker, investigator_scene, present_investigators_at_scene
from coc_runner.domain.models import (
    ActorType, EventType, LanguagePreference, ParticipantKind, SessionEvent, SessionState, SessionStatus, VisibilityScope,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService

ITEM_HANDOVER = "investigator_item_handover"
SPENT = "spent"


def handover_block_reason(session: SessionState, actor_id: str) -> str | None:
    if session.status != SessionStatus.ACTIVE:
        return "等这局开始或继续之后再交东西。"
    if reason := active_action_block_reason(session, actor_id):
        return reason
    if investigator_movement_blocker(
            session, actor_ids=(actor_id,), target_scene_id=investigator_scene(session, actor_id).scene_id):
        return "战斗或追逐时交东西要花时间，写在行动里。"
    return None


def people_beside(session: SessionState, actor_id: str) -> dict[str, str]:
    """Who could take something from this investigator right now."""
    here = present_investigators_at_scene(session, investigator_scene(session, actor_id).scene_id)
    return {person.actor_id: person.display_name for person in session.participants
            if person.kind == ParticipantKind.HUMAN and person.actor_id in here and person.actor_id != actor_id
            and (state := session.character_states.get(person.actor_id)) and not state.death_confirmed}


def hand_over(service: SessionService, session_id: str, actor_id: str, *, item: str, to: str) -> str:
    """`to` is a teammate, or SPENT for something used up or thrown away. Returns what happened, in words."""
    with service._ordinary_check_lock:
        session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
        giver = service._get_participant(session, actor_id, language=LanguagePreference.ZH_CN)
        if giver.kind != ParticipantKind.HUMAN:
            raise PermissionError("这要由玩家自己来。")
        if reason := handover_block_reason(session, actor_id):
            raise ConflictError(reason)
        own = session.character_states[actor_id].inventory
        if item not in own:
            raise ConflictError("你身上已经没有这件东西了。")
        now, name, audience = datetime.now(timezone.utc), item.strip(), [actor_id]
        if to == SPENT:
            text = f"{giver.display_name}用完或丢掉了“{name}”。"
        else:
            taker = people_beside(session, actor_id).get(to)
            if taker is None:
                raise ConflictError("对方不在你身边，没法当面给。")
            theirs = session.character_states[to].inventory
            if len(theirs) >= MAX_RUNTIME_INVENTORY_ITEMS:
                raise ConflictError(f"{taker}带的东西太多，拿不下了。")
            # A second torch stays a separate torch.
            carried = {thing.strip().casefold() for thing in theirs}
            received = name if name.casefold() not in carried else f"{name}（{giver.display_name}给的）"
            if received.casefold() in carried or len(received) > 120:
                raise ConflictError(f"{taker}已经有“{name}”了，请主持人来记。")
            theirs.append(received)
            session.character_states[to].last_updated_at = now
            audience.append(to)
            text = f"{giver.display_name}把“{name}”交给了{taker}。"
        own.remove(item)
        session.character_states[actor_id].last_updated_at = now
        session.timeline.append(SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=actor_id, actor_type=ActorType.INVESTIGATOR,
            visibility_scope=VisibilityScope.SHARED_SUBSET if len(audience) > 1 else VisibilityScope.INVESTIGATOR_PRIVATE,
            visible_to=audience, text=text, structured_payload={
                "control_type": ITEM_HANDOVER, "item_name": name, "destination_actor_id": None if to == SPENT else to},
            is_authoritative=True, language_preference=session.language_preference, created_at=now))
        expected = session.state_version
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason=ITEM_HANDOVER, language=LanguagePreference.ZH_CN)
        return text
