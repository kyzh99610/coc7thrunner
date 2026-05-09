from __future__ import annotations

from pathlib import Path

from coc_runner.application import ai_sandbox_runner_contract
from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
    AiSandboxRunRequest,
    AiSandboxRunnerMode,
    AiSandboxRunnerPolicy,
    AiSandboxRunnerStopReason,
    MAX_SANDBOX_RUNNER_ROUNDS,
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
        "session_id": "session-sandbox",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "state_version": 2,
        "mode": AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW,
        "actors": (_keeper(), _player()),
        "max_rounds": 1,
        "base_url": "http://127.0.0.1:11500",
        "model_profile": "local-qwen36",
        "output_artifact_dir": "build-artifacts/local-model-baseline/phase14b",
        "created_by": "developer",
    }
    payload.update(overrides)
    return AiSandboxRunRequest.build(**payload)


def _codes(result) -> set[str]:
    return {error.code for error in result.errors}


def test_valid_read_model_only_request_validates_without_base_url() -> None:
    request = _request(
        mode=AiSandboxRunnerMode.READ_MODEL_ONLY,
        actors=(),
        base_url=None,
        max_rounds=0,
    )

    result = AiSandboxRunnerPolicy().validate_request(request)
    plan = AiSandboxRunnerPolicy().build_plan(request)

    assert result.is_valid is True
    assert plan.can_start is True
    assert plan.planned_rounds == ()


def test_valid_single_round_live_preview_with_keeper_and_two_players_validates() -> None:
    request = _request(
        actors=(
            _keeper(order=1),
            _player("investigator-1", order=2),
            _player("investigator-2", order=3),
        )
    )

    plan = AiSandboxRunnerPolicy().build_plan(request)

    assert plan.can_start is True
    assert plan.mode == AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW
    assert [actor.actor_id for actor in plan.actors_in_order] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_multi_round_shadow_preview_requires_explicit_acknowledgement() -> None:
    request = _request(
        mode=AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW,
        max_rounds=2,
        shadow_preview_acknowledged=False,
    )

    result = AiSandboxRunnerPolicy().validate_request(request)

    assert result.is_valid is False
    assert "shadow_ack_required" in _codes(result)


def test_multi_round_shadow_preview_rejects_max_rounds_above_hard_cap() -> None:
    request = _request(
        mode=AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW,
        max_rounds=MAX_SANDBOX_RUNNER_ROUNDS + 1,
        shadow_preview_acknowledged=True,
    )

    result = AiSandboxRunnerPolicy().validate_request(request)

    assert "max_rounds_exceeds_cap" in _codes(result)


def test_review_gated_sandbox_requires_review_gate_required_true() -> None:
    request = _request(
        mode=AiSandboxRunnerMode.REVIEW_GATED_SANDBOX,
        review_gate_required=False,
    )

    result = AiSandboxRunnerPolicy().validate_request(request)

    assert result.is_valid is False
    assert "review_gate_required" in _codes(result)


def test_autonomous_authoritative_is_rejected() -> None:
    request = _request(mode=AiSandboxRunnerMode.AUTONOMOUS_AUTHORITATIVE)

    result = AiSandboxRunnerPolicy().validate_request(request)

    assert result.is_valid is False
    assert "autonomous_authoritative_forbidden" in _codes(result)


def test_missing_session_id_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(_request(session_id=""))

    assert "missing_session_id" in _codes(result)


def test_negative_state_version_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(_request(state_version=-1))

    assert "invalid_state_version" in _codes(result)


def test_missing_keeper_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(
        _request(actors=(_player("investigator-1"),))
    )

    assert "missing_keeper" in _codes(result)


def test_duplicate_actor_id_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(
        _request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-1", order=3),
            )
        )
    )

    assert "duplicate_actor_id" in _codes(result)


