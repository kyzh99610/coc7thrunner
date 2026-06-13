from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_local_scenario_pack_editor_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_local_scenario_pack_editor_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Local scenario pack editor metadata checkpoint",
        "本地场景包编辑 metadata 检查点",
        "f48a3a4b",
        "feat: add local scenario pack editor fields",
        "local scenario pack editor real smoke succeeded",
        "provider_called=true",
        "ollama-generate",
        "qwen2.5:1.5b",
        "completed_runs=3",
        "success_rate=1.0",
        "max_rounds_reached=3",
        "process_cleanup_success=true",
        "local_scenario_pack_path_preserved=true",
        "launcher_command_includes_local_scenario_pack=true",
        "public_metadata_present=true",
        "Fog Library Demo",
        "雾中图书馆 Demo",
        "Old Library",
        "旧图书馆",
        "public premise present",
        "Chinese public premise present",
        "图书管理员",
        "夜班保安",
        "失踪借书卡",
        "潮湿脚印",
        "撕裂索引条",
        "public safety notes present",
        "original_scenario_pack_overwritten=false",
        "forbidden_hits=[]",
        "dev-only GUI public metadata editor/display layer",
        "extracts safe local scenario pack metadata from JSON",
        "displays Chinese title/location/premise",
        "displays NPC public labels",
        "displays clue public labels",
        "preserves scenario pack path",
        "does not overwrite original pack by default",
        "raw_provider_body_persisted=false",
        "Localhost provider only",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "Dev-only public-safe scenario metadata display, not authoritative game state",
        "What this milestone means",
        "operator can inspect safe scenario metadata",
        "local scenario pack import is more usable",
        "Fresh generated artifacts can surface public scenario metadata",
        "Original scenario pack files remain safe from accidental overwrite",
        "What this milestone does NOT mean",
        "not production UI",
        "not signed distribution",
        "not an installer",
        "not canonical game-state integration",
        "not a scenario authoring system",
        "not copyrighted CoC content bundling",
        "not a review-gated table-loop",
        "not long campaign memory",
        "does not make LLM output authoritative",
        "Stop doing for now",
        "Stop repeating local scenario pack editor real smoke unless behavior regresses",
        "Stop EXE, distribution, and migration work",
        "Stop dashboard, checklist, and release-index polish",
        "Stop production or canonical work without an explicit M2-safety plan",
        "Next options",
        "Pause feature churn",
        "M2-dev: replay filtering/search controls",
        "M2-dev: local scenario pack safe export/save-as flow",
        "M2-safety: review-gated canonical/table-loop design",
        "Pause briefly",
        "If continuing, choose replay filtering/search controls",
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
