from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import Protocol

from coc_runner.application.investigator_rolls import InvestigatorRollService
from coc_runner.domain.investigator_workcopy import (
    CHARACTER_WORKCOPY_LIMITS, InvestigatorWorkCopy, SavedInvestigatorWorkCopy,
)


class InvestigatorWorkCopyRepository(Protocol):
    def get(self, owner: str, draft_id: str) -> SavedInvestigatorWorkCopy | None: ...
    def list(self, owner: str) -> list[SavedInvestigatorWorkCopy]: ...
    def delete(self, owner: str, draft_id: str) -> bool: ...
    def take_all(self, owner: str) -> None: ...
    def save(self, owner: str, draft_id: str, expected_revision: int,
             content: InvestigatorWorkCopy) -> SavedInvestigatorWorkCopy: ...


class InvestigatorWorkCopyService:
    def __init__(self, repository: InvestigatorWorkCopyRepository, rolls: InvestigatorRollService) -> None:
        self._repository = repository
        self._rolls = rolls

    @staticmethod
    def _owner(token: str) -> str:
        if re.fullmatch(r"[a-f0-9]{64}", token) is None:
            raise PermissionError("请先打开做人物卡的页面。")
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def get(self, token: str, draft_id: str) -> SavedInvestigatorWorkCopy:
        item = self._repository.get(self._owner(token), draft_id)
        if item is None:
            raise LookupError("找不到这份草稿，可能已经删掉了。")
        return item

    def list(self, token: str) -> list[SavedInvestigatorWorkCopy]:
        return self._repository.list(self._owner(token))

    def take_all(self, token: str) -> None:
        """Every draft in this folder is the Keeper's, also one written in another browser or on another computer."""
        self._repository.take_all(self._owner(token))

    def delete(self, token: str, draft_id: str) -> None:
        if not self._repository.delete(self._owner(token), draft_id):
            raise LookupError("这份草稿已经不在了。")

    def save(self, token: str, draft_id: str, expected_revision: int,
             form: Mapping[str, str]) -> SavedInvestigatorWorkCopy:
        owner = self._owner(token)
        if re.fullmatch(r"[a-f0-9]{32}", draft_id) is None or expected_revision < 0:
            raise ValueError("这份人物草稿读不出来，请从列表重新打开。")
        content = InvestigatorWorkCopy(fields={
            key: value for key, value in form.items() if key in CHARACTER_WORKCOPY_LIMITS
        })
        if content.fields.get("standard_roll_receipt"):
            self._rolls.verify(content.fields["creation_request_id"], content.fields["standard_roll_receipt"])
        return self._repository.save(owner, draft_id, expected_revision, content)
