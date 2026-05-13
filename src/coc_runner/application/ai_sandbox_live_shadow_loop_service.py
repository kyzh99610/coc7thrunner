from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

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
    AiSandboxLiveSafetyScannerAdapter,
    AiSandboxLiveShadowLoopPolicy,
    AiSandboxLiveShadowLoopRequest,
    AiSandboxLiveShadowLoopValidationResult,
    AiSandboxLiveSyntheticMemoryAdapter,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryAdapter,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowLoopRunStatus,
    AiSandboxShadowLoopStepStatus,
    AiSandboxShadowLoopStopReason,
)


JsonObject = dict[str, Any]

_COMBAT_OR_SAN_TOKENS = (
    "attack",
    "damage",
    "combat",
    "chase",
    "san",
    "sanity",
    "dice",
    "roll",
    "skill check",
    "攻击",
    "伤害",
    "战斗",
    "追逐",
    "理智",
    "掷骰",
    "检定",
)


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopServiceConfig:
    enable_repeated_action_detector: bool = True
    enable_combat_or_san_detector: bool = True
    check_db_after_each_round: bool = False


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopAdapterSet:
    context_loader: AiSandboxLiveContextLoaderAdapter | None = None
    visible_summary_builder: AiSandboxLiveVisibleSummaryAdapter | None = None
    dry_run_client: AiSandboxLiveDryRunClientAdapter | None = None
    dry_run_collector: AiSandboxLiveDryRunCollectorAdapter | None = None
    synthetic_memory: AiSandboxLiveSyntheticMemoryAdapter | None = None
    db_probe: AiSandboxLiveDbProbeAdapter | None = None
    artifact_writer: AiSandboxLiveArtifactWriterAdapter | None = None
    safety_scanner: AiSandboxLiveSafetyScannerAdapter | None = None

    def missing_adapters(self) -> tuple[str, ...]:
        missing: list[str] = []
        for field_name in (
            "context_loader",
            "visible_summary_builder",
            "dry_run_client",
            "dry_run_collector",
            "synthetic_memory",
            "db_probe",
            "artifact_writer",
            "safety_scanner",
        ):
            if getattr(self, field_name) is None:
                missing.append(field_name)
        return tuple(missing)


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopActorTrace:
    round_index: int
    actor_id: str
    role: AiSandboxActorRole
    status: AiSandboxShadowLoopStepStatus
    stop_reason: AiSandboxShadowLoopStopReason | None = None
    context_fingerprint: str | None = None
    summary_fingerprint: str | None = None
    synthetic_memory_fingerprint: str | None = None
    proposal_fingerprint: str | None = None
    warnings: tuple[str, ...] = ()
    elapsed_ms: int | None = None

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "actor_id": self.actor_id,
            "role": self.role.value,
            "status": self.status.value,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "context_fingerprint": self.context_fingerprint,
            "summary_fingerprint": self.summary_fingerprint,
            "synthetic_memory_fingerprint": self.synthetic_memory_fingerprint,
            "proposal_fingerprint": self.proposal_fingerprint,
            "warnings": list(self.warnings),
            "elapsed_ms": self.elapsed_ms,
        }


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopRoundTrace:
    round_index: int
    actor_traces: tuple[AiSandboxLiveShadowLoopActorTrace, ...]
    status: AiSandboxShadowLoopRunStatus
    stop_reason: AiSandboxShadowLoopStopReason | None = None

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "status": self.status.value,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "actor_traces": [actor.to_payload() for actor in self.actor_traces],
        }


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopServiceTrace:
    validation: AiSandboxLiveShadowLoopValidationResult
    events: tuple[str, ...]
    round_traces: tuple[AiSandboxLiveShadowLoopRoundTrace, ...]
    stop_reason: AiSandboxShadowLoopStopReason
    adapter_call_counts: Mapping[str, int]
    db_pre_snapshot: AiSandboxLiveDbProbeSnapshot | None
    db_post_snapshot: AiSandboxLiveDbProbeSnapshot | None
    db_unchanged: bool | None
    artifact_plan: AiSandboxLiveArtifactWritePlan | None

    @property
    def actor_traces(self) -> tuple[AiSandboxLiveShadowLoopActorTrace, ...]:
        return tuple(
            actor
            for round_trace in self.round_traces
            for actor in round_trace.actor_traces
        )

    def to_payload(self) -> JsonObject:
        return {
            "validation": self.validation.to_payload(),
            "events": list(self.events),
            "round_traces": [round_trace.to_payload() for round_trace in self.round_traces],
            "stop_reason": self.stop_reason.value,
            "adapter_call_counts": dict(self.adapter_call_counts),
            "db_pre_snapshot": (
                self.db_pre_snapshot.to_payload() if self.db_pre_snapshot else None
            ),
            "db_post_snapshot": (
                self.db_post_snapshot.to_payload() if self.db_post_snapshot else None
            ),
            "db_unchanged": self.db_unchanged,
            "artifact_plan": _artifact_plan_payload(self.artifact_plan),
        }


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopServiceResult:
    request: AiSandboxLiveShadowLoopRequest
    validation: AiSandboxLiveShadowLoopValidationResult
    trace: AiSandboxLiveShadowLoopServiceTrace
    artifact_plan: AiSandboxLiveArtifactWritePlan | None
    stop_reason: AiSandboxShadowLoopStopReason
    rounds_completed: int
    db_pre_snapshot: AiSandboxLiveDbProbeSnapshot | None
    db_post_snapshot: AiSandboxLiveDbProbeSnapshot | None
    db_unchanged: bool | None
    canonical_state_mutated: bool = False
    not_authoritative: bool = True
    requires_human_review: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "canonical_state_mutated", False)
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "requires_human_review", True)

    @property
    def status(self) -> AiSandboxShadowLoopRunStatus:
        if self.stop_reason == AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED:
            return AiSandboxShadowLoopRunStatus.COMPLETED
        if self.stop_reason in {
            AiSandboxShadowLoopStopReason.VALIDATION_REJECTED,
            AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED,
            AiSandboxShadowLoopStopReason.SAFETY_STOP,
        }:
            return AiSandboxShadowLoopRunStatus.FAILED_SAFE
        return AiSandboxShadowLoopRunStatus.STOPPED


