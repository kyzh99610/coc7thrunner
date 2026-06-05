from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from scripts.build_ai_sandbox_cyber_cricket_gui_exe import (
    DEFAULT_EXE_NAME,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_PROVIDER_MODEL,
    GUI_SCRIPT,
    LAUNCH_SMOKE_JSON_NAME,
    LAUNCH_SMOKE_MD_NAME,
    STATUS_JSON_NAME,
    STATUS_MD_NAME,
    GuiExeBuildConfig,
    build_gui_exe,
    build_pyinstaller_command,
    expected_exe_path,
    render_build_status_markdown,
    render_launch_smoke_markdown,
    run_launch_smoke,
    validate_build_config,
)


def test_build_config_defaults_to_dev_only_output_and_name() -> None:
    config = GuiExeBuildConfig()

    assert config.output_dir == DEFAULT_OUTPUT_DIR
    assert config.name == DEFAULT_EXE_NAME
    assert config.onefile is False


def test_build_config_requires_dev_only_ack() -> None:
    assert validate_build_config(GuiExeBuildConfig()) == "missing_ack:dev_only"


def test_build_config_validates_gui_source_path() -> None:
    assert GUI_SCRIPT.exists() is True
    assert validate_build_config(_config()) == ""


def test_build_config_rejects_production_db_output_path() -> None:
    config = _config(output_dir=Path("data") / "coc_runner.db")

    assert validate_build_config(config) == "production_db_path_forbidden"


def test_build_config_rejects_unsafe_executable_name() -> None:
    config = _config(name="bad/name")

    assert validate_build_config(config) == "unsafe_executable_name"


def test_build_command_contains_gui_script_and_dev_paths(tmp_path: Path) -> None:
    config = _config(output_dir=tmp_path)
    command = build_pyinstaller_command(config)
    command_text = " ".join(command)

    assert str(GUI_SCRIPT) in command
    assert "--onedir" in command
    assert "--windowed" in command
    assert "--name" in command
    assert DEFAULT_EXE_NAME in command
    assert str(tmp_path / "dist") in command
    assert "data/coc_runner.db" not in command_text.replace("\\", "/")


def test_build_command_can_use_onefile(tmp_path: Path) -> None:
    command = build_pyinstaller_command(_config(output_dir=tmp_path, onefile=True))

    assert "--onefile" in command


def test_expected_exe_path_uses_onedir_layout(tmp_path: Path) -> None:
    config = _config(output_dir=tmp_path)

    assert expected_exe_path(config) == tmp_path / "dist" / DEFAULT_EXE_NAME / (
        DEFAULT_EXE_NAME + ".exe"
    )


