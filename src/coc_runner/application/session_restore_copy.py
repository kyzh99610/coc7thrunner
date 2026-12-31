from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import TYPE_CHECKING, Literal

from pydantic import ValidationError

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import AuditActionType, SessionImportResponse, SessionState
from coc_runner.domain.session_restore_copy import (
    RestoreCopyConflict, RestoreCopyIdentity, RestoreCopyReceipt, restoration_source_digest,
)

if TYPE_CHECKING:
    from coc_runner.application.session_role_access import SessionRoleAccessService
    from coc_runner.application.session_service import SessionService


@dataclass(frozen=True)
class RestoredCopy:
    response: SessionImportResponse
    reused: bool


def restore_session_copy(
    service: SessionService, access: SessionRoleAccessService, *, session_id: str,
    source_kind: Literal['autosave', 'checkpoint'], source_id: str, identity: RestoreCopyIdentity,
) -> RestoredCopy:
    """Persist the copy and its private receipt together; duplicate delivery never replays it."""
    if identity.restore_source_id != source_id:
        raise RestoreCopyConflict("存档变了，没有恢复。请重新打开再选一次。")
    with service._ordinary_check_lock:
        if source_kind == 'autosave':
            stored = service.repository.get_autosave(session_id, source_id)
            if stored is None:
                raise LookupError('未找到这个团中的自动存档。')
            payload, version = stored.snapshot_payload, stored.version
        else:
            stored = service.repository.get_checkpoint(session_id, source_id)
            if stored is None:
                raise LookupError('未找到这个团中的命名存档。')
            payload, version = stored.snapshot_payload, stored.source_session_version
        try:
            state = SessionState.model_validate(payload)
        except (ValidationError, ValueError) as exc:
            raise ValueError("这份存档坏了，没有恢复。请换一份。") from exc
        if (version != identity.expected_source_version or state.state_version != version
                or (source_kind == 'autosave' and state.session_id != session_id)):
            raise RestoreCopyConflict("存档变了，没有恢复。请重新打开再选一次。")
        receipt = RestoreCopyReceipt(source_kind=source_kind, source_session_id=session_id,
            source_record_id=source_id, source_version=version,
            source_sha256=restoration_source_digest(payload), request_id=identity.restore_request_id)
        destination = receipt.destination_session_id

        def bind_current_access() -> RestoreCopyReceipt:
            try:
                initial = access.initial_code_for(destination, 'keeper')
            except LookupError as exc:
                raise RestoreCopyConflict("已经有一份恢复出来的团，但进不去。没有改动。") from exc
            if not access.verify_code(destination, 'keeper', initial):
                raise RestoreCopyConflict("主持人的加入码换过了，请用最新的。")
            return receipt.model_copy(update={'keeper_access_sha256': hashlib.sha256(initial.encode('ascii')).hexdigest()})

        def existing_copy() -> RestoredCopy | None:
            try:
                existing = service.repository.get(destination)
            except ValueError as exc:
                raise RestoreCopyConflict("已经恢复过一次，但那份现在读不出来。没有再恢复。") from exc
            if existing is None:
                return None
            receipts: list[RestoreCopyReceipt] = []
            for item in existing.audit_log:
                if item.action != AuditActionType.IMPORT or 'restore_copy_receipt' not in item.details:
                    continue
                try:
                    candidate = RestoreCopyReceipt.model_validate(item.details['restore_copy_receipt'])
                except ValueError as exc:
                    raise RestoreCopyConflict("已经有一份恢复出来的团，但对不上。没有改动。") from exc
                # Imported history can contain an ancestor's independent recovery receipt.
                if candidate.destination_session_id == destination:
                    receipts.append(candidate)
            if existing.session_id != destination or receipts != [bind_current_access()]:
                raise RestoreCopyConflict("已经有一份恢复出来的团，但对不上。没有改动。")
            return RestoredCopy(SessionImportResponse(original_session_id=state.session_id,
                new_session_id=destination, state_version=existing.state_version), reused=True)

        reused = existing_copy()
        if reused is not None:
            return reused
        # A crash after reservation is safe to resume: no state is visible before access exists.
        access.reserve(destination)
        receipt = bind_current_access()
        try:
            response = service.import_session(payload, new_session_id=destination, restore_copy_receipt=receipt)
        except ConflictError:
            # A second app process may have committed this exact request while we were importing.
            reused = existing_copy()
            if reused is None:
                raise
            return reused
        return RestoredCopy(response, reused=False)
