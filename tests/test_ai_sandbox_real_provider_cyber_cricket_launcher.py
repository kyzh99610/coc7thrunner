from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.run_ai_sandbox_real_provider_cyber_cricket_launcher import (
    DEFAULT_PROVIDER_MODEL,
    DEFAULT_PROVIDER_PRESET,
    DEFAULT_VARIANTS,
    STATUS_JSON_NAME,
    STATUS_MD_NAME,
    CyberCricketLauncherConfig,
    run_launcher,
    validate_launcher_config,
    _write_json_line,
)
from scripts.run_ai_sandbox_real_provider_gameplay_depth_eval import (
    GameplayDepthConfig,
)


def test_default_launcher_uses_ollama_qwen_and_zh_cn() -> None:
    config = CyberCricketLauncherConfig()

    assert config.provider_preset == DEFAULT_PROVIDER_PRESET
    assert config.preferred_provider_model == DEFAULT_PROVIDER_MODEL
    assert config.display_locale == "zh-CN"


def test_default_launcher_uses_three_cyber_cricket_variants() -> None:
    variants = [(item.variant, item.seed) for item in DEFAULT_VARIANTS]

    assert variants == [
        ("fog-hotel", "launcher-fog-1"),
        ("locked-museum", "launcher-vault-1"),
        ("midnight-train", "launcher-rail-1"),
    ]


