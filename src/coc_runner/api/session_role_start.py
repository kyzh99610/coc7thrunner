from __future__ import annotations

from uuid import uuid4

from fastapi import Request

from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import SessionStartRequest


class SessionRoleStartDenied(ValueError):
    pass


def prepare_session_role_start(
    *,
    request: Request,
    service: SessionService,
    start_request: SessionStartRequest,
) -> tuple[SessionStartRequest, bool]:
    """Reserve access before a new session can become visible through any route."""
    if start_request.session_id is None:
        start_request = start_request.model_copy(
            update={"session_id": f"session-web-{uuid4().hex}"}
        )
    session_id = start_request.session_id
    access = request.app.state.session_role_access
    try:
        service.snapshot_session(session_id)
    except LookupError:
        pass
    else:
        if not access.is_protected(session_id):
            return start_request, False
        if session_role_from_request(request, access, session_id) != "keeper":
            raise SessionRoleStartDenied("此团已存在，请使用主持人恢复码加入。")
        return start_request, True
    if not access.reserve(session_id) and session_role_from_request(
        request, access, session_id
    ) != "keeper":
        raise SessionRoleStartDenied("此团已存在，请使用主持人恢复码加入。")
    return start_request, True


def reserve_restored_session_role(request: Request) -> str:
    """Claim a fresh restoration ID before the imported state becomes visible."""
    session_id = f"session-{uuid4().hex}"
    if not request.app.state.session_role_access.reserve(session_id):
        raise SessionRoleStartDenied("恢复会话的访问凭据冲突，请重新操作。")
    return session_id
