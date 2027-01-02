"""Whoever is asked says something, and nobody hears about the wind every single round."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import coc_runner
from coc_runner.application import auto_table_words as words
from coc_runner.application.npc_voice import runs
from coc_runner.application.straight_answers import (
    LEAD, dodges, fitting, lately, no_shrugs, offer, pictures, plain_facts, said_before, spoken_of, straight, without_old_pictures,
)
from coc_runner.application.what_stands import in_his_own_words, somebody
from coc_runner.dnd.adventures import built_in
from coc_runner.domain.company import asked_along
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_examples import (
    build_blackout_clinic_scenario, build_fog_harbor_bells_scenario, build_midnight_archive_scenario, build_whispering_guesthouse_scenario,
)
from tests.test_auto_table import _alone, _dice_say, _rolls, _saved, _say, app  # noqa: F401

_COOK = ["锅炉房的钥匙挂在门后，谁都能拿。", "昨晚十点多，有辆没开灯的卡车停在后门。", "我只管做饭，账是管事的在记。"]


# --- what somebody has to say ----------------------------------------------------------------------------------------

def test_the_line_that_fits_the_question_comes_first_and_only_once() -> None:
    assert fitting(_COOK, "我问厨子：昨晚后门有什么动静？")[0] == _COOK[1]
    assert fitting(_COOK, "我问厨子：昨晚后门有什么动静？", told=["厨子擦擦手：“昨晚十点多吧，有辆没开灯的卡车停在后门。”"]) == [_COOK[0], _COOK[2]]


@pytest.mark.parametrize("text", [
    "老板娘眼神躲闪，不肯接话。", "老板娘沉默了一会儿，没有回答林舟的问题。", "老板娘叹了口气：“有些事还是不知道为好。”", "老板娘压低声音：“别问了……小心点。”", "老板娘避开他的目光，似乎不愿多谈。", "老板娘结结巴巴，答不出钥匙在哪儿。",
    "客人裹紧大衣，没有回应他的问题。", "老板娘左耳空空，神情冷淡。",
    "林舟盯着老板娘，问起钥匙的去处。"])
def test_averted_eyes_are_no_answer(text: str) -> None:
    assert dodges(text, _COOK)


@pytest.mark.parametrize("text", [
    "老板娘擦着杯子：“昨晚十点多，后门停过一辆没开灯的卡车。”", "老板娘眼神有些躲闪：“钥匙就挂在锅炉房门后头，谁都能拿。”", "老板娘说昨晚十点多有辆没开灯的卡车停在后门，别的她没留意。",
    "老板娘点点头，把钥匙推了过来。", "老板娘头也不抬：“十一岁。”", "老板娘摇头：“这个月没人来订过包间。”"])
def test_a_plain_word_is_an_answer_whatever_face_goes_with_it(text: str) -> None:
    assert not dodges(text, _COOK)


def test_what_the_module_says_for_them_answers_the_question_or_says_that_it_does_not() -> None:
    assert straight("厨子", [_COOK[1]], 0, asked="昨晚后门有什么动静？") == f"厨子想了想：“{_COOK[1]}”"
    assert straight("厨子", [_COOK[2]], 0, asked="你认识画像上的人吗？") == f"厨子想了想：“这个我答不上来。要说别的，{_COOK[2]}”"
    assert straight("厨子", [LEAD.format("码头")], 0, asked="画像上是谁？", warmer=True) == "厨子的口气松动了：“这我说不准，你们去码头看看，兴许有用。”"
    assert "不知道" in straight("厨子", [], 0) and "不想谈" in straight("厨子", _COOK, 0, refuses=True)


def test_a_daughter_has_the_name_the_story_gives_her() -> None:
    people = [("阿蛮", "老板娘的女儿，十一岁。\n想要：一只猫。"), ("阿九", "车夫，其实是老板娘的儿子。"), ("老板娘", "店主，话多。")]
    assert spoken_of("我问老板娘：你女儿叫什么？", people) == {"阿蛮": "老板娘的女儿"}
    assert straight("老板娘", ["汤还热着。"], 0, asked="你女儿叫什么？", knows={"阿蛮": "老板娘的女儿"}) == "老板娘想了想：“叫阿蛮。”"
    assert not dodges("老板娘说：“阿蛮。”", ["阿蛮"]) and dodges("老板娘说：“嗯。”", ["阿蛮"])
    assert spoken_of("我问老板娘：你有儿子吗？", people) == {} == spoken_of("我问老板娘：这雪下几天了？", people)


def test_a_line_that_answers_something_else_is_only_added() -> None:
    assert offer(_COOK, "昨晚你在哪里，锅炉房吗？", "厨子") == {"can_say": _COOK}
    assert offer(_COOK[2:], "昨晚有人来过吗？", "厨子") == {"by_the_way": _COOK[2]} and offer([], "昨晚有人来过吗？", "厨子") == {}


def test_thirteen_is_said_once() -> None:
    assert _clean("老板娘点着墙角：“十三。”楼上有扇门响了。", "“十三。”她说。") == "楼上有扇门响了。"
    assert _clean("“十三。”她说。楼上有扇门响了。", "“十三。”她说。") == "楼上有扇门响了。"
    assert _clean("老板娘点点头：“是的。”", "“是的。”她说。") == "老板娘点点头：“是的。”"


def test_following_somebody_is_not_asking_them_along() -> None:
    assert not asked_along("我再问白姑娘：你刚才说跟着贝尔纳唱了几年？", "贝尔纳") and not asked_along("我问护卫：你跟着贝尔纳多久了？", "贝尔纳") and asked_along("我们带着贝尔纳去厨房。", "贝尔纳")


def test_a_round_does_not_end_on_somebody_keeping_quiet() -> None:
    assert no_shrugs("老板娘语塞，没再提屋里冷的事。楼上有扇门响了一下。") == "楼上有扇门响了一下。"
    assert no_shrugs("老板娘别开脸，喊道：“着火了！”") == "老板娘别开脸，喊道：“着火了！”"


# --- the same picture again --------------------------------------------------------------------------------------------

def _clean(text: str, *told: str, does: str = "", keep: str = "") -> str:
    return without_old_pictures(text, used=lately(told), names=["老板娘", "林舟"], does=does, keep=keep, told=told)


def test_the_candles_flicker_once_and_then_they_have_flickered() -> None:
    first = "窗外风声渐紧，烛光摇曳，柜台后面挂着一排钥匙。"
    assert _clean(first) == first
    assert _clean("窗外风声更紧，烛火晃了晃，仿佛有人在叹气。抽屉里有半张车票。", first) == "抽屉里有半张车票。"
    assert _clean("老板娘神色慌张，老板娘把登记簿合上。", "老板娘脸色发白。") == "老板娘把登记簿合上。"
    assert _clean("老板娘神色慌张，把登记簿合上。", "老板娘脸色发白。") == "老板娘把登记簿合上。"
    assert _clean("窗外只有风声，没有发现别的脚印。", first) == "没有发现别的脚印。"


def test_what_the_players_are_looking_at_is_described_however_often_it_was() -> None:
    first = "窗外风声渐紧，雾气贴着玻璃。"
    assert "雾气" in _clean("雾气里有一盏灯在动。", first, does="我盯着窗外的雾看。")
    assert "留声机" in _clean("留声机里的歌停在第三句，唱片上有一道新的划痕。", "留声机放着老歌。", keep="唱片上有一道新的划痕，歌总是停在第三句。")


def test_eyes_that_wander_say_nothing_and_neither_does_the_sentence_told_before() -> None:
    assert _clean("老板娘眼神躲闪，把登记簿合上。") == "老板娘把登记簿合上。"
    assert _clean("老板娘放下抹布，眼神有些躲闪：“昨晚没人来过，后门是我锁的。”") == "老板娘放下抹布，说：“昨晚没人来过，后门是我锁的。”"
    assert "躲闪" in _clean("老板娘眼神躲闪，手攥着围裙。", does="我盯着她的眼神，看她是不是在撒谎。")
    told = "小姑娘扑进林舟怀里，塞给他一只旧手镯，哭着说爸爸答应过要来接她。"
    again = "小姑娘扑进林舟怀里，递给他一只冰凉的旧手镯，哭着说爸爸答应过来接她。桌下还有一只鞋。"
    assert _clean(again, told, does="我抱住小姑娘，接过手镯。") == "桌下还有一只鞋。"
    assert "旧手镯" in _clean(again, told, does="我让她再说一遍。")


def test_nobody_looks_at_himself() -> None:
    assert words.by_name("他不敢看林舟，手指在戒指上乱动。", "林舟", hears="商人") == "商人不敢看林舟，手指在戒指上乱动。" == words.by_name("林舟不敢看林舟，手指在戒指上乱动。", "林舟", hears="商人")
    assert words.by_name("他看向别处，不肯多言。", "林舟", hears="护卫") == "护卫看向别处，不肯多言。"


def test_a_model_is_not_shown_its_own_candles() -> None:
    assert plain_facts(["烛光摇曳。", "窗外风声渐紧，柜台后面挂着一排钥匙。"]) == ["柜台后面挂着一排钥匙。"]
    assert pictures("柜台后面挂着一排钥匙。") == set()
    assert said_before("昨晚没人来过，后门是我锁上的", ["昨晚没人来过，后门是我锁的。"]) and not said_before("昨晚没人来过", ["钥匙在门后，谁都能拿。"])


# --- at the table ------------------------------------------------------------------------------------------------------

def _first_page(app, **answers: Any):  # noqa: F811
    table, session_id, model, llm = _alone(app, **answers)
    return lambda text: _say(app, table, session_id, llm, text), model, lambda: _rolls(app, table, session_id, llm)


def test_a_civil_question_needs_no_dice_and_a_lie_does(app) -> None:  # noqa: F811
    say, _, _ = _first_page(app, roll="话术", says=lambda key, context: "" if key == "after" else "秦老板说：“账房平时锁着，钥匙在我这儿。”")
    told = say("我问秦老板：账房能进去看看吗？").timeline[-1].text
    assert "账房平时锁着" in told and "检定" not in told
    asked = [one.text for one in say("我骗秦老板，说我是税务局派来查账的。").timeline[-2:]]
    assert any("话术" in one for one in asked)


def test_somebody_who_only_dodges_is_asked_again_and_then_the_module_answers(app) -> None:  # noqa: F811
    say, model, _ = _first_page(app, says=lambda key, context: "" if key == "after" else "秦老板眼神躲闪，不肯接话。")
    now = say("我问秦老板：煤是什么时候送来的？")
    assert now.timeline[-1].text == "秦老板想了想：“煤是夜里送的，走后院，这几天雨大，送得比平时晚。”"
    people = {one["name"]: one for who, context in model.asked if who == "主持" for one in context.get("people_here", [])}
    assert "煤是夜里送的" in people["秦老板"]["can_say"][0]
    assert any("躲闪" in line for _, context in model.asked for line in context.get("reminders", []))
    again = say("我再问秦老板：煤是什么时候送来的？").timeline[-1].text
    assert again == "秦老板说：“还是那句话：煤是夜里送的，走后院，这几天雨大，送得比平时晚。”" == say("我还是问秦老板：煤是什么时候送来的？").timeline[-1].text


def test_a_good_roll_on_somebody_is_never_worth_nothing(app) -> None:  # noqa: F811
    _dice_say(app, lambda target: 2)
    say, _, roll = _first_page(app, roll="话术", says=lambda key, context: "" if key == "after" else "秦老板沉默不语。")
    say("我骗秦老板，说账房漏水了，让他带我进去查账。")
    told = roll().timeline[-1].text
    assert "秦老板的口气松动了：“" in told and "没有带出新的东西" not in told


def _only(session: SessionState, name: str) -> SessionState:
    npc = next(npc for npc in session.scenario.npcs if npc.name == name)
    session.canonical_state.npc_runtime[npc.npc_id].known_to_investigators = True
    return session


def test_people_without_a_name_are_asked_as_well_and_somebody_absent_is_not(app) -> None:  # noqa: F811
    _, session_id, _, _ = _alone(app)
    session = _only(_saved(app, session_id), "秦老板")
    assert words.asks_somebody(session, "我问大堂里的客人：昨晚听见什么没有？") == "大堂里的客人"
    assert words.asks_somebody(session, "我说服秦老板把账本拿给我看") == "秦老板"
    assert words.asks_somebody(session, "我抬头看看大堂的吊灯。") == ""
    assert words.only_asks(session, "我问秦老板：这几天客人多吗？") and not words.only_asks(session, "我问秦老板，看他的表情是不是在撒谎。")


def test_nobody_turns_back_on_the_way_there() -> None:
    text = "林舟推开门，走进雨里。林舟转念一想，决定先去码头，暂不去仓库。“别去仓库！”老板娘在身后喊。"
    assert words.on_the_way(text, "仓库") == "林舟推开门，走进雨里。“别去仓库！”老板娘在身后喊。"
    # The next thing they see is the shed, so it is the shed they walk to, whatever they had in mind before.
    assert words.on_the_way("三人朝码头走去。“去码头！”江宁喊。", "仓库", ["码头", "仓库"]) == "三人朝仓库走去。“去码头！”江宁喊。"


# --- what the built-in stories let people say ----------------------------------------------------------------------------

def _stories() -> list[tuple[str, dict[str, list[str]], list[str]]]:
    """Title, what people say, and what has to be found out or is for the Keeper alone."""
    made = []
    for build in (build_whispering_guesthouse_scenario, build_midnight_archive_scenario, build_blackout_clinic_scenario, build_fog_harbor_bells_scenario):
        story = build()
        made.append((story.title, {npc.name: npc.tells for npc in story.npcs}, [*(clue.text for clue in story.clues), *(note for npc in story.npcs for note in npc.keeper_notes),
                     *(note for scene in story.scenes for note in scene.keeper_notes)]))
    for path in sorted((Path(coc_runner.__file__).parent / "scenarios").glob("*.json")):
        draft = json.loads(path.read_text(encoding="utf-8"))
        made.append((draft["title"], {npc["name"]: npc.get("tells", "").split("\n") for npc in draft["npcs"]},
                     [draft["keeper_truth"], *(clue["text"] for clue in draft["clues"]), *(npc[part] for npc in draft["npcs"] for part in ("motive", "boundary") if npc.get(part))]))
    for story in built_in():
        if story.people:
            made.append((story.title, {one.name: one.tells for one in story.people}, [story.notes, *(check.passed for scene in story.scenes for check in scene.checks), *(one.about.split("瞒着")[-1].split("其实")[-1] for one in story.people if "瞒着" in one.about or "其实" in one.about)]))
    return made


@pytest.mark.parametrize("story", _stories(), ids=lambda story: story[0])
def test_everybody_in_our_own_stories_has_something_to_say_and_gives_nothing_away(story) -> None:
    title, people, kept = story
    hidden = runs(*kept, size=7)
    for name, lines in people.items():
        assert len([line for line in lines if line.strip()]) >= 2, (title, name)
        for line in lines:
            assert len(line) <= 60 and "“" not in line and not runs(line, size=7) & hidden, (title, name, line)


def test_the_modules_own_words_and_speeches_keep_their_he_and_i() -> None:
    """「他叫“普通人”，我没看清脸」 was torn at the inner marks, and the “I” in it became the one who had asked."""
    assert words.by_name(words.tidy("伊芙琳说：「那人登记名叫“普通人”，我根本没看清脸。」"), "小砂") == "伊芙琳说：“那人登记名叫普通人，我根本没看清脸。”"
    fails = "他坐得很直，直得有点奇怪。"
    assert words.by_name(fails, "小砂", keep=fails) == fails and words.by_name("他坐得很直，翻开书。", "小砂") == "小砂坐得很直，翻开书。"
    assert words.without_half_of_it("阿蛮让开了炉门，眼泪掉在炉灰里。她抬头看了小砂一眼。", "她说它在喊冷。她让开了炉门，眼泪掉在炉灰里。") == "她抬头看了小砂一眼。"


def test_nobody_sends_them_to_himself() -> None:
    luo = [somebody("罗平", "乘务员")]
    assert in_his_own_words("罗平侧过头：“侧梯锁在我这儿，北二站那边你问罗平去。”", "罗平", luo) == ""
