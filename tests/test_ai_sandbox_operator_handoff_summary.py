from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from scripts.build_ai_sandbox_operator_handoff_summary import run as run_handoff
from scripts.visual_smoke_ai_sandbox_operator_handoff_summary import (
    run_visual_smoke,
    scan_sources,
)


HANDOFF_FLAGS = (
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)


class HandoffResult:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.html_path = Path(str(payload["html_path"]))
        self.markdown_path = Path(str(payload["markdown_path"]))
        self.json_path = Path(str(payload["json_path"]))
        self.smoke_json_path = Path(str(payload["smoke_json_path"]))
        self.smoke_md_path = Path(str(payload["smoke_md_path"]))
        self.html = self.html_path.read_text(encoding="utf-8")
        self.markdown = self.markdown_path.read_text(encoding="utf-8")
        self.summary_json = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.smoke = json.loads(self.smoke_json_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def handoff(tmp_path_factory: pytest.TempPathFactory) -> HandoffResult:
    output_dir = tmp_path_factory.mktemp("operator-handoff-summary")
    result = _run_handoff(output_dir)
    assert result["code"] == 0, result["stderr"]
    return HandoffResult(json.loads(result["stdout"]))


def test_handoff_helper_creates_json_html_and_markdown(handoff: HandoffResult) -> None:
    assert handoff.json_path.exists()
    assert handoff.html_path.exists()
    assert handoff.markdown_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("display_locale", "zh-CN"),
        ("language_preference", "zh-CN-first"),
        ("localized_copy_profile", "zh-CN-dev-preview"),
        ("operator_highlights_ready", True),
        ("handoff_notes_ready", True),
        ("attention_items_ready", True),
        ("replay_viewer_ready", True),
        ("battle_log_ready", True),
        ("action_semantics_ready", True),
        ("readable_summary_ready", True),
        ("m0_demo_ready", True),
        ("variant_gallery_ready", True),
        ("telemetry_diagnostics_ready", True),
        ("real_provider_smoke_ran", False),
        ("real_provider_ready", False),
        ("real_provider_readiness_status", "not_ready_missing_endpoint"),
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
def test_json_includes_required_summary_fields(
    handoff: HandoffResult,
    field: str,
    expected: object,
) -> None:
    assert handoff.summary_json[field] == expected


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox Operator Handoff Summary",
        "AI 沙盒交接总览",
        "M0 demo status",
        "Variant gallery status",
        "Telemetry diagnostics status",
        "Real-provider readiness",
        "Recommended reading order",
        "建议查看顺序",
        "What is demo-ready",
        "当前可展示内容",
        "Operator replay highlights available",
        "回放高亮已可用",
        "Handoff notes available",
        "交接注意点已可用",
        "Why this is not production/canonical",
        "为什么还不能进入 production/canonical",
        "Real-provider prerequisites",
        "真实 provider 前提条件",
        "Provider line is frozen until endpoint + preset + full ack",
        "Display locale",
        "Safety boundary",
        "Mock-provider cyber-cricket demo is ready",
        "Real-provider smoke is not run",
        "Requires localhost endpoint and full operator ack",
        "Not production-ready",
        "Artifact-only",
        "Not authoritative",
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "No behavior memory update",
        "M0 demo index",
        "Replay / Observer Viewer",
        "Variant Gallery",
        "Telemetry diagnostic gallery",
        "Real-provider manual smoke checklist",
        "Operator-gated startup plan",
        "viewer_readiness_score",
        "run_quality_label",
        "not_ready_missing_endpoint",
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
    ),
)
def test_html_contains_required_handoff_text(
    handoff: HandoffResult,
    text: str,
) -> None:
    assert text in handoff.html


def test_markdown_contains_handoff_title_and_recommended_next_action(
    handoff: HandoffResult,
) -> None:
    assert "AI 沙盒交接总览" in handoff.markdown
    assert "建议查看顺序" in handoff.markdown
    assert "回放高亮已可用" in handoff.markdown
    assert "交接注意点已可用" in handoff.markdown
    assert "为什么还不能进入 production/canonical" in handoff.markdown
    assert "真实 provider 前提条件" in handoff.markdown
    assert "recommended next action" in handoff.markdown
    assert "provide localhost endpoint + provider preset + full ack" in handoff.markdown
    assert "recommended_operator_next_step" in handoff.markdown


@pytest.mark.parametrize(
    "item",
    (
        "M0 demo index",
        "Replay / Observer Viewer",
        "Variant Gallery",
        "Telemetry diagnostic gallery",
        "Real-provider manual smoke checklist",
        "Operator-gated startup plan",
    ),
)
def test_recommended_reading_order_includes_operator_entry_points(
    handoff: HandoffResult,
    item: str,
) -> None:
    assert item in handoff.summary_json["recommended_reading_order"]


