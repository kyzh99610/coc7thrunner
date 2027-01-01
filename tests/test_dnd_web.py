"""The D&D pages as people use them: opening a table, making cards, preparing the story, and what happens when something goes wrong."""
from __future__ import annotations

from collections.abc import Iterator
from html import unescape
import json
from pathlib import Path
import re
import sqlite3

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.dnd.desk_actions import DESK_ACTIONS
from coc_runner.api.dnd.player_actions import PLAYER_ACTIONS
from coc_runner.config import Settings
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.cards import level_up
from coc_runner.dnd.models import Chance, Shape
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import CREDITS
from tests.dnd_party import Evening
from tests.table import Page

ORIGIN = {"origin": "http://127.0.0.1:8765"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}")


@pytest.fixture
def evening(settings: Settings) -> Iterator[Evening]:
    """Two players with ready-made heroes, already playing."""
    with Evening(settings, heroes="ready") as evening:
        evening.sit_down()
        evening.desk()
        evening.dm.press("/do/start")
        yield evening


def _change(evening: Evening, act) -> None:  # type: ignore[no-untyped-def]
    evening.app.state.dnd.change(evening.table_id, act, label="准备")


def _offered(page: Page) -> set[str]:
    addresses = [form.action for form in page.forms] + [button.kind for form in page.forms for button in form.buttons if button.kind.startswith("/")]
    return {found[1] for one in addresses if (found := re.search(r"/do/([a-z-]+)$", one))}


# ---------------------------------------------------------------- before the game
def test_every_button_that_exists_can_be_found_on_some_page(settings: Settings) -> None:
    with Evening(settings) as evening:
        first, second = evening.sit_down()
        dm, player = _offered(evening.desk()) | _offered(evening.dm.open(f"{evening.base}/adventure")), _offered(first.page)
        assert player == {"make", "ready"}
        first.press("/do/ready", saying="伊文")
        second.press("/do/make", name="阿岚", calling="圣武士", people="人类")
        player |= _offered(first.page)
        dm |= _offered(evening.desk())
        evening.dm.press("/do/start")
        one, two = (hero.hero_id for hero in evening.table().heroes)

        def prepare(play: Play) -> None:
            play.go_to("tower")
            wizard, paladin = play.table.heroes
            wizard.concentrating, wizard.owed_levels, wizard.hp, play.table.short_rest = "祝福术", 1, 3, True
            level_up(paladin, 5)
            play.declare(one, "看看")
            play.ask([one], what="perception", check_id=play.table.scene.checks[0].check_id)
            play.answer(play.table.asks[0].ask_id)
            play.ask([one, two], what="stealth")

        _change(evening, prepare)
        dm |= _offered(evening.desk())
        player |= _offered(evening.own(one)) | _offered(evening.own(two))

        def market(play: Play) -> None:
            play.open_shop(True)
            play.give(one, items=["短剑"], gold=20)
            play.hand_over(two, play.table.heroes[1].items[0].item_id, "stash")
            play.share_money(one, 1000)

        _change(evening, market)
        dm |= _offered(evening.desk())
        player |= _offered(evening.own(one))

        def fight(play: Play) -> None:
            play.table.asks = []
            play.bring("土匪", 3)
            play.start_fight()
            play.lay_ground()
            wolf = BESTIARY["狼"]
            play.table.heroes[1].shape = Shape(name=wolf.name, hp=wolf.hp, max_hp=wolf.hp, scores=wolf.scores, attacks=wolf.attacks)

        _change(evening, fight)
        dm |= _offered(evening.desk())
        _change(evening, lambda play: play.roll_for_the_rest())
        for _ in evening.table().fight.order:  # once around the table
            _change(evening, lambda play: setattr(play.table.fight, "chances", [Chance(foe_id=play.table.foes[0].foe_id, hero_id=one)]))
            dm |= _offered(evening.desk())
            player |= _offered(evening.own(one)) | _offered(evening.own(two))
            evening.dm.press("/do/next")
        _change(evening, lambda play: (play.adjust(one, "hurt", "3"), play.adjust(two, "hurt", "99"),
                                       play.adjust(play.table.foes[1].who, "hurt", "99")))
        dm |= _offered(evening.desk())

        def after(play: Play) -> None:
            play.adjust(play.table.foes[0].who, "hurt", "99")
            play.end_fight()
            assert play.table.heroes[0].fate == "dying"

        _change(evening, after)
        dm |= _offered(evening.desk())
        _change(evening, lambda play: play.finish("散了", "大家回家。"))
        dm |= _offered(evening.desk()) | _offered(evening.dm.open(f"{evening.base}/steps"))
        assert player == set(PLAYER_ACTIONS)
        assert dm == set(DESK_ACTIONS) | {"undo", "go-back", "delete"}


