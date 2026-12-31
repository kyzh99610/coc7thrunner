"""Damage, healing, conditions, concentration, and what happens at zero hit points."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.dnd.core import Core
from coc_runner.dnd.models import Ask, Condition, Creature, Foe, Hero
from coc_runner.dnd.rules import BOONS, D20, HELPLESS, STATES, Refusal, read_amount, roll_amount, save_mode, roll_d20

Parts = Sequence[tuple[int, str]]
_BLOWS = frozenset({"挥砍", "穿刺", "钝击"})
_WAKING = frozenset({"睡眠术", "催眠图纹"})  # spells that a blow ends
_PERSONAL = frozenset({"猎人印记", "妖术", "露出破绽"})  # one from each person who gave it


class Hurting(Core):
    def _top(self, creature: Creature) -> int:
        """The most hit points somebody can have right now."""
        top = creature.max_hp + sum(one.hp for one in creature.conditions)
        return max(1, top // 2) if self._tired(creature, 4) else top

    # ------------------------------------------------------------ damage
    def _taken(self, target: Creature, amount: int, kind: str, plain: bool = False) -> tuple[int, str]:
        """One kind of damage after resistance, immunity and vulnerability, and a word about it. ``plain``: an ordinary weapon did it."""
        taken = max(0, amount)
        names = target.condition_names
        hide = self._hide(target, plain) if kind in _BLOWS else ""
        if kind and kind in target.ignores:
            return 0, "不受影响"
        if hide == "none":
            return 0, "普通武器伤不了它"
        words = []
        if hide or kind and kind in target.halves or "石化" in names or kind in _BLOWS and {"狂暴", "石肤"} & set(names):
            taken, words = taken // 2, ["减半"]
        if kind and kind in target.doubles:
            taken, words = taken * 2, [*words, "加倍"]
        return taken, "又".join(words)

    def _hide(self, target: Creature, plain: bool) -> str:
        """How a creature that weapons hardly touch takes this blow. The newer rules keep that for those without a body, and magic does not help there."""
        if not isinstance(target, Foe):
            return ""
        if self.new_rules:
            return "half" if target.kind.bodiless else ""
        return target.kind.plain if plain else ""

    def _hurt(self, target: Hero | Foe | Creature, parts: Parts, *, crit: bool = False, cause: str = "", by: Creature | None = None, plain: bool = False) -> int:
        """Apply the damage of one blow and say what became of the target. Returns what was really taken."""
        shares = [(*self._taken(target, amount, kind, plain), kind) for amount, kind in parts]
        taken = sum(amount for amount, _, _ in shares)
        said = "、".join(f"{amount} 点{kind}" for amount, _, kind in shares) + "伤害"
        plain = "，" + shares[0][1] if len(shares) == 1 and shares[0][1] else "".join(f"，{kind}{word}" for _, word, kind in shares if word) if len(shares) > 1 else ""
        soaked = min(taken, target.temp_hp)
        target.temp_hp -= soaked
        left = taken - soaked
        shape = target.shape if isinstance(target, Hero) else None
        before = shape.hp if shape and shape.max_hp else target.hp
        self.note("fight", f"{target.name}受到 {said}{plain}" + (f"（{cause}）" if cause else "") + "。", who=target.who,
                  dm=f"生命 {before} → {max(0, before - left)}", only=self._hidden(target))
        if isinstance(target, Hero) and shape and shape.max_hp:
            left = self._beast_hurt(target, left)
            before = target.hp
        after = max(0, before - left)
        if before and not after and left - before < self._top(target):
            after = self._holds_on(target, parts, taken, crit)
        target.hp = after
        if taken:
            self._startle(target)
        if isinstance(target, Hero):
            self._after_hurt(target, before, left, crit)
        elif before and not target.hp:
            self._stop_concentrating(target, "倒下了")
            self.note("fight", f"{target.name}倒下了。", who=target.who, only=self._hidden(target))
            if isinstance(by, Hero) and by.path == "邪魔宗主" and isinstance(target, Foe) and not target.friendly:
                by.temp_hp = max(by.temp_hp, max(1, by.modifier("cha") + by.level))
                self.note("fight", f"黑暗祝福：{by.name}有了 {by.temp_hp} 点临时生命。", who=by.who)
        if isinstance(target, Foe) and target.kind.burns and any(kind in target.kind.burns and amount for amount, _, kind in shares):
            target.burnt = True
        if target.concentrating and taken and target.hp:
            self._shake(target, taken)
        return taken

    def _beast_hurt(self, hero: Hero, left: int) -> int:
        """By the older rules the beast's own hit points go first. What is too much for it reaches the druid."""
        shape = hero.shape
        assert shape is not None
        over = max(0, left - shape.hp)
        shape.hp -= left - over
        if not shape.hp:
            self.back_to_self(hero)
        return over

    def back_to_self(self, hero: Hero) -> None:
        if hero.shape:
            self.note("fight", f"{hero.name}从{hero.shape.name}变回了原来的样子。", who=hero.who)
            hero.shape = None

    def _holds_on(self, target: Creature, parts: Parts, taken: int, crit: bool) -> int:
        """The few things that keep somebody up who should have fallen. Returns the hit points that are left."""
        if target.has("防死结界"):
            self.set_condition(target.who, "防死结界", on=False)
            return 1
        if isinstance(target, Foe):
            if target.kind.tough and not crit and not any(kind == "光耀" for _, kind in parts):
                roll = roll_d20(target.save_bonus("con"), self.dice, mode=save_mode("normal", "con", target.condition_names))
                if roll.total >= 5 + taken:
                    self.note("fight", f"{target.name}晃了晃，没有倒下。", who=target.who, dm=f"{roll.text}，DC {5 + taken}", only=self._hidden(target))
                    return 1
            return 0
        assert isinstance(target, Hero)
        fight = self.table.fight
        if target.has("狂暴") and target.knows("坚韧狂暴") and fight:
            times = fight.stubborn.get(target.who, 0)
            roll = self.save_roll(target, "con")
            fight.stubborn = {**fight.stubborn, target.who: times + 1}
            good = roll.total >= 10 + 5 * times
            self.note("roll", f"{target.name}靠着怒气{'硬是站住了' if good else '也没能站住'}：{roll.total}", who=target.who, dm=f"{roll.text}，DC {10 + 5 * times}", roll=roll, good=good)
            if good:
                return min(self._top(target), target.level * 2) if self.new_rules else 1
        grit = next((one for one in target.resources if one.name == "不肯倒下" and one.left), None)
        if grit:
            grit.left -= 1
            self.note("fight", f"{target.name}咬着牙，不肯倒下。", who=target.who)
            return 1
        return 0

    def _startle(self, target: Creature) -> None:
        """Pain wakes sleepers and ends some kinds of fear."""
        for one in [one for one in target.conditions if one.held in _WAKING or one.name == "被驱散"]:
            self.set_condition(target.who, one.name, on=False)

    def _after_hurt(self, hero: Hero, before: int, left: int, crit: bool) -> None:
        if hero.hp or not left:
            return
        over = left - before
        if hero.fate == "dead":
            return
        if over >= self._top(hero):
            self._die(hero, "这一下太重了")
        elif before:
            hero.fate, hero.death_passes, hero.death_fails = "dying", 0, 0
            self._stop_concentrating(hero, "昏了过去")
            self.back_to_self(hero)
            hero.conditions = [one for one in hero.conditions if one.name != "狂暴"]
            for name in ("昏迷", "倒地"):
                if not hero.has(name):
                    hero.conditions = [*hero.conditions, Condition(name=name)]
            self.note("fight", f"{hero.name}倒下了，昏迷不醒。", who=hero.who)
        else:
            hero.fate = "dying"
            hero.death_fails = min(3, hero.death_fails + (2 if crit else 1))
            self.note("fight", f"{hero.name}离死更近了一步（{hero.death_fails}/3）。", who=hero.who)
            if hero.death_fails >= 3:
                self._die(hero, "没有撑住")

    def _die(self, hero: Hero, why: str) -> None:
        self._stop_concentrating(hero, "倒下了")
        hero.fate, hero.hp, hero.shape, hero.running = "dead", 0, None, {}
        self.table.asks = [one for one in self.table.asks if one.hero_id != hero.hero_id]
        self.note("fight", f"{why}，{hero.name}死了。", who=hero.who)

    # ------------------------------------------------------------ concentration
    def _shake(self, target: Creature, taken: int) -> None:
        dc = min(30, max(10, taken // 2)) if self.new_rules else max(10, taken // 2)
        if isinstance(target, Hero):
            self.table.asks.append(Ask(hero_id=target.hero_id, kind="concentration", what="con", dc=dc, reason=f"保持{target.concentrating}"))
            return
        assert isinstance(target, Foe)
        if self.save_roll(target, "con").total < dc:
            self._stop_concentrating(target, "没稳住")

    def _stop_concentrating(self, creature: Creature, why: str) -> None:
        spell = creature.concentrating
        if spell:
            self.note("fight", f"{creature.name}{why}，{spell}结束了。", who=creature.who, only=self._hidden(creature))
            creature.concentrating = ""
            if isinstance(creature, Hero):
                creature.running = {name: ring for name, ring in creature.running.items() if name != spell}
            for other in self.everybody():
                for one in [one for one in other.conditions if one.held == spell and one.by == creature.who]:
                    self.set_condition(other.who, one.name, on=False, quiet=True, by=one.by)
                    if one.name == "加速" and other.hp:
                        self.set_condition(other.who, "失能", rounds=1)
        self.table.asks = [one for one in self.table.asks if not (one.kind == "concentration" and one.hero_id == creature.who)]

    def concentrate(self, hero: Hero, spell: str) -> None:
        self._stop_concentrating(hero, "换了一个法术")
        hero.concentrating = spell

    def let_go(self, hero_id: str) -> None:
        hero = self.hero(hero_id)
        if not hero.concentrating:
            raise Refusal("你现在没有在专注什么。")
        self._stop_concentrating(hero, "不再专注")

    def _unseen_no_more(self, creature: Creature) -> None:
        """The simple invisibility spell ends as soon as somebody attacks or casts."""
        one = next((one for one in creature.conditions if one.name == "隐形" and one.held == "隐形术"), None)
        if one is None:
            return
        self.set_condition(creature.who, "隐形", on=False)
        self._spell_over(one)

    # ------------------------------------------------------------ healing and dying
    def _heal(self, target: Creature, amount: int, cause: str = "") -> int:
        if isinstance(target, Hero) and target.fate == "dead":
            raise Refusal(f"{target.name}已经死了，治疗救不回来。")
        body = target.shape if isinstance(target, Hero) and target.shape and target.shape.max_hp else target
        top = body.max_hp if body is not target else self._top(target)
        before = body.hp
        body.hp = max(before, min(top, before + max(0, amount)))
        self.note("fight", f"{target.name}恢复了 {body.hp - before} 点生命" + (f"（{cause}）" if cause else "") + "。", who=target.who,
                  dm=f"生命 {before} → {body.hp}", only=self._hidden(target))
        if target.hp and (not before or isinstance(target, Foe) and target.captive):
            self._wake(target)
        return body.hp - before

    def lend_hp(self, target: Creature, amount: int, cause: str = "") -> None:
        """Temporary hit points: the larger number counts, they never add up."""
        target.temp_hp = max(target.temp_hp, min(9999, amount))
        self.note("fight", f"{target.name}有了 {target.temp_hp} 点临时生命" + (f"（{cause}）" if cause else "") + "。", who=target.who, only=self._hidden(target))

    def _wake(self, target: Creature) -> None:
        target.conditions = [one for one in target.conditions if one.name != "昏迷"]
        if isinstance(target, Foe):
            target.captive = False
        if isinstance(target, Hero):
            target.fate, target.death_passes, target.death_fails = "up", 0, 0
            self.table.asks = [one for one in self.table.asks if not (one.kind == "death" and one.hero_id == target.hero_id)]
            self.note("fight", f"{target.name}醒了过来。", who=target.who)

    def _death_save(self, hero: Hero, roll: D20) -> None:
        if hero.fate != "dying":
            raise Refusal(f"{hero.name}现在不用掷死亡豁免。")
        if roll.kept == 20:
            self.note("roll", f"{hero.name}的死亡豁免：20！", who=hero.who, dm=roll.text, roll=roll, good=True)
            hero.hp = 1
            self._wake(hero)
            return
        good = roll.kept != 1 and roll.total >= 10
        if good:
            hero.death_passes += 1
        else:
            hero.death_fails = min(3, hero.death_fails + (2 if roll.kept == 1 else 1))
        self.note("roll", f"{hero.name}的死亡豁免：{roll.total}（撑住 {hero.death_passes}/3，恶化 {hero.death_fails}/3）", who=hero.who,
                  dm=roll.text, roll=roll, good=good)
        if hero.death_fails >= 3:
            self._die(hero, "没有撑住")
        elif hero.death_passes >= 3:
            self.steady(hero.hero_id)

    def steady(self, hero_id: str) -> None:
        hero = self.hero(hero_id)
        if hero.fate != "dying":
            raise Refusal(f"{hero.name}现在不用稳住。")
        hero.fate, hero.death_passes, hero.death_fails = "stable", 0, 0
        self.table.asks = [one for one in self.table.asks if not (one.kind == "death" and one.hero_id == hero_id)]
        self.note("fight", f"{hero.name}稳住了，还昏迷着。", who=hero.who)

    def adjust(self, who: str, how: str, amount: str, *, kind: str = "", factor: str = "whole") -> None:
        """The DM changes somebody's hit points by hand."""
        target = self.creature(who)
        total = max(0, roll_amount(read_amount(amount, what="多少"), self.dice).total)
        if how == "hurt":
            self._hurt(target, [({"half": total // 2, "double": total * 2}.get(factor, total), kind)])
        elif how == "heal":
            self._heal(target, total)
        elif how == "temp":
            self.lend_hp(target, total)
        else:
            raise Refusal("先选是受伤还是恢复。")

    def bring_back(self, hero_id: str, hp: int = 1) -> None:
        hero = self.hero(hero_id)
        if hero.fate != "dead":
            raise Refusal(f"{hero.name}还活着。")
        hero.hp = max(1, min(self._top(hero), hp))
        self._wake(hero)

    # ------------------------------------------------------------ conditions
    def _immune(self, target: Creature, name: str) -> bool:
        if isinstance(target, Foe):
            return name in target.kind.unmoved
        assert isinstance(target, Hero)
        return (name == "恐慌" and (target.has("英雄气概") or target.knows("勇气灵光") or target.has("狂暴") and target.knows("无心狂暴"))
                or name == "魅惑" and (target.knows("奉献灵光") or target.has("狂暴") and target.knows("无心狂暴"))
                or name == "中毒" and (target.knows("百毒不侵") or target.knows("自然守护")))

    def set_condition(
        self, who: str, name: str, *, rounds: int | None = None, on: bool = True, quiet: bool = False, by_hand: bool = False, **more: object,
    ) -> bool:
        """``more``: by, held, save, dc, dice, hp. Returns whether it took hold."""
        target = self.creature(who)
        if name not in STATES:
            raise Refusal("没有这个状态。")
        if on and not by_hand and self._immune(target, name):
            self.note("fight", f"{target.name}不吃这一套，没有{name}。", who=target.who, only=self._hidden(target))
            return False
        had = target.has(name)
        mine = more.get("by") if name in _PERSONAL else None
        target.conditions = [one for one in target.conditions if one.name != name or mine is not None and one.by != mine]
        if on:
            one = Condition.model_validate({"name": name, "rounds": rounds or None, **more})
            target.conditions = [*target.conditions, one]
            if one.hp and not had and target.hp:
                target.hp += one.hp
            if name in HELPLESS:
                self._stop_concentrating(target, "失去了行动能力")
                if isinstance(target, Hero) and self.new_rules:
                    self.back_to_self(target)
        else:
            target.hp = min(target.hp, self._top(target))
        if on != had and not quiet:
            boon = name in BOONS
            text = (f"{target.name}{'在闪避' if on else '不再闪避'}。" if name == "闪避" else f"{target.name}身上的{name}结束了。" if boon and not on
                    else f"{target.name}{'：' if on else '不再'}{name}。")
            self.note("fight", text, who=target.who, only=self._hidden(target))
        return True