class AiSandboxLiveShadowLoopService:
    def __init__(
        self,
        *,
        policy: AiSandboxLiveShadowLoopPolicy | None = None,
        config: AiSandboxLiveShadowLoopServiceConfig | None = None,
    ) -> None:
        self._policy = policy or AiSandboxLiveShadowLoopPolicy()
        self._config = config or AiSandboxLiveShadowLoopServiceConfig()

    def run(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
        adapters: AiSandboxLiveShadowLoopAdapterSet,
    ) -> AiSandboxLiveShadowLoopServiceResult:
        validation = self._policy.validate_request(request)
        events: list[str] = ["validate_request"]
        call_counts = _call_counts()

        if not validation.is_valid:
            events.append("stop:validation_rejected")
            return _service_result(
                request=request,
                validation=validation,
                events=events,
                round_traces=(),
                stop_reason=AiSandboxShadowLoopStopReason.VALIDATION_REJECTED,
                rounds_completed=0,
                call_counts=call_counts,
                db_pre_snapshot=None,
                db_post_snapshot=None,
                db_unchanged=None,
                artifact_plan=None,
            )

        missing_adapters = adapters.missing_adapters()
        if missing_adapters:
            events.append("stop:missing_adapter")
            return _service_result(
                request=request,
                validation=validation,
                events=[*events, *[f"missing_adapter:{name}" for name in missing_adapters]],
                round_traces=(),
                stop_reason=AiSandboxShadowLoopStopReason.SAFETY_STOP,
                rounds_completed=0,
                call_counts=call_counts,
                db_pre_snapshot=None,
                db_post_snapshot=None,
                db_unchanged=None,
                artifact_plan=None,
            )

        assert adapters.context_loader is not None
        assert adapters.visible_summary_builder is not None
        assert adapters.dry_run_client is not None
        assert adapters.dry_run_collector is not None
        assert adapters.synthetic_memory is not None
        assert adapters.db_probe is not None
        assert adapters.artifact_writer is not None
        assert adapters.safety_scanner is not None

        call_counts["db_probe"] += 1
        db_pre_snapshot = adapters.db_probe.snapshot(session_id=request.session_id)
        events.append("db_pre_snapshot")
        if db_pre_snapshot.state_version != request.base_state_version:
            events.append("stop:state_version_mismatch")
            return _finish_validated_run(
                request=request,
                validation=validation,
                adapters=adapters,
                events=events,
                round_traces=(),
                stop_reason=AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH,
                rounds_completed=0,
                call_counts=call_counts,
                db_pre_snapshot=db_pre_snapshot,
                db_post_snapshot=None,
                db_unchanged=None,
            )

        round_traces: list[AiSandboxLiveShadowLoopRoundTrace] = []
        proposals_by_actor: dict[str, list[AiSandboxLiveCollectedProposal]] = {}
        stop_reason: AiSandboxShadowLoopStopReason | None = None
        rounds_completed = 0

        for round_index in range(1, request.max_rounds + 1):
            events.append(f"round:{round_index}:start")
            actor_traces: list[AiSandboxLiveShadowLoopActorTrace] = []
            round_stop: AiSandboxShadowLoopStopReason | None = None

            for actor_id in request.actor_order:
                role = (
                    AiSandboxActorRole.KEEPER
                    if actor_id == request.keeper_actor_id
                    else AiSandboxActorRole.PLAYER
                )
                actor_result = self._run_actor_step(
                    request=request,
                    adapters=adapters,
                    round_index=round_index,
                    actor_id=actor_id,
                    role=role,
                    call_counts=call_counts,
                )
                actor_traces.append(actor_result.trace)
                events.append(
                    f"actor:{round_index}:{actor_id}:{actor_result.trace.status.value}"
                )
                if actor_result.proposal is not None:
                    proposals_by_actor.setdefault(actor_id, []).append(
                        actor_result.proposal
                    )
                if actor_result.stop_reason is not None:
                    round_stop = actor_result.stop_reason
                    events.append(f"stop:{round_stop.value}")
                    break

            if round_stop is None:
                round_stop = _repeated_action_stop(
                    proposals_by_actor,
                    enabled=self._config.enable_repeated_action_detector,
                )
                if round_stop is None:
                    round_stop = _combat_or_san_stop(
                        proposals_by_actor,
                        enabled=self._config.enable_combat_or_san_detector,
                    )
                if round_stop is not None:
                    events.append(f"stop:{round_stop.value}")

            if self._config.check_db_after_each_round and round_stop is None:
                call_counts["db_probe"] += 1
                db_round_snapshot = adapters.db_probe.snapshot(
                    session_id=request.session_id
                )
                events.append(f"db_round_snapshot:{round_index}")
                if not db_round_snapshot.unchanged_from(db_pre_snapshot):
                    round_stop = AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED
                    events.append(f"stop:{round_stop.value}")

            round_status = (
                AiSandboxShadowLoopRunStatus.COMPLETED
                if round_stop is None
                else AiSandboxShadowLoopRunStatus.STOPPED
            )
            round_traces.append(
                AiSandboxLiveShadowLoopRoundTrace(
                    round_index=round_index,
                    actor_traces=tuple(actor_traces),
                    status=round_status,
                    stop_reason=round_stop,
                )
            )

            if round_stop is not None:
                stop_reason = round_stop
                break
            rounds_completed = round_index
            events.append(f"round:{round_index}:complete")

        if stop_reason is None:
            stop_reason = AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
            events.append(f"stop:{stop_reason.value}")

        return _finish_validated_run(
            request=request,
            validation=validation,
            adapters=adapters,
            events=events,
            round_traces=round_traces,
            stop_reason=stop_reason,
            rounds_completed=rounds_completed,
            call_counts=call_counts,
            db_pre_snapshot=db_pre_snapshot,
            db_post_snapshot=None,
            db_unchanged=None,
        )

    def _run_actor_step(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
        adapters: AiSandboxLiveShadowLoopAdapterSet,
        round_index: int,
        actor_id: str,
        role: AiSandboxActorRole,
        call_counts: dict[str, int],
    ) -> "_ActorStepResult":
        assert adapters.context_loader is not None
        assert adapters.visible_summary_builder is not None
        assert adapters.dry_run_client is not None
        assert adapters.dry_run_collector is not None
        assert adapters.synthetic_memory is not None
        assert adapters.safety_scanner is not None

        call_counts["synthetic_memory_digest"] += 1
        digest = adapters.synthetic_memory.digest_for_actor(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
        )

        call_counts["context_loader"] += 1
        context = adapters.context_loader.load_context(
            request=request,
            actor_id=actor_id,
            role=role,
        )
        context_stop = _context_stop(context, request)
        if context_stop is not None:
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=context_stop,
                context_fingerprint=getattr(context, "context_fingerprint", None),
                synthetic_memory_fingerprint=digest.memory_fingerprint,
            )

        call_counts["visible_summary_builder"] += 1
        summary = adapters.visible_summary_builder.build_visible_summary(
            context=context,
            round_index=round_index,
            synthetic_memory_digest=digest,
        )
        summary_stop = _visible_summary_stop(summary, context, digest, request)
        if summary_stop is not None:
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=summary_stop,
                context_fingerprint=context.context_fingerprint,
                summary_fingerprint=getattr(summary, "summary_fingerprint", None),
                synthetic_memory_fingerprint=digest.memory_fingerprint,
            )

        dry_run_request = AiSandboxLiveDryRunRequest(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            base_url=request.base_url,
            timeout_seconds=request.timeout_seconds,
            visible_summary_fingerprint=summary.summary_fingerprint,
            synthetic_memory_fingerprint=summary.synthetic_memory_fingerprint,
            dry_run_only=True,
            no_auto_approve=True,
            no_table_loop=True,
        )

        call_counts["dry_run_client"] += 1
        dry_run = adapters.dry_run_client.run_dry_run(request=dry_run_request)
        dry_run_stop = _dry_run_stop(dry_run)
        if dry_run_stop is not None:
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=dry_run_stop,
                context_fingerprint=context.context_fingerprint,
                summary_fingerprint=summary.summary_fingerprint,
                synthetic_memory_fingerprint=summary.synthetic_memory_fingerprint,
                proposal_fingerprint=dry_run.proposal_fingerprint,
                elapsed_ms=dry_run.elapsed_ms,
            )

        call_counts["dry_run_collector"] += 1
        proposal = adapters.dry_run_collector.collect(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            dry_run_result=dry_run.sanitized_result,
        )
        collector_stop = _collector_stop(proposal)
        if collector_stop is not None:
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=collector_stop,
                context_fingerprint=context.context_fingerprint,
                summary_fingerprint=summary.summary_fingerprint,
                synthetic_memory_fingerprint=summary.synthetic_memory_fingerprint,
                proposal_fingerprint=proposal.proposal_fingerprint,
                elapsed_ms=dry_run.elapsed_ms,
            )

        call_counts["safety_scanner"] += 1
        safety = adapters.safety_scanner.scan_text(
            text=_proposal_scan_text(proposal),
            field=f"round.{round_index}.{actor_id}",
        )
        if not safety.is_safe:
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=AiSandboxShadowLoopStopReason.SAFETY_STOP,
                context_fingerprint=context.context_fingerprint,
                summary_fingerprint=summary.summary_fingerprint,
                synthetic_memory_fingerprint=summary.synthetic_memory_fingerprint,
                proposal_fingerprint=proposal.proposal_fingerprint,
                warnings=safety.violation_codes,
                elapsed_ms=dry_run.elapsed_ms,
            )

        immediate_stop = _proposal_immediate_stop(proposal)
        if immediate_stop is not None:
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=immediate_stop,
                context_fingerprint=context.context_fingerprint,
                summary_fingerprint=summary.summary_fingerprint,
                synthetic_memory_fingerprint=summary.synthetic_memory_fingerprint,
                proposal_fingerprint=proposal.proposal_fingerprint,
                elapsed_ms=dry_run.elapsed_ms,
            )

        call_counts["synthetic_memory_append"] += 1
        appended_digest = adapters.synthetic_memory.append_proposal(proposal)
        if _memory_budget_exhausted(appended_digest):
            return _stopped_actor_result(
                round_index=round_index,
                actor_id=actor_id,
                role=role,
                stop_reason=AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED,
                context_fingerprint=context.context_fingerprint,
                summary_fingerprint=summary.summary_fingerprint,
                synthetic_memory_fingerprint=appended_digest.memory_fingerprint,
                proposal_fingerprint=proposal.proposal_fingerprint,
                elapsed_ms=dry_run.elapsed_ms,
            )

        trace = AiSandboxLiveShadowLoopActorTrace(
            round_index=round_index,
            actor_id=actor_id,
            role=role,
            status=AiSandboxShadowLoopStepStatus.COMPLETED,
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=summary.summary_fingerprint,
            synthetic_memory_fingerprint=appended_digest.memory_fingerprint,
            proposal_fingerprint=proposal.proposal_fingerprint,
            warnings=proposal.warnings,
            elapsed_ms=dry_run.elapsed_ms,
        )
        return _ActorStepResult(trace=trace, proposal=proposal, stop_reason=None)


