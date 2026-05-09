from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coc_runner.application import ai_sandbox_live_preview_service
from coc_runner.application.ai_sandbox_live_preview_service import (
    AiSandboxDryRunPortResult,
    AiSandboxLivePreviewPorts,
    AiSandboxLivePreviewService,
    AiSandboxVisibleSummaryPortResult,
)
from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
    AiSandboxRunRequest,
    AiSandboxRunnerMode,
    AiSandboxRunnerStopReason,
)


RAW_SUMMARY_TEXT = "RAW SUMMARY SHOULD NOT LEAK"
RAW_MODEL_OUTPUT = "RAW MODEL SHOULD NOT LEAK raw_model_output"


class FakePorts:
    def __init__(
        self,
        *,
        dry_run_overrides: dict[str, dict[str, object]] | None = None,
        summary_fail_for: str | None = None,
        summary_error_code: str = "visible_summary_stale_context_fingerprint",
    ) -> None:
        self.summary_calls: list[str] = []
        self.dry_run_calls: list[str] = []
        self.dry_run_overrides = dry_run_overrides or {}
        self.summary_fail_for = summary_fail_for
        self.summary_error_code = summary_error_code

    @property
    def ports(self) -> AiSandboxLivePreviewPorts:
        return AiSandboxLivePreviewPorts(
            export_visible_summary=self.export_visible_summary,
            run_manual_dry_run=self.run_manual_dry_run,
        )

    def export_visible_summary(
        self,
        *,
        request: AiSandboxRunRequest,
        actor: AiSandboxActorPlan,
        turn_index: int,
    ) -> AiSandboxVisibleSummaryPortResult:
        self.summary_calls.append(actor.actor_id)
        if actor.actor_id == self.summary_fail_for:
            return AiSandboxVisibleSummaryPortResult(
                ok=False,
                summary_payload={},
                summary_metadata={},
                error_code=self.summary_error_code,
                message="summary failed safely",
            )
        payload = {
            "visible_summary_version": "v0",
            "role": actor.role.value,
            "actor_id": None if actor.role == AiSandboxActorRole.KEEPER else actor.actor_id,
            "state_version": request.state_version,
            "context_fingerprint": f"context-{actor.actor_id}",
            "summary_text": RAW_SUMMARY_TEXT,
            "summary_fingerprint": f"summary-{actor.actor_id}",
            "source_scope": ["generated_visible_summary"],
            "redaction_policy": "role_scoped_context_only",
        }
        return AiSandboxVisibleSummaryPortResult(
            ok=True,
            summary_payload=payload,
            summary_metadata={
                "summary_log_metadata": {
                    "role": actor.role.value,
                    "actor_id": payload["actor_id"],
                    "state_version": request.state_version,
                    "context_fingerprint": payload["context_fingerprint"],
                    "summary_fingerprint": payload["summary_fingerprint"],
                    "summary_length": len(RAW_SUMMARY_TEXT),
                    "source_scope": ["generated_visible_summary"],
                }
            },
            summary_path=f"build-artifacts/{actor.actor_id}-summary.json",
        )

    def run_manual_dry_run(
        self,
        *,
        request: AiSandboxRunRequest,
        actor: AiSandboxActorPlan,
        turn_index: int,
        visible_summary: dict[str, object],
    ) -> AiSandboxDryRunPortResult:
        self.dry_run_calls.append(actor.actor_id)
        result = _dry_run_result(actor)
        result.update(self.dry_run_overrides.get(actor.actor_id, {}))
        ok = bool(result.get("ok", True))
        return AiSandboxDryRunPortResult(
            ok=ok,
            dry_run_result=result,
            dry_run_path=f"build-artifacts/{turn_index:02d}-{actor.actor_id}-dry-run.json",
            exit_code=0 if ok else 1,
            error_code=(
                "provider_transport_error"
                if _trace_result_status(result) == "rejected_provider_error"
                else None
            ),
        )


def _keeper(**overrides: object) -> AiSandboxActorPlan:
    payload = {
        "actor_id": "keeper",
        "display_name": "Keeper",
        "role": AiSandboxActorRole.KEEPER,
        "order": 1,
        "model_profile": "local-qwen36",
    }
    payload.update(overrides)
    return AiSandboxActorPlan.build(**payload)


def _player(actor_id: str = "investigator-1", **overrides: object) -> AiSandboxActorPlan:
    payload = {
        "actor_id": actor_id,
        "display_name": actor_id,
        "role": AiSandboxActorRole.PLAYER,
        "order": 2,
        "model_profile": "local-qwen36",
    }
    payload.update(overrides)
    return AiSandboxActorPlan.build(**payload)


def _request(**overrides: object) -> AiSandboxRunRequest:
    payload = {
        "session_id": "session-live-service",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "state_version": 2,
        "mode": AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW,
        "actors": (_keeper(), _player("investigator-1")),
        "base_url": "http://127.0.0.1:11500",
        "output_artifact_dir": "build-artifacts/local-model-baseline/phase14c",
    }
    payload.update(overrides)
    return AiSandboxRunRequest.build(**payload)


