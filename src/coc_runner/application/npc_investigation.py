from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from coc_runner.domain.dice import roll_d100
from coc_runner.domain.companion_care import CompanionCare
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.document_pairing import pairing_allowed
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import (
    ActionEffects, ActorType, AuditActionType, AuthoritativeActionSource, ClueProgressState, ClueStateEffect,
    KeeperCompanionCareRequest, KeeperCompanionRuleRequest, KeeperMidwayReplyRequest, ParticipantKind,
    EffectContractOrigin, EventType, KeeperNpcInvestigationDecisionRequest, KeeperNpcInvestigationReasonRequest,
    KeeperNpcInvestigationReportRequest, KeeperNpcInvestigationResponse, KeeperNpcInvestigationStartRequest,
    KeeperLeaveLetterRequest, KeeperNpcDispatchRequest, KeeperNpcMidwayRequest, KeeperNpcRelocationRequest,
    LanguagePreference, ParticipantAttendanceStatus, ScenarioClue, SessionEvent, SessionState, SessionStatus,
    VisibilityScope,
)
from coc_runner.domain.npc_agenda import CHOICE, choice_text, next_searches, search_priorities
from coc_runner.domain.npc_conversation import NpcConversationKind, NpcConversationRecord, conversation_text
from coc_runner.domain.npc_chronology import dialogue_time
from coc_runner.domain.npc_letter import AddressedReport, can_open, deposit_options, enclosure_digest
from coc_runner.domain.npc_midway import (
    DECISIONS, MIDWAY_KIND, REPLY_KIND, contact_blocker, midway_recipients, midway_text, review_evidence,
)
from coc_runner.domain.npc_investigation import (
    MAX_NPC_INVESTIGATIONS, MidwayReceipt, MidwayReply, NpcInvestigation, NpcInvestigationPlan, NpcInvestigationSpec, NpcSearchChoice,
    available_npc_for_investigation, check_independent_investigation, investigation_branch_blocker, npc_investigation_is_due,
    partner_blocker,
    investigation_briefing, report_text, require_investigation_promise,
)
from coc_runner.domain.npc_investigation_breaks import CONTINUE, INTERRUPT, break_payload, interrupt, resume
from coc_runner.domain.npc_scene_travel import require_report_meeting
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator
from coc_runner.domain.secrets import is_clue_known_to_investigator

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def _context(
    service: SessionService, session_id: str, request: KeeperNpcInvestigationDecisionRequest | KeeperNpcInvestigationStartRequest,
) -> tuple[SessionState, LanguagePreference, int]:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not request.confirmed:
        raise ValueError("请在已开始的团中明确确认本次 NPC 调查操作。")
    service._require_no_active_development_phase(session, language)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    return session, language, expected


def _get_task(session: SessionState, task_id: str, *, status: str, allow_suspended: bool = False) -> NpcInvestigation:
    task = next((item for item in session.npc_investigations if item.task_id == task_id), None)
    if task is None:
        raise LookupError("找不到本局这条 NPC 调查。")
    if task.status == "suspended" and status == "pending":
        if allow_suspended:
            return task
        raise ValueError("这项查访已暂停，请核对实际地点并续办后再处理。")
    if task.status != status:
        raise ValueError("这条调查不在所需状态，不能重复处理。")
    return task


def _private_event(
    session: SessionState, language: LanguagePreference, kind: str, text: str, *, at: datetime | None = None,
) -> SessionEvent:
    event = SessionEvent(event_type=EventType.MANUAL_ACTION, actor_id=session.keeper_id, actor_type=ActorType.KEEPER,
                         visibility_scope=VisibilityScope.KP_ONLY, language_preference=language,
                         text=text, structured_payload={"type": kind}, created_at=at or datetime.now(timezone.utc))
    session.timeline.append(event)
    return event


