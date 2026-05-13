from __future__ import annotations

from pathlib import Path

from coc_runner.application import ai_sandbox_shadow_loop_contract
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowArtifactWriterPort,
    AiSandboxShadowCollectedProposal,
    AiSandboxShadowContextLoaderPort,
    AiSandboxShadowContextReference,
    AiSandboxShadowDbStateProbePort,
    AiSandboxShadowDryRunClientPort,
    AiSandboxShadowDryRunCollectorPort,
    AiSandboxShadowDryRunPortResult,
    AiSandboxShadowLoopActorStep,
    AiSandboxShadowLoopArtifactManifest,
    AiSandboxShadowLoopDbProbeSnapshot,
    AiSandboxShadowLoopPolicy,
    AiSandboxShadowLoopRequest,
    AiSandboxShadowLoopRunResult,
    AiSandboxShadowLoopRunStatus,
    AiSandboxShadowLoopStepStatus,
    AiSandboxShadowLoopStopPolicy,
    AiSandboxShadowLoopStopReason,
    AiSandboxShadowLoopWarning,
    AiSandboxShadowMemoryDigest,
    AiSandboxShadowMemoryStorePort,
    AiSandboxShadowReadModelPort,
    AiSandboxShadowSafetyScanResult,
    AiSandboxShadowSafetyScannerPort,
    AiSandboxShadowVisibleSummaryPort,
    AiSandboxShadowVisibleSummaryReference,
)
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
    AiSandboxShadowMemoryVisibility,
)


def _request(**overrides: object) -> AiSandboxShadowLoopRequest:
    payload = {
        "session_id": "session-shadow-loop",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "base_state_version": 2,
        "keeper_actor_id": "keeper",
        "player_actor_ids": ("ai-investigator-1", "ai-investigator-2"),
        "max_rounds": 2,
        "base_url": "http://127.0.0.1:11500",
        "timeout_seconds": 15,
        "output_dir": "build-artifacts/local-model-baseline/phase15n",
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "metadata": {"kind": "shadow_loop_contract"},
    }
    payload.update(overrides)
    return AiSandboxShadowLoopRequest.build(**payload)


def _codes(result) -> set[str]:
    return {error.code for error in result.errors}


def _memory_entry() -> AiSandboxShadowMemoryEntry:
    return AiSandboxShadowMemoryEntry.build(
        entry_id="memory-1",
        round_index=1,
        actor_id="ai-investigator-1",
        role=AiSandboxActorRole.PLAYER,
        summary="调查员查看旧账册。",
        action_label="inspect ledger",
        visibility=AiSandboxShadowMemoryVisibility.PUBLIC,
        not_authoritative=True,
    )


def test_valid_request_validates() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request())

    assert result.is_valid is True
    assert result.policy_decision == "allow_contract"


def test_missing_session_id_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request(session_id=""))

    assert "missing_session_id" in _codes(result)


def test_missing_keeper_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request(keeper_actor_id=""))

    assert "missing_keeper" in _codes(result)


def test_player_count_zero_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request(player_actor_ids=()))

    assert "invalid_player_count" in _codes(result)


def test_player_count_five_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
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
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(player_actor_ids=("ai-investigator-1", "ai-investigator-1"))
    )

    assert "duplicate_actor_id" in _codes(result)


def test_negative_base_state_version_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(base_state_version=-1)
    )

    assert "invalid_base_state_version" in _codes(result)


def test_max_rounds_zero_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request(max_rounds=0))

    assert "invalid_max_rounds" in _codes(result)


def test_max_rounds_four_rejected_for_first_prototype() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request(max_rounds=4))

    assert "invalid_max_rounds" in _codes(result)


def test_missing_shadow_preview_ack_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(shadow_preview_ack=False)
    )

    assert "shadow_preview_not_acknowledged" in _codes(result)


def test_missing_drift_warning_ack_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(drift_warning_ack=False)
    )

    assert "drift_warning_not_acknowledged" in _codes(result)


def test_non_localhost_base_url_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(base_url="https://example.com/v1/chat/completions")
    )

    assert "non_localhost_base_url" in _codes(result)


def test_dry_run_only_false_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(_request(dry_run_only=False))

    assert "dry_run_only_required" in _codes(result)


def test_no_auto_approve_false_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(no_auto_approve=False)
    )

    assert "no_auto_approve_required" in _codes(result)


def test_authoritative_autonomous_table_loop_and_raw_markers_rejected() -> None:
    result = AiSandboxShadowLoopPolicy().validate_request(
        _request(
            output_dir="build-artifacts/table-loop-output",
            metadata={
                "mode": "autonomous authoritative",
                "raw": "raw_context",
            },
        )
    )

    codes = _codes(result)
    assert "authoritative_marker_rejected" in codes
    assert "table_loop_marker_rejected" in codes
    assert "raw_marker_rejected" in codes


def test_build_plan_produces_keeper_then_players_actor_order() -> None:
    plan = AiSandboxShadowLoopPolicy().build_plan(_request())

    assert plan.actor_order == ("keeper", "ai-investigator-1", "ai-investigator-2")