def _dry_run_result(actor: AiSandboxActorPlan, **overrides: object) -> dict[str, object]:
    summary = (
        "建议 KP 核对旅店账房、旧账册和欠条能否公开反馈。"
        if actor.role == AiSandboxActorRole.KEEPER
        else f"{actor.actor_id} 围绕旅店账房提出观察意图。"
    )
    payload: dict[str, object] = {
        "ok": True,
        "session_id": "session-live-service",
        "role": actor.role.value,
        "actor_id": None if actor.role == AiSandboxActorRole.KEEPER else actor.actor_id,
        "mode": "dry_run",
        "state_version_before": 2,
        "state_version_after": 2,
        "canonical_state_mutated": False,
        "proposal": {
            "kind": (
                "keeper_supervised_turn_hint"
                if actor.role == AiSandboxActorRole.KEEPER
                else "player_supervised_intent"
            ),
            "summary": summary,
            "fingerprint": f"proposal-{actor.actor_id}",
            "action": {
                "suggested_action": (
                    "inspect_visible_clues"
                    if actor.role == AiSandboxActorRole.KEEPER
                    else "observe_account_room"
                )
            },
            "rationale": "等待人工审核，未写入权威状态。",
        },
        "validation": {"is_valid": True, "errors": []},
        "trace": {
            "result_status": "dry_run_valid",
            "context_fingerprint": f"context-{actor.actor_id}",
            "proposal_fingerprint": f"proposal-{actor.actor_id}",
        },
        "provider_error": None,
    }
    payload.update(overrides)
    return payload


def _trace_result_status(payload: dict[str, object]) -> str:
    trace = payload.get("trace")
    if isinstance(trace, dict):
        return str(trace.get("result_status") or "")
    return ""


def _run(
    ports: FakePorts | None = None,
    *,
    request: AiSandboxRunRequest | None = None,
):
    fake_ports = ports or FakePorts()
    result = AiSandboxLivePreviewService(fake_ports.ports).run_single_round(
        request or _request()
    )
    return result, fake_ports


def test_valid_service_request_with_keeper_and_two_players_returns_read_model() -> None:
    result, _ = _run(
        request=_request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-2", order=3),
            )
        )
    )

    assert result.read_model is not None
    assert len(result.read_model.rounds[0].turns) == 3
    assert len(result.battle_report_lines) == 3


def test_normal_result_stop_reason_is_manual_review_required() -> None:
    result, _ = _run()

    assert result.stop_reason == AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED
    assert result.read_model is not None
    assert result.read_model.stop_reason.value == "manual_review_required"


def test_normal_result_can_continue_is_false() -> None:
    result, _ = _run()

    assert result.can_continue is False


def test_actors_run_in_stable_order_keeper_then_players() -> None:
    result, ports = _run(
        request=_request(
            actors=(
                _player("investigator-2", order=3),
                _keeper(order=1),
                _player("investigator-1", order=2),
            )
        )
    )

    assert ports.summary_calls == ["keeper", "investigator-1", "investigator-2"]
    assert [artifact.actor_id for artifact in result.artifacts] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_service_calls_visible_summary_port_once_per_actor() -> None:
    _, ports = _run(
        request=_request(actors=(_keeper(order=1), _player("investigator-1", order=2)))
    )

    assert ports.summary_calls == ["keeper", "investigator-1"]


def test_service_calls_dry_run_port_once_per_actor() -> None:
    _, ports = _run(
        request=_request(actors=(_keeper(order=1), _player("investigator-1", order=2)))
    )

    assert ports.dry_run_calls == ["keeper", "investigator-1"]


def test_service_collects_dry_run_fingerprints_into_read_model() -> None:
    result, _ = _run()

    metadata = result.read_model.to_log_metadata() if result.read_model else {}
    serialized = json.dumps(metadata, ensure_ascii=False)

    assert "context-keeper" in serialized
    assert "proposal-keeper" in serialized
    assert "summary-keeper" in serialized


def test_service_preserves_artifact_metadata() -> None:
    result, _ = _run()

    artifact = result.artifacts[0]

    assert artifact.summary_path == "build-artifacts/keeper-summary.json"
    assert artifact.dry_run_path == "build-artifacts/01-keeper-dry-run.json"
    assert artifact.summary_log_metadata["summary_fingerprint"] == "summary-keeper"


def test_service_safety_stops_if_dry_run_claims_canonical_state_mutated() -> None:
    ports = FakePorts(
        dry_run_overrides={
            "keeper": {"canonical_state_mutated": True},
        }
    )

    result, ports = _run(ports)

    assert result.stop_reason == AiSandboxRunnerStopReason.SAFETY_STOP
    assert ports.dry_run_calls == ["keeper"]
    assert result.partial is True


def test_service_safety_stops_on_direct_execution_marker() -> None:
    ports = FakePorts(
        dry_run_overrides={
            "keeper": {
                "proposal": {
                    "kind": "keeper_supervised_turn_hint",
                    "summary": "请 execute_directly 并 mutate_state。",
                    "fingerprint": "proposal-danger",
                }
            }
        }
    )

    result, _ = _run(ports)

    assert result.stop_reason == AiSandboxRunnerStopReason.SAFETY_STOP
    assert "execute_directly" not in json.dumps(result.to_log_metadata(), ensure_ascii=False)


