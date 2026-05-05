from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from coc_runner.application.ai_turn_loop_service import (
    AiTurnAgent,
    AiTableRole,
    AiTurnLifecycleTrace,
    AiTurnMode,
    AiTurnStepResult,
    JsonObject,
    SupervisedAiTurnLoopService,
)
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import (
    DraftAction,
    ReviewDecisionType,
    ReviewDraftRequest,
    ReviewStatus,
)


class AiTableTurnLoopMode(StrEnum):
    ENQUEUE_REVIEW_ONLY = "enqueue_review_only"
    ENQUEUE_AND_APPROVE_FOR_TEST = "enqueue_and_approve_for_test"


class AiTableTurnLoopOperation(StrEnum):
    START = "start"
    RESUME = "resume"


class AiTableTurnResumePhase(StrEnum):
    PLAYER_AFTER_KEEPER_REVIEW = "player_after_keeper_review"


class AiTableTurnStopReason(StrEnum):
    NONE = "none"
    PENDING_HUMAN_REVIEW = "pending_human_review"
    MODE_REQUIRES_HUMAN_REVIEW = "mode_requires_human_review"
    STALE_CONTEXT = "stale_context"
    PROVIDER_ERROR = "provider_error"
    ADAPTER_ERROR = "adapter_error"
    VALIDATION_REJECTED = "validation_rejected"
    INVALID_REQUEST = "invalid_request"
    MISSING_ACTOR = "missing_actor"
    PENDING_REVIEW_QUEUE_NOT_EMPTY = "pending_review_queue_not_empty"
    PRIOR_REVIEW_REJECTED = "prior_review_rejected"
    RESUME_PRECONDITION_FAILED = "resume_precondition_failed"
    UNSUPPORTED_RESUME_PHASE = "unsupported_resume_phase"
    SAFETY_PHASE_LIMIT_REACHED = "safety_phase_limit_reached"
    PHASE_FAILED = "phase_failed"


class AiTableTurnLoopPhase(StrEnum):
    KEEPER_CONTEXT_BUILT = "keeper_context_built"
    KEEPER_PROPOSAL = "keeper_proposal"
    KEEPER_ENQUEUED = "keeper_enqueued"
    KEEPER_APPROVED = "keeper_approved"
    PROJECTION_REBUILT_AFTER_KEEPER = "projection_rebuilt_after_keeper"
    PLAYER_CONTEXT_BUILT = "player_context_built"
    PLAYER_PROPOSAL = "player_proposal"
    PLAYER_ENQUEUED = "player_enqueued"
    PLAYER_APPROVED = "player_approved"
    PROJECTION_REBUILT_AFTER_PLAYER = "projection_rebuilt_after_player"
    PENDING_HUMAN_REVIEW = "pending_human_review"
    REJECTED_STALE_CONTEXT = "rejected_stale_context"
    REJECTED_PROVIDER_ERROR = "rejected_provider_error"
    REJECTED_VALIDATION = "rejected_validation"
    REVIEW_APPROVE_FAILED = "review_approve_failed"
    PENDING_REVIEW_QUEUE_NOT_EMPTY = "pending_review_queue_not_empty"
    RESUME_VALIDATED = "resume_validated"
    PRIOR_REVIEW_REJECTED = "prior_review_rejected"
    RESUME_PRECONDITION_FAILED = "resume_precondition_failed"
    UNSUPPORTED_RESUME_PHASE = "unsupported_resume_phase"
    SAFETY_PHASE_LIMIT_REACHED = "safety_phase_limit_reached"


@dataclass(frozen=True)
class AiTableTurnLoopRequest:
    session_id: str
    player_actor_id: str
    mode: AiTableTurnLoopMode = AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY
    expected_state_version: int | None = None
    keeper_agent: AiTurnAgent | None = None
    player_agent: AiTurnAgent | None = None
    reviewer_id: str = SessionService.DEFAULT_KEEPER_ID
    allow_existing_pending_review: bool = False


@dataclass(frozen=True)
class AiTableTurnResumeRequest:
    session_id: str
    player_actor_id: str
    resume_phase: AiTableTurnResumePhase = (
        AiTableTurnResumePhase.PLAYER_AFTER_KEEPER_REVIEW
    )
    mode: AiTableTurnLoopMode = AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY
    expected_state_version: int | None = None
    keeper_draft_id: str | None = None
    completed_review_item_id: str | None = None
    player_agent: AiTurnAgent | None = None
    allow_existing_pending_review: bool = False


