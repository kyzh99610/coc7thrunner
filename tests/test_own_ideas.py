"""AI players with ideas of their own, and a Keeper who tells what there is to see. Everything here went wrong at a real table first."""
from __future__ import annotations

import pytest

from coc_runner.application import auto_table_words as words, dnd_auto_words
from coc_runner.application.own_ideas import (
    DONE_BEFORE, NOT_CLEAR, asks_the_same, far_away, own_part, question_in, things_in, why_not,
)
from coc_runner.application.straight_answers import keeps_it_back, pictures, without_old_pictures
from coc_runner.application.what_stands import in_his_own_words, somebody
from coc_runner.domain import auto_table
from coc_runner.domain.models import ActorType, VisibilityScope
from coc_runner.domain.table_claims import unfounded
from tests.test_auto_table import _open_table, _play, _saved, _seat, StandIn, app  # noqa: F401
from tests.test_dnd_auto import _open, _play as _play_dnd, tables  # noqa: F401

PLACES = ("码头仓库", "值班小屋", "灯塔")


@pytest.mark.parametrize(("text", "asked"), [
    ("我举起灯：“这盏灯是谁点的？”", "这盏灯是谁点的？"), ("我问老何昨晚谁来过仓库。", "老何昨晚谁来过仓库"), ("我翻开登记簿。", "")])
def test_a_question_is_heard_with_and_without_quotation_marks(text: str, asked: str) -> None:
    assert question_in(text).startswith(asked) and bool(question_in(text)) is bool(asked)


def test_three_players_do_not_ask_one_question() -> None:
    first = "我拦住老何：“昨晚谁动过这条船？”"
    assert asks_the_same("我也凑过去问老何，昨晚谁动过这条船", [first])
    assert not asks_the_same("我问老何今天几点收工。", [first]) and not asks_the_same("我看看船底。", [first])
    # The deed is his own, only the question is not: then he does it without a word.
    assert own_part("我蹲下去摸船底的新漆：“昨晚谁动过这条船？”", [first]) == "我蹲下去摸船底的新漆。"
    assert own_part("我蹲下去摸船底的新漆：“这漆是哪天刷的？”", [first]).endswith("”")


@pytest.mark.parametrize(("text", "place"), [
    ("我翻码头仓库的货单。", "码头仓库"), ("我去码头仓库翻货单。", ""), ("我问老何码头仓库几点锁门。", ""), ("我说：“码头仓库的货单呢？”", ""), ("我擦亮值班小屋的窗子。", "")])
def test_nobody_leafs_through_papers_in_another_house(text: str, place: str) -> None:
    assert far_away(text, "值班小屋", PLACES) == place


def test_what_stands_about_in_a_room_can_be_walked_up_to() -> None:
    assert things_in("墙角停着一辆黄色推车，桌上摊着三张货单，两个人坐在门口。") == ["黄色推车", "货单"] or "两个人" not in things_in("两个人坐在门口。")
    assert all(2 <= len(thing) <= 6 for thing in things_in("柜台上放着一只上了锁的旧铁皮箱子和一盏灯。"))


def test_whoever_had_no_idea_of_his_own_is_told_why() -> None:
    def verdict(text: str, **more) -> str:
        return why_not(text, me="江宁", taken=["我问老何：“昨晚谁动过这条船？”"], players=["林舟", "江宁"], here="值班小屋", places=PLACES, **more)
    assert verdict("") == NOT_CLEAR and verdict("我看看窗子。", again=True) == DONE_BEFORE
    assert "昨晚谁动过这条船" in verdict("我问老何昨晚谁动过这条船。") and "码头仓库" in verdict("我翻码头仓库的货单。")
    assert "林舟是你的队友" in verdict("我问林舟：“这条船是谁的？”") and not verdict("我问林舟：“你伤得重不重？”")
    assert "老何不在这里" in verdict("我问老何几点收工。", away="老何") and "手机" in verdict("我用手机照亮。", too_early="手机")
    assert not verdict("我把灯凑近窗子，看外面的脚印。")


