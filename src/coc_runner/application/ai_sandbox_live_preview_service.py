from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from coc_runner.application.ai_provider_contracts import JsonObject
from coc_runner.application.ai_sandbox_dry_run_collector import (
    build_sandbox_read_model_from_dry_runs,
)
from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxRunReadModel,
    AiSandboxStopReason,
)
from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
    AiSandboxRunRequest,
    AiSandboxRunnerMode,
    AiSandboxRunnerPolicy,
    AiSandboxRunnerPolicyViolation,
    AiSandboxRunnerStopReason,
    AiSandboxRunnerValidationResult,
    AiSandboxRunnerViolationSeverity,
)


@dataclass(frozen=True)
class AiSandboxVisibleSummaryPortResult:
    ok: bool
    summary_payload: JsonObject
    summary_metadata: JsonObject
    summary_path: str | None = None
    error_code: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class AiSandboxDryRunPortResult:
    ok: bool
    dry_run_result: JsonObject
    dry_run_path: str | None = None
    exit_code: int = 0
    error_code: str | None = None
    message: str | None = None


class AiSandboxVisibleSummaryPort(Protocol):
    def __call__(
        self,
        *,
        request: AiSandboxRunRequest,
        actor: AiSandboxActorPlan,
        turn_index: int,
    ) -> AiSandboxVisibleSummaryPortResult:
        ...


class AiSandboxDryRunPort(Protocol):
    def __call__(
        self,
        *,
        request: AiSandboxRunRequest,
        actor: AiSandboxActorPlan,
        turn_index: int,
        visible_summary: JsonObject,
    ) -> AiSandboxDryRunPortResult:
        ...


@dataclass(frozen=True)
class AiSandboxLivePreviewArtifact:
    role: AiSandboxActorRole
    actor_id: str
    summary_path: str | None
    dry_run_path: str | None
    summary_log_metadata: JsonObject
    dry_run_log_metadata: JsonObject
    smoke_exit_code: int

    def to_payload(self) -> JsonObject:
        return {
            "role": self.role.value,
            "actor_id": self.actor_id,
            "summary_path": self.summary_path,
            "dry_run_path": self.dry_run_path,
            "summary_log_metadata": dict(self.summary_log_metadata),
            "dry_run_log_metadata": dict(self.dry_run_log_metadata),
            "smoke_exit_code": self.smoke_exit_code,
        }


