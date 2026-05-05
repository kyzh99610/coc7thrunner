from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from coc_runner.application.ai_local_provider import (
    LocalAiProviderSettings,
    LocalHttpClient,
    LocalHttpProviderTransport,
    LocalHttpTurnRequest,
    LocalHttpTurnResponse,
    LocalProviderConfigurationError,
    LocalProviderTurnAdapter,
    LocalhostHttpClient,
    build_local_http_turn_request,
    create_manual_local_provider_agent,
    describe_local_provider_status,
    validate_local_provider_base_url,
)
from coc_runner.application.ai_turn_agents import (
    AiAgentDescriptor,
    AiAgentProviderKind,
    AiAgentRegistry,
    AiModelOutputAdapter,
    AiTurnAgent,
    DeterministicFakeKeeperAgent,
    DeterministicFakePlayerAgent,
    DisabledAiProviderError,
    OpenAiLikeTurnAdapter,
    ProviderModelAgent,
    ScriptedAiModelAgent,
    ScriptedAiModelHarness,
)
from coc_runner.application.ai_provider_contracts import (
    AiModelTurnRequest,
    AiProviderRawResponse,
    AiProviderTransport,
    AiRawModelOutput,
    AiTableRole,
    JsonObject,
    stable_fingerprint,
    stable_json_dumps,
)
from coc_runner.application.ai_provider_errors import (
    AiModelOutputAdapterError,
    AiProviderFailure,
    provider_failure_from_adapter_error as _provider_failure_from_adapter_error,
)
from coc_runner.application.ai_provider_envelope import (
    AiProviderRequestEnvelope,
    AiProviderRequestEnvelopeBuilder,
)
from coc_runner.application.session_service import SessionService
from coc_runner.application.ai_turn_context import (
    AiTurnContext,
    AiTurnContextBuilder,
)
from coc_runner.application.ai_turn_validation import (
    AiProposalPolicyViolation,
    AiProposalValidationResult,
    AiProposalValidator,
    AiTurnProposal,
)
from coc_runner.domain.models import (
    KPDraftRequest,
    PlayerActionRequest,
    PlayerActionResponse,
    VisibilityScope,
)


class AiTurnMode(StrEnum):
    DRY_RUN = "dry_run"
    ENQUEUE_REVIEW = "enqueue_review"


@dataclass(frozen=True)
class AiTurnStepResult:
    context_metadata: JsonObject
    proposal: AiTurnProposal
    draft_action_id: str | None
    state_version_before: int
    state_version_after: int
    canonical_state_mutated: bool
    projection_rebuilt: bool
    validation: AiProposalValidationResult
    trace: "AiTurnLifecycleTrace"
    provider_error: AiProviderFailure | None = None

    def to_payload(self) -> JsonObject:
        return {
            "context_metadata": self.context_metadata,
            "proposal": self.proposal.to_payload(),
            "draft_action_id": self.draft_action_id,
            "state_version_before": self.state_version_before,
            "state_version_after": self.state_version_after,
            "canonical_state_mutated": self.canonical_state_mutated,
            "projection_rebuilt": self.projection_rebuilt,
            "validation": self.validation.to_payload(),
            "trace": self.trace.to_payload(),
            "provider_error": (
                self.provider_error.to_payload()
                if self.provider_error is not None
                else None
            ),
        }


