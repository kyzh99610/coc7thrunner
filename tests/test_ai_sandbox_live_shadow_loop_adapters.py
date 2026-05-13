from __future__ import annotations

from pathlib import Path

from coc_runner.application import ai_sandbox_live_shadow_loop_adapters
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveArtifactWritePlan,
    AiSandboxLiveArtifactWriterAdapter,
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveContextLoaderAdapter,
    AiSandboxLiveContextRef,
    AiSandboxLiveDbProbeAdapter,
    AiSandboxLiveDbProbeSnapshot,
    AiSandboxLiveDryRunClientAdapter,
    AiSandboxLiveDryRunCollectorAdapter,
    AiSandboxLiveDryRunRequest,
    AiSandboxLiveDryRunResult,
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveSafetyScanResult,
    AiSandboxLiveSafetyScannerAdapter,
    AiSandboxLiveShadowLoopPolicy,
    AiSandboxLiveShadowLoopRequest,
    AiSandboxLiveSyntheticMemoryAdapter,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryAdapter,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


def _request(**overrides: object) -> AiSandboxLiveShadowLoopRequest:
    payload = {
        "db_url": "sqlite:///./data/coc_runner.db",
        "session_id": "session-live-shadow-loop",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "base_state_version": 2,
        "keeper_actor_id": "keeper",
        "player_actor_ids": ("ai-investigator-1", "ai-investigator-2"),
        "max_rounds": 2,
        "base_url": "http://127.0.0.1:11500",
        "timeout_seconds": 15,
        "output_dir": "build-artifacts/local-model-baseline/phase15u",
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "allow_localhost_provider": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "metadata": {"kind": "live_shadow_loop_adapter_contract"},
    }
    payload.update(overrides)
    return AiSandboxLiveShadowLoopRequest.build(**payload)


def _codes(result) -> set[str]:
    return {error.code for error in result.errors}


def test_valid_live_request_validates() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request())

    assert result.is_valid is True
    assert result.policy_decision == "allow_live_adapter_contract"


def test_missing_db_url_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(db_url=""))

    assert "missing_db_url" in _codes(result)


def test_missing_session_id_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(session_id=""))

    assert "missing_session_id" in _codes(result)


def test_missing_keeper_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(keeper_actor_id=""))

    assert "missing_keeper" in _codes(result)


def test_player_count_zero_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(player_actor_ids=()))

    assert "invalid_player_count" in _codes(result)


def test_player_count_five_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(
            player_actor_ids=(
                "ai-investigator-1",
                "ai-investigator-2",
                "ai-investigator-3",
                "ai-investigator-4",
                "ai-investigator-5",
            )
        )
    )

    assert "invalid_player_count" in _codes(result)


def test_duplicate_actor_ids_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(player_actor_ids=("ai-investigator-1", "ai-investigator-1"))
    )

    assert "duplicate_actor_id" in _codes(result)


def test_negative_base_state_version_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(base_state_version=-1)
    )

    assert "invalid_base_state_version" in _codes(result)


def test_max_rounds_zero_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(max_rounds=0))

    assert "invalid_max_rounds" in _codes(result)


def test_max_rounds_three_rejected_for_first_live_prototype() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(max_rounds=3))

    assert "invalid_max_rounds" in _codes(result)


def test_non_localhost_base_url_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(base_url="https://example.com/v1/chat/completions")
    )

    assert "non_localhost_base_url" in _codes(result)


def test_missing_allow_localhost_provider_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(allow_localhost_provider=False)
    )

    assert "allow_localhost_provider_required" in _codes(result)


def test_missing_shadow_preview_ack_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(shadow_preview_ack=False)
    )

    assert "shadow_preview_not_acknowledged" in _codes(result)


def test_missing_drift_warning_ack_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(drift_warning_ack=False)
    )

    assert "drift_warning_not_acknowledged" in _codes(result)


def test_dry_run_only_false_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(dry_run_only=False))

    assert "dry_run_only_required" in _codes(result)


def test_no_auto_approve_false_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(no_auto_approve=False)
    )

    assert "no_auto_approve_required" in _codes(result)


def test_no_table_loop_false_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(_request(no_table_loop=False))

    assert "no_table_loop_required" in _codes(result)


def test_no_review_enqueue_false_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(no_review_enqueue=False)
    )

    assert "no_review_enqueue_required" in _codes(result)


def test_timeout_seconds_zero_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(timeout_seconds=0)
    )

    assert "invalid_timeout_seconds" in _codes(result)


def test_timeout_seconds_too_high_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(timeout_seconds=121)
    )

    assert "invalid_timeout_seconds" in _codes(result)


