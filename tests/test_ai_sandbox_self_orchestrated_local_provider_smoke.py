from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.run_generated_provider_full_auto_provider_preset_fake_server_matrix import (
    NORMAL_MODE,
    _fake_preset_provider_server,
)
from scripts.run_generated_provider_full_auto_real_provider_manual_smoke import (
    run_manual_smoke,
)
from scripts.run_self_orchestrated_local_provider_smoke import (
    LLAMA_CPP_COMPLETION_URL,
    OLLAMA_GENERATE_URL,
    OLLAMA_TAGS_URL,
    OPENAI_MODEL_URLS,
    SAFE_PROBE_URLS,
    CommandRunResult,
    HttpProbeResult,
    _candidate,
    build_manual_smoke_command_preview,
    run,
    run_self_orchestrated_local_provider_smoke,
)


ACK_KWARGS = {
    "allow_temporary_local_provider_start": False,
    "operator_authorizes_local_resource_use": True,
    "raw_body_never_persisted_ack": True,
    "no_downloads": True,
    "no_installs": True,
    "localhost_only": True,
    "cleanup_started_process": True,
    "no_db_write": True,
    "no_review_enqueue": True,
    "no_canonical_mutation": True,
    "no_table_loop": True,
}


class ManualSmokeRecorder:
    def __init__(self, *, ok: bool = True) -> None:
        self.calls: list[dict[str, Any]] = []
        self.ok = ok

    def __call__(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(dict(kwargs))
        return {
            "ok": self.ok,
            "skipped": False,
            "stop_reason": "max_rounds_reached" if self.ok else "provider_error",
            "run_json_path": str(Path(kwargs["output_dir"]) / "run.json"),
            "preview_md_path": str(Path(kwargs["output_dir"]) / "preview.md"),
            "summary_md_path": str(Path(kwargs["output_dir"]) / "summary.md"),
            "report_html_path": str(Path(kwargs["output_dir"]) / "report.html"),
            "replay_html_path": str(Path(kwargs["output_dir"]) / "replay.html"),
            "replay_md_path": str(Path(kwargs["output_dir"]) / "replay.md"),
            "real_provider_success": self.ok,
            "real_provider_smoke_status": "completed" if self.ok else "failed_safe",
            "provider_base_url_host": "127.0.0.1" if self.ok else "",
            "provider_called": True,
            "not_mock_provider": self.ok,
            "not_fake_server": self.ok,
            "scenario_generated": self.ok,
            "party_generated": self.ok,
            "loop_ran": self.ok,
            "run_completed": self.ok,
            "max_rounds_reached": self.ok,
            "raw_provider_body_persisted": False,
            "retry_used": False,
        }


class FakeProcess:
    def __init__(self) -> None:
        self.pid = 4247
        self.terminated = False
        self.killed = False
        self.waited = False

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout: float | None = None) -> int:
        self.waited = True
        return 0

    def kill(self) -> None:
        self.killed = True


def test_existing_ollama_endpoint_selected_when_tags_available(tmp_path: Path) -> None:
    recorder = ManualSmokeRecorder()
    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})},
        manual_smoke_runner=recorder,
    )

    assert payload["provider_preset"] == "ollama-generate"
    assert payload["provider_model"] == "tiny"
    assert payload["provider_model_source"] == "ollama_tags"
    assert payload["base_url"] == OLLAMA_GENERATE_URL
    assert payload["discovery_source"] == "existing_ollama_endpoint"
    assert payload["provider_called"] is True
    assert recorder.calls[0]["provider_preset"] == "ollama-generate"
    assert recorder.calls[0]["provider_model"] == "tiny"


def test_ollama_generate_preset_selected(tmp_path: Path) -> None:
    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})},
    )

    assert payload["provider_request_shape"] == "ollama-generate.prompt"
    assert payload["provider_response_shape"] == "ollama-generate.response"


