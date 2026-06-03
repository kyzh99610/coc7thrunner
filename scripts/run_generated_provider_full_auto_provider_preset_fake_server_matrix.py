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
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_local_provider_preset import (
    SUPPORTED_LOCAL_PROVIDER_PRESETS,
    local_provider_request_shape,
    local_provider_response_shape,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)


JsonObject = dict[str, Any]

MATRIX_ID = "generated-provider-preset-fake-server-matrix"
DEFAULT_PRESETS = tuple(SUPPORTED_LOCAL_PROVIDER_PRESETS)
MISSING_RESPONSE_FIELD_MODE = "missing_response_field"
NORMAL_MODE = "normal"
UNSAFE_RESPONSE_MODE = "unsafe_response"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run generated full-auto real-provider-shaped fake-server smoke "
            "against each supported local provider preset. This is dev-only "
            "evidence and never calls a real provider or starts model processes."
        )
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--players", type=int, default=3)
    parser.add_argument("--max-rounds", type=int, default=2)
    return parser


def run_provider_preset_fake_server_matrix(
    *,
    output_dir: Path,
    players: int = 3,
    max_rounds: int = 2,
    presets: Sequence[str] = DEFAULT_PRESETS,
) -> JsonObject:
    invalid = _validate_matrix_request(
        output_dir=output_dir,
        players=players,
        max_rounds=max_rounds,
        presets=presets,
    )
    if invalid is not None:
        return _boundary_payload(ok=False, reason=invalid)

    output_dir.mkdir(parents=True, exist_ok=True)
    entries = [
        run_single_preset_fake_server_smoke(
            output_dir=output_dir / _safe_label(preset),
            provider_preset=preset,
            players=players,
            max_rounds=max_rounds,
        )
        for preset in presets
    ]
    success = all(bool(entry.get("success")) for entry in entries)
    matrix_payload: JsonObject = {
        **_boundary_payload(ok=success),
        "matrix_id": MATRIX_ID,
        "provider_mode": "real-provider-shaped-fake-server",
        "mock_provider": False,
        "presets_tested": list(presets),
        "entries": entries,
        "real_provider_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }
    json_path = output_dir / "generated-provider-preset-fake-server-matrix.json"
    md_path = output_dir / "generated-provider-preset-fake-server-matrix.md"
    matrix_payload["matrix_json_path"] = str(json_path)
    matrix_payload["matrix_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(matrix_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_matrix_markdown(matrix_payload), encoding="utf-8")
    return matrix_payload


def run_single_preset_fake_server_smoke(
    *,
    output_dir: Path,
    provider_preset: str,
    players: int = 3,
    max_rounds: int = 2,
    fake_server_mode: str = NORMAL_MODE,
) -> JsonObject:
    if provider_preset not in SUPPORTED_LOCAL_PROVIDER_PRESETS:
        return _single_failure_payload(
            provider_preset=provider_preset,
            reason="unsupported_provider_preset",
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    with _fake_preset_provider_server(
        provider_preset=provider_preset,
        mode=fake_server_mode,
    ) as server:
        stdout = io.StringIO()
        stderr = io.StringIO()
        cli_code = run_ai_sandbox_generated_provider_full_auto_preview(
            [
                "--sample",
                "generated-fog-hotel-full-auto",
                "--players",
                str(players),
                "--max-rounds",
                str(max_rounds),
                "--output-dir",
                str(output_dir),
                "--real-provider",
                "--provider-preset",
                provider_preset,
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
            stdout=stdout,
            stderr=stderr,
        )
        request_shapes = server.request_shapes

    run_json_path = output_dir / "generated-provider-full-auto-run.json"
    preview_md_path = output_dir / "generated-provider-full-auto-preview.md"
    summary_md_path = output_dir / "generated-provider-full-auto-run-summary.md"
    run_payload = (
        json.loads(run_json_path.read_text(encoding="utf-8"))
        if run_json_path.exists()
        else {}
    )
    success = cli_code == 0 and run_payload.get("run_completed") is True
    return {
        "provider_preset": provider_preset,
        "provider_request_shape": run_payload.get(
            "provider_request_shape",
            local_provider_request_shape(provider_preset),
        ),
        "provider_response_shape": run_payload.get(
            "provider_response_shape",
            local_provider_response_shape(provider_preset),
        ),
        "request_shapes_seen": request_shapes,
        "success": success,
        "cli_code": cli_code,
        "stderr": _safe_error_excerpt(stderr.getvalue()),
        "scenario_generated": bool(run_payload.get("scenario_generated")),
        "party_generated": bool(run_payload.get("party_generated")),
        "run_completed": bool(run_payload.get("run_completed")),
        "stop_reason": run_payload.get("stop_reason", ""),
        "fake_server_call_count": len(request_shapes),
        "fake_server_evidence_not_real_success": bool(
            run_payload.get("fake_server_evidence_not_real_success")
        ),
        "actual_http_transport": bool(run_payload.get("actual_http_transport")),
        "test_http_server": bool(run_payload.get("test_http_server")),
        "real_provider_touched": False,
        "real_network_call": run_payload.get("real_network_call"),
        "raw_provider_body_persisted": run_payload.get("raw_provider_body_persisted"),
        "retry_count": run_payload.get("retry_count"),
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "artifact_paths": {
            "run_json": str(run_json_path),
            "preview_md": str(preview_md_path),
            "summary_md": str(summary_md_path),
        },
    }


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_provider_preset_fake_server_matrix(
        output_dir=Path(args.output_dir),
        players=args.players,
        max_rounds=args.max_rounds,
    )
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def _validate_matrix_request(
    *,
    output_dir: Path,
    players: int,
    max_rounds: int,
    presets: Sequence[str],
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
    if any(preset not in SUPPORTED_LOCAL_PROVIDER_PRESETS for preset in presets):
        return "unsupported_provider_preset"
    return None


@contextmanager
def _fake_preset_provider_server(
    *,
    provider_preset: str,
    mode: str,
) -> Iterator["_ProviderServerState"]:
    state = _ProviderServerState()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(length).decode("utf-8")
            request_payload = json.loads(request_body)
            inferred_preset = _provider_preset_from_request(request_payload)
            contract_payload = _contract_payload_from_request(request_payload)
            request_type = str(contract_payload.get("request_type") or "loop_turn")
            actor_id = str(contract_payload.get("actor_id") or "")
            round_index = int(contract_payload.get("round_index") or 0)
            state.requests.append(
                {
                    "request_type": request_type,
                    "actor_id": actor_id,
                    "provider_preset": inferred_preset,
                    "request_shape": local_provider_request_shape(inferred_preset),
                }
            )
            if inferred_preset != provider_preset:
                self._write_json({"error": "provider_preset_mismatch"}, status_code=400)
                return
            if mode == MISSING_RESPONSE_FIELD_MODE and request_type == "scenario":
                self._write_json(_missing_response_for_preset(provider_preset))
                return
            if request_type == "scenario":
                payload = {
                    "status": "ok",
                    "safe_payload": _fake_scenario_payload(
                        "raw_context" if mode == UNSAFE_RESPONSE_MODE else None
                    ),
                }
            elif request_type == "party":
                players = int(
                    (contract_payload.get("request_context") or {}).get("players") or 2
                )
                payload = {"status": "ok", "safe_payload": _fake_party_payload(players)}
            else:
                payload = _fake_turn_response(actor_id, round_index)
            self._write_bytes(_provider_response_bytes(provider_preset, payload))

        def _write_json(self, payload: Mapping[str, Any], status_code: int = 200) -> None:
            self._write_bytes(_json_bytes(payload), status_code=status_code)

        def _write_bytes(self, body: bytes, status_code: int = 200) -> None:
            self.send_response(status_code)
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


def _fake_scenario_payload(unsafe_marker: str | None = None) -> JsonObject:
    return {
        "scenario_id": "scenario-provider-preset-matrix",
        "title": "Provider Preset Matrix Scenario",
        "public_premise": unsafe_marker
        or "A fake-server matrix hotel compares local provider request shapes.",
        "opening_scene": "The party arrives while three adapters ring the desk bell.",
        "location_name": "Matrix Hotel Lobby",
        "npc_name": "Matrix Night Clerk",
        "public_clue": "Adapter brass key",
    }


def _fake_party_payload(players: int) -> JsonObject:
    return {"players": players, "roster_prefix": "Matrix Fake Server AI PL"}


def _fake_turn_response(actor_id: str, round_index: int) -> JsonObject:
    return {
        "status": "ok",
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "safe_summary": f"matrix-fake-server-summary-round-{round_index}-{actor_id}",
        "metadata": {
            "provider_shape": "provider-preset-matrix-fake-server",
            "provider_body_persisted": False,
        },
    }


def _provider_response_bytes(provider_preset: str, payload: Mapping[str, Any]) -> bytes:
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    if provider_preset == "openai-compatible-chat":
        return _json_bytes({"choices": [{"message": {"content": content}}]})
    if provider_preset == "ollama-generate":
        return _json_bytes({"response": content})
    return _json_bytes({"content": content})


def _missing_response_for_preset(provider_preset: str) -> Mapping[str, Any]:
    if provider_preset == "openai-compatible-chat":
        return {"choices": [{"message": {}}]}
    if provider_preset == "ollama-generate":
        return {"done": True}
    return {"timings": {}}


def _provider_preset_from_request(payload: Mapping[str, Any]) -> str:
    if "messages" in payload:
        return "openai-compatible-chat"
    if "prompt" in payload and "n_predict" in payload:
        return "llama-cpp-completion"
    if "prompt" in payload:
        return "ollama-generate"
    return "project-safe-json"


def _contract_payload_from_request(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    prompt = ""
    messages = payload.get("messages")
    if isinstance(messages, Sequence) and not isinstance(messages, (str, bytes, bytearray)):
        if messages and isinstance(messages[-1], Mapping):
            prompt = str(messages[-1].get("content") or "")
    elif "prompt" in payload:
        prompt = str(payload.get("prompt") or "")
    if not prompt:
        return payload
    try:
        parsed = json.loads(prompt)
    except json.JSONDecodeError:
        return _compact_loop_turn_contract_payload(prompt)
    inner = parsed.get("request_payload")
    return inner if isinstance(inner, Mapping) else parsed


def _compact_loop_turn_contract_payload(prompt: str) -> Mapping[str, Any]:
    rows: dict[str, str] = {}
    for line in prompt.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            rows[key.strip()] = value.strip()
    return {
        "request_type": rows.get("REQUEST_TYPE", "loop_turn"),
        "actor_id": rows.get("REQUEST_ACTOR_ID", ""),
        "role": rows.get("REQUEST_ACTOR_ROLE", ""),
        "round_index": int(rows.get("REQUEST_ROUND_INDEX") or 1),
        "metadata": {"variant": rows.get("REQUEST_VARIANT", "")},
    }


def _boundary_payload(*, ok: bool, reason: str | None = None) -> JsonObject:
    payload: JsonObject = {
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


def _single_failure_payload(*, provider_preset: str, reason: str) -> JsonObject:
    return {
        "provider_preset": provider_preset,
        "success": False,
        "reason": reason,
        "real_provider_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _render_matrix_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Provider Preset Fake-Server Matrix",
        "",
        "fake-server evidence, not real provider success.",
        "raw_provider_body_persisted=false.",
        "",
        "## Preset shapes",
        "- openai-compatible-chat: OpenAI-compatible messages / choices response",
        "- ollama-generate: Ollama prompt / response",
        "- llama-cpp-completion: llama.cpp prompt / content",
        "",
        "## Results",
    ]
    for entry in payload.get("entries", ()):
        if not isinstance(entry, Mapping):
            continue
        lines.extend(
            [
                f"- {entry.get('provider_preset')}: "
                f"{entry.get('provider_request_shape')} -> "
                f"{entry.get('provider_response_shape')} "
                f"success={str(bool(entry.get('success'))).lower()} "
                f"stop_reason={entry.get('stop_reason')}",
            ]
        )
    lines.extend(
        [
            "",
            "## Safety boundary",
            "- Sandbox only",
            "- Not authoritative",
            "- No DB write",
            "- No real provider",
            "- No review enqueue",
            "- No canonical mutation",
            "- No table-loop",
            "- Requires human review for handoff",
            "",
        ]
    )
    return "\n".join(lines)


def _safe_error_excerpt(value: str) -> str:
    cleaned = value.replace("raw_context", "unsafe-marker").replace(
        "raw_provider_envelope",
        "provider-envelope-marker",
    )
    return cleaned[:400]


def _safe_label(value: str) -> str:
    return value.replace(".", "-").replace("/", "-").replace("\\", "-").replace(":", "-")


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


class _ProviderServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[JsonObject] = []

    @property
    def request_shapes(self) -> list[str]:
        return [str(request["request_shape"]) for request in self.requests]


if __name__ == "__main__":
    raise SystemExit(main())
