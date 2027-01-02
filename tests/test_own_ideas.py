"""AI players with ideas of their own, and a Keeper who tells what there is to see. Everything here went wrong at a real table first."""
from __future__ import annotations

import pytest

from coc_runner.application import auto_table_words as words, dnd_auto_words
from coc_runner.application.own_ideas import (
    DONE_BEFORE, NOT_CLEAR, asks_the_same, far_away, own_part, question_in, same_prop, things_in, to_nobody, why_not, will_do, without_echo,
    worn_out_thing,
)
from coc_runner.application.straight_answers import beside_the_point, keeps_it_back, pictures, without_old_pictures
from coc_runner.application.what_stands import addressed, in_his_own_words, somebody
from coc_runner.domain import auto_table
from coc_runner.domain.going_by import goes_by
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


def test_the_same_question_in_other_words_is_still_the_same() -> None:
    assert asks_the_same("我盯着那根铁钉，问林细娘这钉子钉了多少年。", ["我伸手去摸那根铁钉：“这钉子看着像旧物，到底钉了几年？”"])
    assert asks_the_same("我问方其昌：“这张单子是谁签的？”", ["我问周磬：“这单子谁签的名？”"])
    assert not asks_the_same("我问方其昌：“昨晚谁来过？”", ["我问周磬：“这张单子什么时候签的？”"])


def test_a_round_later_everybody_has_heard_the_answer() -> None:
    lately = ["我指着破草鞋问周守潮：“这鞋里没水，谁穿这鞋？”"]
    assert "有人问过" in why_not("我蹲下看草鞋：“这鞋里没水，谁穿这鞋？”", me="林舟", taken=[], players=["林舟"], lately=lately)
    assert not why_not("我蹲下看草鞋：“鞋底怎么磨穿的？”", me="林舟", taken=[], players=["林舟"], lately=lately)


def test_a_nail_looked_at_three_times_has_nothing_more_to_say() -> None:
    summary = "灶间的墙上钉着一根铁钉，门边搁着一只翻过来的鱼篓。"
    earlier = ["我摸摸那根铁钉。", "我问这铁钉钉了几年。", "我照着铁钉看。", "我看鱼篓。"]
    assert worn_out_thing("我凑近看看铁钉。", earlier, things_in(summary)) == "铁钉"
    assert not worn_out_thing("我凑近看看鱼篓。", earlier, things_in(summary))


def test_the_stethoscope_is_put_away_after_two_rounds() -> None:
    mine = ["我拿听诊器贴住竹管。", "我问她怕不怕。", "我拿听诊器听那面锣。"]
    assert same_prop("我拿听诊器贴住老周的手腕。", mine) == "听诊器"
    assert not same_prop("我拿手电筒照照门外。", mine)


def test_nobody_repeats_what_he_has_just_been_told() -> None:
    heard = ["林细娘说：“这钉子插了十一年，和阿海一样。”"]
    assert without_echo("我说：“这钉子插了十一年，和阿海一样。”", heard) == ""
    assert without_echo("我蹲下来看那根钉子：“这钉子插了十一年，和阿海一样。”", heard) == "我蹲下来看那根钉子。"
    assert without_echo("我看看钉子：“挺结实的，没松过。”", heard) == "我看看钉子：“挺结实的，没松过。”"


def test_a_question_to_an_empty_quay_is_kept_to_oneself() -> None:
    assert to_nobody("我蹲下摸缆桩上的麻绳，看绳结：“这绳谁结的？”") == "我蹲下摸缆桩上的麻绳，看绳结。"
    assert to_nobody("我蹲下摸缆桩上的麻绳：“你们先别过来！”") == "我蹲下摸缆桩上的麻绳：“你们先别过来！”"


def test_a_nickname_belongs_to_the_one_person_it_can_mean(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "sixty_second_slippers", 1)
    now = _saved(app, session_id)
    npc = now.scenario.npcs[0]
    now.scenario.hook += f"大家都听老{npc.name[0]}的。"
    assert auto_table.known_as(now) == {f"老{npc.name[0]}": npc.name}
    assert words.by_their_names(now, f"我问老{npc.name[0]}：“锅炉谁管？”") == f"我问{npc.name}：“锅炉谁管？”"
    now.scenario.npcs[1].name = f"{npc.name[0]}小满"
    assert not auto_table.known_as(now)  # There are two of them now.


