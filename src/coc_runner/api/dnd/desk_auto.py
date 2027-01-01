"""Letting the local AI run a D&D table or fill a seat: the switch, what it is doing, and what the players are told."""

from __future__ import annotations

from html import escape

from coc_runner.api.dnd.parts import Forms, e
from coc_runner.api.web_app_layout import LiveTable
from coc_runner.api.web_auto_table import AI_KEEPER, KEEPER_LINE, TURN_ON, run_buttons, seat_choice, tick_line
from coc_runner.application.auto_table import Kind
from coc_runner.application.auto_table_words import tempers
from coc_runner.application.dnd_auto import all_ai, next_step
from coc_runner.application.dnd_auto_runner import DndTableRunner
from coc_runner.dnd.models import Table
from coc_runner.domain.auto_seats import ANY_TEMPER
from coc_runner.table_address import seat_path, table_path

ANCHOR = "dm-auto-table"


def _seats(table: Table, forms: Forms) -> str:
    auto = table.auto
    boxes = "".join(seat_choice(number, hero.name, auto.tempers.get(hero.hero_id, ANY_TEMPER) if auto and hero.hero_id in auto.seats else "")
                    for number, hero in enumerate(table.heroes, start=1))
    return forms("sit", f'{tick_line(AI_KEEPER, KEEPER_LINE, bool(auto and auto.dm))}<div class="auto-table-seats">{boxes}</div>'
                 '<p class="helper">AI 主持时，它写的话直接给玩家看，不经你审。命中、伤害、豁免和怪物怎么动都由程序照规则来，AI 只讲故事。'
                 "还没做人物卡的位置交给 AI，会发一张现成的。</p>", "就这样坐", look="secondary")


def render_auto(table: Table, forms: Forms, runner: DndTableRunner | None, *, ready: bool) -> str:
    if runner is None or table.status == "ended":
        return ""
    form, auto = _seats(table, forms), table.auto
    if auto is None:
        return f'<details class="surface" id="{ANCHOR}"><summary>让 AI 主持或补位（人不够的时候）</summary>{form if ready else f"<p>{TURN_ON}，再回来选谁由它来当。</p>"}</details>'
    names = [hero.name + (f"（{temper['label']}）" if (temper := tempers().get(auto.tempers.get(hero.hero_id, ""))) else "") for hero in table.heroes if hero.hero_id in auto.seats]
    who = "，".join([*(["AI 在主持"] if auto.dm else []), *([f'{"、".join(names)}由 AI 来玩'] if names else [])])
    status, alone, buttons = runner.status(table.table_id), all_ai(table), ""
    if table.status == "lobby":
        line = "开场以后就会动起来。"
    elif not ready:
        line = f"本地 AI 没有打开。{TURN_ON}。"
    else:
        line, buttons = escape(status.doing or ("点一下就开始。" if alone else "等着。")), forms("run", run_buttons(status, alone=alone), css="toolbar")
    people = [hero for hero in table.heroes if hero.hero_id not in auto.seats] if auto.dm else []
    pages = "".join(f' <a class="button-link ghost" href="{e(seat_path(table.table_id, hero.hero_id))}">{e(hero.name)}的页面</a>' for hero in people)
    return (f'<section id="{ANCHOR}" class="surface auto-table{" busy" if status.running else ""}{" warn" if status.trouble else ""}"><h2>{e(who)}</h2>'
            f'<p class="auto-table-line" role="status">{line}</p>{buttons}{f"<p>你也在玩的话，到自己的页面上去，这里会剧透。{pages}</p>" if pages else ""}'
            f"{_story(table) if alone else ''}<details><summary>换谁来</summary>{form}</details></section>")


def the_only_player(table: Table) -> str | None:
    """Alone with an AI at the head of the table: this person plays, and the desk would only give the story away."""
    people = [hero.hero_id for hero in table.heroes if table.auto and hero.hero_id not in table.auto.seats]
    return people[0] if table.auto and table.auto.dm and len(people) == 1 else None


def _story(table: Table) -> str:
    """With nobody but the AI at the table there is only one thing to look at: the story so far, newest at the bottom."""
    names = {hero.hero_id: hero.name for hero in table.heroes}
    told = [one for one in table.log if one.only is None and one.text and one.kind in {"say", "deed", "scene", "fight"}][-12:]
    lines = "".join(f"<p><b>{e(names[one.who])}</b>{e(one.text)}</p>" if one.kind == "deed" and one.who in names else f'<p class="keeper-said">{e(one.text)}</p>' for one in told)
    return f'<div class="auto-table-story"><div>{lines}</div></div>' if told else ""


def live_with_ai(live: LiveTable, table: Table, runner: DndTableRunner | None, hero_id: str = "") -> LiveTable:
    """A page also hears about the runner stopping, which changes nothing in the saved game."""
    if runner is None or not table.auto or (version := runner.page_version(table.table_id)) is None:
        return live
    where = seat_path(table.table_id, hero_id, "auto-changes") if hero_id else table_path(table.table_id, "auto-changes")
    return LiveTable(changes_href=where, version=table.version * 1000 + version % 1000, rejoin_href=live.rejoin_href, news=() if not hero_id and table.auto.dm else live.news)


def render_player_auto(table: Table, hero_id: str, runner: DndTableRunner | None) -> str:
    """One quiet line about who at the table is not a person, and what the AI is doing."""
    auto = table.auto
    if auto is None or table.status == "ended":
        return ""
    names = [hero.name for hero in table.heroes if hero.hero_id in auto.seats and hero.hero_id != hero_id]
    lines = [*(["这一桌由 AI 主持。"] if auto.dm else []), *([f'{"、".join(names)}由 AI 来玩。'] if names else []),
             *(["你的位置现在由 AI 来玩。想自己来，请主持人在主持台上改。"] if hero_id in auto.seats else [])]
    return f'<div class="auto-table-note"><p class="helper">{e("".join(lines))}{_going_on(table, hero_id, runner)}</p></div>'


def _going_on(table: Table, hero_id: str, runner: DndTableRunner | None) -> str:
    step = next_step(table)
    if not table.auto or not table.auto.dm or table.status != "playing" or step.kind == Kind.CLOSED:
        return ""
    if step.kind in {Kind.PLAYERS, Kind.KEEPER}:
        return "" if hero_id in step.actors else e(step.why)
    if runner is None:
        return "它正在想，稍等。等太久的话，请开桌的人看看主持台。"
    if not runner.model().enabled:
        return "本地 AI 没有打开，故事先停在这里。"
    status = runner.status(table.table_id)
    return e(status.doing) if status.doing and not status.waiting else "它正在想，稍等。"
