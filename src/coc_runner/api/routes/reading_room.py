"""A finished scenario goes in, a draft comes out. On the host's own computer only."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from coc_runner.api.multipart_file_upload import ParsedMultipartFileUpload, read_single_multipart_file
from coc_runner.api.scenario_form import draft_form_values
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, writer_token
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_live_table import wait_for_change
from coc_runner.api.web_navigation import render_table_sidebar
from coc_runner.api.web_problems import explain_in_words
from coc_runner.api.web_reading_room import ROOM, render_reading, watch
from coc_runner.application.local_llm_service import LocalTurnDraftUnavailable
from coc_runner.application.reading_room import Chosen, ReadingRoom, Reads
from coc_runner.application.scenario_files import KINDS, MAX_FILE_BYTES
from coc_runner.application.scenario_reading import ScenarioReader
from coc_runner.domain.errors import ConflictError

router = APIRouter(prefix=ROOM)
LIBRARY = "/app/scenarios/workcopies"
_TYPES = frozenset({
    "application/pdf", "application/x-pdf", "application/octet-stream", "text/plain", "text/markdown", "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip", "application/x-zip-compressed",
})


def room_of(request: Request) -> ReadingRoom:
    return request.app.state.reading_room


def _page(upload: ParsedMultipartFileUpload, key: str) -> int:
    text = (upload.fields.get(key) or "").strip()
    if text and not (text.isascii() and text.isdecimal() and 1 <= int(text) <= 2000):
        raise ValueError("页码要填 1 到 2000 之间的整数。")
    return int(text or 0)


def _into_drafts(request: Request, token: str) -> Reads:
    shelf, room = request.app.state.scenario_workcopy_service, room_of(request)

    def reads(pieces: Sequence[str], name: str, tell: Callable[[int, int, str], None], go_on: Callable[[], bool]) -> tuple[str, Sequence[str]]:
        reading = ScenarioReader(room.model(), tell=tell, go_on=go_on).read(pieces, name)
        item = shelf.save(token, uuid4().hex, 0, {"start_request_id": uuid4().hex, **draft_form_values(reading.draft)})
        return f"{LIBRARY}/{item.draft_id}", reading.remarks

    return reads


@router.post("", response_class=HTMLResponse)
async def start_reading(request: Request) -> Response:
    from coc_runner.api.routes.scenario_workcopies import library_page

    token = writer_token(request) or uuid4().hex + uuid4().hex
    try:
        if not room_of(request).model().enabled:
            raise LocalTurnDraftUnavailable("本地 AI 没有打开，请先到「本地 AI」里选一个模型。")
        upload = await read_single_multipart_file(
            request, field_name="book", max_file_bytes=MAX_FILE_BYTES, allowed_content_types=_TYPES, error_code_prefix="reading", error_scope="reading",
            file_label="剧本")
        name = upload.filename.replace("\\", "/").rpartition("/")[2][:120] or "剧本"
        if not name.lower().endswith((*KINDS, ".doc")):
            raise ValueError("只能读 PDF、Word（.docx）和纯文本（.txt）。")
        first, last = _page(upload, "first_page"), _page(upload, "last_page")
        if last and last < first:
            raise ValueError("到第几页，不能比从第几页小。")
        room_of(request).start(Chosen(name, upload.content, "coc7", first or 1, last), token, _into_drafts(request, token))
    except (ValueError, ConflictError, LocalTurnDraftUnavailable) as exc:
        return ensure_writer_cookie(request, library_page(request, error=explain_in_words(exc), status=409 if isinstance(exc, ConflictError) else 400), token)
    return ensure_writer_cookie(request, RedirectResponse(ROOM, status_code=303), token)


@router.get("", response_class=HTMLResponse)
def reading(request: Request) -> Response:
    room = room_of(request)
    if (job := room.job) is None:
        return RedirectResponse(LIBRARY + "#reading", status_code=303)
    return render_web_app_shell(title=f"读《{job.name}》", sidebar_html=render_table_sidebar(active_section="scenarios"), body_html=render_reading(job),
                                live=watch(room.version) if job.state == "reading" else None)


@router.get("/changes", include_in_schema=False)
async def changes(request: Request, since: int = Query(default=0, ge=0), wait: float = Query(default=0, ge=0, le=20)) -> JSONResponse:
    return await wait_for_change(request, lambda: room_of(request).version, since, wait)


@router.post("/stop")
def stop(request: Request) -> Response:
    room_of(request).stop()
    return RedirectResponse(ROOM, status_code=303)


@router.post("/done")
def done(request: Request) -> Response:
    room_of(request).forget()
    return RedirectResponse(LIBRARY + "#reading", status_code=303)
