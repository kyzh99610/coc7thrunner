"""Talk across the table. It costs nobody their turn and changes nothing in the story."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActorType, EventType, KeeperLiveControlRequest, LanguagePreference, ParticipantKind, SessionEvent, SessionStatus, VisibilityScope,
)
from coc_runner.domain.table_talk import TABLE_TALK, TableTalkRequest

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def say_aside(service: SessionService, session_id: str, request: TableTalkRequest, *, keeper: bool = False, answers: Sequence[SessionEvent] = ()) -> SessionEvent:
    """``answers``: the questions the Keeper is replying to. The reply goes to whoever could hear them."""
    with service._ordinary_check_lock:
        session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
        if keeper:
            service._load_keeper_live_control_context(session_id, KeeperLiveControlRequest(operator_id=request.actor_id))
            who = "主持人"
        else:
            person = service._get_participant(session, request.actor_id, language=LanguagePreference.ZH_CN)
            if person.kind != ParticipantKind.HUMAN:
                raise PermissionError("这要由玩家自己来说。")
            who = person.display_name
        if session.status == SessionStatus.COMPLETED:
            raise ConflictError("本局已经结束了。")
        alone = answers[0].visible_to if answers else [request.actor_id] if request.private and not keeper else []
        now = datetime.now(timezone.utc)
        said = SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=request.actor_id, actor_type=ActorType.KEEPER if keeper else ActorType.INVESTIGATOR,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE if alone else VisibilityScope.PUBLIC, visible_to=list(alone),
            text=f"{who}：（{request.text}）", structured_payload={"control_type": TABLE_TALK, "said": request.text},
            language_preference=session.language_preference, created_at=now)
        session.timeline.append(said)
        expected = session.state_version
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason=TABLE_TALK, language=LanguagePreference.ZH_CN)
        return said
