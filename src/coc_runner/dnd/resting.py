"""Rest, food, days, and growing stronger."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.dnd.cards import level_up
from coc_runner.dnd.gear import RATION
from coc_runner.dnd.models import Hero, Item, Scene
from coc_runner.dnd.packs import Packs
from coc_runner.dnd.rules import ABILITIES, TIRED_2014, Amount, Refusal, level_for_xp, roll_amount
from coc_runner.dnd.spells import SPELLS

SHORT, LONG = 600, 100000  # rounds that a rest takes, at least
_SONG = ((17, 12), (13, 10), (9, 8), (2, 6))


class Resting(Packs):
    def rest(self, how: str) -> None:
        self.going()
        if self.table.fight:
            raise Refusal("还在打，歇不了。")
        if how == "over":
            self.table.short_rest, self.table.sung = False, []
            self.note("note", "大家继续上路。")
            return
        if how not in {"short", "long"}:
            raise Refusal("先选怎么休息。")
        self.table.short_rest, self.table.sung = how == "short", []
        self.note("scene", "短休" if how == "short" else "长休")
        self._time_passes(long=how == "long")
        for hero in self._standing():
            for counter in hero.resources:
                if counter.rest == "short" or how == "long" and counter.rest:
                    counter.left = counter.most
                elif counter.rest == "one":
                    counter.left = min(counter.most, counter.left + 1)
            if how == "long" or hero.casting == "pact":
                for slot in hero.slots.values():
                    slot.left = slot.most
            if how == "long":
                self._sleep(hero)
            elif hero.calling == "术士" and hero.level >= 20 and not self.new_rules:
                points = next((one for one in hero.resources if one.name == "术法点"), None)
                if points:
                    points.left = min(points.most, points.left + 4)
        if how == "long":
            self.table.day += 1
            self._eat()

    def _time_passes(self, *, long: bool) -> None:
        """An hour or a night ends whatever does not last that long."""
        spent = LONG if long else SHORT
        for hero in self._standing():
            hero.running = {}
            spell = SPELLS.get(hero.concentrating)
            if hero.concentrating and (long or spell and (0 < spell.rounds <= spent or "分钟" in spell.note)):
                self._stop_concentrating(hero, "歇下来的时候")
        for creature in self.everybody():
            for one in [one for one in creature.conditions if one.rounds is not None and one.rounds <= spent or long and one.held and one.name not in {"魅惑", "石化"}]:
                if one in creature.conditions:
                    self.set_condition(creature.who, one.name, on=False, quiet=True, by=one.by)

    def _sleep(self, hero: Hero) -> None:
        before = hero.hp
        hero.exhaustion = max(0, hero.exhaustion - 1)
        hero.shape = None
        hero.conditions = [one for one in hero.conditions if one.name not in {"昏迷", "倒地", "闪避"}]
        hero.hp, hero.temp_hp = self._top(hero), 0
        back = hero.level if self.new_rules else max(1, hero.level // 2)
        hero.hit_dice_left = min(hero.level, hero.hit_dice_left + back)
        hero.concentrating = ""
        if hero.people == "人类" and self.new_rules:
            hero.inspiration = True
        if not before:
            hero.fate, hero.death_passes, hero.death_fails = "up", 0, 0

    def _eat(self) -> None:
        """Whoever carries rations eats one a day, then the shared bag; the DM hears who has nothing."""
        fed, hungry = [], []
        for hero in self._standing():
            own = self._ration(hero.items)
            shared = None if own else self._ration(self.table.stash)
            if own:
                self._take(hero, own, 1)
            elif shared:
                self._take_out(self.table.stash, shared, 1)
            (fed if own or shared else hungry).append(hero.name)
        if fed:
            self.note("note", f"第 {self.table.day} 天。{'、'.join(fed)}各吃掉一份口粮。", dm=f"没有口粮的：{'、'.join(hungry)}" if hungry else "")
        else:
            self.note("note", f"第 {self.table.day} 天。", dm="谁身上都没有口粮。住店或者有人招待就不用管")

    @staticmethod
    def _ration(bag: Sequence[Item]) -> Item | None:
        return next((one for one in bag if one.name == RATION), None)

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
        self._song(hero)

    def _song(self, hero: Hero) -> None:
        """A bard's song makes everybody who spent a die a little better, once in this rest."""
        singer = max((one for one in self._standing() if one.knows("休憩之歌") and one.hp), key=lambda one: one.level, default=None)
        if singer is None or hero.hero_id in self.table.sung:
            return
        self.table.sung = [*self.table.sung, hero.hero_id]
        die = next(die for level, die in _SONG if singer.level >= level)
        self._heal(hero, self.dice.roll(die), "休憩之歌")

    # ------------------------------------------------------------ growing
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

    def not_ready_for(self, scene: Scene) -> list[Hero]:
        """Who is still below the level this place was written for."""
        return [hero for hero in self.table.heroes if hero.made and hero.fate != "dead" and hero.level + hero.owed_levels < scene.meant_for]

    def take_level(self, hero_id: str, *, roll: bool, raises: Sequence[str] = (), path: str = "", style: str = "") -> None:
        hero = self.hero(hero_id)
        if not hero.owed_levels:
            raise Refusal("现在还不能升级。")
        if hero.shape:
            raise Refusal("先变回自己的样子。")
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
        before = {one.name for one in hero.features}, {one.name for one in hero.spells}
        level_up(hero, gained, edition=self.table.edition, path=path.strip()[:200], style=style)
        fresh = [*(one.name for one in hero.features if one.name not in before[0]), *(one.name for one in hero.spells if one.name not in before[1])]
        self.note("loot", f"{hero.name}升到了 {hero.level} 级。" + (f"新会的：{'、'.join(fresh)}。" if fresh else ""), who=hero.who,
                  dm=f"生命骰 {gained}，生命上限 {hero.max_hp}")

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
        costs = f"掷 d20 都减 {level * 2}，速度少 {level * 5} 尺" if self.new_rules else "，".join(TIRED_2014[1:level + 1])
        self.note("fight", f"{hero.name}的力竭是 {level} 级" + (f"：{costs}。" if level < 6 else "。") if level else f"{hero.name}缓过来了。",
                  who=hero.who)
        if level == 6:
            self._die(hero, "耗尽了力气")
