from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.run_ai_sandbox_real_provider_stability_benchmark import (
    DEFAULT_PROVIDER_MODEL,
    BenchmarkConfig,
    build_run_command_previews,
    recommended_next_phase,
    run_stability_benchmark,
    validate_benchmark_config,
)


def test_benchmark_script_builds_n_run_commands(tmp_path: Path) -> None:
    commands = build_run_command_previews(_config(tmp_path, runs=3))

    assert len(commands) == 3
    assert commands[0][1] == "scripts/run_self_orchestrated_local_provider_smoke.py"
    assert str(tmp_path / "phase49b" / "run-01") in commands[0]
    assert str(tmp_path / "phase49b" / "run-03") in commands[2]


def test_benchmark_defaults_to_five_runs(tmp_path: Path) -> None:
    config = _config(tmp_path)

    assert config.runs == 5


def test_benchmark_enforces_localhost_only(tmp_path: Path) -> None:
    config = _config(tmp_path, localhost_only=False)

    assert validate_benchmark_config(config) == "missing_ack:localhost_only"


def test_benchmark_rejects_non_localhost_provider(tmp_path: Path) -> None:
    config = _config(tmp_path, base_url="https://example.com/api/generate")

    assert validate_benchmark_config(config) == "non_localhost_provider_forbidden"


def test_benchmark_passes_model_players_rounds_and_safety_flags(
    tmp_path: Path,
) -> None:
    runner = FakeSelfSmokeRunner([_success_payload()])

    run_stability_benchmark(_config(tmp_path, runs=3), self_smoke_runner=runner)

    first_call = runner.calls[0]
    assert first_call["preferred_provider_model"] == DEFAULT_PROVIDER_MODEL
    assert first_call["players"] == 2
    assert first_call["max_rounds"] == 1
    assert first_call["no_downloads"] is True
    assert first_call["raw_body_never_persisted_ack"] is True
    assert first_call["no_db_write"] is True
    assert first_call["no_review_enqueue"] is True
    assert first_call["no_canonical_mutation"] is True
    assert first_call["no_table_loop"] is True


def test_benchmark_does_not_retry_failed_runs(tmp_path: Path) -> None:
    runner = FakeSelfSmokeRunner([_failure_payload()])

    payload = run_stability_benchmark(
        _config(tmp_path, runs=3),
        self_smoke_runner=runner,
    )

    assert len(runner.calls) == 3
    assert payload["total_retry_count"] == 0


def test_benchmark_aggregates_success_failure_and_success_rate(
    tmp_path: Path,
) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=5),
        self_smoke_runner=FakeSelfSmokeRunner(
            [
                _success_payload(),
                _success_payload(),
                _success_payload(),
                _success_payload(),
                _failure_payload(),
            ]
        ),
    )

    assert payload["success_count"] == 4
    assert payload["failure_count"] == 1
    assert payload["success_rate"] == 0.8


def test_benchmark_aggregates_stop_reason_counts(tmp_path: Path) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=5),
        self_smoke_runner=FakeSelfSmokeRunner(
            [
                _success_payload(),
                _success_payload(),
                _success_payload(),
                _failure_payload(stop_reason="provider_error"),
                _failure_payload(stop_reason="provider_error"),
            ]
        ),
    )

    assert payload["stop_reason_counts"]["max_rounds_reached"] == 3
    assert payload["stop_reason_counts"]["provider_error"] == 2


def test_benchmark_aggregates_contract_error_counts(tmp_path: Path) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=5),
        self_smoke_runner=FakeSelfSmokeRunner(
            [_failure_payload(contract_error_code="invalid_json")]
        ),
    )

    assert payload["contract_error_counts"]["invalid_json"] == 5


def test_benchmark_records_raw_provider_body_persisted_false(
    tmp_path: Path,
) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=3),
        self_smoke_runner=FakeSelfSmokeRunner([_success_payload()]),
    )

    assert payload["raw_provider_body_persisted"] is False
    assert all(run["raw_provider_body_persisted"] is False for run in payload["runs"])


def test_benchmark_preserves_non_authoritative_guarantees(tmp_path: Path) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=3),
        self_smoke_runner=FakeSelfSmokeRunner([_success_payload()]),
    )

    assert payload["db_written"] is False
    assert payload["production_db_touched"] is False
    assert payload["review_enqueued"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_benchmark_writes_json_and_markdown_summary(tmp_path: Path) -> None:
    output_dir = tmp_path / "phase49b"

    run_stability_benchmark(
        _config(tmp_path, runs=3),
        self_smoke_runner=FakeSelfSmokeRunner([_success_payload()]),
    )

    json_path = output_dir / "ai-sandbox-real-provider-stability-benchmark.json"
    md_path = output_dir / "ai-sandbox-real-provider-stability-benchmark.md"
    assert json_path.exists()
    assert md_path.exists()
    markdown = md_path.read_text(encoding="utf-8")
    assert "AI Sandbox Real-provider Stability Benchmark" in markdown
    assert "AI 沙盒真实 provider 稳定性基准" in markdown
    assert "qwen2.5:1.5b" in markdown
    assert "ollama-generate" in markdown
    assert "success_rate" in markdown
    assert "raw_provider_body_persisted=false" in markdown
    assert "No production DB" in markdown


def test_benchmark_handles_one_failed_run_without_crashing(tmp_path: Path) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=5),
        self_smoke_runner=FakeSelfSmokeRunner(
            [
                _success_payload(),
                _failure_payload(contract_error_code="invalid_json"),
                _success_payload(),
                _success_payload(),
                _success_payload(),
            ]
        ),
    )

    assert payload["run_count_completed"] == 5
    assert payload["success_count"] == 4
    assert payload["failure_count"] == 1


