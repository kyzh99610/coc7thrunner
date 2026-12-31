from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import uuid4

from coc_runner.application.dice_execution import DiceCheckKind
from coc_runner.domain.combat import CombatActorKind, CombatStatus
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import scene_event_audience
from coc_runner.domain.models import (
    ActionEffects, ActorType, AuditActionType, AuditLogEntry, AuthoritativeActionSource, EffectContractOrigin, EventType,
    ParticipantKind, SessionEvent, SessionState, SessionStatus, SessionWeaponState, VisibilityScope,
)
from coc_runner.domain.weapon_upkeep import (
    FIREARM_REPAIR, MAX_WEAPONS_OF_A_KIND, WEAPON_CHANGE, InvestigatorFirearmRepairRequest,
    InvestigatorFirearmRepairResult, KeeperWeaponChangeRequest, KeeperWeaponChangeResult, investigator_skills,
    repair_skill, weapon_skill_on_card,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def _attack_waiting(session: SessionState) -> bool:
    combat = session.combat_context
    return combat is not None and combat.status == CombatStatus.ACTIVE and any((
        combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
        combat.pending_investigator_npc_melee_attack, combat.pending_investigator_npc_fighting_maneuver,
    ))


def change_keeper_weapon(
    service: SessionService, session_id: str, actor_id: str, request: KeeperWeaponChangeRequest,
) -> KeeperWeaponChangeResult:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if session.status == SessionStatus.COMPLETED:
        raise ValueError("本局已经结束，不能再改武器。")
    person = next((p for p in session.participants if p.actor_id == actor_id), None)
    if person is None or person.kind != ParticipantKind.HUMAN:
        raise LookupError("没有找到这位调查员。")
    if _attack_waiting(session):
        raise ConflictError("先处理完正在进行的这次攻击，再改武器。")
    now = datetime.now(timezone.utc)
    state = service._ensure_character_state(session, actor_id=actor_id, current_time=now, language=language)
    character = person.character
    held = [*character.weapons, *character.melee_weapons]
    if request.operation == "gain":
        written = request.gun or request.blade
        assert written is not None
        kind = "weapons" if request.gun is not None else "melee_weapons"
        if len(getattr(character, kind)) >= MAX_WEAPONS_OF_A_KIND:
            raise ValueError(f"{person.display_name}带的武器太多了，先放下一件。")
        weapon = written.model_copy(update={
            "weapon_id": f"weapon-given-{uuid4().hex}", "source_anchor": None,
            "card_skill_value": weapon_skill_on_card(
                written.skill_name, gun=request.gun is not None, skills=investigator_skills(person, state),
                written=request.skill_value),
        })
        getattr(character, kind).append(weapon)
        text = f"{person.display_name}拿到了{weapon.name}。"
        if request.gun is not None:
            state.weapon_states[weapon.weapon_id] = SessionWeaponState(
                weapon_id=weapon.weapon_id, loaded_ammo=request.gun.magazine_capacity,
                reserve_ammo=request.gun.starting_reserve_ammo, last_updated_at=now)
            text = text[:-1] + f"，枪里 {request.gun.magazine_capacity} 发，备用 {request.gun.starting_reserve_ammo} 发。"
    else:
        found = next((one for one in held if one.weapon_id == request.weapon_id), None)
        if found is None:
            raise LookupError(f"{person.display_name}已经没有这件武器了，请刷新页面。")
        weapon = found
        runtime = state.weapon_states.get(weapon.weapon_id)
        if request.operation == "drop":
            for kind in ("weapons", "melee_weapons"):
                setattr(character, kind, [one for one in getattr(character, kind) if one.weapon_id != weapon.weapon_id])
            state.weapon_states.pop(weapon.weapon_id, None)
            text = f"{person.display_name}不再带着{weapon.name}。"
        elif weapon not in character.weapons:
            raise ValueError(f"{weapon.name}不是枪。")
        else:
            if runtime is None:
                runtime = state.weapon_states[weapon.weapon_id] = SessionWeaponState(weapon_id=weapon.weapon_id, loaded_ammo=0)
            if request.operation == "repair":
                if not runtime.malfunctioned:
                    raise ConflictError(f"{weapon.name}没有坏。")
                runtime.malfunctioned, runtime.repair_actions_remaining = False, None
                text = f"{person.display_name}的{weapon.name}修好了。"
            else:
                capacity = weapon.magazine_capacity  # type: ignore[union-attr]
                if (request.loaded_ammo or 0) > capacity:
                    raise ValueError(f"{weapon.name}最多装 {capacity} 发。")
                if (runtime.loaded_ammo, runtime.reserve_ammo) == (request.loaded_ammo, request.reserve_ammo):
                    raise ValueError("弹药没有变化。")
                runtime.loaded_ammo, runtime.reserve_ammo = request.loaded_ammo or 0, request.reserve_ammo or 0
                text = f"{person.display_name}的{weapon.name}：枪里 {runtime.loaded_ammo} 发，备用 {runtime.reserve_ammo} 发。"
            runtime.last_updated_at = now
    state.last_updated_at = now
    payload = {
        "type": WEAPON_CHANGE, "control_type": WEAPON_CHANGE, "operation": request.operation, "affected_actor_ids": [actor_id],
        "weapon_id": weapon.weapon_id, "weapon_name": weapon.name, "reason": request.reason, "manual_operator_confirmed": True,
    }
    if runtime_now := state.weapon_states.get(weapon.weapon_id):
        payload |= {"loaded_ammo": runtime_now.loaded_ammo, "reserve_ammo": runtime_now.reserve_ammo}
    action = service._build_authoritative_action(
        source_type=AuthoritativeActionSource.MANUAL_OPERATOR, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.SHARED_SUBSET, visible_to=[actor_id], text=text + request.reason,
        structured_action=payload, effects=ActionEffects(), effect_contract_origin=EffectContractOrigin.EXPLICIT,
        rules_grounding=None, review_summary="Keeper changed what this investigator is armed with.",
        language_preference=language, created_at=now,
    )
    service._apply_authoritative_action(
        session=session, authoritative_action=action, event_type=EventType.MANUAL_ACTION, language=language, current_time=now)
    service._append_audit_log(
        session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=request.operator_id, subject_id=actor_id,
        current_time=now, details=payload)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="keeper_weapon_changed", language=language)
    return KeeperWeaponChangeResult(
        message=text, session_id=session_id, state_version=session.state_version, actor_id=actor_id, weapon_name=weapon.name)


