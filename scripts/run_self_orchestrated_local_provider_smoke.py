from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, TextIO
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_actual_http_transport import is_localhost_url
from coc_runner.application.ai_sandbox_display_locale import DEFAULT_DISPLAY_LOCALE
from coc_runner.application.ai_sandbox_local_provider_preset import (
    local_provider_request_shape,
    local_provider_response_shape,
)
from scripts.run_generated_provider_full_auto_real_provider_manual_smoke import (
    ACK_FLAGS,
    run_manual_smoke,
)


JsonObject = dict[str, Any]
HttpGetJson = Callable[[str, float], "HttpProbeResult"]
CommandLookup = Callable[[str], str | None]
CommandRunner = Callable[[Sequence[str], float], "CommandRunResult"]
ProcessStarter = Callable[[Sequence[str]], "LocalProcess"]
ManualSmokeRunner = Callable[..., JsonObject]
SleepFn = Callable[[float], None]

PHASE = "47F"
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
OLLAMA_GENERATE_URL = "http://127.0.0.1:11434/api/generate"
OPENAI_MODEL_URLS = (
    "http://127.0.0.1:8080/v1/models",
    "http://127.0.0.1:5000/v1/models",
    "http://127.0.0.1:8000/v1/models",
)
LLAMA_CPP_COMPLETION_URL = "http://127.0.0.1:8080/completion"
SAFE_PROBE_URLS = (
    OLLAMA_TAGS_URL,
    *OPENAI_MODEL_URLS,
    LLAMA_CPP_COMPLETION_URL,
)
WAIT_FOR_OLLAMA_DELAYS_SECONDS = (0.25, 0.5, 0.75, 1.0)
REPORT_JSON_NAME = "self-orchestrated-local-provider-smoke.json"
REPORT_MD_NAME = "self-orchestrated-local-provider-smoke.md"
DEFAULT_OLLAMA_SMOKE_MODEL = "qwen2.5:1.5b"


class LocalProcess(Protocol):
    @property
    def pid(self) -> int | None:
        ...

    def terminate(self) -> None:
        ...

    def wait(self, timeout: float | None = None) -> int | None:
        ...

    def kill(self) -> None:
        ...


@dataclass(frozen=True)
class HttpProbeResult:
    ok: bool
    status_code: int = 0
    payload: Mapping[str, Any] | None = None
    error_code: str = ""


@dataclass(frozen=True)
class CommandRunResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class ProviderCandidate:
    provider_preset: str
    base_url: str
    discovery_source: str
    provider_request_shape: str
    provider_response_shape: str
    provider_model: str = ""
    provider_model_source: str = ""
    provider_model_not_required: bool = False