def test_heroes_are_made_with_the_three_ways_to_get_scores(settings: Settings) -> None:
    with Evening(settings, ("阿岚", "小周", "老白"), edition="2024", level=3) as evening:
        one, two, three = evening.sit_down()
        one.press("/do/make", name="罗安", calling="法师", people="精灵", background="贤者")
        two.press("/do/make", name="石头", calling="野蛮人", people="矮人", scores="roll")
        assert "掷出的属性" in evening.table().log[-1].text
        own = {f"score_{key}": value for key, value in zip(("str", "dex", "con", "int", "wis", "cha"), (9, 15, 12, 10, 13, 14), strict=True)}
        three.press("/do/make", name="<b>影子</b>", calling="游荡者", people="半身人", scores="own", **own)
        heroes = evening.table().heroes
        assert [(hero.player, hero.name, hero.level) for hero in heroes] == [("阿岚", "罗安", 3), ("小周", "石头", 3), ("老白", "<b>影子</b>", 3)]
        assert heroes[2].scores == {"str": 9, "dex": 17, "con": 13, "int": 10, "wis": 13, "cha": 14}, "two points where a rogue needs them, one for health"
        assert "<b>影子</b>" not in evening.desk().html and "&lt;b&gt;影子" in evening.dm.page.html
        three.press("/do/remake")
        three.press("/do/ready", saying="小砂")
        assert evening.table().heroes[2].name == "小砂" and evening.table().heroes[2].player == "老白" and evening.table().heroes[2].level == 3
        assert not three.page.has("/do/make")


def test_a_table_needs_a_player_and_says_so_without_losing_what_was_typed(settings: Settings) -> None:
    with Evening(settings) as evening:
        evening.dm.open("/app/dnd/new")
        form = evening.dm.page.form("/app/dnd/new")
        sent = {**form.filled(player_1="阿岚"), "player_1": " ", "title": "周五晚上"}
        answer = evening.dm.browser.post("/app/dnd/new", data=sent, headers=ORIGIN)
        assert answer.status_code == 422 and "至少写一位玩家的名字" in answer.text and "周五晚上" in answer.text
        for level in ("0", "21", "三"):
            assert evening.dm.browser.post("/app/dnd/new", data={**sent, "player_1": "阿岚", "level": level}, headers=ORIGIN).status_code == 422
        assert len(evening.app.state.dnd.tables.list()) == 1


def test_pressing_open_twice_opens_one_table(settings: Settings) -> None:
    with Evening(settings) as evening:
        form = evening.dm.open("/app/dnd/new").form("/app/dnd/new")
        sent = form.filled(player_1="阿岚")
        addresses = {str(evening.dm.browser.post("/app/dnd/new", data=sent, headers=ORIGIN).url) for _ in range(2)}
        assert len(addresses) == 1 and len(evening.app.state.dnd.tables.list()) == 2


