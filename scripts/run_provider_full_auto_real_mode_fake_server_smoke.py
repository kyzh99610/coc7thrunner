from __future__ import annotations

import argparse
import io
import json
import shutil
import sys
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.cli.ai_sandbox_provider_full_auto_preview import (
    run_ai_sandbox_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_provider_full_auto_report_html import (
    run_ai_sandbox_provider_full_auto_report_html,
)
from scripts.visual_smoke_provider_full_auto_report import run_visual_smoke


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a developer-only full-auto real-provider-flag smoke against an "
            "in-process fake HTTP server, then render HTML and run source visual smoke. "
            "This never calls a real provider, starts shim/model processes, writes DB, "
            "enqueues review, or mutates canonical state."
        )
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--players", type=int, default=3)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    parser.add_argument(
        "--fake-server-mode",
        choices=("normal", "kp_provider_error", "pl1_safety_stop", "http_500", "invalid_json", "unsafe_marker"),
        default="normal",
    )
    return parser


def run_fake_server_smoke(
    *,
    output_dir: Path,
    players: int = 3,
    max_rounds: int = 2,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
    fake_server_mode: str = "normal",
) -> dict[str, Any]:
    invalid = _validate_smoke_request(
        output_dir=output_dir,
        players=players,
        max_rounds=max_rounds,
    )
    if invalid is not None:
        return {
            "ok": False,
            "reason": invalid,
            "real_provider_touched": False,
            "only_fake_http_server_touched": False,
            "db_written": False,
            "fastapi_service_started": False,
            "shim_or_model_started": False,
            "route_or_ui_changed": False,
            "table_loop_used": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "behavior_memory_updated": False,
        }
    output_dir.mkdir(parents=True, exist_ok=True)
    cli_output_dir = output_dir / "_cli"
    report_output = output_dir / "provider-full-auto-real-mode-fake-server-report.html"
    smoke_dir = output_dir / "_smoke"
    final_paths = {
        "run_json": output_dir / "provider-full-auto-real-mode-fake-server-run.json",
        "preview_md": output_dir / "provider-full-auto-real-mode-fake-server-preview.md",
        "summary_md": output_dir / "provider-full-auto-real-mode-fake-server-run-summary.md",
        "report_html": report_output,
        "smoke_json": output_dir / f"provider-full-auto-real-mode-fake-server-report-{width}x{height}.json",
        "smoke_md": output_dir / "provider-full-auto-real-mode-fake-server-visual-smoke.md",
        "smoke_png": output_dir / f"provider-full-auto-real-mode-fake-server-report-{width}x{height}.png",
    }

    with _fake_provider_server(mode=fake_server_mode) as server:
        cli_stdout = io.StringIO()
        cli_stderr = io.StringIO()
        cli_code = run_ai_sandbox_provider_full_auto_preview(
            [
                "--sample",
                "fog-hotel-provider-full-auto",
                "--players",
                str(players),
                "--max-rounds",
                str(max_rounds),
                "--output-dir",
                str(cli_output_dir),
                "--real-provider",
                "--base-url",
                server.url,
                "--timeout-seconds",
                "5",
                "--test-http-server",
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
            ],
            stdout=cli_stdout,
            stderr=cli_stderr,
        )
        cli_payload = json.loads(cli_stdout.getvalue()) if cli_stdout.getvalue().strip() else {}
        if cli_code != 0:
            return _failure_payload(
                output_dir=output_dir,
                reason="cli_failed",
                detail=cli_stderr.getvalue(),
                server_call_count=server.call_count,
                paths=final_paths,
            )

        shutil.copyfile(cli_output_dir / "provider-full-auto-run.json", final_paths["run_json"])
        shutil.copyfile(cli_output_dir / "provider-full-auto-preview.md", final_paths["preview_md"])
        shutil.copyfile(cli_output_dir / "provider-full-auto-run-summary.md", final_paths["summary_md"])

    report_stdout = io.StringIO()
    report_stderr = io.StringIO()
    report_code = run_ai_sandbox_provider_full_auto_report_html(
        [
            "--run-json",
            str(final_paths["run_json"]),
            "--preview-md",
            str(final_paths["preview_md"]),
            "--summary-md",
            str(final_paths["summary_md"]),
            "--output",
            str(final_paths["report_html"]),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--mock-provider-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=report_stdout,
        stderr=report_stderr,
    )
    if report_code != 0:
        return _failure_payload(
            output_dir=output_dir,
            reason="report_failed",
            detail=report_stderr.getvalue(),
            server_call_count=int(cli_payload.get("provider_call_count", 0)),
            paths=final_paths,
        )

    smoke_payload = run_visual_smoke(
        html_path=final_paths["report_html"],
        output_dir=smoke_dir,
        width=width,
        height=height,
        skip_screenshot=skip_screenshot,
    )
    shutil.copyfile(smoke_dir / f"provider-full-auto-report-{width}x{height}.json", final_paths["smoke_json"])
    shutil.copyfile(smoke_dir / "provider-full-auto-report-visual-smoke.md", final_paths["smoke_md"])
    if (smoke_dir / f"provider-full-auto-report-{width}x{height}.png").exists():
        shutil.copyfile(smoke_dir / f"provider-full-auto-report-{width}x{height}.png", final_paths["smoke_png"])

    run_payload = json.loads(final_paths["run_json"].read_text(encoding="utf-8"))
    actor_call_order = list(run_payload.get("actor_call_order", []))
    return {
        "ok": bool(smoke_payload.get("success")),
        "fake_server_mode": fake_server_mode,
        "server_call_count": int(run_payload.get("provider_call_count", 0)),
        "fake_server_call_count": int(run_payload.get("provider_call_count", 0)),
        "stop_reason": run_payload.get("stop_reason"),
        "actor_call_order": actor_call_order,
        "retry_count": run_payload.get("retry_count"),
        "provider_mode": run_payload.get("provider_mode"),
        "real_provider_mode": run_payload.get("real_provider_mode"),
        "actual_http_transport": run_payload.get("actual_http_transport"),
        "test_http_server": run_payload.get("test_http_server"),
        "fake_server_evidence_not_real_success": run_payload.get(
            "fake_server_evidence_not_real_success"
        ),
        "real_network_call": run_payload.get("real_network_call"),
        "raw_provider_body_persisted": run_payload.get("raw_provider_body_persisted"),
        "run_json_path": str(final_paths["run_json"]),
        "preview_md_path": str(final_paths["preview_md"]),
        "summary_md_path": str(final_paths["summary_md"]),
        "report_html_path": str(final_paths["report_html"]),
        "smoke_json_path": str(final_paths["smoke_json"]),
        "smoke_md_path": str(final_paths["smoke_md"]),
        "screenshot_path": str(final_paths["smoke_png"]),
        "screenshot_captured": bool(smoke_payload.get("screenshot_captured")),
        "screenshot_skipped": smoke_payload.get("screenshot_error") == "skipped",
        "real_provider_touched": False,
        "only_fake_http_server_touched": True,
        "db_written": False,
        "fastapi_service_started": False,
        "shim_or_model_started": False,
        "route_or_ui_changed": False,
        "table_loop_used": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "behavior_memory_updated": False,
    }


def _validate_smoke_request(
    *,
    output_dir: Path,
    players: int,
    max_rounds: int,
) -> str | None:
    normalized_output = str(output_dir).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized_output:
        return "production_db_path_forbidden"
    if ".." in output_dir.parts:
        return "output_traversal_forbidden"
    if players < 2 or players > 4:
        return "players_out_of_range"
    if max_rounds < 1 or max_rounds > 10:
        return "max_rounds_out_of_range"
    return None


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_fake_server_smoke(
        output_dir=Path(args.output_dir),
        players=args.players,
        max_rounds=args.max_rounds,
        width=args.width,
        height=args.height,
        skip_screenshot=args.skip_screenshot,
        fake_server_mode=args.fake_server_mode,
    )
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def _failure_payload(
    *,
    output_dir: Path,
    reason: str,
    detail: str,
    server_call_count: int,
    paths: Mapping[str, Path],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    failure_path = output_dir / "provider-full-auto-real-mode-fake-server-failure.json"
    payload = {
        "ok": False,
        "reason": reason,
        "detail": detail,
        "server_call_count": server_call_count,
        "paths": {key: str(path) for key, path in paths.items()},
        "real_provider_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
    }
    failure_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    payload["failure_path"] = str(failure_path)
    return payload


@contextmanager
def _fake_provider_server(*, mode: str) -> Iterator[_ProviderServerState]:
    state = _ProviderServerState()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(length).decode("utf-8")
            request_payload = json.loads(request_body)
            actor_id = str(request_payload.get("actor_id"))
            round_index = int(request_payload.get("round_index", 0))
            state.requests.append({"body": request_body, "actor_id": actor_id})
            if _should_http_500(mode, actor_id):
                body = b"raw_provider_envelope private_notes"
                self.send_response(500)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if _should_invalid_json(mode, actor_id):
                body = b"not-json raw_provider_envelope"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = _json_bytes(_fake_provider_response(actor_id, round_index, mode))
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


def _fake_provider_response(actor_id: str, round_index: int, mode: str) -> dict[str, Any]:
    status = "ok"
    if mode == "kp_provider_error" and actor_id == "keeper":
        status = "provider_error"
    if mode == "pl1_safety_stop" and actor_id == "investigator-1":
        status = "safety_stop"
    summary = (
        "raw_context"
        if mode == "unsafe_marker" and actor_id == "keeper"
        else f"fake-server-full-auto-summary-round-{round_index}-{actor_id}"
    )
    return {
        "status": status,
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "safe_summary": summary,
        "metadata": {
            "provider_shape": "fake-http-server",
            "provider_body_persisted": False,
        },
    }


def _should_http_500(mode: str, actor_id: str) -> bool:
    return mode == "http_500" and actor_id == "keeper"


def _should_invalid_json(mode: str, actor_id: str) -> bool:
    return mode == "invalid_json" and actor_id == "keeper"


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


class _ProviderServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)


if __name__ == "__main__":
    raise SystemExit(main())
