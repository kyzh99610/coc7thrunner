from __future__ import annotations

from coc_runner.domain.chase_time_action import KeeperChaseNoRollActionRequest
from coc_runner.domain.combat_time_action import KeeperCombatNoRollActionRequest

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.session_role_start import (
    SessionRoleStartDenied,
    prepare_session_role_start,
    reserve_restored_session_role,
)
from coc_runner.application.ai_table_turn_loop_service import (
    AiTableTurnLoopMode,
    AiTableTurnLoopOperation,
    AiTableTurnLoopRequest,
    AiTableTurnResumePhase,
    AiTableTurnResumeRequest,
    AiTableTurnStopReason,
    SupervisedAiTableTurnLoopService,
)
from coc_runner.application.ai_turn_loop_service import (
    AiAgentRegistry,
    AiTableRole,
    AiTurnLifecycleTrace,
    AiTurnMode,
    DisabledAiProviderError,
    SupervisedAiTurnLoopService,
    stable_fingerprint,
)
from coc_runner.application.session_service import SessionService
from coc_runner.application.session_continuity import deterministic_follow_up_session_id
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ApplyCharacterImportRequest,
    ApplyCharacterImportResponse,
    CreateCheckpointRequest,
    CreateCheckpointResponse,
    DeleteCheckpointResponse,
    ImportCheckpointResponse,
    InvestigatorClueShareRequest,
    InvestigatorClueShareRequestResponse,
    InvestigatorView,
    KPDraftRequest,
    KeeperCharacterStateAdjustmentRequest,
    KeeperCharacterStateAdjustmentResponse,
    KeeperCampaignWorldTimeAdoptRequest,
    KeeperFollowUpSessionRequest,
    KeeperFollowUpSessionResponse,
    KeeperInventoryAdjustmentRequest,
    KeeperInventoryAdjustmentResponse,
    KeeperWeaponTransferRequest,
    KeeperWeaponTransferResponse,
    KeeperCombatWeaponTransferRequest,
    KeeperScenarioResolutionRequest,
    KeeperScenarioResolutionResponse,
    KeeperClueDiscoveryResolutionRequest,
    KeeperClueDiscoveryResolutionResponse,
    KeeperCampaignThreadContinuationRequest,
    KeeperCampaignThreadContinuationResponse,
    KeeperGroupSkillCheckResolutionRequest,
    KeeperGroupSkillCheckResolutionResponse,
    KeeperMagicPointRecoveryRequest,
    KeeperMagicPointRecoveryResponse,
    KeeperNarrationRequest,
    KeeperLocationStateRequest,
    KeeperLocationStateResponse,
    KeeperNpcRelocationRequest,
    KeeperNpcRelocationResponse,
    KeeperNpcAttitudeRequest,
    KeeperNpcAttitudeResponse,
    KeeperNpcStateRequest,
    KeeperNpcStateResponse,
    KeeperNpcSocialResolutionRequest,
    KeeperNpcSocialResolutionResponse,
    KeeperSceneTransitionRequest,
    KeeperSceneTransitionResponse,
    KeeperWorldTimeAdvanceRequest,
    KeeperWorldTimeInitializeRequest,
    KeeperScenarioClockStartRequest,
    SessionEvent,
    KeeperWorldTimeResponse,
    KeeperPurchaseRequest,
    KeeperPurchaseResponse,
    KeeperClueShareDecisionRequest,
    KeeperClueShareDecisionResponse,
    LanguagePreference,
    ListCheckpointsResponse,
    ManualActionRequest,
    PlayerActionRequest,
    PlayerActionResponse,
    ReviewDraftRequest,
    ReviewDraftResponse,
    RestoreCheckpointRequest,
    RestoreCheckpointResponse,
    RollbackRequest,
    RollbackResponse,
    SessionCheckpointExportPayload,
    SessionImportResponse,
    SessionStartRequest,
    SessionStartResponse,
    UpdateCheckpointRequest,
    UpdateCheckpointResponse,
    UpdateKeeperPromptRequest,
    UpdateKeeperPromptResponse,
    ViewerRole,
)
from coc_runner.error_details import extract_error_detail


router = APIRouter(prefix="/sessions", tags=["sessions"])


class SupervisedAiStepRequest(BaseModel):
    role: str = Field(min_length=1)
    mode: str = Field(default=AiTurnMode.DRY_RUN.value, min_length=1)
    actor_id: str | None = Field(default=None, min_length=1)
    investigator_id: str | None = Field(default=None, min_length=1)
    agent: str = Field(default="fake", min_length=1)
    expected_state_version: int | None = Field(default=None, ge=1)


class SupervisedAiStepProposalResponse(BaseModel):
    kind: str
    summary: str
    fingerprint: str


class SupervisedAiStepValidationErrorResponse(BaseModel):
    code: str
    message: str
    field: str | None = None


class SupervisedAiStepValidationResponse(BaseModel):
    is_valid: bool
    errors: list[SupervisedAiStepValidationErrorResponse] = Field(default_factory=list)
    policy_decision: str


