from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coc_runner.application import ai_sandbox_one_round_live_shadow_loop_service
from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactBundle,
    AiSandboxLiveArtifactValidationResult,
    AiSandboxLiveArtifactWriteResult,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorResult,
    AiSandboxLiveCollectorValidationResult,
    AiSandboxLiveCollectorViolation,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientResult,
    AiSandboxLiveDryRunClientValidationResult,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_live_visible_summary_adapter import (
    AiSandboxLiveVisibleSummaryExportResult,
    AiSandboxLiveVisibleSummaryValidationResult,
    AiSandboxLiveVisibleSummaryViolation,
)
from coc_runner.application.ai_sandbox_one_round_live_shadow_loop_service import (
    AiSandboxOneRoundDbProbeSnapshotRef,
    AiSandboxOneRoundLiveShadowLoopAdapters,
    AiSandboxOneRoundLiveShadowLoopRequest,
    AiSandboxOneRoundLiveShadowLoopService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


class FakeDbProbeAdapter:
    def __init__(self, calls: list[str], *, fail_pre: bool = False, mutate_post: bool = False) -> None:
        self._calls = calls
        self._fail_pre = fail_pre
        self._mutate_post = mutate_post

    def snapshot(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        phase: str,
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        if phase == "pre" and self._fail_pre:
            return AiSandboxOneRoundDbProbeSnapshotRef.failure(
                session_id=request.session_id,
                error_code="state_version_mismatch",
            )
        fingerprint = "db-post-mutated" if phase == "post" and self._mutate_post else "db-fp"
        state_version = request.base_state_version + 1 if phase == "post" and self._mutate_post else request.base_state_version
        return AiSandboxOneRoundDbProbeSnapshotRef(
            session_id=request.session_id,
            state_version=state_version,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=4,
            fingerprint=fingerprint,
            metadata={"status": "ok"},
        )


class FakeVisibleSummaryAdapter:
    def __init__(self, calls: list[str], *, fail_role: AiSandboxActorRole | None = None) -> None:
        self._calls = calls
        self._fail_role = fail_role
        self.seen_digests: dict[str, str] = {}

    def export_visible_summary(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryExportResult:
        self.seen_digests[actor_id] = synthetic_memory_digest.memory_fingerprint
        if role == self._fail_role:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=AiSandboxLiveVisibleSummaryValidationResult(
                    is_valid=False,
                    errors=(
                        AiSandboxLiveVisibleSummaryViolation(
                            code="visible_summary_stale",
                            message="stale",
                            field="visible_summary",
                        ),
                    ),
                    policy_decision="reject_stale_visible_summary",
                ),
            )
        ref = AiSandboxLiveVisibleSummaryRef(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            state_version=request.base_state_version,
            context_fingerprint=f"context-{actor_id}",
            summary_fingerprint=f"summary-{actor_id}",
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={
                "actor_id": actor_id,
                "role": role.value,
                "synthetic_memory_fingerprint": synthetic_memory_digest.memory_fingerprint,
            },
        )
        return AiSandboxLiveVisibleSummaryExportResult(
            ok=True,
            visible_summary_ref=ref,
            validation=_visible_validation(True),
            summary=None,
            source_scope=("fake-live-one-round",),
            length=32,
        )


class FakeDryRunClientAdapter:
    def __init__(
        self,
        calls: list[str],
        *,
        status_by_role: dict[AiSandboxActorRole, AiSandboxLiveDryRunStatus] | None = None,
        unsafe_result: bool = False,
    ) -> None:
        self._calls = calls
        self._status_by_role = status_by_role or {}
        self._unsafe_result = unsafe_result
        self.call_counts: dict[str, int] = {}

    def run_dry_run(self, request: Any) -> AiSandboxLiveDryRunClientResult:
        self.call_counts[request.actor_id] = self.call_counts.get(request.actor_id, 0) + 1
        status = self._status_by_role.get(request.role, AiSandboxLiveDryRunStatus.COMPLETED)
        sanitized_result = {
            "result_status": "dry_run_valid",
            "proposal": {
                "kind": "investigate",
                "summary": f"{request.actor_id} proposes a fake live-adapter action.",
                "rationale": "Not authoritative.",
            },
            "trace": {
                "state_version_before": request.visible_summary_ref.state_version,
                "state_version_after": request.visible_summary_ref.state_version,
                "canonical_state_mutated": False,
            },
        }
        if self._unsafe_result:
            sanitized_result = {"raw_context": "AI_PLAYER_SECRET_MARKER"}
        return AiSandboxLiveDryRunClientResult(
            status=status,
            sanitized_result=sanitized_result,
            validation=_dry_run_validation(status == AiSandboxLiveDryRunStatus.COMPLETED),
            provider_error_code=None if status == AiSandboxLiveDryRunStatus.COMPLETED else status.value,
            elapsed_ms=11,
            proposal_fingerprint=f"proposal-{request.actor_id}",
            state_version=request.visible_summary_ref.state_version,
            context_fingerprint=request.visible_summary_ref.context_fingerprint,
            summary_fingerprint=request.visible_summary_ref.summary_fingerprint,
            synthetic_memory_fingerprint=request.visible_summary_ref.synthetic_memory_fingerprint,
            log_metadata={"transport": "fake", "no_retry": True},
        )


class FakeCollectorAdapter:
    def __init__(
        self,
        calls: list[str],
        *,
        fail_role: AiSandboxActorRole | None = None,
        unsafe_proposal_role: AiSandboxActorRole | None = None,
    ) -> None:
        self._calls = calls
        self._fail_role = fail_role
        self._unsafe_proposal_role = unsafe_proposal_role

    def collect(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: AiSandboxLiveDryRunClientResult,
    ) -> AiSandboxLiveCollectorResult:
        if role == self._fail_role:
            validation = AiSandboxLiveCollectorValidationResult(
                is_valid=False,
                errors=(
                    AiSandboxLiveCollectorViolation(
                        code="collector_mismatch",
                        message="collector mismatch",
                        field="sanitized_result",
                    ),
                ),
                policy_decision="collector_mismatch",
            )
            return AiSandboxLiveCollectorResult(
                status=AiSandboxLiveDryRunStatus.VALIDATION_REJECTED,
                validation=validation,
                collected_proposal=None,
                state_version=dry_run_result.state_version,
                context_fingerprint=dry_run_result.context_fingerprint,
                summary_fingerprint=dry_run_result.summary_fingerprint,
                synthetic_memory_fingerprint=dry_run_result.synthetic_memory_fingerprint,
            )
        proposal = _proposal(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            summary="raw_context should never reach artifacts" if role == self._unsafe_proposal_role else f"{actor_id} sanitized proposal.",
            proposal_fingerprint=dry_run_result.proposal_fingerprint or f"proposal-{actor_id}",
        )
        return AiSandboxLiveCollectorResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            validation=AiSandboxLiveCollectorValidationResult(
                is_valid=True,
                errors=(),
                policy_decision="allow_live_collector_input",
            ),
            collected_proposal=proposal,
            elapsed_ms=dry_run_result.elapsed_ms,
            proposal_fingerprint=proposal.proposal_fingerprint,
            state_version=dry_run_result.state_version,
            context_fingerprint=dry_run_result.context_fingerprint,
            summary_fingerprint=dry_run_result.summary_fingerprint,
            synthetic_memory_fingerprint=dry_run_result.synthetic_memory_fingerprint,
            log_metadata={
                "actor_id": actor_id,
                "role": role.value,
                "proposal_kind": "investigate",
                "validation_status": "valid",
            },
        )


class FakeSyntheticMemoryAdapter:
    def __init__(self, calls: list[str], *, fail_on_role: AiSandboxActorRole | None = None) -> None:
        self._calls = calls
        self._fail_on_role = fail_on_role
        self._digest = _digest("memory-initial", visible_public_count=0)

    @property
    def initial_digest(self) -> AiSandboxLiveSyntheticMemoryDigest:
        return self._digest

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        if proposal.role == self._fail_on_role:
            self._digest = _digest(
                f"memory-exhausted-{proposal.actor_id}",
                visible_public_count=1,
                budget_remaining=-1,
            )
            return self._digest
        self._digest = _digest(
            f"memory-after-{proposal.actor_id}",
            visible_public_count=1,
        )
        return self._digest


class FakeArtifactAdapter:
    def __init__(self, calls: list[str], *, success: bool = True) -> None:
        self._calls = calls
        self._success = success
        self.write_count = 0
        self.last_input: Any = None

    def write_artifacts(self, request: Any) -> AiSandboxLiveArtifactWriteResult:
        self.write_count += 1
        self.last_input = request
        bundle = AiSandboxLiveArtifactBundle.for_output_dir(request.output_dir or ".")
        return AiSandboxLiveArtifactWriteResult(
            success=self._success,
            bundle=bundle,
            validation=AiSandboxLiveArtifactValidationResult(
                is_valid=self._success,
                errors=(),
                policy_decision="fake_artifact_write",
            ),
            file_sizes={"run_summary_markdown": 12} if self._success else {},
            safety_scan_passed=self._success,
            warnings=(),
            log_metadata={
                "session_id": request.session_id,
                "stop_reason": request.stop_reason,
            },
        )


def _service(
    tmp_path: Path,
    *,
    fail_db_pre: bool = False,
    mutate_db_post: bool = False,
    visible_fail_role: AiSandboxActorRole | None = None,
    dry_status_by_role: dict[AiSandboxActorRole, AiSandboxLiveDryRunStatus] | None = None,
    collector_fail_role: AiSandboxActorRole | None = None,
    memory_fail_role: AiSandboxActorRole | None = None,
    artifact_success: bool = True,
    unsafe_dry_result: bool = False,
    unsafe_proposal_role: AiSandboxActorRole | None = None,
):
    calls: list[str] = []
    db = FakeDbProbeAdapter(calls, fail_pre=fail_db_pre, mutate_post=mutate_db_post)
    visible = FakeVisibleSummaryAdapter(calls, fail_role=visible_fail_role)
    dry = FakeDryRunClientAdapter(
        calls,
        status_by_role=dry_status_by_role,
        unsafe_result=unsafe_dry_result,
    )
    collector = FakeCollectorAdapter(
        calls,
        fail_role=collector_fail_role,
        unsafe_proposal_role=unsafe_proposal_role,
    )
    memory = FakeSyntheticMemoryAdapter(calls, fail_on_role=memory_fail_role)
    artifact = FakeArtifactAdapter(calls, success=artifact_success)
    service = AiSandboxOneRoundLiveShadowLoopService(
        AiSandboxOneRoundLiveShadowLoopAdapters(
            db_probe_adapter=db,
            visible_summary_adapter=visible,
            dry_run_client_adapter=dry,
            collector_adapter=collector,
            synthetic_memory_adapter=memory,
            artifact_adapter=artifact,
        )
    )
    return service, _request(tmp_path), calls, visible, dry, artifact


def _request(tmp_path: Path, **overrides: object) -> AiSandboxOneRoundLiveShadowLoopRequest:
    payload = {
        "db_url": "sqlite:///fake-one-round-live-shadow.db",
        "session_id": "session-one-round",
        "keeper_actor_id": "keeper",
        "player_actor_id": "ai-investigator-1",
        "base_state_version": 2,
        "base_url": "http://127.0.0.1:11500/generate",
        "timeout_seconds": 30,
        "output_dir": str(tmp_path),
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "allow_localhost_provider": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "max_rounds": 1,
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
    }
    payload.update(overrides)
    return AiSandboxOneRoundLiveShadowLoopRequest.build(**payload)  # type: ignore[arg-type]


def _digest(
    memory_fingerprint: str,
    *,
    visible_public_count: int = 1,
    budget_remaining: int = 24,
) -> AiSandboxLiveSyntheticMemoryDigest:
    return AiSandboxLiveSyntheticMemoryDigest(
        memory_fingerprint=memory_fingerprint,
        visible_public_count=visible_public_count,
        keeper_only_count=0,
        actor_private_count=0,
        character_count=visible_public_count,
        budget_remaining=budget_remaining,
        drift_risk_level="low",
        log_metadata={"status": "ok" if budget_remaining >= 0 else "shadow_memory_budget_exhausted"},
    )


def _proposal(**overrides: object) -> AiSandboxLiveCollectedProposal:
    payload = {
        "actor_id": "ai-investigator-1",
        "role": AiSandboxActorRole.PLAYER,
        "round_index": 1,
        "summary": "Sanitized live proposal.",
        "action_label": "inspect_visible_ledger",
        "rationale_summary": "Non-authoritative and requires review.",
        "proposal_fingerprint": "proposal-fp",
        "validation_status": "valid",
        "warnings": (),
    }
    payload.update(overrides)
    return AiSandboxLiveCollectedProposal(**payload)  # type: ignore[arg-type]


def _visible_validation(ok: bool) -> AiSandboxLiveVisibleSummaryValidationResult:
    return AiSandboxLiveVisibleSummaryValidationResult(
        is_valid=ok,
        errors=(),
        policy_decision="allow" if ok else "reject",
    )


def _dry_run_validation(ok: bool) -> AiSandboxLiveDryRunClientValidationResult:
    return AiSandboxLiveDryRunClientValidationResult(
        is_valid=ok,
        errors=(),
        policy_decision="allow" if ok else "reject",
    )


def _metadata_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str).casefold()


