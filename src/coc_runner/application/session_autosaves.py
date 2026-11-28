from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import SessionImportResponse, SessionState
from coc_runner.domain.session_autosave import AutosaveRestoreRequest, AutosaveSummary


AUTOSAVE_PAGE_SIZE = 20


@dataclass(frozen=True)
class AutosavePage:
    items: list[AutosaveSummary]
    next_before: str | None


@dataclass(frozen=True)
class AutosavePreview:
    summary: AutosaveSummary
    session: SessionState


class SessionAutosaveService:
    def __init__(self, sessions: SessionService) -> None:
        self.sessions = sessions

    def read_directory(self, authorized_session_ids: list[str]) -> tuple[list[SessionState], list[str]]:
        readable: list[SessionState] = []
        unreadable: list[str] = []
        for session_id in authorized_session_ids:
            try:
                state = self.sessions.repository.get(session_id)
            except ValueError:
                state = None
            if state is None or state.session_id != session_id:
                unreadable.append(session_id)
            else:
                readable.append(state)
        return readable, unreadable

    def list_page(self, session_id: str, *, before: str | None = None) -> AutosavePage:
        items = self.sessions.repository.list_autosaves(
            session_id, before=before, limit=AUTOSAVE_PAGE_SIZE + 1,
        )
        return AutosavePage(
            items=items[:AUTOSAVE_PAGE_SIZE],
            next_before=items[AUTOSAVE_PAGE_SIZE - 1].snapshot_id
            if len(items) > AUTOSAVE_PAGE_SIZE else None,
        )

    def preview(
        self, session_id: str, snapshot_id: str, *, expected_version: int | None = None,
    ) -> AutosavePreview:
        try:
            stored = self.sessions.repository.get_autosave(session_id, snapshot_id)
            if stored is None:
                raise LookupError("未找到这个会话中的自动存档。请返回历史列表重新选择。")
            state = stored.validated_session()
        except (ValidationError, ValueError) as exc:
            # Validation details may contain private save data; do not render them.
            raise ValueError("这个自动存档无法通过完整性检查，未执行恢复。可选择其他时点。") from exc
        if expected_version is not None and stored.version != expected_version:
            raise ValueError("所选自动存档版本与确认表单不一致，未执行恢复。请重新查看预览。")
        return AutosavePreview(
            summary=AutosaveSummary.model_validate(stored.model_dump(exclude={"snapshot_payload"})),
            session=state,
        )

    def restore(
        self, session_id: str, snapshot_id: str, request: AutosaveRestoreRequest,
        *, new_session_id: str,
    ) -> SessionImportResponse:
        preview = self.preview(session_id, snapshot_id, expected_version=request.expected_snapshot_version)
        if new_session_id == session_id:
            raise ValueError("只能恢复为独立新会话，不能覆盖原会话。")
        return self.sessions.import_session(
            preview.session.model_dump(mode="json"), new_session_id=new_session_id,
            independent_copy=True,
        )