@dataclass(frozen=True)
class AiTurnLifecycleTrace:
    session_id: str
    role: AiTableRole
    actor_id: str | None
    mode: AiTurnMode
    agent_source: str
    state_version_before: int
    context_fingerprint: str
    proposal_fingerprint: str | None
    validation_is_valid: bool
    validation_error_codes: list[str]
    draft_id: str | None
    review_item_id: str | None
    state_version_after: int
    canonical_state_mutated: bool
    requires_human_approval: bool
    authoritative_execution_invoked: bool
    result_status: str
    expected_state_version: int | None = None
    current_state_version: int | None = None
    stale_context: bool = False
    version_consistency: str = "unknown"
    rejection_reason: str | None = None
    provider_error: AiProviderFailure | None = None

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "role": self.role.value,
            "actor_id": self.actor_id,
            "mode": self.mode.value,
            "agent_source": self.agent_source,
            "state_version_before": self.state_version_before,
            "context_fingerprint": self.context_fingerprint,
            "proposal_fingerprint": self.proposal_fingerprint,
            "validation_is_valid": self.validation_is_valid,
            "validation_error_codes": list(self.validation_error_codes),
            "draft_id": self.draft_id,
            "review_item_id": self.review_item_id,
            "state_version_after": self.state_version_after,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_approval": self.requires_human_approval,
            "authoritative_execution_invoked": self.authoritative_execution_invoked,
            "result_status": self.result_status,
            "expected_state_version": self.expected_state_version,
            "current_state_version": self.current_state_version,
            "stale_context": self.stale_context,
            "version_consistency": self.version_consistency,
            "rejection_reason": self.rejection_reason,
            "provider_error": (
                self.provider_error.to_payload()
                if self.provider_error is not None
                else None
            ),
        }