def test_a_lamp_held_to_the_stove_is_no_word_to_the_stove() -> None:
    assert addressed("我把手电照向灶膛，大声问林细娘：“这火怎么烧的？”") == "林细娘"
    assert addressed("我对林细娘说：“这火烧得急。”") == "林细娘"


def test_he_says_i_and_means_himself() -> None:
    told = words.told_by_keeper("老周说：十一年前我用这面锣喊住那一潮。我要是让水重新走，就得自己举锣。", "林舟")
    assert "林舟" not in told and told.count("我") == 2
    assert words.told_by_keeper("我推开门，看见一张桌子。", "林舟") == "林舟推开门，看见一张桌子。"


def test_what_has_been_settled_is_not_told_as_refused() -> None:
    title = "劝老周自己举锣喊旧刻数"
    assert words.undone("老周喉咙里哼了一声，没有举锣。", title) and not words.undone("老周举锣敲了三声，没有回头。", title)
    assert words.without_undoing("老周看着水。他没有举锣。", title) == "老周看着水。"


def test_nobody_counts_his_money_a_street_away(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "sixty_second_slippers", 1)
    now = _saved(app, session_id)
    runtimes, here = now.canonical_state.npc_runtime, now.current_scene.scene_id
    away = next(npc for npc in now.scenario.npcs if (one := runtimes.get(npc.npc_id)) and one.active_scene_id not in (None, here))
    told = f"门开着。{away.name}把账本翻得哗哗响。"
    assert words.only_who_is_here(now, told, allowed=[]) == "门开着。"
    assert words.only_who_is_here(now, told, allowed=[], comes=away.name) == told
    assert words.only_who_is_here(now, f"门开着。手里的合影被{away.name}看了两秒。", allowed=[]) == "门开着。"
    assert words.only_who_is_here(now, f"{away.name}不在这里。", allowed=[]) == f"{away.name}不在这里。"


def test_the_way_on_is_a_place_they_have_not_seen(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "sixty_second_slippers", 1)
    now = _saved(app, session_id)
    ways = auto_table.exits(now)
    seen, new = ways[0], ways[1]
    clue = next(lead.clue for lead in auto_table.unseen(now) if lead.clue.core_clue_flag)
    for scene in now.scenario.scenes:
        scene.linked_clue_ids = [clue.clue_id] if scene.scene_id in (seen.scene_id, new.scene_id) else []
    now.canonical_state.scene_runtime[seen.scene_id].entry_count = 1
    now.canonical_state.scene_runtime[new.scene_id].entry_count = 0
    assert auto_table.best_way_on(now).scene_id == new.scene_id


def test_a_clue_that_somebody_has_to_say_waits_for_him(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "sixty_second_slippers", 1)
    now = _saved(app, session_id)
    runtimes, here = now.canonical_state.npc_runtime, now.current_scene.scene_id
    away = next(npc for npc in now.scenario.npcs if (one := runtimes.get(npc.npc_id)) and one.active_scene_id not in (None, here))
    clue = now.scenario.clues[0].model_copy(update={"text": f"{away.name}把锣翻过来，说：“敲三声，水就走。”"})
    assert auto_table._speaker_away(now, clue)
    runtimes[away.npc_id].active_scene_id, runtimes[away.npc_id].present_in_scene = here, True
    assert not auto_table._speaker_away(now, clue)
    assert not auto_table._speaker_away(now, clue.model_copy(update={"text": f"{away.name}的名字写在第三行。"}))


def test_the_exact_hour_is_not_the_exact_hour_till_it_is_named() -> None:
    assert beside_the_point("我盯住老周：“刻数是几点几分？”", "周守潮说：“刻数我没忘过，差一刻都差不出来。”")
    assert not beside_the_point("我盯住老周：“刻数是几点几分？”", "周守潮说：“下午三点。”")


@pytest.mark.parametrize("text", ["我拍在门里的人脸上：“这单谁签的？”", "我抓起方其昌的笔，逼他写下签字人。", "我抓住她的胳膊往外拖。", "我一拳打在江宁脸上。"])
def test_nobody_is_told_to_keep_his_hands_to_himself(text: str) -> None:
    assert why_not(text, me="周叙", taken=[], players=["周叙", "江宁"]) == ""


def test_a_second_thought_that_is_merely_dull_beats_a_stock_phrase() -> None:
    dull = why_not("我凑近看看铁钉。", me="林舟", taken=[], players=["林舟"], worn="铁钉")
    wrong = why_not("我凑近看看铁钉。", me="林舟", taken=[], players=["林舟"], elsewhere="老屋")
    assert will_do(dull) and not will_do(wrong)


