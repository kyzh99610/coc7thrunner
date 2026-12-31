"""What the DM keeps behind the screen stays there: no page, address or update a player can open gives it away."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.dnd.player_actions import PLAYER_ACTIONS
from coc_runner.api import lan_investigator_access
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.dnd.models import Exit, FoeGroup, Person, Reward, SceneCheck
from coc_runner.dnd.play import Play
from coc_runner.dnd.view import view_for
from coc_runner.main import create_app
from tests.dnd_party import Evening, Loaded, falls, fighter, room, wizard

#: Every one of these words is written somewhere only the DM may look, or only the other player.
MARK = "机密"


def _prepare(play: Play) -> None:
    """A table where everything that can be secret says so."""
    table, story = play.table, play.table.adventure
    one, two = table.heroes
    story.notes, table.dm_notes = f"{MARK}真相", f"{MARK}主持笔记"
    story.people = [Person(name=f"{MARK}人物", about=f"{MARK}来历")]
    scene = table.scene
    scene.notes, scene.fight_note = f"{MARK}场景说明", f"{MARK}打法"
    scene.checks = [SceneCheck(check_id="check-secret", what="perception", dc=17, when=f"{MARK}时机", passed=f"{MARK}过了", failed=f"{MARK}没过")]
    scene.foes, scene.rewards, scene.exits = [FoeGroup(kind="哥布林")], [Reward(where=f"{MARK}地点", items=[f"{MARK}宝物"])], [Exit(to=scene.scene_id, how=f"{MARK}路")]
    two.notes, two.story, two.look = f"{MARK}别人的笔记", f"{MARK}别人的背景", "一件灰斗篷"
    play.dice = Loaded(*[9] * 60)  # type: ignore[assignment]
    play.bring("哥布林", 1)
    seen, = table.foes
    seen.max_hp, seen.hp, seen.ac = 347, 211, 29
    play.bring("兽人", 1, hidden=True)
    hidden = table.foes[1]
    play.change_foe(hidden.foe_id, name=f"{MARK}伏兵", ac=13, max_hp=90, hp=80)
    play.adjust(hidden.who, "hurt", "3")
    play.adjust(hidden.who, "heal", "1")
    play.adjust(hidden.who, "temp", "2")
    play.set_condition(hidden.who, "中毒")
    play.narrate(f"{MARK}只说给另一个人", only=[two.who])
    play.declare(two.who, f"{MARK}私下说的", private=True)
    play.declare(two.who, "大声说的")
    play.throw("1d20", secret=True)
    play.quiet_check([one.who, two.who], "insight", 17)
    play.ask([one.who], what="perception", dc=17, reason="听听动静", check_id="check-secret")
    play.answer(table.asks[0].ask_id)
    play.ask([one.who], what="stealth", dc=17, tell=False)
    play.answer(table.asks[0].ask_id)
    play.start_fight(surprised=[hidden.who])
    play.roll_for_the_rest()
    play.foe_attack(seen.foe_id, 0, [one.who])
    play.ask([one.who], what="con", kind="save", dc=17, dice="3d6", condition="麻痹", check_id="check-secret")
    while table.fight.current != one.who:
        play.next_turn()


def _numbers(text: str) -> set[str]:
    """Whole numbers. Ids are random letters and digits, so three digits in a row may turn up inside one."""
    return set(re.findall(r"(?<![0-9A-Za-z_])\d+(?![0-9A-Za-z_])", text))


def test_the_view_a_player_gets_holds_none_of_it() -> None:
    play = room(fighter(), wizard())
    _prepare(play)
    view = view_for(play.table, "hero-布琳")
    everything = repr(asdict(view)) + view.me.model_dump_json()
    assert MARK not in everything and "17" not in "".join(one.text for one in view.log if "DC" in one.text)
    assert not _numbers(everything) & {"347", "211"}
    assert [(one.name, one.state) for one in view.foes] == [("哥布林", "受了伤")]
    assert [one.name for one in view.fight.order if one.name not in {"布琳", "伊文"}] == ["哥布林"]
    assert [(one.kind, one.dc, one.dice, one.condition, one.check_id) for one in view.asks] == [("save", None, "", "", "")]
    unsaid = next(one for one in view.log if "隐匿" in one.text)
    assert unsaid.good is None, "the DM did not want to say how that one went"
    assert MARK in repr(asdict(view_for(play.table, "hero-伊文")))


def test_a_hidden_foe_that_falls_or_acts_shows_itself_only_when_it_should() -> None:
    play = room(fighter())
    foe = play.bring("兽人", hidden=True)[0]
    play.adjust(foe.who, "hurt", "99")
    assert not view_for(play.table, "hero-布琳").foes and "兽人" not in repr(view_for(play.table, "hero-布琳").log)
    other = play.bring("狼", hidden=True)[0]
    falls(play, 2)
    play.foe_attack(other.foe_id, 0, ["hero-布琳"])
    assert [one.name for one in view_for(play.table, "hero-布琳").foes] == ["狼"]


@pytest.fixture
def evening(tmp_path: Path) -> Iterator[Evening]:
    data = tmp_path / "local-data"
    data.mkdir()
    with Evening(Settings(db_url=f"sqlite:///{(data / 'campaigns.sqlite').as_posix()}"), heroes="ready") as evening:
        evening.sit_down()
        evening.desk()
        evening.dm.press("/do/start")
        evening.app.state.dnd.change(evening.table_id, _prepare, label="准备")
        yield evening


def test_no_page_of_a_player_holds_any_of_it(evening: Evening) -> None:
    one, two = evening.table().heroes
    secret = ",".join(entry.entry_id for entry in evening.table().log if entry.only is not None or MARK in entry.dm_text)
    assert secret
    seat = evening.seats[one.hero_id]
    for path in ("", "/recap", f"?rolled={secret}", "/changes?since=1"):
        page = seat.browser.get(f"{evening.base}/player/{one.hero_id}{path}")
        assert page.status_code == 200 and MARK not in page.text and "DC 17" not in page.text and "347" not in _numbers(page.text), path
    assert MARK in evening.desk().text and MARK in evening.own(two.hero_id).text


def test_a_result_shown_to_a_player_names_nothing_else_that_happened(evening: Evening) -> None:
    one, _ = evening.table().heroes
    evening.own(one.hero_id)
    hidden = next(foe for foe in evening.table().foes if foe.hidden)
    page = evening.seats[one.hero_id].press("/do/end-turn")
    assert hidden.name not in page.html and hidden.foe_id not in page.html + page.url


def test_everybody_opens_only_their_own_doors(evening: Evening) -> None:
    one, two = evening.table().heroes
    browser = evening.seats[one.hero_id].browser
    evening.own(one.hero_id)
    shut = ["", "/steps", "/adventure", "/adventure.json", "/access", "/access/entrance", "/recap", "/changes?since=0", f"/player/{two.hero_id}", f"/player/{two.hero_id}/recap",
            f"/player/{two.hero_id}/changes?since=0"]
    for path in shut:
        answer = browser.get(evening.base + path, follow_redirects=False)
        assert answer.status_code in {303, 401, 403, 404} and MARK not in answer.text, path
    before = evening.table()
    for path in ("/do/narrate", "/do/undo", "/do/delete", "/do/finish", "/access/rotate", "/import-card", f"/player/{two.hero_id}/do/act", f"/player/{two.hero_id}/do/notes"):
        answer = browser.post(evening.base + path, data={"text": "我来主持", "title": "完", "expected_version": before.version}, headers={"origin": "http://127.0.0.1:8765"},
                              follow_redirects=False)
        assert answer.status_code in {303, 401, 403, 404}, path
    assert evening.table() == before
    stranger = TestClient(evening.app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 42001))
    for path in ["", f"/player/{one.hero_id}", "/steps"]:
        assert MARK not in stranger.get(evening.base + path).text and "布琳" not in stranger.get(evening.base + path).text, path


def test_another_site_cannot_press_the_buttons(evening: Evening) -> None:
    one, _ = evening.table().heroes
    before = evening.table()
    evening.own(one.hero_id), evening.desk()
    for seat, path in ((evening.seats[one.hero_id], f"/player/{one.hero_id}/do/act"), (evening.dm, "/do/narrate")):
        for headers in ({"origin": "http://evil.test"}, {}, {"origin": "null"}):
            assert seat.browser.post(evening.base + path, data={"text": "嘿"}, headers=headers, follow_redirects=False).status_code == 403
    assert evening.table() == before


def test_the_entrance_for_phones_lets_through_what_the_players_page_offers_and_no_more(evening: Evening) -> None:
    assert lan_investigator_access._DND_FORM_NAMES == {f"do/{name}" for name in PLAYER_ACTIONS}
    one, two = evening.table().heroes
    host = "192.168.24.8"
    origin = f"https://{host}:8443"
    guests = create_app(evening.settings, investigator_guest=LanInvestigatorAccess(evening.table_id, host, 8443))
    with TestClient(guests, base_url=origin, client=("192.168.24.15", 42000)) as phone:
        assert phone.get(f"{evening.base}/join").status_code == 200
        keeper_code = evening.app.state.session_role_access.code_for(evening.table_id, "keeper")
        assert phone.post(f"{evening.base}/join", data={"code": keeper_code}, headers={"origin": origin}, follow_redirects=False).status_code != 303
        phone.get(f"{evening.base}/join")
        entered = phone.post(f"{evening.base}/join", data={"code": evening.codes[one.hero_id]}, headers={"origin": origin}, follow_redirects=False)
        own = f"{evening.base}/player/{one.hero_id}"
        assert entered.status_code == 303 and entered.headers["location"] == own
        page = phone.get(own)
        assert page.status_code == 200 and MARK not in page.text
        said = phone.post(f"{own}/do/act", data={"text": "我从手机上说话"}, headers={"origin": origin}, follow_redirects=False)
        assert said.status_code == 303 and evening.table().deeds[-1].text == "我从手机上说话"
        for path in ("/app", "/app/sessions", "/app/setup", "/app/dnd/new", "/app/open", evening.base, f"{evening.base}/steps", f"{evening.base}/access", f"{evening.base}/adventure.json",
                     f"{evening.base}/player/{two.hero_id}", "/docs", "/openapi.json"):
            answer = phone.get(path, follow_redirects=False)
            assert answer.status_code in {303, 401, 403, 404} and MARK not in answer.text, path
        for path in (f"{evening.base}/do/narrate", f"{evening.base}/import-card", f"{own}/do/narrate", f"{own}/do/undo", "/app/dnd/new"):
            assert phone.post(path, data={"text": "嘿"}, headers={"origin": origin}, follow_redirects=False).status_code in {401, 403, 404}, path
        assert phone.post(f"{own}/do/notes", data={"notes": "长" * 20000}, headers={"origin": origin}, follow_redirects=False).status_code in {400, 403, 413}
