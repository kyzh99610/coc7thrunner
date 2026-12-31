"""Saving D&D tables: one step at a time, nothing lost, nothing twice, always a way back."""
from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import text

from coc_runner.dnd.adventures import as_file, blank, built_in, from_file
from coc_runner.dnd.models import MAX_HEROES
from coc_runner.dnd.rules import Refusal
from coc_runner.dnd.service import DndService, StoredTableUnreadable
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.dnd_tables import SqlAlchemyDndTables
from tests.dnd_party import Loaded


class _Doors:
    def __init__(self) -> None:
        self.reserved: list[str] = []

    def reserve(self, session_id: str) -> bool:
        self.reserved.append(session_id)
        return True


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{(tmp_path / 'tables.sqlite').as_posix()}")
    database.create_all()
    yield database
    database.engine.dispose()


@pytest.fixture
def service(database: Database) -> DndService:
    return DndService(SqlAlchemyDndTables(database.session_factory), _Doors())


def _open(service: DndService, players: int = 2, **more: object) -> str:
    return service.create(adventure=built_in()[0], title="周五晚上", players=[f"玩家{n}" for n in range(1, players + 1)], ready=True, **more).table_id  # type: ignore[arg-type]


def test_a_table_comes_back_exactly_as_it_was_saved(service: DndService) -> None:
    table_id = _open(service)
    service.change(table_id, lambda play: play.start(), label="开场")
    done = service.change(table_id, lambda play: play.narrate("天黑了。\n<b>有人敲门。</b>"), label="讲了一段")
    assert service.table(table_id) == done.table and done.table.version == 3
    assert [one.text for one in done.news] == ["天黑了。\n<b>有人敲门。</b>"]
    assert [(one.title, one.status) for one in service.tables.list()] == [("周五晚上", "playing")]


def test_a_refused_step_leaves_no_trace(service: DndService) -> None:
    table_id = _open(service)
    before = service.table(table_id)

    def half_done(play) -> None:  # type: ignore[no-untyped-def]
        play.table.title = "写到一半"
        raise Refusal("不行。")

    with pytest.raises(Refusal):
        service.change(table_id, half_done, label="试试")
    assert service.table(table_id) == before and len(service.tables.steps(table_id)) == 1


def test_the_same_press_counts_once(service: DndService) -> None:
    table_id = _open(service)
    service.change(table_id, lambda play: play.start(), label="开场")
    first = service.change(table_id, lambda play: play.give(play.table.heroes[0].hero_id, gold=5), label="给钱", once="3:dm:1:abc")
    again = service.change(table_id, lambda play: play.give(play.table.heroes[0].hero_id, gold=5), label="给钱", once="3:dm:1:abc")
    assert first.table.heroes[0].gold == again.table.heroes[0].gold == 15 and first.table.version == again.table.version and not again.news


def test_everybody_may_press_at_the_same_time(service: DndService) -> None:
    table_id = _open(service, 4)
    service.change(table_id, lambda play: play.start(), label="开场")
    heroes = [hero.hero_id for hero in service.table(table_id).heroes]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda hero_id: service.change(table_id, lambda play: play.declare(hero_id, f"我是 {hero_id}"), label="说"), heroes))
    table = service.table(table_id)
    assert {deed.hero_id for deed in table.deeds} == set(heroes) and table.version == 2 + 4
    assert [step.version for step in service.tables.steps(table_id)] == [6, 5, 4, 3, 2, 1]


def test_undo_walks_back_one_step_after_another_and_can_be_left_again(service: DndService) -> None:
    table_id = _open(service)
    service.change(table_id, lambda play: play.start(), label="开场")
    for words in ("一", "二", "三"):
        service.change(table_id, lambda play, words=words: play.narrate(words), label=f"讲了{words}")
    said = lambda: [one.text for one in service.table(table_id).log if one.kind == "say"][1:]
    assert service.last_step(service.table(table_id)).label == "讲了三"
    service.undo(table_id, expected=5)
    assert said() == ["一", "二"] and service.last_step(service.table(table_id)).label == "讲了二"
    service.undo(table_id, expected=6)
    assert said() == ["一"]
    with pytest.raises(Refusal, match="新的变化"):
        service.undo(table_id, expected=5)
    service.go_back(table_id, 5)
    assert said() == ["一", "二", "三"]
    service.change(table_id, lambda play: play.narrate("四"), label="讲了四")
    assert said() == ["一", "二", "三", "四"] and service.last_step(service.table(table_id)).label == "讲了四"


