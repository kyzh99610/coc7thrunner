from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_artifact_discovery_pipeline_readiness_checkpoint.md")


def test_artifact_discovery_pipeline_readiness_checkpoint_contains_required_copy() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    for required in (
        "AI Sandbox Artifact Discovery Pipeline Readiness Checkpoint",
        "artifact discovery contract",
        "static discovery fixtures",
        "discovery result to browser view-model adapter",
        "discovery-derived internal shell static mock",
        "visual/source smoke",
        "explicit target HTML only",
        "filesystem scan: no",
        "runtime artifact discovery",
        "Phase 23A",
        "artifact discovery runtime design",
        "docs/design-only",
        "no review enqueue",
        "no canonical mutation",
    ):
        assert required in text
