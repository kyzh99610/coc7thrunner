"""The DM's desk: everything that is waiting, the fight, and the adventure as it was prepared."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.api.dnd.adventure_page import render_adventure_tab
from coc_runner.api.dnd.desk_fight import KINDS, adjust, difficulty, render_desk_fight, render_foes, seated, state_pick
from coc_runner.api.dnd.desk_help import render_help
from coc_runner.api.dnd.parts import (
    MODE_OPTIONS, Forms, card, count, desk_forms, drawer, e, filled, lines, more, phrases, pick, pips, prose, record_line, result_card, tag, tick, ticks, write, table_talk,
)
from coc_runner.api.web_app_layout import ENTER_BUTTON, LiveTable, PageTab, local_time, render_desk
from coc_runner.api.web_keeper_page import bar
from coc_runner.application.dnd_help import Help
from coc_runner.dnd.gear import coins
from coc_runner.dnd.ideas import TABLES
from coc_runner.dnd.models import MAX_HEROES, Ask, Creature, Entry, Hero, SceneCheck, Table
from coc_runner.dnd.packs import burden
from coc_runner.dnd.play import Play, check_name, passive
from coc_runner.dnd.rules import ABILITIES, EXHAUSTION, SKILLS, FairDice, signed
from coc_runner.dnd.service import Step
from coc_runner.table_address import seat_path, table_path

CHECK_OPTIONS = tuple([(key, f"{name}（{ABILITIES[ability]}）") for key, (name, ability) in SKILLS.items()] + [(key, f"{name}检定") for key, name in ABILITIES.items()])
SAVE_OPTIONS = tuple((f"save:{key}", f"{name}豁免") for key, name in ABILITIES.items())
SAY = "say-text"
QUICK_CHECKS = ("perception", "insight", "investigation", "stealth", "athletics", "acrobatics", "persuasion", "arcana")
DIFFICULTIES = "5 很容易 · 10 容易 · 15 中等 · 20 难 · 25 很难"


def desk_live(table: Table) -> LiveTable:
    names = {hero.hero_id: hero.name for hero in table.heroes}
    news = [(f"deed:{one.deed_id}", f"{names.get(one.hero_id, '玩家')} 说了要做什么") for one in table.deeds]
    news += [(f"result:{one.result_id}", f"{names.get(one.hero_id, '玩家')} 掷完了") for one in table.results]
    news += [(f"made:{hero.hero_id}", f"{hero.name} 的人物卡做好了") for hero in table.heroes if hero.made and table.status == "lobby"]
    if table.fight and table.fight.current and table.foe(table.fight.current):
        news.append((f"turn:{table.fight.round}:{table.fight.current}", "轮到你这边了"))
    return LiveTable(changes_href=table_path(table.table_id, "changes"), version=table.version, rejoin_href=table_path(table.table_id, "join"), news=news)


def render_desk_body(table: Table, *, undo: Step | None, rolled: Sequence[str] = (), found: Help | None = None) -> str:
    """``found``: what the local model came up with; None without one."""
    forms = desk_forms(table.table_id, table.version)
    status = {"playing": '<span class="status-pill success">进行中</span>', "ended": '<span class="status-pill">已结束</span>'}.get(table.status, "")
    back = forms("undo", "", f"撤销：{undo.label[:14]}{'……' if len(undo.label) > 14 else ''}", hidden={"expected_version": table.version}, look="ghost", css="toolbar") if undo else ""
    head = f"""
      <section class="page-head keeper-head"><div><h1>{e(table.title)} {status}</h1><p>{e(table.scene.title)} · 第 {table.day} 天</p></div>
        <div class="toolbar">{back}<a class="button-link ghost" href="{e(table_path(table.table_id, "access"))}">加入码</a></div></section>"""
    playing = table.status == "playing"
    now = (render_desk_fight(table, forms) if table.fight else "") + (
        f'<div class="content-grid keeper-now"><div>{_waiting(table, forms)}{_say(table, forms)}</div>'
        f"<div>{_ask(table, forms)}{render_help(table, forms, found) if found is not None and playing else ''}</div></div>")
    if table.status == "ended":
        now = _ended(table, forms)
    tabs = [
        *([PageTab("place", "场景", _here(table, forms), icon="place", full_title="这个场景里有什么")] if playing else []),
        *([PageTab("foes", "敌人", render_foes(table, forms), icon="foe", full_title="敌人和帮手")] if playing else []),
        PageTab("heroes", "人物", _heroes(table, forms), sum(hero.owed_levels > 0 for hero in table.heroes), icon="party", full_title="玩家的人物"),
        PageTab("adventure", "剧本", render_adventure_tab(table, forms), icon="book"),
        PageTab("tools", "工具", _tools(table, forms), icon="tool"),
        PageTab("record", "记录", _record(table), icon="log"),
    ]
    top = head + _party(table) + _just_happened(table, rolled) + _dying(table, forms)
    return render_desk(top, PageTab("now", "现在", now, len(table.deeds) + len(table.results), icon="now"), tabs, group_id="dm-tabs", label="主持台",
                       default=tabs[0].key, finder=True)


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
        tags += [(f"变成了{hero.shape.name}" + (f" {hero.shape.hp}/{hero.shape.max_hp}" if hero.shape.max_hp else ""), "")] if hero.shape else []
        tags += [(f"专注：{hero.concentrating}", "")] if hero.concentrating else []
        tags += [("有激励", "success")] if hero.inspiration else []
        tags += [({"dying": f"濒死 撑住 {hero.death_passes} 恶化 {hero.death_fails}", "stable": "昏迷，稳住了", "dead": "死了"}[hero.fate], "danger")] if hero.fate != "up" else []
        tags += [("等掷骰", "warn")] if hero.hero_id in asked else []
        tags += [("说了要做什么", "success")] if hero.hero_id in spoke else []
        tags += [("还没做好人物卡", "warn")] if not hero.made else []
        slots = "".join(pips(f"{ring}环", slot.left, slot.most) for ring, slot in sorted(hero.slots.items()))
        links = (filled("ask", "检定", **{f"hero_{hero.hero_id}": "1"}) if hero.made and table.status == "playing" else "") + (
            filled("adjust", "±生命", who=hero.hero_id) if hero.made else "")
        cards.append(
            f'<article class="party-card"><div class="list-head"><h3><a href="{e(seat_path(table.table_id, hero.hero_id))}">{e(hero.name)}</a></h3>'
            f'<span class="helper">{e(hero.calling)} {hero.level}</span></div>'
            f'<p class="party-stats"><span>生命 <b>{hero.hp}{f"+{hero.temp_hp}" if hero.temp_hp else ""}<small>/{hero.max_hp}</small></b></span><span>护甲 <b>{hero.guard}</b></span>'
            f'<span title="被动察觉">察觉 <b>{passive(hero, "perception")}</b></span><span title="被动洞悉">洞悉 <b>{passive(hero, "insight")}</b></span></p>'
            + bar("life", hero.hp, hero.max_hp) + (f'<p class="pip-row">{slots}</p>' if slots else "")
            + f'<div class="party-foot">{"".join(tag(text, tone) for text, tone in tags)}<span class="party-do">{links}</span></div></article>')
    return f'<section class="party" aria-label="玩家的人物">{"".join(cards)}</section>'


def _dying(table: Table, forms: Forms) -> str:
    """After a fight nobody's turn comes round any more, so somebody who is dying would be forgotten."""
    if table.fight or table.status != "playing":
        return ""
    asked = {ask.hero_id for ask in table.asks if ask.kind == "death"}
    rows = "".join(
        f'<li class="with-buttons"><span><b>{e(hero.name)}</b>还在濒死（撑住 {hero.death_passes}，恶化 {hero.death_fails}）</span>'
        + (tag("等掷死亡豁免", "warn") if hero.hero_id in asked else forms("death-save", "", "掷死亡豁免", hidden={"hero": hero.hero_id}, look="secondary", css="toolbar"))
        + forms("steady", "", "有人稳住了伤势", hidden={"hero": hero.hero_id}, look="secondary", css="toolbar") + "</li>" for hero in table.heroes if hero.fate == "dying")
    return card("还有人倒着", f'<ul class="event-list">{rows}</ul>', css="keeper-next-step") if rows else ""


