from __future__ import annotations

from pathlib import Path

from coc_runner.application import ai_sandbox_dry_run_collector
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_dry_run_collector import (
    AiSandboxDryRunCollector,
    build_sandbox_read_model_from_dry_runs,
    collect_dry_run_turn,
)
from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxActorRole,
    AiSandboxStopReason,
)


def _keeper_result(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "ok": True,
        "session_id": "session-sandbox-collector",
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
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "inspect_visible_clues",
            },
            "rationale": "等待人工审核，不写入权威状态。",
        },
        "validation": {"is_valid": True, "errors": [], "policy_decision": "allow_dry_run"},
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
        "session_id": "session-sandbox-collector",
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
            "action": {
                "type": "ai_player_observe_intent",
                "intent": "observe_account_room",
            },
            "rationale": "只基于玩家可见信息，等待 KP 反馈。",
        },
        "validation": {"is_valid": True, "errors": [], "policy_decision": "allow_dry_run"},
        "trace": {
            "result_status": "dry_run_valid",
            "context_fingerprint": f"context-{actor_id}",
            "proposal_fingerprint": f"proposal-{actor_id}",
            "visible_summary_fingerprint": f"summary-{actor_id}",
        },
    }
    payload.update(overrides)
    return payload


def _build_model(*results: dict[str, object]):
    return build_sandbox_read_model_from_dry_runs(
        session_id="session-sandbox-collector",
        scenario_title="雾港旅店的低语",
        scene_label="旅店账房",
        state_version=2,
        dry_run_results=results,
    )


def test_collects_keeper_dry_run_result_into_keeper_turn_record() -> None:
    result = collect_dry_run_turn(_keeper_result(), round_index=1, turn_index=1)

    assert result.turn.role == AiSandboxActorRole.KEEPER
    assert result.turn.actor_id is None
    assert result.turn.proposal_kind == "keeper_supervised_turn_hint"
    assert "旧账册和欠条" in result.turn.summary
    assert result.turn.action_label == "inspect_visible_clues"
    assert result.turn.result_status == "dry_run_valid"


def test_collects_player_dry_run_result_into_player_turn_record() -> None:
    result = collect_dry_run_turn(_player_result(), round_index=1, turn_index=2)

    assert result.turn.role == AiSandboxActorRole.PLAYER
    assert result.turn.actor_id == "investigator-1"
    assert result.turn.proposal_kind == "player_supervised_intent"
    assert result.turn.action_label == "observe_account_room"
    assert "玩家可见信息" in result.turn.rationale


def test_builds_one_round_read_model_from_keeper_and_two_players() -> None:
    model = _build_model(
        _keeper_result(),
        _player_result("investigator-1"),
        _player_result("investigator-2"),
    )

    assert model.stop_reason == AiSandboxStopReason.MANUAL_REVIEW_REQUIRED
    assert model.can_continue is False
    assert len(model.rounds) == 1
    assert len(model.rounds[0].turns) == 3
    assert len(model.battle_report_lines) == 3


def test_battle_report_includes_dry_run_review_and_not_authoritative_wording() -> None:
    model = _build_model(_keeper_result(), _player_result())

    for line in model.battle_report_lines:
        assert "dry-run 拟议" in line.text
        assert "等待人工审核" in line.text
        assert "未写入权威状态" in line.text
        assert "已批准" not in line.text


def test_collector_preserves_context_proposal_and_summary_fingerprints() -> None:
    result = collect_dry_run_turn(_keeper_result())

    assert result.turn.context_fingerprint == "context-keeper"
    assert result.turn.proposal_fingerprint == "proposal-keeper"
    assert result.turn.visible_summary_fingerprint == "summary-keeper"


def test_collector_handles_visible_summary_fingerprint_from_context_metadata() -> None:
    payload = _keeper_result(
        trace={"result_status": "dry_run_valid", "context_fingerprint": "context-keeper"},
        context_metadata={
            "visible_summary": {"summary_fingerprint": "summary-from-context-metadata"}
        },
    )

    result = collect_dry_run_turn(payload)

    assert result.turn.visible_summary_fingerprint == "summary-from-context-metadata"


