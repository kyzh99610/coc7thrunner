"""Whoever is asked answers for himself, and nobody tells the opposite of what was told two rounds ago."""
from __future__ import annotations

from collections import Counter
from typing import Any

import pytest

from coc_runner.application import auto_table_words as words, dnd_auto_words as dnd_words
from coc_runner.application.straight_answers import answers_to, beside_the_point, fitting, has_to_do, lets_slip, not_twice, offers_to_all, same_matter, says_again
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.dnd.adventures import built_in
from coc_runner.domain import auto_table
from coc_runner.application.what_stands import (
    NOTHING, UP_TO_HIM, SideBySide, Steady, addressed, another_figure, as_he_told_it, as_the_story_goes, asked_by_mates, bearing_on, besides_the_clue, clash, could_clash, in_his_own_words, in_order_of_weight, insists, left_to_him, mate_asked, somebody, speeches, statements, told_this_round, what_about, whoever_it_was, without_bystanders, worth_checking,
)
from tests.test_auto_table import _alone, _dice_say, _open_table, _rolls, _saved, _say, _seat, _wait_for_people, app  # noqa: F401
from tests.test_dnd_auto import StandIn, _asks, _inn, _open, tables  # noqa: F401

_PEOPLE = [somebody("秦老板", "旅店老板，五十来岁"), somebody("张嫂", "厨娘"), somebody("罗伯特·哈德", "看守灯塔的人，左撇子"), somebody("第七位房客", "灰雨衣，草帽，从不抬头。\n其实是失踪的船长。")]


@pytest.mark.parametrize(("text", "who"), [
    ("秦老板把账本一合：“钥匙在我这儿。”", "秦老板"), ("林舟问起账本，秦老板压低声音打断道：“别提这个。”", "秦老板"), ("林舟看着张嫂，她把围裙一解，低声说：“我不干了。”", "张嫂"),
    ("秦老板的账本摊在桌上。张嫂瞥了一眼，小声说：“少了一页。”", "张嫂"), ("老板擦着柜台说：“客满了。”", "秦老板"), ("罗伯特摆摆手：“灯早就灭了。”", "罗伯特·哈德"),
    ("门口的店员头也不抬：“没见过。”", "店员"), ("“我从北边来。”穿灰雨衣的房客回答。", "第七位房客"), ("林舟压低声音：“谁在那儿？”", "林舟"), ("墙上写着几个字：“勿入”。", "")])
def test_it_is_clear_who_speaks(text: str, who: str) -> None:
    assert [one.who for one in speeches(text, _PEOPLE, ["林舟"]) if one.words] == [who]


def test_he_goes_on_speaking() -> None:
    stranger = "张嫂三天没有出门。给你们开大门的是焦顺，他压低了嗓子说：“里头有人咳嗽。”"
    assert [one.who for one in speeches(stranger, _PEOPLE) if one.words] == ["焦顺"], "he is in nobody's list of people, and it is he all the same"
    assert [one.who for one in speeches("张嫂叹了口气：“汤凉了。”“再热一热也行。”", _PEOPLE) if one.words] == ["张嫂", "张嫂"]


def test_the_one_who_is_asked_answers_and_nobody_is_quicker() -> None:
    both = "张嫂摇摇头：“我睡得早。”秦老板插嘴道：“她什么也不知道。”他敲了敲柜台。"
    assert in_his_own_words(both, "张嫂", _PEOPLE) == "张嫂摇摇头：“我睡得早。”"
    assert in_his_own_words("秦老板抢着说：“她什么也不知道。”", "张嫂", _PEOPLE) == ""
    assert in_his_own_words("秦老板抢着说：“她什么也不知道。”张嫂点点头。", "张嫂", _PEOPLE) == "张嫂点点头。", "a nod is hers"
    assert in_his_own_words(both, "大堂里的客人", _PEOPLE) == both and in_his_own_words(both, "", _PEOPLE) == both, "a crowd may all talk at once"
    clue = "秦老板插嘴道：“地窖的锁是上星期三换的。”"
    assert in_his_own_words(f"张嫂摇摇头。{clue}", "张嫂", _PEOPLE, keep="地窖的锁上星期三换过。") == f"张嫂摇摇头。{clue}", "what they have found is told, whoever says it"
    assert without_bystanders("雨小了一点。秦老板又说：“我可没锁门。”", _PEOPLE) == "雨小了一点。"


@pytest.mark.parametrize(("text", "who"), [
    ("我问看门的老葛：张嫂是哪天来的？", "看门的老葛"), ("我问她：你是谁？", ""), ("我悄悄问张嫂，老板去哪儿了？", "张嫂"), ("我跟秦老板说：“别怕。”", "秦老板"), ("我再问一下值班医生：几点交班？", "值班医生"), ("我看看墙上的钟。", ""), ("我翻出账本给秦老板看：“这是谁的字？”", "秦老板")])
def test_it_is_clear_who_is_asked(text: str, who: str) -> None:
    assert addressed(text) == who


def test_he_has_a_name_again_when_the_sentence_with_it_is_gone() -> None:
    assert in_his_own_words("张嫂抢着说：“我来讲。”他搁下账本，说：“秦某人不赖账。”", "秦老板", [*_PEOPLE[:1]]) .startswith("张嫂")
    left = in_his_own_words("张嫂抢着说：“我来讲！”秦老板皱眉。", "秦老板", _PEOPLE)
    assert left == "秦老板皱眉。" and in_his_own_words("他搁下账本，说：“我不赖账。”", "秦老板", _PEOPLE).startswith("秦老板搁下账本")


def test_the_same_words_twice_are_no_contradiction() -> None:
    line = "秦老板说：「昨晚我数过，住店的一共七个人。」"
    assert could_clash("秦老板说：“昨晚我数过，住店的一共七个人。”", [line, line, "张嫂说：「后门没锁。」"]) == ["张嫂说：「后门没锁。」"]
    assert insists(line, "秦老板", "你昨晚数过住店的人吗？", [line]) == "秦老板说：“还是那句话：昨晚我数过，住店的一共七个人。”" and not insists(line, "张嫂", "几个人住店？") and not insists("雨停了。", "张嫂", "雨停了吗？") and not insists(line, "秦老板", "煤放在哪儿？")


