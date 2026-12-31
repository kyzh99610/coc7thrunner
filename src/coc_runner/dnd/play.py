"""What can happen at a table. Every method changes one ``Table`` or raises ``Refusal`` and changes nothing that is saved."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
import re

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.cards import level_up
from coc_runner.dnd.models import (
    Ask, Condition, Creature, Deed, Ending, Entry, Fight, Foe, FoeAttack, FoeKind, Hero, Item, Result, Spell, Table, Turn, new_id,
)
from coc_runner.dnd.rules import (
    ABILITIES, CONDITIONS, D20, HELPLESS, SKILLS, TIRED_2014, Amount, Dice, Refusal, attack_mode, check_mode, combine, fails_outright,
    level_for_xp, read_amount, roll_amount, roll_d20, save_mode,
)

DM = "dm"
QUICK_ACTIONS = {
    "闪避": "闪避，看着每一个敌人", "撤离": "撤离，走开时不会被借机攻击", "冲刺": "冲刺，这一轮多走一倍", "帮忙": "帮了同伴一把",
    "躲藏": "想躲起来", "准备": "准备好了，等着时机", "找东西": "停下来找东西",
}
MOST_ENTRIES = 4000
_NEXT_TO_NUMBER = re.compile(r"(?<=[A-Za-z0-9])(?=[\u4e00-\u9fff])")


def check_name(what: str) -> str:
    if what in SKILLS:
        return f"{ABILITIES[SKILLS[what][1]]}（{SKILLS[what][0]}）"
    return ABILITIES.get(what, "检定")


class Play:
    def __init__(self, table: Table, dice: Dice) -> None:
        self.table, self.dice = table, dice

    # ------------------------------------------------------------ finding people
    def hero(self, hero_id: str) -> Hero:
        hero = self.table.hero(hero_id)
        if hero is None:
            raise Refusal("这张桌子上没有这个人物。")
        return hero

    def foe(self, foe_id: str) -> Foe:
        foe = self.table.foe(foe_id)
        if foe is None:
            raise Refusal("它已经不在场了。")
        return foe

    def creature(self, who: str) -> Hero | Foe:
        creature = self.table.creature(who)
        if creature is None:
            raise Refusal("先选一个目标。")
        return creature

    def heroes(self, hero_ids: Iterable[str]) -> list[Hero]:
        chosen = [self.hero(one) for one in dict.fromkeys(hero_ids)]
        if not chosen:
            raise Refusal("先选至少一个人物。")
        return chosen

    def going(self) -> None:
        if self.table.status != "playing":
            raise Refusal("还没开场。" if self.table.status == "lobby" else "这场冒险已经结束了。")

    def awake(self, hero: Hero) -> None:
        self.going()
        if hero.fate == "dead":
            raise Refusal(f"{hero.name}已经死了。")
        if hero.hp <= 0 or HELPLESS & set(hero.condition_names):
            raise Refusal(f"{hero.name}现在动不了。")

    # ------------------------------------------------------------ the record
    def note(
        self, kind: str, text: str, *, who: str = "", dm: str = "", only: Sequence[str] | None = None, roll: D20 | None = None,
        good: bool | None = None,
    ) -> Entry:
        if kind not in {"say", "deed"}:
            text = _NEXT_TO_NUMBER.sub(" ", text)
        entry = Entry.model_validate({
            "kind": kind, "text": text, "who": who, "dm_text": dm, "only": None if only is None else list(only), "good": good,
            "face": roll.kept if roll else None, "total": roll.total if roll else None,
        })
        self.table.log.append(entry)
        del self.table.log[:-MOST_ENTRIES]
        return entry

    # ------------------------------------------------------------ opening, scenes, ending
    def start(self) -> None:
        if self.table.status != "lobby":
            raise Refusal("已经开场了。")
        if not any(hero.made for hero in self.table.heroes):
            raise Refusal("至少要有一张做好的人物卡。")
        self.table.status = "playing"
        self.go_to(self.table.adventure.scenes[0].scene_id, self.table.adventure.scenes[0].read_aloud)

    def go_to(self, scene_id: str, words: str = "") -> None:
        self.going()
        scene = self.table.adventure.scene(scene_id)
        if scene is None:
            raise Refusal("没有这个场景。")
        if self.table.fight:
            raise Refusal("先把这一仗打完。")
        self.table.scene_id = scene.scene_id
        if scene_id not in self.table.visited:
            self.table.visited.append(scene_id)
        self.table.short_rest = False
        self.table.results = []
        self.note("scene", scene.title)
        if words.strip():
            self.note("say", words, who=DM)

    def finish(self, title: str, text: str) -> None:
        self.going()
        if self.table.fight:
            self.end_fight()
        self.table.ending = Ending(title=title, text=text)
        self.table.status, self.table.short_rest = "ended", False
        self.table.asks, self.table.deeds, self.table.results = [], [], []
        self.note("scene", f"结局：{title}")
        if text.strip():
            self.note("say", text, who=DM)

    def reopen(self) -> None:
        if self.table.status != "ended":
            raise Refusal("这场冒险还没结束。")
        self.table.status, self.table.ending = "playing", None
        self.note("note", "冒险又继续了。")

    # ------------------------------------------------------------ talking
    def narrate(self, text: str, *, only: Sequence[str] = (), answers: Sequence[str] = ()) -> None:
        self.going()
        if not text.strip():
            raise Refusal("先写点什么。")
        if only:
            self.heroes(only)
        self.table.deeds = [one for one in self.table.deeds if one.deed_id not in answers]
        self.table.results = [one for one in self.table.results if only and one.hero_id not in only]
        self.note("say", text, who=DM, only=list(only) or None)

    def declare(self, hero_id: str, text: str, *, private: bool = False) -> None:
        self.going()
        hero = self.hero(hero_id)
        if not text.strip():
            raise Refusal("先写你要做什么。")
        if sum(one.hero_id == hero_id for one in self.table.deeds) >= 5:
            raise Refusal("前面写的主持人还没看，等一等再写。")
        deed = Deed(hero_id=hero_id, text=text, private=private)
        self.table.deeds.append(deed)
        self.note("deed", text, who=hero.who, only=[hero_id] if private else None)

    def take_back(self, hero_id: str, deed_id: str) -> None:
        deed = next((one for one in self.table.deeds if one.deed_id == deed_id and one.hero_id == hero_id), None)
        if deed is None:
            raise Refusal("主持人已经看过这一条了。")
        self.table.deeds.remove(deed)
        self.note("note", f"{self.hero(hero_id).name}收回了刚才说的。", who=hero_id, only=[hero_id] if deed.private else None)

    def seen(self, *, deeds: Sequence[str] = (), results: Sequence[str] = ()) -> None:
        self.table.deeds = [one for one in self.table.deeds if one.deed_id not in deeds]
        self.table.results = [one for one in self.table.results if one.result_id not in results]

    # ------------------------------------------------------------ checks and saves
    def ask(
        self, hero_ids: Sequence[str], *, what: str, kind: str = "check", dc: int | None = None, mode: str = "normal", tell: bool = True,
        reason: str = "", check_id: str = "", dice: str = "", kind_of_damage: str = "", half: bool = False, condition: str = "",
    ) -> None:
        self.going()
        if what not in ABILITIES and (kind != "check" or what not in SKILLS):
            raise Refusal("先选要掷什么。")
        if dice:
            read_amount(dice, what="伤害")
        if condition and condition not in CONDITIONS:
            raise Refusal("没有这个状态。")
        group = new_id("group")
        for hero in self.heroes(hero_ids):
            if hero.fate == "dead":
                continue
            if any(one.hero_id == hero.hero_id and one.kind == kind and one.what == what for one in self.table.asks):
                raise Refusal(f"{hero.name}已经有一个一样的检定没掷。")
            self.table.asks.append(Ask.model_validate({
                "group_id": group, "hero_id": hero.hero_id, "kind": kind, "what": what, "dc": dc, "mode": mode, "tell": tell,
                "reason": reason, "check_id": check_id, "dice": dice, "kind_of_damage": kind_of_damage, "half": half,
                "condition": condition,
            }))

    def drop_ask(self, ask_id: str) -> None:
        ask = self._ask(ask_id)
        if ask.kind in {"initiative", "concentration", "death"}:
            raise Refusal("这个要掷，可以替他掷。")
        self.table.asks.remove(ask)

    def _ask(self, ask_id: str, hero_id: str = "") -> Ask:
        ask = next((one for one in self.table.asks if one.ask_id == ask_id and hero_id in {"", one.hero_id}), None)
        if ask is None:
            raise Refusal("这个已经掷过了，或者主持人收回了。")
        return ask

    def answer(self, ask_id: str, *, hero_id: str = "", mode: str = "normal", extra: str = "", inspired: bool = False) -> None:
        self.going()
        ask = self._ask(ask_id, hero_id)
        hero = self.hero(ask.hero_id)
        added = [read_amount(extra, what="再加")] if extra.strip() else []
        chosen = combine(ask.mode, mode, "advantage" if self._inspire(hero, inspired) else "normal")
        self.table.asks.remove(ask)
        tired = hero.exhaustion >= 3 if self.table.edition == "2014" else False
        if ask.kind == "initiative":
            slow = hero.exhaustion >= 1 and self.table.edition == "2014"
            roll = roll_d20(hero.initiative - self._weary(hero), self.dice, extra=added,
                            mode=check_mode(chosen, hero.condition_names, tired=slow))
            self._enter(hero.who, roll)
            self.note("roll", f"{hero.name}的先攻：{roll.total}", who=hero.who, dm=roll.text, roll=roll)
            self._begin_rounds()
            return
        if ask.kind == "death":
            self._death_save(hero, roll_d20(-self._weary(hero), self.dice, extra=added,
                                            mode=combine(chosen, "disadvantage" if tired else "normal")))
            return
        saving = ask.kind in {"save", "concentration"}
        if saving:
            doomed = ask.kind == "save" and fails_outright(ask.what, hero.condition_names)
            roll = roll_d20(hero.save_bonus(ask.what) - self._weary(hero), self.dice,
                            mode=save_mode(chosen, ask.what, hero.condition_names, tired=tired), extra=added)
            title = f"{ABILITIES[ask.what]}豁免"
        else:
            doomed = False
            roll = self._check(hero, ask.what, chosen, added)
            title = f"{check_name(ask.what)}检定"
        good = None if ask.dc is None else not doomed and roll.total >= ask.dc
        against = "" if ask.dc is None else f"，DC {ask.dc}，{'过了' if good else '没过'}{'（现在的状态直接失败）' if doomed else ''}"
        self.note("roll", f"{hero.name}的{title}：{roll.total}" + (f"（{ask.reason}）" if ask.reason else ""), who=hero.who,
                  dm=roll.text + against, roll=roll, good=good if ask.tell else None)
        if ask.kind == "concentration":
            if not good:
                self._stop_concentrating(hero, "没稳住")
            return
        if good is not None and (ask.dice or ask.condition):
            self._after_save(hero, ask, good)
        else:
            self.table.results.append(Result(hero_id=hero.hero_id, what=title, total=roll.total, dc=ask.dc, good=good,
                                             reason=ask.reason, check_id=ask.check_id))
            del self.table.results[:-20]

    def _after_save(self, target: Creature, ask: Ask, good: bool) -> None:
        if ask.dice:
            harm = roll_amount(read_amount(ask.dice), self.dice).total
            if good:
                harm = harm // 2 if ask.half else 0
            if harm:
                self._hurt(target, harm, ask.kind_of_damage, cause=ask.reason)
        if ask.condition and not good:
            self.set_condition(target.who, ask.condition, rounds=10)

    def _check(self, hero: Hero, what: str, mode: str, extra: Sequence[Amount] = ()) -> D20:
        if what in SKILLS:
            bonus = hero.skill_bonus(what, SKILLS[what][1])
        elif what in ABILITIES:
            bonus = hero.modifier(what)
        else:
            raise Refusal("先选要掷什么。")
        tired = hero.exhaustion >= 1 and self.table.edition == "2014"
        return roll_d20(bonus - self._weary(hero), self.dice, mode=check_mode(mode, hero.condition_names, tired=tired), extra=extra)

    def _top(self, creature: Creature) -> int:
        """The most hit points somebody can have right now."""
        worn = isinstance(creature, Hero) and creature.exhaustion >= 4 and self.table.edition == "2014"
        return max(1, creature.max_hp // 2) if worn else creature.max_hp

    def _weary(self, hero: Hero) -> int:
        return hero.exhaustion * 2 if self.table.edition == "2024" else 0

    def _inspire(self, hero: Hero, wanted: bool) -> bool:
        if wanted and not hero.inspiration:
            raise Refusal("你现在没有激励。")
        if wanted:
            hero.inspiration = False
        return wanted

    def check(self, hero_id: str, what: str, *, mode: str = "normal", extra: str = "", inspired: bool = False, save: bool = False) -> None:
        """A roll the player starts."""
        self.going()
        hero = self.hero(hero_id)
        added = [read_amount(extra, what="再加")] if extra.strip() else []
        mode = combine(mode, "advantage" if self._inspire(hero, inspired) else "normal")
        if save:
            if what not in ABILITIES:
                raise Refusal("先选要掷什么。")
            roll = roll_d20(hero.save_bonus(what) - self._weary(hero), self.dice, extra=added,
                            mode=save_mode(mode, what, hero.condition_names, tired=hero.exhaustion >= 3 and self.table.edition == "2014"))
            title = f"{ABILITIES[what]}豁免"
        else:
            roll, title = self._check(hero, what, mode, added), f"{check_name(what)}检定"
        self.note("roll", f"{hero.name}的{title}：{roll.total}", who=hero.who, dm=roll.text, roll=roll)

    def quiet_check(self, hero_ids: Sequence[str], what: str, dc: int | None = None) -> None:
        """The DM rolls for the heroes behind the screen."""
        lines = []
        for hero in self.heroes(hero_ids):
            roll = self._check(hero, what, "normal")
            verdict = "" if dc is None else "，过了" if roll.total >= dc else "，没过"
            lines.append(f"{hero.name} {roll.total}{verdict}")
        self.note("roll", f"暗骰 {check_name(what)}{f' DC {dc}' if dc else ''}：" + "；".join(lines), who=DM, only=[])

    def throw(self, text: str, *, hero_id: str = "", secret: bool = False) -> None:
        rolled = roll_amount(read_amount(text), self.dice)
        who = self.hero(hero_id).name if hero_id else "主持人"
        self.note("roll", f"{who}掷 {rolled.text}", who=hero_id or DM, only=[] if secret else None)

    # ------------------------------------------------------------ damage, healing, death
    def _hurt(self, target: Hero | Foe | Creature, amount: int, kind: str, *, crit: bool = False, cause: str = "") -> int:
        """Apply damage and say what became of the target. Returns what was really taken."""
        plain, taken = "", max(0, amount)
        if kind and kind in target.ignores:
            taken, plain = 0, "，不受影响"
        elif kind and kind in target.halves or target.has("石化"):
            taken, plain = taken // 2, "，减半"
        elif kind and kind in target.doubles:
            taken, plain = taken * 2, "，加倍"
        soaked = min(taken, target.temp_hp)
        target.temp_hp -= soaked
        left = taken - soaked
        before = target.hp
        target.hp = max(0, before - left)
        self.note("fight", f"{target.name}受到 {taken} 点{kind}伤害{plain}" + (f"（{cause}）" if cause else "") + "。", who=target.who,
                  dm=f"生命 {before} → {target.hp}", only=self._hidden(target))
        if isinstance(target, Hero):
            self._after_hurt(target, before, left, crit)
        elif before and not target.hp:
            target.concentrating = ""
            self.note("fight", f"{target.name}倒下了。", who=target.who, only=self._hidden(target))
        if target.concentrating and taken and target.hp:
            self._shake(target, taken)
        return taken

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
            for name in ("昏迷", "倒地"):
                if not hero.has(name):
                    hero.conditions.append(Condition(name=name))
            self.note("fight", f"{hero.name}倒下了，昏迷不醒。", who=hero.who)
        else:
            hero.fate = "dying"
            hero.death_fails = min(3, hero.death_fails + (2 if crit else 1))
            self.note("fight", f"{hero.name}离死更近了一步（{hero.death_fails}/3）。", who=hero.who)
            if hero.death_fails >= 3:
                self._die(hero, "没有撑住")

    def _die(self, hero: Hero, why: str) -> None:
        hero.fate, hero.hp = "dead", 0
        hero.concentrating = ""
        self.table.asks = [one for one in self.table.asks if one.hero_id != hero.hero_id]
        self.note("fight", f"{why}，{hero.name}死了。", who=hero.who)

    def _shake(self, target: Creature, taken: int) -> None:
        dc = max(10, taken // 2) if self.table.edition == "2014" else min(30, max(10, taken // 2))
        if isinstance(target, Hero):
            self.table.asks.append(Ask(hero_id=target.hero_id, kind="concentration", what="con", dc=dc, reason=f"保持{target.concentrating}"))
            return
        assert isinstance(target, Foe)
        if roll_d20(target.save_bonus("con"), self.dice, mode=save_mode("normal", "con", target.condition_names)).total < dc:
            self._stop_concentrating(target, "没稳住")

    def _stop_concentrating(self, creature: Creature, why: str) -> None:
        if creature.concentrating:
            self.note("fight", f"{creature.name}{why}，{creature.concentrating}结束了。", who=creature.who, only=self._hidden(creature))
            creature.concentrating = ""
        self.table.asks = [one for one in self.table.asks if not (one.kind == "concentration" and one.hero_id == creature.who)]

    def let_go(self, hero_id: str) -> None:
        hero = self.hero(hero_id)
        if not hero.concentrating:
            raise Refusal("你现在没有在专注什么。")
        self._stop_concentrating(hero, "不再专注")

    def _heal(self, target: Creature, amount: int, cause: str = "") -> None:
        if isinstance(target, Hero) and target.fate == "dead":
            raise Refusal(f"{target.name}已经死了，治疗救不回来。")
        before = target.hp
        target.hp = max(before, min(self._top(target), before + max(0, amount)))
        self.note("fight", f"{target.name}恢复了 {target.hp - before} 点生命" + (f"（{cause}）" if cause else "") + "。", who=target.who,
                  dm=f"生命 {before} → {target.hp}", only=self._hidden(target))
        if target.hp and (not before or isinstance(target, Foe) and target.captive):
            self._wake(target)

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
            self._hurt(target, {"half": total // 2, "double": total * 2}.get(factor, total), kind)
        elif how == "heal":
            self._heal(target, total)
        elif how == "temp":
            target.temp_hp = max(target.temp_hp, min(9999, total))
            self.note("fight", f"{target.name}有了 {target.temp_hp} 点临时生命。", who=target.who, only=self._hidden(target))
        else:
            raise Refusal("先选是受伤还是恢复。")

    def bring_back(self, hero_id: str, hp: int = 1) -> None:
        hero = self.hero(hero_id)
        if hero.fate != "dead":
            raise Refusal(f"{hero.name}还活着。")
        hero.hp = max(1, min(self._top(hero), hp))
        self._wake(hero)

    def seat_card(self, hero_id: str, made: Hero) -> None:
        """Put a card in this seat. The notebook stays with the person."""
        made.notes = self.hero(hero_id).notes
        self.table.heroes[[one.hero_id for one in self.table.heroes].index(hero_id)] = made

    def set_condition(self, who: str, name: str, *, rounds: int | None = None, on: bool = True) -> None:
        target = self.creature(who)
        if name not in CONDITIONS:
            raise Refusal("没有这个状态。")
        had = target.has(name)
        target.conditions = [one for one in target.conditions if one.name != name]
        if on:
            target.conditions.append(Condition(name=name, rounds=rounds))
            if name in HELPLESS:
                self._stop_concentrating(target, "失去了行动能力")
        if on != had:
            self.note("fight", f"{target.name}{'：' if on else '不再'}{name}。" if name != "闪避" else f"{target.name}{'在闪避' if on else '不再闪避'}。",
                      who=target.who, only=self._hidden(target))

    def _hidden(self, target: Creature) -> list[str] | None:
        return [] if isinstance(target, Foe) and target.hidden else None

    # ------------------------------------------------------------ foes
    def kinds(self) -> dict[str, FoeKind]:
        return {**BESTIARY, **{one.name: one for one in self.table.adventure.foe_kinds}}

    def bring(self, kind: str, count: int = 1, *, friendly: bool = False, hidden: bool = False, more_hp: int = 0) -> list[Foe]:
        self.going()
        entry = self.kinds().get(kind)
        if entry is None:
            raise Refusal("怪物册里没有它。")
        if not 1 <= count <= 20 or len(self.table.foes) + count > 60:
            raise Refusal("场上放不下这么多。")
        taken = [foe.name for foe in self.table.foes if foe.kind.name == entry.name]
        arrived = []
        for _ in range(count):
            number = next(n for n in range(1, 99) if f"{entry.name} {n}" not in taken and (n > 1 or entry.name not in taken))
            name = entry.name if count == 1 and not taken else f"{entry.name} {number}"
            taken.append(name)
            foe = Foe(name=name, kind=entry, scores=entry.scores, ac=entry.ac, max_hp=entry.hp + more_hp, hp=entry.hp + more_hp, speed=entry.speed,
                      halves=entry.halves, ignores=entry.ignores, doubles=entry.doubles, friendly=friendly, hidden=hidden)
            self.table.foes.append(foe)
            arrived.append(foe)
            if self.table.fight:
                self._enter(foe.who, roll_d20(foe.initiative, self.dice))
        if not hidden:
            self.note("fight", f"{'、'.join(foe.name for foe in arrived)}出现了。")
        return arrived

    def bring_scene(self, *, hidden: bool = False) -> list[Foe]:
        """Everyone the adventure put into this scene, in numbers that fit the party."""
        groups, heroes = self.table.scene.foes, len(self._standing())
        if not groups:
            raise Refusal("这个场景没有准备敌人。")
        return [foe for group in groups for foe in self.bring(group.kind, group.count(heroes), hidden=hidden, more_hp=group.hp_per_hero * heroes)]

    def reveal(self, foe_id: str, *, hidden: bool = False) -> None:
        foe = self.foe(foe_id)
        if foe.hidden != hidden:
            foe.hidden = hidden
            self.note("fight", f"{foe.name}{'不见了' if hidden else '现身了'}。")

    def change_foe(self, foe_id: str, *, name: str, ac: int, max_hp: int, hp: int) -> None:
        foe = self.foe(foe_id)
        if any(one.name == name and one.foe_id != foe_id for one in self.table.foes):
            raise Refusal("场上已经有一个叫这个名字的了。")
        foe.name, foe.ac, foe.max_hp, foe.hp = name, ac, max_hp, min(hp, max_hp)

    def spare(self, foe_id: str) -> None:
        """The last blow only knocked it out. It stays on the scene, and still counts as beaten."""
        foe = self.foe(foe_id)
        if self.table.fight is None or foe.hp:
            raise Refusal("刚打倒的敌人才能这样留活口。")
        foe.hp, foe.captive = 1, True
        foe.conditions = [Condition(name="昏迷"), Condition(name="倒地")]
        self.note("fight", f"{foe.name}只是昏过去了，还有气。", who=foe.who, only=self._hidden(foe))

    def remove_foe(self, foe_id: str) -> None:
        foe = self.foe(foe_id)
        self.table.foes.remove(foe)
        if self.table.fight:
            self._leave(foe.who)
        if not foe.hidden and foe.hp:
            self.note("fight", f"{foe.name}离开了。")

    # ------------------------------------------------------------ fights
    def start_fight(self, *, surprised: Sequence[str] = ()) -> None:
        self.going()
        if self.table.fight:
            raise Refusal("已经在打了。")
        if not any(foe.fights for foe in self.table.foes):
            raise Refusal("场上还没有敌人。先放几个上来。")
        self.table.short_rest = False
        fight = self.table.fight = Fight(surprised=[one for one in surprised if self.table.creature(one)])
        self.note("scene", "开打")
        caught = [self.creature(one) for one in fight.surprised]
        for group, only in (([one for one in caught if self._hidden(one) is None], None), ([one for one in caught if self._hidden(one) is not None], [])):
            if group:
                self.note("fight", f"{'、'.join(one.name for one in group)}没有防备。", only=only)
        late = "disadvantage" if self.table.edition == "2024" else "normal"
        for foe in self.table.foes:
            if foe.hp and not foe.captive:
                self._enter(foe.who, roll_d20(foe.initiative, self.dice, mode=late if foe.who in fight.surprised else "normal"))
        self.table.asks = [one for one in self.table.asks if one.kind != "initiative"]
        for hero in self._standing():
            self.table.asks.append(Ask.model_validate({
                "hero_id": hero.hero_id, "kind": "initiative", "what": "dex", "mode": late if hero.who in fight.surprised else "normal"}))

    def _standing(self) -> list[Hero]:
        return [hero for hero in self.table.heroes if hero.made and hero.fate != "dead"]

    def _enter(self, who: str, roll: D20) -> None:
        fight = self.table.fight
        if fight is None:
            raise Refusal("现在没有在打。")
        now = fight.current
        fight.order = [one for one in fight.order if one.who != who]
        fight.order.append(Turn(who=who, initiative=roll.total, bonus=roll.bonus))
        fight.order.sort(key=lambda one: (-one.initiative, -one.bonus, self.table.hero(one.who) is None))
        if now:
            fight.at = next(place for place, one in enumerate(fight.order) if one.who == now)

    def _leave(self, who: str) -> None:
        fight = self.table.fight
        place = next((n for n, one in enumerate(fight.order) if one.who == who), None) if fight else None
        if fight is None or place is None:
            return
        its_turn = fight.current == who
        del fight.order[place]
        if place < fight.at:
            fight.at -= 1
        elif its_turn and fight.order:
            self._advance(here=True)

    def roll_for_the_rest(self) -> None:
        """Nobody has to wait for one absent player."""
        waiting = [one for one in self.table.asks if one.kind == "initiative"]
        if not waiting:
            raise Refusal("先攻都掷完了。")
        for ask in waiting:
            self.answer(ask.ask_id)

    def _begin_rounds(self) -> None:
        fight = self.table.fight
        if fight is None or fight.round or any(one.kind == "initiative" for one in self.table.asks):
            return
        fight.round, fight.at = 1, 0
        self.note("fight", "第 1 轮")
        self._advance(here=True)

    def next_turn(self, hero_id: str = "") -> None:
        self.going()
        fight = self.table.fight
        if fight is None or not fight.round:
            raise Refusal("现在没有在打。" if fight is None else "先攻还没掷完。")
        if hero_id and fight.current != hero_id:
            raise Refusal("已经不是你的回合了。")
        ending = self.table.creature(fight.current)
        if ending is not None:
            for one in list(ending.conditions):
                if one.rounds is None:
                    continue
                if one.rounds > 1:
                    one.rounds -= 1
                else:
                    self.set_condition(ending.who, one.name, on=False)
        self._advance()

    def _advance(self, *, here: bool = False) -> None:
        """Go on to the next creature that can act. ``here``: the one the pointer is on has not been asked yet."""
        fight = self.table.fight
        assert fight is not None
        for _ in range(len(fight.order) * 2):
            fight.at += 0 if here else 1
            here = False
            if fight.at >= len(fight.order):
                fight.at, fight.round = 0, fight.round + 1
                fight.surprised = []
                self.note("fight", f"第 {fight.round} 轮")
            if self._take_turn():
                return

    def _take_turn(self) -> bool:
        """Begin the current creature's turn. False when there is nobody there to take it."""
        fight = self.table.fight
        assert fight is not None
        creature = self.table.creature(fight.current)
        if creature is None or isinstance(creature, Foe) and (not creature.hp or creature.captive) or isinstance(creature, Hero) and creature.fate in {"dead", "stable"}:
            return False
        fight.spent = []
        fight.reacted = [one for one in fight.reacted if one != creature.who]
        creature.conditions = [one for one in creature.conditions if one.name != "闪避"]
        if creature.who in fight.surprised and fight.round == 1 and self.table.edition == "2014":
            self.note("fight", f"{creature.name}还没反应过来。", who=creature.who, only=self._hidden(creature))
            fight.surprised.remove(creature.who)
            return False
        if isinstance(creature, Hero) and creature.fate == "dying":
            self.table.asks = [one for one in self.table.asks if not (one.kind == "death" and one.hero_id == creature.hero_id)]
            self.table.asks.append(Ask(hero_id=creature.hero_id, kind="death", what="con"))
        return True

    def end_fight(self) -> None:
        fight = self.table.fight
        if fight is None:
            raise Refusal("现在没有在打。")
        beaten_now = {turn.who for turn in fight.order}  # A prisoner from an earlier fight was counted then.
        fallen = [foe for foe in self.table.foes if not foe.friendly and (foe.who in beaten_now if foe.captive else not foe.hp)]
        self.table.fight = None
        self.table.asks = [one for one in self.table.asks if one.kind not in {"initiative", "death"}]
        self.table.foes = [foe for foe in self.table.foes if foe.hp]
        self.table.fight_xp = sum(foe.kind.xp for foe in fallen)
        for creature in (*self.table.heroes, *self.table.foes):
            creature.conditions = [one for one in creature.conditions if one.name != "闪避"]
        self.note("scene", "停手了")

    def _spend(self, hero: Hero, cost: str) -> str:
        """Mark what a hero used. Outside a fight nothing is counted. Returns a remark for the DM."""
        fight = self.table.fight
        if fight is None:
            return ""
        if not fight.round:
            raise Refusal("先攻还没掷完。")
        if fight.current != hero.who or cost == "反应":
            if hero.who in fight.reacted:
                raise Refusal("现在不是你的回合，反应也用过了。" if fight.current != hero.who else "这一轮的反应用过了。")
            fight.reacted.append(hero.who)
            return "用了反应"
        kind = "附赠动作" if cost == "附赠动作" else "动作"
        if kind in fight.spent:
            return f"这一轮已经用过{kind}"
        fight.spent.append("附赠动作" if kind == "附赠动作" else "动作")
        return ""

    def quick(self, hero_id: str, what: str, *, bonus: bool = False) -> None:
        """Actions that need no target: dodge, dash, disengage, help, hide."""
        hero = self.hero(hero_id)
        self.awake(hero)
        if what not in QUICK_ACTIONS:
            raise Refusal("先选一个动作。")
        if self.table.fight and self.table.fight.current != hero_id:
            raise Refusal("现在不是你的回合。")
        remark = self._spend(hero, "附赠动作" if bonus else "动作")
        self.note("fight", f"{hero.name}{QUICK_ACTIONS[what]}。", who=hero.who, dm=remark)
        if what == "闪避":
            hero.conditions = [*(one for one in hero.conditions if one.name != "闪避"), Condition(name="闪避")]
        elif what == "躲藏":
            self.check(hero_id, "stealth")

    def attack(
        self, hero_id: str, attack_id: str, target: str, *, mode: str = "normal", both_hands: bool = False, extra_hit: str = "",
        extra_damage: str = "", bonus_action: bool = False, inspired: bool = False,
    ) -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        weapon = next((one for one in hero.attacks if one.attack_id == attack_id), None)
        if weapon is None:
            raise Refusal("先选用什么打。")
        prey = self._target(target, hero)
        harm = read_amount(weapon.both_hands if both_hands and weapon.both_hands else weapon.dice, what=weapon.name)
        harm = harm.plus(Amount((), weapon.bonus + (hero.modifier(weapon.ability) if weapon.add_ability else 0)))
        if extra_damage.strip():
            harm = harm.plus(read_amount(extra_damage, what="额外伤害"))
        added = [read_amount(extra_hit, what="额外命中")] if extra_hit.strip() else []
        remark = self._spend(hero, "附赠动作" if bonus_action else "动作")
        mode = combine(mode, "advantage" if self._inspire(hero, inspired) else "normal")
        self._strike(hero, prey, weapon.name, hero.attack_bonus(weapon) - self._weary(hero), harm, weapon.kind, ranged=weapon.ranged, mode=mode,
                     extra=added, crit_from=hero.crit_from, remark=remark)

    def _target(self, who: str, by: Hero | None = None) -> Hero | Foe:
        prey = self.creature(who)
        if by is not None and isinstance(prey, Foe) and prey.hidden:
            raise Refusal("先选一个目标。")
        if isinstance(prey, Foe) and not prey.hp:
            raise Refusal(f"{prey.name}已经倒下了。")
        if isinstance(prey, Hero) and prey.fate == "dead":
            raise Refusal(f"{prey.name}已经死了。")
        return prey

    def _strike(
        self, by: Hero | Foe, prey: Hero | Foe, name: str, bonus: int, harm: Amount | None, kind: str, *, ranged: bool, mode: str,
        extra: Sequence[Amount] = (), crit_from: int = 20, remark: str = "",
    ) -> bool:
        tired = isinstance(by, Hero) and by.exhaustion >= 3 and self.table.edition == "2014"
        mode = attack_mode(mode, attacker=by.condition_names, target=prey.condition_names, ranged=ranged, tired=tired)
        roll = roll_d20(bonus, self.dice, mode=mode, extra=extra)
        crit = roll.kept >= crit_from
        lands = crit or roll.kept != 1 and roll.total >= prey.ac
        crit = crit or lands and not ranged and bool({"麻痹", "昏迷"} & set(prey.condition_names))
        verdict = "，重击！" if crit else "，打中了" if lands else "，大失手" if roll.kept == 1 else "，没打中"
        shown = isinstance(by, Hero)
        dm = f"{roll.text}，护甲等级 {prey.ac}" + (f"。{remark}" if remark else "")
        self.note("fight", f"{by.name}用{name}打{prey.name}" + (f"：{roll.total}" if shown else "") + f"{verdict}。", who=by.who, dm=dm,
                  roll=roll if shown else None, good=lands)
        if lands and harm is not None:
            rolled = roll_amount(harm.times(2) if crit else harm, self.dice)
            self._hurt(prey, max(0, rolled.total), kind, crit=crit)
        return lands

    def foe_attack(self, foe_id: str, place: int, targets: Sequence[str], *, mode: str = "normal") -> None:
        self.going()
        foe = self.foe(foe_id)
        if not foe.hp:
            raise Refusal(f"{foe.name}已经倒下了。")
        if not 0 <= place < len(foe.kind.attacks):
            raise Refusal("先选用什么打。")
        attack = foe.kind.attacks[place]
        prey = [self._target(one) for one in dict.fromkeys(targets)]
        if not prey:
            raise Refusal("先选打谁。")
        if foe.hidden:
            self.reveal(foe_id)
        if attack.save:
            self._foe_save_attack(foe, attack, prey)
            return
        harm = read_amount(attack.dice, what=attack.name) if attack.dice else None
        for one in prey:
            lands = self._strike(foe, one, attack.name, attack.hit, harm, attack.kind, ranged=attack.ranged, mode=mode, remark=attack.note)
            if lands and attack.condition and one.hp and not one.has(attack.condition):
                self.set_condition(one.who, attack.condition)

    def _foe_save_attack(self, foe: Foe, attack: FoeAttack, prey: Sequence[Hero | Foe]) -> None:
        self.note("fight", f"{foe.name}用{attack.name}对付{'、'.join(one.name for one in prey)}！", who=foe.who, dm=attack.note)
        total = roll_amount(read_amount(attack.dice, what=attack.name), self.dice).total if attack.dice else 0
        for one in prey:
            ask = Ask.model_validate({
                "hero_id": one.who, "kind": "save", "what": attack.save, "dc": attack.dc, "reason": attack.name, "dice": str(total) if total else "",
                "kind_of_damage": attack.kind, "half": attack.half, "condition": attack.condition})
            if isinstance(one, Hero):
                self.table.asks.append(ask)
            else:
                self._foe_saves(one, ask)

    def _foe_saves(self, foe: Foe, ask: Ask) -> None:
        doomed = fails_outright(ask.what, foe.condition_names)
        roll = roll_d20(foe.save_bonus(ask.what), self.dice, mode=save_mode(ask.mode, ask.what, foe.condition_names))
        good = not doomed and roll.total >= (ask.dc or 0)
        self.note("fight", f"{foe.name}{'扛住了' if good else '没扛住'}{ask.reason}。", who=foe.who, dm=f"{roll.text}，DC {ask.dc}", good=good,
                  only=self._hidden(foe))
        self._after_save(foe, ask, good)

    # ------------------------------------------------------------ spells and counters
    def cast(
        self, hero_id: str, spell_id: str, *, ring: int = 0, targets: Sequence[str] = (), mode: str = "normal", extra: str = "",
        ritual: bool = False,
    ) -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        spell = next((one for one in hero.spells if one.spell_id == spell_id), None)
        if spell is None:
            raise Refusal("先选一个法术。")
        prey = [self._target(one, hero) for one in dict.fromkeys(targets)]
        if spell.how != "effect" and not prey:
            raise Refusal(f"{spell.name}要选目标。")
        added = [read_amount(extra, what="再加")] if extra.strip() else []
        if ritual and self.table.fight:
            raise Refusal("仪式要十分钟，打架的时候来不及。")
        ring = self._pay_slot(hero, spell, ring, free=ritual)
        remark = self._spend(hero, spell.cast)
        aim = f"，目标是{'、'.join(one.name for one in prey)}" if prey else ""
        higher = f"（{ring} 环）" if spell.level and ring > spell.level else ""
        self.note("fight", f"{hero.name}施放{spell.name}{higher}{aim}。" + (f"{spell.note}" if spell.how == "effect" else ""), who=hero.who, dm=remark)
        if spell.concentration:
            self._stop_concentrating(hero, "换了一个法术")
            hero.concentrating = spell.name
        self._spell_lands(hero, spell, ring, prey, mode, added)

    def _pay_slot(self, hero: Hero, spell: Spell, ring: int, *, free: bool) -> int:
        if not spell.level or free:
            return spell.level
        ring = ring or min((one for one, slot in hero.slots.items() if one >= spell.level and slot.left), default=0)
        slot = hero.slots.get(ring)
        if ring < spell.level or slot is None or not slot.left:
            raise Refusal(f"没有能放{spell.name}的法术位了。")
        slot.left -= 1
        return ring

    def _spell_lands(self, hero: Hero, spell: Spell, ring: int, prey: Sequence[Hero | Foe], mode: str, added: Sequence[Amount]) -> None:
        steps = 1 + sum(hero.level >= mark for mark in (5, 11, 17))
        over = max(0, ring - spell.level)
        power = read_amount(spell.dice, what=spell.name) if spell.dice else Amount(())
        if spell.grows == "dice":
            power = power.times(steps)
        if spell.more:
            more = read_amount(spell.more, what=spell.name)
            for _ in range(over):
                power = power.plus(more)
        if spell.add_ability:
            power = power.plus(Amount((), hero.modifier(hero.spell_ability or "int")))
        shots = spell.shots + spell.more_shots * over + (steps - 1 if spell.grows == "shots" else 0)
        if spell.how == "attack":
            for place in range(max(shots, len(prey))):
                one = prey[place % len(prey)]
                if one.hp or isinstance(one, Hero):
                    self._strike(hero, one, spell.name, hero.spell_hit - self._weary(hero), power, spell.kind,
                                 ranged=spell.reach != "触摸", mode=mode, extra=added)
        elif spell.how == "hit":
            for place, one in enumerate(prey):
                count = shots // len(prey) + (place < shots % len(prey))
                harm = sum(roll_amount(power, self.dice).total for _ in range(count))
                if count:
                    self._hurt(one, harm, spell.kind, cause=spell.name)
        elif spell.how == "save":
            total = roll_amount(power, self.dice).total if spell.dice else 0
            for one in prey:
                ask = Ask.model_validate({
                    "hero_id": one.who, "kind": "save", "what": spell.save or "dex", "dc": hero.spell_dc, "reason": spell.name,
                    "dice": str(total) if total else "", "kind_of_damage": spell.kind, "half": spell.half, "condition": spell.condition})
                if isinstance(one, Hero):
                    self.table.asks.append(ask)
                else:
                    self._foe_saves(one, ask)
        elif spell.how == "heal":
            rolled = roll_amount(power, self.dice)
            for one in prey:
                self._heal(one, rolled.total, spell.name)
        elif spell.dice:
            self.note("roll", f"{spell.name}：{roll_amount(power, self.dice).text}", who=hero.who)

    def use(self, hero_id: str, resource_id: str, *, count: int = 1, target: str = "") -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        counter = next((one for one in hero.resources if one.resource_id == resource_id), None)
        if counter is None:
            raise Refusal("没有这一项。")
        if not 1 <= count <= counter.left:
            raise Refusal(f"{counter.name}用完了。" if not counter.left else f"{counter.name}只剩 {counter.left}。")
        if counter.name == "圣疗":
            touched = self._target(target or hero_id, hero)
            self._spend(hero, "动作")
            counter.left -= count
            self._heal(touched, count, "圣疗")
            return
        counter.left -= count
        self.note("fight", f"{hero.name}用了{counter.name}" + (f"（{count}）" if count > 1 else "") + "。", who=hero.who)
        if counter.name == "回气":
            self._spend(hero, "附赠动作")
            self._heal(hero, roll_amount(read_amount(f"1d10+{hero.level}"), self.dice).total, "回气")

    # ------------------------------------------------------------ rest, growth, belongings
    def rest(self, how: str) -> None:
        self.going()
        if self.table.fight:
            raise Refusal("还在打，歇不了。")
        if how == "over":
            self.table.short_rest = False
            self.note("note", "大家继续上路。")
            return
        if how not in {"short", "long"}:
            raise Refusal("先选怎么休息。")
        self.table.short_rest = how == "short"
        self.note("scene", "短休" if how == "short" else "长休")
        for hero in self._standing():
            for counter in hero.resources:
                if counter.rest == "short" or how == "long" and counter.rest:
                    counter.left = counter.most
            if how == "long" or hero.casting == "pact":
                for slot in hero.slots.values():
                    slot.left = slot.most
            if how == "long":
                self._sleep(hero)

    def _sleep(self, hero: Hero) -> None:
        before = hero.hp
        hero.exhaustion = max(0, hero.exhaustion - 1)
        hero.hp, hero.temp_hp = self._top(hero), 0
        back = hero.level if self.table.edition == "2024" else max(1, hero.level // 2)
        hero.hit_dice_left = min(hero.level, hero.hit_dice_left + back)
        hero.concentrating = ""
        hero.conditions = [one for one in hero.conditions if one.name not in {"昏迷", "倒地", "闪避"}]
        if not before:
            hero.fate, hero.death_passes, hero.death_fails = "up", 0, 0

    def spend_hit_die(self, hero_id: str) -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        if not self.table.short_rest:
            raise Refusal("短休的时候才能用生命骰。")
        if not hero.hit_dice_left:
            raise Refusal("生命骰用完了，长休后会恢复一些。")
        if hero.hp >= self._top(hero):
            raise Refusal("生命是满的，不用花。")
        hero.hit_dice_left -= 1
        self._heal(hero, max(0, roll_amount(Amount(((1, hero.hit_die),), hero.modifier("con")), self.dice).total), "生命骰")

    def give_xp(self, hero_ids: Sequence[str], each: int) -> None:
        if not 1 <= each <= 100000:
            raise Refusal("经验填 1 到 100000。")
        self.table.fight_xp = 0
        ready = []
        for hero in self.heroes(hero_ids):
            hero.xp = min(999999, hero.xp + each)
            if level_for_xp(hero.xp) > hero.level + hero.owed_levels:
                ready.append(hero.name)
        self.note("loot", f"每人得到 {each} 点经验。", dm=f"{'、'.join(ready)}够升级了。" if ready else "")

    def grant_level(self, hero_ids: Sequence[str]) -> None:
        """Also after the ending: that is when people usually go up."""
        for hero in self.heroes(hero_ids):
            if hero.level + hero.owed_levels >= 20:
                raise Refusal(f"{hero.name}已经 20 级了。")
            hero.owed_levels += 1
        self.note("loot", f"{'、'.join(self.hero(one).name for one in dict.fromkeys(hero_ids))}可以升级了！")

    def take_level(self, hero_id: str, *, roll: bool, raises: Sequence[str] = ()) -> None:
        hero = self.hero(hero_id)
        if not hero.owed_levels:
            raise Refusal("现在还不能升级。")
        wanted = [one for one in raises if one]
        if len(wanted) > 2 or any(one not in ABILITIES for one in wanted):
            raise Refusal("最多加两点属性。")
        gained = self.dice.roll(hero.hit_die) if roll else hero.hit_die // 2 + 1
        hero.owed_levels -= 1
        constitution = hero.modifier("con")
        for one in wanted:
            if hero.scores[one] >= 20:
                raise Refusal(f"{ABILITIES[one]}已经到 20 了。")
            hero.scores = {**hero.scores, one: hero.scores[one] + 1}
        if hero.modifier("con") > constitution:
            hero.max_hp += hero.level
            hero.hp += hero.level if hero.hp else 0
        level_up(hero, gained, edition=self.table.edition)
        self.note("loot", f"{hero.name}升到了 {hero.level} 级。", who=hero.who, dm=f"生命骰 {gained}，生命上限 {hero.max_hp}")

    def inspire(self, hero_id: str, on: bool = True) -> None:
        hero = self.hero(hero_id)
        if hero.inspiration != on:
            hero.inspiration = on
            self.note("loot", f"{hero.name}{'得到了激励' if on else '没有激励了'}。", who=hero.who)

    def tire(self, hero_id: str, level: int) -> None:
        hero = self.hero(hero_id)
        if not 0 <= level <= 6:
            raise Refusal("力竭是 0 到 6 级。")
        hero.exhaustion = level
        hero.hp = min(hero.hp, self._top(hero))
        if self.table.edition == "2014":
            costs = "，".join(TIRED_2014[1:level + 1])
        else:
            costs = f"掷 d20 都减 {level * 2}，速度少 {level * 5} 尺"
        self.note("fight", f"{hero.name}的力竭是 {level} 级" + (f"：{costs}。" if level < 6 else "。") if level else f"{hero.name}缓过来了。",
                  who=hero.who)
        if level == 6:
            self._die(hero, "耗尽了力气")

    def give(self, hero_id: str, *, items: Sequence[str] = (), gold: int = 0, silver: int = 0, copper: int = 0, where: str = "") -> None:
        hero = self.hero(hero_id)
        names = [one.strip() for one in items if one.strip()]
        if not names and not (gold or silver or copper):
            raise Refusal("先写给什么。")
        for name in names:
            self._pocket(hero, name)
        coins = {"gold": gold, "silver": silver, "copper": copper}
        for coin, more in coins.items():
            if not 0 <= getattr(hero, coin) + more <= 999999:
                raise Refusal(f"{hero.name}没有那么多钱。" if more < 0 else "钱袋装不下了。")
            setattr(hero, coin, getattr(hero, coin) + more)
        spelled = [f"{more} 枚{label}" for more, label in ((gold, "金币"), (silver, "银币"), (copper, "铜币")) if more > 0]
        lost = [f"{-more} 枚{label}" for more, label in ((gold, "金币"), (silver, "银币"), (copper, "铜币")) if more < 0]
        got = "、".join([*names, *spelled])
        text = "，".join(part for part in (f"得到了{got}" if got else "", f"花掉了{'、'.join(lost)}" if lost else "") if part)
        self.note("loot", f"{hero.name}{text}" + (f"（{where}）" if where else "") + "。", who=hero.who)

    @staticmethod
    def _pocket(hero: Hero, name: str, count: int = 1, note: str = "") -> None:
        same = next((one for one in hero.items if one.name == name and one.note == note), None)
        if same:
            if same.count + count > 9999:
                raise Refusal(f"{hero.name}的{name}太多了，装不下。")
            same.count += count
        elif len(hero.items) >= 80:
            raise Refusal(f"{hero.name}的背包满了。")
        else:
            hero.items.append(Item(name=name, count=count, note=note))

    def hand_over(self, hero_id: str, item_id: str, to: str, count: int = 1) -> None:
        hero, other = self.hero(hero_id), self.hero(to)
        item = next((one for one in hero.items if one.item_id == item_id), None)
        if item is None or other is hero:
            raise Refusal("先选给什么、给谁。")
        if not 1 <= count <= item.count:
            raise Refusal(f"你只有 {item.count} 个。")
        self._pocket(other, item.name, count, item.note)
        self._take(hero, item, count)
        self.note("loot", f"{hero.name}把{item.name}{f'（{count}）' if count > 1 else ''}给了{other.name}。", who=hero.who)

    @staticmethod
    def _take(hero: Hero, item: Item, count: int) -> None:
        if item.count > count:
            item.count -= count
        else:
            hero.items.remove(item)

    def use_item(self, hero_id: str, item_id: str) -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        item = next((one for one in hero.items if one.item_id == item_id), None)
        if item is None:
            raise Refusal("背包里已经没有它了。")
        potion = "治疗药水" in item.name
        if potion:
            self._spend(hero, "附赠动作" if self.table.edition == "2024" else "动作")
        self._take(hero, item, 1)
        self.note("loot", f"{hero.name}用掉了{item.name}。", who=hero.who)
        if potion:
            strong = {"高级": "4d4+4", "极效": "10d4+20", "超级": "8d4+8"}
            dice = next((dice for word, dice in strong.items() if word in item.name), "2d4+2")
            self._heal(hero, roll_amount(read_amount(dice), self.dice).total, item.name)

    def add_item(self, hero_id: str, name: str, *, count: int = 1, note: str = "") -> None:
        hero = self.hero(hero_id)
        if not name.strip():
            raise Refusal("先写东西的名字。")
        self._pocket(hero, name.strip(), count, note.strip())
        self.note("loot", f"{hero.name}在背包里记下了{name.strip()}{f'（{count}）' if count > 1 else ''}。", who=hero.who)

    # ------------------------------------------------------------ what the adventure prepared
    def tell(self, check_id: str, *, passed: bool, text: str, only: Sequence[str] = ()) -> None:
        """Give the players what a check in the adventure was worth."""
        check = next((one for scene in self.table.adventure.scenes for one in scene.checks if one.check_id == check_id), None)
        if check is None:
            raise Refusal("剧本里没有这一条了。")
        if passed and check_id not in self.table.done_checks:
            self.table.done_checks.append(check_id)
        self.table.results = [one for one in self.table.results if one.check_id != check_id]
        self.narrate_kept(text, only)

    def narrate_kept(self, text: str, only: Sequence[str] = ()) -> None:
        """Say something without treating the other waiting rolls as answered."""
        if not text.strip():
            raise Refusal("先写点什么。")
        self.note("say", text, who=DM, only=list(only) or None)

    def give_reward(self, reward_id: str, hero_id: str) -> None:
        reward = next((one for scene in self.table.adventure.scenes for one in scene.rewards if one.reward_id == reward_id), None)
        if reward is None:
            raise Refusal("剧本里没有这一条了。")
        if reward_id in self.table.given:
            raise Refusal("这份已经给过了。")
        self.table.given.append(reward_id)
        if hero_id:
            self.give(hero_id, items=reward.items, gold=reward.gold, where=reward.where)
            return
        heroes = self._standing()
        for place, hero in enumerate(heroes):
            share = reward.gold // len(heroes) + (place < reward.gold % len(heroes))
            mine = reward.items[place::len(heroes)]
            if share or mine:
                self.give(hero.hero_id, items=mine, gold=share, where=reward.where)


def passive(hero: Hero, skill: str) -> int:
    return 10 + hero.skill_bonus(skill, SKILLS[skill][1])

