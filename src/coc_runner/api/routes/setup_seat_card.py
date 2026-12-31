from __future__ import annotations

from html import escape
from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.api.web_app_layout import render_message_page, render_web_app_shell
from coc_runner.api.web_navigation import render_keeper_sidebar
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_service import SessionService
from coc_runner.application.setup_seat_card import (
    SetupSeatCardRequest, is_reviewed_investigator_card, seat_card_blockers, setup_card_fingerprint, untouched_setup_seats,
)
from coc_runner.domain.errors import ConflictError


router = APIRouter()
PATH = '/sessions/{session_id}/keeper/setup-cards'
PRIVATE_HEADERS = {'Cache-Control': 'no-store', 'Referrer-Policy': 'same-origin'}
SELECTION_FIELDS = frozenset({'actor_id', 'card', 'expected_state_version', 'assignment_confirmed'})


async def read_selection(request: Request) -> dict[str, str]:
    if request.headers.get('content-type', '').partition(';')[0] != 'application/x-www-form-urlencoded':
        raise ValueError("这次没有保存。请刷新页面再试。")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 4096:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
        data.extend(chunk)
    entries = parse_qsl(data.decode('utf-8'), keep_blank_values=True, strict_parsing=True,
                        max_num_fields=len(SELECTION_FIELDS), errors='strict')
    values = dict(entries)
    if len(values) != len(entries) or not values.keys() <= SELECTION_FIELDS:
        raise ValueError("这次没有保存。请刷新页面再试。")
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
        return render_message_page("只有主持人能换人物卡。", status_code=403)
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
            error, code = '请重新选人和人物卡。', 400
        except LookupError:
            error, code = '找不到这张人物卡。', 404
        except ConflictError as exc:
            error, code = str(exc), 409
        except ValueError as exc:
            error, code = str(exc), 400

    session = await run_in_threadpool(sessions.repository.get, session_id)
    if session is None:
        return render_message_page("找不到这个团，它可能已经删掉了。", status_code=404)
    blockers = seat_card_blockers(session)
    seats = untouched_setup_seats(session)
    form_html = '<p class="empty">现在没有能换卡的人。</p>'
    if seats:
        bound = {person.imported_character_source_id for person in session.participants}
        sources = [source for source in await run_in_threadpool(knowledge.list_sources)
                   if is_reviewed_investigator_card(source) and source.source_id not in bound]
        if not sources:
            form_html = '<p class="empty">还没有别的人物卡可以换上，先<a href="/app/knowledge">做一张或导入一张</a>。</p>'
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
                <label>给谁换<select name="actor_id" required><option value="">请选择</option>{seat_options}</select></label>
                <label>换成哪张<select name="card" required><option value="">请选择</option>{''.join(choices)}</select></label>
                <input type="hidden" name="assignment_confirmed" value="true" />
                <button type="submit" class="button-button">换上</button>
              </form>'''
    notice = ('<section class="notice-panel success" data-flash><p>换好了，加入码不变。</p></section>' if request.query_params.get('assigned') == '1' and not error else '')
    error_html = f'<section class="detail-error" role="alert"><h2>没有换成</h2><p>{escape(error)}</p></section>' if error else ''
    names = {person.actor_id: person.display_name for person in session.participants}
    fixed = ''.join(f'<li>{escape(names[actor])}：{reason}。</li>' for actor, reason in blockers.items() if reason)
    roster = f'<h3>不能换的</h3><ul class="meta-list">{fixed}</ul>' if fixed else ''
    page = render_web_app_shell(
        title='换人物卡', sidebar_html=render_keeper_sidebar(session.model_dump(mode="json"), active_section="cards"),
        body_html=f'''<section class="page-head"><h1>换人物卡</h1>
          <p class="summary">玩家可以先入座，人物卡做好了再换。加入码不变。</p>
          <div class="toolbar"><a class="button-link ghost" href="{base.removesuffix('/keeper')}">← 返回团概况</a></div></section>
          {notice}{error_html}<section class="surface">{form_html}{roster}</section>''',
        status_code=code,
    )
    page.headers.update(PRIVATE_HEADERS)
    return page
