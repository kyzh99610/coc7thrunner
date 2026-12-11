from __future__ import annotations

from html import escape
from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_service import SessionService
from coc_runner.application.setup_seat_card import (
    SetupSeatCardRequest, is_reviewed_investigator_card, setup_card_fingerprint, untouched_setup_seats,
)
from coc_runner.domain.errors import ConflictError


router = APIRouter()
PATH = '/sessions/{session_id}/keeper/setup-cards'
PRIVATE_HEADERS = {'Cache-Control': 'no-store', 'Referrer-Policy': 'same-origin'}
SELECTION_FIELDS = frozenset({'actor_id', 'card', 'expected_state_version', 'assignment_confirmed'})


async def read_selection(request: Request) -> dict[str, str]:
    if request.headers.get('content-type', '').partition(';')[0] != 'application/x-www-form-urlencoded':
        raise ValueError('请使用开团前换卡表单。')
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 4096:
            raise ValueError('换卡表单超过大小限制。')
        data.extend(chunk)
    entries = parse_qsl(data.decode('utf-8'), keep_blank_values=True, strict_parsing=True,
                        max_num_fields=len(SELECTION_FIELDS), errors='strict')
    values = dict(entries)
    if len(values) != len(entries) or not values.keys() <= SELECTION_FIELDS:
        raise ValueError('换卡表单含重复或不支持的字段，请刷新后再试。')
    return values


@router.get(PATH, response_class=HTMLResponse, response_model=None)
async def view_setup_seat_cards(
    session_id: str, request: Request, sessions: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse | RedirectResponse:
    return await _setup_seat_cards(session_id, request, sessions, knowledge, assignment=False)


@router.post(PATH, response_class=HTMLResponse, response_model=None)
async def assign_setup_seat_card(
    session_id: str, request: Request, sessions: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse | RedirectResponse:
    return await _setup_seat_cards(session_id, request, sessions, knowledge, assignment=True)


async def _setup_seat_cards(
    session_id: str, request: Request, sessions: SessionService, knowledge: KnowledgeService, *, assignment: bool,
) -> HTMLResponse | RedirectResponse:
    base = f'/app/sessions/{quote(session_id, safe="")}/keeper'
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != 'keeper':
        return HTMLResponse('此操作需要此团的 Keeper 身份。', status_code=403, headers=PRIVATE_HEADERS)
    error = ''
    code = 200
    if assignment:
        try:
            form = await read_selection(request)
            source_id, _, fingerprint = str(form.get('card') or '').rpartition('.')
            selection = SetupSeatCardRequest.model_validate({
                'actor_id': form.get('actor_id'), 'source_id': source_id, 'source_fingerprint': fingerprint,
                'expected_state_version': form.get('expected_state_version'),
                'assignment_confirmed': form.get('assignment_confirmed') == 'true',
            })
            await run_in_threadpool(sessions.assign_reviewed_setup_card, session_id, selection)
            return RedirectResponse(base + '/setup-cards?assigned=1', status_code=303, headers=PRIVATE_HEADERS)
        except ValidationError:
            error, code = '请重新选择席位和已定稿人物卡。', 400
        except LookupError:
            error, code = '未找到所选人物卡或会话。', 404
        except ConflictError as exc:
            error, code = str(exc), 409
        except ValueError as exc:
            error, code = str(exc), 400

    session = await run_in_threadpool(sessions.repository.get, session_id)
    if session is None:
        return HTMLResponse('找不到此团。', status_code=404, headers=PRIVATE_HEADERS)
    seats = untouched_setup_seats(session)
    form_html = '<p>此团没有可替换的临时席位。已开团、续案或已有正式人物卡的席位不会被覆盖。</p>'
    if seats:
        bound = {person.imported_character_source_id for person in session.participants}
        sources = [source for source in await run_in_threadpool(knowledge.list_sources)
                   if is_reviewed_investigator_card(source) and source.source_id not in bound]
        if not sources:
            form_html = '<p>资料库暂无未分配的定稿调查员卡。请先创建、导入并复核卡片，再回来换入。</p>'
        else:
            seat_options = ''.join(f'<option value="{escape(seat.actor_id, quote=True)}">'
                                   f'{escape(seat.display_name)}</option>' for seat in seats)
            choices = []
            for source in sources:
                sheet = source.character_sheet_extraction
                assert sheet is not None
                label = f'{sheet.investigator_name} · {sheet.occupation or "职业未填"} · {sheet.era}'
                choices.append(f'<option value="{escape(source.source_id, quote=True)}.{setup_card_fingerprint(source)}">'
                               f'{escape(label)}</option>')
            form_html = f'''
              <form class="form-stack" method="post" action="{base}/setup-cards">
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <label>要保留的席位<select name="actor_id" required><option value="">请选择</option>{seat_options}</select></label>
                <label>已定稿人物卡<select name="card" required><option value="">请选择</option>{''.join(choices)}</select></label>
                <label class="checkbox-line"><input type="checkbox" name="assignment_confirmed" value="true" required />
                  我已核对时代、装备及人物归属，同意把这张卡换入所选席位。</label>
                <button type="submit" class="button-button">换入原席位</button>
              </form>'''
    notice = ('<p role="status">正式卡已换入，原加入码保持有效。</p>' if request.query_params.get('assigned') == '1' and not error else '')
    error_html = f'<p role="alert">{escape(error)}</p>' if error else ''
    roster = ''.join(f'<li>{escape(person.display_name)} · '
                     f'{"临时卡" if person in seats else "保留现有卡片"}</li>' for person in session.participants)
    page = render_web_app_shell(
        title='开团前换入正式卡', sidebar_html=f'<a class="nav-link" href="{base}">返回主持台</a>',
        body_html=f'''<section class="surface"><h1>开团前换入正式卡</h1>
          <p>玩家可以先用加入码占位，正式卡定稿后再换入同一席位。不会重开团或重发加入码。</p>
          {notice}{error_html}<ul aria-label="当前席位">{roster}</ul>
          {form_html}<p><a href="/app/knowledge">打开资料库</a></p></section>''',
        status_code=code,
    )
    page.headers.update(PRIVATE_HEADERS)
    return page
