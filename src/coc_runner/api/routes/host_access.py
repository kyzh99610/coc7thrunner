from __future__ import annotations

import re

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response

from coc_runner.api.host_access import is_host, let_the_host_in, new_host_writer_token
from coc_runner.api.local_web_trust import clear_session_role_cookie, session_role_cookie_value
from coc_runner.api.web_app_layout import render_message_page
from coc_runner.host_key import OPEN_PATH


router = APIRouter()


@router.get(OPEN_PATH, include_in_schema=False)
def open_from_launcher(request: Request, to: str = "/app/sessions", ticket: str = "") -> Response:
    """The launcher's door. Whoever comes through it is the Keeper, whatever this browser was before."""
    tickets = getattr(request.app.state, "host_tickets", None)
    if tickets is None or re.fullmatch(r"/app(/[\w.-]+)*/?(\?[\w.=&%-]*)?", to, re.ASCII) is None:
        return render_message_page("没有这个页面。", status_code=404, links=[("← 回到我的团", "/app/sessions")])
    response = RedirectResponse(to, status_code=303)
    response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    if not tickets.accept(ticket, to):
        if is_host(request):
            return response
        return render_message_page("这个网址用过了，或者放得太久了。请回启动器再点一次。", status_code=403)
    let_the_host_in(request, response)
    shelf = new_host_writer_token(request)
    request.app.state.scenario_workcopy_service.take_all(shelf)
    request.app.state.investigator_workcopy_service.take_all(shelf)
    access = request.app.state.session_role_access
    for session_id in access.protected_session_ids():
        if session_role_cookie_value(request, session_id):
            clear_session_role_cookie(response, request=request, access=access, session_id=session_id)
    return response