@dataclass(frozen=True)
class _ActorStepResult:
    trace: AiSandboxLiveShadowLoopActorTrace
    proposal: AiSandboxLiveCollectedProposal | None
    stop_reason: AiSandboxShadowLoopStopReason | None


def _finish_validated_run(
    *,
    request: AiSandboxLiveShadowLoopRequest,
    validation: AiSandboxLiveShadowLoopValidationResult,
    adapters: AiSandboxLiveShadowLoopAdapterSet,
    events: Sequence[str],
    round_traces: Sequence[AiSandboxLiveShadowLoopRoundTrace],
    stop_reason: AiSandboxShadowLoopStopReason,
    rounds_completed: int,
    call_counts: dict[str, int],
    db_pre_snapshot: AiSandboxLiveDbProbeSnapshot | None,
    db_post_snapshot: AiSandboxLiveDbProbeSnapshot | None,
    db_unchanged: bool | None,
) -> AiSandboxLiveShadowLoopServiceResult:
    assert adapters.db_probe is not None
    assert adapters.artifact_writer is not None

    event_list = list(events)
    call_counts["artifact_writer"] += 1
    artifact_plan = adapters.artifact_writer.plan_artifacts(request=request)
    event_list.append("artifact_writer")

    if db_pre_snapshot is not None and db_post_snapshot is None:
        call_counts["db_probe"] += 1
        db_post_snapshot = adapters.db_probe.snapshot(session_id=request.session_id)
        db_unchanged = db_post_snapshot.unchanged_from(db_pre_snapshot)
        event_list.append("db_post_snapshot")
        if not db_unchanged:
            stop_reason = AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED
            event_list.append(f"stop:{stop_reason.value}")

    return _service_result(
        request=request,
        validation=validation,
        events=event_list,
        round_traces=tuple(round_traces),
        stop_reason=stop_reason,
        rounds_completed=rounds_completed,
        call_counts=call_counts,
        db_pre_snapshot=db_pre_snapshot,
        db_post_snapshot=db_post_snapshot,
        db_unchanged=db_unchanged,
        artifact_plan=artifact_plan,
    )