class SupervisedAiStepResponse(BaseModel):
    session_id: str
    role: str
    actor_id: str | None = None
    mode: str
    agent: str = "fake"
    state_version_before: int
    state_version_after: int
    canonical_state_mutated: bool
    proposal: SupervisedAiStepProposalResponse
    draft_id: str | None = None
    review_item_id: str | None = None
    context_fingerprint: str
    expected_state_version: int | None = None
    current_state_version: int | None = None
    stale_context: bool = False
    version_consistency: str | None = None
    requires_human_approval: bool
    validation: SupervisedAiStepValidationResponse
    trace: dict[str, Any]
    provider_error: dict[str, Any] | None = None


class SupervisedAiTableTurnRequest(BaseModel):
    operation: str = Field(default=AiTableTurnLoopOperation.START.value, min_length=1)
    mode: str = Field(default=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY.value, min_length=1)
    player_actor_id: str | None = Field(default=None, min_length=1)
    investigator_id: str | None = Field(default=None, min_length=1)
    expected_state_version: int | None = Field(default=None, ge=1)
    keeper_agent: str = Field(default="fake", min_length=1)
    player_agent: str = Field(default="fake", min_length=1)
    resume_phase: str | None = Field(default=None, min_length=1)
    keeper_draft_id: str | None = Field(default=None, min_length=1)
    completed_review_item_id: str | None = Field(default=None, min_length=1)
    allow_existing_pending_review: bool = False


class SupervisedAiTableTurnResponse(BaseModel):
    session_id: str
    operation: str
    resumed_from: str | None = None
    resume_validated: str | None = None
    resume_stop_reason: str | None = None
    mode: str
    state_version_before: int
    state_version_after: int
    canonical_state_mutated_by_ai: bool
    authoritative_execution_invoked_by_ai: bool
    human_approval_required: bool
    can_continue: bool
    stop_reason: str
    pending_review_count: int
    blocking_draft_ids: list[str] = Field(default_factory=list)
    safe_message: str
    phases: list[str] = Field(default_factory=list)
    keeper_step_trace: dict[str, Any] | None = None
    player_step_trace: dict[str, Any] | None = None
    draft_ids: list[str] = Field(default_factory=list)
    review_item_ids: list[str] = Field(default_factory=list)
    approved_review_ids: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    trace: dict[str, Any]


def _normalize_ai_role(value: str) -> AiTableRole:
    normalized = value.strip().lower()
    if normalized in {"keeper", "kp"}:
        return AiTableRole.KEEPER
    if normalized in {"player", "pl", "investigator"}:
        return AiTableRole.PLAYER
    raise ValueError("role must be keeper, kp, player, pl, or investigator")


def _normalize_ai_mode(value: str) -> AiTurnMode:
    normalized = value.strip().lower()
    if normalized == AiTurnMode.DRY_RUN.value:
        return AiTurnMode.DRY_RUN
    if normalized == AiTurnMode.ENQUEUE_REVIEW.value:
        return AiTurnMode.ENQUEUE_REVIEW
    raise ValueError("mode must be dry_run or enqueue_review")


def _normalize_ai_table_turn_mode(value: str) -> AiTableTurnLoopMode:
    normalized = value.strip().lower()
    if normalized == AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY.value:
        return AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY
    if normalized == AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST.value:
        return AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST
    raise ValueError(
        "mode must be enqueue_review_only or enqueue_and_approve_for_test"
    )


def _normalize_ai_table_turn_operation(value: str) -> AiTableTurnLoopOperation:
    normalized = value.strip().lower()
    if normalized == AiTableTurnLoopOperation.START.value:
        return AiTableTurnLoopOperation.START
    if normalized == AiTableTurnLoopOperation.RESUME.value:
        return AiTableTurnLoopOperation.RESUME
    raise ValueError("operation must be start or resume")


def _normalize_ai_table_turn_resume_phase(value: str | None) -> AiTableTurnResumePhase:
    normalized = (
        value.strip().lower()
        if value is not None
        else AiTableTurnResumePhase.PLAYER_AFTER_KEEPER_REVIEW.value
    )
    if normalized == AiTableTurnResumePhase.PLAYER_AFTER_KEEPER_REVIEW.value:
        return AiTableTurnResumePhase.PLAYER_AFTER_KEEPER_REVIEW
    raise ValueError("resume_phase must be player_after_keeper_review")


def _ai_step_error_detail(
    *,
    code: str,
    message: str,
    scope: str,
    session_id: str,
) -> dict[str, str]:
    return {
        "code": code,
        "message": message,
        "scope": scope,
        "session_id": session_id,
    }


def _ai_table_turn_error_detail(
    *,
    code: str,
    message: str,
    scope: str,
    session_id: str,
) -> dict[str, str]:
    return {
        "code": code,
        "message": message,
        "scope": scope,
        "session_id": session_id,
    }


