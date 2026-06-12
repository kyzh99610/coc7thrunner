from __future__ import annotations

import argparse
import json
import sys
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
from coc_runner.application.ai_sandbox_provider_generation_service import (
    SUPPORTED_GENERATED_VARIANTS,
    is_safe_generated_seed,
)
from scripts.run_generated_provider_full_auto_real_provider_manual_smoke import (
    ACK_FLAGS,
    run_manual_smoke,
)
from scripts.run_self_orchestrated_local_provider_smoke import OLLAMA_GENERATE_URL


JsonObject = dict[str, Any]
ManualSmokeRunner = Callable[..., JsonObject]

REPORT_JSON_NAME = "ai-sandbox-real-provider-gameplay-depth-eval.json"
REPORT_MD_NAME = "ai-sandbox-real-provider-gameplay-depth-eval.md"
DEFAULT_PROVIDER_PRESET = "ollama-generate"
DEFAULT_PROVIDER_MODEL = "qwen2.5:1.5b"
ALLOWED_MAX_ROUNDS = (3, 5)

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
class VariantRunSpec:
    variant: str
    seed: str


@dataclass(frozen=True)
class GameplayDepthConfig:
    output_dir: Path
    provider_preset: str
    preferred_provider_model: str
    display_locale: str
    players: int
    max_rounds: int
    variants: tuple[VariantRunSpec, ...]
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
    timeout_seconds: int = 20
    player_archetype_hints: tuple[str, ...] = ()
    local_scenario_pack_path: str = ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run real localhost provider 3/5-round gameplay-depth evaluation for "
            "AI Sandbox cyber-cricket variants. It writes dev-only artifacts, "
            "never persists raw provider bodies, and does not touch production "
            "DB, review, canonical state, behavior memory, or table-loop."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--preferred-provider-model", default=DEFAULT_PROVIDER_MODEL)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--variant", action="append", required=True)
    parser.add_argument("--player-archetype", action="append")
    parser.add_argument("--local-scenario-pack")
    parser.add_argument("--base-url", default=OLLAMA_GENERATE_URL)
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
    config = GameplayDepthConfig(
        output_dir=Path(args.output_dir),
        provider_preset=str(args.provider_preset),
        preferred_provider_model=str(args.preferred_provider_model),
        display_locale=str(args.display_locale),
        players=int(args.players),
        max_rounds=int(args.max_rounds),
        variants=tuple(parse_variant_spec(item) for item in args.variant),
        player_archetype_hints=_safe_hint_tuple(args.player_archetype or ()),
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
        no_behavior_memory=True,
        timeout_seconds=int(args.timeout_seconds),
        local_scenario_pack_path=str(args.local_scenario_pack or ""),
    )
    payload = run_gameplay_depth_eval(config)
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def run_gameplay_depth_eval(
    config: GameplayDepthConfig,
    *,
    manual_smoke_runner: ManualSmokeRunner = run_manual_smoke,
) -> JsonObject:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    invalid = validate_config(config)
    if invalid is not None:
        payload = _base_payload(config, error=invalid)
        _write_reports(config.output_dir, payload)
        return payload

    variant_results: list[JsonObject] = []
    for spec in config.variants:
        run_dir = config.output_dir / spec.variant
        smoke_payload = manual_smoke_runner(
            base_url=config.base_url,
            output_dir=run_dir,
            players=config.players,
            max_rounds=config.max_rounds,
            timeout_seconds=config.timeout_seconds,
            skip_screenshot=True,
            test_http_server=False,
            provider_preset=config.provider_preset,
            provider_model=config.preferred_provider_model,
            provider_model_source="manual_arg",
            variant=spec.variant,
            seed=spec.seed,
            local_scenario_pack_path=config.local_scenario_pack_path or None,
            display_locale=config.display_locale,
            player_archetype_hints=config.player_archetype_hints,
            acknowledgements={key: True for key in ACK_FLAGS},
        )
        variant_results.append(
            evaluate_variant_run(
                variant=spec.variant,
                seed=spec.seed,
                output_dir=run_dir,
                payload=smoke_payload,
            )
        )

    payload = build_eval_summary(config=config, variant_results=variant_results)
    _write_reports(config.output_dir, payload)
    return payload


