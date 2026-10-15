from __future__ import annotations

import secrets
from html import escape
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.routes.playtest_setup import _list_playtest_imported_character_options
from coc_runner.api.routes.scenario_authoring import NO_STORE, error_copy, read_authoring_form, render_editor, shell
from coc_runner.api.routes.scenario_follow_up import _source
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, writer_token
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.scenario_workcopy_service import ScenarioWorkCopyService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState


router = APIRouter()
PREFIX = "/app/scenarios/workcopies"
FOLLOW_UP_PREFIX = "/app/sessions/{session_id}/keeper/follow-up/scenario/workcopies"


def _drafts(request: Request) -> ScenarioWorkCopyService:
    return request.app.state.scenario_workcopy_service


def _context(service: SessionService, session_id: str | None) -> SessionState | None:
    return _source(service, session_id) if session_id else None


@router.get(PREFIX)
def library(request: Request, session_id: str | None = None, service: SessionService = Depends(get_session_service)) -> Response:
    try:
        source = _context(service, session_id)
        token = writer_token(request) or secrets.token_hex(32)
        items = _drafts(request).list(token)
        suffix = f"?session_id={quote(source.session_id, safe='')}" if source else ""
        cards = ''.join(f'<article class="list-card"><h2>{escape(item.title)}</h2>'
            f'<p>版本 {item.revision} · 最后保存 {escape(item.updated_at.isoformat())}</p>'
            f'<a class="button-link" href="{PREFIX}/{item.draft_id}{suffix}">继续编写</a> '
            f'<a class="button-link secondary" href="{PREFIX}/{item.draft_id}/export">下载私有草稿备份</a></article>' for item in items)
        back = f'/app/sessions/{quote(source.session_id, safe="")}/keeper/follow-up/scenario' if source else '/app/scenarios/new'
        return ensure_writer_cookie(request, shell('<header class="page-head"><h1>我的私有剧本草稿</h1>'
            '<p>未完成也可保存。仅当前浏览器可读取；隐藏真相包含在本地草稿及备份中，不要发给玩家。'
            '更换浏览器前请下载备份；保存草稿不创建游戏。</p></header>'
            f'<p><a class="button-link" href="{back}">编写新草稿</a></p><div class="card-list">'
            + (cards or '<section class="surface"><h2>尚无草稿</h2><p>在编写台点击“保存未完成剧本”后，就能从这里继续。</p></section>')
            + '</div>'), token)
    except (LookupError, ConflictError) as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=404)


@router.get(PREFIX + "/{draft_id}")
def open_workcopy(draft_id: str, request: Request, session_id: str | None = None,
    service: SessionService = Depends(get_session_service), knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        item = _drafts(request).get(writer_token(request), draft_id)
        source = _context(service, session_id)
        values = dict(item.content.fields, start_request_id=uuid4().hex, workcopy_id=item.draft_id,
            workcopy_revision=str(item.revision))
        if source:
            values['expected_state_version'] = str(source.state_version)
        return render_editor(values, _list_playtest_imported_character_options(knowledge), follow_up_source=source,
            notice=f"已打开已保存草稿（版本 {item.revision}）。开团与携带确认需重新核对；不会自动创建游戏。")
    except (LookupError, PermissionError, ConflictError) as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=404)


@router.get(PREFIX + "/{draft_id}/export")
def export_workcopy(draft_id: str, request: Request) -> Response:
    try:
        item = _drafts(request).get(writer_token(request), draft_id)
        return JSONResponse(item.content.model_dump(mode='json'), headers={**NO_STORE,
            'Content-Disposition':'attachment; filename="original-scenario-draft.cocdraft"'})
    except (LookupError, PermissionError) as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=404)


async def _save(request: Request, knowledge: KnowledgeService, *, source: SessionState | None = None, copy: bool = False) -> Response:
    values: dict[str, str] = {}
    try:
        values = await read_authoring_form(request, follow_up_source=source)
        item = _drafts(request).save(writer_token(request), uuid4().hex if copy else values.get('workcopy_id', ''),
            0 if copy else int(values.get('workcopy_revision', '-1')), values)
        values.update(workcopy_id=item.draft_id, workcopy_revision=str(item.revision))
        return render_editor(values, _list_playtest_imported_character_options(knowledge), follow_up_source=source,
            notice=f"未完成剧本已保存到本机私有草稿库（版本 {item.revision}）。可关闭页面，稍后从草稿库继续。尚未创建游戏。")
    except (ValidationError, ValueError, LookupError, ConflictError, PermissionError) as exc:
        message = (str(exc) + ' 可另存为新草稿，或从草稿库重新打开已保存版本。' if isinstance(exc, ConflictError) else error_copy(exc))
        return render_editor(values, _list_playtest_imported_character_options(knowledge), follow_up_source=source,
            error=message, status=409 if isinstance(exc, ConflictError) else 403 if isinstance(exc, PermissionError) else 400)


@router.post(PREFIX + "/save")
async def save_workcopy(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return await _save(request, knowledge)


@router.post(PREFIX + "/copy")
async def copy_workcopy(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return await _save(request, knowledge, copy=True)


@router.post(FOLLOW_UP_PREFIX + "/{operation}")
async def save_follow_up_workcopy(session_id: str, operation: str, request: Request,
    service: SessionService = Depends(get_session_service), knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    if operation not in {'save', 'copy'}:
        return shell('<p>不支持的草稿操作。</p>', status=404)
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=409)
    return await _save(request, knowledge, source=source, copy=operation == 'copy')