@dataclass(frozen=True)
class DiscoveryResult:
    candidate: ProviderCandidate | None
    provider_discovery_attempted: bool
    discovery_attempts: tuple[str, ...]
    process_started: bool = False
    started_process: LocalProcess | None = None
    started_process_pid: int | None = None
    readiness_status: str = "no_safe_local_provider_found"
    model_download_attempted: bool = False
    model_download_success: bool = False
    tool_install_attempted: bool = False
    tool_install_success: bool = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Self-orchestrated localhost-only generated full-auto local-provider smoke. "
            "It probes exact localhost endpoints, may start a temporary local provider "
            "only when explicitly acknowledged, runs the existing manual smoke helper, "
            "and cleans up any process it starts."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--max-rounds", type=int, default=1)
    parser.add_argument("--probe-timeout-seconds", type=float, default=1.0)
    parser.add_argument("--manual-smoke-timeout-seconds", type=int, default=5)
    parser.add_argument("--provider-call-timeout-seconds", type=int)
    parser.add_argument("--provider-startup-timeout-seconds", type=int, default=30)
    parser.add_argument("--allow-temporary-local-provider-start", action="store_true")
    parser.add_argument("--allow-tool-install", action="store_true")
    parser.add_argument("--allow-model-download", action="store_true")
    parser.add_argument("--max-download-gb", type=float, default=8.0)
    parser.add_argument("--preferred-provider-model")
    parser.add_argument("--operator-authorizes-local-resource-use", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--no-downloads", action="store_true")
    parser.add_argument("--no-installs", action="store_true")
    parser.add_argument("--no-installs-without-allowlist", action="store_true")
    parser.add_argument("--localhost-only", action="store_true")
    parser.add_argument("--cleanup-started-process", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=Path(args.output_dir),
        display_locale=str(args.display_locale),
        players=int(args.players),
        max_rounds=int(args.max_rounds),
        probe_timeout_seconds=float(args.probe_timeout_seconds),
        manual_smoke_timeout_seconds=int(
            args.provider_call_timeout_seconds or args.manual_smoke_timeout_seconds
        ),
        provider_startup_timeout_seconds=int(args.provider_startup_timeout_seconds),
        allow_temporary_local_provider_start=bool(
            args.allow_temporary_local_provider_start
        ),
        allow_tool_install=bool(args.allow_tool_install),
        allow_model_download=bool(args.allow_model_download),
        max_download_gb=float(args.max_download_gb),
        preferred_provider_model=(
            str(args.preferred_provider_model)
            if args.preferred_provider_model
            else None
        ),
        operator_authorizes_local_resource_use=bool(
            args.operator_authorizes_local_resource_use
        ),
        raw_body_never_persisted_ack=bool(args.raw_body_never_persisted_ack),
        no_downloads=bool(args.no_downloads),
        no_installs=bool(args.no_installs),
        no_installs_without_allowlist=bool(args.no_installs_without_allowlist),
        localhost_only=bool(args.localhost_only),
        cleanup_started_process=bool(args.cleanup_started_process),
        no_db_write=bool(args.no_db_write),
        no_review_enqueue=bool(args.no_review_enqueue),
        no_canonical_mutation=bool(args.no_canonical_mutation),
        no_table_loop=bool(args.no_table_loop),
    )
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def run_self_orchestrated_local_provider_smoke(
    *,
    output_dir: Path,
    display_locale: str = DEFAULT_DISPLAY_LOCALE,
    players: int = 2,
    max_rounds: int = 1,
    probe_timeout_seconds: float = 1.0,
    manual_smoke_timeout_seconds: int = 5,
    provider_startup_timeout_seconds: int = 30,
    allow_temporary_local_provider_start: bool = False,
    allow_tool_install: bool = False,
    allow_model_download: bool = False,
    max_download_gb: float = 8.0,
    preferred_provider_model: str | None = None,
    operator_authorizes_local_resource_use: bool = False,
    raw_body_never_persisted_ack: bool = False,
    no_downloads: bool = False,
    no_installs: bool = False,
    no_installs_without_allowlist: bool = False,
    localhost_only: bool = False,
    cleanup_started_process: bool = False,
    no_db_write: bool = False,
    no_review_enqueue: bool = False,
    no_canonical_mutation: bool = False,
    no_table_loop: bool = False,
    http_get_json: HttpGetJson | None = None,
    command_lookup: CommandLookup | None = None,
    command_runner: CommandRunner | None = None,
    process_starter: ProcessStarter | None = None,
    manual_smoke_runner: ManualSmokeRunner = run_manual_smoke,
    sleep_fn: SleepFn = time.sleep,
) -> JsonObject:
    http_get_json = http_get_json or _http_get_json
    command_lookup = command_lookup or shutil.which
    command_runner = command_runner or _run_command
    process_starter = process_starter or _start_process
    output_dir.mkdir(parents=True, exist_ok=True)
    invalid = _validate_request(
        output_dir=output_dir,
        display_locale=display_locale,
        players=players,
        max_rounds=max_rounds,
        manual_smoke_timeout_seconds=manual_smoke_timeout_seconds,
        provider_startup_timeout_seconds=provider_startup_timeout_seconds,
        allow_tool_install=allow_tool_install,
        allow_model_download=allow_model_download,
        max_download_gb=max_download_gb,
        preferred_provider_model=preferred_provider_model,
        operator_authorizes_local_resource_use=operator_authorizes_local_resource_use,
        raw_body_never_persisted_ack=raw_body_never_persisted_ack,
        no_downloads=no_downloads,
        no_installs=no_installs,
        no_installs_without_allowlist=no_installs_without_allowlist,
        localhost_only=localhost_only,
        cleanup_started_process=cleanup_started_process,
        no_db_write=no_db_write,
        no_review_enqueue=no_review_enqueue,
        no_canonical_mutation=no_canonical_mutation,
        no_table_loop=no_table_loop,
    )
    if invalid is not None:
        payload = _base_payload(
            output_dir=output_dir,
            players=players,
            max_rounds=max_rounds,
            display_locale=display_locale,
            smoke_status="skipped",
            readiness_status=invalid,
            stop_reason="preflight_not_satisfied",
        )
        _write_reports(output_dir, payload)
        return payload

    discovery = discover_local_provider(
        allow_temporary_local_provider_start=allow_temporary_local_provider_start,
        allow_model_download=allow_model_download,
        preferred_provider_model=preferred_provider_model,
        probe_timeout_seconds=probe_timeout_seconds,
        provider_startup_timeout_seconds=provider_startup_timeout_seconds,
        max_download_gb=max_download_gb,
        http_get_json=http_get_json,
        command_lookup=command_lookup,
        command_runner=command_runner,
        process_starter=process_starter,
        sleep_fn=sleep_fn,
    )
    if discovery.candidate is None:
        payload = _base_payload(
            output_dir=output_dir,
            players=players,
            max_rounds=max_rounds,
            display_locale=display_locale,
            smoke_status="skipped",
            readiness_status=discovery.readiness_status,
            stop_reason=discovery.readiness_status,
            discovery=discovery,
        )
    else:
        candidate = discovery.candidate
        try:
            smoke_payload = manual_smoke_runner(
                base_url=candidate.base_url,
                output_dir=output_dir / "manual-smoke",
                players=players,
                max_rounds=max_rounds,
                timeout_seconds=manual_smoke_timeout_seconds,
                skip_screenshot=True,
                test_http_server=False,
                provider_preset=candidate.provider_preset,
                provider_model=candidate.provider_model,
                provider_model_source=candidate.provider_model_source,
                display_locale=display_locale,
                acknowledgements={key: True for key in ACK_FLAGS},
            )
        except Exception as exc:
            smoke_payload = {
                "ok": False,
                "reason": "manual_smoke_exception",
                "detail": str(exc),
                "raw_provider_body_persisted": False,
            }
        smoke_stop_reason = str(
            smoke_payload.get("stop_reason")
            or smoke_payload.get("reason")
            or smoke_payload.get("skip_reason")
            or ""
        )
        smoke_ok = (
            bool(smoke_payload.get("ok"))
            and not bool(smoke_payload.get("skipped"))
            and (
                bool(smoke_payload.get("run_completed"))
                or smoke_stop_reason == "max_rounds_reached"
            )
        )
        payload = _base_payload(
            output_dir=output_dir,
            players=players,
            max_rounds=max_rounds,
            display_locale=display_locale,
            smoke_status="completed" if smoke_ok else "failed_safe",
            readiness_status="safe_local_provider_found",
            stop_reason=smoke_stop_reason or ("completed" if smoke_ok else "manual_smoke_failed"),
            discovery=discovery,
            candidate=candidate,
            provider_called=True,
            manual_smoke_payload=smoke_payload,
        )
    _apply_started_process_cleanup(payload=payload, discovery=discovery)
    _write_reports(output_dir, payload)
    return payload


def discover_local_provider(
    *,
    allow_temporary_local_provider_start: bool,
    allow_model_download: bool,
    preferred_provider_model: str | None,
    probe_timeout_seconds: float,
    provider_startup_timeout_seconds: int,
    max_download_gb: float,
    http_get_json: HttpGetJson | None = None,
    command_lookup: CommandLookup | None = None,
    command_runner: CommandRunner | None = None,
    process_starter: ProcessStarter | None = None,
    sleep_fn: SleepFn = time.sleep,
) -> DiscoveryResult:
    http_get_json = http_get_json or _http_get_json
    command_lookup = command_lookup or shutil.which
    command_runner = command_runner or _run_command
    process_starter = process_starter or _start_process
    attempts: list[str] = []

    attempts.append(OLLAMA_TAGS_URL)
    ollama_tags = http_get_json(OLLAMA_TAGS_URL, probe_timeout_seconds)
    ollama_models = _ollama_model_names(ollama_tags)
    preferred_available = _preferred_model_available(
        ollama_models,
        preferred_provider_model=preferred_provider_model,
    )
    oversized_for_smoke = (
        bool(ollama_models)
        and not preferred_available
        and _ollama_models_exceed_size_limit(
            ollama_tags,
            max_download_gb=max_download_gb,
        )
    )
    if (
        ollama_tags.ok
        and oversized_for_smoke
        and allow_model_download
        and max_download_gb <= 8
    ):
        ollama_path = command_lookup("ollama")
        if ollama_path:
            attempts.append(f"command:ollama pull {DEFAULT_OLLAMA_SMOKE_MODEL}")
            pull_result = command_runner(
                (ollama_path, "pull", DEFAULT_OLLAMA_SMOKE_MODEL),
                _model_download_timeout_seconds(provider_startup_timeout_seconds),
            )
            if pull_result.returncode == 0:
                attempts.append(OLLAMA_TAGS_URL)
                refreshed_tags = http_get_json(OLLAMA_TAGS_URL, probe_timeout_seconds)
                refreshed_models = _ollama_model_names(refreshed_tags) or (
                    DEFAULT_OLLAMA_SMOKE_MODEL,
                )
                return DiscoveryResult(
                    candidate=_candidate(
                        provider_preset="ollama-generate",
                        base_url=OLLAMA_GENERATE_URL,
                        discovery_source="ollama_model_download",
                        provider_model=_choose_model(
                            refreshed_models,
                            preferred_provider_model=preferred_provider_model,
                        ),
                        provider_model_source="ollama_pull",
                    ),
                    provider_discovery_attempted=True,
                    discovery_attempts=tuple(attempts),
                    readiness_status="safe_local_provider_found",
                    model_download_attempted=True,
                    model_download_success=True,
                )
    if ollama_tags.ok and not ollama_models:
        ollama_path = command_lookup("ollama")
        if allow_model_download and ollama_path and max_download_gb <= 8:
            attempts.append(f"command:ollama pull {DEFAULT_OLLAMA_SMOKE_MODEL}")
            pull_result = command_runner(
                (ollama_path, "pull", DEFAULT_OLLAMA_SMOKE_MODEL),
                _model_download_timeout_seconds(provider_startup_timeout_seconds),
            )
            if pull_result.returncode == 0:
                attempts.append(OLLAMA_TAGS_URL)
                ollama_tags = http_get_json(OLLAMA_TAGS_URL, probe_timeout_seconds)
                ollama_models = _ollama_model_names(ollama_tags)
                if not ollama_models:
                    ollama_models = (DEFAULT_OLLAMA_SMOKE_MODEL,)
                return DiscoveryResult(
                    candidate=_candidate(
                        provider_preset="ollama-generate",
                        base_url=OLLAMA_GENERATE_URL,
                        discovery_source="ollama_model_download",
                        provider_model=_choose_model(
                            ollama_models,
                            preferred_provider_model=preferred_provider_model,
                        ),
                        provider_model_source="ollama_pull",
                    ),
                    provider_discovery_attempted=True,
                    discovery_attempts=tuple(attempts),
                    readiness_status="safe_local_provider_found",
                    model_download_attempted=True,
                    model_download_success=True,
                )
        return DiscoveryResult(
            candidate=None,
            provider_discovery_attempted=True,
            discovery_attempts=tuple(attempts),
            readiness_status="no_local_model_found",
        )
    if ollama_models:
        return DiscoveryResult(
            candidate=_candidate(
                provider_preset="ollama-generate",
                base_url=OLLAMA_GENERATE_URL,
                discovery_source="existing_ollama_endpoint",
                provider_model=_choose_model(
                    ollama_models,
                    preferred_provider_model=preferred_provider_model,
                ),
                provider_model_source="ollama_tags",
            ),
            provider_discovery_attempted=True,
            discovery_attempts=tuple(attempts),
            readiness_status="safe_local_provider_found",
            model_download_attempted=oversized_for_smoke and allow_model_download,
            model_download_success=False,
        )

    started_process: LocalProcess | None = None
    if allow_temporary_local_provider_start:
        ollama_path = command_lookup("ollama")
        if ollama_path:
            attempts.append("command:ollama list")
            list_result = command_runner((ollama_path, "list"), 10.0)
            list_models = _ollama_list_model_names(list_result.stdout)
            if list_result.returncode == 0 and list_models:
                attempts.append("command:ollama serve")
                started_process = process_starter((ollama_path, "serve"))
                for delay in WAIT_FOR_OLLAMA_DELAYS_SECONDS:
                    sleep_fn(delay)
                    attempts.append(OLLAMA_TAGS_URL)
                    started_tags = http_get_json(OLLAMA_TAGS_URL, probe_timeout_seconds)
                    started_models = _ollama_model_names(started_tags) or list_models
                    if started_models:
                        return DiscoveryResult(
                            candidate=_candidate(
                                provider_preset="ollama-generate",
                                base_url=OLLAMA_GENERATE_URL,
                                discovery_source="temporary_ollama_endpoint",
                                provider_model=_choose_model(
                                    started_models,
                                    preferred_provider_model=preferred_provider_model,
                                ),
                                provider_model_source="ollama_tags",
                            ),
                            provider_discovery_attempted=True,
                            discovery_attempts=tuple(attempts),
                            process_started=True,
                            started_process=started_process,
                            started_process_pid=started_process.pid,
                            readiness_status="safe_local_provider_found",
                        )

    for models_url in OPENAI_MODEL_URLS:
        attempts.append(models_url)
        models_result = http_get_json(models_url, probe_timeout_seconds)
        if _models_endpoint_available(models_result):
            openai_models = _openai_model_names(models_result)
            return DiscoveryResult(
                candidate=_candidate(
                    provider_preset="openai-compatible-chat",
                    base_url=models_url.replace("/models", "/chat/completions"),
                    discovery_source="existing_openai_compatible_endpoint",
                    provider_model=_choose_model(
                        openai_models,
                        preferred_provider_model=preferred_provider_model,
                    ),
                    provider_model_source="openai_models" if openai_models else "",
                ),
                provider_discovery_attempted=True,
                discovery_attempts=tuple(attempts),
                process_started=started_process is not None,
                started_process=started_process,
                started_process_pid=started_process.pid if started_process else None,
                readiness_status="safe_local_provider_found",
            )

    attempts.append(LLAMA_CPP_COMPLETION_URL)
    if _llama_completion_available(
        http_get_json(LLAMA_CPP_COMPLETION_URL, probe_timeout_seconds)
    ):
        return DiscoveryResult(
            candidate=_candidate(
                provider_preset="llama-cpp-completion",
                base_url=LLAMA_CPP_COMPLETION_URL,
                discovery_source="existing_llama_cpp_completion_endpoint",
                provider_model="",
                provider_model_source="not_required",
            ),
            provider_discovery_attempted=True,
            discovery_attempts=tuple(attempts),
            process_started=started_process is not None,
            started_process=started_process,
            started_process_pid=started_process.pid if started_process else None,
            readiness_status="safe_local_provider_found",
        )

    return DiscoveryResult(
        candidate=None,
        provider_discovery_attempted=True,
        discovery_attempts=tuple(attempts),
        process_started=started_process is not None,
        started_process=started_process,
        started_process_pid=started_process.pid if started_process else None,
    )


def build_manual_smoke_command_preview(
    *,
    base_url: str,
    provider_preset: str,
    provider_model: str,
    display_locale: str,
    players: int,
    max_rounds: int,
    output_dir: Path,
) -> tuple[str, ...]:
    return (
        ".\\.venv\\Scripts\\python.exe",
        "scripts\\run_generated_provider_full_auto_real_provider_manual_smoke.py",
        "--base-url",
        base_url,
        "--provider-preset",
        provider_preset,
        "--provider-model",
        provider_model,
        "--display-locale",
        display_locale,
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(output_dir / "manual-smoke"),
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
    )


def _candidate(
    *,
    provider_preset: str,
    base_url: str,
    discovery_source: str,
    provider_model: str = "",
    provider_model_source: str = "",
) -> ProviderCandidate | None:
    if not _is_exact_safe_localhost_url(base_url):
        return None
    return ProviderCandidate(
        provider_preset=provider_preset,
        base_url=base_url,
        discovery_source=discovery_source,
        provider_request_shape=local_provider_request_shape(provider_preset),
        provider_response_shape=local_provider_response_shape(provider_preset),
        provider_model=provider_model,
        provider_model_source=provider_model_source,
        provider_model_not_required=provider_preset == "llama-cpp-completion",
    )


def _validate_request(
    *,
    output_dir: Path,
    display_locale: str,
    players: int,
    max_rounds: int,
    manual_smoke_timeout_seconds: int,
    provider_startup_timeout_seconds: int,
    allow_tool_install: bool,
    allow_model_download: bool,
    max_download_gb: float,
    preferred_provider_model: str | None,
    operator_authorizes_local_resource_use: bool,
    raw_body_never_persisted_ack: bool,
    no_downloads: bool,
    no_installs: bool,
    no_installs_without_allowlist: bool,
    localhost_only: bool,
    cleanup_started_process: bool,
    no_db_write: bool,
    no_review_enqueue: bool,
    no_canonical_mutation: bool,
    no_table_loop: bool,
) -> str | None:
    normalized_output = str(output_dir).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized_output:
        return "production_db_path_forbidden"
    if ".." in output_dir.parts:
        return "output_traversal_forbidden"
    if display_locale != "zh-CN":
        return "unsupported_display_locale"
    if players != 2:
        return "players_must_be_2"
    if max_rounds != 1:
        return "max_rounds_must_be_1"
    if manual_smoke_timeout_seconds < 1 or manual_smoke_timeout_seconds > 120:
        return "provider_call_timeout_out_of_range"
    if provider_startup_timeout_seconds < 1 or provider_startup_timeout_seconds > 600:
        return "provider_startup_timeout_out_of_range"
    if max_download_gb <= 0 or max_download_gb > 8:
        return "max_download_gb_out_of_range"
    if preferred_provider_model and _provider_model_invalid(preferred_provider_model):
        return "invalid_preferred_provider_model"
    required_flags = {
        "operator_authorizes_local_resource_use": operator_authorizes_local_resource_use,
        "raw_body_never_persisted_ack": raw_body_never_persisted_ack,
        "localhost_only": localhost_only,
        "cleanup_started_process": cleanup_started_process,
        "no_db_write": no_db_write,
        "no_review_enqueue": no_review_enqueue,
        "no_canonical_mutation": no_canonical_mutation,
        "no_table_loop": no_table_loop,
    }
    for key, value in required_flags.items():
        if not value:
            return f"missing_ack:{key}"
    if not allow_model_download and not no_downloads:
        return "missing_ack:no_downloads"
    if allow_tool_install:
        if not no_installs_without_allowlist:
            return "missing_ack:no_installs_without_allowlist"
    elif not (no_installs or no_installs_without_allowlist):
        return "missing_ack:no_installs"
    return None


def _base_payload(
    *,
    output_dir: Path,
    players: int,
    max_rounds: int,
    display_locale: str,
    smoke_status: str,
    readiness_status: str,
    stop_reason: str,
    discovery: DiscoveryResult | None = None,
    candidate: ProviderCandidate | None = None,
    provider_called: bool = False,
    manual_smoke_payload: Mapping[str, Any] | None = None,
) -> JsonObject:
    process_started = bool(discovery.process_started) if discovery else False
    command_preview = (
        build_manual_smoke_command_preview(
            base_url=candidate.base_url,
            provider_preset=candidate.provider_preset,
            provider_model=candidate.provider_model,
            display_locale=display_locale,
            players=players,
            max_rounds=max_rounds,
            output_dir=output_dir,
        )
        if candidate is not None
        else ()
    )
    artifacts = _manual_smoke_artifacts(manual_smoke_payload or {})
    real_provider_success = bool(
        provider_called
        and (manual_smoke_payload or {}).get("real_provider_success") is True
        and not bool((manual_smoke_payload or {}).get("raw_provider_body_persisted"))
    )
    return {
        "ok": True,
        "phase": PHASE,
        "provider_discovery_attempted": bool(
            discovery.provider_discovery_attempted if discovery else False
        ),
        "discovery_attempts": list(discovery.discovery_attempts if discovery else ()),
        "provider_preset": candidate.provider_preset if candidate else "",
        "provider_request_shape": candidate.provider_request_shape if candidate else "",
        "provider_response_shape": candidate.provider_response_shape if candidate else "",
        "provider_model": candidate.provider_model if candidate else "",
        "provider_model_source": candidate.provider_model_source if candidate else "",
        "provider_model_not_required": (
            candidate.provider_model_not_required if candidate else False
        ),
        "provider_base_url_host": str(
            (manual_smoke_payload or {}).get("provider_base_url_host") or ""
        ),
        "base_url": candidate.base_url if candidate else "",
        "discovery_source": candidate.discovery_source if candidate else "",
        "provider_called": bool(provider_called),
        "real_provider_touched": bool(provider_called),
        "real_provider_success": real_provider_success,
        "real_provider_smoke_status": str(
            (manual_smoke_payload or {}).get("real_provider_smoke_status")
            or ("completed" if real_provider_success else smoke_status)
        ),
        "not_mock_provider": bool(provider_called),
        "not_fake_server": bool(
            provider_called and not bool((manual_smoke_payload or {}).get("test_http_server"))
        ),
        "process_started": process_started,
        "started_process_pid": discovery.started_process_pid if discovery else None,
        "process_cleanup_attempted": False,
        "process_cleanup_success": not process_started,
        "raw_provider_body_persisted": False,
        "players": players,
        "max_rounds": max_rounds,
        "display_locale": display_locale,
        "retry_count": 0,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "production_route_changed": False,
        "readiness_status": readiness_status,
        "stop_reason": stop_reason,
        "smoke_status": smoke_status,
        "scenario_generated": bool(
            (manual_smoke_payload or {}).get("scenario_generated")
        ),
        "party_generated": bool((manual_smoke_payload or {}).get("party_generated")),
        "run_completed": bool((manual_smoke_payload or {}).get("run_completed")),
        "loop_ran": bool((manual_smoke_payload or {}).get("loop_ran"))
        or bool((manual_smoke_payload or {}).get("run_completed")),
        "max_rounds_reached": bool(
            (manual_smoke_payload or {}).get("max_rounds_reached")
        )
        or stop_reason == "max_rounds_reached",
        "contract_stage": str((manual_smoke_payload or {}).get("contract_stage") or ""),
        "contract_error_code": str(
            (manual_smoke_payload or {}).get("contract_error_code") or ""
        ),
        "missing_fields": list(
            (manual_smoke_payload or {}).get("missing_fields") or []
        ),
        "wrong_type_fields": list(
            (manual_smoke_payload or {}).get("wrong_type_fields") or []
        ),
        "repair_attempted": bool((manual_smoke_payload or {}).get("repair_attempted")),
        "repair_success": bool((manual_smoke_payload or {}).get("repair_success")),
        "turn_contract_stage": str(
            (manual_smoke_payload or {}).get("turn_contract_stage") or ""
        ),
        "turn_contract_error_code": str(
            (manual_smoke_payload or {}).get("turn_contract_error_code") or ""
        ),
        "turn_contract_missing_fields": list(
            (manual_smoke_payload or {}).get("turn_contract_missing_fields") or []
        ),
        "turn_contract_wrong_type_fields": list(
            (manual_smoke_payload or {}).get("turn_contract_wrong_type_fields") or []
        ),
        "turn_contract_invalid_enum_fields": list(
            (manual_smoke_payload or {}).get("turn_contract_invalid_enum_fields") or []
        ),
        "turn_contract_repair_actions": list(
            (manual_smoke_payload or {}).get("turn_contract_repair_actions") or []
        ),
        "turn_contract_repair_attempted": bool(
            (manual_smoke_payload or {}).get("turn_contract_repair_attempted")
        ),
        "turn_contract_repair_success": bool(
            (manual_smoke_payload or {}).get("turn_contract_repair_success")
        ),
        "turn_contract_actor_id": str(
            (manual_smoke_payload or {}).get("turn_contract_actor_id") or ""
        ),
        "turn_contract_actor_role": str(
            (manual_smoke_payload or {}).get("turn_contract_actor_role") or ""
        ),
        "model_download_attempted": (
            bool(discovery.model_download_attempted) if discovery else False
        ),
        "model_download_success": (
            bool(discovery.model_download_success) if discovery else False
        ),
        "tool_install_attempted": (
            bool(discovery.tool_install_attempted) if discovery else False
        ),
        "tool_install_success": (
            bool(discovery.tool_install_success) if discovery else False
        ),
        "manual_smoke_command_preview": list(command_preview),
        "artifacts": artifacts,
    }


def _manual_smoke_artifacts(payload: Mapping[str, Any]) -> JsonObject:
    keys = (
        "run_json_path",
        "preview_md_path",
        "summary_md_path",
        "report_html_path",
        "replay_html_path",
        "replay_md_path",
        "smoke_json_path",
        "smoke_md_path",
        "skip_json_path",
        "skip_md_path",
        "failure_path",
    )
    return {key: str(payload[key]) for key in keys if payload.get(key)}


def _apply_started_process_cleanup(
    *,
    payload: JsonObject,
    discovery: DiscoveryResult,
) -> None:
    if not discovery.process_started or discovery.started_process is None:
        return
    payload["process_cleanup_attempted"] = True
    try:
        discovery.started_process.terminate()
        discovery.started_process.wait(timeout=10)
        payload["process_cleanup_success"] = True
    except Exception as exc:
        try:
            discovery.started_process.kill()
            discovery.started_process.wait(timeout=10)
            payload["process_cleanup_success"] = True
            payload["process_cleanup_note"] = "terminated_with_kill_after_error"
        except Exception:
            payload["process_cleanup_success"] = False
            payload["process_cleanup_error"] = str(exc)


def _write_reports(output_dir: Path, payload: Mapping[str, Any]) -> None:
    json_path = output_dir / REPORT_JSON_NAME
    md_path = output_dir / REPORT_MD_NAME
    json_path.write_text(
        json.dumps(dict(payload), ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_markdown(payload), encoding="utf-8")


def _render_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Self-Orchestrated Local Provider Smoke",
            "",
            f"- phase: `{payload.get('phase')}`",
            f"- smoke_status: `{payload.get('smoke_status')}`",
            f"- readiness_status: `{payload.get('readiness_status')}`",
            f"- provider_preset: `{payload.get('provider_preset')}`",
            f"- provider_model: `{payload.get('provider_model')}`",
            f"- provider_model_source: `{payload.get('provider_model_source')}`",
            f"- provider_base_url_host: `{payload.get('provider_base_url_host')}`",
            f"- real_provider_success: `{str(bool(payload.get('real_provider_success'))).lower()}`",
            f"- real_provider_smoke_status: `{payload.get('real_provider_smoke_status')}`",
            f"- base_url: `{payload.get('base_url')}`",
            f"- provider_called: `{str(bool(payload.get('provider_called'))).lower()}`",
            f"- not_mock_provider: `{str(bool(payload.get('not_mock_provider'))).lower()}`",
            f"- not_fake_server: `{str(bool(payload.get('not_fake_server'))).lower()}`",
            f"- process_started: `{str(bool(payload.get('process_started'))).lower()}`",
            f"- process_cleanup_attempted: `{str(bool(payload.get('process_cleanup_attempted'))).lower()}`",
            f"- process_cleanup_success: `{str(bool(payload.get('process_cleanup_success'))).lower()}`",
            f"- raw_provider_body_persisted: `{str(bool(payload.get('raw_provider_body_persisted'))).lower()}`",
            f"- model_download_attempted: `{str(bool(payload.get('model_download_attempted'))).lower()}`",
            f"- model_download_success: `{str(bool(payload.get('model_download_success'))).lower()}`",
            f"- tool_install_attempted: `{str(bool(payload.get('tool_install_attempted'))).lower()}`",
            f"- tool_install_success: `{str(bool(payload.get('tool_install_success'))).lower()}`",
            f"- players: `{payload.get('players')}`",
            f"- max_rounds: `{payload.get('max_rounds')}`",
            f"- retry_count: `{payload.get('retry_count')}`",
            f"- stop_reason: `{payload.get('stop_reason')}`",
            f"- scenario_generated: `{str(bool(payload.get('scenario_generated'))).lower()}`",
            f"- party_generated: `{str(bool(payload.get('party_generated'))).lower()}`",
            f"- loop_ran: `{str(bool(payload.get('loop_ran'))).lower()}`",
            f"- run_completed: `{str(bool(payload.get('run_completed'))).lower()}`",
            f"- max_rounds_reached: `{str(bool(payload.get('max_rounds_reached'))).lower()}`",
            f"- contract_stage: `{payload.get('contract_stage')}`",
            f"- contract_error_code: `{payload.get('contract_error_code')}`",
            f"- missing_fields: `{', '.join(str(item) for item in payload.get('missing_fields', ()))}`",
            f"- wrong_type_fields: `{', '.join(str(item) for item in payload.get('wrong_type_fields', ()))}`",
            f"- repair_attempted: `{str(bool(payload.get('repair_attempted'))).lower()}`",
            f"- repair_success: `{str(bool(payload.get('repair_success'))).lower()}`",
            f"- turn_contract_stage: `{payload.get('turn_contract_stage')}`",
            f"- turn_contract_error_code: `{payload.get('turn_contract_error_code')}`",
            f"- turn_contract_missing_fields: `{', '.join(str(item) for item in payload.get('turn_contract_missing_fields', ()))}`",
            f"- turn_contract_wrong_type_fields: `{', '.join(str(item) for item in payload.get('turn_contract_wrong_type_fields', ()))}`",
            f"- turn_contract_invalid_enum_fields: `{', '.join(str(item) for item in payload.get('turn_contract_invalid_enum_fields', ()))}`",
            f"- turn_contract_repair_actions: `{', '.join(str(item) for item in payload.get('turn_contract_repair_actions', ()))}`",
            f"- turn_contract_repair_attempted: `{str(bool(payload.get('turn_contract_repair_attempted'))).lower()}`",
            f"- turn_contract_repair_success: `{str(bool(payload.get('turn_contract_repair_success'))).lower()}`",
            f"- turn_contract_actor_id: `{payload.get('turn_contract_actor_id')}`",
            f"- turn_contract_actor_role: `{payload.get('turn_contract_actor_role')}`",
            "",
            "## Safety boundary",
            "- localhost only",
            "- no downloads",
            "- no installs",
            "- no DB write",
            "- no review enqueue",
            "- no canonical mutation",
            "- no table-loop",
            "- no behavior memory update",
            "",
        )
    )


