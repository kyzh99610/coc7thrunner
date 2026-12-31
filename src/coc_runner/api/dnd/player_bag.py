"""What a player carries, wears, buys, and shares with the others."""

from __future__ import annotations

from coc_runner.api.dnd.parts import Forms, card, count, drawer, e, more, pick, tag, tick, write
from coc_runner.api.dnd.player_fight import foes, friends
from coc_runner.dnd.gear import BUNDLES, SHIELD, THROWN, WARES, Ware, coins, guards, healing_dice, plain
from coc_runner.dnd.models import Hero, Item
from coc_runner.dnd.packs import STASH, burden
from coc_runner.dnd.rules import ARMOR, WEAPONS
from coc_runner.dnd.view import PlayerView

STASH_NAME = "公共行囊"


def render_bag(view: PlayerView, forms: Forms) -> str:
    shop = _shop(view, forms) if view.shop_rate is not None else ""
    return shop + _money(view, forms) + _worn(view.me, forms) + _things(view, forms) + (_shared(view, forms) if view.others or view.stash or view.stash_copper else "")


def _money(view: PlayerView, forms: Forms) -> str:
    me = view.me
    return card("钱", f'<p>金币 <b>{me.gold}</b>　银币 <b>{me.silver}</b>　铜币 <b>{me.copper}</b></p>'
                + more("改钱数", forms("coins", f'<div class="field-grid small">{count("gold", "金币", me.gold, high=999999)}{count("silver", "银币", me.silver, high=999999)}'
                                                f'{count("copper", "铜币", me.copper, high=999999)}</div>', "记下")))


def _worn(me: Hero, forms: Forms) -> str:
    def off(what: str, name: str, note: str = "") -> str:
        return (f'<li class="with-buttons"><span><b>{e(name)}</b>{f" <span class={chr(34)}helper{chr(34)}>{e(note)}</span>" if note else ""}</span>'
                + forms("take-off", "", "收起来", hidden={"what": what}, look="ghost", css="toolbar") + "</li>")

    rows = off("armor", me.armor) if me.armored else ""
    if me.shield and not any(one.worn and plain(one.name)[0] == SHIELD for one in me.items):
        rows += off("shield", SHIELD)
    rows += "".join(off(one.item_id, one.name, one.note) for one in me.items if one.worn)
    rows += "".join(off(one.attack_id, one.name, f"{one.dice} {one.kind}") for one in me.attacks if one.name != "徒手")
    return card(f"穿戴着的　护甲等级 {me.guard}", f'<ul class="event-list">{rows}</ul>' if rows else '<p class="empty">什么也没穿戴。</p>')


def _wearable(item: Item) -> str:
    kind = plain(item.name)[0]
    if item.worn:
        return ""
    if kind in ARMOR and not kind.startswith("无甲"):
        return "穿上"
    return "拿起来" if kind == SHIELD or kind in WEAPONS else "戴上" if guards(item.name) else ""


def _things(view: PlayerView, forms: Forms) -> str:
    me = view.me
    others = [*((one.who, one.name) for one in view.others if not one.dead), (STASH, STASH_NAME)]
    live = view.status == "playing" and me.fate == "up"
    rows = ""
    for item in me.items:
        if item.worn:
            continue
        who = {"item_id": item.item_id}
        wear = _wearable(item)
        first = forms("item-wear", "", wear, hidden=who, look="secondary", css="toolbar") if wear else _use(view, forms, item) if live else ""
        several = count("count", "几个", 1, low=1, high=item.count) if item.count > 1 else ""
        give = forms("item-give", pick("to", "给谁", others) + several, "给出去", hidden=who, css="form-line")
        sell = forms("item-sell", several, f"卖掉（每个 {coins(WARES[item.name].price // 2)}）", hidden=who, css="form-line", look="ghost") if view.shop_rate is not None and _sells(item) else ""
        drop = forms("item-drop", "", "丢掉", hidden=who, look="danger", css="toolbar", confirm="再点一次就丢掉")
        rows += drawer(item.name + (f" ×{item.count}" if item.count > 1 else ""), f"{first}{give}{sell}{drop}",
                       hint=item.note or (f"还能用 {item.uses} 次" if item.uses else WARES[item.name].note if item.name in WARES else ""))
    carried, most = burden(me)
    heavy = tag("背得太重了，走不快", "warn") if carried > most else ""
    add = forms("item-add", '<div class="field-grid">' + write("name", "东西", needed=True, limit=40) + count("count", "几个", 1, low=1)
                + write("note", "说明（可以不写）") + "</div>", "放进背包")
    return card("背包", f'<p class="helper">一共 {carried:g} 磅，最多背 {most} 磅。{heavy}</p>' + (rows or '<p class="empty">还是空的。</p>') + drawer("加一样", add))


