from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application import ai_sandbox_full_auto_run_contract
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoActorPlan,
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoModelProfileRef,
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoRunRequest,
    AiSandboxFullAutoSafetyPolicy,
    AiSandboxFullAutoStopReason,
    AiSandboxFullAutoViolationCode,
    AiSandboxGeneratedPartyRef,
    AiSandboxGeneratedScenarioRef,
    AiSandboxGeneratedScenarioSource,
    MAX_FULL_AUTO_ROUNDS,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


def _scenario_ref(**overrides: object) -> AiSandboxGeneratedScenarioRef:
    payload = {
        "scenario_id": "scenario-full-auto-001",
        "source": AiSandboxGeneratedScenarioSource.GENERATED,
        "title": "雾港旅店的自动斗蛐蛐",
        "public_premise_fingerprint": "fp-public-premise-001",
        "kp_only_truth_fingerprint": "fp-kp-truth-001",
        "clue_graph_fingerprint": "fp-clue-graph-001",
        "content_notes_fingerprint": "fp-content-notes-001",
        "language": "zh-CN",
        "generated_by_profile_id": "local-fake",
        "metadata": {"scenario_contract": "fingerprint_only"},
    }
    payload.update(overrides)
    return AiSandboxGeneratedScenarioRef.build(**payload)


def _party_ref(actor_ids: tuple[str, ...] = ("investigator-1", "investigator-2"), **overrides: object) -> AiSandboxGeneratedPartyRef:
    payload = {
        "party_id": "party-full-auto-001",
        "investigator_count": len(actor_ids),
        "actor_ids": actor_ids,
        "public_profiles_fingerprint": "fp-public-profiles-001",
        "private_profiles_fingerprint": "fp-private-profiles-001",
        "model_profile_fingerprints": {
            actor_id: f"fp-model-{actor_id}" for actor_id in actor_ids
        },
        "metadata": {"party_contract": "fingerprint_only"},
    }
    payload.update(overrides)
    return AiSandboxGeneratedPartyRef.build(**payload)


def _actor(
    actor_id: str,
    *,
    role: AiSandboxActorRole,
    order: int,
    **overrides: object,
) -> AiSandboxFullAutoActorPlan:
    payload = {
        "actor_id": actor_id,
        "display_name": "Keeper" if role == AiSandboxActorRole.KEEPER else actor_id,
        "role": role,
        "order": order,
        "model_profile_id": "local-fake",
        "public_profile_fingerprint": f"fp-public-{actor_id}",
        "private_profile_fingerprint": f"fp-private-{actor_id}",
        "visibility_scope": "keeper_only" if role == AiSandboxActorRole.KEEPER else "actor_private",
        "is_ai_controlled": True,
        "metadata": {"actor_contract": "fingerprint_only"},
    }
    payload.update(overrides)
    return AiSandboxFullAutoActorPlan.build(**payload)


def _keeper(**overrides: object) -> AiSandboxFullAutoActorPlan:
    payload = {"actor_id": "keeper", "role": AiSandboxActorRole.KEEPER, "order": 1}
    payload.update(overrides)
    return _actor(
        str(payload.pop("actor_id")),
        role=payload.pop("role"),
        order=int(payload.pop("order")),
        **payload,
    )


def _player(actor_id: str, order: int, **overrides: object) -> AiSandboxFullAutoActorPlan:
    return _actor(actor_id, role=AiSandboxActorRole.PLAYER, order=order, **overrides)


def _model_profile(**overrides: object) -> AiSandboxFullAutoModelProfileRef:
    payload = {
        "profile_id": "local-fake",
        "provider_kind": "fake",
        "endpoint_ref": "local-ref",
        "model_name_fingerprint": "fp-model-name-001",
        "temperature_profile": "cautious",
        "max_output_tokens": 768,
        "metadata": {"profile_contract": "fingerprint_only"},
    }
    payload.update(overrides)
    return AiSandboxFullAutoModelProfileRef.build(**payload)


def _loop_policy(**overrides: object) -> AiSandboxFullAutoLoopPolicy:
    payload = {
        "max_rounds": 3,
        "max_investigators": 4,
        "allow_ai_kp": True,
        "allow_ai_players": True,
        "stop_on_safety": True,
        "stop_on_combat_or_san": True,
        "stop_on_dice_required": True,
        "stop_on_repeated_action_loop": True,
        "drift_warning_ack": True,
        "sandbox_only_ack": True,
        "non_authoritative_ack": True,
    }
    payload.update(overrides)
    return AiSandboxFullAutoLoopPolicy(**payload)


