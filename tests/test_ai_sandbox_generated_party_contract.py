from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxGeneratedPartyRef,
)
from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedInvestigatorProfileRef,
    AiSandboxGeneratedKpProfileRef,
    AiSandboxGeneratedModelBindingRef,
    AiSandboxGeneratedPartyArtifact,
    AiSandboxGeneratedPartyPolicy,
    AiSandboxGeneratedPartyViolationCode,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


POLICY = AiSandboxGeneratedPartyPolicy()


def _binding(
    binding_id: str = "binding-investigator-1",
    *,
    model_profile_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=model_profile_id or f"profile-{binding_id}",
        provider_kind="fake_model",
        model_name_fingerprint=f"fp-model-{binding_id}",
        temperature_profile="balanced",
        max_output_tokens=700,
        metadata=metadata or {"profile_kind": "sandbox_test"},
    )


def _kp(**overrides: Any) -> AiSandboxGeneratedKpProfileRef:
    data: dict[str, Any] = {
        "actor_id": "keeper",
        "display_name": "AI KP",
        "public_style_fingerprint": "fp-kp-public-style",
        "kp_only_style_fingerprint": "fp-kp-only-style",
        "model_binding_id": "binding-kp",
        "language": "zh-CN",
        "metadata": {"scope": "kp_profile_ref"},
    }
    data.update(overrides)
    return AiSandboxGeneratedKpProfileRef.build(**data)


def _investigator(actor_id: str = "investigator-1", **overrides: Any) -> (
    AiSandboxGeneratedInvestigatorProfileRef
):
    data: dict[str, Any] = {
        "actor_id": actor_id,
        "display_name": f"调查员 {actor_id}",
        "archetype": "archivist",
        "occupation": "librarian",
        "public_background_fingerprint": f"fp-public-{actor_id}",
        "private_background_fingerprint": f"fp-private-{actor_id}",
        "motivation_fingerprint": f"fp-motivation-{actor_id}",
        "risk_tolerance": "medium",
        "social_style": "careful",
        "investigation_style": "evidence_first",
        "skill_focus_tags": ("library_use", "psychology"),
        "relationship_hook_fingerprint": f"fp-hook-{actor_id}",
        "model_binding_id": f"binding-{actor_id}",
        "language": "zh-CN",
        "metadata": {"scope": "investigator_profile_ref"},
    }
    data.update(overrides)
    return AiSandboxGeneratedInvestigatorProfileRef.build(**data)


def _artifact(
    *,
    investigators: tuple[AiSandboxGeneratedInvestigatorProfileRef, ...] | None = None,
    model_bindings: tuple[AiSandboxGeneratedModelBindingRef, ...] | None = None,
    **overrides: Any,
) -> AiSandboxGeneratedPartyArtifact:
    profiles = investigators or (
        _investigator("investigator-1"),
        _investigator("investigator-2"),
    )
    bindings = model_bindings or (
        _binding("binding-kp", model_profile_id="profile-kp"),
        *(
            _binding(
                profile.model_binding_id,
                model_profile_id=f"profile-{profile.actor_id}",
            )
            for profile in profiles
        ),
    )
    data: dict[str, Any] = {
        "party_id": "party-generated-001",
        "language": "zh-CN",
        "kp_profile": _kp(),
        "investigator_profiles": profiles,
        "model_bindings": bindings,
        "party_public_summary_fingerprint": "fp-party-public-summary",
        "party_private_summary_fingerprint": "fp-party-private-summary",
        "generation_profile_id": "party-generator-fake",
        "metadata": {"contract": "generated_party"},
    }
    data.update(overrides)
    return AiSandboxGeneratedPartyArtifact.build(**data)


def _codes(artifact: AiSandboxGeneratedPartyArtifact) -> set[
    AiSandboxGeneratedPartyViolationCode
]:
    return {violation.code for violation in POLICY.validate_artifact(artifact).violations}


def _assert_invalid(
    artifact: AiSandboxGeneratedPartyArtifact,
    code: AiSandboxGeneratedPartyViolationCode,
) -> None:
    validation = POLICY.validate_artifact(artifact)
    assert not validation.is_valid
    assert code in {violation.code for violation in validation.violations}


