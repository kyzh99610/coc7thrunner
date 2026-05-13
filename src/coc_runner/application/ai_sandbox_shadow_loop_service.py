from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowCollectedProposal,
    AiSandboxShadowLoopActorStep,
    AiSandboxShadowLoopArtifactManifest,
    AiSandboxShadowLoopDbProbeSnapshot,
    AiSandboxShadowLoopPlan,
    AiSandboxShadowLoopPolicy,
    AiSandboxShadowLoopPortSet,
    AiSandboxShadowLoopRequest,
    AiSandboxShadowLoopRunResult,
    AiSandboxShadowLoopRunStatus,
    AiSandboxShadowLoopStepStatus,
    AiSandboxShadowLoopStopReason,
    AiSandboxShadowLoopValidationResult,
    AiSandboxShadowMemoryDigest,
)
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
    AiSandboxShadowMemoryVisibility,
)


JsonObject = dict[str, Any]

_EMPTY_MEMORY_DIGEST = AiSandboxShadowMemoryDigest(
    entry_count=0,
    character_count=0,
    digest_fingerprint="empty-shadow-memory",
    budget_remaining=0,
)
_COMBAT_OR_SAN_TOKENS = (
    "attack",
    "damage",
    "sanity",
    "combat",
    "chase",
    "skill check",
    "dice",
    "roll",
    "检定",
    "理智",
    "伤害",
    "战斗",
)


@dataclass(frozen=True)
class AiSandboxShadowLoopServiceConfig:
    enable_repeated_action_detector: bool = True
    enable_combat_or_san_detector: bool = True


@dataclass(frozen=True)
class AiSandboxShadowLoopServiceTrace:
    validation: AiSandboxShadowLoopValidationResult
    events: tuple[str, ...]
    actor_steps: tuple[AiSandboxShadowLoopActorStep, ...]
    stop_reason: AiSandboxShadowLoopStopReason
    port_call_counts: Mapping[str, int]
    db_pre_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None
    db_post_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None
    db_unchanged: bool | None
    artifact_manifest_status: str

    def to_payload(self) -> JsonObject:
        return {
            "validation": self.validation.to_payload(),
            "events": list(self.events),
            "actor_steps": [
                {
                    "round_index": step.round_index,
                    "actor_id": step.actor_id,
                    "role": step.role.value,
                    "status": step.status.value,
                    "stop_reason": step.stop_reason.value if step.stop_reason else None,
                    "summary_fingerprint": step.summary_fingerprint,
                    "proposal_fingerprint": step.proposal_fingerprint,
                    "memory_entry_id": step.memory_entry_id,
                    "warnings": list(step.warnings),
                    "elapsed_ms": step.elapsed_ms,
                }
                for step in self.actor_steps
            ],
            "stop_reason": self.stop_reason.value,
            "port_call_counts": dict(self.port_call_counts),
            "db_pre_snapshot": (
                self.db_pre_snapshot.to_payload() if self.db_pre_snapshot else None
            ),
            "db_post_snapshot": (
                self.db_post_snapshot.to_payload() if self.db_post_snapshot else None
            ),
            "db_unchanged": self.db_unchanged,
            "artifact_manifest_status": self.artifact_manifest_status,
        }


@dataclass(frozen=True)
class AiSandboxShadowLoopServiceResult:
    plan: AiSandboxShadowLoopPlan
    run_result: AiSandboxShadowLoopRunResult
    trace: AiSandboxShadowLoopServiceTrace
    read_model: object | None
    memory_entries: tuple[AiSandboxShadowMemoryEntry, ...]


