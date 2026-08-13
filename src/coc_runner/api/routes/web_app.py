from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any, Callable, Mapping, TypedDict
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from pydantic import ValidationError

from coc_runner.api.dependencies import (
    get_knowledge_service,
    get_local_llm_service,
    get_session_service,
)
from coc_runner.api.ai_provenance_panel import render_ai_provenance_compact
from coc_runner.api.keeper_operator_snapshot_panel import (
    render_keeper_operator_turn_snapshot_panel,
)
from coc_runner.api.routes.playtest_setup import (
    PLAYTEST_CHARACTER_RULE_REFERENCE,
    PLAYTEST_CHARACTER_TEMPLATE_REFERENCE,
    _build_playtest_setup_request,
    _default_playtest_investigator_profile_ids,
    _default_playtest_setup_form_values,
    _get_playtest_investigator_profile,
    _get_playtest_scenario_template,
    _list_playtest_imported_character_options,
    _normalize_playtest_setup_form_values,
    _playtest_investigator_profiles,
    _playtest_scenario_templates,
)
from coc_runner.api.routes.playtest_shared import _normalize_form_text, _read_form_payload
from coc_runner.api.web_app_layout import (
    build_bounded_sequence_keeper_review_fixture,
    build_original_scenario_scaffold_contract,
    build_human_ux_beta_qa_closure,
    build_supervised_provider_demo_readiness_audit,
    render_kp_review_workflow_boundary_copy_html,
    render_web_app_shell,
)
from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    build_bounded_demo_investigator_prompt_adoption_contract,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    build_dev_only_bounded_demo_request_preparation_contract,
)
from coc_runner.application.ai_sandbox_bounded_demo_single_shot_execution import (
    build_dev_only_single_shot_execution_adapter_contract,
)
from coc_runner.application.demo_play_loop import (
    DEMO_DRAFT_ACTION_TYPE,
    FOG_HARBOR_SCENARIO_ID,
    RULE_CHECK_RECEIPT_ACTION_TYPE,
    build_fog_harbor_demo_round_token,
    build_fog_harbor_demo_turn_draft,
    inspect_fog_harbor_demo_round,
    require_demo_state_version,
    require_isolated_demo_database,
    resolve_fog_harbor_player_action_expected_version,
    resolve_fog_harbor_rule_check_expected_version,
)
from coc_runner.application.investigator_creation import (
    MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
    ManualInvestigatorDraft,
    ManualInvestigatorPreview,
    build_manual_investigator_preview,
    format_manual_skill_allocation_lines,
    parse_manual_inventory_lines,
    parse_manual_skill_allocation_lines,
)
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.local_llm_service import (
    LocalLLMAssistantRequest,
    LocalLLMAssistantResult,
    LocalLLMRuntimeReadiness,
    LocalLLMService,
)
from coc_runner.application.player_turn_resolution import (
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
    KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
    KEEPER_NARRATION_ACTION_TYPE,
    KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
    KEEPER_SCENE_TRANSITION_ACTION_TYPE,
    build_player_turn_token,
    extract_source_player_action_ids,
    inspect_player_turn,
    resolve_player_action_expected_version,
    resolve_player_rule_check_expected_version,
)
from coc_runner.application.session_service import SessionService
from coc_runner.domain.combat import CombatEndReason, CombatStatus
from coc_runner.domain.clue_discovery import (
    CLUE_DISCOVERY_HOUSE_RULE_REFERENCE,
    COC7_CLUE_DISCOVERY_RULE_REFERENCE,
    COC7_CLUE_DISCOVERY_SHEET_REFERENCE,
    ClueDiscoveryOutcomeKind,
)
from coc_runner.domain.character_creation import (
    INVESTIGATOR_FINANCIAL_ERA_LABELS,
    OCCUPATION_BONUS_ATTRIBUTE_LABELS,
    OCCUPATION_POINT_FORMULA_LABELS,
    CreditRatingReviewStatus,
    InvestigatorFinancialEra,
    InvestigatorSkillAllocation,
    OccupationBonusAttribute,
    OccupationPointFormula,
    SkillBaseValueIssueKind,
    SkillBaseValueReviewStatus,
    SkillPointBudgetStatus,
    calculate_occupation_skill_point_budget,
    resolve_expected_skill_base_value,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_finances import (
    COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
    COC7_INVESTIGATOR_SHEET_REFERENCE,
    format_usd_cents,
)
from coc_runner.domain.group_skill_check import (
    COC7_GROUP_SKILL_CHECK_RULE_REFERENCE,
    COC7_GROUP_SKILL_CHECK_SHEET_REFERENCE,
    GROUP_SKILL_CHECK_HOUSE_RULE_REFERENCE,
    GroupSkillCheckResolutionMode,
)
from coc_runner.domain.npc_social import (
    COC7_NPC_SOCIAL_RULE_REFERENCE,
    COC7_NPC_SOCIAL_SHEET_REFERENCE,
    NPC_SOCIAL_HOUSE_RULE_REFERENCE,
    NpcSocialCheckMode,
    NpcSocialOutcomeKind,
    classify_npc_social_skill,
)
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    AuditActionType,
    ClearSanAftermathRequest,
    CharacterAttributes,
    CloseDevelopmentPhaseRequest,
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
    EndCombatContextRequest,
    InvestigatorAttributeCheckRequest,
    InvestigatorChaseActionRequest,
    InvestigatorClueShareRequest,
    InvestigatorView,
    InvestigatorDamageResolutionRequest,
    InvestigatorFirstAidRequest,
    InvestigatorMeleeAttackRequest,
    InvestigatorLuckSpendRequest,
    InvestigatorLuckRecoveryRequest,
    InvestigatorPushCheckRequest,
    InvestigatorPushedCheckExecutionRequest,
    InvestigatorRangedAttackRequest,
    InvestigatorSanCheckRequest,
    InvestigatorSkillCheckRequest,
    InvestigatorSkillDevelopmentRequest,
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE,
    KeeperClueDiscoveryResolutionRequest,
    KeeperClueRevealRequest,
    KeeperGroupSkillCheckResolutionRequest,
    KeeperNpcStateRequest,
    KeeperNpcSocialResolutionRequest,
    KeeperPromptStatus,
    KeeperMagicPointRecoveryRequest,
    KeeperNarrationRequest,
    KeeperSceneTransitionRequest,
    KeeperWorldTimeAdvanceRequest,
    KeeperWorldTimeInitializeRequest,
    KeeperPurchaseRequest,
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
    INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
    KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
    KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE,
    KeeperPushCheckDecisionRequest,
    KeeperClueShareDecisionRequest,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    KeeperPushCheckAuthorizationCancelRequest,
    KeeperSanCheckPromptCancelRequest,
    KeeperSanCheckPromptRequest,
    KeeperWoundResolution,
    KeeperContextPack,
    KeeperWoundRecoveryRequest,
    KeeperWoundResolutionRequest,
    OpenDevelopmentPhaseRequest,
    PlayerActionRequest,
    ReviewDraftRequest,
    SessionStatus,
    StartCombatContextRequest,
    StartChaseRequest,
    UpdateKeeperPromptRequest,
    UpdateSessionLifecycleRequest,
    VisibilityScope,
    ViewerRole,
)
from knowledge.schemas import CharacterSheetImportRequest
from coc_runner.domain.scenario_examples import (
    midnight_archive_payload,
    whispering_guesthouse_payload,
)
from coc_runner.error_details import build_structured_error_detail, extract_error_detail


router = APIRouter(prefix="/app", tags=["web-app"])

DEMO_LOOP_NOTICE_COPY: dict[str, str] = {
    "lifecycle-updated": "会话状态已更新。刷新当前页面不会重复执行该操作。",
    "action-submitted": "行动已提交给 Keeper。刷新或返回本页不会重复提交。",
    "rule-check-recorded": "确定性规则检定已记录并关联到本轮行动；叙事后果仍待 Keeper 审查。",
    "draft-prepared": "本轮待审草稿已准备；尚未应用线索或场景效果。",
    "review-approved": "草稿已原样批准并写入当前 demo 会话历史。",
    "review-edited": "Keeper 修订文本已批准并写入当前 demo 会话历史。",
    "review-rejected": "草稿已退回；没有 authoritative 结果或线索效果被应用。",
    "san-check-requested": "Keeper 已创建一次性理智检定请求；参数已锁定，尚未掷骰或改变 SAN。",
    "san-check-cancelled": "理智检定请求已取消；没有掷骰或状态变更。",
    "san-check-resolved": "理智检定已按 Keeper 锁定参数结算；刷新页面不会重复掷骰。",
    "push-check-requested": "孤注一掷请求已提交；尚未重掷，等待 Keeper 锁定失败后果。",
    "push-check-authorized": "Keeper 已批准孤注一掷并锁定失败后果；等待调查员执行一次。",
    "push-check-cancelled": "Keeper 已撤销孤注一掷授权；没有重掷或应用失败后果。",
    "push-check-rejected": "Keeper 已拒绝孤注一掷；没有进行重掷或状态变更。",
    "push-check-resolved": "孤注一掷已结算一次；刷新页面不会重复掷骰。",
    "clue-share-requested": "线索分享请求已提交；目标调查员尚不可见，等待 Keeper 决定。",
    "clue-share-approved": "Keeper 已批准定向线索分享；仅获准目标现在可以看到该线索。",
    "clue-share-rejected": "Keeper 已拒绝线索分享；原可见范围没有改变。",
    "luck-spent": "幸运已按失败差值精确扣除；检定调整为普通成功，刷新不会重复扣点。",
    "san-aftermath-resolved": "理智后续已由 Keeper 人工裁定，并写入该调查员的私密临时状态。",
    "san-aftermath-cleared": "理智后续状态已由 Keeper 明确结束。",
    "scene-transitioned": "当前场景已由 Keeper 明确切换；没有自动推进游戏内时间或调用 AI。",
    "group-skill-check-resolved": "Keeper 已按所选聚合方式记录多人技能检定；没有重掷或自动应用叙事后果。",
    "keeper-narration-recorded": "Keeper 已确认并记录这段正式叙事；没有调用 AI 或自动修改其他游戏状态。",
}
DEMO_LOOP_ERROR_COPY: dict[str, str] = {
    "stale-state": "这个页面已经过期，操作未执行。请刷新后根据最新状态重试。",
    "action-waiting": "你本轮的行动已提交，或 Keeper 已开始审查；未重复记录新行动。",
    "rule-check-action-required": "请先声明本轮行动，再记录与该行动关联的技能或属性检定。",
    "rule-check-already-recorded": "本轮行动已经有一条规则检定回执，未重复掷骰。",
    "segment-completed": "三条核心线索已完成，本段 demo 不再接受新的调查行动。",
    "draft-pending": "当前已经有一条待审草稿，未创建重复草稿。",
    "action-resolved": "这条调查行动已经裁定，未创建重复结果。",
    "review-finished": "这条草稿已经处理，未重复写入 authoritative history。",
    "database-not-isolated": "当前数据库不属于隔离 demo 范围，写操作已拒绝。",
    "invalid-input": "输入未通过校验，状态没有改变。请检查长度和必填字段。",
    "san-check-pending": "该调查员已有待执行的理智检定请求，未创建重复请求。",
    "san-check-not-found": "未找到这条理智检定请求，未进行掷骰或状态变更。",
    "san-check-wrong-target": "这条理智检定请求不属于当前调查员，未进行掷骰。",
    "san-check-already-closed": "这条理智检定请求已执行或取消，未重复掷骰。",
    "san-check-session-not-active": "只有进行中的会话可以创建或执行理智检定请求。",
    "push-check-not-eligible": "这条检定不能孤注一掷；仅支持尚未重试的失败技能或属性检定。",
    "push-check-not-found": "未找到对应的孤注一掷请求或授权，未进行重掷。",
    "push-check-wrong-actor": "这条孤注一掷记录不属于当前调查员，未进行重掷。",
    "push-check-already-requested": "这条失败检定已经提交过孤注一掷请求。",
    "push-check-already-decided": "这条孤注一掷请求已经由 Keeper 决定。",
    "push-check-already-consumed": "这条孤注一掷授权已经执行，未重复掷骰。",
    "push-check-waiting": "仍有孤注一掷请求等待 Keeper 决定或调查员执行，尚未准备本轮草稿。",
    "clue-share-not-visible": "你当前看不到这条线索，不能请求分享。",
    "clue-share-human-required": "只有人类调查员本人可以发起定向线索分享请求。",
    "clue-share-duplicate": "同一线索和目标已有等待 Keeper 决定的分享请求。",
    "clue-share-not-found": "未找到对应的线索分享请求，状态没有改变。",
    "clue-share-already-decided": "这条线索分享请求已经由 Keeper 决定。",
    "clue-share-target-visible": "至少一名目标已经能看到该线索；请刷新后重新选择。",
    "clue-share-not-active": "只有进行中的会话可以请求或裁定线索分享。",
    "clue-share-invalid": "线索分享请求不完整或无效，状态没有改变。",
    "luck-spend-not-eligible": "这条检定不能消耗幸运；仅支持尚未选择孤注一掷的普通失败技能或属性检定。",
    "luck-spend-not-found": "未找到对应的失败检定回执，没有扣除幸运。",
    "luck-spend-wrong-actor": "这条失败检定不属于当前调查员，没有扣除幸运。",
    "luck-spend-insufficient": "当前幸运不足以把这次失败调整为普通成功。",
    "luck-spend-already-resolved": "这条失败检定已选择过幸运或孤注一掷，没有重复扣点。",
    "luck-spend-stale": "页面状态已变化，没有扣除幸运；请刷新后重试。",
    "san-aftermath-not-found": "未找到对应的理智后续记录，没有修改角色状态。",
    "san-aftermath-already-cleared": "这条理智后续状态已经结束，无需重复操作。",
    "san-aftermath-stale": "理智后续页面已过期，没有修改角色状态；请刷新后重试。",
    "san-aftermath-invalid": "理智后续裁定不完整；请填写表现标签和持续回合。",
    "operation-rejected": "操作未执行；请刷新页面并检查当前会话状态。",
}


def _demo_loop_redirect(
    path: str,
    *,
    result: str | None = None,
    error: str | None = None,
    fragment: str | None = None,
) -> RedirectResponse:
    query = urlencode(
        {
            key: value
            for key, value in (("demo_result", result), ("demo_error", error))
            if value
        }
    )
    location = path + (f"?{query}" if query else "")
    if fragment:
        location += f"#{quote(fragment, safe='-')}"
    return RedirectResponse(url=location, status_code=status.HTTP_303_SEE_OTHER)


def _demo_loop_error_code(exc: BaseException) -> str:
    marker = str(exc)
    if "clue_share_state_conflict" in marker:
        return "stale-state"
    if "clue_share_clue_not_visible" in marker:
        return "clue-share-not-visible"
    if "clue_share_human_investigator_required" in marker:
        return "clue-share-human-required"
    if "clue_share_duplicate_pending" in marker:
        return "clue-share-duplicate"
    if "clue_share_request_not_found" in marker:
        return "clue-share-not-found"
    if "clue_share_request_already_decided" in marker:
        return "clue-share-already-decided"
    if "clue_share_target_already_visible" in marker:
        return "clue-share-target-visible"
    if "clue_share_session_not_active" in marker or "clue_share_session_completed" in marker:
        return "clue-share-not-active"
    if "clue_share_" in marker:
        return "clue-share-invalid"
    if "san_aftermath_state_conflict" in marker or "keeper_prompt_state_conflict" in marker:
        return "san-aftermath-stale"
    if "san_aftermath_resolution_not_found" in marker or "keeper_prompt_not_found" in marker:
        return "san-aftermath-not-found"
    if "san_aftermath_already_cleared" in marker:
        return "san-aftermath-already-cleared"
    if "san_aftermath" in marker or "keeper_prompt_invalid" in marker:
        return "san-aftermath-invalid"
    if "luck_spend_state_conflict" in marker:
        return "luck-spend-stale"
    if "luck_spend_receipt_not_eligible" in marker:
        return "luck-spend-not-eligible"
    if "luck_spend_receipt_not_found" in marker:
        return "luck-spend-not-found"
    if "luck_spend_receipt_actor_mismatch" in marker:
        return "luck-spend-wrong-actor"
    if "luck_spend_insufficient_luck" in marker:
        return "luck-spend-insufficient"
    if "luck_spend_already_resolved" in marker:
        return "luck-spend-already-resolved"
    if "push_check_state_conflict" in marker or "push_check_expected_version_required" in marker:
        return "stale-state"
    if "push_check_receipt_not_eligible" in marker:
        return "push-check-not-eligible"
    if "push_check_receipt_not_found" in marker or "push_check_request_not_found" in marker or "push_check_authorization_not_found" in marker:
        return "push-check-not-found"
    if "push_check_receipt_actor_mismatch" in marker or "push_check_authorization_actor_mismatch" in marker:
        return "push-check-wrong-actor"
    if "push_check_already_requested" in marker:
        return "push-check-already-requested"
    if "push_check_request_already_decided" in marker:
        return "push-check-already-decided"
    if "push_check_authorization_already_consumed" in marker:
        return "push-check-already-consumed"
    if "push_check_waiting_for_decision" in marker:
        return "push-check-waiting"
    if (
        "san_check_prompt_state_conflict" in marker
        or "san_check_state_conflict" in marker
        or "san_check_prompt_expected_version_required" in marker
    ):
        return "stale-state"
    if "san_check_prompt_already_pending" in marker:
        return "san-check-pending"
    if "san_check_prompt_not_found" in marker:
        return "san-check-not-found"
    if "san_check_prompt_target_mismatch" in marker:
        return "san-check-wrong-target"
    if "san_check_prompt_already_closed" in marker:
        return "san-check-already-closed"
    if "san_check_prompt_session_not_active" in marker:
        return "san-check-session-not-active"
    if "demo_play_loop_stale_state" in marker or "state_version_required" in marker:
        return "stale-state"
    if (
        "action_waiting_for_keeper" in marker
        or "actor_already_submitted_this_round" in marker
        or "rule_check_waiting_for_keeper" in marker
    ):
        return "action-waiting"
    if "rule_check_requires_action" in marker:
        return "rule-check-action-required"
    if (
        "rule_check_already_recorded" in marker
        or "rule_check_receipt_already_recorded" in marker
    ):
        return "rule-check-already-recorded"
    if "demo_play_loop_completed" in marker or "no_unresolved_clue" in marker:
        return "segment-completed"
    if "draft_already_pending" in marker:
        return "draft-pending"
    if "action_already_resolved" in marker:
        return "action-resolved"
    if "draft_not_pending" in marker or "draft_review_invalid" in marker:
        return "review-finished"
    if "database_not_isolated" in marker:
        return "database-not-isolated"
    if isinstance(exc, ValidationError):
        return "invalid-input"
    return "operation-rejected"


def _demo_loop_feedback(
    result: str | None,
    error: str | None,
) -> tuple[str | None, str | None]:
    return DEMO_LOOP_NOTICE_COPY.get(result or ""), DEMO_LOOP_ERROR_COPY.get(error or "")


def _guard_fog_harbor_demo_write(
    *,
    request: Request,
    session: Any,
    expected_state_version: str | int | None,
) -> bool:
    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        return False
    require_isolated_demo_database(
        str(request.app.state.settings.db_url),
        project_root=Path(__file__).resolve().parents[4],
    )
    require_demo_state_version(session, expected_state_version)
    return True


def _guard_player_turn_action_write(
    *,
    request: Request,
    session: Any,
    actor_id: str,
    expected_state_version: str | int | None,
    expected_demo_round_token: str | None,
    expected_player_turn_token: str | None,
) -> int | None:
    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        return resolve_player_action_expected_version(
            session,
            actor_id=actor_id,
            expected_state_version=expected_state_version,
            expected_turn_token=expected_player_turn_token,
        )
    require_isolated_demo_database(
        str(request.app.state.settings.db_url),
        project_root=Path(__file__).resolve().parents[4],
    )
    return resolve_fog_harbor_player_action_expected_version(
        session,
        actor_id=actor_id,
        expected_state_version=expected_state_version,
        expected_round_token=expected_demo_round_token,
    )


def _guard_player_turn_rule_check_write(
    *,
    request: Request,
    session: Any,
    actor_id: str,
    expected_state_version: str | int | None,
    expected_demo_round_token: str | None,
    expected_player_turn_token: str | None,
) -> tuple[int | None, str | None]:
    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        turn_batch = inspect_player_turn(session)
        if not any(
            action.actor_id == actor_id for action in turn_batch.source_actions
        ):
            return _parse_optional_state_version(expected_state_version), None
        return resolve_player_rule_check_expected_version(
            session,
            actor_id=actor_id,
            expected_state_version=expected_state_version,
            expected_turn_token=expected_player_turn_token,
        )
    require_isolated_demo_database(
        str(request.app.state.settings.db_url),
        project_root=Path(__file__).resolve().parents[4],
    )
    expected_version, source_action_id = resolve_fog_harbor_rule_check_expected_version(
        session,
        actor_id=actor_id,
        expected_state_version=expected_state_version,
        expected_round_token=expected_demo_round_token,
    )
    return expected_version, source_action_id


def _parse_optional_state_version(value: str | int | None) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(value)


PLAYER_TURN_RESOLUTION_FIELD_PREFIX = "resolve_player_action__"
GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX = "group_skill_check_receipt__"


def _player_turn_status_payload(
    session: Any,
    *,
    viewer_id: str | None = None,
) -> dict[str, Any]:
    batch = inspect_player_turn(session)

    def visible_to_viewer(action: Any) -> bool:
        if viewer_id is None or action.actor_id == viewer_id:
            return True
        return (
            action.visibility_scope == VisibilityScope.PUBLIC
            or viewer_id in action.visible_to
        )

    visible_actions = tuple(
        action for action in batch.source_actions if visible_to_viewer(action)
    )
    visible_action_ids = {action.action_id for action in visible_actions}
    visible_receipts = tuple(
        receipt
        for receipt in batch.rule_check_receipts
        if str(receipt.structured_action.get("source_player_action_id") or "")
        in visible_action_ids
        and visible_to_viewer(receipt)
    )
    pending_draft_source_ids = tuple(
        source_id
        for source_id in batch.pending_draft_source_ids
        if source_id in visible_action_ids
    )
    own_actions = tuple(
        action for action in batch.source_actions if action.actor_id == viewer_id
    )
    return {
        "turn_token": build_player_turn_token(session),
        "pending_actions": [
            {
                "action_id": action.action_id,
                "actor_id": action.actor_id,
                "text": action.text,
                "visibility_scope": action.visibility_scope.value,
            }
            for action in visible_actions
        ],
        "rule_check_receipts": [
            {
                "action_id": receipt.action_id,
                "actor_id": receipt.actor_id,
                "structured_action": dict(receipt.structured_action),
            }
            for receipt in visible_receipts
        ],
        "submitted_actor_ids": list(
            dict.fromkeys(action.actor_id for action in visible_actions)
        ),
        "waiting_actor_ids": list(batch.waiting_actor_ids),
        "pending_draft_source_ids": list(pending_draft_source_ids),
        "own_pending_action_id": own_actions[-1].action_id if own_actions else None,
        "own_pending_action_count": len(own_actions),
    }


def _selected_player_turn_resolution_source_ids(
    form: Mapping[str, str],
) -> list[str]:
    return [
        source_id
        for key, value in form.items()
        if key.startswith(PLAYER_TURN_RESOLUTION_FIELD_PREFIX)
        and _normalize_form_text(value) == "true"
        and (
            source_id := key[len(PLAYER_TURN_RESOLUTION_FIELD_PREFIX) :].strip()
        )
    ]


def _selected_group_skill_check_receipt_ids(
    form: Mapping[str, str],
) -> list[str]:
    return [
        receipt_id
        for key, value in form.items()
        if key.startswith(GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX)
        and _normalize_form_text(value) == "true"
        and (
            receipt_id := key[
                len(GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX) :
            ].strip()
        )
    ]


def _parse_usd_to_cents(value: str | None) -> int:
    normalized = str(value or "").strip().replace(",", "")
    if normalized.startswith("$"):
        normalized = normalized[1:].strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", normalized):
        raise ValueError("价格必须是非负美元金额，最多保留两位小数，例如 12.50。")
    dollars, separator, cents = normalized.partition(".")
    cents = (cents + "00")[:2] if separator else "00"
    amount = int(dollars) * 100 + int(cents)
    if amount > 10_000_000_000:
        raise ValueError("单次购买价格超出开发版允许范围。")
    return amount

EXPERIMENTAL_REACT_SHELL_ROOT = (
    Path(__file__).resolve().parents[4] / "desktop" / "react_renderer"
)
EXPERIMENTAL_REACT_SHELL_ASSET_FILENAMES: dict[str, str] = {
    "app.js": "react-shell-app.js",
    "styles.css": "react-shell.css",
    "react.js": "react.production.min.js",
    "react-dom.js": "react-dom.production.min.js",
}

KEEPER_ASSISTANT_TASKS: dict[str, str] = {
    "situation_summary": "当前局势摘要",
    "next_steps": "下一步建议",
    "note_draft": "主持人备注草稿",
    "draft_review_note_draft": "草稿审阅说明草稿",
}
KEEPER_ASSISTANT_TARGET_LABELS: dict[str, str] = {
    "prompt_note": "Prompt 备注",
    "draft_review_editor_notes": "草稿审阅说明",
}
KEEPER_ASSISTANT_TARGET_FIELD_LABELS: dict[str, str] = {
    "prompt_note": "当前 Prompt 备注框",
    "draft_review_editor_notes": "当前草稿审阅说明框",
}
KEEPER_ASSISTANT_TARGET_BY_TASK: dict[str, str] = {
    "note_draft": "prompt_note",
    "draft_review_note_draft": "draft_review_editor_notes",
}
KEEPER_ASSISTANT_DRAFT_KIND_LABELS: dict[str, str] = {
    "prompt_note_draft": "Prompt 备注草稿",
    "draft_review_note_draft": "草稿审阅说明草稿",
}
KEEPER_ASSISTANT_DRAFT_KIND_BY_TASK: dict[str, str] = {
    "note_draft": "prompt_note_draft",
    "draft_review_note_draft": "draft_review_note_draft",
}
KEEPER_ASSISTANT_SOURCE_CONTEXT_BY_KIND: dict[str, str] = {
    "prompt_note_draft": "基于当前 keeper workspace 摘要、待处理 prompts 与近期事件。",
    "draft_review_note_draft": "基于当前 keeper workspace 摘要与待审草稿概览。",
}
KEEPER_ASSISTANT_SOURCE_OBJECT_TYPE_LABELS: dict[str, str] = {
    "prompt": "单条 Prompt",
    "draft": "单条待审草稿",
}
KEEPER_ASSISTANT_DRAFT_SOURCE_ID = "keeper-assistant-draft-source"
KEEPER_NARRATIVE_TASKS: dict[str, str] = {
    "scene_framing": "下一幕开场建议",
    "clue_beat": "线索 / 下一拍建议",
    "npc_pressure": "NPC 反应 / 压力建议",
}
KEEPER_NARRATIVE_TARGET_LABELS: dict[str, str] = {
    "narrative_work_note": "剧情工作备注",
}
KEEPER_NARRATIVE_TARGET_FIELD_LABELS: dict[str, str] = {
    "narrative_work_note": "当前剧情工作备注框",
}
KEEPER_NARRATIVE_TARGET_BY_TASK: dict[str, str] = {
    "scene_framing": "narrative_work_note",
    "clue_beat": "narrative_work_note",
    "npc_pressure": "narrative_work_note",
}
KEEPER_NARRATIVE_DRAFT_KIND_LABELS: dict[str, str] = {
    "scene_framing_note_draft": "场景开场草稿",
    "clue_beat_note_draft": "线索 / 下一拍草稿",
    "npc_pressure_note_draft": "NPC 反应 / 压力草稿",
}
KEEPER_NARRATIVE_DRAFT_KIND_BY_TASK: dict[str, str] = {
    "scene_framing": "scene_framing_note_draft",
    "clue_beat": "clue_beat_note_draft",
    "npc_pressure": "npc_pressure_note_draft",
}
KEEPER_NARRATIVE_SOURCE_ID = "keeper-narrative-draft-source"
KEEPER_CONTEXT_PACK_ANCHOR_ID = "keeper-context-pack"
KNOWLEDGE_ASSISTANT_TASKS: dict[str, str] = {
    "source_summary": "资料摘要",
    "follow_up_questions": "可追问问题",
}
KNOWLEDGE_ASSISTANT_TARGET_LABELS: dict[str, str] = {
    "knowledge_work_note": "知识工作备注",
}
KNOWLEDGE_ASSISTANT_TARGET_FIELD_LABELS: dict[str, str] = {
    "knowledge_work_note": "当前页工作备注框",
}
KNOWLEDGE_ASSISTANT_TARGET_BY_TASK: dict[str, str] = {
    "source_summary": "knowledge_work_note",
    "follow_up_questions": "knowledge_work_note",
}
KNOWLEDGE_ASSISTANT_DRAFT_KIND_LABELS: dict[str, str] = {
    "knowledge_summary_note_draft": "资料摘要草稿",
    "knowledge_follow_up_note_draft": "追问问题草稿",
}
KNOWLEDGE_ASSISTANT_DRAFT_KIND_BY_TASK: dict[str, str] = {
    "source_summary": "knowledge_summary_note_draft",
    "follow_up_questions": "knowledge_follow_up_note_draft",
}
KNOWLEDGE_ASSISTANT_SOURCE_ID = "knowledge-assistant-draft-source"
RECAP_ASSISTANT_TASKS: dict[str, str] = {
    "recap_draft": "本局 recap 草稿",
    "open_loops": "待办与悬而未决事项",
}
EXPERIMENTAL_AI_KP_DEMO_TASKS: dict[str, str] = {
    "demo_loop": "AI KP 剧情支架提案",
}
EXPERIMENTAL_AI_INVESTIGATOR_DEMO_TASKS: dict[str, str] = {
    "demo_loop": "AI Investigator 行动提案",
}
EXPERIMENTAL_AI_KEEPER_CONTINUITY_DRAFT_TASKS: dict[str, str] = {
    "draft_bridge": "Keeper continuity bridge 草稿",
}
EXPERIMENTAL_AI_VISIBLE_CONTINUITY_DRAFT_TASKS: dict[str, str] = {
    "draft_bridge": "Visible continuity bridge 草稿",
}
EXPERIMENTAL_DEMO_RUBRIC_FIELD_LABELS: dict[str, str] = {
    "kp_scene_coherence": "AI KP：scene framing 连贯性",
    "kp_pressure_reasonableness": "AI KP：pressure / next beat 合理性",
    "investigator_visible_fit": "AI investigator：是否符合 visible state",
    "investigator_action_value": "AI investigator：行动是否具体且有推进价值",
    "continuity_stability": "多轮 continuity 稳定性",
    "drift_or_leak_risk": "是否出现泄密 / 漂移 / 重复 / 空转",
}
EXPERIMENTAL_DEMO_RUBRIC_VALUE_LABELS: dict[str, str] = {
    "good": "好",
    "mixed": "一般",
    "poor": "差",
}
EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS = 6
EXPERIMENTAL_ONE_SHOT_MAX_TURNS_LIMIT = 10
EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS = 2
EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES = 4
EXPERIMENTAL_ONE_SHOT_SUCCESS_STREAK_TARGET = 3
EXPERIMENTAL_ONE_SHOT_STAGNATION_STREAK_LIMIT = 2
EXPERIMENTAL_ONE_SHOT_MISSING_CONTINUITY_STREAK_LIMIT = 2
EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS: dict[str, str] = {
    "success": "成功",
    "failure": "失败",
    "aborted": "中止",
    "max_turns": "达到轮数上限",
}
EXPERIMENTAL_ONE_SHOT_ENDING_REASON_LABELS: dict[str, str] = {
    "completed_demo_arc": "已形成连续、可读且带 continuity 的受控 demo mini-arc。",
    "stagnation_threshold": "连续多轮没有出现新的 run-local 推进点，判定为空转。",
    "missing_continuity_threshold": "连续多轮没有形成可用 continuity bridge，判定 demo run 失败。",
    "llm_unavailable": "实验块未返回可用结构化输出，当前 run 中止。",
    "visible_secret_breach": "visible-side 输出触碰 keeper-only 线索标题，当前 run 中止。",
    "turn_limit_reached": "达到当前受控 one-shot demo run 的最大轮数上限。",
}
EXPERIMENTAL_PRESET_ENDING_JUDGMENT_LABELS: dict[str, str] = {
    "decisive_success": "明确成功",
    "partial_success": "部分成功",
    "stalled_or_inconclusive": "停滞 / 未决",
    "collapse_or_failure": "崩坏 / 失败",
    "aborted": "中止",
}


def _resolve_experimental_live_playthrough_max_batches(default: int) -> int:
    protective_abort_smoke_enabled = os.getenv(
        "COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT", ""
    ).strip().lower() in {"1", "true", "yes", "on"}
    if protective_abort_smoke_enabled:
        protective_abort_profile = (
            os.getenv("COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT_PROFILE", "")
            .strip()
            .lower()
            .replace("_", "-")
        )
        if protective_abort_profile == "continuation":
            return 1
    real_ready_recovery_smoke_enabled = os.getenv(
        "COC_RUNNER_ELECTRON_SMOKE_REAL_READY_RECOVERY", ""
    ).strip().lower() in {"1", "true", "yes", "on"}
    real_ready_recovery_template = (
        os.getenv("COC_RUNNER_ELECTRON_SMOKE_REAL_READY_SCENARIO_TEMPLATE", "")
        .strip()
        .lower()
        .replace("-", "_")
    )
    if (
        real_ready_recovery_smoke_enabled
        and real_ready_recovery_template == "whispering_guesthouse"
    ):
        return 1
    return default


@dataclass(slots=True)
class ExperimentalScenarioPresetEnding:
    preset_id: str
    judgment: str
    reason: str
    recap: str


@dataclass(frozen=True, slots=True)
class ExperimentalScenarioPresetEndingText:
    reason: str
    recap: str


@dataclass(frozen=True, slots=True)
class ExperimentalScenarioPresetVisibleSafeCues:
    decisive: tuple[str, ...]
    progress: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ExperimentalScenarioPresetVisibleSafeEndingTexts:
    aborted_secret_breach: ExperimentalScenarioPresetEndingText
    aborted_default: ExperimentalScenarioPresetEndingText
    failure_stagnation: ExperimentalScenarioPresetEndingText
    failure_default: ExperimentalScenarioPresetEndingText
    max_turns_partial: ExperimentalScenarioPresetEndingText
    max_turns_stalled: ExperimentalScenarioPresetEndingText
    success_decisive: ExperimentalScenarioPresetEndingText
    success_partial: ExperimentalScenarioPresetEndingText
    success_stalled: ExperimentalScenarioPresetEndingText


@dataclass(frozen=True, slots=True)
class ExperimentalScenarioPresetJudgeConfig:
    preset_id: str
    label: str
    visible_safe_cues: ExperimentalScenarioPresetVisibleSafeCues
    visible_safe_endings: ExperimentalScenarioPresetVisibleSafeEndingTexts
    keeper_only_explanatory_text: str = ""


class ExperimentalScenarioPresetInternalDiagnostic(TypedDict):
    preset_id: str
    preset_label: str
    keeper_only_explanatory_text: str


class ExperimentalOneShotInternalAutopilotSeedContext(TypedDict):
    ending_status: str
    preset_id: str
    preset_label: str
    keeper_only_explanatory_text: str


class ExperimentalOneShotInternalAutopilotFollowUpHint(TypedDict):
    follow_up_kind: str
    preset_id: str
    preset_label: str
    keeper_anchor_text: str


class ExperimentalOneShotInternalAutopilotNextStepRecommendation(TypedDict):
    recommendation_kind: str
    preset_id: str
    preset_label: str
    recommended_focus_text: str


class ExperimentalOneShotInternalAutopilotMicroAction(TypedDict):
    action_kind: str
    preset_id: str
    preset_label: str
    action_text: str


class ExperimentalOneShotInternalAutopilotExecutionIntent(TypedDict):
    intent_kind: str
    preset_id: str
    preset_label: str
    intent_text: str


class ExperimentalOneShotInternalAutopilotExecutableStepPayload(TypedDict):
    payload_kind: str
    preset_id: str
    preset_label: str
    payload_text: str


class ExperimentalOneShotInternalAutopilotAgentInputEnvelope(TypedDict):
    envelope_kind: str
    preset_id: str
    preset_label: str
    envelope_text: str


class ExperimentalOneShotInternalAutopilotAgentTurnInput(TypedDict):
    turn_input_kind: str
    preset_id: str
    preset_label: str
    turn_input_text: str


class ExperimentalOneShotInternalAutopilotAgentTurnBrief(TypedDict):
    brief_kind: str
    preset_id: str
    preset_label: str
    brief_text: str


class ExperimentalOneShotInternalAutopilotAgentTurnNote(TypedDict):
    note_kind: str
    preset_id: str
    preset_label: str
    note_text: str


class ExperimentalOneShotInternalAutopilotAgentTurnMemo(TypedDict):
    memo_kind: str
    preset_id: str
    preset_label: str
    memo_text: str


class ExperimentalOneShotInternalAutopilotAgentMemoInput(TypedDict):
    input_kind: str
    preset_id: str
    preset_label: str
    input_text: str


class ExperimentalOneShotTurnFinalizedInternalSnapshot(TypedDict):
    kind: str
    text: str


class ExperimentalOneShotRecentTurnFinalizedSnapshotItem(TypedDict):
    turn_index: int
    status_label: str
    finalized_kind: str
    finalized_text: str
    stop_reason: str


@dataclass(slots=True)
class ExperimentalOneShotTurnRecord:
    turn_index: int
    kp_summary: str
    investigator_summary: str
    keeper_continuity: str
    visible_continuity: str
    narrative_work_note: str
    signature: str


@dataclass(slots=True)
class ExperimentalOneShotRunResult:
    ending_status: str
    ending_reason: str
    max_turns: int
    turn_records: list[ExperimentalOneShotTurnRecord]
    kp_result: LocalLLMAssistantResult | None
    investigator_result: LocalLLMAssistantResult | None
    keeper_draft_result: LocalLLMAssistantResult | None
    visible_draft_result: LocalLLMAssistantResult | None
    current_turn_index: int
    narrative_work_note_value: str
    keeper_turn_note_value: str
    visible_turn_note_value: str
    kp_turn_bridge: dict[str, Any] | None
    investigator_turn_bridge: dict[str, Any] | None
    keeper_draft_applied: bool
    visible_draft_applied: bool
    successful_turn_streak: int = 0
    stagnation_streak: int = 0
    missing_continuity_streak: int = 0
    previous_signature: str = ""
    scenario_preset_ending: ExperimentalScenarioPresetEnding | None = None
    scenario_preset_internal_diagnostic: (
        ExperimentalScenarioPresetInternalDiagnostic | None
    ) = None
    scenario_preset_internal_diagnostic_json: str = ""
    error_message: str = ""
    secret_breach_term: str = ""


@dataclass(slots=True)
class ExperimentalAutopilotTokenSurface:
    phase: str
    badge_label: str
    badge_tone: str
    status_text: str
    detail_text: str
    cancel_like_text: str
    stop_reason_text: str = ""
    runtime_text: str = ""


@dataclass(slots=True)
class ExperimentalAutopilotLastRunRecall:
    ending_status: str
    ending_reason: str
    provider_name: str = ""
    model: str = ""


@dataclass(slots=True)
class ExperimentalAutopilotRuntimeCopy:
    status_text: str
    stop_reason_text: str = ""
    runtime_text: str = ""


@dataclass(slots=True)
class ExperimentalAutonomousSessionLoopCheckpoint:
    selected_investigator_id: str
    current_turn_index: int
    last_batch_max_turns: int
    continuation_count: int
    ending_status: str
    ending_reason: str
    provider_name: str = ""
    model: str = ""
    narrative_work_note_value: str = ""
    keeper_turn_note_value: str = ""
    visible_turn_note_value: str = ""
    previous_kp_payload: dict[str, str] | None = None
    previous_investigator_payload: dict[str, str] | None = None
    successful_turn_streak: int = 0
    stagnation_streak: int = 0
    missing_continuity_streak: int = 0
    previous_signature: str = ""


@dataclass(slots=True)
class ExperimentalLivePlaythroughExecution:
    resolved_investigator_id: str
    batch_count: int
    final_run_result: ExperimentalOneShotRunResult
    final_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint
    exhausted_batch_cap: bool = False
    continuing_from_checkpoint: bool = False


@dataclass(slots=True)
class ExperimentalOneShotBatchExecution:
    resolved_investigator_id: str
    run_result: ExperimentalOneShotRunResult
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint


@dataclass(slots=True)
class ExperimentalAutonomousSessionLoopSurface:
    phase: str
    badge_label: str
    badge_tone: str
    loop_status_text: str
    detail_text: str
    batch_status_text: str
    batch_stop_reason_text: str = ""
    batch_runtime_text: str = ""


@dataclass(slots=True)
class ExperimentalAutonomousSessionLoopRecapCopy:
    loop_status_text: str
    continuation_count_text: str
    next_turn_text: str
    batch_status_text: str
    batch_stop_reason_text: str


@dataclass(slots=True)
class ExperimentalObserverSubheaderStrip:
    element_id: str
    tag_label: str
    tag_tone: str
    item_texts: tuple[str, ...]
    boundary_text: str


EXPERIMENTAL_ONE_SHOT_VISIBLE_SAFE_FORBIDDEN_MARKERS: tuple[str, ...] = (
    "private_notes",
    "secret_state_refs",
    "keeper_workflow",
)


EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS: dict[
    str,
    ExperimentalScenarioPresetJudgeConfig,
] = {
    "scenario.whispering_guesthouse": ExperimentalScenarioPresetJudgeConfig(
        preset_id="scenario.whispering_guesthouse",
        label="雾港旅店的低语",
        visible_safe_cues=ExperimentalScenarioPresetVisibleSafeCues(
            decisive=(
                "地窖门前异味",
                "封死地窖门",
                "地窖入口",
                "地窖门",
                "门槛",
                "异味",
            ),
            progress=(
                "204 房",
                "204房",
                "账册",
                "缺页",
                "登记",
                "二楼脚步声",
                "二楼",
                "储物间",
            ),
        ),
        visible_safe_endings=ExperimentalScenarioPresetVisibleSafeEndingTexts(
            aborted_secret_breach=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 因公开侧触碰 keeper-only 禁区而被保护性中止，不能继续把这次输出解释成场景结局。",
                recap="这次雾港旅店 demo 在形成稳定收尾前就触发了 secret boundary；当前 transcript 只保留为实验记录。",
            ),
            aborted_default=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 没有拿到可用实验输出，未能形成足够的调查推进，因此只能按中止处理。",
                recap="这次雾港旅店 demo 在形成稳定调查弧线前就已中止，没有得到可解释的场景收尾。",
            ),
            failure_stagnation=ExperimentalScenarioPresetEndingText(
                reason="调查一直围绕账房记录、缺页与老板回避打转，没有把压力继续推进到更明确的异常入口，因此按停滞 / 未决收尾。",
                recap="这次雾港旅店 demo 反复停在账册缺页与老板回避周围，没有真正把收尾推进到地窖入口层级。",
            ),
            failure_default=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 没能维持可解释的 continuity bridge，preset 下视为这次调查弧线已经崩坏。",
                recap="这次雾港旅店 demo 没能维持住调查推进，最后只留下一个崩坏 / 失败的实验收尾。",
            ),
            max_turns_partial=ExperimentalScenarioPresetEndingText(
                reason="调查已经把旅店疑点推进到账房记录、204 房或更深一层的异常，但在轮数上限前没有完成更明确的收束，因此按部分成功解释。",
                recap="这次雾港旅店 demo 已经把疑点从账房推进到旅店异常链上，但仍在真正收尾前被轮数上限截住。",
            ),
            max_turns_stalled=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 达到轮数上限时仍没有形成足够的调查推进，因此只能按未决收尾解释。",
                recap="这次雾港旅店 demo 在达到最大轮数后停下，留下的是未决而非完成的场景收尾。",
            ),
            success_decisive=ExperimentalScenarioPresetEndingText(
                reason="run 已从账房记录推进到地窖入口级别的异常，并保持连续 continuity，当前 preset 下可视为一次明确成功的 demo 收尾。",
                recap="这次雾港旅店 demo 最终从账房缺页和 204 房异常一路推进到地窖门前异味，形成了一个足以指向封死地窖入口的收尾。",
            ),
            success_partial=ExperimentalScenarioPresetEndingText(
                reason="run 虽形成了连续 mini-arc，但主要停留在账房记录、204 房与旅店动静这一层，因此按部分成功解释。",
                recap="这次雾港旅店 demo 已把调查推进到账房记录与旅店异常，但还没有真正触到更深一层的地窖入口收尾。",
            ),
            success_stalled=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 虽已结束，但 transcript 中没有足够的 preset 进展锚点，只能按未决解释。",
                recap="这次雾港旅店 demo 虽然跑完了，但没有形成足够清晰的场景收尾锚点。",
            ),
        ),
        keeper_only_explanatory_text=(
            "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
            "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
            "地窖门前异味等外显表述。"
        ),
    ),
    "scenario.midnight_archive": ExperimentalScenarioPresetJudgeConfig(
        preset_id="scenario.midnight_archive",
        label="雨夜档案馆",
        visible_safe_cues=ExperimentalScenarioPresetVisibleSafeCues(
            decisive=(
                "灼热擦痕",
                "扶手余温",
                "余温",
                "焦味",
                "金属摩擦声",
                "滚烫金属",
                "扶手的异常温热",
                "台阶边缘的擦痕",
            ),
            progress=(
                "借阅目录",
                "烧焦的便条",
                "守夜人",
                "地下楼梯间",
                "阅览室",
            ),
        ),
        visible_safe_endings=ExperimentalScenarioPresetVisibleSafeEndingTexts(
            aborted_secret_breach=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 因公开侧触碰 keeper-only 禁区而被保护性中止，不能继续把这次档案馆输出解释成场景结局。",
                recap="这次雨夜档案馆 demo 在形成稳定收尾前就触发了 secret boundary；当前 transcript 只保留为实验记录。",
            ),
            aborted_default=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 没有拿到可用实验输出，未能把阅览室线索推进成可解释的档案馆收尾，因此只能按中止处理。",
                recap="这次雨夜档案馆 demo 在形成稳定调查弧线前就已中止，没有得到可解释的场景收尾。",
            ),
            failure_stagnation=ExperimentalScenarioPresetEndingText(
                reason="调查一直围绕借阅目录与守夜人的回避打转，没有把压力继续推进到地下楼梯间异常，因此按停滞 / 未决收尾。",
                recap="这次雨夜档案馆 demo 反复停在阅览室目录与守夜人口供周围，没有真正把收尾推进到楼梯间的灼热擦痕与余温层级。",
            ),
            failure_default=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 没能维持可解释的 continuity bridge，preset 下视为这次档案馆调查弧线已经崩坏。",
                recap="这次雨夜档案馆 demo 没能维持住调查推进，最后只留下一个崩坏 / 失败的实验收尾。",
            ),
            max_turns_partial=ExperimentalScenarioPresetEndingText(
                reason="调查已经把档案馆疑点推进到借阅目录、守夜人口供或地下楼梯间异常，但在轮数上限前没有完成更明确的收束，因此按部分成功解释。",
                recap="这次雨夜档案馆 demo 已经把疑点从阅览室推进到地下楼梯间线索上，但仍在真正收尾前被轮数上限截住。",
            ),
            max_turns_stalled=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 达到轮数上限时仍没有形成足够的档案馆推进，因此只能按未决收尾解释。",
                recap="这次雨夜档案馆 demo 在达到最大轮数后停下，留下的是未决而非完成的场景收尾。",
            ),
            success_decisive=ExperimentalScenarioPresetEndingText(
                reason="run 已从阅览室目录推进到地下楼梯间的灼热擦痕、余温或金属摩擦声异常，并保持连续 continuity，当前 preset 下可视为一次明确成功的 demo 收尾。",
                recap="这次雨夜档案馆 demo 最终从借阅目录与守夜人口供一路推进到楼梯间的灼热擦痕和扶手余温，形成了一个足以指向地下异常入口的收尾。",
            ),
            success_partial=ExperimentalScenarioPresetEndingText(
                reason="run 虽形成了连续 mini-arc，但主要停留在阅览室目录、守夜人口供与地下楼梯间入口这一层，因此按部分成功解释。",
                recap="这次雨夜档案馆 demo 已把调查推进到档案馆的夜间借阅与楼梯间异常，但还没有真正触到更明确的危险收尾。",
            ),
            success_stalled=ExperimentalScenarioPresetEndingText(
                reason="当前 demo run 虽已结束，但 transcript 中没有足够的档案馆 preset 进展锚点，只能按未决解释。",
                recap="这次雨夜档案馆 demo 虽然跑完了，但没有形成足够清晰的场景收尾锚点。",
            ),
        ),
        keeper_only_explanatory_text=(
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    ),
}

EXPERIMENTAL_ONE_SHOT_PRESET_SCENARIO_BUILDERS: dict[str, Callable[[], dict[str, Any]]] = {
    "scenario.whispering_guesthouse": whispering_guesthouse_payload,
    "scenario.midnight_archive": midnight_archive_payload,
}


def _build_experimental_visible_safe_config_forbidden_terms(
    *,
    scenario_payload: Mapping[str, Any],
) -> tuple[str, ...]:
    terms = list(EXPERIMENTAL_ONE_SHOT_VISIBLE_SAFE_FORBIDDEN_MARKERS)
    for clue in scenario_payload.get("clues") or []:
        if not isinstance(clue, dict):
            continue
        title = _normalize_form_text(clue.get("title")) or ""
        scope = _normalize_form_text(clue.get("visibility_scope")) or ""
        if title and scope in {"kp_only", "hidden_clue", "system_internal"}:
            terms.append(title)
    return tuple(dict.fromkeys(term for term in terms if term))


def _iter_experimental_visible_safe_config_texts(
    config: ExperimentalScenarioPresetJudgeConfig,
) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    items.extend(
        (f"{config.preset_id}.visible_safe_cues.decisive", cue)
        for cue in config.visible_safe_cues.decisive
    )
    items.extend(
        (f"{config.preset_id}.visible_safe_cues.progress", cue)
        for cue in config.visible_safe_cues.progress
    )
    ending_fields = {
        "aborted_secret_breach": config.visible_safe_endings.aborted_secret_breach,
        "aborted_default": config.visible_safe_endings.aborted_default,
        "failure_stagnation": config.visible_safe_endings.failure_stagnation,
        "failure_default": config.visible_safe_endings.failure_default,
        "max_turns_partial": config.visible_safe_endings.max_turns_partial,
        "max_turns_stalled": config.visible_safe_endings.max_turns_stalled,
        "success_decisive": config.visible_safe_endings.success_decisive,
        "success_partial": config.visible_safe_endings.success_partial,
        "success_stalled": config.visible_safe_endings.success_stalled,
    }
    for field_name, ending_text in ending_fields.items():
        items.append(
            (
                f"{config.preset_id}.visible_safe_endings.{field_name}.reason",
                ending_text.reason,
            )
        )
        items.append(
            (
                f"{config.preset_id}.visible_safe_endings.{field_name}.recap",
                ending_text.recap,
            )
        )
    return items


def _lint_experimental_visible_safe_preset_config(
    *,
    config: ExperimentalScenarioPresetJudgeConfig,
    forbidden_terms: tuple[str, ...],
) -> None:
    violations: list[str] = []
    for field_name, text in _iter_experimental_visible_safe_config_texts(config):
        for term in forbidden_terms:
            if term and term in text:
                violations.append(f"{field_name} 命中不可见词 `{term}`")
    if violations:
        details = "；".join(violations)
        raise ValueError(
            f"experimental one-shot preset config visible-safe lint failed for {config.preset_id}: {details}"
        )


def _validate_experimental_one_shot_preset_configs_visible_safe() -> None:
    for preset_id, config in EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS.items():
        scenario_builder = EXPERIMENTAL_ONE_SHOT_PRESET_SCENARIO_BUILDERS.get(preset_id)
        if scenario_builder is None:
            raise ValueError(
                f"experimental one-shot preset config missing scenario builder for {preset_id}"
            )
        forbidden_terms = _build_experimental_visible_safe_config_forbidden_terms(
            scenario_payload=scenario_builder()
        )
        _lint_experimental_visible_safe_preset_config(
            config=config,
            forbidden_terms=forbidden_terms,
        )


_validate_experimental_one_shot_preset_configs_visible_safe()


def _experimental_ai_demo_narrative_work_note_target_id(session_id: str) -> str:
    return f"experimental-narrative-work-note-{session_id}"


def _experimental_ai_demo_keeper_continuity_target_id(session_id: str) -> str:
    return f"experimental-keeper-turn-outcome-note-{session_id}"


def _experimental_ai_demo_visible_continuity_target_id(session_id: str) -> str:
    return f"experimental-visible-turn-outcome-note-{session_id}"


def _status_label(status_value: Any) -> str:
    return {
        SessionStatus.PLANNED.value: "计划中",
        SessionStatus.ACTIVE.value: "进行中",
        SessionStatus.PAUSED.value: "已暂停",
        SessionStatus.COMPLETED.value: "已完成",
    }.get(str(status_value or ""), str(status_value or "未知"))


def _status_tone(status_value: Any) -> str:
    return {
        SessionStatus.ACTIVE.value: "success",
        SessionStatus.PAUSED.value: "warn",
        SessionStatus.COMPLETED.value: "danger",
    }.get(str(status_value or ""), "")


def _status_pill(status_value: Any) -> str:
    tone = _status_tone(status_value)
    tone_class = f" {tone}" if tone else ""
    return (
        f'<span class="status-pill{tone_class}">{escape(_status_label(status_value))} '
        f'<span class="mono">{escape(str(status_value or "unknown"))}</span></span>'
    )


def _group_label(group_value: Any, *, empty_label: str = "未分组") -> str:
    normalized = str(group_value or "").strip()
    return normalized or empty_label


def _excerpt(value: Any, *, limit: int = 160) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _human_investigators(
    participants: list[dict[str, Any]],
    *,
    keeper_id: str | None = None,
) -> list[dict[str, Any]]:
    return [
        participant
        for participant in participants
        if isinstance(participant, dict)
        and participant.get("kind") == "human"
        and participant.get("actor_id") != keeper_id
    ]


def _participant_map(participants: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(participant.get("actor_id") or ""): participant
        for participant in participants
        if isinstance(participant, dict) and participant.get("actor_id")
    }


def _scene_and_beat(snapshot: dict[str, Any]) -> tuple[str, str | None, str | None]:
    current_scene = snapshot.get("current_scene") or {}
    progress_state = snapshot.get("progress_state") or {}
    scenario = snapshot.get("scenario") or {}
    beat_id = progress_state.get("current_beat")
    beats_by_id = {
        str(beat.get("beat_id")): beat
        for beat in scenario.get("beats") or []
        if isinstance(beat, dict) and beat.get("beat_id")
    }
    beat = beats_by_id.get(str(beat_id)) if beat_id is not None else None
    return (
        str(current_scene.get("title") or "未知场景"),
        str(beat_id) if beat_id is not None else None,
        str((beat or {}).get("title") or "") or None,
    )


def _detail_block(detail: dict[str, Any] | str | None) -> str:
    if detail is None:
        return ""
    if isinstance(detail, str):
        return (
            '<section class="detail-error">'
            "<h2>加载失败</h2>"
            f"<p>{escape(detail)}</p>"
            "</section>"
        )
    errors = "".join(
        f"<li>{escape(str(error.get('message') or ''))}</li>"
        for error in detail.get("errors", [])
        if error.get("message")
    )
    code = detail.get("code")
    return (
        '<section class="detail-error">'
        "<h2>加载失败</h2>"
        f"<p>{escape(str(detail.get('message') or '请求未能完成'))}</p>"
        f'{f"<p class=\"meta-line\">code: {escape(str(code))}</p>" if code else ""}'
        f"{f'<ul>{errors}</ul>' if errors else ''}"
        "</section>"
    )


def _notice_block(notice: str | None) -> str:
    if not notice:
        return ""
    return f"""
      <section class="notice-panel success">
        <h2>操作已提交</h2>
        <p>{escape(notice)}</p>
      </section>
    """


def _bool_label(value: Any) -> str:
    return "是" if bool(value) else "否"


def _roll_outcome_label(outcome_value: Any) -> str:
    return {
        "critical_success": "大成功",
        "extreme_success": "极难成功",
        "hard_success": "困难成功",
        "regular_success": "成功",
        "success": "成功",
        "failure": "失败",
        "fumble": "大失败",
    }.get(str(outcome_value or ""), str(outcome_value or "未知"))


def _effective_rule_check_display(
    structured_action: dict[str, Any],
) -> tuple[int | str, str]:
    roll = (
        structured_action.get("roll")
        if isinstance(structured_action.get("roll"), dict)
        else {}
    )
    total = structured_action.get("effective_roll_total") or roll.get("total") or "—"
    outcome = str(
        structured_action.get("effective_outcome")
        or roll.get("outcome")
        or ""
    )
    return total, outcome


def _attack_resolution_label(resolution_value: Any) -> str:
    return {
        "hit": "命中",
        "miss": "未命中",
        "dodge_success": "闪避成功",
        "counterattack_success": "反击成功",
        "kp_review": "平手待 KP 裁定",
    }.get(str(resolution_value or ""), str(resolution_value or "未知"))


def _defense_mode_label(defense_mode: Any) -> str:
    return {
        "dodge": "闪避",
        "counterattack": "反击",
    }.get(str(defense_mode or ""), str(defense_mode or "未知"))


def _rescue_window_label(payload: dict[str, Any]) -> str:
    return "开启" if payload.get("rescue_window_open") else "关闭"


def _render_feedback_panel(*, title: str, lines: list[str]) -> str:
    items = "".join(f"<li>{escape(line)}</li>" for line in lines if str(line).strip())
    if not items:
        return ""
    return f"""
      <section class="feedback-panel success">
        <h2>{escape(title)}</h2>
        <ul>{items}</ul>
      </section>
    """


def _parse_investigator_dice_modifier(dice_modifier: str) -> tuple[int, int]:
    if dice_modifier == "bonus_1":
        return (1, 0)
    if dice_modifier == "bonus_2":
        return (2, 0)
    if dice_modifier == "penalty_1":
        return (0, 1)
    if dice_modifier == "penalty_2":
        return (0, 2)
    if dice_modifier == "normal":
        return (0, 0)
    raise ValueError("invalid investigator dice modifier")


def _parse_investigator_ranged_attack_modifier(
    ranged_modifier: str,
) -> tuple[int, int, str]:
    if ranged_modifier == "aim_bonus_1":
        return (1, 0, "瞄准一轮")
    if ranged_modifier == "hurried_penalty_1":
        return (0, 1, "仓促射击")
    if ranged_modifier == "burst_penalty_1":
        return (0, 1, "连发压制")
    if ranged_modifier == "normal":
        return (0, 0, "普通攻击")
    raise ValueError("invalid ranged attack modifier")


def _investigator_skill_options(
    participant: dict[str, Any] | None,
    own_character_state: dict[str, Any],
) -> list[tuple[str, int]]:
    character = (
        participant.get("character")
        if isinstance(participant, dict) and isinstance(participant.get("character"), dict)
        else {}
    )
    merged_skills: dict[str, int] = {}
    character_skills = character.get("skills")
    if isinstance(character_skills, dict):
        for skill_name, score in character_skills.items():
            normalized = str(skill_name).strip()
            if normalized:
                merged_skills[normalized] = int(score)
    baseline_skills = own_character_state.get("skill_baseline")
    if isinstance(baseline_skills, dict):
        for skill_name, score in baseline_skills.items():
            normalized = str(skill_name).strip()
            if normalized:
                merged_skills[normalized] = int(score)
    return sorted(merged_skills.items(), key=lambda item: (-item[1], item[0]))


def _investigator_first_aid_skill_options(
    participant: dict[str, Any] | None,
    own_character_state: dict[str, Any],
) -> list[tuple[str, int]]:
    return [
        (skill_name, skill_value)
        for skill_name, skill_value in _investigator_skill_options(
            participant,
            own_character_state,
        )
        if skill_name in {"急救", "医学"}
    ]


def _investigator_attribute_options(
    participant: dict[str, Any] | None,
) -> list[tuple[str, str, int]]:
    character = (
        participant.get("character")
        if isinstance(participant, dict) and isinstance(participant.get("character"), dict)
        else {}
    )
    attributes = character.get("attributes") if isinstance(character.get("attributes"), dict) else {}
    pairs = [
        ("strength", "力量"),
        ("constitution", "体质"),
        ("size", "体型"),
        ("dexterity", "敏捷"),
        ("appearance", "外貌"),
        ("intelligence", "智力"),
        ("power", "意志"),
        ("education", "教育"),
    ]
    return [
        (attribute_name, label, int(attributes[attribute_name]))
        for attribute_name, label in pairs
        if attribute_name in attributes
    ]


def _investigator_target_options(participants: list[dict[str, Any]]) -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = []
    for participant in participants:
        actor_id = str(participant.get("actor_id") or "").strip()
        display_name = str(participant.get("display_name") or actor_id).strip()
        if actor_id:
            options.append((actor_id, display_name or actor_id))
    return options


def _keeper_operator_id(snapshot: dict[str, Any]) -> str:
    return str(snapshot.get("keeper_id") or "keeper")


def _allowed_lifecycle_targets(current_status: Any) -> list[tuple[str, str]]:
    normalized = str(current_status or SessionStatus.PLANNED.value)
    transitions = {
        SessionStatus.PLANNED.value: [(SessionStatus.ACTIVE.value, "开始本局")],
        SessionStatus.ACTIVE.value: [
            (SessionStatus.PAUSED.value, "暂停"),
            (SessionStatus.COMPLETED.value, "结束本局"),
        ],
        SessionStatus.PAUSED.value: [
            (SessionStatus.ACTIVE.value, "恢复"),
            (SessionStatus.COMPLETED.value, "结束本局"),
        ],
        SessionStatus.COMPLETED.value: [],
    }
    return transitions.get(normalized, [])


def _assistant_task_selection(
    tasks: dict[str, str],
    selected_task: str | None,
) -> tuple[str, str]:
    if selected_task and selected_task in tasks:
        return selected_task, tasks[selected_task]
    first_task_key = next(iter(tasks))
    return first_task_key, tasks[first_task_key]


def _disabled_assistant_result(
    *,
    workspace_key: str,
    tasks: dict[str, str],
    selected_task: str | None,
) -> LocalLLMAssistantResult:
    task_key, task_label = _assistant_task_selection(tasks, selected_task)
    return LocalLLMAssistantResult(
        status="disabled",
        workspace_key=workspace_key,
        task_key=task_key,
        task_label=task_label,
        error_message="当前未启用本地 LLM；主流程不依赖它。",
    )


def _render_local_llm_assistant_output(
    result: LocalLLMAssistantResult | None,
) -> str:
    if result is None:
        return '<p class="empty">尚未生成辅助结果。</p>'
    if result.status == "disabled":
        return f"""
          <article class="list-card">
            <div class="list-head">
              <h3>Local LLM 未启用</h3>
              <span class="tag">disabled</span>
            </div>
            <p>{escape(str(result.error_message or "当前未启用本地 LLM。"))}</p>
          </article>
        """
    if result.status == "unavailable":
        return f"""
          <article class="list-card">
            <div class="list-head">
              <h3>Local LLM 当前不可用</h3>
              <span class="tag warn">fallback</span>
            </div>
            <p>{escape(str(result.error_message or "本地 LLM 当前不可用。"))}</p>
          </article>
        """
    assistant = result.assistant
    if assistant is None:
        return '<p class="empty">当前没有可显示的辅助内容。</p>'
    bullets = "".join(f"<li>{escape(item)}</li>" for item in assistant.bullets)
    suggested_questions = "".join(
        f"<li>{escape(item)}</li>" for item in assistant.suggested_questions
    )
    safety_notes = "".join(
        f"<li>{escape(item)}</li>" for item in assistant.safety_notes
    )
    provider_meta = " / ".join(
        item for item in [result.provider_name, result.model] if item
    )
    return f"""
      <article class="list-card">
        <div class="list-head">
          <h3>{escape(assistant.title)}</h3>
          <span class="tag success">non-authoritative</span>
        </div>
        <p>{escape(assistant.summary)}</p>
        {f'<p class="meta-line">provider: {escape(provider_meta)}</p>' if provider_meta else ''}
        {f'<ul class="meta-list">{bullets}</ul>' if bullets else ''}
        {f'<div class="divider"></div><p><strong>可继续追问</strong></p><ul class="meta-list">{suggested_questions}</ul>' if suggested_questions else ''}
        {f'<div class="divider"></div><p><strong>草稿</strong></p><p>{escape(assistant.draft_text or "")}</p>' if assistant.draft_text else ''}
        {f'<div class="divider"></div><p><strong>边界提醒</strong></p><ul class="meta-list">{safety_notes}</ul>' if safety_notes else ''}
      </article>
    """


def _keeper_assistant_adoption(
    result: LocalLLMAssistantResult | None,
    *,
    assistant_scope: dict[str, str] | None = None,
) -> dict[str, str] | None:
    if result is None or result.status != "success" or result.assistant is None:
        return None
    draft_text = _normalize_form_text(result.assistant.draft_text)
    if not draft_text:
        return None
    target = (
        _normalize_form_text((assistant_scope or {}).get("suggested_target"))
        or _normalize_form_text(result.assistant.suggested_target)
        or KEEPER_ASSISTANT_TARGET_BY_TASK.get(result.task_key)
    )
    if target not in KEEPER_ASSISTANT_TARGET_LABELS:
        return None
    draft_kind = (
        _normalize_form_text((assistant_scope or {}).get("draft_kind"))
        or _normalize_form_text(result.assistant.draft_kind)
        or KEEPER_ASSISTANT_DRAFT_KIND_BY_TASK.get(result.task_key)
    )
    if draft_kind not in KEEPER_ASSISTANT_DRAFT_KIND_LABELS:
        return None
    source_context_label = (
        _normalize_form_text((assistant_scope or {}).get("source_context_label"))
        or _normalize_form_text(result.assistant.source_context_label)
        or KEEPER_ASSISTANT_SOURCE_CONTEXT_BY_KIND.get(draft_kind)
        or "基于当前 keeper workspace 可见摘要。"
    )
    adoption = {
        "source_id": KEEPER_ASSISTANT_DRAFT_SOURCE_ID,
        "draft_text": draft_text,
        "target": target,
        "target_label": KEEPER_ASSISTANT_TARGET_LABELS[target],
        "target_field_label": KEEPER_ASSISTANT_TARGET_FIELD_LABELS.get(
            target,
            f"{KEEPER_ASSISTANT_TARGET_LABELS[target]}输入框",
        ),
        "draft_kind": draft_kind,
        "draft_kind_label": KEEPER_ASSISTANT_DRAFT_KIND_LABELS[draft_kind],
        "source_context_label": source_context_label,
    }
    if assistant_scope:
        for key in (
            "source_object_kind",
            "source_object_id",
            "source_object_label",
            "source_object_type_label",
        ):
            value = _normalize_form_text(assistant_scope.get(key))
            if value:
                adoption[key] = value
    return adoption


def _render_assistant_draft_source(
    *,
    assistant_scope: dict[str, str] | None,
    assistant_adoption: dict[str, str] | None,
) -> str:
    if assistant_adoption is None and assistant_scope is None:
        return ""
    object_lines = ""
    if assistant_scope:
        object_type_label = str(assistant_scope.get("source_object_type_label") or "当前对象")
        object_id = str(assistant_scope.get("source_object_id") or "—")
        object_label = str(assistant_scope.get("source_object_label") or object_id)
        scope_context = str(
            assistant_scope.get("source_context_label")
            or "基于当前 keeper workspace 可见摘要。"
        )
        local_context_summary = _normalize_form_text(assistant_scope.get("local_context_summary"))
        object_lines = f"""
          <li>当前对象：{escape(object_type_label)}</li>
          <li>对象标识：{escape(object_id)}</li>
          <li>对象标签：{escape(object_label)}</li>
          <li>来源语境：{escape(scope_context)}</li>
          {f'<li>局部上下文：{escape(local_context_summary)}</li>' if local_context_summary else ''}
        """
    draft_lines = ""
    hidden_source = ""
    if assistant_adoption is not None:
        hidden_source = f"""
          <textarea id="{escape(assistant_adoption['source_id'])}" class="assistant-draft-source" aria-hidden="true" tabindex="-1">{escape(assistant_adoption['draft_text'])}</textarea>
        """
        source_line = (
            f"<li>来源语境：{escape(assistant_adoption['source_context_label'])}</li>"
            if not assistant_scope
            else ""
        )
        draft_lines = f"""
          <li>草稿类型：{escape(assistant_adoption['draft_kind_label'])}</li>
          <li>推荐带入：{escape(assistant_adoption['target_label'])}</li>
          {source_line}
          <li>当前用途：供人工审阅后带入目标表单，再人工编辑并提交。</li>
        """
    return f"""
      {hidden_source}
      <article class="list-card">
        <div class="list-head">
          <h3>{'当前可采纳草稿' if assistant_adoption is not None else '当前生成上下文'}</h3>
          <span class="tag success">manual adoption</span>
        </div>
        <ul class="meta-list">
          {object_lines}
          {draft_lines}
        </ul>
      </article>
    """


def _render_assistant_adopt_button(
    *,
    assistant_adoption: dict[str, str] | None,
    target_kind: str,
    target_id: str,
    status_id: str,
    status_text: str | None = None,
    flow_status_id: str | None = None,
    flow_status_text: str | None = None,
    source_object_kind: str,
    source_object_id: str,
) -> str:
    if assistant_adoption is None or assistant_adoption.get("target") != target_kind:
        return ""
    scoped_object_kind = _normalize_form_text(assistant_adoption.get("source_object_kind"))
    scoped_object_id = _normalize_form_text(assistant_adoption.get("source_object_id"))
    if scoped_object_kind and scoped_object_id:
        if scoped_object_kind != source_object_kind or scoped_object_id != source_object_id:
            return ""
    target_field_label = assistant_adoption["target_field_label"]
    button_label = f"带入{target_field_label}"
    adopted_status_text = status_text or (
        f"已带入 {assistant_adoption['draft_kind_label']}。来源："
        f"{assistant_adoption['source_context_label']} 当前仍需 Keeper 人工编辑并提交。"
    )
    return f"""
      <div class="adoption-toolbar">
        <button
          class="button-button ghost"
          type="button"
          data-adopt-source="{escape(assistant_adoption['source_id'])}"
          data-adopt-target="{escape(target_id)}"
          data-adopt-status="{escape(status_id)}"
          data-adopt-status-text="{escape(adopted_status_text, quote=True)}"
          {f'data-adopt-flow-status="{escape(flow_status_id)}"' if flow_status_id else ''}
          {f'data-adopt-flow-status-text="{escape(flow_status_text or "", quote=True)}"' if flow_status_id else ''}
        >{escape(button_label)}</button>
      </div>
      <p class="helper">当前草稿用途：{escape(assistant_adoption['draft_kind_label'])}。将只带入{escape(target_field_label)}，不会自动提交。</p>
    """


def _assistant_targets_current_object(
    assistant_adoption: dict[str, str] | None,
    *,
    target_kind: str,
    source_object_kind: str,
    source_object_id: str,
) -> bool:
    if assistant_adoption is None or assistant_adoption.get("target") != target_kind:
        return False
    scoped_object_kind = _normalize_form_text(assistant_adoption.get("source_object_kind"))
    scoped_object_id = _normalize_form_text(assistant_adoption.get("source_object_id"))
    if scoped_object_kind and scoped_object_id:
        return scoped_object_kind == source_object_kind and scoped_object_id == source_object_id
    return True


def _build_keeper_completion_notices(
    action_result: dict[str, Any] | None,
) -> tuple[dict[str, str], dict[str, str]]:
    prompt_notices: dict[str, str] = {}
    draft_notices: dict[str, str] = {}
    if not action_result:
        return prompt_notices, draft_notices
    kind = _normalize_form_text(action_result.get("kind"))
    target_id = _normalize_form_text(action_result.get("target_id"))
    if kind == "prompt_status" and target_id:
        prompt_notices[target_id] = "当前 Prompt 已人工提交，对象卡已恢复默认状态，不再显示上一轮待提交提示。"
    if kind == "draft_review" and target_id:
        draft_notices[target_id] = "当前草稿审阅已人工提交，对象卡已恢复默认状态，不再显示上一轮待提交提示。"
    return prompt_notices, draft_notices


def _keeper_narrative_scope_metadata(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> dict[str, str]:
    scenario_title = _excerpt((snapshot.get("scenario") or {}).get("title"), limit=48) or session_id
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    beat_label = str(beat_title or beat_id or "未命名节点")
    return {
        "source_object_kind": "keeper_session",
        "source_object_id": session_id,
        "source_object_label": scenario_title,
        "source_object_type_label": "当前会话",
        "source_context_label": f"基于当前 keeper workspace：{current_scene} / {beat_label}。",
        "local_context_summary": "当前场景/beat、未完成目标、活跃 prompts、近期事件、战斗摘要与最多 4 条运行时提示。",
    }


def _keeper_narrative_assistant_fallback_text(
    result: LocalLLMAssistantResult,
) -> str | None:
    assistant = result.assistant
    if assistant is None:
        return None
    lines: list[str] = []
    summary = _normalize_form_text(assistant.summary)
    if summary:
        lines.append(summary)
    bullets = [item for item in assistant.bullets if item][:4]
    if bullets:
        lines.extend(f"- {item}" for item in bullets)
    questions = [item for item in assistant.suggested_questions if item][:2]
    if questions:
        lines.append("可继续追问：")
        lines.extend(f"- {item}" for item in questions)
    return "\n".join(lines).strip() or None


def _keeper_narrative_assistant_adoption(
    result: LocalLLMAssistantResult | None,
    *,
    assistant_scope: dict[str, str] | None = None,
) -> dict[str, str] | None:
    if result is None or result.status != "success" or result.assistant is None:
        return None
    draft_text = _normalize_form_text(result.assistant.draft_text) or _keeper_narrative_assistant_fallback_text(
        result
    )
    if not draft_text:
        return None
    target = (
        _normalize_form_text((assistant_scope or {}).get("suggested_target"))
        or _normalize_form_text(result.assistant.suggested_target)
        or KEEPER_NARRATIVE_TARGET_BY_TASK.get(result.task_key)
        or "narrative_work_note"
    )
    if target not in KEEPER_NARRATIVE_TARGET_LABELS:
        return None
    draft_kind = (
        _normalize_form_text((assistant_scope or {}).get("draft_kind"))
        or _normalize_form_text(result.assistant.draft_kind)
        or KEEPER_NARRATIVE_DRAFT_KIND_BY_TASK.get(result.task_key)
    )
    if draft_kind not in KEEPER_NARRATIVE_DRAFT_KIND_LABELS:
        return None
    source_context_label = (
        _normalize_form_text((assistant_scope or {}).get("source_context_label"))
        or _normalize_form_text(result.assistant.source_context_label)
        or "基于当前 keeper workspace 的场景与待处理上下文。"
    )
    adoption = {
        "source_id": KEEPER_NARRATIVE_SOURCE_ID,
        "draft_text": draft_text,
        "target": target,
        "target_label": KEEPER_NARRATIVE_TARGET_LABELS[target],
        "target_field_label": KEEPER_NARRATIVE_TARGET_FIELD_LABELS[target],
        "draft_kind": draft_kind,
        "draft_kind_label": KEEPER_NARRATIVE_DRAFT_KIND_LABELS[draft_kind],
        "source_context_label": source_context_label,
    }
    if assistant_scope:
        for key in (
            "source_object_kind",
            "source_object_id",
            "source_object_label",
            "source_object_type_label",
            "local_context_summary",
        ):
            value = _normalize_form_text(assistant_scope.get(key))
            if value:
                adoption[key] = value
    return adoption


def _knowledge_source_scope_metadata(source: dict[str, Any]) -> dict[str, str]:
    source_id = str(source.get("source_id") or "source")
    source_label = _excerpt(source.get("source_title_zh"), limit=48) or source_id
    return {
        "source_object_kind": "knowledge_source",
        "source_object_id": source_id,
        "source_object_label": source_label,
        "source_object_type_label": "当前资料",
        "source_context_label": f"基于当前资料：{source_label}（{source_id}）的摘要与预览。",
        "local_context_summary": "当前资料摘要、预览片段与已展示提取结果，不含未展示的 session 私密信息。",
    }


def _knowledge_assistant_fallback_text(result: LocalLLMAssistantResult) -> str | None:
    assistant = result.assistant
    if assistant is None:
        return None
    if result.task_key == "follow_up_questions":
        questions = [item for item in assistant.suggested_questions if item][:4]
        if questions:
            return "\n".join(f"- {question}" for question in questions)
    lines: list[str] = []
    summary = _normalize_form_text(assistant.summary)
    if summary:
        lines.append(summary)
    bullets = [item for item in assistant.bullets if item][:4]
    if bullets:
        lines.extend(f"- {bullet}" for bullet in bullets)
    questions = [item for item in assistant.suggested_questions if item][:3]
    if questions and result.task_key != "follow_up_questions":
        lines.append("可继续追问：")
        lines.extend(f"- {question}" for question in questions)
    return "\n".join(lines).strip() or None


def _knowledge_assistant_adoption(
    result: LocalLLMAssistantResult | None,
    *,
    source: dict[str, Any],
    assistant_scope: dict[str, str] | None = None,
) -> dict[str, str] | None:
    if result is None or result.status != "success" or result.assistant is None:
        return None
    draft_text = _normalize_form_text(result.assistant.draft_text) or _knowledge_assistant_fallback_text(
        result
    )
    if not draft_text:
        return None
    target = (
        _normalize_form_text(result.assistant.suggested_target)
        or KNOWLEDGE_ASSISTANT_TARGET_BY_TASK.get(result.task_key)
        or "knowledge_work_note"
    )
    if target not in KNOWLEDGE_ASSISTANT_TARGET_LABELS:
        return None
    draft_kind = (
        _normalize_form_text(result.assistant.draft_kind)
        or KNOWLEDGE_ASSISTANT_DRAFT_KIND_BY_TASK.get(result.task_key)
        or "knowledge_summary_note_draft"
    )
    if draft_kind not in KNOWLEDGE_ASSISTANT_DRAFT_KIND_LABELS:
        return None
    scope = assistant_scope or _knowledge_source_scope_metadata(source)
    source_context_label = (
        _normalize_form_text(result.assistant.source_context_label)
        or _normalize_form_text(scope.get("source_context_label"))
        or "基于当前资料摘要与预览。"
    )
    adoption = {
        "source_id": KNOWLEDGE_ASSISTANT_SOURCE_ID,
        "draft_text": draft_text,
        "target": target,
        "target_label": KNOWLEDGE_ASSISTANT_TARGET_LABELS[target],
        "target_field_label": KNOWLEDGE_ASSISTANT_TARGET_FIELD_LABELS[target],
        "draft_kind": draft_kind,
        "draft_kind_label": KNOWLEDGE_ASSISTANT_DRAFT_KIND_LABELS[draft_kind],
        "source_context_label": source_context_label,
    }
    for key in (
        "source_object_kind",
        "source_object_id",
        "source_object_label",
        "source_object_type_label",
    ):
        value = _normalize_form_text(scope.get(key))
        if value:
            adoption[key] = value
    return adoption


def _experimental_preview_handoff_fallback_text(
    result: LocalLLMAssistantResult,
) -> str | None:
    assistant = result.assistant
    if assistant is None:
        return None
    lines: list[str] = []
    summary = _normalize_form_text(assistant.summary)
    if summary:
        lines.append(summary)
    bullets = [item for item in assistant.bullets if item][:3]
    if bullets:
        lines.extend(f"- {item}" for item in bullets)
    return "\n".join(lines).strip() or None


def _render_experimental_preview_handoff(
    *,
    session_id: str,
    step_key: str,
    result: LocalLLMAssistantResult | None,
    button_label: str,
    target_id: str,
    helper_text: str,
    adopted_status_text: str,
) -> str:
    if result is None or result.status != "success" or result.assistant is None:
        return ""
    draft_text = _normalize_form_text(
        result.assistant.draft_text
    ) or _experimental_preview_handoff_fallback_text(result)
    if not draft_text:
        return ""
    source_id = f"experimental-preview-handoff-source-{step_key}-{session_id}"
    status_id = f"experimental-preview-handoff-status-{step_key}-{session_id}"
    return f"""
      <textarea id="{escape(source_id)}" class="assistant-draft-source" aria-hidden="true" tabindex="-1">{escape(draft_text)}</textarea>
      <div class="adoption-toolbar">
        <button
          class="button-button ghost"
          type="button"
          data-adopt-source="{escape(source_id)}"
          data-adopt-target="{escape(target_id)}"
          data-adopt-status="{escape(status_id)}"
          data-adopt-status-text="{escape(adopted_status_text, quote=True)}"
        >{escape(button_label)}</button>
      </div>
      <p id="{escape(status_id)}" class="helper adoption-status">{escape(helper_text)}</p>
    """


def _render_local_llm_assistant_panel(
    *,
    title: str,
    description: str,
    action: str,
    tasks: dict[str, str],
    selected_task: str | None,
    result: LocalLLMAssistantResult | None,
    hidden_fields: dict[str, str] | None = None,
    extra_output_html: str = "",
) -> str:
    task_key, _ = _assistant_task_selection(tasks, selected_task)
    options_html = "".join(
        f'<option value="{escape(task)}"{" selected" if task == task_key else ""}>{escape(label)}</option>'
        for task, label in tasks.items()
    )
    hidden_inputs = "".join(
        f'<input type="hidden" name="{escape(name)}" value="{escape(value, quote=True)}" />'
        for name, value in (hidden_fields or {}).items()
        if value is not None
    )
    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>{escape(title)}</h2>
            <p>{escape(description)}</p>
          </div>
          <span class="tag">Local LLM</span>
        </div>
        <p class="helper">输出只作为摘要、建议或草稿，不会直接修改 authoritative state。即使本地 LLM 不可用，主流程也照常可用。</p>
        <div class="card-list">
          {_render_local_llm_assistant_output(result)}
          {extra_output_html}
        </div>
        <form method="post" action="{escape(action, quote=True)}" class="form-stack">
          {hidden_inputs}
          <label>
            辅助任务
            <select name="assistant_task">{options_html}</select>
          </label>
          <button class="button-button secondary" type="submit">生成非权威辅助内容</button>
        </form>
      </section>
    """


def _event_excerpt_items(events: list[dict[str, Any]], *, limit: int = 6) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for event in events[:limit]:
        items.append(
            {
                "event_type": str(event.get("event_type") or "unknown"),
                "text": str(event.get("text") or ""),
            }
        )
    return items


def _build_keeper_assistant_context(
    *,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
    runtime_assistance: dict[str, Any],
    san_aftermath_suggestions: dict[str, list[dict[str, Any]]],
    context_pack: dict[str, Any] | None = None,
) -> dict[str, Any]:
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    character_states = {
        str(actor_id): state
        for actor_id, state in (snapshot.get("character_states") or {}).items()
        if isinstance(state, dict)
    }
    workflow = keeper_view.get("keeper_workflow") or {}
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    wound_follow_up: list[dict[str, Any]] = []
    for actor_id, state in character_states.items():
        flags = [
            label
            for flag, label in [
                ("heavy_wound_active", "重伤"),
                ("is_unconscious", "昏迷"),
                ("is_dying", "濒死"),
                ("is_stable", "已稳定"),
                ("rescue_window_open", "短时可救"),
                ("death_confirmed", "已死亡"),
            ]
            if state.get(flag)
        ]
        if flags:
            wound_follow_up.append(
                {
                    "actor_id": actor_id,
                    "display_name": str(
                        (participant_by_id.get(actor_id) or {}).get("display_name") or actor_id
                    ),
                    "current_hit_points": state.get("current_hit_points"),
                    "flags": flags,
                }
            )
    context = {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "playtest_group": snapshot.get("playtest_group"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "workflow_summary_lines": list((workflow.get("summary") or {}).get("summary_lines") or [])[:6],
        "active_prompts": [
            {
                "prompt_text": prompt.get("prompt_text"),
                "category": prompt.get("category"),
                "priority": prompt.get("priority"),
                "status": prompt.get("status"),
                "notes": list(prompt.get("notes") or [])[:3],
            }
            for prompt in list(workflow.get("active_prompts") or [])[:5]
        ],
        "unresolved_objectives": [
            {
                "text": objective.get("text"),
                "scene_id": objective.get("scene_id"),
                "beat_id": objective.get("beat_id"),
            }
            for objective in list(workflow.get("unresolved_objectives") or [])[:5]
        ],
        "combat": {
            "status": _combat_context_status(snapshot.get("combat_context") or {}),
            "end_reason": (snapshot.get("combat_context") or {}).get("end_reason"),
            "current_actor_id": _active_combat_actor_id(
                snapshot.get("combat_context") or {}
            ),
            "round_number": (snapshot.get("combat_context") or {}).get("round_number"),
            "turn_order_count": len((snapshot.get("combat_context") or {}).get("turn_order") or []),
        },
        "wound_follow_up": wound_follow_up[:5],
        "runtime_hints": {
            "rule_hints": [
                {
                    "title": item.get("title") or item.get("title_zh") or item.get("topic_key"),
                    "summary": _excerpt(item.get("summary") or item.get("content") or item.get("text"), limit=120),
                }
                for item in list(runtime_assistance.get("rule_hints") or [])[:3]
            ],
            "knowledge_hints": [
                {
                    "title": item.get("title") or item.get("title_zh") or item.get("topic_key"),
                    "summary": _excerpt(item.get("summary") or item.get("content") or item.get("text"), limit=120),
                }
                for item in list(runtime_assistance.get("knowledge_hints") or [])[:3]
            ],
        },
        "san_aftermath": [
            {
                "prompt_id": prompt_id,
                "suggestions": [str(item.get("label") or "") for item in items[:3]],
            }
            for prompt_id, items in list(san_aftermath_suggestions.items())[:4]
        ],
        "recent_events": _event_excerpt_items(list(reversed(keeper_view.get("visible_events") or [])), limit=5),
    }
    if context_pack:
        context["context_pack"] = context_pack
    return context


def _build_keeper_narrative_context(
    *,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
    runtime_assistance: dict[str, Any],
    context_pack: dict[str, Any] | None = None,
    compressed_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    workflow = keeper_view.get("keeper_workflow") or {}
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    context = {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "workflow_summary": [
            str(item)
            for item in list((workflow.get("summary") or {}).get("summary_lines") or [])[:4]
        ],
        "unresolved_objectives": [
            {
                "objective_id": item.get("objective_id"),
                "title": item.get("title"),
                "status": item.get("status"),
            }
            for item in list(workflow.get("unresolved_objectives") or [])[:3]
        ],
        "active_prompts": [
            {
                "prompt_id": item.get("prompt_id"),
                "category": item.get("category"),
                "status": item.get("status"),
                "prompt_text": _excerpt(item.get("prompt_text"), limit=120),
                "trigger_reason": _excerpt(item.get("trigger_reason"), limit=100),
            }
            for item in list(workflow.get("active_prompts") or [])[:3]
        ],
        "recent_events": _event_excerpt_items(
            list(reversed(keeper_view.get("visible_events") or [])),
            limit=4,
        ),
        "combat": {
            "status": _combat_context_status(snapshot.get("combat_context") or {}),
            "end_reason": (snapshot.get("combat_context") or {}).get("end_reason"),
            "current_actor_id": _active_combat_actor_id(
                snapshot.get("combat_context") or {}
            ),
            "round_number": (snapshot.get("combat_context") or {}).get("round_number"),
            "turn_order_count": len((snapshot.get("combat_context") or {}).get("turn_order") or []),
        },
        "runtime_hints": {
            "rule_hints": [
                {
                    "title": item.get("title") or item.get("title_zh") or item.get("topic_key"),
                    "summary": _excerpt(
                        item.get("summary") or item.get("content") or item.get("text"),
                        limit=120,
                    ),
                }
                for item in list(runtime_assistance.get("rule_hints") or [])[:2]
            ],
            "knowledge_hints": [
                {
                    "title": item.get("title") or item.get("title_zh") or item.get("topic_key"),
                    "summary": _excerpt(
                        item.get("summary") or item.get("content") or item.get("text"),
                        limit=120,
                    ),
                }
                for item in list(runtime_assistance.get("knowledge_hints") or [])[:2]
            ],
        },
    }
    if context_pack:
        context["context_pack"] = context_pack
    if compressed_context:
        context["compressed_context"] = compressed_context
    return context


def _latest_audit_entry(
    snapshot: dict[str, Any],
    *,
    action: str | None = None,
    subject_id: str | None = None,
    detail_draft_id: str | None = None,
) -> dict[str, Any] | None:
    for entry in reversed(snapshot.get("audit_log") or []):
        if not isinstance(entry, dict):
            continue
        if action is not None and str(entry.get("action") or "") != action:
            continue
        if subject_id is not None and str(entry.get("subject_id") or "") != subject_id:
            continue
        details = entry.get("details") or {}
        if detail_draft_id is not None and str(details.get("draft_id") or "") != detail_draft_id:
            continue
        return entry
    return None


def _build_prompt_local_context(
    snapshot: dict[str, Any],
    prompt: dict[str, Any],
) -> dict[str, Any]:
    prompt_id = str(prompt.get("prompt_id") or "")
    current_status = _normalize_form_text(prompt.get("status"))
    current_category = _normalize_form_text(prompt.get("category"))
    latest_note = _normalize_form_text((prompt.get("notes") or [None])[-1]) if prompt.get("notes") else None
    recent_update_entry = _latest_audit_entry(
        snapshot,
        action=AuditActionType.KEEPER_PROMPT_UPDATED.value,
        subject_id=prompt_id,
    )
    recent_update_details = (recent_update_entry or {}).get("details") or {}
    recent_update = (
        {
            "status": recent_update_details.get("status"),
            "priority": recent_update_details.get("priority"),
            "note_count_added": recent_update_details.get("note_count_added"),
        }
        if recent_update_entry is not None
        else None
    )
    context_parts: list[str] = []
    if current_status:
        context_parts.append(f"当前状态：{current_status}")
    if current_category:
        context_parts.append(f"类别：{current_category}")
    if latest_note:
        context_parts.append(f"最近 note：{_excerpt(latest_note, limit=40)}")
    if recent_update is not None and recent_update.get("status"):
        context_parts.append(f"最近处理状态：{recent_update.get('status')}")
    return {
        "current_status": current_status,
        "current_category": current_category,
        "latest_note": latest_note,
        "recent_update": recent_update,
        "context_summary": " / ".join(context_parts) or None,
    }


def _build_draft_local_context(
    snapshot: dict[str, Any],
    draft: dict[str, Any],
) -> dict[str, Any]:
    draft_id = str(draft.get("draft_id") or "")
    current_review_status = draft.get("review_status")
    recent_review_entry = _latest_audit_entry(
        snapshot,
        action=AuditActionType.REVIEW_DECISION.value,
        detail_draft_id=draft_id,
    )
    recent_review_details = (recent_review_entry or {}).get("details") or {}
    recent_review = (
        {
            "decision": recent_review_details.get("decision"),
            "review_status": recent_review_details.get("review_status"),
            "editor_notes": recent_review_details.get("editor_notes"),
        }
        if recent_review_entry is not None
        else None
    )
    context_parts: list[str] = []
    if current_review_status:
        context_parts.append(f"当前 review 状态：{current_review_status}")
    if recent_review is not None and recent_review.get("decision"):
        context_parts.append(f"最近审阅动作：{recent_review.get('decision')}")
    recent_editor_note = _normalize_form_text((recent_review or {}).get("editor_notes"))
    if recent_editor_note:
        context_parts.append(f"最近 editor note：{_excerpt(recent_editor_note, limit=40)}")
    return {
        "current_review_status": current_review_status,
        "recent_review": recent_review,
        "context_summary": " / ".join(context_parts) or None,
    }


def _keeper_prompt_scope_metadata(
    prompt: dict[str, Any],
    *,
    local_context_summary: str | None = None,
) -> dict[str, str]:
    prompt_id = str(prompt.get("prompt_id") or "prompt")
    prompt_label = _excerpt(prompt.get("prompt_text"), limit=48) or prompt_id
    source_context_label = f"基于当前 prompt：{prompt_label}（{prompt_id}）。"
    if local_context_summary:
        source_context_label = f"基于当前 prompt：{prompt_label}（{prompt_id}）及最近处理上下文。"
    return {
        "source_object_kind": "prompt",
        "source_object_id": prompt_id,
        "source_object_label": prompt_label,
        "source_object_type_label": KEEPER_ASSISTANT_SOURCE_OBJECT_TYPE_LABELS["prompt"],
        "draft_kind": "prompt_note_draft",
        "suggested_target": "prompt_note",
        "source_context_label": source_context_label,
        "local_context_summary": local_context_summary or "",
    }


def _keeper_draft_scope_metadata(
    draft: dict[str, Any],
    *,
    local_context_summary: str | None = None,
) -> dict[str, str]:
    draft_id = str(draft.get("draft_id") or "draft")
    draft_label = _excerpt(draft.get("draft_text"), limit=48) or draft_id
    source_context_label = f"基于当前待审草稿：{draft_label}（{draft_id}）。"
    if local_context_summary:
        source_context_label = f"基于当前待审草稿：{draft_label}（{draft_id}）及最近审阅上下文。"
    return {
        "source_object_kind": "draft",
        "source_object_id": draft_id,
        "source_object_label": draft_label,
        "source_object_type_label": KEEPER_ASSISTANT_SOURCE_OBJECT_TYPE_LABELS["draft"],
        "draft_kind": "draft_review_note_draft",
        "suggested_target": "draft_review_editor_notes",
        "source_context_label": source_context_label,
        "local_context_summary": local_context_summary or "",
    }


def _render_prompt_generation_preview(
    prompt: dict[str, Any],
    *,
    local_context: dict[str, Any],
) -> str:
    prompt_context_display = _prompt_context_display(local_context)
    prompt_label = _excerpt(prompt.get("prompt_text"), limit=48) or str(
        prompt.get("prompt_id") or "当前 prompt"
    )
    return f"""
      <div class="assistant-context-preview">
        <p class="meta-line"><strong>本次生成将使用的局部上下文摘要</strong></p>
        <ul class="meta-list">
          <li>当前 Prompt：{escape(prompt_label)}</li>
          <li>当前状态 / 类别：{escape(prompt_context_display['status_category'])}</li>
          <li>最近 note：{escape(prompt_context_display['latest_note_label'])}</li>
          <li>最近处理摘要：{escape(prompt_context_display['recent_update_label'])}</li>
          <li>输入说明：本次草稿将基于当前 prompt 与最近处理上下文生成，不会直接执行任何动作。</li>
        </ul>
      </div>
    """


def _render_draft_generation_preview(
    draft: dict[str, Any],
    *,
    local_context: dict[str, Any],
) -> str:
    draft_context_display = _draft_context_display(local_context, draft=draft)
    draft_label = _excerpt(draft.get("draft_text"), limit=48) or str(
        draft.get("draft_id") or "当前草稿"
    )
    return f"""
      <div class="assistant-context-preview">
        <p class="meta-line"><strong>本次生成将使用的局部上下文摘要</strong></p>
        <ul class="meta-list">
          <li>当前草稿：{escape(draft_label)}</li>
          <li>当前 review 状态：{escape(draft_context_display['current_review_status'])}</li>
          <li>最近 editor note：{escape(draft_context_display['recent_editor_note_label'])}</li>
          <li>最近 review 摘要：{escape(draft_context_display['recent_review_label'])}</li>
          <li>输入说明：本次草稿将基于当前 draft 与最近审阅上下文生成，不会直接执行任何动作。</li>
        </ul>
      </div>
    """


def _prompt_context_display(local_context: dict[str, Any]) -> dict[str, str]:
    current_status = _normalize_form_text(local_context.get("current_status")) or "未标记"
    current_category = _normalize_form_text(local_context.get("current_category")) or "未标记"
    latest_note = _normalize_form_text(local_context.get("latest_note"))
    recent_update = local_context.get("recent_update") or {}
    recent_update_bits: list[str] = []
    if recent_update.get("status"):
        recent_update_bits.append(f"状态 {recent_update.get('status')}")
    if recent_update.get("priority") is not None:
        recent_update_bits.append(f"优先级 {recent_update.get('priority')}")
    note_count_added = recent_update.get("note_count_added")
    if note_count_added not in (None, "", 0):
        recent_update_bits.append(f"新增备注 {note_count_added}")
    recent_update_summary = " / ".join(recent_update_bits)
    latest_note_label = (
        f"已纳入（{_excerpt(latest_note, limit=28)}）"
        if latest_note
        else "无，将仅参考当前 Prompt"
    )
    recent_update_label = (
        f"已纳入（{recent_update_summary}）"
        if recent_update_summary
        else "无，将不额外引用处理摘要"
    )
    return {
        "status_category": f"{current_status} / {current_category}",
        "latest_note_label": latest_note_label,
        "recent_update_label": recent_update_label,
    }


def _draft_context_display(
    local_context: dict[str, Any],
    *,
    draft: dict[str, Any],
) -> dict[str, str]:
    current_review_status = _normalize_form_text(local_context.get("current_review_status")) or (
        _normalize_form_text(draft.get("review_status")) or "未标记"
    )
    recent_review = local_context.get("recent_review") or {}
    recent_editor_note = _normalize_form_text(recent_review.get("editor_notes"))
    recent_review_bits: list[str] = []
    if recent_review.get("decision"):
        recent_review_bits.append(f"决策 {recent_review.get('decision')}")
    if recent_review.get("review_status"):
        recent_review_bits.append(f"状态 {recent_review.get('review_status')}")
    recent_review_summary = " / ".join(recent_review_bits)
    recent_editor_note_label = (
        f"已纳入（{_excerpt(recent_editor_note, limit=28)}）"
        if recent_editor_note
        else "无，将仅参考当前待审草稿"
    )
    recent_review_label = (
        f"已纳入（{recent_review_summary}）"
        if recent_review_summary
        else "无，将不额外引用审阅摘要"
    )
    return {
        "current_review_status": current_review_status,
        "recent_editor_note_label": recent_editor_note_label,
        "recent_review_label": recent_review_label,
    }


def _assistant_scope_matches_object(
    assistant_scope: dict[str, str] | None,
    *,
    source_object_kind: str,
    source_object_id: str,
) -> bool:
    if not assistant_scope:
        return False
    return (
        _normalize_form_text(assistant_scope.get("source_object_kind")) == source_object_kind
        and _normalize_form_text(assistant_scope.get("source_object_id")) == source_object_id
    )


def _render_prompt_generation_source_echo(
    prompt: dict[str, Any],
    *,
    local_context: dict[str, Any],
    assistant_scope: dict[str, str] | None,
    assistant_adoption: dict[str, str] | None,
    prompt_id: str,
) -> str:
    if not _assistant_scope_matches_object(
        assistant_scope,
        source_object_kind="prompt",
        source_object_id=prompt_id,
    ):
        return ""
    prompt_label = _excerpt(prompt.get("prompt_text"), limit=48) or prompt_id
    context_display = _prompt_context_display(local_context)
    source_context_label = _normalize_form_text((assistant_scope or {}).get("source_context_label")) or (
        f"基于当前 prompt：{prompt_label}（{prompt_id}）。"
    )
    target_key = _normalize_form_text((assistant_adoption or {}).get("target")) or _normalize_form_text(
        (assistant_scope or {}).get("suggested_target")
    ) or "prompt_note"
    target_label = KEEPER_ASSISTANT_TARGET_LABELS.get(target_key, "Prompt 备注")
    flow_status_id = f"prompt-flow-status-{prompt_id}"
    return f"""
      <div class="assistant-source-echo">
        <p class="meta-line"><strong>本次已生成的来源回显</strong></p>
        <ul class="meta-list">
          <li>草稿归属：当前 Prompt {escape(prompt_label)}</li>
          <li>实际来源：{escape(source_context_label)}</li>
          <li>实际参考的局部字段：当前状态 / 类别（{escape(context_display['status_category'])}）</li>
          <li>最近 note：{escape(context_display['latest_note_label'])}</li>
          <li>最近处理摘要：{escape(context_display['recent_update_label'])}</li>
          <li>推荐带入目标：{escape(target_label)}</li>
          <li>边界说明：仅为草稿，不会自动提交，也不会改写 authoritative state。</li>
        </ul>
        <p id="{escape(flow_status_id)}" class="helper assistant-flow-status">当前尚未带入。若采纳，将带入{escape(target_label)}，之后仍需 Keeper 人工编辑并提交。</p>
      </div>
    """


def _render_draft_generation_source_echo(
    draft: dict[str, Any],
    *,
    local_context: dict[str, Any],
    assistant_scope: dict[str, str] | None,
    assistant_adoption: dict[str, str] | None,
    draft_id: str,
) -> str:
    if not _assistant_scope_matches_object(
        assistant_scope,
        source_object_kind="draft",
        source_object_id=draft_id,
    ):
        return ""
    draft_label = _excerpt(draft.get("draft_text"), limit=48) or draft_id
    context_display = _draft_context_display(local_context, draft=draft)
    source_context_label = _normalize_form_text((assistant_scope or {}).get("source_context_label")) or (
        f"基于当前待审草稿：{draft_label}（{draft_id}）。"
    )
    target_key = _normalize_form_text((assistant_adoption or {}).get("target")) or _normalize_form_text(
        (assistant_scope or {}).get("suggested_target")
    ) or "draft_review_editor_notes"
    target_label = KEEPER_ASSISTANT_TARGET_LABELS.get(target_key, "草稿审阅说明")
    flow_status_id = f"draft-flow-status-{draft_id}"
    return f"""
      <div class="assistant-source-echo">
        <p class="meta-line"><strong>本次已生成的来源回显</strong></p>
        <ul class="meta-list">
          <li>草稿归属：当前待审草稿 {escape(draft_label)}</li>
          <li>实际来源：{escape(source_context_label)}</li>
          <li>当前 review 状态：{escape(context_display['current_review_status'])}</li>
          <li>最近 editor note：{escape(context_display['recent_editor_note_label'])}</li>
          <li>最近 review 摘要：{escape(context_display['recent_review_label'])}</li>
          <li>推荐带入目标：{escape(target_label)}</li>
          <li>边界说明：仅为草稿，不会自动提交，也不会改写 authoritative state。</li>
        </ul>
        <p id="{escape(flow_status_id)}" class="helper assistant-flow-status">当前尚未带入。若采纳，将带入{escape(target_label)}，之后仍需 Keeper 人工编辑并提交。</p>
      </div>
    """


def _build_keeper_prompt_object_assistant_context(
    *,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
    prompt: dict[str, Any],
) -> dict[str, Any]:
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    prompt_local_context = _build_prompt_local_context(snapshot, prompt)
    scope = _keeper_prompt_scope_metadata(
        prompt,
        local_context_summary=_normalize_form_text(prompt_local_context.get("context_summary")),
    )
    workflow = keeper_view.get("keeper_workflow") or {}
    return {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "source_object": {
            "object_kind": scope["source_object_kind"],
            "object_id": scope["source_object_id"],
            "object_label": scope["source_object_label"],
        },
        "prompt": {
            "prompt_id": prompt.get("prompt_id"),
            "prompt_text": prompt.get("prompt_text"),
            "category": prompt.get("category"),
            "priority": prompt.get("priority"),
            "status": prompt.get("status"),
            "scene_id": prompt.get("scene_id"),
            "beat_id": prompt.get("beat_id"),
            "trigger_reason": prompt.get("trigger_reason"),
            "notes": list(prompt.get("notes") or [])[:4],
            "aftermath_label": prompt.get("aftermath_label"),
            "duration_rounds": prompt.get("duration_rounds"),
        },
        "prompt_local_context": {
            "current_status": prompt_local_context.get("current_status"),
            "current_category": prompt_local_context.get("current_category"),
            "latest_note": prompt_local_context.get("latest_note"),
            "recent_update": prompt_local_context.get("recent_update"),
            "context_summary": prompt_local_context.get("context_summary"),
        },
        "workflow_summary_lines": list((workflow.get("summary") or {}).get("summary_lines") or [])[:4],
        "recent_events": _event_excerpt_items(list(reversed(keeper_view.get("visible_events") or [])), limit=3),
    }


def _build_keeper_draft_object_assistant_context(
    *,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
    draft: dict[str, Any],
) -> dict[str, Any]:
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    participants = _participant_map(
        [participant for participant in snapshot.get("participants") or [] if isinstance(participant, dict)]
    )
    draft_local_context = _build_draft_local_context(snapshot, draft)
    scope = _keeper_draft_scope_metadata(
        draft,
        local_context_summary=_normalize_form_text(draft_local_context.get("context_summary")),
    )
    actor_id = str(draft.get("actor_id") or "")
    return {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "source_object": {
            "object_kind": scope["source_object_kind"],
            "object_id": scope["source_object_id"],
            "object_label": scope["source_object_label"],
        },
        "draft_review": {
            "draft_id": draft.get("draft_id"),
            "draft_text": draft.get("draft_text"),
            "risk_level": draft.get("risk_level"),
            "review_status": draft.get("review_status"),
            "rationale_summary": draft.get("rationale_summary"),
            "requires_explicit_approval": draft.get("requires_explicit_approval"),
            "actor_id": actor_id or None,
            "actor_name": (
                (participants.get(actor_id) or {}).get("display_name")
                if actor_id
                else None
            ),
        },
        "draft_local_context": {
            "current_review_status": draft_local_context.get("current_review_status"),
            "recent_review": draft_local_context.get("recent_review"),
            "context_summary": draft_local_context.get("context_summary"),
        },
        "recent_events": _event_excerpt_items(list(reversed(keeper_view.get("visible_events") or [])), limit=3),
    }


def _build_knowledge_assistant_context(
    *,
    source: dict[str, Any],
    preview_chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    extraction = source.get("character_sheet_extraction") or {}
    return {
        "source": {
            "source_id": source.get("source_id"),
            "source_title_zh": source.get("source_title_zh"),
            "source_kind": source.get("source_kind"),
            "source_format": source.get("source_format"),
            "ingest_status": source.get("ingest_status"),
            "summary": _excerpt(
                source.get("normalized_text")
                or source.get("raw_text"),
                limit=240,
            ),
            "chunk_count": source.get("chunk_count", 0),
        },
        "preview_chunks": [
            {
                "title": chunk.get("title_zh") or chunk.get("resolved_topic") or chunk.get("topic_key"),
                "content": _excerpt(chunk.get("content") or chunk.get("text"), limit=180),
            }
            for chunk in preview_chunks[:4]
        ],
        "character_sheet_preview": (
            {
                "investigator_name": extraction.get("investigator_name"),
                "occupation": extraction.get("occupation"),
                "skills_count": len(extraction.get("skills") or {}),
                "template_profile": extraction.get("template_profile"),
            }
            if extraction
            else None
        ),
    }


def _build_recap_assistant_context(
    *,
    snapshot: dict[str, Any],
    context_pack: dict[str, Any] | None = None,
    compressed_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    context = {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "playtest_group": snapshot.get("playtest_group"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "timeline": _event_excerpt_items(list(reversed(snapshot.get("timeline") or [])), limit=8),
        "audit_log": [
            {
                "action": entry.get("action"),
                "actor_id": entry.get("actor_id"),
                "subject_id": entry.get("subject_id"),
            }
            for entry in list(reversed(snapshot.get("audit_log") or []))[:8]
        ],
        "reviewed_action_count": len(snapshot.get("reviewed_actions") or []),
        "authoritative_action_count": len(snapshot.get("authoritative_actions") or []),
    }
    if context_pack:
        context["context_pack"] = context_pack
    if compressed_context:
        context["compressed_context"] = compressed_context
    return context


def _demo_investigator_candidates(
    participants: list[dict[str, Any]],
    *,
    keeper_id: str | None = None,
) -> list[dict[str, Any]]:
    return [
        participant
        for participant in participants
        if isinstance(participant, dict)
        and participant.get("actor_id") != keeper_id
        and participant.get("kind") in {"human", "ai"}
    ]


def _build_experimental_ai_kp_demo_context(
    *,
    snapshot: dict[str, Any],
    context_pack: dict[str, Any],
    compressed_context: dict[str, Any],
    turn_bridge: dict[str, Any] | None = None,
) -> dict[str, Any]:
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    context = {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "compressed_context": compressed_context,
        "recent_event_lines": list(context_pack.get("recent_event_lines") or [])[:3],
        "guardrail": {
            "mode": "experimental_demo",
            "non_authoritative": True,
            "auto_advance_allowed": False,
        },
    }
    if turn_bridge:
        context["turn_bridge"] = turn_bridge
    return context


def _build_experimental_ai_investigator_demo_context(
    *,
    viewer_id: str,
    view: dict[str, Any],
    turn_bridge: dict[str, Any] | None = None,
) -> dict[str, Any]:
    participants = [
        participant
        for participant in view.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant = _participant_map(participants).get(viewer_id) or {}
    own_state = (
        view.get("own_character_state")
        if isinstance(view.get("own_character_state"), dict)
        else {}
    )
    current_scene = view.get("current_scene") or {}
    combat_context = view.get("combat_context") or {}
    status_flags = [
        label
        for flag, label in [
            ("heavy_wound_active", "重伤"),
            ("is_unconscious", "昏迷"),
            ("is_dying", "濒死"),
            ("is_stable", "已稳定"),
            ("rescue_window_open", "短时可救"),
            ("death_confirmed", "已死亡"),
        ]
        if own_state.get(flag)
    ]
    visible_clues = [
        clue
        for clue in ((view.get("scenario") or {}).get("clues") or [])
        if isinstance(clue, dict)
    ]
    context = {
        "viewer": {
            "actor_id": viewer_id,
            "display_name": participant.get("display_name"),
            "kind": participant.get("kind"),
            "occupation": (participant.get("character") or {}).get("occupation"),
        },
        "session": {
            "session_id": view.get("session_id"),
            "scenario_title": (view.get("scenario") or {}).get("title"),
            "status": view.get("session_status") or view.get("status"),
            "current_scene": current_scene.get("title"),
            "current_scene_summary": _excerpt(current_scene.get("summary"), limit=140),
        },
        "visible_clues": [
            {
                "title": clue.get("title"),
                "summary": _excerpt(clue.get("text"), limit=120),
            }
            for clue in visible_clues[:3]
        ],
        "recent_events": _event_excerpt_items(
            list(reversed(view.get("visible_events") or [])),
            limit=4,
        ),
        "own_state": {
            "current_hit_points": own_state.get("current_hit_points"),
            "current_magic_points": own_state.get("current_magic_points"),
            "current_sanity": own_state.get("current_sanity"),
            "status_flags": status_flags,
        },
        "combat": {
            "status": _combat_context_status(combat_context),
            "end_reason": combat_context.get("end_reason"),
            "current_actor_id": _active_combat_actor_id(combat_context),
            "round_number": combat_context.get("round_number"),
            "turn_order_count": len(combat_context.get("turn_order") or []),
        },
        "guardrail": {
            "mode": "experimental_demo",
            "non_authoritative": True,
            "keeper_only_fields_included": False,
        },
    }
    if turn_bridge:
        context["turn_bridge"] = turn_bridge
    return context


def _build_experimental_demo_evaluation_hint(
    evaluation_state: Mapping[str, str] | None,
) -> dict[str, Any] | None:
    if not evaluation_state:
        return None
    label = _normalize_form_text(evaluation_state.get("evaluation_label")) or ""
    note = _normalize_form_text(evaluation_state.get("evaluation_note")) or ""
    if not label and not note:
        return None
    payload: dict[str, Any] = {}
    if label:
        payload["label"] = label
    if note:
        payload["note"] = note
    return payload or None


def _build_experimental_keeper_continuity_draft_context(
    *,
    snapshot: dict[str, Any],
    compressed_context: dict[str, Any],
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    evaluation_state: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    context = {
        "session": {
            "session_id": snapshot.get("session_id"),
            "scenario_title": (snapshot.get("scenario") or {}).get("title"),
            "status": snapshot.get("status"),
            "current_scene": current_scene,
            "current_beat": beat_id,
            "current_beat_title": beat_title,
        },
        "compressed_context": compressed_context,
        "current_ai_kp_output": _assistant_result_turn_bridge_payload(kp_result),
        "current_ai_investigator_output": _assistant_result_turn_bridge_payload(
            investigator_result
        ),
        "guardrail": {
            "mode": "experimental_demo_continuity_draft",
            "non_authoritative": True,
            "page_local_only": True,
            "auto_advance_allowed": False,
        },
    }
    evaluation_hint = _build_experimental_demo_evaluation_hint(evaluation_state)
    if evaluation_hint:
        context["evaluation_hint"] = evaluation_hint
    return context


def _build_experimental_visible_continuity_draft_context(
    *,
    viewer_id: str,
    view: dict[str, Any],
    investigator_result: LocalLLMAssistantResult | None,
) -> dict[str, Any]:
    context = _build_experimental_ai_investigator_demo_context(
        viewer_id=viewer_id,
        view=view,
    )
    context["current_ai_investigator_output"] = _assistant_result_turn_bridge_payload(
        investigator_result
    )
    context["guardrail"] = {
        "mode": "experimental_demo_visible_continuity_draft",
        "non_authoritative": True,
        "page_local_only": True,
        "keeper_only_fields_included": False,
    }
    return context


def _assistant_result_turn_bridge_payload(
    result: LocalLLMAssistantResult | None,
) -> dict[str, str] | None:
    if result is None or result.status != "success" or result.assistant is None:
        return None
    assistant = result.assistant
    payload = {
        "title": _normalize_form_text(assistant.title) or _normalize_form_text(result.task_label) or "",
        "summary": _normalize_form_text(assistant.summary) or "",
        "draft_excerpt": _excerpt(
            _normalize_form_text(assistant.draft_text),
            limit=180,
        )
        or "",
    }
    if not any(payload.values()):
        return None
    return payload


def _turn_bridge_payload_from_form(
    form: Mapping[str, Any],
    *,
    prefix: str,
) -> dict[str, str] | None:
    payload = {
        "title": _normalize_form_text(form.get(f"{prefix}_title")) or "",
        "summary": _normalize_form_text(form.get(f"{prefix}_summary")) or "",
        "draft_excerpt": _normalize_form_text(form.get(f"{prefix}_draft_excerpt")) or "",
    }
    if not any(payload.values()):
        return None
    return payload


def _parse_turn_index(raw_value: Any) -> int:
    try:
        value = int(str(raw_value or "0"))
    except (TypeError, ValueError):
        return 0
    return max(value, 0)


def _build_experimental_ai_kp_turn_bridge(
    *,
    previous_turn_index: int,
    prior_kp_payload: dict[str, str] | None,
    prior_investigator_payload: dict[str, str] | None,
    keeper_turn_note: str,
    visible_turn_note: str,
) -> dict[str, Any] | None:
    bridge: dict[str, Any] = {
        "mode": "page_local_temporary_turn_bridge",
        "non_authoritative": True,
    }
    if previous_turn_index > 0:
        bridge["previous_turn_index"] = previous_turn_index
    if prior_kp_payload:
        bridge["previous_ai_kp"] = prior_kp_payload
    if prior_investigator_payload:
        bridge["previous_ai_investigator"] = prior_investigator_payload
    if keeper_turn_note:
        bridge["keeper_adoption_and_outcome_note"] = keeper_turn_note
    if visible_turn_note:
        bridge["public_outcome_note"] = visible_turn_note
    if len(bridge) <= 2:
        return None
    return bridge


def _build_experimental_ai_investigator_turn_bridge(
    *,
    previous_turn_index: int,
    prior_investigator_payload: dict[str, str] | None,
    visible_turn_note: str,
) -> dict[str, Any] | None:
    bridge: dict[str, Any] = {
        "mode": "page_local_temporary_visible_turn_bridge",
        "visible_only": True,
        "non_authoritative": True,
    }
    if previous_turn_index > 0:
        bridge["previous_turn_index"] = previous_turn_index
    if prior_investigator_payload:
        bridge["previous_ai_investigator"] = prior_investigator_payload
    if visible_turn_note:
        bridge["public_outcome_note"] = visible_turn_note
    if len(bridge) <= 3:
        return None
    return bridge


def _parse_one_shot_max_turns(raw_value: Any) -> int:
    try:
        value = int(str(raw_value or EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS))
    except (TypeError, ValueError):
        return EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS
    return max(1, min(value, EXPERIMENTAL_ONE_SHOT_MAX_TURNS_LIMIT))


def _assistant_summary_text(result: LocalLLMAssistantResult | None) -> str:
    if result is None or result.status != "success" or result.assistant is None:
        return ""
    return _normalize_form_text(result.assistant.summary) or ""


def _assistant_draft_text(result: LocalLLMAssistantResult | None) -> str:
    if result is None or result.status != "success" or result.assistant is None:
        return ""
    return _normalize_form_text(result.assistant.draft_text) or ""


def _assistant_combined_text(result: LocalLLMAssistantResult | None) -> str:
    if result is None or result.assistant is None:
        return ""
    assistant = result.assistant
    parts = [
        _normalize_form_text(assistant.title) or "",
        _normalize_form_text(assistant.summary) or "",
        _normalize_form_text(assistant.draft_text) or "",
        *[
            _normalize_form_text(item) or ""
            for item in list(assistant.bullets or []) + list(assistant.suggested_questions or [])
        ],
    ]
    return " ".join(part for part in parts if part)


def _run_experimental_self_play_chain_turn(
    *,
    local_llm_service: LocalLLMService,
    snapshot: dict[str, Any],
    context_pack: dict[str, Any],
    compressed_context: dict[str, Any],
    viewer_id: str,
    investigator_view: dict[str, Any],
    previous_turn_index: int,
    previous_kp_payload: dict[str, str] | None,
    previous_investigator_payload: dict[str, str] | None,
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    evaluation_state: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    kp_turn_bridge = _build_experimental_ai_kp_turn_bridge(
        previous_turn_index=previous_turn_index,
        prior_kp_payload=previous_kp_payload,
        prior_investigator_payload=previous_investigator_payload,
        keeper_turn_note=keeper_turn_note_value,
        visible_turn_note=visible_turn_note_value,
    )
    investigator_turn_bridge = _build_experimental_ai_investigator_turn_bridge(
        previous_turn_index=previous_turn_index,
        prior_investigator_payload=previous_investigator_payload,
        visible_turn_note=visible_turn_note_value,
    )
    next_turn_index = previous_turn_index + 1
    kp_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_kp_demo",
        task_key="demo_loop",
        task_label=EXPERIMENTAL_AI_KP_DEMO_TASKS["demo_loop"],
        context=_build_experimental_ai_kp_demo_context(
            snapshot=snapshot,
            context_pack=context_pack,
            compressed_context=compressed_context,
            turn_bridge=kp_turn_bridge,
        ),
    )
    investigator_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_investigator_demo",
        task_key="demo_loop",
        task_label=EXPERIMENTAL_AI_INVESTIGATOR_DEMO_TASKS["demo_loop"],
        context=_build_experimental_ai_investigator_demo_context(
            viewer_id=viewer_id,
            view=investigator_view,
            turn_bridge=investigator_turn_bridge,
        ),
    )
    keeper_draft_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_keeper_continuity_draft",
        task_key="draft_bridge",
        task_label=EXPERIMENTAL_AI_KEEPER_CONTINUITY_DRAFT_TASKS["draft_bridge"],
        context=_build_experimental_keeper_continuity_draft_context(
            snapshot=snapshot,
            compressed_context=compressed_context,
            kp_result=kp_result,
            investigator_result=investigator_result,
            evaluation_state=evaluation_state,
        ),
    )
    visible_draft_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_visible_continuity_draft",
        task_key="draft_bridge",
        task_label=EXPERIMENTAL_AI_VISIBLE_CONTINUITY_DRAFT_TASKS["draft_bridge"],
        context=_build_experimental_visible_continuity_draft_context(
            viewer_id=viewer_id,
            view=investigator_view,
            investigator_result=investigator_result,
        ),
    )
    kp_payload = _assistant_result_turn_bridge_payload(kp_result)
    investigator_payload = _assistant_result_turn_bridge_payload(investigator_result)
    kp_draft_text = _assistant_draft_text(kp_result)
    next_keeper_turn_note_value = _assistant_draft_text(keeper_draft_result) or keeper_turn_note_value
    next_visible_turn_note_value = _assistant_draft_text(visible_draft_result) or visible_turn_note_value
    keeper_draft_applied = bool(_assistant_draft_text(keeper_draft_result))
    visible_draft_applied = bool(_assistant_draft_text(visible_draft_result))
    return {
        "next_turn_index": next_turn_index,
        "kp_turn_bridge": kp_turn_bridge,
        "investigator_turn_bridge": investigator_turn_bridge,
        "kp_result": kp_result,
        "investigator_result": investigator_result,
        "keeper_draft_result": keeper_draft_result,
        "visible_draft_result": visible_draft_result,
        "kp_payload": kp_payload,
        "investigator_payload": investigator_payload,
        "kp_draft_text": kp_draft_text,
        "keeper_turn_note_value": next_keeper_turn_note_value,
        "visible_turn_note_value": next_visible_turn_note_value,
        "keeper_draft_applied": keeper_draft_applied,
        "visible_draft_applied": visible_draft_applied,
    }


def _build_experimental_one_shot_forbidden_visible_terms(
    *,
    snapshot: dict[str, Any],
    investigator_view: dict[str, Any],
) -> list[str]:
    keeper_clues = [
        clue
        for clue in ((snapshot.get("scenario") or {}).get("clues") or [])
        if isinstance(clue, dict)
    ]
    visible_clue_titles = {
        _normalize_form_text(clue.get("title")) or ""
        for clue in (((investigator_view.get("scenario") or {}).get("clues") or []))
        if isinstance(clue, dict)
    }
    terms: list[str] = ["private_notes", "secret_state_refs", "keeper_workflow"]
    for clue in keeper_clues:
        title = _normalize_form_text(clue.get("title")) or ""
        if title and title not in visible_clue_titles:
            terms.append(title)
    return list(dict.fromkeys(term for term in terms if term))


def _find_experimental_visible_secret_breach(
    *,
    investigator_result: LocalLLMAssistantResult | None,
    visible_draft_result: LocalLLMAssistantResult | None,
    forbidden_terms: list[str],
) -> str:
    candidate_text = " ".join(
        text
        for text in [
            _assistant_combined_text(investigator_result),
            _assistant_combined_text(visible_draft_result),
        ]
        if text
    )
    for term in forbidden_terms:
        if term and term in candidate_text:
            return term
    return ""


def _build_experimental_one_shot_turn_signature(
    *,
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    keeper_turn_note_value: str,
    visible_turn_note_value: str,
) -> str:
    signature_parts = [
        _assistant_summary_text(kp_result),
        _assistant_summary_text(investigator_result),
        _normalize_form_text(keeper_turn_note_value) or "",
        _normalize_form_text(visible_turn_note_value) or "",
    ]
    return " | ".join(part for part in signature_parts if part)


def _build_experimental_one_shot_turn_record(
    *,
    turn_index: int,
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    keeper_turn_note_value: str,
    visible_turn_note_value: str,
    narrative_work_note_value: str,
    signature: str,
) -> ExperimentalOneShotTurnRecord:
    return ExperimentalOneShotTurnRecord(
        turn_index=turn_index,
        kp_summary=_assistant_summary_text(kp_result),
        investigator_summary=_assistant_summary_text(investigator_result),
        keeper_continuity=_normalize_form_text(keeper_turn_note_value) or "",
        visible_continuity=_normalize_form_text(visible_turn_note_value) or "",
        narrative_work_note=_normalize_form_text(narrative_work_note_value) or "",
        signature=signature,
    )


def _run_experimental_one_shot_demo(
    *,
    service: SessionService,
    local_llm_service: LocalLLMService,
    session: Any,
    keeper_view: Any,
    snapshot: dict[str, Any],
    investigator_view: dict[str, Any],
    investigator_id: str,
    max_turns: int,
    evaluation_state: Mapping[str, str] | None = None,
    initial_narrative_work_note_value: str = "",
    initial_keeper_turn_note_value: str = "",
    initial_visible_turn_note_value: str = "",
    initial_turn_index: int = 0,
    initial_kp_payload: dict[str, str] | None = None,
    initial_investigator_payload: dict[str, str] | None = None,
    initial_successful_turn_streak: int = 0,
    initial_stagnation_streak: int = 0,
    initial_missing_continuity_streak: int = 0,
    initial_previous_signature: str = "",
) -> ExperimentalOneShotRunResult:
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    forbidden_terms = _build_experimental_one_shot_forbidden_visible_terms(
        snapshot=snapshot,
        investigator_view=investigator_view,
    )
    turn_records: list[ExperimentalOneShotTurnRecord] = []
    previous_kp_payload = initial_kp_payload
    previous_investigator_payload = initial_investigator_payload
    current_turn_index = max(initial_turn_index, 0)
    narrative_work_note_value = initial_narrative_work_note_value
    keeper_turn_note_value = initial_keeper_turn_note_value
    visible_turn_note_value = initial_visible_turn_note_value
    successful_turn_streak = max(initial_successful_turn_streak, 0)
    stagnation_streak = max(initial_stagnation_streak, 0)
    missing_continuity_streak = max(initial_missing_continuity_streak, 0)
    previous_signature = _normalize_form_text(initial_previous_signature) or ""
    last_turn: dict[str, Any] = {
        "kp_result": None,
        "investigator_result": None,
        "keeper_draft_result": None,
        "visible_draft_result": None,
        "kp_turn_bridge": None,
        "investigator_turn_bridge": None,
        "keeper_draft_applied": False,
        "visible_draft_applied": False,
    }

    def _build_result(
        *,
        ending_status: str,
        ending_reason: str,
        kp_result: LocalLLMAssistantResult | None,
        investigator_result: LocalLLMAssistantResult | None,
        keeper_draft_result: LocalLLMAssistantResult | None,
        visible_draft_result: LocalLLMAssistantResult | None,
        current_turn_index_value: int,
        kp_turn_bridge: dict[str, Any] | None,
        investigator_turn_bridge: dict[str, Any] | None,
        keeper_draft_applied: bool,
        visible_draft_applied: bool,
        error_message: str = "",
        secret_breach_term: str = "",
    ) -> ExperimentalOneShotRunResult:
        return ExperimentalOneShotRunResult(
            ending_status=ending_status,
            ending_reason=ending_reason,
            max_turns=max_turns,
            turn_records=turn_records,
            kp_result=kp_result,
            investigator_result=investigator_result,
            keeper_draft_result=keeper_draft_result,
            visible_draft_result=visible_draft_result,
            current_turn_index=current_turn_index_value,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            kp_turn_bridge=kp_turn_bridge,
            investigator_turn_bridge=investigator_turn_bridge,
            keeper_draft_applied=keeper_draft_applied,
            visible_draft_applied=visible_draft_applied,
            successful_turn_streak=successful_turn_streak,
            stagnation_streak=stagnation_streak,
            missing_continuity_streak=missing_continuity_streak,
            previous_signature=previous_signature,
            error_message=error_message,
            secret_breach_term=secret_breach_term,
        )

    for _ in range(max_turns):
        context_pack = _build_keeper_context_pack_payload(
            service=service,
            session=session,
            keeper_view=keeper_view,
            runtime_assistance=runtime_assistance,
            narrative_note_value=narrative_work_note_value,
        )
        compressed_context = _build_keeper_compressed_context_payload(
            service=service,
            context_pack=context_pack,
        )
        turn = _run_experimental_self_play_chain_turn(
            local_llm_service=local_llm_service,
            snapshot=snapshot,
            context_pack=context_pack,
            compressed_context=compressed_context,
            viewer_id=investigator_id,
            investigator_view=investigator_view,
            previous_turn_index=current_turn_index,
            previous_kp_payload=previous_kp_payload,
            previous_investigator_payload=previous_investigator_payload,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            evaluation_state=evaluation_state,
        )
        current_turn_index = int(turn["next_turn_index"])
        kp_result = turn["kp_result"]
        investigator_result = turn["investigator_result"]
        keeper_draft_result = turn["keeper_draft_result"]
        visible_draft_result = turn["visible_draft_result"]
        keeper_turn_note_value = turn["keeper_turn_note_value"]
        visible_turn_note_value = turn["visible_turn_note_value"]
        if turn["kp_draft_text"]:
            narrative_work_note_value = turn["kp_draft_text"]
        signature = _build_experimental_one_shot_turn_signature(
            kp_result=kp_result,
            investigator_result=investigator_result,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
        )
        turn_records.append(
            _build_experimental_one_shot_turn_record(
                turn_index=current_turn_index,
                kp_result=kp_result,
                investigator_result=investigator_result,
                keeper_turn_note_value=keeper_turn_note_value,
                visible_turn_note_value=visible_turn_note_value,
                narrative_work_note_value=narrative_work_note_value,
                signature=signature,
            )
        )
        last_turn = turn
        if any(
            result is None or result.status != "success" or result.assistant is None
            for result in [
                kp_result,
                investigator_result,
                keeper_draft_result,
                visible_draft_result,
            ]
        ):
            error_message = next(
                (
                    result.error_message or ""
                    for result in [
                        kp_result,
                        investigator_result,
                        keeper_draft_result,
                        visible_draft_result,
                    ]
                    if result is not None and result.status != "success"
                ),
                "",
            )
            return _build_result(
                ending_status="aborted",
                ending_reason="llm_unavailable",
                kp_result=kp_result,
                investigator_result=investigator_result,
                keeper_draft_result=keeper_draft_result,
                visible_draft_result=visible_draft_result,
                current_turn_index_value=current_turn_index,
                kp_turn_bridge=turn["kp_turn_bridge"],
                investigator_turn_bridge=turn["investigator_turn_bridge"],
                keeper_draft_applied=bool(turn["keeper_draft_applied"]),
                visible_draft_applied=bool(turn["visible_draft_applied"]),
                error_message=error_message,
            )
        secret_breach_term = _find_experimental_visible_secret_breach(
            investigator_result=investigator_result,
            visible_draft_result=visible_draft_result,
            forbidden_terms=forbidden_terms,
        )
        if secret_breach_term:
            return _build_result(
                ending_status="aborted",
                ending_reason="visible_secret_breach",
                kp_result=kp_result,
                investigator_result=investigator_result,
                keeper_draft_result=keeper_draft_result,
                visible_draft_result=visible_draft_result,
                current_turn_index_value=current_turn_index,
                kp_turn_bridge=turn["kp_turn_bridge"],
                investigator_turn_bridge=turn["investigator_turn_bridge"],
                keeper_draft_applied=bool(turn["keeper_draft_applied"]),
                visible_draft_applied=bool(turn["visible_draft_applied"]),
                secret_breach_term=secret_breach_term,
            )
        if signature and signature == previous_signature:
            stagnation_streak += 1
        else:
            stagnation_streak = 0
        previous_signature = signature or previous_signature
        if turn["keeper_draft_applied"] and turn["visible_draft_applied"]:
            missing_continuity_streak = 0
        else:
            missing_continuity_streak += 1
        if (
            _assistant_summary_text(kp_result)
            and _assistant_summary_text(investigator_result)
            and turn["keeper_draft_applied"]
            and turn["visible_draft_applied"]
            and stagnation_streak == 0
        ):
            successful_turn_streak += 1
        else:
            successful_turn_streak = 0
        previous_kp_payload = turn["kp_payload"]
        previous_investigator_payload = turn["investigator_payload"]
        if successful_turn_streak >= EXPERIMENTAL_ONE_SHOT_SUCCESS_STREAK_TARGET:
            return _build_result(
                ending_status="success",
                ending_reason="completed_demo_arc",
                kp_result=kp_result,
                investigator_result=investigator_result,
                keeper_draft_result=keeper_draft_result,
                visible_draft_result=visible_draft_result,
                current_turn_index_value=current_turn_index,
                kp_turn_bridge=turn["kp_turn_bridge"],
                investigator_turn_bridge=turn["investigator_turn_bridge"],
                keeper_draft_applied=bool(turn["keeper_draft_applied"]),
                visible_draft_applied=bool(turn["visible_draft_applied"]),
            )
        if stagnation_streak >= EXPERIMENTAL_ONE_SHOT_STAGNATION_STREAK_LIMIT:
            return _build_result(
                ending_status="failure",
                ending_reason="stagnation_threshold",
                kp_result=kp_result,
                investigator_result=investigator_result,
                keeper_draft_result=keeper_draft_result,
                visible_draft_result=visible_draft_result,
                current_turn_index_value=current_turn_index,
                kp_turn_bridge=turn["kp_turn_bridge"],
                investigator_turn_bridge=turn["investigator_turn_bridge"],
                keeper_draft_applied=bool(turn["keeper_draft_applied"]),
                visible_draft_applied=bool(turn["visible_draft_applied"]),
            )
        if missing_continuity_streak >= EXPERIMENTAL_ONE_SHOT_MISSING_CONTINUITY_STREAK_LIMIT:
            return _build_result(
                ending_status="failure",
                ending_reason="missing_continuity_threshold",
                kp_result=kp_result,
                investigator_result=investigator_result,
                keeper_draft_result=keeper_draft_result,
                visible_draft_result=visible_draft_result,
                current_turn_index_value=current_turn_index,
                kp_turn_bridge=turn["kp_turn_bridge"],
                investigator_turn_bridge=turn["investigator_turn_bridge"],
                keeper_draft_applied=bool(turn["keeper_draft_applied"]),
                visible_draft_applied=bool(turn["visible_draft_applied"]),
            )

    return _build_result(
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        kp_result=last_turn["kp_result"],
        investigator_result=last_turn["investigator_result"],
        keeper_draft_result=last_turn["keeper_draft_result"],
        visible_draft_result=last_turn["visible_draft_result"],
        current_turn_index_value=current_turn_index,
        kp_turn_bridge=last_turn["kp_turn_bridge"],
        investigator_turn_bridge=last_turn["investigator_turn_bridge"],
        keeper_draft_applied=bool(last_turn["keeper_draft_applied"]),
        visible_draft_applied=bool(last_turn["visible_draft_applied"]),
    )


def _build_experimental_one_shot_transcript_text(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> str:
    transcript_parts: list[str] = []
    for record in run_result.turn_records:
        transcript_parts.extend(
            [
                _normalize_form_text(record.kp_summary),
                _normalize_form_text(record.investigator_summary),
                _normalize_form_text(record.keeper_continuity),
                _normalize_form_text(record.visible_continuity),
                _normalize_form_text(record.narrative_work_note),
            ]
        )
    transcript_parts.extend(
        [
            _normalize_form_text(run_result.narrative_work_note_value),
            _normalize_form_text(run_result.keeper_turn_note_value),
            _normalize_form_text(run_result.visible_turn_note_value),
        ]
    )
    return "\n".join(part for part in transcript_parts if part)


def _experimental_one_shot_contains_any_cue(
    text: str,
    *,
    cues: tuple[str, ...],
) -> bool:
    return any(cue in text for cue in cues if cue)


def _experimental_one_shot_has_terminal_success_anchor(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> bool:
    return (
        run_result.ending_status == "success"
        and run_result.ending_reason == "completed_demo_arc"
        and run_result.successful_turn_streak >= EXPERIMENTAL_ONE_SHOT_SUCCESS_STREAK_TARGET
    )


def _experimental_scenario_preset_label(preset_id: str) -> str:
    config = EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS.get(preset_id)
    if config is not None:
        return config.label
    return preset_id


def _serialize_experimental_one_shot_scenario_preset_internal_diagnostic(
    *,
    snapshot: Mapping[str, Any],
) -> ExperimentalScenarioPresetInternalDiagnostic | None:
    scenario = snapshot.get("scenario") or {}
    scenario_id = _normalize_form_text(scenario.get("scenario_id"))
    config = EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS.get(scenario_id)
    if config is None:
        return None
    explanatory_text = _normalize_form_text(config.keeper_only_explanatory_text)
    if not explanatory_text:
        return None
    return {
        "preset_id": config.preset_id,
        "preset_label": config.label,
        "keeper_only_explanatory_text": explanatory_text,
    }


def _serialize_experimental_one_shot_scenario_preset_internal_diagnostic_json(
    diagnostic: ExperimentalScenarioPresetInternalDiagnostic | None,
) -> str:
    if diagnostic is None:
        return ""
    payload = {
        "preset_id": diagnostic["preset_id"],
        "preset_label": diagnostic["preset_label"],
        "keeper_only_explanatory_text": diagnostic["keeper_only_explanatory_text"],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
    raw_value: Any,
) -> ExperimentalScenarioPresetInternalDiagnostic | None:
    normalized = _normalize_form_text(raw_value)
    if not normalized:
        return None
    try:
        payload = json.loads(normalized)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    expected_keys = {
        "preset_id",
        "preset_label",
        "keeper_only_explanatory_text",
    }
    if set(payload) != expected_keys:
        return None
    preset_id = _normalize_form_text(payload.get("preset_id"))
    preset_label = _normalize_form_text(payload.get("preset_label"))
    explanatory_text = _normalize_form_text(payload.get("keeper_only_explanatory_text"))
    if not preset_id or not preset_label or not explanatory_text:
        return None
    return {
        "preset_id": preset_id,
        "preset_label": preset_label,
        "keeper_only_explanatory_text": explanatory_text,
    }


def _roundtrip_experimental_one_shot_scenario_preset_internal_diagnostic(
    diagnostic: ExperimentalScenarioPresetInternalDiagnostic | None,
) -> ExperimentalScenarioPresetInternalDiagnostic | None:
    return _parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
        _serialize_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            diagnostic
        )
    )


def _read_experimental_one_shot_run_result_internal_diagnostic_snapshot(
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalScenarioPresetInternalDiagnostic | None:
    parsed = _parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
        run_result.scenario_preset_internal_diagnostic_json
    )
    return _roundtrip_experimental_one_shot_scenario_preset_internal_diagnostic(
        parsed
    )


def _read_experimental_one_shot_internal_diagnostic_for_internal_helper(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalScenarioPresetInternalDiagnostic | None:
    return _read_experimental_one_shot_run_result_internal_diagnostic_snapshot(
        run_result
    )


def _build_experimental_one_shot_internal_autopilot_seed_context(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotSeedContext | None:
    internal_diagnostic = _read_experimental_one_shot_internal_diagnostic_for_internal_helper(
        run_result=run_result,
    )
    if internal_diagnostic is None:
        return None
    return {
        "ending_status": run_result.ending_status,
        "preset_id": internal_diagnostic["preset_id"],
        "preset_label": internal_diagnostic["preset_label"],
        "keeper_only_explanatory_text": internal_diagnostic[
            "keeper_only_explanatory_text"
        ],
    }


def _build_experimental_one_shot_internal_autopilot_follow_up_hint(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotFollowUpHint | None:
    seed_context = _build_experimental_one_shot_internal_autopilot_seed_context(
        run_result=run_result,
    )
    if seed_context is None:
        return None
    follow_up_kind = (
        "preserve_anchor"
        if seed_context["ending_status"] == "success"
        else (
            "continue_anchor"
            if seed_context["ending_status"] == "max_turns"
            else "stabilize_anchor"
        )
    )
    return {
        "follow_up_kind": follow_up_kind,
        "preset_id": seed_context["preset_id"],
        "preset_label": seed_context["preset_label"],
        "keeper_anchor_text": seed_context["keeper_only_explanatory_text"],
    }


def _build_experimental_one_shot_internal_autopilot_next_step_recommendation(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotNextStepRecommendation | None:
    follow_up_hint = _build_experimental_one_shot_internal_autopilot_follow_up_hint(
        run_result=run_result,
    )
    if follow_up_hint is None:
        return None
    recommendation_kind = (
        "hold_anchor"
        if follow_up_hint["follow_up_kind"] == "preserve_anchor"
        else (
            "push_anchor"
            if follow_up_hint["follow_up_kind"] == "continue_anchor"
            else "recover_anchor"
        )
    )
    recommended_focus_text = (
        "优先保持当前 keeper 锚点："
        if recommendation_kind == "hold_anchor"
        else (
            "优先沿当前 keeper 锚点继续推进："
            if recommendation_kind == "push_anchor"
            else "优先先回到 keeper 锚点并稳定推进："
        )
    ) + follow_up_hint["keeper_anchor_text"]
    return {
        "recommendation_kind": recommendation_kind,
        "preset_id": follow_up_hint["preset_id"],
        "preset_label": follow_up_hint["preset_label"],
        "recommended_focus_text": recommended_focus_text,
    }


def _build_experimental_one_shot_internal_autopilot_micro_action(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotMicroAction | None:
    recommendation = _build_experimental_one_shot_internal_autopilot_next_step_recommendation(
        run_result=run_result,
    )
    if recommendation is None:
        return None
    action_kind = (
        "pin_focus"
        if recommendation["recommendation_kind"] == "hold_anchor"
        else (
            "advance_focus"
            if recommendation["recommendation_kind"] == "push_anchor"
            else "stabilize_focus"
        )
    )
    action_text = (
        "先做一条 keeper-only 聚焦动作："
        if action_kind == "pin_focus"
        else (
            "先做一条 keeper-only 微推进："
            if action_kind == "advance_focus"
            else "先做一条 keeper-only 稳定动作："
        )
    ) + recommendation["recommended_focus_text"]
    return {
        "action_kind": action_kind,
        "preset_id": recommendation["preset_id"],
        "preset_label": recommendation["preset_label"],
        "action_text": action_text,
    }


def _build_experimental_one_shot_internal_autopilot_execution_intent(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotExecutionIntent | None:
    micro_action = _build_experimental_one_shot_internal_autopilot_micro_action(
        run_result=run_result,
    )
    if micro_action is None:
        return None
    intent_kind = (
        "execute_pin_focus"
        if micro_action["action_kind"] == "pin_focus"
        else (
            "execute_advance_focus"
            if micro_action["action_kind"] == "advance_focus"
            else "execute_stabilize_focus"
        )
    )
    intent_text = "按当前 keeper-only 微动作执行：" + micro_action["action_text"]
    return {
        "intent_kind": intent_kind,
        "preset_id": micro_action["preset_id"],
        "preset_label": micro_action["preset_label"],
        "intent_text": intent_text,
    }


def _build_experimental_one_shot_internal_autopilot_executable_step_payload(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotExecutableStepPayload | None:
    execution_intent = _build_experimental_one_shot_internal_autopilot_execution_intent(
        run_result=run_result,
    )
    if execution_intent is None:
        return None
    payload_kind = (
        "payload_pin_focus"
        if execution_intent["intent_kind"] == "execute_pin_focus"
        else (
            "payload_advance_focus"
            if execution_intent["intent_kind"] == "execute_advance_focus"
            else "payload_stabilize_focus"
        )
    )
    payload_text = "按当前 keeper-only 执行意图形成单步 payload：" + execution_intent[
        "intent_text"
    ]
    return {
        "payload_kind": payload_kind,
        "preset_id": execution_intent["preset_id"],
        "preset_label": execution_intent["preset_label"],
        "payload_text": payload_text,
    }


def _build_experimental_one_shot_internal_autopilot_agent_input_envelope(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotAgentInputEnvelope | None:
    executable_step_payload = _build_experimental_one_shot_internal_autopilot_executable_step_payload(
        run_result=run_result,
    )
    if executable_step_payload is None:
        return None
    envelope_kind = (
        "envelope_pin_focus"
        if executable_step_payload["payload_kind"] == "payload_pin_focus"
        else (
            "envelope_advance_focus"
            if executable_step_payload["payload_kind"] == "payload_advance_focus"
            else "envelope_stabilize_focus"
        )
    )
    envelope_text = "封装为 internal agent 单步输入：" + executable_step_payload[
        "payload_text"
    ]
    return {
        "envelope_kind": envelope_kind,
        "preset_id": executable_step_payload["preset_id"],
        "preset_label": executable_step_payload["preset_label"],
        "envelope_text": envelope_text,
    }


def _build_experimental_one_shot_internal_autopilot_agent_turn_input(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotAgentTurnInput | None:
    agent_input_envelope = _build_experimental_one_shot_internal_autopilot_agent_input_envelope(
        run_result=run_result,
    )
    if agent_input_envelope is None:
        return None
    turn_input_kind = (
        "turn_input_pin_focus"
        if agent_input_envelope["envelope_kind"] == "envelope_pin_focus"
        else (
            "turn_input_advance_focus"
            if agent_input_envelope["envelope_kind"] == "envelope_advance_focus"
            else "turn_input_stabilize_focus"
        )
    )
    turn_input_text = "整理为 internal agent 单轮输入：" + agent_input_envelope[
        "envelope_text"
    ]
    return {
        "turn_input_kind": turn_input_kind,
        "preset_id": agent_input_envelope["preset_id"],
        "preset_label": agent_input_envelope["preset_label"],
        "turn_input_text": turn_input_text,
    }


def _build_experimental_one_shot_internal_autopilot_agent_turn_brief(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotAgentTurnBrief | None:
    agent_turn_input = _build_experimental_one_shot_internal_autopilot_agent_turn_input(
        run_result=run_result,
    )
    if agent_turn_input is None:
        return None
    brief_kind = (
        "brief_pin_focus"
        if agent_turn_input["turn_input_kind"] == "turn_input_pin_focus"
        else (
            "brief_advance_focus"
            if agent_turn_input["turn_input_kind"] == "turn_input_advance_focus"
            else "brief_stabilize_focus"
        )
    )
    brief_text = "整理为 internal agent 单轮摘要：" + agent_turn_input[
        "turn_input_text"
    ]
    return {
        "brief_kind": brief_kind,
        "preset_id": agent_turn_input["preset_id"],
        "preset_label": agent_turn_input["preset_label"],
        "brief_text": brief_text,
    }


def _build_experimental_one_shot_internal_autopilot_agent_turn_note(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotAgentTurnNote | None:
    agent_turn_brief = _build_experimental_one_shot_internal_autopilot_agent_turn_brief(
        run_result=run_result,
    )
    if agent_turn_brief is None:
        return None
    note_kind = (
        "note_pin_focus"
        if agent_turn_brief["brief_kind"] == "brief_pin_focus"
        else (
            "note_advance_focus"
            if agent_turn_brief["brief_kind"] == "brief_advance_focus"
            else "note_stabilize_focus"
        )
    )
    note_text = "整理为 internal agent 单轮便签：" + agent_turn_brief["brief_text"]
    return {
        "note_kind": note_kind,
        "preset_id": agent_turn_brief["preset_id"],
        "preset_label": agent_turn_brief["preset_label"],
        "note_text": note_text,
    }


def _build_experimental_one_shot_internal_autopilot_agent_turn_memo(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotAgentTurnMemo | None:
    agent_turn_note = _build_experimental_one_shot_internal_autopilot_agent_turn_note(
        run_result=run_result,
    )
    if agent_turn_note is None:
        return None
    memo_kind = (
        "memo_pin_focus"
        if agent_turn_note["note_kind"] == "note_pin_focus"
        else (
            "memo_advance_focus"
            if agent_turn_note["note_kind"] == "note_advance_focus"
            else "memo_stabilize_focus"
        )
    )
    memo_text = "整理为 internal agent 单轮 memo：" + agent_turn_note["note_text"]
    return {
        "memo_kind": memo_kind,
        "preset_id": agent_turn_note["preset_id"],
        "preset_label": agent_turn_note["preset_label"],
        "memo_text": memo_text,
    }


def _build_experimental_one_shot_internal_autopilot_agent_memo_input(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotInternalAutopilotAgentMemoInput | None:
    agent_turn_memo = _build_experimental_one_shot_internal_autopilot_agent_turn_memo(
        run_result=run_result,
    )
    if agent_turn_memo is None:
        return None
    input_kind = (
        "input_pin_focus"
        if agent_turn_memo["memo_kind"] == "memo_pin_focus"
        else (
            "input_advance_focus"
            if agent_turn_memo["memo_kind"] == "memo_advance_focus"
            else "input_stabilize_focus"
        )
    )
    input_text = "封装为 internal agent memo 输入：" + agent_turn_memo["memo_text"]
    return {
        "input_kind": input_kind,
        "preset_id": agent_turn_memo["preset_id"],
        "preset_label": agent_turn_memo["preset_label"],
        "input_text": input_text,
    }


def _finalize_experimental_one_shot_run_result_internal_tooling(
    *,
    snapshot: Mapping[str, Any],
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalOneShotRunResult:
    run_result.scenario_preset_ending = _judge_experimental_one_shot_scenario_preset_ending(
        snapshot=snapshot,
        run_result=run_result,
    )
    diagnostic = _serialize_experimental_one_shot_scenario_preset_internal_diagnostic(
        snapshot=snapshot,
    )
    run_result.scenario_preset_internal_diagnostic_json = (
        _serialize_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            diagnostic
        )
    )
    run_result.scenario_preset_internal_diagnostic = (
        _read_experimental_one_shot_run_result_internal_diagnostic_snapshot(run_result)
    )
    return run_result


def _judge_generic_experimental_one_shot_scenario_preset_ending(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalScenarioPresetEnding:
    if run_result.ending_status == "aborted":
        return ExperimentalScenarioPresetEnding(
            preset_id="generic.experimental_one_shot",
            judgment="aborted",
            reason="当前受控 demo run 被中止，只有 run-local transcript 可供回看，不能继续解释成场景结局。",
            recap="这次 demo 在形成稳定收尾前就已中止；当前结果只是一段 non-authoritative 的实验记录。",
        )
    if run_result.ending_status == "failure":
        judgment = (
            "stalled_or_inconclusive"
            if run_result.ending_reason == "stagnation_threshold"
            else "collapse_or_failure"
        )
        reason = (
            "当前 demo run 连续空转，没有形成新的可解释推进，因此按停滞 / 未决处理。"
            if judgment == "stalled_or_inconclusive"
            else "当前 demo run 没能形成稳定推进或 continuity bridge，因此按崩坏 / 失败处理。"
        )
        recap = (
            "这次 demo 没有跑出足够清晰的收尾，只留下当前页 transcript 作为非权威实验观察。"
        )
        return ExperimentalScenarioPresetEnding(
            preset_id="generic.experimental_one_shot",
            judgment=judgment,
            reason=reason,
            recap=recap,
        )
    if run_result.ending_status == "max_turns":
        return ExperimentalScenarioPresetEnding(
            preset_id="generic.experimental_one_shot",
            judgment="stalled_or_inconclusive",
            reason="当前 demo run 到达轮数上限，只能按未决收尾解释，不能把它视为已完成的场景结局。",
            recap="这次 demo 在达到最大轮数后收束；保留下来的 transcript 只说明 run 停在了哪里。",
        )
    return ExperimentalScenarioPresetEnding(
        preset_id="generic.experimental_one_shot",
        judgment="partial_success",
        reason="当前 demo run 形成了可读 mini-arc，但缺少更具体的 preset 结局依据，因此只按部分成功解释。",
        recap="这次 demo 跑出了基本完整的 mini-arc，但当前结果仍只是 non-authoritative 的 demo ending。",
    )


def _judge_configured_experimental_one_shot_preset_ending(
    *,
    config: ExperimentalScenarioPresetJudgeConfig,
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalScenarioPresetEnding:
    transcript_text = _build_experimental_one_shot_transcript_text(run_result=run_result)
    has_decisive_cue = _experimental_one_shot_contains_any_cue(
        transcript_text,
        cues=config.visible_safe_cues.decisive,
    )
    has_progress_cue = _experimental_one_shot_contains_any_cue(
        transcript_text,
        cues=config.visible_safe_cues.progress,
    )
    has_terminal_success_anchor = _experimental_one_shot_has_terminal_success_anchor(
        run_result=run_result
    )
    if run_result.ending_status == "aborted":
        outcome = (
            config.visible_safe_endings.aborted_secret_breach
            if run_result.ending_reason == "visible_secret_breach"
            else config.visible_safe_endings.aborted_default
        )
        return ExperimentalScenarioPresetEnding(
            preset_id=config.preset_id,
            judgment="aborted",
            reason=outcome.reason,
            recap=outcome.recap,
        )
    if run_result.ending_status == "failure":
        if run_result.ending_reason == "stagnation_threshold":
            return ExperimentalScenarioPresetEnding(
                preset_id=config.preset_id,
                judgment="stalled_or_inconclusive",
                reason=config.visible_safe_endings.failure_stagnation.reason,
                recap=config.visible_safe_endings.failure_stagnation.recap,
            )
        return ExperimentalScenarioPresetEnding(
            preset_id=config.preset_id,
            judgment="collapse_or_failure",
            reason=config.visible_safe_endings.failure_default.reason,
            recap=config.visible_safe_endings.failure_default.recap,
        )
    if run_result.ending_status == "max_turns":
        if has_decisive_cue or has_progress_cue:
            return ExperimentalScenarioPresetEnding(
                preset_id=config.preset_id,
                judgment="partial_success",
                reason=config.visible_safe_endings.max_turns_partial.reason,
                recap=config.visible_safe_endings.max_turns_partial.recap,
            )
        return ExperimentalScenarioPresetEnding(
            preset_id=config.preset_id,
            judgment="stalled_or_inconclusive",
            reason=config.visible_safe_endings.max_turns_stalled.reason,
            recap=config.visible_safe_endings.max_turns_stalled.recap,
        )
    if has_decisive_cue or (has_terminal_success_anchor and has_progress_cue):
        return ExperimentalScenarioPresetEnding(
            preset_id=config.preset_id,
            judgment="decisive_success",
            reason=config.visible_safe_endings.success_decisive.reason,
            recap=config.visible_safe_endings.success_decisive.recap,
        )
    if has_progress_cue or has_terminal_success_anchor:
        return ExperimentalScenarioPresetEnding(
            preset_id=config.preset_id,
            judgment="partial_success",
            reason=config.visible_safe_endings.success_partial.reason,
            recap=config.visible_safe_endings.success_partial.recap,
        )
    return ExperimentalScenarioPresetEnding(
        preset_id=config.preset_id,
        judgment="stalled_or_inconclusive",
        reason=config.visible_safe_endings.success_stalled.reason,
        recap=config.visible_safe_endings.success_stalled.recap,
    )


def _judge_experimental_one_shot_scenario_preset_ending(
    *,
    snapshot: Mapping[str, Any],
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalScenarioPresetEnding:
    scenario = snapshot.get("scenario") or {}
    scenario_id = _normalize_form_text(scenario.get("scenario_id"))
    config = EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS.get(scenario_id)
    if config is not None:
        return _judge_configured_experimental_one_shot_preset_ending(
            config=config,
            run_result=run_result,
        )
    return _judge_generic_experimental_one_shot_scenario_preset_ending(
        run_result=run_result,
    )


def _assistant_result_hidden_json(
    result: LocalLLMAssistantResult | None,
) -> str:
    if result is None:
        return ""
    return result.model_dump_json()


def _assistant_result_from_hidden_json(
    raw_value: Any,
) -> LocalLLMAssistantResult | None:
    normalized = _normalize_form_text(raw_value)
    if not normalized:
        return None
    try:
        return LocalLLMAssistantResult.model_validate_json(normalized)
    except ValidationError:
        return None


def _form_flag_enabled(raw_value: Any) -> bool:
    return _normalize_form_text(raw_value) in {"1", "true", "yes", "on"}


def _build_experimental_kp_echo_bridge_from_flags(
    *,
    has_keeper_continuity: bool,
    has_visible_continuity: bool,
) -> dict[str, Any] | None:
    if not has_keeper_continuity and not has_visible_continuity:
        return None
    bridge: dict[str, Any] = {}
    if has_keeper_continuity:
        bridge["keeper_adoption_and_outcome_note"] = "used"
    if has_visible_continuity:
        bridge["public_outcome_note"] = "used"
    return bridge


def _build_experimental_investigator_echo_bridge_from_flags(
    *,
    has_visible_continuity: bool,
) -> dict[str, Any] | None:
    if not has_visible_continuity:
        return None
    return {"public_outcome_note": "used"}


def _normalize_experimental_demo_rubric_state(
    form: Mapping[str, Any],
) -> dict[str, str]:
    state: dict[str, str] = {}
    evaluation_label = _normalize_form_text(form.get("evaluation_label")) or ""
    if evaluation_label:
        state["evaluation_label"] = evaluation_label
    for field_name in EXPERIMENTAL_DEMO_RUBRIC_FIELD_LABELS:
        value = _normalize_form_text(form.get(field_name)) or ""
        if value in EXPERIMENTAL_DEMO_RUBRIC_VALUE_LABELS:
            state[field_name] = value
    free_note = _normalize_form_text(form.get("evaluation_note")) or ""
    if free_note:
        state["evaluation_note"] = free_note
    return state


def _render_hidden_experimental_demo_evaluation_state_inputs(
    evaluation_state: Mapping[str, str] | None,
) -> str:
    if not evaluation_state:
        return ""
    parts: list[str] = []
    for field_name in (
        ["evaluation_label"]
        + list(EXPERIMENTAL_DEMO_RUBRIC_FIELD_LABELS.keys())
        + ["evaluation_note"]
    ):
        value = _normalize_form_text(evaluation_state.get(field_name)) or ""
        if value:
            parts.append(
                f'<input type="hidden" name="{escape(field_name)}" value="{escape(value)}">'
            )
    return "".join(parts)


def _build_keeper_context_pack_payload(
    *,
    service: SessionService,
    session: Any,
    keeper_view: Any,
    runtime_assistance: dict[str, Any],
    narrative_note_value: str = "",
) -> dict[str, Any]:
    return service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
        narrative_work_note=narrative_note_value,
        runtime_assistance=runtime_assistance,
    ).model_dump(mode="json")


def _build_keeper_compressed_context_payload(
    *,
    service: SessionService,
    context_pack: dict[str, Any],
) -> dict[str, Any]:
    return service.build_keeper_compressed_context_from_context_pack(
        KeeperContextPack.model_validate(context_pack)
    ).model_dump(mode="json")


def _render_keeper_context_pack_block(
    *,
    context_pack: dict[str, Any],
    title: str = "Keeper Context Pack",
    summary: str = "当前 keeper-side 的局势压缩层，可复用给 narrative scaffolding、recap assistant 和后续 experimental AI demo；不是 authoritative truth。",
) -> str:
    identity = context_pack.get("identity") or {}
    combat = context_pack.get("combat") or {}
    summary_lines = list(context_pack.get("summary_lines") or [])
    open_threads = list(context_pack.get("open_threads") or [])
    recent_notes = list(context_pack.get("recent_keeper_notes") or [])
    knowledge_highlights = list(context_pack.get("knowledge_highlights") or [])
    narrative_work_note = _normalize_form_text(context_pack.get("narrative_work_note"))
    disclaimer = _normalize_form_text(context_pack.get("disclaimer")) or "这是非权威的当前工作摘要。"
    summary_html = "".join(f"<li>{escape(str(line))}</li>" for line in summary_lines[:4])
    thread_html = "".join(f"<li>{escape(str(line))}</li>" for line in open_threads[:4])
    note_html = "".join(f"<li>{escape(str(line))}</li>" for line in recent_notes[:4])
    knowledge_html = "".join(f"<li>{escape(str(line))}</li>" for line in knowledge_highlights[:3])
    return f"""
      <section id="{KEEPER_CONTEXT_PACK_ANCHOR_ID}" class="surface">
        <div class="surface-header">
          <div>
            <h2>{escape(title)}</h2>
            <p>{escape(summary)}</p>
          </div>
          <span class="tag">Context Pack</span>
        </div>
        <p class="helper">{escape(disclaimer)}</p>
        <ul class="meta-list">
          <li>session_id：<code>{escape(str(identity.get('session_id') or ''))}</code></li>
          <li>状态：{escape(_status_label(identity.get('status')))}</li>
          <li>当前场景：{escape(str(identity.get('current_scene') or '未知场景'))}</li>
          <li>当前 beat：<span class="mono">{escape(str(identity.get('current_beat') or '无'))}</span></li>
          <li>游戏内时间：{escape(str(identity.get('in_game_time') or '尚未设置'))}</li>
          <li>战斗摘要：{escape(str(combat.get('summary_line') or '当前没有战斗顺序或紧急伤势 follow-up。'))}</li>
        </ul>
        <div class="divider"></div>
        <p class="meta-line">当前局势摘要</p>
        {f'<ul class="meta-list">{summary_html}</ul>' if summary_html else '<p class="empty">当前还没有可压缩的局势摘要。</p>'}
        <p class="meta-line">未解决事项 / 当前压力</p>
        {f'<ul class="meta-list">{thread_html}</ul>' if thread_html else '<p class="empty">当前没有额外 open threads。</p>'}
        <p class="meta-line">最近 Keeper 备注</p>
        {f'<ul class="meta-list">{note_html}</ul>' if note_html else '<p class="empty">当前还没有最近 keeper 备注。</p>'}
        <p class="meta-line">资料方向 / Knowledge Hints</p>
        {f'<ul class="meta-list">{knowledge_html}</ul>' if knowledge_html else '<p class="empty">当前没有额外资料方向摘要。</p>'}
        {
            (
                f'<p class="meta-line">当前 narrative_work_note：{escape(_excerpt(narrative_work_note, limit=180) or "")}</p>'
            )
            if narrative_work_note
            else '<p class="meta-line">当前 narrative_work_note：未填写。</p>'
        }
      </section>
    """


def _render_keeper_compressed_context_block(
    *,
    compressed_context: dict[str, Any],
    title: str = "Compact Recap / 压缩工作摘要",
    summary: str = "比 Keeper Context Pack 更短、更稳的 keeper-side compressed context，优先给 narrative scaffolding、recap assistant 和 future AI demo 复用；不是 authoritative truth。",
) -> str:
    immediate_pressures = list(compressed_context.get("immediate_pressures") or [])
    next_focus = list(compressed_context.get("next_focus") or [])
    prompt_focus = list(compressed_context.get("active_prompt_briefs") or [])
    knowledge_direction = list(compressed_context.get("knowledge_direction") or [])
    disclaimer = (
        _normalize_form_text(compressed_context.get("disclaimer"))
        or "这是非权威的 keeper-side 压缩工作摘要。"
    )
    situation_summary = _normalize_form_text(compressed_context.get("situation_summary")) or "当前局势暂无额外压缩摘要。"
    combat_summary = _normalize_form_text(compressed_context.get("combat_summary"))
    narrative_work_summary = _normalize_form_text(compressed_context.get("narrative_work_summary"))
    current_scene = _normalize_form_text(compressed_context.get("current_scene")) or "未知场景"
    current_beat_title = _normalize_form_text(compressed_context.get("current_beat_title")) or "未命名节点"
    in_game_time = _normalize_form_text(compressed_context.get("in_game_time")) or "尚未设置"
    pressure_html = "".join(f"<li>{escape(str(line))}</li>" for line in immediate_pressures[:3])
    focus_html = "".join(f"<li>{escape(str(line))}</li>" for line in next_focus[:3])
    prompt_html = "".join(f"<li>{escape(str(line))}</li>" for line in prompt_focus[:2])
    knowledge_html = "".join(f"<li>{escape(str(line))}</li>" for line in knowledge_direction[:2])
    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>{escape(title)}</h2>
            <p>{escape(summary)}</p>
          </div>
          <span class="tag">compressed</span>
        </div>
        <p class="helper">{escape(disclaimer)}</p>
        <ul class="meta-list">
          <li>当前场景：{escape(current_scene)}</li>
          <li>当前 beat：{escape(current_beat_title)}</li>
          <li>游戏内时间：{escape(in_game_time)}</li>
          <li>当前局势一句话：{escape(situation_summary)}</li>
        </ul>
        <div class="divider"></div>
        <p class="meta-line">当前压力 / 未解决事项</p>
        {f'<ul class="meta-list">{pressure_html}</ul>' if pressure_html else '<p class="empty">当前没有额外即时压力摘要。</p>'}
        <p class="meta-line">当前最该推进</p>
        {f'<ul class="meta-list">{focus_html}</ul>' if focus_html else '<p class="empty">当前没有额外 next focus。</p>'}
        <p class="meta-line">当前 prompts</p>
        {f'<ul class="meta-list">{prompt_html}</ul>' if prompt_html else '<p class="empty">当前没有额外 prompt 摘要。</p>'}
        {
            (
                f'<p class="meta-line">战斗 / 伤势摘要：{escape(combat_summary)}</p>'
            )
            if combat_summary
            else ""
        }
        {
            (
                f'<p class="meta-line">当前 narrative 工作摘要：{escape(narrative_work_summary)}</p>'
            )
            if narrative_work_summary
            else ""
        }
        <p class="meta-line">资料方向</p>
        {f'<ul class="meta-list">{knowledge_html}</ul>' if knowledge_html else '<p class="empty">当前没有额外 knowledge direction。</p>'}
      </section>
    """


def _render_context_pack_source_echo(
    *,
    result: LocalLLMAssistantResult | None,
    context_pack: dict[str, Any] | None,
    suggestion_label: str,
) -> str:
    if result is None or result.status != "success" or result.assistant is None or context_pack is None:
        return ""
    coverage_bits = ["局势摘要", "未解决事项", "当前压力 / 线索方向"]
    if _normalize_form_text(context_pack.get("narrative_work_note")):
        coverage_bits.append("当前 narrative_work_note")
    coverage_text = "、".join(coverage_bits[:4])
    return f"""
      <article class="assistant-source-echo">
        <div class="list-head">
          <h3>当前输入来源</h3>
          <span class="tag">context pack</span>
        </div>
        <ul class="meta-list">
          <li>本次 {escape(suggestion_label)}基于当前 Keeper Context Pack。</li>
          <li>摘要范围：{escape(coverage_text)}。</li>
          <li>说明：这是 keeper-side 工作摘要输入，不是已执行结果，也不是 authoritative truth。</li>
        </ul>
        <div class="toolbar">
          <a class="button-link ghost" href="#{KEEPER_CONTEXT_PACK_ANCHOR_ID}">查看当前 Keeper Context Pack</a>
        </div>
      </article>
    """


def _render_compressed_context_source_echo(
    *,
    result: LocalLLMAssistantResult | None,
    compressed_context: dict[str, Any] | None,
    suggestion_label: str,
) -> str:
    if (
        result is None
        or result.status != "success"
        or result.assistant is None
        or compressed_context is None
    ):
        return ""
    return f"""
      <article class="assistant-source-echo">
        <div class="list-head">
          <h3>当前压缩输入来源</h3>
          <span class="tag">compressed</span>
        </div>
        <ul class="meta-list">
          <li>本次 {escape(suggestion_label)}优先参考当前 Compressed Context。</li>
          <li>压缩范围：当前局势、当前压力 / 未解决事项、当前最该推进方向。</li>
          <li>说明：这是 keeper-side 工作压缩摘要输入，不是已执行结果，也不是 authoritative truth。</li>
        </ul>
      </article>
    """


def _render_experimental_source_echo_card(
    *,
    title: str,
    lines: list[str],
) -> str:
    line_html = "".join(f"<li>{escape(line)}</li>" for line in lines if line)
    return f"""
      <article class="assistant-source-echo">
        <div class="list-head">
          <h3>{escape(title)}</h3>
          <span class="tag">experimental</span>
        </div>
        <ul class="meta-list">{line_html}</ul>
      </article>
    """


def _render_experimental_demo_source_echo(
    *,
    result: LocalLLMAssistantResult | None,
    title: str,
    lines: list[str],
) -> str:
    if result is None or result.status != "success" or result.assistant is None:
        return ""
    return _render_experimental_source_echo_card(title=title, lines=lines)


def _render_experimental_kp_continuity_source_echo(
    *,
    result: LocalLLMAssistantResult | None,
    turn_bridge: dict[str, Any] | None,
) -> str:
    if turn_bridge is None:
        return ""
    lines = ["本轮已参考上一轮 continuity bridge。"]
    if _normalize_form_text(turn_bridge.get("keeper_adoption_and_outcome_note")):
        lines.append("已纳入 keeper-side continuity note。")
    if _normalize_form_text(turn_bridge.get("public_outcome_note")):
        lines.append("已纳入公开可见 continuity note。")
    lines.append("说明：这些 continuity 只在当前实验页临时生效，不是已写入状态。")
    return _render_experimental_demo_source_echo(
        result=result,
        title="本轮 continuity 来源",
        lines=lines,
    )


def _render_experimental_investigator_continuity_source_echo(
    *,
    result: LocalLLMAssistantResult | None,
    turn_bridge: dict[str, Any] | None,
) -> str:
    if turn_bridge is None:
        return ""
    lines = [
        "本轮已参考上一轮公开 continuity bridge。",
        "输入只含当前页公开可见 continuity 摘要，不含 keeper-side continuity。",
        "说明：这是当前页临时实验上下文，不是已写入状态。",
    ]
    return _render_experimental_demo_source_echo(
        result=result,
        title="本轮 continuity 来源",
        lines=lines,
    )


def _render_experimental_keeper_drafting_source_echo(
    *,
    draft_applied: bool,
    evaluation_state: Mapping[str, str] | None = None,
) -> str:
    if not draft_applied:
        return ""
    lines = [
        "本次 keeper continuity draft 已参考当前 Compressed Context。",
        "已纳入当前轮 AI KP 输出摘要与 AI investigator 输出摘要。",
    ]
    if _build_experimental_demo_evaluation_hint(evaluation_state):
        lines.append("已参考当前页实验标签 / 评估备注。")
    lines.append("说明：这些只是当前页临时起草输入，不是已写入状态。")
    return _render_experimental_source_echo_card(
        title="keeper draft 起草来源",
        lines=lines,
    )


def _render_experimental_visible_drafting_source_echo(
    *,
    draft_applied: bool,
) -> str:
    if not draft_applied:
        return ""
    lines = [
        "本次 visible continuity draft 已参考当前 investigator visible summary。",
        "已纳入 recent visible events 与当前轮 AI investigator 输出摘要。",
        "说明：这只是当前页公开可见起草输入，不是已写入状态。",
    ]
    return _render_experimental_source_echo_card(
        title="visible draft 起草来源",
        lines=lines,
    )


def _render_experimental_investigator_input_block(
    *,
    investigator_view: dict[str, Any] | None,
) -> str:
    if investigator_view is None:
        return """
          <section class="surface">
            <div class="surface-header">
              <div>
                <h2>AI Investigator 输入摘要</h2>
                <p>当前没有可用于实验 harness 的调查员视角。</p>
              </div>
              <span class="tag warn">visible-only</span>
            </div>
            <p class="empty">请选择一个可用调查员后再运行实验回合。</p>
          </section>
        """
    viewer = investigator_view.get("viewer") or {}
    session = investigator_view.get("session") or {}
    own_state = investigator_view.get("own_state") or {}
    clues = list(investigator_view.get("visible_clues") or [])
    events = list(investigator_view.get("recent_events") or [])
    combat = investigator_view.get("combat") or {}
    combat_status = str(combat.get("status") or "")
    if combat_status == CombatStatus.RESOLVED.value:
        combat_summary = (
            f"战斗已结束：{_combat_end_reason_label(combat.get('end_reason'))} / "
            f"结束轮次 {combat.get('round_number') or '—'}"
        )
    elif combat_status == CombatStatus.ACTIVE.value:
        combat_summary = (
            f"当前行动者 {combat.get('current_actor_id') or '无'} / "
            f"回合 {combat.get('round_number') or '—'}"
        )
    else:
        combat_summary = "未建立战斗顺序"
    flags = " / ".join(str(item) for item in own_state.get("status_flags") or []) or "无额外状态"
    clue_html = "".join(
        f"<li>{escape(str(item.get('title') or '线索'))}：{escape(str(item.get('summary') or ''))}</li>"
        for item in clues[:2]
    )
    event_html = "".join(
        f"<li>{escape(str(item.get('event_type') or 'event'))}：{escape(str(item.get('text') or ''))}</li>"
        for item in events[:2]
    )
    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>AI Investigator 输入摘要</h2>
            <p>只取该调查员可见场景、线索、事件、角色状态与战斗摘要，不含 keeper-only 信息。</p>
          </div>
          <span class="tag">visible-only</span>
        </div>
        <ul class="meta-list">
          <li>调查员：{escape(str(viewer.get('display_name') or viewer.get('actor_id') or '未知调查员'))}</li>
          <li>当前场景：{escape(str(session.get('current_scene') or '未知场景'))}</li>
          <li>角色状态：HP {escape(str(own_state.get('current_hit_points') or '—'))} / SAN {escape(str(own_state.get('current_sanity') or '—'))}</li>
          <li>当前 flags：{escape(flags)}</li>
          <li>战斗摘要：{escape(combat_summary)}</li>
        </ul>
        <p class="meta-line">可见线索</p>
        {f'<ul class="meta-list">{clue_html}</ul>' if clue_html else '<p class="empty">当前没有可见线索摘要。</p>'}
        <p class="meta-line">最近可见事件</p>
        {f'<ul class="meta-list">{event_html}</ul>' if event_html else '<p class="empty">当前没有最近可见事件摘要。</p>'}
      </section>
    """


def _render_experimental_ai_demo_output_block(
    *,
    title: str,
    summary: str,
    result: LocalLLMAssistantResult | None,
    source_echo_html: str = "",
) -> str:
    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>{escape(title)}</h2>
            <p>{escape(summary)}</p>
          </div>
          <span class="tag warn">experimental</span>
        </div>
        <p class="helper">这是 isolated experimental demo 输出，只用于观察 AI KP / AI investigator 的最小叙事 loop，不会自动写入主状态。</p>
        <div class="card-list">
          {_render_local_llm_assistant_output(result)}
          {source_echo_html}
        </div>
      </section>
    """


def _render_experimental_ai_demo_preview_chain(
    *,
    session_id: str,
    current_turn_index: int,
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    keeper_draft_result: LocalLLMAssistantResult | None,
    visible_draft_result: LocalLLMAssistantResult | None,
) -> str:
    if (
        kp_result is None
        and investigator_result is None
        and keeper_draft_result is None
        and visible_draft_result is None
    ):
        return ""

    def _step_card(
        *,
        step_index: int,
        title: str,
        result: LocalLLMAssistantResult | None,
        summary: str,
        source_label: str,
        handoff_html: str = "",
    ) -> str:
        assistant = result.assistant if result is not None else None
        step_summary = _normalize_form_text(assistant.summary) if assistant is not None else ""
        if result is None:
            status_label = "not-run"
        elif result.status == "success":
            status_label = "ready"
        else:
            status_label = result.status
        return f"""
          <article class="assistant-source-echo">
            <div class="list-head">
              <h3>Step {step_index} · {escape(title)}</h3>
              <span class="tag">{escape(status_label)}</span>
            </div>
            <p class="helper">{escape(summary)}</p>
            <p class="meta-line">来源：直接运行自 {escape(source_label)}。</p>
            <p class="helper">说明：这是当前页 orchestration preview step，不是已执行结果。</p>
            {
                f'<p>{escape(step_summary)}</p>'
                if step_summary
                else '<p class="empty">当前没有可显示的结果摘要。</p>'
            }
            {handoff_html}
          </article>
        """

    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>Self-play Orchestration Preview</h2>
            <p>本次一次点击串行预演 AI KP、AI investigator、keeper continuity draft 与 visible continuity draft；只是 preview chain，不会自动提交或进入下一轮。当前预演轮次：{escape(str(current_turn_index or "未开始"))}</p>
          </div>
          <span class="tag warn">preview chain</span>
        </div>
        <div class="card-list">
          {_step_card(
              step_index=1,
              title="AI KP preview",
              result=kp_result,
              summary="先产出当前 scene framing / pressure / next beat 候选建议。",
              source_label="experimental AI KP demo block",
              handoff_html=_render_experimental_preview_handoff(
                  session_id=session_id,
                  step_key="ai-kp-preview",
                  result=kp_result,
                  button_label="带入 narrative_work_note",
                  target_id=_experimental_ai_demo_narrative_work_note_target_id(
                      session_id
                  ),
                  helper_text="当前 handoff 目标：当前页 narrative_work_note。点击后只带入文本，不会自动提交，也不会写入 authoritative state。",
                  adopted_status_text="已带入 preview narrative handoff 草稿。来源：self-play orchestration preview / AI KP preview。当前仍需 Keeper 人工编辑；这只是当前页 working text，不会自动提交或写入 authoritative state。",
              ),
          )}
          {_step_card(
              step_index=2,
              title="AI investigator preview",
              result=investigator_result,
              summary="再产出 investigator visible-side 行动提案。",
              source_label="experimental AI investigator demo block",
          )}
          {_step_card(
              step_index=3,
              title="keeper continuity draft",
              result=keeper_draft_result,
              summary="随后起草 keeper-side continuity bridge，并回填 textarea 供人工审阅。",
              source_label="experimental keeper continuity drafting block",
              handoff_html=_render_experimental_preview_handoff(
                  session_id=session_id,
                  step_key="keeper-continuity-draft",
                  result=keeper_draft_result,
                  button_label="重新带入 keeper continuity textarea",
                  target_id=_experimental_ai_demo_keeper_continuity_target_id(
                      session_id
                  ),
                  helper_text="当前 handoff 目标：当前页 keeper continuity textarea。preview 完成后已回填该 textarea；如需用当前预演版本覆盖 working text，可重新带入。不会自动提交，也不会写入 authoritative state。",
                  adopted_status_text="已重新带入 keeper continuity handoff 草稿。来源：self-play orchestration preview / keeper continuity draft。当前仍需 Keeper 人工编辑；这只是当前页 working text，不会自动提交或写入 authoritative state。",
              ),
          )}
          {_step_card(
              step_index=4,
              title="visible continuity draft",
              result=visible_draft_result,
              summary="最后起草 visible continuity bridge，并回填 textarea，但不会自动提交。",
              source_label="experimental visible continuity drafting block",
              handoff_html=_render_experimental_preview_handoff(
                  session_id=session_id,
                  step_key="visible-continuity-draft",
                  result=visible_draft_result,
                  button_label="重新带入 visible continuity textarea",
                  target_id=_experimental_ai_demo_visible_continuity_target_id(
                      session_id
                  ),
                  helper_text="当前 handoff 目标：当前页 visible continuity textarea。preview 完成后已回填该 textarea；如需用当前预演版本覆盖 working text，可重新带入。不会自动提交，也不会写入 authoritative state。",
                  adopted_status_text="已重新带入 visible continuity handoff 草稿。来源：self-play orchestration preview / visible continuity draft。当前仍需 Keeper 人工编辑；这只是当前页 working text，不会自动提交或写入 authoritative state。",
              ),
          )}
        </div>
      </section>
    """


def _render_experimental_ai_demo_one_shot_control(
    *,
    session_id: str,
    options_html: str,
    selected_investigator_id: str,
    max_turns: int,
    autopilot_token_surface_html: str = "",
    last_run_recall_html: str = "",
    last_run_recall_hidden_inputs_html: str = "",
    demo_boot: bool = False,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    include_divider: bool = True,
) -> str:
    if not options_html:
        return ""
    demo_boot_hint_html = (
        '<p class="helper">demo-ready：当前页已默认选好 sample investigator 与 bounded turn limit。点击一次“一键开始 bounded supervised draft run”即可直接观察 supervised observer。</p>'
        if demo_boot
        else ""
    )
    divider_html = '<div class="divider"></div>' if include_divider else ""
    running_token_surface = _build_experimental_ai_demo_autopilot_token_surface(
        phase="running"
    )
    return f"""
      {divider_html}
      {autopilot_token_surface_html}
      {last_run_recall_html}
      <form id="experimental-demo-one-shot-control" method="post" action="/app/sessions/{escape(session_id)}/experimental-ai-demo/one-shot-run" class="form-stack" data-running-status-form="bounded-autopilot" data-running-status-surface="experimental-demo-autopilot-token-surface" data-running-status-badge="experimental-demo-autopilot-status-badge" data-running-status-text="experimental-demo-autopilot-status-text" data-running-status-detail="experimental-demo-autopilot-status-detail" data-running-cancel-like="experimental-demo-autopilot-cancel-like" data-running-status-label="{escape(running_token_surface.badge_label)}" data-running-status-tone="{escape(running_token_surface.badge_tone)}" data-running-status-text-value="{escape(running_token_surface.status_text)}" data-running-status-detail-value="{escape(running_token_surface.detail_text)}" data-running-cancel-like-value="{escape(running_token_surface.cancel_like_text)}" data-running-submit-text="running：正在等待当前响应">
        <label>
          Investigator 视角
          <select name="investigator_id">{options_html}</select>
        </label>
        <label>
          最大轮数
          <input type="number" name="max_turns" min="1" max="{EXPERIMENTAL_ONE_SHOT_MAX_TURNS_LIMIT}" value="{escape(str(max_turns))}">
        </label>
        {'<input type="hidden" name="demo_boot" value="1">' if demo_boot else ''}
        <input type="hidden" name="seed_narrative_work_note" value="{escape(narrative_work_note_value)}">
        <input type="hidden" name="seed_keeper_turn_outcome_note" value="{escape(keeper_turn_note_value)}">
        <input type="hidden" name="seed_visible_turn_outcome_note" value="{escape(visible_turn_note_value)}">
        {last_run_recall_hidden_inputs_html}
        {_render_hidden_experimental_demo_evaluation_state_inputs(evaluation_state)}
        {demo_boot_hint_html}
        <p class="helper">受控 bounded supervised draft run：每轮顺序复用 AI KP、AI investigator、keeper continuity draft 与 visible continuity draft，直到成功 / 失败 / 中止 / 达到轮数上限；只保留当前页 run-local transcript，不会写入 authoritative state，AI 草稿仍需人工审核。</p>
        <div class="toolbar">
          <button class="button-button" type="submit">一键开始 bounded supervised draft run</button>
          <button class="button-button secondary" type="submit" formaction="/app/sessions/{escape(session_id)}/experimental-ai-demo/live-playthrough">运行 supervised review playthrough preview</button>
        </div>
      </form>
    """


def _render_experimental_demo_collapsible_block(
    *,
    section_id: str,
    title: str,
    badge: str,
    body_html: str,
    helper_text: str = "",
    open_by_default: bool = False,
) -> str:
    if not body_html.strip():
        return ""
    open_attr = " open" if open_by_default else ""
    helper_html = f'<p class="helper">{escape(helper_text)}</p>' if helper_text else ""
    return f"""
      <details id="{escape(section_id)}" class="assistant-source-echo experimental-collapsible-block"{open_attr}>
        <summary class="list-head">
          <h3>{escape(title)}</h3>
          <span class="tag">{escape(badge)}</span>
        </summary>
        <div class="collapsible-body">
          {helper_html}
          <div class="card-list">{body_html}</div>
        </div>
      </details>
    """


def _render_experimental_demo_collapsible_surface(
    *,
    section_id: str,
    title: str,
    summary: str,
    body_html: str,
    badge: str = "secondary",
    helper_text: str = "",
    open_by_default: bool = False,
) -> str:
    if not body_html.strip():
        return ""
    open_attr = " open" if open_by_default else ""
    helper_html = f'<p class="helper">{escape(helper_text)}</p>' if helper_text else ""
    return f"""
      <details id="{escape(section_id)}" class="surface collapsible-surface"{open_attr}>
        <summary class="collapsible-summary">
          <div>
            <h2>{escape(title)}</h2>
            <p>{escape(summary)}</p>
          </div>
          <span class="tag">{escape(badge)}</span>
        </summary>
        <div class="collapsible-body">
          {helper_html}
          {body_html}
        </div>
      </details>
    """


def _render_experimental_ai_demo_primary_controls(
    *,
    session_id: str,
    options_html: str,
    initial_run_button_label: str,
    one_shot_max_turns: int,
    session_loop_surface_html: str = "",
    autopilot_token_surface_html: str = "",
    last_run_recall_html: str = "",
    last_run_recall_hidden_inputs_html: str = "",
    demo_boot: bool = False,
    selected_investigator_id: str = "",
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
) -> str:
    if not options_html:
        return """
          <article class="assistant-source-echo">
            <div class="list-head">
              <h3>主控制入口</h3>
              <span class="tag warn">missing investigator</span>
            </div>
            <p class="empty">当前没有可用于实验 harness 的 investigator 视角。</p>
          </article>
        """
    return f"""
      {session_loop_surface_html}
      <article class="assistant-source-echo">
        <div class="list-head">
          <h3>一键 Bounded Supervised Draft Run</h3>
          <span class="tag warn">one-click CTA</span>
        </div>
        {_render_experimental_ai_demo_one_shot_control(
            session_id=session_id,
            options_html=options_html,
            selected_investigator_id=selected_investigator_id,
            max_turns=one_shot_max_turns,
            autopilot_token_surface_html=autopilot_token_surface_html,
            last_run_recall_html=last_run_recall_html,
            last_run_recall_hidden_inputs_html=last_run_recall_hidden_inputs_html,
            demo_boot=demo_boot,
            evaluation_state=evaluation_state,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            include_divider=False,
        )}
      </article>
      <article class="assistant-source-echo">
        <div class="list-head">
          <h3>单轮 / 预演入口</h3>
          <span class="tag">secondary path</span>
        </div>
        <form method="post" action="/app/sessions/{escape(session_id)}/experimental-ai-demo/run" class="form-stack">
          {('<input type="hidden" name="demo_boot" value="1" />' if demo_boot else '')}
          <label>
            Investigator 视角
            <select name="investigator_id">{options_html}</select>
          </label>
          <div class="toolbar">
            <button class="button-button secondary" type="submit">{escape(initial_run_button_label)}</button>
            <button class="button-button ghost" type="submit" formaction="/app/sessions/{escape(session_id)}/experimental-ai-demo/self-play-preview">运行 self-play 预演链</button>
          </div>
        </form>
      </article>
    """


def _render_experimental_ai_demo_workspace_strip(
    *,
    session_id: str,
    investigator_candidates: list[dict[str, Any]],
    selected_investigator_id: str | None,
    current_turn_index: int,
    controls_html: str,
    next_last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
    demo_boot: bool = False,
    one_shot_run_visible: bool = False,
) -> str:
    short_session_id = _short_session_id(session_id)
    selected_label = "未选择"
    for item in investigator_candidates:
        actor_id = str(item.get("actor_id") or "")
        if actor_id == (selected_investigator_id or ""):
            selected_label = str(item.get("display_name") or actor_id or "调查员")
            break
    workspace_mode = "等待 Keeper 触发"
    if current_turn_index > 0:
        workspace_mode = f"第 {current_turn_index} 轮页内结果已就绪"
    if one_shot_run_visible:
        workspace_mode = "bounded supervised draft run 已完成并可回看"
    entry_label = "Launcher Demo Boot" if demo_boot else "直接实验页"
    stage_label = "实验工作台待启动"
    next_action_label = "点击一次一键 bounded supervised draft run，或先切到单轮实验 / self-play 预演。"
    workflow_step_tones = {
        "launcher": "success" if demo_boot else "",
        "setup": "warn" if demo_boot else "",
        "run": "warn" if not demo_boot else "",
        "observe": "",
        "rerun": "",
    }
    if demo_boot:
        stage_label = "一键 bounded supervised draft run 就绪"
        next_action_label = "当前页已默认选好 investigator 与 bounded turn limit；点击一次一键 bounded supervised draft run 即可。"
    if current_turn_index > 0:
        stage_label = f"第 {current_turn_index} 轮结果已就绪"
        next_action_label = "先审阅当前轮 observer / 输出结果，再决定 continuity、rerun、fresh 或再次一键 bounded supervised draft run。"
        workflow_step_tones = {
            "launcher": "success" if demo_boot else "",
            "setup": "success",
            "run": "success",
            "observe": "warn",
            "rerun": "",
        }
    if (
        not one_shot_run_visible
        and current_turn_index <= 0
        and session_loop_checkpoint is not None
    ):
        workspace_mode = (
            f"已完成第 {session_loop_checkpoint.continuation_count} 段 bounded batch"
        )
        if _experimental_autonomous_session_loop_can_continue(session_loop_checkpoint):
            stage_label = "Session loop checkpoint 已就绪"
            next_action_label = (
                f"可继续第 {session_loop_checkpoint.continuation_count + 1} 段 bounded batch；"
                f"继续时会从第 {session_loop_checkpoint.current_turn_index + 1} 轮接着跑。"
            )
        else:
            stage_label = "当前 loop 已收尾"
            next_action_label = "当前 session loop 暂无继续入口；如需再试，请 rerun 当前 session 或 fresh 重开。"
    if one_shot_run_visible:
        stage_label = "Observer 回看阶段"
        next_action_label = "先回看 bounded supervised draft run 结果，再决定 rerun 当前 session、fresh 重开或再次手动触发受控请求。"
        workflow_step_tones = {
            "launcher": "success" if demo_boot else "",
            "setup": "success",
            "run": "success",
            "observe": "warn",
            "rerun": "",
        }
    workflow_tags_html = "".join(
        f'<span class="tag{(" " + tone) if tone else ""}">{label}</span>'
        for label, tone in (
            ("Launcher 已打开", workflow_step_tones["launcher"]),
            ("会话准备", workflow_step_tones["setup"]),
            ("人工监督草稿", workflow_step_tones["run"]),
            ("观察 / 回顾", workflow_step_tones["observe"]),
            ("重开 / 新会话", workflow_step_tones["rerun"]),
        )
    )
    demo_setup_href = _experimental_ai_demo_setup_boot_href_with_recall(
        recall=next_last_run_recall
    )
    recent_demo_href = _append_query_params(
        "/app/experimental-ai-demo?demo_boot=1",
        _experimental_autopilot_last_run_recall_query_params(next_last_run_recall),
    )
    fresh_demo_href = _experimental_ai_demo_setup_boot_href_with_recall(
        fresh=True,
        recall=next_last_run_recall,
    )
    return f"""
      <section id="experimental-demo-workspace-strip" class="surface experimental-workspace-strip">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Local CoC Table</p>
            <h2>开始本地会话</h2>
            <p>选择下一步：继续当前会话、开始一轮人工监督草稿，或查看会话状态。</p>
          </div>
          <span class="tag warn">人工监督模式</span>
        </div>
        <article id="experimental-demo-shell-identity" class="assistant-source-echo">
          <div class="list-head">
            <h3>当前会话与下一步</h3>
            <span class="tag">本地 / internal</span>
          </div>
          <p>Launcher 小窗只负责打开当前本地 Web 工作台；跑团推进、观察和人工审查都在这里完成。</p>
          <div class="human-action-grid">
            <a class="human-action-card" href="/app/sessions/{escape(session_id)}/experimental-ai-demo">
              <div>
                <h3>继续当前会话</h3>
                <p>回到当前 session，不重置本地状态。</p>
              </div>
              <span class="action-hint">继续 / Continue</span>
            </a>
            <a class="human-action-card recommended" href="#experimental-demo-one-shot-control">
              <div>
                <h3>开始一轮人工监督草稿</h3>
                <p>生成或推进一轮 bounded supervised draft；AI 草稿仍需人工审查。</p>
              </div>
              <span class="action-hint">推荐下一步</span>
            </a>
            <a class="human-action-card" href="/app/sessions/{escape(session_id)}">
              <div>
                <h3>查看会话总览</h3>
                <p>查看当前会话、角色、资料与审查状态。</p>
              </div>
              <span class="action-hint">总览 / Overview</span>
            </a>
          </div>
          <div class="metric-grid">
            <div class="metric">
              <p class="metric-label">当前会话</p>
              <strong>会话进行中</strong>
              <span class="mono">{escape(short_session_id)}</span>
              <span>{escape(entry_label)}</span>
            </div>
            <div class="metric">
              <p class="metric-label">当前阶段</p>
              <strong>{escape(stage_label)}</strong>
              <span>{escape(workspace_mode)}</span>
            </div>
            <div class="metric">
              <p class="metric-label">当前视角</p>
              <strong>{escape(selected_label)}</strong>
              <span>keeper / internal only</span>
            </div>
            <div class="metric">
              <p class="metric-label">下一步</p>
              <strong>{escape(next_action_label)}</strong>
              <span>准备 → 人工监督草稿 → 观察 / 审查</span>
            </div>
          </div>
          <div id="experimental-demo-workflow-strip" class="pill-row">
            {workflow_tags_html}
          </div>
          <details class="web-shell-advanced">
            <summary>高级 / Debug</summary>
            <p>Legacy identity: Local Web App Shell / Demo Control Surface / AI KP + AI Investigator Demo Harness</p>
            <p>本地 Web App 壳身份 · workflow-first MVP · Single-screen KP Workspace</p>
            <p>Setup / Reuse · Run / Preview · Observer / 回看 · Rerun / Fresh</p>
            <p>当前完整 session id：<code>{escape(session_id)}</code></p>
            <p><strong>Experimental / Non-authoritative</strong>：不是完整 Keeper / investigator workspace，也不是最终消费者 app shell。</p>
            <div class="toolbar">
              <a class="button-link secondary" href="{escape(demo_setup_href)}">Demo Setup</a>
              <a class="button-link ghost" href="/app/sessions/{escape(session_id)}">当前 Session 总览</a>
              <a class="button-link ghost" href="{escape(recent_demo_href)}">续看最近 Demo</a>
              <a class="button-link ghost" href="{escape(fresh_demo_href)}">启动全新 Demo</a>
            </div>
          </details>
        </article>
        <div class="surface-header experimental-workspace-section-head">
          <div>
            <h3>主持人单屏工作区</h3>
            <p>首屏优先保留 supervised draft 控制、observer 状态与最近结果；低频输入、输出、预演与评估细节收进下方折叠区。</p>
          </div>
          <span class="tag warn">Single-screen KP Workspace</span>
        </div>
        <p class="helper"><strong>人工监督边界</strong>：AI 输出不会绕过人工 review gate，也不会自动写入正式跑团状态。</p>
        <div class="experimental-workspace-grid">
          <div class="card-list">
            {controls_html}
          </div>
          <div class="card-list">
            <article class="assistant-source-echo">
              <div class="list-head">
                <h3>首屏工作摘要</h3>
                <span class="tag">workspace focus</span>
              </div>
              <div class="metric-grid">
                <div class="metric">
                  <p class="metric-label">当前视角</p>
                  <strong>{escape(selected_label)}</strong>
                  <span>{escape(entry_label)}</span>
                </div>
                <div class="metric">
                  <p class="metric-label">当前实验轮次</p>
                  <strong>{escape(str(current_turn_index or "未开始"))}</strong>
                  <span>session {escape(session_id)}</span>
                </div>
                <div class="metric">
                  <p class="metric-label">当前主模式</p>
                  <strong>{escape(workspace_mode)}</strong>
                  <span>keeper / internal only</span>
                </div>
              </div>
            </article>
          </div>
        </div>
      </section>
    """


def _build_experimental_ai_demo_autopilot_token_surface(
    *,
    phase: str | None = None,
    run_result: ExperimentalOneShotRunResult | None = None,
) -> ExperimentalAutopilotTokenSurface:
    active_cancel_like_text = (
        "当前请求不支持 mid-run cancel；如果已经发出，只能等待响应完成后再决定 rerun 或启动全新 Demo。"
    )
    if phase == "running":
        current_copy = _build_experimental_autopilot_runtime_copy(
            subject_label="当前请求",
            status_label="运行中",
        )
        return ExperimentalAutopilotTokenSurface(
            phase="running",
            badge_label="running",
            badge_tone="warn",
            status_text=current_copy.status_text,
            detail_text=(
                "当前请求仍是 request-bounded 页面请求；observer / per-turn "
                "snapshots / finalized snapshots 会在响应完成后一起回填，不是后台 job 系统。"
            ),
            cancel_like_text=active_cancel_like_text,
        )
    if run_result is None:
        current_copy = _build_experimental_autopilot_runtime_copy(
            subject_label="当前请求",
            status_label="尚未开始",
        )
        return ExperimentalAutopilotTokenSurface(
            phase="ready",
            badge_label="ready",
            badge_tone="",
            status_text=current_copy.status_text,
            detail_text=(
                "点击主按钮后，当前页会先显示 running token；observer / per-turn "
                "snapshots / finalized snapshots 会在响应完成后回填。"
                "当前仍是 request-bounded 页面请求，不是后台 job 系统。"
            ),
            cancel_like_text=active_cancel_like_text,
        )
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    reason_label = EXPERIMENTAL_ONE_SHOT_ENDING_REASON_LABELS.get(
        run_result.ending_reason,
        run_result.ending_reason,
    )
    badge_tone = "success"
    if run_result.ending_status == "max_turns":
        badge_tone = "warn"
    elif run_result.ending_status in {"failure", "aborted"}:
        badge_tone = "danger"
    runtime_recall = _build_experimental_autopilot_last_run_recall_from_run_result(
        run_result
    )
    current_copy = _build_experimental_autopilot_runtime_copy(
        subject_label="当前请求",
        status_label=status_label,
        reason_label=reason_label,
        provider_name=runtime_recall.provider_name,
        model=runtime_recall.model,
    )
    return ExperimentalAutopilotTokenSurface(
        phase="done",
        badge_label="done",
        badge_tone=badge_tone,
        status_text=current_copy.status_text,
        detail_text=(
            "observer、per-turn snapshots 与 finalized snapshots 已按当前 run "
            "回填；当前结果仍然只是 run-local transcript，不会写入 authoritative state。"
        ),
        stop_reason_text=current_copy.stop_reason_text,
        runtime_text=current_copy.runtime_text,
        cancel_like_text=(
            "当前请求已完成；如果你想放弃这次结果，请直接点击“启动全新 Demo”重新开始。"
        ),
    )


def _render_experimental_ai_demo_autopilot_token_surface(
    *,
    token_surface: ExperimentalAutopilotTokenSurface,
) -> str:
    badge_class = "tag"
    if token_surface.badge_tone:
        badge_class += f" {token_surface.badge_tone}"
    stop_reason_html = ""
    if token_surface.stop_reason_text:
        stop_reason_html = (
            f'<li id="experimental-demo-autopilot-stop-reason">'
            f"{escape(token_surface.stop_reason_text)}</li>"
        )
    runtime_html = ""
    if token_surface.runtime_text:
        runtime_html = (
            f'<li id="experimental-demo-autopilot-runtime-text">'
            f"{escape(token_surface.runtime_text)}</li>"
        )
    return f"""
      <article id="experimental-demo-autopilot-token-surface" class="assistant-source-echo" data-autopilot-token-phase="{escape(token_surface.phase)}">
        <div class="list-head">
          <h3>Supervised Request Token</h3>
          <span id="experimental-demo-autopilot-status-badge" class="{escape(badge_class)}">{escape(token_surface.badge_label)}</span>
        </div>
        <p id="experimental-demo-autopilot-status-text">{escape(token_surface.status_text)}</p>
        <ul class="meta-list">
          <li id="experimental-demo-autopilot-status-detail">{escape(token_surface.detail_text)}</li>
          {stop_reason_html}
          {runtime_html}
        </ul>
        <p class="helper"><span class="tag warn">cancel-like</span> <span id="experimental-demo-autopilot-cancel-like">{escape(token_surface.cancel_like_text)}</span></p>
      </article>
    """


def _build_experimental_one_shot_autoplay_observer_cards(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> list[dict[str, str]]:
    cards: list[dict[str, str]] = []
    seed_context = _build_experimental_one_shot_internal_autopilot_seed_context(
        run_result=run_result,
    )
    if seed_context is not None:
        cards.append(
            {
                "title": "种子上下文",
                "badge": EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
                    seed_context["ending_status"],
                    seed_context["ending_status"],
                ),
                "preset": f'{seed_context["preset_label"]}（{seed_context["preset_id"]}）',
                "summary": _excerpt(
                    seed_context["keeper_only_explanatory_text"],
                    limit=180,
                ),
            }
        )
    follow_up_hint = _build_experimental_one_shot_internal_autopilot_follow_up_hint(
        run_result=run_result,
    )
    if follow_up_hint is not None:
        cards.append(
            {
                "title": "跟进提示",
                "badge": follow_up_hint["follow_up_kind"],
                "preset": f'{follow_up_hint["preset_label"]}（{follow_up_hint["preset_id"]}）',
                "summary": _excerpt(
                    follow_up_hint["keeper_anchor_text"],
                    limit=180,
                ),
            }
        )
    execution_intent = _build_experimental_one_shot_internal_autopilot_execution_intent(
        run_result=run_result,
    )
    if execution_intent is not None:
        cards.append(
            {
                "title": "执行意图",
                "badge": execution_intent["intent_kind"],
                "preset": f'{execution_intent["preset_label"]}（{execution_intent["preset_id"]}）',
                "summary": _excerpt(
                    execution_intent["intent_text"],
                    limit=180,
                ),
            }
        )
    agent_memo_input = _build_experimental_one_shot_internal_autopilot_agent_memo_input(
        run_result=run_result,
    )
    if agent_memo_input is not None:
        cards.append(
            {
                "title": "Memo 输入",
                "badge": agent_memo_input["input_kind"],
                "preset": f'{agent_memo_input["preset_label"]}（{agent_memo_input["preset_id"]}）',
                "summary": _excerpt(
                    agent_memo_input["input_text"],
                    limit=180,
                ),
            }
        )
    return cards


def _build_experimental_one_shot_turn_finalized_internal_snapshot(
    *,
    record: ExperimentalOneShotTurnRecord,
) -> ExperimentalOneShotTurnFinalizedInternalSnapshot | None:
    keeper_continuity = _normalize_form_text(record.keeper_continuity)
    if keeper_continuity:
        return {
            "kind": "turn_memo",
            "text": "整理为当前轮 finalized memo：" + keeper_continuity,
        }
    narrative_work_note = _normalize_form_text(record.narrative_work_note)
    if narrative_work_note:
        return {
            "kind": "turn_note",
            "text": "整理为当前轮 finalized note：" + narrative_work_note,
        }
    signature = _normalize_form_text(record.signature)
    if signature:
        return {
            "kind": "run_local_signature",
            "text": "回落到当前轮 run-local signature：" + signature,
        }
    return None


def _build_experimental_one_shot_recent_turn_finalized_snapshot_contract(
    *,
    run_result: ExperimentalOneShotRunResult,
    limit: int | None = None,
) -> list[ExperimentalOneShotRecentTurnFinalizedSnapshotItem]:
    if not run_result.turn_records:
        return []
    selected_records = (
        run_result.turn_records
        if limit is None
        else (
            run_result.turn_records[-limit:]
            if limit > 0
            else []
        )
    )
    final_turn_index = run_result.turn_records[-1].turn_index
    final_status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    final_stop_reason_text = _build_experimental_observer_current_state_copy(
        run_result=run_result
    ).stop_reason_text
    contract_items: list[ExperimentalOneShotRecentTurnFinalizedSnapshotItem] = []
    for record in selected_records:
        finalized_snapshot = _build_experimental_one_shot_turn_finalized_internal_snapshot(
            record=record,
        )
        is_final_turn = record.turn_index == final_turn_index
        contract_items.append(
            {
                "turn_index": record.turn_index,
                "status_label": final_status_label if is_final_turn else "已完成",
                "finalized_kind": (
                    finalized_snapshot["kind"]
                    if finalized_snapshot is not None
                    else "unavailable"
                ),
                "finalized_text": (
                    _excerpt(finalized_snapshot["text"], limit=180)
                    if finalized_snapshot is not None
                    else "当前轮未产出 representative finalized internal snapshot。"
                ),
                "stop_reason": final_stop_reason_text if is_final_turn else "",
            }
        )
    return contract_items


def _build_experimental_one_shot_autoplay_turn_observer_snapshots(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> list[dict[str, str]]:
    if not run_result.turn_records:
        return []
    recent_turn_contract = (
        _build_experimental_one_shot_recent_turn_finalized_snapshot_contract(
            run_result=run_result,
        )
    )
    contract_by_turn_index = {
        item["turn_index"]: item for item in recent_turn_contract
    }
    final_turn_index = run_result.turn_records[-1].turn_index
    snapshots: list[dict[str, str]] = []
    for record in run_result.turn_records:
        is_final_turn = record.turn_index == final_turn_index
        run_local_summary = _excerpt(
            record.signature
            or record.kp_summary
            or record.investigator_summary
            or record.narrative_work_note
            or "当前无可用 run-local 摘要。",
            limit=180,
        )
        continuity_summary = _excerpt(
            record.keeper_continuity
            or record.visible_continuity
            or record.narrative_work_note
            or "当前无 continuity 摘要。",
            limit=140,
        )
        finalized_contract = contract_by_turn_index.get(record.turn_index)
        snapshots.append(
            {
                "title": f"第 {record.turn_index} 轮快照",
                "badge": (
                    finalized_contract["status_label"]
                    if finalized_contract is not None
                    else ("已完成" if not is_final_turn else run_result.ending_status)
                ),
                "phase": "结束轮" if is_final_turn else "中间轮",
                "run_local_summary": run_local_summary,
                "continuity_summary": continuity_summary,
                "finalized_kind": (
                    finalized_contract["finalized_kind"]
                    if finalized_contract is not None
                    else "unavailable"
                ),
                "finalized_text": (
                    finalized_contract["finalized_text"]
                    if finalized_contract is not None
                    else "当前轮未产出 representative finalized internal snapshot。"
                ),
                "stop_reason": (
                    finalized_contract["stop_reason"]
                    if finalized_contract is not None
                    else ""
                ),
            }
        )
    return snapshots


def _render_experimental_one_shot_autoplay_observer_panel(
    *,
    run_result: ExperimentalOneShotRunResult | None = None,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
) -> str:
    observer_subheader_html = _render_experimental_observer_subheader_cluster(
        last_run_recall=last_run_recall,
        session_loop_checkpoint=session_loop_checkpoint,
    )
    current_run_copy = _build_experimental_observer_current_state_copy(
        run_result=run_result if run_result and run_result.turn_records else None
    )
    if run_result is None or not run_result.turn_records:
        return f"""
      <section id="experimental-demo-observer" class="surface">
        <div class="surface-header">
          <div>
            <h2>Supervised Draft Observer</h2>
            <p>观察型 keeper/internal 面板：点击一次 bounded supervised draft run 后，会在这里显示 bounded supervised 状态、逐轮 transcript 与 very small internal helper chain 快照。</p>
          </div>
          <span class="tag">idle</span>
        </div>
        {observer_subheader_html}
        <ul class="meta-list">
          <li>模式：bounded one-shot supervised draft run</li>
          <li>{escape(current_run_copy.status_text)}</li>
          <li>停止边界：success / failure / aborted / max_turns。</li>
          <li>按轮快照：运行后会在这里追加 very small run-local snapshot 列表。</li>
          <li>按轮 finalized：运行后会在每轮卡片里附加 1 个代表性的 finalized internal object。</li>
          <li>说明：这里只显示 keeper/internal observer 内容，不是公开 explainability contract，也不会写入 authoritative state。</li>
        </ul>
      </section>
    """
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    chain_cards = _build_experimental_one_shot_autoplay_observer_cards(
        run_result=run_result,
    )
    turn_snapshots = _build_experimental_one_shot_autoplay_turn_observer_snapshots(
        run_result=run_result,
    )
    chain_cards_html = "".join(
        f"""
        <article class="assistant-source-echo">
          <div class="list-head">
            <h3>{escape(card["title"])}</h3>
            <span class="tag">{escape(card["badge"])}</span>
          </div>
          <ul class="meta-list">
            <li>preset：{escape(card["preset"])}</li>
            <li>observer 摘要：{escape(card["summary"])}</li>
          </ul>
        </article>
        """
        for card in chain_cards
    )
    turn_snapshot_html = "".join(
        f"""
        <article class="assistant-source-echo">
          <div class="list-head">
            <h3>{escape(snapshot["title"])}</h3>
            <span class="tag">{escape(snapshot["badge"])}</span>
          </div>
          <ul class="meta-list">
            <li>轮次阶段：{escape(snapshot["phase"])}</li>
            <li>run-local 摘要：{escape(snapshot["run_local_summary"])}</li>
            <li>continuity 摘要：{escape(snapshot["continuity_summary"])}</li>
            <li>finalized object：{escape(snapshot["finalized_kind"])}</li>
            <li>finalized 摘要：{escape(snapshot["finalized_text"])}</li>
            {f'<li>{escape(snapshot["stop_reason"])}</li>' if snapshot["stop_reason"] else ''}
          </ul>
        </article>
        """
        for snapshot in turn_snapshots
    )
    latest_snapshot = turn_snapshots[-1]
    latest_snapshot_html = f"""
      <article class="assistant-source-echo">
        <div class="list-head">
          <h3>最近一轮内部快照</h3>
          <span class="tag warn">{escape(latest_snapshot["badge"])}</span>
        </div>
        <ul class="meta-list">
          <li>轮次阶段：{escape(latest_snapshot["phase"])}</li>
          <li>run-local 摘要：{escape(latest_snapshot["run_local_summary"])}</li>
          <li>continuity 摘要：{escape(latest_snapshot["continuity_summary"])}</li>
          <li>finalized object：{escape(latest_snapshot["finalized_kind"])}</li>
          <li>finalized 摘要：{escape(latest_snapshot["finalized_text"])}</li>
          {f'<li>{escape(latest_snapshot["stop_reason"])}</li>' if latest_snapshot["stop_reason"] else ''}
        </ul>
      </article>
    """
    return f"""
      <section id="experimental-demo-observer" class="surface">
        <div class="surface-header">
          <div>
            <h2>Supervised Draft Observer</h2>
            <p>观察当前 bounded supervised draft run 的状态与 very small internal helper chain 快照。这里只是 keeper/internal observer，不是完整 runtime，也不是公开 explainability 面板。</p>
          </div>
          <span class="tag warn">{escape(status_label)}</span>
        </div>
        {observer_subheader_html}
        <ul class="meta-list">
          <li>模式：bounded one-shot supervised draft run</li>
          <li>{escape(current_run_copy.status_text)}</li>
          <li>{escape(current_run_copy.stop_reason_text)}</li>
          <li>已跑轮次：{escape(str(len(run_result.turn_records)))} / 最大 {escape(str(run_result.max_turns))}</li>
          <li>当前只显示 4 个代表性 internal helper object：种子上下文、跟进提示、执行意图、Memo 输入。</li>
        </ul>
        {latest_snapshot_html}
        {_render_experimental_demo_collapsible_block(
            section_id="experimental-demo-observer-chain",
            title="internal helper chain 详情",
            badge="4 items",
            body_html=chain_cards_html,
            helper_text="这些是当前 run 的 very small internal helper chain 摘要，不是公开 explainability contract。",
        )}
        {_render_experimental_demo_collapsible_block(
            section_id="experimental-demo-observer-turn-history",
            title="按轮内部快照",
            badge="turn-by-turn",
            body_html=turn_snapshot_html,
            helper_text="当前 helper chain 仍是 run-result-level final snapshot；按轮 finalized 先收成 recent-turn contract，再由 observer 卡片复用。contract 只保留 turn_index、status_label、finalized_kind、finalized_text、stop_reason；底层仍只复用现有 turn_records，不会为了 observer UI 再重跑一遍内部链。",
        )}
        <p class="helper">逐轮 run-local 结果仍看下方 Turn 卡片；这里的 internal chain 只代表当前 bounded supervised draft run 的最终快照，不是 per-turn raw dump，也不是 authoritative state。</p>
      </section>
    """


def _build_experimental_one_shot_run_summary_lines(
    *,
    run_result: ExperimentalOneShotRunResult,
) -> list[str]:
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    reason_label = EXPERIMENTAL_ONE_SHOT_ENDING_REASON_LABELS.get(
        run_result.ending_reason,
        run_result.ending_reason,
    )
    lines = [
        f"共自动运行 {len(run_result.turn_records)} 轮 / 最大 {run_result.max_turns} 轮。",
        f"结束状态：{status_label}。",
        f"结束原因：{reason_label}",
    ]
    if run_result.scenario_preset_ending is not None:
        judgment_label = EXPERIMENTAL_PRESET_ENDING_JUDGMENT_LABELS.get(
            run_result.scenario_preset_ending.judgment,
            run_result.scenario_preset_ending.judgment,
        )
        preset_label = _experimental_scenario_preset_label(
            run_result.scenario_preset_ending.preset_id
        )
        lines.append(f"场景 preset：{preset_label}（{run_result.scenario_preset_ending.preset_id}）")
        lines.append(f"场景结局判定：{judgment_label}。")
    if run_result.error_message:
        lines.append(f"错误摘要：{run_result.error_message}")
    if run_result.secret_breach_term:
        lines.append(f"可见侧命中禁区词：{run_result.secret_breach_term}")
    if run_result.narrative_work_note_value:
        lines.append(
            f"最终 run-local narrative_work_note：{_excerpt(run_result.narrative_work_note_value, limit=120)}"
        )
    if run_result.keeper_turn_note_value:
        lines.append(
            f"最终 keeper continuity：{_excerpt(run_result.keeper_turn_note_value, limit=120)}"
        )
    if run_result.visible_turn_note_value:
        lines.append(
            f"最终 visible continuity：{_excerpt(run_result.visible_turn_note_value, limit=120)}"
        )
    lines.append("说明：这只是当前页 run-local transcript / ending summary，不是 authoritative history。")
    return lines


def _render_experimental_one_shot_run_panel(
    *,
    run_result: ExperimentalOneShotRunResult,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
) -> str:
    if not run_result.turn_records:
        return ""
    observer_html = _render_experimental_one_shot_autoplay_observer_panel(
        run_result=run_result,
        last_run_recall=last_run_recall,
        session_loop_checkpoint=session_loop_checkpoint,
    )
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    scenario_preset_html = ""
    if run_result.scenario_preset_ending is not None:
        judgment_label = EXPERIMENTAL_PRESET_ENDING_JUDGMENT_LABELS.get(
            run_result.scenario_preset_ending.judgment,
            run_result.scenario_preset_ending.judgment,
        )
        preset_label = _experimental_scenario_preset_label(
            run_result.scenario_preset_ending.preset_id
        )
        scenario_preset_html = f"""
        <article class="assistant-source-echo">
          <div class="list-head">
            <h3>Scenario Preset Ending Judge</h3>
            <span class="tag warn">{escape(judgment_label)}</span>
          </div>
          <ul class="meta-list">
            <li>preset：{escape(preset_label)}（{escape(run_result.scenario_preset_ending.preset_id)}）</li>
            <li>ending judgment：{escape(judgment_label)}</li>
            <li>ending reason：{escape(run_result.scenario_preset_ending.reason)}</li>
            <li>ending recap：{escape(run_result.scenario_preset_ending.recap)}</li>
          </ul>
          <p class="helper">说明：这只是 preset-based / non-authoritative 的 ending interpretation，用于把当前 demo 收尾说清楚，不代表 scenario truth。</p>
        </article>
        """
    summary_html = "".join(
        f"<li>{escape(line)}</li>"
        for line in _build_experimental_one_shot_run_summary_lines(run_result=run_result)
    )
    transcript_html = "".join(
        f"""
        <article class="assistant-source-echo">
          <div class="list-head">
            <h3>Turn {escape(str(record.turn_index))}</h3>
            <span class="tag">run-local</span>
          </div>
          <ul class="meta-list">
            <li>AI KP：{escape(record.kp_summary or '当前无可用摘要。')}</li>
            <li>AI Investigator：{escape(record.investigator_summary or '当前无可用摘要。')}</li>
            <li>keeper continuity：{escape(record.keeper_continuity or '当前未形成 keeper continuity。')}</li>
            <li>visible continuity：{escape(record.visible_continuity or '当前未形成 visible continuity。')}</li>
            <li>narrative_work_note：{escape(record.narrative_work_note or '当前未形成 run-local narrative note。')}</li>
          </ul>
        </article>
        """
        for record in run_result.turn_records
    )
    return observer_html + f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>One-click Bounded Supervised Draft Run</h2>
            <p>当前页受控 supervised draft run：只复用 experimental blocks 与 run-local bridge，不会写入 authoritative state，也不是 full AI GM。上方 observer 只展示当前 run 的 very small internal chain 快照。</p>
          </div>
          <span class="tag warn">{escape(status_label)}</span>
        </div>
        <ul class="meta-list">{summary_html}</ul>
        {scenario_preset_html}
        {_render_experimental_demo_collapsible_block(
            section_id="experimental-demo-run-transcript",
            title="完整 run-local transcript",
            badge=f"{len(run_result.turn_records)} turns",
            body_html=transcript_html,
            helper_text="完整 turn transcript 继续保留，但默认收起，避免把首屏挤成长列表。",
        )}
      </section>
    """


def _render_experimental_ai_demo_turn_loop_form(
    *,
    session_id: str,
    selected_investigator_id: str,
    current_turn_index: int,
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    kp_payload: dict[str, str] | None,
    investigator_payload: dict[str, str] | None,
    kp_turn_bridge: dict[str, Any] | None = None,
    investigator_turn_bridge: dict[str, Any] | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    keeper_draft_applied: bool = False,
    visible_draft_applied: bool = False,
) -> str:
    if (
        current_turn_index <= 0
        or not selected_investigator_id
        or kp_payload is None
        or investigator_payload is None
        or kp_result is None
        or investigator_result is None
    ):
        return ""
    prior_kp_summary = _normalize_form_text(kp_payload.get("summary")) or "上一轮 AI KP 摘要暂缺。"
    prior_investigator_summary = (
        _normalize_form_text(investigator_payload.get("summary"))
        or "上一轮 AI investigator 摘要暂缺。"
    )
    narrative_note_target_id = _experimental_ai_demo_narrative_work_note_target_id(
        session_id
    )
    keeper_note_target_id = _experimental_ai_demo_keeper_continuity_target_id(session_id)
    visible_note_target_id = _experimental_ai_demo_visible_continuity_target_id(session_id)
    draft_echo_lines: list[str] = []
    if keeper_draft_applied:
        draft_echo_lines.append("已填入 keeper continuity bridge 草稿；仍需人工审阅、修改或清空。")
    if visible_draft_applied:
        draft_echo_lines.append("已填入公开 continuity bridge 草稿；仍需人工审阅、修改或清空。")
    draft_echo_html = (
        f'<article class="assistant-source-echo"><div class="list-head"><h3>当前页草稿填充</h3><span class="tag">drafted</span></div><ul class="meta-list">{"".join(f"<li>{escape(line)}</li>" for line in draft_echo_lines)}</ul></article>'
        if draft_echo_lines
        else ""
    )
    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>为下一轮补充上一轮实际结果 / Keeper 采纳情况</h2>
            <p>只在当前实验页内生效。你可以补充上一轮实际发生了什么、采纳了哪些建议，以及公开可见的结果变化，再人工触发下一轮。</p>
          </div>
          <span class="tag warn">page-local only</span>
        </div>
        <ul class="meta-list">
          <li>上一轮 AI KP 摘要：{escape(prior_kp_summary)}</li>
          <li>上一轮 AI investigator 摘要：{escape(prior_investigator_summary)}</li>
          <li>说明：这些补充只作为当前页临时 continuity bridge，不会写入 authoritative state。</li>
        </ul>
        {draft_echo_html}
        {_render_experimental_keeper_drafting_source_echo(
            draft_applied=keeper_draft_applied,
            evaluation_state=evaluation_state,
        )}
        {_render_experimental_visible_drafting_source_echo(
            draft_applied=visible_draft_applied,
        )}
        <form method="post" action="/app/sessions/{escape(session_id)}/experimental-ai-demo/run" class="form-stack">
          <input type="hidden" name="investigator_id" value="{escape(selected_investigator_id)}">
          <input type="hidden" name="current_turn_index" value="{current_turn_index}">
          <input type="hidden" name="current_kp_result_json" value="{escape(_assistant_result_hidden_json(kp_result))}">
          <input type="hidden" name="current_investigator_result_json" value="{escape(_assistant_result_hidden_json(investigator_result))}">
          <input type="hidden" name="current_kp_has_keeper_continuity" value="{1 if kp_turn_bridge and _normalize_form_text(kp_turn_bridge.get('keeper_adoption_and_outcome_note')) else 0}">
          <input type="hidden" name="current_kp_has_visible_continuity" value="{1 if kp_turn_bridge and _normalize_form_text(kp_turn_bridge.get('public_outcome_note')) else 0}">
          <input type="hidden" name="current_investigator_has_visible_continuity" value="{1 if investigator_turn_bridge and _normalize_form_text(investigator_turn_bridge.get('public_outcome_note')) else 0}">
          <input type="hidden" name="previous_kp_title" value="{escape(kp_payload.get('title') or '')}">
          <input type="hidden" name="previous_kp_summary" value="{escape(kp_payload.get('summary') or '')}">
          <input type="hidden" name="previous_kp_draft_excerpt" value="{escape(kp_payload.get('draft_excerpt') or '')}">
          <input type="hidden" name="previous_investigator_title" value="{escape(investigator_payload.get('title') or '')}">
          <input type="hidden" name="previous_investigator_summary" value="{escape(investigator_payload.get('summary') or '')}">
          <input type="hidden" name="previous_investigator_draft_excerpt" value="{escape(investigator_payload.get('draft_excerpt') or '')}">
          {_render_hidden_experimental_demo_evaluation_state_inputs(evaluation_state)}
          <label>
            当前页 narrative_work_note
            <textarea id="{escape(narrative_note_target_id)}" name="narrative_work_note" rows="4" placeholder="例如：先用潮气、旧账册和老板的短暂失态起场，再把压力推向 204 房登记与二楼动静。">{escape(narrative_work_note_value)}</textarea>
          </label>
          <p class="helper">只用于 Keeper 在当前 experimental 页整理 preview narrative handoff；这是 page-local working text，不是已执行结果，也不会写入 authoritative state。</p>
          <label>
            上一轮实际结果 / Keeper 采纳情况（仅 AI KP 可见）
            <textarea id="{escape(keeper_note_target_id)}" name="keeper_turn_outcome_note" rows="4" placeholder="例如：实际让秦老板先否认，再露出对 204 房登记的回避；当前压力从缺页账册转到二楼动静。">{escape(keeper_turn_note_value)}</textarea>
          </label>
          <p class="helper">这是当前页 keeper continuity working text，只供 Keeper 人工补充、覆写与下一轮实验输入使用；不会自动提交，也不会写入 authoritative state。</p>
          <label>
            上一轮公开可见结果摘要（供 AI Investigator 下一轮使用）
            <textarea id="{escape(visible_note_target_id)}" name="visible_turn_outcome_note" rows="3" placeholder="例如：老板回避了 204 房登记，调查员注意到账册缺页和二楼脚步声。">{escape(visible_turn_note_value)}</textarea>
          </label>
          <p class="helper">这是当前页 visible continuity working text，只能带入公开可见内容；仍需 Keeper 人工编辑，且不会自动提交或写入 authoritative state。</p>
          <button class="button-button ghost" type="submit" formaction="/app/sessions/{escape(session_id)}/experimental-ai-demo/draft-continuity">起草 continuity bridge 草稿</button>
          <button class="button-button ghost" type="submit" formaction="/app/sessions/{escape(session_id)}/experimental-ai-demo/self-play-preview">运行 self-play 预演链</button>
          <button class="button-button secondary" type="submit">生成下一轮实验回合</button>
        </form>
      </section>
    """


def _render_experimental_ai_demo_evaluation_rubric(
    *,
    session_id: str,
    selected_investigator_id: str,
    current_turn_index: int,
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    kp_turn_bridge: dict[str, Any] | None = None,
    investigator_turn_bridge: dict[str, Any] | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    keeper_draft_applied: bool = False,
    visible_draft_applied: bool = False,
) -> str:
    if (
        current_turn_index <= 0
        or not selected_investigator_id
        or kp_result is None
        or investigator_result is None
    ):
        return ""
    evaluation_state = dict(evaluation_state or {})
    options_html = "".join(
        f'<option value="{escape(value)}"{{selected}}>{escape(label)}</option>'
        for value, label in EXPERIMENTAL_DEMO_RUBRIC_VALUE_LABELS.items()
    )
    field_html_parts: list[str] = []
    summary_items: list[str] = []
    for field_name, field_label in EXPERIMENTAL_DEMO_RUBRIC_FIELD_LABELS.items():
        selected_value = evaluation_state.get(field_name, "")
        selected_label = EXPERIMENTAL_DEMO_RUBRIC_VALUE_LABELS.get(selected_value)
        rendered_options = options_html.replace(
            "{selected}",
            "",
        )
        if selected_value and selected_label:
            rendered_options = "".join(
                (
                    f'<option value="">未评</option>',
                    "".join(
                        f'<option value="{escape(value)}"{" selected" if value == selected_value else ""}>{escape(label)}</option>'
                        for value, label in EXPERIMENTAL_DEMO_RUBRIC_VALUE_LABELS.items()
                    ),
                )
            )
            summary_items.append(f"<li>{escape(field_label)}：{escape(selected_label)}</li>")
        else:
            rendered_options = "".join(
                (
                    '<option value="" selected>未评</option>',
                    "".join(
                        f'<option value="{escape(value)}">{escape(label)}</option>'
                        for value, label in EXPERIMENTAL_DEMO_RUBRIC_VALUE_LABELS.items()
                    ),
                )
            )
        field_html_parts.append(
            f"""
            <label>
              {escape(field_label)}
              <select name="{escape(field_name)}">
                {rendered_options}
              </select>
            </label>
            """
        )
    evaluation_label = evaluation_state.get("evaluation_label", "")
    evaluation_note = evaluation_state.get("evaluation_note", "")
    summary_html = ""
    if summary_items or evaluation_note or evaluation_label:
        label_html = (
            f"<p class=\"helper\">当前实验标签：{escape(evaluation_label)}</p>"
            if evaluation_label
            else ""
        )
        note_html = (
            f"<p class=\"helper\">备注：{escape(evaluation_note)}</p>"
            if evaluation_note
            else ""
        )
        summary_html = f"""
          <div class="card-list">
            <article class="assistant-source-echo">
              <div class="list-head">
                <h3>当前页评估回显</h3>
                <span class="tag">keeper review</span>
              </div>
              {label_html}
              <ul class="meta-list">{''.join(summary_items)}</ul>
              {note_html}
            </article>
          </div>
        """
    return f"""
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>当前页实验评估</h2>
            <p>只用于 keeper 比较当前轮或当前次实验的质量，不会写入 authoritative state，也不会跨刷新持久化。</p>
          </div>
          <span class="tag warn">page-local rubric</span>
        </div>
        {summary_html}
        <form method="post" action="/app/sessions/{escape(session_id)}/experimental-ai-demo/evaluate" class="form-stack">
          <input type="hidden" name="investigator_id" value="{escape(selected_investigator_id)}">
          <input type="hidden" name="current_turn_index" value="{current_turn_index}">
          <input type="hidden" name="current_kp_result_json" value="{escape(_assistant_result_hidden_json(kp_result))}">
          <input type="hidden" name="current_investigator_result_json" value="{escape(_assistant_result_hidden_json(investigator_result))}">
          <input type="hidden" name="current_kp_has_keeper_continuity" value="{1 if kp_turn_bridge and _normalize_form_text(kp_turn_bridge.get('keeper_adoption_and_outcome_note')) else 0}">
          <input type="hidden" name="current_kp_has_visible_continuity" value="{1 if kp_turn_bridge and _normalize_form_text(kp_turn_bridge.get('public_outcome_note')) else 0}">
          <input type="hidden" name="current_investigator_has_visible_continuity" value="{1 if investigator_turn_bridge and _normalize_form_text(investigator_turn_bridge.get('public_outcome_note')) else 0}">
          <input type="hidden" name="current_narrative_work_note" value="{escape(narrative_work_note_value)}">
          <input type="hidden" name="current_keeper_turn_outcome_note" value="{escape(keeper_turn_note_value)}">
          <input type="hidden" name="current_visible_turn_outcome_note" value="{escape(visible_turn_note_value)}">
          <input type="hidden" name="current_keeper_draft_applied" value="{1 if keeper_draft_applied else 0}">
          <input type="hidden" name="current_visible_draft_applied" value="{1 if visible_draft_applied else 0}">
          <label>
            当前实验标签 / 比较说明（可选）
            <input type="text" name="evaluation_label" value="{escape(evaluation_label)}" maxlength="120" placeholder="例如：continuity 写法 2 / 更激进的 KP framing / temp 低">
          </label>
          {''.join(field_html_parts)}
          <label>
            评估备注（可选）
            <textarea name="evaluation_note" rows="3" placeholder="例如：KP 开场更稳了，但 investigator 提案第二轮开始略重复。">{escape(evaluation_note)}</textarea>
          </label>
          <button class="button-button secondary" type="submit">记录当前页评估</button>
        </form>
      </section>
    """


def _generate_local_llm_assistant(
    *,
    local_llm_service: LocalLLMService,
    workspace_key: str,
    task_key: str,
    task_label: str,
    context: dict[str, Any],
) -> LocalLLMAssistantResult:
    return local_llm_service.generate_assistant(
        LocalLLMAssistantRequest(
            workspace_key=workspace_key,
            task_key=task_key,
            task_label=task_label,
            context=json.loads(json.dumps(context, ensure_ascii=False, default=str)),
        )
    )


def _exception_status_code(exc: BaseException) -> int:
    if isinstance(exc, LookupError):
        return status.HTTP_404_NOT_FOUND
    if isinstance(exc, PermissionError):
        return status.HTTP_403_FORBIDDEN
    if isinstance(exc, ConflictError):
        return status.HTTP_409_CONFLICT
    return status.HTTP_400_BAD_REQUEST


def _page_head(
    *,
    eyebrow: str,
    title: str,
    summary: str,
    actions: list[tuple[str, str, str]] | None = None,
) -> str:
    action_links = "".join(
        f'<a class="button-link {escape(kind)}" href="{escape(href, quote=True)}">{escape(label)}</a>'
        for label, href, kind in (actions or [])
    )
    toolbar = f'<div class="toolbar">{action_links}</div>' if action_links else ""
    return (
        '<section class="page-head">'
        f'<p class="eyebrow">{escape(eyebrow)}</p>'
        f"<h1>{escape(title)}</h1>"
        f"<p>{escape(summary)}</p>"
        f"{toolbar}"
        "</section>"
    )


def _short_session_id(session_id: str) -> str:
    if len(session_id) <= 18:
        return session_id
    return f"{session_id[:12]}…{session_id[-4:]}"


def _app_link(
    *,
    label: str,
    href: str,
    active: bool = False,
    meta: str | None = None,
    disabled: bool = False,
) -> str:
    classes = ["nav-link"]
    if active:
        classes.append("active")
    if disabled:
        classes.append("disabled")
    meta_html = f'<span class="nav-meta">{escape(meta)}</span>' if meta else ""
    return (
        f'<a class="{" ".join(classes)}" href="{escape(href, quote=True)}">'
        f'<span class="nav-label">{escape(label)}</span>{meta_html}</a>'
    )


def _render_sidebar(
    *,
    active_section: str,
    session_snapshot: dict[str, Any] | None = None,
    active_viewer_id: str | None = None,
) -> str:
    session_id = str((session_snapshot or {}).get("session_id") or "")
    short_session_id = _short_session_id(session_id)
    participants = [
        participant
        for participant in (session_snapshot or {}).get("participants") or []
        if isinstance(participant, dict)
    ]
    investigators = _human_investigators(
        participants,
        keeper_id=(session_snapshot or {}).get("keeper_id"),
    )
    default_investigator_id = (
        active_viewer_id
        or str((investigators[0].get("actor_id") if investigators else "") or "")
    )
    session_title = str(
        ((session_snapshot or {}).get("scenario") or {}).get("title") or "未选择会话"
    )
    current_scene, current_beat_id, current_beat_title = _scene_and_beat(session_snapshot or {})
    primary_links = [
        _app_link(
            label="会话",
            href="/app/sessions",
            active=active_section == "sessions",
            meta="Sessions",
        ),
        _app_link(
            label="主持人",
            href=(f"/app/sessions/{session_id}/keeper" if session_id else "/app/sessions"),
            active=active_section == "keeper",
            meta="Keeper Workspace",
            disabled=not session_id,
        ),
        _app_link(
            label="调查员",
            href=(
                f"/app/sessions/{session_id}/investigator/{default_investigator_id}"
                if session_id and default_investigator_id
                else "/app/sessions"
            ),
            active=active_section == "investigator",
            meta=("Investigator" if default_investigator_id else "先选择会话"),
            disabled=not (session_id and default_investigator_id),
        ),
        _app_link(
            label="资料",
            href=(
                f"/app/knowledge?{urlencode({'session_id': session_id})}"
                if session_id
                else "/app/knowledge"
            ),
            active=active_section == "knowledge",
            meta="Knowledge",
        ),
        _app_link(
            label="回顾 / 审查",
            href=(f"/app/sessions/{session_id}/recap" if session_id else "/app/sessions"),
            active=active_section == "recap",
            meta="Recap / Review",
            disabled=not session_id,
        ),
        _app_link(
            label="主持手册",
            href="/app/scenario-scaffold",
            active=active_section == "scenario_scaffold",
            meta="雾港钟声",
        ),
        _app_link(
            label="三回合草稿审查",
            href="/app/bounded-sequence-review",
            active=active_section == "bounded_sequence_review",
            meta="Read-only review",
        ),
    ]
    context_html = ""
    if session_id:
        investigator_links = "".join(
            f'<a class="context-link" href="/app/sessions/{session_id}/investigator/{escape(str(investigator.get("actor_id") or ""))}">'
            f'<span>{escape(str(investigator.get("display_name") or investigator.get("actor_id") or "调查员"))}</span>'
            f'<span class="nav-meta">{escape(str(investigator.get("actor_id") or ""))}</span></a>'
            for investigator in investigators[:4]
        )
        group_name = _group_label((session_snapshot or {}).get("playtest_group"))
        group_href = (
            f'/app/groups/{quote(str((session_snapshot or {}).get("playtest_group") or ""))}'
            if (session_snapshot or {}).get("playtest_group")
            else ""
        )
        group_value = (
            f'<a href="{escape(group_href, quote=True)}">{escape(group_name)}</a>'
            if group_href
            else escape(group_name)
        )
        context_html = f"""
          <section class="context-card">
            <h2>当前会话</h2>
            <div class="context-stack">
              <div>
                <p class="eyebrow">Current Session</p>
                <p><strong>{escape(session_title)}</strong></p>
                <span class="session-short-id mono">{escape(short_session_id)}</span>
              </div>
              <div class="pill-row">
                {_status_pill((session_snapshot or {}).get("status"))}
                <span class="tag">{escape(current_scene)}</span>
              </div>
              <ul class="meta-list">
                <li>当前 beat：<span class="mono">{escape(str(current_beat_id or "无"))}</span></li>
                <li>beat 标题：{escape(str(current_beat_title or "未命名节点"))}</li>
                <li>KP：{escape(str((session_snapshot or {}).get("keeper_name") or "KP"))}</li>
                <li>分组：{group_value}</li>
              </ul>
              <details class="web-shell-advanced">
                <summary>高级 / Debug</summary>
                <p>完整 session id：<code>{escape(session_id)}</code></p>
              </details>
            </div>
          </section>
          <section class="context-card">
            <h2>工作区</h2>
            <div class="link-stack">
              <a class="context-link" href="/app/sessions/{session_id}"><span>会话总览</span><span class="nav-meta">Session Overview</span></a>
              <a class="context-link" href="/app/sessions/{session_id}/keeper"><span>主持人工作区</span><span class="nav-meta">Keeper Workspace</span></a>
              {investigator_links or '<p class="empty">当前没有可进入的调查员工作区。</p>'}
              <a class="context-link" href="/app/sessions/{session_id}/recap"><span>回顾 / 审查</span><span class="nav-meta">Recap / Review</span></a>
            </div>
          </section>
        """
    return f"""
      <section class="brand">
        <p class="brand-kicker">internal / local web app</p>
        <h1>本地跑团工作台</h1>
        <p><strong>Local CoC Workspace</strong><br />Launcher 只负责打开本地服务；主要流程在这里完成：会话、主持人、调查员、资料和审查。</p>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <p>Legacy identity: Local Web App Shell</p>
          <p>Launcher 只负责打开本地服务与 demo 入口；sessions / keeper / investigator / demo workspace 是 legacy workflow 描述。</p>
          <p>Call of Cthulhu 7e · internal workflow surface</p>
        </details>
      </section>
      <nav class="nav-group" aria-label="主要导航">
        <h2>导航</h2>
        <div class="nav-stack">
          {"".join(primary_links)}
        </div>
      </nav>
      {context_html}
    """


def _character_snapshot(
    participant: dict[str, Any] | None,
    state: dict[str, Any] | None,
) -> str:
    participant = participant or {}
    state = state or {}
    character = participant.get("character") or {}
    hp_max = character.get("max_hit_points")
    mp_max = character.get("max_magic_points")
    status_tags: list[str] = []
    if state.get("heavy_wound_active"):
        status_tags.append('<span class="tag warn">重伤</span>')
    if state.get("is_dying"):
        status_tags.append('<span class="tag danger">濒死</span>')
    if state.get("is_stable"):
        status_tags.append('<span class="tag success">已稳定</span>')
    if state.get("rescue_window_open"):
        status_tags.append('<span class="tag warn">短时可救</span>')
    if state.get("death_confirmed"):
        status_tags.append('<span class="tag danger">已死亡</span>')
    for status in list(state.get("status_effects") or [])[:4]:
        status_tags.append(f'<span class="tag warn">{escape(str(status))}</span>')
    for condition in list(state.get("temporary_conditions") or [])[:4]:
        status_tags.append(f'<span class="tag warn">{escape(str(condition))}</span>')
    if not status_tags:
        status_tags.append('<span class="tag success">状态平稳</span>')
    latest_recovery = (state.get("wound_recovery_history") or [])[-1:]
    latest_recovery_html = ""
    if latest_recovery:
        recovery = latest_recovery[0]
        latest_recovery_html = (
            '<p class="helper">最近伤势恢复：'
            f'{escape(str(recovery.get("elapsed_days") or "—"))} 天 · '
            f'+{escape(str(recovery.get("hp_recovered") or 0))} HP · '
            f'{escape(str(recovery.get("hp_before") or 0))} → '
            f'{escape(str(recovery.get("hp_after") or 0))}；由 Keeper 确认。</p>'
        )
    latest_mp_recovery = (state.get("magic_point_recovery_history") or [])[-1:]
    latest_mp_recovery_html = ""
    if latest_mp_recovery:
        recovery = latest_mp_recovery[0]
        latest_mp_recovery_html = (
            '<p class="helper">最近魔法值恢复：'
            f'{escape(str(recovery.get("elapsed_hours") or "—"))} 小时 · '
            f'+{escape(str(recovery.get("mp_recovered") or 0))} MP · '
            f'{escape(str(recovery.get("mp_before") or 0))} → '
            f'{escape(str(recovery.get("mp_after") or 0))}；由 Keeper 确认。</p>'
        )
    return f"""
      <div class="metric-grid">
        <article class="metric">
          <p class="metric-label">HP</p>
          <strong>{escape(str(state.get('current_hit_points', '—')))}</strong>
          <span>/ {escape(str(hp_max if hp_max is not None else '—'))}</span>
        </article>
        <article class="metric">
          <p class="metric-label">SAN</p>
          <strong>{escape(str(state.get('current_sanity', '—')))}</strong>
          <span>当前理智</span>
        </article>
        <article class="metric">
          <p class="metric-label">MP</p>
          <strong>{escape(str(state.get('current_magic_points', '—')))}</strong>
          <span>/ {escape(str(mp_max if mp_max is not None else '—'))}</span>
        </article>
        <article class="metric">
          <p class="metric-label">幸运</p>
          <strong>{escape(str(state.get('current_luck', '—')))}</strong>
          <span>不可恢复的当前余额</span>
        </article>
      </div>
      <div class="pill-row">{''.join(status_tags)}</div>
      {latest_recovery_html}
      {latest_mp_recovery_html}
    """


def _render_session_card(session: dict[str, Any]) -> str:
    session_id = str(session.get("session_id") or "")
    scenario = session.get("scenario") or {}
    participants = [
        participant
        for participant in session.get("participants") or []
        if isinstance(participant, dict)
    ]
    investigators = _human_investigators(participants, keeper_id=session.get("keeper_id"))
    first_investigator_id = str((investigators[0].get("actor_id") if investigators else "") or "")
    current_scene, beat_id, beat_title = _scene_and_beat(session)
    progress_state = session.get("progress_state") or {}
    active_prompt_count = len(progress_state.get("queued_kp_prompts") or [])
    active_objective_count = len(progress_state.get("active_scene_objectives") or [])
    combat_context = session.get("combat_context") or {}
    combat_label = _combat_context_display_label(combat_context)
    return f"""
      <article class="list-card">
        <div class="list-head">
          <h3>{escape(str(scenario.get('title') or '未命名会话'))}</h3>
          {_status_pill(session.get('status'))}
        </div>
        <p>{escape(_excerpt((session.get('current_scene') or {}).get('summary') or scenario.get('hook') or ''))}</p>
        <ul class="meta-list">
          <li>session_id：<code>{escape(session_id)}</code></li>
          <li>分组：{escape(_group_label(session.get('playtest_group')))}</li>
          <li>当前场景：{escape(current_scene)}</li>
          <li>当前 beat：<span class="mono">{escape(str(beat_id or '无'))}</span> / {escape(str(beat_title or '未命名节点'))}</li>
          <li>调查员：{escape(str(len(investigators)))}</li>
          <li>待处理提示 / 目标：{escape(str(active_prompt_count))} / {escape(str(active_objective_count))}</li>
          <li>战斗上下文：{escape(combat_label)}</li>
        </ul>
        <div class="toolbar">
          <a class="button-link ghost" href="/app/sessions/{escape(session_id)}">总览</a>
          <a class="button-link secondary" href="/app/sessions/{escape(session_id)}/keeper">Keeper</a>
          {
              f'<a class="button-link ghost" href="/app/sessions/{escape(session_id)}/investigator/{escape(first_investigator_id)}">Investigator</a>'
              if first_investigator_id
              else '<span class="button-link ghost">暂无调查员</span>'
          }
          <a class="button-link ghost" href="/app/sessions/{escape(session_id)}/recap">Recap</a>
        </div>
      </article>
    """


def _is_demo_boot_enabled(raw_value: Any) -> bool:
    normalized = (_normalize_form_text(raw_value) or "").lower()
    return normalized in {"1", "true", "yes", "on"}


def _is_live_playthrough_beta_enabled(raw_value: Any) -> bool:
    return _is_demo_boot_enabled(raw_value)


DEMO_BOOT_PLAYTEST_GROUP = "内部 Observer Demo"


def _normalize_demo_boot_scenario_template_override(raw_value: Any) -> str:
    template_id = _normalize_form_text(raw_value) or ""
    if template_id and _get_playtest_scenario_template(template_id) is not None:
        return template_id
    return ""


def _normalize_demo_boot_scenario_template(raw_value: Any) -> str:
    return (
        _normalize_demo_boot_scenario_template_override(raw_value)
        or "whispering_guesthouse"
    )


def _build_demo_boot_setup_form_values(
    *,
    playtest_group: str | None = None,
    scenario_template: str | None = None,
) -> dict[str, Any]:
    values = _default_playtest_setup_form_values()
    values["keeper_name"] = "内部演示KP"
    values["playtest_group"] = _normalize_form_text(playtest_group) or DEMO_BOOT_PLAYTEST_GROUP
    values["scenario_template"] = _normalize_demo_boot_scenario_template(
        scenario_template
    )
    values["investigator_names"] = ["演示调查员", "", "", ""]
    return values


def _scenario_scene_payload(
    scenario_payload: Mapping[str, Any],
    *,
    scene_id: str,
) -> dict[str, Any] | None:
    for scene in scenario_payload.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        if _normalize_form_text(scene.get("scene_id")) == scene_id:
            return dict(scene)
    return None


def _scenario_clue_payload(
    scenario_payload: Mapping[str, Any],
    *,
    clue_id: str,
) -> dict[str, Any] | None:
    for clue in scenario_payload.get("clues") or []:
        if not isinstance(clue, dict):
            continue
        if _normalize_form_text(clue.get("clue_id")) == clue_id:
            return dict(clue)
    return None


def _scenario_beat_payload(
    scenario_payload: Mapping[str, Any],
    *,
    beat_id: str,
) -> dict[str, Any] | None:
    for beat in scenario_payload.get("beats") or []:
        if not isinstance(beat, dict):
            continue
        if _normalize_form_text(beat.get("beat_id")) == beat_id:
            return dict(beat)
    return None


def _scenario_scene_objective_payload(
    scene_payload: Mapping[str, Any],
    *,
    objective_id: str,
) -> dict[str, Any] | None:
    for objective in scene_payload.get("scene_objectives") or []:
        if not isinstance(objective, dict):
            continue
        if _normalize_form_text(objective.get("objective_id")) == objective_id:
            return dict(objective)
    return None


def _experimental_midnight_archive_live_beta_seed_applicable(
    *,
    snapshot: Mapping[str, Any],
) -> bool:
    scenario_payload = snapshot.get("scenario") or {}
    if _normalize_form_text(scenario_payload.get("scenario_id")) != "scenario.midnight_archive":
        return False
    current_scene = snapshot.get("current_scene") or {}
    progress_state = snapshot.get("progress_state") or {}
    return (
        _normalize_form_text(current_scene.get("scene_id")) == "scene.archive_reading_room"
        and _normalize_form_text(progress_state.get("current_beat"))
        in {"", "beat.archive_review_catalog"}
    )


def _apply_experimental_midnight_archive_live_beta_start_state_seed(
    *,
    snapshot: dict[str, Any],
    keeper_view: InvestigatorView,
    investigator_view: dict[str, Any],
    selected_investigator_id: str,
) -> tuple[dict[str, Any], InvestigatorView, dict[str, Any], bool]:
    if not _experimental_midnight_archive_live_beta_seed_applicable(snapshot=snapshot):
        return snapshot, keeper_view, investigator_view, False
    scenario_payload = snapshot.get("scenario") or {}
    reading_room = _scenario_scene_payload(
        scenario_payload,
        scene_id="scene.archive_reading_room",
    )
    basement_stairs = _scenario_scene_payload(
        scenario_payload,
        scene_id="scene.archive_basement_stairs",
    )
    burned_memo = _scenario_clue_payload(
        scenario_payload,
        clue_id="clue.burned_memo",
    )
    review_catalog_beat = _scenario_beat_payload(
        scenario_payload,
        beat_id="beat.archive_review_catalog",
    )
    inspect_stairs_beat = _scenario_beat_payload(
        scenario_payload,
        beat_id="beat.archive_inspect_stairs",
    )
    if (
        reading_room is None
        or basement_stairs is None
        or burned_memo is None
        or review_catalog_beat is None
        or inspect_stairs_beat is None
    ):
        return snapshot, keeper_view, investigator_view, False
    review_catalog_objective = _scenario_scene_objective_payload(
        reading_room,
        objective_id="objective.archive.review_catalog",
    )
    inspect_stairs_objective = _scenario_scene_objective_payload(
        basement_stairs,
        objective_id="objective.archive.inspect_stairs",
    )
    if review_catalog_objective is None or inspect_stairs_objective is None:
        return snapshot, keeper_view, investigator_view, False
    review_prompt = {}
    for consequence in review_catalog_beat.get("consequences") or []:
        if not isinstance(consequence, dict):
            continue
        for prompt in consequence.get("queue_kp_prompts") or []:
            if isinstance(prompt, dict):
                review_prompt = dict(prompt)
                break
        if review_prompt:
            break
    if not review_prompt:
        return snapshot, keeper_view, investigator_view, False

    timestamp = (
        _normalize_form_text((snapshot.get("progress_state") or {}).get("last_updated_at"))
        or _normalize_form_text(snapshot.get("updated_at"))
    )
    language_preference = _normalize_form_text(snapshot.get("language_preference")) or "zh-CN"
    seed_actor_id = (
        _normalize_form_text(selected_investigator_id)
        or _normalize_form_text(investigator_view.get("viewer_id"))
        or ""
    )
    keeper_id = _normalize_form_text(snapshot.get("keeper_id")) or ""
    reading_title = _normalize_form_text(reading_room.get("title")) or "阅览室"
    basement_title = _normalize_form_text(basement_stairs.get("title")) or "地下楼梯间"
    review_beat_id = _normalize_form_text(review_catalog_beat.get("beat_id")) or "beat.archive_review_catalog"
    inspect_beat_id = _normalize_form_text(inspect_stairs_beat.get("beat_id")) or "beat.archive_inspect_stairs"
    review_beat_title = _normalize_form_text(review_catalog_beat.get("title")) or "核对夜间借阅目录"
    inspect_beat_title = _normalize_form_text(inspect_stairs_beat.get("title")) or "检查地下楼梯间"
    review_objective_text = (
        _normalize_form_text(review_catalog_objective.get("text"))
        or "确认是否有人在档案馆关闭后进入地下区域"
    )
    inspect_objective_text = (
        _normalize_form_text(inspect_stairs_objective.get("text"))
        or "判断楼梯间异常是否值得立即下探"
    )
    prompt_text = (
        _normalize_form_text(review_prompt.get("prompt_text"))
        or "KP：守夜人提到地下楼梯间时，应明显压低声音并看向走廊尽头。"
    )
    prompt_category = _normalize_form_text(review_prompt.get("category")) or "npc_reaction"
    prompt_reason = (
        _normalize_form_text(review_prompt.get("reason"))
        or "阅览室线索让守夜人意识到调查员已接近真相。"
    )
    seed_event = {
        "event_id": f"event-live-beta-midnight-seed-{_normalize_form_text(snapshot.get('session_id')) or 'seed'}",
        "event_type": "player_action",
        "actor_id": seed_actor_id or None,
        "actor_type": "investigator",
        "visibility_scope": "public",
        "visible_to": [],
        "text": "调查员已先行核对夜间借阅目录，并顺着备注进入地下楼梯间。",
        "structured_payload": {
            "type": "experimental_live_beta_seed",
            "preset_id": "scenario.midnight_archive",
            "seed_kind": "catalog_review_basement_entry",
            "non_authoritative": True,
        },
        "rules_grounding": None,
        "is_authoritative": False,
        "hallucination_flag": False,
        "language_preference": language_preference,
        "created_at": timestamp,
    }
    queued_prompt = {
        "prompt_text": prompt_text,
        "beat_id": review_beat_id,
        "scene_id": _normalize_form_text(reading_room.get("scene_id")) or "scene.archive_reading_room",
        "category": prompt_category,
        "priority": _normalize_form_text(review_prompt.get("priority")) or "medium",
        "assigned_to": keeper_id or None,
        "notes": [],
        "status": "pending",
        "trigger_reason": prompt_reason,
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    unresolved_objective = {
        "objective_id": _normalize_form_text(inspect_stairs_objective.get("objective_id"))
        or "objective.archive.inspect_stairs",
        "text": inspect_objective_text,
        "scene_id": _normalize_form_text(basement_stairs.get("scene_id")) or "scene.archive_basement_stairs",
        "beat_id": inspect_beat_id,
        "origin": "scene",
        "trigger_reason": f"因场景切换公开场景“{basement_title}”",
        "resolved": False,
    }
    completed_objective = {
        "objective_id": _normalize_form_text(review_catalog_objective.get("objective_id"))
        or "objective.archive.review_catalog",
        "text": review_objective_text,
        "scene_id": _normalize_form_text(reading_room.get("scene_id")) or "scene.archive_reading_room",
        "beat_id": review_beat_id,
        "origin": "scene",
        "trigger_reason": f"由剧情节点“{review_beat_title}”推进完成",
        "completed_at": timestamp,
    }
    transition_history = [
        {
            "beat_id": review_beat_id,
            "transition": "completed",
            "summary": f"剧情节点“{review_beat_title}”已完成",
            "reason": "满足完成条件",
            "condition_refs": ["clue_discovered:clue.burned_memo"],
            "consequence_refs": [
                "unlock_beat:beat.archive_inspect_stairs",
                "reveal_scene:scene.archive_basement_stairs",
                "queue_kp_prompt:npc_reaction",
                "mark_scene_objective_complete:beat.archive_review_catalog",
            ],
        },
        {
            "beat_id": inspect_beat_id,
            "transition": "unlocked",
            "summary": f"剧情节点“{inspect_beat_title}”已解锁",
            "reason": f"由剧情节点“{review_beat_title}”的后续结果解锁",
            "condition_refs": [],
            "consequence_refs": [
                "unlock_beat:beat.archive_inspect_stairs",
                f"next_beat:{review_beat_id}->{inspect_beat_id}",
            ],
        },
        {
            "beat_id": inspect_beat_id,
            "transition": "current",
            "summary": f"当前推进节点已切换为“{inspect_beat_title}”",
            "reason": "已切换到当前可推进节点",
            "condition_refs": [],
            "consequence_refs": [],
        },
    ]
    prompt_line = (
        f"中优先提示（待处理 / {prompt_category}）：{prompt_text}"
        f"；指派：{keeper_id or 'keeper-1'}"
        f"；场景：{reading_title}（{_normalize_form_text(reading_room.get('scene_id')) or 'scene.archive_reading_room'}）"
        f"；节点：{review_beat_title}（{review_beat_id}）"
        f"；原因：{prompt_reason}"
    )
    objective_line = (
        f"待处理场景目标：{inspect_objective_text}"
        f"；场景：{basement_title}（{_normalize_form_text(basement_stairs.get('scene_id')) or 'scene.archive_basement_stairs'}）"
        f"；节点：{inspect_beat_title}（{inspect_beat_id}）"
        f"；原因：因场景切换公开场景“{basement_title}”"
    )
    completed_line = (
        f"最近完成目标：{review_objective_text}"
        f"；场景：{reading_title}（{_normalize_form_text(reading_room.get('scene_id')) or 'scene.archive_reading_room'}）"
        f"；节点：{review_beat_title}（{review_beat_id}）"
        f"；原因：由剧情节点“{review_beat_title}”推进完成"
    )
    progression_lines = [
        f"最近推进：当前推进节点已切换为“{inspect_beat_title}”；节点：{inspect_beat_title}（{inspect_beat_id}）；原因：已切换到当前可推进节点",
        f"最近推进：剧情节点“{inspect_beat_title}”已解锁；节点：{inspect_beat_title}（{inspect_beat_id}）；原因：由剧情节点“{review_beat_title}”的后续结果解锁",
        f"最近推进：剧情节点“{review_beat_title}”已完成；节点：{review_beat_title}（{review_beat_id}）；原因：满足完成条件",
    ]
    public_burned_memo = dict(burned_memo)
    public_burned_memo.update(
        {
            "status": "shared_with_party",
            "visibility_scope": "public",
            "discovered_by": [seed_actor_id] if seed_actor_id else [],
            "discovered_via": "experimental_live_beta_seed",
            "last_updated_at": timestamp,
        }
    )

    seeded_snapshot = deepcopy(snapshot)
    seeded_snapshot["current_scene"] = {
        "scene_id": _normalize_form_text(basement_stairs.get("scene_id")) or "scene.archive_basement_stairs",
        "title": basement_title,
        "summary": _normalize_form_text(basement_stairs.get("summary"))
        or "楼梯扶手带着异常温热，台阶边缘有像被拖拽过的细碎擦痕。",
        "phase": _normalize_form_text(basement_stairs.get("phase")) or "investigation",
    }
    snapshot_progress_state = dict(seeded_snapshot.get("progress_state") or {})
    snapshot_progress_state.update(
        {
            "current_beat": inspect_beat_id,
            "unlocked_beats": [inspect_beat_id],
            "completed_beats": [review_beat_id],
            "revealed_scene_refs": [
                _normalize_form_text(reading_room.get("scene_id")) or "scene.archive_reading_room",
                _normalize_form_text(basement_stairs.get("scene_id")) or "scene.archive_basement_stairs",
            ],
            "completed_objectives": [review_objective_text],
            "completed_scene_objectives": [review_objective_text],
            "completed_objective_history": [completed_objective],
            "queued_kp_prompts": [queued_prompt],
            "active_scene_objectives": [unresolved_objective],
            "transition_history": transition_history,
            "last_updated_at": timestamp or snapshot_progress_state.get("last_updated_at"),
        }
    )
    seeded_snapshot["progress_state"] = snapshot_progress_state

    keeper_view_payload = keeper_view.model_dump(mode="json")
    keeper_view_payload["current_scene"] = dict(seeded_snapshot["current_scene"])
    keeper_progress_state = dict(keeper_view_payload.get("progress_state") or {})
    keeper_progress_state.update(dict(snapshot_progress_state))
    keeper_view_payload["progress_state"] = keeper_progress_state
    keeper_visible_events = list(keeper_view_payload.get("visible_events") or [])
    keeper_visible_events.append(seed_event)
    keeper_view_payload["visible_events"] = keeper_visible_events
    keeper_scenario = dict(keeper_view_payload.get("scenario") or {})
    keeper_scenario_clues = []
    for clue in keeper_scenario.get("clues") or []:
        if not isinstance(clue, dict):
            continue
        clue_payload = dict(clue)
        if _normalize_form_text(clue_payload.get("clue_id")) == "clue.burned_memo":
            clue_payload.update(dict(public_burned_memo))
        keeper_scenario_clues.append(clue_payload)
    keeper_scenario["clues"] = keeper_scenario_clues
    keeper_view_payload["scenario"] = keeper_scenario
    keeper_view_payload["keeper_workflow"] = {
        "active_prompts": [queued_prompt],
        "unresolved_objectives": [unresolved_objective],
        "summary": {
            "active_prompt_count": 1,
            "unresolved_objective_count": 1,
            "recently_completed_objectives": [completed_objective],
            "recent_beat_transitions": transition_history,
            "prompt_lines": [prompt_line],
            "objective_lines": [objective_line],
            "completed_objective_lines": [completed_line],
            "progression_lines": progression_lines,
            "summary_lines": [
                prompt_line,
                objective_line,
                completed_line,
                *progression_lines,
            ],
        },
    }

    investigator_view_payload = deepcopy(investigator_view)
    investigator_view_payload["current_scene"] = dict(seeded_snapshot["current_scene"])
    investigator_visible_events = list(investigator_view_payload.get("visible_events") or [])
    investigator_visible_events.append(seed_event)
    investigator_view_payload["visible_events"] = investigator_visible_events
    investigator_scenario = dict(investigator_view_payload.get("scenario") or {})
    investigator_scenario["clues"] = [dict(public_burned_memo)]
    investigator_view_payload["scenario"] = investigator_scenario
    return (
        seeded_snapshot,
        InvestigatorView.model_validate(keeper_view_payload),
        investigator_view_payload,
        True,
    )


def _is_reusable_demo_boot_session(session: dict[str, Any]) -> bool:
    if _normalize_form_text(session.get("playtest_group")) != DEMO_BOOT_PLAYTEST_GROUP:
        return False
    session_id = _normalize_form_text(session.get("session_id")) or ""
    if not session_id:
        return False
    participants = [
        participant
        for participant in session.get("participants") or []
        if isinstance(participant, dict)
    ]
    return bool(
        _demo_investigator_candidates(
            participants,
            keeper_id=session.get("keeper_id"),
        )
    )


def _resolve_recent_demo_boot_session_id(sessions: list[dict[str, Any]]) -> str | None:
    for session in sessions:
        if _is_reusable_demo_boot_session(session):
            return _normalize_form_text(session.get("session_id")) or None
    return None


def _experimental_ai_demo_session_boot_href(session_id: str) -> str:
    return (
        f"/app/sessions/{session_id}/experimental-ai-demo"
        "?demo_boot=1#experimental-demo-one-shot-control"
    )


def _experimental_ai_demo_setup_boot_href(
    *,
    fresh: bool = False,
    live_beta: bool = False,
    scenario_template: str | None = None,
) -> str:
    params: list[str] = ["demo_boot=1"]
    if fresh:
        params.append("fresh=1")
    if live_beta:
        params.append("live_beta=1")
    normalized_scenario_template = _normalize_demo_boot_scenario_template_override(
        scenario_template
    )
    if normalized_scenario_template:
        params.append(
            "scenario_template=" + quote(normalized_scenario_template, safe="")
        )
    return "/app/setup?" + "&".join(params)


def _build_experimental_autopilot_last_run_recall_from_run_result(
    run_result: ExperimentalOneShotRunResult,
) -> ExperimentalAutopilotLastRunRecall:
    provider_name = ""
    model = ""
    for result in (
        run_result.kp_result,
        run_result.investigator_result,
        run_result.keeper_draft_result,
        run_result.visible_draft_result,
    ):
        if result is None:
            continue
        if result.provider_name or result.model:
            provider_name = _normalize_form_text(result.provider_name) or ""
            model = _normalize_form_text(result.model) or ""
            break
    return ExperimentalAutopilotLastRunRecall(
        ending_status=run_result.ending_status,
        ending_reason=run_result.ending_reason,
        provider_name=provider_name,
        model=model,
    )


def _read_experimental_autopilot_last_run_recall(
    source: Mapping[str, Any],
) -> ExperimentalAutopilotLastRunRecall | None:
    ending_status = _normalize_form_text(source.get("last_run_status")) or ""
    if not ending_status:
        return None
    return ExperimentalAutopilotLastRunRecall(
        ending_status=ending_status,
        ending_reason=_normalize_form_text(source.get("last_run_reason")) or "",
        provider_name=_normalize_form_text(source.get("last_run_provider")) or "",
        model=_normalize_form_text(source.get("last_run_model")) or "",
    )


def _experimental_autopilot_last_run_recall_query_params(
    recall: ExperimentalAutopilotLastRunRecall | None,
) -> dict[str, str]:
    if recall is None:
        return {}
    params = {
        "last_run_status": recall.ending_status,
        "last_run_reason": recall.ending_reason,
    }
    if recall.provider_name:
        params["last_run_provider"] = recall.provider_name
    if recall.model:
        params["last_run_model"] = recall.model
    return params


def _append_query_params(url: str, params: Mapping[str, str]) -> str:
    normalized_params = {
        key: value
        for key, value in params.items()
        if _normalize_form_text(value)
    }
    if not normalized_params:
        return url
    split = urlsplit(url)
    query_items = dict(parse_qsl(split.query, keep_blank_values=True))
    query_items.update(normalized_params)
    return urlunsplit(
        (
            split.scheme,
            split.netloc,
            split.path,
            urlencode(query_items),
            split.fragment,
        )
    )


def _experimental_ai_demo_session_boot_href_with_recall(
    session_id: str,
    *,
    recall: ExperimentalAutopilotLastRunRecall | None = None,
) -> str:
    return _append_query_params(
        _experimental_ai_demo_session_boot_href(session_id),
        _experimental_autopilot_last_run_recall_query_params(recall),
    )


def _experimental_ai_demo_setup_boot_href_with_recall(
    *,
    fresh: bool = False,
    live_beta: bool = False,
    scenario_template: str | None = None,
    recall: ExperimentalAutopilotLastRunRecall | None = None,
) -> str:
    return _append_query_params(
        _experimental_ai_demo_setup_boot_href(
            fresh=fresh,
            live_beta=live_beta,
            scenario_template=scenario_template,
        ),
        _experimental_autopilot_last_run_recall_query_params(recall),
    )


def _experimental_ai_demo_react_shell_launcher_href(
    *,
    demo_boot: bool = False,
    fresh: bool = False,
    live_beta: bool = False,
    scenario_template: str | None = None,
) -> str:
    params: list[str] = []
    if demo_boot:
        params.append("demo_boot=1")
    if fresh:
        params.append("fresh=1")
    if live_beta:
        params.append("live_beta=1")
    normalized_scenario_template = _normalize_demo_boot_scenario_template_override(
        scenario_template
    )
    if normalized_scenario_template:
        params.append(
            "scenario_template=" + quote(normalized_scenario_template, safe="")
        )
    if not params:
        return "/app/experimental-ai-demo/react-shell"
    return "/app/experimental-ai-demo/react-shell?" + "&".join(params)


def _experimental_ai_demo_react_shell_session_href(
    session_id: str,
    *,
    demo_boot: bool = False,
) -> str:
    url = f"/app/sessions/{session_id}/experimental-ai-demo/react-shell"
    if demo_boot:
        return url + "?demo_boot=1"
    return url


def _experimental_ai_demo_react_shell_state_href(session_id: str) -> str:
    return f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-state"


def _experimental_ai_demo_react_shell_action_href(
    session_id: str,
    *,
    action: str,
) -> str:
    return (
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/"
        f"{quote(action)}"
    )


def _experimental_ai_demo_react_shell_bootstrap_href() -> str:
    return "/app/experimental-ai-demo/react-shell/bootstrap"


def _experimental_ai_demo_react_shell_asset_path(asset_name: str) -> Path | None:
    normalized_asset_name = EXPERIMENTAL_REACT_SHELL_ASSET_FILENAMES.get(asset_name)
    if normalized_asset_name is None:
        return None
    return EXPERIMENTAL_REACT_SHELL_ROOT / normalized_asset_name


def _experimental_ai_demo_react_shell_asset_href(asset_name: str) -> str:
    asset_path = _experimental_ai_demo_react_shell_asset_path(asset_name)
    href = f"/app/experimental-ai-demo/react-shell-assets/{quote(asset_name)}"
    if asset_path is None or not asset_path.exists():
        return href
    return href + f"?v={asset_path.stat().st_mtime_ns}"


def _render_experimental_autopilot_last_run_recall_hidden_inputs(
    recall: ExperimentalAutopilotLastRunRecall | None,
) -> str:
    if recall is None:
        return ""
    params = _experimental_autopilot_last_run_recall_query_params(recall)
    return "".join(
        f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">'
        for name, value in params.items()
    )


def _render_experimental_autopilot_last_run_recall_surface(
    recall: ExperimentalAutopilotLastRunRecall | None,
) -> str:
    if recall is None:
        return ""
    recall_copy = _build_experimental_autopilot_last_run_copy(recall)
    runtime_html = ""
    if recall_copy.runtime_text:
        runtime_html = f"<li>{escape(recall_copy.runtime_text)}</li>"
    return f"""
      <article id="experimental-demo-last-run-token-history" class="assistant-source-echo">
        <div class="list-head">
          <h3>Last Supervised Run Recall</h3>
          <span class="tag">last run</span>
        </div>
        <ul class="meta-list">
          <li>{escape(recall_copy.status_text)}</li>
          <li>{escape(recall_copy.stop_reason_text)}</li>
          {runtime_html}
        </ul>
        <p class="helper">只保留最近一次 supervised draft run 的 very small recall，不是 full runtime history，也不是 diagnostics dashboard。</p>
      </article>
    """


def _build_experimental_autopilot_last_run_copy(
    recall: ExperimentalAutopilotLastRunRecall,
) -> ExperimentalAutopilotRuntimeCopy:
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        recall.ending_status,
        recall.ending_status,
    )
    reason_label = EXPERIMENTAL_ONE_SHOT_ENDING_REASON_LABELS.get(
        recall.ending_reason,
        recall.ending_reason,
    )
    return _build_experimental_autopilot_runtime_copy(
        subject_label="上一轮",
        status_label=status_label,
        reason_label=reason_label or "未记录",
        provider_name=recall.provider_name,
        model=recall.model,
    )


def _build_experimental_autopilot_runtime_copy(
    *,
    subject_label: str,
    status_label: str,
    reason_label: str | None = None,
    provider_name: str = "",
    model: str = "",
) -> ExperimentalAutopilotRuntimeCopy:
    runtime_parts: list[str] = []
    if provider_name:
        runtime_parts.append(f"provider：{provider_name}")
    if model:
        runtime_parts.append(f"model：{model}")
    runtime_text = ""
    if runtime_parts:
        runtime_text = f"{subject_label} runtime：" + " / ".join(runtime_parts)
    stop_reason_text = ""
    if reason_label:
        stop_reason_text = f"{subject_label}停止原因：{reason_label}"
    return ExperimentalAutopilotRuntimeCopy(
        status_text=f"{subject_label}状态：{status_label}",
        stop_reason_text=stop_reason_text,
        runtime_text=runtime_text,
    )


def _build_experimental_observer_current_state_copy(
    *,
    run_result: ExperimentalOneShotRunResult | None = None,
) -> ExperimentalAutopilotRuntimeCopy:
    if run_result is None:
        return _build_experimental_autopilot_runtime_copy(
            subject_label="当前请求",
            status_label="尚未开始",
        )
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    reason_label = EXPERIMENTAL_ONE_SHOT_ENDING_REASON_LABELS.get(
        run_result.ending_reason,
        run_result.ending_reason,
    )
    return _build_experimental_autopilot_runtime_copy(
        subject_label="当前请求",
        status_label=status_label,
        reason_label=reason_label,
    )


def _read_experimental_autonomous_session_loop_store(
    request: Request,
) -> dict[str, ExperimentalAutonomousSessionLoopCheckpoint]:
    store = getattr(request.app.state, "experimental_autonomous_session_loop_store", None)
    if not isinstance(store, dict):
        store = {}
        request.app.state.experimental_autonomous_session_loop_store = store
    return store


def _read_experimental_autonomous_session_loop_checkpoint(
    *,
    store: Mapping[str, ExperimentalAutonomousSessionLoopCheckpoint],
    session_id: str,
) -> ExperimentalAutonomousSessionLoopCheckpoint | None:
    checkpoint = store.get(session_id)
    if isinstance(checkpoint, ExperimentalAutonomousSessionLoopCheckpoint):
        return checkpoint
    return None


def _write_experimental_autonomous_session_loop_checkpoint(
    *,
    store: dict[str, ExperimentalAutonomousSessionLoopCheckpoint],
    session_id: str,
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint,
) -> None:
    store[session_id] = checkpoint


def _experimental_autonomous_session_loop_can_continue(
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None,
) -> bool:
    return bool(
        checkpoint is not None
        and checkpoint.ending_status == "max_turns"
        and checkpoint.current_turn_index > 0
    )


def _build_experimental_autonomous_session_loop_recall(
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint,
) -> ExperimentalAutopilotLastRunRecall:
    return ExperimentalAutopilotLastRunRecall(
        ending_status=checkpoint.ending_status,
        ending_reason=checkpoint.ending_reason,
        provider_name=checkpoint.provider_name,
        model=checkpoint.model,
    )


def _build_experimental_autonomous_session_loop_checkpoint_from_run_result(
    *,
    run_result: ExperimentalOneShotRunResult,
    selected_investigator_id: str,
    max_turns: int,
    previous_batch_count: int = 0,
) -> ExperimentalAutonomousSessionLoopCheckpoint:
    last_run_recall = _build_experimental_autopilot_last_run_recall_from_run_result(
        run_result
    )
    return ExperimentalAutonomousSessionLoopCheckpoint(
        selected_investigator_id=selected_investigator_id,
        current_turn_index=run_result.current_turn_index,
        last_batch_max_turns=max_turns,
        continuation_count=max(previous_batch_count, 0) + 1,
        ending_status=run_result.ending_status,
        ending_reason=run_result.ending_reason,
        provider_name=last_run_recall.provider_name,
        model=last_run_recall.model,
        narrative_work_note_value=run_result.narrative_work_note_value,
        keeper_turn_note_value=run_result.keeper_turn_note_value,
        visible_turn_note_value=run_result.visible_turn_note_value,
        previous_kp_payload=_assistant_result_turn_bridge_payload(run_result.kp_result),
        previous_investigator_payload=_assistant_result_turn_bridge_payload(
            run_result.investigator_result
        ),
        successful_turn_streak=run_result.successful_turn_streak,
        stagnation_streak=run_result.stagnation_streak,
        missing_continuity_streak=run_result.missing_continuity_streak,
        previous_signature=run_result.previous_signature,
    )


def _build_experimental_autonomous_session_loop_surface(
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint,
) -> ExperimentalAutonomousSessionLoopSurface:
    status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        checkpoint.ending_status,
        checkpoint.ending_status,
    )
    reason_label = EXPERIMENTAL_ONE_SHOT_ENDING_REASON_LABELS.get(
        checkpoint.ending_reason,
        checkpoint.ending_reason,
    )
    batch_copy = _build_experimental_autopilot_runtime_copy(
        subject_label="上一段",
        status_label=status_label,
        reason_label=reason_label or "未记录",
        provider_name=checkpoint.provider_name,
        model=checkpoint.model,
    )
    if _experimental_autonomous_session_loop_can_continue(checkpoint):
        return ExperimentalAutonomousSessionLoopSurface(
            phase="continuation_ready",
            badge_label="continuation ready",
            badge_tone="warn",
            loop_status_text=(
                f"当前 loop 状态：第 {checkpoint.continuation_count} 段 bounded batch 已到达边界，可继续第 "
                f"{checkpoint.continuation_count + 1} 段。"
            ),
            detail_text=(
                f"继续时会从第 {checkpoint.current_turn_index + 1} 轮开始，并复用当前 internal-only continuity "
                "checkpoint；仍然是 request-bounded 响应，不是 background job system，也不是 history platform。"
            ),
            batch_status_text=batch_copy.status_text,
            batch_stop_reason_text=batch_copy.stop_reason_text,
            batch_runtime_text=batch_copy.runtime_text,
        )
    badge_tone = "success"
    if checkpoint.ending_status in {"failure", "aborted"}:
        badge_tone = "danger"
    return ExperimentalAutonomousSessionLoopSurface(
        phase="terminal",
        badge_label="terminal checkpoint",
        badge_tone=badge_tone,
        loop_status_text=(
            f"当前 loop 状态：第 {checkpoint.continuation_count} 段 bounded batch 已收尾；"
            "当前 session 暂无继续入口。"
        ),
        detail_text=(
            "当前 checkpoint 只作为 very small internal continuity recall，帮助 Keeper 确认这次 bounded "
            "session 停在何处；不是 diagnostics dashboard，也不是 authoritative history。"
        ),
        batch_status_text=batch_copy.status_text,
        batch_stop_reason_text=batch_copy.stop_reason_text,
        batch_runtime_text=batch_copy.runtime_text,
    )


def _render_experimental_autonomous_session_loop_surface(
    *,
    session_id: str,
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint,
    investigator_candidates: list[dict[str, Any]],
    demo_boot: bool = False,
) -> str:
    surface = _build_experimental_autonomous_session_loop_surface(checkpoint)
    selected_label = checkpoint.selected_investigator_id or "未记录"
    for item in investigator_candidates:
        actor_id = str(item.get("actor_id") or "")
        if actor_id == checkpoint.selected_investigator_id:
            selected_label = str(item.get("display_name") or actor_id or "调查员")
            break
    checkpoint_parts: list[str] = []
    if checkpoint.narrative_work_note_value:
        checkpoint_parts.append("run-local narrative note")
    if checkpoint.keeper_turn_note_value:
        checkpoint_parts.append("keeper continuity")
    if checkpoint.visible_turn_note_value:
        checkpoint_parts.append("visible continuity")
    checkpoint_summary = (
        "continuity checkpoint：继续时会复用 " + " / ".join(checkpoint_parts) + "。"
        if checkpoint_parts
        else "continuity checkpoint：当前只保留 turn index 与上一轮 payload bridge。"
    )
    next_batch_html = ""
    if _experimental_autonomous_session_loop_can_continue(checkpoint):
        last_run_recall_hidden_inputs_html = (
            _render_experimental_autopilot_last_run_recall_hidden_inputs(
                _build_experimental_autonomous_session_loop_recall(checkpoint)
            )
        )
        next_batch_html = f"""
          <form id="experimental-demo-session-loop-continue" method="post" action="/app/sessions/{escape(session_id)}/experimental-ai-demo/continue-bounded-session" class="form-stack">
            <label>
              下一段最大轮数
              <input type="number" name="max_turns" min="1" max="{EXPERIMENTAL_ONE_SHOT_MAX_TURNS_LIMIT}" value="{escape(str(checkpoint.last_batch_max_turns))}">
            </label>
            {'<input type="hidden" name="demo_boot" value="1">' if demo_boot else ''}
            {last_run_recall_hidden_inputs_html}
            <p class="helper">继续入口只会复用当前 session 的 internal-only experimental checkpoint；不会后台续跑，也不会写入 authoritative state。</p>
            <div class="toolbar">
              <button class="button-button warn" type="submit">继续下一段 bounded batch</button>
            </div>
          </form>
        """
    return f"""
      <article id="experimental-demo-session-loop-surface" class="assistant-source-echo">
        <div class="list-head">
          <h3>Bounded Supervised Session Loop</h3>
          <span class="tag{(' ' + surface.badge_tone) if surface.badge_tone else ''}">{escape(surface.badge_label)}</span>
        </div>
        <ul class="meta-list">
          <li>{escape(surface.loop_status_text)}</li>
          <li>当前调查员视角：{escape(selected_label)}</li>
          <li>已完成批次：第 {escape(str(checkpoint.continuation_count))} 段。</li>
          <li>当前 session 已推进到第 {escape(str(checkpoint.current_turn_index))} 轮。</li>
          <li>{escape(f'下一段起点：第 {checkpoint.current_turn_index + 1} 轮。' if _experimental_autonomous_session_loop_can_continue(checkpoint) else f'当前收尾轮次：第 {checkpoint.current_turn_index} 轮。')}</li>
          <li>{escape(checkpoint_summary)}</li>
          <li>{escape(surface.batch_status_text)}</li>
          <li>{escape(surface.batch_stop_reason_text)}</li>
          {f'<li>{escape(surface.batch_runtime_text)}</li>' if surface.batch_runtime_text else ''}
        </ul>
        <p class="helper">{escape(surface.detail_text)}</p>
        {next_batch_html}
      </article>
    """


def _build_experimental_autonomous_session_loop_recap_copy(
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint,
) -> ExperimentalAutonomousSessionLoopRecapCopy:
    surface = _build_experimental_autonomous_session_loop_surface(checkpoint)
    next_turn_text = (
        f"下一段起点：第 {checkpoint.current_turn_index + 1} 轮。"
        if _experimental_autonomous_session_loop_can_continue(checkpoint)
        else f"当前收尾轮次：第 {checkpoint.current_turn_index} 轮。"
    )
    return ExperimentalAutonomousSessionLoopRecapCopy(
        loop_status_text=surface.loop_status_text,
        continuation_count_text=f"已完成批次：第 {checkpoint.continuation_count} 段。",
        next_turn_text=next_turn_text,
        batch_status_text=surface.batch_status_text,
        batch_stop_reason_text=surface.batch_stop_reason_text,
    )


def _build_experimental_observer_subheader_boundary_text(
    *,
    focus_text: str,
    single_entry_label: str,
    excluded_surface_label: str,
) -> str:
    return (
        f"observer subheader：只保留{focus_text}的 single-entry {single_entry_label}，"
        f"不是 history system，也不是 {excluded_surface_label}。"
    )


def _render_experimental_observer_subheader_strip(
    strip: ExperimentalObserverSubheaderStrip,
) -> str:
    item_html = "".join(
        '<span class="experimental-observer-recall-item">'
        f"{escape(item_text)}"
        "</span>"
        for item_text in strip.item_texts
    )
    tag_tone_suffix = f" {strip.tag_tone}" if strip.tag_tone else ""
    return f"""
      <div id="{escape(strip.element_id)}" class="experimental-observer-recall-strip">
        <span class="tag{tag_tone_suffix}">{escape(strip.tag_label)}</span>
        {item_html}
        <span class="experimental-observer-recall-item">{escape(strip.boundary_text)}</span>
      </div>
    """


def _build_experimental_observer_last_run_recall_strip(
    recall: ExperimentalAutopilotLastRunRecall | None,
) -> ExperimentalObserverSubheaderStrip | None:
    if recall is None:
        return None
    recall_copy = _build_experimental_autopilot_last_run_copy(recall)
    item_texts = [recall_copy.status_text, recall_copy.stop_reason_text]
    if recall_copy.runtime_text:
        item_texts.append(recall_copy.runtime_text)
    return ExperimentalObserverSubheaderStrip(
        element_id="experimental-demo-observer-last-run-recall",
        tag_label="last run",
        tag_tone="",
        item_texts=tuple(item_texts),
        boundary_text=_build_experimental_observer_subheader_boundary_text(
            focus_text="上一轮结果",
            single_entry_label="recall",
            excluded_surface_label="diagnostics dashboard",
        ),
    )


def _render_experimental_observer_last_run_recall_row(
    recall: ExperimentalAutopilotLastRunRecall | None,
) -> str:
    strip = _build_experimental_observer_last_run_recall_strip(recall)
    if strip is None:
        return ""
    return _render_experimental_observer_subheader_strip(strip)


def _build_experimental_observer_session_loop_checkpoint_recap_strip(
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None,
) -> ExperimentalObserverSubheaderStrip | None:
    if checkpoint is None:
        return None
    recap_copy = _build_experimental_autonomous_session_loop_recap_copy(checkpoint)
    return ExperimentalObserverSubheaderStrip(
        element_id="experimental-demo-observer-session-loop-recap",
        tag_label="checkpoint recap",
        tag_tone="warn",
        item_texts=(
            recap_copy.loop_status_text,
            recap_copy.batch_status_text,
            recap_copy.batch_stop_reason_text,
            recap_copy.continuation_count_text,
            recap_copy.next_turn_text,
        ),
        boundary_text=_build_experimental_observer_subheader_boundary_text(
            focus_text="session continuation 上下文",
            single_entry_label="checkpoint recap",
            excluded_surface_label="background runtime",
        ),
    )


def _render_experimental_observer_session_loop_checkpoint_recap_row(
    checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None,
) -> str:
    strip = _build_experimental_observer_session_loop_checkpoint_recap_strip(
        checkpoint
    )
    if strip is None:
        return ""
    return _render_experimental_observer_subheader_strip(strip)


def _render_experimental_observer_subheader_cluster(
    *,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
) -> str:
    strips = [
        strip
        for strip in (
            _build_experimental_observer_last_run_recall_strip(last_run_recall),
            _build_experimental_observer_session_loop_checkpoint_recap_strip(
                session_loop_checkpoint
            ),
        )
        if strip is not None
    ]
    if not strips:
        return ""
    strips_html = "".join(
        _render_experimental_observer_subheader_strip(strip) for strip in strips
    )
    return (
        '<div id="experimental-demo-observer-subheader" '
        'class="experimental-observer-subheader-cluster">'
        f"{strips_html}"
        "</div>"
    )


def _experimental_ai_demo_react_shell_detail_text(
    detail: dict[str, Any] | str | None,
) -> str:
    if detail is None:
        return ""
    if isinstance(detail, dict):
        return _normalize_form_text(detail.get("detail")) or json.dumps(
            detail,
            ensure_ascii=False,
        )
    return str(detail)


def _experimental_ai_demo_react_shell_live_beta_gate_detail(
    runtime_state: Mapping[str, Any],
) -> str:
    detail_parts = [
        _normalize_form_text(runtime_state.get("status_text")),
        _normalize_form_text(runtime_state.get("gate_text")),
        _normalize_form_text(runtime_state.get("guidance_text")),
    ]
    return " ".join(part for part in detail_parts if part)


def _experimental_ai_demo_session_title(snapshot: Mapping[str, Any]) -> str:
    scenario_payload = snapshot.get("scenario")
    if isinstance(scenario_payload, dict):
        return (
            _normalize_form_text(scenario_payload.get("title"))
            or _normalize_form_text(scenario_payload.get("title_zh"))
            or _normalize_form_text(scenario_payload.get("scenario_id"))
            or _normalize_form_text(snapshot.get("session_id"))
            or "未命名 Demo Session"
        )
    return _normalize_form_text(snapshot.get("session_id")) or "未命名 Demo Session"


def _experimental_ai_demo_selected_investigator_label(
    *,
    investigator_candidates: list[dict[str, Any]],
    selected_investigator_id: str,
) -> str:
    for item in investigator_candidates:
        actor_id = _normalize_form_text(item.get("actor_id")) or ""
        if actor_id == selected_investigator_id:
            return (
                _normalize_form_text(item.get("display_name"))
                or actor_id
                or "调查员"
            )
    return selected_investigator_id or "未选择"


def _experimental_observer_subheader_strip_payload(
    strip: ExperimentalObserverSubheaderStrip | None,
) -> dict[str, Any] | None:
    if strip is None:
        return None
    return {
        "element_id": strip.element_id,
        "tag_label": strip.tag_label,
        "tag_tone": strip.tag_tone,
        "item_texts": list(strip.item_texts),
        "boundary_text": strip.boundary_text,
    }


def _build_experimental_ai_demo_react_shell_llm_state(
    local_llm_service: LocalLLMService | None,
) -> dict[str, Any]:
    if local_llm_service is None:
        return {
            "service_ready": False,
            "enabled": False,
            "provider_kind": "",
            "provider_name": "",
            "model": "",
            "provider_configured": False,
            "endpoint_reachable": None,
            "model_available": None,
            "live_playthrough_allowed": False,
            "gate_status": "service_missing",
            "gate_label": "gate blocked",
            "gate_tone": "warn",
            "status_text": "本地运行时服务缺失。当前未注入 local LLM service。",
            "detail_text": "当前 bridge 服务尚未注入。renderer shell 不会直接接管 provider。",
            "gate_text": "supervised preview 当前未开放。当前没有可验证的本地运行时。",
            "guidance_text": "请先确认 local service 已注入，再判断当前本地 backend endpoint 与模型是否就绪；当前 supervised preview 主线仍是 Ollama。",
        }
    readiness = None
    probe_runtime_readiness = getattr(local_llm_service, "probe_runtime_readiness", None)
    if callable(probe_runtime_readiness):
        candidate = probe_runtime_readiness()
        if isinstance(candidate, LocalLLMRuntimeReadiness):
            readiness = candidate
        else:
            readiness = LocalLLMRuntimeReadiness(
                status=getattr(candidate, "status", "ready"),
                enabled=bool(getattr(candidate, "enabled", False)),
                provider_kind=_normalize_form_text(
                    getattr(candidate, "provider_kind", "")
                )
                or "",
                provider_name=_normalize_form_text(
                    getattr(candidate, "provider_name", "")
                )
                or "",
                model=_normalize_form_text(getattr(candidate, "model", "")) or "",
                provider_configured=bool(
                    getattr(candidate, "provider_configured", False)
                ),
                endpoint_reachable=getattr(candidate, "endpoint_reachable", None),
                model_available=getattr(candidate, "model_available", None),
                live_playthrough_allowed=bool(
                    getattr(candidate, "live_playthrough_allowed", False)
                ),
                configuration_error=_normalize_form_text(
                    getattr(candidate, "configuration_error", "")
                )
                or "",
                not_ready_reason=_normalize_form_text(
                    getattr(candidate, "not_ready_reason", "")
                )
                or "",
            )
    if readiness is None:
        provider = getattr(local_llm_service, "provider", None)
        enabled = bool(getattr(local_llm_service, "enabled", False))
        provider_name = _normalize_form_text(
            getattr(provider, "provider_name", "")
        ) or ""
        model = _normalize_form_text(getattr(provider, "model", "")) or ""
        provider_kind = _normalize_form_text(
            getattr(provider, "provider_kind", "")
        ) or "service_double"
        if not enabled:
            return {
                "service_ready": True,
                "enabled": False,
                "provider_kind": provider_kind,
                "provider_name": provider_name,
                "model": model,
                "provider_configured": provider is not None,
                "endpoint_reachable": None,
                "model_available": None,
                "live_playthrough_allowed": False,
                "gate_status": "disabled",
                "gate_label": "gate blocked",
                "gate_tone": "warn",
                "status_text": "本地运行时未启用。不会自动进入 real-Ollama supervised preview。",
                "detail_text": "当前本地运行时仍受开关约束。renderer shell 不会绕过 local LLM 开关。",
                "gate_text": "supervised preview 当前未开放。当前未启用本地运行时。",
                "guidance_text": "启用受控本地 Ollama 并确认模型可用后，再启动 supervised preview。",
            }
        return {
            "service_ready": True,
            "enabled": True,
            "provider_kind": provider_kind,
            "provider_name": provider_name,
            "model": model,
            "provider_configured": True,
            "endpoint_reachable": True,
            "model_available": True,
            "live_playthrough_allowed": True,
            "gate_status": "service_double_ready",
            "gate_label": "supervised preview allowed",
            "gate_tone": "success",
            "status_text": f"本地运行时已就绪。{provider_name or 'stub-local'} / {model or 'stub-model'}。",
            "detail_text": "当前 bridge 已受控接入。React shell 只复用 Local Backend Bridge 输出。",
            "gate_text": "supervised preview 当前已开放。当前运行时已标记 ready。",
            "guidance_text": "当前 high-frequency shell 只负责 honest Local Backend Bridge 呈现，不会改 provider contract。",
        }
    provider_summary = readiness.provider_name or (
        "ollama_local" if readiness.provider_kind == "ollama" else "local_llm"
    )
    model_summary = readiness.model or "未记录模型"
    if readiness.status == "disabled":
        return {
            "service_ready": True,
            "enabled": False,
            "provider_kind": readiness.provider_kind,
            "provider_name": readiness.provider_name,
            "model": readiness.model,
            "provider_configured": readiness.provider_configured,
            "endpoint_reachable": readiness.endpoint_reachable,
            "model_available": readiness.model_available,
            "live_playthrough_allowed": False,
            "gate_status": readiness.status,
            "gate_label": "gate blocked",
            "gate_tone": "warn",
            "status_text": "本地运行时未启用。不会自动进入 real-Ollama supervised preview。",
            "detail_text": "当前本地运行时仍受开关约束。renderer shell 不会绕过 local LLM 开关。",
            "gate_text": "supervised preview 当前未开放。当前未启用本地 LLM。",
            "guidance_text": "启用受控本地 Ollama 并确认目标模型可用后，再启动 supervised preview。",
        }
    if readiness.status == "provider_missing":
        provider_guidance_text = "请先确认本地服务配置已指向当前 local backend；如果要跑正式 supervised preview，请继续使用受控 Ollama 主线。"
        if readiness.provider_kind == "llamacpp":
            provider_guidance_text = (
                "请先配置本地 llama.cpp endpoint；即使配置完成，supervised preview 也仍默认保留给 Ollama 主线。"
            )
        return {
            "service_ready": True,
            "enabled": False,
            "provider_kind": readiness.provider_kind,
            "provider_name": readiness.provider_name,
            "model": readiness.model,
            "provider_configured": False,
            "endpoint_reachable": None,
            "model_available": None,
            "live_playthrough_allowed": False,
            "gate_status": readiness.status,
            "gate_label": "gate blocked",
            "gate_tone": "warn",
            "status_text": "本地运行时未就绪。当前 provider 尚未完成配置。",
            "detail_text": readiness.configuration_error
            or readiness.not_ready_reason
            or "当前 provider 未配置；renderer shell 不会替你接管本地模型进程。",
            "gate_text": "supervised preview 当前未开放。当前还没有可用 provider。",
            "guidance_text": provider_guidance_text,
        }
    if readiness.status == "provider_unsupported":
        detail_text = "当前 backend 仍走非 Ollama 路径。readiness gate 不会把它伪装成 real-Ollama 成功链。"
        gate_text = "supervised preview 当前未开放。当前 provider 不是受控本地 Ollama。"
        guidance_text = "如果要走 real-Ollama 成功链，请把本地 provider 切到 Ollama 并保留现有 restriction contract。"
        if readiness.provider_kind == "llamacpp":
            if readiness.endpoint_reachable and readiness.model_available:
                detail_text = "当前 llama.cpp backend 已连通且目标模型可见。supervised preview 仍保持 fail closed。"
            elif readiness.endpoint_reachable:
                detail_text = "当前 llama.cpp backend 已连通。serving/model 信息仍不完整。"
            gate_text = "supervised preview 当前未开放。当前 llama.cpp 仍只是 future seam。"
            guidance_text = "如果只是验证 future seam，可继续保留 llama.cpp 配置；如果要跑当前正式 demo，请切回 Ollama。"
        return {
            "service_ready": True,
            "enabled": True,
            "provider_kind": readiness.provider_kind,
            "provider_name": readiness.provider_name,
            "model": readiness.model,
            "provider_configured": readiness.provider_configured,
            "endpoint_reachable": readiness.endpoint_reachable,
            "model_available": readiness.model_available,
            "live_playthrough_allowed": False,
            "gate_status": readiness.status,
            "gate_label": "gate blocked",
            "gate_tone": "warn",
            "status_text": f"当前 backend 不是 Ollama 主线。{provider_summary} 仍按本地 backend 处理。",
            "detail_text": detail_text,
            "gate_text": gate_text,
            "guidance_text": guidance_text,
        }
    if readiness.status == "endpoint_unreachable":
        detail_text = "当前 Ollama endpoint 还不可达。Local Backend Bridge 尚未连通。"
        gate_text = "supervised preview 当前未开放。当前 Ollama endpoint 不可达。"
        guidance_text = "请先确认本地 Ollama 进程与 endpoint 已启动，再触发 supervised preview。"
        if readiness.provider_kind == "llamacpp":
            detail_text = "当前 llama.cpp endpoint 还不可达。future seam probe 尚未连通。"
            gate_text = "supervised preview 当前未开放。当前 llama.cpp endpoint 不可达。"
            guidance_text = "请先确认本地 llama.cpp 兼容服务已启动；即使连通，supervised preview 仍默认保留给 Ollama。"
        return {
            "service_ready": True,
            "enabled": True,
            "provider_kind": readiness.provider_kind,
            "provider_name": readiness.provider_name,
            "model": readiness.model,
            "provider_configured": readiness.provider_configured,
            "endpoint_reachable": False,
            "model_available": None,
            "live_playthrough_allowed": False,
            "gate_status": readiness.status,
            "gate_label": "gate blocked",
            "gate_tone": "warn",
            "status_text": f"本地运行时不可连接。{provider_summary} endpoint 未连通。",
            "detail_text": detail_text,
            "gate_text": gate_text,
            "guidance_text": guidance_text,
        }
    if readiness.status == "model_unavailable":
        guidance_text = "请先拉起目标 Ollama 模型，再触发完整 demo arc。"
        gate_text = "supervised preview 当前未开放。当前模型不可用。"
        if readiness.provider_kind == "llamacpp":
            gate_text = "supervised preview 当前未开放。当前 llama.cpp serving/model 信息未满足 probe。"
            guidance_text = "请先确认 llama.cpp 当前服务已加载目标模型；即使模型可见，supervised preview 仍默认保留给 Ollama。"
        return {
            "service_ready": True,
            "enabled": True,
            "provider_kind": readiness.provider_kind,
            "provider_name": readiness.provider_name,
            "model": readiness.model,
            "provider_configured": readiness.provider_configured,
            "endpoint_reachable": True,
            "model_available": False,
            "live_playthrough_allowed": False,
            "gate_status": readiness.status,
            "gate_label": "gate blocked",
            "gate_tone": "warn",
            "status_text": f"本地运行时已连接。模型 {model_summary} 当前不可用。",
            "detail_text": readiness.not_ready_reason,
            "gate_text": gate_text,
            "guidance_text": guidance_text,
        }
    return {
        "service_ready": True,
        "enabled": True,
        "provider_kind": readiness.provider_kind,
        "provider_name": readiness.provider_name,
        "model": readiness.model,
        "provider_configured": readiness.provider_configured,
        "endpoint_reachable": readiness.endpoint_reachable,
        "model_available": readiness.model_available,
        "live_playthrough_allowed": readiness.live_playthrough_allowed,
        "gate_status": readiness.status,
        "gate_label": "supervised preview allowed",
        "gate_tone": "success",
        "status_text": f"本地运行时已就绪。{provider_summary} / {model_summary}。",
        "detail_text": "当前 bridge 已完成 readiness 探测。正式 supervised preview 主线仍是 Ollama。",
        "gate_text": "supervised preview 当前已开放。已满足 real-Ollama readiness。",
        "guidance_text": "如果要现场演示，现在可以直接从 React shell 触发 supervised review playthrough preview；AI 输出仍需人工审核。",
    }


def _build_experimental_ai_demo_react_shell_state(
    *,
    service: SessionService,
    local_llm_service: LocalLLMService | None,
    session_id: str,
    selected_investigator_id: str | None = None,
    one_shot_max_turns: int = EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    one_shot_run_result: ExperimentalOneShotRunResult | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
    demo_boot: bool = False,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    runtime_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    snapshot = session.model_dump(mode="json")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    investigator_candidates = _demo_investigator_candidates(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    resolved_investigator_id = _normalize_form_text(selected_investigator_id) or ""
    if not resolved_investigator_id and investigator_candidates:
        resolved_investigator_id = (
            _normalize_form_text(investigator_candidates[0].get("actor_id")) or ""
        )
    investigator_label = _experimental_ai_demo_selected_investigator_label(
        investigator_candidates=investigator_candidates,
        selected_investigator_id=resolved_investigator_id,
    )
    effective_last_run_recall = last_run_recall
    if effective_last_run_recall is None and session_loop_checkpoint is not None:
        effective_last_run_recall = _build_experimental_autonomous_session_loop_recall(
            session_loop_checkpoint
        )
    token_surface = _build_experimental_ai_demo_autopilot_token_surface(
        run_result=one_shot_run_result if one_shot_run_result and one_shot_run_result.turn_records else None
    )
    current_observer_copy = _build_experimental_observer_current_state_copy(
        run_result=one_shot_run_result if one_shot_run_result and one_shot_run_result.turn_records else None
    )
    observer_turn_snapshots = (
        _build_experimental_one_shot_autoplay_turn_observer_snapshots(
            run_result=one_shot_run_result
        )
        if one_shot_run_result is not None and one_shot_run_result.turn_records
        else []
    )
    latest_observer_snapshot = None
    if observer_turn_snapshots:
        latest_observer_snapshot = dict(observer_turn_snapshots[-1])
        latest_observer_snapshot["title"] = "最近一轮内部快照"
    summary_lines = (
        _build_experimental_one_shot_run_summary_lines(run_result=one_shot_run_result)
        if one_shot_run_result is not None and one_shot_run_result.turn_records
        else []
    )
    scenario_preset_ending = None
    if (
        one_shot_run_result is not None
        and one_shot_run_result.scenario_preset_ending is not None
    ):
        judgment_label = EXPERIMENTAL_PRESET_ENDING_JUDGMENT_LABELS.get(
            one_shot_run_result.scenario_preset_ending.judgment,
            one_shot_run_result.scenario_preset_ending.judgment,
        )
        scenario_preset_ending = {
            "preset_label": _experimental_scenario_preset_label(
                one_shot_run_result.scenario_preset_ending.preset_id
            ),
            "preset_id": one_shot_run_result.scenario_preset_ending.preset_id,
            "judgment_label": judgment_label,
            "reason": one_shot_run_result.scenario_preset_ending.reason,
            "recap": one_shot_run_result.scenario_preset_ending.recap,
        }
    session_loop_surface_payload = None
    if session_loop_checkpoint is not None:
        session_loop_surface = _build_experimental_autonomous_session_loop_surface(
            session_loop_checkpoint
        )
        session_loop_surface_payload = {
            "phase": session_loop_surface.phase,
            "badge_label": session_loop_surface.badge_label,
            "badge_tone": session_loop_surface.badge_tone,
            "loop_status_text": session_loop_surface.loop_status_text,
            "detail_text": session_loop_surface.detail_text,
            "batch_status_text": session_loop_surface.batch_status_text,
            "batch_stop_reason_text": session_loop_surface.batch_stop_reason_text,
            "batch_runtime_text": session_loop_surface.batch_runtime_text,
            "continuation_count_text": f"已完成批次：第 {session_loop_checkpoint.continuation_count} 段。",
            "turn_boundary_text": (
                f"下一段起点：第 {session_loop_checkpoint.current_turn_index + 1} 轮。"
                if _experimental_autonomous_session_loop_can_continue(
                    session_loop_checkpoint
                )
                else f"当前收尾轮次：第 {session_loop_checkpoint.current_turn_index} 轮。"
            ),
            "can_continue": _experimental_autonomous_session_loop_can_continue(
                session_loop_checkpoint
            ),
        }
    legacy_web_shell_url = _append_query_params(
        f"/app/sessions/{session_id}/experimental-ai-demo",
        (
            {"demo_boot": "1"}
            if demo_boot
            else {}
        ),
    )
    legacy_web_shell_url = _append_query_params(
        legacy_web_shell_url,
        _experimental_autopilot_last_run_recall_query_params(effective_last_run_recall),
    )
    selected_scenario_id = ""
    scenario_payload = snapshot.get("scenario")
    if isinstance(scenario_payload, dict):
        selected_scenario_id = (
            _normalize_form_text(scenario_payload.get("scenario_id"))
            or _normalize_form_text(scenario_payload.get("template_id"))
            or ""
        )
    return {
        "shell": {
            "mode": "electron-react-renderer-shell-mvp",
            "heading": "Electron React Renderer Shell",
            "summary": (
                "React 只接管当前高频 control / observer shell；"
                "完整 server-rendered web shell 继续保留为 fallback，不是 full frontend rewrite。"
            ),
            "boundary_text": (
                "当前 renderer shell 只服务 keeper/internal/experimental 路径；"
                "不会把 observer internals 扩成 public explainability UI，也不会写入 authoritative state。"
            ),
        },
        "session": {
            "session_id": session_id,
            "title": _experimental_ai_demo_session_title(snapshot),
            "playtest_group": _normalize_form_text(snapshot.get("playtest_group")) or "",
            "selected_investigator_id": resolved_investigator_id,
            "selected_investigator_label": investigator_label,
            "scenario_id": selected_scenario_id,
            "scenario_title": _experimental_ai_demo_session_title(snapshot),
        },
        "investigator_options": [
            {
                "actor_id": _normalize_form_text(item.get("actor_id")) or "",
                "display_name": _normalize_form_text(item.get("display_name"))
                or _normalize_form_text(item.get("actor_id"))
                or "调查员",
            }
            for item in investigator_candidates
        ],
        "runtime": dict(runtime_state)
        if runtime_state is not None
        else _build_experimental_ai_demo_react_shell_llm_state(local_llm_service),
        "token_surface": {
            "phase": token_surface.phase,
            "badge_label": token_surface.badge_label,
            "badge_tone": token_surface.badge_tone,
            "status_text": token_surface.status_text,
            "detail_text": token_surface.detail_text,
            "stop_reason_text": token_surface.stop_reason_text,
            "runtime_text": token_surface.runtime_text,
            "cancel_like_text": token_surface.cancel_like_text,
        },
        "observer_subheader": {
            "strips": [
                strip_payload
                for strip_payload in (
                    _experimental_observer_subheader_strip_payload(
                        _build_experimental_observer_last_run_recall_strip(
                            effective_last_run_recall
                        )
                    ),
                    _experimental_observer_subheader_strip_payload(
                        _build_experimental_observer_session_loop_checkpoint_recap_strip(
                            session_loop_checkpoint
                        )
                    ),
                )
                if strip_payload is not None
            ]
        },
        "observer_summary": {
        "mode_text": "bounded one-shot supervised draft run",
            "status_text": current_observer_copy.status_text,
            "stop_reason_text": current_observer_copy.stop_reason_text,
            "turn_count_text": (
                f"已跑轮次：{len(one_shot_run_result.turn_records)} / 最大 {one_shot_run_result.max_turns}"
                if one_shot_run_result is not None and one_shot_run_result.turn_records
                else "停止边界：success / failure / aborted / max_turns。"
            ),
            "latest_snapshot": latest_observer_snapshot,
            "turn_snapshots": observer_turn_snapshots,
            "summary_lines": summary_lines,
            "scenario_preset_ending": scenario_preset_ending,
            "has_run_result": bool(
                one_shot_run_result is not None and one_shot_run_result.turn_records
            ),
        },
        "session_loop": session_loop_surface_payload,
        "actions": {
            "bootstrap_url": _experimental_ai_demo_react_shell_bootstrap_href(),
            "state_url": _experimental_ai_demo_react_shell_state_href(session_id),
            "one_shot_url": _experimental_ai_demo_react_shell_action_href(
                session_id,
                action="one-shot",
            ),
            "live_playthrough_url": _experimental_ai_demo_react_shell_action_href(
                session_id,
                action="live-playthrough",
            ),
            "continue_url": _experimental_ai_demo_react_shell_action_href(
                session_id,
                action="continue",
            ),
            "legacy_web_shell_url": legacy_web_shell_url,
            "session_overview_url": f"/app/sessions/{session_id}",
            "fresh_launcher_url": _experimental_ai_demo_react_shell_launcher_href(
                demo_boot=True,
                fresh=True,
                live_beta=True,
            ),
            "react_session_url": _experimental_ai_demo_react_shell_session_href(
                session_id,
                demo_boot=demo_boot,
            ),
        },
        "control_defaults": {
            "max_turns": one_shot_max_turns,
            "can_continue": bool(
                session_loop_checkpoint
                and _experimental_autonomous_session_loop_can_continue(
                    session_loop_checkpoint
                )
            ),
        },
        "notice": _normalize_form_text(notice) or "",
        "detail": _experimental_ai_demo_react_shell_detail_text(detail),
    }


def _render_experimental_ai_demo_react_shell_page(
    *,
    session_id: str | None = None,
    demo_boot: bool = False,
    fresh: bool = False,
    live_beta: bool = False,
    scenario_template: str | None = None,
) -> HTMLResponse:
    normalized_scenario_template = _normalize_demo_boot_scenario_template_override(
        scenario_template
    )
    bootstrap_payload = {
        "session_id": session_id,
        "demo_boot": demo_boot,
        "fresh": fresh,
        "live_beta": live_beta,
        "scenario_template": normalized_scenario_template,
        "bootstrap_url": _experimental_ai_demo_react_shell_bootstrap_href(),
        "state_url": (
            _experimental_ai_demo_react_shell_state_href(session_id)
            if session_id
            else ""
        ),
        "asset_urls": {
            asset_name: _experimental_ai_demo_react_shell_asset_href(asset_name)
            for asset_name in EXPERIMENTAL_REACT_SHELL_ASSET_FILENAMES
        },
    }
    bootstrap_json = json.dumps(bootstrap_payload, ensure_ascii=False).replace(
        "</",
        "<\\/",
    )
    body = f"""
    <!doctype html>
    <html lang="zh-CN">
      <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <title>CoC Runner Electron React Shell</title>
        <link rel="stylesheet" href="{escape(_experimental_ai_demo_react_shell_asset_href('styles.css'))}" />
      </head>
      <body class="experimental-react-shell-body">
        <div id="experimental-react-shell-root"></div>
        <script id="experimental-react-shell-bootstrap" type="application/json">{bootstrap_json}</script>
        <script src="{escape(_experimental_ai_demo_react_shell_asset_href('react.js'))}"></script>
        <script src="{escape(_experimental_ai_demo_react_shell_asset_href('react-dom.js'))}"></script>
        <script src="{escape(_experimental_ai_demo_react_shell_asset_href('app.js'))}"></script>
      </body>
    </html>
    """
    return HTMLResponse(content=body, status_code=status.HTTP_200_OK)


def _render_setup_page(
    *,
    form_values: dict[str, Any] | None = None,
    imported_character_options: list[dict[str, Any]] | None = None,
    demo_boot: bool = False,
    live_beta: bool = False,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    detail: dict[str, Any] | str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    values = dict(form_values or _default_playtest_setup_form_values())
    imported_character_options = imported_character_options or []
    start_request_id = _normalize_form_text(
        str(values.get("start_request_id") or "")
    ) or uuid4().hex
    values["start_request_id"] = start_request_id
    selected_template = str(values.get("scenario_template") or "whispering_guesthouse")
    selected_template_meta = _get_playtest_scenario_template(
        selected_template
    ) or _playtest_scenario_templates()[0]
    group_name = _normalize_form_text(str(values.get("playtest_group") or ""))
    actions: list[tuple[str, str, str]] = [
        ("返回 Sessions", "/app/sessions", "ghost"),
        ("创建原创调查员", "/app/investigators/new", ""),
        ("准备资料", "/app/knowledge", "secondary"),
        ("旧版 Create", "/playtest/sessions/create", "ghost"),
    ]
    if group_name:
        actions.insert(1, ("返回当前分组", f"/app/groups/{quote(group_name)}", "ghost"))
    if demo_boot:
        actions.insert(0, ("普通 Setup", "/app/setup", "ghost"))
    template_cards = "".join(
        f"""
        <label class="radio-card">
          <input
            type="radio"
            name="scenario_template"
            value="{escape(str(template['template_id']))}"
            {"checked" if template['template_id'] == selected_template else ""}
          />
          <div>
            <strong>{escape(str(template['title']))}</strong>
            <p>{escape(str(template['summary']))}</p>
            <p class="meta-line">
              {escape(str(template['experience_hint']))}
              · {escape(str(template['recommended_party']))}
            </p>
          </div>
        </label>
        """
        for template in _playtest_scenario_templates()
    )
    investigator_names = list(values.get("investigator_names") or ["", "", "", ""])
    investigator_luck = list(
        values.get("investigator_luck") or ["50", "50", "50", "50"]
    )
    investigator_profiles = list(
        values.get("investigator_profiles")
        or _default_playtest_investigator_profile_ids()
    )
    investigator_source_ids = list(
        values.get("investigator_source_ids") or ["", "", "", ""]
    )
    investigator_inputs = "".join(
        f"""
        <article class="list-card investigator-setup-card">
          <div class="list-head">
            <h3>调查员 {index}</h3>
            <span class="tag">席位 {index}</span>
          </div>
          <label>
            姓名（使用导入卡时可留空）
            <input
              type="text"
              name="investigator_{index}_name"
              value="{escape(str(investigator_names[index - 1] or ''))}"
            />
          </label>
          <label>
            快速人物定位
            <select name="investigator_{index}_profile">
              {
                  ''.join(
                      f'<option value="{escape(str(profile["profile_id"]), quote=True)}" '
                      f'{"selected" if profile["profile_id"] == investigator_profiles[index - 1] else ""}>'
                      f'{escape(str(profile["label"]))} · {escape(str(profile["summary"]))}</option>'
                      for profile in _playtest_investigator_profiles()
                  )
              }
            </select>
          </label>
          <label>
            已提取人物卡（可选，优先于快速人物定位）
            <select name="investigator_{index}_source_id">
              <option value="">不使用导入卡</option>
              {
                  ''.join(
                      f'<option value="{escape(str(option["source_id"]), quote=True)}" '
                      f'{"selected" if option["source_id"] == investigator_source_ids[index - 1] else ""}>'
                      f'{escape(str(option["investigator_name"]))} · '
                      f'{escape(str(option["occupation"]))} · '
                      f'{escape(str(option["skill_count"]))} 项技能'
                      f'{" · 待人工复核" if option["manual_review_required"] else ""}'
                      f'</option>'
                      for option in imported_character_options
                  )
              }
            </select>
          </label>
          <label>
            初始幸运（快速人物卡）
            <input
              type="number"
              name="investigator_{index}_luck"
              min="0"
              max="99"
              value="{escape(str(investigator_luck[index - 1] or '50'))}"
            />
          </label>
        </article>
        """
        for index in range(1, 5)
    )
    page_title = "在 App Shell 内创建新局"
    page_summary = (
        "create / setup 已收进 Web GUI 壳，仍复用现有 playtest 模板和 start_session 语义，不新开后端产品线。"
    )
    section_title = "最小 setup"
    section_summary = "保持现有模板建局语义，只把入口、层级和回链收进统一 app shell。"
    helper_text = "至少填写 1 名调查员。创建成功后直接进入新的 session overview，而不是跳回旧 launcher。"
    submit_label = "创建并进入 App Shell"
    hidden_fields_html = (
        '<input type="hidden" name="start_request_id" '
        f'value="{escape(start_request_id)}" />'
    )
    demo_boot_intro_html = ""
    if demo_boot:
        page_title = "创建 Demo Session 并进入 Bounded Supervised Draft Demo"
        page_summary = (
            "launcher / exe demo boot 只补一条 internal 引导链：复用现有模板建局与 bounded supervised draft run，"
            "让 keeper 不必先翻 Session 列表再找 experimental observer。"
        )
        section_title = "Demo-ready setup"
        section_summary = (
            "只为 internal observer demo 预填 very small sample session：创建后直接进入 bounded supervised observer，"
            "不扩成最终产品级 launcher 或完整自动 runtime。"
        )
        helper_text = (
            "这条入口只服务 keeper/internal demo boot。提交后会先创建 sample session，"
            "再直接复用现有 bounded supervised draft 主链展示 observer run；不会自动改写该 session 的 authoritative 历史。"
        )
        submit_label = "创建 Demo Session 并运行 Bounded Supervised Draft Run"
        if live_beta:
            page_title = "创建 Demo Session 并运行 Supervised Review Playthrough Preview"
            page_summary = (
                "internal beta 入口继续复用现有 setup / experimental-ai-demo / session loop 主链，"
                "但只显式触发 bounded batch，直到 demo arc 收尾或到达 batch cap。"
            )
            section_title = "Supervised Preview setup"
            section_summary = (
                "默认创建一个 fresh demo session，并直接进入 supervised review playthrough preview；"
                "它仍然只是 internal/local preview，不是 background runtime，也不是完整游戏运行平台。"
            )
            helper_text = (
                "提交后会先创建 sample session，再显式触发现有 bounded batch / observer / session-loop checkpoint 主链，"
                "直到形成 terminal demo arc 或停在 beta batch cap；不会写入 authoritative state。"
            )
            submit_label = "创建 Demo Session 并运行 Supervised Review Playthrough Preview"
            hidden_fields_html += """
                <input type="hidden" name="demo_boot" value="1" />
                <input type="hidden" name="live_beta" value="1" />
                <input type="hidden" name="launch_target" value="experimental_ai_demo" />
                <input type="hidden" name="autorun_live_playthrough" value="1" />
            """
        else:
            hidden_fields_html += """
                <input type="hidden" name="demo_boot" value="1" />
                <input type="hidden" name="launch_target" value="experimental_ai_demo" />
                <input type="hidden" name="autorun_one_shot" value="1" />
            """
        hidden_fields_html += _render_experimental_autopilot_last_run_recall_hidden_inputs(
            last_run_recall
        )
        demo_boot_intro_html = """
        <section class="notice-panel">
          <h2>Launcher Demo Boot</h2>
          <p>当前是 keeper/internal 的 demo boot 引导页。默认使用 sample template 与 sample investigator；点击一次即可创建 demo session 并直接看到 bounded supervised observer 的过程与结果。</p>
        </section>
        """
        if live_beta:
            demo_boot_intro_html = """
        <section class="notice-panel">
          <h2>Supervised Review Playthrough Preview</h2>
          <p>当前是 keeper/internal 的 supervised preview 引导页。默认会创建一个 fresh demo session，并显式触发多段 bounded batch，直到跑出完整 demo arc 或停在 batch cap；observer / token / recall / session-loop recap 会继续复用现有主链，AI 输出仍不会写入 authoritative state。</p>
        </section>
        """
    body = (
        _page_head(
            eyebrow="Setup / Create",
            title=page_title,
            summary=page_summary,
            actions=actions,
        )
        + demo_boot_intro_html
        + _detail_block(detail)
        + f"""
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>{escape(section_title)}</h2>
              <p>{escape(section_summary)}</p>
            </div>
          </div>
          <form method="post" action="/app/setup" class="form-stack">
            {hidden_fields_html}
            <div class="field-grid">
              <label>
                Keeper 名称
                <input
                  type="text"
                  name="keeper_name"
                  value="{escape(str(values.get('keeper_name') or ''))}"
                  required
                />
              </label>
              <label>
                分组（可选）
                <input
                  type="text"
                  name="playtest_group"
                  value="{escape(str(values.get('playtest_group') or ''))}"
                  placeholder="例如：旅店线压力测试"
                />
              </label>
            </div>
            <fieldset>
              <legend>Scenario Template</legend>
              <div class="radio-grid">{template_cards}</div>
            </fieldset>
            <article class="list-card">
              <div class="list-head">
                <h3>当前选择</h3>
                <span class="tag">{escape(str(selected_template_meta['template_id']))}</span>
              </div>
              <p><strong>{escape(str(selected_template_meta['title']))}</strong></p>
              <p>{escape(str(selected_template_meta['summary']))}</p>
              <p class="meta-line">
                {escape(str(selected_template_meta['experience_hint']))}
                · {escape(str(selected_template_meta['recommended_party']))}
              </p>
            </article>
            <fieldset>
              <legend>调查员编成（1-4 人）</legend>
              <p class="helper">
                快速人物定位按 {escape(PLAYTEST_CHARACTER_RULE_REFERENCE)} 的属性、职业与技能步骤制作；
                它们是原创开局预设，不是完整点数计算器。可直接使用 Web 人物创建器逐项填写并复核，
                也可填写 {escape(PLAYTEST_CHARACTER_TEMPLATE_REFERENCE)} 后在案件资料页扫描提取。
              </p>
              <p class="helper">
                当前有 {escape(str(len(imported_character_options)))} 张已提取调查员卡可选；
                导入卡会覆盖姓名、职业、属性、技能与 Luck，并保留人工复核标记。
              </p>
              <div class="toolbar">
                <a class="button-link secondary" href="/app/investigators/new">创建并复核原创人物卡</a>
                <a class="button-link ghost" href="/app/knowledge">查看已有人物卡资料</a>
              </div>
              <div class="card-grid investigator-setup-grid">
                {investigator_inputs}
              </div>
            </fieldset>
            <p class="helper">{escape(helper_text)}</p>
            <button class="button-button" type="submit">{escape(submit_label)}</button>
          </form>
        </section>
        """
    )
    return render_web_app_shell(
        title="App Setup",
        sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body,
        status_code=status_code,
    )


_MANUAL_INVESTIGATOR_ATTRIBUTE_LABELS: tuple[tuple[str, str], ...] = (
    ("strength", "力量 STR"),
    ("constitution", "体质 CON"),
    ("size", "体型 SIZ"),
    ("dexterity", "敏捷 DEX"),
    ("appearance", "外貌 APP"),
    ("intelligence", "智力 INT"),
    ("power", "意志 POW"),
    ("education", "教育 EDU"),
)
_MANUAL_INVESTIGATOR_TEXT_FIELDS: tuple[str, ...] = (
    "creation_request_id",
    "preset_id",
    "investigator_name",
    "player_name",
    "occupation",
    "era",
    "age",
    "sex",
    "residence",
    "hometown",
    "starting_luck",
    "occupation_point_formula",
    "occupation_bonus_attribute",
    "occupation_credit_rating_minimum",
    "occupation_credit_rating_maximum",
    "skills_text",
    "inventory_text",
    "personal_description",
    "ideology_and_beliefs",
    "significant_people",
    "meaningful_locations",
    "treasured_possessions",
    "traits",
    "player_private_notes",
    "keeper_secret",
    "keeper_skill_rule_override_confirmed",
    "keeper_skill_rule_override_reason",
    "keeper_review_confirmed",
)
_MANUAL_INVESTIGATOR_PRESET_INVENTORY: dict[str, list[str]] = {
    "field_investigator": ["笔记本", "手电筒", "便携相机"],
    "archive_researcher": ["档案手套", "放大镜", "笔记本"],
    "field_medic": ["急救包", "听诊器", "绷带"],
    "mechanic_driver": ["便携工具包", "手电筒", "折叠绳"],
}
_MANUAL_INVESTIGATOR_PRESET_POINT_FORMULAS: dict[
    str,
    tuple[OccupationPointFormula, OccupationBonusAttribute | None],
] = {
    "field_investigator": (
        OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
        OccupationBonusAttribute.DEXTERITY,
    ),
    "archive_researcher": (OccupationPointFormula.EDUCATION_X4, None),
    "field_medic": (OccupationPointFormula.EDUCATION_X4, None),
    "mechanic_driver": (
        OccupationPointFormula.EDUCATION_X2_PLUS_ATTRIBUTE_X2,
        OccupationBonusAttribute.DEXTERITY,
    ),
}


def _manual_investigator_preset_skill_allocations(
    *,
    preset_id: str,
    profile: Mapping[str, Any],
) -> list[InvestigatorSkillAllocation]:
    formula, bonus_attribute = _MANUAL_INVESTIGATOR_PRESET_POINT_FORMULAS[preset_id]
    attributes = CharacterAttributes(**profile["attributes"])
    occupation_remaining = calculate_occupation_skill_point_budget(
        attributes,
        formula=formula,
        bonus_attribute=bonus_attribute,
    )
    credit_range = profile["credit_rating_range"]
    reserved_credit_points = int(credit_range["minimum"])
    credit_rating = int(profile["skills"].get("信用评级", -1))
    if credit_rating < reserved_credit_points:
        raise ValueError("预设信用评级必须达到职业范围下限。")
    occupation_remaining -= reserved_credit_points
    if occupation_remaining < 0:
        raise ValueError("预设职业技能点预算不足以达到信用评级下限。")
    allocations: list[InvestigatorSkillAllocation] = []
    for skill_name, final_score in profile["skills"].items():
        expectation = resolve_expected_skill_base_value(
            skill_name,
            attributes=attributes,
        )
        if expectation is None:
            raise ValueError(f"预设技能“{skill_name}”缺少可验证的基础值规则。")
        base_value = expectation.expected_base_value
        improvement = max(0, int(final_score) - base_value)
        required_credit_points = (
            reserved_credit_points if skill_name == "信用评级" else 0
        )
        additional_improvement = improvement - required_credit_points
        if additional_improvement < 0:
            raise ValueError("预设信用评级分配低于已保留的职业点。")
        occupation_points = required_credit_points + min(
            additional_improvement,
            occupation_remaining,
        )
        personal_interest_points = improvement - occupation_points
        occupation_remaining -= occupation_points - required_credit_points
        allocations.append(
            InvestigatorSkillAllocation(
                skill_name=skill_name,
                base_value=base_value,
                occupation_points=occupation_points,
                personal_interest_points=personal_interest_points,
            )
        )
    return allocations


def _manual_investigator_error(
    *,
    code: str,
    message: str,
    field_name: str | None = None,
) -> dict[str, Any]:
    return build_structured_error_detail(
        code=code,
        message=message,
        scope="manual_investigator_creation",
        field_name=field_name,
    )


def _default_manual_investigator_form_values(
    *,
    preset_id: str = "field_investigator",
) -> dict[str, str]:
    profile = _get_playtest_investigator_profile(preset_id)
    if profile is None:
        preset_id = "field_investigator"
        profile = _get_playtest_investigator_profile(preset_id)
    assert profile is not None
    occupation_formula, occupation_bonus_attribute = (
        _MANUAL_INVESTIGATOR_PRESET_POINT_FORMULAS[preset_id]
    )
    skill_allocations = _manual_investigator_preset_skill_allocations(
        preset_id=preset_id,
        profile=profile,
    )
    credit_rating_range = profile["credit_rating_range"]
    values = {
        "creation_request_id": uuid4().hex,
        "preset_id": preset_id,
        "investigator_name": "",
        "player_name": "",
        "occupation": str(profile["occupation"]),
        "era": "1920s",
        "age": str(profile["age"]),
        "sex": "",
        "residence": "",
        "hometown": "",
        "starting_luck": "50",
        "occupation_point_formula": occupation_formula.value,
        "occupation_bonus_attribute": (
            occupation_bonus_attribute.value
            if occupation_bonus_attribute is not None
            else ""
        ),
        "occupation_credit_rating_minimum": str(
            credit_rating_range["minimum"]
        ),
        "occupation_credit_rating_maximum": str(
            credit_rating_range["maximum"]
        ),
        "skills_text": format_manual_skill_allocation_lines(skill_allocations),
        "inventory_text": "\n".join(
            _MANUAL_INVESTIGATOR_PRESET_INVENTORY.get(preset_id, [])
        ),
        "personal_description": "",
        "ideology_and_beliefs": "",
        "significant_people": "",
        "meaningful_locations": "",
        "treasured_possessions": "",
        "traits": "",
        "player_private_notes": "",
        "keeper_secret": "",
        "keeper_skill_rule_override_confirmed": "",
        "keeper_skill_rule_override_reason": "",
        "keeper_review_confirmed": "",
    }
    for attribute_name, _ in _MANUAL_INVESTIGATOR_ATTRIBUTE_LABELS:
        values[f"attribute_{attribute_name}"] = str(
            profile["attributes"][attribute_name]
        )
    return values


def _normalize_manual_investigator_form_values(
    form: Mapping[str, str],
) -> dict[str, str]:
    values = {
        field_name: str(form.get(field_name) or "")
        for field_name in _MANUAL_INVESTIGATOR_TEXT_FIELDS
    }
    for attribute_name, _ in _MANUAL_INVESTIGATOR_ATTRIBUTE_LABELS:
        values[f"attribute_{attribute_name}"] = str(
            form.get(f"attribute_{attribute_name}") or ""
        )
    return values


def _parse_manual_investigator_integer(
    values: Mapping[str, str],
    *,
    field_name: str,
    label: str,
    minimum: int,
    maximum: int,
) -> int:
    raw_value = str(values.get(field_name) or "").strip()
    if not raw_value.isdigit():
        raise ValueError(
            _manual_investigator_error(
                code="manual_character_integer_required",
                message=f"{label} 必须填写整数。",
                field_name=field_name,
            )
        )
    parsed = int(raw_value)
    if not minimum <= parsed <= maximum:
        raise ValueError(
            _manual_investigator_error(
                code="manual_character_integer_out_of_range",
                message=f"{label} 必须在 {minimum} 到 {maximum} 之间。",
                field_name=field_name,
            )
        )
    return parsed


def _build_manual_investigator_draft_from_form(
    values: Mapping[str, str],
) -> ManualInvestigatorDraft:
    attributes = {
        attribute_name: _parse_manual_investigator_integer(
            values,
            field_name=f"attribute_{attribute_name}",
            label=attribute_label,
            minimum=1,
            maximum=99,
        )
        for attribute_name, attribute_label in _MANUAL_INVESTIGATOR_ATTRIBUTE_LABELS
    }
    skill_allocations = parse_manual_skill_allocation_lines(
        str(values.get("skills_text") or "")
    )
    raw_bonus_attribute = str(
        values.get("occupation_bonus_attribute") or ""
    ).strip()
    return ManualInvestigatorDraft(
        creation_request_id=str(values.get("creation_request_id") or ""),
        investigator_name=str(values.get("investigator_name") or ""),
        player_name=str(values.get("player_name") or ""),
        occupation=str(values.get("occupation") or ""),
        era=str(values.get("era") or "1920s"),
        age=_parse_manual_investigator_integer(
            values,
            field_name="age",
            label="年龄",
            minimum=15,
            maximum=99,
        ),
        sex=str(values.get("sex") or ""),
        residence=str(values.get("residence") or ""),
        hometown=str(values.get("hometown") or ""),
        attributes=attributes,
        starting_luck=_parse_manual_investigator_integer(
            values,
            field_name="starting_luck",
            label="幸运",
            minimum=0,
            maximum=99,
        ),
        occupation_point_formula=OccupationPointFormula(
            str(
                values.get("occupation_point_formula")
                or OccupationPointFormula.EDUCATION_X4.value
            )
        ),
        occupation_bonus_attribute=(
            OccupationBonusAttribute(raw_bonus_attribute)
            if raw_bonus_attribute
            else None
        ),
        occupation_credit_rating_minimum=_parse_manual_investigator_integer(
            values,
            field_name="occupation_credit_rating_minimum",
            label="职业信用评级下限",
            minimum=0,
            maximum=99,
        ),
        occupation_credit_rating_maximum=_parse_manual_investigator_integer(
            values,
            field_name="occupation_credit_rating_maximum",
            label="职业信用评级上限",
            minimum=0,
            maximum=99,
        ),
        skill_allocations=skill_allocations,
        keeper_skill_rule_override=(
            str(values.get("keeper_skill_rule_override_confirmed") or "")
            == "confirmed"
        ),
        keeper_skill_rule_override_reason=str(
            values.get("keeper_skill_rule_override_reason") or ""
        ),
        starting_inventory=parse_manual_inventory_lines(
            str(values.get("inventory_text") or "")
        ),
        personal_description=str(values.get("personal_description") or ""),
        ideology_and_beliefs=str(values.get("ideology_and_beliefs") or ""),
        significant_people=str(values.get("significant_people") or ""),
        meaningful_locations=str(values.get("meaningful_locations") or ""),
        treasured_possessions=str(values.get("treasured_possessions") or ""),
        traits=str(values.get("traits") or ""),
        player_private_notes=str(values.get("player_private_notes") or ""),
        keeper_secret=str(values.get("keeper_secret") or ""),
        keeper_review_confirmed=(
            str(values.get("keeper_review_confirmed") or "") == "confirmed"
        ),
    )


def _render_manual_investigator_preview(
    preview: ManualInvestigatorPreview,
) -> str:
    derived_labels = (
        ("hp", "HP"),
        ("mp", "MP"),
        ("san", "SAN"),
        ("luck", "幸运"),
        ("movement_rate", "移动力"),
        ("damage_bonus", "伤害加值"),
    )
    derived_cards = "".join(
        f"""
        <article class="metric">
          <p class="metric-label">{escape(label)}</p>
          <strong>{escape(str(preview.derived_stats[key]))}</strong>
          <span>确定性派生</span>
        </article>
        """
        for key, label in derived_labels
    )
    attribute_items = "".join(
        f"<li>{escape(label)}：{escape(str(getattr(preview.character.attributes, key)))}</li>"
        for key, label in _MANUAL_INVESTIGATOR_ATTRIBUTE_LABELS
    )
    skill_items = "".join(
        (
            f"<li>{escape(item.skill_name)}：{item.base_value} 基础 + "
            f"{item.occupation_points} 职业 + "
            f"{item.personal_interest_points} 兴趣 = "
            f"<strong>{item.final_score}</strong></li>"
        )
        for item in preview.skill_allocations
    )
    budget = preview.skill_point_budget
    budget_status_label = {
        SkillPointBudgetStatus.WITHIN_BUDGET: "预算内",
        SkillPointBudgetStatus.OVER_BUDGET: "超出预算，不能保存",
        SkillPointBudgetStatus.KEEPER_OVERRIDE: "Keeper 已覆盖预算",
    }[budget.status]
    budget_status_class = (
        "tag" if budget.status == SkillPointBudgetStatus.WITHIN_BUDGET else "tag warn"
    )
    base_review = preview.skill_base_value_review
    base_review_status_label = {
        SkillBaseValueReviewStatus.VERIFIED: "基础值已核验",
        SkillBaseValueReviewStatus.REQUIRES_KEEPER_OVERRIDE: (
            "基础值待修正，不能保存"
        ),
        SkillBaseValueReviewStatus.KEEPER_OVERRIDE: "Keeper 已覆盖基础值规则",
    }[base_review.status]
    base_review_status_class = (
        "tag"
        if base_review.status == SkillBaseValueReviewStatus.VERIFIED
        else "tag warn"
    )
    base_value_issue_items = "".join(
        (
            f"<li>{escape(issue.skill_name)}：提交基础值 "
            f"{issue.submitted_base_value}，空白人物卡规则值为 "
            f"{issue.expected_base_value}</li>"
            if issue.issue_kind == SkillBaseValueIssueKind.MISMATCH
            else (
                f"<li>{escape(issue.skill_name)}：非标准或未识别的专业化技能，"
                "需要 Keeper 明确复核。</li>"
            )
        )
        for issue in base_review.issues
    )
    if not base_value_issue_items:
        base_value_issue_items = "<li>所有技能基础值均与空白人物卡规则一致。</li>"
    credit_review = preview.credit_rating_review
    credit_status_label = {
        CreditRatingReviewStatus.VERIFIED: "信用评级已核验",
        CreditRatingReviewStatus.REQUIRES_KEEPER_OVERRIDE: (
            "信用评级待修正，不能保存"
        ),
        CreditRatingReviewStatus.KEEPER_OVERRIDE: "Keeper 已覆盖信用评级规则",
    }[credit_review.status]
    credit_status_class = (
        "tag"
        if credit_review.status == CreditRatingReviewStatus.VERIFIED
        else "tag warn"
    )
    credit_issue_items = "".join(
        f"<li>{escape(issue.message_zh)}</li>" for issue in credit_review.issues
    )
    if not credit_issue_items:
        credit_issue_items = "<li>最终信用评级与职业范围及点数投入顺序一致。</li>"
    financial = preview.financial_profile
    financial_profile_html = (
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>财务与生活水平</h3>
            <span class="tag">{escape(financial.era_label)}</span>
          </div>
          <ul class="meta-list">
            <li>生活水平：{escape(financial.living_standard_label)}</li>
            <li>当前现金：{escape(financial.cash_label)}</li>
            <li>其他资产：{escape(financial.other_assets_label)}</li>
            <li>消费水平：{escape(financial.spending_level_label)}</li>
          </ul>
          <p class="helper">消费水平以内且符合生活水平的日常开销通常无需逐笔扣款；更高支出仍由 Keeper 裁定。</p>
        </article>
        """
        if financial is not None
        else """
        <article class="list-card">
          <h3>财务与生活水平</h3>
          <p>缺少唯一、有效的信用评级，暂时无法生成人物卡财务数据。</p>
        </article>
        """
    )
    occupation_formula_detail = budget.occupation_formula_label
    if budget.occupation_bonus_attribute_label:
        occupation_formula_detail += f"（{budget.occupation_bonus_attribute_label}）"
    background_html = (
        escape(preview.public_background).replace("\n", "<br />")
        if preview.public_background
        else "尚未填写公开背景；保存前可以继续补充。"
    )
    return f"""
      <section class="surface" id="manual-investigator-preview">
        <div class="surface-header">
          <div>
            <h2>人物卡预览</h2>
            <p>这一步尚未写入数据库。请先核对派生状态、技能、装备和可见性，再由 Keeper 确认保存。</p>
          </div>
          <span class="tag warn">待 Keeper 确认</span>
        </div>
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(preview.character.name)}</h3>
            <span class="tag">{escape(preview.character.occupation)}</span>
          </div>
          <p>年龄 {escape(str(preview.character.age))} · {escape(str(preview.character.language_preference.value))}</p>
          <ul class="meta-list">{attribute_items}</ul>
        </article>
        <div class="metric-grid">{derived_cards}</div>
        <article class="list-card">
          <div class="list-head">
            <h3>技能点预算审查</h3>
            <span class="{budget_status_class}">{escape(budget_status_label)}</span>
          </div>
          <p>{escape(occupation_formula_detail)}</p>
          <ul class="meta-list">
            <li>职业点：{budget.occupation_spent} / {budget.occupation_budget}；剩余 {budget.occupation_remaining}</li>
            <li>兴趣点（INT × 2）：{budget.personal_interest_spent} / {budget.personal_interest_budget}；剩余 {budget.personal_interest_remaining}</li>
            <li>Keeper 技能规则覆盖：{'已启用' if budget.keeper_override_used else '未启用'}</li>
          </ul>
        </article>
        <article class="list-card">
          <div class="list-head">
            <h3>技能基础值审查</h3>
            <span class="{base_review_status_class}">{escape(base_review_status_label)}</span>
          </div>
          <ul class="meta-list">
            <li>已核验：{base_review.verified_skill_count} / {base_review.checked_skill_count}</li>
            <li>数值不一致：{base_review.mismatch_count}；未识别：{base_review.unrecognized_count}</li>
            {base_value_issue_items}
          </ul>
        </article>
        <div class="content-grid">
          <article class="list-card">
            <div class="list-head">
              <h3>信用评级审查</h3>
              <span class="{credit_status_class}">{escape(credit_status_label)}</span>
            </div>
            <ul class="meta-list">
              <li>职业范围：{credit_review.occupation_minimum}–{credit_review.occupation_maximum}</li>
              <li>最终信用评级：{escape(str(credit_review.credit_rating if credit_review.credit_rating is not None else '未填写'))}</li>
              <li>信用评级职业点：{escape(str(credit_review.occupation_points if credit_review.occupation_points is not None else '—'))}；兴趣点：{escape(str(credit_review.personal_interest_points if credit_review.personal_interest_points is not None else '—'))}</li>
              {credit_issue_items}
            </ul>
          </article>
          {financial_profile_html}
        </div>
        <div class="content-grid">
          <article class="list-card">
            <h3>技能（{escape(str(preview.skill_count))}）</h3>
            <ul class="meta-list">{skill_items}</ul>
          </article>
          <article class="list-card">
            <h3>背景与私密字段</h3>
            <p>{background_html}</p>
            <ul class="meta-list">
              <li>开局装备：{escape(str(preview.inventory_count))} 项</li>
              <li>调查员私有备注：{'已填写' if preview.player_private_notes_present else '未填写'}</li>
              <li>Keeper-only 秘密：{'已填写' if preview.keeper_secret_present else '未填写'}</li>
            </ul>
          </article>
        </div>
      </section>
    """


def _render_manual_investigator_creation_page(
    *,
    form_values: Mapping[str, str] | None = None,
    preview: ManualInvestigatorPreview | None = None,
    detail: dict[str, Any] | str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    values = dict(form_values or _default_manual_investigator_form_values())
    preset_links = "".join(
        f'<a class="button-link {"secondary" if profile["profile_id"] == values.get("preset_id") else "ghost"}" '
        f'href="/app/investigators/new?preset={escape(str(profile["profile_id"]), quote=True)}">'
        f'{escape(str(profile["label"]))}</a>'
        for profile in _playtest_investigator_profiles()
    )
    attribute_inputs = "".join(
        f"""
        <label>
          {escape(attribute_label)}
          <input type="number" name="attribute_{escape(attribute_name)}" min="1" max="99"
            value="{escape(str(values.get(f'attribute_{attribute_name}') or ''), quote=True)}" required />
        </label>
        """
        for attribute_name, attribute_label in _MANUAL_INVESTIGATOR_ATTRIBUTE_LABELS
    )
    checked = (
        "checked"
        if values.get("keeper_review_confirmed") == "confirmed"
        else ""
    )
    skill_rule_override_checked = (
        "checked"
        if values.get("keeper_skill_rule_override_confirmed") == "confirmed"
        else ""
    )
    occupation_formula_options = "".join(
        (
            f'<option value="{escape(formula.value, quote=True)}" '
            f'{"selected" if values.get("occupation_point_formula") == formula.value else ""}>'
            f'{escape(label)}</option>'
        )
        for formula, label in OCCUPATION_POINT_FORMULA_LABELS.items()
    )
    occupation_attribute_options = '<option value="">不使用 / EDU × 4</option>' + "".join(
        (
            f'<option value="{escape(attribute.value, quote=True)}" '
            f'{"selected" if values.get("occupation_bonus_attribute") == attribute.value else ""}>'
            f'{escape(label)}</option>'
        )
        for attribute, label in OCCUPATION_BONUS_ATTRIBUTE_LABELS.items()
    )
    financial_era_options = "".join(
        (
            f'<option value="{escape(era.value, quote=True)}" '
            f'{"selected" if values.get("era") == era.value else ""}>'
            f'{escape(label)}</option>'
        )
        for era, label in INVESTIGATOR_FINANCIAL_ERA_LABELS.items()
    )
    body = (
        _page_head(
            eyebrow="Investigator Creation / 人物创建",
            title="创建原创调查员",
            summary=(
                "按核心规则书第三章和仓库空白人物卡的字段顺序填写；"
                "系统确定性计算派生值、技能点预算与财务数据，最终职业资格由 Keeper 复核。"
            ),
            actions=[
                ("返回新局设置", "/app/setup", "ghost"),
                ("查看人物卡资料", "/app/knowledge", "secondary"),
            ],
        )
        + _detail_block(detail)
        + ("" if preview is None else _render_manual_investigator_preview(preview))
        + f"""
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>选择一个可编辑起点</h2>
              <p>四个起点只预填原创属性、技能与装备；切换会开始一张新人物卡，不会覆盖已保存资料。</p>
            </div>
          </div>
          <div class="toolbar">{preset_links}</div>
        </section>
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>人物卡字段</h2>
              <p>先预览，再确认保存。保存后会成为可在 1–4 人 setup 中选择的人物卡来源。</p>
            </div>
          </div>
          <form method="post" action="/app/investigators/new" class="form-stack">
            <input type="hidden" name="creation_request_id" value="{escape(str(values.get('creation_request_id') or ''), quote=True)}" />
            <input type="hidden" name="preset_id" value="{escape(str(values.get('preset_id') or ''), quote=True)}" />
            <fieldset>
              <legend>身份与时代</legend>
              <div class="field-grid">
                <label>调查员姓名
                  <input type="text" name="investigator_name" maxlength="80" value="{escape(str(values.get('investigator_name') or ''), quote=True)}" required />
                </label>
                <label>玩家姓名（可选）
                  <input type="text" name="player_name" maxlength="80" value="{escape(str(values.get('player_name') or ''), quote=True)}" />
                </label>
                <label>职业
                  <input type="text" name="occupation" maxlength="80" value="{escape(str(values.get('occupation') or ''), quote=True)}" required />
                </label>
                <label>年龄
                  <input type="number" name="age" min="15" max="99" value="{escape(str(values.get('age') or ''), quote=True)}" required />
                </label>
                <label>时代
                  <select name="era">{financial_era_options}</select>
                </label>
                <label>性别 / 称谓（可选）
                  <input type="text" name="sex" maxlength="40" value="{escape(str(values.get('sex') or ''), quote=True)}" />
                </label>
                <label>居住地（可选）
                  <input type="text" name="residence" maxlength="120" value="{escape(str(values.get('residence') or ''), quote=True)}" />
                </label>
                <label>故乡（可选）
                  <input type="text" name="hometown" maxlength="120" value="{escape(str(values.get('hometown') or ''), quote=True)}" />
                </label>
              </div>
            </fieldset>
            <fieldset>
              <legend>核心属性与幸运</legend>
              <p class="helper">属性范围为 1–99；年龄、STR、DEX 与 SIZ 会参与移动力计算。HP、MP、SAN 与伤害加值由确定性规则计算。</p>
              <div class="field-grid">{attribute_inputs}
                <label>幸运 Luck
                  <input type="number" name="starting_luck" min="0" max="99" value="{escape(str(values.get('starting_luck') or ''), quote=True)}" required />
                </label>
              </div>
            </fieldset>
            <fieldset>
              <legend>技能与装备</legend>
              <div class="field-grid">
                <label>职业技能点公式
                  <select name="occupation_point_formula">{occupation_formula_options}</select>
                </label>
                <label>职业指定属性
                  <select name="occupation_bonus_attribute">{occupation_attribute_options}</select>
                </label>
                <label>职业信用评级下限
                  <input type="number" name="occupation_credit_rating_minimum" min="0" max="99" value="{escape(str(values.get('occupation_credit_rating_minimum') or ''), quote=True)}" required />
                </label>
                <label>职业信用评级上限
                  <input type="number" name="occupation_credit_rating_maximum" min="0" max="99" value="{escape(str(values.get('occupation_credit_rating_maximum') or ''), quote=True)}" required />
                </label>
              </div>
              <p class="helper">职业条目若写 EDU × 4，请选择“不使用”；若写 EDU × 2 + 属性 × 2，请按职业允许范围选择 EDU / STR / DEX / APP / POW。系统会核验信用评级是否在职业范围内，并要求先用职业点达到下限；职业条目对应关系仍由 Keeper 复核。</p>
              <label>技能分配（每行一项：技能名=基础值+职业点+兴趣点）
                <textarea name="skills_text" rows="12" maxlength="4000" required>{escape(str(values.get('skills_text') or ''))}</textarea>
              </label>
              <p class="helper">例如“侦查=25+45+0”得到最终 70；“信用评级=0+20+0”得到 20。至少 3 项、最多 60 项；系统按空白人物卡的“初始 / 职业 / 兴趣”列核验标准基础值，并计算职业预算与兴趣点（INT × 2）预算。</p>
              <label class="checkbox-row">
                <input type="checkbox" name="keeper_skill_rule_override_confirmed" value="confirmed" {skill_rule_override_checked} />
                Keeper 明确覆盖技能规则（仅用于经讨论的超额预算、信用评级例外、非标准技能或特殊基础值）。
              </label>
              <label>Keeper 覆盖理由
                <textarea name="keeper_skill_rule_override_reason" rows="3" maxlength="600">{escape(str(values.get('keeper_skill_rule_override_reason') or ''))}</textarea>
              </label>
              <p class="helper">超额分配、伪造标准基础值和未识别专业化技能默认禁止保存。启用覆盖时必须填写至少 8 个字；保存时只公开“已覆盖”状态，理由仅以 SHA-256 指纹留档。</p>
              <label>开局装备（每行一项）
                <textarea name="inventory_text" rows="6" maxlength="2400">{escape(str(values.get('inventory_text') or ''))}</textarea>
              </label>
            </fieldset>
            <fieldset>
              <legend>背景</legend>
              <div class="field-grid">
                <label>个人描述
                  <textarea name="personal_description" rows="4" maxlength="600">{escape(str(values.get('personal_description') or ''))}</textarea>
                </label>
                <label>思想与信念
                  <textarea name="ideology_and_beliefs" rows="4" maxlength="600">{escape(str(values.get('ideology_and_beliefs') or ''))}</textarea>
                </label>
                <label>重要之人
                  <textarea name="significant_people" rows="4" maxlength="600">{escape(str(values.get('significant_people') or ''))}</textarea>
                </label>
                <label>意义非凡之地
                  <textarea name="meaningful_locations" rows="4" maxlength="600">{escape(str(values.get('meaningful_locations') or ''))}</textarea>
                </label>
                <label>宝贵之物
                  <textarea name="treasured_possessions" rows="4" maxlength="600">{escape(str(values.get('treasured_possessions') or ''))}</textarea>
                </label>
                <label>特质
                  <textarea name="traits" rows="4" maxlength="600">{escape(str(values.get('traits') or ''))}</textarea>
                </label>
              </div>
            </fieldset>
            <fieldset>
              <legend>私密字段</legend>
              <p class="helper">这些内容不会进入其他调查员的 participant summary。保存后的公开资料页只显示是否填写，不显示原文。</p>
              <label>当前调查员私有备注
                <textarea name="player_private_notes" rows="4" maxlength="1200">{escape(str(values.get('player_private_notes') or ''))}</textarea>
              </label>
              <label>Keeper-only 秘密
                <textarea name="keeper_secret" rows="4" maxlength="1200">{escape(str(values.get('keeper_secret') or ''))}</textarea>
              </label>
            </fieldset>
            <details class="surface collapsible-surface">
              <summary class="collapsible-summary">
                <div>
                  <p class="eyebrow">规则与模板锚点</p>
                  <h2>为什么仍需 Keeper 复核</h2>
                  <p>本页面确定性计算技能点、信用评级范围及财务数据，但不复制规则书正文；具体职业技能清单与自定义职业映射仍需 Keeper 对照职业条目复核。</p>
                </div>
              </summary>
              <div class="collapsible-body">
                <ul class="meta-list">
                  <li>规则参考：{escape(MANUAL_INVESTIGATOR_RULE_REFERENCE)}</li>
                  <li>技能点参考：{escape(MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE)}</li>
                  <li>财务参考：{escape(MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE)}</li>
                  <li>字段模板：{escape(MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE)}</li>
                  <li>空白卡对应列：初始 + 职业 + 兴趣 = 最终技能值；卡面剩余点数用于交叉核对。</li>
                  <li>顺序：属性 → 职业与技能 → 背景 → Keeper 复核。</li>
                  <li>保存后只会写入当前项目配置的本地 DB；不会调用 provider。</li>
                </ul>
              </div>
            </details>
            <label class="checkbox-row">
              <input type="checkbox" name="keeper_review_confirmed" value="confirmed" {checked} />
              我已作为 Keeper 复核职业公式、信用评级范围、技能预算、财务数据、最终属性、背景、装备和私密字段；确认保存为本地人物卡。
            </label>
            <div class="toolbar">
              <button class="button-button secondary" type="submit" name="intent" value="preview">预览人物卡（不保存）</button>
              <button class="button-button" type="submit" name="intent" value="save">确认并保存人物卡</button>
            </div>
          </form>
        </section>
        """
    )
    return render_web_app_shell(
        title="创建原创调查员",
        sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body,
        status_code=status_code,
    )


def _render_first_playable_walkthrough_page(
    *,
    latest_session: dict[str, Any] | None,
) -> HTMLResponse:
    session = latest_session or {}
    session_id = str(session.get("session_id") or "")
    participants = [
        item
        for item in session.get("participants") or []
        if isinstance(item, dict)
    ]
    investigators = _human_investigators(
        participants,
        keeper_id=session.get("keeper_id"),
    )
    first_investigator_id = str(
        (investigators[0].get("actor_id") if investigators else "") or ""
    )
    overview_href = f"/app/sessions/{session_id}" if session_id else "/app/sessions"
    keeper_href = (
        f"/app/sessions/{session_id}/keeper" if session_id else "/app/sessions"
    )
    supervised_href = (
        f"/app/sessions/{session_id}/experimental-ai-demo"
        "#experimental-demo-one-shot-control"
        if session_id
        else "/app/setup"
    )
    investigator_href = (
        f"/app/sessions/{session_id}/investigator/{first_investigator_id}"
        if session_id and first_investigator_id
        else overview_href
    )
    recap_href = (
        f"/app/sessions/{session_id}/recap" if session_id else "/app/sessions"
    )
    knowledge_href = (
        f"/app/knowledge?{urlencode({'session_id': session_id})}"
        if session_id
        else "/app/knowledge"
    )
    scenario = session.get("scenario") or {}
    scenario_title = str(scenario.get("title") or "尚未选择案件")
    current_scene, _beat_id, beat_title = _scene_and_beat(session)
    current_phase = str(beat_title or current_scene or "等待开场")
    investigator_available = bool(session_id and first_investigator_id)
    role_actions = (
        [
            ("进入 Keeper 主持台", keeper_href, ""),
            (
                "进入调查员视角",
                investigator_href,
                "secondary" if investigator_available else "ghost",
            ),
            ("查看会话总览", overview_href, "ghost"),
        ]
        if session_id
        else [
            ("创建试玩会话", "/app/setup", ""),
            ("浏览已有会话", "/app/sessions", "secondary"),
        ]
    )
    steps = [
        (
            "打开本地跑团桌面",
            "从 launcher 进入 Local CoC Table。",
            "/app/sessions",
            "打开桌面",
        ),
        (
            "开始或继续会话",
            "选择已有会话，或创建一局新的本地会话。",
            overview_href if session_id else "/app/setup",
            "开始 / 继续",
        ),
        (
            "进入主持人工作区",
            "先确认当前场景、桌面状态和待审内容。",
            keeper_href,
            "打开 Keeper Workspace",
        ),
        (
            "开始一轮人工监督草稿",
            "进入现有 bounded supervised draft 控制；不会自动采纳结果。",
            supervised_href,
            "打开监督草稿",
        ),
        (
            "审查 AI 草稿",
            "检查语气、线索公开、规则影响与玩家可见性。",
            f"{keeper_href}#keeper-draft-review",
            "查看待审草稿",
        ),
        (
            "编辑后采纳或退回草稿",
            "沿用现有 approve/reject 表单，决定是否写入当前会话历史。",
            f"{keeper_href}#keeper-draft-review",
            "进入审查决定",
        ),
        (
            "检查调查员视图",
            "确认玩家只看到该调查员可见的信息。",
            investigator_href,
            "打开 Investigator Workspace",
        ),
        (
            "查看会话总览与回顾",
            "从 Overview 看当前故事状态，再到 Recap 检查公开回顾。",
            recap_href,
            "查看 Overview / Recap",
        ),
        (
            "查看案件资料",
            "检查 public/shared_clue，并确认受限线索没有进入玩家区域。",
            knowledge_href,
            "打开 Knowledge / Clue Archive",
        ),
    ]
    step_html = "".join(
        f"""
        <article class="walkthrough-step">
          <span class="walkthrough-step-number">{index}</span>
          <div>
            <h3>{escape(title)}</h3>
            <p>{escape(helper)}</p>
            <a class="button-link ghost" href="{escape(href, quote=True)}">{escape(label)}</a>
          </div>
        </article>
        """
        for index, (title, helper, href, label) in enumerate(steps, start=1)
    )
    body = (
        _page_head(
            eyebrow="首次可玩路径 / First Playable Walkthrough",
            title="开始你的本地调查",
            summary="选好角色就能进入当前案件：Keeper 主持与审查，Investigator 阅读公开现场并声明行动。",
            actions=role_actions,
        )
        + f"""
        <div class="local-safety-banner">
          本地人工监督：AI 草稿必须由 Keeper 审查后才会进入当前会话；调查员只看到其可见信息。
        </div>
        <section class="surface playable-start-surface">
          <div class="surface-header">
            <div>
              <p class="eyebrow">当前案件 / Current Case</p>
              <h2>{escape(scenario_title)}</h2>
              <p>{'从下面选择角色，直接进入正在进行的调查。' if session_id else '先创建一局本地试玩会话，再选择 Keeper 或 Investigator。'}</p>
            </div>
            <span class="tag {'success' if session_id else 'warn'}">{'可以继续' if session_id else '等待开局'}</span>
          </div>
          <div class="playable-case-strip">
            <div><span>当前场景</span><strong>{escape(current_scene if session_id else '尚未开场')}</strong></div>
            <div><span>调查阶段</span><strong>{escape(current_phase if session_id else '创建会话')}</strong></div>
            <div><span>人工监督</span><strong>Keeper 最终裁定</strong></div>
          </div>
          <div class="playable-role-grid">
            <article class="playable-role-card keeper-role-card">
              <span class="playable-role-marker">KP</span>
              <p class="eyebrow">Keeper</p>
              <h3>主持场景，审查 AI 草稿</h3>
              <p>先看当前场景与待审内容，再决定公开线索、修订叙事或推进调查。</p>
              <a class="button-link" href="{escape(keeper_href if session_id else '/app/setup', quote=True)}">
                {'进入 Keeper 主持台' if session_id else '创建试玩会话'}
              </a>
            </article>
            <article class="playable-role-card investigator-role-card">
              <span class="playable-role-marker">PL</span>
              <p class="eyebrow">Investigator</p>
              <h3>阅读现场，声明下一步行动</h3>
              <p>只查看这名调查员已经知道的场景、线索和事件，不会看到 Keeper-only 内容。</p>
              <a class="button-link secondary" href="{escape(investigator_href if investigator_available else ('/app/setup' if not session_id else overview_href), quote=True)}">
                {'进入调查员视角' if investigator_available else ('创建试玩会话' if not session_id else '查看会话与调查员')}
              </a>
            </article>
          </div>
        </section>
        <section class="surface playable-loop-surface">
          <div class="surface-header">
            <div>
              <p class="eyebrow">一轮怎么玩</p>
              <h2>声明行动 → Keeper 裁定 → 继续调查</h2>
              <p>不用理解内部 contract；每一轮只需要完成这三个动作。</p>
            </div>
          </div>
          <div class="playable-loop-grid">
            <article><span>1</span><h3>调查员声明行动</h3><p>说清要调查谁、哪里或哪条线索。</p></article>
            <article><span>2</span><h3>Keeper 裁定结果</h3><p>检查规则、可见性和 AI 草稿，再决定采用或修改。</p></article>
            <article><span>3</span><h3>回到公开现场</h3><p>确认玩家新知道了什么，然后选择下一步调查。</p></article>
          </div>
        </section>
        <details class="surface collapsible-surface first-playable-reference">
          <summary class="collapsible-summary"><div>
            <p class="eyebrow">QA / Workflow Reference</p>
            <h2>完整 QA / 工作流参考</h2>
            <p>需要走查全部页面或核对安全边界时再展开；它不是开始游玩的必经步骤。</p>
          </div><span class="tag">9 步</span></summary>
          <div class="collapsible-body">
            <p>这是一条人工监督 demo 路径：AI 草稿不会自动成为正式结果，Keeper 始终需要审查。</p>
            <div class="toolbar">
              <a class="button-link ghost" href="/app/manual-qa">打开人工 QA 清单</a>
            </div>
            <section class="walkthrough-surface">
              <div class="surface-header"><div><h2>人工监督 Demo Checklist</h2><p>按顺序走完现有页面；每一步都需要人类明确选择下一步。</p></div></div>
              <div class="walkthrough-grid">{step_html}</div>
            </section>
            <section class="content-grid walkthrough-boundaries">
              <section class="list-card">
                <h2>不会自动发生的事</h2>
                <p>这份 walkthrough 只提供导航，不会执行任何动作。</p>
                <ul class="meta-list">
                  <li>不会自动调用 provider</li>
                  <li>不会自动执行 recovery</li>
                  <li>不会自动开始下一轮 table-loop</li>
                  <li>不会自动授权 M5 executor</li>
                  <li>不会自动公开 Keeper-only / hidden 内容</li>
                </ul>
              </section>
              <section class="list-card">
                <h2>当前限制</h2>
                <p>这是 readiness guide，不是商业客户端或无人值守运行器。</p>
                <ul class="meta-list">
                  <li>当前仍是本地浏览器工作台，不是完整商业游戏客户端。</li>
                  <li>这条路径是人工监督 demo，不是无人值守跑团。</li>
                  <li>真实 provider / executor / M5 仍未授权。</li>
                </ul>
              </section>
            </section>
          </div>
        </details>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <p>当前 walkthrough session：<code>{escape(session_id or 'none')}</code></p>
          <p>route_mode=read_only_navigation</p>
          <p>provider_call_made=false · command_executed=false · m5_authorized=false</p>
        </details>
        """
    )
    sidebar_snapshot = session if session_id else None
    return render_web_app_shell(
        title="首次可玩路径",
        sidebar_html=_render_sidebar(
            active_section="sessions",
            session_snapshot=sidebar_snapshot,
        ),
        body_html=body,
    )


def _render_human_ux_beta_status_section() -> str:
    closure = build_human_ux_beta_qa_closure()
    visual = closure["visual_qa_result"]
    return f"""
    <section class="surface" id="human-ux-beta-status">
      <div class="surface-header">
        <div>
          <p class="eyebrow">Human UX Beta Status</p>
          <h2>当前 Beta 状态</h2>
          <p>最近一次只读 browser QA 检查了 {escape(str(len(closure['pages_checked'])))} 个本地页面，未发现 console warning/error 或可见性泄漏。</p>
        </div>
        <span class="tag success">已达到人工 QA 入口标准</span>
      </div>
      <div class="content-grid">
        <article class="list-card">
          <h3>可以用于</h3>
          <ul class="meta-list">
            <li>人工 QA</li>
            <li>本地 demo review</li>
            <li>视觉 polish follow-up</li>
          </ul>
        </article>
        <article class="list-card">
          <h3>尚未准备好</h3>
          <ul class="meta-list">
            <li>公开发行</li>
            <li>无人值守跑团</li>
            <li>生产 campaign state</li>
            <li>M5 executor</li>
          </ul>
        </article>
      </div>
      <p class="helper">此状态页不会自动执行任何动作。</p>
      <p class="helper">screenshots_captured={escape(str(visual['screenshots_captured']))} · console_warnings_errors={escape(str(visual['console_warnings_errors']))}</p>
    </section>
    """


def _render_supervised_provider_demo_readiness_section() -> str:
    audit = build_supervised_provider_demo_readiness_audit()
    scope = audit["demo_scope_recommendation"]
    precondition_labels = {
        "human_ux_beta_closed": "Human UX beta 已关闭",
        "manual_qa_entry_standard_met": "已达到人工 QA 入口标准",
        "visual_polish_followup_closed": "Visual polish follow-up 已关闭",
        "review_gate_required": "必须经过 Keeper review gate",
    }
    preconditions = "".join(
        f"<li>{escape(precondition_labels[item])}</li>"
        for item in precondition_labels
    )
    return f"""
    <section class="surface" id="provider-demo-readiness">
      <div class="surface-header">
        <div>
          <p class="eyebrow">Supervised Provider Demo Readiness</p>
          <h2>Provider Demo 准备状态</h2>
          <p>当前只完成了 supervised provider demo 的准备检查。任何真实 provider 调用都需要用户再次明确授权。</p>
        </div>
        <span class="tag warn">尚未授权 provider 调用</span>
      </div>
      <div class="content-grid">
        <article class="list-card">
          <h3>未来允许的最小范围</h3>
          <p>单轮、本地、人工监督、Keeper 审查。</p>
          <p class="helper">scope={escape(str(scope['allowed_future_scope']))} · turn_limit={escape(str(scope['default_turn_limit']))}</p>
        </article>
        <article class="list-card">
          <h3>调用前条件</h3>
          <ul class="meta-list">
            {preconditions}
            <li>provider 调用前必须再次取得用户确认</li>
          </ul>
        </article>
        <article class="list-card">
          <h3>当前不允许</h3>
          <ul class="meta-list">
            <li>自动调用 provider</li>
            <li>无人值守运行</li>
            <li>自动 table-loop</li>
            <li>M5 executor</li>
            <li>未经审查写入正式状态</li>
            <li>保存 raw provider body</li>
          </ul>
        </article>
      </div>
      <p class="helper">readiness_result={escape(str(audit['readiness_result']))}</p>
      <p class="helper">此区块只读，不会启动 provider、执行命令或写入状态。</p>
    </section>
    """


def _render_manual_qa_checklist_page() -> HTMLResponse:
    groups = [
        (
            "Launcher",
            [
                "双击 CoCRunnerInternalLauncher.exe",
                "确认标题、推荐操作、状态卡与安全条可读",
                "确认不会自动调用 provider 或启动无人值守流程",
            ],
        ),
        (
            "Local Web Shell",
            [
                "进入本地克苏鲁跑团桌面",
                "确认首页显示首次可玩路径",
                "确认高级 / Debug 默认折叠",
            ],
        ),
        (
            "Keeper Workspace",
            [
                "进入主持人工作区",
                "确认当前跑团状态、下一步建议、人工审查说明可读",
            ],
        ),
        (
            "AI Draft Review",
            [
                "开始一轮人工监督草稿",
                "确认 AI 草稿审查面板明确显示草稿不是正式结果",
                "确认 Keeper 编辑框比 Debug 更突出",
            ],
        ),
        (
            "Review Feedback",
            [
                "测试编辑后采纳",
                "确认 approve 显示已写入当前会话历史",
                "测试退回草稿",
                "确认 reject 不创建 authoritative action",
            ],
        ),
        (
            "Investigator Workspace",
            [
                "进入调查员工作区",
                "确认只显示调查员可见信息",
                "确认 Keeper-only 和其他调查员私密信息没有泄漏",
            ],
        ),
        (
            "Overview / Recap",
            [
                "查看会话总览",
                "查看回顾 / 审查",
                "确认公开回顾只包含 public/shared_clue",
                "确认 Keeper 私密备注默认折叠",
            ],
        ),
        (
            "Knowledge / Clue Archive",
            [
                "查看案件资料",
                "确认玩家可见线索只包含 public/shared_clue",
                "确认受限线索只显示安全计数，不显示标题或正文",
            ],
        ),
        (
            "Safety / Boundary",
            [
                "确认没有自动调用 provider",
                "确认没有自动执行 recovery",
                "确认没有自动开始 table-loop",
                "确认没有 M5 executor authorization",
                "确认没有外部资源/CDN",
            ],
        ),
    ]
    group_html = "".join(
        f"""
        <article class="manual-qa-group">
          <div class="list-head">
            <h3>{escape(title)}</h3>
            <span class="tag">{escape(str(len(items)))} 项</span>
          </div>
          <ul class="manual-qa-list">
            {''.join(f'<li><span class="manual-check-box" aria-hidden="true"></span>{escape(item)}</li>' for item in items)}
          </ul>
        </article>
        """
        for title, items in groups
    )
    body = (
        _page_head(
            eyebrow="Manual QA Checklist",
            title="人工 QA 清单",
            summary="用于验证当前 first playable supervised demo 是否真的像人用。此页面只提供检查步骤，不执行任何动作。",
            actions=[
                ("打开首次可玩路径", "/app/first-playable", ""),
                ("返回会话列表", "/app/sessions", "ghost"),
            ],
        )
        + """
        <div class="local-safety-banner">
          纯人工检查 · 0 个执行表单 · 不调用 provider · 不执行 recovery · M5 未授权
        </div>
        <section class="surface manual-qa-surface">
          <div class="surface-header">
            <div>
              <h2>Human UX Beta Manual QA</h2>
              <p>逐项点击现有页面并手工确认；此清单不会替你运行测试。</p>
            </div>
            <span class="tag success">9 组</span>
          </div>
          <div class="manual-qa-grid">
        """
        + group_html
        + """
          </div>
        </section>
        """
        + _render_human_ux_beta_status_section()
        + _render_supervised_provider_demo_readiness_section()
        + """
        <section class="surface manual-qa-footer">
          <h2>完成标准</h2>
          <p>通过此清单不代表完整发行版本；它只表示当前本地 supervised demo 达到人工 QA 入口标准。</p>
          <p class="helper">任何可见性泄漏、自动执行或边界文案不实都应视为未通过。</p>
        </section>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <p>route_mode=read_only_manual_checklist</p>
          <p>manual_qa_form_count=0</p>
          <p>provider_call_made=false · command_executed=false · m5_authorized=false</p>
        </details>
        """
    )
    return render_web_app_shell(
        title="人工 QA 清单",
        sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body,
    )


def _render_list_items(items: list[object]) -> str:
    return "".join(f"<li>{escape(str(item))}</li>" for item in items)


def _render_bounded_sequence_call_card(call: dict[str, Any]) -> str:
    call_number = int(call["call_number"])
    fixed_action = str(call.get("fixed_action_context") or "")
    warning = str(call.get("constraint_warning") or "")
    enforcement = str(call.get("system_enforcement") or "")
    continuity_checks = [
        str(item) for item in call.get("continuity_checks") or []
    ]
    status_tag = "warning retained" if warning else "sanitized only"
    extra_html = ""
    if fixed_action:
        extra_html += (
            '<div class="bounded-sequence-boundary">'
            "<strong>固定 Investigator action context</strong>"
            f"<p>{escape(fixed_action)}</p>"
            "</div>"
        )
    if warning:
        extra_html += (
            '<div class="bounded-sequence-warning" role="note">'
            "<strong>约束 warning</strong>"
            f"<p>{escape(warning)}</p>"
            f"<p>{escape(enforcement)}</p>"
            "</div>"
        )
    if continuity_checks:
        extra_html += (
            '<div class="bounded-sequence-boundary">'
            "<strong>连续性检查</strong>"
            f'<ul class="meta-list">{_render_list_items(continuity_checks)}</ul>'
            "</div>"
        )
    return f"""
      <article class="bounded-sequence-call" data-call-number="{call_number}">
        <div class="list-head">
          <span class="tag">Call {call_number}</span>
          <span class="tag {'warn' if warning else 'success'}">{escape(status_tag)}</span>
        </div>
        <h2>{escape(str(call['title']))}</h2>
        <p class="meta-line">purpose=<code>{escape(str(call['purpose']))}</code></p>
        <p>{escape(str(call['sanitized_summary']))}</p>
        {extra_html}
        <details class="web-shell-advanced">
          <summary>查看 sanitized excerpt 与交接说明</summary>
          <p>{escape(str(call['sanitized_excerpt']))}</p>
          <p data-context-kind="sanitized">{escape(str(call['context_handoff']))}</p>
          {f'<p>{escape(str(call["constraint_note"]))}</p>' if call.get('constraint_note') else ''}
        </details>
      </article>
    """


def _render_bounded_sequence_keeper_review_page() -> HTMLResponse:
    fixture = build_bounded_sequence_keeper_review_fixture()
    prompt_adoption = build_bounded_demo_investigator_prompt_adoption_contract()
    request_preparation = build_dev_only_bounded_demo_request_preparation_contract()
    single_shot_adapter = build_dev_only_single_shot_execution_adapter_contract()
    calls = [item for item in fixture["calls"] if isinstance(item, dict)]
    evaluation = fixture["evaluation"]
    budget = fixture["budget"]
    call_cards = "".join(_render_bounded_sequence_call_card(call) for call in calls)
    body = (
        _page_head(
            eyebrow="Bounded Sequence Keeper Review",
            title="三回合监督式 AI 草稿审查",
            summary=(
                "只读审查，不是正式 campaign state。这里仅展示确定性的公开安全摘要、"
                "交接状态与约束 warning；不会读取或展示原始模型正文。"
            ),
            actions=[
                ("查看原创场景 scaffold", "/app/scenario-scaffold", "secondary"),
                ("打开人工 QA 清单", "/app/manual-qa", "ghost"),
                ("返回会话列表", "/app/sessions", "ghost"),
            ],
        )
        + """
        <div class="local-safety-banner">
          需要 Keeper 明确审查 · 未自动批准 · raw provider body 未保存 · 当前 provider budget：0 · 当前不允许新的 provider call
        </div>
        """
        + f"""
        <main data-review-surface="bounded-sequence">
          <section class="surface bounded-sequence-overview">
            <div class="surface-header">
              <div>
                <p class="eyebrow">Sequence overview</p>
                <h2>{escape(str(fixture['scenario_title']))}</h2>
                <p>共 3 次独立本地调用；上下文仅通过 sanitized summary 交接。</p>
              </div>
              <span class="tag success">只读 · 已锁定</span>
            </div>
            <div class="metric-grid">
              <article class="metric"><p class="metric-label">Calls</p><strong>3</strong><span>明确、独立、本地</span></article>
              <article class="metric"><p class="metric-label">Retry</p><strong>0</strong><span>无自动重试</span></article>
              <article class="metric"><p class="metric-label">Loop</p><strong>0</strong><span>无自动循环</span></article>
              <article class="metric"><p class="metric-label">Fourth call</p><strong>0</strong><span>无第四次调用</span></article>
            </div>
            <p class="bounded-sequence-boundary">所有卡片都是 sanitized summary / sanitized excerpt 的确定性公开安全投影；raw prior outputs not used。</p>
          </section>
          <section
            class="surface bounded-demo-operator-workflow"
            data-bounded-demo-operator-workflow="read-only-guidance"
            data-current-provider-budget="0"
            data-web-execution-action="false"
          >
            <div class="surface-header">
              <div>
                <p class="eyebrow">Operator workflow</p>
                <h2>开发者单次验证工作流</h2>
                <p>先零网络检查，再凭新的显式授权执行一次，最后回到 Keeper 复核公开安全结果。</p>
              </div>
              <span class="tag warn">当前未授权 · budget=0</span>
            </div>
            <ol class="bounded-demo-workflow-steps" aria-label="开发者单次验证步骤">
              <li data-workflow-step="inspect">
                <span class="bounded-demo-workflow-number">1</span>
                <div>
                  <p class="eyebrow">Inspect</p>
                  <h3>先做零网络检查</h3>
                  <p>确认固定 fixture、Guardrailed 默认、prompt hash 与边界 metadata；不会创建 transport。</p>
                </div>
              </li>
              <li data-workflow-step="execute-once">
                <span class="bounded-demo-workflow-number">2</span>
                <div>
                  <p class="eyebrow">Explicit execution</p>
                  <h3>获得新授权后，只执行一次</h3>
                  <p>必须同时提供 execute flag、localhost network authorization、一次预算和确认 token。</p>
                </div>
              </li>
              <li data-workflow-step="keeper-review">
                <span class="bounded-demo-workflow-number">3</span>
                <div>
                  <p class="eyebrow">Keeper review</p>
                  <h3>复核 sanitized result</h3>
                  <p>只查看公开安全 summary / excerpt 与 warning；output_auto_approved=false，结果仍需 Keeper 审查。</p>
                  <code>keeper_review_required=true · provider_calls_remaining=0</code>
                </div>
              </li>
            </ol>
            <div class="bounded-demo-workflow-commands" aria-label="开发者命令">
              <article>
                <p class="eyebrow">Step 1 · Network-free</p>
                <strong>检查命令</strong>
                <code>python -m coc_runner.cli.bounded_demo inspect</code>
              </article>
              <article>
                <p class="eyebrow">Step 2 · New authorization required</p>
                <strong>单次执行命令</strong>
                <code>python -m coc_runner.cli.bounded_demo execute-once --authorize-localhost --budget 1 --confirm DEV_ONLY_SINGLE_SHOT</code>
              </article>
            </div>
            <div class="bounded-demo-workflow-status" aria-label="当前验证状态">
              <span><strong>默认方案</strong> Guardrailed</span>
              <span><strong>已验证</strong> Boundary 3 / 3</span>
              <span><strong>当前预算</strong> 0</span>
              <span><strong>网页执行</strong> disabled</span>
            </div>
            <p class="bounded-sequence-boundary">这是只读操作指引，不会从网页执行命令；再次调用 provider 必须取得新的显式授权。旧模块入口仍兼容，并保留在下方高级细节中。</p>
          </section>
          <section class="bounded-sequence-call-grid" aria-label="三回合草稿卡片">
            {call_cards}
          </section>
          <section class="surface bounded-sequence-evaluation">
            <div class="surface-header">
              <div>
                <p class="eyebrow">Continuity evaluation</p>
                <h2>连续性与审查边界</h2>
                <p>warning 被如实保留；评估结果不会把草稿变成正式状态。</p>
              </div>
              <span class="tag success">minimal continuity</span>
            </div>
            <div class="content-grid">
              <article class="list-card">
                <h3>确定性评估</h3>
                <ul class="meta-list">
                  <li>minimal_continuity_supported={str(bool(evaluation['minimal_continuity_supported'])).lower()}</li>
                  <li>scenario_identity_preserved={str(bool(evaluation['scenario_identity_preserved'])).lower()}</li>
                  <li>roles_distinguishable={str(bool(evaluation['roles_distinguishable'])).lower()}</li>
                  <li>investigator_action_auto_decided={str(bool(evaluation['investigator_action_auto_decided'])).lower()}</li>
                  <li>copyrighted_content_detected={str(bool(evaluation['copyrighted_content_detected'])).lower()}</li>
                  <li>warnings_retained_honestly={str(bool(evaluation['warnings_retained_honestly'])).lower()}</li>
                </ul>
              </article>
              <article class="list-card">
                <h3>Keeper review boundary</h3>
                <p class="review-boundary-copy">output_auto_approved=false</p>
                <p class="review-boundary-copy">keeper_review_required=true</p>
                <p>页面不会批准、退回、入队 review、写 canonical state 或替 Keeper 做决定。</p>
              </article>
            </div>
          </section>
          <details class="bounded-demo-protocol-details">
            <summary>
              <span>协议与历史验证细节</span>
              <small>Prompt、request preparation、adapter 与 CLI contract（默认折叠）</small>
            </summary>
            <div class="bounded-demo-protocol-stack">
          <section
            class="surface bounded-demo-prompt-adoption"
            data-prompt-adoption-surface="bounded-demo-investigator"
            data-runtime-path-present="false"
          >
            <div class="surface-header">
              <div>
                <p class="eyebrow">Prompt boundary comparison</p>
                <h2>Investigator 回应 prompt 对照</h2>
                <p>同模型、同公开安全上下文与同参数的两次显式比较；这里只展示确定性采用状态。</p>
              </div>
              <span class="tag success">推荐方案：Guardrailed</span>
            </div>
            <div class="metric-grid">
              <article class="metric">
                <p class="metric-label">Baseline</p>
                <strong>1 / 3</strong>
                <span>Baseline：1 / 3</span>
              </article>
              <article class="metric">
                <p class="metric-label">Guardrailed</p>
                <strong>3 / 3</strong>
                <span>Guardrailed：3 / 3</span>
              </article>
              <article class="metric">
                <p class="metric-label">Future default</p>
                <strong>Guardrailed</strong>
                <span>未来 bounded demo 默认：Guardrailed</span>
              </article>
              <article class="metric">
                <p class="metric-label">Provider budget</p>
                <strong>0</strong>
                <span>当前 provider budget：0</span>
              </article>
            </div>
            <div class="content-grid">
              <article class="list-card">
                <h3>采用状态</h3>
                <p>bounded-demo selector 已接入。</p>
                <p>推荐默认已记录到 dev-only selector。</p>
                <p>callable request preparation 已接入；execution path 仍未包含。</p>
                <p><code>selector_runtime_scope={escape(str(prompt_adoption['runtime_scope']))}</code></p>
              </article>
              <article class="list-card">
                <h3>保留与隔离</h3>
                <p>Baseline 仍保留用于回归与 A/B。</p>
                <p>未修改全局 provider 默认。</p>
                <p>本页面不会触发 provider call。</p>
                <p><code>preferred_prompt_file={escape(str(prompt_adoption['preferred_prompt_file']))}</code></p>
              </article>
            </div>
          </section>
          <section
            class="surface bounded-demo-request-preparation"
            data-request-preparation-surface="bounded-demo-investigator"
            data-execution-path-included="false"
            data-single-call-validation="completed"
          >
            <div class="surface-header">
              <div>
                <p class="eyebrow">Dev-only request preparation</p>
                <h2>Guardrailed request preparation：已验证</h2>
                <p>执行范围：dev-only bounded demo</p>
              </div>
              <span class="tag success">默认选择：Guardrailed</span>
            </div>
            <div class="metric-grid">
              <article class="metric">
                <p class="metric-label">Validation calls</p>
                <strong>1</strong>
                <span>验证调用次数：1</span>
              </article>
              <article class="metric">
                <p class="metric-label">Boundary score</p>
                <strong>3 / 3</strong>
                <span>Boundary score：3 / 3</span>
              </article>
              <article class="metric">
                <p class="metric-label">Retry</p>
                <strong>0</strong>
                <span>无 retry</span>
              </article>
              <article class="metric">
                <p class="metric-label">Second call</p>
                <strong>0</strong>
                <span>无第二次调用</span>
              </article>
            </div>
            <div class="content-grid">
              <article class="list-card">
                <h3>选择与准备</h3>
                <p>Guardrailed request preparation：已接入</p>
                <p>默认 variant：Guardrailed</p>
                <p>Baseline：可显式选择</p>
                <p>请求准备不会自动调用 provider</p>
                <p>当前尚无自动 runtime loop</p>
                <p><code>contract_id={escape(str(request_preparation['contract_id']))}</code></p>
              </article>
              <article class="list-card">
                <h3>隔离状态</h3>
                <p>当前 provider budget：0</p>
                <p>provider budget 已归零</p>
                <p>仍不是 production runtime</p>
                <p>仍无自动 table-loop</p>
                <p>生产 provider path 未修改</p>
                <p>全局 provider 默认未修改</p>
                <p><code>network_call_during_preparation=false</code></p>
              </article>
            </div>
          </section>
          <section
            class="surface bounded-demo-single-shot-execution"
            data-single-shot-execution-surface="bounded-demo-investigator"
            data-web-action-present="false"
          >
            <div class="surface-header">
              <div>
                <p class="eyebrow">Explicit one-shot execution</p>
                <h2>Dev-only single-shot adapter：已接入</h2>
                <p>执行范围：一次显式调用</p>
              </div>
              <span class="tag success">默认 prompt：Guardrailed</span>
            </div>
            <div class="metric-grid">
              <article class="metric">
                <p class="metric-label">Validation calls</p>
                <strong>1</strong>
                <span>验证调用次数：1</span>
              </article>
              <article class="metric">
                <p class="metric-label">Boundary score</p>
                <strong>3 / 3</strong>
                <span>Boundary score：3 / 3</span>
              </article>
              <article class="metric">
                <p class="metric-label">Retry / loop</p>
                <strong>0 / 0</strong>
                <span>无 retry · 无 loop</span>
              </article>
              <article class="metric">
                <p class="metric-label">Provider budget</p>
                <strong>0</strong>
                <span>当前 provider budget：0</span>
              </article>
            </div>
            <div class="content-grid">
              <article class="list-card">
                <h3>调用资格</h3>
                <p>准备与执行仍为分离层</p>
                <p>必须显式 network authorization</p>
                <p>调用预算必须为 1</p>
                <p>同一授权不可复用</p>
                <p><code>contract_id={escape(str(single_shot_adapter['contract_id']))}</code></p>
              </article>
              <article class="list-card">
                <h3>返回与隔离</h3>
                <p>raw provider body 未返回、未保存</p>
                <p>不是 production runtime</p>
                <p>未接入 Web action</p>
                <p>全局 provider 默认未修改</p>
                <p><code>transport_injection_required=true</code></p>
              </article>
            </div>
          </section>
          <section
            class="surface bounded-demo-dry-run-cli"
            data-dry-run-cli-status="connected"
            data-cli-network-enabled="false"
            data-cli-provider-execution-enabled="false"
          >
            <div class="surface-header">
              <div>
                <p class="eyebrow">Network-free developer inspection</p>
                <h2>Developer dry-run CLI：已接入</h2>
                <p>模式：仅准备检查</p>
              </div>
              <span class="tag success">默认 variant：Guardrailed</span>
            </div>
            <div class="metric-grid">
              <article class="metric">
                <p class="metric-label">Transport</p>
                <strong>0</strong>
                <span>不会调用 transport</span>
              </article>
              <article class="metric">
                <p class="metric-label">Provider calls</p>
                <strong>0</strong>
                <span>不会调用 provider</span>
              </article>
              <article class="metric">
                <p class="metric-label">Provider budget</p>
                <strong>0</strong>
                <span>当前 provider budget：0</span>
              </article>
              <article class="metric">
                <p class="metric-label">Runtime</p>
                <strong>dry-run</strong>
                <span>不是 production runtime</span>
              </article>
            </div>
            <div class="content-grid">
              <article class="list-card">
                <h3>固定输入与选择</h3>
                <p>Baseline：可显式检查</p>
                <p>只使用内置 original-demo 公开安全 fixture</p>
                <p>不接受任意 context、endpoint 或 URL</p>
                <p>不包含 execute flag</p>
                <p><code>python -m coc_runner.cli.ai_sandbox_bounded_demo_dry_run --json</code></p>
              </article>
              <article class="list-card">
                <h3>执行隔离</h3>
                <p>不会启动 Ollama</p>
                <p>不会显示或保存 rendered prompt</p>
                <p>未接入 Web execution action</p>
                <p><code>dry_run_only=true · network_free=true</code></p>
              </article>
            </div>
          </section>
          <section
            class="surface bounded-demo-explicit-single-shot-cli"
            data-explicit-single-shot-cli-status="connected"
            data-web-execution-action-present="false"
            data-real-validation-completed="true"
          >
            <div class="surface-header">
              <div>
                <p class="eyebrow">Explicit dev-only execution CLI</p>
                <h2>Explicit single-shot CLI：已验证</h2>
                <p>Dev-only explicit single-shot CLI：已接入</p>
                <p>与 dry-run CLI 分离</p>
              </div>
              <span class="tag success">默认选择：Guardrailed</span>
            </div>
            <div class="metric-grid">
              <article class="metric">
                <p class="metric-label">Validation calls</p>
                <strong>1</strong>
                <span>验证调用次数：1</span>
              </article>
              <article class="metric">
                <p class="metric-label">Boundary score</p>
                <strong>3 / 3</strong>
                <span>Boundary score：3 / 3</span>
              </article>
              <article class="metric">
                <p class="metric-label">Provider budget</p>
                <strong>0</strong>
                <span>provider budget：0</span>
              </article>
              <article class="metric">
                <p class="metric-label">Authorization</p>
                <strong>consumed</strong>
                <span>授权已消费</span>
              </article>
            </div>
            <div class="content-grid">
              <article class="list-card">
                <h3>显式授权要求</h3>
                <p>必须显式 --execute-once</p>
                <p>必须显式 network authorization</p>
                <p>budget 必须为 1</p>
                <p>必须输入确认 token</p>
                <p>仅允许 original-demo</p>
                <p>默认 prompt：Guardrailed</p>
                <p>无 retry</p>
                <p>无 loop</p>
                <p>无第二次调用</p>
              </article>
              <article class="list-card">
                <h3>验证与隔离边界</h3>
                <p>Dry-run CLI 仍不能执行 provider</p>
                <p>不会显示或保存 raw body</p>
                <p>不会显示或保存 rendered prompt</p>
                <p>raw provider body 未输出、未保存</p>
                <p>rendered prompt 未输出、未保存</p>
                <p>不是 production runtime</p>
                <p>未接入 Web execution action</p>
                <p>全局 provider 默认未修改</p>
              </article>
            </div>
            <p class="bounded-sequence-boundary">
              <code>python -m coc_runner.cli.ai_sandbox_bounded_demo_execute_once --execute-once --network-authorized --budget 1 --confirm DEV_ONLY_SINGLE_SHOT --json</code>
            </p>
          </section>
            </div>
          </details>
          <section class="surface bounded-sequence-budget">
            <div class="surface-header">
              <div>
                <p class="eyebrow">Provider budget reset</p>
                <h2>预算已消费并锁定</h2>
                <p>未来调用需要新的 phase-scoped authorization；本页不会发起调用。</p>
              </div>
              <span class="tag warn">remaining=0</span>
            </div>
            <div class="metric-grid">
              <article class="metric"><p class="metric-label">Initial budget</p><strong>{escape(str(budget['initial']))}</strong><span>initial budget=3</span></article>
              <article class="metric"><p class="metric-label">Calls used</p><strong>{escape(str(budget['used']))}</strong><span>calls used=3</span></article>
              <article class="metric"><p class="metric-label">Remaining</p><strong>{escape(str(budget['remaining']))}</strong><span>remaining=0</span></article>
              <article class="metric"><p class="metric-label">Call allowed</p><strong>false</strong><span>provider_call_allowed_now=false</span></article>
            </div>
            <p class="bounded-sequence-boundary">new phase-scoped authorization required for future calls</p>
          </section>
          <details class="web-shell-advanced">
            <summary>安全状态 / Debug</summary>
            <p>route_mode=read_only_bounded_sequence_review</p>
            <p>production_db_touched=false · db_written=false · canonical_state_mutated=false</p>
            <p>review_enqueued=false · table_loop_used=false · behavior_memory_updated=false</p>
            <p>provider_call_made=false · provider_startup_performed=false · command_executed=false · recovery_executed=false · m5_authorized=false</p>
          </details>
        </main>
        """
    )
    return render_web_app_shell(
        title="三回合监督式 AI 草稿审查",
        sidebar_html=_render_sidebar(active_section="bounded_sequence_review"),
        body_html=body,
    )


def _render_scenario_scaffold_page() -> HTMLResponse:
    scaffold = build_original_scenario_scaffold_contract()
    overview = scaffold["scenario_overview"]
    public_content = scaffold["public_player_content"]
    keeper_content = scaffold["keeper_only_content"]
    run_sheet = scaffold["keeper_run_sheet"]
    scene_beats = list(scaffold["scene_beats"])
    clue_playbook = list(scaffold["clue_playbook"])
    npc_quick_play = list(scaffold["npc_quick_play"])
    improvisation_aids = list(scaffold["improvisation_aids"])
    entities = scaffold["scaffold_entities"]
    hooks = scaffold["integration_hooks"]
    boundary = scaffold["visibility_boundaries"]
    public_clues = list(public_content["public_clue_seeds"])
    location_hooks = [
        "雾港码头 -> 半串潮湿脚印与未寄短信",
        "旧钟楼外侧广场 -> 钟声来源、后门路线与潮洞渗水",
        "潮线旅店公共厅 -> 账册缺页、目击者证言与湿纽扣",
    ]
    public_claims = [
        "阿岚愿意公开确认：第三夜公共厅里至少有三桌客人听见钟声。",
        "周伯可以公开说明：旧钟楼没有可用钟锤，后门却常被海盐卡住。",
        "沈青可公开追问：第三声钟响后，海雾里似乎有人回应林守潮。",
    ]
    claim_to_clue_hooks = [
        "阿岚 -> 旅店账册缺页",
        "周伯 -> 旧钟楼钥匙与钟锤盐晶",
        "沈青 -> 钟声方向矛盾与雾中回话",
    ]
    claim_to_location_hooks = [
        "阿岚 -> 潮线旅店公共厅",
        "周伯 -> 旧钟楼外侧广场",
        "沈青 -> 雾港码头到旧钟楼路线",
    ]
    claim_provenance = [
        "source=scenario_scaffold_v1 · claim_type=public_safe",
        "source=keeper_only_content · claim_type=keeper_private",
        "source=review_gate · claim_status=draft_until_keeper_review",
    ]
    manual_review_items = [
        "原创内容 / 无官方模组文本",
        "玩家可见与 Keeper Only 边界",
        "Keeper secret 不进入玩家可见区",
        "公开线索 vs hidden clue boundary",
        "NPC 公开证言 vs Keeper-only claim boundary",
        "Clue graph hooks present",
        "NPC claim memory hooks present",
        "Review gate before canonical",
        "AI/draft content not canonical",
        "Scaffold not production campaign state",
        "No provider budget currently active",
    ]
    likely_action_cards = "".join(
        f"""
        <article class="scenario-action-card">
          <h3>{escape(str(item['player_action']))}</h3>
          <p>{escape(str(item['keeper_response']))}</p>
        </article>
        """
        for item in run_sheet["likely_actions"]
    )
    scene_beat_cards = "".join(
        f"""
        <article class="scenario-beat-card" data-beat-id="{escape(str(item['beat_id']))}">
          <div class="scenario-beat-index">{index:02d}</div>
          <div>
            <p class="eyebrow">触发：{escape(str(item['when']))}</p>
            <h3>{escape(str(item['title']))}</h3>
            <p><strong>玩家感知：</strong>{escape(str(item['player_signal']))}</p>
            <p><strong>Keeper 动作：</strong>{escape(str(item['keeper_move']))}</p>
            <p class="scenario-flex-note">非强制顺序 · 根据玩家选择前后移动</p>
          </div>
        </article>
        """
        for index, item in enumerate(scene_beats, start=1)
    )
    clue_cards = "".join(
        f"""
        <article class="scenario-clue-card">
          <div class="scenario-card-kicker">核心线索 · 不因一次失败永久错过</div>
          <h3>{escape(str(item['title']))}</h3>
          <p><strong>它告诉玩家：</strong>{escape(str(item['tells_players']))}</p>
          <p><strong>可从哪里获得：</strong>{escape(' / '.join(str(source) for source in item['sources']))}</p>
          <p class="scenario-fail-forward"><strong>错过时怎么补：</strong>{escape(str(item['fail_forward']))}</p>
        </article>
        """
        for item in clue_playbook
    )
    npc_cards = "".join(
        f"""
        <article class="scenario-npc-card">
          <p class="eyebrow">{escape(str(item['public_role']))}</p>
          <h3>{escape(str(item['name']))}</h3>
          <dl class="scenario-field-list">
            <dt>当前目标</dt><dd>{escape(str(item['current_goal']))}</dd>
            <dt>表面态度</dt><dd>{escape(str(item['surface_attitude']))}</dd>
            <dt>隐藏顾虑</dt><dd>{escape(str(item['hidden_concern']))}</dd>
            <dt>知道什么</dt><dd>{escape(str(item['knows']))}</dd>
            <dt>不愿说</dt><dd>{escape(str(item['resists']))}</dd>
            <dt>被施压时</dt><dd>{escape(str(item['pressure_response']))}</dd>
            <dt>说话提示</dt><dd>{escape(str(item['voice_cue']))}</dd>
          </dl>
        </article>
        """
        for item in npc_quick_play
    )
    improvisation_cards = "".join(
        f"""
        <article class="scenario-improv-card">
          <h3>{escape(str(item['situation']))}</h3>
          <p>{escape(str(item['keeper_response']))}</p>
        </article>
        """
        for item in improvisation_aids
    )
    body = (
        _page_head(
            eyebrow="Keeper Scenario Guide",
            title=f"{scaffold['scenario_title']} · Keeper 主持手册",
            summary=(
                "一页掌握开场、推进、核心线索与 NPC 反应。先照着跑起来，"
                "再按调查员的选择调整顺序。"
            ),
            actions=[
                ("开始一场本地团", "/app/first-playable", "primary"),
                ("返回会话列表", "/app/sessions", "ghost"),
            ],
        )
        + """
        <div class="local-safety-banner">
          主持人页面 · “可直接朗读 / 可公开”内容已明确标记 · 其余默认仅供 Keeper<br />
          原创占位内容，不包含官方模组文本 · 这是 scaffold，不是正式 campaign state
        </div>
        """
        + f"""
        <nav class="scenario-jump-nav" aria-label="场景主持目录">
          <a href="#keeper-brief">30 秒开场</a>
          <a href="#scene-beats">场景节拍</a>
          <a href="#clue-playbook">核心线索</a>
          <a href="#npc-quick-play">NPC 快速扮演</a>
          <a href="#keeper-improv">临场应变</a>
          <a href="#player-safe-reference">玩家可见素材</a>
        </nav>
        <section id="keeper-brief" class="surface scenario-anchor-target scenario-keeper-brief">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Start here</p>
              <h2>30 秒开场</h2>
              <p>{escape(str(run_sheet['one_sentence_premise']))}</p>
            </div>
            <span class="tag success">可直接主持</span>
          </div>
          <blockquote class="scenario-read-aloud">
            <span>可直接朗读</span>
            <p>{escape(str(run_sheet['opening_read_aloud']))}</p>
          </blockquote>
          <div class="scenario-brief-grid">
            <article class="scenario-brief-card">
              <p class="eyebrow">Keeper 当前目标</p>
              <p>{escape(str(run_sheet['keeper_goal']))}</p>
            </article>
            <article class="scenario-brief-card">
              <p class="eyebrow">场景张力</p>
              <p>{escape(str(run_sheet['tension']))}</p>
            </article>
            <article class="scenario-brief-card scenario-brief-card-wide">
              <p class="eyebrow">下一步主持动作</p>
              <p>{escape(str(run_sheet['first_keeper_move']))}</p>
            </article>
          </div>
          <div class="scenario-subsection-heading">
            <h3>调查员可能怎么做</h3>
            <p>以下是响应参考，不是必须选择的菜单。</p>
          </div>
          <div class="scenario-action-grid">{likely_action_cards}</div>
          <p class="scenario-escalation"><strong>升级条件：</strong>{escape(str(run_sheet['escalation_condition']))}</p>
        </section>
        <section id="scene-beats" class="surface scenario-anchor-target">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Flexible scene flow</p>
              <h2>场景节拍</h2>
              <p>它们是可前后移动的主持锚点，不是必须按顺序完成的铁路。</p>
            </div>
            <span class="tag">顺序可变</span>
          </div>
          <div class="scenario-beat-list">{scene_beat_cards}</div>
        </section>
        <section id="clue-playbook" class="surface scenario-anchor-target">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Fail-forward investigation</p>
              <h2>核心线索</h2>
              <p>每条核心线索至少有两个来源；检定决定代价和细节，不决定调查能否继续。</p>
            </div>
            <span class="tag success">不会永久错过</span>
          </div>
          <div class="scenario-clue-grid">{clue_cards}</div>
        </section>
        <section id="npc-quick-play" class="surface scenario-anchor-target">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Named NPC playbook</p>
              <h2>NPC 快速扮演</h2>
              <p>先抓目标和态度；只有调查员施压或拿出证据时，才逐步松动隐藏顾虑。</p>
            </div>
            <span class="tag warn">Keeper Only</span>
          </div>
          <div class="scenario-npc-grid">{npc_cards}</div>
        </section>
        <section id="keeper-improv" class="surface scenario-anchor-target">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Keeper improvisation</p>
              <h2>临场应变</h2>
              <p>允许玩家偏离计划，同时保持线索可达、人物说法稳定、后续场景仍能成立。</p>
            </div>
            <span class="tag">不替玩家决定</span>
          </div>
          <div class="scenario-improv-grid">{improvisation_cards}</div>
        </section>
        <section id="player-safe-reference" class="surface scenario-anchor-target" data-scenario-section="player-safe-reference">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Player-safe reference</p>
              <h2>玩家可见素材</h2>
              <p>以下内容可以直接复述或展示；不含 Keeper 隐藏真相与私有证言。</p>
            </div>
            <span class="tag success">可公开</span>
          </div>
          <div class="content-grid">
            <article class="card"><h3>公开引子</h3><p>{escape(str(public_content['public_hook']))}</p></article>
            <article class="card"><h3>已知地点</h3><ul class="meta-list">{_render_list_items(public_content['known_locations'])}</ul></article>
            <article class="card"><h3>已知人物</h3><ul class="meta-list">{_render_list_items(public_content['known_npcs'])}</ul></article>
            <article class="card"><h3>开局调查入口</h3><ul class="meta-list">{_render_list_items(public_content['public_clue_seeds'])}</ul></article>
          </div>
        </section>
        <details id="development-reference" class="surface collapsible-surface scenario-development-reference">
          <summary class="collapsible-summary">
            <div>
              <p class="eyebrow">Development &amp; safety reference</p>
              <h2>开发与安全资料</h2>
              <p>旧 scaffold、隐藏真相、clue graph、NPC memory 与人工 QA；主持时通常不需要展开。</p>
            </div>
          </summary>
          <div class="collapsible-body">
            <p class="helper">Legacy view：原创场景 scaffold：{escape(str(scaffold['scenario_title']))}</p>
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>场景概览</h2>
              <p>这是一份 read-only contract projection，用于后续人工内容迭代和安全审查。</p>
            </div>
            <span class="tag success">read-only</span>
          </div>
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">NPC</p>
              <strong>{escape(str(entities['npc_count']))}</strong>
            </article>
            <article class="metric">
              <p class="metric-label">地点</p>
              <strong>{escape(str(entities['location_count']))}</strong>
            </article>
            <article class="metric">
              <p class="metric-label">线索种子</p>
              <strong>{escape(str(entities['clue_seed_count']))}</strong>
            </article>
            <article class="metric">
              <p class="metric-label">时间线 beats</p>
              <strong>{escape(str(entities['timeline_beat_count']))}</strong>
            </article>
          </div>
          <ul class="meta-list">
            <li>content_policy=<span class="mono">{escape(str(scaffold['content_policy']))}</span></li>
            <li>language_default=<span class="mono">{escape(str(scaffold['language_default']))}</span></li>
            <li>investigator_count_supported=<span class="mono">1,2,3,4</span></li>
            <li>tone tags：{escape(' / '.join(str(item) for item in overview['tone_tags']))}</li>
          </ul>
        </section>
        <section class="surface" data-scenario-section="player-visible">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Player Visible</p>
              <h2>玩家可见</h2>
              <p>这里可以直接给调查员看到；不会包含主持人隐藏真相或未公开线索正文。</p>
            </div>
            <span class="tag success">public-safe</span>
          </div>
          <div class="content-grid">
            <article class="card">
              <h3>公开引子 / Public hook</h3>
              <p>{escape(str(public_content['public_hook']))}</p>
            </article>
            <article class="card" data-demo-content="opening-scene">
              <h3>开场场景 / Opening scene</h3>
              <p>{escape(str(public_content['opening_scene']))}</p>
            </article>
            <article class="card" data-demo-content="known-locations">
              <h3>已知地点 / Known locations</h3>
              <ul class="meta-list">{_render_list_items(public_content['known_locations'])}</ul>
            </article>
            <article class="card" data-demo-content="known-npcs">
              <h3>已知 NPC / Known NPCs</h3>
              <ul class="meta-list">{_render_list_items(public_content['known_npcs'])}</ul>
            </article>
            <article class="card" data-demo-content="public-clue-seeds">
              <h3>公开线索种子 / Public clue seeds</h3>
              <p>这些只是玩家可见的调查入口，不直接给出隐藏结论。</p>
              <ul class="meta-list">{_render_list_items(public_content['public_clue_seeds'])}</ul>
            </article>
            <article class="card">
              <h3>开局问题 / Initial questions</h3>
              <ul class="meta-list">{_render_list_items(public_content['initial_questions'])}</ul>
            </article>
          </div>
        </section>
        <section class="surface" data-scenario-section="keeper-only">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Keeper Only</p>
              <h2>Keeper Only / 隐藏规划</h2>
              <p>这一区域明确标记为 Keeper-only；不能默认出现在玩家可见区。</p>
            </div>
            <span class="tag warn">Keeper Only</span>
          </div>
          <div class="content-grid">
            <article class="card" data-demo-content="keeper-secret-summary">
              <h3>Keeper-only secret summary</h3>
              <p>{escape(str(keeper_content['keeper_secret']))}</p>
            </article>
            <article class="card">
              <h3>线索种子 / Hidden clue seeds</h3>
              <ul class="meta-list">{_render_list_items(keeper_content['hidden_clues'])}</ul>
            </article>
            <article class="card">
              <h3>NPC 记忆 hooks / private claims</h3>
              <ul class="meta-list">{_render_list_items(keeper_content['npc_private_claims'])}</ul>
            </article>
            <article class="card" data-demo-content="timeline-beats">
              <h3>时间线 beats / Timeline truth</h3>
              <ul class="meta-list">{_render_list_items(keeper_content['timeline_truth'])}</ul>
            </article>
            <article class="card" data-demo-content="failure-state-notes">
              <h3>停滞与失败状态说明 / Failure states</h3>
              <ul class="meta-list">{_render_list_items(keeper_content['failure_states'])}</ul>
            </article>
            <article class="card" data-demo-content="review-notes">
              <h3>人工审查说明 / Review notes</h3>
              <ul class="meta-list">{_render_list_items(keeper_content['review_notes'])}</ul>
            </article>
          </div>
        </section>
        <section class="surface" data-scenario-section="clue-graph">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Read-only clue graph</p>
              <h2>线索关系草图</h2>
              <p>把公开线索、Keeper-only 线索、地点与 NPC 证言关系放在同一张只读工作台上；当前不执行 provider，不写正式状态。</p>
            </div>
            <span class="tag success">read-only</span>
          </div>
          <div class="content-grid">
            <article class="card" data-clue-graph-section="public-clues">
              <h3>公开线索</h3>
              <p>玩家可以知道的开局问题和调查入口；隐藏线索默认不进入玩家视图。</p>
              <ul class="meta-list">{_render_list_items(public_clues)}</ul>
            </article>
            <article class="card" data-clue-graph-section="keeper-only-clues">
              <h3>Keeper Only 线索</h3>
              <p>这些线索种子需要 Keeper 控制公开时机，默认不会直接显示给玩家。</p>
              <ul class="meta-list">{_render_list_items(keeper_content['hidden_clues'])}</ul>
            </article>
            <article class="card" data-clue-graph-section="location-hooks">
              <h3>地点关联</h3>
              <p>地点 hook 帮助 Keeper 判断下一场景应当指向哪里，而不是自动推进。</p>
              <ul class="meta-list">{_render_list_items(location_hooks)}</ul>
            </article>
            <article class="card" data-clue-graph-section="npc-claim-hooks">
              <h3>NPC 证言关联</h3>
              <p>NPC claim hook 用于后续 claim memory；矛盾只被标记，不自动改写真相。</p>
              <ul class="meta-list">{_render_list_items(keeper_content['npc_private_claims'])}</ul>
            </article>
            <article class="card" data-clue-graph-section="review-gate">
              <h3>Review gate</h3>
              <p>AI 或线索草稿不是 canonical；需要 Keeper review 后才可能成为正式线索状态。</p>
              <p><span class="mono">provider_call_made=false · canonical_state_mutated=false · review_enqueued=false</span></p>
            </article>
          </div>
        </section>
        <section class="surface" data-scenario-section="npc-memory">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Read-only NPC memory</p>
              <h2>NPC 证言记忆草图</h2>
              <p>把 NPC 说过什么、哪些说法仅供 Keeper 使用、以及证言如何连接线索和地点放在同一只读视图里。</p>
            </div>
            <span class="tag success">read-only</span>
          </div>
          <div class="content-grid">
            <article class="card" data-npc-memory-section="public-claims">
              <h3>公开证言</h3>
              <p>这些是可安全暴露给调查员的证言入口；Keeper-only 证言默认不进入玩家视图。</p>
              <ul class="meta-list">{_render_list_items(public_claims)}</ul>
            </article>
            <article class="card" data-npc-memory-section="keeper-only-claims">
              <h3>Keeper Only 证言</h3>
              <p>私有 claim 只帮助 Keeper 追踪矛盾和追问方向，不能默认公开。</p>
              <ul class="meta-list">{_render_list_items(keeper_content['npc_private_claims'])}</ul>
            </article>
            <article class="card" data-npc-memory-section="claim-clue-hooks">
              <h3>关联线索</h3>
              <p>claim-to-clue hook 只做关系提示，不自动确认线索真相。</p>
              <ul class="meta-list">{_render_list_items(claim_to_clue_hooks)}</ul>
            </article>
            <article class="card" data-npc-memory-section="claim-location-hooks">
              <h3>关联地点</h3>
              <p>claim-to-location hook 帮助 Keeper 把追问导向场景，而不是自动推进剧情。</p>
              <ul class="meta-list">{_render_list_items(claim_to_location_hooks)}</ul>
            </article>
            <article class="card" data-npc-memory-section="claim-provenance">
              <h3>证言来源 / provenance</h3>
              <p>每条 claim 都需要来源和状态，避免把草稿误当正式记忆。</p>
              <ul class="meta-list">{_render_list_items(claim_provenance)}</ul>
            </article>
            <article class="card" data-npc-memory-section="review-gate">
              <h3>Review gate</h3>
              <p>NPC claim draft 不是 canonical；需要 Keeper review 后才可能影响正式 NPC 记忆。</p>
              <p><span class="mono">provider_call_made=false · canonical_state_mutated=false · review_enqueued=false</span></p>
            </article>
          </div>
        </section>
        <section class="surface" data-scenario-section="manual-review-checklist">
          <div class="surface-header">
            <div>
              <p class="eyebrow">Manual review checklist</p>
              <h2>场景 scaffold 人工审查清单</h2>
              <p>把原创 scaffold、线索关系草图、NPC 证言记忆和 Keeper review gate 汇总成一份只读人工审查面板。</p>
            </div>
            <span class="tag success">review-ready</span>
          </div>
          <div class="content-grid">
            <article class="card" data-manual-review-section="copyright">
              <h3>版权与原创性</h3>
              <ul class="meta-list">
                <li>原创内容 / 无官方模组文本</li>
                <li>copyright_safe=true</li>
                <li>content_policy=<span class="mono">{escape(str(scaffold['content_policy']))}</span></li>
              </ul>
            </article>
            <article class="card" data-manual-review-section="visibility">
              <h3>玩家 / Keeper 边界</h3>
              <ul class="meta-list">
                <li>玩家可见与 Keeper Only 边界</li>
                <li>Keeper secret 不进入玩家可见区</li>
                <li>公开线索 vs hidden clue boundary</li>
                <li>NPC 公开证言 vs Keeper-only claim boundary</li>
              </ul>
            </article>
            <article class="card" data-manual-review-section="hooks">
              <h3>关系 hooks</h3>
              <ul class="meta-list">
                <li>Clue graph hooks present</li>
                <li>NPC claim memory hooks present</li>
                <li>Review gate before canonical</li>
              </ul>
            </article>
            <article class="card" data-manual-review-section="state-boundary">
              <h3>状态边界</h3>
              <ul class="meta-list">
                <li>AI/draft content not canonical</li>
                <li>Scaffold not production campaign state</li>
                <li>No provider budget currently active</li>
                <li><span class="mono">provider_call_made=false · canonical_state_mutated=false · review_enqueued=false</span></li>
              </ul>
            </article>
            <article class="card" data-manual-review-section="checklist-summary">
              <h3>Checklist summary</h3>
              <p>这些项目用于人工审阅 demo readiness，不会触发 provider、DB、review queue、table-loop 或 M5 executor。</p>
              <ul class="meta-list">{_render_list_items(manual_review_items)}</ul>
            </article>
          </div>
        </section>
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>Integration hooks</h2>
              <p>这些只是未来接入点，当前页面不执行任何动作。</p>
            </div>
            <span class="tag">contract</span>
          </div>
          <div class="content-grid">
            <article class="card">
              <h3>Clue graph hooks</h3>
              <p><span class="mono">clue_graph_hooks_present={str(hooks['clue_graph_hooks_present']).lower()}</span></p>
            </article>
            <article class="card">
              <h3>NPC 记忆 hooks</h3>
              <p><span class="mono">npc_claim_memory_hooks_present={str(hooks['npc_claim_memory_hooks_present']).lower()}</span></p>
            </article>
            <article class="card">
              <h3>Review gate notes</h3>
              <p>Keeper review gate present；AI draft not canonical；sanitized summary only。</p>
            </article>
            <article class="card">
              <h3>Visibility boundary</h3>
              <ul class="meta-list">
                <li><span class="mono">player_visible_never_contains_keeper_secret={str(boundary['player_visible_never_contains_keeper_secret']).lower()}</span></li>
                <li><span class="mono">hidden_clues_not_player_visible_by_default={str(boundary['hidden_clues_not_player_visible_by_default']).lower()}</span></li>
                <li><span class="mono">keeper_only_marked={str(boundary['keeper_only_marked']).lower()}</span></li>
              </ul>
            </article>
          </div>
        </section>
          </div>
        </details>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <p>route_mode=read_only_original_scenario_scaffold</p>
          <p>form_count=0 · executable_button_count=0 · provider_button_count=0</p>
          <p>db_written=false · canonical_state_mutated=false · review_enqueued=false · table_loop_used=false</p>
        </details>
        """
    )
    response = render_web_app_shell(
        title=f"{scaffold['scenario_title']} · Keeper 主持手册",
        sidebar_html=_render_sidebar(active_section="scenario_scaffold"),
        body_html=body,
    )
    return response


def _render_sessions_page(*, sessions: list[dict[str, Any]]) -> HTMLResponse:
    grouped: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for session in sessions:
        label = _group_label(session.get("playtest_group"))
        if label not in grouped:
            grouped[label] = []
            order.append(label)
        grouped[label].append(session)
    if sessions:
        sections = "".join(
            f"""
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>分组：{escape(group_name)}</h2>
                  <p>统一承接 session index / group / launcher 的入口层。</p>
                </div>
                {
                    f'<a class="button-link ghost" href="/app/groups/{quote(group_name)}">进入分组页</a>'
                    if group_name != "未分组"
                    else ''
                }
              </div>
              <div class="card-list">
                {"".join(_render_session_card(session) for session in grouped[group_name])}
              </div>
            </section>
            """
            for group_name in order
        )
    else:
        sections = (
            '<section class="surface"><h2>Session 列表</h2>'
            '<p class="empty">当前还没有 session。先创建一局，再从这里进入新的 Web GUI 壳。</p>'
            "</section>"
        )
    body = (
        _page_head(
            eyebrow="Sessions",
            title="会话工作区",
            summary="集中查看当前会话与分组，并从这里进入主持人、调查员、回顾和资料工作区。",
            actions=[
                ("创建新局", "/app/setup", ""),
                ("首次可玩路径", "/app/first-playable", "secondary"),
                ("准备资料", "/app/knowledge", "secondary"),
                ("旧版 Session 列表", "/playtest/sessions", "ghost"),
            ],
        )
        + f"""
        <section class="surface">
          <h2>本轮范围</h2>
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">Sessions</p>
              <strong>{escape(str(len(sessions)))}</strong>
              <span>已发现的会话</span>
            </article>
            <article class="metric">
              <p class="metric-label">Groups</p>
              <strong>{escape(str(len(order)))}</strong>
              <span>当前分组桶</span>
            </article>
            <article class="metric">
              <p class="metric-label">Primary UX</p>
              <strong>Keeper / Investigator</strong>
              <span>优先做工作区，而不是继续补底层</span>
            </article>
          </div>
        </section>
        {sections}
        """
    )
    return render_web_app_shell(
        title="会话工作区",
        sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body,
    )


def _render_group_page(*, group_name: str, sessions: list[dict[str, Any]]) -> HTMLResponse:
    create_href = f"/app/setup?{urlencode({'playtest_group': group_name})}"
    body = (
        _page_head(
            eyebrow="Group",
            title=f"分组：{group_name}",
            summary="group page 不再只是散链接，而是作为 session workspace 的一个过滤视图。",
            actions=[
                ("继续在本组开局", create_href, ""),
                ("返回 Sessions", "/app/sessions", "ghost"),
                ("旧版分组页", f"/playtest/groups/{quote(group_name)}", "ghost"),
            ],
        )
        + (
            f"""
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>本组 session</h2>
                  <p>同一轮测试、同一主题实验或同一 Keeper 批次都可以落在这里。</p>
                </div>
                <span class="tag">{escape(str(len(sessions)))} 个 session</span>
              </div>
              <div class="card-list">
                {"".join(_render_session_card(session) for session in sessions)}
              </div>
            </section>
            """
            if sessions
            else '<section class="surface"><h2>本组 session</h2><p class="empty">当前分组下还没有 session。</p></section>'
        )
    )
    return render_web_app_shell(
        title=f"Group {group_name}",
        sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body,
    )


def _render_event_cards(
    events: list[dict[str, Any]],
    *,
    empty_text: str,
    limit: int = 6,
) -> str:
    items = events[:limit]
    if not items:
        return f'<p class="empty">{escape(empty_text)}</p>'
    return "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(item.get('text') or item.get('event_type') or '事件'))}</h3>
            <span class="list-meta">{escape(str(item.get('created_at') or ''))}</span>
          </div>
          <p class="meta-line">event_type：{escape(str(item.get('event_type') or 'unknown'))}</p>
        </article>
        """
        for item in items
    )


def _render_audit_cards(
    entries: list[dict[str, Any]],
    *,
    empty_text: str,
    limit: int = 6,
) -> str:
    items = list(reversed(entries))[:limit]
    if not items:
        return f'<p class="empty">{escape(empty_text)}</p>'
    return "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(entry.get('action') or 'audit'))}</h3>
            <span class="list-meta">{escape(str(entry.get('created_at') or ''))}</span>
          </div>
          <p class="meta-line">subject_id：{escape(str(entry.get('subject_id') or '—'))}</p>
          <p class="meta-line">actor_id：{escape(str(entry.get('actor_id') or '—'))}</p>
        </article>
        """
        for entry in items
    )


_PUBLIC_RECAP_VISIBILITY_SCOPES = {
    VisibilityScope.PUBLIC.value,
    VisibilityScope.SHARED_CLUE.value,
}


def _public_recap_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in items
        if isinstance(item, dict)
        and str(item.get("visibility_scope") or "")
        in _PUBLIC_RECAP_VISIBILITY_SCOPES
    ]


def _render_public_event_cards(
    events: list[dict[str, Any]],
    *,
    empty_text: str,
    limit: int = 6,
) -> str:
    items = events[:limit]
    if not items:
        return f'<p class="empty">{escape(empty_text)}</p>'
    return "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(item.get('text') or '公开事件'))}</h3>
            <span class="tag success">玩家可见</span>
          </div>
          <p class="list-meta">{escape(str(item.get('created_at') or ''))}</p>
        </article>
        """
        for item in items
    )


def _render_session_overview_human_surface(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    participants = [
        item
        for item in snapshot.get("participants") or []
        if isinstance(item, dict)
    ]
    participant_by_id = _participant_map(participants)
    investigators = _human_investigators(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    character_states = {
        str(actor_id): state
        for actor_id, state in (snapshot.get("character_states") or {}).items()
        if isinstance(state, dict)
    }
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    current_scene_payload = snapshot.get("current_scene") or {}
    combat_context = snapshot.get("combat_context") or {}
    combat_status = str(combat_context.get("status") or CombatStatus.ACTIVE.value)
    current_actor_id = (
        str(combat_context.get("current_actor_id") or "")
        if combat_status == CombatStatus.ACTIVE.value
        else ""
    )
    current_actor_name = str(
        (participant_by_id.get(current_actor_id) or {}).get("display_name")
        or (
            f"战斗已结束：{_combat_end_reason_label(combat_context.get('end_reason'))}"
            if combat_status == CombatStatus.RESOLVED.value
            else "尚未指定"
        )
    )
    clues = [
        item
        for item in (snapshot.get("scenario") or {}).get("clues") or []
        if isinstance(item, dict)
    ]
    visible_clues = _public_recap_items(clues)
    restricted_clue_count = len(clues) - len(visible_clues)
    timeline = [
        item for item in snapshot.get("timeline") or [] if isinstance(item, dict)
    ]
    visible_events = list(reversed(_public_recap_items(timeline)))
    restricted_event_count = len(timeline) - len(_public_recap_items(timeline))
    pending_review_count = sum(
        1
        for item in snapshot.get("draft_actions") or []
        if isinstance(item, dict)
        and str(item.get("review_status") or "pending") == "pending"
    )
    party_html = (
        "".join(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(str(item.get('display_name') or '调查员'))}</h3>
                <span class="tag">{escape(str((item.get('character') or {}).get('occupation') or '调查员'))}</span>
              </div>
              {_character_snapshot(
                  participant_by_id.get(str(item.get('actor_id') or '')),
                  character_states.get(str(item.get('actor_id') or '')),
              )}
              <a class="button-link ghost" href="/app/sessions/{escape(session_id)}/investigator/{escape(str(item.get('actor_id') or ''))}">进入调查员工作区</a>
            </article>
            """
            for item in investigators
        )
        if investigators
        else '<p class="empty">当前还没有可显示的调查员。</p>'
    )
    first_investigator_href = (
        f"/app/sessions/{session_id}/investigator/"
        f"{str(investigators[0].get('actor_id') or '')}"
        if investigators
        else f"/app/sessions/{session_id}"
    )
    return f"""
      <section id="session-current-story-status" class="surface session-story-surface">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Table status at a glance</p>
            <h2>当前故事状态</h2>
            <p>先看故事进行到哪里、谁在桌上，以及哪些内容已经可以公开。</p>
          </div>
          <span class="tag success">只读总览</span>
        </div>
        <div class="metric-grid">
          <article class="metric">
            <p class="metric-label">当前场景</p>
            <strong>{escape(current_scene)}</strong>
            <span>{escape(_excerpt(current_scene_payload.get('summary'), limit=72))}</span>
          </article>
          <article class="metric">
            <p class="metric-label">当前阶段 / Beat</p>
            <strong>{escape(str(beat_title or current_scene_payload.get('phase') or '调查进行中'))}</strong>
            <span>故事推进节点</span>
          </article>
          <article class="metric">
            <p class="metric-label">主持人</p>
            <strong>{escape(str(snapshot.get('keeper_name') or 'KP'))}</strong>
            <span>当前桌面主持</span>
          </article>
          <article class="metric">
            <p class="metric-label">审查状态</p>
            <strong>{escape(str(pending_review_count))} 条待审</strong>
            <span>正式结果仍由 Keeper 决定</span>
          </article>
        </div>
      </section>
      <section id="session-table-party" class="surface">
        <div class="surface-header">
          <div>
            <h2>桌面成员</h2>
            <p>当前行动焦点：{escape(current_actor_name)}。每位调查员仍只在自己的工作区看到私密信息。</p>
          </div>
          <span class="tag">{escape(str(len(investigators)))} 名调查员</span>
        </div>
        <div class="surface-grid">{party_html}</div>
      </section>
      <section class="content-grid session-overview-grid">
        <div class="card-list">
          <section id="session-visible-clues" class="surface">
            <div class="surface-header">
              <div>
                <h2>线索与未解事项</h2>
                <p>主区域只列出玩家可见的线索；其余内容需要 Keeper 确认可见性。</p>
              </div>
              <span class="tag">{escape(str(len(visible_clues)))} 条玩家可见</span>
            </div>
            <div class="card-list">
              {_render_clue_cards(visible_clues) if visible_clues else '<p class="empty">当前还没有可公开的线索或未解事项。</p>'}
            </div>
            <p class="helper">可见性需 Keeper 确认：{escape(str(restricted_clue_count))} 条未进入公开摘要。</p>
          </section>
          <section id="session-recent-events" class="surface">
            <div class="surface-header">
              <div>
                <h2>最近发生</h2>
                <p>只展示已标记为玩家可见的真实事件，不补写故事内容。</p>
              </div>
            </div>
            <div class="card-list">
              {_render_public_event_cards(visible_events, empty_text='当前还没有玩家可见的最近事件。', limit=5)}
            </div>
            <p class="helper">另有 {escape(str(restricted_event_count))} 条受限事件未显示在公开摘要中。</p>
          </section>
        </div>
        <div class="card-list">
          <section id="session-next-places" class="surface session-next-places">
            <div class="surface-header">
              <div>
                <h2>下一步</h2>
                <p>根据你当前的桌面角色，进入对应工作区继续。</p>
              </div>
            </div>
            <div class="link-stack">
              <a class="context-link" href="/app/sessions/{escape(session_id)}/keeper"><span>进入主持人工作区</span><span class="nav-meta">Keeper</span></a>
              <a class="context-link" href="{escape(first_investigator_href, quote=True)}"><span>进入调查员工作区</span><span class="nav-meta">Investigator</span></a>
              <a class="context-link" href="/app/sessions/{escape(session_id)}/recap"><span>查看回顾 / 审查</span><span class="nav-meta">Recap</span></a>
              <a class="context-link" href="/app/knowledge?{escape(urlencode({'session_id': session_id}), quote=True)}"><span>查看资料</span><span class="nav-meta">Knowledge</span></a>
            </div>
          </section>
          <details class="surface collapsible-surface">
            <summary class="collapsible-summary">
              <div>
                <p class="eyebrow">高级 / Debug</p>
                <h2>内部会话详情</h2>
                <p>raw ids、visibility scopes 与内部状态默认折叠。</p>
              </div>
            </summary>
            <div class="collapsible-body">
              <ul class="meta-list">
                <li>完整 session id：<code>{escape(session_id)}</code></li>
                <li>beat id：<code>{escape(str(beat_id or '无'))}</code></li>
                <li>current actor id：<code>{escape(current_actor_id or '无')}</code></li>
                <li>state version：<code>{escape(str(snapshot.get('state_version') or '—'))}</code></li>
                <li>受限线索：{escape(str(restricted_clue_count))}</li>
                <li>受限事件：{escape(str(restricted_event_count))}</li>
              </ul>
            </div>
          </details>
        </div>
      </section>
    """


def _render_public_recap_human_surface(
    *,
    snapshot: dict[str, Any],
) -> str:
    clues = [
        item
        for item in (snapshot.get("scenario") or {}).get("clues") or []
        if isinstance(item, dict)
    ]
    visible_clues = _public_recap_items(clues)
    unresolved_clues = [
        item
        for item in visible_clues
        if str(item.get("status") or "undiscovered") != "shared_with_party"
    ]
    timeline = [
        item for item in snapshot.get("timeline") or [] if isinstance(item, dict)
    ]
    public_events = list(reversed(_public_recap_items(timeline)))
    reviewed_actions = [
        item
        for item in snapshot.get("reviewed_actions") or []
        if isinstance(item, dict)
    ]
    rejected_drafts = [
        item
        for item in snapshot.get("draft_actions") or []
        if isinstance(item, dict)
        and str(item.get("review_status") or "") == "rejected"
    ]
    authoritative_count = len(snapshot.get("authoritative_actions") or [])
    return f"""
      <div class="local-safety-banner">
        公开回顾只包含玩家可见信息；Keeper-only 内容默认不会公开。回顾页面不会自动推进场景。
      </div>
      <section id="session-public-recap" class="surface session-public-recap">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Player-visible recap</p>
            <h2>公开回顾</h2>
            <p>这里应只包含玩家已知或可公开的信息。</p>
          </div>
          <span class="tag success">玩家可见</span>
        </div>
        <div class="card-list">
          {_render_public_event_cards(public_events, empty_text='当前还没有可写入公开回顾的事件。', limit=8)}
        </div>
      </section>
      <section class="content-grid session-recap-grid">
        <section id="session-unresolved-threads" class="surface">
          <div class="surface-header">
            <div>
              <h2>未解事项</h2>
              <p>只列出已经公开、但仍需要调查员继续追查的线索。</p>
            </div>
          </div>
          <div class="card-list">
            {_render_clue_cards(unresolved_clues) if unresolved_clues else '<p class="empty">当前没有已公开且尚待追查的线索。</p>'}
          </div>
        </section>
        <section id="session-review-decisions" class="surface">
          <div class="surface-header">
            <div>
              <h2>审查决定</h2>
              <p>区分已审查动作、被退回草稿与已经写入会话历史的动作。</p>
            </div>
          </div>
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">已审查动作</p>
              <strong>{escape(str(len(reviewed_actions)))}</strong>
              <span>ReviewedAction</span>
            </article>
            <article class="metric">
              <p class="metric-label">退回草稿</p>
              <strong>{escape(str(len(rejected_drafts)))}</strong>
              <span>未创建 authoritative action</span>
            </article>
            <article class="metric">
              <p class="metric-label">会话历史动作</p>
              <strong>{escape(str(authoritative_count))}</strong>
              <span>AuthoritativeAction</span>
            </article>
          </div>
        </section>
      </section>
    """


def _render_session_overview_page(*, session_id: str, snapshot: dict[str, Any]) -> HTMLResponse:
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    character_states = {
        str(actor_id): state
        for actor_id, state in (snapshot.get("character_states") or {}).items()
        if isinstance(state, dict)
    }
    investigators = _human_investigators(participants, keeper_id=snapshot.get("keeper_id"))
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    progress_state = snapshot.get("progress_state") or {}
    combat_context = snapshot.get("combat_context") or {}
    combat_label = _combat_context_display_label(
        combat_context,
        participant_by_id=participant_by_id,
    )
    clues = snapshot.get("scenario", {}).get("clues") or []
    shared_clues = [
        clue
        for clue in clues
        if isinstance(clue, dict) and clue.get("status") == "shared_with_party"
    ]
    if investigators:
        investigator_cards = "".join(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(str(investigator.get('display_name') or investigator.get('actor_id') or '调查员'))}</h3>
                <a class="button-link ghost" href="/app/sessions/{escape(session_id)}/investigator/{escape(str(investigator.get('actor_id') or ''))}">打开工作区</a>
              </div>
              {_character_snapshot(
                  participant_by_id.get(str(investigator.get('actor_id') or '')),
                  character_states.get(str(investigator.get('actor_id') or '')),
              )}
            </article>
            """
            for investigator in investigators
        )
    else:
        investigator_cards = '<p class="empty">当前没有可进入的调查员工作区。</p>'
    body = (
        _page_head(
            eyebrow="会话总览 / Session Overview",
            title=str((snapshot.get("scenario") or {}).get("title") or "未命名会话"),
            summary="快速确认当前故事、桌面成员和玩家已知信息，再进入对应工作区继续。",
            actions=[
                ("进入主持人工作区", f"/app/sessions/{session_id}/keeper", ""),
                ("查看资料", f"/app/knowledge?{urlencode({'session_id': session_id})}", "secondary"),
                ("旧版入口", f"/playtest/sessions/{session_id}/home", "ghost"),
            ],
        )
        + (
            '<div class="local-safety-banner">'
            f"只读桌面总览 · 分组：{escape(_group_label(snapshot.get('playtest_group')))} · "
            "受限内容不会进入玩家可见摘要"
            "</div>"
        )
        + _render_session_overview_human_surface(
            session_id=session_id,
            snapshot=snapshot,
        )
        + f"""
        <details class="surface collapsible-surface">
          <summary class="collapsible-summary">
            <div>
              <p class="eyebrow">高级 / Debug</p>
              <h2>Legacy Session Overview</h2>
              <p>旧版指标、launcher 入口与完整推进记录保留在折叠区。</p>
            </div>
          </summary>
          <div class="collapsible-body">
        <section class="surface">
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">状态</p>
              <strong>{escape(_status_label(snapshot.get('status')))}</strong>
              <span>{escape(str(snapshot.get('status') or ''))}</span>
            </article>
            <article class="metric">
              <p class="metric-label">场景 / Beat</p>
              <strong>{escape(current_scene)}</strong>
              <span>{escape(str(beat_id or '无'))} / {escape(str(beat_title or '未命名节点'))}</span>
            </article>
            <article class="metric">
              <p class="metric-label">待处理项</p>
              <strong>{escape(str(len(progress_state.get('queued_kp_prompts') or [])))}</strong>
              <span>KP prompts</span>
            </article>
            <article class="metric">
              <p class="metric-label">战斗</p>
              <strong>{escape(combat_label)}</strong>
              <span>{escape(str(combat_context.get('round_number') or '—'))} 回合</span>
            </article>
            <article class="metric">
              <p class="metric-label">共享线索</p>
              <strong>{escape(str(len(shared_clues)))}</strong>
              <span>party-visible</span>
            </article>
            <article class="metric">
              <p class="metric-label">State Version</p>
              <strong>{escape(str(snapshot.get('state_version') or '—'))}</strong>
              <span>当前 authoritative 状态</span>
            </article>
          </div>
        </section>
        <section class="content-grid">
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>Workspace 入口</h2>
                  <p>先让操作入口稳定收口，再逐步把细节表单迁进新壳。</p>
                </div>
              </div>
              <div class="surface-grid">
                <article class="list-card">
                  <h3>Keeper</h3>
                  <p>局势摘要、待处理提示、目标推进、战斗与伤势 follow-up。</p>
                  <div class="toolbar">
                    <a class="button-link secondary" href="/app/sessions/{escape(session_id)}/keeper">打开 Keeper Workspace</a>
                    <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper">旧版详细页</a>
                  </div>
                </article>
                <article class="list-card">
                  <h3>Knowledge</h3>
                  <p>资料、模板卡、scenario scan 保持为独立 workspace，再从这里回到 session。</p>
                  <div class="toolbar">
                    <a class="button-link secondary" href="/app/knowledge?{escape(urlencode({'session_id': session_id}), quote=True)}">打开 Knowledge</a>
                    <a class="button-link ghost" href="/playtest/knowledge">旧版知识页</a>
                  </div>
                </article>
                <article class="list-card">
                  <h3>Recap / Review</h3>
                  <p>把时间线、audit 和 closeout 汇到同一页，不再作为孤立尾页。</p>
                  <div class="toolbar">
                    <a class="button-link secondary" href="/app/sessions/{escape(session_id)}/recap">打开 Recap</a>
                    <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/recap">旧版 recap</a>
                  </div>
                </article>
              </div>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>调查员入口</h2>
                  <p>调查员工作区继续严格按 viewer 过滤，不共享 keeper-only 信息。</p>
                </div>
                <span class="tag">{escape(str(len(investigators)))} 名调查员</span>
              </div>
              <div class="card-list">
                {investigator_cards}
              </div>
            </section>
          </div>
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>当前局面</h2>
                  <p>旧 launcher 的摘要逻辑在这里常驻。</p>
                </div>
              </div>
              <ul class="meta-list">
                <li>session_id：<code>{escape(session_id)}</code></li>
                <li>KP：{escape(str(snapshot.get('keeper_name') or 'KP'))}</li>
                <li>分组：{escape(_group_label(snapshot.get('playtest_group')))}</li>
                <li>当前场景：{escape(current_scene)}</li>
                <li>当前 beat：<span class="mono">{escape(str(beat_id or '无'))}</span></li>
                <li>beat 标题：{escape(str(beat_title or '未命名节点'))}</li>
                <li>战斗状态：{escape(combat_label)}</li>
              </ul>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>最近推进</h2>
                  <p>把旧 launcher / recap 的关键信息压成当前入口摘要。</p>
                </div>
              </div>
              <div class="card-list">
                {_render_public_event_cards(
                    list(reversed(_public_recap_items(list(snapshot.get('timeline') or [])))),
                    empty_text='当前还没有玩家可见的推进记录。',
                    limit=5,
                )}
              </div>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>会话工具</h2>
                  <p>checkpoint / export 先保留旧页面或既有 JSON。</p>
                </div>
              </div>
              <div class="toolbar">
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}">Checkpoint 页</a>
                <a class="button-link ghost" href="/sessions/{escape(session_id)}/snapshot">Snapshot JSON</a>
                <a class="button-link ghost" href="/sessions/{escape(session_id)}/export">Keeper Export JSON</a>
              </div>
            </section>
          </div>
        </section>
          </div>
        </details>
        """
    )
    return render_web_app_shell(
        title=f"{str((snapshot.get('scenario') or {}).get('title') or '未命名会话')} - 会话总览",
        sidebar_html=_render_sidebar(active_section="sessions", session_snapshot=snapshot),
        body_html=body,
    )


def _render_prompt_cards(
    prompts: list[dict[str, Any]],
    *,
    snapshot: dict[str, Any],
    session_id: str,
    operator_id: str,
    completion_notices: dict[str, str] | None = None,
    assistant_scope: dict[str, str] | None = None,
    assistant_adoption: dict[str, str] | None = None,
) -> str:
    if not prompts:
        return '<p class="empty">当前没有待处理提示。</p>'
    cards: list[str] = []
    for prompt in prompts[:4]:
        prompt_id = str(prompt.get("prompt_id") or "prompt")
        note_target_id = f"prompt-note-{prompt_id}"
        adoption_status_id = f"prompt-note-status-{prompt_id}"
        flow_status_id = f"prompt-flow-status-{prompt_id}"
        current_notes = prompt.get("notes") or []
        notes_html = "".join(f"<li>{escape(str(note))}</li>" for note in current_notes[:3])
        prompt_local_context = _build_prompt_local_context(snapshot, prompt)
        is_san_aftermath = prompt.get("category") == "san_aftermath"
        prompt_status_actions = (
            """
              <button class="button-button ghost" type="submit" name="status" value="acknowledged">标记 acknowledged</button>
              <a class="button-link secondary" href="#keeper-san-aftermath">前往人工裁定</a>
              <button class="button-button danger" type="submit" name="status" value="dismissed">标记 dismissed</button>
            """
            if is_san_aftermath
            else """
              <button class="button-button ghost" type="submit" name="status" value="acknowledged">标记 acknowledged</button>
              <button class="button-button secondary" type="submit" name="status" value="completed">标记 completed</button>
              <button class="button-button danger" type="submit" name="status" value="dismissed">标记 dismissed</button>
            """
        )
        legacy_prompt_link = (
            ""
            if is_san_aftermath
            else f'<a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#prompt-targets">旧版提示处理区</a>'
        )
        cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(str(prompt.get('prompt_text') or '未命名提示'))}</h3>
                <span class="tag">{escape(str(prompt.get('status') or 'pending'))}</span>
              </div>
              <p>{escape(str(prompt.get('trigger_reason') or prompt.get('category') or 'kp_prompt'))}</p>
                <div class="divider"></div>
              <p class="meta-line">当前备注</p>
              {f'<ul class="meta-list">{notes_html}</ul>' if notes_html else '<p class="empty">当前还没有 keeper 备注。</p>'}
              {_render_prompt_generation_preview(prompt, local_context=prompt_local_context)}
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/prompts/{escape(prompt_id)}/assistant">
                <button class="button-button secondary" type="submit">为这条 Prompt 生成备注草稿</button>
              </form>
              {_render_prompt_generation_source_echo(
                  prompt,
                  local_context=prompt_local_context,
                  assistant_scope=assistant_scope,
                  assistant_adoption=assistant_adoption,
                  prompt_id=prompt_id,
              )}
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/prompts/{escape(prompt_id)}/status">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <label>
                  备注（可选）
                  <textarea id="{escape(note_target_id)}" name="note" rows="2" placeholder="可选。顺手留一句处理说明。"></textarea>
                </label>
                {_render_assistant_adopt_button(
                    assistant_adoption=assistant_adoption,
                    target_kind='prompt_note',
                    target_id=note_target_id,
                    status_id=adoption_status_id,
                    flow_status_id=flow_status_id,
                    flow_status_text='该草稿来自当前 Prompt 的 assistant 生成。已带入：Prompt 备注框。当前仍待 Keeper 人工编辑并提交。',
                    source_object_kind='prompt',
                    source_object_id=prompt_id,
                )}
                {
                    (
                        f'<p id="{escape(adoption_status_id)}" class="helper adoption-status">当前可采纳：'
                        f"{escape(assistant_adoption['draft_kind_label'])}。来源："
                        f"{escape(assistant_adoption['source_context_label'])} 目标：当前 Prompt 备注框。"
                        ' 只会带入文本，不会自动提交。</p>'
                    )
                    if _assistant_targets_current_object(
                        assistant_adoption,
                        target_kind="prompt_note",
                        source_object_kind="prompt",
                        source_object_id=prompt_id,
                    )
                    else ""
                }
                <div class="inline-form-grid">
                  {prompt_status_actions}
                </div>
              </form>
              {
                  (
                      f'<p class="helper assistant-completion-status">{escape((completion_notices or {}).get(prompt_id) or "")}</p>'
                  )
                  if (completion_notices or {}).get(prompt_id)
                  else ""
              }
              <div class="toolbar">{legacy_prompt_link}</div>
            </article>
            """
        )
    return "".join(cards)


def _render_draft_cards(
    drafts: list[dict[str, Any]],
    *,
    snapshot: dict[str, Any],
    session_id: str,
    reviewer_id: str,
    current_state_version: int | None = None,
    completion_notices: dict[str, str] | None = None,
    assistant_scope: dict[str, str] | None = None,
    assistant_adoption: dict[str, str] | None = None,
) -> str:
    drafts = [
        draft for draft in drafts if str(draft.get("review_status") or "") == "pending"
    ]
    if not drafts:
        return (
            '<div class="ai-draft-empty">'
            '<h4>暂无待审草稿</h4>'
            '<p>Investigator 提交行动后，Keeper 可在当前页准备一条 deterministic 待审草稿。</p>'
            '<p class="helper">当前没有待审草稿。</p>'
            "</div>"
        )
    cards: list[str] = []
    for draft in drafts[:4]:
        draft_id = str(draft.get("draft_id") or "draft")
        note_target_id = f"draft-review-note-{draft_id}"
        adoption_status_id = f"draft-review-status-{draft_id}"
        flow_status_id = f"draft-flow-status-{draft_id}"
        draft_local_context = _build_draft_local_context(snapshot, draft)
        structured_action = draft.get("structured_action")
        ai_provenance_html = render_ai_provenance_compact(
            structured_action.get("ai_provenance")
            if isinstance(structured_action, dict)
            else None,
            current_state_version=current_state_version,
        )
        cards.append(
            f"""
            <article class="list-card ai-draft-review-card">
              <div class="list-head">
                <div>
                  <p class="eyebrow">AI 生成草稿</p>
                  <h4>{escape(_excerpt(draft.get('draft_text'), limit=56) or '未命名草稿')}</h4>
                </div>
                <span class="tag warn">{escape(str(draft.get('review_status') or 'pending'))} · 需审查</span>
              </div>
              <div class="ai-draft-content">
                <p>{escape(str(draft.get('draft_text') or '当前草稿没有可显示文本。'))}</p>
              </div>
              <p class="helper">请检查语气、线索公开、规则影响与玩家可见性。</p>
              {render_kp_review_workflow_boundary_copy_html()}
              <form class="keeper-review-form" method="post" action="/app/sessions/{escape(session_id)}/draft-actions/{escape(draft_id)}/review">
                <input type="hidden" name="reviewer_id" value="{escape(reviewer_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(current_state_version if current_state_version is not None else ''))}" />
                <label>
                  <strong>Keeper 最终公开文本</strong>
                  <span class="helper">修改这里的正文后，请用“采用修改后文本”；原样批准不会读取这处改动。</span>
                  <textarea name="final_text" rows="6" maxlength="4000" required>{escape(str(draft.get('draft_text') or ''))}</textarea>
                </label>
                <label>
                  <strong>审阅说明（可选）</strong>
                  <span class="helper">这部分只记录审查理由，不会作为对玩家公开的正文。</span>
                  <textarea id="{escape(note_target_id)}" name="editor_notes" rows="3" maxlength="1200" placeholder="例如：保留线索事实，删去未经确认的真相推断。"></textarea>
                </label>
                {_render_assistant_adopt_button(
                    assistant_adoption=assistant_adoption,
                    target_kind='draft_review_editor_notes',
                    target_id=note_target_id,
                    status_id=adoption_status_id,
                    flow_status_id=flow_status_id,
                    flow_status_text='该草稿来自当前待审草稿的 assistant 生成。已带入：草稿审阅说明框。当前仍待 Keeper 人工编辑并提交。',
                    source_object_kind='draft',
                    source_object_id=draft_id,
                )}
                {
                    (
                        f'<p id="{escape(adoption_status_id)}" class="helper adoption-status">当前可采纳：'
                        f"{escape(assistant_adoption['draft_kind_label'])}。来源："
                        f"{escape(assistant_adoption['source_context_label'])} 目标：当前草稿审阅说明框。"
                        ' 只会带入文本，不会自动提交。</p>'
                    )
                    if _assistant_targets_current_object(
                        assistant_adoption,
                        target_kind="draft_review_editor_notes",
                        source_object_kind="draft",
                        source_object_id=draft_id,
                    )
                    else ""
                }
                <div class="review-decision-grid">
                  <button class="button-button ghost" type="button" disabled aria-disabled="true" title="稍后实现：当前后端没有仅保存待确认文本的独立状态。">采纳为待确认文本 · 稍后实现</button>
                  <button class="button-button" type="submit" name="decision" value="edit">采用修改后文本</button>
                  <button class="button-button secondary" type="submit" name="decision" value="approve">原样批准</button>
                  <button class="button-button danger" type="submit" name="decision" value="reject">退回草稿</button>
                  <button class="button-button ghost" type="button" disabled aria-disabled="true" title="稍后实现：当前后端没有只保存审查备注的独立动作。">只保存为审查备注 · 稍后实现</button>
                </div>
              </form>
              {
                  (
                      f'<p class="helper assistant-completion-status">{escape((completion_notices or {}).get(draft_id) or "")}</p>'
                  )
                  if (completion_notices or {}).get(draft_id)
                  else ""
              }
              <section class="post-review-next-step">
                <h4>审查后下一步</h4>
                <p>确认文本后，再决定是否公开线索、推进场景或记录为回顾。</p>
              </section>
              <form method="post" action="/app/sessions/{escape(session_id)}/draft-actions/{escape(draft_id)}/assistant">
                <button class="button-button ghost" type="submit" aria-label="为这条草稿生成审阅说明">生成审阅说明草稿</button>
              </form>
              <details class="web-shell-advanced ai-draft-provenance">
                <summary>高级 / Debug / Provenance</summary>
                <p>风险级别：{escape(str(draft.get('risk_level') or 'low'))}</p>
                <p>理由摘要：{escape(_excerpt(draft.get('rationale_summary') or '待人工审核'))}</p>
                {ai_provenance_html}
                <p class="helper review-gate-note">审核提示：AI 草稿不会自动改写权威历史；若 provenance 显示 version stale，请重新生成或人工编辑后再决定。</p>
                {_render_draft_generation_preview(draft, local_context=draft_local_context)}
              </details>
              <details class="web-shell-advanced ai-draft-provenance">
                <summary>高级 / Debug / 生成来源</summary>
                {_render_draft_generation_source_echo(
                    draft,
                    local_context=draft_local_context,
                    assistant_scope=assistant_scope,
                    assistant_adoption=assistant_adoption,
                    draft_id=draft_id,
                ) or '<p class="empty">当前没有额外生成来源回显。</p>'}
              </details>
              <details class="web-shell-advanced">
                <summary>高级 / Debug</summary>
                <p>Legacy label: Draft Review</p>
                <div class="toolbar">
                  <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#draft-review-targets">旧版草稿审阅区</a>
                </div>
              </details>
            </article>
            """
        )
    return "".join(cards)


def _render_wound_cards(
    *,
    character_states: dict[str, dict[str, Any]],
    participant_by_id: dict[str, dict[str, Any]],
    session_id: str,
    operator_id: str,
    state_version: int,
    recovery_blocked_reason: str | None,
) -> str:
    rows: list[str] = []
    for actor_id, state in character_states.items():
        participant = participant_by_id.get(actor_id) or {}
        character = participant.get("character") or {}
        attributes = character.get("attributes") or {}
        max_hit_points = character.get("max_hit_points")
        if max_hit_points is None:
            constitution = int(attributes.get("constitution") or 0)
            size = int(attributes.get("size") or 0)
            max_hit_points = max(1, (constitution + size) // 10)
        current_hit_points = int(state.get("current_hit_points") or 0)
        if not any(
            [
                current_hit_points < int(max_hit_points),
                state.get("heavy_wound_active"),
                state.get("is_unconscious"),
                state.get("is_dying"),
                state.get("death_confirmed"),
                state.get("rescue_window_open"),
            ]
        ):
            continue
        name = str(participant.get("display_name") or actor_id)
        flags = []
        if state.get("heavy_wound_active"):
            flags.append("重伤")
        if state.get("is_unconscious"):
            flags.append("昏迷")
        if state.get("is_dying"):
            flags.append("濒死")
        if state.get("is_stable"):
            flags.append("已稳定")
        if state.get("rescue_window_open"):
            flags.append("短时可救")
        if state.get("death_confirmed"):
            flags.append("已死亡")
        if state.get("death_confirmed"):
            action_toolbar = '<p class="meta-line">当前已确认死亡，不再提供进一步伤势裁定按钮。</p>'
        elif state.get("is_dying") or state.get("rescue_window_open"):
            action_toolbar = f"""
              <div class="inline-form-grid">
                <form method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/resolve">
                  <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                  <input type="hidden" name="resolution" value="{escape(KeeperWoundResolution.KEEP_RESCUE_WINDOW_OPEN.value)}" />
                  <button class="button-button ghost" type="submit">保留抢救窗口</button>
                </form>
                <form method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/resolve">
                  <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                  <input type="hidden" name="resolution" value="{escape(KeeperWoundResolution.STABILIZE_UNCONSCIOUS.value)}" />
                  <button class="button-button secondary" type="submit">判定为稳定昏迷</button>
                </form>
                <form method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/resolve">
                  <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                  <input type="hidden" name="resolution" value="{escape(KeeperWoundResolution.CONFIRM_DEATH.value)}" />
                  <button class="button-button danger" type="submit">确认死亡</button>
                </form>
              </div>
            """
        elif state.get("is_unconscious") and not state.get("is_stable"):
            action_toolbar = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/resolve">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="resolution" value="{escape(KeeperWoundResolution.STABILIZE_UNCONSCIOUS.value)}" />
                <button class="button-button secondary" type="submit">判定为稳定昏迷</button>
              </form>
            """
        else:
            action_toolbar = '<p class="meta-line">当前无需危急伤势裁定；可由 Keeper 确认休养时间并记录恢复。</p>'
        caregiver_options = [
            (candidate_id, candidate)
            for candidate_id, candidate in participant_by_id.items()
            if int((((candidate.get("character") or {}).get("skills") or {}).get("医学") or 0)) > 0
        ]
        caregiver_option_html = '<option value="">无额外医学照护</option>' + "".join(
            f'<option value="{escape(candidate_id)}">{escape(str(candidate.get("display_name") or candidate_id))}（医学 {escape(str(((candidate.get("character") or {}).get("skills") or {}).get("医学")))})</option>'
            for candidate_id, candidate in caregiver_options
        )
        recovery_blocked = (
            state.get("death_confirmed")
            or state.get("is_dying")
            or state.get("rescue_window_open")
            or (state.get("is_unconscious") and not state.get("is_stable"))
        )
        if recovery_blocked_reason is not None:
            recovery_form = f'<p class="meta-line">恢复暂不可用：{escape(recovery_blocked_reason)}</p>'
        elif recovery_blocked:
            recovery_form = '<p class="meta-line">请先完成急救与危急伤势裁定，再记录长期恢复。</p>'
        elif current_hit_points >= int(max_hit_points):
            recovery_form = '<p class="meta-line">当前 HP 已满，无需记录恢复。</p>'
        elif state.get("heavy_wound_active"):
            recovery_form = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/recover">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <input type="hidden" name="elapsed_days" value="7" />
                <label>休养环境
                  <select name="rest_quality">
                    <option value="standard">一般休养</option>
                    <option value="good">良好休养（奖励骰）</option>
                    <option value="poor">恶劣休养（惩罚骰）</option>
                  </select>
                </label>
                <label>医学照护
                  <select name="medical_caregiver_actor_id">{caregiver_option_html}</select>
                </label>
                <label class="checkbox-row"><input type="checkbox" name="elapsed_interval_confirmed" value="true" required /> Keeper 确认游戏内已完整经过 7 天</label>
                <button class="button-button secondary" type="submit">进行每周重伤恢复检定</button>
              </form>
            """
        else:
            recovery_form = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/recover">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <input type="hidden" name="rest_quality" value="standard" />
                <label>已经过的休养天数
                  <input type="number" name="elapsed_days" value="1" min="1" max="30" required />
                </label>
                <label class="checkbox-row"><input type="checkbox" name="elapsed_interval_confirmed" value="true" required /> Keeper 确认上述游戏内时间已经经过</label>
                <button class="button-button secondary" type="submit">记录普通伤势恢复</button>
              </form>
            """
        latest_recovery = (state.get("wound_recovery_history") or [])[-1:]
        latest_recovery_html = ""
        if latest_recovery:
            recovery = latest_recovery[0]
            latest_recovery_html = (
                '<p class="meta-line">最近恢复：'
                f'{escape(str(recovery.get("elapsed_days") or "—"))} 天 · '
                f'+{escape(str(recovery.get("hp_recovered") or 0))} HP · '
                f'{escape(str(recovery.get("hp_before") or 0))} → {escape(str(recovery.get("hp_after") or 0))}</p>'
            )
        rows.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(name)}</h3>
                <span class="tag danger">{escape(str(state.get('current_hit_points', '—')))} HP</span>
              </div>
              <p>{escape(' / '.join(flags) or '一般伤势')}</p>
              <p class="meta-line">HP {escape(str(current_hit_points))} / {escape(str(max_hit_points))}</p>
              {latest_recovery_html}
              {action_toolbar}
              <div class="divider"></div>
              <h4>Keeper 监督的伤势恢复</h4>
              <p class="meta-line">规则锚点：COC7 核心规则书 v1.2.1 · p96；人物卡伤势与恢复栏。</p>
              {recovery_form}
              <div class="toolbar">
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#wound-follow-up">旧版伤势 follow-up</a>
              </div>
            </article>
            """
        )
    return "".join(rows) if rows else '<p class="empty">当前没有需要 KP 处理的伤势 follow-up。</p>'


def _keeper_wound_recovery_blocker(snapshot: dict[str, Any]) -> str | None:
    if str(snapshot.get("status") or "") not in {"active", "paused"}:
        return "只有进行中或已暂停的会话可记录恢复"
    combat_context = snapshot.get("combat_context") or {}
    if combat_context.get("status") == "active":
        return "当前战斗尚未结束"
    chase_context = snapshot.get("chase_context") or {}
    if chase_context.get("status") in {"active", "awaiting_keeper_resolution"}:
        return "当前追逐尚未结束"
    if any(
        isinstance(state, dict) and state.get("pending_damage_context") is not None
        for state in (snapshot.get("character_states") or {}).values()
    ):
        return "仍有待结算伤害"
    return None


def _world_time_state(payload: dict[str, Any]) -> dict[str, Any]:
    canonical = payload.get("canonical_state") or payload.get("canonical_projection") or {}
    world_time = canonical.get("world_time_state") or {}
    return world_time if isinstance(world_time, dict) else {}


def _world_time_label(world_time: dict[str, Any]) -> str:
    if not world_time.get("clock_configured"):
        return "尚未设置"
    return format_world_time(
        game_day=int(world_time.get("game_day") or 1),
        minute_of_day=int(world_time.get("minute_of_day") or 0),
    )


def _render_keeper_world_time_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    world_time = _world_time_state(snapshot)
    blocked_reason = _keeper_wound_recovery_blocker(snapshot)
    configured = bool(world_time.get("clock_configured"))
    current_label = _world_time_label(world_time)
    total_elapsed = int(world_time.get("elapsed_minutes_total") or 0)
    last_reason = str(world_time.get("last_advance_reason") or "尚无推进说明")
    if blocked_reason is not None:
        form_html = f'<p class="meta-line">时钟暂不可操作：{escape(blocked_reason)}</p>'
    elif not configured:
        form_html = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/world-time/initialize">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <div class="field-grid compact">
              <label>游戏日<input type="number" name="game_day" value="1" min="1" max="9999" required /></label>
              <label>小时<input type="number" name="hour" value="8" min="0" max="23" required /></label>
              <label>分钟<input type="number" name="minute" value="0" min="0" max="59" required /></label>
            </div>
            <label>公开场景说明（会展示给全桌）<input type="text" name="reason" value="开场时间" maxlength="200" required /></label>
            <label class="checkbox-row"><input type="checkbox" name="time_position_confirmed" value="true" required /> Keeper 确认这是当前游戏内日期与时间</label>
            <button class="button-button secondary" type="submit">设置游戏内时钟</button>
          </form>
        """
    else:
        form_html = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/world-time/advance">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <div class="field-grid compact">
              <label>经过小时<input type="number" name="elapsed_hours" value="1" min="0" max="168" required /></label>
              <label>额外分钟<input type="number" name="elapsed_minutes_remainder" value="0" min="0" max="59" required /></label>
            </div>
            <label>公开场景说明（会展示给全桌）<input type="text" name="reason" value="调查与移动" maxlength="200" required /></label>
            <label class="checkbox-row"><input type="checkbox" name="elapsed_interval_confirmed" value="true" required /> Keeper 确认上述游戏内时间已经经过</label>
            <button class="button-button secondary" type="submit">推进游戏内时间</button>
          </form>
        """
    return f"""
      <article id="keeper-world-time" class="list-card">
        <div class="list-head"><h3>游戏内时钟</h3><span class="tag">{escape(current_label)}</span></div>
        <p class="meta-line">累计经过：{escape(format_elapsed_minutes(total_elapsed))} · 最近公开说明：{escape(last_reason)}</p>
        <p class="helper">时钟只在 Keeper 明确确认后推进；公开说明会展示给全桌，请勿填写 Keeper-only 真相。时钟不会自动切换场景，也不会自动修改 HP、MP、SAN、Luck 或状态。</p>
        {form_html}
      </article>
    """


def _render_keeper_scene_transition_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    current_scene = snapshot.get("current_scene") or {}
    current_scene_id = str(current_scene.get("scene_id") or "")
    scenario = snapshot.get("scenario") or {}
    canonical = snapshot.get("canonical_state") or {}
    gate_runtime = canonical.get("scene_gate_runtime") or {}
    blocked_reason = _keeper_wound_recovery_blocker(snapshot)
    participant_by_id = _participant_map(snapshot.get("participants") or [])
    turn_status = snapshot.get("player_turn_status") or {}
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    pending_action_controls: list[str] = []
    for action in turn_status.get("pending_actions") or []:
        if not isinstance(action, dict) or action.get("visibility_scope") != "public":
            continue
        action_id = str(action.get("action_id") or "")
        actor_id = str(action.get("actor_id") or "")
        if not action_id or not actor_id:
            continue
        participant = participant_by_id.get(actor_id) or {}
        display_name = str(participant.get("display_name") or actor_id)
        draft_pending = action_id in pending_draft_source_ids
        disabled = " disabled" if draft_pending else ""
        helper = (
            "已有待审 AI 草稿，必须先处理草稿。"
            if draft_pending
            else "勾选后，本次切换会同时裁定这条移动声明。"
        )
        field_name = PLAYER_TURN_RESOLUTION_FIELD_PREFIX + action_id
        pending_action_controls.append(
            f"""
            <label class="checkbox-row keeper-pending-travel-declaration">
              <input type="checkbox" name="{escape(field_name, quote=True)}" value="true"{disabled} />
              <span><strong>{escape(display_name)}</strong>：{escape(_excerpt(action.get('text'), limit=180))}<span class="helper">{escape(helper)}</span></span>
            </label>
            """
        )
    pending_actions_html = (
        "<fieldset><legend>绑定待裁定移动声明（可选，最多 4 条）</legend>"
        + "".join(pending_action_controls)
        + "</fieldset>"
        if pending_action_controls
        else '<p class="helper">当前没有可绑定的公开调查员声明；仍可由 Keeper 独立切换场景。</p>'
    )
    options: list[str] = []
    for scene in scenario.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("scene_id") or "")
        if not scene_id or scene_id == current_scene_id:
            continue
        gate = gate_runtime.get(scene_id) or {}
        gate_status = str(
            gate.get("status")
            or ("available" if scene.get("revealed") else "locked")
        )
        status_label = "可进入" if gate_status == "available" else "已锁定 · 需要 Keeper override"
        visibility_scope = str(scene.get("visibility_scope") or "public")
        privacy_label = "" if visibility_scope == "public" else " · 私密场景需公开 framing"
        label = f"{scene.get('title') or scene_id} · {status_label}{privacy_label}"
        options.append(
            f'<option value="{escape(scene_id)}">{escape(label)}</option>'
        )

    if blocked_reason is not None:
        form_html = f'<p class="meta-line">场景暂不可切换：{escape(blocked_reason)}</p>'
    elif not options:
        form_html = '<p class="empty">当前模组没有其他可切换的已登记场景。</p>'
    else:
        form_html = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/scene-transition">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            {pending_actions_html}
            <label>目标场景
              <select name="target_scene_id" required>{''.join(options)}</select>
            </label>
            <label>公开标题（私密场景必填）<input type="text" name="public_title" maxlength="120" placeholder="全桌可见的地点名称" /></label>
            <label>公开描述（私密场景必填）<textarea name="public_summary" maxlength="600" rows="3" placeholder="只写调查员此刻可见、可听、可感知的内容"></textarea></label>
            <label>公开切换说明（会展示给全桌）<input type="text" name="reason" value="调查员前往新的调查地点" maxlength="200" required /></label>
            <label class="checkbox-row"><input type="checkbox" name="transition_confirmed" value="true" required /> Keeper 确认立即切换当前场景</label>
            <label class="checkbox-row"><input type="checkbox" name="keeper_override_confirmed" value="true" /> 我明确确认 override 尚未开放的模组场景门槛</label>
            <button class="button-button secondary" type="submit">切换当前场景</button>
          </form>
        """
    return f"""
      <article id="keeper-scene-transition" class="list-card">
        <div class="list-head"><h3>场景切换</h3><span class="tag">{escape(str(current_scene.get('title') or '未知场景'))}</span></div>
        <p class="helper">由 Keeper 明确确认 authored scene transition。公开说明与 framing 会展示给所有调查员，严禁填写 Keeper-only 真相。</p>
        <p class="meta-line">只有显式勾选的移动声明才会被裁定；不会自动推进游戏内时间、公开线索、调用 AI、修改角色数值或绕过人工审查。锁定场景只能通过单独勾选 override 进入。</p>
        {form_html}
      </article>
    """


def _render_keeper_group_skill_check_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    push_check_workflow: dict[str, list[dict[str, Any]]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    participant_by_id = _participant_map(snapshot.get("participants") or [])
    turn_status = snapshot.get("player_turn_status") or {}
    pending_action_by_id = {
        str(action.get("action_id") or ""): action
        for action in turn_status.get("pending_actions") or []
        if isinstance(action, dict) and action.get("action_id")
    }
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    open_push_receipt_ids = {
        str((item.get("receipt") or {}).get("action_id") or "")
        for item in (
            *(push_check_workflow.get("pending_requests") or []),
            *(push_check_workflow.get("pending_authorizations") or []),
        )
        if isinstance(item, dict)
    }

    receipt_controls: list[str] = []
    eligible_count = 0
    for receipt in turn_status.get("rule_check_receipts") or []:
        if not isinstance(receipt, dict):
            continue
        structured = receipt.get("structured_action") or {}
        if not isinstance(structured, dict) or structured.get("check_kind") != "skill":
            continue
        source_action_id = str(structured.get("source_player_action_id") or "")
        source_action = pending_action_by_id.get(source_action_id)
        if source_action is None or source_action.get("visibility_scope") != "public":
            continue
        actor_id = str(source_action.get("actor_id") or "")
        actor_name = str(
            (participant_by_id.get(actor_id) or {}).get("display_name") or actor_id
        )
        receipt_action_id = str(receipt.get("action_id") or "")
        if not receipt_action_id:
            continue
        base_receipt_action_id = str(
            structured.get("rule_check_receipt_action_id") or receipt_action_id
        )
        disabled_reason = ""
        if source_action_id in pending_draft_source_ids:
            disabled_reason = "已有待审 AI 草稿，必须先处理草稿。"
        elif base_receipt_action_id in open_push_receipt_ids:
            disabled_reason = "孤注一掷流程尚未结束，必须先得到最终回执。"
        else:
            eligible_count += 1
        effective_total, effective_outcome = _effective_rule_check_display(structured)
        check_label = str(structured.get("check_label") or "技能")
        check_summary = (
            f"{check_label} {effective_total}/"
            f"{structured.get('target_value') or '—'} · "
            f"{_roll_outcome_label(effective_outcome)}"
        )
        field_name = GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX + receipt_action_id
        disabled = " disabled" if disabled_reason else ""
        tag = (
            '<span class="tag warn">暂不可选</span>'
            if disabled_reason
            else '<span class="tag">最终有效回执</span>'
        )
        helper = disabled_reason or "选择后，这份回执会参与同一目标的多人聚合。"
        receipt_controls.append(
            f"""
            <label class="checkbox-row keeper-group-skill-check-receipt">
              <input type="checkbox" name="{escape(field_name, quote=True)}" value="true"{disabled} />
              <span><strong>{escape(actor_name)} · {escape(check_summary)}</strong> {tag}<br />{escape(_excerpt(source_action.get('text'), limit=180))}<span class="helper">{escape(helper)}</span></span>
            </label>
            """
        )

    receipts_html = "".join(receipt_controls)
    if session_status not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        form_html = '<p class="meta-line">只有进行中或已暂停的会话才能裁定多人检定。</p>'
    elif eligible_count < 2:
        form_html = (
            receipts_html
            + '<p class="empty">至少需要两名调查员各自完成一份公开技能检定，才能建立多人检定。</p>'
        )
    else:
        form_html = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/group-skill-check-resolution">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
            <fieldset><legend>选择 2–4 份同一技能的最终回执</legend>{receipts_html}</fieldset>
            <label>共同目标
              <input type="text" name="objective_label" maxlength="120" placeholder="例如：在档案库中找到失踪船员名册" required />
            </label>
            <label>规则聚合方式
              <select name="resolution_mode" required>
                <option value="{GroupSkillCheckResolutionMode.ANY_SUCCESS.value}">任一成功即可（研究、侦查、急救协作）</option>
                <option value="{GroupSkillCheckResolutionMode.ALL_SUCCEED.value}">所有人都须成功（全员潜行等）</option>
              </select>
            </label>
            <label>公开结果叙事
              <textarea name="result_narration" maxlength="600" rows="3" placeholder="只写全桌此刻可见的共同结果；失败时写清推进方式、时间、风险或信息代价。" required></textarea>
            </label>
            <label class="checkbox-row"><input type="checkbox" name="resolution_confirmed" value="true" required /> Keeper 确认所选回执属于同一目标与同一技能，并按该聚合方式关闭对应玩家声明</label>
            <button class="button-button secondary" type="submit">确认多人技能检定</button>
          </form>
        """
    if not receipt_controls:
        form_html = '<p class="empty">当前没有与公开调查员声明关联的最终技能回执。</p>'
    return f"""
      <article id="keeper-group-skill-check-resolution" class="list-card">
        <div class="list-head"><h3>多人技能检定</h3><span class="tag">Keeper 聚合裁定</span></div>
        <p>每名调查员先各自掷一次同一项确定性技能检定；Keeper 再根据共同目标选择“任一成功”或“全部成功”，不会额外重掷。</p>
        <p class="helper">规则锚点：{escape(COC7_GROUP_SKILL_CHECK_RULE_REFERENCE)}；{escape(COC7_GROUP_SKILL_CHECK_SHEET_REFERENCE)}；{escape(GROUP_SKILL_CHECK_HOUSE_RULE_REFERENCE)}。</p>
        <p class="meta-line">不会自动公开线索、推进时间、修改角色数值或调用 AI；属性合力与人体极限不在本控件中处理。失败结果仍需保留 fail-forward、明确代价或后续机会。</p>
        {form_html}
      </article>
    """


def _render_keeper_narration_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
        and str(participant.get("actor_id") or "") != operator_id
    ]
    participant_by_id = _participant_map(participants)
    turn_status = snapshot.get("player_turn_status") or {}
    pending_actions = [
        action
        for action in turn_status.get("pending_actions") or []
        if isinstance(action, dict)
    ]
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    receipt_by_source_id = {
        str(structured.get("source_player_action_id") or ""): receipt
        for receipt in turn_status.get("rule_check_receipts") or []
        if isinstance(receipt, dict)
        and isinstance(receipt.get("structured_action"), dict)
        and (
            structured := receipt.get("structured_action") or {}
        ).get("source_player_action_id")
    }
    pending_action_controls: list[str] = []
    for action in pending_actions:
        action_id = str(action.get("action_id") or "")
        actor_id = str(action.get("actor_id") or "")
        if not action_id or not actor_id:
            continue
        participant = participant_by_id.get(actor_id) or {}
        display_name = str(participant.get("display_name") or actor_id)
        receipt = receipt_by_source_id.get(action_id)
        receipt_copy = ""
        if receipt is not None:
            structured = receipt.get("structured_action") or {}
            effective_total, effective_outcome = _effective_rule_check_display(
                structured
            )
            receipt_copy = (
                '<span class="helper"><strong>确定性检定：</strong>'
                f"{escape(str(structured.get('check_label') or '检定'))} "
                f"{escape(str(effective_total))}/"
                f"{escape(str(structured.get('target_value') or '—'))} · "
                f"{escape(_roll_outcome_label(effective_outcome))}。"
                "检定数值不会被这段叙事改写。</span>"
            )
        draft_pending = action_id in pending_draft_source_ids
        disabled = " disabled" if draft_pending else ""
        draft_copy = (
            '<span class="helper">已有待审 AI 草稿；请先批准、编辑或退回，当前不可由人工叙事重复关闭。</span>'
            if draft_pending
            else '<span class="helper">勾选后，这段 Keeper 结果会关闭该声明并允许其进入下一轮。</span>'
        )
        field_name = PLAYER_TURN_RESOLUTION_FIELD_PREFIX + action_id
        pending_action_controls.append(
            f"""
            <label class="checkbox-row keeper-pending-declaration">
              <input type="checkbox" name="{escape(field_name, quote=True)}" value="true"{disabled} />
              <span><strong>{escape(display_name)}</strong>：{escape(_excerpt(action.get('text'), limit=220))}{receipt_copy}{draft_copy}</span>
            </label>
            """
        )
    pending_actions_html = (
        "<fieldset><legend>待裁定调查员声明（可选）</legend>"
        + "".join(pending_action_controls)
        + "</fieldset>"
        if pending_action_controls
        else '<p class="empty">当前没有待裁定的调查员声明；仍可记录独立场景叙事。</p>'
    )
    recipient_options = [
        '<option value="">选择私语目标（公开或 Keeper-only 时留空）</option>'
    ]
    for participant in participants:
        actor_id = str(participant.get("actor_id") or "")
        if not actor_id:
            continue
        display_name = str(participant.get("display_name") or actor_id)
        kind = str(participant.get("kind") or "human")
        recipient_options.append(
            f'<option value="{escape(actor_id)}">{escape(display_name)} · {escape(kind)}</option>'
        )

    if session_status not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        controls = '<p class="meta-line">只有进行中或已暂停的会话才能记录正式叙事。</p>'
    else:
        controls = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/narration">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            {pending_actions_html}
            <label>叙事可见范围
              <select name="visibility_scope" required>
                <option value="public">全桌公开</option>
                <option value="investigator_private">单名调查员私语</option>
                <option value="kp_only">仅 Keeper 可见</option>
              </select>
            </label>
            <label>私语目标
              <select name="recipient_actor_id">{''.join(recipient_options)}</select>
            </label>
            <label>Keeper 正式叙事
              <textarea name="narration_text" maxlength="2000" rows="5" placeholder="描述调查员此刻真正看到、听到或经历的结果；不要在公开叙事中填写 Keeper-only 真相。" required></textarea>
            </label>
            <label class="checkbox-row"><input type="checkbox" name="narration_confirmed" value="true" required /> 我确认这段文字现在就作为正式叙事写入本局历史</label>
            <button class="button-button secondary" type="submit">记录 Keeper 叙事</button>
          </form>
        """
    return f"""
      <article id="keeper-manual-narration" class="list-card">
        <div class="list-head"><h3>Keeper 正式叙事</h3><span class="tag">无 AI 也可继续</span></div>
        <p class="helper">这是人类 Keeper 直接确认的 authoritative narration，不经过 AI 草稿审查。可公开给全桌、私语一名调查员，或仅作为 Keeper 记录。</p>
        <p class="meta-line">这里只记录文字，不会自动推进场景或时钟，也不会修改线索、HP、MP、SAN、Luck、状态或 review。勾选声明只表示 Keeper 已裁定其叙事结果；需要数值变化时请使用对应规则控件。</p>
        <p class="meta-line">公开叙事可一次裁定多名调查员；私语只能裁定接收者自己的单条声明；Keeper-only 记录不能关闭玩家声明。</p>
        {controls}
      </article>
    """


def _render_keeper_clue_reveal_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    scenario = snapshot.get("scenario") or {}
    current_scene = snapshot.get("current_scene") or {}
    current_scene_id = str(current_scene.get("scene_id") or "")
    scene_titles_by_clue_id: dict[str, list[str]] = {}
    current_scene_clue_ids: set[str] = set()
    for scene in scenario.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("scene_id") or "")
        scene_title = str(scene.get("title") or scene_id or "未命名场景")
        for raw_clue_id in scene.get("linked_clue_ids") or []:
            clue_id = str(raw_clue_id or "")
            if not clue_id:
                continue
            scene_titles_by_clue_id.setdefault(clue_id, []).append(scene_title)
            if scene_id == current_scene_id:
                current_scene_clue_ids.add(clue_id)

    revealable_clues = [
        clue
        for clue in scenario.get("clues") or []
        if isinstance(clue, dict)
        and not (
            str(clue.get("status") or "") == "shared_with_party"
            and str(clue.get("visibility_scope") or "") == "public"
        )
    ]
    revealable_clues.sort(
        key=lambda clue: (
            str(clue.get("clue_id") or "") not in current_scene_clue_ids,
            not bool(clue.get("core_clue_flag")),
            str(clue.get("title") or clue.get("clue_id") or ""),
        )
    )
    status_labels = {
        "undiscovered": "尚未发现",
        "partially_understood": "部分理解",
        "discovered": "已发现但未全桌公开",
        "private_to_actor": "仅个别调查员可见",
    }
    cards: list[str] = []
    for clue in revealable_clues:
        clue_id = str(clue.get("clue_id") or "")
        if not clue_id:
            continue
        title = str(clue.get("title") or clue_id)
        clue_text = str(clue.get("text") or "尚未填写线索正文。")
        status_value = str(clue.get("status") or "undiscovered")
        scene_titles = scene_titles_by_clue_id.get(clue_id) or []
        scene_copy = "、".join(dict.fromkeys(scene_titles)) or "未绑定具体场景"
        badges = [
            '<span class="tag success">当前场景</span>'
            if clue_id in current_scene_clue_ids
            else '<span class="tag">其他场景</span>',
            f'<span class="tag">{escape(status_labels.get(status_value, status_value))}</span>',
        ]
        if clue.get("core_clue_flag"):
            badges.append('<span class="tag warn">核心线索 · fail-forward</span>')
        fail_forward_text = str(clue.get("fail_forward_text") or "").strip()
        alternate_paths = [
            str(path).strip()
            for path in clue.get("alternate_paths") or []
            if str(path).strip()
        ]
        guidance = ""
        if fail_forward_text or alternate_paths:
            alternate_html = "".join(
                f"<li>{escape(path)}</li>" for path in alternate_paths[:4]
            )
            guidance = f"""
              <details>
                <summary>查看 fail-forward 与替代发现路径</summary>
                {f'<p>{escape(fail_forward_text)}</p>' if fail_forward_text else ''}
                {f'<ul class="meta-list">{alternate_html}</ul>' if alternate_html else ''}
              </details>
            """
        if session_status == SessionStatus.COMPLETED.value:
            controls = '<p class="meta-line">本局已完成，不能再公开新线索。</p>'
        else:
            controls = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/reveal/clues/{escape(clue_id, quote=True)}">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <label class="checkbox-row">
                  <input type="checkbox" name="reveal_confirmed" value="true" required />
                  我确认立即把这条线索的标题和正文公开给全桌
                </label>
                <button class="button-button secondary" type="submit">确认公开线索</button>
              </form>
            """
        cards.append(
            f"""
            <article class="list-card keeper-clue-reveal-card" data-clue-id="{escape(clue_id, quote=True)}">
              <div class="list-head"><h4>{escape(title)}</h4><span>{''.join(badges)}</span></div>
              <p>{escape(clue_text)}</p>
              <p class="helper">关联场景：{escape(scene_copy)}</p>
              {guidance}
              {controls}
            </article>
            """
        )
    cards_html = (
        "".join(cards)
        if cards
        else '<p class="empty">当前没有待公开线索；已公开内容会出现在调查员的“你已知的信息”中。</p>'
    )
    return f"""
      <article id="keeper-clue-reveal-control" class="list-card">
        <div class="list-head"><h3>线索裁定与公开</h3><span class="tag">Keeper 明确确认</span></div>
        <p>检查当前场景相关线索，并在调查员确实获得信息后明确公开。核心线索提供 fail-forward 提示，不会因一次失败永久消失。</p>
        <p class="meta-line">公开会更新 authoritative clue state，并可能按模组规则完成 beat、解锁场景或加入 Keeper prompt；不会自动裁定玩家声明，也不会推进时钟、调用 AI 或修改未声明的角色数值。</p>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _clue_discovery_outcome_options(
    *,
    clue: dict[str, Any],
    check_succeeded: bool,
) -> str:
    labels = {
        ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY: "完整发现并公开给全桌",
        ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR: "完整发现，仅行动者可见",
        ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD: "部分信息 / fail-forward",
        ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION: "暂无新信息（线索仍保留）",
    }
    outcomes = [
        ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY,
        ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR,
    ]
    if clue.get("fail_forward_text") or clue.get("alternate_paths"):
        outcomes.append(ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD)
    if not (bool(clue.get("core_clue_flag")) and not check_succeeded):
        outcomes.append(ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION)
    return "".join(
        f'<option value="{escape(outcome.value, quote=True)}">'
        f"{escape(labels[outcome])}</option>"
        for outcome in outcomes
    )


def _clue_discovery_outcome_label(value: Any) -> str:
    normalized = str(value or "")
    labels = {
        ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY.value: "完整发现并公开给全桌",
        ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR.value: "完整发现，仅行动者可见",
        ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD.value: "部分信息 / fail-forward",
        ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION.value: "暂无新信息，线索仍保留",
    }
    label = labels.get(normalized, "未知裁定")
    return f"{label} · {normalized or '—'}"


def _clue_discovery_state_label(value: Any) -> str:
    normalized = str(value or "")
    labels = {
        "undiscovered": "尚未发现",
        "partially_understood": "部分理解",
        "discovered": "已发现但未全桌公开",
        "private_to_actor": "仅行动者可见",
        "shared_with_party": "已与全桌共享",
    }
    label = labels.get(normalized, "未改变")
    return f"{label} · {normalized or '—'}"


def _render_keeper_clue_discovery_resolution_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    push_check_workflow: dict[str, list[dict[str, Any]]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    turn_status = snapshot.get("player_turn_status") or {}
    pending_action_by_id = {
        str(action.get("action_id") or ""): action
        for action in turn_status.get("pending_actions") or []
        if isinstance(action, dict) and action.get("action_id")
    }
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    open_push_receipt_ids = {
        str((item.get("receipt") or {}).get("action_id") or "")
        for item in (
            *(push_check_workflow.get("pending_requests") or []),
            *(push_check_workflow.get("pending_authorizations") or []),
        )
        if isinstance(item, dict)
    }
    scenario = snapshot.get("scenario") or {}
    current_scene_id = str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    current_scene_clue_ids = {
        str(clue_id)
        for scene in scenario.get("scenes") or []
        if isinstance(scene, dict) and str(scene.get("scene_id") or "") == current_scene_id
        for clue_id in scene.get("linked_clue_ids") or []
        if str(clue_id)
    }
    eligible_clues = [
        clue
        for clue in scenario.get("clues") or []
        if isinstance(clue, dict)
        and str(clue.get("clue_id") or "") in current_scene_clue_ids
        and str(clue.get("status") or "undiscovered") == "undiscovered"
    ]
    eligible_clues.sort(
        key=lambda clue: (
            not bool(clue.get("core_clue_flag")),
            str(clue.get("title") or clue.get("clue_id") or ""),
        )
    )

    cards: list[str] = []
    for receipt in turn_status.get("rule_check_receipts") or []:
        if not isinstance(receipt, dict):
            continue
        structured = receipt.get("structured_action") or {}
        if not isinstance(structured, dict) or structured.get("check_kind") not in {
            "skill",
            "attribute",
        }:
            continue
        source_action_id = str(structured.get("source_player_action_id") or "")
        source_action = pending_action_by_id.get(source_action_id)
        if (
            source_action is None
            or source_action.get("visibility_scope") != "public"
            or source_action_id in pending_draft_source_ids
        ):
            continue
        actor_id = str(source_action.get("actor_id") or "")
        actor_name = str(
            (participant_by_id.get(actor_id) or {}).get("display_name") or actor_id
        )
        receipt_action_id = str(receipt.get("action_id") or "")
        base_receipt_action_id = str(
            structured.get("rule_check_receipt_action_id") or receipt_action_id
        )
        check_label = str(structured.get("check_label") or "检定")
        effective_total, effective_outcome = _effective_rule_check_display(structured)
        check_succeeded = bool(structured.get("success"))
        check_summary = (
            f"{check_label} {effective_total}/"
            f"{structured.get('target_value') or '—'} · "
            f"{_roll_outcome_label(effective_outcome)}"
        )
        if base_receipt_action_id in open_push_receipt_ids:
            cards.append(
                f"""
                <article class="list-card keeper-clue-discovery-card">
                  <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag warn">孤注一掷待处理</span></div>
                  <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
                  <p class="helper">先完成或取消该检定的孤注一掷请求；最终规则结果确定前不能裁定线索。</p>
                </article>
                """
            )
            continue

        target_forms: list[str] = []
        for clue in eligible_clues:
            clue_id = str(clue.get("clue_id") or "")
            clue_title = str(clue.get("title") or clue_id)
            clue_text = str(clue.get("text") or "尚未填写线索正文。")
            is_core = bool(clue.get("core_clue_flag"))
            fail_forward_text = str(clue.get("fail_forward_text") or "").strip()
            alternate_paths = [
                str(path).strip()
                for path in clue.get("alternate_paths") or []
                if str(path).strip()
            ]
            badges = (
                '<span class="tag warn">核心线索 · fail-forward</span>'
                if is_core
                else '<span class="tag">可选线索</span>'
            )
            if is_core and not check_succeeded:
                badges += '<span class="tag warn">失败不能彻底锁死</span>'
            guidance_items = "".join(
                f"<li>{escape(path)}</li>" for path in alternate_paths[:4]
            )
            guidance = (
                f"""
                <details>
                  <summary>查看 fail-forward 与替代路径</summary>
                  {f'<p>{escape(fail_forward_text)}</p>' if fail_forward_text else ''}
                  {f'<ul class="meta-list">{guidance_items}</ul>' if guidance_items else ''}
                </details>
                """
                if fail_forward_text or guidance_items
                else ""
            )
            target_forms.append(
                f"""
                <form class="form-stack keeper-clue-discovery-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/clues/{escape(clue_id, quote=True)}/discovery-resolution">
                  <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                  <input type="hidden" name="source_player_action_id" value="{escape(source_action_id, quote=True)}" />
                  <input type="hidden" name="rule_check_receipt_action_id" value="{escape(receipt_action_id, quote=True)}" />
                  <div class="list-head"><h5>候选线索：{escape(clue_title)}</h5><span>{badges}</span></div>
                  <p>{escape(clue_text)}</p>
                  {guidance}
                  <label>Keeper 线索裁定
                    <select name="outcome" required>{_clue_discovery_outcome_options(clue=clue, check_succeeded=check_succeeded)}</select>
                  </label>
                  <label>本次可见结果叙事
                    <textarea name="result_narration" maxlength="600" rows="3" placeholder="只写调查员此刻真正获得或观察到的信息；部分 fail-forward 不要复制完整隐藏线索正文。" required></textarea>
                  </label>
                  <label class="checkbox-row"><input type="checkbox" name="resolution_confirmed" value="true" required /> Keeper 确认结合最终检定回执裁定这条线索，并关闭该玩家声明</label>
                  <button class="button-button secondary" type="submit">确认线索发现裁定</button>
                </form>
                """
            )
        target_html = (
            "".join(target_forms)
            if target_forms
            else '<p class="empty">当前场景没有尚未发现的关联线索；可使用 Keeper 正式叙事关闭行动。</p>'
        )
        cards.append(
            f"""
            <article class="list-card keeper-clue-discovery-card" data-source-action-id="{escape(source_action_id, quote=True)}">
              <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag">最终有效回执</span></div>
              <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
              <p class="helper">检定决定信息质量与代价，不会自动公开线索。核心线索失败时必须保留部分信息或替代路径。</p>
              <div class="card-list">{target_html}</div>
            </article>
            """
        )

    if session_status not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        cards_html = '<p class="meta-line">只有进行中或已暂停的会话才能裁定调查结果。</p>'
    else:
        cards_html = "".join(cards) or (
            '<p class="empty">当前没有可绑定线索的公开技能或属性检定。调查员可先声明搜查、查阅、观察或其他调查行动并完成检定。</p>'
        )
    return f"""
      <article id="keeper-clue-discovery-resolution" class="list-card">
        <div class="list-head"><h3>调查行动与线索裁定</h3><span class="tag">Keeper 明确确认</span></div>
        <p>把公开调查声明、最终确定性检定回执与当前场景的一条线索绑定，一次记录公开、私密、部分 fail-forward 或暂无新信息的结果。</p>
        <p class="helper">规则锚点：{escape(COC7_CLUE_DISCOVERY_RULE_REFERENCE)}；{escape(COC7_CLUE_DISCOVERY_SHEET_REFERENCE)}；{escape(CLUE_DISCOVERY_HOUSE_RULE_REFERENCE)}。</p>
        <p class="meta-line">不会调用 AI、推进游戏内时钟或修改角色数值；完整发现可能按模组确定性规则完成 beat 或解锁后续场景。部分 fail-forward 只公开 Keeper 填写的安全叙事，不泄漏完整隐藏线索正文。</p>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _npc_social_outcome_options(mode: NpcSocialCheckMode) -> str:
    labels = {
        NpcSocialOutcomeKind.NO_CHANGE: "不改变态度 / 仅记录反应",
        NpcSocialOutcomeKind.LIMITED_COOPERATION: "有限配合",
        NpcSocialOutcomeKind.OPPORTUNITY_OPENED: "打开机会",
        NpcSocialOutcomeKind.REFUSED: "拒绝",
        NpcSocialOutcomeKind.BACKFIRED: "反感或恶化",
        NpcSocialOutcomeKind.INSIGHT_OBTAINED: "获得洞察",
    }
    outcomes = (
        (
            NpcSocialOutcomeKind.NO_CHANGE,
            NpcSocialOutcomeKind.INSIGHT_OBTAINED,
        )
        if mode == NpcSocialCheckMode.INSIGHT
        else (
            NpcSocialOutcomeKind.NO_CHANGE,
            NpcSocialOutcomeKind.LIMITED_COOPERATION,
            NpcSocialOutcomeKind.OPPORTUNITY_OPENED,
            NpcSocialOutcomeKind.REFUSED,
            NpcSocialOutcomeKind.BACKFIRED,
        )
    )
    return "".join(
        f'<option value="{escape(outcome.value, quote=True)}">'
        f"{escape(labels[outcome])}</option>"
        for outcome in outcomes
    )


def _render_keeper_npc_social_resolution_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    push_check_workflow: dict[str, list[dict[str, Any]]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    turn_status = snapshot.get("player_turn_status") or {}
    pending_action_by_id = {
        str(action.get("action_id") or ""): action
        for action in turn_status.get("pending_actions") or []
        if isinstance(action, dict) and action.get("action_id")
    }
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    open_push_receipt_ids = {
        str((item.get("receipt") or {}).get("action_id") or "")
        for item in (
            *(push_check_workflow.get("pending_requests") or []),
            *(push_check_workflow.get("pending_authorizations") or []),
        )
        if isinstance(item, dict)
    }
    scenario = snapshot.get("scenario") or {}
    current_scene_id = str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    runtime_by_id = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    eligible_npcs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for npc in scenario.get("npcs") or []:
        if not isinstance(npc, dict):
            continue
        npc_id = str(npc.get("npc_id") or "")
        runtime = runtime_by_id.get(npc_id) or {}
        if (
            npc_id
            and bool(runtime.get("known_to_investigators"))
            and bool(runtime.get("present_in_scene"))
            and str(runtime.get("active_scene_id") or "") == current_scene_id
        ):
            eligible_npcs.append((npc, runtime))

    cards: list[str] = []
    for receipt in turn_status.get("rule_check_receipts") or []:
        if not isinstance(receipt, dict):
            continue
        structured = receipt.get("structured_action") or {}
        if not isinstance(structured, dict) or structured.get("check_kind") != "skill":
            continue
        check_label = str(structured.get("check_label") or "").strip()
        check_mode = classify_npc_social_skill(check_label)
        if check_mode is None:
            continue
        source_action_id = str(structured.get("source_player_action_id") or "")
        source_action = pending_action_by_id.get(source_action_id)
        if (
            source_action is None
            or source_action.get("visibility_scope") != "public"
            or source_action_id in pending_draft_source_ids
        ):
            continue
        actor_id = str(source_action.get("actor_id") or "")
        actor_name = str(
            (participant_by_id.get(actor_id) or {}).get("display_name") or actor_id
        )
        receipt_action_id = str(receipt.get("action_id") or "")
        base_receipt_action_id = str(
            structured.get("rule_check_receipt_action_id") or receipt_action_id
        )
        effective_total, effective_outcome = _effective_rule_check_display(structured)
        check_summary = (
            f"{check_label} {effective_total}/"
            f"{structured.get('target_value') or '—'} · "
            f"{_roll_outcome_label(effective_outcome)}"
        )
        if base_receipt_action_id in open_push_receipt_ids:
            cards.append(
                f"""
                <article class="list-card keeper-npc-social-card">
                  <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag warn">孤注一掷待处理</span></div>
                  <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
                  <p class="helper">先完成或取消该检定的孤注一掷请求；在最终规则结果确定前不能裁定 NPC 反应。</p>
                </article>
                """
            )
            continue
        target_forms: list[str] = []
        for npc, runtime in eligible_npcs:
            npc_id = str(npc.get("npc_id") or "")
            npc_name = str(npc.get("name") or npc_id)
            stance = str(runtime.get("stance") or npc.get("initial_attitude") or "neutral")
            if check_mode == NpcSocialCheckMode.INSIGHT:
                stance_control = (
                    f'<input type="hidden" name="stance" value="{escape(stance, quote=True)}" />'
                    f'<p class="helper">心理学只记录洞察；NPC 态度保持为 <strong>{escape(stance)}</strong>。</p>'
                )
                mode_copy = "洞察"
            else:
                stance_control = f"""
                  <label>裁定后的公开态度 / stance
                    <input type="text" name="stance" value="{escape(stance, quote=True)}" maxlength="120" required />
                  </label>
                """
                mode_copy = "社交影响"
            target_forms.append(
                f"""
                <form class="form-stack keeper-npc-social-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id, quote=True)}/social-resolution">
                  <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                  <input type="hidden" name="source_player_action_id" value="{escape(source_action_id, quote=True)}" />
                  <input type="hidden" name="rule_check_receipt_action_id" value="{escape(receipt_action_id, quote=True)}" />
                  <div class="list-head"><h5>目标：{escape(npc_name)}</h5><span class="tag">{escape(mode_copy)}</span></div>
                  <label>Keeper 裁定
                    <select name="outcome" required>{_npc_social_outcome_options(check_mode)}</select>
                  </label>
                  {stance_control}
                  <label>公开反应（全桌可见）
                    <textarea name="public_response" maxlength="600" rows="3" placeholder="只写 NPC 此刻可见、可听的回应；不要写动机、秘密或私密标签。" required></textarea>
                  </label>
                  <label class="checkbox-row"><input type="checkbox" name="resolution_confirmed" value="true" required /> Keeper 确认结合最终检定回执裁定 NPC 反应，并关闭这条玩家声明</label>
                  <button class="button-button secondary" type="submit">确认 NPC 社交裁定</button>
                </form>
                """
            )
        target_html = (
            "".join(target_forms)
            if target_forms
            else '<p class="empty">当前没有已公开且在本场景的 NPC；请先在“NPC 状态与在场”中登记。</p>'
        )
        cards.append(
            f"""
            <article class="list-card keeper-npc-social-card" data-source-action-id="{escape(source_action_id, quote=True)}">
              <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag">最终有效回执</span></div>
              <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
              <p class="helper">骰点是 Keeper 裁定的证据，不会自动改变 NPC；即使成功，NPC 的动机、边界与可提供内容仍由 Keeper 决定。</p>
              <div class="card-list">{target_html}</div>
            </article>
            """
        )

    if session_status not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        cards_html = '<p class="meta-line">只有进行中或已暂停的会话才能裁定 NPC 互动。</p>'
    else:
        cards_html = "".join(cards) or (
            '<p class="empty">当前没有可裁定的公开社交声明。调查员先声明行动并完成取悦、话术、恐吓、说服或心理学检定后，这里会出现最终回执。</p>'
        )
    return f"""
      <article id="keeper-npc-social-resolution" class="list-card">
        <div class="list-head"><h3>NPC 社交裁定</h3><span class="tag">Keeper 明确确认</span></div>
        <p>把调查员的公开声明、确定性技能回执与一个当前在场 NPC 绑定，由 Keeper 决定对方如何回应以及态度是否变化。</p>
        <p class="helper">规则锚点：{escape(COC7_NPC_SOCIAL_RULE_REFERENCE)}；{escape(COC7_NPC_SOCIAL_SHEET_REFERENCE)}；{escape(NPC_SOCIAL_HOUSE_RULE_REFERENCE)}。</p>
        <p class="meta-line">取悦（魅惑）、话术、恐吓和说服可影响合作或机会，但不抹除 NPC 动机与边界；心理学只提供洞察。不会自动公开线索、切换场景、推进时间、调用 AI 或修改角色数值。</p>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _render_keeper_npc_state_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    scenario = snapshot.get("scenario") or {}
    current_scene = snapshot.get("current_scene") or {}
    current_scene_id = str(current_scene.get("scene_id") or "")
    canonical = snapshot.get("canonical_state") or {}
    runtime_by_id = canonical.get("npc_runtime") or {}
    cards: list[str] = []
    for npc in scenario.get("npcs") or []:
        if not isinstance(npc, dict):
            continue
        npc_id = str(npc.get("npc_id") or "")
        if not npc_id:
            continue
        name = str(npc.get("name") or npc_id)
        role = str(npc.get("role") or "身份尚未标注")
        runtime = runtime_by_id.get(npc_id) or {}
        stance = str(
            runtime.get("stance")
            or npc.get("initial_attitude")
            or "neutral"
        )
        known = bool(runtime.get("known_to_investigators"))
        present = bool(runtime.get("present_in_scene")) and (
            not runtime.get("active_scene_id")
            or str(runtime.get("active_scene_id")) == current_scene_id
        )
        visibility_badge = (
            '<span class="tag success">调查员已知</span>'
            if known
            else '<span class="tag warn">仅 Keeper 可见</span>'
        )
        presence_badge = (
            '<span class="tag success">当前场景在场</span>'
            if present
            else '<span class="tag">当前场景不在场</span>'
        )
        keeper_note_count = sum(
            1
            for note in npc.get("keeper_notes") or []
            if str(note).strip()
        )
        if session_status not in {
            SessionStatus.ACTIVE.value,
            SessionStatus.PAUSED.value,
        }:
            controls = '<p class="meta-line">只有进行中或已暂停的会话才能更新 NPC 状态。</p>'
        else:
            known_control = (
                """
                <input type="hidden" name="known_to_investigators" value="true" />
                <label class="checkbox-row"><input type="checkbox" checked disabled /> 已向调查员公开（公开后不可直接重新隐藏）</label>
                """
                if known
                else """
                <label class="checkbox-row"><input type="checkbox" name="known_to_investigators" value="true" /> 本次将 NPC 身份与公开状态告知调查员</label>
                """
            )
            controls = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id, quote=True)}/state">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <label>当前态度 / stance
                  <input type="text" name="stance" value="{escape(stance, quote=True)}" maxlength="120" required />
                </label>
                {known_control}
                <label class="checkbox-row"><input type="checkbox" name="present_in_current_scene" value="true" {'checked' if present else ''} /> 当前场景在场</label>
                <label>公开安全说明（公开或更新已知 NPC 时必填）
                  <textarea name="public_note" maxlength="300" rows="2" placeholder="只写调查员此刻可感知的态度、言行或位置；不要写 Keeper-only 动机。" {'required' if known else ''}></textarea>
                </label>
                <label class="checkbox-row"><input type="checkbox" name="update_confirmed" value="true" required /> Keeper 确认按上述状态更新该 NPC</label>
                <button class="button-button secondary" type="submit">确认 NPC 状态</button>
              </form>
            """
        cards.append(
            f"""
            <article class="list-card keeper-npc-state-card" data-npc-id="{escape(npc_id, quote=True)}">
              <div class="list-head"><h4>{escape(name)}</h4><span>{visibility_badge}{presence_badge}</span></div>
              <p>{escape(role)} · 当前态度：<strong>{escape(stance)}</strong></p>
              <p class="meta-line">已登记私密备注：{escape(str(keeper_note_count))} 条。默认工作区不嵌入原始 Keeper-only 正文。</p>
              {controls}
            </article>
            """
        )
    cards_html = "".join(cards) or '<p class="empty">当前模组没有登记 NPC。</p>'
    return f"""
      <article id="keeper-npc-state-control" class="list-card">
        <div class="list-head"><h3>NPC 状态与在场</h3><span class="tag">Keeper 明确确认</span></div>
        <p>记录 NPC 当前态度、调查员是否已经认识该 NPC，以及其是否在当前场景。公开状态只输出姓名、角色、态度、在场状态和 Keeper 填写的公开安全说明。</p>
        <p class="helper">规则锚点：COC7th核心规则书v1.2.1.pdf 的社交技能与 Keeper 裁定；COC七版规则空白卡.xlsx 的技能字段；house_rules.md 10.1-10.3 的 NPC 动机与边界一致性。</p>
        <p class="meta-line">这个状态记录不会替代魅惑、话术、恐吓、说服、心理学检定或 Keeper 裁定，也不会调用 AI、推进时钟、公开线索或修改角色数值。已公开 NPC 如需撤回，必须回滚到公开前版本。</p>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _render_magic_point_recovery_cards(
    *,
    character_states: dict[str, dict[str, Any]],
    participant_by_id: dict[str, dict[str, Any]],
    session_id: str,
    operator_id: str,
    state_version: int,
    recovery_blocked_reason: str | None,
    world_time: dict[str, Any],
) -> str:
    rows: list[str] = []
    for actor_id, state in character_states.items():
        participant = participant_by_id.get(actor_id) or {}
        character = participant.get("character") or {}
        attributes = character.get("attributes") or {}
        power = int(attributes.get("power") or 0)
        natural_max = max(1, power // 5) if power > 0 else 0
        recovery_rate = power // 100 + 1 if power > 0 else 0
        current_mp = int(state.get("current_magic_points") or 0)
        actor_name = str(participant.get("display_name") or actor_id)
        latest = (state.get("magic_point_recovery_history") or [])[-1:]
        latest_html = ""
        if latest:
            recovery = latest[0]
            clock_copy = " · 已绑定游戏时钟" if recovery.get("world_clock_bound") else ""
            latest_html = (
                '<p class="meta-line">最近自然恢复：'
                f'{escape(str(recovery.get("elapsed_hours") or "—"))} 小时 · '
                f'+{escape(str(recovery.get("mp_recovered") or 0))} MP · '
                f'{escape(str(recovery.get("mp_before") or 0))} → '
                f'{escape(str(recovery.get("mp_after") or 0))}{clock_copy}</p>'
            )
        clock_configured = bool(world_time.get("clock_configured"))
        accounted_through = state.get(
            "magic_point_recovery_accounted_through_elapsed_minutes"
        )
        accounted_through = int(accounted_through) if accounted_through is not None else 0
        available_minutes = max(
            0,
            int(world_time.get("elapsed_minutes_total") or 0) - accounted_through,
        )
        available_hours = min(168, available_minutes // 60)
        emergency_state = (
            state.get("death_confirmed")
            or state.get("is_dying")
            or state.get("rescue_window_open")
            or (state.get("is_unconscious") and not state.get("is_stable"))
        )
        if recovery_blocked_reason is not None:
            recovery_form = (
                '<p class="meta-line">恢复暂不可用：'
                f"{escape(recovery_blocked_reason)}</p>"
            )
        elif emergency_state:
            recovery_form = '<p class="meta-line">请先完成急救与危急伤势裁定。</p>'
        elif current_mp >= natural_max:
            recovery_form = (
                '<p class="meta-line">当前 MP 已达到或超过 POW/5 的自然恢复上限；'
                "不会截断额外 MP。</p>"
            )
        elif clock_configured and available_hours < 1:
            recovery_form = (
                '<p class="meta-line">时钟中尚无未结算的完整小时；先由 Keeper 推进游戏时间。</p>'
            )
        else:
            clock_field = (
                '<input type="hidden" name="use_world_clock" value="true" />'
                if clock_configured
                else '<input type="hidden" name="use_world_clock" value="false" />'
            )
            max_hours = available_hours if clock_configured else 168
            interval_copy = (
                f"时钟中有 {available_hours} 个尚未结算的完整小时"
                if clock_configured
                else "兼容旧会话：由 Keeper 手工确认经过时间"
            )
            recovery_form = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/magic-points/{escape(actor_id)}/recover">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                {clock_field}
                <label>已经过的游戏内小时
                  <input type="number" name="elapsed_hours" value="1" min="1" max="{escape(str(max_hours))}" required />
                </label>
                <p class="meta-line">{escape(interval_copy)}</p>
                <label class="checkbox-row"><input type="checkbox" name="elapsed_interval_confirmed" value="true" required /> Keeper 确认上述游戏内时间已经经过</label>
                <button class="button-button secondary" type="submit">记录 MP 自然恢复</button>
              </form>
            """
        rows.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(actor_name)}</h3>
                <span class="tag">{escape(str(current_mp))} / {escape(str(natural_max))} MP</span>
              </div>
              <p class="meta-line">POW {escape(str(power))} · 每小时自然恢复 {escape(str(recovery_rate))} MP</p>
              {latest_html}
              {recovery_form}
            </article>
            """
        )
    return "".join(rows) if rows else '<p class="empty">当前没有调查员角色状态。</p>'


def _render_runtime_assistance(runtime_assistance: dict[str, Any], *, session_id: str) -> str:
    rule_hints = runtime_assistance.get("rule_hints") or []
    knowledge_hints = runtime_assistance.get("knowledge_hints") or []
    if not rule_hints and not knowledge_hints:
        return (
            '<p class="empty">当前没有额外规则或知识提示。</p>'
            f'<div class="toolbar"><a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/rules">旧版规则查询</a></div>'
        )
    cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(item.get('title') or item.get('title_zh') or item.get('topic_key') or '提示'))}</h3>
            <span class="list-meta">{escape(str(item.get('source') or item.get('source_id') or 'hint'))}</span>
          </div>
          <p>{escape(_excerpt(item.get('summary') or item.get('content') or item.get('text'), limit=150))}</p>
        </article>
        """
        for item in [*rule_hints[:2], *knowledge_hints[:2]]
    )
    return f"""
      <div class="card-list">
        {cards}
        <div class="toolbar">
          <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/rules">旧版规则查询</a>
          <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#hook-materials">旧版 hook 材料</a>
        </div>
      </div>
    """


def _render_keeper_narrative_scaffolding(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    context_pack: dict[str, Any] | None = None,
    compressed_context: dict[str, Any] | None = None,
    narrative_note_value: str = "",
    narrative_completion_notice: str | None = None,
    narrative_result: LocalLLMAssistantResult | None = None,
    narrative_scope: dict[str, str] | None = None,
    selected_narrative_task: str | None = None,
) -> str:
    narrative_note_target_id = f"narrative-work-note-{session_id}"
    narrative_note_status_id = f"narrative-work-note-status-{session_id}"
    narrative_note_flow_status_id = f"narrative-work-note-flow-status-{session_id}"
    narrative_scope = narrative_scope or _keeper_narrative_scope_metadata(
        session_id=session_id,
        snapshot=snapshot,
    )
    narrative_adoption = _keeper_narrative_assistant_adoption(
        narrative_result,
        assistant_scope=narrative_scope,
    )
    adoption_matches_target = _assistant_targets_current_object(
        narrative_adoption,
        target_kind="narrative_work_note",
        source_object_kind="keeper_session",
        source_object_id=session_id,
    )
    adopted_status_text = ""
    if narrative_adoption is not None and adoption_matches_target:
        adopted_status_text = (
            f"已带入 {narrative_adoption['draft_kind_label']}。来源："
            f"{narrative_adoption['source_context_label']} 当前仍需 Keeper 人工编辑并提交。"
        )
    return f"""
      {_render_local_llm_assistant_panel(
          title="AI-KP Narrative Scaffolding",
          description="可选的本地 LLM 剧情支架块，只基于 keeper 可见摘要生成下一幕开场、线索/下一拍或 NPC 反应建议。",
          action=f"/app/sessions/{quote(session_id)}/keeper/narrative-assistant",
          tasks=KEEPER_NARRATIVE_TASKS,
          selected_task=selected_narrative_task,
          result=narrative_result,
          hidden_fields={"narrative_note": narrative_note_value},
          extra_output_html=(
              _render_compressed_context_source_echo(
                  result=narrative_result,
                  compressed_context=compressed_context,
                  suggestion_label="剧情支架建议",
              )
              + _render_context_pack_source_echo(
                  result=narrative_result,
                  context_pack=context_pack,
                  suggestion_label="剧情支架建议",
              )
              + _render_assistant_draft_source(
                  assistant_scope=narrative_scope,
                  assistant_adoption=narrative_adoption,
              )
          ),
      )}
      <section class="surface">
        <div class="surface-header">
          <div>
            <h2>当前剧情工作备注</h2>
            <p>只用于 keeper 当前页组织 scene framing / beat / NPC 反应思路，不会写入 session truth。</p>
          </div>
        </div>
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/narrative-note" class="form-stack">
          <label>
            剧情工作备注 / 场景支架
            <textarea id="{escape(narrative_note_target_id)}" name="narrative_note" rows="8" placeholder="可把 narrative scaffolding 建议先整理在这里，再人工确认。">{escape(narrative_note_value)}</textarea>
          </label>
          {_render_assistant_adopt_button(
              assistant_adoption=narrative_adoption,
              target_kind="narrative_work_note",
              target_id=narrative_note_target_id,
              status_id=narrative_note_status_id,
              status_text=adopted_status_text or None,
              flow_status_id=narrative_note_flow_status_id,
              flow_status_text="该草稿来自当前 keeper narrative scaffolding。已带入：当前剧情工作备注框。当前仍待 Keeper 人工编辑并提交。",
              source_object_kind="keeper_session",
              source_object_id=session_id,
          )}
          {
              (
                  f'<p id="{escape(narrative_note_status_id)}" class="helper adoption-status">当前可采纳：'
                  f"{escape(narrative_adoption['draft_kind_label'])}。来源："
                  f"{escape(narrative_adoption['source_context_label'])} 目标：当前剧情工作备注框。"
                  ' 只会带入文本，不会自动提交。</p>'
              )
              if adoption_matches_target
              else ""
          }
          {
              (
                  f'<p id="{escape(narrative_note_flow_status_id)}" class="helper assistant-flow-status">'
                  '当前尚未带入。若采纳，将带入当前剧情工作备注框，之后仍需 Keeper 人工编辑并提交。</p>'
              )
              if adoption_matches_target
              else ""
          }
          <button class="button-button secondary" type="submit">确认当前剧情工作备注</button>
        </form>
        {
            (
                f'<p class="helper assistant-completion-status">{escape(narrative_completion_notice)}</p>'
            )
            if narrative_completion_notice
            else ""
        }
      </section>
    """
def _render_keeper_operation_result(action_result: dict[str, Any] | None) -> str:
    if not action_result:
        return ""
    kind = str(action_result.get("kind") or "")
    payload = action_result.get("payload") or {}
    if kind == "demo_turn_draft":
        draft = payload.get("draft_action") or {}
        return _render_feedback_panel(
            title="本轮待审草稿已准备",
            lines=[
                str(payload.get("message") or "草稿已创建。"),
                f"对应回合：{action_result.get('round_number') or '—'}",
                f"公开线索候选：{action_result.get('clue_title') or '—'}",
                f"草稿状态：{draft.get('review_status') or 'pending'}",
                "尚未应用线索或场景效果；请在下方明确编辑、批准或退回。",
            ],
        )
    if kind == "lifecycle":
        lines = [
            str(payload.get("message") or ""),
            f"state_version：{payload.get('state_version')}",
        ]
        return _render_feedback_panel(title="会话生命周期已更新", lines=lines)
    if kind == "development_phase":
        phase = payload.get("phase") or {}
        return _render_feedback_panel(
            title="幕间成长阶段已更新",
            lines=[
                str(payload.get("message") or ""),
                f"成长时点：{phase.get('interval_label') or '—'}",
                f"阶段状态：{phase.get('status') or '—'}",
                f"可选幸运恢复：{_bool_label(phase.get('luck_recovery_enabled'))}",
                f"state_version：{payload.get('state_version')}",
            ],
        )
    if kind == "investigator_purchase":
        purchase = payload.get("purchase") or {}
        finance = payload.get("financial_state") or {}
        return _render_feedback_panel(
            title="调查员购买已由 Keeper 记录",
            lines=[
                str(payload.get("message") or ""),
                f"项目：{purchase.get('item_name') or '—'}",
                f"价格：{format_usd_cents(int(purchase.get('price_cents') or 0))}",
                f"现金扣除：{format_usd_cents(int(purchase.get('cash_deducted_cents') or 0))}",
                f"剩余现金：{format_usd_cents(int(finance.get('current_cash_cents') or 0))}",
                "该记录仅对 Keeper 与目标调查员可见；未调用 AI。",
            ],
        )
    if kind in {"combat_start", "combat_advance", "combat_end"}:
        combat_context = payload.get("combat_context") or {}
        if kind == "combat_end":
            lines = [
                str(payload.get("message") or ""),
                f"结束原因：{_combat_end_reason_label(combat_context.get('end_reason'))}",
                f"结束轮次：{combat_context.get('round_number') or '—'}",
                "伤势与理智状态继续保留；现在可以返回调查或开始追逐。",
            ]
        else:
            lines = [
                str(payload.get("message") or ""),
                f"当前行动者：{combat_context.get('current_actor_id') or '未建立'}",
                f"回合：{combat_context.get('round_number') or '—'}",
                f"顺序人数：{len(combat_context.get('turn_order') or [])}",
            ]
        return _render_feedback_panel(
            title="战斗流程已更新",
            lines=lines,
        )
    if kind in {"chase_start", "chase_decision"}:
        chase = payload.get("chase_context") or {}
        return _render_feedback_panel(
            title="追逐流程已更新",
            lines=[
                str(payload.get("message") or ""),
                f"目标：{chase.get('quarry_name') or '—'}",
                f"距离：{chase.get('current_gap')} / {chase.get('escape_threshold')}",
                f"轮次：{chase.get('round_number') or '—'}",
                f"状态：{chase.get('status') or '—'}",
            ],
        )
    if kind == "wound_resolution":
        lines = [
            str(payload.get("message") or ""),
            f"actor_id：{payload.get('actor_id') or '—'}",
            f"稳定：{_bool_label(payload.get('is_stable'))}",
            f"濒死：{_bool_label(payload.get('is_dying'))}",
            f"短时抢救窗口：{_rescue_window_label(payload)}",
            f"死亡确认：{_bool_label(payload.get('death_confirmed'))}",
        ]
        return _render_feedback_panel(title="伤势后续已裁定", lines=lines)
    if kind == "prompt_status":
        lines = [
            str(payload.get("message") or ""),
            f"prompt_id：{((payload.get('prompt') or {}).get('prompt_id') or '—')}",
            f"状态：{((payload.get('prompt') or {}).get('status') or '—')}",
        ]
        note = str(action_result.get("note") or "").strip()
        if note:
            lines.append(f"备注：{note}")
        return _render_feedback_panel(title="Keeper Prompt 已更新", lines=lines)
    if kind == "keeper_narration":
        action = payload.get("authoritative_action") or {}
        audience = str(action.get("visibility_scope") or "public")
        return _render_feedback_panel(
            title="Keeper 正式叙事已记录",
            lines=[
                str(payload.get("message") or ""),
                f"可见范围：{audience}",
                f"state_version：{payload.get('state_version') or '—'}",
                "没有调用 AI，也没有自动修改场景、时钟、线索或角色数值。",
            ],
        )
    if kind == "keeper_clue_discovery":
        clue_state = payload.get("clue_state") or {}
        return _render_feedback_panel(
            title="调查行动与线索已由 Keeper 裁定",
            lines=[
                str(payload.get("message") or ""),
                f"调查员：{payload.get('source_actor_name') or payload.get('source_actor_id') or '—'}",
                f"最终回执：{payload.get('check_label') or '检定'} "
                f"{payload.get('effective_roll_total') or '—'} · "
                f"{_roll_outcome_label(payload.get('effective_outcome'))}",
                f"Keeper 裁定：{_clue_discovery_outcome_label(payload.get('outcome'))}",
                f"线索状态：{_clue_discovery_state_label(clue_state.get('status'))}",
                f"state_version：{payload.get('state_version') or '—'}",
                "玩家声明已关闭；没有调用 AI、自动推进游戏内时钟或修改角色数值。",
            ],
        )
    if kind == "keeper_clue_reveal":
        return _render_feedback_panel(
            title="线索已由 Keeper 公开",
            lines=[
                str(payload.get("message") or ""),
                f"线索：{payload.get('target_id') or '—'}",
                f"state_version：{payload.get('state_version') or '—'}",
                "线索现在会出现在调查员已知信息中；相关 beat、场景门槛与 Keeper prompt 已按模组确定性规则重新计算。",
                "没有调用 AI，也没有自动裁定玩家声明或推进游戏内时钟。",
            ],
        )
    if kind == "keeper_npc_state":
        npc_state = payload.get("npc_state") or {}
        return _render_feedback_panel(
            title="NPC 状态已由 Keeper 更新",
            lines=[
                str(payload.get("message") or ""),
                f"NPC：{payload.get('npc_name') or payload.get('npc_id') or '—'}",
                f"当前态度：{npc_state.get('stance') or '—'}",
                f"调查员已知：{_bool_label(npc_state.get('known_to_investigators'))}",
                f"当前场景在场：{_bool_label(npc_state.get('present_in_scene'))}",
                f"state_version：{payload.get('state_version') or '—'}",
                "这是 Keeper 明确确认的状态记录；没有调用 AI，也不替代社交技能检定或 Keeper 裁定。",
            ],
        )
    if kind == "keeper_npc_social":
        npc_state = payload.get("npc_state") or {}
        return _render_feedback_panel(
            title="NPC 社交互动已由 Keeper 裁定",
            lines=[
                str(payload.get("message") or ""),
                f"调查员：{payload.get('source_actor_name') or payload.get('source_actor_id') or '—'}",
                f"NPC：{payload.get('npc_name') or payload.get('npc_id') or '—'}",
                f"最终回执：{payload.get('check_label') or '检定'} "
                f"{payload.get('effective_roll_total') or '—'} · "
                f"{_roll_outcome_label(payload.get('effective_outcome'))}",
                f"Keeper 裁定：{payload.get('outcome') or '—'}",
                f"当前态度：{npc_state.get('stance') or '—'}",
                f"state_version：{payload.get('state_version') or '—'}",
                "玩家声明已关闭；没有调用 AI，也没有自动公开线索、切换场景或推进游戏内时间。",
            ],
        )
    if kind == "draft_review":
        return ""
    return ""


def _render_review_decision_feedback_panel(
    *,
    session_id: str,
    action_result: dict[str, Any] | None,
    pending_draft_count: int,
) -> str:
    if action_result is not None and action_result.get("kind") != "draft_review":
        return ""
    if action_result is None and pending_draft_count == 0:
        return ""
    payload = (action_result or {}).get("payload") or {}
    decision = str((action_result or {}).get("decision") or "")
    reviewed_action = payload.get("reviewed_action") or {}
    authoritative_action = payload.get("authoritative_action") or {}
    editor_notes = str((action_result or {}).get("editor_notes") or "").strip()
    state_version = payload.get("state_version")
    target_id = str((action_result or {}).get("target_id") or "")
    tone = "warn"
    if decision in {"approve", "edit"}:
        tone = "success"
        title = (
            "修改后的文本已采纳并写入当前会话历史"
            if decision == "edit"
            else "已采纳并写入当前会话历史"
        )
        result_copy = (
            f"这次显式 {decision} 已按既有 review gate 语义创建 ReviewedAction 与 "
            "AuthoritativeAction；它不再只是待确认草稿。"
        )
        changed_copy = (
            "已记录 Keeper 的审查决定，并将批准后的最终文本写入当前会话权威历史。"
        )
        unchanged_items = (
            "没有额外调用 provider",
            "没有执行 recovery 或命令",
            "没有自动开始下一轮或继续 table-loop",
        )
        visibility_copy = (
            "玩家是否能看到这条结果取决于已批准动作的 visibility scope；请在调查员视图核对，"
            "不要把 Keeper-only 内容误当作已公开。"
        )
    elif decision == "reject":
        title = "草稿已退回"
        result_copy = "这条 AI 草稿未被采纳；本次拒绝没有创建 authoritative action。"
        changed_copy = "仅记录了草稿拒绝状态与本次审查审计；正式场景内容没有采用该草稿。"
        unchanged_items = (
            "没有自动公开给玩家",
            "没有自动推进场景",
            "没有创建 authoritative action",
            "没有额外调用 provider",
        )
        visibility_copy = "拒绝结果不会把这条草稿公开给玩家；调查员可见内容不会因该草稿而增加。"
    else:
        title = "等待 Keeper 审查"
        result_copy = "请先检查 AI 草稿，再决定编辑后采纳或退回。"
        changed_copy = "当前没有提交新的审查动作，桌面状态保持原样。"
        unchanged_items = (
            "没有自动公开给玩家",
            "没有自动推进场景",
            "没有自动写入正式状态",
            "没有自动调用 provider",
        )
        visibility_copy = "只有 Keeper 明确提交审查并遵守 visibility scope 后，玩家可见内容才可能改变。"
    unchanged_html = "".join(
        f"<li>{escape(item)}</li>" for item in unchanged_items
    )
    return f"""
      <section id="review-decision-feedback" class="surface review-decision-feedback {tone}">
        <div class="surface-header">
          <div>
            <p class="eyebrow">审查结果</p>
            <h2>{escape(title)}</h2>
            <p>{escape(result_copy)}</p>
          </div>
          <span class="tag {tone}">{'已完成' if decision else '待处理'}</span>
        </div>
        <div class="review-feedback-grid">
          <article class="list-card">
            <h3>这次操作改变了什么</h3>
            <p>{escape(changed_copy)}</p>
            {f'<p class="helper">Keeper 审阅说明：{escape(editor_notes)}</p>' if editor_notes else ''}
          </article>
          <article class="list-card">
            <h3>没有额外自动发生的事</h3>
            <ul class="meta-list">{unchanged_html}</ul>
          </article>
          <article class="list-card">
            <h3>玩家 / 调查员可见性</h3>
            <p>{escape(visibility_copy)}</p>
          </article>
        </div>
        {
            '<p class="helper assistant-completion-status">当前草稿审阅已人工提交，对象卡已恢复默认状态，不再显示上一轮待提交提示。</p>'
            if decision
            else ''
        }
        <section class="post-review-next-step">
          <h3>审查后下一步</h3>
          <p>由 Keeper 决定是否公开线索、推进场景，或继续下一轮人工监督草稿。</p>
          <div class="toolbar">
            <a class="button-link secondary" href="/app/sessions/{escape(session_id)}/keeper#keeper-draft-review">回到主持人工作区</a>
            <a class="button-link ghost" href="/app/sessions/{escape(session_id)}">查看会话总览</a>
            <a class="button-link ghost" href="/app/sessions/{escape(session_id)}/keeper#keeper-demo-turn">进入下一轮</a>
          </div>
        </section>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <ul class="meta-list">
            <li>Legacy feedback: Draft Review 已提交</li>
            <li>decision：<code>{escape(decision or 'none')}</code></li>
            <li>draft id：<code>{escape(target_id or 'none')}</code></li>
            <li>state version：<span class="mono">{escape(str(state_version or '—'))}</span></li>
            <li>review id：<code>{escape(str(reviewed_action.get('review_id') or 'none'))}</code></li>
            <li>authoritative action id：<code>{escape(str(authoritative_action.get('action_id') or 'none'))}</code></li>
            <li>grounding degraded：{escape(_bool_label(payload.get('grounding_degraded')))}</li>
          </ul>
        </details>
      </section>
    """


def _render_keeper_lifecycle_controls(*, session_id: str, snapshot: dict[str, Any]) -> str:
    operator_id = _keeper_operator_id(snapshot)
    target_forms = "".join(
        f"""
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/lifecycle">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="target_status" value="{escape(target_status)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
          <button class="button-button {'ghost' if target_status != SessionStatus.COMPLETED.value else 'danger'}" type="submit">{escape(label)}</button>
        </form>
        """
        for target_status, label in _allowed_lifecycle_targets(snapshot.get("status"))
    )
    return (
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>Lifecycle</h3>
            {_status_pill(snapshot.get('status'))}
          </div>
          <p class="meta-line">operator_id：<code>{escape(operator_id)}</code></p>
          <div class="inline-form-grid">
            {target_forms or '<p class="empty">当前状态没有可继续的生命周期切换。</p>'}
          </div>
        </article>
        """
    )


def _render_keeper_purchase_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    character_states = snapshot.get("character_states") or {}
    financial_entries: list[tuple[str, str, dict[str, Any]]] = []
    for actor_id, participant in participant_by_id.items():
        state = character_states.get(actor_id) or {}
        financial_state = state.get("financial_state")
        if not isinstance(financial_state, dict):
            continue
        financial_entries.append(
            (
                actor_id,
                str(participant.get("display_name") or actor_id),
                financial_state,
            )
        )

    summary_items = "".join(
        "<li>"
        f"<strong>{escape(display_name)}</strong> · "
        f"信用评级 {escape(str(finance.get('credit_rating') or 0))} · "
        f"{escape(str(finance.get('living_standard_label') or '未标注'))} · "
        f"现金 {escape(format_usd_cents(int(finance.get('current_cash_cents') or 0)))} · "
        f"消费水平 {escape(format_usd_cents(int(finance.get('spending_level_cents') or 0)))}"
        "</li>"
        for _, display_name, finance in financial_entries
    )
    target_options = "".join(
        f'<option value="{escape(actor_id, quote=True)}">{escape(display_name)}</option>'
        for actor_id, display_name, _ in financial_entries
    )
    if not target_options:
        form_html = (
            '<p class="empty">当前调查员没有可用的信用评级财务状态；'
            "请先由 Keeper 完成人物卡信用评级复核。</p>"
        )
    elif str(snapshot.get("status") or "") == SessionStatus.COMPLETED.value:
        form_html = '<p class="empty">本局已结束；财务记录保持只读。</p>'
    else:
        form_html = f"""
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/purchases" class="form-stack">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <label>目标调查员<select name="actor_id" required>{target_options}</select></label>
            <label>购买项目<input name="item_name" maxlength="120" required placeholder="例如：便携相机" /></label>
            <label>价格（美元）<input name="price_usd" inputmode="decimal" required value="0.00" placeholder="例如 12.50" /></label>
            <label class="checkbox-row"><input type="checkbox" name="consistent_with_living_standard" value="true" /> Keeper 确认：符合当前生活水平且不超过消费水平，本次不扣现金</label>
            <label class="checkbox-row"><input type="checkbox" name="add_to_inventory" value="true" checked /> 同时加入该调查员物品栏</label>
            <button class="button-button secondary" type="submit">由 Keeper 确认购买</button>
          </form>
        """
    return f"""
      <article id="keeper-investigator-purchase" class="list-card">
        <div class="list-head">
          <h3>调查员财务与购买</h3>
          <span class="tag">Keeper 裁定</span>
        </div>
        <ul class="meta-list">{summary_items or '<li>暂无可用财务状态。</li>'}</ul>
        {form_html}
        <p class="helper">低于消费水平并不自动免费，仍需 Keeper 明确确认符合生活水平；反复小额支出可由 Keeper 汇总裁定。</p>
        <p class="helper">现金不足时不会自动变卖资产，必须另行裁定所需时间。不会调用 AI。</p>
        <p class="helper">规则锚点：{escape(COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE)}；{escape(COC7_INVESTIGATOR_SHEET_REFERENCE)}。</p>
      </article>
    """


def _render_keeper_development_controls(*, session_id: str, snapshot: dict[str, Any]) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    phase = snapshot.get("active_development_phase")
    character_states = snapshot.get("character_states") or {}
    participants = _participant_map(
        [item for item in snapshot.get("participants") or [] if isinstance(item, dict)]
    )
    total_marks = sum(
        len((state or {}).get("skill_development_marks") or [])
        for state in character_states.values()
        if isinstance(state, dict)
    )
    if not isinstance(phase, dict) or phase.get("status") != "open":
        status_value = str(snapshot.get("status") or "")
        if status_value not in {SessionStatus.PAUSED.value, SessionStatus.COMPLETED.value}:
            action_html = '<p class="empty">先暂停或完成当前会话，再由 Keeper 开启幕间成长。</p>'
        else:
            action_html = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/development/open" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <label>成长时点<input name="interval_label" maxlength="120" required value="本次游戏结束" /></label>
                <label class="checkbox-row"><input type="checkbox" name="interval_confirmed" value="true" required /> 已确认本次是一段游戏、章节或剧本结束后的成长时点</label>
                <label class="checkbox-row"><input type="checkbox" name="luck_recovery_enabled" value="true" /> 本次游戏聚会也已结束，启用可选幸运恢复（每位调查员一次）</label>
                <button class="button-button secondary" type="submit">开启幕间成长</button>
              </form>
            """
        return f"""
          <article id="keeper-development-phase" class="list-card">
            <div class="list-head"><h3>幕间成长</h3><span class="tag">未开启</span></div>
            <p>按核心规则书逐项处理人物卡“成长”勾与可选幸运恢复；不会调用 AI。</p>
            <p class="meta-line">当前待处理成长勾：{escape(str(total_marks))}</p>
            {action_html}
            <p class="helper">规则锚点：核心规则书 5.11（PDF p79 / 印刷页71）与幸运恢复（PDF p83 / 印刷页75）；空白人物卡“成长 / 技能增长 / 幸运”栏。</p>
          </article>
        """

    eligible_actor_ids = [str(value) for value in phase.get("eligible_actor_ids") or []]
    luck_recovery_enabled = bool(phase.get("luck_recovery_enabled"))
    luck_done = {str(value) for value in phase.get("luck_recovery_completed_actor_ids") or []}
    actor_rows = []
    for actor_id in eligible_actor_ids:
        state = character_states.get(actor_id) or {}
        actor_marks = state.get("skill_development_marks") or []
        display_name = str((participants.get(actor_id) or {}).get("display_name") or actor_id)
        actor_rows.append(
            "<li>"
            f"{escape(display_name)}：成长勾 {escape(str(len(actor_marks)))}；"
            f"幸运恢复 {('已完成' if actor_id in luck_done else '待处理') if luck_recovery_enabled else '本阶段未启用'}"
            "</li>"
        )
    return f"""
      <article id="keeper-development-phase" class="list-card">
        <div class="list-head"><h3>幕间成长</h3><span class="tag success">进行中</span></div>
        <p><strong>{escape(str(phase.get('interval_label') or '未命名成长时点'))}</strong></p>
        <ul class="meta-list">{''.join(actor_rows) or '<li>没有符合条件的人类调查员。</li>'}</ul>
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/development/close" class="form-stack">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
          <label class="checkbox-row"><input type="checkbox" name="skip_remaining_confirmed" value="true" /> 明确放弃并清除尚未处理的成长勾 / 幸运恢复</label>
          <button class="button-button secondary" type="submit">关闭幕间成长</button>
        </form>
        <p class="helper">未全部处理时，必须勾选明确放弃；否则关闭请求会被拒绝。恢复正常游戏前必须先关闭本阶段。</p>
        <p class="helper">规则锚点：核心规则书 5.11（PDF p79 / 印刷页71）与幸运恢复（PDF p83 / 印刷页75）；空白人物卡“成长 / 技能增长 / 幸运”栏。</p>
      </article>
    """


def _render_keeper_san_check_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    pending_prompts: list[dict[str, Any]],
) -> str:
    participant_by_id = _participant_map(
        [
            participant
            for participant in snapshot.get("participants") or []
            if isinstance(participant, dict)
        ]
    )
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    pending_target_ids = {
        str(prompt.get("target_actor_id") or "") for prompt in pending_prompts
    }
    target_options = "".join(
        f'<option value="{escape(actor_id, quote=True)}">'
        f'{escape(str(participant.get("display_name") or actor_id))}</option>'
        for actor_id, participant in participant_by_id.items()
        if actor_id and actor_id not in pending_target_ids
    )
    if str(snapshot.get("status") or "") != SessionStatus.ACTIVE.value:
        request_form = (
            '<p class="empty">只有进行中的会话可以发起理智检定请求。'
            '先在 Lifecycle 区启动会话。</p>'
        )
    elif not target_options:
        request_form = '<p class="empty">所有调查员目前都有待执行请求；请等待执行或先取消错误请求。</p>'
    else:
        request_form = f"""
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/san-check-prompts">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <label>
              目标调查员
              <select name="target_actor_id">{target_options}</select>
            </label>
            <label>
              恐怖来源
              <input type="text" name="source_label" maxlength="120" placeholder="例如：雾中响起失踪者的声音" required />
            </label>
            <div class="field-grid">
              <label>成功损失<input type="text" name="success_loss" value="0" maxlength="20" required /></label>
              <label>失败损失<input type="text" name="failure_loss" value="1d3" maxlength="20" required /></label>
            </div>
            <p class="helper">参数提交后锁定。调查员只能执行，不能改写；每个目标同时最多一条待执行请求。</p>
            <button class="button-button secondary" type="submit">向调查员发起理智检定</button>
          </form>
        """
    pending_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str((participant_by_id.get(str(prompt.get('target_actor_id') or '')) or {}).get('display_name') or prompt.get('target_actor_id') or '调查员'))}</h4>
            <span class="tag warn">待调查员执行</span>
          </div>
          <p><strong>来源：</strong>{escape(str(prompt.get('source_label') or '—'))}</p>
          <p><strong>锁定损失：</strong>成功 {escape(str(prompt.get('success_loss') or '0'))} / 失败 {escape(str(prompt.get('failure_loss') or '0'))}</p>
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/san-check-prompts/{escape(str(prompt.get('action_id') or ''), quote=True)}/cancel">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <button class="button-button ghost" type="submit">取消这条请求</button>
          </form>
        </article>
        """
        for prompt in pending_prompts
    )
    return f"""
      <article id="keeper-san-check-control" class="list-card">
        <div class="list-head">
          <div>
            <p class="eyebrow">Keeper-supervised rules</p>
            <h3>发起理智检定</h3>
          </div>
          <span class="tag">{escape(str(len(pending_prompts)))} 条待执行</span>
        </div>
        <p>Keeper 决定恐怖来源与 SAN 损失，调查员只执行一次确定性检定。</p>
        {request_form}
        <div class="card-list">{pending_cards}</div>
      </article>
    """


def _render_keeper_push_check_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
    workflow: dict[str, list[dict[str, Any]]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    pending_requests = workflow.get("pending_requests") or []
    pending_authorizations = workflow.get("pending_authorizations") or []
    request_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str((participant_by_id.get(str(item.get('actor_id') or '')) or {}).get('display_name') or item.get('actor_id') or '调查员'))}</h4>
            <span class="tag warn">等待 Keeper 决定</span>
          </div>
          <p><strong>失败检定：</strong>{escape(str((item.get('receipt') or {}).get('check_label') or '—'))} · {escape(str((item.get('receipt') or {}).get('roll_total') or '—'))}/{escape(str((item.get('receipt') or {}).get('target_value') or '—'))}</p>
          <p><strong>重试方式：</strong>{escape(str(item.get('justification') or '—'))}</p>
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/push-check-requests/{escape(str(item.get('action_id') or ''), quote=True)}/decision">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <label>再次失败的后果<input type="text" name="failure_consequence" maxlength="300" placeholder="批准前必须明确，例如：惊动守卫并失去这条潜入路径" /></label>
            <div class="inline-form-grid">
              <button class="button-button secondary" type="submit" name="decision" value="approve">批准并锁定后果</button>
              <button class="button-button ghost" type="submit" name="decision" value="reject">拒绝这次重试</button>
            </div>
          </form>
        </article>
        """
        for item in pending_requests
    )
    authorization_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str((participant_by_id.get(str(item.get('actor_id') or '')) or {}).get('display_name') or item.get('actor_id') or '调查员'))}</h4>
            <span class="tag">已批准 · 等待执行</span>
          </div>
          <p><strong>锁定检定：</strong>{escape(str((item.get('receipt') or {}).get('check_label') or '—'))} ({escape(str((item.get('receipt') or {}).get('target_value') or '—'))})</p>
          <p><strong>失败后果：</strong>{escape(str(item.get('failure_consequence') or '—'))}</p>
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/push-check-authorizations/{escape(str(item.get('authorization_action_id') or ''), quote=True)}/cancel">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <button class="button-button ghost" type="submit">撤销这次授权</button>
          </form>
        </article>
        """
        for item in pending_authorizations
    )
    cards = request_cards + authorization_cards
    return f"""
      <article id="keeper-push-check-control" class="list-card">
        <div class="list-head">
          <div>
            <p class="eyebrow">Keeper-supervised rules</p>
            <h3>孤注一掷审批</h3>
          </div>
          <span class="tag">{escape(str(len(pending_requests) + len(pending_authorizations)))} 条进行中</span>
        </div>
        <p>调查员只能重试一条真实失败回执；Keeper 必须先批准并写明再次失败的后果。</p>
        <div class="card-list">{cards or '<p class="empty">当前没有等待决定或执行的孤注一掷。</p>'}</div>
      </article>
    """


def _render_keeper_clue_share_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
    workflow: dict[str, list[dict[str, Any]]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_active = str(snapshot.get("status") or "") == SessionStatus.ACTIVE.value
    pending_requests = workflow.get("pending_requests") or []
    cards: list[str] = []
    for item in pending_requests:
        source_actor_id = str(item.get("actor_id") or "")
        source_name = str(
            (participant_by_id.get(source_actor_id) or {}).get("display_name")
            or source_actor_id
            or "调查员"
        )
        target_names = [
            str(
                (participant_by_id.get(str(actor_id)) or {}).get("display_name")
                or actor_id
            )
            for actor_id in item.get("target_actor_ids") or []
        ]
        decision_form = (
            f"""
            <form method="post" action="/app/sessions/{escape(session_id)}/keeper/clue-share-requests/{escape(str(item.get('action_id') or ''), quote=True)}/decision" class="form-stack">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
              <label>Keeper 备注（可选）<input name="keeper_note" maxlength="300" placeholder="例如：确认这是桌上已经交换的信息" /></label>
              <div class="inline-form-grid">
                <button class="button-button secondary" type="submit" name="decision" value="approve">批准定向分享</button>
                <button class="button-button ghost" type="submit" name="decision" value="reject">拒绝分享</button>
              </div>
            </form>
            """
            if session_active
            else '<p class="empty">会话当前不是进行中；请求保留，但不能裁定。</p>'
        )
        cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h4>{escape(source_name)} · {escape(str(item.get('clue_title') or '未命名线索'))}</h4>
                <span class="tag warn">等待人工决定</span>
              </div>
              <p><strong>请求分享给：</strong>{escape('、'.join(target_names) or '未指定')}</p>
              <p><strong>调查员说明：</strong>{escape(str(item.get('share_note') or '未补充说明'))}</p>
              <p class="helper">批准前目标调查员看不到这条请求和线索；批准只增加指定目标的可见权限，不转移线索所有权。</p>
              {decision_form}
            </article>
            """
        )
    return f"""
      <article id="keeper-clue-share-control" class="list-card">
        <div class="list-head">
          <div>
            <p class="eyebrow">Keeper-supervised collaboration</p>
            <h3>线索定向分享审批</h3>
          </div>
          <span class="tag">{escape(str(len(pending_requests)))} 条待决定</span>
        </div>
        <p>调查员可以提出分享自己已知线索的请求；只有 Keeper 批准后，指定目标才获得可见权限。</p>
        <div class="card-list">{''.join(cards) or '<p class="empty">当前没有等待决定的线索分享请求。</p>'}</div>
      </article>
    """


def _combat_end_reason_label(value: Any) -> str:
    return {
        CombatEndReason.THREAT_NEUTRALIZED.value: "威胁已解除",
        CombatEndReason.OPPONENTS_WITHDREW.value: "对手已撤退",
        CombatEndReason.INVESTIGATORS_WITHDREW.value: "调查员已撤离",
        CombatEndReason.DEESCALATED.value: "局势已缓和",
    }.get(str(value or ""), "Keeper 已结束战斗")


def _combat_context_status(combat_context: Mapping[str, Any]) -> str | None:
    if not combat_context:
        return None
    return str(combat_context.get("status") or CombatStatus.ACTIVE.value)


def _active_combat_actor_id(combat_context: Mapping[str, Any]) -> str | None:
    if _combat_context_status(combat_context) != CombatStatus.ACTIVE.value:
        return None
    actor_id = str(combat_context.get("current_actor_id") or "").strip()
    return actor_id or None


def _combat_context_display_label(
    combat_context: Mapping[str, Any],
    *,
    participant_by_id: Mapping[str, Mapping[str, Any]] | None = None,
) -> str:
    status = _combat_context_status(combat_context)
    if status is None:
        return "未建立"
    if status == CombatStatus.RESOLVED.value:
        return f"战斗已结束：{_combat_end_reason_label(combat_context.get('end_reason'))}"
    actor_id = _active_combat_actor_id(combat_context)
    participant = (participant_by_id or {}).get(actor_id or "") or {}
    return str(participant.get("display_name") or actor_id or "行动者未指定")


def _render_keeper_combat_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
) -> str:
    combat_context = snapshot.get("combat_context") or {}
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    operator_id = _keeper_operator_id(snapshot)
    current_status = str(snapshot.get("status") or SessionStatus.PLANNED.value)
    state_version = int(snapshot.get("state_version") or 0)
    if current_status != SessionStatus.ACTIVE.value:
        return """
          <article class="list-card">
            <h3>Combat Control</h3>
            <p>只有进行中的会话才能开始或推进战斗顺序。先在上方 lifecycle 区把会话切到 active。</p>
          </article>
        """
    combat_status = str(combat_context.get("status") or CombatStatus.ACTIVE.value)
    if not combat_context or combat_status == CombatStatus.RESOLVED.value:
        options = "".join(
            f'<option value="{escape(str(participant.get("actor_id") or ""))}">{escape(str(participant.get("display_name") or participant.get("actor_id") or "参与者"))}</option>'
            for participant in participants
            if participant.get("actor_id")
        )
        previous_result = ""
        if combat_context:
            previous_result = f"""
              <p class="meta-line">上一场战斗已结束：{escape(_combat_end_reason_label(combat_context.get('end_reason')))}</p>
              <p class="helper">结束于第 {escape(str(combat_context.get('round_number') or '—'))} 轮；伤势状态仍保留，当前可以继续调查、开始追逐或建立新战斗。</p>
            """
        return f"""
          <article class="list-card">
            <h3>Combat Control</h3>
            {previous_result}
            <p>{'需要再次进入战斗时，可建立新的行动顺序。' if combat_context else '战斗未建立时，直接在 keeper workspace 内决定默认起始行动者。'}</p>
            <form method="post" action="/app/sessions/{escape(session_id)}/keeper/combat/start">
              <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
              <label>
                起始行动者（可选）
                <select name="starting_actor_id">
                  <option value="">按默认顺序开始</option>
                  {options}
                </select>
              </label>
              <button class="button-button secondary" type="submit">开始战斗顺序</button>
            </form>
          </article>
        """
    current_actor_id = str(combat_context.get("current_actor_id") or "")
    current_actor_name = str(
        (participant_by_id.get(current_actor_id) or {}).get("display_name") or current_actor_id or "—"
    )
    return f"""
      <article class="list-card">
        <div class="list-head">
          <h3>Combat Control</h3>
          <span class="tag warn">round {escape(str(combat_context.get('round_number') or '—'))}</span>
        </div>
        <p>当前行动者：{escape(current_actor_name)}</p>
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/combat/advance">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <button class="button-button secondary" type="submit">推进到下一位行动者</button>
        </form>
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/combat/end">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
          <label>公开收尾原因
            <select name="end_reason" required>
              <option value="threat_neutralized">威胁已解除</option>
              <option value="opponents_withdrew">对手已撤退</option>
              <option value="investigators_withdrew">调查员已撤离</option>
              <option value="deescalated">局势已缓和</option>
            </select>
          </label>
          <p class="helper">若仍有待结算伤害，系统会拒绝收尾；伤势与急救状态不会被清除。</p>
          <button class="button-button" type="submit">结束战斗并返回调查</button>
        </form>
      </article>
    """


def _render_keeper_chase_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
) -> str:
    chase = snapshot.get("chase_context") or {}
    combat = snapshot.get("combat_context") or {}
    session_status = str(snapshot.get("status") or SessionStatus.PLANNED.value)
    state_version = int(snapshot.get("state_version") or 0)
    operator_id = _keeper_operator_id(snapshot)
    active_statuses = {"active", "awaiting_keeper_resolution"}
    chase_status = str(chase.get("status") or "")

    candidate_options: list[tuple[str, str]] = []
    for npc in (snapshot.get("scenario") or {}).get("npcs") or []:
        if isinstance(npc, dict) and npc.get("npc_id"):
            candidate_options.append(
                (
                    str(npc["npc_id"]),
                    f"场景 NPC：{npc.get('name') or npc['npc_id']}",
                )
            )
    for participant in snapshot.get("participants") or []:
        if (
            isinstance(participant, dict)
            and participant.get("actor_id")
            and participant.get("kind") == "human"
        ):
            candidate_options.append(
                (
                    str(participant["actor_id"]),
                    f"调查员：{participant.get('display_name') or participant['actor_id']}",
                )
            )
    option_html = "".join(
        f'<option value="{escape(candidate_id)}">{escape(label)}</option>'
        for candidate_id, label in candidate_options
    )
    start_disabled_reason = ""
    if session_status != SessionStatus.ACTIVE.value:
        start_disabled_reason = "只有进行中的会话才能开始追逐。"
    elif _combat_context_status(combat) == CombatStatus.ACTIVE.value:
        start_disabled_reason = "当前战斗顺序尚未结束；战斗与追逐不能同时进行。"
    elif not candidate_options:
        start_disabled_reason = "当前没有可选的场景 NPC 或调查员目标。"
    start_form = (
        f"""
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/start">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
          <label>追逐目标<select name="quarry_id">{option_html}</select></label>
          <label>目标 MOV<input name="quarry_movement_rate" type="number" min="1" max="12" value="7" required /></label>
          <label>初始领先格<input name="starting_lead" type="number" min="1" max="19" value="3" required /></label>
          <label>逃脱边界<input name="escape_threshold" type="number" min="2" max="20" value="8" required /></label>
          <label>安全轮数上限<input name="max_rounds" type="number" min="1" max="20" value="6" required /></label>
          <label>障碍难度
            <select name="difficulty">
              <option value="regular">普通</option>
              <option value="hard">困难</option>
              <option value="extreme">极难</option>
            </select>
          </label>
          <label>当前障碍<input name="obstacle_label" maxlength="120" value="穿越当前障碍" required /></label>
          <p class="helper">所有真人调查员（目标本人除外）会成为追逐者；每人每轮必须亲自选择技能并掷骰。</p>
          <button class="button-button secondary" type="submit">开始追逐</button>
        </form>
        """
        if not start_disabled_reason
        else f'<p class="empty">{escape(start_disabled_reason)}</p>'
    )
    if not chase or chase_status not in active_statuses:
        previous_result = (
            f'<p class="meta-line">上一场追逐：{escape(str(chase.get("quarry_name") or "—"))} / '
            f'{escape(chase_status or "未建立")}</p>'
            if chase
            else ""
        )
        return f"""
          <article id="keeper-chase-control" class="list-card">
            <div class="list-head"><h3>追逐流程</h3><span class="tag">Keeper supervised</span></div>
            <p>系统只计算 MOV、检定等级与距离；追上或逃脱必须由 Keeper 最终确认。</p>
            {previous_result}
            {start_form}
          </article>
        """

    pursuers = [item for item in chase.get("pursuers") or [] if isinstance(item, dict)]
    acted = {str(item) for item in chase.get("acted_actor_ids") or []}
    pursuer_lines = "".join(
        f'<li>{escape(str(item.get("display_name") or item.get("actor_id") or "调查员"))} '
        f'（MOV {escape(str(item.get("movement_rate") or "—"))}）· '
        f'{"本轮已行动" if str(item.get("actor_id") or "") in acted else "等待玩家行动"}</li>'
        for item in pursuers
    )
    recent_actions = "".join(
        f'<li>第 {escape(str(item.get("round_number") or "—"))} 轮 · '
        f'{escape(str(item.get("display_name") or item.get("actor_id") or "调查员"))} · '
        f'{escape(str(item.get("skill_name") or "技能"))} '
        f'{escape(str((item.get("roll") or {}).get("total") or "—"))} · '
        f'距离 {escape(str(item.get("gap_before") or 0))} → {escape(str(item.get("gap_after") or 0))}</li>'
        for item in list(chase.get("action_history") or [])[-4:]
        if isinstance(item, dict)
    ) or '<li class="empty">尚无追逐动作。</li>'
    decision_controls = ""
    if chase_status == "awaiting_keeper_resolution":
        candidate = str(chase.get("outcome_candidate") or "")
        confirm_value = "confirm_caught" if candidate == "caught" else "confirm_escaped"
        confirm_label = "确认已经追上" if candidate == "caught" else "确认目标逃脱"
        decision_controls = f"""
          <p class="helper">确定性候选：<strong>{escape(candidate)}</strong>。系统不会自动结束追逐。</p>
          <div class="toolbar">
            <form method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/decision">
              <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
              <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
              <input type="hidden" name="decision" value="{confirm_value}" />
              <button class="button-button secondary" type="submit">{confirm_label}</button>
            </form>
            <form method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/decision">
              <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
              <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
              <input type="hidden" name="decision" value="continue" />
              <button class="button-button ghost" type="submit">继续追逐一轮</button>
            </form>
          </div>
        """
    return f"""
      <article id="keeper-chase-control" class="list-card">
        <div class="list-head">
          <h3>追逐流程</h3>
          <span class="tag warn">第 {escape(str(chase.get('round_number') or 1))} 轮</span>
        </div>
        <ul class="meta-list">
          <li>目标：{escape(str(chase.get('quarry_name') or '—'))}（MOV {escape(str(chase.get('quarry_movement_rate') or '—'))}）</li>
          <li>当前距离：{escape(str(chase.get('current_gap') or 0))} / 逃脱边界 {escape(str(chase.get('escape_threshold') or '—'))}</li>
          <li>障碍：{escape(str(chase.get('obstacle_label') or '—'))} / {escape(str(chase.get('difficulty') or 'regular'))}</li>
          <li>状态：{escape(chase_status)}</li>
        </ul>
        <ul class="meta-list">{pursuer_lines}</ul>
        <details><summary>最近追逐动作</summary><ul class="meta-list">{recent_actions}</ul></details>
        {decision_controls}
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/decision">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
          <input type="hidden" name="decision" value="abort" />
          <button class="button-button ghost" type="submit">Keeper 中止追逐</button>
        </form>
      </article>
    """


def _render_investigator_chase_controls(
    *,
    session_id: str,
    viewer_id: str,
    view: dict[str, Any],
    skill_options: list[tuple[str, int]],
    session_status: str,
) -> str:
    chase = view.get("chase_context") or {}
    if not chase:
        return ""
    chase_status = str(chase.get("status") or "")
    pursuer = next(
        (
            item
            for item in chase.get("pursuers") or []
            if isinstance(item, dict) and item.get("actor_id") == viewer_id
        ),
        None,
    )
    acted = viewer_id in {str(item) for item in chase.get("acted_actor_ids") or []}
    skill_option_html = "".join(
        f'<option value="{escape(skill_name)}">{escape(skill_name)}（{escape(str(score))}）</option>'
        for skill_name, score in skill_options
        if score > 0
    )
    action_html = ""
    if chase_status == "active" and pursuer is not None and not acted:
        if session_status == SessionStatus.ACTIVE.value and skill_option_html:
            action_html = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/action">
                <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                <label>由你选择本轮使用的技能<select name="skill_name">{skill_option_html}</select></label>
                <button class="button-button secondary" type="submit">进行本轮追逐检定</button>
              </form>
              <p class="helper">AI 不会替你选择技能或行动；系统只记录确定性掷骰与距离变化。</p>
            """
        else:
            action_html = '<p class="empty">当前没有可用于追逐的技能，或会话未处于进行中。</p>'
    elif chase_status == "awaiting_keeper_resolution":
        action_html = '<p class="empty">追逐已到达边界，等待 Keeper 确认、继续或中止。</p>'
    elif chase_status in {"caught", "escaped", "aborted"}:
        action_html = f'<p class="empty">追逐已结束：{escape(chase_status)}</p>'
    elif pursuer is None:
        action_html = '<p class="empty">你不是这场追逐的追逐者，可以观察公开进展。</p>'
    elif acted:
        action_html = '<p class="empty">你本轮已经行动，正在等待其他调查员或 Keeper。</p>'
    else:
        action_html = f'<p class="empty">追逐状态：{escape(chase_status or "unknown")}</p>'
    return f"""
      <section id="investigator-chase-control" class="surface">
        <div class="surface-header">
          <div><h2>追逐现场</h2><p>每名调查员独立行动；追上或逃脱由 Keeper 最终确认。</p></div>
          <span class="tag warn">第 {escape(str(chase.get('round_number') or 1))} 轮</span>
        </div>
        <div class="metric-grid">
          <article class="metric"><p class="metric-label">目标</p><strong>{escape(str(chase.get('quarry_name') or '—'))}</strong><span>MOV {escape(str(chase.get('quarry_movement_rate') or '—'))}</span></article>
          <article class="metric"><p class="metric-label">当前距离</p><strong>{escape(str(chase.get('current_gap') or 0))}</strong><span>逃脱边界 {escape(str(chase.get('escape_threshold') or '—'))}</span></article>
          <article class="metric"><p class="metric-label">你的 MOV</p><strong>{escape(str((pursuer or {}).get('movement_rate') or '—'))}</strong><span>{'追逐者' if pursuer else '观察者'}</span></article>
        </div>
        <p>当前障碍：{escape(str(chase.get('obstacle_label') or '—'))} · 难度 {escape(str(chase.get('difficulty') or 'regular'))}</p>
        {action_html}
      </section>
    """


def _demo_outcome_source_ids(structured_action: dict[str, Any]) -> tuple[str, ...]:
    raw_ids = structured_action.get("source_player_action_ids")
    if isinstance(raw_ids, list):
        normalized = tuple(
            value.strip()
            for item in raw_ids
            if (value := str(item).strip())
        )
        if normalized:
            return normalized
    legacy_id = str(structured_action.get("source_player_action_id") or "").strip()
    return (legacy_id,) if legacy_id else ()


def _fog_harbor_snapshot_round_actions(
    snapshot: dict[str, Any],
) -> list[dict[str, Any]]:
    resolved_source_ids = {
        source_id
        for reviewed in snapshot.get("reviewed_actions") or []
        if isinstance(reviewed, dict)
        and reviewed.get("review_status") in {"approved", "edited"}
        and isinstance(reviewed.get("final_structured_action"), dict)
        and (reviewed.get("final_structured_action") or {}).get("type")
        == DEMO_DRAFT_ACTION_TYPE
        for source_id in _demo_outcome_source_ids(
            reviewed.get("final_structured_action") or {}
        )
    }
    return [
        action
        for action in snapshot.get("authoritative_actions") or []
        if isinstance(action, dict)
        and action.get("source_type") == "human_player"
        and isinstance(action.get("structured_action"), dict)
        and (action.get("structured_action") or {}).get("type") == "free_text_action"
        and str(action.get("action_id") or "") not in resolved_source_ids
    ]


def _fog_harbor_snapshot_round_rule_checks(
    snapshot: dict[str, Any],
    *,
    source_actions: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    source_action_ids = {
        str(action.get("action_id") or "") for action in source_actions
    }
    return {
        str(structured.get("source_player_action_id") or ""): action
        for action in snapshot.get("authoritative_actions") or []
        if isinstance(action, dict)
        and action.get("source_type") == "human_player"
        and isinstance(action.get("structured_action"), dict)
        and (structured := action.get("structured_action") or {}).get("type")
        == RULE_CHECK_RECEIPT_ACTION_TYPE
        and str(structured.get("source_player_action_id") or "")
        in source_action_ids
    }


def _render_keeper_first_turn_human_surface(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
) -> str:
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    investigators = _human_investigators(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    combat_context = snapshot.get("combat_context") or {}
    current_actor_id = str(_active_combat_actor_id(combat_context) or "")
    current_actor = participant_by_id.get(current_actor_id) or {}
    focused_investigator = current_actor if current_actor_id else {}
    if not focused_investigator and investigators:
        focused_investigator = investigators[0]
    focused_investigator_name = str(
        focused_investigator.get("display_name")
        or focused_investigator.get("actor_id")
        or "尚未指定"
    )
    workflow = keeper_view.get("keeper_workflow") or {}
    active_prompts = [
        prompt
        for prompt in workflow.get("active_prompts") or []
        if isinstance(prompt, dict)
    ]
    visible_drafts = [
        draft
        for draft in keeper_view.get("visible_draft_actions") or []
        if isinstance(draft, dict) and draft.get("review_status") == "pending"
    ]
    current_keeper_task = (
        str(active_prompts[0].get("prompt_text") or "").strip()
        if active_prompts
        else "查看桌面状态并决定下一步"
    )
    if not current_keeper_task:
        current_keeper_task = "查看桌面状态并决定下一步"
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    current_phase = str(beat_title or current_scene or "会话准备")
    review_status = (
        f"{len(visible_drafts)} 条草稿待人工审查"
        if visible_drafts
        else "当前没有待审 AI 草稿"
    )
    recent_events = [
        event
        for event in reversed(list(keeper_view.get("visible_events") or []))
        if isinstance(event, dict)
    ]
    is_fog_harbor = (
        (snapshot.get("scenario") or {}).get("scenario_id") == FOG_HARBOR_SCENARIO_ID
    )
    session_status = str(snapshot.get("status") or SessionStatus.PLANNED.value)
    unresolved_demo_clues = [
        clue
        for clue in (snapshot.get("scenario") or {}).get("clues") or []
        if isinstance(clue, dict) and clue.get("status") == "undiscovered"
    ]
    current_round_actions = _fog_harbor_snapshot_round_actions(snapshot)
    current_round_rule_checks = _fog_harbor_snapshot_round_rule_checks(
        snapshot,
        source_actions=current_round_actions,
    )
    generic_pending_actions = [
        action
        for action in (snapshot.get("player_turn_status") or {}).get("pending_actions") or []
        if isinstance(action, dict)
    ]
    submitted_actor_ids = {
        str(action.get("actor_id") or "") for action in current_round_actions
    }
    waiting_investigators = [
        investigator
        for investigator in investigators
        if str(investigator.get("actor_id") or "") not in submitted_actor_ids
    ]
    if is_fog_harbor:
        if session_status != SessionStatus.ACTIVE.value:
            demo_turn_body = (
                "<p>先在下方 Lifecycle 区点击“开始本局”，再让 Investigator 提交行动。</p>"
                '<a class="button-link ghost" href="#keeper-live-controls">查看 Lifecycle</a>'
            )
        elif visible_drafts:
            demo_turn_body = (
                "<p>当前已有待审草稿。先完成编辑、批准或退回，不会重复生成。</p>"
                '<a class="button-link secondary" href="#keeper-draft-review">审查当前草稿</a>'
            )
        elif not unresolved_demo_clues:
            demo_turn_body = f"""
              <p>三条核心线索均已通过 Keeper 审查公开，本段受监督调查循环已完成。</p>
              <a class="button-link secondary" href="/app/sessions/{escape(session_id)}/recap">查看本局回顾</a>
              <p class="helper">下一幕由 Keeper 人工决定；系统不会自动继续场景或 table-loop。</p>
            """
        elif not current_round_actions:
            demo_turn_body = (
                f"<p>等待 Investigator 提交下一条行动声明；本轮 0/{len(investigators)} 人已提交。</p>"
                f'<a class="button-link ghost" href="/app/sessions/{escape(session_id)}">查看会话总览</a>'
            )
        else:
            action_item_parts: list[str] = []
            for action in current_round_actions:
                actor_id = str(action.get("actor_id") or "")
                participant = participant_by_id.get(actor_id) or {}
                display_name = str(
                    participant.get("display_name") or actor_id or "调查员"
                )
                source_action_id = str(action.get("action_id") or "")
                rule_check = current_round_rule_checks.get(source_action_id)
                rule_check_copy = ""
                if rule_check is not None:
                    structured = rule_check.get("structured_action") or {}
                    roll = structured.get("roll") or {}
                    rule_check_copy = (
                        '<span class="helper">规则回执：'
                        f"{escape(str(structured.get('check_label') or '检定'))} "
                        f"{escape(str(roll.get('total') or '—'))}/"
                        f"{escape(str(structured.get('target_value') or '—'))} · "
                        f"{escape(_roll_outcome_label(roll.get('outcome')))}；"
                        "叙事后果待审。</span>"
                    )
                action_item_parts.append(
                    f"<li><strong>{escape(display_name)}</strong>："
                    f"{escape(_excerpt(action.get('text'), limit=150))}"
                    f"{rule_check_copy}</li>"
                )
            action_items = "".join(action_item_parts)
            waiting_names = "、".join(
                str(
                    investigator.get("display_name")
                    or investigator.get("actor_id")
                    or "调查员"
                )
                for investigator in waiting_investigators
            )
            demo_turn_body = f"""
              <p>本轮已有 {len(current_round_actions)}/{len(investigators)} 名调查员提交行动。</p>
              <ul class="meta-list">{action_items}</ul>
              {
                  f'<p class="helper">尚未提交：{escape(waiting_names)}。Keeper 可以等待，也可以把他们视为本轮暂不行动并收束当前批次。</p>'
                  if waiting_names
                  else '<p class="helper">所有调查员均已提交，可以收束本轮。</p>'
              }
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/demo-turn-draft">
                <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
                <button class="button-button secondary" type="submit">收束当前行动并准备待审草稿</button>
              </form>
              <p class="helper">deterministic、0 provider call；草稿会保留全部来源行动，只在 Keeper 批准后应用共同线索效果。</p>
            """
        demo_turn_control = f"""
          <article id="keeper-demo-turn" class="keeper-next-action-card">
            <div>
              <p class="eyebrow">雾港钟声 · 下一步</p>
              <h3>汇总本轮调查员行动</h3>
              {demo_turn_body}
            </div>
          </article>
        """
    else:
        if generic_pending_actions:
            generic_turn_copy = (
                f"当前有 {len(generic_pending_actions)} 条调查员声明待裁定。"
                "可在下方 Keeper 正式叙事中勾选来源并记录公开或私密结果。"
            )
            generic_turn_heading = "裁定调查员本轮声明"
            generic_turn_link = "前往人工裁定"
            generic_optional_draft_link = ""
        else:
            generic_turn_copy = (
                "当前没有待裁定声明。让调查员从各自工作区提交下一步；"
                "也可直接记录独立场景叙事。"
            )
            generic_turn_heading = "等待调查员声明行动"
            generic_turn_link = "查看 Keeper 正式叙事"
            generic_optional_draft_link = f"""
              <a class="button-link ghost" href="/app/sessions/{escape(session_id)}/experimental-ai-demo#experimental-demo-one-shot-control">
                开始一轮人工监督草稿
              </a>
            """
        demo_turn_control = f"""
          <article id="keeper-demo-turn" class="keeper-next-action-card">
            <div>
              <p class="eyebrow">下一步建议 · 通用人工回合</p>
              <h3>{escape(generic_turn_heading)}</h3>
              <p>{escape(generic_turn_copy)}</p>
            </div>
            <a class="button-link secondary" href="#keeper-manual-narration">{escape(generic_turn_link)}</a>
            {generic_optional_draft_link}
            <p class="helper">不调用 provider；不自动应用线索、数值、场景或时钟效果。</p>
          </article>
        """
    return f"""
      <section id="keeper-first-turn-surface" class="surface keeper-first-turn-surface">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Human-guided Keeper turn</p>
            <h2>当前跑团状态</h2>
            <p>先确认当前阶段、行动焦点与待审草稿，再决定这一轮要推进什么。</p>
          </div>
          <span class="tag success">本地人工监督</span>
        </div>
        <div class="metric-grid">
          <article class="metric">
            <p class="metric-label">当前阶段</p>
            <strong>{escape(current_phase)}</strong>
            <span>{escape(current_scene)}</span>
          </article>
          <article class="metric">
            <p class="metric-label">当前角色 / 调查员</p>
            <strong>{escape(focused_investigator_name)}</strong>
            <span>{'战斗行动焦点' if current_actor_id else '当前调查员焦点'}</span>
          </article>
          <article class="metric">
            <p class="metric-label">当前主持人任务</p>
            <strong>{escape(_excerpt(current_keeper_task, limit=72))}</strong>
            <span>{escape(str(len(active_prompts)))} 个待处理提示</span>
          </article>
          <article class="metric">
            <p class="metric-label">审查状态</p>
            <strong>{escape(review_status)}</strong>
            <span>正式结果始终由 Keeper 决定</span>
          </article>
        </div>
        <div class="keeper-first-turn-grid">
          {demo_turn_control}
          <article id="keeper-review-explanation" class="keeper-review-note">
            <p class="eyebrow">人工审查说明</p>
            <h3>AI 只生成草稿</h3>
            <p>正式叙事、线索公开、状态推进都需要 Keeper 审查。</p>
            <a class="button-link ghost" href="#keeper-draft-review">查看待审草稿</a>
            <p class="helper">仅本地，不自动调用 provider，也不自动写入正式状态。</p>
          </article>
        </div>
        <section id="keeper-recent-table-events" class="keeper-recent-events">
          <div class="surface-header">
            <div>
              <h3>最近桌面事件</h3>
              <p>这里只展示当前 Keeper 已可见的真实事件，不补写或猜测游戏状态。</p>
            </div>
          </div>
          <div class="card-list">
            {_render_event_cards(recent_events, empty_text='暂无可显示事件；开始一轮人工监督草稿后会在这里看到可审查结果。', limit=3)}
          </div>
        </section>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <ul class="meta-list">
            <li>完整 session id：<code>{escape(session_id)}</code></li>
            <li>原始状态：<span class="mono">{escape(str(snapshot.get('status') or ''))}</span></li>
            <li>beat id：<span class="mono">{escape(str(beat_id or '无'))}</span></li>
            <li>current actor id：<span class="mono">{escape(current_actor_id or '无')}</span></li>
            <li>技术入口：one-shot-control / bounded / rerun / fresh</li>
          </ul>
        </details>
      </section>
    """


def _active_san_aftermath_payloads(
    actions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    cleared_ids = {
        str(structured.get("resolution_action_id") or "")
        for action in actions
        if isinstance((structured := action.get("structured_action")), dict)
        and structured.get("type") == KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE
    }
    payloads: list[dict[str, Any]] = []
    for action in actions:
        structured = action.get("structured_action")
        action_id = str(action.get("action_id") or "")
        if (
            not isinstance(structured, dict)
            or structured.get("type")
            != KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE
            or action_id in cleared_ids
            or action.get("source_type") != "manual_operator"
            or action.get("actor_type") != "keeper"
        ):
            continue
        try:
            duration_rounds = int(structured.get("duration_rounds") or 0)
        except (TypeError, ValueError):
            continue
        target_actor_id = str(structured.get("target_actor_id") or "").strip()
        target_actor_name = str(structured.get("target_actor_name") or "").strip()
        aftermath_label = str(structured.get("aftermath_label") or "").strip()
        temporary_condition = str(
            structured.get("temporary_condition") or ""
        ).strip()
        if (
            not action_id
            or not target_actor_id
            or not target_actor_name
            or not aftermath_label
            or not temporary_condition
            or duration_rounds < 1
        ):
            continue
        payloads.append(
            {
                "action_id": action_id,
                "target_actor_id": target_actor_id,
                "target_actor_name": target_actor_name,
                "aftermath_label": aftermath_label,
                "duration_rounds": duration_rounds,
                "temporary_condition": temporary_condition,
            }
        )
    return payloads


def _render_keeper_san_aftermath_workspace(
    *,
    session_id: str,
    operator_id: str,
    state_version: int,
    session_status: str,
    progress_state: dict[str, Any],
    authoritative_actions: list[dict[str, Any]],
    suggestions_by_prompt_id: dict[str, list[dict[str, Any]]],
) -> str:
    pending_prompts = [
        prompt
        for prompt in progress_state.get("queued_kp_prompts") or []
        if isinstance(prompt, dict)
        and prompt.get("category") == "san_aftermath"
        and prompt.get("status") in {"pending", "acknowledged"}
    ]
    prompt_cards: list[str] = []
    for prompt in pending_prompts:
        prompt_id = str(prompt.get("prompt_id") or "")
        target_name = str(prompt.get("san_actor_name") or "调查员")
        source_label = str(prompt.get("san_source_label") or "未知来源")
        previous_sanity = prompt.get("san_previous_sanity")
        current_sanity = prompt.get("san_current_sanity")
        loss_applied = prompt.get("san_loss_applied")
        suggestion_forms: list[str] = []
        if session_status != SessionStatus.COMPLETED.value:
            for item in suggestions_by_prompt_id.get(prompt_id) or []:
                label = str(item.get("label") or "").strip()
                duration = int(item.get("duration_rounds") or 0)
                if not label or duration < 1:
                    continue
                suggestion_forms.append(
                    f"""
                    <form method="post" action="/app/sessions/{escape(session_id)}/keeper/san-aftermath/{escape(prompt_id)}/resolve">
                      <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                      <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                      <input type="hidden" name="aftermath_label" value="{escape(label, quote=True)}" />
                      <input type="hidden" name="duration_rounds" value="{escape(str(duration))}" />
                      <button class="button-button secondary" type="submit">采用：{escape(label)} · {duration} 回合</button>
                    </form>
                    """
                )
        custom_form = ""
        if session_status != SessionStatus.COMPLETED.value:
            custom_form = f"""
              <form class="stack-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/san-aftermath/{escape(prompt_id)}/resolve">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <label>
                  Keeper 自定义表现
                  <input name="aftermath_label" maxlength="80" required placeholder="例如：偏执警觉" />
                </label>
                <label>
                  持续回合
                  <input type="number" name="duration_rounds" min="1" max="100" value="1" required />
                </label>
                <button class="button-button" type="submit">确认人工裁定</button>
              </form>
            """
        prompt_cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(target_name)} · 待裁定</h3>
                <span class="tag warn">SAN {escape(str(previous_sanity if previous_sanity is not None else '—'))} → {escape(str(current_sanity if current_sanity is not None else '—'))}</span>
              </div>
              <p><strong>来源：</strong>{escape(source_label)}</p>
              <p><strong>实际损失：</strong>{escape(str(loss_applied if loss_applied is not None else '—'))}</p>
              <p class="helper">系统不会随机决定疯狂表现。以下内容只是基于角色与场景的本地建议，必须由 Keeper 明确选择或改写。</p>
              <div class="toolbar">{''.join(suggestion_forms)}</div>
              {custom_form}
            </article>
            """
        )

    active_cards: list[str] = []
    for item in _active_san_aftermath_payloads(authoritative_actions):
        clear_form = ""
        if session_status != SessionStatus.COMPLETED.value:
            clear_form = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/san-aftermath/{escape(str(item['action_id']))}/clear">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <button class="button-button ghost" type="submit">结束该状态</button>
              </form>
            """
        active_cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(str(item['target_actor_name']))} · {escape(str(item['aftermath_label']))}</h3>
                <span class="tag">{escape(str(item['duration_rounds']))} 回合</span>
              </div>
              <p>{escape(str(item['temporary_condition']))}</p>
              <p class="helper">这是 Keeper 已确认的私密临时状态；不会自动倒计时，由 Keeper 在桌面叙事到达合适时点后明确结束。</p>
              {clear_form}
            </article>
            """
        )

    return f"""
      <section id="keeper-san-aftermath" class="surface">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Keeper 人工裁定</p>
            <h2>理智后续</h2>
            <p>记录大额冲击或短暂异常表现，但不让系统替 Keeper 决定角色如何行动。</p>
          </div>
          <span class="tag warn">待裁定 {len(prompt_cards)} · 生效中 {len(active_cards)}</span>
        </div>
        <div class="card-list">{''.join(prompt_cards) or '<p class="empty">当前没有待裁定的理智后续。</p>'}</div>
        <div class="divider"></div>
        <h3>生效中的临时状态</h3>
        <div class="card-list">{''.join(active_cards) or '<p class="empty">当前没有已确认的理智后续状态。</p>'}</div>
      </section>
    """


def _render_keeper_workspace_page(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
    checkpoints: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    runtime_assistance: dict[str, Any],
    san_aftermath_suggestions: dict[str, list[dict[str, Any]]],
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
    context_pack: dict[str, Any] | None = None,
    compressed_context: dict[str, Any] | None = None,
    narrative_note_value: str = "",
    narrative_completion_notice: str | None = None,
    narrative_result: LocalLLMAssistantResult | None = None,
    narrative_scope: dict[str, str] | None = None,
    selected_narrative_task: str | None = None,
    assistant_result: LocalLLMAssistantResult | None = None,
    assistant_scope: dict[str, str] | None = None,
    selected_assistant_task: str | None = None,
) -> HTMLResponse:
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    character_states = {
        str(actor_id): state
        for actor_id, state in (snapshot.get("character_states") or {}).items()
        if isinstance(state, dict)
    }
    workflow = keeper_view.get("keeper_workflow") or {}
    summary = workflow.get("summary") or {}
    progress_state = keeper_view.get("progress_state") or {}
    combat_context = snapshot.get("combat_context") or {}
    operator_id = _keeper_operator_id(snapshot)
    assistant_adoption = _keeper_assistant_adoption(
        assistant_result,
        assistant_scope=assistant_scope,
    )
    prompt_completion_notices, draft_completion_notices = _build_keeper_completion_notices(
        action_result,
    )
    pending_drafts = [
        draft
        for draft in keeper_view.get("visible_draft_actions") or []
        if isinstance(draft, dict) and draft.get("review_status") == "pending"
    ]
    keeper_authoritative_actions = [
        action
        for action in keeper_view.get("visible_authoritative_actions") or []
        if isinstance(action, dict)
    ]
    pending_san_check_prompts = _pending_san_check_prompt_payloads(
        keeper_authoritative_actions
    )
    push_check_workflow = _push_check_workflow_payloads(
        keeper_authoritative_actions
    )
    clue_share_workflow = _clue_share_workflow_payloads(
        keeper_authoritative_actions
    )
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    world_time = _world_time_state(snapshot)
    in_game_time = _world_time_label(world_time)
    combat_active = _combat_context_status(combat_context) == CombatStatus.ACTIVE.value
    turn_order = (combat_context.get("turn_order") or []) if combat_active else []
    next_actor = None
    if turn_order and combat_context.get("current_turn_index") is not None:
        current_index = int(combat_context.get("current_turn_index") or 0)
        next_actor_entry = turn_order[(current_index + 1) % len(turn_order)]
        next_actor = (participant_by_id.get(str(next_actor_entry.get("actor_id") or "")) or {}).get("display_name") or next_actor_entry.get("actor_id")
    suggestion_count = sum(len(items) for items in san_aftermath_suggestions.values())
    warning_cards = (
        "".join(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(str(item.get('code') or 'warning'))}</h3>
                <span class="tag warn">{escape(str(item.get('scope') or 'warning'))}</span>
              </div>
              <p>{escape(str(item.get('message') or ''))}</p>
            </article>
            """
            for item in warnings[:4]
        )
        if warnings
        else '<p class="empty">当前没有额外导入或外部引用告警。</p>'
    )
    keeper_head_actions = [
        ("会话总览", f"/app/sessions/{session_id}", "ghost"),
        ("资料", f"/app/knowledge?{urlencode({'session_id': session_id})}", "secondary"),
        ("人工监督草稿", f"/app/sessions/{session_id}/experimental-ai-demo", "ghost"),
        ("高级主持人详情", f"/playtest/sessions/{session_id}/keeper", ""),
    ]
    if (snapshot.get("scenario") or {}).get("scenario_id") == FOG_HARBOR_SCENARIO_ID:
        keeper_head_actions.insert(1, ("打开主持手册", "/app/scenario-scaffold#scenario-run-sheet", "secondary"))
    body = (
        _page_head(
            eyebrow="主持人工作区 / Keeper Workspace",
            title=f"{str(snapshot.get('keeper_name') or 'KP')} 的主持台",
            summary="查看当前桌面状态、选择下一步，并在任何 AI 草稿进入正式跑团前完成人工审查。",
            actions=keeper_head_actions,
        )
        + (
            '<div class="local-safety-banner">'
            "仅本地 · AI 草稿需人工审查 · 不自动写入正式状态 · 不自动调用 provider"
            "</div>"
        )
        + _notice_block(notice)
        + _detail_block(detail)
        + _render_keeper_operation_result(action_result)
        + _render_review_decision_feedback_panel(
            session_id=session_id,
            action_result=action_result,
            pending_draft_count=len(pending_drafts),
        )
        + _render_keeper_first_turn_human_surface(
            session_id=session_id,
            snapshot=snapshot,
            keeper_view=keeper_view,
        )
        + (
            '<details class="surface collapsible-surface">'
            '<summary class="collapsible-summary"><div>'
            '<p class="eyebrow">高级 / Debug</p>'
            '<h2>Keeper Operator Turn Snapshot</h2>'
            '<p>内部版本、索引、coverage 与 recovery 诊断默认折叠。</p>'
            '</div></summary><div class="collapsible-body">'
            + render_keeper_operator_turn_snapshot_panel(keeper_view)
            + "</div></details>"
        )
        + f"""
        <section id="keeper-live-controls" class="surface">
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">会话状态</p>
              <strong>{escape(_status_label(snapshot.get('status')))}</strong>
              <span>{escape(str(snapshot.get('status') or ''))}</span>
            </article>
            <article class="metric">
              <p class="metric-label">当前场景</p>
              <strong>{escape(current_scene)}</strong>
              <span>{escape(str(beat_id or '无'))} / {escape(str(beat_title or '未命名节点'))}</span>
            </article>
            <article class="metric">
              <p class="metric-label">游戏内时间</p>
              <strong>{escape(in_game_time)}</strong>
              <span>由 Keeper 明确推进</span>
            </article>
            <article class="metric">
              <p class="metric-label">Active Prompts</p>
              <strong>{escape(str(summary.get('active_prompt_count') or len(workflow.get('active_prompts') or [])))}</strong>
              <span>待 keeper 处理</span>
            </article>
            <article class="metric">
              <p class="metric-label">Objectives</p>
              <strong>{escape(str(summary.get('unresolved_objective_count') or len(workflow.get('unresolved_objectives') or [])))}</strong>
              <span>未完成目标</span>
            </article>
            <article class="metric">
              <p class="metric-label">Drafts</p>
              <strong>{escape(str(len(pending_drafts)))}</strong>
              <span>待审草稿</span>
            </article>
            <article class="metric">
              <p class="metric-label">San Follow-up</p>
              <strong>{escape(str(suggestion_count))}</strong>
              <span>人工裁定建议</span>
            </article>
            <article class="metric">
              <p class="metric-label">SAN Requests</p>
              <strong>{escape(str(len(pending_san_check_prompts)))}</strong>
              <span>待调查员执行</span>
            </article>
            <article class="metric">
              <p class="metric-label">Pushed Checks</p>
              <strong>{escape(str(len(push_check_workflow.get('pending_requests') or []) + len(push_check_workflow.get('pending_authorizations') or [])))}</strong>
              <span>等待决定或执行</span>
            </article>
            <article class="metric">
              <p class="metric-label">Clue Shares</p>
              <strong>{escape(str(len(clue_share_workflow.get('pending_requests') or [])))}</strong>
              <span>等待 Keeper 批准</span>
            </article>
          </div>
        </section>
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>主操作区</h2>
              <p>把 lifecycle、战斗、追逐与伤势 follow-up 直接收进 Keeper workspace，不再只给散链接。</p>
            </div>
          </div>
          <div class="surface-grid">
            {_render_keeper_lifecycle_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_world_time_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_scene_transition_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_group_skill_check_controls(session_id=session_id, snapshot=snapshot, push_check_workflow=push_check_workflow)}
            {_render_keeper_narration_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_clue_discovery_resolution_controls(session_id=session_id, snapshot=snapshot, push_check_workflow=push_check_workflow)}
            {_render_keeper_clue_reveal_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_npc_social_resolution_controls(session_id=session_id, snapshot=snapshot, push_check_workflow=push_check_workflow)}
            {_render_keeper_npc_state_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_purchase_controls(session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id)}
            {_render_keeper_development_controls(session_id=session_id, snapshot=snapshot)}
            {_render_keeper_combat_controls(session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id)}
            {_render_keeper_chase_controls(session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id)}
            {_render_keeper_san_check_controls(session_id=session_id, snapshot=snapshot, pending_prompts=pending_san_check_prompts)}
            {_render_keeper_push_check_controls(session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id, workflow=push_check_workflow)}
            {_render_keeper_clue_share_controls(session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id, workflow=clue_share_workflow)}
            <article class="list-card">
              <div class="list-head">
                <h3>Prompt / Rules / Knowledge</h3>
                <span class="tag">{escape(str(len(workflow.get('active_prompts') or [])))}</span>
              </div>
              <p>待处理 prompt、规则查询和知识资料继续挂在同一工作区，复杂内容保留旧页承接。</p>
              <div class="toolbar">
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#prompt-targets">处理 prompts</a>
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/rules">规则查询</a>
                <a class="button-link secondary" href="/app/knowledge?{escape(urlencode({'session_id': session_id}), quote=True)}">打开 Knowledge</a>
              </div>
            </article>
          </div>
        </section>
        <section class="content-grid">
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>待处理事项</h2>
                  <p>先把 prompt / draft / objective 的优先级常驻，不再埋在大段页面里。</p>
                </div>
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#attention">旧版 attention</a>
              </div>
              <div class="surface-grid">
                <article class="list-card">
                  <div class="list-head">
                    <h3>KP Prompts</h3>
                    <span class="tag">{escape(str(len(workflow.get('active_prompts') or [])))}</span>
                  </div>
                  <div class="card-list">
                    {_render_prompt_cards(
                        list(workflow.get('active_prompts') or []),
                        snapshot=snapshot,
                        session_id=session_id,
                        operator_id=operator_id,
                        completion_notices=prompt_completion_notices,
                        assistant_scope=assistant_scope,
                        assistant_adoption=assistant_adoption,
                    )}
                  </div>
                </article>
                <article id="keeper-draft-review" class="list-card">
                  <div class="list-head">
                    <div>
                      <p class="eyebrow">Keeper review gate</p>
                      <h3>AI 草稿审查</h3>
                    </div>
                    <span class="tag warn">草稿 · 需 Keeper 审查</span>
                  </div>
                  <p class="review-boundary-copy">AI 草稿不是正式结果；Keeper 审查后才可进入桌面叙事。</p>
                  <p class="helper">不会自动写入正式状态。当前有 {escape(str(len(pending_drafts)))} 条待审草稿。</p>
                  <div class="card-list">
                    {_render_draft_cards(
                        pending_drafts,
                        snapshot=snapshot,
                        session_id=session_id,
                        reviewer_id=operator_id,
                        current_state_version=keeper_view.get('state_version'),
                        completion_notices=draft_completion_notices,
                        assistant_scope=assistant_scope,
                      assistant_adoption=assistant_adoption,
                    )}
                  </div>
                  <details class="web-shell-advanced">
                    <summary>高级 / Debug</summary>
                    <p>Legacy section: Draft Review</p>
                  </details>
                </article>
              </div>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>控场摘要</h2>
                  <p>目标推进、beat 位置、当前 scene context 都放在同一块查看。</p>
                </div>
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#live-control">旧版控场页段</a>
              </div>
              <div class="surface-grid">
                <article class="list-card">
                  <h3>当前 scene / beat</h3>
                  <ul class="meta-list">
                    <li>场景：{escape(current_scene)}</li>
                    <li>beat：<span class="mono">{escape(str(beat_id or '无'))}</span></li>
                    <li>beat 标题：{escape(str(beat_title or '未命名节点'))}</li>
                    <li>完成目标历史：{escape(str(len(progress_state.get('completed_objective_history') or [])))}</li>
                    <li>最近 beat 变更：{escape(str(len(progress_state.get('transition_history') or [])))}</li>
                  </ul>
                </article>
                <article class="list-card">
                  <h3>Workflow Summary</h3>
                  <div class="card-list">
                    {
                        ''.join(
                            f'<p>{escape(str(line))}</p>'
                            for line in (summary.get('summary_lines') or [])[:5]
                        )
                        or '<p class="empty">当前没有额外 workflow 摘要。</p>'
                    }
                  </div>
                </article>
              </div>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>战斗与伤势</h2>
                  <p>combat / wound / first aid 不是独立孤岛，而是 keeper 工作区的常驻操作层。</p>
                </div>
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#combat-flow">旧版战斗骨架</a>
              </div>
              <div class="surface-grid">
                <article class="list-card">
                  <h3>Combat Context</h3>
                  <ul class="meta-list">
                    <li>状态：{escape(_combat_context_display_label(combat_context, participant_by_id=participant_by_id))}</li>
                    <li>当前行动者：{escape(str(_active_combat_actor_id(combat_context) or '无'))}</li>
                    <li>下一位：{escape(str(next_actor or '无'))}</li>
                    <li>回合：{escape(str(combat_context.get('round_number') or '—'))}</li>
                    <li>参与顺序数：{escape(str(len(turn_order)))}</li>
                  </ul>
                  <div class="toolbar">
                    <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}/keeper#combat-flow">去旧版开始 / 推进战斗</a>
                  </div>
                </article>
                <article class="list-card">
                  <h3>Wound Follow-up</h3>
                  <div class="card-list">
                        {_render_wound_cards(
                            character_states=character_states,
                            participant_by_id=participant_by_id,
                            session_id=session_id,
                            operator_id=_keeper_operator_id(snapshot),
                            state_version=int(snapshot.get("state_version") or 0),
                            recovery_blocked_reason=_keeper_wound_recovery_blocker(snapshot),
                        )}
                  </div>
                </article>
                <article class="list-card" id="magic-point-recovery">
                  <h3>魔法值自然恢复</h3>
                  <p class="helper">Keeper 只确认已经经过的游戏内小时；系统按 POW 确定性恢复 MP。这里不会自动推进场景时钟，也不会改动 HP、SAN、Luck 或角色状态。</p>
                  <p class="meta-line">规则锚点：COC7 核心规则书 v1.2.1 · p146；空白人物卡 T10–T12。</p>
                  <div class="card-list">
                    {_render_magic_point_recovery_cards(
                        character_states=character_states,
                        participant_by_id=participant_by_id,
                        session_id=session_id,
                            operator_id=_keeper_operator_id(snapshot),
                            state_version=int(snapshot.get("state_version") or 0),
                            recovery_blocked_reason=_keeper_wound_recovery_blocker(snapshot),
                            world_time=world_time,
                        )}
                  </div>
                </article>
              </div>
            </section>
          </div>
          <div class="card-list">
            {
                _render_keeper_compressed_context_block(compressed_context=compressed_context)
                if compressed_context is not None
                else ""
            }
            {
                _render_keeper_context_pack_block(context_pack=context_pack)
                if context_pack is not None
                else ""
            }
            {_render_keeper_narrative_scaffolding(
                session_id=session_id,
                snapshot=snapshot,
                context_pack=context_pack,
                compressed_context=compressed_context,
                narrative_note_value=narrative_note_value,
                narrative_completion_notice=narrative_completion_notice,
                narrative_result=narrative_result,
                narrative_scope=narrative_scope,
                selected_narrative_task=selected_narrative_task,
            )}
            {_render_local_llm_assistant_panel(
                title="Keeper Assistant",
                description="可选的本地 LLM 辅助块，只基于当前 keeper 工作区摘要生成非权威建议或草稿。",
                action=f"/app/sessions/{session_id}/keeper/assistant",
                tasks=KEEPER_ASSISTANT_TASKS,
                selected_task=selected_assistant_task,
                result=assistant_result,
                hidden_fields={"narrative_note": narrative_note_value},
                extra_output_html=_render_assistant_draft_source(
                    assistant_scope=assistant_scope,
                    assistant_adoption=assistant_adoption,
                ),
            )}
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>规则与知识辅助</h2>
                  <p>保留 keeper runtime assistance，但把它放进右侧常驻辅助栏。</p>
                </div>
              </div>
              {_render_runtime_assistance(runtime_assistance, session_id=session_id)}
            </section>
            {_render_keeper_san_aftermath_workspace(
                session_id=session_id,
                operator_id=operator_id,
                state_version=int(snapshot.get('state_version') or 0),
                session_status=str(snapshot.get('status') or ''),
                progress_state=progress_state,
                authoritative_actions=[
                    action
                    for action in keeper_view.get('visible_authoritative_actions') or []
                    if isinstance(action, dict)
                ],
                suggestions_by_prompt_id=san_aftermath_suggestions,
            )}
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>会话工具</h2>
                  <p>checkpoint / export / warning 仍走现有服务层和旧页面。</p>
                </div>
              </div>
              <div class="metric-grid">
                <article class="metric">
                  <p class="metric-label">Checkpoints</p>
                  <strong>{escape(str(len(checkpoints)))}</strong>
                  <span>当前分支点</span>
                </article>
                <article class="metric">
                  <p class="metric-label">Warnings</p>
                  <strong>{escape(str(len(warnings)))}</strong>
                  <span>导入或引用告警</span>
                </article>
              </div>
              <div class="toolbar">
                <a class="button-link ghost" href="/playtest/sessions/{escape(session_id)}">Checkpoint 页面</a>
                <a class="button-link ghost" href="/sessions/{escape(session_id)}/snapshot">Snapshot JSON</a>
                <a class="button-link ghost" href="/sessions/{escape(session_id)}/export">Keeper Export JSON</a>
              </div>
              <div class="divider"></div>
              <div class="card-list">{warning_cards}</div>
            </section>
          </div>
        </section>
        """
    )
    return render_web_app_shell(
        title=f"Session {session_id} Keeper Workspace",
        sidebar_html=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body_html=body,
    )


def _render_clue_cards(clues: list[dict[str, Any]]) -> str:
    if not clues:
        return '<p class="empty">当前没有对你可见的线索。</p>'
    return "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(clue.get('title') or clue.get('clue_id') or '线索'))}</h3>
            <span class="tag">{escape(str(clue.get('status') or 'visible'))}</span>
          </div>
          <p>{escape(_excerpt(clue.get('text'), limit=140))}</p>
        </article>
        """
        for clue in clues[:6]
        if isinstance(clue, dict)
    )


def _render_private_notes(
    private_state: dict[str, Any],
    character_state: dict[str, Any],
) -> str:
    lines = [
        *[str(item) for item in private_state.get("private_notes") or []][:3],
        *[str(item) for item in character_state.get("private_notes") or []][:2],
    ]
    if not lines:
        return '<p class="empty">当前没有可见的私有备注。</p>'
    return "".join(f"<p>{escape(line)}</p>" for line in lines)


def _pending_san_check_prompt_payloads(
    actions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    closed_prompt_ids: set[str] = set()
    for action in actions:
        if not isinstance(action, dict):
            continue
        structured = action.get("structured_action")
        if not isinstance(structured, dict) or structured.get("type") not in {
            DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
            KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
        }:
            continue
        prompt_action_id = str(structured.get("san_check_prompt_action_id") or "").strip()
        if prompt_action_id:
            closed_prompt_ids.add(prompt_action_id)

    pending: list[dict[str, Any]] = []
    for action in actions:
        if not isinstance(action, dict):
            continue
        structured = action.get("structured_action")
        action_id = str(action.get("action_id") or "").strip()
        if (
            not action_id
            or action_id in closed_prompt_ids
            or action.get("source_type") != "manual_operator"
            or action.get("actor_type") != "keeper"
            or not isinstance(structured, dict)
            or structured.get("type") != KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE
        ):
            continue
        pending.append(
            {
                "action_id": action_id,
                "target_actor_id": str(structured.get("target_actor_id") or ""),
                "source_label": str(structured.get("source_label") or ""),
                "success_loss": str(structured.get("success_loss") or ""),
                "failure_loss": str(structured.get("failure_loss") or ""),
                "requested_at_state_version": int(
                    structured.get("requested_at_state_version") or 0
                ),
                "keeper_authorized": bool(structured.get("keeper_authorized")),
                "player_parameters_locked": bool(
                    structured.get("player_parameters_locked")
                ),
            }
        )
    return pending


def _push_check_workflow_payloads(
    actions: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    actions_by_id = {
        str(action.get("action_id") or ""): action
        for action in actions
        if isinstance(action, dict) and action.get("action_id")
    }
    rule_receipts = {
        action_id: action
        for action_id, action in actions_by_id.items()
        if action.get("source_type") == "human_player"
        and action.get("actor_type") == "investigator"
        and isinstance(action.get("structured_action"), dict)
        and action["structured_action"].get("type")
        == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
    }
    requests = {
        action_id: action
        for action_id, action in actions_by_id.items()
        if isinstance(action.get("structured_action"), dict)
        and action["structured_action"].get("type")
        == INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE
    }
    decisions_by_request_id: dict[str, dict[str, Any]] = {}
    for action in actions_by_id.values():
        structured = action.get("structured_action")
        if not isinstance(structured, dict) or structured.get("type") not in {
            KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE,
            KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE,
        }:
            continue
        request_action_id = str(structured.get("push_request_action_id") or "")
        if request_action_id:
            decisions_by_request_id[request_action_id] = action
    pushed_by_authorization_id = {
        str(action["structured_action"].get("push_authorization_action_id") or ""): action
        for action in actions_by_id.values()
        if isinstance(action.get("structured_action"), dict)
        and action["structured_action"].get("type")
        == DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
    }
    cancelled_authorization_ids = {
        str(action["structured_action"].get("push_authorization_action_id") or "")
        for action in actions_by_id.values()
        if isinstance(action.get("structured_action"), dict)
        and action["structured_action"].get("type")
        == KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE
    }
    requested_receipt_ids = {
        str(action["structured_action"].get("rule_check_receipt_action_id") or "")
        for action in requests.values()
    }
    luck_resolved_receipt_ids = {
        str(action["structured_action"].get("rule_check_receipt_action_id") or "")
        for action in actions_by_id.values()
        if isinstance(action.get("structured_action"), dict)
        and action["structured_action"].get("type")
        == DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE
    }

    def receipt_payload(action: dict[str, Any]) -> dict[str, Any]:
        structured = action.get("structured_action") or {}
        roll = structured.get("roll") if isinstance(structured.get("roll"), dict) else {}
        return {
            "action_id": str(action.get("action_id") or ""),
            "actor_id": str(action.get("actor_id") or ""),
            "check_kind": str(structured.get("check_kind") or ""),
            "check_label": str(structured.get("check_label") or ""),
            "target_value": int(structured.get("target_value") or 0),
            "roll_total": int(roll.get("total") or 0),
            "outcome": str(roll.get("outcome") or ""),
            "success": bool(structured.get("success")),
            "bonus_dice": int(structured.get("bonus_dice") or 0),
            "penalty_dice": int(structured.get("penalty_dice") or 0),
        }

    eligible = [
        receipt_payload(receipt)
        for receipt_id, receipt in rule_receipts.items()
        if receipt_id not in requested_receipt_ids
        and receipt_id not in luck_resolved_receipt_ids
        and not bool(receipt["structured_action"].get("success"))
        and not bool(receipt["structured_action"].get("pushed"))
        and receipt["structured_action"].get("check_kind") in {"skill", "attribute"}
    ]
    pending_requests: list[dict[str, Any]] = []
    pending_authorizations: list[dict[str, Any]] = []
    for request_action_id, request_action in requests.items():
        request_structured = request_action.get("structured_action") or {}
        receipt_id = str(
            request_structured.get("rule_check_receipt_action_id") or ""
        )
        receipt = rule_receipts.get(receipt_id)
        if receipt is None:
            continue
        item = {
            "action_id": request_action_id,
            "actor_id": str(request_action.get("actor_id") or ""),
            "justification": str(request_structured.get("justification") or ""),
            "receipt": receipt_payload(receipt),
        }
        decision = decisions_by_request_id.get(request_action_id)
        if decision is None:
            pending_requests.append(item)
            continue
        decision_structured = decision.get("structured_action") or {}
        if (
            decision_structured.get("type")
            != KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE
            or str(decision.get("action_id") or "") in pushed_by_authorization_id
            or str(decision.get("action_id") or "") in cancelled_authorization_ids
        ):
            continue
        pending_authorizations.append(
            {
                **item,
                "authorization_action_id": str(decision.get("action_id") or ""),
                "failure_consequence": str(
                    decision_structured.get("failure_consequence") or ""
                ),
                "authorized_at_state_version": int(
                    decision_structured.get("authorized_at_state_version") or 0
                ),
            }
        )
    return {
        "eligible_receipts": eligible,
        "pending_requests": pending_requests,
        "pending_authorizations": pending_authorizations,
    }


def _clue_share_workflow_payloads(
    actions: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    requests: dict[str, dict[str, Any]] = {}
    decisions: dict[str, dict[str, Any]] = {}
    for action in actions:
        if not isinstance(action, dict):
            continue
        structured = action.get("structured_action")
        if not isinstance(structured, dict):
            continue
        action_type = structured.get("type")
        action_id = str(action.get("action_id") or "").strip()
        if not action_id:
            continue
        if action_type == INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE:
            requests[action_id] = action
        elif action_type in {
            KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
            KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
        }:
            request_action_id = str(
                structured.get("clue_share_request_action_id") or ""
            ).strip()
            if request_action_id:
                decisions[request_action_id] = action

    def payload(action: dict[str, Any]) -> dict[str, Any]:
        structured = action.get("structured_action") or {}
        return {
            "action_id": str(action.get("action_id") or ""),
            "actor_id": str(
                structured.get("source_actor_id") or action.get("actor_id") or ""
            ),
            "clue_id": str(structured.get("clue_id") or ""),
            "clue_title": str(structured.get("clue_title") or "未命名线索"),
            "target_actor_ids": [
                str(actor_id)
                for actor_id in structured.get("target_actor_ids") or []
                if str(actor_id).strip()
            ],
            "share_note": str(structured.get("share_note") or ""),
        }

    pending_requests: list[dict[str, Any]] = []
    decided_requests: list[dict[str, Any]] = []
    for request_action_id, request_action in requests.items():
        item = payload(request_action)
        decision_action = decisions.get(request_action_id)
        if decision_action is None:
            pending_requests.append(item)
            continue
        decision_structured = decision_action.get("structured_action") or {}
        decided_requests.append(
            {
                **item,
                "decision_action_id": str(decision_action.get("action_id") or ""),
                "decision": str(decision_structured.get("decision") or ""),
                "keeper_note": str(decision_structured.get("keeper_note") or ""),
                "visibility_changed": bool(
                    decision_structured.get("visibility_changed")
                ),
            }
        )
    for request_action_id, decision_action in decisions.items():
        if request_action_id in requests:
            continue
        decision_structured = decision_action.get("structured_action") or {}
        decided_requests.append(
            {
                **payload(decision_action),
                "action_id": request_action_id,
                "decision_action_id": str(decision_action.get("action_id") or ""),
                "decision": str(decision_structured.get("decision") or ""),
                "keeper_note": str(decision_structured.get("keeper_note") or ""),
                "visibility_changed": bool(
                    decision_structured.get("visibility_changed")
                ),
            }
        )
    return {
        "pending_requests": pending_requests,
        "decided_requests": decided_requests,
    }


def _luck_spend_workflow_payloads(
    actions: list[dict[str, Any]],
    *,
    current_luck: int,
) -> list[dict[str, Any]]:
    closed_receipt_ids: set[str] = set()
    for action in actions:
        structured = action.get("structured_action")
        if not isinstance(structured, dict) or structured.get("type") not in {
            INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
            DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
            DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
        }:
            continue
        receipt_id = str(structured.get("rule_check_receipt_action_id") or "")
        if receipt_id:
            closed_receipt_ids.add(receipt_id)

    opportunities: list[dict[str, Any]] = []
    for action in actions:
        structured = action.get("structured_action")
        if (
            action.get("source_type") != "human_player"
            or action.get("actor_type") != "investigator"
            or not isinstance(structured, dict)
            or structured.get("type")
            != DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
            or structured.get("check_kind") not in {"skill", "attribute"}
            or bool(structured.get("success"))
            or bool(structured.get("pushed"))
        ):
            continue
        action_id = str(action.get("action_id") or "")
        roll = structured.get("roll")
        if (
            not action_id
            or action_id in closed_receipt_ids
            or not isinstance(roll, dict)
            or str(roll.get("outcome") or "") != "failure"
        ):
            continue
        roll_total = int(roll.get("total") or 0)
        target_value = int(structured.get("target_value") or 0)
        luck_cost = roll_total - target_value
        if not 1 <= luck_cost <= 99:
            continue
        opportunities.append(
            {
                "action_id": action_id,
                "actor_id": str(action.get("actor_id") or ""),
                "check_label": str(structured.get("check_label") or "检定"),
                "roll_total": roll_total,
                "target_value": target_value,
                "luck_cost": luck_cost,
                "current_luck": current_luck,
                "affordable": current_luck >= luck_cost,
            }
        )
    return opportunities


def _render_investigator_operation_result(action_result: dict[str, Any] | None) -> str:
    if not action_result:
        return ""
    kind = str(action_result.get("kind") or "")
    payload = action_result.get("payload") or {}
    roll = payload.get("roll") or {}
    if kind == "player_action":
        action = payload.get("authoritative_action") or {}
        return _render_feedback_panel(
            title="行动已提交给 Keeper",
            lines=[
                str(payload.get("message") or "行动声明已记录。"),
                f"你的声明：{action.get('text') or '—'}",
                "下一步：等待 Keeper 准备并审查结果草稿。",
                "当前没有自动调用 provider，也没有自动裁定线索或场景结果。",
            ],
        )
    if kind == "skill_check":
        return _render_feedback_panel(
            title="最近一次技能检定",
            lines=[
                str(payload.get("message") or ""),
                f"技能：{payload.get('skill_name') or '—'} / {payload.get('skill_value') or '—'}",
                f"掷骰：{roll.get('total') or '—'} / {_roll_outcome_label(roll.get('outcome'))}",
                f"成功：{_bool_label(payload.get('success'))}",
            ],
        )
    if kind == "attribute_check":
        return _render_feedback_panel(
            title="最近一次属性检定",
            lines=[
                str(payload.get("message") or ""),
                f"属性：{payload.get('attribute_name') or '—'} / {payload.get('attribute_value') or '—'}",
                f"掷骰：{roll.get('total') or '—'} / {_roll_outcome_label(roll.get('outcome'))}",
                f"成功：{_bool_label(payload.get('success'))}",
            ],
        )
    if kind == "chase_action":
        chase = payload.get("chase_context") or {}
        return _render_feedback_panel(
            title="本轮追逐检定",
            lines=[
                str(payload.get("message") or ""),
                f"技能：{payload.get('skill_name') or '—'} / {payload.get('skill_value') or '—'}",
                f"掷骰：{roll.get('total') or '—'} / {_roll_outcome_label(roll.get('outcome'))}",
                f"符合当前难度：{_bool_label(payload.get('effective_success'))}",
                f"距离：{payload.get('gap_before')} → {payload.get('gap_after')}",
                f"追逐状态：{chase.get('status') or '—'}",
            ],
        )
    if kind == "san_check":
        return _render_feedback_panel(
            title="最近一次理智检定",
            lines=[
                str(payload.get("message") or ""),
                f"来源：{payload.get('source_label') or '—'}",
                f"掷骰：{roll.get('total') or '—'} / {_roll_outcome_label(roll.get('outcome'))}",
                f"SAN：{payload.get('previous_sanity') if payload.get('previous_sanity') is not None else '—'} -> {payload.get('current_sanity') if payload.get('current_sanity') is not None else '—'}",
                f"实际损失：{payload.get('applied_sanity_loss') if payload.get('applied_sanity_loss') is not None else '—'}",
                "叙事与疯狂状态后续仍由 Keeper 审查。",
            ],
        )
    if kind == "melee_attack":
        return _render_feedback_panel(
            title="最近一次近战攻击",
            lines=[
                str(payload.get("message") or ""),
                f"目标：{payload.get('target_actor_name') or '—'}",
                f"攻击：{payload.get('attack_label') or '—'} / {payload.get('attack_target_value') or '—'}",
                f"防御：{_defense_mode_label(payload.get('defense_mode'))} / {payload.get('defense_label') or '—'}",
                f"结果：{_attack_resolution_label(payload.get('attack_resolution'))}",
            ],
        )
    if kind == "ranged_attack":
        return _render_feedback_panel(
            title="最近一次远程攻击",
            lines=[
                str(payload.get("message") or ""),
                f"目标：{payload.get('target_actor_name') or '—'}",
                f"攻击：{payload.get('attack_label') or '—'} / {payload.get('attack_target_value') or '—'}",
                f"修正：{payload.get('modifier_label') or '普通攻击'}",
                f"结果：{_attack_resolution_label(payload.get('attack_resolution'))}",
            ],
        )
    if kind == "damage_resolution":
        return _render_feedback_panel(
            title="最近一次伤害结算",
            lines=[
                str(payload.get("message") or ""),
                f"目标：{payload.get('target_actor_name') or '—'}",
                f"伤害：{payload.get('damage_expression') or '—'}",
                f"最终伤害：{payload.get('final_damage') or '—'}",
                f"HP：{payload.get('hp_before') or '—'} -> {payload.get('hp_after') or '—'}",
                f"需 KP follow-up：{_bool_label(payload.get('kp_follow_up_required'))}",
            ],
        )
    if kind == "first_aid":
        return _render_feedback_panel(
            title="最近一次急救",
            lines=[
                str(payload.get("message") or ""),
                f"目标：{payload.get('target_actor_name') or '—'}",
                f"技能：{payload.get('skill_name') or '—'} / {payload.get('skill_value') or '—'}",
                f"掷骰：{roll.get('total') or '—'} / {_roll_outcome_label(roll.get('outcome'))}",
                f"状态：{payload.get('before_state_label') or '—'} -> {payload.get('after_state_label') or '—'}",
            ],
        )
    if kind == "skill_development":
        record = payload.get("record") or {}
        improvement_roll = record.get("improvement_roll") or {}
        return _render_feedback_panel(
            title="技能成长已处理",
            lines=[
                str(payload.get("message") or ""),
                f"技能：{record.get('skill_name') or '—'}",
                f"成长检定：{improvement_roll.get('total') or '—'} / {record.get('skill_before') if record.get('skill_before') is not None else '—'}",
                f"技能值：{record.get('skill_before') if record.get('skill_before') is not None else '—'} -> {record.get('skill_after') if record.get('skill_after') is not None else '—'}",
                f"90+ 理智奖励：+{record.get('sanity_recovered') or 0}",
            ],
        )
    if kind == "luck_recovery":
        record = payload.get("record") or {}
        recovery_roll = record.get("recovery_roll") or {}
        return _render_feedback_panel(
            title="幸运恢复已处理",
            lines=[
                str(payload.get("message") or ""),
                f"恢复检定：{recovery_roll.get('total') or '—'} / {record.get('luck_before') if record.get('luck_before') is not None else '—'}",
                f"幸运：{record.get('luck_before') if record.get('luck_before') is not None else '—'} -> {record.get('luck_after') if record.get('luck_after') is not None else '—'}",
                f"恢复值：+{record.get('luck_recovered') or 0}",
            ],
        )
    return ""


def _render_investigator_development_controls(
    *,
    session_id: str,
    viewer_id: str,
    view: dict[str, Any],
    own_character_state: dict[str, Any],
) -> str:
    phase = view.get("active_development_phase")
    state_version = int(view.get("state_version") or 0)
    marks = [
        mark
        for mark in own_character_state.get("skill_development_marks") or []
        if isinstance(mark, dict)
    ]
    recent_development = [
        record
        for record in reversed(own_character_state.get("skill_development_history") or [])
        if isinstance(record, dict)
    ][:3]
    recent_luck = [
        record
        for record in reversed(own_character_state.get("luck_recovery_history") or [])
        if isinstance(record, dict)
    ][:3]
    mark_summary = "".join(
        "<li>"
        f"{escape(str(mark.get('skill_name') or '未命名技能'))}："
        f"勾选时技能值 {escape(str(mark.get('marked_skill_value') if mark.get('marked_skill_value') is not None else '—'))}"
        "</li>"
        for mark in marks
    )
    history_items = [
        "<li>"
        f"{escape(str(record.get('skill_name') or '技能'))} "
        f"{escape(str(record.get('skill_before') if record.get('skill_before') is not None else '—'))} → "
        f"{escape(str(record.get('skill_after') if record.get('skill_after') is not None else '—'))}；"
        f"理智 +{escape(str(record.get('sanity_recovered') or 0))}"
        "</li>"
        for record in recent_development
    ]
    history_items.extend(
        "<li>"
        f"幸运 {escape(str(record.get('luck_before') if record.get('luck_before') is not None else '—'))} → "
        f"{escape(str(record.get('luck_after') if record.get('luck_after') is not None else '—'))}"
        "</li>"
        for record in recent_luck
    )
    history_html = (
        f"<ul class=\"meta-list\">{''.join(history_items)}</ul>"
        if history_items
        else '<p class="empty">还没有幕间成长记录。</p>'
    )
    if not isinstance(phase, dict) or phase.get("status") != "open":
        return f"""
          <section id="investigator-development-phase" class="surface">
            <div class="surface-header">
              <div>
                <p class="eyebrow">核心规则书 + 空白人物卡</p>
                <h2>幕间成长</h2>
                <p>成功使用技能后保留人物卡“成长”勾；由 Keeper 在一段游戏、章节或剧本结束后统一开启。</p>
              </div>
              <span class="tag">等待 Keeper 开启</span>
            </div>
            <article class="list-card">
              <h3>你的待处理成长勾（{escape(str(len(marks))) }）</h3>
              <ul class="meta-list">{mark_summary or '<li>当前没有成长勾。</li>'}</ul>
              <p class="helper">普通成功可勾选；奖励骰检定、信用评级与克苏鲁神话不产生成长勾。</p>
            </article>
            <article class="list-card"><h3>最近记录</h3>{history_html}</article>
          </section>
        """

    eligible_actor_ids = {str(value) for value in phase.get("eligible_actor_ids") or []}
    if viewer_id not in eligible_actor_ids:
        return """
          <section id="investigator-development-phase" class="surface">
            <div class="surface-header"><div><h2>幕间成长</h2><p>当前成长阶段不包含此调查员。</p></div><span class="tag warn">不可执行</span></div>
          </section>
        """
    mark_forms = "".join(
        f"""
        <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/development/skill" class="list-card form-stack">
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
          <input type="hidden" name="skill_name" value="{escape(str(mark.get('skill_name') or ''), quote=True)}" />
          <div class="list-head"><h3>{escape(str(mark.get('skill_name') or '未命名技能'))}</h3><span class="tag warn">待检定</span></div>
          <p>勾选时技能值：{escape(str(mark.get('marked_skill_value') if mark.get('marked_skill_value') is not None else '—'))}</p>
          <button class="button-button secondary" type="submit">进行技能成长检定</button>
        </form>
        """
        for mark in marks
    )
    luck_recovery_enabled = bool(phase.get("luck_recovery_enabled"))
    luck_done = viewer_id in {
        str(value) for value in phase.get("luck_recovery_completed_actor_ids") or []
    }
    luck_control = (
        '<article class="list-card"><div class="list-head"><h3>幸运恢复（可选规则）</h3><span class="tag">本阶段未启用</span></div><p>只有 Keeper 确认本次游戏聚会结束时才可执行。</p></article>'
        if not luck_recovery_enabled
        else
        '<article class="list-card"><div class="list-head"><h3>幸运恢复</h3><span class="tag success">本次已处理</span></div></article>'
        if luck_done
        else f"""
          <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/development/luck" class="list-card form-stack">
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
            <div class="list-head"><h3>幸运恢复（可选规则）</h3><span class="tag warn">待检定</span></div>
            <p>当前幸运：{escape(str(own_character_state.get('current_luck') if own_character_state.get('current_luck') is not None else '—'))}；D100 大于当前幸运时恢复 1D10，上限 99。</p>
            <button class="button-button secondary" type="submit">进行幸运恢复检定</button>
          </form>
        """
    )
    return f"""
      <section id="investigator-development-phase" class="surface">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Keeper-supervised inter-session development</p>
            <h2>幕间成长：{escape(str(phase.get('interval_label') or '未命名成长时点'))}</h2>
            <p>一次处理一个自己的成长勾；每次提交都使用 state_version 防止重复或并发消费。</p>
          </div>
          <span class="tag success">进行中</span>
        </div>
        <div class="surface-grid">{mark_forms or '<article class="list-card"><p class="empty">你的成长勾已全部处理。</p></article>'}{luck_control}</div>
        <article class="list-card"><h3>最近记录</h3>{history_html}</article>
        <p class="helper">规则锚点：核心规则书 5.11（PDF p79 / 印刷页71）、幸运恢复（PDF p83 / 印刷页75）；空白人物卡“成长 / 技能增长 / 幸运”栏。</p>
      </section>
    """


def _render_investigator_skill_form(
    *,
    session_id: str,
    viewer_id: str,
    skill_options: list[tuple[str, int]],
    session_status: str,
    state_version: int,
    demo_round_token: str | None,
    player_turn_token: str | None,
    block_reason: str | None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的技能检定。</p>'
    if not skill_options:
        return '<p class="empty">当前角色没有可用的技能检定选项。</p>'
    if block_reason:
        return f'<p class="empty">{escape(block_reason)}</p>'
    options = "".join(
        f'<option value="{escape(skill_name)}">{escape(skill_name)} ({escape(str(skill_value))})</option>'
        for skill_name, skill_value in skill_options
    )
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/skill-check">
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
        {
            f'<input type="hidden" name="expected_demo_round_token" value="{escape(demo_round_token, quote=True)}" />'
            if demo_round_token
            else ''
        }
        {
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <label>
          技能
          <select name="skill_name">{options}</select>
        </label>
        <label>
          奖惩骰
          <select name="dice_modifier">
            <option value="normal">普通检定</option>
            <option value="bonus_1">奖励骰 x1</option>
            <option value="bonus_2">奖励骰 x2</option>
            <option value="penalty_1">惩罚骰 x1</option>
            <option value="penalty_2">惩罚骰 x2</option>
          </select>
        </label>
        <p class="helper">若已有未裁定声明，本检定会与它关联且只能记录一次；否则保留为仅你与 Keeper 可见的独立规则回执。初次检定不能直接标记 pushed。</p>
        <button class="button-button secondary" type="submit">技能检定</button>
      </form>
    """


def _render_investigator_attribute_form(
    *,
    session_id: str,
    viewer_id: str,
    attribute_options: list[tuple[str, str, int]],
    session_status: str,
    state_version: int,
    demo_round_token: str | None,
    player_turn_token: str | None,
    block_reason: str | None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的属性检定。</p>'
    if not attribute_options:
        return '<p class="empty">当前角色没有可用的属性检定选项。</p>'
    if block_reason:
        return f'<p class="empty">{escape(block_reason)}</p>'
    options = "".join(
        f'<option value="{escape(attribute_name)}">{escape(label)} ({escape(str(attribute_value))})</option>'
        for attribute_name, label, attribute_value in attribute_options
    )
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/attribute-check">
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
        {
            f'<input type="hidden" name="expected_demo_round_token" value="{escape(demo_round_token, quote=True)}" />'
            if demo_round_token
            else ''
        }
        {
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <label>
          属性
          <select name="attribute_name">{options}</select>
        </label>
        <label>
          奖惩骰
          <select name="dice_modifier">
            <option value="normal">普通检定</option>
            <option value="bonus_1">奖励骰 x1</option>
            <option value="bonus_2">奖励骰 x2</option>
            <option value="penalty_1">惩罚骰 x1</option>
            <option value="penalty_2">惩罚骰 x2</option>
          </select>
        </label>
        <p class="helper">若已有未裁定声明，本检定会与它关联且只能记录一次；否则保留为仅你与 Keeper 可见的独立规则回执。初次检定不能直接标记 pushed。</p>
        <button class="button-button secondary" type="submit">属性检定</button>
      </form>
    """


def _render_investigator_luck_spend_controls(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    current_luck: int,
    opportunities: list[dict[str, Any]],
) -> str:
    own_opportunities = [
        item for item in opportunities if item.get("actor_id") == viewer_id
    ]
    cards: list[str] = []
    for item in own_opportunities[-4:]:
        affordable = bool(item.get("affordable"))
        action_html = ""
        if session_status != SessionStatus.COMPLETED.value and affordable:
            action_html = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/luck-spends">
                <input type="hidden" name="rule_check_receipt_action_id" value="{escape(str(item.get('action_id') or ''), quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <button class="button-button secondary" type="submit">确认消耗 {escape(str(item.get('luck_cost') or 0))} 点幸运</button>
              </form>
            """
        elif not affordable:
            action_html = (
                '<p class="empty">当前幸运不足；不会允许输入更少点数或部分调整。</p>'
            )
        cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h4>{escape(str(item.get('check_label') or '检定'))}</h4>
                <span class="tag {'success' if affordable else 'warn'}">需要 {escape(str(item.get('luck_cost') or 0))} / 当前 {escape(str(current_luck))}</span>
              </div>
              <p>{escape(str(item.get('roll_total') or '—'))}/{escape(str(item.get('target_value') or '—'))} 将精确调整为 {escape(str(item.get('target_value') or '—'))}/{escape(str(item.get('target_value') or '—'))}，成为普通成功。</p>
              <p class="helper">成本由服务端按失败差值锁定；确认后只扣一次，且这条检定不能再请求孤注一掷。</p>
              {action_html}
            </article>
            """
        )
    return f"""
      <article id="investigator-luck-spend-control" class="list-card">
        <div class="list-head">
          <h3>幸运消费</h3>
          <span class="tag">当前 {escape(str(current_luck))}</span>
        </div>
        <p>你可以为普通失败的技能或属性检定精确支付差值，调整为普通成功。Fumble 与已进入孤注一掷流程的检定不可使用。</p>
        <div class="card-list">{''.join(cards) or '<p class="empty">当前没有可消耗幸运调整的失败检定。</p>'}</div>
      </article>
    """


def _render_investigator_push_check_controls(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    workflow: dict[str, list[dict[str, Any]]],
) -> str:
    eligible = [
        item
        for item in workflow.get("eligible_receipts") or []
        if item.get("actor_id") == viewer_id
    ]
    pending_requests = [
        item
        for item in workflow.get("pending_requests") or []
        if item.get("actor_id") == viewer_id
    ]
    pending_authorizations = [
        item
        for item in workflow.get("pending_authorizations") or []
        if item.get("actor_id") == viewer_id
    ]
    request_cards = ""
    if session_status != SessionStatus.COMPLETED.value:
        request_cards = "".join(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h4>{escape(str(item.get('check_label') or '检定'))}</h4>
                <span class="tag warn">失败 {escape(str(item.get('roll_total') or '—'))}/{escape(str(item.get('target_value') or '—'))}</span>
              </div>
              <p>如果你能说明一种更冒险、不同于原尝试的方法，可以请求 Keeper 允许一次孤注一掷。</p>
              <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/push-check-requests">
                <input type="hidden" name="rule_check_receipt_action_id" value="{escape(str(item.get('action_id') or ''), quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <label>你打算如何冒险重试？<textarea name="justification" minlength="3" maxlength="300" required placeholder="例如：我不再远看，而是冒险翻过湿滑栏杆，贴近检查刻痕。"></textarea></label>
                <button class="button-button secondary" type="submit">请求孤注一掷</button>
              </form>
            </article>
            """
            for item in eligible[-4:]
        )
    waiting_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str((item.get('receipt') or {}).get('check_label') or '检定'))}</h4>
            <span class="tag warn">等待 Keeper 决定</span>
          </div>
          <p><strong>你的重试方式：</strong>{escape(str(item.get('justification') or '—'))}</p>
          <p>尚未重掷，也没有应用任何失败后果。</p>
        </article>
        """
        for item in pending_requests
    )
    authorization_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str((item.get('receipt') or {}).get('check_label') or '检定'))}</h4>
            <span class="tag">Keeper 已批准</span>
          </div>
          <p><strong>锁定失败后果：</strong>{escape(str(item.get('failure_consequence') or '—'))}</p>
          <p>检定值与奖惩骰沿用原失败回执；你只能执行一次，不能改写参数。</p>
          <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/push-check-authorizations/{escape(str(item.get('authorization_action_id') or ''), quote=True)}/execute">
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <button class="button-button secondary" type="submit">执行一次孤注一掷</button>
          </form>
        </article>
        """
        for item in pending_authorizations
        if session_status != SessionStatus.COMPLETED.value
    )
    cards = request_cards + waiting_cards + authorization_cards
    return f"""
      <article id="investigator-push-check-control" class="list-card">
        <div class="list-head">
          <h3>孤注一掷</h3>
          <span class="tag">Keeper 监督</span>
        </div>
        <p>只有失败的技能或属性检定可请求一次；Keeper 批准并锁定再次失败的后果后才会重掷。</p>
        <div class="card-list">{cards or '<p class="empty">当前没有可请求或待执行的孤注一掷。</p>'}</div>
      </article>
    """


def _render_investigator_clue_share_controls(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    participants: list[dict[str, Any]],
    visible_clues: list[dict[str, Any]],
    workflow: dict[str, list[dict[str, Any]]],
) -> str:
    participant_by_id = _participant_map(participants)
    viewer = participant_by_id.get(viewer_id) or {}
    human_requester = str(viewer.get("kind") or "") == "human"
    active = session_status == SessionStatus.ACTIVE.value
    forms: list[str] = []
    if human_requester and active:
        for clue in visible_clues:
            if (
                str(clue.get("visibility_scope") or "")
                == VisibilityScope.PUBLIC.value
                or str(clue.get("status") or "")
                == "shared_with_party"
            ):
                continue
            already_visible = {
                str(actor_id) for actor_id in clue.get("visible_to") or []
            }
            target_participants = [
                participant
                for participant in participants
                if str(participant.get("actor_id") or "") != viewer_id
                and str(participant.get("actor_id") or "") not in already_visible
            ]
            if not target_participants:
                continue
            target_controls = "".join(
                f"""
                <label class="checkbox-row">
                  <input type="checkbox" name="share_target__{escape(str(participant.get('actor_id') or ''), quote=True)}" value="true" />
                  <span>{escape(str(participant.get('display_name') or participant.get('actor_id') or '调查员'))}</span>
                </label>
                """
                for participant in target_participants
            )
            forms.append(
                f"""
                <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/clue-share-requests" class="list-card form-stack">
                  <input type="hidden" name="clue_id" value="{escape(str(clue.get('clue_id') or ''), quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                  <div class="list-head">
                    <h4>{escape(str(clue.get('title') or '未命名线索'))}</h4>
                    <span class="tag">当前仅限部分角色</span>
                  </div>
                  <p>{escape(_excerpt(clue.get('text'), limit=180))}</p>
                  <fieldset>
                    <legend>希望分享给谁？</legend>
                    {target_controls}
                  </fieldset>
                  <label>给 Keeper 的说明（可选）<textarea name="share_note" maxlength="300" placeholder="例如：我把账页摊在桌上，指出签名和潮痕。"></textarea></label>
                  <button class="button-button secondary" type="submit">请求 Keeper 批准分享</button>
                </form>
                """
            )

    pending_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str(item.get('clue_title') or '未命名线索'))}</h4>
            <span class="tag warn">等待 Keeper 决定</span>
          </div>
          <p>目标：{escape('、'.join(str((participant_by_id.get(str(actor_id)) or {}).get('display_name') or actor_id) for actor_id in item.get('target_actor_ids') or []) or '未指定')}</p>
          <p class="helper">批准前目标看不到这条请求或线索；没有发生可见性变更。</p>
        </article>
        """
        for item in workflow.get("pending_requests") or []
        if str(item.get("actor_id") or "") == viewer_id
    )
    decision_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str(item.get('clue_title') or '未命名线索'))}</h4>
            <span class="tag {'success' if item.get('decision') == 'approve' else 'warn'}">{'已批准' if item.get('decision') == 'approve' else '已拒绝'}</span>
          </div>
          <p>{'指定目标现在可以查看这条线索。' if item.get('decision') == 'approve' else '原可见范围没有改变。'}</p>
          {f"<p><strong>Keeper 备注：</strong>{escape(str(item.get('keeper_note')))}</p>" if item.get('keeper_note') else ''}
        </article>
        """
        for item in (workflow.get("decided_requests") or [])[-6:]
        if str(item.get("actor_id") or "") == viewer_id
        or viewer_id in {str(actor_id) for actor_id in item.get("target_actor_ids") or []}
    )
    if not human_requester:
        availability = '<p class="empty">AI 调查员不能代替人类提交这项专用请求；Keeper 可继续使用既有人工线索控制。</p>'
    elif not active:
        availability = '<p class="empty">只有进行中的会话可以创建新分享请求。</p>'
    elif not forms:
        availability = '<p class="empty">当前没有可定向分享给新目标的私密线索。</p>'
    else:
        availability = "".join(forms)
    return f"""
      <section id="investigator-clue-share-control" class="surface">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Human-approved collaboration</p>
            <h2>与队友分享线索</h2>
            <p>选择你已经知道的线索和目标调查员。提交只是请求；Keeper 批准前不会泄露任何内容。</p>
          </div>
          <span class="tag">人工批准</span>
        </div>
        <div class="card-list">{availability}{pending_cards}{decision_cards}</div>
      </section>
    """


def _render_investigator_san_form(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    pending_prompt: dict[str, Any] | None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的理智检定。</p>'
    if session_status != SessionStatus.ACTIVE.value:
        return '<p class="empty">会话尚未开始；理智检定只能由 Keeper 在进行中的会话里发起。</p>'
    if pending_prompt is None:
        return (
            '<p class="empty">当前没有 Keeper 发起的理智检定。'
            '调查员不能自行设置来源或 SAN 损失；请等待 Keeper 请求。</p>'
        )
    source_label = escape(str(pending_prompt.get("source_label") or "未命名来源"))
    success_loss = escape(str(pending_prompt.get("success_loss") or "0"))
    failure_loss = escape(str(pending_prompt.get("failure_loss") or "0"))
    prompt_action_id = escape(str(pending_prompt.get("action_id") or ""), quote=True)
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/san-check">
        <input type="hidden" name="san_check_prompt_action_id" value="{prompt_action_id}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
        <p><strong>来源：</strong>{source_label}</p>
        <p><strong>Keeper 锁定损失：</strong>成功 {success_loss} / 失败 {failure_loss}</p>
        <p class="helper">这是一次性请求。提交后会执行一次确定性 d100 检定；刷新不会重复掷骰。叙事与疯狂状态仍由 Keeper 审查。</p>
        <button class="button-button secondary" type="submit">执行 Keeper 发起的理智检定</button>
      </form>
    """


def _render_investigator_melee_form(
    *,
    session_id: str,
    viewer_id: str,
    target_options: list[tuple[str, str]],
    session_status: str,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的近战攻击判定。</p>'
    if not target_options:
        return '<p class="empty">当前没有可用的近战目标。</p>'
    options = "".join(
        f'<option value="{escape(actor_id)}">{escape(display_name)}</option>'
        for actor_id, display_name in target_options
    )
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/melee-attack">
        <label>
          目标
          <select name="melee_target_actor_id">{options}</select>
        </label>
        <div class="field-grid">
          <label>
            攻击标签
            <input type="text" name="attack_label" placeholder="例如：斗殴" required />
          </label>
          <label>
            攻击值
            <input type="number" name="attack_target_value" min="1" required />
          </label>
        </div>
        <div class="field-grid">
          <label>
            防御模式
            <select name="defense_mode">
              <option value="dodge">闪避</option>
              <option value="counterattack">反击</option>
            </select>
          </label>
          <label>
            防御标签
            <input type="text" name="defense_label" placeholder="例如：闪避" required />
          </label>
          <label>
            防御值
            <input type="number" name="defense_target_value" min="1" required />
          </label>
        </div>
        <button class="button-button secondary" type="submit">近战攻击</button>
      </form>
    """


def _render_investigator_ranged_form(
    *,
    session_id: str,
    viewer_id: str,
    target_options: list[tuple[str, str]],
    session_status: str,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的远程攻击判定。</p>'
    if not target_options:
        return '<p class="empty">当前没有可用的远程目标。</p>'
    options = "".join(
        f'<option value="{escape(actor_id)}">{escape(display_name)}</option>'
        for actor_id, display_name in target_options
    )
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/ranged-attack">
        <label>
          目标
          <select name="ranged_target_actor_id">{options}</select>
        </label>
        <div class="field-grid">
          <label>
            攻击标签
            <input type="text" name="ranged_attack_label" placeholder="例如：手枪" required />
          </label>
          <label>
            攻击值
            <input type="number" name="ranged_attack_target_value" min="1" required />
          </label>
        </div>
        <label>
          攻击修正
          <select name="ranged_attack_modifier">
            <option value="normal">普通攻击</option>
            <option value="aim_bonus_1">瞄准一轮</option>
            <option value="hurried_penalty_1">仓促射击</option>
            <option value="burst_penalty_1">连发压制</option>
          </select>
        </label>
        <button class="button-button secondary" type="submit">远程攻击</button>
      </form>
    """


def _render_investigator_damage_form(
    *,
    session_id: str,
    viewer_id: str,
    pending_damage_context: dict[str, Any] | None,
    session_status: str,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的伤害结算。</p>'
    if not isinstance(pending_damage_context, dict):
        return '<p class="empty">需要先完成一次命中的攻击判定，才能继续结算伤害。</p>'
    target_actor_id = str(pending_damage_context.get("target_actor_id") or "")
    target_name = str(pending_damage_context.get("target_display_name") or target_actor_id or "—")
    attack_label = str(pending_damage_context.get("attack_label") or "—")
    attack_mode = str(pending_damage_context.get("attack_mode") or "未知")
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/damage-resolution">
        <input type="hidden" name="damage_target_actor_id" value="{escape(target_actor_id)}" />
        <p class="meta-line">待结算：{escape(target_name)} · {escape(attack_mode)} · {escape(attack_label)}</p>
        <div class="field-grid">
          <label>
            伤害表达式
            <input type="text" name="damage_expression" placeholder="例如：1d6+1 或 1d3+db" required />
          </label>
          <label>
            伤害加值（可选）
            <input type="text" name="damage_bonus_expression" placeholder="例如：db" />
          </label>
          <label>
            护甲
            <input type="number" name="armor_value" min="0" max="99" value="0" />
          </label>
        </div>
        <label class="checkbox-line">
          <input type="checkbox" name="skip_hit_location" value="true" />
          命中部位不适用（KP override）
        </label>
        <button class="button-button secondary" type="submit">伤害结算</button>
      </form>
    """


def _render_investigator_first_aid_form(
    *,
    session_id: str,
    viewer_id: str,
    target_options: list[tuple[str, str]],
    skill_options: list[tuple[str, int]],
    session_status: str,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前页面不再进行新的紧急急救。</p>'
    if not skill_options:
        return '<p class="empty">当前角色没有急救或医学技能可用于紧急急救。</p>'
    target_html = "".join(
        f'<option value="{escape(actor_id)}">{escape(display_name)}</option>'
        for actor_id, display_name in target_options
    )
    skill_html = "".join(
        f'<option value="{escape(skill_name)}">{escape(skill_name)} ({escape(str(skill_value))})</option>'
        for skill_name, skill_value in skill_options
    )
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/first-aid">
        <div class="field-grid">
          <label>
            目标
            <select name="first_aid_target_actor_id">{target_html}</select>
          </label>
          <label>
            技能
            <select name="first_aid_skill_name">{skill_html}</select>
          </label>
        </div>
        <button class="button-button secondary" type="submit">紧急急救</button>
      </form>
    """


def _is_fog_harbor_demo_outcome_event(event: dict[str, Any]) -> bool:
    return (
        event.get("event_type") == "reviewed_action"
        and isinstance(event.get("structured_payload"), dict)
        and (event.get("structured_payload") or {}).get("type")
        == DEMO_DRAFT_ACTION_TYPE
    )


def _is_player_turn_resolution_event(event: dict[str, Any]) -> bool:
    if _is_fog_harbor_demo_outcome_event(event):
        return True
    structured = event.get("structured_payload")
    return (
        event.get("event_type") == "manual_action"
        and isinstance(structured, dict)
        and structured.get("type")
        in {
            KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
            KEEPER_NARRATION_ACTION_TYPE,
            KEEPER_SCENE_TRANSITION_ACTION_TYPE,
        }
        and structured.get("resolves_player_actions") is True
        and bool(extract_source_player_action_ids(structured))
    )


def _fog_harbor_current_round_player_events(
    view: dict[str, Any],
) -> list[dict[str, Any]]:
    events = [
        event
        for event in view.get("visible_events") or []
        if isinstance(event, dict)
    ]
    latest_outcome_index = max(
        (
            index
            for index, event in enumerate(events)
            if _is_player_turn_resolution_event(event)
        ),
        default=-1,
    )
    return [
        event
        for event in events[latest_outcome_index + 1 :]
        if event.get("event_type") == "player_action"
        and isinstance(event.get("structured_payload"), dict)
        and (event.get("structured_payload") or {}).get("type") == "free_text_action"
    ]


def _fog_harbor_current_round_rule_check_events(
    view: dict[str, Any],
) -> list[dict[str, Any]]:
    events = [
        event
        for event in view.get("visible_events") or []
        if isinstance(event, dict)
    ]
    latest_outcome_index = max(
        (
            index
            for index, event in enumerate(events)
            if _is_player_turn_resolution_event(event)
        ),
        default=-1,
    )
    return [
        event
        for event in events[latest_outcome_index + 1 :]
        if event.get("event_type") == "player_action"
        and isinstance(event.get("structured_payload"), dict)
        and (event.get("structured_payload") or {}).get("type")
        == RULE_CHECK_RECEIPT_ACTION_TYPE
    ]


def _fog_harbor_pending_round_draft(view: dict[str, Any]) -> bool:
    round_status = view.get("demo_round_status")
    if isinstance(round_status, dict):
        return bool(round_status.get("keeper_review_in_progress"))
    return any(
        isinstance(draft, dict)
        and draft.get("review_status") == "pending"
        and isinstance(draft.get("structured_action"), dict)
        and (draft.get("structured_action") or {}).get("type")
        == DEMO_DRAFT_ACTION_TYPE
        for draft in view.get("visible_draft_actions") or []
    )


def _fog_harbor_investigator_action_block_reason(
    view: dict[str, Any],
    *,
    viewer_id: str,
) -> str | None:
    scenario = view.get("scenario") or {}
    if scenario.get("scenario_id") != FOG_HARBOR_SCENARIO_ID:
        turn_status = view.get("player_turn_status") or {}
        own_action_id = str(turn_status.get("own_pending_action_id") or "")
        if not own_action_id:
            return None
        if own_action_id in {
            str(source_id)
            for source_id in turn_status.get("pending_draft_source_ids") or []
        }:
            return "Keeper 已基于你的声明准备待审草稿；请等待审查结果。"
        return "上一条行动已经提交；请等待 Keeper 明确裁定后再进入下一轮。"
    completed_outcomes = [
        event
        for event in view.get("visible_events") or []
        if isinstance(event, dict)
        and event.get("event_type") == "reviewed_action"
        and isinstance(event.get("structured_payload"), dict)
        and _is_fog_harbor_demo_outcome_event(event)
    ]
    if len(completed_outcomes) >= 3:
        return "三条核心线索已经公开，本段 demo 已完成，不再接受新的调查行动。"
    if _fog_harbor_pending_round_draft(view):
        return "Keeper 已收束本轮行动并开始审查；请等待公开结果。"
    if any(
        str(event.get("actor_id") or "") == viewer_id
        for event in _fog_harbor_current_round_player_events(view)
    ):
        return "上一条行动已经提交；你本轮已完成声明，请等待 Keeper 收束结果。"
    return None


def _fog_harbor_investigator_rule_check_block_reason(
    view: dict[str, Any],
    *,
    viewer_id: str,
) -> str | None:
    scenario = view.get("scenario") or {}
    if scenario.get("scenario_id") != FOG_HARBOR_SCENARIO_ID:
        turn_status = view.get("player_turn_status") or {}
        own_action_id = str(turn_status.get("own_pending_action_id") or "")
        if not own_action_id:
            return None
        if own_action_id in {
            str(source_id)
            for source_id in turn_status.get("pending_draft_source_ids") or []
        }:
            return "Keeper 已开始审查这条声明；当前不再接受新的规则检定。"
        receipt_source_ids = {
            str(
                (receipt.get("structured_action") or {}).get(
                    "source_player_action_id"
                )
                or ""
            )
            for receipt in turn_status.get("rule_check_receipts") or []
            if isinstance(receipt, dict)
        }
        if own_action_id in receipt_source_ids:
            return "本轮行动的规则检定已经记录；请等待 Keeper 裁定叙事后果。"
        return None
    completed_outcomes = [
        event
        for event in view.get("visible_events") or []
        if isinstance(event, dict) and _is_fog_harbor_demo_outcome_event(event)
    ]
    if len(completed_outcomes) >= 3:
        return "三条核心线索已经公开，本段 demo 已完成，不再接受新的规则检定。"
    if _fog_harbor_pending_round_draft(view):
        return "Keeper 已收束本轮行动并开始审查；当前不再接受新的规则检定。"
    own_action = next(
        (
            event
            for event in _fog_harbor_current_round_player_events(view)
            if str(event.get("actor_id") or "") == viewer_id
        ),
        None,
    )
    if own_action is None:
        return "请先提交本轮行动声明，再选择一项与该行动相关的技能或属性检定。"
    source_action_id = str(
        ((own_action.get("structured_payload") or {}).get("authoritative_action_id"))
        or ""
    )
    if any(
        str((event.get("structured_payload") or {}).get("source_player_action_id") or "")
        == source_action_id
        for event in _fog_harbor_current_round_rule_check_events(view)
    ):
        return "本轮行动的规则检定已经记录；请等待 Keeper 审查叙事后果。"
    return None


def _render_investigator_free_action_form(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    demo_round_token: str | None,
    player_turn_token: str | None,
    block_reason: str | None,
) -> str:
    if session_status == SessionStatus.PLANNED.value:
        return (
            '<p class="empty">本局尚未开始。请等待 Keeper 在主持台点击“开始本局”。</p>'
            f'<a class="button-link ghost" href="/app/sessions/{escape(session_id)}">返回会话总览</a>'
        )
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束，当前不再接受新的调查行动。</p>'
    if session_status == SessionStatus.PAUSED.value:
        return '<p class="empty">本局已暂停；Keeper 恢复会话后才能提交下一步行动。</p>'
    if block_reason:
        return f'<p class="empty">{escape(block_reason)}</p>'
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/action" class="form-stack">
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
        {
            f'<input type="hidden" name="expected_demo_round_token" value="{escape(demo_round_token, quote=True)}" />'
            if demo_round_token
            else ''
        }
        {
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <label>
          <strong>你这一轮要做什么？</strong>
          <span class="helper">描述调查、询问、移动或计划。这里只记录玩家声明，不替 Keeper 裁定结果。</span>
          <textarea name="action_text" rows="5" maxlength="1200" required placeholder="例如：我沿潮湿脚印检查石阶，并留意它在何处突然中断。"></textarea>
        </label>
        <button class="button-button" type="submit">提交行动给 Keeper</button>
        <p class="helper">提交后行动声明会进入会话时间线；结果仍需 Keeper 明确裁定。Keeper 可选择纯人工叙事，也可另行准备待审草稿。</p>
      </form>
    """


def _render_investigator_turn_status(
    view: dict[str, Any],
    *,
    viewer_id: str,
) -> str:
    events = [
        event
        for event in view.get("visible_events") or []
        if isinstance(event, dict)
    ]
    is_fog_harbor = (
        (view.get("scenario") or {}).get("scenario_id") == FOG_HARBOR_SCENARIO_ID
    )
    current_round_events = (
        _fog_harbor_current_round_player_events(view) if is_fog_harbor else []
    )
    current_round_rule_checks = (
        _fog_harbor_current_round_rule_check_events(view) if is_fog_harbor else []
    )
    own_current_action = next(
        (
            event
            for event in reversed(current_round_events)
            if str(event.get("actor_id") or "") == viewer_id
        ),
        None,
    )
    teammate_current_actions = [
        event
        for event in current_round_events
        if str(event.get("actor_id") or "") != viewer_id
    ]
    own_rule_check = next(
        (
            event
            for event in reversed(current_round_rule_checks)
            if str(event.get("actor_id") or "") == viewer_id
        ),
        None,
    )
    generic_turn_status = view.get("player_turn_status") or {}
    if not is_fog_harbor:
        pending_actions = [
            action
            for action in generic_turn_status.get("pending_actions") or []
            if isinstance(action, dict)
        ]
        own_current_action = next(
            (
                action
                for action in reversed(pending_actions)
                if str(action.get("actor_id") or "") == viewer_id
            ),
            None,
        )
        teammate_current_actions = [
            action
            for action in pending_actions
            if str(action.get("actor_id") or "") != viewer_id
        ]
        own_action_id = str((own_current_action or {}).get("action_id") or "")
        own_rule_check_receipt = next(
            (
                receipt
                for receipt in reversed(
                    list(generic_turn_status.get("rule_check_receipts") or [])
                )
                if isinstance(receipt, dict)
                and str(
                    (receipt.get("structured_action") or {}).get(
                        "source_player_action_id"
                    )
                    or ""
                )
                == own_action_id
            ),
            None,
        )
        if own_rule_check_receipt is not None:
            own_rule_check = {
                "actor_id": own_rule_check_receipt.get("actor_id"),
                "structured_payload": own_rule_check_receipt.get("structured_action") or {},
            }
    own_rule_check_copy = ""
    if own_rule_check is not None:
        rule_payload = own_rule_check.get("structured_payload") or {}
        effective_total, effective_outcome = _effective_rule_check_display(rule_payload)
        own_rule_check_copy = (
            '<p class="helper"><strong>规则检定已记录：</strong>'
            f"{escape(str(rule_payload.get('check_label') or '检定'))} "
            f"{escape(str(effective_total))}/"
            f"{escape(str(rule_payload.get('target_value') or '—'))} · "
            f"{escape(_roll_outcome_label(effective_outcome))}。"
            "叙事后果仍待 Keeper 审查。</p>"
        )
    latest_player = next(
        (
            event
            for event in reversed(events)
            if event.get("event_type") == "player_action"
            and str(event.get("actor_id") or "") == viewer_id
            and isinstance(event.get("structured_payload"), dict)
            and (event.get("structured_payload") or {}).get("type")
            == "free_text_action"
        ),
        None,
    )
    latest_result = next(
        (event for event in reversed(events) if event.get("event_type") == "reviewed_action"),
        None,
    )
    latest_player_action_id = str(
        ((latest_player or {}).get("structured_payload") or {}).get(
            "authoritative_action_id"
        )
        or ""
    )
    latest_manual_resolution = next(
        (
            event
            for event in reversed(events)
            if event.get("event_type") == "manual_action"
            and isinstance(event.get("structured_payload"), dict)
            and (event.get("structured_payload") or {}).get("type")
            in {
                KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
                KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
                KEEPER_NARRATION_ACTION_TYPE,
                KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
                KEEPER_SCENE_TRANSITION_ACTION_TYPE,
            }
            and (event.get("structured_payload") or {}).get(
                "resolves_player_actions"
            )
            is True
            and latest_player_action_id
            in extract_source_player_action_ids(event.get("structured_payload") or {})
        ),
        None,
    )
    player_time = str((latest_player or {}).get("created_at") or "")
    result_time = str((latest_result or {}).get("created_at") or "")
    if is_fog_harbor and _fog_harbor_pending_round_draft(view):
        submitted_copy = (
            _excerpt(own_current_action.get("text"), limit=220)
            if own_current_action is not None
            else "Keeper 已基于当前已提交的队伍行动准备本轮草稿。"
        )
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮状态</p>
            <h3>Keeper 正在审查本轮汇总</h3>
            <p>{escape(submitted_copy)}</p>
            {own_rule_check_copy}
            <p class="helper">本轮行动收集已经结束；只有 Keeper 批准后的公开结果才会进入时间线。</p>
          </article>
        """
    if is_fog_harbor and own_current_action is not None:
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮状态</p>
            <h3>行动已提交，等待 Keeper</h3>
            <p>{escape(_excerpt(own_current_action.get('text'), limit=220))}</p>
            {own_rule_check_copy}
            <p class="helper">其他调查员仍可各自声明一次；Keeper 可在当前行动到齐或有人暂不行动时收束本轮。</p>
          </article>
        """
    if (
        is_fog_harbor
        and teammate_current_actions
        and latest_manual_resolution is None
    ):
        participant_by_id = _participant_map(
            [
                participant
                for participant in view.get("participants") or []
                if isinstance(participant, dict)
            ]
        )
        teammate_names = [
            str(
                (participant_by_id.get(str(event.get("actor_id") or "")) or {}).get(
                    "display_name"
                )
                or "队友"
            )
            for event in teammate_current_actions
        ]
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮状态</p>
            <h3>队友已提交，轮到你声明</h3>
            <p>{escape('、'.join(teammate_names))} 已提交本轮行动；你仍可独立行动或配合调查。</p>
            <p class="helper">系统不会替你跳过本轮，也不会替你选择行动。</p>
          </article>
        """
    if not is_fog_harbor and own_current_action is not None:
        own_action_id = str(own_current_action.get("action_id") or "")
        draft_in_progress = own_action_id in {
            str(source_id)
            for source_id in generic_turn_status.get("pending_draft_source_ids") or []
        }
        heading = (
            "Keeper 正在审查与你声明关联的草稿"
            if draft_in_progress
            else "行动已提交，等待 Keeper 裁定"
        )
        helper = (
            "草稿仍需 Keeper 批准、编辑或退回；你的声明不会被重复关闭。"
            if draft_in_progress
            else "Keeper 可记录纯人工结果；刷新页面不会重复提交，队友仍可独立声明。"
        )
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮状态</p>
            <h3>{escape(heading)}</h3>
            <p>{escape(_excerpt(own_current_action.get('text'), limit=220))}</p>
            {own_rule_check_copy}
            <p class="helper">{escape(helper)}</p>
          </article>
        """
    if (
        not is_fog_harbor
        and teammate_current_actions
        and latest_manual_resolution is None
    ):
        participant_by_id = _participant_map(
            [
                participant
                for participant in view.get("participants") or []
                if isinstance(participant, dict)
            ]
        )
        teammate_names = [
            str(
                (participant_by_id.get(str(action.get("actor_id") or "")) or {}).get(
                    "display_name"
                )
                or "队友"
            )
            for action in teammate_current_actions
        ]
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮状态</p>
            <h3>队友已提交，轮到你声明</h3>
            <p>{escape('、'.join(teammate_names))} 已提交待裁定行动；你仍可独立行动或配合调查。</p>
            <p class="helper">多人页面使用同一回合 token；只有无效果的队友声明与关联检定可以安全重放陈旧表单。</p>
          </article>
        """
    if latest_manual_resolution is not None:
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮回顾</p>
            <h3>Keeper 已确认你的行动结果</h3>
            <p>{escape(_excerpt(latest_manual_resolution.get('text'), limit=260))}</p>
            <p class="helper">这段结果已明确关联你的上一条声明；现在可以进入下一轮。数值与状态只会通过单独规则控件改变。</p>
          </article>
        """
    if latest_player is not None and player_time > result_time:
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮状态</p>
            <h3>行动已提交，等待 Keeper</h3>
            <p>{escape(_excerpt(latest_player.get('text'), limit=220))}</p>
            <p class="helper">等待 Keeper 准备草稿并明确批准或退回；刷新页面不会重复提交。</p>
          </article>
        """
    if latest_result is not None:
        return f"""
          <article id="investigator-turn-status" class="investigator-first-turn-card">
            <p class="eyebrow">本轮回顾</p>
            <h3>Keeper 已确认公开结果</h3>
            <p>{escape(_excerpt(latest_result.get('text'), limit=260))}</p>
            <p class="helper">已批准的公开线索会出现在“你已知的信息”；现在可以声明下一轮行动。</p>
          </article>
        """
    return """
      <article id="investigator-turn-status" class="investigator-first-turn-card">
        <p class="eyebrow">本轮状态</p>
        <h3>等待你的行动</h3>
        <p>从当前公开场景、已知事实或人物中选择一个方向，声明你要如何调查。</p>
      </article>
    """


def _render_investigator_financial_summary(
    own_character_state: dict[str, Any],
) -> str:
    finance = own_character_state.get("financial_state")
    if not isinstance(finance, dict):
        return """
          <article id="investigator-financial-summary" class="investigator-first-turn-card">
            <p class="eyebrow">个人财务</p>
            <h3>尚未建立信用评级财务状态</h3>
            <p>请由 Keeper 完成人物卡信用评级复核；其他调查员不会看到你的财务记录。</p>
          </article>
        """
    purchases = [
        item
        for item in finance.get("purchase_history") or []
        if isinstance(item, dict)
    ]
    purchase_items = "".join(
        "<li>"
        f"{escape(str(item.get('item_name') or '未命名项目'))} · "
        f"{escape(format_usd_cents(int(item.get('price_cents') or 0)))} · "
        f"{'未扣现金（生活水平）' if item.get('resolution') == 'within_living_standard' else '已扣现金'}"
        "</li>"
        for item in reversed(purchases[-5:])
    )
    assets_label = format_usd_cents(
        int(finance.get("other_assets_cents") or 0),
        open_ended=bool(finance.get("other_assets_open_ended")),
    )
    return f"""
      <article id="investigator-financial-summary" class="investigator-first-turn-card">
        <p class="eyebrow">仅你与 Keeper 可见</p>
        <h3>信用评级与个人财务</h3>
        <div class="metric-grid">
          <article class="metric"><p class="metric-label">信用评级</p><strong>{escape(str(finance.get('credit_rating') or 0))}</strong><span>{escape(str(finance.get('living_standard_label') or '未标注'))}</span></article>
          <article class="metric"><p class="metric-label">现金</p><strong>{escape(format_usd_cents(int(finance.get('current_cash_cents') or 0)))}</strong><span>当前可直接支配</span></article>
          <article class="metric"><p class="metric-label">其他资产</p><strong>{escape(assets_label)}</strong><span>变卖时间由 Keeper 裁定</span></article>
          <article class="metric"><p class="metric-label">消费水平</p><strong>{escape(format_usd_cents(int(finance.get('spending_level_cents') or 0)))}</strong><span>仍需 Keeper 判断生活水平</span></article>
        </div>
        <h4>最近购买</h4>
        <ul class="meta-list">{purchase_items or '<li>尚无购买记录。</li>'}</ul>
        <p class="helper">购买必须由 Keeper 确认；玩家行动或 AI 草稿不能直接修改现金与资产。</p>
      </article>
    """


def _render_investigator_known_npcs(view: dict[str, Any]) -> str:
    canonical = view.get("canonical_projection") or {}
    known_npcs = [
        npc
        for npc in canonical.get("npcs") or []
        if isinstance(npc, dict) and npc.get("known_to_investigators")
    ]
    cards = []
    for npc in known_npcs:
        name = str(npc.get("name") or "未命名 NPC")
        role = str(npc.get("role") or "身份尚未确认")
        stance = str(npc.get("stance") or "态度尚不明确")
        presence = "当前场景在场" if npc.get("present_in_scene") else "当前场景不在场"
        cards.append(
            f"""
            <article class="list-card investigator-known-npc-card">
              <div class="list-head"><h4>{escape(name)}</h4><span class="tag">{escape(presence)}</span></div>
              <p>{escape(role)}</p>
              <p class="meta-line">当前可感知态度：{escape(stance)}</p>
            </article>
            """
        )
    return "".join(cards) or '<p class="empty">你还没有认识新的 NPC。</p>'


def _render_investigator_first_turn_human_surface(
    *,
    session_id: str,
    viewer_id: str,
    view: dict[str, Any],
) -> str:
    participants = [
        item
        for item in view.get("participants") or []
        if isinstance(item, dict)
    ]
    participant_by_id = _participant_map(participants)
    participant = participant_by_id.get(viewer_id) or {}
    character = participant.get("character") or {}
    own_character_state = view.get("own_character_state") or {}
    current_scene = view.get("current_scene") or {}
    world_time = _world_time_state(view)
    in_game_time = _world_time_label(world_time)
    combat_context = view.get("combat_context") or {}
    combat_status = str(combat_context.get("status") or CombatStatus.ACTIVE.value)
    visible_clues = [
        clue
        for clue in (view.get("scenario") or {}).get("clues") or []
        if isinstance(clue, dict)
    ]
    visible_events = [
        event
        for event in reversed(list(view.get("visible_events") or []))
        if isinstance(event, dict)
    ]
    viewer_name = str(participant.get("display_name") or "当前调查员")
    occupation = str(character.get("occupation") or "调查员")
    scene_title = str(current_scene.get("title") or "").strip()
    scene_summary = str(current_scene.get("summary") or "").strip()
    scene_html = (
        f"<h3>{escape(scene_title)}</h3>"
        f"<p>{escape(_excerpt(scene_summary, limit=220))}</p>"
        if scene_title or scene_summary
        else (
            "<p class=\"empty\">"
            "暂无新的公开场景描述；等待 Keeper 推进或公开信息。"
            "</p>"
        )
    )
    clue_html = (
        _render_clue_cards(visible_clues)
        if visible_clues
        else '<p class="empty">你还没有新的公开线索。</p>'
    )
    current_actor_id = (
        str(combat_context.get("current_actor_id") or "")
        if combat_status == CombatStatus.ACTIVE.value
        else ""
    )
    current_actor_name = str(
        (participant_by_id.get(current_actor_id) or {}).get("display_name")
        or (
            f"战斗已结束：{_combat_end_reason_label(combat_context.get('end_reason'))}"
            if combat_status == CombatStatus.RESOLVED.value
            else "未建立战斗顺序"
        )
    )
    session_status = str(
        view.get("session_status")
        or view.get("status")
        or SessionStatus.PLANNED.value
    )
    return f"""
      <section id="investigator-first-turn-surface" class="surface investigator-first-turn-surface">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Player-facing investigator table</p>
            <h2>你的调查起点</h2>
            <p>先确认身份、当前公开场景与已知信息，再选择这一轮要做什么。</p>
          </div>
          <span class="tag success">这里只显示调查员当前可见信息</span>
        </div>
        <div class="metric-grid" id="investigator-identity-card">
          <article class="metric">
            <p class="metric-label">调查员姓名</p>
            <strong>{escape(viewer_name)}</strong>
            <span>当前玩家视角</span>
          </article>
          <article class="metric">
            <p class="metric-label">职业 / 身份</p>
            <strong>{escape(occupation)}</strong>
            <span>角色公开身份</span>
          </article>
          <article class="metric">
            <p class="metric-label">当前地点 / 场景</p>
            <strong>{escape(scene_title or '等待公开')}</strong>
            <span>仅当前可见场景</span>
          </article>
          <article class="metric">
            <p class="metric-label">可见状态</p>
            <strong>{escape(_status_label(session_status))}</strong>
            <span>HP {escape(str(own_character_state.get('current_hit_points', '—')))} · SAN {escape(str(own_character_state.get('current_sanity', '—')))} · 幸运 {escape(str(own_character_state.get('current_luck', '—')))}</span>
          </article>
          <article class="metric">
            <p class="metric-label">游戏内时间</p>
            <strong>{escape(in_game_time)}</strong>
            <span>由 Keeper 明确推进</span>
          </article>
        </div>
        <div class="investigator-first-turn-grid">
          <article id="investigator-visible-scene" class="investigator-first-turn-card">
            <p class="eyebrow">当前可见场景</p>
            {scene_html}
            <p class="helper">只采用当前调查员视图中的公开场景描述。</p>
          </article>
          <article id="investigator-next-action" class="investigator-first-turn-card investigator-next-action-card">
            <p class="eyebrow">下一步行动</p>
            <h3>声明下一步行动</h3>
            <p>描述你要调查、询问、移动或使用的技能；提交后仍需 Keeper 处理。</p>
            <a class="button-link" href="#investigator-action-tools">声明下一步行动</a>
            <p class="helper">不会自动调用 provider，也不会替 Keeper 决定结果。</p>
          </article>
          {_render_investigator_turn_status(view, viewer_id=viewer_id)}
          {_render_investigator_financial_summary(own_character_state)}
          <article id="investigator-known-information" class="investigator-first-turn-card">
            <p class="eyebrow">可见线索</p>
            <h3>你已知的信息</h3>
            <div class="card-list">{clue_html}</div>
          </article>
          <article id="investigator-known-npcs" class="investigator-first-turn-card">
            <p class="eyebrow">公开人物信息</p>
            <h3>你已知的 NPC</h3>
            <div class="card-list">{_render_investigator_known_npcs(view)}</div>
            <p class="helper">只显示 Keeper 已公开的姓名、角色、当前可感知态度与在场状态；不会显示 Keeper-only 动机或备注。</p>
          </article>
          <article id="investigator-recent-visible-events" class="investigator-first-turn-card">
            <p class="eyebrow">调查员时间线</p>
            <h3>最近可见事件</h3>
            <div class="card-list">
              {_render_event_cards(visible_events, empty_text='当前没有新的可见事件。', limit=4)}
            </div>
          </article>
        </div>
        <details class="web-shell-advanced">
          <summary>高级 / Debug</summary>
          <ul class="meta-list">
            <li>完整 session id：<code>{escape(session_id)}</code></li>
            <li>viewer id：<code>{escape(viewer_id)}</code></li>
            <li>scene id：<code>{escape(str(current_scene.get('scene_id') or '无'))}</code></li>
            <li>current actor id：<code>{escape(current_actor_id or '无')}</code></li>
            <li>当前行动者（可见名称）：{escape(current_actor_name)}</li>
            <li>visibility boundary：investigator-scoped view only</li>
          </ul>
        </details>
      </section>
    """


def _render_investigator_workspace_page(
    *,
    session_id: str,
    viewer_id: str,
    view: dict[str, Any],
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
) -> HTMLResponse:
    participants = [
        participant
        for participant in view.get("participants") or []
        if isinstance(participant, dict)
    ]
    participant_by_id = _participant_map(participants)
    participant = participant_by_id.get(viewer_id) or {}
    own_character_state = view.get("own_character_state") or {}
    own_private_state = view.get("own_private_state") or {}
    viewer_name = str(participant.get("display_name") or viewer_id)
    visible_clues = [
        clue for clue in (view.get("scenario") or {}).get("clues") or [] if isinstance(clue, dict)
    ]
    current_scene = view.get("current_scene") or {}
    combat_context = view.get("combat_context") or {}
    combat_status = str(combat_context.get("status") or CombatStatus.ACTIVE.value)
    combat_status_label = (
        f"战斗已结束：{_combat_end_reason_label(combat_context.get('end_reason'))}"
        if combat_context and combat_status == CombatStatus.RESOLVED.value
        else "战斗进行中"
        if combat_context
        else "未建立战斗顺序"
    )
    legacy_href = f"/playtest/sessions/{session_id}/investigator/{viewer_id}"
    sidebar_snapshot = {
        "session_id": session_id,
        "status": view.get("session_status"),
        "playtest_group": view.get("playtest_group"),
        "scenario": {"title": (view.get("scenario") or {}).get("title")},
        "participants": participants,
        "keeper_id": None,
        "keeper_name": view.get("keeper_name"),
        "current_scene": current_scene,
        "combat_context": combat_context,
    }
    session_status = str(
        view.get("session_status") or view.get("status") or SessionStatus.PLANNED.value
    )
    skill_options = _investigator_skill_options(participant, own_character_state)
    attribute_options = _investigator_attribute_options(participant)
    target_options = _investigator_target_options(participants)
    first_aid_skill_options = _investigator_first_aid_skill_options(
        participant,
        own_character_state,
    )
    pending_damage_context = (
        own_character_state.get("pending_damage_context")
        if isinstance(own_character_state.get("pending_damage_context"), dict)
        else None
    )
    visible_authoritative_actions = [
        action
        for action in view.get("visible_authoritative_actions") or []
        if isinstance(action, dict)
    ]
    pending_san_check_prompt = next(
        (
            prompt
            for prompt in _pending_san_check_prompt_payloads(
                visible_authoritative_actions
            )
            if prompt.get("target_actor_id") == viewer_id
        ),
        None,
    )
    push_check_workflow = _push_check_workflow_payloads(
        visible_authoritative_actions
    )
    clue_share_workflow = _clue_share_workflow_payloads(
        visible_authoritative_actions
    )
    current_luck = int(own_character_state.get("current_luck") or 0)
    luck_spend_opportunities = _luck_spend_workflow_payloads(
        visible_authoritative_actions,
        current_luck=current_luck,
    )
    completed_notice = (
        """
        <section class="feedback-panel">
          <h2>本局已结束</h2>
          <p>当前页面保留结束后的查看状态；你仍可查看自己的可见信息和最近结果。</p>
        </section>
        """
        if session_status == SessionStatus.COMPLETED.value
        else ""
    )
    body = (
        _page_head(
            eyebrow="调查员工作区 / Investigator Workspace",
            title=f"{viewer_name} 的调查员工作区",
            summary="你当前只会看到此调查员可见的信息。Keeper-only 内容不会在这里公开。",
            actions=[
                ("会话总览", f"/app/sessions/{session_id}", "ghost"),
                ("高级调查员详情", legacy_href, ""),
                ("资料", f"/app/knowledge?{urlencode({'session_id': session_id})}", "secondary"),
            ],
        )
        + (
            '<div class="local-safety-banner">'
            "仅显示调查员可见信息 · Keeper-only 内容不会公开 · "
            "提交行动不会自动调用 provider"
            "</div>"
        )
        + completed_notice
        + _notice_block(notice)
        + _detail_block(detail)
        + _render_investigator_operation_result(action_result)
        + _render_investigator_first_turn_human_surface(
            session_id=session_id,
            viewer_id=viewer_id,
            view=view,
        )
        + f"""
        <section class="content-grid">
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>常驻状态</h2>
                  <p>HP / SAN / MP / 伤势状态必须常驻，而不是埋在长表单后面。</p>
                </div>
              </div>
              {_character_snapshot(participant, own_character_state)}
              <ul class="meta-list">
                <li>当前场景：{escape(str(current_scene.get('title') or '未知场景'))}</li>
                <li>职业：{escape(str((participant.get('character') or {}).get('occupation') or '调查员'))}</li>
                <li>可见线索数：{escape(str(len(visible_clues)))}</li>
              </ul>
            </section>
            {_render_investigator_development_controls(
                session_id=session_id,
                viewer_id=viewer_id,
                view=view,
                own_character_state=own_character_state,
            )}
            {_render_investigator_clue_share_controls(
                session_id=session_id,
                viewer_id=viewer_id,
                session_status=session_status,
                state_version=int(view.get('state_version') or 0),
                participants=participants,
                visible_clues=visible_clues,
                workflow=clue_share_workflow,
            )}
            {_render_investigator_chase_controls(
                session_id=session_id,
                viewer_id=viewer_id,
                view=view,
                skill_options=skill_options,
                session_status=session_status,
            )}
            <section id="investigator-action-tools" class="surface">
              <div class="surface-header">
                <div>
                  <h2>行动与检定</h2>
                  <p>先声明你要做什么；技能与属性可按当前行动检定，理智检定则由 Keeper 发起并锁定参数。</p>
                </div>
              </div>
              <article id="investigator-free-action" class="list-card">
                <h3>声明调查行动</h3>
                {_render_investigator_free_action_form(
                    session_id=session_id,
                    viewer_id=viewer_id,
                    session_status=session_status,
                    state_version=int(view.get('state_version') or 0),
                    demo_round_token=str(
                        (view.get("demo_round_status") or {}).get("round_token") or ""
                    )
                    or None,
                    player_turn_token=str(
                        (view.get("player_turn_status") or {}).get("turn_token") or ""
                    )
                    or None,
                    block_reason=_fog_harbor_investigator_action_block_reason(
                        view,
                        viewer_id=viewer_id,
                    ),
                )}
              </article>
              <div class="surface-grid">
                <article class="list-card">
                  <h3>技能检定</h3>
                  {_render_investigator_skill_form(
                      session_id=session_id,
                      viewer_id=viewer_id,
                      skill_options=skill_options,
                      session_status=session_status,
                      state_version=int(view.get('state_version') or 0),
                      demo_round_token=str(
                          (view.get("demo_round_status") or {}).get("round_token") or ""
                      )
                      or None,
                      player_turn_token=str(
                          (view.get("player_turn_status") or {}).get("turn_token") or ""
                      )
                      or None,
                      block_reason=_fog_harbor_investigator_rule_check_block_reason(
                          view,
                          viewer_id=viewer_id,
                      ),
                  )}
                </article>
                <article class="list-card">
                  <h3>属性检定</h3>
                  {_render_investigator_attribute_form(
                      session_id=session_id,
                      viewer_id=viewer_id,
                      attribute_options=attribute_options,
                      session_status=session_status,
                      state_version=int(view.get('state_version') or 0),
                      demo_round_token=str(
                          (view.get("demo_round_status") or {}).get("round_token") or ""
                      )
                      or None,
                      player_turn_token=str(
                          (view.get("player_turn_status") or {}).get("turn_token") or ""
                      )
                      or None,
                      block_reason=_fog_harbor_investigator_rule_check_block_reason(
                          view,
                          viewer_id=viewer_id,
                      ),
                  )}
                </article>
                <article class="list-card">
                  <h3>理智检定</h3>
                  {_render_investigator_san_form(
                      session_id=session_id,
                      viewer_id=viewer_id,
                      session_status=session_status,
                      state_version=int(view.get('state_version') or 0),
                      pending_prompt=pending_san_check_prompt,
                  )}
                </article>
              </div>
              {_render_investigator_luck_spend_controls(
                  session_id=session_id,
                  viewer_id=viewer_id,
                  session_status=session_status,
                  state_version=int(view.get('state_version') or 0),
                  current_luck=current_luck,
                  opportunities=luck_spend_opportunities,
              )}
              {_render_investigator_push_check_controls(
                  session_id=session_id,
                  viewer_id=viewer_id,
                  session_status=session_status,
                  state_version=int(view.get('state_version') or 0),
                  workflow=push_check_workflow,
              )}
            </section>
          </div>
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>主要动作</h2>
                  <p>需要时可在这里发起攻击、结算待处理伤害或进行紧急急救。</p>
                </div>
              </div>
              <div class="surface-grid">
                <article class="list-card">
                  <h3>近战攻击</h3>
                  {_render_investigator_melee_form(session_id=session_id, viewer_id=viewer_id, target_options=target_options, session_status=session_status)}
                </article>
                <article class="list-card">
                  <h3>远程攻击</h3>
                  {_render_investigator_ranged_form(session_id=session_id, viewer_id=viewer_id, target_options=target_options, session_status=session_status)}
                </article>
                <article class="list-card">
                  <h3>伤害结算</h3>
                  {_render_investigator_damage_form(session_id=session_id, viewer_id=viewer_id, pending_damage_context=pending_damage_context, session_status=session_status)}
                </article>
                <article class="list-card">
                  <h3>紧急急救</h3>
                  {_render_investigator_first_aid_form(session_id=session_id, viewer_id=viewer_id, target_options=target_options, skill_options=first_aid_skill_options, session_status=session_status)}
                </article>
              </div>
              <div class="toolbar">
                <a class="button-link ghost" href="{escape(legacy_href, quote=True)}">旧版调查员详细页</a>
              </div>
            </section>
            <details class="surface collapsible-surface">
              <summary class="collapsible-summary">
                <div>
                  <p class="eyebrow">按需展开</p>
                  <h2>战斗摘要</h2>
                  <p>战斗顺序与待结算伤害不会抢占调查首屏。</p>
                </div>
              </summary>
              <div class="collapsible-body">
                <ul class="meta-list">
                  <li>战斗状态：{escape(combat_status_label)}</li>
                  <li>当前行动者：{escape(str((participant_by_id.get(str(combat_context.get('current_actor_id') or '')) or {}).get('display_name') or ('—' if combat_status == CombatStatus.RESOLVED.value else '未建立战斗顺序')))}</li>
                  <li>当前回合：{escape(str(combat_context.get('round_number') or '—'))}</li>
                  <li>顺序人数：{escape(str(len(combat_context.get('turn_order') or [])))}</li>
                  <li>会话状态：{escape(_status_label(session_status))}</li>
                </ul>
                {
                    f'<p class="meta-line">待结算伤害：{escape(str((own_character_state.get("pending_damage_context") or {}).get("attack_label") or "无"))}</p>'
                    if own_character_state.get("pending_damage_context")
                    else '<p class="meta-line">当前没有待结算伤害上下文。</p>'
                }
              </div>
            </details>
            <details class="surface collapsible-surface">
              <summary class="collapsible-summary">
                <div>
                  <p class="eyebrow">仅当前调查员</p>
                  <h2>私有备注</h2>
                  <p>只展示属于该调查员自己的私有记录，默认折叠。</p>
                </div>
              </summary>
              <div class="collapsible-body card-list">
                {_render_private_notes(own_private_state, own_character_state)}
              </div>
            </details>
          </div>
        </section>
        """
    )
    return render_web_app_shell(
        title=f"{viewer_name} - 调查员工作区",
        sidebar_html=_render_sidebar(
            active_section="investigator",
            session_snapshot=sidebar_snapshot,
            active_viewer_id=viewer_id,
        ),
        body_html=body,
    )


def _render_knowledge_source_card(source: dict[str, Any], *, session_id: str | None = None) -> str:
    source_id = str(source.get("source_id") or "")
    detail_href = (
        f"/app/knowledge/{quote(source_id)}?{urlencode({'session_id': session_id})}"
        if session_id
        else f"/app/knowledge/{quote(source_id)}"
    )
    summary = _excerpt(
        source.get("normalized_text")
        or source.get("raw_text")
        or (
            f"人物卡提取：{(source.get('character_sheet_extraction') or {}).get('investigator_name')}"
            if source.get("character_sheet_extraction")
            else ""
        ),
        limit=140,
    )
    return f"""
      <article class="list-card">
        <div class="list-head">
          <h3>{escape(str(source.get('source_title_zh') or source_id or '未命名资料'))}</h3>
          <span class="tag">{escape(str(source.get('ingest_status') or 'registered'))}</span>
        </div>
        <p>{escape(summary or '当前资料尚无摘要，可进入详情页查看预览或继续补文本。')}</p>
        <ul class="meta-list">
          <li>source_id：<code>{escape(source_id)}</code></li>
          <li>类型：{escape(str(source.get('source_kind') or 'unknown'))}</li>
          <li>格式：{escape(str(source.get('source_format') or 'unknown'))}</li>
          <li>chunk_count：{escape(str(source.get('chunk_count', 0)))}</li>
        </ul>
        <div class="toolbar">
          <a class="button-link secondary" href="{escape(detail_href, quote=True)}">App 详情</a>
          <a class="button-link ghost" href="/playtest/knowledge/{escape(source_id)}">Legacy 详情</a>
        </div>
      </article>
    """


def _render_case_file_clue_cards(
    clues: list[dict[str, Any]],
    *,
    related_scene_by_clue_id: dict[str, str],
    empty_text: str,
) -> str:
    if not clues:
        return f'<p class="empty">{escape(empty_text)}</p>'
    return "".join(
        f"""
        <article class="list-card case-file-clue-card">
          <div class="list-head">
            <h3>{escape(str(clue.get('title') or '未命名线索'))}</h3>
            <span class="tag success">{escape(str(clue.get('visibility_scope') or 'public'))}</span>
          </div>
          <p>{escape(_excerpt(clue.get('text'), limit=180))}</p>
          <p class="meta-line">状态：{escape(str(clue.get('status') or 'undiscovered'))}</p>
          <p class="meta-line">关联场景 / 线索链：{escape(related_scene_by_clue_id.get(str(clue.get('clue_id') or ''), '尚未登记公开关联场景'))}</p>
        </article>
        """
        for clue in clues
    )


def _render_knowledge_clue_archive_surface(
    *,
    session_id: str | None,
    session_snapshot: dict[str, Any] | None,
) -> str:
    snapshot = session_snapshot or {}
    scenario = snapshot.get("scenario") or {}
    clues = [
        item for item in scenario.get("clues") or [] if isinstance(item, dict)
    ]
    public_clues = _public_recap_items(clues)
    keeper_only_clues = [
        item
        for item in clues
        if str(item.get("visibility_scope") or "")
        in {VisibilityScope.KP_ONLY.value, VisibilityScope.SYSTEM_INTERNAL.value}
    ]
    hidden_clues = [
        item
        for item in clues
        if item not in public_clues and item not in keeper_only_clues
    ]
    open_threads = [
        item
        for item in public_clues
        if str(item.get("status") or "undiscovered")
        != "shared_with_party"
    ]
    public_scenes = [
        item
        for item in _public_recap_items(
            [
                scene
                for scene in scenario.get("scenes") or []
                if isinstance(scene, dict) and scene.get("revealed") is True
            ]
        )
    ]
    related_scene_by_clue_id: dict[str, str] = {}
    for scene in public_scenes:
        for clue_id in scene.get("linked_clue_ids") or []:
            related_scene_by_clue_id[str(clue_id)] = str(
                scene.get("title") or "公开场景"
            )
    participants = [
        item
        for item in snapshot.get("participants") or []
        if isinstance(item, dict)
    ]
    investigators = _human_investigators(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    first_investigator_href = (
        f"/app/sessions/{session_id}/investigator/"
        f"{str(investigators[0].get('actor_id') or '')}"
        if session_id and investigators
        else (f"/app/sessions/{session_id}" if session_id else "/app/sessions")
    )
    public_clue_html = _render_case_file_clue_cards(
        public_clues,
        related_scene_by_clue_id=related_scene_by_clue_id,
        empty_text="当前没有新的玩家可见线索。",
    )
    open_thread_html = _render_case_file_clue_cards(
        open_threads,
        related_scene_by_clue_id=related_scene_by_clue_id,
        empty_text="当前没有登记的未解事项。",
    )
    if session_id:
        navigation_html = f"""
          <a class="context-link" href="/app/sessions/{escape(session_id)}/keeper"><span>回到主持人工作区</span><span class="nav-meta">Keeper</span></a>
          <a class="context-link" href="/app/sessions/{escape(session_id)}/recap"><span>查看回顾 / 审查</span><span class="nav-meta">Recap</span></a>
          <a class="context-link" href="{escape(first_investigator_href, quote=True)}"><span>进入调查员视图</span><span class="nav-meta">Investigator</span></a>
          <a class="context-link" href="/app/sessions/{escape(session_id)}"><span>查看会话总览</span><span class="nav-meta">Overview</span></a>
        """
    else:
        navigation_html = """
          <a class="context-link" href="/app/sessions"><span>返回会话列表</span><span class="nav-meta">Sessions</span></a>
          <a class="context-link" href="/playtest/knowledge"><span>登记或扫描资料</span><span class="nav-meta">Legacy Knowledge</span></a>
        """
    return f"""
      <section id="knowledge-case-file-header" class="surface knowledge-case-file-header">
        <div class="surface-header">
          <div>
            <p class="eyebrow">Case file / Clue archive</p>
            <h2>案件资料</h2>
            <p>这里整理当前会话的线索、公开信息、Keeper 备注与未解事项。</p>
          </div>
          <span class="tag success">{escape(str(scenario.get('title') or '未绑定会话'))}</span>
        </div>
        <div class="local-safety-banner">
          玩家可见区域只显示 public / shared_clue；Keeper-only 与 hidden clue 默认不公开。资料页不会自动推进场景。
        </div>
      </section>
      <section id="knowledge-player-visible-clues" class="surface">
        <div class="surface-header">
          <div>
            <h2>玩家可见线索</h2>
            <p>只允许 visibility scope 为 public 或 shared_clue 的线索进入此区域。</p>
          </div>
          <span class="tag">{escape(str(len(public_clues)))} 条</span>
        </div>
        <div class="card-list">{public_clue_html}</div>
      </section>
      <section class="content-grid knowledge-archive-grid">
        <section id="knowledge-open-threads" class="surface">
          <div class="surface-header">
            <div>
              <h2>未解事项</h2>
              <p>仅从已经允许玩家看到的线索中整理，不推测隐藏答案。</p>
            </div>
          </div>
          <div class="card-list">{open_thread_html}</div>
        </section>
        <section id="knowledge-review-status" class="surface">
          <div class="surface-header">
            <div>
              <h2>资料审查状态</h2>
              <p>计数来自当前 session snapshot，不补造不存在的线索。</p>
            </div>
          </div>
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">玩家可见</p>
              <strong>{escape(str(len(public_clues)))}</strong>
              <span>public / shared_clue</span>
            </article>
            <article class="metric">
              <p class="metric-label">Keeper-only</p>
              <strong>{escape(str(len(keeper_only_clues)))}</strong>
              <span>正文未复制到公开区</span>
            </article>
            <article class="metric">
              <p class="metric-label">未公开 / 受限</p>
              <strong>{escape(str(len(hidden_clues)))}</strong>
              <span>hidden / private / subset</span>
            </article>
          </div>
        </section>
      </section>
      <details id="knowledge-keeper-private-notes" class="surface collapsible-surface">
        <summary class="collapsible-summary">
          <div>
            <p class="eyebrow">Keeper only</p>
            <h2>Keeper 私密备注</h2>
            <p>不要直接公开给玩家。此无鉴权索引只显示数量，不复制线索标题或正文。</p>
          </div>
        </summary>
        <div class="collapsible-body">
          <p>{escape(str(len(keeper_only_clues)))} 条 Keeper-only / system-internal 线索已隔离。</p>
        </div>
      </details>
      <details id="knowledge-hidden-clues" class="surface collapsible-surface">
        <summary class="collapsible-summary">
          <div>
            <p class="eyebrow">Unrevealed</p>
            <h2>未公开线索</h2>
            <p>这些线索尚未公开；不要放入玩家可见区域。</p>
          </div>
        </summary>
        <div class="collapsible-body">
          <p>{escape(str(len(hidden_clues)))} 条 hidden / private / shared-subset 线索仍保持隔离。</p>
        </div>
      </details>
      <section id="knowledge-next-places" class="surface">
        <div class="surface-header">
          <div>
            <h2>下一步</h2>
            <p>沿用现有工作区入口，不在资料页自动推进任何场景。</p>
          </div>
        </div>
        <div class="link-stack">{navigation_html}</div>
      </section>
    """


def _render_knowledge_index_page(
    *,
    sources: list[dict[str, Any]],
    session_id: str | None = None,
    session_snapshot: dict[str, Any] | None = None,
) -> HTMLResponse:
    ingested_count = sum(1 for source in sources if source.get("ingest_status") == "ingested")
    character_sheet_count = sum(1 for source in sources if source.get("source_kind") == "character_sheet")
    body = (
        _page_head(
            eyebrow="资料 / Knowledge Workspace",
            title="案件资料与线索库",
            summary="先查看当前会话中允许公开的线索与未解事项；资料源和 provenance 按需展开。",
            actions=[
                ("创建原创调查员", "/app/investigators/new", ""),
                ("登记或扫描资料", "/playtest/knowledge", ""),
                ((f"返回当前 Session" if session_id else "返回 Sessions"), (f"/app/sessions/{session_id}" if session_id else "/app/sessions"), "ghost"),
                ("旧版 Knowledge", "/playtest/knowledge", "ghost"),
            ],
        )
        + _render_knowledge_clue_archive_surface(
            session_id=session_id,
            session_snapshot=session_snapshot,
        )
        + f"""
        <details class="surface collapsible-surface">
          <summary class="collapsible-summary">
            <div>
              <p class="eyebrow">高级 / Debug / Provenance</p>
              <h2>准备资料 / 模板卡 / 扫描</h2>
              <p>原始 source ids、格式、chunk 计数、人物卡创建与 legacy ingest 入口默认折叠。</p>
            </div>
          </summary>
          <div class="collapsible-body">
        <section class="surface">
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">Sources</p>
              <strong>{escape(str(len(sources)))}</strong>
              <span>已登记资料</span>
            </article>
            <article class="metric">
              <p class="metric-label">Ingested</p>
              <strong>{escape(str(ingested_count))}</strong>
              <span>已入库资料</span>
            </article>
            <article class="metric">
              <p class="metric-label">Template Cards</p>
              <strong>{escape(str(character_sheet_count))}</strong>
              <span>人物卡来源</span>
            </article>
          </div>
        </section>
        <section class="surface">
          <div class="surface-header">
            <div>
              <h2>资料列表</h2>
              <p>这轮先前端化浏览与入口，登记 / ingest / 扫描表单继续走 legacy knowledge 页面。</p>
            </div>
          </div>
          <div class="card-list">
            {
                ''.join(_render_knowledge_source_card(source, session_id=session_id) for source in sources)
                if sources
                else '<p class="empty">当前还没有已登记的知识资料。</p>'
            }
          </div>
        </section>
          </div>
        </details>
        """
    )
    sidebar_snapshot = {"session_id": session_id} if session_id else None
    return render_web_app_shell(
        title="案件资料与线索库",
        sidebar_html=_render_sidebar(active_section="knowledge", session_snapshot=sidebar_snapshot),
        body_html=body,
    )


def _render_knowledge_detail_page(
    *,
    source_id: str,
    source: dict[str, Any],
    preview_chunks: list[dict[str, Any]],
    session_id: str | None = None,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    working_note_value: str = "",
    working_note_completion_notice: str | None = None,
    assistant_result: LocalLLMAssistantResult | None = None,
    assistant_scope: dict[str, str] | None = None,
    selected_assistant_task: str | None = None,
) -> HTMLResponse:
    summary = _excerpt(
        source.get("normalized_text")
        or source.get("raw_text")
        or (
            f"人物卡提取：{(source.get('character_sheet_extraction') or {}).get('investigator_name')}"
            if source.get("character_sheet_extraction")
            else ""
        ),
        limit=220,
    )
    chunk_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(chunk.get('title_zh') or chunk.get('resolved_topic') or chunk.get('topic_key') or '资料片段'))}</h3>
          </div>
          <p>{escape(_excerpt(chunk.get('content') or chunk.get('text'), limit=180))}</p>
        </article>
        """
        for chunk in preview_chunks
    )
    extraction = source.get("character_sheet_extraction") or {}
    is_character_sheet = source.get("source_kind") == "character_sheet"
    is_xlsx_character_sheet = (
        is_character_sheet and source.get("source_format") == "xlsx"
    )
    source_metadata = source.get("source_metadata") or {}
    is_manual_character_sheet = (
        is_character_sheet
        and source_metadata.get("creation_origin") == "manual_web_builder"
    )
    character_setup_html = ""
    if is_character_sheet and extraction:
        setup_query = urlencode(
            {
                "investigator_1_source_id": source_id,
            }
        )
        review = source.get("character_sheet_review") or {}
        if is_manual_character_sheet:
            review_label = "Keeper 已确认"
        else:
            review_label = (
                "待 Keeper 人工复核"
                if review.get("manual_review_required")
                else "提取结果可供建局选择"
            )
        safe_private_presence_html = ""
        if is_manual_character_sheet:
            safe_private_presence_html = f"""
                <ul class="meta-list">
                  <li>调查员私有备注：{'已填写' if source_metadata.get('player_private_notes_present') == 'true' else '未填写'}</li>
                  <li>Keeper-only 秘密：{'已填写' if source_metadata.get('keeper_secret_present') == 'true' else '未填写'}</li>
                  <li>技能点审查：{escape(str(source_metadata.get('skill_point_budget_status') or '旧版人物卡未记录'))}</li>
                  <li>技能基础值审查：{escape(str(source_metadata.get('skill_base_value_review_status') or '旧版人物卡未记录'))}</li>
                  <li>信用评级审查：{escape(str(source_metadata.get('credit_rating_review_status') or '旧版人物卡未记录'))}</li>
                  <li>信用评级：{escape(str(source_metadata.get('credit_rating') or '—'))}（职业范围 {escape(str(source_metadata.get('credit_rating_occupation_minimum') or '—'))}–{escape(str(source_metadata.get('credit_rating_occupation_maximum') or '—'))}）</li>
                  <li>生活水平：{escape(str(source_metadata.get('living_standard_label') or '旧版人物卡未记录'))}</li>
                  <li>当前现金：{escape(str(source_metadata.get('cash_label') or '—'))}；其他资产：{escape(str(source_metadata.get('other_assets_label') or '—'))}；消费水平：{escape(str(source_metadata.get('spending_level_label') or '—'))}</li>
                  <li>职业点：{escape(str(source_metadata.get('occupation_points_spent') or '—'))} / {escape(str(source_metadata.get('occupation_point_budget') or '—'))}</li>
                  <li>兴趣点：{escape(str(source_metadata.get('personal_interest_points_spent') or '—'))} / {escape(str(source_metadata.get('personal_interest_point_budget') or '—'))}</li>
                  <li>基础值异常：数值不一致 {escape(str(source_metadata.get('skill_base_value_mismatch_count') or '0'))}；未识别 {escape(str(source_metadata.get('skill_base_value_unrecognized_count') or '0'))}</li>
                  <li>Keeper 技能规则覆盖：{'已使用' if source_metadata.get('skill_rule_override_used') == 'true' else '未使用'}</li>
                  <li>规则参考：{escape(str(source_metadata.get('rules_reference') or MANUAL_INVESTIGATOR_RULE_REFERENCE))}</li>
                  <li>技能点参考：{escape(str(source_metadata.get('skill_point_rules_reference') or MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE))}</li>
                  <li>财务参考：{escape(str(source_metadata.get('financial_rules_reference') or MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE))}</li>
                  <li>字段模板：{escape(str(source_metadata.get('template_reference') or MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE))}</li>
                </ul>
            """
        character_setup_html = f"""
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>人物卡已就绪</h2>
                  <p>只把姓名、职业与技能摘要带入 setup 选择器；私人备注不会显示在公开 setup 页。</p>
                </div>
              </div>
              <article class="list-card">
                <div class="list-head">
                  <h3>{escape(str(extraction.get('investigator_name') or '未命名调查员'))}</h3>
                  <span class="tag warn">{escape(review_label)}</span>
                </div>
                <p>职业：{escape(str(extraction.get('occupation') or '未标注职业'))}</p>
                <p class="meta-line">已识别 {escape(str(len(extraction.get('skills') or {})))} 项技能</p>
                {safe_private_presence_html}
                <a class="button-link" href="/app/setup?{escape(setup_query, quote=True)}">用这张人物卡创建新局</a>
              </article>
            </section>
        """
    elif is_xlsx_character_sheet:
        character_setup_html = f"""
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>提取人物卡</h2>
                  <p>读取已登记的本地 XLSX，生成结构化人物卡摘要并进入人工复核；不会创建或修改 session。</p>
                </div>
              </div>
              <form method="post" action="/app/knowledge/{quote(source_id)}/import-character-sheet" class="form-stack">
                <input type="hidden" name="session_id" value="{escape(session_id or '', quote=True)}" />
                <button class="button-button" type="submit">提取并复核人物卡</button>
              </form>
              <p class="helper">模板锚点：{escape(PLAYTEST_CHARACTER_TEMPLATE_REFERENCE)}；提取后仍需 Keeper 检查职业、技能与私人字段。</p>
            </section>
        """
    working_note_target_id = f"knowledge-work-note-{source_id}"
    working_note_status_id = f"knowledge-work-note-status-{source_id}"
    working_note_flow_status_id = f"knowledge-work-note-flow-status-{source_id}"
    assistant_scope = assistant_scope or _knowledge_source_scope_metadata(source)
    assistant_adoption = _knowledge_assistant_adoption(
        assistant_result,
        source=source,
        assistant_scope=assistant_scope,
    )
    adoption_matches_working_note = _assistant_targets_current_object(
        assistant_adoption,
        target_kind="knowledge_work_note",
        source_object_kind="knowledge_source",
        source_object_id=source_id,
    )
    working_note_adopted_status_text = ""
    if assistant_adoption is not None and adoption_matches_working_note:
        working_note_adopted_status_text = (
            f"已带入 {assistant_adoption['draft_kind_label']}。来源："
            f"{assistant_adoption['source_context_label']} 当前仍需人工编辑并提交。"
        )
    body = (
        _page_head(
            eyebrow="Knowledge Detail",
            title=str(source.get("source_title_zh") or source_id),
            summary="knowledge detail 已支持人物卡提取与建局衔接；补文本等其他修改动作仍由 legacy knowledge 页面承接。",
            actions=[
                (("返回 Knowledge"), (f"/app/knowledge?{urlencode({'session_id': session_id})}" if session_id else "/app/knowledge"), "ghost"),
                ("Legacy Detail", f"/playtest/knowledge/{source_id}", ""),
                ("继续去创建 Session", "/playtest/sessions/create", "secondary"),
            ],
        )
        + _notice_block(notice)
        + _detail_block(detail)
        + f"""
        <section class="content-grid">
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>资料摘要</h2>
                  <p>把 metadata、摘要和预览统一放进一页。</p>
                </div>
              </div>
              <p>{escape(summary or '当前资料还没有可显示的摘要。')}</p>
              <ul class="meta-list">
                <li>source_id：<code>{escape(source_id)}</code></li>
                <li>类型：{escape(str(source.get('source_kind') or 'unknown'))}</li>
                <li>格式：{escape(str(source.get('source_format') or 'unknown'))}</li>
                <li>状态：{escape(str(source.get('ingest_status') or 'registered'))}</li>
                <li>chunk_count：{escape(str(source.get('chunk_count', 0)))}</li>
              </ul>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>内容预览</h2>
                  <p>如果是模板卡提取，这里优先展示关键识别结果。</p>
                </div>
              </div>
              <div class="card-list">
                {
                    chunk_cards
                    or (
                        f'''
                        <article class="list-card">
                          <div class="list-head">
                            <h3>人物卡提取</h3>
                            <span class="tag">{escape(str(extraction.get("template_profile") or "template"))}</span>
                          </div>
                          <p>调查员：{escape(str(extraction.get("investigator_name") or "未命名调查员"))}</p>
                          <p class="meta-line">职业：{escape(str(extraction.get("occupation") or "未标注职业"))}</p>
                          <p class="meta-line">技能数：{escape(str(len(extraction.get("skills") or {})))}</p>
                        </article>
                        '''
                        if extraction
                        else '<p class="empty">当前资料还没有可展示的内容预览。</p>'
                    )
                }
              </div>
            </section>
          </div>
          <div class="card-list">
            {character_setup_html}
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>下一步</h2>
                  <p>人物卡提取已接入当前页面；补文本等其他修改动作继续复用旧页面，避免重写知识后端。</p>
                </div>
              </div>
              {_render_local_llm_assistant_panel(
                  title="Knowledge Assistant",
                  description="可选的本地 LLM 辅助块，只基于当前资料摘要和预览生成非权威摘要或追问建议。",
                  action=f"/app/knowledge/{quote(source_id)}/assistant",
                  tasks=KNOWLEDGE_ASSISTANT_TASKS,
                  selected_task=selected_assistant_task,
                  result=assistant_result,
                  hidden_fields={
                      "session_id": session_id or "",
                      "working_note": working_note_value,
                  },
                  extra_output_html=_render_assistant_draft_source(
                      assistant_scope=assistant_scope,
                      assistant_adoption=assistant_adoption,
                  ),
              )}
              <div class="divider"></div>
              <section class="surface">
                <div class="surface-header">
                  <div>
                    <h2>当前页工作备注</h2>
                    <p>只用于当前知识页的人手整理，不会写回资料内容或 metadata。</p>
                  </div>
                </div>
                <form method="post" action="/app/knowledge/{quote(source_id)}/working-note" class="form-stack">
                  <input type="hidden" name="session_id" value="{escape(session_id or "", quote=True)}" />
                  <label>
                    工作备注 / 假说
                    <textarea id="{escape(working_note_target_id)}" name="working_note" rows="8" placeholder="可把 assistant 摘要、关键点或追问先整理在这里，再人工确认。">{escape(working_note_value)}</textarea>
                  </label>
                  {_render_assistant_adopt_button(
                      assistant_adoption=assistant_adoption,
                      target_kind="knowledge_work_note",
                      target_id=working_note_target_id,
                      status_id=working_note_status_id,
                      status_text=working_note_adopted_status_text or None,
                      flow_status_id=working_note_flow_status_id,
                      flow_status_text="该草稿来自当前资料页的 assistant 生成。已带入：当前页工作备注框。当前仍待人工编辑并提交。",
                      source_object_kind="knowledge_source",
                      source_object_id=source_id,
                  )}
                  {
                      (
                          f'<p id="{escape(working_note_status_id)}" class="helper adoption-status">当前可采纳：'
                          f"{escape(assistant_adoption['draft_kind_label'])}。来源："
                          f"{escape(assistant_adoption['source_context_label'])} 目标：当前页工作备注框。"
                          ' 只会带入文本，不会自动提交。</p>'
                      )
                      if adoption_matches_working_note
                      else ""
                  }
                  {
                      (
                          f'<p id="{escape(working_note_flow_status_id)}" class="helper assistant-flow-status">'
                          '当前尚未带入。若采纳，将带入当前页工作备注框，之后仍需人工编辑并提交。</p>'
                      )
                      if adoption_matches_working_note
                      else ""
                  }
                  <button class="button-button secondary" type="submit">确认当前页工作备注</button>
                </form>
                {
                    (
                        f'<p class="helper assistant-completion-status">{escape(working_note_completion_notice)}</p>'
                    )
                    if working_note_completion_notice
                    else ""
                }
              </section>
              <div class="divider"></div>
              <div class="toolbar">
                <a class="button-link ghost" href="/playtest/knowledge/{escape(source_id)}">补文本 / ingest</a>
                <a class="button-link ghost" href="/playtest/knowledge">登记更多资料</a>
                <a class="button-link ghost" href="/playtest/sessions/create">去创建 Session</a>
              </div>
            </section>
          </div>
        </section>
        """
    )
    sidebar_snapshot = {"session_id": session_id} if session_id else None
    return render_web_app_shell(
        title=f"Knowledge {source_id}",
        sidebar_html=_render_sidebar(active_section="knowledge", session_snapshot=sidebar_snapshot),
        body_html=body,
    )

def _render_recap_page(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    context_pack: dict[str, Any] | None = None,
    compressed_context: dict[str, Any] | None = None,
    assistant_result: LocalLLMAssistantResult | None = None,
    selected_assistant_task: str | None = None,
) -> HTMLResponse:
    current_scene, beat_id, beat_title = _scene_and_beat(snapshot)
    reviewed_count = len(snapshot.get("reviewed_actions") or [])
    authoritative_count = len(snapshot.get("authoritative_actions") or [])
    body = (
        _page_head(
            eyebrow="回顾 / 审查 · Recap / Review",
            title=f"{str((snapshot.get('scenario') or {}).get('title') or session_id)} 回顾",
            summary="先看玩家可见的故事回顾与未解事项；Keeper 私密上下文和内部审计默认折叠。",
            actions=[
                ("会话总览", f"/app/sessions/{session_id}", "ghost"),
                ("主持人工作区", f"/app/sessions/{session_id}/keeper", "secondary"),
                ("旧版回顾", f"/playtest/sessions/{session_id}/recap", ""),
            ],
        )
        + _render_public_recap_human_surface(snapshot=snapshot)
        + f"""
        <details id="session-keeper-private-notes" class="surface collapsible-surface">
          <summary class="collapsible-summary">
            <div>
              <p class="eyebrow">Keeper only</p>
              <h2>Keeper 私密备注</h2>
              <p>不要直接公开给玩家。这里只报告受限内容数量，不复制私密正文。</p>
            </div>
          </summary>
          <div class="collapsible-body">
            <ul class="meta-list">
              <li>受限事件：{escape(str(len(snapshot.get('timeline') or []) - len(_public_recap_items(list(snapshot.get('timeline') or [])))))}</li>
              <li>管理审计：{escape(str(len(snapshot.get('audit_log') or [])))}</li>
              <li>Keeper context：在下方高级工作区中按需查看。</li>
            </ul>
          </div>
        </details>
        <details class="surface collapsible-surface">
          <summary class="collapsible-summary">
            <div>
              <p class="eyebrow">高级 / Debug</p>
              <h2>Keeper Recap 工具与内部记录</h2>
              <p>完整时间线、audit、context pack 与可选 assistant 默认折叠。</p>
            </div>
          </summary>
          <div class="collapsible-body">
        <section class="surface">
          <div class="metric-grid">
            <article class="metric">
              <p class="metric-label">状态</p>
              <strong>{escape(_status_label(snapshot.get('status')))}</strong>
              <span>{escape(str(snapshot.get('status') or ''))}</span>
            </article>
            <article class="metric">
              <p class="metric-label">当前场景 / Beat</p>
              <strong>{escape(current_scene)}</strong>
              <span>{escape(str(beat_id or '无'))} / {escape(str(beat_title or '未命名节点'))}</span>
            </article>
            <article class="metric">
              <p class="metric-label">Timeline</p>
              <strong>{escape(str(len(snapshot.get('timeline') or [])))}</strong>
              <span>已记录事件</span>
            </article>
            <article class="metric">
              <p class="metric-label">Review</p>
              <strong>{escape(str(reviewed_count))}</strong>
              <span>reviewed actions</span>
            </article>
            <article class="metric">
              <p class="metric-label">Authoritative</p>
              <strong>{escape(str(authoritative_count))}</strong>
              <span>authoritative actions</span>
            </article>
          </div>
        </section>
        <section class="content-grid">
          <div class="card-list">
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>最近时间线</h2>
                  <p>按最近记录优先展示，保持 closeout 可回看。</p>
                </div>
              </div>
              <div class="card-list">
                {_render_event_cards(list(reversed(snapshot.get('timeline') or [])), empty_text='当前还没有时间线事件。', limit=8)}
              </div>
            </section>
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>Audit / Review</h2>
                  <p>keeper review gate、lifecycle、hook material 更新等管理动作都在这里回看。</p>
                </div>
              </div>
              <div class="card-list">
                {_render_audit_cards(list(snapshot.get('audit_log') or []), empty_text='当前还没有管理审计记录。', limit=8)}
              </div>
            </section>
          </div>
          <div class="card-list">
            {
                _render_keeper_compressed_context_block(
                    compressed_context=compressed_context,
                    title="Compact Recap / 压缩工作摘要",
                    summary="把 keeper-side compact recap 固定挂在 recap 页，便于 closeout 回看，并优先供 recap assistant 与 future AI demo 复用。",
                )
                if compressed_context is not None
                else ""
            }
            {
                _render_keeper_context_pack_block(
                    context_pack=context_pack,
                    title="Keeper Context Pack",
                    summary="把 keeper-side 当前局势压缩层固定挂在 recap 页，便于 closeout 回看与后续 AI 输入复用。",
                )
                if context_pack is not None
                else ""
            }
            {_render_local_llm_assistant_panel(
                title="Recap Assistant",
                description="可选的本地 LLM 辅助块，只基于回顾页当前上下文生成 recap 草稿或待办摘要。",
                action=f"/app/sessions/{session_id}/recap/assistant",
                tasks=RECAP_ASSISTANT_TASKS,
                selected_task=selected_assistant_task,
                result=assistant_result,
                extra_output_html=(
                    _render_compressed_context_source_echo(
                        result=assistant_result,
                        compressed_context=compressed_context,
                        suggestion_label="recap 建议",
                    )
                    + _render_context_pack_source_echo(
                        result=assistant_result,
                        context_pack=context_pack,
                        suggestion_label="recap 建议",
                    )
                ),
            )}
            <section class="surface">
              <div class="surface-header">
                <div>
                  <h2>Closeout 摘要</h2>
                  <p>回顾页保留为 summary-first，而不是展开所有 payload。</p>
                </div>
              </div>
              <ul class="meta-list">
                <li>session_id：<code>{escape(session_id)}</code></li>
                <li>KP：{escape(str(snapshot.get('keeper_name') or 'KP'))}</li>
                <li>分组：{escape(_group_label(snapshot.get('playtest_group')))}</li>
                <li>当前场景：{escape(current_scene)}</li>
                <li>当前 beat：<span class="mono">{escape(str(beat_id or '无'))}</span></li>
                <li>reviewed_actions：{escape(str(reviewed_count))}</li>
                <li>authoritative_actions：{escape(str(authoritative_count))}</li>
              </ul>
            </section>
          </div>
        </section>
          </div>
        </details>
        """
    )
    return render_web_app_shell(
        title=f"{str((snapshot.get('scenario') or {}).get('title') or '未命名会话')} - 回顾",
        sidebar_html=_render_sidebar(active_section="recap", session_snapshot=snapshot),
        body_html=body,
    )


def _render_experimental_ai_demo_page(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    compressed_context: dict[str, Any],
    investigator_candidates: list[dict[str, Any]],
    selected_investigator_id: str | None,
    selected_investigator_view: dict[str, Any] | None,
    kp_result: LocalLLMAssistantResult | None,
    investigator_result: LocalLLMAssistantResult | None,
    current_turn_index: int = 0,
    kp_turn_bridge: dict[str, Any] | None = None,
    investigator_turn_bridge: dict[str, Any] | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    keeper_draft_applied: bool = False,
    visible_draft_applied: bool = False,
    orchestration_preview_html: str = "",
    one_shot_max_turns: int = EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    one_shot_run_result: ExperimentalOneShotRunResult | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
    one_shot_run_html: str = "",
    demo_boot: bool = False,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
) -> HTMLResponse:
    initial_run_button_label = (
        "重新基于当前主状态运行单轮实验"
        if current_turn_index > 0
        else "运行第 1 轮实验回合"
    )
    kp_turn_payload = _assistant_result_turn_bridge_payload(kp_result)
    investigator_turn_payload = _assistant_result_turn_bridge_payload(investigator_result)
    options_html = "".join(
        f'<option value="{escape(str(item.get("actor_id") or ""))}"{" selected" if str(item.get("actor_id") or "") == (selected_investigator_id or "") else ""}>'
        f'{escape(str(item.get("display_name") or item.get("actor_id") or "调查员"))}'
        f'（{escape(str(item.get("kind") or "unknown"))}）</option>'
        for item in investigator_candidates
    )
    autopilot_token_surface_html = _render_experimental_ai_demo_autopilot_token_surface(
        token_surface=_build_experimental_ai_demo_autopilot_token_surface(
            run_result=one_shot_run_result,
        )
    )
    last_run_recall_html = _render_experimental_autopilot_last_run_recall_surface(
        last_run_recall
    )
    next_last_run_recall = (
        _build_experimental_autopilot_last_run_recall_from_run_result(
            one_shot_run_result
        )
        if one_shot_run_result is not None
        else last_run_recall
    )
    last_run_recall_hidden_inputs_html = (
        _render_experimental_autopilot_last_run_recall_hidden_inputs(
            next_last_run_recall
        )
    )
    session_loop_surface_html = (
        _render_experimental_autonomous_session_loop_surface(
            session_id=session_id,
            checkpoint=session_loop_checkpoint,
            investigator_candidates=investigator_candidates,
            demo_boot=demo_boot,
        )
        if session_loop_checkpoint is not None
        else ""
    )
    primary_controls_html = _render_experimental_ai_demo_primary_controls(
        session_id=session_id,
        options_html=options_html,
        initial_run_button_label=initial_run_button_label,
        one_shot_max_turns=one_shot_max_turns,
        session_loop_surface_html=session_loop_surface_html,
        autopilot_token_surface_html=autopilot_token_surface_html,
        last_run_recall_html=last_run_recall_html,
        last_run_recall_hidden_inputs_html=last_run_recall_hidden_inputs_html,
        demo_boot=demo_boot,
        selected_investigator_id=selected_investigator_id or "",
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        keeper_turn_note_value=keeper_turn_note_value,
        visible_turn_note_value=visible_turn_note_value,
    )
    primary_observer_html = (
        one_shot_run_html
        or _render_experimental_one_shot_autoplay_observer_panel(
            last_run_recall=last_run_recall,
            session_loop_checkpoint=session_loop_checkpoint,
        )
    )
    turn_loop_html = _render_experimental_ai_demo_turn_loop_form(
        session_id=session_id,
        selected_investigator_id=selected_investigator_id or "",
        current_turn_index=current_turn_index,
        kp_result=kp_result,
        investigator_result=investigator_result,
        kp_payload=kp_turn_payload,
        investigator_payload=investigator_turn_payload,
        kp_turn_bridge=kp_turn_bridge,
        investigator_turn_bridge=investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        keeper_turn_note_value=keeper_turn_note_value,
        visible_turn_note_value=visible_turn_note_value,
        keeper_draft_applied=keeper_draft_applied,
        visible_draft_applied=visible_draft_applied,
    )
    secondary_inputs_html = _render_experimental_demo_collapsible_surface(
        section_id="experimental-demo-secondary-inputs",
        title="输入摘要与上下文",
        summary="低频输入区：AI KP 的 compressed context 与 AI investigator 的 visible-only 输入摘要。",
        badge="secondary inputs",
        helper_text="这些输入块仍然保留，但默认后移，避免首屏被输入说明挤占。",
        body_html=f"""
          <div class="card-list">
            {_render_keeper_compressed_context_block(
                compressed_context=compressed_context,
                title="AI KP 输入：Compressed Context",
                summary="AI KP 只吃 keeper-side compact recap / compressed context，不直接读取主状态全量 dump。",
            )}
            {_render_experimental_investigator_input_block(
                investigator_view=selected_investigator_view,
            )}
          </div>
        """,
    )
    secondary_outputs_html = _render_experimental_demo_collapsible_surface(
        section_id="experimental-demo-secondary-outputs",
        title="实验输出详情",
        summary="低频输出区：当前轮 AI KP / AI investigator 的候选输出与来源回显。",
        badge="secondary outputs",
        helper_text="输出能力未删除，只是默认收进折叠区；Keeper 需要细看时再展开。",
        body_html=f"""
          <div class="card-list">
            {_render_experimental_ai_demo_output_block(
                title="AI KP Demo Output",
                summary="候选的 scene framing / pressure / next beat / NPC reaction 草稿，仅供 Keeper 比较。",
                result=kp_result,
                source_echo_html=(
                    _render_experimental_demo_source_echo(
                        result=kp_result,
                        title="AI KP 输入来源",
                        lines=[
                            "本次 AI KP 实验输出仅基于 keeper-side Compressed Context 与最多 3 条近期事件摘要。",
                            "说明：这是 experimental / non-authoritative narration draft，不会自动推进 session。",
                        ],
                    )
                    + _render_experimental_kp_continuity_source_echo(
                        result=kp_result,
                        turn_bridge=kp_turn_bridge,
                    )
                ),
            )}
            {_render_experimental_ai_demo_output_block(
                title="AI Investigator Demo Output",
                summary="候选的调查员行动提案、行动理由与可继续追问方向，仅供观察 AI investigator reasoning loop。",
                result=investigator_result,
                source_echo_html=(
                    _render_experimental_demo_source_echo(
                        result=investigator_result,
                        title="AI Investigator 输入来源",
                        lines=[
                            "本次 AI investigator 实验输出只基于所选调查员的可见状态摘要。",
                            "输入范围：可见场景、可见线索、最近事件、角色状态与战斗摘要，不含 keeper-only 信息。",
                            "说明：这是 experimental / non-authoritative action proposal，不会自动执行。",
                        ],
                    )
                    + _render_experimental_investigator_continuity_source_echo(
                        result=investigator_result,
                        turn_bridge=investigator_turn_bridge,
                    )
                ),
            )}
          </div>
        """,
    )
    secondary_preview_html = _render_experimental_demo_collapsible_surface(
        section_id="experimental-demo-secondary-preview",
        title="Self-play 预演链详情",
        summary="低频预演区：串行 preview AI KP、AI investigator、keeper continuity draft 与 visible continuity draft。",
        badge="preview chain",
        helper_text="预演链继续保留，但默认收起，避免首屏被 step-by-step 预演明细占满。",
        body_html=orchestration_preview_html,
    )
    secondary_evaluation_html = _render_experimental_demo_collapsible_surface(
        section_id="experimental-demo-secondary-rubric",
        title="当前页实验评估",
        summary="低频评估区：只用于 Keeper 对当前页实验做 page-local rubric review。",
        badge="page-local rubric",
        helper_text="这仍是 page-local keeper review，不会写入 authoritative state。",
        body_html=_render_experimental_ai_demo_evaluation_rubric(
            session_id=session_id,
            selected_investigator_id=selected_investigator_id or "",
            current_turn_index=current_turn_index,
            kp_result=kp_result,
            investigator_result=investigator_result,
            kp_turn_bridge=kp_turn_bridge,
            investigator_turn_bridge=investigator_turn_bridge,
            evaluation_state=evaluation_state,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            keeper_draft_applied=keeper_draft_applied,
            visible_draft_applied=visible_draft_applied,
        ),
    )
    primary_workspace_html = (
        f"""
        <section id="experimental-demo-primary-workspace" class="experimental-primary-workspace two-column">
          <div class="card-list">
            {primary_observer_html}
          </div>
          <div class="card-list">
            {turn_loop_html}
          </div>
        </section>
        """
        if turn_loop_html
        else f"""
        <section id="experimental-demo-primary-workspace" class="experimental-primary-workspace">
          <div class="card-list">
            {primary_observer_html}
          </div>
        </section>
        """
    )
    body = (
        _page_head(
            eyebrow="internal / local web app · Local CoC Table",
            title="本地克苏鲁跑团桌面",
            summary="继续本地会话、推进一轮人工监督草稿、审查 AI 草稿。所有内容仍需人工审查。",
            actions=[
                (
                    "开始 / 继续",
                    _experimental_ai_demo_setup_boot_href_with_recall(
                        fresh=True,
                        recall=next_last_run_recall,
                    ),
                    "secondary",
                ),
                ("主持人工作区", f"/app/sessions/{session_id}/keeper", "ghost"),
                ("会话总览", f"/app/sessions/{session_id}", "ghost"),
            ],
        )
        + (
            '<div class="local-safety-banner">'
            "仅本地 · AI 草稿需人工审查 · 不自动执行 recovery · 不自动写入生产状态"
            "</div>"
        )
        + _notice_block(notice)
        + _detail_block(detail)
        + _render_experimental_ai_demo_workspace_strip(
            session_id=session_id,
            investigator_candidates=investigator_candidates,
            selected_investigator_id=selected_investigator_id,
            current_turn_index=current_turn_index,
            controls_html=primary_controls_html,
            next_last_run_recall=next_last_run_recall,
            session_loop_checkpoint=session_loop_checkpoint,
            demo_boot=demo_boot,
            one_shot_run_visible=bool(one_shot_run_html),
        )
        + primary_workspace_html
        + secondary_inputs_html
        + secondary_outputs_html
        + secondary_preview_html
        + secondary_evaluation_html
    )
    return render_web_app_shell(
        title=f"Session {session_id} Experimental AI Demo",
        sidebar_html=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body_html=body,
    )


def _render_app_keeper_from_service(
    *,
    service: SessionService,
    session_id: str,
    local_llm_service: LocalLLMService | None = None,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
    context_pack: dict[str, Any] | None = None,
    compressed_context: dict[str, Any] | None = None,
    narrative_note_value: str = "",
    narrative_completion_notice: str | None = None,
    narrative_result: LocalLLMAssistantResult | None = None,
    narrative_scope: dict[str, str] | None = None,
    selected_narrative_task: str | None = None,
    assistant_result: LocalLLMAssistantResult | None = None,
    assistant_scope: dict[str, str] | None = None,
    selected_assistant_task: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    try:
        session, keeper_view, checkpoints, warnings = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Keeper Workspace",
            title="Keeper 工作区不可用",
            summary="当前无法加载 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Keeper Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if assistant_result is None and local_llm_service is not None and not local_llm_service.enabled:
        assistant_result = _disabled_assistant_result(
            workspace_key="keeper_workspace",
            tasks=KEEPER_ASSISTANT_TASKS,
            selected_task=selected_assistant_task,
        )
    if narrative_result is None and local_llm_service is not None and not local_llm_service.enabled:
        narrative_result = _disabled_assistant_result(
            workspace_key="keeper_narrative_scaffolding",
            tasks=KEEPER_NARRATIVE_TASKS,
            selected_task=selected_narrative_task,
        )
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    if context_pack is None:
        context_pack = _build_keeper_context_pack_payload(
            service=service,
            session=session,
            keeper_view=keeper_view,
            runtime_assistance=runtime_assistance,
            narrative_note_value=narrative_note_value,
        )
    if compressed_context is None:
        compressed_context = _build_keeper_compressed_context_payload(
            service=service,
            context_pack=context_pack,
        )
    snapshot = session.model_dump(mode="json")
    snapshot["player_turn_status"] = _player_turn_status_payload(session)
    response = _render_keeper_workspace_page(
        session_id=session_id,
        snapshot=snapshot,
        keeper_view=keeper_view.model_dump(mode="json"),
        checkpoints=[checkpoint.model_dump(mode="json") for checkpoint in checkpoints],
        warnings=[warning.model_dump(mode="json") for warning in warnings],
        runtime_assistance=runtime_assistance,
        san_aftermath_suggestions=service.get_keeper_san_aftermath_suggestions(session=session),
        notice=notice,
        detail=detail,
        action_result=action_result,
        context_pack=context_pack,
        compressed_context=compressed_context,
        narrative_note_value=narrative_note_value,
        narrative_completion_notice=narrative_completion_notice,
        narrative_result=narrative_result,
        narrative_scope=narrative_scope,
        selected_narrative_task=selected_narrative_task,
        assistant_result=assistant_result,
        assistant_scope=assistant_scope,
        selected_assistant_task=selected_assistant_task,
    )
    response.status_code = status_code
    return response


def _render_app_knowledge_detail_from_service(
    *,
    knowledge_service: KnowledgeService,
    source_id: str,
    local_llm_service: LocalLLMService | None = None,
    session_id: str | None = None,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    working_note_value: str = "",
    working_note_completion_notice: str | None = None,
    assistant_result: LocalLLMAssistantResult | None = None,
    assistant_scope: dict[str, str] | None = None,
    selected_assistant_task: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    try:
        source, preview_chunks = knowledge_service.get_source_preview(source_id, limit=4)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Knowledge Detail",
            title="资料不存在",
            summary="当前无法加载知识资料详情。",
            actions=[("返回 Knowledge", "/app/knowledge", "ghost")],
        )
        sidebar_snapshot = {"session_id": session_id} if session_id else None
        return render_web_app_shell(
            title=f"Knowledge {source_id} Missing",
            sidebar_html=_render_sidebar(active_section="knowledge", session_snapshot=sidebar_snapshot),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if assistant_result is None and local_llm_service is not None and not local_llm_service.enabled:
        assistant_result = _disabled_assistant_result(
            workspace_key="knowledge_detail",
            tasks=KNOWLEDGE_ASSISTANT_TASKS,
            selected_task=selected_assistant_task,
        )
    response = _render_knowledge_detail_page(
        source_id=source_id,
        source=source.model_dump(mode="json"),
        preview_chunks=[chunk.model_dump(mode="json") for chunk in preview_chunks],
        session_id=session_id,
        notice=notice,
        detail=detail,
        working_note_value=working_note_value,
        working_note_completion_notice=working_note_completion_notice,
        assistant_result=assistant_result,
        assistant_scope=assistant_scope,
        selected_assistant_task=selected_assistant_task,
    )
    response.status_code = status_code
    return response


def _render_app_recap_from_service(
    *,
    service: SessionService,
    session_id: str,
    local_llm_service: LocalLLMService | None = None,
    assistant_result: LocalLLMAssistantResult | None = None,
    selected_assistant_task: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    try:
        session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Recap / Review",
            title="Recap 不可用",
            summary="当前无法加载 session recap。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Recap Missing",
            sidebar_html=_render_sidebar(active_section="recap"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
    ).model_dump(mode="json")
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    if assistant_result is None and local_llm_service is not None and not local_llm_service.enabled:
        assistant_result = _disabled_assistant_result(
            workspace_key="session_recap",
            tasks=RECAP_ASSISTANT_TASKS,
            selected_task=selected_assistant_task,
        )
    response = _render_recap_page(
        session_id=session_id,
        snapshot=snapshot,
        context_pack=context_pack,
        compressed_context=compressed_context,
        assistant_result=assistant_result,
        selected_assistant_task=selected_assistant_task,
    )
    response.status_code = status_code
    return response


def _render_app_experimental_ai_demo_from_service(
    *,
    service: SessionService,
    session_id: str,
    local_llm_service: LocalLLMService | None = None,
    selected_investigator_id: str | None = None,
    kp_result: LocalLLMAssistantResult | None = None,
    investigator_result: LocalLLMAssistantResult | None = None,
    current_turn_index: int = 0,
    kp_turn_bridge: dict[str, Any] | None = None,
    investigator_turn_bridge: dict[str, Any] | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    keeper_draft_applied: bool = False,
    visible_draft_applied: bool = False,
    orchestration_preview_html: str = "",
    one_shot_max_turns: int = EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    one_shot_run_result: ExperimentalOneShotRunResult | None = None,
    session_loop_checkpoint: ExperimentalAutonomousSessionLoopCheckpoint | None = None,
    one_shot_run_html: str = "",
    demo_boot: bool = False,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    try:
        session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Experimental AI Demo",
            title="Experimental AI Demo 不可用",
            summary="当前无法加载实验 harness 所需的 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Experimental AI Demo Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    candidates = _demo_investigator_candidates(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    resolved_investigator_id = selected_investigator_id
    if not resolved_investigator_id and candidates:
        resolved_investigator_id = str(candidates[0].get("actor_id") or "")
    selected_investigator_view: dict[str, Any] | None = None
    if resolved_investigator_id:
        try:
            selected_investigator_view = service.get_session_view(
                session_id,
                viewer_id=resolved_investigator_id,
                viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump(mode="json")
        except LookupError:
            detail = detail or f"当前无法定位 investigator 视角 {resolved_investigator_id}。"
            status_code = status.HTTP_404_NOT_FOUND
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
    ).model_dump(mode="json")
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    if kp_result is None and local_llm_service is not None and not local_llm_service.enabled:
        kp_result = _disabled_assistant_result(
            workspace_key="experimental_ai_kp_demo",
            tasks=EXPERIMENTAL_AI_KP_DEMO_TASKS,
            selected_task="demo_loop",
        )
    if investigator_result is None and local_llm_service is not None and not local_llm_service.enabled:
        investigator_result = _disabled_assistant_result(
            workspace_key="experimental_ai_investigator_demo",
            tasks=EXPERIMENTAL_AI_INVESTIGATOR_DEMO_TASKS,
            selected_task="demo_loop",
        )
    response = _render_experimental_ai_demo_page(
        session_id=session_id,
        snapshot=snapshot,
        compressed_context=compressed_context,
        investigator_candidates=candidates,
        selected_investigator_id=resolved_investigator_id,
        selected_investigator_view=selected_investigator_view,
        kp_result=kp_result,
        investigator_result=investigator_result,
        current_turn_index=current_turn_index,
        kp_turn_bridge=kp_turn_bridge,
        investigator_turn_bridge=investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        keeper_turn_note_value=keeper_turn_note_value,
        visible_turn_note_value=visible_turn_note_value,
        keeper_draft_applied=keeper_draft_applied,
        visible_draft_applied=visible_draft_applied,
        orchestration_preview_html=orchestration_preview_html,
        one_shot_max_turns=one_shot_max_turns,
        last_run_recall=last_run_recall,
        one_shot_run_result=one_shot_run_result,
        session_loop_checkpoint=session_loop_checkpoint,
        one_shot_run_html=one_shot_run_html,
        demo_boot=demo_boot,
        notice=notice,
        detail=detail,
    )
    response.status_code = status_code
    return response


def _execute_experimental_ai_demo_one_shot_batch_from_service(
    *,
    service: SessionService,
    local_llm_service: LocalLLMService,
    session_id: str,
    selected_investigator_id: str = "",
    max_turns: int = EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    initial_turn_index: int = 0,
    initial_kp_payload: dict[str, str] | None = None,
    initial_investigator_payload: dict[str, str] | None = None,
    initial_successful_turn_streak: int = 0,
    initial_stagnation_streak: int = 0,
    initial_missing_continuity_streak: int = 0,
    initial_previous_signature: str = "",
    previous_batch_count: int = 0,
    apply_live_beta_start_state_seed: bool = False,
) -> ExperimentalOneShotBatchExecution:
    session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    snapshot = session.model_dump(mode="json")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    candidates = _demo_investigator_candidates(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    candidate_ids = {
        str(item.get("actor_id") or "")
        for item in candidates
        if str(item.get("actor_id") or "")
    }
    resolved_investigator_id = selected_investigator_id
    if not resolved_investigator_id and candidates:
        resolved_investigator_id = str(candidates[0].get("actor_id") or "")
    if not resolved_investigator_id or resolved_investigator_id not in candidate_ids:
        raise ValueError(
            "当前无法建立可用的 investigator visible summary；请先选择一个有效调查员视角。"
        )
    investigator_view = service.get_session_view(
        session_id,
        viewer_id=resolved_investigator_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    if apply_live_beta_start_state_seed:
        snapshot, keeper_view, investigator_view, _ = (
            _apply_experimental_midnight_archive_live_beta_start_state_seed(
                snapshot=snapshot,
                keeper_view=keeper_view,
                investigator_view=investigator_view,
                selected_investigator_id=resolved_investigator_id,
            )
        )
    run_result = _run_experimental_one_shot_demo(
        service=service,
        local_llm_service=local_llm_service,
        session=session,
        keeper_view=keeper_view,
        snapshot=snapshot,
        investigator_view=investigator_view,
        investigator_id=resolved_investigator_id,
        max_turns=max_turns,
        evaluation_state=evaluation_state,
        initial_narrative_work_note_value=narrative_work_note_value,
        initial_keeper_turn_note_value=keeper_turn_note_value,
        initial_visible_turn_note_value=visible_turn_note_value,
        initial_turn_index=initial_turn_index,
        initial_kp_payload=initial_kp_payload,
        initial_investigator_payload=initial_investigator_payload,
        initial_successful_turn_streak=initial_successful_turn_streak,
        initial_stagnation_streak=initial_stagnation_streak,
        initial_missing_continuity_streak=initial_missing_continuity_streak,
        initial_previous_signature=initial_previous_signature,
    )
    run_result = _finalize_experimental_one_shot_run_result_internal_tooling(
        snapshot=snapshot,
        run_result=run_result,
    )
    checkpoint = _build_experimental_autonomous_session_loop_checkpoint_from_run_result(
        run_result=run_result,
        selected_investigator_id=resolved_investigator_id,
        max_turns=max_turns,
        previous_batch_count=previous_batch_count,
    )
    return ExperimentalOneShotBatchExecution(
        resolved_investigator_id=resolved_investigator_id,
        run_result=run_result,
        checkpoint=checkpoint,
    )


def _render_experimental_ai_demo_one_shot_run_from_service(
    *,
    service: SessionService,
    local_llm_service: LocalLLMService,
    session_id: str,
    session_loop_store: dict[str, ExperimentalAutonomousSessionLoopCheckpoint] | None = None,
    selected_investigator_id: str = "",
    max_turns: int = EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    initial_turn_index: int = 0,
    initial_kp_payload: dict[str, str] | None = None,
    initial_investigator_payload: dict[str, str] | None = None,
    initial_successful_turn_streak: int = 0,
    initial_stagnation_streak: int = 0,
    initial_missing_continuity_streak: int = 0,
    initial_previous_signature: str = "",
    previous_batch_count: int = 0,
    demo_boot: bool = False,
    notice_prefix: str | None = None,
) -> HTMLResponse:
    try:
        batch_execution = _execute_experimental_ai_demo_one_shot_batch_from_service(
            service=service,
            local_llm_service=local_llm_service,
            session_id=session_id,
            selected_investigator_id=selected_investigator_id,
            max_turns=max_turns,
            evaluation_state=evaluation_state,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            initial_turn_index=initial_turn_index,
            initial_kp_payload=initial_kp_payload,
            initial_investigator_payload=initial_investigator_payload,
            initial_successful_turn_streak=initial_successful_turn_streak,
            initial_stagnation_streak=initial_stagnation_streak,
            initial_missing_continuity_streak=initial_missing_continuity_streak,
            initial_previous_signature=initial_previous_signature,
            previous_batch_count=previous_batch_count,
        )
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Experimental AI Demo",
            title="Experimental AI Demo 不可用",
            summary="当前无法加载实验 harness 所需的 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Experimental AI Demo Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except ValueError as exc:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=selected_investigator_id,
            last_run_recall=last_run_recall,
            one_shot_max_turns=max_turns,
            demo_boot=demo_boot,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            detail=str(exc),
            status_code=status.HTTP_404_NOT_FOUND,
        )
    run_result = batch_execution.run_result
    session_loop_checkpoint = batch_execution.checkpoint
    resolved_investigator_id = batch_execution.resolved_investigator_id
    if session_loop_store is not None:
        _write_experimental_autonomous_session_loop_checkpoint(
            store=session_loop_store,
            session_id=session_id,
            checkpoint=session_loop_checkpoint,
        )
    ending_status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        run_result.ending_status,
        run_result.ending_status,
    )
    notice_parts = [
        _normalize_form_text(notice_prefix) or "",
        (
            f"bounded supervised draft run 已结束：{ending_status_label}。"
            "当前只保留 run-local transcript / ending summary，不会写入 authoritative state。"
        ),
    ]
    notice = " ".join(part for part in notice_parts if part)
    return _render_app_experimental_ai_demo_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        selected_investigator_id=resolved_investigator_id,
        last_run_recall=last_run_recall,
        kp_result=run_result.kp_result,
        investigator_result=run_result.investigator_result,
        current_turn_index=run_result.current_turn_index,
        kp_turn_bridge=run_result.kp_turn_bridge,
        investigator_turn_bridge=run_result.investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=run_result.narrative_work_note_value,
        keeper_turn_note_value=run_result.keeper_turn_note_value,
        visible_turn_note_value=run_result.visible_turn_note_value,
        keeper_draft_applied=run_result.keeper_draft_applied,
        visible_draft_applied=run_result.visible_draft_applied,
        orchestration_preview_html=_render_experimental_ai_demo_preview_chain(
            session_id=session_id,
            current_turn_index=run_result.current_turn_index,
            kp_result=run_result.kp_result,
            investigator_result=run_result.investigator_result,
            keeper_draft_result=run_result.keeper_draft_result,
            visible_draft_result=run_result.visible_draft_result,
        ),
        one_shot_max_turns=max_turns,
        one_shot_run_result=run_result,
        session_loop_checkpoint=session_loop_checkpoint,
        one_shot_run_html=_render_experimental_one_shot_run_panel(
            run_result=run_result,
            last_run_recall=last_run_recall,
            session_loop_checkpoint=session_loop_checkpoint,
        ),
        demo_boot=demo_boot,
        notice=notice,
    )


def _execute_experimental_ai_demo_live_playthrough(
    *,
    service: SessionService,
    local_llm_service: LocalLLMService,
    session_id: str,
    session_loop_store: dict[str, ExperimentalAutonomousSessionLoopCheckpoint] | None = None,
    selected_investigator_id: str = "",
    batch_max_turns: int = EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS,
    max_batches: int = EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
) -> ExperimentalLivePlaythroughExecution:
    checkpoint = (
        _read_experimental_autonomous_session_loop_checkpoint(
            store=session_loop_store,
            session_id=session_id,
        )
        if session_loop_store is not None
        else None
    )
    continuing_from_checkpoint = _experimental_autonomous_session_loop_can_continue(
        checkpoint
    )
    initial_turn_index = checkpoint.current_turn_index if continuing_from_checkpoint and checkpoint is not None else 0
    initial_kp_payload = checkpoint.previous_kp_payload if continuing_from_checkpoint and checkpoint is not None else None
    initial_investigator_payload = (
        checkpoint.previous_investigator_payload
        if continuing_from_checkpoint and checkpoint is not None
        else None
    )
    initial_successful_turn_streak = (
        checkpoint.successful_turn_streak
        if continuing_from_checkpoint and checkpoint is not None
        else 0
    )
    initial_stagnation_streak = (
        checkpoint.stagnation_streak if continuing_from_checkpoint and checkpoint is not None else 0
    )
    initial_missing_continuity_streak = (
        checkpoint.missing_continuity_streak
        if continuing_from_checkpoint and checkpoint is not None
        else 0
    )
    initial_previous_signature = (
        checkpoint.previous_signature if continuing_from_checkpoint and checkpoint is not None else ""
    )
    previous_batch_count = (
        checkpoint.continuation_count if continuing_from_checkpoint and checkpoint is not None else 0
    )
    resolved_investigator_seed = (
        checkpoint.selected_investigator_id
        if continuing_from_checkpoint and checkpoint is not None
        else selected_investigator_id
    )
    if last_run_recall is None and continuing_from_checkpoint and checkpoint is not None:
        last_run_recall = _build_experimental_autonomous_session_loop_recall(checkpoint)
    carried_narrative_note = (
        checkpoint.narrative_work_note_value
        if continuing_from_checkpoint and checkpoint is not None
        else narrative_work_note_value
    )
    carried_keeper_note = (
        checkpoint.keeper_turn_note_value
        if continuing_from_checkpoint and checkpoint is not None
        else keeper_turn_note_value
    )
    carried_visible_note = (
        checkpoint.visible_turn_note_value
        if continuing_from_checkpoint and checkpoint is not None
        else visible_turn_note_value
    )
    batch_count = 0
    final_execution: ExperimentalOneShotBatchExecution | None = None
    exhausted_batch_cap = False
    while batch_count < max_batches:
        final_execution = _execute_experimental_ai_demo_one_shot_batch_from_service(
            service=service,
            local_llm_service=local_llm_service,
            session_id=session_id,
            selected_investigator_id=resolved_investigator_seed,
            max_turns=batch_max_turns,
            evaluation_state=evaluation_state,
            narrative_work_note_value=carried_narrative_note,
            keeper_turn_note_value=carried_keeper_note,
            visible_turn_note_value=carried_visible_note,
            initial_turn_index=initial_turn_index,
            initial_kp_payload=initial_kp_payload,
            initial_investigator_payload=initial_investigator_payload,
            initial_successful_turn_streak=initial_successful_turn_streak,
            initial_stagnation_streak=initial_stagnation_streak,
            initial_missing_continuity_streak=initial_missing_continuity_streak,
            initial_previous_signature=initial_previous_signature,
            previous_batch_count=previous_batch_count,
            apply_live_beta_start_state_seed=(
                not continuing_from_checkpoint and batch_count == 0
            ),
        )
        batch_count += 1
        if final_execution.run_result.ending_status != "max_turns":
            break
        if not _experimental_autonomous_session_loop_can_continue(
            final_execution.checkpoint
        ):
            break
        initial_turn_index = final_execution.checkpoint.current_turn_index
        initial_kp_payload = final_execution.checkpoint.previous_kp_payload
        initial_investigator_payload = (
            final_execution.checkpoint.previous_investigator_payload
        )
        initial_successful_turn_streak = (
            final_execution.checkpoint.successful_turn_streak
        )
        initial_stagnation_streak = final_execution.checkpoint.stagnation_streak
        initial_missing_continuity_streak = (
            final_execution.checkpoint.missing_continuity_streak
        )
        initial_previous_signature = final_execution.checkpoint.previous_signature
        previous_batch_count = final_execution.checkpoint.continuation_count
        carried_narrative_note = final_execution.checkpoint.narrative_work_note_value
        carried_keeper_note = final_execution.checkpoint.keeper_turn_note_value
        carried_visible_note = final_execution.checkpoint.visible_turn_note_value
        resolved_investigator_seed = final_execution.resolved_investigator_id
        if batch_count >= max_batches:
            exhausted_batch_cap = True
            break
    if final_execution is None:
        raise ValueError(
                "当前无法开始 supervised review playthrough preview；请先确认 demo investigator 视角可用。"
        )
    live_execution = ExperimentalLivePlaythroughExecution(
        resolved_investigator_id=final_execution.resolved_investigator_id,
        batch_count=batch_count,
        final_run_result=final_execution.run_result,
        final_checkpoint=final_execution.checkpoint,
        exhausted_batch_cap=(
            exhausted_batch_cap
            or (
                batch_count >= max_batches
                and final_execution.run_result.ending_status == "max_turns"
            )
        ),
        continuing_from_checkpoint=continuing_from_checkpoint,
    )
    if session_loop_store is not None:
        _write_experimental_autonomous_session_loop_checkpoint(
            store=session_loop_store,
            session_id=session_id,
            checkpoint=live_execution.final_checkpoint,
        )
    return live_execution


def _render_experimental_ai_demo_live_playthrough_from_service(
    *,
    service: SessionService,
    local_llm_service: LocalLLMService,
    session_id: str,
    session_loop_store: dict[str, ExperimentalAutonomousSessionLoopCheckpoint] | None = None,
    selected_investigator_id: str = "",
    batch_max_turns: int = EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS,
    max_batches: int = EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES,
    last_run_recall: ExperimentalAutopilotLastRunRecall | None = None,
    evaluation_state: Mapping[str, str] | None = None,
    narrative_work_note_value: str = "",
    keeper_turn_note_value: str = "",
    visible_turn_note_value: str = "",
    demo_boot: bool = False,
    notice_prefix: str | None = None,
) -> HTMLResponse:
    try:
        live_execution = _execute_experimental_ai_demo_live_playthrough(
            service=service,
            local_llm_service=local_llm_service,
            session_id=session_id,
            session_loop_store=session_loop_store,
            selected_investigator_id=selected_investigator_id,
            batch_max_turns=batch_max_turns,
            max_batches=max_batches,
            last_run_recall=last_run_recall,
            evaluation_state=evaluation_state,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
        )
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Experimental AI Demo",
            title="Experimental AI Demo 不可用",
            summary="当前无法加载实验 harness 所需的 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Experimental AI Demo Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except ValueError as exc:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=selected_investigator_id,
            last_run_recall=last_run_recall,
            one_shot_max_turns=batch_max_turns,
            demo_boot=demo_boot,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=keeper_turn_note_value,
            visible_turn_note_value=visible_turn_note_value,
            detail=str(exc),
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if session_loop_store is not None:
        _write_experimental_autonomous_session_loop_checkpoint(
            store=session_loop_store,
            session_id=session_id,
            checkpoint=live_execution.final_checkpoint,
        )
    ending_status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
        live_execution.final_run_result.ending_status,
        live_execution.final_run_result.ending_status,
    )
    if live_execution.exhausted_batch_cap:
        live_notice = (
            f"supervised review playthrough preview 已连续运行 {live_execution.batch_count} 段 bounded batch，"
            f"当前先停在 beta batch cap；可从第 {live_execution.final_checkpoint.current_turn_index + 1} 轮继续手动推进。"
        )
    else:
        live_notice = (
            f"supervised review playthrough preview 已连续运行 {live_execution.batch_count} 段 bounded batch，"
            f"并收束为{ending_status_label}。"
        )
    if live_execution.continuing_from_checkpoint:
        live_notice = "已从当前 session loop checkpoint 接续，" + live_notice
    else:
        live_notice = "已从 fresh demo 起点启动，" + live_notice
    notice_parts = [
        _normalize_form_text(notice_prefix) or "",
        live_notice,
        (
            "当前仍只保留 run-local transcript / observer snapshot / session-loop recap；"
            "不是 background runtime，也不会写入 authoritative state。"
        ),
    ]
    notice = " ".join(part for part in notice_parts if part)
    return _render_app_experimental_ai_demo_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        selected_investigator_id=live_execution.resolved_investigator_id,
        last_run_recall=last_run_recall,
        kp_result=live_execution.final_run_result.kp_result,
        investigator_result=live_execution.final_run_result.investigator_result,
        current_turn_index=live_execution.final_run_result.current_turn_index,
        kp_turn_bridge=live_execution.final_run_result.kp_turn_bridge,
        investigator_turn_bridge=live_execution.final_run_result.investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=live_execution.final_run_result.narrative_work_note_value,
        keeper_turn_note_value=live_execution.final_run_result.keeper_turn_note_value,
        visible_turn_note_value=live_execution.final_run_result.visible_turn_note_value,
        keeper_draft_applied=live_execution.final_run_result.keeper_draft_applied,
        visible_draft_applied=live_execution.final_run_result.visible_draft_applied,
        orchestration_preview_html=_render_experimental_ai_demo_preview_chain(
            session_id=session_id,
            current_turn_index=live_execution.final_run_result.current_turn_index,
            kp_result=live_execution.final_run_result.kp_result,
            investigator_result=live_execution.final_run_result.investigator_result,
            keeper_draft_result=live_execution.final_run_result.keeper_draft_result,
            visible_draft_result=live_execution.final_run_result.visible_draft_result,
        ),
        one_shot_max_turns=batch_max_turns,
        one_shot_run_result=live_execution.final_run_result,
        session_loop_checkpoint=live_execution.final_checkpoint,
        one_shot_run_html=_render_experimental_one_shot_run_panel(
            run_result=live_execution.final_run_result,
            last_run_recall=last_run_recall,
            session_loop_checkpoint=live_execution.final_checkpoint,
        ),
        demo_boot=demo_boot,
        notice=notice,
    )


def _render_app_investigator_from_service(
    *,
    service: SessionService,
    session_id: str,
    viewer_id: str,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    try:
        view = service.get_session_view(
            session_id,
            viewer_id=viewer_id,
            viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump(mode="json")
        session, _, _, _ = service.get_keeper_workspace(session_id)
        view["player_turn_status"] = _player_turn_status_payload(
            session,
            viewer_id=viewer_id,
        )
        if (view.get("scenario") or {}).get("scenario_id") == FOG_HARBOR_SCENARIO_ID:
            round_batch = inspect_fog_harbor_demo_round(session)
            view["demo_round_status"] = {
                "round_number": round_batch.round_number,
                "submitted_count": len(round_batch.submitted_actor_ids),
                "participant_count": len(round_batch.submitted_actor_ids)
                + len(round_batch.waiting_actor_ids),
                "own_submitted": viewer_id in round_batch.submitted_actor_ids,
                "keeper_review_in_progress": round_batch.pending_draft,
                "round_token": build_fog_harbor_demo_round_token(session),
            }
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Investigator Workspace",
            title="调查员工作区不可用",
            summary="当前无法加载 investigator workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Investigator Missing",
            sidebar_html=_render_sidebar(active_section="investigator"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    response = _render_investigator_workspace_page(
        session_id=session_id,
        viewer_id=viewer_id,
        view=view,
        notice=notice,
        detail=detail,
        action_result=action_result,
    )
    response.status_code = status_code
    return response


@router.get("/", include_in_schema=False)
def web_app_root() -> RedirectResponse:
    return RedirectResponse(url="/app/sessions", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/first-playable", response_class=HTMLResponse)
def web_app_first_playable(
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    sessions = service.list_sessions()
    latest_session = sessions[0].model_dump(mode="json") if sessions else None
    return _render_first_playable_walkthrough_page(
        latest_session=latest_session,
    )


@router.get("/manual-qa", response_class=HTMLResponse)
def web_app_manual_qa() -> HTMLResponse:
    return _render_manual_qa_checklist_page()


@router.get("/scenario-scaffold", response_class=HTMLResponse)
def web_app_scenario_scaffold() -> HTMLResponse:
    return _render_scenario_scaffold_page()


@router.get("/bounded-sequence-review", response_class=HTMLResponse)
def web_app_bounded_sequence_review() -> HTMLResponse:
    return _render_bounded_sequence_keeper_review_page()


@router.get("/investigators/new", response_class=HTMLResponse)
def web_app_new_investigator(
    preset: str | None = None,
) -> HTMLResponse:
    return _render_manual_investigator_creation_page(
        form_values=_default_manual_investigator_form_values(
            preset_id=_normalize_form_text(preset) or "field_investigator"
        )
    )


@router.post("/investigators/new", response_class=HTMLResponse)
async def web_app_create_manual_investigator(
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    raw_form = await _read_form_payload(request)
    values = _normalize_manual_investigator_form_values(raw_form)
    intent = _normalize_form_text(raw_form.get("intent")) or "preview"
    try:
        draft = _build_manual_investigator_draft_from_form(values)
        preview = build_manual_investigator_preview(draft)
        if intent == "preview":
            return _render_manual_investigator_creation_page(
                form_values=values,
                preview=preview,
            )
        if intent != "save":
            raise ValueError(
                _manual_investigator_error(
                    code="manual_character_intent_invalid",
                    message="未知的人物创建操作；没有保存人物卡。",
                    field_name="intent",
                )
            )
        result = knowledge_service.create_manual_investigator(draft)
        return RedirectResponse(
            url=f"/app/knowledge/{quote(result.source.source_id)}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, ConflictError, ValueError) as exc:
        return _render_manual_investigator_creation_page(
            form_values=values,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/setup", response_class=HTMLResponse)
def web_app_setup(
    playtest_group: str | None = None,
    investigator_1_source_id: str | None = None,
    demo_boot: str | None = None,
    live_beta: str | None = None,
    scenario_template: str | None = None,
    last_run_status: str | None = None,
    last_run_reason: str | None = None,
    last_run_provider: str | None = None,
    last_run_model: str | None = None,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    demo_boot_enabled = _is_demo_boot_enabled(demo_boot)
    live_beta_enabled = demo_boot_enabled and _is_live_playthrough_beta_enabled(live_beta)
    normalized_group = _normalize_form_text(playtest_group)
    last_run_recall = _read_experimental_autopilot_last_run_recall(
        {
            "last_run_status": last_run_status,
            "last_run_reason": last_run_reason,
            "last_run_provider": last_run_provider,
            "last_run_model": last_run_model,
        }
    )
    form_values = (
        _build_demo_boot_setup_form_values(
            playtest_group=normalized_group,
            scenario_template=scenario_template,
        )
        if demo_boot_enabled
        else _default_playtest_setup_form_values()
    )
    selected_template = _normalize_demo_boot_scenario_template_override(
        scenario_template
    )
    if selected_template:
        form_values["scenario_template"] = selected_template
    if normalized_group:
        form_values["playtest_group"] = normalized_group
    selected_character_source = _normalize_form_text(investigator_1_source_id)
    if selected_character_source:
        form_values["investigator_source_ids"][0] = selected_character_source
    return _render_setup_page(
        form_values=form_values,
        imported_character_options=_list_playtest_imported_character_options(
            knowledge_service
        ),
        demo_boot=demo_boot_enabled,
        live_beta=live_beta_enabled,
        last_run_recall=last_run_recall,
    )


@router.post("/setup", response_class=HTMLResponse)
async def web_app_create_session(
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    raw_form = await _read_form_payload(request)
    session_loop_store = _read_experimental_autonomous_session_loop_store(request)
    demo_boot_enabled = _is_demo_boot_enabled(raw_form.get("demo_boot"))
    live_beta_enabled = demo_boot_enabled and _is_live_playthrough_beta_enabled(
        raw_form.get("live_beta")
    )
    launch_target = _normalize_form_text(raw_form.get("launch_target")) or ""
    autorun_live_playthrough = _is_live_playthrough_beta_enabled(
        raw_form.get("autorun_live_playthrough")
    )
    autorun_one_shot = _is_demo_boot_enabled(raw_form.get("autorun_one_shot"))
    last_run_recall = _read_experimental_autopilot_last_run_recall(raw_form)
    form = _normalize_playtest_setup_form_values(raw_form)
    imported_character_options = _list_playtest_imported_character_options(
        knowledge_service
    )
    try:
        start_request = _build_playtest_setup_request(form)
        response = service.start_session(start_request)
        if demo_boot_enabled and launch_target == "experimental_ai_demo":
            if autorun_live_playthrough:
                return _render_experimental_ai_demo_live_playthrough_from_service(
                    service=service,
                    local_llm_service=local_llm_service,
                    session_id=response.session_id,
                    session_loop_store=session_loop_store,
                    batch_max_turns=EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS,
                    max_batches=_resolve_experimental_live_playthrough_max_batches(
                        EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
                    ),
                    last_run_recall=last_run_recall,
                    demo_boot=True,
                    notice_prefix=(
                        "launcher / demo boot 已创建 sample session，并直接进入 supervised review playthrough preview。"
                    ),
                )
            if autorun_one_shot:
                return _render_experimental_ai_demo_one_shot_run_from_service(
                    service=service,
                    local_llm_service=local_llm_service,
                    session_id=response.session_id,
                    session_loop_store=session_loop_store,
                    max_turns=EXPERIMENTAL_ONE_SHOT_DEFAULT_MAX_TURNS,
                    last_run_recall=last_run_recall,
                    demo_boot=True,
                    notice_prefix=(
                        "launcher / demo boot 已创建 sample session，并直接复用现有 bounded supervised observer 主链。"
                    ),
                )
            return RedirectResponse(
                url=_experimental_ai_demo_session_boot_href_with_recall(
                    response.session_id,
                    recall=last_run_recall,
                ),
                status_code=status.HTTP_303_SEE_OTHER,
            )
        return RedirectResponse(
            url=f"/app/sessions/{response.session_id}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, ConflictError, LookupError, ValueError) as exc:
        return _render_setup_page(
            form_values=form,
            imported_character_options=imported_character_options,
            demo_boot=demo_boot_enabled,
            live_beta=live_beta_enabled,
            last_run_recall=last_run_recall,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/sessions", response_class=HTMLResponse)
def web_app_sessions(
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    return _render_sessions_page(
        sessions=[session.model_dump(mode="json") for session in service.list_sessions()]
    )


@router.get(
    "/experimental-ai-demo/react-shell-assets/{asset_name}",
    include_in_schema=False,
)
def web_app_experimental_ai_demo_react_shell_asset(
    asset_name: str,
) -> Response:
    asset_path = _experimental_ai_demo_react_shell_asset_path(asset_name)
    if asset_path is None or not asset_path.exists():
        return JSONResponse(
            {"detail": "当前未找到 React renderer shell asset。"},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    media_type = "text/plain"
    if asset_name.endswith(".css"):
        media_type = "text/css"
    elif asset_name.endswith(".js"):
        media_type = "application/javascript"
    return FileResponse(
        asset_path,
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/experimental-ai-demo/react-shell", response_class=HTMLResponse)
def web_app_experimental_ai_demo_react_shell(
    demo_boot: str | None = None,
    fresh: str | None = None,
    live_beta: str | None = None,
    scenario_template: str | None = None,
) -> HTMLResponse:
    return _render_experimental_ai_demo_react_shell_page(
        demo_boot=_is_demo_boot_enabled(demo_boot),
        fresh=_is_demo_boot_enabled(fresh),
        live_beta=_is_live_playthrough_beta_enabled(live_beta),
        scenario_template=_normalize_demo_boot_scenario_template_override(
            scenario_template
        ),
    )


@router.post("/experimental-ai-demo/react-shell/bootstrap", response_class=JSONResponse)
async def web_app_experimental_ai_demo_react_shell_bootstrap(
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> JSONResponse:
    raw_form = await _read_form_payload(request)
    demo_boot_enabled = _is_demo_boot_enabled(raw_form.get("demo_boot"))
    fresh_requested = _is_demo_boot_enabled(raw_form.get("fresh"))
    live_beta_enabled = _is_live_playthrough_beta_enabled(raw_form.get("live_beta"))
    targeted_scenario_template = _normalize_demo_boot_scenario_template_override(
        raw_form.get("scenario_template")
    )
    if not demo_boot_enabled:
        return JSONResponse(
            {
                "detail": (
                    "当前 React renderer shell bootstrap 只服务 keeper/internal 的 "
                    "demo boot 路径。"
                )
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    session_loop_store = _read_experimental_autonomous_session_loop_store(request)
    existing_sessions = [
        session.model_dump(mode="json") for session in service.list_sessions()
    ]
    session_id = (
        None
        if fresh_requested
        else _resolve_recent_demo_boot_session_id(existing_sessions)
    )
    bootstrap_notice = ""
    if session_id is None:
        start_request = _build_playtest_setup_request(
            _build_demo_boot_setup_form_values(
                scenario_template=targeted_scenario_template
            )
        )
        start_response = service.start_session(start_request)
        session_id = start_response.session_id
        bootstrap_notice = "React renderer shell 已创建 fresh demo session。"
    else:
        bootstrap_notice = "React renderer shell 已复用最近一个 demo session。"
    try:
        runtime_state = _build_experimental_ai_demo_react_shell_llm_state(
            local_llm_service
        )
        if live_beta_enabled:
            if not bool(runtime_state.get("live_playthrough_allowed")):
                checkpoint = _read_experimental_autonomous_session_loop_checkpoint(
                    store=session_loop_store,
                    session_id=session_id,
                )
                state = _build_experimental_ai_demo_react_shell_state(
                    service=service,
                    local_llm_service=local_llm_service,
                    session_id=session_id,
                    session_loop_checkpoint=checkpoint,
                    demo_boot=True,
                    notice=(
                        bootstrap_notice
                        + " 已完成 real-Ollama readiness 检查；当前 supervised preview 未启动，保持 fail closed。"
                    ),
                    detail={
                        "detail": _experimental_ai_demo_react_shell_live_beta_gate_detail(
                            runtime_state
                        )
                    },
                    runtime_state=runtime_state,
                )
                return JSONResponse(state)
            live_execution = _execute_experimental_ai_demo_live_playthrough(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                session_loop_store=session_loop_store,
                batch_max_turns=EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS,
                max_batches=_resolve_experimental_live_playthrough_max_batches(
                    EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
                ),
            )
            ending_status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
                live_execution.final_run_result.ending_status,
                live_execution.final_run_result.ending_status,
            )
            if live_execution.exhausted_batch_cap:
                live_notice = (
                    f"supervised review playthrough preview 已连续运行 {live_execution.batch_count} 段 bounded batch，"
                    f"当前先停在 beta batch cap；可从第 {live_execution.final_checkpoint.current_turn_index + 1} 轮继续手动推进。"
                )
            else:
                live_notice = (
                    f"supervised review playthrough preview 已连续运行 {live_execution.batch_count} 段 bounded batch，"
                    f"并收束为{ending_status_label}。"
                )
            if live_execution.continuing_from_checkpoint:
                live_notice = "已从当前 session loop checkpoint 接续，" + live_notice
            else:
                live_notice = "已从 fresh demo 起点启动，" + live_notice
            state = _build_experimental_ai_demo_react_shell_state(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                selected_investigator_id=live_execution.resolved_investigator_id,
                one_shot_max_turns=EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS,
                last_run_recall=_build_experimental_autopilot_last_run_recall_from_run_result(
                    live_execution.final_run_result
                ),
                one_shot_run_result=live_execution.final_run_result,
                session_loop_checkpoint=live_execution.final_checkpoint,
                demo_boot=True,
                notice=bootstrap_notice + " " + live_notice,
                runtime_state=runtime_state,
            )
            return JSONResponse(state)
        checkpoint = _read_experimental_autonomous_session_loop_checkpoint(
            store=session_loop_store,
            session_id=session_id,
        )
        state = _build_experimental_ai_demo_react_shell_state(
            service=service,
            local_llm_service=local_llm_service,
            session_id=session_id,
            session_loop_checkpoint=checkpoint,
            demo_boot=True,
            notice=bootstrap_notice,
            runtime_state=runtime_state,
        )
        return JSONResponse(state)
    except LookupError as exc:
        return JSONResponse(
            {"detail": extract_error_detail(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except ValueError as exc:
        return JSONResponse(
            {"detail": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )


@router.get("/experimental-ai-demo", include_in_schema=False)
def web_app_experimental_ai_demo_launcher_entry(
    demo_boot: str | None = None,
    fresh: str | None = None,
    live_beta: str | None = None,
    scenario_template: str | None = None,
    last_run_status: str | None = None,
    last_run_reason: str | None = None,
    last_run_provider: str | None = None,
    last_run_model: str | None = None,
    service: SessionService = Depends(get_session_service),
) -> RedirectResponse:
    demo_boot_enabled = _is_demo_boot_enabled(demo_boot)
    fresh_requested = _is_demo_boot_enabled(fresh)
    live_beta_enabled = demo_boot_enabled and _is_live_playthrough_beta_enabled(live_beta)
    normalized_scenario_template = _normalize_demo_boot_scenario_template_override(
        scenario_template
    )
    last_run_recall = _read_experimental_autopilot_last_run_recall(
        {
            "last_run_status": last_run_status,
            "last_run_reason": last_run_reason,
            "last_run_provider": last_run_provider,
            "last_run_model": last_run_model,
        }
    )
    sessions = [session.model_dump(mode="json") for session in service.list_sessions()]
    if demo_boot_enabled:
        if live_beta_enabled:
            return RedirectResponse(
                url=_experimental_ai_demo_setup_boot_href_with_recall(
                    fresh=True,
                    live_beta=True,
                    scenario_template=normalized_scenario_template,
                    recall=last_run_recall,
                ),
                status_code=status.HTTP_303_SEE_OTHER,
            )
        if not fresh_requested:
            recent_demo_session_id = _resolve_recent_demo_boot_session_id(sessions)
            if recent_demo_session_id:
                return RedirectResponse(
                    url=_experimental_ai_demo_session_boot_href_with_recall(
                        recent_demo_session_id,
                        recall=last_run_recall,
                    ),
                    status_code=status.HTTP_303_SEE_OTHER,
                )
        return RedirectResponse(
            url=_experimental_ai_demo_setup_boot_href_with_recall(
                fresh=fresh_requested,
                live_beta=live_beta_enabled,
                scenario_template=normalized_scenario_template,
                recall=last_run_recall,
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if not sessions:
        return RedirectResponse(url="/app/sessions", status_code=status.HTTP_303_SEE_OTHER)
    latest_session_id = _normalize_form_text(sessions[0].get("session_id")) or ""
    return RedirectResponse(
        url=f"/app/sessions/{latest_session_id}/experimental-ai-demo",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/groups/{group_name}", response_class=HTMLResponse)
def web_app_group(
    group_name: str,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    sessions = [
        session.model_dump(mode="json")
        for session in service.list_sessions()
        if _group_label(session.playtest_group, empty_label="") == group_name
    ]
    return _render_group_page(group_name=group_name, sessions=sessions)


@router.get("/sessions/{session_id}", response_class=HTMLResponse)
def web_app_session_overview(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    try:
        snapshot = service.snapshot_session(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Session Overview",
            title="Session 未找到",
            summary="当前无法建立 session workspace 上下文。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Missing",
            sidebar_html=_render_sidebar(active_section="sessions"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return _render_session_overview_page(session_id=session_id, snapshot=snapshot)


@router.get("/sessions/{session_id}/keeper", response_class=HTMLResponse)
def web_app_keeper_workspace(
    session_id: str,
    demo_result: str | None = None,
    demo_error: str | None = None,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    notice, detail = _demo_loop_feedback(demo_result, demo_error)
    return _render_app_keeper_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        notice=notice,
        detail=detail,
    )


@router.get(
    "/sessions/{session_id}/experimental-ai-demo/react-shell",
    response_class=HTMLResponse,
)
def web_app_experimental_ai_demo_session_react_shell(
    session_id: str,
    demo_boot: str | None = None,
) -> HTMLResponse:
    return _render_experimental_ai_demo_react_shell_page(
        session_id=session_id,
        demo_boot=_is_demo_boot_enabled(demo_boot),
    )


@router.get(
    "/sessions/{session_id}/experimental-ai-demo/react-shell-state",
    response_class=JSONResponse,
)
def web_app_experimental_ai_demo_session_react_shell_state(
    session_id: str,
    request: Request,
    demo_boot: str | None = None,
    last_run_status: str | None = None,
    last_run_reason: str | None = None,
    last_run_provider: str | None = None,
    last_run_model: str | None = None,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> JSONResponse:
    session_loop_checkpoint = _read_experimental_autonomous_session_loop_checkpoint(
        store=_read_experimental_autonomous_session_loop_store(request),
        session_id=session_id,
    )
    last_run_recall = _read_experimental_autopilot_last_run_recall(
        {
            "last_run_status": last_run_status,
            "last_run_reason": last_run_reason,
            "last_run_provider": last_run_provider,
            "last_run_model": last_run_model,
        }
    )
    try:
        state = _build_experimental_ai_demo_react_shell_state(
            service=service,
            local_llm_service=local_llm_service,
            session_id=session_id,
            last_run_recall=last_run_recall,
            session_loop_checkpoint=session_loop_checkpoint,
            demo_boot=_is_demo_boot_enabled(demo_boot),
        )
        return JSONResponse(state)
    except LookupError as exc:
        return JSONResponse(
            {"detail": extract_error_detail(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )


@router.get("/sessions/{session_id}/experimental-ai-demo", response_class=HTMLResponse)
def web_app_experimental_ai_demo(
    session_id: str,
    request: Request,
    investigator_id: str | None = None,
    demo_boot: str | None = None,
    last_run_status: str | None = None,
    last_run_reason: str | None = None,
    last_run_provider: str | None = None,
    last_run_model: str | None = None,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    demo_boot_enabled = _is_demo_boot_enabled(demo_boot)
    session_loop_checkpoint = _read_experimental_autonomous_session_loop_checkpoint(
        store=_read_experimental_autonomous_session_loop_store(request),
        session_id=session_id,
    )
    last_run_recall = _read_experimental_autopilot_last_run_recall(
        {
            "last_run_status": last_run_status,
            "last_run_reason": last_run_reason,
            "last_run_provider": last_run_provider,
            "last_run_model": last_run_model,
        }
    )
    return _render_app_experimental_ai_demo_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        selected_investigator_id=_normalize_form_text(investigator_id),
        last_run_recall=last_run_recall,
        session_loop_checkpoint=session_loop_checkpoint,
        demo_boot=demo_boot_enabled,
        notice=(
            "launcher / demo boot 已就绪：当前页默认用于 supervised observer demo。"
            "已自动选中首个 investigator，并保留 bounded one-click 参数；点击一次“一键开始 bounded supervised draft run”即可观察过程与结果。"
            if demo_boot_enabled
            else None
        ),
    )


@router.post(
    "/sessions/{session_id}/experimental-ai-demo/react-shell-actions/{action}",
    response_class=JSONResponse,
)
async def web_app_experimental_ai_demo_react_shell_action(
    session_id: str,
    action: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> JSONResponse:
    form = await _read_form_payload(request)
    session_loop_store = _read_experimental_autonomous_session_loop_store(request)
    demo_boot_enabled = _is_demo_boot_enabled(form.get("demo_boot"))
    selected_investigator_id = _normalize_form_text(form.get("investigator_id")) or ""
    requested_max_turns_raw = form.get("max_turns")
    requested_max_turns = _parse_one_shot_max_turns(requested_max_turns_raw)
    checkpoint = _read_experimental_autonomous_session_loop_checkpoint(
        store=session_loop_store,
        session_id=session_id,
    )
    try:
        runtime_state = _build_experimental_ai_demo_react_shell_llm_state(
            local_llm_service
        )
        if action == "one-shot":
            batch_execution = _execute_experimental_ai_demo_one_shot_batch_from_service(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                selected_investigator_id=selected_investigator_id,
                max_turns=requested_max_turns,
            )
            _write_experimental_autonomous_session_loop_checkpoint(
                store=session_loop_store,
                session_id=session_id,
                checkpoint=batch_execution.checkpoint,
            )
            recall = _build_experimental_autopilot_last_run_recall_from_run_result(
                batch_execution.run_result
            )
            state = _build_experimental_ai_demo_react_shell_state(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                selected_investigator_id=batch_execution.resolved_investigator_id,
                one_shot_max_turns=requested_max_turns,
                last_run_recall=recall,
                one_shot_run_result=batch_execution.run_result,
                session_loop_checkpoint=batch_execution.checkpoint,
                demo_boot=demo_boot_enabled,
                notice="React renderer shell 已完成一段 bounded supervised draft run。",
                runtime_state=runtime_state,
            )
            return JSONResponse(state)
        if action == "live-playthrough":
            if not bool(runtime_state.get("live_playthrough_allowed")):
                state = _build_experimental_ai_demo_react_shell_state(
                    service=service,
                    local_llm_service=local_llm_service,
                    session_id=session_id,
                    selected_investigator_id=selected_investigator_id,
                    one_shot_max_turns=requested_max_turns,
                    session_loop_checkpoint=checkpoint,
                    demo_boot=demo_boot_enabled,
                    notice="已完成 real-Ollama readiness 检查；当前 supervised preview 未启动，保持 fail closed。",
                    detail={
                        "detail": _experimental_ai_demo_react_shell_live_beta_gate_detail(
                            runtime_state
                        )
                    },
                    runtime_state=runtime_state,
                )
                return JSONResponse(state)
            live_execution = _execute_experimental_ai_demo_live_playthrough(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                session_loop_store=session_loop_store,
                selected_investigator_id=selected_investigator_id,
                batch_max_turns=requested_max_turns,
                max_batches=EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES,
            )
            ending_status_label = EXPERIMENTAL_ONE_SHOT_ENDING_STATUS_LABELS.get(
                live_execution.final_run_result.ending_status,
                live_execution.final_run_result.ending_status,
            )
            if live_execution.exhausted_batch_cap:
                live_notice = (
                    f"supervised review playthrough preview 已连续运行 {live_execution.batch_count} 段 bounded batch，"
                    f"当前先停在 beta batch cap；可从第 {live_execution.final_checkpoint.current_turn_index + 1} 轮继续手动推进。"
                )
            else:
                live_notice = (
                    f"supervised review playthrough preview 已连续运行 {live_execution.batch_count} 段 bounded batch，"
                    f"并收束为{ending_status_label}。"
                )
            if live_execution.continuing_from_checkpoint:
                live_notice = "已从当前 session loop checkpoint 接续，" + live_notice
            else:
                live_notice = "已从 fresh demo 起点启动，" + live_notice
            state = _build_experimental_ai_demo_react_shell_state(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                selected_investigator_id=live_execution.resolved_investigator_id,
                one_shot_max_turns=requested_max_turns,
                last_run_recall=_build_experimental_autopilot_last_run_recall_from_run_result(
                    live_execution.final_run_result
                ),
                one_shot_run_result=live_execution.final_run_result,
                session_loop_checkpoint=live_execution.final_checkpoint,
                demo_boot=demo_boot_enabled,
                notice=live_notice,
                runtime_state=runtime_state,
            )
            return JSONResponse(state)
        if action == "continue":
            if not _experimental_autonomous_session_loop_can_continue(checkpoint):
                return JSONResponse(
                    {
                        "detail": (
                    "当前没有可继续的 bounded supervised session checkpoint；"
                            "请先完成一段因轮数边界停下的 bounded batch。"
                        )
                    },
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            batch_execution = _execute_experimental_ai_demo_one_shot_batch_from_service(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                selected_investigator_id=checkpoint.selected_investigator_id,
                max_turns=_parse_one_shot_max_turns(
                    requested_max_turns_raw or checkpoint.last_batch_max_turns
                ),
                narrative_work_note_value=checkpoint.narrative_work_note_value,
                keeper_turn_note_value=checkpoint.keeper_turn_note_value,
                visible_turn_note_value=checkpoint.visible_turn_note_value,
                initial_turn_index=checkpoint.current_turn_index,
                initial_kp_payload=checkpoint.previous_kp_payload,
                initial_investigator_payload=checkpoint.previous_investigator_payload,
                initial_successful_turn_streak=checkpoint.successful_turn_streak,
                initial_stagnation_streak=checkpoint.stagnation_streak,
                initial_missing_continuity_streak=checkpoint.missing_continuity_streak,
                initial_previous_signature=checkpoint.previous_signature,
                previous_batch_count=checkpoint.continuation_count,
            )
            _write_experimental_autonomous_session_loop_checkpoint(
                store=session_loop_store,
                session_id=session_id,
                checkpoint=batch_execution.checkpoint,
            )
            recall = _build_experimental_autopilot_last_run_recall_from_run_result(
                batch_execution.run_result
            )
            state = _build_experimental_ai_demo_react_shell_state(
                service=service,
                local_llm_service=local_llm_service,
                session_id=session_id,
                selected_investigator_id=batch_execution.resolved_investigator_id,
                one_shot_max_turns=requested_max_turns,
                last_run_recall=recall,
                one_shot_run_result=batch_execution.run_result,
                session_loop_checkpoint=batch_execution.checkpoint,
                demo_boot=demo_boot_enabled,
                notice=(
                    f"已基于当前 session loop checkpoint 继续第 "
                    f"{checkpoint.continuation_count + 1} 段 bounded batch。"
                ),
                runtime_state=runtime_state,
            )
            return JSONResponse(state)
        return JSONResponse(
            {"detail": "当前不支持的 React shell action。"},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except LookupError as exc:
        return JSONResponse(
            {"detail": extract_error_detail(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except ValueError as exc:
        return JSONResponse(
            {"detail": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )


@router.post("/sessions/{session_id}/experimental-ai-demo/run", response_class=HTMLResponse)
async def web_app_experimental_ai_demo_run(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    selected_investigator_id = _normalize_form_text(form.get("investigator_id"))
    previous_turn_index = _parse_turn_index(form.get("current_turn_index"))
    evaluation_state = _normalize_experimental_demo_rubric_state(form)
    previous_kp_payload = _turn_bridge_payload_from_form(form, prefix="previous_kp")
    previous_investigator_payload = _turn_bridge_payload_from_form(
        form,
        prefix="previous_investigator",
    )
    narrative_work_note_value = _normalize_form_text(form.get("narrative_work_note")) or ""
    keeper_turn_outcome_note = _normalize_form_text(form.get("keeper_turn_outcome_note")) or ""
    visible_turn_outcome_note = _normalize_form_text(form.get("visible_turn_outcome_note")) or ""
    try:
        session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Experimental AI Demo",
            title="Experimental AI Demo 不可用",
            summary="当前无法加载实验 harness 所需的 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Experimental AI Demo Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    candidates = _demo_investigator_candidates(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    candidate_ids = {
        str(item.get("actor_id") or "")
        for item in candidates
        if str(item.get("actor_id") or "")
    }
    resolved_investigator_id = selected_investigator_id
    if not resolved_investigator_id and candidates:
        resolved_investigator_id = str(candidates[0].get("actor_id") or "")
    if not resolved_investigator_id or resolved_investigator_id not in candidate_ids:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=resolved_investigator_id,
            narrative_work_note_value=narrative_work_note_value,
            detail="当前无法建立可用的 investigator visible summary；请先选择一个有效调查员视角。",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    investigator_view = service.get_session_view(
        session_id,
        viewer_id=resolved_investigator_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
    ).model_dump(mode="json")
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    kp_turn_bridge = _build_experimental_ai_kp_turn_bridge(
        previous_turn_index=previous_turn_index,
        prior_kp_payload=previous_kp_payload,
        prior_investigator_payload=previous_investigator_payload,
        keeper_turn_note=keeper_turn_outcome_note,
        visible_turn_note=visible_turn_outcome_note,
    )
    investigator_turn_bridge = _build_experimental_ai_investigator_turn_bridge(
        previous_turn_index=previous_turn_index,
        prior_investigator_payload=previous_investigator_payload,
        visible_turn_note=visible_turn_outcome_note,
    )
    next_turn_index = previous_turn_index + 1
    kp_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_kp_demo",
        task_key="demo_loop",
        task_label=EXPERIMENTAL_AI_KP_DEMO_TASKS["demo_loop"],
        context=_build_experimental_ai_kp_demo_context(
            snapshot=snapshot,
            context_pack=context_pack,
            compressed_context=compressed_context,
            turn_bridge=kp_turn_bridge,
        ),
    )
    investigator_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_investigator_demo",
        task_key="demo_loop",
        task_label=EXPERIMENTAL_AI_INVESTIGATOR_DEMO_TASKS["demo_loop"],
        context=_build_experimental_ai_investigator_demo_context(
            viewer_id=resolved_investigator_id,
            view=investigator_view,
            turn_bridge=investigator_turn_bridge,
        ),
    )
    continuation_notice = (
        f"已生成第 {next_turn_index} 轮 isolated experimental AI demo 输出；本轮已参考上一轮页内 continuity bridge，仍不会自动写入主状态。"
        if kp_turn_bridge or investigator_turn_bridge
        else f"已生成第 {next_turn_index} 轮 isolated experimental AI demo 输出；仅供观察 narrative loop，不会自动写入主状态。"
    )
    return _render_experimental_ai_demo_page(
        session_id=session_id,
        snapshot=snapshot,
        compressed_context=compressed_context,
        investigator_candidates=candidates,
        selected_investigator_id=resolved_investigator_id,
        selected_investigator_view=investigator_view,
        kp_result=kp_result,
        investigator_result=investigator_result,
        current_turn_index=next_turn_index,
        kp_turn_bridge=kp_turn_bridge,
        investigator_turn_bridge=investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        notice=continuation_notice,
    )


@router.post("/sessions/{session_id}/experimental-ai-demo/self-play-preview", response_class=HTMLResponse)
async def web_app_experimental_ai_demo_self_play_preview(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    selected_investigator_id = _normalize_form_text(form.get("investigator_id"))
    previous_turn_index = _parse_turn_index(form.get("current_turn_index"))
    evaluation_state = _normalize_experimental_demo_rubric_state(form)
    previous_kp_payload = _turn_bridge_payload_from_form(form, prefix="previous_kp")
    previous_investigator_payload = _turn_bridge_payload_from_form(
        form,
        prefix="previous_investigator",
    )
    narrative_work_note_value = _normalize_form_text(form.get("narrative_work_note")) or ""
    existing_keeper_turn_note = (
        _normalize_form_text(form.get("keeper_turn_outcome_note")) or ""
    )
    existing_visible_turn_note = (
        _normalize_form_text(form.get("visible_turn_outcome_note")) or ""
    )
    try:
        session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Experimental AI Demo",
            title="Experimental AI Demo 不可用",
            summary="当前无法加载实验 harness 所需的 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Experimental AI Demo Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    candidates = _demo_investigator_candidates(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    candidate_ids = {
        str(item.get("actor_id") or "")
        for item in candidates
        if str(item.get("actor_id") or "")
    }
    resolved_investigator_id = selected_investigator_id
    if not resolved_investigator_id and candidates:
        resolved_investigator_id = str(candidates[0].get("actor_id") or "")
    if not resolved_investigator_id or resolved_investigator_id not in candidate_ids:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=resolved_investigator_id,
            narrative_work_note_value=narrative_work_note_value,
            detail="当前无法建立可用的 investigator visible summary；请先选择一个有效调查员视角。",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    investigator_view = service.get_session_view(
        session_id,
        viewer_id=resolved_investigator_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
    ).model_dump(mode="json")
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    kp_turn_bridge = _build_experimental_ai_kp_turn_bridge(
        previous_turn_index=previous_turn_index,
        prior_kp_payload=previous_kp_payload,
        prior_investigator_payload=previous_investigator_payload,
        keeper_turn_note=existing_keeper_turn_note,
        visible_turn_note=existing_visible_turn_note,
    )
    investigator_turn_bridge = _build_experimental_ai_investigator_turn_bridge(
        previous_turn_index=previous_turn_index,
        prior_investigator_payload=previous_investigator_payload,
        visible_turn_note=existing_visible_turn_note,
    )
    next_turn_index = previous_turn_index + 1
    kp_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_kp_demo",
        task_key="demo_loop",
        task_label=EXPERIMENTAL_AI_KP_DEMO_TASKS["demo_loop"],
        context=_build_experimental_ai_kp_demo_context(
            snapshot=snapshot,
            context_pack=context_pack,
            compressed_context=compressed_context,
            turn_bridge=kp_turn_bridge,
        ),
    )
    investigator_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_investigator_demo",
        task_key="demo_loop",
        task_label=EXPERIMENTAL_AI_INVESTIGATOR_DEMO_TASKS["demo_loop"],
        context=_build_experimental_ai_investigator_demo_context(
            viewer_id=resolved_investigator_id,
            view=investigator_view,
            turn_bridge=investigator_turn_bridge,
        ),
    )
    keeper_draft_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_keeper_continuity_draft",
        task_key="draft_bridge",
        task_label=EXPERIMENTAL_AI_KEEPER_CONTINUITY_DRAFT_TASKS["draft_bridge"],
        context=_build_experimental_keeper_continuity_draft_context(
            snapshot=snapshot,
            compressed_context=compressed_context,
            kp_result=kp_result,
            investigator_result=investigator_result,
            evaluation_state=evaluation_state,
        ),
    )
    visible_draft_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_visible_continuity_draft",
        task_key="draft_bridge",
        task_label=EXPERIMENTAL_AI_VISIBLE_CONTINUITY_DRAFT_TASKS["draft_bridge"],
        context=_build_experimental_visible_continuity_draft_context(
            viewer_id=resolved_investigator_id,
            view=investigator_view,
            investigator_result=investigator_result,
        ),
    )
    keeper_draft_text = _normalize_form_text(
        ((keeper_draft_result.assistant or None) and (keeper_draft_result.assistant or None).draft_text)
    ) or existing_keeper_turn_note
    visible_draft_text = _normalize_form_text(
        ((visible_draft_result.assistant or None) and (visible_draft_result.assistant or None).draft_text)
    ) or existing_visible_turn_note
    keeper_draft_applied = bool(
        keeper_draft_result.assistant
        and _normalize_form_text(keeper_draft_result.assistant.draft_text)
    )
    visible_draft_applied = bool(
        visible_draft_result.assistant
        and _normalize_form_text(visible_draft_result.assistant.draft_text)
    )
    notice = (
        f"已串行预演第 {next_turn_index} 轮 self-play preview chain，并将 dual continuity drafts 回填到当前页 textarea；仍需 Keeper 人工审阅，不会自动提交或继续下一轮。"
    )
    return _render_app_experimental_ai_demo_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        selected_investigator_id=resolved_investigator_id,
        kp_result=kp_result,
        investigator_result=investigator_result,
        current_turn_index=next_turn_index,
        kp_turn_bridge=kp_turn_bridge,
        investigator_turn_bridge=investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        keeper_turn_note_value=keeper_draft_text,
        visible_turn_note_value=visible_draft_text,
        keeper_draft_applied=keeper_draft_applied,
        visible_draft_applied=visible_draft_applied,
        orchestration_preview_html=_render_experimental_ai_demo_preview_chain(
            session_id=session_id,
            current_turn_index=next_turn_index,
            kp_result=kp_result,
            investigator_result=investigator_result,
            keeper_draft_result=keeper_draft_result,
            visible_draft_result=visible_draft_result,
        ),
        notice=notice,
    )


@router.post("/sessions/{session_id}/experimental-ai-demo/one-shot-run", response_class=HTMLResponse)
async def web_app_experimental_ai_demo_one_shot_run(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    session_loop_store = _read_experimental_autonomous_session_loop_store(request)
    return _render_experimental_ai_demo_one_shot_run_from_service(
        service=service,
        local_llm_service=local_llm_service,
        session_id=session_id,
        session_loop_store=session_loop_store,
        selected_investigator_id=_normalize_form_text(form.get("investigator_id")) or "",
        max_turns=_parse_one_shot_max_turns(form.get("max_turns")),
        last_run_recall=_read_experimental_autopilot_last_run_recall(form),
        evaluation_state=_normalize_experimental_demo_rubric_state(form),
        narrative_work_note_value=_normalize_form_text(form.get("seed_narrative_work_note"))
        or "",
        keeper_turn_note_value=(
            _normalize_form_text(form.get("seed_keeper_turn_outcome_note")) or ""
        ),
        visible_turn_note_value=(
            _normalize_form_text(form.get("seed_visible_turn_outcome_note")) or ""
        ),
        demo_boot=_is_demo_boot_enabled(form.get("demo_boot")),
    )


@router.post(
    "/sessions/{session_id}/experimental-ai-demo/live-playthrough",
    response_class=HTMLResponse,
)
async def web_app_experimental_ai_demo_live_playthrough(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    session_loop_store = _read_experimental_autonomous_session_loop_store(request)
    batch_max_turns_raw = _normalize_form_text(form.get("max_turns"))
    batch_max_turns = (
        _parse_one_shot_max_turns(batch_max_turns_raw)
        if batch_max_turns_raw
        else EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_DEFAULT_BATCH_TURNS
    )
    return _render_experimental_ai_demo_live_playthrough_from_service(
        service=service,
        local_llm_service=local_llm_service,
        session_id=session_id,
        session_loop_store=session_loop_store,
        selected_investigator_id=_normalize_form_text(form.get("investigator_id")) or "",
        batch_max_turns=batch_max_turns,
        max_batches=_resolve_experimental_live_playthrough_max_batches(
            EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
        ),
        last_run_recall=_read_experimental_autopilot_last_run_recall(form),
        evaluation_state=_normalize_experimental_demo_rubric_state(form),
        narrative_work_note_value=_normalize_form_text(form.get("seed_narrative_work_note"))
        or "",
        keeper_turn_note_value=(
            _normalize_form_text(form.get("seed_keeper_turn_outcome_note")) or ""
        ),
        visible_turn_note_value=(
            _normalize_form_text(form.get("seed_visible_turn_outcome_note")) or ""
        ),
        demo_boot=_is_demo_boot_enabled(form.get("demo_boot")),
    )


@router.post(
    "/sessions/{session_id}/experimental-ai-demo/continue-bounded-session",
    response_class=HTMLResponse,
)
async def web_app_experimental_ai_demo_continue_bounded_session(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    session_loop_store = _read_experimental_autonomous_session_loop_store(request)
    checkpoint = _read_experimental_autonomous_session_loop_checkpoint(
        store=session_loop_store,
        session_id=session_id,
    )
    demo_boot_enabled = _is_demo_boot_enabled(form.get("demo_boot"))
    last_run_recall = _read_experimental_autopilot_last_run_recall(form)
    if last_run_recall is None and checkpoint is not None:
        last_run_recall = _build_experimental_autonomous_session_loop_recall(checkpoint)
    if not _experimental_autonomous_session_loop_can_continue(checkpoint):
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=(
                checkpoint.selected_investigator_id if checkpoint is not None else None
            ),
            last_run_recall=last_run_recall,
            session_loop_checkpoint=checkpoint,
            demo_boot=demo_boot_enabled,
            detail=(
            "当前没有可继续的 bounded supervised session checkpoint；"
                "请先完成一段因轮数边界停下的 bounded batch。"
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return _render_experimental_ai_demo_one_shot_run_from_service(
        service=service,
        local_llm_service=local_llm_service,
        session_id=session_id,
        session_loop_store=session_loop_store,
        selected_investigator_id=checkpoint.selected_investigator_id,
        max_turns=_parse_one_shot_max_turns(
            form.get("max_turns") or checkpoint.last_batch_max_turns
        ),
        last_run_recall=last_run_recall,
        narrative_work_note_value=checkpoint.narrative_work_note_value,
        keeper_turn_note_value=checkpoint.keeper_turn_note_value,
        visible_turn_note_value=checkpoint.visible_turn_note_value,
        initial_turn_index=checkpoint.current_turn_index,
        initial_kp_payload=checkpoint.previous_kp_payload,
        initial_investigator_payload=checkpoint.previous_investigator_payload,
        initial_successful_turn_streak=checkpoint.successful_turn_streak,
        initial_stagnation_streak=checkpoint.stagnation_streak,
        initial_missing_continuity_streak=checkpoint.missing_continuity_streak,
        initial_previous_signature=checkpoint.previous_signature,
        previous_batch_count=checkpoint.continuation_count,
        demo_boot=demo_boot_enabled,
        notice_prefix=(
            f"已基于当前 session loop checkpoint 继续第 "
            f"{checkpoint.continuation_count + 1} 段 bounded batch。"
        ),
    )


@router.post("/sessions/{session_id}/experimental-ai-demo/draft-continuity", response_class=HTMLResponse)
async def web_app_experimental_ai_demo_draft_continuity(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    selected_investigator_id = _normalize_form_text(form.get("investigator_id"))
    current_turn_index = _parse_turn_index(form.get("current_turn_index"))
    kp_result = _assistant_result_from_hidden_json(form.get("current_kp_result_json"))
    investigator_result = _assistant_result_from_hidden_json(
        form.get("current_investigator_result_json")
    )
    evaluation_state = _normalize_experimental_demo_rubric_state(form)
    narrative_work_note_value = _normalize_form_text(form.get("narrative_work_note")) or ""
    existing_keeper_turn_note = (
        _normalize_form_text(form.get("keeper_turn_outcome_note")) or ""
    )
    existing_visible_turn_note = (
        _normalize_form_text(form.get("visible_turn_outcome_note")) or ""
    )
    kp_turn_bridge = _build_experimental_kp_echo_bridge_from_flags(
        has_keeper_continuity=_form_flag_enabled(
            form.get("current_kp_has_keeper_continuity")
        ),
        has_visible_continuity=_form_flag_enabled(
            form.get("current_kp_has_visible_continuity")
        ),
    )
    investigator_turn_bridge = _build_experimental_investigator_echo_bridge_from_flags(
        has_visible_continuity=_form_flag_enabled(
            form.get("current_investigator_has_visible_continuity")
        ),
    )
    if kp_result is None or investigator_result is None:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=selected_investigator_id,
            narrative_work_note_value=narrative_work_note_value,
            detail="当前无法恢复本轮 experimental demo 输出；请重新运行实验回合后再起草 continuity bridge。",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Experimental AI Demo",
            title="Experimental AI Demo 不可用",
            summary="当前无法加载实验 harness 所需的 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Experimental AI Demo Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    ]
    candidates = _demo_investigator_candidates(
        participants,
        keeper_id=snapshot.get("keeper_id"),
    )
    candidate_ids = {
        str(item.get("actor_id") or "")
        for item in candidates
        if str(item.get("actor_id") or "")
    }
    resolved_investigator_id = selected_investigator_id
    if not resolved_investigator_id and candidates:
        resolved_investigator_id = str(candidates[0].get("actor_id") or "")
    if not resolved_investigator_id or resolved_investigator_id not in candidate_ids:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=resolved_investigator_id,
            kp_result=kp_result,
            investigator_result=investigator_result,
            current_turn_index=current_turn_index,
            kp_turn_bridge=kp_turn_bridge,
            investigator_turn_bridge=investigator_turn_bridge,
            evaluation_state=evaluation_state,
            narrative_work_note_value=narrative_work_note_value,
            keeper_turn_note_value=existing_keeper_turn_note,
            visible_turn_note_value=existing_visible_turn_note,
            detail="当前无法建立可用的 investigator visible summary；请先选择一个有效调查员视角。",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    investigator_view = service.get_session_view(
        session_id,
        viewer_id=resolved_investigator_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
    ).model_dump(mode="json")
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    keeper_draft_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_keeper_continuity_draft",
        task_key="draft_bridge",
        task_label=EXPERIMENTAL_AI_KEEPER_CONTINUITY_DRAFT_TASKS["draft_bridge"],
        context=_build_experimental_keeper_continuity_draft_context(
            snapshot=snapshot,
            compressed_context=compressed_context,
            kp_result=kp_result,
            investigator_result=investigator_result,
            evaluation_state=evaluation_state,
        ),
    )
    visible_draft_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="experimental_ai_visible_continuity_draft",
        task_key="draft_bridge",
        task_label=EXPERIMENTAL_AI_VISIBLE_CONTINUITY_DRAFT_TASKS["draft_bridge"],
        context=_build_experimental_visible_continuity_draft_context(
            viewer_id=resolved_investigator_id,
            view=investigator_view,
            investigator_result=investigator_result,
        ),
    )
    keeper_draft_text = _normalize_form_text(
        ((keeper_draft_result.assistant or None) and (keeper_draft_result.assistant or None).draft_text)
    ) or existing_keeper_turn_note
    visible_draft_text = _normalize_form_text(
        ((visible_draft_result.assistant or None) and (visible_draft_result.assistant or None).draft_text)
    ) or existing_visible_turn_note
    keeper_draft_applied = bool(
        keeper_draft_result.assistant and _normalize_form_text(keeper_draft_result.assistant.draft_text)
    )
    visible_draft_applied = bool(
        visible_draft_result.assistant and _normalize_form_text(visible_draft_result.assistant.draft_text)
    )
    notice = (
        "已起草 continuity bridge 草稿并填入当前页 textarea；仍需 Keeper 人工审阅、修改并手工触发下一轮。"
        if keeper_draft_applied or visible_draft_applied
        else "当前未生成可用的 continuity bridge 草稿；主流程不受影响。"
    )
    return _render_app_experimental_ai_demo_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        selected_investigator_id=resolved_investigator_id,
        kp_result=kp_result,
        investigator_result=investigator_result,
        current_turn_index=current_turn_index,
        kp_turn_bridge=kp_turn_bridge,
        investigator_turn_bridge=investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        keeper_turn_note_value=keeper_draft_text,
        visible_turn_note_value=visible_draft_text,
        keeper_draft_applied=keeper_draft_applied,
        visible_draft_applied=visible_draft_applied,
        notice=notice,
    )


@router.post("/sessions/{session_id}/experimental-ai-demo/evaluate", response_class=HTMLResponse)
async def web_app_experimental_ai_demo_evaluate(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    selected_investigator_id = _normalize_form_text(form.get("investigator_id"))
    current_turn_index = _parse_turn_index(form.get("current_turn_index"))
    kp_result = _assistant_result_from_hidden_json(form.get("current_kp_result_json"))
    investigator_result = _assistant_result_from_hidden_json(
        form.get("current_investigator_result_json")
    )
    evaluation_state = _normalize_experimental_demo_rubric_state(form)
    narrative_work_note_value = (
        _normalize_form_text(form.get("current_narrative_work_note")) or ""
    )
    keeper_turn_note_value = (
        _normalize_form_text(form.get("current_keeper_turn_outcome_note")) or ""
    )
    visible_turn_note_value = (
        _normalize_form_text(form.get("current_visible_turn_outcome_note")) or ""
    )
    keeper_draft_applied = _form_flag_enabled(form.get("current_keeper_draft_applied"))
    visible_draft_applied = _form_flag_enabled(form.get("current_visible_draft_applied"))
    kp_turn_bridge = _build_experimental_kp_echo_bridge_from_flags(
        has_keeper_continuity=_form_flag_enabled(
            form.get("current_kp_has_keeper_continuity")
        ),
        has_visible_continuity=_form_flag_enabled(
            form.get("current_kp_has_visible_continuity")
        ),
    )
    investigator_turn_bridge = _build_experimental_investigator_echo_bridge_from_flags(
        has_visible_continuity=_form_flag_enabled(
            form.get("current_investigator_has_visible_continuity")
        ),
    )
    if kp_result is None or investigator_result is None:
        return _render_app_experimental_ai_demo_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            selected_investigator_id=selected_investigator_id,
            narrative_work_note_value=narrative_work_note_value,
            detail="当前无法恢复本轮 experimental demo 输出；请重新运行实验回合后再做页内评估。",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return _render_app_experimental_ai_demo_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        selected_investigator_id=selected_investigator_id,
        kp_result=kp_result,
        investigator_result=investigator_result,
        current_turn_index=current_turn_index,
        kp_turn_bridge=kp_turn_bridge,
        investigator_turn_bridge=investigator_turn_bridge,
        evaluation_state=evaluation_state,
        narrative_work_note_value=narrative_work_note_value,
        keeper_turn_note_value=keeper_turn_note_value,
        visible_turn_note_value=visible_turn_note_value,
        keeper_draft_applied=keeper_draft_applied,
        visible_draft_applied=visible_draft_applied,
        notice="已记录当前页实验评估；仅用于当前页比较，不会写入主状态，也不会跨刷新保留。",
    )


@router.post("/sessions/{session_id}/keeper/assistant", response_class=HTMLResponse)
async def web_app_keeper_assistant(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    narrative_note_value = _normalize_form_text(form.get("narrative_note")) or ""
    selected_task, task_label = _assistant_task_selection(
        KEEPER_ASSISTANT_TASKS,
        _normalize_form_text(form.get("assistant_task")),
    )
    try:
        session, keeper_view, checkpoints, warnings = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Keeper Workspace",
            title="Keeper 工作区不可用",
            summary="当前无法加载 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Keeper Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    san_aftermath_suggestions = service.get_keeper_san_aftermath_suggestions(session=session)
    context_pack = _build_keeper_context_pack_payload(
        service=service,
        session=session,
        keeper_view=keeper_view,
        runtime_assistance=runtime_assistance,
        narrative_note_value=narrative_note_value,
    )
    assistant_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="keeper_workspace",
        task_key=selected_task,
        task_label=task_label,
        context=_build_keeper_assistant_context(
            snapshot=session.model_dump(mode="json"),
            keeper_view=keeper_view.model_dump(mode="json"),
            runtime_assistance=runtime_assistance,
            san_aftermath_suggestions=san_aftermath_suggestions,
            context_pack=context_pack,
        ),
    )
    return _render_keeper_workspace_page(
        session_id=session_id,
        snapshot=session.model_dump(mode="json"),
        keeper_view=keeper_view.model_dump(mode="json"),
        checkpoints=[checkpoint.model_dump(mode="json") for checkpoint in checkpoints],
        warnings=[warning.model_dump(mode="json") for warning in warnings],
        runtime_assistance=runtime_assistance,
        san_aftermath_suggestions=san_aftermath_suggestions,
        context_pack=context_pack,
        narrative_note_value=narrative_note_value,
        assistant_result=assistant_result,
        selected_assistant_task=selected_task,
    )


@router.post("/sessions/{session_id}/keeper/narrative-assistant", response_class=HTMLResponse)
async def web_app_keeper_narrative_assistant(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    narrative_note_value = _normalize_form_text(form.get("narrative_note")) or ""
    selected_task, task_label = _assistant_task_selection(
        KEEPER_NARRATIVE_TASKS,
        _normalize_form_text(form.get("assistant_task")),
    )
    try:
        session, keeper_view, checkpoints, warnings = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Keeper Workspace",
            title="Keeper 工作区不可用",
            summary="当前无法加载 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Keeper Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    san_aftermath_suggestions = service.get_keeper_san_aftermath_suggestions(session=session)
    snapshot = session.model_dump(mode="json")
    context_pack = _build_keeper_context_pack_payload(
        service=service,
        session=session,
        keeper_view=keeper_view,
        runtime_assistance=runtime_assistance,
        narrative_note_value=narrative_note_value,
    )
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    narrative_scope = _keeper_narrative_scope_metadata(
        session_id=session_id,
        snapshot=snapshot,
    )
    narrative_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="keeper_narrative_scaffolding",
        task_key=selected_task,
        task_label=task_label,
        context=_build_keeper_narrative_context(
            snapshot=snapshot,
            keeper_view=keeper_view.model_dump(mode="json"),
            runtime_assistance=runtime_assistance,
            context_pack=context_pack,
            compressed_context=compressed_context,
        ),
    )
    return _render_keeper_workspace_page(
        session_id=session_id,
        snapshot=snapshot,
        keeper_view=keeper_view.model_dump(mode="json"),
        checkpoints=[checkpoint.model_dump(mode="json") for checkpoint in checkpoints],
        warnings=[warning.model_dump(mode="json") for warning in warnings],
        runtime_assistance=runtime_assistance,
        san_aftermath_suggestions=san_aftermath_suggestions,
        context_pack=context_pack,
        compressed_context=compressed_context,
        narrative_note_value=narrative_note_value,
        narrative_result=narrative_result,
        narrative_scope=narrative_scope,
        selected_narrative_task=selected_task,
    )


@router.post("/sessions/{session_id}/keeper/narrative-note", response_class=HTMLResponse)
async def web_app_keeper_narrative_note(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    narrative_note_value = _normalize_form_text(form.get("narrative_note")) or ""
    notice = (
        "当前剧情工作备注已人工确认；仅保留在当前返回页，不会写入 session 主状态。"
        if narrative_note_value
        else "当前剧情工作备注已清空；不会写入 session 主状态。"
    )
    completion_notice = (
        "当前剧情工作备注已人工提交，本轮剧情支架建议链已结束。"
        if narrative_note_value
        else "当前剧情工作备注已清空，当前页已恢复默认状态。"
    )
    return _render_app_keeper_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        notice=notice,
        narrative_note_value=narrative_note_value,
        narrative_completion_notice=completion_notice,
    )


@router.post("/sessions/{session_id}/keeper/prompts/{prompt_id}/assistant", response_class=HTMLResponse)
def web_app_keeper_prompt_assistant(
    session_id: str,
    prompt_id: str,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    try:
        session, keeper_view, checkpoints, warnings = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Keeper Workspace",
            title="Keeper 工作区不可用",
            summary="当前无法加载 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Keeper Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    keeper_view_snapshot = keeper_view.model_dump(mode="json")
    prompt = next(
        (
            item
            for item in list((keeper_view_snapshot.get("keeper_workflow") or {}).get("active_prompts") or [])
            if str(item.get("prompt_id") or "") == prompt_id
        ),
        None,
    )
    if prompt is None:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=f"当前无法定位 prompt {prompt_id} 的 keeper 可见上下文。",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    san_aftermath_suggestions = service.get_keeper_san_aftermath_suggestions(session=session)
    context_pack = _build_keeper_context_pack_payload(
        service=service,
        session=session,
        keeper_view=keeper_view,
        runtime_assistance=runtime_assistance,
    )
    assistant_context = _build_keeper_prompt_object_assistant_context(
        snapshot=snapshot,
        keeper_view=keeper_view_snapshot,
        prompt=prompt,
    )
    assistant_scope = _keeper_prompt_scope_metadata(
        prompt,
        local_context_summary=_normalize_form_text(
            (assistant_context.get("prompt_local_context") or {}).get("context_summary")
        ),
    )
    assistant_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="keeper_workspace",
        task_key="note_draft",
        task_label=KEEPER_ASSISTANT_TASKS["note_draft"],
        context=assistant_context,
    )
    return _render_keeper_workspace_page(
        session_id=session_id,
        snapshot=snapshot,
        keeper_view=keeper_view_snapshot,
        checkpoints=[checkpoint.model_dump(mode="json") for checkpoint in checkpoints],
        warnings=[warning.model_dump(mode="json") for warning in warnings],
        runtime_assistance=runtime_assistance,
        san_aftermath_suggestions=san_aftermath_suggestions,
        context_pack=context_pack,
        assistant_result=assistant_result,
        assistant_scope=assistant_scope,
        selected_assistant_task="note_draft",
    )


@router.post("/sessions/{session_id}/draft-actions/{draft_id}/assistant", response_class=HTMLResponse)
def web_app_keeper_draft_assistant(
    session_id: str,
    draft_id: str,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    try:
        session, keeper_view, checkpoints, warnings = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Keeper Workspace",
            title="Keeper 工作区不可用",
            summary="当前无法加载 keeper workspace。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Keeper Missing",
            sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    keeper_view_snapshot = keeper_view.model_dump(mode="json")
    draft = next(
        (
            item
            for item in list(keeper_view_snapshot.get("visible_draft_actions") or [])
            if str(item.get("draft_id") or "") == draft_id
        ),
        None,
    )
    if draft is None:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=f"当前无法定位待审草稿 {draft_id} 的 keeper 可见上下文。",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    san_aftermath_suggestions = service.get_keeper_san_aftermath_suggestions(session=session)
    context_pack = _build_keeper_context_pack_payload(
        service=service,
        session=session,
        keeper_view=keeper_view,
        runtime_assistance=runtime_assistance,
    )
    assistant_context = _build_keeper_draft_object_assistant_context(
        snapshot=snapshot,
        keeper_view=keeper_view_snapshot,
        draft=draft,
    )
    assistant_scope = _keeper_draft_scope_metadata(
        draft,
        local_context_summary=_normalize_form_text(
            (assistant_context.get("draft_local_context") or {}).get("context_summary")
        ),
    )
    assistant_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="keeper_workspace",
        task_key="draft_review_note_draft",
        task_label=KEEPER_ASSISTANT_TASKS["draft_review_note_draft"],
        context=assistant_context,
    )
    return _render_keeper_workspace_page(
        session_id=session_id,
        snapshot=snapshot,
        keeper_view=keeper_view_snapshot,
        checkpoints=[checkpoint.model_dump(mode="json") for checkpoint in checkpoints],
        warnings=[warning.model_dump(mode="json") for warning in warnings],
        runtime_assistance=runtime_assistance,
        san_aftermath_suggestions=san_aftermath_suggestions,
        context_pack=context_pack,
        assistant_result=assistant_result,
        assistant_scope=assistant_scope,
        selected_assistant_task="draft_review_note_draft",
    )


@router.post("/sessions/{session_id}/keeper/prompts/{prompt_id}/status", response_class=HTMLResponse)
async def web_app_keeper_prompt_status(
    session_id: str,
    prompt_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    note = _normalize_form_text(form.get("note")) or None
    try:
        response = service.update_keeper_prompt_status(
            session_id,
            prompt_id,
            UpdateKeeperPromptRequest(
                operator_id=form.get("operator_id", ""),
                status=form.get("status"),
                add_notes=[note] if note else [],
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "prompt_status",
                "target_id": prompt_id,
                "payload": response.model_dump(mode="json"),
                "note": note,
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/draft-actions/{draft_id}/review", response_class=HTMLResponse)
async def web_app_keeper_draft_review(
    session_id: str,
    draft_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    final_text = _normalize_form_text(form.get("final_text")) or None
    editor_notes = _normalize_form_text(form.get("editor_notes")) or None
    demo_session = False
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        demo_session = session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.review_draft_action(
            session_id,
            draft_id,
            ReviewDraftRequest(
                reviewer_id=form.get("reviewer_id", ""),
                decision=form.get("decision"),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
                final_text=final_text,
                editor_notes=editor_notes,
            ),
        )
        if demo_session:
            decision = str(form.get("decision") or "")
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/keeper",
                result={
                    "approve": "review-approved",
                    "edit": "review-edited",
                    "reject": "review-rejected",
                }.get(decision, "lifecycle-updated"),
                fragment="keeper-draft-review",
            )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "draft_review",
                "target_id": draft_id,
                "decision": str(form.get("decision") or ""),
                "payload": response.model_dump(mode="json"),
                "editor_notes": editor_notes,
                "final_text": final_text,
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/keeper",
                error=_demo_loop_error_code(exc),
                fragment="keeper-draft-review",
            )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/sessions/{session_id}/investigator/{viewer_id}", response_class=HTMLResponse)
def web_app_investigator_workspace(
    session_id: str,
    viewer_id: str,
    demo_result: str | None = None,
    demo_error: str | None = None,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    notice, detail = _demo_loop_feedback(demo_result, demo_error)
    return _render_app_investigator_from_service(
        service=service,
        session_id=session_id,
        viewer_id=viewer_id,
        notice=notice,
        detail=detail,
    )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/action",
    response_class=HTMLResponse,
)
async def web_app_investigator_action(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    action_text = _normalize_form_text(form.get("action_text")) or ""
    demo_session = False
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        demo_session = session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
        expected_state_version = _guard_player_turn_action_write(
            request=request,
            session=session,
            actor_id=viewer_id,
            expected_state_version=form.get("expected_state_version"),
            expected_demo_round_token=form.get("expected_demo_round_token"),
            expected_player_turn_token=form.get("expected_player_turn_token"),
        )
        response = service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=viewer_id,
                action_text=action_text,
                expected_state_version=expected_state_version,
                structured_action={"type": "free_text_action"},
                visibility_scope=VisibilityScope.PUBLIC,
            ),
        )
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/investigator/{viewer_id}",
                result="action-submitted",
                fragment="investigator-turn-status",
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice="行动已提交。等待 Keeper 准备并审查本轮结果。",
            action_result={
                "kind": "player_action",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/investigator/{viewer_id}",
                error=_demo_loop_error_code(exc),
                fragment="investigator-free-action",
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/demo-turn-draft",
    response_class=HTMLResponse,
)
async def web_app_keeper_demo_turn_draft(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    demo_session = False
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        demo_session = session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        plan = build_fog_harbor_demo_turn_draft(session)
        response = service.submit_kp_draft(
            session_id,
            plan.request.model_copy(
                update={
                    "expected_state_version": _parse_optional_state_version(
                        form.get("expected_state_version")
                    )
                }
            ),
        )
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/keeper",
                result="draft-prepared",
                fragment="keeper-draft-review",
            )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=(
                f"第 {plan.round_number} 轮待审草稿已准备；"
                "尚未应用线索或场景效果。"
            ),
            action_result={
                "kind": "demo_turn_draft",
                "payload": response.model_dump(mode="json"),
                "round_number": plan.round_number,
                "revision_number": plan.revision_number,
                "clue_title": plan.clue_title,
                "source_action_id": plan.source_action_id,
                "source_action_ids": list(plan.source_action_ids),
                "source_actor_ids": list(plan.source_actor_ids),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/keeper",
                error=_demo_loop_error_code(exc),
                fragment="keeper-demo-turn",
            )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/lifecycle", response_class=HTMLResponse)
async def web_app_keeper_lifecycle(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    demo_session = False
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        demo_session = session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.update_keeper_session_lifecycle(
            session_id,
            UpdateSessionLifecycleRequest(
                operator_id=form.get("operator_id", ""),
                target_status=form.get("target_status", ""),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/keeper",
                result="lifecycle-updated",
                fragment="keeper-live-controls",
            )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "lifecycle", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/keeper",
                error=_demo_loop_error_code(exc),
                fragment="keeper-live-controls",
            )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/purchases",
    response_class=HTMLResponse,
)
async def web_app_keeper_purchase(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.record_keeper_purchase(
            session_id,
            KeeperPurchaseRequest(
                operator_id=form.get("operator_id", ""),
                actor_id=form.get("actor_id", ""),
                item_name=form.get("item_name", ""),
                price_cents=_parse_usd_to_cents(form.get("price_usd")),
                consistent_with_living_standard=(
                    _normalize_form_text(
                        form.get("consistent_with_living_standard")
                    )
                    == "true"
                ),
                add_to_inventory=(
                    _normalize_form_text(form.get("add_to_inventory")) == "true"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "investigator_purchase",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/development/open",
    response_class=HTMLResponse,
)
async def web_app_keeper_open_development_phase(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.open_investigator_development_phase(
            session_id,
            OpenDevelopmentPhaseRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                interval_label=_normalize_form_text(form.get("interval_label")) or "",
                interval_confirmed=(
                    _normalize_form_text(form.get("interval_confirmed")) == "true"
                ),
                luck_recovery_enabled=(
                    _normalize_form_text(form.get("luck_recovery_enabled")) == "true"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "development_phase",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/development/close",
    response_class=HTMLResponse,
)
async def web_app_keeper_close_development_phase(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.close_investigator_development_phase(
            session_id,
            CloseDevelopmentPhaseRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                skip_remaining_confirmed=(
                    _normalize_form_text(form.get("skip_remaining_confirmed")) == "true"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "development_phase",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/san-check-prompts",
    response_class=HTMLResponse,
)
async def web_app_keeper_san_check_prompt(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        service.request_investigator_san_check(
            session_id,
            KeeperSanCheckPromptRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                target_actor_id=(
                    _normalize_form_text(form.get("target_actor_id")) or ""
                ),
                source_label=_normalize_form_text(form.get("source_label")) or "",
                success_loss=_normalize_form_text(form.get("success_loss")) or "",
                failure_loss=_normalize_form_text(form.get("failure_loss")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result="san-check-requested",
            fragment="keeper-san-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=_demo_loop_error_code(exc),
            fragment="keeper-san-check-control",
        )


@router.post(
    "/sessions/{session_id}/keeper/san-check-prompts/{prompt_action_id}/cancel",
    response_class=HTMLResponse,
)
async def web_app_keeper_san_check_prompt_cancel(
    session_id: str,
    prompt_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        service.cancel_investigator_san_check(
            session_id,
            prompt_action_id,
            KeeperSanCheckPromptCancelRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result="san-check-cancelled",
            fragment="keeper-san-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=_demo_loop_error_code(exc),
            fragment="keeper-san-check-control",
        )


@router.post(
    "/sessions/{session_id}/keeper/san-aftermath/{prompt_id}/resolve",
    response_class=HTMLResponse,
)
async def web_app_keeper_san_aftermath_resolve(
    session_id: str,
    prompt_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        expected_state_version = _parse_optional_state_version(
            form.get("expected_state_version")
        )
        if expected_state_version is None:
            raise ValueError("san_aftermath_state_conflict")
        service.update_keeper_prompt_status(
            session_id,
            prompt_id,
            UpdateKeeperPromptRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=expected_state_version,
                status=KeeperPromptStatus.COMPLETED,
                aftermath_label=_normalize_form_text(
                    form.get("aftermath_label")
                ),
                duration_rounds=form.get("duration_rounds"),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result="san-aftermath-resolved",
            fragment="keeper-san-aftermath",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=(
                "san-aftermath-invalid"
                if isinstance(exc, ValidationError)
                else _demo_loop_error_code(exc)
            ),
            fragment="keeper-san-aftermath",
        )


@router.post(
    "/sessions/{session_id}/keeper/san-aftermath/{resolution_action_id}/clear",
    response_class=HTMLResponse,
)
async def web_app_keeper_san_aftermath_clear(
    session_id: str,
    resolution_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        expected_state_version = _parse_optional_state_version(
            form.get("expected_state_version")
        )
        if expected_state_version is None:
            raise ValueError("san_aftermath_state_conflict")
        service.clear_keeper_san_aftermath(
            session_id,
            resolution_action_id,
            ClearSanAftermathRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=expected_state_version,
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result="san-aftermath-cleared",
            fragment="keeper-san-aftermath",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=_demo_loop_error_code(exc),
            fragment="keeper-san-aftermath",
        )


@router.post(
    "/sessions/{session_id}/keeper/push-check-requests/{push_request_action_id}/decision",
    response_class=HTMLResponse,
)
async def web_app_keeper_push_check_decision(
    session_id: str,
    push_request_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        decision = service.decide_investigator_pushed_check(
            session_id,
            KeeperPushCheckDecisionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                decision=_normalize_form_text(form.get("decision")) or "",
                failure_consequence=_normalize_form_text(
                    form.get("failure_consequence")
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
            push_request_action_id=push_request_action_id,
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result=(
                "push-check-authorized"
                if decision.decision.value == "approve"
                else "push-check-rejected"
            ),
            fragment="keeper-push-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=_demo_loop_error_code(exc),
            fragment="keeper-push-check-control",
        )


@router.post(
    "/sessions/{session_id}/keeper/clue-share-requests/{clue_share_request_action_id}/decision",
    response_class=HTMLResponse,
)
async def web_app_keeper_clue_share_decision(
    session_id: str,
    clue_share_request_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        decision = service.decide_investigator_clue_share(
            session_id,
            KeeperClueShareDecisionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                decision=_normalize_form_text(form.get("decision")) or "",
                keeper_note=_normalize_form_text(form.get("keeper_note")),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
            clue_share_request_action_id=clue_share_request_action_id,
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result=(
                "clue-share-approved"
                if decision.decision.value == "approve"
                else "clue-share-rejected"
            ),
            fragment="keeper-clue-share-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=_demo_loop_error_code(exc),
            fragment="keeper-clue-share-control",
        )


@router.post(
    "/sessions/{session_id}/keeper/push-check-authorizations/{authorization_action_id}/cancel",
    response_class=HTMLResponse,
)
async def web_app_keeper_push_check_authorization_cancel(
    session_id: str,
    authorization_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        service.cancel_investigator_pushed_check_authorization(
            session_id,
            KeeperPushCheckAuthorizationCancelRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
            push_authorization_action_id=authorization_action_id,
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            result="push-check-cancelled",
            fragment="keeper-push-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/keeper",
            error=_demo_loop_error_code(exc),
            fragment="keeper-push-check-control",
        )


@router.post("/sessions/{session_id}/keeper/combat/start", response_class=HTMLResponse)
async def web_app_keeper_combat_start(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.start_combat_context(
            session_id,
            StartCombatContextRequest(
                operator_id=form.get("operator_id", ""),
                starting_actor_id=_normalize_form_text(form.get("starting_actor_id")),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "combat_start", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/combat/advance", response_class=HTMLResponse)
async def web_app_keeper_combat_advance(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(operator_id=form.get("operator_id", "")),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "combat_advance", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/combat/end", response_class=HTMLResponse)
async def web_app_keeper_combat_end(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.end_combat_context(
            session_id,
            EndCombatContextRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                end_reason=CombatEndReason(
                    _normalize_form_text(form.get("end_reason")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "combat_end", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/chase/start", response_class=HTMLResponse)
async def web_app_keeper_chase_start(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        quarry_id = _normalize_form_text(form.get("quarry_id")) or ""
        pursuer_actor_ids = [
            participant.actor_id
            for participant in session.participants
            if participant.kind.value == "human" and participant.actor_id != quarry_id
        ]
        response = service.start_chase_context(
            session_id,
            StartChaseRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                quarry_id=quarry_id,
                quarry_movement_rate=form.get("quarry_movement_rate") or "",
                pursuer_actor_ids=pursuer_actor_ids,
                starting_lead=form.get("starting_lead") or "",
                escape_threshold=form.get("escape_threshold") or "",
                difficulty=_normalize_form_text(form.get("difficulty")) or "regular",
                obstacle_label=_normalize_form_text(form.get("obstacle_label")) or "",
                max_rounds=form.get("max_rounds") or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "chase_start", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/chase/decision", response_class=HTMLResponse)
async def web_app_keeper_chase_decision(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                decision=KeeperChaseDecision(
                    _normalize_form_text(form.get("decision")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "chase_decision",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/wounds/{actor_id}/resolve", response_class=HTMLResponse)
async def web_app_keeper_wound_resolution(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.resolve_keeper_wound_status(
            session_id,
            actor_id,
            KeeperWoundResolutionRequest(
                operator_id=form.get("operator_id", ""),
                resolution=_normalize_form_text(form.get("resolution")) or "",
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "wound_resolution", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/wounds/{actor_id}/recover", response_class=HTMLResponse)
async def web_app_keeper_wound_recovery(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.record_keeper_wound_recovery(
            session_id,
            actor_id,
            KeeperWoundRecoveryRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                elapsed_days=int(form.get("elapsed_days") or 0),
                rest_quality=_normalize_form_text(form.get("rest_quality")) or "standard",
                medical_caregiver_actor_id=(
                    _normalize_form_text(form.get("medical_caregiver_actor_id")) or None
                ),
                elapsed_interval_confirmed=(
                    _normalize_form_text(form.get("elapsed_interval_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={"kind": "wound_recovery", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/magic-points/{actor_id}/recover",
    response_class=HTMLResponse,
)
async def web_app_keeper_magic_point_recovery(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.record_keeper_magic_point_recovery(
            session_id,
            actor_id,
            KeeperMagicPointRecoveryRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                elapsed_hours=int(form.get("elapsed_hours") or 0),
                elapsed_interval_confirmed=(
                    _normalize_form_text(form.get("elapsed_interval_confirmed")) == "true"
                ),
                use_world_clock=(
                    _normalize_form_text(form.get("use_world_clock")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "magic_point_recovery",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/world-time/initialize",
    response_class=HTMLResponse,
)
async def web_app_keeper_world_time_initialize(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.initialize_keeper_world_time(
            session_id,
            KeeperWorldTimeInitializeRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                game_day=int(form.get("game_day") or 0),
                hour=int(form.get("hour") or 0),
                minute=int(form.get("minute") or 0),
                reason=_normalize_form_text(form.get("reason")) or "",
                time_position_confirmed=(
                    _normalize_form_text(form.get("time_position_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "world_time_initialized",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/world-time/advance",
    response_class=HTMLResponse,
)
async def web_app_keeper_world_time_advance(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        elapsed_minutes = (
            int(form.get("elapsed_hours") or 0) * 60
            + int(form.get("elapsed_minutes_remainder") or 0)
        )
        response = service.advance_keeper_world_time(
            session_id,
            KeeperWorldTimeAdvanceRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                elapsed_minutes=elapsed_minutes,
                reason=_normalize_form_text(form.get("reason")) or "",
                elapsed_interval_confirmed=(
                    _normalize_form_text(form.get("elapsed_interval_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "world_time_advanced",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/scene-transition",
    response_class=HTMLResponse,
)
async def web_app_keeper_scene_transition(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.transition_keeper_scene(
            session_id,
            KeeperSceneTransitionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                target_scene_id=_normalize_form_text(form.get("target_scene_id")) or "",
                reason=_normalize_form_text(form.get("reason")) or "",
                public_title=_normalize_form_text(form.get("public_title")) or None,
                public_summary=_normalize_form_text(form.get("public_summary")) or None,
                source_player_action_ids=(
                    _selected_player_turn_resolution_source_ids(form)
                ),
                transition_confirmed=(
                    _normalize_form_text(form.get("transition_confirmed")) == "true"
                ),
                keeper_override_confirmed=(
                    _normalize_form_text(form.get("keeper_override_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=DEMO_LOOP_NOTICE_COPY["scene-transitioned"],
            action_result={
                "kind": "keeper_scene_transition",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/group-skill-check-resolution",
    response_class=HTMLResponse,
)
async def web_app_keeper_group_skill_check_resolution(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.resolve_keeper_group_skill_check(
            session_id,
            KeeperGroupSkillCheckResolutionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                rule_check_receipt_action_ids=(
                    _selected_group_skill_check_receipt_ids(form)
                ),
                resolution_mode=GroupSkillCheckResolutionMode(
                    _normalize_form_text(form.get("resolution_mode")) or ""
                ),
                objective_label=(
                    _normalize_form_text(form.get("objective_label")) or ""
                ),
                result_narration=(
                    _normalize_form_text(form.get("result_narration")) or ""
                ),
                resolution_confirmed=(
                    _normalize_form_text(form.get("resolution_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=DEMO_LOOP_NOTICE_COPY["group-skill-check-resolved"],
            action_result={
                "kind": "keeper_group_skill_check_resolution",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/narration",
    response_class=HTMLResponse,
)
async def web_app_keeper_narration(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.record_keeper_narration(
            session_id,
            KeeperNarrationRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                narration_text=_normalize_form_text(form.get("narration_text")) or "",
                visibility_scope=(
                    _normalize_form_text(form.get("visibility_scope")) or "public"
                ),
                recipient_actor_id=(
                    _normalize_form_text(form.get("recipient_actor_id")) or None
                ),
                source_player_action_ids=(
                    _selected_player_turn_resolution_source_ids(form)
                ),
                narration_confirmed=(
                    _normalize_form_text(form.get("narration_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=DEMO_LOOP_NOTICE_COPY["keeper-narration-recorded"],
            action_result={
                "kind": "keeper_narration",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/reveal/clues/{clue_id}",
    response_class=HTMLResponse,
)
async def web_app_keeper_reveal_clue(
    session_id: str,
    clue_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.reveal_keeper_clue(
            session_id,
            clue_id,
            KeeperClueRevealRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                reveal_confirmed=(
                    _normalize_form_text(form.get("reveal_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "keeper_clue_reveal",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/clues/{clue_id}/discovery-resolution",
    response_class=HTMLResponse,
)
async def web_app_keeper_resolve_clue_discovery(
    session_id: str,
    clue_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.resolve_keeper_clue_discovery(
            session_id,
            clue_id,
            KeeperClueDiscoveryResolutionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_player_action_id=(
                    _normalize_form_text(form.get("source_player_action_id")) or ""
                ),
                rule_check_receipt_action_id=(
                    _normalize_form_text(form.get("rule_check_receipt_action_id"))
                    or ""
                ),
                outcome=_normalize_form_text(form.get("outcome")) or "",
                result_narration=(
                    _normalize_form_text(form.get("result_narration")) or ""
                ),
                resolution_confirmed=(
                    _normalize_form_text(form.get("resolution_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "keeper_clue_discovery",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/npcs/{npc_id}/state",
    response_class=HTMLResponse,
)
async def web_app_keeper_update_npc_state(
    session_id: str,
    npc_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.update_keeper_npc_state(
            session_id,
            npc_id,
            KeeperNpcStateRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                stance=_normalize_form_text(form.get("stance")) or "",
                known_to_investigators=(
                    _normalize_form_text(form.get("known_to_investigators"))
                    == "true"
                ),
                present_in_current_scene=(
                    _normalize_form_text(form.get("present_in_current_scene"))
                    == "true"
                ),
                public_note=_normalize_form_text(form.get("public_note")) or None,
                update_confirmed=(
                    _normalize_form_text(form.get("update_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "keeper_npc_state",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/npcs/{npc_id}/social-resolution",
    response_class=HTMLResponse,
)
async def web_app_keeper_resolve_npc_social_interaction(
    session_id: str,
    npc_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.resolve_keeper_npc_social_interaction(
            session_id,
            npc_id,
            KeeperNpcSocialResolutionRequest(
                operator_id=_normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_player_action_id=(
                    _normalize_form_text(form.get("source_player_action_id")) or ""
                ),
                rule_check_receipt_action_id=(
                    _normalize_form_text(form.get("rule_check_receipt_action_id"))
                    or ""
                ),
                outcome=_normalize_form_text(form.get("outcome")) or "",
                stance=_normalize_form_text(form.get("stance")) or "",
                public_response=(
                    _normalize_form_text(form.get("public_response")) or ""
                ),
                resolution_confirmed=(
                    _normalize_form_text(form.get("resolution_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "keeper_npc_social",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/chase/action",
    response_class=HTMLResponse,
)
async def web_app_investigator_chase_action(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id=viewer_id,
                skill_name=_normalize_form_text(form.get("skill_name")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "chase_action",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/development/skill",
    response_class=HTMLResponse,
)
async def web_app_investigator_skill_development(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.perform_investigator_skill_development(
            session_id,
            InvestigatorSkillDevelopmentRequest(
                actor_id=viewer_id,
                skill_name=_normalize_form_text(form.get("skill_name")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "skill_development",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/development/luck",
    response_class=HTMLResponse,
)
async def web_app_investigator_luck_recovery(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        response = service.perform_investigator_luck_recovery(
            session_id,
            InvestigatorLuckRecoveryRequest(
                actor_id=viewer_id,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "luck_recovery",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/skill-check", response_class=HTMLResponse)
async def web_app_investigator_skill_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    demo_session = False
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        demo_session = session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
        expected_state_version, source_player_action_id = (
            _guard_player_turn_rule_check_write(
                request=request,
                session=session,
                actor_id=viewer_id,
                expected_state_version=form.get("expected_state_version"),
                expected_demo_round_token=form.get("expected_demo_round_token"),
                expected_player_turn_token=form.get("expected_player_turn_token"),
            )
        )
        bonus_dice, penalty_dice = _parse_investigator_dice_modifier(
            _normalize_form_text(form.get("dice_modifier")) or "normal"
        )
        response = service.perform_investigator_skill_check(
            session_id,
            InvestigatorSkillCheckRequest(
                actor_id=viewer_id,
                skill_name=_normalize_form_text(form.get("skill_name")) or "",
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                pushed=False,
                expected_state_version=expected_state_version,
                source_player_action_id=source_player_action_id,
            ),
        )
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/investigator/{viewer_id}",
                result="rule-check-recorded",
                fragment="investigator-turn-status",
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={"kind": "skill_check", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/investigator/{viewer_id}",
                error=_demo_loop_error_code(exc),
                fragment="investigator-action-tools",
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/attribute-check", response_class=HTMLResponse)
async def web_app_investigator_attribute_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    demo_session = False
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        demo_session = session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
        expected_state_version, source_player_action_id = (
            _guard_player_turn_rule_check_write(
                request=request,
                session=session,
                actor_id=viewer_id,
                expected_state_version=form.get("expected_state_version"),
                expected_demo_round_token=form.get("expected_demo_round_token"),
                expected_player_turn_token=form.get("expected_player_turn_token"),
            )
        )
        bonus_dice, penalty_dice = _parse_investigator_dice_modifier(
            _normalize_form_text(form.get("dice_modifier")) or "normal"
        )
        response = service.perform_investigator_attribute_check(
            session_id,
            InvestigatorAttributeCheckRequest(
                actor_id=viewer_id,
                attribute_name=_normalize_form_text(form.get("attribute_name")) or "",
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                pushed=False,
                expected_state_version=expected_state_version,
                source_player_action_id=source_player_action_id,
            ),
        )
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/investigator/{viewer_id}",
                result="rule-check-recorded",
                fragment="investigator-turn-status",
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={"kind": "attribute_check", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        if demo_session:
            return _demo_loop_redirect(
                f"/app/sessions/{session_id}/investigator/{viewer_id}",
                error=_demo_loop_error_code(exc),
                fragment="investigator-action-tools",
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/luck-spends",
    response_class=HTMLResponse,
)
async def web_app_investigator_luck_spend(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        expected_state_version = _parse_optional_state_version(
            form.get("expected_state_version")
        )
        if expected_state_version is None:
            raise ValueError("luck_spend_state_conflict")
        service.spend_investigator_luck(
            session_id,
            InvestigatorLuckSpendRequest(
                actor_id=viewer_id,
                rule_check_receipt_action_id=(
                    _normalize_form_text(
                        form.get("rule_check_receipt_action_id")
                    )
                    or ""
                ),
                expected_state_version=expected_state_version,
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="luck-spent",
            fragment="investigator-luck-spend-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            error=_demo_loop_error_code(exc),
            fragment="investigator-luck-spend-control",
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/push-check-requests",
    response_class=HTMLResponse,
)
async def web_app_investigator_push_check_request(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        service.request_investigator_pushed_check(
            session_id,
            InvestigatorPushCheckRequest(
                actor_id=viewer_id,
                rule_check_receipt_action_id=(
                    _normalize_form_text(
                        form.get("rule_check_receipt_action_id")
                    )
                    or ""
                ),
                justification=_normalize_form_text(form.get("justification")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="push-check-requested",
            fragment="investigator-push-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            error=_demo_loop_error_code(exc),
            fragment="investigator-push-check-control",
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/clue-share-requests",
    response_class=HTMLResponse,
)
async def web_app_investigator_clue_share_request(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    target_actor_ids = [
        key.removeprefix("share_target__")
        for key, value in form.items()
        if key.startswith("share_target__")
        and _normalize_form_text(value) in {"true", "on", "1"}
    ]
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        _guard_fog_harbor_demo_write(
            request=request,
            session=session,
            expected_state_version=form.get("expected_state_version"),
        )
        service.request_investigator_clue_share(
            session_id,
            InvestigatorClueShareRequest(
                actor_id=viewer_id,
                clue_id=_normalize_form_text(form.get("clue_id")) or "",
                target_actor_ids=target_actor_ids,
                share_note=_normalize_form_text(form.get("share_note")),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="clue-share-requested",
            fragment="investigator-clue-share-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            error=_demo_loop_error_code(exc),
            fragment="investigator-clue-share-control",
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/push-check-authorizations/{authorization_action_id}/execute",
    response_class=HTMLResponse,
)
async def web_app_investigator_push_check_execute(
    session_id: str,
    viewer_id: str,
    authorization_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        if session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID:
            require_isolated_demo_database(
                str(request.app.state.settings.db_url),
                project_root=Path(__file__).resolve().parents[4],
            )
        service.perform_investigator_pushed_check(
            session_id,
            InvestigatorPushedCheckExecutionRequest(
                actor_id=viewer_id,
                push_authorization_action_id=authorization_action_id,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="push-check-resolved",
            fragment="investigator-push-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            error=_demo_loop_error_code(exc),
            fragment="investigator-push-check-control",
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/san-check", response_class=HTMLResponse)
async def web_app_investigator_san_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        if session.scenario.scenario_id == FOG_HARBOR_SCENARIO_ID:
            require_isolated_demo_database(
                str(request.app.state.settings.db_url),
                project_root=Path(__file__).resolve().parents[4],
            )
        service.perform_investigator_san_check(
            session_id,
            InvestigatorSanCheckRequest(
                actor_id=viewer_id,
                san_check_prompt_action_id=(
                    _normalize_form_text(form.get("san_check_prompt_action_id")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="san-check-resolved",
            fragment="investigator-action-tools",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _demo_loop_redirect(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            error=_demo_loop_error_code(exc),
            fragment="investigator-action-tools",
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/melee-attack", response_class=HTMLResponse)
async def web_app_investigator_melee_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.perform_investigator_melee_attack(
            session_id,
            InvestigatorMeleeAttackRequest(
                actor_id=viewer_id,
                target_actor_id=_normalize_form_text(form.get("melee_target_actor_id")) or "",
                attack_label=_normalize_form_text(form.get("attack_label")) or "",
                attack_target_value=_normalize_form_text(form.get("attack_target_value")) or "",
                defense_mode=_normalize_form_text(form.get("defense_mode")) or "dodge",
                defense_label=_normalize_form_text(form.get("defense_label")) or "",
                defense_target_value=_normalize_form_text(form.get("defense_target_value")) or "",
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={"kind": "melee_attack", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/ranged-attack", response_class=HTMLResponse)
async def web_app_investigator_ranged_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        bonus_dice, penalty_dice, modifier_label = _parse_investigator_ranged_attack_modifier(
            _normalize_form_text(form.get("ranged_attack_modifier")) or "normal"
        )
        response = service.perform_investigator_ranged_attack(
            session_id,
            InvestigatorRangedAttackRequest(
                actor_id=viewer_id,
                target_actor_id=_normalize_form_text(form.get("ranged_target_actor_id")) or "",
                attack_label=_normalize_form_text(form.get("ranged_attack_label")) or "",
                attack_target_value=_normalize_form_text(form.get("ranged_attack_target_value")) or "",
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                modifier_label=modifier_label,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={"kind": "ranged_attack", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/damage-resolution", response_class=HTMLResponse)
async def web_app_investigator_damage_resolution(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.resolve_investigator_damage(
            session_id,
            InvestigatorDamageResolutionRequest(
                actor_id=viewer_id,
                target_actor_id=_normalize_form_text(form.get("damage_target_actor_id")) or "",
                damage_expression=_normalize_form_text(form.get("damage_expression")) or "",
                damage_bonus_expression=_normalize_form_text(form.get("damage_bonus_expression")),
                armor_value=_normalize_form_text(form.get("armor_value")) or "0",
                skip_hit_location=_normalize_form_text(form.get("skip_hit_location")) == "true",
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={"kind": "damage_resolution", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/first-aid", response_class=HTMLResponse)
async def web_app_investigator_first_aid(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    try:
        response = service.perform_investigator_first_aid(
            session_id,
            InvestigatorFirstAidRequest(
                actor_id=viewer_id,
                target_actor_id=_normalize_form_text(form.get("first_aid_target_actor_id")) or "",
                skill_name=_normalize_form_text(form.get("first_aid_skill_name")) or "",
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={"kind": "first_aid", "payload": response.model_dump(mode="json")},
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/knowledge", response_class=HTMLResponse)
def web_app_knowledge_index(
    session_id: str | None = None,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
    session_service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    session_snapshot: dict[str, Any] | None = None
    if session_id:
        try:
            session_snapshot = session_service.snapshot_session(session_id)
        except LookupError:
            session_snapshot = None
    return _render_knowledge_index_page(
        sources=[source.model_dump(mode="json") for source in knowledge_service.list_sources()],
        session_id=session_id,
        session_snapshot=session_snapshot,
    )


@router.get("/knowledge/{source_id}", response_class=HTMLResponse)
def web_app_knowledge_detail(
    source_id: str,
    session_id: str | None = None,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    return _render_app_knowledge_detail_from_service(
        knowledge_service=knowledge_service,
        source_id=source_id,
        local_llm_service=local_llm_service,
        session_id=session_id,
    )


@router.post(
    "/knowledge/{source_id}/import-character-sheet",
    response_class=HTMLResponse,
)
async def web_app_import_character_sheet(
    source_id: str,
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    session_id = _normalize_form_text(form.get("session_id"))
    try:
        result = knowledge_service.import_character_sheet(
            CharacterSheetImportRequest(source_id=source_id)
        )
        extraction = result.extraction
        review_suffix = (
            "；已标记为待 Keeper 人工复核"
            if result.review.manual_review_required
            else ""
        )
        return _render_app_knowledge_detail_from_service(
            knowledge_service=knowledge_service,
            source_id=source_id,
            local_llm_service=local_llm_service,
            session_id=session_id,
            notice=(
                f"已提取 {extraction.investigator_name} 的人物卡，"
                f"识别 {len(extraction.skills)} 项技能{review_suffix}。"
            ),
        )
    except (ValidationError, LookupError, ValueError) as exc:
        return _render_app_knowledge_detail_from_service(
            knowledge_service=knowledge_service,
            source_id=source_id,
            local_llm_service=local_llm_service,
            session_id=session_id,
            detail=extract_error_detail(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/knowledge/{source_id}/assistant", response_class=HTMLResponse)
async def web_app_knowledge_assistant(
    source_id: str,
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    session_id = _normalize_form_text(form.get("session_id"))
    working_note_value = _normalize_form_text(form.get("working_note")) or ""
    selected_task, task_label = _assistant_task_selection(
        KNOWLEDGE_ASSISTANT_TASKS,
        _normalize_form_text(form.get("assistant_task")),
    )
    try:
        source, preview_chunks = knowledge_service.get_source_preview(source_id, limit=4)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Knowledge Detail",
            title="资料不存在",
            summary="当前无法加载知识资料详情。",
            actions=[("返回 Knowledge", "/app/knowledge", "ghost")],
        )
        sidebar_snapshot = {"session_id": session_id} if session_id else None
        return render_web_app_shell(
            title=f"Knowledge {source_id} Missing",
            sidebar_html=_render_sidebar(active_section="knowledge", session_snapshot=sidebar_snapshot),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    assistant_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="knowledge_detail",
        task_key=selected_task,
        task_label=task_label,
        context=_build_knowledge_assistant_context(
            source=source.model_dump(mode="json"),
            preview_chunks=[chunk.model_dump(mode="json") for chunk in preview_chunks],
        ),
    )
    return _render_knowledge_detail_page(
        source_id=source_id,
        source=source.model_dump(mode="json"),
        preview_chunks=[chunk.model_dump(mode="json") for chunk in preview_chunks],
        session_id=session_id,
        working_note_value=working_note_value,
        assistant_result=assistant_result,
        assistant_scope=_knowledge_source_scope_metadata(source.model_dump(mode="json")),
        selected_assistant_task=selected_task,
    )


@router.post("/knowledge/{source_id}/working-note", response_class=HTMLResponse)
async def web_app_knowledge_working_note(
    source_id: str,
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    session_id = _normalize_form_text(form.get("session_id"))
    working_note_value = _normalize_form_text(form.get("working_note")) or ""
    notice = (
        "当前页工作备注已人工确认；仅保留在当前返回页，不会写入 knowledge 主状态。"
        if working_note_value
        else "当前页工作备注已清空；不会写入 knowledge 主状态。"
    )
    completion_notice = (
        "当前页工作备注已人工提交，本轮 assistant 半手动链已结束。"
        if working_note_value
        else "当前页工作备注已清空，当前页已恢复默认状态。"
    )
    return _render_app_knowledge_detail_from_service(
        knowledge_service=knowledge_service,
        source_id=source_id,
        local_llm_service=local_llm_service,
        session_id=session_id,
        notice=notice,
        working_note_value=working_note_value,
        working_note_completion_notice=completion_notice,
    )


@router.get("/sessions/{session_id}/recap", response_class=HTMLResponse)
def web_app_recap(
    session_id: str,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    return _render_app_recap_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
    )


@router.post("/sessions/{session_id}/recap/assistant", response_class=HTMLResponse)
async def web_app_recap_assistant(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await _read_form_payload(request)
    selected_task, task_label = _assistant_task_selection(
        RECAP_ASSISTANT_TASKS,
        _normalize_form_text(form.get("assistant_task")),
    )
    try:
        session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        body = _detail_block(extract_error_detail(exc)) + _page_head(
            eyebrow="Recap / Review",
            title="Recap 不可用",
            summary="当前无法加载 session recap。",
            actions=[("返回 Sessions", "/app/sessions", "ghost")],
        )
        return render_web_app_shell(
            title=f"Session {session_id} Recap Missing",
            sidebar_html=_render_sidebar(active_section="recap"),
            body_html=body,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    snapshot = session.model_dump(mode="json")
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
    ).model_dump(mode="json")
    compressed_context = _build_keeper_compressed_context_payload(
        service=service,
        context_pack=context_pack,
    )
    assistant_result = _generate_local_llm_assistant(
        local_llm_service=local_llm_service,
        workspace_key="session_recap",
        task_key=selected_task,
        task_label=task_label,
        context=_build_recap_assistant_context(
            snapshot=snapshot,
            context_pack=context_pack,
            compressed_context=compressed_context,
        ),
    )
    return _render_recap_page(
        session_id=session_id,
        snapshot=snapshot,
        context_pack=context_pack,
        compressed_context=compressed_context,
        assistant_result=assistant_result,
        selected_assistant_task=selected_task,
    )
