from __future__ import annotations


class ConflictError(RuntimeError):
    """Raised when optimistic locking or stale state checks fail."""


class StoredSessionUnreadable(ValueError):
    """A stored session could not be safely bound to its database record."""

    def __init__(self, session_id: str) -> None:
        super().__init__("本局存档暂时无法读取；没有执行本次操作。")
        self.session_id = session_id

