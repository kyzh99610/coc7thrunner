from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterable
from typing import Protocol


class SessionRoleAccessRepository(Protocol):
    def reserve(self, session_id: str) -> bool: ...

    def secret_for(self, session_id: str) -> bytes | None: ...

    def protected_session_ids(self) -> list[str]: ...


class SessionRoleAccessService:
    def __init__(self, repository: SessionRoleAccessRepository) -> None:
        self._repository = repository

    def reserve(self, session_id: str) -> bool:
        return self._repository.reserve(session_id)

    def is_protected(self, session_id: str) -> bool:
        return self._repository.secret_for(session_id) is not None

    def protected_session_ids(self) -> list[str]:
        return self._repository.protected_session_ids()

    def code_for(self, session_id: str, role: str) -> str:
        secret = self._repository.secret_for(session_id)
        if secret is None:
            raise LookupError("会话尚未启用角色访问。")
        return hmac.new(
            secret,
            f"session-role-v1:{session_id}:{role}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def verify_code(self, session_id: str, role: str, code: str) -> bool:
        if len(code) != 64 or any(char not in "0123456789abcdef" for char in code):
            return False
        try:
            expected = self.code_for(session_id, role)
        except LookupError:
            return False
        return hmac.compare_digest(code, expected)

    def match_join_code(
        self,
        session_id: str,
        code: str,
        investigator_ids: Iterable[str],
    ) -> str | None:
        roles = ["keeper", *investigator_ids]
        matches = [role for role in roles if self.verify_code(session_id, role, code)]
        return matches[0] if len(matches) == 1 else None
