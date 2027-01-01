"""Keeps the automatic D&D tables moving. The threads and the switch are the ones the other tables use."""
from __future__ import annotations

from collections.abc import Callable
from typing import ClassVar

from coc_runner.application.auto_table import Kind
from coc_runner.application.auto_table_runner import AutoTableRunner
from coc_runner.application.dnd_auto import DndAutoService, all_ai, next_step
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.dnd.models import Table
from coc_runner.dnd.rules import Refusal
from coc_runner.dnd.service import DndService, StoredTableUnreadable


class DndTableRunner(AutoTableRunner):
    __slots__ = ("tables",)
    _busy: ClassVar[tuple[type[Exception], ...]] = (Refusal,)
    _unreadable: ClassVar[tuple[type[Exception], ...]] = (StoredTableUnreadable,)

    def __init__(self, tables: DndService, model: Callable[[], LocalLLMService]) -> None:
        self.tables = tables
        super().__init__(sessions=None, model=model, table=DndAutoService(tables))  # type: ignore[arg-type]

    def _version(self, session_id: str) -> int | None:
        return self.tables.tables.version_of(session_id)

    def _names(self, session_id: str) -> dict[str, str]:
        return {hero.hero_id: hero.name for hero in self.tables.table(session_id).heroes}

    def visited(self, session: Table) -> None:  # type: ignore[override]
        """Somebody is looking at the table. With people at it, it goes on by itself unless it was told to stop."""
        if session.table_id in self._tables or not session.auto or all_ai(session) or not self.model().enabled:
            return
        if next_step(session).kind != Kind.CLOSED:
            self.start(session.table_id)
