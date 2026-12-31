"""What classes and peoples can do besides weapons and spells. Each one costs what the card says and does what it can by itself."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.features import bard_die, martial_die
from coc_runner.dnd.gear import HEAVY, plain
from coc_runner.dnd.magic import Magic
from coc_runner.dnd.models import FoeKind, Foe, Hero, Resource, Shape
from coc_runner.dnd.rules import RATING_XP, Refusal, read_amount, roll_amount

# Counters whose buttons need more than one word. The first choice is what most people want.
CHOICES: dict[str, dict[str, str]] = {
    "气": {"疾风连击": "疾风连击：附赠动作打两拳", "坚强防御": "坚强防御：附赠动作闪避", "疾步撤离": "疾步如风：附赠动作撤离", "疾步冲刺": "疾步如风：附赠动作冲刺",
          "震慑拳": "震慑拳：打中之后用，对方体质豁免", "": "别的用法"},
    "术法点": {"换法术位": "花点数，恢复一个法术位", "换点数": "拆掉一个法术位，换成点数", "": "超魔法或者别的用法"},
}
SLOT_PRICE = {1: 2, 2: 3, 3: 5, 4: 6, 5: 7}
ONE_FRIEND = frozenset({"诗人激励", "圣疗"})  # these go to one friend
MANY = frozenset({"驱散不死", "驱散邪恶", "吐息", "维持生命"})
# How strong an undead creature may be and still crumble at once, by the older rules.
_CRUMBLES = ((17, "4"), (14, "3"), (11, "2"), (8, "1"), (5, "1/2"))
_BEAST_AT = {"2014": ((8, "1"), (4, "1/2"), (2, "1/4")), "2024": ((8, "1"), (4, "1/2"), (2, "1/4"))}
_BREATH = ((16, 5), (11, 4), (6, 3), (1, 2)), ((17, 4), (11, 3), (5, 2), (1, 1))
ANCESTRY = {"强酸": ("dex", "黑龙或铜龙"), "闪电": ("dex", "蓝龙或青铜龙"), "火焰": ("dex", "红龙、金龙或黄铜龙"), "毒素": ("con", "绿龙"), "冷冻": ("con", "白龙或银龙")}


def channels(hero: Hero, edition: str) -> dict[str, str]:
    """What this hero can channel divinity into."""
    found = {}
    if hero.calling == "牧师":
        found["驱散不死"] = "驱散不死：感知豁免没过的不死生物逃开"
        if edition == "2024":
            found |= {"神圣火花治疗": "神圣火花：给一个人治伤", "神圣火花伤害": "神圣火花：伤一个敌人，体质豁免减半"}
    if hero.knows("引导神力：维持生命"):
        found["维持生命"] = f"维持生命：分出 {hero.level * 5} 点生命，每人最多到一半"
    if hero.knows("引导神力：神圣武器"):
        found["神圣武器"] = "神圣武器：1 分钟，命中加上魅力"
    if hero.knows("引导神力：驱散邪恶"):
        found["驱散邪恶"] = "驱散邪恶：感知豁免没过的邪魔和不死生物逃开"
    return {**found, "": "别的用法"}


def beasts(level: int, edition: str) -> list[FoeKind]:
    """The animals a druid of this level can turn into. Creatures of the DM's own stay out of the list: players would learn of them."""
    most = next((RATING_XP[rate] for at, rate in _BEAST_AT[edition] if level >= at), 0)
    dry = level < 4 and edition == "2014"
    return [one for one in BESTIARY.values() if one.sort == "野兽" and one.xp <= most and "群" not in one.name
            and not (one.flies and level < 8) and not (dry and "游泳" in one.note)]


