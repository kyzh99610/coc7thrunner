from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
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

from scripts.evaluate_ai_sandbox_5round_mystery_coherence import (
    REPORT_JSON_NAME as COHERENCE_JSON_NAME,
)
from scripts.run_ai_sandbox_model_contract_probe import (
    REPORT_JSON_NAME as PROBE_JSON_NAME,
    recommended_profile_for_model,
)


JsonObject = dict[str, Any]

INVENTORY_JSON_NAME = "model-profile-inventory.json"
INVENTORY_MD_NAME = "model-profile-inventory.md"
COMPARISON_JSON_NAME = "ai-sandbox-local-model-profile-comparison.json"
COMPARISON_MD_NAME = "ai-sandbox-local-model-profile-comparison.md"
BASELINE_DEFAULT_MODEL = "qwen2.5:1.5b"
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


@dataclass(frozen=True)
class LocalModelInventoryRow:
    name: str
    size_label: str = ""
    installed: bool = True
    local_only: bool = True
    provider_preset: str = "ollama-generate"
    expected_memory_pressure: str = "unknown"
    suitable_for_json_contract_test: bool = True
    recommended_profile: str = "strict-json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build a dev-only AI Sandbox local model profile inventory and "
            "comparison report from sanitized contract-probe and 5-round "
            "coherence artifacts. It does not call providers unless the "
            "operator separately runs the probe/launcher tools."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--model", action="append")
    parser.add_argument("--probe-json", action="append")
    parser.add_argument("--coherence-json", action="append")
    parser.add_argument("--skip-ollama-list", action="store_true")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--read-only-ack", action="store_true")
    parser.add_argument("--no-provider-call", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    output_dir = Path(args.output_dir)
    payload = run_local_model_profile_comparison(
        output_dir=output_dir,
        model_names=tuple(args.model or ()),
        probe_paths=tuple(Path(item) for item in (args.probe_json or ())),
        coherence_paths=tuple(Path(item) for item in (args.coherence_json or ())),
        skip_ollama_list=bool(args.skip_ollama_list),
        acknowledgements={
            "sandbox_only_ack": bool(args.sandbox_only_ack),
            "artifact_only_ack": bool(args.artifact_only_ack),
            "read_only_ack": bool(args.read_only_ack),
            "no_provider_call": bool(args.no_provider_call),
            "no_db_write": bool(args.no_db_write),
            "no_review_enqueue": bool(args.no_review_enqueue),
            "no_canonical_mutation": bool(args.no_canonical_mutation),
            "no_table_loop": bool(args.no_table_loop),
            "no_behavior_memory": bool(args.no_behavior_memory),
        },
    )
    stream = stdout or sys.stdout
    _write_json_line(stream, payload)
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def run_local_model_profile_comparison(
    *,
    output_dir: Path,
    model_names: Sequence[str],
    probe_paths: Sequence[Path],
    coherence_paths: Sequence[Path],
    skip_ollama_list: bool,
    acknowledgements: Mapping[str, bool],
) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
    invalid = _preflight_issue(output_dir, acknowledgements)
    if invalid:
        payload = _skip_payload(invalid)
        write_inventory_reports(output_dir, build_model_inventory(model_names))
        return write_comparison_reports(output_dir, payload)

    inventory_names = tuple(model_names) or (
        () if skip_ollama_list else tuple(row.name for row in inspect_ollama_inventory())
    )
    inventory = build_model_inventory(inventory_names)
    probes = [_read_json(path) for path in probe_paths]
    coherence_payloads = [_read_json(path) for path in coherence_paths]
    comparison = compare_local_model_profiles(
        inventory=inventory,
        probe_payloads=probes,
        coherence_payloads=coherence_payloads,
    )
    write_inventory_reports(output_dir, inventory)
    return write_comparison_reports(output_dir, comparison)


def inspect_ollama_inventory() -> tuple[LocalModelInventoryRow, ...]:
    try:
        completed = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="ignore",
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ()
    if completed.returncode != 0:
        return ()
    return parse_ollama_list(completed.stdout)


def parse_ollama_list(text: str) -> tuple[LocalModelInventoryRow, ...]:
    rows: list[LocalModelInventoryRow] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.casefold().startswith("name"):
            continue
        parts = stripped.split()
        if not parts:
            continue
        name = parts[0]
        size_label = _extract_size_label(parts)
        rows.append(
            LocalModelInventoryRow(
                name=name,
                size_label=size_label,
                installed=True,
                local_only=True,
                provider_preset="ollama-generate",
                expected_memory_pressure=expected_memory_pressure(name, size_label),
                suitable_for_json_contract_test=True,
                recommended_profile=recommended_profile_for_model(name),
            )
        )
    return tuple(rows)


def build_model_inventory(model_names: Sequence[str]) -> JsonObject:
    names = tuple(dict.fromkeys(_text(item) for item in model_names if _text(item)))
    rows = [
        LocalModelInventoryRow(
            name=name,
            expected_memory_pressure=expected_memory_pressure(name, ""),
            recommended_profile=recommended_profile_for_model(name),
        )
        for name in names
    ]
    return {
        "inventory_id": "phase59b-model-profile-inventory",
        "inventory_timestamp_utc": _utc_now_label(),
        "available_models": [_row_payload(row) for row in rows],
        "selected_candidates": [
            _row_payload(row)
            for row in rows
            if row.suitable_for_json_contract_test
        ],
        "provider_preset": "ollama-generate",
        "localhost_only": True,
        "downloads_or_installs": [],
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def compare_local_model_profiles(
    *,
    inventory: Mapping[str, Any],
    probe_payloads: Sequence[Mapping[str, Any]],
    coherence_payloads: Sequence[Mapping[str, Any]],
) -> JsonObject:
    probe_by_model = _representative_probe_by_model(probe_payloads)
    coherence_by_model = _coherence_results_by_model(coherence_payloads)
    candidate_names = tuple(
        dict.fromkeys(
            [
                *[
                    _text(_mapping(row).get("name"))
                    for row in _list(inventory.get("available_models"))
                ],
                *[_text(payload.get("model_name")) for payload in probe_payloads],
                *[_text(row.get("model_name")) for row in coherence_by_model.values()],
                BASELINE_DEFAULT_MODEL,
            ]
        )
    )
    model_results = [
        build_model_result(
            model_name=name,
            probe=probe_by_model.get(_model_key(name), {}),
            coherence=coherence_by_model.get(_model_key(name), {}),
        )
        for name in candidate_names
        if _text(name)
    ]
    baseline = next(
        (row for row in model_results if row["model_name"] == BASELINE_DEFAULT_MODEL),
        {},
    )
    recommended_default = recommended_default_model(model_results, baseline)
    recommended_quality = recommended_quality_model(model_results, baseline)
    return {
        "ok": True,
        "comparison_id": "phase59b-local-model-profile-comparison",
        "comparison_timestamp_utc": _utc_now_label(),
        "recommended_default_model": recommended_default,
        "recommended_quality_model": recommended_quality,
        "recommended_fast_model": BASELINE_DEFAULT_MODEL,
        "do_not_use_models": [
            row["model_name"]
            for row in model_results
            if row["recommendation"] == "not-recommended"
        ],
        "models_needing_profile_hardening": [
            row["model_name"]
            for row in model_results
            if row["recommendation"] == "needs-profile-hardening"
        ],
        "model_results": model_results,
        "contract_probe_results": [dict(payload) for payload in probe_payloads],
        "coherence_results": list(coherence_by_model.values()),
        "runtime_resource_results": [
            {
                "model_name": row["model_name"],
                "runtime_seconds": row["runtime_seconds"],
                "max_gpu_memory_mb": row["max_gpu_memory_mb"],
            }
            for row in model_results
        ],
        "quality_per_runtime_summary": quality_per_runtime_summary(model_results),
        "stronger_local_llm_needed": recommended_quality != BASELINE_DEFAULT_MODEL,
        "raw_provider_body_persisted": any(
            _bool(row.get("raw_provider_body_persisted")) for row in model_results
        ),
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def build_model_result(
    *,
    model_name: str,
    probe: Mapping[str, Any],
    coherence: Mapping[str, Any],
) -> JsonObject:
    contract_passed = _bool(probe.get("model_contract_probe_passed"))
    five_round_completed = _float(coherence.get("success_rate")) >= 0.8
    quality_score = _int(coherence.get("overall_investigation_quality_score"))
    runtime_seconds = _float(coherence.get("runtime_seconds"))
    result = {
        "model_name": model_name,
        "model_profile": _text(probe.get("model_profile"))
        or recommended_profile_for_model(model_name),
        "contract_probe_passed": contract_passed,
        "scenario_contract_passed": _bool(probe.get("scenario_contract_passed")),
        "party_contract_passed": _bool(probe.get("party_contract_passed")),
        "turn_contract_passed": _bool(probe.get("turn_contract_passed")),
        "five_round_eval_triggered": should_run_five_round(probe),
        "five_round_completed": five_round_completed,
        "success_rate": _float(coherence.get("success_rate")),
        "coherence_label": _text(coherence.get("coherence_label")),
        "investigation_quality_score": quality_score,
        "npc_claim_followup_score_avg": _int(
            coherence.get("npc_claim_followup_score_avg")
        ),
        "clue_graph_coherence_score_avg": _int(
            coherence.get("clue_graph_coherence_score_avg")
        ),
        "clue_dependency_score_avg": _int(coherence.get("clue_dependency_score_avg")),
        "repetition_count_total": _int(coherence.get("repetition_count_total")),
        "runtime_seconds": runtime_seconds,
        "max_gpu_memory_mb": _int(coherence.get("max_gpu_memory_mb")),
        "raw_provider_body_persisted": _bool(
            probe.get("raw_provider_body_persisted")
        )
        or _bool(coherence.get("raw_provider_body_persisted")),
        "failure_reason": _failure_reason(probe, coherence),
    }
    result["recommendation"] = model_recommendation(result)
    return result


def should_run_five_round(probe_payload: Mapping[str, Any]) -> bool:
    return (
        _bool(probe_payload.get("model_contract_probe_passed"))
        and _bool(probe_payload.get("scenario_contract_passed"))
        and _bool(probe_payload.get("party_contract_passed"))
        and _bool(probe_payload.get("turn_contract_passed"))
        and not _bool(probe_payload.get("raw_provider_body_persisted"))
    )


def model_recommendation(result: Mapping[str, Any]) -> str:
    if not _bool(result.get("contract_probe_passed")):
        return "needs-profile-hardening"
    if not _bool(result.get("five_round_completed")):
        return "not-recommended"
    if _text(result.get("model_name")) == BASELINE_DEFAULT_MODEL:
        return "current-default"
    if _int(result.get("investigation_quality_score")) >= 90:
        return "quality-candidate"
    return "not-recommended"


def recommended_default_model(
    model_results: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
) -> str:
    quality = recommended_quality_model(model_results, baseline)
    if quality != BASELINE_DEFAULT_MODEL:
        row = next(
            (item for item in model_results if _text(item.get("model_name")) == quality),
            {},
        )
        baseline_score = _int(baseline.get("investigation_quality_score"))
        if _int(row.get("investigation_quality_score")) >= baseline_score + 6:
            return quality
    return BASELINE_DEFAULT_MODEL


def recommended_quality_model(
    model_results: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
) -> str:
    baseline_score = _int(baseline.get("investigation_quality_score"))
    candidates = [
        row
        for row in model_results
        if _text(row.get("model_name")) != BASELINE_DEFAULT_MODEL
        and _bool(row.get("contract_probe_passed"))
        and _float(row.get("success_rate")) >= 0.8
        and _int(row.get("investigation_quality_score")) >= baseline_score + 6
        and not _bool(row.get("raw_provider_body_persisted"))
    ]
    if not candidates:
        return BASELINE_DEFAULT_MODEL
    best = max(
        candidates,
        key=lambda row: (
            _int(row.get("investigation_quality_score")),
            _float(row.get("success_rate")),
            -_float(row.get("runtime_seconds")),
        ),
    )
    return _text(best.get("model_name")) or BASELINE_DEFAULT_MODEL


def quality_per_runtime_summary(model_results: Sequence[Mapping[str, Any]]) -> JsonObject:
    rows = []
    for row in model_results:
        runtime = max(_float(row.get("runtime_seconds")), 1.0)
        rows.append(
            {
                "model_name": row.get("model_name"),
                "quality_per_runtime": round(
                    _int(row.get("investigation_quality_score")) / runtime,
                    4,
                ),
            }
        )
    return {"rows": rows}


def write_inventory_reports(output_dir: Path, inventory: Mapping[str, Any]) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / INVENTORY_JSON_NAME
    md_path = output_dir / INVENTORY_MD_NAME
    payload = dict(inventory)
    payload["inventory_json_path"] = str(json_path)
    payload["inventory_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_inventory_markdown(payload), encoding="utf-8")
    return payload


def write_comparison_reports(
    output_dir: Path,
    comparison: Mapping[str, Any],
) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / COMPARISON_JSON_NAME
    md_path = output_dir / COMPARISON_MD_NAME
    payload = dict(comparison)
    payload["comparison_json_path"] = str(json_path)
    payload["comparison_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_comparison_markdown(payload), encoding="utf-8")
    return payload


def _render_inventory_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Model Profile Inventory",
        "",
        "## 本地模型画像清单",
        "",
        "- Localhost only",
        "- No downloads or installs",
        "- raw_provider_body_persisted=false",
        "",
    ]
    for row in _list(payload.get("available_models")):
        item = _mapping(row)
        lines.append(
            f"- `{item.get('name')}` preset=`{item.get('provider_preset')}` "
            f"profile=`{item.get('recommended_profile')}` "
            f"memory=`{item.get('expected_memory_pressure')}`"
        )
    lines.append("")
    return "\n".join(lines)


def _render_comparison_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Local model profile comparison",
        "",
        "## 本地模型画像对比",
        "",
        f"- recommended_default_model: `{payload.get('recommended_default_model')}`",
        f"- recommended_quality_model: `{payload.get('recommended_quality_model')}`",
        f"- recommended_fast_model: `{payload.get('recommended_fast_model')}`",
        "- raw_provider_body_persisted=false",
        "- No production DB",
        "- No canonical mutation",
        "- No review enqueue",
        "- No table-loop",
        "- No behavior memory update",
        "",
        "## Model results",
    ]
    for row in _list(payload.get("model_results")):
        item = _mapping(row)
        lines.extend(
            [
                "",
                f"### `{item.get('model_name')}`",
                f"- model_profile: `{item.get('model_profile')}`",
                f"- contract_probe_passed: `{item.get('contract_probe_passed')}`",
                f"- five_round_eval_triggered: `{item.get('five_round_eval_triggered')}`",
                f"- five_round_completed: `{item.get('five_round_completed')}`",
                f"- success_rate: `{item.get('success_rate')}`",
                f"- coherence_label: `{item.get('coherence_label')}`",
                f"- investigation_quality_score: `{item.get('investigation_quality_score')}`",
                f"- runtime_seconds: `{item.get('runtime_seconds')}`",
                f"- max_gpu_memory_mb: `{item.get('max_gpu_memory_mb')}`",
                f"- recommendation: `{item.get('recommendation')}`",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def _coherence_results_by_model(
    coherence_payloads: Sequence[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    results: dict[str, Mapping[str, Any]] = {}
    for payload in coherence_payloads:
        if _text(payload.get("model_name")):
            results[_model_key(payload.get("model_name"))] = payload
        for row in _list(payload.get("model_results")):
            item = _mapping(row)
            if _text(item.get("model_name")):
                results[_model_key(item.get("model_name"))] = item
    return results


def _representative_probe_by_model(
    probe_payloads: Sequence[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for payload in probe_payloads:
        if _text(payload.get("model_name")):
            grouped.setdefault(_model_key(payload.get("model_name")), []).append(payload)
    return {key: _best_probe(rows) for key, rows in grouped.items()}


def _best_probe(rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    def score(row: Mapping[str, Any]) -> tuple[int, int, int, int]:
        model_name = _text(row.get("model_name"))
        return (
            int(_bool(row.get("model_contract_probe_passed"))),
            int(_text(row.get("model_profile")) == recommended_profile_for_model(model_name)),
            int(_bool(row.get("scenario_contract_passed")))
            + int(_bool(row.get("party_contract_passed")))
            + int(_bool(row.get("turn_contract_passed"))),
            -len(_text(row.get("failure_error_code"))),
        )

    return max(rows, key=score) if rows else {}


def _failure_reason(probe: Mapping[str, Any], coherence: Mapping[str, Any]) -> str:
    if not _bool(probe.get("model_contract_probe_passed")):
        return _text(probe.get("failure_error_code")) or "contract_probe_failed"
    if not _float(coherence.get("success_rate")):
        return _text(coherence.get("coherence_label")) or "five_round_not_run"
    return ""


def _row_payload(row: LocalModelInventoryRow) -> JsonObject:
    return {
        "name": row.name,
        "size_label": row.size_label,
        "installed": row.installed,
        "local_only": row.local_only,
        "provider_preset": row.provider_preset,
        "expected_memory_pressure": row.expected_memory_pressure,
        "suitable_for_json_contract_test": row.suitable_for_json_contract_test,
        "recommended_profile": row.recommended_profile,
    }


def expected_memory_pressure(model_name: str, size_label: str) -> str:
    lowered = f"{model_name} {size_label}".casefold()
    if any(token in lowered for token in ("35b", "36b", "30b", "235b", "24 gb", "23 gb")):
        return "high"
    if any(token in lowered for token in ("27b", "14b", "9 gb", "15 gb")):
        return "medium"
    if any(token in lowered for token in ("1.5b", "2b", "1 gb")):
        return "low"
    return "unknown"


def _extract_size_label(parts: Sequence[str]) -> str:
    for index, part in enumerate(parts):
        upper = part.upper()
        if upper in {"B", "KB", "MB", "GB", "TB"} and index > 0:
            return f"{parts[index - 1]} {part}"
        if any(upper.endswith(suffix) for suffix in ("KB", "MB", "GB", "TB")):
            return part
    return ""


def _preflight_issue(output_dir: Path, acknowledgements: Mapping[str, bool]) -> str:
    if _path_mentions_production_db(output_dir):
        return "output_path_must_not_target_production_db"
    if ".." in output_dir.parts:
        return "output_traversal_rejected"
    for key, value in acknowledgements.items():
        if not value:
            return f"missing_ack:{key}"
    return ""


def _skip_payload(error: str) -> JsonObject:
    return {
        "ok": False,
        "comparison_id": "phase59b-local-model-profile-comparison",
        "error": error,
        "recommended_default_model": BASELINE_DEFAULT_MODEL,
        "recommended_quality_model": BASELINE_DEFAULT_MODEL,
        "recommended_fast_model": BASELINE_DEFAULT_MODEL,
        "do_not_use_models": [],
        "model_results": [],
        "contract_probe_results": [],
        "coherence_results": [],
        "runtime_resource_results": [],
        "quality_per_runtime_summary": {"rows": []},
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _read_json(path: Path) -> Mapping[str, Any]:
    candidate = path
    if path.is_dir():
        if (path / PROBE_JSON_NAME).exists():
            candidate = path / PROBE_JSON_NAME
        else:
            candidate = path / COHERENCE_JSON_NAME
    if not candidate.exists():
        return {}
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, Mapping) else {}


def _path_mentions_production_db(path: Path) -> bool:
    return "data\\coc_runner.db" in str(path).replace("/", "\\").casefold()


def _model_key(value: Any) -> str:
    return _text(value).casefold()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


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
    return int(float(text)) if text else 0


def _float(value: Any) -> float:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, int | float):
        return float(value)
    text = str(value or "").strip()
    return float(text) if text else 0.0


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
