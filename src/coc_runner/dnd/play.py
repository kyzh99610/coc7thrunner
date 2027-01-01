"""What can happen at a table. Every method changes one ``Table`` or raises ``Refusal`` and changes nothing that is saved.

This file holds the evening itself: scenes, talking, rolls that are asked for, and what the adventure prepared. The rules of a fight are in
``fighting``, ``hurting`` and ``ground``, spells in ``magic``, class powers in ``powers``, belongings in ``packs``, rest and levels in ``resting``."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.dnd.core import DM, check_name, passive
from coc_runner.dnd.fighting import AT_FOES, AT_FRIENDS, QUICK_ACTIONS
from coc_runner.dnd.ideas import TABLES, draw_idea
from coc_runner.dnd.models import Ask, Deed, Ending, Hero, Result, new_id
from coc_runner.dnd.resting import Resting
from coc_runner.dnd.rules import ABILITIES, CONDITIONS, D20, SKILLS, Refusal, combine, fails_outright, read_amount, roll_amount, roll_d20


class Play(Resting):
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
        self.table.status, self.table.short_rest, self.table.shop = "ended", False, False
        self.table.asks, self.table.deeds, self.table.results = [], [], []
        self.note("scene", f"结局：{title}")
        if text.strip():
            self.note("say", text, who=DM)

    def reopen(self) -> None:
        if self.table.status != "ended":
            raise Refusal("这场冒险还没结束。")
        self.table.status, self.table.ending = "playing", None
        self.note("note", "冒险又继续了。")

    def seat_card(self, hero_id: str, made: Hero) -> None:
        """Put a newly made card on a seat of the table."""
        place = self.table.heroes.index(self.hero(hero_id))
        self.table.heroes[place] = made.model_copy(update={"hero_id": hero_id})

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

    def aside(self, text: str, *, hero_id: str = "", only: Sequence[str] = ()) -> None:
        """A word across the table. It is nobody's deed."""
        if not text.strip():
            raise Refusal("先写点什么。")
        self.note("talk", text.strip(), who=self.hero(hero_id).who if hero_id else DM, only=list(only) or None)

    def think_again(self, hero_id: str) -> None:
        """Hearing what would have to be rolled, a player would rather do something else."""
        mine = [one for one in self.table.asks if one.hero_id == hero_id]
        if self.table.fight or not any(one.hero_id == hero_id for one in self.table.deeds) or len(mine) != 1 or mine[0].kind != "check" or mine[0].dice or mine[0].condition or mine[0].together:
            raise Refusal("这一掷躲不开。")
        if len(self.table.asks) > 1 or self.table.results:
            raise Refusal("同伴已经在掷了，这一轮先掷完。")
        self.table.asks = []
        self.table.deeds = [one for one in self.table.deeds if one.hero_id != hero_id]
        self.note("note", f"{self.hero(hero_id).name}改主意了。", who=hero_id)

    def take_back(self, hero_id: str, deed_id: str) -> None:
        deed = next((one for one in self.table.deeds if one.deed_id == deed_id and one.hero_id == hero_id), None)
        if deed is None:
            raise Refusal("主持人已经看过这一条了。")
        self.table.deeds.remove(deed)
        self.note("note", f"{self.hero(hero_id).name}收回了刚才说的。", who=hero_id, only=[hero_id] if deed.private else None)

    def seen(self, *, deeds: Sequence[str] = (), results: Sequence[str] = ()) -> None:
        self.table.deeds = [one for one in self.table.deeds if one.deed_id not in deeds]
        self.table.results = [one for one in self.table.results if one.result_id not in results]

    # ------------------------------------------------------------ rolls that are asked for
    def ask(
        self, hero_ids: Sequence[str], *, what: str, kind: str = "check", dc: int | None = None, mode: str = "normal", tell: bool = True,
        reason: str = "", check_id: str = "", dice: str = "", kind_of_damage: str = "", half: bool = False, condition: str = "",
        together: bool = False, magic: bool = False,
    ) -> None:
        """``together``: everybody makes it when at least half of them do."""
        self.going()
        if what not in ABILITIES and (kind != "check" or what not in SKILLS):
            raise Refusal("先选要掷什么。")
        if dice:
            read_amount(dice, what="伤害")
        if condition and condition not in CONDITIONS:
            raise Refusal("没有这个状态。")
        if together and dc is None:
            raise Refusal("一起掷要先定一个 DC。")
        group = new_id("group")
        for hero in self.heroes(hero_ids):
            if hero.fate == "dead":
                continue
            if any(one.hero_id == hero.hero_id and one.kind == kind and one.what == what and not one.sheds for one in self.table.asks):
                raise Refusal(f"{hero.name}已经有一个一样的检定没掷。")
            ask = Ask.model_validate({
                "group_id": group, "hero_id": hero.hero_id, "kind": kind, "what": what, "dc": dc, "mode": mode, "tell": tell,
                "reason": reason, "check_id": check_id, "dice": dice, "kind_of_damage": kind_of_damage, "half": half,
                "condition": condition, "together": together and kind == "check", "magic": magic,
            })
            if kind == "save":
                ask.mode = combine(ask.mode, self.blood(hero, ask))
            self.table.asks.append(ask)

    def drop_ask(self, ask_id: str) -> None:
        ask = self._ask(ask_id)
        if ask.kind in {"initiative", "concentration", "death"}:
            raise Refusal("这个要掷，可以替他掷。")
        if ask.kind == "hit":
            self.answer_hit(ask, "")
            return
        self.table.asks.remove(ask)

    def _ask(self, ask_id: str, hero_id: str = "") -> Ask:
        ask = next((one for one in self.table.asks if one.ask_id == ask_id and hero_id in {"", one.hero_id}), None)
        if ask is None:
            raise Refusal("这个已经掷过了，或者主持人收回了。")
        return ask

    def answer(
        self, ask_id: str, *, hero_id: str = "", mode: str = "normal", extra: str = "", inspired: bool = False, lent: Sequence[str] = (), choice: str = "",
    ) -> None:
        self.going()
        ask = self._ask(ask_id, hero_id)
        hero = self.hero(ask.hero_id)
        if ask.kind == "hit":
            self.answer_hit(ask, choice)
            return
        if ask.kind == "chance":
            self.answer_chance(ask, choice)
            return
        added = [*([read_amount(extra, what="再加")] if extra.strip() else []), *self.borrow(hero, lent, ask.kind)]
        chosen = combine(ask.mode, mode, "advantage" if self._inspire(hero, inspired) else "normal")
        self.table.asks.remove(ask)
        if ask.kind == "initiative":
            self.roll_initiative(hero, chosen, added)
            return
        if ask.kind == "death":
            worn = "disadvantage" if self._tired(hero, 3) else "normal"
            self._death_save(hero, roll_d20(self._aura(hero) - self._weary(hero), self.dice, mode=combine(chosen, worn), extra=[*added, *self._blessed(hero)], lucky=self._lucky(hero)))
            return
        saving = ask.kind in {"save", "concentration"}
        doomed = ask.kind == "save" and fails_outright(ask.what, hero.condition_names)
        if saving:
            roll = self.save_roll(hero, ask.what, mode=chosen, extra=added)
            title = f"{ABILITIES[ask.what]}豁免"
        else:
            roll = self.check_roll(hero, ask.what, chosen, added)
            title = f"{check_name(ask.what)}检定"
        good = None if ask.dc is None else not doomed and roll.total >= ask.dc
        against = "" if ask.dc is None else f"，DC {ask.dc}，{'过了' if good else '没过'}{'（现在的状态直接失败）' if doomed else ''}"
        self.note("roll", f"{hero.name}的{title}：{roll.total}" + (f"（{ask.reason}）" if ask.reason else ""), who=hero.who,
                  dm=roll.text + against, roll=roll, good=good if ask.tell and not ask.together else None)
        if ask.kind == "concentration":
            if not good:
                self._stop_concentrating(hero, "没稳住")
        elif ask.sheds or good is not None and (ask.dice or ask.condition):
            self._after_save(hero, ask, bool(good))
        else:
            self._remember(ask, hero, title, roll, good)

    def _remember(self, ask: Ask, hero: Hero, title: str, roll: D20, good: bool | None) -> None:
        """Keep a result for the DM. A group check is settled by the last one to roll."""
        self.table.results.append(Result(hero_id=hero.hero_id, what=title, total=roll.total, dc=ask.dc, good=good, reason=ask.reason, check_id=ask.check_id,
                                         group_id=ask.group_id if ask.together else ""))
        del self.table.results[:-20]
        if ask.together and not any(one.group_id == ask.group_id for one in self.table.asks):
            mine = [one for one in self.table.results if one.group_id == ask.group_id]
            passed = sum(bool(one.good) for one in mine)
            made = passed * 2 >= len(mine)
            self.note("roll", f"大家一起的{title}：{'成了' if made else '没成'}。" if ask.tell else f"大家一起的{title}掷完了。", dm=f"{len(mine)} 个人里 {passed} 个过了，{'成了' if made else '没成'}",
                      good=made if ask.tell else None)

    def death_save(self, hero_id: str) -> None:
        """Outside a fight nobody's turn brings the roll, so the DM asks for it."""
        self.going()
        hero = self.hero(hero_id)
        if hero.fate != "dying":
            raise Refusal(f"{hero.name}不用掷死亡豁免。")
        if any(one.kind == "death" and one.hero_id == hero_id for one in self.table.asks):
            raise Refusal(f"{hero.name}的死亡豁免还没掷。")
        self.table.asks.append(Ask(hero_id=hero_id, kind="death", what="con"))

    def idea(self, about: str) -> None:
        """Something for the DM to work with, out of nowhere."""
        if about not in TABLES:
            raise Refusal("先选要什么。")
        self.note("roll", "", who=DM, dm=f"{TABLES[about][0]}：{draw_idea(about, self.dice)}", only=[])

    def roll_for_the_rest(self) -> None:
        """The DM rolls initiative for whoever has not."""
        waiting = [one for one in self.table.asks if one.kind == "initiative"]
        if not waiting:
            raise Refusal("先攻都掷完了。")
        for ask in waiting:
            self.answer(ask.ask_id)

    def check(
        self, hero_id: str, what: str, *, mode: str = "normal", extra: str = "", inspired: bool = False, save: bool = False, lent: Sequence[str] = (),
    ) -> None:
        """A roll the player starts."""
        self.going()
        hero = self.hero(hero_id)
        added = [*([read_amount(extra, what="再加")] if extra.strip() else []), *self.borrow(hero, lent, "save" if save else "check")]
        mode = combine(mode, "advantage" if self._inspire(hero, inspired) else "normal")
        if save:
            if what not in ABILITIES:
                raise Refusal("先选要掷什么。")
            roll, title = self.save_roll(hero, what, mode=mode, extra=added), f"{ABILITIES[what]}豁免"
        else:
            roll, title = self.check_roll(hero, what, mode, added), f"{check_name(what)}检定"
        self.note("roll", f"{hero.name}的{title}：{roll.total}", who=hero.who, dm=roll.text, roll=roll)

    def quiet_check(self, hero_ids: Sequence[str], what: str, dc: int | None = None) -> None:
        """The DM rolls for the heroes behind the screen."""
        lines = []
        for hero in self.heroes(hero_ids):
            roll = self.check_roll(hero, what, "normal")
            verdict = "" if dc is None else "，过了" if roll.total >= dc else "，没过"
            lines.append(f"{hero.name} {roll.total}{verdict}")
        self.note("roll", f"暗骰 {check_name(what)}{f' DC {dc}' if dc else ''}：" + "；".join(lines), who=DM, only=[])

    def throw(self, text: str, *, hero_id: str = "", secret: bool = False) -> None:
        rolled = roll_amount(read_amount(text), self.dice)
        who = self.hero(hero_id).name if hero_id else "主持人"
        self.note("roll", f"{who}掷 {rolled.text}", who=hero_id or DM, only=[] if secret else None)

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

    def give_reward(self, reward_id: str, hero_id: str, *, first: str = "") -> None:
        """To one hero, or shared out among everybody. ``first``: whoever turned it up has the first pick."""
        reward = next((one for scene in self.table.adventure.scenes for one in scene.rewards if one.reward_id == reward_id), None)
        if reward is None:
            raise Refusal("剧本里没有这一条了。")
        if reward_id in self.table.given:
            raise Refusal("这份已经给过了。")
        self.table.given.append(reward_id)
        if hero_id:
            self.give(hero_id, items=reward.items, gold=reward.gold, where=reward.where)
            return
        heroes = sorted(self._standing(), key=lambda one: one.hero_id != first)
        for place, hero in enumerate(heroes):
            share = reward.gold // len(heroes) + (place < reward.gold % len(heroes))
            mine = reward.items[place::len(heroes)]
            if share or mine:
                self.give(hero.hero_id, items=mine, gold=share, where=reward.where)


__all__ = ["AT_FOES", "AT_FRIENDS", "DM", "QUICK_ACTIONS", "Play", "check_name", "passive"]
