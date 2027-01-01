"""The DM's part of a fight: the order, the map, what the foes do, and who is on the scene."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.api.dnd.map_page import Token, key, render_map
from coc_runner.api.dnd.parts import MODE_OPTIONS, Forms, card, count, drawer, e, filled, more, pick, prose, tag, tick, ticks, write
from coc_runner.dnd.bestiary import SHELVES
from coc_runner.dnd.ground import apart, read_spot
from coc_runner.dnd.models import Condition, Creature, Fight, Foe, FoeAttack, FoeKind, Hero, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import ABILITIES, BOONS, CONDITIONS, DAMAGE_TYPES, RATING_XP, SKILLS, FairDice, how_hard, rating, signed
from coc_runner.dnd.view import health

KINDS = tuple((one, one) for one in DAMAGE_TYPES)
SORTS = ("类人", "野兽", "不死", "怪兽", "泥怪", "构装", "元素", "植物", "精类", "天界", "巨人", "邪魔", "龙")


def seated(table: Table) -> list[tuple[str, str]]:
    return [(hero.hero_id, hero.name) for hero in table.heroes if hero.made]


def state_pick(label: str, *, blank: str = "", when: str = "") -> str:
    groups = "".join(f'<optgroup label="{e(title)}">{"".join(f'<option value="{e(name)}">{e(name)}</option>' for name in names)}</optgroup>' for title, names in (("状态", CONDITIONS), ("别的帮助和妨碍", BOONS)))
    return (f'<label{f" data-when={chr(34)}{e(when)}{chr(34)}" if when else ""}>{e(label)}<select name="condition">'
            + (f'<option value="">{e(blank)}</option>' if blank else "") + f"{groups}</select></label>")


def _state(one: Condition) -> str:
    return one.name + (f" {one.rounds}" if one.rounds else "")


def _targets(table: Table) -> list[tuple[str, str]]:
    heroes = [(hero.hero_id, f"{hero.name}（{health(hero)}，护甲 {hero.guard}）") for hero in table.heroes if hero.made and hero.fate != "dead"]
    return heroes + [(foe.foe_id, f"{foe.name}（{foe.hp}/{foe.max_hp}）") for foe in table.foes if foe.hp]


def _gaps(table: Table, foe: Foe) -> dict[str, int]:
    """How far away everybody is, if there is a map."""
    spots = table.fight.ground.spots if table.fight and table.fight.ground else {}
    here = spots.get(foe.who)
    return {who: apart(read_spot(here), read_spot(spot)) for who, spot in spots.items()} if here else {}


def difficulty(table: Table, xp: int, count: int) -> str:
    """How hard these foes will be for the heroes who can still stand. Experience alone makes a crowd look easier than it is."""
    levels = [hero.level for hero in table.heroes if hero.made and hero.fate != "dead"]
    word = how_hard(xp, levels)
    crowd = "。敌人比人多一倍以上，每轮要挨很多下，实际会难不少" if levels and count > 2 * len(levels) else ""
    return f'<p class="helper">对 {len(levels)} 个人来说：<b>{e(word)}</b>（一共 {xp} 经验）{crowd}</p>' if word else ""


# ---------------------------------------------------------------- the fight
def render_desk_fight(table: Table, forms: Forms) -> str:
    fight = table.fight
    assert fight is not None
    if not fight.round:
        waiting = "、".join(hero.name for ask in table.asks if ask.kind == "initiative" and (hero := table.hero(ask.hero_id)))
        return card("掷先攻", f"<p>敌人已经掷好了，还在等：{e(waiting)}</p>" + forms("fight-rest", "", "替没掷的人掷", look="secondary", css="toolbar")
                    + forms("fight-end", "", "不打了", look="ghost", css="toolbar"), css="fight", anchor="fight")
    current = table.creature(fight.current)
    order, body = _order(table, fight), _chances(table, fight, forms)
    if isinstance(current, Foe):
        body += f"<h3>{e(current.name)}</h3>" + foe_attack(table, current, forms, turn=True) + (f'<p class="helper">{e(current.kind.note)}</p>' if current.kind.note else "")
    elif current:
        left = [f"用过{'、'.join(fight.spent)}"] if fight.spent else []
        left += [f"这次攻击还能打 {fight.swings} 下"] if fight.swings else []
        body += f'<p>等{e(current.name)}行动。{e("，".join(left) + "。") if left else ""}</p>'
    standing = any(foe.fights for foe in table.foes)
    if not standing:
        body += '<p class="notice">敌人都倒下了。</p>'
    end = forms("fight-end", "", "打完了", look="" if not standing else "ghost", css="toolbar", confirm="" if not standing else "再点一次就停手")
    body += f'<div class="toolbar">{forms("next", "", "下一个", css="toolbar", look="" if standing else "secondary")}{end}</div>'
    drawn = _map(table, fight, forms)
    body = order + (f'<div class="fight-grid"><div>{drawn}</div><div>{body}</div></div>' if fight.ground else body + drawn)
    if fallen := [(foe.foe_id, foe.name) for foe in table.foes if not foe.hp and not foe.friendly]:
        body += more("留个活口", forms("spare", pick("foe_id", "谁只是昏过去了", fallen), "他还有气", look="secondary"))
    return card(f"第 {fight.round} 轮{f' · {current.name}的回合' if current else ''}", body, css="fight fight-now", anchor="fight")


def _order(table: Table, fight: Fight) -> str:
    rows = "".join(
        f'<li data-aim="{e(turn.who)}"{" aria-current=true" if turn.who == fight.current else ""}><b>{e(one.name)}</b><span>先攻 {turn.initiative} · '
        f'{f"{one.hp}/{one.max_hp} · 护甲 {one.guard}" if one.hp else e(health(one))}</span>'
        + (tag(f"变成了{one.shape.name}" + (f" {one.shape.hp}/{one.shape.max_hp}" if one.shape.max_hp else "")) if isinstance(one, Hero) and one.shape else "")
        + (tag(f"专注：{one.concentrating}") if one.concentrating else "") + "".join(tag(_state(state), "warn") for state in one.conditions)
        + (tag("玩家没看见", "warn") if isinstance(one, Foe) and one.hidden else "") + (tag("反应用过了") if turn.who in fight.reacted else "")
        + filled("adjust", "±", who=turn.who) + "</li>"
        for turn in fight.order if (one := table.creature(turn.who)))
    return f'<ol class="turn-order">{rows}</ol>'


def _chances(table: Table, fight: Fight, forms: Forms) -> str:
    """Heroes who walked away from a foe, until the turn is over."""
    found = ""
    for one in fight.chances:
        foe, hero = table.foe(one.foe_id), table.hero(one.hero_id)
        blows = [(str(place), attack.name) for place, attack in enumerate(foe.kind.attacks) if not attack.ranged and not attack.save] if foe else []
        if foe and hero and blows:
            found += (f'<div class="keeper-prompt"><p>{e(hero.name)}从{e(foe.name)}身边走开了，它可以用反应打一下。</p>'
                      + forms("chance", pick("place", "用什么", blows), "趁机打一下", hidden={"foe_id": foe.foe_id, "hero_id": hero.hero_id}, css="form-line", look="secondary") + "</div>")
    return found


def _blow(one: FoeAttack) -> str:
    how = f"{ABILITIES[one.save]}豁免 DC {one.dc}" if one.save and not one.then else f"命中 {signed(one.hit)}"
    harm = " ".join(part for part in (f"{one.dice} {one.kind}" if one.dice else "", f"和 {one.also} {one.also_kind}" if one.also else "") if part)
    after = f"再过{ABILITIES[one.save]}豁免 DC {one.dc}" if one.then and one.save else ""
    return "　".join(part for part in (one.name, how, harm, after, one.condition, one.reach) if part)


def foe_attack(table: Table, foe: Foe, forms: Forms, *, turn: bool = False) -> str:
    """``turn``: it is this creature's turn, so the next one can follow at once."""
    if not foe.hp or foe.captive:
        return ""
    if not foe.kind.attacks:
        return '<p class="helper">它没有写攻击方式，直接讲发生了什么就好。</p>'
    ready = [(place, one) for place, one in enumerate(foe.kind.attacks) if one.name not in foe.used]
    options = [("-1", f"一整套：{'、'.join(foe.kind.combo)}")] if foe.kind.combo else []
    options += [(str(place), _blow(one)) for place, one in ready]
    gaps = _gaps(table, foe)
    prey = [(who, text + (f"　{gaps[who]} 尺外" if who in gaps else "")) for who, text in _targets(table) if who != foe.foe_id]
    prey.sort(key=lambda one: (foe.friendly is (table.foe(one[0]) is None), not getattr(table.creature(one[0]), "hp", 0), gaps.get(one[0], 0)))
    last = table.fight.aimed.get(foe.who, "") if table.fight else ""
    if prey and gaps.get(last, 0) > max(5, gaps.get(prey[0][0], 0)):
        last = ""  # somebody else stands nearer now
    several = {str(place) for place, one in ready if one.save and not one.then} | ({"-1"} if foe.kind.combo else set())
    also = f'<div data-when="place={"|".join(sorted(several))}">{ticks("target_", "还打到谁（一整套：前一个倒了就换下一个）", prey)}</div>' if several else ""
    tired = "".join(f'<p class="helper">{e(name)}：用过了，{"每轮开始掷骰看能不能再用" if one.recharge < 7 else "这一场不能再用"}。</p>'
                    for name in foe.used if (one := next((one for one in foe.kind.attacks if one.name == name), None)))
    notes = tired + "".join(f'<p class="helper">{e(one.name)}：{e(one.note)}</p>' for one in foe.kind.attacks if one.note)
    far = tick("anywhere", "够得着，不管地图上的距离") if table.fight and table.fight.ground else ""
    then = forms.other("foe-attack-next", "攻击，然后轮到下一个", look="secondary") if turn else ""
    return notes + forms("foe-attack", pick("place", "用什么", options) + pick("target", "打谁", prey, last, aims=True) + pick("mode", "怎么掷", MODE_OPTIONS) + also + far, "攻击",
                         hidden={"foe_id": foe.foe_id}, extra=then)


