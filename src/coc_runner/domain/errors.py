from __future__ import annotations


class ConflictError(RuntimeError):
    """Raised when optimistic locking or stale state checks fail."""


class StoredSessionUnreadable(ValueError):
    """A stored session could not be safely bound to its database record."""

    def __init__(self, session_id: str) -> None:
        super().__init__("现在读不了这局的存档，这次没有保存。")
        self.session_id = session_id

