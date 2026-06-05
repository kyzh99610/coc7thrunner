from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
GUI_SCRIPT = PROJECT_ROOT / "scripts" / "run_ai_sandbox_cyber_cricket_gui.py"
DEFAULT_OUTPUT_DIR = Path("build-artifacts/local-model-baseline/phase60c")
DEFAULT_EXE_NAME = "CoCRunnerCyberCricketGui"
STATUS_JSON_NAME = "cyber-cricket-gui-exe-build-status.json"
STATUS_MD_NAME = "cyber-cricket-gui-exe-build-status.md"
LAUNCH_SMOKE_JSON_NAME = "cyber-cricket-gui-exe-launch-smoke.json"
LAUNCH_SMOKE_MD_NAME = "cyber-cricket-gui-exe-launch-smoke.md"
DEFAULT_PROVIDER_MODEL = "qwen2.5:1.5b"

JsonObject = dict[str, Any]
CommandRunner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class GuiExeBuildConfig:
    output_dir: Path = DEFAULT_OUTPUT_DIR
    name: str = DEFAULT_EXE_NAME
    onefile: bool = False
    dev_only_ack: bool = False
    no_production_db: bool = False
    no_canonical_mutation: bool = False
    no_review_enqueue: bool = False
    no_table_loop: bool = False
    no_behavior_memory: bool = False
    allow_install_pyinstaller: bool = False
    python_executable: Path = Path(sys.executable)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build a dev-only PyInstaller EXE for the AI Sandbox cyber-cricket "
            "Tkinter GUI. The build writes artifacts under build-artifacts and "
            "does not touch provider, DB, review, canonical state, or table-loop."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--name", default=DEFAULT_EXE_NAME)
    parser.add_argument("--onefile", action="store_true")
    parser.add_argument("--dev-only-ack", action="store_true")
    parser.add_argument("--no-production-db", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    parser.add_argument("--allow-install-pyinstaller", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    config = GuiExeBuildConfig(
        output_dir=Path(args.output_dir),
        name=str(args.name),
        onefile=bool(args.onefile),
        dev_only_ack=bool(args.dev_only_ack),
        no_production_db=bool(args.no_production_db),
        no_canonical_mutation=bool(args.no_canonical_mutation),
        no_review_enqueue=bool(args.no_review_enqueue),
        no_table_loop=bool(args.no_table_loop),
        no_behavior_memory=bool(args.no_behavior_memory),
        allow_install_pyinstaller=bool(args.allow_install_pyinstaller),
    )
    payload = build_gui_exe(config)
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("build_success") else 2


def main() -> int:
    return run()


def build_gui_exe(
    config: GuiExeBuildConfig,
    *,
    command_runner: CommandRunner | None = None,
) -> JsonObject:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    invalid = validate_build_config(config)
    tkinter_available = validate_tkinter_available(config.python_executable)
    packager = detect_pyinstaller(config.python_executable)
    install_attempted = False
    install_success = False
    if packager["available"] is False and config.allow_install_pyinstaller:
        install_attempted = True
        install_result = _run_command(
            [
                str(config.python_executable),
                "-m",
                "pip",
                "install",
                "PyInstaller",
            ],
            PROJECT_ROOT,
            command_runner=command_runner,
        )
        install_success = install_result.returncode == 0
        if install_success:
            packager = detect_pyinstaller(config.python_executable)

    if invalid or not tkinter_available or packager["available"] is False:
        reason = (
            invalid
            or ("tkinter_unavailable" if not tkinter_available else "")
            or "pyinstaller_missing"
        )
        status = _build_status(
            config=config,
            build_success=False,
            failure_reason=reason,
            command=[],
            packager=packager,
            install_attempted=install_attempted,
            install_success=install_success,
            exe_path="",
        )
        _write_build_status(config.output_dir, status)
        return status

    command = build_pyinstaller_command(config)
    result = _run_command(command, PROJECT_ROOT, command_runner=command_runner)
    exe_path = expected_exe_path(config)
    build_success = result.returncode == 0 and exe_path.exists()
    status = _build_status(
        config=config,
        build_success=build_success,
        failure_reason="" if build_success else "pyinstaller_build_failed",
        command=command,
        packager=packager,
        install_attempted=install_attempted,
        install_success=install_success,
        exe_path=str(exe_path if build_success else ""),
        stdout_tail=_tail(result.stdout),
        stderr_tail=_tail(result.stderr),
    )
    _write_build_status(config.output_dir, status)
    return status


def validate_build_config(config: GuiExeBuildConfig) -> str:
    if not config.dev_only_ack:
        return "missing_ack:dev_only"
    if not config.no_production_db:
        return "missing_ack:no_production_db"
    if not config.no_canonical_mutation:
        return "missing_ack:no_canonical_mutation"
    if not config.no_review_enqueue:
        return "missing_ack:no_review_enqueue"
    if not config.no_table_loop:
        return "missing_ack:no_table_loop"
    if not config.no_behavior_memory:
        return "missing_ack:no_behavior_memory"
    if not GUI_SCRIPT.exists():
        return "gui_source_missing"
    if ".." in config.output_dir.parts:
        return "output_traversal_rejected"
    if "data\\coc_runner.db" in str(config.output_dir).replace("/", "\\").casefold():
        return "production_db_path_forbidden"
    if not config.name.strip():
        return "missing_executable_name"
    if any(char in config.name for char in "\\/:*?\"<>|"):
        return "unsafe_executable_name"
    return ""


def validate_tkinter_available(python_executable: Path = Path(sys.executable)) -> bool:
    result = subprocess.run(
        [str(python_executable), "-c", "import tkinter; print('tkinter-ok')"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.returncode == 0 and "tkinter-ok" in result.stdout


def detect_pyinstaller(python_executable: Path = Path(sys.executable)) -> JsonObject:
    result = subprocess.run(
        [str(python_executable), "-m", "PyInstaller", "--version"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    version = result.stdout.strip()
    return {
        "available": result.returncode == 0,
        "selected_packager": "PyInstaller" if result.returncode == 0 else "missing",
        "packager_version": version if result.returncode == 0 else "",
    }


def build_pyinstaller_command(config: GuiExeBuildConfig) -> list[str]:
    dist_root = config.output_dir / "dist"
    work_root = config.output_dir / "build"
    spec_root = config.output_dir / "spec"
    command = [
        str(config.python_executable),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        config.name,
        "--distpath",
        str(dist_root),
        "--workpath",
        str(work_root),
        "--specpath",
        str(spec_root),
        "--paths",
        str(SRC_ROOT),
        "--paths",
        str(PROJECT_ROOT),
        "--hidden-import",
        "tkinter",
        "--hidden-import",
        "tkinter.ttk",
        "--hidden-import",
        "tkinter.scrolledtext",
        str(GUI_SCRIPT),
    ]
    command.insert(5, "--onefile" if config.onefile else "--onedir")
    return command


def expected_exe_path(config: GuiExeBuildConfig) -> Path:
    dist_root = config.output_dir / "dist"
    if config.onefile:
        return dist_root / f"{config.name}.exe"
    return dist_root / config.name / f"{config.name}.exe"


def run_launch_smoke(
    exe_path: Path,
    output_dir: Path,
    *,
    seconds: float = 4.0,
    process_starter: Callable[[Path], subprocess.Popen[str]] | None = None,
) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not exe_path.exists():
        payload = _launch_payload(
            exe_path=exe_path,
            exe_launched=False,
            process_alive_seconds=0.0,
            process_terminated=True,
            failure_reason="exe_missing",
        )
        _write_launch_smoke(output_dir, payload)
        return payload
    starter = process_starter or _default_process_starter
    process = starter(exe_path)
    started = True
    _sleep(seconds)
    alive = process.poll() is None
    alive_seconds = seconds if alive else 0.0
    if alive:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
    payload = _launch_payload(
        exe_path=exe_path,
        exe_launched=started,
        process_alive_seconds=alive_seconds,
        process_terminated=process.poll() is not None,
        failure_reason="" if alive else "process_exited_before_smoke_window",
    )
    _write_launch_smoke(output_dir, payload)
    return payload


def _build_status(
    *,
    config: GuiExeBuildConfig,
    build_success: bool,
    failure_reason: str,
    command: Sequence[str],
    packager: Mapping[str, Any],
    install_attempted: bool,
    install_success: bool,
    exe_path: str,
    stdout_tail: str = "",
    stderr_tail: str = "",
) -> JsonObject:
    return {
        "build_id": "phase60c-cyber-cricket-gui-exe",
        "timestamp_utc": _utc_now_label(),
        "build_success": build_success,
        "failure_reason": failure_reason,
        "exe_path": exe_path,
        "executable_name": config.name,
        "onefile": config.onefile,
        "selected_packager": packager.get("selected_packager", "missing"),
        "packager_version": packager.get("packager_version", ""),
        "packager_available": bool(packager.get("available")),
        "install_attempted": install_attempted,
        "install_success": install_success,
        "output_dir": str(config.output_dir),
        "command": list(command),
        "dev_only": True,
        "raw_provider_body_persisted": False,
        "db_touched": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }


def _launch_payload(
    *,
    exe_path: Path,
    exe_launched: bool,
    process_alive_seconds: float,
    process_terminated: bool,
    failure_reason: str,
) -> JsonObject:
    return {
        "launch_smoke_id": "phase60c-cyber-cricket-gui-exe-launch-smoke",
        "timestamp_utc": _utc_now_label(),
        "exe_path": str(exe_path),
        "exe_launched": exe_launched,
        "process_alive_seconds": process_alive_seconds,
        "process_terminated": process_terminated,
        "failure_reason": failure_reason,
        "provider_called": False,
        "raw_provider_body_persisted": False,
        "db_touched": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _write_build_status(output_dir: Path, payload: Mapping[str, Any]) -> None:
    json_path = output_dir / STATUS_JSON_NAME
    md_path = output_dir / STATUS_MD_NAME
    report_payload = dict(payload)
    report_payload["status_json_path"] = str(json_path)
    report_payload["status_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(render_build_status_markdown(report_payload), encoding="utf-8")
    if isinstance(payload, dict):
        payload.clear()
        payload.update(report_payload)


def _write_launch_smoke(output_dir: Path, payload: Mapping[str, Any]) -> None:
    json_path = output_dir / LAUNCH_SMOKE_JSON_NAME
    md_path = output_dir / LAUNCH_SMOKE_MD_NAME
    report_payload = dict(payload)
    report_payload["launch_smoke_json_path"] = str(json_path)
    report_payload["launch_smoke_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(render_launch_smoke_markdown(report_payload), encoding="utf-8")
    if isinstance(payload, dict):
        payload.clear()
        payload.update(report_payload)


def render_build_status_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Cyber-cricket GUI EXE",
            "",
            "## 塞博斗蛐蛐 GUI EXE",
            "",
            "- Dev-only local launcher",
            "- Double-click to open the GUI",
            "- Start Ollama first if the model is not reachable",
            f"- Default model: {DEFAULT_PROVIDER_MODEL}",
            f"- build_success: `{payload.get('build_success')}`",
            f"- exe_path: `{payload.get('exe_path')}`",
            f"- selected_packager: `{payload.get('selected_packager')}`",
            f"- packager_version: `{payload.get('packager_version')}`",
            f"- install_attempted: `{payload.get('install_attempted')}`",
            f"- failure_reason: `{payload.get('failure_reason')}`",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def render_launch_smoke_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Cyber-cricket GUI EXE Launch Smoke",
            "",
            "## 塞博斗蛐蛐 GUI EXE 启动 smoke",
            "",
            f"- exe_launched: `{payload.get('exe_launched')}`",
            f"- process_alive_seconds: `{payload.get('process_alive_seconds')}`",
            f"- process_terminated: `{payload.get('process_terminated')}`",
            "- provider_called=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def _run_command(
    command: Sequence[str],
    cwd: Path,
    *,
    command_runner: CommandRunner | None = None,
) -> subprocess.CompletedProcess[str]:
    if command_runner is not None:
        return command_runner(command, cwd)
    return subprocess.run(
        list(command),
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _default_process_starter(exe_path: Path) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [str(exe_path)],
        cwd=PROJECT_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _sleep(seconds: float) -> None:
    import time

    time.sleep(seconds)


def _tail(value: str, *, limit: int = 2000) -> str:
    return str(value or "")[-limit:]


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
