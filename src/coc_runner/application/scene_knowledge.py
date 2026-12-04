from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, LanguagePreference, ParticipantKind, ScenarioScene,
    SessionEvent, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.scenario_discovery_routes import clue_share_route_recipients, discovery_route_recipients
from coc_runner.domain.scene_knowledge import (
    KEEPER_SCENE_TRAVEL_PERMISSION, KeeperSceneIntroductionRequest, extended_scene_knowledge,
    is_manual_entry_scene, is_scene_known_to_investigator, manual_entry_recipients,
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
    discovery_id, share_id = request.source_discovery_event_id, request.source_clue_share_event_id
    if discovery_id and share_id:
        raise ValueError("地点介绍只可引用一条发现或交接回执。")
    if discovery_id or share_id:
        eligible = (discovery_route_recipients(session, discovery_id) if discovery_id
                    else clue_share_route_recipients(session, share_id or ""))
        if not set(request.actor_ids) <= set(eligible.get(scene_id, ())):
            raise ValueError("此回执不能向所选调查员介绍该地点。请核对仍可用的地点和收件人。")
    travel_recipients = []
    if request.travel_permission_confirmed:
        gate = session.canonical_state.scene_gate_runtime.get(scene_id)
        if (session.status != SessionStatus.ACTIVE or discovery_id or share_id
                or not is_manual_entry_scene(scene, authored=session.scenario.authoring_source is not None,
                                             gate_status=gate.status if gate else None)):
            raise ValueError("只能在进行中的原创剧本里，向所选调查员开放原本由 Keeper 手动开放的地点。")
        human_ids = {person.actor_id for person in session.participants if person.kind == ParticipantKind.HUMAN}
        if not set(request.actor_ids) <= human_ids:
            raise ValueError("这里只能向本桌的真人调查员开放前往。")
        existing = manual_entry_recipients(session.timeline, keeper_id=session.keeper_id, scene_id=scene_id)
        travel_recipients = [actor for actor in request.actor_ids if actor not in existing]
    new_recipients = [actor for actor in request.actor_ids if not is_scene_known_to_investigator(scene, actor)]
    if request.travel_permission_confirmed and not travel_recipients:
        raise ValueError("所选调查员已可以申请前往此地，无需重复开放。")
    if not new_recipients and not travel_recipients:
        raise ValueError("所选调查员已经知道这份地点介绍，没有新内容需要发送。")
    now = datetime.now(timezone.utc)
    if new_recipients:
        event = append_scene_introduction(service, session, scene, actor_ids=new_recipients,
                                          operator_id=request.operator_id, language=language, current_time=now,
                                          source_clue_share_event_id=share_id)
    if travel_recipients:
        event = SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.SHARED_SUBSET, visible_to=travel_recipients,
            text=f"Keeper 已开放“{scene.title}”的前往申请。你可以在行动中选择此地点；确认前仍留在原处。",
            structured_payload={"type": KEEPER_SCENE_TRAVEL_PERMISSION, "scene_id": scene_id},
            language_preference=language, is_authoritative=True, created_at=now,
        )
        session.timeline.append(event)
        service._append_audit_log(
            session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=request.operator_id,
            subject_id=scene_id, current_time=now,
            details={"control_type": KEEPER_SCENE_TRAVEL_PERMISSION, "actor_ids": travel_recipients},
        )
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="keeper_scene_introduction", language=language)
    return event


def append_scene_introduction(
    service: SessionService, session: SessionState, scene: ScenarioScene, *, actor_ids: list[str],
    operator_id: str, language: LanguagePreference, current_time: datetime,
    clue_share_request_action_id: str | None = None,
    source_clue_share_event_id: str | None = None,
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
        details={"control_type": "keeper_scene_introduction", "actor_ids": actor_ids,
                 **({"source_clue_share_event_id": source_clue_share_event_id} if source_clue_share_event_id else {})},
    )
    return event
