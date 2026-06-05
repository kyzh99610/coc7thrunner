from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_cyber_cricket_gui_exe_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_gui_exe_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Cyber-cricket GUI EXE checkpoint",
        "塞博斗蛐蛐 GUI EXE 检查点",
        "499132ce",
        "a20c65dc",
        "bc0adf83",
        "CoC Cyber-cricket Dev Launcher",
        "克苏鲁跑团塞博斗蛐蛐启动器",
        "launcher_completed=true",
        "gameplay_eval_completed=true",
        "success_rate=1.0",
        "max_rounds_reached",
        "good-demo-investigation",
        "continuity-supported",
        "npc-memory-good-demo",
        "clue-graph-good-demo",
        "exit_code=0",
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
