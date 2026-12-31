"""Keeping pictures at hand and putting them in front of the right people."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from pydantic import ConfigDict, Field

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActorType, EventType, KeeperLiveControlRequest, LanguagePreference, ParticipantKind, SessionEvent, SessionState,
    ViewerRole, VisibilityScope,
)
from coc_runner.domain.pictures import MAX_PICTURES, PICTURE_SHOWN, SessionPicture, clean_picture
from coc_runner.domain.secrets import is_visible_to_viewer

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


class KeeperPictureRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_state_version: int = Field(ge=1)


class KeeperPictureUpload(KeeperPictureRequest):
    title: str = Field(default="", max_length=80)
    show_everyone: bool = False


class KeeperPictureShow(KeeperPictureRequest):
    actor_ids: tuple[str, ...] = Field(min_length=1, max_length=4)


def _players(session: SessionState) -> dict[str, str]:
    return {p.actor_id: p.display_name for p in session.participants if p.kind == ParticipantKind.HUMAN}


def _show(session: SessionState, picture: SessionPicture, actor_ids: tuple[str, ...], operator_id: str, now: datetime) -> str:
    names = _players(session)
    if any(actor_id not in names for actor_id in actor_ids):
        raise ValueError("请从名单里选给谁看。")
    everyone = set(actor_ids) == set(names)
    audience = (VisibilityScope.PUBLIC, []) if everyone else (
        VisibilityScope.INVESTIGATOR_PRIVATE if len(actor_ids) == 1 else VisibilityScope.SHARED_SUBSET, list(actor_ids))
    who = "大家" if everyone else "、".join(names[actor_id] for actor_id in actor_ids)
    text = f"主持人给{who}看了一张图：{picture.title}。"
    session.timeline.append(SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=audience[0], visible_to=audience[1], text=text, created_at=now,
        structured_payload={"control_type": PICTURE_SHOWN, "picture_id": picture.picture_id, "title": picture.title,
                            "width": picture.width, "height": picture.height},
        language_preference=session.language_preference))
    return text


def add_picture(service: SessionService, session_id: str, request: KeeperPictureUpload, content: bytes, filename: str) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request, allow_completed=True)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    if len(session.pictures) >= MAX_PICTURES:
        raise ConflictError(f"这一局最多放 {MAX_PICTURES} 张图。先拿掉用不上的。")
    clean = clean_picture(content)
    if any(one.picture_id == clean.picture_id for one in session.pictures):
        raise ConflictError("这张图已经在这里了。")
    now = datetime.now(timezone.utc)
    title = request.title or filename.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0].strip()[:80] or "一张图"
    picture = SessionPicture(picture_id=clean.picture_id, title=title, width=clean.width, height=clean.height, added_at=now)
    service.repository.save_picture(clean.picture_id, clean.media_type, clean.content)
    session.pictures.append(picture)
    said = (_show(session, picture, tuple(_players(session)), request.operator_id, now) if request.show_everyone
            else f"“{title}”收好了，玩家还看不到。")
    _save(service, session, expected, language, now)
    return said


def show_picture(service: SessionService, session_id: str, picture_id: str, request: KeeperPictureShow) -> str:
    session, language, _ = service._load_keeper_live_control_context(session_id, request, allow_completed=True)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    now = datetime.now(timezone.utc)
    said = _show(session, _find(session, picture_id), tuple(dict.fromkeys(request.actor_ids)), request.operator_id, now)
    _save(service, session, expected, language, now)
    return said


def drop_picture(service: SessionService, session_id: str, picture_id: str, request: KeeperPictureRequest) -> str:
    """Off the Keeper's list. Whoever has seen it keeps it."""
    session, language, _ = service._load_keeper_live_control_context(session_id, request, allow_completed=True)
    expected = service._resolve_mutation_expected_version(session, request.expected_state_version, language=language)
    picture = _find(session, picture_id)
    session.pictures.remove(picture)
    _save(service, session, expected, language, datetime.now(timezone.utc))
    return f"“{picture.title}”拿掉了。"


def _find(session: SessionState, picture_id: str) -> SessionPicture:
    picture = next((one for one in session.pictures if one.picture_id == picture_id), None)
    if picture is None:
        raise LookupError("这张图已经不在了，请刷新页面。")
    return picture


def _save(service: SessionService, session: SessionState, expected: int, language: LanguagePreference, now: datetime) -> None:
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="keeper_picture", language=language)


def picture_for(service: SessionService, session_id: str, picture_id: str, viewer_id: str | None) -> tuple[str, bytes]:
    """The picture itself, for the Keeper or for somebody it was shown to. Everyone else hears the same "no"."""
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    if viewer_id is None:
        known = any(one.picture_id == picture_id for one in session.pictures) or any(
            event.structured_payload.get("picture_id") == picture_id for event in session.timeline)
    else:
        known = viewer_id in _players(session) and any(
            event.structured_payload.get("control_type") == PICTURE_SHOWN
            and event.structured_payload.get("picture_id") == picture_id
            and is_visible_to_viewer(visibility_scope=event.visibility_scope, visible_to=event.visible_to,
                                     viewer_id=viewer_id, viewer_role=ViewerRole.INVESTIGATOR)
            for event in session.timeline)
    stored = service.repository.load_picture(picture_id) if known else None
    if stored is None:
        raise LookupError("没有这张图。")
    return stored
