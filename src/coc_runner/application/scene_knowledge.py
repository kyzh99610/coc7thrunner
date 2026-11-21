from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, LanguagePreference, ScenarioScene,
    SessionEvent, SessionState, VisibilityScope,
)
from coc_runner.domain.scenario_discovery_routes import discovery_route_recipients
from coc_runner.domain.scene_knowledge import (
    KeeperSceneIntroductionRequest, extended_scene_knowledge, is_scene_known_to_investigator,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def introduce_keeper_scene(
    service: SessionService, session_id: str, scene_id: str,
    request: KeeperSceneIntroductionRequest,
) -> SessionEvent:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    if not request.introduction_confirmed:
        raise ValueError("请确认向所选调查员介绍此处预览的地点内容。")
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    participants = {person.actor_id for person in session.participants}
    if len(request.actor_ids) != len(set(request.actor_ids)) or not set(request.actor_ids) <= participants:
        raise ValueError("请选择本团中不重复的调查员。")
    scene = next((item for item in session.scenario.scenes if item.scene_id == scene_id), None)
    if scene is None:
        raise LookupError("地点不存在。")
    if scene.visibility_scope != VisibilityScope.PUBLIC:
        raise ValueError("此地点原始资料有额外保密限制，不能通过此入口介绍。请使用另行审阅的安全叙事。")
    if request.source_discovery_event_id is not None:
        eligible = discovery_route_recipients(session, request.source_discovery_event_id)
        if not set(request.actor_ids) <= set(eligible.get(scene_id, ())):
            raise ValueError("此回执不能向所选调查员介绍该地点。请核对仍可用的地点和收件人。")
    new_recipients = [actor for actor in request.actor_ids if not is_scene_known_to_investigator(scene, actor)]
    if not new_recipients:
        raise ValueError("所选调查员已经知道这份地点介绍，没有新内容需要发送。")
    now = datetime.now(timezone.utc)
    event = append_scene_introduction(service, session, scene, actor_ids=new_recipients,
                                      operator_id=request.operator_id, language=language, current_time=now)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="keeper_scene_introduction", language=language)
    return event


def append_scene_introduction(
    service: SessionService, session: SessionState, scene: ScenarioScene, *, actor_ids: list[str],
    operator_id: str, language: LanguagePreference, current_time: datetime,
    clue_share_request_action_id: str | None = None,
) -> SessionEvent:
    """Append validated knowledge in the caller's single versioned save."""
    scene.known_to_actor_ids = extended_scene_knowledge(scene, tuple(actor_ids))
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.SHARED_SUBSET, visible_to=actor_ids,
        text=f"Keeper 向你介绍地点“{scene.title}”：{scene.summary}",
        structured_payload={"type": "keeper_scene_introduction", "scene_id": scene.scene_id,
                            **({"clue_share_request_action_id": clue_share_request_action_id}
                               if clue_share_request_action_id is not None else {})},
        language_preference=language, is_authoritative=True, created_at=current_time,
    )
    session.timeline.append(event)
    service._append_audit_log(
        session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=operator_id,
        subject_id=scene.scene_id, current_time=current_time,
        details={"control_type": "keeper_scene_introduction", "actor_ids": actor_ids},
    )
    return event
