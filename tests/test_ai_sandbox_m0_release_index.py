from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from scripts.build_ai_sandbox_m0_release_index import (
    REQUIRED_ACK_FLAGS,
    run as run_release_index,
)
from scripts.visual_smoke_ai_sandbox_m0_release_index import (
    run_visual_smoke,
    scan_sources,
)


class ReleaseIndexResult:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.html_path = Path(str(payload["html_path"]))
        self.markdown_path = Path(str(payload["markdown_path"]))
        self.json_path = Path(str(payload["json_path"]))
        self.smoke_json_path = Path(str(payload["smoke_json_path"]))
        self.smoke_md_path = Path(str(payload["smoke_md_path"]))
        self.html = self.html_path.read_text(encoding="utf-8")
        self.markdown = self.markdown_path.read_text(encoding="utf-8")
        self.release_json = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.smoke = json.loads(self.smoke_json_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def release_index(tmp_path_factory: pytest.TempPathFactory) -> ReleaseIndexResult:
    output_dir = tmp_path_factory.mktemp("ai-sandbox-m0-release-index")
    result = _run_release_index(output_dir)
    assert result["code"] == 0, result["stderr"]
    return ReleaseIndexResult(json.loads(result["stdout"]))


def test_release_index_helper_creates_json_html_and_markdown(
    release_index: ReleaseIndexResult,
) -> None:
    assert release_index.json_path.exists()
    assert release_index.html_path.exists()
    assert release_index.markdown_path.exists()


def test_release_index_helper_writes_smoke_reports(
    release_index: ReleaseIndexResult,
) -> None:
    assert release_index.smoke_json_path.exists()
    assert release_index.smoke_md_path.exists()
    assert release_index.smoke["success"] is True
    assert release_index.smoke["source_success"] is True


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("display_locale", "zh-CN"),
        ("language_preference", "zh-CN-first"),
        ("localized_copy_profile", "zh-CN-dev-preview"),
        ("m0_demo_ready", True),
        ("variant_gallery_ready", True),
        ("telemetry_diagnostics_ready", True),
        ("operator_handoff_ready", True),
        ("real_provider_checklist_ready", True),
        ("startup_plan_ready", True),
        ("real_provider_ready", False),
        ("real_provider_smoke_ran", False),
        ("provider_line_frozen", True),
        ("mock_provider", True),
        ("not_authoritative", True),
        ("db_written", False),
        ("real_provider_touched", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
        ("production_route_changed", False),
    ),
)
def test_json_includes_required_release_fields(
    release_index: ReleaseIndexResult,
    field: str,
    expected: object,
) -> None:
    assert release_index.release_json[field] == expected


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox M0 Release Index",
        "AI 沙盒 M0 本地展示包",
        "Generated Full-Auto M0 Demo",
        "Variant Gallery",
        "Replay / Observer Viewer",
        "Telemetry diagnostic gallery",
        "Operator handoff summary",
        "Real-provider manual smoke checklist",
        "Operator-gated startup plan",
        "Mock-provider cyber-cricket demo is ready",
        "Real-provider smoke is not run",
        "Provider line is frozen until endpoint + preset + full ack",
        "Artifact-only",
        "Not authoritative",
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "No behavior memory update",
        "Requires human review for handoff",
    ),
)
def test_html_contains_required_release_text(
    release_index: ReleaseIndexResult,
    text: str,
) -> None:
    assert text in release_index.html


def test_markdown_contains_chinese_title_and_handoff_boundary(
    release_index: ReleaseIndexResult,
) -> None:
    assert "AI 沙盒 M0 本地展示包" in release_index.markdown
    assert "Requires human review for handoff" in release_index.markdown


def test_release_entries_record_all_explicit_path_labels(
    release_index: ReleaseIndexResult,
) -> None:
    entries = {
        entry["entry_id"]: entry
        for entry in release_index.release_json["release_entries"]
    }

    assert entries["m0_demo"]["path_label"].endswith("generated-full-auto-m0-demo-index.html")
    assert entries["variant_gallery"]["path_label"].endswith(
        "generated-full-auto-variant-gallery-index.html"
    )
    assert entries["telemetry_diagnostics"]["path_label"].endswith(
        "cyber-cricket-telemetry-diagnostic-gallery.html"
    )
    assert entries["operator_handoff"]["path_label"].endswith(
        "ai-sandbox-operator-handoff-summary.html"
    )
    assert entries["real_provider_checklist"]["path_label"].endswith(
        "real-provider-manual-smoke-operator-checklist.html"
    )
    assert entries["startup_plan"]["path_label"].endswith(
        "local-provider-operator-gated-startup-plan.html"
    )


