from __future__ import annotations

from typing import Any

from coc_runner.domain.models import AuditActionType, SessionState


REVIEW_RECEIPT_RESULTS = {
    "approve": "review-approved",
    "edit": "review-edited",
    "manual_override": "review-edited",
    "reject": "review-rejected",
    "regenerate": "review-regenerated",
}


def review_receipt_audit_id(
    session: SessionState, *, draft_id: str, decision: str, state_version: int,
) -> str | None:
    """Find the exact completed write, even if another action followed it."""
    matches = [entry for entry in session.audit_log
               if entry.action == AuditActionType.REVIEW_DECISION
               and entry.session_version == state_version
               and entry.details.get("decision") == decision
               and (entry.details.get("draft_id") == draft_id or entry.subject_id == draft_id)]
    return matches[0].audit_id if len(matches) == 1 else None


def saved_review_receipt(session: SessionState, audit_id: str) -> dict[str, Any] | None:
    """Keeper-only presentation of a saved decision; never execute or revive it."""
    audit = next((entry for entry in session.audit_log if entry.audit_id == audit_id), None)
    if audit is None or audit.action != AuditActionType.REVIEW_DECISION:
        return None
    decision = audit.details.get("decision")
    expected_status = {
        "approve": "approved", "edit": "edited", "manual_override": "edited",
        "reject": "rejected", "regenerate": "regenerated",
    }.get(decision)
    if expected_status is None:
        return None
    draft_id = audit.details.get("draft_id") or audit.subject_id
    draft = next((item for item in session.draft_actions if item.draft_id == draft_id), None)
    if (draft is None or draft.invalidated_by_rollback_version is not None
            or draft.review_status != expected_status):
        return None
    payload: dict[str, Any] = {
        "historical_receipt": True, "state_version": audit.session_version,
        "created_at": audit.created_at.isoformat(),
    }
    if decision in {"approve", "edit", "manual_override"}:
        reviewed = next((item for item in session.reviewed_actions
                         if item.review_id == audit.subject_id and item.draft_id == draft_id), None)
        if (reviewed is None or reviewed.invalidated_by_rollback_version is not None
                or reviewed.review_status != expected_status or reviewed.decision.decision != decision):
            return None
        action = next((item for item in session.authoritative_actions
                       if item.action_id == reviewed.authoritative_action_id), None)
        if (action is None or action.invalidated_by_rollback_version is not None
                or action.source_type != "reviewed_draft" or action.review_id != reviewed.review_id
                or action.draft_id != draft_id or action.text != reviewed.final_text
                or action.visibility_scope != reviewed.visibility_scope
                or action.visible_to != reviewed.visible_to):
            return None
        payload.update({
            "reviewed_action": {"review_id": reviewed.review_id},
            "authoritative_action": {"action_id": action.action_id},
            "final_text": reviewed.final_text,
        })
        message = ("已批准草稿行动并写入权威历史。" if decision == "approve"
                   else "已采用修改后的草稿行动并写入权威历史。")
    else:
        # Rejections have audit entries, not ReviewedAction records. An old audit
        # must not impersonate a later rejection of the same rollback-restored draft.
        related = [entry for entry in session.audit_log
                   if entry.action == AuditActionType.REVIEW_DECISION
                   and (entry.subject_id == draft_id or entry.details.get("draft_id") == draft_id)]
        if not related or related[-1].audit_id != audit.audit_id or audit.subject_id != draft_id:
            return None
        if decision == "regenerate":
            replacement = next((item for item in session.draft_actions
                                if item.draft_id == audit.details.get("replacement_draft_id")), None)
            if replacement is None or replacement.supersedes_draft_id != draft_id:
                return None
        message = ("已拒绝草稿行动，未写入权威历史。" if decision == "reject"
                   else "已保存替代草稿；仍需 Keeper 单独审查，尚未采用为正式结果。")
    payload["message"] = message
    return {
        "kind": "draft_review", "target_id": draft_id,
        "decision": "edit" if decision == "manual_override" else decision,
        "editor_notes": audit.details.get("editor_notes") or "", "payload": payload,
    }
