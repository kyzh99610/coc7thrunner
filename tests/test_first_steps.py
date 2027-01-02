"""The old man strikes the bell once he knows whom he is waiting for. “Strike it three times” alone does not do it."""
from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.application import auto_table_words as words
from coc_runner.application.auto_table import PATIENCE
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.domain import auto_table
from coc_runner.domain.belongings import hands_over, ledger, undoes
from coc_runner.domain.dice import evaluate_d100_roll, roll_d100
from coc_runner.domain.models import ClueProgressState, SessionState, VisibilityScope
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import keeper_confirmed_beat_ids
from coc_runner.domain.what_it_takes import first_steps
from tests.table import Seat
from tests.test_auto_table import StandIn, _open_table, _own_module, _saved, _seat, app  # noqa: F401
from tests.test_outcome_ruled_out import burnt_payload
from tests.test_table_blood import _round

STRIKES = "劝顾三敲三声钟"
STEPS = "让他想起等的是谁：小满、红头绳\n告诉他钟点：腊月初八、五点"
BOOK = {"key": 1, "title": "旧账本", "text": "旧账本上写着一个日子。", "core_clue_flag": False, "primary_scene": 1, "primary_method": "翻一翻旧账本"}
SEEN = "顾三敲了三声钟，梁上的灰一齐落下来，井水翻上来淹过了门槛。"


def _story(client: Any, *, npcs: Any = None, **changes: Any) -> str:
    return _own_module(client, clues=[BOOK], **({"npcs": npcs} if npcs else {}),
                       keeper_outcomes=[{"key": 1, "scene": 1, "title": STRIKES, "keeper_note": f"顾三亲手敲三声钟，才算。\n做成以后：{SEEN}", "first_steps": STEPS, **changes}],
                       endings=[{"key": 1, "title": "钟响了", "outcome": "resolved", "epilogue": "钟响了。", "required_outcomes": [1], "required_clues": []}])


def _quiet(says: Any = None) -> LocalLLMService:
    return LocalLLMService(StandIn(3, says=says, picks=lambda key, choices: "不用掷" if key == "roll" else "否" if key == "hidden" else ""), enabled=True)


def _settled(session: SessionState) -> bool:
    return bool(keeper_confirmed_beat_ids(session))


def test_a_line_says_what_has_to_happen_and_how_one_can_tell() -> None:
    assert first_steps(STEPS) == [("让他想起等的是谁", ["小满", "红头绳"], ""), ("告诉他钟点", ["腊月初八", "五点"], "")]
    assert first_steps("- 拿到刀: 割网刀；斧头\n\n") == [("拿到刀", ["割网刀", "斧头"], "")] and first_steps("") == []


@pytest.mark.parametrize("wrong", ["让他想起等的是谁", "让他想起来：满", "：小满", "一：小满", "\n".join([STEPS] * 3)])
def test_a_line_without_the_words_helps_nobody(wrong: str) -> None:
    data = burnt_payload()
    data["keeper_outcomes"][0]["first_steps"] = wrong
    with pytest.raises(ValidationError, match="先要做到的事"):
        ScenarioAuthoringDraft.model_validate(data)


def test_the_editor_keeps_them_and_old_files_look_the_same(app) -> None:  # noqa: F811
    data = burnt_payload()
    assert "first_steps" not in ScenarioAuthoringDraft.model_validate(data).model_dump_json()
    data["keeper_outcomes"][0]["first_steps"] = STEPS
    authored = ScenarioAuthoringDraft.model_validate(data)
    fields = draft_form_values(authored)
    assert fields[f"result_{data['keeper_outcomes'][0]['key']}_first_steps"] == STEPS and parse_draft(fields) == authored
    page = app.post("/app/scenarios/import", files={"scenario_file": ("steps.json", authored.model_dump_json().encode(), "application/json")})
    assert page.status_code == 200 and "先要做到的事" in page.text and "让他想起等的是谁" in page.text