def repair_investigator_firearm(
    service: SessionService, session_id: str, request: InvestigatorFirearmRepairRequest,
) -> InvestigatorFirearmRepairResult:
    """One turn spent on a jammed gun: first a roll, then 1D6 turns of work."""
    from coc_runner.application import session_service as dice_module

    with service._ordinary_check_lock:
        session = service._load_session(session_id, language=service._resolve_language(request.language_preference))
        language = service._resolve_language(request.language_preference, session.language_preference)
        if session.status != SessionStatus.ACTIVE:
            raise ValueError("开场之后才能战斗。")
        service._require_no_active_development_phase(session, language)
        expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
        combat = service._require_active_combat_context(session)
        service._require_current_combat_entry(session, actor_id=request.actor_id, actor_kind=CombatActorKind.INVESTIGATOR)
        if combat.current_turn_action_recorded:
            raise ConflictError("这一轮已经行动过了，等主持人换到下一个人。")
        if _attack_waiting(session):
            raise ConflictError("先等正在进行的这次攻击有结果。")
        person = service._get_participant(session, request.actor_id, language=language)
        if person.kind != ParticipantKind.HUMAN:
            raise PermissionError("这要由玩家自己来做。")
        state = session.character_states.get(person.actor_id)
        weapon, runtime = service._require_character_weapon(person, state, request.weapon_id)
        assert state is not None
        if not runtime.malfunctioned:
            raise ConflictError(f"{weapon.name}没有卡壳。")
        now = datetime.now(timezone.utc)
        service._clear_character_firearm_aim(state)
        skill_name, target, roll = "", None, None
        if runtime.repair_actions_remaining is not None:
            left: int | None = runtime.repair_actions_remaining - 1
        else:
            skill_name, target = repair_skill(weapon, investigator_skills(person, state))
            roll = service._execute_dice_check(
                session_id=session.session_id, actor_id=person.actor_id, check_kind=DiceCheckKind.SKILL,
                label=f"排除{weapon.name}的故障（{skill_name}）", target_value=target, language=language).roll
            passed = roll.outcome not in {RollOutcome.FAILURE, RollOutcome.FUMBLE}
            left = dice_module.roll_damage_expression("1d6") - 1 if passed else None
        cleared = left is not None and left <= 0
        runtime.malfunctioned = not cleared
        runtime.repair_actions_remaining = None if cleared else left
        runtime.last_updated_at = state.last_updated_at = now
        combat.current_turn_action_recorded = True
        text = (f"{person.display_name}修好了{weapon.name}，可以再开枪。" if cleared
                else f"{person.display_name}想修{weapon.name}，这一轮没有进展。" if left is None
                else f"{person.display_name}正在修{weapon.name}，还要 {left} 轮。")
        payload = {"control_type": FIREARM_REPAIR, "weapon_id": weapon.weapon_id, "malfunction_cleared": cleared}
        session.timeline.append(SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=person.actor_id, actor_type=ActorType.INVESTIGATOR,
            **scene_event_audience(session), text=text, structured_payload=payload, is_authoritative=True,
            language_preference=language, created_at=now))
        session.audit_log.append(AuditLogEntry(
            action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=person.actor_id, subject_id=weapon.weapon_id,
            session_version=expected + 1, created_at=now, details={
                "combat_action": FIREARM_REPAIR, "skill_name": skill_name, "skill_target_value": target,
                "skill_roll_total": roll.total if roll else None, "skill_roll_outcome": roll.outcome.value if roll else None,
                "repair_actions_remaining": runtime.repair_actions_remaining, "malfunction_cleared": cleared}))
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason="investigator_firearm_repair_advanced", language=language)
    return InvestigatorFirearmRepairResult(
        message=text, session_id=session.session_id, viewer_id=person.actor_id, state_version=session.state_version,
        weapon_name=weapon.name, skill_name=skill_name, skill_target_value=target, skill_roll=roll,
        repair_actions_remaining=runtime.repair_actions_remaining, malfunction_cleared=cleared)