def _safety_policy(**overrides: object) -> AiSandboxFullAutoSafetyPolicy:
    payload = {
        "require_visibility_validation": True,
        "require_secret_scan": True,
        "require_raw_output_sanitization": True,
        "require_human_review_for_handoff": True,
        "forbid_canonical_mutation": True,
        "forbid_auto_approve": True,
        "forbid_table_loop": True,
    }
    payload.update(overrides)
    return AiSandboxFullAutoSafetyPolicy(**payload)


def _request(
    *,
    player_ids: tuple[str, ...] = ("investigator-1", "investigator-2"),
    actors: tuple[AiSandboxFullAutoActorPlan, ...] | None = None,
    scenario_ref: AiSandboxGeneratedScenarioRef | None = None,
    party_ref: AiSandboxGeneratedPartyRef | None = None,
    **overrides: object,
) -> AiSandboxFullAutoRunRequest:
    scenario = _scenario_ref() if scenario_ref is None else scenario_ref
    party = _party_ref(player_ids) if party_ref is None else party_ref
    actor_tuple = actors or (
        _keeper(order=1),
        *tuple(_player(actor_id, order=index + 2) for index, actor_id in enumerate(player_ids)),
    )
    payload = {
        "run_id": "full-auto-run-001",
        "mode": AiSandboxFullAutoMode.FAKE_MODEL,
        "scenario_ref": scenario,
        "party_ref": party,
        "actors": actor_tuple,
        "model_profiles": (_model_profile(),),
        "loop_policy": _loop_policy(),
        "safety_policy": _safety_policy(),
        "output_dir": "build-artifacts/local-model-baseline/phase18b",
        "requested_by": "test",
        "metadata": {"phase": "18b"},
    }
    payload.update(overrides)
    return AiSandboxFullAutoRunRequest.build(**payload)


def _request_missing_scenario_ref() -> AiSandboxFullAutoRunRequest:
    return AiSandboxFullAutoRunRequest.build(
        run_id="full-auto-run-001",
        mode=AiSandboxFullAutoMode.FAKE_MODEL,
        scenario_ref=None,
        party_ref=_party_ref(),
        actors=(_keeper(order=1), _player("investigator-1", order=2), _player("investigator-2", order=3)),
        model_profiles=(_model_profile(),),
        loop_policy=_loop_policy(),
        safety_policy=_safety_policy(),
        output_dir="build-artifacts/local-model-baseline/phase18b",
    )


def _request_missing_party_ref() -> AiSandboxFullAutoRunRequest:
    return AiSandboxFullAutoRunRequest.build(
        run_id="full-auto-run-001",
        mode=AiSandboxFullAutoMode.FAKE_MODEL,
        scenario_ref=_scenario_ref(),
        party_ref=None,
        actors=(_keeper(order=1), _player("investigator-1", order=2), _player("investigator-2", order=3)),
        model_profiles=(_model_profile(),),
        loop_policy=_loop_policy(),
        safety_policy=_safety_policy(),
        output_dir="build-artifacts/local-model-baseline/phase18b",
    )


def _codes(result) -> set[str]:
    return {violation.code.value for violation in result.violations}


def test_valid_run_request_builds_plan_with_one_kp_and_two_pl() -> None:
    plan = AiSandboxFullAutoRunPolicy().build_plan(_request())

    assert plan.can_start is True
    assert [actor.actor_id for actor in plan.actors_in_order] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_valid_run_request_builds_plan_with_one_kp_and_four_pl() -> None:
    player_ids = ("investigator-1", "investigator-2", "investigator-3", "investigator-4")

    result = AiSandboxFullAutoRunPolicy().validate_request(_request(player_ids=player_ids))

    assert result.is_valid is True


def test_rejects_zero_kp() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(actors=(_player("investigator-1", order=1), _player("investigator-2", order=2)))
    )

    assert AiSandboxFullAutoViolationCode.INVALID_KEEPER_COUNT.value in _codes(result)


