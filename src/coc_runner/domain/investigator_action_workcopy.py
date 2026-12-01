from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256


MAX_ACTION_WORKCOPY_TEXT = 1200
MAX_ACTION_WORKCOPY_REVISION = 2_147_483_647


@dataclass(frozen=True, slots=True)
class InvestigatorActionWorkCopyOwner:
    session_id: str
    actor_id: str
    credential_fingerprint: str = field(repr=False)

    @classmethod
    def from_verified_role(cls, session_id: str, actor_id: str, role_code: str) -> InvestigatorActionWorkCopyOwner:
        # The fingerprint binds the copy to this credential without storing a join code.
        digest = sha256(f"coc-player-action-workcopy-v1:{role_code}".encode("ascii")).hexdigest()
        return cls(session_id, actor_id, digest)


@dataclass(frozen=True, slots=True)
class InvestigatorActionWorkCopy:
    revision: int = 0
    text: str | None = field(default=None, repr=False)
