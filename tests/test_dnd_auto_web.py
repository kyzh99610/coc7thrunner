"""The switch for the local AI on the D&D pages, and what the people at the table see of it."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
import time

import pytest

from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.config import Settings
from tests.dnd_party import Evening
from tests.test_auto_table import StandIn


@pytest.fixture
def evening(tmp_path: Path) -> Iterator[Evening]:
    with Evening(Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}")) as evening:
        _model(evening)
        yield evening


def _model(evening: Evening) -> None:
    evening.app.state.local_llm_service = LocalLLMService(StandIn(4), enabled=True)


def _said(evening: Evening) -> int:
    return sum(one.kind == "say" for one in evening.table().log)


def _until(happened: Callable[[], object], seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not happened():
        assert time.monotonic() < end, "nothing happened"
        time.sleep(0.05)


def test_alone_with_the_ai(evening: Evening) -> None:
    """One person, one AI hero, an AI at the head of the table. Nobody has to touch the desk again."""
    evening.sit_down()
    _model(evening)  # Every browser that joins starts the program's own model again.
    me, other = (hero.hero_id for hero in evening.table().heroes)
    evening.desk()
    desk = evening.dm.press("/do/sit", ai_keeper=True, ai_seat_2="careful")
    assert "AI 在主持" in desk.said and "由 AI 来玩" in desk.said
    assert [hero.made for hero in evening.table().heroes] == [False, True], "an AI seat comes with a finished card; a person makes their own"
    evening.app.state.dnd.change(evening.table_id, lambda play: play.seat_card(me, play.table.hero(other).model_copy(update={"name": "阿岚的人"})), label="人物卡")
    evening.desk()
    page = evening.dm.press("/do/start")
    assert page.url.split("?")[0].endswith(f"/player/{me}"), "the desk would give the story away"
    assert "这一桌由 AI 主持" in page.said
    _until(lambda: evening.app.state.dnd_auto.status(evening.table_id).waiting)
    before = evening.table().version
    evening.own(me)
    evening.seats[me].press("/do/act", text="我推开门，往里看。")
    evening.own(me)
    _until(lambda: evening.table().version > before + 1 and evening.app.state.dnd_auto.status(evening.table_id).waiting)
    assert any(one.kind == "say" for one in evening.table().log[-12:])
    assert "由 AI 来玩" in evening.own(me).said


def test_only_the_desk_has_the_switch(evening: Evening) -> None:
    evening.sit_down()
    hero = evening.table().heroes[0].hero_id
    answer = evening.seats[hero].browser.post(f"{evening.base}/do/sit", data={"ai_keeper": "yes"}, headers={"origin": "http://192.168.1.5:8765"}, follow_redirects=False)
    assert answer.status_code >= 400 and evening.table().auto is None
    assert "/do/sit" not in evening.own(hero).html


def test_a_table_of_ai_goes_as_far_as_it_is_told(evening: Evening) -> None:
    evening.desk()
    evening.dm.press("/do/sit", ai_keeper=True, ai_seat_1="blunt", ai_seat_2="any")
    runner = evening.app.state.dnd_auto
    evening.dm.press("/do/start")
    evening.desk()
    assert not runner.status(evening.table_id).running, "a table nobody plays at waits for a press"
    evening.dm.press("/do/run", button="1")
    _until(lambda: not runner.status(evening.table_id).running)
    after_one = _said(evening)
    assert after_one
    evening.desk()
    evening.dm.press("/do/run", button="end")
    _until(lambda: _said(evening) > after_one + 2)
    evening.desk()
    if runner.status(evening.table_id).running:
        evening.dm.press("/do/run", button="stop")
        _until(lambda: not runner.status(evening.table_id).running)
    told = evening.table().version
    time.sleep(0.5)
    assert evening.table().version == told, "stopped is stopped"
    evening.desk()
    evening.dm.press("/do/sit", ai_keeper=False, ai_seat_1="", ai_seat_2="")
    assert evening.table().auto is None


def test_without_a_model_the_switch_says_where_to_get_one(evening: Evening) -> None:
    evening.app.state.local_llm_service = LocalLLMService(None, enabled=False)
    page = evening.desk()
    assert "先打开本地 AI" in page.said and "/do/sit" not in page.html
