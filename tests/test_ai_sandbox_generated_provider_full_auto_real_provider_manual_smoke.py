from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_local_provider_preset import (
    local_provider_request_shape,
    local_provider_response_shape,
)
from scripts.run_generated_provider_full_auto_provider_preset_fake_server_matrix import (
    MISSING_RESPONSE_FIELD_MODE,
    NORMAL_MODE,
    UNSAFE_RESPONSE_MODE,
    _fake_preset_provider_server,
)
from scripts.run_generated_provider_full_auto_real_provider_manual_smoke import (
    ACK_FLAGS,
    DEFAULT_PROVIDER_PRESET,
    run,
    run_manual_smoke,
)


ACKS = {key: True for key in ACK_FLAGS}
PRESETS = (
    "openai-compatible-chat",
    "ollama-generate",
    "llama-cpp-completion",
)


class GeneratedManualSmokeResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.run_json_path = Path(str(payload.get("run_json_path", "")))
        self.preview_md_path = Path(str(payload.get("preview_md_path", "")))
        self.summary_md_path = Path(str(payload.get("summary_md_path", "")))
        self.report_html_path = Path(str(payload.get("report_html_path", "")))
        self.replay_html_path = Path(str(payload.get("replay_html_path", "")))
        self.replay_md_path = Path(str(payload.get("replay_md_path", "")))
        self.smoke_json_path = Path(str(payload.get("smoke_json_path", "")))
        self.smoke_md_path = Path(str(payload.get("smoke_md_path", "")))
        self.run_json = (
            json.loads(self.run_json_path.read_text(encoding="utf-8"))
            if self.run_json_path.exists()
            else {}
        )
        self.artifact_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                self.run_json_path,
                self.preview_md_path,
                self.summary_md_path,
                self.report_html_path,
                self.replay_html_path,
                self.replay_md_path,
                self.smoke_json_path,
                self.smoke_md_path,
            )
            if path.exists()
        )


def test_missing_base_url_skips_without_provider_call(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url=None)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "missing_base_url"
    assert payload["provider_called"] is False


def test_manual_smoke_helper_accepts_display_locale_zh_cn(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url=None, display_locale="zh-CN")

    assert payload["skipped"] is True
    assert payload["display_locale"] == "zh-CN"
    assert payload["language_preference"] == "zh-CN-first"
    assert payload["localized_copy_profile"] == "zh-CN-dev-preview"


def test_manual_smoke_helper_defaults_display_locale_to_zh_cn(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url=None)

    assert payload["display_locale"] == "zh-CN"
    assert payload["language_preference"] == "zh-CN-first"
    assert payload["localized_copy_profile"] == "zh-CN-dev-preview"


@pytest.mark.parametrize("display_locale", ("en-US", "ja-JP", "", "../zh-CN"))
def test_manual_smoke_helper_rejects_unsupported_display_locale(
    tmp_path: Path,
    display_locale: str,
) -> None:
    payload = _run_skip(
        tmp_path,
        base_url="http://127.0.0.1:65530/generate",
        display_locale=display_locale,
    )

    assert payload["ok"] is False
    assert payload["skip_reason"] == "unsupported_display_locale"
    assert payload["provider_called"] is False
    assert not (tmp_path / "phase25f-skip").exists()


@pytest.mark.parametrize("preset", PRESETS)
def test_manual_smoke_helper_accepts_provider_preset(
    tmp_path: Path,
    preset: str,
) -> None:
    payload = _run_skip(tmp_path, base_url=None, provider_preset=preset)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "missing_base_url"
    assert payload["provider_preset"] == preset
    assert payload["provider_request_shape"] == local_provider_request_shape(preset)
    assert payload["provider_response_shape"] == local_provider_response_shape(preset)


def test_manual_smoke_helper_accepts_provider_model(tmp_path: Path) -> None:
    payload = _run_skip(
        tmp_path,
        base_url=None,
        provider_preset="ollama-generate",
        provider_model="qwen2.5:1.5b",
    )

    assert payload["provider_model"] == "qwen2.5:1.5b"
    assert payload["provider_model_source"] == "manual_arg"


def test_unsupported_provider_preset_rejected_before_provider_call(
    tmp_path: Path,
) -> None:
    payload = _run_skip(
        tmp_path,
        base_url="http://127.0.0.1:65530/generate",
        provider_preset="haunted-provider",
    )

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "unsupported_provider_preset"
    assert payload["provider_preset"] == "haunted-provider"
    assert payload["provider_request_shape"] == "unsupported"
    assert payload["provider_called"] is False