def _service_result(
    *,
    request: AiSandboxLiveShadowLoopRequest,
    validation: AiSandboxLiveShadowLoopValidationResult,
    events: Sequence[str],
    round_traces: Sequence[AiSandboxLiveShadowLoopRoundTrace],
    stop_reason: AiSandboxShadowLoopStopReason,
    rounds_completed: int,
    call_counts: Mapping[str, int],
    db_pre_snapshot: AiSandboxLiveDbProbeSnapshot | None,
    db_post_snapshot: AiSandboxLiveDbProbeSnapshot | None,
    db_unchanged: bool | None,
    artifact_plan: AiSandboxLiveArtifactWritePlan | None,
) -> AiSandboxLiveShadowLoopServiceResult:
    trace = AiSandboxLiveShadowLoopServiceTrace(
        validation=validation,
        events=tuple(events),
        round_traces=tuple(round_traces),
        stop_reason=stop_reason,
        adapter_call_counts=dict(call_counts),
        db_pre_snapshot=db_pre_snapshot,
        db_post_snapshot=db_post_snapshot,
        db_unchanged=db_unchanged,
        artifact_plan=artifact_plan,
    )
    return AiSandboxLiveShadowLoopServiceResult(
        request=request,
        validation=validation,
        trace=trace,
        artifact_plan=artifact_plan,
        stop_reason=stop_reason,
        rounds_completed=rounds_completed,
        db_pre_snapshot=db_pre_snapshot,
        db_post_snapshot=db_post_snapshot,
        db_unchanged=db_unchanged,
    )


