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
        raise RestoreCopyConflict('恢复表单与所选存档不一致；请重新查看来源，没有创建副本。')
    with service._ordinary_check_lock:
        if source_kind == 'autosave':
            stored = service.repository.get_autosave(session_id, source_id)
            if stored is None:
                raise LookupError('未找到这个会话中的自动存档。')
            payload, version = stored.snapshot_payload, stored.version
        else:
            stored = service.repository.get_checkpoint(session_id, source_id)
            if stored is None:
                raise LookupError('未找到这个会话中的命名存档。')
            payload, version = stored.snapshot_payload, stored.source_session_version
        try:
            state = SessionState.model_validate(payload)
        except (ValidationError, ValueError) as exc:
            raise ValueError('所选存档无法通过完整性检查，没有创建恢复副本。') from exc
        if (version != identity.expected_source_version or state.state_version != version
                or (source_kind == 'autosave' and state.session_id != session_id)):
            raise RestoreCopyConflict('存档来源或版本已变化；请重新查看历史，没有创建副本。')
        receipt = RestoreCopyReceipt(source_kind=source_kind, source_session_id=session_id,
            source_record_id=source_id, source_version=version,
            source_sha256=restoration_source_digest(payload), request_id=identity.restore_request_id)
        destination = receipt.destination_session_id

        def bind_current_access() -> RestoreCopyReceipt:
            try:
                initial = access.initial_code_for(destination, 'keeper')
            except LookupError as exc:
                raise RestoreCopyConflict('已有副本的访问凭据缺失；没有重新授予访问。') from exc
            if not access.verify_code(destination, 'keeper', initial):
                raise RestoreCopyConflict('副本的主持人恢复码已轮换；旧恢复确认不能重新授权，请使用副本当前有效的恢复码。')
            return receipt.model_copy(update={'keeper_access_sha256': hashlib.sha256(initial.encode('ascii')).hexdigest()})

        def existing_copy() -> RestoredCopy | None:
            try:
                existing = service.repository.get(destination)
            except ValueError as exc:
                raise RestoreCopyConflict('这个确认已对应一份暂时无法读取的副本；没有覆盖或再次恢复。请检查已有副本的存档历史。') from exc
            if existing is None:
                return None
            receipts: list[RestoreCopyReceipt] = []
            for item in existing.audit_log:
                if item.action != AuditActionType.IMPORT or 'restore_copy_receipt' not in item.details:
                    continue
                try:
                    candidate = RestoreCopyReceipt.model_validate(item.details['restore_copy_receipt'])
                except ValueError as exc:
                    raise RestoreCopyConflict('已有副本的恢复记录无法核对；没有覆盖或授予访问。') from exc
                # Imported history can contain an ancestor's independent recovery receipt.
                if candidate.destination_session_id == destination:
                    receipts.append(candidate)
            if existing.session_id != destination or receipts != [bind_current_access()]:
                raise RestoreCopyConflict('已有副本的恢复来源或访问边界不匹配；没有覆盖或授予访问。')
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