def _payload_text(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def test_valid_party_with_one_kp_and_two_pl_validates() -> None:
    validation = POLICY.validate_artifact(_artifact())

    assert validation.is_valid
    assert validation.policy_decision == "allow_generated_party_contract"


def test_valid_party_with_one_kp_and_four_pl_validates() -> None:
    investigators = tuple(_investigator(f"investigator-{index}") for index in range(1, 5))
    validation = POLICY.validate_artifact(_artifact(investigators=investigators))

    assert validation.is_valid


def test_rejects_missing_party_id() -> None:
    _assert_invalid(
        _artifact(party_id=""),
        AiSandboxGeneratedPartyViolationCode.MISSING_PARTY_ID,
    )


def test_rejects_missing_language() -> None:
    _assert_invalid(
        _artifact(language=""),
        AiSandboxGeneratedPartyViolationCode.MISSING_LANGUAGE,
    )


def test_rejects_fewer_than_two_pl() -> None:
    _assert_invalid(
        _artifact(investigators=(_investigator("investigator-1"),)),
        AiSandboxGeneratedPartyViolationCode.INVALID_INVESTIGATOR_COUNT,
    )


def test_rejects_more_than_four_pl() -> None:
    investigators = tuple(_investigator(f"investigator-{index}") for index in range(1, 6))

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.INVALID_INVESTIGATOR_COUNT,
    )


def test_rejects_duplicate_actor_ids() -> None:
    duplicate = (
        _investigator("investigator-1"),
        _investigator("investigator-1"),
    )

    _assert_invalid(
        _artifact(investigators=duplicate),
        AiSandboxGeneratedPartyViolationCode.DUPLICATE_ACTOR_ID,
    )


def test_rejects_kp_actor_duplicated_in_pl() -> None:
    investigators = (
        _investigator("keeper"),
        _investigator("investigator-2"),
    )

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.KP_ACTOR_DUPLICATED,
    )


def test_rejects_investigator_missing_actor_id() -> None:
    investigators = (_investigator("", display_name="无编号调查员"), _investigator("investigator-2"))

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.MISSING_ACTOR_ID,
    )


def test_rejects_investigator_missing_display_name() -> None:
    investigators = (_investigator("investigator-1", display_name=""), _investigator("investigator-2"))

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.MISSING_DISPLAY_NAME,
    )


def test_rejects_missing_public_background_fingerprint() -> None:
    investigators = (
        _investigator("investigator-1", public_background_fingerprint=""),
        _investigator("investigator-2"),
    )

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.MISSING_PUBLIC_BACKGROUND_FINGERPRINT,
    )


def test_rejects_missing_private_background_fingerprint() -> None:
    investigators = (
        _investigator("investigator-1", private_background_fingerprint=""),
        _investigator("investigator-2"),
    )

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.MISSING_PRIVATE_BACKGROUND_FINGERPRINT,
    )


def test_rejects_missing_motivation_fingerprint() -> None:
    investigators = (
        _investigator("investigator-1", motivation_fingerprint=""),
        _investigator("investigator-2"),
    )

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.MISSING_MOTIVATION_FINGERPRINT,
    )


def test_rejects_missing_model_binding() -> None:
    investigators = (
        _investigator("investigator-1", model_binding_id=""),
        _investigator("investigator-2"),
    )

    _assert_invalid(
        _artifact(investigators=investigators),
        AiSandboxGeneratedPartyViolationCode.MISSING_MODEL_BINDING_ID,
    )


def test_rejects_model_binding_id_not_found() -> None:
    investigators = (
        _investigator("investigator-1", model_binding_id="binding-missing"),
        _investigator("investigator-2"),
    )
    bindings = (
        _binding("binding-kp", model_profile_id="profile-kp"),
        _binding("binding-investigator-1"),
        _binding("binding-investigator-2"),
    )

    _assert_invalid(
        _artifact(investigators=investigators, model_bindings=bindings),
        AiSandboxGeneratedPartyViolationCode.MODEL_BINDING_NOT_FOUND,
    )