# ---------------------------------------------------------------- what is waiting
def _waiting(table: Table, forms: Forms) -> str:
    names = dict(seated(table))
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
        f'<li class="with-buttons"><span>{e(names.get(ask.hero_id, ""))}：{e(_ask_name(ask))}</span>'
        + forms("answer", "", {"hit": "就让他挨着", "chance": "不打，算了"}.get(ask.kind, "代掷"), hidden={"ask_id": ask.ask_id}, look="ghost", css="toolbar",
                extra=forms.other("drop-ask", "不用掷了") if ask.kind in {"check", "save"} else "") + "</li>"
        for ask in table.asks)
    waiting = f'<h3>还没掷的</h3><ul class="event-list">{asks}</ul>' if asks else ""
    if not blocks and not waiting:
        return ""
    return card("刚掷完的" if blocks else "", "".join(blocks) + waiting, css="keeper-next-step")


def _ask_name(ask: Ask) -> str:
    if ask.kind == "hit":
        return f"{ask.reason}打中了（{ask.total}），等他决定要不要挡"
    if ask.kind == "chance":
        return f"{ask.reason}，等他决定要不要打一下"
    name = {"initiative": "先攻", "death": "死亡豁免", "concentration": "体质豁免（保持专注）", "save": f"{ABILITIES.get(ask.what, '')}豁免"}.get(ask.kind) or f"{check_name(ask.what)}检定"
    return name + (f"，DC {ask.dc}" if ask.dc else "") + ("，大家一起算" if ask.together else "") + (f"（{ask.reason}）" if ask.reason else "")


