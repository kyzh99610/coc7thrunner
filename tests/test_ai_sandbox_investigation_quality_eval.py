from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_investigation_quality_eval import (
    clue_dependency_score,
    clue_graph_coherence_score,
    evaluate_investigation_quality,
    evaluate_variant_quality,
    investigation_quality_label,
    ledger_presence_score,
    load_variant_run_records,
    next_priority_followthrough_score,
    npc_claim_attribution_score,
    npc_claim_clue_linkage_score,
    npc_claim_followup_score,
    npc_contradiction_linkage_score,
    orphan_clue_penalty,
    possible_contradiction_plausibility_score,
    variant_style_fit_score,
)


def test_evaluator_loads_run_json_artifacts(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")

    records = load_variant_run_records([source])

    assert len(records) == 3


def test_evaluator_handles_missing_artifact_safely(tmp_path: Path) -> None:
    payload = evaluate_investigation_quality([tmp_path / "missing"])

    assert payload["ok"] is False
    assert payload["overall_investigation_quality_label"] == "thin-continuity"


def test_evaluator_detects_ledger_presence(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    result = evaluate_investigation_quality([source])

    assert result["variant_quality_results"][0]["ledger_present"] is True


def test_evaluator_computes_clue_thread_coherence_score(tmp_path: Path) -> None:
    result = _first_result(tmp_path)

    assert result["clue_thread_coherence_score"] >= 70


def test_evaluator_computes_npc_claim_continuity_score(tmp_path: Path) -> None:
    result = _first_result(tmp_path)

    assert result["npc_claim_continuity_score"] >= 70


def test_evaluator_computes_npc_claim_attribution_score(tmp_path: Path) -> None:
    result = _first_result(tmp_path)

    assert result["npc_claim_attribution_score"] >= 70


def test_evaluator_computes_npc_claim_followup_score(tmp_path: Path) -> None:
    result = _first_result(tmp_path)

    assert result["npc_claim_followup_score"] >= 70


def test_evaluator_computes_npc_contradiction_linkage_score(tmp_path: Path) -> None:
    result = _first_result(tmp_path)

    assert result["npc_contradiction_linkage_score"] >= 70


def test_evaluator_computes_open_question_progression_score(tmp_path: Path) -> None:
    result = _first_result(tmp_path)

    assert result["open_question_progression_score"] >= 70


def test_evaluator_computes_possible_contradiction_plausibility_score(
    tmp_path: Path,
) -> None:
    result = _first_result(tmp_path)

    assert result["possible_contradiction_plausibility_score"] >= 70


def test_evaluator_computes_next_priority_followthrough_score(
    tmp_path: Path,
) -> None:
    result = _first_result(tmp_path)

    assert result["next_priority_followthrough_score"] >= 70


def test_evaluator_computes_fog_hotel_variant_style_fit() -> None:
    score = variant_style_fit_score(_strong_ledger("fog-hotel"), "fog-hotel")

    assert score >= 70


def test_evaluator_computes_locked_museum_variant_style_fit() -> None:
    score = variant_style_fit_score(_strong_ledger("locked-museum"), "locked-museum")

    assert score >= 70


def test_evaluator_computes_midnight_train_variant_style_fit() -> None:
    score = variant_style_fit_score(_strong_ledger("midnight-train"), "midnight-train")

    assert score >= 70


def test_npc_claim_attribution_score_rewards_named_claims() -> None:
    assert npc_claim_attribution_score(_npc_claim_memory("fog-hotel"), {}) >= 70


def test_npc_claim_followup_score_rewards_followups() -> None:
    assert npc_claim_followup_score(_npc_claim_memory("fog-hotel"), {}) >= 70


def test_npc_contradiction_linkage_score_rewards_claim_links() -> None:
    assert npc_contradiction_linkage_score(_npc_claim_memory("fog-hotel"), {}) >= 70


def test_clue_graph_coherence_score_rewards_nodes_and_edges() -> None:
    assert clue_graph_coherence_score(_clue_graph()) >= 70


def test_clue_dependency_score_rewards_dependency_edges() -> None:
    assert clue_dependency_score(_clue_graph()) >= 70


def test_npc_claim_clue_linkage_score_rewards_claim_edges() -> None:
    assert (
        npc_claim_clue_linkage_score(
            _clue_graph(),
            _npc_claim_memory("fog-hotel"),
        )
        >= 70
    )


def test_orphan_clue_penalty_rewards_linked_clues() -> None:
    assert orphan_clue_penalty(_clue_graph()) >= 70


def test_evaluator_assigns_thin_continuity_for_weak_data() -> None:
    label = investigation_quality_label(
        10,
        {
            "ledger_presence_score": 0,
            "possible_contradiction_plausibility_score": 0,
            "variant_style_fit_score": 0,
        },
    )

    assert label == "thin-continuity"


def test_evaluator_assigns_basic_continuity_for_moderate_data() -> None:
    label = investigation_quality_label(
        55,
        {
            "ledger_presence_score": 60,
            "clue_thread_coherence_score": 50,
            "open_question_progression_score": 50,
            "next_priority_followthrough_score": 50,
            "round_to_round_continuity_score": 50,
            "possible_contradiction_plausibility_score": 60,
            "variant_style_fit_score": 60,
        },
    )

    assert label == "basic-continuity"


def test_evaluator_assigns_good_demo_continuity_for_strong_data(
    tmp_path: Path,
) -> None:
    result = _first_result(tmp_path)

    assert result["investigation_quality_label"] == "good-demo-continuity"


def test_evaluator_penalizes_contradictions_without_linked_claims() -> None:
    weak = {
        "suspected_contradictions": [
            {
                "summary": "A contradiction appears.",
                "summary_zh": "出现矛盾。",
                "source_round": 1,
            }
        ],
        "npc_claims": [],
        "clue_threads": [],
    }
    strong = _strong_ledger("fog-hotel")

    assert possible_contradiction_plausibility_score(weak) < (
        possible_contradiction_plausibility_score(strong)
    )


def test_evaluator_rewards_next_priorities_tied_to_open_questions() -> None:
    tied = _strong_ledger("fog-hotel")
    generic = {
        **tied,
        "next_investigation_priorities": [
            {
                "summary": "Do something next.",
                "summary_zh": "下一步做点什么。",
                "source_round": 3,
            }
        ],
    }

    assert next_priority_followthrough_score(tied) > next_priority_followthrough_score(
        generic
    )


def test_evaluator_does_not_use_llm_or_provider_calls() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_investigation_quality_eval.py"
    ).read_text(encoding="utf-8")

    assert "requests" not in source
    assert "httpx" not in source
    assert "subprocess" not in source
    assert "ollama" not in source.casefold()


def test_source_does_not_import_production_db_review_or_table_loop() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_investigation_quality_eval.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines


def test_evaluator_report_contains_required_top_level_fields(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    payload = evaluate_investigation_quality([source])

    assert payload["eval_id"] == "phase54a-investigation-quality-eval"
    assert payload["run_count"] == 1
    assert payload["variant_count"] == 3
    assert payload["raw_provider_body_persisted"] is False
    assert payload["production_db_touched"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_evaluator_recommends_checkpoint_for_good_demo_continuity(
    tmp_path: Path,
) -> None:
    source = _write_source_run(tmp_path, "run-01")
    payload = evaluate_investigation_quality([source])

    assert payload["recommended_next_phase"] == (
        "Phase54B: checkpoint M2-quality continuity readiness"
    )


def _first_result(tmp_path: Path) -> dict[str, Any]:
    source = _write_source_run(tmp_path, "run-01")
    return evaluate_investigation_quality([source])["variant_quality_results"][0]


def _write_source_run(tmp_path: Path, run_name: str) -> Path:
    source = tmp_path / run_name
    source.mkdir(parents=True, exist_ok=True)
    (source / "ai-sandbox-real-provider-cyber-cricket-launcher-status.json").write_text(
        json.dumps({"launcher_completed": True}, ensure_ascii=False),
        encoding="utf-8",
    )
    (source / "ai-sandbox-real-provider-gameplay-depth-eval.json").write_text(
        json.dumps({"gameplay_eval_completed": True}, ensure_ascii=False),
        encoding="utf-8",
    )
    for variant in ("fog-hotel", "locked-museum", "midnight-train"):
        variant_dir = source / variant
        variant_dir.mkdir()
        (variant_dir / "generated-provider-full-auto-real-provider-manual-smoke-run.json").write_text(
            json.dumps(_run_payload(variant), ensure_ascii=False),
            encoding="utf-8",
        )
    return source


def _run_payload(variant: str) -> dict[str, Any]:
    return {
        "variant": variant,
        "ledger_context_included": True,
        "ledger_public_safe": True,
        "ledger_updates_by_round": [
            {"round_index": 1},
            {"round_index": 2},
            {"round_index": 3},
        ],
        "action_semantics_summary": {"action_repetition_count": 0},
        "investigation_continuity_ledger": _strong_ledger(variant),
        "npc_claim_memory": _npc_claim_memory(variant),
        "npc_claim_context_included": True,
        "clue_graph_consistency": _clue_graph(),
        "clue_graph_context_included": True,
        "raw_provider_body_persisted": False,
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
        "clue_node_count": 3,
        "clue_edge_count": 3,
        "npc_claim_support_edge_count": 1,
        "npc_claim_challenge_edge_count": 1,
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
                "clue_id": "clue-room",
                "clue_label": "room evidence",
                "clue_type": "physical_evidence",
                "source_round": 2,
                "public_safe": True,
                "not_authoritative": True,
            },
            {
                "clue_id": "clue-question",
                "clue_label": "Which witness claim should be checked next?",
                "clue_type": "open_question_link",
                "source_round": 3,
                "public_safe": True,
                "not_authoritative": True,
            },
        ],
        "clue_edges": [
            {
                "edge_id": "edge-support",
                "from_clue_id": "clue-ledger",
                "to_target_id": "claim-fog-hotel",
                "to_target_type": "npc_claim",
                "relation_type": "supports",
                "source_round": 1,
                "public_safe": True,
                "not_authoritative": True,
            },
            {
                "edge_id": "edge-challenge",
                "from_clue_id": "clue-room",
                "to_target_id": "claim-fog-hotel",
                "to_target_type": "npc_claim",
                "relation_type": "challenges",
                "source_round": 2,
                "public_safe": True,
                "not_authoritative": True,
            },
            {
                "edge_id": "edge-dependency",
                "from_clue_id": "clue-ledger",
                "to_target_id": "clue-room",
                "to_target_type": "clue",
                "relation_type": "depends_on",
                "source_round": 2,
                "public_safe": True,
                "not_authoritative": True,
            },
            {
                "edge_id": "edge-question",
                "from_clue_id": "clue-room",
                "to_target_id": "open-question-1",
                "to_target_type": "open_question",
                "relation_type": "raises_question",
                "source_round": 3,
                "public_safe": True,
                "not_authoritative": True,
            },
        ],
    }


def _strong_ledger(variant: str) -> dict[str, Any]:
    profile = {
        "fog-hotel": {
            "npc": "hotel witness testimony",
            "clue": "guest ledger room evidence",
            "question": "Which witness claim, guest ledger entry, or room evidence should be checked next?",
            "contradiction": "Possible contradiction between witness testimony, guest ledger, or room evidence.",
            "priority": "Advance one witness, ledger, or room-evidence question before adding new fog pressure.",
        },
        "locked-museum": {
            "npc": "museum guard archive security claim",
            "clue": "archive object exhibit evidence security log",
            "question": "Which archive, exhibit, security log, or mechanism should be tested next?",
            "contradiction": "Possible contradiction between exhibit evidence and archive/security records.",
            "priority": "Advance one evidence-chain archive clue before introducing a new exhibit beat.",
        },
        "midnight-train": {
            "npc": "passenger conductor claim",
            "clue": "ticket carriage timetable passenger danger",
            "question": "Which passenger, carriage, ticket, or timetable pressure should be advanced next?",
            "contradiction": "Possible contradiction between passenger claim, ticket, carriage movement, or timetable.",
            "priority": "Advance one passenger or carriage thread before the deadline pressure resets.",
        },
    }[variant]
    return {
        "ledger_public_safe": True,
        "not_authoritative": True,
        "public_facts": [
            _item("public_fact", profile["clue"], 1),
            _item("public_fact", profile["npc"], 2),
        ],
        "npc_claims": [_item("npc_claim", profile["npc"], 1)],
        "clue_threads": [
            _item("clue_thread", profile["clue"], 1, related_clue=profile["clue"]),
            _item("clue_thread", profile["clue"], 2, related_clue=profile["clue"]),
        ],
        "open_questions": [_item("open_question", profile["question"], 2)],
        "suspected_contradictions": [
            _item(
                "possible_contradiction",
                profile["contradiction"],
                2,
                related_npc=profile["npc"],
                related_clue=profile["clue"],
            )
        ],
        "location_threads": [_item("location_thread", profile["clue"], 2)],
        "pressure_threads": [_item("pressure_thread", profile["priority"], 3)],
        "next_investigation_priorities": [
            _item("next_priority", profile["priority"], 3, related_clue=profile["clue"])
        ],
        "last_round_summary": profile["priority"],
    }


def _item(
    item_type: str,
    summary: str,
    source_round: int,
    *,
    related_npc: str = "",
    related_clue: str = "",
) -> dict[str, Any]:
    return {
        "item_type": item_type,
        "summary": summary,
        "summary_zh": summary,
        "source_round": source_round,
        "source_actor_id": "investigator-1",
        "related_npc": related_npc,
        "related_clue": related_clue,
        "public_safe": True,
        "not_authoritative": True,
    }