def test_output_dir_with_traversal_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(output_dir="build-artifacts/../unsafe")
    )

    assert "unsafe_output_dir" in _codes(result)


def test_raw_secret_or_provider_marker_in_metadata_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(metadata={"raw": "raw_context AI_PLAYER_SECRET_MARKER raw_provider_envelope"})
    )

    assert "raw_marker_rejected" in _codes(result)


def test_autonomous_authoritative_and_table_loop_markers_rejected() -> None:
    result = AiSandboxLiveShadowLoopPolicy().validate_request(
        _request(metadata={"mode": "autonomous authoritative table-loop auto approve enabled"})
    )

    codes = _codes(result)
    assert "authoritative_marker_rejected" in codes
    assert "table_loop_marker_rejected" in codes


def test_context_ref_exposes_fingerprint_but_no_raw_context_field() -> None:
    context = AiSandboxLiveContextRef(
        session_id="session-live-shadow-loop",
        actor_id="keeper",
        role=AiSandboxActorRole.KEEPER,
        base_state_version=2,
        context_fingerprint="context-fp",
        state_version=2,
    )

    assert context.context_fingerprint == "context-fp"
    assert not hasattr(context, "raw_context")


def test_visible_summary_ref_includes_synthetic_memory_fingerprint() -> None:
    summary = AiSandboxLiveVisibleSummaryRef(
        actor_id="ai-investigator-1",
        role=AiSandboxActorRole.PLAYER,
        round_index=1,
        state_version=2,
        context_fingerprint="context-fp",
        summary_fingerprint="summary-fp",
        synthetic_memory_fingerprint="synthetic-memory-fp",
    )

    assert summary.synthetic_memory_fingerprint == "synthetic-memory-fp"


def test_dry_run_request_requires_boundary_flags_true() -> None:
    request = AiSandboxLiveDryRunRequest(
        actor_id="ai-investigator-1",
        role=AiSandboxActorRole.PLAYER,
        round_index=1,
        base_url="http://127.0.0.1:11500",
        timeout_seconds=15,
        visible_summary_fingerprint="summary-fp",
        synthetic_memory_fingerprint="memory-fp",
        dry_run_only=False,
        no_auto_approve=False,
        no_table_loop=False,
    )

    assert request.dry_run_only is True
    assert request.no_auto_approve is True
    assert request.no_table_loop is True


def test_dry_run_result_has_no_raw_provider_output_field() -> None:
    result = AiSandboxLiveDryRunResult(
        status=AiSandboxLiveDryRunStatus.COMPLETED,
        sanitized_result={"proposal": {"summary": "sanitized only"}},
        proposal_fingerprint="proposal-fp",
    )

    assert not hasattr(result, "raw_provider_output")
    assert "raw_model_output" not in str(result.sanitized_result)


def test_collected_proposal_has_no_raw_model_output_field() -> None:
    proposal = AiSandboxLiveCollectedProposal(
        actor_id="keeper",
        role=AiSandboxActorRole.KEEPER,
        round_index=1,
        summary="KP reviews visible boundaries.",
        action_label="inspect_visible_boundary",
        rationale_summary="human review required",
        proposal_fingerprint="proposal-fp",
        validation_status="valid",
    )

    assert proposal.proposal_fingerprint == "proposal-fp"
    assert not hasattr(proposal, "raw_model_output")


def test_synthetic_memory_digest_exposes_counts_fingerprint_not_raw_text() -> None:
    digest = AiSandboxLiveSyntheticMemoryDigest(
        memory_fingerprint="memory-fp",
        visible_public_count=2,
        keeper_only_count=1,
        actor_private_count=1,
        character_count=120,
        budget_remaining=8,
        drift_risk_level="medium",
    )

    assert digest.memory_fingerprint == "memory-fp"
    assert digest.visible_public_count == 2
    assert not hasattr(digest, "raw_memory_text")


def test_db_probe_snapshot_compare_detects_unchanged() -> None:
    snapshot = AiSandboxLiveDbProbeSnapshot(
        state_version=2,
        draft_count=0,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )

    assert snapshot.unchanged_from(snapshot) is True


def test_db_probe_snapshot_compare_detects_changed_counts() -> None:
    before = AiSandboxLiveDbProbeSnapshot(
        state_version=2,
        draft_count=0,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )
    after = AiSandboxLiveDbProbeSnapshot(
        state_version=2,
        draft_count=1,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )

    assert after.unchanged_from(before) is False


