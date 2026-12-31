"""Everything the running program reads must also be in the wheel and in the Windows program."""
from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "coc_runner"


def test_every_data_file_is_packaged_both_ways() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = config["tool"]["setuptools"]["package-data"]["coc_runner"]
    wheel = {path for pattern in patterns for path in SOURCE.glob(pattern) if path.is_file()}
    spec = spec_from_file_location("build_exe", ROOT / "scripts" / "build_exe.py")
    build_exe = module_from_spec(spec)
    spec.loader.exec_module(build_exe)
    program = {path for folder in build_exe.RESOURCES for path in (SOURCE / folder).rglob("*") if path.is_file()}
    data = {path for path in SOURCE.rglob("*")
            if path.is_file() and path.suffix not in {".py", ".pyc"} and path.name != "py.typed"}
    assert data and data == wheel == program
