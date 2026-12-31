"""The local model at a D&D table: drafts for the DM alone, from this computer alone, and nothing changes until the DM sends it."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.config import Settings
from tests.dnd_party import Evening
from tests.test_keeper_nudges import Model

IDEAS = {"ideas": [{"happens": "酒馆的窗户一扇接一扇关上了，只剩镇长还站在告示前。", "leads_to": "钟楼", "roll": ""},
                   {"happens": "沙子底下渗出水来，慢慢聚成一个脚印。", "leads_to": "not_found_yet", "roll": "察觉：看清脚印朝哪走"}]}
REPLY = {"manner": "玛尔塔·霍恩，把钉子收进口袋", "line": "“先去钟楼看看。别的回来再问。”", "holding_back": "钟架的事不想提。"}


@pytest.fixture
def evening(tmp_path: Path) -> Iterator[Evening]:
    with Evening(Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}"), heroes="ready") as evening:
        evening.sit_down()
        evening.desk()
        evening.dm.press("/do/start")
        yield evening


def model(evening: Evening, answer: Any) -> Model:
    found = Model(answer)
    evening.app.state.local_llm_service = LocalLLMService(found, enabled=True)
    return found


def test_ideas_stay_with_the_dm_until_they_are_sent(evening: Evening) -> None:
    assert "/do/think" not in evening.desk().html  # no model, no button
    found, one = model(evening, IDEAS), evening.table().heroes[0]
    evening.seats[one.hero_id].open(f"{evening.base}/player/{one.hero_id}")
    evening.seats[one.hero_id].press("/do/act", text="我去看看广场的地面。")
    version = evening.table().version
    evening.desk()
    page = evening.dm.press("/do/think")
    assert "引向：钟楼" in page.html and "not_found_yet" not in page.html
    assert "窗户一扇接一扇关上了" in page.html and evening.table().version == version
    assert "窗户一扇接一扇关上了" not in evening.own(one.hero_id).html
    context = found.context()
    assert context["place"]["name"] == "石桥镇广场" and context["tried"] == ["我去看看广场的地面。"]
    assert {"钟楼"} <= {way["name"] for way in context["ways_on"]} and [person["name"] for person in context["people"]][0] == "玛尔塔·霍恩"
    assert not any(hero.name in found.prompts[-1] for hero in evening.table().heroes)  # unnamed people cannot be played
    evening.dm.press("/do/narrate", saying="改成你的话", text="窗户一扇接一扇关上了。")
    assert "窗户一扇接一扇关上了。" in evening.own(one.hero_id).html
    assert "慢慢聚成一个脚印" not in evening.desk().html  # the moment has passed


def test_a_person_answers_through_the_dm(evening: Evening) -> None:
    found, one = model(evening, REPLY), evening.table().heroes[0]
    evening.own(one.hero_id)
    evening.seats[one.hero_id].press("/do/act", text="钟架上次修是什么时候？")
    deed = evening.table().deeds[0]
    evening.desk()
    page = evening.dm.press("/do/speak-for", person="玛尔塔·霍恩", deed=deed.deed_id)
    assert "玛尔塔·霍恩把钉子收进口袋。“先去钟楼看看。别的回来再问。”" in page.html and "钟架的事不想提" in page.html and 'warn">小心' not in page.html
    assert found.context()["asked"] == "钟架上次修是什么时候？" and "没批那笔钱" in found.context()["you_are"]["about"]
    assert "钉子收进口袋" not in evening.own(one.hero_id).html
    evening.dm.press("/do/narrate", saying="改好再说")
    assert "钉子收进口袋" in evening.own(one.hero_id).html and not evening.table().deeds  # what was answered is no longer waiting


@pytest.mark.parametrize(("line", "slip"), [
    ("去年老葛请我修钟架，我没批那笔钱。", "玛尔塔·霍恩的底细"),
    ("绳子是割断的，刀口很齐，你们自己去看。", "还没查出来的"),
    ("问夏洛去。", "还没人听过的名字“夏洛”"),
])
def test_the_dm_is_warned_about_what_a_line_gives_away(evening: Evening, line: str, slip: str) -> None:
    model(evening, {**REPLY, "line": line})
    evening.desk()
    page = evening.dm.press("/do/speak-for", person="玛尔塔·霍恩", asked="那天晚上怎么了？")
    assert 'warn">小心' in page.html and slip in page.html


def test_only_the_dm_and_only_this_computer(evening: Evening) -> None:
    found, one = model(evening, IDEAS), evening.table().heroes[0].hero_id
    seat = evening.seats[one]
    for address in (f"{evening.base}/do/think", f"{evening.base}/player/{one}/do/think"):
        assert seat.browser.post(address, data={}, headers={"origin": "http://127.0.0.1:8765"}).status_code in {403, 404}
    assert found.prompts == []
    found.base_url = "https://external.invalid/v1"
    evening.desk()
    page = evening.dm.press("/do/think", expected=(409,))
    assert "要在这台电脑上" in page.html and found.prompts == []
    model(evening, "我不会写 JSON。")
    evening.desk()
    assert "这次没想出能用的主意" in evening.dm.press("/do/think", expected=(409,)).said