def test_valid_one_round_fake_adapter_path_completes_with_max_rounds_reached(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.success is True
    assert result.stop_reason == "max_rounds_reached"


def test_normal_call_order_is_exact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.trace.adapter_call_order == (
        "db_pre",
        "keeper_visible",
        "keeper_dry_run",
        "keeper_collect",
        "memory_append_keeper",
        "player_visible",
        "player_dry_run",
        "player_collect",
        "memory_append_player",
        "db_post",
        "artifact_write",
    )


def test_keeper_and_player_actor_ids_are_preserved(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.trace.keeper_step is not None
    assert result.trace.player_step is not None
    assert result.trace.keeper_step.actor_id == "keeper"
    assert result.trace.player_step.actor_id == "ai-investigator-1"


def test_player_visible_summary_receives_keeper_memory_digest(tmp_path: Path) -> None:
    service, request, _, visible, _, _ = _service(tmp_path)

    service.run(request)

    assert visible.seen_digests["keeper"] == "memory-initial"
    assert visible.seen_digests["ai-investigator-1"] == "memory-after-keeper"


def test_db_pre_post_unchanged_yields_db_unchanged_true(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.db_unchanged is True


def test_artifact_adapter_called_once_on_success(tmp_path: Path) -> None:
    service, request, _, _, _, artifact = _service(tmp_path)

    service.run(request)

    assert artifact.write_count == 1


def test_result_preserves_non_authoritative_boundaries(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.canonical_state_mutated is False
    assert result.not_authoritative is True
    assert result.requires_human_review is True


def test_invalid_request_returns_validation_failure_and_no_adapter_calls(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, session_id=""))

    assert result.stop_reason == "validation_failed"
    assert result.validation.is_valid is False
    assert calls == []


def test_max_rounds_not_one_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, max_rounds=2))

    assert result.stop_reason == "validation_failed"
    assert "invalid_max_rounds" in {error.code for error in result.validation.errors}
    assert calls == []


def test_same_keeper_and_player_actor_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, player_actor_id="keeper"))

    assert "duplicate_actor_id" in {error.code for error in result.validation.errors}
    assert calls == []


