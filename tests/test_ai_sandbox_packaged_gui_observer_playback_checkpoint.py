from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_packaged_gui_observer_playback_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_observer_playback_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Packaged GUI observer playback checkpoint",
        "打包 GUI 观战回放检查点",
        "44c53815",
        "Python GUI real observer playback smoke succeeded",
        "playback summary generated from real safe artifacts",
        "packaged GUI observer playback smoke succeeded",
        "EXE rebuild success",
        "packaged_exe_path_used=true",
        "ollama-generate",
        "qwen2.5:1.5b",
        "launcher_completed=true",
        "gameplay_eval_completed=true",
        "completed_runs=3",
        "success_rate=1.0",
        "max_rounds_reached=3",
        "good-demo-investigation",
        "continuity-supported",
        "npc-memory-good-demo",
        "clue-graph-good-demo",
        "run_state=completed",
        "timeline_item_count=9",
        "selected_timeline_detail_present=true",
        "investigator_action_highlights_present=true",
        "npc_claim_highlights_present=true",
        "clue_graph_highlights_present=true",
        "observer_narration_present=true",
        "safe_artifact_links_count=9",
        "spectator_readability_label=spectator-readable",
        "fog-library",
        "old library",
        "librarian",
        "wet footprint",
        "forbidden_marker_hits=[]",
        "process cleanup success",
        "raw_provider_body_persisted=false",
        "Localhost provider only",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "What this milestone means",
        "What this milestone does NOT mean",
        "Stop doing for now",
        "Next options",
        "less templated narration / richer scene prose",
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
