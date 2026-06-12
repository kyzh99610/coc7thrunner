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
from scripts.run_ai_sandbox_real_provider_gameplay_depth_eval import (
    ALLOWED_MAX_ROUNDS,
    DEFAULT_PROVIDER_MODEL,
    DEFAULT_PROVIDER_PRESET,
    REPORT_JSON_NAME as GAMEPLAY_EVAL_JSON_NAME,
    REPORT_MD_NAME as GAMEPLAY_EVAL_MD_NAME,
    GameplayDepthConfig,
    VariantRunSpec,
    run_gameplay_depth_eval,
)
from scripts.run_self_orchestrated_local_provider_smoke import OLLAMA_GENERATE_URL


JsonObject = dict[str, Any]
GameplayDepthRunner = Callable[[GameplayDepthConfig], JsonObject]

STATUS_JSON_NAME = "ai-sandbox-real-provider-cyber-cricket-launcher-status.json"
STATUS_MD_NAME = "ai-sandbox-real-provider-cyber-cricket-launcher-status.md"
LAUNCHER_ID = "phase50a-real-provider-cyber-cricket-launcher"
LAUNCHER_MODE = "dev_only_real_provider_cyber_cricket"
DEFAULT_OUTPUT_DIR = Path("build-artifacts/local-model-baseline/phase50a")
DEFAULT_VARIANTS = (
    VariantRunSpec("fog-hotel", "launcher-fog-1"),
    VariantRunSpec("locked-museum", "launcher-vault-1"),
    VariantRunSpec("midnight-train", "launcher-rail-1"),
)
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
class CyberCricketLauncherConfig:
    output_dir: Path = DEFAULT_OUTPUT_DIR
    provider_preset: str = DEFAULT_PROVIDER_PRESET
    preferred_provider_model: str = DEFAULT_PROVIDER_MODEL
    display_locale: str = DEFAULT_DISPLAY_LOCALE
    players: int = 2
    max_rounds: int = 3
    variants: tuple[VariantRunSpec, ...] = DEFAULT_VARIANTS
    player_archetype_hints: tuple[str, ...] = ()
    local_scenario_pack_path: str = ""
    base_url: str = OLLAMA_GENERATE_URL
    localhost_only: bool = False
    operator_authorizes_local_resource_use: bool = False
    raw_body_never_persisted_ack: bool = False
    no_downloads: bool = False
    no_installs_without_allowlist: bool = False
    no_db_write: bool = False
    no_review_enqueue: bool = False
    no_canonical_mutation: bool = False
    no_table_loop: bool = False
    no_behavior_memory: bool = True
    timeout_seconds: int = 20


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the dev-only real-provider AI Sandbox cyber-cricket launcher. "
            "It reuses the gameplay-depth evaluator, calls only an explicit "
            "localhost provider, writes artifacts under build-artifacts, and "
            "does not mutate production state."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--base-url", default=OLLAMA_GENERATE_URL)
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--preferred-provider-model", default=DEFAULT_PROVIDER_MODEL)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--variant", action="append")
    parser.add_argument("--player-archetype", action="append")
    parser.add_argument("--local-scenario-pack")
    parser.add_argument("--timeout-seconds", type=int, default=20)
    parser.add_argument("--localhost-only", action="store_true")
    parser.add_argument("--operator-authorizes-local-resource-use", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--no-downloads", action="store_true")
    parser.add_argument("--no-installs-without-allowlist", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    config = CyberCricketLauncherConfig(
        output_dir=Path(args.output_dir),
        base_url=str(args.base_url),
        provider_preset=str(args.provider_preset),
        preferred_provider_model=str(args.preferred_provider_model),
        display_locale=str(args.display_locale),
        players=int(args.players),
        max_rounds=int(args.max_rounds),
        variants=_parse_variants(args.variant),
        player_archetype_hints=_safe_hint_tuple(args.player_archetype or ()),
        local_scenario_pack_path=str(args.local_scenario_pack or ""),
        timeout_seconds=int(args.timeout_seconds),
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
        no_behavior_memory=True,
    )
    payload = run_launcher(config)
    stream = stdout or sys.stdout
    _write_json_line(stream, payload)
    return 0 if payload.get("launcher_completed") else 2


def main() -> int:
    return run()


def run_launcher(
    config: CyberCricketLauncherConfig,
    *,
    gameplay_depth_runner: GameplayDepthRunner = run_gameplay_depth_eval,
) -> JsonObject:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    invalid = validate_launcher_config(config)
    if invalid is not None:
        status = _build_status(
            config=config,
            gameplay_payload={},
            launcher_completed=False,
            gameplay_eval_completed=False,
            failure_reason=invalid,
        )
        _write_status(config.output_dir, status)
        return status

    try:
        gameplay_payload = gameplay_depth_runner(_to_gameplay_config(config))
    except Exception as exc:  # pragma: no cover - exercised by focused tests
        gameplay_payload = {"ok": False, "error": type(exc).__name__}

    gameplay_eval_completed = bool(gameplay_payload.get("ok"))
    completed_runs = _int(gameplay_payload.get("completed_runs"))
    launcher_completed = (
        gameplay_eval_completed
        and completed_runs == len(config.variants)
        and not _bool(gameplay_payload.get("raw_provider_body_persisted"))
        and not _bool(gameplay_payload.get("production_db_touched"))
        and not _bool(gameplay_payload.get("canonical_state_mutated"))
        and not _bool(gameplay_payload.get("review_enqueued"))
        and not _bool(gameplay_payload.get("table_loop_used"))
        and not _bool(gameplay_payload.get("behavior_memory_updated"))
    )
    status = _build_status(
        config=config,
        gameplay_payload=gameplay_payload,
        launcher_completed=launcher_completed,
        gameplay_eval_completed=gameplay_eval_completed,
        failure_reason=_failure_reason(gameplay_payload, launcher_completed),
    )
    _write_status(config.output_dir, status)
    return status


def validate_launcher_config(config: CyberCricketLauncherConfig) -> str | None:
    if config.provider_preset != DEFAULT_PROVIDER_PRESET:
        return "unsupported_provider_preset"
    if not config.preferred_provider_model.strip():
        return "missing_provider_model"
    if config.display_locale != DEFAULT_DISPLAY_LOCALE:
        return "unsupported_display_locale"
    if config.players < 2 or config.players > 4:
        return "players_must_be_2_to_4"
    if config.max_rounds not in ALLOWED_MAX_ROUNDS:
        return "max_rounds_must_be_3_or_5"
    if len(config.variants) not in {1, 3}:
        return "one_or_three_variants_required"
    if not config.localhost_only:
        return "missing_ack:localhost_only"
    if not is_localhost_url(config.base_url):
        return "non_localhost_provider_forbidden"
    required = {
        "operator_authorizes_local_resource_use": (
            config.operator_authorizes_local_resource_use
        ),
        "raw_body_never_persisted_ack": config.raw_body_never_persisted_ack,
        "no_downloads": config.no_downloads,
        "no_installs_without_allowlist": config.no_installs_without_allowlist,
        "no_db_write": config.no_db_write,
        "no_review_enqueue": config.no_review_enqueue,
        "no_canonical_mutation": config.no_canonical_mutation,
        "no_table_loop": config.no_table_loop,
        "no_behavior_memory": config.no_behavior_memory,
    }
    for key, value in required.items():
        if not value:
            return f"missing_ack:{key}"
    if config.timeout_seconds < 1 or config.timeout_seconds > 120:
        return "timeout_out_of_range"
    return None


def _to_gameplay_config(config: CyberCricketLauncherConfig) -> GameplayDepthConfig:
    return GameplayDepthConfig(
        output_dir=config.output_dir,
        provider_preset=config.provider_preset,
        preferred_provider_model=config.preferred_provider_model,
        display_locale=config.display_locale,
        players=config.players,
        max_rounds=config.max_rounds,
        variants=config.variants,
        player_archetype_hints=config.player_archetype_hints,
        local_scenario_pack_path=config.local_scenario_pack_path,
        base_url=config.base_url,
        localhost_only=config.localhost_only,
        operator_authorizes_local_resource_use=(
            config.operator_authorizes_local_resource_use
        ),
        raw_body_never_persisted_ack=config.raw_body_never_persisted_ack,
        no_downloads=config.no_downloads,
        no_installs_without_allowlist=config.no_installs_without_allowlist,
        no_db_write=config.no_db_write,
        no_review_enqueue=config.no_review_enqueue,
        no_canonical_mutation=config.no_canonical_mutation,
        no_table_loop=config.no_table_loop,
        no_behavior_memory=config.no_behavior_memory,
        timeout_seconds=config.timeout_seconds,
    )


def _build_status(
    *,
    config: CyberCricketLauncherConfig,
    gameplay_payload: Mapping[str, Any],
    launcher_completed: bool,
    gameplay_eval_completed: bool,
    failure_reason: str,
) -> JsonObject:
    variant_results = _list(gameplay_payload.get("variant_results"))
    stop_reason_counts = _stop_reason_counts(variant_results)
    status_json_path = config.output_dir / STATUS_JSON_NAME
    status_md_path = config.output_dir / STATUS_MD_NAME
    gameplay_json = _text(gameplay_payload.get("report_json_path")) or str(
        config.output_dir / GAMEPLAY_EVAL_JSON_NAME
    )
    gameplay_md = _text(gameplay_payload.get("report_md_path")) or str(
        config.output_dir / GAMEPLAY_EVAL_MD_NAME
    )
    status = {
        "launcher_id": LAUNCHER_ID,
        "launcher_mode": LAUNCHER_MODE,
        "launcher_timestamp_utc": _utc_now_label(),
        "provider_preset": config.provider_preset,
        "provider_model": config.preferred_provider_model,
        "display_locale": config.display_locale,
        "players": config.players,
        "max_rounds": config.max_rounds,
        "variant_count": len(config.variants),
        "variants": [
            {"variant": spec.variant, "seed": spec.seed} for spec in config.variants
        ],
        "player_archetype_hints": list(config.player_archetype_hints),
        "local_scenario_pack_requested": bool(config.local_scenario_pack_path),
        "local_scenario_pack_path": config.local_scenario_pack_path,
        "launcher_completed": launcher_completed,
        "gameplay_eval_completed": gameplay_eval_completed,
        "completed_runs": _int(gameplay_payload.get("completed_runs")),
        "success_rate": _float(gameplay_payload.get("success_rate")),
        "overall_depth_label": _text(
            gameplay_payload.get("overall_investigation_depth_label")
        )
        or "not_available",
        "continuity_depth_label": _text(gameplay_payload.get("continuity_depth_label"))
        or "not_available",
        "npc_memory_depth_label": _text(gameplay_payload.get("npc_memory_depth_label"))
        or "not_available",
        "clue_graph_depth_label": _text(gameplay_payload.get("clue_graph_depth_label"))
        or "not_available",
        "stop_reason_counts": stop_reason_counts,
        "repetition_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "repetition_count_total"
            )
        ),
        "ledger_present_count": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "ledger_present_count"
            )
        ),
        "ledger_context_included_count": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "ledger_context_included_count"
            )
        ),
        "open_question_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "open_question_count_total"
            )
        ),
        "clue_thread_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "clue_thread_count_total"
            )
        ),
        "possible_contradiction_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "possible_contradiction_count_total"
            )
        ),
        "npc_memory_present_count": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_memory_present_count"
            )
        ),
        "named_npc_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "named_npc_count_total"
            )
        ),
        "npc_claim_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_claim_count_total"
            )
        ),
        "npc_claim_followup_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_claim_followup_count_total"
            )
        ),
        "npc_claim_possible_contradiction_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_claim_possible_contradiction_count_total"
            )
        ),
        "npc_memory_context_included_count": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_memory_context_included_count"
            )
        ),
        "clue_graph_present_count": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "clue_graph_present_count"
            )
        ),
        "clue_graph_context_included_count": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "clue_graph_context_included_count"
            )
        ),
        "clue_node_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "clue_node_count_total"
            )
        ),
        "clue_edge_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "clue_edge_count_total"
            )
        ),
        "npc_claim_support_edge_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_claim_support_edge_count_total"
            )
        ),
        "npc_claim_challenge_edge_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "npc_claim_challenge_edge_count_total"
            )
        ),
        "open_question_clue_link_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "open_question_clue_link_count_total"
            )
        ),
        "orphan_clue_count_total": _int(
            _mapping(gameplay_payload.get("metrics_summary")).get(
                "orphan_clue_count_total"
            )
        ),
        "raw_provider_body_persisted": _bool(
            gameplay_payload.get("raw_provider_body_persisted")
        ),
        "db_written": False,
        "production_db_touched": _bool(gameplay_payload.get("production_db_touched")),
        "review_enqueued": _bool(gameplay_payload.get("review_enqueued")),
        "canonical_state_mutated": _bool(gameplay_payload.get("canonical_state_mutated")),
        "table_loop_used": _bool(gameplay_payload.get("table_loop_used")),
        "behavior_memory_updated": _bool(
            gameplay_payload.get("behavior_memory_updated")
        ),
        "artifact_paths": {
            "launcher_status_json": str(status_json_path),
            "launcher_status_md": str(status_md_path),
            "gameplay_eval_json": gameplay_json,
            "gameplay_eval_md": gameplay_md,
            "variant_outputs": [
                _text(_mapping(row).get("output_dir"))
                for row in variant_results
                if _text(_mapping(row).get("output_dir"))
            ],
        },
        "recommended_operator_action": (
            "review_success_artifacts_for_demo_handoff"
            if launcher_completed
            else "inspect_launcher_failure_and_gameplay_eval_artifacts"
        ),
    }
    if failure_reason:
        status["failure_reason"] = failure_reason
    return status


