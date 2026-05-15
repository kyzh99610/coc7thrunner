from __future__ import annotations

import json
import socket
import sqlite3
import threading
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli import ai_sandbox_one_round_real_localhost_dry_run_smoke
from coc_runner.cli.ai_sandbox_one_round_real_localhost_dry_run_smoke import (
    run_ai_sandbox_one_round_real_localhost_dry_run_smoke,
)


SESSION_ID = "session-realish-localhost-smoke"
BASE_STATE_VERSION = 1
RAW_MARKERS = (
    "raw provider body",
    "raw transport text",
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "session_json",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
)
DIRECT_MARKERS = (
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "autonomous campaign",
    "production ai enabled",
)


def test_cli_with_mocked_transport_writes_all_five_artifacts(tmp_path: Path) -> None:
    code, stdout, stderr, output_dir = _run(tmp_path)

    assert code == 0, stderr
    assert json.loads(stdout)["success"] is True
    assert (output_dir / "live-shadow-loop-read-model.json").exists()
    assert (output_dir / "live-shadow-loop-preview.md").exists()
    assert (output_dir / "live-shadow-loop-report.html").exists()
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    assert (output_dir / "live-shadow-loop-smoke-placeholder.json").exists()


def test_stdout_contains_mock_transport_and_real_localhost_boundaries(tmp_path: Path) -> None:
    code, stdout, _, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert "mock_transport=true" in stdout
    assert "real_transport=false" in stdout
    assert "mocked_http_transport=true" in stdout
    assert "real_network_call=false" in stdout
    assert "real_localhost_dry_run=true" in stdout
    assert "copied_db=true" in stdout
    assert "not_authoritative=true" in stdout
    assert "canonical_state_mutated=false" in stdout
    assert payload["mock_transport"] is True
    assert payload["real_transport"] is False
    assert payload["mocked_http_transport"] is True
    assert payload["real_network_call"] is False
    assert payload["real_localhost_dry_run"] is True
    assert payload["copied_db"] is True
    assert payload["not_authoritative"] is True
    assert payload["canonical_state_mutated"] is False


def test_stdout_contains_artifact_paths_and_safe_flags(tmp_path: Path) -> None:
    code, stdout, _, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["stop_reason"] == "max_rounds_reached"
    assert payload["db_unchanged"] is True
    assert payload["outputs"]["read_model_json"].endswith("live-shadow-loop-read-model.json")
    assert payload["outputs"]["report_html"].endswith("live-shadow-loop-report.html")
    assert payload["no_db_write"] is True
    assert payload["no_process_manager"] is True
    assert payload["no_retry"] is True


def test_json_artifact_contains_copied_db_real_localhost_and_mock_metadata(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    text = (output_dir / "live-shadow-loop-read-model.json").read_text(encoding="utf-8")
    payload = json.loads(text)

    assert payload["canonical_state_mutated"] is False
    assert payload["not_authoritative"] is True
    assert payload["requires_human_review"] is True
    assert payload["db_unchanged"] is True
    assert "copied DB" in text
    assert "real localhost dry-run" in text
    assert "mock transport" in text


def test_markdown_artifact_contains_fake_visible_summary_and_boundaries(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    markdown = (output_dir / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "fake visible summary" in markdown
    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_html_artifact_contains_live_shadow_loop_preview_heading(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    html = (output_dir / "live-shadow-loop-report.html").read_text(encoding="utf-8")

    assert "AI Sandbox Live Shadow Loop Preview" in html


def test_real_transport_mode_uses_actual_http_transport_with_fake_server(tmp_path: Path) -> None:
    with _fake_cli_server() as server:
        code, stdout, stderr, output_dir = _run(
            tmp_path,
            **_real_transport_overrides(base_url=server.url),
        )
    payload = json.loads(stdout)
    artifacts = _artifact_text(output_dir)

    assert code == 0, stderr
    assert payload["real_transport"] is True
    assert payload["mock_transport"] is False
    assert payload["mocked_http_transport"] is False
    assert payload["actual_http_transport"] is True
    assert payload["test_http_server"] is True
    assert payload["real_network_call"] is None
    assert payload["real_localhost_provider_touched"] is False
    assert payload["transport_call_count"] == 2
    assert payload["transport_calls_by_actor"] == {
        "investigator-1": 1,
        "keeper": 1,
    }
    assert server.call_count == 2
    assert "real_transport=true" in stdout
    assert "actual_http_transport=true" in stdout
    assert "test_http_server=true" in stdout
    assert "real_transport=true" in artifacts
    assert "actual_http_transport=true" in artifacts
    assert "test_http_server=true" in artifacts
    assert "no process manager" in artifacts
    assert "no retry" in artifacts
    assert "raw body never persisted" in artifacts


def test_missing_transport_mode_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, mock_transport=False)

    assert code == 2
    assert "missing_transport_mode" in stderr


def test_both_mock_and_real_transport_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        real_transport=True,
        localhost_endpoint_ack=True,
        shim_model_already_running_ack=True,
        operator_verified_endpoint_ack=True,
        raw_body_never_persisted_ack=True,
    )

    assert code == 2
    assert "multiple_transport_modes" in stderr


def test_missing_copied_db_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, copied_db_ack=False)

    assert code == 2
    assert "copied_db_ack_required" in stderr


def test_missing_allow_localhost_provider_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, allow_localhost_provider=False)

    assert code == 2
    assert "allow_localhost_provider_required" in stderr