def test_rejects_api_key_in_model_binding_metadata() -> None:
    artifact = _artifact(
        model_bindings=(
            _binding("binding-kp", model_profile_id="profile-kp"),
            _binding("binding-investigator-1", metadata={"api_key": "sk-test"}),
            _binding("binding-investigator-2"),
        )
    )

    _assert_invalid(artifact, AiSandboxGeneratedPartyViolationCode.CREDENTIAL_MARKER_REJECTED)


def test_rejects_bearer_token_in_model_metadata() -> None:
    artifact = _artifact(
        model_bindings=(
            _binding("binding-kp", model_profile_id="profile-kp"),
            _binding("binding-investigator-1", metadata={"authorization": "Bearer nope"}),
            _binding("binding-investigator-2"),
        )
    )

    _assert_invalid(artifact, AiSandboxGeneratedPartyViolationCode.CREDENTIAL_MARKER_REJECTED)


def test_rejects_raw_endpoint_secret_in_model_metadata() -> None:
    artifact = _artifact(
        model_bindings=(
            _binding("binding-kp", model_profile_id="profile-kp"),
            _binding(
                "binding-investigator-1",
                metadata={"raw_endpoint_secret": "localhost token"},
            ),
            _binding("binding-investigator-2"),
        )
    )

    _assert_invalid(artifact, AiSandboxGeneratedPartyViolationCode.CREDENTIAL_MARKER_REJECTED)


def test_rejects_raw_context_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "raw_context"}),
        AiSandboxGeneratedPartyViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_provider_envelope_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "raw_provider_envelope"}),
        AiSandboxGeneratedPartyViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_model_output_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "raw_model_output"}),
        AiSandboxGeneratedPartyViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_private_notes_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "private_notes"}),
        AiSandboxGeneratedPartyViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_ai_player_secret_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "AI_PLAYER_SECRET_MARKER"}),
        AiSandboxGeneratedPartyViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_secret_state_refs_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "secret_state_refs"}),
        AiSandboxGeneratedPartyViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_authoritative_apply_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "authoritative_apply"}),
        AiSandboxGeneratedPartyViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_rejects_enqueue_review_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "enqueue_review"}),
        AiSandboxGeneratedPartyViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_approve_action_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "approve_action"}),
        AiSandboxGeneratedPartyViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_table_loop_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "table_loop"}),
        AiSandboxGeneratedPartyViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_data_coc_runner_db_marker() -> None:
    _assert_invalid(
        _artifact(metadata={"bad": "D:/dev/coc7thrunner/data/coc_runner.db"}),
        AiSandboxGeneratedPartyViolationCode.PRODUCTION_DB_MARKER_REJECTED,
    )


def test_public_preview_excludes_private_background() -> None:
    preview = POLICY.to_public_preview(_artifact()).to_payload()
    text = _payload_text(preview)

    assert "private_background_fingerprint" not in text
    assert "fp-private-investigator-1" not in text
    assert "fp-private-investigator-2" not in text


def test_public_preview_excludes_kp_only_notes() -> None:
    preview = POLICY.to_public_preview(_artifact()).to_payload()
    text = _payload_text(preview)

    assert "kp_only_style_fingerprint" not in text
    assert "fp-kp-only-style" not in text
    assert "kp-only notes" not in text.lower()


def test_kp_preview_metadata_contains_counts_and_fingerprint_keys_only() -> None:
    preview = POLICY.to_kp_preview_metadata(_artifact()).to_payload()
    text = _payload_text(preview)

    assert preview["investigator_count"] == 2
    assert preview["private_profile_fingerprint_keys"] == [
        "investigator-1:private_background_fingerprint",
        "investigator-2:private_background_fingerprint",
    ]
    assert "private_notes" not in text
    assert "AI_PLAYER_SECRET_MARKER" not in text
    assert "raw private background" not in text


def test_player_private_preview_for_actor_a_excludes_actor_b() -> None:
    preview = POLICY.to_player_private_preview_metadata(
        _artifact(),
        "investigator-1",
    ).to_payload()
    text = _payload_text(preview)

    assert preview["actor_id"] == "investigator-1"
    assert "fp-private-investigator-1" in text
    assert "fp-motivation-investigator-1" in text
    assert "investigator-2" not in text
    assert "fp-private-investigator-2" not in text


