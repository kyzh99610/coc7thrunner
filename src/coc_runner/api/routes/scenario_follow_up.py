from __future__ import annotations

from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, where_drafts_are, writer_token
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.api.campaign_setup import list_imported_character_options
from coc_runner.api.routes.scenario_authoring import (
    CANNOT_READ, _cannot_open, download_authored_scenario, read_imported_scenario, status_of, workcopies,
)
from coc_runner.api.scenario_form import Problem, draft_form_values, edit_rows, parse_draft, problems, read_authoring_form
from coc_runner.api.web_scenario_editor import NO_STORE, render_editor, render_library
from coc_runner.api.web_campaign_roster import parse_follow_up_roster, parse_previous_browser_join
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_continuity import deterministic_follow_up_session_id
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperFollowUpSessionRequest, SessionState, SessionStatus


router = APIRouter()
PREFIX = "/app/sessions/{session_id}/keeper/follow-up/scenario"


def _source(service: SessionService, session_id: str) -> SessionState:
    source = service.repository.get(session_id)
    if source is None:
        raise LookupError("找不到上一场。请从“我的团”重新打开。")
    if source.status != SessionStatus.COMPLETED or source.scenario_resolution is None:
        raise ConflictError("上一场还没有结局。先选好结局，再写下一场。")
    return source


def _namespace(session_id: str, version: str) -> str:
    # Stable per source version: resubmitting cannot create a second campaign branch.
    return uuid5(NAMESPACE_URL, f"coc7thrunner:authored-follow-up:{session_id}:{version}").hex


@router.get(PREFIX, response_class=HTMLResponse)
def new_follow_up(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _cannot_open(str(exc), status_of(exc), session_id)
    return ensure_writer_cookie(request, render_editor(
        {"expected_state_version": str(source.state_version)}, list_imported_character_options(knowledge), follow_up_source=source))


@router.post(PREFIX + "/{step}")
async def follow_up_step(
    session_id: str, step: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    """Preview, edit entries, import, download, or finally start the next case."""
    if step not in {"preview", "expand", "import", "export", "create"}:
        return _cannot_open("没有这个操作。", 404)
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _cannot_open(str(exc), status_of(exc), session_id)
    values: dict[str, str] = {"expected_state_version": str(source.state_version)}
    cards = list_imported_character_options(knowledge)
    try:
        if step == "import":
            draft = await read_imported_scenario(request)
            if isinstance(draft, ScenarioWorkCopy):
                values.update(draft.fields)
                return ensure_writer_cookie(request, render_editor(values, cards, follow_up_source=source, notice="草稿打开了，接着写吧。"))
            values.update(draft_form_values(draft))
            preview = draft.compile(_namespace(session_id, values["expected_state_version"]))
            return ensure_writer_cookie(request, render_editor(values, cards, follow_up_source=source, preview=preview))
        # The page must say which state of the last case it was written against.
        values = {"expected_state_version": "",
                  **await read_authoring_form(request, follow_up_source=source, editing=step == "expand")}
        if step == "expand":
            shown, said = edit_rows(values)
            return render_editor(values, cards, follow_up_source=source, expanded_row=shown, notice=said)
        if step == "export":
            return download_authored_scenario(parse_draft(values))
        if step == "create":
            return _start(session_id, source, values, request, service)
        preview = parse_draft(values).compile(_namespace(session_id, values["expected_state_version"]))
        return render_editor(values, cards, follow_up_source=source, preview=preview)
    except CANNOT_READ as exc:
        found = problems(exc)
        if isinstance(exc, ConflictError):
            detail = exc.args[0] if exc.args and isinstance(exc.args[0], dict) else {}
            found = [Problem(str(detail["message"]) if detail.get("code") == "follow_up_lineage_unavailable"
                             else "上一场刚刚变了，或者已经开过下一场。请回上一场的主持台看看。")]
        if step == "import":
            return render_library(workcopies(request).list(writer_token(request) or "0" * 64), source=source, shelf=where_drafts_are(request),
                                  error=" ".join(item.text for item in found), status=status_of(exc))
        return render_editor(values, cards, follow_up_source=source, problems=found, status=status_of(exc))


def _start(session_id: str, source: SessionState, values: dict[str, str], request: Request, service: SessionService) -> Response:
    if values.get("carryover_confirmed") != "true":
        raise ValueError("这一页放得太久了，请重新打开。")
    version = values.get("expected_state_version", "")
    if not version.isdecimal() or int(version) < 1:
        raise ValueError("页面不是最新的，请重新打开。")
    if int(version) != source.state_version:
        raise ConflictError("上一场有变化，请重新检查人物状态。")
    retirements, newcomers = parse_follow_up_roster(values, source)
    start = KeeperFollowUpSessionRequest(
        operator_id=source.keeper_id, expected_state_version=int(version),
        scenario=parse_draft(values).compile(_namespace(session_id, version)),
        carryover_confirmed=True, retirements=retirements, new_participants=newcomers,
        roster_change_confirmed=bool(retirements or newcomers),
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
