"""Belongings and money: finding, giving, wearing, using, buying, and what the party keeps together."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.dnd.gear import (
    BUNDLES, NEEDS_STRENGTH, SERVICES, SHIELD, THROWN, WARES, coins, guards, healing_dice, plain, weight_of,
)
from coc_runner.dnd.models import Attack, Foe, Hero, Item
from coc_runner.dnd.powers import Powers
from coc_runner.dnd.rules import ARMOR, WEAPONS, Refusal, armor_class, read_amount, roll_amount

STASH = "stash"
_BARE = {"野蛮人": "无甲（体质）", "武僧": "无甲（感知）"}
_COINS = (("gold", "金币", 100), ("silver", "银币", 10), ("copper", "铜币", 1))


def purse(hero: Hero) -> int:
    return hero.gold * 100 + hero.silver * 10 + hero.copper


def burden(hero: Hero) -> tuple[float, int]:
    """What a hero carries and what they can carry, in pounds. Coins weigh too: fifty to the pound."""
    things = sum(weight_of(one.name, one.count) for one in hero.items) + weight_of(hero.armor) + (weight_of(SHIELD) if hero.shield else 0)
    in_hand = sum(weight_of(one.name) for one in hero.attacks)
    return round(things + in_hand + (hero.gold + hero.silver + hero.copper) / 50, 1), hero.scores["str"] * 15


def bare(hero: Hero) -> str:
    """What the armour line says when somebody of this class wears none."""
    if hero.calling == "术士" and hero.knows("龙族韧性"):
        return "龙鳞（天生）"
    return _BARE.get(hero.calling, "无甲")


def refresh_ac(hero: Hero) -> None:
    """Work the armour class out again from what is worn. Somebody who wrote down an armour of their own keeps the number."""
    armor, plus = plain(hero.armor)
    if armor not in ARMOR:
        return
    styled = 1 if hero.style == "防御" and hero.armored else 0
    worn = sum(guards(one.name) or plain(one.name)[1] * (plain(one.name)[0] == SHIELD) for one in hero.items if one.worn)
    hero.ac = max(1, min(40, armor_class(armor, hero.scores, shield=hero.shield) + plus + styled + worn + hero.ac_bonus))


def weapon_attack(name: str, scores: dict[str, int], *, nimble: bool = False) -> Attack:
    """The attack that goes with a weapon, magic or not. ``nimble``: a monk uses any of them with dexterity."""
    kind, plus = plain(name)
    weapon = WEAPONS[kind]
    either = weapon.finesse or nimble and not weapon.ranged and not weapon.heavy_grip
    ability = "dex" if weapon.ranged and not weapon.finesse or either and scores["dex"] >= scores["str"] else "str"
    return Attack(name=name, ability=ability, dice=weapon.damage, kind=weapon.kind, ranged=weapon.ranged, reach=weapon.reach, note=weapon.note,
                  both_hands=weapon.both_hands, finesse=weapon.finesse, light=weapon.light, ammo=weapon.ammo, bonus=plus)


class Packs(Powers):
    # ------------------------------------------------------------ money
    @staticmethod
    def _earn(hero: Hero, copper: int) -> None:
        for coin, _, worth in _COINS:
            more, copper = divmod(copper, worth)
            if getattr(hero, coin) + more > 999999:
                raise Refusal("钱袋装不下了。")
            setattr(hero, coin, getattr(hero, coin) + more)

    @staticmethod
    def _pay(hero: Hero, copper: int) -> None:
        """Small coins first; a bigger one is broken when they do not reach."""
        if purse(hero) < copper:
            raise Refusal(f"{hero.name}的钱不够：要 {coins(copper)}，只有 {coins(purse(hero)) if purse(hero) else '空空的钱袋'}。")
        for coin, _, worth in reversed(_COINS):
            used = min(getattr(hero, coin), copper // worth)
            setattr(hero, coin, getattr(hero, coin) - used)
            copper -= used * worth
        for coin, _, worth in reversed(_COINS):
            if copper and getattr(hero, coin) and worth > copper:
                setattr(hero, coin, getattr(hero, coin) - 1)
                change, copper = worth - copper, 0
                for smaller, _, less in _COINS:
                    if less < worth:
                        back, change = divmod(change, less)
                        setattr(hero, smaller, getattr(hero, smaller) + back)

    # ------------------------------------------------------------ getting and giving
    def give(self, hero_id: str, *, items: Sequence[str] = (), gold: int = 0, silver: int = 0, copper: int = 0, where: str = "") -> None:
        hero = self.hero(hero_id)
        names = [one.strip() for one in items if one.strip()]
        if not names and not (gold or silver or copper):
            raise Refusal("先写给什么。")
        for name in names:
            self._pocket(hero, name)
        money = gold * 100 + silver * 10 + copper
        if min(gold, silver, copper) < 0:
            if max(gold, silver, copper) > 0:
                raise Refusal("一次要么给钱，要么花钱。")
            self._pay(hero, -money)
        for (coin, _, _), more in zip(_COINS, (gold, silver, copper), strict=True):
            if more > 0:
                if getattr(hero, coin) + more > 999999:
                    raise Refusal("钱袋装不下了。")
                setattr(hero, coin, getattr(hero, coin) + more)
        spelled = [f"{more} 枚{label}" for more, (_, label, _) in zip((gold, silver, copper), _COINS, strict=True) if more > 0]
        lost = [f"{-more} 枚{label}" for more, (_, label, _) in zip((gold, silver, copper), _COINS, strict=True) if more < 0]
        got = "、".join([*names, *spelled])
        text = "，".join(part for part in (f"得到了{got}" if got else "", f"花掉了{'、'.join(lost)}" if lost else "") if part)
        self.note("loot", f"{hero.name}{text}" + (f"（{where}）" if where else "") + "。", who=hero.who)

    @staticmethod
    def _put_in(bag: list[Item], owner: str, name: str, count: int = 1, note: str = "", uses: int = 0) -> None:
        same = next((one for one in bag if one.name == name and one.note == note and not one.uses and not uses and not one.worn), None)
        if same:
            if same.count + count > 9999:
                raise Refusal(f"{owner}的{name}太多了，装不下。")
            same.count += count
        elif len(bag) >= 80:
            raise Refusal(f"{owner}的背包满了。")
        else:
            bag.append(Item(name=name, count=count, note=note, uses=uses))

    def _pocket(self, hero: Hero, name: str, count: int = 1, note: str = "", uses: int = 0) -> None:
        self._put_in(hero.items, hero.name, name, count, note, uses)

    def _take(self, hero: Hero, item: Item, count: int) -> None:
        self._take_out(hero.items, item, count)
        if item.worn and item not in hero.items:
            refresh_ac(hero)

    @staticmethod
    def _take_out(bag: list[Item], item: Item, count: int) -> None:
        if item.count > count:
            item.count -= count
            item.uses = 0
        else:
            bag.remove(item)

    @staticmethod
    def _find(bag: Sequence[Item], item_id: str, count: int = 1) -> Item:
        item = next((one for one in bag if one.item_id == item_id), None)
        if item is None:
            raise Refusal("背包里已经没有它了。")
        if not 1 <= count <= item.count:
            raise Refusal(f"只有 {item.count} 个。")
        return item

    def hand_over(self, hero_id: str, item_id: str, to: str, count: int = 1) -> None:
        """To a friend, or into the bag everybody shares."""
        hero = self.hero(hero_id)
        if to == hero_id or not to:
            raise Refusal("先选给什么、给谁。")
        item = self._find(hero.items, item_id, count)
        if to == STASH:
            self._put_in(self.table.stash, "公共行囊", item.name, count, item.note, item.uses)
        else:
            other = self.hero(to)
            self._pocket(other, item.name, count, item.note, item.uses)
        self._take(hero, item, count)
        whom = "放进了公共行囊" if to == STASH else f"给了{self.hero(to).name}"
        self.note("loot", f"{hero.name}把{item.name}{f'（{count}）' if count > 1 else ''}{whom}。", who=hero.who)

    def take_from_stash(self, hero_id: str, item_id: str, count: int = 1) -> None:
        hero = self.hero(hero_id)
        item = self._find(self.table.stash, item_id, count)
        self._pocket(hero, item.name, count, item.note, item.uses)
        self._take_out(self.table.stash, item, count)
        self.note("loot", f"{hero.name}从公共行囊里拿了{item.name}{f'（{count}）' if count > 1 else ''}。", who=hero.who)

    def share_money(self, hero_id: str, copper: int, *, out: bool = False) -> None:
        """Into the shared purse, or out of it."""
        hero = self.hero(hero_id)
        if copper <= 0:
            raise Refusal("先写多少钱。")
        if out:
            if copper > self.table.stash_copper:
                raise Refusal(f"公共钱袋里只有 {coins(self.table.stash_copper) if self.table.stash_copper else '0'}。")
            self.table.stash_copper -= copper
            self._earn(hero, copper)
        else:
            self._pay(hero, copper)
            self.table.stash_copper += copper
        self.note("loot", f"{hero.name}{'从公共钱袋里拿了' if out else '往公共钱袋里放了'} {coins(copper)}。", who=hero.who)

    def split_stash(self) -> None:
        """The shared money, in equal parts; what does not divide stays."""
        heroes = self._standing()
        share = self.table.stash_copper // len(heroes) if heroes else 0
        if not share:
            raise Refusal("公共钱袋里的钱不够分。")
        for hero in heroes:
            self._earn(hero, share)
        self.table.stash_copper -= share * len(heroes)
        self.note("loot", f"公共钱袋分了，每人 {coins(share)}。")

    def add_item(self, hero_id: str, name: str, *, count: int = 1, note: str = "") -> None:
        hero = self.hero(hero_id)
        if not name.strip():
            raise Refusal("先写东西的名字。")
        self._pocket(hero, name.strip(), count, note.strip())
        self.note("loot", f"{hero.name}在背包里记下了{name.strip()}{f'（{count}）' if count > 1 else ''}。", who=hero.who)

    # ------------------------------------------------------------ using
    def use_item(self, hero_id: str, item_id: str, target: str = "") -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        item = self._find(hero.items, item_id)
        dice = healing_dice(item.name)
        flask = next((THROWN[one] for one in THROWN if one in item.name), None)
        prey = self._target(target, hero) if target else None
        if flask:
            if prey is None or prey is hero:
                raise Refusal(f"先选把{item.name}扔向谁。")
            self._throw_flask(hero, item, prey, *flask)
            return
        whom = prey or hero
        if dice:
            self._must_reach(hero, whom, 5)
        remark = self._spend(hero, "附赠动作" if self.new_rules and "药水" in item.name else "动作") if dice or prey else ""
        self._take(hero, item, 1)
        self.note("loot", f"{hero.name}{'用掉了' if whom is hero else f'给{whom.name}用了'}{item.name}。", who=hero.who, dm=remark)
        if dice:
            self._heal(whom, roll_amount(read_amount(dice), self.dice).total, item.name)
        elif "解毒剂" in item.name and whom.has("中毒"):
            self.set_condition(whom.who, "中毒", on=False)

    def _throw_flask(self, hero: Hero, item: Item, prey: Hero | Foe, dice: str, kind: str) -> None:
        remark = self._spend_blow(hero, "动作") if self.new_rules else self._spend(hero, "动作")
        self._reach(hero, prey, "20 尺", True)
        name = item.name
        self._take(hero, item, 1)
        if name == "圣水" and not (isinstance(prey, Foe) and prey.sort in {"不死", "邪魔"}):
            self.note("fight", f"{hero.name}把圣水泼在{prey.name}身上，湿了一片，没有别的事。", who=hero.who, dm=remark)
            return
        if self.new_rules:
            self.note("fight", f"{hero.name}把{name}扔向{prey.name}。", who=hero.who, dm=remark)
            self._demand(prey, what="dex", dc=8 + hero.modifier("dex") + hero.proficiency, reason=name, dice=str(roll_amount(read_amount(dice), self.dice).total),
                         kind_of_damage=kind, by=hero.who)
            return
        blow = self._throw_blow(hero, prey, name, hero.modifier("dex"), ranged=True, mode=self._opening(hero, prey), remark=remark)
        if blow and blow.lands:
            self._hurt(prey, [(self._harm(read_amount(dice), blow.crit), kind)], crit=blow.crit, by=hero)

    # ------------------------------------------------------------ wearing
    def wear(self, hero_id: str, item_id: str) -> None:
        """Put on armour, a shield or a ring from the bag, or take up a weapon. What was worn before goes into the bag."""
        hero = self.hero(hero_id)
        item = self._find(hero.items, item_id)
        kind = plain(item.name)[0]
        if self.table.fight and kind in ARMOR:
            raise Refusal("换甲要好几分钟，打完再说。")
        name = item.name
        if kind in ARMOR and not kind.startswith("无甲"):
            self._take(hero, item, 1)
            if hero.armored:
                self._pocket(hero, hero.armor)
            hero.armor = name
            weak = NEEDS_STRENGTH.get(kind, 0) > hero.scores["str"]
            self.note("loot", f"{hero.name}穿上了{name}。" + ("力量不够，速度要少 10 尺。" if weak else ""), who=hero.who)
        elif kind == SHIELD:
            if hero.shield:
                raise Refusal("已经拿着一面盾了。")
            item = self._one_of(hero, item)
            item.worn, hero.shield = True, True
            self.note("loot", f"{hero.name}拿起了{name}。", who=hero.who, dm=self._spend(hero, "动作"))
        elif kind in WEAPONS:
            if len(hero.attacks) >= 12:
                raise Refusal("手边的武器太多了，先收起一样。")
            self._take(hero, item, 1)
            hero.attacks = [*hero.attacks, weapon_attack(name, hero.scores, nimble=hero.calling == "武僧")]
            self.note("loot", f"{hero.name}把{name}拿到了手边。", who=hero.who)
        elif guards(name):
            item = self._one_of(hero, item)
            item.worn = True
            self.note("loot", f"{hero.name}戴上了{name}。", who=hero.who)
        else:
            raise Refusal(f"{name}不是穿戴的东西。")
        refresh_ac(hero)

    @staticmethod
    def _one_of(hero: Hero, item: Item) -> Item:
        """One piece on its own, so that it can be worn while the others stay in the bag."""
        if item.count == 1:
            return item
        item.count -= 1
        one = Item(name=item.name, note=item.note)
        hero.items = [*hero.items, one]
        return hero.items[-1]

    def take_off(self, hero_id: str, what: str) -> None:
        """``armor``, ``shield``, an item id, or the id of a weapon at hand."""
        hero = self.hero(hero_id)
        weapon = next((one for one in hero.attacks if one.attack_id == what), None)
        worn = next((one for one in hero.items if one.item_id == what and one.worn), None)
        if what == "armor" and hero.armored:
            if self.table.fight:
                raise Refusal("脱甲要几分钟，打完再说。")
            name = hero.armor
            self._pocket(hero, name)
            hero.armor = bare(hero)
        elif what == "shield" and hero.shield:
            held = next((one for one in hero.items if one.worn and plain(one.name)[0] == SHIELD), None)
            name, hero.shield = held.name if held else SHIELD, False
            if held:
                held.worn = False
            else:
                self._pocket(hero, SHIELD)
        elif worn:
            name, worn.worn = worn.name, False
            if plain(name)[0] == SHIELD:
                hero.shield = False
        elif weapon and weapon.name != "徒手":
            name = weapon.name
            hero.attacks = [one for one in hero.attacks if one is not weapon]
            self._pocket(hero, name)
        else:
            raise Refusal("现在没有穿戴这个。")
        refresh_ac(hero)
        self.note("loot", f"{hero.name}收起了{name}。", who=hero.who)

    # ------------------------------------------------------------ shops
    def open_shop(self, on: bool, rate: int = 100) -> None:
        self.going()
        self.table.shop, self.table.shop_rate = on, rate
        dear = "" if rate == 100 else "，东西比平常贵" if rate > 100 else "，东西比平常便宜"
        self.note("note", f"可以买卖东西了{dear}。在“背包”里挑。" if on else "店关门了。")

    def price(self, name: str, count: int = 1) -> int:
        """Copper for this many. Arrows are priced by the piece; nothing is ever free."""
        ware = WARES.get(name)
        if ware is None:
            raise Refusal("店里没有这个。")
        return max(1, -(-ware.price * count * self.table.shop_rate // 100))

    def buy(self, hero_id: str, name: str, count: int = 1, *, together: bool = False) -> None:
        hero = self.hero(hero_id)
        self._in_shop()
        if not 1 <= count <= 999:
            raise Refusal("一次买 1 到 999 个。")
        pieces = count * BUNDLES.get(name, 1)
        cost = self.price(name, pieces)
        if together:
            if cost > self.table.stash_copper:
                raise Refusal(f"公共钱袋里的钱不够：要 {coins(cost)}。")
            self.table.stash_copper -= cost
        else:
            self._pay(hero, cost)
        if name not in SERVICES:
            self._pocket(hero, name, pieces)
        self.note("loot", f"{hero.name}{'用公共的钱' if together else ''}买了{name}{f'（{pieces}）' if pieces > 1 else ''}，花了 {coins(cost)}。", who=hero.who)

    def sell(self, hero_id: str, item_id: str, count: int = 1) -> None:
        """Half of what it costs new."""
        hero = self.hero(hero_id)
        self._in_shop()
        item = self._find(hero.items, item_id, count)
        kind, plus = plain(item.name)
        ware = WARES.get(kind)
        if ware is None or plus or item.uses or item.worn:
            raise Refusal("先摘下来再卖。" if item.worn else f"店家说不准{item.name}值多少，和主持人商量一个价钱吧。")
        worth = ware.price * count // 2
        if not worth:
            raise Refusal("太不值钱了，店家不收。")
        self._take(hero, item, count)
        self._earn(hero, worth)
        self.note("loot", f"{hero.name}卖掉了{item.name}{f'（{count}）' if count > 1 else ''}，得到 {coins(worth)}。", who=hero.who)

    def _in_shop(self) -> None:
        self.going()
        if not self.table.shop:
            raise Refusal("现在没有店开着。")
        if self.table.fight:
            raise Refusal("还在打呢。")