class SupervisedAiTurnLoopService:
    def __init__(
        self,
        session_service: SessionService,
        *,
        context_builder: AiTurnContextBuilder | None = None,
        proposal_validator: AiProposalValidator | None = None,
    ) -> None:
        self._session_service = session_service
        self._context_builder = context_builder or AiTurnContextBuilder(session_service)
        self._proposal_validator = proposal_validator or AiProposalValidator()

    def run_one_step(
        self,
        session_id: str,
        *,
        role: AiTableRole,
        actor_id: str | None = None,
        agent: AiTurnAgent | None = None,
        mode: AiTurnMode = AiTurnMode.DRY_RUN,
        expected_state_version: int | None = None,
    ) -> AiTurnStepResult:
        current_state_version = self._current_state_version(session_id)
        if (
            expected_state_version is not None
            and expected_state_version != current_state_version
        ):
            return _stale_context_result(
                session_id=session_id,
                role=role,
                actor_id=actor_id,
                mode=mode,
                agent_source=_agent_source(agent or self._default_agent(role)),
                expected_state_version=expected_state_version,
                current_state_version=current_state_version,
                context=None,
                proposal_fingerprint=None,
            )
        context = self._context_builder.build_context(
            session_id,
            role=role,
            actor_id=actor_id,
        )
        selected_agent = agent or self._default_agent(role)
        agent_source = _agent_source(selected_agent)
        try:
            proposal = selected_agent.propose_next_action(context)
        except AiModelOutputAdapterError as exc:
            provider_error = _provider_failure_from_adapter_error(
                exc,
                is_provider_agent=isinstance(selected_agent, ProviderModelAgent),
                provider_name=agent_source,
            )
            validation = _adapter_error_validation(
                exc,
                provider_error=provider_error,
            )
            rebuilt_context = self._context_builder.build_context(
                session_id,
                role=role,
                actor_id=actor_id,
            )
            rejected_proposal = _rejected_proposal(
                role=context.role,
                actor_id=context.actor_id,
                validation=validation,
            )
            return AiTurnStepResult(
                context_metadata=_context_metadata(context),
                proposal=rejected_proposal,
                draft_action_id=None,
                state_version_before=context.state_version,
                state_version_after=rebuilt_context.state_version,
                canonical_state_mutated=False,
                projection_rebuilt=True,
                validation=validation,
                trace=_build_lifecycle_trace(
                    context=context,
                    mode=mode,
                    agent_source=agent_source,
                    proposal_fingerprint=None,
                    validation=validation,
                    draft_action_id=None,
                    state_version_after=rebuilt_context.state_version,
                    canonical_state_mutated=False,
                    result_status=(
                        "rejected_provider_error"
                        if provider_error is not None
                        else "rejected_adapter"
                    ),
                    provider_error=provider_error,
                ),
                provider_error=provider_error,
            )
        agent_source = _agent_source(selected_agent, proposal=proposal)
        validation = self._proposal_validator.validate(
            context=context,
            proposal=proposal,
            mode=mode,
        )
        if not validation.is_valid or validation.normalized_proposal is None:
            rebuilt_context = self._context_builder.build_context(
                session_id,
                role=role,
                actor_id=actor_id,
            )
            rejected_proposal = _rejected_proposal(
                role=context.role,
                actor_id=context.actor_id,
                validation=validation,
            )
            return AiTurnStepResult(
                context_metadata=_context_metadata(context),
                proposal=rejected_proposal,
                draft_action_id=None,
                state_version_before=context.state_version,
                state_version_after=rebuilt_context.state_version,
                canonical_state_mutated=False,
                projection_rebuilt=True,
                validation=validation,
                trace=_build_lifecycle_trace(
                    context=context,
                    mode=mode,
                    agent_source=agent_source,
                    proposal_fingerprint=proposal.fingerprint,
                    validation=validation,
                    draft_action_id=None,
                    state_version_after=rebuilt_context.state_version,
                    canonical_state_mutated=False,
                    result_status="rejected_validation",
                ),
            )
        proposal = validation.normalized_proposal
        current_state_version = self._current_state_version(session_id)
        if current_state_version != context.state_version:
            return _stale_context_result(
                session_id=session_id,
                role=role,
                actor_id=actor_id,
                mode=mode,
                agent_source=agent_source,
                expected_state_version=context.state_version,
                current_state_version=current_state_version,
                context=context,
                proposal_fingerprint=proposal.fingerprint,
            )
        response: PlayerActionResponse | None = None
        if mode == AiTurnMode.ENQUEUE_REVIEW:
            response = self._enqueue_for_review(
                session_id=session_id,
                proposal=proposal,
                context=context,
                validation=validation,
                agent_source=agent_source,
            )

        rebuilt_context = self._context_builder.build_context(
            session_id,
            role=role,
            actor_id=actor_id,
        )
        draft_action_id = (
            response.draft_action.draft_id
            if response is not None and response.draft_action is not None
            else None
        )
        canonical_state_mutated = (
            response is not None
            and (response.authoritative_action is not None or response.authoritative_event is not None)
        )
        return AiTurnStepResult(
            context_metadata=_context_metadata(context),
            proposal=proposal,
            draft_action_id=draft_action_id,
            state_version_before=context.state_version,
            state_version_after=rebuilt_context.state_version,
            canonical_state_mutated=canonical_state_mutated,
            projection_rebuilt=True,
            validation=validation,
            trace=_build_lifecycle_trace(
                context=context,
                mode=mode,
                agent_source=agent_source,
                proposal_fingerprint=proposal.fingerprint,
                validation=validation,
                draft_action_id=draft_action_id,
                state_version_after=rebuilt_context.state_version,
                canonical_state_mutated=canonical_state_mutated,
                result_status=(
                    "enqueued_review"
                    if mode == AiTurnMode.ENQUEUE_REVIEW
                    else "dry_run_valid"
                ),
            ),
        )

    @staticmethod
    def _default_agent(role: AiTableRole) -> AiTurnAgent:
        if role == AiTableRole.KEEPER:
            return DeterministicFakeKeeperAgent()
        return DeterministicFakePlayerAgent()

    def _current_state_version(self, session_id: str) -> int:
        session = self._session_service.repository.get(session_id)
        if session is None:
            raise LookupError(f"Session {session_id} not found")
        return session.state_version

    def _enqueue_for_review(
        self,
        *,
        session_id: str,
        proposal: AiTurnProposal,
        context: AiTurnContext,
        validation: AiProposalValidationResult,
        agent_source: str,
    ) -> PlayerActionResponse:
        enqueue_trace = _build_lifecycle_trace(
            context=context,
            mode=AiTurnMode.ENQUEUE_REVIEW,
            agent_source=agent_source,
            proposal_fingerprint=proposal.fingerprint,
            validation=validation,
            draft_action_id=None,
            state_version_after=context.state_version + 1,
            canonical_state_mutated=False,
            result_status="enqueued_review",
        )
        structured_action = {
            **proposal.structured_action_payload,
            "ai_turn_proposal_fingerprint": proposal.fingerprint,
            "ai_provenance": _ai_review_provenance(enqueue_trace),
        }
        if proposal.role == AiTableRole.KEEPER:
            return self._session_service.submit_kp_draft(
                session_id,
                KPDraftRequest(
                    draft_text=proposal.action_text,
                    structured_action=structured_action,
                    visibility_scope=VisibilityScope.KP_ONLY,
                    rationale_summary=proposal.rationale_summary,
                ),
            )
        if proposal.actor_id is None:
            raise ValueError("actor_id is required to enqueue player AI proposal")
        return self._session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=proposal.actor_id,
                action_text=proposal.action_text,
                structured_action=structured_action,
                visibility_scope=VisibilityScope.PUBLIC,
                rationale_summary=proposal.rationale_summary,
            ),
        )


