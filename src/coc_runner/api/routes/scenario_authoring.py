"""Write a scenario, check it, keep drafts of it, and hand it to the table."""
from __future__ import annotations

import json
import secrets
from html import escape
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.multipart_file_upload import read_single_multipart_file
from coc_runner.api.scenario_form import (
    draft_form_values, edit_rows, parse_draft, problems, read_authoring_form,
)
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, where_drafts_are, writer_token
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.api.web_navigation import render_keeper_sidebar
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_scenario_editor import NO_STORE, render_editor, render_library, scenario_shell
from coc_runner.api.web_scenario_manual import render_run_sheet
from coc_runner.application.scenario_workcopy_service import ScenarioWorkCopyService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_workcopy import MAX_WORKCOPY_BYTES, SavedScenarioWorkCopy, ScenarioWorkCopy


router = APIRouter()
EXAMPLES = {key: f"{key}.json" for key in ("last-empty-car", "missing-rainfall", "three-minute-tide", "last-goodnight", "sixty-second-slippers", "cold-store-three")}
CANNOT_READ = (ValidationError, ValueError, LookupError, PermissionError, ConflictError)


def status_of(exc: Exception) -> int:
    return 409 if isinstance(exc, ConflictError) else 403 if isinstance(exc, PermissionError) else 404 if isinstance(exc, LookupError) else 400


def workcopies(request: Request) -> ScenarioWorkCopyService:
    return request.app.state.scenario_workcopy_service


def _blank() -> dict[str, str]:
    return {"start_request_id": uuid4().hex}


def store_workcopy(request: Request, token: str, values: dict[str, str], *, copy: bool = False) -> SavedScenarioWorkCopy:
    """Save the form into this browser's drafts and point the form at the saved copy."""
    known = values.get("workcopy_id", "")
    fresh = copy or not known
    item = workcopies(request).save(
        token, uuid4().hex if fresh else known,
        0 if fresh else int(values.get("workcopy_revision", "-1")), values)
    values.update(workcopy_id=item.draft_id, workcopy_revision=str(item.revision))
    return item


@router.get("/app/scenarios/new", response_class=HTMLResponse)
def new_scenario(request: Request) -> Response:
    return ensure_writer_cookie(request, render_editor(_blank(), []))


@router.get("/app/scenarios/examples/{key}", response_class=HTMLResponse)
def open_example(key: str, request: Request) -> Response:
    try:
        draft = read_bundled_draft(EXAMPLES[key])
        values = {**_blank(), **draft_form_values(draft)}
        return ensure_writer_cookie(request, render_editor(values, [], preview=draft.compile(values["start_request_id"])))
    except (KeyError, OSError, ValueError):
        return scenario_shell('<header class="page-head"><h1>这个剧本打不开</h1><p>文件不见了或者读不出来。</p>'
                              '<div class="toolbar"><a class="button-link" href="/app/scenarios/workcopies">回到我的剧本</a></div></header>',
                              title="这个剧本打不开", status=404)


@router.post("/app/scenarios/preview", response_class=HTMLResponse)
async def preview_scenario(request: Request) -> HTMLResponse:
    values: dict[str, str] = {}
    try:
        values = await read_authoring_form(request)
        return render_editor(values, [], preview=parse_draft(values).compile(values.get("start_request_id", "")))
    except (ValidationError, ValueError) as exc:
        return render_editor(values, [], problems=problems(exc), status=400)


@router.post("/app/scenarios/expand", response_class=HTMLResponse)
async def edit_scenario_rows(request: Request) -> HTMLResponse:
    values: dict[str, str] = {}
    try:
        values = await read_authoring_form(request, editing=True)
        shown, said = edit_rows(values)
        return render_editor(values, [], expanded_row=shown, notice=said)
    except ValueError as exc:
        return render_editor(values, [], problems=problems(exc), status=400)


@router.post("/app/scenarios/start")
async def start_with_scenario(request: Request) -> Response:
    """Check the draft, keep it, and choose it on the ordinary new-campaign page."""
    values: dict[str, str] = {}
    try:
        values = await read_authoring_form(request)
        parse_draft(values).compile(values.get("start_request_id", ""))
        token = writer_token(request) or secrets.token_hex(32)
        item = store_workcopy(request, token, values)
        return ensure_writer_cookie(request, RedirectResponse(
            f"/app/setup?scenario_template=draft:{item.draft_id}", status_code=303, headers=NO_STORE), token)
    except CANNOT_READ as exc:
        return render_editor(values, [], problems=problems(exc), status=status_of(exc))