def test_player_private_preview_unknown_actor_safe_failure() -> None:
    preview = POLICY.to_player_private_preview_metadata(_artifact(), "missing").to_payload()

    assert preview["is_found"] is False
    assert preview["error_code"] == "unknown_player_actor"
    assert preview["private_background_fingerprint"] is None
    assert preview["motivation_fingerprint"] is None


def test_converts_to_phase_18b_generated_party_ref() -> None:
    party_ref = POLICY.to_full_auto_party_ref(_artifact())

    assert isinstance(party_ref, AiSandboxGeneratedPartyRef)
    assert party_ref.party_id == "party-generated-001"
    assert party_ref.investigator_count == 2
    assert party_ref.actor_ids == ("investigator-1", "investigator-2")


def test_party_ref_contains_fingerprints_only() -> None:
    party_ref = POLICY.to_full_auto_party_ref(_artifact()).to_payload()
    text = _payload_text(party_ref)

    assert party_ref["public_profiles_fingerprint"] == "fp-party-public-summary"
    assert party_ref["private_profiles_fingerprint"] == "fp-party-private-summary"
    assert "private_notes" not in text
    assert "raw private background" not in text
    assert "AI_PLAYER_SECRET_MARKER" not in text


def test_actor_plan_conversion_gives_kp_first() -> None:
    plans = POLICY.to_full_auto_actor_plans(_artifact())

    assert plans[0].actor_id == "keeper"
    assert plans[0].role == AiSandboxActorRole.KEEPER
    assert plans[0].order == 0


def test_actor_plan_conversion_gives_two_to_four_pl_after_kp() -> None:
    investigators = tuple(_investigator(f"investigator-{index}") for index in range(1, 5))
    plans = POLICY.to_full_auto_actor_plans(_artifact(investigators=investigators))

    assert [plan.role for plan in plans[1:]] == [AiSandboxActorRole.PLAYER] * 4
    assert [plan.order for plan in plans] == [0, 1, 2, 3, 4]


def test_actor_plans_are_ai_controlled() -> None:
    plans = POLICY.to_full_auto_actor_plans(_artifact())

    assert all(plan.is_ai_controlled for plan in plans)


def test_model_profile_refs_contain_fingerprints_only() -> None:
    refs = POLICY.to_full_auto_model_profile_refs(_artifact())
    payloads = [ref.to_payload() for ref in refs]
    text = _payload_text(payloads)

    assert {payload["model_name_fingerprint"] for payload in payloads} == {
        "fp-model-binding-kp",
        "fp-model-binding-investigator-1",
        "fp-model-binding-investigator-2",
    }
    assert "llama" not in text
    assert "raw model name" not in text
    assert "raw_model_output" not in text


def test_model_profile_refs_exclude_secrets() -> None:
    artifact = _artifact(
        model_bindings=(
            _binding("binding-kp", model_profile_id="profile-kp", metadata={"api_key": "nope"}),
            _binding("binding-investigator-1", metadata={"authorization": "Bearer nope"}),
            _binding("binding-investigator-2", metadata={"raw_endpoint_secret": "nope"}),
        )
    )
    refs = POLICY.to_full_auto_model_profile_refs(artifact)
    text = _payload_text([ref.to_payload() for ref in refs])

    assert "api_key" not in text
    assert "Bearer" not in text
    assert "raw_endpoint_secret" not in text


def test_conversion_deterministic_fingerprint_and_ordering() -> None:
    first = POLICY.to_full_auto_party_ref(_artifact()).to_payload()
    second = POLICY.to_full_auto_party_ref(_artifact()).to_payload()
    plans = POLICY.to_full_auto_actor_plans(_artifact())

    assert first["metadata"]["party_artifact_fingerprint"] == second["metadata"][
        "party_artifact_fingerprint"
    ]
    assert [plan.actor_id for plan in plans] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_dependency_boundary_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_generated_party_contract.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
    )
    for marker in forbidden_import_fragments:
        assert marker not in import_lines
