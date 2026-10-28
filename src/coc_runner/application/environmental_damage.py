from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.source_check_workflow import require_source_checks_finished
from coc_runner.application.push_check_workflow import pending_push_check_requests, pending_push_check_authorizations
from coc_runner.domain.dice import roll_damage_expression
from coc_runner.domain.environmental_damage import (
    ENVIRONMENTAL_DAMAGE, RULE_REFERENCE, KeeperEnvironmentalDamageRequest,
    environmental_damage_source_ids, plan_environmental_damage,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.injury_after_damage import injury_after_damage
from coc_runner.domain.models import (
    ActorType, EventType, KeeperPromptPriority, QueuedKPPrompt, SessionEvent, VisibilityScope,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_environmental_damage(service: SessionService, session_id: str, request: KeeperEnvironmentalDamageRequest) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    plan = plan_environmental_damage(session, request)
    batch = inspect_player_turn(session)
    target_sources = [a.action_id for a in batch.source_actions if a.actor_id == request.target_actor_id]
    require_source_checks_finished(session, target_sources)
    if any(source in batch.pending_draft_source_ids for source in target_sources):
        raise ConflictError("调查员仍有待审行动草稿；请先处理草稿，再确认事故后果。")
    receipt_sources = {a.action_id: a.structured_action.get("source_player_action_id") for a in session.authoritative_actions}
    if any(receipt_sources.get(a.structured_action.get("rule_check_receipt_action_id")) in target_sources
           for a in (*pending_push_check_requests(session.authoritative_actions), *pending_push_check_authorizations(session.authoritative_actions))):
        raise ConflictError("所选调查员仍有未处理的孤注一掷请求／授权；请先处理或取消，再确认事故后果。")
    if request.source_player_action_id:
        if request.source_player_action_id not in target_sources:
            raise ValueError("关联声明不属于该调查员当前待办；没有掷伤害骰。")
        if request.source_player_action_id in environmental_damage_source_ids(session):
            raise ConflictError("这条声明已有环境伤害回执，不能再次结算同一事故；后续独立事故须另行明确登记。")
    raw = (roll_damage_expression(request.damage_expression) if request.dice_source == "server" else int(request.damage_total))
    if not plan.minimum <= raw <= plan.maximum:
        raise ValueError("伤害出目超出公式范围，未保存任何伤势；请核对骰子来源。")
    absorbed = min(raw, plan.armor_value)
    final = raw - absorbed
    state = session.character_states[request.target_actor_id]
    before = state.current_hit_points
    now = datetime.now(timezone.utc)
    hp, aftermath = injury_after_damage(state, final_damage=final, max_hit_points=plan.target.character.max_hit_points)
    state.current_hit_points = hp
    if final:
        service._anchor_wound_recovery_to_current_world_time(session=session, character_state=state)
    service._apply_humane_wound_state(
        state, heavy_wound=aftermath.heavy_wound, unconscious=aftermath.unconscious,
        dying=aftermath.dying, stable=aftermath.stable, rescue_window_open=aftermath.rescue_window_open,
        death_confirmed=False, current_time=now,
    )
    if state.is_unconscious:
        for old_prompt in session.progress_state.queued_kp_prompts:
            if old_prompt.combat_actor_id == request.target_actor_id and old_prompt.wound_consciousness_pending:
                old_prompt.wound_consciousness_pending = False
                old_prompt.notes.append("新的实际伤势已使调查员昏迷，不再补掷旧的保持清醒检定；其他伤势后续仍待 Keeper 处理。")
                old_prompt.updated_at = now
    prompt_id = None
    if aftermath.kp_follow_up_required:
        prompt = QueuedKPPrompt(
            category="combat_follow_up", assigned_to=session.keeper_id,
            prompt_text=f"{plan.target.display_name}的环境伤害需要 Keeper 处理伤势后续",
            combat_actor_id=request.target_actor_id, combat_actor_name=plan.target.display_name,
            priority=KeeperPromptPriority.HIGH if aftermath.dying else KeeperPromptPriority.MEDIUM,
            wound_consciousness_pending=hp > 0 and not state.is_unconscious and final * 2 >= plan.target.character.max_hit_points,
            trigger_reason=f"{request.damage_label}：伤害 {final}，HP {before} → {hp}；不自动确认死亡。",
            created_at=now, updated_at=now,
        )
        session.progress_state.queued_kp_prompts.append(prompt)
        prompt_id = prompt.prompt_id
    details = {
        "target_actor_id": request.target_actor_id, "damage_label": request.damage_label,
        "source_player_action_id": request.source_player_action_id, "damage_expression": request.damage_expression,
        "dice_source": request.dice_source, "raw_damage": raw, "armor_mode": request.armor_mode,
        "armor_value": plan.armor_value, "armor_absorbed": absorbed, "final_damage": final,
        "hp_before": before, "hp_after": hp, "aftermath": aftermath.model_dump(mode="json"),
        "prompt_id": prompt_id, "rules_reference": RULE_REFERENCE,
    }
    text = (f"{plan.target.display_name}：{request.damage_label}，伤害 {raw} − 护甲吸收 {absorbed} = {final}，HP {before} → {hp}。"
            "不会代为裁定玩家声明；未自动推进剧情、时间或确认死亡。")
    service._append_keeper_live_control_record(
        session=session, operator_id=request.operator_id, current_time=now, language=language,
        target_id=request.target_actor_id, control_type=ENVIRONMENTAL_DAMAGE,
        event_text=f"Keeper 环境伤害审阅记录（仅主持人）：{plan.target.display_name}；事故依据已保存。",
        details={**details, "result_text": text, "reason": request.reason},
    )
    receipt_id = session.timeline[-1].event_id
    session.timeline.append(SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[request.target_actor_id],
        text=text, structured_payload={"control_type": ENVIRONMENTAL_DAMAGE, **details},
        language_preference=language, created_at=now,
    ))
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason=ENVIRONMENTAL_DAMAGE, language=language)
    return receipt_id
