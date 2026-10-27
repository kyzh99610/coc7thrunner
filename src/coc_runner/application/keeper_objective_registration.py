from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import uuid4

from coc_runner.domain.investigation_objectives import plan_improvised_objective
from coc_runner.domain.models import (
    ActiveSceneObjective, KeeperLiveControlResponse, KeeperObjectiveCreateRequest, ObjectiveOrigin,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def register_keeper_objective(
    service: SessionService, session_id: str, request: KeeperObjectiveCreateRequest,
) -> KeeperLiveControlResponse:
    if not isinstance(request, KeeperObjectiveCreateRequest):
        raise ValueError("登记目标需要当前版本、地点、目标文字、依据与单独确认。")
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    scene, definition = plan_improvised_objective(session, request)
    now = datetime.now(timezone.utc)
    source_id = f"keeper-control-{uuid4().hex}"
    scene.scene_objectives.append(definition)
    # Register only this goal: a hidden scene may contain other, still inactive objectives.
    session.progress_state.active_scene_objectives.append(ActiveSceneObjective(
        objective_id=definition.objective_id, text=definition.text, scene_id=scene.scene_id,
        origin=ObjectiveOrigin.SCENE, source_action_id=source_id, trigger_reason="keeper_improvised_objective",
    ))
    session.progress_state.last_updated_at = now
    text = f"临场调查目标已登记（仅 Keeper）：{definition.text}"
    service._append_keeper_live_control_record(
        session=session, operator_id=request.operator_id, current_time=now, language=language,
        target_id=definition.objective_id, control_type="objective_register", event_text=text,
        details={"objective_id": definition.objective_id, "objective_text": definition.text,
                 "scene_id": scene.scene_id, "reason": request.reason, "result": "registered", "keeper_only": True},
    )
    receipt = session.timeline[-1].event_id
    service.canonical_state_service.synchronize_session_state(session=session, current_time=now)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="keeper_live_control", language=language)
    return KeeperLiveControlResponse(
        message=text, session_id=session_id, state_version=session.state_version, language_preference=language,
        target_id=definition.objective_id, target_type="objective", receipt_event_id=receipt,
    )
