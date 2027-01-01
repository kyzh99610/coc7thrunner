"""A finished scenario goes in, a draft comes out. On the host's own computer only."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from coc_runner.api.multipart_file_upload import ParsedMultipartFileUpload, read_single_multipart_file
from coc_runner.api.dnd.routes import new_table_page
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.routes.scenario_workcopies import library_page
from coc_runner.api.scenario_form import draft_form_values
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, writer_token
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_live_table import wait_for_change
from coc_runner.api.web_navigation import render_table_sidebar
from coc_runner.api.web_problems import explain_in_words
from coc_runner.api.web_reading_room import ROOM, render_reading, watch
from coc_runner.application.adventure_reading import AdventureReader
from coc_runner.application.local_llm_service import LocalTurnDraftUnavailable
from coc_runner.application.reading_room import Chosen, ReadingRoom, Reads
from coc_runner.application.scenario_files import KINDS, MAX_FILE_BYTES
from coc_runner.application.scenario_reading import ScenarioReader
from coc_runner.dnd.models import MAX_HEROES
from coc_runner.domain.errors import ConflictError
from coc_runner.table_address import table_path

router = APIRouter(prefix=ROOM)
LIBRARY, NEW_TABLE = "/app/scenarios/workcopies", "/app/dnd/new"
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


def _into_a_table(request: Request, players: Sequence[str]) -> Reads:
    """A D&D adventure is worked on at its own table, so the table is what comes out."""
    service, room = request.app.state.dnd, room_of(request)

    def reads(pieces: Sequence[str], name: str, tell: Callable[[int, int, str], None], go_on: Callable[[], bool]) -> tuple[str, Sequence[str]]:
        found = AdventureReader(room.model(), tell=tell, go_on=go_on).read(pieces, name)
        table = service.create(adventure=found.adventure, title="", players=players, level=found.adventure.start_level)
        return f"{ROOM}/table/{table.table_id}", found.remarks

    return reads


def _players(text: str) -> tuple[str, ...]:
    names = tuple(one.strip()[:40] for one in text.replace("，", "、").replace(",", "、").split("、") if one.strip())
    if not 1 <= len(names) <= MAX_HEROES:
        raise ValueError(f"玩家写 1 到 {MAX_HEROES} 位，用顿号隔开。")
    return names


def _back(request: Request, rules: str, *, error: str = "", status: int = 200) -> Response:
    return new_table_page(request, {}, problem=error) if rules == "dnd5" else library_page(request, error=error, status=status)


@router.post("", response_class=HTMLResponse)
async def start_reading(request: Request) -> Response:
    token, rules = writer_token(request) or uuid4().hex + uuid4().hex, "coc7"
    try:
        if not room_of(request).model().enabled:
            raise LocalTurnDraftUnavailable("本地 AI 没有打开，请先到「本地 AI」里选一个模型。")
        upload = await read_single_multipart_file(
            request, field_name="book", max_file_bytes=MAX_FILE_BYTES, allowed_content_types=_TYPES, error_code_prefix="reading", error_scope="reading",
            file_label="剧本")
        rules = "dnd5" if upload.fields.get("rules") == "dnd5" else "coc7"
        name = upload.filename.replace("\\", "/").rpartition("/")[2][:120] or "剧本"
        if not name.lower().endswith((*KINDS, ".doc")):
            raise ValueError("只能读 PDF、Word（.docx）和纯文本（.txt）。")
        first, last = _page(upload, "first_page"), _page(upload, "last_page")
        if last and last < first:
            raise ValueError("到第几页，不能比从第几页小。")
        reads = _into_a_table(request, _players(upload.fields.get("players") or "")) if rules == "dnd5" else _into_drafts(request, token)
        room_of(request).start(Chosen(name, upload.content, "dnd5" if rules == "dnd5" else "coc7", first or 1, last), token, reads)
    except (ValueError, ConflictError, LocalTurnDraftUnavailable) as exc:
        return ensure_writer_cookie(request, _back(request, rules, error=explain_in_words(exc), status=409 if isinstance(exc, ConflictError) else 400), token)
    return ensure_writer_cookie(request, RedirectResponse(ROOM, status_code=303), token)


@router.get("", response_class=HTMLResponse)
def reading(request: Request) -> Response:
    room = room_of(request)
    if (job := room.job) is None:
        return RedirectResponse(LIBRARY + "#reading", status_code=303)
    return render_web_app_shell(title=f"读《{job.name}》", sidebar_html=render_table_sidebar(active_section="setup" if job.rules == "dnd5" else "scenarios"), body_html=render_reading(job),
                                live=watch(room.version))


@router.get("/changes", include_in_schema=False)
async def changes(request: Request, since: int = Query(default=0, ge=0), wait: float = Query(default=0, ge=0, le=20)) -> JSONResponse:
    return await wait_for_change(request, lambda: room_of(request).version, since, wait)


@router.get("/table/{table_id}")
def to_the_table(table_id: str, request: Request) -> Response:
    """Whoever handed the file over sits down as its Dungeon Master."""
    job = room_of(request).job
    if job is None or job.state != "done" or job.href != f"{ROOM}/table/{table_id}" or job.owner != writer_token(request):
        return RedirectResponse("/app/sessions", status_code=303)
    return set_session_role_cookie(RedirectResponse(table_path(table_id), status_code=303), access=request.app.state.session_role_access, request=request,
                                   session_id=table_id, role="keeper", secure=request.url.scheme == "https")


@router.post("/stop")
def stop(request: Request) -> Response:
    room_of(request).stop()
    return RedirectResponse(ROOM, status_code=303)


@router.post("/done")
def done(request: Request) -> Response:
    job = room_of(request).job
    room_of(request).forget()
    return RedirectResponse((NEW_TABLE if job and job.rules == "dnd5" else LIBRARY) + "#reading", status_code=303)
