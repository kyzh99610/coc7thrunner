from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_packaged_gui_observer_narration_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_observer_narration_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Packaged GUI observer narration checkpoint",
        "打包 GUI 观战叙事检查点",
        "9d0bad8f",
        "packaged GUI observer narration smoke succeeded",
        "completed_runs=3",
        "success_rate=1.0",
        "max_rounds_reached=3",
        "spectator-readable",
        "observer_narration_summary",
        "observer_narration_summary_zh",
        "round_observer_beats",
        "highlighted_investigator_actions",
        "highlighted_npc_claim_moments",
        "highlighted_clue_graph_moments",
        "spectator_readability_label",
        "forbidden marker hits=0",
        "HTML issues=0",
        "process cleanup success",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "What this milestone means",
        "What this milestone does NOT mean",
        "Stop doing for now",
        "Next options",
    ]

    for phrase in required_phrases:
        assert phrase in text


def test_checkpoint_doc_avoids_forbidden_markers() -> None:
    text = _doc_text()

    forbidden_markers = [
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "canonical_progression",
    ]

    for marker in forbidden_markers:
        assert marker not in text


def _doc_text() -> str:
    return DOC_PATH.read_text(encoding="utf-8")
