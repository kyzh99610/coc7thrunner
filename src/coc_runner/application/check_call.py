"""Rolls the Keeper calls for out of the blue: "everyone, Listen", "Luck, please".

The call only asks. The player's own press of the button is the declaration the roll belongs to,
so spending Luck, pushing it and giving the outcome work exactly as they do for any other roll.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4

from pydantic import ConfigDict, Field, field_validator, model_validator

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.combined_skill_check_workflow import pending_combined_skill_check_prompts
from coc_runner.application.opposed_check_workflow import pending_opposed_check_prompts
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.chase_investigation import is_positioned_chase_participant, is_positioned_chase_quarry
from coc_runner.domain.character_creation import effective_investigator_skill_scores, effective_skill_key
from coc_runner.domain.check_difficulty import difficulty_label, difficulty_target
from coc_runner.domain.combat_investigation import is_active_combat_participant
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_activity import active_check_block_reason
from coc_runner.domain.investigator_location import investigator_scene, player_declaration_audience
from coc_runner.domain.models import (
    ActionEffects, ActorType, AuthoritativeAction, AuthoritativeActionSource, CheckDifficulty, EffectContractOrigin,
    EventType, InvestigatorAttributeCheckRequest, InvestigatorSkillCheckRequest, KeeperCheckPromptRequest,
    KeeperLiveControlRequest, LanguagePreference, ParticipantKind, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.player_declaration import is_keeper_declaration_author
from coc_runner.domain.turn_evidence import (
    CHECK_CALL, CHECK_CALL_CANCEL, CHECK_PROMPT, LUCK_CHECK, PLAYER_DECLARATION_ACTION_TYPE,
)

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


class KeeperCheckCallRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_state_version: int = Field(ge=1)
    actor_ids: tuple[str, ...] = Field(min_length=1, max_length=4)
    check_kind: Literal["skill", "attribute"]
    check_name: str = Field(min_length=1, max_length=80)
    difficulty: CheckDifficulty = CheckDifficulty.REGULAR
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    reason: str = Field(default="", max_length=300)
    private: bool = False
    shared_luck: bool = False  # one Luck roll for the whole group, made by whoever has the least

    @field_validator("actor_ids")
    @classmethod
    def once_each(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(value))

    @model_validator(mode="after")
    def one_kind_of_extra_dice(self) -> KeeperCheckCallRequest:
        if self.bonus_dice and self.penalty_dice:
            raise ValueError("奖励骰和惩罚骰只能选一种。")
        return self


class KeeperCheckCallCancelRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1)


def pending_check_calls(session: SessionState) -> tuple[AuthoritativeAction, ...]:
    """Calls nobody has rolled or taken back yet. Walking away from the place ends them."""
    closed: set[str] = set()
    calls: list[AuthoritativeAction] = []
    for action in session.authoritative_actions:
        payload = action.structured_action
        if (action.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
                or action.invalidated_by_rollback_version is not None
                or not is_keeper_declaration_author(
                    actor_id=action.actor_id, actor_type=action.actor_type, keeper_id=session.keeper_id)):
            continue
        if payload.get("type") == CHECK_CALL:
            calls.append(action)
        elif payload.get("type") == CHECK_PROMPT:
            closed.add(str(payload.get("check_call_action_id") or ""))
        elif payload.get("type") == CHECK_CALL_CANCEL:
            closed.update(str(item) for item in payload.get("check_call_action_ids") or [])
    here = {person.actor_id: investigator_scene(session, person.actor_id).scene_id for person in session.participants}
    return tuple(call for call in calls if call.action_id not in closed
                 and here.get(call.structured_action["target_actor_id"]) == call.structured_action["scene_id"])


def _occupied_reason(session: SessionState, actor_id: str) -> str | None:
    if is_active_combat_participant(session, actor_id):
        return "正在战斗，要等轮到他再掷"
    if is_positioned_chase_participant(session, actor_id) or is_positioned_chase_quarry(session, actor_id):
        return "正在追逐，要等轮到他再掷"
    return None


def check_call_candidates(session: SessionState) -> dict[str, str | None]:
    """Every investigator with a player, and why they cannot be asked right now."""
    asked = {call.structured_action["target_actor_id"] for call in pending_check_calls(session)}
    reasons: dict[str, str | None] = {}
    for person in session.participants:
        if person.kind != ParticipantKind.HUMAN or person.actor_id not in session.character_states:
            continue
        reasons[person.actor_id] = (
            "还没掷上一次" if person.actor_id in asked
            else "现在不能掷骰" if active_check_block_reason(session, person.actor_id)
            else _occupied_reason(session, person.actor_id)
        )
    return reasons


def _own_open_declaration(session: SessionState, actor_id: str) -> AuthoritativeAction | None:
    return next((a for a in reversed(inspect_player_turn(session).source_actions) if a.actor_id == actor_id), None)


def check_call_block_reason(session: SessionState, call: AuthoritativeAction) -> str | None:
    """Why this player cannot press the button yet."""
    actor_id = call.structured_action["target_actor_id"]
    if reason := active_check_block_reason(session, actor_id):
        return reason
    if _occupied_reason(session, actor_id):
        return "战斗或追逐开始了，要不要掷听主持人安排。"
    if (any(p.structured_action["target_actor_id"] == actor_id for p in pending_check_prompts(session))
            or pending_combined_skill_check_prompts(session.authoritative_actions, target_actor_id=actor_id)
            or pending_opposed_check_prompts(session.authoritative_actions, target_actor_id=actor_id)):
        return "先掷完另一次检定。"
    source = _own_open_declaration(session, actor_id)
    if source is not None:
        batch = inspect_player_turn(session)
        private_only = source.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
        if (source.action_id in (*batch.pending_draft_source_ids, *batch.rule_check_source_ids)
                or call.structured_action["private"] and not private_only):
            return "等主持人说完你上一个行动的结果，再掷这次。"
    return None


def check_scores(session: SessionState, actor_id: str, kind: str) -> dict[str, int]:
    """What this investigator would roll against right now, Luck included."""
    person = next(p for p in session.participants if p.actor_id == actor_id)
    state = session.character_states.get(actor_id)
    if kind == "skill":
        return effective_investigator_skill_scores(
            attributes=person.character.attributes, listed_skills=person.character.skills,
            current_skills=state.skill_baseline if state is not None else None)
    attributes = person.character.attributes.model_dump(mode="json")
    return attributes | ({LUCK_CHECK: state.current_luck} if state is not None else {})


def named_on_card(scores: dict[str, int], kind: str, name: str) -> str | None:
    """The same skill may be punctuated differently on another investigator's card."""
    if kind == "attribute" or name in scores:
        return name if scores.get(name, 0) > 0 else None
    return next((own for own, value in scores.items() if value > 0 and effective_skill_key(own) == effective_skill_key(name)), None)


