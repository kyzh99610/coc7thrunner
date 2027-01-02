"""What people really do at a table: ask a question in brackets, change their minds before the dice, refuse to be dragged along."""
from __future__ import annotations

from collections.abc import Iterator
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application import auto_table_words as words
from coc_runner.application.auto_table import Kind, WAITING, next_step
from coc_runner.application.dnd_auto import Kind as DndKind, next_step as dnd_next_step
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.dnd.models import Sitting
from coc_runner.dnd.play import Refusal
from coc_runner.domain import auto_table
from coc_runner.domain.company import asked_along, sent_away
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.going_by import other_names
from coc_runner.domain.models import ActorType
from coc_runner.domain.table_talk import only_talk, talk, wants_an_answer
from coc_runner.main import create_app
from tests.dnd_party import Evening
from tests.table import Seat
from tests.test_auto_table import StandIn, _open_table, _saved, _seat
from tests.test_chat_table import GROUP, JIANG, LIN, Table


@pytest.fixture
def app(tmp_path) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'talk.db').as_posix()}"))) as client:
        yield client


class Two:
    """林舟 is a person, 江宁 may be one too. The Keeper is a stand-in."""

    def __init__(self, app: TestClient, *, ai: tuple[str, ...] = (), keeper: bool = True, module: str = "whispering_guesthouse", **answers: Any) -> None:
        self.app, self.answers = app, {"roll": words.NO_ROLL, "finds": "", "enters": "", "goes_to": "", "fright": "不用", "decision": "", **answers}
        self.desk, self.id = _open_table(app, module, 2)
        self.auto = _seat(app, self.id, names=ai, keeper=keeper) if keeper or ai else None
        self.model = StandIn(2, picks=lambda key, choices: self.answers.get(key) if self.answers.get(key) in choices else None)
        self.people = [person.actor_id for person in self.now.participants]

    @property
    def now(self) -> Any:
        return _saved(self.app, self.id)

    def seat(self, number: int = 0) -> Seat:
        player = Seat(self.app, self.now.participants[number].display_name)
        player.open(f"/app/sessions/{self.id}/investigator/{self.people[number]}")
        return player

    def until_it_waits(self) -> Any:
        assert self.auto is not None
        for _ in range(20):
            if (step := self.auto.advance(self.id, LocalLLMService(self.model, enabled=True))).kind in WAITING:
                return step
        raise AssertionError("the table never came to rest")


# --- what is said ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("written", "said"), [
    ("完了完了，我是不是要死了", "完了完了，我是不是要死了"), ("完了，门锁上了", ""), ("救命！", "救命！"),
    ("那个，我能用图书馆使用查点别的吗", "那个，我能用图书馆使用查点别的吗"), ("我可以过个聆听吗？", "我可以过个聆听吗？"), ("我能进去看看吗？", ""), ("我用侦查看看桌子", ""),
    ("（这里几楼？）", "这里几楼？"), ("(我去接个电话)", "我去接个电话"), ("（好）（等我一下）", "好 等我一下"), ("（悄悄地）我溜进去", ""), ("我看看（小声）", ""), ("", ""),
    # Without any brackets, as people type it.
    ("哈哈哈哈", "哈哈哈哈"), ("？？？", "？？？"), ("233333", "233333"), ("等我一下，我去接个电话", "等我一下，我去接个电话"), ("kp，我们现在在哪？", "kp，我们现在在哪？"), ("KP 我有什么技能", "KP 我有什么技能"), ("kp 我能不能直接黑进他的电脑", "kp 我能不能直接黑进他的电脑"), ("在吗", "在吗"), *((one, one) for one in ("我们现在在哪来着？", "话说现在是什么情况", "刚才说到哪了", "该谁了？", "发生了什么？", "我在哪", "话说那个巨人跟来了没", "对了，我的枪还在吗？")), ("手滑了", "手滑了"),
    ("嗯。", ""), ("好", ""), ("等一下，我先看看柜台。", ""), ("我去厕所看看", ""), ("主持人：门开了。", ""), ("KP 我搜一下柜台有没有夹层", ""), ("我哈哈大笑。", ""), ("打错了，我是说去后院", ""), ("请问这里有空房吗？", ""), ("问一下老板，昨晚谁来过。", ""), ("对了，我去把门锁上。", ""), ("对了，你昨晚在哪？", "")])
def test_brackets_around_all_of_it_make_it_table_talk(written, said) -> None:
    assert only_talk(written) == said


def test_a_question_is_told_from_chatter() -> None:
    assert all(map(wants_an_answer, ("这里一共几层？", "我能补个侦查吗", "kp 我的枪还在不在", "门是锁着的么。", "有没有后门", "那个巨人跟来了没")))
    assert not any(map(wants_an_answer, ("哈哈哈", "我去倒杯水", "这个老板真吓人", "先这样")))


def test_a_word_across_the_table_is_nobodys_turn(app) -> None:
    table = Two(app, keeper=False)
    player = table.seat()
    before = inspect_player_turn(table.now).waiting_actor_ids
    player.press("/talk", text="这里一共几层？")
    assert "林舟：（这里一共几层？）" in player.page.text and inspect_player_turn(table.now).waiting_actor_ids == before
    player.press("/action", action_text="（我先去接个电话）")
    assert "林舟：（我先去接个电话）" in player.page.text and player.page.has("/action"), "in brackets, the box for deeds takes it the same way"
    table.desk.open(f"/app/sessions/{table.id}/keeper")
    table.desk.press("/keeper/talk", text="两层，外加阁楼。")
    assert "主持人：（两层，外加阁楼。）" in table.seat(1).page.text


def test_a_question_only_for_the_keeper_stays_between_them(app) -> None:
    table = Two(app)
    player = table.seat()
    player.press("/talk", text="我能偷偷把钥匙藏起来吗？", private=True)
    table.until_it_waits()
    asked, answer = talk(table.now)
    assert asked.visible_to == answer.visible_to == [table.people[0]] and answer.text.startswith("主持人：（")
    assert "钥匙藏起来" not in table.seat(1).page.html


def test_the_ai_keeper_answers_once_and_leaves_chatter_alone(app) -> None:
    table = Two(app)
    table.until_it_waits()
    player = table.seat()
    player.press("/talk", text="哈哈哈，这个老板真吓人")
    assert next_step(table.now).kind == Kind.PLAYERS
    player.open(player.page.url)
    player.press("/talk", text="这里有后门吗？")
    assert next_step(table.now).kind == Kind.ANSWER
    step = table.until_it_waits()
    assert step.kind == Kind.PLAYERS and [event.actor_id == table.now.keeper_id for event in talk(table.now)] == [False, False, True]
    context = table.model.asked[-1][1]
    assert context["asked"] == [{"who": "林舟", "says": "这里有后门吗？"}] and "keeper_notes" not in json.dumps(context)
    table.until_it_waits()
    assert len(talk(table.now)) == 3


