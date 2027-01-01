"""Opening a table, inviting people, and the pages around a game: join, recap, the shelf of tables."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from coc_runner.api.dnd.parts import card, desk_forms, e, lines, pick, record_line, tag
from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_navigation import nav_group, nav_link, render_table_sidebar
from coc_runner.api.web_session_lobby import render_invites
from coc_runner.dnd.models import MAX_HEROES, Adventure, Table
from coc_runner.dnd.rules import CREDITS
from coc_runner.dnd.service import TableSummary
from coc_runner.dnd.view import PlayerView, said
from coc_runner.table_address import seat_path, table_path

EDITIONS = (("2014", "5e（2014 版）"), ("2024", "5e（2024 版）"))
STATUS = {"lobby": ("准备开场", "warn"), "playing": ("进行中", "success"), "ended": ("已结束", "")}


def game_switch(current: str) -> str:
    """Which game to open a table for. The first choice on both setup pages."""
    games = (("coc", "/app/setup", "克苏鲁的呼唤", "第七版。调查、恐惧和理智。"), ("dnd", "/app/dnd/new", "龙与地下城", "5e。冒险、战斗和升级。"))
    return '<nav class="home-actions" aria-label="玩哪一种">' + "".join(
        f'<a class="home-action{" primary" if key == current else ""}" data-game="{key}" href="{href}"{" aria-current=page" if key == current else ""}><strong>{name}</strong><span>{about}</span></a>'
        for key, href, name, about in games) + "</nav>"


def render_new_table(
    adventures: Sequence[Adventure], *, again: Table | None = None, after: Table | None = None, form: Mapping[str, str], problem: str = "",
    request_id: str = "", reading: str = "",
) -> str:
    """``again``: play the adventure of that table once more. ``after``: its heroes go on to the next adventure."""
    played = after.adventure.adventure_id if after else ""
    chosen = form.get("adventure") or ("again" if again else next(one.adventure_id for one in adventures if one.adventure_id != played))
    cards = "".join(
        f'<label class="scenario-choice"><input type="radio" name="adventure" value="{e(one.adventure_id)}"{" checked" if one.adventure_id == chosen else ""} />'
        f'<strong>{e(one.title)}</strong><span class="pill-row">{"".join(tag(text) for text in (one.levels, one.length) if text)}</span><span class="helper">{e(one.hook) or "只有一个空场景，边玩边写也行。"}</span></label>'
        for one in adventures)
    if again:
        cards = (f'<label class="scenario-choice"><input type="radio" name="adventure" value="again"{" checked" if chosen == "again" else ""} />'
                 f'<strong>{e(again.adventure.title)}</strong><span class="helper">“{e(again.title)}”那张桌子上改过的剧本，从头开始。</span></label>'
                 f'<input type="hidden" name="again" value="{e(again.table_id)}" />') + cards
    if after:
        who = "、".join(hero.name for hero in after.heroes if hero.made and hero.fate != "dead")
        seats = f'<p>接着玩的人：<b>{e(who)}</b>。等级、东西和钱都带着，生命和法术位会恢复满。</p><input type="hidden" name="after" value="{e(after.table_id)}" />'
    else:
        seats = ('<div class="field-grid">' + "".join(
            f'<label>玩家 {place}<input name="player_{place}" maxlength="40" value="{e(form.get(f"player_{place}", ""))}" autocomplete="off"{" required" if place == 1 else ""} /></label>'
            for place in range(1, MAX_HEROES + 1)) + "</div>"
            + '<p class="helper">写几个人就开几个座位。以后还能再加。</p>'
            + '<div class="field-grid">' + pick("heroes", "人物", (("own", "每个人在自己的页面上做"), ("ready", "先用现成的人物，马上能玩")), form.get("heroes", "own"))
            + f'{_level(form.get("level", ""))}</div>')
    error = f'<section class="detail-error" role="alert"><p>{e(problem)}</p></section>' if problem else ""
    return f"""
      <section class="page-head"><h1>开新团</h1><p>先选玩哪一种。</p></section>{game_switch("dnd")}{error}
      <form method="post" action="/app/dnd/new" class="setup-form">
        <input type="hidden" name="request_id" value="{e(request_id)}" />
        <section class="surface setup-step"><h2>选一个剧本</h2><div class="scenario-grid">{cards}</div></section>
        <section class="surface setup-step"><h2>谁来玩</h2>{seats}</section>
        <section class="surface setup-step"><h2>桌子</h2><div class="field-grid">
          <label>团名（可以不写）<input name="title" maxlength="40" value="{e(form.get("title", ""))}" autocomplete="off" placeholder="不写就用剧本的名字" /></label>
          <label>怎么称呼你<input name="dm_name" maxlength="40" value="{e(form.get("dm_name") or "主持人")}" required autocomplete="off" /></label>
          {pick("edition", "用哪一版规则", EDITIONS, form.get("edition", "2014"))}</div></section>
        <div class="toolbar"><button class="button-button large" type="submit">开团</button></div>
      </form>{"" if after else _from_file(request_id) + reading}
      <details class="surface"><summary>规则出处</summary><p>规则里的数字来自《龙与地下城》的公开规则文档，文字是重新写的。</p>{"".join(f'<p class="helper" lang="en">{e(one)}</p>' for one in CREDITS)}</details>"""


def _level(value: str = "") -> str:
    return f'<label>几级开始<input type="number" inputmode="numeric" name="level" value="{e(value)}" min="1" max="20" placeholder="不写就按剧本" /></label>'


def _from_file(request_id: str) -> str:
    return f"""
      <details class="surface"><summary>从文件打开一个剧本</summary>
        <form method="post" action="/app/dnd/new/file" enctype="multipart/form-data" class="form-stack">
          <input type="hidden" name="request_id" value="{e(request_id)}f" />
          <label>剧本文件<input type="file" name="file" accept=".json,application/json" required /></label>
          <div class="field-grid"><label>玩家（几个人就用顿号隔开）<input name="players" maxlength="300" required autocomplete="off" /></label>
            {_level()}</div>
          <button class="button-button secondary" type="submit">用它开团</button></form>
        <p class="helper">在主持台的“剧本”里可以把剧本存成文件，带到别的电脑上玩。</p></details>"""


def render_dm_lobby(table: Table, codes: Mapping[str, str], *, switch: str = "") -> str:
    """``switch``: who the local AI sits in for. It comes first, because it changes who has to be invited and who reads the story."""
    forms = desk_forms(table.table_id, table.version)
    auto = table.auto
    seats = [(hero.hero_id, hero.name if hero.made else hero.player or hero.name, f"{hero.people} {hero.calling} {hero.level} 级" if hero.made else "还在做人物卡")
             for hero in table.heroes if not auto or hero.hero_id not in auto.seats]
    cards = "".join(
        f'<article class="list-card"><div class="list-head"><h3>{e(hero.name)}</h3>{tag("做好了", "success") if hero.made else tag("还没做好", "warn")}</div>'
        + (f"<p>{e(hero.people)} {e(hero.calling)} {hero.level} 级 · 生命 {hero.max_hp} · 护甲 {hero.ac}</p>{lines(hero.look)}" if hero.made else "<p>等玩家在自己的页面上做，你也可以代做。</p>")
        + f'<div class="toolbar"><a class="button-link ghost" href="{e(seat_path(table.table_id, hero.hero_id))}{"#card" if hero.made else ""}">{"看人物卡" if hero.made else "代做"}</a></div></article>'
        for hero in table.heroes)
    imported = ('<details class="action-extras"><summary>从 Excel 人物卡导入</summary>'
                f'<form method="post" action="{e(table_path(table.table_id, "import-card"))}" enctype="multipart/form-data" class="form-stack">'
                + pick("hero", "给谁", [(hero.hero_id, hero.player or hero.name) for hero in table.heroes])
                + '<label>人物卡文件<input type="file" name="file" accept=".xlsx,.xlsm" required /></label><button class="button-button secondary" type="submit">导入</button></form>'
                '<p class="helper">认得群里常见的“dnd5e人物卡模板”。导入后看一眼，缺的在人物卡里补上。</p></details>')
    ready = any(hero.made for hero in table.heroes)
    waiting = [hero.name for hero in table.heroes if not hero.made]
    note = f"还没做好人物卡的：{'、'.join(waiting)}。开场后他们也能接着做。" if waiting and ready else "" if ready else "至少要有一张做好的人物卡。"
    read = ("<p class=\"helper\">AI 来主持，剧本就不用看了，看了会剧透。</p>" if auto and auto.dm else
            f'<div class="toolbar"><a class="button-link secondary" href="{e(table_path(table.table_id, "adventure"))}">打开剧本</a></div>')
    start = forms("start", "", "开场", look="large", css="toolbar") if ready else ""
    return f"""
      <section class="page-head"><h1>{e(table.title)}</h1><p>{e(dict(EDITIONS)[table.edition])} · {len(table.heroes)} 位玩家</p></section>
      {switch}
      <ol class="lobby-steps">
        {f'<li class="surface" id="lobby-invite"><h2>请玩家入座</h2>{render_invites(table.table_id, seats, codes)}</li>' if seats else ""}
        <li class="surface" id="lobby-cards"><h2>等人物卡</h2><div class="surface-grid">{cards}</div>{imported}
          {forms("seat-add", '<label>加一位玩家<input name="player" maxlength="40" required autocomplete="off" /></label>', "加座位", css="form-line", look="secondary") if len(table.heroes) < MAX_HEROES else ""}</li>
        <li class="surface" id="lobby-prepare"><h2>{"今晚的故事" if auto and auto.dm else "翻一遍剧本"}</h2>{lines(table.adventure.hook)}
          {read}</li>
        <li class="surface" id="lobby-start"><h2>人到齐了就开场</h2>{f"<p>{e(note)}</p>" if note else ""}
          <p class="helper">开场后会把第一个场景念给大家听。</p>{start}</li>
      </ol>
      <details class="surface"><summary>删除这张桌子</summary><p>进度和加入码都会删掉，不能恢复。</p>{forms("delete", "", "删除", look="danger", confirm="再点一次就删掉")}</details>"""


def dm_sidebar(table: Table, active: str) -> str:
    status, _ = STATUS[table.status]
    here = f'<div class="nav-case"><p>{status}</p><strong>{e(table.title)}</strong><p>{e(table.scene.title if table.status != "lobby" else "还没开场")}</p></div>'
    links = [nav_link("主持台" if table.status != "lobby" else "准备开场", table_path(table.table_id), active=active == "desk")]
    if table.status == "lobby":
        links.append(nav_link("剧本", table_path(table.table_id, "adventure"), active=active == "adventure"))
    links += [nav_link("加入码", table_path(table.table_id, "access"), active=active == "access"),
              nav_link("每一步", table_path(table.table_id, "steps"), active=active == "steps"),
              nav_link("回顾", table_path(table.table_id, "recap"), active=active == "recap")]
    seats = [nav_link(hero.name, seat_path(table.table_id, hero.hero_id), active=active == hero.hero_id) for hero in table.heroes]
    return here + nav_group("主持", links, label="主持导航") + nav_group("玩家的页面", seats, label="玩家的页面") + render_table_sidebar(active_section="", at_table=True)


def player_sidebar(view: PlayerView, active: str, *, guest: bool) -> str:
    status, _ = STATUS[view.status]
    me = view.me.hero_id
    here = f'<div class="nav-case"><p>{status}</p><strong>{e(view.title)}</strong><p>{e(view.scene_title or "还没开场")}</p></div>'
    links = [nav_link("我的页面", seat_path(view.table_id, me), active=active == "seat"), nav_link("回顾", seat_path(view.table_id, me, "recap"), active=active == "recap")]
    leave = [nav_link("退出或换人", table_path(view.table_id, "join"))]
    if not guest:
        leave.append(nav_link("我的团", "/app/sessions"))
    return here + nav_group("我", links, label="我的导航") + nav_group("座位", leave, label="座位")


def render_recap(table: Table, *, for_player: str = "", back: tuple[str, str]) -> str:
    rows = [said(table, one, table.dm_name) for one in table.log if one.only is None or for_player and for_player in one.only]
    body = "".join(record_line(kind=one.kind, name=one.name, text=one.text, at=one.at, private=one.private) for one in rows if one.kind not in {"note"})
    heroes = "".join(f"<li><b>{e(hero.name)}</b>：{e(hero.people)} {e(hero.calling)} {hero.level} 级{'，没能回来' if hero.fate == 'dead' else ''}</li>" for hero in table.heroes if hero.made)
    ending = card(f"结局：{table.ending.title}", lines(table.ending.text, "scene-prose")) if table.ending else ""
    return f"""
      <section class="page-head"><h1>{e(table.title)}</h1><p>回顾</p>
        <div class="toolbar"><a class="button-link ghost" href="{e(back[1])}">{e(back[0])}</a></div></section>
      {card("出场的人", f'<ul class="meta-list">{heroes}</ul>') if heroes else ""}{ending}
      {card("经过", f'<ul class="event-list">{body}</ul>') if body else '<p class="empty">还没有开始。</p>'}"""


def render_table_card(one: TableSummary, *, role: str) -> str:
    text, tone = STATUS.get(one.status, ("", ""))
    return f"""
      <article class="list-card case-card" data-game="dnd">
        <div class="list-head"><h3>{e(one.title)}</h3><span class="pill-row">{tag("龙与地下城")}<span class="status-pill {tone}">{e(text)}</span></span></div>
        <p class="case-facts"><span>{"你主持" if role == "keeper" else "你是玩家"}</span><span>上次更新：{local_time(one.updated_at.isoformat())}</span></p>
        <div class="toolbar"><a class="button-link" href="{e(seat_path(one.table_id, role))}">{"继续" if one.status == "playing" else "打开"}</a></div>
      </article>"""
