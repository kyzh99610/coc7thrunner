from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.application.dice_execution import DiceCheckKind
from coc_runner.domain.injury_after_damage import injury_after_damage
from coc_runner.domain.dice import D100Roll
from coc_runner.domain.investigator_location import scene_event_audience
from coc_runner.domain.models import ActorType, AuditActionType, AuditLogEntry, EventType, HitLocationStatus, PendingDamageContext, SessionEvent
from coc_runner.domain.unopposed_npc_attack import (
    KeeperUnopposedNpcAttackRequest, UNOPPOSED_NPC_ATTACK, UNOPPOSED_RULE_REFERENCE,
    UnopposedAttackCalculation, calculate_unopposed_attack, validate_unopposed_attack,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def resolve_unopposed_npc_attack(
    service: SessionService, session_id: str, request: KeeperUnopposedNpcAttackRequest,
) -> UnopposedAttackCalculation:
    from coc_runner.application import session_service as dice_module

    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    plan = validate_unopposed_attack(session, request)
    target = next(p for p in session.participants if p.actor_id == request.target_actor_id)
    health = session.character_states[target.actor_id]
    npc, profile, runtime = service._require_combat_npc(session, request.npc_id)
    combat = service._require_active_combat_context(session)
    def roll(label: str, value: int, bonus: int, penalty: int) -> D100Roll:
        return service._execute_dice_check(session_id=session_id, actor_id=npc.npc_id,
            check_kind=DiceCheckKind.ATTACK_RANGED if request.attack_mode == 'firearm' else DiceCheckKind.SKILL,
            label=label, target_value=value, language=language, bonus_dice=bonus, penalty_dice=penalty).roll
    calculation = calculate_unopposed_attack(plan, request, roll,
        lambda expression, db: dice_module.roll_damage_expression(expression, db_expression=db))
    now = datetime.now(timezone.utc)
    for strike in calculation.strikes:
        if strike.final_damage <= 0:
            continue
        before = health.current_hit_points
        hp_after, wound = injury_after_damage(health, final_damage=strike.final_damage,
            max_hit_points=target.character.max_hit_points)
        health.current_hit_points = hp_after
        service._anchor_wound_recovery_to_current_world_time(session=session, character_state=health)
        service._apply_humane_wound_state(health, heavy_wound=wound.heavy_wound,
            unconscious=wound.unconscious, dying=wound.dying, stable=wound.stable,
            rescue_window_open=wound.rescue_window_open, death_confirmed=False, current_time=now)
        if wound.kp_follow_up_required:
            service._queue_heavy_wound_follow_up_prompt(session=session,
                pending_context=PendingDamageContext(source_actor_id=npc.npc_id, target_actor_id=target.actor_id,
                    target_display_name=target.display_name, attack_mode='ranged' if request.attack_mode == 'firearm' else 'melee',
                    attack_label=profile.attack_label if request.attack_mode == 'melee' else profile.firearm_profile.name,
                    created_at=now), target_actor_name=target.display_name, target_actor_id=target.actor_id,
                hit_location_status=HitLocationStatus.KP_OVERRIDE, hit_location=None,
                final_damage=strike.final_damage, hp_before=before, hp_after=hp_after,
                threshold=max(1, (target.character.max_hit_points + 1) // 2), dying=wound.dying, current_time=now)
    assert health.current_hit_points == calculation.hp_after
    if request.attack_mode == 'firearm':
        assert runtime.firearm_loaded_ammo is not None
        runtime.firearm_loaded_ammo -= calculation.rounds_fired
        runtime.firearm_malfunctioned = calculation.malfunctioned
        if calculation.malfunctioned: runtime.firearm_repair_actions_remaining = None
    elif plan.melee_penalty and request.attack_roll_mode == 'roll':
        service._consume_npc_next_melee_penalty(runtime)
    service._clear_npc_firearm_aim(runtime)
    combat.pending_npc_attack = None
    combat.current_turn_action_recorded = True
    health.last_updated_at = now
    text = (f'Keeper 确认 {target.display_name} 当前无法防御，结算 {npc.name} 的本次攻击；'
            f'没有玩家防御选择或防御骰，{"命中" if calculation.success else "未命中"}，造成 {calculation.final_damage} 点伤害。'
            '原有昏迷与伤势保留；严重后果及死亡仍须 Keeper 明确裁定。')
    if request.attack_mode == 'firearm':
        text += f' 本次实际发射 {calculation.rounds_fired} 发；目标 HP 归零或枪械故障后不再继续。'
    public = {'control_type': UNOPPOSED_NPC_ATTACK, 'npc_id': npc.npc_id, 'target_actor_id': target.actor_id,
        'source_declaration_event_id': request.source_declaration_event_id, 'attack_mode': request.attack_mode,
        'firing_mode': request.firing_mode.value if request.attack_mode == 'firearm' else None,
        'declared_rounds': (request.automatic_rounds or request.shot_count) if request.attack_mode == 'firearm' else 0,
        'attack_roll_mode': request.attack_roll_mode, 'defense_roll': None, 'player_decision_made': False,
        'final_damage': calculation.final_damage, 'rounds_fired': calculation.rounds_fired,
        'malfunctioned': calculation.malfunctioned, 'rules_reference': UNOPPOSED_RULE_REFERENCE,
        'strikes': [s.model_dump(mode='json', exclude={'attack_roll'}) | {
            'attack_roll': {'total': s.attack_roll.total, 'outcome': s.attack_roll.outcome.value} if s.attack_roll else None
        } for s in calculation.strikes]}
    session.timeline.append(SessionEvent(event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id,
        actor_type=ActorType.KEEPER, **scene_event_audience(session), text=text, structured_payload=public,
        is_authoritative=True, language_preference=language, created_at=now))
    session.state_version += 1
    session.updated_at = now
    session.audit_log.append(AuditLogEntry(action=AuditActionType.KEEPER_LIVE_CONTROL,
        actor_id=request.operator_id, subject_id=npc.npc_id, session_version=session.state_version,
        details={'control_type': UNOPPOSED_NPC_ATTACK, 'reason': request.reason,
            'receipt_event_id': session.timeline[-1].event_id, 'calculation': calculation.model_dump(mode='json')}, created_at=now))
    service._save_session(session, expected_version=expected, reason=UNOPPOSED_NPC_ATTACK, language=language)
    return calculation