def test_non_localhost_base_url_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, base_url="https://example.com/generate"))

    assert "non_localhost_base_url" in {error.code for error in result.validation.errors}
    assert calls == []


def test_missing_allow_localhost_provider_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, allow_localhost_provider=False))

    assert "allow_localhost_provider_required" in {error.code for error in result.validation.errors}
    assert calls == []


def test_dry_run_only_false_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, dry_run_only=False))

    assert "dry_run_only_required" in {error.code for error in result.validation.errors}
    assert calls == []


def test_no_auto_approve_false_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, no_auto_approve=False))

    assert "no_auto_approve_required" in {error.code for error in result.validation.errors}
    assert calls == []


def test_no_table_loop_false_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, no_table_loop=False))

    assert "no_table_loop_required" in {error.code for error in result.validation.errors}
    assert calls == []


def test_no_review_enqueue_false_rejected(tmp_path: Path) -> None:
    service, _, calls, _, _, _ = _service(tmp_path)

    result = service.run(_request(tmp_path, no_review_enqueue=False))

    assert "no_review_enqueue_required" in {error.code for error in result.validation.errors}
    assert calls == []


def test_db_pre_check_failure_stops_before_actor_calls(tmp_path: Path) -> None:
    service, request, _, _, _, artifact = _service(tmp_path, fail_db_pre=True)

    result = service.run(request)

    assert result.stop_reason == "state_version_mismatch"
    assert result.trace.adapter_call_order == ("db_pre",)
    assert artifact.write_count == 0


