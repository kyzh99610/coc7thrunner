from __future__ import annotations

import io
import json
import re
import threading
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
)
from coc_runner.cli.ai_sandbox_provider_full_auto_preview import (
    run_ai_sandbox_provider_full_auto_preview,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunTransportTimeout,
)


REQUIRED_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)

REAL_REQUIRED_FLAGS = (
    "--real-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
    "--localhost-provider-ack",
    "--shim-model-already-running-ack",
    "--operator-verified-endpoint-ack",
    "--raw-body-never-persisted-ack",
    "--no-process-manager",
    "--no-retry",
    "--test-http-server",
)


def test_cli_runs_one_kp_two_pl_for_two_rounds(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=2, max_rounds=2)

    assert result.code == 0
    assert result.run_json["players"] == 2
    assert result.run_json["provider_call_count"] == 6
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_cli_runs_one_kp_four_pl_for_one_round(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=4, max_rounds=1)

    assert result.code == 0
    assert result.run_json["provider_call_count"] == 5
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


def test_rejects_players_less_than_two(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=1)

    assert result.code == 2
    assert "--players" in result.stderr


def test_rejects_players_more_than_four(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=5)

    assert result.code == 2
    assert "--players" in result.stderr


def test_rejects_max_rounds_zero(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, max_rounds=0)

    assert result.code == 2
    assert "--max-rounds" in result.stderr


def test_rejects_missing_mock_provider(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, omit=("--mock-provider",))

    assert result.code == 2
    assert "provider mode" in result.stderr