def test_he_does_not_strike_it_before_he_remembers(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _story(app), 2)
    table = _seat(app, session_id)
    llm = _quiet(lambda key, context: SEEN if key in {"林舟", "江宁", "after"} else "顾三把钟绳又攥紧了一点。")  # The model is in a hurry.
    first, second = (person.display_name for person in _saved(app, session_id).participants)
    now = _round(table, app, session_id, llm, {first: "我劝顾三敲三声钟：“你敲三声，水就退了。”", second: "我翻一翻旧账本。"})
    told = "\n".join(event.text for event in now.timeline)
    assert not _settled(now) and "还差一步：让他想起等的是谁。" in told and "井水翻上来" not in told
    now = _round(table, app, session_id, llm, {first: "我对顾三说：“你等的人叫小满，是你女儿。”"})
    beat = now.scenario.beats[-1]
    assert not _settled(now) and auto_table.still_to_do(now, beat) == ["告诉他钟点"]
    now = _round(table, app, session_id, llm, {first: "我劝顾三敲三声钟，喊腊月初八下午五点。"})
    assert _settled(now) and "井水翻上来" in "\n".join(event.text for event in now.timeline)


def test_people_may_puzzle_over_it_once(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _story(app), 1)
    table, llm = _seat(app, session_id, names=()), _quiet()
    me = _saved(app, session_id).participants[0].actor_id
    player = Seat(app, "林舟")
    hints = []
    for _ in range(2):
        for turn in ("before", "after"):
            for _ in range(20):
                if table.advance(session_id, llm).kind in {"players", "closed"}:
                    break
            if turn == "before":
                player.open(f"/app/sessions/{session_id}/investigator/{me}")
                player.press("/action", action_text="我劝顾三敲三声钟：“你敲三声，水就退了。”")
        now = _saved(app, session_id)
        hints.append(sum("还差一步：" in event.text for event in now.timeline))
    assert not _settled(now) and hints == [0, 1]


def test_a_name_called_out_somewhere_else_has_not_reached_him(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _story(app), 1)
    now = _round(_seat(app, session_id), app, session_id, _quiet(), {"林舟": "我喊了一声小满。"})
    beat = now.scenario.beats[-1]
    assert auto_table.still_to_do(now, beat) == ["告诉他钟点"] and auto_table.still_to_do(now, beat, "五点！") == []
    elsewhere = beat.model_copy(update={"keeper_outcome": beat.keeper_outcome.model_copy(update={"scene_id": now.scenario.scenes[1].scene_id})})
    assert auto_table.still_to_do(now, elsewhere) == ["让他想起等的是谁", "告诉他钟点"]
    anywhere = elsewhere.model_copy(update={"keeper_outcome": elsewhere.keeper_outcome.model_copy(update={"anywhere": True})})
    assert auto_table.still_to_do(now, anywhere) == ["告诉他钟点"]


def test_a_table_of_ai_players_is_not_stuck_for_good(app, monkeypatch) -> None:  # noqa: F811
    _, session_id = _open_table(app, _story(app), 2)
    table, llm = _seat(app, session_id), _quiet()
    now = _round(table, app, session_id, llm, {"林舟": "我翻一翻旧账本。"})
    sources = [action for action in now.authoritative_actions if action.source_type == "human_player"][-1:]
    offered = words.offers(now, sources, rolled=(), refused=(), public=True)
    offered.decisions[STRIKES] = now.scenario.beats[-1].beat_id
    for waited, done in ((PATIENCE, ""), (3 * PATIENCE, STRIKES)):
        monkeypatch.setattr(auto_table, "rounds_without_a_find", lambda session, waited=waited: waited)
        assert table._ready(now, sources, offered.decisions, STRIKES, pushed=True)[0] == done
        assert table._ready(now, sources, offered.decisions, STRIKES)[0] == "", "nobody who tries it too early is let through"


