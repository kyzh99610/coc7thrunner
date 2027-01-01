"""One scenario at a time, read in a thread of its own while the host does something else."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
import logging
from threading import Event, Lock, Thread
from typing import Literal, Protocol

from coc_runner.application.local_llm_service import LocalLLMService, LocalTurnDraftUnavailable, require_this_computer
from coc_runner.application.scenario_files import CannotRead, paragraphs, parts
from coc_runner.domain.errors import ConflictError

logger = logging.getLogger(__name__)

Rules = Literal["coc7", "dnd5"]


class Stopped(Exception):
    """The host has pressed the button."""


@dataclass(frozen=True, slots=True)
class Chosen:
    """A file somebody has picked. Its bytes are let go of as soon as the words are out."""
    name: str
    content: bytes = field(repr=False)
    rules: Rules = "coc7"
    first_page: int = 1
    last_page: int = 0


@dataclass(frozen=True, slots=True)
class Job:
    name: str
    owner: str = field(default="", repr=False)
    rules: Rules = "coc7"
    state: Literal["reading", "done", "stopped", "trouble"] = "reading"
    doing: str = "在打开文件"
    done: int = 0
    of: int = 1
    href: str = ""  # Where the finished draft is.
    remarks: tuple[str, ...] = ()


class Reads(Protocol):
    def __call__(self, pieces: Sequence[str], name: str, tell: Callable[[int, int, str], None], go_on: Callable[[], bool]) -> tuple[str, Sequence[str]]:
        """Read it, keep the draft, and say where it is and what to look at."""


@dataclass(slots=True)
class ReadingRoom:
    model: Callable[[], LocalLLMService]
    job: Job | None = None
    version: int = 0
    _stop: Event = field(default_factory=Event)
    _thread: Thread | None = None
    _lock: Lock = field(default_factory=Lock)

    def start(self, chosen: Chosen, owner: str, reads: Reads) -> None:
        with self._lock:
            if self.job and self.job.state == "reading":
                raise ConflictError(f"正在读《{self.job.name}》，一次只能读一份。等它读完，或者先停下。")
            require_this_computer(self.model())
            self._stop = Event()
            self._now(Job(name=chosen.name.rpartition(".")[0] or chosen.name, owner=owner, rules=chosen.rules))
            self._thread = Thread(target=self._run, args=(chosen, reads, self._stop), name="scenario-reading", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self.job and self.job.state == "reading":
            self._now(replace(self.job, doing="读完这一段就停"))

    def forget(self) -> None:
        if self.job and self.job.state != "reading":
            self._now(None)

    def close(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(2)

    def _now(self, job: Job | None) -> None:
        self.job = job
        self.version += 1

    def _run(self, chosen: Chosen, reads: Reads, stop: Event) -> None:
        job = self.job
        assert job is not None
        name, first, last = chosen.name, chosen.first_page, chosen.last_page

        def tell(done: int, of: int, doing: str) -> None:
            if not stop.is_set() and self.job:
                self._now(replace(self.job, done=done, of=of, doing=doing))

        try:
            found = paragraphs(name, chosen.content, first_page=first, last_page=last)
            del chosen
            if stop.is_set():
                raise Stopped
            # Rooms of a dungeon are described in a few lines each, with a lot to do in them.
            pieces = parts(found, 1200) if job.rules == "dnd5" else parts(found)
            href, remarks = reads(pieces, name, tell, lambda: not stop.is_set())
            self._now(replace(job, state="done", doing="读好了", done=1, of=1, href=href, remarks=tuple(remarks)))
        except Stopped:
            self._now(replace(job, state="stopped", doing="已经停下，没有留下草稿。"))
        except (CannotRead, LocalTurnDraftUnavailable) as exc:
            self._now(replace(job, state="trouble", doing=str(exc)))
        except Exception:  # A thread has nobody above it to tell.
            logger.exception("a scenario could not be read")
            self._now(replace(job, state="trouble", doing="读到一半出了问题，没有留下草稿。再试一次，或者换一个文件。"))