@pytest.mark.parametrize(
    "extra",
    (
        ("--real-provider",),
        ("--real-provider-base-url", "http://127.0.0.1:11434"),
        ("--provider-base-url", "http://127.0.0.1:11434"),
    ),
)
def test_rejects_real_provider_or_base_url_flags(
    tmp_path: Path,
    extra: tuple[str, ...],
) -> None:
    result = _run_preview(tmp_path, extra=extra)

    assert result.code == 2
    assert "provider" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-real-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    result = _run_preview(tmp_path, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_writes_json_artifact(tmp_path: Path) -> None:
    result = _run_preview(tmp_path)

    assert result.json_path.exists()


def test_writes_markdown_preview(tmp_path: Path) -> None:
    result = _run_preview(tmp_path)

    assert result.preview_path.exists()


def test_writes_summary_artifact(tmp_path: Path) -> None:
    result = _run_preview(tmp_path)

    assert result.summary_path.exists()


def test_json_contains_mock_provider_true(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["mock_provider"] is True


def test_json_contains_real_provider_touched_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["real_provider_touched"] is False


def test_json_contains_raw_provider_body_persisted_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["raw_provider_body_persisted"] is False


def test_json_contains_canonical_state_mutated_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["canonical_state_mutated"] is False


def test_json_contains_db_written_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["db_written"] is False


def test_json_contains_review_enqueued_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["review_enqueued"] is False


def test_json_contains_table_loop_used_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["table_loop_used"] is False


def test_json_contains_behavior_memory_updated_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["behavior_memory_updated"] is False


def test_markdown_contains_sandbox_only(tmp_path: Path) -> None:
    assert "Sandbox only" in _run_preview(tmp_path).preview_markdown


def test_markdown_contains_no_real_provider(tmp_path: Path) -> None:
    assert "No real provider" in _run_preview(tmp_path).preview_markdown


def test_markdown_contains_no_canonical_mutation(tmp_path: Path) -> None:
    assert "No canonical mutation" in _run_preview(tmp_path).preview_markdown


def test_markdown_contains_round_by_round_timeline(tmp_path: Path) -> None:
    assert "Round-by-round timeline" in _run_preview(tmp_path).preview_markdown


def test_provider_call_count_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["provider_call_count"]
    second = _run_preview(tmp_path / "second").run_json["provider_call_count"]

    assert first == second == 6


def test_actor_order_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["actor_order"]
    second = _run_preview(tmp_path / "second").run_json["actor_order"]

    assert first == second == ["keeper", "investigator-1", "investigator-2"]


def test_no_retry(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["retry_count"] == 0


def test_stop_reason_max_rounds_reached_in_normal_run(tmp_path: Path) -> None:
    assert (
        _run_preview(tmp_path).run_json["stop_reason"]
        == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED.value
    )


def test_can_script_provider_safety_stop(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-stop", "safety_stop"))

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value


def test_can_script_dice_required(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-stop", "dice_required"))

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.DICE_REQUIRED.value


def test_can_script_combat_or_san_required(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-stop", "combat_or_san_required"))

    assert (
        result.run_json["stop_reason"]
        == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED.value
    )


def test_unsafe_marker_is_rejected_with_safe_failure_artifact(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-unsafe-marker", "raw_context"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert "raw_context" not in _artifact_text_without_allowed_boundary_fields(result)


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_forbidden_markers_not_in_artifacts(tmp_path: Path, marker: str) -> None:
    result = _run_preview(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_output_traversal_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, output_dir=Path("..") / "unsafe")

    assert result.code == 2
    assert "traversal" in result.stderr


def test_data_coc_runner_db_output_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, output_dir=tmp_path / "data" / "coc_runner.db")

    assert result.code == 2
    assert "Production DB path" in result.stderr


def test_real_provider_and_mock_provider_are_mutually_exclusive(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=("--mock-provider",),
        )

    assert result.code == 2
    assert "Exactly one provider mode" in result.stderr


def test_neither_provider_mode_is_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, omit=("--mock-provider",))

    assert result.code == 2
    assert "Exactly one provider mode" in result.stderr


def test_real_provider_rejects_missing_base_url(tmp_path: Path) -> None:
    result = _run_real_preview(tmp_path, base_url=None)

    assert result.code == 2
    assert "--base-url" in result.stderr


def test_real_provider_rejects_non_localhost_base_url(tmp_path: Path) -> None:
    result = _run_real_preview(tmp_path, base_url="https://example.com/generate")

    assert result.code == 2
    assert "localhost" in result.stderr


def test_real_provider_rejects_missing_timeout(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, timeout_seconds=None)

    assert result.code == 2
    assert "--timeout-seconds" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--localhost-provider-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "--no-process-manager",
        "--no-retry",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_real_provider_rejects_missing_required_flags(
    tmp_path: Path,
    flag: str,
) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_fake_http_server_success_one_kp_two_pl_two_rounds(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, players=2, max_rounds=2)

    assert result.code == 0
    assert result.run_json["real_provider_mode"] is True
    assert result.run_json["actual_http_transport"] is True
    assert result.run_json["test_http_server"] is True
    assert result.run_json["real_network_call"] is False
    assert result.run_json["fake_server_evidence_not_real_success"] is True
    assert result.run_json["provider_call_count"] == 6
    assert server.call_count == 6
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_fake_http_server_success_one_kp_four_pl_one_round(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, players=4, max_rounds=1)

    assert result.code == 0
    assert result.run_json["provider_call_count"] == 5
    assert server.call_count == 5
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


def test_fake_server_call_count_deterministic(tmp_path: Path) -> None:
    with _fake_provider_server() as first_server:
        first = _run_real_preview(tmp_path / "first", base_url=first_server.url)
    with _fake_provider_server() as second_server:
        second = _run_real_preview(tmp_path / "second", base_url=second_server.url)

    assert first.run_json["provider_call_count"] == second.run_json["provider_call_count"] == 6
    assert first_server.call_count == second_server.call_count == 6


def test_real_provider_actor_order_deterministic(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["actor_order"] == ["keeper", "investigator-1", "investigator-2"]
    assert result.run_json["retry_count"] == 0


def test_real_provider_fake_server_output_writes_artifacts(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.code == 0
    assert result.json_path.exists()
    assert result.preview_path.exists()
    assert result.summary_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("real_provider_mode", True),
        ("test_http_server", True),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("behavior_memory_updated", False),
        ("table_loop_used", False),
    ),
)
def test_real_provider_artifact_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json[field] == expected


def test_http_500_maps_provider_error_safe_stop(tmp_path: Path) -> None:
    with _fake_provider_server(http_status_by_actor={"keeper": 500}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert server.call_count == 1


def test_timeout_maps_timeout_safe_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    def fake_post_json(self: object, url: str, payload: object, timeout_seconds: int) -> object:
        calls.append((url, payload, timeout_seconds))
        raise AiSandboxLiveDryRunTransportTimeout()

    monkeypatch.setattr(AiSandboxActualHttpTransport, "post_json", fake_post_json)
    result = _run_real_preview(tmp_path, base_url="http://127.0.0.1:11500/generate")

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.TIMEOUT.value
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert len(calls) == 1


def test_invalid_json_maps_invalid_output_safe_stop(tmp_path: Path) -> None:
    with _fake_provider_server(invalid_json_by_actor={"keeper"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] in {
        AiSandboxFullAutoStopReason.INVALID_JSON.value,
        AiSandboxFullAutoStopReason.PROVIDER_ERROR.value,
    }
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert server.call_count == 1


def test_unsafe_marker_maps_safety_stop(tmp_path: Path) -> None:
    with _fake_provider_server(unsafe_json_by_actor={"keeper": "raw_context"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert server.call_count == 1
    assert "raw_context" not in _artifact_text_without_allowed_boundary_fields(result)


def test_real_provider_kp_failure_skips_pls(tmp_path: Path) -> None:
    with _fake_provider_server(status_by_actor={"keeper": "provider_error"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert server.call_count == 1


def test_real_provider_pl1_failure_skips_later_pls(tmp_path: Path) -> None:
    with _fake_provider_server(status_by_actor={"investigator-1": "safety_stop"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert result.run_json["actor_call_order"] == ["keeper", "investigator-1"]
    assert server.call_count == 2


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_real_provider_artifacts_exclude_forbidden_markers(
    tmp_path: Path,
    marker: str,
) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_real_provider_success_wording_is_not_claimed_in_fake_server_tests(tmp_path: Path) -> None:
    with _fake_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert "real provider success" not in _artifact_text_without_allowed_boundary_fields(result).casefold()


def test_source_has_no_real_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_provider_full_auto_preview.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "api",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
    ):
        assert forbidden not in import_tokens


class CliRunResult:
    def __init__(
        self,
        *,
        code: int,
        stdout: str,
        stderr: str,
        output_dir: Path,
    ) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.output_dir = output_dir
        self.stdout_json = json.loads(stdout) if stdout.strip() else {}
        self.json_path = Path(self.stdout_json.get("json_path", output_dir / "provider-full-auto-run.json"))
        self.preview_path = Path(self.stdout_json.get("preview_path", output_dir / "provider-full-auto-preview.md"))
        self.summary_path = Path(self.stdout_json.get("summary_path", output_dir / "provider-full-auto-run-summary.md"))
        self.run_json = (
            json.loads(self.json_path.read_text(encoding="utf-8"))
            if self.json_path.exists()
            else {}
        )
        self.preview_markdown = (
            self.preview_path.read_text(encoding="utf-8")
            if self.preview_path.exists()
            else ""
        )
        self.summary_markdown = (
            self.summary_path.read_text(encoding="utf-8")
            if self.summary_path.exists()
            else ""
        )


def _run_preview(
    tmp_path: Path,
    *,
    players: int = 2,
    max_rounds: int = 2,
    omit: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
    output_dir: Path | None = None,
) -> CliRunResult:
    actual_output_dir = output_dir or tmp_path / "preview-output"
    args = [
        "--sample",
        "fog-hotel-provider-full-auto",
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(actual_output_dir),
        *REQUIRED_FLAGS,
        *extra,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_provider_full_auto_preview(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return CliRunResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_dir=actual_output_dir,
    )


def _run_real_preview(
    tmp_path: Path,
    *,
    base_url: str | None,
    players: int = 2,
    max_rounds: int = 2,
    timeout_seconds: int | None = 5,
    omit: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
) -> CliRunResult:
    actual_output_dir = tmp_path / "real-preview-output"
    args = [
        "--sample",
        "fog-hotel-provider-full-auto",
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(actual_output_dir),
    ]
    if base_url is not None:
        args.extend(("--base-url", base_url))
    if timeout_seconds is not None:
        args.extend(("--timeout-seconds", str(timeout_seconds)))
    args.extend((*REAL_REQUIRED_FLAGS, *extra))
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_provider_full_auto_preview(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return CliRunResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_dir=actual_output_dir,
    )


def _artifact_text_without_allowed_boundary_fields(result: CliRunResult) -> str:
    text = "\n".join(
        (
            json.dumps(result.run_json, ensure_ascii=False, sort_keys=True),
            result.preview_markdown,
            result.summary_markdown,
        )
    )
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-run",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw_body_never_persisted": "raw-body-boundary-field",
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized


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
            round_index = int(request_payload.get("round_index", 0))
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
            body = _json_bytes(_fake_provider_response(actor_id, round_index, statuses, unsafe_json))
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
    round_index: int,
    statuses: Mapping[str, str],
    unsafe_json: Mapping[str, str],
) -> dict[str, Any]:
    summary = unsafe_json.get(actor_id) or f"fake-http-safe-summary-round-{round_index}-{actor_id}"
    return {
        "status": statuses.get(actor_id, "ok"),
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "safe_summary": summary,
        "metadata": {
            "provider_shape": "fake-http-server",
            "safe": True,
        },
    }


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


class _ProviderServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)
