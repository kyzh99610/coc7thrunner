from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_packaged_observer_prose_polish_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_prose_polish_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Packaged observer prose polish checkpoint",
        "打包 GUI 观战叙事润色检查点",
        "1b67cd2a",
        "018595fc",
        "packaged observer prose polish smoke succeeded",
        "EXE rebuild success",
        "packaged_exe_path_used=true",
        "ollama-generate",
        "qwen2.5:1.5b",
        "local scenario pack used",
        "players=2",
        "max_rounds=3",
        "launcher_completed=true",
        "gameplay_eval_completed=true",
        "completed_runs=3",
        "success_rate=1.0",
        "max_rounds_reached=3",
        "polished_observer_prose_present=true",
        "spectator_readability_label=spectator-readable",
        "spectator_prose_quality_label=spectator-prose-rich",
        "placeholder_phrase_absent=true",
        "punctuation_artifact_hits=[]",
        "template_phrase_hits=[]",
        "forbidden_marker_hits=[]",
        "process cleanup success",
        "，；",
        "比对investigator",
        "。KP",
        "deterministic sentence join / punctuation cleanup fixed them",
        "raw_provider_body_persisted=false",
        "Localhost provider only",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "Dev-only public-safe prose renderer, not authoritative game state",
        "What this milestone means",
        "Observer narration is less templated",
        "Placeholder action reasons are hidden from spectator-facing prose",
        "Punctuation and sentence joins are normalized",
        "Packaged GUI playback can show polished observer prose from safe artifacts",
        "Cyber-cricket playback is closer to readable tabletop recap",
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
        "Stop repeating packaged prose polish smoke unless behavior regresses",
        "Stop EXE, distribution, and migration work",
        "Stop dashboard, checklist, and release-index polish",
        "Stop production or canonical work without an explicit M2-safety plan",
        "Next options",
        "M2-quality: richer scene prose v2 with better Chinese readability",
        "M2-dev: local scenario pack editor UI fields instead of file-only import",
        "M2-dev: replay filtering/search controls",
        "M2-safety: review-gated canonical/table-loop design",
        "Pause briefly",
        "If continuing quality work, choose richer scene prose v2",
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
