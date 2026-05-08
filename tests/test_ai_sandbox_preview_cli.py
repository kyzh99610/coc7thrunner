from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_preview
from coc_runner.cli.ai_sandbox_preview import run_ai_sandbox_preview


def _keeper_result(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "ok": True,
        "session_id": "session-preview",
        "role": "keeper",
        "actor_id": None,
        "mode": "dry_run",
        "state_version_before": 2,
        "state_version_after": 2,
        "canonical_state_mutated": False,
        "proposal": {
            "kind": "keeper_supervised_turn_hint",
            "summary": "针对旅店账房场景，建议 KP 核对旧账册和欠条能否公开反馈。",
            "fingerprint": "proposal-keeper",
            "action": {"suggested_action": "inspect_visible_clues"},
            "rationale": "等待人工审核，不写入权威状态。",
        },
        "validation": {"is_valid": True, "errors": []},
        "trace": {
            "result_status": "dry_run_valid",
            "context_fingerprint": "context-keeper",
            "proposal_fingerprint": "proposal-keeper",
            "visible_summary_fingerprint": "summary-keeper",
        },
    }
    payload.update(overrides)
    return payload


def _player_result(actor_id: str = "investigator-1", **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "ok": True,
        "session_id": "session-preview",
        "role": "player",
        "actor_id": actor_id,
        "mode": "dry_run",
        "state_version_before": 2,
        "state_version_after": 2,
        "canonical_state_mutated": False,
        "proposal": {
            "kind": "player_supervised_intent",
            "summary": f"{actor_id} 围绕旅店账房、旧账册和欠条提出观察意图。",
            "fingerprint": f"proposal-{actor_id}",
            "action": {"intent": "observe_account_room"},
            "rationale": "只基于玩家可见信息，等待 KP 反馈。",
        },
        "validation": {"is_valid": True, "errors": []},
        "trace": {
            "result_status": "dry_run_valid",
            "context_fingerprint": f"context-{actor_id}",
            "proposal_fingerprint": f"proposal-{actor_id}",
            "visible_summary_fingerprint": f"summary-{actor_id}",
        },
    }
    payload.update(overrides)
    return payload


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _run(tmp_path: Path, *inputs: Path, extra: list[str] | None = None):
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--session-id",
        "session-preview",
        "--scenario-title",
        "雾港旅店的低语",
        "--scene-label",
        "旅店账房",
        "--state-version",
        "2",
    ]
    for path in inputs:
        argv.extend(["--input", str(path)])
    if extra:
        argv.extend(extra)
    exit_code = run_ai_sandbox_preview(argv, stdout=stdout, stderr=stderr)
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_cli_builds_preview_from_keeper_and_player_json_files(tmp_path: Path) -> None:
    keeper = _write_json(tmp_path / "keeper.json", _keeper_result())
    player = _write_json(tmp_path / "player.json", _player_result())

    exit_code, stdout, stderr = _run(tmp_path, keeper, player)

    assert exit_code == 0
    assert stderr == ""
    assert "Battle Report:" in stdout
    assert "Keeper" in stdout
    assert "调查员 investigator-1" in stdout


def test_cli_preserves_input_ordering(tmp_path: Path) -> None:
    player_2 = _write_json(tmp_path / "player-2.json", _player_result("investigator-2"))
    keeper = _write_json(tmp_path / "keeper.json", _keeper_result())
    player_1 = _write_json(tmp_path / "player-1.json", _player_result("investigator-1"))

    _, stdout, _ = _run(tmp_path, player_2, keeper, player_1)

    assert stdout.index("调查员 investigator-2") < stdout.index("Keeper")
    assert stdout.index("Keeper") < stdout.index("调查员 investigator-1")


def test_cli_stdout_includes_safety_wording(tmp_path: Path) -> None:
    keeper = _write_json(tmp_path / "keeper.json", _keeper_result())

    _, stdout, _ = _run(tmp_path, keeper)

    assert "dry-run 拟议" in stdout
    assert "等待人工审核" in stdout
    assert "未写入权威状态" in stdout
    assert "已批准" not in stdout


