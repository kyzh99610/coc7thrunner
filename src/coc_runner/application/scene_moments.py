from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import AuditActionType
from coc_runner.domain.scene_moments import prepare_sighting

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def send_sighting(
    service: SessionService, session_id: str, *, version: int, operator: str, scene_id: str,
    starts_at: int, witnesses: tuple[str, ...], description: str, confirmed: bool,
) -> None:
    if not service.has_role_isolation(session_id) or confirmed is not True:
        raise PermissionError("请在启用角色隔离的桌上确认现场描写和接收者。")
    session = service._notebook_share_context(session_id, version)
    service._authorize_operator(session, operator_id=operator, language=session.language_preference)
    entry = prepare_sighting(session, scene_id=scene_id, starts_at=starts_at,
                             witnesses=witnesses, description=description)
    session.sightings.append(entry)
    now = datetime.now(timezone.utc)
    service._append_audit_log(session, action=AuditActionType.SCENE_SIGHTING, actor_id=operator,
                              subject_id=entry.receipt, current_time=now, details=entry.evidence())
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="scene_sighting", language=session.language_preference)