def test_the_story_can_be_written_from_nothing_taken_along_and_played_again(settings: Settings) -> None:
    with Evening(settings, adventure="blank", title="自己写的") as evening:
        dm, path = evening.dm, f"{evening.base}/adventure"
        dm.open(path)
        dm.press("/do/story", hook="村口的井干了。", notes="井底住着一只巨蛙。")
        dm.press("/do/person", name="村长", about="知道井里有东西，不好意思说。", tells="井水这几天是甜的。\n\n 打水的绳子昨天换过。 ")
        assert evening.table().adventure.people[0].tells == ["井水这几天是甜的。", "打水的绳子昨天换过。"]
        dm.press("/do/scene-add", title="井底", read_aloud="又黑又湿。")
        first, well = evening.table().adventure.scenes
        dm.press("/do/scene", having=["title"], saying="", title="村口", read_aloud="井边围着人。", notes="问谁都说不知道。")
        dm.press("/do/scene-check", what="perception", dc=12, when="往井里看", passed="有两只眼睛。")
        dm.press("/do/scene-exit", to=well.scene_id, how="顺着绳子下去")
        well_form = lambda ending: next(one for one in dm.page.forms if one.action.endswith(ending)
                                        and any(field.name == "scene_id" and field.value == well.scene_id for field in one.controls))
        dm.send(well_form("/do/scene-foe"), kind="巨蛙", base=1)
        dm.send(well_form("/do/scene-reward"), where="石头缝", items="铜镜、旧靴子", gold=12)
        story = evening.table().adventure
        assert [(one.title, len(one.checks), len(one.foes), len(one.rewards), len(one.exits)) for one in story.scenes] == [("村口", 1, 0, 0, 1), ("井底", 0, 1, 1, 1)]
        saved = dm.browser.get(f"{evening.base}/adventure.json")
        assert saved.headers["content-disposition"].startswith("attachment") and json.loads(saved.content)["adventure"]["hook"] == "村口的井干了。"

        opened = dm.browser.post("/app/dnd/new/file", data={"players": "阿岚、小周", "level": "2", "request_id": "f" * 32}, headers=ORIGIN,
                                 files={"file": ("井.json", saved.content, "application/json")})
        other = evening.app.state.dnd.table(re.search(r"dnd-[0-9a-f]{32}", str(opened.url))[0])
        assert opened.status_code == 200 and other.adventure == story and [hero.player for hero in other.heroes] == ["阿岚", "小周"] and other.heroes[0].level == 2
        for content in (b"", b"{}", "乱写".encode()):
            refused = dm.browser.post("/app/dnd/new/file", data={"players": "阿岚", "level": "1"}, headers=ORIGIN, files={"file": ("井.json", content, "application/json")})
            assert refused.status_code == 422 and "文件" in refused.text and "{&#x27;" not in refused.text

        dm.open(f"/app/dnd/new?again={evening.table_id}")
        dm.press("/app/dnd/new", player_1="老白")
        again = evening.app.state.dnd.table(re.search(r"dnd-[0-9a-f]{32}", dm.page.url)[0])
        assert again.adventure == story and [hero.player for hero in again.heroes] == ["老白"]


# ---------------------------------------------------------------- at the table
def test_a_refusal_keeps_the_page_and_says_why(evening: Evening) -> None:
    before = evening.table()
    evening.desk()
    page = evening.dm.press("/do/throw", dice="三颗骰子", expected=(409,))
    assert "看不懂" in page.text and page.has("/do/narrate") and evening.table() == before
    hero = before.heroes[0].hero_id
    own = evening.seats[hero]
    evening.own(hero)
    answer = own.browser.post(f"{evening.base}/player/{hero}/do/attack", data={"attack_id": "attack-x", "target": "foe-x"}, headers=ORIGIN)
    assert answer.status_code == 409 and "先选用什么打" in answer.text
    assert own.browser.post(f"{evening.base}/player/{hero}/do/fly", data={}, headers=ORIGIN).status_code in {403, 404}
    assert evening.dm.browser.post(f"{evening.base}/do/fly", data={}, headers=ORIGIN).status_code == 404
    assert evening.table() == before


