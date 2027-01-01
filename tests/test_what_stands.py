"""Whoever is asked answers for himself, and nobody tells the opposite of what was told two rounds ago."""
from __future__ import annotations

from typing import Any

import pytest

from coc_runner.application import auto_table_words as words
from coc_runner.application.what_stands import (
    NOTHING, bearing_on, in_his_own_words, somebody, speeches, statements, steady_context, without_bystanders, worth_checking,
)
from tests.test_auto_table import _alone, _dice_say, _rolls, _saved, _say, app  # noqa: F401
from tests.test_dnd_auto import StandIn, _asks, _inn, tables  # noqa: F401

_PEOPLE = [somebody("秦老板", "旅店老板，五十来岁"), somebody("张嫂", "厨娘"), somebody("罗伯特·哈德", "看守灯塔的人，左撇子"), somebody("第七位房客", "灰雨衣，草帽，从不抬头。\n其实是失踪的船长。")]


@pytest.mark.parametrize(("text", "who"), [
    ("秦老板把账本一合：“钥匙在我这儿。”", "秦老板"), ("林舟问起账本，秦老板压低声音打断道：“别提这个。”", "秦老板"), ("林舟看着张嫂，她把围裙一解，低声说：“我不干了。”", "张嫂"),
    ("秦老板的账本摊在桌上。张嫂瞥了一眼，小声说：“少了一页。”", "张嫂"), ("老板擦着柜台说：“客满了。”", "秦老板"), ("罗伯特摆摆手：“灯早就灭了。”", "罗伯特·哈德"),
    ("门口的店员头也不抬：“没见过。”", "店员"), ("“我从北边来。”穿灰雨衣的房客回答。", "第七位房客"), ("林舟压低声音：“谁在那儿？”", "林舟"), ("墙上写着几个字：“勿入”。", "")])
def test_it_is_clear_who_speaks(text: str, who: str) -> None:
    assert [one.who for one in speeches(text, _PEOPLE, ["林舟"]) if one.words] == [who]


def test_he_goes_on_speaking() -> None:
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


_TOLD = ["林舟推开门。", "秦老板说：“昨晚我数过，住店的一共七个人。”雨还在下。", "张嫂擦着锅：“腌鱼放在后院的缸里。”", "墙角坐着一个穿灰雨衣的房客，面前的汤一口没动。", "从“码头”来到“雾港旅店”。大堂的钟停在两点十分。"]


def test_what_has_been_said_about_it_is_at_hand() -> None:
    said = statements(_TOLD, _PEOPLE, ["林舟"])
    assert ("秦老板", "秦老板说：「昨晚我数过，住店的一共七个人。」") in said and not any("来到" in line or "林舟" in line for _, line in said)
    assert bearing_on("我问张嫂：穿灰雨衣的房客是什么时候来的？", said, who="张嫂", cast=_PEOPLE)[-1].startswith("墙角坐着一个穿灰雨衣的房客")
    assert "昨晚我数过" in "".join(bearing_on("我问秦老板：后门锁了没有？", said, who="秦老板", cast=_PEOPLE)), "he is shown his own last words, whatever he is asked"
    assert bearing_on("我抬头看看房梁。", said) == []


def test_only_what_claims_something_is_held_against_the_record() -> None:
    assert worth_checking("秦老板说：“他今早才进的门。”") and worth_checking("后院的缸里没有鱼。") and not worth_checking("林舟推开窗，把伞收好。")
    context, schema = steady_context("张嫂说：“他走了。”", "我问张嫂。", ["墙角坐着一个房客。"], ["张嫂", "第七位房客"])
    assert context["stands"] == {"1": "现在就在这里的人：张嫂、第七位房客。", "2": "墙角坐着一个房客。"} and schema["properties"]["clash"]["enum"] == [NOTHING, "1", "2"]


# --- at the table ------------------------------------------------------------------------------------------------------

def _keeper(app, tells: list[str], clash: Any = NOTHING, **answers: Any):  # noqa: F811
    """A Keeper that says these lines one after the other, and finds fault with what the test says is wrong."""
    lines, now = list(tells), {"text": ""}

    def says(key: str, context: dict[str, Any]) -> str:
        return "" if key == "after" or not lines else lines.pop(0) if len(lines) > 1 else lines[0]
    table, session_id, model, llm = _alone(app, says=says, **answers)
    plain = model.picks

    def picks(key: str, choices: list[str]) -> str | None:
        return (clash(model.asked[-1][1]) if callable(clash) else clash) if key == "clash" else plain(key, choices)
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

    def clash(context: dict[str, Any]) -> str:
        return next((at for at, line in context["stands"].items() if "锁了三年" in line), NOTHING) if "从来不锁" in context["new"] else NOTHING
    say, model, _, _ = _keeper(app, [first, wrong, wrong, right], clash)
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


def test_bluffing_alone_leaves_nothing_to_tell(app) -> None:  # noqa: F811
    say, _, _, _ = _keeper(app, [""])
    assert say("我掏出保险柜的钥匙，把它打开。").timeline[-1].text.startswith("林舟，")


def test_the_inn_stays_as_it_was_told(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    lines = iter(["伊芙琳说：“昨晚我数过三遍，都是十三个。”", "伊芙琳说：“他今早才进的门，连行李都没有。”", "伊芙琳说：“他今早才进的门，连行李都没有。”", "伊芙琳说：“他天黑前来的，付的现钱。”", "伊芙琳说：“他天黑前来的，付的现钱。”"])
    chosen = {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}

    def picks(key: str, choices: list[str]) -> str | None:
        if key != "clash":
            return chosen.get(key)
        context = model.asked[-1][1]
        return next((at for at, line in context["stands"].items() if "数过三遍" in line), NOTHING) if "今早" in context["new"] else NOTHING
    model = StandIn(2, says=lambda key, context: "" if key == "after" else next(lines), picks=picks)
    assert "都是十三个" in _asks(tables, auto, table_id, hero, "我问伊芙琳：昨晚数人头，数到几个？", model).log[-1].text
    told = _asks(tables, auto, table_id, hero, "我问伊芙琳：裹大衣的客人是什么时候来的？", model).log[-1].text
    assert "今早才进" not in told and told.startswith("伊芙琳") and "数过三遍" in _reminders(model)


def test_at_the_inn_the_merchant_lets_her_finish(tables) -> None:  # noqa: F811
    auto, table_id, hero = _inn(tables)
    model = StandIn(2, says=lambda key, context: "贝尔纳又喊：“快把门锁上！”" if key == "after" else "伊芙琳说：“雪停了就放你们走。”贝尔纳嚷道：“谁也不许走！”",
                    picks=lambda key, choices: NOTHING if key == "clash" else {"finds": "", "roll": "不用掷", "goes_to": "", "fight": "否", "gives": "", "rest": "不休息", "ending": ""}.get(key))
    assert _asks(tables, auto, table_id, hero, "我问伊芙琳：我们什么时候能走？", model).log[-1].text == "伊芙琳说：“雪停了就放你们走。”"


def test_the_record_is_only_what_these_players_have_heard(app) -> None:  # noqa: F811
    _, session_id, _, _ = _alone(app)
    session = _saved(app, session_id)
    assert all(line in "".join(event.text for event in session.timeline).replace("“", "「").replace("”", "」") or "说：" in line
               for line in words.stands(session, [], "地下储物间和旅店老板"))