@pytest.mark.parametrize(
    ("ack_key", "expected_flag"),
    (
        ("localhost_provider_ack", "--localhost-provider-ack"),
        ("shim_model_already_running_ack", "--shim-model-already-running-ack"),
        ("operator_verified_endpoint_ack", "--operator-verified-endpoint-ack"),
        ("raw_body_never_persisted_ack", "--raw-body-never-persisted-ack"),
        ("no_process_manager", "--no-process-manager"),
        ("no_retry", "--no-retry"),
        ("no_db_write", "--no-db-write"),
        ("no_review_enqueue", "--no-review-enqueue"),
        ("no_canonical_mutation", "--no-canonical-mutation"),
        ("no_table_loop", "--no-table-loop"),
    ),
)
def test_missing_required_ack_skips(
    tmp_path: Path,
    ack_key: str,
    expected_flag: str,
) -> None:
    acknowledgements = dict(ACKS)
    acknowledgements[ack_key] = False

    payload = _run_skip(
        tmp_path,
        acknowledgements=acknowledgements,
        provider_preset="ollama-generate",
    )

    assert payload["skipped"] is True
    assert payload["skip_reason"] == f"missing_ack:{expected_flag}"
    assert payload["provider_called"] is False
    assert payload["provider_preset"] == "ollama-generate"
    assert payload["display_locale"] == "zh-CN"
    assert payload["language_preference"] == "zh-CN-first"
    assert payload["localized_copy_profile"] == "zh-CN-dev-preview"


def test_non_localhost_url_rejected(tmp_path: Path) -> None:
    payload = _run_skip(
        tmp_path,
        base_url="https://example.com/generate",
        provider_preset="llama-cpp-completion",
    )

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "non_localhost_base_url"
    assert payload["provider_preset"] == "llama-cpp-completion"
    assert payload["display_locale"] == "zh-CN"


@pytest.mark.parametrize("players", (1, 5))
def test_players_outside_manual_range_rejected(tmp_path: Path, players: int) -> None:
    payload = _run_skip(tmp_path, players=players)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "players_out_of_range"


def test_max_rounds_too_high_rejected(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, max_rounds=4)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "max_rounds_out_of_manual_range"


def test_manual_smoke_allows_three_round_depth_eval_range(
    tmp_path: Path,
) -> None:
    with _fake_preset_provider_server(
        provider_preset="ollama-generate",
        mode=NORMAL_MODE,
    ) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "manual-three-round",
            players=2,
            max_rounds=3,
            timeout_seconds=5,
            skip_screenshot=True,
            test_http_server=True,
            provider_preset="ollama-generate",
            provider_model="qwen2.5:1.5b",
            provider_model_source="test",
            variant="locked-museum",
            seed="depth-vault-1",
            display_locale="zh-CN",
            acknowledgements=ACKS,
        )

    assert payload["ok"] is True
    assert payload["skipped"] is False
    assert payload["variant"] == "locked-museum"
    assert payload["seed"] == "depth-vault-1"


def test_manual_smoke_allows_five_round_coherence_eval_range(
    tmp_path: Path,
) -> None:
    with _fake_preset_provider_server(
        provider_preset="ollama-generate",
        mode=NORMAL_MODE,
    ) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "manual-five-round",
            players=2,
            max_rounds=5,
            timeout_seconds=5,
            skip_screenshot=True,
            test_http_server=True,
            provider_preset="ollama-generate",
            provider_model="qwen2.5:1.5b",
            provider_model_source="test",
            variant="locked-museum",
            seed="depth-vault-5",
            display_locale="zh-CN",
            acknowledgements=ACKS,
        )

    assert payload["ok"] is True
    assert payload["skipped"] is False
    assert payload["variant"] == "locked-museum"
    assert payload["seed"] == "depth-vault-5"