@dataclass(frozen=True)
class AiSandboxLivePreviewActorResult:
    actor: AiSandboxActorPlan
    result_status: str
    validation_status: str
    context_fingerprint: str | None
    visible_summary_fingerprint: str | None
    proposal_fingerprint: str | None
    canonical_state_mutated: bool
    warnings: tuple[str, ...] = ()

    def to_log_metadata(self) -> JsonObject:
        return {
            "role": self.actor.role.value,
            "actor_id": self.actor.actor_id,
            "result_status": self.result_status,
            "validation_status": self.validation_status,
            "context_fingerprint": self.context_fingerprint,
            "visible_summary_fingerprint": self.visible_summary_fingerprint,
            "proposal_fingerprint": self.proposal_fingerprint,
            "canonical_state_mutated": self.canonical_state_mutated,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class AiSandboxLivePreviewResult:
    request: AiSandboxRunRequest
    validation: AiSandboxRunnerValidationResult
    read_model: AiSandboxRunReadModel | None
    artifacts: tuple[AiSandboxLivePreviewArtifact, ...]
    actor_results: tuple[AiSandboxLivePreviewActorResult, ...]
    stop_reason: AiSandboxRunnerStopReason
    can_continue: bool
    warnings: tuple[str, ...]
    partial: bool

    @property
    def battle_report_lines(self) -> tuple[JsonObject, ...]:
        if self.read_model is None:
            return ()
        return tuple(line.to_payload() for line in self.read_model.battle_report_lines)

    def to_log_metadata(self) -> JsonObject:
        return {
            "session_id": self.request.session_id,
            "scenario_title": self.request.scenario_title,
            "scene_label": self.request.scene_label,
            "mode": self.request.mode.value,
            "state_version": self.request.state_version,
            "stop_reason": self.stop_reason.value,
            "can_continue": self.can_continue,
            "partial": self.partial,
            "validation": self.validation.to_payload(),
            "warnings": list(self.warnings),
            "artifacts": [artifact.to_payload() for artifact in self.artifacts],
            "actor_results": [
                actor_result.to_log_metadata() for actor_result in self.actor_results
            ],
            "read_model": (
                self.read_model.to_log_metadata() if self.read_model is not None else None
            ),
        }


@dataclass(frozen=True)
class AiSandboxLivePreviewPorts:
    export_visible_summary: AiSandboxVisibleSummaryPort
    run_manual_dry_run: AiSandboxDryRunPort


class AiSandboxLivePreviewService:
    def __init__(
        self,
        ports: AiSandboxLivePreviewPorts,
        *,
        runner_policy: AiSandboxRunnerPolicy | None = None,
    ) -> None:
        self._ports = ports
        self._runner_policy = runner_policy or AiSandboxRunnerPolicy()

    def run_single_round(
        self,
        request: AiSandboxRunRequest,
    ) -> AiSandboxLivePreviewResult:
        validation = self._validate_request(request)
        if not validation.is_valid:
            return AiSandboxLivePreviewResult(
                request=request,
                validation=validation,
                read_model=None,
                artifacts=(),
                actor_results=(),
                stop_reason=_stop_reason_for_validation(validation),
                can_continue=False,
                warnings=tuple(warning.code for warning in validation.warnings),
                partial=False,
            )

        plan = self._runner_policy.build_plan(request)
        artifacts: list[AiSandboxLivePreviewArtifact] = []
        actor_results: list[AiSandboxLivePreviewActorResult] = []
        dry_run_results: list[JsonObject] = []
        warnings: list[str] = []
        stop_reason = AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED
        partial = False

        for turn_index, actor in enumerate(plan.actors_in_order, start=1):
            summary_result = self._ports.export_visible_summary(
                request=request,
                actor=actor,
                turn_index=turn_index,
            )
            if not summary_result.ok:
                stop_reason = _summary_failure_stop_reason(summary_result)
                warnings.append(summary_result.error_code or stop_reason.value)
                partial = True
                break

            dry_run_result = self._ports.run_manual_dry_run(
                request=request,
                actor=actor,
                turn_index=turn_index,
                visible_summary=summary_result.summary_payload,
            )
            dry_run_payload = _attach_visible_summary_metadata(
                dry_run_result.dry_run_result,
                summary_result.summary_payload,
            )
            artifacts.append(
                AiSandboxLivePreviewArtifact(
                    role=actor.role,
                    actor_id=actor.actor_id,
                    summary_path=summary_result.summary_path,
                    dry_run_path=dry_run_result.dry_run_path,
                    summary_log_metadata=_summary_log_metadata(summary_result),
                    dry_run_log_metadata=_dry_run_log_metadata(dry_run_payload),
                    smoke_exit_code=dry_run_result.exit_code,
                )
            )
            dry_run_results.append(dry_run_payload)

            read_model = _build_read_model(request, dry_run_results)
            actor_results = _actor_results_from_read_model(plan.actors_in_order, read_model)
            stop_reason = _runner_stop_reason_from_read_model(
                read_model,
                smoke_failed=not dry_run_result.ok,
            )
            if stop_reason != AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED:
                if dry_run_result.error_code:
                    warnings.append(dry_run_result.error_code)
                partial = turn_index < len(plan.actors_in_order)
                break

        final_read_model = _build_read_model(request, dry_run_results) if dry_run_results else None
        if final_read_model is not None:
            actor_results = _actor_results_from_read_model(plan.actors_in_order, final_read_model)
            stop_reason = _runner_stop_reason_from_read_model(
                final_read_model,
                smoke_failed=stop_reason == AiSandboxRunnerStopReason.PROVIDER_ERROR,
            )

        return AiSandboxLivePreviewResult(
            request=request,
            validation=validation,
            read_model=final_read_model,
            artifacts=tuple(artifacts),
            actor_results=tuple(actor_results),
            stop_reason=stop_reason,
            can_continue=False,
            warnings=tuple(dict.fromkeys(warnings)),
            partial=partial,
        )

    def _validate_request(
        self,
        request: AiSandboxRunRequest,
    ) -> AiSandboxRunnerValidationResult:
        base = self._runner_policy.validate_request(request)
        errors = list(base.errors)
        warnings = list(base.warnings)
        if request.mode != AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW:
            errors.append(
                AiSandboxRunnerPolicyViolation(
                    code="single_round_live_preview_required",
                    message="AiSandboxLivePreviewService only supports single_round_live_preview.",
                    field="mode",
                )
            )
        if errors:
            return AiSandboxRunnerValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=tuple(warnings),
                policy_decision="reject",
            )
        return AiSandboxRunnerValidationResult(
            is_valid=True,
            errors=(),
            warnings=tuple(warnings),
            policy_decision="allow_single_round_live_preview",
        )


def _build_read_model(
    request: AiSandboxRunRequest,
    dry_run_results: list[JsonObject],
) -> AiSandboxRunReadModel:
    return build_sandbox_read_model_from_dry_runs(
        session_id=request.session_id,
        scenario_title=request.scenario_title,
        scene_label=request.scene_label,
        state_version=request.state_version,
        dry_run_results=dry_run_results,
    )


def _attach_visible_summary_metadata(
    dry_run_payload: JsonObject,
    summary_payload: JsonObject,
) -> JsonObject:
    enriched = dict(dry_run_payload)
    summary_fingerprint = summary_payload.get("summary_fingerprint")
    if isinstance(summary_fingerprint, str) and summary_fingerprint:
        enriched["visible_summary_fingerprint"] = summary_fingerprint
        enriched["visible_summary"] = {
            "summary_fingerprint": summary_fingerprint,
            "summary_length": len(str(summary_payload.get("summary_text") or "")),
            "source_scope": list(summary_payload.get("source_scope") or []),
        }
    return enriched