def test_the_keeper_sees_what_is_still_missing(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _story(app), 1)
    _round(_seat(app, session_id), app, session_id, _quiet(), {"林舟": "我喊了一声小满。"})
    keeper = app.get(f"/app/sessions/{session_id}/keeper").text
    assert "让他想起等的是谁（已经做到）" in keeper and "告诉他钟点（还没有）" in keeper


SMASH = "砸碎铜钟"


@pytest.mark.parametrize("said, is_it", [
    ("我抄起铜钟，砸在井沿的石头上：“钟碎了，谁也敲不响！”", True), ("我拿短斧砸钟。", True), ("我把铜钟往石碑上一摔。", True), ("我对着铜钟劈下去。", True),
    ("我把钟摔在地上，踩扁它。", True), ("我夺过钟，抡起来往桩子上砸。", True),
    ("我抓起铜钟，砸向顾三的脸。", False), ("我抢过顾三手里的钟槌，砸向他的脸。", False), ("我敲三声钟。", False), ("我喊他别砸钟。", False),
    ("我拿钟槌砸顾三的铜钟。", False), ("我拿钟槌把钟砸裂。", True), ("我说：“谁动这钟，我砸谁的手。”", False), ("我拿钟槌砸他的牌位。", False), ("我拿铜钟砸他的左脚，砸烂他抱钟的手。", False), ("我拦住他，不让他砸钟。", False)])
def test_to_smash_it_is_to_undo_it_and_to_beat_a_man_with_it_is_not(said: str, is_it: bool) -> None:
    assert undoes(said, SMASH) is is_it
    assert undoes("我把秤砸碎。", "把旧秤砸碎沉进河里") and not undoes("我砸开窗户。", "砸碎那面镜子")


def test_holding_his_hand_is_not_cutting_it_off() -> None:
    titles = ["剁下顾三的手去敲钟", "劝顾三敲三声钟", "砸碎铜钟"]
    assert words.settles_it("我按住顾三的手，逼他敲钟。", titles) != titles[0]
    assert words.settles_it("我抡起斧头，剁下顾三的手，拿它去敲钟。", titles) == titles[0]


@pytest.mark.parametrize("total, broken", [(5, True), (97, False)])
def test_what_is_under_his_arm_has_to_be_won_first(app, total: int, broken: bool) -> None:  # noqa: F811
    """A failed roll used to smash it all the same."""
    module = _own_module(app, clues=[BOOK], keeper_outcomes=[{"key": 1, "scene": 1, "title": SMASH, "keeper_note": "铜钟真的砸碎了。钟夹在顾三胳膊底下，先要弄到手：格斗或者妙手。\n做成以后：铜钟裂成三瓣。"}],
                         endings=[{"key": 1, "title": "钟碎了", "outcome": "failed", "epilogue": "钟碎了。", "required_outcomes": [1], "required_clues": []}])
    _, session_id = _open_table(app, module, 2)
    table = _seat(app, session_id)
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **_: roll_d100(target).model_copy(update={"total": total, "outcome": evaluate_d100_roll(total, target)}))
    deed = {"林舟": "我夺过铜钟，往井沿的石头上砸，砸碎它。"}
    now = _round(table, app, session_id, _quiet(), deed)
    assert "请林舟掷格斗" in "\n".join(event.text for event in now.timeline)
    assert _settled(now) is broken


def test_ai_players_are_shown_what_they_already_know(app) -> None:  # noqa: F811
    module = _story(app, title=STRIKES)
    _, session_id = _open_table(app, module, 1)
    table, llm = _seat(app, session_id), _quiet()
    now = _round(table, app, session_id, llm, {"林舟": "我喊了一声小满。"})
    me = now.participants[0].actor_id
    assert words.first_he_needs(now, STRIKES, [me]) == ("告诉他钟点", "")
    clue = now.scenario.clues[0]
    clue.text, clue.status, clue.visibility_scope = "钟是腊月初八敲停的。别的看不清。", ClueProgressState.SHARED_WITH_PARTY, VisibilityScope.PUBLIC
    assert words.first_he_needs(now, STRIKES, [me]) == ("告诉他钟点", "钟是腊月初八敲停的。")
    assert words.spare_action(now, me, []) == "我对顾三说：“钟是腊月初八敲停的。”"


