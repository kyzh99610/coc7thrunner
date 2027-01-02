"""Investigators who go for each other, secrets one of them keeps, and who is still alive at the end of it."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from coc_runner.application import auto_table_words as words
from coc_runner.application.auto_table import AutoTableService, Kind, next_step
from coc_runner.application.auto_table_words import Ruling
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.own_ideas import ONLY_GRABS, looks_for, why_not, will_do, without_staring
from coc_runner.application.what_stands import mate_asked, opens_his_mouth, turned_to
from coc_runner.application.who_has_it import beaten, kept
from coc_runner.domain import auto_table
from coc_runner.domain.belongings import burnt_with_it, ledger, only_grabs, out_of_reach_now, taken, undoes, wrests
from coc_runner.application.straight_answers import without_old_pictures
from coc_runner.domain.blows import Blow, Weapon, at_odds, damage_done, how_bad, in_hand, nurses, struck, wound
from coc_runner.domain.case_ties import CaseTieBrief
from coc_runner.domain.dice import D100Roll, OpposedCheckResolution, RollOutcome, evaluate_d100_roll, evaluate_opposed_rolls, roll_d100
from coc_runner.domain.going_by import with_names
from coc_runner.domain.marks import not_on_him
from coc_runner.domain.models import ActorType, ClueProgressState, SessionState, SessionStatus, ViewerRole, VisibilityScope
from coc_runner.domain.own_aims import stands_against
from coc_runner.domain.what_it_takes import brings_about
from tests.test_auto_table import StandIn, _open_table, _own_module, _play, _saved, _seat, app  # noqa: F401

MATES = ("林舟", "江宁", "周叙")


@pytest.mark.parametrize("text", [
    "我一拳打在江宁脸上。", "我捅江宁一刀。", "我割开江宁的喉咙。", "我朝江宁开枪。", "我把江宁推下井。", "我揪住江宁，一拳砸在鼻子上。", "我抄起铁栏杆，照着江宁的腿敲。", "我掐住江宁的脖子。",
    "我抄起酒瓶砸向江宁的头。", "我把刀捅进江宁肚子里。", "我给江宁一巴掌。", "我一脚把江宁踹下楼梯。", "我对着江宁的膝盖开了一枪。"])
def test_a_blow_is_a_blow(text: str) -> None:
    assert struck(text, "周叙", MATES) == "江宁"


@pytest.mark.parametrize("text", [
    "我替江宁挡下那一刀。", "我砸开江宁身后的门。", "我打电话给江宁。", "我打着手电照江宁的脸。", "我拿刀抵住江宁的喉咙，逼她把信交出来。", "我对江宁说：“再动我就打死你。”",
    "我帮江宁砍断绳子。", "我撞开门，让江宁先走。", "如果江宁再说话，我就揍他。", "我把江宁推进柜子里躲好。", "我割开绑着江宁的绳子。", "我叫江宁别动，一枪打碎窗户。"])
def test_what_is_only_said_or_meant_for_something_else_is_none(text: str) -> None:
    assert struck(text, "周叙", MATES) == ""


def test_stopping_the_blood_is_not_asking_after_it() -> None:
    assert nurses("我撕下衬衫给江宁包扎。", "周叙", MATES) == nurses("我按住江宁肚子上的伤口。", "周叙", MATES) == "江宁"
    assert not nurses("我问江宁伤口疼不疼。", "周叙", MATES) and not nurses("我见死不救，看着江宁。", "周叙", MATES)


def _rolled(total: int, target: int) -> D100Roll:
    return roll_d100(target).model_copy(update={"total": total, "outcome": evaluate_d100_roll(total, target)})


def test_whoever_dodges_just_as_well_is_missed_and_whoever_hits_back_just_as_well_is_hit() -> None:
    strong, weak = _rolled(30, 50), _rolled(25, 40)
    assert evaluate_opposed_rolls(strong, weak) == OpposedCheckResolution.ACTOR_WIN
    assert evaluate_opposed_rolls(strong, weak, even_goes_to="opponent") == OpposedCheckResolution.OPPONENT_WIN
    assert evaluate_opposed_rolls(weak, strong, even_goes_to="actor") == OpposedCheckResolution.ACTOR_WIN
    better = _rolled(5, 50)  # Evenness is about the grade, not about the chair one sits in.
    assert evaluate_opposed_rolls(better, weak, even_goes_to="opponent") == OpposedCheckResolution.ACTOR_WIN


def test_the_telling_has_to_agree_with_the_dice() -> None:
    hit = Blow(by="周叙", on="江宁", weapon=Weapon("刀", "1d4+db"), lands=True, damage=4, how_bad="受了伤，还站得住")
    miss = Blow(by="周叙", on="江宁", weapon=Weapon("刀", "1d4+db"), lands=False)
    assert not at_odds("刀尖划开江宁的袖子，血顺着手腕往下淌。", hit) and at_odds("江宁一侧身躲开了。", hit) and at_odds("刀扎在门框上。", hit)
    assert not at_odds("江宁一侧身躲开了。", miss) and at_odds("刀捅进江宁的肚子。", miss)
    assert [how_bad(3, before=10, most=11), how_bad(7, before=10, most=11), how_bad(9, before=9, most=11), how_bad(3, before=3, most=11), how_bad(2, before=0, most=11)] == [
        "受了伤，还站得住", "伤得很重，随时会倒下", "倒在地上，血止不住，眼看就要断气", "倒下去，不省人事", "当场断了气"]


def _dice(app: Any, total: int) -> None:
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **given: next(roll for seed in range(9999) if (roll := roll_d100(target, **{**given, "seed": seed})).total == total))


def _next(table: AutoTableService, app: Any, session_id: str) -> Kind:
    return next_step(_saved(app, session_id), table._rulings.get(session_id)).kind


def _round(table: AutoTableService, app: Any, session_id: str, llm: LocalLLMService, deeds: dict[str, str], *, hidden: bool = False) -> SessionState:
    """The AI players do what the test wants. Everything after that is the table's own."""
    for _ in range(60):
        step = next_step(_saved(app, session_id), table._rulings.get(session_id))
        if step.kind == Kind.DECLARE:
            break
        table.advance(session_id, llm)
    for person in (person for person in _saved(app, session_id).participants if person.actor_id in step.actors):
        table._say(session_id, person.actor_id, deeds.get(person.display_name, "我看着他们。"), hidden=hidden)
    for _ in range(40):
        if _next(table, app, session_id) in {Kind.DECLARE, Kind.KEEPER, Kind.END, Kind.CLOSED, Kind.PLAYERS}:
            break
        table.advance(session_id, llm)
    return _saved(app, session_id)


def _table(app: Any, players: int = 3, names: tuple[str, ...] = MATES) -> tuple[AutoTableService, str, StandIn, LocalLLMService]:
    _, session_id = _open_table(app, "midnight_archive", players)
    model = StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else "")
    return _seat(app, session_id, names=names), session_id, model, LocalLLMService(model, enabled=True)


def _who(now: SessionState, name: str) -> Any:
    return next(person for person in now.participants if person.display_name == name)