def test_an_ai_player_thinks_twice_before_it_repeats_somebody(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "last_goodnight", 2)

    def says(key: str, context) -> str:
        if "you_play" not in context:
            return ""
        hint = context["you_play"][0].get("not_that", "")
        return {"does": "我把靠墙的椅子翻过来看底下。" if hint else "我问秦阿姨昨晚是谁签的字。"}.get(key, "")
    model = StandIn(1, says=says, picks=lambda key, choices: "" if "" in choices else None)
    _play(_seat(app, session_id, keeper=False), session_id, model, steps=1)
    said = [event.text for event in _saved(app, session_id).timeline if event.actor_type == ActorType.INVESTIGATOR]
    assert said == ["我问秦阿姨昨晚是谁签的字。", "我把靠墙的椅子翻过来看底下。"]
    first, second = [context for who, context in model.asked if who == "玩家"]
    assert len(first["you_play"]) == 2 and [one["name"] for one in second["you_play"]] == ["江宁"]
    assert "谁签的字" in second["you_play"][0]["not_that"] and any("秦阿姨" in line for line in second["teammates_now"])


def test_a_hero_thinks_twice_as_well(tables) -> None:  # noqa: F811
    auto, table_id = _open(tables, 0, 2, dm=False)

    def says(key: str, context) -> str:
        return ("我举高火把照照屋顶的横梁。" if context["you_play"][0].get("not_that") else "我敲敲门边那块松动的石板。") if key == "does" else ""
    _play_dnd(auto, table_id, StandIn(1, says=says), steps=1)
    deeds = [one.text for one in tables.table(table_id).log if one.kind == "deed"]
    assert deeds == ["我敲敲门边那块松动的石板。", "我举高火把照照屋顶的横梁。"]


@pytest.mark.parametrize(("does", "told", "hides"), [
    ("我看登记簿上写着谁的名字。", "登记簿上的名字记得清清楚楚。", True), ("我看登记簿上写着谁的名字。", "最后一行写着“贺兰”。", False),
    ("我量一量门缝有多宽。", "林舟量过了门缝。", True), ("我量一量门缝有多宽。", "门缝有两指宽。", False),
    ("我看登记簿上写着谁的名字。", "那一行被水泡过，认不出来。", False), ("我推开窗子。", "窗外在下雨。", False)])
def test_whoever_reads_or_measures_hears_what_it_says(does: str, told: str, hides: bool) -> None:
    assert keeps_it_back(does, told) is hides


def test_nobody_is_sent_to_himself() -> None:
    cast = [somebody("周磬", "播音员"), somebody("陶岚", "档案员")]
    assert not in_his_own_words("周磬说：“这事你得去问周磬。”", "周磬", cast, ["林舟"])
    assert in_his_own_words("周磬说：“这事你得去问陶岚。”", "周磬", cast, ["林舟"])


def test_two_who_ask_the_same_man_do_not_hear_one_sentence_twice() -> None:
    line = "沈师傅是烧锅炉的，下了班总要来洗一把。"
    said = words.said_once({"林舟": f"孟铁山说：“{line}”", "江宁": f"江宁盯着孟铁山。孟铁山说：“{line}”", "周叙": f"孟铁山又说：“{line}”", "沈宜": "门开了。"})
    assert said == {"林舟": f"孟铁山说：“{line}”", "江宁": "江宁盯着孟铁山。", "周叙": "周叙问到的也是这一句。", "沈宜": "门开了。"}


@pytest.mark.parametrize(("text", "settled"), [
    ("火停了，水也放了。我端起割枪，把老水箱的检修口割开，把人接出来。", "割开老水箱接他出来"), ("我给沈长庚补一张票，钱我来出。", "替沈长庚补一张票"),
    ("要不要割开老水箱，接他出来？", ""), ("我们商量一下怎么割开老水箱接他出来。", ""), ("我敲敲老水箱。", ""), ("别割开老水箱，接他出来太险。", "")])