def test_nobody_smashes_from_here_what_an_old_man_holds_elsewhere(app) -> None:  # noqa: F811
    module = _own_module(app, clues=[BOOK], npcs=[{"key": 1, "name": "顾三", "role": "磨坊主", "motive": "想知道真相。", "boundary": "没有。", "initial_scene": 1}],
                         keeper_outcomes=[{"key": 1, "scene": 1, "anywhere": True, "title": SMASH, "keeper_note": "铜钟真的砸碎了，在哪里砸都一样。钟夹在顾三胳膊底下，先要弄到手：格斗或者妙手。\n做成以后：铜钟裂成三瓣。"}],
                         endings=[{"key": 1, "title": "钟碎了", "outcome": "failed", "epilogue": "钟碎了。", "required_outcomes": [1], "required_clues": []}])
    _, session_id = _open_table(app, module, 2)
    table = _seat(app, session_id)
    here = _saved(app, session_id)
    beat = next(beat for beat in here.scenario.beats if beat.title == SMASH)
    assert not words.far_from_him(here, beat)

    def sent_to_the_cellar(session: SessionState) -> SessionState:
        for runtime in session.canonical_state.npc_runtime.values():
            runtime.active_scene_id = session.scenario.scenes[2].scene_id
        return session

    away = sent_to_the_cellar(_saved(app, session_id))
    assert words.far_from_him(away, beat) and words.not_here(away, "我抡起斧头，剁下顾三的右手。") and words.not_here(away, "我拿斧头去剁顾三的右手。")
    taken = _round(table, app, session_id, _quiet(), {"林舟": "我抢过顾三手里的铜钟，塞进包里。"})
    assert not _settled(taken) and not words.far_from_him(sent_to_the_cellar(taken), beat)


def test_what_comes_of_a_step_is_read_out_and_whoever_walks_in_is_there(app) -> None:  # noqa: F811
    comes = "顾三朝楼上喊了一声，小满从楼上走下来。"
    assert first_steps(f"让他想起等的是谁：小满、红头绳。{comes}") == [("让他想起等的是谁", ["小满", "红头绳"], comes)]
    person = {"role": "磨坊里的人", "motive": "想知道真相。", "boundary": "没有。"}
    module = _story(app, first_steps=f"让他想起等的是谁：小满、红头绳。{comes}\n告诉他钟点：腊月初八、五点",
                    npcs=[{**person, "key": 1, "name": "顾三", "initial_scene": 1}, {**person, "key": 2, "name": "小满", "initial_scene": 2}])
    _, session_id = _open_table(app, module, 1)
    table = _seat(app, session_id)
    told = lambda session: "\n".join(event.text for event in session.timeline)  # noqa: E731
    silent = _quiet(lambda who, context: "顾三嘴唇动了动，又咽回去了。")
    now = _round(table, app, session_id, silent, {"林舟": "我问顾三，小满是谁。"})
    boy = next(npc.npc_id for npc in now.scenario.npcs if npc.name == "小满")
    assert told(now).count(comes) == 1 and "咽回去" not in told(now)
    assert now.canonical_state.npc_runtime[boy].active_scene_id == now.current_scene.scene_id
    again = _round(table, app, session_id, _quiet(), {"林舟": "我又喊了一声小满。"})
    assert told(again).count(comes) == 1 and not _settled(again)