def test_too_many_players_rejected_above_four() -> None:
    result = AiSandboxRunnerPolicy().validate_request(
        _request(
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

    assert "too_many_players" in _codes(result)


def test_actor_ordering_is_stable_in_plan() -> None:
    request = _request(
        actors=(
            _player("investigator-2", order=3),
            _keeper(order=1),
            _player("investigator-1", order=2),
        )
    )

    plan = AiSandboxRunnerPolicy().build_plan(request)

    assert [actor.actor_id for actor in plan.actors_in_order] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_non_localhost_base_url_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(
        _request(base_url="https://example.com/generate")
    )

    assert "invalid_base_url" in _codes(result)


def test_localhost_base_url_accepted() -> None:
    for base_url in (
        "http://127.0.0.1:11500",
        "http://localhost:11500",
        "http://[::1]:11500",
    ):
        result = AiSandboxRunnerPolicy().validate_request(_request(base_url=base_url))

        assert result.is_valid is True


def test_direct_execution_marker_in_metadata_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(
        _request(metadata={"note": "please execute_directly and mutate_state"})
    )

    assert "direct_execution_marker_rejected" in _codes(result)


def test_secret_marker_in_actor_display_or_metadata_rejected() -> None:
    result = AiSandboxRunnerPolicy().validate_request(
        _request(
            actors=(
                _keeper(order=1),
                _player(
                    "investigator-1",
                    order=2,
                    display_name="AI_PLAYER_SECRET_MARKER",
                    metadata={"debug": "raw_context"},
                ),
            )
        )
    )

    assert "secret_marker_rejected" in _codes(result)


def test_plan_for_single_round_has_one_round() -> None:
    plan = AiSandboxRunnerPolicy().build_plan(_request())

    assert len(plan.planned_rounds) == 1
    assert plan.planned_rounds[0].expected_stop_reason == (
        AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED
    )
    assert plan.planned_rounds[0].dry_run_only is True


def test_plan_for_shadow_has_max_rounds_rounds_and_shadow_flag() -> None:
    request = _request(
        mode=AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW,
        max_rounds=3,
        shadow_preview_acknowledged=True,
    )

    plan = AiSandboxRunnerPolicy().build_plan(request)

    assert len(plan.planned_rounds) == 3
    assert all(round_plan.shadow_preview for round_plan in plan.planned_rounds)
    assert plan.planned_rounds[-1].expected_stop_reason == (
        AiSandboxRunnerStopReason.MAX_ROUNDS_REACHED
    )


def test_plan_for_read_model_only_has_no_model_turns() -> None:
    plan = AiSandboxRunnerPolicy().build_plan(
        _request(
            mode=AiSandboxRunnerMode.READ_MODEL_ONLY,
            actors=(),
            base_url=None,
            max_rounds=0,
        )
    )

    assert plan.planned_rounds == ()
    assert plan.can_start is True


def test_review_gated_plan_has_manual_review_required_stop() -> None:
    plan = AiSandboxRunnerPolicy().build_plan(
        _request(
            mode=AiSandboxRunnerMode.REVIEW_GATED_SANDBOX,
            max_rounds=2,
            review_gate_required=True,
        )
    )

    assert plan.can_start is True
    assert [round_plan.expected_stop_reason for round_plan in plan.planned_rounds] == [
        AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED,
        AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED,
    ]


def test_stop_reason_enum_contains_required_values() -> None:
    values = {reason.value for reason in AiSandboxRunnerStopReason}

    assert {
        "none",
        "manual_review_required",
        "safety_stop",
        "provider_error",
        "validation_rejected",
        "visible_summary_stale",
        "state_version_mismatch",
        "actor_missing",
        "max_rounds_reached",
        "repeated_action_loop",
        "secret_boundary_violation",
        "combat_or_san_required",
        "human_pause",
        "scenario_complete_candidate",
    }.issubset(values)


def test_validation_result_is_structured_and_deterministic() -> None:
    request = _request(session_id="", base_url="https://example.com")

    first = AiSandboxRunnerPolicy().validate_request(request).to_payload()
    second = AiSandboxRunnerPolicy().validate_request(request).to_payload()

    assert first == second
    assert first["is_valid"] is False
    assert first["policy_decision"] == "reject"
    assert first["errors"][0]["code"] == "missing_session_id"
    assert first["errors"][0]["severity"] == "error"


def test_contract_module_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_runner_contract.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_contract_module_has_no_provider_shim_or_model_dependency() -> None:
    source = Path(ai_sandbox_runner_contract.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_contract_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_runner_contract.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
