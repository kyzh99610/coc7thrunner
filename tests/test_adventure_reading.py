"""A D&D adventure goes in as a file and comes out as a table. The adventure is made up, and so is the model that reads it."""
from __future__ import annotations

from collections.abc import Iterator
import json
from time import monotonic, sleep
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.adventure_reading import AdventureReader, FoeNote, LootNote, _one_of_each, _reward, at_first_sight, fitting, plain, told
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.scenario_files import paragraphs, parts
from coc_runner.config import Settings
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.models import Adventure, Reward, Scene
from coc_runner.dnd.rules import how_hard
from coc_runner.main import create_app

BOOK = """磨坊下面的洞
适合 1 到 3 级的角色。
一、村口
磨坊主请你们去看看：磨坊的轮子自己倒着转。村口的石碑上刻着磨坊的旧名字。
二、磨坊
十二个哥布林守在磨盘旁边。搜查面粉袋（DC 12 智力〔调查〕）能找到一把铜钥匙。
三、地洞
洞主是一只会说话的大蟾蜍，坐在 120 枚金币上。
""" + "河水一直在响，水车吱呀吱呀地转。" * 14


class Scribe:
    provider_kind, provider_name, model, base_url = "ollama", "scribe", "scribe", "http://127.0.0.1:11434/v1"

    def generate_text(self, *, system_prompt: str, user_prompt: str, temperature: float, max_output_tokens: int, answer_schema: dict[str, Any]) -> str:
        return json.dumps(self._answer(json.loads(user_prompt), answer_schema["properties"]), ensure_ascii=False)

    @staticmethod
    def _answer(context: dict[str, Any], form: dict[str, Any]) -> dict[str, Any]:
        if "text" in context:
            return _notes(context["text"])
        if "places" in form:
            return {"places": [{"name": name, "includes": [], "next": []} for name in form["places"]["items"]["properties"]["name"]["enum"]]}
        if "hook" in form:
            return {"title": "磨坊下面的洞", "hook": "磨坊主请你们去看看轮子。", "truth": "蟾蜍在地洞里搅动河水。", "from_level": 1, "to_level": 3}
        if "views" in form:
            return {"views": {key: {"磨坊": "磨盘自己在转。角落里有一道暗门，面粉在空中飘。角色们会被埋伏。"}.get(one["name"], "") for key, one in context["places"].items()}}
        if "foes" in form:
            return {"foes": {key: {"kind": "巨蟾蜍", "boss": True} for key in context["foes"]}}
        if "endings" in form:
            return {"endings": [{"title": "轮子停了", "text": "角色们走出磨坊，河水安静了。"}, {"title": "谁也没回来", "text": "轮子还在转。"}]}
        if "people" in form:
            return {"people": {key: {"says": ["磨坊的轮子昨天起就自己倒着转。", "石碑下面埋着我爷爷的剑，我昨晚看见的。", "磨坊的磨盘就在 G8 那边转。", "面粉袋里有一把铜钥匙。"]} for key in context["people"]}}
        return {"finds": {key: {"same_as": "", "when": one["how"], "skill": one["skill"], "how_hard": "普通", "passed": one["text"], "failed": "袋子太多了。"}
                          for key, one in context["finds"].items()}}