def test_one_misses_the_bell_and_the_other_has_it_rung(app) -> None:  # noqa: F811
    """Two big things in one round. That the first came to nothing used to swallow the second."""
    module = _own_module(app, clues=[BOOK], keeper_outcomes=[
        {"key": 1, "scene": 1, "title": STRIKES, "keeper_note": f"顾三亲手敲三声钟，才算。\n做成以后：{SEEN}", "first_steps": STEPS},
        {"key": 2, "scene": 1, "title": SMASH, "keeper_note": "铜钟真的砸碎了。钟夹在顾三胳膊底下，先要弄到手：格斗或者妙手。\n做成以后：铜钟裂成三瓣。"}],
        endings=[{"key": 1, "title": "钟响了", "outcome": "resolved", "epilogue": "钟响了。", "required_outcomes": [1], "required_clues": []},
                 {"key": 2, "title": "钟碎了", "outcome": "failed", "epilogue": "钟碎了。", "required_outcomes": [2], "required_clues": []}])
    _, session_id = _open_table(app, module, 2)
    table = _seat(app, session_id)
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **_: roll_d100(target).model_copy(update={"total": 97, "outcome": evaluate_d100_roll(97, target)}))
    _round(table, app, session_id, _quiet(), {"林舟": "我把红头绳递给顾三。", "江宁": "我告诉顾三，那是腊月初八，五点。"})
    now = _round(table, app, session_id, _quiet(), {"林舟": "我夺过铜钟，往井沿的石头上砸，砸碎它。", "江宁": "我对顾三说：“你亲手敲三声钟。”"})
    done = {beat.title for beat in now.scenario.beats if beat.beat_id in keeper_confirmed_beat_ids(now)}
    assert done == {STRIKES}


def test_he_is_where_they_find_him_and_a_footprint_is_not_print(app) -> None:  # noqa: F811
    _, session_id = _open_table(app, _story(app), 1)
    now = _saved(app, session_id)
    assert words.meets_them(now, "前厅里空着，没有顾三的影子。灯还亮着。", "前厅") == "灯还亮着。"
    assert words.nobody_speaks_for(["林舟"], ["顾三"], "林舟指着门口那串脚印：“绳子一头拴在桩上，割断它。”") != "林舟指着门口那串脚印：“绳子一头拴在桩上，割断它。”"


def test_the_drawer_is_not_the_salt_jar(app) -> None:  # noqa: F811
    def clue(key: int, title: str, way: str) -> dict[str, Any]:
        return {"key": key, "title": title, "text": f"{title}：这里写着一个日子。", "core_clue_flag": False, "primary_scene": 1, "primary_method": way}
    module = _own_module(app, clues=[clue(1, "记事的册子", "抽出抽屉里那半本小册子来看"), clue(2, "米缸里的印章", "解开柜台底下那只米缸的盖子，把手伸进米里去摸")],
                         keeper_outcomes=[{"key": 1, "scene": 1, "title": STRIKES, "keeper_note": "顾三亲手敲三声钟，才算。"}],
                         endings=[{"key": 1, "title": "钟响了", "outcome": "resolved", "epilogue": "钟响了。", "required_outcomes": [1], "required_clues": []}])
    _, session_id = _open_table(app, module, 1)
    now = _saved(app, session_id)
    offered = words.Offers(clues={one.title: one for one in now.scenario.clues}, ways={}, decisions={}, entering={}, rolls={})
    deed = "我拉开柜台旁边的抽屉，把那半本小册子抽出来，翻开看。"
    assert words.what_it_was(now, deed, "米缸里的印章", offered) == "记事的册子"
    del offered.clues["记事的册子"]
    assert words.what_it_was(now, deed, "米缸里的印章", offered) == ""
    assert words.what_it_was(now, "我把手伸进米缸里摸。", "米缸里的印章", offered) == words.what_it_was(now, "我看看柜台底下。", "米缸里的印章", offered) == "米缸里的印章"