def adjust(table: Table, forms: Forms) -> tuple[str, str]:
    """Hurt or heal somebody by hand, and put a condition on them or take it off."""
    everyone = [(hero.hero_id, f"{hero.name}（{hero.hp}/{hero.max_hp}）") for hero in table.heroes if hero.made]
    everyone += [(foe.foe_id, f"{foe.name}（{foe.hp}/{foe.max_hp}）") for foe in table.foes]
    hp = forms("adjust", '<div class="field-grid small">' + pick("who", "谁", everyone) + pick("how", "怎么了", (("hurt", "受伤"), ("heal", "恢复"), ("temp", "临时生命")))
               + write("amount", "多少", needed=True, example="7 或 2d6+3", limit=30) + "</div>"
               + more("伤害类型，减半、加倍", '<div class="field-grid small">' + pick("kind", "伤害类型", KINDS, blank="不分", when="how=hurt")
                      + pick("factor", "算多少", (("whole", "全部"), ("half", "一半"), ("double", "加倍")), when="how=hurt") + "</div>"), "改", anchor="adjust")
    state = forms("condition", '<div class="field-grid small">' + pick("who", "谁", everyone) + state_pick("状态")
                  + pick("on", "怎么样", (("1", "加上"), ("", "去掉")), "1") + count("rounds", "几轮（可以不写）", low=1, high=600, hint="1 分钟是 10 轮") + "</div>", "改")
    return hp, state


