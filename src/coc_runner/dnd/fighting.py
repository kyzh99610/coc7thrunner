"""Fights: who is there, whose turn it is, blows and what they do, and the short moments in which somebody can still answer one."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import NamedTuple

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.core import DM, check_name, passive
from coc_runner.dnd.features import rage_bonus, swings
from coc_runner.dnd.gear import HEALERS_KIT, KIT_USES, plain
from coc_runner.dnd.ground import Moving
from coc_runner.dnd.models import Ask, Attack, Chance, Condition, Creature, Fight, Foe, FoeAttack, FoeKind, Harm, Hero, Turn
from coc_runner.dnd.rules import (
    ABILITIES, BOONS, D20, HELPLESS, MASTERS, MASTERY_NOTES, MASTERY_OF, ONCE, UNTIL_NEXT_TURN, WEAPONS, Amount, Mode, Refusal, attack_mode,
    combine, fails_outright, read_amount, roll_amount, roll_d20,
)

QUICK_ACTIONS = {
    "闪避": "闪避，看着每一个敌人", "撤离": "撤离，走开时不会被借机攻击", "冲刺": "冲刺，这一轮多走一倍", "帮忙": "帮了同伴一把",
    "躲藏": "想躲起来", "擒抱": "想抓住对方", "推倒": "想把对方推倒", "急救": "蹲下来急救", "挣脱": "想挣脱出来", "站起来": "站了起来",
    "准备": "准备好了，等着时机", "找东西": "停下来找东西",
}
AT_FOES, AT_FRIENDS = frozenset({"擒抱", "推倒"}), frozenset({"帮忙", "急救"})
SHIELD_SPELL = "护盾术"
_UNEASY = frozenset({"怪异", "邪魔", "元素", "精类", "天界", "不死"})


class Blow(NamedTuple):
    """A d20 against somebody's armour class."""

    roll: D20
    lands: bool
    crit: bool
    mode: Mode


def weapon_name(attack: Attack) -> str:
    return plain(attack.name)[0]