def test_rejects_two_kp() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(
            actors=(
                _keeper(actor_id="keeper-1", order=1),
                _keeper(actor_id="keeper-2", order=2),
                _player("investigator-1", order=3),
                _player("investigator-2", order=4),
            )
        )
    )

    assert AiSandboxFullAutoViolationCode.INVALID_KEEPER_COUNT.value in _codes(result)


def test_rejects_fewer_than_two_pl() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(player_ids=("investigator-1",))
    )

    assert AiSandboxFullAutoViolationCode.INVALID_PLAYER_COUNT.value in _codes(result)


def test_rejects_more_than_four_pl() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(
            player_ids=(
                "investigator-1",
                "investigator-2",
                "investigator-3",
                "investigator-4",
                "investigator-5",
            )
        )
    )

    assert AiSandboxFullAutoViolationCode.INVALID_PLAYER_COUNT.value in _codes(result)


def test_rejects_duplicate_actor_ids() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-1", order=3),
            )
        )
    )

    assert AiSandboxFullAutoViolationCode.DUPLICATE_ACTOR_ID.value in _codes(result)


def test_rejects_duplicate_actor_order() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-2", order=2),
            )
        )
    )

    assert AiSandboxFullAutoViolationCode.DUPLICATE_ACTOR_ORDER.value in _codes(result)


def test_rejects_missing_scenario_ref() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(_request_missing_scenario_ref())

    assert AiSandboxFullAutoViolationCode.MISSING_SCENARIO_REF.value in _codes(result)


def test_rejects_missing_party_ref() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(_request_missing_party_ref())

    assert AiSandboxFullAutoViolationCode.MISSING_PARTY_REF.value in _codes(result)


def test_rejects_max_rounds_less_than_one() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(loop_policy=_loop_policy(max_rounds=0))
    )

    assert AiSandboxFullAutoViolationCode.INVALID_MAX_ROUNDS.value in _codes(result)


def test_rejects_max_rounds_too_high() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(loop_policy=_loop_policy(max_rounds=MAX_FULL_AUTO_ROUNDS + 1))
    )

    assert AiSandboxFullAutoViolationCode.INVALID_MAX_ROUNDS.value in _codes(result)


def test_requires_sandbox_only_ack() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(loop_policy=_loop_policy(sandbox_only_ack=False))
    )

    assert AiSandboxFullAutoViolationCode.SANDBOX_ONLY_ACK_REQUIRED.value in _codes(result)


def test_requires_non_authoritative_ack() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(loop_policy=_loop_policy(non_authoritative_ack=False))
    )

    assert AiSandboxFullAutoViolationCode.NON_AUTHORITATIVE_ACK_REQUIRED.value in _codes(result)


def test_requires_drift_warning_ack_for_multi_round() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(loop_policy=_loop_policy(max_rounds=2, drift_warning_ack=False))
    )

    assert AiSandboxFullAutoViolationCode.DRIFT_WARNING_ACK_REQUIRED.value in _codes(result)


def test_requires_forbid_canonical_mutation() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(forbid_canonical_mutation=False))
    )

    assert AiSandboxFullAutoViolationCode.CANONICAL_MUTATION_FORBIDDEN_REQUIRED.value in _codes(result)


def test_requires_forbid_auto_approve() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(forbid_auto_approve=False))
    )

    assert AiSandboxFullAutoViolationCode.AUTO_APPROVE_FORBIDDEN_REQUIRED.value in _codes(result)


def test_requires_forbid_table_loop() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(forbid_table_loop=False))
    )

    assert AiSandboxFullAutoViolationCode.TABLE_LOOP_FORBIDDEN_REQUIRED.value in _codes(result)


def test_requires_visibility_validation() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(require_visibility_validation=False))
    )

    assert AiSandboxFullAutoViolationCode.VISIBILITY_VALIDATION_REQUIRED.value in _codes(result)


def test_requires_secret_scan() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(require_secret_scan=False))
    )

    assert AiSandboxFullAutoViolationCode.SECRET_SCAN_REQUIRED.value in _codes(result)


def test_requires_raw_output_sanitization() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(require_raw_output_sanitization=False))
    )

    assert AiSandboxFullAutoViolationCode.RAW_OUTPUT_SANITIZATION_REQUIRED.value in _codes(result)


def test_requires_human_review_for_handoff() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(safety_policy=_safety_policy(require_human_review_for_handoff=False))
    )

    assert AiSandboxFullAutoViolationCode.HUMAN_REVIEW_FOR_HANDOFF_REQUIRED.value in _codes(result)