# ---------------------------------------------------------------- the map
def _map(table: Table, fight: Fight, forms: Forms) -> str:
    ground = fight.ground
    if ground is None:
        return more("用战斗地图", '<p class="helper">一格 5 尺，会算远近、绕墙、借机攻击。玩家在自己的页面上点格子走。</p>'
                    + forms("ground", '<div class="field-grid small">' + count("wide", "宽几格", 14, low=6, high=24) + count("high", "高几格", 10, low=6, high=20) + "</div>", "铺上地图",
                            hidden={"how": "on"}, look="secondary"))
    current = table.creature(fight.current)
    everybody: Sequence[Creature] = [one for who in ground.spots if (one := table.creature(who))]
    tokens = [Token(one.who, one.name, "hero" if isinstance(one, Hero) else "friend" if isinstance(one, Foe) and one.friendly else "foe", not one.hp, one.who == fight.current,
                    isinstance(one, Foe) and one.hidden) for one in everybody]
    walks = isinstance(current, Foe) and current.who in ground.spots
    ways = {f"{across},{down}": f"走 {cost} 尺" for (across, down), (cost, _) in Play(table, FairDice()).ways(fight.current).items()} if walks else {}
    squares = {f"{across},{down}": ways.get(f"{across},{down}", "") for across in range(ground.wide) for down in range(ground.high)}
    tools = [("step", f"{current.name}走过去")] if walks and current else []
    tools += [(f"put:{one.who}", f"把{one.name}放在这里") for one in everybody] + [("wall", "画一格墙"), ("rough", "画一格难走的地方"), ("clear", "擦干净")]
    drawn = render_map(wide=ground.wide, high=ground.high, walls=ground.walls, rough=ground.rough, spots=ground.spots, tokens=tokens, open_squares=squares)
    left = f'<p class="helper">{e(current.name)}还能走 {Play(table, FairDice()).left_to_walk(fight.current)} 尺。深色是墙，斜纹难走，花双倍。</p>' if walks and current else ""
    keep = forms("ground", "", "把地形存进这个场景", hidden={"how": "keep"}, look="ghost", css="toolbar")
    away = forms("ground", "", "收起地图", hidden={"how": "off"}, look="ghost", css="toolbar")
    return (forms("map", pick("do", "点地图上的一格，就", tools) + left + drawn, css="map-form") + key(tokens) + f'<div class="toolbar">{keep}{away}</div>')