def test_missing_no_process_manager_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_process_manager=False)

    assert code == 2
    assert "no_process_manager_required" in stderr


def test_missing_no_retry_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_retry=False)

    assert code == 2
    assert "no_retry_required" in stderr


def test_real_transport_missing_localhost_endpoint_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(localhost_endpoint_ack=False),
    )

    assert code == 2
    assert "localhost_endpoint_ack_required" in stderr


def test_real_transport_missing_shim_model_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(shim_model_already_running_ack=False),
    )

    assert code == 2
    assert "shim_model_already_running_ack_required" in stderr


def test_real_transport_missing_operator_verified_endpoint_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(operator_verified_endpoint_ack=False),
    )

    assert code == 2
    assert "operator_verified_endpoint_ack_required" in stderr


def test_real_transport_missing_raw_body_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(raw_body_never_persisted_ack=False),
    )

    assert code == 2
    assert "raw_body_never_persisted_ack_required" in stderr


def test_real_transport_missing_copied_db_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(copied_db_ack=False),
    )

    assert code == 2
    assert "copied_db_ack_required" in stderr


def test_real_transport_missing_allow_localhost_provider_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(allow_localhost_provider=False),
    )

    assert code == 2
    assert "allow_localhost_provider_required" in stderr


def test_real_transport_non_localhost_base_url_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(base_url="https://example.com/generate"),
    )

    assert code == 2
    assert "non_localhost_base_url" in stderr


def test_real_transport_data_coc_runner_db_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(
            db_url="sqlite:///D:/dev/coc7thrunner/data/coc_runner.db",
            create_db=False,
        ),
    )

    assert code == 2
    assert "production_db_path_rejected" in stderr


def test_real_transport_timeout_too_high_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(timeout_seconds="121"),
    )

    assert code == 2
    assert "invalid_timeout_seconds" in stderr


def test_real_transport_missing_no_process_manager_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(no_process_manager=False),
    )

    assert code == 2
    assert "no_process_manager_required" in stderr


def test_real_transport_missing_no_retry_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        **_real_transport_overrides(no_retry=False),
    )

    assert code == 2
    assert "no_retry_required" in stderr


def test_non_localhost_base_url_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, base_url="https://example.com/generate")

    assert code == 2
    assert "non_localhost_base_url" in stderr


def test_data_coc_runner_db_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        db_url="sqlite:///D:/dev/coc7thrunner/data/coc_runner.db",
        create_db=False,
    )

    assert code == 2
    assert "production_db_path_rejected" in stderr


def test_same_keeper_player_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, player_actor="keeper")

    assert code == 2
    assert "duplicate_actor_id" in stderr


def test_timeout_zero_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, timeout_seconds="0")

    assert code == 2
    assert "invalid_timeout_seconds" in stderr


def test_timeout_too_high_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, timeout_seconds="121")

    assert code == 2
    assert "invalid_timeout_seconds" in stderr


def test_output_dir_traversal_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, output_dir=Path("..") / "outside")

    assert code == 2
    assert "unsafe_output_dir" in stderr


def test_missing_dry_run_only_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, dry_run_only=False)

    assert code == 2
    assert "dry_run_only_required" in stderr


def test_missing_no_auto_approve_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_auto_approve=False)

    assert code == 2
    assert "no_auto_approve_required" in stderr


