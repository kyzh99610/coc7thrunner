from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_display_locale import (
    SUPPORTED_DISPLAY_LOCALES,
    build_display_locale_metadata,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher import (
    run_ai_sandbox_generated_full_auto_m0_launcher,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from scripts.build_generated_full_auto_m0_demo_bundle import run as run_m0_bundle
from scripts.build_generated_full_auto_variant_gallery import run as run_variant_gallery


BOUNDARY_FLAGS = (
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
)

LAUNCHER_FLAGS = (*BOUNDARY_FLAGS, "--skip-screenshot")


@pytest.fixture(scope="module")
def explicit_preview(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    output_dir = tmp_path_factory.mktemp("display-locale-explicit-preview")
    result = _run_preview(output_dir, display_locale="zh-CN")
    assert result["code"] == 0, result["stderr"]
    return _preview_artifacts(output_dir)


@pytest.fixture(scope="module")
def explicit_launcher(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    output_dir = tmp_path_factory.mktemp("display-locale-explicit-launcher")
    result = _run_launcher(output_dir, display_locale="zh-CN")
    assert result["code"] == 0, result["stderr"]
    return _launcher_artifacts(output_dir)


@pytest.fixture(scope="module")
def explicit_bundle(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    output_dir = tmp_path_factory.mktemp("display-locale-explicit-bundle")
    result = _run_bundle(output_dir, display_locale="zh-CN")
    assert result["code"] == 0, result["stderr"]
    return _bundle_artifacts(output_dir)


@pytest.fixture(scope="module")
def explicit_gallery(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    output_dir = tmp_path_factory.mktemp("display-locale-explicit-gallery")
    result = _run_gallery(output_dir, display_locale="zh-CN")
    assert result["code"] == 0, result["stderr"]
    return _gallery_artifacts(output_dir)


def test_display_locale_allowlist_contains_zh_cn() -> None:
    assert SUPPORTED_DISPLAY_LOCALES == ("zh-CN",)


def test_default_display_locale_is_zh_cn() -> None:
    metadata = build_display_locale_metadata()

    assert metadata.display_locale == "zh-CN"
    assert metadata.language_preference == "zh-CN-first"
    assert metadata.localized_copy_profile == "zh-CN-dev-preview"


def test_explicit_zh_cn_validates() -> None:
    assert validate_display_locale("zh-CN") == "zh-CN"


@pytest.mark.parametrize("display_locale", ("en-US", "ja-JP", "", "../zh-CN", "zh-CN/../../x"))
def test_unsupported_display_locale_is_rejected(display_locale: str) -> None:
    with pytest.raises(ValueError, match="unsupported display locale"):
        validate_display_locale(display_locale)


def test_generated_preview_cli_accepts_explicit_display_locale(
    explicit_preview: dict[str, Any],
) -> None:
    assert explicit_preview["run_json"]["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in explicit_preview["preview_md"]


def test_generated_preview_cli_rejects_unsupported_display_locale(tmp_path: Path) -> None:
    output_dir = tmp_path / "preview-unsupported"
    result = _run_preview(output_dir, display_locale="en-US")

    assert result["code"] == 2
    assert "--display-locale" in result["stderr"]
    assert not (output_dir / "generated-provider-full-auto-run.json").exists()


def test_m0_launcher_accepts_explicit_display_locale(
    explicit_launcher: dict[str, Any],
) -> None:
    assert explicit_launcher["status"]["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in explicit_launcher["status_md"]


def test_m0_launcher_rejects_unsupported_display_locale(tmp_path: Path) -> None:
    output_dir = tmp_path / "launcher-unsupported"
    result = _run_launcher(output_dir, display_locale="en-US")

    assert result["code"] == 2
    assert "--display-locale" in result["stderr"]
    assert not (output_dir / "generated-full-auto-m0-launcher-status.json").exists()


def test_m0_bundle_helper_accepts_explicit_display_locale(
    explicit_bundle: dict[str, Any],
) -> None:
    assert explicit_bundle["manifest"]["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in explicit_bundle["index_html"]


def test_m0_bundle_helper_rejects_unsupported_display_locale(tmp_path: Path) -> None:
    output_dir = tmp_path / "bundle-unsupported"
    result = _run_bundle(output_dir, display_locale="en-US")

    assert result["code"] == 2
    assert "--display-locale" in result["stderr"]
    assert not (output_dir / "generated-full-auto-m0-demo-manifest.json").exists()


def test_variant_gallery_helper_accepts_explicit_display_locale(
    explicit_gallery: dict[str, Any],
) -> None:
    assert explicit_gallery["manifest"]["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in explicit_gallery["index_html"]


def test_variant_gallery_helper_rejects_unsupported_display_locale(tmp_path: Path) -> None:
    output_dir = tmp_path / "gallery-unsupported"
    result = _run_gallery(output_dir, display_locale="en-US")

    assert result["code"] == 2
    assert "--display-locale" in result["stderr"]
    assert not (output_dir / "generated-full-auto-variant-gallery-manifest.json").exists()


def test_report_and_replay_preserve_explicit_display_locale(
    explicit_bundle: dict[str, Any],
) -> None:
    assert "display_locale=zh-CN" in explicit_bundle["report_html"]
    assert "display_locale=zh-CN" in explicit_bundle["replay_html"]
    assert "AI 沙盒" in explicit_bundle["report_html"]
    assert "回放 / 观察者视图" in explicit_bundle["replay_html"]


def test_explicit_and_default_locale_produce_same_profile() -> None:
    assert display_locale_payload("zh-CN") == display_locale_payload()


def test_zh_cn_copy_remains_present(
    explicit_bundle: dict[str, Any],
    explicit_gallery: dict[str, Any],
) -> None:
    combined = "\n".join(
        (
            explicit_bundle["report_html"],
            explicit_bundle["replay_html"],
            explicit_bundle["index_html"],
            explicit_gallery["index_html"],
        )
    )

    for required_text in (
        "AI 沙盒",
        "自动生成剧本",
        "回放 / 观察者视图",
        "全自动 M0 塞博斗蛐蛐 Demo",
        "变体画廊",
    ):
        assert required_text in combined


def test_english_technical_fields_remain_present(
    explicit_preview: dict[str, Any],
    explicit_bundle: dict[str, Any],
    explicit_gallery: dict[str, Any],
) -> None:
    combined = "\n".join(
        (
            json.dumps(explicit_preview["run_json"], ensure_ascii=False, sort_keys=True),
            explicit_bundle["index_html"],
            explicit_gallery["index_html"],
        )
    )

    for required_text in (
        "mock_provider",
        "not_authoritative",
        "canonical_state_mutated=false",
        "provider_preset",
        "variant_fingerprint",
    ):
        assert required_text in combined


@pytest.mark.parametrize(
    "forbidden_marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_forbidden_markers_absent_from_public_locale_artifacts(
    explicit_preview: dict[str, Any],
    explicit_bundle: dict[str, Any],
    explicit_gallery: dict[str, Any],
    forbidden_marker: str,
) -> None:
    combined = "\n".join(
        (
            json.dumps(explicit_preview["run_json"], ensure_ascii=False, sort_keys=True),
            explicit_preview["preview_md"],
            explicit_bundle["artifact_text"],
            explicit_gallery["index_html"],
            json.dumps(explicit_gallery["manifest"], ensure_ascii=False, sort_keys=True),
        )
    )

    assert forbidden_marker not in combined


def _run_preview(output_dir: Path, *, display_locale: str) -> dict[str, Any]:
    return _run_cli(
        run_ai_sandbox_generated_provider_full_auto_preview,
        (
            "--sample",
            "generated-fog-hotel-full-auto",
            "--display-locale",
            display_locale,
            "--players",
            "3",
            "--max-rounds",
            "2",
            "--output-dir",
            str(output_dir),
            *BOUNDARY_FLAGS,
        ),
    )


def _run_launcher(output_dir: Path, *, display_locale: str) -> dict[str, Any]:
    return _run_cli(
        run_ai_sandbox_generated_full_auto_m0_launcher,
        (
            "--output-dir",
            str(output_dir),
            "--display-locale",
            display_locale,
            "--players",
            "3",
            "--max-rounds",
            "2",
            *LAUNCHER_FLAGS,
        ),
    )


def _run_bundle(output_dir: Path, *, display_locale: str) -> dict[str, Any]:
    return _run_cli(
        run_m0_bundle,
        (
            "--output-dir",
            str(output_dir),
            "--display-locale",
            display_locale,
            "--players",
            "3",
            "--max-rounds",
            "2",
            *LAUNCHER_FLAGS,
        ),
    )


def _run_gallery(output_dir: Path, *, display_locale: str) -> dict[str, Any]:
    return _run_cli(
        run_variant_gallery,
        (
            "--output-dir",
            str(output_dir),
            "--display-locale",
            display_locale,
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
            *LAUNCHER_FLAGS,
        ),
    )


def _run_cli(callable_: Any, argv: tuple[str, ...]) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = callable_(argv, stdout=stdout, stderr=stderr)
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }


def _preview_artifacts(output_dir: Path) -> dict[str, Any]:
    return {
        "run_json": json.loads(
            (output_dir / "generated-provider-full-auto-run.json").read_text(
                encoding="utf-8"
            )
        ),
        "preview_md": (output_dir / "generated-provider-full-auto-preview.md").read_text(
            encoding="utf-8"
        ),
    }


def _launcher_artifacts(output_dir: Path) -> dict[str, Any]:
    return {
        "status": json.loads(
            (output_dir / "generated-full-auto-m0-launcher-status.json").read_text(
                encoding="utf-8"
            )
        ),
        "status_md": (
            output_dir / "generated-full-auto-m0-launcher-status.md"
        ).read_text(encoding="utf-8"),
    }


def _bundle_artifacts(output_dir: Path) -> dict[str, Any]:
    text_paths = (
        "generated-provider-full-auto-run.json",
        "generated-provider-full-auto-preview.md",
        "generated-provider-full-auto-run-summary.md",
        "generated-provider-full-auto-report.html",
        "generated-full-auto-replay-viewer.html",
        "generated-full-auto-replay-viewer.md",
        "generated-full-auto-m0-demo-index.html",
        "generated-full-auto-m0-demo-index.md",
        "generated-full-auto-m0-demo-manifest.json",
    )
    return {
        "manifest": json.loads(
            (output_dir / "generated-full-auto-m0-demo-manifest.json").read_text(
                encoding="utf-8"
            )
        ),
        "index_html": (output_dir / "generated-full-auto-m0-demo-index.html").read_text(
            encoding="utf-8"
        ),
        "report_html": (output_dir / "generated-provider-full-auto-report.html").read_text(
            encoding="utf-8"
        ),
        "replay_html": (output_dir / "generated-full-auto-replay-viewer.html").read_text(
            encoding="utf-8"
        ),
        "artifact_text": "\n".join(
            (output_dir / path).read_text(encoding="utf-8")
            for path in text_paths
        ),
    }


def _gallery_artifacts(output_dir: Path) -> dict[str, Any]:
    return {
        "manifest": json.loads(
            (output_dir / "generated-full-auto-variant-gallery-manifest.json").read_text(
                encoding="utf-8"
            )
        ),
        "index_html": (
            output_dir / "generated-full-auto-variant-gallery-index.html"
        ).read_text(encoding="utf-8"),
    }
