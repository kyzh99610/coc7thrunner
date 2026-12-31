"""The D&D tables this browser has a place at, and taking a place with a join code."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import RedirectResponse, Response

from coc_runner.api.dnd.lobby_pages import render_table_card
from coc_runner.api.local_web_trust import session_role_from_request, set_session_role_cookie
from coc_runner.api.web_join import render_join_page
from coc_runner.dnd.rules import NoTable
from coc_runner.dnd.service import DndService
from coc_runner.table_address import seat_path


def join_dnd_table(table_id: str, request: Request, code: str) -> Response:
    access = request.app.state.session_role_access
    player_only = getattr(request.state, "investigator_guest", False)
    service: DndService = request.app.state.dnd
    try:
        heroes = service.roles(table_id)
    except NoTable:
        heroes = []
    role = access.match_join_code(table_id, code, heroes)
    if role is None or player_only and role == "keeper":
        return render_join_page(table_id, invalid_code=True, player_only=player_only)
    return set_session_role_cookie(RedirectResponse(seat_path(table_id, role), status_code=303), access=access, request=request, session_id=table_id,
                                   role=role, secure=request.url.scheme == "https", issued_code=code)


def render_dnd_shelf(request: Request) -> str:
    """Every table this browser may open. Nothing about the others."""
    access = request.app.state.session_role_access
    service: DndService = request.app.state.dnd
    cards = [render_table_card(one, role=role) for one in service.tables.list() if (role := session_role_from_request(request, access, one.table_id))]
    return f'<section id="my-dnd-tables" class="surface"><h2>龙与地下城</h2><div class="card-list">{"".join(cards)}</div></section>' if cards else ""
