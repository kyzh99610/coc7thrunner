from __future__ import annotations

from pathlib import Path

from coc_runner.application import ai_sandbox_live_shadow_loop_service
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveArtifactWritePlan,
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveContextRef,
    AiSandboxLiveDbProbeSnapshot,
    AiSandboxLiveDryRunRequest,
    AiSandboxLiveDryRunResult,
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveSafetyScanResult,
    AiSandboxLiveShadowLoopRequest,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_service import (
    AiSandboxLiveShadowLoopAdapterSet,
    AiSandboxLiveShadowLoopService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowLoopStopReason,
)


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
        "output_dir": "build-artifacts/local-model-baseline/phase15v",
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "allow_localhost_provider": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "metadata": {"kind": "fake_live_shadow_loop_service"},
    }
    payload.update(overrides)
    return AiSandboxLiveShadowLoopRequest.build(**payload)


class _FakeContextLoader:
    def __init__(
        self,
        *,
        missing_actor: str | None = None,
        state_mismatch_actor: str | None = None,
    ) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.missing_actor = missing_actor
        self.state_mismatch_actor = state_mismatch_actor

    def load_context(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
    ) -> AiSandboxLiveContextRef:
        self.calls.append((request.session_id, actor_id, role.value))
        state_version = (
            request.base_state_version + 1
            if actor_id == self.state_mismatch_actor
            else request.base_state_version
        )
        metadata = (
            {"stop_reason": "actor_missing"}
            if actor_id == self.missing_actor
            else None
        )
        return AiSandboxLiveContextRef(
            session_id=request.session_id,
            actor_id=actor_id,
            role=role,
            base_state_version=state_version,
            context_fingerprint=f"context-{actor_id}-{request.base_state_version}",
            state_version=state_version,
            log_metadata=metadata,
        )


class _FakeVisibleSummaryBuilder:
    def __init__(self, *, stale_actor: str | None = None) -> None:
        self.calls: list[tuple[str, int, str]] = []
        self.stale_actor = stale_actor

    def build_visible_summary(
        self,
        *,
        context: AiSandboxLiveContextRef,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryRef:
        self.calls.append(
            (context.actor_id, round_index, synthetic_memory_digest.memory_fingerprint)
        )
        return AiSandboxLiveVisibleSummaryRef(
            actor_id=context.actor_id,
            role=context.role,
            round_index=round_index,
            state_version=(
                context.state_version + 1
                if context.actor_id == self.stale_actor
                else context.state_version
            ),
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=(
                f"summary-{context.actor_id}-{round_index}-"
                f"{synthetic_memory_digest.memory_fingerprint}"
            ),
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
        )


class _FakeDryRunClient:
    def __init__(
        self,
        *,
        status_actor: str | None = None,
        status: AiSandboxLiveDryRunStatus = AiSandboxLiveDryRunStatus.COMPLETED,
        include_ignored_raw_marker: bool = False,
    ) -> None:
        self.calls: list[AiSandboxLiveDryRunRequest] = []
        self.status_actor = status_actor
        self.status = status
        self.include_ignored_raw_marker = include_ignored_raw_marker

    def run_dry_run(
        self,
        *,
        request: AiSandboxLiveDryRunRequest,
    ) -> AiSandboxLiveDryRunResult:
        self.calls.append(request)
        if request.actor_id == self.status_actor:
            return AiSandboxLiveDryRunResult(
                status=self.status,
                sanitized_result={"actor_id": request.actor_id, "status": self.status.value},
                provider_error_code=self.status.value,
                elapsed_ms=13,
            )
        result = {
            "actor_id": request.actor_id,
            "round_index": request.round_index,
            "visible_summary_fingerprint": request.visible_summary_fingerprint,
            "synthetic_memory_fingerprint": request.synthetic_memory_fingerprint,
            "proposal": {"summary": "sanitized proposal", "action_label": "observe"},
        }
        if self.include_ignored_raw_marker:
            result["ignored_debug"] = "raw_model_output should not enter trace"
        return AiSandboxLiveDryRunResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            sanitized_result=result,
            elapsed_ms=13,
            proposal_fingerprint=f"dry-{request.actor_id}-{request.round_index}",
        )


