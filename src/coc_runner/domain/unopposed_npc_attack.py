from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.automatic_fire import (
    FirearmFiringMode, build_automatic_fire_volley_plan, parse_firearm_rate_profile,
    resolve_automatic_fire_hit_profile, resolve_automatic_fire_volley_parameters,
    resolve_reviewed_automatic_fire_skill,
)
from coc_runner.domain.combat import (
    firearm_deals_extreme_damage, firearm_outcome_meets_required_level, firearm_roll_malfunctions,
    resolve_firearm_attack_parameters, resolve_firearm_dice_modifiers, resolve_firearm_max_shots_per_round,
)
from coc_runner.domain.dice import D100Roll, RollOutcome, compute_damage_bonus_expression, maximum_damage_expression
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.melee_pressure import may_strike_again
from coc_runner.domain.models import KeeperLiveControlRequest, SessionState
from coc_runner.domain.npc_combat_profile import ScenarioNpcCombatProfile, bounded_preparation_damage
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator


UNOPPOSED_NPC_ATTACK = 'keeper_unopposed_npc_attack'
UNOPPOSED_RULE_REFERENCE = 'COC7th核心规则书v1.2.1 PDF p86、90–91、96–103；房规 8.1、8.3、11.3'


class KeeperUnopposedNpcAttackRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expected_state_version: int = Field(ge=1)
    context_id: str = Field(min_length=1, max_length=120)
    round_number: int = Field(ge=1)
    npc_id: str = Field(min_length=1, max_length=120)
    target_actor_id: str = Field(min_length=1, max_length=80)
    source_declaration_event_id: str | None = Field(default=None, min_length=1, max_length=120)
    attack_mode: Literal['melee', 'firearm']
    firing_mode: FirearmFiringMode = FirearmFiringMode.DISCRETE
    shot_count: int = Field(default=1, ge=1, le=3)
    automatic_rounds: int | None = Field(default=None, ge=1, le=500)
    attack_roll_mode: Literal['roll', 'keeper_no_roll'] = 'roll'
    unable_defense_confirmed: bool
    attack_confirmed: bool
    reason: str = Field(min_length=1, max_length=300)


class UnopposedStrike(BaseModel):
    number: int
    attack_roll: D100Roll | None = None
    required_outcome: RollOutcome | None = None
    bullets_fired: int = 0
    bullets_hit: int = 0
    final_damage: int = 0
    malfunctioned: bool = False
    extreme_damage_applied: bool = False
    impaling_hits: int = 0
    impossible: bool = False
    hit: bool = False


class UnopposedAttackCalculation(BaseModel):
    strikes: list[UnopposedStrike]
    final_damage: int
    hp_before: int
    hp_after: int
    rounds_fired: int
    malfunctioned: bool
    defense_roll: None = None
    success: bool


@dataclass(frozen=True)
class UnopposedAttackPlan:
    profile: ScenarioNpcCombatProfile
    hp_before: int
    armor: int
    distance_feet: int | None
    aimed: bool
    melee_penalty: int


