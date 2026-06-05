from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any


JsonObject = dict[str, Any]

EVAL_ID = "phase54a-investigation-quality-eval"
REPORT_JSON_NAME = "ai-sandbox-investigation-quality-eval.json"
REPORT_MD_NAME = "ai-sandbox-investigation-quality-eval.md"

FORBIDDEN_PUBLIC_MARKERS = (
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

VARIANT_STYLE_KEYWORDS = {
    "fog-hotel": (
        "npc",
        "testimony",
        "witness",
        "pressure",
        "contradiction",
        "ledger",
        "room",
        "证词",
        "目击",
        "旅店",
        "房间",
    ),
    "locked-museum": (
        "archive",
        "object",
        "evidence",
        "cross-check",
        "exhibit",
        "security",
        "档案",
        "展品",
        "物证",
        "安保",
        "机关",
    ),
    "midnight-train": (
        "movement",
        "passenger",
        "carriage",
        "danger",
        "urgency",
        "ticket",
        "timetable",
        "乘客",
        "车厢",
        "车票",
        "时刻表",
        "危险",
    ),
}


@dataclass(frozen=True)
class InvestigationQualityInput:
    source_artifact_dirs: tuple[Path, ...]


def evaluate_investigation_quality(
    source_artifact_dirs: Sequence[Path | str],
) -> JsonObject:
    input_config = InvestigationQualityInput(
        source_artifact_dirs=tuple(Path(item) for item in source_artifact_dirs),
    )
    run_records = load_variant_run_records(input_config.source_artifact_dirs)
    variant_results = [
        evaluate_variant_quality(record)
        for record in run_records
    ]
    metrics_summary = build_metrics_summary(variant_results)
    overall_score = _average(
        _int(result.get("investigation_quality_score"))
        for result in variant_results
    )
    overall_label = investigation_quality_label_from_score(
        overall_score,
        variant_results,
    )
    return {
        "ok": bool(variant_results),
        "eval_id": EVAL_ID,
        "source_artifact_dirs": [str(path) for path in input_config.source_artifact_dirs],
        "run_count": len(input_config.source_artifact_dirs),
        "variant_count": len(
            {
                _text(result.get("variant"))
                for result in variant_results
                if _text(result.get("variant"))
            }
        ),
        "overall_investigation_quality_score": overall_score,
        "overall_investigation_quality_label": overall_label,
        "variant_quality_results": variant_results,
        "metrics_summary": metrics_summary,
        "recommended_next_phase": recommended_next_phase(overall_label),
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def load_variant_run_records(source_artifact_dirs: Sequence[Path]) -> list[JsonObject]:
    records: list[JsonObject] = []
    for source_dir in source_artifact_dirs:
        if not source_dir.exists() or not source_dir.is_dir():
            continue
        status_path = source_dir / "ai-sandbox-real-provider-cyber-cricket-launcher-status.json"
        depth_eval_path = source_dir / "ai-sandbox-real-provider-gameplay-depth-eval.json"
        status_payload = _read_json(status_path)
        depth_payload = _read_json(depth_eval_path)
        for run_json in sorted(
            source_dir.glob("*/generated-provider-full-auto-real-provider-manual-smoke-run.json")
        ):
            run_payload = _read_json(run_json)
            if not run_payload:
                continue
            variant = _text(run_payload.get("variant")) or run_json.parent.name
            records.append(
                {
                    "source_artifact_dir": str(source_dir),
                    "variant_dir": str(run_json.parent),
                    "run_json_path": str(run_json),
                    "variant": variant,
                    "run_payload": run_payload,
                    "launcher_status": status_payload,
                    "gameplay_depth_eval": depth_payload,
                }
            )
    return records


def evaluate_variant_quality(record: Mapping[str, Any]) -> JsonObject:
    run_payload = _mapping(record.get("run_payload"))
    variant = _text(record.get("variant")) or _text(run_payload.get("variant"))
    ledger = _mapping(run_payload.get("investigation_continuity_ledger"))
    ledger_updates = _list(run_payload.get("ledger_updates_by_round"))
    npc_claim_memory = _mapping(run_payload.get("npc_claim_memory"))
    clue_graph = _mapping(run_payload.get("clue_graph_consistency"))
    scores = {
        "ledger_presence_score": ledger_presence_score(ledger, run_payload),
        "clue_thread_coherence_score": clue_thread_coherence_score(ledger),
        "npc_claim_continuity_score": npc_claim_continuity_score(ledger, variant),
        "npc_claim_attribution_score": npc_claim_attribution_score(
            npc_claim_memory,
            ledger,
        ),
        "npc_claim_followup_score": npc_claim_followup_score(
            npc_claim_memory,
            ledger,
        ),
        "npc_contradiction_linkage_score": npc_contradiction_linkage_score(
            npc_claim_memory,
            ledger,
        ),
        "open_question_progression_score": open_question_progression_score(
            ledger,
            ledger_updates,
        ),
        "possible_contradiction_plausibility_score": (
            possible_contradiction_plausibility_score(ledger)
        ),
        "next_priority_followthrough_score": next_priority_followthrough_score(ledger),
        "variant_style_fit_score": variant_style_fit_score(ledger, variant),
        "round_to_round_continuity_score": round_to_round_continuity_score(
            ledger,
            ledger_updates,
            run_payload,
        ),
        "clue_graph_coherence_score": clue_graph_coherence_score(clue_graph),
        "clue_dependency_score": clue_dependency_score(clue_graph),
        "npc_claim_clue_linkage_score": npc_claim_clue_linkage_score(
            clue_graph,
            npc_claim_memory,
        ),
        "orphan_clue_penalty": orphan_clue_penalty(clue_graph),
    }
    quality_score = investigation_quality_score(scores)
    label = investigation_quality_label(quality_score, scores)
    counts = ledger_item_counts(ledger)
    return {
        "source_artifact_dir": _text(record.get("source_artifact_dir")),
        "variant": variant,
        "run_json_path": _text(record.get("run_json_path")),
        "ledger_present": bool(ledger),
        "ledger_public_safe": _bool(ledger.get("ledger_public_safe"))
        or _bool(run_payload.get("ledger_public_safe")),
        "ledger_context_included": _bool(run_payload.get("ledger_context_included")),
        "npc_claim_memory_present": bool(npc_claim_memory),
        "clue_graph_present": bool(clue_graph),
        "clue_graph_context_included": _bool(
            run_payload.get("clue_graph_context_included")
        )
        or _bool(clue_graph.get("clue_graph_context_included")),
        "npc_claim_context_included": _bool(
            run_payload.get("npc_claim_context_included")
        )
        or _bool(npc_claim_memory.get("npc_claim_context_included")),
        "ledger_update_round_count": len(ledger_updates),
        "ledger_item_counts": counts,
        **scores,
        "investigation_quality_score": quality_score,
        "investigation_quality_label": label,
        "raw_provider_body_persisted": _bool(
            run_payload.get("raw_provider_body_persisted")
        ),
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def ledger_presence_score(
    ledger: Mapping[str, Any],
    run_payload: Mapping[str, Any],
) -> int:
    if not ledger:
        return 0
    expected_sections = (
        "public_facts",
        "clue_threads",
        "open_questions",
        "suspected_contradictions",
        "next_investigation_priorities",
    )
    present_sections = sum(1 for key in expected_sections if _list(ledger.get(key)))
    score = 25 + present_sections * 12
    if _bool(ledger.get("ledger_public_safe")) or _bool(run_payload.get("ledger_public_safe")):
        score += 10
    if _bool(run_payload.get("ledger_context_included")):
        score += 10
    return _clamp(score)


def clue_thread_coherence_score(ledger: Mapping[str, Any]) -> int:
    clue_threads = _items(ledger, "clue_threads")
    if not clue_threads:
        return 0
    rounds = _source_rounds(clue_threads)
    related_refs = {
        _text(item.get("related_clue"))
        for item in clue_threads
        if _text(item.get("related_clue"))
    }
    summaries = _combined_items_text(clue_threads)
    score = 45
    score += min(len(clue_threads), 4) * 8
    score += min(len(rounds), 3) * 8
    if related_refs:
        score += 10
    if _contains_any(summaries, ("clue", "evidence", "archive", "ticket", "ledger", "线索", "物证")):
        score += 10
    return _clamp(score)


def npc_claim_continuity_score(ledger: Mapping[str, Any], variant: str) -> int:
    npc_claims = _items(ledger, "npc_claims")
    if not npc_claims:
        return 70 if variant == "locked-museum" else 30
    score = 50
    score += min(len(npc_claims), 3) * 12
    if _source_rounds(npc_claims):
        score += 10
    if _items(ledger, "suspected_contradictions"):
        score += 15
    if _contains_any(
        _combined_items_text(npc_claims),
        ("npc", "witness", "passenger", "conductor", "证词", "目击", "乘客", "列车员"),
    ):
        score += 15
    return _clamp(score)


def npc_claim_attribution_score(
    npc_claim_memory: Mapping[str, Any],
    ledger: Mapping[str, Any],
) -> int:
    named_npcs = _items(npc_claim_memory, "named_npcs")
    claims = _items(npc_claim_memory, "npc_claim_threads")
    if not npc_claim_memory:
        return 65 if _items(ledger, "npc_claims") else 35
    attributed_claims = [
        claim
        for claim in claims
        if _text(claim.get("npc_id")) and _text(claim.get("npc_display_name"))
    ]
    score = 40
    score += min(len(named_npcs), 3) * 10
    score += min(len(attributed_claims), 4) * 10
    if all(_bool(claim.get("public_safe")) for claim in attributed_claims):
        score += 10
    return _clamp(score)


def npc_claim_followup_score(
    npc_claim_memory: Mapping[str, Any],
    ledger: Mapping[str, Any],
) -> int:
    if not npc_claim_memory:
        return 60 if _items(ledger, "npc_claims") else 30
    followups = _int(npc_claim_memory.get("npc_claim_followup_count"))
    claims = _int(npc_claim_memory.get("npc_claim_count_total"))
    updates = _items(npc_claim_memory, "npc_claim_updates_by_round")
    score = 45 + min(followups, 3) * 15
    if claims >= 2:
        score += 10
    if len(updates) >= 2:
        score += 10
    return _clamp(score)


def npc_contradiction_linkage_score(
    npc_claim_memory: Mapping[str, Any],
    ledger: Mapping[str, Any],
) -> int:
    if not npc_claim_memory:
        return 60 if _items(ledger, "suspected_contradictions") else 45
    contradictions = _items(npc_claim_memory, "possible_npc_contradictions")
    if not contradictions:
        return 55
    linked = [
        item
        for item in contradictions
        if _text(item.get("npc_id")) and _text(item.get("claim_id"))
    ]
    text = _combined_items_text(contradictions)
    score = 45 + min(len(linked), 3) * 15
    if _contains_any(text, ("possible", "可能")):
        score += 15
    if any(_text(item.get("related_clue")) for item in linked):
        score += 10
    return _clamp(score)


def open_question_progression_score(
    ledger: Mapping[str, Any],
    ledger_updates: Sequence[Any],
) -> int:
    questions = _items(ledger, "open_questions")
    if not questions:
        return 0
    score = 45
    score += min(len(questions), 3) * 10
    score += min(len(ledger_updates), 3) * 10
    if _items(ledger, "clue_threads"):
        score += 10
    if _items(ledger, "next_investigation_priorities"):
        score += 10
    return _clamp(score)


def possible_contradiction_plausibility_score(ledger: Mapping[str, Any]) -> int:
    contradictions = _items(ledger, "suspected_contradictions")
    if not contradictions:
        return 60
    text = _combined_items_text(contradictions)
    score = 40 + min(len(contradictions), 2) * 10
    if _contains_any(text, ("possible", "可能", "between", "之间")):
        score += 20
    if _items(ledger, "npc_claims") or _items(ledger, "clue_threads"):
        score += 15
    if _contains_any(
        text,
        ("testimony", "ledger", "room", "archive", "security", "ticket", "timetable", "证词", "档案", "车票"),
    ):
        score += 15
    return _clamp(score)


def next_priority_followthrough_score(ledger: Mapping[str, Any]) -> int:
    priorities = _items(ledger, "next_investigation_priorities")
    if not priorities:
        return 0
    prior_text = _combined_items_text(
        [
            *_items(ledger, "open_questions"),
            *_items(ledger, "clue_threads"),
            *_items(ledger, "npc_claims"),
        ]
    )
    priority_text = _combined_items_text(priorities)
    overlap = _keyword_overlap(prior_text, priority_text)
    score = 45 + min(len(priorities), 3) * 10
    score += min(overlap, 4) * 8
    if _contains_any(priority_text, ("question", "clue", "evidence", "线索", "问题")):
        score += 10
    return _clamp(score)


def variant_style_fit_score(ledger: Mapping[str, Any], variant: str) -> int:
    text = json.dumps(ledger, ensure_ascii=False, sort_keys=True).casefold()
    keywords = VARIANT_STYLE_KEYWORDS.get(variant, ())
    if not keywords:
        return 50
    hits = sum(1 for keyword in keywords if keyword.casefold() in text)
    return _clamp(35 + min(hits, 6) * 11)


def round_to_round_continuity_score(
    ledger: Mapping[str, Any],
    ledger_updates: Sequence[Any],
    run_payload: Mapping[str, Any],
) -> int:
    if not ledger:
        return 0
    score = 35 + min(len(ledger_updates), 3) * 15
    if _text(ledger.get("last_round_summary")):
        score += 10
    rounds = set()
    for key in (
        "public_facts",
        "npc_claims",
        "clue_threads",
        "open_questions",
        "suspected_contradictions",
        "next_investigation_priorities",
    ):
        rounds.update(_source_rounds(_items(ledger, key)))
    score += min(len(rounds), 3) * 8
    repetition_count = _int(
        _mapping(run_payload.get("action_semantics_summary")).get(
            "action_repetition_count"
        )
    )
    if repetition_count:
        score -= min(repetition_count * 10, 30)
    return _clamp(score)


def clue_graph_coherence_score(clue_graph: Mapping[str, Any]) -> int:
    if not clue_graph:
        return 35
    nodes = _items(clue_graph, "clue_nodes")
    edges = _items(clue_graph, "clue_edges")
    score = 35 + min(len(nodes), 4) * 10 + min(len(edges), 4) * 8
    if _bool(clue_graph.get("clue_graph_public_safe")):
        score += 8
    if _bool(clue_graph.get("clue_graph_context_included")):
        score += 8
    if any(_text(node.get("clue_type")) for node in nodes):
        score += 6
    return _clamp(score)


def clue_dependency_score(clue_graph: Mapping[str, Any]) -> int:
    if not clue_graph:
        return 30
    edges = _items(clue_graph, "clue_edges")
    relation_types = {_text(edge.get("relation_type")) for edge in edges}
    score = 35 + min(len(edges), 5) * 8
    if "depends_on" in relation_types:
        score += 18
    if "raises_question" in relation_types:
        score += 12
    return _clamp(score)


def npc_claim_clue_linkage_score(
    clue_graph: Mapping[str, Any],
    npc_claim_memory: Mapping[str, Any],
) -> int:
    if not clue_graph:
        return 35 if npc_claim_memory else 25
    support_edges = _int(clue_graph.get("npc_claim_support_edge_count"))
    challenge_edges = _int(clue_graph.get("npc_claim_challenge_edge_count"))
    claims = _items(npc_claim_memory, "npc_claim_threads")
    score = 35 + min(support_edges + challenge_edges, 4) * 14
    if claims:
        score += 10
    if support_edges and challenge_edges:
        score += 10
    return _clamp(score)


def orphan_clue_penalty(clue_graph: Mapping[str, Any]) -> int:
    if not clue_graph:
        return 55
    orphan_count = _int(clue_graph.get("orphan_clue_count"))
    node_count = _int(clue_graph.get("clue_node_count")) or len(
        _items(clue_graph, "clue_nodes")
    )
    if node_count <= 0:
        return 55
    score = 100 - min(orphan_count * 12, 60)
    if _int(clue_graph.get("clue_edge_count")) > 0:
        score += 5
    return _clamp(score)


def investigation_quality_score(scores: Mapping[str, Any]) -> int:
    weighted = (
        _int(scores.get("ledger_presence_score")) * 0.08
        + _int(scores.get("clue_thread_coherence_score")) * 0.11
        + _int(scores.get("npc_claim_continuity_score")) * 0.08
        + _int(scores.get("npc_claim_attribution_score")) * 0.05
        + _int(scores.get("npc_claim_followup_score")) * 0.04
        + _int(scores.get("npc_contradiction_linkage_score")) * 0.04
        + _int(scores.get("open_question_progression_score")) * 0.10
        + _int(scores.get("possible_contradiction_plausibility_score")) * 0.10
        + _int(scores.get("next_priority_followthrough_score")) * 0.09
        + _int(scores.get("variant_style_fit_score")) * 0.07
        + _int(scores.get("round_to_round_continuity_score")) * 0.08
        + _int(scores.get("clue_graph_coherence_score")) * 0.06
        + _int(scores.get("clue_dependency_score")) * 0.04
        + _int(scores.get("npc_claim_clue_linkage_score")) * 0.04
        + _int(scores.get("orphan_clue_penalty")) * 0.02
    )
    return _clamp(round(weighted))


def investigation_quality_label(
    quality_score: int,
    scores: Mapping[str, Any],
) -> str:
    if _int(scores.get("ledger_presence_score")) < 40:
        return "thin-continuity"
    if (
        _int(scores.get("possible_contradiction_plausibility_score")) < 40
        or _int(scores.get("variant_style_fit_score")) < 40
    ):
        return "needs-consistency-hardening"
    required_good_demo_keys = [
        "clue_thread_coherence_score",
        "open_question_progression_score",
        "next_priority_followthrough_score",
        "round_to_round_continuity_score",
    ]
    if "npc_claim_attribution_score" in scores:
        required_good_demo_keys.append("npc_claim_attribution_score")
    if quality_score >= 75 and all(
        _int(scores.get(key)) >= 55
        for key in required_good_demo_keys
    ):
        return "good-demo-continuity"
    if quality_score >= 45:
        return "basic-continuity"
    return "thin-continuity"


def investigation_quality_label_from_score(
    overall_score: int,
    variant_results: Sequence[Mapping[str, Any]],
) -> str:
    labels = [_text(result.get("investigation_quality_label")) for result in variant_results]
    if not labels:
        return "thin-continuity"
    if "needs-consistency-hardening" in labels:
        return "needs-consistency-hardening"
    if all(label == "good-demo-continuity" for label in labels) and overall_score >= 75:
        return "good-demo-continuity"
    if overall_score >= 45 and any(label == "basic-continuity" for label in labels):
        return "basic-continuity"
    if overall_score >= 75:
        return "good-demo-continuity"
    return "thin-continuity"


def recommended_next_phase(label: str) -> str:
    if label == "good-demo-continuity":
        return "Phase54B: checkpoint M2-quality continuity readiness"
    if label == "basic-continuity":
        return "Phase54B: clue/NPC continuity prompt hardening"
    return "Phase54B: ledger content consistency hardening"


def build_metrics_summary(
    variant_results: Sequence[Mapping[str, Any]],
) -> JsonObject:
    labels = [_text(result.get("investigation_quality_label")) for result in variant_results]
    return {
        "evaluated_variant_run_count": len(variant_results),
        "good_demo_continuity_count": labels.count("good-demo-continuity"),
        "basic_continuity_count": labels.count("basic-continuity"),
        "thin_continuity_count": labels.count("thin-continuity"),
        "needs_consistency_hardening_count": labels.count(
            "needs-consistency-hardening"
        ),
        "ledger_presence_score_avg": _average(
            _int(result.get("ledger_presence_score")) for result in variant_results
        ),
        "clue_thread_coherence_score_avg": _average(
            _int(result.get("clue_thread_coherence_score"))
            for result in variant_results
        ),
        "npc_claim_continuity_score_avg": _average(
            _int(result.get("npc_claim_continuity_score")) for result in variant_results
        ),
        "npc_claim_attribution_score_avg": _average(
            _int(result.get("npc_claim_attribution_score"))
            for result in variant_results
        ),
        "npc_claim_followup_score_avg": _average(
            _int(result.get("npc_claim_followup_score"))
            for result in variant_results
        ),
        "npc_contradiction_linkage_score_avg": _average(
            _int(result.get("npc_contradiction_linkage_score"))
            for result in variant_results
        ),
        "open_question_progression_score_avg": _average(
            _int(result.get("open_question_progression_score"))
            for result in variant_results
        ),
        "possible_contradiction_plausibility_score_avg": _average(
            _int(result.get("possible_contradiction_plausibility_score"))
            for result in variant_results
        ),
        "next_priority_followthrough_score_avg": _average(
            _int(result.get("next_priority_followthrough_score"))
            for result in variant_results
        ),
        "variant_style_fit_score_avg": _average(
            _int(result.get("variant_style_fit_score")) for result in variant_results
        ),
        "round_to_round_continuity_score_avg": _average(
            _int(result.get("round_to_round_continuity_score"))
            for result in variant_results
        ),
        "clue_graph_coherence_score_avg": _average(
            _int(result.get("clue_graph_coherence_score"))
            for result in variant_results
        ),
        "clue_dependency_score_avg": _average(
            _int(result.get("clue_dependency_score")) for result in variant_results
        ),
        "npc_claim_clue_linkage_score_avg": _average(
            _int(result.get("npc_claim_clue_linkage_score"))
            for result in variant_results
        ),
        "orphan_clue_penalty_avg": _average(
            _int(result.get("orphan_clue_penalty")) for result in variant_results
        ),
    }


def ledger_item_counts(ledger: Mapping[str, Any]) -> JsonObject:
    return {
        "public_fact": len(_items(ledger, "public_facts")),
        "npc_claim": len(_items(ledger, "npc_claims")),
        "clue_thread": len(_items(ledger, "clue_threads")),
        "open_question": len(_items(ledger, "open_questions")),
        "possible_contradiction": len(_items(ledger, "suspected_contradictions")),
        "location_thread": len(_items(ledger, "location_threads")),
        "pressure_thread": len(_items(ledger, "pressure_threads")),
        "next_priority": len(_items(ledger, "next_investigation_priorities")),
    }


def render_investigation_quality_markdown(payload: Mapping[str, Any]) -> str:
    metrics = _mapping(payload.get("metrics_summary"))
    lines = [
        "# AI Sandbox Investigation Quality Evaluation",
        "",
        "## AI 沙盒调查质量评估",
        "",
        f"- overall score: `{payload.get('overall_investigation_quality_score')}`",
        f"- overall label: `{payload.get('overall_investigation_quality_label')}`",
        f"- source runs: `{payload.get('run_count')}`",
        f"- variants: `{payload.get('variant_count')}`",
        f"- Recommended next phase: `{payload.get('recommended_next_phase')}`",
        "",
        "## Metrics / 指标",
        f"- Clue thread coherence / 线索线一致性: `{metrics.get('clue_thread_coherence_score_avg')}`",
        f"- NPC claim continuity / NPC 说法连续性: `{metrics.get('npc_claim_continuity_score_avg')}`",
        f"- NPC claim attribution / 具名 NPC 归属: `{metrics.get('npc_claim_attribution_score_avg')}`",
        f"- NPC claim follow-up / NPC 追问承接: `{metrics.get('npc_claim_followup_score_avg')}`",
        f"- NPC contradiction linkage / NPC 矛盾链接: `{metrics.get('npc_contradiction_linkage_score_avg')}`",
        f"- Possible contradiction plausibility / 可能矛盾可信度: `{metrics.get('possible_contradiction_plausibility_score_avg')}`",
        f"- Next priority follow-through / 下一调查优先级承接: `{metrics.get('next_priority_followthrough_score_avg')}`",
        f"- Variant style fit / 变体风格匹配: `{metrics.get('variant_style_fit_score_avg')}`",
        f"- Round-to-round continuity: `{metrics.get('round_to_round_continuity_score_avg')}`",
        f"- Clue graph coherence / 线索图一致性: `{metrics.get('clue_graph_coherence_score_avg')}`",
        f"- Clue dependency / 线索依赖: `{metrics.get('clue_dependency_score_avg')}`",
        f"- NPC claim clue linkage / NPC 说法线索链接: `{metrics.get('npc_claim_clue_linkage_score_avg')}`",
        f"- Orphan clue penalty / 孤立线索惩罚: `{metrics.get('orphan_clue_penalty_avg')}`",
        "",
        "## Variant quality results / 变体质量结果",
    ]
    for result in _list(payload.get("variant_quality_results")):
        row = _mapping(result)
        lines.append(
            "- "
            f"`{row.get('variant')}` "
            f"label=`{row.get('investigation_quality_label')}` "
            f"score=`{row.get('investigation_quality_score')}` "
            f"clue=`{row.get('clue_thread_coherence_score')}` "
            f"npc=`{row.get('npc_claim_continuity_score')}` "
            f"npc_attribution=`{row.get('npc_claim_attribution_score')}` "
            f"npc_followup=`{row.get('npc_claim_followup_score')}` "
            f"npc_contradiction_linkage=`{row.get('npc_contradiction_linkage_score')}` "
            f"clue_graph=`{row.get('clue_graph_coherence_score')}` "
            f"clue_dependency=`{row.get('clue_dependency_score')}` "
            f"claim_clue_linkage=`{row.get('npc_claim_clue_linkage_score')}` "
            f"contradiction=`{row.get('possible_contradiction_plausibility_score')}` "
            f"priority=`{row.get('next_priority_followthrough_score')}`"
        )
    lines.extend(
        [
            "",
            "## Safety boundary / 安全边界",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        ]
    )
    return "\n".join(lines)


def write_investigation_quality_reports(
    output_dir: Path,
    payload: Mapping[str, Any],
) -> JsonObject:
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
    md_path.write_text(
        render_investigation_quality_markdown(report_payload),
        encoding="utf-8",
    )
    return report_payload


def public_artifact_forbidden_hit_count(root: Path) -> int:
    hit_count = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".json", ".md", ".html"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hit_count += sum(1 for marker in FORBIDDEN_PUBLIC_MARKERS if marker in text)
    return hit_count


def _items(ledger: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    return [_mapping(item) for item in _list(ledger.get(key))]


def _combined_items_text(items: Sequence[Any]) -> str:
    chunks: list[str] = []
    for item in items:
        row = _mapping(item)
        chunks.extend(
            [
                _text(row.get("summary")),
                _text(row.get("summary_zh")),
                _text(row.get("related_clue")),
                _text(row.get("related_npc")),
                _text(row.get("related_location")),
            ]
        )
    return " ".join(chunk for chunk in chunks if chunk).casefold()


def _source_rounds(items: Sequence[Mapping[str, Any]]) -> set[int]:
    return {_int(item.get("source_round")) for item in items if _int(item.get("source_round"))}


def _contains_any(text: str, needles: Sequence[str]) -> bool:
    lowered = text.casefold()
    return any(needle.casefold() in lowered for needle in needles)


def _keyword_overlap(left: str, right: str) -> int:
    left_tokens = _meaningful_tokens(left)
    right_tokens = _meaningful_tokens(right)
    return len(left_tokens & right_tokens)


def _meaningful_tokens(text: str) -> set[str]:
    sanitized = "".join(ch if ch.isalnum() else " " for ch in text.casefold())
    return {token for token in sanitized.split() if len(token) >= 4}


def _read_json(path: Path) -> Mapping[str, Any]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, Mapping) else {}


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
    return int(text) if text.isdigit() else 0


def _average(values: Sequence[int] | Any) -> int:
    items = [int(value) for value in values]
    return round(sum(items) / len(items)) if items else 0


def _clamp(value: int | float) -> int:
    return max(0, min(100, int(value)))