def parse_variant_spec(value: str) -> VariantRunSpec:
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


def validate_config(config: GameplayDepthConfig) -> str | None:
    if config.provider_preset != DEFAULT_PROVIDER_PRESET:
        return "unsupported_provider_preset"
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
    for spec in config.variants:
        if spec.variant not in SUPPORTED_GENERATED_VARIANTS:
            return "unsupported_variant"
        if not is_safe_generated_seed(spec.seed):
            return "unsafe_seed"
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


def evaluate_variant_run(
    *,
    variant: str,
    seed: str,
    output_dir: Path,
    payload: Mapping[str, Any],
) -> JsonObject:
    run_json_path = _text(payload.get("run_json_path"))
    run_payload = _read_json(run_json_path)
    telemetry = _mapping(run_payload.get("cyber_cricket_telemetry"))
    action_semantics = _mapping(run_payload.get("action_semantics_summary"))
    battle_log = _mapping(run_payload.get("battle_log_summary"))
    rule_cue_summary = _mapping(run_payload.get("rule_cue_summary"))
    clue_progression = _mapping(rule_cue_summary.get("clue_progression"))
    continuity_ledger = _mapping(run_payload.get("investigation_continuity_ledger"))
    ledger_counts = _mapping(run_payload.get("ledger_item_counts"))
    ledger_updates = _list(run_payload.get("ledger_updates_by_round"))
    npc_claim_memory = _mapping(run_payload.get("npc_claim_memory"))
    clue_graph = _mapping(run_payload.get("clue_graph_consistency"))
    timeline = _list(run_payload.get("timeline"))
    round_battle_logs = _list(run_payload.get("round_battle_logs"))
    highlights = _list(run_payload.get("operator_replay_highlights"))
    handoff_notes = _list(run_payload.get("operator_handoff_notes"))
    attention_items = _list(run_payload.get("operator_attention_items"))

    unique_action_intents = _unique_nonempty(
        [
            *_mapping(action_semantics.get("action_intent_distribution")).keys(),
            *[
                _text(_mapping(event).get("action_intent"))
                for event in timeline
            ],
        ]
    )
    unique_scene_tags = _unique_nonempty(
        [
            *_mapping(action_semantics.get("scene_progression_distribution")).keys(),
            *[
                _text(_mapping(event).get("scene_progression_tag"))
                for event in timeline
            ],
        ]
    )
    clue_progression_count = _clue_progression_count(
        telemetry=telemetry,
        clue_progression=clue_progression,
        scene_tags=unique_scene_tags,
    )
    completed = _bool(payload.get("max_rounds_reached")) or _text(
        payload.get("stop_reason")
    ) == "max_rounds_reached"
    variant_match = qualitative_variant_match(variant, run_payload)
    metrics = {
        "completed": completed,
        "rounds_completed": _int(telemetry.get("round_count")) or len(round_battle_logs),
        "clue_progression_count": clue_progression_count,
        "unique_action_intents_count": len(unique_action_intents),
        "unique_scene_progression_tags_count": len(unique_scene_tags),
        "operator_highlights_count": len(highlights),
        "handoff_notes_count": len(handoff_notes),
        "attention_items_count": len(attention_items),
        "battle_log_summary_present": _bool(
            battle_log.get("battle_log_summary_present")
        )
        or _bool(telemetry.get("battle_log_summary_present")),
        "round_next_hook_present_count": sum(
            1 for item in round_battle_logs if _text(_mapping(item).get("round_next_hook"))
        ),
        "action_coherence_score": _int(action_semantics.get("action_coherence_score")),
        "action_diversity_score": _int(action_semantics.get("action_diversity_score")),
        "repetition_count": _int(action_semantics.get("action_repetition_count")),
        "variant_profile_match": variant_match,
        "ledger_present": bool(continuity_ledger),
        "ledger_context_included": _bool(run_payload.get("ledger_context_included")),
        "open_question_count": _int(run_payload.get("open_question_count"))
        or _int(ledger_counts.get("open_question")),
        "clue_thread_count": _int(run_payload.get("clue_thread_count"))
        or _int(ledger_counts.get("clue_thread")),
        "possible_contradiction_count": _int(
            run_payload.get("possible_contradiction_count")
        )
        or _int(ledger_counts.get("possible_contradiction")),
        "ledger_update_round_count": len(ledger_updates),
        "npc_memory_present": bool(npc_claim_memory),
        "npc_memory_context_included": _bool(
            run_payload.get("npc_claim_context_included")
        )
        or _bool(npc_claim_memory.get("npc_claim_context_included")),
        "named_npc_count": _int(run_payload.get("named_npc_count"))
        or _int(npc_claim_memory.get("named_npc_count")),
        "npc_claim_count_total": _int(run_payload.get("npc_claim_count_total"))
        or _int(npc_claim_memory.get("npc_claim_count_total")),
        "npc_claim_followup_count": _int(run_payload.get("npc_claim_followup_count"))
        or _int(npc_claim_memory.get("npc_claim_followup_count")),
        "npc_claim_possible_contradiction_count": _int(
            run_payload.get("npc_claim_possible_contradiction_count")
        )
        or _int(npc_claim_memory.get("npc_claim_possible_contradiction_count")),
        "clue_graph_present": bool(clue_graph),
        "clue_graph_context_included": _bool(
            run_payload.get("clue_graph_context_included")
        )
        or _bool(clue_graph.get("clue_graph_context_included")),
        "clue_node_count": _int(run_payload.get("clue_node_count"))
        or _int(clue_graph.get("clue_node_count")),
        "clue_edge_count": _int(run_payload.get("clue_edge_count"))
        or _int(clue_graph.get("clue_edge_count")),
        "npc_claim_support_edge_count": _int(
            run_payload.get("npc_claim_support_edge_count")
        )
        or _int(clue_graph.get("npc_claim_support_edge_count")),
        "npc_claim_challenge_edge_count": _int(
            run_payload.get("npc_claim_challenge_edge_count")
        )
        or _int(clue_graph.get("npc_claim_challenge_edge_count")),
        "open_question_clue_link_count": _int(
            run_payload.get("open_question_clue_link_count")
        )
        or _int(clue_graph.get("open_question_clue_link_count")),
        "orphan_clue_count": _int(run_payload.get("orphan_clue_count"))
        or _int(clue_graph.get("orphan_clue_count")),
    }
    depth_label = investigation_depth_label(metrics)
    return {
        "variant": variant,
        "seed": seed,
        "output_dir": str(output_dir),
        "smoke_status": _text(payload.get("real_provider_smoke_status"))
        or _text(payload.get("smoke_status")),
        "stop_reason": _text(payload.get("stop_reason")),
        "provider_called": _bool(payload.get("provider_called")),
        "provider_preset": _text(payload.get("provider_preset")),
        "provider_model": _text(payload.get("provider_model")),
        "scenario_generated": _bool(payload.get("scenario_generated")),
        "party_generated": _bool(payload.get("party_generated")),
        "loop_ran": _bool(payload.get("run_completed")) or _bool(run_payload.get("loop_ran")),
        "max_rounds_reached": completed,
        "retry_count": _int(payload.get("retry_count")),
        "raw_provider_body_persisted": _bool(
            payload.get("raw_provider_body_persisted")
        ),
        "contract_error_code": _text(payload.get("contract_error_code"))
        or _text(payload.get("turn_contract_error_code")),
        "artifact_paths": {
            "run_json": run_json_path,
            "report_html": _text(payload.get("report_html_path")),
            "replay_html": _text(payload.get("replay_html_path")),
            "preview_md": _text(payload.get("preview_md_path")),
        },
        **metrics,
        "investigation_depth_label": depth_label,
    }