def test_build_script_detects_missing_pyinstaller_cleanly(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    import scripts.build_ai_sandbox_cyber_cricket_gui_exe as builder

    monkeypatch.setattr(builder, "validate_tkinter_available", lambda _: True)
    monkeypatch.setattr(
        builder,
        "detect_pyinstaller",
        lambda _: {
            "available": False,
            "selected_packager": "missing",
            "packager_version": "",
        },
    )

    payload = build_gui_exe(_config(output_dir=tmp_path))

    assert payload["build_success"] is False
    assert payload["failure_reason"] == "pyinstaller_missing"
    assert payload["packager_available"] is False
    assert (tmp_path / STATUS_JSON_NAME).exists()
    assert (tmp_path / STATUS_MD_NAME).exists()


def test_build_script_writes_success_status_json(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    import scripts.build_ai_sandbox_cyber_cricket_gui_exe as builder

    config = _config(output_dir=tmp_path)
    exe_path = expected_exe_path(config)

    def fake_runner(command: list[str] | tuple[str, ...], cwd: Path) -> subprocess.CompletedProcess[str]:
        exe_path.parent.mkdir(parents=True, exist_ok=True)
        exe_path.write_text("fake-exe", encoding="utf-8")
        return subprocess.CompletedProcess(list(command), 0, stdout="ok", stderr="")

    monkeypatch.setattr(builder, "validate_tkinter_available", lambda _: True)
    monkeypatch.setattr(
        builder,
        "detect_pyinstaller",
        lambda _: {
            "available": True,
            "selected_packager": "PyInstaller",
            "packager_version": "6.19.0",
        },
    )

    payload = build_gui_exe(config, command_runner=fake_runner)
    status = json.loads((tmp_path / STATUS_JSON_NAME).read_text(encoding="utf-8"))

    assert payload["build_success"] is True
    assert status["dev_only"] is True
    assert status["production_db_touched"] is False
    assert status["canonical_state_mutated"] is False
    assert status["review_enqueued"] is False
    assert status["table_loop_used"] is False
    assert status["behavior_memory_updated"] is False
    assert status["exe_path"].endswith(DEFAULT_EXE_NAME + ".exe")


def test_build_markdown_contains_human_friendly_exe_guidance() -> None:
    markdown = render_build_status_markdown(
        {
            "build_success": True,
            "exe_path": "dist/app.exe",
            "selected_packager": "PyInstaller",
            "packager_version": "6.19.0",
            "install_attempted": False,
            "failure_reason": "",
        }
    )

    assert "Cyber-cricket GUI EXE" in markdown
    assert "塞博斗蛐蛐 GUI EXE" in markdown
    assert "Dev-only local launcher" in markdown
    assert "Double-click to open the GUI" in markdown
    assert "Start Ollama first if the model is not reachable" in markdown
    assert DEFAULT_PROVIDER_MODEL in markdown
    assert "No production DB" in markdown
    assert "No canonical mutation" in markdown
    assert "No review enqueue" in markdown
    assert "No table-loop" in markdown
    assert "No behavior memory update" in markdown


def test_launch_smoke_records_exe_lifecycle(tmp_path: Path) -> None:
    exe_path = tmp_path / "app.exe"
    exe_path.write_text("fake", encoding="utf-8")
    process = FakeProcess()

    payload = run_launch_smoke(
        exe_path,
        tmp_path,
        seconds=3.0,
        process_starter=lambda _: process,
    )

    assert payload["exe_launched"] is True
    assert payload["process_alive_seconds"] == 3.0
    assert payload["process_terminated"] is True
    assert payload["provider_called"] is False
    assert payload["db_touched"] is False
    assert payload["production_db_touched"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False
    assert process.terminated is True
    assert (tmp_path / LAUNCH_SMOKE_JSON_NAME).exists()
    assert (tmp_path / LAUNCH_SMOKE_MD_NAME).exists()


def test_launch_smoke_markdown_contains_boundary_copy() -> None:
    markdown = render_launch_smoke_markdown(
        {
            "exe_launched": True,
            "process_alive_seconds": 4.0,
            "process_terminated": True,
        }
    )

    assert "Cyber-cricket GUI EXE Launch Smoke" in markdown
    assert "塞博斗蛐蛐 GUI EXE 启动 smoke" in markdown
    assert "provider_called=false" in markdown
    assert "No production DB" in markdown
    assert "No table-loop" in markdown


def test_status_artifacts_avoid_forbidden_markers() -> None:
    text = "\n".join(
        (
            render_build_status_markdown({"build_success": True}),
            render_launch_smoke_markdown({"exe_launched": True}),
        )
    )

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "production_ai_enabled",
        "canonical_progression",
    ):
        assert marker not in text


def test_source_has_no_production_service_imports() -> None:
    source = Path("scripts/build_ai_sandbox_cyber_cricket_gui_exe.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "SessionLocal" not in import_lines
    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines
    assert "canonical" not in import_lines


class FakeProcess:
    def __init__(self) -> None:
        self.terminated = False

    def poll(self) -> int | None:
        return 0 if self.terminated else None

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def kill(self) -> None:
        self.terminated = True


def _config(**overrides: object) -> GuiExeBuildConfig:
    values: dict[str, object] = {
        "dev_only_ack": True,
        "no_production_db": True,
        "no_canonical_mutation": True,
        "no_review_enqueue": True,
        "no_table_loop": True,
        "no_behavior_memory": True,
    }
    values.update(overrides)
    return GuiExeBuildConfig(**values)