_TOLD = ["林舟推开门。", "秦老板说：“昨晚我数过，住店的一共七个人。”雨还在下。", "张嫂擦着锅：“腌鱼放在后院的缸里。”", "墙角坐着一个穿灰雨衣的房客，面前的汤一口没动。", "从“码头”来到“雾港旅店”。大堂的钟停在两点十分。"]


def test_what_has_been_said_about_it_is_at_hand() -> None:
    said = statements(_TOLD, _PEOPLE, ["林舟"])
    assert ("秦老板", "秦老板说：「昨晚我数过，住店的一共七个人。」") in said and not any("来到" in line or "林舟" in line for _, line in said)
    assert bearing_on("我问张嫂：穿灰雨衣的房客是什么时候来的？", said, who="张嫂", cast=_PEOPLE)[-1].startswith("墙角坐着一个穿灰雨衣的房客")
    assert "昨晚我数过" in "".join(bearing_on("我问秦老板：后门锁了没有？", said, who="秦老板", cast=_PEOPLE)), "he is shown his own last words, whatever he is asked"
    assert bearing_on("我抬头看看房梁。", said) == []


def test_only_what_claims_something_is_held_against_the_record() -> None:
    assert worth_checking("秦老板说：“他今早才进的门。”") and worth_checking("后院的缸里没有鱼。") and not worth_checking("林舟推开窗，把伞收好。")


def test_a_suspicion_is_looked_at_twice() -> None:
    """Asked which line it contradicts, a small model points at one even where two people agree."""
    asked, answers = [], {"steady": Steady(clash="2"), "steady_pair": SideBySide(about="他在不在", before_says="坐在墙角", now_says="走了", verdict="只能有一个是真的")}

    def ask(key: str, context: dict[str, Any], schema: dict[str, Any], shape: Any) -> Any:
        asked.append((key, context, schema))
        return answers[key]
    found = lambda: clash(ask, "张嫂说：“他早就走了。”", "我问张嫂。", ["墙角坐着一个房客。"], ["张嫂", "第七位房客"])  # noqa: E731
    assert found() == "墙角坐着一个房客。"
    assert asked[0][1]["stands"] == {"1": "现在就在这里的人：张嫂、第七位房客。", "2": "墙角坐着一个房客。"} and asked[0][2]["properties"]["clash"]["enum"] == [NOTHING, "1", "2"]
    assert asked[1][1] == {"before": "墙角坐着一个房客。", "does": "我问张嫂。", "now": "张嫂说：「他早就走了。」"}
    for change in ({"verdict": "都能是真的"}, {"about": NOTHING}, {"before_says": "没有提到"}, {"now_says": "她说记不清了"}, {"before_says": "把抹布往肩上一搭", "now_says": "把抹布往肩头一搭"}):
        answers["steady_pair"] = SideBySide(**{"about": "他在不在", "before_says": "坐在墙角", "now_says": "走了", "verdict": "只能有一个是真的", **change})
        assert found() == ""
    answers["steady"], asked[:] = Steady(), []
    assert found() == "" and len(asked) == 1 and clash(ask, "林舟推开窗，把伞收好。", "", ["墙角坐着一个房客。"]) == "" and len(asked) == 1


# --- at the table ------------------------------------------------------------------------------------------------------

_SIDES = {"about": "这件事", "before_says": "从前那样", "now_says": "如今这般"}


def _keeper(app, tells: list[str], fault: Any = NOTHING, **answers: Any):  # noqa: F811
    """A Keeper that says these lines one after the other, and finds fault with what the test says is wrong."""
    lines, now = list(tells), {"text": ""}

    def says(key: str, context: dict[str, Any]) -> str:
        return "" if key == "after" or not lines else _SIDES.get(key) if key in _SIDES else lines.pop(0) if len(lines) > 1 else lines[0]
    table, session_id, model, llm = _alone(app, says=says, **answers)
    plain = model.picks

    def picks(key: str, choices: list[str]) -> str | None:
        return (fault(model.asked[-1][1]) if callable(fault) else fault) if key == "clash" else choices[-1] if key == "verdict" else plain(key, choices)
    model.picks = picks
    return lambda text: _say(app, table, session_id, llm, text), model, lambda: _rolls(app, table, session_id, llm), now


def _reminders(model: StandIn) -> str:
    return "".join(line for _, context in model.asked for line in context.get("reminders", []))


def test_a_bystander_who_is_quicker_is_not_heard(app) -> None:  # noqa: F811
    say, model, _, _ = _keeper(app, ["张嫂抢着说：“老板昨晚没睡。”"])
    told = say("我问秦老板：煤是什么时候送来的？").timeline[-1].text
    assert told == "秦老板想了想：“煤是夜里送的，走后院，这几天雨大，送得比平时晚。”"
    assert "问的是秦老板" in _reminders(model)
    asked = [one for who, context in model.asked if who == "主持" for one in context.get("actions", [])]
    assert asked and all(one["speaks_to"] == "秦老板" for one in asked)


def test_the_opposite_of_what_was_told_is_told_again(app) -> None:  # noqa: F811
    first, wrong, right = "秦老板说：“地下室锁了三年，钥匙在我身上。”", "秦老板说：“地下室从来不锁，谁都能下去。”", "秦老板说：“锁是我亲手挂上去的。”"

    def fault(context: dict[str, Any]) -> str:
        return next((at for at, line in context["stands"].items() if "锁了三年" in line), NOTHING) if "从来不锁" in context["new"] else NOTHING
    say, model, _, _ = _keeper(app, [first, wrong, wrong, right], fault)
    assert "锁了三年" in say("我问秦老板：地下室能进去吗？").timeline[-1].text
    told = say("我问秦老板：地下室平时锁着吗？").timeline[-1].text
    assert "从来不锁" not in told and "谁都能下去" not in told
    assert "对不上" in _reminders(model) and "锁了三年" in _reminders(model)
    shown = [context["stands"] for _, context in model.asked if "actions" in context and "stands" in context]
    assert any("锁了三年" in line for lines in shown for line in lines), "the Keeper sees what was said before it writes"


def test_twice_the_opposite_and_the_module_speaks(app) -> None:  # noqa: F811
    say, _, _, _ = _keeper(app, ["秦老板说：“煤是今早才送到的，走的前门。”"], lambda context: "1" if "前门" in context["new"] else NOTHING)
    assert say("我问秦老板：煤是什么时候送来的？").timeline[-1].text == "秦老板想了想：“煤是夜里送的，走后院，这几天雨大，送得比平时晚。”"