class Fighting(Moving):
    # ------------------------------------------------------------ who is there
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
                self.place(foe)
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

    # ------------------------------------------------------------ beginning, turns, end
    def start_fight(self, *, surprised: Sequence[str] = (), ground: bool | None = None) -> None:
        """``ground``: whether there is a map. Unsaid, there is one if the scene has one."""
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
        late = "disadvantage" if self.new_rules else "normal"
        for foe in self.table.foes:
            foe.used = []
            if foe.hp and not foe.captive:
                self._enter(foe.who, roll_d20(foe.initiative, self.dice, mode=late if foe.who in fight.surprised else "normal"))
        self.table.asks = [one for one in self.table.asks if one.kind != "initiative"]
        for hero in self._standing():
            hero.shot = {}
            quick = "advantage" if hero.knows("野性直觉") or hero.has("得到帮助") or self.new_rules and hero.has("隐形") else "normal"
            self.table.asks.append(Ask.model_validate({
                "hero_id": hero.hero_id, "kind": "initiative", "what": "dex", "mode": combine(late if hero.who in fight.surprised else "normal", quick)}))
        if ground or ground is None and self.table.scene.ground:
            self.lay_ground()

    def roll_initiative(self, hero: Hero, mode: str, extra: Sequence[Amount]) -> None:
        bonus = hero.initiative + self._jack(hero) - self._weary(hero)
        mode = combine(mode, "disadvantage" if self._tired(hero, 1) or {"中毒", "恐慌"} & set(hero.condition_names) else "normal")
        roll = roll_d20(bonus, self.dice, extra=extra, mode=mode, lucky=self._lucky(hero))
        self._enter(hero.who, roll)
        self.note("roll", f"{hero.name}的先攻：{roll.total}", who=hero.who, dm=roll.text, roll=roll)
        self._begin_rounds()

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
        if fight is None:
            return
        if fight.ground:
            fight.ground.spots = {one: spot for one, spot in fight.ground.spots.items() if one != who}
        place = next((n for n, one in enumerate(fight.order) if one.who == who), None)
        if place is None:
            return
        its_turn = fight.current == who
        del fight.order[place]
        if place < fight.at:
            fight.at -= 1
        elif its_turn and fight.order:
            self._advance(here=True)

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
            self._wear_off(ending)
        self._advance()

    def _wear_off(self, ending: Hero | Foe) -> None:
        """The end of somebody's turn: things run out, and some can be shaken off."""
        for one in list(ending.conditions):
            if one not in ending.conditions:
                continue
            if one.save and one.dc and ending.hp:
                if isinstance(ending, Hero):
                    if not any(ask.sheds == one.name and ask.hero_id == ending.who for ask in self.table.asks):
                        self.call_for_save(ending, what=one.save, dc=one.dc, reason=f"甩掉{one.name}", sheds=one.name, magic=bool(one.held))
                else:
                    roll = self.save_roll(ending, one.save, mode="advantage" if one.held and ending.kind.magic_proof else "normal")
                    good = roll.total >= one.dc and not fails_outright(one.save, ending.condition_names)
                    self.note("fight", f"{ending.name}{'缓过来了' if good else f'还是{one.name}'}。", who=ending.who, dm=f"{roll.text}，DC {one.dc}", good=good,
                              only=self._hidden(ending))
                    self.shaken(ending, one.name, good)
                    if good:
                        continue
            if one.rounds is None:
                continue
            if one.rounds > 1:
                one.rounds -= 1
            elif ending.has(one.name):
                self.set_condition(ending.who, one.name, on=False, by=one.by)

    def shaken(self, creature: Creature, name: str, good: bool) -> None:
        """After another save against something that holds on."""
        one = next((one for one in creature.conditions if one.name == name and one.save), None)
        if one is None:
            return
        if good:
            for other in [other for other in creature.conditions if other is one or one.held and (other.held, other.by) == (one.held, one.by)]:
                self.set_condition(creature.who, other.name, on=False, quiet=True, by=other.by)
        elif one.held == "睡眠术" and name == "失能":  # the 2024 spell: first dazed, then asleep
            self.set_condition(creature.who, "失能", on=False, quiet=True)
            self.set_condition(creature.who, "昏迷", rounds=10, held=one.held, by=one.by)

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
        fight.spent, fight.once, fight.cast, fight.chances = [], [], [], []
        fight.actions, fight.swings, fight.extra = 2 if creature.has("加速") else 1, 0, 0
        if fight.ground:
            fight.ground.moved, fight.ground.dashed, fight.ground.leap = 0, 0, 0
            fight.ground.free = [one for one in fight.ground.free if one != creature.who]
        fight.reacted = [one for one in fight.reacted if one != creature.who]
        creature.conditions = [one for one in creature.conditions if one.name not in UNTIL_NEXT_TURN]
        if creature.who in fight.surprised and fight.round == 1 and not self.new_rules:
            self.note("fight", f"{creature.name}还没反应过来。", who=creature.who, only=self._hidden(creature))
            fight.surprised.remove(creature.who)
            return False
        if isinstance(creature, Hero):
            self._hero_begins(creature)
        else:
            self._foe_begins(creature)
        return True

    def _hero_begins(self, hero: Hero) -> None:
        if hero.fate == "dying":
            self.table.asks = [one for one in self.table.asks if not (one.kind == "death" and one.hero_id == hero.hero_id)]
            self.table.asks.append(Ask(hero_id=hero.hero_id, kind="death", what="con"))
        brave = next((one for one in hero.conditions if one.name == "英雄气概" and one.dice), None)
        if brave:
            self.lend_hp(hero, int(brave.dice), "英雄气概")
        if hero.knows("幸存者") and 0 < hero.hp <= self._top(hero) // 2:
            self._heal(hero, 5 + hero.modifier("con"), "幸存者")

    def _foe_begins(self, foe: Foe) -> None:
        for name in list(foe.used):
            attack = next((one for one in foe.kind.attacks if one.name == name), None)
            if attack is None or attack.recharge > 6:
                continue
            face = self.dice.roll(6)
            if face >= attack.recharge:
                foe.used = [one for one in foe.used if one != name]
            self.note("roll", f"{foe.name}的{name}：掷出 {face}，{'又能用了' if face >= attack.recharge else '还没缓过来'}。", who=DM, only=[])
        if foe.kind.regrows and foe.hp < foe.max_hp and not foe.burnt:
            self._heal(foe, foe.kind.regrows, "伤口自己合上了")
        foe.burnt = False

    def end_fight(self) -> None:
        fight = self.table.fight
        if fight is None:
            raise Refusal("现在没有在打。")
        for ask in [one for one in self.table.asks if one.kind == "hit"]:
            self.answer_hit(ask, "")
        beaten_now = {turn.who for turn in fight.order}  # A prisoner from an earlier fight was counted then.
        fallen = [foe for foe in self.table.foes if not foe.friendly and (foe.who in beaten_now if foe.captive else not foe.hp)]
        self.table.fight = None
        self.table.asks = [one for one in self.table.asks if one.kind not in {"initiative", "death", "chance"} and not one.sheds]
        self.table.foes = [foe for foe in self.table.foes if foe.hp]
        self.table.fight_xp = sum(foe.kind.xp for foe in fallen)
        self.note("scene", "停手了")
        self._minute_passes()
        self._gather_arrows()

    def _minute_passes(self) -> None:
        """Nobody counts rounds any more, so whatever lasts a minute or less is over."""
        for creature in self.everybody():
            brief = [one for one in creature.conditions if one.rounds is not None and one.rounds <= 10 or one.name in UNTIL_NEXT_TURN | ONCE]
            if isinstance(creature, Hero):
                if creature.concentrating and any(one.held == creature.concentrating and one.by == creature.who and one in other.conditions and one.rounds is not None
                                                  and one.rounds <= 10 for other in self.everybody() for one in other.conditions):
                    self._stop_concentrating(creature, "松了一口气")
                creature.running = {name: ring for name, ring in creature.running.items() if name == creature.concentrating}
            for one in brief:
                if one in creature.conditions:
                    self.set_condition(creature.who, one.name, on=False, quiet=one.name in BOONS, by=one.by)

    def _gather_arrows(self) -> None:
        found = []
        for hero in self.table.heroes:
            for name, gone in hero.shot.items():
                if gone >= 2:
                    self._pocket(hero, name, gone // 2)
                    found.append(f"{hero.name} {gone // 2} 支{name}")
            hero.shot = {}
        if found:
            self.note("loot", f"捡回了一些还能用的：{'，'.join(found)}。")

    # ------------------------------------------------------------ what a turn allows
    def _spend(self, hero: Hero, cost: str) -> str:
        """Mark what a hero used. Outside a fight nothing is counted. Returns a remark for the DM."""
        fight = self.table.fight
        if fight is None or not cost:
            return ""
        if not fight.round:
            raise Refusal("先攻还没掷完。")
        if fight.current != hero.who or cost == "反应":
            if {"减速", "被驱散"} & set(hero.condition_names):
                raise Refusal("现在的状态没有反应。")
            if hero.who in fight.reacted:
                raise Refusal("现在不是你的回合，反应也用过了。" if fight.current != hero.who else "这一轮的反应用过了。")
            fight.reacted = [*fight.reacted, hero.who]
            return "用了反应"
        kind = "附赠动作" if cost == "附赠动作" else "动作"
        if fight.spent.count(kind) >= (fight.actions if kind == "动作" else 1):
            return f"这一轮已经用过{kind}"
        fight.spent = [*fight.spent, kind]
        return ""

    def _spend_blow(self, hero: Hero, cost: str) -> str:
        """One blow. The attack action holds more than one for trained fighters."""
        fight = self.table.fight
        if fight is None or cost == "反应" or fight.current != hero.who or not fight.round:
            return self._spend(hero, cost)
        if cost == "附赠动作":
            if fight.extra:
                fight.extra -= 1
                return ""
            return self._spend(hero, cost)
        if fight.swings:
            fight.swings -= 1
            return ""
        remark = self._spend(hero, "动作")
        if not remark:
            fight.swings = swings(hero.calling, hero.level, tuple(one.name for one in hero.features)) - 1
        return remark

    def _once(self, key: str) -> bool:
        """Whether something that works once a turn is still free; from now on it is not."""
        fight = self.table.fight
        if fight is None:
            return True
        if key in fight.once:
            return False
        fight.once = [*fight.once, key]
        return True

    # ------------------------------------------------------------ actions without a weapon
    def quick(self, hero_id: str, what: str, *, bonus: bool = False, target: str = "", words: str = "") -> None:
        """Everything a hero can do in a turn without a weapon or a spell."""
        hero = self.hero(hero_id)
        self.awake(hero)
        if what not in QUICK_ACTIONS:
            raise Refusal("先选一个动作。")
        if self.table.fight and self.table.fight.current != hero_id:
            raise Refusal("现在不是你的回合。")
        cost = "附赠动作" if bonus else "动作"
        if what in {"擒抱", "推倒"}:
            self._wrestle(hero, self._target(target, hero), what)
            return
        if what == "急救":
            self._first_aid(hero, self.hero(target), cost)
            return
        if what == "挣脱":
            self._break_free(hero, cost)
            return
        if what == "站起来":
            self._stand_up(hero)
            return
        friend = self._target(target, hero) if what == "帮忙" and target and target != hero_id else None
        remark = self._spend(hero, cost)
        if friend:
            asleep = next((one for one in friend.conditions if one.held in {"睡眠术", "催眠图纹"}), None)
            self.note("fight", f"{hero.name}{'把' if asleep else '帮了'}{friend.name}{'摇醒了' if asleep else '一把'}。", who=hero.who, dm=remark)
            if asleep:
                self.set_condition(friend.who, asleep.name, on=False)
                return
            self.set_condition(friend.who, "得到帮助", rounds=1, by=hero.who, quiet=True)
            return
        self.note("fight", f"{hero.name}{QUICK_ACTIONS[what]}{f'：{words.strip()}' if words.strip() else ''}。", who=hero.who, dm=remark)
        if what == "闪避":
            hero.conditions = [*(one for one in hero.conditions if one.name != "闪避"), Condition(name="闪避")]
        elif what == "躲藏":
            self.hide(hero)
        elif self.table.fight and self.table.fight.ground:
            ground = self.table.fight.ground
            if what == "冲刺":
                ground.dashed += 1
            elif what == "撤离":
                ground.free = [*ground.free, hero.who]

    def hide(self, hero: Hero) -> None:
        roll = self.check_roll(hero, "stealth", "normal")
        eyes = max((passive(foe, "perception") for foe in self.table.foes if foe.fights and not HELPLESS & set(foe.condition_names)), default=None)
        dc = None if eyes is None else max(eyes, 15) if self.new_rules else eyes
        good = None if dc is None or not self.table.fight else roll.total >= dc
        self.note("roll", f"{hero.name}的敏捷（隐匿）检定：{roll.total}", who=hero.who, roll=roll,
                  dm=roll.text + ("" if dc is None else f"，敌人的被动察觉最高 {eyes}，{'藏住了' if roll.total >= dc else '没藏住'}。要有遮挡才能躲"))
        if good and "妖火" not in hero.condition_names:
            self.set_condition(hero.who, "躲藏", rounds=10)

    def _wrestle(self, hero: Hero, prey: Hero | Foe, what: str) -> None:
        self._must_reach(hero, prey, 5)
        remark = self._spend_blow(hero, "动作")
        against = "acrobatics" if self._skill(prey, "acrobatics") > self._skill(prey, "athletics") else "athletics"
        helpless = bool(HELPLESS & set(prey.condition_names))
        if self.new_rules:
            dc = 8 + hero.modifier("str") + hero.proficiency
            ability = "dex" if prey.save_bonus("dex") > prey.save_bonus("str") else "str"
            theirs = self.save_roll(prey, ability)
            good, dm = helpless or theirs.total < dc, f"{prey.name}的{ABILITIES[ability]}豁免 {theirs.text}，DC {dc}"
            self.note("fight", f"{hero.name}{what}{prey.name}：{'成了' if good else '没成'}。", who=hero.who, dm=f"{dm}{f'。{remark}' if remark else ''}", good=good)
        else:
            mine = self.check_roll(hero, "athletics", "normal")
            theirs = self.foe_check(prey, against) if isinstance(prey, Foe) else self.check_roll(prey, against, "normal")
            dc, good = 10, helpless or mine.total > theirs.total
            self.note("fight", f"{hero.name}{what}{prey.name}：{mine.total}，{'成了' if good else '没成'}。", who=hero.who, roll=mine, good=good,
                      dm=f"{mine.text}；{prey.name}的{check_name(against)} {theirs.text}{f'。{remark}' if remark else ''}")
            dc = mine.total
        if good:
            self.set_condition(prey.who, "被擒抱" if what == "擒抱" else "倒地", by=hero.who, dc=dc)

    @staticmethod
    def _skill(creature: Hero | Foe, skill: str) -> int:
        return passive(creature, skill) - 10

    def _break_free(self, hero: Hero, cost: str) -> None:
        held = next((one for one in hero.conditions if one.name in {"被擒抱", "束缚"}), None)
        if held is None:
            raise Refusal("现在没有什么困住你。")
        remark = self._spend(hero, cost)
        what = "str" if held.name == "束缚" else "acrobatics" if self._skill(hero, "acrobatics") > self._skill(hero, "athletics") else "athletics"
        roll = self.check_roll(hero, what, "normal")
        good = roll.total >= held.dc
        self.note("fight", f"{hero.name}想挣脱出来：{roll.total}，{'成了' if good else '没成'}。", who=hero.who, roll=roll, good=good,
                  dm=f"{roll.text}，DC {held.dc}{f'。{remark}' if remark else ''}")
        if good:
            self.set_condition(hero.who, held.name, on=False)

    def _first_aid(self, hero: Hero, friend: Hero, cost: str) -> None:
        if friend.fate != "dying":
            raise Refusal(f"{friend.name}现在不用急救。")
        self._must_reach(hero, friend, 5)
        kit = next((one for one in hero.items if one.name == HEALERS_KIT), None)
        remark = self._spend(hero, cost)
        if kit:
            kit.uses = (kit.uses or KIT_USES) - 1
            self.note("fight", f"{hero.name}用治疗包给{friend.name}急救（还能用 {kit.uses} 次）。", who=hero.who, dm=remark)
            if not kit.uses:
                self._take(hero, kit, 1)
            self.steady(friend.hero_id)
            return
        roll = self.check_roll(hero, "medicine", "normal")
        good = roll.total >= 10
        self.note("fight", f"{hero.name}给{friend.name}急救：{roll.total}，{'止住了血' if good else '血没有止住'}。", who=hero.who, roll=roll, good=good,
                  dm=f"{roll.text}，DC 10{f'。{remark}' if remark else ''}")
        if good:
            self.steady(friend.hero_id)

    def _stand_up(self, hero: Hero) -> None:
        if not hero.has("倒地"):
            raise Refusal("你本来就站着。")
        if not self.pace(hero):
            raise Refusal("现在站不起来。")
        fight = self.table.fight
        if fight and fight.ground:
            self._walk(hero, self.pace(hero) // 2)
        self.set_condition(hero.who, "倒地", on=False, quiet=True)
        self.note("fight", f"{hero.name}站了起来，花了一半的速度。", who=hero.who)

    # ------------------------------------------------------------ a hero's blows
    def attack(
        self, hero_id: str, attack_id: str, target: str, *, mode: str = "normal", both_hands: bool = False, extra_hit: str = "",
        extra_damage: str = "", bonus_action: bool = False, inspired: bool = False, offhand: bool = False, reckless: bool = False,
        flank: bool = False, smite: str = "", lent: Sequence[str] = (), anywhere: bool = False,
    ) -> None:
        """``flank``: a friend stands next to the target. ``smite``: the ring to burn on a hit, with a ``c`` in front only on a critical one."""
        hero = self.hero(hero_id)
        self.awake(hero)
        weapon = next((one for one in hero.attacks if one.attack_id == attack_id), None)
        beastly = attack_id.startswith("shape:")
        if weapon is None and not beastly:
            raise Refusal("先选用什么打。")
        prey = self._target(target, hero)
        if weapon is None:
            self._beast_blow(hero, attack_id.removeprefix("shape:"), prey, mode)
            return
        if hero.shape:
            raise Refusal("变成野兽的时候拿不了武器。")
        known = WEAPONS.get(weapon_name(weapon))
        ranged, odds = self._reach(hero, prey, weapon.reach, weapon.ranged, anywhere=anywhere)
        light = weapon.light or known is not None and known.light
        two_handed = both_hands and bool(weapon.both_hands) or known is not None and known.heavy_grip
        strong = not ranged and weapon.ability == "str"
        harm = read_amount(weapon.both_hands if both_hands and weapon.both_hands else weapon.dice, what=weapon.name)
        flat = weapon.bonus
        if weapon.add_ability and (not offhand or hero.style == "双武器" or hero.modifier(weapon.ability) < 0):
            flat += hero.modifier(weapon.ability)
        if hero.style == "对决" and not ranged and not two_handed and not offhand and weapon_name(weapon) != "徒手":
            flat += 2
        if strong and hero.has("狂暴"):
            flat += rage_bonus(hero.level)
        harm = harm.plus(Amount((), flat))
        if extra_damage.strip():
            harm = harm.plus(read_amount(extra_damage, what="额外伤害"))
        added = [read_amount(extra_hit, what="额外命中")] if extra_hit.strip() else []
        deft = offhand and self.new_rules and hero.calling in MASTERS and MASTERY_OF.get(weapon_name(weapon)) == "轻快"
        if reckless:
            if not hero.knows("鲁莽攻击"):
                raise Refusal("你还不会鲁莽攻击。")
            self.set_condition(hero.who, "鲁莽攻击", quiet=True)
        remarks = [self._spend_blow(hero, "" if deft else "附赠动作" if bonus_action or offhand else "动作")]
        remarks += ["副手要用轻型武器"] if offhand and not light else []
        remarks += [self._shoot(hero, weapon.ammo or (known.ammo if known else ""))]
        added += self.borrow(hero, lent, "attack")
        mode = combine(mode, odds, "advantage" if self._inspire(hero, inspired) else "normal", self._opening(hero, prey))
        blow = self._throw_blow(hero, prey, weapon.name, hero.attack_bonus(weapon), ranged=ranged, mode=mode, extra=added, crit_from=hero.crit_from,
                                strong=strong, remark="，".join(one for one in remarks if one))
        if blow is None:
            return
        mastery = MASTERY_OF.get(weapon_name(weapon), "") if self.new_rules and hero.calling in MASTERS else ""
        if blow.lands:
            reroll = hero.style == "巨武器" and two_handed and not ranged
            parts = [(self._harm(harm, blow.crit, reroll), weapon.kind)]
            parts += self._riders(hero, prey, weapon, known, blow, ranged=ranged, flank=flank, smite=smite, two_handed=two_handed)
            self._hurt(prey, parts, crit=blow.crit, by=hero, plain=self._ordinary(hero, weapon, prey))
            if mastery and prey.hp:
                self._mastery(hero, prey, mastery, weapon)
        elif mastery == "擦伤" and hero.modifier(weapon.ability) > 0:
            self._hurt(prey, [(hero.modifier(weapon.ability), weapon.kind)], cause="擦伤", by=hero, plain=self._ordinary(hero, weapon, prey))

    @staticmethod
    def _ordinary(hero: Hero, weapon: Attack, prey: Creature) -> bool:
        """A weapon without magic, and without silver where that would do."""
        if weapon.bonus > 0 or weapon.magic or {"神圣武器", "魔化武器"} & set(hero.condition_names):
            return False
        if weapon_name(weapon) == "徒手" and hero.knows("气贯拳脚"):
            return False
        return not (isinstance(prey, Foe) and prey.kind.silver and "银" in weapon.name)

    def _harm(self, amount: Amount, crit: bool, reroll: bool = False) -> int:
        if crit:
            amount = amount.times(2)
        if not reroll:
            return max(0, roll_amount(amount, self.dice).total)
        total = amount.flat
        for count, sides in amount.dice:
            for _ in range(abs(count)):
                face = self.dice.roll(sides)
                face = self.dice.roll(sides) if face <= 2 else face
                total += face if count > 0 else -face
        return max(0, total)

    def _shoot(self, hero: Hero, ammo: str) -> str:
        """An arrow leaves the quiver. Groups that do not count them have none in the bag, and nothing happens."""
        quiver = next((one for one in hero.items if one.name == ammo), None) if ammo else None
        if quiver is None:
            return ""
        last = quiver.count == 1
        self._take(hero, quiver, 1)
        if self.table.fight:
            hero.shot = {**hero.shot, ammo: hero.shot.get(ammo, 0) + 1}
        if last:
            self.note("fight", f"这是{hero.name}的最后一支{ammo}。", who=hero.who)
        return "最后一支了" if last else ""

    def _opening(self, by: Creature, prey: Creature) -> str:
        """Advantage that only one person has against this target."""
        return "advantage" if any(one.name == "露出破绽" and one.by == by.who for one in prey.conditions) else "normal"

    def _riders(
        self, hero: Hero, prey: Hero | Foe, weapon: Attack, known: object, blow: Blow, *, ranged: bool, flank: bool, smite: str, two_handed: bool,
    ) -> list[tuple[int, str]]:
        """Everything a weapon hit brings along, each once it is certain."""
        parts: list[tuple[int, str]] = []

        def add(dice: str, kind: str) -> None:
            parts.append((self._harm(read_amount(dice), blow.crit), kind))

        finesse = weapon.finesse or getattr(known, "finesse", False) or weapon.ability == "dex"
        if hero.knows("偷袭") and (ranged or finesse) and (blow.mode == "advantage" or blow.mode == "normal" and self._flanked(hero, prey, flank)) and self._once("偷袭"):
            add(f"{(hero.level + 1) // 2}d6", weapon.kind)
        if smite:
            parts += self._smite(hero, prey, smite, blow, ranged=ranged)
        if hero.knows("强化至圣斩") and not ranged:
            add("1d8", "光耀")
        if hero.knows("神圣打击") and self._once("神圣打击"):
            add("2d8" if hero.level >= 14 else "1d8", "光耀")
        if hero.knows("猎人的猎物") and prey.hp < self._top(prey) and self._once("巨像杀手"):
            add("1d8", weapon.kind)
        if hero.has("神恩"):
            add("1d4", "光耀")
        burning = next((one for one in hero.conditions if one.name == "灼热斩击" and one.dice), None)
        if burning and not ranged:
            add(burning.dice, "火焰")
            self.set_condition(hero.who, "灼热斩击", on=False, quiet=True)
            self._spell_over(burning)
        if any(one.name == "猎人印记" and one.by == hero.who for one in prey.conditions):
            add("1d6", weapon.kind)
        parts += self._cursed(hero, prey, blow.crit)
        if blow.crit and not ranged:
            dice = read_amount(weapon.both_hands if two_handed and weapon.both_hands else weapon.dice).dice
            more = (hero.people == "半兽人") + (hero.knows("凶蛮重击") and 1 + (hero.level >= 13) + (hero.level >= 17))
            if dice and more:
                parts.append((sum(self.dice.roll(dice[0][1]) for _ in range(more)), weapon.kind))
        return parts

    def _cursed(self, by: Creature, prey: Creature, crit: bool) -> list[tuple[int, str]]:
        if any(one.name == "妖术" and one.by == by.who for one in prey.conditions):
            return [(self._harm(read_amount("1d6"), crit), "黯蚀")]
        return []

    def _flanked(self, hero: Hero, prey: Creature, said: bool) -> bool:
        """Whether a friend of the hero stands next to the target. Without a map the player says so."""
        ground = self.table.fight.ground if self.table.fight else None
        if ground is None:
            return said
        return any((self._gap(one, prey) or 99) <= 5 for one in self.everybody() if one is not hero and one is not prey and one.hp and not HELPLESS & set(one.condition_names)
                   and (isinstance(one, Hero) or one.friendly))

    def _smite(self, hero: Hero, prey: Creature, smite: str, blow: Blow, *, ranged: bool) -> list[tuple[int, str]]:
        ring = int(smite.removeprefix("c")) if smite.removeprefix("c").isdigit() else 0
        slot = hero.slots.get(ring)
        if not hero.knows("至圣斩") or ranged or slot is None or smite.startswith("c") and not blow.crit:
            return []
        if not slot.left:
            self.note("fight", f"没有 {ring} 环法术位了，至圣斩没有用出来。", who=hero.who, only=[hero.who])
            return []
        if self.new_rules:
            if not self._once("至圣斩"):
                return []
            self._spend(hero, "附赠动作")
        slot.left -= 1
        count = ring + 1 if self.new_rules else min(5, ring + 1)
        count += isinstance(prey, Foe) and prey.sort in {"不死", "邪魔"}
        self.note("fight", f"{hero.name}的武器亮了起来：至圣斩（{ring} 环）！", who=hero.who)
        return [(self._harm(read_amount(f"{count}d8"), blow.crit), "光耀")]

    def _mastery(self, hero: Hero, prey: Hero | Foe, mastery: str, weapon: Attack) -> None:
        if mastery == "削弱":
            self.set_condition(prey.who, "被嘲弄", rounds=1, by=hero.who, quiet=True)
        elif mastery == "恼扰":
            self.set_condition(prey.who, "露出破绽", rounds=2, by=hero.who, quiet=True)
        elif mastery == "绊倒" and not prey.has("倒地"):
            dc = 8 + hero.modifier(weapon.ability) + hero.proficiency
            roll = self.save_roll(prey, "con")
            self.note("fight", f"{prey.name}{'站稳了' if roll.total >= dc else '被绊倒了'}。", who=prey.who, dm=f"{roll.text}，DC {dc}", only=self._hidden(prey))
            if roll.total < dc:
                self.set_condition(prey.who, "倒地", quiet=True)
        elif mastery in {"拖慢", "推开"}:
            self.note("fight", f"{mastery}：{MASTERY_NOTES[mastery]}。", who=hero.who)

    def _beast_blow(self, hero: Hero, place: str, prey: Hero | Foe, mode: str) -> None:
        shape = hero.shape
        attack = shape.attacks[int(place)] if shape and place.isdigit() and int(place) < len(shape.attacks) else None
        if attack is None or shape is None:
            raise Refusal("先选用什么打。")
        ranged, odds = self._reach(hero, prey, attack.reach, attack.ranged)
        fight = self.table.fight
        if fight and fight.current == hero.who and shape.combo and not fight.swings:
            remark = self._spend(hero, "动作")
            fight.swings = 0 if remark else len(shape.combo) - 1
        else:
            remark = self._spend_blow(hero, "动作")
        blow = self._throw_blow(hero, prey, attack.name, attack.hit, ranged=ranged, mode=combine(mode, odds, self._opening(hero, prey)), remark=remark)
        if blow and blow.lands:
            self._hurt(prey, self._foe_parts(attack, blow.crit), crit=blow.crit, by=hero, plain=True)
            self._after_blow(hero, attack, prey)

    def _throw_blow(
        self, by: Hero | Foe, prey: Hero | Foe, name: str, bonus: int, *, ranged: bool, mode: str, extra: Sequence[Amount] = (), crit_from: int = 20,
        remark: str = "", strong: bool = False,
    ) -> Blow | None:
        """Roll against the armour class and write it down. Nothing when the attacker cannot bring itself to strike."""
        refuge = next((one for one in prey.conditions if one.name == "庇护"), None)
        if refuge and isinstance(by, Foe):
            roll = self.save_roll(by, "wis")
            if roll.total < refuge.dc:
                self.note("fight", f"{by.name}对{prey.name}下不了手。", who=by.who, dm=f"感知豁免 {roll.text}，DC {refuge.dc}。可以换一个目标")
                return None
        if by.has("庇护"):
            self.set_condition(by.who, "庇护", on=False)
        shy = isinstance(by, Foe) and by.sort in _UNEASY and prey.has("防护善恶")
        close = ranged and self._crowded(by)
        near = None if ranged and self._gap(by, prey) is None else (self._gap(by, prey) or 0) <= 5
        odds = attack_mode(combine(mode, "disadvantage" if shy or close else "normal"), attacker=by.condition_names, target=prey.condition_names,
                           ranged=ranged if near is None else not near, tired=self._tired(by, 3), strong=strong)
        if isinstance(prey, Hero) and prey.knows("飘忽不定") and odds == "advantage" and not HELPLESS & set(prey.condition_names):
            odds = "normal"
        roll = roll_d20(bonus - self._weary(by), self.dice, mode=odds, extra=[*extra, *self._blessed(by)], lucky=self._lucky(by))
        crit = roll.kept >= crit_from
        guard = prey.guard
        lands = crit or roll.kept != 1 and roll.total >= guard
        crit = crit or lands and (near if near is not None else not ranged) and bool({"麻痹", "昏迷"} & set(prey.condition_names))
        verdict = "，重击！" if crit else "，打中了" if lands else "，大失手" if roll.kept == 1 else "，没打中"
        shown = isinstance(by, Hero)
        dm = f"{roll.text}，护甲等级 {guard}" + (f"。{remark}" if remark else "")
        self.note("fight", f"{by.name}用{name}打{prey.name}" + (f"：{roll.total}" if shown else "") + f"{verdict}。", who=by.who, dm=dm,
                  roll=roll if shown else None, good=lands)
        for spent in (one for one in list(by.conditions) if one.name in ONCE):
            self.set_condition(by.who, spent.name, on=False, quiet=True)
        self._unseen_no_more(by)
        for spent in (one for one in list(prey.conditions) if one.name == "引导箭" or one.name == "露出破绽" and one.by == by.who):
            self.set_condition(prey.who, spent.name, on=False, quiet=True, by=spent.by)
        fight = self.table.fight
        if fight:
            fight.aimed = {**fight.aimed, by.who: prey.who}
        return Blow(roll, lands, crit, odds)

    # ------------------------------------------------------------ a foe's blows
    def foe_attack(self, foe_id: str, place: int, targets: Sequence[str], *, mode: str = "normal", anywhere: bool = False) -> None:
        """``place`` -1 is everything the creature does in one action."""
        self.going()
        foe = self.foe(foe_id)
        if not foe.hp:
            raise Refusal(f"{foe.name}已经倒下了。")
        if HELPLESS & set(foe.condition_names):
            raise Refusal(f"{foe.name}现在动不了。")
        prey = [self._target(one) for one in dict.fromkeys(targets) if one]
        if not prey:
            raise Refusal("先选打谁。")
        if place == -1 and foe.kind.combo:
            self._combo(foe, prey, mode)
            return
        if not 0 <= place < len(foe.kind.attacks):
            raise Refusal("先选用什么打。")
        attack = foe.kind.attacks[place]
        if attack.name in foe.used:
            raise Refusal(f"{foe.name}的{attack.name}还没缓过来。" if attack.recharge < 7 else f"{attack.name}一场只能用一次。")
        if not attack.save or attack.then:
            for one in prey:  # nothing is written before every target is in reach
                self._reach(foe, one, attack.reach, attack.ranged, anywhere=anywhere)
        if foe.hidden:
            self.reveal(foe_id)
        if attack.recharge:
            foe.used = [*foe.used, attack.name]
        if attack.save and not attack.then:
            self._foe_save_attack(foe, attack, prey)
            return
        for one in prey:
            self._foe_blow(foe, place, one, mode, anywhere=anywhere)

    def _combo(self, foe: Foe, prey: Sequence[Hero | Foe], mode: str) -> None:
        names = [one.name for one in foe.kind.attacks]
        queue = list(prey)
        if foe.hidden:
            self.reveal(foe.foe_id)
        for name in foe.kind.combo:
            while len(queue) > 1 and not queue[0].hp:  # what is left goes to the next one
                queue.pop(0)
            if name in names and (queue[0].hp or isinstance(queue[0], Hero) and queue[0].fate != "dead"):
                self._foe_blow(foe, names.index(name), queue[0], mode)

    def _foe_parts(self, attack: FoeAttack, crit: bool) -> list[tuple[int, str]]:
        parts = [(self._harm(read_amount(attack.dice, what=attack.name), crit), attack.kind)] if attack.dice else []
        return [*parts, (self._harm(read_amount(attack.also), crit), attack.also_kind)] if attack.also else parts

    def _foe_blow(self, foe: Foe, place: int, prey: Hero | Foe, mode: str, *, anywhere: bool = False) -> None:
        attack = foe.kind.attacks[place]
        ranged, odds = self._reach(foe, prey, attack.reach, attack.ranged, anywhere=anywhere)
        backed = bool(foe.kind.pack or foe.kind.gang) and self._backed(foe, prey)
        blow = self._throw_blow(foe, prey, attack.name, attack.hit, ranged=ranged, mode=combine(mode, odds, "advantage" if foe.kind.pack and backed else "normal", self._opening(foe, prey)),
                                remark=attack.note)
        if blow is None or not blow.lands:
            return
        parts = [*self._foe_parts(attack, blow.crit), *self._cursed(foe, prey, blow.crit)]
        if foe.kind.gang and attack.dice and (backed and blow.mode != "disadvantage" or blow.mode == "advantage") and self._once(f"{foe.who}:gang"):
            parts.append((self._harm(read_amount(foe.kind.gang), blow.crit), attack.kind))
        if isinstance(prey, Hero) and self.answers(prey, blow.roll.total, natural=blow.roll.kept == 20, ranged=ranged):
            self.table.asks.append(Ask(hero_id=prey.hero_id, kind="hit", by=foe.who, total=blow.roll.total, crit=blow.crit, ranged=ranged, place=place,
                                       reason=f"{foe.name}的{attack.name}", harm=[Harm(amount=amount, kind=kind) for amount, kind in parts]))
            return
        self._foe_lands(foe, attack, prey, parts, blow.crit)

    def _backed(self, foe: Foe, prey: Creature) -> bool:
        """Whether a friend of the foe is close to the same target. Without a map: whether one has gone for it in this fight."""
        fight = self.table.fight
        friends = [one for one in self.everybody() if one is not foe and one is not prey and one.hp and not HELPLESS & set(one.condition_names)
                   and (one.fights if not foe.friendly and isinstance(one, Foe) else foe.friendly and (isinstance(one, Hero) or one.friendly))]
        if fight is None or fight.ground is None:
            return any(fight.aimed.get(one.who) == prey.who for one in friends) if fight else False
        return any((self._gap(one, prey) or 99) <= 5 for one in friends)

    def _foe_lands(self, foe: Foe | None, attack: FoeAttack | None, prey: Hero | Foe, parts: Sequence[tuple[int, str]], crit: bool) -> None:
        if parts:
            self._hurt(prey, parts, crit=crit, by=foe)
        if attack and foe:
            self._after_blow(foe, attack, prey)

    def _after_blow(self, by: Hero | Foe, attack: FoeAttack, prey: Hero | Foe) -> None:
        """What a bite or a claw does besides the wound."""
        if not prey.hp:
            return
        if attack.save and attack.then:
            self._demand(prey, what=attack.save, dc=attack.dc, reason=attack.name, dice=attack.then_dice, kind_of_damage=attack.then_kind, half=attack.half,
                         condition=attack.condition, rounds=attack.rounds, again=attack.again, by=by.who)
        elif attack.condition and not prey.has(attack.condition):
            self.set_condition(prey.who, attack.condition, rounds=attack.rounds if attack.condition not in {"被擒抱", "束缚", "倒地"} else None, by=by.who, dc=attack.dc)

    def _foe_save_attack(self, foe: Foe, attack: FoeAttack, prey: Sequence[Hero | Foe]) -> None:
        self.note("fight", f"{foe.name}用{attack.name}对付{'、'.join(one.name for one in prey)}！", who=foe.who, dm=attack.note)
        total = roll_amount(read_amount(attack.dice, what=attack.name), self.dice).total if attack.dice else 0
        for one in prey:
            self._demand(one, what=attack.save, dc=attack.dc, reason=attack.name, dice=str(total) if total else "", kind_of_damage=attack.kind, half=attack.half,
                         condition=attack.condition, rounds=attack.rounds, again=attack.again, by=foe.who)

    # ------------------------------------------------------------ saves that somebody else demands
    def _demand(self, target: Hero | Foe, **ask: object) -> None:
        if isinstance(target, Hero):
            self.call_for_save(target, **ask)
        else:
            self._foe_saves(target, Ask.model_validate({"hero_id": target.who, "kind": "save", **ask}))

    def call_for_save(self, hero: Hero, **ask: object) -> None:
        call = Ask.model_validate({"hero_id": hero.hero_id, "kind": "save", **ask})
        call.mode = combine(call.mode, self.blood(hero, call))
        self.table.asks.append(call)

    @staticmethod
    def blood(hero: Hero, ask: Ask) -> Mode:
        """Advantage that somebody's people or class gives against this kind of thing."""
        poison = ask.kind_of_damage == "毒素" or "中毒" in {ask.condition, ask.sheds}
        fear = "恐慌" in {ask.condition, ask.sheds}
        charm = "魅惑" in {ask.condition, ask.sheds}
        awake = not {"目盲", "耳聋", "失能"} & set(hero.condition_names)
        return "advantage" if (
            hero.people.startswith("矮人") and poison or hero.people in {"精灵", "半精灵"} and charm or hero.people.startswith("半身人") and fear
            or hero.people.startswith("侏儒") and ask.magic and ask.what in {"int", "wis", "cha"} or hero.knows("危险感知") and ask.what == "dex" and awake
        ) else "normal"

    def _foe_saves(self, foe: Foe, ask: Ask) -> None:
        doomed = fails_outright(ask.what, foe.condition_names)
        roll = self.save_roll(foe, ask.what, mode=combine(ask.mode, "advantage" if ask.magic and foe.kind.magic_proof else "normal"))
        good = not doomed and roll.total >= (ask.dc or 0)
        self.note("fight", f"{foe.name}{'扛住了' if good else '没扛住'}{ask.reason}。", who=foe.who, dm=f"{roll.text}，DC {ask.dc}", good=good,
                  only=self._hidden(foe))
        self._after_save(foe, ask, good)

    def _after_save(self, target: Hero | Foe, ask: Ask, good: bool) -> None:
        if ask.sheds:
            self.shaken(target, ask.sheds, good)
            return
        by = self.table.creature(ask.by) if ask.by else None
        if ask.dice:
            harm = max(0, roll_amount(read_amount(ask.dice), self.dice).total)
            slippery = ask.half and ask.what == "dex" and isinstance(target, Hero) and target.knows("反射闪避") and not HELPLESS & set(target.condition_names)
            if good:
                harm = harm // 2 if ask.half and not slippery else 0
            elif slippery:
                harm //= 2
            if harm:
                self._hurt(target, [(harm, ask.kind_of_damage)], cause=ask.reason, by=by)
        lapsed = by if ask.held and isinstance(by, Hero) and any(one.name == ask.held and one.concentration for one in by.spells) and by.concentrating != ask.held else None
        if ask.condition and not good and lapsed is None and (target.hp or isinstance(target, Hero)) and not (isinstance(target, Hero) and target.fate == "dead"):
            held = self.set_condition(target.who, ask.condition, rounds=ask.rounds or None, by=ask.by, held=ask.held, save=ask.what if ask.again else "", dc=ask.dc or 10)
            if held and ask.held == "狂笑术":
                self.set_condition(target.who, "倒地")

    # ------------------------------------------------------------ answering a blow
    def answers(self, hero: Hero, total: int, *, natural: bool = False, ranged: bool = False) -> list[str]:
        """What this hero could still do about a hit. Usually nothing, and then nobody has to wait."""
        fight = self.table.fight
        if (fight is None or hero.who in fight.reacted or not hero.hp or hero.fate != "up" or HELPLESS & set(hero.condition_names)
                or {"减速", "被驱散"} & set(hero.condition_names)):
            return []
        found = []
        knows_shield = any(one.name == SHIELD_SPELL for one in hero.spells) and any(slot.left for slot in hero.slots.values())
        if knows_shield and not hero.has("狂暴") and not hero.shape and not natural and total < hero.guard + (0 if hero.has("护盾术") else 5):
            found.append(SHIELD_SPELL)
        if hero.knows("直觉闪避"):
            found.append("直觉闪避")
        if hero.knows("拨挡攻击") and (ranged or self.new_rules):
            found.append("拨挡攻击")
        return found

    def answer_hit(self, ask: Ask, choice: str) -> None:
        hero = self.hero(ask.hero_id)
        self.table.asks = [one for one in self.table.asks if one is not ask]
        parts = [(one.amount, one.kind) for one in ask.harm]
        foe = self.table.foe(ask.by)
        attack = foe.kind.attacks[ask.place] if foe and 0 <= ask.place < len(foe.kind.attacks) else None
        if choice:
            if choice not in self.answers(hero, ask.total, ranged=ask.ranged):
                raise Refusal("现在用不了这一招。")
            self._spend(hero, "反应")
            if choice == SHIELD_SPELL:
                slot = hero.slots[min(ring for ring, slot in hero.slots.items() if slot.left)]
                slot.left -= 1
                self.note("fight", f"{hero.name}用护盾术挡开了{ask.reason}。", who=hero.who)
                self.set_condition(hero.who, "护盾术", quiet=True)
                return
            if choice == "直觉闪避":
                parts = [(amount // 2, kind) for amount, kind in parts]
            else:
                less = max(0, self.dice.roll(10) + hero.modifier("dex") + hero.level)
                shares, parts = parts, []
                for amount, kind in shares:
                    parts.append((amount - min(amount, less), kind))
                    less -= min(amount, less)
            self.note("fight", f"{hero.name}用了{choice}。", who=hero.who)
            if not any(amount for amount, _ in parts):
                self.note("fight", f"{ask.reason}被整个化解了。", who=hero.who)
                return
        self._foe_lands(foe, attack, hero, parts, ask.crit)

    # ------------------------------------------------------------ somebody walks away
    def left_reach(self, walker: Hero | Foe, watchers: Sequence[Hero | Foe]) -> None:
        """Those whom somebody walked away from may strike at once."""
        fight = self.table.fight
        assert fight is not None
        for one in watchers:
            if one.who in fight.reacted or HELPLESS & set(one.condition_names):
                continue
            if isinstance(one, Hero) and isinstance(walker, Foe):
                self.table.asks.append(Ask(hero_id=one.hero_id, kind="chance", by=walker.who, reason=f"{walker.name}从你身边走开了"))
            elif isinstance(one, Foe) and isinstance(walker, Hero):
                fight.chances = [*fight.chances, Chance(foe_id=one.foe_id, hero_id=walker.hero_id)]

    def answer_chance(self, ask: Ask, choice: str) -> None:
        self.table.asks = [one for one in self.table.asks if one is not ask]
        if choice:
            self._as_reaction(ask.hero_id, lambda: self.attack(ask.hero_id, choice, ask.by, anywhere=True))

    def take_chance(self, foe_id: str, hero_id: str, place: int) -> None:
        """A foe strikes at a hero who walked away."""
        fight = self.table.fight
        chance = next((one for one in fight.chances if (one.foe_id, one.hero_id) == (foe_id, hero_id)), None) if fight else None
        if fight is None or chance is None:
            raise Refusal("机会已经过去了。")
        fight.chances = [one for one in fight.chances if one is not chance]
        fight.reacted = [*fight.reacted, foe_id]
        self.foe_attack(foe_id, place, [hero_id], anywhere=True)

    def _as_reaction(self, hero_id: str, act: Callable[[], None]) -> None:
        fight = self.table.fight
        if fight and fight.current == hero_id:
            raise Refusal("自己的回合里直接打就好。")
        act()
