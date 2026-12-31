from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from fastapi import Request

from coc_runner.api.local_web_trust import has_local_keeper_access, session_role_from_request
from coc_runner.application.session_service import SessionService
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.models import SessionState


def visible_keeper_sessions(request: Request, service: SessionService) -> list[SessionState]:
    return keeper_session_directory(request, service)[0]


def keeper_session_directory(
    request: Request, service: SessionService,
) -> tuple[list[SessionState], list[str]]:
    access = request.app.state.session_role_access
    authorized_ids = [
        session_id
        for session_id in service.list_session_ids()
        if not access.is_protected(session_id)
        or session_role_from_request(request, access, session_id) == "keeper"
    ]
    return SessionAutosaveService(service).read_directory(authorized_ids)


@dataclass(frozen=True, slots=True)
class VisibleSessionDirectories:
    keeper: list[SessionState]
    unreadable_keeper_ids: list[str]
    investigator: list[dict[str, str]]
    keeper_actions: bool


def session_directories(request: Request, service: SessionService) -> VisibleSessionDirectories:
    access = request.app.state.session_role_access
    session_ids = service.list_session_ids()
    protected = set(access.protected_session_ids())
    roles: dict[str, str | None] = {}
    keeper_ids: list[str] = []
    for session_id in session_ids:
        # Check an absent ID too: a newly reserved role may not be in the earlier list.
        if session_id in protected or access.is_protected(session_id):
            protected.add(session_id)
            role = session_role_from_request(request, access, session_id)
            roles[session_id] = role
            if role != "keeper":
                continue
        keeper_ids.append(session_id)
    keeper, unreadable = SessionAutosaveService(service).read_directory(keeper_ids)
    return VisibleSessionDirectories(
        keeper=keeper, unreadable_keeper_ids=unreadable,
        investigator=_investigator_directory(service, roles),
        keeper_actions=not protected or "keeper" in roles.values() or has_local_keeper_access(request, access),
    )


def _investigator_directory(
    service: SessionService, roles: Mapping[str, str | None],
) -> list[dict[str, str]]:
    """Project only joined investigator cards, never serialize a keeper snapshot."""
    entries: list[dict[str, str]] = []
    for session_id, role in roles.items():
        if role is None or role == "keeper":
            continue
        try:
            entries.append(service.get_investigator_directory_entry(session_id, viewer_id=role))
        except (LookupError, ValueError, PermissionError):
            continue
    return sorted(entries, key=lambda entry: entry["updated_at"], reverse=True)