async def read_imported_scenario(request: Request) -> ScenarioAuthoringDraft | ScenarioWorkCopy:
    upload = await read_single_multipart_file(
        request, field_name="scenario_file", max_file_bytes=MAX_WORKCOPY_BYTES,
        allowed_content_types=frozenset({"application/json", "application/octet-stream", "text/plain"}),
        error_code_prefix="scenario_import", error_scope="scenario_import", file_label="剧本文件（最多 256 KB）",
    )

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError("这个文件的内容有重复，没有导入。")
        return dict(pairs)

    try:
        payload = json.loads(upload.content.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("这个文件读不出来。请选择从这里下载的剧本文件。") from exc
    if isinstance(payload, dict) and payload.get("format") == "coc-scenario-workcopy/v1":
        return ScenarioWorkCopy.model_validate(payload)
    if not isinstance(payload, dict) or payload.get("format") != "coc-original-scenario/v1":
        raise ValueError("这不是剧本文件，没有导入。")
    return ScenarioAuthoringDraft.model_validate(payload)


@router.post("/app/scenarios/import", response_class=HTMLResponse)
async def import_scenario(request: Request) -> Response:
    values = _blank()
    try:
        draft = await read_imported_scenario(request)
        if isinstance(draft, ScenarioWorkCopy):
            values.update(draft.fields)
            return ensure_writer_cookie(request, render_editor(values, [], notice="草稿打开了，接着写吧。"))
        values.update(draft_form_values(draft))
        return ensure_writer_cookie(request, render_editor(values, [], preview=draft.compile(values["start_request_id"])))
    except (ValidationError, ValueError) as exc:
        return render_library(workcopies(request).list(writer_token(request) or secrets.token_hex(32)), source=None,
                              shelf=where_drafts_are(request),
                              error=" ".join(item.text for item in problems(exc)), status=400)


def download_authored_scenario(draft: ScenarioAuthoringDraft) -> Response:
    # Validate the same scaffold the destination editor will preview, without allocating a session.
    draft.compile("0" * 32)
    name = quote(f"{draft.title}.json", safe="")
    return Response(content=draft.portable_json(), media_type="application/json", headers={
        **NO_STORE, "Content-Disposition": f"attachment; filename=\"scenario.json\"; filename*=UTF-8''{name}",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/app/scenarios/export")
async def export_scenario_editor(request: Request) -> Response:
    values = _blank()
    try:
        values.update(await read_authoring_form(request))
        return download_authored_scenario(parse_draft(values))
    except (ValidationError, ValueError) as exc:
        return render_editor(values, [], problems=problems(exc), status=400)


def _session(service: SessionService, session_id: str) -> SessionState:
    session = service.repository.get(session_id)
    if session is None:
        raise LookupError("找不到这个团。")
    return session


def _cannot_open(text: str, status: int, session_id: str = "") -> HTMLResponse:
    back, label = ((f"/app/sessions/{quote(session_id, safe='')}/keeper", "主持台") if session_id and status != 404
                   else ("/app/sessions", "我的团"))
    return scenario_shell(f'<header class="page-head"><h1>打不开</h1><p>{escape(text)}</p>'
                          f'<div class="toolbar"><a class="button-link" href="{back}">← 回到{label}</a></div></header>', title="打不开", status=status)


@router.get("/app/sessions/{session_id}/keeper/module", response_class=HTMLResponse)
def module_run_sheet(session_id: str, service: SessionService = Depends(get_session_service)) -> HTMLResponse:
    try:
        session = _session(service, session_id)
    except LookupError as exc:
        return _cannot_open(str(exc), 404)
    scenario, prefix = session.scenario, f'/app/sessions/{quote(session_id, safe="")}/keeper/module'
    tools = ("" if scenario.authoring_source is None else
             f'<div class="toolbar"><a class="button-link secondary" href="{prefix}/copy">改成我的剧本</a>'
             f'<a class="button-link ghost" href="{prefix}/export" download>下载剧本文件</a></div>')
    page = render_web_app_shell(
        title=f"主持手册 · {scenario.title}",
        sidebar_html=render_keeper_sidebar(session.model_dump(mode="json"), active_section="module"),
        body_html=f'<header class="page-head"><p class="eyebrow">主持手册</p><h1>{escape(scenario.title)}</h1>'
                  f"<p>里面有真相，别让玩家看到。</p>{tools}</header>" + render_run_sheet(scenario, session_id=session_id))
    page.headers.update(NO_STORE)
    return page


@router.get("/app/sessions/{session_id}/keeper/module/export")
def export_scenario(session_id: str, service: SessionService = Depends(get_session_service)) -> Response:
    try:
        return download_authored_scenario(export_authored_draft(_session(service, session_id).scenario))
    except (LookupError, ValidationError, ValueError) as exc:
        return _cannot_open(" ".join(item.text for item in problems(exc)), status_of(exc), session_id)


@router.get("/app/sessions/{session_id}/keeper/module/copy", response_class=HTMLResponse)
def copy_scenario(session_id: str, request: Request, service: SessionService = Depends(get_session_service)) -> Response:
    try:
        draft = export_authored_draft(_session(service, session_id).scenario)
        return ensure_writer_cookie(request, render_editor({**draft_form_values(draft), **_blank()}, []))
    except (LookupError, ValueError) as exc:
        return _cannot_open(" ".join(item.text for item in problems(exc)), status_of(exc), session_id)
