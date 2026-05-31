from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_sample_artifact_browser_view_model,
)
from coc_runner.application.ai_sandbox_display_locale import (
    build_display_locale_metadata,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.application.ai_sandbox_internal_shell_view_model_adapter import (
    AiSandboxInternalShellViewModelAdapter,
)
from coc_runner.api.routes.ai_sandbox_internal_shell import (
    render_ai_sandbox_internal_shell_html,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher import (
    run_ai_sandbox_generated_full_auto_m0_launcher,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    render_replay_viewer_html,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    render_generated_provider_full_auto_report_html,
)
from coc_runner.cli.ai_sandbox_internal_shell_static_mock import (
    render_internal_shell_static_mock_html,
)
from scripts.build_generated_full_auto_variant_gallery import run as run_variant_gallery


PREVIEW_FLAGS = (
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

LAUNCHER_FLAGS = (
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


@pytest.fixture(scope="module")
def preview_artifacts(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    output_dir = tmp_path_factory.mktemp("display-locale-preview")
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_preview(
        (
            "--sample",
            "generated-fog-hotel-full-auto",
            "--players",
            "3",
            "--max-rounds",
            "2",
            "--output-dir",
            str(output_dir),
            *PREVIEW_FLAGS,
        ),
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    payload = json.loads((output_dir / "generated-provider-full-auto-run.json").read_text(encoding="utf-8"))
    return {
        "payload": payload,
        "preview_markdown": (output_dir / "generated-provider-full-auto-preview.md").read_text(
            encoding="utf-8"
        ),
        "summary_markdown": (output_dir / "generated-provider-full-auto-run-summary.md").read_text(
            encoding="utf-8"
        ),
    }


@pytest.fixture(scope="module")
def launcher_artifacts(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    output_dir = tmp_path_factory.mktemp("display-locale-launcher")
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_m0_launcher(
        (
            "--output-dir",
            str(output_dir),
            "--players",
            "3",
            "--max-rounds",
            "2",
            *LAUNCHER_FLAGS,
        ),
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    return {
        "status_json": json.loads(
            (output_dir / "generated-full-auto-m0-launcher-status.json").read_text(
                encoding="utf-8"
            )
        ),
        "status_markdown": (
            output_dir / "generated-full-auto-m0-launcher-status.md"
        ).read_text(encoding="utf-8"),
        "manifest": json.loads(
            (output_dir / "generated-full-auto-m0-demo-manifest.json").read_text(
                encoding="utf-8"
            )
        ),
        "index_html": (
            output_dir / "generated-full-auto-m0-demo-index.html"
        ).read_text(encoding="utf-8"),
    }


@pytest.fixture(scope="module")
def gallery_artifacts(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    output_dir = tmp_path_factory.mktemp("display-locale-gallery")
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_variant_gallery(
        (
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
            *LAUNCHER_FLAGS,
        ),
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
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


def test_default_display_locale_is_zh_cn() -> None:
    metadata = build_display_locale_metadata()

    assert metadata.display_locale == "zh-CN"
    assert metadata.language_preference == "zh-CN-first"
    assert metadata.localized_copy_profile == "zh-CN-dev-preview"


def test_display_locale_helper_rejects_unsupported_locale() -> None:
    with pytest.raises(ValueError, match="unsupported display locale"):
        validate_display_locale("en-US")


def test_preview_json_includes_display_locale_metadata(
    preview_artifacts: dict[str, object],
) -> None:
    payload = preview_artifacts["payload"]

    assert isinstance(payload, dict)
    assert payload["display_locale"] == "zh-CN"
    assert payload["language_preference"] == "zh-CN-first"
    assert payload["localized_copy_profile"] == "zh-CN-dev-preview"


def test_preview_markdown_contains_display_locale(
    preview_artifacts: dict[str, object],
) -> None:
    assert "display_locale=zh-CN" in str(preview_artifacts["preview_markdown"])


def test_report_html_contains_display_locale_and_zh_copy(
    preview_artifacts: dict[str, object],
) -> None:
    html = render_generated_provider_full_auto_report_html(
        run_payload=preview_artifacts["payload"],
        preview_markdown=str(preview_artifacts["preview_markdown"]),
        summary_markdown=str(preview_artifacts["summary_markdown"]),
    )

    assert "display_locale=zh-CN" in html
    assert "AI 沙盒" in html


def test_replay_viewer_contains_display_locale_and_zh_copy(
    preview_artifacts: dict[str, object],
) -> None:
    html = render_replay_viewer_html(
        run_payload=preview_artifacts["payload"],
        preview_markdown=str(preview_artifacts["preview_markdown"]),
        summary_markdown=str(preview_artifacts["summary_markdown"]),
    )

    assert "display_locale=zh-CN" in html
    assert "回放 / 观察者视图" in html


def test_m0_launcher_status_includes_display_locale(
    launcher_artifacts: dict[str, object],
) -> None:
    status = launcher_artifacts["status_json"]

    assert isinstance(status, dict)
    assert status["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in str(launcher_artifacts["status_markdown"])


def test_m0_bundle_manifest_and_index_include_display_locale(
    launcher_artifacts: dict[str, object],
) -> None:
    manifest = launcher_artifacts["manifest"]

    assert isinstance(manifest, dict)
    assert manifest["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in str(launcher_artifacts["index_html"])


def test_variant_gallery_manifest_and_index_include_display_locale(
    gallery_artifacts: dict[str, object],
) -> None:
    manifest = gallery_artifacts["manifest"]

    assert isinstance(manifest, dict)
    assert manifest["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in str(gallery_artifacts["index_html"])


def test_internal_shell_props_include_display_locale_metadata() -> None:
    props = AiSandboxInternalShellViewModelAdapter().adapt(
        build_sample_artifact_browser_view_model()
    )
    payload = props.to_payload()
    card_text = " ".join(payload["m0_demo_cards"][0]["capabilities"])

    assert payload["metadata"]["display_locale"] == "zh-CN"
    assert "display_locale=zh-CN" in card_text


def test_static_mock_and_route_include_display_locale_metadata() -> None:
    view = build_sample_artifact_browser_view_model()
    props = AiSandboxInternalShellViewModelAdapter().adapt(view)
    static_html = render_internal_shell_static_mock_html(view)
    route_html = render_ai_sandbox_internal_shell_html(props)

    assert "display_locale=zh-CN" in static_html
    assert "language_preference=zh-CN-first" in static_html
    assert "display_locale=zh-CN" in route_html
    assert "language_preference=zh-CN-first" in route_html


def test_english_technical_fields_and_zh_copy_are_preserved(
    preview_artifacts: dict[str, object],
    gallery_artifacts: dict[str, object],
) -> None:
    combined = "\n".join(
        (
            json.dumps(preview_artifacts["payload"], ensure_ascii=False, sort_keys=True),
            str(preview_artifacts["preview_markdown"]),
            str(gallery_artifacts["index_html"]),
            render_internal_shell_static_mock_html(
                build_sample_artifact_browser_view_model()
            ),
        )
    )

    for text in (
        "mock_provider",
        "not_authoritative",
        "canonical_state_mutated=false",
        "provider_preset",
        "variant_fingerprint",
        "AI 沙盒",
        "回放 / 观察者视图",
        "变体画廊",
    ):
        assert text in combined


def test_display_locale_payload_shape() -> None:
    assert display_locale_payload() == {
        "display_locale": "zh-CN",
        "language_preference": "zh-CN-first",
        "localized_copy_profile": "zh-CN-dev-preview",
    }
