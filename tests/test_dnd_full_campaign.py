"""The built-in D&D adventures from the front page to the ending, by one to four people pressing only what their own page offers."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
import random

import pytest

from coc_runner.config import Settings
from coc_runner.dnd.adventures import built_in
from coc_runner.dnd.ground import distances, read_spot
from coc_runner.dnd.models import Foe, Hero
from tests.dnd_party import Evening
from tests.table import Form, Page, Seat

STORY, INN = built_in()[:2]


class _Dice:
    """The same evening every time."""

    def __init__(self, seed: str) -> None:
        self.source = random.Random(seed)

    def roll(self, sides: int) -> int:
        return self.source.randint(1, sides)


class Campaign(Evening):
    def __init__(self, settings: Settings, players: Sequence[str], seed: str, *, adventure: str = STORY.adventure_id, **answers: object) -> None:
        super().__init__(settings, players, adventure=adventure, **answers)
        self.luck, self.dice = random.Random(seed), _Dice(seed)
        self.fights: list[tuple[str, int]] = []
        self.sit_down()

    def sit_down(self) -> list[Seat]:
        seats = super().sit_down()
        self.app.state.dnd.dice = self.dice  # every browser that opens starts the service anew
        return seats

    def restart(self) -> None:
        super().restart()
        self.app.state.dnd.dice = self.dice

    # -------------------------------------------------------- what a DM does
    def _with(self, ending: str, **hidden: str) -> Form:
        return next(form for form in self.dm.page.forms if form.action.endswith(ending)
                    and all(any(one.name == name and one.value == value for one in form.controls) for name, value in hidden.items()))

    def settle(self) -> None:
        """Everybody rolls what they were asked, then the DM answers every result."""
        while asks := self.table().asks:
            hero_id = asks[0].hero_id
            assert not self.own(hero_id).problems()
            self.seats[hero_id].press("/do/roll")
        while self.desk().has("/do/tell", "result_id"):
            form = next(form for form in self.dm.page.forms if form.action.endswith("/do/tell") and "result_id" in form.names)
            prepared = next(one.value for one in form.controls if one.name == "text")
            self.dm.send(form, text=prepared or "你没有看出什么。")
        while any(form.action.endswith("/do/seen") for form in self.dm.page.forms):
            self.dm.press("/do/seen")

    def look_for(self, check_id: str, *who: Hero) -> bool:
        """People try the prepared check one after another until somebody makes it."""
        for hero in who or self.up():
            text = f"{hero.name}去试试。"
            self.own(hero.hero_id)
            self.seats[hero.hero_id].press("/do/act", text=text)
            assert text in self.desk().text
            self.dm.send(self._with("/do/ask", check_id=check_id), **{f"hero_{hero.hero_id}": True})
            self.settle()
            if check_id in self.table().done_checks:
                break
        self.desk()
        self.dm.press("/do/narrate", text="你们又看了看四周。")
        return check_id in self.table().done_checks

    def go(self, scene_id: str) -> None:
        before = self.table().scene
        scene = self.table().adventure.scene(scene_id)
        assert scene is not None and scene_id in {one.to for one in before.exits}, f"no way from {before.title} to {scene_id}"
        self.desk()
        self.dm.send(self._with("/do/go", scene_id=scene_id))
        for hero in self.table().heroes:
            page = self.own(hero.hero_id)
            assert scene.title in page.text and scene.read_aloud.split("\n")[0] in page.text
            assert not any(secret and secret in page.text for one in self.table().adventure.scenes for secret in (one.notes, one.fight_note))

    def take(self, reward_id: str) -> None:
        self.desk()
        self.dm.send(self._with("/do/reward", reward_id=reward_id))
        assert not any(one.value == reward_id for form in self.dm.page.forms if form.action.endswith("/do/reward") for one in form.controls)

    # -------------------------------------------------------- a fight
    def up(self) -> list[Hero]:
        return [hero for hero in self.table().heroes if hero.made and hero.hp]

    def fight(self, *, hidden: bool = False) -> bool:
        """What the scene has in store, until one side is down. Whether the heroes won."""
        self.desk()
        self.dm.press("/do/scene-foes", hidden=hidden)
        for foe in [one for one in self.table().foes if one.hidden]:
            assert all(foe.name not in self.own(hero.hero_id).text for hero in self.table().heroes)
            self.desk()
            self.dm.send(self._with("/do/foe-show", foe_id=foe.foe_id))
        self.dm.press("/do/fight-start")
        assert all(ask.kind == "initiative" for ask in self.table().asks)
        self.settle()
        assert (self.table().fight.ground is None) == (self.table().scene.ground is None)
        for turn in range(200):
            table = self.table()
            assert table.fight is not None and table.fight.round < 40, "this fight does not end"
            if not any(foe.hp and not foe.friendly for foe in table.foes):
                break
            if not self.up():
                self.wake_up_later()
                return False
            current = table.creature(table.fight.current)
            self.foes_turn(current) if isinstance(current, Foe) else self.heros_turn(current)
            if turn == 3:
                self.restart()
        self.fights.append((self.table().scene.scene_id, self.table().fight.round))
        for hero in (one for one in self.table().heroes if one.fate == "dying"):
            self.desk()
            self.dm.send(self._with("/do/steady", hero=hero.hero_id))
        self.desk()
        self.dm.press("/do/fight-end")
        assert self.table().fight is None and self.table().fight_xp
        self.dm.press("/do/xp", saying="每人多少")
        return True

    def wake_up_later(self) -> None:
        """The story goes on when everybody is down: the fight stops, and they come to with one hit point."""
        self.desk()
        self.dm.press("/do/fight-end")
        for foe in self.table().foes:
            self.desk()
            self.dm.send(self._with("/do/foe-remove", foe_id=foe.foe_id))
        for hero in self.table().heroes:
            self.desk()
            self.dm.press("/do/adjust", who=hero.hero_id, how="heal", amount="1")
            assert self.own(hero.hero_id).has("/do/act")

    def foes_turn(self, foe: Foe) -> None:
        self.desk()
        if foe.hp and foe.friendly:
            self.dm.send(self._with("/do/foe-attack", foe_id=foe.foe_id), target=next(one for one in self.table().foes if one.hp and not one.friendly).foe_id)
        elif foe.hp and self.up():
            target = min(self.up(), key=lambda one: self.apart(foe.who, one.hero_id)) if self.table().fight.ground else self.luck.choice(self.up())
            if self.apart(foe.who, target.hero_id) > 5 and (squares := self.squares(self.dm.page, "/do/map")):
                self.dm.press("/do/map", do="step", button=self.nearest(squares, target.hero_id))
                self.settle()
                self.desk()
            if self.table().creature(foe.who).hp and target.hero_id in {one.hero_id for one in self.up()}:
                self.dm.send(self._with("/do/foe-attack", foe_id=foe.foe_id), expected=self.either(foe.who, target.hero_id), target=target.hero_id)
                self.settle()
        self.desk()
        self.dm.press("/do/next")

    # -------------------------------------------------------- where everybody stands
    def apart(self, one: str, other: str) -> int:
        ground = self.table().fight.ground
        if ground is None or not {one, other} <= set(ground.spots):
            return 5
        (left, top), (across, down) = read_spot(ground.spots[one]), read_spot(ground.spots[other])
        return max(abs(left - across), abs(top - down)) * 5

    def either(self, one: str, other: str) -> tuple[int, ...]:
        """Next to each other a blow is always allowed; from afar a wall or the distance may forbid it."""
        return (200,) if self.apart(one, other) <= 5 else (200, 409)

    def squares(self, page: Page, ending: str) -> list[str]:
        """Where whoever's turn it is can walk, as the page says it."""
        return [one.value for form in page.forms if form.action.endswith(ending) for one in form.buttons
                if one.name == "spot" and str(one.given.get("title", "")).startswith("走 ")]

    def nearest(self, squares: Sequence[str], who: str) -> str:
        left, top = read_spot(self.table().fight.ground.spots[who])
        return min(squares, key=lambda one: max(abs(read_spot(one)[0] - left), abs(read_spot(one)[1] - top)))

    def close_in(self, hero: Hero, who: str) -> Page:
        page = self.own(hero.hero_id)
        if self.apart(hero.hero_id, who) > 5 and (squares := self.squares(page, "/do/step")):
            self.seats[hero.hero_id].press("/do/step", button=self.nearest(squares, who))
            self.settle()
            page = self.own(hero.hero_id)
        return page

    def heros_turn(self, hero: Hero) -> None:
        seat, page = self.seats[hero.hero_id], self.own(hero.hero_id)
        if hero.hp:
            assert "轮到你了" in page.text
            self._act(hero, page)
            self.settle()
            seat, _ = self.seats[hero.hero_id], self.own(hero.hero_id)
        else:
            self.settle()
            if not self.own(hero.hero_id).has("/do/end-turn"):  # nobody waits for the dead
                return
        if self.table().fight.current == hero.hero_id:
            seat.press("/do/end-turn")

    def _act(self, hero: Hero, page: Page) -> None:
        seat = self.seats[hero.hero_id]
        down = next((one for one in self.table().heroes if one.fate in {"dying", "stable"}), None)
        healing = next((one for one in hero.spells if one.how == "heal"), None)
        if down and healing and any(slot.left for slot in hero.slots.values()):
            page = self.close_in(hero, down.hero_id)
            if not self.table().hero(hero.hero_id).hp or self.apart(hero.hero_id, down.hero_id) > 5:
                return
            seat.send(next(form for form in page.forms if form.action.endswith("/do/cast") and any(one.value == healing.spell_id for one in form.controls)),
                      **{f"target_{down.hero_id}": True})
            assert self.table().hero(down.hero_id).fate == "up"
            return
        potion = next((one for one in hero.items if one.name == "治疗药水"), None)
        if potion and hero.hp * 3 <= hero.max_hp:
            seat.send(next(form for form in page.forms if form.action.endswith("/do/item-use") and any(one.value == potion.item_id for one in form.controls)))
            return
        prey = min((one for one in self.table().foes if one.hp and not one.friendly and not one.hidden), key=lambda one: self.apart(hero.hero_id, one.foe_id))
        spell = next((one for one in hero.spells if one.how in {"attack", "save"} and not one.level and one.dice), None)
        if spell:
            seat.send(next(form for form in page.forms if form.action.endswith("/do/cast") and any(one.value == spell.spell_id for one in form.controls)),
                      expected=self.either(hero.hero_id, prey.foe_id), **{f"target_{prey.foe_id}": True})
        else:
            self.close_in(hero, prey.foe_id)
            if not self.table().hero(hero.hero_id).hp:
                return
            far = self.apart(hero.hero_id, prey.foe_id)
            able = [one for one in hero.attacks if max(distances(one.reach, one.ranged)) >= far]
            if able:
                best = max(able, key=lambda one: hero.attack_bonus(one))
                seat.press("/do/attack", attack_id=best.attack_id, target=prey.foe_id, expected=self.either(hero.hero_id, prey.foe_id))

    # -------------------------------------------------------- between fights
    def sleep_and_grow(self) -> None:
        self.desk()
        self.dm.send(self._with("/do/rest", how="long"))
        assert all(hero.hp == hero.max_hp for hero in self.table().heroes)
        self.dm.press("/do/level-up")
        for hero in self.table().heroes:
            assert "你可以升到 2 级了" in self.own(hero.hero_id).text
            self.seats[hero.hero_id].press("/do/level", how=self.luck.choice(["average", "roll"]))
            assert self.table().hero(hero.hero_id).level == 2

    def patch_up(self) -> None:
        """An hour's rest: everybody who is hurt spends a hit die."""
        self.desk()
        self.dm.send(self._with("/do/rest", how="short"))
        for hero in self.table().heroes:
            if self.own(hero.hero_id).has("/do/hit-die"):
                self.seats[hero.hero_id].press("/do/hit-die")
        self.desk()
        self.dm.send(self._with("/do/rest", how="over"))

    def close(self, title: str) -> None:
        self.desk()
        self.dm.send(self._with("/do/finish", title=title))
        story = self.table().adventure
        ending = next(one for one in story.endings if one.title == title)
        for hero in self.table().heroes:
            assert f"结局：{title}" in self.own(hero.hero_id).text
            recap = self.seats[hero.hero_id].open(f"{self.base}/player/{hero.hero_id}/recap").text
            assert title in recap and ending.text.split("\n")[0] in recap
            assert not any(secret in recap for scene in story.scenes for secret in (scene.notes, scene.fight_note) if secret)


