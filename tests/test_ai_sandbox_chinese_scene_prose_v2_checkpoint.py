from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_chinese_scene_prose_v2_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_chinese_scene_prose_v2_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Chinese scene prose v2 checkpoint",
        "中文观战叙事 v2 检查点",
        "dbdf0ad1",
        "feat: improve Chinese observer prose readability",
        "real Chinese scene prose v2 smoke succeeded",
        "ollama-generate",
        "qwen2.5:1.5b",
        "provider_called=true",
        "localhost_only=true",
        "local scenario pack used",
        "launcher_completed=true",
        "gameplay_eval_completed=true",
        "completed_runs=3",
        "success_rate=1.0",
        "max_rounds_reached=3",
        "spectator_readability_label=spectator-readable",
        "spectator_prose_quality_label=spectator-prose-rich",
        "chinese_label_hits includes `夜班柜员`",
        "clue_id_preserved_in_machine_fields=true",
        "hook_deduplication_ok=true",
        "missing_required=[]",
        "forbidden_hits=[]",
        "process cleanup success",
        "prefers Chinese NPC labels where available",
        "prefers Chinese clue labels where available",
        "removes spacing artifacts like `夜班柜员 的说法`",
        "avoids duplicate `下一幕 / 下一轮` hook clutter",
        "keeps clue IDs in machine-readable fields",
        "splits Narration / 观战叙事 paragraphs for readability",
        "raw_provider_body_persisted=false",
        "Localhost provider only",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "Dev-only public-safe observer prose renderer, not authoritative game state",
        "What this milestone means",
        "Chinese observer prose is more readable",
        "Chinese labels are preferred in spectator-facing text",
        "Machine-readable clue identity is preserved",
        "Real generated artifacts passed the readability checks",
        "Cyber-cricket playback is closer to readable Chinese tabletop recap",
        "What this milestone does NOT mean",
        "not final literary-quality narration",
        "not production UI",
        "not signed distribution",
        "not an installer",
        "not canonical game-state integration",
        "not hidden-solution narration",
        "not a review-gated table-loop",
        "not long campaign memory",
        "does not make LLM output authoritative",
        "Stop doing for now",
        "Stop repeating Chinese scene prose smoke unless behavior regresses",
        "Stop EXE, distribution, and migration work",
        "Stop dashboard, checklist, and release-index polish",
        "Stop production or canonical work without an explicit M2-safety plan",
        "Next options",
        "Pause feature churn",
        "M2-dev: local scenario pack editor UI fields instead of file-only import",
        "M2-dev: replay filtering/search controls",
        "M2-safety: review-gated canonical/table-loop design",
        "Pause briefly",
        "If continuing, choose local scenario pack editor UI fields",
        "Do not start distribution yet",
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
