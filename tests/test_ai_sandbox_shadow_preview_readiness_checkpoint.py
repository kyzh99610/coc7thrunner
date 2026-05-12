from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_shadow_preview_readiness_checkpoint.md")


def test_shadow_preview_readiness_checkpoint_covers_required_boundaries() -> None:
    doc = DOC_PATH.read_text(encoding="utf-8")

    assert "AI Sandbox Shadow Preview Readiness Checkpoint" in doc
    assert "synthetic AiSandboxShadowMemoryEntry" in doc
    assert "AiSandboxShadowPreviewReadModelBridge" in doc
    assert "max_rounds_reached" in doc
    assert "1280x720" in doc
    assert "not_authoritative" in doc
    assert "canonical_state_mutated=false" in doc
    assert "drift warning" in doc
    assert "no actual model loop" in doc
    assert "no canonical state progression" in doc
    assert "Prototype Risk Assessment" in doc
    assert "Phase 15M" in doc
    assert "shadow preview loop prototype design" in doc
    assert "docs-only" in doc