def _stopped_actor_result(
    *,
    round_index: int,
    actor_id: str,
    role: AiSandboxActorRole,
    stop_reason: AiSandboxShadowLoopStopReason,
    context_fingerprint: str | None = None,
    summary_fingerprint: str | None = None,
    synthetic_memory_fingerprint: str | None = None,
    proposal_fingerprint: str | None = None,
    warnings: Sequence[str] = (),
    elapsed_ms: int | None = None,
) -> _ActorStepResult:
    trace = AiSandboxLiveShadowLoopActorTrace(
        round_index=round_index,
        actor_id=actor_id,
        role=role,
        status=_status_for_stop(stop_reason),
        stop_reason=stop_reason,
        context_fingerprint=context_fingerprint,
        summary_fingerprint=summary_fingerprint,
        synthetic_memory_fingerprint=synthetic_memory_fingerprint,
        proposal_fingerprint=proposal_fingerprint,
        warnings=tuple(warnings),
        elapsed_ms=elapsed_ms,
    )
    return _ActorStepResult(trace=trace, proposal=None, stop_reason=stop_reason)


def _context_stop(
    context: AiSandboxLiveContextRef,
    request: AiSandboxLiveShadowLoopRequest,
) -> AiSandboxShadowLoopStopReason | None:
    stop = _stop_from_metadata(context.log_metadata or {})
    if stop is not None:
        return stop
    if context.actor_id not in request.actor_order:
        return AiSandboxShadowLoopStopReason.ACTOR_MISSING
    if context.state_version != request.base_state_version:
        return AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH
    if context.base_state_version != request.base_state_version:
        return AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH
    return None