class _FakeCollector:
    def __init__(
        self,
        *,
        validation_rejected_actor: str | None = None,
        repeated_actions: bool = False,
        combat_actor: str | None = None,
    ) -> None:
        self.calls: list[tuple[str, int]] = []
        self.received: list[object] = []
        self.validation_rejected_actor = validation_rejected_actor
        self.repeated_actions = repeated_actions
        self.combat_actor = combat_actor

    def collect(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result,
    ) -> AiSandboxLiveCollectedProposal:
        self.calls.append((actor_id, round_index))
        self.received.append(dry_run_result)
        action_label = (
            "repeat low information"
            if self.repeated_actions
            else f"observe-{actor_id}-{round_index}"
        )
        summary = f"{actor_id} round {round_index} sanitized summary"
        if actor_id == self.combat_actor:
            action_label = "combat"
            summary = "combat requires human rules review"
        return AiSandboxLiveCollectedProposal(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            summary=summary,
            action_label=action_label,
            rationale_summary="fake live-port rationale",
            proposal_fingerprint=f"proposal-{actor_id}-{round_index}",
            validation_status=(
                "validation_rejected"
                if actor_id == self.validation_rejected_actor
                else "valid"
            ),
            warnings=(),
        )


class _FakeSyntheticMemory:
    def __init__(self, *, budget_exhausted_actor: str | None = None) -> None:
        self.digest_calls: list[tuple[str, str, int]] = []
        self.append_calls: list[AiSandboxLiveCollectedProposal] = []
        self.budget_exhausted_actor = budget_exhausted_actor

    def digest_for_actor(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        self.digest_calls.append((actor_id, role.value, round_index))
        return AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"memory-{actor_id}-{round_index}-{len(self.append_calls)}",
            visible_public_count=len(self.append_calls),
            keeper_only_count=0,
            actor_private_count=0,
            character_count=0,
            budget_remaining=24,
            drift_risk_level="low",
        )

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        self.append_calls.append(proposal)
        budget = -1 if proposal.actor_id == self.budget_exhausted_actor else 24
        return AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"memory-after-{proposal.actor_id}-{proposal.round_index}",
            visible_public_count=len(self.append_calls),
            keeper_only_count=0,
            actor_private_count=0,
            character_count=sum(len(item.summary) for item in self.append_calls),
            budget_remaining=budget,
            drift_risk_level="low",
        )


class _FakeDbProbe:
    def __init__(
        self,
        *,
        pre_state_version: int = 2,
        mutate_post: bool = False,
    ) -> None:
        self.calls: list[str] = []
        self.pre_state_version = pre_state_version
        self.mutate_post = mutate_post

    def snapshot(self, *, session_id: str) -> AiSandboxLiveDbProbeSnapshot:
        self.calls.append(session_id)
        draft_count = 1 if self.mutate_post and len(self.calls) > 1 else 0
        return AiSandboxLiveDbProbeSnapshot(
            state_version=self.pre_state_version,
            draft_count=draft_count,
            reviewed_count=0,
            authoritative_count=4,
            fingerprint=f"{session_id}-{self.pre_state_version}-{draft_count}",
        )


class _FakeArtifactWriter:
    def __init__(self) -> None:
        self.calls: list[AiSandboxLiveShadowLoopRequest] = []

    def plan_artifacts(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
    ) -> AiSandboxLiveArtifactWritePlan:
        self.calls.append(request)
        return AiSandboxLiveArtifactWritePlan.planned_for(request.output_dir)


