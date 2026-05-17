from __future__ import annotations

import io
import json
import socket
import threading
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_provider_backed_one_round_preview import (
    run_ai_sandbox_provider_backed_one_round_preview,
)


REQUIRED_FLAGS = (
    "--mock-provider",
    "--one-round-only",
    "--sandbox-only-ack",
    "--non-authoritative-ack",
    "--provider-backed-shape-ack",
    "--raw-body-never-persisted-ack",
    "--no-real-provider",
    "--no-db-write",
    "--no-process-manager",
    "--no-retry",
    "--no-auto-approve",
    "--no-table-loop",
    "--no-review-enqueue",
)

REAL_REQUIRED_FLAGS = (
    "--real-provider",
    "--one-round-only",
    "--sandbox-only-ack",
    "--non-authoritative-ack",
    "--provider-backed-shape-ack",
    "--raw-body-never-persisted-ack",
    "--localhost-endpoint-ack",
    "--shim-model-already-running-ack",
    "--operator-verified-endpoint-ack",
    "--no-db-write",
    "--no-process-manager",
    "--no-retry",
    "--no-auto-approve",
    "--no-table-loop",
    "--no-review-enqueue",
)


def _args(
    output_dir: Path | str,
    *,
    scripted_stop: str = "none",
    omit: set[str] | None = None,
) -> list[str]:
    omitted = omit or set()
    args = [
        "--sample",
        "fog-hotel-provider-one-round",
        "--output-dir",
        str(output_dir),
        "--scripted-stop",
        scripted_stop,
    ]
    args.extend(flag for flag in REQUIRED_FLAGS if flag not in omitted)
    return args


def _run_cli(
    output_dir: Path | str,
    *,
    scripted_stop: str = "none",
    omit: set[str] | None = None,
) -> tuple[int, dict[str, Any], str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_provider_backed_one_round_preview(
        _args(output_dir, scripted_stop=scripted_stop, omit=omit),
        stdout=stdout,
        stderr=stderr,
    )
    stdout_text = stdout.getvalue()
    stderr_text = stderr.getvalue()
    payload = json.loads(stdout_text) if stdout_text else {}
    return exit_code, payload, stdout_text, stderr_text


def _real_args(
    output_dir: Path | str,
    *,
    base_url: str,
    timeout_seconds: int | None = 5,
    omit: set[str] | None = None,
    extra: list[str] | None = None,
) -> list[str]:
    omitted = omit or set()
    args = [
        "--sample",
        "fog-hotel-provider-one-round",
        "--output-dir",
        str(output_dir),
        "--base-url",
        base_url,
        "--test-http-server",
    ]
    if timeout_seconds is not None:
        args.extend(["--timeout-seconds", str(timeout_seconds)])
    args.extend(flag for flag in REAL_REQUIRED_FLAGS if flag not in omitted)
    args.extend(extra or [])
    return args


def _run_real_cli(
    output_dir: Path,
    *,
    base_url: str,
    timeout_seconds: int | None = 5,
    omit: set[str] | None = None,
    extra: list[str] | None = None,
) -> tuple[int, dict[str, Any], str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_provider_backed_one_round_preview(
        _real_args(
            output_dir,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            omit=omit,
            extra=extra,
        ),
        stdout=stdout,
        stderr=stderr,
    )
    stdout_text = stdout.getvalue()
    stderr_text = stderr.getvalue()
    payload = json.loads(stdout_text) if stdout_text else {}
    return exit_code, payload, stdout_text, stderr_text


def _read_json(output_dir: Path) -> dict[str, Any]:
    return json.loads((output_dir / "provider-one-round-run.json").read_text(encoding="utf-8"))


def _preview(output_dir: Path) -> str:
    return (output_dir / "provider-one-round-preview.md").read_text(encoding="utf-8")


def _summary(output_dir: Path) -> str:
    return (output_dir / "provider-one-round-run-summary.md").read_text(encoding="utf-8")


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        (
            (output_dir / "provider-one-round-run.json").read_text(encoding="utf-8"),
            _preview(output_dir),
            _summary(output_dir),
        )
    )


def _normalized_for_marker_scan(text: str) -> str:
    return (
        text.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("no_auto_approve", "no-auto-approve")
        .replace('"raw_provider_body_persisted": false', '"provider-body-persisted": false')
        .replace("raw provider body never persisted", "provider body never persisted")
    )


def test_cli_generates_artifacts_for_safe_mocked_provider_path(tmp_path: Path) -> None:
    exit_code, payload, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    assert payload["ok"] is True
    assert (tmp_path / "provider-one-round-run.json").is_file()
    assert (tmp_path / "provider-one-round-preview.md").is_file()
    assert (tmp_path / "provider-one-round-run-summary.md").is_file()


def test_real_provider_path_with_fake_http_server_succeeds(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        exit_code, stdout_payload, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert stdout_payload["real_provider_mode"] is True
    assert stdout_payload["actual_http_transport"] is True
    assert stdout_payload["test_http_server"] is True
    assert payload["real_provider_mode"] is True
    assert payload["actual_http_transport"] is True
    assert payload["test_http_server"] is True
    assert payload["controlled_test_transport"] is True
    assert payload["real_provider_called"] is True
    assert payload["provider_called_count"] == 3
    assert payload["raw_provider_body_persisted"] is False
    assert payload["db_written"] is False
    assert payload["process_manager_used"] is False
    assert payload["retry_used"] is False
    assert payload["canonical_state_mutated"] is False
    assert server.call_count == 3
    assert payload["actor_call_order"] == ["keeper", "investigator-1", "investigator-2"]
    assert (tmp_path / "provider-one-round-run.json").is_file()
    assert (tmp_path / "provider-one-round-preview.md").is_file()
    assert (tmp_path / "provider-one-round-run-summary.md").is_file()


def test_real_provider_markdown_and_summary_use_fake_http_server_wording(
    tmp_path: Path,
) -> None:
    with _fake_provider_server() as server:
        _run_real_cli(tmp_path, base_url=server.url)

    text = f"{_preview(tmp_path)}\n{_summary(tmp_path)}"
    assert "real-provider flag path" in text
    assert "actual HTTP transport" in text
    assert "fake HTTP server" in text
    assert "no process manager" in text
    assert "no retry" in text
    assert "no table-loop" in text


def test_real_provider_http_request_uses_fingerprint_only_actor_payload(
    tmp_path: Path,
) -> None:
    with _fake_provider_server() as server:
        _run_real_cli(tmp_path, base_url=server.url)

    request = json.loads(server.requests[0]["body"])
    assert request["actor_id"] == "keeper"
    assert request["role"] == "keeper"
    assert "context_fingerprint" in request
    assert request["request_metadata"]["provider_body_persisted"] is False
    assert "raw_context" not in json.dumps(request, sort_keys=True)
    assert "private_notes" not in json.dumps(request, sort_keys=True)


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("provider_backed_shape", True),
        ("mocked_provider", True),
        ("real_provider_called", False),
        ("one_round_only", True),
        ("provider_called_count", 3),
        ("not_authoritative", True),
        ("canonical_state_mutated", False),
        ("requires_human_review_for_handoff", True),
        ("db_written", False),
        ("process_manager_used", False),
        ("retry_used", False),
        ("auto_approved", False),
        ("table_loop_used", False),
        ("review_enqueued", False),
        ("raw_provider_body_persisted", False),
    ),
)
def test_json_contains_required_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)[field] == expected


