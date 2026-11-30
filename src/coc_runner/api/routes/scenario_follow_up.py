from __future__ import annotations

from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.scenario_writer_access import ensure_writer_cookie
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.api.routes.playtest_setup import _list_playtest_imported_character_options
from coc_runner.api.routes.scenario_authoring import (
    NO_STORE, append_editor_row, download_authored_scenario, draft_form_values, error_copy, parse_draft, read_authoring_form,
    read_imported_scenario, render_editor, shell,
)
from coc_runner.api.web_campaign_roster import parse_follow_up_roster, parse_previous_browser_join
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_continuity import deterministic_follow_up_session_id
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperFollowUpSessionRequest, SessionState, SessionStatus
from coc_runner.error_details import extract_error_detail


router = APIRouter()
PREFIX = "/app/sessions/{session_id}/keeper/follow-up/scenario"


def _source(service: SessionService, session_id: str) -> SessionState:
    source = service.repository.get(session_id)
    if source is None:
        raise LookupError("找不到原场次，请从我的团重新打开。")
    if source.status != SessionStatus.COMPLETED or source.scenario_resolution is None:
        raise ConflictError("请先由 Keeper 确认原案件结局，再编写连续团后续案件。")
    return source


def _namespace(session_id: str, version: str) -> str:
    # Stable per source version: resubmitting cannot create a second campaign branch.
    return uuid5(NAMESPACE_URL, f"coc7thrunner:authored-follow-up:{session_id}:{version}").hex


def _missing_source(exc: Exception) -> HTMLResponse:
    return shell("<p>找不到已结案的原场次；请从我的团重新打开，或先完成原案。</p>",
                 status=404 if isinstance(exc, LookupError) else 409)


@router.get(PREFIX, response_class=HTMLResponse)
def new_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _missing_source(exc)
    return ensure_writer_cookie(request, render_editor({"expected_state_version": str(source.state_version)},
                         _list_playtest_imported_character_options(knowledge), follow_up_source=source))


@router.post(PREFIX + "/preview", response_class=HTMLResponse)
async def preview_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _missing_source(exc)
    values: dict[str, str] = {"expected_state_version": str(source.state_version)}
    cards = _list_playtest_imported_character_options(knowledge)
    try:
        values = await read_authoring_form(request, follow_up_source=source)
        scenario = parse_draft(values).compile(_namespace(session_id, values.get("expected_state_version", "")))
        return render_editor(values, cards, preview=scenario, follow_up_source=source)
    except (ValidationError, ValueError) as exc:
        return render_editor(values, cards, error=error_copy(exc), status=400, follow_up_source=source)


@router.post(PREFIX + "/import", response_class=HTMLResponse)
async def import_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _missing_source(exc)
    values = {"expected_state_version": str(source.state_version)}
    cards = _list_playtest_imported_character_options(knowledge)
    try:
        draft = await read_imported_scenario(request)
        if isinstance(draft, ScenarioWorkCopy):
            values.update(draft.fields)
            return ensure_writer_cookie(request, render_editor(values, cards, follow_up_source=source,
                notice="未完成草稿已载入。人物与团务状态仍来自原场次；请补写、预览并重新核对携带确认。"))
        values.update(draft_form_values(draft))
        return render_editor(values, cards, follow_up_source=source,
                             preview=draft.compile(_namespace(session_id, values["expected_state_version"])))
    except (ValidationError, ValueError) as exc:
        return render_editor(values, cards, error=error_copy(exc), status=400, follow_up_source=source)


@router.post(PREFIX + "/expand", response_class=HTMLResponse)
async def expand_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _missing_source(exc)
    values: dict[str, str] = {"expected_state_version": str(source.state_version)}
    cards = _list_playtest_imported_character_options(knowledge)
    try:
        values = await read_authoring_form(request, follow_up_source=source, editing=True)
        expanded = append_editor_row(values)
        return render_editor(values, cards, follow_up_source=source, expanded_row=expanded,
                             notice="已增加空白条目，尚未保存或创建下一场；原团和人物状态保持不变。")
    except ValueError as exc:
        return render_editor(values, cards, error=error_copy(exc), status=400, follow_up_source=source)


@router.post(PREFIX + "/export")
async def export_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _missing_source(exc)
    values = {"expected_state_version": str(source.state_version)}
    try:
        values.update(await read_authoring_form(request, follow_up_source=source))
        return download_authored_scenario(parse_draft(values))
    except (ValidationError, ValueError) as exc:
        return render_editor(values, _list_playtest_imported_character_options(knowledge),
                             error=error_copy(exc), status=400, follow_up_source=source)


@router.post(PREFIX + "/create")
async def create_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _missing_source(exc)
    values: dict[str, str] = {"expected_state_version": str(source.state_version)}
    try:
        values = await read_authoring_form(request, follow_up_source=source)
        if values.get("authoring_confirmed") != "true":
            raise ValueError("请先核对原创后续案件并明确勾选人工审阅确认。")
        if values.get("carryover_confirmed") != "true":
            raise ValueError("请先核对人物当前状态并明确确认携带至下一场。")
        version = values.get("expected_state_version", "")
        if not version.isdecimal() or int(version) < 1:
            raise ValueError("原场次版本无效；请重新打开后续案件编写入口。")
        if int(version) != source.state_version:
            raise ConflictError("原场次已变化，请重新核对人物状态。")
        scenario = parse_draft(values).compile(_namespace(session_id, version))
        retirements, newcomers = parse_follow_up_roster(values, source)
        start = KeeperFollowUpSessionRequest(
            operator_id=source.keeper_id, expected_state_version=int(version), scenario=scenario,
            carryover_confirmed=True, retirements=retirements, new_participants=newcomers,
            roster_change_confirmed=values.get("roster_change_confirmed") == "true",
            previous_browser_join_allowed=parse_previous_browser_join(values),
        )
        access = request.app.state.session_role_access
        access.reserve(deterministic_follow_up_session_id(source))
        result = service.start_follow_up_session(session_id, start)
        return set_session_role_cookie(
            RedirectResponse(f"/app/sessions/{quote(result.session_id, safe='')}/keeper?follow_up_created=true",
                             status_code=303, headers=NO_STORE),
            access=access, request=request, session_id=result.session_id, role="keeper", secure=request.url.scheme == "https",
        )
    except (ValidationError, ValueError, LookupError, PermissionError, ConflictError) as exc:
        code = 409 if isinstance(exc, ConflictError) else 403 if isinstance(exc, PermissionError) else 400
        detail = extract_error_detail(exc)
        message = (
            "原场次状态已变化、仍有未处理待办，或已创建下一场。请返回原场主持台核对后重试。"
            if isinstance(exc, ConflictError) else error_copy(exc)
        )
        if isinstance(detail, dict) and detail.get("code") == "follow_up_lineage_unavailable":
            message = detail["message"]
        return render_editor(values, _list_playtest_imported_character_options(knowledge),
                             error=message, status=code, follow_up_source=source)