def test_whoever_is_talked_round_may_change_his_story(app) -> None:  # noqa: F811
    _dice_say(app, lambda target: 2)
    say, _, roll, _ = _keeper(app, ["秦老板说：“好吧，钥匙不在我身上，在阁楼的铁盒里。”"], "1", roll="话术")
    say("我骗秦老板，说警察已经在路上了，让他说实话。")
    assert "在阁楼的铁盒里" in "".join(event.text for event in roll().timeline[-3:])


def test_whoever_keeps_changing_his_story_is_held_to_it(app) -> None:  # noqa: F811
    first, wrong = "秦老板说：“伙计上礼拜辞工了，回了乡下。”", "秦老板说：“伙计刚才还在楼上擦窗。”"
    say, _, _, _ = _keeper(app, [first, wrong], lambda context: next((at for at, line in context["stands"].items() if "辞工" in line), NOTHING) if "擦窗" in context["new"] else NOTHING)
    say("我问秦老板：你店里的伙计呢？")
    assert say("我问秦老板：伙计在楼上吗？").timeline[-1].text == "秦老板说：“还是那句话：伙计上礼拜辞工了，回了乡下。”"


def test_a_question_for_somebody_without_an_entry_is_not_answered_by_the_landlord(app) -> None:  # noqa: F811
    say, model, _, _ = _keeper(app, ["秦老板说：“更夫老葛前天就病了，你们别去吵他。”", "秦老板抢着说：“他耳背。”"])
    session = say("我问秦老板：夜里谁巡更？")
    assert words.listener(session, "我问更夫老葛：秦老板几点睡的？") == words.asks_somebody(session, "我问更夫老葛：秦老板几点睡的？") == ""
    assert words.talks_to(session, "我问更夫老葛：秦老板几点睡的？") == "更夫老葛" and words.listener(session, "我问秦老板：张嫂几点睡的？") == "秦老板"
    told = say("我问更夫老葛：秦老板几点睡的？").timeline[-1].text
    assert "耳背" not in told and "问的是更夫老葛" in _reminders(model)


def test_two_landlords_and_the_one_who_is_here_is_meant(app) -> None:  # noqa: F811
    _, session_id, _, _ = _alone(app)
    session = _saved(app, session_id)
    here = next(npc for npc in session.scenario.npcs if npc.name == "秦老板")
    elsewhere = here.model_copy(update={"npc_id": "npc.other", "name": "贺掌柜", "role": f"隔壁客栈的老板，{here.role}"})
    session.scenario.npcs.append(elsewhere)
    assert words.not_here(session, "我问旅店老板秦老板：账房在哪儿？") is None and words.not_here(session, "我问贺掌柜：账房在哪儿？") is not None


def test_asked_in_other_words_he_says_it_once_more(app) -> None:  # noqa: F811
    """He has told them already, and it is the answer to this question as well. “I cannot tell” would be a lie."""
    line = "秦老板说：“伙计是前天傍晚到的，在柜台后头睡了两夜。”"
    say, _, _, _ = _keeper(app, [line])
    say("我问秦老板：你店里的伙计睡在哪儿？")
    assert say("我问秦老板：新来的那个人，什么时候进的门？").timeline[-1].text == line
    assert says_again("我问老秦：你几点关门？", "老秦说：“十点。”", "老秦") and not says_again("我问老秦：你几点关门？", "老秦说：“风大，你们早点回去吧。”", "老秦")
    assert not says_again("我问老秦：你几点关门？", "老秦望着窗外，没有说话。", "老秦")


def test_what_somebody_else_would_say_counts_before_he_has_said_it() -> None:
    tells = [("秦老板", ["煤是夜里送的，走后院。"]), ("张嫂", ["送煤的单子我留着副联。", "散场快十一点了。"])]
    assert as_the_story_goes("我问秦老板：戏几点散场的？秦老板说：“散场是两点。”", "秦老板", tells, _PEOPLE) == ["张嫂说：「散场快十一点了。」"]
    assert as_the_story_goes("煤是什么时候送的？", "秦老板", tells, _PEOPLE)[0].startswith("秦老板说") and as_the_story_goes("煤是什么时候送的？", "", tells, _PEOPLE) == []


@pytest.mark.parametrize(("text", "stays"), [
    ("我问哈夫丹：你去对岸做什么？", True), ("我问莫琳：去对岸要多少钱？", True), ("我问大家：我们去对岸吗？", True), ("我问莫琳：去对岸要多少钱？然后我们去对岸。", False), ("我去对岸看看。", False)])
def test_a_question_about_a_place_is_no_departure(text: str, stays: bool) -> None:
    assert words.only_a_question(text) is stays
    assert words.where_to([words.own_way(text)], ["对岸的芦苇滩"]) == ("" if stays else "对岸的芦苇滩")
    assert not words.split_up(text)