def test_missing_no_table_loop_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_table_loop=False)

    assert code == 2
    assert "no_table_loop_required" in stderr


def test_missing_no_review_enqueue_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_review_enqueue=False)

    assert code == 2
    assert "no_review_enqueue_required" in stderr


def test_retry_flag_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, extra_args=["--retry", "2"])

    assert code == 2
    assert "retry_rejected" in stderr


def test_process_start_flags_rejected(tmp_path: Path) -> None:
    for flag in ("--process-manager", "--start-shim", "--start-model"):
        code, _, stderr, _ = _run(tmp_path / flag.removeprefix("--"), extra_args=[flag])

        assert code == 2
        assert "rejected" in stderr


def test_max_rounds_other_than_one_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, max_rounds="2")

    assert code == 2
    assert "invalid_max_rounds" in stderr


def test_artifacts_exclude_raw_transport_provider_and_session_text(tmp_path: Path) -> None:
    code, stdout, _, output_dir = _run(tmp_path)
    text = (stdout + _artifact_text(output_dir)).casefold()

    assert code == 0
    for marker in RAW_MARKERS:
        assert marker not in text


def test_artifacts_exclude_secret_private_direct_mutation_and_table_loop_markers(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    text = _strip_allowed_boundary_phrases(_artifact_text(output_dir))

    for marker in (*RAW_MARKERS, *DIRECT_MARKERS):
        assert marker not in text


def test_cli_uses_mocked_transport_only_and_no_retry(tmp_path: Path) -> None:
    code, stdout, _, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["mock_transport"] is True
    assert payload["real_localhost_provider_touched"] is False
    assert payload["transport_call_count"] == 2
    assert payload["transport_calls_by_actor"] == {
        "investigator-1": 1,
        "keeper": 1,
    }


def test_real_transport_mode_uses_test_http_server_and_no_provider(tmp_path: Path) -> None:
    with _fake_cli_server() as server:
        code, stdout, _, _ = _run(
            tmp_path,
            **_real_transport_overrides(base_url=server.url),
        )
    payload = json.loads(stdout)

    assert code == 0
    assert payload["real_transport"] is True
    assert payload["mocked_http_transport"] is False
    assert payload["actual_http_transport"] is True
    assert payload["test_http_server"] is True
    assert payload["real_localhost_provider_touched"] is False
    assert payload["transport_call_count"] == 2
    assert server.call_count == 2


def test_real_transport_provider_error_writes_safe_artifact_and_no_retry(tmp_path: Path) -> None:
    with _fake_cli_server(status=500, body=b"raw_provider_envelope private_notes") as server:
        code, stdout, stderr, output_dir = _run(
            tmp_path,
            **_real_transport_overrides(base_url=server.url),
        )
    text = (stdout + stderr + _artifact_text(output_dir)).casefold()
    payload = json.loads(stdout)

    assert code == 2
    assert payload["stop_reason"] == "provider_error"
    assert payload["transport_call_count"] == 1
    assert server.call_count == 1
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    for marker in RAW_MARKERS:
        assert marker not in text


def test_real_transport_invalid_json_fails_closed_and_writes_safe_artifact(tmp_path: Path) -> None:
    with _fake_cli_server(status=200, body=b"not json raw_model_output") as server:
        code, stdout, stderr, output_dir = _run(
            tmp_path,
            **_real_transport_overrides(base_url=server.url),
        )
    text = (stdout + stderr + _artifact_text(output_dir)).casefold()
    payload = json.loads(stdout)

    assert code == 2
    assert payload["stop_reason"] in {"validation_rejected", "provider_error"}
    assert payload["transport_call_count"] == 1
    assert server.call_count == 1
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    for marker in RAW_MARKERS:
        assert marker not in text


def test_real_transport_timeout_fails_closed_and_writes_safe_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_urlopen(request: object, timeout: object) -> object:
        raise socket.timeout("timeout raw_provider_envelope")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    code, stdout, stderr, output_dir = _run(
        tmp_path,
        **_real_transport_overrides(
            base_url="http://127.0.0.1:11500/generate",
        ),
    )
    text = (stdout + stderr + _artifact_text(output_dir)).casefold()
    payload = json.loads(stdout)

    assert code == 2
    assert payload["stop_reason"] == "timeout"
    assert payload["transport_call_count"] == 1
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    for marker in RAW_MARKERS:
        assert marker not in text


def test_real_transport_unsafe_marker_fails_closed_without_raw_body(tmp_path: Path) -> None:
    with _fake_cli_server(
        status=200,
        body=_json_bytes({"proposal": {"summary": "raw_model_output"}}),
    ) as server:
        code, stdout, stderr, output_dir = _run(
            tmp_path,
            **_real_transport_overrides(base_url=server.url),
        )
    text = (stdout + stderr + _artifact_text(output_dir)).casefold()
    payload = json.loads(stdout)

    assert code == 2
    assert payload["stop_reason"] == "safety_stop"
    assert payload["transport_call_count"] == 1
    assert server.call_count == 1
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    for marker in RAW_MARKERS:
        assert marker not in text


def test_cli_has_no_forbidden_state_or_table_imports() -> None:
    source = _source_text()

    assert "SessionService" not in source
    assert "repository" not in source.casefold()
    assert "review_service" not in source
    assert "approve_service" not in source
    assert "table_loop_service" not in source
    assert "from coc_runner.api" not in source
    assert "fastapi" not in source.casefold()
    assert "electron" not in source.casefold()


def test_cli_has_no_real_transport_or_process_imports() -> None:
    source = _source_text()
    lowered = source.casefold()

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "AiModelOutputAdapter" not in source
    assert "import requests" not in lowered
    assert "http.client" not in lowered
    assert "urllib.request" not in lowered
    assert "socket" not in lowered
    assert "subprocess" not in lowered
    assert "popen" not in lowered
    assert "llama" not in lowered
    assert "ollama" not in lowered


def _real_transport_overrides(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "mock_transport": False,
        "real_transport": True,
        "test_http_server": True,
        "localhost_endpoint_ack": True,
        "shim_model_already_running_ack": True,
        "operator_verified_endpoint_ack": True,
        "raw_body_never_persisted_ack": True,
    }
    payload.update(overrides)
    return payload


def _run(
    tmp_path: Path,
    **overrides: object,
) -> tuple[int, str, str, Path]:
    db_path = tmp_path / "phase16v-copied.db"
    output_dir = Path(overrides.pop("output_dir", tmp_path / "artifacts"))
    create_db = bool(overrides.pop("create_db", True))
    db_url_value = overrides.pop("db_url", _db_url(db_path))
    db_url = None if db_url_value is None else str(db_url_value)
    if create_db:
        tmp_path.mkdir(parents=True, exist_ok=True)
        _write_session_db(db_path)
    stdout = StringIO()
    stderr = StringIO()
    code = run_ai_sandbox_one_round_real_localhost_dry_run_smoke(
        _args(output_dir, db_url, **overrides),
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue(), output_dir


def _args(
    output_dir: Path,
    db_url: str | None,
    **overrides: object,
) -> list[str]:
    payload = {
        "db_url": db_url,
        "session_id": SESSION_ID,
        "keeper_actor": "keeper",
        "player_actor": "investigator-1",
        "base_url": "http://127.0.0.1:11500/generate",
        "timeout_seconds": "30",
        "output_dir": str(output_dir),
        "copied_db_ack": True,
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "allow_localhost_provider": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "no_process_manager": True,
        "no_retry": True,
        "mock_transport": True,
        "real_transport": False,
        "localhost_endpoint_ack": False,
        "shim_model_already_running_ack": False,
        "operator_verified_endpoint_ack": False,
        "raw_body_never_persisted_ack": False,
        "test_http_server": False,
        "max_rounds": "1",
        "extra_args": (),
    }
    payload.update(overrides)
    args: list[str] = []
    for flag, key in (
        ("--db-url", "db_url"),
        ("--session-id", "session_id"),
        ("--keeper-actor", "keeper_actor"),
        ("--player-actor", "player_actor"),
        ("--base-url", "base_url"),
        ("--timeout-seconds", "timeout_seconds"),
        ("--output-dir", "output_dir"),
    ):
        if payload.get(key) is not None:
            args.extend([flag, str(payload[key])])
    for flag, key in (
        ("--copied-db-ack", "copied_db_ack"),
        ("--shadow-preview-ack", "shadow_preview_ack"),
        ("--drift-warning-ack", "drift_warning_ack"),
        ("--allow-localhost-provider", "allow_localhost_provider"),
        ("--dry-run-only", "dry_run_only"),
        ("--no-auto-approve", "no_auto_approve"),
        ("--no-table-loop", "no_table_loop"),
        ("--no-review-enqueue", "no_review_enqueue"),
        ("--no-process-manager", "no_process_manager"),
        ("--no-retry", "no_retry"),
        ("--mock-transport", "mock_transport"),
        ("--real-transport", "real_transport"),
        ("--localhost-endpoint-ack", "localhost_endpoint_ack"),
        ("--shim-model-already-running-ack", "shim_model_already_running_ack"),
        ("--operator-verified-endpoint-ack", "operator_verified_endpoint_ack"),
        ("--raw-body-never-persisted-ack", "raw_body_never_persisted_ack"),
        ("--test-http-server", "test_http_server"),
    ):
        if payload.get(key):
            args.append(flag)
    if payload.get("max_rounds") is not None:
        args.extend(["--max-rounds", str(payload["max_rounds"])])
    args.extend(str(value) for value in payload.get("extra_args", ()))
    return args


def _write_session_db(path: Path) -> None:
    payload = {
        "session_id": SESSION_ID,
        "state_version": BASE_STATE_VERSION,
        "draft_actions": [],
        "reviewed_actions": [],
        "authoritative_actions": [],
        "scene": "safe tmp copied fixture",
    }
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL, session_json TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO sessions (session_id, current_version, session_json) VALUES (?, ?, ?)",
            (SESSION_ID, BASE_STATE_VERSION, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
        )


def _db_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _artifact_text(output_dir: Path) -> str:
    if not output_dir.exists():
        return ""
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_dir.glob("live-shadow-loop-*")
        if path.is_file() and path.suffix in {".json", ".md", ".html"}
    )


def _strip_allowed_boundary_phrases(text: str) -> str:
    normalized = text.casefold()
    for phrase in (
        "no_auto_approve",
        "no auto approve",
        "no-auto-approve",
        "no_table_loop",
        "no table-loop",
        "no table loop",
        "no-table-loop",
    ):
        normalized = normalized.replace(phrase, "")
    return normalized


def _source_text() -> str:
    return Path(ai_sandbox_one_round_real_localhost_dry_run_smoke.__file__).read_text(encoding="utf-8")


@contextmanager
def _fake_cli_server(
    *,
    status: int = 200,
    body: bytes | None = None,
    body_factory: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
) -> Iterator[_ServerState]:
    state = _ServerState()
    response_factory = body_factory or _realish_cli_response

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw_request = self.rfile.read(length).decode("utf-8")
            request_payload = json.loads(raw_request)
            state.requests.append(request_payload)
            response_body = (
                body
                if body is not None
                else _json_bytes(response_factory(request_payload))
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_port}/generate"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _ServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[Mapping[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)


def _realish_cli_response(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    actor_id = str(payload.get("actor_id", "unknown"))
    role = str(payload.get("role", "player"))
    visible_summary = payload.get("visible_summary")
    visible_summary_payload = (
        visible_summary if isinstance(visible_summary, Mapping) else {}
    )
    proposal_kind = "keeper_prompt" if role == "keeper" else "player_intent"
    return {
        "result_status": "dry_run_valid",
        "actor_id": actor_id,
        "role": role,
        "proposal": {
            "kind": proposal_kind,
            "summary": (
                f"{actor_id} actual HTTP transport test HTTP server proposal "
                "for copied DB smoke; raw body never persisted; not authoritative; "
                "no DB write; no model call; no auto approve; no table-loop; "
                "requires human review."
            ),
            "rationale": "Controlled fake HTTP server only; waits for human review.",
            "actions": [
                {
                    "label": "Describe visible room details",
                    "intent": "observe",
                    "target": "public scene",
                }
            ],
            "fingerprint": f"phase17d-proposal-{actor_id}",
        },
        "validation": {"is_valid": True, "warnings": []},
        "trace": {
            "result_status": "dry_run_valid",
            "state_version_before": BASE_STATE_VERSION,
            "state_version_after": BASE_STATE_VERSION,
            "canonical_state_mutated": False,
            "context_fingerprint": str(
                visible_summary_payload.get("context_fingerprint") or ""
            ),
            "visible_summary_fingerprint": str(
                visible_summary_payload.get("summary_fingerprint") or ""
            ),
            "proposal_fingerprint": f"phase17d-proposal-{actor_id}",
        },
        "provider_error": None,
        "canonical_state_mutated": False,
    }


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
