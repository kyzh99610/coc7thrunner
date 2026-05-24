from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_artifact_discovery_runtime_design.md")


def test_artifact_discovery_runtime_design_contains_required_boundary_copy() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    for required in (
        "AI Sandbox Artifact Discovery Runtime Design",
        "docs/design-only",
        "explicit source roots",
        "read-only discovery",
        "tmp_path",
        "path traversal",
        "metadata-only",
        "no DB/index",
        "no watcher",
        "not-source-of-truth",
        "not-authoritative",
        "Phase 23B",
        "artifact discovery runtime scaffold",
        "no production artifact roots",
    ):
        assert required in text
