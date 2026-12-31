"""A player's page. Built from ``PlayerView`` only, so nothing the DM keeps back can end up here."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.api.dnd.card_page import render_card_tab, render_first_card
from coc_runner.api.dnd.parts import (
    MODE_OPTIONS, Forms, card, count, drawer, e, lines, more, pick, prose, record_line, result_card, seat_forms, tag, tick, ticks, write,
)
from coc_runner.api.web_app_layout import LiveTable, PageTab, render_tabs
from coc_runner.dnd.models import Ask, Hero, Spell
from coc_runner.dnd.play import QUICK_ACTIONS, check_name, passive
from coc_runner.dnd.cards import BONUS_LEVELS
from coc_runner.dnd.rules import ABILITIES, CONDITIONS, EXHAUSTION, HELPLESS, SKILLS, read_amount, signed
from coc_runner.dnd.view import PlayerView, Said, Seen
from coc_runner.table_address import seat_path, table_path

RECENT = 14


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
    sheet = f"{me.people} {me.calling} {me.level} 级"
    head = f"""
      <section class="page-head"><h1>{e(me.name)}</h1>
        <p>{e(sheet)} · {e(view.title)}{f" · {e(view.scene_title)}" if view.scene_title else ""}</p></section>"""
    top = _just_rolled(view, rolled) + _asks(view, forms) + _level(view, forms)
    side = _vitals(view, forms) + _others(view)
    now = _status(view) + (_fight(view, forms) if view.fight else "") + _talk(view, forms)
    tabs = render_tabs([
        PageTab("now", "现在", f'<div class="content-grid"><div>{now}</div><aside>{side}</aside></div>', len(view.asks)),
        PageTab("checks", "检定", _checks(view, forms)),
        *([PageTab("spells", "法术", _spells(view, forms))] if me.spells else []),
        PageTab("bag", "背包", _bag(view, forms)),
        PageTab("card", "人物卡", render_card_tab(me, forms, lobby=view.status == "lobby", owner=True)),
        PageTab("notes", "笔记", _notes(view, forms)),
        PageTab("record", "记录", _record(view)),
    ], group_id="player-tabs", label="我的页面", default="now")
    return head + top + tabs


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
    return f"{ABILITIES[ask.what]}豁免"


def _ask_bonus(ask: Ask, hero: Hero) -> int | None:
    if ask.kind == "death":
        return None
    if ask.kind == "initiative":
        return hero.initiative
    if ask.kind == "check":
        return hero.skill_bonus(ask.what, SKILLS[ask.what][1]) if ask.what in SKILLS else hero.modifier(ask.what)
    return hero.save_bonus(ask.what)


def _roll_extras(hero: Hero, *, mode: str = "normal") -> str:
    inspired = tick("inspired", "用掉激励，这次有优势") if hero.inspiration else ""
    return more("优势、劣势、额外加骰", pick("mode", "怎么掷", MODE_OPTIONS, mode) + write("extra", "再加（可以不写）", example="例如 1d4", limit=20)) + inspired


def _asks(view: PlayerView, forms: Forms) -> str:
    blocks = []
    for ask in view.asks:
        bonus = _ask_bonus(ask, view.me)
        why = ask.reason or {"initiative": "要开打了，看看谁先动手。", "death": "你倒下了。10 以上算撑住，三次撑住就稳定下来。"}.get(ask.kind, "")
        how = {"advantage": "有优势", "disadvantage": "有劣势"}.get(ask.mode, "")
        title = ask_title(ask, view.me) + (f" {signed(bonus)}" if bonus is not None else "")
        blocks.append(card(f"要你掷：{title}", (f"<p>{e(why)}</p>" if why else "") + (f"<p>{tag(how, 'warn')}</p>" if how else "")
                           + forms("roll", _roll_extras(view.me), "掷骰", hidden={"ask_id": ask.ask_id}, look="large"), css="keeper-next-step"))
    return "".join(blocks)


def _level(view: PlayerView, forms: Forms) -> str:
    me = view.me
    if not me.owed_levels:
        return ""
    new = me.level + 1
    average = me.hit_die // 2 + 1
    raises = ""
    if new in BONUS_LEVELS:
        options = [(key, f"{name} {me.scores[key]}") for key, name in ABILITIES.items() if me.scores[key] < 20]
        raises = (f'<p>{new} 级可以加两点属性，或者改选一项专长（专长自己写进“特性”，这里就不选）。</p><div class="field-grid">'
                  + pick("raise_1", "加 1 点", options, blank="不加") + pick("raise_2", "再加 1 点", options, blank="不加") + "</div>")
    return card(f"你可以升到 {new} 级了", forms(
        "level", raises + pick("how", "生命上限加多少", (("average", f"取平均：{average}{signed(me.modifier('con'))}"),
                                                ("roll", f"掷 1d{me.hit_die}{signed(me.modifier('con'))}"))), "升级", look="large")
                + '<p class="helper">新的法术位、职业特性和计数会自动加上。法术和子职业的能力，升级后在“人物卡”里自己选。</p>', css="keeper-next-step")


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


def _vitals(view: PlayerView, forms: Forms) -> str:
    me = view.me
    temp = f"<small>+{me.temp_hp}</small>" if me.temp_hp else ""
    boxes = (f"<div><dt>生命</dt><dd>{me.hp}{temp}<small>/{me.max_hp}</small></dd></div><div><dt>护甲等级</dt><dd>{me.ac}</dd></div>"
             f"<div><dt>速度</dt><dd>{me.speed}<small> 尺</small></dd></div><div><dt>先攻</dt><dd>{signed(me.initiative)}</dd></div>")
    tags = "".join(tag(one.name + (f" {one.rounds} 轮" if one.rounds else ""), "warn") for one in me.conditions)
    if me.exhaustion:
        tags += tag(f"{EXHAUSTION} {me.exhaustion} 级", "warn")
    if me.inspiration:
        tags += tag("有激励", "success")
    told = "".join(f"<li><b>{e(name)}</b>：{e(CONDITIONS[name])}</li>" for name in me.condition_names if name in CONDITIONS)
    focus = (f"<p>正在专注：<b>{e(me.concentrating)}</b></p>" + forms("let-go", "", "不再专注", look="ghost", css="toolbar")) if me.concentrating else ""
    slots = "".join(f"<li><span>{ring} 环法术位</span><b>{slot.left}</b><small>/{slot.most}</small></li>" for ring, slot in sorted(me.slots.items()))
    counters = "".join(f"<li><span>{e(one.name)}</span><b>{one.left}</b><small>/{one.most}</small></li>" for one in me.resources)
    use = ""
    left = [one for one in me.resources if one.left]
    if left and view.status == "playing":
        people = [(me.hero_id, "自己"), *((one.who, one.name) for one in view.others)]
        healing = next((one for one in left if one.name == "圣疗"), None)
        use = more("用掉一次", forms("use", pick("resource_id", "用什么", [(one.resource_id, f"{one.name}（剩 {one.left}）") for one in left])
                                + count("count", "用几点", 1, low=1, high=200)
                                + (pick("target", "给谁", people, when=f"resource_id={healing.resource_id}") if healing else ""), "用"))
    dice = ""
    if view.short_rest and me.hit_dice_left and me.hp < me.max_hp and me.hp:
        dice = forms("hit-die", "", f"花一颗生命骰恢复（剩 {me.hit_dice_left}）", css="toolbar")
    extra = f'<ul class="score-list">{slots}{counters}<li><span>生命骰 d{me.hit_die}</span><b>{me.hit_dice_left}</b><small>/{me.level}</small></li></ul>'
    states = f'<p class="pill-row">{tags}</p>' if tags else ""
    return card("", f'<div class="vitals"><dl>{boxes}</dl>{states}</div>' + (f'<ul class="meta-list">{told}</ul>' if told else "") + focus + extra + dice + use,
                anchor="my-numbers")


def _others(view: PlayerView) -> str:
    rows = "".join(
        f'<li><b>{e(one.name)}</b> <span class="helper">{e(one.about)}{f" · {e(one.state)}" if one.state else ""}</span>'
        + "".join(f" {tag(name, 'warn')}" for name in one.conditions) + (f"<p>{e(one.look)}</p>" if one.look else "") + "</li>"
        for one in view.others)
    return card("同伴", f'<ul class="event-list">{rows}</ul>') if rows else ""


# ---------------------------------------------------------------- the fight
def _order(order: Sequence[Seen], current: str, me: str) -> str:
    rows = "".join(
        f'<li{" aria-current=true" if one.who == current else ""}><b>{e(one.name)}{"（你）" if one.who == me else ""}</b><span>{e(one.state)}</span>'
        + "".join(tag(name, "warn") for name in one.conditions) + "</li>" for one in order)
    return f'<ol class="turn-order">{rows}</ol>'


def _targets(view: PlayerView, *, allies: bool = False) -> list[tuple[str, str]]:
    foes = [(one.who, f"{one.name}（{one.state}）") for one in view.foes if not one.down and one.kind == "foe"]
    friends = [(view.me.hero_id, f"自己（生命 {view.me.hp}/{view.me.max_hp}）"), *((one.who, f"{one.name}（{one.state}）") for one in view.others),
               *((one.who, f"{one.name}（{one.state}）") for one in view.foes if one.kind == "friend")]
    return friends + foes if allies else foes + friends


def _able(view: PlayerView) -> bool:
    return view.status == "playing" and view.me.hp > 0 and not HELPLESS & set(view.me.condition_names)


def _fight(view: PlayerView, forms: Forms) -> str:
    fight = view.fight
    assert fight is not None
    if not fight.round:
        waiting = f"<p>还在等：{e('、'.join(view.waiting))}</p>" if view.waiting else ""
        return card("要打起来了", f"<p>先掷先攻，看谁先动手。</p>{waiting}", css="fight")
    mine = fight.current == view.me.hero_id
    whose = next((one.name for one in fight.order if one.who == fight.current), "")
    head = "轮到你了" if mine else f"{whose}的回合" if whose else "有什么在暗处动了动"
    body = _order(fight.order, fight.current, view.me.hero_id)
    if mine:
        spent = "".join(tag(f"用过{one}") for one in fight.spent)
        body += f'<p class="helper">一轮可以移动 {view.me.speed} 尺，做一个动作，有合适的能力时再加一个附赠动作。{spent}</p>'
    if _able(view):
        may = mine or not fight.reacted
        title = "攻击" if mine else "用反应攻击（例如敌人从你身边走开）"
        if may:
            body += _attack(view, forms) if mine else more(title, _attack(view, forms))
        if mine:
            body += more("不攻击，做别的", forms("quick", pick("what", "做什么", [(key, key) for key in QUICK_ACTIONS]) + tick("bonus", "用附赠动作做"), "就这么做"))
            if view.me.spells:
                body += '<p><a href="#spells">施放法术</a> · <a href="#bag">用背包里的东西</a></p>'
    if mine:
        body += forms("end-turn", "", "我这一轮结束了", look="secondary", css="toolbar")
    return card(f"第 {fight.round} 轮 · {head}", body, css="fight" + (" fight-now" if mine else ""), anchor="fight")


def _attack(view: PlayerView, forms: Forms) -> str:
    me, targets = view.me, _targets(view)
    if not me.attacks or not targets:
        return '<p class="helper">人物卡里还没有武器。</p>' if not me.attacks else ""
    weapons = []
    for one in me.attacks:
        harm = read_amount(one.dice).flat + one.bonus + (me.modifier(one.ability) if one.add_ability else 0)
        dice = str(read_amount(one.dice)).split("+")[0].split("-")[0]
        weapons.append((one.attack_id, f"{one.name}　命中 {signed(me.attack_bonus(one))}　伤害 {dice}{signed(harm) if harm else ''} {one.kind}　{one.reach}"))
    two = [one.attack_id for one in me.attacks if one.both_hands]
    grip = f'<div data-when="attack_id={"|".join(two)}">{tick("both_hands", "双手握着打")}</div>' if two else ""
    extras = more("优势、加骰、附赠动作", pick("mode", "怎么掷", MODE_OPTIONS) + write("extra_hit", "命中再加", example="例如 1d4", limit=20)
                  + write("extra_damage", "伤害再加", example="例如偷袭 1d6", limit=20) + tick("bonus", "这一下用附赠动作"))
    return forms("attack", pick("attack_id", "用什么", weapons) + pick("target", "打谁", targets) + grip + extras
                 + (tick("inspired", "用掉激励，这次有优势") if me.inspiration else ""), "攻击", anchor="attack")


# ---------------------------------------------------------------- talking
def _talk(view: PlayerView, forms: Forms) -> str:
    recent = _lines([one for one in view.log if one.kind != "note"][-RECENT:], timed=False)
    waiting = "".join(
        f'<li><div class="preserve-lines">{tag("私下") + " " if deed.private else ""}{e(deed.text)}</div>'
        + forms("take-back", "", "收回", hidden={"deed_id": deed.deed_id}, look="ghost", css="toolbar") + "</li>" for deed in view.deeds)
    told = card("", f'<h2>桌上</h2><ul class="event-list">{recent}</ul><p class="helper"><a href="#record">从头看</a></p>') if recent else ""
    if view.status != "playing" or view.me.fate == "dead":
        return told
    ask = "你做什么，说什么" if view.me.hp > 0 else "你昏过去了，不过可以写写心里闪过的东西"
    act = card(ask, forms("act", prose("text", "写给大家看", rows=3, limit=2000, needed=True, example="我蹲下来看看门缝里有没有光，小声问：“有人吗？”")
                          + tick("private", "只让主持人知道"), "说出来", look="large")
               + (f'<h3>主持人还没回应的</h3><ul class="event-list">{waiting}</ul>' if waiting else ""), anchor="act", css="keeper-narration")
    return told + act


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


def spell_facts(spell: Spell, hero: Hero) -> str:
    dice = str(read_amount(spell.dice)) if spell.dice else ""
    if spell.grows == "dice" and dice:
        dice = str(read_amount(spell.dice).times(1 + sum(hero.level >= mark for mark in (5, 11, 17))))
    how = {"attack": f"命中 {signed(hero.spell_hit)}", "save": f"{ABILITIES.get(spell.save, '')}豁免 DC {hero.spell_dc}", "heal": "治疗", "hit": "必中",
           "effect": ""}[spell.how]
    facts = [spell.cast, spell.reach, how, f"{dice}{signed(hero.modifier(hero.spell_ability or 'int')) if spell.add_ability and dice else ''} {spell.kind}".strip(),
             "专注" if spell.concentration else "", spell.condition]
    return " · ".join(one for one in facts if one)


def _spells(view: PlayerView, forms: Forms) -> str:
    me = view.me
    slots = "　".join(f"{ring} 环 {slot.left}/{slot.most}" for ring, slot in sorted(me.slots.items()))
    head = f'<p class="helper">法术命中 {signed(me.spell_hit)} · 豁免 DC {me.spell_dc}{f" · 法术位　{e(slots)}" if slots else ""}</p>'
    groups = []
    for level in sorted({one.level for one in me.spells}):
        rows = "".join(_spell(view, forms, one) for one in me.spells if one.level == level)
        groups.append(f"<h3>{'戏法' if not level else f'{level} 环'}</h3>{rows}")
    return card("法术", head + "".join(groups) + '<p class="helper"><a href="#card">在人物卡里加减法术</a></p>')


def _spell(view: PlayerView, forms: Forms, spell: Spell) -> str:
    me = view.me
    body = (f"<p>{e(spell.note)}</p>" if spell.note else "") + (f'<p class="helper">每高一环多 {e(spell.more)}</p>' if spell.more else "")
    rings = [(str(ring), f"{ring} 环（剩 {slot.left}）") for ring, slot in sorted(me.slots.items()) if ring >= spell.level and slot.left]
    if _able(view):
        if spell.level and not rings:
            body += '<p class="helper">没有能用的法术位了，休息后恢复。</p>'
        else:
            aim = ticks("target_", "对谁", _targets(view, allies=spell.how == "heal"), on=()) if spell.how != "effect" else ""
            fields = (pick("ring", "用几环的法术位", rings) if spell.level and len(rings) > 1 else "") + aim
            if spell.how == "attack":
                fields += more("优势、额外加骰", pick("mode", "怎么掷", MODE_OPTIONS) + write("extra", "命中再加", example="例如 1d4", limit=20))
            if spell.level and not view.fight:
                fields += tick("ritual", "当仪式慢慢施放", hint="多花十分钟，不用法术位。只有能当仪式放的法术可以。") if spell.how == "effect" else ""
            hidden = {"spell_id": spell.spell_id, **({"ring": rings[0][0]} if spell.level and len(rings) == 1 else {})}
            body += forms("cast", fields, "施放", hidden=hidden)
    return drawer(spell.name, body, hint=spell_facts(spell, me))


def _bag(view: PlayerView, forms: Forms) -> str:
    me = view.me
    others = [(one.who, one.name) for one in view.others]
    rows = ""
    for item in me.items:
        use = forms("item-use", "", "用掉一个", hidden={"item_id": item.item_id}, look="ghost", css="toolbar") if view.status == "playing" and me.fate == "up" else ""
        drop = forms("item-drop", "", "丢掉", hidden={"item_id": item.item_id}, look="danger", css="toolbar", confirm="再点一次就丢掉")
        give = forms("item-give", pick("to", "给谁", others) + (count("count", "几个", 1, low=1, high=item.count) if item.count > 1 else ""), "给出去",
                     hidden={"item_id": item.item_id}, css="form-line") if others else ""
        rows += drawer(item.name + (f" ×{item.count}" if item.count > 1 else ""), f'<div class="toolbar">{use}{drop}</div>{give}', hint=item.note)
    coins = (f'<p>金币 <b>{me.gold}</b>　银币 <b>{me.silver}</b>　铜币 <b>{me.copper}</b></p>'
             + more("改钱数", forms("coins", f'<div class="field-grid small">{count("gold", "金币", me.gold, high=999999)}{count("silver", "银币", me.silver, high=999999)}'
                                             f'{count("copper", "铜币", me.copper, high=999999)}</div>', "记下")))
    add = forms("item-add", '<div class="field-grid">' + write("name", "东西", needed=True, limit=40) + count("count", "几个", 1, low=1)
                + write("note", "说明（可以不写）") + "</div>", "放进背包")
    return card("钱", coins) + card("背包", (rows or '<p class="empty">还是空的。</p>') + "<h3>加一样</h3>" + add)


def _notes(view: PlayerView, forms: Forms) -> str:
    return card("我的笔记", '<p class="helper">只有你看得到，主持人撤销一步也不会动它。</p>'
                + forms("notes", prose("notes", "记点什么", view.me.notes, rows=12), "存下"))