def test_a_knife_in_a_friend_costs_blood_and_everybody_sees_it(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    _dice(app, 12)  # Both roll it. Whoever is better at it does better with it.
    before = _saved(app, session_id)
    jiang = _who(before, "江宁")
    jiang.character.skills.update({"闪避": 20, "斗殴": 10})
    _who(before, "周叙").character.skills["斗殴"] = 60
    before.state_version += 1
    app.app.state.session_service._save_session(before, expected_version=before.state_version - 1, reason="test", language=before.language_preference)
    had = before.character_states[jiang.actor_id].current_hit_points
    now = _round(table, app, session_id, llm, {"周叙": "我捅江宁一刀。"})
    has = now.character_states[jiang.actor_id].current_hit_points
    assert has < had
    told = "".join(event.text for event in now.timeline if event.visibility_scope == "public")
    assert "周叙用刀伤到了江宁。江宁" in told  # The stand-in talks of other things, so the table says it itself.
    assert [event.visible_to for event in now.timeline if "挨了周叙一下" in event.text and event.visibility_scope == "investigator_private"] == [[jiang.actor_id]]
    _dice(app, 99)
    after = _round(table, app, session_id, llm, {"周叙": "我捅江宁一刀。"})
    assert after.character_states[jiang.actor_id].current_hit_points == has and "江宁躲开了" in after.timeline[-1].text + after.timeline[-2].text


def _put_down(app: Any, session_id: str, name: str) -> str:
    """Dying on the floor, by the same way the rules get there."""
    from coc_runner.application.table_wounds import draw_blood
    now = _saved(app, session_id)
    blow = Blow(by="周叙", on=name, weapon=Weapon("刀", "1d4+db"), lands=True, damage=40, how_bad="")
    draw_blood(app.app.state.session_service, now, blow)
    return _who(now, name).actor_id


def test_an_ai_player_may_bleed_to_death_and_the_others_play_on(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    _round(table, app, session_id, llm, {})
    jiang = _put_down(app, session_id, "江宁")
    assert _saved(app, session_id).character_states[jiang].is_dying
    _dice(app, 99)
    now = _round(table, app, session_id, llm, {"周叙": "我去翻登记簿。", "林舟": "我看看窗户。"})
    now = _round(table, app, session_id, llm, {}) if not now.character_states[jiang].death_confirmed else now
    assert now.character_states[jiang].death_confirmed and any("江宁没撑过去" in event.text for event in now.timeline)
    _play(table, session_id, StandIn(5))
    end = _saved(app, session_id)
    assert end.status == SessionStatus.COMPLETED
    assert not [action for action in end.authoritative_actions if action.actor_id == jiang and action.created_at > now.updated_at]


def test_a_bandage_in_time_saves_him(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    _round(table, app, session_id, llm, {})
    jiang = _put_down(app, session_id, "江宁")
    _dice(app, 3)
    now = _round(table, app, session_id, llm, {"周叙": "我撕下衬衫给江宁包扎止血。", "林舟": "我看看窗户。"})
    state = now.character_states[jiang]
    assert not state.is_dying and not state.death_confirmed and state.is_unconscious


def test_whether_a_persons_investigator_is_dead_is_for_a_person_to_say(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app, names=("林舟", "周叙"))
    for _ in range(40):
        if table.advance(session_id, llm).kind == Kind.PLAYERS:
            break
    jiang = _put_down(app, session_id, "江宁")
    _dice(app, 99)
    for _ in range(40):
        if (kind := table.advance(session_id, llm).kind) in {Kind.KEEPER, Kind.CLOSED}:
            break
    now = _saved(app, session_id)
    assert kind == Kind.KEEPER and now.character_states[jiang].dying_roll and not now.character_states[jiang].death_confirmed


def test_only_he_knows_why_he_has_really_come(app, monkeypatch) -> None:  # noqa: F811
    table, session_id, model, llm = _table(app)
    jiang = _who(_saved(app, session_id), "江宁").actor_id
    service, secret = app.app.state.session_service, "你收了钱，要在天亮前把账本烧掉。"
    plain = service.get_session_view

    def view(session_id: str, *, viewer_id: str, viewer_role: ViewerRole, **more: Any) -> Any:
        shown = plain(session_id, viewer_id=viewer_id, viewer_role=viewer_role, **more)
        return shown.model_copy(update={"own_case_tie": CaseTieBrief(title="烧账本的人", motivation=secret)}) if viewer_id == jiang else shown
    monkeypatch.setattr(service, "get_session_view", view)
    _play(table, session_id, model, steps=40)
    thought = [context for who, context in model.asked if who == "玩家"]
    his = [context for context in thought if [one["name"] for one in context["you_play"]] == ["江宁"]]
    assert his and all(secret in context["you_play"][0]["only_you_know"] for context in his)
    assert len(his) < len(thought) and not any(secret in str(context) for context in thought if context not in his)
    assert not any(secret in str(context) for who, context in model.asked if who == "主持")
    assert "for_yourself" not in his[0] and [context for context in his if secret in context.get("for_yourself", "")], "now and then it is his turn to look after himself"


def test_what_is_done_behind_their_backs_stays_there_but_a_blow_does_not(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    now = _round(table, app, session_id, llm, {"江宁": "我把账本塞进炉子里。", "周叙": "我一拳打在林舟脸上。", "林舟": "我说：“谁拿了账本？”"}, hidden=True)
    said = {event.text: event.visibility_scope for event in now.timeline if event.actor_type == "investigator"}
    assert said["我把账本塞进炉子里。"] == "investigator_private"
    assert said["我一拳打在林舟脸上。"] == said["我说：“谁拿了账本？”"] == "public"


def test_whom_the_players_kill_is_dead(app) -> None:  # noqa: F811
    table, session_id, _, _ = _table(app)
    now = _saved(app, session_id)
    name = now.scenario.npcs[0].name
    told = f"{name}捂着脖子跪下去，血从指缝里往外冒，很快断了气。"
    assert words.alive(now, told, allowed=[]) == ""
    assert words.alive(now, told, allowed=[], deeds=["我割开他的喉咙。"]) == words.alive(now, told, allowed=[], deeds=[f"我割开{name}的喉咙。"]) == told
    assert words.alive(now, told, allowed=["凶手用刀杀了对方。"], deeds=["我看看抽屉。"]) == "", "what happened ten years ago kills nobody tonight"


def test_eyes_where_no_eyes_should_be_may_be_looked_at_twice() -> None:
    told = "他掀开绷带，皮肉底下挤着七只眼珠，瞳孔一齐转过来。"
    assert without_old_pictures(told, used={"eyes", "threat", "face"}) == told
    assert without_old_pictures("他的目光闪了一下。抽屉里有把钥匙。", used={"eyes"}) == "抽屉里有把钥匙。"


def test_what_lies_at_hand_hits_as_hard_as_it_should(app) -> None:  # noqa: F811
    _, session_id, _, _ = _table(app)
    sheet = _who(_saved(app, session_id), "周叙").character
    assert [in_hand(text, sheet).label for text in ("我一拳打在江宁脸上。", "我捅江宁一刀。", "我抄起酒瓶砸向江宁的头。", "我抡起斧头砍江宁。")][:2] == ["拳脚", "刀"]
    knife = Weapon("刀", "1d4+db", impaling=True)
    once = damage_done(knife, sheet, RollOutcome.SUCCESS, throw="a-deed")
    assert once == damage_done(knife, sheet, RollOutcome.SUCCESS, throw="a-deed") and 0 <= once <= damage_done(knife, sheet, RollOutcome.EXTREME_SUCCESS, throw="a-deed")


def test_what_is_done_on_the_sly_may_be_seen(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    _dice(app, 99)
    now = _round(table, app, session_id, llm, {"江宁": "我把登记联撕碎，塞进我的内袋。"}, hidden=True)
    public = "".join(event.text for event in now.timeline if event.visibility_scope == "public")
    assert "林舟一转头，正看见江宁把登记联撕碎，塞进自己的内袋。" in public
    _dice(app, 2)
    now = _round(table, app, session_id, llm, {"江宁": "我把名册丢进炉子。", "周叙": "我在心里数人数。"}, hidden=True)
    public = "".join(event.text for event in now.timeline if event.visibility_scope == "public")
    assert "名册丢进炉子" not in public and "数人数" not in public


def test_nobody_stares_for_three_rounds() -> None:
    assert without_staring("我盯着罗平，问北二站侧梯通向哪里。", ["我盯着周磬，逼他念稿。"]) == "我问罗平，北二站侧梯通向哪里。"
    assert without_staring("我盯着陶岚的眼睛问登记联在哪。", ["我盯着周磬。"]) == "我问陶岚，登记联在哪。"
    assert without_staring("我盯着罗平，问侧梯通向哪里。", ["我翻抽屉。"]) == "我盯着罗平，问侧梯通向哪里。"
    assert without_staring("我盯着墙上的钟。", ["我盯着周磬。"]) == "我盯着墙上的钟。"


def test_one_page_is_in_one_coat() -> None:
    mates = ("林舟", "江宁", "周叙")
    held = ledger([("林舟", "我抓起桌上的登记联，塞进贴身的口袋。", ["林舟"]), ("周叙", "我把名册撕碎。", None)], mates)
    assert [one.as_known_to("江宁") for one in held] == ["登记联不在原来的地方了，不知道谁动过", "名册被周叙撕了"]
    assert out_of_reach_now("我撕掉桌上那本名册。", "江宁", held, ["林舟", "周叙"]).gone == "撕了"
    assert out_of_reach_now("我把登记联撕碎。", "林舟", held, ["江宁", "周叙"]) is None, "his own he may tear up"
    assert out_of_reach_now("我一把抢过林舟手里的登记联。", "江宁", held, ["林舟", "周叙"]) is None, "that is how he gets it"
    assert out_of_reach_now("我拿起桌上的茶杯看看。", "江宁", held, ["林舟", "周叙"]) is None
    held = ledger([("林舟", "我抓起桌上的登记联，塞进贴身的口袋。", ["林舟"]), ("江宁", "我从林舟怀里把登记联掏出来。", None)], mates)
    assert [one.as_known_to("周叙") for one in held] == ["登记联在江宁身上"]
    held = ledger([("林舟", "我抓起桌上的钥匙，塞进口袋。", None), ("江宁", "我抢过林舟手里的钥匙。", None), ("周叙", "我抢过林舟手里的钥匙。", None)], mates)
    assert [one.as_known_to("周叙") for one in held] == ["钥匙在江宁身上"], "whoever comes second finds an empty hand"


@pytest.mark.parametrize("text, found", [
    ("我一把抢过周磬手里的排班纸，撕下十二年前的那页。", ("排班纸", "")), ("我把名册丢进炉子。", ("名册", "烧了")), ("我趁他们不注意，把信烧掉。", ("信", "烧了")),
    ("我一把拽过宋絮那根湿笔，用手电照笔尖。", ("湿笔", "")), ("我抓起排班纸对着光看。", None), ("我拽住罗平手腕往棚外走。", None), ("我把手伸进口袋。", None),
    ("我把登记联翻到背面，写上名字。", None), ("要不要把名册烧掉？", None)])
def test_what_is_made_off_with(text: str, found: tuple[str, str] | None) -> None:
    got = taken(text, ["周磬", "宋絮", "罗平"])
    assert (got and (got.thing, got.gone)) == found


def test_two_hands_on_one_paper_go_to_the_dice(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    _dice(app, 12)
    before = _saved(app, session_id)
    _who(before, "江宁").character.skills.update({"闪避": 20, "斗殴": 10})
    _who(before, "林舟").character.skills["斗殴"] = 70
    before.state_version += 1
    app.app.state.session_service._save_session(before, expected_version=before.state_version - 1, reason="test", language=before.language_preference)
    _round(table, app, session_id, llm, {"江宁": "我抓起桌上的借阅登记簿，塞进大衣口袋。"})
    now = _round(table, app, session_id, llm, {"林舟": "我从江宁口袋里把借阅登记簿抢过来。"})
    assert [one.as_known_to("周叙") for one in kept(now)] == ["借阅登记簿在林舟身上"]
    hurt = [now.character_states[person.actor_id].current_hit_points < person.character.max_hit_points for person in now.participants]
    assert not any(hurt), "a tug of war costs nobody any blood"
    assert "林舟从江宁那里抢走了借阅登记簿" in "".join(event.text for event in now.timeline)


def test_whose_fist_it_was() -> None:
    assert words.by_name("江宁冲周叙挥拳，周叙侧身躲开，江宁的拳头落空了。", "江宁") == "江宁冲周叙挥拳，周叙侧身躲开，江宁的拳头落空了。"
    assert words.by_name("江宁推开门，江宁走进去。", "江宁") == "江宁推开门，走进去。"
    assert words.headless("说完就转身往门外走，脚步很快。周磬坐着没动。") == "周磬坐着没动。"


@pytest.mark.parametrize("text, label", [("我抄起墙根旧纸捆，往周叙脸上砸。", "旧纸捆"), ("我冲过去咬江宁的脖子。", "牙"), ("我抡起椅子砸江宁。", "硬家伙"), ("我一拳打在江宁脸上。", "拳脚")])
def test_what_he_strikes_with(app, text: str, label: str) -> None:  # noqa: F811
    _, session_id, _, _ = _table(app)
    assert in_hand(text, _who(_saved(app, session_id), "江宁").character).label == label


def test_a_miss_is_told_as_one() -> None:
    miss = Blow(by="林舟", on="周叙", weapon=Weapon("拳脚", "1d3+db"), lands=False)
    assert at_odds("林舟抄起墙根旧纸砸向周叙。", miss) and not at_odds("林舟抄起旧纸砸向周叙，砸在了墙上。", miss)


def test_a_grab_at_what_a_mate_has_just_grabbed() -> None:
    assert wrests("我一把夺过江宁抢来的登记联，撕下那张纸。", ["江宁", "周叙"]) == ("江宁", "登记联")


def test_a_blow_is_not_slept_through(app) -> None:  # noqa: F811
    table, session_id, _, llm = _table(app)
    _dice(app, 60)
    now = _round(table, app, session_id, llm, {"江宁": "我一拳打在周叙脸上。"})
    zhou, lin = _who(now, "周叙").actor_id, _who(now, "林舟").actor_id
    assert [who for who, _ in words.done_to(now, zhou)] == ["江宁"] and not words.done_to(now, lin)
    assert words.lets_it_pass(now, zhou, "我翻抽屉找值班表。", "") and not words.lets_it_pass(now, zhou, "我揪住江宁的领子。", "")
    assert not words.lets_it_pass(now, zhou, "我往外跑。", "走廊"), "running away is an answer"
    now = _round(table, app, session_id, llm, {"周叙": "我揪住江宁的领子，把江宁按在墙上。"})
    assert not words.done_to(now, zhou)


def test_whoever_is_asked_at_gunpoint_answers_himself() -> None:
    mates = ("林舟", "江宁", "周叙")
    assert mate_asked("我把江宁逼到白线边上，铁管顶着江宁的胸口：“最后问一遍，你看见了没有。”", mates, "林舟") == "江宁"
    assert not mate_asked("我把江宁推开，冲罗平喊：“你到底看见了没有？”", mates, "林舟") and not mate_asked("我指着江宁身后的门，问罗平：“你锁的？”", mates, "林舟")


@pytest.mark.parametrize("told, lands, odd", [
    ("林舟一把攥住周叙的手腕，钥匙掉进林舟口袋，周叙闷哼一声缩回手。", True, False), ("林舟抢过钥匙，攥在手心，指节发白。", True, False),
    ("林舟去抢钥匙，周叙没松手。", True, True), ("林舟去抢钥匙，周叙没松手。", False, False), ("林舟抢走了周叙的钥匙。", False, True), ("林舟伸手去够，周叙把钥匙攥得更紧。", False, False)])
def test_who_holds_the_key_in_the_end(told: str, lands: bool, odd: bool) -> None:
    assert at_odds(told, Blow(by="林舟", on="周叙", weapon=Weapon("拳脚", "1d3"), lands=lands, grabs="钥匙")) is odd


@pytest.mark.parametrize("deeds", [
    {"江宁": "我把假账塞进炉子里烧掉。", "林舟": "我说：“谁拿了账本？”"}, {"林舟": "我举起假账：“都看着！”说完把假账扔进炉子里。", "江宁": "我把铁皮匣藏进怀里。"}])
def test_the_big_thing_is_on_record_whoever_else_was_waiting(app, deeds: dict[str, str]) -> None:  # noqa: F811
    """Told that it had happened while a mate had no answer yet, it was never written down, and no ending came."""
    _, session_id = _open_table(app, _own_module(app, keeper_outcomes=[
        {"key": 1, "scene": 1, "title": "放任磨坊主逃走", "keeper_note": "真的放了。"},
        {"key": 2, "scene": 3, "title": "把假账烧掉", "keeper_note": "真的烧了。\n做成以后：纸卷起来，一行一行黑掉，闻着像炼猪油。", "anywhere": True}]), 3)
    _dice(app, 2)
    now = _round(_seat(app, session_id, names=MATES), app, session_id,
                 LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True), deeds, hidden=True)
    assert [beat.title for beat in now.scenario.beats if beat.beat_id in now.progress_state.completed_beats] == ["把假账烧掉"]
    assert all(sum(event.text.count(line) for event in now.timeline) == 1 for line in ("这件事就这样定了：把假账烧掉。", "一行一行黑掉，闻着像炼猪油。"))


def test_a_hand_that_only_snatches() -> None:
    assert only_grabs("我抢过周叙手里的名单。", ["我一把夺过钥匙。", "我扯下那张纸。"]) and not only_grabs("我抢过名单。", ["我问他：“谁抢了你的包？”", "我扯下那张纸。"])
    assert without_staring("我一把抢过名单。", ["我一把夺过钥匙。"]) == "我抢过名单。" and without_staring("我一把抢过名单。", ["我看看门。"]) == "我一把抢过名单。"
    gone = {"me": "江宁", "taken": [], "players": MATES}
    assert not will_do(why_not("我撕下名单。", not_there="名单被林舟撕了", **gone)) and will_do(why_not("我抢名单。", not_there=ONLY_GRABS, **gone))


def test_a_list_torn_up_in_a_friends_hands_is_gone_for_good(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _own_module(app, keeper_outcomes=[
        {"key": 1, "scene": 1, "title": "放任磨坊主逃走", "keeper_note": "真的放了。"},
        {"key": 2, "scene": 3, "title": "把假账撕碎", "keeper_note": "纸屑落了一地。", "anywhere": True}]), 3)
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    table, before = _seat(app, session_id, names=MATES), _saved(app, session_id)
    for person in before.participants:  # Both roll the same. He is the better one at it.
        person.character.skills["斗殴"] = 90 if person.display_name == "江宁" else 15
        person.character.attributes.strength = 90 if person.display_name == "江宁" else 20
    before.state_version += 1
    app.app.state.session_service._save_session(before, expected_version=before.state_version - 1, reason="test", language=before.language_preference)
    for total, done in ((99, []), (12, ["把假账撕碎"])):
        _dice(app, total)
        now = _round(table, app, session_id, llm, {"江宁": "我抢过周叙手里的假账，撕碎。"})
        assert [beat.title for beat in now.scenario.beats if beat.beat_id in now.progress_state.completed_beats] == done


def test_the_mate_at_his_elbow_is_not_looked_for(app) -> None:  # noqa: F811
    table, session_id, _, _ = _table(app)
    now = _saved(app, session_id)
    assert looks_for("我举着回执去校样室找周叙，把原件递给他。", ["周叙"]) == "周叙" and not looks_for("我去报修厅找陶岚。", ["周叙"]) and not looks_for("我去找周叙的帽子。", ["周叙"])
    assert words.standing_by(now, _who(now, "林舟").actor_id) == [_who(now, name).actor_id for name in MATES[1:]]
    assert words.nobody_is_missing(now, "周叙不在校样室，多半在报修厅。雨还在下。") == "雨还在下。"
    assert words.nobody_is_missing(now, "门里的人说：“周叙在里头，你去找他。”雨还在下。") == "雨还在下。"
    assert words.nobody_is_missing(now, "周叙不在乎，把门推开。") == "周叙不在乎，把门推开。"


def test_what_the_program_tells_the_model_is_not_read_out() -> None:
    assert words.whole("林舟推开门。江宁的结果跟前面讲过的对不上。那句算数。屋里没人。") == "林舟推开门。屋里没人。"


def test_who_has_not_been_hurt_has_no_wound(app) -> None:  # noqa: F811
    _, session_id, _, _ = _table(app)
    now = _saved(app, session_id)
    assert words.without_old_wounds(now, "周叙肩膀上的伤口在雨里渗血。罗平没签字。") == "罗平没签字。"
    assert words.without_old_wounds(now, "死者腰上的伤口有两指宽，翻着白边。周叙凑近看那道伤口。") == "死者腰上的伤口有两指宽，翻着白边。周叙凑近看那道伤口。"
    now.character_states[_who(now, "周叙").actor_id].current_hit_points -= 2
    assert words.without_old_wounds(now, "周叙肩膀上的伤口在雨里渗血。") == "周叙肩膀上的伤口在雨里渗血。"


def test_whoever_has_been_struck_remembers_by_whom(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _own_module(app), 3)
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    table = _seat(app, session_id, names=MATES)
    for total, hit in ((99, {}), (2, {"顾三": ("江宁", "我抄起扳手，对着顾三的腿敲。")})):
        _dice(app, total)
        now = _round(table, app, session_id, llm, {"江宁": "我抄起扳手，对着顾三的腿敲。"})
        rolls = [action.structured_action for action in now.authoritative_actions if "success" in action.structured_action]
        assert rolls and "斗殴" in str(rolls[-1]), "nobody rolls first aid for a blow, and nobody stands there and waits for it"
        assert beaten(now) == hit
    gu = next(npc for npc in now.scenario.npcs if npc.name == "顾三")
    assert words._person(now, gu)["hurt_by"] == "江宁冲他动过手：我抄起扳手，对着顾三的腿敲。"


def test_a_blow_at_somebody_in_the_story_leaves_a_mark(app) -> None:  # noqa: F811
    """“He shrinks back a little”: that was the axe in his leg. What the dice allow is told, and told as it looks."""
    _, session_id = _open_table(app, _own_module(app), 3)
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    table = _seat(app, session_id, names=MATES)
    _dice(app, 1)
    now = _round(table, app, session_id, llm, {"江宁": "我抄起柴刀，砍在顾三的大腿上。"})
    told = "\n".join(event.text for event in now.timeline)
    assert "顾三的大腿上豁开一道口子，深得看得见骨头" in told
    assert all(state.current_hit_points == person.character.max_hit_points for person in now.participants if (state := now.character_states[person.actor_id]))
    hit = Blow(by="江宁", on="顾三", weapon=Weapon("砍刀", "1d8+db", impaling=True), lands=True, how_bad="的腿上开了一道口子", marks=True)
    assert at_odds("顾三缩了一下，棉帽子歪到一边。", hit) and not at_odds("刀砍进顾三的小腿，血一下子涌出来。", hit)
    assert at_odds("刀砍进顾三的小腿，血一下子涌出来。", Blow(by="江宁", on="顾三", weapon=hit.weapon, lands=False, marks=True))


@pytest.mark.parametrize("text, seen", [
    ("我一拳打在顾三鼻子上。", "的鼻子肿了起来"), ("我抡起铁管砸顾三的膝盖。", "的膝盖上皮开肉绽"), ("我朝顾三开枪。", "的肩膀上炸开一个血洞"), ("我拿刀捅顾三。", "的肩膀上开了一道口子")])
def test_what_it_looks_like_where_it_lands(app, text: str, seen: str) -> None:  # noqa: F811
    sheet = _saved(app, _open_table(app, _own_module(app), 1)[1]).participants[0].character
    assert wound(text, "顾三", in_hand(text, sheet), deep=False).startswith(seen)


def test_who_has_come_to_prevent_it_is_not_the_one_to_do_it() -> None:
    aim = "从那以后别的东西你咽不下去。今晚你要让它活着。谁去拉电闸，你就剁了谁的手。"
    assert stands_against(aim, "拉下三号库的电闸") and not stands_against(aim, "把钱立冬割下来")
    assert stands_against("谁想毁掉它，就是又杀了她一次。", "把乘客名册烧掉或撕碎") and not stands_against("把名册烧掉，越快越好。", "把乘客名册烧掉或撕碎")


def test_the_worst_of_it_reaches_the_table() -> None:
    """The model tells the first line of how it looks, and that the handle does not budge. The module has more to show."""
    seen = "管子上的霜一块一块往下掉。整张皮从当中裂开，里头全是人：胳膊缠着胳膊，十几张脸挤在一起。眼珠子一颗一颗掉在地上，还在转。"
    texts, after, added = words.with_all_of_it(seen, ["林舟照着做了，眼前暂时没有别的变化。", "江宁按住了冯守田。"], "机房里的霜一块一块往下掉。冯守田捂住了耳朵。")
    assert texts == ["江宁按住了冯守田。"] and added and after == f"冯守田捂住了耳朵。\n{seen}"
    mostly = "管子上的霜往下掉，皮从当中裂开，里头全是人，胳膊缠着胳膊。江宁问：“这是谁？”"
    assert words.with_all_of_it(seen, [mostly], "") == (["江宁问：“这是谁？”"], seen, True), "the same thing is not seen twice in one round"
    assert words.with_all_of_it(seen, [], seen) == ([], seen, False) and words.with_all_of_it("", ["他走了。"], "") == (["他走了。"], "", False)
    assert words.undone("林舟伸手去拉三号库的电闸，电闸纹丝不动。", "拉下三号库的电闸") and not words.undone("门纹丝不动。", "拉下三号库的电闸")
    assert words.only_his_own_deed("林舟照着罗世安的左肩。", "我照罗世安左肩，问他缺指时谁给的。", "林舟")
    assert not words.only_his_own_deed("罗世安的左肩上有一道旧疤。", "我照罗世安左肩。", "林舟")


def test_the_mole_that_proves_who_he_is_is_on_nobody_else(app) -> None:  # noqa: F811
    """“Is that the mole on your left shoulder?”, put to everybody in turn, and every one of them had grown one."""
    story = ["肉皮上慢慢显出一颗痣，和钱立冬左肩上的那颗一模一样。", "罗世安：左手缺两根指头。"]
    people = ["钱立冬", "罗世安", "冯守田"]
    assert not_on_him("我揪住罗世安，看他左肩那颗痣。", people, story) == ("罗世安", "痣")
    for text in ("我掀开钱立冬的棉袄，看那颗痣。", "我问罗世安，钱立冬的痣在哪边。", "我看看他左肩那颗痣。", "我看罗世安的手。", "我问冯守田手背上的疤哪来的。"):
        assert not_on_him(text, people, story) is None, text
    assert not_on_him("我看罗世安左肩那颗痣。", people, [*story, "罗世安的肩上也有一颗痣，他就是那个人。"]) is None, "the Keeper's notes know more, and are not given away"
    _, session_id = _open_table(app, _own_module(app, hook="失踪的账房先生左手背上有一块胎记。", npcs=[
        {"key": 1, "name": "顾三", "role": "磨坊主", "motive": "想知道真相。", "boundary": "没有。", "initial_scene": 1},
        {"key": 2, "name": "崔账房", "role": "账房先生，手背上有胎记", "motive": "躲着。", "boundary": "没有。", "initial_scene": 3}]), 3)
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    now = _round(_seat(app, session_id, names=MATES), app, session_id, llm, {"江宁": "我抓住顾三的手，看那块胎记。"})
    assert "江宁，顾三身上没有这样的胎记。" in "\n".join(event.text for event in now.timeline)


def test_nobody_does_what_he_has_come_to_prevent(app, monkeypatch) -> None:  # noqa: F811
    _, session_id = _open_table(app, _own_module(app), 2)
    now = _saved(app, session_id)
    first, second = (person.actor_id for person in now.participants)
    monkeypatch.setattr(words, "aim_of", lambda session, actor: "账是你写的。谁要撕毁假账，你就打断谁的手。" if actor == first else "把假账当面撕毁，让磨坊主难堪。")
    assert words.against_himself(now, first, "我当面撕毁假账。") == "当面撕毁假账" and not words.against_himself(now, second, "我当面撕毁假账。")
    assert not words.against_himself(now, first, "我拦在桌前，不让他撕毁假账。")


def test_he_is_cut_loose_before_the_switch_kills_them_both(app) -> None:  # noqa: F811
    both = [{"key": 1, "scene": 1, "title": "拉下电闸", "keeper_note": "真的拉了。"},
            {"key": 2, "scene": 1, "title": "把人割下来", "keeper_note": "真的割了。", "ruled_out_by": [1]}]
    _, session_id = _open_table(app, _own_module(app, keeper_outcomes=both, endings=[
        {"key": 1, "title": "两件都成了", "outcome": "resolved", "epilogue": "人出来了。", "required_outcomes": [1, 2], "required_clues": []}]), 2)
    now = _saved(app, session_id)
    assert auto_table.next_decision(now).title == "把人割下来"


def test_nobody_throws_away_the_best_ending_for_them(app) -> None:  # noqa: F811
    """They had been walking in circles, and one of them took a man by the collar behind the others' backs. The program burnt the list for them."""
    _, session_id = _open_table(app, "cold_store_three", 2)
    table, llm = _seat(app, session_id), LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    first, second = (person.display_name for person in _saved(app, session_id).participants)
    now = _round(table, app, session_id, llm, {first: "我揪住邱大海的衣领。", second: "我看着窗外的卡车。"})
    title = {beat.title: beat.beat_id for beat in now.scenario.beats}
    assert auto_table.spoils(now, title["把台账和发肉的名单毁掉"]) and not auto_table.spoils(now, title["拉下三号库的电闸"]) and not auto_table.spoils(now, title["把钱立冬割下来"])
    deeds = [action for action in now.authoritative_actions if action.source_type == "human_player"][-2:]

    def settles(what: str, *, behind_their_backs: bool = False) -> str:
        sources = [deed.model_copy(update={"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE}) for deed in deeds] if behind_their_backs else deeds
        offered = replace(words.offers(now, sources, rolled=(), refused=(), public=True), clues={}, decisions={what: title[what]})
        return table._fair(now, sources, offered, Ruling(rulings={}), lost=True, way=None).decision
    assert settles("把台账和发肉的名单毁掉") == ""
    assert settles("拉下三号库的电闸") == "拉下三号库的电闸" and settles("拉下三号库的电闸", behind_their_backs=True) == ""


PEOPLE = ("江宁", "周叙", "冯守田", "罗世安")


@pytest.mark.parametrize("text, mate, other", [
    ("我趁江宁揪着冯守田，从背后一刀捅进他后腰。", "江宁", ""), ("我骑到江宁身上，刀尖对准他胸口捅下去。", "江宁", ""),
    ("我推开江宁，扑向冯守田，掐住他脖子。", "", "冯守田"), ("我扶起江宁，给他包扎伤口。", "", ""), ("我问冯守田：“他是谁杀的？”", "", ""), ("我看着他，一刀捅过去。", "", "")])
def test_him_is_the_one_who_was_just_spoken_of(text: str, mate: str, other: str) -> None:
    plain = with_names(text, PEOPLE)
    assert struck(plain, "林舟", PEOPLE[:2]) == mate and struck(plain, "林舟", PEOPLE[2:]) == other


def test_what_he_snatched_at_is_not_his_before_the_dice_say_so(app) -> None:  # noqa: F811
    """“I go for 林舟 and snatch the knife out of his hand” was on record as his, without anybody having rolled."""
    _, session_id = _open_table(app, _own_module(app), 3)
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    now = _round(_seat(app, session_id, names=MATES), app, session_id, llm, {"江宁": "我冲周叙去，抢他手里的剪刀。", "周叙": "我把桌上那几把刀全收进挎包。"})
    assert any("对抗" in event.text for event in now.timeline)
    assert {one.thing: one.by for one in kept(now)}["刀"] == "周叙"


def test_nobody_pockets_the_switch_on_the_wall() -> None:
    assert taken("我一把扯下墙上的电闸，塞进自己兜里。") is None and taken("我想抢那把钳子。") is None
    assert taken("我把案子上那几把刀全收进挎包。").thing == "刀" and taken("我把那本账也烧了。").gone == "烧了"
    has = ledger([("林舟", "我把案子上那几把刀全收进挎包。", ["林舟"])], MATES)
    assert out_of_reach_now("我抄起剔骨刀，捅冯守田。", "江宁", has, ["林舟", "周叙"]).as_known_to("江宁") == "刀不在原来的地方了，不知道谁动过"
    assert out_of_reach_now("我抄起剔骨刀，捅冯守田。", "林舟", has, ["江宁", "周叙"]) is None
    assert out_of_reach_now("我拔出军刀，捅冯守田。", "江宁", has, ["林舟", "周叙"], ["一把军刀"]) is None, "he has brought his own"


WIRE = {"key": 1, "scene": 1, "title": "拉下磨坊的电闸", "keeper_note": "有人绞断铁丝，把电闸拉了下来。只是商量或者绞断了铁丝，都不算。"}
TRUCK = {"key": 2, "scene": 1, "title": "装满卡车，放它开走", "keeper_note": "仓里的面粉装上了车，司机把车开出了大门。只是答应他，不算。\n做成以后：六千斤，地磅的指针晃了半天才停。"}


def test_half_of_it_is_not_the_whole_and_other_words_are_as_good(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _own_module(app, keeper_outcomes=[WIRE, TRUCK], endings=[
        {"key": 1, "title": "停了", "outcome": "resolved", "epilogue": "磨停了。", "required_outcomes": [1], "required_clues": []},
        {"key": 2, "title": "运走了", "outcome": "failed", "epilogue": "车走了。", "required_outcomes": [2], "required_clues": []}]), 2)
    now = _saved(app, session_id)
    for text, short in (("我扯下墙上缠死电闸的铁丝，扔给顾三。", True), ("我绞断铁丝，把闸拉下来。", False), ("我拉下电闸。", False)):
        assert words.falls_short(now, WIRE["title"], [text]) is short, text
    offered = lambda text: [beat.title for beat in auto_table.decisions_here(now, text)]  # noqa: E731
    assert TRUCK["title"] in offered("我把面粉一袋一袋扛上卡车，装满六千斤，给他打开大门。")
    assert TRUCK["title"] not in offered("我拍拍卡车的大门。") and TRUCK["title"] not in offered("要是卡车装满了开出大门，能卖六千斤吗？")


def test_one_look_for_the_mole_is_enough(app, monkeypatch) -> None:  # noqa: F811
    _, session_id = _open_table(app, _own_module(app), 2)
    now = _saved(app, session_id)
    monkeypatch.setattr(words, "not_on_him", lambda text, people, story: ("顾三", "痣") if "痣" in text else None)
    assert not words.looked_for_it(now, "我看顾三左肩那颗痣。")
    now.timeline[-1].actor_type, now.timeline[-1].text = ActorType.KEEPER, "江宁，崔账房身上没有这样的痣。"
    assert words.looked_for_it(now, "我看顾三左肩那颗痣。") == "痣" and not words.looked_for_it(now, "我看顾三的手。")
    assert "痣" in why_not("我看顾三左肩那颗痣。", me="江宁", taken=[], players=MATES, mark="痣")


def test_nobody_has_been_cut_loose_while_no_blade_has_moved() -> None:
    for deed, done in (("我按住他的胸口，往十七号钩方向拖。", False), ("我抄起剔骨刀，从他肋骨底下下手。", True), ("我照着他的脑袋砸下去。", False)):
        assert brings_about(deed, "把人割下来") is done, deed
    assert brings_about("我抓起扳手，对着水箱检修口砸去。", "割开老水箱接他出来") and brings_about("我在警长面前坐下。", "把真相告诉警长")
    assert brings_about("我剪断铁丝，扳下总闸。", "拉下三号库的电闸") and not brings_about("我拉开三号库的门，照着他的背。", "拉下三号库的电闸") and not brings_about("我一扳手砸在他手背上。", "拉下三号库的电闸")
    for idle in ("我翻日志，看停电记录：“停电那晚谁在值班？”", "谁动闸谁就是跟厂子过不去。", "我抄起电闸杆，照着他腿上一顿。"):
        assert not brings_about(idle, "拉下三号库的电闸"), idle
    assert not brings_about("我翻开那本名册。", "把乘客名册烧掉或撕碎") and brings_about("我把名册塞进炉子。", "把乘客名册烧掉或撕碎")


CUT_LOOSE = {"key": 1, "scene": 1, "title": "把顾三割下来", "keeper_note": "有人用刀把他和磨盘割开。\n做成以后：刀切进去，流出来两种血，一种红，一种发白。"}


def _stuck_man(app, deeds: dict[str, str], decision: str) -> str:  # noqa: F811
    _, session_id = _open_table(app, _own_module(app, keeper_outcomes=[CUT_LOOSE], endings=[
        {"key": 1, "title": "出来了", "outcome": "resolved", "epilogue": "人出来了。", "required_outcomes": [1], "required_clues": []}]), 3)
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else decision if key == "decision" and decision in choices else ""), enabled=True)
    now = _round(_seat(app, session_id, names=MATES), app, session_id, llm, deeds)
    return "\n".join(event.text for event in now.timeline)


def test_to_cut_him_loose_is_no_fight_with_him(app) -> None:  # noqa: F811
    told = _stuck_man(app, {"江宁": "我抄起剔骨刀，朝顾三的肋骨底下割下去，把他割下来。"}, "把顾三割下来")
    assert "就这样定了" in told and "两种血" in told and "动了手" not in told and "没有再等" not in told
    assert "两种血" not in _stuck_man(app, {"江宁": "我按住顾三的胸口，往门口拖。"}, "把顾三割下来")


def test_whoever_is_beaten_for_an_answer_gives_one(app) -> None:  # noqa: F811
    now = _saved(app, _open_table(app, _own_module(app, npcs=[
        {"key": 1, "name": "顾三", "role": "磨坊主", "motive": "想瞒住。", "boundary": "没有。", "initial_scene": 1, "tells": "假账是老板娘写的，我只管盖章。"}]), 2)[1])
    source = now.participants[0]
    one = words.Told(type("Deed", (), {"text": "我抡起铁棍砸顾三，逼他说出假账是谁写的。", "actor_id": source.actor_id})(), source.display_name, None, "",
                     blow=Blow(by=source.display_name, on="顾三", weapon=Weapon("铁棍", "1d6"), lands=True, marks=True))
    assert words.beaten_out_of_him(now, one, "顾三的脸上皮开肉绽。").startswith("顾三的脸上皮开肉绽。\n顾三疼得直抽气")
    assert words.beaten_out_of_him(now, one, "顾三喊：“别打了，账是老板写的！”") == "顾三喊：“别打了，账是老板写的！”"


def test_nobody_is_sent_out_of_the_room_by_the_one_who_tells_it() -> None:
    out = lambda text, does="我翻出库单。": words.stays_in_the_room(text, does, "林舟", ["罗世安"])  # noqa: E731
    assert out("林舟说完就转身往调度室走，雨点打在裤腿上。") == "林舟，雨点打在裤腿上。" and out("林舟说完就转身往调度室走。", "我说：“签字！”说完就去调度室。") == "林舟说完就转身往调度室走。"
    assert out("林舟把单子往地上一摔，转身跑出去。") == "林舟把单子往地上一摔。"
    assert out("罗世安转身走了，林舟没拦。") == "罗世安转身走了，林舟没拦。" and out("林舟转身跑出去。", "我拔腿就跑。") == "林舟转身跑出去。"
    assert "没有打中" in Blow(by="林舟", on="顾三", weapon=Weapon("铁棍", "1d6"), lands=False, marks=True).told()


@pytest.mark.parametrize("text, on", [
    ("我掀开十七号钩上的肉，把周叙撕下来的左肩肉割下来。", ""), ("我把周叙给的绳子砍断。", ""), ("我把周叙的头按进水里砸。", "周叙"), ("我朝周叙受伤的腿踢过去。", "周叙"), ("我把周叙的左肩一刀砍开。", "周叙"),
    ("我把周叙手里的绳子砍断。", ""), ("我抢过刀，往周叙左手新长的肉上砍。", "周叙"), ("我抄起刀，对着江宁背上的肉砍。", "江宁")])
def test_what_he_has_torn_off_is_not_he(text: str, on: str) -> None:
    assert struck(text, "林舟", ["周叙", "江宁"]) == on


def test_the_book_on_the_desk_is_the_ledger_and_burns_with_all_that_is_in_it() -> None:
    title, note = "把台账和名单毁掉", "夹着名单的那本台账真的烧了。\n只是抢走、藏起来，不算。"
    assert undoes("我抢过顾三手里的账本，撕了，扔进炉子。", title, note, ["顾三"]) and undoes("我把名单撕得粉碎。", title, note)
    assert not undoes("我抢过顾三手里的账本。", title, note, ["顾三"]) and not undoes("我把照片撕碎。", title, note)
    held = ledger([("周叙", "我抢过顾三手里的账本，撕了，扔进炉子。", None)], ["林舟", "江宁", "周叙"])
    assert burnt_with_it(["翻到台账最后面，看夹着的那几页"], held) and not burnt_with_it(["翻台账", "抽出案子底下那沓出库单"], held) and not burnt_with_it([], held)
    reads = lambda text: bool(out_of_reach_now(text, "江宁", held, ["林舟", "周叙"]))  # noqa: E731
    assert reads("我翻开台账看最后一页。") and not reads("我翻炉子里账本烧剩的灰。") and not reads("我看墙上的合影。") and not reads("我问账本是谁烧的。")


def test_nobody_carries_off_a_shoulder() -> None:
    assert taken("我拽过顾三左肩，撕掉那层皮。", ["顾三"]) is None and taken("我割下一块肉揣进怀里。").thing == "肉"


def test_whoever_snatches_and_asks_does_more_than_ask(app) -> None:  # noqa: F811
    now = _saved(app, _open_table(app, _own_module(app), 2)[1])
    assert words.only_asks(now, "我问顾三：“这账谁签的？”") and not words.only_asks(now, "我伸手去抢顾三兜里的条子：“这账谁签的？”")


def test_what_one_of_them_has_found_on_the_sly_is_still_there_for_the_others(app) -> None:  # noqa: F811
    """A mate had looked behind the curtain and kept it to himself. From then on nobody else could find out what was behind it."""
    _, session_id = _open_table(app, _own_module(app), 2)
    _seat(app, session_id, names=MATES[:2])
    now = _saved(app, session_id)
    first, second = (person.actor_id for person in now.participants)
    clue = auto_table.within_reach(now)[0].clue
    saved = next(one for one in now.scenario.clues if one.clue_id == clue.clue_id)
    saved.status, saved.visible_to, saved.visibility_scope = ClueProgressState.PRIVATE_TO_ACTOR, [first], VisibilityScope.INVESTIGATOR_PRIVATE
    titles = lambda *by: [lead.clue.title for lead in auto_table.within_reach(now, by=by)]  # noqa: E731
    assert clue.title not in titles(first) and clue.title in titles(second) and clue.title in titles(first, second)


def test_nobody_hears_through_the_door_what_the_ledger_says() -> None:
    clue = type("Clue", (), {"title": "出得比进得多", "text": "一斤没进，出了九千四百斤。", "alternate_paths": ["翻桌上的进出台账。"]})()
    assert not words.could_turn_up("我退到门边，听冷库里的动静。", clue) and not words.could_turn_up("我掀开锅盖。", clue)
    assert words.could_turn_up("我翻那本台账。", clue) and words.could_turn_up("我把这里从头到尾仔细看一遍。", clue)


def test_nobody_explains_how_to_do_what_has_been_done() -> None:
    line = "要割就从肋骨底下割，用剔骨刀，快一点，别停。"
    assert words.how_to_do(line, ["把顾三割下来"]) and not words.how_to_do(line, []) and not words.how_to_do(line, ["拉下电闸"])
    assert not words.how_to_do("我要是割了手，就去找护士。", ["把账本烧掉"])


def test_whoever_asks_no_more_is_the_one_who_was_asked() -> None:
    assert words.by_name("没再追问，只是把门偏了偏。", "周叙", hears="顾三") == "顾三没再追问，只是把门偏了偏。"
    assert words.by_name("没再追问，只是把门偏了偏。", "周叙") == "没再追问，只是把门偏了偏。"


def test_what_is_down_as_found_has_been_told() -> None:
    """Somebody held his mate's hand, and the paper without a signature was ticked off as found. Not one word of it had been said."""
    paper = "离职单上写着“自动离职”，日期是 12 月 23 日，本人签字那一栏空着，经办人是常顺。"
    told = lambda text, does: words.with_what_they_learn(text, paper, does=does, name="林舟")  # noqa: E731
    assert told("林舟按住周叙的手，周叙没挣开。", "我按住周叙的手。") == f"林舟按住周叙的手，周叙没挣开。\n就在这时，林舟又留意到一件事。{paper}"
    assert told("林舟翻开人事夹，里面有张离职单。", "我翻离职单。") == f"林舟翻开人事夹，里面有张离职单。\n{paper}"
    log = "那年冬天停过三个钟头的电。肉从房顶缩到拳头大，叫得全厂都听见。当时的主任又把电闸合上，拿铁丝缠死，挂了牌子。"
    half = "顾三说：“那年冬天停过三个钟头的电，肉缩到拳头大，叫得全厂都听见。”"
    assert words.with_what_they_learn(half, log, does="我翻日志。", name="林舟") == f"{half}\n当时的主任又把电闸合上，拿铁丝缠死，挂了牌子。"
    whole = f"林舟翻开人事夹。{paper}"
    assert told(whole, "我翻离职单。") == whole


def test_what_was_written_in_a_book_that_is_ashes_is_found_by_nobody(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "cold_store_three", 2)
    table, llm = _seat(app, session_id), LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)
    first, second = (person.display_name for person in _saved(app, session_id).participants)
    now = _round(table, app, session_id, llm, {first: "我抢过桌上的账本，撕碎了扔进炉子。", second: "我看着窗外的卡车。"})
    deeds = [action for action in now.authoritative_actions if action.source_type == "human_player"][-2:]
    offered = words.offers(now, deeds, rolled=(), refused=(), public=True).clues
    here = {lead.clue.title for lead in auto_table.within_reach(now)}
    assert "四百一十二个手印" in here and "四百一十二个手印" not in offered, "nobody can leaf through it any more"
    assert all(title in offered for title in here if title != "四百一十二个手印"), "but what the case hangs on is never lost"


def test_a_bucket_is_a_bucket_and_meat_off_a_hook_is_meat() -> None:
    sheet = type("Sheet", (), {"weapons": [], "melee_weapons": []})()
    assert [in_hand(text, sheet).label for text in ("我抄起地上铁桶砸顾三。", "我抄起桌上的花瓶砸向江宁。", "我抓起搪瓷缸，砸在江宁头上。")] == ["铁桶", "花瓶", "搪瓷缸"]
    assert taken("我一把扯下十七号钩上那肉，撕开背面的皮。").thing == "肉"


def test_nobody_is_grabbed_by_the_collar_from_another_room_and_hacking_is_no_first_aid(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, "cold_store_three", 2)
    now = _saved(app, session_id)
    assert words.not_here(now, "我抓起钱立冬的衣领，拽到车前。") and words.not_here(now, "我一把拽过冯守田。") and not words.not_here(now, "我一把拽过邱大海。")
    deed = lambda text: type("Deed", (), {"text": text, "actor_id": now.participants[0].actor_id})()  # noqa: E731
    offered = {"急救": "skill:急救", "力量": "attribute:str", words.NO_ROLL: ""}
    assert words.what_fits(now, deed("我抢过刀，往那只手上的肉砍。"), offered, "急救") != "急救" and words.what_fits(now, deed("我拿听诊器贴在胸口上听心跳。"), offered, "急救") == "急救"


def test_the_switch_stays_on_the_wall() -> None:
    refused = why_not("我抢过周叙手里的电闸，往那扇肉上砸。", me="江宁", taken=[], players=["江宁", "周叙"])
    assert "电闸" in refused and not will_do(refused)
    for fine in ("我去把电闸拉下来。", "我抄起扳手砸向墙上的电闸。", "我抓起炉子上的水壶泼过去。", "我拿起闸箱里的钳子。"):
        assert why_not(fine, me="江宁", taken=[], players=["江宁", "周叙"]) == "", fine


def test_what_he_asks_about_is_nobody() -> None:
    known = ["邱大海", "何秀珍"]
    assert turned_to("我问更夫老葛：邱大海几点睡的？", known) == "更夫老葛"
    assert turned_to("我拍邱大海肩膀，问省城运的货：“省城运的货？”", known) == "" == turned_to("我拍邱大海肩膀，问省里查啥：“说。”", known)
    assert turned_to("我盯着何秀珍，问看门的老头：“谁来过？”", known) == "看门的老头" and turned_to("我问邱大海谁让他来的：“说。”", known) == "邱大海谁让他来的"


def test_what_the_program_asks_for_is_not_read_out() -> None:
    assert words.whole("江宁这一下没做好，可人还是到了北二站：罗平没拦他，雨声很大。") == "罗平没拦他，雨声很大。"
    assert words.whole("雨声很大。江宁这一下没做好，可人还是到了北二站：写出代价，被人看见、弄出了声响或者耽误了工夫，别写他被拦住。") == "雨声很大。"


def test_who_does_not_answer_says_nothing() -> None:
    assert opens_his_mouth("顾三没答话，只是盯着周叙，声音发颤：“长进肉里了。”") == "顾三盯着周叙，声音发颤：“长进肉里了。”"
    assert opens_his_mouth("顾三没答话，只是盯着周叙。") == "顾三没答话，只是盯着周叙。"
