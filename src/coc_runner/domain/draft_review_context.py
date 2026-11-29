from __future__ import annotations

from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


def _pause_resume_stamp(details: dict[str, Any]) -> tuple[int, str, str] | None:
    if details.get('control_type') != 'session_lifecycle' or details.get('result') != 'updated':
        return None
    before, after, version = details.get('from_status'), details.get('to_status'), details.get('saved_at_version')
    if type(version) is not int or (before, after) not in (('active', 'paused'), ('paused', 'active')):
        return None
    return version, before, after


def draft_context_version_drift(session: SessionState, created_at_version: int) -> int:
    """Count writes that may affect a draft, not proven private notes or pause/resume alone."""
    drift = session.state_version - created_at_version
    if drift <= 0:
        return drift
    note_versions = {
        revision.saved_at_version
        for entries in session.investigator_notebooks.values()
        for entry in entries
        for revision in entry.revisions
        if revision.session_id == session.session_id and revision.saved_at_version is not None
        and created_at_version < revision.saved_at_version <= session.state_version
    }
    if session.status != 'active':
        return drift - len(note_versions)
    # Rollback retains the audit log, so only trust a lifecycle record still present in the timeline.
    transitions = {
        (event.created_at, stamp)
        for event in session.timeline
        if event.event_type == 'manual_action' and event.actor_type == 'keeper'
        and event.actor_id == session.keeper_id and event.is_authoritative and event.visibility_scope == 'kp_only'
        and (stamp := _pause_resume_stamp(event.structured_payload)) is not None
        and created_at_version < stamp[0] <= session.state_version
    }
    lifecycle = sorted({
        stamp
        for record in session.audit_log
        if record.action == 'keeper_live_control' and record.actor_id == session.keeper_id
        and record.subject_id == session.session_id and (stamp := _pause_resume_stamp(record.details)) is not None
        and stamp[0] == record.session_version + 1 and (record.created_at, stamp) in transitions
    })
    neutral_versions = set(note_versions)
    paused_at = None
    for version, before, _ in lifecycle:
        if before == 'active':
            paused_at = version
            continue
        # Only a complete, otherwise unchanged interval can be neutral to a running draft.
        if paused_at is not None and version > paused_at and all(
            skipped in note_versions for skipped in range(paused_at + 1, version)
        ):
            neutral_versions.update((paused_at, version))
        paused_at = None
    return drift - len(neutral_versions)