def test_artifact_write_plan_derives_expected_output_paths() -> None:
    plan = AiSandboxLiveArtifactWritePlan.planned_for(
        "build-artifacts/local-model-baseline/phase15u"
    )

    assert plan.read_model_json_path.endswith("live-shadow-loop-read-model.json")
    assert plan.markdown_path.endswith("live-shadow-loop-preview.md")
    assert plan.html_path.endswith("live-shadow-loop-report.html")
    assert plan.run_summary_path.endswith("live-shadow-loop-run-summary.md")
    assert plan.smoke_placeholder_path.endswith("live-shadow-loop-smoke-placeholder.json")


def test_safety_scan_result_records_marker_counts() -> None:
    result = AiSandboxLiveSafetyScanResult(
        is_safe=False,
        violation_codes=("raw_marker_rejected",),
        marker_counts={"raw_context": 1},
        sanitized_summary="unsafe marker redacted",
    )

    assert result.marker_counts["raw_context"] == 1
    assert result.sanitized_summary == "unsafe marker redacted"


class _FakeContextLoader:
    def load_context(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
    ) -> AiSandboxLiveContextRef:
        return AiSandboxLiveContextRef(
            session_id=request.session_id,
            actor_id=actor_id,
            role=role,
            base_state_version=request.base_state_version,
            context_fingerprint=f"context-{actor_id}",
            state_version=request.base_state_version,
        )


class _FakeVisibleSummaryAdapter:
    def build_visible_summary(
        self,
        *,
        context: AiSandboxLiveContextRef,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryRef:
        return AiSandboxLiveVisibleSummaryRef(
            actor_id=context.actor_id,
            role=context.role,
            round_index=round_index,
            state_version=context.state_version,
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=f"summary-{context.actor_id}",
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
        )


class _FakeDryRunClient:
    def run_dry_run(
        self,
        *,
        request: AiSandboxLiveDryRunRequest,
    ) -> AiSandboxLiveDryRunResult:
        return AiSandboxLiveDryRunResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            sanitized_result={"actor_id": request.actor_id, "proposal": {"summary": "ok"}},
            proposal_fingerprint="proposal-fp",
        )


class _FakeCollector:
    def collect(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result,
    ) -> AiSandboxLiveCollectedProposal:
        return AiSandboxLiveCollectedProposal(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            summary="sanitized proposal",
            action_label="observe",
            rationale_summary="review required",
            proposal_fingerprint="proposal-fp",
            validation_status="valid",
        )


class _FakeMemoryAdapter:
    def digest_for_actor(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        return AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"memory-{actor_id}-{round_index}",
            visible_public_count=0,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=0,
            budget_remaining=12,
            drift_risk_level="low",
        )

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        return AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"memory-after-{proposal.proposal_fingerprint}",
            visible_public_count=1,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=len(proposal.summary),
            budget_remaining=11,
            drift_risk_level="low",
        )


class _FakeDbProbe:
    def snapshot(self, *, session_id: str) -> AiSandboxLiveDbProbeSnapshot:
        return AiSandboxLiveDbProbeSnapshot(
            state_version=2,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=4,
            fingerprint=f"db-{session_id}",
        )


class _FakeArtifactWriter:
    def plan_artifacts(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
    ) -> AiSandboxLiveArtifactWritePlan:
        return AiSandboxLiveArtifactWritePlan.planned_for(request.output_dir)


class _FakeSafetyScanner:
    def scan_text(self, *, text: str, field: str) -> AiSandboxLiveSafetyScanResult:
        hit = "raw_context" in text
        return AiSandboxLiveSafetyScanResult(
            is_safe=not hit,
            violation_codes=("raw_marker_rejected",) if hit else (),
            marker_counts={"raw_context": 1} if hit else {},
            sanitized_summary="redacted" if hit else "safe",
        )


def test_adapter_protocols_are_type_checkable_with_fake_implementations() -> None:
    assert isinstance(_FakeContextLoader(), AiSandboxLiveContextLoaderAdapter)
    assert isinstance(_FakeVisibleSummaryAdapter(), AiSandboxLiveVisibleSummaryAdapter)
    assert isinstance(_FakeDryRunClient(), AiSandboxLiveDryRunClientAdapter)
    assert isinstance(_FakeCollector(), AiSandboxLiveDryRunCollectorAdapter)
    assert isinstance(_FakeMemoryAdapter(), AiSandboxLiveSyntheticMemoryAdapter)
    assert isinstance(_FakeDbProbe(), AiSandboxLiveDbProbeAdapter)
    assert isinstance(_FakeArtifactWriter(), AiSandboxLiveArtifactWriterAdapter)
    assert isinstance(_FakeSafetyScanner(), AiSandboxLiveSafetyScannerAdapter)


def test_module_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_adapters.__file__).read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_module_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_adapters.__file__).read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_adapters.__file__).read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