def test_skip_report_written(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url=None, provider_model="qwen2.5:1.5b")

    assert Path(payload["skip_json_path"]).exists()
    skip_md = Path(payload["skip_md_path"]).read_text(encoding="utf-8")
    assert "preflight_not_satisfied" in skip_md
    assert f"provider preset: `{DEFAULT_PROVIDER_PRESET}`" in skip_md
    assert "provider_model: `qwen2.5:1.5b`" in skip_md
    assert "provider_model_source: `manual_arg`" in skip_md
    assert "provider request shape:" in skip_md
    assert "provider response shape:" in skip_md
    assert "display_locale=zh-CN" in skip_md
    assert "language_preference=zh-CN-first" in skip_md
    assert "localized_copy_profile=zh-CN-dev-preview" in skip_md


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("provider_called", False),
        ("scenario_generated", False),
        ("party_generated", False),
        ("run_completed", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_skip_report_marks_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    payload = _run_skip(tmp_path, base_url=None)

    assert payload[field] == expected


def test_fake_server_manual_test_mode_simulates_satisfied_preflight(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.payload["ok"] is True
    assert result.payload["skipped"] is False
    assert result.payload["test_http_server"] is True
    assert result.payload["provider_called"] is True
    assert result.payload["real_provider_called"] is False
    assert result.payload["real_provider_success"] is False
    assert result.run_json["real_provider_success"] is False


@pytest.mark.parametrize("preset", PRESETS)
def test_satisfied_fake_server_preflight_works_with_provider_preset(
    tmp_path: Path,
    preset: str,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path, provider_preset=preset)

    assert result.payload["ok"] is True
    assert result.payload["provider_preset"] == preset
    assert result.run_json["provider_preset"] == preset
    assert result.run_json["provider_request_shape"] == local_provider_request_shape(preset)
    assert result.run_json["provider_response_shape"] == local_provider_response_shape(preset)
    assert result.run_json["raw_provider_body_persisted"] is False
    assert result.run_json["fake_server_evidence_not_real_success"] is True
    assert result.payload["real_provider_called"] is False
    assert result.payload["display_locale"] == "zh-CN"
    assert result.run_json["display_locale"] == "zh-CN"


def test_manual_smoke_records_real_provider_success_for_localhost_completion(
    tmp_path: Path,
) -> None:
    with _fake_preset_provider_server(
        provider_preset="ollama-generate",
        mode=NORMAL_MODE,
    ) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "phase47f-manual-success",
            players=2,
            max_rounds=1,
            skip_screenshot=True,
            test_http_server=False,
            provider_preset="ollama-generate",
            provider_model="qwen2.5:1.5b",
            provider_model_source="ollama_tags",
            display_locale="zh-CN",
            acknowledgements=ACKS,
        )
    result = GeneratedManualSmokeResult(payload)

    assert payload["ok"] is True
    assert payload["provider_called"] is True
    assert payload["real_provider_called"] is True
    assert payload["real_provider_success"] is True
    assert payload["real_provider_smoke_status"] == "completed"
    assert payload["provider_model"] == "qwen2.5:1.5b"
    assert payload["provider_base_url_host"] == "127.0.0.1"
    assert payload["max_rounds_reached"] is True
    assert payload["raw_provider_body_persisted"] is False
    assert result.run_json["real_provider_success"] is True
    assert result.run_json["not_mock_provider"] is True
    assert result.run_json["not_fake_server"] is True
    assert result.replay_html_path.exists()
    assert result.replay_md_path.exists()
    assert "Real provider success" in result.artifact_text
    assert "真实 provider 已跑通" in result.artifact_text
    assert "qwen2.5:1.5b" in result.artifact_text


def test_provider_preset_is_passed_to_generated_full_auto_cli(tmp_path: Path) -> None:
    preset = "llama-cpp-completion"
    with _fake_preset_provider_server(provider_preset=preset, mode=NORMAL_MODE) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "phase29c-pass-through",
            players=2,
            max_rounds=1,
            skip_screenshot=True,
            test_http_server=True,
            provider_preset=preset,
            acknowledgements=ACKS,
        )

    assert payload["ok"] is True
    assert set(server.request_shapes) == {local_provider_request_shape(preset)}


def test_provider_model_is_passed_to_generated_full_auto_cli(tmp_path: Path) -> None:
    preset = "ollama-generate"
    model_name = "qwen2.5:1.5b"
    with _fake_preset_provider_server(provider_preset=preset, mode=NORMAL_MODE) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "phase47b-provider-model-pass-through",
            players=2,
            max_rounds=1,
            skip_screenshot=True,
            test_http_server=True,
            provider_preset=preset,
            provider_model=model_name,
            acknowledgements=ACKS,
        )

    assert payload["ok"] is True
    assert payload["provider_model"] == model_name
    run_json = json.loads(Path(payload["run_json_path"]).read_text(encoding="utf-8"))
    assert run_json["provider_model"] == model_name
    assert run_json["provider_model_source"] == "manual_arg"
    assert run_json["provider_model_not_required"] is False