def test_missing_localhost_ack_fails_before_gameplay_eval(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner()
    status = run_launcher(
        _config(tmp_path, localhost_only=False),
        gameplay_depth_runner=recorder,
    )

    assert status["launcher_completed"] is False
    assert status["gameplay_eval_completed"] is False
    assert status["failure_reason"] == "missing_ack:localhost_only"
    assert recorder.calls == []


def test_missing_raw_body_ack_fails_before_gameplay_eval(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner()
    status = run_launcher(
        _config(tmp_path, raw_body_never_persisted_ack=False),
        gameplay_depth_runner=recorder,
    )

    assert status["failure_reason"] == "missing_ack:raw_body_never_persisted_ack"
    assert recorder.calls == []


def test_non_localhost_base_url_is_rejected(tmp_path: Path) -> None:
    error = validate_launcher_config(
        _config(tmp_path, base_url="https://example.com/api/generate")
    )

    assert error == "non_localhost_provider_forbidden"


def test_players_support_dev_gui_range(tmp_path: Path) -> None:
    assert validate_launcher_config(_config(tmp_path, players=3)) is None


def test_players_above_dev_gui_range_are_rejected(tmp_path: Path) -> None:
    error = validate_launcher_config(_config(tmp_path, players=5))

    assert error == "players_must_be_2_to_4"


def test_max_rounds_must_be_explicit_quality_allowlist(tmp_path: Path) -> None:
    error = validate_launcher_config(_config(tmp_path, max_rounds=1))

    assert error == "max_rounds_must_be_3_or_5"


def test_five_round_quality_eval_is_allowed(tmp_path: Path) -> None:
    assert validate_launcher_config(_config(tmp_path, max_rounds=5)) is None


def test_success_path_passes_expected_gameplay_depth_config(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner()
    run_launcher(_config(tmp_path), gameplay_depth_runner=recorder)
    captured = recorder.calls[0]

    assert captured.provider_preset == "ollama-generate"
    assert captured.preferred_provider_model == DEFAULT_PROVIDER_MODEL
    assert captured.display_locale == "zh-CN"
    assert captured.players == 2
    assert captured.max_rounds == 3
    assert captured.localhost_only is True
    assert captured.no_downloads is True
    assert captured.no_installs_without_allowlist is True


def test_success_path_passes_public_safe_player_hints(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner()
    run_launcher(
        _config(
            tmp_path,
            player_archetype_hints=("journalist / 记者", "doctor / 医生"),
        ),
        gameplay_depth_runner=recorder,
    )

    assert recorder.calls[0].player_archetype_hints == (
        "journalist / 记者",
        "doctor / 医生",
    )


def test_success_path_passes_local_scenario_pack_path(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner()
    pack_path = tmp_path / "fog-library-demo.json"

    run_launcher(
        _config(tmp_path, local_scenario_pack_path=str(pack_path)),
        gameplay_depth_runner=recorder,
    )

    assert recorder.calls[0].local_scenario_pack_path == str(pack_path)


def test_success_path_passes_three_variant_specs(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner()
    run_launcher(_config(tmp_path), gameplay_depth_runner=recorder)

    assert recorder.calls[0].variants == DEFAULT_VARIANTS


def test_success_path_allows_single_variant_spec(tmp_path: Path) -> None:
    recorder = FakeGameplayDepthRunner(completed_runs=1)
    variants = (DEFAULT_VARIANTS[0],)
    status = run_launcher(
        _config(tmp_path, variants=variants),
        gameplay_depth_runner=recorder,
    )

    assert status["launcher_completed"] is True
    assert status["completed_runs"] == 1
    assert recorder.calls[0].variants == variants


def test_launcher_writes_status_json(tmp_path: Path) -> None:
    run_launcher(_config(tmp_path), gameplay_depth_runner=FakeGameplayDepthRunner())

    assert (tmp_path / STATUS_JSON_NAME).exists()


def test_launcher_writes_status_markdown(tmp_path: Path) -> None:
    run_launcher(_config(tmp_path), gameplay_depth_runner=FakeGameplayDepthRunner())

    assert (tmp_path / STATUS_MD_NAME).exists()


def test_status_json_contains_core_success_fields(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path, player_archetype_hints=("journalist / 记者", "doctor / 医生")),
        gameplay_depth_runner=FakeGameplayDepthRunner(),
    )

    assert status["launcher_mode"] == "dev_only_real_provider_cyber_cricket"
    assert status["launcher_completed"] is True
    assert status["gameplay_eval_completed"] is True
    assert status["completed_runs"] == 3
    assert status["success_rate"] == 1.0
    assert status["player_archetype_hints"] == ["journalist / 记者", "doctor / 医生"]


def test_stdout_json_escapes_bilingual_player_hints() -> None:
    stream = io.StringIO()

    _write_json_line(
        stream,
        {"player_archetype_hints": ["journalist / 记者", "doctor / 医生"]},
    )

    text = stream.getvalue()
    assert "journalist / \\u8bb0\\u8005" in text
    assert "doctor / \\u533b\\u751f" in text
    assert "记者" not in text


def test_status_json_contains_stop_reason_counts(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path),
        gameplay_depth_runner=FakeGameplayDepthRunner(),
    )

    assert status["stop_reason_counts"] == {"max_rounds_reached": 3}


def test_status_json_contains_repetition_count_total(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path),
        gameplay_depth_runner=FakeGameplayDepthRunner(),
    )

    assert status["repetition_count_total"] == 0


def test_status_json_preserves_safety_boundaries(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path),
        gameplay_depth_runner=FakeGameplayDepthRunner(),
    )

    assert status["raw_provider_body_persisted"] is False
    assert status["db_written"] is False
    assert status["production_db_touched"] is False
    assert status["review_enqueued"] is False
    assert status["canonical_state_mutated"] is False
    assert status["table_loop_used"] is False
    assert status["behavior_memory_updated"] is False


def test_status_json_contains_artifact_paths(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path),
        gameplay_depth_runner=FakeGameplayDepthRunner(),
    )

    assert status["artifact_paths"]["launcher_status_json"].endswith(STATUS_JSON_NAME)
    assert status["artifact_paths"]["gameplay_eval_json"].endswith(
        "ai-sandbox-real-provider-gameplay-depth-eval.json"
    )


def test_status_markdown_contains_required_operator_text(tmp_path: Path) -> None:
    run_launcher(_config(tmp_path), gameplay_depth_runner=FakeGameplayDepthRunner())
    markdown = (tmp_path / STATUS_MD_NAME).read_text(encoding="utf-8")

    assert "AI Sandbox Real-provider Cyber-cricket Launcher" in markdown
    assert "AI 沙盒真实 provider 塞博斗蛐蛐启动器" in markdown
    assert "Dev-only" in markdown
    assert "Localhost only" in markdown
    assert "qwen2.5:1.5b" in markdown
    assert "3-round real-provider runs" in markdown
    assert "fog-hotel" in markdown
    assert "locked-museum" in markdown
    assert "midnight-train" in markdown
    assert "success_rate" in markdown
    assert "stop_reason_counts" in markdown
    assert "raw_provider_body_persisted=false" in markdown
    assert "No production DB" in markdown
    assert "No canonical mutation" in markdown
    assert "No review enqueue" in markdown
    assert "No table-loop" in markdown
    assert "No behavior memory update" in markdown
    assert "Recommended operator action" in markdown


def test_failed_gameplay_eval_is_not_hidden(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path),
        gameplay_depth_runner=FakeGameplayDepthRunner(ok=False, completed_runs=1),
    )

    assert status["launcher_completed"] is False
    assert status["gameplay_eval_completed"] is False
    assert status["completed_runs"] == 1
    assert status["failure_reason"] == "provider_error"
    assert status["recommended_operator_action"] == (
        "inspect_launcher_failure_and_gameplay_eval_artifacts"
    )


