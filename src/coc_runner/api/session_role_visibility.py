from __future__ import annotations

from fastapi import Request

from coc_runner.api.local_web_trust import session_role_from_request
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


def visible_investigator_sessions(
    request: Request, service: SessionService,
) -> list[dict[str, str]]:
    """Project only joined investigator cards, never serialize a keeper snapshot."""
    access = request.app.state.session_role_access
    entries: list[dict[str, str]] = []
    for session_id in access.protected_session_ids():
        role = session_role_from_request(request, access, session_id)
        if role is None or role == "keeper":
            continue
        try:
            _, view = service.get_investigator_workspace(session_id, viewer_id=role)
        except (LookupError, ValueError, PermissionError):
            continue
        participant = next(p for p in view.participants if p.actor_id == role)
        entries.append({
            "session_id": session_id, "viewer_id": role,
            "title": view.scenario.title, "display_name": participant.display_name,
            "status": view.session_status.value, "scene_title": view.current_scene.title,
            "updated_at": view.updated_at.isoformat(),
            "sequence_number": str(view.continuity.sequence_number if view.continuity else 1),
            "previous_session_id": view.continuity.previous_session_id if view.continuity else "",
        })
    return sorted(entries, key=lambda entry: entry["updated_at"], reverse=True)
