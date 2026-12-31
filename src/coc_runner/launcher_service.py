"""Starts, watches and ends the services behind the launcher window."""

from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
import subprocess
import time
from typing import Literal
from uuid import uuid4
import webbrowser

from coc_runner.host_key import HOST_KEY_VARIABLE, keep_host_key, open_path
from coc_runner.launcher_files import HOST_KEY, RUN_DIRECTORY, child_environment, own_command
from coc_runner.launcher_player_gateway import PlayerGatewaySelection, record_player_gateway_certificate
from coc_runner.local_server import RunRecord, UNKNOWN_PROBLEM
from coc_runner.player_entrance_note import clear_note, leave_note


State = Literal["stopped", "starting", "running", "failed"]
START_TIMEOUT_SECONDS = 60.0
STOP_TIMEOUT_SECONDS = 6.0


class BackgroundService:
    """One hidden process. It reports through a file, so a windowed EXE needs no console."""

    name = "service"
    ended_by_itself = "服务自己停了。"

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.state: State = "stopped"
        self.problem = ""
        self.port = 0
        self._process: subprocess.Popen[bytes] | None = None
        self._record: RunRecord | None = None
        self._deadline = 0.0

    @property
    def log_path(self) -> Path:
        return self.root / RUN_DIRECTORY / f"{self.name}.log"

    def _launch(self, *arguments: str, **secrets: str) -> bool:
        if self._process is not None:
            return True
        self.problem, self.port = "", 0
        self._record = RunRecord(self.root / RUN_DIRECTORY / f"{self.name}-{uuid4().hex[:12]}.json")
        command = own_command(
            *arguments, "--root", str(self.root), "--record", str(self._record.path),
            "--log", str(self.log_path), "--parent", str(os.getpid()),
        )
        try:
            self._process = subprocess.Popen(
                command, cwd=self.root, env=child_environment(self.root) | secrets, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except ValueError as exc:
            return self._fail(str(exc))
        except OSError:
            return self._fail(UNKNOWN_PROBLEM)
        self.state = "starting"
        self._deadline = time.monotonic() + START_TIMEOUT_SECONDS
        return True

    def _fail(self, problem: str) -> bool:
        self.state, self.problem = "failed", problem
        self._forget()
        return False

    def _forget(self) -> None:
        self._process = None
        if self._record is not None:
            self._record.clear()
            self._record = None

    def poll(self) -> State:
        if self._process is None or self._record is None:
            return self.state
        report = self._record.read()
        if self._process.poll() is not None:
            self._fail(str(report.get("message") or "") or (
                self.ended_by_itself if self.state == "running" else UNKNOWN_PROBLEM))
        elif report.get("state") == "ready":
            self.state, self.port = "running", int(report["port"])
        elif time.monotonic() > self._deadline:
            self.stop()
            self._fail("等了一分钟还没打开。再点一次试试。")
        return self.state

    def wait_until_ready(self, timeout_seconds: float = START_TIMEOUT_SECONDS) -> bool:
        deadline = time.monotonic() + timeout_seconds
        while self.poll() == "starting" and time.monotonic() < deadline:
            time.sleep(0.05)
        return self.state == "running"

    def stop(self) -> None:
        """Let it finish what it is saving; insist only when it does not answer."""
        if self._process is not None and self._record is not None:
            self._record.ask_to_stop()
            try:
                self._process.wait(timeout=STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=STOP_TIMEOUT_SECONDS)
            self._forget()
        self.state, self.problem, self.port = "stopped", "", 0


class KeeperService(BackgroundService):
    name = "keeper"
    ended_by_itself = "服务自己停了，进度都在。再点一次“继续跑团”就行。"

    def __init__(self, root: Path, *, opener: Callable[[str], bool] = webbrowser.open) -> None:
        super().__init__(root)
        self._opener = opener
        self._key = ""

    def start(self) -> bool:
        try:
            self._key = keep_host_key(self.root / HOST_KEY)
        except OSError:
            return self._fail("存档文件夹写不进去。请把整个程序文件夹挪到“文档”或桌面上，再打开。")
        return self._launch("--serve", **{HOST_KEY_VARIABLE: self._key})

    def address(self, path: str = "/app/sessions") -> str:
        """Opens this page as the Keeper, in any browser on this computer."""
        return f"http://127.0.0.1:{self.port}{open_path(self._key, path)}"

    def open(self, path: str) -> bool:
        if self.poll() != "running":
            return False
        try:
            return bool(self._opener(self.address(path)))
        except Exception:  # whatever the default browser does wrong
            return False


class PlayerEntrance(BackgroundService):
    name = "players"
    ended_by_itself = "玩家入口自己关了，多半是网络变了。重新开放就行。"

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.selection: PlayerGatewaySelection | None = None

    def start(self, selection: PlayerGatewaySelection) -> bool:
        self.selection = record_player_gateway_certificate(selection)
        access = self.selection.access
        return self._launch(
            "--serve-players", "--session", access.session_id, "--host", access.host, "--port", str(access.port),
            "--certificate", str(self.selection.certificate), "--key", str(self.selection.key),
        )

    def poll(self) -> State:
        """The Keeper's pages hand out links that work from outside for as long as the entrance is open."""
        before, now = self.state, super().poll()
        if now == "running" and before != "running" and self.selection is not None:
            access = self.selection.access
            leave_note(self.root / RUN_DIRECTORY, session_id=access.session_id, invite_url=access.invite_url)
        return now

    def _forget(self) -> None:
        super()._forget()
        clear_note(self.root / RUN_DIRECTORY)

    @property
    def invite_url(self) -> str:
        return self.selection.access.invite_url if self.selection and self.state == "running" else ""

    def stop(self) -> None:
        super().stop()
        self.selection = None


def clear_old_records(root: Path) -> None:
    """Whatever a crash left behind says nothing about the services started from now on."""
    folder = root / RUN_DIRECTORY
    for pattern in ("*.json", "*.stop", "*.new"):
        for path in folder.glob(pattern):
            path.unlink(missing_ok=True)
