from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.personal_memory import link_recall
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import (
    investigator_scene, personal_timed_plot_recipients, present_investigators_at_scene,
)
from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, KeeperNextTimedPlotRequest, KeeperTimedPlotRequest, KeeperTimedPlotResponse, ParticipantKind,
    KeeperWorldTimeAdvanceRequest, KeeperWorldTimeResponse, SessionEvent, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.timed_plot import (
    TIMED_PLOT_NARRATION, TIMED_PLOT_PRIVATE_NARRATION, TIMED_PLOT_RESOLUTION, TimedPlotEntry,
    next_timed_plot_stop, timed_plot_is_due,
)
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.world_time import RecordedWorldTime

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def load_module_timed_plot(session: SessionState) -> None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not session.scenario.timed_plot or clock is None or not clock.clock_configured:
        return
    if session.timed_plot:
        if {entry.plan_id for entry in session.timed_plot} != {plan.plan_id for plan in session.scenario.timed_plot}:
            raise ValueError("本局固定事件与模组计划不一致，不能覆盖已保存的安排。")
        return
    session.timed_plot = [TimedPlotEntry.model_validate({
        **plan.model_dump(), "game_day": clock.game_day + plan.game_day - 1,
    }) for plan in session.scenario.timed_plot]


def advance_to_next_timed_plot(
    service: SessionService, session_id: str, request: KeeperNextTimedPlotRequest,
) -> KeeperWorldTimeResponse:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    service._validate_keeper_world_time_mutation(session, language=language)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if not request.advance_confirmed:
        raise ValueError("请明确确认桌上已经过这段时间。")
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if any(timed_plot_is_due(clock, entry) for entry in session.timed_plot):
        raise ValueError("先处理已到点的固定事件，再使用下一个时点快捷入口。")
    stop = next_timed_plot_stop(clock, session.timed_plot)
    if stop is None:
        raise ValueError("没有可以在本次时间范围内抵达的固定事件时点。")
    pending = bool(inspect_player_turn(session).source_actions)
    if pending:
        if not stop.checkpoint_count:
            raise ConflictError("还有调查员声明等待裁定，不能快捷跳时。请先处理声明，或手动推进确实已过的时间。")
        if not request.keep_pending_actions_confirmed:
            raise ValueError("请明确确认只推进到停点，所有待裁定行动继续保留。")
    elif request.keep_pending_actions_confirmed:
        raise ValueError("当前没有待裁定行动，请刷新后核对下一时点。")
    # Reuse the guarded write and its version check; the public receipt must not reveal event labels.
    return service.advance_keeper_world_time(session_id, KeeperWorldTimeAdvanceRequest(
        operator_id=request.operator_id, language_preference=language, expected_state_version=expected,
        elapsed_minutes=stop.elapsed_minutes, elapsed_interval_confirmed=True, reason="调查时间经过",
    ))