class AiSandboxShadowLoopService:
    def __init__(
        self,
        *,
        policy: AiSandboxShadowLoopPolicy | None = None,
        config: AiSandboxShadowLoopServiceConfig | None = None,
    ) -> None:
        self._policy = policy or AiSandboxShadowLoopPolicy()
        self._config = config or AiSandboxShadowLoopServiceConfig()

    def run(
        self,
        *,
        request: AiSandboxShadowLoopRequest,
        ports: AiSandboxShadowLoopPortSet,
    ) -> AiSandboxShadowLoopServiceResult:
        plan = self._policy.build_plan(request)
        events: list[str] = ["validate_request"]
        actor_steps: list[AiSandboxShadowLoopActorStep] = []
        memory_entries: list[AiSandboxShadowMemoryEntry] = []
        call_counts = _call_counts()
        read_model: object | None = None
        db_pre_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None = None
        db_post_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None = None
        db_unchanged: bool | None = None

        if not plan.validation.is_valid:
            events.append("stop:validation_rejected")
            run_result = _run_result(
                plan=plan,
                status=AiSandboxShadowLoopRunStatus.FAILED_SAFE,
                stop_reason=AiSandboxShadowLoopStopReason.VALIDATION_REJECTED,
                rounds_completed=0,
                actor_steps=(),
                db_pre_snapshot=None,
                db_post_snapshot=None,
                db_unchanged=None,
            )
            return _service_result(
                plan=plan,
                run_result=run_result,
                trace=_trace(
                    validation=plan.validation,
                    events=events,
                    actor_steps=actor_steps,
                    stop_reason=run_result.stop_reason,
                    call_counts=call_counts,
                    db_pre_snapshot=None,
                    db_post_snapshot=None,
                    db_unchanged=None,
                    artifact_manifest_status=plan.artifact_manifest.write_status,
                ),
                read_model=None,
                memory_entries=(),
            )

        missing_ports = ports.missing_ports()
        if missing_ports:
            events.append("stop:missing_port")
            run_result = _run_result(
                plan=plan,
                status=AiSandboxShadowLoopRunStatus.FAILED_SAFE,
                stop_reason=AiSandboxShadowLoopStopReason.SAFETY_STOP,
                rounds_completed=0,
                actor_steps=(),
                db_pre_snapshot=None,
                db_post_snapshot=None,
                db_unchanged=None,
            )
            return _service_result(
                plan=plan,
                run_result=run_result,
                trace=_trace(
                    validation=plan.validation,
                    events=[*events, *[f"missing_port:{name}" for name in missing_ports]],
                    actor_steps=actor_steps,
                    stop_reason=run_result.stop_reason,
                    call_counts=call_counts,
                    db_pre_snapshot=None,
                    db_post_snapshot=None,
                    db_unchanged=None,
                    artifact_manifest_status=plan.artifact_manifest.write_status,
                ),
                read_model=None,
                memory_entries=(),
            )

        assert ports.context_loader is not None
        assert ports.visible_summary_builder is not None
        assert ports.dry_run_client is not None
        assert ports.dry_run_collector is not None
        assert ports.synthetic_memory_store is not None
        assert ports.read_model_builder is not None
        assert ports.artifact_writer is not None
        assert ports.safety_scanner is not None
        assert ports.db_state_probe is not None

        call_counts["db_state_probe"] += 1
        db_pre_snapshot = ports.db_state_probe.snapshot(session_id=request.session_id)
        events.append("db_pre_snapshot")

        stop_reason: AiSandboxShadowLoopStopReason | None = None
        rounds_completed = 0
        completed_by_actor: dict[str, list[AiSandboxShadowCollectedProposal]] = {}

        for round_index in plan.expected_round_indexes:
            events.append(f"round:{round_index}:start")
            for actor_id in plan.actor_order:
                role = (
                    AiSandboxActorRole.KEEPER
                    if actor_id == request.keeper_actor_id
                    else AiSandboxActorRole.PLAYER
                )
                step, entry, digest, stop_reason = self._run_actor_step(
                    ports=ports,
                    request=request,
                    round_index=round_index,
                    actor_id=actor_id,
                    role=role,
                    call_counts=call_counts,
                )
                actor_steps.append(step)
                events.append(f"actor:{round_index}:{actor_id}:{step.status.value}")
                if entry is not None:
                    memory_entries.append(entry)
                if digest is not None:
                    events.append(f"memory:{round_index}:{actor_id}:{digest.entry_count}")
                if step.status == AiSandboxShadowLoopStepStatus.COMPLETED:
                    proposal = _proposal_from_step(step)
                    if proposal is not None:
                        completed_by_actor.setdefault(actor_id, []).append(proposal)
                if stop_reason is not None:
                    events.append(f"stop:{stop_reason.value}")
                    break
            if stop_reason is not None:
                break
            rounds_completed = round_index
            repeated = _repeated_action_stop(completed_by_actor, enabled=self._config.enable_repeated_action_detector)
            if repeated is not None:
                stop_reason = repeated
                events.append(f"stop:{stop_reason.value}")
                break
            combat_or_san = _combat_or_san_stop(
                completed_by_actor,
                enabled=self._config.enable_combat_or_san_detector,
            )
            if combat_or_san is not None:
                stop_reason = combat_or_san
                events.append(f"stop:{stop_reason.value}")
                break
            events.append(f"round:{round_index}:complete")

        if stop_reason is None:
            stop_reason = AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
            events.append(f"stop:{stop_reason.value}")

        call_counts["read_model_builder"] += 1
        read_model = ports.read_model_builder.build_read_model(
            plan=plan,
            memory_entries=tuple(memory_entries),
        )

        run_result = _run_result(
            plan=plan,
            status=(
                AiSandboxShadowLoopRunStatus.COMPLETED
                if stop_reason == AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
                else AiSandboxShadowLoopRunStatus.STOPPED
            ),
            stop_reason=stop_reason,
            rounds_completed=rounds_completed,
            actor_steps=tuple(actor_steps),
            db_pre_snapshot=db_pre_snapshot,
            db_post_snapshot=None,
            db_unchanged=None,
        )

        call_counts["artifact_writer"] += 1
        artifact_manifest = ports.artifact_writer.write_artifacts(
            plan=plan,
            run_result=run_result,
            read_model=read_model,
        )
        run_result = replace(run_result, artifact_manifest=artifact_manifest)
        events.append("artifact_writer")

        call_counts["db_state_probe"] += 1
        db_post_snapshot = ports.db_state_probe.snapshot(session_id=request.session_id)
        db_unchanged = db_post_snapshot.unchanged_from(db_pre_snapshot)
        events.append("db_post_snapshot")
        if not db_unchanged:
            stop_reason = AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED
            events.append(f"stop:{stop_reason.value}")
            run_result = replace(
                run_result,
                status=AiSandboxShadowLoopRunStatus.FAILED_SAFE,
                stop_reason=stop_reason,
                db_post_snapshot=db_post_snapshot,
                db_unchanged=False,
            )
        else:
            run_result = replace(
                run_result,
                db_post_snapshot=db_post_snapshot,
                db_unchanged=True,
            )

        return _service_result(
            plan=plan,
            run_result=run_result,
            trace=_trace(
                validation=plan.validation,
                events=events,
                actor_steps=actor_steps,
                stop_reason=run_result.stop_reason,
                call_counts=call_counts,
                db_pre_snapshot=db_pre_snapshot,
                db_post_snapshot=db_post_snapshot,
                db_unchanged=db_unchanged,
                artifact_manifest_status=run_result.artifact_manifest.write_status,
            ),
            read_model=read_model,
            memory_entries=tuple(memory_entries),
        )

    def _run_actor_step(
        self,
        *,
        ports: AiSandboxShadowLoopPortSet,
        request: AiSandboxShadowLoopRequest,
        round_index: int,
        actor_id: str,
        role: AiSandboxActorRole,
        call_counts: dict[str, int],
    ) -> tuple[
        AiSandboxShadowLoopActorStep,
        AiSandboxShadowMemoryEntry | None,
        AiSandboxShadowMemoryDigest | None,
        AiSandboxShadowLoopStopReason | None,
    ]:
        assert ports.context_loader is not None
        assert ports.visible_summary_builder is not None
        assert ports.dry_run_client is not None
        assert ports.dry_run_collector is not None
        assert ports.synthetic_memory_store is not None
        assert ports.safety_scanner is not None

        call_counts["context_loader"] += 1
        context = ports.context_loader.load_context(
            session_id=request.session_id,
            actor_id=actor_id,
            base_state_version=request.base_state_version,
        )
        context_stop = _context_stop(context, request)
        if context_stop is not None:
            return (
                _stopped_step(actor_id, role, round_index, context_stop),
                None,
                None,
                context_stop,
            )

        call_counts["synthetic_memory_store_digest"] += 1
        memory_digest = ports.synthetic_memory_store.digest_for_actor(
            actor_id=actor_id,
            round_index=round_index,
        )

        call_counts["visible_summary_builder"] += 1
        visible_summary = ports.visible_summary_builder.build_visible_summary(
            actor_id=actor_id,
            round_index=round_index,
            context=context,
            synthetic_memory_digest=memory_digest,
        )
        summary_stop = _visible_summary_stop(visible_summary, context, request)
        if summary_stop is not None:
            return (
                _stopped_step(actor_id, role, round_index, summary_stop),
                None,
                None,
                summary_stop,
            )

        call_counts["dry_run_client"] += 1
        dry_run = ports.dry_run_client.run_dry_run(
            actor_id=actor_id,
            visible_summary=visible_summary,
            base_url=request.base_url,
            timeout_seconds=request.timeout_seconds,
        )
        dry_run_stop = _dry_run_stop(dry_run.provider_error, dry_run.sanitized_result)
        if dry_run_stop is not None:
            return (
                _stopped_step(actor_id, role, round_index, dry_run_stop),
                None,
                None,
                dry_run_stop,
            )

        call_counts["dry_run_collector"] += 1
        proposal = ports.dry_run_collector.collect(
            actor_id=actor_id,
            round_index=round_index,
            dry_run_result=dry_run.sanitized_result,
        )
        collector_stop = _collector_stop(proposal)
        if collector_stop is not None:
            return (
                _stopped_step(actor_id, role, round_index, collector_stop),
                None,
                None,
                collector_stop,
            )

        call_counts["safety_scanner"] += 1
        safety = ports.safety_scanner.scan_text(
            text=_proposal_scan_text(proposal),
            field=f"round.{round_index}.{actor_id}",
        )
        if not safety.is_safe:
            return (
                _stopped_step(
                    actor_id,
                    role,
                    round_index,
                    AiSandboxShadowLoopStopReason.SAFETY_STOP,
                    warnings=tuple(error.code for error in safety.violations),
                ),
                None,
                None,
                AiSandboxShadowLoopStopReason.SAFETY_STOP,
            )

        immediate_stop = _proposal_immediate_stop(proposal)
        if immediate_stop is not None:
            return (
                _stopped_step(actor_id, role, round_index, immediate_stop),
                None,
                None,
                immediate_stop,
            )

        entry = _memory_entry_from_proposal(
            proposal=proposal,
            role=role,
            visible_summary_fingerprint=visible_summary.summary_fingerprint,
        )
        call_counts["synthetic_memory_store_append"] += 1
        appended_digest = ports.synthetic_memory_store.append(entry)
        if _memory_budget_exhausted(appended_digest):
            return (
                _stopped_step(
                    actor_id,
                    role,
                    round_index,
                    AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED,
                ),
                entry,
                appended_digest,
                AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED,
            )

        return (
            AiSandboxShadowLoopActorStep(
                actor_id=actor_id,
                role=role,
                round_index=round_index,
                status=AiSandboxShadowLoopStepStatus.COMPLETED,
                summary_fingerprint=visible_summary.summary_fingerprint,
                proposal_fingerprint=proposal.proposal_fingerprint,
                memory_entry_id=entry.entry_id,
                elapsed_ms=dry_run.elapsed_ms,
                metadata={
                    "summary": proposal.summary,
                    "action_label": proposal.action_label,
                },
            ),
            entry,
            appended_digest,
            None,
        )


