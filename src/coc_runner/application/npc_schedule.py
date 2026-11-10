from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, KeeperNpcScheduleCancelRequest, KeeperNpcScheduleRequest,
    KeeperNpcScheduleResponse, LanguagePreference, SessionEvent, SessionState, VisibilityScope,
)
from coc_runner.domain.npc_schedule import NpcScheduleEntry, validate_npc_schedule_registration
from coc_runner.domain.world_time import validate_world_time_position

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def load_module_npc_schedule(session: SessionState, *, current_time: datetime) -> None:
    """Called only while confirming the first clock or creating a follow-up case."""
    plans = session.scenario.npc_schedule
    if not plans:
        return
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if clock is None or not clock.clock_configured:
        return
    source_ids = {entry.source_plan_id for entry in session.npc_schedule if entry.source_plan_id}
    if source_ids == {plan.plan_id for plan in plans}:
        return
    if session.npc_schedule:
        raise ValueError("模组日程与现有计划不能安全合并，请核对存档；不会覆盖或重建已处理记录。")
    entries = [NpcScheduleEntry(
        source_plan_id=plan.plan_id, npc_id=plan.npc_id,
        expected_origin_scene_id=plan.expected_origin_scene_id, target_scene_id=plan.target_scene_id,
        game_day=clock.game_day + plan.game_day - 1, minute_of_day=plan.minute_of_day,
        title=plan.title, keeper_note=plan.keeper_note, created_at=current_time,
    ) for plan in plans]
    session.npc_schedule = entries
    session.timeline.append(SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=session.keeper_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, is_authoritative=True,
        text=f"已按本案起始游戏日载入 {len(entries)} 条模组 NPC 计划；尚未移动或公开人物。",
        structured_payload={"type": "module_npc_schedule_loaded", "anchor_game_day": clock.game_day,
                            "schedule_ids": [entry.schedule_id for entry in entries]},
        language_preference=session.language_preference, created_at=current_time,
    ))


def _commit(
    service: SessionService, session: SessionState, entry: NpcScheduleEntry, *, operator_id: str,
    expected_version: int, language: LanguagePreference, cancelled: bool = False, reason: str | None = None,
) -> KeeperNpcScheduleResponse:
    now = datetime.now(timezone.utc)
    control = "keeper_npc_schedule_cancelled" if cancelled else "keeper_npc_schedule_registered"
    message = "NPC 日程已取消，原记录保留；人物没有移动。" if cancelled else "NPC 日程已登记；到期后仍需 Keeper 确认，不会自动移动人物。"
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, text=f"{message} {entry.title}；{reason or entry.keeper_note}",
        is_authoritative=True, language_preference=language, created_at=now,
        structured_payload={"type": control, "schedule_id": entry.schedule_id, "npc_id": entry.npc_id,
                            "game_day": entry.game_day, "minute_of_day": entry.minute_of_day,
                            "origin_scene_id": entry.expected_origin_scene_id, "target_scene_id": entry.target_scene_id},
    )
    if cancelled:
        entry.status, entry.resolved_at = "cancelled", now
        entry.resolution_event_id, entry.resolution_reason = event.event_id, reason
    session.timeline.append(event)
    service._append_audit_log(session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=operator_id,
                              subject_id=entry.schedule_id, current_time=now,
                              details={"control_type": control, "schedule_id": entry.schedule_id, "npc_id": entry.npc_id})
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected_version, reason=control, language=language)
    return KeeperNpcScheduleResponse(message=message, session_id=session.session_id, state_version=session.state_version,
                                     schedule=entry.model_copy(deep=True), language_preference=language)


def register_npc_schedule(
    service: SessionService, session_id: str, request: KeeperNpcScheduleRequest,
) -> KeeperNpcScheduleResponse:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    if not request.registration_confirmed:
        raise ValueError("请明确确认登记这条 Keeper 私有日程。")
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    entry = NpcScheduleEntry(
        npc_id=request.npc_id, expected_origin_scene_id=request.expected_origin_scene_id,
        target_scene_id=request.target_scene_id, game_day=request.game_day,
        minute_of_day=validate_world_time_position(game_day=request.game_day, hour=request.hour, minute=request.minute),
        title=request.title, keeper_note=request.keeper_note,
    )
    validate_npc_schedule_registration(session, entry)
    session.npc_schedule.append(entry)
    return _commit(service, session, entry, operator_id=request.operator_id, expected_version=expected, language=language)


def cancel_npc_schedule(
    service: SessionService, session_id: str, schedule_id: str, request: KeeperNpcScheduleCancelRequest,
) -> KeeperNpcScheduleResponse:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    if not request.cancellation_confirmed:
        raise ValueError("请明确确认取消此日程，原记录仍会保留。")
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    entry = next((item for item in session.npc_schedule if item.schedule_id == schedule_id), None)
    if entry is None:
        raise LookupError("找不到本局这条 NPC 日程。")
    if entry.status != "pending":
        raise ValueError("此日程已经处理，不能重复取消。")
    return _commit(service, session, entry, operator_id=request.operator_id, expected_version=expected, language=language,
                   cancelled=True, reason=request.reason)