# --- before the dice -------------------------------------------------------------------------------------------------

def test_hearing_what_it_takes_a_player_may_do_something_else(app) -> None:
    table = Two(app, ai=("江宁",), roll="侦查")
    player = table.seat()
    player.press("/action", action_text="我把墙上的画都翻过来看。")
    assert "掷骰" in table.until_it_waits().why
    player.open(player.page.url)
    player.press("/rethink")
    assert "/requested-check" not in player.page.html and player.page.has("/action")
    table.answers["roll"] = words.NO_ROLL
    player.press("/action", action_text="我坐下来喝口茶。")
    assert table.until_it_waits().kind == Kind.PLAYERS and not player.open(player.page.url).has("/rethink")


def test_there_is_no_way_back_once_the_dice_are_down(app) -> None:
    table = Two(app, ai=("江宁",), roll="侦查")
    player = table.seat()
    player.press("/action", action_text="我把墙上的画都翻过来看。")
    table.until_it_waits()
    player.open(player.page.url)
    player.press("/requested-check")
    with pytest.raises(ConflictError):
        table.auto.rethink(table.id, table.people[0])


# --- going somewhere together ----------------------------------------------------------------------------------------

def test_an_ai_friend_proposes_and_nobody_is_dragged_along(app) -> None:
    table = Two(app, ai=("江宁",), module="last_goodnight")
    table.until_it_waits()
    way = auto_table.exits(table.now)[0].title
    table.answers["goes_to"] = way
    player, here = table.seat(), table.now.current_scene.scene_id
    player.press("/action", action_text="我不走，我要留在这里再问问老板。")
    table.until_it_waits()
    assert table.now.current_scene.scene_id == here
    player.open(player.page.url)
    player.press("/action", action_text="行，那走吧。")
    table.until_it_waits()
    assert table.now.current_scene.title == way


@pytest.mark.parametrize(("said", "goes"), [
    (["我跟上。"], True), (["走，去阁楼。"], True), (["好，一起。", "我也去"], True), (["我换个地方找找。"], True), (["我去问老板昨晚的事。"], False),
    (["我留下，你们去吧。"], False), (["我跟着他走。", "先别走，我还没看完。"], False), (["我把抽屉拉开。"], False),
    (["我昨天晚上亲眼看见老板把东西藏在阁楼了。"], False), (["刚才听见阁楼有响动，我过去看看。"], True), (["嗯。"], True), (["阁楼！"], True)])
def test_who_has_agreed_to_go(said, goes) -> None:
    assert words.agreed_to_go(said, "阁楼") is goes


def test_where_people_say_they_are_going() -> None:
    ways = ("旅店账房", "旅店后院的传声管", "封死的地窖门")
    said = {"我去封死的地窖门。": ways[2], "走，去后院看看。": ways[1], "我回账房再翻翻账本。": ways[0], "我下到地窖去。": ways[2],
            "我去旅店转转。": "", "我先不去账房。": "", "我翻翻柜台。": "", "我去问问老板。": "", "账房的账本上写了什么？": "",
            "我昨晚看见老板把东西埋到后院了。": "", "我去刚才看到的账房。": ways[0]}
    assert {text: words.where_to([text], ways) for text in said} == said


def test_where_the_story_has_no_place_for_them() -> None:
    near = ("旅店大堂。煤气灯忽明忽暗。", "河边的教堂。门虚掩着。")
    for text, off in (("我不管了，离开旅店回家。", "回家"), ("我去警察局报案。", "去警察局"), ("我去教堂看看。", ""), ("我给警察局打电话。", ""), ("警察局怎么走？", ""), ("我问老板：“你怎么不回家？”", ""), ("我不去医院。", ""), ("他昨晚去过医院。", "")):
        assert words.off_the_map(text, near) == off, text
    assert not words.agreed_to_go(["我把窗帘点着，看谁跑出来。"], "旅店账房") and words.agreed_to_go(["我跟着他们进去。"], "旅店账房")


def test_who_says_you_take_the_hospital_goes_the_other_way() -> None:
    ways = ["东街书店", "旅馆房间"]
    for text in ("我们分头行动吧，我去书店，你去医院。", "你去医院，我去书店看看。", "兵分两路，你们去旅馆，我去书店。"):
        assert words.split_up(text) and words.where_to([words.own_way(text)], ways) == "东街书店" and not words.off_the_map(words.own_way(text), ways), text
    for text in ("我去书店。", "你去过医院吗？"):
        assert words.own_way(text) == text and not words.split_up(text), text
    assert words.own_way("我问老板：你去哪儿了？") == "我问老板：" and not words.split_up("我问老板：你去哪儿了？"), "nothing in it says where anybody goes"


@pytest.mark.parametrize(("text", "place", "astray"), [
    ("我半夜偷偷溜去地下室看看", "院长家", "地下室"), ("我去地下室", "地下屠宰室", ""), ("我去医院", "诊所", ""), ("走，进去看看", "院长家", ""),
    ("我回到酒吧", "石岭酒馆", ""), ("好，走", "院长家", ""), ("我去教堂", "圣母礼拜堂", ""), ("我出去看看船上有没有吃的", "旅馆大厅", "")])
def test_to_the_cellar_does_not_end_in_the_parlour(text, place, astray) -> None:
    assert words.led_astray([text], place) == astray


def test_whoever_is_spoken_to_is_the_one_who_answers(app) -> None:
    table = Two(app)
    table.until_it_waits()
    now = table.now
    npc = next(npc for npc in now.scenario.npcs if words.listener(now, f"我问{npc.name}：昨晚谁来过？"))
    npc.role = "旅店老板，不爱说话"
    assert words.listener(now, "老板，昨晚谁来过？") == npc.name
    source = type("Deed", (), {"text": "老板，昨晚谁来过？", "actor_id": now.participants[0].actor_id, "canonical_event_id": "", "visibility_scope": "public"})()
    told, _ = words.telling_context(now, [words.Told(source, "林舟")], then={})
    assert told["actions"][0]["speaks_to"] == npc.name == told["people_here"][0]["name"]
    assert words.left_unanswered(source.text, "火光里有个伙计说：“没人来过。”", ["林舟"], hears=npc.name)
    assert not words.left_unanswered(source.text, "老板放下抹布：“没人来过。”", ["林舟"], hears=npc.name)