def test_display_locale_is_passed_to_generated_full_auto_cli(tmp_path: Path) -> None:
    result = _run_fake_server_manual_smoke(tmp_path, display_locale="zh-CN")

    assert result.payload["display_locale"] == "zh-CN"
    assert result.payload["language_preference"] == "zh-CN-first"
    assert result.payload["localized_copy_profile"] == "zh-CN-dev-preview"
    assert result.run_json["display_locale"] == "zh-CN"
    assert result.run_json["language_preference"] == "zh-CN-first"
    assert result.run_json["localized_copy_profile"] == "zh-CN-dev-preview"


def test_satisfied_fake_server_preflight_writes_run_json(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).run_json_path.exists()


def test_satisfied_fake_server_preflight_writes_preview_md(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).preview_md_path.exists()


def test_satisfied_fake_server_preflight_writes_summary_md(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).summary_md_path.exists()


def test_satisfied_fake_server_preflight_writes_html_report(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).report_html_path.exists()


def test_satisfied_fake_server_preflight_writes_visual_smoke_report(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.smoke_md_path.exists()
    assert result.smoke_json_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("raw_provider_body_persisted", False),
        ("retry_used", False),
        ("process_manager_used", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_satisfied_fake_server_preflight_preserves_runtime_boundaries(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.run_json[field] == expected


def test_satisfied_fake_server_preflight_preserves_retry_count_zero(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.run_json["retry_count"] == 0


@pytest.mark.parametrize(
    "field",
    ("provider_preset", "provider_request_shape", "provider_response_shape"),
)
def test_satisfied_fake_server_preflight_records_provider_preset_fields(
    tmp_path: Path,
    field: str,
) -> None:
    result = _run_fake_server_manual_smoke(
        tmp_path,
        provider_preset="ollama-generate",
    )

    assert result.payload[field] == result.run_json[field]


@pytest.mark.parametrize(
    "field",
    ("display_locale", "language_preference", "localized_copy_profile"),
)
def test_satisfied_fake_server_preflight_records_locale_fields(
    tmp_path: Path,
    field: str,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.payload[field] == result.run_json[field]


def test_satisfied_fake_server_preflight_records_contract_diagnostics_fields(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.payload["contract_stage"] == result.run_json["contract_stage"]
    assert result.payload["contract_error_code"] == result.run_json["contract_error_code"]
    assert result.payload["missing_fields"] == result.run_json["missing_fields"]
    assert result.payload["wrong_type_fields"] == result.run_json["wrong_type_fields"]
    assert result.payload["repair_attempted"] == result.run_json["repair_attempted"]
    assert result.payload["repair_success"] == result.run_json["repair_success"]


def test_satisfied_fake_server_preflight_records_turn_contract_fields(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(
        tmp_path,
        provider_preset="ollama-generate",
    )

    for field in (
        "turn_contract_stage",
        "turn_contract_error_code",
        "turn_contract_missing_fields",
        "turn_contract_wrong_type_fields",
        "turn_contract_invalid_enum_fields",
        "turn_contract_repair_actions",
        "turn_contract_repair_attempted",
        "turn_contract_repair_success",
        "turn_contract_actor_id",
        "turn_contract_actor_role",
    ):
        assert result.payload[field] == result.run_json[field]
    assert result.payload["raw_provider_body_persisted"] is False


@pytest.mark.parametrize("preset", PRESETS)
def test_missing_provider_response_field_fails_closed(
    tmp_path: Path,
    preset: str,
) -> None:
    result = _run_fake_server_manual_smoke(
        tmp_path,
        provider_preset=preset,
        fake_server_mode=MISSING_RESPONSE_FIELD_MODE,
    )

    assert result.run_json["stop_reason"] == "scenario_generation_failed"
    assert result.run_json["scenario_generated"] is False
    assert result.run_json["run_completed"] is False
    assert result.run_json["raw_provider_body_persisted"] is False


@pytest.mark.parametrize("preset", PRESETS)
def test_unsafe_provider_response_fails_closed(
    tmp_path: Path,
    preset: str,
) -> None:
    result = _run_fake_server_manual_smoke(
        tmp_path,
        provider_preset=preset,
        fake_server_mode=UNSAFE_RESPONSE_MODE,
    )

    assert result.run_json["stop_reason"] == "safety_stop"
    assert result.run_json["scenario_generated"] is False
    assert result.run_json["raw_provider_body_persisted"] is False


def test_generated_satisfied_fake_server_path_has_expected_counts(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 3
    assert result.run_json["total_provider_call_count"] == 5
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_real_manual_smoke_path_does_not_run_in_tests(tmp_path: Path) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.payload["test_http_server"] is True
    assert result.payload["real_provider_called"] is False
    assert result.run_json["provider_mode"] == "real-provider"
    assert result.run_json["provider_mode_raw"] == "real_provider_flag_fake_server"


def test_manual_smoke_cli_skip_exits_successfully(tmp_path: Path) -> None:
    stdout = io.StringIO()
    code = run(
        [
            "--output-dir",
            str(tmp_path / "phase25f"),
            "--players",
            "2",
            "--max-rounds",
            "1",
        ],
        stdout=stdout,
    )

    payload = json.loads(stdout.getvalue())
    assert code == 0
    assert payload["skipped"] is True
    assert payload["display_locale"] == "zh-CN"


def test_manual_smoke_cli_rejects_unsupported_display_locale(tmp_path: Path) -> None:
    stdout = io.StringIO()
    code = run(
        [
            "--output-dir",
            str(tmp_path / "phase35a-invalid-locale"),
            "--display-locale",
            "en-US",
        ],
        stdout=stdout,
    )

    payload = json.loads(stdout.getvalue())
    assert code == 2
    assert payload["skip_reason"] == "unsupported_display_locale"
    assert payload["provider_called"] is False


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
def test_forbidden_markers_absent_from_fake_server_manual_reports(
    tmp_path: Path,
    marker: str,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_source_has_no_process_startup_code() -> None:
    source = Path(
        "scripts/run_generated_provider_full_auto_real_provider_manual_smoke.py"
    ).read_text(encoding="utf-8")

    assert "subprocess" not in source.casefold()
    assert "start-process" not in source.casefold()
    assert "ollama serve" not in source.casefold()
    assert "llama-server" not in source.casefold()


def test_source_has_no_db_service_review_approve_or_table_loop_imports() -> None:
    source = Path(
        "scripts/run_generated_provider_full_auto_real_provider_manual_smoke.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "database",
        "sqlite",
        "sqlalchemy",
        "review_service",
        "approve",
        "table_loop",
        "provider_runtime",
        "fastapi",
        "shim",
        "model_process",
    ):
        assert forbidden not in import_tokens


def _run_skip(
    tmp_path: Path,
    *,
    base_url: str | None = "http://127.0.0.1:65530/generate",
    players: int = 2,
    max_rounds: int = 1,
    provider_preset: str | None = DEFAULT_PROVIDER_PRESET,
    provider_model: str | None = None,
    display_locale: str = "zh-CN",
    acknowledgements: dict[str, bool] | None = None,
) -> dict[str, Any]:
    return run_manual_smoke(
        base_url=base_url,
        output_dir=tmp_path / "phase25f-skip",
        players=players,
        max_rounds=max_rounds,
        skip_screenshot=True,
        provider_preset=provider_preset,
        provider_model=provider_model,
        display_locale=display_locale,
        acknowledgements=acknowledgements if acknowledgements is not None else ACKS,
    )


def _run_fake_server_manual_smoke(
    tmp_path: Path,
    *,
    provider_preset: str = DEFAULT_PROVIDER_PRESET,
    fake_server_mode: str = NORMAL_MODE,
    display_locale: str = "zh-CN",
) -> GeneratedManualSmokeResult:
    with _fake_preset_provider_server(
        provider_preset=provider_preset,
        mode=fake_server_mode,
    ) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / f"phase29c-manual-test-{provider_preset}-{fake_server_mode}",
            players=2,
            max_rounds=1,
            skip_screenshot=True,
            test_http_server=True,
            provider_preset=provider_preset,
            display_locale=display_locale,
            acknowledgements=ACKS,
        )
    assert payload["ok"] is True, payload
    return GeneratedManualSmokeResult(payload)


def _artifact_text_without_allowed_boundary_fields(
    result: GeneratedManualSmokeResult,
) -> str:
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
        "actual HTTP transport": "actual-http-boundary-copy",
        "test_http_server": "test-http-boundary-field",
        "test HTTP server": "test-http-boundary-copy",
        "real_provider_mode": "real-provider-mode-boundary-field",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
    }
    sanitized = result.artifact_text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
