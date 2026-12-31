"""One door to the D&D tables: open one, change it by one step, take a step back."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
import logging
from typing import NamedTuple, Protocol
from uuid import uuid4

from pydantic import ValidationError

from coc_runner.dnd.cards import ready_made
from coc_runner.dnd.models import MAX_HEROES, Adventure, Entry, Hero, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import Dice, FairDice, Refusal
from coc_runner.table_address import DND_PREFIX

KEYS_KEPT = 80
_LOG = logging.getLogger(__name__)


class StoredTableUnreadable(RuntimeError):
    """A stored table that this version cannot open."""


class TableSummary(NamedTuple):
    table_id: str
    title: str
    status: str
    updated_at: datetime


class Step(NamedTuple):
    version: int
    label: str
    at: datetime


class Done(NamedTuple):
    table: Table
    news: Sequence[Entry]


class Tables(Protocol):
    def add(self, table: Table, label: str) -> None: ...
    def load(self, table_id: str) -> Table: ...
    def version_of(self, table_id: str) -> int | None: ...
    def roles_of(self, table_id: str) -> Sequence[str]: ...
    def save(self, table: Table, *, label: str) -> bool: ...
    def list(self) -> Sequence[TableSummary]: ...
    def steps(self, table_id: str, limit: int = 60) -> Sequence[Step]: ...
    def load_step(self, table_id: str, version: int) -> Table | None: ...
    def delete(self, table_id: str) -> None: ...


class Doors(Protocol):
    """Join codes."""

    def reserve(self, session_id: str) -> bool: ...


class DndService:
    def __init__(self, tables: Tables, doors: Doors, dice: Dice | None = None) -> None:
        self.tables, self._doors, self.dice = tables, doors, dice or FairDice()

    def create(
        self, *, adventure: Adventure, title: str, players: Sequence[str], dm_name: str = "主持人", edition: str = "2014", level: int = 1,
        ready: bool = False, bring: Sequence[Hero] = (), came_from: str = "", table_id: str = "",
    ) -> Table:
        """``ready``: everybody gets a finished hero at once. ``bring``: heroes who carry on from another table.

        The same ``table_id`` opens a table only once.
        """
        table_id = table_id or f"{DND_PREFIX}{uuid4().hex}"
        if self.tables.version_of(table_id) is not None:
            return self.tables.load(table_id)
        seats = len(bring) or len(players)
        if not 1 <= seats <= MAX_HEROES:
            raise Refusal(f"一张桌子坐 1 到 {MAX_HEROES} 位玩家。")
        if bring:
            heroes = [hero.model_copy(deep=True) for hero in bring]
        elif ready:
            heroes = [ready_made(place, level=level, edition=edition, player=name) for place, name in enumerate(players)]
        else:
            heroes = [Hero(name=name or f"玩家 {place + 1}", player=name, level=level) for place, name in enumerate(players)]
        table = Table.model_validate({
            "table_id": table_id, "title": title or adventure.title, "dm_name": dm_name or "主持人", "edition": edition,
            "adventure": adventure.model_copy(deep=True), "heroes": heroes, "came_from": came_from,
        })
        if not self._doors.reserve(table.table_id):
            raise Refusal("没有开成，再试一次。")
        self.tables.add(table, "开团")
        return table

    def table(self, table_id: str) -> Table:
        return self.tables.load(table_id)

    def roles(self, table_id: str) -> Sequence[str]:
        """The players' seats. Works even for a table that can no longer be opened."""
        return self.tables.roles_of(table_id)

    def change(self, table_id: str, act: Callable[[Play], None], *, label: str, once: str = "") -> Done:
        """Run ``act`` on the newest table and save it. The same ``once`` counts only the first time."""
        for _ in range(8):
            table = self.tables.load(table_id)
            if once and once in table.seen:
                return Done(table, ())
            known = {entry.entry_id for entry in table.log}
            try:
                act(Play(table, self.dice))
            except ValidationError as exc:  # nothing of a step like that is kept
                _LOG.warning("A step at a D&D table did not fit: %s", exc.errors(include_input=False, include_url=False))
                raise Refusal("有内容太长，或者数字太大。改小一点再试。") from exc
            if once:
                table.seen = [*table.seen, once][-KEYS_KEPT:]
            table.version += 1
            table.same_as = None
            news = [entry for entry in table.log if entry.entry_id not in known]
            words = next((entry.text for entry in news if entry.kind in {"roll", "fight", "loot"} and entry.text), "")
            if self.tables.save(table, label=words[:60] or label):
                return Done(table, news)
        raise Refusal("大家同时在动这张桌子，刚才没有存上。再试一次。")

    # ------------------------------------------------------------ taking steps back
    def last_step(self, table: Table) -> Step | None:
        """The step that an undo would take back. Steps without a name, such as a line in a notebook, are not worth one."""
        at = table.same_as or table.version
        return next((one for one in self.tables.steps(table.table_id, 300) if 1 < one.version <= at and one.label), None)

    def undo(self, table_id: str, *, expected: int) -> Table:
        table = self.tables.load(table_id)
        if table.version != expected:
            raise Refusal("刚才又有了新的变化。看一眼再撤销。")
        step = self.last_step(table)
        if step is None:
            raise Refusal("没有更早的一步了。")
        return self.go_back(table_id, step.version - 1)

    def go_back(self, table_id: str, version: int) -> Table:
        newest = self.tables.version_of(table_id)
        old = self.tables.load_step(table_id, version) if version >= 1 else None
        if old is None or newest is None:
            raise Refusal("没有更早的一步了。")
        old.version, old.same_as = newest + 1, old.same_as or version
        try:
            now = self.tables.load(table_id)
        except StoredTableUnreadable:
            now = None  # going back is also the way out of a save that cannot be opened
        if now:
            old.seen, old.dm_notes = now.seen, now.dm_notes
            for hero in old.heroes:  # a notebook is not part of the game
                hero.notes = mine.notes if (mine := now.hero(hero.hero_id)) else hero.notes
        if not self.tables.save(old, label=f"回到第 {version} 步"):
            raise Refusal("刚才又有了新的变化。看一眼再撤销。")
        return old