@pytest.mark.parametrize(
    "phrase",
    (
        "Provider-backed one-round sandbox preview",
        "mocked provider outputs",
        "1 AI KP + 2 AI PL",
        "no DB write",
        "no real provider",
        "no process manager",
        "no retry",
        "no auto approve",
        "no table-loop",
    ),
)
def test_markdown_contains_required_boundary_phrases(
    tmp_path: Path,
    phrase: str,
) -> None:
    _run_cli(tmp_path)

    assert phrase in _preview(tmp_path)


def test_actor_call_order_is_keeper_then_two_investigators(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_real_provider_kp_provider_error_skips_pls(tmp_path: Path) -> None:
    with _fake_provider_server(http_status_by_actor={"keeper": 500}) as server:
        exit_code, _, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert payload["stop_reason"] == "provider_error"
    assert payload["provider_called_count"] == 1
    assert payload["actor_call_order"] == ["keeper"]
    assert server.call_count == 1


def test_real_provider_kp_invalid_json_skips_pls(tmp_path: Path) -> None:
    with _fake_provider_server(invalid_json_by_actor={"keeper"}) as server:
        exit_code, _, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert payload["stop_reason"] == "invalid_json"
    assert payload["provider_called_count"] == 1
    assert payload["actor_call_order"] == ["keeper"]
    assert server.call_count == 1


def test_real_provider_kp_safety_stop_skips_pls(tmp_path: Path) -> None:
    with _fake_provider_server(status_by_actor={"keeper": "safety_stop"}) as server:
        exit_code, _, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert payload["stop_reason"] == "safety_stop"
    assert payload["provider_called_count"] == 1
    assert payload["actor_call_order"] == ["keeper"]
    assert server.call_count == 1


def test_real_provider_pl1_safety_stop_skips_pl2(tmp_path: Path) -> None:
    with _fake_provider_server(status_by_actor={"investigator-1": "safety_stop"}) as server:
        exit_code, _, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert payload["stop_reason"] == "safety_stop"
    assert payload["provider_called_count"] == 2
    assert payload["actor_call_order"] == ["keeper", "investigator-1"]
    assert server.call_count == 2


def test_real_provider_pl2_safety_stop_writes_safe_artifact(tmp_path: Path) -> None:
    with _fake_provider_server(status_by_actor={"investigator-2": "safety_stop"}) as server:
        exit_code, _, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert payload["stop_reason"] == "safety_stop"
    assert payload["provider_called_count"] == 3
    assert payload["actor_call_order"] == ["keeper", "investigator-1", "investigator-2"]
    assert server.call_count == 3
    assert payload["canonical_state_mutated"] is False


def test_real_provider_timeout_skips_pls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    def fake_urlopen(request: object, timeout: object) -> object:
        calls.append((request, timeout))
        raise socket.timeout("timed out raw_provider_envelope")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    exit_code, _, _, _ = _run_real_cli(
        tmp_path,
        base_url="http://127.0.0.1:11500/generate",
    )
    payload = _read_json(tmp_path)

    assert exit_code == 0
    assert payload["stop_reason"] == "timeout"
    assert payload["provider_called_count"] == 1
    assert payload["actor_call_order"] == ["keeper"]
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("scripted_stop", "expected", "expected_count"),
    (
        ("kp_provider_error", "provider_error", 1),
        ("kp_timeout", "timeout", 1),
        ("kp_invalid_json", "invalid_json", 1),
        ("kp_safety_stop", "safety_stop", 1),
        ("pl1_safety_stop", "safety_stop", 2),
        ("pl2_safety_stop", "safety_stop", 3),
    ),
)
def test_scripted_stop_paths_write_safe_artifacts(
    tmp_path: Path,
    scripted_stop: str,
    expected: str,
    expected_count: int,
) -> None:
    exit_code, _, _, _ = _run_cli(tmp_path, scripted_stop=scripted_stop)
    payload = _read_json(tmp_path)

    assert exit_code == 0
    assert payload["stop_reason"] == expected
    assert payload["provider_called_count"] == expected_count


