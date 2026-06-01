from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from scripts.build_cyber_cricket_telemetry_diagnostic_gallery import run as run_gallery
from scripts.visual_smoke_cyber_cricket_telemetry_diagnostic_gallery import (
    run_visual_smoke,
    scan_sources,
)


class GalleryResult:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.html_path = Path(str(payload["html_path"]))
        self.markdown_path = Path(str(payload["markdown_path"]))
        self.json_path = Path(str(payload["json_path"]))
        self.smoke_json_path = Path(str(payload["smoke_json_path"]))
        self.smoke_md_path = Path(str(payload["smoke_md_path"]))
        self.html = self.html_path.read_text(encoding="utf-8")
        self.markdown = self.markdown_path.read_text(encoding="utf-8")
        self.gallery_json = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.smoke = json.loads(self.smoke_json_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def gallery(tmp_path_factory: pytest.TempPathFactory) -> GalleryResult:
    output_dir = tmp_path_factory.mktemp("telemetry-diagnostic-gallery")
    stdout = io.StringIO()
    code = run_gallery(
        [
            "--output-dir",
            str(output_dir),
            "--skip-screenshot",
        ],
        stdout=stdout,
    )
    assert code == 0
    return GalleryResult(json.loads(stdout.getvalue()))


def test_diagnostic_gallery_helper_creates_json_html_and_markdown(
    gallery: GalleryResult,
) -> None:
    assert gallery.json_path.exists()
    assert gallery.html_path.exists()
    assert gallery.markdown_path.exists()


@pytest.mark.parametrize(
    "label",
    (
        "demo-ready",
        "needs-more-clues",
        "stopped-for-adjudication",
        "needs-more-player-action",
    ),
)
def test_gallery_json_includes_expected_cases(
    gallery: GalleryResult,
    label: str,
) -> None:
    labels = {case["run_quality_label"] for case in gallery.gallery_json["cases"]}

    assert label in labels


def test_demo_ready_score_is_highest(gallery: GalleryResult) -> None:
    scores = {
        case["run_quality_label"]: case["viewer_readiness_score"]
        for case in gallery.gallery_json["cases"]
    }

    assert scores["demo-ready"] == max(scores.values())
    assert scores["needs-more-clues"] < scores["demo-ready"]
    assert scores["stopped-for-adjudication"] < scores["demo-ready"]
    assert scores["needs-more-player-action"] < scores["demo-ready"]


def test_each_case_includes_zh_label(gallery: GalleryResult) -> None:
    assert all(case["run_quality_label_zh"] for case in gallery.gallery_json["cases"])


@pytest.mark.parametrize(
    "required_text",
    (
        "Cyber-cricket telemetry diagnostic gallery",
        "塞博斗蛐蛐可看性诊断",
        "viewer_readiness_score",
        "run_quality_label",
        "viewer_readiness_explanation",
        "quality_label_reason",
        "recommended_operator_attention",
        "可看性说明",
        "质量标签原因",
        "建议关注点",
        "时间线可回放",
        "线索推进充足",
        "需要补充线索",
        "demo-ready",
        "needs-more-clues",
        "stopped-for-adjudication",
        "needs-more-player-action",
        "需要更多线索",
        "需要 Keeper 裁定",
        "需要更多玩家行动",
        "塞博斗蛐蛐可看性指标",
        "非权威状态",
        "不写 DB",
        "不入队 review",
        "不修改 canonical state",
        "不调用 table-loop",
    ),
)
def test_gallery_html_contains_required_text(
    gallery: GalleryResult,
    required_text: str,
) -> None:
    assert required_text in gallery.html


@pytest.mark.parametrize(
    "required_text",
    (
        "demo-ready",
        "needs-more-clues",
        "stopped-for-adjudication",
        "needs-more-player-action",
    ),
)
def test_gallery_markdown_contains_all_labels(
    gallery: GalleryResult,
    required_text: str,
) -> None:
    assert required_text in gallery.markdown


@pytest.mark.parametrize(
    ("label", "expected"),
    (
        ("demo-ready", "Replayable timeline"),
        ("needs-more-clues", "weak or missing"),
        ("stopped-for-adjudication", "Keeper adjudication"),
        ("needs-more-player-action", "Player action"),
    ),
)
def test_diagnostic_gallery_contains_explanations(
    gallery: GalleryResult,
    label: str,
    expected: str,
) -> None:
    case = next(case for case in gallery.gallery_json["cases"] if case["run_quality_label"] == label)

    assert expected in case["viewer_readiness_explanation"]
    assert case["quality_label_reason"]
    assert case["recommended_operator_attention"]
    assert expected in gallery.html or expected in gallery.markdown


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("not_authoritative", True),
        ("canonical_state_mutated", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_gallery_preserves_non_authoritative_boundaries(
    gallery: GalleryResult,
    field: str,
    expected: object,
) -> None:
    assert gallery.gallery_json[field] == expected
    assert all(case[field] == expected for case in gallery.gallery_json["cases"])


def test_visual_smoke_passes_safe_gallery(gallery: GalleryResult, tmp_path: Path) -> None:
    payload = run_visual_smoke(
        index_html=gallery.html_path,
        gallery_json=gallery.json_path,
        output_dir=tmp_path / "smoke",
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert Path(str(payload["json_path"])).exists()
    assert Path(str(payload["report_path"])).exists()


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "enqueue_review",
        "canonical_progression",
    ),
)
def test_visual_smoke_rejects_forbidden_markers(
    gallery: GalleryResult,
    marker: str,
) -> None:
    payload = scan_sources(
        index_source=gallery.html + marker,
        gallery_payload=gallery.gallery_json,
    )

    assert payload["source_success"] is False
    assert marker in payload["forbidden_marker_hits"]


def test_html_has_no_script_tag_external_js_or_remote_image(gallery: GalleryResult) -> None:
    html = gallery.html.casefold()

    assert "<script" not in html
    assert 'src="http' not in html
    assert "src='http" not in html
    assert "<img" not in html


def test_visual_smoke_rejects_script_and_remote_asset(gallery: GalleryResult) -> None:
    payload = scan_sources(
        index_source=gallery.html + '<script src="https://example.com/x.js"></script>',
        gallery_payload=gallery.gallery_json,
    )

    assert payload["source_success"] is False
    assert "<script" in payload["external_asset_hits"]
    assert ' src="http' in payload["external_asset_hits"]


def test_source_has_no_provider_or_db_startup_imports() -> None:
    source = (
        Path("scripts/build_cyber_cricket_telemetry_diagnostic_gallery.py").read_text(
            encoding="utf-8"
        )
        + "\n"
        + Path(
            "scripts/visual_smoke_cyber_cricket_telemetry_diagnostic_gallery.py"
        ).read_text(encoding="utf-8")
    ).casefold()

    for forbidden in (
        "subprocess",
        "popen",
        "from fastapi",
        "import fastapi",
        "ollama serve",
        "llama.cpp",
        "sqlite3.connect",
        "create_engine",
        "review_service",
        "approve_action(",
    ):
        assert forbidden not in source