def _supervised_ai_table_turn_response_payload(result) -> dict[str, Any]:
    return {
        "session_id": result.session_id,
        "operation": result.operation.value,
        "resumed_from": result.resumed_from,
        "resume_validated": result.resume_validated,
        "resume_stop_reason": result.resume_stop_reason,
        "mode": result.trace.mode.value,
        "state_version_before": result.state_version_before,
        "state_version_after": result.state_version_after,
        "canonical_state_mutated_by_ai": result.canonical_state_mutated_by_ai,
        "authoritative_execution_invoked_by_ai": (
            result.authoritative_execution_invoked_by_ai
        ),
        "human_approval_required": result.human_approval_required,
        "can_continue": result.continuation_policy.can_continue,
        "stop_reason": result.continuation_policy.stop_reason.value,
        "pending_review_count": result.continuation_policy.pending_review_count,
        "blocking_draft_ids": list(result.continuation_policy.blocking_draft_ids),
        "safe_message": result.continuation_policy.safe_message,
        "phases": list(result.phases),
        "keeper_step_trace": (
            result.trace.keeper_step_trace.to_payload()
            if result.trace.keeper_step_trace is not None
            else None
        ),
        "player_step_trace": (
            result.trace.player_step_trace.to_payload()
            if result.trace.player_step_trace is not None
            else None
        ),
        "draft_ids": list(result.draft_ids),
        "review_item_ids": list(result.review_item_ids),
        "approved_review_ids": list(result.approved_review_ids),
        "errors": [dict(error) for error in result.errors],
        "trace": result.trace.to_payload(),
    }


def _supervised_ai_step_response_payload(
    *,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
    mode: AiTurnMode,
    result,
) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "role": role.value,
        "actor_id": actor_id,
        "mode": mode.value,
        "agent": "fake",
        "state_version_before": result.state_version_before,
        "state_version_after": result.state_version_after,
        "canonical_state_mutated": result.canonical_state_mutated,
        "proposal": {
            "kind": result.proposal.proposal_kind,
            "summary": result.proposal.summary,
            "fingerprint": result.proposal.fingerprint,
        },
        "draft_id": result.draft_action_id,
        "review_item_id": result.draft_action_id,
        "context_fingerprint": str(result.context_metadata["context_fingerprint"]),
        "expected_state_version": result.trace.expected_state_version,
        "current_state_version": result.trace.current_state_version,
        "stale_context": result.trace.stale_context,
        "version_consistency": result.trace.version_consistency,
        "requires_human_approval": mode == AiTurnMode.ENQUEUE_REVIEW
        and result.validation.is_valid,
        "validation": result.validation.to_payload(),
        "trace": result.trace.to_payload(),
        "provider_error": (
            result.provider_error.to_payload()
            if result.provider_error is not None
            else None
        ),
    }


def _disabled_ai_agent_response_payload(
    *,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
    mode: AiTurnMode,
    requested_agent: str,
    state_version: int,
    provider_error: DisabledAiProviderError,
) -> dict[str, Any]:
    error_payload = provider_error.to_payload()
    fingerprint = stable_fingerprint(
        {
            "session_id": session_id,
            "role": role.value,
            "actor_id": actor_id,
            "mode": mode.value,
            "agent": requested_agent,
            "error": error_payload,
        }
    )
    trace = AiTurnLifecycleTrace(
        session_id=session_id,
        role=role,
        actor_id=actor_id,
        mode=mode,
        agent_source=requested_agent,
        state_version_before=state_version,
        context_fingerprint="provider_not_created",
        proposal_fingerprint=None,
        validation_is_valid=False,
        validation_error_codes=[provider_error.code],
        draft_id=None,
        review_item_id=None,
        state_version_after=state_version,
        canonical_state_mutated=False,
        requires_human_approval=False,
        authoritative_execution_invoked=False,
        result_status="rejected_provider",
        rejection_reason=provider_error.code,
    )
    return {
        "session_id": session_id,
        "role": role.value,
        "actor_id": actor_id,
        "mode": mode.value,
        "agent": requested_agent,
        "state_version_before": state_version,
        "state_version_after": state_version,
        "canonical_state_mutated": False,
        "proposal": {
            "kind": "agent_provider_unavailable",
            "summary": "Requested AI agent provider is unavailable.",
            "fingerprint": fingerprint,
        },
        "draft_id": None,
        "review_item_id": None,
        "context_fingerprint": "provider_not_created",
        "expected_state_version": trace.expected_state_version,
        "current_state_version": trace.current_state_version,
        "stale_context": trace.stale_context,
        "version_consistency": trace.version_consistency,
        "requires_human_approval": False,
        "validation": {
            "is_valid": False,
            "errors": [
                {
                    "code": provider_error.code,
                    "message": provider_error.message,
                    "field": "agent",
                }
            ],
            "policy_decision": "reject_agent_provider",
        },
        "trace": trace.to_payload(),
        "provider_error": None,
    }


def _ai_step_state_version(
    *,
    service: SessionService,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
) -> int:
    view = service.get_session_view(
        session_id,
        viewer_id=actor_id if role == AiTableRole.PLAYER else None,
        viewer_role=ViewerRole.INVESTIGATOR if role == AiTableRole.PLAYER else ViewerRole.KEEPER,
    )
    return view.state_version


