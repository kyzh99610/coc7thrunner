from __future__ import annotations

from pathlib import Path
import sys


def runtime_project_root() -> Path:
    """Separate the writable working directory from frozen, read-only resources."""
    if getattr(sys, "frozen", False):
        return Path.cwd().resolve()
    return Path(__file__).resolve().parents[2]


def bundled_resource_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS).resolve()
    return Path(__file__).resolve().parents[2]
