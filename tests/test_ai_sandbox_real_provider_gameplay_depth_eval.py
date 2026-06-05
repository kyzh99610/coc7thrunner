from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.run_ai_sandbox_real_provider_gameplay_depth_eval import (
    DEFAULT_PROVIDER_MODEL,
    GameplayDepthConfig,
    VariantRunSpec,
    build_eval_summary,
    evaluate_variant_run,
    investigation_depth_label,
    qualitative_variant_match,
    run_gameplay_depth_eval,
    validate_config,
)


def test_gameplay_eval_helper_aggregates_completed_runs(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["completed_runs"] == 3


def test_gameplay_eval_helper_computes_success_rate(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["success_rate"] == 1.0


def test_gameplay_eval_helper_computes_clue_progression_count(
    tmp_path: Path,
) -> None:
    payload = _run_eval(tmp_path)

    assert payload["metrics_summary"]["clue_progression_count"] >= 3


def test_gameplay_eval_helper_computes_unique_action_intents_count(
    tmp_path: Path,
) -> None:
    result = _variant_result(tmp_path, "fog-hotel")

    assert result["unique_action_intents_count"] >= 2


def test_gameplay_eval_helper_computes_unique_scene_progression_tags_count(
    tmp_path: Path,
) -> None:
    result = _variant_result(tmp_path, "fog-hotel")

    assert result["unique_scene_progression_tags_count"] >= 2


def test_gameplay_eval_helper_computes_operator_highlights_count(
    tmp_path: Path,
) -> None:
    result = _variant_result(tmp_path, "fog-hotel")

    assert result["operator_highlights_count"] == 3


def test_gameplay_eval_helper_computes_battle_log_summary_present_count(
    tmp_path: Path,
) -> None:
    payload = _run_eval(tmp_path)

    assert payload["metrics_summary"]["battle_log_summary_present_count"] == 3


def test_gameplay_eval_helper_computes_action_score_averages(
    tmp_path: Path,
) -> None:
    payload = _run_eval(tmp_path)

    assert payload["metrics_summary"]["action_coherence_score_avg"] >= 80
    assert payload["metrics_summary"]["action_diversity_score_avg"] >= 70


def test_gameplay_eval_helper_computes_ledger_metrics(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["metrics_summary"]["ledger_present_count"] == 3
    assert payload["metrics_summary"]["ledger_context_included_count"] == 3
    assert payload["metrics_summary"]["open_question_count_total"] >= 3
    assert payload["metrics_summary"]["clue_thread_count_total"] >= 3
    assert payload["continuity_depth_label"] == "continuity-supported"


def test_gameplay_eval_helper_computes_npc_memory_metrics(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["metrics_summary"]["npc_memory_present_count"] == 3
    assert payload["metrics_summary"]["npc_memory_context_included_count"] == 3
    assert payload["metrics_summary"]["named_npc_count_total"] >= 3
    assert payload["metrics_summary"]["npc_claim_count_total"] >= 3
    assert payload["metrics_summary"]["npc_claim_followup_count_total"] >= 3
    assert (
        payload["metrics_summary"]["npc_claim_possible_contradiction_count_total"]
        >= 3
    )
    assert payload["npc_memory_depth_label"] == "npc-memory-good-demo"


def test_gameplay_eval_helper_computes_clue_graph_metrics(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["metrics_summary"]["clue_graph_present_count"] == 3
    assert payload["metrics_summary"]["clue_graph_context_included_count"] == 3
    assert payload["metrics_summary"]["clue_node_count_total"] >= 3
    assert payload["metrics_summary"]["clue_edge_count_total"] >= 3
    assert payload["metrics_summary"]["npc_claim_support_edge_count_total"] >= 3
    assert payload["metrics_summary"]["open_question_clue_link_count_total"] >= 3
    assert payload["clue_graph_depth_label"] == "clue-graph-good-demo"


def test_assigns_shallow_json_compliant_for_low_depth() -> None:
    assert (
        investigation_depth_label(
            {
                "completed": True,
                "clue_progression_count": 0,
                "unique_action_intents_count": 1,
                "unique_scene_progression_tags_count": 1,
                "battle_log_summary_present": False,
                "operator_highlights_count": 0,
                "round_next_hook_present_count": 0,
                "variant_profile_match": False,
            }
        )
        == "shallow-json-compliant"
    )


def test_assigns_basic_investigation_for_moderate_depth() -> None:
    assert (
        investigation_depth_label(
            {
                "completed": True,
                "clue_progression_count": 1,
                "unique_action_intents_count": 1,
                "unique_scene_progression_tags_count": 1,
                "battle_log_summary_present": True,
                "operator_highlights_count": 2,
                "round_next_hook_present_count": 1,
                "variant_profile_match": False,
            }
        )
        == "basic-investigation"
    )


def test_assigns_good_demo_investigation_for_strong_depth() -> None:
    assert (
        investigation_depth_label(
            {
                "completed": True,
                "clue_progression_count": 2,
                "unique_action_intents_count": 2,
                "unique_scene_progression_tags_count": 2,
                "battle_log_summary_present": True,
                "operator_highlights_count": 3,
                "round_next_hook_present_count": 2,
                "variant_profile_match": True,
            }
        )
        == "good-demo-investigation"
    )


def test_fog_hotel_qualitative_check_detects_social_testimony() -> None:
    assert qualitative_variant_match(
        "fog-hotel",
        {"text": "NPC testimony and witness social pressure"},
    )


def test_locked_museum_qualitative_check_detects_archive_evidence() -> None:
    assert qualitative_variant_match(
        "locked-museum",
        {"text": "archive object evidence exhibit"},
    )


def test_midnight_train_qualitative_check_detects_urgency() -> None:
    assert qualitative_variant_match(
        "midnight-train",
        {"text": "movement danger urgency passenger carriage"},
    )


def test_report_json_contains_provider_model(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["provider_model"] == DEFAULT_PROVIDER_MODEL


def test_five_round_quality_eval_is_allowed(tmp_path: Path) -> None:
    assert validate_config(_config(tmp_path, max_rounds=5)) is None


def test_players_support_dev_gui_range(tmp_path: Path) -> None:
    assert validate_config(_config(tmp_path, players=3)) is None


def test_players_above_dev_gui_range_are_rejected(tmp_path: Path) -> None:
    assert validate_config(_config(tmp_path, players=5)) == "players_must_be_2_to_4"


def test_single_variant_eval_is_allowed_for_gui_smoke(tmp_path: Path) -> None:
    config = _config(
        tmp_path,
        variants=(VariantRunSpec("fog-hotel", "gui-fog-1"),),
    )

    assert validate_config(config) is None


def test_unsupported_max_rounds_are_rejected(tmp_path: Path) -> None:
    assert validate_config(_config(tmp_path, max_rounds=1)) == "max_rounds_must_be_3_or_5"


def test_report_json_contains_safety_boundaries(tmp_path: Path) -> None:
    payload = _run_eval(tmp_path)

    assert payload["raw_provider_body_persisted"] is False
    assert payload["production_db_touched"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_markdown_contains_required_zh_cn_copy(tmp_path: Path) -> None:
    _run_eval(tmp_path)
    markdown = (
        tmp_path
        / "phase49c"
        / "ai-sandbox-real-provider-gameplay-depth-eval.md"
    ).read_text(encoding="utf-8")

    assert "AI 沙盒真实 provider 游戏深度评估" in markdown
    assert "调查深度" in markdown
    assert "变体风格" in markdown
    assert "Variant results / 变体结果" in markdown
    assert "stop_reason=`max_rounds_reached`" in markdown


def test_report_artifacts_avoid_forbidden_markers(tmp_path: Path) -> None:
    _run_eval(tmp_path)
    base = tmp_path / "phase49c"
    text = "\n".join(
        (
            (base / "ai-sandbox-real-provider-gameplay-depth-eval.json").read_text(
                encoding="utf-8"
            ),
            (base / "ai-sandbox-real-provider-gameplay-depth-eval.md").read_text(
                encoding="utf-8"
            ),
        )
    )

    for marker in (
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
    ):
        assert marker not in text


def test_source_has_no_production_service_imports() -> None:
    source = Path(
        "scripts/run_ai_sandbox_real_provider_gameplay_depth_eval.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "SessionLocal" not in import_lines
    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines
    assert "canonical" not in import_lines


def _run_eval(tmp_path: Path) -> dict[str, Any]:
    return run_gameplay_depth_eval(
        _config(tmp_path),
        manual_smoke_runner=FakeManualSmokeRunner(),
    )


def _variant_result(tmp_path: Path, variant: str) -> dict[str, Any]:
    output_dir = tmp_path / variant
    run_json = output_dir / "run.json"
    output_dir.mkdir(parents=True, exist_ok=True)
    run_json.write_text(
        json.dumps(_run_payload(variant), ensure_ascii=False),
        encoding="utf-8",
    )
    return evaluate_variant_run(
        variant=variant,
        seed="seed",
        output_dir=output_dir,
        payload=_manual_payload(variant, run_json),
    )


class FakeManualSmokeRunner:
    def __call__(self, **kwargs: Any) -> dict[str, Any]:
        variant = str(kwargs["variant"])
        run_json = Path(kwargs["output_dir"]) / "run.json"
        run_json.parent.mkdir(parents=True, exist_ok=True)
        run_json.write_text(
            json.dumps(_run_payload(variant), ensure_ascii=False),
            encoding="utf-8",
        )
        return _manual_payload(variant, run_json)


def _config(tmp_path: Path, **overrides: Any) -> GameplayDepthConfig:
    values = {
        "max_rounds": 3,
        "players": 2,
        "variants": (
            VariantRunSpec("fog-hotel", "depth-fog-1"),
            VariantRunSpec("locked-museum", "depth-vault-1"),
            VariantRunSpec("midnight-train", "depth-rail-1"),
        ),
    }
    values.update(overrides)
    return GameplayDepthConfig(
        output_dir=tmp_path / "phase49c",
        provider_preset="ollama-generate",
        preferred_provider_model=DEFAULT_PROVIDER_MODEL,
        display_locale="zh-CN",
        players=int(values["players"]),
        max_rounds=int(values["max_rounds"]),
        variants=values["variants"],
        base_url="http://127.0.0.1:11434/api/generate",
        localhost_only=True,
        operator_authorizes_local_resource_use=True,
        raw_body_never_persisted_ack=True,
        no_downloads=True,
        no_installs_without_allowlist=True,
        no_db_write=True,
        no_review_enqueue=True,
        no_canonical_mutation=True,
        no_table_loop=True,
        no_behavior_memory=True,
    )


def _manual_payload(variant: str, run_json: Path) -> dict[str, Any]:
    return {
        "ok": True,
        "real_provider_smoke_status": "completed",
        "stop_reason": "max_rounds_reached",
        "provider_called": True,
        "provider_preset": "ollama-generate",
        "provider_model": DEFAULT_PROVIDER_MODEL,
        "scenario_generated": True,
        "party_generated": True,
        "run_completed": True,
        "max_rounds_reached": True,
        "retry_count": 0,
        "raw_provider_body_persisted": False,
        "run_json_path": str(run_json),
        "report_html_path": str(run_json.with_suffix(".html")),
        "replay_html_path": str(run_json.with_name("replay.html")),
        "preview_md_path": str(run_json.with_suffix(".md")),
        "variant": variant,
    }


def _run_payload(variant: str) -> dict[str, Any]:
    profile_text = {
        "fog-hotel": "NPC testimony witness social pressure",
        "locked-museum": "archive object evidence exhibit",
        "midnight-train": "movement danger urgency passenger carriage",
    }[variant]
    return {
        "variant": variant,
        "provider_model": DEFAULT_PROVIDER_MODEL,
        "loop_ran": True,
        "cyber_cricket_telemetry": {
            "round_count": 3,
            "clue_discovered_count": 1,
            "battle_log_summary_present": True,
        },
        "action_semantics_summary": {
            "action_coherence_score": 85,
            "action_diversity_score": 75,
            "action_repetition_count": 0,
            "action_intent_distribution": {
                "ask_npc": 2,
                "inspect_scene": 1,
            },
            "scene_progression_distribution": {
                "clue_progressed": 2,
                "pressure_escalated": 1,
            },
        },
        "battle_log_summary": {
            "battle_log_summary_present": True,
        },
        "round_battle_logs": [
            {
                "round_index": 1,
                "round_next_hook": "Follow the clue.",
            },
            {
                "round_index": 2,
                "round_next_hook": "Compare evidence.",
            },
            {
                "round_index": 3,
                "round_next_hook": "Escalate pressure.",
            },
        ],
        "operator_replay_highlights": [
            {"summary": profile_text},
            {"summary": "clue progression"},
            {"summary": "player reasoning"},
        ],
        "operator_handoff_notes": ["handoff note"],
        "operator_attention_items": ["attention"],
        "rule_cue_summary": {
            "clue_progression": {
                "discovered_clue_refs": ["clue-1"],
                "uncertain_clue_refs": [],
            },
        },
        "investigation_continuity_ledger": {
            "ledger_public_safe": True,
            "not_authoritative": True,
        },
        "ledger_updates_by_round": [
            {"round_index": 1},
            {"round_index": 2},
            {"round_index": 3},
        ],
        "ledger_context_included": True,
        "ledger_public_safe": True,
        "ledger_item_counts": {
            "open_question": 1,
            "clue_thread": 1,
            "possible_contradiction": 1,
        },
        "open_question_count": 1,
        "clue_thread_count": 1,
        "possible_contradiction_count": 1,
        "npc_claim_memory": _npc_claim_memory(variant),
        "npc_claim_context_included": True,
        "npc_claim_memory_public_safe": True,
        "named_npc_count": 1,
        "npc_claim_count_total": 1,
        "npc_claim_followup_count": 1,
        "npc_claim_possible_contradiction_count": 1,
        "clue_graph_consistency": _clue_graph(),
        "clue_graph_context_included": True,
        "clue_graph_public_safe": True,
        "clue_node_count": 2,
        "clue_edge_count": 2,
        "npc_claim_support_edge_count": 1,
        "npc_claim_challenge_edge_count": 0,
        "open_question_clue_link_count": 1,
        "orphan_clue_count": 0,
        "timeline": [
            {"action_intent": "ask_npc", "scene_progression_tag": "clue_progressed"},
            {
                "action_intent": "inspect_scene",
                "scene_progression_tag": "pressure_escalated",
            },
        ],
        "public_variant_profile": profile_text,
    }


def _npc_claim_memory(variant: str) -> dict[str, Any]:
    npc_id = {
        "fog-hotel": "hotel_clerk",
        "locked-museum": "security_guard",
        "midnight-train": "train_conductor",
    }[variant]
    npc_name = {
        "fog-hotel": "Hotel clerk",
        "locked-museum": "Security guard",
        "midnight-train": "Train conductor",
    }[variant]
    return {
        "npc_claim_memory_version": "1.0",
        "named_npcs": [
            {
                "npc_id": npc_id,
                "npc_display_name": npc_name,
                "npc_role": "public witness",
                "first_seen_round": 1,
                "last_seen_round": 3,
                "associated_location": variant,
                "public_description": "Public-safe NPC memory fixture.",
                "claim_count": 1,
                "open_question_count": 1,
                "possible_contradiction_count": 1,
                "public_safe": True,
                "not_authoritative": True,
            }
        ],
        "npc_claim_threads": [
            {
                "claim_id": f"claim-{variant}",
                "npc_id": npc_id,
                "npc_display_name": npc_name,
                "claim_summary": "NPC public claim needs follow-up.",
                "claim_summary_zh": "NPC 公开说法需要追问。",
                "claim_status": "possibly_contradicted",
                "claim_status_zh": "可能矛盾",
                "source_round": 1,
                "source_actor_id": "investigator-1",
                "related_clue": "clue-1",
                "possible_contradiction_ids": [f"contradiction-{variant}"],
                "public_safe": True,
                "not_authoritative": True,
            }
        ],
        "possible_npc_contradictions": [
            {
                "contradiction_id": f"contradiction-{variant}",
                "npc_id": npc_id,
                "npc_display_name": npc_name,
                "claim_id": f"claim-{variant}",
                "contradiction_summary": "Possible contradiction in public NPC claim.",
                "contradiction_summary_zh": "NPC 公开说法可能存在矛盾。",
                "source_round": 2,
                "related_clue": "clue-1",
                "public_safe": True,
                "not_authoritative": True,
            }
        ],
        "npc_claim_updates_by_round": [
            {"round_index": 1},
            {"round_index": 2},
            {"round_index": 3},
        ],
        "npc_claim_context_included": True,
        "npc_claim_memory_public_safe": True,
        "not_authoritative": True,
        "named_npc_count": 1,
        "npc_claim_count_total": 1,
        "npc_claim_followup_count": 1,
        "npc_claim_possible_contradiction_count": 1,
    }


def _clue_graph() -> dict[str, Any]:
    return {
        "clue_graph_version": "1.0",
        "clue_graph_public_safe": True,
        "not_authoritative": True,
        "clue_graph_context_included": True,
        "clue_node_count": 2,
        "clue_edge_count": 2,
        "npc_claim_support_edge_count": 1,
        "npc_claim_challenge_edge_count": 0,
        "open_question_clue_link_count": 1,
        "orphan_clue_count": 0,
        "clue_nodes": [
            {
                "clue_id": "clue-ledger",
                "clue_label": "guest ledger page",
                "clue_type": "document",
                "source_round": 1,
                "public_safe": True,
                "not_authoritative": True,
            },
            {
                "clue_id": "clue-question",
                "clue_label": "Which witness claim should be checked next?",
                "clue_type": "open_question_link",
                "source_round": 1,
                "public_safe": True,
                "not_authoritative": True,
            },
        ],
        "clue_edges": [
            {
                "edge_id": "edge-support",
                "from_clue_id": "clue-ledger",
                "to_target_id": "claim-1",
                "to_target_type": "npc_claim",
                "relation_type": "supports",
                "source_round": 1,
                "public_safe": True,
                "not_authoritative": True,
            },
            {
                "edge_id": "edge-question",
                "from_clue_id": "clue-ledger",
                "to_target_id": "open-question-1",
                "to_target_type": "open_question",
                "relation_type": "raises_question",
                "source_round": 1,
                "public_safe": True,
                "not_authoritative": True,
            },
        ],
    }
