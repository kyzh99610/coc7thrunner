from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.run_generated_provider_full_auto_provider_preset_fake_server_matrix import (
    MISSING_RESPONSE_FIELD_MODE,
    UNSAFE_RESPONSE_MODE,
    run,
    run_provider_preset_fake_server_matrix,
    run_single_preset_fake_server_smoke,
)


EXPECTED_PRESETS = (
    "openai-compatible-chat",
    "ollama-generate",
    "llama-cpp-completion",
)

EXPECTED_REQUEST_SHAPES = {
    "openai-compatible-chat": "openai-compatible-chat.messages",
    "ollama-generate": "ollama-generate.prompt",
    "llama-cpp-completion": "llama-cpp-completion.prompt",
}

EXPECTED_RESPONSE_SHAPES = {
    "openai-compatible-chat": "openai-compatible-chat.choices[0].message.content",
    "ollama-generate": "ollama-generate.response",
    "llama-cpp-completion": "llama-cpp-completion.content",
}


class MatrixResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.json_path = Path(str(payload["matrix_json_path"]))
        self.md_path = Path(str(payload["matrix_md_path"]))
        self.matrix_json = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.markdown = self.md_path.read_text(encoding="utf-8")
        self.entries = {
            str(entry["provider_preset"]): entry
            for entry in self.matrix_json["entries"]
        }

    @property
    def artifact_text(self) -> str:
        return "\n".join(
            (
                json.dumps(self.matrix_json, ensure_ascii=False, sort_keys=True),
                self.markdown,
            )
        )


def test_matrix_helper_runs_all_three_presets(tmp_path: Path) -> None:
    result = _run_matrix(tmp_path)

    assert result.payload["ok"] is True
    assert result.matrix_json["presets_tested"] == list(EXPECTED_PRESETS)
    assert set(result.entries) == set(EXPECTED_PRESETS)


def test_matrix_cli_writes_json_stdout(tmp_path: Path) -> None:
    stdout = io.StringIO()
    code = run(
        [
            "--output-dir",
            str(tmp_path / "phase29b"),
            "--players",
            "2",
            "--max-rounds",
            "1",
        ],
        stdout=stdout,
    )

    payload = json.loads(stdout.getvalue())
    assert code == 0
    assert payload["ok"] is True
    assert payload["only_fake_http_server_touched"] is True


def test_matrix_artifacts_are_written(tmp_path: Path) -> None:
    result = _run_matrix(tmp_path)

    assert result.json_path.exists()
    assert result.md_path.exists()


@pytest.mark.parametrize("preset", EXPECTED_PRESETS)
def test_matrix_includes_each_provider_preset(tmp_path: Path, preset: str) -> None:
    result = _run_matrix(tmp_path)

    assert preset in result.entries


@pytest.mark.parametrize("preset", EXPECTED_PRESETS)
def test_matrix_records_request_and_response_shapes(
    tmp_path: Path,
    preset: str,
) -> None:
    result = _run_matrix(tmp_path)
    entry = result.entries[preset]

    assert entry["provider_request_shape"] == EXPECTED_REQUEST_SHAPES[preset]
    assert entry["provider_response_shape"] == EXPECTED_RESPONSE_SHAPES[preset]
    assert set(entry["request_shapes_seen"]) == {EXPECTED_REQUEST_SHAPES[preset]}


@pytest.mark.parametrize("preset", EXPECTED_PRESETS)
def test_every_preset_marks_fake_server_boundaries(
    tmp_path: Path,
    preset: str,
) -> None:
    result = _run_matrix(tmp_path)
    entry = result.entries[preset]

    assert entry["actual_http_transport"] is True
    assert entry["test_http_server"] is True
    assert entry["fake_server_evidence_not_real_success"] is True
    assert entry["real_provider_touched"] is False
    assert entry["real_network_call"] is False
    assert entry["raw_provider_body_persisted"] is False
    assert entry["retry_count"] == 0