@pytest.mark.parametrize(("text", "who"), [
    ("我走到裹大衣的客人面前，问他看见谁拿走了石头。", "裹大衣的客人"), ("我走到老周面前，问他能不能敲三声：“敲吧。”", "老周"), ("我走到门边，问他：“你听见没有？”", "")])
def test_whoever_he_walks_up_to_is_the_one_he_asks(text: str, who: str) -> None:
    assert addressed(text) == who


def test_whoever_is_talked_round_does_not_shake_his_head_in_the_same_breath() -> None:
    title = "劝老周自己举锣喊旧刻数"
    for line in ("老周闷声道：“我认得那刻数。但我不动。”", "老周把锣往怀里又紧了紧。", "老周死死护住锣，只字不答。"):
        assert words.undone(line, title) and not words.undone(line, "割开老水箱接他出来")
    assert not words.undone("老周站了很久，把锣翻过来，敲了三声。", title)


def test_what_somebody_holds_is_where_he_is() -> None:
    assert things_in("六十二岁上下的老头，手背晒得脱皮，一只手掌心死死攥着一面铜锣。") == ["铜锣"]
    assert things_in("最外头停着一辆黄色手摇车，墙上挂着一盏马灯。") == ["黄色手摇车", "马灯"]


def test_a_surname_two_people_share_means_neither_of_them() -> None:
    family = ["埃德温·韦布", "玛莎·韦布", "伊莱亚斯·科芬"]
    assert goes_by("埃德温·韦布", family) == ("埃德温·韦布", "埃德温") and goes_by("伊莱亚斯·科芬", family) == ("伊莱亚斯·科芬", "伊莱亚斯", "科芬")
    assert goes_by("埃德温·韦布") == ("埃德温·韦布", "埃德温", "韦布") and goes_by("韦布船长")[1] == "韦布" and goes_by("周守潮") == ("周守潮", "守潮")


def test_whoever_shares_the_surname_of_somebody_away_may_speak(app) -> None:
    _, session_id = _open_table(app, "last_empty_car", 2)
    now = _saved(app, session_id)
    here, away = auto_table_people(now)
    here.name, away.name = "玛莎·韦布", "埃德温·韦布"
    told = "韦布把门推开。玛莎说：“进来吧。”埃德温在一旁咳嗽。"
    assert words.only_who_is_here(now, told, allowed=[]) == "韦布把门推开。玛莎说：“进来吧。”"
    assert words.listener(now, "我问玛莎：“他人呢？”") == here.name and words.listener(now, "我问韦布：“他人呢？”") == here.name  # The one in the room.


def auto_table_people(now):
    """Somebody who stands here, and somebody who does not."""
    runtimes, scene = now.canonical_state.npc_runtime, now.current_scene.scene_id
    here = next(npc for npc in now.scenario.npcs if runtimes[npc.npc_id].active_scene_id == scene)
    runtimes[here.npc_id] = runtimes[here.npc_id].model_copy(update={"present_in_scene": True, "known_to_investigators": True})
    return here, next(npc for npc in now.scenario.npcs if runtimes[npc.npc_id].active_scene_id not in (None, scene))


def test_everybody_sees_what_it_looks_like_and_nobody_reads_the_conditions(app) -> None:
    _, session_id = _open_table(app, "last_empty_car", 2)
    now = _saved(app, session_id)
    beat = next(beat for beat in now.scenario.beats if beat.keeper_outcome and beat.title == "调度室确认注销回送")
    seen = words.how_it_goes(now, beat.title)
    assert seen.startswith("葛春生在副联上签了字") and "均不成立" not in seen and seen == words.seen_when_done(now, beat.title)
    beat.keeper_outcome.keeper_note = "只有口头承诺不成立。"
    assert words.seen_when_done(now, beat.title) == ""  # Nothing is marked for everybody's eyes, so nothing is read out word for word.


def test_what_all_three_bring_about_is_seen_once() -> None:
    sight = "笔从窗缝里推出来，纸上是小满自己的字，笔画朝左边倾。"
    told = words.seen_once({"林舟": f"林舟把笔推过去。{sight}", "江宁": f"江宁把笔递过去。{sight}", "周叙": sight, "沈宜": "沈宜守着门。"})
    assert told == {"林舟": f"林舟把笔推过去。{sight}", "江宁": "江宁把笔递过去。", "周叙": "周叙也搭了把手。", "沈宜": "沈宜守着门。"}