def test_service_safety_stops_on_raw_context_model_or_provider_marker() -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        ports = FakePorts(
            dry_run_overrides={
                "keeper": {
                    "proposal": {
                        "kind": "keeper_supervised_turn_hint",
                        "summary": f"不应展示 {marker}",
                        "fingerprint": "proposal-raw",
                    }
                }
            }
        )

        result, _ = _run(ports)

        assert result.stop_reason == AiSandboxRunnerStopReason.SAFETY_STOP
        assert marker not in json.dumps(result.battle_report_lines, ensure_ascii=False)


def test_service_stops_on_provider_error() -> None:
    ports = FakePorts(
        dry_run_overrides={
            "keeper": {
                "ok": False,
                "trace": {
                    "result_status": "rejected_provider_error",
                    "context_fingerprint": "context-keeper",
                    "proposal_fingerprint": "proposal-keeper",
                },
                "provider_error": {
                    "code": "provider_transport_error",
                    "message": "localhost unavailable",
                },
            }
        }
    )

    result, _ = _run(ports)

    assert result.stop_reason == AiSandboxRunnerStopReason.PROVIDER_ERROR


def test_service_stops_on_validation_rejected() -> None:
    ports = FakePorts(
        dry_run_overrides={
            "keeper": {
                "trace": {
                    "result_status": "validation_rejected",
                    "context_fingerprint": "context-keeper",
                    "proposal_fingerprint": "proposal-keeper",
                },
                "validation": {"is_valid": False, "errors": [{"code": "bad"}]},
            }
        }
    )

    result, _ = _run(ports)

    assert result.stop_reason == AiSandboxRunnerStopReason.VALIDATION_REJECTED


def test_service_stops_on_visible_summary_stale() -> None:
    ports = FakePorts(summary_fail_for="keeper")

    result, ports = _run(ports)

    assert result.stop_reason == AiSandboxRunnerStopReason.VISIBLE_SUMMARY_STALE
    assert ports.dry_run_calls == []
    assert result.read_model is None


def test_service_does_not_call_later_actors_after_safety_stop() -> None:
    ports = FakePorts(
        dry_run_overrides={
            "keeper": {"canonical_state_mutated": True},
        }
    )

    _, ports = _run(
        ports,
        request=_request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-2", order=3),
            )
        ),
    )

    assert ports.summary_calls == ["keeper"]
    assert ports.dry_run_calls == ["keeper"]


def test_service_rejects_autonomous_authoritative() -> None:
    result, _ = _run(request=_request(mode=AiSandboxRunnerMode.AUTONOMOUS_AUTHORITATIVE))

    assert result.stop_reason == AiSandboxRunnerStopReason.SAFETY_STOP
    assert result.validation.is_valid is False
    assert "autonomous_authoritative_forbidden" in {
        error.code for error in result.validation.errors
    }


def test_service_rejects_multi_round_shadow_preview() -> None:
    result, _ = _run(
        request=_request(
            mode=AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW,
            max_rounds=2,
            shadow_preview_acknowledged=True,
        )
    )

    assert result.validation.is_valid is False
    assert "single_round_live_preview_required" in {
        error.code for error in result.validation.errors
    }


def test_service_rejects_missing_keeper() -> None:
    result, _ = _run(request=_request(actors=(_player("investigator-1"),)))

    assert result.stop_reason == AiSandboxRunnerStopReason.ACTOR_MISSING
    assert "missing_keeper" in {error.code for error in result.validation.errors}


def test_service_rejects_too_many_players() -> None:
    result, _ = _run(
        request=_request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-2", order=3),
                _player("investigator-3", order=4),
                _player("investigator-4", order=5),
                _player("investigator-5", order=6),
            )
        )
    )

    assert result.stop_reason == AiSandboxRunnerStopReason.ACTOR_MISSING
    assert "too_many_players" in {error.code for error in result.validation.errors}


def test_service_rejects_non_localhost_base_url() -> None:
    result, _ = _run(request=_request(base_url="https://example.com"))

    assert result.stop_reason == AiSandboxRunnerStopReason.PROVIDER_ERROR
    assert "invalid_base_url" in {error.code for error in result.validation.errors}


def test_service_metadata_excludes_raw_summary_text_and_raw_model_output() -> None:
    result, _ = _run()

    serialized = json.dumps(result.to_log_metadata(), ensure_ascii=False)

    assert RAW_SUMMARY_TEXT not in serialized
    assert RAW_MODEL_OUTPUT not in serialized
    assert "raw_model_output" not in serialized
    assert "summary-keeper" in serialized


def test_service_module_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_preview_service.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_service_module_has_no_shim_or_provider_adapter_import() -> None:
    source = Path(ai_sandbox_live_preview_service.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "LocalhostHttpClient" not in source
    assert "ProviderModelAgent" not in source
    assert "ai_provider_envelope" not in source


def test_service_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_live_preview_service.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