@pytest.mark.parametrize("preset", EXPECTED_PRESETS)
def test_every_preset_generates_scenario_party_and_completed_run(
    tmp_path: Path,
    preset: str,
) -> None:
    result = _run_matrix(tmp_path)
    entry = result.entries[preset]

    assert entry["scenario_generated"] is True
    assert entry["party_generated"] is True
    assert entry["run_completed"] is True
    assert entry["stop_reason"] == "max_rounds_reached"
    assert entry["success"] is True


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
        ("real_provider_touched", False),
    ),
)
def test_matrix_level_guarantees_are_false(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    result = _run_matrix(tmp_path)

    assert result.matrix_json[field] == expected


@pytest.mark.parametrize(
    "required_text",
    (
        "Provider Preset Fake-Server Matrix",
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
        "OpenAI-compatible messages / choices response",
        "Ollama prompt / response",
        "llama.cpp prompt / content",
        "fake-server evidence, not real provider success",
        "raw_provider_body_persisted=false",
        "No DB write",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
    ),
)
def test_markdown_contains_matrix_summary_text(
    tmp_path: Path,
    required_text: str,
) -> None:
    result = _run_matrix(tmp_path)

    assert required_text in result.markdown


@pytest.mark.parametrize("preset", EXPECTED_PRESETS)
def test_unsafe_preset_response_fails_closed(tmp_path: Path, preset: str) -> None:
    payload = run_single_preset_fake_server_smoke(
        output_dir=tmp_path / f"unsafe-{preset}",
        provider_preset=preset,
        players=2,
        max_rounds=1,
        fake_server_mode=UNSAFE_RESPONSE_MODE,
    )

    assert payload["success"] is False
    assert payload["stop_reason"] == "safety_stop"
    assert payload["real_provider_touched"] is False


@pytest.mark.parametrize("preset", EXPECTED_PRESETS)
def test_missing_preset_response_field_fails_closed(
    tmp_path: Path,
    preset: str,
) -> None:
    payload = run_single_preset_fake_server_smoke(
        output_dir=tmp_path / f"missing-{preset}",
        provider_preset=preset,
        players=2,
        max_rounds=1,
        fake_server_mode=MISSING_RESPONSE_FIELD_MODE,
    )

    assert payload["success"] is False
    assert payload["stop_reason"] == "scenario_generation_failed"
    assert payload["real_provider_touched"] is False


@pytest.mark.parametrize(
    "marker",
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
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_forbidden_markers_absent_from_matrix_artifacts(
    tmp_path: Path,
    marker: str,
) -> None:
    result = _run_matrix(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_matrix_rejects_unsupported_variant_input(tmp_path: Path) -> None:
    payload = run_provider_preset_fake_server_matrix(
        output_dir=tmp_path / "unsupported",
        presets=("haunted-provider",),
    )

    assert payload["ok"] is False
    assert payload["reason"] == "unsupported_provider_preset"


def test_matrix_rejects_output_traversal() -> None:
    payload = run_provider_preset_fake_server_matrix(output_dir=Path("..") / "unsafe")

    assert payload["ok"] is False
    assert payload["reason"] == "output_traversal_forbidden"


def test_matrix_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    payload = run_provider_preset_fake_server_matrix(
        output_dir=tmp_path / "data" / "coc_runner.db",
    )

    assert payload["ok"] is False
    assert payload["reason"] == "production_db_path_forbidden"


def test_matrix_source_has_no_shim_or_model_process_startup_code() -> None:
    source = Path(
        "scripts/run_generated_provider_full_auto_provider_preset_fake_server_matrix.py"
    ).read_text(encoding="utf-8")

    assert "subprocess" not in source.casefold()
    assert "popen" not in source.casefold()
    assert "start-process" not in source.casefold()


def test_matrix_source_has_no_production_db_review_or_table_loop_imports() -> None:
    source = Path(
        "scripts/run_generated_provider_full_auto_provider_preset_fake_server_matrix.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "api",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
    ):
        assert forbidden not in import_tokens


def _run_matrix(tmp_path: Path) -> MatrixResult:
    payload = run_provider_preset_fake_server_matrix(
        output_dir=tmp_path / "phase29b",
        players=3,
        max_rounds=2,
    )
    assert payload["ok"] is True, payload
    return MatrixResult(payload)


def _artifact_text_without_allowed_boundary_fields(result: MatrixResult) -> str:
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-run",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw_provider_body_persisted=false": "raw-provider-body-false-boundary",
        "fake_server_evidence_not_real_success": "fake-server-evidence-boundary",
        "fake-server evidence, not real provider success": "fake-server-evidence-boundary",
        "actual_http_transport": "actual-http-boundary-field",
        "test_http_server": "test-http-server-boundary-field",
        "real_network_call": "real-network-boundary-field",
        "real_provider_touched": "real-provider-boundary-field",
        "No real provider": "real-provider-not-used",
    }
    sanitized = result.artifact_text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