def test_existing_openai_compatible_endpoint_selected(tmp_path: Path) -> None:
    models_url = OPENAI_MODEL_URLS[0]
    payload = _run_with_http_map(
        tmp_path,
        {
            OLLAMA_TAGS_URL: HttpProbeResult(ok=False),
            models_url: HttpProbeResult(ok=True, status_code=200, payload={"object": "list", "data": [{"id": "local-chat"}]}),
        },
    )

    assert payload["provider_preset"] == "openai-compatible-chat"
    assert payload["provider_model"] == "local-chat"
    assert payload["base_url"] == "http://127.0.0.1:8080/v1/chat/completions"
    assert payload["discovery_source"] == "existing_openai_compatible_endpoint"


def test_llama_cpp_completion_endpoint_selected(tmp_path: Path) -> None:
    payload = _run_with_http_map(
        tmp_path,
        {
            OLLAMA_TAGS_URL: HttpProbeResult(ok=False),
            LLAMA_CPP_COMPLETION_URL: HttpProbeResult(ok=True, status_code=200, payload={"content": ""}),
        },
    )

    assert payload["provider_preset"] == "llama-cpp-completion"
    assert payload["base_url"] == LLAMA_CPP_COMPLETION_URL
    assert payload["discovery_source"] == "existing_llama_cpp_completion_endpoint"
    assert payload["provider_model_not_required"] is True


def test_non_localhost_candidate_rejected() -> None:
    assert (
        _candidate(
            provider_preset="openai-compatible-chat",
            base_url="https://example.com/v1/chat/completions",
            discovery_source="unsafe",
        )
        is None
    )


def test_port_range_scanning_is_not_used(tmp_path: Path) -> None:
    seen: list[str] = []

    def http_get(url: str, timeout_seconds: float) -> HttpProbeResult:
        seen.append(url)
        return HttpProbeResult(ok=False)

    _run_with_http_get(tmp_path, http_get)

    assert seen == list(SAFE_PROBE_URLS)


def test_missing_provider_skips_fail_closed(tmp_path: Path) -> None:
    payload = _run_with_http_map(tmp_path, {})

    assert payload["smoke_status"] == "skipped"
    assert payload["readiness_status"] == "no_safe_local_provider_found"
    assert payload["provider_called"] is False
    assert payload["process_started"] is False


def test_missing_ollama_model_skips_when_downloads_not_allowed(tmp_path: Path) -> None:
    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": []})},
    )

    assert payload["smoke_status"] == "skipped"
    assert payload["readiness_status"] == "no_local_model_found"
    assert payload["provider_called"] is False
    assert payload["model_download_attempted"] is False


def test_preferred_provider_model_is_used_if_available(tmp_path: Path) -> None:
    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / "phase47b-preferred",
        **ACK_KWARGS,
        preferred_provider_model="second-model",
        http_get_json=lambda url, timeout: HttpProbeResult(
            ok=True,
            status_code=200,
            payload={"models": [{"name": "first-model"}, {"name": "second-model"}]},
        )
        if url == OLLAMA_TAGS_URL
        else HttpProbeResult(ok=False),
        command_lookup=lambda name: None,
        manual_smoke_runner=ManualSmokeRecorder(),
        sleep_fn=lambda seconds: None,
    )

    assert payload["provider_model"] == "second-model"
    assert payload["provider_model_source"] == "ollama_tags"


def test_ollama_tags_choose_smallest_sized_model_by_default(tmp_path: Path) -> None:
    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / "phase47b-smallest",
        **ACK_KWARGS,
        http_get_json=lambda url, timeout: HttpProbeResult(
            ok=True,
            status_code=200,
            payload={
                "models": [
                    {"name": "giant-model", "size": 24_000_000_000},
                    {"name": "small-model", "size": 1_500_000_000},
                ]
            },
        )
        if url == OLLAMA_TAGS_URL
        else HttpProbeResult(ok=False),
        command_lookup=lambda name: None,
        manual_smoke_runner=ManualSmokeRecorder(),
        sleep_fn=lambda seconds: None,
    )

    assert payload["provider_model"] == "small-model"
    assert payload["provider_model_source"] == "ollama_tags"


