from __future__ import annotations

import hashlib
import re
from typing import Protocol

from coc_runner.domain.scenario_workcopy import (
    TIMED_BRANCH_FIELDS, ScenarioWorkCopy, SavedScenarioWorkCopy, workcopy_field_limits,
)


class ScenarioWorkCopyRepository(Protocol):
    def get(self, owner: str, draft_id: str) -> SavedScenarioWorkCopy | None: ...
    def list(self, owner: str) -> list[SavedScenarioWorkCopy]: ...
    def delete(self, owner: str, draft_id: str) -> bool: ...
    def take_all(self, owner: str) -> None: ...
    def save(self, owner: str, draft_id: str, expected_revision: int, content: ScenarioWorkCopy) -> SavedScenarioWorkCopy: ...


class ScenarioWorkCopyService:
    def __init__(self, repository: ScenarioWorkCopyRepository) -> None:
        self.repository = repository

    @staticmethod
    def _owner(token: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", token):
            raise PermissionError("还没有草稿。先写一个新的。")
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def get(self, token: str, draft_id: str) -> SavedScenarioWorkCopy:
        item = self.repository.get(self._owner(token), draft_id)
        if item is None:
            raise LookupError("找不到这份草稿，可能已经删掉了。")
        return item

    def list(self, token: str) -> list[SavedScenarioWorkCopy]:
        return self.repository.list(self._owner(token))

    def take_all(self, token: str) -> None:
        """Every draft in this folder is the Keeper's, also one written in another browser or on another computer."""
        self.repository.take_all(self._owner(token))

    def delete(self, token: str, draft_id: str) -> None:
        if not self.repository.delete(self._owner(token), draft_id):
            raise LookupError("这份草稿已经不在了。")

    def save(self, token: str, draft_id: str, revision: int, form: dict[str, str]) -> SavedScenarioWorkCopy:
        if not re.fullmatch(r"[0-9a-f]{32}", draft_id) or revision < 0:
            raise ValueError("页面不是最新的，请从“我的剧本”重新打开。")
        allowed = workcopy_field_limits()
        # These optional writing fields have no non-empty defaults. Preserve empty row IDs via *_order.
        optional_fields = ("_keeper_note", "_additional_sources", "_player_handout", "_previous_search", "_after_result",
                           "_revisit_scene", "_revisit_prompt", "_moments",
                           "_earliest_day", "_earliest_time", "_latest_day", "_latest_time", "_reply_delay_minutes",
                           "_briefing_clue", "_briefing_routes", "_guarded_reply", "_ready_reply", "_midway_message",
                           "_approach_line", "_approach_wait_minutes", "_approach_personal_stance",
                           "_approach_requires_kept_pledge", "_partner",
                           "_recommendation_priority", "_personal_afterwords", "_simultaneous_outcomes",
                           "_alternative_outcome_routes", "_excluded_outcomes", "_ruled_out_by", "_anywhere", "_first_steps", "_additional_decision_scenes")
        content = ScenarioWorkCopy(fields={
            key: value for key, value in form.items() if key in allowed
            and (value or "_insert_" not in key and not key.endswith(optional_fields) and not (
                key.startswith("timed_") and key.endswith(TIMED_BRANCH_FIELDS)
            ))
        })
        return self.repository.save(self._owner(token), draft_id, revision, content)
