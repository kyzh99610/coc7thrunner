from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from coc_runner.domain.errors import ConflictError


class RestoreCopyConflict(ConflictError):
    """A safe-to-display recovery conflict, never raw stored validation details."""


class RestoreCopyIdentity(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    restore_request_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    restore_source_id: str = Field(min_length=1, max_length=120)
    expected_source_version: int = Field(ge=1)


class RestoreCopyReceipt(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    source_kind: Literal['autosave', 'checkpoint']
    source_session_id: str = Field(min_length=1, max_length=80)
    source_record_id: str = Field(min_length=1, max_length=120)
    source_version: int = Field(ge=1)
    source_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    request_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    keeper_access_sha256: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')

    @property
    def destination_session_id(self) -> str:
        # The destination is bound to one form and one source, not a client-supplied ID.
        identity = [self.source_kind, self.source_session_id, self.source_record_id, self.request_id]
        digest = hashlib.sha256(json.dumps(identity, ensure_ascii=True).encode('utf-8')).hexdigest()
        return f'session-recovery-{digest[:40]}'


def restoration_source_digest(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()
