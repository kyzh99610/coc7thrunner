from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from scripts.build_generated_full_auto_m0_demo_bundle import run as run_bundle
from scripts.visual_smoke_generated_full_auto_m0_demo_bundle import (
    run_visual_smoke,
    scan_sources,
)


BUNDLE_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
    "--skip-screenshot",
)


class BundleArtifacts:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.index_html = Path(str(payload["index_html_path"]))
        self.manifest_json = Path(str(payload["manifest_path"]))
        self.report_html = Path(str(payload["report_html_path"]))
        self.replay_html = Path(str(payload["replay_viewer_html_path"]))


def test_visual_smoke_passes_safe_m0_bundle_with_skip_screenshot(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    payload = _run_smoke(tmp_path, artifacts)

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert payload["screenshot_error"] == "skipped"


def test_visual_smoke_writes_json_and_markdown_report(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    payload = _run_smoke(tmp_path, artifacts)

    assert Path(str(payload["json_path"])).exists()
    assert Path(str(payload["report_path"])).exists()


def test_visual_smoke_validates_manifest_guarantees(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    payload = _run_smoke(tmp_path, artifacts)

    assert payload["manifest_violations"] == []
    assert payload["artifact_entry_count"] > 0


def test_visual_smoke_rejects_missing_required_text(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    index_source = artifacts.index_html.read_text(encoding="utf-8").replace(
        "Generated Full-Auto AI Sandbox M0 Demo",
        "",
    )
    report_source = artifacts.report_html.read_text(encoding="utf-8")
    manifest = json.loads(artifacts.manifest_json.read_text(encoding="utf-8"))

    payload = scan_sources(
        index_source=index_source,
        report_source=report_source,
        manifest=manifest,
    )

    assert payload["source_success"] is False
    assert "Generated Full-Auto AI Sandbox M0 Demo" in payload["missing_required_text"]


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
        "DB write completed",
    ),
)
def test_visual_smoke_rejects_forbidden_markers(
    tmp_path: Path,
    marker: str,
) -> None:
    artifacts = _build_bundle(tmp_path)
    index_source = artifacts.index_html.read_text(encoding="utf-8") + marker
    report_source = artifacts.report_html.read_text(encoding="utf-8")
    manifest = json.loads(artifacts.manifest_json.read_text(encoding="utf-8"))

    payload = scan_sources(
        index_source=index_source,
        report_source=report_source,
        manifest=manifest,
    )

    assert payload["source_success"] is False
    assert payload["forbidden_marker_hits"] or payload["misleading_phrase_hits"]


def test_index_report_and_viewer_have_no_script_tags(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    text = _index_report_and_viewer_text(artifacts).casefold()

    assert "<script" not in text


def test_index_report_and_viewer_have_no_external_js(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    text = _index_report_and_viewer_text(artifacts).casefold()

    assert 'src="http' not in text
    assert "src='http" not in text


def test_index_report_and_viewer_have_no_remote_images(tmp_path: Path) -> None:
    artifacts = _build_bundle(tmp_path)
    text = _index_report_and_viewer_text(artifacts).casefold()

    assert "<img" not in text
    assert 'src="http' not in text


def _build_bundle(tmp_path: Path) -> BundleArtifacts:
    output_dir = tmp_path / "phase26a"
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_bundle(
        [
            "--output-dir",
            str(output_dir),
            "--players",
            "3",
            "--max-rounds",
            "3",
            *BUNDLE_FLAGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    return BundleArtifacts(json.loads(stdout.getvalue()))


def _run_smoke(tmp_path: Path, artifacts: BundleArtifacts) -> dict[str, object]:
    return run_visual_smoke(
        index_html=artifacts.index_html,
        manifest_json=artifacts.manifest_json,
        report_html=artifacts.report_html,
        output_dir=tmp_path / "phase26b",
        skip_screenshot=True,
    )


def _index_report_and_viewer_text(artifacts: BundleArtifacts) -> str:
    return "\n".join(
        (
            artifacts.index_html.read_text(encoding="utf-8"),
            artifacts.report_html.read_text(encoding="utf-8"),
            artifacts.replay_html.read_text(encoding="utf-8"),
        )
    )