def _begin(tmp_path: Path, players: Sequence[str], seed: str, **answers: object) -> Campaign:
    campaign = Campaign(Settings(db_url=f"sqlite:///{(tmp_path / 'campaign.sqlite').as_posix()}"), players, seed, **answers)
    campaign.desk()
    if any(not hero.made for hero in campaign.table().heroes):
        for seat, (name, calling, people) in zip(campaign.seats.values(), (
                ("灰麦", "牧师", "矮人"), ("洛桑", "战士", "人类"), ("阿苇", "游荡者", "半身人"), ("青石", "德鲁伊", "精灵")), strict=False):
            seat.press("/do/make", name=name, calling=calling, people=people)
        campaign.desk()
    campaign.dm.press("/do/start")
    return campaign


@pytest.mark.parametrize("players, edition", [(("阿岚", "小周"), "2014"), (("阿岚", "小周", "老白", "小满妈"), "2024")])
def test_a_party_fights_its_way_to_the_last_stroke_of_the_bell(tmp_path: Path, players: Sequence[str], edition: str) -> None:
    with _begin(tmp_path, players, f"bell-{len(players)}", edition=edition) as game:
        for check in ("square-sand", "square-mayor", "square-money"):
            game.look_for(check)
        game.go("tower")
        game.fight()
        game.look_for("tower-rope")
        game.take("tower-chest")
        game.patch_up()
        game.go("mill")
        game.look_for("mill-attic")
        game.look_for("mill-truth")
        game.take("mill-thanks")
        game.go("river")
        game.look_for("river-ambush")
        game.fight(hidden=True)
        game.take("river-bag")
        game.patch_up()
        game.go("camp")
        game.look_for("camp-deal")
        game.take("camp-chest")
        game.sleep_and_grow()
        game.go("chapel")
        won = game.fight()
        if not won:
            game.look_for("chapel-ring")
        game.take("chapel-altar")
        game.go("night")
        game.look_for("night-ring")
        game.close("换岗完毕")
        assert [scene for scene, _ in game.fights] == ["tower", "river", "chapel"][:3 if won else 2] and all(1 <= rounds <= 12 for _, rounds in game.fights)
        table = game.table()
        assert table.status == "ended" and all(hero.fate != "dead" and hero.xp and hero.level == 2 and hero.gold > 10 for hero in table.heroes)
        assert len({entry.entry_id for entry in table.log}) == len(table.log)
        used = Counter({key: count for seat in (game.dm, *game.seats.values()) for key, count in seat.pressed.items()})
        assert {"attack", "end-turn", "foe-attack", "next", "roll", "tell", "reward", "level", "hit-die"} <= set(used)