def _notes(text: str) -> dict[str, Any]:
    made: dict[str, Any] = {"truth": "", "opening": "", "levels": "1-3" if "适合" in text else "", "endings": [],
                            **{key: [] for key in ("places", "finds", "people", "foes", "loot", "ways")}}
    if "村口" in text:
        made["places"].append({"name": "村口", "seen": "一块石碑立在路边，上面长满了青苔，字还看得清。", "notes": ""})
        made["finds"].append({"title": "旧名字", "text": "石碑上刻着磨坊的旧名字。", "place": "村口", "how": "看石碑", "skill": "不用掷", "dc": 0})
        made["ways"].append({"from": "村口", "to": "磨坊", "how": "沿着河走"})
        made["people"] += [{"name": "磨坊主", "role": "请人帮忙的磨坊主", "wants": "轮子转回来。", "place": "村口"}, {"name": "老伙计", "role": "被蟾蜍吞掉的长工", "wants": "", "place": "地洞"}]
    if "面粉袋" in text:
        made["places"].append({"name": "磨坊", "seen": "磨盘自己在转，面粉在空中飘。", "notes": "哥布林怕水。"})
        made["finds"].append({"title": "铜钥匙", "text": "面粉袋里有一把铜钥匙。", "place": "磨坊", "how": "搜面粉袋", "skill": "调查", "dc": 12})
        made["foes"].append({"name": "哥布林", "count": 12, "place": "磨坊"})
    if "洞主" in text:
        made["places"].append({"name": "地洞", "seen": "水从洞顶滴下来。", "notes": ""})
        made["foes"].append({"name": "洞主蟾蜍", "count": 1, "place": "地洞"})
        made["loot"] += [{"what": "金币", "gold": 120, "place": "地洞", "where": "蟾蜍屁股下面"}, {"what": "金币", "gold": 999, "place": "地洞", "where": "编出来的"}]
    return made


def _read() -> tuple[Adventure, list[str]]:
    got = AdventureReader(LocalLLMService(Scribe(), enabled=True)).read(parts(paragraphs("磨坊.txt", BOOK.encode())), "磨坊.txt")
    return got.adventure, got.remarks


def test_an_adventure_becomes_scenes_checks_and_fights() -> None:
    story, remarks = _read()
    gate, mill, cave = story.scenes
    assert [one.title for one in story.scenes] == ["村口", "磨坊", "地洞"] and (story.start_level, story.levels) == (1, "1 到 3 级")
    assert [story.scene(one.to) for one in gate.exits] == [mill] and gate.exits[0].how == "沿着河走" and cave.scene_id in {one.to for one in mill.exits}, "no place is cut off"
    assert mill.read_aloud == "磨盘自己在转。面粉在空中飘。" and gate.read_aloud.startswith("一块石碑立在路边") and "你们来到了" in cave.read_aloud
    assert (gate.checks[0].dc, gate.checks[0].failed) == (5, gate.checks[0].passed), "what anybody can see is never missed"
    assert (mill.checks[0].what, mill.checks[0].dc, mill.checks[0].failed) == ("investigation", 12, "袋子太多了。")
    assert [(one.items, one.gold) for one in cave.rewards] == [([], 120)], "a sum that is not in the book is not handed out"
    assert story.endings[0].text == "你们走出磨坊，河水安静了。" and (mill.meant_for, cave.meant_for) == (2, 3)
    assert [(one.name, one.tells) for one in story.people] == [("磨坊主", ["磨坊的轮子昨天起就自己倒着转。"]), ("老伙计", [])], "the dead are silent, and neither what has to be found nor what the book knows nothing of"
    assert any("有人问就肯说" in one for one in remarks)
    boss = next(one for one in story.foe_kinds if one.name == "洞主蟾蜍")
    assert boss.hp == BESTIARY["巨蟾蜍"].hp and "巨蟾蜍" in boss.note and any("洞主蟾蜍（巨蟾蜍）" in one for one in remarks)


def test_there_are_never_more_foes_than_four_heroes_can_stand_against() -> None:
    mill = _read()[0].scenes[1]
    assert mill.foes[0].count(4) == 8, "two for each of them at most"
    (ogres,), grim = fitting([(BESTIARY["食人魔"], 5)], 2)
    assert not grim and how_hard(BESTIARY["食人魔"].xp * ogres.count(4), [2] * 4) in ("正好", "吃力", "很危险") and ogres.count(4) < 5
    groups, grim = fitting([(BESTIARY["成年红龙"], 1)], 1)
    assert grim and groups[0].count(4) == 1, "one dragon stays one dragon, and the Dungeon Master is told"
    assert fitting([(BESTIARY["老鼠"], 2)], 3) == ([groups[0].model_copy(update={"kind": "老鼠", "base": 0, "per_hero": .5})], False)


class Doubter(Scribe):
    """Says “no foe” wherever it may."""

    @staticmethod
    def _answer(context: dict[str, Any], form: dict[str, Any]) -> dict[str, Any]:
        return {"foes": {key: {"kind": next(iter(one["properties"]["kind"]["enum"])), "boss": False} for key, one in form["foes"]["properties"].items()}}