def test_json_includes_not_production_reason_and_operator_next_step(
    handoff: HandoffResult,
) -> None:
    assert "not_production_reason" in handoff.summary_json
    assert "production/canonical" in handoff.summary_json["not_production_reason"]
    assert (
        handoff.summary_json["recommended_operator_next_step"]
        == "Review mock-provider artifacts; provide localhost endpoint + provider preset + full ack before real-provider smoke"
    )


def test_provider_readiness_lists_presets_and_required_inputs(
    handoff: HandoffResult,
) -> None:
    provider = handoff.summary_json["provider_readiness"]

    assert provider["current_readiness"] == "not_ready_missing_endpoint"
    assert "openai-compatible-chat" in provider["available_presets"]
    assert "ollama-generate" in provider["available_presets"]
    assert "llama-cpp-completion" in provider["available_presets"]
    assert "localhost endpoint" in provider["required_manual_smoke_inputs"]
    assert "raw body never persisted ack" in provider["required_manual_smoke_inputs"]


def test_path_labels_are_recorded_without_runtime_discovery(
    handoff: HandoffResult,
) -> None:
    assert handoff.summary_json["m0_index_path_label"].endswith("m0-index.html")
    assert handoff.summary_json["variant_gallery_index_path_label"].endswith(
        "variant-gallery.html"
    )
    assert handoff.summary_json["telemetry_diagnostic_gallery_path_label"].endswith(
        "telemetry-diagnostics.html"
    )
    assert handoff.summary_json["internal_shell_static_mock_path_label"].endswith(
        "internal-shell.html"
    )


def test_visual_smoke_passes_safe_handoff_summary(
    handoff: HandoffResult,
    tmp_path: Path,
) -> None:
    payload = run_visual_smoke(
        html_path=handoff.html_path,
        summary_json_path=handoff.json_path,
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
    handoff: HandoffResult,
    marker: str,
) -> None:
    payload = scan_sources(
        html_source=handoff.html + marker,
        summary_payload=handoff.summary_json,
    )

    assert payload["source_success"] is False
    assert marker in payload["forbidden_marker_hits"]


def test_html_has_no_script_tag_external_js_or_remote_image(
    handoff: HandoffResult,
) -> None:
    html = handoff.html.casefold()

    assert "<script" not in html
    assert 'src="http' not in html
    assert "src='http" not in html
    assert "<img" not in html


def test_rejects_missing_required_ack(tmp_path: Path) -> None:
    result = _run_handoff(tmp_path, omit="--sandbox-only-ack")

    assert result["code"] == 2
    assert "--sandbox-only-ack" in result["stderr"]


def test_rejects_output_traversal() -> None:
    result = _run_handoff(Path("..") / "unsafe")

    assert result["code"] == 2
    assert "traversal" in result["stderr"]


def test_rejects_data_coc_runner_db_path(tmp_path: Path) -> None:
    result = _run_handoff(tmp_path / "data" / "coc_runner.db")

    assert result["code"] == 2
    assert "Production DB path" in result["stderr"]


def test_source_has_no_provider_or_model_startup_code() -> None:
    source = (
        Path("scripts/build_ai_sandbox_operator_handoff_summary.py").read_text(
            encoding="utf-8"
        )
        + "\n"
        + Path("scripts/visual_smoke_ai_sandbox_operator_handoff_summary.py").read_text(
            encoding="utf-8"
        )
    ).casefold()

    for forbidden in (
        "subprocess",
        "popen",
        "start-process",
        "ollama serve",
        "llama.cpp",
        "from fastapi",
        "import fastapi",
        "sqlite3.connect",
        "create_engine",
    ):
        assert forbidden not in source


def test_source_has_no_db_service_review_approve_table_loop_imports() -> None:
    source = Path("scripts/build_ai_sandbox_operator_handoff_summary.py").read_text(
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


def _run_handoff(
    output_dir: Path,
    *,
    omit: str | None = None,
) -> dict[str, str | int]:
    args = [
        "--output-dir",
        str(output_dir),
        "--m0-index",
        "build-artifacts\\local-model-baseline\\phase37b\\m0\\m0-index.html",
        "--variant-gallery-index",
        "build-artifacts\\local-model-baseline\\phase37b\\gallery\\variant-gallery.html",
        "--telemetry-diagnostic-gallery",
        "build-artifacts\\local-model-baseline\\phase37b\\telemetry\\telemetry-diagnostics.html",
        "--internal-shell-static",
        "build-artifacts\\local-model-baseline\\phase36f\\internal-shell\\internal-shell.html",
        *HANDOFF_FLAGS,
    ]
    if omit is not None:
        args.remove(omit)
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_handoff(args, stdout=stdout, stderr=stderr)
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }
