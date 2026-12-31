from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.check_difficulty import meets_difficulty
from coc_runner.application.dice_execution import DiceCheckKind
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.investigator_activity import active_check_block_reason
from coc_runner.domain.first_aid import first_aid_combat_action
from coc_runner.domain.models import (
    ActorType, EventType, KeeperPromptStatus, KeeperWoundTreatmentRequest, ParticipantAttendanceStatus, ParticipantKind,
    SessionEvent, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.wound_treatment import (
    ACTION_LABELS, METHOD_LABELS, RULE_REFERENCE, WOUND_TREATMENT_RECEIPT, WoundTreatmentRecord, WoundTreatmentState,
    append_treatment, plan_wound_treatment, resolve_wound_treatment,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def current_game_minute(session: SessionState) -> int | None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    return (clock.game_day - 1) * 1440 + clock.minute_of_day if clock and clock.clock_configured else None


def record_keeper_wound_treatment(
    service: SessionService, session_id: str, actor_id: str, request: KeeperWoundTreatmentRequest,
) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    version = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not request.treatment_confirmed:
        raise ValueError("本局进行中或暂停时才能治疗。")
    target = service._get_participant(session, actor_id, language=language)
    if actor_id not in session.character_states or (request.caregiver_actor_id is not None
                                                  and request.caregiver_actor_id not in session.character_states):
        raise ValueError("伤势记录不见了，请检查存档。")
    state = session.character_states[actor_id]
    treatment = state.wound_treatment or WoundTreatmentState()
    caregiver = None
    if request.method == "stability_check":
        skill_value = target.character.attributes.constitution
    else:
        caregiver = service._get_participant(session, str(request.caregiver_actor_id), language=language)
        caregiver_state = session.character_states[caregiver.actor_id]
        attendance = session.participant_attendance.get(caregiver.actor_id)
        if (caregiver.kind != ParticipantKind.HUMAN or caregiver_state.death_confirmed
                or caregiver_state.is_dying or caregiver_state.is_unconscious or caregiver_state.current_hit_points == 0
                or attendance and attendance.status == ParticipantAttendanceStatus.ABSENT):
            raise ValueError("救人的人缺席或动不了，请换一个人。")
        if active_check_block_reason(session, caregiver.actor_id):
            raise ValueError("救人的人自己的伤还没处理，请换一个人。")
        if investigator_scene(session, actor_id).scene_id != investigator_scene(session, caregiver.actor_id).scene_id:
            raise ValueError("治疗的人和伤者要在同一个地方。")
        skill_value = int(service._current_skill_scores(caregiver, caregiver_state).get(METHOD_LABELS[request.method], 0))
        if skill_value < 1:
            raise ValueError(f"{caregiver.display_name}不会{METHOD_LABELS[request.method]}，请换一个人。")
    if any(s.pending_damage_context is not None for s in session.character_states.values()):
        raise ValueError("还有伤害没算，算完再治疗。")
    combat_action_consumed = (first_aid_combat_action(session, caregiver.actor_id)
                              if request.method == "first_aid" else False)
    if request.method == "medicine" and (
        session.combat_context and session.combat_context.status == "active"
        or session.chase_context and session.chase_context.status in {"setup", "active", "awaiting_keeper_resolution"}
    ):
        raise ValueError("先结束战斗或追逐，再做医学治疗。")
    plan = plan_wound_treatment(
        treatment, method=request.method, hp=state.current_hit_points, maximum=target.character.max_hit_points,
        dying=state.is_dying, dead=state.death_confirmed, game_minute=current_game_minute(session),
        injury_age_minutes=request.injury_age_minutes, same_day=request.same_day,
        treatment_minutes=request.treatment_minutes, pushed=request.pushed,
        timing_confirmed=request.timing_confirmed, stability_elapsed_minutes=request.stability_elapsed_minutes,
        cooperative_first_aid=request.cooperative_first_aid, caregiver_actor_id=request.caregiver_actor_id,
        slipped_away=bool(state.dying_roll and not state.dying_roll.held_on),
    )
    if request.dice_source == "server":
        roll = service._execute_dice_check(
            session_id=session_id, actor_id=caregiver.actor_id if caregiver else actor_id,
            check_kind=DiceCheckKind.SKILL if caregiver else DiceCheckKind.ATTRIBUTE,
            label=METHOD_LABELS[request.method], target_value=skill_value, language=language,
            pushed=request.pushed,
        ).roll
        total = roll.total
        healing = service._roll_development_die(3) if request.method == "medicine" and meets_difficulty(roll.outcome, plan.difficulty) else None
    else:
        total, healing = int(request.roll_total), request.healing_roll
    result = resolve_wound_treatment(
        plan, state=treatment, hp=state.current_hit_points, maximum=target.character.max_hit_points,
        dying=state.is_dying, skill_value=skill_value, roll_total=total, healing_roll=healing,
    )
    now = datetime.now(timezone.utc)
    record = WoundTreatmentRecord(
        method=request.method, caregiver_actor_id=caregiver.actor_id if caregiver else None,
        caregiver_name=caregiver.display_name if caregiver else None, skill_value=skill_value,
        roll_total=total, outcome=result.outcome, difficulty=plan.difficulty, success=result.success,
        healing_roll=healing, hp_before=state.current_hit_points, hp_after=result.hp_after,
        hp_delta=result.hp_after - state.current_hit_points, temporary_hit_point=result.temporary_hit_point,
        needs_medical_care=result.needs_medical_care, injury_age_minutes=plan.injury_age_minutes,
        game_minute=plan.game_minute, treatment_minutes=request.treatment_minutes, pushed=request.pushed,
        dice_source=request.dice_source, reason=request.reason, recorded_at=now,
        cooperative_first_aid=request.cooperative_first_aid,
    )
    state.wound_treatment = append_treatment(treatment, record, stability_elapsed_minutes=plan.stability_elapsed_minutes)
    state.current_hit_points = result.hp_after
    service._apply_humane_wound_state(
        state, heavy_wound=state.heavy_wound_active and not result.clears_major_wound,
        unconscious=False if result.wake_up else state.is_unconscious,
        dying=result.dying_after, stable=result.temporary_hit_point or (state.is_stable and not result.wake_up and not result.dying_after),
        rescue_window_open=result.dying_after, death_confirmed=False, current_time=now,
    )
    resolved_consciousness_prompts: list[str] = []
    if result.clears_major_wound and not state.is_unconscious and not state.is_dying:
        for prompt in session.progress_state.queued_kp_prompts:
            if (prompt.category == 'combat_follow_up' and prompt.combat_actor_id == actor_id
                    and prompt.wound_consciousness_pending is True
                    and prompt.status in {KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED}):
                prompt.wound_consciousness_pending = False
                prompt.notes.append('治疗之后重伤解除了，不用再掷体质检定。')
                service._transition_keeper_prompt(prompt, status=KeeperPromptStatus.COMPLETED,
                                                 current_time=now, language=language)
                resolved_consciousness_prompts.append(prompt.prompt_id)
    if caregiver:
        service._record_skill_development_mark(
            session=session, actor_id=caregiver.actor_id, skill_name=METHOD_LABELS[request.method], skill_value=skill_value,
            check_succeeded=result.success, bonus_dice=0, source_check_id=record.record_id, current_time=now,
        )
    boundary = ("只是暂时稳住，还需要医学治疗。每过一小时要检定一次。"
                if result.needs_medical_care else ("重伤解除了。" if result.clears_major_wound else ""))
    if request.method == "stability_check" and not result.success:
        boundary = "没稳住，又回到了生死关头，要马上抢救。"
    if request.pushed and not result.success:
        boundary += "孤注一掷失败，后果由主持人决定。"
    combat_round_number = None
    if combat_action_consumed:
        session.combat_context.current_turn_action_recorded = True
        combat_round_number = session.combat_context.round_number
        service._clear_character_firearm_aim(session.character_states[caregiver.actor_id])
        boundary += f"用掉了第 {combat_round_number} 轮的行动。"
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.SHARED_SUBSET,
        visible_to=list(dict.fromkeys([actor_id, *([caregiver.actor_id] if caregiver else [])])),
        text=f"给{target.display_name}{ACTION_LABELS[request.method]}：{total}/{skill_value}，{'成功' if result.success else '失败'}。"
             f"生命 {record.hp_before} → {record.hp_after}。{boundary}",
        structured_payload={"control_type": WOUND_TREATMENT_RECEIPT, "target_actor_id": actor_id,
                            "target_actor_name": target.display_name, "record": record.model_dump(mode="json"),
                            "rules_reference": RULE_REFERENCE, "boundary": boundary,
                            "resolved_consciousness_prompt_ids": resolved_consciousness_prompts,
                            "combat_action_consumed": combat_action_consumed,
                            "combat_round_number": combat_round_number},
        language_preference=language, created_at=now,
    )
    session.timeline.append(event)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="keeper_wound_treatment", language=language)
    return event.event_id