def test_a_beast_the_book_fights_with_does_not_vanish() -> None:
    reader = AdventureReader(LocalLLMService(Doubter(), enabled=True))
    reader._place("磨坊")
    reader._foes = [FoeNote(name="会咬人的磨盘", count=1, place="磨坊"), FoeNote(name="老磨工", count=1, place="磨坊"), FoeNote(name="巨鼠", count=2, place="磨坊")]
    fights, kinds = reader._sort_foes({"磨坊": "磨坊"})
    assert fights == {"磨坊": {"会咬人的磨盘": 1, "巨鼠": 2}} and "借" in kinds["会咬人的磨盘"].note


def test_a_hidden_door_is_not_read_out() -> None:
    for book, told in (
        ("房间内有五道密门，一头是沾血的祭坛，天花板很高。", "一头是沾血的祭坛，天花板很高。"),
        ("地上散着被啃过的骨头。队伍中每有一名角色，便有一只食尸鬼埋伏。", "地上散着被啃过的骨头。"),
        ("洞里散着采矿工具，西南角有变为人类样貌的鼠人。", "洞里散着采矿工具。"),
        ("桌上堆着纸。你们在纸堆下发现一个小麻袋。", "桌上堆着纸。"),
        ("特征与西侧壁垒一致，有弩炮和绞车。", ""),
    ):
        assert at_first_sight(book) == told


def test_the_beast_of_the_first_page_waits_where_the_book_has_it() -> None:
    reader = AdventureReader(LocalLLMService(None, enabled=False))
    for name in ("洞口", "厨房", "酒窖"):
        reader._place(name)
    homes = {"洞口": "洞口", "厨房": "厨房", "酒窖": "厨房"}
    reader._foes = [FoeNote(name="食人魔", count=1, place="洞口"), FoeNote(name="巨鼠", count=3, place="洞口"), FoeNote(name="骷髅", count=2, place="厨房", somewhere=True),
                    FoeNote(name="食人魔", count=1, place="酒窖"), FoeNote(name="巨鼠", count=2, place="酒窖")]
    fights, _ = reader._sort_foes(homes)
    assert fights == {"洞口": {"巨鼠": 3}, "厨房": {"骷髅": 2, "食人魔": 1, "巨鼠": 2}}


def test_nobody_hears_of_rooms_by_their_number_on_the_map() -> None:
    for written, told in (("你们闯进了 B6 大艾尔的卧室。", "你们闯进了大艾尔的卧室。"), ("杀死 E5 区域的软泥怪", "杀死软泥怪"), ("它们占着 B1 到 B9 的区域。", "它们占着这一带。"), ("你们在 G8 区搜寻，寻找潜伏的怪物。", "你们在那边搜寻，寻找潜伏的怪物。"),
                          ("在 H20 区域，龙睡着。", "在那里，龙睡着。"), ("圣坛（E11）很安静。", "圣坛很安静。"), ("掷 D20 看看。", "掷 D20 看看。")):
        assert plain(written) == told


@pytest.fixture
def host(tmp_path) -> Iterator[TestClient]:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'reading.db').as_posix()}"))
    with TestClient(app) as client:
        app.state.local_llm_service = LocalLLMService(Scribe(), enabled=True)
        yield client


def _hand_over(host: TestClient, **more: str):
    return host.post("/app/scenarios/reading", data={"rules": "dnd5", "players": "阿青、小北", **more}, files={"book": ("磨坊.txt", BOOK.encode(), "text/plain")})


def test_the_host_hands_over_an_adventure_and_gets_a_table(host: TestClient) -> None:
    assert "读一份现成的剧本" in host.get("/app/dnd/new").text
    _hand_over(host)
    room, until = host.app.state.reading_room, monotonic() + 20
    while room.job.state == "reading" and monotonic() < until:
        sleep(.02)
    assert room.job.state == "done", room.job.doing
    page = host.get("/app/scenarios/reading").text
    assert "去这张桌子" in page and room.job.href in page
    stranger = TestClient(host.app)
    assert "磨坊下面的洞" not in stranger.get(room.job.href).text, "only whoever handed it over sits down behind the screen"
    desk = host.get(room.job.href)
    assert "磨坊下面的洞" in desk.text and "阿青" in desk.text and "小北" in desk.text
    assert "地洞" in host.get(f"{desk.url.path}/adventure").text
    host.post("/app/scenarios/reading/done")
    assert room.job is None


