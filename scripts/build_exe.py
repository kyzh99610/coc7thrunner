"""Build the Windows program: one folder, nothing to install.

    .venv\\Scripts\\python scripts\\build_exe.py

The result is build-artifacts/跑团桌/. Copy the whole folder; its saves stay inside it.
Next to it is a zip of the same program without any saves, ready to be given to other people.
"""

from __future__ import annotations

from importlib import metadata
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "coc_runner"
NAME = "跑团桌"
TARGET = ROOT / "build-artifacts" / NAME
WORK = ROOT / "build-artifacts" / "build"
RESOURCES = ("prompts", "scenarios", "api/static", "toolbox/skills")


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


def bundled() -> list[str]:
    """Every package whose code PyInstaller put into the program."""
    listing = (WORK / "work" / NAME / "PYZ-00.toc").read_text(encoding="utf-8")
    owners = metadata.packages_distributions()
    modules = {name.partition(".")[0] for name in re.findall(r"\('([\w.]+)',", listing)}
    return sorted({owner for module in modules for owner in owners.get(module, [])} - {"coc-runner"})


def add_licenses(folder: Path) -> None:
    """The licences of everything inside have to travel with it."""
    target = folder / "licenses"
    target.mkdir()
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    for name in bundled():
        texts = [one for one in metadata.files(name) or [] if re.match(r"(?i)(licen[sc]e|copying|notice)", one.name)]
        for text in texts:
            if text.locate().is_file():
                shutil.copy(text.locate(), target / (name + "-" + text.name.removesuffix(".txt") + ".txt"))


def pack(folder: Path) -> Path:
    """A zip that unpacks to one folder. Its own name is plain letters: GitHub drops the others."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    target = ROOT / "build-artifacts" / f"ttrpg-master-{version}-windows.zip"
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, Path(NAME) / path.relative_to(folder))
    return target


def main() -> int:
    fresh = WORK / "dist"
    shutil.rmtree(fresh, ignore_errors=True)
    subprocess.run(pyinstaller_command(fresh), cwd=ROOT, check=True)
    built = fresh / NAME
    result = check(built)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        print("The new program did not pass its own check; the previous one was kept.", file=sys.stderr)
        for log in sorted((WORK / "trial").rglob("*.log")):
            print(f"--- {log.name}\n{log.read_text(encoding='utf-8', errors='replace')[-8000:]}", file=sys.stderr)
        return 1
    add_licenses(built)
    print(pack(built))
    # Someone may already play from this folder: replace the program, never the saves.
    TARGET.mkdir(parents=True, exist_ok=True)
    for name in ("_internal", "licenses", f"{NAME}.exe"):
        old = TARGET / name
        shutil.rmtree(old) if old.is_dir() else old.unlink(missing_ok=True)
        shutil.move(built / name, old)
    print(TARGET / f"{NAME}.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