def _context_metadata(context: AiTurnContext) -> JsonObject:
    return {
        "session_id": context.session_id,
        "state_version": context.state_version,
        "role": context.role.value,
        "actor_id": context.actor_id,
        "context_fingerprint": context.fingerprint,
        "operator_snapshot_available": context.keeper_operator_turn_snapshot is not None,
        "recent_visible_event_count": len(context.recent_visible_timeline),
        "pending_review_count": (
            context.pending_review_summary or {}
        ).get("pending_review_count", 0),
    }


def _stale_context_metadata(
    *,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
    current_state_version: int,
) -> JsonObject:
    return {
        "session_id": session_id,
        "state_version": current_state_version,
        "role": role.value,
        "actor_id": actor_id,
        "context_fingerprint": "stale_context_not_built",
        "operator_snapshot_available": False,
        "recent_visible_event_count": 0,
        "pending_review_count": 0,
    }


def _agent_source(
    agent: AiTurnAgent,
    *,
    proposal: AiTurnProposal | None = None,
) -> str:
    if proposal is not None:
        proposal_source = proposal.structured_action_payload.get("source")
        if proposal_source in AiProposalValidator._ALLOWED_PAYLOAD_SOURCES:
            return str(proposal_source)
    if isinstance(agent, ScriptedAiModelAgent):
        return "scripted_model_harness"
    if isinstance(agent, ProviderModelAgent):
        return agent.provider_name
    if isinstance(agent, (DeterministicFakeKeeperAgent, DeterministicFakePlayerAgent)):
        return "deterministic_fake_agent"
    return agent.__class__.__name__


def _stale_context_validation() -> AiProposalValidationResult:
    return AiProposalValidationResult(
        is_valid=False,
        errors=[
            AiProposalPolicyViolation(
                code="ai_stale_context",
                message="AI turn context state version does not match the current session state version.",
                field="expected_state_version",
            )
        ],
        normalized_proposal=None,
        policy_decision="reject_stale_context",
    )


def _stale_context_result(
    *,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
    mode: AiTurnMode,
    agent_source: str,
    expected_state_version: int,
    current_state_version: int,
    context: AiTurnContext | None,
    proposal_fingerprint: str | None,
) -> AiTurnStepResult:
    validation = _stale_context_validation()
    rejected_proposal = _rejected_proposal(
        role=role,
        actor_id=actor_id,
        validation=validation,
    )
    context_fingerprint = (
        context.fingerprint if context is not None else "stale_context_not_built"
    )
    context_metadata = (
        _context_metadata(context)
        if context is not None
        else _stale_context_metadata(
            session_id=session_id,
            role=role,
            actor_id=actor_id,
            current_state_version=current_state_version,
        )
    )
    trace = AiTurnLifecycleTrace(
        session_id=session_id,
        role=role,
        actor_id=actor_id,
        mode=mode,
        agent_source=agent_source,
        state_version_before=(
            context.state_version if context is not None else current_state_version
        ),
        context_fingerprint=context_fingerprint,
        proposal_fingerprint=proposal_fingerprint,
        validation_is_valid=False,
        validation_error_codes=[error.code for error in validation.errors],
        draft_id=None,
        review_item_id=None,
        state_version_after=current_state_version,
        canonical_state_mutated=False,
        requires_human_approval=False,
        authoritative_execution_invoked=False,
        result_status="rejected_stale_context",
        expected_state_version=expected_state_version,
        current_state_version=current_state_version,
        stale_context=True,
        version_consistency="stale",
        rejection_reason="ai_stale_context",
    )
    return AiTurnStepResult(
        context_metadata=context_metadata,
        proposal=rejected_proposal,
        draft_action_id=None,
        state_version_before=trace.state_version_before,
        state_version_after=current_state_version,
        canonical_state_mutated=False,
        projection_rebuilt=False,
        validation=validation,
        trace=trace,
    )


