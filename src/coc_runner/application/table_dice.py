"""Throwing dice that decide nothing by themselves, and rolling behind the Keeper's screen."""
from __future__ import annotations

from datetime import datetime, timezone
from random import SystemRandom
from typing import TYPE_CHECKING, Any

from coc_runner.application.check_call import KeeperCheckCallRequest, check_scores, named_on_card
from coc_runner.application.dice_execution import DiceCheckKind
from coc_runner.domain.check_difficulty import difficulty_label, difficulty_target, meets_difficulty, rolled_against
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import player_declaration_audience
from coc_runner.domain.models import (
    ActorType, CheckDifficulty, EventType, KeeperLiveControlRequest, LanguagePreference, ParticipantKind, SessionEvent,
    SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.table_dice import HIDDEN_CHECK, TABLE_DICE, TableDiceRequest, throw_table_dice

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService

_DICE = SystemRandom()


def _already_thrown(session: SessionState, request: TableDiceRequest) -> dict[str, Any] | None:
    return next((
        event.structured_payload for event in reversed(session.timeline)
        if event.actor_id == request.actor_id and event.structured_payload.get("control_type") == TABLE_DICE
        and event.structured_payload.get("throw_key") == request.throw_key), None)


def roll_table_dice(
    service: SessionService, session_id: str, request: TableDiceRequest, *, keeper: bool,
) -> dict[str, Any]:
    """Throw once and tell whoever should know. Nothing else in the game changes."""
    with service._ordinary_check_lock:
        session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
        if keeper:
            service._load_keeper_live_control_context(session_id, KeeperLiveControlRequest(operator_id=request.actor_id))
        else:
            person = service._get_participant(session, request.actor_id, language=LanguagePreference.ZH_CN)
            if person.kind != ParticipantKind.HUMAN:
                raise PermissionError("这要由玩家自己来掷。")
        if thrown := _already_thrown(session, request):
            return thrown
        if session.status == SessionStatus.COMPLETED:
            raise ConflictError("本局已经结束了。")
        if not keeper and session.status != SessionStatus.ACTIVE:
            raise ConflictError("现在不能掷骰，等主持人开始。")
        result = throw_table_dice(request.expression, _DICE)
        who = "主持人" if keeper else person.display_name
        hidden = request.audience == "keeper"
        reason = f"（{request.reason}）" if request.reason else ""
        shown = f"{result.working}＝{result.total}" if result.working != str(result.total) else str(result.total)
        payload = {
            "control_type": TABLE_DICE, "throw_key": request.throw_key, "expression": result.expression,
            "faces": list(result.faces), "working": result.working, "total": result.total,
            "reason": request.reason, "audience": request.audience,
        }
        audience: dict[str, Any] = (
            player_declaration_audience(session, request.actor_id, private_to_keeper=hidden) if not keeper
            else {"visibility_scope": VisibilityScope.KP_ONLY if hidden else VisibilityScope.PUBLIC, "visible_to": []})
        now = datetime.now(timezone.utc)
        session.timeline.append(SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=request.actor_id,
            actor_type=ActorType.KEEPER if keeper else ActorType.INVESTIGATOR, **audience,
            text=f"{who}{'暗' if hidden and keeper else ''}掷 {result.expression}{reason}：{shown}。",
            structured_payload=payload, language_preference=session.language_preference, created_at=now))
        expected = session.state_version
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason=TABLE_DICE, language=LanguagePreference.ZH_CN)
        return payload


def roll_hidden_check(service: SessionService, session_id: str, request: KeeperCheckCallRequest) -> list[dict[str, Any]]:
    """The Keeper rolls for the investigators and keeps the answer: did they really read that face right?"""
    with service._ordinary_check_lock:
        session, language, _ = service._load_keeper_live_control_context(session_id, request)
        if session.status != SessionStatus.ACTIVE:
            raise ConflictError("先开始或继续这一局，再掷骰。")
        expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
        now = datetime.now(timezone.utc)
        level = "" if request.difficulty == CheckDifficulty.REGULAR else f"，要{difficulty_label(request.difficulty)}成功"
        rolls: list[dict[str, Any]] = []
        for actor_id in request.actor_ids:
            person = next((p for p in session.participants if p.actor_id == actor_id and p.kind == ParticipantKind.HUMAN), None)
            if person is None:
                raise ValueError("请从名单里选要掷骰的人。")
            scores = check_scores(session, actor_id, request.check_kind)
            name = named_on_card(scores, request.check_kind, request.check_name)
            if name is None:
                raise ValueError(f"{person.display_name}没有这项技能，请换一项，或不选这个人。")
            label = name if request.check_kind == "skill" else service._attribute_check_label(name)
            roll = service._execute_dice_check(
                session_id=session.session_id, actor_id=actor_id,
                check_kind=DiceCheckKind.SKILL if request.check_kind == "skill" else DiceCheckKind.ATTRIBUTE,
                label=label, target_value=scores[name], language=language,
                bonus_dice=request.bonus_dice, penalty_dice=request.penalty_dice,
            ).roll.for_investigation(session.investigation_rule, scores[name])
            roll = rolled_against(roll, request.difficulty)
            rolls.append({
                "actor_id": actor_id, "name": person.display_name, "check_label": label, "value": scores[name],
                "required_target": difficulty_target(scores[name], request.difficulty),
                "total": roll.total, "outcome": roll.outcome.value, "success": meets_difficulty(roll.outcome, request.difficulty),
            })
        said = "；".join(f"{one['name']}{one['check_label']} {one['total']}/{one['value']}，{'过了' if one['success'] else '没过'}"
                        for one in rolls)
        reason = f"（{request.reason}）" if request.reason else ""
        session.timeline.append(SessionEvent(
            event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.KP_ONLY, text=f"主持人暗骰{reason}{level}：{said}。",
            structured_payload={"control_type": HIDDEN_CHECK, "difficulty": request.difficulty.value,
                                "reason": request.reason, "rolls": rolls},
            language_preference=language, created_at=now))
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason=HIDDEN_CHECK, language=language)
        return rolls