def investigation_depth_label(metrics: Mapping[str, Any]) -> str:
    if not _bool(metrics.get("completed")):
        return "needs-depth-hardening"
    if _int(metrics.get("repetition_count")) >= 4:
        return "needs-depth-hardening"
    clue_count = _int(metrics.get("clue_progression_count"))
    action_count = _int(metrics.get("unique_action_intents_count"))
    scene_count = _int(metrics.get("unique_scene_progression_tags_count"))
    has_readability = (
        _bool(metrics.get("battle_log_summary_present"))
        and _int(metrics.get("operator_highlights_count")) >= 2
        and _int(metrics.get("round_next_hook_present_count")) >= 1
    )
    if (
        clue_count >= 2
        and action_count >= 2
        and scene_count >= 2
        and has_readability
        and _bool(metrics.get("variant_profile_match"))
    ):
        return "good-demo-investigation"
    if (
        clue_count >= 1
        and action_count >= 2
        and scene_count >= 2
        and has_readability
        and _bool(metrics.get("variant_profile_match"))
        and _bool(metrics.get("ledger_present"))
        and _bool(metrics.get("ledger_context_included"))
        and _int(metrics.get("clue_thread_count")) >= 1
        and _int(metrics.get("open_question_count")) >= 1
        and _int(metrics.get("ledger_update_round_count")) >= 2
    ):
        return "good-demo-investigation"
    if clue_count >= 1 and action_count >= 1 and has_readability:
        return "basic-investigation"
    return "shallow-json-compliant"


