from __future__ import annotations

import re
from datetime import datetime, timezone
from html import escape as html_escape
from random import randint
from typing import Any, Callable
from uuid import uuid4

from pydantic import ValidationError

from coc_runner.domain.canonical_state import (
    CanonicalSceneGateSource,
    CanonicalSceneGateStatus,
    CanonicalSceneStatus,
    NpcRuntimeState,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.chase import (
    ChaseOutcomeCandidate,
    ChaseStatus,
    apply_chase_gap_delta,
    resolve_chase_gap_delta,
)
from coc_runner.domain.combat import (
    COC7_COMBAT_RULE_REFERENCE,
    COC7_COMBAT_SHEET_REFERENCE,
    CombatActorKind,
    CombatEndReason,
    CombatStatus,
    NpcCombatStatus,
    resolve_investigator_combat_skill_value,
)
from coc_runner.domain.character_state_adjustment import (
    CHARACTER_STATE_ADJUSTMENT_HOUSE_RULE_REFERENCE,
    COC7_CHARACTER_STATE_RULE_REFERENCE,
    COC7_CHARACTER_STATE_SHEET_REFERENCE,
    CharacterStateAdjustmentPlan,
    CharacterStateAdjustmentValidationError,
    KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE,
    MANAGED_WOUND_STATE_FIELDS,
    plan_character_state_adjustment,
)
from coc_runner.domain.dice import (
    AttackDefenseMode,
    AttackResolution,
    HitLocation,
    OpposedCheckResolution,
    RollOutcome,
    compute_damage_bonus_expression,
    evaluate_d100_roll,
    evaluate_heavy_wound,
    evaluate_melee_attack_resolution,
    evaluate_opposed_rolls,
    evaluate_wound_aftermath,
    evaluate_ranged_attack_resolution,
    roll_hit_location,
    roll_d100,
    roll_damage_expression,
)
from coc_runner.domain.development import (
    COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
    COC7_DEVELOPMENT_RULE_REFERENCE,
    COC7_LUCK_RECOVERY_RULE_REFERENCE,
    cthulhu_mythos_skill_value,
    resolve_luck_recovery,
    resolve_skill_development,
    resolve_skill_mastery_sanity,
    skill_development_mark_eligibility,
    skill_mastery_sanity_award_required,
)
from coc_runner.domain.investigator_finances import (
    COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
    InvestigatorFinancialEra,
    InvestigatorFinancialProfile,
    calculate_investigator_financial_profile,
    format_usd_cents,
    resolve_keeper_supervised_purchase,
)
from coc_runner.domain.inventory_adjustment import (
    COC7_INVENTORY_SHEET_REFERENCE,
    INVENTORY_ADJUSTMENT_HOUSE_RULE_REFERENCE,
    KEEPER_INVENTORY_ADJUSTMENT_ACTION_TYPE,
    InventoryAdjustmentOperation,
    InventoryAdjustmentPlan,
    InventoryAdjustmentValidationError,
    plan_inventory_adjustment,
)
from coc_runner.domain.magic_point_recovery import (
    MAGIC_POINT_RECOVERY_RULE_REFERENCE,
    MAGIC_POINT_RECOVERY_SHEET_REFERENCE,
    resolve_magic_point_recovery,
)
from coc_runner.domain.world_time import (
    MINUTES_PER_HOUR,
    format_elapsed_minutes,
    format_world_time,
    resolve_world_time_advance,
    validate_world_time_position,
)
from coc_runner.domain.models import (
    ActiveSceneObjective,
    ActionEffects,
    ActorType,
    CharacterImportFieldSource,
    CharacterImportSyncPolicy,
    CharacterImportSyncReport,
    ClearSanAftermathRequest,
    ApplyCharacterImportRequest,
    ApplyCharacterImportResponse,
    AppliedEffectRecord,
    AuthoritativeAction,
    AuthoritativeActionSource,
    AuditActionType,
    AuditLogEntry,
    BeatCondition,
    BehaviorPrecedent,
    CharacterAttributes,
    CharacterStatEffect,
    ChaseActionRecord,
    ChaseContext,
    ChasePursuerState,
    CombatContext,
    CombatTurnEntry,
    CombinedSkillCheckSkillResult,
    CombinedSkillDevelopmentMarkResult,
    DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE,
    DevelopmentPhaseResponse,
    DevelopmentPhaseStatus,
    ImportCharacterHookSeedRequest,
    ImportSceneHookSeedRequest,
    ImportTemplateCharacterHookRequest,
    ClueStateEffect,
    ClueProgressState,
    CreateCheckpointRequest,
    CreateCheckpointResponse,
    DeleteCheckpointResponse,
    DraftAction,
    EndCombatContextRequest,
    EndCombatContextResponse,
    EffectContractOrigin,
    EventType,
    FinancialEffect,
    GroupSkillCheckParticipantResult,
    InventoryEffect,
    InvestigatorDamageResolutionRequest,
    InvestigatorDamageResolutionResponse,
    InvestigatorChaseActionRequest,
    InvestigatorChaseActionResponse,
    AdvanceCombatTurnRequest,
    AdvanceCombatTurnResponse,
    InvestigatorAttributeCheckRequest,
    InvestigatorAttributeCheckResponse,
    InvestigatorCombinedSkillCheckRequest,
    InvestigatorCombinedSkillCheckResponse,
    InvestigatorFirstAidRequest,
    InvestigatorFirstAidResponse,
    HitLocationStatus,
    InvestigatorMeleeAttackRequest,
    InvestigatorMeleeAttackResponse,
    InvestigatorNpcDefenseRequest,
    InvestigatorNpcDefenseResponse,
    InvestigatorNpcMeleeAttackRequest,
    InvestigatorNpcMeleeAttackResponse,
    InvestigatorLuckSpendRequest,
    InvestigatorLuckSpendResponse,
    InvestigatorLuckRecoveryRequest,
    InvestigatorLuckRecoveryResponse,
    InvestigatorOpposedCheckRequest,
    InvestigatorOpposedCheckResponse,
    InvestigatorPromptedOpposedCheckRequest,
    InvestigatorPromptedOpposedCheckResponse,
    InvestigatorPushCheckRequest,
    InvestigatorPushCheckRequestResponse,
    InvestigatorClueShareRequest,
    InvestigatorClueShareRequestResponse,
    InvestigatorPushedCheckExecutionRequest,
    InvestigatorPushedCheckExecutionResponse,
    InvestigatorRangedAttackRequest,
    InvestigatorRangedAttackResponse,
    InvestigatorSanCheckRequest,
    InvestigatorSanCheckResponse,
    InvestigatorSkillCheckRequest,
    InvestigatorSkillCheckResponse,
    InvestigatorSkillDevelopmentRequest,
    InvestigatorSkillDevelopmentResponse,
    InvestigatorDevelopmentPhase,
    InvestigatorPurchaseRecord,
    InvestigatorView,
    ImportCheckpointResponse,
    KPDraftRequest,
    KeeperClueDiscoveryResolutionRequest,
    KeeperClueDiscoveryResolutionResponse,
    KeeperCharacterStateAdjustmentRequest,
    KeeperCharacterStateAdjustmentResponse,
    KeeperCharacterStateSnapshot,
    KeeperInventoryAdjustmentRequest,
    KeeperInventoryAdjustmentResponse,
    KeeperInventorySnapshot,
    KeeperScenarioResolutionRequest,
    KeeperScenarioResolutionResponse,
    KeeperCombinedSkillCheckPromptCancelRequest,
    KeeperCombinedSkillCheckPromptCancelResponse,
    KeeperCombinedSkillCheckPromptRequest,
    KeeperCombinedSkillCheckPromptResponse,
    KeeperOpposedCheckPromptCancelRequest,
    KeeperOpposedCheckPromptCancelResponse,
    KeeperOpposedCheckPromptRequest,
    KeeperOpposedCheckPromptResponse,
    KeeperClueRevealRequest,
    KeeperGroupSkillCheckResolutionRequest,
    KeeperGroupSkillCheckResolutionResponse,
    KeeperLiveControlRequest,
    KeeperMagicPointRecoveryRequest,
    KeeperMagicPointRecoveryResponse,
    KeeperNarrationRequest,
    KeeperNpcStateRequest,
    KeeperNpcStateResponse,
    KeeperNpcAttackDeclarationRequest,
    KeeperNpcAttackDeclarationResponse,
    KeeperNpcSocialResolutionRequest,
    KeeperNpcSocialResolutionResponse,
    KeeperSceneTransitionRequest,
    KeeperSceneTransitionResponse,
    KeeperWorldTimeAdvanceRequest,
    KeeperWorldTimeInitializeRequest,
    KeeperWorldTimeResponse,
    KeeperPurchaseRequest,
    KeeperPurchaseResponse,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    KeeperChaseDecisionResponse,
    KeeperPushCheckDecision,
    KeeperPushCheckDecisionRequest,
    KeeperPushCheckDecisionResponse,
    KeeperClueShareDecision,
    KeeperClueShareDecisionRequest,
    KeeperClueShareDecisionResponse,
    KeeperPushCheckAuthorizationCancelRequest,
    KeeperPushCheckAuthorizationCancelResponse,
    KeeperSanCheckPromptCancelRequest,
    KeeperSanCheckPromptCancelResponse,
    KeeperSanCheckPromptRequest,
    KeeperSanCheckPromptResponse,
    KeeperWoundResolution,
    KeeperWoundRecoveryRequest,
    KeeperWoundRecoveryResponse,
    KeeperWoundResolutionRequest,
    KeeperWoundResolutionResponse,
    KeeperLiveControlResponse,
    CloseDevelopmentPhaseRequest,
    ListCheckpointsResponse,
    KeeperPromptPriority,
    KeeperWorkflowState,
    KeeperContextPack,
    KeeperCompressedContext,
    KeeperContextPackCombatSummary,
    KeeperContextPackIdentity,
    KeeperPromptStatus,
    KEEPER_COMBINED_SKILL_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_COMBINED_SKILL_CHECK_PROMPT_CANCEL_ACTION_TYPE,
    KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_OPPOSED_CHECK_PROMPT_CANCEL_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
    KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE,
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
    INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
    KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
    LanguagePreference,
    MagicPointRecoveryRecord,
    ManualActionRequest,
    NpcStateEffect,
    CompletedObjectiveRecord,
    ObjectiveOrigin,
    ParticipantKind,
    PlayerActionRequest,
    PlayerActionResponse,
    ReviewDecision,
    ReviewDecisionType,
    ReviewDraftRequest,
    ReviewDraftResponse,
    ReviewStatus,
    ReviewedAction,
    RiskLevel,
    SanAftermathSuggestion,
    QueuedKPPrompt,
    RuleGroundingSummary,
    RollbackRequest,
    RollbackResponse,
    RestoreCheckpointRequest,
    RestoreCheckpointResponse,
    ScenarioBeat,
    ScenarioBeatStatus,
    ScenarioBeatTransitionRecord,
    ScenarioBeatTransitionType,
    ScenarioClue,
    ScenarioNPC,
    ScenarioNpcCombatProfile,
    ScenarioScene,
    ScenarioScaffold,
    ScenarioProgressState,
    ScenarioResolutionRecord,
    SceneState,
    SceneTransitionEffect,
    SessionEvent,
    SessionCharacterState,
    SessionInvestigatorFinancialState,
    SessionCheckpoint,
    SessionCheckpointExportPayload,
    SessionCheckpointSummary,
    SessionImportResponse,
    SessionImportWarning,
    SessionParticipant,
    SessionStatus,
    SessionStartRequest,
    SessionStartResponse,
    SessionState,
    PendingDamageContext,
    PendingNpcAttack,
    OpenDevelopmentPhaseRequest,
    SeedSuggestionHookRequest,
    SuggestionHookMaterial,
    StartCombatContextRequest,
    StartCombatContextResponse,
    StartChaseRequest,
    StartChaseResponse,
    StatusEffect,
    UpsertSuggestionHookRequest,
    UpdateKeeperPromptRequest,
    UpdateSessionLifecycleRequest,
    UpdateKeeperPromptResponse,
    UpdateCheckpointRequest,
    UpdateCheckpointResponse,
    VisibilityEffect,
    VisibilityEffectTarget,
    ViewerRole,
    VisibilityScope,
    WoundRecoveryRecord,
    SkillDevelopmentMark,
    SkillDevelopmentRecord,
    LuckRecoveryRecord,
)
from coc_runner.domain.recovery import (
    RecoveryRestQuality,
    WOUND_RECOVERY_RULE_REFERENCE,
    WOUND_RECOVERY_SHEET_REFERENCE,
    recovery_dice_expression_for_outcome,
    resolve_recovery_check_modifier,
    resolve_wound_recovery,
)
from coc_runner.application.template_card_import import (
    build_character_hook_seed_request_from_template_card,
    parse_coc7th_template_card_source,
)
from coc_runner.application.canonical_state_service import CanonicalStateService
from coc_runner.application.dice_execution import (
    DiceCheckKind,
    DiceExecutionBackend,
    DiceExecutionRequest,
    DiceExecutionResult,
    DiceExecutionUnavailableError,
    LocalDiceExecutionBackend,
    UnsupportedDiceCheckError,
)
from coc_runner.application.san_check_workflow import (
    pending_san_check_prompts,
    require_pending_san_check_prompt,
)
from coc_runner.application.san_aftermath_workflow import (
    build_san_aftermath_condition,
    require_active_san_aftermath_resolution,
)
from coc_runner.application.luck_spend_workflow import (
    require_luck_spend_opportunity,
)
from coc_runner.application.push_check_workflow import (
    has_open_push_check_workflow,
    pending_push_check_authorizations,
    pending_push_check_requests,
    require_pending_push_check_authorization,
    require_pending_push_check_request,
    require_pushable_rule_check_receipt,
    rule_check_receipt_by_id,
)
from coc_runner.application.player_turn_resolution import (
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
    KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
    KEEPER_NARRATION_ACTION_TYPE,
    KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
    KEEPER_SCENE_TRANSITION_ACTION_TYPE,
    inspect_player_turn,
)
from coc_runner.application.combined_skill_check_workflow import (
    pending_combined_skill_check_prompts,
    require_pending_combined_skill_check_prompt,
)
from coc_runner.application.opposed_check_workflow import (
    pending_opposed_check_prompts,
    require_pending_opposed_check_prompt,
)
from coc_runner.domain.group_skill_check import (
    COC7_GROUP_SKILL_CHECK_RULE_REFERENCE,
    COC7_GROUP_SKILL_CHECK_SHEET_REFERENCE,
    GROUP_SKILL_CHECK_HOUSE_RULE_REFERENCE,
    evaluate_group_skill_check,
)
from coc_runner.domain.combined_skill_check import (
    COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE,
    COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE,
    COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE,
    CombinedSkillCheckResolutionMode,
    combined_skill_check_target,
    evaluate_combined_skill_check,
)
from coc_runner.domain.opposed_check import (
    COC7_OPPOSED_CHECK_MODIFIER_RULE_REFERENCE,
    COC7_OPPOSED_CHECK_RULE_REFERENCE,
    COC7_OPPOSED_CHECK_SHEET_REFERENCE,
    OPPOSED_CHECK_HOUSE_RULE_REFERENCE,
    OpposedCheckReferenceKind,
)
from coc_runner.domain.clue_discovery import (
    CLUE_DISCOVERY_HOUSE_RULE_REFERENCE,
    COC7_CLUE_DISCOVERY_RULE_REFERENCE,
    COC7_CLUE_DISCOVERY_SHEET_REFERENCE,
    ClueDiscoveryOutcomeKind,
    clue_discovery_outcome_allowed,
)
from coc_runner.domain.npc_social import (
    COC7_NPC_SOCIAL_RULE_REFERENCE,
    COC7_NPC_SOCIAL_SHEET_REFERENCE,
    NPC_SOCIAL_HOUSE_RULE_REFERENCE,
    NpcSocialCheckMode,
    NpcSocialOutcomeKind,
    classify_npc_social_skill,
    npc_social_outcome_allowed,
)
from coc_runner.application.clue_share_workflow import (
    matching_pending_clue_share_request,
    require_pending_clue_share_request,
)
from coc_runner.application.scenario_resolution import (
    collect_scenario_resolution_runtime_blockers,
)
from coc_runner.domain.scenario_resolution import (
    KEEPER_SCENARIO_RESOLUTION_ACTION_TYPE,
    SCENARIO_RESOLUTION_HOUSE_RULE_REFERENCE,
    assess_scenario_conclusion,
    find_scenario_conclusion,
)
from coc_runner.application.session_projection_service import SessionProjectionService
from coc_runner.error_details import (
    build_character_import_error_detail,
    build_session_action_error_detail,
    build_structured_error_detail,
    shape_validation_error_items,
)
from coc_runner.domain.secrets import filter_session_for_viewer, normalize_keeper_prompt_for_keeper
from coc_runner.infrastructure.knowledge_repositories import KnowledgeRepository
from coc_runner.infrastructure.repositories import SessionRepository
from knowledge.retrieval import KnowledgeRetriever
from knowledge.schemas import (
    CharacterImportReview,
    CharacterSheetExtraction,
    KnowledgeSourceState,
    RuleQueryResult,
)
from knowledge.terminology import extract_term_matches, normalize_chinese_text


_SAN_LOSS_EXPRESSION_PATTERN = re.compile(r"^(?:(\d+)|(\d+)d(\d+))$")
_SERVER_MANAGED_PLAYER_ACTION_TYPES = frozenset(
    {
        DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
        DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
        DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
        DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
        DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE,
        INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
        INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
        KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
        KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
        KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE,
        KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
        KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE,
        KEEPER_COMBINED_SKILL_CHECK_PROMPT_ACTION_TYPE,
        KEEPER_COMBINED_SKILL_CHECK_PROMPT_CANCEL_ACTION_TYPE,
        KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE,
        KEEPER_OPPOSED_CHECK_PROMPT_CANCEL_ACTION_TYPE,
        KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
        KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
    }
)


def _roll_san_loss_value(expression: str) -> int:
    normalized = expression.strip().lower()
    match = _SAN_LOSS_EXPRESSION_PATTERN.fullmatch(normalized)
    if match is None:
        raise ValueError(f"invalid SAN loss expression: {expression}")
    static_value, dice_count, dice_sides = match.groups()
    if static_value is not None:
        return int(static_value)
    count = int(dice_count or "0")
    sides = int(dice_sides or "0")
    return sum(randint(1, sides) for _ in range(count))

class SessionService:
    DEFAULT_KEEPER_ID = "keeper-1"
    MAX_REVIEW_VERSION_DRIFT = 2
    MAX_STALE_AI_OVERRIDE_REASON_LENGTH = 300
    _ATTRIBUTE_CHECK_LABELS = {
        "strength": "力量",
        "constitution": "体质",
        "size": "体型",
        "dexterity": "敏捷",
        "appearance": "外貌",
        "intelligence": "智力",
        "power": "意志",
        "education": "教育",
    }
    _RULES_QUERY_FALLBACK_SIGNALS = (
        "检定",
        "判定",
        "技能",
        "属性",
        "规则",
        "骰",
        "成功",
        "失败",
        "困难",
        "极难",
        "对抗",
        "奖励骰",
        "惩罚骰",
        "理智",
        "疯狂",
        "伤害",
        "护甲",
        "攻击",
        "闪避",
        "战斗",
        "san",
        "hp",
        "d100",
    )

    _RISK_PRIORITY = {
        RiskLevel.LOW: 0,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.CRITICAL: 3,
    }
    _SERVER_RISK_MARKERS = {
        "death": ("death", RiskLevel.CRITICAL),
        "死亡": ("death", RiskLevel.CRITICAL),
        "permanent_injury": ("permanent_injury", RiskLevel.HIGH),
        "permanent injury": ("permanent_injury", RiskLevel.HIGH),
        "永久伤害": ("permanent_injury", RiskLevel.HIGH),
        "永久伤残": ("permanent_injury", RiskLevel.HIGH),
        "san collapse": ("san_collapse", RiskLevel.HIGH),
        "san_collapse": ("san_collapse", RiskLevel.HIGH),
        "理智崩溃": ("san_collapse", RiskLevel.HIGH),
        "major san loss": ("major_san_loss", RiskLevel.HIGH),
        "major_san_loss": ("major_san_loss", RiskLevel.HIGH),
        "大量理智损失": ("major_san_loss", RiskLevel.HIGH),
        "secret reveal": ("secret_reveal", RiskLevel.HIGH),
        "secret_reveal": ("secret_reveal", RiskLevel.HIGH),
        "揭露秘密": ("secret_reveal", RiskLevel.HIGH),
        "秘密暴露": ("secret_reveal", RiskLevel.HIGH),
        "ending": ("ending", RiskLevel.CRITICAL),
        "结局": ("ending", RiskLevel.CRITICAL),
        "结束": ("ending", RiskLevel.CRITICAL),
        "scene transition": ("scene_transition", RiskLevel.HIGH),
        "scene_transition": ("scene_transition", RiskLevel.HIGH),
        "场景切换": ("scene_transition", RiskLevel.HIGH),
    }
    _STATIC_IMPORT_FIELD_SCOPE = (
        "participant.display_name",
        "participant.character.name",
        "participant.character.occupation",
        "participant.character.age",
        "participant.character.attributes",
        "participant.character.skills",
        "participant.character.starting_luck",
        "participant.character.notes",
        "participant.imported_character_source_id",
        "character_state.core_stat_baseline",
        "character_state.skill_baseline",
        "character_state.import_source_id",
        "character_state.import_template_profile",
        "character_state.import_manual_review_required",
    )
    _SESSION_AUTHORITATIVE_FIELD_SCOPE = (
        "character_state.current_hit_points",
        "character_state.current_magic_points",
        "character_state.current_sanity",
        "character_state.current_luck",
        "character_state.financial_state",
        "character_state.inventory",
        "character_state.status_effects",
        "character_state.temporary_conditions",
        "character_state.clue_ids",
        "character_state.private_notes",
        "character_state.secret_state_refs",
    )

    def __init__(
        self,
        repository: SessionRepository,
        *,
        knowledge_repository: KnowledgeRepository | None = None,
        dice_execution_backend: DiceExecutionBackend | None = None,
        canonical_state_service: CanonicalStateService | None = None,
        session_projection_service: SessionProjectionService | None = None,
        default_language: LanguagePreference = LanguagePreference.ZH_CN,
        behavior_memory_limit: int = 5,
        development_die_roller: Callable[[int], int] | None = None,
    ) -> None:
        self.repository = repository
        self.knowledge_repository = knowledge_repository
        self.dice_execution_backend = dice_execution_backend
        self.canonical_state_service = canonical_state_service or CanonicalStateService()
        self.session_projection_service = session_projection_service or SessionProjectionService()
        self.default_language = default_language
        self.behavior_memory_limit = behavior_memory_limit
        self.development_die_roller = development_die_roller or (
            lambda sides: randint(1, sides)
        )

    def _resolve_dice_execution_backend(self) -> DiceExecutionBackend:
        if self.dice_execution_backend is not None:
            return self.dice_execution_backend
        return LocalDiceExecutionBackend(roller=roll_d100)

    def _execute_dice_check(
        self,
        *,
        session_id: str,
        actor_id: str,
        check_kind: DiceCheckKind,
        label: str,
        target_value: int,
        language: LanguagePreference,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
        pushed: bool = False,
        opposed_label: str | None = None,
        opposed_target_value: int | None = None,
        opposed_bonus_dice: int = 0,
        opposed_penalty_dice: int = 0,
    ) -> DiceExecutionResult:
        backend = self._resolve_dice_execution_backend()
        try:
            return backend.execute_check(
                DiceExecutionRequest(
                    session_id=session_id,
                    actor_id=actor_id,
                    check_kind=check_kind,
                    label=label,
                    target_value=target_value,
                    language_preference=language,
                    bonus_dice=bonus_dice,
                    penalty_dice=penalty_dice,
                    pushed=pushed,
                    opposed_label=opposed_label,
                    opposed_target_value=opposed_target_value,
                    opposed_bonus_dice=opposed_bonus_dice,
                    opposed_penalty_dice=opposed_penalty_dice,
                )
            )
        except (DiceExecutionUnavailableError, UnsupportedDiceCheckError) as exc:
            raise ValueError(self._message("dice_backend_unavailable", language)) from exc

    @classmethod
    def _attribute_check_label(cls, attribute_name: str) -> str:
        return cls._ATTRIBUTE_CHECK_LABELS.get(attribute_name, attribute_name)

    @staticmethod
    def _current_skill_scores(
        participant: SessionParticipant,
        character_state: SessionCharacterState | None,
    ) -> dict[str, int]:
        scores = {name: int(value) for name, value in participant.character.skills.items()}
        if character_state is not None:
            scores.update(
                {name: int(value) for name, value in character_state.skill_baseline.items()}
            )
        return scores

    def _roll_development_die(self, sides: int) -> int:
        value = int(self.development_die_roller(sides))
        if not 1 <= value <= sides:
            raise ValueError(f"development die result must be between 1 and {sides}")
        return value

    def _require_no_active_development_phase(
        self,
        session: SessionState,
        language: LanguagePreference,
    ) -> None:
        phase = session.active_development_phase
        if phase is not None and phase.status == DevelopmentPhaseStatus.OPEN:
            raise ValueError(self._message("development_phase_active", language))

    def _build_initial_scene_state(
        self,
        scenario: ScenarioScaffold,
        *,
        language: LanguagePreference,
    ) -> SceneState:
        if not scenario.scenes:
            return SceneState.model_validate(
                {
                    "title": self._message("opening_scene_title", language),
                    "summary": scenario.hook,
                    "phase": "setup",
                }
            )
        if scenario.start_scene_id is not None:
            start_scene = self._find_scenario_scene(
                scenario.scenes,
                scene_id=scenario.start_scene_id,
                scene_title=None,
            )
        else:
            start_scene = next((scene for scene in scenario.scenes if scene.revealed), scenario.scenes[0])
        return SceneState(
            scene_id=start_scene.scene_id,
            title=start_scene.title,
            summary=start_scene.summary,
            phase=start_scene.phase,
        )

    def _initialize_scenario_runtime_state(
        self,
        session: SessionState,
        *,
        current_time: datetime,
        language: LanguagePreference,
    ) -> None:
        for npc in session.scenario.npcs:
            session.progress_state.npc_attitudes.setdefault(npc.npc_id, npc.initial_attitude)
        if session.scenario.scenes:
            scene = self._find_scenario_scene(
                session.scenario.scenes,
                scene_id=session.current_scene.scene_id,
                scene_title=session.current_scene.title,
            )
            if scene is not None:
                self._reveal_scene_registry_entry(
                    session=session,
                    scene=scene,
                    source_action_id=None,
                    trigger_reason=self._message("scene_revealed_initial", language),
                    current_time=current_time,
                )
        self._sync_beat_statuses(session)
        if session.progress_state.current_beat is not None:
            current_beat = self._find_beat(session.scenario.beats, session.progress_state.current_beat)
            self._register_beat_objective(
                session=session,
                beat=current_beat,
                source_action_id=None,
                trigger_reason=self._message("beat_reason_current_selected", language),
            )

    def start_session(self, request: SessionStartRequest) -> SessionStartResponse:
        current_time = datetime.now(timezone.utc)
        session_language = self._resolve_language(request.language_preference)
        scenario = request.scenario.model_copy(
            update={"language_preference": request.scenario.language_preference or session_language}
        )
        if request.session_id is not None:
            existing = self.repository.get(request.session_id)
            if existing is not None:
                if not self._start_request_matches_existing_session(
                    request=request,
                    scenario=scenario,
                    existing=existing,
                    language=session_language,
                ):
                    raise ConflictError("session_start_idempotency_key_conflict")
                return self._build_idempotent_start_response(
                    existing,
                    language=session_language,
                )
        error_context = {
            "scenario_id": scenario.scenario_id,
            "participant_count": len(request.participants),
        }
        current_scene = self._build_initial_scene_state(
            scenario,
            language=session_language,
        )
        try:
            session = SessionState(
                **({"session_id": request.session_id} if request.session_id else {}),
                keeper_id=request.keeper_id or self.DEFAULT_KEEPER_ID,
                keeper_name=request.keeper_name,
                playtest_group=request.playtest_group,
                language_preference=session_language,
                allow_test_mode_self_review=request.allow_test_mode_self_review,
                scenario=scenario,
                current_scene=current_scene,
                participants=request.participants,
                character_states=self._build_initial_character_states(
                    request.participants,
                    current_time=current_time,
                ),
                progress_state=self._build_initial_progress_state(
                    scenario,
                    current_time=current_time,
                ),
                timeline=[
                    SessionEvent(
                        event_type=EventType.SESSION_STARTED,
                        actor_type=ActorType.SYSTEM,
                        visibility_scope=VisibilityScope.PUBLIC,
                        text=self._message("session_created_detail", session_language, title=scenario.title),
                        structured_payload={
                            "scenario_id": scenario.scenario_id,
                            "participant_count": len(request.participants),
                        },
                        language_preference=session_language,
                        created_at=current_time,
                    )
                ],
                created_at=current_time,
                updated_at=current_time,
            )
        except ValidationError as exc:
            raise ValueError(
                build_structured_error_detail(
                    code="session_start_invalid",
                    message=self._message("session_start_invalid", session_language),
                    scope="session_start_payload",
                    errors=shape_validation_error_items(exc.errors(include_input=False)),
                    **error_context,
                )
            ) from exc
        self._initialize_scenario_runtime_state(
            session,
            current_time=current_time,
            language=session_language,
        )
        self._initialize_imported_characters(
            session,
            current_time=current_time,
            language=session_language,
        )
        self._sync_beat_statuses(session)
        self.canonical_state_service.initialize_for_session(
            session=session,
            current_time=current_time,
        )
        try:
            self.repository.create(session, reason="session_started")
        except ConflictError:
            existing = (
                self.repository.get(request.session_id)
                if request.session_id is not None
                else None
            )
            if existing is None or not self._start_request_matches_existing_session(
                request=request,
                scenario=scenario,
                existing=existing,
                language=session_language,
            ):
                raise
            return self._build_idempotent_start_response(
                existing,
                language=session_language,
            )
        keeper_view = self._build_session_view(
            session,
            viewer_id=None,
            viewer_role=ViewerRole.KEEPER,
        )
        return SessionStartResponse(
            message=self._message("session_created", session_language),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=session_language,
            keeper_view=keeper_view,
        )

    def _start_request_matches_existing_session(
        self,
        *,
        request: SessionStartRequest,
        scenario: ScenarioScaffold,
        existing: SessionState,
        language: LanguagePreference,
    ) -> bool:
        return (
            existing.keeper_id == (request.keeper_id or self.DEFAULT_KEEPER_ID)
            and existing.keeper_name == request.keeper_name
            and existing.playtest_group == request.playtest_group
            and existing.language_preference == language
            and existing.allow_test_mode_self_review
            == request.allow_test_mode_self_review
            and self._session_start_scenario_fingerprint(existing.scenario)
            == self._session_start_scenario_fingerprint(scenario)
            and [
                self._session_start_participant_fingerprint(item)
                for item in existing.participants
            ]
            == [
                self._session_start_participant_fingerprint(item)
                for item in request.participants
            ]
        )

    @staticmethod
    def _session_start_scenario_fingerprint(
        scenario: ScenarioScaffold,
    ) -> dict[str, Any]:
        payload = scenario.model_dump(mode="json")
        for clue in payload["clues"]:
            clue.pop("last_updated_at", None)
        for beat in payload["beats"]:
            beat.pop("status", None)
        return payload

    @staticmethod
    def _session_start_participant_fingerprint(
        participant: SessionParticipant,
    ) -> dict[str, Any]:
        payload = participant.model_dump(mode="json")
        character = dict(payload["character"])
        # Character IDs are generated when callers omit them, so they are not
        # stable across an otherwise identical retried setup request.
        character.pop("id", None)
        payload["character"] = character
        return payload

    def _build_idempotent_start_response(
        self,
        session: SessionState,
        *,
        language: LanguagePreference,
    ) -> SessionStartResponse:
        return SessionStartResponse(
            message=(
                "该建局请求已经处理，继续使用现有会话。"
                if language == LanguagePreference.ZH_CN
                else "This setup request was already processed; continuing the existing session."
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=language,
            keeper_view=self._build_session_view(
                session,
                viewer_id=None,
                viewer_role=ViewerRole.KEEPER,
            ),
        )

    def get_session_view(
        self,
        session_id: str,
        *,
        viewer_id: str | None,
        viewer_role: ViewerRole,
        language_preference: LanguagePreference | None = None,
    ) -> InvestigatorView:
        error_language = self._resolve_language(language_preference)
        error_context = {
            "session_id": session_id,
            "viewer_id": viewer_id,
            "viewer_role": viewer_role.value,
        }
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_state_session_not_found",
                    message=message,
                    scope="session_state_session",
                    **error_context,
                )
            ) from exc
        try:
            self._validate_viewer(
                session,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
                language=error_language,
            )
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "viewer_id_required" if viewer_id is None else "viewer_not_participant",
                error_language,
                viewer_id=viewer_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="session_state_invalid",
                    message=message,
                    scope="session_state_request",
                    **error_context,
                )
            ) from exc
        return self._build_session_view(
            session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )

    def export_session(
        self,
        session_id: str,
        *,
        language_preference: LanguagePreference | None = None,
    ) -> dict[str, Any]:
        error_language = self._resolve_language(language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_export_session_not_found",
                    message=message,
                    scope="session_export_session",
                    session_id=session_id,
                )
            ) from exc
        keeper_view = self._build_session_view(
            session,
            viewer_id=None,
            viewer_role=ViewerRole.KEEPER,
        )
        return keeper_view.model_dump(mode="json")

    def snapshot_session(
        self,
        session_id: str,
        *,
        language_preference: LanguagePreference | None = None,
    ) -> dict[str, Any]:
        error_language = self._resolve_language(language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_snapshot_session_not_found",
                    message=message,
                    scope="session_snapshot_session",
                    session_id=session_id,
                )
            ) from exc
        return session.model_dump(mode="json")

    def list_sessions(self) -> list[SessionState]:
        return self.repository.list_sessions()

    def get_keeper_workspace(
        self,
        session_id: str,
        *,
        language_preference: LanguagePreference | None = None,
    ) -> tuple[
        SessionState,
        InvestigatorView,
        list[SessionCheckpointSummary],
        list[SessionImportWarning],
    ]:
        error_language = self._resolve_language(language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_state_session_not_found",
                    message=message,
                    scope="session_state_session",
                    session_id=session_id,
                    viewer_role=ViewerRole.KEEPER.value,
                )
            ) from exc
        keeper_view = self._build_session_view(
            session,
            viewer_id=None,
            viewer_role=ViewerRole.KEEPER,
        )
        checkpoints = self.repository.list_checkpoints(session.session_id)
        warnings = self._collect_import_warnings(session, language=error_language)
        return session, keeper_view, checkpoints, warnings

    def get_keeper_runtime_assistance(
        self,
        *,
        keeper_view: InvestigatorView,
    ) -> dict[str, list[dict[str, Any]]]:
        return {
            "rule_hints": self._collect_keeper_runtime_rule_hints(keeper_view),
            "knowledge_hints": self._collect_keeper_runtime_knowledge_hints(keeper_view),
        }

    def _build_session_view(
        self,
        session: SessionState,
        *,
        viewer_id: str | None,
        viewer_role: ViewerRole,
    ) -> InvestigatorView:
        self._ensure_session_canonical_state(session)
        return self.session_projection_service.build_view(
            session=session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )

    def _ensure_session_canonical_state(
        self,
        session: SessionState,
        *,
        current_time: datetime | None = None,
    ) -> None:
        self.canonical_state_service.synchronize_session_state(
            session=session,
            current_time=current_time or session.updated_at,
        )

    def get_keeper_san_aftermath_suggestions(
        self,
        *,
        session: SessionState,
    ) -> dict[str, list[dict[str, Any]]]:
        suggestions_by_prompt_id: dict[str, list[dict[str, Any]]] = {}
        for prompt in session.progress_state.queued_kp_prompts:
            if prompt.category != "san_aftermath":
                continue
            suggestions = self._build_san_aftermath_suggestions(
                session=session,
                prompt=prompt,
            )
            if suggestions:
                suggestions_by_prompt_id[prompt.prompt_id] = [
                    suggestion.model_dump(mode="json") for suggestion in suggestions
                ]
        return suggestions_by_prompt_id

    def build_keeper_context_pack(
        self,
        session_id: str,
        *,
        narrative_work_note: str | None = None,
        language_preference: LanguagePreference | None = None,
    ) -> KeeperContextPack:
        session, keeper_view, _, _ = self.get_keeper_workspace(
            session_id,
            language_preference=language_preference,
        )
        return self.build_keeper_context_pack_from_workspace(
            session=session,
            keeper_view=keeper_view,
            narrative_work_note=narrative_work_note,
        )

    def build_keeper_context_pack_from_workspace(
        self,
        *,
        session: SessionState,
        keeper_view: InvestigatorView,
        narrative_work_note: str | None = None,
        runtime_assistance: dict[str, list[dict[str, Any]]] | None = None,
    ) -> KeeperContextPack:
        workflow = keeper_view.keeper_workflow or KeeperWorkflowState()
        runtime_assistance = runtime_assistance or self.get_keeper_runtime_assistance(
            keeper_view=keeper_view
        )
        canonical_projection = keeper_view.canonical_projection
        world_time = (
            canonical_projection.world_time_state
            if canonical_projection is not None
            else None
        )
        in_game_time = (
            format_world_time(
                game_day=world_time.game_day,
                minute_of_day=world_time.minute_of_day,
                zh_cn=session.language_preference == LanguagePreference.ZH_CN,
            )
            if world_time is not None and world_time.clock_configured
            else None
        )
        participant_by_id = {
            participant.actor_id: participant.display_name
            for participant in session.participants
        }
        current_beat = (
            keeper_view.progress_state.current_beat
            if keeper_view.progress_state is not None
            else None
        )
        current_beat_title = next(
            (
                beat.title
                for beat in keeper_view.scenario.beats
                if beat.beat_id == current_beat
            ),
            None,
        )
        summary_lines = [
            line
            for line in (
                self._context_pack_excerpt(line, limit=120)
                for line in workflow.summary.summary_lines[:5]
            )
            if line
        ]
        if not summary_lines:
            fallback_line = self._context_pack_excerpt(keeper_view.current_scene.summary, limit=120)
            if fallback_line:
                summary_lines.append(fallback_line)
        recent_event_lines = [
            line
            for line in (
                self._format_context_event_line(event.text, event.event_type.value)
                for event in reversed(keeper_view.visible_events[-4:])
            )
            if line
        ]
        objective_lines = [
            line
            for line in (
                self._context_pack_excerpt(
                    objective.text or objective.scene_id,
                    limit=96,
                )
                for objective in workflow.unresolved_objectives[:4]
            )
            if line
        ]
        prompt_lines = [
            line
            for line in (
                self._format_context_prompt_line(prompt)
                for prompt in workflow.active_prompts[:4]
            )
            if line
        ]
        recent_keeper_notes = self._collect_recent_keeper_notes(keeper_view)
        knowledge_highlights = self._collect_context_pack_knowledge_highlights(
            runtime_assistance.get("knowledge_hints") or []
        )
        combat_summary = self._build_keeper_context_pack_combat_summary(
            session=session,
            participant_by_id=participant_by_id,
        )
        open_threads = self._collect_context_pack_open_threads(
            objective_lines=objective_lines,
            prompt_lines=prompt_lines,
            combat_summary=combat_summary,
            knowledge_highlights=knowledge_highlights,
        )
        normalized_narrative_note = self._context_pack_excerpt(
            narrative_work_note,
            limit=220,
        )
        return KeeperContextPack(
            identity=KeeperContextPackIdentity(
                session_id=session.session_id,
                scenario_title=session.scenario.title,
                playtest_group=session.playtest_group,
                status=session.status,
                current_scene=(
                    canonical_projection.active_scene_title
                    if canonical_projection is not None and canonical_projection.active_scene_title
                    else keeper_view.current_scene.title
                ),
                current_beat=current_beat,
                current_beat_title=current_beat_title,
                in_game_time=in_game_time,
            ),
            summary_lines=summary_lines,
            recent_event_lines=recent_event_lines,
            objective_lines=objective_lines,
            prompt_lines=prompt_lines,
            combat=combat_summary,
            recent_keeper_notes=recent_keeper_notes,
            knowledge_highlights=knowledge_highlights,
            open_threads=open_threads,
            narrative_work_note=normalized_narrative_note,
        )

    def build_keeper_compressed_context(
        self,
        session_id: str,
        *,
        narrative_work_note: str | None = None,
        language_preference: LanguagePreference | None = None,
    ) -> KeeperCompressedContext:
        context_pack = self.build_keeper_context_pack(
            session_id,
            narrative_work_note=narrative_work_note,
            language_preference=language_preference,
        )
        return self.build_keeper_compressed_context_from_context_pack(context_pack)

    def build_keeper_compressed_context_from_context_pack(
        self,
        context_pack: KeeperContextPack,
    ) -> KeeperCompressedContext:
        identity = context_pack.identity
        scene_bits = [
            bit
            for bit in [
                self._context_pack_excerpt(identity.current_scene, limit=48),
                self._context_pack_excerpt(identity.current_beat_title, limit=48),
            ]
            if bit
        ]
        summary_seed = next(
            (
                item
                for item in [
                    *context_pack.summary_lines,
                    *context_pack.recent_event_lines,
                    context_pack.combat.summary_line,
                    *context_pack.open_threads,
                ]
                if item
            ),
            None,
        )
        if summary_seed and scene_bits:
            situation_summary = self._context_pack_excerpt(
                f"{' / '.join(scene_bits)}：{summary_seed}",
                limit=180,
            )
        else:
            situation_summary = self._context_pack_excerpt(
                summary_seed or "当前局势暂无额外压缩摘要。",
                limit=180,
            )
        immediate_pressures = self._compact_context_lines(
            context_pack.open_threads,
            item_limit=3,
            char_limit=96,
        )
        next_focus = self._compact_context_lines(
            [
                *context_pack.objective_lines[:2],
                *context_pack.prompt_lines[:1],
            ],
            item_limit=3,
            char_limit=96,
        )
        if not next_focus:
            next_focus = self._compact_context_lines(
                context_pack.knowledge_highlights,
                item_limit=2,
                char_limit=96,
            )
        active_prompt_briefs = self._compact_context_lines(
            context_pack.prompt_lines,
            item_limit=2,
            char_limit=88,
        )
        knowledge_direction = self._compact_context_lines(
            context_pack.knowledge_highlights,
            item_limit=2,
            char_limit=88,
        )
        combat_summary = None
        if (
            context_pack.combat.in_combat
            or context_pack.combat.wound_follow_up_count
            or context_pack.combat.pending_damage_actor_count
        ):
            combat_summary = self._context_pack_excerpt(
                context_pack.combat.summary_line,
                limit=120,
            )
        narrative_work_summary = self._context_pack_excerpt(
            context_pack.narrative_work_note,
            limit=120,
        )
        return KeeperCompressedContext(
            session_id=identity.session_id,
            scenario_title=identity.scenario_title,
            status=identity.status,
            current_scene=identity.current_scene,
            current_beat_title=identity.current_beat_title,
            in_game_time=identity.in_game_time,
            situation_summary=situation_summary or "当前局势暂无额外压缩摘要。",
            immediate_pressures=immediate_pressures,
            next_focus=next_focus,
            active_prompt_briefs=active_prompt_briefs,
            combat_summary=combat_summary,
            narrative_work_summary=narrative_work_summary,
            knowledge_direction=knowledge_direction,
        )

    def upsert_character_suggestion_hook(
        self,
        session_id: str,
        actor_id: str,
        request: UpsertSuggestionHookRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="character_hook_session_not_found",
                    message=message,
                    scope="character_hook_session",
                    session_id=session_id,
                    actor_id=actor_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        participant = self._get_participant(session, actor_id, language=effective_language)
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="hook_material_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="hook_material_operator",
                session_id=session_id,
                operator_id=request.operator_id,
            ),
        )
        hook = self._upsert_suggestion_hook_material(
            participant.suggestion_hooks,
            hook_label=request.hook_label,
            hook_text=request.hook_text,
            current_time=current_time,
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.HOOK_MATERIAL_UPDATED,
                actor_id=request.operator_id,
                subject_id=participant.actor_id,
                session_version=expected_version + 1,
                details={
                    "hook_scope": "character",
                    "hook_id": hook.hook_id,
                    "hook_label": hook.hook_label,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="character_hook_material_upserted",
            language=effective_language,
        )
        return self._message("character_hook_material_saved", effective_language)

    def upsert_scene_suggestion_hook(
        self,
        session_id: str,
        scene_id: str,
        request: UpsertSuggestionHookRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="scene_hook_session_not_found",
                    message=message,
                    scope="scene_hook_session",
                    session_id=session_id,
                    scene_id=scene_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="hook_material_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="hook_material_operator",
                session_id=session_id,
                operator_id=request.operator_id,
            ),
        )
        scene = self._find_scenario_scene(
            session.scenario.scenes,
            scene_id=scene_id,
            scene_title=None,
        )
        if scene is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="scene_hook_not_found",
                    message=self._message("scene_not_found", effective_language, scene_id=scene_id),
                    scope="scene_hook_scene",
                    session_id=session_id,
                    scene_id=scene_id,
                )
            )
        hook = self._upsert_suggestion_hook_material(
            scene.suggestion_hooks,
            hook_label=request.hook_label,
            hook_text=request.hook_text,
            current_time=current_time,
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.HOOK_MATERIAL_UPDATED,
                actor_id=request.operator_id,
                subject_id=scene.scene_id,
                session_version=expected_version + 1,
                details={
                    "hook_scope": "scene",
                    "hook_id": hook.hook_id,
                    "hook_label": hook.hook_label,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="scene_hook_material_upserted",
            language=effective_language,
        )
        return self._message("scene_hook_material_saved", effective_language)

    def seed_character_suggestion_hook(
        self,
        session_id: str,
        actor_id: str,
        request: SeedSuggestionHookRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="character_hook_seed_session_not_found",
                    message=message,
                    scope="character_hook_seed_session",
                    session_id=session_id,
                    actor_id=actor_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        participant = self._get_participant(session, actor_id, language=effective_language)
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="hook_material_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="hook_material_operator",
                session_id=session_id,
                operator_id=request.operator_id,
            ),
        )
        seeded_hook = self._build_seeded_character_hook_material(
            participant=participant,
            current_time=current_time,
        )
        hook = self._upsert_suggestion_hook_material(
            participant.suggestion_hooks,
            hook_label=seeded_hook.hook_label,
            hook_text=seeded_hook.hook_text,
            current_time=current_time,
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.HOOK_MATERIAL_UPDATED,
                actor_id=request.operator_id,
                subject_id=participant.actor_id,
                session_version=expected_version + 1,
                details={
                    "hook_scope": "character_seed",
                    "hook_id": hook.hook_id,
                    "hook_label": hook.hook_label,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="character_hook_material_seeded",
            language=effective_language,
        )
        return self._message("character_hook_material_seeded", effective_language)

    def seed_scene_suggestion_hook(
        self,
        session_id: str,
        scene_id: str,
        request: SeedSuggestionHookRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="scene_hook_seed_session_not_found",
                    message=message,
                    scope="scene_hook_seed_session",
                    session_id=session_id,
                    scene_id=scene_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="hook_material_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="hook_material_operator",
                session_id=session_id,
                operator_id=request.operator_id,
            ),
        )
        scene = self._find_scenario_scene(
            session.scenario.scenes,
            scene_id=scene_id,
            scene_title=None,
        )
        if scene is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="scene_hook_not_found",
                    message=self._message("scene_not_found", effective_language, scene_id=scene_id),
                    scope="scene_hook_scene",
                    session_id=session_id,
                    scene_id=scene_id,
                )
            )
        seeded_hook = self._build_seeded_scene_hook_material(scene=scene, current_time=current_time)
        hook = self._upsert_suggestion_hook_material(
            scene.suggestion_hooks,
            hook_label=seeded_hook.hook_label,
            hook_text=seeded_hook.hook_text,
            current_time=current_time,
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.HOOK_MATERIAL_UPDATED,
                actor_id=request.operator_id,
                subject_id=scene.scene_id,
                session_version=expected_version + 1,
                details={
                    "hook_scope": "scene_seed",
                    "hook_id": hook.hook_id,
                    "hook_label": hook.hook_label,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="scene_hook_material_seeded",
            language=effective_language,
        )
        return self._message("scene_hook_material_seeded", effective_language)

    def import_character_suggestion_hook_seed(
        self,
        session_id: str,
        actor_id: str,
        request: ImportCharacterHookSeedRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="character_hook_import_session_not_found",
                    message=message,
                    scope="character_hook_import_session",
                    session_id=session_id,
                    actor_id=actor_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        participant = self._get_participant(session, actor_id, language=effective_language)
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="hook_material_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="hook_material_operator",
                session_id=session_id,
                operator_id=request.operator_id,
            ),
        )
        seeded_hook = self._build_imported_character_hook_material(
            occupation=request.occupation,
            notes=request.notes,
            seed_hint=request.seed_hint,
            current_time=current_time,
        )
        hook = self._upsert_suggestion_hook_material(
            participant.suggestion_hooks,
            hook_label=seeded_hook.hook_label,
            hook_text=seeded_hook.hook_text,
            current_time=current_time,
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.HOOK_MATERIAL_UPDATED,
                actor_id=request.operator_id,
                subject_id=participant.actor_id,
                session_version=expected_version + 1,
                details={
                    "hook_scope": "character_import",
                    "hook_id": hook.hook_id,
                    "hook_label": hook.hook_label,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="character_hook_material_imported",
            language=effective_language,
        )
        return self._message("character_hook_material_imported", effective_language)

    def import_scene_suggestion_hook_seed(
        self,
        session_id: str,
        scene_id: str,
        request: ImportSceneHookSeedRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="scene_hook_import_session_not_found",
                    message=message,
                    scope="scene_hook_import_session",
                    session_id=session_id,
                    scene_id=scene_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="hook_material_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="hook_material_operator",
                session_id=session_id,
                operator_id=request.operator_id,
            ),
        )
        scene = self._find_scenario_scene(
            session.scenario.scenes,
            scene_id=scene_id,
            scene_title=None,
        )
        if scene is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="scene_hook_not_found",
                    message=self._message("scene_not_found", effective_language, scene_id=scene_id),
                    scope="scene_hook_scene",
                    session_id=session_id,
                    scene_id=scene_id,
                )
            )
        seeded_hook = self._build_imported_scene_hook_material(
            scene=scene,
            title=request.title,
            short_context=request.short_context,
            seed_hint=request.seed_hint,
            current_time=current_time,
        )
        hook = self._upsert_suggestion_hook_material(
            scene.suggestion_hooks,
            hook_label=seeded_hook.hook_label,
            hook_text=seeded_hook.hook_text,
            current_time=current_time,
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.HOOK_MATERIAL_UPDATED,
                actor_id=request.operator_id,
                subject_id=scene.scene_id,
                session_version=expected_version + 1,
                details={
                    "hook_scope": "scene_import",
                    "hook_id": hook.hook_id,
                    "hook_label": hook.hook_label,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="scene_hook_material_imported",
            language=effective_language,
        )
        return self._message("scene_hook_material_imported", effective_language)

    def import_character_suggestion_hook_from_template_card(
        self,
        session_id: str,
        actor_id: str,
        request: ImportTemplateCharacterHookRequest,
    ) -> str:
        error_language = self._resolve_language(request.language_preference)
        source = self._load_character_import_source(request.source_id, language=error_language)
        extraction = parse_coc7th_template_card_source(source)
        adapted_request = build_character_hook_seed_request_from_template_card(
            extraction,
            operator_id=request.operator_id,
            seed_hint=request.seed_hint,
            language_preference=request.language_preference,
        )
        self.import_character_suggestion_hook_seed(
            session_id,
            actor_id,
            adapted_request,
        )
        return self._message(
            "character_hook_material_imported_from_template_card",
            error_language,
        )

    @staticmethod
    def _upsert_suggestion_hook_material(
        hooks: list[SuggestionHookMaterial],
        *,
        hook_label: str,
        hook_text: str,
        current_time: datetime,
    ) -> SuggestionHookMaterial:
        for hook in hooks:
            if hook.hook_label == hook_label:
                hook.hook_text = hook_text
                hook.updated_at = current_time
                return hook
        hook = SuggestionHookMaterial(
            hook_label=hook_label,
            hook_text=hook_text,
            created_at=current_time,
            updated_at=current_time,
        )
        hooks.append(hook)
        return hook

    @staticmethod
    def _trim_seed_hook_text(*parts: str, max_length: int = 200) -> str:
        normalized_parts = [part.strip() for part in parts if part and part.strip()]
        if not normalized_parts:
            return ""
        text = " ".join(normalized_parts)
        if len(text) <= max_length:
            return text
        return text[: max_length - 1].rstrip() + "…"

    def _build_seeded_character_hook_material(
        self,
        *,
        participant: SessionParticipant,
        current_time: datetime,
    ) -> SuggestionHookMaterial:
        occupation = participant.character.occupation.strip()
        hook_label = f"职业钩子：{occupation}" if occupation else f"角色钩子：{participant.display_name}"
        note_text = (
            participant.character.notes.strip()
            if isinstance(participant.character.notes, str) and participant.character.notes.strip()
            else ""
        )
        hook_text = self._trim_seed_hook_text(
            f"{occupation}的职业视角会放大对异常线索与失序叙述的敏感度。" if occupation else "",
            note_text,
        )
        return SuggestionHookMaterial(
            hook_label=hook_label,
            hook_text=hook_text or f"{participant.display_name}会对异常刺激表现出更鲜明的个人反应。",
            created_at=current_time,
            updated_at=current_time,
        )

    def _build_seeded_scene_hook_material(
        self,
        *,
        scene: ScenarioScene,
        current_time: datetime,
    ) -> SuggestionHookMaterial:
        hook_label = f"场景钩子：{scene.title.strip()}"
        hook_text = self._trim_seed_hook_text(
            f"{scene.title.strip()}的压抑氛围会放大异常显现带来的不安。",
        )
        return SuggestionHookMaterial(
            hook_label=hook_label,
            hook_text=hook_text,
            created_at=current_time,
            updated_at=current_time,
        )

    def _build_imported_character_hook_material(
        self,
        *,
        occupation: str,
        notes: str | None,
        seed_hint: str | None,
        current_time: datetime,
    ) -> SuggestionHookMaterial:
        hook_label = seed_hint or f"职业钩子：{occupation}"
        hook_text = self._trim_seed_hook_text(
            f"{occupation}：{notes}" if notes else f"{occupation}的职业视角会放大对异常线索与失序叙述的敏感度。",
        )
        return SuggestionHookMaterial(
            hook_label=hook_label,
            hook_text=hook_text,
            created_at=current_time,
            updated_at=current_time,
        )

    def _build_imported_scene_hook_material(
        self,
        *,
        scene: ScenarioScene,
        title: str | None,
        short_context: str,
        seed_hint: str | None,
        current_time: datetime,
    ) -> SuggestionHookMaterial:
        resolved_title = title or scene.title.strip()
        hook_label = seed_hint or f"场景钩子：{resolved_title}"
        hook_text = self._trim_seed_hook_text(short_context)
        return SuggestionHookMaterial(
            hook_label=hook_label,
            hook_text=hook_text,
            created_at=current_time,
            updated_at=current_time,
        )

    def _build_san_aftermath_suggestions(
        self,
        *,
        session: SessionState,
        prompt: QueuedKPPrompt,
    ) -> list[SanAftermathSuggestion]:
        if (
            prompt.category != "san_aftermath"
            or not prompt.san_source_label
            or prompt.san_loss_applied is None
            or prompt.san_loss_applied <= 0
        ):
            return []

        loss_applied = int(prompt.san_loss_applied)
        participant = (
            self._find_participant(session, prompt.san_actor_id)
            if prompt.san_actor_id
            else None
        )
        scene = self._find_scenario_scene(
            session.scenario.scenes,
            scene_id=prompt.scene_id,
            scene_title=None,
        )
        occupation = (
            participant.character.occupation.strip()
            if participant is not None and participant.character.occupation
            else None
        )
        current_scene_title = (
            scene.title.strip()
            if scene is not None and scene.title
            else session.current_scene.title.strip()
        )
        current_beat_title: str | None = None
        if prompt.beat_id:
            current_beat = next(
                (beat for beat in session.scenario.beats if beat.beat_id == prompt.beat_id),
                None,
            )
            if current_beat is not None:
                current_beat_title = current_beat.title.strip()
        character_hook = (
            participant.suggestion_hooks[-1]
            if participant is not None and participant.suggestion_hooks
            else None
        )
        scene_hook = scene.suggestion_hooks[-1] if scene is not None and scene.suggestion_hooks else None

        suggestions: list[SanAftermathSuggestion] = [
            SanAftermathSuggestion(
                label="惊惧失措" if loss_applied >= 3 else "短暂惊惧",
                duration_rounds=max(1, min(loss_applied, 4)),
                reason=f"“{prompt.san_source_label}”直接造成了 {loss_applied} 点理智冲击。",
            )
        ]
        if character_hook is not None:
            suggestions.append(
                SanAftermathSuggestion(
                    label=character_hook.hook_label,
                    duration_rounds=max(1, min(loss_applied + 1, 4)),
                    reason=self._trim_seed_hook_text(
                        f"角色钩子：{character_hook.hook_text}",
                        max_length=160,
                    ),
                )
            )
        elif occupation:
            suggestions.append(
                SanAftermathSuggestion(
                    label="偏执警觉",
                    duration_rounds=max(1, min(loss_applied + 1, 4)),
                    reason=f"角色职业“{occupation}”可能会把这次冲击放大为过度警觉。",
                )
            )
        if scene_hook is not None:
            suggestions.append(
                SanAftermathSuggestion(
                    label=scene_hook.hook_label,
                    duration_rounds=max(1, min(loss_applied, 3)),
                    reason=self._trim_seed_hook_text(
                        f"场景钩子：{scene_hook.hook_text}",
                        max_length=160,
                    ),
                )
            )
        elif current_scene_title and current_beat_title:
            suggestions.append(
                SanAftermathSuggestion(
                    label="强迫性回避",
                    duration_rounds=max(1, min(loss_applied, 3)),
                    reason=(
                        f"当前场景“{current_scene_title}”与节点“{current_beat_title}”仍在持续施压。"
                    ),
                )
            )
        elif current_scene_title:
            suggestions.append(
                SanAftermathSuggestion(
                    label="强迫性回避",
                    duration_rounds=max(1, min(loss_applied, 3)),
                    reason=f"当前场景“{current_scene_title}”仍在持续施压。",
                )
            )
        elif current_beat_title:
            suggestions.append(
                SanAftermathSuggestion(
                    label="强迫性回避",
                    duration_rounds=max(1, min(loss_applied, 3)),
                    reason=f"当前节点“{current_beat_title}”仍在持续施压。",
                )
            )
        return suggestions[:3]

    @staticmethod
    def _collect_keeper_runtime_rule_hints(
        keeper_view: InvestigatorView,
    ) -> list[dict[str, Any]]:
        hints: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        grounding_sources: list[tuple[str, RuleGroundingSummary]] = []

        for event in reversed(keeper_view.visible_events[-8:]):
            if event.rules_grounding is not None:
                grounding_sources.append(("最近行动", event.rules_grounding))
        for reviewed in reversed(keeper_view.visible_reviewed_actions[-4:]):
            if reviewed.rules_grounding is not None:
                grounding_sources.append(("已审草稿", reviewed.rules_grounding))
        for action in reversed(keeper_view.visible_authoritative_actions[-4:]):
            if action.rules_grounding is not None:
                grounding_sources.append(("权威结果", action.rules_grounding))

        for context_label, grounding in grounding_sources:
            summary = (
                grounding.review_summary
                or grounding.chinese_answer_draft
                or "未命中可用规则依据。"
            )
            key = (grounding.query_text, summary)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            hints.append(
                {
                    "title": grounding.query_text,
                    "summary": summary,
                    "citations": list(grounding.citations[:2]),
                    "context_label": context_label,
                }
            )
            if len(hints) >= 3:
                break
        return hints

    def _collect_keeper_runtime_knowledge_hints(
        self,
        keeper_view: InvestigatorView,
    ) -> list[dict[str, Any]]:
        if self.knowledge_repository is None:
            return []
        persisted_chunks = self.knowledge_repository.list_chunks()
        if not persisted_chunks:
            return []

        retriever = KnowledgeRetriever(persisted_chunks)
        hints: list[dict[str, Any]] = []
        seen_chunk_ids: set[str] = set()

        for query_text in self._build_keeper_runtime_query_texts(keeper_view):
            normalized_query = normalize_chinese_text(query_text)
            term_matches = extract_term_matches(query_text)
            matching_chunks = [
                chunk
                for chunk in persisted_chunks
                if not chunk.is_authoritative
                and retriever._matches_query(
                    chunk,
                    query_text,
                    normalized_query,
                    term_matches,
                )
            ]
            matching_chunks.sort(
                key=lambda chunk: (
                    chunk.priority,
                    retriever._chunk_relevance_score(
                        chunk,
                        normalized_query=normalized_query,
                        term_matches=term_matches,
                    ),
                ),
                reverse=True,
            )
            for raw_chunk in matching_chunks:
                if raw_chunk.chunk_id in seen_chunk_ids:
                    continue
                seen_chunk_ids.add(raw_chunk.chunk_id)
                hints.append(
                    {
                        "title": raw_chunk.title_zh,
                        "summary": raw_chunk.content,
                        "source_title": raw_chunk.source_title_zh
                        or raw_chunk.document_identity,
                        "query_text": query_text,
                        "citation": retriever._format_citation(raw_chunk),
                    }
                )
                if len(hints) >= 3:
                    return hints
        return hints

    @staticmethod
    def _build_keeper_runtime_query_texts(
        keeper_view: InvestigatorView,
    ) -> list[str]:
        query_texts: list[str] = []

        def append_query(candidate: str | None) -> None:
            if candidate is None:
                return
            normalized = candidate.strip()
            if len(normalized) < 2 or normalized in query_texts:
                return
            query_texts.append(normalized)

        append_query(keeper_view.current_scene.title)
        append_query(keeper_view.current_scene.summary)

        if keeper_view.progress_state is not None and keeper_view.progress_state.current_beat:
            current_beat = next(
                (
                    beat
                    for beat in keeper_view.scenario.beats
                    if beat.beat_id == keeper_view.progress_state.current_beat
                ),
                None,
            )
            if current_beat is not None:
                append_query(current_beat.title)
                append_query(current_beat.scene_objective)

        if keeper_view.keeper_workflow is not None:
            for objective in keeper_view.keeper_workflow.unresolved_objectives[:2]:
                append_query(objective.text)

        for event in reversed(keeper_view.visible_events[-2:]):
            append_query(event.text)

        return query_texts[:6]

    @staticmethod
    def _context_pack_excerpt(
        text: str | None,
        *,
        limit: int = 96,
    ) -> str | None:
        if text is None:
            return None
        normalized = " ".join(str(text).split())
        if not normalized:
            return None
        if len(normalized) <= limit:
            return normalized
        return normalized[: limit - 1].rstrip() + "…"

    @classmethod
    def _compact_context_lines(
        cls,
        items: list[str] | tuple[str, ...],
        *,
        item_limit: int = 3,
        char_limit: int = 96,
    ) -> list[str]:
        compressed: list[str] = []
        for item in items[:item_limit]:
            excerpt = cls._context_pack_excerpt(item, limit=char_limit)
            if excerpt and excerpt not in compressed:
                compressed.append(excerpt)
        return compressed

    @classmethod
    def _format_context_event_line(
        cls,
        text: str | None,
        event_type: str | None,
    ) -> str | None:
        excerpt = cls._context_pack_excerpt(text, limit=108)
        if excerpt is None:
            return None
        event_label = event_type or "event"
        return f"{event_label}：{excerpt}"

    @classmethod
    def _format_context_prompt_line(
        cls,
        prompt: QueuedKPPrompt,
    ) -> str | None:
        prompt_excerpt = cls._context_pack_excerpt(
            prompt.prompt_text or prompt.trigger_reason or prompt.category,
            limit=84,
        )
        if prompt_excerpt is None:
            return None
        return f"{prompt.category or 'kp_prompt'} / {prompt.status.value}：{prompt_excerpt}"

    @classmethod
    def _collect_recent_keeper_notes(
        cls,
        keeper_view: InvestigatorView,
    ) -> list[str]:
        notes: list[str] = []
        for prompt in reversed(keeper_view.keeper_workflow.active_prompts[-4:] if keeper_view.keeper_workflow else []):
            latest_note = prompt.notes[-1] if prompt.notes else None
            excerpt = cls._context_pack_excerpt(latest_note, limit=88)
            if excerpt:
                notes.append(f"Prompt：{excerpt}")
            if len(notes) >= 2:
                break
        for reviewed in reversed(keeper_view.visible_reviewed_actions[-4:]):
            excerpt = cls._context_pack_excerpt(reviewed.decision.editor_notes, limit=88)
            if excerpt:
                notes.append(f"审阅：{excerpt}")
            if len(notes) >= 4:
                break
        deduped: list[str] = []
        for item in notes:
            if item not in deduped:
                deduped.append(item)
        return deduped[:4]

    @classmethod
    def _collect_context_pack_knowledge_highlights(
        cls,
        knowledge_hints: list[dict[str, Any]],
    ) -> list[str]:
        highlights: list[str] = []
        for item in knowledge_hints[:3]:
            title = cls._context_pack_excerpt(
                str(item.get("title") or item.get("source_title") or "资料提示"),
                limit=40,
            )
            summary = cls._context_pack_excerpt(
                item.get("summary") or item.get("content"),
                limit=96,
            )
            if title and summary:
                highlights.append(f"{title}：{summary}")
            elif title:
                highlights.append(title)
        return highlights[:3]

    @classmethod
    def _build_keeper_context_pack_combat_summary(
        cls,
        *,
        session: SessionState,
        participant_by_id: dict[str, str],
    ) -> KeeperContextPackCombatSummary:
        combat_context = session.combat_context
        combat_active = bool(
            combat_context is not None and combat_context.status == CombatStatus.ACTIVE
        )
        current_actor_id = (
            combat_context.current_actor_id if combat_active and combat_context is not None else None
        )
        turn_order_count = len(combat_context.turn_order) if combat_context is not None else 0
        wound_follow_up_count = sum(
            1
            for state in session.character_states.values()
            if any(
                [
                    state.heavy_wound_active,
                    state.is_unconscious,
                    state.is_dying,
                    state.rescue_window_open,
                    state.death_confirmed,
                ]
            )
        )
        pending_damage_actor_count = sum(
            1
            for state in session.character_states.values()
            if state.pending_damage_context is not None
        )
        in_combat = bool(
            combat_active
            and combat_context is not None
            and (current_actor_id or turn_order_count or combat_context.round_number)
        )
        if in_combat:
            summary_line = (
                f"战斗进行中：round {combat_context.round_number or '—'}，当前行动者 "
                f"{participant_by_id.get(current_actor_id or '', current_actor_id or '未建立')}。"
            )
        elif combat_context is not None and combat_context.status == CombatStatus.RESOLVED:
            end_reason = (
                cls._combat_end_reason_label(
                    combat_context.end_reason,
                    session.language_preference,
                )
                if combat_context.end_reason is not None
                else "Keeper 已结束战斗"
            )
            summary_line = f"上一场战斗已结束：{end_reason}。"
            if wound_follow_up_count:
                summary_line += f"仍有 {wound_follow_up_count} 条伤势 / 抢救 follow-up。"
        elif wound_follow_up_count:
            summary_line = f"当前没有战斗顺序，但仍有 {wound_follow_up_count} 条伤势 / 抢救 follow-up。"
        else:
            summary_line = "当前没有战斗顺序或紧急伤势 follow-up。"
        return KeeperContextPackCombatSummary(
            in_combat=in_combat,
            current_actor_id=current_actor_id,
            current_actor_name=participant_by_id.get(current_actor_id or "", current_actor_id or None),
            round_number=combat_context.round_number if combat_context is not None else None,
            turn_order_count=turn_order_count,
            wound_follow_up_count=wound_follow_up_count,
            pending_damage_actor_count=pending_damage_actor_count,
            summary_line=summary_line,
        )

    @classmethod
    def _collect_context_pack_open_threads(
        cls,
        *,
        objective_lines: list[str],
        prompt_lines: list[str],
        combat_summary: KeeperContextPackCombatSummary,
        knowledge_highlights: list[str],
    ) -> list[str]:
        candidates: list[str] = []
        candidates.extend(f"目标：{item}" for item in objective_lines[:2])
        candidates.extend(f"提示：{item}" for item in prompt_lines[:2])
        if combat_summary.summary_line and (combat_summary.in_combat or combat_summary.wound_follow_up_count):
            candidates.append(combat_summary.summary_line)
        if knowledge_highlights:
            candidates.append(f"资料方向：{knowledge_highlights[0]}")
        open_threads: list[str] = []
        for item in candidates:
            excerpt = cls._context_pack_excerpt(item, limit=112)
            if excerpt and excerpt not in open_threads:
                open_threads.append(excerpt)
            if len(open_threads) >= 4:
                break
        return open_threads

    def _resolve_checkpoint_namespace_session_id(
        self,
        session_id: str,
        *,
        language: LanguagePreference,
        operator_id: str | None = None,
    ) -> str:
        try:
            session = self._load_session(session_id, language=language)
        except LookupError as exc:
            if self.repository.has_checkpoints_for_session(session_id):
                return session_id
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_checkpoint_session_not_found",
                    message=message,
                    scope="session_checkpoint_session",
                    session_id=session_id,
                    operator_id=operator_id,
                )
            ) from exc
        return session.session_id

    @staticmethod
    def _extract_checkpoint_import_hints(
        payload: dict[str, Any],
    ) -> tuple[str | None, str | None]:
        checkpoint_payload = payload.get("checkpoint")
        if not isinstance(checkpoint_payload, dict):
            return None, None
        source_session_id = (
            checkpoint_payload.get("source_session_id")
            if isinstance(checkpoint_payload.get("source_session_id"), str)
            else None
        )
        original_checkpoint_id = (
            checkpoint_payload.get("checkpoint_id")
            if isinstance(checkpoint_payload.get("checkpoint_id"), str)
            else None
        )
        return source_session_id, original_checkpoint_id

    def create_checkpoint(
        self,
        session_id: str,
        request: CreateCheckpointRequest,
    ) -> CreateCheckpointResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_checkpoint_session_not_found",
                    message=message,
                    scope="session_checkpoint_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc

        checkpoint = SessionCheckpoint(
            checkpoint_id=f"checkpoint-{uuid4().hex}",
            source_session_id=session.session_id,
            source_session_version=session.state_version,
            label=request.label,
            note=request.note,
            created_by=request.operator_id,
            created_at=datetime.now(timezone.utc),
            snapshot_payload=session.model_dump(mode="json"),
        )
        self.repository.create_checkpoint(checkpoint)
        return CreateCheckpointResponse(
            message=self._message("checkpoint_created", error_language),
            session_id=session.session_id,
            checkpoint=SessionCheckpointSummary.model_validate(
                checkpoint.model_dump(exclude={"snapshot_payload"})
            ),
        )

    def list_checkpoints(
        self,
        session_id: str,
        *,
        language_preference: LanguagePreference | None = None,
    ) -> ListCheckpointsResponse:
        error_language = self._resolve_language(language_preference)
        namespace_session_id = self._resolve_checkpoint_namespace_session_id(
            session_id,
            language=error_language,
        )
        return ListCheckpointsResponse(
            session_id=namespace_session_id,
            checkpoints=self.repository.list_checkpoints(namespace_session_id),
        )

    def export_checkpoint(
        self,
        session_id: str,
        checkpoint_id: str,
        *,
        language_preference: LanguagePreference | None = None,
    ) -> SessionCheckpointExportPayload:
        error_language = self._resolve_language(language_preference)
        namespace_session_id = self._resolve_checkpoint_namespace_session_id(
            session_id,
            language=error_language,
        )
        checkpoint = self.repository.get_checkpoint(namespace_session_id, checkpoint_id)
        if checkpoint is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="session_checkpoint_not_found",
                    message=self._message(
                        "checkpoint_not_found",
                        error_language,
                        checkpoint_id=checkpoint_id,
                    ),
                    scope="session_checkpoint_record",
                    session_id=namespace_session_id,
                    checkpoint_id=checkpoint_id,
                    source_session_id=namespace_session_id,
                )
            )
        return SessionCheckpointExportPayload(
            exported_at=datetime.now(timezone.utc),
            checkpoint=checkpoint,
        )

    def restore_checkpoint(
        self,
        session_id: str,
        checkpoint_id: str,
        request: RestoreCheckpointRequest,
    ) -> RestoreCheckpointResponse:
        error_language = self._resolve_language(request.language_preference)
        checkpoint = self.repository.get_checkpoint(session_id, checkpoint_id)
        if checkpoint is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="session_checkpoint_not_found",
                    message=self._message(
                        "checkpoint_not_found",
                        error_language,
                        checkpoint_id=checkpoint_id,
                    ),
                    scope="session_checkpoint_record",
                    session_id=session_id,
                    checkpoint_id=checkpoint_id,
                    source_session_id=session_id,
                )
            )
        import_response = self.import_session(
            checkpoint.snapshot_payload,
            language_preference=request.language_preference,
        )
        return RestoreCheckpointResponse(
            checkpoint_id=checkpoint.checkpoint_id,
            source_session_id=checkpoint.source_session_id,
            new_session_id=import_response.new_session_id,
            state_version=import_response.state_version,
            warnings=import_response.warnings,
        )

    def update_checkpoint(
        self,
        session_id: str,
        checkpoint_id: str,
        request: UpdateCheckpointRequest,
    ) -> UpdateCheckpointResponse:
        error_language = self._resolve_language(request.language_preference)
        namespace_session_id = self._resolve_checkpoint_namespace_session_id(
            session_id,
            language=error_language,
            operator_id=request.operator_id,
        )

        checkpoint = self.repository.get_checkpoint(namespace_session_id, checkpoint_id)
        if checkpoint is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="session_checkpoint_not_found",
                    message=self._message(
                        "checkpoint_not_found",
                        error_language,
                        checkpoint_id=checkpoint_id,
                    ),
                    scope="session_checkpoint_record",
                    session_id=namespace_session_id,
                    checkpoint_id=checkpoint_id,
                    source_session_id=namespace_session_id,
                )
            )

        if not ({"label", "note"} & request.model_fields_set):
            raise ValueError(
                build_session_action_error_detail(
                    code="session_checkpoint_update_invalid",
                    message=self._message("checkpoint_update_invalid", error_language),
                    scope="session_checkpoint_update",
                    session_id=namespace_session_id,
                    checkpoint_id=checkpoint_id,
                    source_session_id=namespace_session_id,
                    operator_id=request.operator_id,
                )
            )

        if "label" in request.model_fields_set:
            checkpoint.label = request.label or checkpoint.label
        if "note" in request.model_fields_set:
            checkpoint.note = request.note

        self.repository.save_checkpoint_metadata(checkpoint)
        return UpdateCheckpointResponse(
            message=self._message("checkpoint_updated", error_language),
            session_id=namespace_session_id,
            checkpoint=SessionCheckpointSummary.model_validate(
                checkpoint.model_dump(exclude={"snapshot_payload"})
            ),
        )

    def delete_checkpoint(
        self,
        session_id: str,
        checkpoint_id: str,
        *,
        language_preference: LanguagePreference | None = None,
    ) -> DeleteCheckpointResponse:
        error_language = self._resolve_language(language_preference)
        namespace_session_id = self._resolve_checkpoint_namespace_session_id(
            session_id,
            language=error_language,
        )

        checkpoint = self.repository.get_checkpoint(namespace_session_id, checkpoint_id)
        if checkpoint is None:
            raise LookupError(
                build_session_action_error_detail(
                    code="session_checkpoint_not_found",
                    message=self._message(
                        "checkpoint_not_found",
                        error_language,
                        checkpoint_id=checkpoint_id,
                    ),
                    scope="session_checkpoint_record",
                    session_id=namespace_session_id,
                    checkpoint_id=checkpoint_id,
                    source_session_id=namespace_session_id,
                )
            )
        self.repository.delete_checkpoint(namespace_session_id, checkpoint_id)
        return DeleteCheckpointResponse(
            message=self._message("checkpoint_deleted", error_language),
            session_id=namespace_session_id,
            checkpoint_id=checkpoint_id,
        )

    def import_checkpoint(
        self,
        payload: dict[str, Any],
        *,
        language_preference: LanguagePreference | None = None,
    ) -> ImportCheckpointResponse:
        requested_language = self._resolve_language(language_preference)
        source_session_id_hint, original_checkpoint_id_hint = self._extract_checkpoint_import_hints(
            payload
        )
        try:
            exported_checkpoint = SessionCheckpointExportPayload.model_validate(payload)
        except ValidationError as exc:
            raise ValueError(
                build_structured_error_detail(
                    code="session_checkpoint_import_invalid_payload",
                    message=self._message(
                        "checkpoint_import_invalid_payload",
                        requested_language,
                    ),
                    scope="session_checkpoint_import_payload",
                    source_session_id=source_session_id_hint,
                    original_checkpoint_id=original_checkpoint_id_hint,
                    errors=shape_validation_error_items(exc.errors()),
                )
            ) from exc

        checkpoint = exported_checkpoint.checkpoint.model_copy(deep=True)
        try:
            SessionState.model_validate(checkpoint.snapshot_payload)
        except ValidationError as exc:
            raise ValueError(
                build_structured_error_detail(
                    code="session_checkpoint_import_invalid_payload",
                    message=self._message(
                        "checkpoint_import_invalid_payload",
                        requested_language,
                    ),
                    scope="session_checkpoint_import_payload",
                    source_session_id=checkpoint.source_session_id,
                    original_checkpoint_id=checkpoint.checkpoint_id,
                    errors=shape_validation_error_items(exc.errors()),
                )
            ) from exc

        original_checkpoint_id = checkpoint.checkpoint_id
        checkpoint.checkpoint_id = f"checkpoint-{uuid4().hex}"
        self.repository.create_checkpoint(checkpoint)
        return ImportCheckpointResponse(
            message=self._message("checkpoint_imported", requested_language),
            checkpoint=SessionCheckpointSummary.model_validate(
                checkpoint.model_dump(exclude={"snapshot_payload"})
            ),
            original_checkpoint_id=original_checkpoint_id,
        )

    def import_session(
        self,
        payload: dict[str, Any],
        *,
        language_preference: LanguagePreference | None = None,
    ) -> SessionImportResponse:
        requested_language = self._resolve_language(language_preference)
        original_session_id_hint = (
            payload.get("session_id") if isinstance(payload.get("session_id"), str) else None
        )
        try:
            imported_session = SessionState.model_validate(payload)
        except ValidationError as exc:
            raise ValueError(
                build_structured_error_detail(
                    code="session_import_invalid_snapshot",
                    message=self._message("session_import_invalid_snapshot", requested_language),
                    scope="session_import_payload",
                    original_session_id=original_session_id_hint,
                    errors=shape_validation_error_items(exc.errors()),
                )
            ) from exc
        original_session_id = imported_session.session_id
        original_version = imported_session.state_version
        current_time = datetime.now(timezone.utc)
        diagnostics_language = self._resolve_language(
            language_preference,
            imported_session.language_preference,
            requested_language,
        )

        restored_session = imported_session.model_copy(deep=True)
        restored_session.session_id = f"session-{uuid4().hex}"
        restored_session.state_version = 1
        restored_session.created_at = current_time
        restored_session.updated_at = current_time
        warnings = self._collect_import_warnings(
            restored_session,
            language=diagnostics_language,
        )
        restored_session.timeline.append(
            SessionEvent(
                event_type=EventType.IMPORT,
                actor_type=ActorType.SYSTEM,
                visibility_scope=VisibilityScope.PUBLIC,
                text=f"从存档 {original_session_id} (version {original_version}) 恢复",
                structured_payload={
                    "original_session_id": original_session_id,
                    "original_version": original_version,
                },
                language_preference=restored_session.language_preference,
                created_at=current_time,
            )
        )
        restored_session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.IMPORT,
                session_version=1,
                details={
                    "original_session_id": original_session_id,
                    "original_version": original_version,
                },
                created_at=current_time,
            )
        )
        try:
            self.repository.create(
                restored_session,
                reason=f"imported_from_{original_session_id}",
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                diagnostics_language,
            )
            raise ConflictError(
                build_structured_error_detail(
                    code="session_import_state_conflict",
                    message=message,
                    scope="session_import_state",
                    original_session_id=original_session_id,
                    original_version=original_version,
                )
            ) from exc
        return SessionImportResponse(
            original_session_id=original_session_id,
            new_session_id=restored_session.session_id,
            state_version=restored_session.state_version,
            warnings=warnings,
        )

    def _collect_import_warnings(
        self,
        session: SessionState,
        *,
        language: LanguagePreference,
    ) -> list[SessionImportWarning]:
        warnings: list[SessionImportWarning] = []
        source_exists_cache: dict[str, bool] = {}

        def source_exists(source_id: str) -> bool:
            if source_id not in source_exists_cache:
                source_exists_cache[source_id] = self._knowledge_source_exists(source_id)
            return source_exists_cache[source_id]

        for participant in session.participants:
            source_id = participant.imported_character_source_id
            if source_id is None or source_exists(source_id):
                continue
            warnings.append(
                SessionImportWarning(
                    code="missing_external_source",
                    scope="participant.imported_character_source_id",
                    ref=f"participants.{participant.actor_id}.imported_character_source_id",
                    source_id=source_id,
                    message=self._message(
                        "session_import_missing_participant_source_warning",
                        language,
                        actor_id=participant.actor_id,
                        source_id=source_id,
                    ),
                )
            )

        for actor_id, character_state in session.character_states.items():
            source_id = character_state.import_source_id
            if source_id is not None and not source_exists(source_id):
                warnings.append(
                    SessionImportWarning(
                        code="missing_external_source",
                        scope="character_state.import_source_id",
                        ref=f"character_states.{actor_id}.import_source_id",
                        source_id=source_id,
                        message=self._message(
                            "session_import_missing_character_state_source_warning",
                            language,
                            actor_id=actor_id,
                            source_id=source_id,
                        ),
                    )
                )

            for ref in dict.fromkeys(character_state.secret_state_refs):
                ref_source_id = self._extract_knowledge_source_id_from_secret_ref(ref)
                if ref_source_id is None or source_exists(ref_source_id):
                    continue
                warnings.append(
                    SessionImportWarning(
                        code="missing_external_source",
                        scope="character_state.secret_state_refs",
                        ref=ref,
                        source_id=ref_source_id,
                        message=self._message(
                            "session_import_missing_secret_source_warning",
                            language,
                            actor_id=actor_id,
                            ref=ref,
                            source_id=ref_source_id,
                        ),
                    )
                )
        return warnings

    def _session_has_missing_external_sources(self, session: SessionState) -> bool:
        source_exists_cache: dict[str, bool] = {}

        def source_exists(source_id: str) -> bool:
            if source_id not in source_exists_cache:
                source_exists_cache[source_id] = self._knowledge_source_exists(source_id)
            return source_exists_cache[source_id]

        for participant in session.participants:
            source_id = participant.imported_character_source_id
            if source_id is not None and not source_exists(source_id):
                return True

        for character_state in session.character_states.values():
            source_id = character_state.import_source_id
            if source_id is not None and not source_exists(source_id):
                return True
            for ref in dict.fromkeys(character_state.secret_state_refs):
                ref_source_id = self._extract_knowledge_source_id_from_secret_ref(ref)
                if ref_source_id is not None and not source_exists(ref_source_id):
                    return True
        return False

    def _is_grounding_degraded(
        self,
        session: SessionState,
        rules_grounding: RuleGroundingSummary | None,
    ) -> bool:
        if rules_grounding is None:
            return False
        if (
            rules_grounding.matched_topics
            or rules_grounding.citations
            or rules_grounding.deterministic_handoff_topic is not None
            or rules_grounding.chinese_answer_draft is not None
        ):
            return False
        return self._session_has_missing_external_sources(session)

    @staticmethod
    def _grounding_degraded_review_summary() -> str:
        return "规则依据降级：当前环境缺少外部知识源，未命中可用规则依据。"

    def _annotate_grounding_review_summary(
        self,
        *,
        session: SessionState,
        rules_grounding: RuleGroundingSummary | None,
    ) -> bool:
        grounding_degraded = self._is_grounding_degraded(session, rules_grounding)
        if grounding_degraded and rules_grounding is not None:
            rules_grounding.review_summary = self._grounding_degraded_review_summary()
        return grounding_degraded

    def _knowledge_source_exists(self, source_id: str) -> bool:
        if self.knowledge_repository is None:
            return False
        return self.knowledge_repository.get_source(source_id) is not None

    @staticmethod
    def _extract_knowledge_source_id_from_secret_ref(ref: str) -> str | None:
        prefix = "knowledge_source:"
        if not ref.startswith(prefix):
            return None
        remainder = ref[len(prefix) :]
        if not remainder:
            return None
        return remainder.split(":", 1)[0]

    def submit_player_action(
        self,
        session_id: str,
        request: PlayerActionRequest,
    ) -> PlayerActionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="player_action_session_not_found",
                    message=message,
                    scope="player_action_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
        }
        try:
            participant = self._get_participant(session, request.actor_id, language=error_language)
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "actor_not_participant",
                error_language,
                actor_id=request.actor_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="player_action_invalid",
                    message=message,
                    scope="player_action_request",
                    **error_context,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference, session.language_preference
        )
        try:
            action_type = str(request.structured_action.get("type") or "").strip()
            if action_type in _SERVER_MANAGED_PLAYER_ACTION_TYPES:
                raise ValueError(
                    self._message(
                        "player_action_server_managed_type",
                        effective_language,
                    )
                )
            current_time = datetime.now(timezone.utc)
            visible_to = self._normalize_visible_to(
                actor_id=request.actor_id,
                visibility_scope=request.visibility_scope,
                visible_to=request.visible_to,
            )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            rules_grounding = self._ground_rules_for_action(
                actor_id=request.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                query_text=self._resolve_rules_query_text(
                    request.rules_query_text,
                    request.action_text,
                    request.structured_action,
                ),
                deterministic_resolution_required=request.deterministic_resolution_required,
            )
            grounding_degraded = self._annotate_grounding_review_summary(
                session=session,
                rules_grounding=rules_grounding,
            )

            resolved_effects, effect_contract_origin = self._resolve_action_effect_contract(
                explicit_effects=request.effects,
                structured_action=request.structured_action,
            )
            if participant.kind == ParticipantKind.AI:
                draft_action = self._build_draft_action(
                    session=session,
                    actor_id=request.actor_id,
                    actor_type=ActorType.INVESTIGATOR,
                    visibility_scope=request.visibility_scope,
                    visible_to=visible_to,
                    draft_text=request.action_text,
                    structured_action=request.structured_action,
                    effects=resolved_effects,
                    effect_contract_origin=effect_contract_origin,
                    rationale_summary=request.rationale_summary
                    or self._message("draft_rationale", effective_language),
                    rules_grounding=rules_grounding,
                    language=effective_language,
                    behavior_context=self._get_behavior_context(session, request.actor_id),
                    current_time=current_time,
                )
                session.draft_actions.append(draft_action)
                session.state_version += 1
                session.updated_at = current_time
                self._append_audit_log(
                    session,
                    action=AuditActionType.DRAFT_CREATED,
                    actor_id=request.actor_id,
                    subject_id=draft_action.draft_id,
                    current_time=current_time,
                    details={
                        "origin": "player_action",
                        "risk_level": draft_action.risk_level.value,
                        "requires_explicit_approval": draft_action.requires_explicit_approval,
                    },
                )
                self._save_session(
                    session,
                    expected_version=expected_version,
                    reason="player_action_draft",
                    language=effective_language,
                )
                return PlayerActionResponse(
                    message=self._message("draft_recorded", effective_language),
                    session_id=session.session_id,
                    state_version=session.state_version,
                    language_preference=effective_language,
                    grounding_degraded=grounding_degraded,
                    draft_action=draft_action,
                )

            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.HUMAN_PLAYER,
                actor_id=request.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=request.visibility_scope,
                visible_to=visible_to,
                text=request.action_text,
                structured_action=request.structured_action,
                effects=resolved_effects,
                effect_contract_origin=effect_contract_origin,
                rules_grounding=rules_grounding,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.PLAYER_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="player_action",
                language=effective_language,
            )
            return PlayerActionResponse(
                message=self._message("player_action_recorded", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                grounding_degraded=grounding_degraded,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                effective_language,
                session_id=session.session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="player_action_target_not_found",
                    message=message,
                    scope="player_action_execution",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="player_action_state_conflict",
                    message=message,
                    scope="player_action_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "invalid_scene_transition",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="player_action_invalid",
                    message=message,
                    scope="player_action_execution",
                    **error_context,
                )
            ) from exc

    def perform_investigator_skill_check(
        self,
        session_id: str,
        request: InvestigatorSkillCheckRequest,
    ) -> InvestigatorSkillCheckResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="skill_check_session_not_found",
                    message=message,
                    scope="skill_check_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "skill_name": request.skill_name,
        }
        try:
            participant = self._get_participant(session, request.actor_id, language=error_language)
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "actor_not_participant",
                error_language,
                actor_id=request.actor_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="skill_check_invalid",
                    message=message,
                    scope="skill_check_request",
                    **error_context,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("skill_check_session_completed", effective_language))
            self._require_no_active_development_phase(session, effective_language)

            current_time = datetime.now(timezone.utc)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            visibility_scope, visible_to = self._resolve_rule_check_receipt_visibility(
                session=session,
                actor_id=request.actor_id,
                source_player_action_id=request.source_player_action_id,
            )

            normalized_skill_name = request.skill_name.strip()
            character_state = session.character_states.get(request.actor_id)
            skill_scores = self._current_skill_scores(participant, character_state)
            if not skill_scores:
                raise ValueError(self._message("skill_check_no_skills", effective_language))
            if normalized_skill_name not in skill_scores:
                raise ValueError(
                    self._message(
                        "skill_check_skill_not_found",
                        effective_language,
                        skill_name=normalized_skill_name,
                    )
                )

            skill_value = int(skill_scores[normalized_skill_name])
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.SKILL,
                label=normalized_skill_name,
                target_value=skill_value,
                language=effective_language,
                bonus_dice=request.bonus_dice,
                penalty_dice=request.penalty_dice,
                pushed=request.pushed,
            )
            authoritative_event, authoritative_action = (
                self._record_investigator_rule_check_receipt(
                    session=session,
                    actor_id=request.actor_id,
                    check_kind=DiceCheckKind.SKILL,
                    check_label=normalized_skill_name,
                    target_value=skill_value,
                    dice_result=dice_result,
                    source_player_action_id=request.source_player_action_id,
                    visibility_scope=visibility_scope,
                    visible_to=visible_to,
                    language=effective_language,
                    current_time=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_skill_check_receipt",
                language=effective_language,
            )
            return InvestigatorSkillCheckResponse(
                message=self._message("skill_check_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                skill_name=normalized_skill_name,
                skill_value=skill_value,
                pushed=request.pushed,
                roll=dice_result.roll,
                success=dice_result.success,
                development_mark_eligible=bool(
                    authoritative_action.structured_action.get(
                        "development_mark_eligible"
                    )
                ),
                development_mark_added=bool(
                    authoritative_action.structured_action.get("development_mark_added")
                ),
                development_mark_reason=str(
                    authoritative_action.structured_action.get("development_mark_reason")
                    or ""
                )
                or None,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="skill_check_state_conflict",
                    message=message,
                    scope="skill_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "invalid_scene_transition",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="skill_check_invalid",
                    message=message,
                    scope="skill_check_request",
                    **error_context,
                )
            ) from exc

    def request_investigator_combined_skill_check(
        self,
        session_id: str,
        request: KeeperCombinedSkillCheckPromptRequest,
    ) -> KeeperCombinedSkillCheckPromptResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "target_actor_id": request.target_actor_id,
            "source_player_action_id": request.source_player_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="combined_skill_prompt_operator_not_authorized",
                message=self._message(
                    "combined_skill_prompt_operator_not_authorized",
                    effective_language,
                ),
                scope="combined_skill_prompt_permission",
                **error_context,
            ),
        )
        try:
            if session.status != SessionStatus.ACTIVE:
                raise ValueError("combined_skill_prompt_session_not_active")
            self._require_no_active_development_phase(session, effective_language)
            participant = self._get_participant(
                session,
                request.target_actor_id,
                language=effective_language,
            )
            turn_batch = inspect_player_turn(session)
            source_action = next(
                (
                    action
                    for action in turn_batch.source_actions
                    if action.action_id == request.source_player_action_id
                ),
                None,
            )
            if source_action is None:
                raise ValueError("combined_skill_prompt_source_not_pending")
            if (
                source_action.source_type != AuthoritativeActionSource.HUMAN_PLAYER
                or source_action.actor_id != request.target_actor_id
                or source_action.structured_action.get("type") != "free_text_action"
            ):
                raise ValueError("combined_skill_prompt_source_mismatch")
            if request.source_player_action_id in set(
                turn_batch.pending_draft_source_ids
            ):
                raise ConflictError("combined_skill_prompt_draft_pending")
            if any(
                receipt.structured_action.get("source_player_action_id")
                == request.source_player_action_id
                for receipt in turn_batch.rule_check_receipts
            ):
                raise ConflictError("combined_skill_prompt_receipt_exists")
            if pending_combined_skill_check_prompts(
                session.authoritative_actions,
                target_actor_id=request.target_actor_id,
            ):
                raise ConflictError("combined_skill_prompt_already_pending")
            if pending_opposed_check_prompts(
                session.authoritative_actions,
                target_actor_id=request.target_actor_id,
            ):
                raise ConflictError("combined_skill_prompt_competing_rule_prompt")

            character_state = session.character_states.get(request.target_actor_id)
            skill_scores = self._current_skill_scores(participant, character_state)
            selected_skills: list[tuple[str, int]] = []
            for skill_name in request.skill_names:
                if skill_name not in skill_scores:
                    raise ValueError("combined_skill_prompt_skill_not_found")
                skill_value = int(skill_scores[skill_name])
                if skill_value <= 0:
                    raise ValueError("combined_skill_prompt_skill_positive_required")
                selected_skills.append((skill_name, skill_value))
            aggregate_target = combined_skill_check_target(
                mode=request.resolution_mode,
                skills=selected_skills,
            )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            mode_label = (
                "任一技能成功即可"
                if request.resolution_mode
                == CombinedSkillCheckResolutionMode.ANY_SUCCESS
                else "全部技能都须成功"
            )
            skill_summary = "、".join(
                f"{skill_name} {skill_value}"
                for skill_name, skill_value in selected_skills
            )
            modifier_label = self._combined_skill_modifier_label(
                bonus_dice=request.bonus_dice,
                penalty_dice=request.penalty_dice,
                language=effective_language,
            )
            if effective_language == LanguagePreference.ZH_CN:
                prompt_text = (
                    f"Keeper 请求 {participant.display_name} 对当前行动进行组合技能检定："
                    f"{skill_summary}；{mode_label}；{modifier_label}。"
                    "参数已锁定，调查员只执行一次 d100。"
                )
            else:
                english_mode = (
                    "any selected skill may succeed"
                    if request.resolution_mode
                    == CombinedSkillCheckResolutionMode.ANY_SUCCESS
                    else "every selected skill must succeed"
                )
                prompt_text = (
                    f"The Keeper requested a combined skill check from "
                    f"{participant.display_name} for the current action: "
                    f"{skill_summary}; {english_mode}; {modifier_label}. "
                    "Parameters are locked and the investigator rolls one d100."
                )
            prompt_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[request.target_actor_id],
                text=prompt_text,
                structured_action={
                    "type": KEEPER_COMBINED_SKILL_CHECK_PROMPT_ACTION_TYPE,
                    "prompt_version": 1,
                    "target_actor_id": request.target_actor_id,
                    "source_player_action_id": request.source_player_action_id,
                    "skill_results": [
                        {"skill_name": skill_name, "skill_value": skill_value}
                        for skill_name, skill_value in selected_skills
                    ],
                    "resolution_mode": request.resolution_mode.value,
                    "aggregate_target": aggregate_target,
                    "bonus_dice": request.bonus_dice,
                    "penalty_dice": request.penalty_dice,
                    "keeper_authorized": True,
                    "requested_at_state_version": session.state_version + 1,
                    "player_parameters_locked": True,
                    "single_roll_required": True,
                    "rule_references": [
                        COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE,
                        COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE,
                        COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE,
                    ],
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            prompt_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=prompt_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=prompt_action.action_id,
                current_time=current_time,
                details={
                    "control_type": "combined_skill_prompt_created",
                    "target_actor_id": request.target_actor_id,
                    "source_player_action_id": request.source_player_action_id,
                    "resolution_mode": request.resolution_mode.value,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_combined_skill_prompt_created",
                language=effective_language,
            )
            return KeeperCombinedSkillCheckPromptResponse(
                message=self._message(
                    "combined_skill_prompt_recorded",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=request.target_actor_id,
                source_player_action_id=request.source_player_action_id,
                combined_skill_prompt_action_id=prompt_action.action_id,
                authoritative_event=prompt_event,
                authoritative_action=prompt_action,
            )
        except ConflictError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("combined_skill_prompt_")
                else "combined_skill_prompt_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="combined_skill_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("combined_skill_prompt_")
                else "combined_skill_prompt_invalid"
            )
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="combined_skill_prompt_request",
                    **error_context,
                )
            ) from exc

    def cancel_investigator_combined_skill_check(
        self,
        session_id: str,
        prompt_action_id: str,
        request: KeeperCombinedSkillCheckPromptCancelRequest,
    ) -> KeeperCombinedSkillCheckPromptCancelResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "combined_skill_prompt_action_id": prompt_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="combined_skill_prompt_operator_not_authorized",
                message=self._message(
                    "combined_skill_prompt_operator_not_authorized",
                    effective_language,
                ),
                scope="combined_skill_prompt_permission",
                **error_context,
            ),
        )
        try:
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            prompt_action = require_pending_combined_skill_check_prompt(
                session.authoritative_actions,
                prompt_action_id=prompt_action_id,
            )
            payload = prompt_action.structured_action
            target_actor_id = str(payload["target_actor_id"])
            participant = self._get_participant(
                session,
                target_actor_id,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            cancellation_text = (
                f"Keeper 已取消 {participant.display_name} 的组合技能检定请求。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"The Keeper cancelled {participant.display_name}'s "
                    "combined skill check request."
                )
            )
            cancellation_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=prompt_action.visibility_scope,
                visible_to=list(prompt_action.visible_to),
                text=cancellation_text,
                structured_action={
                    "type": KEEPER_COMBINED_SKILL_CHECK_PROMPT_CANCEL_ACTION_TYPE,
                    "combined_skill_prompt_action_id": prompt_action_id,
                    "target_actor_id": target_actor_id,
                    "source_player_action_id": str(
                        payload["source_player_action_id"]
                    ),
                    "cancelled_by_keeper": True,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            cancellation_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=cancellation_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=prompt_action_id,
                current_time=current_time,
                details={
                    "control_type": "combined_skill_prompt_cancelled",
                    "target_actor_id": target_actor_id,
                    "source_player_action_id": str(
                        payload["source_player_action_id"]
                    ),
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_combined_skill_prompt_cancelled",
                language=effective_language,
            )
            return KeeperCombinedSkillCheckPromptCancelResponse(
                message=self._message(
                    "combined_skill_prompt_cancelled",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                combined_skill_prompt_action_id=prompt_action_id,
                authoritative_event=cancellation_event,
                authoritative_action=cancellation_action,
            )
        except ConflictError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("combined_skill_prompt_")
                else "combined_skill_prompt_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="combined_skill_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("combined_skill_prompt_")
                else "combined_skill_prompt_invalid"
            )
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="combined_skill_prompt_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_combined_skill_check(
        self,
        session_id: str,
        request: InvestigatorCombinedSkillCheckRequest,
    ) -> InvestigatorCombinedSkillCheckResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="combined_skill_check_session_not_found",
                    message=message,
                    scope="combined_skill_check_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "skill_names": list(request.skill_names),
            "resolution_mode": (
                request.resolution_mode.value
                if request.resolution_mode is not None
                else None
            ),
            "combined_skill_prompt_action_id": (
                request.combined_skill_prompt_action_id
            ),
        }
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=error_language,
            )
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "actor_not_participant",
                error_language,
                actor_id=request.actor_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="combined_skill_check_invalid",
                    message=message,
                    scope="combined_skill_check_request",
                    **error_context,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(
                    self._message(
                        "combined_skill_check_session_completed",
                        effective_language,
                    )
                )
            self._require_no_active_development_phase(session, effective_language)
            current_time = datetime.now(timezone.utc)
            prompt_action = None
            if request.combined_skill_prompt_action_id is not None:
                if session.status != SessionStatus.ACTIVE:
                    raise ValueError("combined_skill_prompt_session_not_active")
                if request.expected_state_version is None:
                    raise ValueError(
                        "combined_skill_prompt_expected_version_required"
                    )
                prompt_action = require_pending_combined_skill_check_prompt(
                    session.authoritative_actions,
                    prompt_action_id=request.combined_skill_prompt_action_id,
                    target_actor_id=request.actor_id,
                )
                prompt_payload = prompt_action.structured_action
                requested_at_state_version = int(
                    prompt_payload["requested_at_state_version"]
                )
                if (
                    request.expected_state_version > session.state_version
                    or request.expected_state_version < requested_at_state_version
                ):
                    raise ConflictError("combined_skill_prompt_state_conflict")
                source_player_action_id = str(
                    prompt_payload["source_player_action_id"]
                )
                if not any(
                    action.action_id == source_player_action_id
                    for action in inspect_player_turn(session).source_actions
                ):
                    raise ConflictError("combined_skill_prompt_source_not_pending")
                raw_skill_results = prompt_payload.get("skill_results")
                if not isinstance(raw_skill_results, list):
                    raise ValueError("combined_skill_prompt_invalid")
                selected_skills = []
                for item in raw_skill_results:
                    if not isinstance(item, dict):
                        raise ValueError("combined_skill_prompt_invalid")
                    skill_name = str(item.get("skill_name") or "").strip()
                    skill_value = int(item.get("skill_value") or 0)
                    if not skill_name or skill_value <= 0:
                        raise ValueError("combined_skill_prompt_invalid")
                    selected_skills.append((skill_name, skill_value))
                if not 2 <= len(selected_skills) <= 4 or len(
                    {name.casefold() for name, _value in selected_skills}
                ) != len(selected_skills):
                    raise ValueError("combined_skill_prompt_invalid")
                resolution_mode = CombinedSkillCheckResolutionMode(
                    str(prompt_payload["resolution_mode"])
                )
                bonus_dice = int(prompt_payload.get("bonus_dice") or 0)
                penalty_dice = int(prompt_payload.get("penalty_dice") or 0)
                if (
                    bonus_dice < 0
                    or bonus_dice > 2
                    or penalty_dice < 0
                    or penalty_dice > 2
                    or (bonus_dice and penalty_dice)
                ):
                    raise ValueError("combined_skill_prompt_invalid")
                expected_version = session.state_version
                keeper_instruction_source = "persisted_keeper_prompt"
                player_parameters_locked = True
            else:
                if not request.keeper_instruction_confirmed:
                    raise ValueError(
                        self._message(
                            "combined_skill_check_keeper_instruction_required",
                            effective_language,
                        )
                    )
                if request.resolution_mode is None:
                    raise ValueError("combined_skill_prompt_invalid")
                expected_version = self._resolve_mutation_expected_version(
                    session,
                    request.expected_state_version,
                    language=effective_language,
                )
                source_player_action_id = request.source_player_action_id
                resolution_mode = request.resolution_mode
                bonus_dice = request.bonus_dice
                penalty_dice = request.penalty_dice
                character_state = session.character_states.get(request.actor_id)
                skill_scores = self._current_skill_scores(
                    participant,
                    character_state,
                )
                if not skill_scores:
                    raise ValueError(
                        self._message(
                            "combined_skill_check_no_skills",
                            effective_language,
                        )
                    )
                selected_skills = []
                for skill_name in request.skill_names:
                    if skill_name not in skill_scores:
                        raise ValueError(
                            self._message(
                                "combined_skill_check_skill_not_found",
                                effective_language,
                                skill_name=skill_name,
                            )
                        )
                    skill_value = int(skill_scores[skill_name])
                    if skill_value <= 0:
                        raise ValueError(
                            self._message(
                                "combined_skill_check_skill_positive_required",
                                effective_language,
                                skill_name=skill_name,
                            )
                        )
                    selected_skills.append((skill_name, skill_value))
                keeper_instruction_source = "investigator_attestation"
                player_parameters_locked = False

            visibility_scope, visible_to = self._resolve_rule_check_receipt_visibility(
                session=session,
                actor_id=request.actor_id,
                source_player_action_id=source_player_action_id,
            )
            aggregate_target = combined_skill_check_target(
                mode=resolution_mode,
                skills=selected_skills,
            )
            check_label = " + ".join(skill_name for skill_name, _value in selected_skills)
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.COMBINED_SKILL,
                label=check_label,
                target_value=aggregate_target,
                language=effective_language,
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                pushed=False,
            )
            combined_result = evaluate_combined_skill_check(
                mode=resolution_mode,
                skills=selected_skills,
                roll_total=dice_result.roll.total,
            )
            normalized_roll = dice_result.roll.model_copy(
                update={
                    "target": aggregate_target,
                    "outcome": evaluate_d100_roll(
                        dice_result.roll.total,
                        aggregate_target,
                    ),
                }
            )
            normalized_dice_result = dice_result.model_copy(
                update={
                    "roll": normalized_roll,
                    "success": combined_result.aggregate_success,
                    "pushed": False,
                }
            )
            skill_results = [
                CombinedSkillCheckSkillResult(
                    skill_name=result.skill_name,
                    skill_value=result.skill_value,
                    outcome=result.outcome,
                    success=result.success,
                )
                for result in combined_result.skill_results
            ]
            mode_label = (
                "任一技能成功即可"
                if resolution_mode
                == CombinedSkillCheckResolutionMode.ANY_SUCCESS
                else "全部技能都须成功"
            )
            if effective_language == LanguagePreference.ZH_CN:
                skill_summary = "；".join(
                    f"{result.skill_name} {result.skill_value}："
                    f"{self._rule_check_outcome_label(result.outcome.value, language=effective_language)}"
                    for result in skill_results
                )
                receipt_text = (
                    f"组合技能检定（Keeper 指定{mode_label}）：一次掷骰 "
                    f"{normalized_roll.total}；{skill_summary}；"
                    f"聚合结果：{'成功' if combined_result.aggregate_success else '失败'}。"
                    "规则结果已记录；叙事与线索后果仍待 Keeper 审查。"
                )
            else:
                english_mode = (
                    "any selected skill may succeed"
                    if resolution_mode
                    == CombinedSkillCheckResolutionMode.ANY_SUCCESS
                    else "every selected skill must succeed"
                )
                skill_summary = "; ".join(
                    f"{result.skill_name} {result.skill_value}: "
                    f"{self._rule_check_outcome_label(result.outcome.value, language=effective_language)}"
                    for result in skill_results
                )
                receipt_text = (
                    f"Combined skill check (Keeper specified {english_mode}): one roll "
                    f"{normalized_roll.total}; {skill_summary}; aggregate "
                    f"{'success' if combined_result.aggregate_success else 'failure'}. "
                    "The deterministic result is recorded; narrative and clue consequences still require Keeper review."
                )

            authoritative_event, authoritative_action = (
                self._record_investigator_rule_check_receipt(
                    session=session,
                    actor_id=request.actor_id,
                    check_kind=DiceCheckKind.COMBINED_SKILL,
                    check_label=check_label,
                    target_value=aggregate_target,
                    dice_result=normalized_dice_result,
                    source_player_action_id=source_player_action_id,
                    visibility_scope=visibility_scope,
                    visible_to=visible_to,
                    language=effective_language,
                    current_time=current_time,
                    receipt_text_override=receipt_text,
                    structured_action_updates={
                        "combined_skill_check": True,
                        "resolution_mode": resolution_mode.value,
                        "skill_results": [
                            result.model_dump(mode="json") for result in skill_results
                        ],
                        "aggregate_target": aggregate_target,
                        "aggregate_success": combined_result.aggregate_success,
                        "single_roll_reused": True,
                        "roll_count": 1,
                        "keeper_instruction_confirmed": True,
                        "keeper_instruction_source": keeper_instruction_source,
                        "keeper_mode_reported_by_investigator": (
                            prompt_action is None
                        ),
                        "player_parameters_locked": player_parameters_locked,
                        **(
                            {
                                "combined_skill_prompt_action_id": (
                                    prompt_action.action_id
                                )
                            }
                            if prompt_action is not None
                            else {}
                        ),
                        "luck_spend_supported": False,
                        "pushed_check_supported": False,
                        "automatic_consequence_applied": False,
                        "rule_references": [
                            COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE,
                            COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE,
                            COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE,
                        ],
                    },
                    development_skill_results=[
                        (result.skill_name, result.skill_value, result.success)
                        for result in skill_results
                    ],
                )
            )
            development_mark_results = [
                CombinedSkillDevelopmentMarkResult.model_validate(item)
                for item in authoritative_action.structured_action.get(
                    "development_mark_results",
                    [],
                )
            ]
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_combined_skill_check_receipt",
                language=effective_language,
            )
            return InvestigatorCombinedSkillCheckResponse(
                message=self._message(
                    "combined_skill_check_recorded",
                    effective_language,
                ),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                check_label=check_label,
                resolution_mode=resolution_mode,
                aggregate_target=aggregate_target,
                skill_results=skill_results,
                roll=normalized_roll,
                success=combined_result.aggregate_success,
                roll_count=1,
                keeper_instruction_confirmed=True,
                keeper_instruction_source=keeper_instruction_source,
                player_parameters_locked=player_parameters_locked,
                combined_skill_prompt_action_id=(
                    prompt_action.action_id if prompt_action is not None else None
                ),
                development_mark_results=development_mark_results,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except PermissionError as exc:
            raise PermissionError(
                build_session_action_error_detail(
                    code="combined_skill_prompt_target_mismatch",
                    message=self._message(
                        "combined_skill_prompt_target_mismatch",
                        effective_language,
                    ),
                    scope="combined_skill_prompt_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                marker
                if marker.startswith("combined_skill_prompt_")
                else "combined_skill_check_state_conflict"
            )
            message = self._message(code, effective_language)
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="combined_skill_check_state",
                    **error_context,
                )
            ) from exc
        except (KeyError, TypeError, ValueError) as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                marker
                if marker.startswith("combined_skill_prompt_")
                else "combined_skill_check_invalid"
            )
            message = (
                self._message(code, effective_language)
                if code.startswith("combined_skill_prompt_")
                else (
                    marker
                    if marker and not marker.startswith("combined_skill_")
                    else self._message(code, effective_language)
                )
            )
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="combined_skill_check_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_attribute_check(
        self,
        session_id: str,
        request: InvestigatorAttributeCheckRequest,
    ) -> InvestigatorAttributeCheckResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="attribute_check_session_not_found",
                    message=message,
                    scope="attribute_check_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "attribute_name": request.attribute_name,
        }
        try:
            participant = self._get_participant(session, request.actor_id, language=error_language)
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "actor_not_participant",
                error_language,
                actor_id=request.actor_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="attribute_check_invalid",
                    message=message,
                    scope="attribute_check_request",
                    **error_context,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("attribute_check_session_completed", effective_language))
            self._require_no_active_development_phase(session, effective_language)

            current_time = datetime.now(timezone.utc)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            visibility_scope, visible_to = self._resolve_rule_check_receipt_visibility(
                session=session,
                actor_id=request.actor_id,
                source_player_action_id=request.source_player_action_id,
            )

            normalized_attribute_name = request.attribute_name.strip()
            attribute_scores = participant.character.attributes.model_dump(mode="json")
            if normalized_attribute_name not in attribute_scores:
                raise ValueError(
                    self._message(
                        "attribute_check_attribute_not_found",
                        effective_language,
                        attribute_name=normalized_attribute_name,
                    )
                )

            attribute_value = int(attribute_scores[normalized_attribute_name])
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.ATTRIBUTE,
                label=self._attribute_check_label(normalized_attribute_name),
                target_value=attribute_value,
                language=effective_language,
                bonus_dice=request.bonus_dice,
                penalty_dice=request.penalty_dice,
                pushed=request.pushed,
            )
            authoritative_event, authoritative_action = (
                self._record_investigator_rule_check_receipt(
                    session=session,
                    actor_id=request.actor_id,
                    check_kind=DiceCheckKind.ATTRIBUTE,
                    check_label=self._attribute_check_label(normalized_attribute_name),
                    target_value=attribute_value,
                    dice_result=dice_result,
                    source_player_action_id=request.source_player_action_id,
                    visibility_scope=visibility_scope,
                    visible_to=visible_to,
                    language=effective_language,
                    current_time=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_attribute_check_receipt",
                language=effective_language,
            )
            return InvestigatorAttributeCheckResponse(
                message=self._message("attribute_check_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                attribute_name=normalized_attribute_name,
                attribute_value=attribute_value,
                pushed=request.pushed,
                roll=dice_result.roll,
                success=dice_result.success,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="attribute_check_state_conflict",
                    message=message,
                    scope="attribute_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "invalid_scene_transition",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="attribute_check_invalid",
                    message=message,
                    scope="attribute_check_request",
                    **error_context,
                )
            ) from exc

    def spend_investigator_luck(
        self,
        session_id: str,
        request: InvestigatorLuckSpendRequest,
    ) -> InvestigatorLuckSpendResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="luck_spend_session_not_found",
                    message=message,
                    scope="luck_spend_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "rule_check_receipt_action_id": request.rule_check_receipt_action_id,
        }
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("luck_spend_session_completed")
            self._require_no_active_development_phase(session, effective_language)
            current_time = datetime.now(timezone.utc)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            character_state = self._ensure_character_state(
                session,
                actor_id=request.actor_id,
                current_time=current_time,
                language=effective_language,
            )
            previous_luck = int(character_state.current_luck)
            opportunity = require_luck_spend_opportunity(
                session.authoritative_actions,
                receipt_action_id=request.rule_check_receipt_action_id,
                actor_id=request.actor_id,
                current_luck=previous_luck,
            )
            receipt = opportunity.receipt
            receipt_payload = receipt.structured_action
            current_luck = previous_luck - opportunity.luck_cost
            if effective_language == LanguagePreference.ZH_CN:
                receipt_text = (
                    f"{participant.display_name} 为“{receipt_payload.get('check_label') or '检定'}”"
                    f"消耗 {opportunity.luck_cost} 点幸运："
                    f"{opportunity.original_roll_total}/{opportunity.target_value} 调整为 "
                    f"{opportunity.target_value}/{opportunity.target_value}，普通成功。"
                    f"幸运 {previous_luck} → {current_luck}；规则结果已记录，"
                    "叙事后果仍待 Keeper 审查。"
                )
            else:
                receipt_text = (
                    f"{participant.display_name} spent {opportunity.luck_cost} Luck on "
                    f"{receipt_payload.get('check_label') or 'the check'}: "
                    f"{opportunity.original_roll_total}/{opportunity.target_value} became "
                    f"{opportunity.target_value}/{opportunity.target_value}, regular success. "
                    f"Luck {previous_luck} -> {current_luck}. The rule result is recorded; "
                    "narrative consequences still require Keeper review."
                )
            structured_action = {
                "type": DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
                "receipt_version": 1,
                "rule_check_receipt_action_id": receipt.action_id,
                "source_player_action_id": receipt_payload.get(
                    "source_player_action_id"
                ),
                "check_kind": str(receipt_payload.get("check_kind") or ""),
                "check_label": str(receipt_payload.get("check_label") or ""),
                "target_value": opportunity.target_value,
                "roll": dict(receipt_payload.get("roll") or {}),
                "original_roll_total": opportunity.original_roll_total,
                "original_outcome": str(
                    (receipt_payload.get("roll") or {}).get("outcome") or ""
                ),
                "effective_roll_total": opportunity.target_value,
                "effective_outcome": "success",
                "success": True,
                "pushed": False,
                "bonus_dice": int(receipt_payload.get("bonus_dice") or 0),
                "penalty_dice": int(receipt_payload.get("penalty_dice") or 0),
                "luck_spent": opportunity.luck_cost,
                "previous_luck": previous_luck,
                "current_luck": current_luck,
                "player_parameters_locked": True,
                "deterministic_rule_receipt": True,
                "deterministic_state_change_applied": True,
                "narrative_consequence_applied": False,
                "keeper_review_required_for_consequence": True,
                "fail_forward_required": False,
            }
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.HUMAN_PLAYER,
                actor_id=request.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=receipt.visibility_scope,
                visible_to=list(receipt.visible_to),
                text=receipt_text,
                structured_action=structured_action,
                effects=ActionEffects(
                    character_stat_effects=[
                        CharacterStatEffect(
                            actor_id=request.actor_id,
                            current_luck=current_luck,
                        )
                    ]
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.PLAYER_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_luck_spent",
                language=effective_language,
            )
            return InvestigatorLuckSpendResponse(
                message=self._message("luck_spend_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                check_kind=str(receipt_payload["check_kind"]),
                check_label=str(receipt_payload["check_label"]),
                target_value=opportunity.target_value,
                original_roll_total=opportunity.original_roll_total,
                effective_roll_total=opportunity.target_value,
                luck_spent=opportunity.luck_cost,
                previous_luck=previous_luck,
                current_luck=current_luck,
                rule_check_receipt_action_id=receipt.action_id,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except PermissionError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            raise PermissionError(
                build_session_action_error_detail(
                    code="luck_spend_receipt_actor_mismatch",
                    message=self._message(
                        "luck_spend_receipt_actor_mismatch",
                        effective_language,
                    ),
                    scope="luck_spend_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "luck_spend_already_resolved"
                if marker == "luck_spend_receipt_already_resolved"
                else "luck_spend_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="luck_spend_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "luck_spend_receipt_not_found",
                "luck_spend_receipt_not_eligible",
                "luck_spend_insufficient_luck",
                "luck_spend_session_completed",
            } else "luck_spend_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="luck_spend_request",
                    **error_context,
                )
            ) from exc

    def request_investigator_pushed_check(
        self,
        session_id: str,
        request: InvestigatorPushCheckRequest,
    ) -> InvestigatorPushCheckRequestResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "rule_check_receipt_action_id": request.rule_check_receipt_action_id,
        }
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("push_check_session_completed")
            self._require_no_active_development_phase(session, effective_language)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            receipt = require_pushable_rule_check_receipt(
                session.authoritative_actions,
                receipt_action_id=request.rule_check_receipt_action_id,
                actor_id=request.actor_id,
            )
            justification = request.justification.strip()
            payload = receipt.structured_action
            current_time = datetime.now(timezone.utc)
            request_text = (
                f"{participant.display_name} 希望以“{justification}”孤注一掷，"
                f"重试失败的{payload['check_label']}检定；等待 Keeper 锁定失败后果。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"{participant.display_name} requested a pushed retry of the failed "
                    f"{payload['check_label']} check by \"{justification}\"; Keeper must "
                    "lock the failure consequence first."
                )
            )
            push_request = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.HUMAN_PLAYER,
                actor_id=request.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[request.actor_id],
                text=request_text,
                structured_action={
                    "type": INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
                    "request_version": 1,
                    "target_actor_id": request.actor_id,
                    "rule_check_receipt_action_id": receipt.action_id,
                    "source_player_action_id": payload.get("source_player_action_id"),
                    "check_kind": payload["check_kind"],
                    "check_label": payload["check_label"],
                    "target_value": payload["target_value"],
                    "bonus_dice": payload.get("bonus_dice", 0),
                    "penalty_dice": payload.get("penalty_dice", 0),
                    "original_roll": payload.get("roll"),
                    "justification": justification,
                    "keeper_decision_required": True,
                    "requested_at_state_version": session.state_version + 1,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=push_request,
                event_type=EventType.PLAYER_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_push_check_requested",
                language=effective_language,
            )
            return InvestigatorPushCheckRequestResponse(
                message=self._message("push_check_requested", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                rule_check_receipt_action_id=receipt.action_id,
                push_request_action_id=push_request.action_id,
                authoritative_event=authoritative_event,
                authoritative_action=push_request,
            )
        except PermissionError as exc:
            raise PermissionError(
                build_session_action_error_detail(
                    code="push_check_receipt_actor_mismatch",
                    message=self._message(
                        "push_check_receipt_actor_mismatch",
                        effective_language,
                    ),
                    scope="push_check_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "push_check_already_requested"
                if marker == "push_check_already_requested"
                else "push_check_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "push_check_receipt_not_found",
                "push_check_receipt_not_eligible",
                "push_check_session_completed",
            } else "push_check_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_request",
                    **error_context,
                )
            ) from exc

    def decide_investigator_pushed_check(
        self,
        session_id: str,
        request: KeeperPushCheckDecisionRequest,
        *,
        push_request_action_id: str,
    ) -> KeeperPushCheckDecisionResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "push_request_action_id": push_request_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="push_check_operator_not_authorized",
                message=self._message(
                    "push_check_operator_not_authorized",
                    effective_language,
                ),
                scope="push_check_permission",
                **error_context,
            ),
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("push_check_session_completed")
            self._require_no_active_development_phase(session, effective_language)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            push_request = require_pending_push_check_request(
                session.authoritative_actions,
                push_request_action_id=push_request_action_id,
            )
            request_payload = push_request.structured_action
            target_actor_id = str(request_payload["target_actor_id"])
            target = self._get_participant(
                session,
                target_actor_id,
                language=effective_language,
            )
            receipt = rule_check_receipt_by_id(
                session.authoritative_actions,
                str(request_payload["rule_check_receipt_action_id"]),
            )
            failure_consequence = (request.failure_consequence or "").strip()
            approved = request.decision == KeeperPushCheckDecision.APPROVE
            decision_type = (
                KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE
                if approved
                else KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE
            )
            current_time = datetime.now(timezone.utc)
            if effective_language == LanguagePreference.ZH_CN:
                decision_text = (
                    f"Keeper 已批准 {target.display_name} 孤注一掷重试"
                    f"{request_payload['check_label']}；若再次失败，后果为："
                    f"{failure_consequence}。"
                    if approved
                    else f"Keeper 已拒绝 {target.display_name} 的孤注一掷请求。"
                )
            else:
                decision_text = (
                    f"Keeper approved {target.display_name}'s pushed "
                    f"{request_payload['check_label']} retry. On another failure: "
                    f"{failure_consequence}."
                    if approved
                    else f"Keeper rejected {target.display_name}'s pushed check request."
                )
            decision_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[target_actor_id],
                text=decision_text,
                structured_action={
                    "type": decision_type,
                    "decision_version": 1,
                    "decision": request.decision.value,
                    "target_actor_id": target_actor_id,
                    "push_request_action_id": push_request.action_id,
                    "rule_check_receipt_action_id": receipt.action_id,
                    "source_player_action_id": request_payload.get(
                        "source_player_action_id"
                    ),
                    "check_kind": request_payload["check_kind"],
                    "check_label": request_payload["check_label"],
                    "target_value": request_payload["target_value"],
                    "bonus_dice": request_payload.get("bonus_dice", 0),
                    "penalty_dice": request_payload.get("penalty_dice", 0),
                    "failure_consequence": failure_consequence or None,
                    "player_parameters_locked": approved,
                    "authorized_at_state_version": (
                        session.state_version + 1 if approved else None
                    ),
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=decision_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=push_request.action_id,
                current_time=current_time,
                details={
                    "control_type": "push_check_decision",
                    "decision": request.decision.value,
                    "target_actor_id": target_actor_id,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason=f"keeper_push_check_{request.decision.value}",
                language=effective_language,
            )
            return KeeperPushCheckDecisionResponse(
                message=self._message(
                    "push_check_authorized" if approved else "push_check_rejected",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                push_request_action_id=push_request.action_id,
                decision=request.decision,
                authoritative_event=authoritative_event,
                authoritative_action=decision_action,
            )
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "push_check_request_already_decided"
                if marker == "push_check_request_already_decided"
                else "push_check_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "push_check_request_not_found",
                "push_check_session_completed",
            } else "push_check_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_decision",
                    **error_context,
                )
            ) from exc

    def cancel_investigator_pushed_check_authorization(
        self,
        session_id: str,
        request: KeeperPushCheckAuthorizationCancelRequest,
        *,
        push_authorization_action_id: str,
    ) -> KeeperPushCheckAuthorizationCancelResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "push_authorization_action_id": push_authorization_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="push_check_operator_not_authorized",
                message=self._message(
                    "push_check_operator_not_authorized",
                    effective_language,
                ),
                scope="push_check_permission",
                **error_context,
            ),
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("push_check_session_completed")
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            authorization = require_pending_push_check_authorization(
                session.authoritative_actions,
                authorization_action_id=push_authorization_action_id,
            )
            authorization_payload = authorization.structured_action
            target_actor_id = str(authorization_payload["target_actor_id"])
            target = self._get_participant(
                session,
                target_actor_id,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            cancellation_text = (
                f"Keeper 已撤销 {target.display_name} 的孤注一掷授权；没有进行重掷或应用失败后果。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"Keeper withdrew {target.display_name}'s pushed-check authorization; "
                    "no reroll or failure consequence was applied."
                )
            )
            cancellation_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[target_actor_id],
                text=cancellation_text,
                structured_action={
                    "type": KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
                    "cancellation_version": 1,
                    "target_actor_id": target_actor_id,
                    "push_request_action_id": authorization_payload[
                        "push_request_action_id"
                    ],
                    "rule_check_receipt_action_id": authorization_payload[
                        "rule_check_receipt_action_id"
                    ],
                    "push_authorization_action_id": authorization.action_id,
                    "failure_consequence_applied": False,
                    "reroll_performed": False,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=cancellation_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=authorization.action_id,
                current_time=current_time,
                details={
                    "control_type": "push_check_authorization_cancelled",
                    "target_actor_id": target_actor_id,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_push_check_authorization_cancelled",
                language=effective_language,
            )
            return KeeperPushCheckAuthorizationCancelResponse(
                message=self._message(
                    "push_check_authorization_cancelled",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                push_authorization_action_id=authorization.action_id,
                authoritative_event=authoritative_event,
                authoritative_action=cancellation_action,
            )
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "push_check_authorization_already_consumed"
                if marker == "push_check_authorization_already_consumed"
                else "push_check_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "push_check_authorization_not_found",
                "push_check_session_completed",
            } else "push_check_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_cancellation",
                    **error_context,
                )
            ) from exc

    def request_investigator_clue_share(
        self,
        session_id: str,
        request: InvestigatorClueShareRequest,
    ) -> InvestigatorClueShareRequestResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "clue_id": request.clue_id,
            "target_actor_ids": request.target_actor_ids,
        }
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=effective_language,
            )
            if participant.kind != ParticipantKind.HUMAN:
                raise PermissionError("clue_share_human_investigator_required")
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("clue_share_session_completed")
            if session.status != SessionStatus.ACTIVE:
                raise ValueError("clue_share_session_not_active")
            self._require_no_active_development_phase(session, effective_language)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            clue = self._find_clue(
                session,
                clue_id=request.clue_id,
                clue_title=None,
            )
            if (
                clue is None
                or clue.status == ClueProgressState.UNDISCOVERED
                or not self._clue_visible_to_actor(
                    clue,
                    actor_id=request.actor_id,
                )
            ):
                raise PermissionError("clue_share_clue_not_visible")
            target_actor_ids = self._normalize_actor_ids_for_session(
                session,
                request.target_actor_ids,
                language=effective_language,
            )
            if request.actor_id in target_actor_ids:
                raise ValueError("clue_share_self_target")
            already_visible = [
                actor_id
                for actor_id in target_actor_ids
                if self._clue_visible_to_actor(clue, actor_id=actor_id)
            ]
            if already_visible:
                raise ValueError("clue_share_target_already_visible")
            if matching_pending_clue_share_request(
                session.authoritative_actions,
                actor_id=request.actor_id,
                clue_id=clue.clue_id,
                target_actor_ids=target_actor_ids,
            ) is not None:
                raise ConflictError("clue_share_duplicate_pending")

            target_names = [
                self._get_participant(
                    session,
                    actor_id,
                    language=effective_language,
                ).display_name
                for actor_id in target_actor_ids
            ]
            current_time = datetime.now(timezone.utc)
            if effective_language == LanguagePreference.ZH_CN:
                request_text = (
                    f"{participant.display_name} 请求把线索“{clue.title}”定向分享给"
                    f"{'、'.join(target_names)}；等待 Keeper 确认后才会改变可见范围。"
                )
            else:
                request_text = (
                    f"{participant.display_name} requested to share clue "
                    f'"{clue.title}" with {", ".join(target_names)}; visibility '
                    "will not change until Keeper approval."
                )
            request_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.HUMAN_PLAYER,
                actor_id=request.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[request.actor_id],
                text=request_text,
                structured_action={
                    "type": INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
                    "request_version": 1,
                    "source_actor_id": request.actor_id,
                    "clue_id": clue.clue_id,
                    "clue_title": clue.title,
                    "target_actor_ids": target_actor_ids,
                    "share_note": request.share_note,
                    "keeper_decision_required": True,
                    "visibility_changed": False,
                    "requested_at_state_version": session.state_version + 1,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=request_action,
                event_type=EventType.PLAYER_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_clue_share_requested",
                language=effective_language,
            )
            return InvestigatorClueShareRequestResponse(
                message=self._message("clue_share_requested", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                clue_id=clue.clue_id,
                target_actor_ids=target_actor_ids,
                clue_share_request_action_id=request_action.action_id,
                authoritative_event=authoritative_event,
                authoritative_action=request_action,
            )
        except PermissionError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "clue_share_human_investigator_required",
                "clue_share_clue_not_visible",
            } else "clue_share_permission_denied"
            raise PermissionError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="clue_share_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "clue_share_duplicate_pending"
                if marker == "clue_share_duplicate_pending"
                else "clue_share_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="clue_share_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "clue_share_session_completed",
                "clue_share_session_not_active",
                "clue_share_self_target",
                "clue_share_target_already_visible",
            } else "clue_share_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="clue_share_request",
                    **error_context,
                )
            ) from exc

    def decide_investigator_clue_share(
        self,
        session_id: str,
        request: KeeperClueShareDecisionRequest,
        *,
        clue_share_request_action_id: str,
    ) -> KeeperClueShareDecisionResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "clue_share_request_action_id": clue_share_request_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="clue_share_operator_not_authorized",
                message=self._message(
                    "clue_share_operator_not_authorized",
                    effective_language,
                ),
                scope="clue_share_permission",
                **error_context,
            ),
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("clue_share_session_completed")
            if session.status != SessionStatus.ACTIVE:
                raise ValueError("clue_share_session_not_active")
            self._require_no_active_development_phase(session, effective_language)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            request_action = require_pending_clue_share_request(
                session.authoritative_actions,
                clue_share_request_action_id=clue_share_request_action_id,
            )
            request_payload = request_action.structured_action
            source_actor_id = str(request_payload.get("source_actor_id") or "")
            source = self._get_participant(
                session,
                source_actor_id,
                language=effective_language,
            )
            clue_id = str(request_payload.get("clue_id") or "")
            clue = self._find_clue(session, clue_id=clue_id, clue_title=None)
            if (
                clue is None
                or clue.status == ClueProgressState.UNDISCOVERED
                or not self._clue_visible_to_actor(clue, actor_id=source_actor_id)
            ):
                raise PermissionError("clue_share_clue_not_visible")
            target_actor_ids = self._normalize_actor_ids_for_session(
                session,
                request_payload.get("target_actor_ids"),
                language=effective_language,
            )
            if source_actor_id in target_actor_ids or not target_actor_ids:
                raise ValueError("clue_share_invalid")
            target_names = [
                self._get_participant(
                    session,
                    actor_id,
                    language=effective_language,
                ).display_name
                for actor_id in target_actor_ids
            ]
            approved = request.decision == KeeperClueShareDecision.APPROVE
            if approved and any(
                self._clue_visible_to_actor(clue, actor_id=actor_id)
                for actor_id in target_actor_ids
            ):
                raise ConflictError("clue_share_target_already_visible")

            action_type = (
                KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE
                if approved
                else KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE
            )
            visible_to = (
                [source_actor_id, *target_actor_ids]
                if approved
                else [source_actor_id]
            )
            visibility_scope = (
                VisibilityScope.SHARED_SUBSET
                if approved
                else VisibilityScope.INVESTIGATOR_PRIVATE
            )
            effects = ActionEffects(
                clue_state_effects=[
                    ClueStateEffect(
                        clue_id=clue.clue_id,
                        visibility_scope=VisibilityScope.SHARED_SUBSET,
                        add_visible_to=target_actor_ids,
                    )
                ]
                if approved
                else []
            )
            current_time = datetime.now(timezone.utc)
            if effective_language == LanguagePreference.ZH_CN:
                decision_text = (
                    f"Keeper 已批准 {source.display_name} 把线索“{clue.title}”"
                    f"定向分享给{'、'.join(target_names)}。"
                    if approved
                    else (
                        f"Keeper 已拒绝 {source.display_name} 分享线索"
                        f"“{clue.title}”的请求；可见范围未改变。"
                    )
                )
            else:
                decision_text = (
                    f"Keeper approved {source.display_name}'s targeted sharing of "
                    f'clue "{clue.title}" with {", ".join(target_names)}.'
                    if approved
                    else (
                        f"Keeper rejected {source.display_name}'s request to share "
                        f'clue "{clue.title}"; visibility did not change.'
                    )
                )
            decision_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=visibility_scope,
                visible_to=visible_to,
                text=decision_text,
                structured_action={
                    "type": action_type,
                    "decision_version": 1,
                    "decision": request.decision.value,
                    "clue_share_request_action_id": request_action.action_id,
                    "source_actor_id": source_actor_id,
                    "clue_id": clue.clue_id,
                    "clue_title": clue.title,
                    "target_actor_ids": target_actor_ids,
                    "keeper_note": request.keeper_note,
                    "visibility_changed": approved,
                    "approved_at_state_version": (
                        session.state_version + 1 if approved else None
                    ),
                },
                effects=effects,
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = (
                self._apply_authoritative_action(
                    session=session,
                    authoritative_action=decision_action,
                    event_type=EventType.MANUAL_ACTION,
                    language=effective_language,
                    current_time=current_time,
                )
                if approved
                else self._append_authoritative_fact(
                    session=session,
                    authoritative_action=decision_action,
                    event_type=EventType.MANUAL_ACTION,
                    current_time=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=request_action.action_id,
                current_time=current_time,
                details={
                    "control_type": "investigator_clue_share_decision",
                    "decision": request.decision.value,
                    "source_actor_id": source_actor_id,
                    "clue_id": clue.clue_id,
                    "target_actor_ids": target_actor_ids,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason=f"keeper_clue_share_{request.decision.value}",
                language=effective_language,
            )
            return KeeperClueShareDecisionResponse(
                message=self._message(
                    "clue_share_approved" if approved else "clue_share_rejected",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                clue_share_request_action_id=request_action.action_id,
                decision=request.decision,
                clue=clue,
                authoritative_event=authoritative_event,
                authoritative_action=decision_action,
            )
        except PermissionError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                marker
                if marker == "clue_share_clue_not_visible"
                else "clue_share_permission_denied"
            )
            raise PermissionError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="clue_share_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "clue_share_request_already_decided",
                "clue_share_target_already_visible",
            } else "clue_share_state_conflict"
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="clue_share_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "clue_share_request_not_found",
                "clue_share_session_completed",
                "clue_share_session_not_active",
            } else "clue_share_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="clue_share_decision",
                    **error_context,
                )
            ) from exc

    def perform_investigator_pushed_check(
        self,
        session_id: str,
        request: InvestigatorPushedCheckExecutionRequest,
    ) -> InvestigatorPushedCheckExecutionResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "push_authorization_action_id": request.push_authorization_action_id,
        }
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("push_check_session_completed")
            self._require_no_active_development_phase(session, effective_language)
            if request.expected_state_version is None:
                raise ValueError("push_check_expected_version_required")
            authorization = require_pending_push_check_authorization(
                session.authoritative_actions,
                authorization_action_id=request.push_authorization_action_id,
                actor_id=request.actor_id,
            )
            payload = authorization.structured_action
            authorized_at_state_version = int(
                payload["authorized_at_state_version"]
            )
            if (
                request.expected_state_version > session.state_version
                or request.expected_state_version < authorized_at_state_version
            ):
                raise ConflictError("push_check_state_conflict")
            expected_version = session.state_version
            receipt = rule_check_receipt_by_id(
                session.authoritative_actions,
                str(payload["rule_check_receipt_action_id"]),
            )
            if receipt.actor_id != request.actor_id:
                raise PermissionError("push_check_authorization_actor_mismatch")
            check_kind = DiceCheckKind(str(payload["check_kind"]))
            if check_kind not in {DiceCheckKind.SKILL, DiceCheckKind.ATTRIBUTE}:
                raise ValueError("push_check_receipt_not_eligible")
            check_label = str(payload["check_label"])
            target_value = int(payload["target_value"])
            failure_consequence = str(payload["failure_consequence"])
            current_time = datetime.now(timezone.utc)
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=check_kind,
                label=check_label,
                target_value=target_value,
                language=effective_language,
                bonus_dice=int(payload.get("bonus_dice") or 0),
                penalty_dice=int(payload.get("penalty_dice") or 0),
                pushed=True,
            )
            authoritative_event, authoritative_action = (
                self._record_investigator_rule_check_receipt(
                    session=session,
                    actor_id=request.actor_id,
                    check_kind=check_kind,
                    check_label=check_label,
                    target_value=target_value,
                    dice_result=dice_result,
                    source_player_action_id=(
                        str(payload.get("source_player_action_id") or "") or None
                    ),
                    visibility_scope=receipt.visibility_scope,
                    visible_to=list(receipt.visible_to),
                    language=effective_language,
                    current_time=current_time,
                    receipt_action_type=(
                        DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
                    ),
                    rule_check_receipt_action_id=receipt.action_id,
                    push_request_action_id=str(payload["push_request_action_id"]),
                    push_authorization_action_id=authorization.action_id,
                    push_failure_consequence=failure_consequence,
                )
            )
            if not dice_result.success:
                session.progress_state.queued_kp_prompts.append(
                    QueuedKPPrompt(
                        prompt_text=(
                            f"{participant.display_name} 的孤注一掷{check_label}检定再次失败；"
                            f"请 Keeper 人工裁定已锁定后果：{failure_consequence}。"
                            if effective_language == LanguagePreference.ZH_CN
                            else (
                                f"{participant.display_name}'s pushed {check_label} check "
                                f"failed again. Keeper must adjudicate the locked consequence: "
                                f"{failure_consequence}."
                            )
                        ),
                        beat_id=session.progress_state.current_beat,
                        scene_id=session.current_scene.scene_id,
                        source_action_id=authoritative_action.action_id,
                        category="pushed_check_consequence",
                        priority=KeeperPromptPriority.HIGH,
                        assigned_to=session.keeper_id,
                        notes=[failure_consequence],
                        trigger_reason="pushed_check_failed",
                        created_at=current_time,
                        updated_at=current_time,
                    )
                )
                session.progress_state.last_updated_at = current_time
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_pushed_check_receipt",
                language=effective_language,
            )
            return InvestigatorPushedCheckExecutionResponse(
                message=self._message("push_check_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                check_kind=check_kind.value,
                check_label=check_label,
                target_value=target_value,
                failure_consequence=failure_consequence,
                rule_check_receipt_action_id=receipt.action_id,
                push_request_action_id=str(payload["push_request_action_id"]),
                push_authorization_action_id=authorization.action_id,
                roll=dice_result.roll,
                success=dice_result.success,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except PermissionError as exc:
            raise PermissionError(
                build_session_action_error_detail(
                    code="push_check_authorization_actor_mismatch",
                    message=self._message(
                        "push_check_authorization_actor_mismatch",
                        effective_language,
                    ),
                    scope="push_check_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "push_check_authorization_already_consumed"
                if marker == "push_check_authorization_already_consumed"
                else "push_check_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "push_check_authorization_not_found",
                "push_check_expected_version_required",
                "push_check_receipt_not_eligible",
                "push_check_session_completed",
            } else "push_check_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="push_check_execution",
                    **error_context,
                )
            ) from exc

    def request_investigator_opposed_check_prompt(
        self,
        session_id: str,
        request: KeeperOpposedCheckPromptRequest,
    ) -> KeeperOpposedCheckPromptResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "target_actor_id": request.target_actor_id,
            "source_player_action_id": request.source_player_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="opposed_check_prompt_operator_not_authorized",
                message=self._message(
                    "opposed_check_prompt_operator_not_authorized",
                    effective_language,
                ),
                scope="opposed_check_prompt_permission",
                **error_context,
            ),
        )
        try:
            if session.status != SessionStatus.ACTIVE:
                raise ValueError("opposed_check_prompt_session_not_active")
            self._require_no_active_development_phase(session, effective_language)
            participant = self._get_participant(
                session,
                request.target_actor_id,
                language=effective_language,
            )
            if participant.kind != ParticipantKind.HUMAN:
                raise ValueError("opposed_check_prompt_human_investigator_required")
            turn_batch = inspect_player_turn(session)
            source_action = next(
                (
                    action
                    for action in turn_batch.source_actions
                    if action.action_id == request.source_player_action_id
                ),
                None,
            )
            if source_action is None:
                raise ValueError("opposed_check_prompt_source_not_pending")
            if (
                source_action.source_type != AuthoritativeActionSource.HUMAN_PLAYER
                or source_action.actor_id != request.target_actor_id
                or source_action.structured_action.get("type") != "free_text_action"
            ):
                raise ValueError("opposed_check_prompt_source_mismatch")
            if request.source_player_action_id in set(
                turn_batch.pending_draft_source_ids
            ):
                raise ConflictError("opposed_check_prompt_draft_pending")
            if any(
                receipt.structured_action.get("source_player_action_id")
                == request.source_player_action_id
                for receipt in turn_batch.rule_check_receipts
            ):
                raise ConflictError("opposed_check_prompt_receipt_exists")
            if pending_opposed_check_prompts(
                session.authoritative_actions,
                target_actor_id=request.target_actor_id,
            ):
                raise ConflictError("opposed_check_prompt_already_pending")
            if pending_combined_skill_check_prompts(
                session.authoritative_actions,
                target_actor_id=request.target_actor_id,
            ):
                raise ConflictError("opposed_check_prompt_competing_rule_prompt")

            actor_check_name = request.actor_check_name
            if request.actor_check_kind == OpposedCheckReferenceKind.SKILL:
                character_state = session.character_states.get(
                    request.target_actor_id
                )
                skill_scores = self._current_skill_scores(
                    participant,
                    character_state,
                )
                if actor_check_name not in skill_scores:
                    raise ValueError("opposed_check_prompt_skill_not_found")
                actor_target_value = int(skill_scores[actor_check_name])
                if actor_target_value <= 0:
                    raise ValueError("opposed_check_prompt_skill_positive_required")
                actor_check_label = actor_check_name
            else:
                if actor_check_name not in self._ATTRIBUTE_CHECK_LABELS:
                    raise ValueError("opposed_check_prompt_attribute_not_found")
                actor_target_value = int(
                    getattr(participant.character.attributes, actor_check_name)
                )
                actor_check_label = self._attribute_check_label(actor_check_name)

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            actor_modifier = self._combined_skill_modifier_label(
                bonus_dice=request.actor_bonus_dice,
                penalty_dice=request.actor_penalty_dice,
                language=effective_language,
            )
            opponent_modifier = self._combined_skill_modifier_label(
                bonus_dice=request.opponent_bonus_dice,
                penalty_dice=request.opponent_penalty_dice,
                language=effective_language,
            )
            if effective_language == LanguagePreference.ZH_CN:
                prompt_text = (
                    f"Keeper 请求 {participant.display_name} 进行对抗检定："
                    f"{actor_check_label} {actor_target_value}（{actor_modifier}）"
                    f"对抗 {request.opponent_label} {request.opponent_target_value}"
                    f"（{opponent_modifier}）。调查员目标：{source_action.text}；"
                    f"对手目标：{request.opponent_goal}。双方参数已锁定，各掷一次 d100。"
                )
            else:
                prompt_text = (
                    f"The Keeper requested an opposed check from "
                    f"{participant.display_name}: {actor_check_label} "
                    f"{actor_target_value} ({actor_modifier}) versus "
                    f"{request.opponent_label} {request.opponent_target_value} "
                    f"({opponent_modifier}). Investigator goal: {source_action.text}; "
                    f"opponent goal: {request.opponent_goal}. Parameters are locked "
                    "and each side rolls one d100."
                )
            prompt_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[request.target_actor_id],
                text=prompt_text,
                structured_action={
                    "type": KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE,
                    "prompt_version": 1,
                    "target_actor_id": request.target_actor_id,
                    "source_player_action_id": request.source_player_action_id,
                    "actor_goal": source_action.text,
                    "actor_check_kind": request.actor_check_kind.value,
                    "actor_check_name": actor_check_name,
                    "actor_check_label": actor_check_label,
                    "actor_target_value": actor_target_value,
                    "opponent_label": request.opponent_label,
                    "opponent_goal": request.opponent_goal,
                    "opponent_target_value": request.opponent_target_value,
                    "actor_bonus_dice": request.actor_bonus_dice,
                    "actor_penalty_dice": request.actor_penalty_dice,
                    "opponent_bonus_dice": request.opponent_bonus_dice,
                    "opponent_penalty_dice": request.opponent_penalty_dice,
                    "keeper_authorized": True,
                    "requested_at_state_version": session.state_version + 1,
                    "player_parameters_locked": True,
                    "two_rolls_required": True,
                    "pushed_check_supported": False,
                    "rule_references": [
                        COC7_OPPOSED_CHECK_RULE_REFERENCE,
                        COC7_OPPOSED_CHECK_MODIFIER_RULE_REFERENCE,
                        COC7_OPPOSED_CHECK_SHEET_REFERENCE,
                        OPPOSED_CHECK_HOUSE_RULE_REFERENCE,
                    ],
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            prompt_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=prompt_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=prompt_action.action_id,
                current_time=current_time,
                details={
                    "control_type": "opposed_check_prompt_created",
                    "target_actor_id": request.target_actor_id,
                    "source_player_action_id": request.source_player_action_id,
                    "actor_check_kind": request.actor_check_kind.value,
                    "actor_check_name": actor_check_name,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_opposed_check_prompt_created",
                language=effective_language,
            )
            return KeeperOpposedCheckPromptResponse(
                message=self._message(
                    "opposed_check_prompt_recorded",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=request.target_actor_id,
                source_player_action_id=request.source_player_action_id,
                opposed_check_prompt_action_id=prompt_action.action_id,
                authoritative_event=prompt_event,
                authoritative_action=prompt_action,
            )
        except ConflictError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("opposed_check_prompt_")
                else "opposed_check_prompt_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="opposed_check_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("opposed_check_prompt_")
                else "opposed_check_prompt_invalid"
            )
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="opposed_check_prompt_request",
                    **error_context,
                )
            ) from exc

    def cancel_investigator_opposed_check_prompt(
        self,
        session_id: str,
        prompt_action_id: str,
        request: KeeperOpposedCheckPromptCancelRequest,
    ) -> KeeperOpposedCheckPromptCancelResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "opposed_check_prompt_action_id": prompt_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="opposed_check_prompt_operator_not_authorized",
                message=self._message(
                    "opposed_check_prompt_operator_not_authorized",
                    effective_language,
                ),
                scope="opposed_check_prompt_permission",
                **error_context,
            ),
        )
        try:
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            prompt_action = require_pending_opposed_check_prompt(
                session.authoritative_actions,
                prompt_action_id=prompt_action_id,
            )
            payload = prompt_action.structured_action
            target_actor_id = str(payload["target_actor_id"])
            participant = self._get_participant(
                session,
                target_actor_id,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            cancellation_text = (
                f"Keeper 已取消 {participant.display_name} 的对抗检定请求。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"The Keeper cancelled {participant.display_name}'s "
                    "opposed check request."
                )
            )
            cancellation_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=prompt_action.visibility_scope,
                visible_to=list(prompt_action.visible_to),
                text=cancellation_text,
                structured_action={
                    "type": KEEPER_OPPOSED_CHECK_PROMPT_CANCEL_ACTION_TYPE,
                    "opposed_check_prompt_action_id": prompt_action_id,
                    "target_actor_id": target_actor_id,
                    "source_player_action_id": str(
                        payload["source_player_action_id"]
                    ),
                    "cancelled_by_keeper": True,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            cancellation_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=cancellation_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=prompt_action_id,
                current_time=current_time,
                details={
                    "control_type": "opposed_check_prompt_cancelled",
                    "target_actor_id": target_actor_id,
                    "source_player_action_id": str(
                        payload["source_player_action_id"]
                    ),
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_opposed_check_prompt_cancelled",
                language=effective_language,
            )
            return KeeperOpposedCheckPromptCancelResponse(
                message=self._message(
                    "opposed_check_prompt_cancelled",
                    effective_language,
                ),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                opposed_check_prompt_action_id=prompt_action_id,
                authoritative_event=cancellation_event,
                authoritative_action=cancellation_action,
            )
        except ConflictError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("opposed_check_prompt_")
                else "opposed_check_prompt_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="opposed_check_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("opposed_check_prompt_")
                else "opposed_check_prompt_invalid"
            )
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="opposed_check_prompt_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_prompted_opposed_check(
        self,
        session_id: str,
        request: InvestigatorPromptedOpposedCheckRequest,
    ) -> InvestigatorPromptedOpposedCheckResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message(
                    "session_not_found",
                    error_language,
                    session_id=session_id,
                )
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="opposed_check_session_not_found",
                    message=message,
                    scope="opposed_check_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "opposed_check_prompt_action_id": (
                request.opposed_check_prompt_action_id
            ),
        }
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=effective_language,
            )
            if participant.kind != ParticipantKind.HUMAN:
                raise ValueError("opposed_check_prompt_human_investigator_required")
            if session.status != SessionStatus.ACTIVE:
                raise ValueError("opposed_check_prompt_session_not_active")
            self._require_no_active_development_phase(session, effective_language)
            prompt_action = require_pending_opposed_check_prompt(
                session.authoritative_actions,
                prompt_action_id=request.opposed_check_prompt_action_id,
                target_actor_id=request.actor_id,
            )
            prompt_payload = prompt_action.structured_action
            requested_at_state_version = int(
                prompt_payload["requested_at_state_version"]
            )
            if (
                request.expected_state_version > session.state_version
                or request.expected_state_version < requested_at_state_version
            ):
                raise ConflictError("opposed_check_prompt_state_conflict")
            source_player_action_id = str(
                prompt_payload["source_player_action_id"]
            )
            if not any(
                action.action_id == source_player_action_id
                for action in inspect_player_turn(session).source_actions
            ):
                raise ConflictError("opposed_check_prompt_source_not_pending")

            actor_check_kind = OpposedCheckReferenceKind(
                str(prompt_payload["actor_check_kind"])
            )
            actor_check_name = str(
                prompt_payload["actor_check_name"]
            ).strip()
            actor_check_label = str(
                prompt_payload["actor_check_label"]
            ).strip()
            actor_goal = str(prompt_payload["actor_goal"]).strip()
            actor_target_value = int(prompt_payload["actor_target_value"])
            opponent_label = str(prompt_payload["opponent_label"]).strip()
            opponent_goal = str(prompt_payload["opponent_goal"]).strip()
            opponent_target_value = int(
                prompt_payload["opponent_target_value"]
            )
            actor_bonus_dice = int(
                prompt_payload.get("actor_bonus_dice") or 0
            )
            actor_penalty_dice = int(
                prompt_payload.get("actor_penalty_dice") or 0
            )
            opponent_bonus_dice = int(
                prompt_payload.get("opponent_bonus_dice") or 0
            )
            opponent_penalty_dice = int(
                prompt_payload.get("opponent_penalty_dice") or 0
            )
            if (
                not actor_check_name
                or not actor_check_label
                or not actor_goal
                or not opponent_label
                or not opponent_goal
                or actor_target_value <= 0
                or opponent_target_value <= 0
                or actor_bonus_dice not in {0, 1, 2}
                or actor_penalty_dice not in {0, 1, 2}
                or opponent_bonus_dice not in {0, 1, 2}
                or opponent_penalty_dice not in {0, 1, 2}
                or (actor_bonus_dice and actor_penalty_dice)
                or (opponent_bonus_dice and opponent_penalty_dice)
                or prompt_payload.get("keeper_authorized") is not True
                or prompt_payload.get("player_parameters_locked") is not True
                or prompt_payload.get("two_rolls_required") is not True
            ):
                raise ValueError("opposed_check_prompt_invalid")

            visibility_scope, visible_to = (
                self._resolve_rule_check_receipt_visibility(
                    session=session,
                    actor_id=request.actor_id,
                    source_player_action_id=source_player_action_id,
                )
            )
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.OPPOSED,
                label=actor_check_label,
                target_value=actor_target_value,
                language=effective_language,
                bonus_dice=actor_bonus_dice,
                penalty_dice=actor_penalty_dice,
                opposed_label=opponent_label,
                opposed_target_value=opponent_target_value,
                opposed_bonus_dice=opponent_bonus_dice,
                opposed_penalty_dice=opponent_penalty_dice,
            )
            if dice_result.opposed_roll is None:
                raise ValueError("opposed_check_secondary_roll_missing")
            actor_roll = dice_result.roll.model_copy(
                update={
                    "target": actor_target_value,
                    "bonus_dice": actor_bonus_dice,
                    "penalty_dice": actor_penalty_dice,
                    "outcome": evaluate_d100_roll(
                        dice_result.roll.total,
                        actor_target_value,
                    ),
                }
            )
            opponent_roll = dice_result.opposed_roll.model_copy(
                update={
                    "target": opponent_target_value,
                    "bonus_dice": opponent_bonus_dice,
                    "penalty_dice": opponent_penalty_dice,
                    "outcome": evaluate_d100_roll(
                        dice_result.opposed_roll.total,
                        opponent_target_value,
                    ),
                }
            )
            resolution = evaluate_opposed_rolls(actor_roll, opponent_roll)
            success = resolution == OpposedCheckResolution.ACTOR_WIN
            normalized_dice_result = dice_result.model_copy(
                update={
                    "roll": actor_roll,
                    "opposed_roll": opponent_roll,
                    "opposed_label": opponent_label,
                    "opposed_resolution": resolution,
                    "success": success,
                    "pushed": False,
                }
            )
            actor_outcome = self._rule_check_outcome_label(
                actor_roll.outcome.value,
                language=effective_language,
            )
            opponent_outcome = self._rule_check_outcome_label(
                opponent_roll.outcome.value,
                language=effective_language,
            )
            resolution_label = self._opposed_check_resolution_label(
                resolution,
                language=effective_language,
            )
            if effective_language == LanguagePreference.ZH_CN:
                receipt_text = (
                    f"对抗检定：{actor_check_label} {actor_roll.total}/"
                    f"{actor_target_value}（{actor_outcome}）对抗 "
                    f"{opponent_label} {opponent_roll.total}/"
                    f"{opponent_target_value}（{opponent_outcome}）；"
                    f"结果：{resolution_label}。同成功等级先比较技能/属性值；"
                    "仍相同则为僵局，是否重新发起由 Keeper 决定。"
                    "对抗检定不能孤注一掷；叙事与状态后果仍待 Keeper 审查。"
                )
            else:
                receipt_text = (
                    f"Opposed check: {actor_check_label} {actor_roll.total}/"
                    f"{actor_target_value} ({actor_outcome}) versus "
                    f"{opponent_label} {opponent_roll.total}/"
                    f"{opponent_target_value} ({opponent_outcome}); "
                    f"result: {resolution_label}. Equal success levels compare "
                    "skill or characteristic values; an exact tie is a stalemate "
                    "and only the Keeper may start a new check. Opposed checks "
                    "cannot be pushed; narrative and state consequences still "
                    "require Keeper review."
                )
            same_success_level = actor_roll.outcome == opponent_roll.outcome
            both_succeeded = actor_roll.outcome not in {
                RollOutcome.FAILURE,
                RollOutcome.FUMBLE,
            } and opponent_roll.outcome not in {
                RollOutcome.FAILURE,
                RollOutcome.FUMBLE,
            }
            current_time = datetime.now(timezone.utc)
            authoritative_event, authoritative_action = (
                self._record_investigator_rule_check_receipt(
                    session=session,
                    actor_id=request.actor_id,
                    check_kind=DiceCheckKind.OPPOSED,
                    check_label=actor_check_label,
                    target_value=actor_target_value,
                    dice_result=normalized_dice_result,
                    source_player_action_id=source_player_action_id,
                    visibility_scope=visibility_scope,
                    visible_to=visible_to,
                    language=effective_language,
                    current_time=current_time,
                    receipt_text_override=receipt_text,
                    structured_action_updates={
                        "opposed_check": True,
                        "opposed_check_prompt_action_id": prompt_action.action_id,
                        "actor_goal": actor_goal,
                        "actor_check_kind": actor_check_kind.value,
                        "actor_check_name": actor_check_name,
                        "actor_check_label": actor_check_label,
                        "actor_target_value": actor_target_value,
                        "opponent_label": opponent_label,
                        "opponent_goal": opponent_goal,
                        "opponent_target_value": opponent_target_value,
                        "opponent_roll": opponent_roll.model_dump(mode="json"),
                        "resolution": resolution.value,
                        "roll_count": 2,
                        "actor_bonus_dice": actor_bonus_dice,
                        "actor_penalty_dice": actor_penalty_dice,
                        "opponent_bonus_dice": opponent_bonus_dice,
                        "opponent_penalty_dice": opponent_penalty_dice,
                        "keeper_instruction_confirmed": True,
                        "keeper_instruction_source": "persisted_keeper_prompt",
                        "player_parameters_locked": True,
                        "success_level_compared_first": True,
                        "target_value_tie_break_used": (
                            same_success_level
                            and both_succeeded
                            and actor_target_value != opponent_target_value
                        ),
                        "stalemate_recheck_required": (
                            resolution == OpposedCheckResolution.DRAW
                        ),
                        "keeper_follow_up_required": resolution in {
                            OpposedCheckResolution.DRAW,
                            OpposedCheckResolution.DOUBLE_FAILURE,
                        },
                        "luck_spend_supported": False,
                        "pushed_check_supported": False,
                        "automatic_consequence_applied": False,
                        "rule_references": [
                            COC7_OPPOSED_CHECK_RULE_REFERENCE,
                            COC7_OPPOSED_CHECK_MODIFIER_RULE_REFERENCE,
                            COC7_OPPOSED_CHECK_SHEET_REFERENCE,
                            OPPOSED_CHECK_HOUSE_RULE_REFERENCE,
                        ],
                    },
                )
            )
            development_mark_eligible = False
            development_mark_added = False
            development_mark_reason: str | None = None
            if actor_check_kind == OpposedCheckReferenceKind.SKILL:
                (
                    development_mark_eligible,
                    development_mark_added,
                    development_mark_reason,
                ) = self._record_skill_development_mark(
                    session=session,
                    actor_id=request.actor_id,
                    skill_name=actor_check_name,
                    skill_value=actor_target_value,
                    check_succeeded=success,
                    bonus_dice=actor_bonus_dice,
                    source_check_id=authoritative_action.action_id,
                    current_time=current_time,
                )
                authoritative_action.structured_action.update(
                    {
                        "development_mark_eligible": development_mark_eligible,
                        "development_mark_added": development_mark_added,
                        "development_mark_reason": development_mark_reason,
                    }
                )
            expected_version = session.state_version
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_opposed_check_receipt",
                language=effective_language,
            )
            return InvestigatorPromptedOpposedCheckResponse(
                message=self._message("opposed_check_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                actor_check_kind=actor_check_kind,
                actor_check_name=actor_check_name,
                actor_check_label=actor_check_label,
                actor_target_value=actor_target_value,
                actor_goal=actor_goal,
                opponent_label=opponent_label,
                opponent_goal=opponent_goal,
                opponent_target_value=opponent_target_value,
                actor_bonus_dice=actor_bonus_dice,
                actor_penalty_dice=actor_penalty_dice,
                opponent_bonus_dice=opponent_bonus_dice,
                opponent_penalty_dice=opponent_penalty_dice,
                roll=actor_roll,
                opponent_roll=opponent_roll,
                resolution=resolution,
                success=success,
                roll_count=2,
                stalemate_recheck_required=(
                    resolution == OpposedCheckResolution.DRAW
                ),
                keeper_follow_up_required=resolution in {
                    OpposedCheckResolution.DRAW,
                    OpposedCheckResolution.DOUBLE_FAILURE,
                },
                opposed_check_prompt_action_id=prompt_action.action_id,
                development_mark_eligible=development_mark_eligible,
                development_mark_added=development_mark_added,
                development_mark_reason=development_mark_reason,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except PermissionError as exc:
            raise PermissionError(
                build_session_action_error_detail(
                    code="opposed_check_prompt_target_mismatch",
                    message=self._message(
                        "opposed_check_prompt_target_mismatch",
                        effective_language,
                    ),
                    scope="opposed_check_prompt_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("opposed_check_prompt_")
                else "opposed_check_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="opposed_check_state",
                    **error_context,
                )
            ) from exc
        except (KeyError, TypeError, ValueError) as exc:
            marker = str(exc)
            code = (
                marker
                if marker.startswith("opposed_check_prompt_")
                else "opposed_check_invalid"
            )
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="opposed_check_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_opposed_check(
        self,
        session_id: str,
        request: InvestigatorOpposedCheckRequest,
    ) -> InvestigatorOpposedCheckResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="opposed_check_session_not_found",
                    message=message,
                    scope="opposed_check_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "actor_label": request.actor_label,
            "opponent_label": request.opponent_label,
        }
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        try:
            self._get_participant(session, request.actor_id, language=error_language)
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("opposed_check_session_completed", effective_language))

            actor_label = request.actor_label.strip()
            opponent_label = request.opponent_label.strip()
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.OPPOSED,
                label=actor_label,
                target_value=request.actor_target_value,
                language=effective_language,
                opposed_label=opponent_label,
                opposed_target_value=request.opponent_target_value,
            )
            if dice_result.opposed_roll is None or dice_result.opposed_resolution is None:
                raise ValueError("opposed check execution did not return a secondary roll")
            return InvestigatorOpposedCheckResponse(
                message=self._message("opposed_check_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                actor_label=actor_label,
                actor_target_value=request.actor_target_value,
                opponent_label=opponent_label,
                opponent_target_value=request.opponent_target_value,
                roll=dice_result.roll,
                opponent_roll=dice_result.opposed_roll,
                resolution=dice_result.opposed_resolution,
                success=dice_result.opposed_resolution == OpposedCheckResolution.ACTOR_WIN,
            )
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "invalid_scene_transition",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="opposed_check_invalid",
                    message=message,
                    scope="opposed_check_request",
                    **error_context,
                )
            ) from exc

    def start_combat_context(
        self,
        session_id: str,
        request: StartCombatContextRequest,
    ) -> StartCombatContextResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="combat_context_session_not_found",
                    message=message,
                    scope="combat_context_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="combat_context_operator_not_authorized",
                    message=self._message(
                        "keeper_prompt_operator_not_authorized",
                        effective_language,
                    ),
                    scope="combat_context_operator",
                    session_id=session.session_id,
                    operator_id=request.operator_id,
                ),
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("combat_context_session_completed", effective_language))
            if session.status != SessionStatus.ACTIVE:
                raise ValueError(self._message("combat_context_session_not_active", effective_language))
            if (
                session.combat_context is not None
                and session.combat_context.status == CombatStatus.ACTIVE
            ):
                raise ConflictError(self._message("combat_context_already_active", effective_language))
            if session.chase_context is not None and session.chase_context.status in {
                ChaseStatus.ACTIVE,
                ChaseStatus.AWAITING_KEEPER_RESOLUTION,
            }:
                raise ValueError(self._message("combat_chase_active", effective_language))

            current_time = datetime.now(timezone.utc)
            self._ensure_session_canonical_state(session, current_time=current_time)
            selected_npc_ids = self._validate_combat_npc_selection(
                session,
                request.npc_actor_ids,
                language=effective_language,
            )
            turn_order = self._build_combat_turn_order(
                session,
                npc_actor_ids=selected_npc_ids,
            )
            if not turn_order:
                raise ValueError(self._message("combat_context_no_participants", effective_language))
            actor_ids = {entry.actor_id for entry in turn_order}
            current_turn_index = 0
            if request.starting_actor_id is not None:
                if request.starting_actor_id not in actor_ids:
                    raise ValueError(
                        self._message(
                            "combat_context_starting_actor_not_found",
                            effective_language,
                            actor_id=request.starting_actor_id,
                        )
                    )
                current_turn_index = next(
                    index
                    for index, entry in enumerate(turn_order)
                    if entry.actor_id == request.starting_actor_id
                )
            expected_version = (
                self._resolve_mutation_expected_version(
                    session,
                    request.expected_state_version,
                    language=effective_language,
                )
                if request.expected_state_version is not None
                else session.state_version
            )
            session.combat_context = self._build_combat_context_state(
                turn_order=turn_order,
                current_turn_index=current_turn_index,
                round_number=1,
                started_at=current_time,
                selected_npc_ids=selected_npc_ids,
            )
            session.audit_log.append(
                AuditLogEntry(
                    action=AuditActionType.KEEPER_LIVE_CONTROL,
                    actor_id=request.operator_id,
                    subject_id="combat_context",
                    session_version=expected_version + 1,
                    details={
                        "combat_action": "start",
                        "current_actor_id": session.combat_context.current_actor_id,
                        "selected_npc_ids": selected_npc_ids,
                        "rules_reference": COC7_COMBAT_RULE_REFERENCE,
                        "character_sheet_reference": COC7_COMBAT_SHEET_REFERENCE,
                    },
                    created_at=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="combat_context_started",
                language=effective_language,
            )
            return StartCombatContextResponse(
                message=self._message("combat_context_started", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                combat_context=session.combat_context,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="combat_context_state_conflict",
                    message=message,
                    scope="combat_context_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "combat_context_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="combat_context_invalid",
                    message=message,
                    scope="combat_context_request",
                    **error_context,
                )
            ) from exc

    def advance_combat_turn(
        self,
        session_id: str,
        request: AdvanceCombatTurnRequest,
    ) -> AdvanceCombatTurnResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="combat_turn_session_not_found",
                    message=message,
                    scope="combat_turn_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="combat_turn_operator_not_authorized",
                    message=self._message(
                        "keeper_prompt_operator_not_authorized",
                        effective_language,
                    ),
                    scope="combat_turn_operator",
                    session_id=session.session_id,
                    operator_id=request.operator_id,
                ),
            )
            if session.combat_context is None or not session.combat_context.turn_order:
                raise ValueError(self._message("combat_context_missing", effective_language))
            if session.status != SessionStatus.ACTIVE:
                raise ValueError(self._message("combat_context_session_not_active", effective_language))
            if session.combat_context.status != CombatStatus.ACTIVE:
                raise ConflictError(self._message("combat_context_already_resolved", effective_language))
            if session.combat_context.pending_npc_attack is not None:
                raise ValueError(
                    "当前 NPC 攻击仍在等待目标调查员选择闪避或反击。"
                )

            current_time = datetime.now(timezone.utc)
            expected_version = (
                self._resolve_mutation_expected_version(
                    session,
                    request.expected_state_version,
                    language=effective_language,
                )
                if request.expected_state_version is not None
                else session.state_version
            )
            current_context = session.combat_context
            next_index, round_number = self._next_combat_turn_position(
                session,
                current_context,
            )
            session.combat_context = self._build_combat_context_state(
                turn_order=current_context.turn_order,
                current_turn_index=next_index,
                round_number=round_number,
                started_at=current_context.started_at,
                selected_npc_ids=current_context.selected_npc_ids,
            )
            session.audit_log.append(
                AuditLogEntry(
                    action=AuditActionType.KEEPER_LIVE_CONTROL,
                    actor_id=request.operator_id,
                    subject_id="combat_context",
                    session_version=expected_version + 1,
                    details={
                        "combat_action": "advance",
                        "current_actor_id": session.combat_context.current_actor_id,
                        "round_number": round_number,
                    },
                    created_at=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="combat_turn_advanced",
                language=effective_language,
            )
            return AdvanceCombatTurnResponse(
                message=self._message("combat_turn_advanced", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                combat_context=session.combat_context,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="combat_turn_state_conflict",
                    message=message,
                    scope="combat_turn_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "combat_context_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="combat_turn_invalid",
                    message=message,
                    scope="combat_turn_request",
                    **error_context,
                )
            ) from exc

    def end_combat_context(
        self,
        session_id: str,
        request: EndCombatContextRequest,
    ) -> EndCombatContextResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="combat_end_session_not_found",
                    message=self._message("session_not_found", error_language, session_id=session_id),
                    scope="combat_end_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="combat_end_operator_not_authorized",
                    message=self._message(
                        "keeper_prompt_operator_not_authorized",
                        effective_language,
                    ),
                    scope="combat_end_operator",
                    **error_context,
                ),
            )
            if session.status != SessionStatus.ACTIVE:
                raise ValueError(self._message("combat_context_session_not_active", effective_language))
            combat = session.combat_context
            if combat is None or not combat.turn_order:
                raise ValueError(self._message("combat_context_missing", effective_language))
            if combat.status != CombatStatus.ACTIVE:
                raise ConflictError(self._message("combat_context_already_resolved", effective_language))
            if combat.pending_npc_attack is not None:
                raise ValueError(
                    "当前 NPC 攻击仍在等待目标调查员选择闪避或反击。"
                )
            pending_damage_actor_ids = sorted(
                actor_id
                for actor_id, state in session.character_states.items()
                if state.pending_damage_context is not None
            )
            if pending_damage_actor_ids:
                raise ValueError(
                    self._message(
                        "combat_context_pending_damage",
                        effective_language,
                        actor_ids=", ".join(pending_damage_actor_ids),
                    )
                )

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            combat.status = CombatStatus.RESOLVED
            combat.end_reason = request.end_reason
            combat.resolved_at = current_time
            combat.resolved_by_operator_id = request.operator_id
            event_text = self._message(
                "combat_context_ended",
                effective_language,
                reason=self._combat_end_reason_label(request.end_reason, effective_language),
            )
            public_details = {
                "control_type": "combat_end",
                "end_reason": request.end_reason.value,
                "round_number": combat.round_number,
            }
            session.timeline.append(
                SessionEvent(
                    event_type=EventType.MANUAL_ACTION,
                    actor_id=request.operator_id,
                    actor_type=ActorType.KEEPER,
                    visibility_scope=VisibilityScope.PUBLIC,
                    visible_to=[],
                    text=event_text,
                    structured_payload=public_details,
                    is_authoritative=True,
                    language_preference=effective_language,
                    created_at=current_time,
                )
            )
            session.audit_log.append(
                AuditLogEntry(
                    action=AuditActionType.KEEPER_LIVE_CONTROL,
                    actor_id=request.operator_id,
                    subject_id="combat_context",
                    session_version=expected_version + 1,
                    details={
                        "combat_action": "end",
                        **public_details,
                    },
                    created_at=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="combat_context_ended",
                language=effective_language,
            )
            return EndCombatContextResponse(
                message=event_text,
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                combat_context=combat,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="combat_end_state_conflict",
                    message=message,
                    scope="combat_end_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "combat_context_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="combat_end_invalid",
                    message=message,
                    scope="combat_end_request",
                    **error_context,
                )
            ) from exc

    def start_chase_context(
        self,
        session_id: str,
        request: StartChaseRequest,
    ) -> StartChaseResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="chase_session_not_found",
                    message=self._message("session_not_found", error_language, session_id=session_id),
                    scope="chase_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="chase_operator_not_authorized",
                    message=self._message(
                        "keeper_prompt_operator_not_authorized",
                        effective_language,
                    ),
                    scope="chase_operator",
                    **error_context,
                ),
            )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("chase_session_completed", effective_language))
            if session.status != SessionStatus.ACTIVE:
                raise ValueError(self._message("chase_session_not_active", effective_language))
            self._require_no_active_development_phase(session, effective_language)
            if (
                session.combat_context is not None
                and session.combat_context.status == CombatStatus.ACTIVE
            ):
                raise ValueError(self._message("chase_combat_active", effective_language))
            if session.chase_context is not None and session.chase_context.status in {
                ChaseStatus.ACTIVE,
                ChaseStatus.AWAITING_KEEPER_RESOLUTION,
            }:
                raise ValueError(self._message("chase_already_active", effective_language))

            quarry_participant = self._find_participant(session, request.quarry_id)
            quarry_npc = next(
                (npc for npc in session.scenario.npcs if npc.npc_id == request.quarry_id),
                None,
            )
            if quarry_participant is None and quarry_npc is None:
                raise ValueError(self._message("chase_quarry_not_found", effective_language))
            if request.quarry_id in request.pursuer_actor_ids:
                raise ValueError(self._message("chase_quarry_is_pursuer", effective_language))
            quarry_name = (
                quarry_participant.display_name
                if quarry_participant is not None
                else quarry_npc.name
            )

            pursuers: list[ChasePursuerState] = []
            for actor_id in request.pursuer_actor_ids:
                participant = self._find_participant(session, actor_id)
                if participant is None:
                    raise ValueError(
                        self._message(
                            "chase_pursuer_not_found",
                            effective_language,
                            actor_id=actor_id,
                        )
                    )
                if participant.kind != ParticipantKind.HUMAN:
                    raise ValueError(
                        self._message(
                            "chase_pursuer_must_be_human",
                            effective_language,
                            actor_id=actor_id,
                        )
                    )
                pursuers.append(
                    ChasePursuerState(
                        actor_id=actor_id,
                        display_name=participant.display_name,
                        movement_rate=participant.character.movement_rate,
                    )
                )

            current_time = datetime.now(timezone.utc)
            session.chase_context = ChaseContext(
                quarry_id=request.quarry_id,
                quarry_name=quarry_name,
                quarry_movement_rate=request.quarry_movement_rate,
                pursuers=pursuers,
                starting_lead=request.starting_lead,
                current_gap=request.starting_lead,
                escape_threshold=request.escape_threshold,
                difficulty=request.difficulty,
                obstacle_label=request.obstacle_label,
                max_rounds=request.max_rounds,
                started_at=current_time,
            )
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=session.chase_context.chase_id,
                current_time=current_time,
                details={
                    "chase_action": "start",
                    "quarry_id": request.quarry_id,
                    "pursuer_actor_ids": list(request.pursuer_actor_ids),
                    "starting_lead": request.starting_lead,
                    "escape_threshold": request.escape_threshold,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="chase_context_started",
                language=effective_language,
            )
            return StartChaseResponse(
                message=self._message("chase_started", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                chase_context=session.chase_context,
            )
        except ConflictError as exc:
            raise ConflictError(
                build_session_action_error_detail(
                    code="chase_state_conflict",
                    message=self._message("state_conflict", effective_language),
                    scope="chase_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "chase_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="chase_invalid",
                    message=message,
                    scope="chase_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_chase_action(
        self,
        session_id: str,
        request: InvestigatorChaseActionRequest,
    ) -> InvestigatorChaseActionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="chase_action_session_not_found",
                    message=self._message("session_not_found", error_language, session_id=session_id),
                    scope="chase_action_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
        }
        try:
            participant = self._get_participant(
                session,
                request.actor_id,
                language=effective_language,
            )
            if participant.kind != ParticipantKind.HUMAN:
                raise ValueError(self._message("chase_action_human_only", effective_language))
            if session.status != SessionStatus.ACTIVE:
                raise ValueError(self._message("chase_session_not_active", effective_language))
            self._require_no_active_development_phase(session, effective_language)
            chase = session.chase_context
            if chase is None:
                raise ValueError(self._message("chase_missing", effective_language))
            if chase.status != ChaseStatus.ACTIVE:
                raise ValueError(self._message("chase_waiting_for_keeper", effective_language))
            pursuer = next(
                (entry for entry in chase.pursuers if entry.actor_id == request.actor_id),
                None,
            )
            if pursuer is None:
                raise PermissionError(self._message("chase_actor_not_pursuer", effective_language))
            if request.actor_id in chase.acted_actor_ids:
                raise ConflictError(self._message("chase_actor_already_acted", effective_language))

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            normalized_skill_name = request.skill_name.strip()
            character_state = session.character_states.get(request.actor_id)
            skill_scores = self._current_skill_scores(participant, character_state)
            if normalized_skill_name not in skill_scores:
                raise ValueError(
                    self._message(
                        "skill_check_skill_not_found",
                        effective_language,
                        skill_name=normalized_skill_name,
                    )
                )
            skill_value = int(skill_scores[normalized_skill_name])
            if skill_value < 1:
                raise ValueError(self._message("chase_skill_unusable", effective_language))

            current_time = datetime.now(timezone.utc)
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.SKILL,
                label=normalized_skill_name,
                target_value=skill_value,
                language=effective_language,
            )
            action_round = chase.round_number
            gap_before = chase.current_gap
            gap_resolution = resolve_chase_gap_delta(
                outcome=dice_result.roll.outcome,
                difficulty=chase.difficulty,
                pursuer_movement_rate=pursuer.movement_rate,
                quarry_movement_rate=chase.quarry_movement_rate,
            )
            gap_after, candidate = apply_chase_gap_delta(
                current_gap=gap_before,
                gap_delta=gap_resolution.gap_delta,
                escape_threshold=chase.escape_threshold,
            )
            chase.current_gap = gap_after
            chase.acted_actor_ids.append(request.actor_id)
            if candidate is not None:
                chase.status = ChaseStatus.AWAITING_KEEPER_RESOLUTION
                chase.outcome_candidate = candidate
                chase.outcome_reason = "gap_threshold"
            elif len(chase.acted_actor_ids) == len(chase.pursuers):
                if chase.round_number >= chase.max_rounds:
                    chase.status = ChaseStatus.AWAITING_KEEPER_RESOLUTION
                    chase.outcome_candidate = ChaseOutcomeCandidate.ESCAPED
                    chase.outcome_reason = "round_limit"
                else:
                    chase.round_number += 1
                    chase.acted_actor_ids = []

            authoritative_event, authoritative_action = (
                self._record_investigator_rule_check_receipt(
                    session=session,
                    actor_id=request.actor_id,
                    check_kind=DiceCheckKind.SKILL,
                    check_label=normalized_skill_name,
                    target_value=skill_value,
                    dice_result=dice_result,
                    source_player_action_id=None,
                    visibility_scope=VisibilityScope.PUBLIC,
                    visible_to=[],
                    language=effective_language,
                    current_time=current_time,
                    receipt_action_type=DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE,
                    structured_action_updates={
                        "chase_id": chase.chase_id,
                        "chase_round": action_round,
                        "obstacle_label": chase.obstacle_label,
                        "difficulty": chase.difficulty.value,
                        "pursuer_movement_rate": pursuer.movement_rate,
                        "quarry_movement_rate": chase.quarry_movement_rate,
                        "effective_success": gap_resolution.effective_success,
                        "gap_before": gap_before,
                        "gap_delta": gap_resolution.gap_delta,
                        "gap_after": gap_after,
                        "outcome_candidate": (
                            chase.outcome_candidate.value
                            if chase.outcome_candidate is not None
                            else None
                        ),
                        "keeper_resolution_required": chase.outcome_candidate is not None,
                    },
                    development_check_succeeded=gap_resolution.effective_success,
                )
            )
            chase.action_history.append(
                ChaseActionRecord(
                    receipt_action_id=authoritative_action.action_id,
                    actor_id=request.actor_id,
                    display_name=participant.display_name,
                    round_number=int(
                        authoritative_action.structured_action["chase_round"]
                    ),
                    skill_name=normalized_skill_name,
                    skill_value=skill_value,
                    roll=dice_result.roll,
                    difficulty=chase.difficulty,
                    effective_success=gap_resolution.effective_success,
                    gap_before=gap_before,
                    gap_delta=gap_resolution.gap_delta,
                    gap_after=gap_after,
                    created_at=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_chase_action",
                language=effective_language,
            )
            return InvestigatorChaseActionResponse(
                message=self._message(
                    "chase_action_recorded", effective_language
                ),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                skill_name=normalized_skill_name,
                skill_value=skill_value,
                roll=dice_result.roll,
                effective_success=gap_resolution.effective_success,
                gap_before=gap_before,
                gap_delta=gap_resolution.gap_delta,
                gap_after=gap_after,
                chase_context=chase,
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="chase_action_state_conflict",
                    message=message,
                    scope="chase_action_state",
                    **error_context,
                )
            ) from exc
        except (PermissionError, ValueError) as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "chase_action_invalid",
                effective_language,
            )
            error_type = PermissionError if isinstance(exc, PermissionError) else ValueError
            raise error_type(
                build_session_action_error_detail(
                    code="chase_action_invalid",
                    message=message,
                    scope="chase_action_request",
                    **error_context,
                )
            ) from exc

    def decide_chase_outcome(
        self,
        session_id: str,
        request: KeeperChaseDecisionRequest,
    ) -> KeeperChaseDecisionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="chase_decision_session_not_found",
                    message=self._message("session_not_found", error_language, session_id=session_id),
                    scope="chase_decision_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="chase_decision_operator_not_authorized",
                    message=self._message(
                        "keeper_prompt_operator_not_authorized",
                        effective_language,
                    ),
                    scope="chase_decision_operator",
                    **error_context,
                ),
            )
            if session.status != SessionStatus.ACTIVE:
                raise ValueError(self._message("chase_session_not_active", effective_language))
            chase = session.chase_context
            if chase is None:
                raise ValueError(self._message("chase_missing", effective_language))
            if chase.status in {
                ChaseStatus.CAUGHT,
                ChaseStatus.ESCAPED,
                ChaseStatus.ABORTED,
            }:
                raise ConflictError(self._message("chase_already_resolved", effective_language))

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            if request.decision == KeeperChaseDecision.ABORT:
                chase.status = ChaseStatus.ABORTED
                chase.resolved_at = current_time
                chase.resolved_by_operator_id = request.operator_id
            elif request.decision == KeeperChaseDecision.CONTINUE:
                if chase.status != ChaseStatus.AWAITING_KEEPER_RESOLUTION:
                    raise ValueError(self._message("chase_no_candidate", effective_language))
                if chase.round_number >= 20:
                    raise ValueError(self._message("chase_max_rounds_reached", effective_language))
                chase.status = ChaseStatus.ACTIVE
                chase.outcome_candidate = None
                chase.outcome_reason = None
                chase.current_gap = max(
                    1,
                    min(chase.escape_threshold - 1, chase.current_gap),
                )
                chase.round_number += 1
                chase.max_rounds = max(chase.max_rounds, chase.round_number)
                chase.acted_actor_ids = []
            else:
                if chase.status != ChaseStatus.AWAITING_KEEPER_RESOLUTION:
                    raise ValueError(self._message("chase_no_candidate", effective_language))
                expected_candidate = (
                    ChaseOutcomeCandidate.CAUGHT
                    if request.decision == KeeperChaseDecision.CONFIRM_CAUGHT
                    else ChaseOutcomeCandidate.ESCAPED
                )
                if chase.outcome_candidate != expected_candidate:
                    raise ValueError(self._message("chase_decision_mismatch", effective_language))
                chase.status = (
                    ChaseStatus.CAUGHT
                    if expected_candidate == ChaseOutcomeCandidate.CAUGHT
                    else ChaseStatus.ESCAPED
                )
                chase.resolved_at = current_time
                chase.resolved_by_operator_id = request.operator_id

            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=chase.chase_id,
                current_time=current_time,
                details={
                    "chase_action": "decision",
                    "decision": request.decision.value,
                    "status": chase.status.value,
                    "outcome_candidate": (
                        chase.outcome_candidate.value
                        if chase.outcome_candidate is not None
                        else None
                    ),
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_chase_decision",
                language=effective_language,
            )
            return KeeperChaseDecisionResponse(
                message=self._message("chase_decision_recorded", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                decision=request.decision,
                chase_context=chase,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="chase_decision_state_conflict",
                    message=message,
                    scope="chase_decision_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "chase_decision_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="chase_decision_invalid",
                    message=message,
                    scope="chase_decision_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_npc_melee_attack(
        self,
        session_id: str,
        request: InvestigatorNpcMeleeAttackRequest,
    ) -> InvestigatorNpcMeleeAttackResponse:
        session = self._load_session(
            session_id,
            language=self._resolve_language(request.language_preference),
        )
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        if session.status != SessionStatus.ACTIVE:
            raise ValueError("只有进行中的会话可以执行战斗行动。")
        self._require_no_active_development_phase(session, effective_language)
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        combat = self._require_active_combat_context(session)
        current_entry = self._require_current_combat_entry(
            combat,
            actor_id=request.actor_id,
            actor_kind=CombatActorKind.INVESTIGATOR,
        )
        if combat.current_turn_action_recorded:
            raise ConflictError("当前行动位已经完成；请等待 Keeper 推进战斗顺序。")
        if combat.pending_npc_attack is not None:
            raise ConflictError("当前仍有 NPC 攻击等待调查员回应。")
        target_entry = next(
            (
                entry
                for entry in combat.turn_order
                if entry.actor_id == request.target_npc_id
                and entry.actor_kind == CombatActorKind.NPC
            ),
            None,
        )
        if target_entry is None or request.target_npc_id not in combat.selected_npc_ids:
            raise ValueError("目标 NPC 不在当前战斗顺序中。")

        attacker = self._get_participant(
            session,
            current_entry.actor_id,
            language=effective_language,
        )
        if attacker.kind != ParticipantKind.HUMAN:
            raise PermissionError("这条受监督战斗路径只接受人类调查员的明确行动。")
        npc, profile, npc_runtime = self._require_combat_npc(
            session,
            request.target_npc_id,
        )
        if npc_runtime.combat_status == NpcCombatStatus.DEFEATED:
            raise ConflictError(f"{npc.name} 已失去战斗能力。")
        attacker_state = session.character_states.get(attacker.actor_id)
        attack_label = "格斗（斗殴）"
        attack_target_value = self._require_character_combat_skill(
            attacker,
            attacker_state,
            attack_label,
        )
        defense_label = "闪避"
        defense_target_value = profile.dodge
        dice_result = self._execute_dice_check(
            session_id=session.session_id,
            actor_id=attacker.actor_id,
            check_kind=DiceCheckKind.ATTACK_MELEE,
            label=attack_label,
            target_value=attack_target_value,
            language=effective_language,
            opposed_label=defense_label,
            opposed_target_value=defense_target_value,
        )
        if dice_result.opposed_roll is None:
            raise ValueError("melee attack execution did not return an NPC defense roll")
        attack_resolution = evaluate_melee_attack_resolution(
            actor_roll=dice_result.roll,
            defender_roll=dice_result.opposed_roll,
            defense_mode=AttackDefenseMode.DODGE,
        )

        final_damage = 0
        damage_expression: str | None = None
        if attack_resolution == AttackResolution.HIT:
            damage_expression = "1d3+db"
            raw_damage = roll_damage_expression(
                damage_expression,
                db_expression=compute_damage_bonus_expression(
                    strength=attacker.character.attributes.strength,
                    size=attacker.character.attributes.size,
                ),
            )
            final_damage = max(0, raw_damage - profile.armor_value)
            self._apply_npc_combat_damage(npc_runtime, final_damage)
        condition_label = self._npc_combat_condition_label(npc_runtime.combat_status)
        combat.current_turn_action_recorded = True
        current_time = datetime.now(timezone.utc)
        event_text = (
            f"{attacker.display_name} 向 {npc.name} 发起近战攻击："
            f"{self._attack_resolution_public_label(attack_resolution)}"
        )
        if final_damage:
            event_text += f"，造成 {final_damage} 点伤害（{condition_label}）"
        event_text += "。"
        session.timeline.append(
            SessionEvent(
                event_type=EventType.MANUAL_ACTION,
                actor_id=attacker.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=VisibilityScope.PUBLIC,
                visible_to=[],
                text=event_text,
                structured_payload={
                    "control_type": "investigator_npc_melee_attack",
                    "target_npc_id": npc.npc_id,
                    "attack_resolution": attack_resolution.value,
                    "final_damage": final_damage,
                    "target_condition": npc_runtime.combat_status.value,
                    "rules_reference": COC7_COMBAT_RULE_REFERENCE,
                },
                is_authoritative=True,
                language_preference=effective_language,
                created_at=current_time,
            )
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=attacker.actor_id,
                subject_id=npc.npc_id,
                session_version=expected_version + 1,
                details={
                    "combat_action": "investigator_npc_melee_attack",
                    "attack_resolution": attack_resolution.value,
                    "final_damage": final_damage,
                    "target_condition": npc_runtime.combat_status.value,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="investigator_npc_melee_attack",
            language=effective_language,
        )
        return InvestigatorNpcMeleeAttackResponse(
            message=event_text,
            session_id=session.session_id,
            viewer_id=attacker.actor_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_npc_id=npc.npc_id,
            target_npc_name=npc.name,
            attack_label=attack_label,
            attack_target_value=attack_target_value,
            defense_mode=AttackDefenseMode.DODGE,
            defense_label=defense_label,
            defense_target_value=defense_target_value,
            roll=dice_result.roll,
            defender_roll=dice_result.opposed_roll,
            attack_resolution=attack_resolution,
            success=attack_resolution == AttackResolution.HIT,
            damage_expression=damage_expression,
            final_damage=final_damage,
            target_condition_label=condition_label,
            target_defeated=npc_runtime.combat_status == NpcCombatStatus.DEFEATED,
        )

    def declare_keeper_npc_attack(
        self,
        session_id: str,
        request: KeeperNpcAttackDeclarationRequest,
    ) -> KeeperNpcAttackDeclarationResponse:
        session = self._load_session(
            session_id,
            language=self._resolve_language(request.language_preference),
        )
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="npc_attack_operator_not_authorized",
                message="只有本局 Keeper 可以声明 NPC 攻击。",
                scope="npc_attack_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        if session.status != SessionStatus.ACTIVE:
            raise ValueError("只有进行中的会话可以声明 NPC 攻击。")
        if not request.declaration_confirmed:
            raise ValueError("Keeper 必须明确确认这次 NPC 攻击声明。")
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        combat = self._require_active_combat_context(session)
        self._require_current_combat_entry(
            combat,
            actor_id=request.npc_id,
            actor_kind=CombatActorKind.NPC,
        )
        if combat.current_turn_action_recorded:
            raise ConflictError("当前 NPC 行动位已经完成。")
        if combat.pending_npc_attack is not None:
            raise ConflictError("当前已有 NPC 攻击等待调查员回应。")
        npc, profile, npc_runtime = self._require_combat_npc(session, request.npc_id)
        if npc_runtime.combat_status == NpcCombatStatus.DEFEATED:
            raise ConflictError(f"{npc.name} 已失去战斗能力。")
        target = self._get_participant(
            session,
            request.target_actor_id,
            language=effective_language,
        )
        if target.kind != ParticipantKind.HUMAN:
            raise ValueError("NPC 攻击必须指向可亲自选择闪避或反击的人类调查员。")
        if target.actor_id not in combat.participant_actor_ids:
            raise ValueError("目标调查员不在当前战斗顺序中。")
        target_state = self._ensure_character_state(
            session,
            actor_id=target.actor_id,
            current_time=datetime.now(timezone.utc),
            language=effective_language,
        )
        if target_state.death_confirmed or target_state.is_unconscious:
            raise ValueError("目标调查员当前无法进行闪避或反击。")

        current_time = datetime.now(timezone.utc)
        pending = PendingNpcAttack(
            npc_id=npc.npc_id,
            npc_display_name=npc.name,
            target_actor_id=target.actor_id,
            target_display_name=target.display_name,
            attack_label=profile.attack_label,
            declared_by_operator_id=request.operator_id,
            round_number=combat.round_number,
            created_at=current_time,
        )
        combat.pending_npc_attack = pending
        event_text = (
            f"Keeper 声明 {npc.name} 向 {target.display_name} 发起"
            f"{profile.attack_label}；目标调查员请选择闪避或反击。"
        )
        session.timeline.append(
            SessionEvent(
                event_type=EventType.MANUAL_ACTION,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.PUBLIC,
                visible_to=[],
                text=event_text,
                structured_payload={
                    "control_type": "keeper_npc_attack_declaration",
                    "npc_id": npc.npc_id,
                    "target_actor_id": target.actor_id,
                    "round_number": combat.round_number,
                },
                is_authoritative=True,
                language_preference=effective_language,
                created_at=current_time,
            )
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=npc.npc_id,
                session_version=expected_version + 1,
                details={
                    "combat_action": "declare_npc_attack",
                    "target_actor_id": target.actor_id,
                    "round_number": combat.round_number,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="keeper_npc_attack_declared",
            language=effective_language,
        )
        return KeeperNpcAttackDeclarationResponse(
            message=event_text,
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            pending_attack=pending,
            combat_context=combat,
        )

    def resolve_investigator_npc_defense(
        self,
        session_id: str,
        request: InvestigatorNpcDefenseRequest,
    ) -> InvestigatorNpcDefenseResponse:
        session = self._load_session(
            session_id,
            language=self._resolve_language(request.language_preference),
        )
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        if session.status != SessionStatus.ACTIVE:
            raise ValueError("只有进行中的会话可以回应 NPC 攻击。")
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        combat = self._require_active_combat_context(session)
        pending = combat.pending_npc_attack
        if pending is None:
            raise ValueError("当前没有等待回应的 NPC 攻击。")
        if pending.target_actor_id != request.actor_id:
            raise PermissionError("只有被攻击的调查员可以选择闪避或反击。")
        self._require_current_combat_entry(
            combat,
            actor_id=pending.npc_id,
            actor_kind=CombatActorKind.NPC,
        )
        defender = self._get_participant(
            session,
            request.actor_id,
            language=effective_language,
        )
        if defender.kind != ParticipantKind.HUMAN:
            raise PermissionError("这条受监督防御路径只接受目标人类调查员本人回应。")
        defender_state = self._ensure_character_state(
            session,
            actor_id=defender.actor_id,
            current_time=datetime.now(timezone.utc),
            language=effective_language,
        )
        if defender_state.death_confirmed or defender_state.is_unconscious:
            raise ConflictError("目标调查员当前无法进行闪避或反击。")
        npc, profile, npc_runtime = self._require_combat_npc(
            session,
            pending.npc_id,
        )
        defense_label = (
            "闪避"
            if request.defense_mode == AttackDefenseMode.DODGE
            else "格斗（斗殴）"
        )
        defense_target_value = self._require_character_combat_skill(
            defender,
            defender_state,
            defense_label,
        )
        dice_result = self._execute_dice_check(
            session_id=session.session_id,
            actor_id=npc.npc_id,
            check_kind=DiceCheckKind.ATTACK_MELEE,
            label=profile.attack_label,
            target_value=profile.fighting_brawl,
            language=effective_language,
            opposed_label=defense_label,
            opposed_target_value=defense_target_value,
        )
        if dice_result.opposed_roll is None:
            raise ValueError("NPC attack execution did not return an investigator defense roll")
        attack_resolution = evaluate_melee_attack_resolution(
            actor_roll=dice_result.roll,
            defender_roll=dice_result.opposed_roll,
            defense_mode=request.defense_mode,
        )

        current_time = datetime.now(timezone.utc)
        damage_target_id: str | None = None
        damage_target_name: str | None = None
        damage_expression: str | None = None
        final_damage = 0
        hp_before: int | None = None
        hp_after: int | None = None
        target_condition_label: str | None = None
        kp_follow_up_required = False
        if attack_resolution == AttackResolution.HIT:
            damage_target_id = defender.actor_id
            damage_target_name = defender.display_name
            damage_expression = profile.damage_expression
            final_damage = roll_damage_expression(
                damage_expression,
                db_expression=compute_damage_bonus_expression(
                    strength=profile.strength,
                    size=profile.size,
                ),
            )
            hp_before = defender_state.current_hit_points
            hp_after = max(0, hp_before - final_damage)
            wound = evaluate_wound_aftermath(
                final_damage=final_damage,
                hp_after=hp_after,
                max_hit_points=defender.character.max_hit_points,
            )
            defender_state.current_hit_points = hp_after
            self._apply_humane_wound_state(
                defender_state,
                heavy_wound=wound.heavy_wound,
                unconscious=wound.unconscious,
                dying=wound.dying,
                stable=wound.stable,
                rescue_window_open=wound.rescue_window_open,
                death_confirmed=False,
                current_time=current_time,
            )
            kp_follow_up_required = wound.kp_follow_up_required
            target_condition_label = self._render_wound_state_label(defender_state)
            if wound.kp_follow_up_required:
                _hit_location_roll, hit_location = roll_hit_location()
                self._queue_heavy_wound_follow_up_prompt(
                    session=session,
                    pending_context=PendingDamageContext(
                        source_actor_id=npc.npc_id,
                        target_actor_id=defender.actor_id,
                        target_display_name=defender.display_name,
                        attack_mode="melee",
                        attack_label=profile.attack_label,
                        created_at=current_time,
                    ),
                    target_actor_name=defender.display_name,
                    target_actor_id=defender.actor_id,
                    hit_location_status=HitLocationStatus.ROLLED,
                    hit_location=hit_location,
                    final_damage=final_damage,
                    hp_before=hp_before,
                    hp_after=hp_after,
                    threshold=max(1, (defender.character.max_hit_points + 1) // 2),
                    dying=wound.dying,
                    current_time=current_time,
                )
        elif attack_resolution == AttackResolution.COUNTERATTACK_SUCCESS:
            damage_target_id = npc.npc_id
            damage_target_name = npc.name
            damage_expression = "1d3+db"
            raw_damage = roll_damage_expression(
                damage_expression,
                db_expression=compute_damage_bonus_expression(
                    strength=defender.character.attributes.strength,
                    size=defender.character.attributes.size,
                ),
            )
            final_damage = max(0, raw_damage - profile.armor_value)
            self._apply_npc_combat_damage(npc_runtime, final_damage)
            target_condition_label = self._npc_combat_condition_label(
                npc_runtime.combat_status
            )

        combat.pending_npc_attack = None
        combat.current_turn_action_recorded = True
        resolution_label = self._attack_resolution_public_label(attack_resolution)
        event_text = (
            f"{defender.display_name} 以{defense_label}回应 {npc.name} 的攻击："
            f"{resolution_label}"
        )
        if final_damage and damage_target_name:
            event_text += f"；{damage_target_name} 承受 {final_damage} 点伤害"
            if target_condition_label:
                event_text += f"（{target_condition_label}）"
        event_text += "。"
        session.timeline.append(
            SessionEvent(
                event_type=EventType.MANUAL_ACTION,
                actor_id=defender.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=VisibilityScope.PUBLIC,
                visible_to=[],
                text=event_text,
                structured_payload={
                    "control_type": "investigator_npc_defense",
                    "npc_id": npc.npc_id,
                    "target_actor_id": defender.actor_id,
                    "defense_mode": request.defense_mode.value,
                    "attack_resolution": attack_resolution.value,
                    "damage_target_id": damage_target_id,
                    "final_damage": final_damage,
                    "target_condition": (
                        npc_runtime.combat_status.value
                        if damage_target_id == npc.npc_id
                        else target_condition_label
                    ),
                    "rules_reference": COC7_COMBAT_RULE_REFERENCE,
                },
                is_authoritative=True,
                language_preference=effective_language,
                created_at=current_time,
            )
        )
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=defender.actor_id,
                subject_id=npc.npc_id,
                session_version=expected_version + 1,
                details={
                    "combat_action": "investigator_npc_defense",
                    "defense_mode": request.defense_mode.value,
                    "attack_resolution": attack_resolution.value,
                    "damage_target_id": damage_target_id,
                    "final_damage": final_damage,
                },
                created_at=current_time,
            )
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="investigator_npc_defense_resolved",
            language=effective_language,
        )
        return InvestigatorNpcDefenseResponse(
            message=event_text,
            session_id=session.session_id,
            viewer_id=defender.actor_id,
            state_version=session.state_version,
            language_preference=effective_language,
            npc_id=npc.npc_id,
            npc_name=npc.name,
            defense_mode=request.defense_mode,
            defense_label=defense_label,
            defense_target_value=defense_target_value,
            roll=dice_result.roll,
            defender_roll=dice_result.opposed_roll,
            attack_resolution=attack_resolution,
            damage_target_id=damage_target_id,
            damage_target_name=damage_target_name,
            damage_expression=damage_expression,
            final_damage=final_damage,
            hp_before=hp_before,
            hp_after=hp_after,
            target_condition_label=target_condition_label,
            npc_defeated=npc_runtime.combat_status == NpcCombatStatus.DEFEATED,
            kp_follow_up_required=kp_follow_up_required,
        )

    def perform_investigator_melee_attack(
        self,
        session_id: str,
        request: InvestigatorMeleeAttackRequest,
    ) -> InvestigatorMeleeAttackResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="melee_attack_session_not_found",
                    message=message,
                    scope="melee_attack_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "target_actor_id": request.target_actor_id,
            "attack_label": request.attack_label,
        }
        try:
            attacker = self._get_participant(session, request.actor_id, language=error_language)
            defender = self._get_participant(
                session,
                request.target_actor_id,
                language=error_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("melee_attack_session_completed", effective_language))
            self._require_no_active_development_phase(session, effective_language)

            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            attacker_state = self._ensure_character_state(
                session,
                actor_id=request.actor_id,
                current_time=current_time,
                language=effective_language,
            )
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.ATTACK_MELEE,
                label=request.attack_label.strip(),
                target_value=request.attack_target_value,
                language=effective_language,
                opposed_label=request.defense_label.strip(),
                opposed_target_value=request.defense_target_value,
            )
            if dice_result.opposed_roll is None or dice_result.opposed_resolution is None:
                raise ValueError("melee attack execution did not return a defender roll")

            attack_resolution = evaluate_melee_attack_resolution(
                actor_roll=dice_result.roll,
                defender_roll=dice_result.opposed_roll,
                defense_mode=request.defense_mode,
            )
            if attack_resolution == AttackResolution.HIT:
                attacker_state.pending_damage_context = PendingDamageContext(
                    source_actor_id=request.actor_id,
                    target_actor_id=defender.actor_id,
                    target_display_name=defender.display_name,
                    attack_mode="melee",
                    attack_label=request.attack_label.strip(),
                    created_at=current_time,
                )
            else:
                attacker_state.pending_damage_context = None
            attacker_state.last_updated_at = current_time
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_melee_attack",
                language=effective_language,
            )
            return InvestigatorMeleeAttackResponse(
                message=self._message("melee_attack_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=defender.actor_id,
                target_actor_name=defender.display_name,
                attack_label=request.attack_label.strip(),
                attack_target_value=request.attack_target_value,
                defense_mode=request.defense_mode,
                defense_label=request.defense_label.strip(),
                defense_target_value=request.defense_target_value,
                roll=dice_result.roll,
                defender_roll=dice_result.opposed_roll,
                opposed_resolution=dice_result.opposed_resolution,
                attack_resolution=attack_resolution,
                success=attack_resolution == AttackResolution.HIT,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="melee_attack_state_conflict",
                    message=message,
                    scope="melee_attack_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "melee_attack_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="melee_attack_invalid",
                    message=message,
                    scope="melee_attack_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_ranged_attack(
        self,
        session_id: str,
        request: InvestigatorRangedAttackRequest,
    ) -> InvestigatorRangedAttackResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="ranged_attack_session_not_found",
                    message=message,
                    scope="ranged_attack_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "target_actor_id": request.target_actor_id,
            "attack_label": request.attack_label,
        }
        try:
            self._get_participant(session, request.actor_id, language=error_language)
            defender = self._get_participant(
                session,
                request.target_actor_id,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("ranged_attack_session_completed", effective_language))
            self._require_no_active_development_phase(session, effective_language)

            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            attacker_state = self._ensure_character_state(
                session,
                actor_id=request.actor_id,
                current_time=current_time,
                language=effective_language,
            )
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.ATTACK_RANGED,
                label=request.attack_label.strip(),
                target_value=request.attack_target_value,
                language=effective_language,
                bonus_dice=request.bonus_dice,
                penalty_dice=request.penalty_dice,
            )
            attack_resolution = evaluate_ranged_attack_resolution(dice_result.roll)
            if attack_resolution == AttackResolution.HIT:
                attacker_state.pending_damage_context = PendingDamageContext(
                    source_actor_id=request.actor_id,
                    target_actor_id=defender.actor_id,
                    target_display_name=defender.display_name,
                    attack_mode="ranged",
                    attack_label=request.attack_label.strip(),
                    created_at=current_time,
                )
            else:
                attacker_state.pending_damage_context = None
            attacker_state.last_updated_at = current_time
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_ranged_attack",
                language=effective_language,
            )
            return InvestigatorRangedAttackResponse(
                message=self._message("ranged_attack_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=defender.actor_id,
                target_actor_name=defender.display_name,
                attack_label=request.attack_label.strip(),
                attack_target_value=request.attack_target_value,
                modifier_label=request.modifier_label,
                roll=dice_result.roll,
                attack_resolution=attack_resolution,
                success=attack_resolution == AttackResolution.HIT,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="ranged_attack_state_conflict",
                    message=message,
                    scope="ranged_attack_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "ranged_attack_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="ranged_attack_invalid",
                    message=message,
                    scope="ranged_attack_request",
                    **error_context,
                )
            ) from exc

    def resolve_investigator_damage(
        self,
        session_id: str,
        request: InvestigatorDamageResolutionRequest,
    ) -> InvestigatorDamageResolutionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="damage_resolution_session_not_found",
                    message=message,
                    scope="damage_resolution_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "target_actor_id": request.target_actor_id,
            "damage_expression": request.damage_expression,
        }
        try:
            attacker = self._get_participant(session, request.actor_id, language=error_language)
            target = self._get_participant(
                session,
                request.target_actor_id,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("damage_resolution_session_completed", effective_language))
            self._require_no_active_development_phase(session, effective_language)

            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            attacker_state = self._ensure_character_state(
                session,
                actor_id=request.actor_id,
                current_time=current_time,
                language=effective_language,
            )
            target_state = self._ensure_character_state(
                session,
                actor_id=request.target_actor_id,
                current_time=current_time,
                language=effective_language,
            )
            pending_context = attacker_state.pending_damage_context
            if pending_context is None:
                raise ValueError(self._message("damage_resolution_requires_hit", effective_language))
            if pending_context.target_actor_id != target.actor_id:
                raise ValueError(self._message("damage_resolution_target_mismatch", effective_language))

            db_expression = compute_damage_bonus_expression(
                strength=attacker.character.attributes.strength,
                size=attacker.character.attributes.size,
            )
            raw_damage = roll_damage_expression(
                request.damage_expression,
                db_expression=db_expression,
            )
            if request.damage_bonus_expression:
                raw_damage += roll_damage_expression(
                    request.damage_bonus_expression,
                    db_expression=db_expression,
                )
            raw_damage = max(0, raw_damage)
            armor_absorbed = min(request.armor_value, raw_damage)
            final_damage = max(0, raw_damage - armor_absorbed)
            hp_before = target_state.current_hit_points
            hp_after = max(0, hp_before - final_damage)
            if request.skip_hit_location:
                hit_location_status = HitLocationStatus.KP_OVERRIDE
                hit_location_roll = None
                hit_location = None
            else:
                hit_location_roll, hit_location = roll_hit_location()
                hit_location_status = HitLocationStatus.ROLLED
            heavy_wound_threshold = max(1, (target.character.max_hit_points + 1) // 2)
            wound_aftermath = evaluate_wound_aftermath(
                final_damage=final_damage,
                hp_after=hp_after,
                max_hit_points=target.character.max_hit_points,
            )
            target_state.current_hit_points = hp_after
            self._apply_humane_wound_state(
                target_state,
                heavy_wound=wound_aftermath.heavy_wound,
                unconscious=wound_aftermath.unconscious,
                dying=wound_aftermath.dying,
                stable=wound_aftermath.stable,
                rescue_window_open=wound_aftermath.rescue_window_open,
                death_confirmed=False,
                current_time=current_time,
            )
            attacker_state.pending_damage_context = None
            attacker_state.last_updated_at = current_time
            if wound_aftermath.kp_follow_up_required:
                self._queue_heavy_wound_follow_up_prompt(
                    session=session,
                    pending_context=pending_context,
                    target_actor_name=target.display_name,
                    target_actor_id=target.actor_id,
                    hit_location_status=hit_location_status,
                    hit_location=hit_location,
                    final_damage=final_damage,
                    hp_before=hp_before,
                    hp_after=hp_after,
                    threshold=heavy_wound_threshold,
                    dying=wound_aftermath.dying,
                    current_time=current_time,
                )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_damage_resolution",
                language=effective_language,
            )
            return InvestigatorDamageResolutionResponse(
                message=self._message("damage_resolution_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=target.actor_id,
                target_actor_name=target.display_name,
                damage_expression=request.damage_expression,
                damage_bonus_expression=request.damage_bonus_expression,
                armor_value=request.armor_value,
                raw_damage=raw_damage,
                armor_absorbed=armor_absorbed,
                final_damage=final_damage,
                hp_before=hp_before,
                hp_after=hp_after,
                hit_location_status=hit_location_status,
                hit_location_roll=hit_location_roll,
                hit_location=hit_location,
                heavy_wound=wound_aftermath.heavy_wound,
                heavy_wound_threshold=heavy_wound_threshold,
                is_unconscious=wound_aftermath.unconscious,
                is_dying=wound_aftermath.dying,
                is_stable=wound_aftermath.stable,
                rescue_window_open=wound_aftermath.rescue_window_open,
                death_confirmed=False,
                fatal_risk=wound_aftermath.fatal_risk,
                kp_follow_up_required=wound_aftermath.kp_follow_up_required,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="damage_resolution_state_conflict",
                    message=message,
                    scope="damage_resolution_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "damage_resolution_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="damage_resolution_invalid",
                    message=message,
                    scope="damage_resolution_request",
                    **error_context,
                )
            ) from exc

    def perform_investigator_first_aid(
        self,
        session_id: str,
        request: InvestigatorFirstAidRequest,
    ) -> InvestigatorFirstAidResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="first_aid_session_not_found",
                    message=message,
                    scope="first_aid_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "target_actor_id": request.target_actor_id,
            "skill_name": request.skill_name,
        }
        try:
            healer = self._get_participant(session, request.actor_id, language=error_language)
            target = self._get_participant(
                session,
                request.target_actor_id,
                language=effective_language,
            )
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("first_aid_session_completed", effective_language))
            self._require_no_active_development_phase(session, effective_language)

            skill_name = request.skill_name.strip()
            if skill_name not in {"急救", "医学"}:
                raise ValueError(
                    self._message(
                        "first_aid_skill_not_found",
                        effective_language,
                        skill_name=skill_name,
                    )
                )
            healer_state = session.character_states.get(request.actor_id)
            skill_value = int(
                self._current_skill_scores(healer, healer_state).get(skill_name, 0)
            )
            if skill_value <= 0:
                raise ValueError(
                    self._message(
                        "first_aid_skill_not_found",
                        effective_language,
                        skill_name=skill_name,
                    )
                )

            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            target_state = self._ensure_character_state(
                session,
                actor_id=request.target_actor_id,
                current_time=current_time,
                language=effective_language,
            )
            if target_state.death_confirmed:
                raise ValueError(self._message("first_aid_target_deceased", effective_language))
            if not target_state.is_unconscious and not target_state.is_dying:
                raise ValueError(
                    self._message("first_aid_target_not_in_danger", effective_language)
                )

            before_state_label = self._render_wound_state_label(target_state)
            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.SKILL,
                label=skill_name,
                target_value=skill_value,
                language=effective_language,
            )
            self._record_skill_development_mark(
                session=session,
                actor_id=request.actor_id,
                skill_name=skill_name,
                skill_value=skill_value,
                check_succeeded=dice_result.success,
                bonus_dice=0,
                source_check_id=f"first-aid-check-{uuid4().hex}",
                current_time=current_time,
            )
            if dice_result.success:
                self._apply_humane_wound_state(
                    target_state,
                    heavy_wound=target_state.heavy_wound_active,
                    unconscious=True,
                    dying=False,
                    stable=True,
                    rescue_window_open=False,
                    death_confirmed=False,
                    current_time=current_time,
                )
                self._update_combat_follow_up_prompts_for_actor(
                    session=session,
                    actor_id=target.actor_id,
                    actor_name=target.display_name,
                    current_time=current_time,
                    note=self._message(
                        "first_aid_prompt_note_success",
                        effective_language,
                        healer_name=healer.display_name,
                        skill_name=skill_name,
                    ),
                    prompt_text=f"{target.display_name}伤势后续仍需 KP 裁定",
                    language=effective_language,
                )
            else:
                self._update_combat_follow_up_prompts_for_actor(
                    session=session,
                    actor_id=target.actor_id,
                    actor_name=target.display_name,
                    current_time=current_time,
                    note=self._message(
                        "first_aid_prompt_note_failure",
                        effective_language,
                        healer_name=healer.display_name,
                        skill_name=skill_name,
                    ),
                    language=effective_language,
                )
            target_state.last_updated_at = current_time
            after_state_label = self._render_wound_state_label(target_state)
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_first_aid",
                language=effective_language,
            )
            return InvestigatorFirstAidResponse(
                message=self._message("first_aid_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=target.actor_id,
                target_actor_name=target.display_name,
                skill_name=skill_name,
                skill_value=skill_value,
                roll=dice_result.roll,
                success=dice_result.success,
                before_state_label=before_state_label,
                after_state_label=after_state_label,
                is_unconscious=target_state.is_unconscious,
                is_dying=target_state.is_dying,
                is_stable=target_state.is_stable,
                rescue_window_open=target_state.rescue_window_open,
                death_confirmed=target_state.death_confirmed,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="first_aid_state_conflict",
                    message=message,
                    scope="first_aid_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "first_aid_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="first_aid_invalid",
                    message=message,
                    scope="first_aid_request",
                    **error_context,
                )
            ) from exc

    def resolve_keeper_wound_status(
        self,
        session_id: str,
        actor_id: str,
        request: KeeperWoundResolutionRequest,
    ) -> KeeperWoundResolutionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_wound_resolution_session_not_found",
                    message=message,
                    scope="keeper_wound_resolution_session",
                    session_id=session_id,
                    actor_id=actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": actor_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="keeper_wound_resolution_operator_not_authorized",
                    message=self._message("operator_not_authorized", effective_language),
                    scope="keeper_wound_resolution_operator",
                    **error_context,
                ),
            )
            target = self._get_participant(session, actor_id, language=effective_language)
            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            target_state = self._ensure_character_state(
                session,
                actor_id=actor_id,
                current_time=current_time,
                language=effective_language,
            )
            if (
                not target_state.heavy_wound_active
                and not target_state.is_unconscious
                and not target_state.is_dying
                and not target_state.death_confirmed
            ):
                raise ValueError(
                    self._message("keeper_wound_resolution_not_required", effective_language)
                )

            if request.resolution == KeeperWoundResolution.KEEP_RESCUE_WINDOW_OPEN:
                self._apply_humane_wound_state(
                    target_state,
                    heavy_wound=target_state.heavy_wound_active,
                    unconscious=True,
                    dying=True,
                    stable=False,
                    rescue_window_open=True,
                    death_confirmed=False,
                    current_time=current_time,
                )
                self._update_combat_follow_up_prompts_for_actor(
                    session=session,
                    actor_id=actor_id,
                    actor_name=target.display_name,
                    current_time=current_time,
                    note=self._message(
                        "keeper_wound_prompt_note_rescue_window_kept",
                        effective_language,
                    ),
                    prompt_text=f"{target.display_name}处于濒死状态，短时抢救窗口仍开启",
                    language=effective_language,
                )
                message = self._message(
                    "keeper_wound_resolution_rescue_window_kept",
                    effective_language,
                    actor_name=target.display_name,
                )
            elif request.resolution == KeeperWoundResolution.STABILIZE_UNCONSCIOUS:
                self._apply_humane_wound_state(
                    target_state,
                    heavy_wound=target_state.heavy_wound_active,
                    unconscious=True,
                    dying=False,
                    stable=True,
                    rescue_window_open=False,
                    death_confirmed=False,
                    current_time=current_time,
                )
                self._update_combat_follow_up_prompts_for_actor(
                    session=session,
                    actor_id=actor_id,
                    actor_name=target.display_name,
                    current_time=current_time,
                    note=self._message(
                        "keeper_wound_prompt_note_stabilized",
                        effective_language,
                    ),
                    prompt_text=f"{target.display_name}伤势后续仍需 KP 裁定",
                    language=effective_language,
                )
                message = self._message(
                    "keeper_wound_resolution_stabilized",
                    effective_language,
                    actor_name=target.display_name,
                )
            else:
                self._apply_humane_wound_state(
                    target_state,
                    heavy_wound=False,
                    unconscious=False,
                    dying=False,
                    stable=False,
                    rescue_window_open=False,
                    death_confirmed=True,
                    current_time=current_time,
                )
                self._update_combat_follow_up_prompts_for_actor(
                    session=session,
                    actor_id=actor_id,
                    actor_name=target.display_name,
                    current_time=current_time,
                    note=self._message(
                        "keeper_wound_prompt_note_death_confirmed",
                        effective_language,
                    ),
                    mark_completed=True,
                    prompt_text=f"{target.display_name}状态已由 KP 确认为死亡",
                    language=effective_language,
                )
                message = self._message(
                    "keeper_wound_resolution_death_confirmed",
                    effective_language,
                    actor_name=target.display_name,
                )

            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_wound_resolution",
                language=effective_language,
            )
            return KeeperWoundResolutionResponse(
                message=message,
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                actor_id=actor_id,
                death_confirmed=target_state.death_confirmed,
                is_unconscious=target_state.is_unconscious,
                is_dying=target_state.is_dying,
                is_stable=target_state.is_stable,
                rescue_window_open=target_state.rescue_window_open,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_wound_resolution_state_conflict",
                    message=message,
                    scope="keeper_wound_resolution_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_wound_resolution_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_wound_resolution_invalid",
                    message=message,
                    scope="keeper_wound_resolution_request",
                    **error_context,
                )
            ) from exc

    def record_keeper_wound_recovery(
        self,
        session_id: str,
        actor_id: str,
        request: KeeperWoundRecoveryRequest,
    ) -> KeeperWoundRecoveryResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_wound_recovery_session_not_found",
                    message=self._message("session_not_found", error_language, session_id=session_id),
                    scope="keeper_wound_recovery_session",
                    session_id=session_id,
                    actor_id=actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": actor_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="keeper_wound_recovery_operator_not_authorized",
                    message=self._message("operator_not_authorized", effective_language),
                    scope="keeper_wound_recovery_operator",
                    **error_context,
                ),
            )
            if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                raise ValueError(
                    self._message("keeper_wound_recovery_session_unavailable", effective_language)
                )
            if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
                raise ValueError(
                    self._message("keeper_wound_recovery_combat_active", effective_language)
                )
            if session.chase_context is not None and session.chase_context.status in {
                ChaseStatus.ACTIVE,
                ChaseStatus.AWAITING_KEEPER_RESOLUTION,
            }:
                raise ValueError(
                    self._message("keeper_wound_recovery_chase_active", effective_language)
                )
            if any(
                state.pending_damage_context is not None
                for state in session.character_states.values()
            ):
                raise ValueError(
                    self._message("keeper_wound_recovery_pending_damage", effective_language)
                )
            if not request.elapsed_interval_confirmed:
                raise ValueError(
                    self._message("keeper_wound_recovery_interval_unconfirmed", effective_language)
                )

            target = self._get_participant(session, actor_id, language=effective_language)
            current_time = datetime.now(timezone.utc)
            target_state = self._ensure_character_state(
                session,
                actor_id=actor_id,
                current_time=current_time,
                language=effective_language,
            )
            if target_state.death_confirmed:
                raise ValueError(
                    self._message("keeper_wound_recovery_target_deceased", effective_language)
                )
            if target_state.is_dying or target_state.rescue_window_open:
                raise ValueError(
                    self._message("keeper_wound_recovery_target_dying", effective_language)
                )
            if target_state.is_unconscious and not target_state.is_stable:
                raise ValueError(
                    self._message("keeper_wound_recovery_target_unstable", effective_language)
                )
            if target_state.current_hit_points >= target.character.max_hit_points:
                raise ValueError(
                    self._message("keeper_wound_recovery_target_full_hp", effective_language)
                )
            if not target_state.heavy_wound_active and (
                request.rest_quality != RecoveryRestQuality.STANDARD
                or request.medical_caregiver_actor_id is not None
            ):
                raise ValueError(
                    self._message("keeper_wound_recovery_regular_options", effective_language)
                )
            if target_state.heavy_wound_active and request.elapsed_days != 7:
                raise ValueError(
                    self._message("keeper_wound_recovery_major_requires_week", effective_language)
                )

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            caregiver = None
            medical_skill_roll = None
            if request.medical_caregiver_actor_id is not None:
                caregiver = self._get_participant(
                    session,
                    request.medical_caregiver_actor_id,
                    language=effective_language,
                )
                caregiver_state = session.character_states.get(caregiver.actor_id)
                medicine_value = int(
                    self._current_skill_scores(caregiver, caregiver_state).get("医学", 0)
                )
                if medicine_value <= 0:
                    raise ValueError(
                        self._message(
                            "keeper_wound_recovery_caregiver_unqualified",
                            effective_language,
                            caregiver_name=caregiver.display_name,
                        )
                    )
                medical_skill_result = self._execute_dice_check(
                    session_id=session.session_id,
                    actor_id=caregiver.actor_id,
                    check_kind=DiceCheckKind.SKILL,
                    label="医学",
                    target_value=medicine_value,
                    language=effective_language,
                )
                medical_skill_roll = medical_skill_result.roll
                self._record_skill_development_mark(
                    session=session,
                    actor_id=caregiver.actor_id,
                    skill_name="医学",
                    skill_value=medicine_value,
                    check_succeeded=medical_skill_result.success,
                    bonus_dice=0,
                    source_check_id=f"wound-recovery-medical-check-{uuid4().hex}",
                    current_time=current_time,
                )

            constitution_roll = None
            bonus_dice = 0
            penalty_dice = 0
            recovery_die_results: tuple[int, ...] = ()
            constitution_outcome = None
            if target_state.heavy_wound_active:
                bonus_dice, penalty_dice = resolve_recovery_check_modifier(
                    rest_quality=request.rest_quality,
                    medical_outcome=(
                        medical_skill_roll.outcome if medical_skill_roll is not None else None
                    ),
                )
                constitution_roll = self._execute_dice_check(
                    session_id=session.session_id,
                    actor_id=actor_id,
                    check_kind=DiceCheckKind.ATTRIBUTE,
                    label=self._attribute_check_label("constitution"),
                    target_value=target.character.attributes.constitution,
                    language=effective_language,
                    bonus_dice=bonus_dice,
                    penalty_dice=penalty_dice,
                ).roll
                constitution_outcome = constitution_roll.outcome
                recovery_expression = recovery_dice_expression_for_outcome(constitution_outcome)
                recovery_die_count = {None: 0, "1d3": 1, "2d3": 2}[recovery_expression]
                recovery_die_results = tuple(
                    roll_damage_expression("1d3") for _ in range(recovery_die_count)
                )

            resolution = resolve_wound_recovery(
                current_hit_points=target_state.current_hit_points,
                max_hit_points=target.character.max_hit_points,
                heavy_wound_active=target_state.heavy_wound_active,
                elapsed_days=request.elapsed_days,
                constitution_outcome=constitution_outcome,
                recovery_die_results=recovery_die_results,
            )
            target_state.current_hit_points = resolution.hp_after
            recovered_from_stable_unconsciousness = (
                resolution.hp_recovered > 0 and target_state.is_stable
            )
            self._apply_humane_wound_state(
                target_state,
                heavy_wound=resolution.heavy_wound_after,
                unconscious=(
                    False if recovered_from_stable_unconsciousness else target_state.is_unconscious
                ),
                dying=False,
                stable=(False if recovered_from_stable_unconsciousness else target_state.is_stable),
                rescue_window_open=False,
                death_confirmed=False,
                current_time=current_time,
            )
            recovery_record = WoundRecoveryRecord(
                track=resolution.track,
                elapsed_days=request.elapsed_days,
                rest_quality=request.rest_quality,
                medical_caregiver_actor_id=(caregiver.actor_id if caregiver is not None else None),
                medical_caregiver_name=(caregiver.display_name if caregiver is not None else None),
                medical_skill_roll=medical_skill_roll,
                constitution_roll=constitution_roll,
                recovery_dice_expression=resolution.recovery_dice_expression,
                recovery_die_results=list(recovery_die_results),
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                hp_before=resolution.hp_before,
                hp_recovered=resolution.hp_recovered,
                hp_after=resolution.hp_after,
                max_hit_points=resolution.max_hit_points,
                heavy_wound_before=resolution.heavy_wound_before,
                heavy_wound_after=resolution.heavy_wound_after,
                recorded_by_operator_id=request.operator_id,
                rules_reference=WOUND_RECOVERY_RULE_REFERENCE,
                character_sheet_reference=WOUND_RECOVERY_SHEET_REFERENCE,
                created_at=current_time,
            )
            target_state.wound_recovery_history = [
                *target_state.wound_recovery_history[-49:],
                recovery_record,
            ]
            event_text = self._message(
                "keeper_wound_recovery_recorded",
                effective_language,
                actor_name=target.display_name,
                elapsed_days=request.elapsed_days,
                hp_recovered=resolution.hp_recovered,
                hp_before=resolution.hp_before,
                hp_after=resolution.hp_after,
                wound_status=(
                    self._message("keeper_wound_recovery_still_major", effective_language)
                    if resolution.heavy_wound_after
                    else self._message("keeper_wound_recovery_not_major", effective_language)
                ),
            )
            visible_to = [actor_id]
            if caregiver is not None and caregiver.actor_id != actor_id:
                visible_to.append(caregiver.actor_id)
            authoritative_event = SessionEvent(
                event_type=EventType.MANUAL_ACTION,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=(
                    VisibilityScope.SHARED_SUBSET
                    if len(visible_to) > 1
                    else VisibilityScope.INVESTIGATOR_PRIVATE
                ),
                visible_to=visible_to,
                text=event_text,
                structured_payload={
                    "control_type": "keeper_wound_recovery",
                    "target_actor_id": actor_id,
                    "track": resolution.track.value,
                    "elapsed_days": request.elapsed_days,
                    "hp_before": resolution.hp_before,
                    "hp_recovered": resolution.hp_recovered,
                    "hp_after": resolution.hp_after,
                    "heavy_wound_after": resolution.heavy_wound_after,
                    "rules_reference": WOUND_RECOVERY_RULE_REFERENCE,
                },
                is_authoritative=True,
                language_preference=effective_language,
                created_at=current_time,
            )
            session.timeline.append(authoritative_event)
            self._update_combat_follow_up_prompts_for_actor(
                session=session,
                actor_id=actor_id,
                actor_name=target.display_name,
                current_time=current_time,
                note=event_text,
                mark_completed=(
                    not resolution.heavy_wound_after and not target_state.is_unconscious
                ),
                prompt_text=(
                    f"{target.display_name}仍在重伤恢复期，等待下一周恢复检定"
                    if resolution.heavy_wound_after
                    else f"{target.display_name}伤势恢复已由 KP 确认"
                ),
                language=effective_language,
            )
            session.audit_log.append(
                AuditLogEntry(
                    action=AuditActionType.KEEPER_LIVE_CONTROL,
                    actor_id=request.operator_id,
                    subject_id=actor_id,
                    session_version=expected_version + 1,
                    details={
                        "control_type": "keeper_wound_recovery",
                        "recovery_id": recovery_record.recovery_id,
                        "track": resolution.track.value,
                        "elapsed_days": request.elapsed_days,
                        "hp_recovered": resolution.hp_recovered,
                        "heavy_wound_after": resolution.heavy_wound_after,
                    },
                    created_at=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_wound_recovery",
                language=effective_language,
            )
            return KeeperWoundRecoveryResponse(
                message=event_text,
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                actor_id=actor_id,
                actor_name=target.display_name,
                recovery=recovery_record,
                authoritative_event=authoritative_event,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_wound_recovery_state_conflict",
                    message=message,
                    scope="keeper_wound_recovery_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_wound_recovery_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_wound_recovery_invalid",
                    message=message,
                    scope="keeper_wound_recovery_request",
                    **error_context,
                )
            ) from exc

    def record_keeper_magic_point_recovery(
        self,
        session_id: str,
        actor_id: str,
        request: KeeperMagicPointRecoveryRequest,
    ) -> KeeperMagicPointRecoveryResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_mp_recovery_session_not_found",
                    message=self._message("session_not_found", error_language, session_id=session_id),
                    scope="keeper_mp_recovery_session",
                    session_id=session_id,
                    actor_id=actor_id,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": actor_id,
            "operator_id": request.operator_id,
        }
        try:
            self._authorize_operator(
                session,
                operator_id=request.operator_id,
                language=effective_language,
                error_detail=build_session_action_error_detail(
                    code="keeper_mp_recovery_operator_not_authorized",
                    message=self._message("operator_not_authorized", effective_language),
                    scope="keeper_mp_recovery_operator",
                    **error_context,
                ),
            )
            if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                raise ValueError(
                    self._message("keeper_mp_recovery_session_unavailable", effective_language)
                )
            if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
                raise ValueError(
                    self._message("keeper_mp_recovery_combat_active", effective_language)
                )
            if session.chase_context is not None and session.chase_context.status in {
                ChaseStatus.ACTIVE,
                ChaseStatus.AWAITING_KEEPER_RESOLUTION,
            }:
                raise ValueError(
                    self._message("keeper_mp_recovery_chase_active", effective_language)
                )
            if any(
                state.pending_damage_context is not None
                for state in session.character_states.values()
            ):
                raise ValueError(
                    self._message("keeper_mp_recovery_pending_damage", effective_language)
                )
            if not request.elapsed_interval_confirmed:
                raise ValueError(
                    self._message("keeper_mp_recovery_interval_unconfirmed", effective_language)
                )

            target = self._get_participant(session, actor_id, language=effective_language)
            current_time = datetime.now(timezone.utc)
            target_state = self._ensure_character_state(
                session,
                actor_id=actor_id,
                current_time=current_time,
                language=effective_language,
            )
            if target_state.death_confirmed:
                raise ValueError(
                    self._message("keeper_mp_recovery_target_deceased", effective_language)
                )
            if target_state.is_dying or target_state.rescue_window_open:
                raise ValueError(
                    self._message("keeper_mp_recovery_target_dying", effective_language)
                )
            if target_state.is_unconscious and not target_state.is_stable:
                raise ValueError(
                    self._message("keeper_mp_recovery_target_unstable", effective_language)
                )

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            self._ensure_session_canonical_state(session, current_time=current_time)
            world_time = session.canonical_state.world_time_state
            world_time_accounted_from_elapsed_minute: int | None = None
            world_time_accounted_through_elapsed_minute: int | None = None
            if world_time.clock_configured:
                if not request.use_world_clock:
                    raise ValueError(
                        self._message(
                            "keeper_mp_recovery_world_clock_required",
                            effective_language,
                        )
                    )
                world_time_accounted_from_elapsed_minute = (
                    target_state.magic_point_recovery_accounted_through_elapsed_minutes
                    if target_state.magic_point_recovery_accounted_through_elapsed_minutes
                    is not None
                    else 0
                )
                requested_minutes = request.elapsed_hours * MINUTES_PER_HOUR
                available_minutes = (
                    world_time.elapsed_minutes_total
                    - world_time_accounted_from_elapsed_minute
                )
                if requested_minutes > available_minutes:
                    raise ValueError(
                        self._message(
                            "keeper_mp_recovery_world_clock_insufficient",
                            effective_language,
                            requested_hours=request.elapsed_hours,
                            available_hours=max(0, available_minutes // MINUTES_PER_HOUR),
                        )
                    )
                world_time_accounted_through_elapsed_minute = (
                    world_time_accounted_from_elapsed_minute + requested_minutes
                )
            elif request.use_world_clock:
                raise ValueError(
                    self._message(
                        "keeper_mp_recovery_world_clock_unconfigured",
                        effective_language,
                    )
                )
            resolution = resolve_magic_point_recovery(
                power=target.character.attributes.power,
                current_magic_points=target_state.current_magic_points,
                elapsed_hours=request.elapsed_hours,
            )
            if resolution.mp_recovered == 0:
                raise ValueError(
                    self._message("keeper_mp_recovery_target_at_cap", effective_language)
                )

            target_state.current_magic_points = resolution.mp_after
            if world_time_accounted_through_elapsed_minute is not None:
                target_state.magic_point_recovery_accounted_through_elapsed_minutes = (
                    world_time_accounted_through_elapsed_minute
                )
            target_state.last_updated_at = current_time
            recovery_record = MagicPointRecoveryRecord(
                elapsed_hours=resolution.elapsed_hours,
                power=resolution.power,
                recovery_rate_per_hour=resolution.recovery_rate_per_hour,
                mp_before=resolution.mp_before,
                mp_recovered=resolution.mp_recovered,
                mp_after=resolution.mp_after,
                natural_max_magic_points=resolution.natural_max_magic_points,
                surplus_preserved=resolution.surplus_preserved,
                world_clock_bound=world_time.clock_configured,
                world_time_accounted_from_elapsed_minute=(
                    world_time_accounted_from_elapsed_minute
                ),
                world_time_accounted_through_elapsed_minute=(
                    world_time_accounted_through_elapsed_minute
                ),
                recorded_by_operator_id=request.operator_id,
                rules_reference=MAGIC_POINT_RECOVERY_RULE_REFERENCE,
                character_sheet_reference=MAGIC_POINT_RECOVERY_SHEET_REFERENCE,
                created_at=current_time,
            )
            target_state.magic_point_recovery_history = [
                *target_state.magic_point_recovery_history[-49:],
                recovery_record,
            ]
            event_text = self._message(
                "keeper_mp_recovery_recorded",
                effective_language,
                actor_name=target.display_name,
                elapsed_hours=resolution.elapsed_hours,
                mp_recovered=resolution.mp_recovered,
                mp_before=resolution.mp_before,
                mp_after=resolution.mp_after,
                recovery_rate=resolution.recovery_rate_per_hour,
            )
            authoritative_event = SessionEvent(
                event_type=EventType.MANUAL_ACTION,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[actor_id],
                text=event_text,
                structured_payload={
                    "control_type": "keeper_magic_point_recovery",
                    "target_actor_id": actor_id,
                    "elapsed_hours": resolution.elapsed_hours,
                    "recovery_rate_per_hour": resolution.recovery_rate_per_hour,
                    "mp_before": resolution.mp_before,
                    "mp_recovered": resolution.mp_recovered,
                    "mp_after": resolution.mp_after,
                    "natural_max_magic_points": resolution.natural_max_magic_points,
                    "world_clock_bound": world_time.clock_configured,
                    "world_time_accounted_from_elapsed_minute": (
                        world_time_accounted_from_elapsed_minute
                    ),
                    "world_time_accounted_through_elapsed_minute": (
                        world_time_accounted_through_elapsed_minute
                    ),
                    "rules_reference": MAGIC_POINT_RECOVERY_RULE_REFERENCE,
                },
                is_authoritative=True,
                language_preference=effective_language,
                created_at=current_time,
            )
            session.timeline.append(authoritative_event)
            session.audit_log.append(
                AuditLogEntry(
                    action=AuditActionType.KEEPER_LIVE_CONTROL,
                    actor_id=request.operator_id,
                    subject_id=actor_id,
                    session_version=expected_version + 1,
                    details={
                        "control_type": "keeper_magic_point_recovery",
                        "recovery_id": recovery_record.recovery_id,
                        "elapsed_hours": resolution.elapsed_hours,
                        "mp_recovered": resolution.mp_recovered,
                        "mp_after": resolution.mp_after,
                        "world_clock_bound": world_time.clock_configured,
                        "world_time_accounted_through_elapsed_minute": (
                            world_time_accounted_through_elapsed_minute
                        ),
                    },
                    created_at=current_time,
                )
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_magic_point_recovery",
                language=effective_language,
            )
            return KeeperMagicPointRecoveryResponse(
                message=event_text,
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                actor_id=actor_id,
                actor_name=target.display_name,
                recovery=recovery_record,
                authoritative_event=authoritative_event,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_mp_recovery_state_conflict",
                    message=message,
                    scope="keeper_mp_recovery_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_mp_recovery_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_mp_recovery_invalid",
                    message=message,
                    scope="keeper_mp_recovery_request",
                    **error_context,
                )
            ) from exc

    def initialize_keeper_world_time(
        self,
        session_id: str,
        request: KeeperWorldTimeInitializeRequest,
    ) -> KeeperWorldTimeResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="keeper_world_time_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="keeper_world_time_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        self._validate_keeper_world_time_mutation(
            session,
            language=effective_language,
        )
        if not request.time_position_confirmed:
            raise ValueError(
                self._message("keeper_world_time_position_unconfirmed", effective_language)
            )
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        current_time = datetime.now(timezone.utc)
        self._ensure_session_canonical_state(session, current_time=current_time)
        world_time = session.canonical_state.world_time_state
        if world_time.clock_configured:
            raise ValueError(
                self._message("keeper_world_time_already_configured", effective_language)
            )
        minute_of_day = validate_world_time_position(
            game_day=request.game_day,
            hour=request.hour,
            minute=request.minute,
        )
        world_time.clock_configured = True
        world_time.game_day = request.game_day
        world_time.minute_of_day = minute_of_day
        world_time.elapsed_minutes_total = 0
        world_time.last_advance_minutes = 0
        world_time.last_advance_reason = request.reason
        world_time.clock_last_changed_at = current_time
        for character_state in session.character_states.values():
            character_state.magic_point_recovery_accounted_through_elapsed_minutes = 0

        clock_label = format_world_time(
            game_day=world_time.game_day,
            minute_of_day=world_time.minute_of_day,
            zh_cn=effective_language == LanguagePreference.ZH_CN,
        )
        event_text = self._message(
            "keeper_world_time_initialized",
            effective_language,
            clock_label=clock_label,
            reason=request.reason,
        )
        authoritative_event = self._append_keeper_world_time_event(
            session=session,
            operator_id=request.operator_id,
            event_text=event_text,
            control_type="keeper_world_time_initialized",
            reason=request.reason,
            current_time=current_time,
            language=effective_language,
            structured_payload={
                "game_day": world_time.game_day,
                "minute_of_day": world_time.minute_of_day,
                "elapsed_minutes_total": world_time.elapsed_minutes_total,
            },
        )
        self._append_keeper_world_time_audit(
            session=session,
            operator_id=request.operator_id,
            expected_version=expected_version,
            control_type="keeper_world_time_initialized",
            current_time=current_time,
            details={
                "game_day": world_time.game_day,
                "minute_of_day": world_time.minute_of_day,
                "reason": request.reason,
            },
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="keeper_world_time_initialized",
            language=effective_language,
        )
        return KeeperWorldTimeResponse(
            message=event_text,
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            world_time_state=world_time.model_copy(deep=True),
            authoritative_event=authoritative_event,
        )

    def advance_keeper_world_time(
        self,
        session_id: str,
        request: KeeperWorldTimeAdvanceRequest,
    ) -> KeeperWorldTimeResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="keeper_world_time_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="keeper_world_time_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        self._validate_keeper_world_time_mutation(
            session,
            language=effective_language,
        )
        if not request.elapsed_interval_confirmed:
            raise ValueError(
                self._message("keeper_world_time_interval_unconfirmed", effective_language)
            )
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        current_time = datetime.now(timezone.utc)
        self._ensure_session_canonical_state(session, current_time=current_time)
        world_time = session.canonical_state.world_time_state
        if not world_time.clock_configured:
            raise ValueError(
                self._message("keeper_world_time_not_configured", effective_language)
            )
        resolution = resolve_world_time_advance(
            game_day=world_time.game_day,
            minute_of_day=world_time.minute_of_day,
            elapsed_minutes_total=world_time.elapsed_minutes_total,
            elapsed_minutes=request.elapsed_minutes,
        )
        before_label = format_world_time(
            game_day=resolution.game_day_before,
            minute_of_day=resolution.minute_of_day_before,
            zh_cn=effective_language == LanguagePreference.ZH_CN,
        )
        world_time.game_day = resolution.game_day_after
        world_time.minute_of_day = resolution.minute_of_day_after
        world_time.elapsed_minutes_total = resolution.elapsed_minutes_total_after
        world_time.last_advance_minutes = resolution.elapsed_minutes
        world_time.last_advance_reason = request.reason
        world_time.clock_last_changed_at = current_time
        after_label = format_world_time(
            game_day=resolution.game_day_after,
            minute_of_day=resolution.minute_of_day_after,
            zh_cn=effective_language == LanguagePreference.ZH_CN,
        )
        elapsed_label = format_elapsed_minutes(
            resolution.elapsed_minutes,
            zh_cn=effective_language == LanguagePreference.ZH_CN,
        )
        event_text = self._message(
            "keeper_world_time_advanced",
            effective_language,
            elapsed_label=elapsed_label,
            before_label=before_label,
            after_label=after_label,
            reason=request.reason,
        )
        authoritative_event = self._append_keeper_world_time_event(
            session=session,
            operator_id=request.operator_id,
            event_text=event_text,
            control_type="keeper_world_time_advanced",
            reason=request.reason,
            current_time=current_time,
            language=effective_language,
            structured_payload={
                "game_day_before": resolution.game_day_before,
                "minute_of_day_before": resolution.minute_of_day_before,
                "game_day_after": resolution.game_day_after,
                "minute_of_day_after": resolution.minute_of_day_after,
                "elapsed_minutes": resolution.elapsed_minutes,
                "elapsed_minutes_total": resolution.elapsed_minutes_total_after,
            },
        )
        self._append_keeper_world_time_audit(
            session=session,
            operator_id=request.operator_id,
            expected_version=expected_version,
            control_type="keeper_world_time_advanced",
            current_time=current_time,
            details={
                "elapsed_minutes": resolution.elapsed_minutes,
                "game_day_after": resolution.game_day_after,
                "minute_of_day_after": resolution.minute_of_day_after,
                "elapsed_minutes_total": resolution.elapsed_minutes_total_after,
                "reason": request.reason,
            },
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="keeper_world_time_advanced",
            language=effective_language,
        )
        return KeeperWorldTimeResponse(
            message=event_text,
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            world_time_state=world_time.model_copy(deep=True),
            authoritative_event=authoritative_event,
        )

    def _validate_keeper_world_time_mutation(
        self,
        session: SessionState,
        *,
        language: LanguagePreference,
    ) -> None:
        if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            raise ValueError(self._message("keeper_world_time_session_unavailable", language))
        if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
            raise ValueError(self._message("keeper_world_time_combat_active", language))
        if session.chase_context is not None and session.chase_context.status in {
            ChaseStatus.ACTIVE,
            ChaseStatus.AWAITING_KEEPER_RESOLUTION,
        }:
            raise ValueError(self._message("keeper_world_time_chase_active", language))
        if any(
            state.pending_damage_context is not None
            for state in session.character_states.values()
        ):
            raise ValueError(self._message("keeper_world_time_pending_damage", language))

    @staticmethod
    def _append_keeper_world_time_event(
        *,
        session: SessionState,
        operator_id: str,
        event_text: str,
        control_type: str,
        reason: str,
        current_time: datetime,
        language: LanguagePreference,
        structured_payload: dict[str, Any],
    ) -> SessionEvent:
        event = SessionEvent(
            event_type=EventType.MANUAL_ACTION,
            actor_id=operator_id,
            actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.PUBLIC,
            text=event_text,
            structured_payload={
                "control_type": control_type,
                "reason": reason,
                **structured_payload,
            },
            is_authoritative=True,
            language_preference=language,
            created_at=current_time,
        )
        session.timeline.append(event)
        return event

    @staticmethod
    def _append_keeper_world_time_audit(
        *,
        session: SessionState,
        operator_id: str,
        expected_version: int,
        control_type: str,
        current_time: datetime,
        details: dict[str, Any],
    ) -> None:
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=operator_id,
                subject_id=session.session_id,
                session_version=expected_version + 1,
                details={"control_type": control_type, **details},
                created_at=current_time,
            )
        )

    def transition_keeper_scene(
        self,
        session_id: str,
        request: KeeperSceneTransitionRequest,
    ) -> KeeperSceneTransitionResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="keeper_scene_transition_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="keeper_scene_transition_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        self._validate_keeper_scene_transition_mutation(
            session,
            language=effective_language,
        )
        if not request.transition_confirmed:
            raise ValueError(
                self._message("keeper_scene_transition_unconfirmed", effective_language)
            )
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        source_player_action_ids = tuple(request.source_player_action_ids)
        source_actions: list[AuthoritativeAction] = []
        if source_player_action_ids:
            turn_batch = inspect_player_turn(session)
            pending_action_by_id = {
                action.action_id: action for action in turn_batch.source_actions
            }
            unavailable_source_ids = [
                source_id
                for source_id in source_player_action_ids
                if source_id not in pending_action_by_id
            ]
            if unavailable_source_ids:
                raise ValueError(
                    self._message(
                        "keeper_scene_transition_source_not_pending",
                        effective_language,
                    )
                )
            pending_draft_source_ids = set(turn_batch.pending_draft_source_ids)
            if any(
                source_id in pending_draft_source_ids
                for source_id in source_player_action_ids
            ):
                raise ConflictError(
                    self._message(
                        "keeper_scene_transition_draft_pending",
                        effective_language,
                    )
                )
            selected_source_id_set = set(source_player_action_ids)
            for receipt in turn_batch.rule_check_receipts:
                receipt_payload = receipt.structured_action
                if (
                    str(receipt_payload.get("source_player_action_id") or "")
                    not in selected_source_id_set
                ):
                    continue
                base_receipt_action_id = str(
                    receipt_payload.get("rule_check_receipt_action_id")
                    or receipt.action_id
                )
                if self._rule_check_receipt_has_open_push_workflow(
                    session,
                    base_receipt_action_id=base_receipt_action_id,
                ):
                    raise ConflictError(
                        self._message(
                            "keeper_scene_transition_push_pending",
                            effective_language,
                        )
                    )
            source_actions = [
                pending_action_by_id[source_id]
                for source_id in source_player_action_ids
            ]
            if any(
                action.visibility_scope != VisibilityScope.PUBLIC
                for action in source_actions
            ):
                raise ValueError(
                    self._message(
                        "keeper_scene_transition_source_not_public",
                        effective_language,
                    )
                )
        target_scene = self._find_scenario_scene(
            session.scenario.scenes,
            scene_id=request.target_scene_id,
            scene_title=None,
        )
        if target_scene is None:
            raise LookupError(
                self._message(
                    "scene_not_found",
                    effective_language,
                    scene_id=request.target_scene_id,
                )
            )
        if target_scene.scene_id == session.current_scene.scene_id:
            raise ValueError(
                self._message("keeper_scene_transition_same_scene", effective_language)
            )

        current_time = datetime.now(timezone.utc)
        self._ensure_session_canonical_state(session, current_time=current_time)
        gate = session.canonical_state.scene_gate_runtime.get(target_scene.scene_id)
        gate_status_before = (
            gate.status
            if gate is not None
            else (
                CanonicalSceneGateStatus.AVAILABLE
                if target_scene.revealed
                or target_scene.scene_id in session.progress_state.revealed_scene_refs
                else CanonicalSceneGateStatus.LOCKED
            )
        )
        keeper_override_used = gate_status_before != CanonicalSceneGateStatus.AVAILABLE
        if keeper_override_used and not request.keeper_override_confirmed:
            raise ValueError(
                self._message(
                    "keeper_scene_transition_gate_locked",
                    effective_language,
                    title=target_scene.title,
                )
            )

        public_title = request.public_title
        public_summary = request.public_summary
        if target_scene.visibility_scope == VisibilityScope.PUBLIC:
            public_title = public_title or target_scene.title
            public_summary = public_summary or target_scene.summary
        elif not public_title or not public_summary:
            raise ValueError(
                self._message(
                    "keeper_scene_transition_private_framing_required",
                    effective_language,
                )
            )

        previous_scene = session.current_scene.model_copy(deep=True)
        source_action_id = f"keeper-scene-transition-{uuid4().hex}"
        applied_effect = self._apply_scene_transition_effect(
            session=session,
            effect=SceneTransitionEffect(
                scene_id=target_scene.scene_id,
                title=public_title,
                summary=public_summary,
                phase=target_scene.phase,
            ),
            source_action_id=source_action_id,
            current_time=current_time,
            language=effective_language,
        )
        previous_runtime = session.canonical_state.scene_runtime.get(previous_scene.scene_id)
        if previous_runtime is not None:
            previous_runtime.status = CanonicalSceneStatus.SUSPENDED
            previous_runtime.last_exited_at = current_time
            previous_runtime.current_location_ref = None
        target_runtime = session.canonical_state.scene_runtime.get(target_scene.scene_id)
        if target_runtime is not None:
            target_runtime.status = CanonicalSceneStatus.ACTIVE
            target_runtime.entry_count += 1
            target_runtime.last_entered_at = current_time
            target_runtime.current_location_ref = target_scene.scene_id
        session.canonical_state.world_time_state.scene_transition_count += 1
        if gate is not None:
            gate.status = CanonicalSceneGateStatus.COMPLETED
            gate.last_changed_at = current_time
            if keeper_override_used:
                gate.source_kind = CanonicalSceneGateSource.MANUAL_KEEPER_ACTION
                gate.source_refs = list(dict.fromkeys([*gate.source_refs, source_action_id]))

        event_text = self._message(
            "keeper_scene_transition_recorded",
            effective_language,
            previous_title=previous_scene.title,
            current_title=session.current_scene.title,
            reason=request.reason,
        )
        authoritative_event = SessionEvent(
            event_type=EventType.MANUAL_ACTION,
            actor_id=request.operator_id,
            actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.PUBLIC,
            visible_to=[],
            text=event_text,
            structured_payload={
                "type": KEEPER_SCENE_TRANSITION_ACTION_TYPE,
                "control_type": "keeper_scene_transition",
                "resolves_player_actions": bool(source_player_action_ids),
                "source_player_action_ids": list(source_player_action_ids),
                "source_actor_ids": [action.actor_id for action in source_actions],
                "previous_scene_title": previous_scene.title,
                "current_scene_title": session.current_scene.title,
                "reason": request.reason,
                "keeper_override_used": keeper_override_used,
            },
            is_authoritative=True,
            language_preference=effective_language,
            created_at=current_time,
        )
        session.timeline.append(authoritative_event)
        session.audit_log.append(
            AuditLogEntry(
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=target_scene.scene_id,
                session_version=expected_version + 1,
                details={
                    "control_type": "keeper_scene_transition",
                    "source_scene_id": previous_scene.scene_id,
                    "target_scene_id": target_scene.scene_id,
                    "gate_status_before": gate_status_before.value,
                    "keeper_override_used": keeper_override_used,
                    "reason": request.reason,
                    "source_action_id": source_action_id,
                    "source_player_action_ids": list(source_player_action_ids),
                    "source_actor_ids": [
                        action.actor_id for action in source_actions
                    ],
                },
                created_at=current_time,
            )
        )
        self.canonical_state_service.synchronize_session_state(
            session=session,
            current_time=current_time,
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="keeper_scene_transition",
            language=effective_language,
        )
        return KeeperSceneTransitionResponse(
            message=event_text,
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            previous_scene=previous_scene,
            current_scene=session.current_scene.model_copy(deep=True),
            gate_status_before=gate_status_before,
            keeper_override_used=keeper_override_used,
            applied_effect=applied_effect,
            authoritative_event=authoritative_event,
        )

    def record_keeper_narration(
        self,
        session_id: str,
        request: KeeperNarrationRequest,
    ) -> PlayerActionResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="keeper_narration_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="keeper_narration_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            raise ValueError(self._message("keeper_narration_session_unavailable", effective_language))
        if not request.narration_confirmed:
            raise ValueError(self._message("keeper_narration_unconfirmed", effective_language))

        self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        source_player_action_ids = tuple(request.source_player_action_ids)
        structured_action: dict[str, Any] = {"type": KEEPER_NARRATION_ACTION_TYPE}
        if source_player_action_ids:
            turn_batch = inspect_player_turn(session)
            pending_action_by_id = {
                action.action_id: action for action in turn_batch.source_actions
            }
            unavailable_source_ids = [
                source_id
                for source_id in source_player_action_ids
                if source_id not in pending_action_by_id
            ]
            if unavailable_source_ids:
                raise ValueError("所选调查员声明不存在、已被裁定，或不属于当前待处理回合。")
            draft_source_ids = set(turn_batch.pending_draft_source_ids)
            if any(source_id in draft_source_ids for source_id in source_player_action_ids):
                raise ConflictError("所选声明已有待审 AI 草稿；请先批准、编辑或退回该草稿。")
            if request.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE:
                source_action = pending_action_by_id[source_player_action_ids[0]]
                if request.recipient_actor_id != source_action.actor_id:
                    raise ValueError("私密裁定的接收者必须是所选声明的调查员本人。")
            structured_action.update(
                {
                    "resolves_player_actions": True,
                    "source_player_action_ids": list(source_player_action_ids),
                }
            )

        if request.visibility_scope == VisibilityScope.PUBLIC:
            visible_to: list[str] = []
        elif request.visibility_scope == VisibilityScope.KP_ONLY:
            visible_to = [session.keeper_id]
        else:
            recipient_actor_id = request.recipient_actor_id or ""
            investigator_ids = {
                participant.actor_id
                for participant in session.participants
                if participant.actor_id != session.keeper_id
            }
            if recipient_actor_id not in investigator_ids:
                raise ValueError(
                    self._message(
                        "keeper_narration_recipient_invalid",
                        effective_language,
                        actor_id=recipient_actor_id,
                    )
                )
            visible_to = [recipient_actor_id]

        response = self.submit_manual_action(
            session_id,
            ManualActionRequest(
                operator_id=request.operator_id,
                expected_state_version=request.expected_state_version,
                actor_id=session.keeper_id,
                actor_type=ActorType.KEEPER,
                action_text=request.narration_text,
                structured_action=structured_action,
                visibility_scope=request.visibility_scope,
                visible_to=visible_to,
                language_preference=effective_language,
            ),
        )
        if source_player_action_ids:
            response.message = (
                f"Keeper 已记录正式结果并裁定 {len(source_player_action_ids)} 条调查员声明。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    "Keeper recorded the authoritative outcome and resolved "
                    f"{len(source_player_action_ids)} investigator declaration(s)."
                )
            )
        else:
            response.message = self._message("keeper_narration_recorded", effective_language)
        return response

    def resolve_keeper_group_skill_check(
        self,
        session_id: str,
        request: KeeperGroupSkillCheckResolutionRequest,
    ) -> KeeperGroupSkillCheckResolutionResponse:
        session, effective_language, _error_context = (
            self._load_keeper_live_control_context(session_id, request)
        )
        if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            raise ValueError(
                self._message(
                    "keeper_group_skill_check_session_unavailable",
                    effective_language,
                )
            )
        if not request.resolution_confirmed:
            raise ValueError(
                self._message(
                    "keeper_group_skill_check_unconfirmed",
                    effective_language,
                )
            )
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        turn_batch = inspect_player_turn(session)
        receipt_by_id = {
            receipt.action_id: receipt for receipt in turn_batch.rule_check_receipts
        }
        source_action_by_id = {
            action.action_id: action for action in turn_batch.source_actions
        }
        pending_draft_source_ids = set(turn_batch.pending_draft_source_ids)

        selected_receipts: list[AuthoritativeAction] = []
        participant_results: list[GroupSkillCheckParticipantResult] = []
        for receipt_action_id in request.rule_check_receipt_action_ids:
            receipt = receipt_by_id.get(receipt_action_id)
            if receipt is None:
                raise ValueError(
                    self._message(
                        "keeper_group_skill_check_receipt_not_current",
                        effective_language,
                    )
                )
            receipt_payload = receipt.structured_action
            if str(receipt_payload.get("check_kind") or "") != DiceCheckKind.SKILL.value:
                raise ValueError(
                    self._message(
                        "keeper_group_skill_check_skill_required",
                        effective_language,
                    )
                )
            source_player_action_id = str(
                receipt_payload.get("source_player_action_id") or ""
            )
            source_action = source_action_by_id.get(source_player_action_id)
            if source_action is None or source_action.actor_id != receipt.actor_id:
                raise ValueError(
                    self._message(
                        "keeper_group_skill_check_source_not_pending",
                        effective_language,
                    )
                )
            if source_action.visibility_scope != VisibilityScope.PUBLIC:
                raise ValueError(
                    self._message(
                        "keeper_group_skill_check_source_not_public",
                        effective_language,
                    )
                )
            if source_player_action_id in pending_draft_source_ids:
                raise ConflictError(
                    self._message(
                        "keeper_group_skill_check_draft_pending",
                        effective_language,
                    )
                )
            base_receipt_action_id = str(
                receipt_payload.get("rule_check_receipt_action_id")
                or receipt.action_id
            )
            if self._rule_check_receipt_has_open_push_workflow(
                session,
                base_receipt_action_id=base_receipt_action_id,
            ):
                raise ConflictError(
                    self._message(
                        "keeper_group_skill_check_push_pending",
                        effective_language,
                    )
                )

            roll = receipt_payload.get("roll") or {}
            check_label = str(receipt_payload.get("check_label") or "").strip()
            target_value = int(receipt_payload.get("target_value") or 0)
            effective_roll_total = int(
                receipt_payload.get("effective_roll_total")
                or roll.get("total")
                or 0
            )
            effective_outcome = str(
                receipt_payload.get("effective_outcome")
                or roll.get("outcome")
                or ""
            )
            if (
                not check_label
                or target_value < 0
                or not 1 <= effective_roll_total <= 100
                or not effective_outcome
            ):
                raise ValueError(
                    self._message(
                        "keeper_group_skill_check_receipt_invalid",
                        effective_language,
                    )
                )
            participant = self._get_participant(
                session,
                source_action.actor_id,
                language=effective_language,
            )
            selected_receipts.append(receipt)
            participant_results.append(
                GroupSkillCheckParticipantResult(
                    actor_id=source_action.actor_id,
                    actor_name=participant.display_name,
                    source_player_action_id=source_action.action_id,
                    rule_check_receipt_action_id=receipt.action_id,
                    skill_name=check_label,
                    skill_value=target_value,
                    effective_roll_total=effective_roll_total,
                    effective_outcome=effective_outcome,
                    success=bool(receipt_payload.get("success")),
                )
            )

        source_player_action_ids = [
            result.source_player_action_id for result in participant_results
        ]
        source_actor_ids = [result.actor_id for result in participant_results]
        if len(source_player_action_ids) != len(set(source_player_action_ids)):
            raise ValueError(
                self._message(
                    "keeper_group_skill_check_duplicate_source",
                    effective_language,
                )
            )
        if len(source_actor_ids) != len(set(source_actor_ids)):
            raise ValueError(
                self._message(
                    "keeper_group_skill_check_duplicate_actor",
                    effective_language,
                )
            )
        normalized_skill_names = {
            result.skill_name.casefold() for result in participant_results
        }
        if len(normalized_skill_names) != 1:
            raise ValueError(
                self._message(
                    "keeper_group_skill_check_same_skill_required",
                    effective_language,
                )
            )

        aggregate_success = evaluate_group_skill_check(
            mode=request.resolution_mode,
            participant_successes=[result.success for result in participant_results],
        )
        success_count = sum(result.success for result in participant_results)
        failure_count = len(participant_results) - success_count
        result_label = (
            "成功" if aggregate_success else "失败，需由 Keeper 保留推进或明确代价"
        )
        if effective_language == LanguagePreference.ZH_CN:
            event_text = (
                f"多人检定“{request.objective_label}”由 Keeper 裁定为{result_label}："
                f"{request.result_narration}"
            )
        else:
            event_text = (
                f'The Keeper resolved group check "{request.objective_label}" as '
                f"{'successful' if aggregate_success else 'failed with follow-up review required'}: "
                f"{request.result_narration}"
            )
        current_time = datetime.now(timezone.utc)
        participant_payloads = [
            result.model_dump(mode="json") for result in participant_results
        ]
        structured_action = {
            "type": KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
            "control_type": "resolve_group_skill_check",
            "resolves_player_actions": True,
            "source_player_action_ids": source_player_action_ids,
            "source_actor_ids": source_actor_ids,
            "rule_check_receipt_action_ids": [
                receipt.action_id for receipt in selected_receipts
            ],
            "resolution_mode": request.resolution_mode.value,
            "objective_label": request.objective_label,
            "participant_results": participant_payloads,
            "success_count": success_count,
            "failure_count": failure_count,
            "aggregate_success": aggregate_success,
            "result_narration": request.result_narration,
            "keeper_decided": True,
            "deterministic_receipts_reused": True,
            "automatic_dice_roll_performed": False,
            "automatic_consequence_applied": False,
            "fail_forward_review_required": not aggregate_success,
            "world_time_advanced": False,
            "clue_state_mutated": False,
            "character_state_mutated": False,
            "rule_references": [
                COC7_GROUP_SKILL_CHECK_RULE_REFERENCE,
                COC7_GROUP_SKILL_CHECK_SHEET_REFERENCE,
                GROUP_SKILL_CHECK_HOUSE_RULE_REFERENCE,
            ],
        }
        authoritative_action = self._build_authoritative_action(
            source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
            actor_id=request.operator_id,
            actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.PUBLIC,
            visible_to=[],
            text=event_text,
            structured_action=structured_action,
            effects=ActionEffects(),
            effect_contract_origin=EffectContractOrigin.EXPLICIT,
            rules_grounding=None,
            review_summary=(
                "Keeper explicitly selected current deterministic skill receipts and "
                "confirmed the group aggregation mode. No automatic reroll or state "
                "consequence was applied."
            ),
            language_preference=effective_language,
            created_at=current_time,
        )
        authoritative_event = self._apply_authoritative_action(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.MANUAL_ACTION,
            language=effective_language,
            current_time=current_time,
        )
        authoritative_event.visibility_scope = VisibilityScope.PUBLIC
        authoritative_event.visible_to = []
        authoritative_event.text = event_text
        authoritative_event.structured_payload = dict(structured_action)
        self._append_audit_log(
            session,
            action=AuditActionType.KEEPER_LIVE_CONTROL,
            actor_id=request.operator_id,
            subject_id=request.objective_label,
            current_time=current_time,
            details={
                "control_type": "resolve_group_skill_check",
                "resolution_mode": request.resolution_mode.value,
                "source_player_action_ids": source_player_action_ids,
                "source_actor_ids": source_actor_ids,
                "rule_check_receipt_action_ids": [
                    receipt.action_id for receipt in selected_receipts
                ],
                "success_count": success_count,
                "failure_count": failure_count,
                "aggregate_success": aggregate_success,
            },
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="keeper_group_skill_check_resolved",
            language=effective_language,
        )
        return KeeperGroupSkillCheckResolutionResponse(
            message=self._message(
                "keeper_group_skill_check_resolved",
                effective_language,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            resolution_mode=request.resolution_mode,
            objective_label=request.objective_label,
            participant_results=participant_results,
            success_count=success_count,
            failure_count=failure_count,
            aggregate_success=aggregate_success,
            authoritative_event=authoritative_event,
            authoritative_action=authoritative_action,
        )

    def _validate_keeper_scene_transition_mutation(
        self,
        session: SessionState,
        *,
        language: LanguagePreference,
    ) -> None:
        if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            raise ValueError(
                self._message("keeper_scene_transition_session_unavailable", language)
            )
        if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
            raise ValueError(
                self._message("keeper_scene_transition_combat_active", language)
            )
        if session.chase_context is not None and session.chase_context.status in {
            ChaseStatus.ACTIVE,
            ChaseStatus.AWAITING_KEEPER_RESOLUTION,
        }:
            raise ValueError(
                self._message("keeper_scene_transition_chase_active", language)
            )
        if any(
            state.pending_damage_context is not None
            for state in session.character_states.values()
        ):
            raise ValueError(
                self._message("keeper_scene_transition_pending_damage", language)
            )

    def open_investigator_development_phase(
        self,
        session_id: str,
        request: OpenDevelopmentPhaseRequest,
    ) -> DevelopmentPhaseResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="development_phase_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="development_phase_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        try:
            if session.status not in {SessionStatus.PAUSED, SessionStatus.COMPLETED}:
                raise ValueError("development_phase_requires_interval")
            if not request.interval_confirmed:
                raise ValueError("development_phase_interval_unconfirmed")
            if (
                session.active_development_phase is not None
                and session.active_development_phase.status == DevelopmentPhaseStatus.OPEN
            ):
                raise ConflictError("development_phase_already_open")
            if session.combat_context is not None and session.combat_context.status == CombatStatus.ACTIVE:
                raise ValueError("development_phase_combat_active")
            if session.chase_context is not None and session.chase_context.status in {
                ChaseStatus.ACTIVE,
                ChaseStatus.AWAITING_KEEPER_RESOLUTION,
            }:
                raise ValueError("development_phase_chase_active")
            if any(
                state.pending_damage_context is not None
                for state in session.character_states.values()
            ):
                raise ValueError("development_phase_pending_damage")
            if any(
                draft.review_status == ReviewStatus.PENDING
                for draft in session.draft_actions
            ):
                raise ValueError("development_phase_pending_review")
            if pending_san_check_prompts(session.authoritative_actions):
                raise ValueError("development_phase_pending_san_check")
            if pending_combined_skill_check_prompts(session.authoritative_actions):
                raise ValueError("development_phase_pending_combined_skill_check")
            if pending_opposed_check_prompts(session.authoritative_actions):
                raise ValueError("development_phase_pending_opposed_check")
            if has_open_push_check_workflow(session.authoritative_actions):
                raise ValueError("development_phase_pending_push_check")

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            eligible_actor_ids = [
                participant.actor_id
                for participant in session.participants
                if participant.kind == ParticipantKind.HUMAN
            ]
            phase = InvestigatorDevelopmentPhase(
                sequence_number=len(session.development_phase_history) + 1,
                interval_label=request.interval_label,
                eligible_actor_ids=eligible_actor_ids,
                luck_recovery_enabled=request.luck_recovery_enabled,
                opened_by_operator_id=request.operator_id,
                opened_at=current_time,
                rules_reference=COC7_DEVELOPMENT_RULE_REFERENCE,
                character_sheet_reference=COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
            )
            session.active_development_phase = phase
            luck_recovery_status = (
                "已启用" if phase.luck_recovery_enabled else "未启用"
            ) if effective_language == LanguagePreference.ZH_CN else (
                "enabled" if phase.luck_recovery_enabled else "disabled"
            )
            event_text = self._message(
                "development_phase_opened",
                effective_language,
                interval_label=phase.interval_label,
                actor_count=len(eligible_actor_ids),
                luck_recovery_status=luck_recovery_status,
            )
            self._append_keeper_live_control_record(
                session=session,
                operator_id=request.operator_id,
                current_time=current_time,
                language=effective_language,
                target_id=phase.phase_id,
                control_type="investigator_development_phase_opened",
                event_text=event_text,
                details={
                    "phase_id": phase.phase_id,
                    "sequence_number": phase.sequence_number,
                    "interval_label": phase.interval_label,
                    "eligible_actor_ids": eligible_actor_ids,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_development_phase_opened",
                language=effective_language,
            )
            return DevelopmentPhaseResponse(
                message=event_text,
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                phase=phase,
            )
        except ConflictError as exc:
            raise ConflictError(
                build_session_action_error_detail(
                    code="development_phase_state_conflict",
                    message=self._message(
                        str(exc) if str(exc) == "development_phase_already_open" else "state_conflict",
                        effective_language,
                    ),
                    scope="development_phase_state",
                    session_id=session.session_id,
                )
            ) from exc
        except ValueError as exc:
            marker = str(exc)
            raise ValueError(
                build_session_action_error_detail(
                    code=marker if marker.startswith("development_phase_") else "development_phase_invalid",
                    message=self._message(
                        marker if marker.startswith("development_phase_") else "development_phase_invalid",
                        effective_language,
                    ),
                    scope="development_phase_request",
                    session_id=session.session_id,
                )
            ) from exc

    def close_investigator_development_phase(
        self,
        session_id: str,
        request: CloseDevelopmentPhaseRequest,
    ) -> DevelopmentPhaseResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="development_phase_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="development_phase_operator",
                session_id=session.session_id,
                operator_id=request.operator_id,
            ),
        )
        phase = session.active_development_phase
        if phase is None or phase.status != DevelopmentPhaseStatus.OPEN:
            raise ValueError(
                build_session_action_error_detail(
                    code="development_phase_not_open",
                    message=self._message("development_phase_not_open", effective_language),
                    scope="development_phase_state",
                    session_id=session.session_id,
                )
            )
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        unresolved_marks = [
            mark
            for actor_id in phase.eligible_actor_ids
            if (character_state := session.character_states.get(actor_id)) is not None
            for mark in character_state.skill_development_marks
        ]
        unresolved_luck_actor_ids = (
            [
                actor_id
                for actor_id in phase.eligible_actor_ids
                if actor_id not in phase.luck_recovery_completed_actor_ids
            ]
            if phase.luck_recovery_enabled
            else []
        )
        if (unresolved_marks or unresolved_luck_actor_ids) and not request.skip_remaining_confirmed:
            raise ValueError(
                build_session_action_error_detail(
                    code="development_phase_unresolved",
                    message=self._message(
                        "development_phase_unresolved",
                        effective_language,
                        mark_count=len(unresolved_marks),
                        luck_count=len(unresolved_luck_actor_ids),
                    ),
                    scope="development_phase_state",
                    session_id=session.session_id,
                )
            )
        current_time = datetime.now(timezone.utc)
        if request.skip_remaining_confirmed:
            for actor_id in phase.eligible_actor_ids:
                character_state = session.character_states.get(actor_id)
                if character_state is not None:
                    character_state.skill_development_marks = []
                    character_state.last_updated_at = current_time
        phase.status = DevelopmentPhaseStatus.CLOSED
        phase.closed_by_operator_id = request.operator_id
        phase.closed_at = current_time
        phase.skipped_remaining = request.skip_remaining_confirmed
        phase.unresolved_mark_count_at_close = len(unresolved_marks)
        phase.unresolved_luck_actor_ids_at_close = unresolved_luck_actor_ids
        closed_phase = phase.model_copy(deep=True)
        session.development_phase_history = [
            *session.development_phase_history[-49:],
            closed_phase,
        ]
        session.active_development_phase = None
        event_text = self._message(
            "development_phase_closed",
            effective_language,
            skipped=str(request.skip_remaining_confirmed).lower(),
        )
        self._append_keeper_live_control_record(
            session=session,
            operator_id=request.operator_id,
            current_time=current_time,
            language=effective_language,
            target_id=closed_phase.phase_id,
            control_type="investigator_development_phase_closed",
            event_text=event_text,
            details={
                "phase_id": closed_phase.phase_id,
                "skipped_remaining": request.skip_remaining_confirmed,
                "unresolved_mark_count": len(unresolved_marks),
                "unresolved_luck_actor_ids": unresolved_luck_actor_ids,
            },
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="investigator_development_phase_closed",
            language=effective_language,
        )
        return DevelopmentPhaseResponse(
            message=event_text,
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            phase=closed_phase,
        )

    def perform_investigator_skill_development(
        self,
        session_id: str,
        request: InvestigatorSkillDevelopmentRequest,
    ) -> InvestigatorSkillDevelopmentResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        participant = self._get_participant(
            session,
            request.actor_id,
            language=effective_language,
        )
        if participant.kind != ParticipantKind.HUMAN:
            raise PermissionError(
                self._message("development_human_investigator_required", effective_language)
            )
        phase = session.active_development_phase
        if (
            phase is None
            or phase.status != DevelopmentPhaseStatus.OPEN
            or request.actor_id not in phase.eligible_actor_ids
        ):
            raise ValueError(self._message("development_phase_not_open", effective_language))
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        current_time = datetime.now(timezone.utc)
        character_state = self._ensure_character_state(
            session,
            actor_id=request.actor_id,
            current_time=current_time,
            language=effective_language,
        )
        normalized_skill_name = request.skill_name.strip()
        matching_marks = [
            mark
            for mark in character_state.skill_development_marks
            if mark.skill_name.casefold() == normalized_skill_name.casefold()
        ]
        if len(matching_marks) != 1:
            raise ValueError(self._message("development_mark_not_found", effective_language))
        mark = matching_marks[0]
        skill_scores = self._current_skill_scores(participant, character_state)
        if mark.skill_name not in skill_scores:
            raise ValueError(self._message("development_skill_not_found", effective_language))
        skill_before = int(skill_scores[mark.skill_name])
        improvement_roll = self._execute_dice_check(
            session_id=session.session_id,
            actor_id=request.actor_id,
            check_kind=DiceCheckKind.SKILL,
            label=f"{mark.skill_name}成长",
            target_value=max(1, skill_before),
            language=effective_language,
        ).roll
        improvement_succeeded = (
            improvement_roll.total > skill_before or improvement_roll.total >= 96
        )
        increase_roll = self._roll_development_die(10) if improvement_succeeded else None
        resolution = resolve_skill_development(
            current_skill=skill_before,
            improvement_roll=improvement_roll.total,
            increase_roll=increase_roll,
        )
        mastery_sanity_die_results: tuple[int, ...] = ()
        if skill_mastery_sanity_award_required(
            skill_before=resolution.skill_before,
            skill_after=resolution.skill_after,
        ):
            mastery_sanity_die_results = (
                self._roll_development_die(6),
                self._roll_development_die(6),
            )
        all_skills = self._current_skill_scores(participant, character_state)
        sanity_resolution = resolve_skill_mastery_sanity(
            skill_before=resolution.skill_before,
            skill_after=resolution.skill_after,
            current_sanity=character_state.current_sanity,
            cthulhu_mythos=cthulhu_mythos_skill_value(all_skills),
            sanity_die_results=mastery_sanity_die_results,
        )
        character_state.skill_baseline[mark.skill_name] = resolution.skill_after
        character_state.current_sanity = sanity_resolution.sanity_after
        character_state.skill_development_marks = [
            candidate
            for candidate in character_state.skill_development_marks
            if candidate.mark_id != mark.mark_id
        ]
        record = SkillDevelopmentRecord(
            phase_id=phase.phase_id,
            mark_id=mark.mark_id,
            skill_name=mark.skill_name,
            skill_before=resolution.skill_before,
            improvement_roll=improvement_roll,
            improvement_succeeded=resolution.improvement_succeeded,
            increase_roll=increase_roll,
            skill_after=resolution.skill_after,
            mastery_sanity_die_results=list(mastery_sanity_die_results),
            sanity_before=sanity_resolution.sanity_before,
            sanity_recovered=sanity_resolution.sanity_recovered,
            sanity_after=sanity_resolution.sanity_after,
            recorded_by_actor_id=request.actor_id,
            rules_reference=COC7_DEVELOPMENT_RULE_REFERENCE,
            character_sheet_reference=COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
            created_at=current_time,
        )
        character_state.skill_development_history = [
            *character_state.skill_development_history[-99:],
            record,
        ]
        character_state.last_updated_at = current_time
        receipt_text = self._message(
            "skill_development_recorded",
            effective_language,
            actor_name=participant.display_name,
            skill_name=mark.skill_name,
            roll=improvement_roll.total,
            skill_before=resolution.skill_before,
            skill_after=resolution.skill_after,
            sanity_recovered=sanity_resolution.sanity_recovered,
        )
        authoritative_action = self._build_authoritative_action(
            source_type=AuthoritativeActionSource.HUMAN_PLAYER,
            actor_id=request.actor_id,
            actor_type=ActorType.INVESTIGATOR,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
            visible_to=[request.actor_id],
            text=receipt_text,
            structured_action={
                "type": DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE,
                "receipt_version": 1,
                "phase_id": phase.phase_id,
                "mark_id": mark.mark_id,
                "skill_name": mark.skill_name,
                "skill_before": resolution.skill_before,
                "improvement_roll": improvement_roll.model_dump(mode="json"),
                "improvement_succeeded": resolution.improvement_succeeded,
                "increase_roll": increase_roll,
                "skill_after": resolution.skill_after,
                "mastery_sanity_die_results": list(mastery_sanity_die_results),
                "sanity_recovered": sanity_resolution.sanity_recovered,
                "deterministic_state_change_applied": True,
                "keeper_opened_phase": True,
            },
            effects=ActionEffects(),
            effect_contract_origin=EffectContractOrigin.EXPLICIT,
            rules_grounding=None,
            language_preference=effective_language,
            created_at=current_time,
        )
        authoritative_event = self._append_authoritative_fact(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.PLAYER_ACTION,
            current_time=current_time,
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="investigator_skill_development",
            language=effective_language,
        )
        return InvestigatorSkillDevelopmentResponse(
            message=receipt_text,
            session_id=session.session_id,
            viewer_id=request.actor_id,
            state_version=session.state_version,
            language_preference=effective_language,
            record=record,
            authoritative_event=authoritative_event,
            authoritative_action=authoritative_action,
        )

    def perform_investigator_luck_recovery(
        self,
        session_id: str,
        request: InvestigatorLuckRecoveryRequest,
    ) -> InvestigatorLuckRecoveryResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        participant = self._get_participant(
            session,
            request.actor_id,
            language=effective_language,
        )
        if participant.kind != ParticipantKind.HUMAN:
            raise PermissionError(
                self._message("development_human_investigator_required", effective_language)
            )
        phase = session.active_development_phase
        if (
            phase is None
            or phase.status != DevelopmentPhaseStatus.OPEN
            or request.actor_id not in phase.eligible_actor_ids
        ):
            raise ValueError(self._message("development_phase_not_open", effective_language))
        if not phase.luck_recovery_enabled:
            raise ValueError(
                self._message("luck_recovery_not_enabled", effective_language)
            )
        if request.actor_id in phase.luck_recovery_completed_actor_ids:
            raise ConflictError(
                self._message("luck_recovery_already_completed", effective_language)
            )
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        current_time = datetime.now(timezone.utc)
        character_state = self._ensure_character_state(
            session,
            actor_id=request.actor_id,
            current_time=current_time,
            language=effective_language,
        )
        luck_before = int(character_state.current_luck)
        recovery_roll = self._execute_dice_check(
            session_id=session.session_id,
            actor_id=request.actor_id,
            check_kind=DiceCheckKind.SKILL,
            label="幸运恢复",
            target_value=max(1, luck_before),
            language=effective_language,
        ).roll
        recovery_succeeded = recovery_roll.total > luck_before
        increase_roll = self._roll_development_die(10) if recovery_succeeded else None
        resolution = resolve_luck_recovery(
            current_luck=luck_before,
            recovery_roll=recovery_roll.total,
            increase_roll=increase_roll,
        )
        character_state.current_luck = resolution.luck_after
        phase.luck_recovery_completed_actor_ids.append(request.actor_id)
        record = LuckRecoveryRecord(
            phase_id=phase.phase_id,
            luck_before=resolution.luck_before,
            recovery_roll=recovery_roll,
            recovery_succeeded=resolution.recovery_succeeded,
            increase_roll=increase_roll,
            luck_recovered=resolution.luck_recovered,
            luck_after=resolution.luck_after,
            recorded_by_actor_id=request.actor_id,
            rules_reference=COC7_LUCK_RECOVERY_RULE_REFERENCE,
            character_sheet_reference=COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
            created_at=current_time,
        )
        character_state.luck_recovery_history = [
            *character_state.luck_recovery_history[-49:],
            record,
        ]
        character_state.last_updated_at = current_time
        receipt_text = self._message(
            "luck_recovery_recorded",
            effective_language,
            actor_name=participant.display_name,
            roll=recovery_roll.total,
            luck_before=resolution.luck_before,
            luck_after=resolution.luck_after,
        )
        authoritative_action = self._build_authoritative_action(
            source_type=AuthoritativeActionSource.HUMAN_PLAYER,
            actor_id=request.actor_id,
            actor_type=ActorType.INVESTIGATOR,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
            visible_to=[request.actor_id],
            text=receipt_text,
            structured_action={
                "type": DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE,
                "receipt_version": 1,
                "phase_id": phase.phase_id,
                "luck_before": resolution.luck_before,
                "recovery_roll": recovery_roll.model_dump(mode="json"),
                "recovery_succeeded": resolution.recovery_succeeded,
                "increase_roll": increase_roll,
                "luck_recovered": resolution.luck_recovered,
                "luck_after": resolution.luck_after,
                "deterministic_state_change_applied": True,
                "keeper_opened_phase": True,
            },
            effects=ActionEffects(),
            effect_contract_origin=EffectContractOrigin.EXPLICIT,
            rules_grounding=None,
            language_preference=effective_language,
            created_at=current_time,
        )
        authoritative_event = self._append_authoritative_fact(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.PLAYER_ACTION,
            current_time=current_time,
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="investigator_luck_recovery",
            language=effective_language,
        )
        return InvestigatorLuckRecoveryResponse(
            message=receipt_text,
            session_id=session.session_id,
            viewer_id=request.actor_id,
            state_version=session.state_version,
            language_preference=effective_language,
            record=record,
            authoritative_event=authoritative_event,
            authoritative_action=authoritative_action,
        )

    def request_investigator_san_check(
        self,
        session_id: str,
        request: KeeperSanCheckPromptRequest,
    ) -> KeeperSanCheckPromptResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "target_actor_id": request.target_actor_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="san_check_prompt_operator_not_authorized",
                message=self._message(
                    "san_check_prompt_operator_not_authorized",
                    effective_language,
                ),
                scope="san_check_prompt_permission",
                **error_context,
            ),
        )
        try:
            if session.status != SessionStatus.ACTIVE:
                raise ValueError("san_check_prompt_session_not_active")
            target = self._get_participant(
                session,
                request.target_actor_id,
                language=effective_language,
            )
            if pending_san_check_prompts(
                session.authoritative_actions,
                target_actor_id=request.target_actor_id,
            ):
                raise ConflictError("san_check_prompt_already_pending")

            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            source_label = request.source_label.strip()
            if not source_label:
                raise ValueError(
                    self._message("san_check_prompt_invalid", effective_language)
                )
            success_loss = self._normalize_san_loss_expression(
                request.success_loss,
                language=effective_language,
            )
            failure_loss = self._normalize_san_loss_expression(
                request.failure_loss,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            prompt_text = (
                f"Keeper 请求 {target.display_name} 针对“{source_label}”进行理智检定："
                f"成功损失 {success_loss}，失败损失 {failure_loss}。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"Keeper requested a SAN check for {target.display_name} against "
                    f"\"{source_label}\": {success_loss} on success, "
                    f"{failure_loss} on failure."
                )
            )
            prompt_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[request.target_actor_id],
                text=prompt_text,
                structured_action={
                    "type": KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
                    "prompt_version": 1,
                    "target_actor_id": request.target_actor_id,
                    "source_label": source_label,
                    "success_loss": success_loss,
                    "failure_loss": failure_loss,
                    "keeper_authorized": True,
                    "requested_at_state_version": session.state_version + 1,
                    "player_parameters_locked": True,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            prompt_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=prompt_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=prompt_action.action_id,
                current_time=current_time,
                details={
                    "control_type": "san_check_prompt_created",
                    "target_actor_id": request.target_actor_id,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_san_check_prompt_created",
                language=effective_language,
            )
            return KeeperSanCheckPromptResponse(
                message=self._message("san_check_prompt_recorded", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                target_actor_id=request.target_actor_id,
                san_check_prompt_action_id=prompt_action.action_id,
                authoritative_event=prompt_event,
                authoritative_action=prompt_action,
            )
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "san_check_prompt_already_pending"
                if marker == "san_check_prompt_already_pending"
                else "san_check_prompt_state_conflict"
            )
            message = self._message(code, effective_language)
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="san_check_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "san_check_prompt_session_not_active"
                if marker == "san_check_prompt_session_not_active"
                else "san_check_prompt_invalid"
            )
            message = self._message(code, effective_language)
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="san_check_prompt_request",
                    **error_context,
                )
            ) from exc

    def cancel_investigator_san_check(
        self,
        session_id: str,
        prompt_action_id: str,
        request: KeeperSanCheckPromptCancelRequest,
    ) -> KeeperSanCheckPromptCancelResponse:
        error_language = self._resolve_language(request.language_preference)
        session = self._load_session(session_id, language=error_language)
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "san_check_prompt_action_id": prompt_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="san_check_prompt_operator_not_authorized",
                message=self._message(
                    "san_check_prompt_operator_not_authorized",
                    effective_language,
                ),
                scope="san_check_prompt_permission",
                **error_context,
            ),
        )
        try:
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            prompt_action = require_pending_san_check_prompt(
                session.authoritative_actions,
                prompt_action_id=prompt_action_id,
            )
            payload = prompt_action.structured_action
            target_actor_id = str(payload["target_actor_id"])
            target = self._get_participant(
                session,
                target_actor_id,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            cancellation_text = (
                f"Keeper 已取消 {target.display_name} 针对“{payload['source_label']}”的理智检定请求。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"Keeper cancelled {target.display_name}'s SAN check request "
                    f"for \"{payload['source_label']}\"."
                )
            )
            cancellation_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=prompt_action.visibility_scope,
                visible_to=list(prompt_action.visible_to),
                text=cancellation_text,
                structured_action={
                    "type": KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE,
                    "san_check_prompt_action_id": prompt_action_id,
                    "target_actor_id": target_actor_id,
                    "cancelled_by_keeper": True,
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            cancellation_event = self._append_authoritative_fact(
                session=session,
                authoritative_action=cancellation_action,
                event_type=EventType.MANUAL_ACTION,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=prompt_action_id,
                current_time=current_time,
                details={
                    "control_type": "san_check_prompt_cancelled",
                    "target_actor_id": target_actor_id,
                },
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_san_check_prompt_cancelled",
                language=effective_language,
            )
            return KeeperSanCheckPromptCancelResponse(
                message=self._message("san_check_prompt_cancelled", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                san_check_prompt_action_id=prompt_action_id,
                authoritative_event=cancellation_event,
                authoritative_action=cancellation_action,
            )
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "san_check_prompt_already_closed"
                if marker == "san_check_prompt_already_closed"
                else "san_check_prompt_state_conflict"
            )
            message = self._message(code, effective_language)
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="san_check_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "san_check_prompt_not_found"
                if marker == "san_check_prompt_not_found"
                else "san_check_prompt_invalid"
            )
            message = self._message(code, effective_language)
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="san_check_prompt_request",
                    **error_context,
                )
            ) from exc

    def _normalize_san_loss_expression(
        self,
        expression: str,
        *,
        language: LanguagePreference,
    ) -> str:
        normalized = expression.strip().lower()
        match = _SAN_LOSS_EXPRESSION_PATTERN.fullmatch(normalized)
        if match is None:
            raise ValueError(
                self._message(
                    "san_check_loss_invalid",
                    language,
                    expression=expression,
                )
            )
        static_value, dice_count, dice_sides = match.groups()
        if static_value is not None:
            normalized_static = int(static_value)
            if normalized_static > 99:
                raise ValueError(
                    self._message(
                        "san_check_loss_invalid",
                        language,
                        expression=expression,
                    )
                )
            return str(normalized_static)
        count = int(dice_count or "0")
        sides = int(dice_sides or "0")
        if count <= 0 or count > 10 or sides <= 0 or sides > 100:
            raise ValueError(
                self._message(
                    "san_check_loss_invalid",
                    language,
                    expression=expression,
                )
            )
        return f"{count}d{sides}"

    def _queue_san_aftermath_prompt(
        self,
        *,
        session: SessionState,
        participant: SessionParticipant,
        source_label: str,
        previous_sanity: int,
        current_sanity: int,
        loss_applied: int,
        current_time: datetime,
        language: LanguagePreference,
    ) -> None:
        session.progress_state.queued_kp_prompts.append(
            QueuedKPPrompt(
                prompt_text=self._message(
                    "san_aftermath_prompt_text",
                    language,
                    actor_name=participant.display_name,
                    source_label=source_label,
                ),
                scene_id=session.current_scene.scene_id,
                source_action_id=None,
                category="san_aftermath",
                priority=KeeperPromptPriority.MEDIUM,
                assigned_to=session.keeper_id,
                beat_id=session.progress_state.current_beat,
                notes=[],
                status=KeeperPromptStatus.PENDING,
                san_actor_id=participant.actor_id,
                san_actor_name=participant.display_name,
                san_source_label=source_label,
                san_previous_sanity=previous_sanity,
                san_current_sanity=current_sanity,
                san_loss_applied=loss_applied,
                trigger_reason=self._message(
                    "san_aftermath_prompt_reason",
                    language,
                    previous_sanity=previous_sanity,
                    current_sanity=current_sanity,
                    loss_applied=loss_applied,
                ),
                created_at=current_time,
                updated_at=current_time,
            )
        )
        session.progress_state.last_updated_at = current_time

    def perform_investigator_san_check(
        self,
        session_id: str,
        request: InvestigatorSanCheckRequest,
    ) -> InvestigatorSanCheckResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="san_check_session_not_found",
                    message=message,
                    scope="san_check_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                )
            ) from exc

        error_context = {
            "session_id": session.session_id,
            "actor_id": request.actor_id,
            "source_label": request.source_label,
            "san_check_prompt_action_id": request.san_check_prompt_action_id,
        }
        try:
            participant = self._get_participant(session, request.actor_id, language=error_language)
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "actor_not_participant",
                error_language,
                actor_id=request.actor_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="san_check_invalid",
                    message=message,
                    scope="san_check_request",
                    **error_context,
                )
            ) from exc

        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError(self._message("san_check_session_completed", effective_language))

            current_time = datetime.now(timezone.utc)
            prompt_action = None
            if request.san_check_prompt_action_id is not None:
                if session.status != SessionStatus.ACTIVE:
                    raise ValueError("san_check_prompt_session_not_active")
                if request.expected_state_version is None:
                    raise ValueError("san_check_prompt_expected_version_required")
                prompt_action = require_pending_san_check_prompt(
                    session.authoritative_actions,
                    prompt_action_id=request.san_check_prompt_action_id,
                    target_actor_id=request.actor_id,
                )
                requested_at_state_version = int(
                    prompt_action.structured_action["requested_at_state_version"]
                )
                if (
                    request.expected_state_version > session.state_version
                    or request.expected_state_version < requested_at_state_version
                ):
                    raise ConflictError("san_check_prompt_state_conflict")
                expected_version = session.state_version
                source_label = str(prompt_action.structured_action["source_label"])
                success_loss = str(prompt_action.structured_action["success_loss"])
                failure_loss = str(prompt_action.structured_action["failure_loss"])
                keeper_authorized = True
                visibility_scope = prompt_action.visibility_scope
                visible_to = list(prompt_action.visible_to)
            else:
                expected_version = self._resolve_mutation_expected_version(
                    session,
                    request.expected_state_version,
                    language=effective_language,
                )
                source_label = str(request.source_label).strip()
                success_loss = self._normalize_san_loss_expression(
                    str(request.success_loss),
                    language=effective_language,
                )
                failure_loss = self._normalize_san_loss_expression(
                    str(request.failure_loss),
                    language=effective_language,
                )
                keeper_authorized = False
                visibility_scope = VisibilityScope.INVESTIGATOR_PRIVATE
                visible_to = [request.actor_id]
            character_state = self._ensure_character_state(
                session,
                actor_id=request.actor_id,
                current_time=current_time,
                language=effective_language,
            )
            previous_sanity = int(character_state.current_sanity)
            if previous_sanity <= 0:
                raise ValueError(self._message("san_check_no_sanity_remaining", effective_language))

            dice_result = self._execute_dice_check(
                session_id=session.session_id,
                actor_id=request.actor_id,
                check_kind=DiceCheckKind.SANITY,
                label=source_label,
                target_value=previous_sanity,
                language=effective_language,
            )
            roll = dice_result.roll
            success = dice_result.success
            applied_loss_expression = success_loss if success else failure_loss
            resolved_sanity_loss = _roll_san_loss_value(applied_loss_expression)
            applied_sanity_loss = min(previous_sanity, resolved_sanity_loss)
            current_sanity = previous_sanity - applied_sanity_loss
            outcome_label = (
                "成功" if success else "失败"
            ) if effective_language == LanguagePreference.ZH_CN else (
                "success" if success else "failure"
            )
            if effective_language == LanguagePreference.ZH_CN:
                receipt_text = (
                    f"{participant.display_name} 针对“{source_label}”完成理智检定："
                    f"{roll.total}/{previous_sanity}，{outcome_label}；SAN 损失 "
                    f"{applied_sanity_loss}（{applied_loss_expression} 掷得 "
                    f"{resolved_sanity_loss}）。规则结果已记录；后续叙事与疯狂状态仍待 Keeper 审查。"
                )
            else:
                receipt_text = (
                    f"{participant.display_name} completed the SAN check for "
                    f"\"{source_label}\": {roll.total}/{previous_sanity}, {outcome_label}; "
                    f"SAN loss {applied_sanity_loss} ({applied_loss_expression} rolled "
                    f"{resolved_sanity_loss}). The rule result is recorded; narrative and "
                    "insanity consequences still require Keeper review."
                )
            structured_action: dict[str, Any] = {
                "type": DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
                "receipt_version": 1,
                "source_label": source_label,
                "success_loss": success_loss,
                "failure_loss": failure_loss,
                "previous_sanity": previous_sanity,
                "current_sanity": current_sanity,
                "applied_loss_expression": applied_loss_expression,
                "resolved_sanity_loss": resolved_sanity_loss,
                "applied_sanity_loss": applied_sanity_loss,
                "roll": roll.model_dump(mode="json"),
                "success": success,
                "dice_backend": dice_result.backend_name,
                "keeper_authorized": keeper_authorized,
                "deterministic_rule_receipt": True,
                "deterministic_state_change_applied": True,
                "narrative_consequence_applied": False,
                "keeper_aftermath_required": applied_sanity_loss > 0,
                "temporary_insanity_review_suggested": applied_sanity_loss >= 5,
            }
            if prompt_action is not None:
                structured_action["san_check_prompt_action_id"] = prompt_action.action_id
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.HUMAN_PLAYER,
                actor_id=request.actor_id,
                actor_type=ActorType.INVESTIGATOR,
                visibility_scope=visibility_scope,
                visible_to=visible_to,
                text=receipt_text,
                structured_action=structured_action,
                effects=ActionEffects(
                    character_stat_effects=[
                        CharacterStatEffect(
                            actor_id=request.actor_id,
                            current_sanity=current_sanity,
                        )
                    ]
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.PLAYER_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            if applied_sanity_loss > 0:
                self._queue_san_aftermath_prompt(
                    session=session,
                    participant=participant,
                    source_label=source_label,
                    previous_sanity=previous_sanity,
                    current_sanity=current_sanity,
                    loss_applied=applied_sanity_loss,
                    current_time=current_time,
                    language=effective_language,
                )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="investigator_san_check",
                language=effective_language,
            )
            return InvestigatorSanCheckResponse(
                message=self._message("san_check_recorded", effective_language),
                session_id=session.session_id,
                viewer_id=request.actor_id,
                state_version=session.state_version,
                language_preference=effective_language,
                source_label=source_label,
                previous_sanity=previous_sanity,
                current_sanity=current_sanity,
                success_loss=success_loss,
                failure_loss=failure_loss,
                applied_loss_expression=applied_loss_expression,
                resolved_sanity_loss=resolved_sanity_loss,
                applied_sanity_loss=applied_sanity_loss,
                roll=roll,
                success=success,
                keeper_authorized=keeper_authorized,
                san_check_prompt_action_id=(
                    prompt_action.action_id if prompt_action is not None else None
                ),
                authoritative_event=authoritative_event,
                authoritative_action=authoritative_action,
            )
        except PermissionError as exc:
            message = self._message(
                "san_check_prompt_target_mismatch",
                effective_language,
            )
            raise PermissionError(
                build_session_action_error_detail(
                    code="san_check_prompt_target_mismatch",
                    message=message,
                    scope="san_check_prompt_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "san_check_prompt_already_closed"
                if marker == "san_check_prompt_already_closed"
                else "san_check_state_conflict"
            )
            message = self._message(code, effective_language)
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="san_check_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            if marker == "san_check_prompt_not_found":
                code = "san_check_prompt_not_found"
            elif marker == "san_check_prompt_session_not_active":
                code = "san_check_prompt_session_not_active"
            elif marker == "san_check_prompt_expected_version_required":
                code = "san_check_prompt_expected_version_required"
            else:
                code = "san_check_invalid"
            message = self._message(code, effective_language)
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=message,
                    scope="san_check_request",
                    **error_context,
                )
            ) from exc

    def submit_kp_draft(
        self,
        session_id: str,
        request: KPDraftRequest,
    ) -> PlayerActionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="kp_draft_session_not_found",
                    message=message,
                    scope="kp_draft_session",
                    session_id=session_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference, session.language_preference
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": session.keeper_id,
        }
        try:
            current_time = datetime.now(timezone.utc)
            visible_to = self._normalize_visible_to(
                actor_id=session.keeper_id,
                visibility_scope=request.visibility_scope,
                visible_to=request.visible_to,
            )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            rules_grounding = self._ground_rules_for_action(
                actor_id=session.keeper_id,
                actor_type=ActorType.KEEPER,
                query_text=self._resolve_rules_query_text(
                    request.rules_query_text,
                    request.draft_text,
                    request.structured_action,
                ),
                deterministic_resolution_required=request.deterministic_resolution_required,
            )
            grounding_degraded = self._annotate_grounding_review_summary(
                session=session,
                rules_grounding=rules_grounding,
            )
            resolved_effects, effect_contract_origin = self._resolve_action_effect_contract(
                explicit_effects=request.effects,
                structured_action=request.structured_action,
            )
            draft_action = self._build_draft_action(
                session=session,
                actor_id=session.keeper_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=request.visibility_scope,
                visible_to=visible_to,
                draft_text=request.draft_text,
                structured_action=request.structured_action,
                effects=resolved_effects,
                effect_contract_origin=effect_contract_origin,
                rationale_summary=request.rationale_summary
                or self._message("kp_draft_rationale", effective_language),
                rules_grounding=rules_grounding,
                language=effective_language,
                behavior_context=[],
                current_time=current_time,
            )
            session.draft_actions.append(draft_action)
            session.state_version += 1
            session.updated_at = current_time
            self._append_audit_log(
                session,
                action=AuditActionType.DRAFT_CREATED,
                actor_id=session.keeper_id,
                subject_id=draft_action.draft_id,
                current_time=current_time,
                details={"origin": "kp_draft", "risk_level": draft_action.risk_level.value},
            )
            self._save_session(
                session,
                expected_version=expected_version,
                reason="kp_draft_created",
                language=effective_language,
            )
            return PlayerActionResponse(
                message=self._message("kp_draft_recorded", effective_language),
                session_id=session.session_id,
                state_version=session.state_version,
                language_preference=effective_language,
                grounding_degraded=grounding_degraded,
                draft_action=draft_action,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "draft_not_found",
                effective_language,
                draft_id="unknown",
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="kp_draft_target_not_found",
                    message=message,
                    scope="kp_draft_execution",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="kp_draft_state_conflict",
                    message=message,
                    scope="kp_draft_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "invalid_scene_transition",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="kp_draft_invalid",
                    message=message,
                    scope="kp_draft_request",
                    **error_context,
                )
            ) from exc

    def submit_manual_action(
        self,
        session_id: str,
        request: ManualActionRequest,
    ) -> PlayerActionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="manual_action_session_not_found",
                    message=message,
                    scope="manual_action_session",
                    session_id=session_id,
                    actor_id=request.actor_id,
                    operator_id=request.operator_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        actor_id = request.actor_id or session.keeper_id
        error_context = {
            "session_id": session.session_id,
            "actor_id": actor_id,
            "operator_id": request.operator_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="manual_action_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="manual_action_permission",
                **error_context,
            ),
        )
        try:
            current_time = datetime.now(timezone.utc)
            visible_to = self._normalize_visible_to(
                actor_id=actor_id,
                visibility_scope=request.visibility_scope,
                visible_to=request.visible_to,
            )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            rules_grounding = self._ground_rules_for_action(
                actor_id=actor_id,
                actor_type=request.actor_type,
                query_text=self._resolve_rules_query_text(
                    request.rules_query_text,
                    request.action_text,
                    request.structured_action,
                ),
                deterministic_resolution_required=request.deterministic_resolution_required,
            )
            grounding_degraded = self._annotate_grounding_review_summary(
                session=session,
                rules_grounding=rules_grounding,
            )
            resolved_effects, effect_contract_origin = self._resolve_action_effect_contract(
                explicit_effects=request.effects,
                structured_action=request.structured_action,
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=actor_id,
                actor_type=request.actor_type,
                visibility_scope=request.visibility_scope,
                visible_to=visible_to,
                text=request.action_text,
                structured_action=request.structured_action,
                effects=resolved_effects,
                effect_contract_origin=effect_contract_origin,
                rules_grounding=rules_grounding,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="manual_action",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                effective_language,
                session_id=session.session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="manual_action_target_not_found",
                    message=message,
                    scope="manual_action_execution",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="manual_action_state_conflict",
                    message=message,
                    scope="manual_action_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "invalid_scene_transition",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="manual_action_invalid",
                    message=message,
                    scope="manual_action_execution",
                    **error_context,
                )
            ) from exc
        return PlayerActionResponse(
            message=self._message("manual_action_recorded", effective_language),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            grounding_degraded=grounding_degraded,
            authoritative_event=authoritative_event,
            authoritative_action=authoritative_action,
        )

    def apply_character_import(
        self,
        session_id: str,
        request: ApplyCharacterImportRequest,
    ) -> ApplyCharacterImportResponse:
        error_language = self._resolve_language(request.language_preference)
        error_context = {
            "source_id": request.source_id,
            "session_id": session_id,
            "actor_id": request.actor_id,
        }
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_character_import_error_detail(
                    code="character_import_session_not_found",
                    message=message,
                    scope="character_import_session",
                    **error_context,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context["session_id"] = session.session_id
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_character_import_error_detail(
                code="character_import_operator_not_authorized",
                message=self._message(
                    "character_import_operator_not_authorized",
                    effective_language,
                ),
                **error_context,
                operator_id=request.operator_id,
                scope="character_import_permission",
            ),
        )
        try:
            source = self._load_character_import_source(
                request.source_id,
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "character_import_source_not_found",
                effective_language,
                source_id=request.source_id,
            )
            raise LookupError(
                build_character_import_error_detail(
                    code="character_import_source_not_found",
                    message=message,
                    scope="character_import_source",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            not_supported_message = self._message(
                "character_import_not_supported",
                effective_language,
            )
            missing_extraction_message = self._message(
                "character_import_missing_extraction",
                effective_language,
                source_id=request.source_id,
            )
            if exc.args and exc.args[0] == not_supported_message:
                raise ValueError(
                    build_character_import_error_detail(
                        code="character_import_not_supported",
                        message=not_supported_message,
                        scope="character_import_support",
                        **error_context,
                    )
                ) from exc
            if exc.args and exc.args[0] == missing_extraction_message:
                raise ValueError(
                    build_character_import_error_detail(
                        code="character_import_missing_extraction",
                        message=missing_extraction_message,
                        scope="character_import_source",
                        **error_context,
                    )
                ) from exc
            raise
        current_time = datetime.now(timezone.utc)
        expected_version = session.state_version
        sync_policy = self._resolve_character_import_sync_policy(
            request.sync_policy,
            refresh_existing=request.refresh_existing,
        )
        try:
            character_state, sync_report = self._apply_character_sheet_extraction_to_session(
                session,
                actor_id=request.actor_id,
                source=source,
                sync_policy=sync_policy,
                force_apply_manual_review=request.force_apply_manual_review,
                current_time=current_time,
                language=effective_language,
            )
        except ValueError as exc:
            force_review_required_message = self._message(
                "character_import_force_review_required",
                effective_language,
            )
            if exc.args and exc.args[0] == force_review_required_message:
                raise ValueError(
                    build_character_import_error_detail(
                        code="character_import_force_review_required",
                        message=force_review_required_message,
                        scope="character_import_review",
                        **error_context,
                    )
                ) from exc
            raise
        session.state_version += 1
        session.updated_at = current_time
        try:
            self._save_session(
                session,
                expected_version=expected_version,
                reason="character_import_applied",
                language=effective_language,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_character_import_error_detail(
                    code="character_import_state_conflict",
                    message=message,
                    scope="character_import_state",
                    **error_context,
                )
            ) from exc
        return ApplyCharacterImportResponse(
            message=self._message("character_import_applied", effective_language),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            character_state=character_state,
            sync_report=sync_report,
        )

    def update_keeper_prompt_status(
        self,
        session_id: str,
        prompt_id: str,
        request: UpdateKeeperPromptRequest,
    ) -> UpdateKeeperPromptResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_prompt_session_not_found",
                    message=message,
                    scope="keeper_prompt_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                    prompt_id=prompt_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "prompt_id": prompt_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="keeper_prompt_operator_not_authorized",
                message=self._message("keeper_prompt_operator_not_authorized", effective_language),
                scope="keeper_prompt_permission",
                **error_context,
            ),
        )
        try:
            prompt = self._get_keeper_prompt(session, prompt_id, language=effective_language)
            current_time = datetime.now(timezone.utc)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            was_completed = prompt.status == KeeperPromptStatus.COMPLETED
            if (
                prompt.category == "san_aftermath"
                and request.status == KeeperPromptStatus.COMPLETED
                and session.status == SessionStatus.COMPLETED
            ):
                raise ValueError("san_aftermath_session_completed")
            self._update_keeper_prompt(
                prompt,
                status=request.status,
                add_notes=request.add_notes,
                priority=request.priority,
                assigned_to=request.assigned_to,
                aftermath_label=request.aftermath_label,
                duration_rounds=request.duration_rounds,
                current_time=current_time,
                language=effective_language,
            )
            if (
                prompt.category == "san_aftermath"
                and prompt.status == KeeperPromptStatus.COMPLETED
                and not was_completed
            ):
                self._apply_keeper_san_aftermath_resolution(
                    session=session,
                    prompt=prompt,
                    operator_id=request.operator_id,
                    current_time=current_time,
                    language=effective_language,
                )
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_PROMPT_UPDATED,
                actor_id=request.operator_id,
                subject_id=prompt.prompt_id,
                current_time=current_time,
                details={
                    "status": request.status.value if request.status is not None else None,
                    "priority": request.priority.value if request.priority is not None else None,
                    "assigned_to": request.assigned_to,
                    "aftermath_label": request.aftermath_label,
                    "duration_rounds": request.duration_rounds,
                    "note_count_added": len(request.add_notes),
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_prompt_status_updated",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_prompt_not_found",
                effective_language,
                prompt_id=prompt_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_prompt_not_found",
                    message=message,
                    scope="keeper_prompt_prompt",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_prompt_state_conflict",
                    message=message,
                    scope="keeper_prompt_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            message = (
                self._message("san_aftermath_resolution_invalid", effective_language)
                if marker == "san_aftermath_resolution_invalid"
                else self._message("san_aftermath_session_completed", effective_language)
                if marker == "san_aftermath_session_completed"
                else marker
                or self._message(
                    "keeper_prompt_status_invalid",
                    effective_language,
                    from_status="pending",
                    to_status="invalid",
                )
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_prompt_invalid",
                    message=message,
                    scope="keeper_prompt_update",
                    **error_context,
                )
            ) from exc
        keeper_workflow = filter_session_for_viewer(
            session,
            viewer_id=None,
            viewer_role=ViewerRole.KEEPER,
        ).keeper_workflow
        response_prompt = normalize_keeper_prompt_for_keeper(session, prompt)
        return UpdateKeeperPromptResponse(
            message=self._message("keeper_prompt_updated", effective_language),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            prompt=response_prompt,
            keeper_workflow=keeper_workflow or KeeperWorkflowState(),
        )

    def clear_keeper_san_aftermath(
        self,
        session_id: str,
        resolution_action_id: str,
        request: ClearSanAftermathRequest,
    ) -> PlayerActionResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="san_aftermath_session_not_found",
                    message=self._message(
                        "session_not_found",
                        error_language,
                        session_id=session_id,
                    ),
                    scope="san_aftermath_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                    resolution_action_id=resolution_action_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "resolution_action_id": resolution_action_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="san_aftermath_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="san_aftermath_permission",
                **error_context,
            ),
        )
        try:
            if session.status == SessionStatus.COMPLETED:
                raise ValueError("san_aftermath_session_completed")
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            resolution = require_active_san_aftermath_resolution(
                session.authoritative_actions,
                resolution_action_id=resolution_action_id,
            )
            current_time = datetime.now(timezone.utc)
            text = (
                f"Keeper 已结束 {resolution.target_actor_name} 的理智后续状态："
                f"{resolution.aftermath_label}。"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"The Keeper ended {resolution.target_actor_name}'s SAN aftermath: "
                    f"{resolution.aftermath_label}."
                )
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=resolution.action.visibility_scope,
                visible_to=list(resolution.action.visible_to),
                text=text,
                structured_action={
                    "type": KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE,
                    "resolution_action_id": resolution.action.action_id,
                    "san_aftermath_prompt_id": resolution.action.structured_action.get(
                        "san_aftermath_prompt_id"
                    ),
                    "target_actor_id": resolution.target_actor_id,
                    "target_actor_name": resolution.target_actor_name,
                    "aftermath_label": resolution.aftermath_label,
                    "duration_rounds": resolution.duration_rounds,
                    "temporary_condition": resolution.temporary_condition,
                    "keeper_confirmed": True,
                },
                effects=ActionEffects(
                    status_effects=[
                        StatusEffect(
                            actor_id=resolution.target_actor_id,
                            remove_temporary_conditions=[
                                resolution.temporary_condition
                            ],
                        )
                    ]
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_san_aftermath_cleared",
                language=effective_language,
            )
        except ConflictError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = (
                "san_aftermath_already_cleared"
                if marker == "san_aftermath_resolution_already_cleared"
                else "san_aftermath_state_conflict"
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="san_aftermath_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
            code = marker if marker in {
                "san_aftermath_resolution_not_found",
                "san_aftermath_session_completed",
            } else "san_aftermath_invalid"
            raise ValueError(
                build_session_action_error_detail(
                    code=code,
                    message=self._message(code, effective_language),
                    scope="san_aftermath_request",
                    **error_context,
                )
            ) from exc
        return PlayerActionResponse(
            message=self._message("san_aftermath_cleared", effective_language),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            grounding_degraded=False,
            authoritative_event=authoritative_event,
            authoritative_action=authoritative_action,
        )

    def _apply_keeper_san_aftermath_resolution(
        self,
        *,
        session: SessionState,
        prompt: QueuedKPPrompt,
        operator_id: str,
        current_time: datetime,
        language: LanguagePreference,
    ) -> None:
        if (
            not prompt.san_actor_id
            or not prompt.san_actor_name
            or not prompt.aftermath_label
            or prompt.duration_rounds is None
        ):
            raise ValueError("san_aftermath_resolution_invalid")
        condition = build_san_aftermath_condition(
            aftermath_label=prompt.aftermath_label,
            duration_rounds=prompt.duration_rounds,
        )
        text = (
            f"Keeper 将 {prompt.san_actor_name} 的理智后续裁定为“"
            f"{prompt.aftermath_label}”，持续 {prompt.duration_rounds} 回合；"
            "该状态只能由 Keeper 明确结束。"
            if language == LanguagePreference.ZH_CN
            else (
                f"The Keeper resolved {prompt.san_actor_name}'s SAN aftermath as "
                f"{prompt.aftermath_label} for {prompt.duration_rounds} rounds; "
                "only the Keeper may end it."
            )
        )
        authoritative_action = self._build_authoritative_action(
            source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
            actor_id=operator_id,
            actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
            visible_to=[prompt.san_actor_id],
            text=text,
            structured_action={
                "type": KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE,
                "san_aftermath_prompt_id": prompt.prompt_id,
                "san_check_receipt_action_id": prompt.source_action_id,
                "target_actor_id": prompt.san_actor_id,
                "target_actor_name": prompt.san_actor_name,
                "source_label": prompt.san_source_label,
                "san_loss_applied": prompt.san_loss_applied,
                "aftermath_label": prompt.aftermath_label,
                "duration_rounds": prompt.duration_rounds,
                "temporary_condition": condition,
                "keeper_confirmed": True,
                "randomized_manifestation": False,
            },
            effects=ActionEffects(
                status_effects=[
                    StatusEffect(
                        actor_id=prompt.san_actor_id,
                        add_temporary_conditions=[condition],
                    )
                ]
            ),
            effect_contract_origin=EffectContractOrigin.EXPLICIT,
            rules_grounding=None,
            language_preference=language,
            created_at=current_time,
        )
        self._apply_authoritative_action(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.MANUAL_ACTION,
            language=language,
            current_time=current_time,
        )

    def _load_keeper_live_control_context(
        self,
        session_id: str,
        request: KeeperLiveControlRequest,
        *,
        allow_completed: bool = False,
    ) -> tuple[SessionState, LanguagePreference, dict[str, Any]]:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_live_control_session_not_found",
                    message=message,
                    scope="keeper_live_control_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="keeper_live_control_operator_not_authorized",
                message=self._message("operator_not_authorized", effective_language),
                scope="keeper_live_control_permission",
                **error_context,
            ),
        )
        if session.status == SessionStatus.COMPLETED and not allow_completed:
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_live_control_invalid",
                    message=self._message(
                        "keeper_live_control_completed",
                        effective_language,
                    ),
                    scope="keeper_live_control_session",
                    session_status=session.status.value,
                    **error_context,
                )
            )
        return session, effective_language, error_context

    def _load_keeper_lifecycle_context(
        self,
        session_id: str,
        request: UpdateSessionLifecycleRequest,
    ) -> tuple[SessionState, LanguagePreference, dict[str, Any]]:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="session_lifecycle_session_not_found",
                    message=message,
                    scope="session_lifecycle_session",
                    session_id=session_id,
                    operator_id=request.operator_id,
                    target_status=request.target_status.value,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "operator_id": request.operator_id,
            "target_status": request.target_status.value,
        }
        self._authorize_operator(
            session,
            operator_id=request.operator_id,
            language=effective_language,
            error_detail=build_session_action_error_detail(
                code="session_lifecycle_operator_not_authorized",
                message=self._message(
                    "session_lifecycle_operator_not_authorized",
                    effective_language,
                ),
                scope="session_lifecycle_permission",
                **error_context,
            ),
        )
        return session, effective_language, error_context

    def _append_keeper_live_control_record(
        self,
        *,
        session: SessionState,
        operator_id: str,
        current_time: datetime,
        language: LanguagePreference,
        target_id: str,
        control_type: str,
        event_text: str,
        details: dict[str, Any],
    ) -> None:
        session.timeline.append(
            SessionEvent(
                event_type=EventType.MANUAL_ACTION,
                actor_id=operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.KP_ONLY,
                visible_to=[],
                text=event_text,
                structured_payload={
                    "control_type": control_type,
                    **details,
                },
                is_authoritative=True,
                language_preference=language,
                created_at=current_time,
            )
        )
        self._append_audit_log(
            session,
            action=AuditActionType.KEEPER_LIVE_CONTROL,
            actor_id=operator_id,
            subject_id=target_id,
            current_time=current_time,
            details={
                "control_type": control_type,
                **details,
            },
        )

    @staticmethod
    def _get_active_scene_objective(
        session: SessionState,
        objective_id: str,
    ) -> ActiveSceneObjective | None:
        for objective in session.progress_state.active_scene_objectives:
            if objective.objective_id == objective_id:
                return objective
        return None

    def _reopen_scene_objective(
        self,
        *,
        session: SessionState,
        objective: ActiveSceneObjective,
        current_time: datetime,
    ) -> None:
        objective.resolved = False
        objective.resolved_by_action_id = None
        matching_indices = [
            index
            for index, record in enumerate(session.progress_state.completed_objective_history)
            if record.objective_id == objective.objective_id
        ]
        if matching_indices:
            del session.progress_state.completed_objective_history[matching_indices[-1]]
        if not any(
            record.text == objective.text
            for record in session.progress_state.completed_objective_history
        ):
            session.progress_state.completed_objectives = [
                value
                for value in session.progress_state.completed_objectives
                if value != objective.text
            ]
            session.progress_state.completed_scene_objectives = [
                value
                for value in session.progress_state.completed_scene_objectives
                if value != objective.text
            ]
        session.progress_state.last_updated_at = current_time

    def _list_keeper_next_beats(
        self,
        session: SessionState,
    ) -> list[ScenarioBeat]:
        current_beat_id = session.progress_state.current_beat
        if current_beat_id is None:
            return []
        current_beat = self._find_beat(session.scenario.beats, current_beat_id)
        candidates: list[ScenarioBeat] = []
        for next_beat_id in current_beat.next_beats:
            target_beat = self._find_beat(session.scenario.beats, next_beat_id)
            target_status = self._resolve_beat_status(session, next_beat_id)
            if target_status in {
                ScenarioBeatStatus.BLOCKED,
                ScenarioBeatStatus.COMPLETED,
                ScenarioBeatStatus.CURRENT,
            }:
                continue
            candidates.append(target_beat)
        return candidates

    def complete_keeper_objective(
        self,
        session_id: str,
        objective_id: str,
        request: KeeperLiveControlRequest,
    ) -> KeeperLiveControlResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["objective_id"] = objective_id
        try:
            objective = self._get_active_scene_objective(session, objective_id)
            if objective is None:
                raise LookupError(
                    self._message(
                        "objective_not_found",
                        effective_language,
                        objective_id=objective_id,
                    )
                )
            if objective.resolved:
                raise ValueError(
                    self._message(
                        "objective_already_completed",
                        effective_language,
                        objective=objective.text,
                    )
                )
            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            source_action_id = f"keeper-control-{uuid4().hex}"
            completed_objectives = self._mark_scene_objective_complete(
                session=session,
                source_action_id=source_action_id,
                beat_id=objective.beat_id,
                scene_id=objective.scene_id,
                objective_id=objective.objective_id,
                objective_label=objective.text,
                trigger_reason=self._message(
                    "scene_objective_completed_by_keeper",
                    effective_language,
                ),
                current_time=current_time,
            )
            objective_label = completed_objectives[0] if completed_objectives else objective.text
            event_text = self._message(
                "keeper_live_control_objective_completed",
                effective_language,
                objective=objective_label,
            )
            self._append_keeper_live_control_record(
                session=session,
                operator_id=request.operator_id,
                current_time=current_time,
                language=effective_language,
                target_id=objective.objective_id,
                control_type="objective_complete",
                event_text=event_text,
                details={
                    "objective_id": objective.objective_id,
                    "objective_text": objective.text,
                    "scene_id": objective.scene_id,
                    "beat_id": objective.beat_id,
                    "result": "completed",
                },
            )
            self.canonical_state_service.synchronize_session_state(
                session=session,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_live_control",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "objective_not_found",
                effective_language,
                objective_id=objective_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_live_control_objective_not_found",
                    message=message,
                    scope="keeper_live_control_objective",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_live_control_state_conflict",
                    message=message,
                    scope="keeper_live_control_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "objective_already_completed",
                effective_language,
                objective=objective_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_live_control_invalid",
                    message=message,
                    scope="keeper_live_control_objective",
                    **error_context,
                )
            ) from exc
        return KeeperLiveControlResponse(
            message=self._message(
                "keeper_live_control_objective_completed",
                effective_language,
                objective=objective.text,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_id=objective.objective_id,
            target_type="objective",
        )

    def reopen_keeper_objective(
        self,
        session_id: str,
        objective_id: str,
        request: KeeperLiveControlRequest,
    ) -> KeeperLiveControlResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["objective_id"] = objective_id
        try:
            objective = self._get_active_scene_objective(session, objective_id)
            if objective is None:
                raise LookupError(
                    self._message(
                        "objective_not_found",
                        effective_language,
                        objective_id=objective_id,
                    )
                )
            if not objective.resolved:
                raise ValueError(
                    self._message(
                        "objective_not_completed",
                        effective_language,
                        objective=objective.text,
                    )
                )
            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            self._reopen_scene_objective(
                session=session,
                objective=objective,
                current_time=current_time,
            )
            event_text = self._message(
                "keeper_live_control_objective_reopened",
                effective_language,
                objective=objective.text,
            )
            self._append_keeper_live_control_record(
                session=session,
                operator_id=request.operator_id,
                current_time=current_time,
                language=effective_language,
                target_id=objective.objective_id,
                control_type="objective_reopen",
                event_text=event_text,
                details={
                    "objective_id": objective.objective_id,
                    "objective_text": objective.text,
                    "scene_id": objective.scene_id,
                    "beat_id": objective.beat_id,
                    "result": "reopened",
                },
            )
            self.canonical_state_service.synchronize_session_state(
                session=session,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_live_control",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "objective_not_found",
                effective_language,
                objective_id=objective_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_live_control_objective_not_found",
                    message=message,
                    scope="keeper_live_control_objective",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_live_control_state_conflict",
                    message=message,
                    scope="keeper_live_control_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "objective_not_completed",
                effective_language,
                objective=objective_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_live_control_invalid",
                    message=message,
                    scope="keeper_live_control_objective",
                    **error_context,
                )
            ) from exc
        return KeeperLiveControlResponse(
            message=self._message(
                "keeper_live_control_objective_reopened",
                effective_language,
                objective=objective.text,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_id=objective.objective_id,
            target_type="objective",
        )

    def record_keeper_purchase(
        self,
        session_id: str,
        request: KeeperPurchaseRequest,
    ) -> KeeperPurchaseResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["actor_id"] = request.actor_id
        expected_version = self._resolve_mutation_expected_version(
            session,
            request.expected_state_version,
            language=effective_language,
        )
        participant = self._get_participant(
            session,
            request.actor_id,
            language=effective_language,
        )
        character_state = session.character_states.get(request.actor_id)
        financial_state = (
            character_state.financial_state if character_state is not None else None
        )
        if financial_state is None:
            raise ValueError(
                build_session_action_error_detail(
                    code="investigator_financial_state_not_available",
                    message="该调查员没有可用的信用评级财务状态，不能记录购买。",
                    scope="keeper_purchase_finance",
                    **error_context,
                )
            )

        decision = resolve_keeper_supervised_purchase(
            item_name=request.item_name,
            price_cents=request.price_cents,
            current_cash_cents=financial_state.current_cash_cents,
            spending_level_cents=financial_state.spending_level_cents,
            consistent_with_living_standard=(
                request.consistent_with_living_standard
            ),
        )
        if not decision.purchase_completed:
            raise ValueError(
                build_session_action_error_detail(
                    code="investigator_purchase_asset_conversion_required",
                    message=decision.message_zh,
                    scope="keeper_purchase_finance",
                    price_cents=request.price_cents,
                    current_cash_cents=financial_state.current_cash_cents,
                    **error_context,
                )
            )

        current_time = datetime.now(timezone.utc)
        purchase = InvestigatorPurchaseRecord(
            item_name=decision.item_name,
            price_cents=decision.price_cents,
            resolution=decision.resolution,
            cash_before_cents=decision.cash_before_cents,
            cash_after_cents=decision.cash_after_cents,
            cash_deducted_cents=-decision.cash_delta_cents,
            added_to_inventory=request.add_to_inventory,
            adjudicated_by_operator_id=request.operator_id,
            rules_reference=COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
            created_at=current_time,
        )
        inventory_effects = (
            [InventoryEffect(actor_id=request.actor_id, add_items=[decision.item_name])]
            if request.add_to_inventory
            else []
        )
        authoritative_action = AuthoritativeAction(
            source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
            actor_id=request.operator_id,
            actor_type=ActorType.KEEPER,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
            visible_to=[request.actor_id],
            text=(
                f"Keeper 为 {participant.display_name} 裁定购买："
                f"{decision.item_name}（{format_usd_cents(decision.price_cents)}）。"
            ),
            structured_action={
                "type": "keeper_supervised_investigator_purchase",
                "target_actor_id": request.actor_id,
                "item_name": decision.item_name,
                "price_cents": decision.price_cents,
                "resolution": decision.resolution.value,
                "added_to_inventory": request.add_to_inventory,
                "rules_reference": COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
            },
            effects=ActionEffects(
                financial_effects=[
                    FinancialEffect(
                        actor_id=request.actor_id,
                        cash_delta_cents=decision.cash_delta_cents,
                        purchase_record=purchase,
                    )
                ],
                inventory_effects=inventory_effects,
            ),
            effect_contract_origin=EffectContractOrigin.EXPLICIT,
            review_summary="Keeper 手工裁定购买；未调用 AI，未自动变卖资产。",
            language_preference=effective_language,
            created_at=current_time,
        )
        self._apply_authoritative_action(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.MANUAL_ACTION,
            language=effective_language,
            current_time=current_time,
        )
        self._append_audit_log(
            session,
            action=AuditActionType.KEEPER_LIVE_CONTROL,
            actor_id=request.operator_id,
            subject_id=request.actor_id,
            current_time=current_time,
            details={
                "control_type": "record_investigator_purchase",
                "purchase_id": purchase.purchase_id,
                "resolution": purchase.resolution.value,
                "cash_deducted_cents": purchase.cash_deducted_cents,
            },
        )
        session.state_version += 1
        session.updated_at = current_time
        self._save_session(
            session,
            expected_version=expected_version,
            reason="keeper_purchase_recorded",
            language=effective_language,
        )
        updated_financial_state = session.character_states[
            request.actor_id
        ].financial_state
        if updated_financial_state is None:
            raise RuntimeError("purchase completed without financial state")
        return KeeperPurchaseResponse(
            message=decision.message_zh,
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            actor_id=request.actor_id,
            purchase=purchase,
            financial_state=updated_financial_state,
        )

    def reveal_keeper_clue(
        self,
        session_id: str,
        clue_id: str,
        request: KeeperClueRevealRequest,
    ) -> KeeperLiveControlResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["clue_id"] = clue_id
        error_context["expected_state_version"] = request.expected_state_version
        try:
            if not request.reveal_confirmed:
                raise ValueError(
                    self._message(
                        "keeper_clue_reveal_unconfirmed",
                        effective_language,
                    )
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            clue = self._find_clue(session, clue_id=clue_id, clue_title=None)
            if clue is None:
                raise LookupError(
                    self._message("clue_not_found", effective_language, clue_ref=clue_id)
                )
            if (
                clue.status == ClueProgressState.SHARED_WITH_PARTY
                and clue.visibility_scope == VisibilityScope.PUBLIC
            ):
                raise ValueError(
                    self._message(
                        "clue_already_revealed",
                        effective_language,
                        title=clue.title,
                    )
                )
            current_time = datetime.now(timezone.utc)
            event_text = self._message(
                "keeper_live_control_clue_revealed",
                effective_language,
                title=clue.title,
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.KP_ONLY,
                visible_to=[],
                text=event_text,
                structured_action={
                    "type": "keeper_supervised_clue_reveal",
                    "control_type": "reveal_clue",
                    "clue_id": clue.clue_id,
                    "clue_title": clue.title,
                    "result": "revealed",
                },
                effects=ActionEffects(
                    clue_state_effects=[
                        ClueStateEffect(
                            clue_id=clue_id,
                            status=ClueProgressState.SHARED_WITH_PARTY,
                            share_with_party=True,
                            discovered_via=f"keeper_live_control:{clue_id}",
                        )
                    ]
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "Keeper explicitly confirmed this public clue reveal; "
                    "deterministic scenario progression was applied without AI."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            public_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            public_event.visibility_scope = VisibilityScope.PUBLIC
            public_event.visible_to = []
            public_event.structured_payload = {
                "control_type": "reveal_clue",
                "clue_id": clue.clue_id,
                "clue_title": clue.title,
                "result": "revealed",
            }
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=clue.clue_id,
                current_time=current_time,
                details={
                    "control_type": "reveal_clue",
                    "clue_id": clue.clue_id,
                    "clue_title": clue.title,
                    "result": "revealed",
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_live_control",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "clue_not_found",
                effective_language,
                clue_ref=clue_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_live_control_clue_not_found",
                    message=message,
                    scope="keeper_live_control_clue",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_live_control_state_conflict",
                    message=message,
                    scope="keeper_live_control_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "clue_already_revealed",
                effective_language,
                title=clue_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_live_control_invalid",
                    message=message,
                    scope="keeper_live_control_clue",
                    **error_context,
                )
            ) from exc
        return KeeperLiveControlResponse(
            message=self._message(
                "keeper_live_control_clue_revealed",
                effective_language,
                title=clue.title,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_id=clue.clue_id,
            target_type="clue",
        )

    def resolve_keeper_clue_discovery(
        self,
        session_id: str,
        clue_id: str,
        request: KeeperClueDiscoveryResolutionRequest,
    ) -> KeeperClueDiscoveryResolutionResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context.update(
            {
                "clue_id": clue_id,
                "source_player_action_id": request.source_player_action_id,
                "rule_check_receipt_action_id": request.rule_check_receipt_action_id,
                "expected_state_version": request.expected_state_version,
            }
        )
        try:
            if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_session_unavailable",
                        effective_language,
                    )
                )
            if not request.resolution_confirmed:
                raise ValueError(
                    self._message("keeper_clue_discovery_unconfirmed", effective_language)
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            if any(
                action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
                and action.structured_action.get("type")
                == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
                and request.source_player_action_id
                in {
                    str(value)
                    for value in action.structured_action.get(
                        "source_player_action_ids",
                        [],
                    )
                }
                for action in session.authoritative_actions
            ):
                raise ConflictError(
                    self._message(
                        "keeper_clue_discovery_already_resolved",
                        effective_language,
                    )
                )

            turn_batch = inspect_player_turn(session)
            source_action = next(
                (
                    action
                    for action in turn_batch.source_actions
                    if action.action_id == request.source_player_action_id
                ),
                None,
            )
            if source_action is None:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_source_not_pending",
                        effective_language,
                    )
                )
            if source_action.visibility_scope != VisibilityScope.PUBLIC:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_source_not_public",
                        effective_language,
                    )
                )
            if request.source_player_action_id in set(
                turn_batch.pending_draft_source_ids
            ):
                raise ConflictError(
                    self._message(
                        "keeper_clue_discovery_draft_pending",
                        effective_language,
                    )
                )
            receipt = next(
                (
                    action
                    for action in turn_batch.rule_check_receipts
                    if action.action_id == request.rule_check_receipt_action_id
                    and str(
                        action.structured_action.get("source_player_action_id") or ""
                    )
                    == request.source_player_action_id
                ),
                None,
            )
            if receipt is None:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_receipt_not_current",
                        effective_language,
                    )
                )
            receipt_payload = receipt.structured_action
            check_kind = str(receipt_payload.get("check_kind") or "")
            if check_kind not in {
                DiceCheckKind.SKILL.value,
                DiceCheckKind.ATTRIBUTE.value,
                DiceCheckKind.COMBINED_SKILL.value,
            }:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_check_required",
                        effective_language,
                    )
                )
            check_label = str(receipt_payload.get("check_label") or "").strip()
            base_receipt_action_id = str(
                receipt_payload.get("rule_check_receipt_action_id")
                or receipt.action_id
            )
            if self._rule_check_receipt_has_open_push_workflow(
                session,
                base_receipt_action_id=base_receipt_action_id,
            ):
                raise ConflictError(
                    self._message(
                        "keeper_clue_discovery_push_pending",
                        effective_language,
                    )
                )

            clue = self._find_clue(session, clue_id=clue_id, clue_title=None)
            if clue is None:
                raise LookupError(
                    self._message("clue_not_found", effective_language, clue_ref=clue_id)
                )
            if clue.status != ClueProgressState.UNDISCOVERED:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_clue_unavailable",
                        effective_language,
                        title=clue.title,
                    )
                )
            scenario_scene = next(
                (
                    scene
                    for scene in session.scenario.scenes
                    if scene.scene_id == session.current_scene.scene_id
                ),
                None,
            )
            if scenario_scene is None or clue.clue_id not in scenario_scene.linked_clue_ids:
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_wrong_scene",
                        effective_language,
                    )
                )

            roll = receipt_payload.get("roll") or {}
            effective_roll_total = int(
                receipt_payload.get("effective_roll_total")
                or roll.get("total")
                or 0
            )
            effective_outcome = str(
                receipt_payload.get("effective_outcome")
                or roll.get("outcome")
                or ""
            )
            target_value = int(receipt_payload.get("target_value") or 0)
            if (
                not check_label
                or not 1 <= effective_roll_total <= 100
                or target_value <= 0
                or not effective_outcome
            ):
                raise ValueError(
                    self._message(
                        "keeper_clue_discovery_receipt_invalid",
                        effective_language,
                    )
                )
            combined_skill_context: dict[str, Any] = {}
            if check_kind == DiceCheckKind.COMBINED_SKILL.value:
                resolution_mode = str(
                    receipt_payload.get("resolution_mode") or ""
                )
                skill_results = receipt_payload.get("skill_results")
                if (
                    receipt_payload.get("combined_skill_check") is not True
                    or resolution_mode
                    not in {
                        CombinedSkillCheckResolutionMode.ANY_SUCCESS.value,
                        CombinedSkillCheckResolutionMode.ALL_SUCCEED.value,
                    }
                    or not isinstance(skill_results, list)
                    or not 2 <= len(skill_results) <= 4
                    or any(
                        not isinstance(result, dict)
                        or not str(result.get("skill_name") or "").strip()
                        or int(result.get("skill_value") or 0) <= 0
                        or not str(result.get("outcome") or "").strip()
                        for result in skill_results
                    )
                ):
                    raise ValueError(
                        self._message(
                            "keeper_clue_discovery_receipt_invalid",
                            effective_language,
                        )
                    )
                combined_skill_context = {
                    "combined_skill_check": True,
                    "resolution_mode": resolution_mode,
                    "skill_results": skill_results,
                    "single_roll_reused": True,
                    "roll_count": 1,
                }
            success = bool(receipt_payload.get("success"))
            fail_forward_supported = bool(
                clue.fail_forward_text or clue.alternate_paths
            )
            if not clue_discovery_outcome_allowed(
                outcome=request.outcome,
                core_clue=clue.core_clue_flag,
                check_succeeded=success,
                fail_forward_supported=fail_forward_supported,
            ):
                message_key = (
                    "keeper_clue_discovery_core_fail_forward_required"
                    if (
                        request.outcome
                        == ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION
                        and clue.core_clue_flag
                        and not success
                    )
                    else "keeper_clue_discovery_partial_unsupported"
                )
                raise ValueError(self._message(message_key, effective_language))

            participant = self._get_participant(
                session,
                source_action.actor_id,
                language=effective_language,
            )
            discovered_via = (
                f"keeper_clue_discovery:{source_action.action_id}:{check_label}"
            )
            clue_effects: list[ClueStateEffect] = []
            if request.outcome == ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY:
                clue_effects.append(
                    ClueStateEffect(
                        clue_id=clue.clue_id,
                        status=ClueProgressState.SHARED_WITH_PARTY,
                        add_discovered_by=[source_action.actor_id],
                        discovered_via=discovered_via,
                        share_with_party=True,
                    )
                )
            elif request.outcome == ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR:
                clue_effects.append(
                    ClueStateEffect(
                        clue_id=clue.clue_id,
                        status=ClueProgressState.PRIVATE_TO_ACTOR,
                        add_discovered_by=[source_action.actor_id],
                        add_owner_actor_ids=[source_action.actor_id],
                        private_to_actor_ids=[source_action.actor_id],
                        discovered_via=discovered_via,
                    )
                )
            elif request.outcome == ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD:
                clue_effects.append(
                    ClueStateEffect(
                        clue_id=clue.clue_id,
                        status=ClueProgressState.PARTIALLY_UNDERSTOOD,
                        visibility_scope=VisibilityScope.KP_ONLY,
                        discovered_via=discovered_via,
                        activate_fail_forward=True,
                    )
                )

            current_time = datetime.now(timezone.utc)
            event_text = (
                f"{participant.display_name} 的调查由 Keeper 裁定："
                f"{request.result_narration}"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"The Keeper resolved {participant.display_name}'s investigation: "
                    f"{request.result_narration}"
                )
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.KP_ONLY,
                visible_to=[],
                text=event_text,
                structured_action={
                    "type": KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
                    "control_type": "resolve_clue_discovery",
                    "resolves_player_actions": True,
                    "source_player_action_ids": [source_action.action_id],
                    "rule_check_receipt_action_id": receipt.action_id,
                    "source_actor_id": source_action.actor_id,
                    "clue_id": clue.clue_id,
                    "clue_title": clue.title,
                    "core_clue_flag": clue.core_clue_flag,
                    "check_kind": check_kind,
                    "check_label": check_label,
                    "target_value": target_value,
                    "effective_roll_total": effective_roll_total,
                    "effective_outcome": effective_outcome,
                    "success": success,
                    **combined_skill_context,
                    "outcome": request.outcome.value,
                    "result_narration": request.result_narration,
                    "keeper_decided": True,
                    "automatic_clue_outcome_applied": False,
                    "core_clue_fail_forward_applied": (
                        request.outcome
                        == ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD
                    ),
                    "scene_transition_requested": False,
                    "world_time_advanced": False,
                    "rule_references": [
                        COC7_CLUE_DISCOVERY_RULE_REFERENCE,
                        COC7_CLUE_DISCOVERY_SHEET_REFERENCE,
                        CLUE_DISCOVERY_HOUSE_RULE_REFERENCE,
                    ],
                },
                effects=ActionEffects(clue_state_effects=clue_effects),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "Keeper explicitly interpreted the final deterministic check and "
                    "confirmed the visible investigation result. No automatic clue "
                    "outcome or AI draft was applied."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            private_result = (
                request.outcome
                == ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR
            )
            authoritative_event.visibility_scope = (
                VisibilityScope.INVESTIGATOR_PRIVATE
                if private_result
                else VisibilityScope.PUBLIC
            )
            authoritative_event.visible_to = (
                [source_action.actor_id] if private_result else []
            )
            authoritative_event.text = event_text
            visible_payload: dict[str, Any] = {
                "type": KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
                "control_type": "resolve_clue_discovery",
                "resolves_player_actions": True,
                "source_player_action_ids": [source_action.action_id],
                "source_actor_id": source_action.actor_id,
                "source_actor_name": participant.display_name,
                "rule_check_receipt_action_id": receipt.action_id,
                "check_kind": check_kind,
                "check_label": check_label,
                "target_value": target_value,
                "effective_roll_total": effective_roll_total,
                "effective_outcome": effective_outcome,
                "success": success,
                **combined_skill_context,
                "outcome": request.outcome.value,
                "result_narration": request.result_narration,
                "keeper_decided": True,
                "automatic_clue_outcome_applied": False,
                "fail_forward_applied": (
                    request.outcome
                    == ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD
                ),
            }
            if request.outcome in {
                ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY,
                ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR,
            }:
                visible_payload.update(
                    {
                        "clue_id": clue.clue_id,
                        "clue_title": clue.title,
                    }
                )
            authoritative_event.structured_payload = visible_payload
            updated_clue = self._find_clue(
                session,
                clue_id=clue.clue_id,
                clue_title=None,
            )
            if updated_clue is None:
                raise RuntimeError("clue discovery resolution lost its target clue")
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=clue.clue_id,
                current_time=current_time,
                details={
                    "control_type": "resolve_clue_discovery",
                    "source_actor_id": source_action.actor_id,
                    "source_player_action_id": source_action.action_id,
                    "rule_check_receipt_action_id": receipt.action_id,
                    "check_kind": check_kind,
                    "check_label": check_label,
                    "outcome": request.outcome.value,
                    "clue_status": updated_clue.status.value,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_clue_discovery_resolved",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "clue_not_found",
                effective_language,
                clue_ref=clue_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_clue_discovery_not_found",
                    message=message,
                    scope="keeper_clue_discovery_target",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_clue_discovery_conflict",
                    message=message,
                    scope="keeper_clue_discovery_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_clue_discovery_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_clue_discovery_invalid",
                    message=message,
                    scope="keeper_clue_discovery_request",
                    **error_context,
                )
            ) from exc
        return KeeperClueDiscoveryResolutionResponse(
            message=self._message(
                "keeper_clue_discovery_recorded",
                effective_language,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            clue_id=clue.clue_id,
            clue_title=clue.title,
            source_actor_id=source_action.actor_id,
            source_actor_name=participant.display_name,
            check_kind=check_kind,
            check_label=check_label,
            effective_roll_total=effective_roll_total,
            effective_outcome=effective_outcome,
            success=success,
            outcome=request.outcome,
            clue_state=updated_clue.model_copy(deep=True),
            authoritative_event=authoritative_event,
        )

    @staticmethod
    def _build_keeper_character_state_snapshot(
        *,
        participant: SessionParticipant,
        character_state: SessionCharacterState,
    ) -> KeeperCharacterStateSnapshot:
        return KeeperCharacterStateSnapshot(
            actor_id=participant.actor_id,
            display_name=participant.display_name,
            current_hit_points=character_state.current_hit_points,
            max_hit_points=participant.character.max_hit_points,
            current_magic_points=character_state.current_magic_points,
            max_magic_points=participant.character.max_magic_points,
            current_sanity=character_state.current_sanity,
            maximum_sanity=max(
                0,
                99 - cthulhu_mythos_skill_value(participant.character.skills),
            ),
            current_luck=character_state.current_luck,
            status_effects=list(character_state.status_effects),
            temporary_conditions=list(character_state.temporary_conditions),
        )

    @staticmethod
    def _build_keeper_character_state_adjustment_effects(
        *,
        actor_id: str,
        plan: CharacterStateAdjustmentPlan,
    ) -> ActionEffects:
        effects = ActionEffects()
        if any(
            value is not None
            for value in (
                plan.current_hit_points,
                plan.current_magic_points,
                plan.current_sanity,
                plan.current_luck,
            )
        ):
            effects.character_stat_effects.append(
                CharacterStatEffect(
                    actor_id=actor_id,
                    current_hit_points=plan.current_hit_points,
                    current_magic_points=plan.current_magic_points,
                    current_sanity=plan.current_sanity,
                    current_luck=plan.current_luck,
                )
            )
        if any(
            (
                plan.add_status_effect,
                plan.remove_status_effect,
                plan.add_temporary_condition,
                plan.remove_temporary_condition,
            )
        ):
            effects.status_effects.append(
                StatusEffect(
                    actor_id=actor_id,
                    add_status_effects=(
                        [plan.add_status_effect]
                        if plan.add_status_effect is not None
                        else []
                    ),
                    remove_status_effects=(
                        [plan.remove_status_effect]
                        if plan.remove_status_effect is not None
                        else []
                    ),
                    add_temporary_conditions=(
                        [plan.add_temporary_condition]
                        if plan.add_temporary_condition is not None
                        else []
                    ),
                    remove_temporary_conditions=(
                        [plan.remove_temporary_condition]
                        if plan.remove_temporary_condition is not None
                        else []
                    ),
                )
            )
        return effects

    @staticmethod
    def _describe_keeper_character_state_adjustment(
        *,
        before: KeeperCharacterStateSnapshot,
        plan: CharacterStateAdjustmentPlan,
        language: LanguagePreference,
    ) -> str:
        parts: list[str] = []
        if plan.current_hit_points is not None:
            parts.append(f"HP {before.current_hit_points}→{plan.current_hit_points}")
        if plan.current_magic_points is not None:
            parts.append(
                f"MP {before.current_magic_points}→{plan.current_magic_points}"
            )
        if plan.current_sanity is not None:
            parts.append(f"SAN {before.current_sanity}→{plan.current_sanity}")
        if plan.current_luck is not None:
            parts.append(f"Luck {before.current_luck}→{plan.current_luck}")
        status_label = "状态" if language == LanguagePreference.ZH_CN else "status"
        temporary_label = (
            "临时状态"
            if language == LanguagePreference.ZH_CN
            else "temporary condition"
        )
        if plan.add_status_effect is not None:
            parts.append(f"{status_label} +{plan.add_status_effect}")
        if plan.remove_status_effect is not None:
            parts.append(f"{status_label} -{plan.remove_status_effect}")
        if plan.add_temporary_condition is not None:
            parts.append(f"{temporary_label} +{plan.add_temporary_condition}")
        if plan.remove_temporary_condition is not None:
            parts.append(f"{temporary_label} -{plan.remove_temporary_condition}")
        separator = "；" if language == LanguagePreference.ZH_CN else "; "
        return separator.join(parts)

    def adjust_keeper_character_state(
        self,
        session_id: str,
        target_actor_id: str,
        request: KeeperCharacterStateAdjustmentRequest,
    ) -> KeeperCharacterStateAdjustmentResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context.update(
            {
                "target_actor_id": target_actor_id,
                "expected_state_version": request.expected_state_version,
            }
        )
        try:
            if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                raise ValueError(
                    self._message(
                        "keeper_character_state_session_unavailable",
                        effective_language,
                    )
                )
            if not request.adjustment_confirmed:
                raise ValueError(
                    self._message(
                        "keeper_character_state_unconfirmed",
                        effective_language,
                    )
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            participant = next(
                (
                    item
                    for item in session.participants
                    if item.actor_id == target_actor_id
                ),
                None,
            )
            if participant is None:
                raise LookupError(
                    self._message(
                        "keeper_character_state_target_not_found",
                        effective_language,
                        actor_id=target_actor_id,
                    )
                )
            if participant.kind != ParticipantKind.HUMAN:
                raise ValueError(
                    self._message(
                        "keeper_character_state_human_target_required",
                        effective_language,
                    )
                )

            current_time = datetime.now(timezone.utc)
            character_state = self._ensure_character_state(
                session,
                actor_id=target_actor_id,
                current_time=current_time,
                language=effective_language,
            )
            before = self._build_keeper_character_state_snapshot(
                participant=participant,
                character_state=character_state,
            )
            try:
                plan = plan_character_state_adjustment(
                    current_hit_points=before.current_hit_points,
                    max_hit_points=before.max_hit_points,
                    current_magic_points=before.current_magic_points,
                    max_magic_points=before.max_magic_points,
                    current_sanity=before.current_sanity,
                    maximum_sanity=before.maximum_sanity,
                    current_luck=before.current_luck,
                    status_effects=before.status_effects,
                    temporary_conditions=before.temporary_conditions,
                    target_hit_points=request.target_hit_points,
                    target_magic_points=request.target_magic_points,
                    target_sanity=request.target_sanity,
                    target_luck=request.target_luck,
                    add_status_effect=request.add_status_effect,
                    remove_status_effect=request.remove_status_effect,
                    add_temporary_condition=request.add_temporary_condition,
                    remove_temporary_condition=request.remove_temporary_condition,
                    hp_change_blocked_by_pending_damage=any(
                        state.pending_damage_context is not None
                        and state.pending_damage_context.target_actor_id
                        == target_actor_id
                        for state in session.character_states.values()
                    ),
                    hp_change_blocked_by_wound_workflow=any(
                        bool(getattr(character_state, field_name))
                        for field_name in MANAGED_WOUND_STATE_FIELDS
                    ),
                    san_change_blocked_by_pending_check=bool(
                        pending_san_check_prompts(
                            session.authoritative_actions,
                            target_actor_id=target_actor_id,
                        )
                    ),
                )
            except CharacterStateAdjustmentValidationError as exc:
                message_context = dict(exc.context)
                if exc.code == "unchanged":
                    message_context["name"] = participant.display_name
                raise ValueError(
                    self._message(
                        f"keeper_character_state_{exc.code}",
                        effective_language,
                        **message_context,
                    )
                ) from exc

            changed_fields = list(plan.changed_fields)
            effects = self._build_keeper_character_state_adjustment_effects(
                actor_id=target_actor_id,
                plan=plan,
            )

            event_text = self._message(
                "keeper_character_state_event",
                effective_language,
                name=participant.display_name,
                summary=self._describe_keeper_character_state_adjustment(
                    before=before,
                    plan=plan,
                    language=effective_language,
                ),
                reason=request.reason,
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE,
                visible_to=[target_actor_id],
                text=event_text,
                structured_action={
                    "type": KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE,
                    "control_type": "adjust_character_state",
                    "target_actor_id": target_actor_id,
                    "target_display_name": participant.display_name,
                    "reason": request.reason,
                    "changed_fields": list(changed_fields),
                    "before": before.model_dump(mode="json"),
                    "after": None,
                    "manual_operator_confirmed": True,
                    "rules_reference": COC7_CHARACTER_STATE_RULE_REFERENCE,
                    "character_sheet_reference": COC7_CHARACTER_STATE_SHEET_REFERENCE,
                    "house_rule_reference": (
                        CHARACTER_STATE_ADJUSTMENT_HOUSE_RULE_REFERENCE
                    ),
                },
                effects=effects,
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "The Keeper explicitly confirmed a target-private character-state "
                    "correction; no AI draft or automatic ruling was used."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            after = self._build_keeper_character_state_snapshot(
                participant=participant,
                character_state=character_state,
            )
            after_payload = after.model_dump(mode="json")
            authoritative_action.structured_action["after"] = after_payload
            authoritative_event.structured_payload["after"] = after_payload
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=target_actor_id,
                current_time=current_time,
                details={
                    "control_type": "adjust_character_state",
                    "target_actor_id": target_actor_id,
                    "changed_fields": list(changed_fields),
                    "before": before.model_dump(mode="json"),
                    "after": after_payload,
                    "reason": request.reason,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_character_state_adjusted",
                language=effective_language,
            )
        except LookupError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message(
                    "keeper_character_state_target_not_found",
                    effective_language,
                    actor_id=target_actor_id,
                )
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_character_state_target_not_found",
                    message=message,
                    scope="keeper_character_state_target",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message("state_conflict", effective_language)
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_character_state_conflict",
                    message=message,
                    scope="keeper_character_state_version",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message(
                    "keeper_character_state_invalid",
                    effective_language,
                )
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_character_state_invalid",
                    message=message,
                    scope="keeper_character_state_request",
                    **error_context,
                )
            ) from exc
        return KeeperCharacterStateAdjustmentResponse(
            message=self._message(
                "keeper_character_state_recorded",
                effective_language,
                name=participant.display_name,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_actor_id=target_actor_id,
            target_display_name=participant.display_name,
            changed_fields=changed_fields,
            before=before,
            after=after,
            authoritative_event=authoritative_event,
        )

    @staticmethod
    def _build_keeper_inventory_snapshot(
        *,
        participant: SessionParticipant,
        character_state: SessionCharacterState,
    ) -> KeeperInventorySnapshot:
        return KeeperInventorySnapshot(
            actor_id=participant.actor_id,
            display_name=participant.display_name,
            inventory=list(character_state.inventory),
        )

    @staticmethod
    def _build_keeper_inventory_adjustment_effects(
        *,
        primary_actor_id: str,
        plan: InventoryAdjustmentPlan,
    ) -> ActionEffects:
        effects = [
            InventoryEffect(
                actor_id=primary_actor_id,
                add_items=list(plan.primary_add_items),
                remove_items=list(plan.primary_remove_items),
            )
        ]
        if plan.destination_actor_id is not None:
            effects.append(
                InventoryEffect(
                    actor_id=plan.destination_actor_id,
                    add_items=list(plan.destination_add_items),
                )
            )
        return ActionEffects(inventory_effects=effects)

    def adjust_keeper_inventory(
        self,
        session_id: str,
        primary_actor_id: str,
        request: KeeperInventoryAdjustmentRequest,
    ) -> KeeperInventoryAdjustmentResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context.update(
            {
                "primary_actor_id": primary_actor_id,
                "destination_actor_id": request.destination_actor_id,
                "operation": request.operation.value,
                "expected_state_version": request.expected_state_version,
            }
        )
        try:
            if not request.adjustment_confirmed:
                raise ValueError(
                    self._message(
                        "keeper_inventory_unconfirmed",
                        effective_language,
                    )
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            primary_participant = self._find_participant(session, primary_actor_id)
            if primary_participant is None:
                raise LookupError(
                    self._message(
                        "keeper_inventory_actor_not_found",
                        effective_language,
                        actor_id=primary_actor_id,
                    )
                )
            if primary_participant.kind != ParticipantKind.HUMAN:
                raise ValueError(
                    self._message(
                        "keeper_inventory_human_target_required",
                        effective_language,
                    )
                )

            current_time = datetime.now(timezone.utc)
            primary_state = self._ensure_character_state(
                session,
                actor_id=primary_actor_id,
                current_time=current_time,
                language=effective_language,
            )
            primary_before = self._build_keeper_inventory_snapshot(
                participant=primary_participant,
                character_state=primary_state,
            )
            destination_participant: SessionParticipant | None = None
            destination_state: SessionCharacterState | None = None
            destination_before: KeeperInventorySnapshot | None = None
            if request.destination_actor_id is not None:
                destination_participant = self._find_participant(
                    session,
                    request.destination_actor_id,
                )
                if destination_participant is None:
                    raise LookupError(
                        self._message(
                            "keeper_inventory_actor_not_found",
                            effective_language,
                            actor_id=request.destination_actor_id,
                        )
                    )
                if destination_participant.kind != ParticipantKind.HUMAN:
                    raise ValueError(
                        self._message(
                            "keeper_inventory_human_destination_required",
                            effective_language,
                        )
                    )
                destination_state = self._ensure_character_state(
                    session,
                    actor_id=destination_participant.actor_id,
                    current_time=current_time,
                    language=effective_language,
                )
                destination_before = self._build_keeper_inventory_snapshot(
                    participant=destination_participant,
                    character_state=destination_state,
                )

            try:
                plan = plan_inventory_adjustment(
                    operation=request.operation,
                    item_name=request.item_name,
                    primary_actor_id=primary_actor_id,
                    primary_inventory=primary_before.inventory,
                    destination_actor_id=request.destination_actor_id,
                    destination_inventory=(
                        destination_before.inventory
                        if destination_before is not None
                        else None
                    ),
                )
            except InventoryAdjustmentValidationError as exc:
                raise ValueError(
                    self._message(
                        f"keeper_inventory_{exc.code}",
                        effective_language,
                        **exc.context,
                    )
                ) from exc

            if plan.operation == InventoryAdjustmentOperation.ADD:
                event_text = self._message(
                    "keeper_inventory_event_add",
                    effective_language,
                    name=primary_participant.display_name,
                    item_name=plan.item_name,
                    reason=request.reason,
                )
            elif plan.operation == InventoryAdjustmentOperation.REMOVE:
                event_text = self._message(
                    "keeper_inventory_event_remove",
                    effective_language,
                    name=primary_participant.display_name,
                    item_name=plan.item_name,
                    reason=request.reason,
                )
            else:
                if destination_participant is None:
                    raise RuntimeError("validated transfer has no destination participant")
                event_text = self._message(
                    "keeper_inventory_event_transfer",
                    effective_language,
                    source_name=primary_participant.display_name,
                    destination_name=destination_participant.display_name,
                    item_name=plan.item_name,
                    reason=request.reason,
                )

            affected_actor_ids = [primary_actor_id]
            if plan.destination_actor_id is not None:
                affected_actor_ids.append(plan.destination_actor_id)
            visibility_scope = (
                VisibilityScope.SHARED_SUBSET
                if len(affected_actor_ids) == 2
                else VisibilityScope.INVESTIGATOR_PRIVATE
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=visibility_scope,
                visible_to=affected_actor_ids,
                text=event_text,
                structured_action={
                    "type": KEEPER_INVENTORY_ADJUSTMENT_ACTION_TYPE,
                    "control_type": "adjust_inventory",
                    "operation": plan.operation.value,
                    "item_name": plan.item_name,
                    "primary_actor_id": primary_actor_id,
                    "primary_display_name": primary_participant.display_name,
                    "destination_actor_id": plan.destination_actor_id,
                    "destination_display_name": (
                        destination_participant.display_name
                        if destination_participant is not None
                        else None
                    ),
                    "affected_actor_ids": list(affected_actor_ids),
                    "reason": request.reason,
                    "manual_operator_confirmed": True,
                    "character_sheet_reference": COC7_INVENTORY_SHEET_REFERENCE,
                    "house_rule_reference": (
                        INVENTORY_ADJUSTMENT_HOUSE_RULE_REFERENCE
                    ),
                },
                effects=self._build_keeper_inventory_adjustment_effects(
                    primary_actor_id=primary_actor_id,
                    plan=plan,
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "The Keeper explicitly confirmed a private inventory custody "
                    "change; no AI draft or automatic purchase was used."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            primary_after = self._build_keeper_inventory_snapshot(
                participant=primary_participant,
                character_state=primary_state,
            )
            destination_after = (
                self._build_keeper_inventory_snapshot(
                    participant=destination_participant,
                    character_state=destination_state,
                )
                if destination_participant is not None
                and destination_state is not None
                else None
            )
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=primary_actor_id,
                current_time=current_time,
                details={
                    "control_type": "adjust_inventory",
                    "operation": plan.operation.value,
                    "item_name": plan.item_name,
                    "affected_actor_ids": list(affected_actor_ids),
                    "primary_before": primary_before.model_dump(mode="json"),
                    "primary_after": primary_after.model_dump(mode="json"),
                    "destination_before": (
                        destination_before.model_dump(mode="json")
                        if destination_before is not None
                        else None
                    ),
                    "destination_after": (
                        destination_after.model_dump(mode="json")
                        if destination_after is not None
                        else None
                    ),
                    "reason": request.reason,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_inventory_adjusted",
                language=effective_language,
            )
        except LookupError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message(
                    "keeper_inventory_actor_not_found",
                    effective_language,
                    actor_id=primary_actor_id,
                )
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_inventory_actor_not_found",
                    message=message,
                    scope="keeper_inventory_actor",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message("state_conflict", effective_language)
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_inventory_conflict",
                    message=message,
                    scope="keeper_inventory_version",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = (
                exc.args[0]
                if exc.args and isinstance(exc.args[0], str)
                else self._message("keeper_inventory_invalid", effective_language)
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_inventory_invalid",
                    message=message,
                    scope="keeper_inventory_request",
                    **error_context,
                )
            ) from exc
        return KeeperInventoryAdjustmentResponse(
            message=self._message(
                "keeper_inventory_recorded",
                effective_language,
                item_name=plan.item_name,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            operation=plan.operation,
            item_name=plan.item_name,
            affected_actor_ids=affected_actor_ids,
            primary_before=primary_before,
            primary_after=primary_after,
            destination_before=destination_before,
            destination_after=destination_after,
            authoritative_event=authoritative_event,
        )

    def update_keeper_npc_state(
        self,
        session_id: str,
        npc_id: str,
        request: KeeperNpcStateRequest,
    ) -> KeeperNpcStateResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["npc_id"] = npc_id
        error_context["expected_state_version"] = request.expected_state_version
        try:
            if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                raise ValueError(
                    self._message("keeper_npc_state_session_unavailable", effective_language)
                )
            if not request.update_confirmed:
                raise ValueError(
                    self._message("keeper_npc_state_unconfirmed", effective_language)
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            npc = next(
                (item for item in session.scenario.npcs if item.npc_id == npc_id),
                None,
            )
            if npc is None:
                raise LookupError(
                    self._message("keeper_npc_state_not_found", effective_language, npc_id=npc_id)
                )

            current_time = datetime.now(timezone.utc)
            self._ensure_session_canonical_state(session, current_time=current_time)
            npc_runtime = session.canonical_state.npc_runtime.get(npc_id)
            if npc_runtime is None:
                raise LookupError(
                    self._message("keeper_npc_state_not_found", effective_language, npc_id=npc_id)
                )
            if npc_runtime.known_to_investigators and not request.known_to_investigators:
                raise ValueError(
                    self._message("keeper_npc_state_visibility_cannot_revoke", effective_language)
                )
            unchanged = (
                npc_runtime.stance == request.stance
                and npc_runtime.known_to_investigators
                == request.known_to_investigators
                and npc_runtime.present_in_scene == request.present_in_current_scene
                and (
                    not request.present_in_current_scene
                    or npc_runtime.active_scene_id == session.current_scene.scene_id
                )
            )
            if unchanged:
                raise ValueError(
                    self._message("keeper_npc_state_unchanged", effective_language, name=npc.name)
                )

            event_text = self._message(
                "keeper_npc_state_recorded",
                effective_language,
                name=npc.name,
                stance=request.stance,
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.KP_ONLY,
                visible_to=[],
                text=event_text,
                structured_action={
                    "type": "keeper_supervised_npc_state_update",
                    "control_type": "update_npc_state",
                    "npc_id": npc.npc_id,
                    "npc_name": npc.name,
                    "stance": request.stance,
                    "known_to_investigators": request.known_to_investigators,
                    "present_in_current_scene": request.present_in_current_scene,
                    "public_note": request.public_note,
                },
                effects=ActionEffects(
                    npc_state_effects=[
                        NpcStateEffect(
                            npc_id=npc.npc_id,
                            stance=request.stance,
                            known_to_investigators=request.known_to_investigators,
                            present_in_current_scene=request.present_in_current_scene,
                        )
                    ]
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "Keeper explicitly confirmed this NPC runtime state; "
                    "no AI draft or automatic social-rule outcome was used."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            updated_runtime = session.canonical_state.npc_runtime[npc.npc_id]
            if request.known_to_investigators:
                authoritative_event.visibility_scope = VisibilityScope.PUBLIC
                authoritative_event.visible_to = []
                authoritative_event.text = self._message(
                    "keeper_npc_state_public_event",
                    effective_language,
                    name=npc.name,
                    note=request.public_note,
                )
                authoritative_event.structured_payload = {
                    "control_type": "update_npc_state",
                    "npc_id": npc.npc_id,
                    "npc_name": npc.name,
                    "npc_role": npc.role,
                    "stance": updated_runtime.stance,
                    "known_to_investigators": True,
                    "present_in_current_scene": updated_runtime.present_in_scene,
                    "active_scene_id": updated_runtime.active_scene_id,
                    "public_note": request.public_note,
                }
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=npc.npc_id,
                current_time=current_time,
                details={
                    "control_type": "update_npc_state",
                    "npc_id": npc.npc_id,
                    "stance": updated_runtime.stance,
                    "known_to_investigators": updated_runtime.known_to_investigators,
                    "present_in_scene": updated_runtime.present_in_scene,
                    "active_scene_id": updated_runtime.active_scene_id,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_npc_state_updated",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_npc_state_not_found",
                effective_language,
                npc_id=npc_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_npc_state_not_found",
                    message=message,
                    scope="keeper_npc_state_target",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_npc_state_conflict",
                    message=message,
                    scope="keeper_npc_state_version",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_npc_state_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_npc_state_invalid",
                    message=message,
                    scope="keeper_npc_state_request",
                    **error_context,
                )
            ) from exc
        return KeeperNpcStateResponse(
            message=self._message(
                "keeper_npc_state_recorded",
                effective_language,
                name=npc.name,
                stance=updated_runtime.stance,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            npc_id=npc.npc_id,
            npc_name=npc.name,
            npc_state=updated_runtime.model_copy(deep=True),
            authoritative_event=authoritative_event,
        )

    def resolve_keeper_npc_social_interaction(
        self,
        session_id: str,
        npc_id: str,
        request: KeeperNpcSocialResolutionRequest,
    ) -> KeeperNpcSocialResolutionResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context.update(
            {
                "npc_id": npc_id,
                "source_player_action_id": request.source_player_action_id,
                "rule_check_receipt_action_id": request.rule_check_receipt_action_id,
                "expected_state_version": request.expected_state_version,
            }
        )
        try:
            if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                raise ValueError(
                    self._message("keeper_npc_social_session_unavailable", effective_language)
                )
            if not request.resolution_confirmed:
                raise ValueError(
                    self._message("keeper_npc_social_unconfirmed", effective_language)
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            if any(
                action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
                and action.structured_action.get("type")
                == KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE
                and request.source_player_action_id
                in {
                    str(value)
                    for value in action.structured_action.get(
                        "source_player_action_ids",
                        [],
                    )
                }
                for action in session.authoritative_actions
            ):
                raise ConflictError(
                    self._message("keeper_npc_social_already_resolved", effective_language)
                )

            turn_batch = inspect_player_turn(session)
            source_action = next(
                (
                    action
                    for action in turn_batch.source_actions
                    if action.action_id == request.source_player_action_id
                ),
                None,
            )
            if source_action is None:
                raise ValueError(
                    self._message("keeper_npc_social_source_not_pending", effective_language)
                )
            if source_action.visibility_scope != VisibilityScope.PUBLIC:
                raise ValueError(
                    self._message("keeper_npc_social_source_not_public", effective_language)
                )
            if request.source_player_action_id in set(
                turn_batch.pending_draft_source_ids
            ):
                raise ConflictError(
                    self._message("keeper_npc_social_draft_pending", effective_language)
                )
            receipt = next(
                (
                    action
                    for action in turn_batch.rule_check_receipts
                    if action.action_id == request.rule_check_receipt_action_id
                    and str(
                        action.structured_action.get("source_player_action_id") or ""
                    )
                    == request.source_player_action_id
                ),
                None,
            )
            if receipt is None:
                raise ValueError(
                    self._message("keeper_npc_social_receipt_not_current", effective_language)
                )
            receipt_payload = receipt.structured_action
            if receipt_payload.get("check_kind") != "skill":
                raise ValueError(
                    self._message("keeper_npc_social_skill_required", effective_language)
                )
            check_label = str(receipt_payload.get("check_label") or "").strip()
            check_mode = classify_npc_social_skill(check_label)
            if check_mode is None:
                raise ValueError(
                    self._message(
                        "keeper_npc_social_skill_not_supported",
                        effective_language,
                        skill_name=check_label,
                    )
                )
            base_receipt_action_id = str(
                receipt_payload.get("rule_check_receipt_action_id")
                or receipt.action_id
            )
            if self._rule_check_receipt_has_open_push_workflow(
                session,
                base_receipt_action_id=base_receipt_action_id,
            ):
                raise ConflictError(
                    self._message("keeper_npc_social_push_pending", effective_language)
                )
            if not npc_social_outcome_allowed(mode=check_mode, outcome=request.outcome):
                raise ValueError(
                    self._message("keeper_npc_social_outcome_invalid", effective_language)
                )

            npc = next(
                (item for item in session.scenario.npcs if item.npc_id == npc_id),
                None,
            )
            if npc is None:
                raise LookupError(
                    self._message("keeper_npc_state_not_found", effective_language, npc_id=npc_id)
                )
            current_time = datetime.now(timezone.utc)
            self._ensure_session_canonical_state(session, current_time=current_time)
            npc_runtime = session.canonical_state.npc_runtime.get(npc_id)
            if npc_runtime is None:
                raise LookupError(
                    self._message("keeper_npc_state_not_found", effective_language, npc_id=npc_id)
                )
            if not npc_runtime.known_to_investigators:
                raise ValueError(
                    self._message("keeper_npc_social_npc_hidden", effective_language)
                )
            if (
                not npc_runtime.present_in_scene
                or npc_runtime.active_scene_id != session.current_scene.scene_id
            ):
                raise ValueError(
                    self._message("keeper_npc_social_npc_absent", effective_language)
                )
            if (
                check_mode == NpcSocialCheckMode.INSIGHT
                and request.stance != npc_runtime.stance
            ):
                raise ValueError(
                    self._message("keeper_npc_social_insight_stance_change", effective_language)
                )
            if (
                request.outcome == NpcSocialOutcomeKind.NO_CHANGE
                and request.stance != npc_runtime.stance
            ):
                raise ValueError(
                    self._message("keeper_npc_social_no_change_stance_change", effective_language)
                )

            participant = self._get_participant(
                session,
                source_action.actor_id,
                language=effective_language,
            )
            roll = receipt_payload.get("roll") or {}
            effective_roll_total = int(
                receipt_payload.get("effective_roll_total")
                or roll.get("total")
                or 0
            )
            effective_outcome = str(
                receipt_payload.get("effective_outcome")
                or roll.get("outcome")
                or ""
            )
            if not 1 <= effective_roll_total <= 100 or not effective_outcome:
                raise ValueError(
                    self._message("keeper_npc_social_receipt_invalid", effective_language)
                )
            success = bool(receipt_payload.get("success"))
            previous_stance = npc_runtime.stance
            event_text = (
                f"{participant.display_name} 与 {npc.name} 的互动由 Keeper 裁定："
                f"{request.public_response}"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"The Keeper resolved {participant.display_name}'s interaction with "
                    f"{npc.name}: {request.public_response}"
                )
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.KP_ONLY,
                visible_to=[],
                text=event_text,
                structured_action={
                    "type": KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
                    "control_type": "resolve_npc_social_interaction",
                    "resolves_player_actions": True,
                    "source_player_action_ids": [source_action.action_id],
                    "rule_check_receipt_action_id": receipt.action_id,
                    "source_actor_id": source_action.actor_id,
                    "npc_id": npc.npc_id,
                    "npc_name": npc.name,
                    "check_kind": "skill",
                    "check_label": check_label,
                    "check_mode": check_mode.value,
                    "target_value": int(receipt_payload.get("target_value") or 0),
                    "effective_roll_total": effective_roll_total,
                    "effective_outcome": effective_outcome,
                    "success": success,
                    "outcome": request.outcome.value,
                    "previous_stance": previous_stance,
                    "stance": request.stance,
                    "public_response": request.public_response,
                    "keeper_decided": True,
                    "automatic_social_outcome_applied": False,
                    "clue_visibility_changed": False,
                    "scene_transitioned": False,
                    "world_time_advanced": False,
                    "rule_references": [
                        COC7_NPC_SOCIAL_RULE_REFERENCE,
                        COC7_NPC_SOCIAL_SHEET_REFERENCE,
                        NPC_SOCIAL_HOUSE_RULE_REFERENCE,
                    ],
                },
                effects=ActionEffects(
                    npc_state_effects=[
                        NpcStateEffect(
                            npc_id=npc.npc_id,
                            stance=request.stance,
                            known_to_investigators=True,
                            present_in_current_scene=True,
                        )
                    ]
                ),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "Keeper explicitly interpreted the deterministic check and confirmed "
                    "the public NPC response. No automatic social outcome was applied."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            updated_runtime = session.canonical_state.npc_runtime[npc.npc_id]
            authoritative_event.visibility_scope = VisibilityScope.PUBLIC
            authoritative_event.visible_to = []
            authoritative_event.text = event_text
            authoritative_event.structured_payload = {
                "type": KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
                "control_type": "resolve_npc_social_interaction",
                "resolves_player_actions": True,
                "source_player_action_ids": [source_action.action_id],
                "npc_id": npc.npc_id,
                "npc_name": npc.name,
                "npc_role": npc.role,
                "source_actor_id": source_action.actor_id,
                "source_actor_name": participant.display_name,
                "source_player_action_id": source_action.action_id,
                "rule_check_receipt_action_id": receipt.action_id,
                "check_label": check_label,
                "check_mode": check_mode.value,
                "target_value": int(receipt_payload.get("target_value") or 0),
                "effective_roll_total": effective_roll_total,
                "effective_outcome": effective_outcome,
                "success": success,
                "outcome": request.outcome.value,
                "previous_stance": previous_stance,
                "stance": updated_runtime.stance,
                "public_response": request.public_response,
                "keeper_decided": True,
                "automatic_social_outcome_applied": False,
            }
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=npc.npc_id,
                current_time=current_time,
                details={
                    "control_type": "resolve_npc_social_interaction",
                    "source_actor_id": source_action.actor_id,
                    "source_player_action_id": source_action.action_id,
                    "rule_check_receipt_action_id": receipt.action_id,
                    "check_label": check_label,
                    "check_mode": check_mode.value,
                    "outcome": request.outcome.value,
                    "previous_stance": previous_stance,
                    "stance": updated_runtime.stance,
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_npc_social_resolved",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_npc_state_not_found",
                effective_language,
                npc_id=npc_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_npc_social_not_found",
                    message=message,
                    scope="keeper_npc_social_target",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_npc_social_conflict",
                    message=message,
                    scope="keeper_npc_social_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "keeper_npc_social_invalid",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_npc_social_invalid",
                    message=message,
                    scope="keeper_npc_social_request",
                    **error_context,
                )
            ) from exc
        return KeeperNpcSocialResolutionResponse(
            message=self._message(
                "keeper_npc_social_recorded",
                effective_language,
                name=npc.name,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            npc_id=npc.npc_id,
            npc_name=npc.name,
            source_actor_id=source_action.actor_id,
            source_actor_name=participant.display_name,
            check_label=check_label,
            check_mode=check_mode,
            effective_roll_total=effective_roll_total,
            effective_outcome=effective_outcome,
            success=success,
            outcome=request.outcome,
            npc_state=updated_runtime.model_copy(deep=True),
            authoritative_event=authoritative_event,
        )

    @staticmethod
    def _rule_check_receipt_has_open_push_workflow(
        session: SessionState,
        *,
        base_receipt_action_id: str,
    ) -> bool:
        open_items = (
            *pending_push_check_requests(session.authoritative_actions),
            *pending_push_check_authorizations(session.authoritative_actions),
        )
        return any(
            str(item.structured_action.get("rule_check_receipt_action_id") or "")
            == base_receipt_action_id
            for item in open_items
        )

    def reveal_keeper_scene(
        self,
        session_id: str,
        scene_id: str,
        request: KeeperLiveControlRequest,
    ) -> KeeperLiveControlResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["scene_id"] = scene_id
        try:
            scene = self._find_scenario_scene(
                session.scenario.scenes,
                scene_id=scene_id,
                scene_title=None,
            )
            if scene is None:
                raise LookupError(
                    self._message(
                        "scene_not_found",
                        effective_language,
                        scene_id=scene_id,
                    )
                )
            if scene.revealed:
                raise ValueError(
                    self._message(
                        "scene_already_revealed",
                        effective_language,
                        title=scene.title,
                    )
                )
            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            source_action_id = f"keeper-control-{uuid4().hex}"
            self._reveal_scene_registry_entry(
                session=session,
                scene=scene,
                source_action_id=source_action_id,
                trigger_reason=self._message(
                    "scene_revealed_by_keeper",
                    effective_language,
                ),
                current_time=current_time,
            )
            event_text = self._message(
                "keeper_live_control_scene_revealed",
                effective_language,
                title=scene.title,
            )
            self._append_keeper_live_control_record(
                session=session,
                operator_id=request.operator_id,
                current_time=current_time,
                language=effective_language,
                target_id=scene.scene_id,
                control_type="reveal_scene",
                event_text=event_text,
                details={
                    "scene_id": scene.scene_id,
                    "scene_title": scene.title,
                    "result": "revealed",
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_live_control",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "scene_not_found",
                effective_language,
                scene_id=scene_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_live_control_scene_not_found",
                    message=message,
                    scope="keeper_live_control_scene",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_live_control_state_conflict",
                    message=message,
                    scope="keeper_live_control_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "scene_already_revealed",
                effective_language,
                title=scene_id,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_live_control_invalid",
                    message=message,
                    scope="keeper_live_control_scene",
                    **error_context,
                )
            ) from exc
        return KeeperLiveControlResponse(
            message=self._message(
                "keeper_live_control_scene_revealed",
                effective_language,
                title=scene.title,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_id=scene.scene_id,
            target_type="scene",
        )

    def advance_keeper_beat(
        self,
        session_id: str,
        beat_id: str,
        request: KeeperLiveControlRequest,
    ) -> KeeperLiveControlResponse:
        session, effective_language, error_context = self._load_keeper_live_control_context(
            session_id,
            request,
        )
        error_context["beat_id"] = beat_id
        try:
            current_beat_id = session.progress_state.current_beat
            if current_beat_id is None:
                raise ValueError(
                    self._message("beat_progression_not_available", effective_language)
                )
            current_beat = self._find_beat(session.scenario.beats, current_beat_id)
            target_beat = self._find_beat(session.scenario.beats, beat_id)
            if target_beat.beat_id == current_beat.beat_id:
                raise ValueError(
                    self._message(
                        "beat_already_current",
                        effective_language,
                        title=target_beat.title,
                    )
                )
            next_beat_ids = {
                candidate.beat_id for candidate in self._list_keeper_next_beats(session)
            }
            if target_beat.beat_id not in next_beat_ids:
                raise ValueError(
                    self._message(
                        "keeper_live_control_beat_not_reachable",
                        effective_language,
                        title=target_beat.title,
                    )
                )
            current_time = datetime.now(timezone.utc)
            expected_version = session.state_version
            trigger_action_id = f"keeper-control-{uuid4().hex}"
            if target_beat.beat_id not in session.progress_state.unlocked_beats:
                session.progress_state.unlocked_beats.append(target_beat.beat_id)
            session.progress_state.current_beat = target_beat.beat_id
            self._sync_beat_statuses(session)
            self._register_beat_objective(
                session=session,
                beat=target_beat,
                source_action_id=trigger_action_id,
                trigger_reason=self._message(
                    "beat_reason_keeper_selected_next",
                    effective_language,
                ),
            )
            session.progress_state.transition_history.append(
                self._build_beat_transition_record(
                    beat=target_beat,
                    transition=ScenarioBeatTransitionType.CURRENT,
                    summary=self._message(
                        "beat_current",
                        effective_language,
                        title=target_beat.title,
                    ),
                    trigger_action_id=trigger_action_id,
                    reason=self._message(
                        "beat_reason_keeper_selected_next",
                        effective_language,
                    ),
                    consequence_refs=[
                        f"next_beat:{current_beat.beat_id}->{target_beat.beat_id}"
                    ],
                )
            )
            event_text = self._message(
                "keeper_live_control_beat_advanced",
                effective_language,
                title=target_beat.title,
            )
            self._append_keeper_live_control_record(
                session=session,
                operator_id=request.operator_id,
                current_time=current_time,
                language=effective_language,
                target_id=target_beat.beat_id,
                control_type="advance_beat",
                event_text=event_text,
                details={
                    "source_beat_id": current_beat.beat_id,
                    "source_beat_title": current_beat.title,
                    "target_beat_id": target_beat.beat_id,
                    "target_beat_title": target_beat.title,
                    "result": "current",
                },
            )
            self.canonical_state_service.synchronize_session_state(
                session=session,
                current_time=current_time,
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_live_control",
                language=effective_language,
            )
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "beat_not_found",
                effective_language,
                beat_id=beat_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="keeper_live_control_beat_not_found",
                    message=message,
                    scope="keeper_live_control_beat",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="keeper_live_control_state_conflict",
                    message=message,
                    scope="keeper_live_control_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "beat_progression_not_available",
                effective_language,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="keeper_live_control_invalid",
                    message=message,
                    scope="keeper_live_control_beat",
                    **error_context,
                )
            ) from exc
        return KeeperLiveControlResponse(
            message=self._message(
                "keeper_live_control_beat_advanced",
                effective_language,
                title=target_beat.title,
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_id=target_beat.beat_id,
            target_type="beat",
        )

    def resolve_keeper_scenario(
        self,
        session_id: str,
        request: KeeperScenarioResolutionRequest,
    ) -> KeeperScenarioResolutionResponse:
        session, effective_language, error_context = (
            self._load_keeper_live_control_context(
                session_id,
                request,
                allow_completed=True,
            )
        )
        error_context.update(
            {
                "conclusion_id": request.conclusion_id,
                "expected_state_version": request.expected_state_version,
            }
        )
        try:
            if not request.resolution_confirmed:
                raise ValueError(
                    "Keeper must explicitly confirm the scenario resolution"
                )
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            if session.scenario_resolution is not None:
                raise ConflictError("scenario resolution was already recorded")
            runtime_blockers = collect_scenario_resolution_runtime_blockers(session)
            if runtime_blockers:
                raise ConflictError(
                    "scenario resolution is blocked by unresolved runtime work: "
                    + ", ".join(runtime_blockers)
                )

            conclusion = find_scenario_conclusion(session, request.conclusion_id)
            assessment = assess_scenario_conclusion(session, conclusion)
            if assessment.eligible:
                if request.override_confirmed or request.override_reason is not None:
                    raise ValueError(
                        "eligible scenario resolution cannot use a Keeper override"
                    )
                override_reason = None
            else:
                if not request.override_confirmed or request.override_reason is None:
                    raise ValueError(
                        "ineligible scenario resolution requires explicit Keeper override confirmation and reason"
                    )
                override_reason = request.override_reason

            current_time = datetime.now(timezone.utc)
            resulting_state_version = session.state_version + 1
            resolution = ScenarioResolutionRecord(
                conclusion_id=conclusion.conclusion_id,
                conclusion_title=conclusion.title,
                outcome=conclusion.outcome,
                public_epilogue=request.public_epilogue,
                public_follow_up_hook=conclusion.public_follow_up_hook,
                keeper_note=request.keeper_note,
                eligibility_met=assessment.eligible,
                eligibility_blockers=list(assessment.blocker_codes),
                override_reason=override_reason,
                resolved_by_operator_id=request.operator_id,
                resolved_at=current_time,
                resolved_at_state_version=resulting_state_version,
                house_rule_reference=SCENARIO_RESOLUTION_HOUSE_RULE_REFERENCE,
                development_rule_reference=COC7_DEVELOPMENT_RULE_REFERENCE,
                character_sheet_reference=(
                    COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE
                ),
            )
            event_text = (
                f"本局结局：{conclusion.title}。{request.public_epilogue}"
                if effective_language == LanguagePreference.ZH_CN
                else (
                    f"Scenario conclusion: {conclusion.title}. "
                    f"{request.public_epilogue}"
                )
            )
            authoritative_action = self._build_authoritative_action(
                source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
                actor_id=request.operator_id,
                actor_type=ActorType.KEEPER,
                visibility_scope=VisibilityScope.PUBLIC,
                visible_to=[],
                text=event_text,
                structured_action={
                    "type": KEEPER_SCENARIO_RESOLUTION_ACTION_TYPE,
                    "conclusion_id": conclusion.conclusion_id,
                    "conclusion_title": conclusion.title,
                    "outcome": conclusion.outcome.value,
                    "public_epilogue": request.public_epilogue,
                    "public_follow_up_hook": conclusion.public_follow_up_hook,
                    "keeper_confirmed": True,
                    "keeper_override_used": not assessment.eligible,
                    "house_rule_reference": (
                        SCENARIO_RESOLUTION_HOUSE_RULE_REFERENCE
                    ),
                    "development_rule_reference": (
                        COC7_DEVELOPMENT_RULE_REFERENCE
                    ),
                    "character_sheet_reference": (
                        COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE
                    ),
                },
                effects=ActionEffects(),
                effect_contract_origin=EffectContractOrigin.EXPLICIT,
                rules_grounding=None,
                review_summary=(
                    "The Keeper explicitly confirmed the scenario conclusion; "
                    "no AI output or lifecycle shortcut selected it."
                ),
                language_preference=effective_language,
                created_at=current_time,
            )
            authoritative_event = self._apply_authoritative_action(
                session=session,
                authoritative_action=authoritative_action,
                event_type=EventType.MANUAL_ACTION,
                language=effective_language,
                current_time=current_time,
            )
            session.scenario_resolution = resolution
            session.status = SessionStatus.COMPLETED
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_LIVE_CONTROL,
                actor_id=request.operator_id,
                subject_id=session.session_id,
                current_time=current_time,
                details={
                    "control_type": "scenario_resolution",
                    "conclusion_id": conclusion.conclusion_id,
                    "outcome": conclusion.outcome.value,
                    "eligibility_met": assessment.eligible,
                    "eligibility_blockers": list(assessment.blocker_codes),
                    "override_reason": override_reason,
                    "keeper_note": request.keeper_note,
                    "house_rule_reference": (
                        SCENARIO_RESOLUTION_HOUSE_RULE_REFERENCE
                    ),
                },
            )
            session.state_version = resulting_state_version
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_scenario_resolution",
                language=effective_language,
            )
        except LookupError as exc:
            raise LookupError(
                build_session_action_error_detail(
                    code="scenario_resolution_conclusion_not_found",
                    message=str(exc),
                    scope="scenario_resolution_conclusion",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            raise ConflictError(
                build_session_action_error_detail(
                    code="scenario_resolution_conflict",
                    message=str(exc),
                    scope="scenario_resolution_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            raise ValueError(
                build_session_action_error_detail(
                    code="scenario_resolution_invalid",
                    message=str(exc),
                    scope="scenario_resolution",
                    **error_context,
                )
            ) from exc
        return KeeperScenarioResolutionResponse(
            message=(
                f"Keeper 已确认结局：{resolution.conclusion_title}。"
                if effective_language == LanguagePreference.ZH_CN
                else f"Keeper confirmed conclusion: {resolution.conclusion_title}."
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            resolution=resolution,
            authoritative_event=authoritative_event,
        )

    def update_keeper_session_lifecycle(
        self,
        session_id: str,
        request: UpdateSessionLifecycleRequest,
    ) -> KeeperLiveControlResponse:
        session, effective_language, error_context = self._load_keeper_lifecycle_context(
            session_id,
            request,
        )
        try:
            current_status = session.status
            if (
                session.active_development_phase is not None
                and session.active_development_phase.status == DevelopmentPhaseStatus.OPEN
            ):
                raise ValueError(
                    self._message("development_phase_active", effective_language)
                )
            allowed_transitions = {
                SessionStatus.PLANNED: {SessionStatus.ACTIVE},
                SessionStatus.ACTIVE: {SessionStatus.PAUSED, SessionStatus.COMPLETED},
                SessionStatus.PAUSED: {SessionStatus.ACTIVE, SessionStatus.COMPLETED},
                SessionStatus.COMPLETED: set(),
            }
            if request.target_status not in allowed_transitions.get(current_status, set()):
                raise ValueError(
                    self._message(
                        "session_status_transition_invalid",
                        effective_language,
                        from_status=self._session_status_label(current_status, effective_language),
                        to_status=self._session_status_label(request.target_status, effective_language),
                    )
                )
            if (
                request.target_status == SessionStatus.COMPLETED
                and session.scenario.conclusions
            ):
                raise ValueError(
                    "structured scenario conclusions require Keeper resolution confirmation"
                )
            current_time = datetime.now(timezone.utc)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )
            session.status = request.target_status
            if request.target_status == SessionStatus.COMPLETED:
                session.combat_context = None
                session.chase_context = None
            event_text = self._message(
                "session_status_updated",
                effective_language,
                status=self._session_status_label(request.target_status, effective_language),
            )
            self._append_keeper_live_control_record(
                session=session,
                operator_id=request.operator_id,
                current_time=current_time,
                language=effective_language,
                target_id=session.session_id,
                control_type="session_lifecycle",
                event_text=event_text,
                details={
                    "from_status": current_status.value,
                    "to_status": request.target_status.value,
                    "result": "updated",
                },
            )
            session.state_version += 1
            session.updated_at = current_time
            self._save_session(
                session,
                expected_version=expected_version,
                reason="keeper_live_control",
                language=effective_language,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="session_lifecycle_state_conflict",
                    message=message,
                    scope="session_lifecycle_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_status_transition_invalid",
                effective_language,
                from_status=self._session_status_label(session.status, effective_language),
                to_status=self._session_status_label(request.target_status, effective_language),
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="session_lifecycle_invalid",
                    message=message,
                    scope="session_lifecycle",
                    **error_context,
                )
            ) from exc
        return KeeperLiveControlResponse(
            message=self._message(
                "session_status_updated",
                effective_language,
                status=self._session_status_label(request.target_status, effective_language),
            ),
            session_id=session.session_id,
            state_version=session.state_version,
            language_preference=effective_language,
            target_id=session.session_id,
            target_type="session_status",
        )

    def review_draft_action(
        self,
        session_id: str,
        draft_id: str,
        request: ReviewDraftRequest,
    ) -> ReviewDraftResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="draft_review_session_not_found",
                    message=message,
                    scope="draft_review_session",
                    session_id=session_id,
                    draft_id=draft_id,
                    reviewer_id=request.reviewer_id,
                )
            ) from exc
        try:
            draft_action = self._get_draft_action(session, draft_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "draft_not_found",
                error_language,
                draft_id=draft_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="draft_review_not_found",
                    message=message,
                    scope="draft_review_draft",
                    session_id=session.session_id,
                    draft_id=draft_id,
                    reviewer_id=request.reviewer_id,
                )
            ) from exc
        if draft_action.review_status != ReviewStatus.PENDING:
            raise ValueError(
                build_session_action_error_detail(
                    code="draft_review_invalid",
                    message=self._message("draft_not_pending", error_language, draft_id=draft_id),
                    scope="draft_review_state",
                    session_id=session.session_id,
                    actor_id=draft_action.actor_id,
                    draft_id=draft_id,
                    reviewer_id=request.reviewer_id,
                )
            )

        effective_language = self._resolve_language(
            request.language_preference,
            draft_action.language_preference,
            session.language_preference,
        )
        error_context = {
            "session_id": session.session_id,
            "actor_id": draft_action.actor_id,
            "draft_id": draft_id,
            "reviewer_id": request.reviewer_id,
        }
        try:
            self._authorize_reviewer(
                session,
                draft_action=draft_action,
                reviewer_id=request.reviewer_id,
                language=effective_language,
            )
            current_time = datetime.now(timezone.utc)
            expected_version = self._resolve_mutation_expected_version(
                session,
                request.expected_state_version,
                language=effective_language,
            )

            if request.decision in {
                ReviewDecisionType.APPROVE,
                ReviewDecisionType.EDIT,
                ReviewDecisionType.MANUAL_OVERRIDE,
            }:
                stale_ai_override: dict[str, Any] | None = None
                self._ensure_draft_reviewable(
                    session,
                    draft_action=draft_action,
                    decision=request.decision,
                    language=effective_language,
                )
                if request.decision == ReviewDecisionType.APPROVE:
                    stale_ai_override = self._ensure_ai_provenance_current_for_approve(
                        session=session,
                        draft_action=draft_action,
                        request=request,
                    )
                reviewed_action, authoritative_action = self._finalize_reviewed_action(
                    session=session,
                    draft_action=draft_action,
                    request=request,
                    effective_language=effective_language,
                    current_time=current_time,
                    stale_ai_override=stale_ai_override,
                )
                session.state_version += 1
                session.updated_at = current_time
                self._append_audit_log(
                    session,
                    action=AuditActionType.REVIEW_DECISION,
                    actor_id=request.reviewer_id,
                    subject_id=reviewed_action.review_id,
                    current_time=current_time,
                    details={
                        "draft_id": draft_action.draft_id,
                        "decision": request.decision.value,
                        "review_status": reviewed_action.review_status.value,
                        "learn_from_final": reviewed_action.learn_from_final,
                        "editor_notes": request.editor_notes,
                        "stale_ai_override": stale_ai_override,
                    },
                )
                self._save_session(
                    session,
                    expected_version=expected_version,
                    reason=f"draft_review_{reviewed_action.review_status.value}",
                    language=effective_language,
                )
                return ReviewDraftResponse(
                    message=self._message(
                        "draft_edited"
                        if reviewed_action.review_status == ReviewStatus.EDITED
                        else "draft_approved",
                        effective_language,
                    ),
                    session_id=session.session_id,
                    state_version=session.state_version,
                    language_preference=effective_language,
                    grounding_degraded=self._is_grounding_degraded(
                        session,
                        reviewed_action.rules_grounding,
                    ),
                    reviewed_action=reviewed_action,
                    authoritative_action=authoritative_action,
                )

            if request.decision == ReviewDecisionType.REJECT:
                draft_action.review_status = ReviewStatus.REJECTED
                session.state_version += 1
                session.updated_at = current_time
                self._append_audit_log(
                    session,
                    action=AuditActionType.REVIEW_DECISION,
                    actor_id=request.reviewer_id,
                    subject_id=draft_action.draft_id,
                    current_time=current_time,
                    details={
                        "draft_id": draft_action.draft_id,
                        "decision": request.decision.value,
                        "review_status": ReviewStatus.REJECTED.value,
                        "editor_notes": request.editor_notes,
                    },
                )
                self._save_session(
                    session,
                    expected_version=expected_version,
                    reason="draft_review_rejected",
                    language=effective_language,
                )
                return ReviewDraftResponse(
                    message=self._message("draft_rejected", effective_language),
                    session_id=session.session_id,
                    state_version=session.state_version,
                    language_preference=effective_language,
                    grounding_degraded=self._is_grounding_degraded(
                        session,
                        draft_action.rules_grounding,
                    ),
                )

            if request.decision == ReviewDecisionType.REGENERATE:
                self._ensure_draft_reviewable(
                    session,
                    draft_action=draft_action,
                    decision=request.decision,
                    language=effective_language,
                )
                draft_action.review_status = ReviewStatus.REGENERATED
                regenerated_structured_action = (
                    request.regenerated_structured_action
                    if request.regenerated_structured_action is not None
                    else draft_action.structured_action
                )
                regenerated_effects, regenerated_effect_contract_origin = (
                    self._resolve_action_effect_contract(
                        explicit_effects=request.regenerated_effects,
                        structured_action=regenerated_structured_action,
                        fallback_effects=(
                            None
                            if request.regenerated_structured_action is not None
                            else draft_action.effects
                        ),
                        fallback_effect_contract_origin=(
                            EffectContractOrigin.EXPLICIT
                            if request.regenerated_structured_action is not None
                            else draft_action.effect_contract_origin
                        ),
                    )
                )
                regenerated_rules_grounding = self._ground_rules_for_action(
                    actor_id=draft_action.actor_id,
                    actor_type=draft_action.actor_type,
                    query_text=self._resolve_rules_query_text(
                        (
                            request.regenerated_structured_action or {}
                        ).get("rules_query_text")
                        if request.regenerated_structured_action is not None
                        else draft_action.rules_grounding.query_text
                        if draft_action.rules_grounding is not None
                        else None,
                        request.regenerated_draft_text or draft_action.draft_text,
                        request.regenerated_structured_action
                        if request.regenerated_structured_action is not None
                        else draft_action.structured_action,
                    ),
                    deterministic_resolution_required=(
                        bool(
                            (
                                request.regenerated_structured_action or {}
                            ).get("deterministic_resolution_required")
                        )
                        if request.regenerated_structured_action is not None
                        else (
                            draft_action.rules_grounding.deterministic_resolution_required
                            if draft_action.rules_grounding is not None
                            else False
                        )
                    ),
                )
                self._annotate_grounding_review_summary(
                    session=session,
                    rules_grounding=regenerated_rules_grounding,
                )
                regenerated_draft = self._build_draft_action(
                    session=session,
                    actor_id=draft_action.actor_id,
                    actor_type=draft_action.actor_type,
                    visibility_scope=draft_action.visibility_scope,
                    visible_to=draft_action.visible_to,
                    draft_text=request.regenerated_draft_text or draft_action.draft_text,
                    structured_action=regenerated_structured_action,
                    effects=regenerated_effects,
                    effect_contract_origin=regenerated_effect_contract_origin,
                    rationale_summary=request.editor_notes
                    or self._message("draft_rationale", effective_language),
                    rules_grounding=regenerated_rules_grounding,
                    language=effective_language,
                    behavior_context=(
                        self._get_behavior_context(session, draft_action.actor_id)
                        if draft_action.actor_type == ActorType.INVESTIGATOR
                        else []
                    ),
                    current_time=current_time,
                    supersedes_draft_id=draft_action.draft_id,
                )
                session.draft_actions.append(regenerated_draft)
                session.state_version += 1
                session.updated_at = current_time
                self._append_audit_log(
                    session,
                    action=AuditActionType.REVIEW_DECISION,
                    actor_id=request.reviewer_id,
                    subject_id=draft_action.draft_id,
                    current_time=current_time,
                    details={
                        "decision": request.decision.value,
                        "review_status": ReviewStatus.REGENERATED.value,
                        "replacement_draft_id": regenerated_draft.draft_id,
                    },
                )
                self._append_audit_log(
                    session,
                    action=AuditActionType.DRAFT_CREATED,
                    actor_id=regenerated_draft.actor_id,
                    subject_id=regenerated_draft.draft_id,
                    current_time=current_time,
                    details={
                        "origin": "regenerate",
                        "supersedes_draft_id": draft_action.draft_id,
                        "risk_level": regenerated_draft.risk_level.value,
                    },
                )
                self._save_session(
                    session,
                    expected_version=expected_version,
                    reason="draft_review_regenerated",
                    language=effective_language,
                )
                return ReviewDraftResponse(
                    message=self._message("draft_regenerated", effective_language),
                    session_id=session.session_id,
                    state_version=session.state_version,
                    language_preference=effective_language,
                    grounding_degraded=self._is_grounding_degraded(
                        session,
                        regenerated_draft.rules_grounding,
                    ),
                    regenerated_draft=regenerated_draft,
                )

            raise ValueError(
                self._message(
                    "unsupported_review_decision",
                    effective_language,
                    decision=request.decision.value,
                )
            )
        except PermissionError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "reviewer_not_authorized",
                effective_language,
            )
            raise PermissionError(
                build_session_action_error_detail(
                    code="draft_review_reviewer_not_authorized",
                    message=message,
                    scope="draft_review_permission",
                    **error_context,
                )
            ) from exc
        except ConflictError as exc:
            if exc.args and isinstance(exc.args[0], dict):
                raise
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "draft_stale",
                effective_language,
                draft_id=draft_id,
                current_version=session.state_version,
                created_at_version=draft_action.created_at_version,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="draft_review_conflict",
                    message=message,
                    scope="draft_review_state",
                    **error_context,
                )
            ) from exc
        except ValueError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "unsupported_review_decision",
                effective_language,
                decision=request.decision.value,
            )
            raise ValueError(
                build_session_action_error_detail(
                    code="draft_review_invalid",
                    message=message,
                    scope="draft_review_execution",
                    **error_context,
                )
            ) from exc

    def rollback_session(
        self,
        session_id: str,
        request: RollbackRequest,
    ) -> RollbackResponse:
        error_language = self._resolve_language(request.language_preference)
        try:
            session = self._load_session(session_id, language=error_language)
        except LookupError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "session_not_found",
                error_language,
                session_id=session_id,
            )
            raise LookupError(
                build_session_action_error_detail(
                    code="rollback_session_not_found",
                    message=message,
                    scope="rollback_session",
                    session_id=session_id,
                    target_version=request.target_version,
                )
            ) from exc
        effective_language = self._resolve_language(
            request.language_preference,
            session.language_preference,
        )
        event_text = self._message(
            "rollback_event_detail",
            effective_language,
            from_version=session.state_version,
            to_version=request.target_version,
        )
        try:
            rolled_back_session = self.repository.rollback(
                session_id,
                target_version=request.target_version,
                event_text=event_text,
            )
        except ConflictError as exc:
            message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                "state_conflict",
                effective_language,
            )
            raise ConflictError(
                build_session_action_error_detail(
                    code="rollback_state_conflict",
                    message=message,
                    scope="rollback_state",
                    session_id=session.session_id,
                    target_version=request.target_version,
                )
            ) from exc
        except ValueError as exc:
            raise ValueError(
                build_session_action_error_detail(
                    code="rollback_snapshot_not_found",
                    message=self._message(
                        "snapshot_not_found",
                        effective_language,
                        version=request.target_version,
                    ),
                    scope="rollback_target",
                    session_id=session.session_id,
                    target_version=request.target_version,
                )
            ) from exc
        current_view = self._build_session_view(
            rolled_back_session,
            viewer_id=None,
            viewer_role=ViewerRole.KEEPER,
        )
        return RollbackResponse(
            message=self._message(
                "session_rolled_back",
                effective_language,
                version=request.target_version,
            ),
            session_id=rolled_back_session.session_id,
            state_version=rolled_back_session.state_version,
            language_preference=effective_language,
            current_view=current_view,
        )

    def _load_session(
        self,
        session_id: str,
        *,
        language: LanguagePreference,
    ) -> SessionState:
        session = self.repository.get(session_id)
        if session is None:
            raise LookupError(self._message("session_not_found", language, session_id=session_id))
        self._sync_beat_statuses(session)
        self._ensure_session_canonical_state(session)
        return session

    def _load_character_import_source(
        self,
        source_id: str,
        *,
        language: LanguagePreference,
    ) -> KnowledgeSourceState:
        if self.knowledge_repository is None:
            raise ValueError(self._message("character_import_not_supported", language))
        source = self.knowledge_repository.get_source(source_id)
        if source is None:
            raise LookupError(
                self._message(
                    "character_import_source_not_found",
                    language,
                    source_id=source_id,
                )
            )
        if source.character_sheet_extraction is None:
            raise ValueError(
                self._message(
                    "character_import_missing_extraction",
                    language,
                    source_id=source_id,
                )
            )
        return source

    def _validate_viewer(
        self,
        session: SessionState,
        *,
        viewer_id: str | None,
        viewer_role: ViewerRole,
        language: LanguagePreference,
    ) -> None:
        if viewer_role == ViewerRole.KEEPER:
            return
        if viewer_id is None:
            raise ValueError(self._message("viewer_id_required", language))
        if viewer_id not in {participant.actor_id for participant in session.participants}:
            raise ValueError(
                self._message("viewer_not_participant", language, viewer_id=viewer_id)
            )

    def _get_participant(
        self,
        session: SessionState,
        actor_id: str,
        *,
        language: LanguagePreference,
    ) -> SessionParticipant:
        participant = self._find_participant(session, actor_id)
        if participant is None:
            raise ValueError(
                self._message("actor_not_participant", language, actor_id=actor_id)
            )
        return participant

    @staticmethod
    def _find_participant(session: SessionState, actor_id: str) -> SessionParticipant | None:
        for participant in session.participants:
            if participant.actor_id == actor_id:
                return participant
        return None

    @staticmethod
    def _build_combat_turn_order(
        session: SessionState,
        *,
        npc_actor_ids: list[str] | None = None,
    ) -> list[CombatTurnEntry]:
        entries = [
            CombatTurnEntry(
                actor_id=participant.actor_id,
                display_name=participant.display_name,
                dexterity=participant.character.attributes.dexterity,
                actor_kind=CombatActorKind.INVESTIGATOR,
            )
            for participant in session.participants
        ]
        npc_by_id = {npc.npc_id: npc for npc in session.scenario.npcs}
        for npc_id in npc_actor_ids or []:
            npc = npc_by_id[npc_id]
            profile = npc.combat_profile
            if profile is None:
                continue
            entries.append(
                CombatTurnEntry(
                    actor_id=npc.npc_id,
                    display_name=npc.name,
                    dexterity=profile.dexterity,
                    actor_kind=CombatActorKind.NPC,
                )
            )
        return sorted(entries, key=lambda entry: (-entry.dexterity, entry.actor_id))

    @staticmethod
    def _validate_combat_npc_selection(
        session: SessionState,
        npc_actor_ids: list[str],
        *,
        language: LanguagePreference,
    ) -> list[str]:
        if not npc_actor_ids:
            return []
        if session.canonical_state is None:
            raise ValueError("NPC runtime state is unavailable")
        npc_by_id = {npc.npc_id: npc for npc in session.scenario.npcs}
        selected: list[str] = []
        for npc_id in npc_actor_ids:
            npc = npc_by_id.get(npc_id)
            runtime = session.canonical_state.npc_runtime.get(npc_id)
            if npc is None or runtime is None:
                raise ValueError(
                    f"场景中不存在 NPC：{npc_id}"
                    if language == LanguagePreference.ZH_CN
                    else f"Scenario NPC was not found: {npc_id}"
                )
            if npc.combat_profile is None or not runtime.combat_capable:
                raise ValueError(
                    f"{npc.name} 没有经过 Keeper 复核的战斗资料。"
                    if language == LanguagePreference.ZH_CN
                    else f"{npc.name} has no Keeper-reviewed combat profile."
                )
            if (
                not runtime.known_to_investigators
                or not runtime.present_in_scene
                or runtime.active_scene_id != session.current_scene.scene_id
            ):
                raise ValueError(
                    f"{npc.name} 必须先由 Keeper 公开并登记在当前场景。"
                    if language == LanguagePreference.ZH_CN
                    else (
                        f"{npc.name} must be revealed and marked present in the "
                        "current scene first."
                    )
                )
            if (
                runtime.combat_status == NpcCombatStatus.DEFEATED
                or runtime.current_hit_points == 0
            ):
                raise ValueError(
                    f"{npc.name} 已失去战斗能力。"
                    if language == LanguagePreference.ZH_CN
                    else f"{npc.name} is no longer combat-capable."
                )
            selected.append(npc_id)
        return selected

    @staticmethod
    def _build_combat_context_state(
        *,
        turn_order: list[CombatTurnEntry],
        current_turn_index: int,
        round_number: int,
        started_at: datetime,
        selected_npc_ids: list[str] | None = None,
    ) -> CombatContext:
        if not turn_order:
            raise ValueError("combat turn order must not be empty")
        normalized_index = current_turn_index % len(turn_order)
        next_index = (normalized_index + 1) % len(turn_order)
        dexterity_values = [entry.dexterity for entry in turn_order]
        manual_tie_break_required = len(dexterity_values) != len(set(dexterity_values))
        return CombatContext(
            participant_actor_ids=[entry.actor_id for entry in turn_order],
            selected_npc_ids=list(selected_npc_ids or []),
            turn_order=turn_order,
            current_turn_index=normalized_index,
            round_number=round_number,
            current_actor_id=turn_order[normalized_index].actor_id,
            next_actor_id=turn_order[next_index].actor_id if len(turn_order) > 1 else None,
            manual_tie_break_required=manual_tie_break_required,
            current_turn_action_recorded=False,
            started_at=started_at,
        )

    @staticmethod
    def _next_combat_turn_position(
        session: SessionState,
        combat_context: CombatContext,
    ) -> tuple[int, int]:
        count = len(combat_context.turn_order)
        if count == 0:
            raise ValueError("combat turn order must not be empty")
        for offset in range(1, count + 1):
            absolute_index = combat_context.current_turn_index + offset
            candidate_index = absolute_index % count
            entry = combat_context.turn_order[candidate_index]
            if entry.actor_kind == CombatActorKind.NPC:
                runtime = (
                    session.canonical_state.npc_runtime.get(entry.actor_id)
                    if session.canonical_state is not None
                    else None
                )
                if runtime is None or runtime.combat_status == NpcCombatStatus.DEFEATED:
                    continue
            else:
                character_state = session.character_states.get(entry.actor_id)
                if character_state is not None and (
                    character_state.death_confirmed or character_state.is_unconscious
                ):
                    continue
            round_number = combat_context.round_number + (absolute_index // count)
            return candidate_index, round_number
        raise ValueError("战斗中没有仍可行动的角色。")

    @staticmethod
    def _require_active_combat_context(session: SessionState) -> CombatContext:
        combat = session.combat_context
        if combat is None or combat.status != CombatStatus.ACTIVE:
            raise ValueError("当前没有进行中的战斗顺序。")
        return combat

    @staticmethod
    def _require_current_combat_entry(
        combat: CombatContext,
        *,
        actor_id: str,
        actor_kind: CombatActorKind,
    ) -> CombatTurnEntry:
        if combat.current_actor_id != actor_id:
            raise PermissionError("现在不是该角色的行动位。")
        entry = next(
            (item for item in combat.turn_order if item.actor_id == actor_id),
            None,
        )
        if entry is None or entry.actor_kind != actor_kind:
            raise PermissionError("当前行动者类型与请求不匹配。")
        return entry

    @staticmethod
    def _require_combat_npc(
        session: SessionState,
        npc_id: str,
    ) -> tuple[ScenarioNPC, ScenarioNpcCombatProfile, NpcRuntimeState]:
        npc = next((item for item in session.scenario.npcs if item.npc_id == npc_id), None)
        if npc is None or npc.combat_profile is None:
            raise ValueError("目标 NPC 没有可用的战斗资料。")
        runtime = (
            session.canonical_state.npc_runtime.get(npc_id)
            if session.canonical_state is not None
            else None
        )
        if runtime is None or not runtime.combat_capable:
            raise ValueError("目标 NPC 没有可用的运行时战斗状态。")
        return npc, npc.combat_profile, runtime

    @classmethod
    def _require_character_combat_skill(
        cls,
        participant: SessionParticipant,
        character_state: SessionCharacterState | None,
        skill_name: str,
    ) -> int:
        scores = cls._current_skill_scores(participant, character_state)
        return resolve_investigator_combat_skill_value(
            skill_name=skill_name,
            skills=scores,
            dexterity=participant.character.attributes.dexterity,
        )

    @staticmethod
    def _apply_npc_combat_damage(
        runtime: NpcRuntimeState,
        final_damage: int,
    ) -> None:
        if runtime.current_hit_points is None or runtime.max_hit_points is None:
            raise ValueError("NPC combat hit points are unavailable")
        runtime.current_hit_points = max(0, runtime.current_hit_points - final_damage)
        if runtime.current_hit_points == 0:
            runtime.combat_status = NpcCombatStatus.DEFEATED
        elif runtime.current_hit_points < runtime.max_hit_points:
            runtime.combat_status = NpcCombatStatus.WOUNDED
        else:
            runtime.combat_status = NpcCombatStatus.READY

    @staticmethod
    def _npc_combat_condition_label(status: NpcCombatStatus | None) -> str:
        return {
            NpcCombatStatus.READY: "仍可战斗",
            NpcCombatStatus.WOUNDED: "已受伤",
            NpcCombatStatus.DEFEATED: "失去战斗能力",
        }.get(status, "状态待 Keeper 确认")

    @staticmethod
    def _attack_resolution_public_label(resolution: AttackResolution) -> str:
        return {
            AttackResolution.HIT: "攻击命中",
            AttackResolution.MISS: "双方失败，未造成伤害",
            AttackResolution.DODGE_SUCCESS: "目标闪避成功",
            AttackResolution.COUNTERATTACK_SUCCESS: "反击成功",
            AttackResolution.KP_REVIEW: "等待 Keeper 复核",
        }[resolution]

    @staticmethod
    def _render_hit_location_label(hit_location: HitLocation | None) -> str:
        return {
            HitLocation.RIGHT_LEG: "右腿",
            HitLocation.LEFT_LEG: "左腿",
            HitLocation.ABDOMEN: "腹部",
            HitLocation.CHEST: "胸部",
            HitLocation.RIGHT_ARM: "右臂",
            HitLocation.LEFT_ARM: "左臂",
            HitLocation.HEAD: "头部",
        }.get(hit_location, "未指定部位")

    @staticmethod
    def _render_wound_state_label(
        character_state: SessionCharacterState,
    ) -> str:
        if character_state.death_confirmed:
            return "已死亡"
        if character_state.is_dying:
            return "濒死（仍可救助）"
        if character_state.is_unconscious and character_state.is_stable:
            return "昏迷但稳定"
        if character_state.is_unconscious:
            return "昏迷"
        if character_state.heavy_wound_active:
            return "重伤"
        return "一般受伤"

    @staticmethod
    def _sync_wound_condition_labels(character_state: SessionCharacterState) -> None:
        managed_statuses = {"重伤", "已死亡"}
        managed_conditions = {"昏迷", "濒死", "已稳定", "短时可救"}
        character_state.status_effects = [
            status
            for status in character_state.status_effects
            if status not in managed_statuses
        ]
        character_state.temporary_conditions = [
            condition
            for condition in character_state.temporary_conditions
            if condition not in managed_conditions
        ]
        if character_state.death_confirmed:
            character_state.status_effects.append("已死亡")
            return
        if character_state.heavy_wound_active:
            character_state.status_effects.append("重伤")
        if character_state.is_unconscious:
            character_state.temporary_conditions.append("昏迷")
        if character_state.is_dying:
            character_state.temporary_conditions.append("濒死")
        if character_state.is_stable:
            character_state.temporary_conditions.append("已稳定")
        if character_state.rescue_window_open:
            character_state.temporary_conditions.append("短时可救")

    def _apply_humane_wound_state(
        self,
        character_state: SessionCharacterState,
        *,
        heavy_wound: bool,
        unconscious: bool,
        dying: bool,
        stable: bool,
        rescue_window_open: bool,
        death_confirmed: bool,
        current_time: datetime,
    ) -> None:
        character_state.heavy_wound_active = heavy_wound and not death_confirmed
        character_state.is_unconscious = unconscious and not death_confirmed
        character_state.is_dying = dying and not death_confirmed
        character_state.is_stable = stable and not death_confirmed
        character_state.rescue_window_open = rescue_window_open and not death_confirmed
        character_state.death_confirmed = death_confirmed
        self._sync_wound_condition_labels(character_state)
        character_state.last_updated_at = current_time

    def _update_combat_follow_up_prompts_for_actor(
        self,
        *,
        session: SessionState,
        actor_id: str,
        actor_name: str,
        current_time: datetime,
        note: str,
        mark_completed: bool = False,
        prompt_text: str | None = None,
        language: LanguagePreference,
    ) -> None:
        for prompt in session.progress_state.queued_kp_prompts:
            if prompt.category != "combat_follow_up":
                continue
            if prompt.combat_actor_id != actor_id:
                continue
            if prompt.status in {KeeperPromptStatus.DISMISSED, KeeperPromptStatus.COMPLETED}:
                continue
            if prompt_text is not None:
                prompt.prompt_text = prompt_text
            if note not in prompt.notes:
                prompt.notes.append(note)
            prompt.updated_at = current_time
            if mark_completed:
                self._transition_keeper_prompt(
                    prompt,
                    status=KeeperPromptStatus.COMPLETED,
                    current_time=current_time,
                    language=language,
                )

    def _queue_heavy_wound_follow_up_prompt(
        self,
        *,
        session: SessionState,
        pending_context: PendingDamageContext,
        target_actor_name: str,
        target_actor_id: str,
        hit_location_status: HitLocationStatus,
        hit_location: HitLocation | None,
        final_damage: int,
        hp_before: int,
        hp_after: int,
        threshold: int,
        dying: bool,
        current_time: datetime,
    ) -> None:
        location_label = (
            "KP 跳过命中部位"
            if hit_location_status == HitLocationStatus.KP_OVERRIDE
            else self._render_hit_location_label(hit_location)
        )
        session.progress_state.queued_kp_prompts.append(
            QueuedKPPrompt(
                prompt_text=(
                    f"{target_actor_name}处于濒死状态，等待 KP 确认后续处理"
                    if dying
                    else f"{target_actor_name}受到重伤，需要 KP 进一步裁定"
                ),
                category="combat_follow_up",
                priority=(
                    KeeperPromptPriority.HIGH
                    if dying
                    else KeeperPromptPriority.MEDIUM
                ),
                assigned_to=session.keeper_id,
                combat_actor_id=target_actor_id,
                combat_actor_name=target_actor_name,
                trigger_reason=(
                    f"{pending_context.attack_label}命中{location_label}，造成 {final_damage} 点伤害，"
                    f"HP {hp_before} -> {hp_after}，重伤阈值 {threshold}。"
                ),
                created_at=current_time,
                updated_at=current_time,
            )
        )

    def _get_draft_action(
        self,
        session: SessionState,
        draft_id: str,
        *,
        language: LanguagePreference,
    ) -> DraftAction:
        for draft_action in session.draft_actions:
            if draft_action.draft_id == draft_id:
                return draft_action
        raise LookupError(self._message("draft_not_found", language, draft_id=draft_id))

    def _get_keeper_prompt(
        self,
        session: SessionState,
        prompt_id: str,
        *,
        language: LanguagePreference,
    ) -> QueuedKPPrompt:
        for prompt in session.progress_state.queued_kp_prompts:
            if prompt.prompt_id == prompt_id:
                return prompt
        raise LookupError(self._message("keeper_prompt_not_found", language, prompt_id=prompt_id))

    # TODO: Replace reviewer_id string checks with actor-bound auth/session tokens in a real auth layer.
    def _authorize_reviewer(
        self,
        session: SessionState,
        *,
        draft_action: DraftAction,
        reviewer_id: str,
        language: LanguagePreference,
    ) -> None:
        if reviewer_id == session.keeper_id:
            return
        if session.allow_test_mode_self_review and reviewer_id == draft_action.actor_id:
            return
        raise PermissionError(self._message("reviewer_not_authorized", language))

    # TODO: Replace operator_id string checks with actor-bound auth/session tokens in a real auth layer.
    def _authorize_operator(
        self,
        session: SessionState,
        *,
        operator_id: str,
        language: LanguagePreference,
        error_detail: dict[str, Any] | None = None,
    ) -> None:
        if operator_id == session.keeper_id:
            return
        raise PermissionError(error_detail or self._message("operator_not_authorized", language))

    def _update_keeper_prompt(
        self,
        prompt: QueuedKPPrompt,
        *,
        status: KeeperPromptStatus | None,
        add_notes: list[str],
        priority: KeeperPromptPriority | None,
        assigned_to: str | None,
        aftermath_label: str | None,
        duration_rounds: int | None,
        current_time: datetime,
        language: LanguagePreference,
    ) -> None:
        if prompt.category != "san_aftermath" and (
            aftermath_label is not None or duration_rounds is not None
        ):
            raise ValueError(
                self._message("keeper_prompt_aftermath_fields_unsupported", language)
            )
        if prompt.category == "san_aftermath":
            if aftermath_label is not None:
                prompt.aftermath_label = aftermath_label.strip()
                prompt.updated_at = current_time
            if duration_rounds is not None:
                prompt.duration_rounds = duration_rounds
                prompt.updated_at = current_time
            if status == KeeperPromptStatus.COMPLETED and (
                not prompt.aftermath_label or prompt.duration_rounds is None
            ):
                raise ValueError(
                    self._message(
                        "san_aftermath_completion_requires_resolution",
                        language,
                    )
                )
        if status is not None:
            self._transition_keeper_prompt(
                prompt,
                status=status,
                current_time=current_time,
                language=language,
            )
        if priority is not None:
            prompt.priority = priority
            prompt.updated_at = current_time
        if assigned_to is not None:
            prompt.assigned_to = assigned_to.strip()
            prompt.updated_at = current_time
        for note in self._normalize_string_list(add_notes):
            if note not in prompt.notes:
                prompt.notes.append(note)
                prompt.updated_at = current_time

    def _transition_keeper_prompt(
        self,
        prompt: QueuedKPPrompt,
        *,
        status: KeeperPromptStatus,
        current_time: datetime,
        language: LanguagePreference,
    ) -> None:
        if prompt.status == status:
            prompt.updated_at = current_time
            return
        if prompt.status in {KeeperPromptStatus.DISMISSED, KeeperPromptStatus.COMPLETED}:
            raise ValueError(
                self._message(
                    "keeper_prompt_terminal",
                    language,
                    prompt_id=prompt.prompt_id,
                )
            )
        allowed_transitions = {
            KeeperPromptStatus.PENDING: {
                KeeperPromptStatus.ACKNOWLEDGED,
                KeeperPromptStatus.DISMISSED,
                KeeperPromptStatus.COMPLETED,
            },
            KeeperPromptStatus.ACKNOWLEDGED: {
                KeeperPromptStatus.DISMISSED,
                KeeperPromptStatus.COMPLETED,
            },
        }
        if status not in allowed_transitions.get(prompt.status, set()):
            raise ValueError(
                self._message(
                    "keeper_prompt_status_invalid",
                    language,
                    from_status=self._kp_prompt_status_label(prompt.status, language),
                    to_status=self._kp_prompt_status_label(status, language),
                )
            )
        prompt.status = status
        prompt.updated_at = current_time
        if status == KeeperPromptStatus.ACKNOWLEDGED:
            prompt.acknowledged_at = current_time
        elif status == KeeperPromptStatus.DISMISSED:
            prompt.dismissed_at = current_time
        elif status == KeeperPromptStatus.COMPLETED:
            prompt.completed_at = current_time

    def _auto_dismiss_scene_bound_pending_prompts(
        self,
        session: SessionState,
        *,
        old_scene_id: str | None,
        new_scene_id: str | None,
        source_action_id: str | None,
        current_time: datetime,
        language: LanguagePreference,
    ) -> list[str]:
        if old_scene_id is None or new_scene_id is None or old_scene_id == new_scene_id:
            return []
        dismissed_prompt_ids: list[str] = []
        for prompt in session.progress_state.queued_kp_prompts:
            if prompt.status != KeeperPromptStatus.PENDING:
                continue
            if prompt.scene_id is None:
                continue
            if prompt.scene_id != old_scene_id or prompt.scene_id == new_scene_id:
                continue
            self._transition_keeper_prompt(
                prompt,
                status=KeeperPromptStatus.DISMISSED,
                current_time=current_time,
                language=language,
            )
            dismissed_prompt_ids.append(prompt.prompt_id)
        if dismissed_prompt_ids:
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_PROMPT_UPDATED,
                actor_id=None,
                subject_id=None,
                current_time=current_time,
                details={
                    "reason": "scene_changed",
                    "affected_prompt_ids": dismissed_prompt_ids,
                    "old_scene_id": old_scene_id,
                    "new_scene_id": new_scene_id,
                    "source_action_id": source_action_id,
                },
            )
        return dismissed_prompt_ids

    def _auto_dismiss_expired_pending_prompts(
        self,
        session: SessionState,
        *,
        expired_beat_ids: list[str],
        source_action_id: str | None,
        current_time: datetime,
        language: LanguagePreference,
    ) -> list[str]:
        normalized_expired_beat_ids = list(dict.fromkeys(expired_beat_ids))
        if not normalized_expired_beat_ids:
            return []
        dismissed_prompt_ids: list[str] = []
        expired_beat_id_set = set(normalized_expired_beat_ids)
        for prompt in session.progress_state.queued_kp_prompts:
            if prompt.status != KeeperPromptStatus.PENDING:
                continue
            if prompt.expires_after_beat not in expired_beat_id_set:
                continue
            self._transition_keeper_prompt(
                prompt,
                status=KeeperPromptStatus.DISMISSED,
                current_time=current_time,
                language=language,
            )
            dismissed_prompt_ids.append(prompt.prompt_id)
        if dismissed_prompt_ids:
            self._append_audit_log(
                session,
                action=AuditActionType.KEEPER_PROMPT_UPDATED,
                actor_id=None,
                subject_id=None,
                current_time=current_time,
                details={
                    "reason": "beat_expired",
                    "affected_prompt_ids": dismissed_prompt_ids,
                    "expired_beat_ids": normalized_expired_beat_ids,
                    "source_action_id": source_action_id,
                },
            )
        return dismissed_prompt_ids

    def _ensure_draft_reviewable(
        self,
        session: SessionState,
        *,
        draft_action: DraftAction,
        decision: ReviewDecisionType,
        language: LanguagePreference,
    ) -> None:
        if self._has_superseding_draft(session, draft_action.draft_id):
            raise ConflictError(
                self._message("draft_superseded", language, draft_id=draft_action.draft_id)
            )
        if decision not in {
            ReviewDecisionType.APPROVE,
            ReviewDecisionType.EDIT,
            ReviewDecisionType.MANUAL_OVERRIDE,
        }:
            return
        if session.state_version - draft_action.created_at_version > self.MAX_REVIEW_VERSION_DRIFT:
            raise ConflictError(
                self._message(
                    "draft_stale",
                    language,
                    draft_id=draft_action.draft_id,
                    current_version=session.state_version,
                    created_at_version=draft_action.created_at_version,
                )
            )

    @staticmethod
    def _safe_ai_provenance_state_version(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        return None

    def _evaluate_ai_provenance_version_consistency(
        self,
        draft_action: DraftAction,
        *,
        current_state_version: int,
    ) -> tuple[str, int | None]:
        provenance = draft_action.structured_action.get("ai_provenance")
        if provenance is None:
            return "missing", None
        if not isinstance(provenance, dict):
            return "unknown", None
        if provenance.get("source") != "supervised_ai":
            return "unknown", None

        provenance_version = self._safe_ai_provenance_state_version(
            provenance.get("state_version_after")
        )
        if provenance_version is None:
            return "unknown", None
        if provenance_version == current_state_version:
            return "current", provenance_version
        if provenance_version < current_state_version:
            return "stale", provenance_version
        return "future", provenance_version

    def _ensure_ai_provenance_current_for_approve(
        self,
        *,
        session: SessionState,
        draft_action: DraftAction,
        request: ReviewDraftRequest,
    ) -> dict[str, Any] | None:
        version_consistency, provenance_version = self._evaluate_ai_provenance_version_consistency(
            draft_action,
            current_state_version=session.state_version,
        )
        if version_consistency in {"missing", "current"}:
            return None

        if version_consistency == "stale" and request.allow_stale_ai_provenance_override:
            return self._build_stale_ai_override_metadata(
                session=session,
                draft_action=draft_action,
                reviewer_id=request.reviewer_id,
                provenance_version=provenance_version,
                reason=request.stale_ai_override_reason,
            )

        raise ConflictError(
            build_session_action_error_detail(
                code="stale_ai_provenance",
                message=(
                    "AI 草稿基于过期或不一致的状态版本，普通 approve 已被阻止；"
                    "请 reject/regenerate 后重新进入审核。"
                ),
                scope="draft_review_ai_provenance",
                session_id=session.session_id,
                actor_id=draft_action.actor_id,
                draft_id=draft_action.draft_id,
                reviewer_id=request.reviewer_id,
                current_state_version=session.state_version,
                provenance_state_version=provenance_version,
                version_consistency=version_consistency,
                stale_ai_override_requested=request.allow_stale_ai_provenance_override,
            )
        )

    def _build_stale_ai_override_metadata(
        self,
        *,
        session: SessionState,
        draft_action: DraftAction,
        reviewer_id: str,
        provenance_version: int | None,
        reason: str | None,
    ) -> dict[str, Any]:
        normalized_reason = self._normalize_stale_ai_override_reason(reason)
        if normalized_reason is None:
            raise ConflictError(
                build_session_action_error_detail(
                    code="stale_ai_override_reason_required",
                    message="覆盖过期 AI 草稿必须提供非空 human override reason。",
                    scope="draft_review_ai_provenance_override",
                    session_id=session.session_id,
                    actor_id=draft_action.actor_id,
                    draft_id=draft_action.draft_id,
                    reviewer_id=reviewer_id,
                    current_state_version=session.state_version,
                    provenance_state_version=provenance_version,
                    version_consistency="stale",
                )
            )
        if len(normalized_reason) > self.MAX_STALE_AI_OVERRIDE_REASON_LENGTH:
            raise ConflictError(
                build_session_action_error_detail(
                    code="stale_ai_override_reason_too_long",
                    message=(
                        "覆盖过期 AI 草稿的 human override reason 过长；"
                        f"最多 {self.MAX_STALE_AI_OVERRIDE_REASON_LENGTH} 个字符。"
                    ),
                    scope="draft_review_ai_provenance_override",
                    session_id=session.session_id,
                    actor_id=draft_action.actor_id,
                    draft_id=draft_action.draft_id,
                    reviewer_id=reviewer_id,
                    current_state_version=session.state_version,
                    provenance_state_version=provenance_version,
                    version_consistency="stale",
                    max_length=self.MAX_STALE_AI_OVERRIDE_REASON_LENGTH,
                )
            )
        return {
            "source": "human_review_override",
            "allowed": True,
            "reason": html_escape(normalized_reason, quote=True),
            "provenance_status": "stale",
            "provenance_state_version_after": provenance_version,
            "current_state_version_at_approval": session.state_version,
            "reviewer_id": reviewer_id,
        }

    @staticmethod
    def _normalize_stale_ai_override_reason(reason: str | None) -> str | None:
        if reason is None:
            return None
        normalized = re.sub(r"[\x00-\x1f\x7f]+", " ", reason)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized or None

    @staticmethod
    def _has_superseding_draft(session: SessionState, draft_id: str) -> bool:
        return any(
            draft.supersedes_draft_id == draft_id
            for draft in session.draft_actions
            if draft.draft_id != draft_id
        )

    @staticmethod
    def _normalize_visible_to(
        *,
        actor_id: str,
        visibility_scope: VisibilityScope,
        visible_to: list[str],
    ) -> list[str]:
        if visibility_scope in {VisibilityScope.PUBLIC, VisibilityScope.SYSTEM_INTERNAL}:
            return []
        return visible_to or [actor_id]

    @staticmethod
    def _resolve_rules_query_text(
        explicit_query_text: str | None,
        action_text: str,
        structured_action: dict[str, Any],
    ) -> str | None:
        if explicit_query_text is not None and explicit_query_text.strip():
            return explicit_query_text.strip()
        fallback_query = structured_action.get("rules_query_text")
        if isinstance(fallback_query, str) and fallback_query.strip():
            return fallback_query.strip()
        query_text = SessionService._build_rules_query_from_term_matches(action_text)
        if query_text is not None:
            return query_text
        stripped_action_text = SessionService._strip_rules_query_filler(action_text)
        if len(stripped_action_text) < 2:
            return None
        stripped_query_text = SessionService._build_rules_query_from_term_matches(stripped_action_text)
        if stripped_query_text is not None:
            return stripped_query_text
        if not SessionService._has_rules_query_fallback_signal(stripped_action_text):
            return None
        return stripped_action_text

    @staticmethod
    def _build_rules_query_from_term_matches(action_text: str) -> str | None:
        term_matches = extract_term_matches(action_text)
        if not term_matches:
            return None
        canonical_terms: list[str] = []
        for match in term_matches:
            if match.canonical_zh not in canonical_terms:
                canonical_terms.append(match.canonical_zh)
        query_text = " ".join(canonical_terms).strip()
        return query_text if len(query_text) >= 2 else None

    @staticmethod
    def _has_rules_query_fallback_signal(action_text: str) -> bool:
        normalized_text = action_text.strip().lower()
        if not normalized_text:
            return False
        return any(signal in normalized_text for signal in SessionService._RULES_QUERY_FALLBACK_SIGNALS)

    @staticmethod
    def _strip_rules_query_filler(action_text: str) -> str:
        stripped = action_text.strip()
        if not stripped:
            return ""
        stripped = re.sub(r"^[，。！？、；：,\.\!\?\s]+", "", stripped)
        prefixes = ("我", "我们", "他", "她", "它", "他们", "她们", "它们", "想", "要", "准备", "打算", "决定", "尝试")
        changed = True
        while stripped and changed:
            changed = False
            for prefix in prefixes:
                if stripped.startswith(prefix):
                    stripped = stripped[len(prefix) :].lstrip("，。！？、；：,.!? ")
                    changed = True
        stripped = stripped.strip()
        if stripped in {"好", "好的", "行", "可以", "收到", "明白", "知道了", "嗯", "哦"}:
            return ""
        return stripped

    def _ground_rules_for_action(
        self,
        *,
        actor_id: str,
        actor_type: ActorType,
        query_text: str | None,
        deterministic_resolution_required: bool,
    ) -> RuleGroundingSummary | None:
        if self.knowledge_repository is None or query_text is None:
            return None
        viewer_role = "keeper" if actor_type == ActorType.KEEPER else "investigator"
        viewer_id = None if viewer_role == "keeper" else actor_id
        query_result = KnowledgeRetriever(self.knowledge_repository.list_chunks()).query_rules(
            query_text,
            viewer_role=viewer_role,
            viewer_id=viewer_id,
            deterministic_resolution_required=deterministic_resolution_required,
        )
        return self._to_rule_grounding_summary(query_result)

    def _to_rule_grounding_summary(
        self,
        query_result: RuleQueryResult,
    ) -> RuleGroundingSummary:
        alternate_paths: list[str] = []
        for chunk in query_result.matched_chunks:
            for path in chunk.alternate_paths:
                if path not in alternate_paths:
                    alternate_paths.append(path)
        matched_topics = [chunk.resolved_topic for chunk in query_result.matched_chunks]
        conflict_topics = matched_topics if query_result.conflicts_found else []
        summary = RuleGroundingSummary(
            query_text=query_result.original_query,
            normalized_query=query_result.normalized_query,
            matched_topics=matched_topics,
            core_clue_flag=any(chunk.core_clue_flag for chunk in query_result.matched_chunks),
            alternate_paths=alternate_paths,
            citations=list(query_result.citations),
            deterministic_resolution_required=query_result.deterministic_resolution_required,
            deterministic_handoff_topic=query_result.deterministic_handoff_topic,
            conflicts_found=query_result.conflicts_found,
            conflict_topics=conflict_topics,
            conflict_explanation=query_result.conflict_explanation,
            human_review_recommended=query_result.human_review_recommended,
            human_review_reason=query_result.human_review_reason,
            chinese_answer_draft=query_result.chinese_answer_draft,
        )
        summary.review_summary = self._build_review_summary(summary)
        return summary

    @staticmethod
    def _build_event_payload(
        *,
        structured_action: dict[str, Any],
        rules_grounding: RuleGroundingSummary | None,
    ) -> dict[str, Any]:
        payload = dict(structured_action)
        if rules_grounding is not None:
            payload["rules_grounding"] = rules_grounding.model_dump(mode="json")
        return payload

    @staticmethod
    def _merge_rationale_with_grounding(
        rationale_summary: str,
        *,
        rules_grounding: RuleGroundingSummary | None,
    ) -> str:
        if rules_grounding is None or rules_grounding.review_summary is None:
            return rationale_summary
        return f"{rationale_summary}；{rules_grounding.review_summary}"

    def _build_review_summary(
        self,
        rules_grounding: RuleGroundingSummary | None,
    ) -> str | None:
        if rules_grounding is None:
            return None
        summary_parts: list[str] = []
        if rules_grounding.chinese_answer_draft:
            summary_parts.append(f"规则依据：{rules_grounding.chinese_answer_draft}")
        if rules_grounding.deterministic_handoff_topic:
            summary_parts.append(
                f"确定性交接主题：{rules_grounding.deterministic_handoff_topic}。"
            )
        if rules_grounding.conflict_explanation:
            summary_parts.append(f"冲突提示：{rules_grounding.conflict_explanation}")
        if rules_grounding.human_review_reason:
            summary_parts.append(f"复核建议：{rules_grounding.human_review_reason}")
        if rules_grounding.citations:
            summary_parts.append(f"引用：{'；'.join(rules_grounding.citations)}。")
        if not summary_parts:
            if rules_grounding.review_summary is not None:
                return rules_grounding.review_summary
            return "未命中可用规则依据。"
        return "".join(summary_parts)

    def _build_draft_action(
        self,
        *,
        session: SessionState,
        actor_id: str,
        actor_type: ActorType,
        visibility_scope: VisibilityScope,
        visible_to: list[str],
        draft_text: str,
        structured_action: dict[str, Any],
        effects: ActionEffects | None,
        effect_contract_origin: EffectContractOrigin,
        rationale_summary: str,
        rules_grounding: RuleGroundingSummary | None,
        language: LanguagePreference,
        behavior_context: list[BehaviorPrecedent],
        current_time: datetime,
        supersedes_draft_id: str | None = None,
    ) -> DraftAction:
        classification_structured_action = dict(structured_action)
        resolved_effects = effects or ActionEffects()
        if self._effects_have_content(resolved_effects):
            classification_structured_action["effects"] = resolved_effects.model_dump(mode="json")
        risk_level, core_clue_flag, affects_state, requires_explicit_approval = (
            self._classify_draft_metadata(
                action_text=draft_text,
                structured_action=classification_structured_action,
            )
        )
        if rules_grounding is not None:
            if rules_grounding.core_clue_flag:
                core_clue_flag = True
            if rules_grounding.human_review_recommended or rules_grounding.core_clue_flag:
                requires_explicit_approval = True
        return DraftAction(
            actor_id=actor_id,
            actor_type=actor_type,
            visibility_scope=visibility_scope,
            visible_to=visible_to,
            draft_text=draft_text,
            structured_action=structured_action,
            effects=resolved_effects,
            effect_contract_origin=effect_contract_origin,
            risk_level=risk_level,
            core_clue_flag=core_clue_flag,
            affects_state=affects_state,
            requires_explicit_approval=requires_explicit_approval,
            rationale_summary=self._merge_rationale_with_grounding(
                rationale_summary,
                rules_grounding=rules_grounding,
            ),
            rules_grounding=rules_grounding,
            behavior_context=behavior_context,
            supersedes_draft_id=supersedes_draft_id,
            created_at_version=session.state_version + 1,
            language_preference=language,
            created_at=current_time,
        )

    @staticmethod
    def _effects_have_content(effects: ActionEffects) -> bool:
        return any(
            (
                effects.scene_transitions,
                effects.clue_state_effects,
                effects.character_stat_effects,
                effects.inventory_effects,
                effects.financial_effects,
                effects.visibility_effects,
                effects.status_effects,
                effects.npc_state_effects,
            )
        )

    def _finalize_reviewed_action(
        self,
        *,
        session: SessionState,
        draft_action: DraftAction,
        request: ReviewDraftRequest,
        effective_language: LanguagePreference,
        current_time: datetime,
        stale_ai_override: dict[str, Any] | None = None,
    ) -> tuple[ReviewedAction, AuthoritativeAction]:
        final_text = draft_action.draft_text
        final_structured_action = draft_action.structured_action
        final_effects = draft_action.effects
        final_effect_contract_origin = draft_action.effect_contract_origin
        review_status = ReviewStatus.APPROVED

        if request.decision in {ReviewDecisionType.EDIT, ReviewDecisionType.MANUAL_OVERRIDE}:
            final_text = request.final_text or draft_action.draft_text
            final_structured_action = (
                request.final_structured_action
                if request.final_structured_action is not None
                else draft_action.structured_action
            )
            final_effects, final_effect_contract_origin = self._resolve_action_effect_contract(
                explicit_effects=request.final_effects,
                structured_action=final_structured_action,
                fallback_effects=draft_action.effects,
                fallback_effect_contract_origin=draft_action.effect_contract_origin,
            )
            review_status = ReviewStatus.EDITED

        draft_action.review_status = review_status
        decision = ReviewDecision(
            decision=request.decision,
            editor_notes=request.editor_notes,
            stale_ai_override=stale_ai_override,
            approved_by=request.reviewer_id,
            approved_at=current_time,
        )
        reviewed_action = ReviewedAction(
            draft_id=draft_action.draft_id,
            actor_id=draft_action.actor_id,
            actor_type=draft_action.actor_type,
            visibility_scope=draft_action.visibility_scope,
            visible_to=draft_action.visible_to,
            review_status=review_status,
            final_text=final_text,
            final_structured_action=final_structured_action,
            effects=final_effects,
            effect_contract_origin=final_effect_contract_origin,
            rules_grounding=draft_action.rules_grounding,
            review_summary=self._build_review_summary(draft_action.rules_grounding),
            learn_from_final=request.learn_from_final,
            decision=decision,
            language_preference=effective_language,
            created_at=current_time,
        )
        authoritative_action = self._build_authoritative_action(
            source_type=AuthoritativeActionSource.REVIEWED_DRAFT,
            actor_id=draft_action.actor_id,
            actor_type=draft_action.actor_type,
            visibility_scope=draft_action.visibility_scope,
            visible_to=draft_action.visible_to,
            text=final_text,
            structured_action=final_structured_action,
            effects=final_effects,
            effect_contract_origin=final_effect_contract_origin,
            rules_grounding=draft_action.rules_grounding,
            language_preference=effective_language,
            created_at=current_time,
            draft_id=draft_action.draft_id,
            review_id=reviewed_action.review_id,
            review_summary=reviewed_action.review_summary,
        )
        canonical_event = self._apply_authoritative_action(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.REVIEWED_ACTION,
            language=effective_language,
            current_time=current_time,
        )
        reviewed_action.execution_summary = authoritative_action.execution_summary
        reviewed_action.applied_effects = list(authoritative_action.applied_effects)
        reviewed_action.applied_beat_transitions = list(authoritative_action.applied_beat_transitions)
        reviewed_action.applied_state_changes = [
            *[effect.summary for effect in authoritative_action.applied_effects],
            *[transition.summary for transition in authoritative_action.applied_beat_transitions],
        ]
        reviewed_action.authoritative_action_id = authoritative_action.action_id
        draft_action.review_status = review_status
        authoritative_action.review_id = reviewed_action.review_id
        canonical_event.structured_payload.update(
            {
                "review_id": reviewed_action.review_id,
                "draft_id": draft_action.draft_id,
                "review_status": review_status.value,
                "final_structured_action": final_structured_action,
                "learn_from_final": reviewed_action.learn_from_final,
                "review_summary": reviewed_action.review_summary,
                "execution_summary": reviewed_action.execution_summary,
                "applied_state_changes": reviewed_action.applied_state_changes,
                "applied_beat_transitions": [
                    transition.model_dump(mode="json")
                    for transition in reviewed_action.applied_beat_transitions
                ],
            }
        )
        reviewed_action.canonical_event_id = canonical_event.event_id
        session.reviewed_actions.append(reviewed_action)
        self._update_behavior_memory(session, reviewed_action, current_time)
        return reviewed_action, authoritative_action

    def _build_authoritative_action(
        self,
        *,
        source_type: AuthoritativeActionSource,
        actor_id: str,
        actor_type: ActorType,
        visibility_scope: VisibilityScope,
        visible_to: list[str],
        text: str,
        structured_action: dict[str, Any],
        effects: ActionEffects,
        effect_contract_origin: EffectContractOrigin,
        rules_grounding: RuleGroundingSummary | None,
        language_preference: LanguagePreference,
        created_at: datetime,
        draft_id: str | None = None,
        review_id: str | None = None,
        review_summary: str | None = None,
    ) -> AuthoritativeAction:
        return AuthoritativeAction(
            source_type=source_type,
            actor_id=actor_id,
            actor_type=actor_type,
            visibility_scope=visibility_scope,
            visible_to=visible_to,
            text=text,
            structured_action=structured_action,
            effects=effects.model_copy(deep=True),
            effect_contract_origin=effect_contract_origin,
            rules_grounding=rules_grounding,
            review_summary=review_summary,
            draft_id=draft_id,
            review_id=review_id,
            language_preference=language_preference,
            created_at=created_at,
        )

    def _resolve_rule_check_receipt_visibility(
        self,
        *,
        session: SessionState,
        actor_id: str,
        source_player_action_id: str | None,
    ) -> tuple[VisibilityScope, list[str]]:
        if source_player_action_id is None:
            return VisibilityScope.INVESTIGATOR_PRIVATE, [actor_id]
        source_action = next(
            (
                action
                for action in session.authoritative_actions
                if action.action_id == source_player_action_id
            ),
            None,
        )
        if source_action is None:
            raise ValueError("rule_check_receipt_source_not_found")
        if (
            source_action.source_type != AuthoritativeActionSource.HUMAN_PLAYER
            or source_action.actor_id != actor_id
            or source_action.structured_action.get("type") != "free_text_action"
        ):
            raise ValueError("rule_check_receipt_source_mismatch")
        if any(
            action.structured_action.get("type")
            == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
            and action.structured_action.get("source_player_action_id")
            == source_player_action_id
            for action in session.authoritative_actions
        ):
            raise ConflictError("rule_check_receipt_already_recorded")
        return source_action.visibility_scope, list(source_action.visible_to)

    def _record_investigator_rule_check_receipt(
        self,
        *,
        session: SessionState,
        actor_id: str,
        check_kind: DiceCheckKind,
        check_label: str,
        target_value: int,
        dice_result: DiceExecutionResult,
        source_player_action_id: str | None,
        visibility_scope: VisibilityScope,
        visible_to: list[str],
        language: LanguagePreference,
        current_time: datetime,
        receipt_action_type: str = DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
        rule_check_receipt_action_id: str | None = None,
        push_request_action_id: str | None = None,
        push_authorization_action_id: str | None = None,
        push_failure_consequence: str | None = None,
        structured_action_updates: dict[str, Any] | None = None,
        development_check_succeeded: bool | None = None,
        development_skill_results: list[tuple[str, int, bool]] | None = None,
        receipt_text_override: str | None = None,
    ) -> tuple[SessionEvent, AuthoritativeAction]:
        outcome_label = self._rule_check_outcome_label(
            dice_result.roll.outcome.value,
            language=language,
        )
        pushed_label = (
            "孤注一掷" if language == LanguagePreference.ZH_CN else "Pushed "
        ) if dice_result.pushed else ""
        if receipt_text_override is not None:
            receipt_text = receipt_text_override
        elif language == LanguagePreference.ZH_CN:
            receipt_text = (
                f"{pushed_label}{check_label}检定："
                f"{dice_result.roll.total}/{target_value}，{outcome_label}。"
                "规则结果已记录；叙事后果仍待 Keeper 审查。"
            )
        else:
            receipt_text = (
                f"{pushed_label}{check_label} check: "
                f"{dice_result.roll.total}/{target_value}, {outcome_label}. "
                "The deterministic result is recorded; narrative consequences still require Keeper review."
            )
        structured_action: dict[str, Any] = {
            "type": receipt_action_type,
            "receipt_version": 1,
            "check_kind": check_kind.value,
            "check_label": check_label,
            "target_value": target_value,
            "roll": dice_result.roll.model_dump(mode="json"),
            "success": dice_result.success,
            "bonus_dice": dice_result.roll.bonus_dice,
            "penalty_dice": dice_result.roll.penalty_dice,
            "pushed": dice_result.pushed,
            "dice_backend": dice_result.backend_name,
            "deterministic_rule_receipt": True,
            "narrative_consequence_applied": False,
            "keeper_review_required_for_consequence": True,
            "fail_forward_required": not dice_result.success,
        }
        if structured_action_updates:
            duplicate_fields = set(structured_action).intersection(structured_action_updates)
            if duplicate_fields:
                raise ValueError(
                    "rule check receipt updates duplicate managed field(s): "
                    + ", ".join(sorted(duplicate_fields))
                )
            structured_action.update(structured_action_updates)
        if source_player_action_id is not None:
            structured_action["source_player_action_id"] = source_player_action_id
        if rule_check_receipt_action_id is not None:
            structured_action["rule_check_receipt_action_id"] = (
                rule_check_receipt_action_id
            )
        if push_request_action_id is not None:
            structured_action["push_request_action_id"] = push_request_action_id
        if push_authorization_action_id is not None:
            structured_action["push_authorization_action_id"] = (
                push_authorization_action_id
            )
        if push_failure_consequence is not None:
            structured_action["push_failure_consequence"] = (
                push_failure_consequence
            )
            structured_action["pushed_failure_consequence_review_required"] = (
                dice_result.pushed and not dice_result.success
            )
        authoritative_action = self._build_authoritative_action(
            source_type=AuthoritativeActionSource.HUMAN_PLAYER,
            actor_id=actor_id,
            actor_type=ActorType.INVESTIGATOR,
            visibility_scope=visibility_scope,
            visible_to=visible_to,
            text=receipt_text,
            structured_action=structured_action,
            effects=ActionEffects(),
            effect_contract_origin=EffectContractOrigin.EXPLICIT,
            rules_grounding=None,
            language_preference=language,
            created_at=current_time,
        )
        if check_kind == DiceCheckKind.SKILL:
            development_mark_eligible, development_mark_added, development_mark_reason = (
                self._record_skill_development_mark(
                    session=session,
                    actor_id=actor_id,
                    skill_name=check_label,
                    skill_value=target_value,
                    check_succeeded=(
                        dice_result.success
                        if development_check_succeeded is None
                        else development_check_succeeded
                    ),
                    bonus_dice=dice_result.roll.bonus_dice,
                    source_check_id=authoritative_action.action_id,
                    current_time=current_time,
                )
            )
            authoritative_action.structured_action.update(
                {
                    "development_mark_eligible": development_mark_eligible,
                    "development_mark_added": development_mark_added,
                    "development_mark_reason": development_mark_reason,
                }
            )
        elif development_skill_results is not None:
            normalized_skill_names = [
                skill_name.strip()
                for skill_name, _skill_value, _check_succeeded in development_skill_results
            ]
            if (
                not 2 <= len(normalized_skill_names) <= 4
                or any(not skill_name for skill_name in normalized_skill_names)
                or len({name.casefold() for name in normalized_skill_names})
                != len(normalized_skill_names)
            ):
                raise ValueError(
                    "combined skill development results require 2-4 unique skills"
                )
            mark_results: list[dict[str, Any]] = []
            for skill_name, skill_value, check_succeeded in development_skill_results:
                eligible, added, reason = self._record_skill_development_mark(
                    session=session,
                    actor_id=actor_id,
                    skill_name=skill_name,
                    skill_value=skill_value,
                    check_succeeded=check_succeeded,
                    bonus_dice=dice_result.roll.bonus_dice,
                    source_check_id=authoritative_action.action_id,
                    current_time=current_time,
                )
                mark_results.append(
                    {
                        "skill_name": skill_name,
                        "skill_value": skill_value,
                        "check_succeeded": check_succeeded,
                        "development_mark_eligible": eligible,
                        "development_mark_added": added,
                        "development_mark_reason": reason,
                    }
                )
            authoritative_action.structured_action.update(
                {
                    "development_mark_eligible": any(
                        item["development_mark_eligible"] for item in mark_results
                    ),
                    "development_mark_added": any(
                        item["development_mark_added"] for item in mark_results
                    ),
                    "development_mark_reason": "per_skill_results",
                    "development_mark_results": mark_results,
                }
            )
        authoritative_event = self._append_authoritative_fact(
            session=session,
            authoritative_action=authoritative_action,
            event_type=EventType.PLAYER_ACTION,
            current_time=current_time,
        )
        return authoritative_event, authoritative_action

    def _record_skill_development_mark(
        self,
        *,
        session: SessionState,
        actor_id: str,
        skill_name: str,
        skill_value: int,
        check_succeeded: bool,
        bonus_dice: int,
        source_check_id: str,
        current_time: datetime,
    ) -> tuple[bool, bool, str]:
        participant = self._find_participant(session, actor_id)
        if participant is None or participant.kind != ParticipantKind.HUMAN:
            return False, False, "human_investigator_required"
        eligible, reason = skill_development_mark_eligibility(
            skill_name=skill_name,
            check_succeeded=check_succeeded,
            bonus_dice=bonus_dice,
        )
        if not eligible:
            return False, False, reason
        character_state = self._ensure_character_state(
            session,
            actor_id=actor_id,
            current_time=current_time,
            language=session.language_preference,
        )
        if any(
            mark.skill_name.casefold() == skill_name.casefold()
            for mark in character_state.skill_development_marks
        ):
            return True, False, "already_marked"
        character_state.skill_development_marks.append(
            SkillDevelopmentMark(
                skill_name=skill_name,
                marked_skill_value=skill_value,
                source_check_id=source_check_id,
                rules_reference=COC7_DEVELOPMENT_RULE_REFERENCE,
                character_sheet_reference=COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
                created_at=current_time,
            )
        )
        character_state.last_updated_at = current_time
        return True, True, "mark_added"

    @staticmethod
    def _rule_check_outcome_label(
        outcome: str,
        *,
        language: LanguagePreference,
    ) -> str:
        labels = {
            "critical_success": ("大成功", "critical success"),
            "extreme_success": ("极难成功", "extreme success"),
            "hard_success": ("困难成功", "hard success"),
            "success": ("成功", "success"),
            "failure": ("失败", "failure"),
            "fumble": ("大失败", "fumble"),
        }
        zh_label, en_label = labels.get(outcome, (outcome, outcome))
        return zh_label if language == LanguagePreference.ZH_CN else en_label

    @staticmethod
    def _combined_skill_modifier_label(
        *,
        bonus_dice: int,
        penalty_dice: int,
        language: LanguagePreference,
    ) -> str:
        if bonus_dice:
            return (
                f"{bonus_dice} 个奖励骰"
                if language == LanguagePreference.ZH_CN
                else f"{bonus_dice} bonus {'die' if bonus_dice == 1 else 'dice'}"
            )
        if penalty_dice:
            return (
                f"{penalty_dice} 个惩罚骰"
                if language == LanguagePreference.ZH_CN
                else f"{penalty_dice} penalty {'die' if penalty_dice == 1 else 'dice'}"
            )
        return (
            "无奖惩骰"
            if language == LanguagePreference.ZH_CN
            else "no bonus or penalty dice"
        )

    @staticmethod
    def _opposed_check_resolution_label(
        resolution: OpposedCheckResolution,
        *,
        language: LanguagePreference,
    ) -> str:
        labels = {
            OpposedCheckResolution.ACTOR_WIN: ("调查员胜出", "investigator wins"),
            OpposedCheckResolution.OPPONENT_WIN: ("对手胜出", "opponent wins"),
            OpposedCheckResolution.DRAW: ("僵局", "stalemate"),
            OpposedCheckResolution.DOUBLE_FAILURE: ("双方失败", "both sides fail"),
        }
        zh_label, en_label = labels[resolution]
        return zh_label if language == LanguagePreference.ZH_CN else en_label

    @classmethod
    def _resolve_action_effect_contract(
        cls,
        *,
        explicit_effects: ActionEffects | None,
        structured_action: dict[str, Any],
        fallback_effects: ActionEffects | None = None,
        fallback_effect_contract_origin: EffectContractOrigin = EffectContractOrigin.EXPLICIT,
    ) -> tuple[ActionEffects, EffectContractOrigin]:
        if explicit_effects is not None:
            return explicit_effects.model_copy(deep=True), EffectContractOrigin.EXPLICIT
        if cls._has_legacy_effect_payload(structured_action):
            return (
                cls._legacy_effects_from_structured_action(structured_action),
                EffectContractOrigin.LEGACY_STRUCTURED_ACTION,
            )
        if fallback_effects is not None:
            return fallback_effects.model_copy(deep=True), fallback_effect_contract_origin
        return ActionEffects(), EffectContractOrigin.EXPLICIT

    @classmethod
    def _legacy_effects_from_structured_action(
        cls, structured_action: dict[str, Any]
    ) -> ActionEffects:
        effects = ActionEffects()
        scene_transition = structured_action.get("scene_transition")
        if isinstance(scene_transition, str) and scene_transition.strip():
            effects.scene_transitions.append(SceneTransitionEffect(title=scene_transition.strip()))
        elif isinstance(scene_transition, dict):
            effects.scene_transitions.append(SceneTransitionEffect.model_validate(scene_transition))

        for clue_update in cls._normalize_effect_list(structured_action.get("clue_updates")):
            effects.clue_state_effects.append(ClueStateEffect.model_validate(clue_update))

        for visibility_effect in cls._normalize_effect_list(structured_action.get("visibility_effects")):
            effects.visibility_effects.append(VisibilityEffect.model_validate(visibility_effect))

        for character_update in cls._normalize_effect_list(structured_action.get("character_updates")):
            actor_id = character_update.get("actor_id")
            if not isinstance(actor_id, str) or not actor_id.strip():
                continue
            effect_actor_id = actor_id.strip()
            stat_payload = {
                "actor_id": effect_actor_id,
                "current_hit_points": character_update.get("current_hit_points"),
                "current_magic_points": character_update.get("current_magic_points"),
                "current_sanity": character_update.get("current_sanity"),
                "hp_delta": character_update.get("hp_delta"),
                "mp_delta": character_update.get("mp_delta"),
                "san_delta": character_update.get("san_delta"),
            }
            if any(value is not None for key, value in stat_payload.items() if key != "actor_id"):
                effects.character_stat_effects.append(CharacterStatEffect.model_validate(stat_payload))

            inventory_payload = {
                "actor_id": effect_actor_id,
                "add_items": cls._normalize_string_list(character_update.get("add_inventory")),
                "remove_items": cls._normalize_string_list(character_update.get("remove_inventory")),
            }
            if inventory_payload["add_items"] or inventory_payload["remove_items"]:
                effects.inventory_effects.append(InventoryEffect.model_validate(inventory_payload))

            status_payload = {
                "actor_id": effect_actor_id,
                "add_status_effects": cls._normalize_string_list(
                    character_update.get("add_status_effects")
                ),
                "remove_status_effects": cls._normalize_string_list(
                    character_update.get("remove_status_effects")
                ),
                "add_temporary_conditions": cls._normalize_string_list(
                    character_update.get("add_temporary_conditions")
                ),
                "remove_temporary_conditions": cls._normalize_string_list(
                    character_update.get("remove_temporary_conditions")
                ),
                "add_private_notes": cls._normalize_string_list(
                    character_update.get("add_private_notes")
                ),
                "remove_private_notes": cls._normalize_string_list(
                    character_update.get("remove_private_notes")
                ),
                "add_secret_state_refs": cls._normalize_string_list(
                    character_update.get("add_secret_state_refs")
                ),
                "remove_secret_state_refs": cls._normalize_string_list(
                    character_update.get("remove_secret_state_refs")
                ),
            }
            if any(value for key, value in status_payload.items() if key != "actor_id"):
                effects.status_effects.append(StatusEffect.model_validate(status_payload))
        return effects

    @staticmethod
    def _has_legacy_effect_payload(structured_action: dict[str, Any]) -> bool:
        return any(
            key in structured_action
            for key in (
                "scene_transition",
                "clue_updates",
                "visibility_effects",
                "character_updates",
            )
        )

    @staticmethod
    def _normalize_effect_list(value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    @staticmethod
    def _merge_action_effects(base_effects: ActionEffects, extra_effects: ActionEffects) -> ActionEffects:
        merged = base_effects.model_copy(deep=True)
        merged.scene_transitions.extend(extra_effects.scene_transitions)
        merged.clue_state_effects.extend(extra_effects.clue_state_effects)
        merged.character_stat_effects.extend(extra_effects.character_stat_effects)
        merged.inventory_effects.extend(extra_effects.inventory_effects)
        merged.financial_effects.extend(extra_effects.financial_effects)
        merged.visibility_effects.extend(extra_effects.visibility_effects)
        merged.status_effects.extend(extra_effects.status_effects)
        merged.npc_state_effects.extend(extra_effects.npc_state_effects)
        return merged

    def _apply_authoritative_action(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        event_type: EventType,
        language: LanguagePreference,
        current_time: datetime,
    ) -> SessionEvent:
        self._ensure_handoff_matches(authoritative_action, language=language)
        luck_mutation_requested = any(
            effect.current_luck is not None or effect.luck_delta is not None
            for effect in authoritative_action.effects.character_stat_effects
        )
        if (
            luck_mutation_requested
            and authoritative_action.structured_action.get("type")
            != DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE
            and authoritative_action.source_type
            != AuthoritativeActionSource.MANUAL_OPERATOR
        ):
            raise ValueError("luck_state_mutation_requires_deterministic_receipt")
        if (
            authoritative_action.effects.financial_effects
            and authoritative_action.source_type
            != AuthoritativeActionSource.MANUAL_OPERATOR
        ):
            raise ValueError("financial_state_mutation_requires_keeper_operator")
        if authoritative_action.effects.npc_state_effects and (
            authoritative_action.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
            or authoritative_action.structured_action.get("type")
            not in {
                "keeper_supervised_npc_state_update",
                KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
            }
        ):
            raise ValueError("npc_state_mutation_requires_keeper_supervised_control")
        authoritative_action.effects = self._expand_effects_with_triggers(
            session=session,
            authoritative_action=authoritative_action,
        )

        applied_effects: list[AppliedEffectRecord] = []
        for effect in authoritative_action.effects.scene_transitions:
            applied_effects.append(
                self._apply_scene_transition_effect(
                    session=session,
                    effect=effect,
                    source_action_id=authoritative_action.action_id,
                    current_time=current_time,
                    language=language,
                )
            )
        for effect in authoritative_action.effects.clue_state_effects:
            applied_effects.append(
                self._apply_clue_state_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )
        for effect in authoritative_action.effects.visibility_effects:
            applied_effects.append(
                self._apply_visibility_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )
        for effect in authoritative_action.effects.character_stat_effects:
            applied_effects.append(
                self._apply_character_stat_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )
        for effect in authoritative_action.effects.financial_effects:
            applied_effects.append(
                self._apply_financial_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )
        for effect in authoritative_action.effects.inventory_effects:
            applied_effects.append(
                self._apply_inventory_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )
        for effect in authoritative_action.effects.status_effects:
            applied_effects.append(
                self._apply_status_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )
        for effect in authoritative_action.effects.npc_state_effects:
            applied_effects.append(
                self._apply_npc_state_effect(
                    session=session,
                    effect=effect,
                    language=language,
                    current_time=current_time,
                )
            )

        authoritative_action.applied_effects = applied_effects
        authoritative_action.applied_beat_transitions = self._update_scenario_progress(
            session=session,
            authoritative_action=authoritative_action,
            applied_effects=applied_effects,
            current_time=current_time,
            language=language,
        )
        self.canonical_state_service.apply_authoritative_action(
            session=session,
            authoritative_action=authoritative_action,
            current_time=current_time,
        )
        execution_records = [
            *[record.summary for record in applied_effects],
            *[transition.summary for transition in authoritative_action.applied_beat_transitions],
        ]
        authoritative_action.execution_summary = "；".join(execution_records) if execution_records else None
        canonical_event = SessionEvent(
            event_type=event_type,
            actor_id=authoritative_action.actor_id,
            actor_type=authoritative_action.actor_type,
            visibility_scope=authoritative_action.visibility_scope,
            visible_to=authoritative_action.visible_to,
            text=authoritative_action.text,
            structured_payload=self._build_authoritative_event_payload(authoritative_action),
            rules_grounding=authoritative_action.rules_grounding,
            is_authoritative=True,
            language_preference=authoritative_action.language_preference,
            created_at=current_time,
        )
        authoritative_action.canonical_event_id = canonical_event.event_id
        session.authoritative_actions.append(authoritative_action)
        session.timeline.append(canonical_event)
        return canonical_event

    def _append_authoritative_fact(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        event_type: EventType,
        current_time: datetime,
    ) -> SessionEvent:
        effects = authoritative_action.effects
        if any(
            (
                effects.scene_transitions,
                effects.clue_state_effects,
                effects.character_stat_effects,
                effects.inventory_effects,
                effects.financial_effects,
                effects.visibility_effects,
                effects.status_effects,
                effects.npc_state_effects,
            )
        ):
            raise ValueError("authoritative facts cannot declare state effects")
        authoritative_action.applied_effects = []
        authoritative_action.applied_beat_transitions = []
        authoritative_action.execution_summary = None
        authoritative_event = SessionEvent(
            event_type=event_type,
            actor_id=authoritative_action.actor_id,
            actor_type=authoritative_action.actor_type,
            visibility_scope=authoritative_action.visibility_scope,
            visible_to=authoritative_action.visible_to,
            text=authoritative_action.text,
            structured_payload=self._build_authoritative_event_payload(authoritative_action),
            is_authoritative=True,
            language_preference=authoritative_action.language_preference,
            created_at=current_time,
        )
        authoritative_action.canonical_event_id = authoritative_event.event_id
        session.authoritative_actions.append(authoritative_action)
        session.timeline.append(authoritative_event)
        return authoritative_event

    @staticmethod
    def _build_authoritative_event_payload(
        authoritative_action: AuthoritativeAction,
    ) -> dict[str, Any]:
        payload = dict(authoritative_action.structured_action)
        payload.update(
            {
                "authoritative_action_id": authoritative_action.action_id,
                "source_type": authoritative_action.source_type.value,
                "effects": authoritative_action.effects.model_dump(mode="json"),
                "effect_contract_origin": authoritative_action.effect_contract_origin.value,
                "applied_effects": [
                    effect.model_dump(mode="json") for effect in authoritative_action.applied_effects
                ],
                "applied_beat_transitions": [
                    transition.model_dump(mode="json")
                    for transition in authoritative_action.applied_beat_transitions
                ],
                "execution_summary": authoritative_action.execution_summary,
            }
        )
        if authoritative_action.review_id is not None:
            payload["review_id"] = authoritative_action.review_id
        if authoritative_action.draft_id is not None:
            payload["draft_id"] = authoritative_action.draft_id
        if authoritative_action.review_summary is not None:
            payload["review_summary"] = authoritative_action.review_summary
        if authoritative_action.rules_grounding is not None:
            payload["rules_grounding"] = authoritative_action.rules_grounding.model_dump(mode="json")
        return payload

    def _expand_effects_with_triggers(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
    ) -> ActionEffects:
        trigger_effects = self._build_trigger_effects(
            session=session,
            authoritative_action=authoritative_action,
        )
        return self._merge_action_effects(authoritative_action.effects, trigger_effects)

    def _build_trigger_effects(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
    ) -> ActionEffects:
        action_type = authoritative_action.structured_action.get("type")
        if not isinstance(action_type, str) or not action_type.strip():
            return ActionEffects()

        trigger_effects = ActionEffects()
        existing_targets: set[str] = set()
        for effect in authoritative_action.effects.clue_state_effects:
            if effect.clue_id:
                existing_targets.add(effect.clue_id)
            if effect.clue_title:
                existing_targets.add(effect.clue_title)
        for clue in session.scenario.clues:
            if clue.clue_id in existing_targets or clue.title in existing_targets:
                continue
            for trigger in clue.discovery_triggers:
                if not self._action_matches_trigger(
                    action_type=action_type,
                    required_topic=trigger.required_topic,
                    rules_grounding=authoritative_action.rules_grounding,
                    trigger_action_types=trigger.action_types,
                ):
                    continue
                trigger_effects.clue_state_effects.append(
                    self._build_triggered_clue_effect(
                        clue=clue,
                        actor_id=authoritative_action.actor_id,
                        status=trigger.status_on_discovery,
                        reveal_to_party=trigger.reveal_to.value == "party",
                        assign_to_actor=trigger.assign_to_actor,
                        discovered_via=trigger.discovered_via or action_type.strip(),
                    )
                )
                existing_targets.add(clue.clue_id)
                existing_targets.add(clue.title)
                break
            if clue.clue_id in existing_targets or clue.title in existing_targets:
                continue
            for trigger in clue.fail_forward_triggers:
                if not self._action_matches_trigger(
                    action_type=action_type,
                    required_topic=trigger.required_topic,
                    rules_grounding=authoritative_action.rules_grounding,
                    trigger_action_types=trigger.action_types,
                ):
                    continue
                trigger_effects.clue_state_effects.append(
                    self._build_triggered_clue_effect(
                        clue=clue,
                        actor_id=authoritative_action.actor_id,
                        status=trigger.fallback_status,
                        reveal_to_party=trigger.reveal_to.value == "party",
                        assign_to_actor=trigger.assign_to_actor,
                        discovered_via=trigger.discovered_via,
                        activate_fail_forward=True,
                    )
                )
                existing_targets.add(clue.clue_id)
                existing_targets.add(clue.title)
                break
        return trigger_effects

    @staticmethod
    def _build_triggered_clue_effect(
        *,
        clue: ScenarioClue,
        actor_id: str,
        status: ClueProgressState,
        reveal_to_party: bool,
        assign_to_actor: bool,
        discovered_via: str,
        activate_fail_forward: bool = False,
    ) -> ClueStateEffect:
        if reveal_to_party:
            return ClueStateEffect(
                clue_id=clue.clue_id,
                status=status,
                add_discovered_by=[actor_id],
                add_owner_actor_ids=[actor_id] if assign_to_actor else [],
                discovered_via=discovered_via,
                share_with_party=True,
                activate_fail_forward=activate_fail_forward,
            )
        return ClueStateEffect(
            clue_id=clue.clue_id,
            status=status,
            add_discovered_by=[actor_id],
            add_owner_actor_ids=[actor_id] if assign_to_actor else [],
            discovered_via=discovered_via,
            private_to_actor_ids=[actor_id],
            activate_fail_forward=activate_fail_forward,
        )

    def _action_matches_trigger(
        self,
        *,
        action_type: str,
        required_topic: str | None,
        rules_grounding: RuleGroundingSummary | None,
        trigger_action_types: list[str],
    ) -> bool:
        normalized_action_type = action_type.strip().lower()
        normalized_trigger_types = [item.strip().lower() for item in trigger_action_types if item.strip()]
        if normalized_trigger_types and normalized_action_type not in normalized_trigger_types:
            return False
        return self._rules_topic_matches(required_topic, rules_grounding)

    @staticmethod
    def _rules_topic_matches(
        required_topic: str | None,
        rules_grounding: RuleGroundingSummary | None,
    ) -> bool:
        if required_topic is None:
            return True
        if rules_grounding is None:
            return False
        if rules_grounding.deterministic_handoff_topic == required_topic:
            return True
        return required_topic in rules_grounding.matched_topics

    def _ensure_handoff_matches(
        self,
        authoritative_action: AuthoritativeAction,
        *,
        language: LanguagePreference,
    ) -> None:
        required_handoff_topic = authoritative_action.structured_action.get("required_handoff_topic")
        if not isinstance(required_handoff_topic, str) or not required_handoff_topic.strip():
            return
        actual_topic = (
            authoritative_action.rules_grounding.deterministic_handoff_topic
            if authoritative_action.rules_grounding is not None
            else None
        )
        if actual_topic != required_handoff_topic:
            raise ValueError(
                self._message(
                    "execution_handoff_mismatch",
                    language,
                    expected_topic=required_handoff_topic,
                    actual_topic=actual_topic or "none",
                )
            )

    def _update_scenario_progress(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        applied_effects: list[AppliedEffectRecord],
        current_time: datetime,
        language: LanguagePreference,
    ) -> list[ScenarioBeatTransitionRecord]:
        beats = session.scenario.beats
        progress_state = session.progress_state
        fail_forward_count_before = len(
            progress_state.activated_fail_forward_clues
        )
        transitions = self._collect_fail_forward_progress_transitions(
            session=session,
            authoritative_action=authoritative_action,
            language=language,
        )
        fail_forward_changed = (
            len(progress_state.activated_fail_forward_clues)
            != fail_forward_count_before
        )
        if not beats:
            if fail_forward_changed:
                progress_state.last_updated_at = current_time
            return transitions

        for beat in beats:
            if beat.beat_id in progress_state.completed_beats:
                continue
            block_condition = beat.block_conditions or beat.block_when
            unlock_condition = beat.unlock_conditions or beat.unlock_when
            complete_condition = beat.complete_conditions or beat.complete_when
            if block_condition and self._evaluate_beat_condition(
                session=session,
                authoritative_action=authoritative_action,
                condition=block_condition,
                language=language,
            ):
                if beat.beat_id not in progress_state.blocked_beats:
                    progress_state.blocked_beats.append(beat.beat_id)
                    while beat.beat_id in progress_state.unlocked_beats:
                        progress_state.unlocked_beats.remove(beat.beat_id)
                    transitions.append(
                        self._build_beat_transition_record(
                            beat=beat,
                            transition=ScenarioBeatTransitionType.BLOCKED,
                            summary=self._message("beat_blocked", language, title=beat.title),
                            trigger_action_id=authoritative_action.action_id,
                            reason=self._message("beat_reason_block_conditions_met", language),
                            condition_refs=self._describe_beat_condition(block_condition),
                        )
                    )
                continue

            if beat.beat_id in progress_state.blocked_beats:
                continue
            if beat.beat_id not in progress_state.unlocked_beats and unlock_condition is not None:
                if self._beat_required_clues_satisfied(session, beat) and self._evaluate_beat_condition(
                    session=session,
                    authoritative_action=authoritative_action,
                    condition=unlock_condition,
                    language=language,
                ):
                    progress_state.unlocked_beats.append(beat.beat_id)
                    transitions.append(
                        self._build_beat_transition_record(
                            beat=beat,
                            transition=ScenarioBeatTransitionType.UNLOCKED,
                            summary=self._message("beat_unlocked", language, title=beat.title),
                            trigger_action_id=authoritative_action.action_id,
                            reason=self._message("beat_reason_unlock_conditions_met", language),
                            condition_refs=self._describe_beat_condition(unlock_condition),
                        )
                    )

            if complete_condition is None or beat.beat_id in progress_state.completed_beats:
                continue
            if beat.beat_id not in progress_state.unlocked_beats and progress_state.current_beat != beat.beat_id:
                continue
            if not self._beat_required_clues_satisfied(session, beat):
                continue
            if self._evaluate_beat_condition(
                session=session,
                authoritative_action=authoritative_action,
                condition=complete_condition,
                language=language,
            ):
                progress_state.completed_beats.append(beat.beat_id)
                while beat.beat_id in progress_state.unlocked_beats:
                    progress_state.unlocked_beats.remove(beat.beat_id)
                consequence_refs = self._describe_declared_consequences(beat)
                transitions.append(
                    self._build_beat_transition_record(
                        beat=beat,
                        transition=ScenarioBeatTransitionType.COMPLETED,
                        summary=self._message("beat_completed", language, title=beat.title),
                        trigger_action_id=authoritative_action.action_id,
                        reason=self._message("beat_reason_complete_conditions_met", language),
                        condition_refs=self._describe_beat_condition(complete_condition),
                        consequence_refs=consequence_refs,
                    )
                )
                transitions.extend(
                    self._apply_beat_completion_consequences(
                        session=session,
                        source_beat=beat,
                        authoritative_action=authoritative_action,
                        applied_effects=applied_effects,
                        current_time=current_time,
                        language=language,
                    )
                )

        current_transition, passed_beat_ids = self._refresh_current_beat(
            session,
            trigger_action_id=authoritative_action.action_id,
            language=language,
        )
        if current_transition is not None:
            transitions.append(current_transition)
        expired_prompt_beat_ids = [
            transition.beat_id
            for transition in transitions
            if transition.transition == ScenarioBeatTransitionType.COMPLETED
        ]
        expired_prompt_beat_ids.extend(passed_beat_ids)
        self._auto_dismiss_expired_pending_prompts(
            session,
            expired_beat_ids=expired_prompt_beat_ids,
            source_action_id=authoritative_action.action_id,
            current_time=current_time,
            language=language,
        )
        self._sync_beat_statuses(session)
        if transitions or fail_forward_changed:
            progress_state.last_updated_at = current_time
        if transitions:
            progress_state.transition_history.extend(
                [transition.model_copy(deep=True) for transition in transitions]
            )
        return transitions

    def _collect_fail_forward_progress_transitions(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        language: LanguagePreference,
    ) -> list[ScenarioBeatTransitionRecord]:
        transitions: list[ScenarioBeatTransitionRecord] = []
        for effect in authoritative_action.effects.clue_state_effects:
            if not effect.activate_fail_forward:
                continue
            clue = self._find_clue(
                session,
                clue_id=effect.clue_id,
                clue_title=effect.clue_title,
            )
            if clue is None:
                continue
            transitions.extend(
                self._activate_fail_forward_for_clue(
                    session=session,
                    clue=clue,
                    trigger_action_id=authoritative_action.action_id,
                    language=language,
                )
            )
        return transitions

    def _apply_beat_completion_consequences(
        self,
        *,
        session: SessionState,
        source_beat: ScenarioBeat,
        authoritative_action: AuthoritativeAction,
        applied_effects: list[AppliedEffectRecord],
        current_time: datetime,
        language: LanguagePreference,
    ) -> list[ScenarioBeatTransitionRecord]:
        progress_state = session.progress_state
        transitions: list[ScenarioBeatTransitionRecord] = []
        unlock_beat_ids = list(source_beat.next_beats)
        block_beat_ids: list[str] = []
        fail_forward_refs: list[str] = []
        for consequence in source_beat.consequences:
            unlock_beat_ids.extend(consequence.unlock_beat_ids)
            block_beat_ids.extend(consequence.block_beat_ids)
            fail_forward_refs.extend(consequence.activate_fail_forward_for_clue_ids)
            for reveal_clue in consequence.reveal_clues:
                applied_effects.append(
                    self._apply_clue_state_effect(
                        session=session,
                        effect=ClueStateEffect(
                            clue_id=reveal_clue.clue_id,
                            clue_title=reveal_clue.clue_title,
                            status=reveal_clue.status,
                            share_with_party=reveal_clue.share_with_party,
                            private_to_actor_ids=list(reveal_clue.visible_to_actor_ids),
                            add_owner_actor_ids=list(reveal_clue.owner_actor_ids),
                            add_discovered_by=list(reveal_clue.discovered_by_actor_ids),
                            discovered_via=reveal_clue.discovered_via or f"beat:{source_beat.beat_id}",
                        ),
                        language=language,
                        current_time=current_time,
                    )
                )
            for status_update in consequence.apply_statuses:
                applied_effects.append(
                    self._apply_status_effect(
                        session=session,
                        effect=StatusEffect(
                            actor_id=status_update.actor_id,
                            add_status_effects=list(status_update.add_status_effects),
                            add_temporary_conditions=list(status_update.add_temporary_conditions),
                        ),
                        language=language,
                        current_time=current_time,
                    )
                )
            for note_update in consequence.grant_private_notes:
                applied_effects.append(
                    self._apply_status_effect(
                        session=session,
                        effect=StatusEffect(
                            actor_id=note_update.actor_id,
                            add_private_notes=[note_update.note],
                        ),
                        language=language,
                        current_time=current_time,
                    )
                )
            for revealed_scene in consequence.reveal_scenes:
                scene_ref = revealed_scene.scene_id or revealed_scene.scene_ref
                if scene_ref is None:
                    continue
                scene = self._find_scenario_scene(
                    session.scenario.scenes,
                    scene_id=scene_ref,
                    scene_title=scene_ref,
                )
                if scene is None:
                    continue
                if scene.scene_id in progress_state.revealed_scene_refs:
                    continue
                self._reveal_scene_registry_entry(
                    session=session,
                    scene=scene,
                    source_action_id=authoritative_action.action_id,
                    trigger_reason=self._message(
                        "scene_revealed_by_beat",
                        language,
                        title=source_beat.title,
                    ),
                    current_time=current_time,
                )
                applied_effects.append(
                    AppliedEffectRecord(
                        effect_type="beat_consequence.reveal_scene",
                        target_ref=scene.scene_id,
                        summary=self._message(
                            "execution_scene_revealed",
                            language,
                            scene_ref=scene.scene_id,
                        ),
                    )
                )
            for npc_update in consequence.npc_attitude_updates:
                progress_state.npc_attitudes[npc_update.npc_id] = npc_update.attitude
                applied_effects.append(
                    AppliedEffectRecord(
                        effect_type="beat_consequence.npc_attitude",
                        target_ref=npc_update.npc_id,
                        summary=self._message(
                            "execution_npc_attitude_updated",
                            language,
                            npc_id=npc_update.npc_id,
                            attitude=npc_update.attitude,
                        ),
                    )
                )
            for kp_prompt in consequence.queue_kp_prompts:
                assigned_to = (
                    kp_prompt.assigned_to.strip() if kp_prompt.assigned_to is not None else ""
                )
                if not assigned_to:
                    assigned_to = session.keeper_id
                progress_state.queued_kp_prompts.append(
                    QueuedKPPrompt(
                        prompt_text=kp_prompt.prompt_text,
                        beat_id=source_beat.beat_id,
                        scene_id=kp_prompt.scene_id or session.current_scene.scene_id,
                        source_action_id=authoritative_action.action_id,
                        category=kp_prompt.category,
                        priority=kp_prompt.priority,
                        assigned_to=assigned_to,
                        expires_after_beat=kp_prompt.expires_after_beat,
                        notes=[],
                        status=KeeperPromptStatus.PENDING,
                        trigger_reason=kp_prompt.reason
                        or self._message("kp_prompt_triggered_by_beat", language, title=source_beat.title),
                        created_at=current_time,
                        updated_at=current_time,
                    )
                )
                applied_effects.append(
                    AppliedEffectRecord(
                        effect_type="beat_consequence.kp_prompt",
                        target_ref=source_beat.beat_id,
                        summary=self._message(
                            "execution_kp_prompt_queued",
                            language,
                            title=source_beat.title,
                        ),
                    )
                )
            for objective_mark in consequence.mark_scene_objectives_complete:
                target_beat = source_beat
                if objective_mark.beat_id is not None:
                    target_beat = self._find_beat(session.scenario.beats, objective_mark.beat_id)
                completed_objectives = self._mark_scene_objective_complete(
                    session=session,
                    source_action_id=authoritative_action.action_id,
                    beat_id=target_beat.beat_id if objective_mark.beat_id is not None else source_beat.beat_id,
                    scene_id=objective_mark.scene_id,
                    objective_id=objective_mark.objective_id,
                    objective_label=objective_mark.objective_label
                    or target_beat.scene_objective
                    or target_beat.title,
                    trigger_reason=self._message(
                        "scene_objective_completed_by_beat",
                        language,
                        title=source_beat.title,
                    ),
                    current_time=current_time,
                )
                for objective_label in completed_objectives:
                    applied_effects.append(
                        AppliedEffectRecord(
                            effect_type="beat_consequence.scene_objective",
                            target_ref=target_beat.beat_id,
                            summary=self._message(
                                "execution_scene_objective_completed",
                                language,
                                objective=objective_label,
                            ),
                        )
                    )

        for target_beat_id in dict.fromkeys(unlock_beat_ids):
            if (
                target_beat_id in progress_state.unlocked_beats
                or target_beat_id in progress_state.completed_beats
                or target_beat_id in progress_state.blocked_beats
            ):
                continue
            target_beat = self._find_beat(session.scenario.beats, target_beat_id)
            progress_state.unlocked_beats.append(target_beat_id)
            transitions.append(
                self._build_beat_transition_record(
                    beat=target_beat,
                    transition=ScenarioBeatTransitionType.UNLOCKED,
                    summary=self._message("beat_unlocked", language, title=target_beat.title),
                    trigger_action_id=authoritative_action.action_id,
                    reason=self._message(
                        "beat_reason_followup_unlocked",
                        language,
                        title=source_beat.title,
                    ),
                    consequence_refs=self._describe_followup_unlock(source_beat, target_beat_id),
                )
            )

        for target_beat_id in dict.fromkeys(block_beat_ids):
            if target_beat_id in progress_state.completed_beats or target_beat_id in progress_state.blocked_beats:
                continue
            target_beat = self._find_beat(session.scenario.beats, target_beat_id)
            progress_state.blocked_beats.append(target_beat_id)
            while target_beat_id in progress_state.unlocked_beats:
                progress_state.unlocked_beats.remove(target_beat_id)
            if progress_state.current_beat == target_beat_id:
                progress_state.current_beat = None
            transitions.append(
                self._build_beat_transition_record(
                    beat=target_beat,
                    transition=ScenarioBeatTransitionType.BLOCKED,
                    summary=self._message("beat_blocked", language, title=target_beat.title),
                    trigger_action_id=authoritative_action.action_id,
                    reason=self._message(
                        "beat_reason_followup_blocked",
                        language,
                        title=source_beat.title,
                    ),
                    consequence_refs=[f"block_beat:{target_beat_id}"],
                )
            )

        for clue_ref in dict.fromkeys(fail_forward_refs):
            clue = self._find_clue(session, clue_id=clue_ref, clue_title=clue_ref)
            if clue is None:
                continue
            transitions.extend(
                self._activate_fail_forward_for_clue(
                    session=session,
                    clue=clue,
                    trigger_action_id=authoritative_action.action_id,
                    language=language,
                    fallback_beat=source_beat,
                )
            )
        return transitions

    def _evaluate_beat_condition(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        condition: BeatCondition,
        language: LanguagePreference,
    ) -> bool:
        if condition.all_of:
            return all(
                self._evaluate_beat_condition(
                    session=session,
                    authoritative_action=authoritative_action,
                    condition=nested,
                    language=language,
                )
                for nested in condition.all_of
            )
        if condition.any_of:
            return any(
                self._evaluate_beat_condition(
                    session=session,
                    authoritative_action=authoritative_action,
                    condition=nested,
                    language=language,
                )
                for nested in condition.any_of
            )
        if condition.clue_discovered is not None:
            return self._clue_is_available_for_progression(
                session,
                clue_id=condition.clue_discovered.clue_id,
                clue_title=condition.clue_discovered.clue_title,
            )
        if condition.clue_state is not None:
            return self._clue_matches_condition(
                session,
                clue_id=condition.clue_state.clue_id,
                clue_title=condition.clue_state.clue_title,
                expected_state=condition.clue_state.state,
            )
        if condition.scene_is is not None:
            if (
                condition.scene_is.scene_id is not None
                and session.current_scene.scene_id != condition.scene_is.scene_id
            ):
                return False
            if (
                condition.scene_is.title is not None
                and session.current_scene.title != condition.scene_is.title
            ):
                return False
            if (
                condition.scene_is.phase is not None
                and session.current_scene.phase != condition.scene_is.phase
            ):
                return False
            return True
        if condition.current_scene_in is not None:
            if (
                condition.current_scene_in.scene_ids
                and session.current_scene.scene_id not in condition.current_scene_in.scene_ids
            ):
                return False
            if (
                condition.current_scene_in.titles
                and session.current_scene.title not in condition.current_scene_in.titles
            ):
                return False
            if (
                condition.current_scene_in.phases
                and session.current_scene.phase not in condition.current_scene_in.phases
            ):
                return False
            return True
        if condition.actor_has_status is not None:
            return self._actor_has_status(
                session,
                actor_id=condition.actor_has_status.actor_id,
                status=condition.actor_has_status.status,
            )
        if condition.any_actor_has_status is not None:
            actor_ids = (
                condition.any_actor_has_status.actor_ids
                or [participant.actor_id for participant in session.participants]
            )
            return any(
                self._actor_has_status(
                    session,
                    actor_id=actor_id,
                    status=condition.any_actor_has_status.status,
                )
                for actor_id in actor_ids
            )
        if condition.clue_visible_to_actor is not None:
            clue = self._find_clue(
                session,
                clue_id=condition.clue_visible_to_actor.clue_id,
                clue_title=condition.clue_visible_to_actor.clue_title,
            )
            return clue is not None and self._clue_visible_to_actor(
                clue,
                actor_id=condition.clue_visible_to_actor.actor_id,
            )
        if condition.actor_owns_clue is not None:
            clue = self._find_clue(
                session,
                clue_id=condition.actor_owns_clue.clue_id,
                clue_title=condition.actor_owns_clue.clue_title,
            )
            return clue is not None and condition.actor_owns_clue.actor_id in clue.owner_actor_ids
        if condition.beat_status_is is not None:
            return (
                self._resolve_beat_status(session, condition.beat_status_is.beat_id)
                == condition.beat_status_is.status
            )
        if condition.deterministic_handoff_topic_matches is not None:
            return self._deterministic_handoff_topic_matches(
                condition.deterministic_handoff_topic_matches.topic,
                authoritative_action.rules_grounding,
            )
        if condition.handoff_topic_matches is not None:
            return self._rules_topic_matches(
                condition.handoff_topic_matches.topic,
                authoritative_action.rules_grounding,
            )
        if condition.review_required is not None:
            review_required = (
                authoritative_action.source_type == AuthoritativeActionSource.REVIEWED_DRAFT
            )
            return review_required == condition.review_required.expected
        return False

    def _describe_beat_condition(self, condition: BeatCondition) -> list[str]:
        if condition.all_of:
            refs: list[str] = []
            for nested in condition.all_of:
                refs.extend(self._describe_beat_condition(nested))
            return refs
        if condition.any_of:
            refs: list[str] = []
            for nested in condition.any_of:
                refs.extend(self._describe_beat_condition(nested))
            return refs
        if condition.clue_discovered is not None:
            clue_ref = condition.clue_discovered.clue_id or condition.clue_discovered.clue_title or "unknown"
            return [f"clue_discovered:{clue_ref}"]
        if condition.clue_state is not None:
            clue_ref = condition.clue_state.clue_id or condition.clue_state.clue_title or "unknown"
            return [f"clue_state:{clue_ref}={condition.clue_state.state.value}"]
        if condition.scene_is is not None:
            return [
                "scene_is:"
                f"{condition.scene_is.scene_id or '*'}:"
                f"{condition.scene_is.title or '*'}:"
                f"{condition.scene_is.phase or '*'}"
            ]
        if condition.current_scene_in is not None:
            refs: list[str] = []
            if condition.current_scene_in.scene_ids:
                refs.append(
                    f"current_scene_in_scene_ids:{','.join(condition.current_scene_in.scene_ids)}"
                )
            if condition.current_scene_in.titles:
                refs.append(
                    f"current_scene_in_titles:{','.join(condition.current_scene_in.titles)}"
                )
            if condition.current_scene_in.phases:
                refs.append(
                    f"current_scene_in_phases:{','.join(condition.current_scene_in.phases)}"
                )
            return refs
        if condition.actor_has_status is not None:
            return [f"actor_has_status:{condition.actor_has_status.actor_id}:{condition.actor_has_status.status}"]
        if condition.any_actor_has_status is not None:
            actor_scope = (
                ",".join(condition.any_actor_has_status.actor_ids)
                if condition.any_actor_has_status.actor_ids
                else "*"
            )
            return [f"any_actor_has_status:{actor_scope}:{condition.any_actor_has_status.status}"]
        if condition.clue_visible_to_actor is not None:
            clue_ref = (
                condition.clue_visible_to_actor.clue_id
                or condition.clue_visible_to_actor.clue_title
                or "unknown"
            )
            return [f"clue_visible_to_actor:{condition.clue_visible_to_actor.actor_id}:{clue_ref}"]
        if condition.actor_owns_clue is not None:
            clue_ref = (
                condition.actor_owns_clue.clue_id
                or condition.actor_owns_clue.clue_title
                or "unknown"
            )
            return [f"actor_owns_clue:{condition.actor_owns_clue.actor_id}:{clue_ref}"]
        if condition.beat_status_is is not None:
            return [f"beat_status_is:{condition.beat_status_is.beat_id}:{condition.beat_status_is.status.value}"]
        if condition.deterministic_handoff_topic_matches is not None:
            return [f"deterministic_handoff_topic_matches:{condition.deterministic_handoff_topic_matches.topic}"]
        if condition.handoff_topic_matches is not None:
            return [f"handoff_topic_matches:{condition.handoff_topic_matches.topic}"]
        if condition.review_required is not None:
            return [f"review_required:{str(condition.review_required.expected).lower()}"]
        return []

    @staticmethod
    def _describe_declared_consequences(beat: ScenarioBeat) -> list[str]:
        refs: list[str] = []
        if beat.next_beats:
            refs.extend([f"unlock_beat:{beat_id}" for beat_id in beat.next_beats])
        for consequence in beat.consequences:
            refs.extend([f"unlock_beat:{beat_id}" for beat_id in consequence.unlock_beat_ids])
            refs.extend([f"block_beat:{beat_id}" for beat_id in consequence.block_beat_ids])
            refs.extend(
                [f"activate_fail_forward:{clue_ref}" for clue_ref in consequence.activate_fail_forward_for_clue_ids]
            )
            refs.extend(
                [
                    f"reveal_clue:{reveal_clue.clue_id or reveal_clue.clue_title or 'unknown'}"
                    for reveal_clue in consequence.reveal_clues
                ]
            )
            refs.extend(
                [
                    f"reveal_scene:{scene.scene_id or scene.scene_ref or 'unknown'}"
                    for scene in consequence.reveal_scenes
                ]
            )
            refs.extend([f"apply_status:{status.actor_id}" for status in consequence.apply_statuses])
            refs.extend([f"npc_attitude:{update.npc_id}" for update in consequence.npc_attitude_updates])
            refs.extend([f"grant_private_note:{note.actor_id}" for note in consequence.grant_private_notes])
            refs.extend(
                [f"queue_kp_prompt:{prompt.category or 'general'}" for prompt in consequence.queue_kp_prompts]
            )
            refs.extend(
                [
                    f"mark_scene_objective_complete:{mark.beat_id or beat.beat_id}"
                    for mark in consequence.mark_scene_objectives_complete
                ]
            )
        return refs

    @staticmethod
    def _describe_followup_unlock(source_beat: ScenarioBeat, target_beat_id: str) -> list[str]:
        refs = [f"unlock_beat:{target_beat_id}"]
        if target_beat_id in source_beat.next_beats:
            refs.append(f"next_beat:{source_beat.beat_id}->{target_beat_id}")
        return refs

    @staticmethod
    def _find_scenario_scene(
        scenes: list[ScenarioScene],
        *,
        scene_id: str | None,
        scene_title: str | None,
    ) -> ScenarioScene | None:
        for scene in scenes:
            if scene_id and scene.scene_id == scene_id:
                return scene
            if scene_title and scene.title == scene_title:
                return scene
        return None

    def _reveal_scene_registry_entry(
        self,
        *,
        session: SessionState,
        scene: ScenarioScene,
        source_action_id: str | None,
        trigger_reason: str,
        current_time: datetime,
    ) -> None:
        if not scene.revealed:
            scene.revealed = True
        if scene.scene_id not in session.progress_state.revealed_scene_refs:
            session.progress_state.revealed_scene_refs.append(scene.scene_id)
        self._register_scene_objectives(
            session=session,
            scene=scene,
            source_action_id=source_action_id,
            trigger_reason=trigger_reason,
            current_time=current_time,
        )

    def _register_scene_objectives(
        self,
        *,
        session: SessionState,
        scene: ScenarioScene,
        source_action_id: str | None,
        trigger_reason: str,
        current_time: datetime,
    ) -> None:
        for objective in scene.scene_objectives:
            if any(
                active.objective_id == objective.objective_id
                for active in session.progress_state.active_scene_objectives
            ):
                continue
            session.progress_state.active_scene_objectives.append(
                ActiveSceneObjective(
                    objective_id=objective.objective_id,
                    text=objective.text,
                    scene_id=scene.scene_id,
                    beat_id=objective.beat_id,
                    origin=ObjectiveOrigin.SCENE,
                    source_action_id=source_action_id,
                    trigger_reason=trigger_reason,
                    resolved=False,
                )
            )
            session.progress_state.last_updated_at = current_time

    @staticmethod
    def _scenario_has_scene_objective_for_beat(
        scenario: ScenarioScaffold,
        beat_id: str,
    ) -> bool:
        return any(
            objective.beat_id == beat_id
            for scene in scenario.scenes
            for objective in scene.scene_objectives
        )

    def _register_beat_objective(
        self,
        *,
        session: SessionState,
        beat: ScenarioBeat,
        source_action_id: str | None,
        trigger_reason: str,
    ) -> None:
        if beat.scene_objective is None:
            return
        if self._scenario_has_scene_objective_for_beat(session.scenario, beat.beat_id):
            return
        objective_id = f"beat:{beat.beat_id}"
        if any(active.objective_id == objective_id for active in session.progress_state.active_scene_objectives):
            return
        if beat.scene_objective in session.progress_state.completed_objectives:
            return
        scene_id = (
            session.current_scene.scene_id
            if self._find_scenario_scene(
                session.scenario.scenes,
                scene_id=session.current_scene.scene_id,
                scene_title=session.current_scene.title,
            )
            is not None
            else None
        )
        session.progress_state.active_scene_objectives.append(
            ActiveSceneObjective(
                objective_id=objective_id,
                text=beat.scene_objective,
                scene_id=scene_id,
                beat_id=beat.beat_id,
                origin=ObjectiveOrigin.BEAT_FALLBACK,
                source_action_id=source_action_id,
                trigger_reason=trigger_reason,
                resolved=False,
            )
        )

    @staticmethod
    def _append_completed_objective_label(
        progress_state: ScenarioProgressState,
        objective_label: str,
    ) -> None:
        if objective_label not in progress_state.completed_objectives:
            progress_state.completed_objectives.append(objective_label)
        if objective_label not in progress_state.completed_scene_objectives:
            progress_state.completed_scene_objectives.append(objective_label)

    def _record_completed_objective(
        self,
        *,
        session: SessionState,
        objective_id: str,
        text: str,
        scene_id: str | None,
        beat_id: str | None,
        origin: ObjectiveOrigin,
        source_action_id: str,
        trigger_reason: str | None,
        current_time: datetime,
    ) -> None:
        self._append_completed_objective_label(session.progress_state, text)
        if any(
            record.objective_id == objective_id and record.source_action_id == source_action_id
            for record in session.progress_state.completed_objective_history
        ):
            return
        session.progress_state.completed_objective_history.append(
            CompletedObjectiveRecord(
                objective_id=objective_id,
                text=text,
                scene_id=scene_id,
                beat_id=beat_id,
                origin=origin,
                source_action_id=source_action_id,
                trigger_reason=trigger_reason,
                completed_at=current_time,
            )
        )

    def _mark_scene_objective_complete(
        self,
        *,
        session: SessionState,
        source_action_id: str,
        beat_id: str | None,
        scene_id: str | None,
        objective_id: str | None,
        objective_label: str,
        trigger_reason: str | None,
        current_time: datetime,
    ) -> list[str]:
        completed_labels: list[str] = []
        matched = False
        for objective in session.progress_state.active_scene_objectives:
            if objective.resolved:
                continue
            if objective_id is not None and objective.objective_id != objective_id:
                continue
            if objective_id is None and scene_id is not None and objective.scene_id != scene_id:
                continue
            if objective_id is None and beat_id is not None and objective.beat_id != beat_id:
                continue
            if objective_id is None and objective_label and objective.text != objective_label and objective.beat_id != beat_id:
                continue
            objective.resolved = True
            objective.resolved_by_action_id = source_action_id
            self._record_completed_objective(
                session=session,
                objective_id=objective.objective_id,
                text=objective.text,
                scene_id=objective.scene_id,
                beat_id=objective.beat_id,
                origin=objective.origin,
                source_action_id=source_action_id,
                trigger_reason=trigger_reason or objective.trigger_reason,
                current_time=current_time,
            )
            completed_labels.append(objective.text)
            matched = True
        if matched:
            return completed_labels
        fallback_objective_id = objective_id or f"completed:{beat_id or scene_id or objective_label}"
        self._record_completed_objective(
            session=session,
            objective_id=fallback_objective_id,
            text=objective_label,
            scene_id=scene_id,
            beat_id=beat_id,
            origin=ObjectiveOrigin.BEAT_FALLBACK if beat_id is not None else ObjectiveOrigin.SCENE,
            source_action_id=source_action_id,
            trigger_reason=trigger_reason,
            current_time=current_time,
        )
        return [objective_label]

    @staticmethod
    def _clue_matches_condition(
        session: SessionState,
        *,
        clue_id: str | None,
        clue_title: str | None,
        expected_state: ClueProgressState,
    ) -> bool:
        for clue in session.scenario.clues:
            if clue_id and clue.clue_id == clue_id:
                return clue.status == expected_state
            if clue_title and clue.title == clue_title:
                return clue.status == expected_state
        return False

    @staticmethod
    def _find_clue(
        session: SessionState,
        *,
        clue_id: str | None,
        clue_title: str | None,
    ) -> ScenarioClue | None:
        for clue in session.scenario.clues:
            if clue_id and clue.clue_id == clue_id:
                return clue
            if clue_title and clue.title == clue_title:
                return clue
        return None

    def _clue_is_available_for_progression(
        self,
        session: SessionState,
        *,
        clue_id: str | None,
        clue_title: str | None,
    ) -> bool:
        clue = self._find_clue(session, clue_id=clue_id, clue_title=clue_title)
        if clue is None:
            return False
        if clue.status != ClueProgressState.UNDISCOVERED:
            return True
        return any(
            clue_ref in session.progress_state.activated_fail_forward_clues
            for clue_ref in (clue.clue_id, clue.title)
            if clue_ref
        )

    def _beat_required_clues_satisfied(self, session: SessionState, beat: ScenarioBeat) -> bool:
        if not beat.required_clues:
            return True
        discovered_refs = {
            clue_ref
            for clue in session.scenario.clues
            if clue.status != ClueProgressState.UNDISCOVERED
            for clue_ref in (clue.clue_id, clue.title)
            if clue_ref
        }
        discovered_refs.update(session.progress_state.activated_fail_forward_clues)
        return all(clue_ref in discovered_refs for clue_ref in beat.required_clues)

    def _refresh_current_beat(
        self,
        session: SessionState,
        *,
        trigger_action_id: str,
        language: LanguagePreference,
    ) -> tuple[ScenarioBeatTransitionRecord | None, list[str]]:
        progress_state = session.progress_state
        previous_current_beat = progress_state.current_beat
        if previous_current_beat in progress_state.blocked_beats or previous_current_beat in progress_state.completed_beats:
            progress_state.current_beat = None
        if progress_state.current_beat is None:
            for beat in session.scenario.beats:
                if beat.beat_id in progress_state.unlocked_beats and beat.beat_id not in progress_state.blocked_beats:
                    progress_state.current_beat = beat.beat_id
                    break
        passed_beat_ids: list[str] = []
        if previous_current_beat is not None and progress_state.current_beat != previous_current_beat:
            passed_beat_ids.append(previous_current_beat)
        if progress_state.current_beat == previous_current_beat or progress_state.current_beat is None:
            return None, passed_beat_ids
        current_beat = self._find_beat(session.scenario.beats, progress_state.current_beat)
        self._register_beat_objective(
            session=session,
            beat=current_beat,
            source_action_id=trigger_action_id,
            trigger_reason=self._message("beat_reason_current_selected", language),
        )
        return (
            self._build_beat_transition_record(
                beat=current_beat,
                transition=ScenarioBeatTransitionType.CURRENT,
                summary=self._message("beat_current", language, title=current_beat.title),
                trigger_action_id=trigger_action_id,
                reason=self._message("beat_reason_current_selected", language),
            ),
            passed_beat_ids,
        )

    @staticmethod
    def _find_beat(beats: list[ScenarioBeat], beat_id: str) -> ScenarioBeat:
        for beat in beats:
            if beat.beat_id == beat_id:
                return beat
        raise LookupError(f"beat {beat_id} was not found")

    def _activate_fail_forward_for_clue(
        self,
        *,
        session: SessionState,
        clue: ScenarioClue,
        trigger_action_id: str,
        language: LanguagePreference,
        fallback_beat: ScenarioBeat | None = None,
    ) -> list[ScenarioBeatTransitionRecord]:
        activated_refs = [
            clue_ref
            for clue_ref in (clue.clue_id, clue.title)
            if clue_ref and clue_ref not in session.progress_state.activated_fail_forward_clues
        ]
        if not activated_refs:
            return []
        session.progress_state.activated_fail_forward_clues.extend(activated_refs)
        linked_beats = [
            beat
            for beat in session.scenario.beats
            if any(clue_ref in (*beat.required_clues, *beat.optional_clues) for clue_ref in (clue.clue_id, clue.title) if clue_ref)
        ]
        if not linked_beats and fallback_beat is not None:
            linked_beats = [fallback_beat]
        return [
            self._build_beat_transition_record(
                beat=beat,
                transition=ScenarioBeatTransitionType.FAIL_FORWARD_ACTIVATED,
                summary=self._message(
                    "beat_fail_forward_activated",
                    language,
                    title=beat.title,
                    clue_title=clue.title,
                ),
                trigger_action_id=trigger_action_id,
                reason=self._message("beat_reason_fail_forward_non_blocking", language),
                consequence_refs=[f"activate_fail_forward:{clue.clue_id}"],
            )
            for beat in linked_beats
        ]

    @staticmethod
    def _deterministic_handoff_topic_matches(
        required_topic: str,
        rules_grounding: RuleGroundingSummary | None,
    ) -> bool:
        if rules_grounding is None:
            return False
        return rules_grounding.deterministic_handoff_topic == required_topic

    @staticmethod
    def _sync_beat_statuses(session: SessionState) -> None:
        progress_state = session.progress_state
        for beat in session.scenario.beats:
            if beat.beat_id in progress_state.completed_beats:
                beat.status = ScenarioBeatStatus.COMPLETED
            elif beat.beat_id in progress_state.blocked_beats:
                beat.status = ScenarioBeatStatus.BLOCKED
            elif beat.beat_id == progress_state.current_beat:
                beat.status = ScenarioBeatStatus.CURRENT
            elif beat.beat_id in progress_state.unlocked_beats:
                beat.status = ScenarioBeatStatus.UNLOCKED
            else:
                beat.status = ScenarioBeatStatus.LOCKED

    @staticmethod
    def _build_beat_transition_record(
        *,
        beat: ScenarioBeat,
        transition: ScenarioBeatTransitionType,
        summary: str,
        trigger_action_id: str,
        reason: str | None = None,
        condition_refs: list[str] | None = None,
        consequence_refs: list[str] | None = None,
    ) -> ScenarioBeatTransitionRecord:
        return ScenarioBeatTransitionRecord(
            beat_id=beat.beat_id,
            transition=transition,
            summary=summary,
            trigger_action_id=trigger_action_id,
            reason=reason,
            condition_refs=condition_refs or [],
            consequence_refs=consequence_refs or [],
        )

    @staticmethod
    def _actor_has_status(
        session: SessionState,
        *,
        actor_id: str,
        status: str,
    ) -> bool:
        character_state = session.character_states.get(actor_id)
        if character_state is None:
            return False
        return status in character_state.status_effects or status in character_state.temporary_conditions

    @staticmethod
    def _clue_visible_to_actor(
        clue: ScenarioClue,
        *,
        actor_id: str,
    ) -> bool:
        if clue.visibility_scope == VisibilityScope.SYSTEM_INTERNAL:
            return False
        if clue.visibility_scope == VisibilityScope.PUBLIC:
            return True
        return actor_id in clue.visible_to

    def _resolve_beat_status(
        self,
        session: SessionState,
        beat_id: str,
    ) -> ScenarioBeatStatus:
        if beat_id in session.progress_state.completed_beats:
            return ScenarioBeatStatus.COMPLETED
        if beat_id in session.progress_state.blocked_beats:
            return ScenarioBeatStatus.BLOCKED
        if beat_id == session.progress_state.current_beat:
            return ScenarioBeatStatus.CURRENT
        if beat_id in session.progress_state.unlocked_beats:
            return ScenarioBeatStatus.UNLOCKED
        self._find_beat(session.scenario.beats, beat_id)
        return ScenarioBeatStatus.LOCKED

    @staticmethod
    def _apply_unique_list_delta(
        items: list[str],
        *,
        add_items: list[str],
        remove_items: list[str],
    ) -> None:
        for item in add_items:
            if item not in items:
                items.append(item)
        for item in remove_items:
            while item in items:
                items.remove(item)

    def _sync_character_clue_ownership(
        self,
        session: SessionState,
        clue,
        *,
        current_time: datetime,
    ) -> None:
        for actor_id, character_state in session.character_states.items():
            owns_clue = actor_id in clue.owner_actor_ids
            has_clue = clue.clue_id in character_state.clue_ids
            if owns_clue and not has_clue:
                character_state.clue_ids.append(clue.clue_id)
                character_state.last_updated_at = current_time
            if not owns_clue and has_clue:
                character_state.clue_ids.remove(clue.clue_id)
                character_state.last_updated_at = current_time

    def _normalize_actor_ids_for_session(
        self,
        session: SessionState,
        value: Any,
        *,
        language: LanguagePreference,
    ) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            raw_actor_ids = [value]
        elif isinstance(value, list):
            raw_actor_ids = value
        else:
            raise ValueError(self._message("invalid_actor_list", language))

        valid_actor_ids = {participant.actor_id for participant in session.participants}
        normalized_actor_ids: list[str] = []
        for item in raw_actor_ids:
            if not isinstance(item, str) or not item.strip():
                continue
            actor_id = item.strip()
            if actor_id not in valid_actor_ids:
                raise ValueError(self._message("actor_not_participant", language, actor_id=actor_id))
            if actor_id not in normalized_actor_ids:
                normalized_actor_ids.append(actor_id)
        return normalized_actor_ids

    @staticmethod
    def _resolve_bounded_value(
        *,
        current_value: int,
        absolute_value: Any,
        delta_value: Any,
        lower_bound: int,
        upper_bound: int,
    ) -> int:
        resolved_value = current_value
        if isinstance(absolute_value, int):
            resolved_value = absolute_value
        if isinstance(delta_value, int):
            resolved_value += delta_value
        return max(lower_bound, min(upper_bound, resolved_value))

    @staticmethod
    def _clue_status_label(status: ClueProgressState) -> str:
        return {
            ClueProgressState.UNDISCOVERED: "未发现",
            ClueProgressState.DISCOVERED: "已发现",
            ClueProgressState.PARTIALLY_UNDERSTOOD: "部分理解",
            ClueProgressState.SHARED_WITH_PARTY: "已共享给全队",
            ClueProgressState.PRIVATE_TO_ACTOR: "仅对特定角色可见",
        }[status]

    @staticmethod
    def _kp_prompt_status_label(
        status: KeeperPromptStatus,
        language: LanguagePreference,
    ) -> str:
        if language == LanguagePreference.ZH_CN:
            return {
                KeeperPromptStatus.PENDING: "待处理",
                KeeperPromptStatus.ACKNOWLEDGED: "已确认",
                KeeperPromptStatus.DISMISSED: "已忽略",
                KeeperPromptStatus.COMPLETED: "已完成",
            }[status]
        return {
            KeeperPromptStatus.PENDING: "pending",
            KeeperPromptStatus.ACKNOWLEDGED: "acknowledged",
            KeeperPromptStatus.DISMISSED: "dismissed",
            KeeperPromptStatus.COMPLETED: "completed",
        }[status]

    @staticmethod
    def _session_status_label(
        status: SessionStatus,
        language: LanguagePreference,
    ) -> str:
        if language == LanguagePreference.ZH_CN:
            return {
                SessionStatus.PLANNED: "计划中",
                SessionStatus.ACTIVE: "进行中",
                SessionStatus.PAUSED: "已暂停",
                SessionStatus.COMPLETED: "已完成",
            }[status]
        return {
            SessionStatus.PLANNED: "planned",
            SessionStatus.ACTIVE: "active",
            SessionStatus.PAUSED: "paused",
            SessionStatus.COMPLETED: "completed",
        }[status]

    @staticmethod
    def _combat_end_reason_label(
        reason: CombatEndReason,
        language: LanguagePreference,
    ) -> str:
        if language == LanguagePreference.ZH_CN:
            return {
                CombatEndReason.THREAT_NEUTRALIZED: "威胁已解除",
                CombatEndReason.OPPONENTS_WITHDREW: "对手已撤退",
                CombatEndReason.INVESTIGATORS_WITHDREW: "调查员已撤离",
                CombatEndReason.DEESCALATED: "局势已缓和",
            }[reason]
        return {
            CombatEndReason.THREAT_NEUTRALIZED: "the threat was neutralized",
            CombatEndReason.OPPONENTS_WITHDREW: "the opponents withdrew",
            CombatEndReason.INVESTIGATORS_WITHDREW: "the investigators withdrew",
            CombatEndReason.DEESCALATED: "the situation de-escalated",
        }[reason]

    def _apply_scene_transition_effect(
        self,
        *,
        session: SessionState,
        effect: SceneTransitionEffect,
        source_action_id: str | None,
        current_time: datetime,
        language: LanguagePreference,
    ) -> AppliedEffectRecord:
        if effect.required_current_phase and session.current_scene.phase != effect.required_current_phase:
            raise ValueError(
                self._message(
                    "scene_transition_precondition_failed",
                    language,
                    current_phase=session.current_scene.phase,
                    required_phase=effect.required_current_phase,
                )
            )
        for clue_id in effect.required_discovered_clue_ids:
            if not self._has_discovered_clue(session, clue_id):
                raise ValueError(
                    self._message("scene_transition_missing_clue", language, clue_id=clue_id)
                )
        old_scene_id = session.current_scene.scene_id
        scene_registry_entry = self._find_scenario_scene(
            session.scenario.scenes,
            scene_id=effect.scene_id,
            scene_title=effect.title,
        )
        update_values = {
            key: value.strip()
            for key, value in {
                "scene_id": scene_registry_entry.scene_id if scene_registry_entry is not None else None,
                "title": (
                    effect.title
                    if effect.title is not None
                    else scene_registry_entry.title if scene_registry_entry is not None else None
                ),
                "summary": (
                    effect.summary
                    if effect.summary is not None
                    else scene_registry_entry.summary if scene_registry_entry is not None else None
                ),
                "phase": (
                    effect.phase
                    if effect.phase is not None
                    else scene_registry_entry.phase if scene_registry_entry is not None else None
                ),
            }.items()
            if (isinstance(value, str) and value.strip())
            or (key == "scene_id" and isinstance(value, str) and value.strip())
        }
        if not update_values:
            raise ValueError(self._message("invalid_scene_transition", language))
        session.current_scene = SceneState.model_validate(
            {
                **session.current_scene.model_dump(mode="python"),
                **update_values,
            }
        )
        if scene_registry_entry is not None:
            self._reveal_scene_registry_entry(
                session=session,
                scene=scene_registry_entry,
                source_action_id=source_action_id,
                trigger_reason=self._message(
                    "scene_revealed_by_transition",
                    language,
                    title=scene_registry_entry.title,
                ),
                current_time=current_time,
            )
        self._auto_dismiss_scene_bound_pending_prompts(
            session,
            old_scene_id=old_scene_id,
            new_scene_id=session.current_scene.scene_id,
            source_action_id=source_action_id,
            current_time=current_time,
            language=language,
        )
        summary = self._message(
            "execution_scene_transition",
            language,
            title=session.current_scene.title,
        )
        if effect.consequence_tags:
            summary = (
                f"{summary}（{self._message('scene_transition_consequences', language, tags='、'.join(effect.consequence_tags))}）"
            )
        return AppliedEffectRecord(
            effect_type="scene_transition",
            target_ref=session.current_scene.scene_id,
            summary=summary,
        )

    def _has_discovered_clue(self, session: SessionState, clue_id: str) -> bool:
        for clue in session.scenario.clues:
            if clue.clue_id == clue_id:
                return clue.status != ClueProgressState.UNDISCOVERED
        return False

    def _apply_clue_state_effect(
        self,
        *,
        session: SessionState,
        effect: ClueStateEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        clue = self._find_clue_by_ref(
            session,
            clue_id=effect.clue_id,
            clue_title=effect.clue_title,
            language=language,
        )
        if effect.status is not None:
            clue.status = effect.status
        if effect.visibility_scope is not None:
            clue.visibility_scope = effect.visibility_scope
        if effect.visible_to:
            clue.visible_to = self._normalize_actor_ids_for_session(
                session,
                effect.visible_to,
                language=language,
            )
        self._apply_unique_list_delta(
            clue.visible_to,
            add_items=self._normalize_actor_ids_for_session(
                session,
                effect.add_visible_to,
                language=language,
            ),
            remove_items=self._normalize_actor_ids_for_session(
                session,
                effect.remove_visible_to,
                language=language,
            ),
        )
        if effect.discovered_by:
            clue.discovered_by = self._normalize_actor_ids_for_session(
                session,
                effect.discovered_by,
                language=language,
            )
        self._apply_unique_list_delta(
            clue.discovered_by,
            add_items=self._normalize_actor_ids_for_session(
                session,
                effect.add_discovered_by,
                language=language,
            ),
            remove_items=self._normalize_actor_ids_for_session(
                session,
                effect.remove_discovered_by,
                language=language,
            ),
        )
        if effect.owner_actor_ids:
            clue.owner_actor_ids = self._normalize_actor_ids_for_session(
                session,
                effect.owner_actor_ids,
                language=language,
            )
        self._apply_unique_list_delta(
            clue.owner_actor_ids,
            add_items=self._normalize_actor_ids_for_session(
                session,
                effect.add_owner_actor_ids,
                language=language,
            ),
            remove_items=self._normalize_actor_ids_for_session(
                session,
                effect.remove_owner_actor_ids,
                language=language,
            ),
        )
        if effect.discovered_via:
            clue.discovered_via = effect.discovered_via
        elif effect.activate_fail_forward:
            clue.discovered_via = clue.discovered_via or "fail_forward"

        if effect.activate_fail_forward and effect.status is None:
            clue.status = ClueProgressState.PARTIALLY_UNDERSTOOD
        if effect.share_with_party:
            clue.status = ClueProgressState.SHARED_WITH_PARTY
            clue.visibility_scope = VisibilityScope.PUBLIC
            clue.visible_to = []
        else:
            private_actor_ids = self._normalize_actor_ids_for_session(
                session,
                effect.private_to_actor_ids,
                language=language,
            )
            if private_actor_ids:
                clue.status = ClueProgressState.PRIVATE_TO_ACTOR
                clue.visibility_scope = (
                    VisibilityScope.INVESTIGATOR_PRIVATE
                    if len(private_actor_ids) == 1
                    else VisibilityScope.SHARED_SUBSET
                )
                clue.visible_to = private_actor_ids

        if clue.discovered_by and clue.status == ClueProgressState.UNDISCOVERED:
            clue.status = ClueProgressState.DISCOVERED
        if clue.status == ClueProgressState.SHARED_WITH_PARTY:
            clue.visibility_scope = VisibilityScope.PUBLIC
            clue.visible_to = []
        if clue.status == ClueProgressState.PRIVATE_TO_ACTOR and not clue.visible_to:
            clue.visible_to = list(clue.owner_actor_ids or clue.discovered_by)
            if clue.visible_to:
                clue.visibility_scope = (
                    VisibilityScope.INVESTIGATOR_PRIVATE
                    if len(clue.visible_to) == 1
                    else VisibilityScope.SHARED_SUBSET
                )

        clue.last_updated_at = current_time
        self._sync_character_clue_ownership(session, clue, current_time=current_time)
        return AppliedEffectRecord(
            effect_type="clue_state",
            target_ref=clue.clue_id,
            summary=self._message(
                "execution_clue_updated",
                language,
                title=clue.title,
                status=self._clue_status_label(clue.status),
            ),
        )

    def _apply_visibility_effect(
        self,
        *,
        session: SessionState,
        effect: VisibilityEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        if effect.target_kind != VisibilityEffectTarget.CLUE:
            raise ValueError(self._message("invalid_visibility_effect", language))
        clue = self._find_clue_by_ref(
            session,
            clue_id=effect.target_id,
            clue_title=effect.target_title,
            language=language,
        )
        if effect.visibility_scope is not None:
            clue.visibility_scope = effect.visibility_scope
        if effect.visible_to:
            clue.visible_to = self._normalize_actor_ids_for_session(
                session,
                effect.visible_to,
                language=language,
            )
        self._apply_unique_list_delta(
            clue.visible_to,
            add_items=self._normalize_actor_ids_for_session(
                session,
                effect.add_visible_to,
                language=language,
            ),
            remove_items=self._normalize_actor_ids_for_session(
                session,
                effect.remove_visible_to,
                language=language,
            ),
        )
        clue.last_updated_at = current_time
        return AppliedEffectRecord(
            effect_type="visibility",
            target_ref=clue.clue_id,
            summary=self._message("execution_visibility_updated", language, title=clue.title),
        )

    def _apply_character_stat_effect(
        self,
        *,
        session: SessionState,
        effect: CharacterStatEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        participant = self._get_participant(session, effect.actor_id, language=language)
        character_state = self._ensure_character_state(
            session,
            actor_id=effect.actor_id,
            current_time=current_time,
            language=language,
        )
        character_state.current_hit_points = self._resolve_bounded_value(
            current_value=character_state.current_hit_points,
            absolute_value=effect.current_hit_points,
            delta_value=effect.hp_delta,
            lower_bound=0,
            upper_bound=participant.character.max_hit_points,
        )
        magic_points_before = character_state.current_magic_points
        character_state.current_magic_points = self._resolve_bounded_value(
            current_value=character_state.current_magic_points,
            absolute_value=effect.current_magic_points,
            delta_value=effect.mp_delta,
            lower_bound=0,
            upper_bound=participant.character.max_magic_points,
        )
        if character_state.current_magic_points != magic_points_before:
            self._anchor_magic_point_recovery_to_current_world_time(
                session=session,
                character_state=character_state,
            )
        character_state.current_sanity = self._resolve_bounded_value(
            current_value=character_state.current_sanity,
            absolute_value=effect.current_sanity,
            delta_value=effect.san_delta,
            lower_bound=0,
            upper_bound=99,
        )
        character_state.current_luck = self._resolve_bounded_value(
            current_value=character_state.current_luck,
            absolute_value=effect.current_luck,
            delta_value=effect.luck_delta,
            lower_bound=0,
            upper_bound=99,
        )
        character_state.last_updated_at = current_time
        return AppliedEffectRecord(
            effect_type="character_stats",
            target_ref=effect.actor_id,
            summary=self._message(
                "execution_character_updated",
                language,
                actor_name=participant.display_name,
            ),
        )

    def _apply_inventory_effect(
        self,
        *,
        session: SessionState,
        effect: InventoryEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        participant = self._get_participant(session, effect.actor_id, language=language)
        character_state = self._ensure_character_state(
            session,
            actor_id=effect.actor_id,
            current_time=current_time,
            language=language,
        )
        self._apply_unique_list_delta(
            character_state.inventory,
            add_items=self._normalize_string_list(effect.add_items),
            remove_items=self._normalize_string_list(effect.remove_items),
        )
        character_state.last_updated_at = current_time
        return AppliedEffectRecord(
            effect_type="inventory",
            target_ref=effect.actor_id,
            summary=self._message(
                "execution_inventory_updated",
                language,
                actor_name=participant.display_name,
            ),
        )

    def _apply_financial_effect(
        self,
        *,
        session: SessionState,
        effect: FinancialEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        participant = self._get_participant(session, effect.actor_id, language=language)
        character_state = self._ensure_character_state(
            session,
            actor_id=effect.actor_id,
            current_time=current_time,
            language=language,
        )
        financial_state = character_state.financial_state
        if financial_state is None:
            raise ValueError("investigator_financial_state_not_available")

        purchase = effect.purchase_record
        expected_cash_after = financial_state.current_cash_cents + effect.cash_delta_cents
        if (
            purchase.cash_before_cents != financial_state.current_cash_cents
            or purchase.cash_after_cents != expected_cash_after
            or purchase.cash_deducted_cents != -effect.cash_delta_cents
            or expected_cash_after < 0
        ):
            raise ValueError("investigator_purchase_financial_effect_mismatch")

        financial_state.current_cash_cents = expected_cash_after
        financial_state.purchase_history.append(purchase)
        financial_state.last_updated_at = current_time
        character_state.last_updated_at = current_time
        return AppliedEffectRecord(
            effect_type="investigator_finance",
            target_ref=effect.actor_id,
            summary=(
                f"{participant.display_name} 的购买已由 Keeper 裁定："
                f"{purchase.item_name}（{format_usd_cents(purchase.price_cents)}）。"
            ),
        )

    def _apply_status_effect(
        self,
        *,
        session: SessionState,
        effect: StatusEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        participant = self._get_participant(session, effect.actor_id, language=language)
        character_state = self._ensure_character_state(
            session,
            actor_id=effect.actor_id,
            current_time=current_time,
            language=language,
        )
        self._apply_unique_list_delta(
            character_state.status_effects,
            add_items=self._normalize_string_list(effect.add_status_effects),
            remove_items=self._normalize_string_list(effect.remove_status_effects),
        )
        self._apply_unique_list_delta(
            character_state.temporary_conditions,
            add_items=self._normalize_string_list(effect.add_temporary_conditions),
            remove_items=self._normalize_string_list(effect.remove_temporary_conditions),
        )
        self._apply_unique_list_delta(
            character_state.private_notes,
            add_items=self._normalize_string_list(effect.add_private_notes),
            remove_items=self._normalize_string_list(effect.remove_private_notes),
        )
        self._apply_unique_list_delta(
            character_state.secret_state_refs,
            add_items=self._normalize_string_list(effect.add_secret_state_refs),
            remove_items=self._normalize_string_list(effect.remove_secret_state_refs),
        )
        character_state.last_updated_at = current_time
        return AppliedEffectRecord(
            effect_type="status",
            target_ref=effect.actor_id,
            summary=self._message(
                "execution_status_updated",
                language,
                actor_name=participant.display_name,
            ),
        )

    def _apply_npc_state_effect(
        self,
        *,
        session: SessionState,
        effect: NpcStateEffect,
        language: LanguagePreference,
        current_time: datetime,
    ) -> AppliedEffectRecord:
        npc = next(
            (item for item in session.scenario.npcs if item.npc_id == effect.npc_id),
            None,
        )
        if npc is None:
            raise LookupError(
                self._message(
                    "keeper_npc_state_not_found",
                    language,
                    npc_id=effect.npc_id,
                )
            )
        session.progress_state.npc_attitudes[effect.npc_id] = effect.stance
        session.progress_state.last_updated_at = current_time
        return AppliedEffectRecord(
            effect_type="npc_state",
            target_ref=effect.npc_id,
            summary=self._message(
                "execution_npc_state_updated",
                language,
                name=npc.name,
            ),
        )

    def _ensure_character_state(
        self,
        session: SessionState,
        *,
        actor_id: str,
        current_time: datetime,
        language: LanguagePreference,
    ) -> SessionCharacterState:
        participant = self._get_participant(session, actor_id, language=language)
        character_state = session.character_states.get(actor_id)
        if character_state is None:
            recovery_anchor = None
            if (
                session.canonical_state is not None
                and session.canonical_state.world_time_state.clock_configured
            ):
                recovery_anchor = (
                    session.canonical_state.world_time_state.elapsed_minutes_total
                )
            character_state = SessionCharacterState(
                actor_id=actor_id,
                current_hit_points=participant.character.max_hit_points,
                current_magic_points=participant.character.max_magic_points,
                current_sanity=participant.character.starting_sanity,
                current_luck=participant.character.starting_luck,
                magic_point_recovery_accounted_through_elapsed_minutes=(
                    recovery_anchor
                ),
                financial_state=self._build_initial_financial_state(
                    participant,
                    current_time=current_time,
                ),
                last_updated_at=current_time,
            )
            session.character_states[actor_id] = character_state
        return character_state

    def _initialize_imported_characters(
        self,
        session: SessionState,
        *,
        current_time: datetime,
        language: LanguagePreference,
    ) -> None:
        for participant in session.participants:
            if participant.imported_character_source_id is None:
                continue
            error_context = {
                "scenario_id": session.scenario.scenario_id,
                "participant_count": len(session.participants),
                "actor_id": participant.actor_id,
                "source_id": participant.imported_character_source_id,
            }
            try:
                source = self._load_character_import_source(
                    participant.imported_character_source_id,
                    language=language,
                )
                self._apply_character_sheet_extraction_to_session(
                    session,
                    actor_id=participant.actor_id,
                    source=source,
                    sync_policy=participant.character_import_sync_policy,
                    force_apply_manual_review=False,
                    current_time=current_time,
                    language=language,
                )
            except LookupError as exc:
                message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                    "character_import_source_not_found",
                    language,
                    source_id=participant.imported_character_source_id,
                )
                raise LookupError(
                    build_structured_error_detail(
                        code="session_start_character_import_source_not_found",
                        message=message,
                        scope="session_start_character_import",
                        **error_context,
                    )
                ) from exc
            except ValueError as exc:
                message = exc.args[0] if exc.args and isinstance(exc.args[0], str) else self._message(
                    "character_import_missing_extraction",
                    language,
                    source_id=participant.imported_character_source_id,
                )
                raise ValueError(
                    build_structured_error_detail(
                        code="session_start_character_import_invalid",
                        message=message,
                        scope="session_start_character_import",
                        **error_context,
                    )
                ) from exc

    def _apply_character_sheet_extraction_to_session(
        self,
        session: SessionState,
        *,
        actor_id: str,
        source: KnowledgeSourceState,
        sync_policy: CharacterImportSyncPolicy,
        force_apply_manual_review: bool,
        current_time: datetime,
        language: LanguagePreference,
    ) -> tuple[SessionCharacterState, CharacterImportSyncReport]:
        extraction = source.character_sheet_extraction
        if extraction is None:
            raise ValueError(
                self._message(
                    "character_import_missing_extraction",
                    language,
                    source_id=source.source_id,
                )
            )
        review = self._get_character_import_review(source, extraction)
        if (
            sync_policy == CharacterImportSyncPolicy.FORCE_REPLACE
            and review.manual_review_required
            and not force_apply_manual_review
        ):
            raise ValueError(self._message("character_import_force_review_required", language))
        participant = self._get_participant(session, actor_id, language=language)
        character_state = self._ensure_character_state(
            session,
            actor_id=actor_id,
            current_time=current_time,
            language=language,
        )
        magic_points_before_sync = character_state.current_magic_points
        had_import_source = character_state.import_source_id is not None
        report = CharacterImportSyncReport(
            policy=sync_policy,
            manual_review_required=review.manual_review_required,
            review_pending=character_state.import_review_pending,
            ambiguous_fields=list(review.ambiguous_fields),
            warnings=list(review.warnings),
            key_field_provenance=self._build_character_import_key_provenance(extraction),
            static_import_field_scope=list(self._STATIC_IMPORT_FIELD_SCOPE),
            session_authoritative_field_scope=list(self._SESSION_AUTHORITATIVE_FIELD_SCOPE),
        )
        if (
            sync_policy == CharacterImportSyncPolicy.INITIALIZE_IF_MISSING
            and had_import_source
        ):
            report.skipped_fields = list(
                dict.fromkeys(
                    [
                        *self._STATIC_IMPORT_FIELD_SCOPE,
                        "character_state.current_hit_points",
                        "character_state.current_magic_points",
                        "character_state.current_sanity",
                        "character_state.current_luck",
                        "character_state.financial_state",
                        "character_state.inventory",
                        "character_state.private_notes",
                        "character_state.secret_state_refs",
                    ]
                )
            )
            character_state.last_import_sync_policy = sync_policy
            character_state.last_import_sync_report = report
            character_state.last_updated_at = current_time
            return character_state, report

        imported_attributes = CharacterAttributes.model_validate(extraction.core_stats)
        participant.display_name = extraction.investigator_name
        participant.imported_character_source_id = source.source_id
        participant.character = participant.character.model_copy(
            update={
                "name": extraction.investigator_name,
                "occupation": extraction.occupation or participant.character.occupation,
                "age": extraction.age or participant.character.age,
                "attributes": imported_attributes,
                "skills": (
                    dict(extraction.skills)
                    if extraction.skills
                    else dict(participant.character.skills)
                ),
                "starting_luck": self._resolve_imported_luck_value(
                    extraction.derived_stats.get("luck"),
                    participant.character.starting_luck,
                ),
                "notes": self._compose_imported_character_notes(extraction),
            }
        )
        report.applied_fields.extend(
            [
                "participant.display_name",
                "participant.character.name",
                "participant.character.occupation",
                "participant.character.age",
                "participant.character.attributes",
                "participant.character.skills",
                "participant.character.starting_luck",
                "participant.character.notes",
                "participant.imported_character_source_id",
                "character_state.core_stat_baseline",
                "character_state.skill_baseline",
                "character_state.import_source_id",
                "character_state.import_template_profile",
                "character_state.import_manual_review_required",
            ]
        )
        character_state.core_stat_baseline = dict(extraction.core_stats)
        character_state.skill_baseline = dict(extraction.skills)
        character_state.import_source_id = source.source_id
        character_state.import_template_profile = extraction.template_profile
        character_state.import_manual_review_required = review.manual_review_required
        character_state.import_review_pending = (
            review.manual_review_required and not force_apply_manual_review
        )

        if sync_policy in {
            CharacterImportSyncPolicy.INITIALIZE_IF_MISSING,
            CharacterImportSyncPolicy.FORCE_REPLACE,
        }:
            character_state.current_hit_points = self._resolve_imported_stat_value(
                extraction.derived_stats.get("hp"),
                participant.character.max_hit_points,
            )
            character_state.current_magic_points = self._resolve_imported_stat_value(
                extraction.derived_stats.get("mp"),
                participant.character.max_magic_points,
            )
            character_state.current_sanity = self._resolve_imported_stat_value(
                extraction.derived_stats.get("san"),
                participant.character.starting_sanity,
            )
            character_state.current_luck = self._resolve_imported_luck_value(
                extraction.derived_stats.get("luck"),
                participant.character.starting_luck,
            )
            report.applied_fields.extend(
                [
                    "character_state.current_hit_points",
                    "character_state.current_magic_points",
                    "character_state.current_sanity",
                    "character_state.current_luck",
                ]
            )
        else:
            report.skipped_fields.extend(
                [
                    "character_state.current_hit_points",
                    "character_state.current_magic_points",
                    "character_state.current_sanity",
                    "character_state.current_luck",
                ]
            )
        if character_state.current_magic_points != magic_points_before_sync:
            self._anchor_magic_point_recovery_to_current_world_time(
                session=session,
                character_state=character_state,
            )

        imported_financial_profile = self._financial_profile_from_import_metadata(
            extraction
        )
        if imported_financial_profile is not None:
            if sync_policy in {
                CharacterImportSyncPolicy.INITIALIZE_IF_MISSING,
                CharacterImportSyncPolicy.FORCE_REPLACE,
            }:
                character_state.financial_state = self._financial_state_from_profile(
                    imported_financial_profile,
                    current_time=current_time,
                )
                report.applied_fields.append("character_state.financial_state")
            else:
                report.skipped_fields.append("character_state.financial_state")

        imported_private_notes = self._build_import_private_notes(extraction)
        imported_secret_refs = self._build_import_secret_state_refs(
            source_id=source.source_id,
            extraction=extraction,
            existing_refs=character_state.secret_state_refs,
            refresh_existing=sync_policy == CharacterImportSyncPolicy.FORCE_REPLACE,
        )
        if sync_policy in {
            CharacterImportSyncPolicy.INITIALIZE_IF_MISSING,
            CharacterImportSyncPolicy.FORCE_REPLACE,
        }:
            character_state.inventory = list(extraction.starting_inventory)
            character_state.private_notes = imported_private_notes
            character_state.secret_state_refs = imported_secret_refs
            report.applied_fields.extend(
                [
                    "character_state.inventory",
                    "character_state.private_notes",
                    "character_state.secret_state_refs",
                ]
            )
        elif sync_policy == CharacterImportSyncPolicy.REFRESH_WITH_MERGE:
            self._apply_unique_list_delta(
                character_state.inventory,
                add_items=list(extraction.starting_inventory),
                remove_items=[],
            )
            self._apply_unique_list_delta(
                character_state.private_notes,
                add_items=imported_private_notes,
                remove_items=[],
            )
            self._apply_unique_list_delta(
                character_state.secret_state_refs,
                add_items=imported_secret_refs,
                remove_items=[],
            )
            report.applied_fields.extend(
                [
                    "character_state.inventory",
                    "character_state.private_notes",
                    "character_state.secret_state_refs",
                ]
            )
        else:
            report.skipped_fields.extend(
                [
                    "character_state.inventory",
                    "character_state.private_notes",
                    "character_state.secret_state_refs",
                ]
            )
        report.skipped_fields.extend(
            [
                "character_state.status_effects",
                "character_state.temporary_conditions",
                "character_state.clue_ids",
            ]
        )
        report.review_pending = character_state.import_review_pending
        report.applied_fields = list(dict.fromkeys(report.applied_fields))
        report.skipped_fields = list(dict.fromkeys(report.skipped_fields))
        character_state.last_import_sync_policy = sync_policy
        character_state.last_import_sync_report = report
        character_state.last_updated_at = current_time
        return character_state, report

    @staticmethod
    def _anchor_magic_point_recovery_to_current_world_time(
        *,
        session: SessionState,
        character_state: SessionCharacterState,
    ) -> None:
        canonical_state = session.canonical_state
        if canonical_state is None or not canonical_state.world_time_state.clock_configured:
            return
        character_state.magic_point_recovery_accounted_through_elapsed_minutes = (
            canonical_state.world_time_state.elapsed_minutes_total
        )

    @staticmethod
    def _financial_profile_from_import_metadata(
        extraction: CharacterSheetExtraction,
    ) -> InvestigatorFinancialProfile | None:
        metadata = extraction.source_metadata
        if metadata.get("creation_status") != "keeper_confirmed":
            return None
        if metadata.get("credit_rating_review_status") not in {
            "verified",
            "keeper_override",
        }:
            return None
        try:
            era = InvestigatorFinancialEra(metadata["financial_era"])
            credit_rating = int(metadata["credit_rating"])
            profile = calculate_investigator_financial_profile(
                credit_rating=credit_rating,
                era=era,
            )
            expected_values = {
                "living_standard": profile.living_standard.value,
                "cash_cents": str(profile.cash_cents),
                "other_assets_cents": str(profile.other_assets_cents),
                "other_assets_open_ended": str(
                    profile.other_assets_open_ended
                ).lower(),
                "spending_level_cents": str(profile.spending_level_cents),
            }
            if any(
                metadata.get(key) != expected
                for key, expected in expected_values.items()
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("invalid_imported_investigator_financial_metadata") from exc
        return profile

    @staticmethod
    def _resolve_character_import_sync_policy(
        sync_policy: CharacterImportSyncPolicy | None,
        *,
        refresh_existing: bool,
    ) -> CharacterImportSyncPolicy:
        if sync_policy is not None:
            return sync_policy
        if refresh_existing:
            return CharacterImportSyncPolicy.REFRESH_WITH_MERGE
        return CharacterImportSyncPolicy.INITIALIZE_IF_MISSING

    @staticmethod
    def _compose_imported_character_notes(
        extraction: CharacterSheetExtraction,
    ) -> str | None:
        note_parts: list[str] = []
        if extraction.background_traits:
            note_parts.append(f"背景摘要：{extraction.background_traits}")
        if extraction.campaign_notes:
            note_parts.append(f"导入备注：{extraction.campaign_notes}")
        return "\n".join(note_parts) if note_parts else None

    @staticmethod
    def _build_import_private_notes(
        extraction: CharacterSheetExtraction,
    ) -> list[str]:
        notes: list[str] = []
        if extraction.background_traits:
            notes.append(f"导入背景：{extraction.background_traits}")
        if extraction.campaign_notes:
            notes.append(f"导入备注：{extraction.campaign_notes}")
        return notes

    @staticmethod
    def _build_import_secret_state_refs(
        *,
        source_id: str,
        extraction: CharacterSheetExtraction,
        existing_refs: list[str],
        refresh_existing: bool,
    ) -> list[str]:
        imported_refs = [f"knowledge_source:{source_id}"]
        if extraction.secrets:
            imported_refs.append(f"knowledge_source:{source_id}:secrets")
        if extraction.template_profile:
            imported_refs.append(f"knowledge_source:{source_id}:template:{extraction.template_profile}")
        if not refresh_existing:
            merged_refs = list(existing_refs)
            for ref in imported_refs:
                if ref not in merged_refs:
                    merged_refs.append(ref)
            return merged_refs
        preserved_refs = [
            ref for ref in existing_refs if not ref.startswith("knowledge_source:")
        ]
        return preserved_refs + imported_refs

    @staticmethod
    def _get_character_import_review(
        source: KnowledgeSourceState,
        extraction: CharacterSheetExtraction,
    ) -> CharacterImportReview:
        if source.character_sheet_review is not None:
            return source.character_sheet_review
        return CharacterImportReview(
            template_profile_used=extraction.template_profile,
            reliably_extracted_fields=[],
            ambiguous_fields=list(extraction.ambiguous_fields),
            manual_review_required=bool(extraction.template_profile or extraction.ambiguous_fields),
            warnings=[],
        )

    @staticmethod
    def _build_character_import_key_provenance(
        extraction: CharacterSheetExtraction,
    ) -> dict[str, CharacterImportFieldSource]:
        key_fields = (
            "investigator_name",
            "occupation",
            "occupation_sequence_id",
            "core_stats.strength",
            "derived_stats.hp",
            "derived_stats.mp",
            "derived_stats.san",
            "derived_stats.luck",
            "starting_inventory",
        )
        provenance: dict[str, CharacterImportFieldSource] = {}
        for field_name in key_fields:
            field_provenance = extraction.field_provenance.get(field_name)
            if field_provenance is None:
                continue
            provenance[field_name] = CharacterImportFieldSource(
                source_workbook=field_provenance.source_workbook,
                source_sheet=field_provenance.source_sheet,
                source_anchor=field_provenance.source_anchor,
            )
        return provenance

    @staticmethod
    def _resolve_imported_stat_value(value: Any, default: int) -> int:
        if isinstance(value, int):
            return max(0, value)
        if isinstance(value, str) and value.lstrip("-").isdigit():
            return max(0, int(value))
        return default

    @staticmethod
    def _resolve_imported_luck_value(value: Any, default: int) -> int:
        return min(99, SessionService._resolve_imported_stat_value(value, default))

    @staticmethod
    def _character_import_requires_manual_review(
        extraction: CharacterSheetExtraction,
    ) -> bool:
        return bool(extraction.template_profile or extraction.ambiguous_fields)

    def _find_clue_by_ref(
        self,
        session: SessionState,
        *,
        clue_id: str | None,
        clue_title: str | None,
        language: LanguagePreference,
    ) -> ScenarioClue:
        for clue in session.scenario.clues:
            if isinstance(clue_id, str) and clue.clue_id == clue_id:
                return clue
            if isinstance(clue_title, str) and clue.title == clue_title:
                return clue
        clue_ref = clue_id or clue_title or "unknown"
        raise ValueError(self._message("clue_not_found", language, clue_ref=clue_ref))

    def _update_behavior_memory(
        self,
        session: SessionState,
        reviewed_action: ReviewedAction,
        current_time: datetime,
    ) -> None:
        if not reviewed_action.learn_from_final:
            return
        if reviewed_action.actor_type != ActorType.INVESTIGATOR:
            return
        participant = self._find_participant(session, reviewed_action.actor_id)
        if participant is None or participant.kind != ParticipantKind.AI:
            return
        precedent = BehaviorPrecedent(
            actor_id=reviewed_action.actor_id,
            source_review_id=reviewed_action.review_id,
            final_text=reviewed_action.final_text,
            final_structured_action=reviewed_action.final_structured_action,
            language_preference=reviewed_action.language_preference,
            created_at=current_time,
        )
        memory = session.behavior_memory.setdefault(reviewed_action.actor_id, [])
        memory.append(precedent)
        session.behavior_memory[reviewed_action.actor_id] = memory[-self.behavior_memory_limit :]

    def _get_behavior_context(
        self,
        session: SessionState,
        actor_id: str,
    ) -> list[BehaviorPrecedent]:
        return session.behavior_memory.get(actor_id, [])[-self.behavior_memory_limit :]

    @staticmethod
    def _financial_state_from_profile(
        profile: InvestigatorFinancialProfile,
        *,
        current_time: datetime,
    ) -> SessionInvestigatorFinancialState:
        return SessionInvestigatorFinancialState(
            era=profile.era,
            credit_rating=profile.credit_rating,
            living_standard=profile.living_standard,
            living_standard_label=profile.living_standard_label,
            current_cash_cents=profile.cash_cents,
            other_assets_cents=profile.other_assets_cents,
            other_assets_open_ended=profile.other_assets_open_ended,
            spending_level_cents=profile.spending_level_cents,
            last_updated_at=current_time,
        )

    @classmethod
    def _build_initial_financial_state(
        cls,
        participant: SessionParticipant,
        *,
        current_time: datetime,
    ) -> SessionInvestigatorFinancialState | None:
        credit_rating = participant.character.skills.get("信用评级")
        if not isinstance(credit_rating, int) or not 0 <= credit_rating <= 99:
            return None
        profile = calculate_investigator_financial_profile(
            credit_rating=credit_rating,
            era=InvestigatorFinancialEra.NINETEEN_TWENTIES,
        )
        return cls._financial_state_from_profile(profile, current_time=current_time)

    @classmethod
    def _build_initial_character_states(
        cls,
        participants: list[SessionParticipant],
        *,
        current_time: datetime,
    ) -> dict[str, SessionCharacterState]:
        return {
            participant.actor_id: SessionCharacterState(
                actor_id=participant.actor_id,
                current_hit_points=participant.character.max_hit_points,
                current_magic_points=participant.character.max_magic_points,
                current_sanity=participant.character.starting_sanity,
                current_luck=participant.character.starting_luck,
                financial_state=cls._build_initial_financial_state(
                    participant,
                    current_time=current_time,
                ),
                last_updated_at=current_time,
            )
            for participant in participants
        }

    @staticmethod
    def _build_initial_progress_state(
        scenario: ScenarioScaffold,
        *,
        current_time: datetime,
    ) -> ScenarioProgressState:
        initially_unlocked = [
            beat.beat_id for beat in scenario.beats if beat.start_unlocked
        ]
        if not initially_unlocked and scenario.beats:
            initially_unlocked = [scenario.beats[0].beat_id]
        return ScenarioProgressState(
            current_beat=initially_unlocked[0] if initially_unlocked else None,
            unlocked_beats=initially_unlocked,
            last_updated_at=current_time,
        )

    def _save_session(
        self,
        session: SessionState,
        *,
        expected_version: int,
        reason: str,
        language: LanguagePreference,
    ) -> None:
        try:
            self.repository.save(
                session,
                reason=reason,
                expected_version=expected_version,
            )
        except ConflictError as exc:
            message_key = (
                "database_temporarily_busy"
                if str(exc) == "database_temporarily_busy"
                else "state_conflict"
            )
            raise ConflictError(self._message(message_key, language)) from exc

    def _resolve_mutation_expected_version(
        self,
        session: SessionState,
        requested_version: int | None,
        *,
        language: LanguagePreference,
    ) -> int:
        if requested_version is None:
            return session.state_version
        if requested_version != session.state_version:
            raise ConflictError(self._message("state_conflict", language))
        return requested_version

    def _append_audit_log(
        self,
        session: SessionState,
        *,
        action: AuditActionType,
        actor_id: str | None,
        subject_id: str | None,
        current_time: datetime,
        details: dict[str, Any],
    ) -> None:
        session.audit_log.append(
            AuditLogEntry(
                action=action,
                actor_id=actor_id,
                subject_id=subject_id,
                session_version=session.state_version,
                details=details,
                created_at=current_time,
            )
        )

    def _classify_draft_metadata(
        self,
        *,
        action_text: str,
        structured_action: dict[str, Any],
    ) -> tuple[RiskLevel, bool, list[str], bool]:
        hinted_risk = self._parse_risk_level(structured_action.get("risk_level"))
        core_clue_flag = bool(structured_action.get("core_clue_flag", False))
        hinted_requires_approval = bool(
            structured_action.get("requires_explicit_approval", False)
        )
        affects_state = self._normalize_string_list(structured_action.get("affects_state"))
        risk_level = hinted_risk or RiskLevel.LOW
        flattened_text = " ".join(
            self._flatten_text_fragments(action_text, structured_action)
        ).lower()

        for marker_text, (state_marker, required_level) in self._SERVER_RISK_MARKERS.items():
            if marker_text not in flattened_text:
                continue
            if state_marker not in affects_state:
                affects_state.append(state_marker)
            if self._RISK_PRIORITY[required_level] > self._RISK_PRIORITY[risk_level]:
                risk_level = required_level

        requires_explicit_approval = hinted_requires_approval or core_clue_flag or risk_level in {
            RiskLevel.HIGH,
            RiskLevel.CRITICAL,
        }
        return risk_level, core_clue_flag, affects_state, requires_explicit_approval

    @staticmethod
    def _parse_risk_level(value: Any) -> RiskLevel | None:
        if not isinstance(value, str):
            return None
        try:
            return RiskLevel(value)
        except ValueError:
            return None

    @classmethod
    def _flatten_text_fragments(cls, action_text: str, value: Any) -> list[str]:
        fragments = [action_text]
        fragments.extend(cls._flatten_value(value))
        return [fragment for fragment in fragments if fragment]

    @classmethod
    def _flatten_value(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            fragments: list[str] = []
            for key, nested_value in value.items():
                fragments.append(str(key))
                fragments.extend(cls._flatten_value(nested_value))
            return fragments
        if isinstance(value, list):
            fragments: list[str] = []
            for nested_value in value:
                fragments.extend(cls._flatten_value(nested_value))
            return fragments
        return [str(value)] if value is not None else []

    @staticmethod
    def _normalize_string_list(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        normalized: list[str] = []
        for item in value:
            if isinstance(item, str) and item and item not in normalized:
                normalized.append(item)
        return normalized

    def _resolve_language(
        self,
        *candidates: LanguagePreference | None,
    ) -> LanguagePreference:
        for candidate in candidates:
            if candidate is not None:
                return candidate
        return self.default_language

    @staticmethod
    def _message(key: str, language: LanguagePreference, **values: object) -> str:
        zh_messages = {
            "opening_scene_title": "开场",
            "session_created": "会话已创建",
            "session_created_detail": "会话已创建：{title}",
            "session_start_invalid": "会话初始化校验失败",
            "player_action_recorded": "已记录玩家行动",
            "player_action_server_managed_type": "该结构化行动类型只能由确定性规则服务创建。",
            "skill_check_recorded": "已完成技能检定",
            "skill_check_session_completed": "本局已结束，当前页面不再进行新的技能检定。",
            "skill_check_no_skills": "当前角色没有可用于快速检定的技能。",
            "skill_check_skill_not_found": "技能“{skill_name}”不在当前角色的可用技能列表中。",
            "combined_skill_check_recorded": "已完成一次组合技能检定",
            "combined_skill_check_session_completed": "本局已结束，当前页面不再进行新的组合技能检定。",
            "combined_skill_check_no_skills": "当前角色没有可用于组合检定的技能。",
            "combined_skill_check_skill_not_found": "组合检定技能“{skill_name}”不在当前角色的可用技能列表中。",
            "combined_skill_check_skill_positive_required": "组合检定技能“{skill_name}”的当前值必须大于 0。",
            "combined_skill_check_keeper_instruction_required": "组合技能检定必须先由 Keeper 指定所用技能，以及任一成功或全部成功的聚合方式。",
            "combined_skill_check_state_conflict": "组合技能检定页面已过期，请刷新后重试。",
            "combined_skill_check_invalid": "组合技能检定请求无效，未进行掷骰或状态变更。",
            "development_phase_active": "当前正在进行幕间成长；请先完成或由 Keeper 关闭成长阶段。",
            "development_phase_opened": "Keeper 已为“{interval_label}”开启幕间成长，共 {actor_count} 位调查员可处理成长勾；可选幸运恢复={luck_recovery_status}。",
            "development_phase_closed": "Keeper 已关闭幕间成长；跳过剩余项目={skipped}。",
            "development_phase_requires_interval": "只有已暂停或已完成的会话才能开启幕间成长。",
            "development_phase_interval_unconfirmed": "Keeper 必须确认本次确为一段游戏、章节或剧本结束后的成长时点。",
            "development_phase_already_open": "当前已有一个幕间成长阶段正在进行。",
            "development_phase_combat_active": "战斗尚未结束，不能开启幕间成长。",
            "development_phase_chase_active": "追逐尚未结束或等待裁定，不能开启幕间成长。",
            "development_phase_pending_damage": "仍有待结算伤害，不能开启幕间成长。",
            "development_phase_pending_review": "仍有 AI 草稿等待 Keeper 审查，不能开启幕间成长。",
            "development_phase_pending_san_check": "仍有待执行的理智检定，不能开启幕间成长。",
            "development_phase_pending_combined_skill_check": "仍有待执行的组合技能检定，不能开启幕间成长。",
            "development_phase_pending_opposed_check": "仍有待执行的对抗检定，不能开启幕间成长。",
            "development_phase_pending_push_check": "仍有未完成的孤注一掷流程，不能开启幕间成长。",
            "development_phase_not_open": "当前没有对该调查员开放的幕间成长阶段。",
            "development_phase_unresolved": "仍有 {mark_count} 个成长勾和 {luck_count} 位调查员尚未处理幸运恢复；如需放弃，必须由 Keeper 明确确认跳过。",
            "development_phase_invalid": "幕间成长请求无效，状态没有改变。",
            "development_human_investigator_required": "只有当前人类调查员本人可以执行自己的幕间成长检定。",
            "development_mark_not_found": "未找到该调查员对应技能的唯一成长勾。",
            "development_skill_not_found": "成长勾对应的技能已不在当前人物卡技能列表中。",
            "skill_development_recorded": "{actor_name} 的{skill_name}成长检定为 {roll}/{skill_before}，技能 {skill_before} → {skill_after}，理智奖励 +{sanity_recovered}。",
            "luck_recovery_recorded": "{actor_name} 的幸运恢复检定为 {roll}/{luck_before}，幸运 {luck_before} → {luck_after}。",
            "luck_recovery_already_completed": "该调查员在本次幕间成长中已经处理过幸运恢复。",
            "luck_recovery_not_enabled": "Keeper 未确认本次为游戏聚会结束，当前幕间阶段未启用可选幸运恢复。",
            "attribute_check_recorded": "已完成属性检定",
            "attribute_check_session_completed": "本局已结束，当前页面不再进行新的属性检定。",
            "attribute_check_attribute_not_found": "属性“{attribute_name}”不在当前角色的基础属性列表中。",
            "luck_spend_recorded": "已精确消耗幸运并记录确定性检定结果",
            "luck_spend_receipt_actor_mismatch": "这条失败检定回执不属于当前调查员。",
            "luck_spend_already_resolved": "这条失败检定已经选择过幸运或孤注一掷，不能重复结算。",
            "luck_spend_state_conflict": "幸运消费页面已过期，请刷新后重试。",
            "luck_spend_receipt_not_found": "未找到原始失败检定回执。",
            "luck_spend_receipt_not_eligible": "只有尚未选择孤注一掷的普通失败技能或属性检定可以消耗幸运。",
            "luck_spend_insufficient_luck": "当前幸运不足以把这次失败调整为普通成功。",
            "luck_spend_session_completed": "本局已结束，当前页面不再接受幸运消费。",
            "luck_spend_invalid": "幸运消费请求参数无效。",
            "push_check_requested": "已提交孤注一掷请求，等待 Keeper 锁定失败后果",
            "push_check_authorized": "Keeper 已批准孤注一掷请求并锁定失败后果",
            "push_check_authorization_cancelled": "Keeper 已撤销孤注一掷授权，未进行重掷",
            "push_check_rejected": "Keeper 已拒绝孤注一掷请求，未进行重掷",
            "push_check_recorded": "已完成一次性孤注一掷重掷",
            "push_check_operator_not_authorized": "只有本局 Keeper 可以批准或拒绝孤注一掷请求。",
            "push_check_receipt_actor_mismatch": "这条失败检定回执不属于当前调查员。",
            "push_check_authorization_actor_mismatch": "这条孤注一掷授权不属于当前调查员。",
            "push_check_already_requested": "这条失败检定已经提交过孤注一掷请求。",
            "push_check_request_already_decided": "这条孤注一掷请求已经由 Keeper 决定。",
            "push_check_authorization_already_consumed": "这条孤注一掷授权已经执行。",
            "push_check_receipt_not_found": "未找到原始失败检定回执。",
            "push_check_receipt_not_eligible": "只有尚未重试的失败技能或属性检定可以孤注一掷。",
            "push_check_request_not_found": "未找到孤注一掷请求。",
            "push_check_authorization_not_found": "未找到 Keeper 的孤注一掷授权。",
            "push_check_expected_version_required": "孤注一掷授权缺少页面状态版本，请刷新后重试。",
            "push_check_state_conflict": "孤注一掷页面已过期，请刷新后重试。",
            "push_check_session_completed": "本局已结束，当前页面不再接受孤注一掷请求或重掷。",
            "push_check_invalid": "孤注一掷请求参数无效。",
            "clue_share_requested": "线索分享请求已提交；可见范围尚未改变，等待 Keeper 决定。",
            "clue_share_approved": "Keeper 已批准定向分享，线索可见范围已更新。",
            "clue_share_rejected": "Keeper 已拒绝线索分享请求，可见范围没有改变。",
            "clue_share_operator_not_authorized": "只有本局 Keeper 可以批准或拒绝线索分享请求。",
            "clue_share_human_investigator_required": "只有当前人类调查员本人可以请求分享自己已知的线索。",
            "clue_share_clue_not_visible": "该线索当前不属于这名调查员的可见信息，不能请求分享。",
            "clue_share_permission_denied": "当前角色无权执行这次线索分享操作。",
            "clue_share_duplicate_pending": "同一线索和目标已有等待 Keeper 决定的分享请求。",
            "clue_share_request_not_found": "未找到对应的线索分享请求。",
            "clue_share_request_already_decided": "这条线索分享请求已经由 Keeper 决定。",
            "clue_share_target_already_visible": "至少一名分享目标已经能看到该线索，请刷新后重新选择。",
            "clue_share_self_target": "不能把自己列为线索分享目标。",
            "clue_share_state_conflict": "线索分享页面已过期，请刷新后重试。",
            "clue_share_session_completed": "本局已结束，当前页面不再接受线索分享请求。",
            "clue_share_session_not_active": "只有进行中的会话可以请求或裁定线索分享。",
            "clue_share_invalid": "线索分享请求参数无效，状态没有改变。",
            "opposed_check_recorded": "已完成对抗检定",
            "opposed_check_session_completed": "本局已结束，当前页面不再进行新的对抗检定。",
            "opposed_check_state_conflict": "对抗检定页面已过期，请刷新后重试。",
            "opposed_check_invalid": "对抗检定请求无效，未记录规则回执或状态后果。",
            "melee_attack_recorded": "已完成近战攻击判定",
            "melee_attack_session_completed": "本局已结束，当前页面不再进行新的近战攻击判定。",
            "melee_attack_invalid": "近战攻击参数无效",
            "ranged_attack_recorded": "已完成远程攻击判定",
            "ranged_attack_session_completed": "本局已结束，当前页面不再进行新的远程攻击判定。",
            "ranged_attack_invalid": "远程攻击参数无效",
            "combat_context_started": "已建立战斗顺序",
            "combat_turn_advanced": "已推进到下一位行动者",
            "combat_context_ended": "战斗已结束：{reason}",
            "combat_context_session_completed": "本局已结束，当前页面不再建立新的战斗顺序。",
            "combat_context_session_not_active": "只有进行中的会话才能建立战斗顺序。",
            "combat_context_invalid": "战斗流程参数无效",
            "combat_context_missing": "当前还没有建立战斗顺序。",
            "combat_context_already_active": "当前战斗仍在进行，不能重复开始。",
            "combat_context_already_resolved": "这场战斗已经结束，不能重复推进或收尾。",
            "combat_context_pending_damage": "仍有待结算伤害（{actor_ids}），请先完成确定性伤害结算。",
            "combat_context_no_participants": "当前没有可加入战斗顺序的参与者。",
            "combat_context_starting_actor_not_found": "起始行动者 {actor_id} 不在当前战斗参与者中。",
            "combat_chase_active": "当前追逐尚未结束，不能同时建立战斗顺序。",
            "chase_started": "已建立 Keeper 监督的追逐",
            "chase_action_recorded": "追逐检定与距离变化已记录，叙事结果仍由 Keeper 确认",
            "chase_decision_recorded": "Keeper 已记录追逐决定",
            "chase_session_completed": "本局已结束，当前页面不再建立追逐。",
            "chase_session_not_active": "只有进行中的会话才能建立或推进追逐。",
            "chase_combat_active": "当前战斗顺序尚未结束，不能同时建立追逐。",
            "chase_already_active": "当前已有一场追逐正在进行或等待 Keeper 决定。",
            "chase_quarry_not_found": "追逐目标不属于当前场景 NPC 或会话参与者。",
            "chase_quarry_is_pursuer": "追逐目标不能同时列为追逐者。",
            "chase_pursuer_not_found": "追逐者 {actor_id} 不属于当前会话。",
            "chase_pursuer_must_be_human": "追逐者 {actor_id} 必须由真人调查员控制，系统不会替 AI 角色行动。",
            "chase_missing": "当前没有可推进的追逐。",
            "chase_waiting_for_keeper": "追逐已到达边界，正在等待 Keeper 确认、继续或中止。",
            "chase_actor_not_pursuer": "当前调查员不是这场追逐的追逐者。",
            "chase_actor_already_acted": "当前调查员本轮已经完成追逐动作。",
            "chase_action_human_only": "追逐动作必须由真人调查员主动提交。",
            "chase_skill_unusable": "该技能当前数值为 0，不能用于确定性追逐检定。",
            "chase_no_candidate": "当前没有需要 Keeper 裁定的追上或逃脱候选。",
            "chase_decision_mismatch": "Keeper 决定与当前确定性追逐候选不一致。",
            "chase_already_resolved": "这场追逐已经结束，不能重复决定。",
            "chase_max_rounds_reached": "追逐已达到 20 轮安全上限，不能继续延长。",
            "chase_invalid": "追逐启动参数无效。",
            "chase_action_invalid": "追逐动作参数无效。",
            "chase_decision_invalid": "追逐决定参数无效。",
            "damage_resolution_recorded": "已完成伤害结算，目标 HP 已更新",
            "damage_resolution_session_completed": "本局已结束，当前页面不再进行新的伤害结算。",
            "damage_resolution_invalid": "伤害结算参数无效",
            "damage_resolution_requires_hit": "需要先完成一次命中的攻击判定，才能继续结算伤害。",
            "damage_resolution_target_mismatch": "当前待结算伤害的目标与本次提交的目标不一致。",
            "first_aid_recorded": "已完成紧急急救检定",
            "first_aid_session_completed": "本局已结束，当前页面不再进行新的紧急急救。",
            "first_aid_invalid": "紧急急救参数无效",
            "first_aid_skill_not_found": "技能“{skill_name}”不在当前角色的急救/医学列表中。",
            "first_aid_target_not_in_danger": "目标当前不处于需要紧急急救的危险状态。",
            "first_aid_target_deceased": "目标已被确认为死亡，当前不能继续紧急急救。",
            "first_aid_prompt_note_success": "{healer_name} 使用{skill_name}成功，将其稳定为昏迷状态。",
            "first_aid_prompt_note_failure": "{healer_name} 使用{skill_name}失败，目标仍处于危险状态，短时抢救窗口保持开启。",
            "keeper_wound_resolution_invalid": "伤势后续裁定参数无效",
            "keeper_wound_resolution_not_required": "当前角色没有需要 KP 继续裁定的危急伤势。",
            "keeper_wound_resolution_rescue_window_kept": "已继续保留{actor_name}的短时抢救窗口",
            "keeper_wound_resolution_stabilized": "已将{actor_name}稳定为昏迷状态",
            "keeper_wound_resolution_death_confirmed": "已确认{actor_name}死亡",
            "keeper_wound_prompt_note_rescue_window_kept": "KP 已继续保留其短时抢救窗口。",
            "keeper_wound_prompt_note_stabilized": "KP 已将其稳定为昏迷状态。",
            "keeper_wound_prompt_note_death_confirmed": "KP 已确认其死亡。",
            "keeper_wound_recovery_recorded": "Keeper 确认{actor_name}经过 {elapsed_days} 天休养，恢复 {hp_recovered} HP（{hp_before} → {hp_after}）；{wound_status}。",
            "keeper_wound_recovery_still_major": "重伤仍在",
            "keeper_wound_recovery_not_major": "当前不再是重伤",
            "keeper_wound_recovery_invalid": "伤势恢复记录参数无效",
            "keeper_wound_recovery_session_unavailable": "只有进行中或已暂停的会话才能记录伤势恢复。",
            "keeper_wound_recovery_combat_active": "当前战斗尚未结束，不能记录长期伤势恢复。",
            "keeper_wound_recovery_chase_active": "当前追逐尚未结束，不能记录长期伤势恢复。",
            "keeper_wound_recovery_pending_damage": "仍有待结算伤害，必须先完成伤害结算。",
            "keeper_wound_recovery_interval_unconfirmed": "必须由 Keeper 明确确认游戏内休养时间已经经过。",
            "keeper_wound_recovery_target_deceased": "目标已被确认为死亡，不能记录伤势恢复。",
            "keeper_wound_recovery_target_dying": "目标仍处于濒死或抢救窗口，必须先完成急救与伤势裁定。",
            "keeper_wound_recovery_target_unstable": "目标仍处于未稳定昏迷状态，必须先由 Keeper 完成伤势裁定。",
            "keeper_wound_recovery_target_full_hp": "目标当前 HP 已满，不需要记录伤势恢复。",
            "keeper_wound_recovery_regular_options": "一般伤势按每天 1 HP 恢复，不使用休养环境或医学奖励骰。",
            "keeper_wound_recovery_major_requires_week": "重伤恢复必须由 Keeper 按完整 7 天为一个周期记录。",
            "keeper_wound_recovery_caregiver_unqualified": "{caregiver_name}没有可用于本次照护的医学技能。",
            "keeper_mp_recovery_recorded": "Keeper 确认{actor_name}经过 {elapsed_hours} 个游戏内小时，按每小时 {recovery_rate} MP 自然恢复 {mp_recovered} MP（{mp_before} → {mp_after}）。",
            "keeper_mp_recovery_invalid": "魔法值恢复记录参数无效",
            "keeper_mp_recovery_session_unavailable": "只有进行中或已暂停的会话才能记录魔法值自然恢复。",
            "keeper_mp_recovery_combat_active": "当前战斗尚未结束，不能确认小时级自然恢复。",
            "keeper_mp_recovery_chase_active": "当前追逐尚未结束，不能确认小时级自然恢复。",
            "keeper_mp_recovery_pending_damage": "仍有待结算伤害，必须先完成伤害结算。",
            "keeper_mp_recovery_interval_unconfirmed": "必须由 Keeper 明确确认游戏内时间已经经过。",
            "keeper_mp_recovery_target_deceased": "目标已被确认为死亡，不能自然恢复魔法值。",
            "keeper_mp_recovery_target_dying": "目标仍处于濒死或抢救窗口，必须先完成急救与伤势裁定。",
            "keeper_mp_recovery_target_unstable": "目标仍处于未稳定昏迷状态，必须先由 Keeper 完成伤势裁定。",
            "keeper_mp_recovery_target_at_cap": "目标当前 MP 已达到或超过 POW/5 的自然恢复上限。",
            "keeper_mp_recovery_world_clock_required": "游戏内时钟已启用，魔法值恢复必须使用尚未结算的时钟区间。",
            "keeper_mp_recovery_world_clock_unconfigured": "游戏内时钟尚未设置，不能使用时钟结算恢复。",
            "keeper_mp_recovery_world_clock_insufficient": "请求结算 {requested_hours} 小时，但时钟中只有 {available_hours} 个尚未结算的完整小时。",
            "keeper_world_time_initialized": "Keeper 将游戏内时钟设为{clock_label}（{reason}）。",
            "keeper_world_time_advanced": "Keeper 确认经过 {elapsed_label}：{before_label} → {after_label}（{reason}）。",
            "keeper_world_time_session_unavailable": "只有进行中或已暂停的会话才能设置或推进游戏内时钟。",
            "keeper_world_time_combat_active": "当前战斗尚未结束，不能推进场景级游戏时间。",
            "keeper_world_time_chase_active": "当前追逐尚未结束，不能推进场景级游戏时间。",
            "keeper_world_time_pending_damage": "仍有待结算伤害，必须先完成伤害结算。",
            "keeper_world_time_position_unconfirmed": "必须由 Keeper 明确确认初始游戏日和时间。",
            "keeper_world_time_interval_unconfirmed": "必须由 Keeper 明确确认该段游戏内时间已经经过。",
            "keeper_world_time_already_configured": "游戏内时钟已经设置；如需纠正，请回滚到设置前的版本。",
            "keeper_world_time_not_configured": "请先设置游戏内时钟，再推进时间。",
            "keeper_scene_transition_recorded": "Keeper 将当前场景从“{previous_title}”切换到“{current_title}”（{reason}）。",
            "keeper_scene_transition_session_unavailable": "只有进行中或已暂停的会话才能切换当前场景。",
            "keeper_scene_transition_combat_active": "当前战斗尚未结束，必须先结束战斗再切换场景。",
            "keeper_scene_transition_chase_active": "当前追逐尚未结束，必须先结束追逐再切换场景。",
            "keeper_scene_transition_pending_damage": "仍有待结算伤害，必须先完成伤害结算。",
            "keeper_scene_transition_unconfirmed": "必须由 Keeper 明确确认场景切换。",
            "keeper_scene_transition_same_scene": "目标场景已经是当前场景。",
            "keeper_scene_transition_gate_locked": "场景“{title}”尚未开放；如需绕过模组门槛，必须由 Keeper 明确确认 override。",
            "keeper_scene_transition_private_framing_required": "目标场景包含非公开信息；必须填写公开标题和公开描述后才能切换。",
            "keeper_scene_transition_source_not_pending": "所选调查员移动声明不存在、已被裁定，或不属于当前待处理回合。",
            "keeper_scene_transition_source_not_public": "公开场景切换只能绑定公开的调查员声明。",
            "keeper_scene_transition_draft_pending": "所选声明已有待审 AI 草稿；请先批准、编辑或退回草稿。",
            "keeper_scene_transition_push_pending": "所选声明仍有待处理的推动检定；请先完成或取消该规则流程。",
            "keeper_group_skill_check_session_unavailable": "只有进行中或已暂停的会话才能裁定多人检定。",
            "keeper_group_skill_check_unconfirmed": "必须由 Keeper 明确确认多人检定的聚合方式与公开结果。",
            "keeper_group_skill_check_receipt_not_current": "所选检定回执不存在、已失效，或不属于当前待处理回合。",
            "keeper_group_skill_check_skill_required": "多人技能检定只能聚合技能检定回执；属性合力需走单独的人体极限规则。",
            "keeper_group_skill_check_source_not_pending": "所选回执没有对应的当前待裁定调查员声明。",
            "keeper_group_skill_check_source_not_public": "公开多人检定只能绑定公开的调查员声明。",
            "keeper_group_skill_check_draft_pending": "所选声明已有待审 AI 草稿；请先批准、编辑或退回草稿。",
            "keeper_group_skill_check_push_pending": "所选检定仍有待处理的孤注一掷流程；请先完成或取消。",
            "keeper_group_skill_check_receipt_invalid": "所选多人检定回执缺少有效技能、目标值或最终骰点。",
            "keeper_group_skill_check_duplicate_source": "每条调查员声明在一次多人检定中只能使用一次。",
            "keeper_group_skill_check_duplicate_actor": "每名调查员在一次多人检定中只能贡献一份检定回执。",
            "keeper_group_skill_check_same_skill_required": "核心规则的多人技能检定只能聚合同一项技能的回执。",
            "keeper_group_skill_check_resolved": "Keeper 已记录多人技能检定结果并关闭所选调查员声明。",
            "keeper_narration_recorded": "Keeper 已将确认后的叙事写入本局正式历史。",
            "keeper_narration_session_unavailable": "只有进行中或已暂停的会话才能记录 Keeper 正式叙事。",
            "keeper_narration_unconfirmed": "必须由 Keeper 明确确认这段文字立即进入正式历史。",
            "keeper_narration_recipient_invalid": "私密叙事目标 {actor_id} 不是本局调查员。",
            "dice_backend_unavailable": "当前可选判定后端不可用，且没有安全的本地回退可用。",
            "combined_skill_prompt_operator_not_authorized": "只有本局 Keeper 可以发起或取消组合技能检定请求。",
            "combined_skill_prompt_session_not_active": "只有进行中的会话可以发起或执行 Keeper 组合技能检定请求。",
            "combined_skill_prompt_source_not_pending": "这条玩家行动已不再等待规则检定，未进行掷骰或状态变更。",
            "combined_skill_prompt_source_mismatch": "组合技能检定必须绑定目标调查员当前未解决的公开行动。",
            "combined_skill_prompt_draft_pending": "这条行动已有 AI 草稿等待审查，不能同时发起组合技能检定。",
            "combined_skill_prompt_receipt_exists": "这条行动已经有确定性规则检定回执。",
            "combined_skill_prompt_already_pending": "该调查员已有一条待执行的组合技能检定请求。",
            "combined_skill_prompt_competing_rule_prompt": "该调查员已有待执行的对抗检定请求；请先执行或取消现有规则请求。",
            "combined_skill_prompt_skill_not_found": "Keeper 选择的技能不在目标调查员当前人物卡中。",
            "combined_skill_prompt_skill_positive_required": "Keeper 选择的组合检定技能当前值必须大于 0。",
            "combined_skill_prompt_already_closed": "这条组合技能检定请求已经执行或取消。",
            "combined_skill_prompt_not_found": "未找到指定的组合技能检定请求。",
            "combined_skill_prompt_target_mismatch": "这条组合技能检定请求不属于当前调查员。",
            "combined_skill_prompt_expected_version_required": "组合技能检定请求缺少页面状态版本，请刷新后重试。",
            "combined_skill_prompt_state_conflict": "组合技能检定请求页面已过期或源行动已关闭，请刷新后重试。",
            "combined_skill_prompt_recorded": "已为目标调查员创建一次性组合技能检定请求",
            "combined_skill_prompt_cancelled": "已取消组合技能检定请求，未进行掷骰或状态变更",
            "combined_skill_prompt_invalid": "Keeper 组合技能检定请求无效，未进行掷骰或状态变更",
            "opposed_check_prompt_operator_not_authorized": "只有本局 Keeper 可以发起或取消对抗检定请求。",
            "opposed_check_prompt_session_not_active": "只有进行中的会话可以发起或执行 Keeper 对抗检定请求。",
            "opposed_check_prompt_human_investigator_required": "Keeper 对抗检定请求只能发给当前真人调查员。",
            "opposed_check_prompt_source_not_pending": "这条玩家行动已不再等待规则检定，未进行掷骰或状态变更。",
            "opposed_check_prompt_source_mismatch": "对抗检定必须绑定目标调查员当前未解决的公开行动。",
            "opposed_check_prompt_draft_pending": "这条行动已有 AI 草稿等待审查，不能同时发起对抗检定。",
            "opposed_check_prompt_receipt_exists": "这条行动已经有确定性规则检定回执。",
            "opposed_check_prompt_already_pending": "该调查员已有一条待执行的对抗检定请求。",
            "opposed_check_prompt_competing_rule_prompt": "该调查员已有待执行的组合技能检定请求；请先执行或取消现有规则请求。",
            "opposed_check_prompt_skill_not_found": "Keeper 选择的技能不在目标调查员当前人物卡中。",
            "opposed_check_prompt_skill_positive_required": "Keeper 选择的对抗技能当前值必须大于 0。",
            "opposed_check_prompt_attribute_not_found": "Keeper 选择的属性不在目标调查员当前人物卡中。",
            "opposed_check_prompt_already_closed": "这条对抗检定请求已经执行或取消。",
            "opposed_check_prompt_not_found": "未找到指定的对抗检定请求。",
            "opposed_check_prompt_target_mismatch": "这条对抗检定请求不属于当前调查员。",
            "opposed_check_prompt_state_conflict": "对抗检定请求页面已过期或源行动已关闭，请刷新后重试。",
            "opposed_check_prompt_recorded": "已为目标调查员创建一次性对抗检定请求",
            "opposed_check_prompt_cancelled": "已取消对抗检定请求，未进行掷骰或状态变更",
            "opposed_check_prompt_invalid": "Keeper 对抗检定请求无效，未进行掷骰或状态变更",
            "san_check_prompt_operator_not_authorized": "只有本局 Keeper 可以发起或取消理智检定请求。",
            "san_check_prompt_session_not_active": "只有进行中的会话可以发起或执行 Keeper 理智检定请求。",
            "san_check_prompt_already_pending": "该调查员已有一条待执行的理智检定请求。",
            "san_check_prompt_already_closed": "这条理智检定请求已经执行或取消。",
            "san_check_prompt_not_found": "未找到指定的理智检定请求。",
            "san_check_prompt_target_mismatch": "这条理智检定请求不属于当前调查员。",
            "san_check_prompt_expected_version_required": "理智检定请求缺少页面状态版本，请刷新后重试。",
            "san_check_prompt_state_conflict": "理智检定请求页面已过期，请刷新后重试。",
            "san_check_state_conflict": "理智检定页面已过期，请刷新后重试。",
            "san_check_prompt_recorded": "已为目标调查员创建一次性理智检定请求",
            "san_check_prompt_cancelled": "已取消理智检定请求，未进行掷骰或状态变更",
            "san_check_prompt_invalid": "Keeper 理智检定请求无效",
            "san_check_recorded": "已完成理智检定，当前 SAN 已更新",
            "san_aftermath_prompt_text": "理智后续待裁定：{actor_name}：{source_label}",
            "san_aftermath_prompt_reason": "SAN {previous_sanity} -> {current_sanity}（损失 {loss_applied}）",
            "character_hook_material_saved": "角色钩子素材已保存",
            "scene_hook_material_saved": "场景钩子素材已保存",
            "character_hook_material_seeded": "已从当前角色上下文生成初始钩子",
            "scene_hook_material_seeded": "已从当前场景上下文生成初始钩子",
            "character_hook_material_imported": "已导入外部角色 hook seed",
            "character_hook_material_imported_from_template_card": "已从固定模板卡解析结果导入角色 hook",
            "scene_hook_material_imported": "已导入外部场景 hook seed",
            "san_check_session_completed": "本局已结束，当前页面不再进行新的理智检定。",
            "san_check_invalid": "理智检定参数无效",
            "san_check_loss_invalid": "理智损失表达式“{expression}”无效；当前只支持整数或 NdM，例如 0、1、1d3、1d6。",
            "san_check_no_sanity_remaining": "当前 SAN 已为 0，不能再进行新的理智检定。",
            "san_aftermath_cleared": "已由 Keeper 结束理智后续状态",
            "san_aftermath_already_cleared": "这条理智后续状态已经结束，没有重复修改角色状态。",
            "san_aftermath_state_conflict": "理智后续页面已过期，请刷新后重试。",
            "san_aftermath_resolution_not_found": "未找到对应的理智后续裁定记录。",
            "san_aftermath_session_completed": "本局已结束，不能再修改理智后续状态。",
            "san_aftermath_invalid": "理智后续状态请求无效。",
            "san_aftermath_resolution_invalid": "这条理智后续缺少关联调查员或人工裁定字段，未修改角色状态。",
            "manual_action_recorded": "已记录手动权威行动",
            "draft_recorded": "已记录待审核行动草稿",
            "kp_draft_recorded": "已记录 KP 待审核草稿",
            "draft_rationale": "AI 调查员行动草稿，等待人工审核",
            "kp_draft_rationale": "KP 草稿，等待人工最终确认",
            "character_import_applied": "角色导入结果已同步到会话状态",
            "character_import_source_not_found": "未找到角色导入源 {source_id}",
            "character_import_missing_extraction": "知识源 {source_id} 尚未生成人物卡提取结果",
            "character_import_not_supported": "当前会话服务未启用角色导入知识仓库",
            "character_import_force_review_required": "该导入仍需人工复核；如需强制覆盖会话状态，请显式启用 force_apply_manual_review",
            "character_import_operator_not_authorized": "只有本局 KP 可以应用角色导入结果",
            "session_import_invalid_snapshot": "导入快照校验失败",
            "session_import_missing_participant_source_warning": "导入已保留调查员 {actor_id} 的角色来源 {source_id}，但当前环境未找到该知识源；后续角色再同步可能降级。",
            "session_import_missing_character_state_source_warning": "导入已保留角色状态 {actor_id} 的 import_source_id={source_id}，但当前环境未找到该知识源；导入来源追溯与刷新可能降级。",
            "session_import_missing_secret_source_warning": "导入已保留角色状态 {actor_id} 的秘密来源引用 {ref}，但当前环境未找到知识源 {source_id}；相关来源说明可能不可用。",
            "checkpoint_created": "检查点已创建",
            "checkpoint_imported": "检查点已导入",
            "checkpoint_updated": "检查点已更新",
            "checkpoint_deleted": "检查点已删除",
            "checkpoint_not_found": "未找到检查点 {checkpoint_id}",
            "checkpoint_import_invalid_payload": "检查点导入载荷校验失败",
            "checkpoint_update_invalid": "检查点更新请求至少要提供 label 或 note。",
            "draft_approved": "已批准草稿行动并写入权威历史",
            "draft_edited": "已编辑并批准草稿行动，最终版本已写入权威历史",
            "draft_rejected": "已拒绝草稿行动，未写入权威历史",
            "draft_regenerated": "已标记原草稿为重生成，并创建新草稿",
            "session_rolled_back": "会话已回滚到版本 {version}",
            "rollback_event_detail": "会话已从版本 {from_version} 回滚到版本 {to_version}",
            "session_not_found": "未找到会话 {session_id}",
            "snapshot_not_found": "未找到版本 {version} 的会话快照",
            "viewer_id_required": "调查员视图必须提供 viewer_id",
            "viewer_not_participant": "viewer_id {viewer_id} 不属于当前会话",
            "actor_not_participant": "actor_id {actor_id} 不属于当前会话",
            "draft_not_found": "未找到草稿 {draft_id}",
            "draft_not_pending": "草稿 {draft_id} 当前不是待审核状态",
            "reviewer_not_authorized": "只有本局 KP 可以审核该草稿",
            "operator_not_authorized": "只有本局 KP 可以提交手动权威行动",
            "session_lifecycle_operator_not_authorized": "只有本局 KP 可以切换会话状态",
            "keeper_prompt_operator_not_authorized": "只有本局 KP 可以更新 KP 提示状态",
            "keeper_prompt_not_found": "未找到 KP 提示 {prompt_id}",
            "keeper_prompt_updated": "KP 提示已更新",
            "keeper_prompt_status_updated": "KP 提示状态已更新为 {status}",
            "keeper_prompt_status_invalid": "KP 提示不能从 {from_status} 变更为 {to_status}",
            "keeper_prompt_terminal": "KP 提示 {prompt_id} 已结束，不能再次变更状态",
            "keeper_prompt_aftermath_fields_unsupported": "当前 KP 提示不支持理智后续裁定字段。",
            "san_aftermath_completion_requires_resolution": "理智后续裁定在标记完成前必须填写后续标签和持续回合。",
            "objective_not_found": "未找到目标 {objective_id}",
            "objective_already_completed": "目标“{objective}”已经完成",
            "objective_not_completed": "目标“{objective}”当前尚未完成",
            "beat_not_found": "未找到剧情节点 {beat_id}",
            "beat_progression_not_available": "当前 beat 没有可手动推进的合法下一节点。",
            "beat_already_current": "剧情节点“{title}”已经是当前推进节点",
            "scene_not_found": "未找到场景 {scene_id}",
            "scene_already_revealed": "场景“{title}”已公开",
            "clue_already_revealed": "线索“{title}”已公开",
            "keeper_clue_reveal_unconfirmed": "请先明确确认将这条线索公开给全桌。",
            "keeper_clue_discovery_session_unavailable": "只有进行中或已暂停的会话才能裁定调查结果。",
            "keeper_clue_discovery_unconfirmed": "请先明确确认这次线索发现裁定。",
            "keeper_clue_discovery_already_resolved": "这条调查员声明已经完成线索裁定，不能重复应用。",
            "keeper_clue_discovery_source_not_pending": "所选调查员声明不存在、已被裁定，或不属于当前待处理回合。",
            "keeper_clue_discovery_source_not_public": "线索裁定只能绑定公开的调查员声明；私密行动请使用 Keeper 叙事。",
            "keeper_clue_discovery_draft_pending": "这条声明已有待审 AI 草稿；请先批准、编辑或退回草稿。",
            "keeper_clue_discovery_receipt_not_current": "所选检定回执不是这条声明当前有效的最终规则结果。",
            "keeper_clue_discovery_check_required": "线索裁定必须绑定技能、组合技能或属性检定回执。",
            "keeper_clue_discovery_push_pending": "这条检定仍有孤注一掷请求或授权待处理；完成或取消后才能裁定线索。",
            "keeper_clue_discovery_clue_unavailable": "线索“{title}”已经进入发现流程；请使用现有线索公开或分享控件继续处理。",
            "keeper_clue_discovery_wrong_scene": "这条线索不属于当前场景，不能绑定为本次调查结果。",
            "keeper_clue_discovery_core_fail_forward_required": "失败的核心线索检定不能裁定为完全没有新信息；请选择部分 fail-forward、仅行动者发现或全桌公开。",
            "keeper_clue_discovery_partial_unsupported": "这条线索没有 fail-forward 或替代发现路径，不能裁定为部分 fail-forward。",
            "keeper_clue_discovery_receipt_invalid": "检定回执缺少可验证的最终掷骰结果。",
            "keeper_clue_discovery_recorded": "已由 Keeper 裁定线索发现结果；玩家声明现已完成。",
            "keeper_clue_discovery_invalid": "线索发现裁定无效。",
            "keeper_character_state_session_unavailable": "只有进行中或已暂停的会话才能修正调查员当前状态。",
            "keeper_character_state_unconfirmed": "请先明确确认这次人物当前状态修正。",
            "keeper_character_state_target_not_found": "找不到调查员：{actor_id}。",
            "keeper_character_state_human_target_required": "当前入口只允许修正真人调查员；AI 测试角色请使用隔离测试工具。",
            "keeper_character_state_hp_above_max": "HP 不能高于人物卡上限 {maximum}。",
            "keeper_character_state_mp_above_max": "MP 不能高于人物卡上限 {maximum}。",
            "keeper_character_state_san_above_max": "SAN 不能高于当前克苏鲁神话技能限定的上限 {maximum}。",
            "keeper_character_state_pending_damage": "该调查员仍有一次命中后的伤害待结算；请先完成或撤销伤害流程。",
            "keeper_character_state_wound_workflow_active": "该调查员正处于重伤、昏迷、濒死、稳定或死亡流程；HP 变化必须使用专用伤势/恢复控件。",
            "keeper_character_state_zero_hp_requires_wound_workflow": "将 HP 调整为 0 会触发伤势后续，必须使用专用伤害与伤势裁定流程。",
            "keeper_character_state_pending_san": "该调查员仍有待执行的 SAN 检定；请先完成或取消该检定。",
            "keeper_character_state_reserved_label": "“{label}”由伤势或 SAN 后续专用流程管理，不能从通用状态修正入口增删。",
            "keeper_character_state_same_status_operation": "同一个常驻状态不能在一次修正中同时添加和移除。",
            "keeper_character_state_same_condition_operation": "同一个临时状态不能在一次修正中同时添加和移除。",
            "keeper_character_state_status_exists": "常驻状态“{label}”已经存在。",
            "keeper_character_state_status_missing": "找不到要移除的常驻状态“{label}”。",
            "keeper_character_state_condition_exists": "临时状态“{label}”已经存在。",
            "keeper_character_state_condition_missing": "找不到要移除的临时状态“{label}”。",
            "keeper_character_state_unchanged": "{name} 的人物当前状态没有变化。",
            "keeper_character_state_event": "Keeper 已修正 {name} 的人物当前状态：{summary}。原因：{reason}",
            "keeper_character_state_recorded": "已由 Keeper 修正 {name} 的人物当前状态。",
            "keeper_character_state_invalid": "人物当前状态修正无效。",
            "keeper_inventory_unconfirmed": "请先明确确认这次随身物品变更。",
            "keeper_inventory_actor_not_found": "找不到调查员：{actor_id}。",
            "keeper_inventory_human_target_required": "当前入口只允许调整真人调查员的随身物品。",
            "keeper_inventory_human_destination_required": "随身物品只能转交给真人调查员。",
            "keeper_inventory_item_blank": "物品名称不能为空。",
            "keeper_inventory_item_too_long": "物品名称不能超过 {maximum} 个字符。",
            "keeper_inventory_destination_not_allowed": "只有转交物品时才能选择接收调查员。",
            "keeper_inventory_item_exists": "随身物品“{item_name}”已经存在；请用包含数量或状态的明确名称区分。",
            "keeper_inventory_item_missing": "随身物品中找不到“{item_name}”。",
            "keeper_inventory_item_ambiguous": "随身物品中有多个名称等价的“{item_name}”，请先由 Keeper 清理重复记录。",
            "keeper_inventory_inventory_full": "该调查员的随身物品已达到开发安全上限 {maximum} 项。",
            "keeper_inventory_destination_required": "转交物品时必须选择接收调查员。",
            "keeper_inventory_same_actor_transfer": "不能把物品转交给同一名调查员。",
            "keeper_inventory_destination_missing": "找不到转交物品的接收调查员。",
            "keeper_inventory_destination_item_exists": "接收调查员已经持有“{item_name}”；请先用明确数量或状态名称区分。",
            "keeper_inventory_destination_inventory_full": "接收调查员的随身物品已达到开发安全上限 {maximum} 项。",
            "keeper_inventory_event_add": "Keeper 已将“{item_name}”加入 {name} 的随身物品。原因：{reason}",
            "keeper_inventory_event_remove": "Keeper 已从 {name} 的随身物品移除“{item_name}”。原因：{reason}",
            "keeper_inventory_event_transfer": "Keeper 已确认 {source_name} 将“{item_name}”转交给 {destination_name}。原因：{reason}",
            "keeper_inventory_recorded": "已由 Keeper 记录随身物品“{item_name}”的保管变化。",
            "keeper_inventory_invalid": "随身物品变更无效。",
            "keeper_npc_state_session_unavailable": "只有进行中或已暂停的会话才能更新 NPC 状态。",
            "keeper_npc_state_unconfirmed": "请先明确确认这次 NPC 状态更新。",
            "keeper_npc_state_not_found": "找不到 NPC：{npc_id}。",
            "keeper_npc_state_visibility_cannot_revoke": "已向调查员公开的 NPC 不能直接重新隐藏；如属误公开，请回滚到公开前版本。",
            "keeper_npc_state_unchanged": "{name} 的 NPC 状态没有变化；如需追加叙事，请使用 Keeper 正式叙事。",
            "keeper_npc_state_recorded": "已记录 {name} 的 NPC 状态：{stance}。",
            "keeper_npc_state_public_event": "{name}：{note}",
            "keeper_npc_state_invalid": "NPC 状态更新无效。",
            "keeper_npc_social_session_unavailable": "只有进行中或已暂停的会话才能裁定 NPC 互动。",
            "keeper_npc_social_unconfirmed": "请先明确确认这次 NPC 互动裁定。",
            "keeper_npc_social_already_resolved": "这条调查员声明已经完成 NPC 互动裁定，不能重复应用。",
            "keeper_npc_social_source_not_pending": "所选调查员声明不存在、已被裁定，或不属于当前待处理回合。",
            "keeper_npc_social_source_not_public": "NPC 互动裁定会改变全桌可见状态，因此只能绑定公开的调查员声明。",
            "keeper_npc_social_draft_pending": "这条声明已有待审 AI 草稿；请先批准、编辑或退回草稿。",
            "keeper_npc_social_receipt_not_current": "所选检定回执不是这条声明当前有效的最终规则结果。",
            "keeper_npc_social_skill_required": "NPC 互动裁定必须绑定技能检定，不能绑定属性检定。",
            "keeper_npc_social_skill_not_supported": "技能“{skill_name}”不是受支持的社交影响或心理学检定。",
            "keeper_npc_social_push_pending": "这条检定仍有孤注一掷请求或授权待处理；完成或取消后才能裁定 NPC 反应。",
            "keeper_npc_social_outcome_invalid": "所选裁定类型不适用于这项技能；心理学只记录洞察，不改变他人态度。",
            "keeper_npc_social_npc_hidden": "请先由 Keeper 公开该 NPC，再记录全桌可见的互动结果。",
            "keeper_npc_social_npc_absent": "该 NPC 当前不在本场景，不能作为这条现场互动的目标。",
            "keeper_npc_social_insight_stance_change": "心理学用于洞察或对抗，不能直接改变 NPC 态度。",
            "keeper_npc_social_no_change_stance_change": "裁定为“不改变态度”时，NPC stance 必须保持原值。",
            "keeper_npc_social_receipt_invalid": "检定回执缺少可验证的最终掷骰结果。",
            "keeper_npc_social_recorded": "已由 Keeper 裁定与 {name} 的互动；玩家声明现已完成。",
            "keeper_npc_social_invalid": "NPC 互动裁定无效。",
            "keeper_live_control_completed": "当前会话已完成，不能继续执行实时控场操作。",
            "state_conflict": "会话状态版本冲突，请重新加载后再试",
            "database_temporarily_busy": "本地数据库正忙，请重新加载后再试",
            "draft_stale": "草稿 {draft_id} 已过期，当前版本 {current_version} 与草稿版本 {created_at_version} 差距过大",
            "draft_superseded": "草稿 {draft_id} 已被后续草稿取代，不能再生成权威结果",
            "execution_handoff_mismatch": "执行要求的确定性交接主题 {expected_topic} 与当前规则主题 {actual_topic} 不一致",
            "invalid_scene_transition": "场景切换数据无效",
            "invalid_clue_update": "线索状态更新数据无效",
            "invalid_character_update": "角色状态更新数据无效",
            "invalid_visibility_effect": "可见性效果数据无效",
            "invalid_actor_list": "角色列表数据无效",
            "clue_not_found": "未找到线索 {clue_ref}",
            "execution_scene_transition": "场景已切换到 {title}",
            "scene_transition_precondition_failed": "场景切换前提不满足，当前阶段 {current_phase}，需要阶段 {required_phase}",
            "scene_transition_missing_clue": "场景切换缺少前置线索 {clue_id}",
            "scene_transition_consequences": "后果标签：{tags}",
            "execution_clue_updated": "线索“{title}”已更新为{status}",
            "execution_character_updated": "角色“{actor_name}”的会话状态已更新",
            "execution_inventory_updated": "角色“{actor_name}”的物品状态已更新",
            "execution_status_updated": "角色“{actor_name}”的状态效果已更新",
            "execution_npc_state_updated": "已更新 {name} 的 NPC 状态。",
            "execution_visibility_updated": "线索“{title}”的可见范围已更新",
            "execution_scene_revealed": "新场景线索“{scene_ref}”已加入推进状态",
            "execution_npc_attitude_updated": "NPC“{npc_id}”态度已更新为“{attitude}”",
            "execution_kp_prompt_queued": "已为剧情节点“{title}”加入 KP 提示",
            "execution_scene_objective_completed": "场景目标“{objective}”已标记完成",
            "keeper_live_control_objective_completed": "已手动标记目标完成：{objective}",
            "keeper_live_control_objective_reopened": "已取消目标完成状态：{objective}",
            "keeper_live_control_beat_advanced": "已推进到下一 beat：{title}",
            "keeper_live_control_beat_not_reachable": "当前 beat 不能直接推进到“{title}”",
            "keeper_live_control_clue_revealed": "已公开线索：{title}",
            "keeper_live_control_scene_revealed": "已公开场景：{title}",
            "session_status_updated": "会话状态已切换为{status}",
            "session_status_transition_invalid": "会话状态不能从{from_status}切换为{to_status}",
            "scene_objective_completed_by_beat": "由剧情节点“{title}”推进完成",
            "scene_objective_completed_by_keeper": "由 KP 手动推进完成",
            "scene_revealed_initial": "初始场景已公开",
            "scene_revealed_by_transition": "因场景切换公开场景“{title}”",
            "scene_revealed_by_beat": "因剧情节点“{title}”推进公开新场景",
            "scene_revealed_by_keeper": "由 KP 手动公开场景",
            "kp_prompt_triggered_by_beat": "由剧情节点“{title}”触发",
            "beat_unlocked": "剧情节点“{title}”已解锁",
            "beat_blocked": "剧情节点“{title}”已阻塞",
            "beat_completed": "剧情节点“{title}”已完成",
            "beat_current": "当前推进节点已切换为“{title}”",
            "beat_fail_forward_activated": "剧情节点“{title}”已启用失手前进路径：{clue_title}",
            "beat_reason_unlock_conditions_met": "满足解锁条件",
            "beat_reason_block_conditions_met": "满足阻塞条件",
            "beat_reason_complete_conditions_met": "满足完成条件",
            "beat_reason_followup_unlocked": "由剧情节点“{title}”的后续结果解锁",
            "beat_reason_followup_blocked": "由剧情节点“{title}”的后续结果阻塞",
            "beat_reason_current_selected": "已切换到当前可推进节点",
            "beat_reason_keeper_selected_next": "由 KP 手动推进到下一个合法节点",
            "beat_reason_fail_forward_non_blocking": "核心线索触发失手前进，避免单点卡死",
            "unsupported_review_decision": "不支持的审核决定：{decision}",
        }
        en_messages = {
            "opening_scene_title": "Opening",
            "session_created": "Session created",
            "session_created_detail": "Session created: {title}",
            "session_start_invalid": "Session bootstrap validation failed",
            "player_action_recorded": "Player action recorded",
            "player_action_server_managed_type": "This structured action type may only be created by the deterministic rules service.",
            "skill_check_recorded": "Skill check completed",
            "skill_check_session_completed": "This session is completed and no longer accepts new skill checks.",
            "skill_check_no_skills": "This character has no skills available for quick checks.",
            "skill_check_skill_not_found": "Skill {skill_name} is not available on this character.",
            "combined_skill_check_recorded": "Combined skill check completed",
            "combined_skill_check_session_completed": "This session is completed and no longer accepts new combined skill checks.",
            "combined_skill_check_no_skills": "This character has no skills available for a combined check.",
            "combined_skill_check_skill_not_found": "Combined-check skill {skill_name} is not available on this character.",
            "combined_skill_check_skill_positive_required": "Combined-check skill {skill_name} must currently be greater than zero.",
            "combined_skill_check_keeper_instruction_required": "A combined skill check requires the Keeper to specify both the selected skills and whether any or all must succeed.",
            "combined_skill_check_state_conflict": "The combined skill check page is stale; reload and try again.",
            "combined_skill_check_invalid": "The combined skill check request is invalid; no roll or state change occurred.",
            "development_phase_active": "Inter-session development is active; finish it or have the Keeper close it before resuming play.",
            "development_phase_opened": "Keeper opened inter-session development for {interval_label}; {actor_count} investigators may process marks; optional Luck recovery={luck_recovery_status}.",
            "development_phase_closed": "Keeper closed inter-session development; skipped remaining items={skipped}.",
            "development_phase_requires_interval": "Inter-session development may only open while a session is paused or completed.",
            "development_phase_interval_unconfirmed": "Keeper must confirm that this is an end-of-session, chapter, or scenario development interval.",
            "development_phase_already_open": "An inter-session development phase is already open.",
            "development_phase_combat_active": "Combat must end before inter-session development can open.",
            "development_phase_chase_active": "The chase must be resolved before inter-session development can open.",
            "development_phase_pending_damage": "Pending damage must be resolved before inter-session development can open.",
            "development_phase_pending_review": "Pending AI drafts require Keeper review before inter-session development can open.",
            "development_phase_pending_san_check": "Pending SAN checks must be resolved before inter-session development can open.",
            "development_phase_pending_combined_skill_check": "Pending combined skill checks must be resolved before inter-session development can open.",
            "development_phase_pending_opposed_check": "Pending opposed checks must be resolved before inter-session development can open.",
            "development_phase_pending_push_check": "Open pushed-check workflows must be resolved before inter-session development can open.",
            "development_phase_not_open": "No inter-session development phase is open for this investigator.",
            "development_phase_unresolved": "There are {mark_count} development marks and {luck_count} Luck recoveries unresolved; Keeper must explicitly confirm skipping them.",
            "development_phase_invalid": "The development request is invalid and state was not changed.",
            "development_human_investigator_required": "Only the current human investigator may execute their own development checks.",
            "development_mark_not_found": "A unique development mark for that skill was not found.",
            "development_skill_not_found": "The marked skill is no longer present on the current character sheet.",
            "skill_development_recorded": "{actor_name}'s {skill_name} development roll was {roll}/{skill_before}; skill {skill_before} -> {skill_after}, SAN award +{sanity_recovered}.",
            "luck_recovery_recorded": "{actor_name}'s Luck recovery roll was {roll}/{luck_before}; Luck {luck_before} -> {luck_after}.",
            "luck_recovery_already_completed": "This investigator already processed Luck recovery in the current development phase.",
            "luck_recovery_not_enabled": "The Keeper did not confirm an end-of-play-session interval, so optional Luck recovery is not enabled for this development phase.",
            "attribute_check_recorded": "Attribute check completed",
            "attribute_check_session_completed": "This session is completed and no longer accepts new attribute checks.",
            "attribute_check_attribute_not_found": "Attribute {attribute_name} is not available on this character.",
            "luck_spend_recorded": "Luck was spent exactly and the deterministic check result was recorded",
            "luck_spend_receipt_actor_mismatch": "This failed check receipt does not belong to the current investigator.",
            "luck_spend_already_resolved": "This failed check already chose Luck or a pushed check and cannot be resolved again.",
            "luck_spend_state_conflict": "The Luck-spend page is stale; reload and try again.",
            "luck_spend_receipt_not_found": "The original failed check receipt was not found.",
            "luck_spend_receipt_not_eligible": "Only a regular failed skill or attribute check that has not entered a pushed-check flow may spend Luck.",
            "luck_spend_insufficient_luck": "The investigator does not have enough Luck to turn this failure into a regular success.",
            "luck_spend_session_completed": "This session is completed and no longer accepts Luck spending.",
            "luck_spend_invalid": "The Luck-spend request is invalid.",
            "push_check_requested": "Pushed-check request submitted; waiting for Keeper stakes",
            "push_check_authorized": "Keeper approved the pushed check and locked its failure consequence",
            "push_check_authorization_cancelled": "Keeper withdrew the pushed-check authorization without a reroll",
            "push_check_rejected": "Keeper rejected the pushed check without a reroll",
            "push_check_recorded": "One-time pushed check completed",
            "push_check_operator_not_authorized": "Only the session Keeper may approve or reject pushed checks.",
            "push_check_receipt_actor_mismatch": "This failed check receipt does not belong to the current investigator.",
            "push_check_authorization_actor_mismatch": "This pushed-check authorization does not belong to the current investigator.",
            "push_check_already_requested": "This failed check already has a pushed-check request.",
            "push_check_request_already_decided": "Keeper already decided this pushed-check request.",
            "push_check_authorization_already_consumed": "This pushed-check authorization was already consumed.",
            "push_check_receipt_not_found": "The original failed check receipt was not found.",
            "push_check_receipt_not_eligible": "Only an unpushed failed skill or attribute check may be pushed.",
            "push_check_request_not_found": "The pushed-check request was not found.",
            "push_check_authorization_not_found": "The Keeper pushed-check authorization was not found.",
            "push_check_expected_version_required": "The pushed-check authorization is missing its page state version; reload and try again.",
            "push_check_state_conflict": "The pushed-check page is stale; reload and try again.",
            "push_check_session_completed": "This session is completed and no longer accepts pushed-check requests or rerolls.",
            "push_check_invalid": "Pushed-check request is invalid.",
            "clue_share_requested": "Clue-share request submitted; visibility is unchanged pending Keeper decision.",
            "clue_share_approved": "The Keeper approved targeted sharing and updated clue visibility.",
            "clue_share_rejected": "The Keeper rejected the clue-share request; visibility is unchanged.",
            "clue_share_operator_not_authorized": "Only the session Keeper may approve or reject clue-share requests.",
            "clue_share_human_investigator_required": "Only the current human investigator may request sharing of a clue they know.",
            "clue_share_clue_not_visible": "This clue is not currently visible to that investigator and cannot be shared.",
            "clue_share_permission_denied": "The current actor is not allowed to perform this clue-share operation.",
            "clue_share_duplicate_pending": "A clue-share request for the same clue and targets is already pending Keeper decision.",
            "clue_share_request_not_found": "The clue-share request was not found.",
            "clue_share_request_already_decided": "The Keeper already decided this clue-share request.",
            "clue_share_target_already_visible": "At least one target can already see this clue; reload and select again.",
            "clue_share_self_target": "The requesting investigator cannot be a clue-share target.",
            "clue_share_state_conflict": "The clue-share page is stale; reload and try again.",
            "clue_share_session_completed": "This session is completed and no longer accepts clue-share requests.",
            "clue_share_session_not_active": "Clue-share requests and decisions require an active session.",
            "clue_share_invalid": "The clue-share request is invalid; state was not changed.",
            "opposed_check_recorded": "Opposed check completed",
            "opposed_check_session_completed": "This session is completed and no longer accepts new opposed checks.",
            "opposed_check_state_conflict": "The opposed check page is stale; reload and try again.",
            "opposed_check_invalid": "The opposed check request is invalid; no rule receipt or state consequence was recorded.",
            "melee_attack_recorded": "Melee attack check completed",
            "melee_attack_session_completed": "This session is completed and no longer accepts new melee attack checks.",
            "melee_attack_invalid": "Melee attack request is invalid",
            "ranged_attack_recorded": "Ranged attack check completed",
            "ranged_attack_session_completed": "This session is completed and no longer accepts new ranged attack checks.",
            "ranged_attack_invalid": "Ranged attack request is invalid",
            "combat_context_started": "Combat order was initialized",
            "combat_turn_advanced": "Advanced to the next acting combatant",
            "combat_context_ended": "Combat ended: {reason}",
            "combat_context_session_completed": "This session is completed and does not allow starting a new combat order.",
            "combat_context_session_not_active": "Only active sessions may initialize a combat order.",
            "combat_context_invalid": "Combat flow request is invalid",
            "combat_context_missing": "No combat order has been initialized yet.",
            "combat_context_already_active": "Combat is already active and cannot be started again.",
            "combat_context_already_resolved": "This combat has already ended and cannot be advanced or ended again.",
            "combat_context_pending_damage": "Pending deterministic damage remains for {actor_ids}; resolve it before ending combat.",
            "combat_context_no_participants": "There are no participants available for the combat order.",
            "combat_context_starting_actor_not_found": "Starting actor {actor_id} is not part of the current combat order.",
            "combat_chase_active": "An unresolved chase is active, so combat order cannot start at the same time.",
            "chase_started": "Keeper-supervised chase initialized",
            "chase_action_recorded": "The chase check and gap change were recorded; Keeper still confirms the narrative outcome",
            "chase_decision_recorded": "Keeper chase decision recorded",
            "chase_session_completed": "This session is completed and no longer accepts a new chase.",
            "chase_session_not_active": "Only active sessions may start or advance a chase.",
            "chase_combat_active": "Combat order is active, so a chase cannot start at the same time.",
            "chase_already_active": "A chase is already active or awaiting a Keeper decision.",
            "chase_quarry_not_found": "The quarry is not a scenario NPC or session participant.",
            "chase_quarry_is_pursuer": "The quarry cannot also be listed as a pursuer.",
            "chase_pursuer_not_found": "Pursuer {actor_id} is not part of this session.",
            "chase_pursuer_must_be_human": "Pursuer {actor_id} must be controlled by a human investigator; the system will not act for an AI role.",
            "chase_missing": "There is no chase available to advance.",
            "chase_waiting_for_keeper": "The chase reached a boundary and is waiting for Keeper confirmation, continuation, or abort.",
            "chase_actor_not_pursuer": "The current investigator is not a pursuer in this chase.",
            "chase_actor_already_acted": "The current investigator already completed a chase action this round.",
            "chase_action_human_only": "A chase action must be submitted by a human investigator.",
            "chase_skill_unusable": "This skill currently has value 0 and cannot be used for a deterministic chase check.",
            "chase_no_candidate": "There is no caught or escaped candidate awaiting Keeper adjudication.",
            "chase_decision_mismatch": "The Keeper decision does not match the current deterministic chase candidate.",
            "chase_already_resolved": "This chase is already resolved and cannot be decided again.",
            "chase_max_rounds_reached": "The chase reached the 20-round safety cap and cannot be extended.",
            "chase_invalid": "Chase start request is invalid.",
            "chase_action_invalid": "Chase action request is invalid.",
            "chase_decision_invalid": "Chase decision request is invalid.",
            "damage_resolution_recorded": "Damage resolution completed and target HP was updated",
            "damage_resolution_session_completed": "This session is completed and no longer accepts new damage resolutions.",
            "damage_resolution_invalid": "Damage resolution request is invalid",
            "damage_resolution_requires_hit": "A successful hit is required before damage can be resolved.",
            "damage_resolution_target_mismatch": "The pending damage target does not match this damage resolution request.",
            "first_aid_recorded": "Emergency first aid check completed",
            "first_aid_session_completed": "This session is completed and no longer accepts new emergency first aid actions.",
            "first_aid_invalid": "Emergency first aid request is invalid",
            "first_aid_skill_not_found": "Skill {skill_name} is not available as emergency first aid on this character.",
            "first_aid_target_not_in_danger": "The target is not currently in a danger state that needs emergency first aid.",
            "first_aid_target_deceased": "The target has already been confirmed dead and can no longer receive emergency first aid.",
            "first_aid_prompt_note_success": "{healer_name} used {skill_name} successfully and stabilized the target into unconsciousness.",
            "first_aid_prompt_note_failure": "{healer_name} failed with {skill_name}; the target remains in danger and the short rescue window stays open.",
            "keeper_wound_resolution_invalid": "Combat wound follow-up request is invalid",
            "keeper_wound_resolution_not_required": "This actor does not currently require a KP wound follow-up decision.",
            "keeper_wound_resolution_rescue_window_kept": "Kept {actor_name}'s short rescue window open",
            "keeper_wound_resolution_stabilized": "{actor_name} was stabilized into unconsciousness",
            "keeper_wound_resolution_death_confirmed": "{actor_name} was confirmed dead",
            "keeper_wound_prompt_note_rescue_window_kept": "KP kept the actor's short rescue window open.",
            "keeper_wound_prompt_note_stabilized": "KP stabilized the actor into unconsciousness.",
            "keeper_wound_prompt_note_death_confirmed": "KP confirmed the actor's death.",
            "keeper_wound_recovery_recorded": "The Keeper confirmed {elapsed_days} days of recovery for {actor_name}, restoring {hp_recovered} HP ({hp_before} -> {hp_after}); {wound_status}.",
            "keeper_wound_recovery_still_major": "the major wound remains",
            "keeper_wound_recovery_not_major": "the character is no longer major-wounded",
            "keeper_wound_recovery_invalid": "Wound recovery record is invalid",
            "keeper_wound_recovery_session_unavailable": "Wound recovery can only be recorded for active or paused sessions.",
            "keeper_wound_recovery_combat_active": "Long-term wound recovery cannot be recorded while combat is active.",
            "keeper_wound_recovery_chase_active": "Long-term wound recovery cannot be recorded while a chase is active.",
            "keeper_wound_recovery_pending_damage": "Pending damage must be resolved before wound recovery.",
            "keeper_wound_recovery_interval_unconfirmed": "The Keeper must explicitly confirm that the in-game recovery interval elapsed.",
            "keeper_wound_recovery_target_deceased": "The target was confirmed dead and cannot recover wounds.",
            "keeper_wound_recovery_target_dying": "The target is still dying or inside a rescue window; resolve emergency care first.",
            "keeper_wound_recovery_target_unstable": "The target is unconscious and unstable; Keeper wound adjudication is required first.",
            "keeper_wound_recovery_target_full_hp": "The target is already at full HP.",
            "keeper_wound_recovery_regular_options": "Regular damage recovers at 1 HP per day and does not use rest or Medicine modifiers.",
            "keeper_wound_recovery_major_requires_week": "Major wound recovery must be recorded one complete seven-day interval at a time.",
            "keeper_wound_recovery_caregiver_unqualified": "{caregiver_name} has no Medicine skill available for this care.",
            "keeper_mp_recovery_recorded": "The Keeper confirmed {elapsed_hours} in-game hours for {actor_name}, naturally restoring {mp_recovered} MP at {recovery_rate} MP/hour ({mp_before} -> {mp_after}).",
            "keeper_mp_recovery_invalid": "Magic point recovery record is invalid",
            "keeper_mp_recovery_session_unavailable": "Magic point recovery can only be recorded for active or paused sessions.",
            "keeper_mp_recovery_combat_active": "Hourly natural recovery cannot be confirmed while combat is active.",
            "keeper_mp_recovery_chase_active": "Hourly natural recovery cannot be confirmed while a chase is active.",
            "keeper_mp_recovery_pending_damage": "Pending damage must be resolved before magic point recovery.",
            "keeper_mp_recovery_interval_unconfirmed": "The Keeper must explicitly confirm that the in-game interval elapsed.",
            "keeper_mp_recovery_target_deceased": "The target was confirmed dead and cannot naturally recover magic points.",
            "keeper_mp_recovery_target_dying": "The target is still dying or inside a rescue window; resolve emergency care first.",
            "keeper_mp_recovery_target_unstable": "The target is unconscious and unstable; Keeper wound adjudication is required first.",
            "keeper_mp_recovery_target_at_cap": "The target is already at or above the POW/5 natural recovery cap.",
            "keeper_mp_recovery_world_clock_required": "The in-game clock is enabled, so MP recovery must use an unaccounted clock interval.",
            "keeper_mp_recovery_world_clock_unconfigured": "The in-game clock is not configured and cannot account for recovery.",
            "keeper_mp_recovery_world_clock_insufficient": "The request needs {requested_hours} hours, but only {available_hours} complete unaccounted hours are available.",
            "keeper_world_time_initialized": "The Keeper set the in-game clock to {clock_label} ({reason}).",
            "keeper_world_time_advanced": "The Keeper confirmed {elapsed_label}: {before_label} -> {after_label} ({reason}).",
            "keeper_world_time_session_unavailable": "The in-game clock can only be set or advanced for active or paused sessions.",
            "keeper_world_time_combat_active": "Scene-scale in-game time cannot advance while combat is active.",
            "keeper_world_time_chase_active": "Scene-scale in-game time cannot advance while a chase is active.",
            "keeper_world_time_pending_damage": "Pending damage must be resolved before in-game time advances.",
            "keeper_world_time_position_unconfirmed": "The Keeper must explicitly confirm the initial game day and time.",
            "keeper_world_time_interval_unconfirmed": "The Keeper must explicitly confirm that the in-game interval elapsed.",
            "keeper_world_time_already_configured": "The in-game clock is already configured; roll back to a version before initialization to correct it.",
            "keeper_world_time_not_configured": "Set the in-game clock before advancing it.",
            "keeper_scene_transition_recorded": "The Keeper changed the current scene from {previous_title} to {current_title} ({reason}).",
            "keeper_scene_transition_session_unavailable": "The current scene can only change while the session is active or paused.",
            "keeper_scene_transition_combat_active": "End the active combat before changing scenes.",
            "keeper_scene_transition_chase_active": "End the active chase before changing scenes.",
            "keeper_scene_transition_pending_damage": "Resolve pending damage before changing scenes.",
            "keeper_scene_transition_unconfirmed": "The Keeper must explicitly confirm the scene transition.",
            "keeper_scene_transition_same_scene": "The target scene is already current.",
            "keeper_scene_transition_gate_locked": "Scene {title} is locked; the Keeper must explicitly confirm an override to bypass the scenario gate.",
            "keeper_scene_transition_private_framing_required": "The target scene contains non-public information; provide a public title and summary before changing scenes.",
            "keeper_scene_transition_source_not_pending": "A selected investigator travel declaration is missing, already resolved, or outside the current turn.",
            "keeper_scene_transition_source_not_public": "A public scene transition may only resolve public investigator declarations.",
            "keeper_scene_transition_draft_pending": "A selected declaration already has a pending AI draft; review or return that draft first.",
            "keeper_scene_transition_push_pending": "A selected declaration still has an open pushed-check workflow; resolve or cancel it first.",
            "keeper_group_skill_check_session_unavailable": "Group checks can only be resolved while the session is active or paused.",
            "keeper_group_skill_check_unconfirmed": "The Keeper must explicitly confirm the group aggregation mode and public result.",
            "keeper_group_skill_check_receipt_not_current": "A selected check receipt is missing, superseded, or outside the current turn.",
            "keeper_group_skill_check_skill_required": "Group skill checks only aggregate skill receipts; combined attributes require the separate human-limits rule.",
            "keeper_group_skill_check_source_not_pending": "A selected receipt has no matching pending investigator declaration.",
            "keeper_group_skill_check_source_not_public": "A public group check may only resolve public investigator declarations.",
            "keeper_group_skill_check_draft_pending": "A selected declaration already has a pending AI draft; review or return it first.",
            "keeper_group_skill_check_push_pending": "A selected check still has an open pushed-roll workflow; resolve or cancel it first.",
            "keeper_group_skill_check_receipt_invalid": "A selected group-check receipt lacks a valid skill, target, or final roll.",
            "keeper_group_skill_check_duplicate_source": "Each investigator declaration may appear only once in a group check.",
            "keeper_group_skill_check_duplicate_actor": "Each investigator may contribute only one receipt to a group check.",
            "keeper_group_skill_check_same_skill_required": "A core-rules group skill check may only aggregate receipts for the same skill.",
            "keeper_group_skill_check_resolved": "The Keeper recorded the group skill check and resolved the selected declarations.",
            "keeper_narration_recorded": "The confirmed Keeper narration was added to authoritative session history.",
            "keeper_narration_session_unavailable": "Keeper narration can only be recorded while the session is active or paused.",
            "keeper_narration_unconfirmed": "The Keeper must explicitly confirm that this narration enters authoritative history now.",
            "keeper_narration_recipient_invalid": "Private narration recipient {actor_id} is not an investigator in this session.",
            "dice_backend_unavailable": "The optional dice backend is unavailable and no safe local fallback is configured.",
            "combined_skill_prompt_operator_not_authorized": "Only the session Keeper may create or cancel combined skill check requests.",
            "combined_skill_prompt_session_not_active": "Keeper combined skill check requests may only be created or resolved while the session is active.",
            "combined_skill_prompt_source_not_pending": "That player action is no longer awaiting a rule check; no roll or state change occurred.",
            "combined_skill_prompt_source_mismatch": "A combined skill check must target the investigator's current unresolved public action.",
            "combined_skill_prompt_draft_pending": "That action already has an AI draft awaiting review and cannot also receive a combined skill check.",
            "combined_skill_prompt_receipt_exists": "That action already has a deterministic rule-check receipt.",
            "combined_skill_prompt_already_pending": "This investigator already has a pending combined skill check request.",
            "combined_skill_prompt_competing_rule_prompt": "This investigator already has a pending opposed check request; resolve or cancel it first.",
            "combined_skill_prompt_skill_not_found": "A Keeper-selected skill is not present on the target investigator's current sheet.",
            "combined_skill_prompt_skill_positive_required": "A Keeper-selected combined-check skill must currently be greater than zero.",
            "combined_skill_prompt_already_closed": "This combined skill check request was already resolved or cancelled.",
            "combined_skill_prompt_not_found": "The requested combined skill check was not found.",
            "combined_skill_prompt_target_mismatch": "This combined skill check request does not belong to the current investigator.",
            "combined_skill_prompt_expected_version_required": "The combined skill check request is missing its page state version; reload and try again.",
            "combined_skill_prompt_state_conflict": "The combined skill check request is stale or its source action is closed; reload and try again.",
            "combined_skill_prompt_recorded": "A one-time combined skill check request was created for the target investigator",
            "combined_skill_prompt_cancelled": "The combined skill check request was cancelled without rolling dice or changing state",
            "combined_skill_prompt_invalid": "The Keeper combined skill check request is invalid; no roll or state change occurred",
            "opposed_check_prompt_operator_not_authorized": "Only the session Keeper may create or cancel opposed check requests.",
            "opposed_check_prompt_session_not_active": "Keeper opposed check requests may only be created or resolved while the session is active.",
            "opposed_check_prompt_human_investigator_required": "Keeper opposed check requests may only target a current human investigator.",
            "opposed_check_prompt_source_not_pending": "That player action is no longer awaiting a rule check; no roll or state change occurred.",
            "opposed_check_prompt_source_mismatch": "An opposed check must target the investigator's current unresolved public action.",
            "opposed_check_prompt_draft_pending": "That action already has an AI draft awaiting review and cannot also receive an opposed check.",
            "opposed_check_prompt_receipt_exists": "That action already has a deterministic rule-check receipt.",
            "opposed_check_prompt_already_pending": "This investigator already has a pending opposed check request.",
            "opposed_check_prompt_competing_rule_prompt": "This investigator already has a pending combined skill check request; resolve or cancel it first.",
            "opposed_check_prompt_skill_not_found": "The Keeper-selected skill is not present on the target investigator's current sheet.",
            "opposed_check_prompt_skill_positive_required": "The Keeper-selected opposed skill must currently be greater than zero.",
            "opposed_check_prompt_attribute_not_found": "The Keeper-selected characteristic is not present on the target investigator's current sheet.",
            "opposed_check_prompt_already_closed": "This opposed check request was already resolved or cancelled.",
            "opposed_check_prompt_not_found": "The requested opposed check was not found.",
            "opposed_check_prompt_target_mismatch": "This opposed check request does not belong to the current investigator.",
            "opposed_check_prompt_state_conflict": "The opposed check request is stale or its source action is closed; reload and try again.",
            "opposed_check_prompt_recorded": "A one-time opposed check request was created for the target investigator",
            "opposed_check_prompt_cancelled": "The opposed check request was cancelled without rolling dice or changing state",
            "opposed_check_prompt_invalid": "The Keeper opposed check request is invalid; no roll or state change occurred",
            "san_check_prompt_operator_not_authorized": "Only the session Keeper may create or cancel SAN check requests.",
            "san_check_prompt_session_not_active": "Keeper SAN check requests may only be created or resolved while the session is active.",
            "san_check_prompt_already_pending": "This investigator already has a pending SAN check request.",
            "san_check_prompt_already_closed": "This SAN check request was already resolved or cancelled.",
            "san_check_prompt_not_found": "The requested SAN check was not found.",
            "san_check_prompt_target_mismatch": "This SAN check request does not belong to the current investigator.",
            "san_check_prompt_expected_version_required": "The SAN check request is missing its page state version; reload and try again.",
            "san_check_prompt_state_conflict": "The SAN check request page is stale; reload and try again.",
            "san_check_state_conflict": "The SAN check page is stale; reload and try again.",
            "san_check_prompt_recorded": "A one-time SAN check request was created for the target investigator",
            "san_check_prompt_cancelled": "The SAN check request was cancelled without rolling dice or changing state",
            "san_check_prompt_invalid": "Keeper SAN check request is invalid",
            "san_check_recorded": "SAN check completed and current SAN was updated",
            "san_aftermath_prompt_text": "SAN aftermath pending: {actor_name}: {source_label}",
            "san_aftermath_prompt_reason": "SAN {previous_sanity} -> {current_sanity} (loss {loss_applied})",
            "character_hook_material_saved": "Character hook material saved",
            "scene_hook_material_saved": "Scene hook material saved",
            "character_hook_material_seeded": "Seeded an initial character hook from current role context",
            "scene_hook_material_seeded": "Seeded an initial scene hook from current scene context",
            "character_hook_material_imported": "Imported an external character hook seed",
            "character_hook_material_imported_from_template_card": "Imported a character hook from fixed template-card extraction",
            "scene_hook_material_imported": "Imported an external scene hook seed",
            "san_check_session_completed": "This session is completed and no longer accepts new SAN checks.",
            "san_check_invalid": "SAN check request is invalid",
            "san_check_loss_invalid": "SAN loss expression {expression} is invalid; only integers or NdM such as 0, 1, 1d3, or 1d6 are supported.",
            "san_check_no_sanity_remaining": "Current SAN is already 0 and cannot take a new SAN check.",
            "san_aftermath_cleared": "The Keeper ended the SAN aftermath condition",
            "san_aftermath_already_cleared": "This SAN aftermath condition already ended; character state was not changed again.",
            "san_aftermath_state_conflict": "The SAN aftermath page is stale; reload and try again.",
            "san_aftermath_resolution_not_found": "The SAN aftermath resolution record was not found.",
            "san_aftermath_session_completed": "This session is completed and SAN aftermath conditions can no longer be changed.",
            "san_aftermath_invalid": "The SAN aftermath request is invalid.",
            "san_aftermath_resolution_invalid": "This SAN aftermath is missing its investigator or adjudication fields; character state was not changed.",
            "manual_action_recorded": "Manual authoritative action recorded",
            "draft_recorded": "Reviewable AI draft recorded",
            "kp_draft_recorded": "Reviewable KP draft recorded",
            "draft_rationale": "AI investigator draft pending human review",
            "kp_draft_rationale": "KP draft pending final confirmation",
            "character_import_applied": "Character import applied to session state",
            "character_import_source_not_found": "Character import source {source_id} was not found",
            "character_import_missing_extraction": "Knowledge source {source_id} does not have a character-sheet extraction yet",
            "character_import_not_supported": "Character import support is not configured for this session service",
            "character_import_force_review_required": "This import still requires manual review; set force_apply_manual_review explicitly before force replacing session state",
            "character_import_operator_not_authorized": "Only the session keeper may apply character import results",
            "session_import_invalid_snapshot": "Imported snapshot validation failed",
            "session_import_missing_participant_source_warning": "Import kept participant {actor_id} source {source_id}, but that knowledge source is missing in the current environment; future character resync may degrade.",
            "session_import_missing_character_state_source_warning": "Import kept character state {actor_id} import_source_id={source_id}, but that knowledge source is missing in the current environment; source tracing and refresh may degrade.",
            "session_import_missing_secret_source_warning": "Import kept character state {actor_id} secret source ref {ref}, but knowledge source {source_id} is missing in the current environment; related provenance details may be unavailable.",
            "checkpoint_created": "Checkpoint created",
            "checkpoint_imported": "Checkpoint imported",
            "checkpoint_updated": "Checkpoint updated",
            "checkpoint_deleted": "Checkpoint deleted",
            "checkpoint_not_found": "Checkpoint {checkpoint_id} was not found",
            "checkpoint_import_invalid_payload": "Checkpoint import payload validation failed",
            "checkpoint_update_invalid": "Checkpoint updates must provide at least one of label or note.",
            "draft_approved": "Draft action approved and written to canonical history",
            "draft_edited": "Draft action edited, approved, and written to canonical history",
            "draft_rejected": "Draft action rejected and not written to canonical history",
            "draft_regenerated": "Original draft marked regenerated and a replacement draft was created",
            "session_rolled_back": "Session rolled back to version {version}",
            "rollback_event_detail": "Session rolled back from version {from_version} to version {to_version}",
            "session_not_found": "Session {session_id} was not found",
            "snapshot_not_found": "Snapshot version {version} was not found",
            "viewer_id_required": "viewer_id is required for investigator views",
            "viewer_not_participant": "viewer_id {viewer_id} is not a session participant",
            "actor_not_participant": "actor_id {actor_id} is not a session participant",
            "draft_not_found": "Draft {draft_id} was not found",
            "draft_not_pending": "Draft {draft_id} is not pending review",
            "reviewer_not_authorized": "Only the session keeper may review this draft",
            "operator_not_authorized": "Only the session keeper may submit manual authoritative actions",
            "session_lifecycle_operator_not_authorized": "Only the session keeper may change the session lifecycle status",
            "keeper_prompt_operator_not_authorized": "Only the session keeper may update KP prompt status",
            "keeper_prompt_not_found": "KP prompt {prompt_id} was not found",
            "keeper_prompt_updated": "KP prompt updated",
            "keeper_prompt_status_updated": "KP prompt status updated to {status}",
            "keeper_prompt_status_invalid": "KP prompt cannot transition from {from_status} to {to_status}",
            "keeper_prompt_terminal": "KP prompt {prompt_id} is terminal and cannot change again",
            "keeper_prompt_aftermath_fields_unsupported": "This KP prompt does not support SAN aftermath adjudication fields.",
            "san_aftermath_completion_requires_resolution": "SAN aftermath resolution requires both an aftermath label and duration before completion.",
            "objective_not_found": "Objective {objective_id} was not found",
            "objective_already_completed": "Objective {objective} is already completed",
            "objective_not_completed": "Objective {objective} is not completed",
            "beat_not_found": "Scenario beat {beat_id} was not found",
            "beat_progression_not_available": "There is no legal next beat available for manual progression.",
            "beat_already_current": "Scenario beat {title} is already current",
            "scene_not_found": "Scene {scene_id} was not found",
            "scene_already_revealed": "Scene {title} is already revealed",
            "clue_already_revealed": "Clue {title} is already revealed",
            "keeper_clue_reveal_unconfirmed": "Explicitly confirm before revealing this clue to the table.",
            "keeper_clue_discovery_session_unavailable": "Only active or paused sessions accept investigation rulings.",
            "keeper_clue_discovery_unconfirmed": "Explicitly confirm this clue discovery ruling first.",
            "keeper_clue_discovery_already_resolved": "This investigator declaration already has a clue ruling and cannot be applied twice.",
            "keeper_clue_discovery_source_not_pending": "The selected investigator declaration is missing, already resolved, or not part of the pending turn.",
            "keeper_clue_discovery_source_not_public": "Clue rulings may only resolve public investigator declarations; use Keeper narration for private actions.",
            "keeper_clue_discovery_draft_pending": "This declaration already has a pending AI draft; approve, edit, or reject it first.",
            "keeper_clue_discovery_receipt_not_current": "The selected receipt is not the current effective rule result for this declaration.",
            "keeper_clue_discovery_check_required": "Clue rulings require a skill, combined-skill, or attribute check receipt.",
            "keeper_clue_discovery_push_pending": "This check still has a pending pushed-check request or authorization; finish or cancel it before ruling on the clue.",
            "keeper_clue_discovery_clue_unavailable": "Clue {title} has already entered discovery; continue with the existing clue reveal or sharing controls.",
            "keeper_clue_discovery_wrong_scene": "This clue does not belong to the current scene and cannot be bound to this investigation result.",
            "keeper_clue_discovery_core_fail_forward_required": "A failed core-clue check cannot result in no new information; choose partial fail-forward, private discovery, or party discovery.",
            "keeper_clue_discovery_partial_unsupported": "This clue has no fail-forward or alternate discovery path and cannot use a partial fail-forward ruling.",
            "keeper_clue_discovery_receipt_invalid": "The rule receipt lacks a verifiable effective roll result.",
            "keeper_clue_discovery_recorded": "The Keeper resolved the clue discovery; the player declaration is complete.",
            "keeper_clue_discovery_invalid": "The clue discovery ruling is invalid.",
            "keeper_character_state_session_unavailable": "Only active or paused sessions accept investigator state corrections.",
            "keeper_character_state_unconfirmed": "Explicitly confirm this character-state correction first.",
            "keeper_character_state_target_not_found": "Investigator {actor_id} was not found.",
            "keeper_character_state_human_target_required": "This control only adjusts human investigators; use isolated test tooling for AI test actors.",
            "keeper_character_state_hp_above_max": "HP cannot exceed the character-sheet maximum of {maximum}.",
            "keeper_character_state_mp_above_max": "MP cannot exceed the character-sheet maximum of {maximum}.",
            "keeper_character_state_san_above_max": "SAN cannot exceed the current Cthulhu Mythos-adjusted maximum of {maximum}.",
            "keeper_character_state_pending_damage": "This investigator still has damage pending after a hit; resolve or cancel that damage workflow first.",
            "keeper_character_state_wound_workflow_active": "This investigator is in a major-wound, unconscious, dying, stable, or death workflow; change HP through the dedicated wound controls.",
            "keeper_character_state_zero_hp_requires_wound_workflow": "Setting HP to zero requires the dedicated damage and wound-ruling workflow.",
            "keeper_character_state_pending_san": "This investigator still has a pending SAN check; resolve or cancel it first.",
            "keeper_character_state_reserved_label": "{label} is managed by the dedicated wound or SAN-aftermath workflow and cannot be changed here.",
            "keeper_character_state_same_status_operation": "The same persistent status cannot be added and removed in one correction.",
            "keeper_character_state_same_condition_operation": "The same temporary condition cannot be added and removed in one correction.",
            "keeper_character_state_status_exists": "Persistent status {label} already exists.",
            "keeper_character_state_status_missing": "Persistent status {label} was not found for removal.",
            "keeper_character_state_condition_exists": "Temporary condition {label} already exists.",
            "keeper_character_state_condition_missing": "Temporary condition {label} was not found for removal.",
            "keeper_character_state_unchanged": "Character state for {name} is unchanged.",
            "keeper_character_state_event": "The Keeper corrected {name}'s current character state: {summary}. Reason: {reason}",
            "keeper_character_state_recorded": "The Keeper corrected the current character state for {name}.",
            "keeper_character_state_invalid": "The character-state correction is invalid.",
            "keeper_inventory_unconfirmed": "Explicitly confirm this inventory change first.",
            "keeper_inventory_actor_not_found": "Investigator {actor_id} was not found.",
            "keeper_inventory_human_target_required": "This control only changes inventory for human investigators.",
            "keeper_inventory_human_destination_required": "Inventory can only be transferred to a human investigator.",
            "keeper_inventory_item_blank": "The item name must not be blank.",
            "keeper_inventory_item_too_long": "The item name must not exceed {maximum} characters.",
            "keeper_inventory_destination_not_allowed": "A destination investigator may only be selected for a transfer.",
            "keeper_inventory_item_exists": "Inventory item {item_name} already exists; use an explicit quantity or condition label to distinguish it.",
            "keeper_inventory_item_missing": "Inventory item {item_name} was not found.",
            "keeper_inventory_item_ambiguous": "Multiple equivalent inventory entries match {item_name}; the Keeper must clean up the duplicate records first.",
            "keeper_inventory_inventory_full": "This investigator has reached the development safety limit of {maximum} inventory entries.",
            "keeper_inventory_destination_required": "Select a destination investigator for an inventory transfer.",
            "keeper_inventory_same_actor_transfer": "An item cannot be transferred to the same investigator.",
            "keeper_inventory_destination_missing": "The destination investigator was not found.",
            "keeper_inventory_destination_item_exists": "The destination investigator already has {item_name}; use an explicit quantity or condition label to distinguish it.",
            "keeper_inventory_destination_inventory_full": "The destination investigator has reached the development safety limit of {maximum} inventory entries.",
            "keeper_inventory_event_add": "The Keeper added {item_name} to {name}'s inventory. Reason: {reason}",
            "keeper_inventory_event_remove": "The Keeper removed {item_name} from {name}'s inventory. Reason: {reason}",
            "keeper_inventory_event_transfer": "The Keeper confirmed that {source_name} transferred {item_name} to {destination_name}. Reason: {reason}",
            "keeper_inventory_recorded": "The Keeper recorded the custody change for inventory item {item_name}.",
            "keeper_inventory_invalid": "The inventory change is invalid.",
            "keeper_npc_state_session_unavailable": "Only active or paused sessions accept NPC state updates.",
            "keeper_npc_state_unconfirmed": "Explicitly confirm this NPC state update first.",
            "keeper_npc_state_not_found": "NPC {npc_id} was not found.",
            "keeper_npc_state_visibility_cannot_revoke": "An NPC already disclosed to investigators cannot be hidden again; roll back to a version before disclosure if it was accidental.",
            "keeper_npc_state_unchanged": "NPC state for {name} is unchanged; use Keeper narration to add narrative context.",
            "keeper_npc_state_recorded": "Recorded NPC state for {name}: {stance}.",
            "keeper_npc_state_public_event": "{name}: {note}",
            "keeper_npc_state_invalid": "The NPC state update is invalid.",
            "keeper_npc_social_session_unavailable": "Only active or paused sessions accept NPC interaction rulings.",
            "keeper_npc_social_unconfirmed": "Explicitly confirm this NPC interaction ruling first.",
            "keeper_npc_social_already_resolved": "This investigator declaration already has an NPC interaction ruling and cannot be applied twice.",
            "keeper_npc_social_source_not_pending": "The selected investigator declaration is missing, already resolved, or not part of the pending turn.",
            "keeper_npc_social_source_not_public": "NPC interaction rulings change table-visible state and may only resolve public investigator declarations.",
            "keeper_npc_social_draft_pending": "This declaration already has a pending AI draft; approve, edit, or reject it first.",
            "keeper_npc_social_receipt_not_current": "The selected receipt is not the current effective rule result for this declaration.",
            "keeper_npc_social_skill_required": "NPC interaction rulings require a skill check, not an attribute check.",
            "keeper_npc_social_skill_not_supported": "Skill {skill_name} is not a supported influence or Psychology check.",
            "keeper_npc_social_push_pending": "This check still has a pending pushed-check request or authorization; finish or cancel it before ruling on the NPC response.",
            "keeper_npc_social_outcome_invalid": "The selected ruling does not apply to this skill; Psychology records insight and does not directly change another person's stance.",
            "keeper_npc_social_npc_hidden": "The Keeper must disclose this NPC before recording a table-visible interaction outcome.",
            "keeper_npc_social_npc_absent": "This NPC is not present in the current scene and cannot be the target of this interaction.",
            "keeper_npc_social_insight_stance_change": "Psychology provides insight or opposition and cannot directly change an NPC stance.",
            "keeper_npc_social_no_change_stance_change": "An outcome of no change must preserve the NPC's existing stance.",
            "keeper_npc_social_receipt_invalid": "The rule receipt lacks a verifiable effective roll result.",
            "keeper_npc_social_recorded": "The Keeper resolved the interaction with {name}; the player declaration is complete.",
            "keeper_npc_social_invalid": "The NPC interaction ruling is invalid.",
            "keeper_live_control_completed": "This session is completed and no longer accepts keeper live control actions.",
            "state_conflict": "Session state version conflict, reload and try again",
            "database_temporarily_busy": "The local database is busy; reload and try again",
            "draft_stale": "Draft {draft_id} is stale because current version {current_version} is too far from draft version {created_at_version}",
            "draft_superseded": "Draft {draft_id} was superseded and cannot create another canonical outcome",
            "execution_handoff_mismatch": "Execution required deterministic handoff topic {expected_topic}, but current rules topic is {actual_topic}",
            "invalid_scene_transition": "Scene transition payload is invalid",
            "invalid_clue_update": "Clue state update payload is invalid",
            "invalid_character_update": "Character state update payload is invalid",
            "invalid_visibility_effect": "Visibility effect payload is invalid",
            "invalid_actor_list": "Actor list payload is invalid",
            "clue_not_found": "Clue {clue_ref} was not found",
            "execution_scene_transition": "Scene transitioned to {title}",
            "scene_transition_precondition_failed": "Scene transition precondition failed: current phase {current_phase}, required {required_phase}",
            "scene_transition_missing_clue": "Scene transition is missing prerequisite clue {clue_id}",
            "scene_transition_consequences": "consequence tags: {tags}",
            "execution_clue_updated": "Clue {title} was updated to {status}",
            "execution_character_updated": "Session character state updated for {actor_name}",
            "execution_inventory_updated": "Inventory updated for {actor_name}",
            "execution_status_updated": "Status effects updated for {actor_name}",
            "execution_npc_state_updated": "NPC state updated for {name}.",
            "execution_visibility_updated": "Visibility updated for clue {title}",
            "execution_scene_revealed": "Scene hint {scene_ref} was added to progression state",
            "execution_npc_attitude_updated": "NPC {npc_id} attitude updated to {attitude}",
            "execution_kp_prompt_queued": "Queued a KP prompt for beat {title}",
            "execution_scene_objective_completed": "Scene objective {objective} marked complete",
            "keeper_live_control_objective_completed": "Keeper marked objective complete: {objective}",
            "keeper_live_control_objective_reopened": "Keeper reopened objective: {objective}",
            "keeper_live_control_beat_advanced": "Keeper advanced to beat: {title}",
            "keeper_live_control_beat_not_reachable": "Current beat cannot advance directly to {title}",
            "keeper_live_control_clue_revealed": "Keeper revealed clue: {title}",
            "keeper_live_control_scene_revealed": "Keeper revealed scene: {title}",
            "session_status_updated": "Session status changed to {status}",
            "session_status_transition_invalid": "Session status cannot change from {from_status} to {to_status}",
            "scene_objective_completed_by_beat": "completed by beat {title}",
            "scene_objective_completed_by_keeper": "completed by keeper live control",
            "scene_revealed_initial": "initial scene revealed",
            "scene_revealed_by_transition": "scene {title} revealed by transition",
            "scene_revealed_by_beat": "scene revealed by beat {title}",
            "scene_revealed_by_keeper": "scene revealed by keeper live control",
            "kp_prompt_triggered_by_beat": "triggered by beat {title}",
            "beat_unlocked": "Scenario beat {title} unlocked",
            "beat_blocked": "Scenario beat {title} blocked",
            "beat_completed": "Scenario beat {title} completed",
            "beat_current": "Current scenario beat changed to {title}",
            "beat_fail_forward_activated": "Scenario beat {title} activated fail-forward via {clue_title}",
            "beat_reason_unlock_conditions_met": "unlock conditions met",
            "beat_reason_block_conditions_met": "block conditions met",
            "beat_reason_complete_conditions_met": "completion conditions met",
            "beat_reason_followup_unlocked": "follow-up consequence from beat {title}",
            "beat_reason_followup_blocked": "blocking consequence from beat {title}",
            "beat_reason_current_selected": "selected as the next current beat",
            "beat_reason_keeper_selected_next": "keeper manually selected the next legal beat",
            "beat_reason_fail_forward_non_blocking": "core clue fail-forward prevented a single-point failure",
            "unsupported_review_decision": "Unsupported review decision: {decision}",
        }
        catalog = zh_messages if language == LanguagePreference.ZH_CN else en_messages
        return catalog[key].format(**values)