def test_visual_smoke_passes_safe_release_index(
    release_index: ReleaseIndexResult,
    tmp_path: Path,
) -> None:
    payload = run_visual_smoke(
        html_path=release_index.html_path,
        release_json_path=release_index.json_path,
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
    release_index: ReleaseIndexResult,
    marker: str,
) -> None:
    payload = scan_sources(
        html_source=release_index.html + marker,
        release_payload=release_index.release_json,
    )

    assert payload["source_success"] is False
    assert marker in payload["forbidden_marker_hits"]


def test_html_has_no_script_tag_external_js_or_remote_image(
    release_index: ReleaseIndexResult,
) -> None:
    html = release_index.html.casefold()

    assert "<script" not in html
    assert 'src="http' not in html
    assert "src='http" not in html
    assert "<img" not in html


def test_rejects_missing_required_ack(tmp_path: Path) -> None:
    result = _run_release_index(tmp_path, omit="--sandbox-only-ack")

    assert result["code"] == 2
    assert "--sandbox-only-ack" in result["stderr"]


def test_rejects_output_traversal() -> None:
    result = _run_release_index(Path("..") / "unsafe")

    assert result["code"] == 2
    assert "traversal" in result["stderr"]


def test_rejects_data_coc_runner_db_path(tmp_path: Path) -> None:
    result = _run_release_index(tmp_path / "data" / "coc_runner.db")

    assert result["code"] == 2
    assert "Production DB path" in result["stderr"]


def test_source_has_no_provider_or_model_startup_code() -> None:
    source = _release_source().casefold()

    for forbidden in (
        "subprocess",
        "popen",
        "start-process",
        "ollama serve",
        "llama-server",
        "from fastapi",
        "import fastapi",
        "sqlite3.connect",
        "create_engine",
    ):
        assert forbidden not in source


def test_source_has_no_db_service_review_approve_table_loop_imports() -> None:
    source = Path("scripts/build_ai_sandbox_m0_release_index.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "db",
        "database",
        "review_service",
        "approve",
        "table_loop",
        "fastapi",
        "sqlite",
        "sqlalchemy",
    ):
        assert forbidden not in import_tokens


def _run_release_index(
    output_dir: Path,
    *,
    omit: str | None = None,
) -> dict[str, str | int]:
    args = [
        "--output-dir",
        str(output_dir),
        "--m0-index",
        "build-artifacts\\local-model-baseline\\phase37b\\m0\\generated-full-auto-m0-demo-index.html",
        "--variant-gallery-index",
        "build-artifacts\\local-model-baseline\\phase37b\\gallery\\generated-full-auto-variant-gallery-index.html",
        "--telemetry-diagnostic-gallery",
        "build-artifacts\\local-model-baseline\\phase37b\\telemetry-diagnostics\\cyber-cricket-telemetry-diagnostic-gallery.html",
        "--operator-handoff-summary",
        "build-artifacts\\local-model-baseline\\phase38b\\ai-sandbox-operator-handoff-summary.html",
        "--real-provider-checklist",
        "build-artifacts\\local-model-baseline\\phase39b\\real-provider-manual-smoke-operator-checklist.html",
        "--startup-plan",
        "build-artifacts\\local-model-baseline\\phase40a-preflight\\local-provider-operator-gated-startup-plan.html",
        *REQUIRED_ACK_FLAGS.values(),
        "--skip-screenshot",
    ]
    if omit is not None:
        args.remove(omit)
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_release_index(args, stdout=stdout, stderr=stderr)
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }


def _release_source() -> str:
    return (
        Path("scripts/build_ai_sandbox_m0_release_index.py").read_text(
            encoding="utf-8"
        )
        + "\n"
        + Path("scripts/visual_smoke_ai_sandbox_m0_release_index.py").read_text(
            encoding="utf-8"
        )
    )