def test_keeper_visible_summary_stale_skips_player_and_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, artifact = _service(
        tmp_path,
        visible_fail_role=AiSandboxActorRole.KEEPER,
    )

    result = service.run(request)

    assert result.stop_reason == "visible_summary_stale"
    assert "player_visible" not in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")
    assert artifact.write_count == 1


def test_keeper_provider_error_skips_player_and_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.KEEPER: AiSandboxLiveDryRunStatus.PROVIDER_ERROR},
    )

    result = service.run(request)

    assert result.stop_reason == "provider_error"
    assert "player_visible" not in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_keeper_timeout_skips_player_and_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.KEEPER: AiSandboxLiveDryRunStatus.TIMEOUT},
    )

    result = service.run(request)

    assert result.stop_reason == "timeout"
    assert "player_visible" not in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_keeper_collector_mismatch_skips_player_and_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        collector_fail_role=AiSandboxActorRole.KEEPER,
    )

    result = service.run(request)

    assert result.stop_reason == "collector_mismatch"
    assert "player_visible" not in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_keeper_memory_budget_exhausted_skips_player_and_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        memory_fail_role=AiSandboxActorRole.KEEPER,
    )

    result = service.run(request)

    assert result.stop_reason == "shadow_memory_budget_exhausted"
    assert "player_visible" not in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_player_visible_summary_stale_still_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        visible_fail_role=AiSandboxActorRole.PLAYER,
    )

    result = service.run(request)

    assert result.stop_reason == "visible_summary_stale"
    assert "player_visible" in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_player_provider_error_still_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.PLAYER: AiSandboxLiveDryRunStatus.PROVIDER_ERROR},
    )

    result = service.run(request)

    assert result.stop_reason == "provider_error"
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_player_timeout_still_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.PLAYER: AiSandboxLiveDryRunStatus.TIMEOUT},
    )

    result = service.run(request)

    assert result.stop_reason == "timeout"
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_player_collector_mismatch_still_runs_db_post_artifact(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        collector_fail_role=AiSandboxActorRole.PLAYER,
    )

    result = service.run(request)

    assert result.stop_reason == "collector_mismatch"
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_db_post_mutation_changes_stop_reason_to_db_mutation_detected(tmp_path: Path) -> None:
    service, request, _, _, _, artifact = _service(tmp_path, mutate_db_post=True)

    result = service.run(request)

    assert result.stop_reason == "db_mutation_detected"
    assert result.db_unchanged is False
    assert artifact.last_input.stop_reason == "db_mutation_detected"


