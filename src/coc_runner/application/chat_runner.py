"""Keeps the line to the group chat open, in one thread on the host's computer, for as long as the host wants it."""
from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
import logging
from threading import Event, Lock, Thread
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.application.chat_table import ChatMemory, ChatTable, Heard, Said
from coc_runner.application.session_service import SessionService

logger = logging.getLogger(__name__)

_LOOK_EVERY = .7
_WAITS = (2, 5, 15, 30, 60)  # Seconds between two tries to get back in.
MOST_TRIES = 30  # About half an hour without a connection, then somebody has to press the button again.
_MOST_WAITING = 200


class ChatConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["off", "official", "onebot"] = "off"
    app_id: str = Field(default="", max_length=40, pattern=r"^[0-9]*$")
    secret: str = Field(default="", max_length=200, pattern=r"^[!-~]*$", repr=False)
    address: str = Field(default="", max_length=120)
    token: str = Field(default="", max_length=200, pattern=r"^[!-~]*$", repr=False)

    @model_validator(mode="after")
    def complete(self) -> ChatConfiguration:
        if self.kind == "official" and not (self.app_id and self.secret):
            raise ValueError("请填机器人编号和密钥。")
        if self.kind == "onebot" and not self.address:
            raise ValueError("请填协议端的地址。")
        return self


class ChatStore(Protocol):
    def load(self) -> ChatMemory: ...
    def save(self, memory: ChatMemory) -> None: ...
    def configuration(self) -> ChatConfiguration: ...
    def configure(self, configuration: ChatConfiguration) -> None: ...


@dataclass(frozen=True, slots=True)
class ChatStatus:
    on: bool = False
    doing: str = "没有接上。"
    trouble: bool = False


@dataclass(slots=True)
class ChatRunner:
    sessions: SessionService
    store: ChatStore
    connector: Callable[[ChatConfiguration], Any]
    hopeless: type[Exception]  # What a connector raises when trying again will not help.
    passing: tuple[type[BaseException], ...]
    explain: Callable[[BaseException], str] = str
    waits: tuple[float, ...] = _WAITS
    table: ChatTable = None  # type: ignore[assignment]
    status: ChatStatus = ChatStatus()
    _stop: Event = field(default_factory=Event)
    _thread: Thread | None = None
    _lock: Lock = field(default_factory=Lock)

    def __post_init__(self) -> None:
        self.table = ChatTable(self.sessions, self.store, explain=self.explain)

    def start(self) -> None:
        """Called when the program starts and whenever the host has changed something."""
        with self._lock:
            self._finish()
            wanted = self.store.configuration()
            if wanted.kind == "off":
                self.status = ChatStatus()
                return
            line = self.connector(wanted)
            self.table.one_name = line.one_name
            self._stop = Event()
            self.status = ChatStatus(on=True, doing="正在连接……")
            self._thread = Thread(target=self._run, args=(line, self._stop), name="chat-line", daemon=True)
            self._thread.start()

    def close(self) -> None:
        with self._lock:
            self._finish()

    def _finish(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(5)
        self._thread = None

    def _run(self, line: Any, stop: Event) -> None:
        try:
            asyncio.run(self._keep(line, stop))
        except Exception:  # A thread has nobody above it to tell.
            logger.exception("the chat line stopped")
            self.status = ChatStatus(doing="出了点问题，已经断开。可以再接一次试试。", trouble=True)

    async def _keep(self, line: Any, stop: Event) -> None:
        arrived: asyncio.Queue[Heard] = asyncio.Queue(_MOST_WAITING)
        outbox: deque[Said] = deque(maxlen=_MOST_WAITING)
        connected, tries = asyncio.Event(), 0

        def hear(heard: Heard) -> None:
            if not arrived.full():
                arrived.put_nowait(heard)

        def ready() -> None:
            nonlocal tries
            tries = 0
            connected.set()
            self.status = ChatStatus(on=True, doing="接上了。")

        async def work() -> None:
            versions: dict[str, int | None] = {}
            while True:
                try:
                    heard = await asyncio.wait_for(arrived.get(), _LOOK_EVERY)
                    outbox.extend(await asyncio.to_thread(self._hear, heard))
                except TimeoutError:
                    pass
                await connected.wait()
                now = await asyncio.to_thread(self._versions)
                if now != versions:
                    versions = now
                    outbox.extend(await asyncio.to_thread(self.table.news))
                while outbox:
                    await line.say(outbox[0])
                    outbox.popleft()

        async def until_stopped() -> None:
            while not stop.is_set():
                await asyncio.sleep(.1)

        ending = asyncio.create_task(until_stopped())
        while not stop.is_set():
            connected.clear()
            jobs = [asyncio.create_task(line.run(hear, ready)), asyncio.create_task(work())]
            done, _ = await asyncio.wait([*jobs, ending], return_when=asyncio.FIRST_COMPLETED)
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            if stop.is_set():
                break
            for job in done:
                if (trouble := job.exception()) is None:
                    continue
                if isinstance(trouble, self.hopeless):
                    self.status = ChatStatus(doing=str(trouble), trouble=True)
                    ending.cancel()
                    return
                if not isinstance(trouble, self.passing):
                    raise trouble
                logger.info("chat line lost: %s", type(trouble).__name__)
            tries += 1
            if tries > MOST_TRIES:
                self.status = ChatStatus(doing="一直连不上，先不试了。检查一下网络或协议端，再接一次。", trouble=True)
                ending.cancel()
                return
            self.status = ChatStatus(on=True, doing="断开了，正在重新连接……", trouble=tries > 2)
            await asyncio.wait([ending], timeout=self.waits[min(tries, len(self.waits)) - 1])
        self.status = ChatStatus()

    def _versions(self) -> dict[str, int | None]:
        return {room.session_id: self.sessions.state_version_of(room.session_id) for room in self.store.load().rooms.values()}

    def _hear(self, heard: Heard) -> list[Said]:
        said = self.table.hear(heard)
        # Somebody has come to the table, so an automatic Keeper who was allowed here sits down as well.
        if runner := self.sessions.auto_tables:
            for room in self.store.load().rooms.values():
                if (not heard.room or self.table.room_of(room.session_id) == (heard.room, room)) and (session := self.sessions.repository.get(room.session_id)):
                    runner.visited(session)
        return said