@pytest.mark.parametrize("players, edition", [(("阿岚", "小周"), "2024"), (("阿岚", "小周", "老白", "小满妈"), "2014")])
def test_a_party_carries_the_egg_through_the_snow(tmp_path: Path, players: Sequence[str], edition: str) -> None:
    with _begin(tmp_path, players, f"egg-{len(players)}", adventure=INN.adventure_id, edition=edition, heroes="ready") as game:
        assert all(hero.level == 2 for hero in game.table().heroes)  # as the adventure says
        for check in ("hall-box", "hall-cold"):
            game.look_for(check)
        game.go("rooms")
        game.look_for("rooms-floor")
        game.take("rooms-hush")
        game.go("kitchen")
        game.look_for("kitchen-girl")
        game.look_for("kitchen-egg")
        game.take("kitchen-soup")
        game.go("siege")
        assert game.fight(hidden=True)  # on the map that comes with the scene
        game.patch_up()
        game.go("pass")
        game.look_for("pass-trail")
        assert game.fight()
        game.take("pass-hunter")
        game.patch_up()
        game.go("cave")
        game.fight()
        game.look_for("cave-calm")
        game.take("cave-hoard")
        game.go("hall")
        game.close("雪停了")
        assert {"step", "map", "attack"} <= {key for seat in (game.dm, *game.seats.values()) for key in seat.pressed}
        assert all(hero.fate != "dead" for hero in game.table().heroes)