def _say(table: Table, forms: Forms) -> str:
    names = dict(seated(table))
    deeds = "".join(
        f'<div class="declaration">{tick(f"deed_{one.deed_id}", names.get(one.hero_id, "玩家"), on=True)}'
        f'<span class="declaration-text">{tag("私下") + " " if one.private else ""}{e(one.text)}</span></div>' for one in table.deeds)
    body = (f'<fieldset class="declarations"><legend>玩家说</legend>{deeds}</fieldset>' if deeds else "")
    body += prose("text", "你说", rows=5, limit=6000, needed=True, example="大家看到了什么，后来怎样了。", anchor=SAY) + more("只说给某几个人听", ticks("only_", "谁听得到", names.items()))
    aside = forms.other("seen-all", "都看到了，不用回应") if deeds else ""
    return card("接着讲", forms("narrate", body, "说给大家听", look="large", extra=aside), css="keeper-narration", anchor="say") + table_talk(
        forms, dm=True, lately="".join(_line(table, one) for one in [one for one in table.log[-20:] if one.kind == "talk"][-4:]))


def _ask(table: Table, forms: Forms) -> str:
    fields = (ticks("hero_", "谁", seated(table), on=[one.hero_id for one in table.deeds])
              + '<div class="field-grid">' + count("dc", "难度 DC（可以不写）", low=1, high=40, hint=DIFFICULTIES) + write("reason", "为了什么（玩家看得到）", example="例如 听听门后的动静") + "</div>"
              + f'{ENTER_BUTTON}<div class="quick"><span class="quick-lead">点一下就掷</span>' + "".join(f'<button type="submit" name="quick" value="{e(one)}">{e(SKILLS[one][0])}</button>' for one in QUICK_CHECKS) + "</div>"
              + pick("what", "别的检定和豁免", (*CHECK_OPTIONS, *SAVE_OPTIONS), "perception")
              + more("一起算、优势劣势、伤害、不告诉结果", tick("together", "大家一起算：有一半人过，就算都过了", hint="例如一起潜行。要写 DC")
                     + pick("mode", "怎么掷", MODE_OPTIONS) + tick("quiet", "不告诉玩家过没过")
                     + '<div class="field-grid">' + write("dice", "没过会受多少伤害", example="例如 2d6", limit=20) + pick("kind", "伤害类型", KINDS, blank="没有")
                     + state_pick("没过会陷入", blank="没有") + "</div>" + tick("half", "过了也受一半伤害")))
    return drawer("请玩家掷骰", forms("ask", fields, "请这些人掷") + "<h3>悄悄替大家掷</h3>"
                  + forms("quiet", '<div class="field-grid">' + pick("what", "掷什么", CHECK_OPTIONS, "perception") + count("dc", "难度 DC（可以不写）", low=1, high=40) + "</div>",
                          "暗骰，每个人都掷", look="secondary"), hint="检定、豁免，也可以暗骰", is_open=not table.fight, anchor="ask")