def review_companion_care(
    service: SessionService, session_id: str, request: KeeperCompanionRuleRequest | KeeperCompanionCareRequest,
) -> None:
    session, language, expected = _context(service, session_id, request)
    clock = session.canonical_state.world_time_state
    if not clock.clock_configured:
        raise ValueError("请先确认团内时钟。")
    elapsed = clock.elapsed_minutes_total
    care = session.companion_care
    if isinstance(request, KeeperCompanionRuleRequest):
        if care and not care.can_change_rule(elapsed):
            raise ConflictError("仍有同伴等待裁定、带伤或休息中，请先处理。")
        if request.rule == (care.rule if care else "off"):
            raise ValueError("同伴休息规则没有改变。")
        session.companion_care = None if request.rule == "off" else CompanionCare(rule=request.rule)
        kind = "keeper_companion_rest_rule"
        text = ("关闭同伴调查伤势记录。" if not session.companion_care else
                f"从下一次调查开始，累计 {request.rule.threshold} 次同伴轻伤后休息两小时。")
        subject = session_id
    else:
        if care is None:
            raise ConflictError("本局未启用同伴休息规则。")
        updated = care.decide(request.npc_id, elapsed=elapsed, evidence_id=request.evidence_id,
                              choice=request.choice, reason=request.reason)
        kind = "keeper_companion_care"
        label = {"mark": "记一次轻伤", "rest": "重摔休息", "waive": "不记伤", "clear": "解除伤势与休息"}
        text = f"{updated.name}：{label[request.choice]}。当前轻伤 {updated.marks}/{care.rule.threshold}。"
        if updated.remaining(elapsed):
            text += "从当前团内时刻起休息两小时。"
        if request.reason:
            text += f" 主持人说明：{request.reason}"
        subject = request.npc_id
    event = _private_event(session, language, kind, text)
    event.structured_payload.update(request.model_dump(mode="json", exclude={"operator_id", "confirmed", "language_preference"}))
    service._append_audit_log(session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=session.keeper_id,
                              subject_id=subject, current_time=event.created_at,
                              details={"control_type": kind, "event_id": event.event_id})
    session.state_version += 1
    session.updated_at = event.created_at
    service._save_session(session, expected_version=expected, reason=kind, language=language)


def _stage_task(
    service: SessionService, session: SessionState, task: NpcInvestigation, event: SessionEvent,
    *, kind: str,
) -> None:
    if any(old.task_id == task.task_id for old in session.npc_investigations):
        session.npc_investigations = [task if old.task_id == task.task_id else old for old in session.npc_investigations]
    else:
        session.npc_investigations.append(task)
    service._append_audit_log(session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=session.keeper_id,
                              subject_id=task.task_id, current_time=event.created_at,
                              details={"control_type": kind, "npc_id": task.npc_id, "event_id": event.event_id})


def _save(
    service: SessionService, session: SessionState, task: NpcInvestigation, event: SessionEvent,
    *, kind: str, expected: int, language: LanguagePreference,
) -> KeeperNpcInvestigationResponse:
    _stage_task(service, session, task, event, kind=kind)
    session.state_version += 1
    session.updated_at = event.created_at
    service._save_session(session, expected_version=expected, reason=kind, language=language)
    return KeeperNpcInvestigationResponse(session_id=session.session_id, state_version=session.state_version, task=task)