def _summary_log_metadata(
    result: AiSandboxVisibleSummaryPortResult,
) -> JsonObject:
    metadata = result.summary_metadata.get("summary_log_metadata")
    if isinstance(metadata, dict):
        return dict(metadata)
    summary_fingerprint = result.summary_payload.get("summary_fingerprint")
    return {
        "role": result.summary_payload.get("role"),
        "actor_id": result.summary_payload.get("actor_id"),
        "state_version": result.summary_payload.get("state_version"),
        "context_fingerprint": result.summary_payload.get("context_fingerprint"),
        "summary_fingerprint": summary_fingerprint,
        "summary_length": len(str(result.summary_payload.get("summary_text") or "")),
        "source_scope": list(result.summary_payload.get("source_scope") or []),
    }


def _dry_run_log_metadata(payload: JsonObject) -> JsonObject:
    trace = payload.get("trace") if isinstance(payload.get("trace"), dict) else {}
    proposal = payload.get("proposal") if isinstance(payload.get("proposal"), dict) else {}
    validation = payload.get("validation") if isinstance(payload.get("validation"), dict) else {}
    return {
        "role": payload.get("role"),
        "actor_id": payload.get("actor_id"),
        "result_status": payload.get("result_status") or trace.get("result_status"),
        "validation_is_valid": validation.get("is_valid"),
        "state_version_before": payload.get("state_version_before"),
        "state_version_after": payload.get("state_version_after"),
        "canonical_state_mutated": bool(payload.get("canonical_state_mutated")),
        "context_fingerprint": trace.get("context_fingerprint")
        or payload.get("context_fingerprint"),
        "visible_summary_fingerprint": payload.get("visible_summary_fingerprint"),
        "proposal_fingerprint": proposal.get("fingerprint")
        or trace.get("proposal_fingerprint"),
    }


def _actor_results_from_read_model(
    actors_in_order: tuple[AiSandboxActorPlan, ...],
    read_model: AiSandboxRunReadModel,
) -> tuple[AiSandboxLivePreviewActorResult, ...]:
    turns = (
        read_model.rounds[0].turns
        if read_model.rounds
        else ()
    )
    results: list[AiSandboxLivePreviewActorResult] = []
    actors_by_id = {actor.actor_id: actor for actor in actors_in_order}
    for turn in turns:
        actor = actors_by_id.get(turn.actor_id or "keeper")
        if actor is None and turn.role.value == AiSandboxActorRole.KEEPER.value:
            actor = next(
                (candidate for candidate in actors_in_order if candidate.role == AiSandboxActorRole.KEEPER),
                None,
            )
        if actor is None:
            continue
        results.append(
            AiSandboxLivePreviewActorResult(
                actor=actor,
                result_status=turn.result_status,
                validation_status=turn.validation_status,
                context_fingerprint=turn.context_fingerprint,
                visible_summary_fingerprint=turn.visible_summary_fingerprint,
                proposal_fingerprint=turn.proposal_fingerprint,
                canonical_state_mutated=turn.canonical_state_mutated,
                warnings=turn.warnings,
            )
        )
    return tuple(results)


def _runner_stop_reason_from_read_model(
    read_model: AiSandboxRunReadModel,
    *,
    smoke_failed: bool,
) -> AiSandboxRunnerStopReason:
    if smoke_failed:
        return AiSandboxRunnerStopReason.PROVIDER_ERROR
    if read_model.stop_reason == AiSandboxStopReason.SAFETY_STOP:
        return AiSandboxRunnerStopReason.SAFETY_STOP
    if read_model.stop_reason == AiSandboxStopReason.PROVIDER_ERROR:
        return AiSandboxRunnerStopReason.PROVIDER_ERROR
    if read_model.stop_reason == AiSandboxStopReason.VALIDATION_REJECTED:
        return AiSandboxRunnerStopReason.VALIDATION_REJECTED
    return AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED


def _summary_failure_stop_reason(
    result: AiSandboxVisibleSummaryPortResult,
) -> AiSandboxRunnerStopReason:
    code = (result.error_code or "").lower()
    if "stale" in code or "state_version" in code or "fingerprint" in code:
        return AiSandboxRunnerStopReason.VISIBLE_SUMMARY_STALE
    return AiSandboxRunnerStopReason.SAFETY_STOP


def _stop_reason_for_validation(
    validation: AiSandboxRunnerValidationResult,
) -> AiSandboxRunnerStopReason:
    codes = {error.code for error in validation.errors}
    if "autonomous_authoritative_forbidden" in codes:
        return AiSandboxRunnerStopReason.SAFETY_STOP
    if "invalid_base_url" in codes:
        return AiSandboxRunnerStopReason.PROVIDER_ERROR
    if "missing_keeper" in codes or "actor_missing" in codes or "too_many_players" in codes:
        return AiSandboxRunnerStopReason.ACTOR_MISSING
    return AiSandboxRunnerStopReason.SAFETY_STOP
