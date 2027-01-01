"""Addresses of the D&D tables. Who may open which one is decided by the trust boundary, from the address alone."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from hashlib import sha256
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_local_llm_service
from coc_runner.api.dnd.adventure_page import render_adventure_tab
from coc_runner.api.dnd.desk_actions import DESK_ACTIONS
from coc_runner.api.dnd.desk_auto import ANCHOR as AUTO, live_with_ai, render_auto, render_player_auto, the_only_player
from coc_runner.api.dnd.desk_help import ANCHOR as HELP
from coc_runner.api.dnd.desk_page import desk_live, render_desk_body, render_steps_body, render_unreadable_body
from coc_runner.api.dnd.forms import Form, line, number, one_of
from coc_runner.api.dnd.lobby_pages import EDITIONS, dm_sidebar, player_sidebar, render_dm_lobby, render_new_table, render_recap
from coc_runner.api.dnd.parts import desk_forms, e
from coc_runner.api.dnd.player_actions import PLAYER_ACTIONS
from coc_runner.api.dnd.player_page import player_live, render_player_body
from coc_runner.api.dnd.seats import join_dnd_table
from coc_runner.api.local_web_trust import session_role_from_request, set_session_role_cookie
from coc_runner.api.multipart_file_upload import ParsedMultipartFileUpload, read_single_multipart_file
from coc_runner.api.web_app_layout import render_message_page, render_web_app_shell
from coc_runner.api.web_auto_table import AI_KEEPER, chosen_tempers
from coc_runner.api.web_forms import read_form_payload
from coc_runner.api.web_join import leave_seat, render_access_page, rotate_join_code, show_join_page
from coc_runner.api.web_live_table import wait_for_change
from coc_runner.api.web_navigation import render_table_sidebar, seen_by_keeper
from coc_runner.api.web_problems import explain_in_words
from coc_runner.api.web_reading_room import render_reading_choice
from coc_runner.api.xlsx_file_upload import read_xlsx_file_upload
from coc_runner.application.auto_table_runner import MOST_ROUNDS
from coc_runner.application.character_sheet_upload import validate_character_sheet_upload
from coc_runner.application.dnd_auto import all_ai
from coc_runner.application.dnd_auto_runner import DndTableRunner
from coc_runner.application.dnd_help import answer_for, kept_help, think_of_ideas
from coc_runner.application.local_llm_service import LocalTurnDraftUnavailable
from coc_runner.dnd.adventures import MOST_BYTES, as_file, built_in, from_file
from coc_runner.dnd.card_file import hero_from_card
from coc_runner.dnd.cards import renewed
from coc_runner.dnd.models import MAX_HEROES, Adventure, Entry, Hero, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import NoTable, Refusal
from coc_runner.dnd.service import DndService, StoredTableUnreadable
from coc_runner.dnd.view import view_for
from coc_runner.player_entrance_note import invite_url_for
from coc_runner.table_address import DND_PREFIX, seat_path, table_path

router = APIRouter(prefix="/app/dnd", include_in_schema=False)
# Steps that say what happened by themselves: no result card on top of the page.
_NO_CARD = frozenset({"next", "end-turn", "fight-start", "fight-rest", "fight-end", "foe-add", "scene-foes", "foe-show", "foe-remove", "condition",
                      "start", "make", "ready", "step", "map", "ground", "shop"})
MOST_SHOWN = 9


def _service(request: Request) -> DndService:
    return request.app.state.dnd


def _runner(request: Request) -> DndTableRunner | None:
    """Only on the host's computer; the players' doorway has none."""
    return getattr(request.app.state, "dnd_auto", None)


def _missing() -> HTMLResponse:
    return render_message_page("找不到这张桌子，它可能已经删掉了。", status_code=404)


def _shell(title: str, sidebar: str, body: str, **more: object) -> HTMLResponse:
    return render_web_app_shell(title=title, sidebar_html=sidebar, body_html=body, **more)  # type: ignore[arg-type]


def _problem(text: str) -> str:
    return f'<section class="detail-error" role="alert"><p>{e(text)}</p></section>' if text else ""


# ---------------------------------------------------------------- opening a table
def _own_table(request: Request, table_id: str | None) -> Table | None:
    """Another table to build on. Only its own DM may do that."""
    if not table_id or session_role_from_request(request, request.app.state.session_role_access, table_id) != "keeper":
        return None
    try:
        return _service(request).table(table_id)
    except (NoTable, StoredTableUnreadable):
        return None


def new_table_page(request: Request, form: Form, *, problem: str = "") -> HTMLResponse:
    room = request.app.state.reading_room
    body = render_new_table(built_in(), again=_own_table(request, form.get("again")), after=_own_table(request, form.get("after")), form=form,
                            problem=problem, request_id=uuid4().hex,
                            reading=render_reading_choice(room.job, ready=room.model().enabled, dnd=True))
    return _shell("开新团", render_table_sidebar(active_section="setup"), body, status_code=422 if problem else 200)


@router.get("/new", response_class=HTMLResponse)
def new_table(request: Request, again: str = "", after: str = "") -> HTMLResponse:
    return new_table_page(request, {"again": again, "after": after})


@router.post("/new", response_class=HTMLResponse)
async def open_table(request: Request) -> Response:
    form = await read_form_payload(request)
    try:
        table = await run_in_threadpool(_open, request, form)
    except Refusal as exc:
        return new_table_page(request, form, problem=str(exc))
    return _to_new_table(request, table)


@router.post("/new/file", response_class=HTMLResponse)
async def open_table_from_file(request: Request) -> Response:
    try:
        upload = await _read_file(request, "剧本文件", MOST_BYTES, frozenset({"application/json", "application/octet-stream", "text/plain"}))
        form = {**upload.fields, "dm_name": "主持人"}
        players = [one.strip() for one in form.get("players", "").replace("，", "、").replace(",", "、").split("、") if one.strip()]
        form |= {f"player_{place}": name[:40] for place, name in enumerate(players[:MAX_HEROES], start=1)}
        table = await run_in_threadpool(_open, request, form, from_file(upload.content))
    except ValueError as exc:
        return new_table_page(request, {}, problem=explain_in_words(exc))
    return _to_new_table(request, table)


async def _read_file(request: Request, label: str, limit: int, types: frozenset[str]) -> ParsedMultipartFileUpload:
    return await read_single_multipart_file(request, field_name="file", max_file_bytes=limit, allowed_content_types=types, error_code_prefix="dnd_file",
                                            error_scope="dnd_file", file_label=label)


def _to_new_table(request: Request, table: Table) -> Response:
    return set_session_role_cookie(RedirectResponse(table_path(table.table_id), status_code=303), access=request.app.state.session_role_access,
                                   request=request, session_id=table.table_id, role="keeper", secure=request.url.scheme == "https")


def _open(request: Request, form: Form, adventure: Adventure | None = None) -> Table:
    service, after = _service(request), _own_table(request, form.get("after"))
    stories = {one.adventure_id: one for one in built_in()}
    if again := _own_table(request, form.get("again")):
        stories["again"] = again.adventure
    adventure = adventure or stories.get(form.get("adventure", ""))
    if adventure is None:
        raise Refusal("先选一个剧本。")
    key = form.get("request_id", "")
    going_on: Sequence[Hero] = [renewed(hero) for hero in after.heroes if hero.made and hero.fate != "dead"] if after else ()
    if after and not going_on:
        raise Refusal("上一场没有人能接着走了，重新开一桌吧。")
    players = [name for place in range(1, MAX_HEROES + 1) if (name := line(form, f"player_{place}", f"玩家 {place}", limit=40))]
    if not players and not going_on:
        raise Refusal("至少写一位玩家的名字。")
    return service.create(
        adventure=adventure, title=line(form, "title", "团名", limit=40), players=players, dm_name=line(form, "dm_name", "怎么称呼你", limit=40),
        edition=one_of(form, "edition", "用哪一版规则", dict(EDITIONS), after.edition if after else "2014"), level=number(form, "level", "几级开始", 1, 20, adventure.start_level),
        ready=form.get("heroes") == "ready", bring=going_on, came_from=after.table_id if after else "",
        table_id=f"{DND_PREFIX}{sha256(key.encode()).hexdigest()[:32]}" if len(key) >= 32 else "",
    )


# ---------------------------------------------------------------- the DM's side
def _desk(request: Request, table: Table, *, problem: str = "", rolled: Sequence[str] = ()) -> HTMLResponse:
    llm, runner = get_local_llm_service(request), _runner(request)
    if runner:
        runner.visited(table)
    switch = render_auto(table, desk_forms(table.table_id, table.version), runner, ready=llm.enabled)
    if table.status == "lobby":
        access = request.app.state.session_role_access
        codes = {hero.hero_id: access.code_for(table.table_id, hero.hero_id) for hero in table.heroes}
        body = render_dm_lobby(table, codes, switch=switch)
    else:
        body = (switch if table.auto else "") + render_desk_body(table, undo=_service(request).last_step(table), rolled=rolled, found=kept_help(table, llm) if llm.enabled else None) + ("" if table.auto else switch)
    return _shell(table.title, dm_sidebar(table, "desk"), _problem(problem) + body, live=live_with_ai(desk_live(table), table, runner), status_code=409 if problem else 200)


@router.get("/{table_id}", response_class=HTMLResponse)
def desk(table_id: str, request: Request, rolled: str = "") -> HTMLResponse:
    try:
        table = _service(request).table(table_id)
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _unreadable(request, table_id)
    return _desk(request, table, rolled=_shown(rolled))


def _shown(rolled: str) -> list[str]:
    return rolled.split(",")[:MOST_SHOWN] if rolled else []


def _unreadable(request: Request, table_id: str, *, problem: str = "") -> HTMLResponse:
    service = _service(request)
    forms = desk_forms(table_id, service.tables.version_of(table_id) or 0)
    return _shell("存档现在读不出来", render_table_sidebar(active_section=""), _problem(problem) + render_unreadable_body(forms, service.tables.steps(table_id, 40)),
                  status_code=409)


@router.get("/{table_id}/changes")
@router.get("/{table_id}/player/{hero_id}/changes")
async def changes(table_id: str, request: Request, since: int = Query(default=0, ge=0), wait: float = Query(default=0, ge=0, le=20)) -> JSONResponse:
    return await wait_for_change(request, partial(_service(request).tables.version_of, table_id), since, wait)


@router.get("/{table_id}/auto-changes")
@router.get("/{table_id}/player/{hero_id}/auto-changes")
async def auto_changes(table_id: str, request: Request, since: int = Query(default=0, ge=0), wait: float = Query(default=0, ge=0, le=20)) -> JSONResponse:
    runner = _runner(request)
    return await wait_for_change(request, partial(runner.page_version if runner else _service(request).tables.version_of, table_id), since, wait)


@router.post("/{table_id}/do/{what}", response_class=HTMLResponse)
async def desk_action(table_id: str, what: str, request: Request) -> Response:
    form = await read_form_payload(request)
    return await run_in_threadpool(_desk_action, request, table_id, what, form)


def _desk_action(request: Request, table_id: str, what: str, form: Form) -> Response:
    service = _service(request)
    try:
        if what in {"undo", "go-back"}:
            if what == "undo":
                service.undo(table_id, expected=number(form, "expected_version", "版本", 0, 10**9))
            else:
                service.go_back(table_id, number(form, "to", "哪一步", 1, 10**9))
            return RedirectResponse(table_path(table_id), status_code=303)
        if what == "delete":
            service.tables.delete(table_id)
            return RedirectResponse("/app/sessions", status_code=303)
        if what in {"think", "speak-for"}:
            return _ask_the_model(request, table_id, what, form)
        if what in {"sit", "run"}:
            return _seat_the_ai(request, table_id, what, form)
        action = DESK_ACTIONS.get(what)
        if action is None:
            return _missing()
        done = service.change(table_id, lambda play: action.run(play, form), label=action.label, once=_once(what, form))
    except Refusal as exc:
        return _refused(request, table_id, str(exc), partial(_desk, request))
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _unreadable(request, table_id)
    if done.table.status == "lobby" and action.then == "adventure":
        return RedirectResponse(table_path(table_id, "adventure"), status_code=303)
    if what == "start" and (alone := the_only_player(done.table)):
        return RedirectResponse(seat_path(table_id, alone), status_code=303)
    shown = [one.entry_id for one in done.news]
    return RedirectResponse(table_path(table_id) + _with_result(what, done.news, shown) + (f"#{action.then}" if action.then else ""), status_code=303)


def _seat_the_ai(request: Request, table_id: str, what: str, form: Form) -> Response:
    """Who the local AI sits in for, and how far it may go."""
    table, runner, llm = _service(request).table(table_id), _runner(request), get_local_llm_service(request)
    if runner is None:
        return _missing()
    if what == "sit":
        chosen = chosen_tempers(form)
        given = {hero.hero_id: chosen[number] for number, hero in enumerate(table.heroes, start=1) if number in chosen}
        runner.forget(table_id)
        runner.table.seat(table_id, dm=form.get(AI_KEEPER) == "yes", seats=list(given), tempers=given)
    elif table.auto is None:
        raise Refusal("还没有让 AI 上桌。")
    elif form.get("run") == "stop":
        runner.stop(table_id)
    elif not llm.enabled:
        raise Refusal("本地 AI 没有打开，请先到「本地 AI」里选一个模型。")
    else:
        runner.start(table_id, rounds={"1": 1, "5": 5}.get(form.get("run", ""), MOST_ROUNDS) if all_ai(table) else None)
    return RedirectResponse(f"{table_path(table_id)}#{AUTO}", status_code=303)


def _ask_the_model(request: Request, table_id: str, what: str, form: Form) -> Response:
    """The model reads the table and leaves a draft for the DM. The table itself stays as it is."""
    table, llm = _service(request).table(table_id), get_local_llm_service(request)
    try:
        if what == "think":
            think_of_ideas(table, llm)
        else:
            answer_for(table, llm, person=form.get("person", ""), deed_id=form.get("deed", ""), asked=form.get("asked", "")[:600])
    except LocalTurnDraftUnavailable as exc:
        raise Refusal(str(exc)) from exc
    return RedirectResponse(f"{table_path(table_id)}#{HELP}", status_code=303)


def _once(what: str, form: Form) -> str:
    """The same press twice is one press. Something else typed into the same form is a new one."""
    key = form.get("request_id", "")
    return f"{key[:60]}:{sha256(repr((what, sorted(form.items()))).encode()).hexdigest()[:12]}" if key else ""


def _with_result(what: str, news: Sequence[Entry], shown: Sequence[str]) -> str:
    worth = what not in _NO_CARD and any(one.kind in {"roll", "fight"} for one in news)
    return f"?rolled={','.join(shown[:MOST_SHOWN])}" if worth and shown else ""


def _refused(request: Request, table_id: str, why: str, draw: Callable[..., HTMLResponse]) -> Response:
    """The page as it is now, with the reason on top. The browser keeps what was typed."""
    try:
        return draw(_service(request).table(table_id), problem=why)
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _unreadable(request, table_id, problem=why)


@router.post("/{table_id}/import-card", response_class=HTMLResponse)
async def import_card(table_id: str, request: Request) -> Response:
    try:
        upload = await read_xlsx_file_upload(request, field_name="file")
    except ValueError as exc:
        return _refused(request, table_id, explain_in_words(exc), partial(_desk, request))
    return await run_in_threadpool(_import_card, request, table_id, upload)


def _import_card(request: Request, table_id: str, upload: ParsedMultipartFileUpload) -> Response:
    hero_id = upload.fields.get("hero", "")

    def seat_it(play: Play) -> None:
        if play.table.status != "lobby":
            raise Refusal("开场以后不能整张换卡了，请在人物卡上改。")
        old = play.hero(hero_id)
        play.seat_card(hero_id, hero_from_card(upload.content, hero_id=hero_id, player=old.player, edition=play.table.edition))

    try:
        if not upload.filename.lower().endswith((".xlsx", ".xlsm")):
            raise Refusal("只能读 .xlsx 的人物卡。")
        validate_character_sheet_upload(filename=f"{upload.filename[:-5]}.xlsx", content=upload.content)
        _service(request).change(table_id, seat_it, label="导入了一张人物卡")
    except ValueError as exc:
        return _refused(request, table_id, explain_in_words(exc), partial(_desk, request))
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _unreadable(request, table_id)
    return RedirectResponse(f"{seat_path(table_id, hero_id)}#card", status_code=303)


@router.get("/{table_id}/steps", response_class=HTMLResponse)
def steps(table_id: str, request: Request) -> HTMLResponse:
    service = _service(request)
    try:
        table = service.table(table_id)
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _unreadable(request, table_id)
    return _shell("每一步", dm_sidebar(table, "steps"), render_steps_body(table, service.tables.steps(table_id, 120)))


@router.get("/{table_id}/adventure", response_class=HTMLResponse)
def adventure(table_id: str, request: Request) -> Response:
    try:
        table = _service(request).table(table_id)
    except (NoTable, StoredTableUnreadable):
        return RedirectResponse(table_path(table_id), status_code=303)
    if table.status != "lobby":
        return RedirectResponse(f"{table_path(table_id)}#adventure", status_code=303)
    body = (f'<section class="page-head"><h1>剧本</h1><p>{e(table.adventure.title)}</p><div class="toolbar">'
            f'<a class="button-link ghost" href="{e(table_path(table_id))}">← 回到准备开场</a></div></section>'
            + render_adventure_tab(table, desk_forms(table_id, table.version)))
    return _shell("剧本", dm_sidebar(table, "adventure"), body, live=desk_live(table))


@router.get("/{table_id}/adventure.json")
def adventure_file(table_id: str, request: Request) -> Response:
    try:
        table = _service(request).table(table_id)
    except (NoTable, StoredTableUnreadable):
        return _missing()
    return Response(as_file(table.adventure), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="dnd-adventure.json"', "Cache-Control": "no-store"})


@router.get("/{table_id}/access", response_class=HTMLResponse)
def access_page(table_id: str, request: Request, access_updated: str = "") -> HTMLResponse:
    access = request.app.state.session_role_access
    try:
        table = _service(request).table(table_id)
        people = [("keeper", table.dm_name), *((hero.hero_id, hero.player or hero.name) for hero in table.heroes)]
        sidebar = dm_sidebar(table, "access")
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        people = [("keeper", "主持人"), *((role, f"玩家 {place}") for place, role in enumerate(_service(request).roles(table_id), start=1))]
        sidebar = render_table_sidebar(active_section="")
    return render_access_page(table_id, [(role, name, access.code_for(table_id, role)) for role, name in people], sidebar_html=sidebar,
                              notice="换好了，旧的加入码已经失效。" if access_updated == "1" else "")


@router.get("/{table_id}/access/entrance")
def entrance(table_id: str, request: Request) -> dict[str, str]:
    return {"invite_url": invite_url_for(getattr(request.app.state, "launcher_folder", None), table_id)}


@router.post("/{table_id}/access/rotate", response_class=HTMLResponse)
async def rotate(table_id: str, request: Request) -> Response:
    try:
        roles = _service(request).roles(table_id)
    except NoTable:
        return _missing()
    return await rotate_join_code(request, table_id, roles)


@router.get("/{table_id}/recap", response_class=HTMLResponse)
def recap(table_id: str, request: Request) -> HTMLResponse:
    try:
        table = _service(request).table(table_id)
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _unreadable(request, table_id)
    return _shell("回顾", dm_sidebar(table, "recap"), render_recap(table, back=("← 回到主持台", table_path(table_id))))


# ---------------------------------------------------------------- the players' side
def _seat(request: Request, hero_id: str, table: Table, *, problem: str = "", rolled: Sequence[str] = ()) -> HTMLResponse:
    view = view_for(table, hero_id)
    guest = getattr(request.state, "investigator_guest", False)
    sidebar = dm_sidebar(table, hero_id) if seen_by_keeper.get() and not guest else player_sidebar(view, "seat", guest=guest)
    runner = None if guest else _runner(request)
    if runner:
        runner.visited(table)
    return _shell(view.me.name, sidebar, _problem(problem) + render_player_auto(table, hero_id, runner) + render_player_body(view, rolled=rolled),
                  live=live_with_ai(player_live(view), table, runner, hero_id), status_code=409 if problem else 200)


def _closed_for_players() -> HTMLResponse:
    return render_message_page("这张桌子的存档现在读不出来。请告诉主持人，在主持台上可以回到前一步。", status_code=409)


@router.get("/{table_id}/player/{hero_id}", response_class=HTMLResponse)
def seat(table_id: str, hero_id: str, request: Request, rolled: str = "") -> HTMLResponse:
    try:
        return _seat(request, hero_id, _service(request).table(table_id), rolled=_shown(rolled))
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _closed_for_players()


@router.post("/{table_id}/player/{hero_id}/do/{what}", response_class=HTMLResponse)
async def seat_action(table_id: str, hero_id: str, what: str, request: Request) -> Response:
    form = await read_form_payload(request)
    return await run_in_threadpool(_seat_action, request, table_id, hero_id, what, form)


def _seat_action(request: Request, table_id: str, hero_id: str, what: str, form: Form) -> Response:
    action = PLAYER_ACTIONS.get(what)
    if action is None:
        return _missing()
    try:
        done = _service(request).change(table_id, lambda play: action.run(play, hero_id, form), label=action.label, once=_once(what, form))
    except Refusal as exc:
        return _refused(request, table_id, str(exc), partial(_seat, request, hero_id))
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _closed_for_players()
    # Only what this player may read: the address must not count or name anything else.
    news = [one for one in done.news if one.only is None or hero_id in one.only]
    result = _with_result(what, news, [one.entry_id for one in news])
    return RedirectResponse(f"{seat_path(table_id, hero_id)}{result}#{action.then}", status_code=303)


@router.get("/{table_id}/player/{hero_id}/recap", response_class=HTMLResponse)
def seat_recap(table_id: str, hero_id: str, request: Request) -> HTMLResponse:
    try:
        table = _service(request).table(table_id)
        view = view_for(table, hero_id)
    except NoTable:
        return _missing()
    except StoredTableUnreadable:
        return _closed_for_players()
    guest = getattr(request.state, "investigator_guest", False)
    sidebar = dm_sidebar(table, hero_id) if seen_by_keeper.get() and not guest else player_sidebar(view, "recap", guest=guest)
    return _shell("回顾", sidebar, render_recap(table, for_player=hero_id, back=("← 回到我的页面", seat_path(table_id, hero_id))))


# ---------------------------------------------------------------- seats
@router.get("/{table_id}/join", response_class=HTMLResponse)
def join(table_id: str, request: Request, left: str = "") -> HTMLResponse:
    return show_join_page(request, table_id, left=left == "1")


@router.post("/{table_id}/join", response_class=HTMLResponse)
async def take_seat(table_id: str, request: Request) -> Response:
    if not request.app.state.session_role_access.is_protected(table_id):
        return render_message_page("这个加入码用不了，请向主持人要一份新的。", status_code=404)
    form = await read_form_payload(request)
    if form.get("intent") == "logout":
        return leave_seat(request, table_id, form)
    return await run_in_threadpool(join_dnd_table, table_id, request, form.get("code", "")[:129].strip())