@pytest.mark.parametrize(
    "missing_flag",
    (
        "--mock-provider",
        "--one-round-only",
        "--provider-backed-shape-ack",
        "--raw-body-never-persisted-ack",
        "--no-real-provider",
        "--no-db-write",
        "--no-process-manager",
        "--no-retry",
        "--no-auto-approve",
        "--no-table-loop",
        "--no-review-enqueue",
    ),
)
def test_rejects_missing_required_flags(
    tmp_path: Path,
    missing_flag: str,
) -> None:
    exit_code, _, _, stderr = _run_cli(tmp_path, omit={missing_flag})

    assert exit_code == 2
    assert json.loads(stderr)["ok"] is False


def test_rejects_output_traversal() -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_provider_backed_one_round_preview(
        _args("build-artifacts/../escape"),
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["code"] == "unsafe_output_dir"


def test_rejects_both_provider_modes(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        exit_code, _, _, stderr = _run_real_cli(
            tmp_path,
            base_url=server.url,
            extra=["--mock-provider"],
        )

    assert exit_code == 2
    assert json.loads(stderr)["code"] == "provider_mode_conflict"


def test_real_provider_missing_base_url_rejected(tmp_path: Path) -> None:
    args = _real_args(tmp_path, base_url="http://127.0.0.1:11500/generate")
    base_url_index = args.index("--base-url")
    del args[base_url_index : base_url_index + 2]
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_provider_backed_one_round_preview(
        args,
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["code"] == "base_url_required"


def test_real_provider_non_localhost_base_url_rejected(tmp_path: Path) -> None:
    exit_code, _, _, stderr = _run_real_cli(
        tmp_path,
        base_url="https://example.com/generate",
    )

    assert exit_code == 2
    assert json.loads(stderr)["code"] == "non_localhost_base_url"


def test_real_provider_missing_timeout_rejected(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        exit_code, _, _, stderr = _run_real_cli(
            tmp_path,
            base_url=server.url,
            timeout_seconds=None,
        )

    assert exit_code == 2
    assert json.loads(stderr)["code"] == "timeout_seconds_required"


def test_real_provider_timeout_too_high_rejected(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        exit_code, _, _, stderr = _run_real_cli(
            tmp_path,
            base_url=server.url,
            timeout_seconds=121,
        )

    assert exit_code == 2
    assert json.loads(stderr)["code"] == "invalid_timeout_seconds"


@pytest.mark.parametrize(
    ("missing_flag", "expected_code"),
    (
        ("--localhost-endpoint-ack", "localhost_endpoint_ack_required"),
        (
            "--shim-model-already-running-ack",
            "shim_model_already_running_ack_required",
        ),
        (
            "--operator-verified-endpoint-ack",
            "operator_verified_endpoint_ack_required",
        ),
        ("--raw-body-never-persisted-ack", "raw_body_never_persisted_ack_required"),
        ("--no-process-manager", "no_process_manager_required"),
        ("--no-retry", "no_retry_required"),
        ("--no-review-enqueue", "no_review_enqueue_required"),
    ),
)
def test_real_provider_missing_required_flags_rejected(
    tmp_path: Path,
    missing_flag: str,
    expected_code: str,
) -> None:
    with _fake_provider_server() as server:
        exit_code, _, _, stderr = _run_real_cli(
            tmp_path,
            base_url=server.url,
            omit={missing_flag},
        )

    assert exit_code == 2
    assert json.loads(stderr)["code"] == expected_code


def test_real_provider_rejects_conflicting_no_real_provider(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        exit_code, _, _, stderr = _run_real_cli(
            tmp_path,
            base_url=server.url,
            extra=["--no-real-provider"],
        )

    assert exit_code == 2
    assert json.loads(stderr)["code"] == "conflicting_no_real_provider"


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "data/coc_runner.db",
        "production AI enabled",
        "autonomous canonical",
    ),
)
def test_artifacts_exclude_forbidden_markers(tmp_path: Path, marker: str) -> None:
    _run_cli(tmp_path)

    assert marker.lower() not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_artifacts_exclude_table_loop_marker_except_allowed_boundary_labels(
    tmp_path: Path,
) -> None:
    _run_cli(tmp_path)

    assert "table_loop" not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_artifacts_exclude_raw_provider_body_marker_except_allowed_boundary_labels(
    tmp_path: Path,
) -> None:
    _run_cli(tmp_path)

    assert "raw provider body" not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "data/coc_runner.db",
    ),
)
def test_real_provider_artifacts_exclude_forbidden_markers(
    tmp_path: Path,
    marker: str,
) -> None:
    with _fake_provider_server() as server:
        _run_real_cli(tmp_path, base_url=server.url)

    assert marker.lower() not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_real_provider_unsafe_json_marker_fails_closed_without_leak(
    tmp_path: Path,
) -> None:
    with _fake_provider_server(unsafe_json_by_actor={"keeper": "raw_provider_envelope"}) as server:
        exit_code, _, _, _ = _run_real_cli(tmp_path, base_url=server.url)

    payload = _read_json(tmp_path)
    assert exit_code == 0
    assert payload["stop_reason"] == "safety_stop"
    assert payload["provider_called_count"] == 1
    assert server.call_count == 1
    assert "raw_provider_envelope" not in _artifact_text(tmp_path)


def test_cli_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_provider_backed_one_round_preview.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    lowered = import_lines.casefold()
    for marker in forbidden_import_fragments:
        assert marker.casefold() not in lowered


def test_http_adapter_source_has_no_forbidden_runtime_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_provider_turn_http_adapter.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    lowered = import_lines.casefold()
    for marker in forbidden_import_fragments:
        assert marker.casefold() not in lowered


@contextmanager
def _fake_provider_server(
    *,
    status_by_actor: Mapping[str, str] | None = None,
    http_status_by_actor: Mapping[str, int] | None = None,
    invalid_json_by_actor: set[str] | None = None,
    unsafe_json_by_actor: Mapping[str, str] | None = None,
) -> Iterator[_ProviderServerState]:
    state = _ProviderServerState()
    statuses = dict(status_by_actor or {})
    http_statuses = dict(http_status_by_actor or {})
    invalid_json = set(invalid_json_by_actor or set())
    unsafe_json = dict(unsafe_json_by_actor or {})

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(length).decode("utf-8")
            request_payload = json.loads(request_body)
            actor_id = str(request_payload.get("actor_id"))
            state.requests.append({"body": request_body, "actor_id": actor_id})
            if actor_id in http_statuses:
                body = b"raw_provider_envelope private_notes"
                self.send_response(http_statuses[actor_id])
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if actor_id in invalid_json:
                body = b"not-json raw_provider_envelope"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = _json_bytes(_fake_provider_response(actor_id, statuses, unsafe_json))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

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


def _fake_provider_response(
    actor_id: str,
    statuses: Mapping[str, str],
    unsafe_json: Mapping[str, str],
) -> dict[str, Any]:
    status = statuses.get(actor_id, "ok")
    payload: dict[str, Any] = {
        "status": status,
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "summary_fingerprint": f"fp-real-provider-summary-{actor_id}",
        "proposed_event_fingerprint": f"fp-real-provider-proposal-{actor_id}",
        "validation_fingerprint": f"fp-real-provider-validation-{actor_id}",
        "stop_reason": None,
        "metadata": {
            "provider_shape": "fake-http-server",
            "safe": True,
        },
    }
    if actor_id in unsafe_json:
        payload["metadata"] = {"unsafe": unsafe_json[actor_id]}
    return payload


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


class _ProviderServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)
