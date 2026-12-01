from __future__ import annotations

from typing import Protocol

from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_action_workcopy import (
    MAX_ACTION_WORKCOPY_REVISION,
    MAX_ACTION_WORKCOPY_TEXT,
    InvestigatorActionWorkCopy,
    InvestigatorActionWorkCopyOwner,
)
from coc_runner.domain.models import ParticipantKind, SessionStatus


class InvestigatorActionWorkCopyRepository(Protocol):
    def get(self, owner: InvestigatorActionWorkCopyOwner) -> InvestigatorActionWorkCopy: ...

    def save(
        self, owner: InvestigatorActionWorkCopyOwner, *, expected_revision: int, text: str | None,
    ) -> InvestigatorActionWorkCopy: ...


class InvestigatorActionWorkCopyService:
    def __init__(self, sessions: SessionService, repository: InvestigatorActionWorkCopyRepository) -> None:
        self.sessions = sessions
        self.repository = repository

    def get(self, owner: InvestigatorActionWorkCopyOwner) -> InvestigatorActionWorkCopy:
        return self.repository.get(owner)

    def save(
        self, owner: InvestigatorActionWorkCopyOwner, *, expected_revision: int, text: str | None,
    ) -> InvestigatorActionWorkCopy:
        session = self.sessions.repository.get(owner.session_id)
        if session is None or not any(
            participant.actor_id == owner.actor_id and participant.kind == ParticipantKind.HUMAN
            for participant in session.participants
        ):
            raise PermissionError("只有本案的调查员本人可以保存私人行动草稿。")
        if text is not None and session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            raise ConflictError("本案尚未开始或已经结束，未修改私人行动草稿。")
        if not 0 <= expected_revision < MAX_ACTION_WORKCOPY_REVISION or (expected_revision == 0 and text is None):
            raise ValueError("私人行动草稿版本无效。")
        if text is not None and (not text.strip() or len(text) > MAX_ACTION_WORKCOPY_TEXT or "\x00" in text):
            raise ValueError("请输入不超过 1200 字的行动草稿。")
        return self.repository.save(owner, expected_revision=expected_revision, text=text)
