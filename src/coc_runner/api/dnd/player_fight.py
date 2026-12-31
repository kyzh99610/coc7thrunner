"""The player's part of a fight: whose turn it is, the map, blows, actions, and the powers of the card."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.api.dnd.map_page import Token, key, render_map
from coc_runner.api.dnd.parts import MODE_OPTIONS, Forms, card, count, e, more, pick, tag, tick, ticks, write
from coc_runner.dnd.core import Core
from coc_runner.dnd.features import martial_die
from coc_runner.dnd.magic import RAISING
from coc_runner.dnd.models import Attack, Hero, Resource
from coc_runner.dnd.play import AT_FOES, AT_FRIENDS, QUICK_ACTIONS
from coc_runner.dnd.powers import CHOICES, ONE_FRIEND, SLOT_PRICE, channels
from coc_runner.dnd.rules import HELPLESS, WEAPONS, rating, read_amount, signed
from coc_runner.dnd.gear import plain
from coc_runner.dnd.view import FightSeen, PlayerView, Seen

_ACTION_WORDS = {"闪避": "闪避：打你的都有劣势", "撤离": "撤离：走开时不挨打", "冲刺": "冲刺：多走一倍", "帮忙": "帮忙：同伴下一次有优势，或者把人摇醒", "躲藏": "躲藏",
                 "擒抱": "擒抱：抓住一个敌人", "推倒": "推倒：让一个敌人倒地", "急救": "急救：稳住倒下的同伴", "挣脱": "挣脱：从抓住你的东西里出来", "站起来": "站起来：花一半速度",
                 "准备": "准备：等一个时机再动手", "找东西": "找东西"}
_ALONE = frozenset({"回气", "狂暴", "动作如潮", "先天术法", "浑身是胆", "不知疲倦", "奥术回想", "自然恢复", "术法恢复", "魔力诡诈", "宗主厚赐"})


# ---------------------------------------------------------------- who is there
def able(view: PlayerView) -> bool:
    return view.status == "playing" and view.me.hp > 0 and not HELPLESS & set(view.me.condition_names)


def _said(one: Seen) -> str:
    return f"{one.name}（{one.state}{f'，{one.gap} 尺外' if one.gap is not None else ''}）"


def friends(view: PlayerView, *, me: bool = True, dead: bool = False) -> list[tuple[str, str]]:
    own = [(view.me.hero_id, f"自己（生命 {view.me.hp}/{view.me.max_hp}）")] if me else []
    return own + [(one.who, _said(one)) for one in (*view.others, *(one for one in view.foes if one.kind == "friend" and not one.down)) if one.dead == dead]


def foes(view: PlayerView) -> list[tuple[str, str]]:
    there = [one for one in view.foes if not one.down and one.kind == "foe"]
    return [(one.who, _said(one)) for one in sorted(there, key=lambda one: one.gap or 0)]


def spell_targets(view: PlayerView, spell_name: str, how: str) -> list[tuple[str, str]]:
    if spell_name in RAISING:
        return friends(view, me=False, dead=True)
    kind = how in {"heal", "effect"}
    return friends(view) + foes(view) if kind else foes(view) + friends(view)


def lent_ticks(me: Hero, *kinds: str) -> str:
    """Dice that friends gave, for the rolls they may go into."""
    dice = {one.name: one.dice for one in me.conditions}
    names = dict.fromkeys(name for kind in kinds for name in Core.lent(me, kind))
    return "".join(tick(f"lent_{name}", f"加上{name}的 {dice[name]}") for name in names)


# ---------------------------------------------------------------- the fight
def _order(order: Sequence[Seen], current: str, me: str) -> str:
    rows = "".join(
        f'<li data-aim="{e(one.who)}"{" aria-current=true" if one.who == current else ""}><b>{e(one.name)}{"（你）" if one.who == me else ""}</b><span>{e(one.state)}</span>'
        + "".join(tag(name, "warn") for name in one.conditions) + "</li>" for one in order)
    return f'<ol class="turn-order">{rows}</ol>'


def render_fight(view: PlayerView, forms: Forms) -> str:
    fight = view.fight
    assert fight is not None
    if not fight.round:
        waiting = f"<p>还在等：{e('、'.join(view.waiting))}</p>" if view.waiting else ""
        return card("要打起来了", f"<p>先掷先攻，看谁先动手。</p>{waiting}", css="fight", anchor="fight")
    mine = fight.current == view.me.hero_id
    whose = next((one.name for one in fight.order if one.who == fight.current), "")
    head = "轮到你了" if mine else f"{whose}的回合" if whose else "有什么在暗处动了动"
    order, drawn, body = _order(fight.order, fight.current, view.me.hero_id) + (_left(view, fight) if mine else ""), _map(view, forms, fight, mine), ""
    if able(view):
        if mine:
            body += _attack(view, forms, fight) + _actions(view, forms) + _own_powers(view, forms)
            body += "<p>" + ('<a href="#spells">施放法术</a> · ' if view.me.spells else "") + '<a href="#bag">用背包里的东西</a></p>'
        elif not fight.reacted:
            body += more("用反应攻击", '<p class="helper">敌人从你身边走开，或者你准备好的时机到了，就可以打一下。一轮一次。</p>' + _attack(view, forms, fight))
    if mine:
        body += forms("end-turn", "", "我这一轮结束了", look="secondary", css="toolbar")
    body = order + (f'<div class="fight-grid"><div>{drawn}</div><div>{body}</div></div>' if drawn and body else drawn + body)
    return card(f"第 {fight.round} 轮 · {head}", body, css="fight" + (" fight-now" if mine else ""), anchor="fight")


def _left(view: PlayerView, fight: FightSeen) -> str:
    """What this turn still holds."""
    actions = fight.actions - fight.spent.count("动作")
    parts = [f"这次攻击还能打 {fight.swings} 下"] if fight.swings else []
    parts += [f"还能再打 {fight.extra} 拳"] if fight.extra else []
    walk = f"还能走 {fight.ground.left} 尺" if fight.ground else f"能走 {view.pace} 尺"
    told = [tag(f"动作 {actions}" if actions > 0 else "动作用完了", "success" if actions > 0 else ""), tag("附赠动作" if "附赠动作" not in fight.spent else "附赠动作用过了", "success" if "附赠动作" not in fight.spent else ""),
            tag("反应" if not fight.reacted else "反应用过了", "success" if not fight.reacted else ""), tag(walk, "success" if view.pace else "")]
    return f'<p class="pill-row">{"".join(told)}{"".join(tag(one, "warn") for one in parts)}</p>'


def _map(view: PlayerView, forms: Forms, fight: FightSeen, mine: bool) -> str:
    ground = fight.ground
    if ground is None:
        return ""
    sides = {view.me.hero_id: "me"}
    people = {one.who: one for one in (*fight.order, *view.others, *view.foes)}
    tokens = [Token(who, people[who].name if who in people else view.me.name, sides.get(who, people[who].kind if who in people else "me"),
                    people[who].down if who in people else False, who == fight.current) for who in ground.spots if who in people or who == view.me.hero_id]
    can = mine and able(view)
    reach = {spot: f"走 {cost} 尺" for spot, cost in ground.ways.items()} if can else {}
    if can and ground.leap:
        here = ground.spots.get(view.me.hero_id, "0,0")
        left, top = map(int, here.split(","))
        taken = {*ground.walls, *ground.spots.values()}
        reach = {f"{across},{down}": "一下子到这里" for across in range(ground.wide) for down in range(ground.high)
                 if max(abs(across - left), abs(down - top)) * 5 <= ground.leap and f"{across},{down}" not in taken}
    drawn = render_map(wide=ground.wide, high=ground.high, walls=ground.walls, rough=ground.rough, spots=ground.spots, tokens=tokens, open_squares=reach)
    told = '<p class="helper">点亮着的格子走过去，一格 5 尺。深色是墙，斜纹难走，花双倍。</p>' if reach else ""
    return (forms("step", told + drawn, css="map-form") if reach else drawn) + key(tokens)


# ---------------------------------------------------------------- blows
def _attack(view: PlayerView, forms: Forms, fight: FightSeen | None) -> str:
    me, targets = view.me, foes(view) + friends(view, me=False)
    if me.shape:
        weapons = [(f"shape:{place}", f"{one.name}　命中 {signed(one.hit)}　伤害 {one.dice} {one.kind}　{one.reach}") for place, one in enumerate(me.shape.attacks)]
    else:
        weapons = [(one.attack_id, _weapon(me, one)) for one in me.attacks]
    if not weapons or not targets:
        return '<p class="helper">人物卡里还没有武器。</p>' if not weapons else ""
    fields = pick("attack_id", "用什么", weapons) + pick("target", "打谁", targets, aims=True, hint="点出手顺序里的名字，或者地图上的棋子，也能选。" if fight else "")
    if not me.shape:
        fields += _weapon_ticks(view, fight)
    fields += lent_ticks(me, "attack") + (tick("inspired", "用掉激励，这次有优势") if me.inspiration else "")
    fields += more("优势、加骰、附赠动作", pick("mode", "怎么掷", MODE_OPTIONS) + write("extra_hit", "命中再加", example="例如 1d4", limit=20)
                   + write("extra_damage", "伤害再加", example="例如 1d6", limit=20) + tick("bonus", "这一下用附赠动作", hint="例如武艺、长柄武器专长")
                   + (tick("anywhere", "够得着，不管地图上的距离") if fight and fight.ground else ""))
    return forms("attack", fields, "攻击", anchor="attack")


def harm(me: Hero, one: Attack) -> str:
    """What a blow does, with everything that is always added."""
    dice, flat = read_amount(one.dice), one.bonus + (me.modifier(one.ability) if one.add_ability else 0)
    bare = str(dice).split("+")[0].split("-")[0]
    return f"{bare}{signed(dice.flat + flat) if dice.flat + flat else ''} {one.kind}"


def _weapon(me: Hero, one: Attack) -> str:
    left = next((item.count for item in me.items if item.name == one.ammo), None) if one.ammo else None
    arrows = f"　还有 {left} 支" if left is not None else ""
    return f"{one.name}　命中 {signed(me.attack_bonus(one))}　伤害 {harm(me, one)}　{one.reach}{arrows}"


def _weapon_ticks(view: PlayerView, fight: FightSeen | None) -> str:
    me, found = view.me, ""
    two = [one.attack_id for one in me.attacks if one.both_hands]
    if two and not me.shield:
        found += f'<div data-when="attack_id={"|".join(two)}">{tick("both_hands", "双手握着打")}</div>'
    light = [one for one in me.attacks if one.light or (known := WEAPONS.get(plain(one.name)[0])) and known.light]
    if len(light) > 1 and not me.shield:
        found += tick("offhand", "副手的一下（附赠动作，伤害不加属性）")
    if me.knows("鲁莽攻击"):
        found += tick("reckless", "鲁莽攻击：有优势，别人打你也有优势")
    if me.knows("偷袭") and not (fight and fight.ground):
        found += tick("flank", "有同伴贴着它，算上偷袭", hint="有优势的时候自动算，不用勾")
    if me.knows("至圣斩") and (rings := [(ring, slot.left) for ring, slot in sorted(me.slots.items()) if slot.left]):
        options = [*((str(ring), f"打中就用 {ring} 环（剩 {left}）") for ring, left in rings), *((f"c{ring}", f"重击才用 {ring} 环") for ring, _ in rings)]
        found += pick("smite", "至圣斩", options, blank="不用")
    return found


# ---------------------------------------------------------------- everything else one can do in a turn
def _actions(view: PlayerView, forms: Forms) -> str:
    me = view.me
    held = {"被擒抱", "束缚"} & set(me.condition_names)
    names = [one for one in QUICK_ACTIONS if (one != "挣脱" or held) and (one != "站起来" or me.has("倒地"))]
    first = "挣脱" if held else "站起来" if me.has("倒地") else ""
    quicker = [one for one, knows in (("灵巧动作", me.knows("灵巧动作")), ("疾步如风", me.knows("气"))) if knows]
    body = (pick("what", "做什么", [(one, _ACTION_WORDS[one]) for one in names], first)
            + pick("foe", "对谁", foes(view), when=f"what={'|'.join(sorted(AT_FOES))}") + pick("friend", "帮谁", friends(view, me=False), when=f"what={'|'.join(sorted(AT_FRIENDS))}")
            + write("words", "说清楚一点（可以不写）", limit=80, example="例如 它一露头我就射", when="what=准备|找东西|帮忙")
            + tick("bonus", "用附赠动作做", hint=f"{quicker[0]}可以这样冲刺、撤离、躲藏" if quicker else ""))
    return more("不攻击，做别的", forms("quick", body, "就这么做"), is_open=bool(first))


def _own_powers(view: PlayerView, forms: Forms) -> str:
    body = powers(view, forms)
    return more("用自己的能力", body) if body else ""


def powers(view: PlayerView, forms: Forms) -> str:
    """Every counter that still has something left, with the questions it needs answered."""
    me = view.me
    ready = [one for one in me.resources if one.left]
    quick = "".join(forms("use", "", f"{one.name}（剩 {one.left}）", hidden={"resource_id": one.resource_id}, look="secondary", css="toolbar") for one in ready if one.name in _ALONE)
    body = f'<div class="toolbar">{quick}</div>' if quick else ""
    if me.shape:
        body += forms("turn-back", "", f"从{me.shape.name}变回自己", look="secondary", css="toolbar")
    for one in ready:
        if one.name not in _ALONE:
            body += forms("use", f'<h4>{e(one.name)} <span class="helper">剩 {one.left}/{one.most}</span></h4>' + _power(view, one), "用", hidden={"resource_id": one.resource_id}, css="form-stack power")
    return body


def _power(view: PlayerView, one: Resource) -> str:
    me = view.me
    if one.name == "圣疗":
        return (pick("target", "给谁", friends(view)) + pick("choice", "做什么", (("", "恢复生命"), ("解毒", "解毒（5 点）")))
                + f'<div data-when="choice=">{count("count", "用几点", min(5, one.left), low=1, high=one.left)}</div>')
    if one.name in ONE_FRIEND:
        return pick("target", "给谁", friends(view, me=False))
    if one.name == "引导神力":
        options = [(name, text) for name, text in channels(me, view.edition).items()]
        return (pick("choice", "怎么用", options) + f'<div data-when="choice=驱散不死|驱散邪恶|神圣火花伤害">{ticks("target_", "对谁", foes(view))}</div>'
                + f'<div data-when="choice=维持生命|神圣火花治疗">{ticks("target_", "给谁", friends(view))}</div>')
    if one.name == "气":
        fists = f"（{martial_die(me.level, view.edition)}）"
        options = [(name, text + (fists if name == "疾风连击" else "")) for name, text in CHOICES["气"].items()]
        return pick("choice", "怎么用", options) + pick("target", "对谁", foes(view), blank="刚打中的那个", when="choice=震慑拳")
    if one.name == "术法点":
        buy = [(str(price), f"{ring} 环，花 {price} 点") for ring, price in SLOT_PRICE.items() if ring in me.slots and price <= one.left]
        break_up = [(str(ring), f"{ring} 环，换 {ring} 点（剩 {slot.left}）") for ring, slot in sorted(me.slots.items()) if slot.left]
        return (pick("choice", "怎么用", tuple(CHOICES["术法点"].items())) + pick("points", "恢复哪一环", buy, when="choice=换法术位", blank="" if buy else "点数不够")
                + pick("ring", "拆哪一环", break_up, when="choice=换点数") + f'<div data-when="choice=">{count("count", "用几点", 1, low=1, high=one.left)}</div>')
    if one.name == "荒野形态":
        return pick("choice", "变成什么", [(kind.name, f"{kind.name}（生命 {kind.hp}，护甲 {kind.ac}，速度 {kind.speed}，难度 {rating(kind.xp)}）") for kind in view.shapes])
    if one.name == "吐息":
        return ticks("target_", "喷到谁", foes(view) + friends(view, me=False))
    return count("count", "用几点", 1, low=1, high=one.left) if one.left > 1 else ""


def render_answers(view: PlayerView, forms: Forms) -> str:
    """Blows that may still be turned aside, and foes who walked away. The first button of each does nothing, so nobody is stuck."""
    blocks = []
    for ask in view.asks:
        if ask.kind == "hit":
            ways = view.answers.get(ask.ask_id, ())
            words = {"护盾术": "用护盾术挡开（一个法术位）", "直觉闪避": "直觉闪避，伤害减半", "拨挡攻击": "拨挡攻击，减少伤害"}
            buttons = "".join(f'<button class="button-button secondary" type="submit" name="choice" value="{e(one)}">{e(words.get(one, one))}</button>' for one in ways)
            blocks.append(card(f"{ask.reason}打中你了", f"<p>对方掷出 {ask.total}，你的护甲等级是 {view.me.guard}。要用反应吗？</p>"
                               + forms("roll", "", "就这样挨一下", hidden={"ask_id": ask.ask_id}, extra=buttons, css="answer-blow"), css="keeper-next-step"))
        elif ask.kind == "chance":
            blows = [(one.attack_id, _weapon(view.me, one)) for one in view.me.attacks if not one.ranged]
            if view.me.shape:
                blows = [(f"shape:{place}", one.name) for place, one in enumerate(view.me.shape.attacks) if not one.ranged]
            blocks.append(card(ask.reason, "<p>可以用反应打它一下。</p>" + forms("roll", pick("choice", "用什么", blows, blank="不打，让它走"), "就这样", hidden={"ask_id": ask.ask_id}), css="keeper-next-step"))
    return "".join(blocks)


