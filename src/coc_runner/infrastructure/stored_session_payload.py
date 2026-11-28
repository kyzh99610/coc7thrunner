from __future__ import annotations

from pydantic import ValidationError

from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.domain.models import SessionState


def read_stored_session(
    payload: str | bytes, *, session_id: str, state_version: int,
    header: tuple[str, str] | None = None,
) -> SessionState:
    try:
        state = SessionState.model_validate_json(payload)
    except ValidationError:
        # Validation errors can include the original private save contents.
        raise StoredSessionUnreadable(session_id) from None
    if (state.session_id != session_id or state.state_version != state_version
            or (header is not None and (state.status.value, state.language_preference.value) != header)):
        raise StoredSessionUnreadable(session_id)
    return state