def test_the_deed_an_ending_hangs_on_counts_when_it_is_done(text: str, settled: str) -> None:
    assert words.settles_it(text, ["割开老水箱接他出来", "替沈长庚补一张票"]) == settled


def test_a_cutting_torch_is_no_gun() -> None:
    assert unfounded("我戴上手套端起割枪，把铁门割开。", carries=["手电筒"], record=[]) is None
    assert unfounded("我端起焊枪。", carries=[], record=[]) is None and unfounded("我端起手枪。", carries=["割枪"], record=[])
    assert unfounded("我掏出枪指着他。", carries=["手电筒"], record=["割枪就放在铁架上。"])


def test_a_place_somebody_has_named_can_be_gone_to(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "sixty_second_slippers", 2)
    now = _saved(app, session_id)
    actor, here = now.participants[0].actor_id, now.current_scene.title
    way = next(scene for scene in auto_table.exits(now) if auto_table.is_open(now, scene) and scene.title not in now.scenario.hook and scene not in words.known_exits(now, actor))
    event = now.timeline[0]
    event.actor_type, event.visibility_scope, event.text = ActorType.KEEPER, VisibilityScope.PUBLIC, f"她指了指门外：“钥匙在{way.title}。”"
    assert way in words.known_exits(now, actor) and here not in {scene.title for scene in words.known_exits(now, actor)}
    event.visibility_scope, event.visible_to = VisibilityScope.INVESTIGATOR_PRIVATE, [now.participants[1].actor_id]
    assert way not in words.known_exits(now, actor)


def test_wishes_are_for_the_players_to_utter() -> None:
    assert words.without_wishes("门外下着雨。有人想去地窖看看。灯闪了一下。") == "门外下着雨。灯闪了一下。"


def test_what_lies_in_another_house_is_out_of_reach(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "last_empty_car", 1)
    now = _saved(app, session_id)
    far = next(scene.title for scene in now.scenario.scenes if scene.scene_id != now.current_scene.scene_id)
    assert far in words.out_of_reach(now, f"我翻{far}的抽屉。") and not words.out_of_reach(now, f"我去{far}翻抽屉。")
    assert not words.out_of_reach(now, f"我翻{far}的抽屉。", far)


def test_a_hero_without_ideas_looks_at_what_is_there(tables) -> None:  # noqa: F811
    _, table_id = _open(tables, 0, 2)
    table = tables.table(table_id)
    table.scene.read_aloud = "屋子中央立着一座石像，墙上挂着一面铜镜。"
    first = dnd_auto_words.spare_deed(table, table.heroes[0], [])
    assert "石像" in first and "石像" not in dnd_auto_words.spare_deed(table, table.heroes[1], [first])


def test_a_question_nobody_can_answer_is_given_up_after_a_while() -> None:
    earlier = ["我问方其昌：“这回送单谁签的？”", "我把单子递过去：“回送单是谁签的？”", "我看看单子。", "我拉住周磬问他，回送单谁签的？"]
    assert "回送单谁签的" in why_not("我凑过去：“这回送单谁签的？”", me="江宁", taken=[], players=["江宁"], earlier=earlier)
    assert not why_not("我凑过去：“这回送单谁签的？”", me="江宁", taken=[], players=["江宁"], earlier=earlier[:2])
    assert not why_not("我翻开抽屉。", me="江宁", taken=[], players=["江宁"], earlier=earlier)


def test_nobody_keeps_his_head_down_all_evening() -> None:
    told = ["裴冬生没抬头，说：“灯坏了。”", "他头也不抬：“明天来。”"]
    used = set().union(*map(pictures, told))
    assert without_old_pictures("裴冬生没抬头，说：“蓝绳穿过秤盘。”", used=used, names=["裴冬生"]) == "裴冬生说：“蓝绳穿过秤盘。”"
