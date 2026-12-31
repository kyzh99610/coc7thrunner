"""What every page carries for its look and its shortcuts: which game it is, how much it shows, and the desk with its binder."""
from __future__ import annotations

import re

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.web_app_assets import STYLE_FILES, static_text
from coc_runner.api.web_app_layout import PageTab, render_desk
from coc_runner.api.web_scene_brief import render_scene_brief
from coc_runner.table_address import game_at
from tests.table import Page
from tests.test_keeper_supervised_clue_discovery_resolution import _start_session


@pytest.mark.parametrize(("path", "game"), [
    ("/app/dnd/new", "dnd"), ("/app/dnd/dnd-1/player/hero-1", "dnd"), ("/app/setup", "coc"), ("/app/sessions/one/keeper", "coc"),
    ("/app/sessions", ""), ("/app/join", ""), ("/app/knowledge", ""),
])
def test_a_page_knows_which_game_it_belongs_to(path: str, game: str) -> None:
    assert game_at(path) == game


def test_the_front_page_offers_both_games_on_their_own_cards(client: TestClient) -> None:
    for path, game in (("/app/setup", "coc"), ("/app/dnd/new", "dnd")):
        html = client.get(path).text
        assert re.search(r'<html[^>]* data-game="(\w*)"', html)[1] == game
        assert re.findall(r'class="home-action( primary)?" data-game="(\w+)"', html) == [(" primary" if one == game else "", one) for one in ("coc", "dnd")]


def test_a_desk_has_the_story_beside_a_binder_and_works_without_a_script() -> None:
    html = render_desk("<h1>题</h1>", PageTab("now", "现在", "<p>正在发生</p>", 2, icon="now"), [
        PageTab("one", "甲", "<p>甲的内容</p>", icon="dice"), PageTab("two", "乙", "<p>乙的内容</p>", full_title="乙的全名"),
    ], group_id="desk", label="桌子", default="one", finder=True)
    page = Page(html)
    assert not page.problems()
    assert [href for href, _ in page.links] == ["#now", "#one", "#two"], "a tab is a plain link to its panel"
    assert "正在发生" in html.split('class="desk-dock"')[0] and "甲的内容" in html.split('class="desk-dock"')[1]
    assert 'aria-label="乙的全名"' in html and "data-finder" in html
    assert "hidden" not in html, "only the script may put a panel away"


def _scenario() -> dict:
    def clue(name: str, status: str, **more) -> dict:  # type: ignore[no-untyped-def]
        return {"clue_id": name, "title": f"线索{name}", "text": f"内容{name}", "status": status, "alternate_paths": [f"怎么找{name}"], **more}

    return {
        "current_scene": {"scene_id": "dock", "title": "码头"},
        "scenario": {
            "scenes": [{"scene_id": "dock", "summary": "潮水<正退>。", "keeper_notes": ["别说破。"], "linked_clue_ids": ["a", "b"]}, {"scene_id": "inn", "summary": "旅店。"}],
            "clues": [clue("a", "undiscovered", core_clue_flag=True), clue("b", "shared_with_party"), clue("c", "undiscovered")],
            "npcs": [{"npc_id": "n1", "name": "周伯"}, {"npc_id": "n2", "name": "阿岚"}, {"npc_id": "n3", "name": "沈青"}]},
        "canonical_state": {"npc_runtime": {
            "n1": {"present_in_scene": True, "active_scene_id": "dock"}, "n2": {"present_in_scene": True, "active_scene_id": "inn"}, "n3": {"present_in_scene": False}}},
    }


def test_the_scene_brief_has_this_place_and_no_other() -> None:
    html = render_scene_brief(_scenario())
    assert "潮水&lt;正退&gt;。" in html and "别说破。" in html and "旅店" not in html
    assert "线索a" in html and "核心" in html and "怎么找a" in html
    assert "大家都知道" in html and "怎么找b" not in html, "a found clue needs no way to find it"
    assert "线索c" not in html
    assert [text for _, text in Page(html).links] == ["公开", "周伯"]


def test_the_words_to_read_out_go_into_the_box_only_while_there_is_one() -> None:
    assert not Page(render_scene_brief(_scenario() | {"status": "planned"})).puts
    assert Page(render_scene_brief(_scenario() | {"status": "active"})).puts == {"keeper-narration-text"}


def test_a_place_that_is_not_in_the_story_has_no_brief() -> None:
    assert render_scene_brief({"current_scene": {"scene_id": "elsewhere"}, "scenario": {"scenes": []}}) == ""


def test_a_keepers_shortcuts_lead_to_forms_that_take_them(client: TestClient) -> None:
    sid = _start_session(client)
    page = Page(client.get(f"/app/sessions/{sid}/keeper").text)
    assert not page.problems()
    assert [values for href, values in page.fills if href == "#keeper-check-call"] == [
        {"call_actor__investigator-1": "true"}, {"call_actor__investigator-2": "true"}]
    assert "keeper-narration-text" in page.ids
    assert not Page(client.get(f"/app/sessions/{sid}").text).problems(), "the same cards stand on the lobby, where those forms are not"


def test_what_is_put_away_at_the_simple_level_is_still_on_the_page(client: TestClient) -> None:
    sid = _start_session(client)
    html = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'class="keeper-tool fuller"' in html and 'class="nav-link fuller"' in html and "data-toggle-detail" in html
    assert '[data-detail="simple"] .fuller:not(.shown)' in static_text(*STYLE_FILES)
    own = client.get(f"/app/sessions/{sid}/recap").text
    assert re.search(r'class="nav-link active" href="[^"]*/recap"', own), "one's own page is never put away"


def test_a_name_in_the_turn_order_can_be_picked_as_the_target(client: TestClient) -> None:
    from tests.test_keeper_supervised_melee_weapons import _start_session as start_melee

    sid, _ = start_melee(client)
    html = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    targets = re.search(r'<select name="target_npc_id"[^>]* data-aims>(.*?)</select>', html, re.S)[1]
    offered = {value for value in re.findall(r'<option value="([^"]+)"', targets)}
    assert offered and offered <= set(re.findall(r'<li data-aim="([^"]+)"', html))
