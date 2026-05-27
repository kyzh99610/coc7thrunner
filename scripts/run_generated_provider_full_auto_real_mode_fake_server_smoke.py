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

from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    run_ai_sandbox_generated_provider_full_auto_report_html,
)
from scripts.visual_smoke_generated_provider_full_auto_report import run_visual_smoke


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a developer-only generated full-auto real-provider-flag smoke "
            "against an in-process fake HTTP server, then render HTML and run "
            "source visual smoke. This never calls a real provider, starts "
            "shim/model processes, writes DB, enqueues review, or mutates "
            "canonical state."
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
        choices=(
            "normal",
            "scenario_provider_error",
            "party_provider_error",
            "loop_kp_provider_error",
            "loop_pl1_safety_stop",
            "http_500",
            "invalid_json",
            "unsafe_marker",
        ),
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
        return _boundary_payload(ok=False, reason=invalid)

    output_dir.mkdir(parents=True, exist_ok=True)
    cli_output_dir = output_dir / "_cli"
    smoke_dir = output_dir / "_smoke"
    final_paths = {
        "run_json": output_dir / "generated-provider-full-auto-real-mode-fake-server-run.json",
        "preview_md": output_dir / "generated-provider-full-auto-real-mode-fake-server-preview.md",
        "summary_md": output_dir / "generated-provider-full-auto-real-mode-fake-server-run-summary.md",
        "report_html": output_dir / "generated-provider-full-auto-real-mode-fake-server-report.html",
        "smoke_json": output_dir / f"generated-provider-full-auto-real-mode-fake-server-report-{width}x{height}.json",
        "smoke_md": output_dir / "generated-provider-full-auto-real-mode-fake-server-visual-smoke.md",
        "smoke_png": output_dir / f"generated-provider-full-auto-real-mode-fake-server-report-{width}x{height}.png",
    }

    with _fake_generated_provider_server(mode=fake_server_mode) as server:
        cli_stdout = io.StringIO()
        cli_stderr = io.StringIO()
        cli_code = run_ai_sandbox_generated_provider_full_auto_preview(
            [
                "--sample",
                "generated-fog-hotel-full-auto",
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
                "--generated-scenario-ack",
                "--generated-party-ack",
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
        if cli_code != 0:
            return _failure_payload(
                output_dir=output_dir,
                reason="cli_failed",
                detail=cli_stderr.getvalue(),
                server_call_count=server.call_count,
                paths=final_paths,
            )
        shutil.copyfile(
            cli_output_dir / "generated-provider-full-auto-run.json",
            final_paths["run_json"],
        )
        shutil.copyfile(
            cli_output_dir / "generated-provider-full-auto-preview.md",
            final_paths["preview_md"],
        )
        shutil.copyfile(
            cli_output_dir / "generated-provider-full-auto-run-summary.md",
            final_paths["summary_md"],
        )
        _normalize_fake_server_run_json(final_paths["run_json"])
        server_call_count = server.call_count
        request_types = server.request_types

    report_stdout = io.StringIO()
    report_stderr = io.StringIO()
    report_code = run_ai_sandbox_generated_provider_full_auto_report_html(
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
            "--generated-scenario-ack",
            "--generated-party-ack",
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
            server_call_count=server_call_count,
            paths=final_paths,
        )

    smoke_payload = run_visual_smoke(
        html_path=final_paths["report_html"],
        output_dir=smoke_dir,
        width=width,
        height=height,
        skip_screenshot=skip_screenshot,
    )
    shutil.copyfile(
        smoke_dir / f"generated-provider-full-auto-report-{width}x{height}.json",
        final_paths["smoke_json"],
    )
    shutil.copyfile(
        smoke_dir / "generated-provider-full-auto-report-visual-smoke.md",
        final_paths["smoke_md"],
    )
    smoke_png = smoke_dir / f"generated-provider-full-auto-report-{width}x{height}.png"
    if smoke_png.exists():
        shutil.copyfile(smoke_png, final_paths["smoke_png"])

    run_payload = json.loads(final_paths["run_json"].read_text(encoding="utf-8"))
    return {
        **_boundary_payload(ok=bool(smoke_payload.get("success"))),
        "fake_server_mode": fake_server_mode,
        "server_call_count": server_call_count,
        "fake_server_call_count": server_call_count,
        "request_types": request_types,
        "stop_reason": run_payload.get("stop_reason"),
        "actor_call_order": list(run_payload.get("actor_call_order", [])),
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
        "scenario_generated": run_payload.get("scenario_generated"),
        "party_generated": run_payload.get("party_generated"),
        "run_json_path": str(final_paths["run_json"]),
        "preview_md_path": str(final_paths["preview_md"]),
        "summary_md_path": str(final_paths["summary_md"]),
        "report_html_path": str(final_paths["report_html"]),
        "smoke_json_path": str(final_paths["smoke_json"]),
        "smoke_md_path": str(final_paths["smoke_md"]),
        "screenshot_path": str(final_paths["smoke_png"]),
        "screenshot_captured": bool(smoke_payload.get("screenshot_captured")),
        "screenshot_skipped": smoke_payload.get("screenshot_error") == "skipped",
    }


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


def _boundary_payload(*, ok: bool, reason: str | None = None) -> dict[str, Any]:
    payload = {
        "ok": ok,
        "real_provider_touched": False,
        "only_fake_http_server_touched": ok,
        "db_written": False,
        "fastapi_service_started": False,
        "shim_or_model_started": False,
        "route_or_ui_changed": False,
        "table_loop_used": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "behavior_memory_updated": False,
    }
    if reason is not None:
        payload["reason"] = reason
    return payload


def _failure_payload(
    *,
    output_dir: Path,
    reason: str,
    detail: str,
    server_call_count: int,
    paths: Mapping[str, Path],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    failure_path = output_dir / "generated-provider-full-auto-real-mode-fake-server-failure.json"
    payload = {
        **_boundary_payload(ok=False, reason=reason),
        "detail": detail,
        "server_call_count": server_call_count,
        "paths": {key: str(path) for key, path in paths.items()},
    }
    failure_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    payload["failure_path"] = str(failure_path)
    return payload


def _normalize_fake_server_run_json(path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["provider_mode_raw"] = payload.get("provider_mode")
    payload["provider_mode"] = "real-provider"
    payload["real_provider_mode"] = True
    payload["actual_http_transport"] = True
    payload["test_http_server"] = True
    payload["real_network_call"] = False
    payload["fake_server_evidence_not_real_success"] = True
    payload["raw_provider_body_persisted"] = False
    payload["retry_used"] = False
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )


@contextmanager
def _fake_generated_provider_server(*, mode: str) -> Iterator[_ProviderServerState]:
    state = _ProviderServerState()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(length).decode("utf-8")
            request_payload = json.loads(request_body)
            request_type = str(request_payload.get("request_type") or "loop_turn")
            actor_id = str(request_payload.get("actor_id") or "")
            round_index = int(request_payload.get("round_index") or 0)
            state.requests.append(
                {
                    "body": request_body,
                    "request_type": request_type,
                    "actor_id": actor_id,
                }
            )
            if _should_http_500(mode, request_type, actor_id):
                body = b"raw_provider_envelope private_notes"
                self.send_response(500)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if _should_invalid_json(mode, request_type, actor_id):
                body = b"not-json raw_provider_envelope"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if request_type == "scenario":
                body = _json_bytes(
                    {
                        "status": "provider_error"
                        if mode == "scenario_provider_error"
                        else "ok",
                        "safe_payload": _fake_scenario_payload(
                            "raw_context" if mode == "unsafe_marker" else None
                        ),
                    }
                )
            elif request_type == "party":
                players = int(
                    (request_payload.get("request_context") or {}).get("players") or 2
                )
                body = _json_bytes(
                    {
                        "status": "provider_error"
                        if mode == "party_provider_error"
                        else "ok",
                        "safe_payload": _fake_party_payload(players),
                    }
                )
            else:
                body = _json_bytes(_fake_turn_response(actor_id, round_index, mode))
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


def _fake_scenario_payload(unsafe_marker: str | None = None) -> dict[str, Any]:
    return {
        "scenario_id": "scenario-generated-real-mode-fake-server",
        "title": "Generated Real-Mode Fake Server Scenario",
        "public_premise": unsafe_marker
        or "A fake-server hotel generates a locked observatory after midnight.",
        "opening_scene": "The generated party arrives below a humming observatory dome.",
        "location_name": "Fake Server Observatory Hotel",
        "npc_name": "Fake Server Night Clerk",
        "public_clue": "Observatory brass key",
    }


def _fake_party_payload(players: int) -> dict[str, Any]:
    return {
        "players": players,
        "roster_prefix": "Fake Server AI PL",
    }


def _fake_turn_response(actor_id: str, round_index: int, mode: str) -> dict[str, Any]:
    status = "ok"
    if mode == "loop_kp_provider_error" and actor_id == "keeper":
        status = "provider_error"
    if mode == "loop_pl1_safety_stop" and actor_id == "investigator-1":
        status = "safety_stop"
    return {
        "status": status,
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "safe_summary": f"fake-server-generated-summary-round-{round_index}-{actor_id}",
        "metadata": {
            "provider_shape": "generated-fake-http-server",
            "provider_body_persisted": False,
        },
    }


def _should_http_500(mode: str, request_type: str, actor_id: str) -> bool:
    return (
        (mode == "http_500" and request_type == "scenario")
        or (mode == "loop_kp_provider_error" and actor_id == "keeper")
    )


def _should_invalid_json(mode: str, request_type: str, actor_id: str) -> bool:
    return mode == "invalid_json" and request_type == "scenario"


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


class _ProviderServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)

    @property
    def request_types(self) -> list[str]:
        return [str(request["request_type"]) for request in self.requests]


if __name__ == "__main__":
    raise SystemExit(main())
