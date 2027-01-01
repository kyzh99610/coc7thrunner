"""Keeps the automatic tables moving, each in a thread of its own, on the host's computer only."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import logging
from threading import Event, Lock, Thread
from time import monotonic
from typing import ClassVar

from coc_runner.application.auto_table import WAITING, AutoTableService, Kind, Next, next_step
from coc_runner.application.local_llm_service import LocalLLMService, LocalTurnDraftUnavailable
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError, StoredSessionUnreadable
from coc_runner.domain.models import SessionState

logger = logging.getLogger(__name__)

MOST_ROUNDS = 40  # Between two presses of the button when nobody but the AI is playing.
_LOOK_EVERY = 0.7
_PATIENT_FOR = 2 * 60 * 60  # How long an unattended table is watched before it has to be asked for again.
_TRIES = 6
_DOING = {
    Kind.DECLARE: "{names}正在想要做什么……", Kind.ROLL: "{names}在掷骰……", Kind.RULE: "AI 主持人正在裁定……",
    Kind.TELL: "AI 主持人正在讲结果……", Kind.ANSWER: "AI 主持人在回话……", Kind.END: "故事要收尾了……", Kind.FIGHT: "正在打……", Kind.TIDY: "正在收拾战场……",
}


@dataclass(frozen=True, slots=True)
class Status:
    running: bool = False
    doing: str = ""  # What is going on, or why it stopped.
    trouble: bool = False
    waiting: bool = False  # For a person, so whatever a person does next makes this out of date.
    rounds: int = 0


@dataclass(slots=True)
class _Table:
    stop: Event
    rounds_left: int | None
    status: Status
    thread: Thread | None = None


@dataclass(slots=True)
class AutoTableRunner:
    sessions: SessionService
    model: Callable[[], LocalLLMService]
    table: AutoTableService = None  # type: ignore[assignment]
    _tables: dict[str, _Table] = field(default_factory=dict)
    _ticks: dict[str, int] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)
    _closed: bool = False

    def __post_init__(self) -> None:
        self.table = self.table or AutoTableService(self.sessions)

    # --- what a D&D table does in its own way -------------------------------------------------------------------------

    _busy: ClassVar[tuple[type[Exception], ...]] = (ConflictError,)
    _unreadable: ClassVar[tuple[type[Exception], ...]] = (StoredSessionUnreadable,)

    def _version(self, session_id: str) -> int | None:
        return self.sessions.state_version_of(session_id)

    def _names(self, session_id: str) -> dict[str, str]:
        session = self.sessions.repository.get(session_id)
        return {person.actor_id: person.display_name for person in session.participants} if session else {}

    # --- for the pages -----------------------------------------------------------------------------------------------

    def status(self, session_id: str) -> Status:
        table = self._tables.get(session_id)
        return table.status if table else Status()

    def page_version(self, session_id: str) -> int | None:
        """The table's own version with the runner's news mixed in, so an open desk hears about both."""
        version = self._version(session_id)
        return None if version is None else version * 1000 + self._ticks.get(session_id, 0) % 1000

    def visited(self, session: SessionState) -> None:
        """The host is looking at the desk. A table with people at it goes on by itself unless it was told to stop."""
        if session.session_id in self._tables or not session.auto_table or all_ai(session) or not self.model().enabled:
            return
        if next_step(session).kind != Kind.CLOSED:
            self.start(session.session_id)

    # --- the switch --------------------------------------------------------------------------------------------------

    def start(self, session_id: str, *, rounds: int | None = None) -> None:
        with self._lock:
            now = self._tables.get(session_id)
            if self._closed or (now and now.status.running):
                return
            table = _Table(Event(), rounds, Status(running=True, doing="AI 坐下来了……"))
            table.thread = Thread(target=self._run, args=(session_id, table), name=f"auto-table-{session_id[:8]}", daemon=True)
            self._tables[session_id] = table
        self._told(session_id)
        table.thread.start()

    def stop(self, session_id: str, *, wait: float = 0) -> None:
        with self._lock:
            table = self._tables.get(session_id)
            if table is None:
                self._tables[session_id] = _Table(Event(), None, Status(doing="已经停下。"))
                return
        table.stop.set()
        if table.thread and wait:
            table.thread.join(wait)
        if table.status.running:
            self._say(session_id, table, Status(running=True, doing="说完这句就停……", rounds=table.status.rounds))

    def forget(self, session_id: str) -> None:
        """Seats changed: let the next visit decide afresh."""
        self.stop(session_id, wait=2)
        with self._lock:
            self._tables.pop(session_id, None)

    def close(self) -> None:
        self._closed = True
        tables = list(self._tables.values())
        for table in tables:
            table.stop.set()
        for table in tables:
            if table.thread:
                table.thread.join(2)

    # --- the loop ----------------------------------------------------------------------------------------------------

    def _told(self, session_id: str) -> None:
        self._ticks[session_id] = self._ticks.get(session_id, 0) + 1

    def _say(self, session_id: str, table: _Table, status: Status) -> None:
        if status != table.status:
            table.status = status
            self._told(session_id)

    def _run(self, session_id: str, table: _Table) -> None:
        rounds, clashes, version, quiet_since = 0, 0, None, monotonic()

        def finish(why: str, *, trouble: bool = False) -> None:
            self._say(session_id, table, Status(doing=why, trouble=trouble, rounds=rounds))

        while True:
            if table.stop.is_set() or self._closed:
                return finish("已经停下。")
            try:
                step = self.table.look(session_id)
                if step.kind == Kind.DECLARE and table.rounds_left is not None and rounds >= table.rounds_left:
                    return finish(f"走完了 {rounds} 轮。")
                self._say(session_id, table, Status(
                    running=True, doing=doing(step, self._names(session_id)), rounds=rounds, waiting=step.kind in WAITING))
                step = self.table.advance(session_id, self.model(), still_on=lambda: not table.stop.is_set())
                clashes = 0
            except self._busy as exc:  # Somebody pressed a button at the same moment.
                clashes += 1
                if clashes >= _TRIES:
                    logger.warning("automatic table could not go on: %s", exc)
                    return finish("卡住了，可能有事要主持人先处理。处理完再按继续。", trouble=True)
                table.stop.wait(0.3 * clashes)
                continue
            except LocalTurnDraftUnavailable as exc:
                return finish(str(exc), trouble=True)
            except (LookupError, *self._unreadable):
                return finish("这个团打不开了。", trouble=True)
            except Exception:  # A thread has nobody above it to tell.
                logger.exception("automatic table stopped")
                return finish("出了点问题，已经停下。可以自己接着主持，也可以按继续再试。", trouble=True)
            if step.kind == Kind.TELL:
                rounds += 1
            if step.kind in {Kind.CLOSED, Kind.END}:
                return finish("这局讲完了。" if step.kind == Kind.END else step.why)
            if step.kind not in {Kind.PLAYERS, Kind.KEEPER}:
                quiet_since = monotonic()
                continue
            if table.rounds_left is not None:
                return finish(step.why)  # Nobody is expected at this table.
            version = self._version(session_id)
            while not table.stop.wait(_LOOK_EVERY) and self._version(session_id) == version:
                if monotonic() - quiet_since > _PATIENT_FOR:
                    return finish("很久没有人动，先停下了。")
            quiet_since = monotonic()


def doing(step: Next, people: Mapping[str, str]) -> str:
    if step.kind in {Kind.PLAYERS, Kind.KEEPER}:
        return step.why
    return _DOING.get(step.kind, "AI 主持人正在准备……").format(names="、".join(people.get(actor, "有人") for actor in step.actors))


def all_ai(session: SessionState) -> bool:
    table = session.auto_table
    return table is not None and table.keeper and all(person.actor_id in table.seats for person in session.participants)