def start_npc_investigation(
    service: SessionService, session_id: str, request: KeeperNpcInvestigationStartRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    return _start(service, session, request, expected=expected, language=language)


def set_search_priority(
    service: SessionService, session_id: str, plan_id: str, request: KeeperNpcInvestigationDecisionRequest, *, selected: bool,
) -> None:
    session, language, expected = _context(service, session_id, request)
    plan = next((p for p in session.scenario.npc_investigation_plans if p.plan_id == plan_id), None)
    if not plan:
        raise LookupError("找不到本案的查访方案。")
    if any(task.source_plan_id == plan_id for task in session.npc_investigations):
        raise ValueError("已经登记的查访不能再排入待办。")
    if (search_priorities(session).get(plan.npc_id) == plan_id) == selected:
        raise ConflictError("优先安排已变化，请刷新后再核对。")
    event = record_search_priority(service, session, language, plan, selected=selected)
    session.state_version += 1
    session.updated_at = event.created_at
    service._save_session(session, expected_version=expected, reason=CHOICE, language=language)


def record_search_priority(
    service: SessionService, session: SessionState, language: LanguagePreference,
    plan: NpcInvestigationPlan, *, selected: bool, favor_record_id: str | None = None, at: datetime | None = None,
) -> SessionEvent:
    choice = NpcSearchChoice(npc_id=plan.npc_id, plan_id=plan.plan_id, selected=selected, favor_record_id=favor_record_id)
    event = _private_event(session, language, CHOICE, choice_text(plan, choice), at=at)
    event.structured_payload = {"control_type": CHOICE}
    event.npc_search_choice = choice
    event.recorded_world_time = dialogue_time(session)
    service._append_audit_log(
        session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=session.keeper_id,
        subject_id=plan.plan_id, current_time=event.created_at,
        details={"control_type": CHOICE, "event_id": event.event_id, "selected": selected},
    )
    return event


def start_prepared_npc_investigation(
    service: SessionService, session_id: str, plan_id: str, request: KeeperNpcInvestigationDecisionRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    plan = next((plan for plan in session.scenario.npc_investigation_plans if plan.plan_id == plan_id), None)
    if plan is None:
        raise LookupError("找不到本局剧本中的 NPC 查访方案。")
    return _start(service, session, plan, expected=expected, language=language)


def dispatch_npc_searches(
    service: SessionService, session_id: str, request: KeeperNpcDispatchRequest,
) -> None:
    session, language, expected = _context(service, session_id, request)
    ready = {row.plan.plan_id: row.plan for row in next_searches(session) if not row.blocker}
    chosen = set(request.plan_ids)
    if len(chosen) != len(request.plan_ids) or not chosen.issubset(ready):
        raise ValueError("只能勾选当前可出发的同伴建议，不能重复或替换。请重新核对。")
    if len(session.npc_investigations) + len(chosen) > MAX_NPC_INVESTIGATIONS:
        raise ValueError("本案剩余查访名额不足，请减少勾选人数。")
    people = [npc for key in chosen for npc in ready[key].npc_ids]
    if len(set(people)) != len(people):
        raise ValueError("同一位同伴不能同时参加两项查访，请核对执行人和协作人后再选。")
    # Use the reviewed agenda order, not the order a browser submitted the checkboxes.
    for key, plan in ready.items():
        if key in chosen:
            task, event = _stage_start(session, plan, language=language)
            _stage_task(service, session, task, event, kind="keeper_npc_investigation_started")
    session.state_version += 1
    session.updated_at = session.timeline[-1].created_at
    service._save_session(session, expected_version=expected, reason="keeper_npc_dispatch", language=language)


def _start(
    service: SessionService, session: SessionState, spec: NpcInvestigationSpec, *, expected: int, language: LanguagePreference,
) -> KeeperNpcInvestigationResponse:
    task, event = _stage_start(session, spec, language=language)
    return _save(service, session, task, event, kind="keeper_npc_investigation_started", expected=expected, language=language)


def _stage_start(
    session: SessionState, spec: NpcInvestigationSpec, *, language: LanguagePreference,
) -> tuple[NpcInvestigation, SessionEvent]:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    plan = spec if isinstance(spec, NpcInvestigationPlan) else None
    if plan:
        registered = {task.source_plan_id: task for task in session.npc_investigations if task.source_plan_id}
        if plan.plan_id in registered:
            raise ValueError("这条查访方案已登记过；若情况改变，请另行登记新的查访。")
        if blocker := plan.start_blocker(clock) or investigation_branch_blocker(plan, registered, clock=clock):
            raise ValueError(blocker + "。")
        require_investigation_promise(session, plan.plan_id)
    if clock is None or not clock.clock_configured:
        raise ValueError("请先确认游戏内时钟，再登记 NPC 调查。")
    if len(session.npc_investigations) >= MAX_NPC_INVESTIGATIONS:
        raise ValueError("本案已达 NPC 调查记录上限，不会覆盖旧记录。")
    if spec.npc_id in session.active_npc_searches:
        raise ValueError("这位 NPC 已有进行中的调查，请先结算或取消。")
    runtime = available_npc_for_investigation(session, spec.npc_id)
    scene = next((scene for scene in session.scenario.scenes if scene.scene_id == runtime.active_scene_id), None)
    if scene is None or not runtime.present_in_scene:
        raise ValueError("请先安排 NPC 到实际调查地点；登记不会自动移动人物。")
    if plan is None:
        check_independent_investigation(session.scenario.npc_investigation_plans, spec, scene.scene_id)
    if plan is not None and plan.scene_id != scene.scene_id:
        raise ValueError("NPC 尚未到达方案指定的查访地点；请先按实际情况安排移动。")
    if plan and (blocker := partner_blocker(session, plan)):
        raise ValueError(blocker)
    proof = investigation_briefing(plan, session.npc_conversations) if plan else None
    if proof and proof.missing:
        raise ValueError("请先确认有调查员向这位 NPC 当面出示了指定材料。")
    if spec.clue_id is not None and not (
        spec.clue_id in scene.linked_clue_ids and any(clue.clue_id == spec.clue_id for clue in session.scenario.clues)
    ):
        raise ValueError("关联线索须在此场景已有可查路径。请核对地点，或选择不关联线索。")
    days, minute = divmod(clock.minute_of_day + spec.duration_minutes, 1440)
    task = NpcInvestigation(**spec.model_dump(include=set(NpcInvestigationSpec.model_fields)),
                            partner_id=plan.partner_id if plan else None,
                            investigation_rule=session.investigation_rule,
                            scene_id=scene.scene_id, start_elapsed=clock.elapsed_minutes_total,
                            due_day=clock.game_day + days, due_minute=minute, source_plan_id=plan.plan_id if plan else None)
    event = _private_event(session, language, "keeper_npc_investigation_started", "已登记 NPC 私有调查，未掷骰或发放线索。")
    if plan:
        event.structured_payload.update(task_id=task.task_id, source_plan_id=plan.plan_id)
    if task.partner_id:
        event.structured_payload.update(npc_id=task.npc_id, partner_id=task.partner_id, scene_id=task.scene_id)
    if task.midway_message or task.partner_id:
        event.structured_payload["task_id"] = task.task_id
        event.recorded_world_time = dialogue_time(session)
    if proof and proof.record_ids:
        event.structured_payload.update(proof.receipt)
    return task, event


def _suspension(
    session: SessionState, task: NpcInvestigation, *, reason: str, language: LanguagePreference, at: datetime | None = None,
) -> tuple[NpcInvestigation, SessionEvent]:
    event = _private_event(session, language, INTERRUPT, f"暂停查访：{reason}", at=at)
    event.recorded_world_time = dialogue_time(session)
    event.structured_payload = break_payload(task, INTERRUPT)
    paused = interrupt(task, session.canonical_state.world_time_state, reason=reason, event_id=event.event_id)
    return paused, event


def pause_departed_npc_searches(
    service: SessionService, session: SessionState, *, language: LanguagePreference, at: datetime,
    moved: set[str] | None = None,
) -> None:
    """Keep the private interruption and the confirmed move in the same version."""
    state = session.canonical_state
    if not state or not state.world_time_state.clock_configured:
        return
    for task in session.npc_investigations:
        if task.status != "pending" or (moved is not None and moved.isdisjoint(task.npc_ids)):
            continue
        if all((runtime := state.npc_runtime.get(npc)) and runtime.present_in_scene
               and runtime.active_scene_id == task.scene_id for npc in task.npc_ids):
            continue
        if npc_investigation_is_due(state.world_time_state, task):
            continue
        paused, event = _suspension(session, task, reason="同伴离开查访地点，保留已查用时。", language=language, at=at)
        _stage_task(service, session, paused, event, kind=INTERRUPT)


def suspend_npc_investigation(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcInvestigationReasonRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _get_task(session, task_id, status="pending")
    paused, event = _suspension(session, task, reason=request.reason, language=language)
    return _save(service, session, paused, event, kind=INTERRUPT, expected=expected, language=language)


def resume_npc_investigation(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcInvestigationDecisionRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _get_task(session, task_id, status="suspended")
    event = _private_event(session, language, CONTINUE, "已确认同伴回到原地，继续剩余查访。")
    event.recorded_world_time = dialogue_time(session)
    event.structured_payload = break_payload(task, CONTINUE)
    resumed = resume(session, task, event_id=event.event_id)
    return _save(service, session, resumed, event, kind=CONTINUE, expected=expected, language=language)


def send_npc_midway_message(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcMidwayRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _get_task(session, task_id, status="pending")
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not clock or not task.can_send_midway(clock):
        raise ValueError("仅在预留报信的查访过半、尚未到点时，可以报信一次。")
    require_investigation_promise(session, task.source_plan_id)
    receivers = request.recipient_actor_ids
    if not request.contact_confirmed:
        raise ValueError("请确认已经建立联络，消息确实可以送达。")
    if (len(set(receivers)) != len(receivers)
            or not set(receivers).issubset(midway_recipients(session, task))):
        raise ValueError("请只选择仍在游戏中且已认识同伴的调查员。")
    name = next(n.name for n in session.scenario.npcs if n.npc_id == task.npc_id)
    event = SessionEvent(
        actor_id=session.keeper_id, actor_type=ActorType.KEEPER, event_type=EventType.MANUAL_ACTION,
        language_preference=language, recorded_world_time=dialogue_time(session),
        visibility_scope=VisibilityScope.SHARED_SUBSET, visible_to=receivers,
        text=midway_text(name, request.message), structured_payload={"type": MIDWAY_KIND},
    )
    receipt = MidwayReceipt(event_id=event.event_id, elapsed=clock.elapsed_minutes_total,
                            recipients=tuple(receivers), text=request.message)
    updated = NpcInvestigation.model_validate({**task.model_dump(), "midway_receipt": receipt})
    session.timeline.append(event)
    return _save(service, session, updated, event, kind=MIDWAY_KIND, expected=expected, language=language)


def propose_midway_reply(
    service: SessionService, session_id: str, *, actor: str, letter_id: str, version: int, revision: str,
    words: str | None,
) -> None:
    """A pending note is private preparation, not an action or a signal about a hidden task's status."""
    if not service.has_role_isolation(session_id):
        raise PermissionError("请用本场独立身份回信。")
    session = service.repository.get(session_id)
    if session is None:
        raise LookupError("找不到本场。")
    service._resolve_mutation_expected_version(session, version, language=session.language_preference)
    letter = next((t.midway_receipt for t in session.npc_investigations
                   if t.midway_receipt and t.midway_receipt.event_id == letter_id), None)
    if (not letter or actor not in letter.recipients
            or not any(p.actor_id == actor and p.kind == ParticipantKind.HUMAN for p in session.participants)):
        raise PermissionError("请从本人收到的来信回复。")
    current = letter.replies.get(actor)
    if (session.status == SessionStatus.COMPLETED or (current and current.decision != "pending")
            or revision != (current.revision if current else "")):
        raise ConflictError("回信已处理或已变更，请核对最新内容。")
    if words is None:
        if not current:
            raise ValueError("没有待撤回的回信。")
        del letter.replies[actor]
        details = {"withdrawn": revision}
    else:
        if not pairing_allowed(session) or active_action_block_reason(session, actor):
            raise ConflictError("请在可以自由调查时回信。")
        reply = MidwayReply(words=words)
        letter.replies[actor] = reply
        details = reply.evidence(letter_id)
    now = datetime.now(timezone.utc)
    service._append_audit_log(session, action=AuditActionType.NPC_MIDWAY_REPLY, actor_id=actor, subject_id=letter_id,
                              current_time=now, details=details)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="npc_midway_reply", language=session.language_preference)


def review_midway_reply(
    service: SessionService, session_id: str, task_id: str, request: KeeperMidwayReplyRequest,
) -> None:
    session, language, expected = _context(service, session_id, request)
    if not service.has_role_isolation(session_id):
        raise PermissionError("请先核对本场身份。")
    task = next((t for t in session.npc_investigations if t.task_id == task_id), None)
    letter = task.midway_receipt if task else None
    actor = next((a for a, r in letter.replies.items() if r.revision == request.revision), None) if letter else None
    if not task or not letter or not actor or letter.replies[actor].decision != "pending":
        raise ConflictError("回信已撤回、改写或处理，请核对原信。")
    if request.decision != "missed":
        if reason := contact_blocker(session, task, actor):
            raise ConflictError(reason)
        if request.decision == "helped" and not task.can_reward_reply:
            raise ConflictError("本次查访已经计入帮助，或净奖励已达上限。")
    name = next(n.name for n in session.scenario.npcs if n.npc_id == task.npc_id)
    event = SessionEvent(
        actor_id=session.keeper_id, actor_type=ActorType.KEEPER, event_type=EventType.MANUAL_ACTION,
        language_preference=language, recorded_world_time=dialogue_time(session),
        visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[actor],
        text=f"给{name}的回信 · {DECISIONS[request.decision]}：{request.feedback}",
        structured_payload={"type": REPLY_KIND},
    )
    reviewed = MidwayReply.model_validate(letter.replies[actor].model_dump() | {
        "decision": request.decision, "event_id": event.event_id,
    })
    letter.replies[actor] = reviewed
    session.timeline.append(event)
    service._append_audit_log(session, action=AuditActionType.NPC_MIDWAY_REPLY, actor_id=session.keeper_id,
                              subject_id=reviewed.revision, current_time=event.created_at,
                              details=review_evidence(reviewed, letter.event_id, event))
    _save(service, session, task, event, kind=REPLY_KIND, expected=expected, language=language)


def roll_npc_investigation(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcInvestigationDecisionRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _get_task(session, task_id, status="pending")
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not npc_investigation_is_due(clock, task):
        raise ValueError("调查尚未到点；请先确认游戏内时间经过。")
    require_investigation_promise(session, task.source_plan_id)
    if available_npc_for_investigation(session, task.npc_id).active_scene_id != task.scene_id:
        raise ValueError("NPC 实际地点与登记地点不一致。请核对经过；原任务不再适用时可以取消。")
    if blocker := partner_blocker(session, task):
        raise ValueError(blocker)
    roll = roll_d100(task.skill_value, bonus_dice=max(0, task.effective_modifier), penalty_dice=max(0, -task.effective_modifier))
    roll = roll.for_investigation(task.investigation_rule, task.skill_value)
    if session.companion_care:
        name = next(n.name for n in session.scenario.npcs if n.npc_id == task.npc_id)
        session.companion_care.offer_decision(
            task.npc_id, name, elapsed=clock.elapsed_minutes_total, source="independent",
            evidence_id=task.task_id, skill=task.skill, roll=roll,
        )
    event = _private_event(session, language, "keeper_npc_investigation_rolled", f"NPC 调查已结算：{task.skill} {roll.total}，结果仅 Keeper 可见。")
    if task.source_plan_id:
        event.structured_payload.update(task_id=task.task_id, source_plan_id=task.source_plan_id, roll_total=roll.total)
    resolved = NpcInvestigation.model_validate({**task.model_dump(), "status": "rolled", "roll": roll,
                                               "resolution_event_id": event.event_id})
    return _save(service, session, resolved, event, kind="keeper_npc_investigation_rolled", expected=expected, language=language)


def cancel_npc_investigation(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcInvestigationReasonRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _get_task(session, task_id, status="pending", allow_suspended=True)
    event = _private_event(session, language, "keeper_npc_investigation_cancelled", f"已取消 NPC 调查：{request.reason}")
    cancelled = NpcInvestigation.model_validate({**task.model_dump(), "status": "cancelled", "resolution_event_id": event.event_id})
    return _save(service, session, cancelled, event, kind="keeper_npc_investigation_cancelled", expected=expected, language=language)


def _received_result(session: SessionState, task_id: str) -> NpcInvestigation:
    task = _get_task(session, task_id, status="rolled")
    if task.seek:
        raise ConflictError("这份回报已安排找人。请先结束找人安排。")
    if task.letter:
        raise ConflictError("这份回报已封好，若要改用其他方式，请先撤回留信。")
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if task.awaiting_reply(clock):
        raise ValueError(f"尚在等回信，预计 {task.reply_label()} 才可回报。")
    return task


def withhold_npc_investigation(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcInvestigationReasonRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _received_result(session, task_id)
    kind = "keeper_npc_investigation_withheld"
    event = _private_event(session, language, kind, f"NPC 查访结果仅留私档：{request.reason}")
    withheld = NpcInvestigation.model_validate({**task.model_dump(), "status": "withheld", "withheld_event_id": event.event_id})
    return _save(service, session, withheld, event, kind=kind, expected=expected, language=language)


def _clue_effects(
    service: SessionService, session: SessionState, task: NpcInvestigation, recipients: list[str], *, share: bool,
) -> tuple[list[ClueStateEffect], ScenarioClue | None]:
    if not share:
        return [], None
    if not task.succeeded or task.clue_id is None:
        raise ValueError("只有达到难度且已关联的线索可以随回报交给玩家。失败可以回报新的方向或代价，不会关闭原调查路径。")
    clue = service._find_clue(session, clue_id=task.clue_id, clue_title=None)
    if clue is None:
        raise LookupError("关联线索已不存在；可不附线索，仅回报叙事。")
    if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in recipients):
        return [], clue
    known = [p.actor_id for p in session.participants if is_clue_known_to_investigator(clue, actor_id=p.actor_id)]
    return [ClueStateEffect(clue_id=clue.clue_id, status=ClueProgressState.PRIVATE_TO_ACTOR,
                            add_owner_actor_ids=recipients, private_to_actor_ids=list(dict.fromkeys([*known, *recipients])),
                            discovered_via=clue.discovered_via or "keeper_confirmed_npc_report")], clue


def report_npc_investigation(
    service: SessionService, session_id: str, task_id: str, request: KeeperNpcInvestigationReportRequest,
) -> KeeperNpcInvestigationResponse:
    session, language, expected = _context(service, session_id, request)
    task = _received_result(session, task_id)
    require_investigation_promise(session, task.source_plan_id)
    runtime = available_npc_for_investigation(session, task.npc_id)
    active = {p.actor_id for p in session.participants if p.actor_id not in session.participant_attendance
              or session.participant_attendance[p.actor_id].status == ParticipantAttendanceStatus.PRESENT}
    recipients = request.recipient_actor_ids
    if (len(set(recipients)) != len(recipients) or not set(recipients) <= active
            or any(not is_npc_known_to_investigator(runtime, actor) for actor in recipients)):
        raise ValueError("请只选择在场参与游戏、且已认识这位 NPC 的不同调查员；回报不会介绍陌生人物。")
    if request.delivery == "in_person" and (not runtime.present_in_scene or runtime.active_scene_id is None
            or not set(recipients) <= set(present_investigators_at_scene(session, runtime.active_scene_id))):
        raise ValueError("当面回报仅限当前与 NPC 同地点的调查员；已建立远程联络时请另选远程回报。")

    effects, clue = _clue_effects(service, session, task, recipients, share=request.share_linked_clue)
    npc_name = next(npc.name for npc in session.scenario.npcs if npc.npc_id == task.npc_id)
    narration = request.narration
    if request.record_statement:
        if len(session.npc_conversations) >= 512:
            raise ValueError("本场证言与约定已达上限，可取消勾选，仅回报叙事。")
        if not runtime.present_in_scene or not runtime.active_scene_id:
            raise ValueError("请先核对发言人物的位置，或取消勾选，仅回报叙事。")
        npc_name = conversation_text(npc_name)
        narration = conversation_text(narration)
    now = datetime.now(timezone.utc)
    if request.meeting_scene_id:
        require_report_meeting(session, runtime=runtime, scene_id=request.meeting_scene_id, recipients=recipients)
        move = KeeperNpcRelocationRequest(
            operator_id=request.operator_id, expected_state_version=expected,
            target_scene_id=request.meeting_scene_id, reason="查访后赶来与调查员碰面，已核对路程。",
            relocation_confirmed=request.arrival_confirmed,
        )
        _, runtime = service._stage_npc_relocation(session, task.npc_id, move, language, now)
    return _publish_report(
        service, session, task, language, expected, npc_name=npc_name, delivery=request.delivery,
        narration=narration, recipients=recipients, effects=effects, clue=clue, now=now,
        testimony_scene=runtime.active_scene_id if request.record_statement else None,
    )


def _publish_report(
    service: SessionService, session: SessionState, task: NpcInvestigation, language: LanguagePreference, expected: int,
    *, npc_name: str, delivery: str, narration: str, recipients: list[str], effects: list[ClueStateEffect],
    clue: ScenarioClue | None, now: datetime, testimony_scene: str | None = None,
) -> KeeperNpcInvestigationResponse:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    kind = "keeper_npc_investigation_report"
    payload: dict[str, Any] = {"type": kind, "npc_name": npc_name, "delivery": delivery}
    if clue is not None:
        payload.update(clue_id=clue.clue_id, clue_title=clue.title)
    if testimony_scene:
        payload["npc_conversation_record_id"] = f"npc-conversation-{uuid4().hex}"
    action = service._build_authoritative_action(
        source_type=AuthoritativeActionSource.MANUAL_OPERATOR, actor_id=session.keeper_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, visible_to=[], text=report_text(npc_name, delivery, narration),
        structured_action=payload, effects=ActionEffects(clue_state_effects=effects), effect_contract_origin=EffectContractOrigin.EXPLICIT,
        rules_grounding=None, language_preference=language, created_at=now,
    )
    audience = {"visibility_scope": VisibilityScope.SHARED_SUBSET, "visible_to": recipients}
    if effects:
        event = service._apply_authoritative_action(session=session, authoritative_action=action, event_type=EventType.MANUAL_ACTION,
                                                    language=language, current_time=now, scene_reveal_audience=audience)
    else:
        event = service._append_authoritative_fact(session=session, authoritative_action=action, event_type=EventType.MANUAL_ACTION,
                                                     current_time=now)
    event.visibility_scope, event.visible_to, event.structured_payload = VisibilityScope.SHARED_SUBSET, recipients, payload
    if testimony_scene:
        session.npc_conversations.append(NpcConversationRecord(
            record_id=payload["npc_conversation_record_id"], npc_id=task.npc_id, npc_name=npc_name,
            kind=NpcConversationKind.STATEMENT, text=narration, source_session_id=session.session_id,
            source_scene_id=testimony_scene, source_event_id=event.event_id,
            heard_by_actor_ids=recipients, report_delivery=delivery, created_at=now,
        ))
    if offer := task.addressed_report:
        event.recorded_world_time = dialogue_time(session)
        service._append_audit_log(
            session, action=AuditActionType.NPC_VISIT if task.seek else AuditActionType.NPC_LETTER,
            actor_id=offer.recipient, subject_id=offer.letter_id, current_time=now,
            details={"step": "open", "event_id": event.event_id},
        )
    reported = NpcInvestigation.model_validate({
        **task.model_dump(), "status": "reported", "report_event_id": event.event_id,
        "report_elapsed": clock.elapsed_minutes_total if task.reply_delay_minutes and clock else None,
    })
    return _save(service, session, reported, event, kind=kind, expected=expected, language=language)


def change_letter(
    service: SessionService, session_id: str, task_id: str,
    request: KeeperLeaveLetterRequest | KeeperNpcInvestigationDecisionRequest,
) -> None:
    if not service.has_role_isolation(session_id):
        raise PermissionError("请在启用角色隔离的桌上处理留信。")
    session, language, expected = _context(service, session_id, request)
    task = _get_task(session, task_id, status="rolled")
    if isinstance(request, KeeperLeaveLetterRequest):
        options = deposit_options(session, task)
        clock = dialogue_time(session)
        if not options or not clock or request.scene_id != options[0] or request.recipient not in options[1]:
            raise ValueError("请核对同伴当前所在地点、可回报时间和认识同伴的收件人。")
        clue = None
        if request.enclose_clue:
            _, clue = _clue_effects(service, session, task, [request.recipient], share=True)
        name = next(n.name for n in session.scenario.npcs if n.npc_id == task.npc_id)
        letter = AddressedReport(scene_id=request.scene_id, recipient=request.recipient, sender=name,
                                 message=request.message, clock=clock, enclosure=enclosure_digest(clue) if clue else None)
        details = {"step": "seal", **letter.approval(task)}
        task.letter = letter
    elif type(request) is KeeperNpcInvestigationDecisionRequest:
        if not task.letter:
            raise ValueError("没有可以撤回的留信。")
        letter = task.letter
        details = {"step": "withdraw"}
        task.letter = None
    else:
        raise ValueError("请明确选择留信或撤回。")
    now = datetime.now(timezone.utc)
    service._append_audit_log(session, action=AuditActionType.NPC_LETTER, actor_id=session.keeper_id,
                              subject_id=letter.letter_id, current_time=now, details=details)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="npc_letter_" + details["step"], language=language)


def open_letter(
    service: SessionService, session_id: str, *, actor: str, letter_id: str, version: int,
) -> None:
    if not service.has_role_isolation(session_id):
        raise PermissionError("请先以收件人身份加入。")
    session = service._notebook_share_context(session_id, version)
    task = next((t for t in session.npc_investigations if t.letter and t.letter.letter_id == letter_id), None)
    if not task or not task.letter or not can_open(session, task, actor):
        raise ConflictError("这里没有本人可领取的信。")
    # No message, scope, clue choice or NPC movement is accepted from the reader.
    letter = task.letter
    effects, clue = _clue_effects(service, session, task, [actor], share=bool(letter.enclosure))
    _publish_report(
        service, session, task, session.language_preference, version, npc_name=letter.sender,
        delivery="letter", narration=letter.message, recipients=[actor], effects=effects, clue=clue,
        now=datetime.now(timezone.utc),
    )