@router.post("/start", response_model=SessionStartResponse, status_code=status.HTTP_201_CREATED)
def start_session(
    request: SessionStartRequest,
    http_request: Request,
    response: Response,
    service: SessionService = Depends(get_session_service),
) -> SessionStartResponse:
    try:
        prepared, protected = prepare_session_role_start(
            request=http_request,
            service=service,
            start_request=request,
        )
        result = service.start_session(prepared)
        if protected:
            set_session_role_cookie(
                response,
                access=http_request.app.state.session_role_access,
                request=http_request,
                session_id=result.session_id,
                role="keeper",
                secure=http_request.url.scheme == "https",
            )
        return result
    except SessionRoleStartDenied as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/follow-up",
    response_model=KeeperFollowUpSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_follow_up_session(
    session_id: str,
    request: KeeperFollowUpSessionRequest,
    http_request: Request,
    response: Response,
    service: SessionService = Depends(get_session_service),
) -> KeeperFollowUpSessionResponse:
    try:
        source = service.repository.get(session_id)
        if source is None:
            raise LookupError(session_id)
        access = http_request.app.state.session_role_access
        access.reserve(deterministic_follow_up_session_id(source))
        result = service.start_follow_up_session(session_id, request)
        if not access.is_protected(result.session_id):
            access.reserve(result.session_id)
        set_session_role_cookie(
            response,
            access=access,
            request=http_request,
            session_id=result.session_id,
            role="keeper",
            secure=http_request.url.scheme == "https",
        )
        return result
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/player-action",
    response_model=PlayerActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_player_action(
    session_id: str,
    request: PlayerActionRequest,
    http_request: Request,
    service: SessionService = Depends(get_session_service),
) -> PlayerActionResponse:
    try:
        if request.show_to_npc_id and http_request.app.state.session_role_access.is_protected(session_id):
            raise PermissionError("请由调查员本人在工作区提交出示请求。")
        if request.travel_destination_scene_id is not None and http_request.app.state.session_role_access.is_protected(session_id):
            raise PermissionError("请由调查员本人在工作区提交前往请求。")
        return service.submit_player_action(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/kp-draft",
    response_model=PlayerActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_kp_draft(
    session_id: str,
    request: KPDraftRequest,
    service: SessionService = Depends(get_session_service),
) -> PlayerActionResponse:
    try:
        return service.submit_kp_draft(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/purchases",
    response_model=KeeperPurchaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_keeper_purchase(
    session_id: str,
    request: KeeperPurchaseRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperPurchaseResponse:
    try:
        return service.record_keeper_purchase(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/investigators/{actor_id}/magic-point-recovery",
    response_model=KeeperMagicPointRecoveryResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_keeper_magic_point_recovery(
    session_id: str,
    actor_id: str,
    request: KeeperMagicPointRecoveryRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperMagicPointRecoveryResponse:
    try:
        return service.record_keeper_magic_point_recovery(session_id, actor_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/world-time/initialize",
    response_model=KeeperWorldTimeResponse,
    status_code=status.HTTP_201_CREATED,
)
def initialize_keeper_world_time(
    session_id: str,
    request: KeeperWorldTimeInitializeRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperWorldTimeResponse:
    try:
        return service.initialize_keeper_world_time(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post("/{session_id}/keeper/scenario-clock/start", response_model=SessionEvent, status_code=201)
def start_keeper_scenario_clock(
    session_id: str, request: KeeperScenarioClockStartRequest,
    service: SessionService = Depends(get_session_service),
) -> SessionEvent:
    try:
        return service.start_keeper_scenario_clock(session_id, request)
    except (LookupError, PermissionError, ConflictError, ValueError) as exc:
        code = 404 if isinstance(exc, LookupError) else 403 if isinstance(exc, PermissionError) else 409 if isinstance(exc, ConflictError) else 400
        raise HTTPException(status_code=code, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/world-time/adopt-campaign",
    response_model=KeeperWorldTimeResponse,
    status_code=status.HTTP_201_CREATED,
)
def adopt_keeper_campaign_world_time(
    session_id: str,
    request: KeeperCampaignWorldTimeAdoptRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperWorldTimeResponse:
    try:
        return service.adopt_keeper_campaign_world_time(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/world-time/advance",
    response_model=KeeperWorldTimeResponse,
    status_code=status.HTTP_201_CREATED,
)
def advance_keeper_world_time(
    session_id: str,
    request: KeeperWorldTimeAdvanceRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperWorldTimeResponse:
    try:
        return service.advance_keeper_world_time(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/scene-transition",
    response_model=KeeperSceneTransitionResponse,
    status_code=status.HTTP_201_CREATED,
)
def transition_keeper_scene(
    session_id: str,
    request: KeeperSceneTransitionRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperSceneTransitionResponse:
    try:
        return service.transition_keeper_scene(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/group-skill-check-resolution",
    response_model=KeeperGroupSkillCheckResolutionResponse,
    status_code=status.HTTP_201_CREATED,
)
def resolve_keeper_group_skill_check(
    session_id: str,
    request: KeeperGroupSkillCheckResolutionRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperGroupSkillCheckResolutionResponse:
    try:
        return service.resolve_keeper_group_skill_check(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/chase/no-roll-action",
    response_model=PlayerActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_chase_no_roll_action(
    session_id: str, request: KeeperChaseNoRollActionRequest,
    service: SessionService = Depends(get_session_service),
) -> PlayerActionResponse:
    try:
        return service.record_chase_no_roll_action(session_id, request)
    except (LookupError, PermissionError, ConflictError, ValueError) as exc:
        code = (status.HTTP_404_NOT_FOUND if isinstance(exc, LookupError) else
                status.HTTP_403_FORBIDDEN if isinstance(exc, PermissionError) else
                status.HTTP_409_CONFLICT if isinstance(exc, ConflictError) else status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/combat/no-roll-action",
    response_model=PlayerActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_combat_no_roll_action(
    session_id: str, request: KeeperCombatNoRollActionRequest,
    service: SessionService = Depends(get_session_service),
) -> PlayerActionResponse:
    try:
        return service.record_combat_no_roll_action(session_id, request)
    except (LookupError, PermissionError, ConflictError, ValueError) as exc:
        code = (status.HTTP_404_NOT_FOUND if isinstance(exc, LookupError) else
                status.HTTP_403_FORBIDDEN if isinstance(exc, PermissionError) else
                status.HTTP_409_CONFLICT if isinstance(exc, ConflictError) else status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/narration",
    response_model=PlayerActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_keeper_narration(
    session_id: str,
    request: KeeperNarrationRequest,
    service: SessionService = Depends(get_session_service),
) -> PlayerActionResponse:
    try:
        return service.record_keeper_narration(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/clues/{clue_id}/discovery-resolution",
    response_model=KeeperClueDiscoveryResolutionResponse,
    status_code=status.HTTP_201_CREATED,
)
def resolve_keeper_clue_discovery(
    session_id: str,
    clue_id: str,
    request: KeeperClueDiscoveryResolutionRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperClueDiscoveryResolutionResponse:
    try:
        return service.resolve_keeper_clue_discovery(session_id, clue_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/investigators/{actor_id}/character-state",
    response_model=KeeperCharacterStateAdjustmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def adjust_keeper_character_state(
    session_id: str,
    actor_id: str,
    request: KeeperCharacterStateAdjustmentRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperCharacterStateAdjustmentResponse:
    try:
        return service.adjust_keeper_character_state(session_id, actor_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/investigators/{actor_id}/inventory",
    response_model=KeeperInventoryAdjustmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def adjust_keeper_inventory(
    session_id: str,
    actor_id: str,
    request: KeeperInventoryAdjustmentRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperInventoryAdjustmentResponse:
    try:
        return service.adjust_keeper_inventory(session_id, actor_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/investigators/{actor_id}/weapon-transfer",
    response_model=KeeperWeaponTransferResponse, status_code=status.HTTP_201_CREATED,
)
def transfer_keeper_weapon(
    session_id: str, actor_id: str, request: KeeperWeaponTransferRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperWeaponTransferResponse:
    try:
        return service.transfer_keeper_weapon(session_id, actor_id, request)
    except (LookupError, PermissionError, ConflictError, ValueError) as exc:
        code = (404 if isinstance(exc, LookupError) else 403 if isinstance(exc, PermissionError)
                else 409 if isinstance(exc, ConflictError) else 400)
        raise HTTPException(status_code=code, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/combat/weapon-transfer",
    response_model=KeeperWeaponTransferResponse, status_code=status.HTTP_201_CREATED,
)
def transfer_keeper_combat_weapon(
    session_id: str, request: KeeperCombatWeaponTransferRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperWeaponTransferResponse:
    try:
        return service.transfer_keeper_combat_weapon(session_id, request)
    except (LookupError, PermissionError, ConflictError, ValueError) as exc:
        code = (404 if isinstance(exc, LookupError) else 403 if isinstance(exc, PermissionError)
                else 409 if isinstance(exc, ConflictError) else 400)
        raise HTTPException(status_code=code, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/scenario-resolution",
    response_model=KeeperScenarioResolutionResponse,
    status_code=status.HTTP_201_CREATED,
)
def resolve_keeper_scenario(
    session_id: str,
    request: KeeperScenarioResolutionRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperScenarioResolutionResponse:
    try:
        return service.resolve_keeper_scenario(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/campaign-threads/continue",
    response_model=KeeperCampaignThreadContinuationResponse,
    status_code=status.HTTP_201_CREATED,
)
def continue_keeper_campaign_thread(
    session_id: str,
    request: KeeperCampaignThreadContinuationRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperCampaignThreadContinuationResponse:
    try:
        return service.continue_keeper_campaign_thread(session_id, request)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/locations/{scene_id}/state",
    response_model=KeeperLocationStateResponse,
    status_code=status.HTTP_201_CREATED,
)
def update_keeper_location_state(
    session_id: str,
    scene_id: str,
    request: KeeperLocationStateRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperLocationStateResponse:
    try:
        return service.update_keeper_location_state(session_id, scene_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/npcs/{npc_id}/location",
    response_model=KeeperNpcRelocationResponse,
    status_code=status.HTTP_201_CREATED,
)
def relocate_keeper_npc(
    session_id: str,
    npc_id: str,
    request: KeeperNpcRelocationRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperNpcRelocationResponse:
    try:
        return service.relocate_keeper_npc(session_id, npc_id, request)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=extract_error_detail(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=extract_error_detail(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=extract_error_detail(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/npcs/{npc_id}/attitude",
    response_model=KeeperNpcAttitudeResponse,
    status_code=status.HTTP_201_CREATED,
)
def adjust_keeper_npc_attitude(
    session_id: str,
    npc_id: str,
    request: KeeperNpcAttitudeRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperNpcAttitudeResponse:
    try:
        return service.adjust_keeper_npc_attitude(session_id, npc_id, request)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=extract_error_detail(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=extract_error_detail(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=extract_error_detail(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=extract_error_detail(exc)) from exc


@router.post(
    "/{session_id}/keeper/npcs/{npc_id}/state",
    response_model=KeeperNpcStateResponse,
    status_code=status.HTTP_201_CREATED,
)
def update_keeper_npc_state(
    session_id: str,
    npc_id: str,
    request: KeeperNpcStateRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperNpcStateResponse:
    try:
        return service.update_keeper_npc_state(session_id, npc_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/npcs/{npc_id}/social-resolution",
    response_model=KeeperNpcSocialResolutionResponse,
    status_code=status.HTTP_201_CREATED,
)
def resolve_keeper_npc_social_interaction(
    session_id: str,
    npc_id: str,
    request: KeeperNpcSocialResolutionRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperNpcSocialResolutionResponse:
    try:
        return service.resolve_keeper_npc_social_interaction(
            session_id,
            npc_id,
            request,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/investigator/clue-share-requests",
    response_model=InvestigatorClueShareRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_investigator_clue_share(
    session_id: str,
    request: InvestigatorClueShareRequest,
    service: SessionService = Depends(get_session_service),
) -> InvestigatorClueShareRequestResponse:
    try:
        return service.request_investigator_clue_share(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper/clue-share-requests/{clue_share_request_action_id}/decision",
    response_model=KeeperClueShareDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
def decide_investigator_clue_share(
    session_id: str,
    clue_share_request_action_id: str,
    request: KeeperClueShareDecisionRequest,
    service: SessionService = Depends(get_session_service),
) -> KeeperClueShareDecisionResponse:
    try:
        return service.decide_investigator_clue_share(
            session_id,
            request,
            clue_share_request_action_id=clue_share_request_action_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/ai/supervised-step",
    response_model=SupervisedAiStepResponse,
    status_code=status.HTTP_200_OK,
)
def run_supervised_ai_step(
    session_id: str,
    request: SupervisedAiStepRequest,
    service: SessionService = Depends(get_session_service),
) -> SupervisedAiStepResponse | JSONResponse:
    try:
        role = _normalize_ai_role(request.role)
        mode = _normalize_ai_mode(request.mode)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_ai_step_error_detail(
                code="ai_supervised_step_invalid",
                message=str(exc),
                scope="ai_supervised_step_request",
                session_id=session_id,
            ),
        ) from exc
    actor_id = request.actor_id or request.investigator_id
    if role == AiTableRole.PLAYER and actor_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_ai_step_error_detail(
                code="ai_supervised_step_actor_required",
                message="actor_id is required for player AI supervised steps.",
                scope="ai_supervised_step_request",
                session_id=session_id,
            ),
        )
    registry = AiAgentRegistry()
    try:
        agent = registry.create_agent(
            requested_agent=request.agent,
            role=role,
        )
    except DisabledAiProviderError as exc:
        try:
            state_version = _ai_step_state_version(
                service=service,
                session_id=session_id,
                role=role,
                actor_id=actor_id,
            )
        except LookupError as lookup_exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=extract_error_detail(lookup_exc),
            ) from lookup_exc
        except PermissionError as permission_exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=extract_error_detail(permission_exc),
            ) from permission_exc
        except ConflictError as conflict_exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=extract_error_detail(conflict_exc),
            ) from conflict_exc
        except ValueError as value_exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=extract_error_detail(value_exc),
            ) from value_exc
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_disabled_ai_agent_response_payload(
                session_id=session_id,
                role=role,
                actor_id=actor_id,
                mode=mode,
                requested_agent=request.agent,
                state_version=state_version,
                provider_error=exc,
            ),
        )
    try:
        result = SupervisedAiTurnLoopService(service).run_one_step(
            session_id,
            role=role,
            actor_id=actor_id,
            agent=agent,
            mode=mode,
            expected_state_version=request.expected_state_version,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc

    response_payload = _supervised_ai_step_response_payload(
        session_id=session_id,
        role=role,
        actor_id=actor_id,
        mode=mode,
        result=result,
    )
    if result.trace.result_status == "rejected_stale_context":
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=response_payload,
        )
    if not result.validation.is_valid:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=response_payload,
        )
    return SupervisedAiStepResponse.model_validate(response_payload)


@router.post(
    "/{session_id}/ai/supervised-table-turn",
    response_model=SupervisedAiTableTurnResponse,
    status_code=status.HTTP_200_OK,
)
def run_supervised_ai_table_turn(
    http_request: Request,
    session_id: str,
    request: SupervisedAiTableTurnRequest,
    service: SessionService = Depends(get_session_service),
) -> SupervisedAiTableTurnResponse | JSONResponse:
    if not bool(
        getattr(http_request.app.state, "enable_internal_ai_table_loop_api", False)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_ai_table_turn_error_detail(
                code="ai_table_turn_api_disabled",
                message="Internal supervised AI table turn API is disabled.",
                scope="ai_table_turn_gate",
                session_id=session_id,
            ),
        )
    try:
        operation = _normalize_ai_table_turn_operation(request.operation)
        mode = _normalize_ai_table_turn_mode(request.mode)
        resume_phase = (
            _normalize_ai_table_turn_resume_phase(request.resume_phase)
            if operation == AiTableTurnLoopOperation.RESUME
            else None
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_ai_table_turn_error_detail(
                code="ai_table_turn_invalid",
                message=str(exc),
                scope="ai_table_turn_request",
                session_id=session_id,
            ),
        ) from exc
    player_actor_id = request.player_actor_id or request.investigator_id
    if player_actor_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_ai_table_turn_error_detail(
                code="ai_table_turn_actor_required",
                message="player_actor_id is required for supervised table turns.",
                scope="ai_table_turn_request",
                session_id=session_id,
            ),
        )

    registry = AiAgentRegistry()
    try:
        keeper_agent = registry.create_agent(
            requested_agent=request.keeper_agent,
            role=AiTableRole.KEEPER,
        )
        player_agent = registry.create_agent(
            requested_agent=request.player_agent,
            role=AiTableRole.PLAYER,
        )
    except DisabledAiProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                **_ai_table_turn_error_detail(
                    code=exc.code,
                    message=exc.message,
                    scope="ai_table_turn_agent",
                    session_id=session_id,
                ),
                "requested_agent": exc.requested_agent,
                "provider_kind": exc.provider_kind.value,
            },
        ) from exc

    try:
        table_loop_service = SupervisedAiTableTurnLoopService(service)
        if operation == AiTableTurnLoopOperation.RESUME:
            result = table_loop_service.resume_table_turn(
                AiTableTurnResumeRequest(
                    session_id=session_id,
                    player_actor_id=player_actor_id,
                    resume_phase=resume_phase
                    or AiTableTurnResumePhase.PLAYER_AFTER_KEEPER_REVIEW,
                    mode=mode,
                    expected_state_version=request.expected_state_version,
                    keeper_draft_id=request.keeper_draft_id,
                    completed_review_item_id=request.completed_review_item_id,
                    player_agent=player_agent,
                    allow_existing_pending_review=(
                        request.allow_existing_pending_review
                    ),
                )
            )
        else:
            result = table_loop_service.run_one_table_turn(
                AiTableTurnLoopRequest(
                    session_id=session_id,
                    player_actor_id=player_actor_id,
                    mode=mode,
                    expected_state_version=request.expected_state_version,
                    keeper_agent=keeper_agent,
                    player_agent=player_agent,
                    allow_existing_pending_review=(
                        request.allow_existing_pending_review
                    ),
                )
            )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc

    response_payload = _supervised_ai_table_turn_response_payload(result)
    if result.trace.result_status == "rejected_stale_context" or result.continuation_policy.stop_reason in {
        AiTableTurnStopReason.STALE_CONTEXT,
        AiTableTurnStopReason.PENDING_HUMAN_REVIEW,
        AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY,
        AiTableTurnStopReason.PRIOR_REVIEW_REJECTED,
    }:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=response_payload,
        )
    if result.errors:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=response_payload,
        )
    return SupervisedAiTableTurnResponse.model_validate(response_payload)


@router.post(
    "/{session_id}/manual-action",
    response_model=PlayerActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_manual_action(
    session_id: str,
    request: ManualActionRequest,
    service: SessionService = Depends(get_session_service),
) -> PlayerActionResponse:
    try:
        return service.submit_manual_action(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/apply-character-import",
    response_model=ApplyCharacterImportResponse,
    status_code=status.HTTP_200_OK,
)
def apply_character_import(
    session_id: str,
    request: ApplyCharacterImportRequest,
    service: SessionService = Depends(get_session_service),
) -> ApplyCharacterImportResponse:
    try:
        return service.apply_character_import(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/keeper-prompts/{prompt_id}/status",
    response_model=UpdateKeeperPromptResponse,
    status_code=status.HTTP_200_OK,
)
def update_keeper_prompt_status(
    session_id: str,
    prompt_id: str,
    request: UpdateKeeperPromptRequest,
    service: SessionService = Depends(get_session_service),
) -> UpdateKeeperPromptResponse:
    try:
        return service.update_keeper_prompt_status(session_id, prompt_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/draft-actions/{draft_id}/review",
    response_model=ReviewDraftResponse,
    status_code=status.HTTP_200_OK,
)
def review_draft_action(
    session_id: str,
    draft_id: str,
    request: ReviewDraftRequest,
    service: SessionService = Depends(get_session_service),
) -> ReviewDraftResponse:
    try:
        return service.review_draft_action(session_id, draft_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.get("/{session_id}/state", response_model=InvestigatorView)
def get_session_state(
    session_id: str,
    viewer_id: str | None = Query(default=None),
    viewer_role: ViewerRole = Query(default=ViewerRole.INVESTIGATOR),
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> InvestigatorView:
    try:
        return service.get_session_view(
            session_id,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.get("/{session_id}/export", response_model=dict[str, Any])
def export_session(
    session_id: str,
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> dict[str, Any]:
    try:
        return service.export_session(
            session_id,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.get("/{session_id}/snapshot", response_model=dict[str, Any])
def snapshot_session(
    session_id: str,
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> dict[str, Any]:
    try:
        return service.snapshot_session(
            session_id,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/checkpoints",
    response_model=CreateCheckpointResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_checkpoint(
    session_id: str,
    request: CreateCheckpointRequest,
    service: SessionService = Depends(get_session_service),
) -> CreateCheckpointResponse:
    try:
        return service.create_checkpoint(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.get("/{session_id}/checkpoints", response_model=ListCheckpointsResponse)
def list_checkpoints(
    session_id: str,
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> ListCheckpointsResponse:
    try:
        return service.list_checkpoints(
            session_id,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.get(
    "/{session_id}/checkpoints/{checkpoint_id}/export",
    response_model=SessionCheckpointExportPayload,
)
def export_checkpoint(
    session_id: str,
    checkpoint_id: str,
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> SessionCheckpointExportPayload:
    try:
        return service.export_checkpoint(
            session_id,
            checkpoint_id,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.patch(
    "/{session_id}/checkpoints/{checkpoint_id}",
    response_model=UpdateCheckpointResponse,
)
def update_checkpoint(
    session_id: str,
    checkpoint_id: str,
    request: UpdateCheckpointRequest,
    service: SessionService = Depends(get_session_service),
) -> UpdateCheckpointResponse:
    try:
        return service.update_checkpoint(session_id, checkpoint_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.delete(
    "/{session_id}/checkpoints/{checkpoint_id}",
    response_model=DeleteCheckpointResponse,
)
def delete_checkpoint(
    session_id: str,
    checkpoint_id: str,
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> DeleteCheckpointResponse:
    try:
        return service.delete_checkpoint(
            session_id,
            checkpoint_id,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/{session_id}/checkpoints/{checkpoint_id}/restore",
    response_model=RestoreCheckpointResponse,
    status_code=status.HTTP_201_CREATED,
)
def restore_checkpoint(
    session_id: str,
    checkpoint_id: str,
    request: RestoreCheckpointRequest,
    http_request: Request,
    response: Response,
    service: SessionService = Depends(get_session_service),
) -> RestoreCheckpointResponse:
    try:
        new_session_id = reserve_restored_session_role(http_request)
        result = service.restore_checkpoint(
            session_id,
            checkpoint_id,
            request,
            new_session_id=new_session_id,
        )
        set_session_role_cookie(
            response,
            access=http_request.app.state.session_role_access,
            request=http_request,
            session_id=result.new_session_id,
            role="keeper",
            secure=http_request.url.scheme == "https",
        )
        return result
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post(
    "/checkpoints/import",
    response_model=ImportCheckpointResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_checkpoint(
    payload: dict[str, Any],
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> ImportCheckpointResponse:
    try:
        return service.import_checkpoint(
            payload,
            language_preference=language_preference,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post("/import", response_model=SessionImportResponse, status_code=status.HTTP_201_CREATED)
def import_session(
    payload: dict[str, Any],
    request: Request,
    response: Response,
    language_preference: LanguagePreference | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> SessionImportResponse:
    try:
        new_session_id = reserve_restored_session_role(request)
        result = service.import_session(
            payload,
            language_preference=language_preference,
            new_session_id=new_session_id,
        )
        set_session_role_cookie(
            response,
            access=request.app.state.session_role_access,
            request=request,
            session_id=result.new_session_id,
            role="keeper",
            secure=request.url.scheme == "https",
        )
        return result
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc


@router.post("/{session_id}/rollback", response_model=RollbackResponse)
def rollback_session(
    session_id: str,
    request: RollbackRequest,
    service: SessionService = Depends(get_session_service),
) -> RollbackResponse:
    try:
        return service.rollback_session(session_id, request)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=extract_error_detail(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=extract_error_detail(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=extract_error_detail(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=extract_error_detail(exc),
        ) from exc