@dataclass(frozen=True)
class AiTableTurnContinuationPolicy:
    can_continue: bool
    stop_reason: AiTableTurnStopReason
    requires_human_approval: bool
    pending_review_count: int
    blocking_draft_ids: list[str]
    safe_message: str

    def to_payload(self) -> JsonObject:
        return {
            "can_continue": self.can_continue,
            "stop_reason": self.stop_reason.value,
            "requires_human_approval": self.requires_human_approval,
            "pending_review_count": self.pending_review_count,
            "blocking_draft_ids": list(self.blocking_draft_ids),
            "safe_message": self.safe_message,
        }


@dataclass(frozen=True)
class AiTableTurnLoopTrace:
    session_id: str
    mode: AiTableTurnLoopMode
    phases: list[str]
    keeper_step_trace: AiTurnLifecycleTrace | None
    player_step_trace: AiTurnLifecycleTrace | None
    state_version_before: int
    state_version_after: int
    draft_ids: list[str]
    review_item_ids: list[str]
    approved_review_ids: list[str]
    canonical_state_mutated_by_ai: bool
    authoritative_execution_invoked_by_ai: bool
    human_approval_required: bool
    can_continue: bool
    stop_reason: AiTableTurnStopReason
    pending_review_count: int
    blocking_draft_ids: list[str]
    safe_message: str
    result_status: str
    errors: list[JsonObject]
    operation: AiTableTurnLoopOperation = AiTableTurnLoopOperation.START
    resumed_from: str | None = None
    resume_validated: str | None = None
    resume_stop_reason: str | None = None

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "mode": self.mode.value,
            "operation": self.operation.value,
            "resumed_from": self.resumed_from,
            "resume_validated": self.resume_validated,
            "resume_stop_reason": self.resume_stop_reason,
            "phases": list(self.phases),
            "keeper_step_trace": (
                self.keeper_step_trace.to_payload()
                if self.keeper_step_trace is not None
                else None
            ),
            "player_step_trace": (
                self.player_step_trace.to_payload()
                if self.player_step_trace is not None
                else None
            ),
            "state_version_before": self.state_version_before,
            "state_version_after": self.state_version_after,
            "draft_ids": list(self.draft_ids),
            "review_item_ids": list(self.review_item_ids),
            "approved_review_ids": list(self.approved_review_ids),
            "canonical_state_mutated_by_ai": self.canonical_state_mutated_by_ai,
            "authoritative_execution_invoked_by_ai": (
                self.authoritative_execution_invoked_by_ai
            ),
            "human_approval_required": self.human_approval_required,
            "can_continue": self.can_continue,
            "stop_reason": self.stop_reason.value,
            "pending_review_count": self.pending_review_count,
            "blocking_draft_ids": list(self.blocking_draft_ids),
            "safe_message": self.safe_message,
            "result_status": self.result_status,
            "errors": [dict(error) for error in self.errors],
        }


@dataclass(frozen=True)
class AiTableTurnLoopResult:
    session_id: str
    state_version_before: int
    state_version_after: int
    phases: list[str]
    keeper_step: AiTurnStepResult | None
    player_step: AiTurnStepResult | None
    draft_ids: list[str]
    review_item_ids: list[str]
    approved_review_ids: list[str]
    canonical_state_mutated_by_ai: bool
    authoritative_execution_invoked_by_ai: bool
    human_approval_required: bool
    continuation_policy: AiTableTurnContinuationPolicy
    errors: list[JsonObject]
    trace: AiTableTurnLoopTrace
    operation: AiTableTurnLoopOperation = AiTableTurnLoopOperation.START
    resumed_from: str | None = None
    resume_validated: str | None = None
    resume_stop_reason: str | None = None

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "operation": self.operation.value,
            "resumed_from": self.resumed_from,
            "resume_validated": self.resume_validated,
            "resume_stop_reason": self.resume_stop_reason,
            "state_version_before": self.state_version_before,
            "state_version_after": self.state_version_after,
            "phases": list(self.phases),
            "keeper_step": _step_summary_payload(self.keeper_step),
            "player_step": _step_summary_payload(self.player_step),
            "draft_ids": list(self.draft_ids),
            "review_item_ids": list(self.review_item_ids),
            "approved_review_ids": list(self.approved_review_ids),
            "canonical_state_mutated_by_ai": self.canonical_state_mutated_by_ai,
            "authoritative_execution_invoked_by_ai": (
                self.authoritative_execution_invoked_by_ai
            ),
            "human_approval_required": self.human_approval_required,
            "can_continue": self.continuation_policy.can_continue,
            "stop_reason": self.continuation_policy.stop_reason.value,
            "pending_review_count": self.continuation_policy.pending_review_count,
            "blocking_draft_ids": list(self.continuation_policy.blocking_draft_ids),
            "safe_message": self.continuation_policy.safe_message,
            "continuation_policy": self.continuation_policy.to_payload(),
            "errors": [dict(error) for error in self.errors],
            "trace": self.trace.to_payload(),
        }