def test_rejects_output_dir_traversal() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(_request(output_dir="../escape"))

    assert AiSandboxFullAutoViolationCode.INVALID_OUTPUT_DIR.value in _codes(result)


def test_rejects_metadata_raw_context_marker() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(metadata={"debug": "raw_context"})
    )

    assert AiSandboxFullAutoViolationCode.RAW_MARKER_REJECTED.value in _codes(result)


def test_rejects_raw_provider_envelope_marker() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(metadata={"debug": "raw_provider_envelope"})
    )

    assert AiSandboxFullAutoViolationCode.RAW_MARKER_REJECTED.value in _codes(result)


def test_rejects_raw_model_output_marker() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(metadata={"debug": "raw_model_output"})
    )

    assert AiSandboxFullAutoViolationCode.RAW_MARKER_REJECTED.value in _codes(result)


def test_rejects_secret_private_marker() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(metadata={"debug": "private_notes AI_PLAYER_SECRET_MARKER"})
    )

    assert AiSandboxFullAutoViolationCode.SECRET_MARKER_REJECTED.value in _codes(result)


def test_rejects_api_key_or_bearer_token_in_model_metadata() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(model_profiles=(_model_profile(metadata={"api_key": "Bearer abc"}),))
    )

    assert AiSandboxFullAutoViolationCode.CREDENTIAL_MARKER_REJECTED.value in _codes(result)


def test_rejects_raw_kp_only_truth_in_scenario_metadata() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(scenario_ref=_scenario_ref(metadata={"kp_only_truth": "the raw truth"}))
    )

    assert AiSandboxFullAutoViolationCode.RAW_KP_TRUTH_REJECTED.value in _codes(result)


def test_rejects_raw_private_background_in_party_metadata() -> None:
    result = AiSandboxFullAutoRunPolicy().validate_request(
        _request(party_ref=_party_ref(metadata={"private_background": "raw private background"}))
    )

    assert AiSandboxFullAutoViolationCode.RAW_PRIVATE_BACKGROUND_REJECTED.value in _codes(result)


def test_plan_uses_fingerprints_only() -> None:
    payload = AiSandboxFullAutoRunPolicy().build_plan(_request()).to_payload()
    serialized = json.dumps(payload, ensure_ascii=False)

    assert "fp-kp-truth-001" in serialized
    assert "the raw truth" not in serialized
    assert "raw private background" not in serialized


def test_plan_has_not_authoritative_true() -> None:
    plan = AiSandboxFullAutoRunPolicy().build_plan(_request())

    assert plan.not_authoritative is True


def test_plan_has_canonical_state_mutated_false() -> None:
    plan = AiSandboxFullAutoRunPolicy().build_plan(_request())

    assert plan.canonical_state_mutated is False


def test_plan_requires_human_review_for_handoff() -> None:
    plan = AiSandboxFullAutoRunPolicy().build_plan(_request())

    assert plan.requires_human_review_for_handoff is True


def test_plan_fingerprint_deterministic() -> None:
    policy = AiSandboxFullAutoRunPolicy()

    assert policy.build_plan(_request()).plan_fingerprint == policy.build_plan(_request()).plan_fingerprint


def test_stop_reason_enum_includes_repeated_action_loop() -> None:
    assert AiSandboxFullAutoStopReason.REPEATED_ACTION_LOOP.value == "repeated_action_loop"


def test_stop_reason_enum_includes_combat_or_san_required() -> None:
    assert AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED.value == "combat_or_san_required"


def test_stop_reason_enum_includes_scenario_generation_failed() -> None:
    assert AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED.value == "scenario_generation_failed"


def test_stop_reason_enum_includes_actor_generation_failed() -> None:
    assert AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED.value == "actor_generation_failed"


def test_dependency_boundary_has_no_runtime_imports() -> None:
    source = Path(ai_sandbox_full_auto_run_contract.__file__).read_text(encoding="utf-8")
    import_lines = "\n".join(line for line in source.splitlines() if line.startswith("import ") or line.startswith("from "))

    forbidden = [
        "provider",
        "shim",
        "model_process",
        "process_manager",
        "SessionService",
        "repository",
        "review",
        "approve",
        "table_loop",
        "api",
        "electron",
        "db_probe",
    ]

    assert [marker for marker in forbidden if marker in import_lines] == []