def test_he_walks_in_even_if_it_is_all_over_in_the_same_breath(app) -> None:  # noqa: F811
    person = {"role": "磨坊里的人", "motive": "想知道真相。", "boundary": "没有。"}
    module = _story(app, first_steps="让他想起等的是谁：小满、红头绳。小满从楼上走下来。",
                    npcs=[{**person, "key": 1, "name": "顾三", "initial_scene": 1}, {**person, "key": 2, "name": "小满", "initial_scene": 2}])
    _, session_id = _open_table(app, module, 1)
    now = _round(_seat(app, session_id), app, session_id, _quiet(), {"林舟": "我把红头绳递给顾三，对他说：“你亲手敲三声钟。”"})
    boy = next(npc.npc_id for npc in now.scenario.npcs if npc.name == "小满")
    assert _settled(now) and now.canonical_state.npc_runtime[boy].active_scene_id == now.current_scene.scene_id


def test_what_is_about_to_be_read_out_is_not_told_first() -> None:
    line = "顾三转过脸，朝楼上喊了一声：“小满！”楼板一响，小满从楼上走下来，走到灯底下。"
    assert not words.before_its_time("顾三盯着他看了半天，忽然朝楼上喊了一声：“小满！”", line, most=.33)
    assert words.before_its_time("周叙蹲下去数那串脚印。", line, most=.33) == "周叙蹲下去数那串脚印。"


def test_what_has_been_given_back_is_in_nobodys_pocket() -> None:
    mates, people = ["林舟", "江宁"], ["顾三", "老顾"]
    grabs = ("江宁", "我抢过顾三手里的铜钟，塞进包里。", None)
    assert [(one.thing, one.by) for one in ledger([grabs], mates, people)] == [("铜钟", "江宁")]
    for gives in ("我把铜钟塞进顾三怀里。", "我把钟塞回老顾胳膊底下。"):
        assert not ledger([grabs, ("江宁", gives, None)], mates, people)
    assert not ledger([("江宁", "我拿钟槌敲三声，把钟塞进顾三怀里。", None)], mates, people), "he never had it"
    assert [(one.thing, one.by) for one in ledger([grabs, ("江宁", "我把铜钟递给林舟。", None)], mates, people)] == [("铜钟", "林舟")]
    assert hands_over("我从林舟手里接过铜钟，塞回顾三怀里。", [*mates, *people]) == ("顾三", "铜钟")
    assert hands_over("我把手放在顾三肩上。", people) == hands_over("我把登记联塞进口袋。", people) == ("", "")


def test_when_it_is_over_nobody_goes_back_to_his_old_lines(app) -> None:  # noqa: F811
    """“Another coal on the fire”, says the girl, and there is nothing left of her but wet clothes."""
    person = {"role": "磨坊里的人", "motive": "想知道真相。", "boundary": "没有。", "initial_scene": 1}
    seen = "顾三敲了三声钟，小满叫了一声爹，整个人塌下去，只剩一堆湿衣服。"
    module = _story(app, first_steps="", keeper_note=f"顾三亲手敲三声钟，才算。\n做成以后：{seen}",
                    npcs=[{**person, "key": 1, "name": "顾三"}, {**person, "key": 2, "name": "小满", "tells": "我冷，再添一块炭，井里黑，炉子是热的。"}])
    _, session_id = _open_table(app, module, 1)
    table = _seat(app, session_id)
    before = _saved(app, session_id)
    assert not words.what_became(before) and words.can_say(before, "我问小满冷不冷。", "小满")
    now = _round(table, app, session_id, _quiet(), {"林舟": "我对顾三说：“你亲手敲三声钟。”"})
    assert _settled(now) and words.what_became(now)["小满"] == seen
    after = _round(table, app, session_id, _quiet(lambda who, context: ""), {"林舟": "我问小满冷不冷，要不要再添一块炭。"})
    told = "\n".join(event.text for event in after.timeline if event.event_id not in {old.event_id for old in now.timeline})
    assert "再添一块炭，井里黑" not in told
