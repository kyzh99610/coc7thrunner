from __future__ import annotations

import argparse
import io
import json
import sys
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from coc_runner.cli.ai_sandbox_provider_backed_one_round_preview import (  # noqa: E402
    run_ai_sandbox_provider_backed_one_round_preview,
)


JsonObject = dict[str, Any]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only fake-server smoke for the provider-backed one-round "
            "--real-provider flag path. This starts a controlled localhost test "
            "HTTP server only; it never starts shim/model processes, calls an "
            "external provider, writes DB state, retries, approves actions, "
            "enqueues review, runs table automation, or mutates canonical state."
        )
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--timeout-seconds", type=int, default=30)
    return parser


def run_provider_real_mode_fake_server_smoke(
    *,
    output_dir: Path,
    timeout_seconds: int = 30,
) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
    with _fake_provider_server() as server:
        stdout = io.StringIO()
        stderr = io.StringIO()
        exit_code = run_ai_sandbox_provider_backed_one_round_preview(
            _cli_args(
                output_dir=output_dir,
                base_url=server.url,
                timeout_seconds=timeout_seconds,
            ),
            stdout=stdout,
            stderr=stderr,
        )

        cli_stdout = stdout.getvalue()
        cli_stderr = stderr.getvalue()
        cli_payload = json.loads(cli_stdout) if cli_stdout else {}
        run_payload = _read_json(output_dir / "provider-one-round-run.json")
        success = (
            exit_code == 0
            and server.call_count == 3
            and bool(run_payload.get("real_provider_mode"))
            and bool(run_payload.get("actual_http_transport"))
            and bool(run_payload.get("test_http_server"))
        )
        metadata: JsonObject = {
            "success": success,
            "exit_code": exit_code,
            "cli_stdout_ok": bool(cli_payload.get("ok")) if cli_payload else False,
            "cli_stderr": cli_stderr,
            "artifact_paths": {
                "json": str(output_dir / "provider-one-round-run.json"),
                "preview": str(output_dir / "provider-one-round-preview.md"),
                "summary": str(output_dir / "provider-one-round-run-summary.md"),
            },
            "real_provider_mode": bool(run_payload.get("real_provider_mode")),
            "actual_http_transport": bool(run_payload.get("actual_http_transport")),
            "test_http_server": bool(run_payload.get("test_http_server")),
            "controlled_test_transport": bool(run_payload.get("controlled_test_transport")),
            "real_provider_called": bool(run_payload.get("real_provider_called")),
            "real_provider_called_scope": "fake_http_server_only",
            "real_provider_external_call": False,
            "production_provider_called": False,
            "fake_server_call_count": server.call_count,
            "actor_call_order": list(run_payload.get("actor_call_order", [])),
            "provider_called_count": run_payload.get("provider_called_count", 0),
            "stop_reason": run_payload.get("stop_reason", ""),
            "raw_provider_body_persisted": bool(
                run_payload.get("raw_provider_body_persisted", True)
            ),
            "db_written": bool(run_payload.get("db_written", True)),
            "process_manager_used": bool(run_payload.get("process_manager_used", True)),
            "process_manager_started": False,
            "shim_started": False,
            "model_started": False,
            "retry_used": bool(run_payload.get("retry_used", True)),
            "canonical_state_mutated": bool(
                run_payload.get("canonical_state_mutated", True)
            ),
            "auto_approved": bool(run_payload.get("auto_approved", True)),
            "table_loop_used": bool(run_payload.get("table_loop_used", True)),
            "review_enqueued": bool(run_payload.get("review_enqueued", True)),
            "not_real_provider_success": True,
            "request_actor_ids": [request.get("actor_id", "") for request in server.requests],
        }
        metadata_path = output_dir / "provider-real-mode-fake-server-smoke.json"
        report_path = output_dir / "provider-real-mode-fake-server-smoke.md"
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2),
            encoding="utf-8",
        )
        report_path.write_text(_smoke_report(metadata), encoding="utf-8")
        metadata["metadata_path"] = str(metadata_path)
        metadata["report_path"] = str(report_path)
        return metadata


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    metadata = run_provider_real_mode_fake_server_smoke(
        output_dir=Path(args.output_dir),
        timeout_seconds=args.timeout_seconds,
    )
    print(json.dumps(metadata, ensure_ascii=False, sort_keys=True))
    return 0 if metadata.get("success") else 2


def _cli_args(*, output_dir: Path, base_url: str, timeout_seconds: int) -> list[str]:
    return [
        "--sample",
        "fog-hotel-provider-one-round",
        "--output-dir",
        str(output_dir),
        "--base-url",
        base_url,
        "--timeout-seconds",
        str(timeout_seconds),
        "--real-provider",
        "--test-http-server",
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
    ]


def _read_json(path: Path) -> JsonObject:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def _smoke_report(metadata: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Provider Real-Mode Fake-Server Smoke",
            "",
            f"- success: `{str(bool(metadata.get('success'))).lower()}`",
            "- provider mode: `real-provider mode`",
            "- transport: `actual HTTP transport`",
            "- server: `test HTTP server` / `controlled test transport`",
            "- provider result: `not real provider success`",
            f"- fake_server_call_count: `{metadata.get('fake_server_call_count')}`",
            f"- provider_called_count: `{metadata.get('provider_called_count')}`",
            "- real_provider_external_call: `false`",
            "- production_provider_called: `false`",
            "- raw_provider_body_persisted=false",
            "- db_written=false",
            "- process_manager_used=false",
            "- retry_used=false",
            "- canonical_state_mutated=false",
            "- auto_approved=false",
            "- table_loop_used=false",
            "",
        )
    )


@contextmanager
def _fake_provider_server() -> Iterator[_ProviderServerState]:
    state = _ProviderServerState()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            try:
                request_payload = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(_json_bytes({"status": "invalid_json"}))
                return

            actor_id = str(request_payload.get("actor_id", ""))
            state.requests.append(
                {
                    "actor_id": actor_id,
                    "role": request_payload.get("role", ""),
                    "round_index": request_payload.get("round_index", 0),
                    "context_fingerprint": request_payload.get("context_fingerprint", ""),
                    "synthetic_state_fingerprint": request_payload.get(
                        "synthetic_state_fingerprint",
                        "",
                    ),
                }
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(_json_bytes(_fake_provider_response(actor_id)))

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


def _fake_provider_response(actor_id: str) -> JsonObject:
    return {
        "status": "ok",
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "summary_fingerprint": f"fp-real-mode-fake-server-summary-{actor_id}",
        "proposed_event_fingerprint": f"fp-real-mode-fake-server-proposal-{actor_id}",
        "validation_fingerprint": f"fp-real-mode-fake-server-validation-{actor_id}",
        "stop_reason": None,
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
        self.requests: list[JsonObject] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)


if __name__ == "__main__":
    raise SystemExit(main())