def validate_unopposed_attack(session: SessionState, request: KeeperUnopposedNpcAttackRequest) -> UnopposedAttackPlan:
    combat = session.combat_context
    if session.status != 'active' or combat is None or combat.status != 'active':
        raise ValueError("现在没有战斗。")
    if not request.unable_defense_confirmed or not request.attack_confirmed:
        raise ValueError("没有保存，请再确认一次。")
    if (combat.started_at.isoformat() != request.context_id or combat.round_number != request.round_number
            or combat.current_actor_id != request.npc_id):
        raise ConflictError("战斗的情况变了，没有攻击。请刷新再试。")
    if combat.current_turn_action_recorded and not (request.attack_mode == 'melee' and any(
            npc.npc_id == request.npc_id and npc.combat_profile
            and may_strike_again(combat, blows_per_round=npc.combat_profile.blows_per_round)
            for npc in session.scenario.npcs)):
        raise ConflictError("这个人物的完整行动已经使用，不能再次攻击。")
    if (combat.pending_npc_fighting_maneuver or combat.pending_investigator_npc_melee_attack
            or combat.pending_investigator_npc_fighting_maneuver):
        raise ConflictError('先处理别的攻击或战技。')
    if any(s.pending_damage_context is not None for s in session.character_states.values()):
        raise ConflictError('还有伤害没算，先算完。')
    target = next((p for p in session.participants if p.actor_id == request.target_actor_id), None)
    health = session.character_states.get(request.target_actor_id)
    if target is None or target.kind != 'human' or health is None or target.actor_id not in combat.participant_actor_ids:
        raise ValueError('要打的人得是正在战斗的调查员。')
    if target.actor_id not in present_investigators_at_scene(session, session.current_scene.scene_id):
        raise ValueError("目标不在战斗的地方。")
    if health.death_confirmed or health.current_hit_points <= 0:
        raise ConflictError("目标的生命已经是 0，不用再算普通伤害。")
    if not health.is_unconscious:
        raise ConflictError("他还没昏迷，要让玩家自己防御。")
    npc = next((n for n in session.scenario.npcs if n.npc_id == request.npc_id), None)
    runtime = session.canonical_state.npc_runtime.get(request.npc_id) if session.canonical_state else None
    if (npc is None or npc.combat_profile is None or runtime is None or not runtime.combat_capable
            or runtime.combat_status == 'defeated' or request.npc_id not in combat.selected_npc_ids
            or not runtime.present_in_scene
            or (runtime.active_scene_id is not None and runtime.active_scene_id != session.current_scene.scene_id)
            or not is_npc_known_to_investigator(runtime, target.actor_id)):
        raise ConflictError("这个人物没有战斗资料，请先填好。")
    profile = bounded_preparation_damage(npc.combat_profile)
    pending = combat.pending_npc_attack
    if pending is not None:
        if (pending.sweep_targets or pending.npc_id != request.npc_id or pending.target_actor_id != target.actor_id
                or pending.attack_mode != request.attack_mode or pending.round_number != combat.round_number
                or pending.firing_mode != request.firing_mode or pending.shot_count != request.shot_count
                or pending.automatic_rounds != request.automatic_rounds):
            raise ConflictError("还有别的攻击没处理完，先处理或收回。")
        sources = [e for e in session.timeline if e.event_id == request.source_declaration_event_id
            and e.created_at == pending.created_at and e.actor_id == pending.declared_by_operator_id
            and e.structured_payload.get('control_type') == 'keeper_npc_attack_declaration'
            and e.structured_payload.get('npc_id') == request.npc_id
            and e.structured_payload.get('target_actor_id') == target.actor_id]
        if len(sources) != 1:
            raise ConflictError('找不到原来的攻击，没有处理。')
    elif request.source_declaration_event_id is not None:
        raise ConflictError("原来的行动已处理，不能将旧表单当作新攻击。")
    distance = combat.participant_npc_distance_feet.get(target.actor_id, {}).get(npc.npc_id)
    aimed = pending.aim_bonus_applies if pending else runtime.firearm_aimed_target_actor_id == target.actor_id
    if request.attack_mode == 'melee':
        if (request.firing_mode != FirearmFiringMode.DISCRETE or request.shot_count != 1
                or request.automatic_rounds is not None):
            raise ValueError('近战不能包含枪械连射参数。')
    else:
        firearm = profile.firearm_profile
        if firearm is None or runtime.firearm_malfunctioned or distance is None:
            raise ConflictError("枪的情况或距离还不清楚，不能掷骰。")
        if request.attack_roll_mode != 'roll':
            raise ValueError("对方就算没法防，开枪也要正常掷骰。")
        if not parse_firearm_rate_profile(firearm.attacks_per_round).supports(request.firing_mode):
            raise ValueError('人物卡不支持这种枪械射击模式。')
        resolve_firearm_attack_parameters(distance_feet=distance, base_range_yards=firearm.base_range_yards,
            dexterity=profile.dexterity, range_damage_bands=firearm.range_damage_bands)
        if request.firing_mode == FirearmFiringMode.DISCRETE:
            if request.automatic_rounds is not None or request.shot_count > resolve_firearm_max_shots_per_round(firearm.attacks_per_round):
                raise ValueError('射击参数超出人物卡每轮上限。')
            rounds = request.shot_count
        else:
            if request.shot_count != 1 or request.automatic_rounds is None:
                raise ValueError("自动射击要锁定一组弹数计划。")
            skill = resolve_reviewed_automatic_fire_skill(card_skill_name=firearm.skill_name,
                card_skill_value=firearm.skill_value, mode=request.firing_mode,
                reviewed_full_auto_skill_name=firearm.full_auto_skill_name,
                reviewed_full_auto_skill_value=firearm.full_auto_skill_value)
            build_automatic_fire_volley_plan(mode=request.firing_mode, rounds_to_fire=request.automatic_rounds,
                skill_value=skill.skill_value, rate_profile=parse_firearm_rate_profile(firearm.attacks_per_round))
            rounds = request.automatic_rounds
        if runtime.firearm_loaded_ammo is None or rounds > runtime.firearm_loaded_ammo:
            raise ConflictError("枪里的子弹不够打这么多发。")
    penalty = int(any(e.effect == 'create_disadvantage' and e.next_melee_penalty_dice_remaining > 0
                      for e in runtime.fighting_maneuver_effects))
    return UnopposedAttackPlan(profile, health.current_hit_points, target.character.armor_value, distance, aimed, penalty)