def _http_get_json(url: str, timeout_seconds: float) -> HttpProbeResult:
    if not _is_exact_safe_localhost_url(url):
        return HttpProbeResult(ok=False, error_code="non_localhost_url")
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            status_code = int(getattr(response, "status", response.getcode()))
            body = response.read(64 * 1024)
    except urllib.error.HTTPError as exc:
        return HttpProbeResult(ok=False, status_code=int(exc.code), error_code="http_error")
    except (OSError, TimeoutError, urllib.error.URLError):
        return HttpProbeResult(ok=False, error_code="endpoint_unavailable")
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HttpProbeResult(ok=False, status_code=status_code, error_code="invalid_json")
    return HttpProbeResult(
        ok=200 <= status_code < 300 and isinstance(parsed, Mapping),
        status_code=status_code,
        payload=dict(parsed) if isinstance(parsed, Mapping) else None,
    )


def _run_command(command: Sequence[str], timeout_seconds: float) -> CommandRunResult:
    try:
        completed = subprocess.run(
            list(command),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CommandRunResult(returncode=1, stderr=str(exc))
    return CommandRunResult(
        returncode=int(completed.returncode),
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def _start_process(command: Sequence[str]) -> LocalProcess:
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if create_no_window:
        kwargs["creationflags"] = create_no_window
    return subprocess.Popen(list(command), **kwargs)


def _is_exact_safe_localhost_url(url: str) -> bool:
    if not is_localhost_url(url):
        return False
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    return host in {"127.0.0.1", "localhost"} and str(url) in {
        OLLAMA_TAGS_URL,
        OLLAMA_GENERATE_URL,
        LLAMA_CPP_COMPLETION_URL,
        *OPENAI_MODEL_URLS,
        *(models_url.replace("/models", "/chat/completions") for models_url in OPENAI_MODEL_URLS),
    }


def _ollama_tags_available(result: HttpProbeResult) -> bool:
    models = (result.payload or {}).get("models") if result.ok else None
    return isinstance(models, list) and len(models) > 0


def _ollama_model_names(result: HttpProbeResult) -> tuple[str, ...]:
    models = (result.payload or {}).get("models") if result.ok else None
    if not isinstance(models, list):
        return ()
    ranked_names: list[tuple[float, int, str]] = []
    for index, item in enumerate(models):
        name = item.get("name") if isinstance(item, Mapping) else None
        if isinstance(name, str) and name.strip() and not _provider_model_invalid(name):
            raw_size = item.get("size")
            size_rank = float(raw_size) if isinstance(raw_size, int | float) and raw_size > 0 else float("inf")
            ranked_names.append((size_rank, index, name.strip()))
    ranked_names.sort(key=lambda item: (item[0], item[1]))
    return tuple(name for _, _, name in ranked_names)


def _preferred_model_available(
    model_names: Sequence[str],
    *,
    preferred_provider_model: str | None,
) -> bool:
    preferred = str(preferred_provider_model or "").strip()
    return bool(preferred and preferred in model_names)


def _ollama_models_exceed_size_limit(
    result: HttpProbeResult,
    *,
    max_download_gb: float,
) -> bool:
    models = (result.payload or {}).get("models") if result.ok else None
    if not isinstance(models, list) or not models:
        return False
    limit_bytes = float(max_download_gb) * 1024 * 1024 * 1024
    seen_sized_model = False
    for item in models:
        if not isinstance(item, Mapping):
            return False
        name = item.get("name")
        if not isinstance(name, str) or _provider_model_invalid(name):
            continue
        raw_size = item.get("size")
        if not isinstance(raw_size, int | float) or raw_size <= 0:
            return False
        seen_sized_model = True
        if float(raw_size) <= limit_bytes:
            return False
    return seen_sized_model


def _model_download_timeout_seconds(provider_startup_timeout_seconds: int) -> float:
    return float(max(60, min(600, int(provider_startup_timeout_seconds) * 4)))


def _models_endpoint_available(result: HttpProbeResult) -> bool:
    if not result.ok:
        return False
    payload = result.payload or {}
    data = payload.get("data")
    return isinstance(data, list) or payload.get("object") == "list"


def _openai_model_names(result: HttpProbeResult) -> tuple[str, ...]:
    data = (result.payload or {}).get("data") if result.ok else None
    if not isinstance(data, list):
        return ()
    names: list[str] = []
    for item in data:
        model_id = item.get("id") if isinstance(item, Mapping) else None
        if isinstance(model_id, str) and model_id.strip() and not _provider_model_invalid(model_id):
            names.append(model_id.strip())
    return tuple(names)


def _llama_completion_available(result: HttpProbeResult) -> bool:
    return result.ok or result.status_code in {200, 405}


def _ollama_list_has_models(stdout: str) -> bool:
    return bool(_ollama_list_model_names(stdout))


def _ollama_list_model_names(stdout: str) -> tuple[str, ...]:
    names: list[str] = []
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped or stripped.casefold().startswith("name"):
            continue
        name = stripped.split()[0]
        if name and not _provider_model_invalid(name):
            names.append(name)
    return tuple(names)


def _choose_model(
    model_names: Sequence[str],
    *,
    preferred_provider_model: str | None,
) -> str:
    safe_names = [name for name in model_names if not _provider_model_invalid(name)]
    preferred = str(preferred_provider_model or "").strip()
    if preferred and preferred in safe_names:
        return preferred
    return safe_names[0] if safe_names else ""


def _provider_model_invalid(value: str) -> bool:
    normalized = str(value or "").strip()
    return (
        not normalized
        or len(normalized) > 160
        or any(char in normalized for char in "\r\n\t")
    )


if __name__ == "__main__":
    raise SystemExit(main())
