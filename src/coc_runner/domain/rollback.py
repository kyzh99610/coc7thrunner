from __future__ import annotations

from datetime import datetime

from coc_runner.domain.models import (
    ReviewStatus,
    RollbackInvalidationRecord,
    SessionState,
)


def build_rollback_invalidation_record(
    *,
    current_session: SessionState,
    restored_session: SessionState,
    rollback_version: int,
    rolled_back_from_version: int,
    rolled_back_to_version: int,
    created_at: datetime,
) -> RollbackInvalidationRecord | None:
    """Copy actions removed by rollback into an audit-only invalidation record."""

    restored_draft_ids = {action.draft_id for action in restored_session.draft_actions}
    restored_review_ids = {
        action.review_id for action in restored_session.reviewed_actions
    }
    restored_authoritative_ids = {
        action.action_id for action in restored_session.authoritative_actions
    }

    invalidated_drafts = [
        action.model_copy(
            deep=True,
            update={
                "review_status": ReviewStatus.INVALIDATED,
                "invalidated_by_rollback_version": rollback_version,
            },
        )
        for action in current_session.draft_actions
        if action.draft_id not in restored_draft_ids
    ]
    invalidated_reviews = [
        action.model_copy(
            deep=True,
            update={
                "review_status": ReviewStatus.INVALIDATED,
                "invalidated_by_rollback_version": rollback_version,
            },
        )
        for action in current_session.reviewed_actions
        if action.review_id not in restored_review_ids
    ]
    invalidated_authoritative = [
        action.model_copy(
            deep=True,
            update={"invalidated_by_rollback_version": rollback_version},
        )
        for action in current_session.authoritative_actions
        if action.action_id not in restored_authoritative_ids
    ]
    if not (
        invalidated_drafts
        or invalidated_reviews
        or invalidated_authoritative
    ):
        return None

    return RollbackInvalidationRecord(
        rollback_version=rollback_version,
        rolled_back_from_version=rolled_back_from_version,
        rolled_back_to_version=rolled_back_to_version,
        invalidated_draft_actions=invalidated_drafts,
        invalidated_reviewed_actions=invalidated_reviews,
        invalidated_authoritative_actions=invalidated_authoritative,
        created_at=created_at,
    )


def append_rollback_invalidation_record(
    history: list[RollbackInvalidationRecord],
    record: RollbackInvalidationRecord | None,
) -> list[RollbackInvalidationRecord]:
    """Append one rollback record without silently accepting conflicting history."""

    copied = [item.model_copy(deep=True) for item in history]
    if record is None:
        return copied
    existing = next(
        (item for item in copied if item.rollback_version == record.rollback_version),
        None,
    )
    if existing is not None:
        if existing != record:
            raise ValueError("conflicting rollback invalidation history")
        return copied
    if copied and copied[-1].rollback_version > record.rollback_version:
        raise ValueError("rollback invalidation history must remain version ordered")
    return [*copied, record.model_copy(deep=True)]


def build_rollback_invalidation_audit_details(
    record: RollbackInvalidationRecord | None,
) -> dict[str, object]:
    if record is None:
        return {
            "invalidated_draft_count": 0,
            "invalidated_review_count": 0,
            "invalidated_authoritative_action_count": 0,
            "invalidated_draft_ids": [],
            "invalidated_review_ids": [],
            "invalidated_authoritative_action_ids": [],
        }
    return {
        "invalidated_draft_count": len(record.invalidated_draft_actions),
        "invalidated_review_count": len(record.invalidated_reviewed_actions),
        "invalidated_authoritative_action_count": len(
            record.invalidated_authoritative_actions
        ),
        "invalidated_draft_ids": [
            action.draft_id for action in record.invalidated_draft_actions
        ],
        "invalidated_review_ids": [
            action.review_id for action in record.invalidated_reviewed_actions
        ],
        "invalidated_authoritative_action_ids": [
            action.action_id for action in record.invalidated_authoritative_actions
        ],
    }