def check_call_payload(session: SessionState, call: AuthoritativeAction) -> dict[str, Any]:
    """One waiting call as a page shows it."""
    asked = call.structured_action
    value = int(check_scores(session, asked["target_actor_id"], asked["check_kind"]).get(asked["check_name"]) or 0)
    return {
        "action_id": call.action_id,
        **{key: asked[key] for key in ("call_id", "target_actor_id", "check_label", "difficulty", "bonus_dice",
                                       "penalty_dice", "reason", "private")},
        "value": value, "required_target": difficulty_target(value, CheckDifficulty(asked["difficulty"])),
        "block_reason": check_call_block_reason(session, call),
    }


def call_checks(service: SessionService, session_id: str, request: KeeperCheckCallRequest) -> None:
    with service._ordinary_check_lock:
        session, language, _ = service._load_keeper_live_control_context(session_id, request)
        if session.status != SessionStatus.ACTIVE:
            raise ValueError("check_prompt_session_not_active")
        service._require_no_active_development_phase(session, language)
        expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
        candidates = check_call_candidates(session)
        now = datetime.now(timezone.utc)
        call_id = f"check-call-{uuid4().hex}"
        if any(actor_id not in candidates for actor_id in request.actor_ids):
            raise ValueError("请从名单里选要掷骰的人。")
        if request.shared_luck:
            unluckiest = min(request.actor_ids, key=lambda actor_id: check_scores(session, actor_id, "attribute").get(LUCK_CHECK, 0))
            request = request.model_copy(update={"actor_ids": (unluckiest,), "reason": request.reason or "大家一起碰运气，由幸运最低的人掷。"})
        for actor_id in request.actor_ids:
            person = service._get_participant(session, actor_id, language=language)
            if reason := candidates[actor_id]:
                raise ConflictError(f"{person.display_name}{reason}。")
            name = named_on_card(check_scores(session, actor_id, request.check_kind), request.check_kind, request.check_name)
            if name is None:
                raise ValueError(f"{person.display_name}没有这项技能，请换一项，或不选这个人。")
            label = name if request.check_kind == "skill" else service._attribute_check_label(name)
            level = "" if request.difficulty == CheckDifficulty.REGULAR else f"（{difficulty_label(request.difficulty)}）"
            text = (f"请{person.display_name}掷{label}{level}。" + request.reason if language == LanguagePreference.ZH_CN
                    else f"Keeper calls for {person.display_name}: {request.difficulty.value} {label}. {request.reason}".rstrip())
            service._append_authoritative_fact(
                session=session, event_type=EventType.MANUAL_ACTION, current_time=now,
                authoritative_action=service._build_authoritative_action(
                    source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                    actor_id=request.operator_id, actor_type=ActorType.KEEPER,
                    visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[actor_id],
                    text=text, structured_action={
                        "type": CHECK_CALL, "call_id": call_id, "target_actor_id": actor_id,
                        "scene_id": investigator_scene(session, actor_id).scene_id,
                        "check_kind": request.check_kind, "check_name": name, "check_label": label,
                        "difficulty": request.difficulty.value, "bonus_dice": request.bonus_dice,
                        "penalty_dice": request.penalty_dice, "reason": request.reason, "private": request.private,
                    }, effects=ActionEffects(), effect_contract_origin=EffectContractOrigin.EXPLICIT,
                    rules_grounding=None, language_preference=language, created_at=now,
                ),
            )
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason="keeper_check_called", language=language)


