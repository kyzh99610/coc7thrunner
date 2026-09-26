from __future__ import annotations

from fastapi import Request

from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import SessionState


def visible_keeper_sessions(request: Request, service: SessionService) -> list[SessionState]:
    access = request.app.state.session_role_access
    return [
        session
        for session in service.list_sessions()
        if not access.is_protected(session.session_id)
        or session_role_from_request(request, access, session.session_id) == "keeper"
    ]