def _context_stop(context: object, request: AiSandboxShadowLoopRequest) -> AiSandboxShadowLoopStopReason | None:
    metadata = _metadata(context)
    metadata_stop = _stop_from_metadata(metadata)
    if metadata_stop is not None:
        return metadata_stop
    if getattr(context, "actor_id", None) is None:
        return AiSandboxShadowLoopStopReason.ACTOR_MISSING
    if getattr(context, "base_state_version", request.base_state_version) != request.base_state_version:
        return AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH
    return None


def _visible_summary_stop(
    visible_summary: object,
    context: object,
    request: AiSandboxShadowLoopRequest,
) -> AiSandboxShadowLoopStopReason | None:
    metadata_stop = _stop_from_metadata(_metadata(visible_summary))
    if metadata_stop is not None:
        return metadata_stop
    if getattr(visible_summary, "state_version", request.base_state_version) != request.base_state_version:
        return AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE
    if getattr(visible_summary, "context_fingerprint", None) != getattr(
        context,
        "context_fingerprint",
        None,
    ):
        return AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE
    return None


def _dry_run_stop(
    provider_error: str | None,
    sanitized_result: Mapping[str, Any],
) -> AiSandboxShadowLoopStopReason | None:
    stop = _stop_from_value(provider_error or "")
    if stop is not None:
        return stop
    stop = _stop_from_value(str(sanitized_result.get("stop_reason", "")))
    if stop is not None:
        return stop
    status = str(sanitized_result.get("status", "")).casefold()
    if status == "timeout":
        return AiSandboxShadowLoopStopReason.TIMEOUT
    if status in {"provider_error", "error"}:
        return AiSandboxShadowLoopStopReason.PROVIDER_ERROR
    return None