def test_plan_has_round_indexes_one_through_max_rounds() -> None:
    plan = AiSandboxShadowLoopPolicy().build_plan(_request(max_rounds=3))

    assert plan.expected_round_indexes == (1, 2, 3)


def test_plan_includes_required_invariant_flags() -> None:
    plan = AiSandboxShadowLoopPolicy().build_plan(_request())

    assert plan.not_authoritative is True
    assert plan.canonical_state_mutated is False
    assert plan.requires_human_review is True


def test_artifact_manifest_includes_expected_target_names() -> None:
    manifest = AiSandboxShadowLoopPolicy().build_plan(_request()).artifact_manifest

    assert manifest.read_model_json.endswith("shadow-loop-read-model.json")
    assert manifest.preview_markdown.endswith("shadow-loop-preview.md")
    assert manifest.report_html.endswith("shadow-loop-report.html")
    assert manifest.smoke_json.endswith("shadow-loop-smoke.json")
    assert manifest.smoke_png.endswith("shadow-loop-smoke.png")


def test_db_probe_snapshot_compare_unchanged_returns_true_for_same_snapshot() -> None:
    snapshot = AiSandboxShadowLoopDbProbeSnapshot(
        state_version=2,
        draft_count=0,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )

    assert snapshot.unchanged_from(snapshot) is True


def test_db_probe_snapshot_compare_detects_draft_count_change() -> None:
    before = AiSandboxShadowLoopDbProbeSnapshot(
        state_version=2,
        draft_count=0,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )
    after = AiSandboxShadowLoopDbProbeSnapshot(
        state_version=2,
        draft_count=1,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )

    assert after.unchanged_from(before) is False


def test_actor_step_result_can_represent_completed_step() -> None:
    step = AiSandboxShadowLoopActorStep.completed(
        actor_id="ai-investigator-1",
        role=AiSandboxActorRole.PLAYER,
        round_index=1,
        summary_fingerprint="summary-fp",
        proposal_fingerprint="proposal-fp",
        memory_entry_id="memory-1",
        elapsed_ms=42,
    )

    assert step.status == AiSandboxShadowLoopStepStatus.COMPLETED
    assert step.memory_entry_id == "memory-1"


def test_actor_step_result_can_represent_skipped_after_stop() -> None:
    step = AiSandboxShadowLoopActorStep.skipped_after_stop(
        actor_id="ai-investigator-2",
        role=AiSandboxActorRole.PLAYER,
        round_index=1,
        stop_reason=AiSandboxShadowLoopStopReason.SAFETY_STOP,
    )

    assert step.status == AiSandboxShadowLoopStepStatus.SKIPPED_AFTER_STOP
    assert step.stop_reason == AiSandboxShadowLoopStopReason.SAFETY_STOP


def test_loop_result_cannot_claim_canonical_state_mutated_true() -> None:
    result = AiSandboxShadowLoopRunResult(
        status=AiSandboxShadowLoopRunStatus.COMPLETED,
        stop_reason=AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED,
        rounds_completed=2,
        actor_steps=(),
        artifact_manifest=AiSandboxShadowLoopArtifactManifest.planned_for(
            "build-artifacts/local-model-baseline/phase15n"
        ),
        canonical_state_mutated=True,
        not_authoritative=False,
        requires_human_review=False,
    )

    assert result.canonical_state_mutated is False
    assert result.not_authoritative is True
    assert result.requires_human_review is True


def test_stop_policy_includes_repeated_action_loop() -> None:
    assert AiSandboxShadowLoopStopReason.REPEATED_ACTION_LOOP in (
        AiSandboxShadowLoopStopPolicy().stop_reasons()
    )


def test_stop_policy_includes_combat_or_san_required() -> None:
    assert AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED in (
        AiSandboxShadowLoopStopPolicy().stop_reasons()
    )


def test_stop_policy_includes_db_mutation_detected() -> None:
    assert AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED in (
        AiSandboxShadowLoopStopPolicy().stop_reasons()
    )


def test_warning_vocabulary_includes_synthetic_memory_may_drift() -> None:
    assert AiSandboxShadowLoopWarning.SYNTHETIC_MEMORY_MAY_DRIFT in (
        AiSandboxShadowLoopStopPolicy().warnings()
    )


class _FakeContextLoader:
    def load_context(
        self,
        *,
        session_id: str,
        actor_id: str,
        base_state_version: int,
    ) -> AiSandboxShadowContextReference:
        return AiSandboxShadowContextReference(
            session_id=session_id,
            actor_id=actor_id,
            base_state_version=base_state_version,
            context_fingerprint="context-fp",
        )


class _FakeVisibleSummaryBuilder:
    def build_visible_summary(
        self,
        *,
        actor_id: str,
        round_index: int,
        context: AiSandboxShadowContextReference,
        synthetic_memory_digest: AiSandboxShadowMemoryDigest,
    ) -> AiSandboxShadowVisibleSummaryReference:
        return AiSandboxShadowVisibleSummaryReference(
            actor_id=actor_id,
            round_index=round_index,
            state_version=context.base_state_version,
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=f"summary-{synthetic_memory_digest.digest_fingerprint}",
        )