def test_artifact_write_failure_maps_to_artifact_write_failed(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path, artifact_success=False)

    result = service.run(request)

    assert result.stop_reason == "artifact_write_failed"
    assert result.success is False


def test_no_later_actor_calls_after_safety_stop(tmp_path: Path) -> None:
    service, request, _, _, dry, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.KEEPER: AiSandboxLiveDryRunStatus.SAFETY_STOP},
    )

    result = service.run(request)

    assert result.stop_reason == "safety_stop"
    assert "player_visible" not in result.trace.adapter_call_order
    assert dry.call_counts == {"keeper": 1}


def test_no_retries_dry_run_called_at_most_once_per_actor(tmp_path: Path) -> None:
    service, request, _, _, dry, _ = _service(tmp_path)

    service.run(request)

    assert dry.call_counts == {"keeper": 1, "ai-investigator-1": 1}


def test_trace_contains_adapter_call_order_and_stop_reason(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)
    metadata = result.trace.to_log_metadata()

    assert metadata["adapter_call_order"][0] == "db_pre"
    assert metadata["stop_reason"] == "max_rounds_reached"


def test_trace_excludes_raw_context_model_and_provider_markers(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.KEEPER: AiSandboxLiveDryRunStatus.SAFETY_STOP},
        unsafe_dry_result=True,
    )

    result = service.run(request)
    text = _metadata_text(result.trace.to_log_metadata())

    assert "raw_context" not in text
    assert "raw_model_output" not in text
    assert "raw_provider_envelope" not in text


def test_trace_excludes_secret_private_markers(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.KEEPER: AiSandboxLiveDryRunStatus.SAFETY_STOP},
        unsafe_dry_result=True,
    )

    result = service.run(request)
    text = _metadata_text(result.trace.to_log_metadata())

    assert "ai_player_secret_marker" not in text
    assert "private_notes" not in text


def test_safe_failure_artifact_input_excludes_raw_unsafe_text(tmp_path: Path) -> None:
    service, request, _, _, _, artifact = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.KEEPER: AiSandboxLiveDryRunStatus.SAFETY_STOP},
        unsafe_dry_result=True,
    )

    service.run(request)
    text = _metadata_text(artifact.last_input)

    assert "raw_context" not in text
    assert "ai_player_secret_marker" not in text


def test_service_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_service.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "repository" not in source.lower()
    assert "sqlite" not in source.lower()


def test_service_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_service.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "AiModelOutputAdapter" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_service_has_no_api_table_loop_or_ui_import() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_service.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "electron" not in source.lower()
