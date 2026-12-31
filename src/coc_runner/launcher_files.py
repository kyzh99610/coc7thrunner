"""Where the program lives and where it keeps the saves."""

from __future__ import annotations

from collections.abc import Mapping
import os
from pathlib import Path
import sys

from coc_runner.infrastructure.database import require_independent_sqlite_file


SAVES = Path("local-data") / "campaigns.sqlite"
BACKUPS = Path("local-data") / "backups"
RUN_DIRECTORY = Path("local-data") / "run"
HOST_KEY = Path("local-data") / "keeper-key.txt"


def is_packaged() -> bool:
    return bool(getattr(sys, "frozen", False))


def program_root() -> Path:
    """The folder of the EXE, or of this checkout when running from source."""
    if is_packaged():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def saves_path(root: Path) -> Path:
    root = root.resolve()
    path = root / SAVES
    if path.is_symlink() or path.parent.resolve() != path.parent:
        raise ValueError("存档文件夹被指到了别处，没有打开。")
    require_independent_sqlite_file(path)
    return path


def saves_url(root: Path) -> str:
    return f"sqlite:///{saves_path(root).as_posix()}"


def own_command(*arguments: str) -> list[str]:
    """This same program again, for the work that runs behind the window."""
    entry = [] if is_packaged() else ["-m", "coc_runner.launcher"]
    return [sys.executable, *entry, *arguments]


def child_environment(root: Path, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """An address inherited from the shell must never decide which save is opened."""
    env = dict(os.environ if base is None else base)
    env["COC_RUNNER_DB_URL"] = saves_url(root)
    env["PYTHONUTF8"] = "1"
    if not is_packaged():
        source = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (source, env.get("PYTHONPATH", ""))))
    return env