def test_a_number_too_big_for_a_card_is_a_sentence_and_not_a_crash(evening: Evening) -> None:
    hero = evening.table().heroes[0]
    hero_id = hero.hero_id
    _change(evening, lambda play: play.add_item(hero_id, "箭", count=9999))
    evening.own(hero_id)
    page = evening.seats[hero_id].press("/do/item-add", name="箭", count=1, expected=(409,))
    assert "装不下" in page.text

    def huge(play: Play) -> None:
        play.table.heroes[0].max_hp = play.table.heroes[0].hp = 9999
        play.grant_level([hero_id])

    _change(evening, huge)
    evening.own(hero_id)
    assert "数字太大" in evening.seats[hero_id].press("/do/level", expected=(409,)).text


def test_sending_the_same_form_twice_counts_once(evening: Evening) -> None:
    hero_id = evening.table().heroes[0].hero_id
    form = evening.own(hero_id).form("/do/dice")
    sent = form.filled(dice="2d6")
    for _ in range(2):
        assert evening.seats[hero_id].browser.post(form.action, data=sent, headers=ORIGIN).status_code == 200
    assert sum(one.kind == "roll" for one in evening.table().log) == 1


def test_the_story_reaches_the_players_page_and_their_words_reach_the_desk(evening: Evening) -> None:
    one, two = evening.table().heroes
    seat = evening.seats[one.hero_id]
    since = evening.table().version
    assert seat.browser.get(f"{evening.base}/player/{one.hero_id}/changes?since={since}").json()["version"] == since
    evening.own(one.hero_id)
    seat.press("/do/act", text="我摸摸井沿。\n<script>alert(1)</script>")
    changed = evening.dm.browser.get(f"{evening.base}/changes?since={since}").json()
    assert changed["version"] == since + 1
    desk = evening.desk()
    assert "我摸摸井沿。" in desk.text and "<script>alert" not in desk.html
    deed = evening.table().deeds[0]
    evening.dm.press("/do/narrate", text="井沿是湿的。", **{f"deed_{deed.deed_id}": True})
    assert not evening.table().deeds and "井沿是湿的。" in evening.own(two.hero_id).text


def test_a_roll_is_asked_for_with_one_tap(evening: Evening) -> None:
    one, two = (hero.hero_id for hero in evening.table().heroes)

    def asked() -> list[tuple[str, str]]:
        found = [(ask.hero_id, ask.what) for ask in evening.table().asks]
        _change(evening, lambda play: play.table.asks.clear())
        evening.desk()
        return found

    # A prepared check: the name of one person, or everybody.
    evening.desk()
    prepared = evening.table().scene.checks[0]
    evening.dm.press("/do/ask", having=["check_id"], button=f"hero_{two}")
    assert asked() == [(two, prepared.what)]
    evening.dm.press("/do/ask", having=["check_id"], button="everyone")
    assert asked() == [(one, prepared.what), (two, prepared.what)]
    # A usual roll: whoever is ticked, or everybody if nobody is.
    evening.dm.press("/do/ask", having=["half"], button="stealth", **{f"hero_{one}": True})
    assert asked() == [(one, "stealth")]
    evening.dm.press("/do/ask", having=["half"], button="stealth")
    assert asked() == [(one, "stealth"), (two, "stealth")]
    # Enter sends what the fields say, and never the first one-tap roll.
    evening.dm.press("/do/ask", having=["half"], what="save:wis", **{f"hero_{two}": True})
    assert asked() == [(two, "wis")]
    evening.dm.press("/do/ask", having=["half"], expected=(409,))
    assert not evening.table().asks


def test_a_dead_hero_is_not_asked_to_roll_with_everybody_else(evening: Evening) -> None:
    one, two = (hero.hero_id for hero in evening.table().heroes)
    _change(evening, lambda play: setattr(play.table.hero(one), "fate", "dead"))
    page = evening.desk()
    assert f"hero_{one}" not in {button.name for form in page.forms for button in form.buttons}
    evening.dm.press("/do/ask", having=["half"], button="insight")
    assert [ask.hero_id for ask in evening.table().asks] == [two]


