"""Keeper-approved delivery of authored pages without putting their contents in session logs."""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import ConfigDict, Field

from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, HandoutDelivery, KeeperLiveControlRequest, SessionEvent,
    SessionStatus, VisibilityScope,
)
from coc_runner.domain.npc_chronology import dialogue_time
from coc_runner.domain.scenario_handouts import DELIVERY, RECEIPT_TEXT, page_offers

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


class KeeperHandoutRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1, strict=True)
    readers: tuple[str, ...] = Field(min_length=1, max_length=4)
    edition: Literal["original", "revised"]
    confirmed: Literal[True]


def deliver_page(
    service: SessionService, session_id: str, clue_id: str, request: KeeperHandoutRequest,
) -> None:
    session, language, _ = service._load_keeper_live_control_context(session_id, request)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if not service.has_role_isolation(session_id):
        raise PermissionError("请先开启角色隔离，再交付私密附页。")
    service._require_no_active_development_phase(session, language)
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("请在已开场且尚未结束的游戏中交付附页。")
    offer = page_offers(session).get(clue_id)
    if not offer or offer.revised is None or offer.revised != (request.edition == "revised"):
        raise ValueError("请核对附页和游戏时钟，刷新后再确认当前版本。")
    if len(set(request.readers)) != len(request.readers) or not set(request.readers) <= set(offer.recipients):
        raise ValueError("只能选择在当前现场、已掌握必要材料且未收过这张附页的调查员。")
    receipt = HandoutDelivery(clue_id=clue_id, readers=request.readers, revised=offer.revised)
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
