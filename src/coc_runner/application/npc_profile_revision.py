from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ActorType, AuditActionType, EventType, SessionEvent, VisibilityScope
from coc_runner.domain.npc_profile_revision import (
    NPC_PROFILE_REVISION, KeeperNpcProfileRequest, plan_npc_profile_revision,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def revise_keeper_npc_profile(
    service: SessionService, session_id: str, npc_id: str, request: KeeperNpcProfileRequest,
) -> SessionEvent:
    loaded, language, _ = service._load_keeper_live_control_context(session_id, request)
    version = service._resolve_mutation_expected_version(loaded, request.expected_state_version, language=language)
    # Only persisted records prove that resources have not already been consumed.
    session = service.repository.get(session_id)
    if session is None or session.state_version != version:
        raise ConflictError("桌面已变化，请核对最新人物资料后再提交。")
    updated = plan_npc_profile_revision(session, npc_id, request)
    npc = next(item for item in session.scenario.npcs if item.npc_id == npc_id)
    before_profile = npc.combat_profile.model_dump(mode="json") if npc.combat_profile else None
    before_runtime = session.canonical_state.npc_runtime[npc_id].model_dump(mode="json")
    npc.combat_profile = request.combat_profile.model_copy(deep=True)
    session.canonical_state.npc_runtime[npc_id] = updated
    now = datetime.now(timezone.utc)
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, visible_to=[], is_authoritative=True,
        text=f"{npc.name} 的战斗资料已由 Keeper 核对保存；身份、所在地和知情范围未改变。",
        structured_payload={
            "control_type": NPC_PROFILE_REVISION, "npc_id": npc_id, "reason": request.reason,
            "profile_before": before_profile, "profile_after": npc.combat_profile.model_dump(mode="json"),
            "runtime_before": before_runtime, "runtime_after": updated.model_dump(mode="json"),
        }, language_preference=language, created_at=now,
    )
    session.timeline.append(event)
    session.state_version += 1
    session.updated_at = now
    service._append_audit_log(session, action=AuditActionType.KEEPER_LIVE_CONTROL,
        actor_id=request.operator_id, subject_id=npc_id, current_time=now,
        details={"control_type": NPC_PROFILE_REVISION, "event_id": event.event_id,
                 "initial_profile": before_profile is None})
    service._save_session(session, expected_version=version, reason=NPC_PROFILE_REVISION, language=language)
    return event