def test_an_undo_takes_back_one_step_and_a_step_list_goes_further(evening: Evening) -> None:
    for words in ("天黑了。", "下雨了。", "雷响了。"):
        evening.desk()
        evening.dm.press("/do/narrate", text=words)
    page = evening.dm.press("/do/undo")
    hero_id = evening.table().heroes[0].hero_id
    assert "雷响了。" not in evening.own(hero_id).text and "下雨了。" in evening.own(hero_id).text and page.has("/do/undo")
    steps = evening.dm.open(f"{evening.base}/steps")
    start = next(form for form in steps.forms if form.action.endswith("/do/go-back") and any(field.name == "to" and field.value == "2" for field in form.controls))
    evening.dm.send(start)
    assert not any(one.text == "天黑了。" for one in evening.table().log) and evening.table().status == "playing"


def test_the_same_people_go_on_to_the_next_adventure(evening: Evening) -> None:
    one, two = evening.table().heroes

    def ending(play: Play) -> None:
        play.give(one.hero_id, items=["银铃"], gold=20)
        play.adjust(one.hero_id, "hurt", "4")
        play.finish("天亮了", "大家回家。")

    _change(evening, ending)
    page = evening.desk()
    assert "结局：天亮了" in page.text and not page.has("/do/rest") and not page.has("/do/foe-add")
    evening.dm.press("/do/level-up")
    assert evening.table().heroes[0].owed_levels == 1, "people go up a level when it is over"
    evening.dm.open(f"/app/dnd/new?after={evening.table_id}")
    assert one.name in evening.dm.page.text
    evening.dm.press("/app/dnd/new", title="第二夜")
    after = evening.app.state.dnd.table(re.search(r"dnd-[0-9a-f]{32}", evening.dm.page.url)[0])
    assert after.table_id != evening.table_id and after.came_from == evening.table_id and after.status == "lobby"
    assert (after.heroes[0].name, after.heroes[0].hp, after.heroes[0].gold) == (one.name, one.max_hp, one.gold + 20)
    assert any(item.name == "银铃" for item in after.heroes[0].items)


# ---------------------------------------------------------------- doors
def test_the_front_page_lists_only_the_tables_this_browser_belongs_to(evening: Evening) -> None:
    one, two = evening.table().heroes
    assert evening.table().title in evening.dm.open("/app/sessions").text
    assert evening.table().title in evening.seats[one.hero_id].open("/app/sessions").text
    with TestClient(evening.app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 42001)) as stranger:
        assert evening.table().title not in stranger.get("/app/sessions").text


def test_a_new_join_code_shuts_the_old_one_out(evening: Evening) -> None:
    hero_id = evening.table().heroes[0].hero_id
    old = evening.codes[hero_id]
    evening.dm.open(f"{evening.base}/access")
    form = next(one for one in evening.dm.page.forms if one.action.endswith("/access/rotate") and any(field.value == hero_id for field in one.controls))
    evening.dm.send(form)
    new = evening.app.state.session_role_access.code_for(evening.table_id, hero_id)
    seat = evening.seats[hero_id]
    assert new != old and new in evening.dm.page.text
    assert seat.browser.get(f"{evening.base}/player/{hero_id}", follow_redirects=False).status_code in {303, 401, 403}
    seat.open(f"{evening.base}/join")
    assert "/join" in seat.press("/join", code=old, expected=(200, 403, 422)).url
    assert seat.press("/join", code=new).url.endswith(hero_id)


def test_a_player_can_leave_the_seat_on_a_shared_computer(evening: Evening) -> None:
    hero_id = evening.table().heroes[0].hero_id
    seat = evening.seats[hero_id]
    seat.open(f"{evening.base}/join")
    seat.press("/join", saying="退出")
    assert seat.browser.get(f"{evening.base}/player/{hero_id}", follow_redirects=False).status_code in {303, 401, 403}


def test_a_seat_added_later_gets_its_own_code_and_page(evening: Evening) -> None:
    evening.desk()
    evening.dm.press("/do/seat-add", player="晚到的老白")
    hero = evening.table().heroes[-1]
    code = evening.app.state.session_role_access.code_for(evening.table_id, hero.hero_id)
    assert code in evening.dm.open(f"{evening.base}/access").text
    evening.codes[hero.hero_id] = code
    evening.seats.clear()
    late = evening.sit_down()[-1]
    late.press("/do/ready", saying="小砂")
    assert evening.table().heroes[-1].name == "小砂" and late.page.has("/do/act")