def test_partial_success_keeps_launcher_incomplete(tmp_path: Path) -> None:
    status = run_launcher(
        _config(tmp_path),
        gameplay_depth_runner=FakeGameplayDepthRunner(completed_runs=2),
    )

    assert status["launcher_completed"] is False
    assert status["gameplay_eval_completed"] is True
    assert status["success_rate"] == pytest.approx(2 / 3)


def test_status_artifacts_avoid_forbidden_markers(tmp_path: Path) -> None:
    run_launcher(_config(tmp_path), gameplay_depth_runner=FakeGameplayDepthRunner())
    text = "\n".join(
        [
            (tmp_path / STATUS_JSON_NAME).read_text(encoding="utf-8"),
            (tmp_path / STATUS_MD_NAME).read_text(encoding="utf-8"),
        ]
    )

    for marker in (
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
    ):
        assert marker not in text


def test_source_has_no_process_manager_usage() -> None:
    source = Path(
        "scripts/run_ai_sandbox_real_provider_cyber_cricket_launcher.py"
    ).read_text(encoding="utf-8")

    assert "subprocess" not in source
    assert "Popen" not in source
    assert "Start-Process" not in source


def test_source_has_no_production_service_imports() -> None:
    source = Path(
        "scripts/run_ai_sandbox_real_provider_cyber_cricket_launcher.py"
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


class FakeGameplayDepthRunner:
    def __init__(self, *, ok: bool = True, completed_runs: int = 3) -> None:
        self.ok = ok
        self.completed_runs = completed_runs
        self.calls: list[GameplayDepthConfig] = []

    def __call__(self, config: GameplayDepthConfig) -> dict[str, Any]:
        self.calls.append(config)
        return _gameplay_payload(config, ok=self.ok, completed_runs=self.completed_runs)


def _config(tmp_path: Path, **overrides: Any) -> CyberCricketLauncherConfig:
    values = {
        "output_dir": tmp_path,
        "base_url": "http://127.0.0.1:11434/api/generate",
        "provider_preset": "ollama-generate",
        "preferred_provider_model": DEFAULT_PROVIDER_MODEL,
        "display_locale": "zh-CN",
        "players": 2,
        "max_rounds": 3,
        "variants": DEFAULT_VARIANTS,
        "localhost_only": True,
        "operator_authorizes_local_resource_use": True,
        "raw_body_never_persisted_ack": True,
        "no_downloads": True,
        "no_installs_without_allowlist": True,
        "no_db_write": True,
        "no_review_enqueue": True,
        "no_canonical_mutation": True,
        "no_table_loop": True,
        "no_behavior_memory": True,
        "timeout_seconds": 20,
    }
    values.update(overrides)
    return CyberCricketLauncherConfig(**values)


def _gameplay_payload(
    config: GameplayDepthConfig,
    *,
    ok: bool,
    completed_runs: int,
) -> dict[str, Any]:
    variant_results = [
        _variant_result(spec.variant, spec.seed, index < completed_runs, config.output_dir)
        for index, spec in enumerate(config.variants)
    ]
    return {
        "ok": ok,
        "error": "" if ok else "provider_error",
        "provider_preset": config.provider_preset,
        "provider_model": config.preferred_provider_model,
        "completed_runs": completed_runs,
        "success_rate": completed_runs / len(config.variants),
        "overall_investigation_depth_label": (
            "good-demo-investigation" if ok else "needs-depth-hardening"
        ),
        "variant_results": variant_results,
        "metrics_summary": {"repetition_count_total": 0},
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "report_json_path": str(
            config.output_dir / "ai-sandbox-real-provider-gameplay-depth-eval.json"
        ),
        "report_md_path": str(
            config.output_dir / "ai-sandbox-real-provider-gameplay-depth-eval.md"
        ),
    }


def _variant_result(
    variant: str,
    seed: str,
    completed: bool,
    output_dir: Path,
) -> dict[str, Any]:
    return {
        "variant": variant,
        "seed": seed,
        "output_dir": str(output_dir / variant),
        "stop_reason": "max_rounds_reached" if completed else "provider_error",
        "provider_called": True,
        "max_rounds_reached": completed,
        "repetition_count": 0,
        "raw_provider_body_persisted": False,
    }


def _read_status_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