def unopposed_attack_choices(session: SessionState) -> list[dict[str, object]]:
    combat = session.combat_context
    if session.status != 'active' or combat is None or combat.status != 'active':
        return []
    npc = next((n for n in session.scenario.npcs if n.npc_id == combat.current_actor_id), None)
    if npc is None or npc.combat_profile is None:
        return []
    runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
    if runtime is None:
        return []
    gun = npc.combat_profile.firearm_profile
    pending = combat.pending_npc_attack
    if pending and pending.sweep_targets:
        return []
    choices: list[dict[str, object]] = []
    for target in session.participants:
        health = session.character_states.get(target.actor_id)
        if health is None or not health.is_unconscious or health.current_hit_points <= 0:
            continue
        if pending and pending.target_actor_id != target.actor_id:
            continue
        source_id = None
        if pending:
            sources = [e.event_id for e in session.timeline if e.created_at == pending.created_at
                and e.actor_id == pending.declared_by_operator_id
                and e.structured_payload.get('control_type') == 'keeper_npc_attack_declaration'
                and e.structured_payload.get('npc_id') == npc.npc_id
                and e.structured_payload.get('target_actor_id') == target.actor_id]
            if len(sources) != 1:
                continue
            source_id = sources[0]
            modes = [(str(pending.attack_mode), pending.firing_mode, pending.shot_count, pending.automatic_rounds)]
        else:
            modes = [('melee', FirearmFiringMode.DISCRETE, 1, None)]
            if gun:
                rate = parse_firearm_rate_profile(gun.attacks_per_round)
                if rate.supports(FirearmFiringMode.DISCRETE):
                    modes.append(('firearm', FirearmFiringMode.DISCRETE, 1, None))
                if rate.burst_size:
                    modes.append(('firearm', FirearmFiringMode.BURST, 1, rate.burst_size))
                if rate.full_auto_supported:
                    modes.append(('firearm', FirearmFiringMode.FULL_AUTO, 1, 3))
        for mode, firing, shots, rounds in modes:
            request = KeeperUnopposedNpcAttackRequest(operator_id=session.keeper_id,
                expected_state_version=session.state_version, context_id=combat.started_at.isoformat(),
                round_number=combat.round_number, npc_id=npc.npc_id, target_actor_id=target.actor_id,
                source_declaration_event_id=source_id, attack_mode=mode, firing_mode=firing,
                shot_count=shots, automatic_rounds=rounds, unable_defense_confirmed=True,
                attack_confirmed=True, reason='仅校验主持台可显示选项，不执行攻击。')
            try:
                validate_unopposed_attack(session, request)
            except (ValueError, ConflictError):
                continue
            label = '近战' if mode == 'melee' else {
                FirearmFiringMode.DISCRETE: '单发／半自动', FirearmFiringMode.BURST: '短点射',
                FirearmFiringMode.FULL_AUTO: '全自动',
            }[firing]
            choices.append({'binding': request.model_dump(mode='json', exclude_none=True,
                exclude={'operator_id', 'expected_state_version', 'reason', 'unable_defense_confirmed',
                         'attack_confirmed', 'attack_roll_mode'}),
                'npc_name': npc.name, 'target_name': target.display_name, 'mode_label': label,
                'hp': health.current_hit_points, 'armor': target.character.armor_value,
                'locked_declaration': pending is not None,
                'maximum_shots': min(resolve_firearm_max_shots_per_round(gun.attacks_per_round),
                                     runtime.firearm_loaded_ammo or 0) if gun else 1,
                'loaded_ammo': runtime.firearm_loaded_ammo or 0})
    return choices