def _collector_stop(
    proposal: AiSandboxShadowCollectedProposal,
) -> AiSandboxShadowLoopStopReason | None:
    status = proposal.validation_status.casefold()
    if status in {"validation_rejected", "invalid", "rejected"}:
        return AiSandboxShadowLoopStopReason.VALIDATION_REJECTED
    for warning in proposal.safety_warnings:
        stop = _stop_from_value(warning)
        if stop is not None:
            return stop
    return None


def _proposal_immediate_stop(
    proposal: AiSandboxShadowCollectedProposal,
) -> AiSandboxShadowLoopStopReason | None:
    if _contains_combat_or_san_token(_proposal_scan_text(proposal)):
        return AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED
    return None


def _memory_budget_exhausted(digest: AiSandboxShadowMemoryDigest) -> bool:
    if digest.budget_remaining < 0:
        return True
    metadata = digest.metadata or {}
    return _stop_from_metadata(metadata) == AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED


def _memory_entry_from_proposal(
    *,
    proposal: AiSandboxShadowCollectedProposal,
    role: AiSandboxActorRole,
    visible_summary_fingerprint: str,
) -> AiSandboxShadowMemoryEntry:
    return AiSandboxShadowMemoryEntry.build(
        entry_id=f"shadow-loop-r{proposal.round_index}-{proposal.actor_id}",
        round_index=proposal.round_index,
        actor_id=proposal.actor_id,
        role=role,
        summary=proposal.summary,
        action_label=proposal.action_label,
        visibility=(
            AiSandboxShadowMemoryVisibility.KEEPER_ONLY
            if role == AiSandboxActorRole.KEEPER
            else AiSandboxShadowMemoryVisibility.PUBLIC
        ),
        source_proposal_fingerprint=proposal.proposal_fingerprint,
        source_visible_summary_fingerprint=visible_summary_fingerprint,
        not_authoritative=True,
        metadata={
            "kind": "shadow_loop_synthetic_memory",
            "validation_status": proposal.validation_status,
        },
    )


