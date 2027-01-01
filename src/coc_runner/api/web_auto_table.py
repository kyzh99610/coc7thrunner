"""Letting the local AI sit down at the table: the switch on the desk, what it is doing, and what the players are told."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape

from coc_runner.api.web_app_layout import LiveTable
from coc_runner.api.web_investigator_page import render_player_note
from coc_runner.api.web_keeper_page import render_keeper_tool
from coc_runner.api.web_navigation import session_path
from coc_runner.api.web_table_talk import render_rethink
from coc_runner.application import auto_table_words as words
from coc_runner.application.auto_table import Kind, can_rethink, next_step, undecided_failures
from coc_runner.application.auto_table_runner import AutoTableRunner, Status, all_ai
from coc_runner.domain import auto_table
from coc_runner.domain.auto_seats import ANY_TEMPER, TEMPERS
from coc_runner.domain.models import SessionState, SessionStatus

ANCHOR = "keeper-auto-table"
AI_KEEPER, AI_SEAT = "ai_keeper", "ai_seat"
KEEPER_LINE = "主持人由本地 AI 来当"
TURN_ON = '<a href="/app/local-ai">先打开本地 AI</a>'


def tick_line(name: str, label: str, chosen: bool) -> str:
    return (f'<label class="checkbox-line"><input type="checkbox" name="{name}" value="yes"'
            f'{" checked" if chosen else ""} /><span>{escape(label)}</span></label>')


def seat_choice(number: int, who: str, chosen: str) -> str:
    """Who plays one seat: a person, or the AI with a temper of its own."""
    offered = {"": "真人来玩", ANY_TEMPER: "AI 来玩，性格随它", **{key: f"AI 来玩，{temper['label']}" for key, temper in words.tempers().items()}}
    options = "".join(f'<option value="{key}"{" selected" if key == chosen else ""}>{escape(label)}</option>' for key, label in offered.items())
    return f'<label class="ai-seat"><span>{escape(who)}</span><select name="{AI_SEAT}_{number}">{options}</select></label>'


def chosen_tempers(form: Mapping[str, str]) -> dict[int, str]:
    """The seats the form gives to the AI, by number, each with the temper asked for."""
    return {number: wanted if wanted in TEMPERS else ANY_TEMPER for number in range(1, 7) if (wanted := form.get(f"{AI_SEAT}_{number}") or "")}


def render_setup_choice(*, ready: bool, keeper: bool, seats: Mapping[int, str]) -> str:
    """The same switch before the table exists. Seats go by their number; empty ones are ignored."""
    if not ready:
        return f'<p class="helper">人不够，或者想自己当玩家？{TURN_ON}，就能让它来主持、替人补位。</p>'
    boxes = "".join(seat_choice(number, f"第 {number} 位", seats.get(number, "")) for number in range(1, 5))
    return (f'<details id="setup-auto-table"{" open" if keeper or seats else ""}><summary>让本地 AI 主持或补位</summary>'
            f'{tick_line(AI_KEEPER, KEEPER_LINE, keeper)}<div class="auto-table-seats">{boxes}</div>'
            '<p class="helper">不改就全由真人来。开局以后随时能换。</p></details>')


def _seats_form(session: SessionState, operator_id: str) -> str:
    table = session.auto_table
    boxes = "".join(seat_choice(number, person.display_name, table.tempers.get(person.actor_id, ANY_TEMPER) if table and person.actor_id in table.seats else "")
                    for number, person in enumerate(session.participants, start=1))
    return f'''<form class="form-stack" method="post" action="{session_path(session.session_id, "keeper", "auto-table")}">
      <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}">
      <input type="hidden" name="expected_state_version" value="{session.state_version}">
      {tick_line(AI_KEEPER, KEEPER_LINE, bool(table and table.keeper))}<div class="auto-table-seats">{boxes}</div>
      <p class="helper">AI 主持时，它写的话直接给玩家看，不经你审。骰子、线索和结局照规则和剧本来。打斗、追逐、重伤和发疯它不碰，会停下来等你。</p>
      <button class="button-button secondary" type="submit">就这样坐</button></form>'''


def the_only_player(session: SessionState) -> str | None:
    """Alone with the AI Keeper: this person plays, so the Keeper's desk would only give the story away."""
    people = [person.actor_id for person in session.participants if session.auto_table and person.actor_id not in session.auto_table.seats]
    return people[0] if session.auto_table and session.auto_table.keeper and len(people) == 1 else None