def test_one_player_and_a_town_guard_talk_the_dead_to_sleep(tmp_path: Path) -> None:
    with _begin(tmp_path, ("阿岚",), "alone") as game:
        hero, = game.table().heroes
        game.desk()
        game.dm.press("/do/foe-add", kind="卫兵", count=1, side="friend")
        assert "卫兵" in game.own(hero.hero_id).text and game.table().foes[0].friendly
        game.look_for("square-money")
        game.go("mill")
        game.look_for("mill-truth")
        game.go("river")
        game.look_for("river-talk")
        game.go("camp")
        game.look_for("camp-deal")
        game.sleep_and_grow()
        game.go("chapel")
        game.look_for("chapel-ring")
        game.desk()
        game.dm.press("/do/narrate", text="戒指落进铁手套里。水静了。")
        game.close("没有人再守桥")
        assert not game.fights and game.table().foes[0].hp
        game.dm.open(f"/app/dnd/new?after={game.table_id}")
        assert hero.name in game.dm.page.text
        assert [one.value for form in game.dm.page.forms for one in form.controls if one.name == "adventure" and one.checked] == [INN.adventure_id]


def test_the_story_goes_on_when_everybody_goes_down(tmp_path: Path) -> None:
    with _begin(tmp_path, ("阿岚", "小周"), "floor", heroes="ready") as game:
        game.go("tower")
        game.dm.press("/do/scene-foes")
        game.dm.press("/do/fight-start")
        game.settle()
        for hero in game.table().heroes:
            game.desk()
            game.dm.press("/do/adjust", who=hero.hero_id, how="hurt", amount=hero.max_hp)
        assert not game.up()
        game.wake_up_later()
        game.look_for("tower-rope")
        assert all(hero.fate == "up" for hero in game.table().heroes) and not game.table().fight


def test_a_hero_who_dies_can_be_brought_back_or_followed_by_a_new_one(tmp_path: Path) -> None:
    with _begin(tmp_path, ("阿岚", "小周"), "grave", heroes="ready") as game:
        fallen, _ = game.table().heroes
        game.desk()
        game.dm.press("/do/adjust", who=fallen.hero_id, how="hurt", amount="99")
        assert "你的人物死了" in game.own(fallen.hero_id).text and not game.seats[fallen.hero_id].page.has("/do/act")
        game.desk()
        game.dm.press("/do/seat-add", player="阿岚")
        fresh = game.table().heroes[-1]
        game.codes[fresh.hero_id] = game.app.state.session_role_access.code_for(game.table_id, fresh.hero_id)
        game.sit_down()
        game.seats[fresh.hero_id].press("/do/ready", saying="小砂")
        assert game.table().hero(fresh.hero_id).made and game.seats[fresh.hero_id].page.has("/do/act")
        game.desk()
        game.dm.press("/do/bring-back", hp=3)
        assert game.table().hero(fallen.hero_id).hp == 3 and game.own(fallen.hero_id).has("/do/act")
