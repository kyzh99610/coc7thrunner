from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ReentryCredential:
    session_id: str
    role: str
    secret: bytes = field(repr=False)


class SessionRoleAccessRepository(Protocol):
    def reserve(self, session_id: str) -> bool: ...

    def secret_for(self, session_id: str) -> bytes | None: ...

    def protected_session_ids(self) -> list[str]: ...

    def list_reentry_credentials(self) -> list[ReentryCredential]: ...

    def credential_secret_for(self, session_id: str, role: str) -> bytes | None: ...

    def replace_credential_secret(
        self, session_id: str, role: str, expected: bytes, replacement: bytes,
    ) -> bool: ...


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
        secret = self._repository.credential_secret_for(session_id, role)
        if secret is None:
            raise LookupError("这个团没有给玩家发加入码，不能用私人内容。")
        return self._code(secret, session_id, role)

    def initial_code_for(self, session_id: str, role: str) -> str:
        secret = self._repository.secret_for(session_id)
        if secret is None:
            raise LookupError("这个团没有给玩家发加入码，不能用私人内容。")
        return self._code(secret, session_id, role)

    @staticmethod
    def _code(secret: bytes, session_id: str, role: str) -> str:
        return hmac.new(
            secret,
            f"session-role-v1:{session_id}:{role}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def rotate_code(self, session_id: str, role: str, expected_code: str) -> str:
        secret = self._repository.credential_secret_for(session_id, role)
        if secret is None:
            raise LookupError("这个团没有给玩家发加入码，不能用私人内容。")
        if len(expected_code) != 64 or any(char not in "0123456789abcdef" for char in expected_code) or not hmac.compare_digest(self._code(secret, session_id, role), expected_code):
            raise ValueError("加入码刚刚换过，请刷新页面看新的。")
        replacement = secrets.token_bytes(32)
        if not self._repository.replace_credential_secret(session_id, role, secret, replacement):
            raise ValueError("加入码刚刚换过，请刷新页面看新的。")
        logger.info("Session role credential rotated", extra={"session_id": session_id, "role": role})
        return self._code(replacement, session_id, role)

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

    def find_join_session(
        self,
        code: str,
    ) -> str | None:
        """Locate an existing credential without granting or changing any role."""
        if len(code) != 64 or any(char not in "0123456789abcdef" for char in code):
            return None
        matched_session = None
        for candidate in self._repository.list_reentry_credentials():
            expected = self._code(candidate.secret, candidate.session_id, candidate.role)
            if hmac.compare_digest(expected, code):
                if matched_session is not None:
                    return None
                matched_session = candidate.session_id
        return matched_session