def test_oversized_ollama_models_trigger_authorized_small_model_download(
    tmp_path: Path,
) -> None:
    commands: list[tuple[str, ...]] = []
    probe_count = {"tags": 0}

    def http_get(url: str, timeout: float) -> HttpProbeResult:
        if url != OLLAMA_TAGS_URL:
            return HttpProbeResult(ok=False)
        probe_count["tags"] += 1
        if probe_count["tags"] == 1:
            return HttpProbeResult(
                ok=True,
                status_code=200,
                payload={
                    "models": [
                        {"name": "huge-model", "size": 24_000_000_000},
                        {"name": "also-large", "size": 9_500_000_000},
                    ]
                },
            )
        return HttpProbeResult(
            ok=True,
            status_code=200,
            payload={
                "models": [
                    {"name": "huge-model", "size": 24_000_000_000},
                    {"name": "qwen2.5:1.5b", "size": 1_100_000_000},
                ]
            },
        )

    def command_runner(command: Any, timeout: float) -> CommandRunResult:
        commands.append(tuple(command))
        return CommandRunResult(returncode=0, stdout="")

    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / "phase47b-download-small",
        **{
            **ACK_KWARGS,
            "allow_model_download": True,
            "no_downloads": False,
        },
        max_download_gb=8,
        http_get_json=http_get,
        command_lookup=lambda name: "ollama" if name == "ollama" else None,
        command_runner=command_runner,
        manual_smoke_runner=ManualSmokeRecorder(),
        sleep_fn=lambda seconds: None,
    )

    assert ("ollama", "pull", "qwen2.5:1.5b") in commands
    assert payload["provider_model"] == "qwen2.5:1.5b"
    assert payload["provider_model_source"] == "ollama_pull"
    assert payload["model_download_attempted"] is True
    assert payload["model_download_success"] is True


def test_model_download_is_skipped_unless_explicitly_allowed(tmp_path: Path) -> None:
    commands: list[tuple[str, ...]] = []

    def command_runner(command: Any, timeout: float) -> CommandRunResult:
        commands.append(tuple(command))
        return CommandRunResult(returncode=0, stdout="")

    _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": []})},
        command_runner=command_runner,
    )

    assert not any(command[:2] == ("ollama", "pull") for command in commands)


def test_model_download_command_is_allowlisted_and_recorded(tmp_path: Path) -> None:
    commands: list[tuple[str, ...]] = []

    def http_get(url: str, timeout: float) -> HttpProbeResult:
        return HttpProbeResult(ok=True, status_code=200, payload={"models": []})

    def command_runner(command: Any, timeout: float) -> CommandRunResult:
        commands.append(tuple(command))
        return CommandRunResult(returncode=0, stdout="")

    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / "phase47b-download",
        **{
            **ACK_KWARGS,
            "allow_model_download": True,
            "no_downloads": False,
        },
        http_get_json=http_get,
        command_lookup=lambda name: "ollama" if name == "ollama" else None,
        command_runner=command_runner,
        manual_smoke_runner=ManualSmokeRecorder(),
        sleep_fn=lambda seconds: None,
    )

    assert ("ollama", "pull", "qwen2.5:1.5b") in commands
    assert payload["model_download_attempted"] is True
    assert payload["model_download_success"] is True
    assert payload["provider_model"] == "qwen2.5:1.5b"