def _visible_summary_stop(
    summary: AiSandboxLiveVisibleSummaryRef,
    context: AiSandboxLiveContextRef,
    digest: AiSandboxLiveSyntheticMemoryDigest,
    request: AiSandboxLiveShadowLoopRequest,
) -> AiSandboxShadowLoopStopReason | None:
    stop = _stop_from_metadata(summary.log_metadata or {})
    if stop is not None:
        return stop
    if summary.state_version != request.base_state_version:
        return AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE
    if summary.context_fingerprint != context.context_fingerprint:
        return AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE
    if summary.synthetic_memory_fingerprint != digest.memory_fingerprint:
        return AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE
    return None


def _dry_run_stop(
    result: AiSandboxLiveDryRunResult,
) -> AiSandboxShadowLoopStopReason | None:
    if result.status == AiSandboxLiveDryRunStatus.COMPLETED:
        return None
    if result.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR:
        return AiSandboxShadowLoopStopReason.PROVIDER_ERROR
    if result.status == AiSandboxLiveDryRunStatus.TIMEOUT:
        return AiSandboxShadowLoopStopReason.TIMEOUT
    if result.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED:
        return AiSandboxShadowLoopStopReason.VALIDATION_REJECTED
    if result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP:
        return AiSandboxShadowLoopStopReason.SAFETY_STOP
    return _stop_from_value(result.provider_error_code or "")


def _collector_stop(
    proposal: AiSandboxLiveCollectedProposal,
) -> AiSandboxShadowLoopStopReason | None:
    status = proposal.validation_status.casefold()
    if status in {"validation_rejected", "invalid", "rejected"}:
        return AiSandboxShadowLoopStopReason.VALIDATION_REJECTED
    for warning in proposal.warnings:
        stop = _stop_from_value(warning)
        if stop is not None:
            return stop
    return None


def _proposal_immediate_stop(
    proposal: AiSandboxLiveCollectedProposal,
) -> AiSandboxShadowLoopStopReason | None:
    if _contains_combat_or_san_token(_proposal_scan_text(proposal)):
        return AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED
    return None


def _memory_budget_exhausted(digest: AiSandboxLiveSyntheticMemoryDigest) -> bool:
    if digest.budget_remaining < 0:
        return True
    return _stop_from_metadata(digest.log_metadata or {}) == (
        AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED
    )