def _use(view: PlayerView, forms: Forms, item: Item) -> str:
    """Potions go to anybody, flasks to a foe, the rest is just gone."""
    who = {"item_id": item.item_id}
    if any(one in item.name for one in THROWN):
        prey = foes(view)
        return forms("item-use", pick("target", "扔向谁", prey), "扔出去", hidden=who, css="form-line") if prey else '<p class="helper">有敌人的时候可以扔出去。</p>'
    if healing_dice(item.name) or "解毒剂" in item.name:
        return forms("item-use", pick("target", "给谁用", friends(view)), "用掉", hidden=who, css="form-line")
    return forms("item-use", "", "用掉一个", hidden=who, look="ghost", css="toolbar")


def _sells(item: Item) -> bool:
    return item.name in WARES and not item.uses and WARES[item.name].price >= 2


# ---------------------------------------------------------------- shared
def _shared(view: PlayerView, forms: Forms) -> str:
    rows = "".join(
        f'<li class="with-buttons"><span><b>{e(one.name)}{f" ×{one.count}" if one.count > 1 else ""}</b>{f" <span class={chr(34)}helper{chr(34)}>{e(one.note)}</span>" if one.note else ""}</span>'
        + forms("stash-take", count("count", "几个", 1, low=1, high=one.count) if one.count > 1 else "", "拿走", hidden={"item_id": one.item_id}, css="form-line", look="ghost") + "</li>"
        for one in view.stash)
    money = f"<p>公共钱袋：<b>{e(coins(view.stash_copper) if view.stash_copper else '空的')}</b></p>"
    move = forms("stash-money", '<div class="field-grid small">' + pick("way", "怎么动", (("in", "放进去"), ("out", "拿出来"))) + count("gold", "金币", 0, high=99999) + count("silver", "银币", 0, high=99999)
                 + count("copper", "铜币", 0, high=99999) + "</div>", "动钱")
    split = forms("stash-split", "", "大家平分", look="ghost", css="toolbar", confirm="再点一次就分") if view.stash_copper and view.others else ""
    return card(STASH_NAME, '<p class="helper">大家都能放、都能拿。东西在上面的背包里点“给出去”放进来。</p>' + money + (f'<ul class="event-list">{rows}</ul>' if rows else "") + split + more("放钱、拿钱", move))


# ---------------------------------------------------------------- the shop
def _shop(view: PlayerView, forms: Forms) -> str:
    rate = view.shop_rate or 100

    def option(ware: Ware) -> str:
        pieces = BUNDLES.get(ware.name, 1)
        price = coins(max(1, -(-ware.price * pieces * rate // 100)))
        return f'<option value="{e(ware.name)}">{e(ware.name)}{f" ×{pieces}" if pieces > 1 else ""}　{e(price)}</option>'

    shelves = dict.fromkeys(ware.shelf for ware in WARES.values())
    wares = "".join(f'<optgroup label="{e(shelf)}">{"".join(option(ware) for ware in WARES.values() if ware.shelf == shelf)}</optgroup>' for shelf in shelves)
    pay = tick("together", f"用公共的钱（{coins(view.stash_copper)}）") if view.stash_copper else ""
    dear = "" if rate == 100 else f"<p>{'东西比平常贵' if rate > 100 else '东西比平常便宜'}。</p>"
    return card("商店开着", dear + forms("buy", f'<label>买什么<select name="ware" required><option value="">挑一样</option>{wares}</select></label>' + count("count", "几份", 1, low=1, high=99) + pay, "买下",
                                       css="form-line") + '<p class="helper">卖东西：在背包里打开那一样。店家收半价。</p>', css="keeper-next-step")
