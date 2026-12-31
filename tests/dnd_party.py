"""Small D&D tables for the tests: known dice, ready heroes, a one-room adventure."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
import re

from coc_runner.config import Settings
from coc_runner.dnd.cards import make_hero
from coc_runner.dnd.models import Adventure, Hero, Scene, Table
from coc_runner.dnd.play import Play
from coc_runner.main import create_app
from tests.table import Page, Seat
from tests.test_web_session_role_access import _network_client


class Loaded:
    """Dice that fall as told. Asking for one more than was laid out is a mistake in the test."""

    def __init__(self, *faces: int) -> None:
        self.faces, self.thrown = list(faces), []

    def roll(self, sides: int) -> int:
        assert self.faces, f"nobody expected a d{sides} here, after {self.thrown}"
        face = self.faces.pop(0)
        assert 1 <= face <= sides, f"{face} on a d{sides}"
        self.thrown.append((sides, face))
        return face


def fighter(name: str = "布琳", **more: object) -> Hero:
    """Strength 17, armour class 18, 12 hit points, +5 to hit with a longsword."""
    return make_hero(name=name, calling="战士", people="矮人", hero_id=f"hero-{name}", **more)  # type: ignore[arg-type]


def wizard(name: str = "伊文", **more: object) -> Hero:
    """8 hit points, armour class 12, spell save DC 13."""
    return make_hero(name=name, calling="法师", people="人类", hero_id=f"hero-{name}", **more)  # type: ignore[arg-type]


def cleric(name: str = "晨露", **more: object) -> Hero:
    return make_hero(name=name, calling="牧师", people="半精灵", hero_id=f"hero-{name}", **more)  # type: ignore[arg-type]


def room(*heroes: Hero, faces: Iterable[int] = (), edition: str = "2014", playing: bool = True) -> Play:
    play = Play(Table(table_id="dnd-test", title="试一试", edition=edition, heroes=list(heroes),  # type: ignore[arg-type]
                      adventure=Adventure(title="空屋子", scenes=[Scene(scene_id="room", title="空屋子", read_aloud="什么也没有。")])), Loaded(*faces))
    if playing:
        play.start()
    return play


def brawl(*heroes: Hero, foe: str = "哥布林", count: int = 1, edition: str = "2014", first: bool = True) -> Play:
    """Round 1. The heroes go first, in the order given, unless ``first`` is false."""
    play = room(*heroes, edition=edition)
    play.bring(foe, count)
    play.dice.faces = [1 if first else 20] * count  # type: ignore[attr-defined]
    play.start_fight()
    for place, hero in enumerate(heroes):
        ask = next(one for one in play.table.asks if one.hero_id == hero.hero_id)
        play.dice.faces = [19 - place * 3 if first else 1]  # type: ignore[attr-defined]
        play.answer(ask.ask_id)
    return play


def falls(play: Play, *faces: int) -> None:
    play.dice.faces.extend(faces)  # type: ignore[attr-defined]


def told(play: Play, last: int = 1) -> list[str]:
    return [one.text for one in play.table.log[-last:]]


class Evening:
    """A D&D table with a real browser for everybody, opened from the front page."""

    def __init__(self, settings: Settings, players: Sequence[str] = ("阿岚", "小周"), **answers: object) -> None:
        self.settings = settings
        self.app = create_app(settings)
        self.dm = Seat(_network_client(self.app).__enter__(), "主持人")
        self.dm.open("/app")
        self.dm.open("/app/setup")
        assert "/app/dnd/new" in [href for href, _ in self.dm.page.links]
        self.dm.open("/app/dnd/new")
        lobby = self.dm.press("/app/dnd/new", **{f"player_{place}": name for place, name in enumerate(players, 1)}, **answers)
        self.base = re.search(r"/app/dnd/dnd-[0-9a-f]+", lobby.url)[0]
        self.seats: dict[str, Seat] = {}
        self.codes = dict(zip((one.hero_id for one in self.table().heroes), (line for line in lobby.lines if re.fullmatch("[0-9a-f]{64}", line)), strict=True))

    def __enter__(self) -> Evening:
        return self

    def __exit__(self, *_: object) -> None:
        for seat in (self.dm, *self.seats.values()):
            seat.browser.__exit__(None, None, None)

    @property
    def table_id(self) -> str:
        return self.base.rsplit("/", 1)[1]

    def table(self) -> Table:
        return self.app.state.dnd.table(self.table_id)

    def sit_down(self) -> list[Seat]:
        for hero in self.table().heroes:
            seat = self.seats[hero.hero_id] = Seat(_network_client(self.app).__enter__(), hero.player)
            seat.open(f"{self.base}/join")
            assert self.codes[hero.hero_id] not in seat.press("/join", code=self.codes[hero.hero_id]).html
            assert seat.page.url.endswith(f"/player/{hero.hero_id}")
        return list(self.seats.values())

    def restart(self) -> None:
        """The program is closed and opened again; the browsers keep their cookies."""
        everybody = (self.dm, *self.seats.values())
        for seat in everybody:
            seat.browser.__exit__(None, None, None)
        self.app = create_app(self.settings)
        for seat in everybody:
            browser = _network_client(self.app)
            browser.cookies = seat.browser.cookies
            seat.browser = browser.__enter__()

    def desk(self) -> Page:
        return self.dm.open(self.base)

    def own(self, hero_id: str) -> Page:
        return self.seats[hero_id].open(f"{self.base}/player/{hero_id}")