def qualitative_variant_match(variant: str, run_payload: Mapping[str, Any]) -> bool:
    text = json.dumps(run_payload, ensure_ascii=False, sort_keys=True).casefold()
    if variant == "fog-hotel":
        return any(token in text for token in ("npc", "testimony", "witness", "social"))
    if variant == "locked-museum":
        return any(token in text for token in ("archive", "object", "evidence", "exhibit"))
    if variant == "midnight-train":
        return any(token in text for token in ("movement", "danger", "urgency", "passenger", "carriage"))
    return False


def build_eval_summary(
    *,
    config: GameplayDepthConfig,
    variant_results: Sequence[Mapping[str, Any]],
) -> JsonObject:
    completed_runs = sum(1 for item in variant_results if _bool(item.get("max_rounds_reached")))
    success_rate = completed_runs / len(variant_results) if variant_results else 0.0
    metrics_summary = {
        "rounds_completed_total": sum(_int(item.get("rounds_completed")) for item in variant_results),
        "clue_progression_count": sum(_int(item.get("clue_progression_count")) for item in variant_results),
        "unique_action_intents_count": len(
            {
                str(item.get("variant")) + ":" + str(item.get("unique_action_intents_count"))
                for item in variant_results
            }
        ),
        "unique_scene_progression_tags_count": sum(
            _int(item.get("unique_scene_progression_tags_count"))
            for item in variant_results
        ),
        "operator_highlights_count": sum(
            _int(item.get("operator_highlights_count")) for item in variant_results
        ),
        "handoff_notes_count": sum(
            _int(item.get("handoff_notes_count")) for item in variant_results
        ),
        "attention_items_count": sum(
            _int(item.get("attention_items_count")) for item in variant_results
        ),
        "battle_log_summary_present_count": sum(
            1 for item in variant_results if _bool(item.get("battle_log_summary_present"))
        ),
        "round_next_hook_present_count": sum(
            _int(item.get("round_next_hook_present_count"))
            for item in variant_results
        ),
        "action_coherence_score_avg": _average(
            _int(item.get("action_coherence_score")) for item in variant_results
        ),
        "action_diversity_score_avg": _average(
            _int(item.get("action_diversity_score")) for item in variant_results
        ),
        "repetition_count_total": sum(
            _int(item.get("repetition_count")) for item in variant_results
        ),
        "ledger_present_count": sum(
            1 for item in variant_results if _bool(item.get("ledger_present"))
        ),
        "ledger_context_included_count": sum(
            1
            for item in variant_results
            if _bool(item.get("ledger_context_included"))
        ),
        "open_question_count_total": sum(
            _int(item.get("open_question_count")) for item in variant_results
        ),
        "clue_thread_count_total": sum(
            _int(item.get("clue_thread_count")) for item in variant_results
        ),
        "possible_contradiction_count_total": sum(
            _int(item.get("possible_contradiction_count"))
            for item in variant_results
        ),
        "npc_memory_present_count": sum(
            1 for item in variant_results if _bool(item.get("npc_memory_present"))
        ),
        "named_npc_count_total": sum(
            _int(item.get("named_npc_count")) for item in variant_results
        ),
        "npc_claim_count_total": sum(
            _int(item.get("npc_claim_count_total")) for item in variant_results
        ),
        "npc_claim_followup_count_total": sum(
            _int(item.get("npc_claim_followup_count")) for item in variant_results
        ),
        "npc_claim_possible_contradiction_count_total": sum(
            _int(item.get("npc_claim_possible_contradiction_count"))
            for item in variant_results
        ),
        "npc_memory_context_included_count": sum(
            1
            for item in variant_results
            if _bool(item.get("npc_memory_context_included"))
        ),
        "clue_graph_present_count": sum(
            1 for item in variant_results if _bool(item.get("clue_graph_present"))
        ),
        "clue_graph_context_included_count": sum(
            1
            for item in variant_results
            if _bool(item.get("clue_graph_context_included"))
        ),
        "clue_node_count_total": sum(
            _int(item.get("clue_node_count")) for item in variant_results
        ),
        "clue_edge_count_total": sum(
            _int(item.get("clue_edge_count")) for item in variant_results
        ),
        "npc_claim_support_edge_count_total": sum(
            _int(item.get("npc_claim_support_edge_count")) for item in variant_results
        ),
        "npc_claim_challenge_edge_count_total": sum(
            _int(item.get("npc_claim_challenge_edge_count")) for item in variant_results
        ),
        "open_question_clue_link_count_total": sum(
            _int(item.get("open_question_clue_link_count")) for item in variant_results
        ),
        "orphan_clue_count_total": sum(
            _int(item.get("orphan_clue_count")) for item in variant_results
        ),
        "variant_profile_match_count": sum(
            1 for item in variant_results if _bool(item.get("variant_profile_match"))
        ),
    }
    overall_label = overall_depth_label(
        [str(item.get("investigation_depth_label")) for item in variant_results]
    )
    return {
        "ok": True,
        "eval_id": "phase49c-real-provider-gameplay-depth-eval",
        "eval_timestamp_utc": _utc_now_label(),
        "provider_preset": config.provider_preset,
        "provider_model": config.preferred_provider_model,
        "player_archetype_hints": list(config.player_archetype_hints),
        "run_count": len(variant_results),
        "max_rounds": config.max_rounds,
        "completed_runs": completed_runs,
        "success_rate": success_rate,
        "overall_investigation_depth_label": overall_label,
        "continuity_depth_label": continuity_depth_label(
            metrics_summary,
            overall_label,
        ),
        "npc_memory_depth_label": npc_memory_depth_label(metrics_summary, overall_label),
        "clue_graph_depth_label": clue_graph_depth_label(
            metrics_summary,
            overall_label,
        ),
        "variant_results": [dict(item) for item in variant_results],
        "metrics_summary": metrics_summary,
        "recommended_next_phase": recommended_next_phase(overall_label),
        "raw_provider_body_persisted": any(
            _bool(item.get("raw_provider_body_persisted")) for item in variant_results
        ),
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def overall_depth_label(labels: Sequence[str]) -> str:
    if not labels or "needs-depth-hardening" in labels:
        return "needs-depth-hardening"
    if "shallow-json-compliant" in labels:
        return "shallow-json-compliant"
    if all(label == "good-demo-investigation" for label in labels):
        return "good-demo-investigation"
    return "basic-investigation"


def continuity_depth_label(
    metrics_summary: Mapping[str, Any],
    overall_label: str,
) -> str:
    if _int(metrics_summary.get("ledger_present_count")) <= 0:
        return "no-ledger"
    if (
        _int(metrics_summary.get("ledger_context_included_count")) >= 3
        and _int(metrics_summary.get("clue_thread_count_total")) >= 3
        and _int(metrics_summary.get("open_question_count_total")) >= 3
    ):
        return "continuity-supported"
    if overall_label == "needs-depth-hardening":
        return "continuity-needs-hardening"
    return "continuity-basic"


def npc_memory_depth_label(
    metrics_summary: Mapping[str, Any],
    overall_label: str,
) -> str:
    if _int(metrics_summary.get("npc_memory_present_count")) <= 0:
        return "npc-memory-thin"
    if (
        _int(metrics_summary.get("npc_memory_present_count")) >= 3
        and _int(metrics_summary.get("npc_memory_context_included_count")) >= 3
        and _int(metrics_summary.get("named_npc_count_total")) >= 3
        and _int(metrics_summary.get("npc_claim_count_total")) >= 3
        and _int(metrics_summary.get("npc_claim_followup_count_total")) >= 2
    ):
        return "npc-memory-good-demo"
    if overall_label == "needs-depth-hardening":
        return "npc-memory-needs-hardening"
    if _int(metrics_summary.get("npc_claim_count_total")) >= 1:
        return "npc-memory-basic"
    return "npc-memory-thin"


def clue_graph_depth_label(
    metrics_summary: Mapping[str, Any],
    overall_label: str,
) -> str:
    if _int(metrics_summary.get("clue_graph_present_count")) <= 0:
        return "clue-graph-thin"
    if (
        _int(metrics_summary.get("clue_graph_present_count")) >= 3
        and _int(metrics_summary.get("clue_graph_context_included_count")) >= 3
        and _int(metrics_summary.get("clue_node_count_total")) >= 3
        and _int(metrics_summary.get("clue_edge_count_total")) >= 3
        and _int(metrics_summary.get("open_question_clue_link_count_total")) >= 1
    ):
        return "clue-graph-good-demo"
    if overall_label == "needs-depth-hardening":
        return "clue-graph-needs-hardening"
    if _int(metrics_summary.get("clue_node_count_total")) >= 1:
        return "clue-graph-basic"
    return "clue-graph-thin"


def recommended_next_phase(overall_label: str) -> str:
    if overall_label == "good-demo-investigation":
        return "Phase 49D: one-click dev launcher for real-provider cyber-cricket run"
    if overall_label == "basic-investigation":
        return "Phase 49D: gameplay prompt depth hardening for 3-round runs"
    return "Phase 49D: deepen real-provider investigation prompts before UI automation"


def _base_payload(config: GameplayDepthConfig, *, error: str) -> JsonObject:
    return {
        "ok": False,
        "eval_id": "phase49c-real-provider-gameplay-depth-eval",
        "eval_timestamp_utc": _utc_now_label(),
        "error": error,
        "provider_preset": config.provider_preset,
        "provider_model": config.preferred_provider_model,
        "run_count": 0,
        "max_rounds": config.max_rounds,
        "completed_runs": 0,
        "success_rate": 0.0,
        "overall_investigation_depth_label": "needs-depth-hardening",
        "continuity_depth_label": "no-ledger",
        "npc_memory_depth_label": "npc-memory-thin",
        "variant_results": [],
        "metrics_summary": {},
        "recommended_next_phase": recommended_next_phase("needs-depth-hardening"),
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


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
    if isinstance(payload, dict):
        payload.update(report_payload)


def _render_markdown(payload: Mapping[str, Any]) -> str:
    metrics = _mapping(payload.get("metrics_summary"))
    variant_lines = tuple(
        _variant_markdown_line(_mapping(item))
        for item in _list(payload.get("variant_results"))
    )
    return "\n".join(
        (
            "# AI Sandbox Real-provider Gameplay Depth Evaluation",
            "",
            "## AI 沙盒真实 provider 游戏深度评估",
            "",
            f"- provider_model: `{payload.get('provider_model')}`",
            f"- provider_preset: `{payload.get('provider_preset')}`",
            f"- {payload.get('max_rounds')}-round real-provider runs",
            f"- completed_runs: `{payload.get('completed_runs')}`",
            f"- success_rate: `{payload.get('success_rate')}`",
            f"- Investigation depth / 调查深度: `{payload.get('overall_investigation_depth_label')}`",
            f"- Variant behavior / 变体风格: `{metrics.get('variant_profile_match_count')}`",
            f"- Action diversity / 行动多样性: `{metrics.get('action_diversity_score_avg')}`",
            f"- Clue progression / 线索推进: `{metrics.get('clue_progression_count')}`",
            f"- Investigation continuity ledger: `{metrics.get('ledger_present_count', 0)}`",
            f"- ledger_context_included_count: `{metrics.get('ledger_context_included_count', 0)}`",
            f"- open_question_count_total: `{metrics.get('open_question_count_total', 0)}`",
            f"- clue_thread_count_total: `{metrics.get('clue_thread_count_total', 0)}`",
            f"- possible_contradiction_count_total: `{metrics.get('possible_contradiction_count_total', 0)}`",
            f"- continuity_depth_label: `{payload.get('continuity_depth_label', '')}`",
            f"- npc_memory_depth_label: `{payload.get('npc_memory_depth_label', '')}`",
            f"- npc_memory_present_count: `{metrics.get('npc_memory_present_count', 0)}`",
            f"- named_npc_count_total: `{metrics.get('named_npc_count_total', 0)}`",
            f"- npc_claim_count_total: `{metrics.get('npc_claim_count_total', 0)}`",
            f"- npc_claim_followup_count_total: `{metrics.get('npc_claim_followup_count_total', 0)}`",
            f"- npc_claim_possible_contradiction_count_total: `{metrics.get('npc_claim_possible_contradiction_count_total', 0)}`",
            f"- npc_memory_context_included_count: `{metrics.get('npc_memory_context_included_count', 0)}`",
            f"- clue_graph_depth_label: `{payload.get('clue_graph_depth_label', '')}`",
            f"- clue_graph_present_count: `{metrics.get('clue_graph_present_count', 0)}`",
            f"- clue_graph_context_included_count: `{metrics.get('clue_graph_context_included_count', 0)}`",
            f"- clue_node_count_total: `{metrics.get('clue_node_count_total', 0)}`",
            f"- clue_edge_count_total: `{metrics.get('clue_edge_count_total', 0)}`",
            f"- npc_claim_support_edge_count_total: `{metrics.get('npc_claim_support_edge_count_total', 0)}`",
            f"- npc_claim_challenge_edge_count_total: `{metrics.get('npc_claim_challenge_edge_count_total', 0)}`",
            f"- open_question_clue_link_count_total: `{metrics.get('open_question_clue_link_count_total', 0)}`",
            f"- orphan_clue_count_total: `{metrics.get('orphan_clue_count_total', 0)}`",
            f"- Recommended next phase: `{payload.get('recommended_next_phase')}`",
            "",
            "## Variant results / 变体结果",
            *(variant_lines or ("- No variant results available.",)),
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def _variant_markdown_line(row: Mapping[str, Any]) -> str:
    return (
        f"- `{row.get('variant')}` seed=`{row.get('seed')}` "
        f"stop_reason=`{row.get('stop_reason')}` "
        f"rounds=`{row.get('rounds_completed')}` "
        f"repetition_count=`{row.get('repetition_count')}` "
        f"npc_claims=`{row.get('npc_claim_count_total')}` "
        f"npc_followups=`{row.get('npc_claim_followup_count')}` "
        f"clue_nodes=`{row.get('clue_node_count')}` "
        f"clue_edges=`{row.get('clue_edge_count')}` "
        f"Investigation depth / 调查深度=`{row.get('investigation_depth_label')}`"
    )


def _clue_progression_count(
    *,
    telemetry: Mapping[str, Any],
    clue_progression: Mapping[str, Any],
    scene_tags: Sequence[str],
) -> int:
    discovered = _list(clue_progression.get("discovered_clue_refs"))
    uncertain = _list(clue_progression.get("uncertain_clue_refs"))
    telemetry_count = _int(telemetry.get("clue_discovered_count"))
    scene_clues = sum(1 for tag in scene_tags if "clue" in tag.casefold())
    return len(discovered) + len(uncertain) + telemetry_count + scene_clues


def _read_json(path_text: str) -> Mapping[str, Any]:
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


def _unique_nonempty(values: Sequence[Any]) -> tuple[str, ...]:
    return tuple(sorted({_text(value) for value in values if _text(value)}))


def _average(values: Sequence[int] | Any) -> float:
    items = [int(value) for value in values]
    return sum(items) / len(items) if items else 0.0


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


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