def calculate_unopposed_attack(
    plan: UnopposedAttackPlan, request: KeeperUnopposedNpcAttackRequest,
    roll: Callable[[str, int, int, int], D100Roll], damage: Callable[[str, str | None], int],
) -> UnopposedAttackCalculation:
    profile = plan.profile
    strikes: list[UnopposedStrike] = []
    hp = plan.hp_before
    if request.attack_mode == 'melee':
        attack = roll(profile.attack_label, profile.fighting_brawl, 0, plan.melee_penalty) if request.attack_roll_mode == 'roll' else None
        hit = attack is None or attack.outcome != RollOutcome.FUMBLE
        extreme = attack is not None and attack.outcome in {RollOutcome.CRITICAL_SUCCESS, RollOutcome.EXTREME_SUCCESS}
        db = compute_damage_bonus_expression(strength=profile.strength, size=profile.size)
        raw = maximum_damage_expression(profile.damage_expression, db_expression=db) if extreme else damage(profile.damage_expression, db) if hit else 0
        if extreme and profile.melee_impaling:
            extra_expression = profile.melee_impaling_extra_expression
            assert extra_expression is not None
            raw += damage(extra_expression, None)
        net = max(0, raw - plan.armor) if hit else 0
        strikes.append(UnopposedStrike(number=1, attack_roll=attack, hit=hit,
            final_damage=net, extreme_damage_applied=extreme, impaling_hits=int(extreme and profile.melee_impaling)))
    else:
        firearm = profile.firearm_profile
        assert firearm is not None and plan.distance_feet is not None
        parameters = resolve_firearm_attack_parameters(distance_feet=plan.distance_feet,
            base_range_yards=firearm.base_range_yards, dexterity=profile.dexterity,
            range_damage_bands=firearm.range_damage_bands)
        expression = parameters.damage_expression or firearm.damage_expression
        if request.firing_mode == FirearmFiringMode.DISCRETE:
            for number in range(1, request.shot_count + 1):
                modifiers = resolve_firearm_dice_modifiers(range_bonus_dice=parameters.bonus_dice,
                    aimed=plan.aimed and number == 1, multiple_shots=request.shot_count > 1)
                attack = roll(firearm.skill_name, firearm.skill_value, modifiers.bonus_dice, modifiers.penalty_dice)
                broken = firearm_roll_malfunctions(roll_total=attack.total, malfunction_threshold=firearm.malfunction_threshold)
                hit = not broken and firearm_outcome_meets_required_level(attack.outcome, parameters.required_outcome)
                extreme = hit and firearm_deals_extreme_damage(attack.outcome, parameters.required_outcome)
                raw = ((maximum_damage_expression(expression) + (damage(expression, None) if firearm.impaling else 0))
                       if extreme else damage(expression, None)) if hit else 0
                net = max(0, raw - plan.armor) if hit else 0
                strikes.append(UnopposedStrike(number=number, attack_roll=attack, required_outcome=parameters.required_outcome,
                    bullets_fired=1, bullets_hit=int(hit), hit=hit, final_damage=net, malfunctioned=broken,
                    extreme_damage_applied=extreme, impaling_hits=int(extreme and firearm.impaling)))
                hp = max(0, hp - net)
                if broken or hp == 0: break
        else:
            assert request.automatic_rounds is not None
            skill = resolve_reviewed_automatic_fire_skill(card_skill_name=firearm.skill_name,
                card_skill_value=firearm.skill_value, mode=request.firing_mode,
                reviewed_full_auto_skill_name=firearm.full_auto_skill_name, reviewed_full_auto_skill_value=firearm.full_auto_skill_value)
            volleys = build_automatic_fire_volley_plan(mode=request.firing_mode, rounds_to_fire=request.automatic_rounds,
                skill_value=skill.skill_value, rate_profile=parse_firearm_rate_profile(firearm.attacks_per_round))
            for volley in volleys:
                params = resolve_automatic_fire_volley_parameters(volley_number=volley.volley_number,
                    base_required_outcome=parameters.required_outcome, range_bonus_dice=parameters.bonus_dice,
                    aimed=plan.aimed, cover_penalty_dice=0)
                if params.impossible:
                    strikes.append(UnopposedStrike(number=volley.volley_number, bullets_fired=volley.bullets, impossible=True))
                    continue
                attack = roll(skill.skill_name, skill.skill_value, params.bonus_dice, params.penalty_dice)
                broken = firearm_roll_malfunctions(roll_total=attack.total, malfunction_threshold=firearm.malfunction_threshold)
                hits = resolve_automatic_fire_hit_profile(volley_bullets=volley.bullets,
                    roll_outcome=attack.outcome, required_outcome=params.required_outcome) if not broken else None
                count = hits.bullets_hit if hits else 0
                impales = hits.impaling_bullets if hits and firearm.impaling else 0
                net = sum(max(0, ((maximum_damage_expression(expression) + damage(expression, None))
                    if index < impales else damage(expression, None)) - plan.armor) for index in range(count))
                strikes.append(UnopposedStrike(number=volley.volley_number, attack_roll=attack,
                    required_outcome=params.required_outcome, bullets_fired=volley.bullets, bullets_hit=count,
                    final_damage=net, hit=count > 0, malfunctioned=broken, impaling_hits=impales))
                hp = max(0, hp - net)
                if broken or hp == 0: break
    total = sum(s.final_damage for s in strikes)
    return UnopposedAttackCalculation(strikes=strikes, final_damage=total,
        hp_before=plan.hp_before, hp_after=max(0, plan.hp_before - total),
        rounds_fired=sum(s.bullets_fired for s in strikes), malfunctioned=any(s.malfunctioned for s in strikes),
        success=any(s.hit for s in strikes))
