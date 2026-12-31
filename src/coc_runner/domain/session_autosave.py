from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.models import SessionState


class AutosaveSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(min_length=1, max_length=80)
    session_id: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)
    reason: str
    created_at: datetime
    last_event: str = ""
    last_event_id: str = ""


class StoredAutosave(AutosaveSummary):
    snapshot_payload: dict[str, Any]

    def validated_session(self) -> SessionState:
        session = SessionState.model_validate(self.snapshot_payload)
        if session.session_id != self.session_id or session.state_version != self.version:
            raise ValueError("这份自动存档对不上，没有恢复。")
        return session


class AutosaveRestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_snapshot_version: int = Field(ge=1)
    restore_as_new_session_confirmed: Literal[True]