@pytest.mark.parametrize("players", ["", "一、二、三、四、五、六、七"])
def test_a_table_needs_players_and_not_too_many(host: TestClient, players: str) -> None:
    answer = _hand_over(host, players=players)
    assert "用顿号隔开" in answer.text and host.app.state.reading_room.job is None


def test_the_players_hear_nothing_of_dice_and_handouts() -> None:
    assert told("布袋里有 82sp 和一副夜视镜，鉴定后需将卡片交给玩家。") == "布袋里有 82 枚银币和一副夜视镜。"
    assert told("箱子打开了，无论是用戒指、通过了 DC15 的敏捷检定，还是靠蛮力。") == "箱子打开了。"
    assert told("它们能移动物品，AC 15，，很结实。") == "它们能移动物品，AC 15，很结实。"
    assert told("石头每块值 10gp。") == "石头每块值 10 枚金币。" and told("进行力量（运动）检定。") == ""


def test_coins_are_money_and_the_chairs_stay() -> None:
    purse = _reward(LootNote(what="65gp、145sp、220cp", gold=65, where="小麻袋里"))
    assert (purse.items, purse.gold) == ([], 81)
    assert _reward(LootNote(what="桌子、椅子、简易床、银匕首")).items == ["银匕首"]


def test_one_wand_is_found_once_where_it_lies() -> None:
    def room(number: int, *items: str) -> Scene:
        return Scene(scene_id=f"s{number}", title="房间", read_aloud="空的。", rewards=[Reward(where="箱子里", items=list(items))])
    scenes = [room(1, "发条护符", "治疗药水"), room(2, "治疗药水"), room(3, "发条护符")]
    _one_of_each(scenes)
    assert [[item for one in scene.rewards for item in one.items] for scene in scenes] == [["治疗药水"], ["治疗药水"], ["发条护符"]]


def test_what_the_host_rolls_for_is_not_for_the_players_to_find() -> None:
    class Careless(Scribe):
        def generate_text(self, **asked: Any) -> str:
            said = json.loads(super().generate_text(**asked))
            if said.get("places") and isinstance(said.get("finds"), list):
                said["finds"].append({"title": "哪个桶", "text": "投掷一枚 d8 决定哪个桶是假的。", "place": "磨坊", "how": "看桶", "skill": "调查", "dc": 15})
            return json.dumps(said, ensure_ascii=False)
    made = AdventureReader(LocalLLMService(Careless(), enabled=True)).read([BOOK], "磨坊.txt").adventure
    assert not [check for scene in made.scenes for check in scene.checks if "桶" in check.passed]


def test_nothing_is_lost_because_its_place_was_not_chosen() -> None:
    class Hasty(Scribe):
        """Puts the goblins in “E5”, and forgets the mill."""

        def generate_text(self, **asked: Any) -> str:
            said = json.loads(super().generate_text(**asked))
            for foe in said.get("foes", []) if isinstance(said.get("foes"), list) else []:
                foe["place"] = "E5"
            if "includes" in json.dumps(said, ensure_ascii=False):
                said["places"] = [{**one, "includes": [], "next": []} for one in said["places"][::2]]
            return json.dumps(said, ensure_ascii=False)

    plainly, hasty = (AdventureReader(LocalLLMService(model, enabled=True)).read([BOOK], "磨坊.txt").adventure for model in (Scribe(), Hasty()))

    def all_of(adventure: Any) -> tuple[set[str], int]:
        return {group.kind for scene in adventure.scenes for group in scene.foes}, sum(len(scene.checks) for scene in adventure.scenes)
    assert len(hasty.scenes) < len(plainly.scenes) and all_of(hasty) == all_of(plainly)