# ---------------------------------------------------------------- who is on the scene
def render_foes(table: Table, forms: Forms) -> str:
    rows = "".join(_foe(table, foe, forms) for foe in table.foes)
    add = forms("foe-add", '<div class="field-grid">' + kind_pick(table) + count("count", "几个", 1, low=1, high=20)
                + pick("side", "站在哪边", (("foe", "敌人"), ("friend", "帮手"))) + "</div>" + tick("hidden", "先藏着，玩家还没发现"), "放上来")
    start = ""
    fighting = [foe for foe in table.foes if foe.fights]
    if not table.fight and fighting:
        everyone = [*seated(table), *((foe.foe_id, foe.name) for foe in table.foes if foe.hp)]
        ground = tick("ground", "用战斗地图", on=table.scene.ground is not None, hint="铺一张格子图，会算远近和借机攻击")
        start = difficulty(table, sum(foe.kind.xp for foe in fighting), len(fighting)) + forms("fight-start", ground + more("有人被突袭", ticks("surprised_", "谁没有防备", everyone)), "开打，掷先攻", look="large")
    copy = forms("kind-copy", f'<div class="field-grid">{kind_pick(table, "like", "照着谁")}' + write("name", "新名字", needed=True, limit=40, example="例如 哥布林头领")
                 + count("hp", "生命（空着就一样）", low=1) + count("ac", "护甲（空着就一样）", low=1, high=40) + count("better", "命中、DC 都加", 0, low=-5, high=10)
                 + write("more", "每一下多伤害", limit=20, example="例如 2 或 1d6") + "</div>", "写进怪物册")
    own = (drawer("照着一种怪物改", copy, hint="换个名字，更壮一点，更狠一点", fuller=True) + drawer("从头写一种怪物", _kind_form(forms), hint="名字、护甲、生命和攻击", fuller=True))
    return (card("场上的", (rows or '<p class="empty">现在没有别人。</p>') + start) + card("放一个上来", add)
            + f"<div>{own}</div>")


def kind_pick(table: Table, name: str = "kind", label: str = "什么") -> str:
    own = table.adventure.foe_kinds
    mine = {one.name for one in own}
    shelves = [("这个剧本里的", own)] if own else []
    shelves += [(title, [one for one in shelf if one.name not in mine]) for title, shelf in SHELVES.items()]
    kinds = "".join(f'<optgroup label="{e(title)}">{"".join(map(_kind_option, sorted(shelf, key=lambda one: one.xp)))}</optgroup>' for title, shelf in shelves)
    return f'<label>{e(label)}<select name="{e(name)}">{kinds}</select></label>'


def _kind_option(one: FoeKind) -> str:
    return f'<option value="{e(one.name)}">{e(one.name)}（难度 {rating(one.xp)}，{one.hp} 生命，护甲 {one.ac}）</option>'


def stat_block(kind: FoeKind) -> str:
    """What the DM should know about a creature, one line for each matter."""
    skills = "、".join(f"{SKILLS[key][0]} {signed(value)}" for key, value in kind.skills.items() if key in SKILLS)
    saves = "、".join(f"{ABILITIES[key]} {signed(value)}" for key, value in kind.saves.items() if key in ABILITIES)
    plain = {"half": "普通武器减半", "none": "普通武器伤不了它"}.get(kind.plain, "")
    tough = [f"不受{'、'.join(kind.ignores)}影响" if kind.ignores else "", f"{'、'.join(kind.halves)}减半" if kind.halves else "", f"{'、'.join(kind.doubles)}加倍" if kind.doubles else "",
             plain + ("（银的也行）" if plain and kind.silver else ""), f"不会{'、'.join(kind.unmoved)}" if kind.unmoved else ""]
    ways = ["同伴在旁边时攻击有优势" if kind.pack else "", f"同伴在旁边时每轮多一次 {kind.gang}" if kind.gang else "", "对魔法的豁免有优势" if kind.magic_proof else "",
            f"每轮恢复 {kind.regrows} 点生命" + (f"，受了{'、'.join(kind.burns)}伤害就停一轮" if kind.burns else "") if kind.regrows else "", "被打倒时可能剩 1 点生命" if kind.tough else ""]
    told = [f"{kind.sort}　速度 {kind.speed} 尺　难度 {rating(kind.xp)}（{kind.xp} 经验）", f"豁免：{saves}" if saves else "", f"技能：{skills}" if skills else "",
            "；".join(one for one in tough if one), "；".join(one for one in ways if one), kind.note]
    return "".join(f'<p class="helper">{e(one)}</p>' for one in told if one)