@pytest.mark.parametrize(
    "missing_kwarg",
    (
        "operator_authorizes_local_resource_use",
        "raw_body_never_persisted_ack",
        "no_downloads",
        "no_installs",
        "localhost_only",
        "cleanup_started_process",
        "no_db_write",
        "no_review_enqueue",
        "no_canonical_mutation",
        "no_table_loop",
    ),
)
def test_missing_orchestration_ack_skips_before_provider_call(
    tmp_path: Path,
    missing_kwarg: str,
) -> None:
    kwargs = dict(ACK_KWARGS)
    kwargs[missing_kwarg] = False

    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / f"missing-{missing_kwarg}",
        **kwargs,
        http_get_json=lambda url, timeout: pytest.fail("provider probe should not run"),
        command_lookup=lambda name: pytest.fail("command lookup should not run"),
        manual_smoke_runner=pytest.fail,
    )

    assert payload["smoke_status"] == "skipped"
    assert payload["stop_reason"] == "preflight_not_satisfied"
    assert payload["readiness_status"] == f"missing_ack:{missing_kwarg}"
    assert payload["provider_called"] is False


def test_raw_provider_body_is_never_persisted(tmp_path: Path) -> None:
    payload = _run_with_http_map(tmp_path, {})

    assert payload["raw_provider_body_persisted"] is False


def test_manual_smoke_command_preview_contains_required_flags(tmp_path: Path) -> None:
    command = build_manual_smoke_command_preview(
        base_url="http://127.0.0.1:11434/api/generate",
        provider_preset="ollama-generate",
        provider_model="qwen2.5:1.5b",
        display_locale="zh-CN",
        players=2,
        max_rounds=1,
        output_dir=tmp_path,
    )

    joined = " ".join(command)
    assert "--players 2" in joined
    assert "--max-rounds 1" in joined
    assert "--display-locale zh-CN" in joined
    assert "--provider-model qwen2.5:1.5b" in joined
    assert "--no-db-write" in command
    assert "--no-review-enqueue" in command
    assert "--no-canonical-mutation" in command
    assert "--no-table-loop" in command


def test_temporary_process_cleanup_is_attempted_and_recorded(tmp_path: Path) -> None:
    process = FakeProcess()
    probe_count = {"tags": 0}

    def http_get(url: str, timeout_seconds: float) -> HttpProbeResult:
        if url == OLLAMA_TAGS_URL:
            probe_count["tags"] += 1
            if probe_count["tags"] > 1:
                return HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})
        return HttpProbeResult(ok=False)

    payload = run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / "phase47a-cleanup",
        **{**ACK_KWARGS, "allow_temporary_local_provider_start": True},
        http_get_json=http_get,
        command_lookup=lambda name: "C:\\tools\\ollama.exe" if name == "ollama" else None,
        command_runner=lambda command, timeout: CommandRunResult(
            returncode=0,
            stdout="NAME ID SIZE MODIFIED\ntiny:latest abc 1 GB today\n",
        ),
        process_starter=lambda command: process,
        manual_smoke_runner=ManualSmokeRecorder(),
        sleep_fn=lambda seconds: None,
    )

    assert payload["process_started"] is True
    assert payload["process_cleanup_attempted"] is True
    assert payload["process_cleanup_success"] is True
    assert process.terminated is True
    assert process.waited is True
    assert process.killed is False


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
        ("production_route_changed", False),
    ),
)
def test_runtime_boundaries_remain_false(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    payload = _run_with_http_map(tmp_path, {})

    assert payload[field] == expected


def test_provider_called_true_only_for_safe_localhost_path(tmp_path: Path) -> None:
    selected = _run_with_http_map(
        tmp_path / "selected",
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})},
    )
    skipped = _run_with_http_map(tmp_path / "skipped", {})

    assert selected["provider_called"] is True
    assert skipped["provider_called"] is False