class _FakeSafetyScanner:
    def __init__(self, *, unsafe_actor: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.unsafe_actor = unsafe_actor

    def scan_text(self, *, text: str, field: str) -> AiSandboxLiveSafetyScanResult:
        self.calls.append((field, text))
        unsafe = self.unsafe_actor is not None and self.unsafe_actor in field
        return AiSandboxLiveSafetyScanResult(
            is_safe=not unsafe,
            violation_codes=("raw_marker_rejected",) if unsafe else (),
            marker_counts={"unsafe": 1} if unsafe else {},
            sanitized_summary="redacted" if unsafe else "safe",
        )


class _Harness:
    def __init__(self, **overrides: object) -> None:
        self.context_loader = overrides.get("context_loader") or _FakeContextLoader()
        self.visible_summary = overrides.get("visible_summary") or _FakeVisibleSummaryBuilder()
        self.dry_run = overrides.get("dry_run") or _FakeDryRunClient()
        self.collector = overrides.get("collector") or _FakeCollector()
        self.synthetic_memory = overrides.get("synthetic_memory") or _FakeSyntheticMemory()
        self.db_probe = overrides.get("db_probe") or _FakeDbProbe()
        self.artifact_writer = overrides.get("artifact_writer") or _FakeArtifactWriter()
        self.safety_scanner = overrides.get("safety_scanner") or _FakeSafetyScanner()
        self.adapters = AiSandboxLiveShadowLoopAdapterSet(
            context_loader=self.context_loader,
            visible_summary_builder=self.visible_summary,
            dry_run_client=self.dry_run,
            dry_run_collector=self.collector,
            synthetic_memory=self.synthetic_memory,
            db_probe=self.db_probe,
            artifact_writer=self.artifact_writer,
            safety_scanner=self.safety_scanner,
        )


def _run(harness: _Harness | None = None, **request_overrides: object):
    harness = harness or _Harness()
    result = AiSandboxLiveShadowLoopService().run(
        request=_request(**request_overrides),
        adapters=harness.adapters,
    )
    return result, harness


def test_valid_fake_live_two_round_run_completes_with_max_rounds_reached() -> None:
    result, _ = _run()

    assert result.stop_reason == AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
    assert result.rounds_completed == 2
    assert result.status.value == "completed"


def test_actor_order_is_keeper_then_players_for_every_round() -> None:
    result, _ = _run()

    assert [trace.actor_id for trace in result.trace.actor_traces] == [
        "keeper",
        "ai-investigator-1",
        "ai-investigator-2",
        "keeper",
        "ai-investigator-1",
        "ai-investigator-2",
    ]


def test_context_adapter_called_for_each_actor_each_round() -> None:
    _, harness = _run()

    assert len(harness.context_loader.calls) == 6


def test_visible_summary_adapter_called_for_each_actor_each_round() -> None:
    _, harness = _run()

    assert len(harness.visible_summary.calls) == 6


def test_visible_summary_receives_synthetic_memory_fingerprint() -> None:
    _, harness = _run()

    assert all(call[2].startswith("memory-") for call in harness.visible_summary.calls)


def test_dry_run_requests_require_boundary_flags() -> None:
    _, harness = _run()

    assert all(call.dry_run_only for call in harness.dry_run.calls)
    assert all(call.no_auto_approve for call in harness.dry_run.calls)
    assert all(call.no_table_loop for call in harness.dry_run.calls)


def test_dry_run_client_called_for_each_actor_each_round() -> None:
    _, harness = _run()

    assert len(harness.dry_run.calls) == 6


def test_collector_receives_sanitized_result_only() -> None:
    _, harness = _run()

    assert len(harness.collector.received) == 6
    assert "raw_context" not in str(harness.collector.received)
    assert "raw_model_output" not in str(harness.collector.received)
    assert "raw_provider_envelope" not in str(harness.collector.received)


def test_synthetic_memory_appended_for_each_completed_actor_step() -> None:
    _, harness = _run()

    assert len(harness.synthetic_memory.append_calls) == 6


def test_artifact_writer_called_once() -> None:
    _, harness = _run()

    assert len(harness.artifact_writer.calls) == 1


def test_db_pre_post_unchanged_yields_db_unchanged_true() -> None:
    result, harness = _run()

    assert len(harness.db_probe.calls) == 2
    assert result.db_unchanged is True


def test_db_post_mutation_stops_db_mutation_detected() -> None:
    result, _ = _run(_Harness(db_probe=_FakeDbProbe(mutate_post=True)))

    assert result.stop_reason == AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED
    assert result.db_unchanged is False


def test_db_pre_check_failure_stops_before_actor_calls() -> None:
    result, harness = _run(_Harness(db_probe=_FakeDbProbe(pre_state_version=3)))

    assert result.stop_reason == AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH
    assert harness.context_loader.calls == []
    assert harness.dry_run.calls == []


def test_missing_actor_from_context_loader_stops_actor_missing() -> None:
    result, _ = _run(_Harness(context_loader=_FakeContextLoader(missing_actor="keeper")))

    assert result.stop_reason == AiSandboxShadowLoopStopReason.ACTOR_MISSING


def test_state_version_mismatch_stops_state_version_mismatch() -> None:
    result, _ = _run(
        _Harness(context_loader=_FakeContextLoader(state_mismatch_actor="keeper"))
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH


def test_visible_summary_stale_stops_visible_summary_stale() -> None:
    result, _ = _run(
        _Harness(visible_summary=_FakeVisibleSummaryBuilder(stale_actor="keeper"))
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE


def test_provider_error_stops_provider_error() -> None:
    result, _ = _run(
        _Harness(
            dry_run=_FakeDryRunClient(
                status_actor="keeper",
                status=AiSandboxLiveDryRunStatus.PROVIDER_ERROR,
            )
        )
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.PROVIDER_ERROR


def test_timeout_stops_timeout() -> None:
    result, _ = _run(
        _Harness(
            dry_run=_FakeDryRunClient(
                status_actor="keeper",
                status=AiSandboxLiveDryRunStatus.TIMEOUT,
            )
        )
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.TIMEOUT


def test_collector_validation_rejected_stops_validation_rejected() -> None:
    result, _ = _run(
        _Harness(collector=_FakeCollector(validation_rejected_actor="keeper"))
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.VALIDATION_REJECTED


def test_safety_scanner_unsafe_stops_safety_stop() -> None:
    result, _ = _run(
        _Harness(safety_scanner=_FakeSafetyScanner(unsafe_actor="keeper"))
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.SAFETY_STOP


def test_synthetic_memory_budget_exhausted_stops_shadow_memory_budget_exhausted() -> None:
    result, _ = _run(
        _Harness(synthetic_memory=_FakeSyntheticMemory(budget_exhausted_actor="keeper"))
    )

    assert result.stop_reason == (
        AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED
    )


def test_repeated_action_detector_stops_repeated_action_loop() -> None:
    result, _ = _run(_Harness(collector=_FakeCollector(repeated_actions=True)))

    assert result.stop_reason == AiSandboxShadowLoopStopReason.REPEATED_ACTION_LOOP


def test_combat_san_detector_stops_combat_or_san_required() -> None:
    result, _ = _run(_Harness(collector=_FakeCollector(combat_actor="keeper")))

    assert result.stop_reason == AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED


def test_no_later_actor_calls_after_safety_stop() -> None:
    result, harness = _run(
        _Harness(safety_scanner=_FakeSafetyScanner(unsafe_actor="keeper"))
    )

    assert result.stop_reason == AiSandboxShadowLoopStopReason.SAFETY_STOP
    assert harness.context_loader.calls == [("session-live-shadow-loop", "keeper", "keeper")]
    assert [call.actor_id for call in harness.dry_run.calls] == ["keeper"]


def test_result_always_canonical_state_mutated_false() -> None:
    result, _ = _run()

    assert result.canonical_state_mutated is False


def test_result_always_not_authoritative_true() -> None:
    result, _ = _run()

    assert result.not_authoritative is True


def test_result_requires_human_review_true() -> None:
    result, _ = _run()

    assert result.requires_human_review is True


def test_trace_contains_stop_reason_and_round_actor_statuses() -> None:
    result, _ = _run()
    payload = result.trace.to_payload()

    assert payload["stop_reason"] == "max_rounds_reached"
    assert "round:1:start" in payload["events"]
    assert "actor:1:keeper:completed" in payload["events"]


def test_trace_excludes_raw_provider_output() -> None:
    result, _ = _run(_Harness(dry_run=_FakeDryRunClient(include_ignored_raw_marker=True)))
    payload = str(result.trace.to_payload())

    assert "raw_model_output" not in payload


def test_trace_excludes_raw_context_model_provider_markers() -> None:
    result, _ = _run()
    payload = str(result.trace.to_payload())

    assert "raw_context" not in payload
    assert "raw_model_output" not in payload
    assert "raw_provider_envelope" not in payload


def test_invalid_request_returns_validation_without_calling_adapters() -> None:
    result, harness = _run(max_rounds=0)

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxShadowLoopStopReason.VALIDATION_REJECTED
    assert harness.db_probe.calls == []
    assert harness.context_loader.calls == []
    assert harness.artifact_writer.calls == []


def test_service_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_service.__file__).read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_service_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_service.__file__).read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_service_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_service.__file__).read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
