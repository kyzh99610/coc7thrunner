"""The DM's desk: everything that is waiting, the fight, and the adventure as it was prepared."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.api.dnd.adventure_page import render_adventure_tab
from coc_runner.api.dnd.parts import (
    MODE_OPTIONS, Forms, card, count, desk_forms, drawer, e, lines, more, pick, prose, record_line, result_card, tag, tick, ticks, write,
)
from coc_runner.api.web_app_layout import LiveTable, PageTab, local_time, render_tabs
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.models import MAX_HEROES, Creature, Entry, Foe, Hero, Table
from coc_runner.dnd.play import check_name, passive
from coc_runner.dnd.rules import ABILITIES, CONDITIONS, DAMAGE_TYPES, EXHAUSTION, SKILLS, signed
from coc_runner.dnd.service import Step
from coc_runner.dnd.view import health
from coc_runner.table_address import seat_path, table_path

_KINDS = tuple((one, one) for one in DAMAGE_TYPES)
_CONDITIONS = tuple((one, one) for one in CONDITIONS)
CHECK_OPTIONS = tuple([(key, f"{name}（{ABILITIES[ability]}）") for key, (name, ability) in SKILLS.items()] + [(key, f"{name}检定") for key, name in ABILITIES.items()])
SAVE_OPTIONS = tuple((f"save:{key}", f"{name}豁免") for key, name in ABILITIES.items())
DIFFICULTIES = "5 很容易 · 10 容易 · 15 中等 · 20 难 · 25 很难"


def desk_live(table: Table) -> LiveTable:
    names = {hero.hero_id: hero.name for hero in table.heroes}
    news = [(f"deed:{one.deed_id}", f"{names.get(one.hero_id, '玩家')} 说了要做什么") for one in table.deeds]
    news += [(f"result:{one.result_id}", f"{names.get(one.hero_id, '玩家')} 掷完了") for one in table.results]
    news += [(f"made:{hero.hero_id}", f"{hero.name} 的人物卡做好了") for hero in table.heroes if hero.made and table.status == "lobby"]
    if table.fight and table.fight.current and table.foe(table.fight.current):
        news.append((f"turn:{table.fight.round}:{table.fight.current}", "轮到你这边了"))
    return LiveTable(changes_href=table_path(table.table_id, "changes"), version=table.version, rejoin_href=table_path(table.table_id, "join"), news=news)


def render_desk_body(table: Table, *, undo: Step | None, rolled: Sequence[str] = ()) -> str:
    forms = desk_forms(table.table_id, table.version)
    status = {"playing": '<span class="status-pill success">进行中</span>', "ended": '<span class="status-pill">已结束</span>'}.get(table.status, "")
    back = forms("undo", "", f"撤销：{undo.label[:14]}{'……' if len(undo.label) > 14 else ''}", hidden={"expected_version": table.version}, look="ghost", css="toolbar") if undo else ""
    head = f"""
      <section class="page-head keeper-head"><div><h1>{e(table.title)} {status}</h1><p>{e(table.scene.title)}</p></div>
        <div class="toolbar">{back}<a class="button-link ghost" href="{e(table_path(table.table_id, "access"))}">加入码</a></div></section>"""
    now = (f'<div class="desk-grid"><div>{_fight(table, forms) if table.fight else ""}{_waiting(table, forms)}{_say(table, forms)}{_ask(table, forms)}</div>'
           f"<div>{_here(table, forms)}</div></div>")
    if table.status == "ended":
        now = _ended(table, forms)
    tabs = render_tabs([
        PageTab("now", "现在", now, len(table.deeds) + len(table.results)),
        *([PageTab("foes", "敌人和帮手", _foes(table, forms))] if table.status == "playing" else []),
        PageTab("adventure", "剧本", render_adventure_tab(table, forms)),
        PageTab("heroes", "人物", _heroes(table, forms), sum(hero.owed_levels > 0 for hero in table.heroes)),
        PageTab("tools", "工具", _tools(table, forms)),
        PageTab("record", "记录", _record(table)),
    ], group_id="dm-tabs", label="主持台", default="now")
    return head + _just_happened(table, rolled) + _party(table) + tabs


def _just_happened(table: Table, rolled: Sequence[str]) -> str:
    news = [one for one in table.log if one.entry_id in rolled]
    if not news:
        return ""
    return result_card(news[0].entry_id, news[0].text or news[0].dm_text, [news[0].dm_text if news[0].text else "", *(
        f"{one.text}{f'（{one.dm_text}）' if one.dm_text else ''}" for one in news[1:9])], face=news[0].face, good=news[0].good)


def _party(table: Table) -> str:
    asked = {ask.hero_id for ask in table.asks}
    spoke = {deed.hero_id for deed in table.deeds}
    cards = []
    for hero in table.heroes:
        tags = [(one.name + (f" {one.rounds} 轮" if one.rounds else ""), "warn") for one in hero.conditions]
        tags += [(f"{EXHAUSTION} {hero.exhaustion}", "warn")] if hero.exhaustion else []
        tags += [(f"专注：{hero.concentrating}", "")] if hero.concentrating else []
        tags += [("有激励", "success")] if hero.inspiration else []
        tags += [({"dying": f"濒死 撑住 {hero.death_passes} 恶化 {hero.death_fails}", "stable": "昏迷，稳住了", "dead": "死了"}[hero.fate], "danger")] if hero.fate != "up" else []
        tags += [("等掷骰", "warn")] if hero.hero_id in asked else []
        tags += [("说了要做什么", "success")] if hero.hero_id in spoke else []
        tags += [("还没做好人物卡", "warn")] if not hero.made else []
        slots = "　".join(f"{ring} 环 {slot.left}/{slot.most}" for ring, slot in sorted(hero.slots.items()))
        cards.append(
            f'<article class="party-card"><div class="list-head"><h3><a href="{e(seat_path(table.table_id, hero.hero_id))}">{e(hero.name)}</a></h3>'
            f'<span class="helper">{e(hero.calling)} {hero.level}</span></div>'
            f'<p class="party-stats"><span>生命 <b>{hero.hp}</b>/{hero.max_hp}{f" +{hero.temp_hp}" if hero.temp_hp else ""}</span><span>护甲 <b>{hero.ac}</b></span>'
            f'<span>察觉 <b>{passive(hero, "perception")}</b></span><span>洞悉 <b>{passive(hero, "insight")}</b></span></p>'
            + (f'<p class="helper">{e(slots)}</p>' if slots else "")
            + ('<p class="pill-row">' + "".join(tag(text, tone) for text, tone in tags) + "</p>" if tags else "") + "</article>")
    return f'<section class="party" aria-label="玩家的人物">{"".join(cards)}</section>'


def _people(table: Table) -> list[tuple[str, str]]:
    return [(hero.hero_id, hero.name) for hero in table.heroes if hero.made]


# ---------------------------------------------------------------- what is waiting
def _waiting(table: Table, forms: Forms) -> str:
    names = dict(_people(table))
    blocks = []
    for one in table.results:
        verdict = "" if one.good is None else tag("过了" if one.good else "没过", "success" if one.good else "danger")
        against = f"，DC {one.dc}" if one.dc else ""
        found = next(((scene, check) for scene in table.adventure.scenes for check in scene.checks if check.check_id == one.check_id), None)
        body = f'<p><b>{e(names.get(one.hero_id, ""))}</b> {e(one.what)}：<b>{one.total}</b>{against} {verdict}{f" <span class={chr(34)}helper{chr(34)}>{e(one.reason)}</span>" if one.reason else ""}</p>'
        if found and one.good is not None:
            words = found[1].passed if one.good else found[1].failed
            body += forms("tell", prose("text", "可以告诉玩家", words, rows=3, needed=True) + pick("only", "谁听得到", [("", "大家"), (one.hero_id, f"只有{names.get(one.hero_id, '本人')}")], ""),
                          "说出来", hidden={"check_id": one.check_id, "passed": "1" if one.good else "", "result_id": one.result_id}, extra=forms.other("seen", "不用说"))
        else:
            body += forms("seen", "", "知道了", hidden={"result_id": one.result_id}, look="ghost", css="toolbar")
        blocks.append(f'<div class="keeper-prompt">{body}</div>')
    asks = "".join(
        f'<li class="with-buttons"><span>{e(names.get(ask.hero_id, ""))}：{e(_ask_name(ask.kind, ask.what))}{f"，DC {ask.dc}" if ask.dc else ""}{f"（{e(ask.reason)}）" if ask.reason else ""}</span>'
        + forms("answer", "", "代掷", hidden={"ask_id": ask.ask_id}, look="ghost", css="toolbar",
                extra=forms.other("drop-ask", "不用掷了") if ask.kind in {"check", "save"} else "") + "</li>"
        for ask in table.asks)
    waiting = f'<h3>还没掷的</h3><ul class="event-list">{asks}</ul>' if asks else ""
    if not blocks and not waiting:
        return ""
    return card("刚掷完的" if blocks else "", "".join(blocks) + waiting, css="keeper-next-step")


def _ask_name(kind: str, what: str) -> str:
    return {"initiative": "先攻", "death": "死亡豁免", "concentration": "体质豁免（保持专注）", "save": f"{ABILITIES.get(what, '')}豁免"}.get(kind) or f"{check_name(what)}检定"


def _say(table: Table, forms: Forms) -> str:
    names = dict(_people(table))
    deeds = "".join(
        f'<div class="declaration">{tick(f"deed_{one.deed_id}", names.get(one.hero_id, "玩家"), on=True)}'
        f'<span class="declaration-text">{tag("私下") + " " if one.private else ""}{e(one.text)}</span></div>' for one in table.deeds)
    body = (f'<fieldset class="declarations"><legend>玩家说</legend>{deeds}</fieldset>' if deeds else "")
    body += prose("text", "你说", rows=5, limit=6000, needed=True, example="大家看到了什么，后来怎样了。") + more("只说给某几个人听", ticks("only_", "谁听得到", names.items()))
    aside = forms.other("seen-all", "都看到了，不用回应") if deeds else ""
    return card("接着讲", forms("narrate", body, "说给大家听", look="large", extra=aside), css="keeper-narration", anchor="say")


def _ask(table: Table, forms: Forms) -> str:
    fields = (ticks("hero_", "谁", _people(table), on=[one.hero_id for one in table.deeds])
              + '<div class="field-grid">' + pick("what", "掷什么", (*CHECK_OPTIONS, *SAVE_OPTIONS), "perception")
              + count("dc", "难度 DC（可以不写）", low=1, high=40, hint=DIFFICULTIES) + write("reason", "为了什么（玩家看得到）", example="例如 听听门后的动静") + "</div>"
              + more("优势劣势、伤害、不告诉结果", pick("mode", "怎么掷", MODE_OPTIONS) + tick("quiet", "不告诉玩家过没过")
                     + '<div class="field-grid">' + write("dice", "没过会受多少伤害", example="例如 2d6", limit=20) + pick("kind", "伤害类型", _KINDS, blank="没有")
                     + pick("condition", "没过会陷入", _CONDITIONS, blank="没有") + "</div>" + tick("half", "过了也受一半伤害")))
    return drawer("请玩家掷骰", forms("ask", fields, "请这些人掷") + "<h3>悄悄替大家掷</h3>"
                  + forms("quiet", '<div class="field-grid">' + pick("what", "掷什么", CHECK_OPTIONS, "perception") + count("dc", "难度 DC（可以不写）", low=1, high=40) + "</div>",
                          "暗骰，每个人都掷", look="secondary"), hint="检定、豁免，也可以暗骰", is_open=not table.fight, anchor="ask")


def _here(table: Table, forms: Forms) -> str:
    """The current scene, ready to be used line by line."""
    scene = table.scene
    names = _people(table)
    checks = "".join(
        f'<div class="keeper-prompt"><p>{e(one.when or check_name(one.what))}　<b>{e(check_name(one.what))} DC {one.dc}</b> {tag("已经知道了", "success") if one.check_id in table.done_checks else ""}</p>'
        + (f'<p class="helper">过了：{e(one.passed)}</p>' if one.passed else "") + (f'<p class="helper">没过：{e(one.failed)}</p>' if one.failed else "")
        + forms("ask", ticks("hero_", "谁来掷", names) + pick("mode", "怎么掷", MODE_OPTIONS), "请这些人掷", css="ask-line",
                hidden={"what": one.what, "dc": one.dc, "reason": one.when, "check_id": one.check_id, "passed": "1", "text": one.passed}, look="secondary",
                extra=forms.other("tell", "不用掷，直接说") if one.passed else "") + "</div>"
        for one in scene.checks)
    foes = ""
    if scene.foes:
        groups = "、".join(f"{one.kind} ×{one.count(len(names))}" for one in scene.foes)
        foes = (f"<h3>可能打起来</h3><p>{e(groups)}</p>{lines(scene.fight_note, 'keeper-only')}"
                + ("" if table.fight else forms("scene-foes", tick("hidden", "先藏着，玩家还没发现"), "放上来", look="secondary")))
    rewards = "".join(
        f'<div class="keeper-prompt"><p>{e(one.where or "能拿到的")}：{e("、".join([*one.items, *([f"{one.gold} 枚金币"] if one.gold else [])]))} '
        f'{tag("给过了", "success") if one.reward_id in table.given else ""}</p>'
        + (forms("reward", pick("hero", "给谁", names, blank="大家分"), "给出去", hidden={"reward_id": one.reward_id}, css="form-line", look="secondary")
           if one.reward_id not in table.given else "") + "</div>" for one in scene.rewards)
    exits = "".join(
        drawer(f"去{target.title}", forms("go", prose("text", "到了以后念给大家听", target.read_aloud if target.scene_id not in table.visited else "", rows=5),
                                           "带大家过去", hidden={"scene_id": target.scene_id}), hint=("去过了 · " if target.scene_id in table.visited else "") + one.how)
        for one in scene.exits if (target := table.adventure.scene(one.to)))
    body = (lines(scene.notes, "keeper-only") + (f"<h3>可以掷的</h3>{checks}" if checks else "") + foes + (f"<h3>能拿到的</h3>{rewards}" if rewards else "")
            + (f"<h3>接下来去哪</h3>{exits}" if exits else ""))
    return card(f"这里：{scene.title}", body or '<p class="empty">这个场景还没有准备什么。可以在“剧本”里写。</p>', anchor="here")


# ---------------------------------------------------------------- the fight
def _targets(table: Table) -> list[tuple[str, str]]:
    heroes = [(hero.hero_id, f"{hero.name}（{health(hero)}，护甲 {hero.ac}）") for hero in table.heroes if hero.made and hero.fate != "dead"]
    return heroes + [(foe.foe_id, f"{foe.name}（{foe.hp}/{foe.max_hp}）") for foe in table.foes if foe.hp]


def _fight(table: Table, forms: Forms) -> str:
    fight = table.fight
    assert fight is not None
    if not fight.round:
        waiting = "、".join(hero.name for ask in table.asks if ask.kind == "initiative" and (hero := table.hero(ask.hero_id)))
        return card("掷先攻", f"<p>敌人已经掷好了，还在等：{e(waiting)}</p>" + forms("fight-rest", "", "替没掷的人掷", look="secondary", css="toolbar")
                    + forms("fight-end", "", "不打了", look="ghost", css="toolbar"), css="fight")
    rows = "".join(
        f'<li{" aria-current=true" if turn.who == fight.current else ""}><b>{e(one.name)}</b><span>先攻 {turn.initiative} · '
        f'{f"{one.hp}/{one.max_hp} · 护甲 {one.ac}" if one.hp else e(health(one))}</span>'
        + "".join(tag(name.name + (f" {name.rounds}" if name.rounds else ""), "warn") for name in one.conditions)
        + (tag("玩家没看见", "warn") if isinstance(one, Foe) and one.hidden else "") + (tag("反应用过了") if turn.who in fight.reacted else "") + "</li>"
        for turn in fight.order if (one := table.creature(turn.who)))
    current = table.creature(fight.current)
    body = f'<ol class="turn-order">{rows}</ol>'
    if isinstance(current, Foe):
        body += f"<h3>{e(current.name)}</h3>" + _foe_attack(table, current, forms) + (f'<p class="helper">{e(current.kind.note)}</p>' if current.kind.note else "")
    elif current:
        spent = "、".join(fight.spent)
        body += f'<p>等{e(current.name)}行动。{f"用过{e(spent)}。" if spent else ""}</p>'
    standing = any(foe.fights for foe in table.foes)
    if not standing:
        body += '<p class="notice">敌人都倒下了。</p>'
    end = forms("fight-end", "", "打完了", look="" if not standing else "ghost", css="toolbar", confirm="" if not standing else "再点一次就停手")
    body += f'<div class="toolbar">{forms("next", "", "下一个", css="toolbar", look="" if standing else "secondary")}{end}</div>'
    if fallen := [(foe.foe_id, foe.name) for foe in table.foes if not foe.hp and not foe.friendly]:
        body += more("留个活口", forms("spare", pick("foe_id", "谁只是昏过去了", fallen), "他还有气", look="secondary"))
    body += more("改生命、加状态", _adjust(table, forms))
    return card(f"第 {fight.round} 轮{f' · {current.name}的回合' if current else ''}", body, css="fight fight-now", anchor="fight")


def _foe_attack(table: Table, foe: Foe, forms: Forms) -> str:
    if not foe.hp:
        return ""
    if not foe.kind.attacks:
        return '<p class="helper">它没有写攻击方式，直接讲发生了什么就好。</p>'
    options = [(str(place), f"{one.name}　" + (f"{ABILITIES[one.save]}豁免 DC {one.dc}" if one.save else f"命中 {signed(one.hit)}") + f"　{one.dice} {one.kind}　{one.reach}")
               for place, one in enumerate(foe.kind.attacks)]
    prey = [(who, text) for who, text in _targets(table) if who != foe.foe_id]
    if not foe.friendly:
        prey.sort(key=lambda one: table.foe(one[0]) is not None)
    area = [str(place) for place, one in enumerate(foe.kind.attacks) if one.save]
    several = f'<div data-when="place={"|".join(area)}">{ticks("target_", "还打到谁", prey)}</div>' if area else ""
    notes = "".join(f'<p class="helper">{e(one.name)}：{e(one.note)}</p>' for one in foe.kind.attacks if one.note)
    return notes + forms("foe-attack", pick("place", "用什么", options) + pick("target", "打谁", prey) + pick("mode", "怎么掷", MODE_OPTIONS) + several, "攻击",
                         hidden={"foe_id": foe.foe_id})


def _adjust(table: Table, forms: Forms) -> str:
    everyone = [(hero.hero_id, f"{hero.name}（{hero.hp}/{hero.max_hp}）") for hero in table.heroes if hero.made]
    everyone += [(foe.foe_id, f"{foe.name}（{foe.hp}/{foe.max_hp}）") for foe in table.foes]
    hp = forms("adjust", '<div class="field-grid">' + pick("who", "谁", everyone) + pick("how", "怎么了", (("hurt", "受伤"), ("heal", "恢复"), ("temp", "临时生命")))
               + write("amount", "多少", needed=True, example="7 或 2d6+3", limit=30) + pick("kind", "伤害类型", _KINDS, blank="不分", when="how=hurt")
               + pick("factor", "算多少", (("whole", "全部"), ("half", "一半"), ("double", "加倍")), when="how=hurt") + "</div>", "改")
    state = forms("condition", '<div class="field-grid">' + pick("who", "谁", everyone) + pick("condition", "状态", _CONDITIONS)
                  + pick("on", "怎么样", (("1", "加上"), ("", "去掉")), "1") + count("rounds", "几轮（可以不写）", low=1, high=600) + "</div>", "改")
    return hp + state


# ---------------------------------------------------------------- the other tabs
def _foes(table: Table, forms: Forms) -> str:
    rows = "".join(_foe(table, foe, forms) for foe in table.foes)
    kinds = [*((one.name, f"{one.name}（{one.hp} 生命，护甲 {one.ac}）") for one in table.adventure.foe_kinds),
             *((one.name, f"{one.name}（{one.hp} 生命，护甲 {one.ac}，{one.xp} 经验）") for one in BESTIARY.values()
               if not any(one.name == own.name for own in table.adventure.foe_kinds))]
    add = forms("foe-add", '<div class="field-grid">' + pick("kind", "什么", kinds) + count("count", "几个", 1, low=1, high=20)
                + pick("side", "站在哪边", (("foe", "敌人"), ("friend", "帮手"))) + "</div>" + tick("hidden", "先藏着，玩家还没发现"), "放上来")
    start = ""
    if not table.fight and any(foe.fights for foe in table.foes):
        everyone = [*_people(table), *((foe.foe_id, foe.name) for foe in table.foes if foe.hp)]
        start = forms("fight-start", more("有人被突袭", ticks("surprised_", "谁没有防备", everyone)), "开打，掷先攻", look="large")
    return (card("场上的", (rows or '<p class="empty">现在没有别人。</p>') + start) + card("放一个上来", add)
            + card("", drawer("自己写一种", _kind_form(forms), hint="名字、护甲、生命和一种攻击")) + drawer("改生命、加状态", _adjust(table, forms)))


def _foe(table: Table, foe: Foe, forms: Forms) -> str:
    stats = "　".join(f"{name} {foe.scores[key]}（{signed(foe.modifier(key))}）" for key, name in ABILITIES.items())
    skills = "、".join(f"{SKILLS[key][0]} {signed(value)}" for key, value in foe.kind.skills.items() if key in SKILLS)
    immune = "；".join(text for text in (f"不受{'、'.join(foe.ignores)}影响" if foe.ignores else "", f"{'、'.join(foe.halves)}减半" if foe.halves else "",
                                        f"{'、'.join(foe.doubles)}加倍" if foe.doubles else "") if text)
    body = (f"<p>{e(stats)}</p>" + "".join(f'<p class="helper">{e(text)}</p>' for text in (f"速度 {foe.speed} 尺", skills, immune, foe.kind.note) if text)
            + _foe_attack(table, foe, forms)
            + '<div class="toolbar">' + forms("foe-show", "", "让玩家看见" if foe.hidden else "藏起来", hidden={"foe_id": foe.foe_id, "hidden": "" if foe.hidden else "1"}, look="ghost", css="toolbar")
            + forms("foe-remove", "", "拿走", hidden={"foe_id": foe.foe_id}, look="danger", css="toolbar", confirm="再点一次就拿走") + "</div>"
            + more("改名字和数字", forms("foe-change", '<div class="field-grid small">' + write("name", "名字", foe.name, limit=40, needed=True) + count("ac", "护甲", foe.ac, low=1, high=40)
                                       + count("max_hp", "生命上限", foe.max_hp, low=1) + count("hp", "现在的生命", foe.hp) + "</div>", "存下", hidden={"foe_id": foe.foe_id})))
    side = "帮手 · " if foe.friendly else ""
    return drawer(foe.name, body, hint=f"{side}{health(foe)} · 生命 {foe.hp}/{foe.max_hp} · 护甲 {foe.ac}{' · 玩家没看见' if foe.hidden else ''}")


def _kind_form(forms: Forms) -> str:
    return forms("kind-add", '<div class="field-grid small">' + write("name", "名字", needed=True, limit=40) + count("ac", "护甲", 12, low=1, high=40) + count("hp", "生命", 10, low=1)
                 + count("speed", "速度", 30, high=500) + count("xp", "经验", 25, high=99999) + "".join(count(f"score_{key}", name, 10, low=1, high=30) for key, name in ABILITIES.items())
                 + '</div><h3>它的攻击</h3><div class="field-grid small">' + write("attack", "叫什么", "重击", limit=40) + count("hit", "命中加值", 3, low=-5, high=20) + write("dice", "伤害", "1d6+1", limit=20)
                 + pick("kind", "伤害类型", _KINDS, "钝击") + pick("save", "还是要对方豁免", tuple(ABILITIES.items()), blank="不用，照常掷命中") + count("dc", "豁免 DC", 12, low=1, high=40) + "</div>"
                 + tick("half", "豁免成功还受一半") + tick("ranged", "远程") + prose("note", "别的本事", rows=2, limit=1000), "写进怪物册")


def _heroes(table: Table, forms: Forms) -> str:
    people = _people(table)
    blocks = []
    if table.fight_xp and people:
        each = max(1, table.fight_xp // len(people))
        blocks.append(card("刚才那一仗", f"<p>一共值 {table.fight_xp} 点经验，每人 {each}。</p>"
                           + forms("xp", ticks("hero_", "给谁", people, on=[who for who, _ in people]) + count("each", "每人多少", each, low=1, high=100000), "发经验")))
    for hero in table.heroes:
        if not hero.made:
            blocks.append(drawer(hero.name, f'<p>还在做人物卡。<a href="{e(seat_path(table.table_id, hero.hero_id))}">打开这位玩家的页面</a></p>', hint="没做好"))
            continue
        blocks.append(drawer(hero.name, _hero(hero, table, forms), hint=f"{hero.people} {hero.calling} {hero.level} 级 · 经验 {hero.xp}{' · 可以升级，等玩家选' if hero.owed_levels else ''}"))
    give = forms("give", pick("hero", "给谁", people) + write("items", "东西（几样就用顿号隔开）", example="治疗药水、银钥匙") + '<div class="field-grid small">' + count("gold", "金币", 0, low=-9999)
                 + count("silver", "银币", 0, low=-9999) + count("copper", "铜币", 0, low=-9999) + '</div><p class="helper">钱写负数就是花掉。</p>', "给出去")
    level = forms("level-up", ticks("hero_", "谁升级", people, on=[who for who, _ in people]), "可以升级") + '<p class="helper">玩家的页面上会出现升级的选择。</p>'
    return "".join(blocks) + card("给东西和钱", give) + card("升级", level) + (card("发经验", forms(
        "xp", ticks("hero_", "给谁", people, on=[who for who, _ in people]) + count("each", "每人多少", low=1, high=100000, needed=True), "发经验")) if not table.fight_xp else "")


def _hero(hero: Hero, table: Table, forms: Forms) -> str:
    scores = "　".join(f"{name} {hero.scores[key]}（{signed(hero.modifier(key))}）" for key, name in ABILITIES.items())
    skills = "、".join(f"{SKILLS[key][0]} {signed(hero.skill_bonus(key, SKILLS[key][1]))}" for key in hero.skills if key in SKILLS)
    saves = "、".join(f"{ABILITIES[key]} {signed(hero.save_bonus(key))}" for key in hero.saves)
    items = "、".join(one.name + (f" ×{one.count}" if one.count > 1 else "") for one in hero.items)
    who = {"hero": hero.hero_id}
    fate = ""
    if hero.fate == "dying":
        fate = forms("steady", "", "稳住伤势", hidden=who, css="toolbar", look="secondary")
    elif hero.fate == "dead":
        fate = forms("bring-back", count("hp", "带着几点生命回来", 1, low=1), "救活", hidden=who, css="form-line")
    return (f'<p>{e(scores)}</p><dl class="manual-facts"><dt>熟练技能</dt><dd>{e(skills)}</dd><dt>豁免</dt><dd>{e(saves)}</dd><dt>身上</dt><dd>{e(items)}；{hero.gold} 金 {hero.silver} 银 {hero.copper} 铜</dd></dl>'
            + (lines(hero.story, "keeper-only") if hero.story else "") + fate
            + '<div class="toolbar">' + forms("inspire", "", "收回激励" if hero.inspiration else "给激励", hidden={**who, "on": "" if hero.inspiration else "1"}, css="toolbar", look="ghost")
            + f'<a class="button-link ghost" href="{e(seat_path(table.table_id, hero.hero_id))}#card">改人物卡</a></div>'
            + forms("tire", count("level", "力竭几级", hero.exhaustion, high=6), "改", hidden=who, css="form-line", look="secondary"))


def _tools(table: Table, forms: Forms) -> str:
    going = table.status == "playing"
    rest = (('<p>大家正在短休，可以花生命骰。</p>' + forms("rest", "", "歇够了，继续走", hidden={"how": "over"}, css="toolbar")) if table.short_rest else "")
    rest += ('<div class="toolbar">' + forms("rest", "", "短休（一小时）", hidden={"how": "short"}, css="toolbar", look="secondary")
             + forms("rest", "", "长休（一晚）", hidden={"how": "long"}, css="toolbar", look="secondary") + "</div>")
    dice = forms("throw", write("dice", "骰子", "1d20", needed=True, limit=40) + tick("secret", "只有我看得到", on=True), "掷", css="form-line")
    endings = "".join(
        drawer(one.title, forms("finish", write("title", "结局", one.title, limit=40, needed=True) + prose("text", "念给大家听", one.text, rows=6), "就这样结束"))
        for one in table.adventure.endings)
    endings += drawer("自己写一个结局", forms("finish", write("title", "结局", limit=40, needed=True) + prose("text", "念给大家听", rows=6), "就这样结束"))
    return (card("我的笔记", forms("notes", prose("notes", "只有你看得到", table.dm_notes, rows=6), "存下")) + (card("休息", rest if not table.fight else "<p>先把这一仗打完。</p>") if going else "")
            + card("掷骰子", dice) + card("改生命、加状态", _adjust(table, forms)) + (card("结束这场冒险", endings) if going else "")
            + card("回到以前", f'<p>走错了一步，点页面最上面的“撤销”。想回得更远：</p><div class="toolbar"><a class="button-link secondary" href="{e(table_path(table.table_id, "steps"))}">看每一步</a></div>')
            + card("人和桌子", '<div class="toolbar">' f'<a class="button-link secondary" href="{e(table_path(table.table_id, "access"))}">加入码和邀请</a>'
                   f'<a class="button-link secondary" href="{e(table_path(table.table_id, "recap"))}">回顾</a></div>'
                   + (forms("seat-add", write("player", "加一位玩家", limit=40, needed=True), "加座位", css="form-line", look="secondary") if len(table.heroes) < MAX_HEROES else "")
                   + drawer("删除这张桌子", "<p>进度和加入码都会删掉，不能恢复。</p>" + forms("delete", "", "删除", look="danger", confirm="再点一次就删掉"))))


def _record(table: Table) -> str:
    return card("从头到现在", f'<ul class="event-list">{"".join(_line(table, one) for one in reversed(table.log[-400:]))}</ul>') if table.log else '<p class="empty">还没有开始。</p>'


def _line(table: Table, one: Entry) -> str:
    creature: Creature | None = table.creature(one.who) if one.who else None
    name = table.dm_name if one.who == "dm" else creature.name if creature else ""
    who = "" if one.only is None else "只有你" if not one.only else "只有" + "、".join(hero.name for hero in table.heroes if hero.hero_id in one.only)
    return record_line(kind=one.kind, name=name, text=one.text, at=one.at.isoformat(), private=one.only is not None, note=one.dm_text, mark=who)


def _ended(table: Table, forms: Forms) -> str:
    ending = table.ending
    return card(f"结局：{ending.title if ending else ''}", lines(ending.text if ending else "", "scene-prose")
                + f'<div class="toolbar"><a class="button-link" href="/app/dnd/new?after={e(table.table_id)}">带着这些人开下一场</a>'
                f'<a class="button-link secondary" href="{e(table_path(table.table_id, "recap"))}">回顾</a></div>' + forms("reopen", "", "还没完，接着玩", look="ghost", css="toolbar"))


def render_steps_body(table: Table, steps: Sequence[Step]) -> str:
    forms = desk_forms(table.table_id, table.version)
    rows = "".join(
        f'<li><div class="list-head"><span>{e(one.label or "记笔记")} <span class="helper">{local_time(one.at.isoformat())}</span></span>'
        + (forms("go-back", "", "回到这里", hidden={"to": one.version}, look="ghost", css="toolbar", confirm="再点一次就回去") if one.version != table.version else tag("现在"))
        + "</div></li>" for one in steps)
    return f"""
      <section class="page-head"><h1>每一步</h1><p>回到哪一步，桌子就变成那一步刚做完的样子。回去以后也还能再回来。</p>
        <div class="toolbar"><a class="button-link ghost" href="{e(table_path(table.table_id))}">← 回到主持台</a></div></section>
      <section class="surface"><ul class="event-list">{rows}</ul></section>"""


def render_unreadable_body(forms: Forms, steps: Sequence[Step]) -> str:
    """The newest save cannot be opened. Any earlier step may still be fine."""
    rows = "".join(
        f'<li><div class="list-head"><span>{e(one.label or "记笔记")} <span class="helper">{local_time(one.at.isoformat())}</span></span>'
        + forms("go-back", "", "回到这里", hidden={"to": one.version}, look="ghost", css="toolbar") + "</div></li>" for one in steps[1:])
    return f"""
      <section class="page-head"><h1>存档现在读不出来</h1><p>可能是存的时候断了，或者是更新的程序存的。可以回到前面的一步接着玩，加入码不变。</p></section>
      <section class="surface"><h2>回到哪一步</h2><ul class="event-list">{rows}</ul></section>"""