def test_cli_writes_skip_report_when_no_provider_found(tmp_path: Path) -> None:
    stdout_path = tmp_path / "stdout.json"
    import io

    stdout = io.StringIO()
    code = run(
        [
            "--output-dir",
            str(tmp_path / "phase47a-cli"),
            "--display-locale",
            "zh-CN",
            "--players",
            "2",
            "--max-rounds",
            "1",
            "--operator-authorizes-local-resource-use",
            "--raw-body-never-persisted-ack",
            "--no-downloads",
            "--no-installs",
            "--localhost-only",
            "--cleanup-started-process",
            "--no-db-write",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=stdout,
    )
    stdout_path.write_text(stdout.getvalue(), encoding="utf-8")
    payload = json.loads(stdout.getvalue())

    assert code == 0
    assert payload["smoke_status"] in {"skipped", "completed", "failed_safe"}
    assert (tmp_path / "phase47a-cli" / "self-orchestrated-local-provider-smoke.json").exists()
    assert (tmp_path / "phase47a-cli" / "self-orchestrated-local-provider-smoke.md").exists()


def test_fake_server_satisfied_path_can_run_existing_manual_smoke_helper(
    tmp_path: Path,
) -> None:
    with _fake_preset_provider_server(
        provider_preset="ollama-generate",
        mode=NORMAL_MODE,
    ) as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "existing-manual-helper",
            players=2,
            max_rounds=1,
            skip_screenshot=True,
            test_http_server=True,
            provider_preset="ollama-generate",
            display_locale="zh-CN",
            acknowledgements={
                "localhost_provider_ack": True,
                "shim_model_already_running_ack": True,
                "operator_verified_endpoint_ack": True,
                "raw_body_never_persisted_ack": True,
                "no_process_manager": True,
                "no_retry": True,
                "no_db_write": True,
                "no_review_enqueue": True,
                "no_canonical_mutation": True,
                "no_table_loop": True,
            },
        )

    assert payload["ok"] is True
    assert payload["provider_called"] is True
    assert payload["raw_provider_body_persisted"] is False


def test_report_records_artifacts_for_satisfied_stub_path(tmp_path: Path) -> None:
    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})},
    )

    assert "run_json_path" in payload["artifacts"]
    assert (tmp_path / "phase47a" / "self-orchestrated-local-provider-smoke.json").exists()


def test_report_surfaces_manual_smoke_contract_diagnostics(tmp_path: Path) -> None:
    def manual_runner(**kwargs: Any) -> dict[str, Any]:
        return {
            "ok": False,
            "skipped": False,
            "stop_reason": "scenario_generation_failed",
            "contract_stage": "scenario",
            "contract_error_code": "json_schema_missing_required_field",
            "missing_fields": ["premise"],
            "wrong_type_fields": [],
            "repair_attempted": True,
            "repair_success": False,
            "raw_provider_body_persisted": False,
            "retry_used": False,
        }

    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})},
        manual_smoke_runner=manual_runner,
    )

    assert payload["smoke_status"] == "failed_safe"
    assert payload["contract_stage"] == "scenario"
    assert payload["contract_error_code"] == "json_schema_missing_required_field"
    assert payload["missing_fields"] == ["premise"]
    assert payload["repair_attempted"] is True


def test_report_surfaces_manual_smoke_turn_contract_diagnostics(tmp_path: Path) -> None:
    def manual_runner(**kwargs: Any) -> dict[str, Any]:
        return {
            "ok": False,
            "skipped": False,
            "stop_reason": "invalid_json",
            "turn_contract_stage": "loop_turn",
            "turn_contract_error_code": "turn_json_missing_required_field",
            "turn_contract_missing_fields": ["keeper_response_type"],
            "turn_contract_wrong_type_fields": [],
            "turn_contract_invalid_enum_fields": [],
            "turn_contract_repair_actions": ["filled_actor_id_from_request"],
            "turn_contract_repair_attempted": True,
            "turn_contract_repair_success": False,
            "turn_contract_actor_id": "keeper",
            "turn_contract_actor_role": "keeper",
            "raw_provider_body_persisted": False,
            "retry_used": False,
        }

    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "tiny"}]})},
        manual_smoke_runner=manual_runner,
    )

    assert payload["smoke_status"] == "failed_safe"
    assert payload["phase"] == "47F"
    assert payload["turn_contract_stage"] == "loop_turn"
    assert payload["turn_contract_error_code"] == "turn_json_missing_required_field"
    assert payload["turn_contract_missing_fields"] == ["keeper_response_type"]
    assert payload["turn_contract_repair_actions"] == ["filled_actor_id_from_request"]
    assert payload["turn_contract_repair_attempted"] is True
    assert payload["turn_contract_actor_id"] == "keeper"