def test_nobody_rides_off_because_of_a_question(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    here = tables.table(table_id).scene
    way = next(one for one in tables.table(table_id).adventure.scenes if any(each.to == one.scene_id for each in here.exits))
    chosen = {"finds": "", "roll": "不用掷", "goes_to": way.title, "fight": "否", "gives": "", "rest": "不休息", "ending": "", "clash": NOTHING}
    model = StandIn(2, says=lambda key, context: "" if key == "after" else "伊芙琳说：“那边冷得很，没人去。”", picks=lambda key, choices: chosen.get(key))
    _asks(tables, auto, table_id, hero, f"我问伊芙琳：你去{way.title}做什么？", model)
    assert tables.table(table_id).scene.scene_id == here.scene_id


@pytest.mark.parametrize(("asked", "told", "beside"), [
    ("马洛伊跟了您几年了？", "他是我的保镖，办事很靠得住。", True), ("煤几点送到的？", "夜里，走后院。", False), ("一共几个人？", "我可没数过。", False), ("钥匙在哪儿？", "在我这儿。", False),
    ("你开店几年了？", "打小就在这儿。", False), ("你今年多大？", "四十二，手还稳着呢。", False), ("他是什么时候走的？", "他这人向来话少。", True),
    ("门坏了几天了？", "就是绳子松了，我重新拴了三道。", True), ("你敲了几遍门？", "敲了三遍，没人应。", False),
    ("他送信送了几年？", "我夜里十点锁门，早上五点半开。", True), ("他送信送了几年？", "去年刚来的。", False), ("他送信送了几年？", "三个多月。", False), ("你几点锁门？", "这锁跟了我八年。", True), ("你几点锁门？", "天一黑就锁。", False),
    ("店里几个人？", "我开店七年了。", True), ("店里几个人？", "就我和张嫂两个。", False), ("你今年多大？", "十点了，我要关门。", True), ("你家里几口人？", "三口人。", False), ("信是哪天到的？", "礼拜三。", False)])
def test_who_asks_for_a_number_wants_a_number(asked: str, told: str, beside: bool) -> None:
    assert beside_the_point(f"我问秦老板：{asked}", f"秦老板说：“{told}”") is beside


def test_an_answer_beside_the_point_is_asked_for_again(app) -> None:  # noqa: F811
    say, model, _, _ = _keeper(app, ["秦老板说：“他是个老实人，手脚勤快，从来不偷懒。”", "秦老板说：“他是个老实人，手脚勤快，从来不偷懒。”", "秦老板说：“跟了我六年了。”"])
    assert say("我问秦老板：你那伙计跟了你几年了？").timeline[-1].text == "秦老板说：“跟了我六年了。”"
    assert "问的是数目或者时间" in _reminders(model)


def test_the_same_goes_for_the_inn(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    lines = iter(["贝尔纳说：“霍克是我的护卫，力气大，不多话。”"] * 2)
    model = StandIn(2, says=lambda key, context: "" if key == "after" else _SIDES.get(key) or next(lines, "贝尔纳说：“跟了我四年了，从南边一路走过来的。”"), picks=lambda key, choices: {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否", "clash": NOTHING}.get(key))
    assert "四年" in _asks(tables, auto, table_id, hero, "我问贝尔纳：霍克跟了你几年了？", model).log[-1].text
    assert "问的是数目或者时间" in _reminders(model)


def test_another_man_is_asked_about_himself() -> None:
    names = ["杰克·马洛伊", "一之濑透", "秦老板"]
    assert not same_matter("我问一之濑透：你来这儿多久了？", "我问保镖马洛伊：你来这儿多久了？", names)
    assert same_matter("我再问保镖马洛伊：你来这儿多久了？", "我问马洛伊：你来这儿多久了？", names) and same_matter("我问秦老板：戏服一共有几件？", "我问一之濑透：戏服一共有几件？", names)


def test_two_people_in_one_round_do_not_say_the_opposite() -> None:
    told = [("林舟", "秦老板说：“邮差是秋天来的，具体哪天我记不清。”"), ("江宁", "张嫂说：“邮差上周三才来，借了本旧书。”")]
    assert told_this_round(told, "江宁", _PEOPLE, ["林舟", "江宁"], told[1][1]) == ["秦老板说：「邮差是秋天来的，具体哪天我记不清。」"]
    assert told_this_round(told, "林舟", _PEOPLE, ["林舟", "江宁"], told[0][1]) == []


def test_he_keeps_to_his_own_answer_even_against_the_module(tables) -> None:  # noqa: F811
    """“On the stairs”, he said. The module has him say “at my bedside”; now it is too late for that, and “as I said” would be a lie."""
    auto, table_id, hero = _inn(tables)
    lines, before = iter(["贝尔纳说：“放在楼梯上。谁碰了它，谁就是贼。”", "贝尔纳说：“箱子就在我枕头底下。”", "贝尔纳说：“箱子在马厩里。”"]), ""

    def picks(key, choices):
        if key != "clash":
            return choices[-1] if key == "verdict" else {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否"}.get(key)
        return next((at for at, line in model.asked[-1][1]["stands"].items() if before and "放在楼梯上" in line), NOTHING)
    model = StandIn(2, says=lambda key, context: "" if key == "after" else _SIDES.get(key) if key in _SIDES else next(lines, ""), picks=picks)
    before = _asks(tables, auto, table_id, hero, "我问贝尔纳：你的箱子昨晚放在哪儿？", model).log[-1].text
    table, again = tables.table(table_id), "我再问贝尔纳：箱子昨晚到底放在哪儿？"
    assert dnd_words.answered_before(table, [hero], again) == [("贝尔纳", "贝尔纳说：「放在楼梯上。谁碰了它，谁就是贼。」")] and dnd_words.answered_before(table, [hero], "我问贝尔纳：你打哪儿来？") == []
    assert _asks(tables, auto, table_id, hero, again, model).log[-1].text == "贝尔纳说：“还是那句话：放在楼梯上。谁碰了它，谁就是贼。”"


def test_what_he_has_answered_outweighs_what_the_module_gives_him() -> None:
    module = ["秦老板说：「钥匙挂在柜台后头。」", "张嫂说：「钥匙我可没碰过。」"]
    assert in_order_of_weight([("秦老板", "秦老板说：「在我身上，谁也不给。」")], module, "秦老板") == ["秦老板说：「在我身上，谁也不给。」", module[1]]
    assert in_order_of_weight([("张嫂", "张嫂说：「问老秦去。」")], module, "秦老板") == ["张嫂说：「问老秦去。」", *module]


def test_what_somebody_claims_does_not_wipe_out_the_footprints() -> None:
    """Only what has been seen is held against what is seen."""
    asked: list[dict] = []
    clash(lambda key, context, schema, shape: asked.append(context), "脚印朝后门延伸，泥水已经干了。", "我看看脚印。", ["金班主说：「后门通河埠头，没人走那条。」", "后门外是河埠头，地上一直是干的。"])
    assert [list(one["stands"].values()) for one in asked] == [["后门外是河埠头，地上一直是干的。"]]
    asked.clear()
    assert clash(lambda key, context, schema, shape: asked.append(context), "脚印朝后门延伸，泥水已经干了。", "我看看脚印。", ["金班主说：「后门通河埠头，没人走那条。」"]) == "" and not asked


def test_nobody_pulls_a_telephone_out_of_his_pocket_in_1985(app) -> None:  # noqa: F811
    say, model, _, _ = _keeper(app, ["秦老板说：“灯坏了。”"])
    now = say("我掏出手机拍照。")
    old, new = (now.model_copy(update={"scenario": now.scenario.model_copy(update={"hook": hook})}) for hook in ("1985 年的冬天，邮局停了电。", "2019 年的冬天，邮局停了电。"))
    assert words.ahead_of_its_time(old, "我掏出手机拍照。") == "手机" and not words.ahead_of_its_time(new, "我掏出手机拍照。") and not words.ahead_of_its_time(old, "我举起照相机拍照。")
    assert words.ahead_of_its_time(old, "我上网查查他。") == "互联网" and not words.ahead_of_its_time(old, "我看看渔网上沾着什么，有没有细微信号。")


def test_the_key_is_looked_up_and_not_everybody_who_is_mentioned() -> None:
    told = ["富商罗伯特正焦急地等着你们。", "罗伯特的女儿在门口等候。", "罗伯特先走一步，去料理后事。", "张嫂说：“十年了，从罗伯特先生当家起就一直在。”", "秦老板说：“我干了十年，从罗伯特先生当家起就在。”",
            "罗伯特说：“钥匙在我这儿。你们要找东西，去图书馆查查。”", "罗伯特说：“我母亲留下的古物都在楼上。”"]
    said, does, new = statements(told, _PEOPLE), "我问张嫂：收藏室的钥匙有几把？", "张嫂说：“只有一把，在我这儿。罗伯特先生让我转告你们，钥匙就在我手里。”"
    assert any("钥匙在我这儿" in line for line in bearing_on(what_about(does, new, "张嫂", _PEOPLE), said, who="张嫂", cast=_PEOPLE, most=3))
    assert "罗伯特" in what_about("我问张嫂：罗伯特先生在哪儿？", new, "张嫂", _PEOPLE) and what_about(does, new, "", _PEOPLE) == does + new


def test_a_secret_told_in_other_words_is_still_a_secret() -> None:
    secret = ["瞒着：他捡到一只木鞋，藏在筐底。", "急着收工回家。"]
    assert lets_slip("莫琳说：“那筐针线里藏着只木鞋，是你捡到的。”", secret, ["老渡口的木鞋"])
    assert not lets_slip("莫琳说：“那筐针线里藏着只木鞋，是你捡到的。”", secret, ["托比从筐底摸出他捡到的木鞋，原来藏在那儿。"]), "they know it by now"
    assert not lets_slip("托比说：“我这筐里有针线、纽扣和两瓶蜂蜜。”", secret, []) and not lets_slip("一只木鞋漂在水上。", secret, [])


def test_an_answer_without_a_name_belongs_to_whoever_was_asked() -> None:
    assert in_his_own_words("没看林舟，只盯着墙角：“七年。怎么，嫌我老？”", "张嫂", _PEOPLE, ["林舟"]) == "张嫂没看林舟，只盯着墙角：“七年。怎么，嫌我老？”"
    assert in_his_own_words("“七年。”", "张嫂", _PEOPLE) == "张嫂说：“七年。”" and in_his_own_words("张嫂头也没抬：“七年。”", "张嫂", _PEOPLE) == "张嫂头也没抬：“七年。”"
    assert whoever_it_was([("", "有人说：「七年。怎么，嫌我老？」"), ("", "灯灭了一盏。"), ("秦老板", "秦老板说：「三年。」")], "张嫂") == [("张嫂", "张嫂说：「七年。怎么，嫌我老？」"), ("秦老板", "秦老板说：「三年。」")]


def test_when_is_answered_by_a_line_with_a_day_in_it() -> None:
    lines = ["我要去对岸修桥，工钱是十五枚银币。", "石头用的是北山的，结实。", "我今天早上才到，走了一天一夜。"]
    assert fitting(lines, "我问石匠：你是什么时候来到这儿的？")[0] == lines[2] and has_to_do("我问石匠：你是什么时候到的？", lines[2])
    assert not has_to_do("我问石匠：货郎是什么时候到的？", lines[2]) and not has_to_do("我问石匠：你是什么时候到的？", lines[0])


def test_the_keeper_knows_which_decade_it_is(app) -> None:  # noqa: F811
    say, model, _, _ = _keeper(app, ["秦老板说：“我在这儿干了八年。”"])
    now = say("我问秦老板：你在这儿干了几年？")
    assert "1980 年代" in {context.get("era") for _, context in model.asked}
    assert words.era_of(now.model_copy(update={"scenario": now.scenario.model_copy(update={"hook": "1923 年的冬天，邮局停了电。"})})) == ("1923 年" if now.campaign_settings is None else "1980 年代")


def test_what_he_has_told_once_he_can_tell_again(app) -> None:  # noqa: F811
    """Three times the model has nothing: “I cannot tell” would be wrong, for he has told."""
    say, model, _, _ = _keeper(app, ["秦老板说：“我在这儿干了八年，从没换过地方。”", "秦老板往火里添了一块煤，没接话。"])
    assert "八年" in say("我问秦老板：你在这儿干了几年？").timeline[-1].text
    told = say("我再问秦老板：你刚才说在这儿干了几年？").timeline[-1].text
    assert told.startswith("秦老板说：“还是那句话：") and "八年" in told


def test_the_inn_remembers_as_well(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    lines = iter(["贝尔纳说：“霍克跟了我四年了，从南边一路走过来的。”"])
    model = StandIn(2, says=lambda key, context: "" if key == "after" else _SIDES.get(key) or next(lines, "贝尔纳把木箱抱紧了些，没接话。"), picks=lambda key, choices: {"finds": "", "roll": "不用掷", "goes_to": "", "clash": NOTHING}.get(key, choices[-1]))
    assert "四年" in _asks(tables, auto, table_id, hero, "我问贝尔纳：霍克跟了你几年了？", model).log[-1].text
    assert "还是那句话：霍克跟了我四年" in _asks(tables, auto, table_id, hero, "我再问贝尔纳：你刚才说霍克跟了你几年？", model).log[-1].text


def test_a_short_question_about_somebody_is_known_again() -> None:
    names = ["秦老板", "张嫂", "伙计"]
    assert same_matter("我再问秦老板：你刚才说伙计跟了你几年？", "我问秦老板：伙计跟了你几年了？", names) and same_matter("我问张嫂：伙计到底跟了他几年？", "我问秦老板：伙计跟了你几年了？", names)
    assert not same_matter("我问秦老板：伙计昨晚在哪儿？", "我问秦老板：伙计昨晚喝酒了吗？", names) and not same_matter("我问秦老板：张嫂跟了你几年？", "我问秦老板：伙计跟了你几年了？", names)


def test_only_what_he_said_himself_is_said_again() -> None:
    before = [("秦老板", "秦老板说：「八年了。」"), ("张嫂", "张嫂说：「这个我不知道。」")]
    assert as_he_told_it(before, "秦老板", ["秦老板说：“八年了。”"]) == "秦老板说：“还是那句话：八年了。”"
    assert as_he_told_it(before, "张嫂", []) == "" == as_he_told_it(before, "", []) == as_he_told_it([], "秦老板", [])


@pytest.mark.parametrize(("line", "found"), [
    ("张嫂说：「信都是礼拜三到的，没有寄信人。」", True), ("张嫂说：「信都是礼拜一到的，没有寄信人。」", False), ("后院有三只鸡。", False), ("张嫂说：「谁知道信是谁寄的。」", False)])
def test_another_day_for_the_same_letters_is_noticed(line: str, found: bool) -> None:
    assert bool(another_figure("秦老板说：“礼拜一到，当场就分。”", "我问秦老板：信都是礼拜几到的？", ["煤在后院。", line])) is found


def test_nobody_has_been_with_himself_for_three_years() -> None:
    assert in_his_own_words("秦老板说：“三年了。我就跟着秦老板，哪儿也没去。”", "秦老板", _PEOPLE) == ""
    assert in_his_own_words("张嫂说：“三年了。我就跟着秦老板，哪儿也没去。”", "张嫂", _PEOPLE) and in_his_own_words("秦老板说：“我就是秦老板，你找我？”", "秦老板", _PEOPLE)


def test_last_year_is_not_three_years_ago() -> None:
    line = "张嫂说：「老太太是去年冬天去世的。」"
    assert another_figure("秦老板说：“老太太三年前去世的，葬礼办过了。”", "我问秦老板：老太太是什么时候去世的？", [line]) == line
    assert another_figure("秦老板说：“老太太一年前去世的。”", "我问秦老板：老太太是什么时候去世的？", [line]) == "" == another_figure("秦老板说：“我在这儿三年了。”", "我问秦老板：老太太来过几年？", [line])


def test_a_checker_that_sees_nothing_is_asked_about_the_two_numbers() -> None:
    asked: list[str] = []

    def ask(key: str, context: dict[str, Any], schema: dict[str, Any], shape: Any) -> Any:
        asked.append(key)
        return Steady(clash=NOTHING) if key == "steady" else SideBySide(about="信哪天到", before_says="礼拜三", now_says="礼拜一", verdict="只能有一个是真的")
    line = "张嫂说：「信都是礼拜三到的，没有寄信人。」"
    assert clash(ask, "秦老板说：「礼拜一到，当场就分。」", "我问秦老板：信都是礼拜几到的？", ["煤在后院。", line]) == line and asked == ["steady", "steady_pair"]
    assert clash(ask, "秦老板说：「信是邮差送来的，走前门。」", "我问秦老板：信是谁送来的？", [line]) == "" and asked[2:] == ["steady"]


@pytest.mark.parametrize(("text", "mate"), [
    ("我问周叙：钥匙是谁借的？", "周叙"), ("我对着残页问周叙，问签名和钥匙：“谁借的？”", "周叙"), ("我叫周叙把灯递过来。", "周叙"), ("我对周叙说：“你先走。”", "周叙"), ("我跟周叙说一声，先去后院。", "周叙"),
    ("我跟着周叙去大堂。", ""), ("我把周叙的灯举起来。", ""), ("我问周叙的舅舅：钥匙呢？", ""), ("我问秦老板：钥匙呢？", ""), ("我问林舟：钥匙呢？", "")])
def test_who_asks_another_player_has_not_asked_the_keeper(text: str, mate: str) -> None:
    assert mate_asked(text, ["林舟", "江宁", "周叙"], "林舟") == mate


@pytest.mark.parametrize(("told", "left"), [
    ("林舟问周叙钥匙的事，周叙没接话，只把听诊器塞进外套口袋。", ""), ("周叙摇摇头，没说话。", ""), ("林舟翻着残页，签名眼熟。周叙摇摇头。", "林舟翻着残页，签名眼熟。"),
    ("林舟念出签名，跟周叙的字不一样。", "林舟念出签名，跟周叙的字不一样。"), ("", "")])
def test_nobody_shrugs_for_another_player(told: str, left: str) -> None:
    assert left_to_him(told, "周叙") == left


def test_two_who_ask_the_same_player_hear_it_once() -> None:
    assert words.together([UP_TO_HIM.format("周叙")] * 2, ["林舟", "江宁", "周叙"]) == ["周叙听见了。怎么回答，由周叙自己说。"]


def test_what_the_others_want_to_know_waits_until_he_speaks() -> None:
    players = ["林舟", "江宁", "周叙"]
    said = [("林舟", "我问周叙：灯呢？"), ("周叙", "我举起灯。"), ("江宁", "我问周叙：钥匙呢？"), ("林舟", "我看看墙角。"), ("江宁", "我问周叙：钥匙呢？")]
    assert asked_by_mates(said, "周叙", players) == ["江宁：我问周叙：钥匙呢？"] and asked_by_mates(said, "江宁", players) == []


def test_a_question_to_another_player_is_answered_by_that_player(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "whispering_guesthouse", 2)

    def says(key: str, context: dict[str, Any]) -> str:
        if key in {"does", "says"}:
            return "我看看墙上的钥匙板。" if key == "does" else "在我口袋里呢。" if context["you_play"][0].get("asked_you") else ""
        asks = any("问江宁" in one["does"] for one in context.get("actions", []))
        return "" if key == "after" else "林舟靠着柜台。" if key == "林舟" and not asks else "林舟问江宁钥匙的事，江宁摇摇头，没有说话。" if key == "林舟" else "江宁数了数，钥匙板上少了一把。"
    table, model = _seat(app, session_id, names=("江宁",)), StandIn(2, says=says, picks=lambda key, choices: "不用掷" if key == "roll" else "")
    llm = LocalLLMService(model, enabled=True)
    _wait_for_people(table, session_id, llm)
    now = _say(app, table, session_id, llm, "我问江宁：账房的钥匙在谁手里？")
    told = "".join(event.text for event in now.timeline[-6:])
    assert "江宁听见了。怎么回答，由江宁自己说。" in told and "摇摇头" not in told
    now = _say(app, table, session_id, llm, "我靠在柜台上等着。")
    assert "在我口袋里呢" in "".join(event.text for event in now.timeline)


def test_the_same_goes_for_two_at_the_inn(tables) -> None:  # noqa: F811
    auto, table_id = _open(tables, 0, 2, people=[0])
    one, other = tables.table(table_id).heroes

    def says(key: str, context: dict[str, Any]) -> str:
        if key in {"does", "says"}:
            return "我守着门口。" if key == "does" else "在我包里呢。" if context["you_play"][0].get("asked_you") else ""
        asks = any(other.name in each["does"] for each in context.get("actions", []))
        return "" if key == "after" else f"{one.name}坐下了。" if key == one.name and not asks else f"{other.name}耸耸肩，没有回答。" if key == one.name else f"{other.name}守在门口，外面没有动静。"
    model = StandIn(2, says=says, picks=lambda key, choices: {"finds": "", "roll": "不用掷", "goes_to": "", "clash": NOTHING, "fight": "否", "ending": "", "gives": "", "rest": "不休息"}.get(key, choices[-1]))
    _asks(tables, auto, table_id, one.hero_id, f"我问{other.name}：绳子在谁那儿？", model)
    now = _asks(tables, auto, table_id, one.hero_id, "我坐下来歇口气。", model)
    log = "".join(each.text for each in now.log)
    assert f"{other.name}听见了。怎么回答，由{other.name}自己说。" in log and "耸耸肩" not in log and "在我包里呢" in log


def test_as_i_said_is_for_somebody_who_has_said_it() -> None:
    line = "秦老板说：「钥匙挂在柜台后头。」"
    assert insists(line, "秦老板", "我问秦老板：钥匙在哪儿？") == "秦老板说：“钥匙挂在柜台后头。”"
    assert insists(line, "秦老板", "我问秦老板：钥匙在哪儿？", ["秦老板说：“钥匙挂在柜台后头。”"]) == "秦老板说：“还是那句话：钥匙挂在柜台后头。”"


def test_a_clue_is_never_held_against_the_record() -> None:
    clue = "秦老板的袖口沾着新鲜的煤灰，他昨夜去过后院。"
    assert besides_the_clue("秦老板说：“箱子在楼梯上。”他的袖口沾着新鲜的煤灰。", clue) == "秦老板说：“箱子在楼梯上。”"
    assert besides_the_clue("秦老板说：“我昨夜去过后院。”", clue) == ""


@pytest.mark.parametrize(("text", "said", "told"), [
    ("我去仓库找第七个信箱：“信箱在那边，我去看看。”", [], "要不要一起去后院仓库？"), ("我跟着去仓库。", ["我去后院仓库看看。"], "我跟着去仓库。"), ("我问老邢头：去仓库要钥匙吗？", [], "我问老邢头：去仓库要钥匙吗？"),
    ("我翻翻柜台后头的单子。", [], "我翻翻柜台后头的单子。"), ("我翻完单子。这里弄完，要不要一起去后院仓库？", [], "我翻完单子。这里弄完，要不要一起去后院仓库？")])
def test_an_ai_player_does_not_walk_off_alone(text: str, said: list[str], told: str) -> None:
    assert words.as_a_proposal(text, ["后院仓库", "江边码头"], said) == told


def test_half_a_speech_is_closed_before_the_other_half() -> None:
    assert words.whole("秦老板说：「来了十二个人。他压低声音：「都还没走。」") == "秦老板说：“来了十二个人。”他压低声音：“都还没走。”"


def test_how_long_somebody_has_been_here_is_no_secret(app) -> None:  # noqa: F811
    """No module says it, and “I cannot tell” is a strange answer. What they said about the coal does not help either."""
    say, model, _, _ = _keeper(app, ["秦老板说：“开了十一年了，头三年光修屋顶。”"])
    assert "十一年" in say("我问秦老板：你开这家店几年了？").timeline[-1].text
    shown = next(one for _, context in model.asked for one in context.get("people_here", []) if one["name"] == "秦老板")
    assert "具体的数" in shown["everyday"] and "by_the_way" not in shown and "can_say" not in shown


def test_what_he_hides_does_not_show_when_he_is_asked_for_his_age(tables) -> None:  # noqa: F811
    _, table_id, _ = _inn(tables)
    table = tables.table(table_id)
    check = next(one for one in table.scene.checks if dnd_words.by_talking(table, one, "贝尔纳"))
    assert dnd_words.by_talking(table, check, "贝尔纳", "我问贝尔纳：你的石头到底是哪来的？") and not dnd_words.by_talking(table, check, "贝尔纳", "我问贝尔纳：你跑买卖几年了？")


def test_nobody_finds_a_drawer_by_asking_how_old_somebody_is(app) -> None:  # noqa: F811
    table, session_id, model, llm = _alone(app, says=lambda key, context: "" if key == "after" else "秦老板说：“四十三了，显老吧。”")
    plain, given = model.picks, []

    def picks(key: str, choices: list[str]) -> str | None:
        return (given.append(choices[-1]) or choices[-1]) if key == "finds" and len(choices) > 1 else plain(key, choices)
    model.picks = picks
    found = len(auto_table.unseen(_saved(app, session_id)))
    for _ in range(4):
        told = _say(app, table, session_id, llm, "我问秦老板：你多大年纪了？")
    assert given and len(auto_table.unseen(told)) == found, "not even after a long while in which nothing was found"


def test_bluffing_alone_leaves_nothing_to_tell(app) -> None:  # noqa: F811
    say, _, _, _ = _keeper(app, [""])
    assert say("我掏出保险柜的钥匙，把它打开。").timeline[-1].text.startswith("林舟，")


def test_the_inn_stays_as_it_was_told(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    lines = iter(["伊芙琳说：“昨晚我数过三遍，都是十三个。”", "伊芙琳说：“他今早才进的门，连行李都没有。”", "伊芙琳说：“他今早才进的门，连行李都没有。”", "伊芙琳说：“他天黑前来的，付的现钱。”", "伊芙琳说：“他天黑前来的，付的现钱。”"])
    chosen = {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}

    def picks(key: str, choices: list[str]) -> str | None:
        if key != "clash":
            return choices[-1] if key == "verdict" else chosen.get(key)
        context = model.asked[-1][1]
        return next((at for at, line in context["stands"].items() if "数过三遍" in line), NOTHING) if "今早" in context["new"] else NOTHING
    model = StandIn(2, says=lambda key, context: "" if key == "after" else _SIDES.get(key) if key in _SIDES else next(lines), picks=picks)
    assert "都是十三个" in _asks(tables, auto, table_id, hero, "我问伊芙琳：昨晚数人头，数到几个？", model).log[-1].text
    told = _asks(tables, auto, table_id, hero, "我问伊芙琳：裹大衣的客人是什么时候来的？", model).log[-1].text
    assert "今早才进" not in told and told.startswith("伊芙琳") and "数过三遍" in _reminders(model)


def test_one_of_two_gets_a_second_answer(tables) -> None:  # noqa: F811
    """Both ask something, and only what one of them hears does not fit."""
    auto, table_id = _open(tables, next(at for at, one in enumerate(built_in()) if one.title == "第十三位客人"), 2, people=[0, 1])
    first, second = tables.table(table_id).heroes
    told, tries = {first.name: ["伊芙琳说：“他今早才进的门，连行李都没有。”", "伊芙琳说：“他天黑前来的，付的现钱。”"], second.name: ["贝尔纳说：“箱子就在我脚边，锁着的。”"] * 2}, Counter()

    def says(key: str, context: dict[str, Any]) -> str | None:
        if key not in told:
            return "" if key == "after" else _SIDES.get(key)
        tries[key] += 1
        return told[key][min(tries[key], 2) - 1]
    chosen = {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}
    model = StandIn(2, says=says, picks=lambda key, choices: chosen.get(key) if key not in {"clash", "verdict"} else choices[-1] if key == "verdict" else choices[1] if "今早" in model.asked[-1][1]["new"] else NOTHING)
    for hero, text in ((first, "我问伊芙琳：裹大衣的客人是什么时候来的？"), (second, "我问贝尔纳：你的箱子昨晚放在哪儿？")):
        tables.change(table_id, lambda play, hero=hero, text=text: play.declare(hero.hero_id, text), label="说话")
    for _ in range(6):
        auto.advance(table_id, LocalLLMService(model, enabled=True))
    heard = tables.table(table_id).log[-1].text
    assert "天黑前来的" in heard and "锁着的" in heard and "今早" not in heard


def test_at_the_inn_the_merchant_lets_her_finish(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    model = StandIn(2, says=lambda key, context: "贝尔纳又喊：“快把门锁上！”" if key == "after" else "伊芙琳说：“雪停了就放你们走。”贝尔纳嚷道：“谁也不许走！”",
                    picks=lambda key, choices: NOTHING if key == "clash" else {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}.get(key))
    assert _asks(tables, auto, table_id, hero, "我问伊芙琳：我们什么时候能走？", model).log[-1].text == "伊芙琳说：“雪停了就放你们走。”"


def test_the_record_is_only_what_these_players_have_heard(app) -> None:  # noqa: F811
    _, session_id, _, _ = _alone(app)
    session = _saved(app, session_id)
    assert words.stands(session, [], "地下储物间和旅店老板") and all(line in "".join(event.text for event in session.timeline).replace("“", "「").replace("”", "」") or "说：" in line
               for line in words.stands(session, [], "地下储物间和旅店老板"))


def test_two_people_may_give_the_same_answer(app) -> None:  # noqa: F811
    say, _, _, _ = _keeper(app, ["秦老板说：“楼上住着四位客人，都是来看海的。”", "灯泡嗡嗡响了两声，没灭。", "秦老板说：“楼上住着四位客人，都是来看海的。”"])
    assert "四位客人" in say("我问秦老板：楼上住着几位客人？").timeline[-1].text
    say("我看看头顶的灯泡。")
    assert "四位客人" in say("我再问秦老板：楼上住着几位客人？").timeline[-1].text


def test_even_a_dog_may_be_asked() -> None:
    assert somebody("狗", "").called == ("狗",) and in_his_own_words("狗叫了两声。门房说：“走开。”", "狗", [somebody("狗", ""), somebody("门房", "")]) == "狗叫了两声。"
    assert addressed("我跟秦老板搭话：“生意好吗？”") == "秦老板"


def test_two_questions_for_one_man() -> None:
    both = offers_to_all([("老秦", {"everyday": "照他的身份编"}), ("张嫂", {"by_the_way": "天冷。"}), ("老秦", {"can_say": ["煤是夜里送的。"]}), ("张嫂", {"can_say": ["我没出门。"]})])
    assert both == {"老秦": {"everyday": "照他的身份编", "can_say": ["煤是夜里送的。"]}, "张嫂": {"can_say": ["我没出门。"]}}


def test_everybody_hears_it_once() -> None:
    assert not_twice("后院通道尽头只有死路，科克的办公室不在此处。灯灭了。", ["通道尽头是堵砖墙，科克的办公室不在这里。"]) == "灯灭了。"
    assert not_twice("楼上有人喊了一声。", ["通道尽头是堵砖墙。"]) == "楼上有人喊了一声。"


def test_which_answers_belong_to_the_same_question() -> None:
    log = [("a", "我问千鹤：饭店里住着几位客人？", True), ("b", "千鹤说：“三位。”", False), ("c", "我问千鹤：你弟弟哪天不见的？", True), ("d", "千鹤说：“上周三。”", False),
           ("e", "风停了。", False), ("f", "我看看窗外。", True), ("g", "窗外全是雾。", False)]
    assert answers_to("我问克兰：饭店里现在住着几位客人？", log, ["千鹤", "克兰"]) == {"b"}
    assert answers_to("我再问千鹤：你弟弟到底哪天不见的？", log, ["千鹤"]) == {"d", "e"}
    assert answers_to("我问克兰：你睡得好吗？", log, ["千鹤", "克兰"]) == set()


def test_only_the_secret_half_of_an_answer_is_left_out() -> None:
    def tells(part: str) -> bool:
        return "民俗" in part
    told = "他答：“我上个月刚到的。住了快一个月，一直在研究民俗。”"
    assert words.spoken_without(told, tells) == "他答：“我上个月刚到的。”"
    for kept in ("他答：“我在研究民俗。”", "他翻着民俗书说：“我上个月刚到的。”", "他答：“我上个月刚到的。”", "墙上贴着民俗画。"):
        assert words.spoken_without(kept, tells) == kept  # The whole sentence goes, or nothing has to.