def _repeated_action_stop(
    proposals_by_actor: Mapping[str, Sequence[AiSandboxShadowCollectedProposal]],
    *,
    enabled: bool,
) -> AiSandboxShadowLoopStopReason | None:
    if not enabled:
        return None
    for proposals in proposals_by_actor.values():
        if len(proposals) < 2:
            continue
        previous, current = proposals[-2], proposals[-1]
        if _normalize_action(previous.action_label) and _normalize_action(previous.action_label) == _normalize_action(current.action_label):
            return AiSandboxShadowLoopStopReason.REPEATED_ACTION_LOOP
    return None


def _combat_or_san_stop(
    proposals_by_actor: Mapping[str, Sequence[AiSandboxShadowCollectedProposal]],
    *,
    enabled: bool,
) -> AiSandboxShadowLoopStopReason | None:
    if not enabled:
        return None
    for proposals in proposals_by_actor.values():
        if proposals and _contains_combat_or_san_token(_proposal_scan_text(proposals[-1])):
            return AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED
    return None


def _proposal_from_step(
    step: AiSandboxShadowLoopActorStep,
) -> AiSandboxShadowCollectedProposal | None:
    metadata = step.metadata or {}
    if not step.proposal_fingerprint:
        return None
    return AiSandboxShadowCollectedProposal(
        actor_id=step.actor_id,
        round_index=step.round_index,
        summary=metadata.get("summary", ""),
        action_label=metadata.get("action_label", ""),
        rationale="",
        proposal_fingerprint=step.proposal_fingerprint,
        validation_status="valid",
    )


def _stopped_step(
    actor_id: str,
    role: AiSandboxActorRole,
    round_index: int,
    stop_reason: AiSandboxShadowLoopStopReason,
    *,
    warnings: tuple[str, ...] = (),
) -> AiSandboxShadowLoopActorStep:
    return AiSandboxShadowLoopActorStep(
        actor_id=actor_id,
        role=role,
        round_index=round_index,
        status=_status_for_stop(stop_reason),
        stop_reason=stop_reason,
        warnings=warnings,
    )


def _status_for_stop(stop_reason: AiSandboxShadowLoopStopReason) -> AiSandboxShadowLoopStepStatus:
    if stop_reason == AiSandboxShadowLoopStopReason.PROVIDER_ERROR:
        return AiSandboxShadowLoopStepStatus.PROVIDER_ERROR
    if stop_reason == AiSandboxShadowLoopStopReason.TIMEOUT:
        return AiSandboxShadowLoopStepStatus.TIMEOUT
    if stop_reason == AiSandboxShadowLoopStopReason.VALIDATION_REJECTED:
        return AiSandboxShadowLoopStepStatus.VALIDATION_REJECTED
    if stop_reason == AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE:
        return AiSandboxShadowLoopStepStatus.VISIBLE_SUMMARY_STALE
    return AiSandboxShadowLoopStepStatus.SAFETY_STOP


