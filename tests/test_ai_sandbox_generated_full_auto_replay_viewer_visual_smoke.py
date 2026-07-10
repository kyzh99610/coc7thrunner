from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.visual_smoke_generated_full_auto_replay_viewer import (
    REQUIRED_TEXTS,
    run_visual_smoke,
    scan_html_source,
)
from tests.test_ai_sandbox_generated_full_auto_replay_viewer_cli import _render_viewer


def test_visual_smoke_passes_safe_viewer_html(tmp_path: Path) -> None:
    viewer = _render_viewer(tmp_path)

    payload = run_visual_smoke(
        html_path=viewer.html_path,
        output_dir=tmp_path / "smoke",
        width=1280,
        height=720,
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert payload["screenshot_error"] == "skipped"


def test_visual_smoke_writes_json_and_markdown_report(tmp_path: Path) -> None:
    viewer = _render_viewer(tmp_path)
    output_dir = tmp_path / "smoke"

    payload = run_visual_smoke(
        html_path=viewer.html_path,
        output_dir=output_dir,
        skip_screenshot=True,
    )

    assert Path(payload["json_path"]).exists()
    assert Path(payload["report_path"]).exists()
    written = json.loads(Path(payload["json_path"]).read_text(encoding="utf-8"))
    assert written["success"] is True


def test_visual_smoke_rejects_forbidden_markers(tmp_path: Path) -> None:
    html_path = tmp_path / "unsafe.html"
    html_path.write_text(
        "\n".join(
            (
                "Generated Full-Auto Replay Viewer",
                "Cyber-cricket observer view",
                "Sandbox only",
                "Artifact-only",
                "Not authoritative",
                "No DB write",
                "No real provider",
                "No review enqueue",
                "No canonical mutation",
                "No table-loop",
                "AI KP + AI PL roster",
                "Round-by-round timeline",
                "Observer summary",
                "CoC rule cue summary",
                "Clue progression",
                "Stop reason",
                "Run fingerprint",
                "Requires human review for handoff",
                "raw_context",
            )
        ),
        encoding="utf-8",
    )

    payload = run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "smoke",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "raw_context" in payload["forbidden_marker_hits"]


@pytest.mark.parametrize(
    "explicit_negative",
    (
        '"behavior_memory_updated": false',
        "behavior_memory_updated=false",
        "behavior memory updated: false",
        "behavior memory updated=false",
        "behavior memory updated: no",
        "<dt>behavior memory updated</dt><dd>false</dd>",
    ),
)
def test_visual_smoke_allows_explicit_negative_behavior_memory_fields(
    explicit_negative: str,
) -> None:
    payload = scan_html_source(_required_html(explicit_negative))

    assert payload["source_success"] is True
    assert payload["misleading_phrase_hits"] == []


@pytest.mark.parametrize(
    "misleading_text",
    (
        "behavior memory updated",
        "behavior memory updated=true",
        "behavior memory updated: true",
        "behavior memory updated successfully",
        "behavior memory updated=false but later updated successfully",
        "some_other_field=false; behavior memory updated",
        "false - behavior memory updated",
        "behavior memory updated false",
    ),
)
def test_visual_smoke_rejects_ambiguous_or_positive_behavior_memory_claims(
    misleading_text: str,
) -> None:
    payload = scan_html_source(_required_html(misleading_text))

    assert payload["source_success"] is False
    assert "behavior memory updated" in payload["misleading_phrase_hits"]


def _required_html(extra_text: str) -> str:
    return "\n".join((*REQUIRED_TEXTS, extra_text))
