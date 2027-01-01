"""A player's page. Built from ``PlayerView`` only, so nothing the DM keeps back can end up here."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.api.dnd.card_page import render_card_tab, render_first_card
from coc_runner.api.dnd.parts import (
    MODE_OPTIONS, Forms, card, drawer, e, lines, more, phrases, pick, pips, prose, record_line, result_card, seat_forms, tag, tick, ticks, write, table_talk,
)
from coc_runner.api.dnd.player_bag import render_bag
from coc_runner.api.dnd.player_fight import able, lent_ticks, powers, render_answers, render_fight, spell_targets
from coc_runner.api.web_app_layout import LiveTable, PageTab, render_desk
from coc_runner.api.web_keeper_page import bar
from coc_runner.dnd.features import PATHS, STYLE_LEVELS, bonus_levels, path_level
from coc_runner.dnd.ground import spread
from coc_runner.dnd.magic import ELEMENTS, FREE, MARKS, QUICK_CASTS, RAISING, RUNNING, facts
from coc_runner.dnd.models import Ask, Hero, Spell
from coc_runner.dnd.play import check_name, passive
from coc_runner.dnd.rules import ABILITIES, EXHAUSTION, SKILLS, STATES, STYLES, read_amount, signed
from coc_runner.dnd.view import PlayerView, Said
from coc_runner.table_address import seat_path, table_path

RECENT = 14
QUICK_DEEDS = (("说话", "我说：“……”"), ("仔细看", "我仔细看看……"), ("悄悄地", "我悄悄地……"), ("帮忙", "我帮……"), ("戒备", "我守着……，留意动静"))


def player_live(view: PlayerView) -> LiveTable:
    me = view.me.hero_id
    said = next((one for one in reversed(view.log) if one.kind == "say"), None)
    news = [(f"said:{said.entry_id}", "主持人说话了")] if said else []
    news += [(f"ask:{ask.ask_id}", f"要你掷{ask_title(ask, view.me)}") for ask in view.asks]
    if view.fight and view.fight.current == me:
        news.append((f"turn:{view.fight.round}", "轮到你了"))
    return LiveTable(changes_href=seat_path(view.table_id, me, "changes"), version=view.version, rejoin_href=table_path(view.table_id, "join"), news=news)


def render_player_body(view: PlayerView, *, rolled: Sequence[str] = ()) -> str:
    me = view.me
    forms = seat_forms(view.table_id, me.hero_id, view.version)
    if not me.made:
        return render_first_card(view, forms)
    top = _plate(view) + _just_rolled(view, rolled) + _asks(view, forms) + _level(view, forms)
    now = _status(view) + (render_fight(view, forms) if view.fight else "") + (
        f'<div class="content-grid keeper-now"><div>{_talk(view, forms)}</div><div>{_state(view, forms)}{_others(view)}</div></div>')
    tabs = [
        PageTab("checks", "检定", _checks(view, forms), icon="dice"),
        *([PageTab("spells", "法术", _spells(view, forms), icon="spell")] if me.spells else []),
        PageTab("bag", "背包", render_bag(view, forms), icon="bag", full_title="背包" if view.shop_rate is None else "背包和商店"),
        PageTab("card", "人物卡", render_card_tab(me, forms, lobby=view.status == "lobby", owner=True, edition=view.edition), icon="card"),
        PageTab("notes", "笔记", _notes(view, forms), icon="note"),
        PageTab("record", "记录", _record(view), icon="log"),
    ]
    return render_desk(top, PageTab("now", "现在", now, len(view.asks), icon="now"), tabs, group_id="player-tabs", label="我的页面", default="checks")


def _just_rolled(view: PlayerView, rolled: Sequence[str]) -> str:
    mine = [one for one in view.log if one.entry_id in rolled]
    if not mine:
        return ""
    first = next((one for one in mine if one.face is not None), mine[0])
    return result_card(first.entry_id, mine[0].text, [one.text for one in mine[1:9]], face=first.face, good=first.good)


def ask_title(ask: Ask, hero: Hero) -> str:
    if ask.kind == "initiative":
        return "先攻"
    if ask.kind == "death":
        return "死亡豁免"
    if ask.kind == "check":
        return f"{check_name(ask.what)}检定"
    if ask.kind == "hit":
        return "要不要挡这一下"
    if ask.kind == "chance":
        return "要不要趁机打一下"
    return f"{ABILITIES[ask.what]}豁免"


def _ask_bonus(ask: Ask, hero: Hero) -> int | None:
    if ask.kind == "death":
        return None
    if ask.kind == "initiative":
        return hero.initiative
    if ask.kind == "check":
        return hero.skill_bonus(ask.what, SKILLS[ask.what][1]) if ask.what in SKILLS else hero.modifier(ask.what)
    return hero.save_bonus(ask.what)


def _roll_extras(hero: Hero, kind: str = "") -> str:
    """Everything that may go into a d20. Without a kind, dice for checks and for saves are both on offer."""
    lent = lent_ticks(hero, *([kind] if kind else ["check", "save"]))
    inspired = tick("inspired", "用掉激励，这次有优势") if hero.inspiration else ""
    return more("优势、劣势、额外加骰", pick("mode", "怎么掷", MODE_OPTIONS) + write("extra", "再加（可以不写）", example="例如 1d4", limit=20)) + lent + inspired


def _asks(view: PlayerView, forms: Forms) -> str:
    blocks = [render_answers(view, forms)]
    for ask in view.asks:
        if ask.kind in {"hit", "chance"}:
            continue
        bonus = _ask_bonus(ask, view.me)
        why = ask.reason or {"initiative": "要开打了，看看谁先动手。", "death": "你倒下了。10 以上算撑住，三次撑住就稳定下来。"}.get(ask.kind, "")
        how = {"advantage": "有优势", "disadvantage": "有劣势"}.get(ask.mode, "")
        title = ask_title(ask, view.me) + (f" {signed(bonus)}" if bonus is not None else "")
        blocks.append(card(f"要你掷：{title}", (f"<p>{e(why)}</p>" if why else "") + (f"<p>{tag(how, 'warn')}</p>" if how else "")
                           + forms("roll", _roll_extras(view.me, ask.kind), "掷骰", hidden={"ask_id": ask.ask_id}, look="large")
                           + (forms("think-again", "", "骰子还没掷，换个做法", look="ghost", css="toolbar") if view.deeds and ask.kind == "check" and not view.fight else ""),
                           css="keeper-next-step"))
    return "".join(blocks)


def _level(view: PlayerView, forms: Forms) -> str:
    me = view.me
    if not me.owed_levels:
        return ""
    new = me.level + 1
    average = me.hit_die // 2 + 1
    raises = ""
    if new in bonus_levels(me.calling):
        options = [(key, f"{name} {me.scores[key]}") for key, name in ABILITIES.items() if me.scores[key] < 20]
        raises = (f'<p>{new} 级可以加两点属性，或者改选一项专长（专长自己写进“特性”，这里就不选）。</p><div class="field-grid">'
                  + pick("raise_1", "加 1 点", options, blank="不加") + pick("raise_2", "再加 1 点", options, blank="不加") + "</div>")
    ways = ""
    known = PATHS.get(me.calling)
    if known and new >= path_level(me.calling, view.edition) and not me.path:
        ways += write("path", "走哪条路（子职业）", known.name, limit=60, hint=f"{known.name}：{known.about}。写别的名字也行，那些能力就自己在人物卡里加。")
    if new >= STYLE_LEVELS.get(me.calling, 99) and not me.style:
        ways += pick("style", "战斗风格", [(name, f"{name}：{note}") for name, note in STYLES.items()], blank="以后再选")
    return card(f"你可以升到 {new} 级了", forms(
        "level", raises + ways + pick("how", "生命上限加多少", (("average", f"取平均：{average}{signed(me.modifier('con'))}"),
                                                ("roll", f"掷 1d{me.hit_die}{signed(me.modifier('con'))}"))), "升级", look="large")
                + '<p class="helper">新的法术位、职业能力、次数和几个常用法术会自动加上。想换法术或者专长，升级后在“人物卡”里改。</p>', css="keeper-next-step")


def _status(view: PlayerView) -> str:
    me = view.me
    if view.status == "lobby":
        return card("等主持人开场", (lines(view.hook, "scene-prose") if view.hook else "")
                    + '<p class="helper">人物卡已经能用了。开场前可以在“人物卡”里随便改，想好这个人为什么会来。</p>')
    if view.ending:
        return card(f"结局：{view.ending.title}", lines(view.ending.text, "scene-prose")
                    + f'<div class="toolbar"><a class="button-link secondary" href="{e(seat_path(view.table_id, me.hero_id, "recap"))}">看这场冒险的回顾</a></div>')
    if me.fate == "dead":
        return card("你的人物死了", "<p>可以继续看着大家。想接着玩的话，和主持人商量换一个新人物，或者想办法把这个人救回来。</p>")
    if me.fate == "stable":
        return card("你昏迷着，不过稳住了", "<p>有人治疗你，或者大家长休之后，你就会醒。</p>")
    return ""


def _plate(view: PlayerView) -> str:
    """Who I am and what I have left. It stands above every tab."""
    me = view.me
    top = me.max_hp + sum(one.hp for one in me.conditions)
    boxes = (f'<div><dt>生命</dt><dd>{me.hp}{f"<small>+{me.temp_hp}</small>" if me.temp_hp else ""}<small>/{top}</small>{bar("life", me.hp, top)}</dd></div>'
             f"<div><dt>护甲</dt><dd>{me.guard}</dd></div><div><dt>速度</dt><dd>{view.pace}</dd></div><div><dt>先攻</dt><dd>{signed(me.initiative)}</dd></div>")
    tags = "".join(tag(one.name + (f" {one.rounds} 轮" if one.rounds else ""), "warn") for one in me.conditions)
    if me.exhaustion:
        tags += tag(f"{EXHAUSTION} {me.exhaustion} 级", "warn")
    if me.inspiration:
        tags += tag("有激励", "success")
    left = "".join(pips(f"{ring}环", slot.left, slot.most) for ring, slot in sorted(me.slots.items()))
    left += "".join(pips(one.name, one.left, one.most) for one in me.resources) + pips(f"生命骰 d{me.hit_die}", me.hit_dice_left, me.level)
    where = f" · {e(view.scene_title)}" if view.scene_title else ""
    return (f'<header class="plate" aria-label="我的状态"><div><h1>{e(me.name)}</h1><p>{e(f"{me.people} {me.calling} {me.level} 级")}{where}</p></div><dl class="stats">{boxes}</dl>'
            f'<div class="plate-more">{f"<p class={chr(34)}pill-row{chr(34)}>{tags}</p>" if tags else ""}<p class="pip-row">{left}</p></div></header>')


def _state(view: PlayerView, forms: Forms) -> str:
    """What is going on with me, and what I can do about it. Nothing is drawn when there is nothing."""
    me = view.me
    shape = f"<p>你现在是<b>{e(me.shape.name)}</b>{f"，这副身体还有 {me.shape.hp}/{me.shape.max_hp} 点生命" if me.shape.max_hp else ""}。</p>" if me.shape else ""
    top = me.max_hp + sum(one.hp for one in me.conditions)
    told = "".join(f"<li><b>{e(name)}</b>：{e(STATES[name])}</li>" for name in dict.fromkeys(me.condition_names) if name in STATES)
    focus = (f"<p>正在专注：<b>{e(me.concentrating)}</b></p>" + forms("let-go", "", "不再专注", look="ghost", css="toolbar")) if me.concentrating else ""
    mine = view.fight is not None and view.fight.current == me.hero_id  # then these buttons are in the fight itself
    use = more("用自己的能力", powers(view, forms)) if able(view) and not mine else ""
    dice = ""
    if view.short_rest and me.hit_dice_left and me.hp < top and me.hp:
        dice = forms("hit-die", "", f"花一颗生命骰恢复（剩 {me.hit_dice_left}）", css="toolbar")
    body = shape + (f'<ul class="meta-list">{told}</ul>' if told else "") + focus + dice + use
    return card("我现在", body, anchor="my-state") if body else ""


def _others(view: PlayerView) -> str:
    rows = "".join(
        f'<li><b>{e(one.name)}</b> <span class="helper">{e(one.about)}{f" · {e(one.state)}" if one.state else ""}</span>'
        + "".join(f" {tag(name, 'warn')}" for name in one.conditions) + (f"<p>{e(one.look)}</p>" if one.look else "") + "</li>"
        for one in view.others)
    return card("同伴", f'<ul class="event-list">{rows}</ul>') if rows else ""


# ---------------------------------------------------------------- talking
def _talk(view: PlayerView, forms: Forms) -> str:
    lately = [one for one in view.log if one.kind != "note"][-RECENT:]
    here = max((place for place, one in enumerate(lately) if one.kind == "scene"), default=0)  # what was read out somewhere else is in the record
    recent = _lines(lately[here:], timed=False)
    waiting = "".join(
        f'<li><div class="preserve-lines">{tag("私下") + " " if deed.private else ""}{e(deed.text)}</div>'
        + forms("take-back", "", "收回", hidden={"deed_id": deed.deed_id}, look="ghost", css="toolbar") + "</li>" for deed in view.deeds)
    told = card("", f'<h2>桌上</h2><ul class="event-list">{recent}</ul><p class="helper"><a href="#record">从头看</a></p>') if recent else ""
    if view.status != "playing" or view.me.fate == "dead":
        return told
    ask = "你做什么，说什么" if view.me.hp > 0 else "你昏过去了，不过可以写写心里闪过的东西"
    act = card(ask, forms("act", phrases("act-text", QUICK_DEEDS if view.me.hp > 0 else ())
                          + prose("text", "写给大家看", rows=3, limit=2000, needed=True, example="我蹲下来看看门缝里有没有光，小声问：“有人吗？”", anchor="act-text")
                          + tick("private", "只让主持人知道"), "说出来", look="large")
               + (f'<h3>主持人还没回应的</h3><ul class="event-list">{waiting}</ul>' if waiting else ""), anchor="act", css="keeper-narration")
    return told + act + table_talk(forms)


def _lines(said: Sequence[Said], *, timed: bool = True) -> str:
    return "".join(record_line(kind=one.kind, name=one.name, text=one.text, at=one.at if timed else "", private=one.private) for one in said)


def _record(view: PlayerView) -> str:
    return card("从头到现在", f'<ul class="event-list">{_lines(view.log)}</ul>'
                + f'<div class="toolbar"><a class="button-link secondary" href="{e(seat_path(view.table_id, view.me.hero_id, "recap"))}">打开可以打印的回顾</a></div>'
                if view.log else '<p class="empty">还没有开始。</p>')


# ---------------------------------------------------------------- checks, spells, bag, notes
def _checks(view: PlayerView, forms: Forms) -> str:
    """Every number is a button once the game is on: the list is the menu."""
    me, live = view.me, view.status == "playing"

    def press(what: str, label: str, bonus: int) -> str:
        if not live:
            return f"<b>{signed(bonus)}</b>"
        return f'<button class="button-button ghost bonus" type="submit" name="what" value="{e(what)}" aria-label="掷{e(label)}">{signed(bonus)}</button>'

    rows = "".join(
        f'<li><span>{e(name)}<small> {ABILITIES[ability]}{"　熟练" if me.skills.get(key) == 1 else "　专精" if me.skills.get(key) == 2 else ""}</small></span>'
        f"{press(key, f'{name}检定', me.skill_bonus(key, ability))}</li>" for key, (name, ability) in SKILLS.items())
    abilities = "".join(f"<tr><th>{name}</th><td>{me.scores[key]}</td><td>{press(key, f'{name}检定', me.modifier(key))}</td>"
                        f"<td>{press(f'save:{key}', f'{name}豁免', me.save_bonus(key))}{' 熟练' if key in me.saves else ''}</td></tr>" for key, name in ABILITIES.items())
    told = '<p class="helper">点数字就掷。主持人要你掷的时候，按钮会直接出现在页面最上面。</p>' + _roll_extras(me) if live else ""
    body = (told + f'<div class="content-grid"><div><h2>技能</h2><ul class="score-list">{rows}</ul></div><div><h2>属性和豁免</h2>'
            f'<table class="ability-table"><thead><tr><th>属性</th><th>数值</th><th>检定</th><th>豁免</th></tr></thead><tbody>{abilities}</tbody></table>'
            f'<p class="helper">熟练加值 {signed(me.proficiency)} · 被动察觉 {passive(me, "perception")}</p></div></div>')
    dice = card("只掷骰子", forms("dice", write("dice", "骰子", "1d20", needed=True, limit=40), "掷", css="form-line")) if live else ""
    return card("", forms("check", body, css="check-list") if live else body) + dice


def spell_line(spell: Spell, hero: Hero) -> str:
    dice = str(read_amount(spell.dice)) if spell.dice else ""
    if spell.grows == "dice" and dice:
        dice = str(read_amount(spell.dice).times(1 + sum(hero.level >= mark for mark in (5, 11, 17))))
    how = {"attack": f"命中 {signed(hero.spell_hit)}", "save": f"{ABILITIES.get(spell.save, '')}豁免 DC {hero.spell_dc}", "heal": "治疗", "hit": "必中"}.get(spell.how, "")
    lasts = "" if not spell.rounds else f"{spell.rounds} 轮" if spell.rounds < 10 else f"{spell.rounds // 10} 分钟" if spell.rounds < 600 else "一小时"
    known = [spell.cast, spell.reach, how, f"{dice}{signed(hero.modifier(hero.spell_ability or 'int')) if spell.add_ability and dice else ''} {spell.kind}".strip(),
             "专注" if spell.concentration else "", spell.condition, lasts, "能当仪式" if spell.ritual else ""]
    return " · ".join(one for one in known if one)


def _spells(view: PlayerView, forms: Forms) -> str:
    me = view.me
    slots = "　".join(f"{ring} 环 {slot.left}/{slot.most}" for ring, slot in sorted(me.slots.items()))
    head = f'<p class="helper">法术命中 {signed(me.spell_hit)} · 豁免 DC {me.spell_dc}{f" · 法术位　{e(slots)}" if slots else ""}</p>'
    known = [facts(one, view.edition) for one in me.spells]
    if able(view):
        head += "".join(_running(view, forms, one) for one in known if one.name in me.running)
    groups = []
    for level in sorted({one.level for one in known}):
        rows = "".join(_spell(view, forms, one) for one in known if one.level == level)
        groups.append(f"<h3>{'戏法' if not level else f'{level} 环'}</h3>{rows}")
    return card("法术", head + "".join(groups) + '<p class="helper"><a href="#card">在人物卡里加减法术</a></p>')


def _running(view: PlayerView, forms: Forms, spell: Spell) -> str:
    """A spell that goes on, and may be used again without a slot."""
    cost = RUNNING.get(spell.name, "动作")
    words = "它倒下了，换一个目标" if spell.name in MARKS else "再用一次"
    return (f'<div class="running"><h3>{e(spell.name)}还在 {tag(cost or "不花动作", "success")}</h3>'
            + forms("cast", _aim(view, spell), words, hidden={"spell_id": spell.spell_id, "again": 1}) + "</div>")


def _aim(view: PlayerView, spell: Spell) -> str:
    """Whom it is for. On a map, everybody close to one of them can be caught at once."""
    if spell.how == "effect" and not spell.condition and spell.name not in RAISING:
        return ""
    people = spell_targets(view, spell.name, spell.how)
    if not people:
        return ""
    wide = spread(spell.reach)
    aim = pick("around", f"一片地方：{wide} 尺以内的都算", people, blank="不用，自己勾") if wide and view.fight and view.fight.ground else ""
    if spell.how == "effect" or spell.name in MARKS:
        legend = "对谁（不勾就是自己）" if spell.name not in MARKS and spell.name not in RAISING else "对谁"
    else:
        legend = "对谁"
    return aim + ticks("target_", legend, people)


def _spell(view: PlayerView, forms: Forms, spell: Spell) -> str:
    me = view.me
    body = (f"<p>{e(spell.note)}</p>" if spell.note else "") + (f'<p class="helper">每高一环多 {e(spell.more)}</p>' if spell.more else "")
    rings = [(str(ring), f"{ring} 环（剩 {slot.left}）") for ring, slot in sorted(me.slots.items()) if ring >= spell.level and slot.left]
    slow = view.fight is not None and spell.cast not in QUICK_CASTS
    if not able(view):
        return drawer(spell.name, body, hint=spell_line(spell, me))
    if slow:
        body += f'<p class="helper">要念 {e(spell.cast)}，打架的时候来不及。</p>'
    elif spell.name in RAISING and not spell_targets(view, spell.name, spell.how):
        body += '<p class="helper">现在没有死去的同伴。</p>'
    else:
        slots = (pick("ring", "用几环的法术位", [*rings, (str(FREE), "不花法术位（卷轴、法杖）")]) if spell.level else "") + _aim(view, spell)
        if not rings and spell.level:
            body += '<p class="helper">法术位用完了，休息后恢复。</p>'
        slots += pick("element", "哪种伤害", [(one, one) for one in ELEMENTS[spell.name]], spell.kind) if spell.name in ELEMENTS else ""
        if spell.how == "attack":
            slots += lent_ticks(me, "attack") + (tick("inspired", "用掉激励，这次有优势") if me.inspiration else "")
            slots += more("优势、额外加骰", pick("mode", "怎么掷", MODE_OPTIONS) + write("extra", "命中再加", example="例如 1d4", limit=20))
        if spell.ritual and not view.fight:
            slots += tick("ritual", "当仪式慢慢施放", hint="多花十分钟，不用法术位。")
        body += forms("cast", slots, "施放", hidden={"spell_id": spell.spell_id})
    return drawer(spell.name, body, hint=spell_line(spell, me))


def _notes(view: PlayerView, forms: Forms) -> str:
    return card("我的笔记", '<p class="helper">只有你看得到，主持人撤销一步也不会动它。</p>'
                + forms("notes", prose("notes", "记点什么", view.me.notes, rows=12), "存下"))