def _proposal_scan_text(proposal: AiSandboxShadowCollectedProposal) -> str:
    metadata_text = " ".join(
        f"{key} {value}" for key, value in (proposal.metadata or {}).items()
    )
    return "\n".join(
        (
            proposal.summary,
            proposal.action_label,
            proposal.rationale,
            proposal.proposal_fingerprint,
            *proposal.safety_warnings,
            metadata_text,
        )
    )


def _metadata(value: object) -> Mapping[str, str]:
    metadata = getattr(value, "metadata", None)
    return metadata if isinstance(metadata, Mapping) else {}


def _stop_from_metadata(metadata: Mapping[str, str]) -> AiSandboxShadowLoopStopReason | None:
    for key in ("stop_reason", "status", "error"):
        value = metadata.get(key)
        stop = _stop_from_value(value or "")
        if stop is not None:
            return stop
    return None


def _stop_from_value(value: str) -> AiSandboxShadowLoopStopReason | None:
    normalized = value.casefold().strip()
    if not normalized:
        return None
    if normalized in {"timeout", "timed_out"}:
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
    if any(token in lowered for token in ("检定", "理智", "伤害", "战斗")):
        return True
    words = {
        word.strip(".,;:!?()[]{}'\"")
        for word in lowered.replace("/", " ").replace("-", " ").split()
    }
    return bool(words.intersection(_COMBAT_OR_SAN_TOKENS + ("san",)))


def _call_counts() -> dict[str, int]:
    return {
        "context_loader": 0,
        "visible_summary_builder": 0,
        "dry_run_client": 0,
        "dry_run_collector": 0,
        "synthetic_memory_store_digest": 0,
        "synthetic_memory_store_append": 0,
        "read_model_builder": 0,
        "artifact_writer": 0,
        "safety_scanner": 0,
        "db_state_probe": 0,
    }


def _run_result(
    *,
    plan: AiSandboxShadowLoopPlan,
    status: AiSandboxShadowLoopRunStatus,
    stop_reason: AiSandboxShadowLoopStopReason,
    rounds_completed: int,
    actor_steps: tuple[AiSandboxShadowLoopActorStep, ...],
    db_pre_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None,
    db_post_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None,
    db_unchanged: bool | None,
    artifact_manifest: AiSandboxShadowLoopArtifactManifest | None = None,
) -> AiSandboxShadowLoopRunResult:
    return AiSandboxShadowLoopRunResult(
        status=status,
        stop_reason=stop_reason,
        rounds_completed=rounds_completed,
        actor_steps=actor_steps,
        artifact_manifest=artifact_manifest or plan.artifact_manifest,
        db_pre_snapshot=db_pre_snapshot,
        db_post_snapshot=db_post_snapshot,
        db_unchanged=db_unchanged,
    )


def _trace(
    *,
    validation: AiSandboxShadowLoopValidationResult,
    events: Sequence[str],
    actor_steps: Sequence[AiSandboxShadowLoopActorStep],
    stop_reason: AiSandboxShadowLoopStopReason,
    call_counts: Mapping[str, int],
    db_pre_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None,
    db_post_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None,
    db_unchanged: bool | None,
    artifact_manifest_status: str,
) -> AiSandboxShadowLoopServiceTrace:
    return AiSandboxShadowLoopServiceTrace(
        validation=validation,
        events=tuple(events),
        actor_steps=tuple(actor_steps),
        stop_reason=stop_reason,
        port_call_counts=dict(call_counts),
        db_pre_snapshot=db_pre_snapshot,
        db_post_snapshot=db_post_snapshot,
        db_unchanged=db_unchanged,
        artifact_manifest_status=artifact_manifest_status,
    )


def _service_result(
    *,
    plan: AiSandboxShadowLoopPlan,
    run_result: AiSandboxShadowLoopRunResult,
    trace: AiSandboxShadowLoopServiceTrace,
    read_model: object | None,
    memory_entries: Sequence[AiSandboxShadowMemoryEntry],
) -> AiSandboxShadowLoopServiceResult:
    return AiSandboxShadowLoopServiceResult(
        plan=plan,
        run_result=run_result,
        trace=trace,
        read_model=read_model,
        memory_entries=tuple(memory_entries),
    )