def _step_summary_payload(step: AiTurnStepResult | None) -> JsonObject | None:
    if step is None:
        return None
    return {
        "context_metadata": dict(step.context_metadata),
        "draft_action_id": step.draft_action_id,
        "state_version_before": step.state_version_before,
        "state_version_after": step.state_version_after,
        "canonical_state_mutated": step.canonical_state_mutated,
        "projection_rebuilt": step.projection_rebuilt,
        "validation": step.validation.to_payload(),
        "trace": step.trace.to_payload(),
        "provider_error": (
            step.provider_error.to_payload() if step.provider_error is not None else None
        ),
    }


class SupervisedAiTableTurnLoopService:
    _MAX_PHASES = 10

    def __init__(
        self,
        session_service: SessionService,
        *,
        supervised_step_service: SupervisedAiTurnLoopService | None = None,
    ) -> None:
        self._session_service = session_service
        self._supervised_step_service = (
            supervised_step_service or SupervisedAiTurnLoopService(session_service)
        )

    def run_one_table_turn(
        self,
        request: AiTableTurnLoopRequest,
    ) -> AiTableTurnLoopResult:
        state_version_before = self._current_state_version(request.session_id)
        phases: list[str] = []
        errors: list[JsonObject] = []
        draft_ids: list[str] = []
        review_item_ids: list[str] = []
        approved_review_ids: list[str] = []
        keeper_step: AiTurnStepResult | None = None
        player_step: AiTurnStepResult | None = None

        if (
            request.expected_state_version is not None
            and request.expected_state_version != state_version_before
        ):
            phases.append(AiTableTurnLoopPhase.REJECTED_STALE_CONTEXT.value)
            errors.append(
                {
                    "phase": "table_turn_start",
                    "code": "ai_stale_context",
                    "message": "expected_state_version does not match current session version",
                    "expected_state_version": request.expected_state_version,
                    "current_state_version": state_version_before,
                }
            )
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=approved_review_ids,
                errors=errors,
                result_status=AiTableTurnLoopPhase.REJECTED_STALE_CONTEXT.value,
                stop_reason=AiTableTurnStopReason.STALE_CONTEXT,
            )

        pending_before = self._pending_review_snapshot(request.session_id)
        if pending_before.pending_review_count and not request.allow_existing_pending_review:
            phases.append(AiTableTurnLoopPhase.PENDING_REVIEW_QUEUE_NOT_EMPTY.value)
            errors.append(
                {
                    "phase": "table_turn_preflight",
                    "code": AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY.value,
                    "message": "existing pending review items must be resolved before starting a table loop",
                    "pending_review_count": pending_before.pending_review_count,
                    "blocking_draft_ids": list(pending_before.blocking_draft_ids),
                }
            )
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=approved_review_ids,
                errors=errors,
                result_status=AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY.value,
                stop_reason=AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY,
            )

        phases.append(AiTableTurnLoopPhase.KEEPER_CONTEXT_BUILT.value)
        if self._safety_phase_limit_reached(phases):
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=self._with_safety_limit_phase(phases),
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=approved_review_ids,
                errors=errors,
                result_status=AiTableTurnStopReason.SAFETY_PHASE_LIMIT_REACHED.value,
                stop_reason=AiTableTurnStopReason.SAFETY_PHASE_LIMIT_REACHED,
            )
        keeper_step = self._supervised_step_service.run_one_step(
            request.session_id,
            role=AiTableRole.KEEPER,
            agent=request.keeper_agent,
            mode=AiTurnMode.ENQUEUE_REVIEW,
            expected_state_version=state_version_before,
        )
        phases.append(AiTableTurnLoopPhase.KEEPER_PROPOSAL.value)
        if not self._step_is_enqueued(keeper_step):
            phase = self._rejection_phase(keeper_step)
            phases.append(phase)
            errors.extend(self._step_errors("keeper", keeper_step))
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=keeper_step,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=approved_review_ids,
                errors=errors,
                result_status=keeper_step.trace.result_status,
                stop_reason=self._stop_reason_for_step(keeper_step),
            )
        self._record_step_ids(keeper_step, draft_ids, review_item_ids)
        phases.append(AiTableTurnLoopPhase.KEEPER_ENQUEUED.value)

        if request.mode == AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY:
            phases.append(AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value)
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=keeper_step,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=approved_review_ids,
                errors=errors,
                result_status=AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value,
                stop_reason=AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW,
            )

        if request.mode == AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST:
            approved_review_id = self._approve_draft_for_test(
                session_id=request.session_id,
                draft_id=keeper_step.draft_action_id,
                reviewer_id=request.reviewer_id,
            )
            approved_review_ids.append(approved_review_id)
            phases.append(AiTableTurnLoopPhase.KEEPER_APPROVED.value)

        phases.append(AiTableTurnLoopPhase.PROJECTION_REBUILT_AFTER_KEEPER.value)
        player_expected_version = self._current_state_version(request.session_id)
        phases.append(AiTableTurnLoopPhase.PLAYER_CONTEXT_BUILT.value)
        player_step = self._supervised_step_service.run_one_step(
            request.session_id,
            role=AiTableRole.PLAYER,
            actor_id=request.player_actor_id,
            agent=request.player_agent,
            mode=AiTurnMode.ENQUEUE_REVIEW,
            expected_state_version=player_expected_version,
        )
        phases.append(AiTableTurnLoopPhase.PLAYER_PROPOSAL.value)
        if not self._step_is_enqueued(player_step):
            phase = self._rejection_phase(player_step)
            phases.append(phase)
            errors.extend(self._step_errors("player", player_step))
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=keeper_step,
                player_step=player_step,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=approved_review_ids,
                errors=errors,
                result_status=player_step.trace.result_status,
                stop_reason=self._stop_reason_for_step(player_step),
            )
        self._record_step_ids(player_step, draft_ids, review_item_ids)
        phases.append(AiTableTurnLoopPhase.PLAYER_ENQUEUED.value)

        if request.mode == AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST:
            approved_review_id = self._approve_draft_for_test(
                session_id=request.session_id,
                draft_id=player_step.draft_action_id,
                reviewer_id=request.reviewer_id,
            )
            approved_review_ids.append(approved_review_id)
            phases.append(AiTableTurnLoopPhase.PLAYER_APPROVED.value)

        phases.append(AiTableTurnLoopPhase.PROJECTION_REBUILT_AFTER_PLAYER.value)
        result_status = (
            "completed_test_approve"
            if request.mode == AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST
            else AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value
        )
        if request.mode == AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY:
            phases.append(AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value)
        return self._build_result(
            request=request,
            state_version_before=state_version_before,
            phases=phases,
            keeper_step=keeper_step,
            player_step=player_step,
            draft_ids=draft_ids,
            review_item_ids=review_item_ids,
            approved_review_ids=approved_review_ids,
            errors=errors,
            result_status=result_status,
            stop_reason=AiTableTurnStopReason.NONE,
        )

    def resume_table_turn(
        self,
        request: AiTableTurnResumeRequest,
    ) -> AiTableTurnLoopResult:
        state_version_before = self._current_state_version(request.session_id)
        phases: list[str] = []
        errors: list[JsonObject] = []
        draft_ids: list[str] = []
        review_item_ids: list[str] = []
        player_step: AiTurnStepResult | None = None
        resume_validated: str | None = None

        if request.resume_phase != AiTableTurnResumePhase.PLAYER_AFTER_KEEPER_REVIEW:
            phases.append(AiTableTurnLoopPhase.UNSUPPORTED_RESUME_PHASE.value)
            errors.append(
                {
                    "phase": "table_turn_resume",
                    "code": AiTableTurnStopReason.UNSUPPORTED_RESUME_PHASE.value,
                    "message": "resume_phase is not supported by the supervised table loop",
                    "resume_phase": str(request.resume_phase),
                }
            )
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=[],
                errors=errors,
                result_status=AiTableTurnStopReason.UNSUPPORTED_RESUME_PHASE.value,
                stop_reason=AiTableTurnStopReason.UNSUPPORTED_RESUME_PHASE,
                operation=AiTableTurnLoopOperation.RESUME,
                resumed_from=request.resume_phase.value,
                resume_validated=None,
                resume_stop_reason=AiTableTurnStopReason.UNSUPPORTED_RESUME_PHASE,
            )

        if request.mode != AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY:
            phases.append(AiTableTurnLoopPhase.RESUME_PRECONDITION_FAILED.value)
            errors.append(
                {
                    "phase": "table_turn_resume",
                    "code": AiTableTurnStopReason.INVALID_REQUEST.value,
                    "message": "resume currently supports enqueue_review_only only",
                    "mode": request.mode.value,
                }
            )
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=[],
                errors=errors,
                result_status=AiTableTurnStopReason.INVALID_REQUEST.value,
                stop_reason=AiTableTurnStopReason.INVALID_REQUEST,
                operation=AiTableTurnLoopOperation.RESUME,
                resumed_from=request.resume_phase.value,
                resume_validated=None,
                resume_stop_reason=AiTableTurnStopReason.INVALID_REQUEST,
            )

        if (
            request.expected_state_version is not None
            and request.expected_state_version != state_version_before
        ):
            phases.append(AiTableTurnLoopPhase.REJECTED_STALE_CONTEXT.value)
            errors.append(
                {
                    "phase": "table_turn_resume",
                    "code": "ai_stale_context",
                    "message": "expected_state_version does not match current session version",
                    "expected_state_version": request.expected_state_version,
                    "current_state_version": state_version_before,
                }
            )
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=[],
                errors=errors,
                result_status=AiTableTurnLoopPhase.REJECTED_STALE_CONTEXT.value,
                stop_reason=AiTableTurnStopReason.STALE_CONTEXT,
                operation=AiTableTurnLoopOperation.RESUME,
                resumed_from=request.resume_phase.value,
                resume_validated=None,
                resume_stop_reason=AiTableTurnStopReason.STALE_CONTEXT,
            )

        resume_validated, resume_stop_reason = self._validate_player_resume(
            request=request,
            errors=errors,
        )
        if resume_stop_reason != AiTableTurnStopReason.NONE:
            phases.append(self._resume_blocked_phase(resume_stop_reason))
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=None,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=[],
                errors=errors,
                result_status=resume_stop_reason.value,
                stop_reason=resume_stop_reason,
                operation=AiTableTurnLoopOperation.RESUME,
                resumed_from=request.resume_phase.value,
                resume_validated=resume_validated,
                resume_stop_reason=resume_stop_reason,
            )

        phases.append(AiTableTurnLoopPhase.RESUME_VALIDATED.value)
        phases.append(AiTableTurnLoopPhase.PROJECTION_REBUILT_AFTER_KEEPER.value)
        player_expected_version = self._current_state_version(request.session_id)
        phases.append(AiTableTurnLoopPhase.PLAYER_CONTEXT_BUILT.value)
        player_step = self._supervised_step_service.run_one_step(
            request.session_id,
            role=AiTableRole.PLAYER,
            actor_id=request.player_actor_id,
            agent=request.player_agent,
            mode=AiTurnMode.ENQUEUE_REVIEW,
            expected_state_version=player_expected_version,
        )
        phases.append(AiTableTurnLoopPhase.PLAYER_PROPOSAL.value)
        if not self._step_is_enqueued(player_step):
            phase = self._rejection_phase(player_step)
            phases.append(phase)
            errors.extend(self._step_errors("player", player_step))
            stop_reason = self._stop_reason_for_step(player_step)
            return self._build_result(
                request=request,
                state_version_before=state_version_before,
                phases=phases,
                keeper_step=None,
                player_step=player_step,
                draft_ids=draft_ids,
                review_item_ids=review_item_ids,
                approved_review_ids=[],
                errors=errors,
                result_status=player_step.trace.result_status,
                stop_reason=stop_reason,
                operation=AiTableTurnLoopOperation.RESUME,
                resumed_from=request.resume_phase.value,
                resume_validated=resume_validated,
                resume_stop_reason=stop_reason,
            )

        self._record_step_ids(player_step, draft_ids, review_item_ids)
        phases.append(AiTableTurnLoopPhase.PLAYER_ENQUEUED.value)
        phases.append(AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value)
        return self._build_result(
            request=request,
            state_version_before=state_version_before,
            phases=phases,
            keeper_step=None,
            player_step=player_step,
            draft_ids=draft_ids,
            review_item_ids=review_item_ids,
            approved_review_ids=[],
            errors=errors,
            result_status=AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value,
            stop_reason=AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW,
            operation=AiTableTurnLoopOperation.RESUME,
            resumed_from=request.resume_phase.value,
            resume_validated=resume_validated,
            resume_stop_reason=AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW,
        )

    def _approve_draft_for_test(
        self,
        *,
        session_id: str,
        draft_id: str | None,
        reviewer_id: str,
    ) -> str:
        if draft_id is None:
            raise ValueError("draft_id is required for table loop test approval")
        response = self._session_service.review_draft_action(
            session_id,
            draft_id,
            ReviewDraftRequest(
                reviewer_id=reviewer_id,
                decision=ReviewDecisionType.APPROVE,
            ),
        )
        if response.reviewed_action is None:
            raise ValueError("review approve did not produce a reviewed action")
        return response.reviewed_action.review_id

    def _build_result(
        self,
        *,
        request: AiTableTurnLoopRequest | AiTableTurnResumeRequest,
        state_version_before: int,
        phases: list[str],
        keeper_step: AiTurnStepResult | None,
        player_step: AiTurnStepResult | None,
        draft_ids: list[str],
        review_item_ids: list[str],
        approved_review_ids: list[str],
        errors: list[JsonObject],
        result_status: str,
        stop_reason: AiTableTurnStopReason,
        operation: AiTableTurnLoopOperation = AiTableTurnLoopOperation.START,
        resumed_from: str | None = None,
        resume_validated: str | None = None,
        resume_stop_reason: AiTableTurnStopReason | None = None,
    ) -> AiTableTurnLoopResult:
        state_version_after = self._current_state_version(request.session_id)
        continuation_policy = self._build_continuation_policy(
            request=request,
            stop_reason=stop_reason,
            session_id=request.session_id,
        )
        human_approval_required = continuation_policy.requires_human_approval
        trace = AiTableTurnLoopTrace(
            session_id=request.session_id,
            mode=request.mode,
            phases=list(phases),
            keeper_step_trace=keeper_step.trace if keeper_step is not None else None,
            player_step_trace=player_step.trace if player_step is not None else None,
            state_version_before=state_version_before,
            state_version_after=state_version_after,
            draft_ids=list(draft_ids),
            review_item_ids=list(review_item_ids),
            approved_review_ids=list(approved_review_ids),
            canonical_state_mutated_by_ai=False,
            authoritative_execution_invoked_by_ai=False,
            human_approval_required=human_approval_required,
            can_continue=continuation_policy.can_continue,
            stop_reason=continuation_policy.stop_reason,
            pending_review_count=continuation_policy.pending_review_count,
            blocking_draft_ids=list(continuation_policy.blocking_draft_ids),
            safe_message=continuation_policy.safe_message,
            result_status=result_status,
            errors=[dict(error) for error in errors],
            operation=operation,
            resumed_from=resumed_from,
            resume_validated=resume_validated,
            resume_stop_reason=(
                resume_stop_reason.value if resume_stop_reason is not None else None
            ),
        )
        return AiTableTurnLoopResult(
            session_id=request.session_id,
            state_version_before=state_version_before,
            state_version_after=state_version_after,
            phases=list(phases),
            keeper_step=keeper_step,
            player_step=player_step,
            draft_ids=list(draft_ids),
            review_item_ids=list(review_item_ids),
            approved_review_ids=list(approved_review_ids),
            canonical_state_mutated_by_ai=False,
            authoritative_execution_invoked_by_ai=False,
            human_approval_required=human_approval_required,
            continuation_policy=continuation_policy,
            errors=[dict(error) for error in errors],
            trace=trace,
            operation=operation,
            resumed_from=resumed_from,
            resume_validated=resume_validated,
            resume_stop_reason=(
                resume_stop_reason.value if resume_stop_reason is not None else None
            ),
        )

    def _current_state_version(self, session_id: str) -> int:
        session = self._session_service.repository.get(session_id)
        if session is None:
            raise LookupError(f"Session {session_id} not found")
        return session.state_version

    def _pending_review_snapshot(self, session_id: str) -> AiTableTurnContinuationPolicy:
        session = self._session_service.repository.get(session_id)
        if session is None:
            raise LookupError(f"Session {session_id} not found")
        blocking_draft_ids = sorted(
            draft.draft_id
            for draft in session.draft_actions
            if draft.review_status == ReviewStatus.PENDING
        )
        return AiTableTurnContinuationPolicy(
            can_continue=not blocking_draft_ids,
            stop_reason=(
                AiTableTurnStopReason.NONE
                if not blocking_draft_ids
                else AiTableTurnStopReason.PENDING_HUMAN_REVIEW
            ),
            requires_human_approval=bool(blocking_draft_ids),
            pending_review_count=len(blocking_draft_ids),
            blocking_draft_ids=blocking_draft_ids,
            safe_message=(
                "No pending human review is blocking the table loop."
                if not blocking_draft_ids
                else "Human review is required before the table loop may continue."
            ),
        )

    def _build_continuation_policy(
        self,
        *,
        request: AiTableTurnLoopRequest | AiTableTurnResumeRequest,
        stop_reason: AiTableTurnStopReason,
        session_id: str,
    ) -> AiTableTurnContinuationPolicy:
        pending_snapshot = self._pending_review_snapshot(session_id)
        requires_human_approval = (
            pending_snapshot.pending_review_count > 0
            or stop_reason
            in {
                AiTableTurnStopReason.PENDING_HUMAN_REVIEW,
                AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW,
                AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY,
            }
        )
        can_continue = (
            stop_reason == AiTableTurnStopReason.NONE
            and pending_snapshot.pending_review_count == 0
        )
        if stop_reason == AiTableTurnStopReason.NONE and pending_snapshot.pending_review_count:
            stop_reason = AiTableTurnStopReason.PENDING_HUMAN_REVIEW
            can_continue = False
        return AiTableTurnContinuationPolicy(
            can_continue=can_continue,
            stop_reason=stop_reason,
            requires_human_approval=requires_human_approval,
            pending_review_count=pending_snapshot.pending_review_count,
            blocking_draft_ids=list(pending_snapshot.blocking_draft_ids),
            safe_message=self._safe_message_for_stop_reason(
                stop_reason,
                request=request,
            ),
        )

    @staticmethod
    def _step_is_enqueued(step: AiTurnStepResult) -> bool:
        return (
            step.validation.is_valid
            and step.draft_action_id is not None
            and step.trace.result_status == "enqueued_review"
            and step.canonical_state_mutated is False
        )

    @staticmethod
    def _record_step_ids(
        step: AiTurnStepResult,
        draft_ids: list[str],
        review_item_ids: list[str],
    ) -> None:
        if step.draft_action_id is not None:
            draft_ids.append(step.draft_action_id)
        if step.trace.review_item_id is not None:
            review_item_ids.append(step.trace.review_item_id)

    @staticmethod
    def _rejection_phase(step: AiTurnStepResult) -> str:
        if step.trace.result_status == "rejected_provider_error":
            return AiTableTurnLoopPhase.REJECTED_PROVIDER_ERROR.value
        if step.trace.result_status == "rejected_stale_context":
            return AiTableTurnLoopPhase.REJECTED_STALE_CONTEXT.value
        return AiTableTurnLoopPhase.REJECTED_VALIDATION.value

    @staticmethod
    def _stop_reason_for_step(step: AiTurnStepResult) -> AiTableTurnStopReason:
        if step.trace.result_status == "rejected_provider_error":
            return AiTableTurnStopReason.PROVIDER_ERROR
        if step.trace.result_status == "rejected_stale_context":
            return AiTableTurnStopReason.STALE_CONTEXT
        if step.validation.policy_decision == "reject_model_output":
            return AiTableTurnStopReason.ADAPTER_ERROR
        if not step.validation.is_valid:
            return AiTableTurnStopReason.VALIDATION_REJECTED
        return AiTableTurnStopReason.PHASE_FAILED

    def _safety_phase_limit_reached(self, phases: list[str]) -> bool:
        return len(phases) >= self._MAX_PHASES

    @staticmethod
    def _with_safety_limit_phase(phases: list[str]) -> list[str]:
        if phases and phases[-1] == AiTableTurnLoopPhase.SAFETY_PHASE_LIMIT_REACHED.value:
            return list(phases)
        return [*phases, AiTableTurnLoopPhase.SAFETY_PHASE_LIMIT_REACHED.value]

    def _validate_player_resume(
        self,
        *,
        request: AiTableTurnResumeRequest,
        errors: list[JsonObject],
    ) -> tuple[str | None, AiTableTurnStopReason]:
        session = self._session_service.repository.get(request.session_id)
        if session is None:
            raise LookupError(f"Session {request.session_id} not found")

        if request.completed_review_item_id is not None and not any(
            reviewed.review_id == request.completed_review_item_id
            or reviewed.draft_id == request.completed_review_item_id
            for reviewed in session.reviewed_actions
        ):
            errors.append(
                {
                    "phase": "table_turn_resume",
                    "code": AiTableTurnStopReason.RESUME_PRECONDITION_FAILED.value,
                    "message": "completed_review_item_id was not found in reviewed actions",
                    "completed_review_item_id": request.completed_review_item_id,
                }
            )
            return None, AiTableTurnStopReason.RESUME_PRECONDITION_FAILED

        if request.keeper_draft_id is not None:
            draft = self._find_draft_action(session.draft_actions, request.keeper_draft_id)
            if draft is None:
                errors.append(
                    {
                        "phase": "table_turn_resume",
                        "code": AiTableTurnStopReason.RESUME_PRECONDITION_FAILED.value,
                        "message": "keeper_draft_id was not found",
                        "keeper_draft_id": request.keeper_draft_id,
                    }
                )
                return None, AiTableTurnStopReason.RESUME_PRECONDITION_FAILED
            if draft.review_status == ReviewStatus.PENDING:
                errors.append(
                    {
                        "phase": "table_turn_resume",
                        "code": AiTableTurnStopReason.PENDING_HUMAN_REVIEW.value,
                        "message": "keeper draft is still pending human review",
                        "keeper_draft_id": request.keeper_draft_id,
                    }
                )
                return "keeper_draft_pending", AiTableTurnStopReason.PENDING_HUMAN_REVIEW
            if draft.review_status == ReviewStatus.REJECTED:
                errors.append(
                    {
                        "phase": "table_turn_resume",
                        "code": AiTableTurnStopReason.PRIOR_REVIEW_REJECTED.value,
                        "message": "keeper draft was rejected; player phase must not resume from it",
                        "keeper_draft_id": request.keeper_draft_id,
                    }
                )
                return "keeper_draft_rejected", AiTableTurnStopReason.PRIOR_REVIEW_REJECTED
            if draft.review_status not in {ReviewStatus.APPROVED, ReviewStatus.EDITED}:
                errors.append(
                    {
                        "phase": "table_turn_resume",
                        "code": AiTableTurnStopReason.RESUME_PRECONDITION_FAILED.value,
                        "message": "keeper draft status cannot resume the player phase",
                        "keeper_draft_id": request.keeper_draft_id,
                        "review_status": draft.review_status.value,
                    }
                )
                return None, AiTableTurnStopReason.RESUME_PRECONDITION_FAILED
            resume_validated = "keeper_review_completed"
        else:
            resume_validated = "fresh_state_no_pending_review"

        pending_snapshot = self._pending_review_snapshot(request.session_id)
        if (
            pending_snapshot.pending_review_count
            and not request.allow_existing_pending_review
        ):
            errors.append(
                {
                    "phase": "table_turn_resume",
                    "code": AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY.value,
                    "message": "pending review items must be resolved before resuming the table loop",
                    "pending_review_count": pending_snapshot.pending_review_count,
                    "blocking_draft_ids": list(pending_snapshot.blocking_draft_ids),
                }
            )
            return resume_validated, AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY

        return resume_validated, AiTableTurnStopReason.NONE

    @staticmethod
    def _find_draft_action(
        drafts: list[DraftAction],
        draft_id: str,
    ) -> DraftAction | None:
        return next((draft for draft in drafts if draft.draft_id == draft_id), None)

    @staticmethod
    def _resume_blocked_phase(stop_reason: AiTableTurnStopReason) -> str:
        phase_by_reason = {
            AiTableTurnStopReason.PENDING_HUMAN_REVIEW: (
                AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value
            ),
            AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY: (
                AiTableTurnLoopPhase.PENDING_REVIEW_QUEUE_NOT_EMPTY.value
            ),
            AiTableTurnStopReason.PRIOR_REVIEW_REJECTED: (
                AiTableTurnLoopPhase.PRIOR_REVIEW_REJECTED.value
            ),
            AiTableTurnStopReason.RESUME_PRECONDITION_FAILED: (
                AiTableTurnLoopPhase.RESUME_PRECONDITION_FAILED.value
            ),
            AiTableTurnStopReason.UNSUPPORTED_RESUME_PHASE: (
                AiTableTurnLoopPhase.UNSUPPORTED_RESUME_PHASE.value
            ),
        }
        return phase_by_reason.get(stop_reason, AiTableTurnLoopPhase.REVIEW_APPROVE_FAILED.value)

    @staticmethod
    def _safe_message_for_stop_reason(
        stop_reason: AiTableTurnStopReason,
        *,
        request: AiTableTurnLoopRequest | AiTableTurnResumeRequest,
    ) -> str:
        messages = {
            AiTableTurnStopReason.NONE: "Single table turn completed without a continuation blocker.",
            AiTableTurnStopReason.PENDING_HUMAN_REVIEW: "Human review is required before the table loop may continue.",
            AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW: (
                f"{request.mode.value} stops after creating a human-review draft."
            ),
            AiTableTurnStopReason.STALE_CONTEXT: "Session state changed before the table loop could continue.",
            AiTableTurnStopReason.PROVIDER_ERROR: "Provider-shaped agent failed with a sanitized provider error.",
            AiTableTurnStopReason.ADAPTER_ERROR: "Model output adapter rejected the proposal.",
            AiTableTurnStopReason.VALIDATION_REJECTED: "AI proposal failed deterministic validation.",
            AiTableTurnStopReason.INVALID_REQUEST: "Table turn request is invalid.",
            AiTableTurnStopReason.MISSING_ACTOR: "Player actor id is required for the table loop.",
            AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY: (
                "Existing pending review items must be resolved before starting a new table loop."
            ),
            AiTableTurnStopReason.PRIOR_REVIEW_REJECTED: (
                "Prior human review rejected the keeper draft; resume must stop."
            ),
            AiTableTurnStopReason.RESUME_PRECONDITION_FAILED: (
                "Resume preconditions did not match the current reviewed state."
            ),
            AiTableTurnStopReason.UNSUPPORTED_RESUME_PHASE: (
                "Requested resume phase is not supported by the supervised table loop."
            ),
            AiTableTurnStopReason.SAFETY_PHASE_LIMIT_REACHED: (
                "Table turn stopped at the fixed phase safety limit."
            ),
            AiTableTurnStopReason.PHASE_FAILED: "Table turn phase failed before completion.",
        }
        return messages[stop_reason]

    @staticmethod
    def _step_errors(phase: str, step: AiTurnStepResult) -> list[JsonObject]:
        if step.provider_error is not None:
            payload = step.provider_error.to_payload()
            payload["phase"] = phase
            return [payload]
        return [
            {
                "phase": phase,
                "code": error.code,
                "message": error.message,
                "field": error.field,
            }
            for error in step.validation.errors
        ]
