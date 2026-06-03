from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_actual_http_transport import is_localhost_url
from coc_runner.application.ai_sandbox_display_locale import DEFAULT_DISPLAY_LOCALE
from coc_runner.application.ai_sandbox_run_persistence import (
    build_sandbox_run_record_from_artifact,
)
from coc_runner.infrastructure.ai_sandbox_run_persistence_sqlite import (
    persist_sandbox_run_record,
    validate_dev_sandbox_db_path,
)
from scripts.run_self_orchestrated_local_provider_smoke import (
    OLLAMA_GENERATE_URL,
    run_self_orchestrated_local_provider_smoke,
)


JsonObject = dict[str, Any]
SelfSmokeRunner = Callable[..., JsonObject]

REPORT_JSON_NAME = "ai-sandbox-real-provider-stability-benchmark.json"
REPORT_MD_NAME = "ai-sandbox-real-provider-stability-benchmark.md"
DEFAULT_PROVIDER_PRESET = "ollama-generate"
DEFAULT_PROVIDER_MODEL = "qwen2.5:1.5b"


@dataclass(frozen=True)
class BenchmarkConfig:
    output_dir: Path
    runs: int
    provider_preset: str
    preferred_provider_model: str
    display_locale: str
    players: int
    max_rounds: int
    base_url: str
    localhost_only: bool
    operator_authorizes_local_resource_use: bool
    raw_body_never_persisted_ack: bool
    no_downloads: bool
    no_installs_without_allowlist: bool
    no_db_write: bool
    no_review_enqueue: bool
    no_canonical_mutation: bool
    no_table_loop: bool
    no_behavior_memory: bool
    provider_call_timeout_seconds: int = 20
    provider_startup_timeout_seconds: int = 30
    persist_dev_run_index: bool = False
    dev_db_path: Path | None = None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a dev-only localhost real-provider stability benchmark for the "
            "AI Sandbox cyber-cricket smoke path. It performs multiple single-run "
            "attempts, never persists raw provider bodies, and does not touch "
            "production DB, review, canonical state, or table-loop."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--preferred-provider-model", default=DEFAULT_PROVIDER_MODEL)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--max-rounds", type=int, default=1)
    parser.add_argument("--base-url", default=OLLAMA_GENERATE_URL)
    parser.add_argument("--provider-call-timeout-seconds", type=int, default=20)
    parser.add_argument("--provider-startup-timeout-seconds", type=int, default=30)
    parser.add_argument("--localhost-only", action="store_true")
    parser.add_argument("--operator-authorizes-local-resource-use", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--no-downloads", action="store_true")
    parser.add_argument("--no-installs-without-allowlist", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    parser.add_argument("--persist-dev-run-index", action="store_true")
    parser.add_argument(
        "--dev-db-path",
        default=(
            "build-artifacts/local-model-baseline/phase49b/"
            "ai-sandbox-run-index.sqlite"
        ),
    )
    return parser


def run(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    config = BenchmarkConfig(
        output_dir=Path(args.output_dir),
        runs=int(args.runs),
        provider_preset=str(args.provider_preset),
        preferred_provider_model=str(args.preferred_provider_model),
        display_locale=str(args.display_locale),
        players=int(args.players),
        max_rounds=int(args.max_rounds),
        base_url=str(args.base_url),
        localhost_only=bool(args.localhost_only),
        operator_authorizes_local_resource_use=bool(
            args.operator_authorizes_local_resource_use
        ),
        raw_body_never_persisted_ack=bool(args.raw_body_never_persisted_ack),
        no_downloads=bool(args.no_downloads),
        no_installs_without_allowlist=bool(args.no_installs_without_allowlist),
        no_db_write=bool(args.no_db_write),
        no_review_enqueue=bool(args.no_review_enqueue),
        no_canonical_mutation=bool(args.no_canonical_mutation),
        no_table_loop=bool(args.no_table_loop),
        no_behavior_memory=bool(args.no_behavior_memory),
        provider_call_timeout_seconds=int(args.provider_call_timeout_seconds),
        provider_startup_timeout_seconds=int(args.provider_startup_timeout_seconds),
        persist_dev_run_index=bool(args.persist_dev_run_index),
        dev_db_path=Path(args.dev_db_path),
    )
    payload = run_stability_benchmark(config)
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def run_stability_benchmark(
    config: BenchmarkConfig,
    *,
    self_smoke_runner: SelfSmokeRunner = run_self_orchestrated_local_provider_smoke,
) -> JsonObject:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    invalid = validate_benchmark_config(config)
    if invalid is not None:
        payload = _base_summary(config, error=invalid)
        _write_reports(config.output_dir, payload)
        return payload

    run_results: list[JsonObject] = []
    for run_number in range(1, config.runs + 1):
        run_dir = config.output_dir / f"run-{run_number:02d}"
        smoke_payload = self_smoke_runner(
            output_dir=run_dir,
            display_locale=config.display_locale,
            players=config.players,
            max_rounds=config.max_rounds,
            probe_timeout_seconds=1.0,
            manual_smoke_timeout_seconds=config.provider_call_timeout_seconds,
            provider_startup_timeout_seconds=config.provider_startup_timeout_seconds,
            allow_temporary_local_provider_start=False,
            allow_tool_install=False,
            allow_model_download=False,
            preferred_provider_model=config.preferred_provider_model,
            operator_authorizes_local_resource_use=(
                config.operator_authorizes_local_resource_use
            ),
            raw_body_never_persisted_ack=config.raw_body_never_persisted_ack,
            no_downloads=config.no_downloads,
            no_installs=False,
            no_installs_without_allowlist=config.no_installs_without_allowlist,
            localhost_only=config.localhost_only,
            cleanup_started_process=True,
            no_db_write=True,
            no_review_enqueue=config.no_review_enqueue,
            no_canonical_mutation=config.no_canonical_mutation,
            no_table_loop=config.no_table_loop,
        )
        run_summary = summarize_benchmark_run(
            run_id=f"run-{run_number:02d}",
            output_dir=run_dir,
            payload=smoke_payload,
        )
        if config.persist_dev_run_index:
            _persist_run_if_possible(config=config, run_summary=run_summary)
        run_results.append(run_summary)

    payload = build_benchmark_summary(config=config, runs=run_results)
    _write_reports(config.output_dir, payload)
    return payload


def validate_benchmark_config(config: BenchmarkConfig) -> str | None:
    if config.runs < 3 or config.runs > 5:
        return "runs_must_be_between_3_and_5"
    if config.provider_preset != DEFAULT_PROVIDER_PRESET:
        return "unsupported_provider_preset"
    if config.display_locale != DEFAULT_DISPLAY_LOCALE:
        return "unsupported_display_locale"
    if config.players != 2:
        return "players_must_be_2"
    if config.max_rounds != 1:
        return "max_rounds_must_be_1"
    if not config.localhost_only:
        return "missing_ack:localhost_only"
    if not is_localhost_url(config.base_url):
        return "non_localhost_provider_forbidden"
    if "data/coc_runner.db" in str(config.output_dir).replace("\\", "/").casefold():
        return "production_db_path_forbidden"
    required_flags = {
        "operator_authorizes_local_resource_use": (
            config.operator_authorizes_local_resource_use
        ),
        "raw_body_never_persisted_ack": config.raw_body_never_persisted_ack,
        "no_downloads": config.no_downloads,
        "no_installs_without_allowlist": config.no_installs_without_allowlist,
        "no_review_enqueue": config.no_review_enqueue,
        "no_canonical_mutation": config.no_canonical_mutation,
        "no_table_loop": config.no_table_loop,
        "no_behavior_memory": config.no_behavior_memory,
    }
    if not config.persist_dev_run_index:
        required_flags["no_db_write"] = config.no_db_write
    for key, value in required_flags.items():
        if not value:
            return f"missing_ack:{key}"
    if config.provider_call_timeout_seconds < 1 or config.provider_call_timeout_seconds > 120:
        return "provider_call_timeout_out_of_range"
    if (
        config.provider_startup_timeout_seconds < 1
        or config.provider_startup_timeout_seconds > 600
    ):
        return "provider_startup_timeout_out_of_range"
    if config.persist_dev_run_index and config.dev_db_path is not None:
        try:
            validate_dev_sandbox_db_path(config.dev_db_path)
        except ValueError as exc:
            return str(exc)
    return None


def build_run_command_previews(config: BenchmarkConfig) -> list[list[str]]:
    previews: list[list[str]] = []
    for run_number in range(1, config.runs + 1):
        previews.append(
            [
                sys.executable,
                "scripts/run_self_orchestrated_local_provider_smoke.py",
                "--output-dir",
                str(config.output_dir / f"run-{run_number:02d}"),
                "--display-locale",
                config.display_locale,
                "--players",
                str(config.players),
                "--max-rounds",
                str(config.max_rounds),
                "--preferred-provider-model",
                config.preferred_provider_model,
                "--provider-call-timeout-seconds",
                str(config.provider_call_timeout_seconds),
                "--provider-startup-timeout-seconds",
                str(config.provider_startup_timeout_seconds),
                "--localhost-only",
                "--operator-authorizes-local-resource-use",
                "--raw-body-never-persisted-ack",
                "--no-downloads",
                "--no-installs-without-allowlist",
                "--cleanup-started-process",
                "--no-db-write",
                "--no-review-enqueue",
                "--no-canonical-mutation",
                "--no-table-loop",
            ]
        )
    return previews


def summarize_benchmark_run(
    *,
    run_id: str,
    output_dir: Path,
    payload: Mapping[str, Any],
) -> JsonObject:
    artifact_paths = _artifact_paths(payload)
    run_json = _read_run_json(artifact_paths.get("run_json_path", ""))
    stop_reason = _text(
        payload.get("stop_reason") or run_json.get("stop_reason") or ""
    )
    provider_model = _text(
        payload.get("provider_model") or run_json.get("provider_model") or ""
    )
    provider_model_source = _text(
        payload.get("provider_model_source")
        or run_json.get("provider_model_source")
        or ""
    )
    total_calls = _int(
        payload.get("total_provider_call_count")
        or run_json.get("total_provider_call_count")
    )
    retry_count = _int(payload.get("retry_count") or run_json.get("retry_count"))
    raw_persisted = _bool(
        payload.get("raw_provider_body_persisted")
        or run_json.get("raw_provider_body_persisted")
    )
    max_rounds_reached = _bool(
        payload.get("max_rounds_reached") or run_json.get("max_rounds_reached")
    )
    real_success = _bool(
        payload.get("real_provider_success") or run_json.get("real_provider_success")
    )
    success = bool(real_success and max_rounds_reached and not raw_persisted)
    contract_error_code = _first_text(
        payload.get("turn_contract_error_code"),
        payload.get("contract_error_code"),
        run_json.get("turn_contract_error_code"),
        run_json.get("contract_error_code"),
    )
    return {
        "run_id": run_id,
        "output_dir": str(output_dir),
        "success": success,
        "smoke_status": _text(payload.get("smoke_status")),
        "stop_reason": stop_reason,
        "provider_called": _bool(payload.get("provider_called")),
        "provider_preset": _text(
            payload.get("provider_preset") or run_json.get("provider_preset")
        ),
        "provider_model": provider_model,
        "provider_model_source": provider_model_source,
        "scenario_generated": _bool(
            payload.get("scenario_generated") or run_json.get("scenario_generated")
        ),
        "party_generated": _bool(
            payload.get("party_generated") or run_json.get("party_generated")
        ),
        "loop_ran": _bool(payload.get("loop_ran") or run_json.get("loop_ran")),
        "max_rounds_reached": max_rounds_reached,
        "retry_count": retry_count,
        "provider_call_count": total_calls,
        "raw_provider_body_persisted": raw_persisted,
        "contract_error_code": contract_error_code,
        "artifact_paths": artifact_paths,
    }


def build_benchmark_summary(
    *,
    config: BenchmarkConfig,
    runs: Sequence[Mapping[str, Any]],
) -> JsonObject:
    success_count = sum(1 for run in runs if bool(run.get("success")))
    failure_count = len(runs) - success_count
    stop_reasons = Counter(_text(run.get("stop_reason")) or "unknown" for run in runs)
    contract_errors = Counter(
        _text(run.get("contract_error_code"))
        for run in runs
        if _text(run.get("contract_error_code"))
    )
    total_provider_calls = sum(_int(run.get("provider_call_count")) for run in runs)
    total_retry_count = sum(_int(run.get("retry_count")) for run in runs)
    success_rate = success_count / len(runs) if runs else 0.0
    provider_model = _first_text(
        *[run.get("provider_model") for run in runs],
        config.preferred_provider_model,
    )
    provider_model_source = _first_text(
        *[run.get("provider_model_source") for run in runs]
    )
    return {
        "ok": True,
        "benchmark_id": "phase49b-real-provider-stability-benchmark",
        "benchmark_timestamp_utc": _utc_now_label(),
        "run_count_requested": config.runs,
        "run_count_completed": len(runs),
        "provider_preset": config.provider_preset,
        "provider_model": provider_model,
        "provider_model_source": provider_model_source,
        "localhost_only": True,
        "raw_provider_body_persisted": any(
            bool(run.get("raw_provider_body_persisted")) for run in runs
        ),
        "success_count": success_count,
        "failure_count": failure_count,
        "success_rate": success_rate,
        "stop_reason_counts": dict(sorted(stop_reasons.items())),
        "contract_error_counts": dict(sorted(contract_errors.items())),
        "max_rounds_reached_count": sum(
            1 for run in runs if bool(run.get("max_rounds_reached"))
        ),
        "scenario_generated_count": sum(
            1 for run in runs if bool(run.get("scenario_generated"))
        ),
        "party_generated_count": sum(
            1 for run in runs if bool(run.get("party_generated"))
        ),
        "loop_ran_count": sum(1 for run in runs if bool(run.get("loop_ran"))),
        "total_provider_call_count": total_provider_calls,
        "total_retry_count": total_retry_count,
        "average_provider_calls_per_run": (
            total_provider_calls / len(runs) if runs else 0.0
        ),
        "db_written": bool(config.persist_dev_run_index),
        "production_db_touched": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "runs": [dict(run) for run in runs],
        "run_command_previews": build_run_command_previews(config),
        "recommended_next_phase": recommended_next_phase(success_rate),
    }


def recommended_next_phase(success_rate: float) -> str:
    if success_rate >= 0.8:
        return "Phase 49C: gameplay depth pass for 3-round real-provider runs"
    return "Phase 49C: stability hardening based on most common failure reason"


def _base_summary(config: BenchmarkConfig, *, error: str) -> JsonObject:
    return {
        "ok": False,
        "benchmark_id": "phase49b-real-provider-stability-benchmark",
        "benchmark_timestamp_utc": _utc_now_label(),
        "error": error,
        "run_count_requested": config.runs,
        "run_count_completed": 0,
        "provider_preset": config.provider_preset,
        "provider_model": config.preferred_provider_model,
        "localhost_only": bool(config.localhost_only),
        "raw_provider_body_persisted": False,
        "success_count": 0,
        "failure_count": 0,
        "success_rate": 0.0,
        "stop_reason_counts": {},
        "contract_error_counts": {},
        "total_retry_count": 0,
        "db_written": False,
        "production_db_touched": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "runs": [],
        "recommended_next_phase": recommended_next_phase(0.0),
    }


def _persist_run_if_possible(
    *,
    config: BenchmarkConfig,
    run_summary: Mapping[str, Any],
) -> None:
    if config.dev_db_path is None:
        return
    run_json_path = str(
        (run_summary.get("artifact_paths") or {}).get("run_json_path") or ""
    )
    if not run_json_path:
        return
    path = Path(run_json_path)
    if not path.exists():
        return
    run_payload = json.loads(path.read_text(encoding="utf-8"))
    artifact_paths = {
        "run_json": run_json_path,
        "preview_md": str(
            (run_summary.get("artifact_paths") or {}).get("preview_md_path") or ""
        ),
        "report_html": str(
            (run_summary.get("artifact_paths") or {}).get("report_html_path") or ""
        ),
        "replay_viewer": str(
            (run_summary.get("artifact_paths") or {}).get("replay_html_path") or ""
        ),
    }
    record = build_sandbox_run_record_from_artifact(run_payload, artifact_paths)
    persist_sandbox_run_record(config.dev_db_path, record)


def _write_reports(output_dir: Path, payload: Mapping[str, Any]) -> None:
    json_path = output_dir / REPORT_JSON_NAME
    md_path = output_dir / REPORT_MD_NAME
    report_payload = dict(payload)
    report_payload["report_json_path"] = str(json_path)
    report_payload["report_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_markdown(report_payload), encoding="utf-8")
    payload.clear() if isinstance(payload, dict) else None
    if isinstance(payload, dict):
        payload.update(report_payload)


def _render_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# AI Sandbox Real-provider Stability Benchmark",
            "",
            "## AI 沙盒真实 provider 稳定性基准",
            "",
            f"- provider_model: `{payload.get('provider_model')}`",
            f"- provider_preset: `{payload.get('provider_preset')}`",
            f"- run_count_requested: `{payload.get('run_count_requested')}`",
            f"- run_count_completed: `{payload.get('run_count_completed')}`",
            f"- success_count: `{payload.get('success_count')}`",
            f"- failure_count: `{payload.get('failure_count')}`",
            f"- success_rate: `{payload.get('success_rate')}`",
            f"- max_rounds_reached_count: `{payload.get('max_rounds_reached_count')}`",
            f"- stop_reason_counts: `{payload.get('stop_reason_counts')}`",
            f"- contract_error_counts: `{payload.get('contract_error_counts')}`",
            f"- total_provider_call_count: `{payload.get('total_provider_call_count')}`",
            f"- total_retry_count: `{payload.get('total_retry_count')}`",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            f"- recommended_next_phase: `{payload.get('recommended_next_phase')}`",
            "",
        )
    )


def _artifact_paths(payload: Mapping[str, Any]) -> dict[str, str]:
    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, Mapping):
        artifacts = {}
    keys = (
        "run_json_path",
        "preview_md_path",
        "summary_md_path",
        "report_html_path",
        "replay_html_path",
        "replay_md_path",
        "smoke_json_path",
        "smoke_md_path",
        "failure_path",
    )
    return {key: str(artifacts.get(key) or payload.get(key) or "") for key in keys}


def _read_run_json(path_text: str) -> Mapping[str, Any]:
    if not path_text:
        return {}
    path = Path(path_text)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, Mapping) else {}


def _first_text(*values: Any) -> str:
    for value in values:
        text = _text(value)
        if text:
            return text
    return ""


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().casefold() == "true"


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    return int(text) if text else 0


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