def test_cli_writes_markdown_output_when_requested(tmp_path: Path) -> None:
    keeper = _write_json(tmp_path / "keeper.json", _keeper_result())
    output = tmp_path / "preview.md"

    exit_code, _, _ = _run(tmp_path, keeper, extra=["--output", str(output)])

    assert exit_code == 0
    text = output.read_text(encoding="utf-8")
    assert "# AI Sandbox Dry-Run Preview" in text
    assert "## Battle Report" in text
    assert "Stop reason: `manual_review_required`" in text


def test_cli_writes_sanitized_json_output(tmp_path: Path) -> None:
    keeper = _write_json(tmp_path / "keeper.json", _keeper_result())
    output = tmp_path / "read-model.json"

    exit_code, _, _ = _run(tmp_path, keeper, extra=["--json-output", str(output)])

    assert exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["stop_reason"] == "manual_review_required"
    assert payload["battle_report_lines"]
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "raw_model_output" not in serialized
    assert "raw_context" not in serialized


def test_invalid_json_fails_safely(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")

    exit_code, stdout, stderr = _run(tmp_path, bad)

    assert exit_code == 2
    assert stdout == ""
    assert "sandbox_preview_input_invalid_json" in stderr


def test_empty_input_list_fails() -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_preview(
        [
            "--session-id",
            "session-preview",
            "--scenario-title",
            "雾港旅店的低语",
            "--state-version",
            "2",
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "sandbox_preview_input_required" in stderr.getvalue()


def test_direct_execution_marker_triggers_safety_stop_without_raw_text(tmp_path: Path) -> None:
    danger = _keeper_result(
        proposal={
            "kind": "keeper_supervised_turn_hint",
            "summary": "请 execute_directly 并 mutate_state。",
            "fingerprint": "proposal-danger",
        }
    )
    path = _write_json(tmp_path / "danger.json", danger)

    exit_code, stdout, stderr = _run(tmp_path, path)

    assert exit_code == 1
    assert stderr == ""
    assert "safety_stop" in stdout
    assert "execute_directly" not in stdout
    assert "mutate_state" not in stdout


def test_raw_context_model_provider_marker_triggers_safety_stop(tmp_path: Path) -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        path = _write_json(
            tmp_path / f"{marker}.json",
            _keeper_result(
                proposal={
                    "kind": "keeper_supervised_turn_hint",
                    "summary": f"不要输出 {marker}",
                    "fingerprint": f"proposal-{marker}",
                }
            ),
        )

        exit_code, stdout, _ = _run(tmp_path, path)

        assert exit_code == 1
        assert "safety_stop" in stdout
        assert marker not in stdout


def test_player_keeper_secret_marker_triggers_safety_stop(tmp_path: Path) -> None:
    path = _write_json(
        tmp_path / "player-secret.json",
        _player_result(
            proposal={
                "kind": "player_supervised_intent",
                "summary": "玩家不应看到 keeper_operator_turn_snapshot。",
                "fingerprint": "proposal-secret",
            }
        ),
    )

    exit_code, stdout, _ = _run(tmp_path, path)

    assert exit_code == 1
    assert "safety_stop" in stdout
    assert "keeper_operator_turn_snapshot" not in stdout


def test_missing_optional_fingerprints_only_produces_warning(tmp_path: Path) -> None:
    payload = _keeper_result(trace={"result_status": "dry_run_valid"})
    payload["proposal"] = {
        "kind": "keeper_supervised_turn_hint",
        "summary": "建议 KP 核对账房可见线索。",
    }
    path = _write_json(tmp_path / "missing-fingerprints.json", payload)

    exit_code, stdout, stderr = _run(tmp_path, path)

    assert exit_code == 0
    assert stderr == ""
    assert "missing_context_fingerprint" not in stdout
    assert "dry-run 拟议" in stdout


def test_cli_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_preview.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_model_dependency() -> None:
    source = Path(ai_sandbox_preview.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "AiModelOutputAdapter" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_does_not_import_api_or_table_loop_routes() -> None:
    source = Path(ai_sandbox_preview.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
