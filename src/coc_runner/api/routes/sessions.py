from __future__ import annotations

from coc_runner.domain.chase_time_action import KeeperChaseNoRollActionRequest
from coc_runner.domain.combat_time_action import KeeperCombatNoRollActionRequest

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import ValidationError

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.session_role_start import (
    SessionRoleStartDenied,
    prepare_session_role_start,
    reserve_restored_session_role,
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
            raise PermissionError("要由玩家自己拿出来。")
        if request.travel_destination_scene_id is not None and http_request.app.state.session_role_access.is_protected(session_id):
            raise PermissionError("要由玩家自己申请。")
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
