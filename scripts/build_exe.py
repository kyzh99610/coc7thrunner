"""Build the Windows program: one folder, nothing to install.

    .venv\\Scripts\\python scripts\\build_exe.py

The result is build-artifacts/克苏鲁跑团桌/. Copy the whole folder; its saves stay inside it.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "coc_runner"
NAME = "克苏鲁跑团桌"
TARGET = ROOT / "build-artifacts" / NAME
WORK = ROOT / "build-artifacts" / "build"
RESOURCES = ("prompts", "scenarios", "api/static")


def pyinstaller_command(output: Path) -> list[str]:
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", NAME, "--icon", str(SOURCE / "api" / "static" / "icon.ico"),
        "--distpath", str(output), "--workpath", str(WORK / "work"), "--specpath", str(WORK),
        "--paths", str(ROOT / "src"), "--hidden-import", "coc_runner.main", "--collect-submodules", "uvicorn",
    ]
    for folder in RESOURCES:
        command += ["--add-data", f"{SOURCE / folder};coc_runner/{folder}"]
    return [*command, str(SOURCE / "launcher.py")]


def check(folder: Path) -> dict[str, object]:
    """Run the finished program in an empty folder, the way a new player's computer would."""
    trial = WORK / "trial"
    shutil.rmtree(trial, ignore_errors=True)
    trial.mkdir(parents=True)
    report = trial / "report.json"
    subprocess.run([str(folder / f"{NAME}.exe"), "--root", str(trial), "--check", str(report)], timeout=180, check=False)
    return json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {"ok": False}


def main() -> int:
    fresh = WORK / "dist"
    shutil.rmtree(fresh, ignore_errors=True)
    subprocess.run(pyinstaller_command(fresh), cwd=ROOT, check=True)
    built = fresh / NAME
    result = check(built)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        print("The new program did not pass its own check; the previous one was kept.", file=sys.stderr)
        return 1
    # Someone may already play from this folder: replace the program, never the saves.
    TARGET.mkdir(parents=True, exist_ok=True)
    for name in ("_internal", f"{NAME}.exe"):
        old = TARGET / name
        shutil.rmtree(old) if old.is_dir() else old.unlink(missing_ok=True)
        shutil.move(built / name, old)
    print(TARGET / f"{NAME}.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
