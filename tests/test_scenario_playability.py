"""Advice before the first evening: what makes a table stall, found without playing it."""
from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.routes.scenario_authoring import EXAMPLES
from coc_runner.api.scenario_form import draft_form_values
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.application.scenario_playability import playability
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.main import create_app
from coc_runner.config import Settings


def _said(**changes: Any) -> dict[str, str]:
    """The bathhouse with something changed: {“scenes.2.summary”: “…”}."""
    draft = read_bundled_draft("sixty-second-slippers.json").model_dump(mode="json")
    for path, value in changes.items():
        *way, last = path.split("__")
        place: Any = draft
        for step in way:
            place = place[int(step)] if step.isdigit() else place[step]
        place[last] = value
    return {advice.where: advice.what for advice in playability(ScenarioAuthoringDraft.model_validate(draft))}


@pytest.mark.parametrize("name", EXAMPLES.values())
def test_there_is_nothing_to_complain_about_in_our_own_stories(name: str) -> None:
    assert not playability(read_bundled_draft(name))


@pytest.mark.parametrize(("where", "what", "changes"), [
    ("男池", "值班员", {"scenes__2__summary": "池水放掉了一半，一根热水管从墙上穿过去，通向锅炉房。一位值班员靠着池沿打瞌睡。"}),
    ("邹玉梅", "只有 1 句", {"npcs__0__tells": "今晚卖了六十一张票。"}),
    ("霍大年", "没有一个时间", {"npcs__2__tells": "我是后来的。\n老水箱早就焊死了。\n去问孟铁山吧。"}),
    ("孟铁山、霍铁民", "都有“铁”", {"npcs__2__name": "霍铁民"}),
    ("二楼办公室", "没提到这样东西", {"scenes__4__summary": "日光灯一闪一闪，常顺正往搪瓷缸里倒水。窗外看得见锅炉房的烟囱，楼下有人咳嗽。", "clues__2__primary_method": "撬开保险箱"}),
    ("男池", "不知道下一步去哪", {"scenes__2__summary": "池水放掉了一半，水面还冒着热气。池沿上有一块用剩的肥皂，沾着黑色的泡沫。", "scenes__2__objective": "看看水。"}),
    ("二楼办公室", "太短", {"scenes__4__summary": "文件柜没关严，人事夹露着。"}),
    ("霍大年", "写进了底细", {"npcs__2__role": "锅炉工，知道常顺急着交班，没点人头就提前点了火"}),
    ("割开老水箱接他出来", "做成以后", {"keeper_outcomes__0__keeper_note": "有人动手停火、放水，割开检修口。"}),
    ("六十一张票", "亲口说的话", {"clues__0__title": "六十一张票", "clues__0__text": "邹玉梅说：“卖了六十一张，你们自己数。”"}),
    ("六十一张票", "没加引号", {"clues__0__title": "六十一张票", "clues__0__text": "邹玉梅说，卖了六十一张，你们自己数。"}),
    ("劝常顺说出实话", "先要做到的事", {"keeper_outcomes__0__title": "劝常顺说出实话", "keeper_outcomes__0__keeper_note": "先让他看见那双拖鞋，他才肯说。\n做成以后：他全说了。"}),
    ("真相大白", "动词开头", {"keeper_outcomes__0__title": "真相大白"}),
    ("开场", "哪一年", {"hook": "县工人浴室的售票员托人找到你们：今晚卖了六十一张票，湿拖鞋却是六十二双。"}),
    ("开场", "焦顺", {"hook": "1984 年冬至，县工人浴室。给你们开门的是焦顺，他压低了嗓子说：“里头有人咳嗽。”"}),
])
def test_what_would_make_an_evening_stall_is_pointed_out(where: str, what: str, changes: dict[str, Any]) -> None:
    told = _said(**changes)
    assert where in told and what in told[where], told


def test_a_letter_needs_no_entry_of_its_own() -> None:
    for hook in ("1984 年冬至，门房递来一封信，信上说：“救救我。”", "1984 年冬至，邹玉梅拦住你们说：“别进去。”", "1984 年冬至，有人喊：“水放不完了！”"):
        assert "开场" not in _said(hook=hook), hook


def test_a_story_without_a_choice_or_with_an_ending_nobody_reaches() -> None:
    draft = read_bundled_draft("sixty-second-slippers.json")
    for ending in draft.endings:
        ending.required_outcomes = []
        ending.required_timed_events = [1]
    draft.keeper_outcomes = []
    assert sum("要玩家来决定" in advice.what or "到点发生的事" in advice.what for advice in playability(draft)) == 2


def test_the_editor_gives_the_advice_and_never_stands_in_the_way(tmp_path) -> None:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'advice.db').as_posix()}"))) as client:
        assert "开团前看一眼" not in client.get("/app/scenarios/examples/sixty-second-slippers").text
        draft = read_bundled_draft("sixty-second-slippers.json")
        draft.npcs[0].tells = "今晚卖了六十一张票。"
        page = client.post("/app/scenarios/preview", data={"start_request_id": "a" * 32, **draft_form_values(draft)}, headers={"origin": "http://testserver"})
        assert page.status_code == 200 and "开团前看一眼（1 处）" in page.text and "只有 1 句" in page.text