def run_buttons(status: Status, *, alone: bool) -> str:
    """``alone``: nobody but the AI plays, so somebody has to say how far it should go."""
    def button(what: str, label: str, tone: str = "") -> str:
        return f'<button class="button-button{tone}" type="submit" name="run" value="{what}">{label}</button>'

    if status.running:
        shown = button("stop", "停一下", " secondary")
    elif alone:
        shown = button("1", "走一轮") + button("5", "连走五轮", " secondary") + button("end", "一直走到结局", " ghost")
    else:
        shown = button("go", "继续")
    return shown


def _buttons(session: SessionState, status: Status) -> str:
    return (f'<form class="toolbar" method="post" action="{session_path(session.session_id, "keeper", "auto-table", "run")}">'
            f"{run_buttons(status, alone=all_ai(session))}</form>")


def _story(session: SessionState) -> str:
    """With nobody but the AI at the table there is only one thing to look at: the story so far, newest at the bottom."""
    names = {person.actor_id: person.display_name for person in session.participants}
    told = [event for event in session.timeline if event.visibility_scope == "public" and event.actor_type != "system"
            and event.structured_payload.get("type") not in words.BUSINESS][-9:]
    if not told:
        return ""
    lines = "".join(
        f'<p><b>{escape(names[event.actor_id])}</b>{escape(event.text)}</p>' if event.actor_id in names
        else f'<p class="keeper-said">{escape(event.text)}</p>' for event in told)
    return f'<div class="auto-table-story"><div>{lines}</div></div>'


def render_auto_table(session: SessionState, runner: AutoTableRunner | None, *, ready: bool) -> tuple[str, str]:
    """The panel that shows while the AI is seated, and the drawer for changing who sits where."""
    if runner is None or session.status == SessionStatus.COMPLETED:
        return "", ""
    form = _seats_form(session, session.keeper_id)
    if not (table := session.auto_table):
        body = form if ready else f"<p>{TURN_ON}，再回来选谁由它来当。</p>"
        return "", render_keeper_tool("让 AI 主持或补位", body, hint="人不够的时候", anchor=ANCHOR)
    names = [person.display_name + (f"（{temper['label']}）" if (temper := words.tempers().get(table.tempers.get(person.actor_id, ""))) else "")
             for person in session.participants if person.actor_id in table.seats]
    who = "，".join([*(["AI 在主持"] if table.keeper else []), *([f'{"、".join(names)}由 AI 来玩'] if names else [])])
    drawer = f'<details><summary>换谁来</summary>{form}</details>'
    status = runner.status(session.session_id)
    if session.status != SessionStatus.ACTIVE:
        line, buttons = ("开场以后就会动起来。" if session.status == SessionStatus.PLANNED else "暂停着，AI 也在等。"), ""
    elif not ready:
        line, buttons = f"本地 AI 没有打开。{TURN_ON}。", ""
    else:
        line = escape(status.doing or ("点一下就开始。" if all_ai(session) else "等着。"))
        buttons = _buttons(session, status)
    if table.keeper and auto_table.needs_two_groups(session):
        line += "<br>这个剧本的好结局要大家分头行动。AI 主持不会分组，想走到那里还是由真人来主持。"
    busy = " busy" if status.running else ""
    return (f'<section id="{ANCHOR}" class="surface auto-table{busy}{" warn" if status.trouble else ""}">'
            f'<h2>{escape(who)}</h2><p class="auto-table-line" role="status">{line}</p>{buttons}{_story(session) if all_ai(session) else ""}{drawer}</section>'), ""