def test_notebooks_are_not_part_of_what_an_undo_takes_back(service: DndService) -> None:
    table_id = _open(service)
    service.change(table_id, lambda play: play.start(), label="开场")
    service.change(table_id, lambda play: play.narrate("天黑了"), label="讲了一段")

    def write(play) -> None:  # type: ignore[no-untyped-def]
        play.table.heroes[0].notes, play.table.dm_notes = "镇长在说谎", "记得让小满打喷嚏"

    service.change(table_id, write, label="")
    table = service.undo(table_id, expected=4)
    assert not any(one.text == "天黑了" for one in table.log)
    assert table.heroes[0].notes == "镇长在说谎" and table.dm_notes == "记得让小满打喷嚏"


def test_a_save_that_cannot_be_read_can_be_left_by_going_back(service: DndService, database: Database) -> None:
    table_id = _open(service)
    service.change(table_id, lambda play: play.start(), label="开场")
    service.change(table_id, lambda play: play.narrate("天黑了"), label="讲了一段")
    with database.session_factory.begin() as db:
        db.execute(text("UPDATE dnd_tables SET table_json = '{\"half'"))
    with pytest.raises(StoredTableUnreadable):
        service.table(table_id)
    assert len(service.roles(table_id)) == 2 and service.tables.version_of(table_id) == 3
    table = service.go_back(table_id, 2)
    assert table.version == 4 and table.status == "playing" and service.table(table_id) == table


def test_a_table_seats_one_to_six(service: DndService) -> None:
    assert len(service.table(_open(service, MAX_HEROES)).heroes) == MAX_HEROES
    for players in (0, MAX_HEROES + 1):
        with pytest.raises(Refusal):
            _open(service, players)


def test_the_same_new_table_opens_once(service: DndService) -> None:
    assert _open(service, table_id="dnd-" + "a" * 32) == _open(service, 3, table_id="dnd-" + "a" * 32)
    assert len(service.tables.list()) == 1 and len(service.table("dnd-" + "a" * 32).heroes) == 2


def test_a_deleted_table_is_gone_with_its_steps(service: DndService, database: Database) -> None:
    table_id, other = _open(service), _open(service)
    service.tables.delete(table_id)
    with pytest.raises(LookupError):
        service.table(table_id)
    with database.session_factory() as db:
        assert db.execute(text("SELECT DISTINCT table_id FROM dnd_table_steps")).scalars().all() == [other]


def test_one_table_changing_its_story_leaves_the_built_in_one_alone(service: DndService) -> None:
    table_id = _open(service)

    def rewrite(play) -> None:  # type: ignore[no-untyped-def]
        play.table.adventure.scenes[0].title = "另一个广场"

    service.change(table_id, rewrite, label="改剧本")
    assert service.table(_open(service)).adventure.scenes[0].title == "石桥镇广场"


def test_an_adventure_travels_as_a_file() -> None:
    for story in built_in():
        assert from_file(as_file(story).encode()) == story
    for wrong in (b"", b"[]", b"{}", b'{"kind":"paotuan-dnd-adventure"}', "随便写的".encode(), b"\xff\xfe", b"[" * 5000):
        with pytest.raises(Refusal):
            from_file(wrong)


def test_the_steps_that_are_kept_do_not_grow_without_end(service: DndService, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("coc_runner.infrastructure.dnd_tables.STEPS_KEPT", 5)
    table_id = service.create(adventure=blank(), title="", players=["玩家"], ready=True).table_id
    service.change(table_id, lambda play: play.start(), label="开场")
    for n in range(10):
        service.change(table_id, lambda play: play.narrate(f"{n}"), label="讲")
    assert [one.version for one in service.tables.steps(table_id)] == [12, 11, 10, 9, 8]
    service.dice = Loaded(4)
    service.change(table_id, lambda play: play.throw("1d6"), label="掷")