def test_orchestration_report_records_real_provider_success_summary(
    tmp_path: Path,
) -> None:
    payload = _run_with_http_map(
        tmp_path,
        {OLLAMA_TAGS_URL: HttpProbeResult(ok=True, status_code=200, payload={"models": [{"name": "qwen2.5:1.5b"}]})},
    )

    assert payload["real_provider_success"] is True
    assert payload["real_provider_smoke_status"] == "completed"
    assert payload["provider_called"] is True
    assert payload["provider_model"] == "qwen2.5:1.5b"
    assert payload["provider_base_url_host"] == "127.0.0.1"
    assert payload["scenario_generated"] is True
    assert payload["party_generated"] is True
    assert payload["loop_ran"] is True
    assert payload["run_completed"] is True
    assert payload["max_rounds_reached"] is True
    assert payload["raw_provider_body_persisted"] is False
    assert payload["retry_count"] == 0
    assert payload["db_written"] is False
    assert payload["review_enqueued"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False
    assert "replay_html_path" in payload["artifacts"]


@pytest.mark.parametrize(
    "field",
    (
        "phase",
        "provider_discovery_attempted",
        "provider_preset",
        "base_url",
        "provider_called",
        "process_started",
        "process_cleanup_attempted",
        "process_cleanup_success",
        "raw_provider_body_persisted",
        "players",
        "max_rounds",
        "retry_count",
        "stop_reason",
        "smoke_status",
        "artifacts",
    ),
)
def test_orchestration_report_includes_required_fields(
    tmp_path: Path,
    field: str,
) -> None:
    _run_with_http_map(tmp_path, {})
    report = json.loads(
        (tmp_path / "phase47a" / "self-orchestrated-local-provider-smoke.json").read_text(
            encoding="utf-8"
        )
    )

    assert field in report


def test_source_does_not_use_disallowed_commands_or_services() -> None:
    source = Path("scripts/run_self_orchestrated_local_provider_smoke.py").read_text(
        encoding="utf-8"
    )
    lowered = source.casefold()

    for forbidden in (
        "pip install",
        "npm install",
        "winget ",
        "choco ",
        "scoop ",
        "curl ",
        "invoke-webrequest",
        "from fastapi",
        "import fastapi",
        "sqlite3.connect",
        "create_engine",
    ):
        assert forbidden not in lowered


def test_source_has_no_production_db_review_approve_table_loop_imports() -> None:
    source = Path("scripts/run_self_orchestrated_local_provider_smoke.py").read_text(
        encoding="utf-8"
    )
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
        "fastapi",
        "provider_runtime",
        "model_process",
    ):
        assert forbidden not in import_tokens


def _run_with_http_map(
    tmp_path: Path,
    responses: dict[str, HttpProbeResult],
    *,
    manual_smoke_runner: ManualSmokeRecorder | None = None,
    command_runner: Any | None = None,
) -> dict[str, Any]:
    return _run_with_http_get(
        tmp_path,
        lambda url, timeout: responses.get(url, HttpProbeResult(ok=False)),
        manual_smoke_runner=manual_smoke_runner,
        command_runner=command_runner,
    )


def _run_with_http_get(
    tmp_path: Path,
    http_get: Any,
    *,
    manual_smoke_runner: ManualSmokeRecorder | None = None,
    command_runner: Any | None = None,
) -> dict[str, Any]:
    return run_self_orchestrated_local_provider_smoke(
        output_dir=tmp_path / "phase47a",
        **ACK_KWARGS,
        http_get_json=http_get,
        command_lookup=lambda name: None,
        command_runner=command_runner,
        manual_smoke_runner=manual_smoke_runner or ManualSmokeRecorder(),
        sleep_fn=lambda seconds: None,
    )