def live_with_ai(table: LiveTable, runner: AutoTableRunner | None, session: SessionState, viewer_id: str | None = None) -> LiveTable:
    """While the AI is seated a page also hears about the runner stopping, which changes nothing in the saved game."""
    if runner is None or not session.auto_table or (version := runner.page_version(session.session_id)) is None:
        return table
    tick = version - version // 1000 * 1000
    where = ("keeper",) if viewer_id is None else ("investigator", viewer_id)
    return LiveTable(changes_href=session_path(session.session_id, *where, "auto-table", "changes"),
                     version=session.state_version * 1000 + tick, rejoin_href=table.rejoin_href,
                     news=() if viewer_id is None and session.auto_table.keeper else table.news)  # Who has done what is the AI Keeper's business now.


def _going_on(session: SessionState, viewer_id: str, runner: AutoTableRunner | None, *, ready: bool) -> str:
    """What the AI Keeper is doing, for a player who should not have to open the Keeper's desk to find out."""
    step = next_step(session)
    if session.status != SessionStatus.ACTIVE or step.kind == Kind.CLOSED:
        return ""
    if step.kind == Kind.KEEPER:
        return "有件事要真人主持来处理，AI 先停下了。请开桌的人看看主持台。"
    if step.kind == Kind.PLAYERS:
        return "" if viewer_id in step.actors else escape(step.why)
    if runner is None:
        return "它正在想，稍等。等太久的话，请开桌的人看看主持台。"
    if not ready:
        return "本地 AI 没有打开，故事先停在这里。"
    status = runner.status(session.session_id)
    if status.running or not status.doing:
        return "它正在想，稍等。" if status.waiting or not status.doing else escape(status.doing)
    return (f'{escape(status.doing)}</p><form class="toolbar" method="post" '
            f'action="{session_path(session.session_id, "investigator", viewer_id, "auto-table", "go")}">'
            '<button class="button-button" type="submit">继续</button></form><p class="helper">')


def render_player_auto_table(session: SessionState, viewer_id: str, runner: AutoTableRunner | None) -> tuple[str, str, str]:
    """A choice this player has to make, a way out of a roll, and one quiet line about who at the table is not a person."""
    table = session.auto_table
    if table is None or session.status == SessionStatus.COMPLETED:
        return "", "", ""
    names = [person.display_name for person in session.participants if person.actor_id in table.seats and person.actor_id != viewer_id]
    lines = [*(["这一桌由 AI 主持。"] if table.keeper else []), *([f'{"、".join(names)}由 AI 来玩。'] if names else []),
             *(["你的位置现在由 AI 来玩。想自己来，请主持人在主持台上改。"] if viewer_id in table.seats else [])]
    now = _going_on(session, viewer_id, runner, ready=runner is None or runner.model().enabled) if table.keeper else ""
    note = f'<div class="auto-table-note"><p class="helper">{escape("".join(lines))}{now}</p></div>'.replace('<p class="helper"></p>', "")
    choice = ""
    if table.keeper and viewer_id not in table.seats and undecided_failures(session, [viewer_id]):
        choice = render_player_note("investigator-leave-it", "这次没掷过", (
            "可以花幸运补上，或者孤注一掷再来一次（在「检定」里）。不想试了，就让故事往下走。"),
            f'<form method="post" action="{session_path(session.session_id, "investigator", viewer_id, "leave-it")}">'
            '<button class="button-button" type="submit">认了，继续</button></form>')
    way_out = render_rethink(session.session_id, viewer_id) if table.keeper and viewer_id not in table.seats and can_rethink(session, viewer_id) else ""
    return choice, way_out, note