def resolve_timed_plot(
    service: SessionService, session_id: str, plan_id: str, request: KeeperTimedPlotRequest,
) -> KeeperTimedPlotResponse:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not request.confirmed:
        raise ValueError("请在已开始的团中核对事件，并明确确认本次处理。")
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    entry = next((entry for entry in session.timed_plot if entry.plan_id == plan_id), None)
    if entry is None:
        raise LookupError("找不到本局这条固定事件，请先设置游戏时钟。")
    if entry.status != "pending":
        raise ValueError("这条固定事件已处理，不能重复记录。")

    narrated = request.decision == "narrate"
    personal = narrated and entry.individual_narration
    if personal and entry.decision_group and not service.has_role_isolation(session_id):
        raise PermissionError("请先启用角色隔离，再向本人发布个人抉择。")
    recipient = request.recipient_actor_id
    if recipient is not None and not personal:
        raise ValueError("只有个人事件的发布可以填写单独接收者。")
    if request.expected_track_value is not None and not (personal and entry.track_branch):
        raise ValueError("只有分支事件的个人发布需要核对计量。")
    readings = dict(entry.track_at_delivery)
    shared = entry.shared_at_delivery
    if request.expected_shared_value is not None and not (narrated and entry.shared_branch):
        raise ValueError("只有发布全桌计量分支时才需要核对全桌数值。")
    visible_to: list[str] = []
    scope = VisibilityScope.KP_ONLY
    recorded_time = None
    if narrated:
        clock = session.canonical_state.world_time_state if session.canonical_state else None
        if clock is None or not timed_plot_is_due(clock, entry):
            raise ValueError("此事件尚未到点；如已不适用，可以提前跳过。")
        shared = entry.shared_reading(session)
        if request.expected_shared_value != shared:
            raise ConflictError("请重新核对本事件采用的全桌计量和主持提示，再确认发布。")
        recorded_time = RecordedWorldTime(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                                          calendar_date=game_calendar_date(clock.calendar_day_one, clock.game_day))
        scope = VisibilityScope.PUBLIC
        if personal:
            if recipient is None or recipient not in personal_timed_plot_recipients(session, entry):
                raise ValueError("请选择尚未收到这条事件且在场的一名真人调查员。")
            if entry.track_branch:
                value = entry.track_branch.current_value(session, recipient)
                if request.expected_track_value != value:
                    raise ConflictError("请重新核对这名调查员当前的个人计量与分支提示，再确认发布。")
                readings[recipient] = value
            visible_to = [recipient]
            scope = VisibilityScope.INVESTIGATOR_PRIVATE
        elif entry.scene_id is not None:
            visible_to = present_investigators_at_scene(session, entry.scene_id)
            if not visible_to:
                raise ValueError("此场景没有在场调查员，不能发布现场叙事。可保留待处理，或明确跳过。")
            scope = VisibilityScope.SHARED_SUBSET

    now = datetime.now(timezone.utc)
    payload_type = (
        TIMED_PLOT_PRIVATE_NARRATION if personal else TIMED_PLOT_NARRATION if narrated else "keeper_timed_plot_skip"
    )
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=scope, visible_to=visible_to,
        text=request.text if narrated else f"已跳过固定事件「{entry.title}」：{request.text}",
        structured_payload={"type": payload_type},
        is_authoritative=True, language_preference=language, created_at=now, recorded_world_time=recorded_time,
    )
    receipts = dict(entry.personal_receipts)
    locations = dict(entry.decision_locations)
    delivery: dict[str, str] = {}
    status = "narrated" if narrated else "skipped"
    if personal:
        actor = visible_to[0]
        receipts[actor] = event.event_id
        if entry.additional_decision_scene_ids:
            locations[actor] = investigator_scene(session, actor).scene_id
            delivery = {"decision_scene_id": locations[actor], "decision_actor_id": actor}
        if any(person.kind == ParticipantKind.HUMAN and person.actor_id not in receipts for person in session.participants):
            status = "pending"
    resolved = TimedPlotEntry.model_validate({
        **entry.model_dump(), "status": status, "resolution_event_id": event.event_id if status != "pending" else None,
        "personal_receipts": receipts, "decision_locations": locations,
        "track_at_delivery": readings, "shared_at_delivery": shared,
    })
    session.timed_plot = [resolved if old.plan_id == plan_id else old for old in session.timed_plot]
    if request.recall_revision:
        if not personal or not recipient:
            raise ValueError("私人回忆只能随逐人发布的事件送达本人。")
        link_recall(service, session, recipient, request.recall_revision, event, plan_id=entry.plan_id)
    session.timeline.append(event)
    service._append_audit_log(
        session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=request.operator_id,
        subject_id=plan_id, current_time=now,
        details={"control_type": TIMED_PLOT_RESOLUTION, "decision": request.decision, "event_id": event.event_id, **delivery},
    )
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason=TIMED_PLOT_RESOLUTION, language=language)
    return KeeperTimedPlotResponse(session_id=session_id, state_version=session.state_version, entry=resolved)