def _build_lifecycle_trace(
    *,
    context: AiTurnContext,
    mode: AiTurnMode,
    agent_source: str,
    proposal_fingerprint: str | None,
    validation: AiProposalValidationResult,
    draft_action_id: str | None,
    state_version_after: int,
    canonical_state_mutated: bool,
    result_status: str,
    provider_error: AiProviderFailure | None = None,
) -> AiTurnLifecycleTrace:
    error_codes = [error.code for error in validation.errors]
    return AiTurnLifecycleTrace(
        session_id=context.session_id,
        role=context.role,
        actor_id=context.actor_id,
        mode=mode,
        agent_source=agent_source,
        state_version_before=context.state_version,
        context_fingerprint=context.fingerprint,
        proposal_fingerprint=proposal_fingerprint,
        validation_is_valid=validation.is_valid,
        validation_error_codes=error_codes,
        draft_id=draft_action_id,
        review_item_id=draft_action_id,
        state_version_after=state_version_after,
        canonical_state_mutated=canonical_state_mutated,
        requires_human_approval=mode == AiTurnMode.ENQUEUE_REVIEW and validation.is_valid,
        authoritative_execution_invoked=False,
        result_status=result_status,
        expected_state_version=context.state_version,
        current_state_version=state_version_after,
        stale_context=False,
        version_consistency="current",
        rejection_reason=(
            provider_error.code.value
            if provider_error is not None
            else error_codes[0] if error_codes else None
        ),
        provider_error=provider_error,
    )


def _ai_review_provenance(trace: AiTurnLifecycleTrace) -> JsonObject:
    return {
        "source": "supervised_ai",
        "agent_source": trace.agent_source,
        "role": trace.role.value,
        "actor_id": trace.actor_id,
        "mode": trace.mode.value,
        "context_fingerprint": trace.context_fingerprint,
        "proposal_fingerprint": trace.proposal_fingerprint,
        "validation_status": "valid" if trace.validation_is_valid else "invalid",
        "validation_error_codes": list(trace.validation_error_codes),
        "result_status": trace.result_status,
        "state_version_before": trace.state_version_before,
        "state_version_after": trace.state_version_after,
        "expected_state_version": trace.expected_state_version,
        "current_state_version": trace.current_state_version,
        "stale_context": trace.stale_context,
        "version_consistency": trace.version_consistency,
        "requires_human_approval": trace.requires_human_approval,
        "authoritative_execution_invoked": trace.authoritative_execution_invoked,
    }


def _rejected_proposal(
    *,
    role: AiTableRole,
    actor_id: str | None,
    validation: AiProposalValidationResult,
) -> AiTurnProposal:
    error_codes = [error.code for error in validation.errors]
    return AiTurnProposal.build(
        role=role,
        actor_id=actor_id if role == AiTableRole.PLAYER else None,
        proposal_kind="rejected_ai_proposal",
        summary="AI proposal rejected by policy gate.",
        action_text="AI proposal rejected by policy gate.",
        structured_action_payload={
            "type": "ai_proposal_rejected",
            "source": "ai_proposal_validator",
            "error_codes": error_codes,
        },
        rationale_summary="proposal failed deterministic AI role policy validation",
    )


def _adapter_error_validation(
    error: AiModelOutputAdapterError,
    *,
    provider_error: AiProviderFailure | None = None,
) -> AiProposalValidationResult:
    code = provider_error.code.value if provider_error is not None else error.code
    message = provider_error.message if provider_error is not None else error.message
    field = "provider_output" if provider_error is not None else error.field
    return AiProposalValidationResult(
        is_valid=False,
        errors=[
            AiProposalPolicyViolation(
                code=code,
                message=message,
                field=field,
            )
        ],
        normalized_proposal=None,
        policy_decision=(
            "reject_provider_error"
            if provider_error is not None
            else "reject_model_output"
        ),
    )