def _foe(table: Table, foe: Foe, forms: Forms) -> str:
    stats = "　".join(f"{name} {foe.scores[key]}（{signed(foe.modifier(key))}）" for key, name in ABILITIES.items())
    body = (f"<p>{e(stats)}</p>" + stat_block(foe.kind) + ("" if table.fight and table.fight.current == foe.who else foe_attack(table, foe, forms))
            + f'<div class="toolbar">{filled("adjust", "±生命", who=foe.foe_id)}' + forms("foe-show", "", "让玩家看见" if foe.hidden else "藏起来", hidden={"foe_id": foe.foe_id, "hidden": "" if foe.hidden else "1"}, look="ghost", css="toolbar")
            + forms("foe-remove", "", "拿走", hidden={"foe_id": foe.foe_id}, look="danger", css="toolbar", confirm="再点一次就拿走") + "</div>"
            + more("改名字和数字", forms("foe-change", '<div class="field-grid small">' + write("name", "名字", foe.name, limit=40, needed=True) + count("ac", "护甲", foe.ac, low=1, high=40)
                                       + count("max_hp", "生命上限", foe.max_hp, low=1) + count("hp", "现在的生命", foe.hp) + "</div>", "存下", hidden={"foe_id": foe.foe_id})))
    side = "帮手 · " if foe.friendly else ""
    states = "".join(f" · {_state(one)}" for one in foe.conditions)
    return drawer(foe.name, body, hint=f"{side}{health(foe)} · 生命 {foe.hp}/{foe.max_hp} · 护甲 {foe.guard}{states}{' · 玩家没看见' if foe.hidden else ''}")


def _kind_form(forms: Forms) -> str:
    def attack(place: int, name: str = "", hit: object = 3, dice: str = "") -> str:
        end = f"_{place}"
        return (f'<div class="field-grid small">' + write(f"attack{end}", "叫什么", name, limit=40, needed=place == 1) + count(f"hit{end}", "命中加值", hit, low=-5, high=20)
                + write(f"dice{end}", "伤害", dice, limit=20) + pick(f"kind{end}", "伤害类型", KINDS, "钝击") + write(f"reach{end}", "距离", "5 尺", limit=40)
                + pick(f"save{end}", "还是要对方豁免", tuple(ABILITIES.items()), blank="不用，照常掷命中") + count(f"dc{end}", "豁免 DC", 12, low=1, high=40)
                + pick(f"recharge{end}", "用过以后", (("0", "随便用"), ("5", "每轮掷 5–6 才回来"), ("6", "每轮掷 6 才回来"), ("7", "一场一次"))) + "</div>"
                + tick(f"half{end}", "豁免成功还受一半") + tick(f"ranged{end}", "远程"))

    return forms("kind-add", '<div class="field-grid small">' + write("name", "名字", needed=True, limit=40) + pick("sort", "是什么", tuple((one, one) for one in SORTS)) + count("ac", "护甲", 12, low=1, high=40)
                 + count("hp", "生命", 10, low=1) + count("speed", "速度", 30, high=500) + pick("rating", "难度", tuple((rate, f"{rate}（{xp} 经验）") for rate, xp in RATING_XP.items()), "1/8")
                 + "".join(count(f"score_{key}", name, 10, low=1, high=30) for key, name in ABILITIES.items())
                 + "</div><h3>它的攻击</h3>" + attack(1, "重击", 3, "1d6+1") + count("swings", "一轮打几下", 1, low=1, high=6) + more("第二种攻击", attack(2))
                 + tick("pack", "同伴在旁边时攻击有优势") + prose("note", "别的本事", rows=2, limit=1000), "写进怪物册")
