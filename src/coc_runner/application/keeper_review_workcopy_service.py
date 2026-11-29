from __future__ import annotations

from collections.abc import Collection
from typing import Protocol

from coc_runner.application.player_turn_resolution import extract_source_player_action_ids
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.keeper_review_workcopy import KeeperReviewCopyExpectation, KeeperReviewText, SavedKeeperReviewWorkCopy
from coc_runner.domain.models import DraftAction, ReviewStatus, SessionState, SessionStatus


class KeeperReviewWorkCopyRepository(Protocol):
    def get_many(self, session_id: str, draft_ids: Collection[str]) -> dict[str, SavedKeeperReviewWorkCopy]: ...

    def save(
        self, session_id: str, draft_id: str, *, session_version: int, expected_revision: int,
        text: KeeperReviewText | None,
    ) -> SavedKeeperReviewWorkCopy: ...


def _available(draft: DraftAction) -> bool:
    return draft.review_status == ReviewStatus.PENDING and draft.invalidated_by_rollback_version is None


def _offline_source(draft: DraftAction) -> tuple[str, ...]:
    if draft.structured_action.get('offline_turn_draft') is not True or any(draft.effects.model_dump().values()):
        return ()
    return extract_source_player_action_ids(draft.structured_action)


def _anchor(draft: DraftAction, drafts: dict[str, DraftAction]) -> str:
    sources = _offline_source(draft)
    if len(sources) != 1:
        return draft.draft_id
    visited = {draft.draft_id}
    cursor = draft
    while cursor.supersedes_draft_id is not None:
        previous = drafts.get(cursor.supersedes_draft_id)
        if (previous is None or previous.draft_id in visited or previous.review_status != ReviewStatus.REGENERATED
                or previous.invalidated_by_rollback_version is not None or _offline_source(previous) != sources
                or previous.actor_id != draft.actor_id or previous.actor_type != draft.actor_type
                or previous.visibility_scope != draft.visibility_scope or set(previous.visible_to) != set(draft.visible_to)):
            break
        visited.add(previous.draft_id)
        cursor = previous
    return cursor.draft_id


class KeeperReviewWorkCopyService:
    def __init__(self, sessions: SessionService, repository: KeeperReviewWorkCopyRepository) -> None:
        self.sessions = sessions
        self.repository = repository

    def visible(self, session: SessionState) -> dict[str, SavedKeeperReviewWorkCopy]:
        if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            return {}
        drafts = {item.draft_id: item for item in session.draft_actions}
        keys = {key: _anchor(item, drafts) for key, item in drafts.items() if _available(item)}
        stored = self.repository.get_many(session.session_id, set(keys.values()))
        return {key: stored[anchor] for key, anchor in keys.items() if anchor in stored}

    @staticmethod
    def expectation(session: SessionState, draft_id: str, revision: int) -> KeeperReviewCopyExpectation | None:
        drafts = {item.draft_id: item for item in session.draft_actions}
        draft = drafts.get(draft_id)
        return KeeperReviewCopyExpectation(_anchor(draft, drafts), revision) if draft is not None and _available(draft) else None

    def save(
        self, session_id: str, draft_id: str, *, keeper_id: str, expected_revision: int,
        text: KeeperReviewText | None,
    ) -> SavedKeeperReviewWorkCopy:
        session = self.sessions.repository.get(session_id)
        if session is None or session.keeper_id != keeper_id:
            raise PermissionError('只能保存本团主持人的私人审稿副本。')
        drafts = {item.draft_id: item for item in session.draft_actions}
        draft = drafts.get(draft_id)
        if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or draft is None or not _available(draft):
            raise ConflictError('这条草稿已经处理或不在本团待审区，没有保存私人副本。')
        return self.repository.save(session_id, _anchor(draft, drafts), session_version=session.state_version,
                                    expected_revision=expected_revision, text=text)
