from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from coc_runner import internal_local_launcher as launcher
from coc_runner import packaged_runtime, runtime_paths
from coc_runner.application.demo_play_loop import require_isolated_demo_database


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _runtime_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("COC_RUNNER_DB_URL", None)
    env["COC_RUNNER_LOCAL_LLM_ENABLED"] = "false"
    env["COC_RUNNER_DICE_BACKEND_MODE"] = "local"
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    return env


def test_portable_root_does_not_find_an_unrelated_repository(tmp_path: Path) -> None:
    (tmp_path / "src" / "coc_runner").mkdir(parents=True)
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "src" / "coc_runner" / "main.py").touch()
    install = tmp_path / "portable"
    exe = install / "CoCRunner.exe"
    assert launcher.resolve_project_root(
        executable_path=exe, frozen=True, cwd=tmp_path,
    ) == install
    assert launcher.resolve_project_root(
        executable_path=exe, frozen=True, env_project_root=str(tmp_path / "chosen"),
    ) == tmp_path / "chosen"


def test_frozen_runtime_uses_its_executable_and_not_a_venv(tmp_path: Path, monkeypatch) -> None:
    exe = tmp_path / "CoCRunner.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert launcher.default_service_python(tmp_path) == exe
    command = launcher.build_service_command(
        service_python=exe, project_root=tmp_path, port=8891, storage_mode="campaign",
    )
    assert command == [
        str(exe), "--runtime-service", "--project-root", str(tmp_path),
        "--runtime-storage-mode", "campaign", "--host", "127.0.0.1", "--port", "8891",
    ]
    assert "-m" not in command and "--reload" not in command
    external_python = tmp_path / "chosen-python.exe"
    assert launcher.build_service_command(service_python=external_python)[1:3] == ["-m", "uvicorn"]