def test_nobody_else_plays_whoever_is_not_here(app) -> None:
    table = Two(app, module="last_goodnight")
    table.until_it_waits()
    now = table.now
    runtimes = now.canonical_state.npc_runtime
    away = next(npc for npc in now.scenario.npcs if npc.npc_id in runtimes)
    away.role, way = "三十来岁的灯塔看守长", auto_table.exits(now)[0]
    runtimes[away.npc_id].present_in_scene, runtimes[away.npc_id].active_scene_id = True, way.scene_id
    for text in (f"我问{away.name}昨晚谁来过。", f"我给{away.name}塞两百块钱。", f"{away.name}，你昨晚在哪？"):
        gone = words.not_here(now, text)
        assert gone and gone[0].npc_id == away.npc_id and words.where_to_find(now, *gone) == f"{away.name}不在这里，多半在{way.title}", text
    assert not words.not_here(now, "我翻翻抽屉。") and not words.not_here(now, f"我在本子上写：{away.name}可疑。")


@pytest.mark.parametrize(("text", "comes", "stays"), [
    ("我叫上老陈一起去仓库", True, False), ("我请老陈给我们带路", True, False), ("我对老陈说：“老陈，跟我们走。”", True, False),
    ("带老陈回旅馆", True, False), ("我和老陈一起去码头", True, False), ("我把老陈押回警局", True, False), ("我扶着老陈往外走", True, False),
    ("我不想带上老陈", False, False), ("别叫上老陈", False, False), ("我和老陈聊聊", False, False), ("我叫老陈把门打开", False, False),
    ("老陈，跟我说说那天的事", False, False), ("我跟着老陈的脚印走", False, False), ("我让老陈留在这里等我们", False, True), ("“老陈，你别跟来。”", False, True),
    ("我带着阿宁和老陈往前走", True, False), ("我看了看老陈，回去拿包", False, False),
    ("老陈和我们是老相识", False, False), ("老陈带我们去灯塔", True, False), ("“老陈，你陪我们一块儿去！”", True, False), ("老陈跟我们要钱", False, False)])
def test_somebody_is_asked_along_or_told_to_stay(text, comes, stays) -> None:
    assert (asked_along(text, "老陈"), sent_away(text, "老陈")) == (comes, stays)


def test_whoever_is_taken_along_walks_with_them_until_told_to_stay(app) -> None:
    table = Two(app, module="last_goodnight")
    table.until_it_waits()
    now = table.now
    npc = next(npc for npc in now.scenario.npcs if npc.npc_id in now.canonical_state.npc_runtime)
    runtime = now.canonical_state.npc_runtime[npc.npc_id]
    runtime.present_in_scene, runtime.active_scene_id, runtime.known_to_investigators, runtime.stance = True, now.current_scene.scene_id, True, "平静"
    table.auto._save(now, "test")

    def round_(first: str, goes_to: str = "") -> Any:
        table.answers["goes_to"] = goes_to
        for number, text in enumerate((first, "我跟在后面看着四周。")):
            table.seat(number).press("/action", action_text=text)
        table.until_it_waits()
        return table.now
    way = auto_table.exits(table.now)[0]
    now = round_(f"我叫上{npc.name}一起去{way.title}。", way.title)
    there = now.canonical_state.npc_runtime[npc.npc_id]
    assert now.current_scene.scene_id == way.scene_id == there.active_scene_id and there.present_in_scene
    assert now.auto_table.along == [npc.npc_id] and words._person(now, npc)["walks_with_them"] == "是"
    now = round_(f"我让{npc.name}留在这里等我们。")
    assert not now.auto_table.along
    back = auto_table.exits(now)[0]
    now = round_(f"我去{back.title}。", back.title)
    assert now.current_scene.scene_id == back.scene_id and now.canonical_state.npc_runtime[npc.npc_id].active_scene_id == way.scene_id


def test_an_enemy_does_not_come_along_for_the_asking(app) -> None:
    table = Two(app)
    table.until_it_waits()
    now = table.now
    runtime = next(one for one in now.canonical_state.npc_runtime.values() if one.known_to_investigators and one.present_in_scene)
    name = next(npc.name for npc in now.scenario.npcs if npc.npc_id == runtime.npc_id)
    runtime.stance = "敌对"
    assert words.company(now, [f"我叫上{name}一起走。"]) == []
    assert words.company(now, [f"我把{name}的手绑上。我把{name}押去警局。"]) == [runtime.npc_id]


def test_leaving_somebody_behind_is_no_reason_to_stay() -> None:
    text = "我让老陈留在饭店盯着博士，我自己去杂货铺"
    assert words.where_to([words.own_way(text)], ["杂货铺", "后山"]) == "杂货铺" and words.agreed_to_go([words.own_way(text)], "杂货铺")
    assert not words.split_up(text) and words.split_up("你去外面望风，我去仓库")


def test_a_question_about_two_places_is_not_a_departure() -> None:
    assert not words.agreed_to_go(["等下，旧街和车站是两个地方？"], "旧街") and words.agreed_to_go(["旧街！"], "旧街") and words.agreed_to_go(["要不去旧街？"], "旧街")
    assert not words.agreed_to_go(["我问阿婆：隔壁老板去哪了？"], "旧街")


def test_a_place_nobody_has_found_is_called_what_they_call_it() -> None:
    shut = ["灰石木器工坊", "沈家的别墅", "废弃校舍"]
    assert words.names_one_of(["我们分头行动，我去木器工坊"], shut) == "木器工坊" and words.names_one_of(["那我直接去沈家把他打一顿"], shut) == "沈家"
    for said in ("我走到柜台后面看看", "我回到桌边坐下", "我去后面看看有没有人", "我问他木器工坊在哪"):
        assert not words.names_one_of([said], shut), said
    assert not words.names_one_of(["我去废弃的柜子那边"], shut, here="墙边有个废弃的柜子")