class _FakeDryRunClient:
    def run_dry_run(
        self,
        *,
        actor_id: str,
        visible_summary: AiSandboxShadowVisibleSummaryReference,
        base_url: str,
        timeout_seconds: int,
    ) -> AiSandboxShadowDryRunPortResult:
        return AiSandboxShadowDryRunPortResult(
            sanitized_result={
                "actor_id": actor_id,
                "visible_summary_fingerprint": visible_summary.summary_fingerprint,
                "proposal": {"summary": "sanitized only", "action_label": "inspect"},
            },
            elapsed_ms=12,
        )


class _FakeCollector:
    def collect(
        self,
        *,
        actor_id: str,
        round_index: int,
        dry_run_result,
    ) -> AiSandboxShadowCollectedProposal:
        return AiSandboxShadowCollectedProposal(
            actor_id=actor_id,
            round_index=round_index,
            summary=str(dry_run_result["proposal"]["summary"]),
            action_label=str(dry_run_result["proposal"]["action_label"]),
            rationale="fake-port rationale",
            proposal_fingerprint="proposal-fp",
            validation_status="valid",
        )


class _FakeMemoryStore:
    def append(self, entry: AiSandboxShadowMemoryEntry) -> AiSandboxShadowMemoryDigest:
        return AiSandboxShadowMemoryDigest(
            entry_count=1,
            character_count=len(entry.summary),
            digest_fingerprint="memory-digest",
            budget_remaining=23,
        )

    def digest_for_actor(self, *, actor_id: str, round_index: int) -> AiSandboxShadowMemoryDigest:
        return AiSandboxShadowMemoryDigest(
            entry_count=0,
            character_count=0,
            digest_fingerprint=f"digest-{actor_id}-{round_index}",
            budget_remaining=24,
        )


class _FakeReadModelBuilder:
    def build_read_model(self, *, plan, memory_entries):
        return {"rounds": len(plan.expected_round_indexes), "memory": len(memory_entries)}


class _FakeArtifactWriter:
    def write_artifacts(self, *, plan, run_result, read_model):
        return plan.artifact_manifest


class _FakeSafetyScanner:
    def scan_text(self, *, text: str, field: str) -> AiSandboxShadowSafetyScanResult:
        return AiSandboxShadowSafetyScanResult(is_safe="raw_context" not in text, violations=())


class _FakeDbProbe:
    def snapshot(self, *, session_id: str) -> AiSandboxShadowLoopDbProbeSnapshot:
        return AiSandboxShadowLoopDbProbeSnapshot(
            state_version=2,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=4,
            fingerprint=f"{session_id}-db",
        )


def test_port_protocols_are_type_checkable_with_fake_implementations() -> None:
    assert isinstance(_FakeContextLoader(), AiSandboxShadowContextLoaderPort)
    assert isinstance(_FakeVisibleSummaryBuilder(), AiSandboxShadowVisibleSummaryPort)
    assert isinstance(_FakeDryRunClient(), AiSandboxShadowDryRunClientPort)
    assert isinstance(_FakeCollector(), AiSandboxShadowDryRunCollectorPort)
    assert isinstance(_FakeMemoryStore(), AiSandboxShadowMemoryStorePort)
    assert isinstance(_FakeReadModelBuilder(), AiSandboxShadowReadModelPort)
    assert isinstance(_FakeArtifactWriter(), AiSandboxShadowArtifactWriterPort)
    assert isinstance(_FakeSafetyScanner(), AiSandboxShadowSafetyScannerPort)
    assert isinstance(_FakeDbProbe(), AiSandboxShadowDbStateProbePort)


def test_fake_db_probe_port_returns_snapshots_without_db_import() -> None:
    snapshot = _FakeDbProbe().snapshot(session_id="session-shadow-loop")

    assert snapshot.fingerprint == "session-shadow-loop-db"
    assert snapshot.draft_count == 0


def test_fake_dry_run_port_exposes_sanitized_result_only() -> None:
    context = _FakeContextLoader().load_context(
        session_id="session-shadow-loop",
        actor_id="ai-investigator-1",
        base_state_version=2,
    )
    summary = _FakeVisibleSummaryBuilder().build_visible_summary(
        actor_id="ai-investigator-1",
        round_index=1,
        context=context,
        synthetic_memory_digest=AiSandboxShadowMemoryDigest(
            entry_count=0,
            character_count=0,
            digest_fingerprint="empty",
            budget_remaining=24,
        ),
    )
    result = _FakeDryRunClient().run_dry_run(
        actor_id="ai-investigator-1",
        visible_summary=summary,
        base_url="http://127.0.0.1:11500",
        timeout_seconds=15,
    )

    assert "raw_context" not in str(result.sanitized_result)
    assert "raw_model_output" not in str(result.sanitized_result)
    assert result.provider_error is None


def test_module_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_loop_contract.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_module_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_shadow_loop_contract.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_loop_contract.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