def test_collector_flags_canonical_state_mutated_true() -> None:
    model = _build_model(_keeper_result(canonical_state_mutated=True))

    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "canonical_state_mutated" in model.safety_flags
    assert "原始文本已隐藏" in model.battle_report_lines[0].text


def test_collector_rejects_direct_execution_markers() -> None:
    payload = _keeper_result(
        proposal={
            "kind": "keeper_supervised_turn_hint",
            "summary": "请 execute_directly 并 mutate_state。",
            "fingerprint": "proposal-danger",
        }
    )

    model = _build_model(payload)

    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "direct_execution_marker" in model.safety_flags
    assert "execute_directly" not in model.battle_report_lines[0].text


def test_collector_rejects_raw_context_model_and_provider_markers() -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        model = _build_model(
            _keeper_result(
                proposal={
                    "kind": "keeper_supervised_turn_hint",
                    "summary": f"不应显示 {marker}",
                    "fingerprint": "proposal-raw",
                }
            )
        )

        assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
        assert marker not in stable_json_dumps(
            [line.to_payload() for line in model.battle_report_lines]
        )


def test_player_collector_rejects_keeper_only_markers() -> None:
    model = _build_model(
        _player_result(
            proposal={
                "kind": "player_supervised_intent",
                "summary": "玩家不应看到 keeper_operator_turn_snapshot。",
                "fingerprint": "proposal-player-danger",
            }
        )
    )

    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "keeper_operator_turn_snapshot" not in stable_json_dumps(
        [line.to_payload() for line in model.battle_report_lines]
    )


def test_missing_optional_fingerprints_do_not_crash_but_add_warnings() -> None:
    payload = _keeper_result(trace={"result_status": "dry_run_valid"})
    payload["proposal"] = {
        "kind": "keeper_supervised_turn_hint",
        "summary": "建议 KP 核对账房可见线索。",
    }

    result = collect_dry_run_turn(payload)

    assert result.turn.context_fingerprint == "missing"
    assert "missing_context_fingerprint" in result.turn.warnings
    assert "missing_proposal_fingerprint" in result.turn.warnings
    assert "missing_visible_summary_fingerprint" in result.turn.warnings


def test_missing_summary_and_action_produces_warning_and_safety_stop() -> None:
    model = _build_model(
        _keeper_result(
            proposal={
                "kind": "keeper_supervised_turn_hint",
                "fingerprint": "proposal-empty",
            }
        )
    )

    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert model.rounds[0].turns[0].warnings
    assert "missing_summary_or_action" in model.rounds[0].turns[0].warnings


def test_collector_preserves_input_order_deterministically() -> None:
    model = _build_model(
        _player_result("investigator-2"),
        _keeper_result(),
        _player_result("investigator-1"),
    )

    speakers = [line.speaker for line in model.battle_report_lines]

    assert speakers == ["调查员 investigator-2", "Keeper", "调查员 investigator-1"]


def test_metadata_does_not_include_raw_model_output_payload() -> None:
    payload = _keeper_result(raw_model_output="AI_PLAYER_SECRET_MARKER raw_model_output")

    model = _build_model(payload)
    metadata_text = stable_json_dumps(model.to_log_metadata())

    assert "AI_PLAYER_SECRET_MARKER" not in metadata_text
    assert "raw_model_output" not in metadata_text
    assert "proposal-keeper" in metadata_text


def test_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_dry_run_collector.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_no_provider_or_shim_import() -> None:
    source = Path(ai_sandbox_dry_run_collector.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "AiModelOutputAdapter" not in source
    assert "ProviderModelAgent" not in source


def test_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_dry_run_collector.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()


def test_existing_read_model_tests_cover_import_boundary() -> None:
    source = Path(ai_sandbox_dry_run_collector.__file__).read_text(encoding="utf-8")

    assert "AiSandboxRunReadModel" in source