def _repeated_action_stop(
    proposals_by_actor: Mapping[str, Sequence[AiSandboxLiveCollectedProposal]],
    *,
    enabled: bool,
) -> AiSandboxShadowLoopStopReason | None:
    if not enabled:
        return None
    for proposals in proposals_by_actor.values():
        if len(proposals) < 2:
            continue
        previous, current = proposals[-2], proposals[-1]
        previous_action = _normalize_action(previous.action_label)
        current_action = _normalize_action(current.action_label)
        if previous_action and previous_action == current_action:
            return AiSandboxShadowLoopStopReason.REPEATED_ACTION_LOOP
    return None


def _combat_or_san_stop(
    proposals_by_actor: Mapping[str, Sequence[AiSandboxLiveCollectedProposal]],
    *,
    enabled: bool,
) -> AiSandboxShadowLoopStopReason | None:
    if not enabled:
        return None
    for proposals in proposals_by_actor.values():
        if proposals and _contains_combat_or_san_token(_proposal_scan_text(proposals[-1])):
            return AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED
    return None


def _proposal_scan_text(proposal: AiSandboxLiveCollectedProposal) -> str:
    return "\n".join(
        (
            proposal.summary,
            proposal.action_label,
            proposal.rationale_summary,
            proposal.proposal_fingerprint,
            *proposal.warnings,
        )
    )


def _status_for_stop(
    stop_reason: AiSandboxShadowLoopStopReason,
) -> AiSandboxShadowLoopStepStatus:
    if stop_reason == AiSandboxShadowLoopStopReason.PROVIDER_ERROR:
        return AiSandboxShadowLoopStepStatus.PROVIDER_ERROR
    if stop_reason == AiSandboxShadowLoopStopReason.TIMEOUT:
        return AiSandboxShadowLoopStepStatus.TIMEOUT
    if stop_reason == AiSandboxShadowLoopStopReason.VALIDATION_REJECTED:
        return AiSandboxShadowLoopStepStatus.VALIDATION_REJECTED
    if stop_reason == AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE:
        return AiSandboxShadowLoopStepStatus.VISIBLE_SUMMARY_STALE
    return AiSandboxShadowLoopStepStatus.SAFETY_STOP


def _stop_from_metadata(
    metadata: Mapping[str, str],
) -> AiSandboxShadowLoopStopReason | None:
    for key in ("stop_reason", "status", "error"):
        stop = _stop_from_value(metadata.get(key, ""))
        if stop is not None:
            return stop
    return None


def _stop_from_value(value: str) -> AiSandboxShadowLoopStopReason | None:
    normalized = value.casefold().strip()
    if not normalized:
        return None
    if normalized in {"timed_out"}:
        return AiSandboxShadowLoopStopReason.TIMEOUT
    for reason in AiSandboxShadowLoopStopReason:
        if normalized == reason.value:
            return reason
    return None


def _normalize_action(value: str) -> str:
    return " ".join(value.casefold().split())


def _contains_combat_or_san_token(value: str) -> bool:
    lowered = value.casefold()
    if any(token in lowered for token in ("skill check", "san check")):
        return True
    if any(token in lowered for token in ("检定", "理智", "伤害", "战斗", "攻击")):
        return True
    words = {
        word.strip(".,;:!?()[]{}'\"")
        for word in lowered.replace("/", " ").replace("-", " ").split()
    }
    return bool(words.intersection(_COMBAT_OR_SAN_TOKENS))


def _artifact_plan_payload(plan: AiSandboxLiveArtifactWritePlan | None) -> JsonObject | None:
    if plan is None:
        return None
    return {
        "output_dir": plan.output_dir,
        "read_model_json_path": plan.read_model_json_path,
        "markdown_path": plan.markdown_path,
        "html_path": plan.html_path,
        "run_summary_path": plan.run_summary_path,
        "smoke_placeholder_path": plan.smoke_placeholder_path,
    }


def _call_counts() -> dict[str, int]:
    return {
        "context_loader": 0,
        "visible_summary_builder": 0,
        "dry_run_client": 0,
        "dry_run_collector": 0,
        "synthetic_memory_digest": 0,
        "synthetic_memory_append": 0,
        "db_probe": 0,
        "artifact_writer": 0,
        "safety_scanner": 0,
    }