def _here(table: Table, forms: Forms) -> str:
    """The current scene, ready to be used line by line."""
    scene = table.scene
    names = seated(table)
    people = [hero for hero in table.heroes if hero.made and hero.fate != "dead"]
    everyone = '<button type="submit" name="everyone" value="1">全员</button>' if len(people) > 1 else ""

    def ask_for(one: SceneCheck) -> str:
        """One tap on a name asks for the roll. The number is what that person adds."""
        buttons = "".join(f'<button type="submit" name="hero_{e(hero.hero_id)}" value="1">{e(hero.name)} <b>{signed(_bonus(hero, one.what))}</b></button>' for hero in people)
        told = forms.other("tell", "不用掷，直接说") if one.passed else ""
        return forms("ask", f'<div class="quick">{buttons}{everyone}</div>' + more("优势、劣势", pick("mode", "怎么掷", MODE_OPTIONS) + told), css="ask-tap",
                     hidden={"what": one.what, "dc": one.dc, "reason": one.when, "check_id": one.check_id, "passed": "1", "text": one.passed})

    checks = "".join(
        f'<div class="keeper-prompt"><p><b>{"不用掷" if one.sure else f"{e(check_name(one.what))} DC {one.dc}"}</b>　{e(one.when)} {tag("已经知道了", "success") if one.check_id in table.done_checks else ""}</p>'
        + (f'<p class="helper">过了：{e(one.passed)}</p>' if one.passed else "") + (f'<p class="helper">没过：{e(one.failed)}</p>' if one.failed and not one.sure else "")
        + (forms("tell", "", "说给大家听", hidden={"check_id": one.check_id, "passed": "1", "text": one.passed}, look="secondary") if one.sure else ask_for(one) if people else "") + "</div>" for one in scene.checks)
    foes = ""
    if scene.foes:
        groups = "、".join(f"{one.kind} ×{one.count(len(names))}" for one in scene.foes)
        kinds = Play(table, FairDice()).kinds()
        worth = sum(kinds[one.kind].xp * one.count(len(names)) for one in scene.foes if one.kind in kinds)
        foes = (f"<h3>可能打起来</h3><p>{e(groups)}</p>{difficulty(table, worth, sum(one.count(len(names)) for one in scene.foes if one.kind in kinds))}{lines(scene.fight_note, 'keeper-only')}"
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
    read = more("念给大家听的", lines(scene.read_aloud, "read-aloud") + phrases(SAY, [("放进“接着讲”", scene.read_aloud)])) if scene.read_aloud else ""
    behind = Play(table, FairDice()).not_ready_for(scene)
    rise = (f'<div class="keeper-prompt"><p>这一段是给 {scene.meant_for} 级写的。{e("、".join(hero.name for hero in behind))}还不到。</p>'
            + forms("level-up", "", "让他们升一级", hidden={f"hero_{hero.hero_id}": "1" for hero in behind}, look="secondary", css="form-line") + "</div>") if behind else ""
    body = (read + rise + lines(scene.notes, "keeper-only") + (f"<h3>可以掷的</h3>{checks}" if checks else "") + foes + (f"<h3>能拿到的</h3>{rewards}" if rewards else "")
            + (f"<h3>接下来去哪</h3>{exits}" if exits else ""))
    return card(scene.title, body or '<p class="empty">这个场景还没有准备什么。可以在“剧本”里写。</p>', anchor="here")


def _bonus(hero: Hero, what: str) -> int:
    if what.startswith("save:"):
        return hero.save_bonus(what.removeprefix("save:"))
    return hero.skill_bonus(what, SKILLS[what][1]) if what in SKILLS else hero.modifier(what)


# ---------------------------------------------------------------- the other tabs
def _heroes(table: Table, forms: Forms) -> str:
    people = seated(table)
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
    items = "、".join(one.name + (f" ×{one.count}" if one.count > 1 else "") + ("（穿戴着）" if one.worn else "") for one in hero.items)
    carried, most = burden(hero)
    counters = "、".join(f"{one.name} {one.left}/{one.most}" for one in hero.resources)
    who = {"hero": hero.hero_id}
    fate = ""
    if hero.fate == "dying":
        fate = forms("steady", "", "稳住伤势", hidden=who, css="toolbar", look="secondary")
    elif hero.fate == "dead":
        fate = forms("bring-back", count("hp", "带着几点生命回来", 1, low=1), "救活", hidden=who, css="form-line")
    return (f'<p>{e(scores)}</p><dl class="manual-facts"><dt>熟练技能</dt><dd>{e(skills)}</dd><dt>豁免</dt><dd>{e(saves)}</dd><dt>身上</dt><dd>{e(items)}；{hero.gold} 金 {hero.silver} 银 {hero.copper} 铜；{carried:g}/{most} 磅</dd>'
            + (f"<dt>能用的</dt><dd>{e(counters)}</dd>" if counters else "") + "</dl>"
            + (lines(hero.story, "keeper-only") if hero.story else "") + fate
            + '<div class="toolbar">' + forms("inspire", "", "收回激励" if hero.inspiration else "给激励", hidden={**who, "on": "" if hero.inspiration else "1"}, css="toolbar", look="ghost")
            + f'<a class="button-link ghost" href="{e(seat_path(table.table_id, hero.hero_id))}#card">改人物卡</a></div>'
            + forms("tire", count("level", "力竭几级", hero.exhaustion, high=6), "改", hidden=who, css="form-line", look="secondary"))


def _tools(table: Table, forms: Forms) -> str:
    going = table.status == "playing"
    rest = (('<p>大家正在短休，可以花生命骰。</p>' + forms("rest", "", "歇够了，继续走", hidden={"how": "over"}, css="toolbar")) if table.short_rest else "")
    rest += ('<div class="toolbar">' + forms("rest", "", "短休（一小时）", hidden={"how": "short"}, css="toolbar", look="secondary")
             + forms("rest", "", "长休（一晚）", hidden={"how": "long"}, css="toolbar", look="secondary") + "</div>")
    day = f'<p class="helper">现在是第 {table.day} 天。长休过一天，身上或者公共行囊里有口粮的人会吃掉一份。</p>'
    stash = "、".join(one.name + (f" ×{one.count}" if one.count > 1 else "") for one in table.stash)
    ours = f'<p>公共行囊：{e(stash or "空的")}；{e(coins(table.stash_copper) if table.stash_copper else "没有钱")}</p>' if stash or table.stash_copper else ""
    if table.shop:
        shop = f"<p>店开着，按平常价钱的 {table.shop_rate}%。玩家在“背包”里买卖。</p>" + forms("shop", "", "关门", hidden={"on": ""}, look="secondary", css="toolbar")
    else:
        shop = ("<p>开了店，玩家就能在自己的“背包”里买东西、卖东西，钱会自动算好。</p>"
                + forms("shop", count("rate", "价钱是平常的百分之几", 100, low=10, high=1000), "开店", hidden={"on": "1"}, css="form-line", look="secondary"))
    ideas = "".join(forms("idea", "", title, hidden={"about": about}, look="ghost", css="toolbar") for about, (title, _) in TABLES.items())
    dice = forms("throw", write("dice", "骰子", "1d20", needed=True, limit=40) + tick("secret", "只有我看得到", on=True), "掷", css="form-line")
    endings = "".join(
        drawer(one.title, forms("finish", write("title", "结局", one.title, limit=40, needed=True) + prose("text", "念给大家听", one.text, rows=6), "就这样结束"))
        for one in table.adventure.endings)
    endings += drawer("自己写一个结局", forms("finish", write("title", "结局", limit=40, needed=True) + prose("text", "念给大家听", rows=6), "就这样结束"))
    hp, state = adjust(table, forms)
    return (drawer("改生命", hp, hint="受伤、恢复、临时生命", is_open=True) + drawer("加状态", state, hint="倒地、中毒、祝福……", is_open=True)
            + (drawer("休息", (rest if not table.fight else "<p>先把这一仗打完。</p>") + day, hint="短休、长休", is_open=table.short_rest) if going else "")
            + drawer("我的笔记", forms("notes", prose("notes", "只有你看得到", table.dm_notes, rows=6), "存下"), hint=table.dm_notes[:40])
            + (drawer("买卖和行囊", shop + ours, hint="店开着" if table.shop else "开店") if going else "")
            + drawer("临时要个名字、要件事", f'<div class="toolbar">{ideas}</div><p class="helper">随手抽一个，只有你看得到。</p>', hint="随手抽一个")
            + drawer("查规则", '<form method="get" action="/app/rules" target="_blank" class="form-line"><input type="hidden" name="game" value="dnd5">'
                     '<label>法术、怪物、状态，或者一条规则<input type="search" name="q" maxlength="200" placeholder="例如：火球术" required></label>'
                     '<button class="button-button secondary" type="submit">查一下</button></form>', hint="法术、怪物、状态")
            + drawer("掷骰子", dice, hint="只有你看得到，或者掷给大家看") + (drawer("结束这场冒险", endings, hint="念结局") if going else "")
            + drawer("回到以前", f'<p>走错了一步，点页面最上面的“撤销”。想回得更远：</p><div class="toolbar"><a class="button-link secondary" href="{e(table_path(table.table_id, "steps"))}">看每一步</a></div>', fuller=True)
            + drawer("人和桌子", '<div class="toolbar">' f'<a class="button-link secondary" href="{e(table_path(table.table_id, "access"))}">加入码和邀请</a>'
                   f'<a class="button-link secondary" href="{e(table_path(table.table_id, "recap"))}">回顾</a></div>'
                   + (forms("seat-add", write("player", "加一位玩家", limit=40, needed=True), "加座位", css="form-line", look="secondary") if len(table.heroes) < MAX_HEROES else "")
                   + drawer("删除这张桌子", "<p>进度和加入码都会删掉，不能恢复。</p>" + forms("delete", "", "删除", look="danger", confirm="再点一次就删掉")), hint="加入码、加座位、删除", fuller=True))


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
