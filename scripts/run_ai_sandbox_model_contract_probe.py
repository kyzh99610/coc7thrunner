from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
    is_localhost_url,
)
from coc_runner.application.ai_sandbox_display_locale import DEFAULT_DISPLAY_LOCALE
from coc_runner.application.ai_sandbox_local_provider_preset import (
    build_local_provider_request,
    extract_local_provider_json,
    local_provider_request_shape,
    local_provider_response_shape,
    validate_local_provider_preset,
)
from scripts.run_self_orchestrated_local_provider_smoke import OLLAMA_GENERATE_URL


JsonObject = dict[str, Any]

REPORT_JSON_NAME = "ai-sandbox-model-contract-probe.json"
REPORT_MD_NAME = "ai-sandbox-model-contract-probe.md"
DEFAULT_PROVIDER_PRESET = "ollama-generate"
DEFAULT_MODEL_PROFILE = "strict-json"
SUPPORTED_MODEL_PROFILES = (
    "default",
    "strict-json",
    "no-thinking-json",
    "low-temperature-json",
    "compact-schema",
    "repair-friendly-json",
)
PROBE_STAGES = ("scenario", "party", "kp_turn", "pl_turn")
FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)


class ProbeTransport(Protocol):
    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> Any:
        ...


@dataclass(frozen=True)
class ModelContractProbeConfig:
    output_dir: Path
    model_name: str
    provider_preset: str = DEFAULT_PROVIDER_PRESET
    model_profile: str = DEFAULT_MODEL_PROFILE
    base_url: str = OLLAMA_GENERATE_URL
    display_locale: str = DEFAULT_DISPLAY_LOCALE
    timeout_seconds: int = 20
    localhost_only: bool = False
    raw_body_never_persisted_ack: bool = False
    no_db_write: bool = False
    no_review_enqueue: bool = False
    no_canonical_mutation: bool = False
    no_table_loop: bool = False
    no_behavior_memory: bool = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a cheap dev-only AI Sandbox local-model JSON contract probe. "
            "The probe calls only an explicit localhost provider, records only "
            "sanitized pass/fail diagnostics, and never persists raw provider "
            "bodies or raw model text."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--model-name", required=True)
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--model-profile", default=DEFAULT_MODEL_PROFILE)
    parser.add_argument("--base-url", default=OLLAMA_GENERATE_URL)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--timeout-seconds", type=int, default=20)
    parser.add_argument("--localhost-only", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    config = ModelContractProbeConfig(
        output_dir=Path(args.output_dir),
        model_name=str(args.model_name),
        provider_preset=str(args.provider_preset),
        model_profile=str(args.model_profile),
        base_url=str(args.base_url),
        display_locale=str(args.display_locale),
        timeout_seconds=int(args.timeout_seconds),
        localhost_only=bool(args.localhost_only),
        raw_body_never_persisted_ack=bool(args.raw_body_never_persisted_ack),
        no_db_write=bool(args.no_db_write),
        no_review_enqueue=bool(args.no_review_enqueue),
        no_canonical_mutation=bool(args.no_canonical_mutation),
        no_table_loop=bool(args.no_table_loop),
        no_behavior_memory=bool(args.no_behavior_memory),
    )
    payload = run_model_contract_probe(config)
    stream = stdout or sys.stdout
    _write_json_line(stream, payload)
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def run_model_contract_probe(
    config: ModelContractProbeConfig,
    *,
    transport: ProbeTransport | None = None,
) -> JsonObject:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    invalid = validate_probe_config(config)
    if invalid:
        payload = build_probe_skip_payload(config, invalid)
        return write_probe_reports(config.output_dir, payload)

    http_transport = transport or AiSandboxActualHttpTransport()
    stage_results = [
        run_probe_stage(stage, config=config, transport=http_transport)
        for stage in PROBE_STAGES
    ]
    payload = build_probe_payload(config, stage_results)
    return write_probe_reports(config.output_dir, payload)


def validate_probe_config(config: ModelContractProbeConfig) -> str:
    if _path_mentions_production_db(config.output_dir):
        return "output_path_must_not_target_production_db"
    if ".." in config.output_dir.parts:
        return "output_traversal_rejected"
    if not config.model_name.strip():
        return "missing_model_name"
    try:
        validate_local_provider_preset(config.provider_preset)
    except ValueError:
        return "unsupported_provider_preset"
    if config.model_profile not in SUPPORTED_MODEL_PROFILES:
        return "unsupported_model_profile"
    if config.display_locale != DEFAULT_DISPLAY_LOCALE:
        return "unsupported_display_locale"
    if not config.localhost_only:
        return "missing_ack:localhost_only"
    if not is_localhost_url(config.base_url):
        return "non_localhost_provider_forbidden"
    if config.timeout_seconds < 1 or config.timeout_seconds > 120:
        return "timeout_out_of_range"
    required = {
        "raw_body_never_persisted_ack": config.raw_body_never_persisted_ack,
        "no_db_write": config.no_db_write,
        "no_review_enqueue": config.no_review_enqueue,
        "no_canonical_mutation": config.no_canonical_mutation,
        "no_table_loop": config.no_table_loop,
        "no_behavior_memory": config.no_behavior_memory,
    }
    for key, value in required.items():
        if not value:
            return f"missing_ack:{key}"
    return ""


def run_probe_stage(
    stage: str,
    *,
    config: ModelContractProbeConfig,
    transport: ProbeTransport,
) -> JsonObject:
    request_type, actor_id, actor_role = _stage_contract_info(stage)
    request = build_probe_request(
        stage,
        model_name=config.model_name,
        provider_preset=config.provider_preset,
        model_profile=config.model_profile,
    )
    try:
        response = transport.post_json(
            config.base_url,
            request,
            timeout_seconds=config.timeout_seconds,
        )
    except TimeoutError:
        return _stage_result(
            stage,
            passed=False,
            error_code="timeout",
            elapsed_ms=0,
        )
    status_code = int(getattr(response, "status_code", 0) or 0)
    elapsed_ms = int(getattr(response, "elapsed_ms", 0) or 0)
    error_code = str(getattr(response, "error_code", "") or "")
    response_json = getattr(response, "json_body", None)
    if status_code != 200:
        return _stage_result(
            stage,
            passed=False,
            error_code=error_code or "provider_error",
            status_code=status_code,
            elapsed_ms=elapsed_ms,
        )
    if not isinstance(response_json, Mapping):
        return _stage_result(
            stage,
            passed=False,
            error_code=error_code or "invalid_json",
            status_code=status_code,
            elapsed_ms=elapsed_ms,
        )
    result = extract_local_provider_json(
        preset=config.provider_preset,
        response_json=response_json,
        request_type=request_type,
        actor_id=actor_id,
        actor_role=actor_role,
    )
    diagnostics = dict(result.diagnostics or {})
    return _stage_result(
        stage,
        passed=result.ok,
        error_code="" if result.ok else result.error_code,
        status_code=status_code,
        elapsed_ms=elapsed_ms,
        diagnostics=diagnostics,
    )


def build_probe_request(
    stage: str,
    *,
    model_name: str,
    provider_preset: str,
    model_profile: str,
) -> JsonObject:
    request_type, _, _ = _stage_contract_info(stage)
    request = build_local_provider_request(
        preset=provider_preset,
        request_type=request_type,
        request_payload=_request_payload_for_stage(stage),
        provider_model=model_name,
        n_predict=450,
    )
    return apply_model_profile_to_request(
        request,
        model_name=model_name,
        model_profile=model_profile,
    )


def apply_model_profile_to_request(
    request: Mapping[str, Any],
    *,
    model_name: str,
    model_profile: str,
) -> JsonObject:
    prefix = model_profile_prompt(model_name=model_name, model_profile=model_profile)
    updated: JsonObject = dict(request)
    if isinstance(updated.get("prompt"), str):
        updated["prompt"] = f"{prefix}\n\n{updated['prompt']}"
    messages = updated.get("messages")
    if isinstance(messages, Sequence) and not isinstance(messages, (str, bytes, bytearray)):
        next_messages: list[JsonObject] = []
        for index, item in enumerate(messages):
            if not isinstance(item, Mapping):
                continue
            row = dict(item)
            if index == 0 and isinstance(row.get("content"), str):
                row["content"] = f"{row['content']}\n{prefix}"
            next_messages.append(row)
        updated["messages"] = tuple(next_messages)
    if model_profile in {"low-temperature-json", "no-thinking-json", "compact-schema"}:
        options = updated.get("options")
        if isinstance(options, Mapping):
            next_options = dict(options)
            next_options["temperature"] = 0
            updated["options"] = next_options
    return updated


def model_profile_prompt(*, model_name: str, model_profile: str) -> str:
    base = (
        "AI Sandbox local model contract probe. Return only the required JSON "
        "object. No Markdown. No code fence. No explanation. Do not persist or "
        "include raw provider body. Do not mutate DB, review, canonical state, "
        "table-loop, or behavior memory."
    )
    if model_profile == "default":
        return base
    if model_profile == "strict-json":
        return (
            f"{base} Strict JSON profile: use English keys exactly as requested; "
            "all visible values may be zh-CN; omit all prose outside JSON."
        )
    if model_profile == "no-thinking-json":
        return (
            f"{base} Qwen3 no-thinking JSON-only profile: Do not include thinking. "
            "Do not include analysis. Return only the JSON object. No commentary."
        )
    if model_profile == "low-temperature-json":
        return (
            f"{base} Low temperature JSON profile: deterministic short strings, "
            "minimal schema, no creative expansion."
        )
    if model_profile == "compact-schema":
        return (
            f"{base} Gemma compact-schema profile: use the smallest valid object, "
            "short arrays, explicit example object shape, and no prose before or "
            "after JSON."
        )
    if model_profile == "repair-friendly-json":
        return (
            f"{base} Repair-friendly JSON profile: if unsure, fill safe public "
            "placeholder strings instead of omitting required fields."
        )
    raise ValueError("unsupported_model_profile")


def recommended_profile_for_model(model_name: str) -> str:
    lowered = model_name.casefold()
    if "qwen3" in lowered or "qwen3.6" in lowered:
        return "no-thinking-json"
    if "gemma" in lowered:
        return "compact-schema"
    return "strict-json"


def build_probe_payload(
    config: ModelContractProbeConfig,
    stage_results: Sequence[Mapping[str, Any]],
) -> JsonObject:
    by_stage = {str(row.get("stage")): row for row in stage_results}
    passed = all(_bool(row.get("passed")) for row in stage_results)
    failure = next((row for row in stage_results if not _bool(row.get("passed"))), {})
    return {
        "ok": passed,
        "probe_id": "phase59b-model-contract-probe",
        "probe_timestamp_utc": _utc_now_label(),
        "model_name": config.model_name,
        "provider_preset": config.provider_preset,
        "provider_request_shape": local_provider_request_shape(config.provider_preset),
        "provider_response_shape": local_provider_response_shape(config.provider_preset),
        "model_profile": config.model_profile,
        "model_profile_prompt_label": model_profile_prompt(
            model_name=config.model_name,
            model_profile=config.model_profile,
        )[:180],
        "model_contract_probe_passed": passed,
        "scenario_contract_passed": _bool(
            _mapping(by_stage.get("scenario")).get("passed")
        ),
        "party_contract_passed": _bool(_mapping(by_stage.get("party")).get("passed")),
        "kp_turn_contract_passed": _bool(
            _mapping(by_stage.get("kp_turn")).get("passed")
        ),
        "pl_turn_contract_passed": _bool(
            _mapping(by_stage.get("pl_turn")).get("passed")
        ),
        "turn_contract_passed": _bool(_mapping(by_stage.get("kp_turn")).get("passed"))
        and _bool(_mapping(by_stage.get("pl_turn")).get("passed")),
        "failure_stage": _text(failure.get("stage")),
        "failure_error_code": _text(failure.get("error_code")),
        "recommended_profile_adjustment": _recommended_profile_adjustment(
            config.model_name,
            config.model_profile,
            failure,
        ),
        "stage_results": [dict(row) for row in stage_results],
        "provider_called": True,
        "localhost_only": True,
        "raw_provider_body_persisted": False,
        "retry_count": 0,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def build_probe_skip_payload(
    config: ModelContractProbeConfig,
    error: str,
) -> JsonObject:
    return {
        "ok": False,
        "probe_id": "phase59b-model-contract-probe",
        "probe_timestamp_utc": _utc_now_label(),
        "model_name": config.model_name,
        "provider_preset": config.provider_preset,
        "provider_request_shape": "unsupported"
        if error == "unsupported_provider_preset"
        else local_provider_request_shape(_safe_preset(config.provider_preset)),
        "provider_response_shape": "unsupported"
        if error == "unsupported_provider_preset"
        else local_provider_response_shape(_safe_preset(config.provider_preset)),
        "model_profile": config.model_profile,
        "model_contract_probe_passed": False,
        "scenario_contract_passed": False,
        "party_contract_passed": False,
        "kp_turn_contract_passed": False,
        "pl_turn_contract_passed": False,
        "turn_contract_passed": False,
        "failure_stage": "preflight",
        "failure_error_code": error,
        "recommended_profile_adjustment": "fix_preflight_before_model_probe",
        "stage_results": [],
        "provider_called": False,
        "localhost_only": bool(config.localhost_only),
        "raw_provider_body_persisted": False,
        "retry_count": 0,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def write_probe_reports(output_dir: Path, payload: Mapping[str, Any]) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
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
    return report_payload


def _render_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# AI Sandbox Model Contract Probe",
            "",
            "## AI 沙盒本地模型合同探针",
            "",
            f"- model_name: `{payload.get('model_name')}`",
            f"- provider_preset: `{payload.get('provider_preset')}`",
            f"- model_profile: `{payload.get('model_profile')}`",
            f"- model_contract_probe_passed: `{payload.get('model_contract_probe_passed')}`",
            f"- scenario_contract_passed: `{payload.get('scenario_contract_passed')}`",
            f"- party_contract_passed: `{payload.get('party_contract_passed')}`",
            f"- kp_turn_contract_passed: `{payload.get('kp_turn_contract_passed')}`",
            f"- pl_turn_contract_passed: `{payload.get('pl_turn_contract_passed')}`",
            f"- failure_stage: `{payload.get('failure_stage')}`",
            f"- failure_error_code: `{payload.get('failure_error_code')}`",
            f"- recommended_profile_adjustment: `{payload.get('recommended_profile_adjustment')}`",
            "- raw_provider_body_persisted=false",
            "- retry_count=0",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def _request_payload_for_stage(stage: str) -> JsonObject:
    if stage == "scenario":
        return {
            "request_type": "scenario",
            "request_context": {
                "variant": "fog-hotel",
                "seed": "contract-probe",
                "players": 2,
            },
        }
    if stage == "party":
        return {
            "request_type": "party",
            "request_context": {
                "variant": "fog-hotel",
                "seed": "contract-probe",
                "players": 2,
            },
        }
    if stage == "kp_turn":
        return {
            "request_type": "loop_turn",
            "actor_id": "keeper",
            "role": "keeper",
            "round_index": 1,
            "metadata": {"variant": "fog-hotel"},
        }
    if stage == "pl_turn":
        return {
            "request_type": "loop_turn",
            "actor_id": "investigator-1",
            "role": "player",
            "round_index": 1,
            "metadata": {"variant": "fog-hotel"},
        }
    raise ValueError("unsupported_probe_stage")


def _stage_contract_info(stage: str) -> tuple[str, str, str]:
    if stage == "scenario":
        return "scenario", "", ""
    if stage == "party":
        return "party", "", ""
    if stage == "kp_turn":
        return "loop_turn", "keeper", "keeper"
    if stage == "pl_turn":
        return "loop_turn", "investigator-1", "player"
    raise ValueError("unsupported_probe_stage")


def _stage_result(
    stage: str,
    *,
    passed: bool,
    error_code: str,
    status_code: int = 200,
    elapsed_ms: int = 0,
    diagnostics: Mapping[str, Any] | None = None,
) -> JsonObject:
    safe_diagnostics = _safe_diagnostics(diagnostics or {})
    return {
        "stage": stage,
        "passed": bool(passed),
        "error_code": _text(error_code),
        "status_code": int(status_code),
        "elapsed_ms": int(elapsed_ms),
        "missing_fields": list(safe_diagnostics.get("missing_fields", [])),
        "wrong_type_fields": list(safe_diagnostics.get("wrong_type_fields", [])),
        "invalid_enum_fields": list(safe_diagnostics.get("invalid_enum_fields", [])),
        "repair_attempted": _bool(safe_diagnostics.get("repair_attempted")),
        "repair_success": _bool(safe_diagnostics.get("repair_success")),
        "raw_provider_body_persisted": False,
    }


def _safe_diagnostics(diagnostics: Mapping[str, Any]) -> JsonObject:
    allowed = {
        "missing_fields",
        "wrong_type_fields",
        "invalid_enum_fields",
        "repair_attempted",
        "repair_success",
    }
    return {key: diagnostics.get(key) for key in allowed if key in diagnostics}


def _recommended_profile_adjustment(
    model_name: str,
    model_profile: str,
    failure: Mapping[str, Any],
) -> str:
    if not failure:
        return "profile_sufficient_for_5round_gate"
    if model_profile != recommended_profile_for_model(model_name):
        return f"try_{recommended_profile_for_model(model_name)}"
    if _text(failure.get("stage")) == "scenario":
        return "harden_generation_schema_prompt"
    if _text(failure.get("stage")) in {"kp_turn", "pl_turn"}:
        return "harden_turn_schema_prompt"
    return "keep_as_needs_profile_hardening"


def _safe_preset(value: str) -> str:
    try:
        return validate_local_provider_preset(value) or DEFAULT_PROVIDER_PRESET
    except ValueError:
        return DEFAULT_PROVIDER_PRESET


def _path_mentions_production_db(path: Path) -> bool:
    return "data\\coc_runner.db" in str(path).replace("/", "\\").casefold()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().casefold() == "true"


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json_line(stream: TextIO, payload: Mapping[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
    try:
        stream.write(line)
    except UnicodeEncodeError:
        buffer = getattr(stream, "buffer", None)
        if buffer is None:
            stream.write(json.dumps(payload, ensure_ascii=True, sort_keys=True))
            stream.write("\n")
        else:
            buffer.write(line.encode("utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