def cancel_check_call(
    service: SessionService, session_id: str, call_id: str, request: KeeperCheckCallCancelRequest,
) -> None:
    """Let everyone who has not rolled yet off the hook."""
    with service._ordinary_check_lock:
        session, language, _ = service._load_keeper_live_control_context(session_id, request)
        expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
        calls = [call for call in pending_check_calls(session) if call.structured_action["call_id"] == call_id]
        if not calls:
            raise ConflictError("check_prompt_missing_or_closed")
        now = datetime.now(timezone.utc)
        service._append_authoritative_fact(
            session=session, event_type=EventType.MANUAL_ACTION, current_time=now,
            authoritative_action=service._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id, actor_type=ActorType.KEEPER, visibility_scope=VisibilityScope.KP_ONLY,
                visible_to=[], text="主持人决定这次不用掷骰。" if language == LanguagePreference.ZH_CN else "Keeper took back the call.",
                structured_action={"type": CHECK_CALL_CANCEL, "check_call_action_ids": [call.action_id for call in calls]},
                effects=ActionEffects(), effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None, language_preference=language, created_at=now,
            ),
        )
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=expected, reason="keeper_check_call_cancelled", language=language)


def answer_check_call(service: SessionService, session_id: str, *, actor_id: str, call_action_id: str) -> str:
    """Record the player's side of the call and return the locked request they are about to roll.

    The call itself can be used once, so several players may press at the same moment
    without any of them being told that the page is out of date.
    """
    with service._ordinary_check_lock:
        session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
        language = session.language_preference
        if session.status != SessionStatus.ACTIVE:
            raise ValueError("check_prompt_session_not_active")
        call = next((c for c in pending_check_calls(session)
                     if c.action_id == call_action_id and c.structured_action["target_actor_id"] == actor_id), None)
        if call is None:
            raise ConflictError("check_prompt_missing_or_closed")
        if reason := check_call_block_reason(session, call):
            raise ConflictError(reason)
        payload = call.structured_action
        expected, now = session.state_version, datetime.now(timezone.utc)
        source = _own_open_declaration(session, actor_id)
        if source is None:
            audience = player_declaration_audience(session, actor_id, private_to_keeper=payload["private"])
            source = service._build_authoritative_action(
                source_type=AuthoritativeActionSource.HUMAN_PLAYER,
                actor_id=actor_id, actor_type=ActorType.INVESTIGATOR, **audience,
                text=(f"按主持人的要求掷{payload['check_label']}。" if language == LanguagePreference.ZH_CN
                      else f"Rolls {payload['check_label']} as the Keeper asked."),
                structured_action={"type": PLAYER_DECLARATION_ACTION_TYPE, "check_call_action_id": call.action_id},
                effects=ActionEffects(), effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None, language_preference=language, created_at=now,
            )
            service._append_authoritative_fact(
                session=session, authoritative_action=source, event_type=EventType.PLAYER_ACTION, current_time=now)
        prompt = service._record_check_prompt(session, KeeperCheckPromptRequest(
            operator_id=call.actor_id, target_actor_id=actor_id, source_player_action_id=source.action_id,
            check_kind=payload["check_kind"], check_name=payload["check_name"], difficulty=payload["difficulty"],
            bonus_dice=payload["bonus_dice"], penalty_dice=payload["penalty_dice"],
            expected_state_version=expected,
        ), language=language, check_call_id=call.action_id)
        service._save_session(session, expected_version=expected, reason="check_call_answered", language=language)
        return prompt.action_id


def roll_check_prompt(
    service: SessionService, session_id: str, *, actor_id: str, prompt_id: str,
    companion_choice: str | None = None, authenticated_investigator_id: str | None = None,
) -> str:
    """Roll exactly what was asked, once, and return the record of the roll."""
    with service._ordinary_check_lock:
        session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
        prompt = next((p for p in pending_check_prompts(session)
                       if p.action_id == prompt_id and p.structured_action["target_actor_id"] == actor_id), None)
        if prompt is None:
            raise ConflictError("check_prompt_missing_or_closed")
        payload = prompt.structured_action
        locked = {
            "actor_id": actor_id, "check_prompt_action_id": prompt_id,
            "source_player_action_id": payload["source_player_action_id"], "expected_state_version": session.state_version,
            "bonus_dice": payload["bonus_dice"], "penalty_dice": payload["penalty_dice"],
        }
        if payload["check_kind"] == "skill":
            result = service.perform_investigator_skill_check(session_id, InvestigatorSkillCheckRequest(
                skill_name=payload["check_name"], companion_choice=companion_choice, **locked,
            ), authenticated_investigator_id=authenticated_investigator_id)
        else:
            result = service.perform_investigator_attribute_check(session_id, InvestigatorAttributeCheckRequest(
                attribute_name=payload["check_name"], **locked))
        assert result.authoritative_action is not None
        return result.authoritative_action.action_id