def test_a_deleted_table_is_gone_for_everybody(evening: Evening) -> None:
    hero_id = evening.table().heroes[0].hero_id
    evening.desk()
    evening.dm.press("/do/delete")
    assert evening.dm.page.url.endswith("/app/sessions") and not evening.app.state.dnd.tables.list()
    for seat, path in ((evening.dm, evening.base), (evening.seats[hero_id], f"{evening.base}/player/{hero_id}")):
        assert seat.browser.get(path, follow_redirects=False).status_code in {303, 401, 403, 404}


# ---------------------------------------------------------------- after a restart, and when a save is damaged
def test_everybody_finds_their_place_again_after_a_restart(evening: Evening) -> None:
    before = evening.table()
    evening.restart()
    assert evening.table() == before and evening.desk().has("/do/narrate")
    for hero in before.heroes:
        assert evening.own(hero.hero_id).has("/do/act")


def test_a_damaged_save_offers_the_step_before_it(evening: Evening) -> None:
    evening.desk()
    evening.dm.press("/do/narrate", text="天黑了。")
    hero_id = evening.table().heroes[0].hero_id
    with sqlite3.connect(evening.settings.db_url.removeprefix("sqlite:///")) as db:
        db.execute("UPDATE dnd_tables SET table_json = 'x'")
    db.close()
    seat = evening.seats[hero_id]
    assert "回到前一步" in seat.browser.get(f"{evening.base}/player/{hero_id}").text
    page = evening.dm.browser.get(evening.base)
    assert page.status_code == 409 and "存档现在读不出来" in page.text
    for path in ("/steps", "/recap", "/access", "/adventure"):
        assert evening.dm.browser.get(evening.base + path).status_code in {200, 409}
    page = evening.dm._look(evening.dm.browser.get(evening.base), (409,))
    evening.dm.press("/do/go-back")
    assert evening.table().status == "playing" and evening.desk().has("/do/narrate")


def test_the_page_that_opens_a_table_credits_the_rules_it_uses(settings: Settings) -> None:
    with Evening(settings) as evening:
        shown = unescape(evening.dm.browser.get("/app/dnd/new").text)
        assert len(CREDITS) == 2 and all(credit in shown for credit in CREDITS)
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    assert all(credit in readme for credit in CREDITS)


def test_a_player_walks_the_map_and_shops_with_their_own_buttons(evening: Evening) -> None:
    one = evening.table().heroes[0].hero_id
    seat = evening.seats[one]
    evening.dm.press("/do/shop", on="1", rate="100")
    _change(evening, lambda play: play.give(one, gold=50))
    evening.own(one)
    seat.press("/do/buy", ware="火把", count="2")
    assert next(item for item in evening.table().hero(one).items if item.name == "火把").count >= 2
    evening.desk()
    evening.dm.press("/do/shop", on="")
    assert "/do/buy" not in evening.own(one).html

    def fight(play: Play) -> None:
        play.bring("食人魔")
        play.start_fight()
        play.lay_ground()
        play.roll_for_the_rest()
        while play.table.fight.current != one:
            play.next_turn()

    _change(evening, fight)
    page = evening.own(one)
    before, open_squares = evening.table().fight.ground.spots[one], re.findall(r'name="spot" value="(\d+,\d+)"', page.html)
    assert open_squares and before not in open_squares and 'class="battle-map"' in page.html
    seat.press("/do/step", button=open_squares[0])
    assert evening.table().fight.ground.spots[one] == open_squares[0]
    # A square that was not on offer is refused, and nothing moves.
    answer = seat.browser.post(f"{evening.base}/player/{one}/do/step", data={"spot": "0,99", "request_id": "far-away-0001", "expected_version": str(evening.table().version)},
                               headers={"origin": "http://127.0.0.1:8765"})
    assert answer.status_code == 409 and evening.table().fight.ground.spots[one] == open_squares[0]
