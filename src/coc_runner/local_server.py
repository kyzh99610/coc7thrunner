"""The web service behind the launcher. It ends when the launcher asks, or when the launcher is gone."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
import json
import os
from pathlib import Path
import re
import socket
import sys
import traceback
from typing import Any

import uvicorn
from starlette.types import ASGIApp, Receive, Scope, Send


PREFERRED_PORT = 8000
UNKNOWN_PROBLEM = "没能启动。点下面的“出问题了？”可以看到详细记录。"


class RunRecord:
    """Two small files: the service writes how it is doing, the launcher writes that it should stop."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._stop = path.with_suffix(".stop")

    def write(self, state: str, **details: object) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps({"state": state, **details}, ensure_ascii=False), encoding="utf-8")
        os.replace(fresh, self.path)

    def read(self) -> dict[str, Any]:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}

    def ask_to_stop(self) -> None:
        self._stop.parent.mkdir(parents=True, exist_ok=True)
        self._stop.touch()

    def stop_asked(self) -> bool:
        return self._stop.exists()

    def clear(self) -> None:
        for path in (self.path, self._stop, self.path.with_suffix(".new")):
            path.unlink(missing_ok=True)


class ParentWatch:
    """Notices that the launcher has gone, even when it was ended from the task manager."""

    _SYNCHRONIZE = 0x00100000
    _STILL_RUNNING = 0x102

    def __init__(self, pid: int) -> None:
        self._pid = pid
        self._handle: int | None = None
        if os.name == "nt":
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.restype = ctypes.c_void_p
            kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            self._kernel = kernel
            self._handle = kernel.OpenProcess(self._SYNCHRONIZE, False, pid)

    def alive(self) -> bool:
        if os.name == "nt":
            return bool(self._handle) and self._kernel.WaitForSingleObject(self._handle, 0) == self._STILL_RUNNING
        try:
            os.kill(self._pid, 0)
        except OSError:
            return False
        return True


class SupervisedServer(uvicorn.Server):
    def __init__(
        self, config: uvicorn.Config, *, record: RunRecord, parent: ParentWatch | None = None,
        still_allowed: Callable[[], bool] = lambda: True,
    ) -> None:
        super().__init__(config)
        self._record, self._parent, self._still_allowed = record, parent, still_allowed

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if self.started:
            self._record.write("ready", port=self.servers[0].sockets[0].getsockname()[1])

    async def on_tick(self, counter: int) -> bool:
        if counter % 5 == 0 and (
            self._record.stop_asked() or not self._still_allowed()
            or (self._parent is not None and not self._parent.alive())
        ):
            self.should_exit = True
        return await super().on_tick(counter)


class _RemembersStartFailure:
    """uvicorn only logs why an app could not start; the launcher needs to say it."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self.failure: BaseException | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await self._app(scope, receive, send)
        except BaseException as exc:
            if scope["type"] == "lifespan":
                self.failure = exc
            raise


def use_log_file(path: Path) -> None:
    """A windowed EXE has no console, and Python then has no output streams at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = stream


def explain_start_failure(exc: BaseException | None) -> str:
    text = str(exc or "")
    if "file is not a database" in text or "disk image is malformed" in text:
        return "存档读不出来了。用“恢复”换回一份备份就能继续。"
    if isinstance(exc, ValueError) and re.match(r"[\u4e00-\u9fff]", text):
        return text
    return UNKNOWN_PROBLEM


def listen_locally(preferred: int = PREFERRED_PORT) -> socket.socket:
    """Take the usual port, or the next free one. Only this computer can connect."""
    for port in (*range(preferred, preferred + 10), 0) if preferred else (0,):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            sock.close()
            continue
        return sock
    raise OSError("no free port on this computer")


def serve_supervised(
    build_app: Callable[[], ASGIApp], *, record: RunRecord, parent: ParentWatch | None,
    still_allowed: Callable[[], bool] = lambda: True, sockets: list[socket.socket] | None = None, **options: Any,
) -> int:
    failure: BaseException | None = None
    started = False
    try:
        app = _RemembersStartFailure(build_app())
        server = SupervisedServer(
            uvicorn.Config(app, loop="asyncio", http="h11", ws="none", access_log=False, log_level="warning", **options),
            record=record, parent=parent, still_allowed=still_allowed,
        )
        server.run(sockets=sockets)
        failure, started = app.failure, server.started
    except (Exception, SystemExit) as exc:
        failure = exc
        traceback.print_exc()
    if started and failure is None:
        return 0
    record.write("failed", message=explain_start_failure(failure))
    return 1


def serve_keeper(
    *, record: RunRecord, parent: ParentWatch | None, port: int = PREFERRED_PORT, host_key: str = "",
) -> int:
    def build() -> ASGIApp:
        from coc_runner.api.host_access import know_the_host
        from coc_runner.config import get_settings
        from coc_runner.main import create_app

        app = create_app(get_settings())
        know_the_host(app, host_key)
        app.state.launcher_folder = record.path.parent
        return app

    with listen_locally(port) as sock:
        return serve_supervised(build, record=record, parent=parent, sockets=[sock], timeout_graceful_shutdown=2)