def test_benchmark_handles_all_failed_runs_honestly(tmp_path: Path) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=3),
        self_smoke_runner=FakeSelfSmokeRunner([_failure_payload()]),
    )

    assert payload["success_count"] == 0
    assert payload["failure_count"] == 3
    assert payload["success_rate"] == 0.0


def test_benchmark_recommends_gameplay_depth_when_stable() -> None:
    assert (
        recommended_next_phase(0.8)
        == "Phase 49C: gameplay depth pass for 3-round real-provider runs"
    )


def test_benchmark_recommends_stability_hardening_when_unstable() -> None:
    assert (
        recommended_next_phase(0.79)
        == "Phase 49C: stability hardening based on most common failure reason"
    )


def test_fake_runner_can_simulate_five_of_five_success(tmp_path: Path) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=5),
        self_smoke_runner=FakeSelfSmokeRunner([_success_payload()]),
    )

    assert payload["success_count"] == 5
    assert payload["failure_count"] == 0


def test_fake_runner_can_simulate_three_of_five_failure_case(
    tmp_path: Path,
) -> None:
    payload = run_stability_benchmark(
        _config(tmp_path, runs=5),
        self_smoke_runner=FakeSelfSmokeRunner(
            [
                _failure_payload(contract_error_code="invalid_json"),
                _failure_payload(contract_error_code="invalid_json"),
                _failure_payload(contract_error_code="invalid_json"),
                _success_payload(),
                _success_payload(),
            ]
        ),
    )

    assert payload["success_count"] == 2
    assert payload["failure_count"] == 3
    assert payload["success_rate"] == 0.4
    assert (
        payload["recommended_next_phase"]
        == "Phase 49C: stability hardening based on most common failure reason"
    )


def test_source_has_no_production_service_imports() -> None:
    source = Path(
        "scripts/run_ai_sandbox_real_provider_stability_benchmark.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "SessionLocal" not in import_lines
    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines
    assert "canonical" not in import_lines


class FakeSelfSmokeRunner:
    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self.payloads = list(payloads)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(dict(kwargs))
        index = min(len(self.calls) - 1, len(self.payloads) - 1)
        payload = dict(self.payloads[index])
        payload["artifacts"] = {
            "run_json_path": str(Path(kwargs["output_dir"]) / "run.json"),
            "report_html_path": str(Path(kwargs["output_dir"]) / "report.html"),
            "replay_html_path": str(Path(kwargs["output_dir"]) / "replay.html"),
        }
        return payload


def _config(
    tmp_path: Path,
    *,
    runs: int = 5,
    localhost_only: bool = True,
    base_url: str = "http://127.0.0.1:11434/api/generate",
) -> BenchmarkConfig:
    return BenchmarkConfig(
        output_dir=tmp_path / "phase49b",
        runs=runs,
        provider_preset="ollama-generate",
        preferred_provider_model=DEFAULT_PROVIDER_MODEL,
        display_locale="zh-CN",
        players=2,
        max_rounds=1,
        base_url=base_url,
        localhost_only=localhost_only,
        operator_authorizes_local_resource_use=True,
        raw_body_never_persisted_ack=True,
        no_downloads=True,
        no_installs_without_allowlist=True,
        no_db_write=True,
        no_review_enqueue=True,
        no_canonical_mutation=True,
        no_table_loop=True,
        no_behavior_memory=True,
    )


def _success_payload() -> dict[str, Any]:
    return {
        "ok": True,
        "smoke_status": "completed",
        "stop_reason": "max_rounds_reached",
        "provider_called": True,
        "provider_preset": "ollama-generate",
        "provider_model": DEFAULT_PROVIDER_MODEL,
        "provider_model_source": "ollama_tags",
        "scenario_generated": True,
        "party_generated": True,
        "loop_ran": True,
        "max_rounds_reached": True,
        "retry_count": 0,
        "total_provider_call_count": 5,
        "raw_provider_body_persisted": False,
        "real_provider_success": True,
        "real_provider_smoke_status": "completed",
    }


def _failure_payload(
    *,
    stop_reason: str = "provider_error",
    contract_error_code: str = "provider_error",
) -> dict[str, Any]:
    return {
        "ok": True,
        "smoke_status": "failed_safe",
        "stop_reason": stop_reason,
        "provider_called": True,
        "provider_preset": "ollama-generate",
        "provider_model": DEFAULT_PROVIDER_MODEL,
        "provider_model_source": "ollama_tags",
        "scenario_generated": True,
        "party_generated": True,
        "loop_ran": False,
        "max_rounds_reached": False,
        "retry_count": 0,
        "total_provider_call_count": 3,
        "raw_provider_body_persisted": False,
        "real_provider_success": False,
        "real_provider_smoke_status": "failed_safe",
        "contract_error_code": contract_error_code,
    }
