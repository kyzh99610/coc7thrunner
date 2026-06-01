from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from scripts.build_real_provider_manual_smoke_operator_checklist import (
    REQUIRED_ACKS,
    run as run_checklist,
)
from scripts.visual_smoke_real_provider_manual_smoke_operator_checklist import (
    run_visual_smoke,
    scan_sources,
)


class ChecklistResult:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.html_path = Path(str(payload["html_path"]))
        self.markdown_path = Path(str(payload["markdown_path"]))
        self.json_path = Path(str(payload["json_path"]))
        self.smoke_json_path = Path(str(payload["smoke_json_path"]))
        self.smoke_md_path = Path(str(payload["smoke_md_path"]))
        self.html = self.html_path.read_text(encoding="utf-8")
        self.markdown = self.markdown_path.read_text(encoding="utf-8")
        self.checklist_json = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.smoke = json.loads(self.smoke_json_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def checklist(tmp_path_factory: pytest.TempPathFactory) -> ChecklistResult:
    output_dir = tmp_path_factory.mktemp("real-provider-manual-smoke-checklist")
    result = _run_checklist(output_dir)
    assert result["code"] == 0, result["stderr"]
    return ChecklistResult(json.loads(result["stdout"]))


def test_checklist_helper_creates_json_html_and_markdown(
    checklist: ChecklistResult,
) -> None:
    assert checklist.json_path.exists()
    assert checklist.html_path.exists()
    assert checklist.markdown_path.exists()


def test_checklist_helper_writes_smoke_reports(checklist: ChecklistResult) -> None:
    assert checklist.smoke_json_path.exists()
    assert checklist.smoke_md_path.exists()
    assert checklist.smoke["success"] is True
    assert checklist.smoke["source_success"] is True


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("display_locale", "zh-CN"),
        ("language_preference", "zh-CN-first"),
        ("localized_copy_profile", "zh-CN-dev-preview"),
        ("real_provider_ready", False),
        ("real_provider_smoke_ran", False),
        ("readiness_status", "not_ready_missing_endpoint"),
        ("provider_called", False),
        ("commands_are_copy_only", True),
        ("exec_bound", False),
        ("mutation_callback_bound", False),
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
def test_json_includes_required_checklist_fields(
    checklist: ChecklistResult,
    field: str,
    expected: object,
) -> None:
    assert checklist.checklist_json[field] == expected


def test_json_includes_all_three_provider_presets(checklist: ChecklistResult) -> None:
    presets = _presets_by_id(checklist)

    assert set(presets) == {
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
    }


@pytest.mark.parametrize(
    ("preset", "request_shape", "response_shape", "endpoint"),
    (
        (
            "openai-compatible-chat",
            "messages",
            "choices[0].message.content",
            "http://127.0.0.1:<PORT>/v1/chat/completions",
        ),
        (
            "ollama-generate",
            "prompt",
            "response",
            "http://127.0.0.1:<PORT>/api/generate",
        ),
        (
            "llama-cpp-completion",
            "prompt + n_predict",
            "content",
            "http://127.0.0.1:<PORT>/completion",
        ),
    ),
)
def test_provider_presets_include_expected_shapes_and_endpoint_placeholders(
    checklist: ChecklistResult,
    preset: str,
    request_shape: str,
    response_shape: str,
    endpoint: str,
) -> None:
    entry = _presets_by_id(checklist)[preset]

    assert entry["request_shape"] == request_shape
    assert entry["response_shape"] == response_shape
    assert entry["example_endpoint_placeholder"] == endpoint


@pytest.mark.parametrize(
    "preset",
    ("openai-compatible-chat", "ollama-generate", "llama-cpp-completion"),
)
def test_each_command_template_contains_required_args(
    checklist: ChecklistResult,
    preset: str,
) -> None:
    command = str(_presets_by_id(checklist)[preset]["command_template"])

    assert "scripts\\run_generated_provider_full_auto_real_provider_manual_smoke.py" in command
    assert "--base-url http://127.0.0.1:<PORT>/<ENDPOINT>" in command
    assert f"--provider-preset {preset}" in command
    assert "--display-locale zh-CN" in command
    assert "--players 2" in command
    assert "--max-rounds 1" in command
    for flag in REQUIRED_ACKS:
        assert flag in command


@pytest.mark.parametrize(
    "field",
    (
        "copy_only",
        "requires_operator_action",
    ),
)
def test_each_command_template_marks_positive_copy_only_fields(
    checklist: ChecklistResult,
    field: str,
) -> None:
    for entry in _presets_by_id(checklist).values():
        assert entry[field] is True


@pytest.mark.parametrize(
    "field",
    (
        "exec_bound",
        "mutation_callback_bound",
    ),
)
def test_each_command_template_marks_no_execution_fields(
    checklist: ChecklistResult,
    field: str,
) -> None:
    for entry in _presets_by_id(checklist).values():
        assert entry[field] is False


def test_json_includes_required_ack_list(checklist: ChecklistResult) -> None:
    required_acks = checklist.checklist_json["required_acks"]

    for flag in REQUIRED_ACKS:
        assert flag in required_acks


def test_json_includes_no_go_conditions(checklist: ChecklistResult) -> None:
    no_go = checklist.checklist_json["no_go_conditions"]

    assert "Do not guess endpoint" in no_go
    assert "Do not auto-start model" in no_go
    assert "Do not use non-localhost provider" in no_go
    assert "Do not persist raw provider body" in no_go


def test_json_includes_recommended_first_run_limits(
    checklist: ChecklistResult,
) -> None:
    recommended = checklist.checklist_json["recommended_first_run"]

    assert recommended["players"] == 2
    assert recommended["max_rounds"] == 1
    assert recommended["display_locale"] == "zh-CN"


@pytest.mark.parametrize(
    "text",
    (
        "Real-provider manual smoke operator checklist",
        "真实 provider 手动 smoke 检查清单",
        "not_ready_missing_endpoint",
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
        "http://127.0.0.1:&lt;PORT&gt;/v1/chat/completions",
        "http://127.0.0.1:&lt;PORT&gt;/api/generate",
        "http://127.0.0.1:&lt;PORT&gt;/completion",
        "--display-locale zh-CN",
        "--players 2",
        "--max-rounds 1",
        "Do not guess endpoint",
        "Do not auto-start model",
        "No process manager",
        "No retry",
        "No DB write",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires operator-provided localhost endpoint",
        "Requires provider preset",
        "Requires shim/model already running",
        "Requires operator-verified endpoint",
        "Requires raw-body-never-persisted ack",
    ),
)
def test_html_contains_required_checklist_text(
    checklist: ChecklistResult,
    text: str,
) -> None:
    assert text in checklist.html


def test_html_contains_all_required_ack_flags(checklist: ChecklistResult) -> None:
    for flag in REQUIRED_ACKS:
        assert flag in checklist.html


def test_markdown_contains_chinese_title_and_raw_body_boundary(
    checklist: ChecklistResult,
) -> None:
    assert "真实 provider 手动 smoke 检查清单" in checklist.markdown
    assert "不保存 raw provider body" in checklist.markdown


def test_visual_smoke_passes_safe_checklist(
    checklist: ChecklistResult,
    tmp_path: Path,
) -> None:
    payload = run_visual_smoke(
        html_path=checklist.html_path,
        checklist_json_path=checklist.json_path,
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
    checklist: ChecklistResult,
    marker: str,
) -> None:
    payload = scan_sources(
        html_source=checklist.html + marker,
        checklist_payload=checklist.checklist_json,
    )

    assert payload["source_success"] is False
    assert marker in payload["forbidden_marker_hits"]


def test_html_has_no_script_tag_external_js_or_remote_image(
    checklist: ChecklistResult,
) -> None:
    html = checklist.html.casefold()

    assert "<script" not in html
    assert 'src="http' not in html
    assert "src='http" not in html
    assert "<img" not in html


def test_rejects_output_traversal() -> None:
    result = _run_checklist(Path("..") / "unsafe")

    assert result["code"] == 2
    assert "traversal" in result["stderr"]


def test_rejects_data_coc_runner_db_path(tmp_path: Path) -> None:
    result = _run_checklist(tmp_path / "data" / "coc_runner.db")

    assert result["code"] == 2
    assert "Production DB path" in result["stderr"]


def test_source_has_no_provider_or_model_startup_code() -> None:
    source = _checklist_source().casefold()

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
    import_lines = "\n".join(
        line for line in _checklist_source().splitlines() if line.startswith(("import ", "from "))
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


def _run_checklist(output_dir: Path) -> dict[str, str | int]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_checklist(
        [
            "--output-dir",
            str(output_dir),
            "--skip-screenshot",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }


def _presets_by_id(checklist: ChecklistResult) -> dict[str, dict[str, object]]:
    return {
        str(entry["provider_preset"]): entry
        for entry in checklist.checklist_json["available_provider_presets"]
    }


def _checklist_source() -> str:
    return (
        Path("scripts/build_real_provider_manual_smoke_operator_checklist.py").read_text(
            encoding="utf-8"
        )
        + "\n"
        + Path("scripts/visual_smoke_real_provider_manual_smoke_operator_checklist.py").read_text(
            encoding="utf-8"
        )
    )
