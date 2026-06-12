from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_packaged_local_scenario_pack_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_packaged_scenario_pack_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Packaged local scenario pack checkpoint",
        "打包 GUI 本地团本检查点",
        "69a3f4d6",
        "b55d15f2",
        "packaged GUI local scenario pack smoke succeeded",
        "ollama-generate",
        "qwen2.5:1.5b",
        "fog-library-demo",
        "completed_runs=3",
        "success_rate=1.0",
        "max_rounds_reached=3",
        "good-demo-investigation",
        "continuity-supported",
        "npc-memory-good-demo",
        "clue-graph-good-demo",
        "scenario pack content hits=11",
        "forbidden marker hits=[]",
        "Fog Library Demo",
        "雾中图书馆 Demo",
        "old library",
        "librarian",
        "wet footprint",
        "public-safe label metadata",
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