class Powers(Magic):
    def use(self, hero_id: str, resource_id: str, *, count: int = 1, target: str = "", targets: Sequence[str] = (), choice: str = "") -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        counter = next((one for one in hero.resources if one.resource_id == resource_id), None)
        if counter is None:
            raise Refusal("没有这一项。")
        if not counter.left:
            raise Refusal(f"{counter.name}用完了。")
        if not 1 <= count <= counter.left:
            raise Refusal(f"{counter.name}只剩 {counter.left}。")
        prey = list(dict.fromkeys(one for one in (*targets, target) if one))
        own: dict[str, Callable[[Hero, Resource, int, list[str], str], None]] = {
            "圣疗": self._lay_hands, "回气": self._second_wind, "狂暴": self._rage, "动作如潮": self._surge, "诗人激励": self._sing, "引导神力": self._channel,
            "气": self._ki, "术法点": self._weave, "奥术回想": self._recall, "自然恢复": self._recall, "荒野形态": self._wild, "先天术法": self._innate,
            "吐息": self._breathe, "浑身是胆": self._whole, "术法恢复": self._restore, "魔力诡诈": self._bargain, "宗主厚赐": self._bargain, "不知疲倦": self._tireless,
        }
        if counter.name in own:
            own[counter.name](hero, counter, count, prey, choice)
            return
        counter.left -= count
        self.note("fight", f"{hero.name}用了{counter.name}" + (f"（{count}）" if count > 1 else "") + "。", who=hero.who)

    # ------------------------------------------------------------ the counters that do something
    def _lay_hands(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        touched = self._target(prey[0] if prey else hero.who, hero)
        self._must_reach(hero, touched, 5)
        self._spend(hero, "附赠动作" if self.new_rules else "动作")
        if choice == "解毒":
            if counter.left < 5:
                raise Refusal(f"解毒要 5 点，{counter.name}只剩 {counter.left}。")
            if not touched.has("中毒"):
                raise Refusal(f"{touched.name}没有中毒。")
            counter.left -= 5
            self.set_condition(touched.who, "中毒", on=False)
            return
        counter.left -= count
        self._heal(touched, count, "圣疗")

    def _second_wind(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        counter.left -= 1
        self.note("fight", f"{hero.name}用了回气。", who=hero.who, dm=self._spend(hero, "附赠动作"))
        self._heal(hero, roll_amount(read_amount(f"1d10+{hero.level}"), self.dice).total, "回气")

    def _rage(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        if plain(hero.armor)[0] in HEAVY:
            raise Refusal("穿着重甲，怒不起来。")
        if hero.has("狂暴"):
            raise Refusal("你已经在狂暴了。")
        counter.left -= 1
        remark = self._spend(hero, "附赠动作")
        self._stop_concentrating(hero, "发起怒来")
        self.note("fight", f"{hero.name}狂暴了！", who=hero.who, dm=remark)
        self.set_condition(hero.who, "狂暴", rounds=100 if self.new_rules else 10, quiet=True)

    def _surge(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        fight = self.table.fight
        if fight is None or fight.current != hero.who:
            raise Refusal("动作如潮要在自己的回合用。")
        counter.left -= 1
        fight.actions = min(5, fight.actions + 1)
        self.note("fight", f"{hero.name}用了动作如潮，这一轮多一个动作。", who=hero.who)

    def _sing(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        friend = self._target(prey[0], hero) if prey else None
        if friend is None or friend is hero:
            raise Refusal("先选给谁鼓劲，不能给自己。")
        if friend.has("诗人激励"):
            raise Refusal(f"{friend.name}还留着上一颗骰子。")
        self._must_reach(hero, friend, 60)
        counter.left -= 1
        die = bard_die(hero.level)
        self.note("fight", f"{hero.name}给{friend.name}鼓劲：一颗 {die}，能加在一次检定、攻击或者豁免上。", who=hero.who, dm=self._spend(hero, "附赠动作"))
        self.set_condition(friend.who, "诗人激励", rounds=600 if self.new_rules else 100, by=hero.who, dice=die, quiet=True)

    def _channel(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        if choice and choice not in channels(hero, self.table.edition):
            raise Refusal("你不会这一种。")
        chosen = [self._target(one, hero) for one in prey]
        if choice in {"驱散不死", "驱散邪恶"}:
            sorts = {"不死"} if choice == "驱散不死" else {"不死", "邪魔"}
            chosen = [one for one in chosen if isinstance(one, Foe) and one.sort in sorts]
            if not chosen:
                raise Refusal(f"先勾上要驱散的{'和'.join(sorted(sorts))}生物。")
        elif choice.startswith("神圣火花") and len(chosen) != 1:
            raise Refusal("先选一个目标。")
        elif choice == "维持生命" and not chosen:
            chosen = [hero]
        counter.left -= 1
        free = choice == "神圣武器" and self.new_rules
        title = "神圣火花" if choice.startswith("神圣火花") else choice
        self.note("fight", f"{hero.name}引导神力" + (f"：{title}" if title else "") + "。", who=hero.who, dm=self._spend(hero, "" if free else "动作"))
        if choice in {"驱散不死", "驱散邪恶"}:
            self._turn_away(hero, chosen, choice)
        elif choice == "神圣武器":
            self.set_condition(hero.who, "神圣武器", rounds=100 if self.new_rules else 10, quiet=True)
        elif choice == "维持生命":
            self._preserve(hero, chosen)
        elif choice:
            dice = 1 + sum(hero.level >= mark for mark in (7, 13, 18))
            total = roll_amount(read_amount(f"{dice}d8+{max(0, hero.modifier('wis'))}"), self.dice).total
            if choice == "神圣火花治疗":
                self._heal(chosen[0], total, "神圣火花")
            else:
                self._demand(chosen[0], what="con", dc=hero.spell_dc, reason="神圣火花", dice=str(total), kind_of_damage="光耀", half=True, magic=True, by=hero.who)

    def _turn_away(self, hero: Hero, undead: Sequence[Hero | Foe], choice: str) -> None:
        crumbles = next((RATING_XP[rate] for at, rate in _CRUMBLES if hero.level >= at), -1) if not self.new_rules and choice == "驱散不死" else -1
        seared = roll_amount(read_amount(f"{max(1, hero.modifier('wis'))}d8"), self.dice).total if self.new_rules and hero.level >= 5 and choice == "驱散不死" else 0
        for one in undead:
            assert isinstance(one, Foe)
            roll = self.save_roll(one, "wis", mode="advantage" if one.kind.magic_proof else "normal")
            good = roll.total >= hero.spell_dc
            self.note("fight", f"{one.name}{'顶住了' if good else '转身就逃'}。", who=one.who, dm=f"{roll.text}，DC {hero.spell_dc}", good=good, only=self._hidden(one))
            if good:
                continue
            if one.kind.xp <= crumbles:
                self._hurt(one, [(one.hp + one.temp_hp, "光耀")], cause="化成了灰", by=hero)
                continue
            if seared:
                self._hurt(one, [(seared, "光耀")], cause="灼烧不死", by=hero)
            if one.hp:
                self.set_condition(one.who, "被驱散", rounds=10, by=hero.who, quiet=True)

    def _preserve(self, hero: Hero, friends: Sequence[Hero | Foe]) -> None:
        """Five points a level, to whoever needs them most, nobody above half."""
        pool = hero.level * 5
        needs = {one.who: max(0, self._top(one) // 2 - one.hp) for one in friends if not (isinstance(one, Foe) and one.sort in {"不死", "构装"})}
        shares = dict.fromkeys(needs, 0)
        while pool and any(needs[who] > shares[who] for who in needs):
            who = min((who for who in needs if needs[who] > shares[who]), key=lambda who: self.creature(who).hp + shares[who])
            shares[who] += 1
            pool -= 1
        if not any(shares.values()):
            raise Refusal("选中的人生命都到一半了，用不上。")
        for who, share in shares.items():
            if share:
                self._heal(self.creature(who), share, "维持生命")

    def _ki(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        if choice and choice not in CHOICES["气"]:
            raise Refusal("先选怎么用。")
        fight = self.table.fight
        if choice == "震慑拳":
            if fight and not fight.aimed.get(hero.who) and not prey:
                raise Refusal("先打中一个人，再用震慑拳。")
            struck = self._target(prey[0] if prey else fight.aimed[hero.who] if fight else "", hero)
            counter.left -= 1
            dc = 8 + hero.proficiency + hero.modifier("wis")
            self.note("fight", f"{hero.name}对{struck.name}用了震慑拳。", who=hero.who)
            self._demand(struck, what="con", dc=dc, reason="震慑拳", condition="震慑", rounds=1, by=hero.who)
            return
        if choice and (fight is None or fight.current != hero.who):
            raise Refusal("现在不是你的回合。")
        counter.left -= count if not choice else 1
        if not choice:
            self.note("fight", f"{hero.name}用了 {count} 点气。", who=hero.who)
            return
        remark = self._spend(hero, "附赠动作")
        self.note("fight", f"{hero.name}用了 1 点气：{choice}。", who=hero.who, dm=remark)
        assert fight is not None
        if choice == "疾风连击":
            fight.extra = min(20, fight.extra + (3 if self.new_rules and hero.level >= 10 else 2))
        elif choice == "坚强防御":
            self.set_condition(hero.who, "闪避", quiet=True)
        elif fight.ground:
            if choice == "疾步冲刺" or self.new_rules:
                fight.ground.dashed = min(5, fight.ground.dashed + 1)
            if choice == "疾步撤离" or self.new_rules:
                fight.ground.free = [*fight.ground.free, hero.who]

    def _weave(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        if choice == "换法术位":
            ring = next((ring for ring, price in SLOT_PRICE.items() if price == count), 0)
            slot = hero.slots.get(ring)
            if not ring or slot is None:
                raise Refusal("恢复一到五环的法术位，要花 2、3、5、6、7 点。")
            remark = self._spend(hero, "附赠动作")
            counter.left -= count
            slot.left = min(slot.left + 1, slot.most + 9)
            self.note("fight", f"{hero.name}用 {count} 点术法点换了一个 {ring} 环法术位。", who=hero.who, dm=remark)
        elif choice == "换点数":
            slot = hero.slots.get(count)
            if slot is None or not slot.left:
                raise Refusal(f"没有 {count} 环的法术位可以拆。数量填法术位的环数。")
            if counter.left >= counter.most:
                raise Refusal("术法点是满的。")
            remark = self._spend(hero, "" if self.new_rules else "附赠动作")
            slot.left -= 1
            counter.left = min(counter.most, counter.left + count)
            self.note("fight", f"{hero.name}拆掉一个 {count} 环法术位，得到 {count} 点术法点。", who=hero.who, dm=remark)
        else:
            counter.left -= count
            self.note("fight", f"{hero.name}用了 {count} 点术法点。", who=hero.who)

    def _recall(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        if not self.table.short_rest:
            raise Refusal(f"{counter.name}要在短休的时候用。")
        budget, back = -(-hero.level // 2), {}
        for ring in sorted((ring for ring in hero.slots if ring <= 5), reverse=True):
            slot = hero.slots[ring]
            while slot.left < slot.most and ring <= budget:
                slot.left += 1
                budget -= ring
                back[ring] = back.get(ring, 0) + 1
        if not back:
            raise Refusal("法术位是满的，不用恢复。")
        counter.left -= 1
        self.note("fight", f"{hero.name}静下心来，恢复了{'、'.join(f' {number} 个 {ring} 环' for ring, number in back.items())}法术位。", who=hero.who)

    def _restore(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        points = next((one for one in hero.resources if one.name == "术法点"), None)
        if not self.table.short_rest:
            raise Refusal(f"{counter.name}要在短休的时候用。")
        if points is None or points.left >= points.most:
            raise Refusal("术法点是满的。")
        counter.left -= 1
        points.left = min(points.most, points.left + hero.level // 2)
        self.note("fight", f"{hero.name}恢复了术法点，现在有 {points.left} 点。", who=hero.who)

    def _wild(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        kind = next((one for one in beasts(hero.level, self.table.edition) if one.name == choice), None)
        if kind is None:
            raise Refusal("先选变成什么。")
        if hero.shape and not self.new_rules:
            raise Refusal(f"你已经是{hero.shape.name}了。")
        counter.left -= 1
        remark = self._spend(hero, "附赠动作" if self.new_rules else "动作")
        own = 0 if self.new_rules else kind.hp  # by the newer rules the druid's own hit points go on counting
        hero.shape = Shape(name=kind.name, ac=kind.ac, max_hp=own, hp=own, speed=kind.speed, flies=kind.flies, flyby=kind.flyby, scores=kind.scores, attacks=kind.attacks, combo=kind.combo, note=kind.note)
        self.note("fight", f"{hero.name}变成了{kind.name}。", who=hero.who, dm=remark)
        if self.new_rules:
            self.lend_hp(hero, hero.level, "荒野形态")

    def turn_back(self, hero_id: str) -> None:
        hero = self.hero(hero_id)
        self.awake(hero)
        if hero.shape is None:
            raise Refusal("你现在就是自己的样子。")
        self._spend(hero, "附赠动作")
        self.back_to_self(hero)

    def _innate(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        counter.left -= 1
        self.note("fight", f"{hero.name}的魔法涌了上来：先天术法。", who=hero.who, dm=self._spend(hero, "附赠动作"))
        self.set_condition(hero.who, "先天术法", rounds=10, quiet=True)

    def _breathe(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        kind = next((one for one in hero.halves if one in ANCESTRY), "火焰")
        chosen = [self._target(one, hero) for one in prey]
        if not chosen:
            raise Refusal("先勾上喷到谁。")
        dice = next(number for at, number in _BREATH[self.new_rules] if hero.level >= at)
        counter.left -= 1
        self.note("fight", f"{hero.name}喷出一口{kind}！", who=hero.who, dm=self._spend_blow(hero, "动作") if self.new_rules else self._spend(hero, "动作"))
        total = roll_amount(read_amount(f"{dice}d{10 if self.new_rules else 6}"), self.dice).total
        for one in chosen:
            self._demand(one, what="dex" if self.new_rules else ANCESTRY[kind][0], dc=8 + hero.modifier("con") + hero.proficiency, reason="吐息", dice=str(total), kind_of_damage=kind, half=True,
                         by=hero.who)

    def _whole(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        counter.left -= 1
        self._spend(hero, "附赠动作" if self.new_rules else "动作")
        dice = f"{martial_die(hero.level, '2024')}{hero.modifier('wis'):+d}"
        self._heal(hero, roll_amount(read_amount(dice), self.dice).total if self.new_rules else hero.level * 3, counter.name)

    def _bargain(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        if self.table.fight:
            raise Refusal("要花一分钟，打架的时候来不及。")
        counter.left -= 1
        for slot in hero.slots.values():
            slot.left = slot.most if counter.name == "宗主厚赐" or hero.level >= 20 else min(slot.most, slot.left + -(-slot.most // 2))
        self.note("fight", f"{hero.name}低声念了几句，法术位回来了。", who=hero.who)

    def _tireless(self, hero: Hero, counter: Resource, count: int, prey: list[str], choice: str) -> None:
        counter.left -= 1
        self._spend(hero, "动作")
        self.lend_hp(hero, max(1, roll_amount(read_amount("1d8"), self.dice).total + hero.modifier("wis")), counter.name)