@pytest.mark.parametrize("mode", ["demo", "campaign"])
def test_portable_stores_are_separate_and_outside_internal_resources(
    tmp_path: Path, monkeypatch, mode: str,
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    env = launcher.build_launcher_subprocess_env(tmp_path, _runtime_env(), storage_mode=mode)
    expected = (
        tmp_path / "local-data" / "campaigns.sqlite" if mode == "campaign"
        else tmp_path / "build-artifacts" / "local-launcher" / "coc_runner-launcher-demo.db"
    )
    assert env["COC_RUNNER_DB_URL"] == f"sqlite:///{expected.as_posix()}"
    assert "_internal" not in env["COC_RUNNER_DB_URL"]
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("url", [
    "sqlite:///./data/coc_runner.db", "sqlite:///./%64ata/coc_runner.db",
    "sqlite:///file:./data/coc_runner.db?mode=rwc&uri=true", "sqlite:///other.sqlite",
])
def test_portable_rejects_inherited_database_before_connection(
    tmp_path: Path, monkeypatch, url: str,
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    env = _runtime_env()
    env["COC_RUNNER_DB_URL"] = url
    with pytest.raises(ValueError):
        launcher.build_launcher_subprocess_env(tmp_path, env)
    assert not list(tmp_path.rglob("*.sqlite"))
    assert not (tmp_path / "data").exists()


def test_windowed_probe_uses_fixed_mode_and_file_not_stdout(tmp_path: Path, monkeypatch) -> None:
    exe = tmp_path / "CoCRunner.exe"
    exe.touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    observed: list[list[str]] = []

    def run(command, **kwargs):
        observed.append(command)
        kind = command[command.index("--runtime-probe") + 1]
        output = Path(command[command.index("--runtime-output") + 1])
        payload = (
            {"python_version": "3.12.0", "python_executable": str(exe)}
            if kind == "python" else {"app_importable": True, "uvicorn_available": True}
        )
        output.write_text(json.dumps(payload), encoding="utf-8")
        assert kwargs["timeout"] == launcher.ENV_PROBE_TIMEOUT_SECONDS
        assert kwargs["cwd"] == tmp_path
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(launcher.subprocess, "run", run)
    snapshot = launcher.collect_environment_snapshot(project_root=tmp_path, env=_runtime_env())
    assert snapshot.embedded_runtime and snapshot.python_available
    assert snapshot.app_importable and snapshot.uvicorn_available and not snapshot.error
    assert len(observed) == 2
    assert all("-c" not in command for command in observed)
    assert not list((tmp_path / ".tmp").glob("*.json"))


@pytest.mark.parametrize("failure", ["timeout", "empty", "list", "exit"])
def test_embedded_probe_fails_closed_and_cleans_temporary_result(
    tmp_path: Path, monkeypatch, failure: str,
) -> None:
    (tmp_path / ".tmp").mkdir()

    def run(command, **kwargs):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        if failure == "list":
            Path(command[-1]).write_text("[]", encoding="utf-8")
        return subprocess.CompletedProcess(command, 1 if failure == "exit" else 0, "", "")

    monkeypatch.setattr(launcher.subprocess, "run", run)
    payload, error = launcher._run_embedded_probe(
        service_python=tmp_path / "CoCRunner.exe", script=launcher._APP_PROBE_SCRIPT,
        project_root=tmp_path, env=_runtime_env(), timeout_seconds=1,
    )
    assert payload is None and error
    assert not list((tmp_path / ".tmp").iterdir())


def test_embedded_probe_cannot_run_arbitrary_code(tmp_path: Path, monkeypatch) -> None:
    run = Mock()
    monkeypatch.setattr(launcher.subprocess, "run", run)
    payload, error = launcher._run_embedded_probe(
        service_python=tmp_path / "CoCRunner.exe", script="arbitrary code",
        project_root=tmp_path, env={}, timeout_seconds=1,
    )
    assert payload is None and error
    run.assert_not_called()


@pytest.mark.parametrize("arguments", [
    ["--runtime-service", "--host", "0.0.0.0"],
    ["--runtime-service", "--host", "example.test"],
    ["--runtime-service", "--port", "0"],
    ["--runtime-service", "--port", "65536"],
    ["--runtime-probe", "python"],
    ["--runtime-probe", "python", "--runtime-output", "../escaped.json"],
    ["--runtime-service", "--smoke-json"],
])
def test_runtime_rejects_unsafe_arguments_before_app_import(
    tmp_path: Path, monkeypatch, arguments: list[str],
) -> None:
    run = Mock()
    monkeypatch.setattr(packaged_runtime, "run_packaged_runtime", run)
    assert launcher.main(["--project-root", str(tmp_path), *arguments]) == 1
    run.assert_not_called()
    assert not list(tmp_path.rglob("*.sqlite"))


def test_runtime_resource_and_data_roots_are_distinct(tmp_path: Path, monkeypatch) -> None:
    data_root = tmp_path / "portable"
    data_root.mkdir()
    monkeypatch.chdir(data_root)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(data_root / "_internal"), raising=False)
    assert runtime_paths.runtime_project_root() == data_root
    assert runtime_paths.bundled_resource_root() == data_root / "_internal"


def test_fog_harbor_is_playable_in_the_exact_local_campaign_store(tmp_path: Path, monkeypatch) -> None:
    from coc_runner.api.routes import web_app
    from coc_runner.config import Settings
    from coc_runner.main import create_app
    from tests.test_fog_harbor_demo_play_loop import (
        _create_fog_harbor_session, _start_session, _submit_action, _prepare_draft, _review_draft,
    )

    monkeypatch.setattr(web_app, "runtime_project_root", lambda: tmp_path)
    campaign = tmp_path / "local-data" / "campaigns.sqlite"
    with TestClient(create_app(Settings(db_url=f"sqlite:///{campaign.as_posix()}"))) as client:
        session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
        _start_session(client, session_id, keeper_id)
        _submit_action(client, session_id, investigator_id, "我沿码头调查潮湿脚印。")
        draft = _prepare_draft(client, session_id)
        _review_draft(client, session_id, keeper_id, str(draft["draft_id"]), decision="approve", final_text=str(draft["draft_text"]))
        saved = client.app.state.session_service.snapshot_session(session_id)
        assert saved["status"] == "active"
        assert any(c["status"] != "undiscovered" for c in saved["scenario"]["clues"])
        before = saved["state_version"]
        client.get(f"/app/sessions/{session_id}/keeper")
        assert client.app.state.session_service.snapshot_session(session_id)["state_version"] == before
    assert campaign.is_file() and not (tmp_path / "data").exists()


@pytest.mark.parametrize("path", ["local-data/other.sqlite", "local-data/archive/campaigns.sqlite", "data/coc_runner.db", "../local-data/campaigns.sqlite"])
def test_campaign_guard_does_not_allow_other_database_paths(tmp_path: Path, path: str) -> None:
    with pytest.raises(ValueError, match="database_not_isolated"):
        require_isolated_demo_database(f"sqlite:///./{path}", project_root=tmp_path)
    assert require_isolated_demo_database(
        f"sqlite:///{(tmp_path / 'local-data' / 'campaigns.sqlite').as_posix()}", project_root=tmp_path,
    ) == tmp_path / "local-data" / "campaigns.sqlite"


def test_packaged_probe_handles_missing_windowed_streams(tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "probe.json"
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    try:
        assert packaged_runtime.run_packaged_runtime(host="127.0.0.1", port=8000, probe="python", output_path=output) == 0
        assert json.loads(output.read_text())["python_version"]
    finally:
        if sys.stdout is not None:
            sys.stdout.close()
        if sys.stderr is not None:
            sys.stderr.close()


def test_packaged_service_entry_starts_without_a_launcher_window_and_restores_campaign(tmp_path: Path) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [
        sys.executable, "-m", "coc_runner.internal_local_launcher", "--runtime-service",
        "--project-root", str(tmp_path), "--runtime-storage-mode", "campaign", "--port", str(port),
    ]
    origin = f"http://127.0.0.1:{port}"
    for attempt in range(2):
        with (tmp_path / f"service-{attempt}.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, env=_runtime_env(), cwd=tmp_path, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        pytest.fail((tmp_path / f"service-{attempt}.log").read_text(encoding="utf-8"))
                    if launcher.probe_healthz(origin + "/healthz"):
                        break
                    time.sleep(0.1)
                else:
                    pytest.fail("Embedded service did not start in time")
                with httpx.Client(base_url=origin, headers={"origin": origin}) as client:
                    if attempt:
                        client.cookies.update(cookies)
                    assert client.get("/app/setup").status_code == 200
                    if attempt == 0:
                        created = client.post("/app/setup", data={
                            "start_request_id": "b" * 32, "keeper_name": "便携主持人",
                            "scenario_template": "whispering_guesthouse", "investigator_1_name": "林舟",
                        })
                        assert created.status_code == 303
                        workspace = created.headers["location"]
                        cookies = dict(client.cookies)
                    else:
                        page = client.get(workspace)
                        assert page.status_code == 200 and "林舟" in page.text
                        assert "便携主持人" in page.text
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
    assert (tmp_path / "local-data" / "campaigns.sqlite").is_file()
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / ".venv").exists()
