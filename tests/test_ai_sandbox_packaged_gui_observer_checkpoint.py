from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_packaged_gui_observer_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_packaged_observer_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Packaged GUI observer checkpoint",
        "打包 GUI 观战进度检查点",
        "a1b683ec",
        "EXE rebuild success=true",
        "packaged EXE path used=true",
        "launcher_completed=true",
        "gameplay_eval_completed=true",
        "success_rate=1.0",
        "max_rounds_reached",
        "run_state=completed",
        "timeline_item_count=9",
        "safe_to_open_path_count=8",
        "good-demo-investigation",
        "continuity-supported",
        "npc-memory-good-demo",
        "clue-graph-good-demo",
        "Live Progress / 实时进度",
        "Observer Timeline / 观战时间线",
        "Quality Summary / 调查质量摘要",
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
