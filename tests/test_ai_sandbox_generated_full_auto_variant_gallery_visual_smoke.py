from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from scripts.build_generated_full_auto_variant_gallery import run as run_gallery
from scripts.visual_smoke_generated_full_auto_variant_gallery import (
    run_visual_smoke,
    scan_sources,
)


GALLERY_FLAGS = (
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


class GalleryArtifacts:
    def __init__(self, payload: dict[str, object]) -> None:
        self.index_html = Path(str(payload["index_html_path"]))
        self.manifest_json = Path(str(payload["manifest_path"]))


@pytest.fixture(scope="module")
def gallery_artifacts(tmp_path_factory: pytest.TempPathFactory) -> GalleryArtifacts:
    output_dir = tmp_path_factory.mktemp("phase28b-gallery-smoke")
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_gallery(
        [
            "--output-dir",
            str(output_dir),
            "--variant",
            "fog-hotel:seed-fog-1",
            "--variant",
            "locked-museum:vault-5",
            "--variant",
            "midnight-train:rail-13",
            "--players",
            "3",
            "--max-rounds",
            "2",
            *GALLERY_FLAGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    return GalleryArtifacts(json.loads(stdout.getvalue()))


def test_visual_smoke_passes_safe_gallery_with_skip_screenshot(
    tmp_path: Path,
    gallery_artifacts: GalleryArtifacts,
) -> None:
    payload = _run_smoke(tmp_path, gallery_artifacts)

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert payload["screenshot_error"] == "skipped"


def test_visual_smoke_writes_json_and_markdown_report(
    tmp_path: Path,
    gallery_artifacts: GalleryArtifacts,
) -> None:
    payload = _run_smoke(tmp_path, gallery_artifacts)

    assert Path(str(payload["json_path"])).exists()
    assert Path(str(payload["report_path"])).exists()


def test_visual_smoke_validates_manifest_guarantees(
    tmp_path: Path,
    gallery_artifacts: GalleryArtifacts,
) -> None:
    payload = _run_smoke(tmp_path, gallery_artifacts)

    assert payload["manifest_violations"] == []
    assert payload["variant_count"] == 3


def test_visual_smoke_rejects_missing_required_text(
    gallery_artifacts: GalleryArtifacts,
) -> None:
    index_source = gallery_artifacts.index_html.read_text(encoding="utf-8").replace(
        "Generated Full-Auto Variant Gallery",
        "",
    )
    manifest = json.loads(gallery_artifacts.manifest_json.read_text(encoding="utf-8"))
    payload = scan_sources(index_source=index_source, manifest=manifest)

    assert payload["source_success"] is False
    assert "Generated Full-Auto Variant Gallery" in payload["missing_required_text"]


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "enqueue_review",
        "table_loop",
        "canonical_progression",
    ),
)
def test_visual_smoke_rejects_forbidden_markers(
    gallery_artifacts: GalleryArtifacts,
    marker: str,
) -> None:
    index_source = gallery_artifacts.index_html.read_text(encoding="utf-8") + marker
    manifest = json.loads(gallery_artifacts.manifest_json.read_text(encoding="utf-8"))
    payload = scan_sources(index_source=index_source, manifest=manifest)

    assert payload["source_success"] is False
    assert marker in payload["forbidden_marker_hits"]


def test_visual_smoke_rejects_script_tags(gallery_artifacts: GalleryArtifacts) -> None:
    index_source = gallery_artifacts.index_html.read_text(encoding="utf-8") + "<script>"
    manifest = json.loads(gallery_artifacts.manifest_json.read_text(encoding="utf-8"))
    payload = scan_sources(index_source=index_source, manifest=manifest)

    assert payload["source_success"] is False
    assert "<script" in payload["external_asset_hits"]


def test_visual_smoke_rejects_remote_images(gallery_artifacts: GalleryArtifacts) -> None:
    index_source = (
        gallery_artifacts.index_html.read_text(encoding="utf-8")
        + '<img src="https://example.com/x.png">'
    )
    manifest = json.loads(gallery_artifacts.manifest_json.read_text(encoding="utf-8"))
    payload = scan_sources(index_source=index_source, manifest=manifest)

    assert payload["source_success"] is False
    assert ' src="http' in payload["external_asset_hits"]


@pytest.mark.parametrize(
    "misleading_text",
    (
        "behavior memory updated",
        "behavior memory updated=true",
        "behavior memory updated successfully",
        "behavior memory updated=false but later updated successfully",
        "some_other_field=false; behavior memory updated",
    ),
)
def test_gallery_visual_smoke_rejects_behavior_memory_false_bypasses(
    gallery_artifacts: GalleryArtifacts,
    misleading_text: str,
) -> None:
    index_source = (
        gallery_artifacts.index_html.read_text(encoding="utf-8")
        + "\n"
        + misleading_text
    )
    manifest = json.loads(gallery_artifacts.manifest_json.read_text(encoding="utf-8"))
    payload = scan_sources(index_source=index_source, manifest=manifest)

    assert payload["source_success"] is False
    assert "behavior memory updated" in payload["misleading_phrase_hits"]


def _run_smoke(
    tmp_path: Path,
    gallery_artifacts: GalleryArtifacts,
) -> dict[str, object]:
    return run_visual_smoke(
        index_html=gallery_artifacts.index_html,
        manifest_json=gallery_artifacts.manifest_json,
        output_dir=tmp_path / "phase28b-smoke",
        skip_screenshot=True,
    )