def test_whoever_has_been_told_of_a_place_may_go_there(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    place = now.scenario.scenes[-1]
    place.title = "灰石木器工坊"
    assert not words.heard_of(now, ["我去木器工坊"], place.title)
    now.scenario.scenes[0].revealed, now.scenario.scenes[0].summary = True, "墙上的招工启事是木器工坊贴的。"
    assert words.heard_of(now, ["我去木器工坊"], place.title) and not words.heard_of(now, ["我去地窖"], place.title)
    assert not words.heard_of(now, ["我去木器工坊"], "木器工坊的地下密室")


def test_back_to_the_inn_is_where_their_beds_are() -> None:
    ways = ["诊所", "调查员住处"]
    assert words.to_bed("算了，我累了，回旅馆睡觉", ways) == "调查员住处" == words.to_bed("先回去休息吧", ways)
    assert not words.to_bed("我问他旅馆在哪", ways) and not words.to_bed("回旅馆睡觉", ["诊所"]) and not words.to_bed("我躺下休息一会儿", ways)


def test_there_is_no_hiding_behind_what_stands_somewhere_else() -> None:
    hall, rest = ["大厅", "门口摆着两只花瓶。"], ["仓库里停着一辆集装箱货车。", "山洞的洞口立着石碑，旁边有一扇铁门。"]
    for said, thing in (("我躲在集装箱后面听他们说什么", "集装箱"), ("我往洞口撒一圈盐", "洞口"), ("我躲到花瓶后面", ""), ("我打开铁门", ""), ("我去仓库，躲在集装箱后面", ""), ("我躲到柱子后面", "")):
        assert words.not_at_hand(said, here=hall, elsewhere=rest) == thing, said
    assert words.not_at_hand("我观察灯塔的入口", here=hall, elsewhere=[], places=["灯塔"]) == "灯塔" and not words.not_at_hand("我去灯塔，观察灯塔的入口", here=hall, elsewhere=[], places=["灯塔"])
    assert not words.not_at_hand("我观察灯塔的入口", here=["远处能看见灯塔。"], elsewhere=[], places=["灯塔"])


def test_to_the_bar_and_to_the_fortune_teller(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    way = auto_table.exits(now)[0]
    way.summary, ways = "街边的酒吧还亮着灯。", {way.title: way}
    assert words.heads_for(now, "我去酒吧找个人打听打听", ways) == way.title and not words.heads_for(now, "我问他酒吧在哪", ways)
    npc = now.scenario.npcs[0]
    runtime = now.canonical_state.npc_runtime[npc.npc_id]
    runtime.present_in_scene, runtime.active_scene_id = True, way.scene_id
    assert words.heads_for(now, f"我去找{npc.name}问清楚", ways) == way.title and not words.heads_for(now, f"我想问{npc.name}的下落", ways)


def test_what_is_asked_is_not_who_is_asked(app) -> None:
    now = Two(app, module="cold_store_three").now
    for npc in now.scenario.npcs:
        now.canonical_state.npc_runtime[npc.npc_id].known_to_investigators = True
    assert words.talks_to(now, "我拍邱大海肩膀，问省里查啥：“邱大海，省里查啥？”") == "邱大海" == words.talks_to(now, "我盯着何秀珍，问邱大海谁让他来的：“说。”")
    assert words.talks_to(now, "我问看门的老头：“谁来过？”") == "看门的老头"


def test_who_sets_out_for_one_place_and_arrives_at_another_hears_why(app) -> None:
    table = Two(app, module="three_minute_tide")
    now = table.now
    first, other, *_ = auto_table.exits(now)
    assert words.turns_round(now, [f"我去{first.title}。"], first.title) == "" and words.turns_round(now, ["我看看四周。"], other.title) == ""
    assert words.turns_round(now, [f"我去{first.title}。"], other.title) == f"走到半路，大家改了主意，先去{other.title}。"


def test_what_they_said_is_no_answer_with_the_pronouns_turned_round() -> None:
    said = "我说我是她哥哥的同事，让他把信件给我看"
    assert words.fresh("林舟说自己是她哥哥的同事，让他把信件给自己看。门房摇摇头。", does=said) == "门房摇摇头。"


def test_miss_and_walking_up_to_somebody_are_ways_of_speaking_to_them(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    npc = now.scenario.npcs[0]
    now.canonical_state.npc_runtime[npc.npc_id].present_in_scene = False
    for said in (f"{npc.name}小姐，能带我们看看吗？", f"我走到{npc.name}面前", f"我叫上{npc.name}一起去"):
        assert words.not_here(now, said), said
    assert not words.not_here(now, f"我走到{npc.name}的房间门口")


def test_a_surname_with_an_i_in_it_stays_whole() -> None:
    assert words.told_by_keeper("久我莲看了我一眼，久我没说话。", "林舟", ["久我莲", "老陈"]) == "久我莲看了林舟一眼，久我没说话。"
    assert words.mended(["“”", "。"]) == "" and words.mended(["他愣住了。", "“”"]) == "他愣住了。"


def test_a_night_passes_even_where_there_is_no_inn(app) -> None:
    table = Two(app, module="last_goodnight")
    table.until_it_waits()
    way = auto_table.exits(table.now)[0].title
    table.model.picks = lambda key, choices: way if key == "goes_to" and way in choices else None
    for number in (0, 1):
        table.seat(number).press("/action", action_text="算了，回旅馆睡觉，明天再说。")
    table.until_it_waits()
    assert any(context.get("then", {}).get("stays", "").startswith(words.NIGHT[:6]) for _, context in table.model.asked)
    assert words.wants_a_bed("先回去休息吧") and not words.wants_a_bed("我问他旅馆几点关门")


def test_who_is_buried_here_is_not_introduced(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    npc, scene = now.scenario.npcs[0], next(one for one in now.scenario.scenes if one.scene_id == now.current_scene.scene_id)
    runtime = now.canonical_state.npc_runtime[npc.npc_id]
    npc.initial_scene_id = runtime.active_scene_id = None
    runtime.present_in_scene, npc.keeper_notes = False, ["想保住这家店。"]
    now.current_scene.summary = scene.summary = f"{npc.name}的墓被挖开了。"
    assert npc not in auto_table.in_plain_sight(now) and npc not in auto_table.may_enter(now)
    now.current_scene.summary = scene.summary = f"{npc.name}站在墓边。"
    assert npc in auto_table.in_plain_sight(now) and npc in auto_table.may_enter(now)
    npc.keeper_notes = ["故事开始前就死了。"]
    assert npc not in auto_table.in_plain_sight(now) and npc not in auto_table.may_enter(now)


def test_in_the_city_there_is_a_bar(app) -> None:
    table = Two(app, module="last_goodnight")
    place = table.now.scenario.scenes[-1]
    place.title, place.summary = "城市", "深夜的酒吧里人声嘈杂。"
    assert words.serves_as(["我去酒吧找人打听"], place) and not words.serves_as(["我问他酒吧在哪"], place)
    place.title = "废弃据点"
    assert not words.serves_as(["我去酒吧找人打听"], place)


def test_the_statue_of_somebody_is_not_somebody(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    npc = now.scenario.npcs[0]
    now.canonical_state.npc_runtime[npc.npc_id].present_in_scene = False
    assert words.not_here(now, f"我问{npc.name}昨晚的事") and not words.not_here(now, f"我给石碑和{npc.name}神像拍照")


def test_no_shot_rings_out_of_a_gun_that_is_not_there(app) -> None:
    table = Two(app, module="last_goodnight")
    table.until_it_waits()
    table.model.says = lambda key, context: "枪声在大厅里炸响。" if key == "after" else "窗外很安静。"
    table.seat(0).press("/action", action_text="我掏出手枪开枪打他。")
    table.seat(1).press("/action", action_text="我看看窗外。")
    table.until_it_waits()
    said = "".join(event.text for event in table.now.timeline if event.actor_type == ActorType.KEEPER)
    assert "你手上没有枪" in said and "枪声" not in said


def test_nobody_speaks_for_a_player() -> None:
    told = "阿婆不说话。\n林舟盯着卷帘门，喃喃自语：“那是去神社的路吧。”\n老陈说：“快走。”"
    assert words.nobody_speaks_for(["林舟", "江宁"], ["老陈"], told) == "阿婆不说话。\n老陈说：“快走。”"


def test_come_along_to_the_place_they_are_in() -> None:
    assert words.already_here("我叫上老陈一起去饭店", "山间大饭店", ["火车站", "后山"])
    assert not words.already_here("我去火车站", "山间大饭店", ["火车站", "后山"]) and not words.already_here("我看看饭店的菜单", "山间大饭店", ["火车站"])


def test_a_way_nobody_has_found_is_said_out_loud() -> None:
    stays = "有人想去后山洞穴，可是现在还没有人知道那里在哪、怎么进去。"
    assert words.no_way_yet(stays, "林舟买好了盐。") == "去后山洞穴的路，眼下还没有着落。"
    assert not words.no_way_yet(stays, "没有人知道洞穴在哪。") and not words.no_way_yet("大家都留在这里。", "")


def test_nobody_is_away_from_the_place_where_he_is_met(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    way, npc = auto_table.exits(now)[0], now.scenario.npcs[0]
    now.canonical_state.npc_runtime[npc.npc_id].active_scene_id = way.scene_id
    assert words.meets_them(now, f"{npc.name}却不在店里，只留下一张纸条。门开着。", way.title) == "门开着。"
    now.canonical_state.npc_runtime[npc.npc_id].active_scene_id = None
    assert words.meets_them(now, f"{npc.name}却不在店里。", way.title) == f"{npc.name}却不在店里。"


def test_the_thing_in_the_cave_does_not_walk_into_the_shop_with_an_old_book(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    npc, scene = now.scenario.npcs[0], next(one for one in now.scenario.scenes if one.scene_id == now.current_scene.scene_id)
    clue = next(one for one in now.scenario.clues if one.clue_id in scene.linked_clue_ids)
    runtime = now.canonical_state.npc_runtime[npc.npc_id]
    npc.initial_scene_id = runtime.active_scene_id = None
    runtime.present_in_scene, scene.summary, clue.text = False, "窗下一张空桌子。", f"旧书上写着{npc.name}的事。"
    for note, comes in (("想保住这家店。", True), ("不是人。吞吃声音。", False), ("和沈默是同一个人，眼下用沈默这个名字。", False), ("故事开始前就死了。", False)):
        npc.keeper_notes = [note]
        assert (npc in auto_table.may_enter(now)) is comes, note
    npc.keeper_notes, scene.summary = ["不是人。吞吃声音。"], f"{npc.name}就在屋子中央。"
    assert npc in auto_table.may_enter(now)


def test_shopping_is_done_in_the_shop(app) -> None:
    table = Two(app, module="last_goodnight")
    scene = table.now.scenario.scenes[0]
    shop, inn = scene.model_copy(update={"title": "杂货铺", "summary": "货架上有盐、火柴和蜡烛。"}), scene.model_copy(update={"title": "旅馆", "summary": "大厅里点着蜡烛。"})
    ways = {one.title: one for one in (shop, inn)}
    for text, way in (("先买盐和蜡烛", "杂货铺"), ("我去买点火柴", "杂货铺"), ("我买一辆车", ""), ("我不买盐了", ""), ("我收买看守", "")):
        assert words.shop_for(text, ways, here="空荡荡的站台。") == way, text
    assert not words.shop_for("我买一包盐", ways, here="柜台上摆着盐。")


def test_nobody_has_gone_anywhere_until_the_table_goes(app) -> None:
    table = Two(app, module="last_goodnight")
    now = table.now
    way = auto_table.exits(now)[0]
    assert words.stays_put(now, f"林舟转身去{way.title}，脚步匆匆。风很冷。") == "风很冷。"
    assert words.stays_put(now, "林舟摇摇头，转身往旅馆走去。灯灭了。") == "灯灭了。"
    for fine in (f"林舟想去{way.title}看看。", f"老板说：“他去了{way.title}。”", f"去{way.title}的路上全是雪。"):
        assert words.stays_put(now, fine) == fine


def test_whoever_is_away_lets_nobody_answer_in_his_name(app) -> None:
    table = Two(app, module="last_goodnight")
    table.until_it_waits()
    now = table.now
    away = next(npc for npc in now.scenario.npcs if npc.npc_id in now.canonical_state.npc_runtime)
    runtime, way = now.canonical_state.npc_runtime[away.npc_id], auto_table.exits(now)[0]
    runtime.present_in_scene, runtime.active_scene_id = True, way.scene_id
    table.auto._save(now, "test")
    table.model.says = lambda key, context: f"{away.name}摇摇头：“我什么也不知道。”" if key == "林舟" else "窗外很安静。"
    table.seat(0).press("/action", action_text=f"我问{away.name}昨晚谁来过。")
    table.seat(1).press("/action", action_text="我看看窗外。")
    table.until_it_waits()
    said = "".join(event.text for event in table.now.timeline if event.actor_type == ActorType.KEEPER)
    assert f"{away.name}不在这里，多半在{way.title}" in said and "我什么也不知道" not in said


def test_one_good_roll_is_no_confession(app) -> None:
    table = Two(app)
    now, everybody = table.now, table.people
    for told in ("他猛地扯下面具，露出一张苍老的脸。", "他狂笑着承认了这一切。", "“是我干的。”他说。"):
        assert words.withhold(now, everybody, f"灯晃了晃。{told}", allowed=[]) == "灯晃了晃。", told
        assert told in words.withhold(now, everybody, told, allowed=[told])


def test_what_was_refused_does_not_happen_to_the_others_either() -> None:
    told = "火把照亮了岩壁。老陈看见法师之手托着书飘下来。枪声在远处响起。"
    assert words.not_so(["我用法师之手把书够下来"], told) == "火把照亮了岩壁。枪声在远处响起。"
    assert words.not_so(["我掏出冲锋枪扫射"], told) == "火把照亮了岩壁。老陈看见法师之手托着书飘下来。" and words.not_so([], told) == told


def test_people_go_by_more_than_one_name() -> None:
    assert other_names("柚原千代") == ["柚原千代", "千代"] and other_names("托马斯·雷诺警探") == ["雷诺"] and other_names("老陈") == ["老陈"]
    assert words.in_nobodys_mouth(["老陈"], "林舟笑着跟老陈套近乎：“您写得真好。”", "林舟", learns="") == ""
    assert "快走" in words.in_nobodys_mouth(["老陈"], "林舟问老陈，老陈说：“快走。”", "林舟", learns="")


def test_she_who_looks_away_is_not_the_one_who_asked() -> None:
    assert words.by_name("她避开江宁的目光，转身走了。", "江宁", hears="沈莲") == "沈莲避开江宁的目光，转身走了。"
    assert words.by_name("她支吾道：“我不清楚。”", "江宁") == "对方支吾道：“我不清楚。”" and words.by_name("她翻开账本。", "江宁") == "江宁翻开账本。"
    assert words.without_slips("沈莲笑了笑，好感度悄然提升。") == "沈莲笑了笑。"


def test_several_people_are_told_by_name_who_sees_what() -> None:
    assert words.by_name("窗外有人影，你看见他招手：“你来。”", "江宁") == "窗外有人影，江宁看见他招手：“你来。”"
    assert words.to_all("雨声盖住了你的脚步，你们互相看了看。") == "雨声盖住了你们的脚步，你们互相看了看。"


def test_lighting_the_lighthouse_takes_going_there_first() -> None:
    for text, way in (("我把灯塔点着", "灯塔"), ("我搜一下仓库", "仓库"), ("我看看灯塔为什么不亮", ""), ("我把灯点着", ""), ("我说：“把灯塔点着！”", "")):
        assert words.works_on(text, ["灯塔", "仓库"]) == way, text


def test_the_same_step_back_is_the_same_whatever_is_said_with_it() -> None:
    before = ["我退到门口，观察房间布局：“别冲动，海里有东西。”"]
    assert words.same_again("我退到门口，观察房间布局：“海风这么大，船随时会翻。”", before)
    assert not words.same_again("我问老板：“昨晚谁来过？”", ["我问老板：“后院锁着吗？”"])


def test_nobody_in_the_story_fails_a_stealth_roll() -> None:
    assert words.told_by_keeper("林舟想溜下楼，却因潜行失败踩响了楼板。老板说：“你的调查失败了。”", "林舟") == "林舟想溜下楼，却踩响了楼板。老板说：“你的调查失败了。”"


def test_a_threat_is_rolled_for_and_whoever_hears_it_reacts(app) -> None:
    table = Two(app)
    table.until_it_waits()  # The Keeper introduces whoever stands there.
    now, choices = table.now, {"侦查": "skill:侦查", "话术": "skill:话术", "恐吓": "skill:恐吓"}

    def deed(text: str) -> Any:
        return type("Deed", (), {"text": text, "actor_id": now.participants[0].actor_id})()
    npc = next(npc.name for npc in now.scenario.npcs if words.listener(now, f"我威胁{npc.name}。"))
    threat = deed(f"我威胁{npc}：不说我就报警！")
    assert words.what_fits(now, threat, choices, words.NO_ROLL) == "恐吓" and words.what_fits(now, threat, choices, "话术") == "话术"
    assert words.what_fits(now, deed("我翻翻柜台。"), choices, words.NO_ROLL) == words.NO_ROLL
    assert words.what_fits(now, deed(f"我对{npc}摊开手，示意自己没有威胁。"), choices, words.NO_ROLL) == words.NO_ROLL
    hears = words.listener(now, threat.text)
    assert npc in words.plain_result(words.Told(threat, "林舟"), hears=hears) and npc not in words.plain_result(words.Told(deed("我翻翻柜台。"), "林舟"), hears=hears)
    assert words.listener(now, "我威胁火星人。") in ("", npc) and not words.listener(now, "我翻翻柜台。")


# --- what a small model gets wrong -----------------------------------------------------------------------------------

def _turn(does: str, says: str = "", goes_to: str = "") -> str:
    return words.as_declaration(words.PlayerTurn(does=does, says=says, goes_to=goes_to))


def test_the_cemetery_is_found_by_asking_and_the_hidden_village_is_not() -> None:
    assert words.easily_found(["我们去墓地挖坟看看。"], "天主墓地") and words.easily_found(["走，去图书馆。"], "市立图书馆")
    for said, place in (("我们去墓地。", "废弃墓地"), ("我昨天去过墓地。", "天主墓地"), ("我问他墓地在哪。", "天主墓地"), ("我们去地窖。", "天主墓地")):
        assert not words.easily_found([said], place), said
    assert words.names_one_of(["我们直接去魔女之村。"], ["天主墓地", "魔女之村"]) == "魔女之村" and not words.names_one_of(["我问他魔女之村的事。"], ["魔女之村"])


def test_nobody_says_the_same_line_three_times() -> None:
    line = "老板扭过脸去：“他自己惹的事，别想跟我打听。”"
    assert words.fresh(line, does="我翻墙上的笔记。", before=[words.for_model(line)]) == ""


def test_who_was_talked_round_does_talk(app) -> None:
    source = type("Deed", (), {"text": "我递根烟，套他的话。"})()
    yes = words.Told(source, "林舟", {"what": "话术", "result": "极难成功"})  # type: ignore[arg-type]
    assert words.takes_it_back(yes, "老板接过烟：“他自己惹的事，别想跟我打听。”") and not words.takes_it_back(yes, "老板接过烟：“他走之前跟人吵过一架。”")
    no = words.Told(source, "林舟", {"what": "话术", "result": "失败"}, missed=True)  # type: ignore[arg-type]
    assert not words.takes_it_back(no, "老板接过烟：“无可奉告。”")


def test_a_question_gets_an_answer_and_not_an_echo() -> None:
    asked, said = "我问镇长这趟给多少钱，先付一半行不行", ["老板，来杯麦酒！", "我问镇长这趟给多少钱，先付一半行不行"]
    assert words.fresh("林舟看着镇长：“老板，来杯麦酒！这趟给多少钱，先付一半行不行？”火光映着他的脸。", does=asked, theirs=said) == "火光映着他的脸。"
    assert words.fresh("林舟分头行动？屋里很静。", does="我们分头行动吧，我去书店，你去医院") == "屋里很静。"
    answer = "镇长摆摆手：“回来再给，一个子儿也不先付。”"
    assert words.fresh(answer, does=asked, theirs=said) == answer
    assert words.left_unanswered(asked, "火光映着他的脸。", ["林舟", "周宁"]) and not words.left_unanswered(asked, answer, ["林舟"])
    for does, text in (("我看看柜台后面。", "柜台后面堆着空瓶子。"), ("我问周宁：“你带钱了吗？”", "灯闪了一下。"), ("我问有没有人在。", "屋里没人应声。")):
        assert not words.left_unanswered(does, text, ["林舟", "周宁"]), does


def test_what_was_kept_quiet_stays_quiet() -> None:
    for text, left in (
        ("侏儒们含糊地咳嗽，并未告知国王科伯兹此刻正被关在寝室内受困。", "侏儒们含糊地咳嗽，没有多说。"),
        ("她低下头，没有告诉你们老周昨晚去过地窖。", "她低下头，没有多说。"),
        ("林晚照翻了翻抽屉，没有发现柜子后面藏着一把钥匙。", "林晚照翻了翻抽屉，没有发现什么。"),
    ):
        assert words.without_slips(text) == left
    for text in ("她没有告诉你们老周去了哪里。", "他没有提到自己的名字。", "你没有发现有人跟着你。", "没有看到任何被翻动过的痕迹。", "他没有说出那本账簿的下落。", "你没有发现值钱的东西。", "他不知道怎么开口。", "纪婶端着杯子，不知道正在发呆的他醒了没有。", "你们不知道是该笑，还是该哭着跑掉。"):
        assert words.without_slips(text) == text


def test_a_tic_is_left_out_after_the_second_time() -> None:
    before = ["我退半步，手帕轻拭弩矢，看她的脸。", "我侧身挡住布琳，手帕轻拭弩矢。"]
    for does, left in (("我检查断绳，手帕轻拭弩矢。", "我检查断绳"), ("手帕轻拭弩矢，我推门进去。", "我推门进去"), ("我手帕轻拭弩矢。", ""), ("我检查断绳，用手帕轻拭弩矢。", "我检查断绳"), ("我看她的脸，问她昨晚在哪。", "我看她的脸，问她昨晚在哪。")):
        assert words.as_declaration(words.PlayerTurn(does=does, says="", goes_to=""), before) == left


def test_speech_is_neither_doubled_nor_left_hanging() -> None:
    assert _turn("我退半步，低声道：“先看清退路。”", "先看清退路再动手。") == "我退半步，低声道：“先看清退路再动手。”"
    assert _turn("我照向暗门，轻声对周叙说：") == "我照向暗门"
    assert _turn("我压低声音对司机说") == ""
    assert _turn("我把昨晚的事照实说") == "我把昨晚的事照实说"


def test_with_people_at_the_table_an_ai_player_only_proposes_to_leave() -> None:
    wish = words.PlayerTurn(does="我合上账本。", says="", goes_to="阁楼")
    assert words.as_declaration(wish, asks=True) == "我合上账本。这里弄完，要不要一起去阁楼？"
    assert words.as_declaration(wish) == "我合上账本，然后去阁楼。"
    assert _turn("我合上账本", "这是谁补的？", "阁楼") == "我合上账本：“这是谁补的？”说完就去阁楼。"


def test_the_dead_do_not_sit_in_their_corner_again(app) -> None:
    now = Two(app).now
    npc, actor = now.scenario.npcs[0], now.participants[0].actor_id
    last = next(event for event in reversed(now.timeline) if event.actor_type == ActorType.KEEPER)

    def after(text: str) -> dict[str, str]:
        return words.lost(now.model_copy(update={"timeline": [*now.timeline, last.model_copy(update={"text": text})]}))
    assert not words.lost(now)
    for so in (f"灯灭了。{npc.name}倒在血泊里。", f"{npc.name}身上的厚外衣突然发出一阵刺耳的齿轮咬合声，整个人开始解体。", f"{npc.name}当场断了气。"):
        assert npc.name in after(so), so
    for not_so in (f"{npc.name}说，他儿子被害了。", f"{npc.name}的丈夫遇害以后，她不再说话。", f"{npc.name}没有死去。", f"{npc.name}喊：“{npc.name}死了！”", f"{npc.name}指着尸体。"):
        assert npc.name not in after(not_so), not_so
    now.timeline.append(last.model_copy(update={"text": f"{npc.name}当场断了气。"}))
    assert "不会再说话" in words._person(now, npc)["state"] and npc.name not in words.spare_action(now, actor, [])


def test_nobody_drops_dead_for_the_drama(app) -> None:
    now = Two(app).now
    name = now.scenario.npcs[0].name
    told = f"灯闪了一下。{name}倒在血泊中。你们面面相觑。"
    assert words.alive(now, told, allowed=["我把抽屉拉开。"]) == "灯闪了一下。你们面面相觑。"
    assert words.alive(now, told, allowed=[f"我朝{name}开枪。"]) == told, "what the players themselves did is the Keeper's to tell"
    assert words.alive(now, f"{name}身上的外衣裂开，整个人开始解体。灯闪了一下。", allowed=[]) == "灯闪了一下。"
    assert words.alive(now, f"{name}说，这里死过人。", allowed=[]) == f"{name}说，这里死过人。"


def test_the_keeper_does_not_speak_for_the_players(app) -> None:
    now = Two(app).now
    npc = now.scenario.npcs[0].name

    def told(text: str, learns: str = "") -> str:
        return words.in_nobodys_mouth([npc.name for npc in now.scenario.npcs], text, "林舟", learns=learns)
    assert told("林舟压低声音道：“钟停在三点。”门外有人走过。") == "门外有人走过。"
    assert told("林舟指着账本，语气凝重：“老校长曾是孤儿。”", "老校长曾是孤儿，被人收养。") == "林舟弄明白了一件事：老校长曾是孤儿。"
    assert told("林舟凑近查看，光柱扫过门把手，确认并未上锁，疑惑道：“门没锁！谁进来的？”") == "林舟凑近查看，光柱扫过门把手，确认并未上锁。"
    assert told("林舟凑近照片。她指着老校长的照片道：“他曾是孤儿，喊过一句“我弄错了”。”", "老校长曾是孤儿，被人收养。") == "林舟凑近照片。林舟弄明白了一件事：他曾是孤儿，喊过一句“我弄错了”。"
    assert words.in_nobodys_mouth([npc], "布琳收起酒杯，“那便出发吧。”雪还在下。", "布琳·石桥", learns="") == "雪还在下。", "the first name will do"
    for fine in (f"{npc}抬起头。她冷冷地说：“打烊了，明天再来。”", "林舟推开门，屋里传来一个声音：“谁在那儿？”", "林舟翻开本子，第一页写着：“别回头。”"):
        assert told(fine) == fine
    for fine in (f"林舟敲了敲柜台，{npc}头也不抬：“打烊了。”", "林舟问了一句，对方冷冷地说：“不知道。”", "门里有人喊：“谁？”"):
        assert told(fine) == fine


def test_the_same_scene_is_not_told_over_and_over() -> None:
    before = ["司机依旧挡在暗门前，眼神警惕，手按着腰带，对你们的问题只字不提。"]
    assert words.fresh("司机依旧挡在暗门前，眼神警惕，手按着腰带，对江宁的问题只字不提。门后有水声。", does="", before=before) == "门后有水声。"


def test_a_player_without_an_idea_does_not_ask_the_same_thing_twice(app) -> None:
    table = Two(app, ai=("江宁",))
    taken: list[str] = []
    for _ in range(6):
        taken.append(words.spare_action(table.now, table.people[1], taken))
    assert len(set(taken)) >= 4 and all(one != after for one, after in zip(taken, taken[1:]))


# --- in a group chat -------------------------------------------------------------------------------------------------

def test_a_group_talks_the_way_groups_talk(app) -> None:
    table = Table(app)
    table.sit_down()
    table.keeper()
    table.chat.news()
    assert table.says(LIN, "（老板是男的女的？）") == [] and next_step(table.now).kind == Kind.ANSWER
    table.keeper()
    assert any(said.room == GROUP and "主持人：（" in said.text for said in table.chat.news())
    table.says(LIN, "我走到柜台前")
    turn = len(inspect_player_turn(table.now).source_actions)
    assert turn == 1 and not any("没有" in said.text for said in table.says(LIN, "敲敲桌子"))
    assert "林舟：（敲敲桌子）" in [event.text for event in talk(table.now)], "the rest of what somebody types is heard and is no second turn"


def test_fingers_used_to_a_dice_bot_find_what_they_expect(app) -> None:
    table = Table(app)
    table.sit_down()
    table.keeper()
    table.chat.news()
    assert "还没要你掷" in table.says(JIANG, ".ra 侦查")[0].text
    table.says(JIANG, ".r 2d6 看看运气")
    assert any("2D6" in event.text.upper() and "看看运气" in event.text for event in table.now.timeline)
    table.says(JIANG, "。rh")
    hidden = table.now.timeline[-1]
    assert hidden.visibility_scope != "public"
    assert "不认得" in table.says(JIANG, ".st 力量50")[0].text


# --- and in the other game -------------------------------------------------------------------------------------------

@pytest.fixture
def evening(tmp_path) -> Iterator[Evening]:
    with Evening(Settings(db_url=f"sqlite:///{(tmp_path / 'dnd.sqlite').as_posix()}"), heroes="ready") as evening:
        evening.sit_down()
        evening.desk()
        evening.dm.press("/do/start")
        yield evening


def test_dnd_players_talk_across_the_table_too(evening: Evening) -> None:
    first, second = (hero.hero_id for hero in evening.table().heroes)
    evening.own(first)
    deeds = len(evening.table().deeds)
    evening.seats[first].press("/do/talk", text="这座桥有多宽？")
    evening.own(first)
    evening.seats[first].press("/do/act", text="（我去倒杯水）")
    assert len(evening.table().deeds) == deeds and "（这座桥有多宽？）" in evening.own(second).said and "（我去倒杯水）" in evening.own(second).said
    evening.own(first)
    evening.seats[first].press("/do/talk", text="我能偷偷拿走戒指吗？", private=True)
    assert "偷偷拿走戒指" not in evening.own(second).html and evening.desk().html.count("偷偷拿走戒指") == 2, "once in the record, once where the Dungeon Master is looking"
    evening.dm.press("/do/talk", text="三步宽。")
    assert "（三步宽。）" in evening.own(second).text


def _change(evening: Evening, act: Any) -> None:
    evening.app.state.dnd.change(evening.table_id, act, label="准备")


def test_dnd_questions_go_to_the_ai_only_if_it_runs_the_table(evening: Evening) -> None:
    first = evening.table().heroes[0].hero_id
    _change(evening, lambda play: play.aside("这里有几个出口？", hero_id=first))
    table = evening.table()
    assert dnd_next_step(table.model_copy(update={"auto": Sitting(dm=False, seats=[table.heroes[1].hero_id])})).kind != DndKind.ANSWER
    assert dnd_next_step(table.model_copy(update={"auto": Sitting(dm=True)})).kind == DndKind.ANSWER
    _change(evening, lambda play: play.aside("哈哈，这座桥", hero_id=first))
    answered = evening.table()
    step = dnd_next_step(answered.model_copy(update={"auto": Sitting(dm=True)}))
    assert [one.text for one in step.item] == ["这里有几个出口？"]


def test_dnd_a_check_can_be_thought_over_until_the_dice_are_thrown(evening: Evening) -> None:
    first, second = (hero.hero_id for hero in evening.table().heroes)
    _change(evening, lambda play: play.declare(first, "我从桥栏杆上走过去。"))
    _change(evening, lambda play: play.ask([first], what="acrobatics", dc=15))
    assert "换个做法" in evening.own(first).said and "换个做法" not in evening.own(second).said
    evening.seats[first].press("/do/think-again")
    assert not evening.table().asks and not evening.table().deeds
    _change(evening, lambda play: play.ask([first], what="wis", kind="save", dc=15))
    assert "换个做法" not in evening.own(first).said, "a saving throw is nobody's idea"
    with pytest.raises(Refusal):
        _change(evening, lambda play: play.think_again(first))


def test_the_keeper_is_nobody_in_the_story_and_settles_nothing_for_the_players() -> None:
    assert words.told_by_keeper("林舟：夏普医师眼神躲闪。我把急救包塞进兜里，摸了摸我的口袋。“我不知道。”", "林舟") == "夏普医师眼神躲闪。林舟把急救包塞进兜里，摸了摸自己的口袋。“我不知道。”"
    assert words.told_by_keeper("林舟：“走。”", "林舟") == "林舟：“走。”"
    assert words.nothing_settled("走廊里没有声音。众人决定前往文森特酒馆，那里或许藏着线索。") == "走廊里没有声音。"
    assert words.nothing_settled("他说：“你们决定好了没有？我可等不了。”") == "他说：“你们决定好了没有？我可等不了。”"


def test_the_same_answer_twice_is_told_once_and_nothing_hangs_over() -> None:
    before = ["他弹了个不协和的和弦：“爵士？那是风在吹，不是谁教的。”"]
    assert words.fresh("黑锡人被拽了起来，袖口的锡皮冰凉粗糙，蹭了人一手灰：“爵士？那是风在吹，不是谁教的。”门外有人咳嗽。", does="", before=before) == "门外有人咳嗽。"
    assert words.sentences("背面写着“别信任何人。”，字迹潦草。门开了。") == ["背面写着“别信任何人。”，字迹潦草。", "门开了。"]


def test_a_temper_shows_a_different_side_every_round() -> None:
    temper = words.tempers()["careful"]
    first, later = words.one_side(temper, 0), {words.one_side(temper, turn) for turn in range(1, 4)}
    assert temper["plays"] in first and len(later) == 3 and all(one.startswith(temper["label"]) and len(one) < len(first) for one in later)
