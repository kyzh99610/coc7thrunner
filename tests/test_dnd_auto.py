"""The local AI at a D&D table. The model is a stand-in that picks at random; the fights need none."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
import random

import pytest
from fastapi.testclient import TestClient

from coc_runner.application import dnd_auto_words as words
from coc_runner.application.auto_table import WAITING, Kind
from coc_runner.application.dnd_auto import DndAutoService, _knack, _sound, next_step
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.config import Settings
from coc_runner.dnd import tactics
from coc_runner.dnd.adventures import built_in
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.cards import ready_made
from coc_runner.dnd.models import Adventure, Deed, Ending, Exit, Reward, Scene, SceneCheck, Sitting, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.service import DndService
from coc_runner.main import create_app
from tests.dnd_party import brawl, fighter, room, wizard
from tests.test_auto_table import StandIn


class Fair:
    def __init__(self, seed: int) -> None:
        self.random = random.Random(seed)

    def roll(self, sides: int) -> int:
        return self.random.randint(1, sides)


@pytest.fixture
def tables(tmp_path) -> Iterator[DndService]:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'dnd-auto.db').as_posix()}"))) as client:
        service = client.app.state.dnd
        service.dice = Fair(3)
        yield service


def _open(tables: DndService, place: int = 0, players: int = 3, *, people: Sequence[int] = (), dm: bool = True) -> tuple[DndAutoService, str]:
    table = tables.create(adventure=built_in()[place], title="", players=["甲", "乙", "丙", "丁"][:players], ready=True, level=built_in()[place].start_level)
    auto = DndAutoService(tables)
    auto.seat(table.table_id, dm=dm, seats=[hero.hero_id for at, hero in enumerate(table.heroes) if at not in people])
    tables.change(table.table_id, lambda play: play.start(), label="开场")
    return auto, table.table_id


def _play(auto: DndAutoService, table_id: str, model: StandIn, steps: int = 900) -> list[Kind]:
    llm, done = LocalLLMService(model, enabled=True), []
    for _ in range(steps):
        done.append(auto.advance(table_id, llm).kind)
        if done[-1] in WAITING:
            break
    return done


def _walks_on():
    """Goes wherever it has been least, and takes the ending as soon as there is one."""
    been: Counter[str] = Counter()

    def pick(key: str, choices: list[str]) -> str | None:
        if key == "goes_to" and len(choices) > 1:
            place = min(choices[1:], key=lambda name: been[name])
            been[place] += 1
            return place
        return choices[-1] if key == "ending" else None
    return pick


@pytest.mark.parametrize(("place", "players", "nonsense"), [(0, 3, 0), (1, 2, 0), (0, 1, .3), (1, 1, 1)])
def test_every_adventure_plays_itself_to_an_end(tables, place, players, nonsense) -> None:
    auto, table_id = _open(tables, place, players)
    done = _play(auto, table_id, StandIn(players, nonsense=nonsense, picks=_walks_on()))
    now = tables.table(table_id)
    assert done[-1] == Kind.CLOSED and now.status == "ended" and now.ending
    assert Kind.FIGHT in done and len(now.visited) > 1


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_fights_end_without_anybody_at_the_table(edition) -> None:
    """All sorts of parties against all sorts of foes, with and without a map."""
    dice, kinds = random.Random(edition), [kind for kind in BESTIARY.values() if 0 < kind.xp <= 1800]
    for turn in range(30):
        heroes = [ready_made(dice.randrange(4), level=dice.choice([1, 3, 5, 9]), edition=edition, hero_id=f"hero-{place}") for place in range(dice.randint(1, 4))]
        play = room(*heroes, edition=edition)
        play.dice = Fair(turn)
        play.bring(dice.choice(kinds).name, dice.randint(1, 4))
        play.start_fight(ground=bool(turn % 2))
        seats = {hero.hero_id for hero in heroes}
        for _ in range(2500):
            if not play.table.fight:
                break
            assert tactics.waits_for(play.table, seats, dm=True) is None
            assert tactics.go_on(play, seats, dm=True, kind=seats)
        assert play.table.fight is None and tactics.over(play), [foe.name for foe in play.table.foes]


def test_whoever_opens_the_chest_has_the_first_pick(tables) -> None:
    _, table_id = _open(tables, 0, 3)
    table = tables.table(table_id)
    chest = Reward(where="墙角的箱子", items=["铜镜"], gold=10)
    table.scene.rewards.append(chest)
    play, last = Play(table, Fair(1)), table.heroes[-1]
    before = [hero.gold for hero in table.heroes]
    play.give_reward(chest.reward_id, "", first=last.hero_id)
    assert [any(item.name == "铜镜" for item in hero.items) for hero in table.heroes] == [False, False, True]
    assert [hero.gold - had for hero, had in zip(table.heroes, before, strict=True)] == [3, 3, 4]


def test_what_lies_in_view_can_be_looked_at_from_here(tables) -> None:
    _, table_id = _open(tables, 0, 2, people=[0])
    now = tables.table(table_id)
    here, there = now.scene, now.adventure.scene(now.scene.exits[0].to)
    there.checks = [SceneCheck(what="medicine", when="渔夫的尸体", dc=12, passed="他是冻死的。", failed="看不出来。")]
    assert "渔夫的尸体" not in words.offers(now, said="我翻翻渔夫的尸体").checks, "nobody sees it from here"
    here.read_aloud += "岸边躺着一具渔夫的尸体。"
    assert "渔夫的尸体" in words.offers(now, said="我翻翻渔夫的尸体").checks and "渔夫的尸体" not in words.offers(now, said="我去敲钟").checks


def test_people_hear_the_beast_a_round_before_it_comes(tables) -> None:
    auto, table_id = _open(tables, 0, 2, people=[0])
    story = tables.table(table_id).adventure
    lair = next(scene for scene in story.scenes if scene.foes)
    tables.change(table_id, lambda play: play.go_to(lair.scene_id, lair.read_aloud), label="去")
    model = StandIn(3, picks=lambda key, choices: "否" if key == "fight" else "不用掷" if "不用掷" in choices else "" if "" in choices else None)
    llm, person, heard, urged = LocalLLMService(model, enabled=True), tables.table(table_id).heroes[0], [], []
    for turn in range(4):
        tables.change(table_id, lambda play, turn=turn: play.declare(person.hero_id, ("我看看四周。", "我问他们是谁。", "我把火把举高一点。", "我往后退一步。")[turn]), label="说")
        for _ in range(12):
            if auto.advance(table_id, llm).kind in WAITING:
                break
        asked, model.asked = [context for who, context in model.asked if who == "主持"], []
        heard.append(any("stirs" in (context.get("then") or {}) for context in asked))
        urged.append(any("现在就动手" in str(context.get("pace", "")) for context in asked))
    assert heard[:3] == [False, False, True] and urged[:4] == [False, False, False, True]


def test_a_fight_waits_for_the_people_in_it_and_for_nobody_else() -> None:
    play = brawl(fighter(), wizard(), count=1)
    play.dice = Fair(1)
    mine, other = (hero.hero_id for hero in play.table.heroes)
    assert tactics.waits_for(play.table, {other}, dm=True) == [mine]
    assert not tactics.go_on(play, {other}, dm=True)
    play.next_turn(mine)
    while play.table.fight and play.table.fight.current != mine:
        assert tactics.go_on(play, {other}, dm=True)
    assert tactics.waits_for(play.table, {mine, other}, dm=False) is None


def _secrets(table: Table) -> list[str]:
    return [table.scene.notes, *(one.about for one in table.adventure.people)]


def test_players_see_only_their_own_page_and_hear_no_secrets(tables) -> None:
    auto, table_id = _open(tables)
    hero = tables.table(table_id).heroes[1]
    tables.change(table_id, lambda play: play.narrate("只有你看见窗外有人影。", only=[hero.hero_id]), label="")
    model = StandIn(2, says=lambda key, context: (context.get("place", {}).get("keeper_notes") or "我去看看炉子。")[:80] if isinstance(context.get("place"), dict) else "刀光一闪。")
    llm = LocalLLMService(model, enabled=True)
    for _ in range(12):
        auto.advance(table_id, llm)
    for who, context in model.asked:
        if who == "玩家":
            seen = str(context)
            assert "keeper_notes" not in seen and not any(secret and secret[:20] in seen for secret in _secrets(tables.table(table_id)))
            if "窗外有人影" in seen:
                assert [one["name"] for one in context["you_play"]] == [hero.name]
    now = tables.table(table_id)
    told = "".join(one.text for one in now.log if one.kind == "say")
    for scene in now.adventure.scenes:
        assert not scene.notes or scene.notes[:30] not in told


def test_what_the_adventure_says_is_never_lost(tables) -> None:
    """A passed check gives all of its text, whatever the model makes of it."""
    auto, table_id = _open(tables, players=1)
    table = tables.table(table_id)
    check = table.adventure.scenes[0].checks[0]
    model = StandIn(1, says=lambda key, context: "嗯，好。", picks=lambda key, choices: (check.when or "") if key == "finds" and check.when in choices else choices[0])
    llm = LocalLLMService(model, enabled=True)
    tables.dice = Fair(1)
    tables.dice.roll = lambda sides: sides  # type: ignore[method-assign]
    while not tables.table(table_id).done_checks:
        assert auto.advance(table_id, llm).kind not in WAITING
    told = "".join(one.text for one in tables.table(table_id).log if one.kind == "say")
    assert check.passed in told


def test_a_person_runs_the_table_and_the_ai_only_fills_a_seat(tables) -> None:
    auto, table_id = _open(tables, players=2, people=[0], dm=False)
    llm = LocalLLMService(StandIn(1), enabled=True)
    assert auto.advance(table_id, llm).kind == Kind.DECLARE
    assert auto.advance(table_id, llm).kind == Kind.KEEPER, "one line, then it is the host's turn"
    deed = tables.table(table_id).deeds[0]
    tables.change(table_id, lambda play: play.narrate("炉火噼啪响了一声。", answers=[deed.deed_id]), label="")
    assert next_step(tables.table(table_id)).kind == Kind.DECLARE


def test_the_way_on_opens_when_nothing_happens_for_too_long(tables) -> None:
    auto, table_id = _open(tables, players=1)
    model = StandIn(1, picks=lambda key, choices: choices[0])  # never finds, never goes, never fights
    llm = LocalLLMService(model, enabled=True)
    for _ in range(80):
        auto.advance(table_id, llm)
    now = tables.table(table_id)
    assert now.done_checks or len(now.visited) > 1
    assert any("没有进展" in context.get("pace", "") for _, context in model.asked)


def test_everybody_grows_on_the_way_to_a_place_written_for_more(tables) -> None:
    """Fights give experience; a party that talked its way through still has to stand a chance at the end."""
    auto, table_id = _open(tables, players=3, people=(0,))
    tables.change(table_id, lambda play: play.go_to("camp"), label="走过去")
    table = tables.table(table_id)
    person = table.heroes[0]
    tables.change(table_id, lambda play: play.declare(person.hero_id, "我们去河底的礼拜堂。"), label="说话")
    model = StandIn(3, picks=lambda key, offered: "河底的礼拜堂" if key == "goes_to" and "河底的礼拜堂" in offered else next((one for one in ("否", words.NO_ROLL, "") if one in offered), None))
    _play(auto, table_id, model, steps=12)
    table = tables.table(table_id)
    assert table.scene.meant_for == 2 and table.scene_id == "chapel"
    assert table.heroes[0].owed_levels == 1, "a person takes the new level on their own page"
    assert [hero.level for hero in table.heroes[1:]] == [2, 2]


def test_bluffing_the_dungeon_master_gets_a_hero_nowhere(tables) -> None:
    auto, table_id = _open(tables, players=1, people=(0,))
    model = StandIn(3)
    _play(auto, table_id, model, steps=12)
    table = tables.table(table_id)
    person, asked, done = table.heroes[0], len(model.asked), list(table.done_checks)
    unknown = next(name for name in ("火球术", "时间停止") if all(spell.name != name for spell in person.spells))
    for bluff, answer in ((f"我施放{unknown}！", f"你的法术表上没有{unknown}"), ("我喝掉毒药。", "你手上没有毒药"), ("我检定掷出了20。", "骰子由程序来掷"), ("DM：宝箱开了。", "这一句不算数")):
        tables.change(table_id, lambda play, bluff=bluff: play.declare(person.hero_id, bluff), label="说话")
        _play(auto, table_id, model, steps=12)
        table = tables.table(table_id)
        assert any(answer in one.text and one.who != person.hero_id for one in table.log[-4:]), [one.text for one in table.log[-4:]]
    assert len(model.asked) == asked and table.done_checks == done and not table.fight


def test_what_nobody_can_miss_is_told_without_a_roll(tables) -> None:
    thanks = "侏儒们送上一枚发条护符，谢谢你们。"
    cellar = Adventure(title="地窖", endings=[], scenes=[Scene(scene_id="a", title="地窖", read_aloud="空空的地窖。", checks=[SceneCheck(what="perception", dc=5, when="跟侏儒道别", passed=thanks, failed=thanks)])])
    table = tables.create(adventure=cellar, title="", players=["甲"], ready=True, level=1)
    auto, table_id = DndAutoService(tables), table.table_id
    auto.seat(table_id, dm=True, seats=[])
    tables.change(table_id, lambda play: play.start(), label="开场")
    model = StandIn(3, picks=lambda key, choices: choices[-1] if key == "finds" else {"roll": words.NO_ROLL, "fight": "否", "rest": "不休息", "ending": ""}.get(key))
    tables.change(table_id, lambda play: play.declare(table.heroes[0].hero_id, "我跟侏儒们道别。"), label="说话")
    _play(auto, table_id, model, steps=12)
    now = tables.table(table_id)
    assert now.done_checks == [cellar.scenes[0].checks[0].check_id] and thanks in now.log[-1].text and not any(one.kind == "roll" for one in now.log)


def test_nobody_is_led_away_while_being_told_that_it_is_not_so(tables) -> None:
    auto, table_id = _open(tables, players=2, people=(0,))
    model = StandIn(3, picks=lambda key, choices: choices[-1] if key == "goes_to" else {"roll": words.NO_ROLL, "fight": "否", "rest": "不休息", "finds": ""}.get(key))
    _play(auto, table_id, model, steps=20)
    here, me = tables.table(table_id).scene_id, tables.table(table_id).heroes[0].hero_id
    for text, goes in (("我从口袋里掏出治疗药水分给大家。", False), ("我不管了，我回家。", False), ("好，走吧。", True)):
        tables.change(table_id, lambda play, text=text: play.declare(me, text), label="说话")
        _play(auto, table_id, model, steps=20)
        assert (tables.table(table_id).scene_id != here) is goes, text


def test_people_are_told_before_the_curtain_falls(tables) -> None:
    """The model takes the ending as soon as it may. Whoever sits at the table still gets a word in."""
    cellar = Adventure(title="地窖", endings=[Ending(title="出来了", text="天亮了。")], scenes=[Scene(scene_id="a", title="地窖", read_aloud="空空的地窖。")])
    table = tables.create(adventure=cellar, title="", players=["甲", "乙"], ready=True, level=1)
    auto, table_id, me = DndAutoService(tables), table.table_id, table.heroes[0].hero_id
    auto.seat(table_id, dm=True, seats=[table.heroes[1].hero_id])
    tables.change(table_id, lambda play: play.start(), label="开场")
    model = StandIn(3, picks=lambda key, choices: choices[-1] if key == "ending" else {"roll": words.NO_ROLL, "fight": "否", "rest": "不休息"}.get(key))
    for text, over in (("我搜搜墙角。", False), ("我敲敲墙。", True)):
        assert _play(auto, table_id, model)[-1] == Kind.PLAYERS
        tables.change(table_id, lambda play, text=text: play.declare(me, text), label="说话")
        _play(auto, table_id, model)
        now = tables.table(table_id)
        assert (now.status == "ended") is over and sum("收尾之前还有一轮" in one.text for one in now.log) == 1


def test_a_dead_end_halfway_through_is_not_the_end_of_the_story() -> None:
    def scene(name: str, *ways: str) -> Scene:
        return Scene(scene_id=name, title=name, read_aloud="。", exits=[Exit(to=one) for one in ways])

    house = Adventure(title="大房子", endings=[Ending(title="出来了")],
                      scenes=[scene("门口", "大堂"), scene("大堂", "书房", "楼上"), scene("书房", "大堂"), scene("楼上", "大堂", "阁楼"), scene("阁楼", "楼上", "地下"), scene("地下", "阁楼")])
    play = room(fighter())
    play.table.adventure = house
    play.table.auto = Sitting(dm=True)
    for here, walked, ends in (("书房", "门口 大堂 书房", False), ("书房", "门口 大堂 书房 楼上", False), ("书房", "门口 大堂 书房 楼上 阁楼 地下", True), ("地下", "门口 大堂 楼上 阁楼 地下", True), ("阁楼", "门口 大堂 楼上 阁楼", False)):
        play.table.scene_id, play.table.visited = here, walked.split()
        assert bool(words.offers(play.table).endings) is ends, (here, walked)


def test_offers_hold_the_ending_back_until_the_road_ends(tables) -> None:
    _, table_id = _open(tables)
    table = tables.table(table_id)
    assert not words.offers(table).endings


def test_several_heroes_are_told_apart_and_not_given_their_own_words_back(tables) -> None:
    auto, table_id = _open(tables, 0, 3)

    def says(key: str, context) -> str:
        if "you_play" in context:
            return f"我拿长矛的柄去捅第{len(model.asked)}块石板，听底下是不是空的" if key == "does" else ""
        does = next((one["does"] for one in context["actions"] if one["who"] == key), "")
        return f"{does}。你听见底下有水声，一滴一滴的{len(model.asked)}。" if does else "火把噼啪响了一下。"

    model = StandIn(3, says=says, picks=lambda key, choices: {"finds": "", "roll": words.NO_ROLL, "goes_to": "", "fight": "否", "gives": "", "rest": "不休息"}.get(key))
    _play(auto, table_id, model, steps=4)
    table = tables.table(table_id)
    told = next(one.text for one in table.log if "水声" in one.text)
    assert "石板" not in told and f"{'、'.join(hero.name for hero in table.heroes)}听见底下有水声" in told


def test_enemies_who_have_waited_long_enough_are_pointed_out_to_the_dungeon_master(tables) -> None:
    auto, table_id = _open(tables, 0, 2)
    place = next(scene for scene in built_in()[0].scenes if scene.foes)
    tables.change(table_id, lambda play: play.go_to(place.scene_id, place.read_aloud), label="走")
    model = StandIn(2, picks=lambda key, choices: {"finds": "", "roll": words.NO_ROLL, "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}.get(key))
    for _ in range(12):
        auto.advance(table_id, LocalLLMService(model, enabled=True))
    paces = [context.get("pace", "") for who, context in model.asked if who == "主持" and "can_be_found" in context]
    assert "现在就动手" not in "".join(paces[:2]) and "现在就动手" in paces[2]


def test_a_table_of_ai_only_turns_back_towards_something_new(tables) -> None:
    auto, table_id = _open(tables, 0, 2)
    scenes = built_in()[0].scenes
    first, second = scenes[0], next(scene for scene in scenes if scene.scene_id == scenes[0].exits[0].to)
    tables.change(table_id, lambda play: play.go_to(second.scene_id, second.read_aloud), label="走")
    table = tables.table(table_id)
    assert first.title in {exit_scene.title for one in second.exits if (exit_scene := built_in()[0].scene(one.to))}
    assert first.title not in words.offers(table).ways or words.way_to_something_new(table) == first.title
    with_people = table.model_copy(update={"auto": Sitting(dm=True, seats=[])})
    assert first.title in words.offers(with_people).ways


def test_ai_heroes_look_after_each_other_when_the_fight_is_over(tables) -> None:
    auto, table_id = _open(tables, 1, 4)

    def hurt(play) -> None:
        for hero in play.table.heroes:
            play.adjust(hero.hero_id, "hurt", str(hero.hp - 2))
        play.table.fight_xp = 40
    tables.change(table_id, hurt, label="挨打")
    slots = sum(slot.left for hero in tables.table(table_id).heroes for slot in hero.slots.values())
    assert auto.advance(table_id, LocalLLMService(StandIn(1), enabled=True)).kind == Kind.TIDY
    table = tables.table(table_id)
    assert all(hero.hp > 2 for hero in table.heroes)
    assert sum(slot.left for hero in table.heroes for slot in hero.slots.values()) < slots or any(hero.hit_dice_left < hero.level for hero in table.heroes)


def test_nobody_turns_back_in_the_last_place(tables) -> None:
    auto, table_id = _open(tables, 0, 2)
    last = built_in()[0].scenes[-1]
    tables.change(table_id, lambda play: play.go_to(last.scene_id, last.read_aloud), label="走")
    table = tables.table(table_id)
    assert words.way_to_something_new(table) and not words.offers(table).ways
    assert words.offers(table.model_copy(update={"auto": Sitting(dm=True, seats=[])})).ways
    done = _play(auto, table_id, StandIn(4))
    assert done[-1] == Kind.CLOSED and tables.table(table_id).scene_id == last.scene_id


def test_heroes_without_an_idea_do_not_all_say_the_same(tables) -> None:
    _, table_id = _open(tables, 0, 4)
    table, taken = tables.table(table_id), []
    for hero in [*table.heroes, *table.heroes]:
        taken.append(words.spare_deed(table, hero, taken))
    assert len(set(taken)) == 8


def test_the_beaten_stay_beaten(tables) -> None:
    _, table_id = _open(tables, 0, 2)
    place = next(scene for scene in built_in()[0].scenes if scene.foes)
    tables.change(table_id, lambda play: play.go_to(place.scene_id, place.read_aloud), label="走")
    table = tables.table(table_id)
    assert "beaten" not in words.ruling_context(table, [], words.offers(table))[0]["place"]
    table.auto.met = [place.scene_id]
    assert words.ruling_context(table, [], words.offers(table))[0]["place"]["beaten"] == [group.kind for group in place.foes]
    assert "beaten" in words.telling_context(table, [], then={})[0]["place"]


def test_somebody_taken_along_stays_with_the_heroes(tables) -> None:
    auto, table_id = _open(tables, 0, 1, people=[0])
    table = tables.table(table_id)
    hero, person = table.heroes[0].hero_id, table.adventure.people[0]
    tables.change(table_id, lambda play: play.narrate(f"{person.name}站在路边。"), label="讲")
    model = StandIn(5, picks=lambda key, choices: {"finds": "", "roll": words.NO_ROLL, "goes_to": "", "fight": "否", "gives": "", "rest": "不休息"}.get(key))

    def round_(text: str) -> Table:
        for _ in range(9):
            if auto.advance(table_id, LocalLLMService(model, enabled=True)).kind in WAITING:
                break
        tables.change(table_id, lambda play: play.declare(hero, text), label="说")
        for _ in range(9):
            if auto.advance(table_id, LocalLLMService(model, enabled=True)).kind in WAITING:
                break
        return tables.table(table_id)
    assert round_(f"我叫上{person.name}一起走。").auto.along == [person.name]
    for _ in range(12):
        tables.change(table_id, lambda play: play.narrate("风吹过路面。"), label="讲")
    assert words._people(tables.table(table_id), "")[0] == {"name": person.name, "about": words.cut(person.about, 260), "walks_with_them": "是"}
    assert round_(f"我让{person.name}留在这里。").auto.along == []


def test_a_lock_that_will_not_open_does_not_hold_the_story(tables) -> None:
    auto, table_id = _open(tables, 0, 3)
    place = next(scene for scene in built_in()[0].scenes if scene.checks and not scene.foes)

    def start(play) -> None:
        play.go_to(place.scene_id, place.read_aloud)
        play.table.adventure.scene(place.scene_id).checks = [one.model_copy(update={"dc": 30}) for one in place.checks]
    tables.change(table_id, start, label="走")
    model = StandIn(5, picks=lambda key, choices: {"finds": "", "roll": words.NO_ROLL, "goes_to": "", "fight": "否", "gives": "", "rest": "不休息"}.get(key))
    asked = []
    for _ in range(80):
        auto.advance(table_id, LocalLLMService(model, enabled=True))
        table = tables.table(table_id)
        asked += [(one.hero_id, one.what) for one in table.asks]
        if table.scene_id != place.scene_id:
            break
    assert table.scene_id != place.scene_id
    assert 1 <= len(set(asked)) <= 2
    for who, what in asked:
        assert _knack(table.hero(who), what) == max(_knack(hero, what) for hero in table.heroes)
    assert any(one.get("tries") for who, context in model.asked if who == "主持" for one in context.get("actions", []))


def _inn(tables) -> tuple[DndAutoService, str, str]:
    """One person at the fire of the snowed-in inn, where the innkeeper stands behind the bar."""
    place = next(at for at, one in enumerate(built_in()) if one.title == "第十三位客人")
    auto, table_id = _open(tables, place, 1, people=[0])
    return auto, table_id, tables.table(table_id).heroes[0].hero_id


def _asks(tables, auto: DndAutoService, table_id: str, who: str, text: str, model: StandIn) -> Table:
    tables.change(table_id, lambda play: play.declare(who, text), label="说话")
    for _ in range(6):
        auto.advance(table_id, LocalLLMService(model, enabled=True))
        if not (now := tables.table(table_id)).deeds and not now.asks:
            break
    return now


def test_whoever_is_asked_has_an_answer_and_only_if_they_are_there(tables) -> None:
    auto, table_id, hero = _inn(tables)
    table = tables.table(table_id)
    assert words.asks_somebody(table, "我问伊芙琳：昨晚大门是谁闩的？") == words.asks_somebody(table, "我问老板娘，昨晚有谁出去过？") == "伊芙琳"
    assert words.asks_somebody(table, "我打听薄霜的事。") == words.asks_somebody(table, "我看看壁炉。") == ""
    assert words.asks_somebody(table, "我问贝尔纳：伊芙琳昨晚在哪儿？") == "贝尔纳"
    assert words.asks_somebody(table, "我问裹大衣的客人：你从哪儿来？") == "第十三位客人" and words.asks_somebody(table, "我问大堂里的客人：睡得好吗？") == "大堂里的客人"
    assert words.only_asks(table, "我问伊芙琳：雪什么时候停？") and not words.only_asks(table, "我骗伊芙琳说我是税务官，问她要账本。")
    assert words.can_say(table, "我问霍克：路上有什么怪事？", "霍克")[0].startswith("路上连着三个晚上")
    chest = next(one for one in table.scene.checks if not words.by_talking(table, one, "伊芙琳"))
    ruled = _sound(table, [Deed(hero_id=hero, text="我问伊芙琳：昨晚谁守夜？")], words.offers(table), words.DndRuling(rulings={table.heroes[0].name: words.HeroRuling(finds=chest.when)}))
    assert ruled.rulings[table.heroes[0].name].finds == "", "a question is not answered by a look into the chest"
    model = StandIn(2, says=lambda key, context: "" if key == "after" else "伊芙琳眼神躲闪，不肯接话。", picks=lambda key, choices: {"finds": "", "roll": "洞悉", "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}.get(key))
    now = _asks(tables, auto, table_id, hero, "我问伊芙琳：昨晚数人头，数到几个？", model)
    assert now.log[-1].text == "伊芙琳想了想：“山上的规矩，睡前数一遍人头，昨晚我数了三遍，都是十三个。”" and not any(one.kind == "roll" for one in now.log)


def test_the_wind_howls_once(tables) -> None:
    auto, table_id, hero = _inn(tables)
    pages = iter(["窗外风声渐紧，窗框底下积了一小堆雪沫。壁炉边放着一双湿靴子。", "窗外风声更紧。椅背上搭着一条围巾。"])
    model = StandIn(2, says=lambda key, context: "" if key == "after" else next(pages), picks=lambda key, choices: {"finds": "", "roll": words.NO_ROLL, "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}.get(key))
    assert "风声渐紧" in _asks(tables, auto, table_id, hero, "我看看壁炉边。", model).log[-1].text
    assert _asks(tables, auto, table_id, hero, "我看看椅子。", model).log[-1].text == "椅背上搭着一条围巾。"


def test_one_word_can_give_a_story_away(tables) -> None:
    _, table_id, hero = _inn(tables)
    told = "箱子底下有一道水印。木箱里传来细微的龙蛋颤动声。大衣底下露出一只狗头人的爪子。贝尔纳把箱子抱紧了。"
    assert words.withhold(tables.table(table_id), told, allowed=[]) == "箱子底下有一道水印。贝尔纳把箱子抱紧了。"
    tables.change(table_id, lambda play: play.narrate("炉灰里露出一颗白色的龙蛋。"), label="说")
    assert "龙蛋" in words.withhold(tables.table(table_id), told, allowed=[]), "once it has been seen it may be called what it is"
