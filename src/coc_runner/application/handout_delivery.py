"""Keeper-approved delivery of authored pages without putting their contents in session logs."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from pydantic import ConfigDict, Field

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.npc_investigation import pause_departed_npc_searches
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.document_reading import STUDY, STUDY_RECEIPT, StudyRecord
from coc_runner.domain.document_study import STUDY_SKILL, private_declaration
from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, HandoutDelivery, KeeperCheckPromptRequest, KeeperLiveControlRequest, SessionEvent,
    LanguagePreference, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.npc_chronology import dialogue_time
from coc_runner.domain.scenario_handouts import DELIVERY, RECEIPT_TEXT, PageOffer, page_offers

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


class KeeperHandoutRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1, strict=True)
    readers: tuple[str, ...] = Field(min_length=1, max_length=4)
    edition: Literal["original", "revised"]
    confirmed: Literal[True]
    method: str = Field(default="", max_length=16)
    reason: str = Field(default="", max_length=300)


class KeeperStudyRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1, strict=True)
    reader: str = Field(min_length=1, max_length=80)
    minutes: int = Field(ge=1, le=1440, strict=True)
    study_confirmed: Literal[True]


class KeeperStudyCheckRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1, strict=True)
    reader: str = Field(min_length=1, max_length=80)
    source_id: str = Field(min_length=1, max_length=120)
    check_confirmed: Literal[True]
    dice_modifier: int = Field(default=0, ge=-2, le=2)


def _context(
    service: SessionService, session_id: str, clue_id: str,
    request: KeeperHandoutRequest | KeeperStudyRequest | KeeperStudyCheckRequest,
) -> tuple[SessionState, LanguagePreference, int, PageOffer]:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if not service.has_role_isolation(session_id):
        raise PermissionError("请先开启角色隔离，再交付私密附页。")
    service._require_no_active_development_phase(session, language)
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("请在已开场且尚未结束的游戏中交付附页。")
    offer = page_offers(session).get(clue_id)
    if not offer or offer.revised is None:
        raise ValueError("请核对附页和游戏时钟，刷新后再确认当前版本。")
    return session, language, expected, offer


def study_declarations(session: SessionState, actor: str) -> dict[str, str]:
    if session.status != SessionStatus.ACTIVE or any(
        p.structured_action["target_actor_id"] == actor for p in pending_check_prompts(session)
    ):
        return {}
    batch = inspect_player_turn(session)
    taken = set(batch.pending_draft_source_ids) | set(batch.rule_check_source_ids)
    return {a.action_id: a.text for a in batch.source_actions
            if a.action_id not in taken and private_declaration(a, actor)}


def request_study_check(
    service: SessionService, session_id: str, clue_id: str, request: KeeperStudyCheckRequest,
) -> None:
    with service._ordinary_check_lock:
        session, language, expected, offer = _context(service, session_id, clue_id, request)
        rule = offer.page.reading
        options = offer.reading_options.get(request.reader)
        if (not rule or not rule.study_difficulty or not options or options.study.check
                or options.remaining or options.study_block or options.library_skill < 1
                or request.source_id not in study_declarations(session, request.reader)):
            raise ValueError("请核对本人私密行动、查阅地点和用时；同一原件不能反复请求检定。")
        service._validate_keeper_world_time_mutation(session, language=language)
        service._request_investigator_check(session_id, KeeperCheckPromptRequest(
            operator_id=request.operator_id, expected_state_version=expected, target_actor_id=request.reader,
            source_player_action_id=request.source_id, check_kind="skill", check_name=STUDY_SKILL,
            difficulty=rule.study_difficulty, language_preference=language,
            bonus_dice=max(0, request.dice_modifier), penalty_dice=max(0, -request.dice_modifier),
        ), study_clue_id=clue_id)


def is_study_adjustment(session: SessionState, action_id: str) -> bool:
    """An adjustment targets the original roll, or an authorization tied to that roll."""
    actions = {action.action_id: action.structured_action for action in session.authoritative_actions}
    target = actions.get(action_id, {})
    if isinstance(original := target.get("rule_check_receipt_action_id"), str):
        target = actions.get(original, {})
    prompt_id = target.get("check_prompt_action_id")
    return isinstance(prompt_id, str) and bool(actions.get(prompt_id, {}).get("study_clue_id"))


def require_study_site(session: SessionState, actor: str, clue_id: str, prompt_id: str) -> None:
    offer = page_offers(session, reader=actor).get(clue_id)
    options = offer.reading_options.get(actor) if offer else None
    if not options or options.study_block or not options.study.check or options.study.check.prompt_id != prompt_id:
        raise ValueError("请先回到查阅地点并核对原件，或请守秘人取消请求。")


def study_page(
    service: SessionService, session_id: str, clue_id: str, request: KeeperStudyRequest,
) -> bool:
    """Record only this confirmed interval. No timer, automatic continuation or delivery."""
    session, language, expected, offer = _context(service, session_id, clue_id, request)
    options = offer.reading_options.get(request.reader)
    if not options or options.study_block or request.minutes > options.remaining:
        raise ValueError("请核对查阅人、所在地点及剩余时间，不能代他人累计时间。")
    service._validate_keeper_world_time_mutation(session, language=language)
    now = datetime.now(timezone.utc)
    pause_departed_npc_searches(service, session, language=language, at=now)
    minutes = service._bounded_plan_minutes(session, request.minutes)
    resolution = service._checked_world_time_advance(session, minutes, language=language)
    proof = StudyRecord(clue_id=clue_id, actor_id=request.reader, scene_id=session.current_scene.scene_id)
    session.timeline.append(SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=session.keeper_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, language_preference=language, created_at=now,
        text=STUDY_RECEIPT, structured_payload={"control_type": STUDY, "reader": proof.model_dump(mode="json")},
    ))
    service._record_world_time_advance(
        session, resolution, operator_id=request.operator_id, language=language, reason="守秘人确认经过的调查时间",
        expected_version=expected, current_time=now, study_audit=proof.model_dump(mode="json"),
    )
    return minutes == options.remaining


def deliver_page(
    service: SessionService, session_id: str, clue_id: str, request: KeeperHandoutRequest,
) -> None:
    session, language, expected, offer = _context(service, session_id, clue_id, request)
    if offer.revised != (request.edition == "revised"):
        raise ValueError("请核对附页和游戏时钟，刷新后再确认当前版本。")
    if len(set(request.readers)) != len(request.readers) or not set(request.readers) <= set(offer.recipients):
        raise ValueError("只能选择在当前现场、已掌握必要材料且未收过这张附页的调查员。")
    reading = None
    if rule := offer.page.reading:
        if len(request.readers) != 1:
            raise ValueError("译文须逐人核对，请只选一名调查员。")
        reading = offer.reading_options[request.readers[0]].confirm(rule, request.method, request.reason)
    elif request.method or request.reason:
        raise ValueError("普通附页不需要解读裁定。")
    receipt = HandoutDelivery(clue_id=clue_id, readers=request.readers, revised=offer.revised, reading=reading)
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=session.keeper_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, language_preference=language,
        text=RECEIPT_TEXT, structured_payload={"control_type": DELIVERY}, handout_delivery=receipt,
        recorded_world_time=dialogue_time(session) if offer.page.revised_from else None,
    )
    session.timeline.append(event)
    service._append_audit_log(
        session, action=AuditActionType.KEEPER_LIVE_CONTROL, actor_id=session.keeper_id,
        subject_id=clue_id, current_time=event.created_at,
        details={"control_type": DELIVERY, "event_id": event.event_id, "delivery": receipt.model_dump(mode="json")},
    )
    session.state_version += 1
    session.updated_at = event.created_at
    service._save_session(session, expected_version=expected, reason=DELIVERY, language=language)