def _write_status(output_dir: Path, status: JsonObject) -> None:
    json_path = output_dir / STATUS_JSON_NAME
    md_path = output_dir / STATUS_MD_NAME
    report_payload = dict(status)
    report_payload["artifact_paths"] = dict(_mapping(status.get("artifact_paths")))
    report_payload["artifact_paths"]["launcher_status_json"] = str(json_path)
    report_payload["artifact_paths"]["launcher_status_md"] = str(md_path)
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_markdown(report_payload), encoding="utf-8")
    status.clear()
    status.update(report_payload)


def _render_markdown(status: Mapping[str, Any]) -> str:
    stop_reason_counts = _mapping(status.get("stop_reason_counts"))
    stop_reason_text = ", ".join(
        f"{key}={value}" for key, value in sorted(stop_reason_counts.items())
    ) or "none"
    return "\n".join(
        (
            "# AI Sandbox Real-provider Cyber-cricket Launcher",
            "",
            "## AI 沙盒真实 provider 塞博斗蛐蛐启动器",
            "",
            "- Dev-only",
            "- Localhost only",
            f"- provider_preset: `{status.get('provider_preset')}`",
            f"- provider_model: `{status.get('provider_model')}`",
            f"- display_locale: `{status.get('display_locale')}`",
            f"- {status.get('max_rounds')}-round real-provider runs",
            f"- players: `{status.get('players')}`",
            f"- max_rounds: `{status.get('max_rounds')}`",
            f"- variants: `{_variant_label(status)}`",
            f"- local_scenario_pack_requested: `{status.get('local_scenario_pack_requested')}`",
            f"- local_scenario_pack_path: `{status.get('local_scenario_pack_path', '')}`",
            f"- launcher_completed: `{status.get('launcher_completed')}`",
            f"- gameplay_eval_completed: `{status.get('gameplay_eval_completed')}`",
            f"- completed_runs: `{status.get('completed_runs')}`",
            f"- success_rate: `{status.get('success_rate')}`",
            f"- overall_depth_label: `{status.get('overall_depth_label')}`",
            f"- continuity_depth_label: `{status.get('continuity_depth_label')}`",
            f"- npc_memory_depth_label: `{status.get('npc_memory_depth_label')}`",
            f"- clue_graph_depth_label: `{status.get('clue_graph_depth_label')}`",
            f"- stop_reason_counts: `{stop_reason_text}`",
            f"- repetition_count_total: `{status.get('repetition_count_total')}`",
            f"- ledger_present_count: `{status.get('ledger_present_count')}`",
            f"- ledger_context_included_count: `{status.get('ledger_context_included_count')}`",
            f"- open_question_count_total: `{status.get('open_question_count_total')}`",
            f"- clue_thread_count_total: `{status.get('clue_thread_count_total')}`",
            f"- possible_contradiction_count_total: `{status.get('possible_contradiction_count_total')}`",
            f"- npc_memory_present_count: `{status.get('npc_memory_present_count')}`",
            f"- named_npc_count_total: `{status.get('named_npc_count_total')}`",
            f"- npc_claim_count_total: `{status.get('npc_claim_count_total')}`",
            f"- npc_claim_followup_count_total: `{status.get('npc_claim_followup_count_total')}`",
            f"- npc_claim_possible_contradiction_count_total: `{status.get('npc_claim_possible_contradiction_count_total')}`",
            f"- npc_memory_context_included_count: `{status.get('npc_memory_context_included_count')}`",
            f"- clue_graph_present_count: `{status.get('clue_graph_present_count')}`",
            f"- clue_graph_context_included_count: `{status.get('clue_graph_context_included_count')}`",
            f"- clue_node_count_total: `{status.get('clue_node_count_total')}`",
            f"- clue_edge_count_total: `{status.get('clue_edge_count_total')}`",
            f"- npc_claim_support_edge_count_total: `{status.get('npc_claim_support_edge_count_total')}`",
            f"- npc_claim_challenge_edge_count_total: `{status.get('npc_claim_challenge_edge_count_total')}`",
            f"- open_question_clue_link_count_total: `{status.get('open_question_clue_link_count_total')}`",
            f"- orphan_clue_count_total: `{status.get('orphan_clue_count_total')}`",
            "",
            "## Recommended operator action",
            "",
            f"- Recommended operator action: `{status.get('recommended_operator_action')}`",
            f"- failure_reason: `{status.get('failure_reason', '')}`",
            "",
            "## Safety boundary / 安全边界",
            "",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def _parse_variants(values: Sequence[str] | None) -> tuple[VariantRunSpec, ...]:
    if not values:
        return DEFAULT_VARIANTS
    return tuple(_parse_variant(value) for value in values)


def _parse_variant(value: str) -> VariantRunSpec:
    if ":" not in value:
        raise ValueError("--variant must use variant:seed")
    variant, seed = value.split(":", 1)
    return VariantRunSpec(variant=variant.strip(), seed=seed.strip())


def _safe_hint_tuple(values: Sequence[str]) -> tuple[str, ...]:
    hints = tuple(_safe_hint(value) for value in values)
    return tuple(hint for hint in hints if hint)[:4]


def _safe_hint(value: Any) -> str:
    text = str(value or "").strip().replace("\n", " ").replace("\r", " ")
    allowed = "".join(
        char for char in text if char.isalnum() or char in " _-/·，,()（）:"
    )
    lowered = allowed.casefold()
    if any(marker in lowered for marker in FORBIDDEN_MARKERS):
        return ""
    return allowed[:96]


def _stop_reason_counts(variant_results: Sequence[Any]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for item in variant_results:
        reason = _text(_mapping(item).get("stop_reason")) or "unknown"
        counts[reason] += 1
    return dict(sorted(counts.items()))


def _failure_reason(
    gameplay_payload: Mapping[str, Any],
    launcher_completed: bool,
) -> str:
    if launcher_completed:
        return ""
    return (
        _text(gameplay_payload.get("error"))
        or _text(gameplay_payload.get("failure_reason"))
        or "gameplay_eval_incomplete"
    )


def _variant_label(status: Mapping[str, Any]) -> str:
    variants = [
        f"{_mapping(item).get('variant')}:{_mapping(item).get('seed')}"
        for item in _list(status.get("variants"))
    ]
    return ", ".join(variants)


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
    return int(text) if text else 0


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
    stream.write(json.dumps(payload, ensure_ascii=True, sort_keys=True))
    stream.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
