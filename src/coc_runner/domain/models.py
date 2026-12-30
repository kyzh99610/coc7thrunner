from __future__ import annotations

from coc_runner.domain.wound_treatment import TreatmentMethod as WoundTreatmentMethod, WoundTreatmentState

import re
from datetime import datetime, timezone
from typing import Annotated, Any, Literal, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from coc_runner.compat import StrEnum
from coc_runner.domain.case_ties import CaseTieBrief, CaseTieDistribution, TieKey, resolve_case_tie_keys
from coc_runner.domain.personal_memory import MemoryId, PersonalMemory, validate_personal_memories
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.companion_care import CareChoice, CompanionCare, CompanionRestRule
from coc_runner.domain.scenario_investigator_tracks import (
    MAX_INVESTIGATOR_TRACKS, InvestigatorTrackView, NarrationTrackSettlement, TrackKey, TrackValue,
)
from coc_runner.domain.check_difficulty import CheckDifficulty
from coc_runner.domain.automatic_fire import (
    FirearmFiringMode,
    automatic_fire_transition_rounds,
)
from coc_runner.domain.canonical_state import (
    CanonicalObjectiveStatus,
    CanonicalSceneStatus,
    CanonicalSceneGateStatus,
    CanonicalVisibilityScope,
    CanonicalWorldProjection,
    CanonicalWorldState,
    FightingManeuverEffectState,
    NpcFightingManeuverEffectState,
    NpcRuntimeState,
    WorldTimeState,
)
from coc_runner.domain.chase import (
    ChaseActionType,
    ChaseDifficulty,
    ChaseDirection,
    ChaseFirearmMode,
    ChaseObstacleKind,
    ChaseOutcomeCandidate,
    ChaseQuarryKind,
    ChaseRulesProfile,
    ChaseStatus,
    compute_movement_rate,
)
from coc_runner.domain.combat import (
    COC7_COMBAT_RULE_REFERENCE,
    COC7_COMBAT_SHEET_REFERENCE,
    CombatActorKind,
    CombatEndReason,
    CombatStatus,
    FirearmDefenseChoice,
    FirearmRangeBand,
    FightingManeuverEffect,
    FightingManeuverResolution,
    MeleeDamageBonusMode,
    NpcAttackMode,
    NpcCombatStatus,
    melee_impaling_extra_damage_expression,
)
from coc_runner.domain.clue_discovery import ClueContactChannel, ClueDiscoveryOutcomeKind
from coc_runner.domain.dice import (
    InvestigationRule,
    AttackDefenseMode,
    AttackResolution,
    D100Roll,
    HitLocation,
    OpposedCheckResolution,
    RollOutcome,
    maximum_damage_expression,
)
from coc_runner.domain.firearm_profiles import (
    FIREARM_DAMAGE_EXPRESSION_PATTERN,
    FirearmDamageBand,
    validate_firearm_damage_bands,
)
from coc_runner.domain.recovery import RecoveryRestQuality, WoundRecoveryTrack
from coc_runner.domain.campaign_settings import CampaignSettings
from coc_runner.domain.investigator_finances import (
    InvestigatorFinancialEra,
    InvestigatorLivingStandard,
    InvestigatorPurchaseResolutionKind,
)
from coc_runner.domain.location_state import (
    LocationAccessState,
    LocationStateEffect,
    SessionLocationState,
    VisibleLocationState,
)
from coc_runner.domain.inventory_adjustment import InventoryAdjustmentOperation
from coc_runner.domain.investigator_notebook import InvestigatorNotebookEntry
from coc_runner.domain.character_background import BackgroundDossier
from coc_runner.domain.observation_citation import validate_citations
from coc_runner.domain.handout_recovery import MAX_CHANGES as MAX_COPY_CHANGES, CopyChange, validate_copy_history
from coc_runner.domain.field_visit import MAX_STEPS as MAX_FIELD_STEPS, VisitStep, validate_field_visits
from coc_runner.domain.scene_moments import MAX_SIGHTINGS, Sighting, validate_sightings
from coc_runner.domain.document_consultation import (
    MAX_STEPS as MAX_CONSULTATION_STEPS,
    ConsultationStep,
    consultation_history,
)
from coc_runner.domain.notebook_evidence import NotebookEvidenceSource
from coc_runner.domain.notebook_communication import (
    NotebookShareRecord, SharedNotebookExcerpt, validate_communication_state,
)
from coc_runner.domain.sanity_loss import SanityLossPeriod
from coc_runner.domain.san_int import SanIntOpportunity
from coc_runner.domain.sanity_condition import InsanityKind, RecoveryBasis, SanityCondition
from coc_runner.domain.sanity_treatment import SanityTreatmentState, TreatmentMethod, treatment_month_index
from coc_runner.domain.group_skill_check import (
    GroupSkillCheckResolutionMode,
    GroupSkillCheckSkillMode,
)
from coc_runner.domain.combined_skill_check import CombinedSkillCheckResolutionMode
from coc_runner.domain.opposed_check import OpposedCheckReferenceKind
from coc_runner.domain.npc_social import (
    NpcSocialCheckMode,
    NpcSocialOutcomeKind,
    PersonalNpcAttitude,
)
from coc_runner.domain.npc_health import NpcHealthRulingKind
from coc_runner.domain.npc_combat_profile import NpcCombatPreparation, ScenarioNpcCombatProfile, ScenarioNpcFirearmProfile
from coc_runner.domain.npc_conversation import (
    NpcConversationKind,
    NpcConversationRecord,
    NpcConversationStatus,
    RecognitionBeat,
    ReportDelivery,
    VisibleNpcConversation,
    conversation_text,
)
from coc_runner.domain.game_calendar import CalendarDate
from coc_runner.domain.world_time import MAX_KEEPER_TIME_ADVANCE_MINUTES, PendingClockPlan, RecordedWorldTime
from coc_runner.domain.npc_schedule import (
    MAX_NPC_SCHEDULE_ENTRIES, NpcScheduleEntry, NpcScheduleTemplate, validate_npc_schedule_templates,
)
from coc_runner.domain.timed_plot import (
    MAX_TIMED_PLOT_ENTRIES, TIMED_PLOT_PRIVATE_NARRATION, RecipientId, TimedPlotEntry, TimedPlotPlan,
    branch_scopes, private_plot_scopes, validate_decision_groups, validate_timed_plot_plans,
)
from coc_runner.domain.joint_fronts import JointFronts, check_simultaneous_sites
from coc_runner.domain.npc_investigation import (
    MAX_NPC_INVESTIGATIONS, NpcInvestigation, NpcInvestigationPlan, NpcInvestigationSpec, NpcSearchChoice,
    check_independent_investigation, validate_investigation_sequence, validate_npc_investigation_plans,
)
from coc_runner.domain.scenario_authoring_limits import (
    MAX_ENDING_AFTERWORDS,
    MAX_ARCHIVED_HANDOUT_LENGTH, MAX_ENDING_OUTCOME_ROUTES, MAX_ENDING_OUTCOME_ROUTE_SIZE, MAX_OBSERVATIONS, MAX_PERSONAL_ENDING_GROUP, ROW_LIMITS,
    MAX_SCENE_CLUE_ROUTES, MAX_SCENE_CLUE_ROUTE_SIZE,
)
from coc_runner.domain.scenario_clue_routes import complete_clue_routes, distinct_clue_routes
from coc_runner.domain.scenario_epilogue import (
    AfterwordText, EndingPriority, PersonalEpilogues, PersonalEpilogueText, check_afterword_refs,
    check_ending_priorities, validate_personal_epilogue_recipients,
)


DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE = "deterministic_rule_check_receipt"
COMPANION_RELIEF_RECEIPT = "deterministic_companion_relief_receipt"
KEEPER_COMBINED_SKILL_CHECK_PROMPT_ACTION_TYPE = (
    "keeper_combined_skill_check_prompt"
)
KEEPER_COMBINED_SKILL_CHECK_PROMPT_CANCEL_ACTION_TYPE = (
    "keeper_combined_skill_check_prompt_cancelled"
)
KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE = "keeper_opposed_check_prompt"
KEEPER_OPPOSED_CHECK_PROMPT_CANCEL_ACTION_TYPE = (
    "keeper_opposed_check_prompt_cancelled"
)
KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE = "keeper_san_check_prompt"
KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE = "keeper_san_check_prompt_cancelled"
DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE = "deterministic_san_check_receipt"
KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE = "keeper_san_aftermath_resolution"
KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE = "keeper_san_aftermath_cleared"
INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE = "investigator_push_check_request"
KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE = "keeper_push_check_authorization"
KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE = "keeper_push_check_rejection"
KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE = (
    "keeper_push_check_authorization_cancelled"
)
INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE = "investigator_clue_share_request"
KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE = "keeper_clue_share_approval"
KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE = "keeper_clue_share_rejection"
DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE = (
    "deterministic_pushed_rule_check_receipt"
)
DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE = (
    "deterministic_luck_spend_receipt"
)
DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE = (
    "deterministic_chase_check_receipt"
)
DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE = (
    "deterministic_chase_speed_check_receipt"
)
DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE = (
    "deterministic_chase_movement_receipt"
)
DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE = (
    "deterministic_skill_development_receipt"
)
DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE = (
    "deterministic_luck_recovery_receipt"
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class LanguagePreference(StrEnum):
    ZH_CN = "zh-CN"
    EN_US = "en-US"


class VisibilityScope(StrEnum):
    PUBLIC = "public"
    INVESTIGATOR_PRIVATE = "investigator_private"
    KP_ONLY = "kp_only"
    SHARED_SUBSET = "shared_subset"
    SHARED_CLUE = "shared_clue"
    HIDDEN_CLUE = "hidden_clue"
    SYSTEM_INTERNAL = "system_internal"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"
    REGENERATED = "regenerated"
    INVALIDATED = "invalidated"


class ReviewDecisionType(StrEnum):
    APPROVE = "approve"
    EDIT = "edit"
    REJECT = "reject"
    REGENERATE = "regenerate"
    MANUAL_OVERRIDE = "manual_override"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ClueProgressState(StrEnum):
    UNDISCOVERED = "undiscovered"
    DISCOVERED = "discovered"
    PARTIALLY_UNDERSTOOD = "partially_understood"
    SHARED_WITH_PARTY = "shared_with_party"
    PRIVATE_TO_ACTOR = "private_to_actor"


class ParticipantKind(StrEnum):
    HUMAN = "human"
    AI = "ai"


class ParticipantAttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"


class ActorType(StrEnum):
    KEEPER = "keeper"
    INVESTIGATOR = "investigator"
    NPC = "npc"
    SYSTEM = "system"


class ViewerRole(StrEnum):
    KEEPER = "keeper"
    INVESTIGATOR = "investigator"


class SessionStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"


class ScenarioConclusionOutcome(StrEnum):
    RESOLVED = "resolved"
    PARTIAL = "partial"
    FAILED = "failed"
    ABANDONED = "abandoned"


class DevelopmentPhaseStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class HitLocationStatus(StrEnum):
    ROLLED = "rolled"
    KP_OVERRIDE = "kp_override"


class KeeperWoundResolution(StrEnum):
    KEEP_RESCUE_WINDOW_OPEN = "keep_rescue_window_open"
    STABILIZE_UNCONSCIOUS = "stabilize_unconscious"
    CONFIRM_DEATH = "confirm_death"


class EventType(StrEnum):
    SESSION_STARTED = "session_started"
    PLAYER_ACTION = "player_action"
    REVIEWED_ACTION = "reviewed_action"
    MANUAL_ACTION = "manual_action"
    IMPORT = "import"
    ROLLBACK = "rollback"


class AuditActionType(StrEnum):
    DRAFT_CREATED = "draft_created"
    REVIEW_DECISION = "review_decision"
    KEEPER_PROMPT_UPDATED = "keeper_prompt_updated"
    HOOK_MATERIAL_UPDATED = "hook_material_updated"
    KEEPER_LIVE_CONTROL = "keeper_live_control"
    NPC_CONVERSATION_SHARE_REQUEST = "npc_conversation_share_request"
    INVESTIGATOR_NOTE_SAVED = "investigator_note_saved"
    INVESTIGATOR_RETURN_REQUESTED = "investigator_return_requested"
    NOTEBOOK_COMMUNICATION = "notebook_communication"
    DOCUMENT_PAIRING = "document_pairing"
    DOCUMENT_CONSULTATION = "document_consultation"
    HANDOUT_RECOVERY = "handout_recovery"
    FIELD_VISIT = "field_visit"
    SCENE_SIGHTING = "scene_sighting"
    NPC_LETTER = "npc_letter"
    NPC_VISIT = "npc_visit"
    PERSONAL_MEMORY = "personal_memory"
    NPC_MIDWAY_REPLY = "npc_midway_reply"
    OBSERVATION_CITED = "observation_cited"
    SIMULTANEOUS_OUTCOMES = "simultaneous_outcomes"
    PLAYER_DECLARATION_WITHDRAWN = "player_declaration_withdrawn"
    IMPORT = "import"
    ROLLBACK = "rollback"


class AuthoritativeActionSource(StrEnum):
    REVIEWED_DRAFT = "reviewed_draft"
    HUMAN_PLAYER = "human_player"
    MANUAL_OPERATOR = "manual_operator"


class EffectContractOrigin(StrEnum):
    EXPLICIT = "explicit"
    LEGACY_STRUCTURED_ACTION = "legacy_structured_action"


class TriggerVisibilityMode(StrEnum):
    ACTOR = "actor"
    PARTY = "party"


class VisibilityEffectTarget(StrEnum):
    CLUE = "clue"


class ScenarioBeatTransitionType(StrEnum):
    UNLOCKED = "unlocked"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    CURRENT = "current"
    FAIL_FORWARD_ACTIVATED = "fail_forward_activated"


class ScenarioBeatStatus(StrEnum):
    LOCKED = "locked"
    UNLOCKED = "unlocked"
    CURRENT = "current"
    COMPLETED = "completed"
    BLOCKED = "blocked"


class KeeperPromptStatus(StrEnum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
    COMPLETED = "completed"


class KeeperPromptPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


CAMPAIGN_THREAD_CONTINUATION_CATEGORY = "campaign_continuity"


class ObjectiveOrigin(StrEnum):
    SCENE = "scene"
    BEAT_FALLBACK = "beat_fallback"


class CharacterImportSyncPolicy(StrEnum):
    INITIALIZE_IF_MISSING = "initialize_if_missing"
    REFRESH_STATIC_FIELDS_ONLY = "refresh_static_fields_only"
    REFRESH_WITH_MERGE = "refresh_with_merge"
    FORCE_REPLACE = "force_replace"


class CharacterAttributes(BaseModel):
    strength: int = Field(ge=1, le=99)
    constitution: int = Field(ge=1, le=99)
    size: int = Field(ge=1, le=99)
    dexterity: int = Field(ge=1, le=99)
    appearance: int = Field(ge=1, le=99)
    intelligence: int = Field(ge=1, le=99)
    power: int = Field(ge=1, le=99)
    education: int = Field(ge=1, le=99)


class CharacterWeaponProfile(BaseModel):
    weapon_id: str = Field(
        default_factory=lambda: f"weapon-{uuid4().hex}",
        min_length=1,
        max_length=120,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    name: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(min_length=1, max_length=80)
    card_skill_value: int = Field(ge=1, le=100)
    damage_expression: str = Field(
        min_length=1,
        max_length=40,
        pattern=FIREARM_DAMAGE_EXPRESSION_PATTERN,
    )
    base_range_yards: int = Field(ge=1, le=5000)
    range_damage_bands: list[FirearmDamageBand] = Field(
        default_factory=list,
        max_length=3,
        exclude_if=lambda value: not value,
    )
    impaling: bool = False
    attacks_per_round: str = Field(default="1", min_length=1, max_length=20)
    magazine_capacity: int = Field(ge=1, le=500)
    malfunction_threshold: int = Field(ge=1, le=100)
    starting_reserve_ammo: int = Field(default=0, ge=0, le=5000)
    source_anchor: str | None = Field(default=None, max_length=160)

    @field_validator("name", "skill_name", "attacks_per_round", "source_anchor", mode="before")
    @classmethod
    def normalize_weapon_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return value.strip()

    @field_validator("damage_expression", mode="before")
    @classmethod
    def normalize_weapon_damage_expression(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_range_damage_profile(self) -> "CharacterWeaponProfile":
        validate_firearm_damage_bands(
            damage_expression=self.damage_expression,
            base_range_yards=self.base_range_yards,
            range_damage_bands=self.range_damage_bands,
        )
        return self


class CharacterMeleeWeaponProfile(BaseModel):
    weapon_id: str = Field(
        default_factory=lambda: f"melee-weapon-{uuid4().hex}",
        min_length=1,
        max_length=120,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    name: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(min_length=1, max_length=80)
    card_skill_value: int = Field(ge=1, le=100)
    damage_expression: str = Field(
        min_length=1,
        max_length=40,
        pattern=FIREARM_DAMAGE_EXPRESSION_PATTERN,
    )
    damage_bonus_mode: MeleeDamageBonusMode = MeleeDamageBonusMode.NONE
    impaling: bool = False
    source_anchor: str | None = Field(default=None, max_length=160)

    @field_validator("name", "skill_name", "source_anchor", mode="before")
    @classmethod
    def normalize_melee_weapon_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return value.strip()

    @field_validator("damage_expression", mode="before")
    @classmethod
    def normalize_melee_weapon_damage_expression(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return re.sub(r"\s+", "", value).lower()

    @model_validator(mode="after")
    def validate_melee_weapon_damage(self) -> "CharacterMeleeWeaponProfile":
        if maximum_damage_expression(self.damage_expression) <= 0:
            raise ValueError("melee weapon damage must be positive")
        if self.impaling:
            melee_impaling_extra_damage_expression(self.damage_expression)
        return self


class Character(BaseModel):
    id: str = Field(default_factory=lambda: f"character-{uuid4().hex}")
    name: str = Field(min_length=1, max_length=80)
    occupation: str = Field(min_length=1, max_length=80)
    age: int = Field(ge=15, le=99)
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    attributes: CharacterAttributes
    skills: dict[str, int] = Field(default_factory=dict)
    weapons: list[CharacterWeaponProfile] = Field(
        default_factory=list,
        max_length=12,
        exclude_if=lambda value: not value,
    )
    melee_weapons: list[CharacterMeleeWeaponProfile] = Field(
        default_factory=list,
        max_length=12,
        exclude_if=lambda value: not value,
    )
    armor_value: int = Field(
        default=0,
        ge=0,
        le=99,
        exclude_if=lambda value: value == 0,
    )
    starting_luck: int = Field(default=50, ge=0, le=99)
    notes: str | None = None

    @field_validator("skills")
    @classmethod
    def validate_skills(cls, skills: dict[str, int]) -> dict[str, int]:
        for skill_name, score in skills.items():
            if not skill_name.strip():
                raise ValueError("skill names must not be blank")
            if not 0 <= score <= 100:
                raise ValueError("skill scores must be between 0 and 100")
        return skills

    @field_validator("weapons")
    @classmethod
    def validate_weapons(
        cls,
        weapons: list[CharacterWeaponProfile],
    ) -> list[CharacterWeaponProfile]:
        weapon_ids = [weapon.weapon_id for weapon in weapons]
        if len(weapon_ids) != len(set(weapon_ids)):
            raise ValueError("character weapon ids must be unique")
        return weapons

    @field_validator("melee_weapons")
    @classmethod
    def validate_melee_weapons(
        cls,
        weapons: list[CharacterMeleeWeaponProfile],
    ) -> list[CharacterMeleeWeaponProfile]:
        weapon_ids = [weapon.weapon_id for weapon in weapons]
        if len(weapon_ids) != len(set(weapon_ids)):
            raise ValueError("character melee weapon ids must be unique")
        return weapons

    @computed_field(return_type=int)
    @property
    def max_hit_points(self) -> int:
        return max(1, (self.attributes.constitution + self.attributes.size) // 10)

    @computed_field(return_type=int)
    @property
    def max_magic_points(self) -> int:
        return max(1, self.attributes.power // 5)

    @computed_field(return_type=int)
    @property
    def starting_sanity(self) -> int:
        return self.attributes.power

    @computed_field(return_type=int)
    @property
    def movement_rate(self) -> int:
        return compute_movement_rate(
            strength=self.attributes.strength,
            dexterity=self.attributes.dexterity,
            size=self.attributes.size,
            age=self.age,
        )


class CharacterSecrets(BaseModel):
    private_notes: list[str] = Field(default_factory=list)
    personal_clues: list[str] = Field(default_factory=list)
    personal_goals: list[str] = Field(default_factory=list)
    hidden_flags: list[str] = Field(default_factory=list)
    knowledge_history: list[str] = Field(default_factory=list)


class ClueDiscoveryTrigger(BaseModel):
    action_types: list[str] = Field(default_factory=list)
    required_topic: str | None = None
    status_on_discovery: ClueProgressState = ClueProgressState.DISCOVERED
    reveal_to: TriggerVisibilityMode = TriggerVisibilityMode.ACTOR
    assign_to_actor: bool = True
    discovered_via: str | None = None


class ClueFailForwardTrigger(BaseModel):
    action_types: list[str] = Field(default_factory=list)
    required_topic: str | None = None
    fallback_status: ClueProgressState = ClueProgressState.PARTIALLY_UNDERSTOOD
    reveal_to: TriggerVisibilityMode = TriggerVisibilityMode.ACTOR
    assign_to_actor: bool = False
    discovered_via: str = "fail_forward"


class SceneTransitionEffect(BaseModel):
    scene_id: str | None = None
    title: str | None = None
    summary: str | None = None
    phase: str | None = None
    required_current_phase: str | None = None
    required_discovered_clue_ids: list[str] = Field(default_factory=list)
    consequence_tags: list[str] = Field(default_factory=list)
    consequence_notes: list[str] = Field(default_factory=list)


class ClueStateEffect(BaseModel):
    clue_id: str | None = None
    clue_title: str | None = None
    status: ClueProgressState | None = None
    visibility_scope: VisibilityScope | None = None
    visible_to: list[str] = Field(default_factory=list)
    add_visible_to: list[str] = Field(default_factory=list)
    remove_visible_to: list[str] = Field(default_factory=list)
    discovered_by: list[str] = Field(default_factory=list)
    add_discovered_by: list[str] = Field(default_factory=list)
    remove_discovered_by: list[str] = Field(default_factory=list)
    owner_actor_ids: list[str] = Field(default_factory=list)
    add_owner_actor_ids: list[str] = Field(default_factory=list)
    remove_owner_actor_ids: list[str] = Field(default_factory=list)
    discovered_via: str | None = None
    share_with_party: bool = False
    private_to_actor_ids: list[str] = Field(default_factory=list)
    activate_fail_forward: bool = False


class CharacterStatEffect(BaseModel):
    actor_id: str
    current_hit_points: int | None = Field(default=None, ge=0)
    current_magic_points: int | None = Field(default=None, ge=0)
    current_sanity: int | None = Field(default=None, ge=0, le=99)
    current_luck: int | None = Field(default=None, ge=0, le=99)
    hp_delta: int | None = None
    mp_delta: int | None = None
    san_delta: int | None = None
    luck_delta: int | None = None


class InventoryEffect(BaseModel):
    actor_id: str
    add_items: list[str] = Field(default_factory=list)
    remove_items: list[str] = Field(default_factory=list)


class InvestigatorPurchaseRecord(BaseModel):
    purchase_id: str = Field(default_factory=lambda: f"purchase-{uuid4().hex}")
    item_name: str = Field(min_length=1, max_length=120)
    price_cents: int = Field(ge=0)
    resolution: InvestigatorPurchaseResolutionKind
    cash_before_cents: int = Field(ge=0)
    cash_after_cents: int = Field(ge=0)
    cash_deducted_cents: int = Field(ge=0)
    added_to_inventory: bool
    adjudicated_by_operator_id: str = Field(min_length=1, max_length=80)
    rules_reference: str = Field(min_length=1, max_length=160)
    created_at: datetime = Field(default_factory=utc_now)


class FinancialEffect(BaseModel):
    actor_id: str
    cash_delta_cents: int = Field(le=0)
    purchase_record: InvestigatorPurchaseRecord


class VisibilityEffect(BaseModel):
    target_kind: VisibilityEffectTarget = VisibilityEffectTarget.CLUE
    target_id: str | None = None
    target_title: str | None = None
    visibility_scope: VisibilityScope | None = None
    visible_to: list[str] = Field(default_factory=list)
    add_visible_to: list[str] = Field(default_factory=list)
    remove_visible_to: list[str] = Field(default_factory=list)


class StatusEffect(BaseModel):
    actor_id: str
    add_status_effects: list[str] = Field(default_factory=list)
    remove_status_effects: list[str] = Field(default_factory=list)
    add_temporary_conditions: list[str] = Field(default_factory=list)
    remove_temporary_conditions: list[str] = Field(default_factory=list)
    add_private_notes: list[str] = Field(default_factory=list)
    remove_private_notes: list[str] = Field(default_factory=list)
    add_secret_state_refs: list[str] = Field(default_factory=list)
    remove_secret_state_refs: list[str] = Field(default_factory=list)


class NpcStateEffect(BaseModel):
    npc_id: str = Field(min_length=1, max_length=160)
    stance: str = Field(min_length=1, max_length=120)
    known_to_investigators: bool
    present_in_current_scene: bool
    known_to_actor_ids: list[str] | None = Field(
        default=None, max_length=8, exclude_if=lambda value: value is None
    )

    @field_validator("npc_id", "stance")
    @classmethod
    def normalize_npc_state_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("NPC state text must not be blank")
        return normalized

    @field_validator("known_to_actor_ids")
    @classmethod
    def validate_known_to_actor_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value or any(not actor_id.strip() for actor_id in value):
            raise ValueError("NPC 已知调查员列表不能为空。")
        if len(value) != len(set(value)):
            raise ValueError("NPC 已知调查员不能重复。")
        return value


class ActionEffects(BaseModel):
    scene_transitions: list[SceneTransitionEffect] = Field(default_factory=list)
    clue_state_effects: list[ClueStateEffect] = Field(default_factory=list)
    character_stat_effects: list[CharacterStatEffect] = Field(default_factory=list)
    inventory_effects: list[InventoryEffect] = Field(default_factory=list)
    financial_effects: list[FinancialEffect] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )
    visibility_effects: list[VisibilityEffect] = Field(default_factory=list)
    status_effects: list[StatusEffect] = Field(default_factory=list)
    npc_state_effects: list[NpcStateEffect] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )
    location_state_effects: list[LocationStateEffect] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )


class AppliedEffectRecord(BaseModel):
    effect_type: str = Field(min_length=1)
    target_ref: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    reversible_by_rollback: bool = True


class ScenarioClue(BaseModel):
    clue_id: str = Field(default_factory=lambda: f"clue-{uuid4().hex}")
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1)
    status: ClueProgressState = ClueProgressState.UNDISCOVERED
    visibility_scope: VisibilityScope = VisibilityScope.PUBLIC
    visible_to: list[str] = Field(default_factory=list)
    core_clue_flag: bool = False
    alternate_paths: list[str] = Field(default_factory=list)
    fail_forward_text: str | None = None
    discovered_by: list[str] = Field(default_factory=list)
    owner_actor_ids: list[str] = Field(default_factory=list)
    discovered_via: str | None = None
    discovery_triggers: list[ClueDiscoveryTrigger] = Field(default_factory=list)
    fail_forward_triggers: list[ClueFailForwardTrigger] = Field(default_factory=list)
    last_updated_at: datetime = Field(default_factory=utc_now)
    language_preference: LanguagePreference = LanguagePreference.ZH_CN

    @model_validator(mode="after")
    def validate_core_clue_support(self) -> "ScenarioClue":
        if self.core_clue_flag and not (self.alternate_paths or self.fail_forward_text):
            raise ValueError(
                "core clues require alternate_paths or fail_forward_text for fail-forward support"
            )
        return self


class ClueStateCondition(BaseModel):
    clue_id: str | None = None
    clue_title: str | None = None
    state: ClueProgressState

    @model_validator(mode="after")
    def validate_clue_ref(self) -> "ClueStateCondition":
        if self.clue_id or self.clue_title:
            return self
        raise ValueError("clue_state conditions require clue_id or clue_title")


class ClueDiscoveredCondition(BaseModel):
    clue_id: str | None = None
    clue_title: str | None = None

    @model_validator(mode="after")
    def validate_clue_ref(self) -> "ClueDiscoveredCondition":
        if self.clue_id or self.clue_title:
            return self
        raise ValueError("clue_discovered conditions require clue_id or clue_title")


class SceneIsCondition(BaseModel):
    scene_id: str | None = None
    title: str | None = None
    phase: str | None = None

    @model_validator(mode="after")
    def validate_scene_ref(self) -> "SceneIsCondition":
        if self.scene_id or self.title or self.phase:
            return self
        raise ValueError("scene_is conditions require scene_id, title, or phase")


class ActorHasStatusCondition(BaseModel):
    actor_id: str
    status: str = Field(min_length=1)


class AnyActorHasStatusCondition(BaseModel):
    status: str = Field(min_length=1)
    actor_ids: list[str] = Field(default_factory=list)


class ClueVisibleToActorCondition(BaseModel):
    actor_id: str
    clue_id: str | None = None
    clue_title: str | None = None

    @model_validator(mode="after")
    def validate_clue_ref(self) -> "ClueVisibleToActorCondition":
        if self.clue_id or self.clue_title:
            return self
        raise ValueError("clue_visible_to_actor conditions require clue_id or clue_title")


class ActorOwnsClueCondition(BaseModel):
    actor_id: str
    clue_id: str | None = None
    clue_title: str | None = None

    @model_validator(mode="after")
    def validate_clue_ref(self) -> "ActorOwnsClueCondition":
        if self.clue_id or self.clue_title:
            return self
        raise ValueError("actor_owns_clue conditions require clue_id or clue_title")


class BeatStatusIsCondition(BaseModel):
    beat_id: str = Field(min_length=1)
    status: ScenarioBeatStatus


class CurrentSceneInCondition(BaseModel):
    scene_ids: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)
    phases: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_scene_scope(self) -> "CurrentSceneInCondition":
        if self.scene_ids or self.titles or self.phases:
            return self
        raise ValueError("current_scene_in conditions require scene_ids, titles, or phases")


class HandoffTopicCondition(BaseModel):
    topic: str = Field(min_length=1)


class DeterministicHandoffTopicCondition(BaseModel):
    topic: str = Field(min_length=1)


class ReviewRequiredCondition(BaseModel):
    expected: bool = True


class BeatCondition(BaseModel):
    all_of: list["BeatCondition"] = Field(default_factory=list)
    any_of: list["BeatCondition"] = Field(default_factory=list)
    clue_discovered: ClueDiscoveredCondition | None = None
    clue_state: ClueStateCondition | None = None
    scene_is: SceneIsCondition | None = None
    current_scene_in: CurrentSceneInCondition | None = None
    actor_has_status: ActorHasStatusCondition | None = None
    any_actor_has_status: AnyActorHasStatusCondition | None = None
    clue_visible_to_actor: ClueVisibleToActorCondition | None = None
    actor_owns_clue: ActorOwnsClueCondition | None = None
    beat_status_is: BeatStatusIsCondition | None = None
    deterministic_handoff_topic_matches: DeterministicHandoffTopicCondition | None = None
    handoff_topic_matches: HandoffTopicCondition | None = None
    review_required: ReviewRequiredCondition | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> "BeatCondition":
        branches = 0
        if self.all_of:
            branches += 1
        if self.any_of:
            branches += 1
        if any(
            leaf is not None
            for leaf in (
                self.clue_discovered,
                self.clue_state,
                self.scene_is,
                self.current_scene_in,
                self.actor_has_status,
                self.any_actor_has_status,
                self.clue_visible_to_actor,
                self.actor_owns_clue,
                self.beat_status_is,
                self.deterministic_handoff_topic_matches,
                self.handoff_topic_matches,
                self.review_required,
            )
        ):
            branches += 1
        if branches != 1:
            raise ValueError(
                "beat conditions must define exactly one of all_of, any_of, or a single leaf condition"
            )
        return self


class BeatConsequence(BaseModel):
    unlock_beat_ids: list[str] = Field(default_factory=list)
    block_beat_ids: list[str] = Field(default_factory=list)
    activate_fail_forward_for_clue_ids: list[str] = Field(default_factory=list)
    reveal_clues: list["RevealClueConsequence"] = Field(default_factory=list)
    reveal_scenes: list["RevealSceneConsequence"] = Field(default_factory=list)
    apply_statuses: list["ApplyStatusConsequence"] = Field(default_factory=list)
    npc_attitude_updates: list["UpdateNPCAttitudeConsequence"] = Field(default_factory=list)
    grant_private_notes: list["GrantPrivateNoteConsequence"] = Field(default_factory=list)
    queue_kp_prompts: list["QueueKPPromptConsequence"] = Field(default_factory=list)
    mark_scene_objectives_complete: list["MarkSceneObjectiveCompleteConsequence"] = Field(
        default_factory=list
    )


class RevealClueConsequence(BaseModel):
    clue_id: str | None = None
    clue_title: str | None = None
    status: ClueProgressState = ClueProgressState.DISCOVERED
    share_with_party: bool = True
    visible_to_actor_ids: list[str] = Field(default_factory=list)
    owner_actor_ids: list[str] = Field(default_factory=list)
    discovered_by_actor_ids: list[str] = Field(default_factory=list)
    discovered_via: str | None = None

    @model_validator(mode="after")
    def validate_clue_ref(self) -> "RevealClueConsequence":
        if self.clue_id or self.clue_title:
            return self
        raise ValueError("reveal_clue consequences require clue_id or clue_title")


class RevealSceneConsequence(BaseModel):
    scene_id: str | None = None
    scene_ref: str | None = None
    summary: str | None = None

    @model_validator(mode="after")
    def validate_scene_ref(self) -> "RevealSceneConsequence":
        if self.scene_id or self.scene_ref:
            return self
        raise ValueError("reveal_scene consequences require scene_id or scene_ref")


class ApplyStatusConsequence(BaseModel):
    actor_id: str
    add_status_effects: list[str] = Field(default_factory=list)
    add_temporary_conditions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_status_payload(self) -> "ApplyStatusConsequence":
        if self.add_status_effects or self.add_temporary_conditions:
            return self
        raise ValueError("apply_status consequences require at least one status or temporary condition")


class UpdateNPCAttitudeConsequence(BaseModel):
    npc_id: str = Field(min_length=1)
    attitude: str = Field(min_length=1)
    note: str | None = None


class GrantPrivateNoteConsequence(BaseModel):
    actor_id: str
    note: str = Field(min_length=1)


class QueueKPPromptConsequence(BaseModel):
    prompt_text: str = Field(min_length=1)
    category: str | None = None
    scene_id: str | None = None
    priority: KeeperPromptPriority = KeeperPromptPriority.MEDIUM
    assigned_to: str | None = None
    expires_after_beat: str | None = None
    reason: str | None = None


class MarkSceneObjectiveCompleteConsequence(BaseModel):
    objective_id: str | None = None
    scene_id: str | None = None
    objective_label: str | None = None
    beat_id: str | None = None


class SceneObjective(BaseModel):
    objective_id: str = Field(default_factory=lambda: f"objective-{uuid4().hex}")
    text: str = Field(min_length=1)
    beat_id: str | None = None
    notes: str | None = None
    keeper_only: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)


class SuggestionHookMaterial(BaseModel):
    hook_id: str = Field(default_factory=lambda: f"hook-{uuid4().hex}")
    hook_label: str = Field(min_length=1, max_length=80)
    hook_text: str = Field(min_length=1, max_length=200)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ScenarioScene(BaseModel):
    scene_id: str = Field(default_factory=lambda: f"scene-{uuid4().hex}")
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1)
    phase: str = Field(default="investigation", min_length=1, max_length=40)
    visibility_scope: VisibilityScope = VisibilityScope.PUBLIC
    visible_to: list[str] = Field(default_factory=list)
    revealed: bool = False
    known_to_actor_ids: list[str] | None = Field(
        default=None, max_length=8, exclude_if=lambda value: value is None,
    )
    entry_policy: Literal["keeper", "open", "clues"] = Field(
        default="keeper", exclude_if=lambda value: value == "keeper",
    )
    entry_clue_ids: list[str] = Field(default_factory=list, max_length=16, exclude_if=lambda value: not value)
    entry_clue_routes: list[Annotated[
        list[str], Field(min_length=1, max_length=MAX_SCENE_CLUE_ROUTE_SIZE),
    ]] = Field(default_factory=list, max_length=MAX_SCENE_CLUE_ROUTES, exclude_if=lambda value: not value)
    linked_clue_ids: list[str] = Field(default_factory=list)
    scene_objectives: list[SceneObjective] = Field(default_factory=list)
    keeper_notes: list[str] = Field(default_factory=list)
    runtime_notes: list[str] = Field(default_factory=list)
    suggestion_hooks: list[SuggestionHookMaterial] = Field(default_factory=list)

    @field_validator("known_to_actor_ids")
    @classmethod
    def validate_known_actors(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and (len(value) != len(set(value)) or any(not actor.strip() for actor in value)):
            raise ValueError("scene knowledge recipients must be unique nonempty actor IDs")
        return value

    @model_validator(mode="after")
    def validate_entry_requirements(self) -> Self:
        if (self.entry_policy == "clues") != bool(self.entry_clue_ids or self.entry_clue_routes):
            raise ValueError("scene clue entry policy requires common clue IDs or alternative routes")
        if not distinct_clue_routes(self.entry_clue_ids, self.entry_clue_routes):
            raise ValueError("scene clue routes must be distinct, non-redundant, and separate from common clues")
        return self


class ScenarioNPC(BaseModel):
    npc_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=80)
    role: str | None = None
    initial_attitude: str = Field(default="neutral", min_length=1)
    initial_scene_id: str | None = Field(default=None, min_length=1, exclude_if=lambda value: value is None)
    keeper_notes: list[str] = Field(default_factory=list)
    combat_profile: ScenarioNpcCombatProfile | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )


class KeeperOutcomeSpec(BaseModel):
    scene_id: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)
    reporter_npc_id: str | None = Field(default=None, min_length=1, max_length=120, exclude_if=lambda value: value is None)
    deadline_timed_plot_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda value: value is None)
    required_evidence_clue_ids: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["clue"], exclude_if=lambda value: not value,
    )
    requires_player_declaration: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    requires_all_player_declarations: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    requires_scene_player_declarations: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    personal_ending_group: str = Field(
        default="", strict=True, max_length=MAX_PERSONAL_ENDING_GROUP, exclude_if=lambda value: not value,
    )

    @field_validator("personal_ending_group", mode="before")
    @classmethod
    def trim_personal_ending_group(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def player_choice_cannot_be_reported(self) -> "KeeperOutcomeSpec":
        if len(set(self.required_evidence_clue_ids)) != len(self.required_evidence_clue_ids):
            raise ValueError("重大结果的必要证据不能重复。")
        if self.requires_all_player_declarations and (self.requires_player_declaration or self.personal_ending_group):
            raise ValueError("全队共同决定不能同时设为单人声明或个人结局。")
        if self.requires_scene_player_declarations and (
            self.requires_player_declaration or self.requires_all_player_declarations or self.personal_ending_group
        ):
            raise ValueError("现场小组声明不能同时设为单人声明、全队共同决定或个人结局。")
        if self.personal_ending_group and not self.requires_player_declaration:
            raise ValueError("个人结局必须由该调查员亲自声明。")
        if self.reporter_npc_id is not None and (
            self.requires_player_declaration or self.requires_all_player_declarations or self.requires_scene_player_declarations
        ):
            raise ValueError("需玩家亲自声明的结果不能由 NPC 异地回报。")
        return self


class ScenarioBeat(BaseModel):
    beat_id: str = Field(default_factory=lambda: f"beat-{uuid4().hex}")
    title: str = Field(min_length=1, max_length=120)
    status: ScenarioBeatStatus = ScenarioBeatStatus.LOCKED
    scene_objective: str | None = None
    required_clues: list[str] = Field(default_factory=list)
    optional_clues: list[str] = Field(default_factory=list)
    start_unlocked: bool = False
    keeper_confirmation_required: bool = False
    keeper_outcome: KeeperOutcomeSpec | None = Field(default=None, exclude_if=lambda value: value is None)
    unlock_conditions: BeatCondition | None = None
    block_conditions: BeatCondition | None = None
    complete_conditions: BeatCondition | None = None
    unlock_when: BeatCondition | None = None
    block_when: BeatCondition | None = None
    complete_when: BeatCondition | None = None
    consequences: list[BeatConsequence] = Field(default_factory=list)
    next_beats: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_progression_fields(self) -> "ScenarioBeat":
        if self.keeper_outcome is not None and not self.keeper_confirmation_required:
            raise ValueError("scene-scoped outcomes require explicit Keeper confirmation")
        if self.unlock_conditions is None and self.unlock_when is not None:
            self.unlock_conditions = self.unlock_when
        if self.unlock_when is None and self.unlock_conditions is not None:
            self.unlock_when = self.unlock_conditions
        if self.block_conditions is None and self.block_when is not None:
            self.block_conditions = self.block_when
        if self.block_when is None and self.block_conditions is not None:
            self.block_when = self.block_conditions
        if self.complete_conditions is None and self.complete_when is not None:
            self.complete_conditions = self.complete_when
        if self.complete_when is None and self.complete_conditions is not None:
            self.complete_when = self.complete_conditions
        return self


class ScenarioConclusion(BaseModel):
    conclusion_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=120)
    outcome: ScenarioConclusionOutcome
    public_epilogue: str = Field(min_length=1, max_length=1200)
    recommendation_priority: EndingPriority | None = Field(default=None, exclude_if=lambda value: value is None)
    afterword_by_beat_id: dict[str, AfterwordText] = Field(
        default_factory=dict, max_length=MAX_ENDING_AFTERWORDS, exclude_if=lambda value: not value,
    )
    public_follow_up_hook: str | None = Field(
        default=None,
        min_length=1,
        max_length=600,
    )
    keeper_notes: list[str] = Field(default_factory=list)
    required_completed_beat_ids: list[str] = Field(default_factory=list)
    simultaneous_beat_ids: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(
        default_factory=list, max_length=4, exclude_if=lambda value: not value,
    )
    joint_fronts: JointFronts | None = Field(default=None, exclude_if=lambda value: value is None)
    excluded_keeper_outcome_ids: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["result"], exclude_if=lambda value: not value,
    )
    alternative_keeper_outcome_routes: list[list[str]] = Field(
        default_factory=list, max_length=MAX_ENDING_OUTCOME_ROUTES, exclude_if=lambda value: not value,
    )
    required_discovered_clue_ids: list[str] = Field(default_factory=list)
    required_narrated_timed_plot_ids: list[str] = Field(
        default_factory=list, max_length=MAX_TIMED_PLOT_ENTRIES, exclude_if=lambda value: not value,
    )
    required_current_scene_ids: list[str] = Field(default_factory=list)
    required_clock_outcome: Literal["timely", "late"] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @field_validator(
        "public_epilogue",
        "public_follow_up_hook",
    )
    @classmethod
    def normalize_conclusion_public_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("scenario conclusion public text must not be blank")
        return normalized

    @field_validator(
        "keeper_notes",
        "required_completed_beat_ids",
        "excluded_keeper_outcome_ids",
        "required_discovered_clue_ids",
        "required_narrated_timed_plot_ids",
        "required_current_scene_ids",
    )
    @classmethod
    def normalize_conclusion_lists(cls, values: list[str]) -> list[str]:
        normalized = [str(value).strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("scenario conclusion lists cannot contain blank values")
        if len(set(normalized)) != len(normalized):
            raise ValueError("scenario conclusion lists must contain unique values")
        return normalized

    @field_validator("alternative_keeper_outcome_routes")
    @classmethod
    def validate_alternative_keeper_outcome_routes(cls, values: list[list[str]]) -> list[list[str]]:
        if not values:
            return values
        routes = [frozenset(route) for route in values]
        if (len(values) < 2 or any(not 1 <= len(route) <= MAX_ENDING_OUTCOME_ROUTE_SIZE for route in values)
                or any(not key.strip() or key != key.strip() or len(key) > 120 for route in values for key in route)
                or any(len(route) != len(keys) for route, keys in zip(values, routes, strict=True))
                or len(set(routes)) != len(routes)):
            raise ValueError("结局的替代结果路径须有 2–4 条不同的非空路径；每条最多 8 项且不能重复。")
        return values

    @model_validator(mode="after")
    def require_distinct_alternative_outcome_routes(self) -> "ScenarioConclusion":
        routes = [set(route) for route in self.alternative_keeper_outcome_routes]
        if (any(set(self.required_completed_beat_ids) & route for route in routes)
                or any(left < right for left in routes for right in routes)):
            raise ValueError("结局的替代结果路径不能混入共同结果或完全包含另一条路径。")
        excluded = set(self.excluded_keeper_outcome_ids)
        if excluded & set(self.required_completed_beat_ids) or any(excluded & route for route in routes):
            raise ValueError("结局的排除结果不能同时是必要结果或出现在替代路径中。")
        return self


class ScenarioPressureClock(BaseModel):
    clock_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=120)
    resolution_beat_id: str = Field(min_length=1, max_length=120)
    deadline_minutes: int = Field(default=180, ge=2, le=10080)
    warning_remaining_minutes: int = Field(default=30, ge=1)
    urgent_guidance: str = Field(min_length=1, max_length=600)
    overdue_guidance: str = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def validate_warning(self) -> "ScenarioPressureClock":
        if self.warning_remaining_minutes >= self.deadline_minutes:
            raise ValueError("warning must precede the scenario clock deadline")
        return self


class ScenarioPressureClockState(BaseModel):
    clock_id: str = Field(min_length=1, max_length=120)
    started_at_elapsed_minutes: int = Field(ge=0)
    deadline_minutes: int = Field(ge=2, le=10080)
    start_event_id: str = Field(min_length=1)


class ScenarioBeatTransitionRecord(BaseModel):
    beat_id: str
    transition: ScenarioBeatTransitionType
    summary: str = Field(min_length=1)
    trigger_action_id: str | None = None
    reason: str | None = None
    condition_refs: list[str] = Field(default_factory=list)
    consequence_refs: list[str] = Field(default_factory=list)


class ActiveSceneObjective(BaseModel):
    objective_id: str
    text: str = Field(min_length=1)
    scene_id: str | None = None
    beat_id: str | None = None
    origin: ObjectiveOrigin = ObjectiveOrigin.SCENE
    source_action_id: str | None = None
    trigger_reason: str | None = None
    resolved: bool = False
    resolved_by_action_id: str | None = None


class CompletedObjectiveRecord(BaseModel):
    objective_id: str
    text: str = Field(min_length=1)
    scene_id: str | None = None
    beat_id: str | None = None
    origin: ObjectiveOrigin = ObjectiveOrigin.SCENE
    source_action_id: str | None = None
    trigger_reason: str | None = None
    completed_at: datetime = Field(default_factory=utc_now)


class QueuedKPPrompt(BaseModel):
    prompt_id: str = Field(default_factory=lambda: f"kp-prompt-{uuid4().hex}")
    prompt_text: str = Field(min_length=1)
    beat_id: str | None = None
    scene_id: str | None = None
    source_action_id: str | None = None
    category: str | None = None
    priority: KeeperPromptPriority = KeeperPromptPriority.MEDIUM
    assigned_to: str | None = None
    expires_after_beat: str | None = None
    aftermath_label: str | None = Field(default=None, max_length=80)
    duration_rounds: int | None = Field(default=None, ge=1, le=100)
    san_actor_id: str | None = Field(default=None, max_length=80)
    san_actor_name: str | None = Field(default=None, max_length=80)
    san_source_label: str | None = Field(default=None, max_length=120)
    san_previous_sanity: int | None = Field(default=None, ge=0, le=99)
    san_current_sanity: int | None = Field(default=None, ge=0, le=99)
    san_loss_applied: int | None = Field(default=None, ge=0)
    san_loss_period: SanityLossPeriod | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    combat_actor_id: str | None = Field(default=None, max_length=80)
    combat_actor_name: str | None = Field(default=None, max_length=80)
    wound_consciousness_pending: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    notes: list[str] = Field(default_factory=list)
    status: KeeperPromptStatus = KeeperPromptStatus.PENDING
    trigger_reason: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    acknowledged_at: datetime | None = None
    dismissed_at: datetime | None = None
    completed_at: datetime | None = None


class SanAftermathSuggestion(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    duration_rounds: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=160)


class KeeperWorkflowSummary(BaseModel):
    active_prompt_count: int = 0
    unresolved_objective_count: int = 0
    recently_completed_objectives: list[CompletedObjectiveRecord] = Field(default_factory=list)
    recent_beat_transitions: list[ScenarioBeatTransitionRecord] = Field(default_factory=list)
    prompt_lines: list[str] = Field(default_factory=list)
    objective_lines: list[str] = Field(default_factory=list)
    completed_objective_lines: list[str] = Field(default_factory=list)
    progression_lines: list[str] = Field(default_factory=list)
    summary_lines: list[str] = Field(default_factory=list)


class KeeperWorkflowState(BaseModel):
    active_prompts: list[QueuedKPPrompt] = Field(default_factory=list)
    unresolved_objectives: list[ActiveSceneObjective] = Field(default_factory=list)
    summary: KeeperWorkflowSummary = Field(default_factory=KeeperWorkflowSummary)


class KeeperContextPackIdentity(BaseModel):
    session_id: str
    scenario_title: str | None = None
    playtest_group: str | None = None
    status: SessionStatus = SessionStatus.PLANNED
    current_scene: str | None = None
    current_beat: str | None = None
    current_beat_title: str | None = None
    in_game_time: str | None = None


class KeeperContextPackCombatSummary(BaseModel):
    in_combat: bool = False
    current_actor_id: str | None = None
    current_actor_name: str | None = None
    round_number: int | None = None
    turn_order_count: int = 0
    wound_follow_up_count: int = 0
    pending_damage_actor_count: int = 0
    summary_line: str | None = None


class KeeperContextPack(BaseModel):
    identity: KeeperContextPackIdentity
    summary_lines: list[str] = Field(default_factory=list)
    recent_event_lines: list[str] = Field(default_factory=list)
    objective_lines: list[str] = Field(default_factory=list)
    prompt_lines: list[str] = Field(default_factory=list)
    combat: KeeperContextPackCombatSummary = Field(default_factory=KeeperContextPackCombatSummary)
    recent_keeper_notes: list[str] = Field(default_factory=list)
    knowledge_highlights: list[str] = Field(default_factory=list)
    open_threads: list[str] = Field(default_factory=list)
    npc_conversation_lines: list[str] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    narrative_work_note: str | None = None
    disclaimer: str = Field(
        default="这是 keeper-side 当前工作摘要 / context pack，只用于查看与 AI copilot 输入，不是 authoritative truth。"
    )


class KeeperCompressedContext(BaseModel):
    session_id: str
    scenario_title: str | None = None
    status: SessionStatus = SessionStatus.PLANNED
    current_scene: str | None = None
    current_beat_title: str | None = None
    in_game_time: str | None = None
    situation_summary: str = Field(min_length=1, max_length=220)
    immediate_pressures: list[str] = Field(default_factory=list)
    next_focus: list[str] = Field(default_factory=list)
    active_prompt_briefs: list[str] = Field(default_factory=list)
    combat_summary: str | None = Field(default=None, max_length=160)
    narrative_work_summary: str | None = Field(default=None, max_length=160)
    knowledge_direction: list[str] = Field(default_factory=list)
    disclaimer: str = Field(
        default="这是 keeper-side 的 compressed context / compact recap，只用于查看与 AI 输入，不是 authoritative truth。"
    )


class ScenarioProgressState(BaseModel):
    current_beat: str | None = None
    unlocked_beats: list[str] = Field(default_factory=list)
    blocked_beats: list[str] = Field(default_factory=list)
    completed_beats: list[str] = Field(default_factory=list)
    activated_fail_forward_clues: list[str] = Field(default_factory=list)
    revealed_scene_refs: list[str] = Field(default_factory=list)
    completed_objectives: list[str] = Field(default_factory=list)
    # Legacy compatibility mirror. Prefer completed_objectives in new code.
    completed_scene_objectives: list[str] = Field(default_factory=list)
    completed_objective_history: list[CompletedObjectiveRecord] = Field(default_factory=list)
    npc_attitudes: dict[str, str] = Field(default_factory=dict)
    queued_kp_prompts: list[QueuedKPPrompt] = Field(default_factory=list)
    active_scene_objectives: list[ActiveSceneObjective] = Field(default_factory=list)
    transition_history: list[ScenarioBeatTransitionRecord] = Field(default_factory=list)
    last_updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def normalize_completed_objective_lists(self) -> "ScenarioProgressState":
        merged: list[str] = []
        for value in [*self.completed_objectives, *self.completed_scene_objectives]:
            if value not in merged:
                merged.append(value)
        self.completed_objectives = list(merged)
        self.completed_scene_objectives = list(merged)
        return self


class CharacterImportFieldSource(BaseModel):
    source_workbook: str
    source_sheet: str
    source_anchor: str | None = None


class CharacterImportSyncReport(BaseModel):
    policy: CharacterImportSyncPolicy
    manual_review_required: bool = False
    review_pending: bool = False
    applied_fields: list[str] = Field(default_factory=list)
    skipped_fields: list[str] = Field(default_factory=list)
    ambiguous_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    key_field_provenance: dict[str, CharacterImportFieldSource] = Field(default_factory=dict)
    static_import_field_scope: list[str] = Field(default_factory=list)
    session_authoritative_field_scope: list[str] = Field(default_factory=list)


class WoundRecoveryRecord(BaseModel):
    recovery_id: str = Field(default_factory=lambda: f"wound-recovery-{uuid4().hex}")
    track: WoundRecoveryTrack
    elapsed_days: int = Field(ge=1, le=30)
    rest_quality: RecoveryRestQuality = RecoveryRestQuality.STANDARD
    medical_caregiver_actor_id: str | None = Field(default=None, min_length=1, max_length=80)
    medical_caregiver_name: str | None = Field(default=None, min_length=1, max_length=80)
    medical_skill_roll: D100Roll | None = None
    constitution_roll: D100Roll | None = None
    recovery_dice_expression: str | None = Field(default=None, max_length=20)
    recovery_die_results: list[int] = Field(default_factory=list)
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    hp_before: int = Field(ge=0)
    hp_recovered: int = Field(ge=0)
    hp_after: int = Field(ge=0)
    max_hit_points: int = Field(ge=1)
    heavy_wound_before: bool = False
    heavy_wound_after: bool = False
    world_clock_bound: bool = False
    world_time_accounted_from_elapsed_minute: int | None = Field(default=None, ge=0)
    world_time_accounted_through_elapsed_minute: int | None = Field(default=None, ge=0)
    recorded_by_operator_id: str = Field(min_length=1, max_length=80)
    rules_reference: str = Field(min_length=1, max_length=160)
    character_sheet_reference: str = Field(min_length=1, max_length=160)
    created_at: datetime = Field(default_factory=utc_now)


class MagicPointRecoveryRecord(BaseModel):
    recovery_id: str = Field(default_factory=lambda: f"mp-recovery-{uuid4().hex}")
    elapsed_hours: int = Field(ge=1, le=168)
    power: int = Field(ge=1)
    recovery_rate_per_hour: int = Field(ge=1)
    mp_before: int = Field(ge=0)
    mp_recovered: int = Field(ge=0)
    mp_after: int = Field(ge=0)
    natural_max_magic_points: int = Field(ge=0)
    surplus_preserved: bool = False
    world_clock_bound: bool = False
    world_time_accounted_from_elapsed_minute: int | None = Field(default=None, ge=0)
    world_time_accounted_through_elapsed_minute: int | None = Field(default=None, ge=0)
    recorded_by_operator_id: str = Field(min_length=1, max_length=80)
    rules_reference: str = Field(min_length=1, max_length=160)
    character_sheet_reference: str = Field(min_length=1, max_length=160)
    created_at: datetime = Field(default_factory=utc_now)


class SkillDevelopmentMark(BaseModel):
    mark_id: str = Field(default_factory=lambda: f"skill-mark-{uuid4().hex}")
    skill_name: str = Field(min_length=1, max_length=80)
    marked_skill_value: int = Field(ge=0)
    source_check_id: str = Field(min_length=1, max_length=120)
    rules_reference: str = Field(min_length=1, max_length=160)
    character_sheet_reference: str = Field(min_length=1, max_length=160)
    created_at: datetime = Field(default_factory=utc_now)


class SkillDevelopmentRecord(BaseModel):
    development_id: str = Field(default_factory=lambda: f"skill-development-{uuid4().hex}")
    phase_id: str = Field(min_length=1, max_length=120)
    mark_id: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(min_length=1, max_length=80)
    skill_before: int = Field(ge=0)
    improvement_roll: D100Roll
    improvement_succeeded: bool
    increase_roll: int | None = Field(default=None, ge=1, le=10)
    skill_after: int = Field(ge=0)
    mastery_sanity_die_results: list[int] = Field(default_factory=list, max_length=2)
    sanity_before: int = Field(ge=0, le=99)
    sanity_recovered: int = Field(ge=0, le=12)
    sanity_after: int = Field(ge=0, le=99)
    recorded_by_actor_id: str = Field(min_length=1, max_length=80)
    rules_reference: str = Field(min_length=1, max_length=160)
    character_sheet_reference: str = Field(min_length=1, max_length=160)
    created_at: datetime = Field(default_factory=utc_now)


class LuckRecoveryRecord(BaseModel):
    recovery_id: str = Field(default_factory=lambda: f"luck-recovery-{uuid4().hex}")
    phase_id: str = Field(min_length=1, max_length=120)
    luck_before: int = Field(ge=0, le=99)
    recovery_roll: D100Roll
    recovery_succeeded: bool
    increase_roll: int | None = Field(default=None, ge=1, le=10)
    luck_recovered: int = Field(ge=0, le=10)
    luck_after: int = Field(ge=0, le=99)
    recorded_by_actor_id: str = Field(min_length=1, max_length=80)
    rules_reference: str = Field(min_length=1, max_length=160)
    character_sheet_reference: str = Field(min_length=1, max_length=160)
    created_at: datetime = Field(default_factory=utc_now)


class InvestigatorDevelopmentPhase(BaseModel):
    phase_id: str = Field(default_factory=lambda: f"development-phase-{uuid4().hex}")
    sequence_number: int = Field(ge=1)
    status: DevelopmentPhaseStatus = DevelopmentPhaseStatus.OPEN
    interval_label: str = Field(min_length=1, max_length=120)
    eligible_actor_ids: list[str] = Field(default_factory=list, max_length=4)
    luck_recovery_enabled: bool = False
    luck_recovery_completed_actor_ids: list[str] = Field(default_factory=list, max_length=4)
    opened_by_operator_id: str = Field(min_length=1, max_length=80)
    opened_at: datetime = Field(default_factory=utc_now)
    closed_by_operator_id: str | None = Field(default=None, min_length=1, max_length=80)
    closed_at: datetime | None = None
    skipped_remaining: bool = False
    unresolved_mark_count_at_close: int = Field(default=0, ge=0)
    unresolved_luck_actor_ids_at_close: list[str] = Field(default_factory=list, max_length=4)
    rules_reference: str = Field(min_length=1, max_length=160)
    character_sheet_reference: str = Field(min_length=1, max_length=160)


class SessionInvestigatorFinancialState(BaseModel):
    era: InvestigatorFinancialEra
    credit_rating: int = Field(ge=0, le=99)
    living_standard: InvestigatorLivingStandard
    living_standard_label: str = Field(min_length=1, max_length=40)
    current_cash_cents: int = Field(ge=0)
    other_assets_cents: int = Field(ge=0)
    other_assets_open_ended: bool = False
    spending_level_cents: int = Field(ge=0)
    purchase_history: list[InvestigatorPurchaseRecord] = Field(
        default_factory=list,
        max_length=100,
    )
    last_updated_at: datetime = Field(default_factory=utc_now)


class ArchivedClueMemory(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=600)
    full_text: str | None = Field(default=None, min_length=1, exclude_if=lambda value: value is None)
    shared_with_party: bool = False
    status: ClueProgressState | None = Field(default=None, exclude_if=lambda value: value is None)
    archive_ref: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$", exclude_if=lambda value: value is None)
    player_handout: str | None = Field(
        default=None, min_length=1, max_length=MAX_ARCHIVED_HANDOUT_LENGTH,
        pattern=r"\S", exclude_if=lambda value: value is None,
    )

    @field_validator("title", "summary")
    @classmethod
    def normalize_archived_clue_text(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("archived clue memory text must not be blank")
        return normalized

    @field_validator("full_text")
    @classmethod
    def preserve_archived_clue_document(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("archived clue original must not be blank")
        return value

    @field_validator("status")
    @classmethod
    def reject_undiscovered_status(cls, value: ClueProgressState | None) -> ClueProgressState | None:
        if value == ClueProgressState.UNDISCOVERED:
            raise ValueError("archived clues must have been known to this investigator")
        return value

    @model_validator(mode="after")
    def require_complete_discovery_for_handout(self) -> "ArchivedClueMemory":
        if self.player_handout is not None and self.status not in {
            ClueProgressState.DISCOVERED, ClueProgressState.PRIVATE_TO_ACTOR, ClueProgressState.SHARED_WITH_PARTY,
        }:
            raise ValueError("archived handouts require a fully discovered clue")
        return self


class ArchivedInvestigationFinding(BaseModel):
    source_event_id: str = Field(min_length=1, max_length=80)
    outcome: ClueDiscoveryOutcomeKind
    summary: str = Field(min_length=1, max_length=600)
    correction_summary: str | None = Field(default=None, min_length=1, max_length=600, exclude_if=lambda value: value is None)
    shared_with_party: bool = False

    @field_validator("summary", "correction_summary")
    @classmethod
    def normalize_summary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("archived investigation finding must not be blank")
        return normalized


class InvestigatorCaseMemory(BaseModel):
    source_session_id: str = Field(
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    campaign_sequence_number: int = Field(ge=1)
    scenario_id: str = Field(min_length=1, max_length=120)
    scenario_title: str = Field(min_length=1, max_length=160)
    conclusion_title: str = Field(min_length=1, max_length=120)
    outcome: ScenarioConclusionOutcome
    public_epilogue: str = Field(min_length=1, max_length=1200)
    public_follow_up_hook: str | None = Field(
        default=None,
        min_length=1,
        max_length=600,
    )
    known_clues: list[ArchivedClueMemory] = Field(default_factory=list)
    investigation_findings: list[ArchivedInvestigationFinding] = Field(
        default_factory=list, exclude_if=lambda value: not value,
    )
    personal_endings: list[Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]] = Field(
        default_factory=list, max_length=ROW_LIMITS["result"], exclude_if=lambda value: not value,
    )
    resolved_at: datetime

    @model_validator(mode="after")
    def validate_known_clue_uniqueness(self) -> "InvestigatorCaseMemory":
        # Older archives had no opaque reference; retain their original identity rule.
        clue_keys = [
            ("ref", clue.archive_ref) if clue.archive_ref is not None else ("legacy", clue.title, clue.summary)
            for clue in self.known_clues
        ]
        if len(clue_keys) != len(set(clue_keys)):
            raise ValueError("case memory known clues must be unique")
        event_ids = [finding.source_event_id for finding in self.investigation_findings]
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("case memory investigation findings must be unique")
        return self


def _normalize_campaign_memory_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("campaign world memory text must not be blank")
    return normalized


class CampaignNpcMemory(BaseModel):
    source_npc_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=80)
    role: str | None = Field(default=None, min_length=1, max_length=160)
    final_stance: str = Field(min_length=1, max_length=120)
    known_to_investigators: bool = False
    known_to_actor_ids: list[str] | None = Field(
        default=None, max_length=8, exclude_if=lambda value: value is None
    )
    keeper_personal_stances: dict[str, Annotated[str, Field(max_length=120, pattern=r"\S")]] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    keeper_npc_definition: ScenarioNPC | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    keeper_combat_runtime: NpcRuntimeState | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    present_in_scene: bool = False
    final_scene_title: str | None = Field(default=None, min_length=1, max_length=120)
    state_tags: list[str] = Field(default_factory=list, max_length=16)
    combat_status: NpcCombatStatus | None = None
    current_hit_points: int | None = Field(default=None, ge=0, le=99)
    max_hit_points: int | None = Field(default=None, ge=1, le=99)
    keeper_notes: list[str] = Field(default_factory=list, max_length=8)

    @field_validator(
        "name",
        "role",
        "final_stance",
        "final_scene_title",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_campaign_memory_text(value)

    @field_validator("state_tags", "keeper_notes")
    @classmethod
    def normalize_text_lists(cls, values: list[str]) -> list[str]:
        normalized = [_normalize_campaign_memory_text(value) for value in values]
        if len(normalized) != len(set(normalized)):
            raise ValueError("campaign NPC memory list values must be unique")
        return normalized

    @model_validator(mode="after")
    def validate_hit_points(self) -> "CampaignNpcMemory":
        if not self.keeper_personal_stances.keys() <= set(self.known_to_actor_ids or ()):
            raise ValueError("前案个人态度必须有明确的原知情调查员。")
        if self.known_to_actor_ids is not None:
            actor_ids = self.known_to_actor_ids
            if (
                bool(actor_ids) != self.known_to_investigators
                or len(actor_ids) != len(set(actor_ids))
                or any(not actor_id.strip() for actor_id in actor_ids)
            ):
                raise ValueError("campaign NPC knowledge audience is inconsistent")
        if self.keeper_npc_definition is not None and (
            self.keeper_npc_definition.npc_id != self.source_npc_id
            or _normalize_campaign_memory_text(self.keeper_npc_definition.name) != self.name
        ):
            raise ValueError("campaign NPC definition must match archived identity")
        if self.keeper_combat_runtime is not None and self.keeper_combat_runtime.npc_id != self.source_npc_id:
            raise ValueError("campaign NPC combat state must match archived identity")
        if (
            self.current_hit_points is not None
            and self.max_hit_points is not None
            and self.current_hit_points > self.max_hit_points
        ):
            raise ValueError("campaign NPC current hit points cannot exceed maximum")
        return self


class CampaignLocationMemory(BaseModel):
    source_scene_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=120)
    phase: str = Field(min_length=1, max_length=40)
    final_status: CanonicalSceneStatus
    entry_count: int = Field(default=0, ge=0)
    was_revealed: bool = False
    was_current: bool = False
    current_location_ref: str | None = Field(default=None, min_length=1, max_length=160)
    flags: list[str] = Field(default_factory=list, max_length=16)
    keeper_notes: list[str] = Field(default_factory=list, max_length=8)
    runtime_notes: list[str] = Field(default_factory=list, max_length=8)
    access_state: LocationAccessState | None = None
    keeper_condition: str | None = Field(default=None, min_length=1, max_length=600)
    known_to_investigators: bool = False
    public_summary: str | None = Field(default=None, min_length=1, max_length=400)

    @field_validator(
        "title",
        "phase",
        "current_location_ref",
        "keeper_condition",
        "public_summary",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_campaign_memory_text(value)

    @field_validator("flags", "keeper_notes", "runtime_notes")
    @classmethod
    def normalize_text_lists(cls, values: list[str]) -> list[str]:
        normalized = [_normalize_campaign_memory_text(value) for value in values]
        if len(normalized) != len(set(normalized)):
            raise ValueError("campaign location memory list values must be unique")
        return normalized

    @model_validator(mode="after")
    def validate_structured_location_state(self) -> "CampaignLocationMemory":
        structured_values = (
            self.access_state,
            self.keeper_condition,
            self.public_summary,
        )
        if not any(value is not None for value in structured_values):
            if self.known_to_investigators:
                raise ValueError(
                    "legacy campaign location memory cannot be public without structured state"
                )
            return self
        if self.access_state is None or self.keeper_condition is None:
            raise ValueError(
                "campaign location memory structured state requires access and Keeper condition"
            )
        if self.known_to_investigators != (self.public_summary is not None):
            raise ValueError(
                "public campaign location memory requires a public summary"
            )
        return self


class CampaignUnresolvedThreadMemory(BaseModel):
    source_objective_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=600)
    status: CanonicalObjectiveStatus
    visibility_scope: CanonicalVisibilityScope
    source_scene_title: str | None = Field(default=None, min_length=1, max_length=120)
    source_beat_title: str | None = Field(default=None, min_length=1, max_length=120)
    public_to_investigators: bool = False

    @field_validator(
        "text",
        "source_scene_title",
        "source_beat_title",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_campaign_memory_text(value)


class CampaignThreadContinuationRecord(BaseModel):
    continuation_id: str = Field(
        default_factory=lambda: f"campaign-thread-continuation-{uuid4().hex}",
        min_length=1,
        max_length=96,
    )
    source_session_id: str = Field(
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    source_objective_id: str = Field(min_length=1, max_length=160)
    prompt_id: str = Field(min_length=1, max_length=120)
    thread_text: str = Field(min_length=1, max_length=600)
    visibility_scope: CanonicalVisibilityScope
    source_scene_title: str | None = Field(default=None, min_length=1, max_length=120)
    source_beat_title: str | None = Field(default=None, min_length=1, max_length=120)
    public_to_investigators: bool = False
    public_note: str | None = Field(default=None, min_length=1, max_length=300)
    adopted_by_operator_id: str = Field(min_length=1, max_length=80)
    adopted_at: datetime = Field(default_factory=utc_now)
    rules_reference: str = Field(min_length=1, max_length=240)
    character_sheet_reference: str = Field(min_length=1, max_length=240)

    @field_validator(
        "thread_text",
        "source_scene_title",
        "source_beat_title",
        "public_note",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_campaign_memory_text(value)

    @model_validator(mode="after")
    def validate_public_boundary(self) -> "CampaignThreadContinuationRecord":
        expected_public = self.visibility_scope == CanonicalVisibilityScope.PUBLIC
        if self.public_to_investigators != expected_public:
            raise ValueError(
                "campaign thread public flag must match its archived visibility"
            )
        if expected_public and self.public_note is None:
            raise ValueError("public campaign thread continuation requires a public note")
        if not expected_public and self.public_note is not None:
            raise ValueError("private campaign thread continuation cannot include a public note")
        return self


class CampaignWorldMemory(BaseModel):
    source_session_id: str = Field(
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    campaign_sequence_number: int = Field(ge=1)
    scenario_id: str = Field(min_length=1, max_length=120)
    scenario_title: str = Field(min_length=1, max_length=160)
    conclusion_title: str = Field(min_length=1, max_length=120)
    outcome: ScenarioConclusionOutcome
    final_scene_title: str = Field(min_length=1, max_length=120)
    world_time_configured: bool = False
    final_world_day: int = Field(default=1, ge=1)
    final_minute_of_day: int = Field(default=0, ge=0, lt=1440)
    calendar_day_one: CalendarDate | None = Field(default=None, exclude_if=lambda value: value is None)
    elapsed_minutes_total: int = Field(default=0, ge=0)
    final_world_time_reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Public-safe final clock explanation supplied by the Keeper.",
    )
    npc_memories: list[CampaignNpcMemory] = Field(default_factory=list, max_length=64)
    location_memories: list[CampaignLocationMemory] = Field(
        default_factory=list,
        max_length=64,
    )
    unresolved_threads: list[CampaignUnresolvedThreadMemory] = Field(
        default_factory=list,
        max_length=128,
    )
    public_follow_up_hook: str | None = Field(
        default=None,
        min_length=1,
        max_length=600,
    )
    resolved_at: datetime
    confirmed_by_operator_id: str = Field(min_length=1, max_length=80)
    archived_at: datetime
    archive_policy: str = Field(min_length=1, max_length=120)
    rules_reference: str = Field(min_length=1, max_length=240)
    character_sheet_reference: str = Field(min_length=1, max_length=240)

    @field_validator(
        "scenario_title",
        "conclusion_title",
        "final_scene_title",
        "final_world_time_reason",
        "public_follow_up_hook",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_campaign_memory_text(value)

    @model_validator(mode="after")
    def validate_memory_keys(self) -> "CampaignWorldMemory":
        key_groups = (
            [item.source_npc_id for item in self.npc_memories],
            [item.source_scene_id for item in self.location_memories],
            [item.source_objective_id for item in self.unresolved_threads],
        )
        if any(len(keys) != len(set(keys)) for keys in key_groups):
            raise ValueError("campaign world memory source keys must be unique")
        return self


class SessionCharacterState(BaseModel):
    actor_id: str
    background_dossier: BackgroundDossier | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    current_hit_points: int = Field(ge=0)
    current_magic_points: int = Field(ge=0)
    current_sanity: int = Field(ge=0, le=99)
    sanity_loss_period: SanityLossPeriod | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    sanity_condition: SanityCondition | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    sanity_treatment: SanityTreatmentState | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    current_luck: int = Field(default=50, ge=0, le=99)
    financial_state: SessionInvestigatorFinancialState | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    core_stat_baseline: dict[str, int] = Field(default_factory=dict)
    skill_baseline: dict[str, int] = Field(default_factory=dict)
    inventory: list[str] = Field(default_factory=list)
    weapon_states: dict[str, "SessionWeaponState"] = Field(
        default_factory=dict,
        exclude_if=lambda value: not value,
    )
    status_effects: list[str] = Field(default_factory=list)
    temporary_conditions: list[str] = Field(default_factory=list)
    fighting_maneuver_effects: list[FightingManeuverEffectState] = Field(
        default_factory=list,
        max_length=8,
        exclude_if=lambda value: not value,
    )
    heavy_wound_active: bool = False
    is_unconscious: bool = False
    is_dying: bool = False
    is_stable: bool = False
    rescue_window_open: bool = False
    death_confirmed: bool = False
    clue_ids: list[str] = Field(default_factory=list)
    private_notes: list[str] = Field(default_factory=list)
    secret_state_refs: list[str] = Field(default_factory=list)
    import_source_id: str | None = None
    import_template_profile: str | None = None
    import_manual_review_required: bool = False
    import_review_pending: bool = False
    last_import_sync_policy: CharacterImportSyncPolicy | None = None
    last_import_sync_report: CharacterImportSyncReport | None = None
    pending_damage_context: "PendingDamageContext | None" = None
    wound_recovery_history: list[WoundRecoveryRecord] = Field(default_factory=list, max_length=50)
    wound_treatment: WoundTreatmentState | None = Field(default=None, exclude_if=lambda value: value is None)
    wound_recovery_accounted_through_elapsed_minutes: int | None = Field(
        default=None,
        ge=0,
    )
    magic_point_recovery_history: list[MagicPointRecoveryRecord] = Field(
        default_factory=list,
        max_length=50,
    )
    magic_point_recovery_accounted_through_elapsed_minutes: int | None = Field(
        default=None,
        ge=0,
    )
    skill_development_marks: list[SkillDevelopmentMark] = Field(default_factory=list, max_length=100)
    skill_development_history: list[SkillDevelopmentRecord] = Field(default_factory=list, max_length=100)
    luck_recovery_history: list[LuckRecoveryRecord] = Field(default_factory=list, max_length=50)
    # The archive view paginates; continuing a campaign must not discard older cases.
    case_memory_history: list[InvestigatorCaseMemory] = Field(default_factory=list)
    last_updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("weapon_states")
    @classmethod
    def validate_weapon_state_keys(
        cls,
        weapon_states: dict[str, "SessionWeaponState"],
    ) -> dict[str, "SessionWeaponState"]:
        if any(
            weapon_id != weapon_state.weapon_id
            for weapon_id, weapon_state in weapon_states.items()
        ):
            raise ValueError("weapon state keys must match their weapon ids")
        return weapon_states

    @field_validator("case_memory_history")
    @classmethod
    def validate_case_memory_history(
        cls,
        history: list[InvestigatorCaseMemory],
    ) -> list[InvestigatorCaseMemory]:
        source_session_ids = [memory.source_session_id for memory in history]
        if len(source_session_ids) != len(set(source_session_ids)):
            raise ValueError("case memory history cannot repeat a source session")
        sequence_numbers = [memory.campaign_sequence_number for memory in history]
        if len(sequence_numbers) != len(set(sequence_numbers)):
            raise ValueError("case memory history cannot repeat a campaign sequence")
        if sequence_numbers != sorted(sequence_numbers):
            raise ValueError("case memory history must follow campaign sequence order")
        return history

    @model_validator(mode="after")
    def validate_fighting_maneuver_effect_ids(self) -> "SessionCharacterState":
        effect_ids = [effect.effect_id for effect in self.fighting_maneuver_effects]
        if len(effect_ids) != len(set(effect_ids)):
            raise ValueError("character fighting maneuver effect ids must be unique")
        return self


class SessionWeaponState(BaseModel):
    weapon_id: str = Field(min_length=1, max_length=120)
    loaded_ammo: int = Field(ge=0, le=500)
    reserve_ammo: int = Field(default=0, ge=0, le=5000)
    malfunctioned: bool = False
    aimed_target_npc_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        exclude_if=lambda value: value is None,
    )
    last_updated_at: datetime = Field(default_factory=utc_now)


class PendingDamageContext(BaseModel):
    source_actor_id: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    target_display_name: str = Field(min_length=1, max_length=80)
    attack_mode: Literal["melee", "ranged"]
    attack_label: str = Field(min_length=1, max_length=80)
    created_at: datetime = Field(default_factory=utc_now)


class PendingNpcAutomaticFireSweepTarget(BaseModel):
    target_actor_id: str = Field(min_length=1, max_length=80)
    target_display_name: str = Field(min_length=1, max_length=80)
    distance_feet: int = Field(ge=0, le=12000)
    rounds_allocated: int = Field(ge=3, le=500)
    transition_distance_feet_before: int = Field(default=0, ge=0, le=12000)
    transition_rounds_before: int = Field(default=0, ge=0, le=4000)
    response_mode: FirearmDefenseChoice | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    response_source: Literal["investigator", "keeper_absence_proxy"] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    proxy_operator_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
        exclude_if=lambda value: value is None,
    )
    dodge_target_value: int | None = Field(
        default=None,
        ge=1,
        le=100,
        exclude_if=lambda value: value is None,
    )
    dodge_roll: D100Roll | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    dive_for_cover_succeeded: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    next_action_forfeited: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    responded_at: datetime | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def validate_response_shape(self) -> "PendingNpcAutomaticFireSweepTarget":
        if self.response_mode is None:
            if (
                self.response_source is not None
                or self.proxy_operator_id is not None
                or self.dodge_target_value is not None
                or self.dodge_roll is not None
                or self.dive_for_cover_succeeded
                or self.next_action_forfeited
                or self.responded_at is not None
            ):
                raise ValueError("未回应的扫射目标不能包含卧倒结算字段。")
            return self
        if self.response_source is None:
            # Older snapshots predate explicit response provenance; those
            # responses could only have come from the target investigator.
            self.response_source = "investigator"
        if self.response_source == "keeper_absence_proxy":
            if self.proxy_operator_id is None:
                raise ValueError("Keeper 缺席代管回应必须记录 operator。")
        elif self.proxy_operator_id is not None:
            raise ValueError("调查员本人回应不能携带 Keeper 代管 operator。")
        if self.responded_at is None:
            raise ValueError("已回应的扫射目标必须记录回应时间。")
        if self.response_mode == FirearmDefenseChoice.DIVE_FOR_COVER:
            if self.dodge_target_value is None or self.dodge_roll is None:
                raise ValueError("卧倒寻找掩护必须记录人物卡闪避检定。")
            if not self.next_action_forfeited:
                raise ValueError("尝试卧倒后必须记录下一次行动被跳过。")
        elif (
            self.dodge_target_value is not None
            or self.dodge_roll is not None
            or self.dive_for_cover_succeeded
            or self.next_action_forfeited
        ):
            raise ValueError("不卧倒的扫射回应不能包含闪避或行动跳过字段。")
        return self


class PendingNpcAttack(BaseModel):
    npc_id: str = Field(min_length=1, max_length=120)
    npc_display_name: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    target_display_name: str = Field(min_length=1, max_length=80)
    attack_mode: NpcAttackMode = NpcAttackMode.MELEE
    attack_label: str = Field(min_length=1, max_length=80)
    weapon_id: str | None = Field(default=None, min_length=1, max_length=120)
    distance_feet: int | None = Field(default=None, ge=0, le=12000)
    shot_count: int = Field(
        default=1,
        ge=1,
        le=3,
        exclude_if=lambda value: value == 1,
    )
    firing_mode: FirearmFiringMode = Field(
        default=FirearmFiringMode.DISCRETE,
        exclude_if=lambda value: value == FirearmFiringMode.DISCRETE,
    )
    automatic_rounds: int | None = Field(
        default=None,
        ge=1,
        le=500,
        exclude_if=lambda value: value is None,
    )
    sweep_targets: list[PendingNpcAutomaticFireSweepTarget] = Field(
        default_factory=list,
        max_length=4,
        exclude_if=lambda value: not value,
    )
    aim_bonus_applies: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    declared_by_operator_id: str = Field(min_length=1, max_length=80)
    round_number: int = Field(ge=1)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_attack_shape(self) -> "PendingNpcAttack":
        if self.attack_mode == NpcAttackMode.FIREARM:
            if self.weapon_id is None or self.distance_feet is None:
                raise ValueError("pending NPC firearm attacks require weapon and distance")
            if self.firing_mode == FirearmFiringMode.DISCRETE:
                if self.automatic_rounds is not None:
                    raise ValueError("discrete NPC firearm attacks cannot contain automatic rounds")
            elif self.shot_count != 1 or self.automatic_rounds is None:
                raise ValueError("automatic NPC firearm attacks require one declared volley plan")
        elif (
            self.weapon_id is not None
            or self.distance_feet is not None
            or self.shot_count != 1
            or self.firing_mode != FirearmFiringMode.DISCRETE
            or self.automatic_rounds is not None
            or self.aim_bonus_applies
            or self.sweep_targets
        ):
            raise ValueError("pending NPC melee attacks cannot contain firearm fields")
        if self.sweep_targets:
            if (
                self.attack_mode != NpcAttackMode.FIREARM
                or self.firing_mode != FirearmFiringMode.FULL_AUTO
                or self.shot_count != 1
                or self.automatic_rounds is None
            ):
                raise ValueError("NPC 多目标扫射只支持全自动枪械声明。")
            if len(self.sweep_targets) < 2:
                raise ValueError("NPC 多目标扫射至少需要两个目标。")
            target_ids = [target.target_actor_id for target in self.sweep_targets]
            if len(target_ids) != len(set(target_ids)):
                raise ValueError("NPC 多目标扫射不能重复选择同一调查员。")
            first_target = self.sweep_targets[0]
            if (
                self.target_actor_id != first_target.target_actor_id
                or self.target_display_name != first_target.target_display_name
                or self.distance_feet != first_target.distance_feet
            ):
                raise ValueError("NPC 多目标扫射兼容字段必须对应第一个目标。")
            if (
                first_target.transition_distance_feet_before != 0
                or first_target.transition_rounds_before != 0
            ):
                raise ValueError("NPC 多目标扫射首目标不能包含转移耗弹。")
            for target in self.sweep_targets[1:]:
                expected_transition_rounds = automatic_fire_transition_rounds(
                    target.transition_distance_feet_before
                )
                if target.transition_rounds_before != expected_transition_rounds:
                    raise ValueError("NPC 多目标扫射转移耗弹必须由目标间距确定。")
            if self.automatic_rounds != sum(
                target.rounds_allocated for target in self.sweep_targets
            ):
                raise ValueError("NPC 多目标扫射声明弹数必须等于各目标分配总和。")
        return self


class PendingNpcFightingManeuver(BaseModel):
    npc_id: str = Field(min_length=1, max_length=120)
    npc_display_name: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    target_display_name: str = Field(min_length=1, max_length=80)
    effect: FightingManeuverEffect
    effect_label: str = Field(min_length=1, max_length=80)
    subject_label: str | None = Field(default=None, min_length=1, max_length=80)
    attack_label: str = Field(min_length=1, max_length=80)
    penalty_dice: int = Field(ge=0, le=2)
    declared_by_operator_id: str = Field(min_length=1, max_length=80)
    round_number: int = Field(ge=1)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_maneuver_subject(self) -> "PendingNpcFightingManeuver":
        if self.effect == FightingManeuverEffect.DISARM:
            if self.subject_label is None:
                raise ValueError("NPC 缴械战技必须注明公开目标物件。")
        elif self.subject_label is not None:
            raise ValueError("只有缴械战技可以携带目标物件。")
        return self


class PendingInvestigatorNpcMeleeAttack(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    actor_display_name: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    target_npc_display_name: str = Field(min_length=1, max_length=80)
    weapon_id: str | None = Field(default=None, min_length=1, max_length=120)
    weapon_name: str = Field(min_length=1, max_length=120)
    attack_label: str = Field(min_length=1, max_length=80)
    attack_target_value: int = Field(ge=1, le=100)
    base_damage_expression: str = Field(
        min_length=1,
        max_length=40,
        pattern=FIREARM_DAMAGE_EXPRESSION_PATTERN,
    )
    damage_bonus_mode: MeleeDamageBonusMode = MeleeDamageBonusMode.FULL
    impaling: bool = False
    round_number: int = Field(ge=1)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_pending_melee_damage(self) -> "PendingInvestigatorNpcMeleeAttack":
        if maximum_damage_expression(self.base_damage_expression) <= 0:
            raise ValueError("pending investigator melee damage must be positive")
        if self.impaling:
            melee_impaling_extra_damage_expression(self.base_damage_expression)
        return self


class PendingInvestigatorNpcFightingManeuver(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    actor_display_name: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    target_npc_display_name: str = Field(min_length=1, max_length=80)
    effect: FightingManeuverEffect
    effect_label: str = Field(min_length=1, max_length=80)
    subject_label: str | None = Field(default=None, min_length=1, max_length=80)
    attack_label: str = Field(default="格斗（斗殴）", min_length=1, max_length=80)
    attack_target_value: int = Field(ge=1, le=100)
    actor_build: int
    build_difference: int = Field(ge=0)
    penalty_dice: int = Field(ge=0, le=2)
    round_number: int = Field(ge=1)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_maneuver_subject(self) -> "PendingInvestigatorNpcFightingManeuver":
        if self.effect == FightingManeuverEffect.DISARM:
            if self.subject_label is None:
                raise ValueError("缴械战技必须注明公开目标物件。")
        elif self.subject_label is not None:
            raise ValueError("只有缴械战技可以携带目标物件。")
        if self.build_difference >= 3:
            raise ValueError("体格差达到 3 或以上时不能建立战技声明。")
        if self.penalty_dice != self.build_difference:
            raise ValueError("战技惩罚骰必须与允许范围内的体格差一致。")
        return self


class CombatTurnEntry(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    dexterity: int = Field(ge=1, le=99)
    actor_kind: CombatActorKind = CombatActorKind.INVESTIGATOR


class CombatSweepTransitionFact(BaseModel):
    shooter_actor_id: str = Field(min_length=1, max_length=120)
    first_target_actor_id: str = Field(min_length=1, max_length=120)
    second_target_actor_id: str = Field(min_length=1, max_length=120)
    distance_feet: int = Field(ge=0, le=12000)
    within_sweep_arc_confirmed: bool = True

    @model_validator(mode="after")
    def normalize_actor_pair(self) -> "CombatSweepTransitionFact":
        if self.first_target_actor_id == self.second_target_actor_id:
            raise ValueError("扫射转移事实必须引用两个不同目标。")
        if self.shooter_actor_id in {
            self.first_target_actor_id,
            self.second_target_actor_id,
        }:
            raise ValueError("扫射射手不能同时作为目标。")
        if not self.within_sweep_arc_confirmed:
            raise ValueError("扫射转移事实必须由 Keeper 确认目标位于同一射界。")
        self.first_target_actor_id, self.second_target_actor_id = sorted(
            (self.first_target_actor_id, self.second_target_actor_id)
        )
        return self

    @property
    def fact_key(self) -> tuple[str, str, str]:
        return (
            self.shooter_actor_id,
            self.first_target_actor_id,
            self.second_target_actor_id,
        )


class CombatContext(BaseModel):
    observer_actor_ids: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)
    participant_actor_ids: list[str] = Field(default_factory=list)
    selected_npc_ids: list[str] = Field(default_factory=list)
    participant_npc_distance_feet: dict[str, dict[str, int]] = Field(
        default_factory=dict,
        max_length=8,
        exclude_if=lambda value: not value,
    )
    sweep_transition_facts: list[CombatSweepTransitionFact] = Field(
        default_factory=list,
        max_length=224,
        exclude_if=lambda value: not value,
    )
    turn_order: list[CombatTurnEntry] = Field(default_factory=list)
    current_turn_index: int = Field(default=0, ge=0)
    round_number: int = Field(default=1, ge=1)
    current_actor_id: str | None = None
    next_actor_id: str | None = None
    manual_tie_break_required: bool = False
    current_turn_action_recorded: bool = False
    action_available_from_round: dict[str, int] = Field(
        default_factory=dict, max_length=8, exclude_if=lambda value: not value,
    )
    departed_action_debts: dict[str, int] = Field(
        default_factory=dict, max_length=8, exclude_if=lambda value: not value,
    )
    forfeited_action_counts: dict[str, int] = Field(
        default_factory=dict,
        exclude_if=lambda value: not value,
    )
    pending_npc_attack: PendingNpcAttack | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    pending_npc_fighting_maneuver: PendingNpcFightingManeuver | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    pending_investigator_npc_melee_attack: PendingInvestigatorNpcMeleeAttack | None = (
        Field(
            default=None,
            exclude_if=lambda value: value is None,
        )
    )
    pending_investigator_npc_fighting_maneuver: (
        PendingInvestigatorNpcFightingManeuver | None
    ) = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    rules_reference: str = COC7_COMBAT_RULE_REFERENCE
    character_sheet_reference: str = COC7_COMBAT_SHEET_REFERENCE
    status: CombatStatus = CombatStatus.ACTIVE
    end_reason: CombatEndReason | None = None
    started_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None
    resolved_by_operator_id: str | None = Field(default=None, max_length=80)

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_npc_distances(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        legacy = value.get("npc_distance_feet")
        current = value.get("participant_npc_distance_feet")
        if legacy and current:
            raise ValueError("combat context cannot contain both distance schemas")
        migrated = dict(value)
        if legacy:
            selected_npc_ids = {
                str(npc_id) for npc_id in migrated.get("selected_npc_ids") or []
            }
            participant_ids = [
                str(actor_id)
                for actor_id in migrated.get("participant_actor_ids") or []
                if str(actor_id) not in selected_npc_ids
            ]
            migrated["participant_npc_distance_feet"] = {
                actor_id: dict(legacy) for actor_id in participant_ids
            }
        migrated.pop("npc_distance_feet", None)
        return migrated

    @model_validator(mode="after")
    def validate_combat_context(self) -> "CombatContext":
        pending_response_count = sum(
            pending is not None
            for pending in (
                self.pending_npc_attack,
                self.pending_npc_fighting_maneuver,
                self.pending_investigator_npc_melee_attack,
                self.pending_investigator_npc_fighting_maneuver,
            )
        )
        if pending_response_count > 1:
            raise ValueError("combat cannot contain two pending responses")
        if any(
            actor_id not in self.participant_actor_ids
            or actor_id in self.selected_npc_ids
            for actor_id in self.participant_npc_distance_feet
        ):
            raise ValueError("combat distances must reference combat participants")
        if any(
            len(npc_distances) > 8
            for npc_distances in self.participant_npc_distance_feet.values()
        ):
            raise ValueError("combat participant distances cannot exceed eight NPCs")
        if any(
            npc_id not in self.selected_npc_ids
            for npc_distances in self.participant_npc_distance_feet.values()
            for npc_id in npc_distances
        ):
            raise ValueError("combat distances must reference selected npc ids")
        if any(
            not 0 <= distance <= 12000
            for npc_distances in self.participant_npc_distance_feet.values()
            for distance in npc_distances.values()
        ):
            raise ValueError("combat distances must be between 0 and 12000 feet")
        participant_ids = set(self.participant_actor_ids)
        if any(not actor.strip() or actor in participant_ids or actor in self.selected_npc_ids
               or not 1 <= count <= 20 for actor, count in self.departed_action_debts.items()):
            raise ValueError("离场行动欠账只能引用尚未回到战斗顺序的调查员，次数须为 1–20。")
        if any(actor not in participant_ids or actor in self.selected_npc_ids
               or not 1 <= round_number <= self.round_number + 1
               for actor, round_number in self.action_available_from_round.items()):
            raise ValueError("增援行动轮必须引用调查员，且不能晚于下一轮。")
        if (self.status == CombatStatus.ACTIVE and self.current_actor_id is not None
                and self.action_available_from_round.get(self.current_actor_id, 1) > self.round_number):
            raise ValueError("尚未到首次行动轮的增援不能成为当前行动者。")
        if any(
            fact.shooter_actor_id not in participant_ids
            or fact.first_target_actor_id not in participant_ids
            or fact.second_target_actor_id not in participant_ids
            for fact in self.sweep_transition_facts
        ):
            raise ValueError("扫射转移事实必须引用当前战斗顺序中的行动者。")
        selected_npc_ids = set(self.selected_npc_ids)
        if any(
            (fact.first_target_actor_id in selected_npc_ids)
            != (fact.second_target_actor_id in selected_npc_ids)
            for fact in self.sweep_transition_facts
        ):
            raise ValueError("扫射转移的两个目标必须同为调查员或同为 NPC。")
        if any(
            (fact.shooter_actor_id in selected_npc_ids)
            == (fact.first_target_actor_id in selected_npc_ids)
            for fact in self.sweep_transition_facts
        ):
            raise ValueError("扫射射手必须与两个目标处于战斗顺序的相对阵营。")
        transition_keys = [
            fact.fact_key for fact in self.sweep_transition_facts
        ]
        if len(transition_keys) != len(set(transition_keys)):
            raise ValueError("同一射手与目标对只能保存一条扫射转移事实。")
        if any(
            actor_id not in self.participant_actor_ids
            for actor_id in self.forfeited_action_counts
        ):
            raise ValueError("forfeited combat actions must reference participants")
        if any(
            not 1 <= count <= 20
            for count in self.forfeited_action_counts.values()
        ):
            raise ValueError("forfeited combat action counts must be between 1 and 20")
        resolution_values = (
            self.end_reason,
            self.resolved_at,
            self.resolved_by_operator_id,
        )
        if self.status == CombatStatus.ACTIVE and any(
            value is not None for value in resolution_values
        ):
            raise ValueError("active combat cannot contain resolution metadata")
        if self.status == CombatStatus.RESOLVED and any(
            value is None for value in resolution_values
        ):
            raise ValueError("resolved combat requires complete resolution metadata")
        return self


class ChasePursuerState(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    movement_rate: int = Field(ge=1, le=12)
    dexterity: int = Field(default=50, ge=1, le=99)
    constitution: int = Field(default=50, ge=1, le=99)
    adjusted_movement_rate: int | None = Field(default=None, ge=1, le=12)
    speed_check_adjustment: int | None = Field(default=None, ge=-1, le=1)
    speed_check_roll: D100Roll | None = None
    qualified: bool = True
    position: int = Field(default=0, ge=0, le=1000)
    movement_actions_per_round: int = Field(default=1, ge=0, le=12)
    movement_actions_remaining: int = Field(default=1, ge=0, le=12)
    delayed_movement_actions: int = Field(default=0, ge=0, le=20)

    @model_validator(mode="after")
    def default_adjusted_movement_rate(self) -> "ChasePursuerState":
        if self.adjusted_movement_rate is None:
            self.adjusted_movement_rate = self.movement_rate
        if self.movement_actions_remaining > self.movement_actions_per_round:
            raise ValueError("remaining chase actions cannot exceed the round budget")
        if not self.qualified and self.movement_actions_remaining != 0:
            raise ValueError("an unqualified chase participant cannot retain actions")
        return self


class ChaseObstacleState(BaseModel):
    obstacle_id: str = Field(
        default_factory=lambda: f"chase-obstacle-{uuid4().hex}",
        min_length=1,
        max_length=120,
    )
    label: str = Field(min_length=1, max_length=120)
    kind: ChaseObstacleKind = ChaseObstacleKind.HAZARD
    position: int = Field(default=0, ge=0, le=1000)
    difficulty: ChaseDifficulty = ChaseDifficulty.REGULAR
    cleared_by_actor_ids: list[str] = Field(default_factory=list, max_length=4)
    removed: bool = False

    @model_validator(mode="after")
    def validate_cleared_actor_ids(self) -> "ChaseObstacleState":
        if len(self.cleared_by_actor_ids) != len(set(self.cleared_by_actor_ids)):
            raise ValueError("chase obstacle cleared actor ids must be unique")
        return self


class ChaseSpeedCheckRecord(BaseModel):
    receipt_action_id: str = Field(min_length=1, max_length=120)
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    base_movement_rate: int = Field(ge=1, le=12)
    roll: D100Roll
    movement_adjustment: int = Field(ge=-1, le=1)
    adjusted_movement_rate: int = Field(ge=1, le=12)
    created_at: datetime = Field(default_factory=utc_now)


class ChaseDexTieBreakRecord(BaseModel):
    actor_id: str = Field(min_length=1, max_length=120)
    display_name: str = Field(min_length=1, max_length=80)
    dexterity: int = Field(ge=1, le=99)
    attempt: int = Field(ge=1, le=20)
    roll: D100Roll
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_dex_tie_break(self) -> "ChaseDexTieBreakRecord":
        if self.roll.target != self.dexterity:
            raise ValueError("chase DEX tie-break roll target must match DEX")
        return self


class ChaseQuarryMovementRecord(BaseModel):
    round_number: int = Field(ge=1, le=100)
    position_before: int = Field(ge=0, le=1000)
    position_after: int = Field(ge=0, le=1000)
    movement_actions_spent: int = Field(ge=1, le=12)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_quarry_movement(self) -> "ChaseQuarryMovementRecord":
        if self.position_after - self.position_before != self.movement_actions_spent:
            raise ValueError("quarry position delta must match movement actions")
        return self


class ChaseMovementRecord(BaseModel):
    receipt_action_id: str = Field(min_length=1, max_length=120)
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    action_type: ChaseActionType = ChaseActionType.MOVE
    round_number: int = Field(ge=1, le=100)
    position_before: int = Field(ge=0, le=1000)
    position_after: int = Field(ge=0, le=1000)
    requested_positions: int = Field(ge=0, le=12)
    moved_positions: int = Field(ge=0, le=12)
    movement_actions_before: int = Field(ge=0, le=12)
    movement_actions_spent: int = Field(ge=0, le=12)
    movement_actions_remaining: int = Field(ge=0, le=12)
    movement_actions_forfeited: int = Field(default=0, ge=0, le=12)
    cautious_action_points: int = Field(ge=0, le=2)
    obstacle_id: str | None = Field(default=None, max_length=120)
    obstacle_kind: ChaseObstacleKind | None = None
    skill_name: str | None = Field(default=None, max_length=80)
    skill_value: int | None = Field(default=None, ge=0, le=100)
    roll: D100Roll | None = None
    effective_success: bool | None = None
    delay_actions: int = Field(default=0, ge=0, le=3)
    barrier_blocked: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_movement_record(self) -> "ChaseMovementRecord":
        if self.position_after - self.position_before != self.moved_positions:
            raise ValueError("chase movement record position delta must match movement")
        if self.movement_actions_spent > self.movement_actions_before:
            raise ValueError("chase movement record cannot overspend actions")
        if self.action_type == ChaseActionType.END_TURN:
            if any(
                (
                    self.requested_positions,
                    self.moved_positions,
                    self.movement_actions_spent,
                    self.movement_actions_remaining,
                    self.cautious_action_points,
                )
            ):
                raise ValueError("ending a chase turn cannot include movement")
            if self.movement_actions_forfeited != self.movement_actions_before:
                raise ValueError("ending a chase turn must forfeit all remaining actions")
        elif self.movement_actions_forfeited != 0:
            raise ValueError("chase movement cannot forfeit actions")
        if self.obstacle_id is None and any(
            value is not None
            for value in (
                self.obstacle_kind,
                self.skill_name,
                self.skill_value,
                self.roll,
                self.effective_success,
            )
        ):
            raise ValueError("obstacle resolution metadata requires an obstacle")
        if self.obstacle_id is not None and any(
            value is None
            for value in (
                self.obstacle_kind,
                self.skill_name,
                self.skill_value,
                self.roll,
                self.effective_success,
            )
        ):
            raise ValueError("obstacle resolution requires complete check metadata")
        return self


class ChaseActionRecord(BaseModel):
    receipt_action_id: str = Field(min_length=1, max_length=120)
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    round_number: int = Field(ge=1, le=100)
    stage_number: int | None = Field(default=None, ge=1, le=20)
    skill_name: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=0)
    roll: D100Roll
    difficulty: ChaseDifficulty
    effective_success: bool
    gap_before: int = Field(ge=0, le=20)
    gap_delta: int = Field(ge=-4, le=4)
    gap_after: int = Field(ge=0, le=20)
    created_at: datetime = Field(default_factory=utc_now)


class ChaseStageRecord(BaseModel):
    stage_number: int = Field(ge=1, le=20)
    started_round: int = Field(ge=1, le=100)
    public_goal: str = Field(min_length=1, max_length=120)
    risk_node_label: str = Field(min_length=1, max_length=120)
    difficulty: ChaseDifficulty
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("public_goal", "risk_node_label")
    @classmethod
    def normalize_public_stage_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("chase stage text must not be blank")
        return normalized


class ChaseMeleeConflictRecord(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    actor_display_name: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    target_npc_display_name: str = Field(min_length=1, max_length=80)
    round_number: int = Field(ge=1, le=100)
    position: int = Field(ge=0, le=1000)
    movement_actions_before: int = Field(ge=1, le=12)
    movement_actions_spent: int = Field(default=1, ge=1, le=1)
    movement_actions_remaining: int = Field(ge=0, le=11)
    weapon_id: str | None = Field(default=None, min_length=1, max_length=120)
    weapon_name: str = Field(min_length=1, max_length=120)
    attack_label: str = Field(min_length=1, max_length=80)
    attack_target_value: int = Field(ge=1, le=100)
    defense_mode: AttackDefenseMode
    defense_label: str = Field(min_length=1, max_length=80)
    roll: D100Roll
    defender_roll: D100Roll
    attack_resolution: AttackResolution
    damage_target_id: str | None = Field(default=None, max_length=120)
    damage_target_name: str | None = Field(default=None, max_length=80)
    damage_expression: str | None = Field(default=None, max_length=40)
    damage_bonus_mode: MeleeDamageBonusMode = MeleeDamageBonusMode.FULL
    impaling: bool = False
    extreme_damage_applied: bool = False
    impaling_extra_damage_applied: bool = False
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = Field(default=None, max_length=120)
    target_defeated: bool = False
    kp_follow_up_required: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_chase_melee_action_cost(self) -> "ChaseMeleeConflictRecord":
        if self.movement_actions_remaining != self.movement_actions_before - 1:
            raise ValueError("chase melee attack must spend exactly one movement action")
        if self.hp_before is None and self.hp_after is not None:
            raise ValueError("chase melee hp_after requires hp_before")
        if self.hp_before is not None and self.hp_after is None:
            raise ValueError("chase melee hp_before requires hp_after")
        return self


class PendingInvestigatorChaseNpcFirearmAttack(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    actor_display_name: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    target_npc_display_name: str = Field(min_length=1, max_length=80)
    weapon_id: str = Field(min_length=1, max_length=120)
    weapon_name: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=100)
    shot_count: int = Field(ge=1, le=20)
    firing_mode: ChaseFirearmMode
    round_number: int = Field(ge=1, le=100)
    movement_actions_before: int = Field(ge=1, le=12)
    movement_actions_spent: int = Field(ge=0, le=1)
    movement_actions_remaining: int = Field(ge=0, le=12)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_chase_firearm_action_cost(
        self,
    ) -> "PendingInvestigatorChaseNpcFirearmAttack":
        expected_spent = (
            1 if self.firing_mode == ChaseFirearmMode.STOP_AND_SHOOT else 0
        )
        if self.movement_actions_spent != expected_spent:
            raise ValueError("chase firearm action cost must match the firing mode")
        if self.movement_actions_remaining != self.movement_actions_before - expected_spent:
            raise ValueError("pending chase firearm action points are inconsistent")
        return self


class ChaseFirearmShotRecord(BaseModel):
    shot_number: int = Field(ge=1, le=20)
    roll: D100Roll
    success: bool
    malfunctioned: bool = False
    final_damage: int = Field(default=0, ge=0)


class ChaseFirearmConflictRecord(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    actor_display_name: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    target_npc_display_name: str = Field(min_length=1, max_length=80)
    round_number: int = Field(ge=1, le=100)
    firing_mode: ChaseFirearmMode
    weapon_id: str = Field(min_length=1, max_length=120)
    weapon_name: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=100)
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    required_outcome: RollOutcome
    shots_requested: int = Field(ge=1, le=20)
    shots_fired: int = Field(ge=1, le=20)
    shot_results: list[ChaseFirearmShotRecord] = Field(min_length=1, max_length=20)
    movement_actions_before: int = Field(ge=1, le=12)
    movement_actions_spent: int = Field(ge=0, le=1)
    movement_actions_remaining: int = Field(ge=0, le=12)
    chase_moving_penalty_applied: bool = False
    multiple_shot_penalty_applied: bool = False
    success: bool
    malfunctioned: bool = False
    ammo_remaining: int = Field(ge=0, le=500)
    damage_expression: str | None = Field(default=None, max_length=40)
    damage_range_maximum_yards: int | None = Field(default=None, ge=1, le=5000)
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str = Field(min_length=1, max_length=120)
    target_defeated: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_chase_firearm_record(self) -> "ChaseFirearmConflictRecord":
        expected_spent = (
            1 if self.firing_mode == ChaseFirearmMode.STOP_AND_SHOOT else 0
        )
        if self.movement_actions_spent != expected_spent:
            raise ValueError("chase firearm record cost must match the firing mode")
        if self.movement_actions_remaining != self.movement_actions_before - expected_spent:
            raise ValueError("chase firearm record action points are inconsistent")
        if self.chase_moving_penalty_applied != (
            self.firing_mode == ChaseFirearmMode.SHOOT_WHILE_MOVING
        ):
            raise ValueError("chase firearm movement penalty must match the firing mode")
        if self.shots_fired != len(self.shot_results):
            raise ValueError("chase firearm shots_fired must match shot results")
        return self


class ChaseQuarryTurn(BaseModel):
    round_number: int = Field(ge=1, le=100)
    movement_actions_remaining: int = Field(ge=0, le=12)


class ChaseContext(BaseModel):
    # Preserve legacy save/API keys: pursuers are the controlled investigators,
    # quarry is their opponent; direction defines which side is fleeing.
    direction: ChaseDirection = Field(
        default=ChaseDirection.PURSUIT, exclude_if=lambda value: value == ChaseDirection.PURSUIT,
    )
    observer_actor_ids: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)
    rules_profile: ChaseRulesProfile = ChaseRulesProfile.LEGACY_GAP
    chase_id: str = Field(default_factory=lambda: f"chase-{uuid4().hex}")
    quarry_id: str = Field(min_length=1, max_length=120)
    quarry_name: str = Field(min_length=1, max_length=80)
    quarry_kind: ChaseQuarryKind = ChaseQuarryKind.NPC
    quarry_movement_rate: int = Field(ge=1, le=12)
    quarry_adjusted_movement_rate: int | None = Field(default=None, ge=1, le=12)
    quarry_speed_check_adjustment: int = Field(default=0, ge=-1, le=1)
    quarry_dexterity: int = Field(default=50, ge=1, le=99)
    quarry_position: int = Field(default=0, ge=0, le=1000)
    quarry_movement_actions_per_round: int = Field(default=1, ge=1, le=12)
    quarry_turn: ChaseQuarryTurn | None = Field(default=None, exclude_if=lambda value: value is None)
    quarry_delayed_movement_actions: int = Field(default=0, ge=0, le=20, exclude_if=lambda value: value == 0)
    quarry_action_history: list[ChaseMovementRecord] = Field(
        default_factory=list, max_length=1000, exclude_if=lambda value: not value,
    )
    pursuers: list[ChasePursuerState] = Field(min_length=1, max_length=4)
    withdrawn_actor_ids: list[str] = Field(
        default_factory=list, max_length=4, exclude_if=lambda value: not value,
    )
    starting_lead: int = Field(ge=1, le=19)
    current_gap: int = Field(ge=0, le=20)
    escape_threshold: int = Field(ge=2, le=20)
    difficulty: ChaseDifficulty = ChaseDifficulty.REGULAR
    obstacle_label: str = Field(default="穿越当前障碍", min_length=1, max_length=120)
    round_number: int = Field(default=1, ge=1, le=100)
    max_rounds: int = Field(default=6, ge=1, le=20)
    acted_actor_ids: list[str] = Field(default_factory=list)
    action_history: list[ChaseActionRecord] = Field(default_factory=list, max_length=100)
    stage_history: list[ChaseStageRecord] = Field(default_factory=list, max_length=20)
    speed_check_history: list[ChaseSpeedCheckRecord] = Field(
        default_factory=list,
        max_length=4,
    )
    dexterity_tie_break_history: list[ChaseDexTieBreakRecord] = Field(
        default_factory=list,
        max_length=200,
    )
    quarry_movement_history: list[ChaseQuarryMovementRecord] = Field(
        default_factory=list,
        max_length=20,
    )
    movement_history: list[ChaseMovementRecord] = Field(
        default_factory=list,
        max_length=1000,
    )
    contact_actor_id: str | None = Field(default=None, max_length=80)
    pending_investigator_npc_melee_attack: PendingInvestigatorNpcMeleeAttack | None = None
    melee_conflict_history: list[ChaseMeleeConflictRecord] = Field(
        default_factory=list,
        max_length=100,
    )
    pending_investigator_npc_firearm_attack: (
        PendingInvestigatorChaseNpcFirearmAttack | None
    ) = None
    firearm_conflict_history: list[ChaseFirearmConflictRecord] = Field(
        default_factory=list,
        max_length=100,
    )
    obstacles: list[ChaseObstacleState] = Field(default_factory=list, max_length=20)
    slowest_adjusted_movement_rate: int | None = Field(default=None, ge=1, le=12)
    turn_order_actor_ids: list[str] = Field(default_factory=list, max_length=5)
    current_turn_actor_id: str | None = Field(default=None, max_length=80)
    status: ChaseStatus = ChaseStatus.ACTIVE
    outcome_candidate: ChaseOutcomeCandidate | None = None
    outcome_reason: Literal[
        "gap_threshold",
        "round_limit",
        "speed_gap",
        "quarry_incapacitated",
    ] | None = None
    started_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None
    resolved_by_operator_id: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_chase_context(self) -> "ChaseContext":
        if self.direction == ChaseDirection.ESCAPE and (
            self.rules_profile != ChaseRulesProfile.LEGACY_GAP
            or self.quarry_kind != ChaseQuarryKind.NPC
        ):
            raise ValueError("脱身模式目前只支持房规简化追逐，由 NPC 追赶调查员。")
        unresolved = (
            self.direction == ChaseDirection.ESCAPE
            and self.outcome_reason == "round_limit"
            and self.outcome_candidate == ChaseOutcomeCandidate.UNRESOLVED
        )
        if self.outcome_candidate == ChaseOutcomeCandidate.UNRESOLVED and not unresolved:
            raise ValueError("未定结局只用于脱身追逐的轮数上限。")
        if self.quarry_adjusted_movement_rate is None:
            self.quarry_adjusted_movement_rate = self.quarry_movement_rate
        actor_ids = [entry.actor_id for entry in self.pursuers]
        actor_id_set = set(actor_ids)
        if (len(self.withdrawn_actor_ids) != len(set(self.withdrawn_actor_ids))
                or not set(self.withdrawn_actor_ids).issubset(actor_id_set)):
            raise ValueError("退出追逐者必须是原参与者，且不能重复。")
        if (self.status == ChaseStatus.ACTIVE
                and self.current_turn_actor_id in self.withdrawn_actor_ids):
            raise ValueError("退出者不能保留当前追逐行动位。")
        if len(actor_ids) != len(actor_id_set):
            raise ValueError("chase pursuer actor_ids must be unique")
        if self.quarry_id in actor_id_set:
            raise ValueError("chase quarry cannot also be a pursuer")
        if self.starting_lead >= self.escape_threshold:
            raise ValueError("chase starting lead must be below the escape threshold")
        if len(self.acted_actor_ids) != len(set(self.acted_actor_ids)):
            raise ValueError("chase acted_actor_ids must be unique")
        allowed_turn_actor_ids = set(actor_id_set)
        if self.rules_profile == ChaseRulesProfile.POSITIONED_COC7:
            allowed_turn_actor_ids.add(self.quarry_id)
        if any(actor_id not in allowed_turn_actor_ids for actor_id in self.acted_actor_ids):
            raise ValueError("chase acted_actor_ids must reference chase participants")
        history_actor_ids = [entry.actor_id for entry in self.action_history]
        if any(actor_id not in actor_id_set for actor_id in history_actor_ids):
            raise ValueError("chase action history must reference pursuers")
        receipt_ids = [entry.receipt_action_id for entry in self.action_history]
        if len(receipt_ids) != len(set(receipt_ids)):
            raise ValueError("chase action history receipt ids must be unique")
        if any(entry.round_number > self.round_number for entry in self.action_history):
            raise ValueError("chase action history cannot reference a future round")
        if self.stage_history:
            if self.rules_profile != ChaseRulesProfile.LEGACY_GAP:
                raise ValueError("only simplified chases may contain stage history")
            if [entry.stage_number for entry in self.stage_history] != list(
                range(1, len(self.stage_history) + 1)
            ):
                raise ValueError("chase stage numbers must be contiguous")
            stage_rounds = [entry.started_round for entry in self.stage_history]
            if stage_rounds[0] != 1 or stage_rounds != sorted(set(stage_rounds)):
                raise ValueError("chase stage rounds must begin at one and increase")
            if stage_rounds[-1] > self.round_number:
                raise ValueError("chase stage cannot start in a future round")
            active_stage = self.stage_history[-1]
            if (
                active_stage.risk_node_label != self.obstacle_label
                or active_stage.difficulty != self.difficulty
            ):
                raise ValueError("active chase stage must match the current risk node")
            for action in self.action_history:
                if action.stage_number is None:
                    continue
                if action.stage_number > len(self.stage_history):
                    raise ValueError("chase action references an unknown stage")
                stage_index = action.stage_number - 1
                stage_start = stage_rounds[stage_index]
                stage_end = (
                    stage_rounds[stage_index + 1]
                    if stage_index + 1 < len(stage_rounds)
                    else self.round_number + 1
                )
                if not stage_start <= action.round_number < stage_end:
                    raise ValueError("chase action stage does not match its round")
        elif any(action.stage_number is not None for action in self.action_history):
            raise ValueError("chase action stage requires stage history")
        speed_actor_ids = [entry.actor_id for entry in self.speed_check_history]
        if len(speed_actor_ids) != len(set(speed_actor_ids)):
            raise ValueError("chase speed check actors must be unique")
        if any(actor_id not in actor_id_set for actor_id in speed_actor_ids):
            raise ValueError("chase speed checks must reference pursuers")
        speed_receipt_ids = [
            entry.receipt_action_id for entry in self.speed_check_history
        ]
        if len(speed_receipt_ids) != len(set(speed_receipt_ids)):
            raise ValueError("chase speed check receipt ids must be unique")
        participant_dexterity = {
            entry.actor_id: entry.dexterity
            for entry in self.pursuers
            if entry.qualified
        }
        participant_dexterity[self.quarry_id] = self.quarry_dexterity
        tie_record_keys = [
            (entry.actor_id, entry.attempt)
            for entry in self.dexterity_tie_break_history
        ]
        if len(tie_record_keys) != len(set(tie_record_keys)):
            raise ValueError("chase DEX tie-break actor attempts must be unique")
        if any(
            entry.actor_id not in participant_dexterity
            or participant_dexterity[entry.actor_id] != entry.dexterity
            for entry in self.dexterity_tie_break_history
        ):
            raise ValueError("chase DEX tie-break history must match qualified participants")
        for actor_id in {entry.actor_id for entry in self.dexterity_tie_break_history}:
            attempts = sorted(
                entry.attempt
                for entry in self.dexterity_tie_break_history
                if entry.actor_id == actor_id
            )
            if attempts != list(range(1, max(attempts) + 1)):
                raise ValueError("chase DEX tie-break attempts must be contiguous")
        if (
            self.rules_profile != ChaseRulesProfile.POSITIONED_COC7
            and self.dexterity_tie_break_history
        ):
            raise ValueError("legacy chase cannot contain DEX tie-break history")
        movement_actor_ids = [entry.actor_id for entry in self.movement_history]
        if any(actor_id not in actor_id_set for actor_id in movement_actor_ids):
            raise ValueError("chase movement history must reference pursuers")
        movement_receipt_ids = [
            entry.receipt_action_id for entry in self.movement_history
        ]
        if len(movement_receipt_ids) != len(set(movement_receipt_ids)):
            raise ValueError("chase movement receipt ids must be unique")
        if any(entry.round_number > self.round_number for entry in self.movement_history):
            raise ValueError("chase movement history cannot reference a future round")
        if any(
            entry.round_number > self.round_number
            for entry in self.quarry_movement_history
        ):
            raise ValueError("quarry movement history cannot reference a future round")
        if self.contact_actor_id is not None and self.contact_actor_id not in actor_id_set:
            raise ValueError("chase contact actor must reference a pursuer")
        if self.pending_investigator_npc_melee_attack is not None:
            pending = self.pending_investigator_npc_melee_attack
            if self.rules_profile != ChaseRulesProfile.POSITIONED_COC7:
                raise ValueError("legacy chase cannot contain a pending melee conflict")
            if self.quarry_kind != ChaseQuarryKind.NPC:
                raise ValueError("chase melee conflict requires an NPC quarry")
            if pending.actor_id != self.contact_actor_id:
                raise ValueError("pending chase melee attacker must be the contact actor")
            if pending.target_npc_id != self.quarry_id:
                raise ValueError("pending chase melee target must be the quarry")
            if pending.round_number != self.round_number:
                raise ValueError("pending chase melee attack must use the current round")
            if (
                self.status != ChaseStatus.AWAITING_KEEPER_RESOLUTION
                or self.outcome_candidate != ChaseOutcomeCandidate.CAUGHT
                or self.outcome_reason != "gap_threshold"
            ):
                raise ValueError("pending chase melee attack requires a caught candidate")
        if (
            self.pending_investigator_npc_melee_attack is not None
            and self.pending_investigator_npc_firearm_attack is not None
        ):
            raise ValueError("chase cannot contain simultaneous melee and firearm attacks")
        if self.pending_investigator_npc_firearm_attack is not None:
            pending_firearm = self.pending_investigator_npc_firearm_attack
            if self.rules_profile != ChaseRulesProfile.POSITIONED_COC7:
                raise ValueError("legacy chase cannot contain a pending firearm attack")
            if self.quarry_kind != ChaseQuarryKind.NPC:
                raise ValueError("chase firearm attack requires an NPC quarry")
            if pending_firearm.actor_id not in actor_id_set:
                raise ValueError("pending chase firearm attacker must be a pursuer")
            if pending_firearm.target_npc_id != self.quarry_id:
                raise ValueError("pending chase firearm target must be the quarry")
            if pending_firearm.round_number != self.round_number:
                raise ValueError("pending chase firearm attack must use the current round")
            if self.status != ChaseStatus.ACTIVE:
                raise ValueError("pending chase firearm attack requires an active chase")
            if self.current_turn_actor_id != pending_firearm.actor_id:
                raise ValueError("pending chase firearm attacker must retain the current turn")
        if self.melee_conflict_history:
            if self.rules_profile != ChaseRulesProfile.POSITIONED_COC7:
                raise ValueError("legacy chase cannot contain melee conflict history")
            if self.quarry_kind != ChaseQuarryKind.NPC:
                raise ValueError("chase melee history requires an NPC quarry")
            if any(entry.actor_id not in actor_id_set for entry in self.melee_conflict_history):
                raise ValueError("chase melee history must reference pursuers")
            if any(entry.target_npc_id != self.quarry_id for entry in self.melee_conflict_history):
                raise ValueError("chase melee history must target the quarry")
            if any(entry.round_number > self.round_number for entry in self.melee_conflict_history):
                raise ValueError("chase melee history cannot reference a future round")
            history_keys = [
                (entry.actor_id, entry.round_number)
                for entry in self.melee_conflict_history
            ]
            if len(history_keys) != len(set(history_keys)):
                raise ValueError("a pursuer may record only one melee attack per chase round")
        if self.firearm_conflict_history:
            if self.rules_profile != ChaseRulesProfile.POSITIONED_COC7:
                raise ValueError("legacy chase cannot contain firearm conflict history")
            if self.quarry_kind != ChaseQuarryKind.NPC:
                raise ValueError("chase firearm history requires an NPC quarry")
            if any(
                entry.actor_id not in actor_id_set
                for entry in self.firearm_conflict_history
            ):
                raise ValueError("chase firearm history must reference pursuers")
            if any(
                entry.target_npc_id != self.quarry_id
                for entry in self.firearm_conflict_history
            ):
                raise ValueError("chase firearm history must target the quarry")
            if any(
                entry.round_number > self.round_number
                for entry in self.firearm_conflict_history
            ):
                raise ValueError("chase firearm history cannot reference a future round")
            firearm_history_keys = [
                (entry.actor_id, entry.round_number)
                for entry in self.firearm_conflict_history
            ]
            if len(firearm_history_keys) != len(set(firearm_history_keys)):
                raise ValueError("a pursuer may record only one firearm attack per chase round")
            melee_history_keys = {
                (entry.actor_id, entry.round_number)
                for entry in self.melee_conflict_history
            }
            if melee_history_keys.intersection(firearm_history_keys):
                raise ValueError("a pursuer may make only one chase attack per round")
        quarry_movement_rounds = [
            entry.round_number for entry in self.quarry_movement_history
        ]
        if quarry_movement_rounds != sorted(set(quarry_movement_rounds)):
            raise ValueError("quarry movement history rounds must be unique and ordered")
        if any(
            entry.movement_actions_spent != self.quarry_movement_actions_per_round
            for entry in self.quarry_movement_history
        ):
            raise ValueError("quarry movement history must use the quarry action budget")
        obstacle_ids = [entry.obstacle_id for entry in self.obstacles]
        if self.quarry_turn is not None:
            if (self.quarry_turn.round_number != self.round_number
                    or self.quarry_turn.movement_actions_remaining > self.quarry_movement_actions_per_round
                    or self.rules_profile != ChaseRulesProfile.POSITIONED_COC7
                    or (self.status == ChaseStatus.ACTIVE and self.current_turn_actor_id != self.quarry_id)):
                raise ValueError('目标追逐行动位与当前轮次、行动者或 AP 不一致。')
        quarry_receipts = [entry.receipt_action_id for entry in self.quarry_action_history]
        if (len(quarry_receipts) != len(set(quarry_receipts))
                or any(entry.actor_id != self.quarry_id or entry.round_number > self.round_number
                       or entry.movement_actions_before > self.quarry_movement_actions_per_round
                       for entry in self.quarry_action_history)):
            raise ValueError('目标追逐回执与目标身份、轮次或行动点不一致。')
        if len(obstacle_ids) != len(set(obstacle_ids)):
            raise ValueError("chase obstacle ids must be unique")
        obstacle_cleared_actor_ids = {
            actor_id
            for obstacle in self.obstacles
            for actor_id in obstacle.cleared_by_actor_ids
        }
        if not obstacle_cleared_actor_ids.issubset(actor_id_set):
            raise ValueError("chase obstacle clearance must reference pursuers")
        if len(self.turn_order_actor_ids) != len(set(self.turn_order_actor_ids)):
            raise ValueError("chase turn order actor ids must be unique")
        if any(
            actor_id not in allowed_turn_actor_ids
            for actor_id in self.turn_order_actor_ids
        ):
            raise ValueError("chase turn order must reference chase participants")
        if (
            self.current_turn_actor_id is not None
            and self.current_turn_actor_id not in self.turn_order_actor_ids
        ):
            raise ValueError("current chase turn actor must be in the turn order")
        if self.rules_profile == ChaseRulesProfile.POSITIONED_COC7:
            qualified_ids = {
                entry.actor_id for entry in self.pursuers if entry.qualified
            }
            positioned_turn_ids = qualified_ids | {self.quarry_id}
            if self.status in {
                ChaseStatus.ACTIVE,
                ChaseStatus.AWAITING_KEEPER_RESOLUTION,
                ChaseStatus.CAUGHT,
                ChaseStatus.ESCAPED,
            } and self.outcome_reason != "speed_gap":
                if set(self.turn_order_actor_ids) != positioned_turn_ids:
                    raise ValueError("positioned chase turn order must contain qualified participants")
            if self.status == ChaseStatus.ACTIVE and self.current_turn_actor_id is None:
                raise ValueError("active positioned chase requires a current turn actor")
            if self.status == ChaseStatus.SETUP and self.current_turn_actor_id is not None:
                raise ValueError("chase setup cannot have a current turn actor")
        if self.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION:
            if self.outcome_candidate is None or self.outcome_reason is None:
                raise ValueError("awaiting chase resolution requires an outcome candidate")
        if self.status in {ChaseStatus.CAUGHT, ChaseStatus.ESCAPED}:
            expected_candidate = (
                ChaseOutcomeCandidate.CAUGHT
                if self.status == ChaseStatus.CAUGHT
                else ChaseOutcomeCandidate.ESCAPED
            )
            if (
                (self.outcome_candidate != expected_candidate and not unresolved)
                or self.outcome_reason is None
                or self.resolved_at is None
                or not self.resolved_by_operator_id
            ):
                raise ValueError("resolved chase requires an outcome and resolution time")
        if self.status == ChaseStatus.ABORTED and (
            self.resolved_at is None or not self.resolved_by_operator_id
        ):
            raise ValueError("aborted chase requires a resolution time and operator")
        if self.status in {ChaseStatus.SETUP, ChaseStatus.ACTIVE} and any(
            value is not None
            for value in (
                self.outcome_candidate,
                self.outcome_reason,
                self.resolved_at,
                self.resolved_by_operator_id,
            )
        ):
            raise ValueError("active chase cannot contain resolution metadata")
        if self.outcome_reason == "gap_threshold":
            expected_gap = (
                0
                if self.outcome_candidate == ChaseOutcomeCandidate.CAUGHT
                else self.escape_threshold
            )
            if self.current_gap != expected_gap:
                raise ValueError("gap-threshold chase outcome must match the current gap")
        if self.outcome_reason == "round_limit" and (
            (not unresolved and (
                self.direction == ChaseDirection.ESCAPE
                or self.outcome_candidate != ChaseOutcomeCandidate.ESCAPED
            ))
            or self.round_number < self.max_rounds
        ):
            raise ValueError("round-limit outcome must match the chase direction")
        if self.outcome_reason == "speed_gap" and (
            self.outcome_candidate != ChaseOutcomeCandidate.ESCAPED
            or any(entry.qualified for entry in self.pursuers)
        ):
            raise ValueError("speed-gap chase outcome requires no qualified pursuers")
        if self.outcome_reason == "quarry_incapacitated" and (
            self.outcome_candidate != ChaseOutcomeCandidate.CAUGHT
            or self.quarry_kind != ChaseQuarryKind.NPC
            or not self.firearm_conflict_history
            or not self.firearm_conflict_history[-1].target_defeated
        ):
            raise ValueError(
                "incapacitated quarry outcome requires a defeated NPC firearm record"
            )
        return self


class ScenarioScaffold(BaseModel):
    scenario_id: str = Field(default_factory=lambda: f"scenario-{uuid4().hex}")
    title: str = Field(min_length=1, max_length=120)
    hook: str = Field(min_length=1)
    starting_location: str = Field(min_length=1, max_length=120)
    start_scene_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    scenes: list[ScenarioScene] = Field(default_factory=list)
    clues: list[ScenarioClue] = Field(default_factory=list)
    beats: list[ScenarioBeat] = Field(default_factory=list)
    npcs: list[ScenarioNPC] = Field(default_factory=list)
    conclusions: list[ScenarioConclusion] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )
    language_preference: LanguagePreference | None = None
    authoring_source: ScenarioAuthoringDraft | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    npc_schedule: list[NpcScheduleTemplate] = Field(
        default_factory=list, max_length=MAX_NPC_SCHEDULE_ENTRIES, exclude_if=lambda value: not value,
    )
    timed_plot: list[TimedPlotPlan] = Field(
        default_factory=list, max_length=MAX_TIMED_PLOT_ENTRIES, exclude_if=lambda value: not value,
    )
    npc_investigation_plans: list[NpcInvestigationPlan] = Field(
        default_factory=list, max_length=ROW_LIMITS["search"], exclude_if=lambda value: not value,
    )
    pressure_clock: ScenarioPressureClock | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def validate_beats(self) -> "ScenarioScaffold":
        def find_duplicate(values: list[str]) -> str | None:
            seen: set[str] = set()
            for value in values:
                if value in seen:
                    return value
                seen.add(value)
            return None

        def collect_condition_beat_refs(condition: BeatCondition | None) -> set[str]:
            if condition is None:
                return set()
            refs: set[str] = set()
            for nested in condition.all_of:
                refs.update(collect_condition_beat_refs(nested))
            for nested in condition.any_of:
                refs.update(collect_condition_beat_refs(nested))
            if condition.beat_status_is is not None:
                refs.add(condition.beat_status_is.beat_id)
            return refs

        def collect_condition_status_refs(
            condition: BeatCondition | None,
            *,
            status: ScenarioBeatStatus,
        ) -> set[str]:
            if condition is None:
                return set()
            refs: set[str] = set()
            for nested in condition.all_of:
                refs.update(collect_condition_status_refs(nested, status=status))
            for nested in condition.any_of:
                refs.update(collect_condition_status_refs(nested, status=status))
            if (
                condition.beat_status_is is not None
                and condition.beat_status_is.status == status
            ):
                refs.add(condition.beat_status_is.beat_id)
            return refs

        def expand_condition_branches(condition: BeatCondition | None) -> list[list[BeatCondition]]:
            if condition is None:
                return []
            if condition.all_of:
                branches: list[list[BeatCondition]] = [[]]
                for nested in condition.all_of:
                    nested_branches = expand_condition_branches(nested)
                    expanded: list[list[BeatCondition]] = []
                    for branch in branches:
                        for nested_branch in nested_branches:
                            expanded.append([*branch, *nested_branch])
                    branches = expanded
                return branches
            if condition.any_of:
                branches: list[list[BeatCondition]] = []
                for nested in condition.any_of:
                    branches.extend(expand_condition_branches(nested))
                return branches
            return [[condition]]

        def normalize_condition_payload(condition: BeatCondition) -> dict[str, Any]:
            return condition.model_dump(mode="python", exclude_none=True)

        def analyze_unsatisfiable_scene_branch(branch: list[BeatCondition]) -> str | None:
            candidate_scenes = list(self.scenes)
            scene_constraint_refs: list[str] = []
            has_scene_constraint = False

            for leaf in branch:
                if leaf.scene_is is not None:
                    has_scene_constraint = True
                    if leaf.scene_is.scene_id is not None:
                        scene_constraint_refs.append(f"scene_is.scene_id={leaf.scene_is.scene_id}")
                    if leaf.scene_is.title is not None:
                        scene_constraint_refs.append(f"scene_is.title={leaf.scene_is.title}")
                    if leaf.scene_is.phase is not None:
                        scene_constraint_refs.append(f"scene_is.phase={leaf.scene_is.phase}")
                    candidate_scenes = [
                        scene
                        for scene in candidate_scenes
                        if (
                            (leaf.scene_is.scene_id is None or scene.scene_id == leaf.scene_is.scene_id)
                            and (leaf.scene_is.title is None or scene.title == leaf.scene_is.title)
                            and (leaf.scene_is.phase is None or scene.phase == leaf.scene_is.phase)
                        )
                    ]
                if leaf.current_scene_in is not None:
                    has_scene_constraint = True
                    if leaf.current_scene_in.scene_ids:
                        scene_constraint_refs.append(
                            "current_scene_in.scene_ids="
                            + ",".join(leaf.current_scene_in.scene_ids)
                        )
                    if leaf.current_scene_in.titles:
                        scene_constraint_refs.append(
                            "current_scene_in.titles=" + ",".join(leaf.current_scene_in.titles)
                        )
                    if leaf.current_scene_in.phases:
                        scene_constraint_refs.append(
                            "current_scene_in.phases=" + ",".join(leaf.current_scene_in.phases)
                        )
                    candidate_scenes = [
                        scene
                        for scene in candidate_scenes
                        if (
                            (
                                not leaf.current_scene_in.scene_ids
                                or scene.scene_id in leaf.current_scene_in.scene_ids
                            )
                            and (
                                not leaf.current_scene_in.titles
                                or scene.title in leaf.current_scene_in.titles
                            )
                            and (
                                not leaf.current_scene_in.phases
                                or scene.phase in leaf.current_scene_in.phases
                            )
                        )
                    ]
            if has_scene_constraint and not candidate_scenes:
                return "no scenario scene matches " + "; ".join(scene_constraint_refs)
            return None

        def analyze_unsatisfiable_scene_condition(condition: BeatCondition | None) -> str | None:
            if condition is None:
                return None
            branches = expand_condition_branches(condition)
            if not branches:
                return None
            branch_reasons: list[str] = []
            for branch in branches:
                reason = analyze_unsatisfiable_scene_branch(branch)
                if reason is None:
                    return None
                branch_reasons.append(reason)
            return branch_reasons[0] if branch_reasons else None

        def analyze_unsatisfiable_complete_branch(
            branch: list[BeatCondition],
            *,
            beat_id: str,
        ) -> str | None:
            beat_statuses: dict[str, set[ScenarioBeatStatus]] = {}

            for leaf in branch:
                if leaf.beat_status_is is not None:
                    beat_statuses.setdefault(leaf.beat_status_is.beat_id, set()).add(
                        leaf.beat_status_is.status
                    )

            for target_beat_id, statuses in beat_statuses.items():
                if len(statuses) > 1:
                    status_list = ", ".join(sorted(status.value for status in statuses))
                    return (
                        f"conflicting beat_status_is requirements for beat {target_beat_id}: "
                        f"{status_list}"
                    )

            impossible_self_statuses = beat_statuses.get(beat_id, set()) & {
                ScenarioBeatStatus.LOCKED,
                ScenarioBeatStatus.BLOCKED,
                ScenarioBeatStatus.COMPLETED,
            }
            if impossible_self_statuses:
                status_list = ", ".join(sorted(status.value for status in impossible_self_statuses))
                return f"it requires its own status to already be {status_list}"

            return analyze_unsatisfiable_scene_branch(branch)

        def analyze_unsatisfiable_complete_condition(
            condition: BeatCondition | None,
            *,
            beat_id: str,
        ) -> str | None:
            if condition is None:
                return None
            branches = expand_condition_branches(condition)
            if not branches:
                return None
            branch_reasons: list[str] = []
            for branch in branches:
                reason = analyze_unsatisfiable_complete_branch(branch, beat_id=beat_id)
                if reason is None:
                    return None
                branch_reasons.append(reason)
            return branch_reasons[0] if branch_reasons else None

        def find_cycle(graph: dict[str, set[str]]) -> list[str] | None:
            state: dict[str, int] = {}
            path: list[str] = []

            def visit(node: str) -> list[str] | None:
                state[node] = 1
                path.append(node)
                for neighbor in graph[node]:
                    neighbor_state = state.get(neighbor, 0)
                    if neighbor_state == 0:
                        cycle = visit(neighbor)
                        if cycle is not None:
                            return cycle
                    elif neighbor_state == 1:
                        start_index = path.index(neighbor)
                        return [*path[start_index:], neighbor]
                path.pop()
                state[node] = 2
                return None

            for node in graph:
                if state.get(node, 0) == 0:
                    cycle = visit(node)
                    if cycle is not None:
                        return cycle
            return None

        scene_ids = [scene.scene_id for scene in self.scenes]
        duplicate_scene_id = find_duplicate(scene_ids)
        if duplicate_scene_id is not None:
            raise ValueError(f"scenario scene_id {duplicate_scene_id} must be unique")
        scene_titles = [scene.title for scene in self.scenes]
        duplicate_scene_title = find_duplicate(scene_titles)
        if duplicate_scene_title is not None:
            raise ValueError(f"scenario scene title {duplicate_scene_title} must be unique")
        if self.start_scene_id is not None and self.start_scene_id not in set(scene_ids):
            raise ValueError(f"scenario start_scene_id {self.start_scene_id} was not found")
        clue_ids = [clue.clue_id for clue in self.clues]
        duplicate_clue_id = find_duplicate(clue_ids)
        if duplicate_clue_id is not None:
            raise ValueError(f"scenario clue_id {duplicate_clue_id} must be unique")
        beat_ids = [beat.beat_id for beat in self.beats]
        duplicate_beat_id = find_duplicate(beat_ids)
        if duplicate_beat_id is not None:
            raise ValueError(f"scenario beat_id {duplicate_beat_id} must be unique")
        conclusion_ids = [conclusion.conclusion_id for conclusion in self.conclusions]
        duplicate_conclusion_id = find_duplicate(conclusion_ids)
        if duplicate_conclusion_id is not None:
            raise ValueError(
                f"scenario conclusion_id {duplicate_conclusion_id} must be unique"
            )
        scene_id_set = set(scene_ids)
        validate_timed_plot_plans(
            self.timed_plot, scene_ids=scene_id_set,
            tracks=self.authoring_source.investigator_tracks if self.authoring_source else (),
            shared_tracks=self.authoring_source.shared_tracks if self.authoring_source else (),
        )
        timed_plot_ids = {plan.plan_id for plan in self.timed_plot}
        validate_decision_groups(self.timed_plot, (
            (o.personal_ending_group, o.scene_id, o.deadline_timed_plot_id)
            for beat in self.beats if (o := beat.keeper_outcome)
        ))
        if self.authoring_source:
            authored = [p.compile(self.scenario_id) for p in self.authoring_source.timed_plot if p.memory_question]
            if authored != [p for p in self.timed_plot if p.memory_question]:
                raise ValueError("私人伏笔的回收事件与剧本原稿不符。")
        for npc in self.npcs:
            if npc.initial_scene_id is not None and npc.initial_scene_id not in scene_id_set:
                raise ValueError(f"scenario NPC {npc.npc_id} initial scene was not found: {npc.initial_scene_id}")
        validate_npc_schedule_templates(
            self.npc_schedule, scene_ids=scene_id_set,
            initial_locations={npc.npc_id: npc.initial_scene_id for npc in self.npcs},
        )
        npc_ids = {npc.npc_id for npc in self.npcs}
        if (self.npc_schedule or self.npc_investigation_plans) and len(npc_ids) != len(self.npcs):
            raise ValueError("模组 NPC 编号重复，不能唯一定位计划中的人物。")
        if self.npc_investigation_plans:
            clue_ids = {clue.clue_id for clue in self.clues}
            validate_npc_investigation_plans(self.npc_investigation_plans, npc_ids=npc_ids,
                scene_clue_ids={scene.scene_id: set(scene.linked_clue_ids) & clue_ids for scene in self.scenes})
        scene_title_set = {scene.title for scene in self.scenes}
        scene_phase_set = {scene.phase for scene in self.scenes}
        clue_refs = {
            clue_ref
            for clue in self.clues
            for clue_ref in (clue.clue_id, clue.title)
            if clue_ref
        }
        beat_id_set = set(beat_ids)
        personal_ending_ids = {
            beat.beat_id for beat in self.beats
            if beat.keeper_outcome is not None and beat.keeper_outcome.personal_ending_group
        }
        if len(personal_ending_ids) > ROW_LIMITS["result"]:
            raise ValueError("个人结局条目数量超过模组上限。")
        clue_id_set = set(clue_ids)
        core_clue_ids = {clue.clue_id for clue in self.clues if clue.core_clue_flag}
        objective_ids: set[str] = set()
        completed_status_consumers: dict[str, set[str]] = {beat_id: set() for beat_id in beat_id_set}

        def validate_condition_refs(condition: BeatCondition | None, *, beat_id: str) -> None:
            def validate_condition_clue_ref(*refs: str | None) -> None:
                for clue_ref in refs:
                    if clue_ref is not None and clue_ref not in clue_refs:
                        raise ValueError(
                            f"scenario beat {beat_id} condition references unknown clue {clue_ref}"
                        )

            if condition is None:
                return
            for nested in condition.all_of:
                validate_condition_refs(nested, beat_id=beat_id)
            for nested in condition.any_of:
                validate_condition_refs(nested, beat_id=beat_id)
            if condition.clue_discovered is not None:
                validate_condition_clue_ref(
                    condition.clue_discovered.clue_id,
                    condition.clue_discovered.clue_title,
                )
            if condition.clue_state is not None:
                validate_condition_clue_ref(
                    condition.clue_state.clue_id,
                    condition.clue_state.clue_title,
                )
            if (
                condition.scene_is is not None
                and condition.scene_is.scene_id is not None
                and condition.scene_is.scene_id not in scene_id_set
            ):
                raise ValueError(
                    f"scenario beat {beat_id} condition references unknown scene {condition.scene_is.scene_id}"
                )
            if (
                condition.scene_is is not None
                and condition.scene_is.title is not None
                and condition.scene_is.title not in scene_title_set
            ):
                raise ValueError(
                    f"scenario beat {beat_id} condition references unknown scene title {condition.scene_is.title}"
                )
            if (
                condition.scene_is is not None
                and condition.scene_is.phase is not None
                and condition.scene_is.phase not in scene_phase_set
            ):
                raise ValueError(
                    f"scenario beat {beat_id} condition references unknown scene phase {condition.scene_is.phase}"
                )
            if condition.current_scene_in is not None:
                for scene_id in condition.current_scene_in.scene_ids:
                    if scene_id not in scene_id_set:
                        raise ValueError(
                            f"scenario beat {beat_id} condition references unknown scene {scene_id}"
                        )
                for scene_title in condition.current_scene_in.titles:
                    if scene_title not in scene_title_set:
                        raise ValueError(
                            f"scenario beat {beat_id} condition references unknown scene title {scene_title}"
                        )
                for scene_phase in condition.current_scene_in.phases:
                    if scene_phase not in scene_phase_set:
                        raise ValueError(
                            f"scenario beat {beat_id} condition references unknown scene phase {scene_phase}"
                        )
            if (
                condition.beat_status_is is not None
                and condition.beat_status_is.beat_id not in beat_id_set
            ):
                raise ValueError(
                    f"scenario beat {beat_id} condition references unknown beat {condition.beat_status_is.beat_id}"
                )
            if condition.beat_status_is is not None and condition.beat_status_is.beat_id in personal_ending_ids:
                raise ValueError("不能用个人结局的状态触发全桌剧情节点。")
            if condition.clue_visible_to_actor is not None:
                validate_condition_clue_ref(
                    condition.clue_visible_to_actor.clue_id,
                    condition.clue_visible_to_actor.clue_title,
                )
            if condition.actor_owns_clue is not None:
                validate_condition_clue_ref(
                    condition.actor_owns_clue.clue_id,
                    condition.actor_owns_clue.clue_title,
                )

        for scene in self.scenes:
            for route in complete_clue_routes(scene.entry_clue_ids, scene.entry_clue_routes):
                for clue_id in route:
                    if clue_id not in clue_id_set:
                        raise ValueError(f"scenario scene {scene.scene_id} entry references unknown clue {clue_id}")
            for clue_ref in scene.linked_clue_ids:
                if clue_ref not in clue_refs:
                    raise ValueError(
                        f"scenario scene {scene.scene_id} references unknown clue {clue_ref}"
                    )
            for objective in scene.scene_objectives:
                if objective.objective_id in objective_ids:
                    raise ValueError(
                        f"scenario objective_id {objective.objective_id} must be unique"
                    )
                objective_ids.add(objective.objective_id)
                if objective.beat_id is not None and objective.beat_id not in beat_id_set:
                    raise ValueError(
                        f"scenario scene objective {objective.objective_id} references unknown beat {objective.beat_id}"
                    )
        for beat in self.beats:
            unlock_condition = beat.unlock_conditions or beat.unlock_when
            for source_beat_id in collect_condition_status_refs(
                unlock_condition,
                status=ScenarioBeatStatus.COMPLETED,
            ):
                completed_status_consumers[source_beat_id].add(beat.beat_id)
        for beat in self.beats:
            unlock_condition = beat.unlock_conditions or beat.unlock_when
            block_condition = beat.block_conditions or beat.block_when
            complete_condition = beat.complete_conditions or beat.complete_when

            if beat.keeper_outcome is not None and beat.keeper_outcome.scene_id not in scene_ids:
                raise ValueError(f"scenario beat {beat.beat_id} references an unknown outcome scene")
            if (beat.keeper_outcome is not None and beat.keeper_outcome.reporter_npc_id is not None
                    and beat.keeper_outcome.reporter_npc_id not in npc_ids):
                raise ValueError(f"scenario beat {beat.beat_id} references an unknown outcome reporter")
            if (beat.keeper_outcome is not None and beat.keeper_outcome.deadline_timed_plot_id is not None
                    and beat.keeper_outcome.deadline_timed_plot_id not in timed_plot_ids):
                raise ValueError(f"重大结果 {beat.title} 的截止时间引用了不存在的固定事件。")
            if beat.keeper_outcome is not None and set(beat.keeper_outcome.required_evidence_clue_ids) - core_clue_ids:
                raise ValueError(f"重大结果 {beat.title} 的必要证据只能引用本剧本已定义的核心线索。")
            validate_condition_refs(unlock_condition, beat_id=beat.beat_id)
            validate_condition_refs(block_condition, beat_id=beat.beat_id)
            validate_condition_refs(complete_condition, beat_id=beat.beat_id)
            for clue_ref in (*beat.required_clues, *beat.optional_clues):
                if clue_ref not in clue_refs:
                    raise ValueError(
                        f"scenario beat {beat.beat_id} references unknown clue {clue_ref}"
                    )
            for next_beat_id in beat.next_beats:
                if next_beat_id not in beat_id_set:
                    raise ValueError(f"scenario beat {beat.beat_id} references unknown next beat {next_beat_id}")
            for consequence in beat.consequences:
                for target_beat_id in (*consequence.unlock_beat_ids, *consequence.block_beat_ids):
                    if target_beat_id not in beat_id_set:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown beat {target_beat_id}"
                        )
                for clue_ref in consequence.activate_fail_forward_for_clue_ids:
                    if clue_ref not in clue_refs:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown clue {clue_ref}"
                        )
                for reveal_clue in consequence.reveal_clues:
                    reveal_ref = reveal_clue.clue_id or reveal_clue.clue_title or "unknown"
                    if reveal_ref not in clue_refs:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown clue {reveal_ref}"
                        )
                for reveal_scene in consequence.reveal_scenes:
                    reveal_scene_ref = reveal_scene.scene_id or reveal_scene.scene_ref or "unknown"
                    if reveal_scene_ref not in scene_id_set:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown scene {reveal_scene_ref}"
                        )
                for objective_mark in consequence.mark_scene_objectives_complete:
                    if objective_mark.beat_id is not None and objective_mark.beat_id not in beat_id_set:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown beat {objective_mark.beat_id}"
                        )
                    if objective_mark.scene_id is not None and objective_mark.scene_id not in scene_id_set:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown scene {objective_mark.scene_id}"
                        )
                    if objective_mark.objective_id is not None and objective_mark.objective_id not in objective_ids:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence references unknown objective {objective_mark.objective_id}"
                        )

            downstream_completion_dependents = set(beat.next_beats)
            downstream_completion_dependents.update(completed_status_consumers[beat.beat_id])
            for consequence in beat.consequences:
                downstream_completion_dependents.update(consequence.unlock_beat_ids)

            if complete_condition is None and downstream_completion_dependents:
                raise ValueError(
                    f"scenario beat {beat.beat_id} can never complete because downstream beat flow depends on it: "
                    + ", ".join(sorted(downstream_completion_dependents))
                )

            impossible_unlock_reason = analyze_unsatisfiable_scene_condition(unlock_condition)
            if impossible_unlock_reason is not None:
                raise ValueError(
                    f"scenario beat {beat.beat_id} unlock_conditions can never be satisfied: "
                    f"{impossible_unlock_reason}"
                )

            if (
                block_condition is not None
                and complete_condition is not None
                and normalize_condition_payload(block_condition)
                == normalize_condition_payload(complete_condition)
            ):
                raise ValueError(
                    f"scenario beat {beat.beat_id} block_conditions contradict complete_conditions"
                )

            impossible_complete_reason = analyze_unsatisfiable_complete_condition(
                complete_condition,
                beat_id=beat.beat_id,
            )
            if impossible_complete_reason is not None:
                raise ValueError(
                    f"scenario beat {beat.beat_id} complete_conditions can never be satisfied: "
                    f"{impossible_complete_reason}"
                )

        if self.pressure_clock is not None:
            clock_beat = next((beat for beat in self.beats if beat.beat_id == self.pressure_clock.resolution_beat_id), None)
            if clock_beat is None or not clock_beat.keeper_confirmation_required:
                raise ValueError("scenario pressure clock requires a Keeper-confirmed resolution beat")
            if clock_beat.beat_id in personal_ending_ids:
                raise ValueError("不能用个人结局结束全桌倒计时。")
        personal_plot_ids = {plan.plan_id for plan in self.timed_plot if plan.individual_narration}
        authored_outcome_ids = {beat.beat_id for beat in self.beats if beat.keeper_outcome is not None}
        group_sites = {
            beat.beat_id: beat.keeper_outcome.scene_id for beat in self.beats
            if beat.keeper_outcome and beat.keeper_outcome.requires_scene_player_declarations
            and beat.keeper_confirmation_required and not beat.consequences
        }
        if self.conclusions and all(c.simultaneous_beat_ids for c in self.conclusions):
            raise ValueError("请为单人或错过同步的队伍保留至少一个不要求同次揭晓的结局。")
        choices = {beat.beat_id for beat in self.beats if beat.keeper_confirmation_required and beat.keeper_outcome
                   and (beat.keeper_outcome.requires_player_declaration or beat.keeper_outcome.requires_scene_player_declarations)}
        check_ending_priorities(c.recommendation_priority for c in self.conclusions)
        for conclusion in self.conclusions:
            check_afterword_refs(list(conclusion.afterword_by_beat_id), choices, conclusion.excluded_keeper_outcome_ids)
            check_simultaneous_sites(conclusion.simultaneous_beat_ids, group_sites)
            if not set(conclusion.simultaneous_beat_ids).issubset(conclusion.required_completed_beat_ids):
                raise ValueError("同次揭晓的各组结果必须是必要结果。")
            if fronts := conclusion.joint_fronts:
                if fronts.scene_beat_id not in conclusion.required_completed_beat_ids:
                    raise ValueError("多线结局的现场决定必须是必要结果。")
                scene_id = next((beat.keeper_outcome.scene_id for beat in self.beats
                                 if beat.beat_id == fronts.scene_beat_id and beat.keeper_outcome
                                 and beat.keeper_outcome.requires_scene_player_declarations), None)
                fronts.check_locations(scene_id, self.npc_investigation_plans)
            referenced_outcomes = set(conclusion.required_completed_beat_ids) | set(conclusion.excluded_keeper_outcome_ids)
            referenced_outcomes.update(beat_id for route in conclusion.alternative_keeper_outcome_routes for beat_id in route)
            if referenced_outcomes & personal_ending_ids:
                raise ValueError("全队结局不能以个人结局为条件。")
            if conclusion.required_clock_outcome is not None and self.pressure_clock is None:
                raise ValueError("scenario conclusion clock outcome requires a pressure clock")
            for beat_id in conclusion.required_completed_beat_ids:
                if beat_id not in beat_id_set:
                    raise ValueError(
                        f"scenario conclusion {conclusion.conclusion_id} references unknown beat {beat_id}"
                    )
            if any(not set(route).issubset(authored_outcome_ids) for route in conclusion.alternative_keeper_outcome_routes):
                raise ValueError("结局的替代结果路径只能引用已定义的 Keeper 重大结果。")
            if not set(conclusion.excluded_keeper_outcome_ids).issubset(authored_outcome_ids):
                raise ValueError("结局的排除结果只能引用已定义的 Keeper 重大结果。")
            for clue_id in conclusion.required_discovered_clue_ids:
                if clue_id not in clue_id_set:
                    raise ValueError(
                        f"scenario conclusion {conclusion.conclusion_id} references unknown clue {clue_id}"
                    )
            for plan_id in conclusion.required_narrated_timed_plot_ids:
                if plan_id in personal_plot_ids:
                    raise ValueError("全队结局不能以个人固定事件为条件。")
                if plan_id not in timed_plot_ids:
                    raise ValueError(
                        f"scenario conclusion {conclusion.conclusion_id} references unknown timed plot event {plan_id}"
                    )
            for scene_id in conclusion.required_current_scene_ids:
                if scene_id not in scene_id_set:
                    raise ValueError(
                        f"scenario conclusion {conclusion.conclusion_id} references unknown scene {scene_id}"
                    )

        if not self.beats:
            return self

        beat_graph: dict[str, set[str]] = {beat_id: set() for beat_id in beat_id_set}
        entry_beats: set[str] = set()
        for beat in self.beats:
            if beat.start_unlocked:
                entry_beats.add(beat.beat_id)

            unlock_condition = beat.unlock_conditions or beat.unlock_when
            unlock_refs = collect_condition_beat_refs(unlock_condition)
            if unlock_condition is not None and not unlock_refs:
                entry_beats.add(beat.beat_id)
            for source_beat_id in unlock_refs:
                beat_graph[source_beat_id].add(beat.beat_id)

            for next_beat_id in beat.next_beats:
                if next_beat_id == beat.beat_id:
                    raise ValueError(
                        f"scenario beat {beat.beat_id} cannot reference itself via next_beats"
                    )
                beat_graph[beat.beat_id].add(next_beat_id)

            for consequence in beat.consequences:
                for target_beat_id in consequence.unlock_beat_ids:
                    if target_beat_id == beat.beat_id:
                        raise ValueError(
                            f"scenario beat {beat.beat_id} consequence cannot unlock itself"
                        )
                    beat_graph[beat.beat_id].add(target_beat_id)

        if not entry_beats:
            raise ValueError(
                "scenario beat graph has no entry beat; add start_unlocked or an unlock condition without beat dependencies"
            )

        cycle = find_cycle(beat_graph)
        if cycle is not None:
            raise ValueError(f"scenario beat graph contains cycle: {' -> '.join(cycle)}")

        reachable_beats: set[str] = set()
        pending = list(entry_beats)
        while pending:
            beat_id = pending.pop()
            if beat_id in reachable_beats:
                continue
            reachable_beats.add(beat_id)
            pending.extend(sorted(beat_graph[beat_id] - reachable_beats))
        unreachable_beats = [beat.beat_id for beat in self.beats if beat.beat_id not in reachable_beats]
        if unreachable_beats:
            raise ValueError(
                "scenario beat graph has unreachable beat(s): "
                + ", ".join(unreachable_beats)
            )
        return self


class ScenarioResolutionRecord(BaseModel):
    resolution_id: str = Field(
        default_factory=lambda: f"scenario-resolution-{uuid4().hex}"
    )
    conclusion_id: str = Field(min_length=1, max_length=120)
    conclusion_title: str = Field(min_length=1, max_length=120)
    outcome: ScenarioConclusionOutcome
    public_epilogue: str = Field(min_length=1, max_length=1200)
    personal_epilogues: PersonalEpilogues = Field(default_factory=dict, exclude_if=lambda value: not value)
    public_follow_up_hook: str | None = Field(
        default=None,
        min_length=1,
        max_length=600,
    )
    keeper_note: str | None = Field(default=None, min_length=1, max_length=1200)
    eligibility_met: bool
    eligibility_blockers: list[str] = Field(default_factory=list)
    satisfied_outcome_route_numbers: list[Annotated[int, Field(ge=1, le=MAX_ENDING_OUTCOME_ROUTES, strict=True)]] = Field(
        default_factory=list, max_length=MAX_ENDING_OUTCOME_ROUTES, exclude_if=lambda value: not value,
    )
    override_reason: str | None = Field(default=None, min_length=5, max_length=600)
    resolved_by_operator_id: str = Field(min_length=1, max_length=80)
    resolved_at: datetime = Field(default_factory=utc_now)
    resolved_at_state_version: int = Field(ge=1)
    house_rule_reference: str = Field(min_length=1)
    development_rule_reference: str = Field(min_length=1)
    character_sheet_reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_resolution_override(self) -> "ScenarioResolutionRecord":
        if self.satisfied_outcome_route_numbers != sorted(set(self.satisfied_outcome_route_numbers)):
            raise ValueError("confirmed outcome route numbers must be unique and in authored order")
        if not self.eligibility_met and self.override_reason is None:
            raise ValueError(
                "ineligible scenario resolution requires an explicit override reason"
            )
        if self.eligibility_met and self.override_reason is not None:
            raise ValueError(
                "eligible scenario resolution cannot contain an override reason"
            )
        return self


class ScenarioResolutionView(BaseModel):
    resolution_id: str
    conclusion_id: str
    conclusion_title: str
    outcome: ScenarioConclusionOutcome
    public_epilogue: str
    own_personal_epilogue: PersonalEpilogueText | None = Field(default=None, exclude_if=lambda value: value is None)
    public_follow_up_hook: str | None = None
    resolved_at: datetime
    development_rule_reference: str
    character_sheet_reference: str


class SceneState(BaseModel):
    scene_id: str = Field(default_factory=lambda: f"scene-{uuid4().hex}")
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1)
    phase: str = Field(default="investigation", min_length=1, max_length=40)


class ReadingEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    method: Literal["self", "interpreter", "study", "ruling", "paired"]
    invitation_id: str | None = Field(default=None, min_length=1, max_length=120, exclude_if=lambda v: v is None)
    check_receipt_id: str | None = Field(default=None, min_length=1, max_length=120, exclude_if=lambda v: v is None)
    score: int | None = Field(default=None, ge=0, strict=True, exclude_if=lambda v: v is None)
    interpreter: int | None = Field(default=None, ge=1, strict=True, exclude_if=lambda v: v is None)
    reason: str | None = Field(default=None, min_length=1, max_length=300, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def matching_evidence(self) -> Self:
        if (self.invitation_id is not None) != (self.method == "paired"):
            raise ValueError("共同解读必须关联本次邀请。")
        if self.check_receipt_id and self.method != "study":
            raise ValueError("只有查阅解读可以引用检定结果。")
        if (self.score is not None) != (self.method == "self") or (
            (self.interpreter is not None) != (self.method == "interpreter")
        ) or (self.reason is not None) != (self.method == "ruling"):
            raise ValueError("译文的交付方式和依据不一致。")
        return self


class HandoutDelivery(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    clue_id: str = Field(min_length=1, max_length=160)
    readers: tuple[str, ...] = Field(min_length=1, max_length=4)
    revised: bool = Field(strict=True)
    observation: int | None = Field(default=None, ge=1, le=MAX_OBSERVATIONS, strict=True, exclude_if=lambda v: v is None)
    reading: ReadingEvidence | None = Field(default=None, exclude_if=lambda v: v is None)


class SessionEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: f"event-{uuid4().hex}")
    event_type: EventType
    actor_id: str | None = None
    actor_type: ActorType = ActorType.SYSTEM
    visibility_scope: VisibilityScope = VisibilityScope.PUBLIC
    visible_to: list[str] = Field(default_factory=list)
    text: str = Field(min_length=1)
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    personal_npc_attitude: PersonalNpcAttitude | None = Field(default=None, exclude_if=lambda value: value is None)
    npc_search_choice: NpcSearchChoice | None = Field(default=None, exclude_if=lambda value: value is None)
    handout_delivery: HandoutDelivery | None = Field(default=None, exclude_if=lambda value: value is None)
    rules_grounding: "RuleGroundingSummary | None" = None
    is_authoritative: bool = True
    hallucination_flag: bool = False
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    created_at: datetime = Field(default_factory=utc_now)
    recorded_world_time: RecordedWorldTime | None = Field(default=None, exclude_if=lambda value: value is None)


class RuleGroundingSummary(BaseModel):
    query_text: str = Field(min_length=1)
    normalized_query: str | None = None
    matched_topics: list[str] = Field(default_factory=list)
    core_clue_flag: bool = False
    alternate_paths: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    deterministic_resolution_required: bool = False
    deterministic_handoff_topic: str | None = None
    conflicts_found: bool = False
    conflict_topics: list[str] = Field(default_factory=list)
    conflict_explanation: str | None = None
    human_review_recommended: bool = False
    human_review_reason: str | None = None
    chinese_answer_draft: str | None = None
    review_summary: str | None = None


class DraftAction(BaseModel):
    draft_id: str = Field(default_factory=lambda: f"draft-{uuid4().hex}")
    actor_id: str
    actor_type: ActorType
    visibility_scope: VisibilityScope
    visible_to: list[str] = Field(default_factory=list)
    draft_text: str = Field(min_length=1)
    structured_action: dict[str, Any] = Field(default_factory=dict)
    effects: ActionEffects = Field(default_factory=ActionEffects)
    effect_contract_origin: EffectContractOrigin = EffectContractOrigin.EXPLICIT
    risk_level: RiskLevel = RiskLevel.LOW
    core_clue_flag: bool = False
    affects_state: list[str] = Field(default_factory=list)
    requires_explicit_approval: bool = False
    rationale_summary: str = Field(default="待人工审核")
    rules_grounding: RuleGroundingSummary | None = None
    behavior_context: list["BehaviorPrecedent"] = Field(default_factory=list)
    supersedes_draft_id: str | None = None
    created_at_version: int = Field(default=1, ge=1)
    editable_fields: list[str] = Field(
        default_factory=lambda: ["draft_text", "structured_action", "rationale_summary"]
    )
    review_status: ReviewStatus = ReviewStatus.PENDING
    invalidated_by_rollback_version: int | None = Field(
        default=None,
        ge=1,
        exclude_if=lambda value: value is None,
    )
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    created_at: datetime = Field(default_factory=utc_now)


class ReviewDecision(BaseModel):
    decision: ReviewDecisionType
    editor_notes: str | None = None
    stale_ai_override: dict[str, Any] | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None


class BehaviorPrecedent(BaseModel):
    precedent_id: str = Field(default_factory=lambda: f"precedent-{uuid4().hex}")
    actor_id: str
    source_review_id: str
    final_text: str = Field(min_length=1)
    final_structured_action: dict[str, Any] = Field(default_factory=dict)
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    created_at: datetime = Field(default_factory=utc_now)


class ReviewedAction(BaseModel):
    review_id: str = Field(default_factory=lambda: f"review-{uuid4().hex}")
    draft_id: str
    actor_id: str
    actor_type: ActorType
    visibility_scope: VisibilityScope
    visible_to: list[str] = Field(default_factory=list)
    review_status: ReviewStatus
    final_text: str = Field(min_length=1)
    final_structured_action: dict[str, Any] = Field(default_factory=dict)
    effects: ActionEffects = Field(default_factory=ActionEffects)
    effect_contract_origin: EffectContractOrigin = EffectContractOrigin.EXPLICIT
    rules_grounding: RuleGroundingSummary | None = None
    review_summary: str | None = None
    execution_summary: str | None = None
    applied_state_changes: list[str] = Field(default_factory=list)
    applied_effects: list[AppliedEffectRecord] = Field(default_factory=list)
    applied_beat_transitions: list[ScenarioBeatTransitionRecord] = Field(default_factory=list)
    learn_from_final: bool = True
    decision: ReviewDecision
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    authoritative_action_id: str | None = None
    canonical_event_id: str | None = None
    invalidated_by_rollback_version: int | None = None
    created_at: datetime = Field(default_factory=utc_now)


class AuthoritativeAction(BaseModel):
    action_id: str = Field(default_factory=lambda: f"action-{uuid4().hex}")
    source_type: AuthoritativeActionSource
    actor_id: str
    actor_type: ActorType
    visibility_scope: VisibilityScope
    visible_to: list[str] = Field(default_factory=list)
    text: str = Field(min_length=1)
    structured_action: dict[str, Any] = Field(default_factory=dict)
    effects: ActionEffects = Field(default_factory=ActionEffects)
    effect_contract_origin: EffectContractOrigin = EffectContractOrigin.EXPLICIT
    applied_effects: list[AppliedEffectRecord] = Field(default_factory=list)
    applied_beat_transitions: list[ScenarioBeatTransitionRecord] = Field(default_factory=list)
    rules_grounding: RuleGroundingSummary | None = None
    review_summary: str | None = None
    execution_summary: str | None = None
    draft_id: str | None = None
    review_id: str | None = None
    canonical_event_id: str | None = None
    invalidated_by_rollback_version: int | None = None
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    created_at: datetime = Field(default_factory=utc_now)


class RollbackInvalidationRecord(BaseModel):
    rollback_version: int = Field(ge=1)
    rolled_back_from_version: int = Field(ge=1)
    rolled_back_to_version: int = Field(ge=1)
    invalidated_draft_actions: list[DraftAction] = Field(
        default_factory=list,
    )
    invalidated_reviewed_actions: list[ReviewedAction] = Field(
        default_factory=list,
    )
    invalidated_authoritative_actions: list[AuthoritativeAction] = Field(
        default_factory=list,
    )
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_invalidated_actions(self) -> "RollbackInvalidationRecord":
        collections = (
            ("draft", self.invalidated_draft_actions, "draft_id"),
            ("review", self.invalidated_reviewed_actions, "review_id"),
            ("authoritative", self.invalidated_authoritative_actions, "action_id"),
        )
        if not any(items for _, items, _ in collections):
            raise ValueError("rollback invalidation records require at least one action")
        for label, items, id_field in collections:
            ids = [str(getattr(item, id_field)) for item in items]
            if len(ids) != len(set(ids)):
                raise ValueError(f"rollback invalidated {label} action ids must be unique")
            if any(
                item.invalidated_by_rollback_version != self.rollback_version
                for item in items
            ):
                raise ValueError(
                    f"rollback invalidated {label} actions must reference rollback_version"
                )
        if any(
            action.review_status != ReviewStatus.INVALIDATED
            for action in (
                *self.invalidated_draft_actions,
                *self.invalidated_reviewed_actions,
            )
        ):
            raise ValueError("rollback invalidated draft/review actions must be invalidated")
        return self


class AuditLogEntry(BaseModel):
    audit_id: str = Field(default_factory=lambda: f"audit-{uuid4().hex}")
    action: AuditActionType
    actor_id: str | None = None
    subject_id: str | None = None
    session_version: int = Field(ge=1)
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class SessionParticipant(BaseModel):
    actor_id: str
    display_name: str = Field(min_length=1, max_length=80)
    kind: ParticipantKind
    character: Character
    imported_character_source_id: str | None = None
    provisional_setup_card: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    character_import_sync_policy: CharacterImportSyncPolicy = (
        CharacterImportSyncPolicy.INITIALIZE_IF_MISSING
    )
    secrets: CharacterSecrets = Field(default_factory=CharacterSecrets)
    suggestion_hooks: list[SuggestionHookMaterial] = Field(default_factory=list)
    starting_inventory: list[str] = Field(
        default_factory=list, max_length=60, exclude_if=lambda value: not value,
    )
    starting_inventory_confirmed: bool = Field(
        default=False, exclude_if=lambda value: not value,
    )

    @field_validator("starting_inventory")
    @classmethod
    def validate_starting_inventory(cls, items: list[str]) -> list[str]:
        normalized = [item.strip() for item in items]
        if any(
            not item or len(item) > 120 or any(ord(char) < 32 for char in item)
            for item in normalized
        ):
            raise ValueError("每项开局物品须为 1–120 个字符，不能包含换行或控制字符。")
        if len({item.casefold() for item in normalized}) != len(normalized):
            raise ValueError("开局物品不能重复；同类物品的数量请写在同一项中。")
        return normalized

    @model_validator(mode="after")
    def require_starting_inventory_confirmation(self) -> "SessionParticipant":
        if bool(self.starting_inventory) != self.starting_inventory_confirmed:
            raise ValueError("填写开局物品须由 Keeper 明确确认；没有物品时不附带确认。")
        return self


class ParticipantAttendanceState(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    status: ParticipantAttendanceStatus = ParticipantAttendanceStatus.PRESENT
    keeper_npc_sweep_defense_proxy_enabled: bool = False
    absence_reason: str | None = Field(default=None, min_length=1, max_length=240)
    updated_by_operator_id: str = Field(min_length=1, max_length=80)
    updated_at: datetime = Field(default_factory=utc_now)
    return_requested_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("absence_reason", mode="before")
    @classmethod
    def normalize_absence_reason(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip()
            return normalized or None
        return value

    @model_validator(mode="after")
    def validate_attendance_state(self) -> "ParticipantAttendanceState":
        if self.status == ParticipantAttendanceStatus.ABSENT:
            if self.absence_reason is None:
                raise ValueError("缺席状态必须记录 Keeper 可见的原因。")
            return self
        if self.keeper_npc_sweep_defense_proxy_enabled:
            raise ValueError("只有明确缺席的调查员可以开启 NPC 扫射防御代管。")
        if self.absence_reason is not None:
            raise ValueError("在场状态不能保留缺席原因。")
        if self.return_requested_at is not None:
            raise ValueError("在场状态不能保留报到申请。")
        return self


class ParticipantAttendanceView(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    status: ParticipantAttendanceStatus
    keeper_npc_sweep_defense_proxy_enabled: bool = False
    absence_reason: str | None = Field(default=None, min_length=1, max_length=240)
    updated_at: datetime
    return_requested_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


class SessionContinuityRecord(BaseModel):
    campaign_id: str = Field(
        min_length=10,
        max_length=80,
        pattern=r"^campaign-[A-Za-z0-9._-]+$",
    )
    sequence_number: int = Field(ge=2)
    previous_session_id: str = Field(
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    previous_session_version: int = Field(ge=1)
    previous_scenario_id: str = Field(min_length=1, max_length=120)
    previous_scenario_title: str = Field(min_length=1, max_length=160)
    previous_resolution_id: str = Field(min_length=1, max_length=120)
    previous_conclusion_title: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    previous_outcome: ScenarioConclusionOutcome | None = None
    previous_public_epilogue: str | None = Field(
        default=None,
        min_length=1,
        max_length=1200,
    )
    previous_public_follow_up_hook: str | None = Field(
        default=None,
        min_length=1,
        max_length=600,
    )
    carried_actor_ids: list[str] = Field(max_length=4)
    retired_actor_ids: list[str] = Field(default_factory=list, max_length=4, exclude_if=lambda value: not value)
    new_actor_ids: list[str] = Field(default_factory=list, max_length=4, exclude_if=lambda value: not value)
    previous_browser_join_allowed: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    carryover_policy: str = Field(min_length=1, max_length=120)
    carried_fields: list[str] = Field(min_length=1, max_length=32)
    reset_fields: list[str] = Field(min_length=1, max_length=32)
    confirmed_by_operator_id: str = Field(min_length=1, max_length=80)
    rules_reference: str = Field(min_length=1, max_length=240)
    character_sheet_reference: str = Field(min_length=1, max_length=240)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_continuity_actor_ids(self) -> "SessionContinuityRecord":
        actor_ids = self.carried_actor_ids + self.retired_actor_ids + self.new_actor_ids
        if len(actor_ids) != len(set(actor_ids)):
            raise ValueError("continuity actor_ids must be unique and disjoint")
        if not 1 <= len(self.carried_actor_ids) + len(self.new_actor_ids) <= 4:
            raise ValueError("continuity requires 1-4 continuing or new investigators")
        return self


class SessionState(BaseModel):
    model_config = ConfigDict(use_enum_values=False)

    session_id: str = Field(default_factory=lambda: f"session-{uuid4().hex}")
    keeper_id: str = Field(min_length=1, max_length=80)
    keeper_name: str = Field(min_length=1, max_length=80)
    playtest_group: str | None = Field(default=None, max_length=80)
    campaign_settings: CampaignSettings | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    allow_test_mode_self_review: bool = False
    status: SessionStatus = SessionStatus.PLANNED
    scenario: ScenarioScaffold
    scenario_pressure_clock: ScenarioPressureClockState | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    current_scene: SceneState
    participants: list[SessionParticipant]
    investigator_scenes: dict[str, SceneState] = Field(
        default_factory=dict,
        max_length=8,
        exclude_if=lambda value: not value,
    )
    participant_attendance: dict[str, ParticipantAttendanceState] = Field(
        default_factory=dict,
        max_length=4,
    )
    timeline: list[SessionEvent] = Field(default_factory=list)
    npc_conversations: list[NpcConversationRecord] = Field(
        default_factory=list, max_length=512, exclude_if=lambda value: not value
    )
    npc_schedule: list[NpcScheduleEntry] = Field(
        default_factory=list, max_length=MAX_NPC_SCHEDULE_ENTRIES, exclude_if=lambda value: not value,
    )
    timed_plot: list[TimedPlotEntry] = Field(
        default_factory=list, max_length=MAX_TIMED_PLOT_ENTRIES, exclude_if=lambda value: not value,
    )
    pending_clock_plan: PendingClockPlan | None = Field(default=None, exclude_if=lambda value: value is None)
    npc_investigations: list[NpcInvestigation] = Field(
        default_factory=list, max_length=MAX_NPC_INVESTIGATIONS, exclude_if=lambda value: not value,
    )
    # A continued case has its own action history but may start on the same game day.
    inherited_companion_relief_days: dict[str, int] = Field(default_factory=dict, exclude_if=lambda value: not value)
    companion_care: CompanionCare | None = Field(default=None, exclude_if=lambda value: value is None)
    investigator_notebooks: dict[str, list[InvestigatorNotebookEntry]] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value
    )
    case_tie_keys: dict[str, TieKey] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    investigator_track_values: dict[str, dict[int, TrackValue]] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    shared_track_values: dict[int, TrackValue] = Field(
        default_factory=dict, max_length=MAX_INVESTIGATOR_TRACKS, exclude_if=lambda value: not value,
    )
    notebook_share_requests: list[NotebookShareRecord] = Field(
        default_factory=list, max_length=128, exclude_if=lambda value: not value
    )
    personal_memories: dict[str, PersonalMemory] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda value: not value,
    )
    document_consultations: list[ConsultationStep] = Field(
        default_factory=list, max_length=MAX_CONSULTATION_STEPS, exclude_if=lambda value: not value
    )
    handout_changes: list[CopyChange] = Field(
        default_factory=list, max_length=MAX_COPY_CHANGES, exclude_if=lambda value: not value,
    )
    sightings: list[Sighting] = Field(
        default_factory=list, max_length=MAX_SIGHTINGS, exclude_if=lambda value: not value,
    )
    field_visits: list[VisitStep] = Field(
        default_factory=list, max_length=MAX_FIELD_STEPS, exclude_if=lambda value: not value,
    )
    observation_citations: dict[str, str] = Field(default_factory=dict, exclude_if=lambda value: not value)
    notebook_communications: dict[str, list[SharedNotebookExcerpt]] = Field(
        default_factory=dict, max_length=8, exclude_if=lambda value: not value
    )
    draft_actions: list[DraftAction] = Field(default_factory=list)
    reviewed_actions: list[ReviewedAction] = Field(default_factory=list)
    authoritative_actions: list[AuthoritativeAction] = Field(default_factory=list)
    rollback_invalidation_history: list[RollbackInvalidationRecord] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )
    character_states: dict[str, SessionCharacterState] = Field(default_factory=dict)
    combat_context: CombatContext | None = None
    chase_context: ChaseContext | None = None
    active_development_phase: InvestigatorDevelopmentPhase | None = None
    development_phase_history: list[InvestigatorDevelopmentPhase] = Field(
        default_factory=list,
        max_length=50,
    )
    scenario_resolution: ScenarioResolutionRecord | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    continuity: SessionContinuityRecord | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    campaign_world_memory_history: list[CampaignWorldMemory] = Field(default_factory=list)
    campaign_thread_continuations: list[CampaignThreadContinuationRecord] = Field(
        default_factory=list,
        max_length=128,
    )
    location_states: dict[str, SessionLocationState] = Field(
        default_factory=dict,
        max_length=64,
    )
    progress_state: ScenarioProgressState = Field(default_factory=ScenarioProgressState)
    canonical_state: CanonicalWorldState | None = None
    behavior_memory: dict[str, list[BehaviorPrecedent]] = Field(default_factory=dict)
    audit_log: list[AuditLogEntry] = Field(default_factory=list)
    state_version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("playtest_group")
    @classmethod
    def normalize_playtest_group(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("npc_conversations")
    @classmethod
    def validate_npc_conversation_ids(
        cls, records: list[NpcConversationRecord]
    ) -> list[NpcConversationRecord]:
        if len({record.record_id for record in records}) != len(records):
            raise ValueError("NPC 对话记录 ID 不可重复。")
        earlier: dict[str, NpcConversationRecord] = {}
        for record in records:
            if record.reply_to_record_id is not None:
                parent = earlier.get(record.reply_to_record_id)
                if parent is None or parent.npc_id != record.npc_id or parent.created_at > record.created_at:
                    raise ValueError("NPC 回答必须接续同一人物先前登记的证言或约定。")
            earlier[record.record_id] = record
        return records

    def personal_npc_attitudes(self) -> dict[str, dict[str, str]]:
        """Replay only private Keeper receipts, never player-supplied structured actions."""
        current: dict[str, dict[str, str]] = {}
        for event in self.timeline:
            change = event.personal_npc_attitude
            if change is None:
                continue
            if (event.actor_type != ActorType.KEEPER or event.actor_id != self.keeper_id
                    or event.visibility_scope != VisibilityScope.KP_ONLY or event.visible_to
                    or event.event_type != EventType.MANUAL_ACTION or not event.is_authoritative
                    or not any(npc.npc_id == change.npc_id for npc in self.scenario.npcs)
                    or not any(p.actor_id == change.investigator_id for p in self.participants)):
                raise ValueError("个人态度记录必须来自主持人且仅限本案人物。")
            people = current.setdefault(change.npc_id, {})
            if change.previous != people.get(change.investigator_id) or change.previous == change.stance:
                raise ValueError("个人态度变更与上一条交往记录不符。")
            if change.stance is None:
                del people[change.investigator_id]
                if not people:
                    del current[change.npc_id]
            else:
                people[change.investigator_id] = change.stance
        return current

    @model_validator(mode="after")
    def validate_handout_deliveries(self) -> Self:
        from coc_runner.domain.scenario_handouts import delivered_pages

        validate_copy_history(self)
        validate_field_visits(self)
        validate_sightings(self)
        delivered_pages(self)
        return self

    @model_validator(mode="after")
    def validate_personal_npc_attitudes(self) -> Self:
        # Rollback restores a historical timeline but deliberately retains the whole audit trail.
        rolled_back = any(entry.action == AuditActionType.ROLLBACK for entry in self.audit_log)
        active_events = {event.event_id for event in self.timeline} if rolled_back else set()
        recorded = [
            (entry.details.get("event_id"), entry.subject_id, entry.details.get("investigator_id"),
             entry.details.get("stance"))
            for entry in self.audit_log
            if entry.action == AuditActionType.KEEPER_LIVE_CONTROL and entry.actor_id == self.keeper_id
            and entry.details.get("control_type") == "keeper_personal_npc_attitude"
            and (not rolled_back or entry.details.get("event_id") in active_events)
        ]
        changes = [
            (event.event_id, change.npc_id, change.investigator_id, change.stance)
            for event in self.timeline if (change := event.personal_npc_attitude) is not None
        ]
        if recorded != changes:
            raise ValueError("个人态度与主持人确认的交往记录不一致。")
        self.personal_npc_attitudes()
        return self

    @model_validator(mode="after")
    def validate_case_tie_keys(self) -> Self:
        source = self.scenario.authoring_source
        if not self.case_tie_keys and not (source and source.case_ties):
            return self
        humans = {p.actor_id for p in self.participants if p.kind == ParticipantKind.HUMAN}
        receipts = [
            event for event in self.timeline
            if event.event_type == EventType.MANUAL_ACTION and event.actor_type == ActorType.KEEPER
            and event.structured_payload.get("control_type") == "session_lifecycle"
            and event.structured_payload.get("from_status") == "planned"
            and event.structured_payload.get("to_status") == "active"
        ]
        if self.status == SessionStatus.PLANNED or not humans:
            if self.case_tie_keys or any("case_tie_keys" in event.structured_payload for event in receipts):
                raise ValueError("尚未开局或没有真人调查员，不能预先交付开场关系。")
            return self
        if (len(receipts) != 1 or receipts[0].visibility_scope != VisibilityScope.KP_ONLY
                or not receipts[0].is_authoritative or receipts[0].actor_id != self.keeper_id
                or receipts[0].visible_to
                or receipts[0].structured_payload.get("case_tie_keys") != self.case_tie_keys):
            raise ValueError("开场关系与主持人确认的接收记录不一致。")
        assigned = resolve_case_tie_keys(source.case_ties if source else (), self.case_tie_keys, humans)
        for actor, tie in assigned.items():
            track = tie.track_key
            if track is not None and track not in self.investigator_track_values.get(actor, {}):
                raise ValueError("开场关系对应的个人计量记录缺失。")
        return self

    @model_validator(mode="after")
    def validate_track_values(self) -> Self:
        if self.shared_track_values:
            source = self.scenario.authoring_source
            limits = {spec.key: spec.maximum for spec in source.shared_tracks} if source else {}
            if any(key not in limits or value > limits[key] for key, value in self.shared_track_values.items()):
                raise ValueError("全桌计量包含不存在的条目或越界数值。")
        if self.investigator_track_values:
            source = self.scenario.authoring_source
            allowed = {spec.key: spec.maximum for spec in source.investigator_tracks} if source else {}
            actors = {actor.actor_id for actor in self.participants if actor.kind == ParticipantKind.HUMAN}
            if any(actor not in actors or not values or len(values) > MAX_INVESTIGATOR_TRACKS
                   or any(key not in allowed or value > allowed[key] for key, value in values.items())
                   for actor, values in self.investigator_track_values.items()):
                raise ValueError("个人计量包含不存在的调查员、条目或越界数值。")
        return self

    @field_validator("npc_schedule")
    @classmethod
    def validate_npc_schedule_ids(cls, records: list[NpcScheduleEntry]) -> list[NpcScheduleEntry]:
        if len({record.schedule_id for record in records}) != len(records):
            raise ValueError("NPC 日程 ID 不能重复。")
        sources = [record.source_plan_id for record in records if record.source_plan_id is not None]
        if len(sources) != len(set(sources)):
            raise ValueError("同一模组日程不能重复载入。")
        return records

    @field_validator("timed_plot")
    @classmethod
    def validate_timed_plot_ids(cls, records: list[TimedPlotEntry]) -> list[TimedPlotEntry]:
        if len({record.plan_id for record in records}) != len(records):
            raise ValueError("同一模组固定事件不能重复载入。")
        return records

    @model_validator(mode="after")
    def validate_personal_timed_plot_receipts(self) -> Self:
        from coc_runner.domain.personal_decision import validate_personal_answers

        if self.timed_plot:
            # Authored days are relative to this case, not the campaign's first day or today's date.
            opening_day = 1
            if any(p.decision_group or p.memory_question for p in self.scenario.timed_plot):
                if self.campaign_world_memory_history:
                    opening_day = self.campaign_world_memory_history[-1].final_world_day
                for event in self.timeline:
                    if (event.is_authoritative and event.actor_type == ActorType.KEEPER
                            and event.structured_payload.get("control_type") in {
                                "keeper_world_time_initialized", "keeper_campaign_world_time_adopted",
                            }):
                        opening_day = event.structured_payload.get("game_day")
                        break
                if type(opening_day) is not int or opening_day < 1:
                    raise ValueError("个人抉择缺少本案开场日期。")
            if private_plot_scopes(self.scenario.timed_plot, opening_day=opening_day) != private_plot_scopes(self.timed_plot):
                raise ValueError("本案个人抉择或私人伏笔与固定事件的绑定不符。")
            if branch_scopes(self.scenario.timed_plot) != branch_scopes(self.timed_plot):
                raise ValueError("计量分支或接收范围与本案固定事件不一致。")
            source = self.scenario.authoring_source
            for entry in self.timed_plot:
                if entry.shared_branch and entry.shared_at_delivery is not None:
                    shared = entry.shared_branch.track(source.shared_tracks if source else ())
                    if entry.shared_at_delivery > shared.maximum:
                        raise ValueError("固定事件发布时的全桌计量超过上限。")
                if entry.track_branch:
                    track = entry.track_branch.track(source.investigator_tracks if source else ())
                    if any(value > track.maximum for value in entry.track_at_delivery.values()):
                        raise ValueError("固定事件的发布时计量超过上限。")
        receipts = [(actor, event_id) for entry in self.timed_plot for actor, event_id in entry.personal_receipts.items()]
        validate_personal_answers(self)
        validate_personal_memories(self)
        if not any(entry.individual_narration for entry in self.timed_plot):
            return self
        events = {event.event_id: event for event in self.timeline
                  if event.event_type == EventType.MANUAL_ACTION and event.actor_type == ActorType.KEEPER
                  and event.is_authoritative and event.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
                  and event.structured_payload.get("type") == TIMED_PLOT_PRIVATE_NARRATION}
        if len(events) != len(receipts) or len({event_id for _, event_id in receipts}) != len(receipts) or any(
            event_id not in events or events[event_id].visible_to != [actor] for actor, event_id in receipts
        ):
            raise ValueError("个人固定事件缺少与接收者一致的私密叙事回执。")
        return self

    @field_validator("npc_investigations")
    @classmethod
    def validate_npc_investigation_ids(cls, records: list[NpcInvestigation]) -> list[NpcInvestigation]:
        active = [npc for record in records if record.status == "pending" for npc in record.npc_ids]
        if len({record.task_id for record in records}) != len(records) or len(set(active)) != len(active):
            raise ValueError("NPC 调查编号重复，或同一人物已有进行中的任务。")
        sources = [record.source_plan_id for record in records if record.source_plan_id is not None]
        if len(set(sources)) != len(sources):
            raise ValueError("同一模组 NPC 查访方案不能重复登记。")
        return records

    @property
    def active_npc_searches(self) -> dict[str, NpcInvestigation]:
        """Both seats are occupied until a pause, cancellation or private roll."""
        return {npc: task for task in self.npc_investigations if task.status == "pending" for npc in task.npc_ids}

    @property
    def investigation_rule(self) -> InvestigationRule:
        if self.campaign_settings is None:
            return InvestigationRule.STANDARD
        return self.campaign_settings.confirmed_investigation_rule

    @model_validator(mode="after")
    def validate_investigation_promises(self) -> Self:
        from coc_runner.domain.npc_agenda import search_priorities
        from coc_runner.domain.npc_favor import validate_favors
        from coc_runner.domain.npc_arrival import validate_arrival_conversations
        from coc_runner.domain.npc_investigation_breaks import validate_investigation_breaks, validate_team_departures
        from coc_runner.domain.npc_midway import validate_midway_messages
        from coc_runner.domain.npc_letter import validate_letters
        from coc_runner.domain.npc_pledge import validate_personal_pledges
        from coc_runner.domain.npc_recognition import validate_recognition
        from coc_runner.domain.npc_encounters import validate_encounters

        search_priorities(self)
        validate_favors(self)
        validate_investigation_breaks(self)
        validate_team_departures(self)
        validate_midway_messages(self)
        validate_letters(self)
        validate_personal_pledges(self)
        validate_recognition(self)
        validate_encounters(self)
        validate_arrival_conversations(self)
        # Restored copies get a new session ID but keep their original events.
        linked = [r for r in self.npc_conversations if r.investigation_plan_id]
        has_statements = any(r.report_delivery for r in self.npc_conversations)
        briefings = [r for r in self.npc_conversations if r.briefed_clue_id]
        addresses = [r for r in self.npc_conversations if r.private_address]
        receipts = [
            event.event_id for event in self.timeline if event.actor_type == ActorType.KEEPER
            and (event.structured_payload.get("control_type") == "record_npc_approach"
                 or (event.structured_payload.get("control_type") == "record_npc_conversation"
                     and event.structured_payload.get("private_address") is True))
        ]
        if len(receipts) != len(addresses) or set(receipts) != {r.source_event_id for r in addresses}:
            raise ValueError("单独交谈与原始记录必须一一对应。")
        if not linked and not self.npc_investigations and not has_statements and not briefings and not addresses:
            return self
        plans = {p.plan_id: p for p in self.scenario.npc_investigation_plans if p.requires_witnessed_promise}
        evidence = {r.investigation_plan_id: r for r in linked}
        if len(evidence) != len(linked):
            raise ValueError("同一查访只能关联一条本场约定。")
        events = {event.event_id: event for event in self.timeline} if linked else {}
        origins = {self.session_id}
        if linked or has_statements or briefings or addresses:
            origins.update(event.structured_payload.get("original_session_id") for event in self.timeline
                           if event.event_type == EventType.IMPORT and event.actor_type == ActorType.SYSTEM
                           and isinstance(event.structured_payload.get("original_session_id"), str))
        if addresses:
            from coc_runner.domain.npc_approach import validate_approach_history
            from coc_runner.domain.npc_dialogue import validate_private_addresses

            validate_private_addresses(self, addresses, origins)
            validate_approach_history(self, addresses)
        if briefings:
            from coc_runner.domain.npc_dialogue import validate_clue_briefings

            validate_clue_briefings(self, briefings, origins)
        for key, record in evidence.items():
            event = events.get(record.source_event_id)
            if (key not in plans or plans[key].npc_id != record.npc_id
                    or record.source_session_id not in origins or event is None
                    or event.actor_type != ActorType.KEEPER or not event.is_authoritative
                    or event.event_type != EventType.MANUAL_ACTION or event.created_at != record.created_at
                    or event.visibility_scope != VisibilityScope.SHARED_SUBSET
                    or event.visible_to != record.heard_by_actor_ids
                    or event.structured_payload.get("npc_id") != record.npc_id
                    or event.structured_payload.get("control_type") not in {"record_npc_conversation", "resolve_npc_dialogue"}
                    or event.structured_payload.get("record_id", event.structured_payload.get("npc_conversation_record_id"))
                    != record.record_id):
                raise ValueError("查访约定缺少对应的人物、方案或现场对话记录。")
        for task in self.npc_investigations:
            if task.investigation_rule != self.investigation_rule:
                raise ValueError("NPC 查访检定与本团的检定约定不一致。")
            key = task.source_plan_id
            if key is None:
                check_independent_investigation(self.scenario.npc_investigation_plans, task, task.scene_id)
            else:
                plan = next((p for p in self.scenario.npc_investigation_plans if p.plan_id == key), None)
                if not plan or plan.scene_id != task.scene_id or task.partner_id != plan.partner_id or any(
                    getattr(task, name) != getattr(plan, name) for name in NpcInvestigationSpec.model_fields
                ):
                    raise ValueError("已登记查访与原方案不一致。")
                if key in plans and key not in evidence:
                    raise ValueError("已登记查访缺少执行人物的当面约定。")
        validate_investigation_sequence(self, origins=origins)
        return self

    @field_validator("campaign_world_memory_history")
    @classmethod
    def validate_campaign_world_memory_history(
        cls,
        values: list[CampaignWorldMemory],
    ) -> list[CampaignWorldMemory]:
        source_ids = [value.source_session_id for value in values]
        sequence_numbers = [value.campaign_sequence_number for value in values]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("campaign world memory source sessions must be unique")
        if len(sequence_numbers) != len(set(sequence_numbers)):
            raise ValueError("campaign world memory sequence numbers must be unique")
        if sequence_numbers != sorted(sequence_numbers):
            raise ValueError("campaign world memory history must be sequence ordered")
        return values

    @field_validator("campaign_thread_continuations")
    @classmethod
    def validate_campaign_thread_continuations(
        cls,
        values: list[CampaignThreadContinuationRecord],
    ) -> list[CampaignThreadContinuationRecord]:
        source_keys = [
            (value.source_session_id, value.source_objective_id) for value in values
        ]
        prompt_ids = [value.prompt_id for value in values]
        if len(source_keys) != len(set(source_keys)):
            raise ValueError("campaign thread continuation sources must be unique")
        if len(prompt_ids) != len(set(prompt_ids)):
            raise ValueError("campaign thread continuation prompt ids must be unique")
        return values

    @field_validator("location_states")
    @classmethod
    def validate_location_states(
        cls,
        values: dict[str, SessionLocationState],
    ) -> dict[str, SessionLocationState]:
        if any(scene_id != state.scene_id for scene_id, state in values.items()):
            raise ValueError("location state keys must match scene ids")
        return values

    @field_validator("rollback_invalidation_history")
    @classmethod
    def validate_rollback_invalidation_history(
        cls,
        values: list[RollbackInvalidationRecord],
    ) -> list[RollbackInvalidationRecord]:
        versions = [value.rollback_version for value in values]
        if len(versions) != len(set(versions)):
            raise ValueError("rollback invalidation history versions must be unique")
        if versions != sorted(versions):
            raise ValueError("rollback invalidation history must be version ordered")
        return values

    @model_validator(mode="after")
    def validate_participants(self) -> "SessionState":
        if any(
            action.review_status == ReviewStatus.INVALIDATED
            or action.invalidated_by_rollback_version is not None
            for action in self.draft_actions
        ):
            raise ValueError("invalidated draft actions belong in rollback history")
        if any(
            action.review_status == ReviewStatus.INVALIDATED
            or action.invalidated_by_rollback_version is not None
            for action in self.reviewed_actions
        ):
            raise ValueError("invalidated reviewed actions belong in rollback history")
        if any(
            action.invalidated_by_rollback_version is not None
            for action in self.authoritative_actions
        ):
            raise ValueError("invalidated authoritative actions belong in rollback history")
        actor_ids = [participant.actor_id for participant in self.participants]
        human_actor_ids = {
            participant.actor_id
            for participant in self.participants
            if participant.kind == ParticipantKind.HUMAN
        }
        if len(actor_ids) != len(set(actor_ids)):
            raise ValueError("participant actor_ids must be unique")
        if self.scenario_resolution is not None:
            validate_personal_epilogue_recipients(
                self.scenario_resolution.personal_epilogues, human_actor_ids - {self.keeper_id},
            )
        if any(actor not in human_actor_ids or len(entries) > 128
               or any(entry.actor_id != actor for entry in entries)
               for actor, entries in self.investigator_notebooks.items()):
            raise ValueError("私人调查笔记只能属于本团真人调查员，每人最多 128 条。")
        note_ids = [entry.note_id for entries in self.investigator_notebooks.values() for entry in entries]
        if len(note_ids) != len(set(note_ids)):
            raise ValueError("私人调查笔记 ID 不可重复。")
        validate_communication_state(self.notebook_share_requests, self.notebook_communications,
                                     self.investigator_notebooks, set(actor_ids), human_actor_ids)
        validate_citations(self, consultation_history(self))
        human_count = sum(participant.kind == ParticipantKind.HUMAN for participant in self.participants)
        ai_count = sum(participant.kind == ParticipantKind.AI for participant in self.participants)
        if human_count < 1 or human_count > 4:
            raise ValueError("sessions require between 1 and 4 human investigators")
        if ai_count > 4:
            raise ValueError("sessions support at most 4 AI investigators")
        if any(actor_id not in human_actor_ids for actor_id in self.participant_attendance):
            raise ValueError("participant attendance can reference only human investigators")
        if any(
            actor_id != attendance.actor_id
            for actor_id, attendance in self.participant_attendance.items()
        ):
            raise ValueError("participant attendance keys must match attendance actor_ids")
        scenario_scene_ids = {scene.scene_id for scene in self.scenario.scenes}
        if self.investigator_scenes:
            if set(self.investigator_scenes) != set(actor_ids):
                raise ValueError("split-party scenes must include every investigator exactly once")
            if any(
                scene.scene_id not in scenario_scene_ids
                for scene in self.investigator_scenes.values()
            ):
                raise ValueError("investigator scenes must reference current scenario scenes")
        unknown_location_scene_ids = set(self.location_states) - scenario_scene_ids
        if unknown_location_scene_ids:
            raise ValueError(
                "location states must reference current scenario scenes: "
                + ", ".join(sorted(unknown_location_scene_ids))
            )
        scenario_scene_titles = {
            scene.scene_id: " ".join(scene.title.split()).casefold()
            for scene in self.scenario.scenes
        }
        if any(
            " ".join(state.scene_title.split()).casefold()
            != scenario_scene_titles[state.scene_id]
            for state in self.location_states.values()
        ):
            raise ValueError("location state titles must match current scenario scenes")
        return self


class SessionParticipantSummary(BaseModel):
    actor_id: str
    display_name: str
    kind: ParticipantKind
    character: Character


class InvestigatorFollowUpEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str = Field(min_length=9, max_length=80, pattern=r"^session-[A-Za-z0-9._-]+$")
    actor_id: str = Field(min_length=1, max_length=80)
    previous_browser_join_allowed: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    sequence_number: int = Field(ge=2)


class InvestigatorView(BaseModel):
    session_id: str
    session_status: SessionStatus = SessionStatus.PLANNED
    playtest_group: str | None = None
    campaign_settings: CampaignSettings | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    viewer_id: str | None = None
    viewer_role: ViewerRole
    keeper_name: str
    language_preference: LanguagePreference
    scenario: ScenarioScaffold
    current_scene: SceneState
    participants: list[SessionParticipantSummary]
    participant_attendance: dict[str, ParticipantAttendanceView] = Field(
        default_factory=dict
    )
    visible_events: list[SessionEvent]
    visible_npc_conversations: list[VisibleNpcConversation] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    visible_investigator_notebooks: dict[str, list[InvestigatorNotebookEntry]] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    notebook_evidence_options: list[NotebookEvidenceSource] = Field(
        default_factory=list, exclude_if=lambda value: not value,
    )
    visible_notebook_shares: list[NotebookShareRecord] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    visible_notebook_communications: list[SharedNotebookExcerpt] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    notebook_share_targets: list[str] = Field(default_factory=list, exclude_if=lambda value: not value)
    npc_conversation_share_targets: list[str] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    visible_draft_actions: list[DraftAction]
    visible_reviewed_actions: list[ReviewedAction]
    visible_authoritative_actions: list[AuthoritativeAction] = Field(default_factory=list)
    keeper_rollback_invalidation_history: list[RollbackInvalidationRecord] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )
    own_private_state: CharacterSecrets | None = None
    own_character_state: SessionCharacterState | None = None
    own_case_tie: CaseTieBrief | None = Field(default=None, exclude_if=lambda value: value is None)
    own_investigator_tracks: list[InvestigatorTrackView] = Field(
        default_factory=list, exclude_if=lambda value: not value,
    )
    public_shared_tracks: list[InvestigatorTrackView] = Field(
        default_factory=list, exclude_if=lambda value: not value,
    )
    own_san_int_opportunities: list[SanIntOpportunity] = Field(
        default_factory=list, exclude_if=lambda value: not value,
    )
    visible_private_state_by_actor: dict[str, CharacterSecrets] = Field(default_factory=dict)
    visible_character_states_by_actor: dict[str, SessionCharacterState] = Field(default_factory=dict)
    combat_context: CombatContext | None = None
    chase_context: ChaseContext | None = None
    active_development_phase: InvestigatorDevelopmentPhase | None = None
    own_follow_up_sessions: list[InvestigatorFollowUpEntry] = Field(
        default_factory=list, exclude_if=lambda value: not value,
    )
    scenario_resolution: ScenarioResolutionView | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    continuity: SessionContinuityRecord | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    keeper_campaign_world_memory_history: list[CampaignWorldMemory] = Field(
        default_factory=list
    )
    keeper_campaign_thread_continuations: list[CampaignThreadContinuationRecord] = Field(
        default_factory=list
    )
    keeper_location_states: dict[str, SessionLocationState] = Field(
        default_factory=dict,
    )
    visible_location_states: list[VisibleLocationState] = Field(default_factory=list)
    behavior_memory_by_actor: dict[str, list[BehaviorPrecedent]] = Field(default_factory=dict)
    progress_state: ScenarioProgressState | None = None
    keeper_workflow: KeeperWorkflowState | None = None
    canonical_projection: CanonicalWorldProjection | None = None
    state_version: int
    updated_at: datetime


class SessionStartRequest(BaseModel):
    session_id: str | None = Field(
        default=None,
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    keeper_id: str | None = Field(default=None, min_length=1, max_length=80)
    keeper_name: str = Field(min_length=1, max_length=80)
    playtest_group: str | None = Field(default=None, max_length=80)
    campaign_settings: CampaignSettings | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    language_preference: LanguagePreference | None = None
    allow_test_mode_self_review: bool = False
    scenario: ScenarioScaffold
    participants: list[SessionParticipant]

    @model_validator(mode="after")
    def require_single_initial_inventory_source(self) -> "SessionStartRequest":
        if any(
            item.starting_inventory and item.imported_character_source_id
            for item in self.participants
        ):
            raise ValueError("导入人物卡的装备须在原人物卡中复核；开局物品栏请留空。")
        return self

    @field_validator("playtest_group")
    @classmethod
    def normalize_playtest_group(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class SessionStartResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    keeper_view: InvestigatorView


class InvestigatorRetirementDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    actor_id: str = Field(min_length=1, max_length=80)
    keeper_reason: str = Field(min_length=5, max_length=300)


class KeeperFollowUpSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator_id: str = Field(min_length=1, max_length=80)
    language_preference: LanguagePreference | None = None
    expected_state_version: int = Field(ge=1)
    previous_browser_join_allowed: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    scenario: ScenarioScaffold
    carryover_confirmed: bool
    retirements: list[InvestigatorRetirementDecision] = Field(default_factory=list, max_length=4)
    new_participants: list[SessionParticipant] = Field(default_factory=list, max_length=4)
    roster_change_confirmed: bool = False

    @model_validator(mode="after")
    def validate_roster_confirmation(self) -> "KeeperFollowUpSessionRequest":
        if any(
            item.starting_inventory and item.imported_character_source_id
            for item in self.new_participants
        ):
            raise ValueError("导入人物卡的装备须在原人物卡中复核；开局物品栏请留空。")
        if bool(self.retirements or self.new_participants) != self.roster_change_confirmed:
            raise ValueError("队伍变更须单独确认；没有变更时不要附带确认。")
        actor_ids = [item.actor_id for item in self.retirements] + [item.actor_id for item in self.new_participants]
        if len(actor_ids) != len(set(actor_ids)):
            raise ValueError("退场与新加入身份必须唯一且互不重叠。")
        return self


class KeeperFollowUpSessionResponse(BaseModel):
    message: str
    source_session_id: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    continuity: SessionContinuityRecord
    keeper_view: InvestigatorView


MAX_ACTION_CLUES = 4


class PlayerActionRequest(BaseModel):
    actor_id: str
    personal_answer_to: str | None = Field(
        default=None, strict=True, pattern=r"^event-[0-9a-f]{32}$", exclude_if=lambda v: v is None,
    )
    pledge_to_npc_id: str | None = Field(
        default=None, min_length=1, max_length=120, strict=True, exclude_if=lambda v: v is None,
    )
    favor_to_npc_id: str | None = Field(
        default=None, min_length=1, max_length=120, strict=True, exclude_if=lambda v: v is None,
    )
    observation_thread: str | None = Field(
        default=None, strict=True, pattern=r"^excerpt-[0-9a-f]{32}$", exclude_if=lambda value: value is None,
    )
    action_text: str = Field(min_length=1, max_length=1200)
    expected_state_version: int | None = Field(default=None, ge=1)
    npc_conversation_record_id: str | None = Field(
        default=None, min_length=1, max_length=80, exclude_if=lambda value: value is None
    )
    clue_id: str | None = Field(
        default=None, min_length=1, max_length=120, exclude_if=lambda value: value is None
    )
    show_to_npc_id: str | None = Field(
        default=None, min_length=1, max_length=120, strict=True, exclude_if=lambda value: value is None,
    )
    show_comparisons: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    comparison_clue_ids: list[Annotated[str, Field(min_length=1, max_length=120, strict=True)]] = Field(
        default_factory=list, max_length=MAX_ACTION_CLUES - 1, exclude_if=lambda value: not value,
    )
    archived_clue_key: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda value: value is None
    )
    travel_destination_scene_id: str | None = Field(
        default=None, min_length=1, max_length=120, strict=True, exclude_if=lambda value: value is None,
    )
    structured_action: dict[str, Any] = Field(default_factory=lambda: {"type": "free_text_action"})
    effects: ActionEffects | None = None
    rules_query_text: str | None = None
    deterministic_resolution_required: bool = False
    visibility_scope: VisibilityScope = VisibilityScope.PUBLIC
    visible_to: list[str] = Field(default_factory=list)
    rationale_summary: str | None = None
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_clue_comparison(self) -> Self:
        private_refs = sum(bool(value) for value in (
            self.observation_thread, self.pledge_to_npc_id, self.personal_answer_to, self.favor_to_npc_id,
        ))
        if self.favor_to_npc_id and self.clue_id and self.show_to_npc_id != self.favor_to_npc_id:
            raise ValueError("请明确把材料出示给受托人本人，或移除材料后再拜托。")
        if private_refs and (
            self.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or self.visible_to != [self.actor_id]
            or self.expected_state_version is None or not self.action_text.strip()
            or self.structured_action != {"type": "free_text_action"} or self.effects is not None
            or self.rules_query_text is not None or self.deterministic_resolution_required or self.rationale_summary is not None
            or (self.clue_id and not self.favor_to_npc_id) or self.npc_conversation_record_id
            or self.archived_clue_key or self.travel_destination_scene_id
            or private_refs > 1
        ):
            if self.personal_answer_to:
                raise ValueError("请只填写你自己的私下回应，不附带其他行动或结果。")
            if self.favor_to_npc_id:
                raise ValueError("请单独提交私下委托，不要同时许诺、引用旧话、转场或指定结果。")
            if self.pledge_to_npc_id:
                raise ValueError("请单独提交给在场人物的私下承诺，不附带其他材料或结果。")
            raise ValueError("引用对照记录时，请只填写本人的私密行动，不附带其他材料或结果。")
        if self.show_to_npc_id and (
            not self.clue_id or self.expected_state_version is None
            or self.archived_clue_key or self.npc_conversation_record_id or self.travel_destination_scene_id
        ):
            raise ValueError("只能当面出示本案线索，请勿同时引用旧案、证言或前往别处。")
        if self.show_comparisons != bool(self.show_to_npc_id and self.comparison_clue_ids):
            raise ValueError("请先核对出示对象，确认一并出示所选材料，或移除对照材料。")
        if self.comparison_clue_ids:
            if not self.clue_id or self.expected_state_version is None:
                raise ValueError("请先选定主要线索，并核对当前版本后再对照。")
            if len({self.clue_id, *self.comparison_clue_ids}) != 1 + len(self.comparison_clue_ids):
                raise ValueError("请用不同的材料进行对照，不能重复引用同一条线索。")
        return self


class PlayerActionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    grounding_degraded: bool = False
    authoritative_event: SessionEvent | None = None
    authoritative_action: AuthoritativeAction | None = None
    draft_action: DraftAction | None = None


class CompanionCheckSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    npc_id: str = Field(min_length=1, max_length=160)
    skill_value: int = Field(strict=True, ge=1, le=99)
    dice_modifier: int = Field(default=0, strict=True, ge=-2, le=2)
    allow_delegation: bool = Field(default=False, strict=True)
    confirmed: bool = Field(strict=True)

    @model_validator(mode="after")
    def require_consent(self) -> "CompanionCheckSpec":
        if not self.confirmed:
            raise ValueError("companion_confirmation_required")
        return self


class KeeperCheckPromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator_id: str
    target_actor_id: str
    source_player_action_id: str = Field(min_length=1, max_length=120)
    check_kind: Literal["skill", "attribute"]
    check_name: str = Field(min_length=1, max_length=80)
    companion: CompanionCheckSpec | None = None
    relief: CompanionCheckSpec | None = None
    difficulty: CheckDifficulty = CheckDifficulty.REGULAR
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    chase_action_point_cost: int = Field(default=1, ge=1, le=12)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_dice_modifiers(self) -> "KeeperCheckPromptRequest":
        if self.bonus_dice and self.penalty_dice:
            raise ValueError("bonus and penalty dice cannot both be nonzero")
        return self


class KeeperCheckPromptCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator_id: str
    expected_state_version: int = Field(ge=1)


class InvestigatorSkillCheckRequest(BaseModel):
    actor_id: str
    skill_name: str = Field(min_length=1, max_length=80)
    companion_choice: Literal["solo", "together", "delegate"] | None = None
    check_prompt_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    pushed: bool = False
    expected_state_version: int | None = Field(default=None, ge=1)
    source_player_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    language_preference: LanguagePreference | None = None


class InvestigatorSkillCheckResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    skill_name: str
    skill_value: int = Field(ge=0)
    pushed: bool = False
    roll: D100Roll
    success: bool
    development_mark_eligible: bool = False
    development_mark_added: bool = False
    development_mark_reason: str | None = None
    authoritative_event: SessionEvent | None = None
    authoritative_action: AuthoritativeAction | None = None


class CombinedSkillCheckSkillResult(BaseModel):
    skill_name: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=100)
    outcome: RollOutcome
    success: bool


class CombinedSkillDevelopmentMarkResult(BaseModel):
    skill_name: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=100)
    check_succeeded: bool
    development_mark_eligible: bool
    development_mark_added: bool
    development_mark_reason: str = Field(min_length=1, max_length=80)


class InvestigatorCombinedSkillCheckRequest(BaseModel):
    actor_id: str
    combined_skill_prompt_action_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    skill_names: list[str] = Field(default_factory=list, max_length=4)
    resolution_mode: CombinedSkillCheckResolutionMode | None = None
    keeper_instruction_confirmed: bool = False
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    expected_state_version: int | None = Field(default=None, ge=1)
    source_player_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    language_preference: LanguagePreference | None = None

    @field_validator("skill_names")
    @classmethod
    def normalize_combined_skill_names(cls, value: list[str]) -> list[str]:
        normalized = [str(skill_name).strip() for skill_name in value]
        if any(not skill_name or len(skill_name) > 80 for skill_name in normalized):
            raise ValueError("combined skill names must be 1-80 characters")
        if len({skill_name.casefold() for skill_name in normalized}) != len(normalized):
            raise ValueError("combined skill names must be unique")
        return normalized

    @model_validator(mode="after")
    def validate_combined_skill_request(self) -> "InvestigatorCombinedSkillCheckRequest":
        if self.bonus_dice and self.penalty_dice:
            raise ValueError("bonus_dice and penalty_dice cannot both be non-zero")
        if self.combined_skill_prompt_action_id is not None:
            if (
                self.skill_names
                or self.resolution_mode is not None
                or self.keeper_instruction_confirmed
                or self.bonus_dice
                or self.penalty_dice
                or self.source_player_action_id is not None
            ):
                raise ValueError(
                    "prompt-backed combined skill checks cannot override keeper-provided parameters"
                )
            return self
        if not 2 <= len(self.skill_names) <= 4:
            raise ValueError("combined skill checks require 2-4 skills")
        if self.resolution_mode is None:
            raise ValueError("combined skill checks require a resolution mode")
        return self


class InvestigatorCombinedSkillCheckResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    check_label: str
    resolution_mode: CombinedSkillCheckResolutionMode
    aggregate_target: int = Field(ge=1, le=100)
    skill_results: list[CombinedSkillCheckSkillResult] = Field(min_length=2, max_length=4)
    roll: D100Roll
    success: bool
    roll_count: int = Field(default=1, ge=1, le=1)
    keeper_instruction_confirmed: bool = True
    keeper_instruction_source: str = Field(min_length=1, max_length=80)
    player_parameters_locked: bool = False
    combined_skill_prompt_action_id: str | None = None
    development_mark_results: list[CombinedSkillDevelopmentMarkResult] = Field(
        default_factory=list,
        max_length=4,
    )
    authoritative_event: SessionEvent | None = None
    authoritative_action: AuthoritativeAction | None = None


class KeeperCombinedSkillCheckPromptRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    skill_names: list[str] = Field(min_length=2, max_length=4)
    resolution_mode: CombinedSkillCheckResolutionMode
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @field_validator("skill_names")
    @classmethod
    def normalize_combined_skill_names(cls, value: list[str]) -> list[str]:
        normalized = [str(skill_name).strip() for skill_name in value]
        if any(not skill_name or len(skill_name) > 80 for skill_name in normalized):
            raise ValueError("combined skill names must be 1-80 characters")
        if len({skill_name.casefold() for skill_name in normalized}) != len(normalized):
            raise ValueError("combined skill names must be unique")
        return normalized

    @model_validator(mode="after")
    def validate_combined_skill_modifier(self) -> "KeeperCombinedSkillCheckPromptRequest":
        if self.bonus_dice and self.penalty_dice:
            raise ValueError("bonus_dice and penalty_dice cannot both be non-zero")
        return self


class KeeperCombinedSkillCheckPromptResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    source_player_action_id: str
    combined_skill_prompt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperCombinedSkillCheckPromptCancelRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class KeeperCombinedSkillCheckPromptCancelResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    combined_skill_prompt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperOpposedCheckPromptRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    actor_check_kind: OpposedCheckReferenceKind
    actor_check_name: str = Field(min_length=1, max_length=80)
    opponent_label: str = Field(min_length=1, max_length=80)
    opponent_goal: str = Field(min_length=1, max_length=300)
    opponent_target_value: int = Field(ge=1, le=999)
    actor_bonus_dice: int = Field(default=0, ge=0, le=2)
    actor_penalty_dice: int = Field(default=0, ge=0, le=2)
    opponent_bonus_dice: int = Field(default=0, ge=0, le=2)
    opponent_penalty_dice: int = Field(default=0, ge=0, le=2)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @field_validator("actor_check_name", "opponent_label", "opponent_goal")
    @classmethod
    def normalize_opposed_check_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("opposed check labels must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_opposed_check_modifiers(self) -> "KeeperOpposedCheckPromptRequest":
        if self.actor_bonus_dice and self.actor_penalty_dice:
            raise ValueError("actor bonus and penalty dice cannot both be non-zero")
        if self.opponent_bonus_dice and self.opponent_penalty_dice:
            raise ValueError("opponent bonus and penalty dice cannot both be non-zero")
        return self


class KeeperOpposedCheckPromptResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    source_player_action_id: str
    opposed_check_prompt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperOpposedCheckPromptCancelRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class KeeperOpposedCheckPromptCancelResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    opposed_check_prompt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorPromptedOpposedCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1, max_length=80)
    opposed_check_prompt_action_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorPromptedOpposedCheckResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_check_kind: OpposedCheckReferenceKind
    actor_check_name: str
    actor_check_label: str
    actor_target_value: int = Field(ge=1)
    actor_goal: str
    opponent_label: str
    opponent_goal: str
    opponent_target_value: int = Field(ge=1)
    actor_bonus_dice: int = Field(ge=0, le=2)
    actor_penalty_dice: int = Field(ge=0, le=2)
    opponent_bonus_dice: int = Field(ge=0, le=2)
    opponent_penalty_dice: int = Field(ge=0, le=2)
    roll: D100Roll
    opponent_roll: D100Roll
    resolution: OpposedCheckResolution
    success: bool
    roll_count: int = Field(default=2, ge=2, le=2)
    keeper_instruction_source: str = "persisted_keeper_prompt"
    player_parameters_locked: bool = True
    stalemate_recheck_required: bool = False
    keeper_follow_up_required: bool = False
    opposed_check_prompt_action_id: str
    development_mark_eligible: bool = False
    development_mark_added: bool = False
    development_mark_reason: str | None = None
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorAttributeCheckRequest(BaseModel):
    actor_id: str
    check_prompt_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    attribute_name: str = Field(min_length=1, max_length=80)
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    pushed: bool = False
    expected_state_version: int | None = Field(default=None, ge=1)
    source_player_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    language_preference: LanguagePreference | None = None


class InvestigatorAttributeCheckResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    attribute_name: str
    attribute_value: int = Field(ge=1, le=99)
    pushed: bool = False
    roll: D100Roll
    success: bool
    authoritative_event: SessionEvent | None = None
    authoritative_action: AuthoritativeAction | None = None


class InvestigatorPushCheckRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    rule_check_receipt_action_id: str = Field(min_length=1, max_length=120)
    justification: str = Field(min_length=3, max_length=300)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorPushCheckRequestResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    rule_check_receipt_action_id: str
    push_request_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


def _validate_clue_share_scene_ids(value: list[str]) -> list[str]:
    if any(not item.strip() or item != item.strip() or len(item) > 120 for item in value):
        raise ValueError("clue_share_scene_introduction_invalid")
    if len(value) != len(set(value)):
        raise ValueError("clue_share_scene_introduction_duplicate")
    return value


class InvestigatorClueShareRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    clue_id: str = Field(min_length=1, max_length=120)
    target_actor_ids: list[str] = Field(min_length=1, max_length=3)
    requested_scene_introduction_ids: list[str] | None = Field(default=None, max_length=12)
    share_note: str | None = Field(default=None, max_length=300)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None

    @field_validator("requested_scene_introduction_ids")
    @classmethod
    def validate_requested_scene_ids(cls, value: list[str] | None) -> list[str] | None:
        return _validate_clue_share_scene_ids(value) if value is not None else None

    @model_validator(mode="after")
    def normalize_clue_share_request(self) -> "InvestigatorClueShareRequest":
        normalized_targets: list[str] = []
        for raw_actor_id in self.target_actor_ids:
            actor_id = raw_actor_id.strip()
            if not actor_id:
                continue
            if actor_id == self.actor_id:
                raise ValueError("clue share targets cannot include the requesting actor")
            if actor_id not in normalized_targets:
                normalized_targets.append(actor_id)
        if not normalized_targets:
            raise ValueError("clue share requests require at least one target actor")
        self.target_actor_ids = normalized_targets
        self.share_note = (self.share_note or "").strip() or None
        if self.requested_scene_introduction_ids and self.expected_state_version is None:
            raise ValueError("clue_share_scene_introduction_request_requires_current_version")
        return self


class InvestigatorClueShareRequestResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    clue_id: str
    target_actor_ids: list[str]
    clue_share_request_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperClueShareDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class KeeperClueShareDecisionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    decision: KeeperClueShareDecision
    keeper_note: str | None = Field(default=None, max_length=300)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None
    scene_introduction_ids: list[str] = Field(default_factory=list, max_length=12)
    scene_introductions_confirmed: bool = Field(default=False, strict=True)
    remote_contact_channel: ClueContactChannel | None = None
    remote_contact_confirmed: bool = Field(default=False, strict=True)

    @field_validator("scene_introduction_ids")
    @classmethod
    def validate_scene_introduction_ids(cls, value: list[str]) -> list[str]:
        return _validate_clue_share_scene_ids(value)

    @model_validator(mode="after")
    def validate_scene_introduction_confirmation(self) -> "KeeperClueShareDecisionRequest":
        if bool(self.scene_introduction_ids) != self.scene_introductions_confirmed:
            raise ValueError("clue_share_scene_introduction_confirmation_required")
        if self.scene_introduction_ids and (
            self.decision != KeeperClueShareDecision.APPROVE or self.expected_state_version is None
        ):
            raise ValueError("clue_share_scene_introduction_requires_current_approval")
        return self

    @model_validator(mode="after")
    def validate_remote_contact_confirmation(self) -> "KeeperClueShareDecisionRequest":
        if (self.remote_contact_channel is not None) != self.remote_contact_confirmed or (
            self.remote_contact_confirmed
            and (self.decision != KeeperClueShareDecision.APPROVE or self.expected_state_version is None)
        ):
            raise ValueError("clue_share_remote_contact_required")
        return self

    @field_validator("keeper_note")
    @classmethod
    def normalize_keeper_note(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class KeeperClueShareDecisionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    clue_share_request_action_id: str
    decision: KeeperClueShareDecision
    clue: ScenarioClue
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperPushCheckDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class KeeperPushCheckDecisionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    decision: KeeperPushCheckDecision
    failure_consequence: str | None = Field(default=None, max_length=300)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_keeper_push_decision(self) -> "KeeperPushCheckDecisionRequest":
        consequence = (self.failure_consequence or "").strip()
        if self.decision == KeeperPushCheckDecision.APPROVE and not consequence:
            raise ValueError("approved pushed checks require a failure consequence")
        self.failure_consequence = consequence or None
        return self


class KeeperPushCheckDecisionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    push_request_action_id: str
    decision: KeeperPushCheckDecision
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperPushCheckAuthorizationCancelRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None


class KeeperPushCheckAuthorizationCancelResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    push_authorization_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorPushedCheckExecutionRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    push_authorization_action_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorPushedCheckExecutionResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    check_kind: Literal["skill", "attribute"]
    check_label: str
    target_value: int = Field(ge=1)
    failure_consequence: str
    rule_check_receipt_action_id: str
    push_request_action_id: str
    push_authorization_action_id: str
    roll: D100Roll
    success: bool
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorCompanionReliefRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    actor_id: str = Field(min_length=1, max_length=80)
    rule_check_receipt_action_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    confirmed: bool

    @model_validator(mode="after")
    def require_confirmation(self) -> "InvestigatorCompanionReliefRequest":
        if not self.confirmed:
            raise ValueError("relief_confirmation_required")
        return self


class InvestigatorLuckSpendRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    rule_check_receipt_action_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorLuckSpendResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    check_kind: Literal["skill", "attribute"]
    check_label: str
    target_value: int = Field(ge=1)
    original_roll_total: int = Field(ge=1, le=100)
    effective_roll_total: int = Field(ge=1, le=100)
    luck_spent: int = Field(ge=1, le=99)
    previous_luck: int = Field(ge=1, le=99)
    current_luck: int = Field(ge=0, le=98)
    rule_check_receipt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorOpposedCheckRequest(BaseModel):
    actor_id: str
    actor_label: str = Field(min_length=1, max_length=80)
    actor_target_value: int = Field(ge=1)
    opponent_label: str = Field(min_length=1, max_length=80)
    opponent_target_value: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorOpposedCheckResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_label: str
    actor_target_value: int = Field(ge=1)
    opponent_label: str
    opponent_target_value: int = Field(ge=1)
    roll: D100Roll
    opponent_roll: D100Roll
    resolution: OpposedCheckResolution
    success: bool


class InvestigatorMeleeAttackRequest(BaseModel):
    actor_id: str
    target_actor_id: str = Field(min_length=1, max_length=80)
    attack_label: str = Field(min_length=1, max_length=80)
    attack_target_value: int = Field(ge=1)
    defense_mode: AttackDefenseMode
    defense_label: str = Field(min_length=1, max_length=80)
    defense_target_value: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorMeleeAttackResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    target_actor_name: str
    attack_label: str
    attack_target_value: int = Field(ge=1)
    defense_mode: AttackDefenseMode
    defense_label: str
    defense_target_value: int = Field(ge=1)
    roll: D100Roll
    defender_roll: D100Roll
    opposed_resolution: OpposedCheckResolution
    attack_resolution: AttackResolution
    success: bool


class InvestigatorRangedAttackRequest(BaseModel):
    actor_id: str
    target_actor_id: str = Field(min_length=1, max_length=80)
    attack_label: str = Field(min_length=1, max_length=80)
    attack_target_value: int = Field(ge=1)
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    modifier_label: str = Field(default="normal", min_length=1, max_length=40)
    language_preference: LanguagePreference | None = None


class InvestigatorRangedAttackResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    target_actor_name: str
    attack_label: str
    attack_target_value: int = Field(ge=1)
    modifier_label: str
    roll: D100Roll
    attack_resolution: AttackResolution
    success: bool


class InvestigatorDamageResolutionRequest(BaseModel):
    actor_id: str
    target_actor_id: str = Field(min_length=1, max_length=80)
    damage_expression: str = Field(min_length=1, max_length=40)
    damage_bonus_expression: str | None = Field(default=None, max_length=40)
    armor_value: int = Field(default=0, ge=0, le=99)
    skip_hit_location: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator("damage_expression", "damage_bonus_expression")
    @classmethod
    def _normalize_damage_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class InvestigatorDamageResolutionResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    target_actor_name: str
    damage_expression: str
    damage_bonus_expression: str | None = None
    armor_value: int = Field(ge=0, le=99)
    raw_damage: int = Field(ge=0)
    armor_absorbed: int = Field(ge=0)
    final_damage: int = Field(ge=0)
    hp_before: int = Field(ge=0)
    hp_after: int = Field(ge=0)
    hit_location_status: HitLocationStatus
    hit_location_roll: int | None = Field(default=None, ge=1, le=20)
    hit_location: HitLocation | None = None
    heavy_wound: bool = False
    heavy_wound_threshold: int = Field(ge=1)
    is_unconscious: bool = False
    is_dying: bool = False
    is_stable: bool = False
    rescue_window_open: bool = False
    death_confirmed: bool = False
    fatal_risk: bool = False
    kp_follow_up_required: bool = False


class InvestigatorFirstAidRequest(BaseModel):
    actor_id: str
    target_actor_id: str = Field(min_length=1, max_length=80)
    skill_name: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorFirstAidResponse(BaseModel):
    message: str
    receipt_event_id: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    target_actor_name: str
    skill_name: str
    skill_value: int = Field(ge=0)
    roll: D100Roll
    success: bool
    before_state_label: str
    after_state_label: str
    is_unconscious: bool = False
    is_dying: bool = False
    is_stable: bool = False
    rescue_window_open: bool = False
    death_confirmed: bool = False
    combat_action_consumed: bool = False
    combat_round_number: int | None = Field(default=None, ge=1)


class StartCombatContextRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    starting_actor_id: str | None = Field(default=None, min_length=1, max_length=80)
    npc_actor_ids: list[str] = Field(default_factory=list, max_length=8)
    participant_npc_distance_feet: dict[str, dict[str, int]] = Field(
        default_factory=dict,
        max_length=8,
    )
    npc_distance_feet: dict[str, int] = Field(
        default_factory=dict,
        max_length=8,
        exclude=True,
    )
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def normalize_npc_actor_ids(self) -> "StartCombatContextRequest":
        normalized = [npc_id.strip() for npc_id in self.npc_actor_ids]
        if any(not npc_id for npc_id in normalized):
            raise ValueError("combat npc actor ids must not be blank")
        if len(normalized) != len(set(normalized)):
            raise ValueError("combat npc actor ids must be unique")
        self.npc_actor_ids = normalized
        normalized_distances = {
            str(npc_id).strip(): int(distance)
            for npc_id, distance in self.npc_distance_feet.items()
        }
        if any(not npc_id for npc_id in normalized_distances):
            raise ValueError("combat npc distance ids must not be blank")
        if any(npc_id not in normalized for npc_id in normalized_distances):
            raise ValueError("combat npc distances must reference selected npc ids")
        if any(not 0 <= distance <= 12000 for distance in normalized_distances.values()):
            raise ValueError("combat npc distances must be between 0 and 12000 feet")
        self.npc_distance_feet = normalized_distances
        normalized_pair_distances = {
            str(actor_id).strip(): {
                str(npc_id).strip(): int(distance)
                for npc_id, distance in npc_distances.items()
            }
            for actor_id, npc_distances in self.participant_npc_distance_feet.items()
        }
        if self.npc_distance_feet and normalized_pair_distances:
            raise ValueError("combat start cannot contain both distance schemas")
        if any(not actor_id for actor_id in normalized_pair_distances):
            raise ValueError("combat distance participant ids must not be blank")
        if any(
            len(npc_distances) > 8
            for npc_distances in normalized_pair_distances.values()
        ):
            raise ValueError("combat participant distances cannot exceed eight NPCs")
        if any(
            not npc_id or npc_id not in normalized
            for npc_distances in normalized_pair_distances.values()
            for npc_id in npc_distances
        ):
            raise ValueError("combat distances must reference selected npc ids")
        if any(
            not 0 <= distance <= 12000
            for npc_distances in normalized_pair_distances.values()
            for distance in npc_distances.values()
        ):
            raise ValueError("combat distances must be between 0 and 12000 feet")
        self.participant_npc_distance_feet = normalized_pair_distances
        return self


class StartCombatContextResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    combat_context: CombatContext
    receipt_event_id: str | None = None


class KeeperCombatNpcDistanceRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    participant_actor_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    distance_feet: int = Field(ge=0, le=12000)
    expected_state_version: int = Field(ge=1)
    distance_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperCombatNpcDistanceResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    participant_actor_id: str
    participant_actor_name: str
    npc_id: str
    distance_feet: int = Field(ge=0, le=12000)
    aim_cleared: bool = False
    combat_context: CombatContext


class KeeperCombatSweepTransitionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    shooter_actor_id: str = Field(min_length=1, max_length=120)
    first_target_actor_id: str = Field(min_length=1, max_length=120)
    second_target_actor_id: str = Field(min_length=1, max_length=120)
    distance_feet: int = Field(ge=0, le=12000)
    expected_state_version: int = Field(ge=1)
    distance_confirmed: bool = False
    within_sweep_arc_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperCombatSweepTransitionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    shooter_actor_id: str
    shooter_actor_name: str
    first_target_actor_id: str
    first_target_actor_name: str
    second_target_actor_id: str
    second_target_actor_name: str
    distance_feet: int = Field(ge=0, le=12000)
    transition_rounds: int = Field(ge=0, le=4000)
    combat_context: CombatContext


class InvestigatorNpcMeleeAttackRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    weapon_id: str | None = Field(default=None, min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorNpcMeleeAttackDeclarationResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    pending_attack: PendingInvestigatorNpcMeleeAttack
    combat_context: CombatContext
    receipt_event_id: str | None = None


class InvestigatorNpcFightingManeuverRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    effect: FightingManeuverEffect
    subject_label: str | None = Field(default=None, min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @field_validator("subject_label", mode="before")
    @classmethod
    def normalize_subject_label(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_subject_shape(self) -> "InvestigatorNpcFightingManeuverRequest":
        if self.effect == FightingManeuverEffect.DISARM:
            if self.subject_label is None:
                raise ValueError("缴械战技必须注明要打落的公开物件。")
        elif self.subject_label is not None:
            raise ValueError("只有缴械战技可以填写目标物件。")
        return self


class InvestigatorNpcFightingManeuverDeclarationResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    pending_maneuver: PendingInvestigatorNpcFightingManeuver
    combat_context: CombatContext
    receipt_event_id: str | None = None


class KeeperNpcFightingManeuverDefenseRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    defense_mode: AttackDefenseMode
    expected_state_version: int = Field(ge=1)
    response_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcFightingManeuverDefenseResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    attacker_actor_id: str
    attacker_actor_name: str
    target_npc_id: str
    target_npc_name: str
    effect: FightingManeuverEffect
    effect_label: str
    subject_label: str | None = None
    attack_label: str
    attack_target_value: int = Field(ge=1)
    actor_build: int
    target_build: int
    build_difference: int = Field(ge=0)
    penalty_dice: int = Field(ge=0, le=2)
    attack_penalty_dice: int = Field(default=0, ge=0, le=2)
    defense_mode: AttackDefenseMode
    defense_label: str
    defense_target_value: int = Field(ge=1)
    roll: D100Roll
    defender_roll: D100Roll
    maneuver_resolution: FightingManeuverResolution
    effect_applied: bool = False
    applied_effect: NpcFightingManeuverEffectState | None = None
    damage_target_id: str | None = None
    damage_target_name: str | None = None
    damage_expression: str | None = None
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = None
    kp_follow_up_required: bool = False
    combat_context: CombatContext


class KeeperNpcFightingManeuverEffectClearRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    effect_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    removal_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcFightingManeuverEffectClearResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    removed_effect: NpcFightingManeuverEffectState
    npc_state: NpcRuntimeState


class KeeperInvestigatorFightingManeuverEffectClearRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    actor_id: str = Field(min_length=1, max_length=80)
    effect_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    removal_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperInvestigatorFightingManeuverEffectClearResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_id: str
    actor_name: str
    removed_effect: FightingManeuverEffectState
    character_state: SessionCharacterState


class KeeperNpcMeleeDefenseRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    defense_mode: AttackDefenseMode
    expected_state_version: int = Field(ge=1)
    response_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcMeleeDefenseResponse(BaseModel):
    message: str
    session_id: str
    receipt_event_id: str | None = None
    state_version: int
    language_preference: LanguagePreference
    attacker_actor_id: str
    attacker_actor_name: str
    target_npc_id: str
    target_npc_name: str
    weapon_id: str | None = None
    weapon_name: str
    attack_label: str
    attack_target_value: int = Field(ge=1)
    defense_mode: AttackDefenseMode
    defense_label: str
    defense_target_value: int = Field(ge=1)
    roll: D100Roll
    defender_roll: D100Roll
    attack_resolution: AttackResolution
    success: bool
    damage_target_id: str | None = None
    damage_target_name: str | None = None
    damage_expression: str | None = None
    damage_bonus_mode: MeleeDamageBonusMode = MeleeDamageBonusMode.FULL
    impaling: bool = False
    extreme_damage_applied: bool = False
    impaling_extra_damage_applied: bool = False
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = None
    target_defeated: bool = False
    kp_follow_up_required: bool = False
    combat_context: CombatContext


class InvestigatorNpcFirearmAttackRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    weapon_id: str = Field(min_length=1, max_length=120)
    shot_count: int = Field(default=1, ge=1, le=20)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorNpcAutomaticFireAttackRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    weapon_id: str = Field(min_length=1, max_length=120)
    firing_mode: FirearmFiringMode
    rounds_to_fire: int = Field(ge=1, le=500)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_automatic_mode(self) -> "InvestigatorNpcAutomaticFireAttackRequest":
        if self.firing_mode == FirearmFiringMode.DISCRETE:
            raise ValueError("自动射击请求必须选择短点射或全自动模式。")
        return self


class AutomaticFireSweepTargetAllocation(BaseModel):
    target_npc_id: str = Field(min_length=1, max_length=120)
    rounds_to_fire: int = Field(ge=3, le=500)


class InvestigatorNpcAutomaticFireSweepRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    weapon_id: str = Field(min_length=1, max_length=120)
    targets: list[AutomaticFireSweepTargetAllocation] = Field(
        min_length=2,
        max_length=8,
    )
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_unique_targets(self) -> "InvestigatorNpcAutomaticFireSweepRequest":
        target_ids = [target.target_npc_id for target in self.targets]
        if len(target_ids) != len(set(target_ids)):
            raise ValueError("一次多目标扫射不能重复选择同一目标。")
        return self


class FirearmShotResolution(BaseModel):
    shot_number: int = Field(ge=1, le=20)
    roll: D100Roll
    success: bool
    malfunctioned: bool = False
    final_damage: int = Field(default=0, ge=0)


class AutomaticFireVolleyResolution(BaseModel):
    volley_number: int = Field(ge=1, le=500)
    bullets_fired: int = Field(ge=1, le=500)
    roll: D100Roll | None = None
    required_outcome: RollOutcome | None = None
    bonus_dice: int = Field(default=0, ge=0, le=2)
    penalty_dice: int = Field(default=0, ge=0, le=2)
    difficulty_increases: int = Field(default=0, ge=0)
    impossible: bool = False
    success: bool = False
    malfunctioned: bool = False
    bullets_hit: int = Field(default=0, ge=0, le=500)
    impaling_bullets: int = Field(default=0, ge=0, le=500)
    final_damage: int = Field(default=0, ge=0)


class InvestigatorNpcFirearmAttackResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_npc_id: str
    target_npc_name: str
    weapon_id: str
    weapon_name: str
    skill_name: str
    skill_value: int = Field(ge=1, le=100)
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    required_outcome: RollOutcome
    roll: D100Roll
    shots_requested: int = Field(ge=1, le=20)
    shots_fired: int = Field(ge=1, le=20)
    shot_results: list[FirearmShotResolution] = Field(min_length=1, max_length=20)
    aim_bonus_used: bool = False
    multiple_shot_penalty_applied: bool = False
    success: bool
    malfunctioned: bool = False
    ammo_remaining: int = Field(ge=0, le=500)
    damage_expression: str | None = None
    damage_range_maximum_yards: int | None = Field(default=None, ge=1, le=5000)
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str
    target_defeated: bool = False


class InvestigatorNpcAutomaticFireAttackResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_npc_id: str
    target_npc_name: str
    weapon_id: str
    weapon_name: str
    skill_name: str
    skill_value: int = Field(ge=1, le=100)
    firing_mode: FirearmFiringMode
    rounds_requested: int = Field(ge=1, le=500)
    rounds_fired: int = Field(ge=1, le=500)
    volley_capacity: int = Field(ge=3, le=10)
    volley_results: list[AutomaticFireVolleyResolution] = Field(
        min_length=1,
        max_length=500,
    )
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    base_required_outcome: RollOutcome
    aim_bonus_used: bool = False
    success: bool
    malfunctioned: bool = False
    hit_count: int = Field(default=0, ge=0, le=500)
    impaling_hit_count: int = Field(default=0, ge=0, le=500)
    ammo_remaining: int = Field(ge=0, le=500)
    damage_expression: str | None = None
    damage_range_maximum_yards: int | None = Field(default=None, ge=1, le=5000)
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str
    target_defeated: bool = False


class AutomaticFireSweepTargetResolution(BaseModel):
    target_npc_id: str
    target_npc_name: str
    rounds_allocated: int = Field(ge=3, le=500)
    transition_distance_feet_before: int = Field(default=0, ge=0, le=12000)
    transition_rounds_before: int = Field(default=0, ge=0, le=4000)
    rounds_fired: int = Field(default=0, ge=0, le=500)
    volley_results: list[AutomaticFireVolleyResolution] = Field(
        default_factory=list,
        max_length=500,
    )
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    base_required_outcome: RollOutcome
    hit_count: int = Field(default=0, ge=0, le=500)
    impaling_hit_count: int = Field(default=0, ge=0, le=500)
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str
    target_defeated: bool = False
    skipped_reason: str | None = Field(default=None, max_length=120)


class InvestigatorNpcAutomaticFireSweepResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    weapon_id: str
    weapon_name: str
    skill_name: str
    skill_value: int = Field(ge=1, le=100)
    allocated_rounds: int = Field(ge=6, le=500)
    planned_transition_rounds: int = Field(ge=0, le=500)
    transition_rounds_wasted: int = Field(ge=0, le=500)
    rounds_expended: int = Field(ge=1, le=500)
    volley_capacity: int = Field(ge=3, le=10)
    target_results: list[AutomaticFireSweepTargetResolution] = Field(
        min_length=2,
        max_length=8,
    )
    aim_bonus_used: bool = False
    success: bool
    malfunctioned: bool = False
    hit_count: int = Field(default=0, ge=0, le=500)
    impaling_hit_count: int = Field(default=0, ge=0, le=500)
    ammo_remaining: int = Field(ge=0, le=500)
    final_damage: int = Field(default=0, ge=0)


class InvestigatorFirearmAimRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    weapon_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorFirearmAimResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    target_npc_id: str
    target_npc_name: str
    weapon_id: str
    weapon_name: str


class InvestigatorFirearmReloadRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    weapon_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorFirearmReloadResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    weapon_id: str
    weapon_name: str
    rounds_loaded: int = Field(ge=1, le=500)
    loaded_ammo: int = Field(ge=1, le=500)
    reserve_ammo: int = Field(ge=0, le=5000)


class KeeperNpcAttackDeclarationRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    target_actor_id: str = Field(min_length=1, max_length=80)
    attack_mode: NpcAttackMode = NpcAttackMode.MELEE
    shot_count: int = Field(default=1, ge=1, le=20)
    firing_mode: FirearmFiringMode = FirearmFiringMode.DISCRETE
    automatic_rounds: int | None = Field(default=None, ge=1, le=500)
    expected_state_version: int = Field(ge=1)
    declaration_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_firearm_mode(self) -> "KeeperNpcAttackDeclarationRequest":
        if self.attack_mode != NpcAttackMode.FIREARM:
            if (
                self.firing_mode != FirearmFiringMode.DISCRETE
                or self.automatic_rounds is not None
            ):
                raise ValueError("NPC 近战攻击不能携带自动射击字段。")
            return self
        if self.firing_mode == FirearmFiringMode.DISCRETE:
            if self.automatic_rounds is not None:
                raise ValueError("NPC 单发/半自动攻击不能携带自动射击弹数。")
        elif self.shot_count != 1 or self.automatic_rounds is None:
            raise ValueError("NPC 自动射击必须声明短点射或全自动弹数。")
        return self


class KeeperNpcAttackDeclarationResponse(BaseModel):
    message: str
    session_id: str
    receipt_event_id: str | None = None
    state_version: int
    language_preference: LanguagePreference
    pending_attack: PendingNpcAttack
    combat_context: CombatContext


class KeeperNpcAutomaticFireSweepTargetAllocation(BaseModel):
    target_actor_id: str = Field(min_length=1, max_length=80)
    rounds_to_fire: int = Field(ge=3, le=500)


class KeeperNpcAutomaticFireSweepDeclarationRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    targets: list[KeeperNpcAutomaticFireSweepTargetAllocation] = Field(
        min_length=2,
        max_length=4,
    )
    expected_state_version: int = Field(ge=1)
    declaration_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_unique_targets(
        self,
    ) -> "KeeperNpcAutomaticFireSweepDeclarationRequest":
        target_ids = [target.target_actor_id for target in self.targets]
        if len(target_ids) != len(set(target_ids)):
            raise ValueError("一次 NPC 多目标扫射不能重复选择同一调查员。")
        return self


class KeeperNpcAutomaticFireSweepDeclarationResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    pending_attack: PendingNpcAttack
    combat_context: CombatContext


class KeeperNpcAutomaticFireSweepProxyResponseRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    response_mode: FirearmDefenseChoice
    expected_state_version: int = Field(ge=1)
    absence_and_proxy_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcFightingManeuverDeclarationRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    target_actor_id: str = Field(min_length=1, max_length=80)
    effect: FightingManeuverEffect
    subject_label: str | None = Field(default=None, min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    declaration_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator("subject_label", mode="before")
    @classmethod
    def normalize_subject_label(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_subject_shape(self) -> "KeeperNpcFightingManeuverDeclarationRequest":
        if self.effect == FightingManeuverEffect.DISARM:
            if self.subject_label is None:
                raise ValueError("NPC 缴械战技必须注明要打落的公开物件。")
        elif self.subject_label is not None:
            raise ValueError("只有缴械战技可以填写目标物件。")
        return self


class KeeperNpcFightingManeuverDeclarationResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    pending_maneuver: PendingNpcFightingManeuver
    combat_context: CombatContext


class KeeperNpcFirearmReloadRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    reload_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcFirearmAimRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    target_actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    aim_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcFirearmAimResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    target_actor_id: str
    target_actor_name: str
    weapon_id: str
    weapon_name: str
    combat_context: CombatContext


class KeeperNpcFirearmReloadResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    weapon_id: str
    weapon_name: str
    rounds_loaded: int = Field(ge=1, le=500)
    loaded_ammo: int = Field(ge=1, le=500)
    reserve_ammo: int = Field(ge=0, le=5000)
    combat_context: CombatContext


class KeeperNpcFirearmRepairRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    repair_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperNpcFirearmRepairResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    weapon_id: str
    weapon_name: str
    skill_name: str
    skill_target_value: int = Field(ge=1, le=99)
    skill_roll: D100Roll | None = None
    skill_succeeded: bool | None = None
    repair_actions_required: int | None = Field(default=None, ge=1, le=6)
    repair_actions_remaining: int | None = Field(default=None, ge=1, le=5)
    malfunction_cleared: bool = False
    combat_context: CombatContext


class InvestigatorNpcDefenseRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    defense_mode: AttackDefenseMode
    counterattack_weapon_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_counterattack_weapon(self) -> "InvestigatorNpcDefenseRequest":
        if (
            self.defense_mode == AttackDefenseMode.DODGE
            and self.counterattack_weapon_id is not None
        ):
            raise ValueError("闪避不能同时选择反击武器。")
        return self


class InvestigatorNpcDefenseResponse(BaseModel):
    message: str
    session_id: str
    receipt_event_id: str | None = None
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    defense_mode: AttackDefenseMode
    defense_label: str
    defense_target_value: int = Field(ge=1)
    counterattack_weapon_id: str | None = None
    counterattack_weapon_name: str | None = None
    counterattack_damage_expression: str | None = None
    roll: D100Roll
    defender_roll: D100Roll
    attack_resolution: AttackResolution
    damage_target_id: str | None = None
    damage_target_name: str | None = None
    damage_expression: str | None = None
    damage_bonus_mode: MeleeDamageBonusMode | None = None
    impaling: bool = False
    extreme_damage_applied: bool = False
    impaling_extra_damage_applied: bool = False
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = None
    npc_defeated: bool = False
    kp_follow_up_required: bool = False


class InvestigatorNpcFightingManeuverDefenseRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    defense_mode: AttackDefenseMode
    counterattack_weapon_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_counterattack_weapon(
        self,
    ) -> "InvestigatorNpcFightingManeuverDefenseRequest":
        if (
            self.defense_mode == AttackDefenseMode.DODGE
            and self.counterattack_weapon_id is not None
        ):
            raise ValueError("闪避不能同时选择反击武器。")
        return self


class InvestigatorNpcFightingManeuverDefenseResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    target_actor_id: str
    target_actor_name: str
    effect: FightingManeuverEffect
    effect_label: str
    subject_label: str | None = None
    attack_label: str
    attack_target_value: int = Field(ge=1)
    npc_build: int
    target_build: int
    build_difference: int = Field(ge=0)
    build_penalty_dice: int = Field(ge=0, le=2)
    attack_penalty_dice: int = Field(ge=0, le=2)
    defense_mode: AttackDefenseMode
    defense_label: str
    defense_target_value: int = Field(ge=1)
    counterattack_weapon_id: str | None = None
    counterattack_weapon_name: str | None = None
    counterattack_damage_expression: str | None = None
    roll: D100Roll
    defender_roll: D100Roll
    maneuver_resolution: FightingManeuverResolution
    effect_applied: bool = False
    applied_effect: FightingManeuverEffectState | None = None
    damage_target_id: str | None = None
    damage_target_name: str | None = None
    damage_expression: str | None = None
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str | None = None
    target_defeated: bool = False
    combat_context: CombatContext


class InvestigatorNpcFirearmResponseRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    response_mode: FirearmDefenseChoice
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorNpcAutomaticFireResponseRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    response_mode: FirearmDefenseChoice
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorNpcAutomaticFireSweepResponseRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    response_mode: FirearmDefenseChoice
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorNpcFirearmResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    weapon_id: str
    weapon_name: str
    response_mode: FirearmDefenseChoice
    dodge_target_value: int | None = Field(default=None, ge=1)
    dodge_roll: D100Roll | None = None
    dive_for_cover_succeeded: bool = False
    next_action_forfeited: bool = False
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    required_outcome: RollOutcome
    attack_roll: D100Roll
    shots_requested: int = Field(default=1, ge=1, le=20)
    shots_fired: int = Field(default=1, ge=1, le=20)
    shot_results: list[FirearmShotResolution] = Field(
        default_factory=list,
        max_length=20,
    )
    hit_count: int = Field(default=0, ge=0, le=20)
    aim_bonus_used: bool = False
    multiple_shot_penalty_applied: bool = False
    success: bool
    malfunctioned: bool = False
    armor_value: int = Field(
        default=0,
        ge=0,
        le=99,
        exclude_if=lambda value: value == 0,
    )
    damage_expression: str | None = None
    damage_range_maximum_yards: int | None = Field(default=None, ge=1, le=5000)
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = None
    kp_follow_up_required: bool = False


class InvestigatorNpcAutomaticFireResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    weapon_id: str
    weapon_name: str
    response_mode: FirearmDefenseChoice
    dodge_target_value: int | None = Field(default=None, ge=1)
    dodge_roll: D100Roll | None = None
    dive_for_cover_succeeded: bool = False
    next_action_forfeited: bool = False
    firing_mode: FirearmFiringMode
    rounds_requested: int = Field(ge=1, le=500)
    rounds_fired: int = Field(ge=1, le=500)
    volley_capacity: int = Field(ge=3, le=10)
    volley_results: list[AutomaticFireVolleyResolution] = Field(
        min_length=1,
        max_length=500,
    )
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    base_required_outcome: RollOutcome
    aim_bonus_used: bool = False
    success: bool
    malfunctioned: bool = False
    armor_value: int = Field(
        default=0,
        ge=0,
        le=99,
        exclude_if=lambda value: value == 0,
    )
    hit_count: int = Field(default=0, ge=0, le=500)
    impaling_hit_count: int = Field(default=0, ge=0, le=500)
    damage_expression: str | None = None
    damage_range_maximum_yards: int | None = Field(default=None, ge=1, le=5000)
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = None
    kp_follow_up_required: bool = False


class NpcAutomaticFireSweepTargetResolution(BaseModel):
    target_actor_id: str = Field(min_length=1, max_length=80)
    target_display_name: str = Field(min_length=1, max_length=80)
    response_mode: FirearmDefenseChoice
    response_source: Literal["investigator", "keeper_absence_proxy"] = "investigator"
    dive_for_cover_succeeded: bool = False
    next_action_forfeited: bool = False
    rounds_allocated: int = Field(ge=3, le=500)
    transition_distance_feet_before: int = Field(default=0, ge=0, le=12000)
    transition_rounds_before: int = Field(default=0, ge=0, le=4000)
    rounds_fired: int = Field(default=0, ge=0, le=500)
    volley_results: list[AutomaticFireVolleyResolution] = Field(
        default_factory=list,
        max_length=500,
    )
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    base_required_outcome: RollOutcome
    hit_count: int = Field(default=0, ge=0, le=500)
    impaling_hit_count: int = Field(default=0, ge=0, le=500)
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str
    kp_follow_up_required: bool = False
    skipped_reason: str | None = Field(default=None, max_length=120)


class InvestigatorNpcAutomaticFireSweepDefenseResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    weapon_id: str
    weapon_name: str
    response_mode: FirearmDefenseChoice
    response_source: Literal["investigator", "keeper_absence_proxy"] = "investigator"
    dodge_target_value: int | None = Field(default=None, ge=1, le=100)
    dodge_roll: D100Roll | None = None
    dive_for_cover_succeeded: bool = False
    next_action_forfeited: bool = False
    resolution_completed: bool = False
    remaining_response_count: int = Field(ge=0, le=3)
    allocated_rounds: int = Field(ge=6, le=500)
    planned_transition_rounds: int = Field(ge=0, le=4000)
    transition_rounds_wasted: int = Field(default=0, ge=0, le=4000)
    rounds_expended: int = Field(default=0, ge=0, le=500)
    volley_capacity: int = Field(ge=3, le=10)
    target_results: list[NpcAutomaticFireSweepTargetResolution] = Field(
        default_factory=list,
        max_length=4,
    )
    aim_bonus_used: bool = False
    success: bool = False
    malfunctioned: bool = False
    hit_count: int = Field(default=0, ge=0, le=500)
    impaling_hit_count: int = Field(default=0, ge=0, le=500)
    final_damage: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_resolution_shape(
        self,
    ) -> "InvestigatorNpcAutomaticFireSweepDefenseResponse":
        if self.resolution_completed:
            if self.remaining_response_count != 0 or len(self.target_results) < 2:
                raise ValueError("已完成的 NPC 多目标扫射必须包含全部目标结果。")
        elif (
            self.target_results
            or self.transition_rounds_wasted
            or self.rounds_expended
            or self.hit_count
            or self.impaling_hit_count
            or self.final_damage
            or self.success
            or self.malfunctioned
        ):
            raise ValueError("等待其他目标回应时不能包含扫射结算结果。")
        return self


class AdvanceCombatTurnRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None


class AdvanceCombatTurnResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    combat_context: CombatContext
    receipt_event_id: str | None = None


class EndCombatContextRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    end_reason: CombatEndReason
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class EndCombatContextResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    combat_context: CombatContext
    receipt_event_id: str | None = None


class StartChaseRequest(BaseModel):
    direction: ChaseDirection = ChaseDirection.PURSUIT
    operator_id: str = Field(min_length=1, max_length=80)
    quarry_id: str = Field(min_length=1, max_length=120)
    quarry_movement_rate: int = Field(ge=1, le=12)
    pursuer_actor_ids: list[str] = Field(min_length=1, max_length=4)
    starting_lead: int = Field(default=2, ge=1, le=19)
    escape_threshold: int = Field(default=8, ge=2, le=20)
    difficulty: ChaseDifficulty = ChaseDifficulty.REGULAR
    obstacle_label: str = Field(default="穿越当前障碍", min_length=1, max_length=120)
    public_stage_goal: str = Field(default="追上目标", min_length=1, max_length=120)
    max_rounds: int = Field(default=6, ge=1, le=20)
    rules_profile: ChaseRulesProfile = ChaseRulesProfile.LEGACY_GAP
    quarry_dexterity: int = Field(default=50, ge=1, le=99)
    quarry_speed_check_adjustment: int = Field(default=0, ge=-1, le=1)
    obstacle_kind: ChaseObstacleKind = ChaseObstacleKind.HAZARD
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_chase_start(self) -> "StartChaseRequest":
        if self.direction == ChaseDirection.ESCAPE and self.rules_profile != ChaseRulesProfile.LEGACY_GAP:
            raise ValueError("脱身模式目前只支持房规简化追逐。")
        normalized_actor_ids = [actor_id.strip() for actor_id in self.pursuer_actor_ids]
        if any(not actor_id for actor_id in normalized_actor_ids):
            raise ValueError("chase pursuer actor_ids must not be blank")
        if len(normalized_actor_ids) != len(set(normalized_actor_ids)):
            raise ValueError("chase pursuer actor_ids must be unique")
        if self.starting_lead >= self.escape_threshold:
            raise ValueError("chase starting lead must be below the escape threshold")
        self.pursuer_actor_ids = normalized_actor_ids
        self.quarry_id = self.quarry_id.strip()
        self.obstacle_label = self.obstacle_label.strip()
        self.public_stage_goal = self.public_stage_goal.strip()
        if self.direction == ChaseDirection.ESCAPE and self.public_stage_goal == "追上目标":
            self.public_stage_goal = "摆脱追兵"
        if not self.obstacle_label or not self.public_stage_goal:
            raise ValueError("chase risk node and public stage goal must not be blank")
        return self


class StartChaseResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    chase_context: ChaseContext
    receipt_event_id: str | None = None


class UpdateChaseStageRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    public_stage_goal: str = Field(min_length=1, max_length=120)
    risk_node_label: str = Field(min_length=1, max_length=120)
    difficulty: ChaseDifficulty
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def normalize_stage_text(self) -> "UpdateChaseStageRequest":
        self.public_stage_goal = self.public_stage_goal.strip()
        self.risk_node_label = self.risk_node_label.strip()
        if not self.public_stage_goal or not self.risk_node_label:
            raise ValueError("chase stage goal and risk node must not be blank")
        return self


class UpdateChaseStageResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    chase_context: ChaseContext
    receipt_event_id: str | None = None


class InvestigatorChaseActionRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    action_type: ChaseActionType = ChaseActionType.LEGACY_CHECK
    skill_name: str | None = Field(default=None, max_length=80)
    positions_to_move: int = Field(default=1, ge=0, le=12)
    cautious_action_points: int = Field(default=0, ge=0, le=2)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_chase_action(self) -> "InvestigatorChaseActionRequest":
        if self.skill_name is not None:
            self.skill_name = self.skill_name.strip() or None
        if self.action_type == ChaseActionType.LEGACY_CHECK and self.skill_name is None:
            raise ValueError("legacy chase action requires a skill")
        if self.action_type == ChaseActionType.SPEED_CHECK and (
            self.positions_to_move != 1 or self.cautious_action_points != 0
        ):
            raise ValueError("speed check cannot include movement choices")
        if self.action_type == ChaseActionType.MOVE and self.positions_to_move < 1:
            raise ValueError("positioned chase movement must advance at least one position")
        if self.action_type == ChaseActionType.END_TURN and (
            self.positions_to_move != 0
            or self.cautious_action_points != 0
            or self.skill_name is not None
        ):
            raise ValueError("ending a chase turn cannot include movement choices")
        return self


class InvestigatorChaseActionResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    action_type: ChaseActionType = ChaseActionType.LEGACY_CHECK
    skill_name: str | None = None
    skill_value: int | None = Field(default=None, ge=0)
    roll: D100Roll | None = None
    effective_success: bool | None = None
    gap_before: int = Field(ge=0, le=20)
    gap_delta: int = Field(ge=-20, le=20)
    gap_after: int = Field(ge=0, le=20)
    position_before: int | None = Field(default=None, ge=0, le=1000)
    position_after: int | None = Field(default=None, ge=0, le=1000)
    movement_actions_spent: int = Field(default=0, ge=0, le=12)
    movement_actions_remaining: int | None = Field(default=None, ge=0, le=12)
    movement_actions_forfeited: int = Field(default=0, ge=0, le=12)
    delay_actions: int = Field(default=0, ge=0, le=3)
    barrier_blocked: bool = False
    chase_context: ChaseContext
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorChaseNpcMeleeAttackRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    weapon_id: str | None = Field(default=None, min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorChaseNpcMeleeAttackDeclarationResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    movement_actions_spent: int = Field(default=1, ge=1, le=1)
    movement_actions_remaining: int = Field(ge=0, le=11)
    pending_attack: PendingInvestigatorNpcMeleeAttack
    chase_context: ChaseContext
    receipt_event_id: str | None = None


class InvestigatorChaseNpcFirearmAttackRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    weapon_id: str = Field(min_length=1, max_length=120)
    shot_count: int = Field(default=1, ge=1, le=20)
    firing_mode: ChaseFirearmMode
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorChaseNpcFirearmAttackDeclarationResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    movement_actions_spent: int = Field(ge=0, le=1)
    movement_actions_remaining: int = Field(ge=0, le=12)
    pending_attack: PendingInvestigatorChaseNpcFirearmAttack
    chase_context: ChaseContext
    receipt_event_id: str | None = None


class KeeperChaseNpcFirearmResolutionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    distance_feet: int = Field(ge=0, le=12000)
    expected_state_version: int = Field(ge=1)
    range_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperChaseNpcFirearmResolutionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    attacker_actor_id: str
    attacker_actor_name: str
    target_npc_id: str
    target_npc_name: str
    firing_mode: ChaseFirearmMode
    weapon_id: str
    weapon_name: str
    skill_name: str
    skill_value: int = Field(ge=1, le=100)
    distance_feet: int = Field(ge=0, le=12000)
    range_band: FirearmRangeBand
    required_outcome: RollOutcome
    shots_requested: int = Field(ge=1, le=20)
    shots_fired: int = Field(ge=1, le=20)
    shot_results: list[ChaseFirearmShotRecord] = Field(min_length=1, max_length=20)
    movement_actions_spent: int = Field(ge=0, le=1)
    movement_actions_remaining: int = Field(ge=0, le=12)
    chase_moving_penalty_applied: bool = False
    multiple_shot_penalty_applied: bool = False
    success: bool
    malfunctioned: bool = False
    ammo_remaining: int = Field(ge=0, le=500)
    damage_expression: str | None = None
    damage_range_maximum_yards: int | None = Field(default=None, ge=1, le=5000)
    final_damage: int = Field(default=0, ge=0)
    target_condition_label: str
    target_defeated: bool = False
    chase_context: ChaseContext


class KeeperChaseNpcMeleeDefenseRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    defense_mode: AttackDefenseMode
    expected_state_version: int = Field(ge=1)
    response_confirmed: bool = False
    language_preference: LanguagePreference | None = None


class KeeperChaseNpcMeleeDefenseResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    attacker_actor_id: str
    attacker_actor_name: str
    target_npc_id: str
    target_npc_name: str
    weapon_id: str | None = None
    weapon_name: str
    attack_label: str
    attack_target_value: int = Field(ge=1)
    defense_mode: AttackDefenseMode
    defense_label: str
    defense_target_value: int = Field(ge=1)
    roll: D100Roll
    defender_roll: D100Roll
    attack_resolution: AttackResolution
    success: bool
    damage_target_id: str | None = None
    damage_target_name: str | None = None
    damage_expression: str | None = None
    damage_bonus_mode: MeleeDamageBonusMode = MeleeDamageBonusMode.FULL
    impaling: bool = False
    extreme_damage_applied: bool = False
    impaling_extra_damage_applied: bool = False
    final_damage: int = Field(default=0, ge=0)
    hp_before: int | None = Field(default=None, ge=0)
    hp_after: int | None = Field(default=None, ge=0)
    target_condition_label: str | None = None
    target_defeated: bool = False
    kp_follow_up_required: bool = False
    chase_context: ChaseContext


class KeeperChaseDecision(StrEnum):
    CONFIRM_CAUGHT = "confirm_caught"
    CONFIRM_ESCAPED = "confirm_escaped"
    CONTINUE = "continue"
    ABORT = "abort"


class KeeperChaseDecisionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    decision: KeeperChaseDecision
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class KeeperChaseDecisionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    decision: KeeperChaseDecision
    chase_context: ChaseContext
    receipt_event_id: str | None = None


class KeeperChaseParticipantExitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    chase_id: str = Field(min_length=1, max_length=120)
    actor_id: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=1, max_length=200)
    exit_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator("reason")
    @classmethod
    def require_exit_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("请说明个人退出的桌面裁定。")
        return value.strip()


class KeeperWoundResolutionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    resolution: KeeperWoundResolution
    language_preference: LanguagePreference | None = None


class KeeperWoundResolutionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_id: str
    death_confirmed: bool = False
    is_unconscious: bool = False
    is_dying: bool = False
    is_stable: bool = False
    rescue_window_open: bool = False


class KeeperWoundRecoveryRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    elapsed_days: int = Field(ge=1, le=30)
    rest_quality: RecoveryRestQuality = RecoveryRestQuality.STANDARD
    medical_caregiver_actor_id: str | None = Field(default=None, min_length=1, max_length=80)
    elapsed_interval_confirmed: bool
    use_world_clock: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator("medical_caregiver_actor_id")
    @classmethod
    def normalize_medical_caregiver_actor_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class KeeperWoundRecoveryResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_id: str
    actor_name: str
    recovery: WoundRecoveryRecord
    authoritative_event: SessionEvent


class KeeperMagicPointRecoveryRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    elapsed_hours: int = Field(ge=1, le=168)
    elapsed_interval_confirmed: bool
    use_world_clock: bool = False
    language_preference: LanguagePreference | None = None


class KeeperMagicPointRecoveryResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_id: str
    actor_name: str
    recovery: MagicPointRecoveryRecord
    authoritative_event: SessionEvent


class KeeperWorldTimeInitializeRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    game_day: int = Field(ge=1, le=9999)
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    calendar_date: CalendarDate | None = None
    reason: str = Field(
        min_length=1,
        max_length=200,
        description="Public-safe table-facing explanation; do not include Keeper-only truth.",
    )
    time_position_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("world time reason must not be blank")
        return normalized


class KeeperWorldCalendarAnchorRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    calendar_date: CalendarDate
    calendar_anchor_confirmed: bool


class KeeperWorldTimeAdvanceRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    elapsed_minutes: int = Field(ge=1, le=MAX_KEEPER_TIME_ADVANCE_MINUTES)
    reason: str = Field(
        min_length=1,
        max_length=200,
        description="Public-safe table-facing explanation; do not include Keeper-only truth.",
    )
    elapsed_interval_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("world time reason must not be blank")
        return normalized


class KeeperScenarioClockStartRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    deadline_minutes: int = Field(ge=2, le=10080)
    reason: str = Field(min_length=1, max_length=200)
    clock_start_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("scenario clock reason must not be blank")
        return value.strip()


class KeeperCampaignWorldTimeAdoptRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    source_session_id: str = Field(
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    reason: str = Field(
        min_length=1,
        max_length=200,
        description="Public-safe table-facing explanation; do not include Keeper-only truth.",
    )
    adoption_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("world time reason must not be blank")
        return normalized


class KeeperWorldTimeResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    world_time_state: WorldTimeState
    authoritative_event: SessionEvent


class KeeperSceneCreateRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=600)
    phase: Literal["investigation", "social", "danger", "transition"] = "investigation"
    creation_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator("title", "summary")
    @classmethod
    def normalize_scene_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("scene title and summary must not be blank")
        return normalized


class KeeperSceneCreateResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    scene_id: str
    title: str
    language_preference: LanguagePreference


class KeeperClueCreateRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    target_scene_id: str | None = Field(default=None, min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=600)
    core_clue_flag: bool = False
    alternate_paths: list[str] = Field(default_factory=list, max_length=4)
    fail_forward_text: str | None = Field(default=None, max_length=400)
    registration_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator("target_scene_id")
    @classmethod
    def normalize_target_scene_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("target scene must not be blank")
        return normalized

    @field_validator("title", "text", "fail_forward_text")
    @classmethod
    def normalize_clue_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("clue text must not be blank")
        return normalized

    @field_validator("alternate_paths")
    @classmethod
    def normalize_alternate_paths(cls, value: list[str]) -> list[str]:
        normalized = [path.strip() for path in value]
        if any(not path or len(path) > 160 for path in normalized):
            raise ValueError("alternate paths must be 1-160 characters")
        return normalized


class KeeperClueCreateResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    clue_id: str
    scene_id: str
    title: str
    language_preference: LanguagePreference


class KeeperSceneTransitionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    target_scene_id: str = Field(min_length=1, max_length=160)
    reason: str = Field(
        min_length=1,
        max_length=200,
        description="Public-safe table-facing explanation; do not include Keeper-only truth.",
    )
    public_title: str | None = Field(default=None, min_length=1, max_length=120)
    public_summary: str | None = Field(default=None, min_length=1, max_length=600)
    source_player_action_ids: list[str] = Field(default_factory=list, max_length=4)
    accompanying_npc_ids: list[str] = Field(
        default_factory=list, max_length=16, exclude_if=lambda value: not value,
    )
    npc_travel_confirmed: bool = Field(default=False, exclude_if=lambda value: not value)
    transition_confirmed: bool
    keeper_override_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator("target_scene_id", "reason", "public_title", "public_summary")
    @classmethod
    def normalize_scene_transition_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("scene transition text must not be blank")
        return normalized

    @field_validator("source_player_action_ids")
    @classmethod
    def normalize_scene_transition_source_ids(cls, value: list[str]) -> list[str]:
        normalized = [str(item).strip() for item in value]
        if any(not item or len(item) > 120 for item in normalized):
            raise ValueError(
                "scene transition source action IDs must be 1-120 characters"
            )
        if len(normalized) != len(set(normalized)):
            raise ValueError("scene transition source action IDs must be unique")
        return normalized

    @field_validator("accompanying_npc_ids")
    @classmethod
    def normalize_accompanying_npc_ids(cls, value: list[str]) -> list[str]:
        normalized = [item.strip() for item in value]
        if any(not item or len(item) > 160 for item in normalized):
            raise ValueError("accompanying NPC IDs must be 1-160 characters")
        if len(normalized) != len(set(normalized)):
            raise ValueError("accompanying NPC IDs must be unique")
        return normalized


class KeeperInvestigatorSceneRequest(KeeperSceneTransitionRequest):
    actor_ids: list[str] = Field(min_length=1, max_length=8)

    @field_validator("actor_ids")
    @classmethod
    def validate_moving_actor_ids(cls, values: list[str]) -> list[str]:
        if any(not value.strip() or len(value) > 80 for value in values):
            raise ValueError("moving actor ids must be nonblank and bounded")
        if len(values) != len(set(values)):
            raise ValueError("moving actor ids must be unique")
        return values


class KeeperSceneFocusRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    actor_id: str = Field(min_length=1, max_length=80)
    focus_confirmed: bool
    language_preference: LanguagePreference | None = None


class KeeperCombatWithdrawalRequest(KeeperInvestigatorSceneRequest):
    actor_ids: list[str] = Field(min_length=1, max_length=1)
    assisted_actor_id: str | None = Field(
        default=None, min_length=1, max_length=80, exclude_if=lambda value: value is None,
    )
    rescue_confirmed: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def no_implicit_npc_travel(self) -> "KeeperCombatWithdrawalRequest":
        if self.accompanying_npc_ids or self.npc_travel_confirmed:
            raise ValueError("个人撤离不能顺带移动 NPC。")
        if self.assisted_actor_id is not None:
            if not self.assisted_actor_id.strip() or self.assisted_actor_id in self.actor_ids:
                raise ValueError("请选择另一名需要协助的调查员。")
            if not self.rescue_confirmed:
                raise ValueError("请确认同伴救援意愿、搬运条件与风险已裁定。")
        elif self.rescue_confirmed:
            raise ValueError("请先选择需要协助的同伴。")
        return self


class KeeperCombatArrivalRequest(KeeperInvestigatorSceneRequest):
    model_config = ConfigDict(extra="forbid")
    actor_ids: list[str] = Field(min_length=1, max_length=1)
    arrival_timing: Literal["remaining_round", "next_round"]
    tie_order_confirmed: bool = False
    tie_before_actor_id: str | None = Field(default=None, min_length=1, max_length=160)
    npc_introductions_confirmed: bool = False
    npc_distance_feet: dict[str, int] = Field(default_factory=dict, max_length=8)

    @model_validator(mode="after")
    def validate_arrival_fields(self) -> "KeeperCombatArrivalRequest":
        if self.accompanying_npc_ids or self.npc_travel_confirmed:
            raise ValueError("此入场入口只处理所选调查员，不会顺带移动 NPC。")
        if any(not npc_id.strip() or not 0 <= distance <= 12000
               for npc_id, distance in self.npc_distance_feet.items()):
            raise ValueError("请为每名战斗 NPC 填写 0–12000 英尺的距离。")
        return self


class KeeperSceneTransitionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    previous_scene: SceneState
    current_scene: SceneState
    gate_status_before: CanonicalSceneGateStatus
    keeper_override_used: bool = False
    applied_effect: AppliedEffectRecord
    authoritative_event: SessionEvent


class GroupSkillCheckParticipantResult(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    actor_name: str = Field(min_length=1, max_length=80)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    rule_check_receipt_action_id: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=0)
    effective_roll_total: int = Field(ge=1, le=100)
    effective_outcome: str = Field(min_length=1, max_length=40)
    success: bool


class KeeperGroupSkillCheckResolutionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    rule_check_receipt_action_ids: list[str] = Field(min_length=2, max_length=4)
    skill_mode: GroupSkillCheckSkillMode = GroupSkillCheckSkillMode.SHARED_SKILL
    participants_only: bool = False
    resolution_mode: GroupSkillCheckResolutionMode
    objective_label: str = Field(min_length=1, max_length=120)
    result_narration: str = Field(min_length=1, max_length=600)
    resolution_confirmed: bool
    language_preference: LanguagePreference | None = None

    @field_validator(
        "rule_check_receipt_action_ids",
    )
    @classmethod
    def normalize_group_skill_check_receipt_ids(cls, value: list[str]) -> list[str]:
        normalized = [str(item).strip() for item in value]
        if any(not item or len(item) > 120 for item in normalized):
            raise ValueError("group skill check receipt IDs must be 1-120 characters")
        if len(normalized) != len(set(normalized)):
            raise ValueError("group skill check receipt IDs must be unique")
        return normalized

    @field_validator("objective_label", "result_narration")
    @classmethod
    def normalize_group_skill_check_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("group skill check text must not be blank")
        return normalized


class KeeperGroupSkillCheckResolutionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    skill_mode: GroupSkillCheckSkillMode
    resolution_mode: GroupSkillCheckResolutionMode
    objective_label: str
    participant_results: list[GroupSkillCheckParticipantResult]
    success_count: int = Field(ge=0, le=4)
    failure_count: int = Field(ge=0, le=4)
    aggregate_success: bool
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperNarrationNpcOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")
    npc_id: str = Field(min_length=1, max_length=160)
    stance: str | None = Field(default=None, min_length=1, max_length=120)
    introduction_only: bool = False
    present_in_current_scene: bool
    update_confirmed: bool

    @field_validator("npc_id", "stance")
    @classmethod
    def normalize_outcome_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("NPC 结果不能为空。")
        return value.strip()

    @model_validator(mode="after")
    def validate_introduction_mode(self) -> "KeeperNarrationNpcOutcome":
        if self.introduction_only:
            if self.stance is not None:
                raise ValueError("仅首次介绍模式不修改态度，请清空 NPC 状态栏；如需改变状态，请取消仅介绍选项。")
        elif self.stance is None:
            raise ValueError("请填写 NPC 状态，或明确选择仅首次介绍并保留当前态度。")
        return self


class KeeperOutcomeReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    receiver_actor_id: str = Field(min_length=1, max_length=80)
    keeper_note: str = Field(min_length=1, max_length=600)
    confirmed: bool = Field(strict=True)


class KeeperNarrationRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    narration_text: str = Field(min_length=1, max_length=2000)
    visibility_scope: VisibilityScope = VisibilityScope.PUBLIC
    recipient_actor_id: str | None = Field(default=None, min_length=1, max_length=80)
    recipient_actor_ids: list[str] = Field(default_factory=list, max_length=4)
    source_player_action_ids: list[str] = Field(default_factory=list, max_length=4)
    narration_confirmed: bool
    audience_expansion_confirmed: bool = False
    confirmed_beat_id: str | None = Field(default=None, min_length=1, max_length=120)
    beat_outcome_confirmed: bool = False
    beat_outcome_report: KeeperOutcomeReportRequest | None = Field(default=None, exclude_if=lambda value: value is None)
    beat_outcome_override_confirmed: bool = False
    beat_outcome_override_reason: str | None = Field(default=None, min_length=1, max_length=600)
    npc_outcome: KeeperNarrationNpcOutcome | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    track_settlement: NarrationTrackSettlement | None = Field(default=None, exclude_if=lambda value: value is None)
    language_preference: LanguagePreference | None = None

    @field_validator("narration_text", "recipient_actor_id")
    @classmethod
    def normalize_keeper_narration_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("keeper narration text must not be blank")
        return normalized

    @field_validator("source_player_action_ids")
    @classmethod
    def normalize_keeper_narration_source_ids(cls, value: list[str]) -> list[str]:
        normalized = [str(item).strip() for item in value]
        if any(not item or len(item) > 120 for item in normalized):
            raise ValueError("keeper narration source action IDs must be 1-120 characters")
        if len(normalized) != len(set(normalized)):
            raise ValueError("keeper narration source action IDs must be unique")
        return normalized

    @model_validator(mode="after")
    def validate_keeper_narration_audience(self) -> "KeeperNarrationRequest":
        if self.track_settlement is not None and (not self.source_player_action_ids or self.beat_outcome_report):
            raise ValueError("计量结算必须关联本次裁定的玩家声明，不能随独立叙事或异地回报登记。")
        if bool(self.confirmed_beat_id) != self.beat_outcome_confirmed:
            raise ValueError("选择剧情节点后必须单独确认实际结果；不能只勾选确认而未选择节点。")
        if self.beat_outcome_report is not None:
            if self.confirmed_beat_id is None or not self.beat_outcome_report.confirmed:
                raise ValueError("异地回报必须同时选择重大结果、确认结果并明确核实回报。")
            if self.visibility_scope == VisibilityScope.KP_ONLY:
                raise ValueError("已核实的回报必须交付给接收调查员；仅 Keeper 的记录不能代替交付。")
            if self.npc_outcome is not None:
                raise ValueError("核实异地回报不能同时改写 NPC 状态；请分开裁定。")
        if self.beat_outcome_override_reason is not None:
            self.beat_outcome_override_reason = self.beat_outcome_override_reason.strip()
        if bool(self.beat_outcome_override_reason) != self.beat_outcome_override_confirmed:
            raise ValueError("逾时补救必须同时确认并填写实际补救与代价说明。")
        if self.beat_outcome_override_confirmed and self.confirmed_beat_id is None:
            raise ValueError("逾时补救必须选择要确认的剧情结果。")
        allowed_scopes = {
            VisibilityScope.PUBLIC,
            VisibilityScope.INVESTIGATOR_PRIVATE,
            VisibilityScope.KP_ONLY,
            VisibilityScope.SHARED_SUBSET,
        }
        if self.visibility_scope not in allowed_scopes:
            raise ValueError("unsupported keeper narration audience")
        if self.visibility_scope == VisibilityScope.SHARED_SUBSET:
            recipients = self.recipient_actor_ids
            if self.recipient_actor_id is not None:
                raise ValueError("group narration must not also name a private recipient")
            if not 2 <= len(recipients) <= 4 or len(set(recipients)) != len(recipients):
                raise ValueError("group narration requires 2-4 unique investigators")
            if any(not actor.strip() or actor != actor.strip() or len(actor) > 80 for actor in recipients):
                raise ValueError("invalid group narration recipient")
        elif self.recipient_actor_ids:
            raise ValueError("only group narration may specify multiple recipients")
        if self.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE:
            if self.recipient_actor_id is None:
                raise ValueError("private keeper narration requires one recipient")
            if len(self.source_player_action_ids) > 1:
                raise ValueError("private keeper narration may resolve at most one player action")
        elif self.recipient_actor_id is not None:
            raise ValueError("public or Keeper-only narration must not name a recipient")
        if self.visibility_scope == VisibilityScope.KP_ONLY and self.source_player_action_ids:
            raise ValueError("Keeper-only narration must not resolve player actions")
        return self


class OpenDevelopmentPhaseRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    interval_label: str = Field(min_length=1, max_length=120)
    interval_confirmed: bool
    luck_recovery_enabled: bool = False
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @field_validator("interval_label")
    @classmethod
    def normalize_interval_label(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("interval_label must not be blank")
        return normalized


class CloseDevelopmentPhaseRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    skip_remaining_confirmed: bool = False
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class DevelopmentPhaseResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    phase: InvestigatorDevelopmentPhase
    receipt_event_id: str = Field(min_length=1, max_length=120)


class InvestigatorSkillDevelopmentRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    skill_name: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorSkillDevelopmentResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    record: SkillDevelopmentRecord
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorLuckRecoveryRequest(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class InvestigatorLuckRecoveryResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    record: LuckRecoveryRecord
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class InvestigatorSanCheckRequest(BaseModel):
    actor_id: str
    san_check_prompt_action_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    source_label: str | None = Field(default=None, min_length=1, max_length=120)
    success_loss: str | None = Field(default=None, min_length=1, max_length=20)
    failure_loss: str | None = Field(default=None, min_length=1, max_length=20)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None

    @model_validator(mode="after")
    def validate_prompt_or_legacy_parameters(self) -> "InvestigatorSanCheckRequest":
        direct_values = (self.source_label, self.success_loss, self.failure_loss)
        if self.san_check_prompt_action_id is not None:
            if any(value is not None for value in direct_values):
                raise ValueError(
                    "prompt-backed SAN checks cannot override keeper-provided parameters"
                )
            return self
        if any(value is None for value in direct_values):
            raise ValueError(
                "legacy SAN checks require source_label, success_loss, and failure_loss"
            )
        return self


class InvestigatorSanCheckResponse(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    language_preference: LanguagePreference
    source_label: str
    previous_sanity: int = Field(ge=0, le=99)
    current_sanity: int = Field(ge=0, le=99)
    success_loss: str
    failure_loss: str
    applied_loss_expression: str
    resolved_sanity_loss: int = Field(ge=0)
    applied_sanity_loss: int = Field(ge=0)
    roll: D100Roll
    success: bool
    keeper_authorized: bool = False
    san_check_prompt_action_id: str | None = None
    authoritative_event: SessionEvent | None = None
    authoritative_action: AuthoritativeAction | None = None


class KeeperSanCheckPromptRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    target_actor_id: str = Field(min_length=1, max_length=80)
    source_label: str = Field(min_length=1, max_length=120)
    success_loss: str = Field(min_length=1, max_length=20)
    failure_loss: str = Field(min_length=1, max_length=20)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None


class KeeperSanCheckPromptResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str
    san_check_prompt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KeeperSanCheckPromptCancelRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None


class KeeperSanCheckPromptCancelResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    san_check_prompt_action_id: str
    authoritative_event: SessionEvent
    authoritative_action: AuthoritativeAction


class KPDraftRequest(BaseModel):
    draft_text: str = Field(min_length=1, max_length=4000)
    expected_state_version: int | None = Field(default=None, ge=1)
    structured_action: dict[str, Any] = Field(default_factory=lambda: {"type": "kp_note"})
    effects: ActionEffects | None = None
    rules_query_text: str | None = None
    deterministic_resolution_required: bool = False
    visibility_scope: VisibilityScope = VisibilityScope.KP_ONLY
    visible_to: list[str] = Field(default_factory=list)
    rationale_summary: str | None = None
    language_preference: LanguagePreference | None = None


class ReviewDraftRequest(BaseModel):
    reviewer_id: str = Field(min_length=1, max_length=80)
    decision: ReviewDecisionType
    expected_state_version: int | None = Field(default=None, ge=1)
    final_text: str | None = Field(default=None, max_length=4000)
    final_structured_action: dict[str, Any] | None = None
    final_effects: ActionEffects | None = None
    editor_notes: str | None = Field(default=None, max_length=1200)
    audience_expansion_confirmed: bool = Field(default=False, strict=True)
    allow_stale_ai_provenance_override: bool = False
    stale_ai_override_reason: str | None = None
    learn_from_final: bool = True
    language_preference: LanguagePreference | None = None
    regenerated_draft_text: str | None = Field(default=None, max_length=4000)
    regenerated_structured_action: dict[str, Any] | None = None
    regenerated_effects: ActionEffects | None = None


class ReviewDraftResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    grounding_degraded: bool = False
    reviewed_action: ReviewedAction | None = None
    authoritative_action: AuthoritativeAction | None = None
    regenerated_draft: DraftAction | None = None


class ManualActionRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int | None = Field(default=None, ge=1)
    actor_id: str | None = None
    actor_type: ActorType = ActorType.KEEPER
    action_text: str = Field(min_length=1)
    structured_action: dict[str, Any] = Field(default_factory=lambda: {"type": "manual_action"})
    effects: ActionEffects | None = None
    rules_query_text: str | None = None
    deterministic_resolution_required: bool = False
    visibility_scope: VisibilityScope = VisibilityScope.PUBLIC
    visible_to: list[str] = Field(default_factory=list)
    language_preference: LanguagePreference | None = None


class ApplyCharacterImportRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    actor_id: str = Field(min_length=1, max_length=80)
    source_id: str = Field(min_length=1)
    refresh_existing: bool = True
    sync_policy: CharacterImportSyncPolicy | None = None
    force_apply_manual_review: bool = False
    language_preference: LanguagePreference | None = None


class ApplyCharacterImportResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    character_state: SessionCharacterState
    sync_report: CharacterImportSyncReport


class UpdateKeeperPromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1, strict=True)
    status: KeeperPromptStatus | None = None
    add_notes: list[Annotated[str, Field(max_length=4000)]] = Field(default_factory=list, max_length=20)
    priority: KeeperPromptPriority | None = None
    assigned_to: str | None = None
    aftermath_label: str | None = Field(default=None, max_length=80)
    duration_rounds: int | None = Field(default=None, ge=1, le=100)
    language_preference: LanguagePreference | None = None

    @field_validator("aftermath_label")
    @classmethod
    def _normalize_aftermath_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("aftermath_label must not be empty")
        return normalized

    @model_validator(mode="after")
    def validate_changes_requested(self) -> "UpdateKeeperPromptRequest":
        if (
            self.status is None
            and not self.add_notes
            and self.priority is None
            and self.assigned_to is None
            and self.aftermath_label is None
            and self.duration_rounds is None
        ):
            raise ValueError("keeper prompt update requires at least one change")
        if self.assigned_to is not None and not self.assigned_to.strip():
            raise ValueError("keeper prompt assignment must not be blank")
        return self


class SanIntCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class ClearSanAftermathRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class UpsertSuggestionHookRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    hook_label: str = Field(min_length=1, max_length=80)
    hook_text: str = Field(min_length=1, max_length=200)
    language_preference: LanguagePreference | None = None

    @field_validator("hook_label", "hook_text")
    @classmethod
    def _normalize_hook_fields(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("hook fields must not be empty")
        return normalized


class SeedSuggestionHookRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    language_preference: LanguagePreference | None = None


class ImportCharacterHookSeedRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    occupation: str = Field(min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=200)
    seed_hint: str | None = Field(default=None, max_length=80)
    language_preference: LanguagePreference | None = None

    @field_validator("occupation", "notes", "seed_hint")
    @classmethod
    def _normalize_character_seed_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ImportSceneHookSeedRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    title: str | None = Field(default=None, max_length=120)
    short_context: str = Field(min_length=1, max_length=200)
    seed_hint: str | None = Field(default=None, max_length=80)
    language_preference: LanguagePreference | None = None

    @field_validator("title", "short_context", "seed_hint")
    @classmethod
    def _normalize_scene_seed_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ImportTemplateCharacterHookRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    source_id: str = Field(min_length=1, max_length=120)
    seed_hint: str | None = Field(default=None, max_length=80)
    language_preference: LanguagePreference | None = None

    @field_validator("source_id", "seed_hint")
    @classmethod
    def _normalize_template_hook_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class UpdateKeeperPromptResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    prompt: QueuedKPPrompt
    keeper_workflow: KeeperWorkflowState


class KeeperLiveControlRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    language_preference: LanguagePreference | None = None


class KeeperClockPlanRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    decision: Literal["start", "resume", "discard"]
    confirmed: Literal[True]
    planned_minutes: int | None = Field(default=None, ge=1, le=MAX_KEEPER_TIME_ADVANCE_MINUTES, strict=True)
    label: str | None = Field(default=None, min_length=1, max_length=120)

    @model_validator(mode="after")
    def validate_plan_input(self) -> "KeeperClockPlanRequest":
        if self.decision == "start":
            if self.planned_minutes is None or self.label is None:
                raise ValueError("请填写计划时长和仅 Keeper 可见的名称。")
        elif self.planned_minutes is not None or self.label is not None:
            raise ValueError("继续或放弃时请使用已保存的剩余计划。")
        return self


class KeeperSharedTrackRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    track_key: TrackKey
    value: TrackValue
    reason: str = Field(min_length=1, max_length=300)
    public: bool = Field(strict=True)
    confirmed: bool = Field(strict=True)


class KeeperInvestigatorTrackRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    actor_id: str = Field(min_length=1, max_length=80)
    track_key: TrackKey
    value: TrackValue
    reason: str = Field(min_length=1, max_length=300)
    confirmed: Literal[True]


class KeeperObjectiveControlRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=300)
    objective_confirmed: bool

    @model_validator(mode="after")
    def require_confirmation(self) -> "KeeperObjectiveControlRequest":
        if not self.objective_confirmed:
            raise ValueError("请核对实际调查经过，并单独确认本次目标状态变更。")
        return self


class KeeperObjectiveCreateRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    target_scene_id: str = Field(min_length=1, max_length=160)
    objective_text: str = Field(min_length=1, max_length=400)
    reason: str = Field(min_length=5, max_length=300)
    registration_confirmed: bool = Field(strict=True)

    @model_validator(mode="after")
    def require_registration_confirmation(self) -> "KeeperObjectiveCreateRequest":
        if not self.registration_confirmed:
            raise ValueError("请单独确认登记此临场调查目标；它不会替玩家行动或推进剧情。")
        return self


class KeeperWoundTreatmentRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    method: WoundTreatmentMethod
    caregiver_actor_id: str | None = Field(default=None, min_length=1, max_length=80)
    timing_confirmed: bool
    treatment_confirmed: bool
    injury_age_minutes: int | None = Field(default=None, ge=0, le=525600)
    same_day: bool | None = None
    treatment_minutes: int = Field(default=0, ge=0, le=1440)
    stability_elapsed_minutes: int | None = Field(default=None, ge=0, le=525600)
    pushed: bool = False
    cooperative_first_aid: bool = False
    reason: str = Field(min_length=5, max_length=300)
    dice_source: Literal["server", "table"] = "server"
    roll_total: int | None = Field(default=None, ge=1, le=100)
    healing_roll: int | None = Field(default=None, ge=1, le=3)

    @model_validator(mode="after")
    def validate_treatment_dice(self) -> "KeeperWoundTreatmentRequest":
        if (self.dice_source == "table") != (self.roll_total is not None):
            raise ValueError("桌面骰须输入出目；系统骰不能附带伪造出目。")
        if self.dice_source == "server" and self.healing_roll is not None:
            raise ValueError("系统骰不能附带预填的治疗骰。")
        if self.method != "medicine" and self.healing_roll is not None:
            raise ValueError("只有医学治疗可以附带 1D3 治疗骰。")
        if (self.method == "stability_check") != (self.caregiver_actor_id is None):
            raise ValueError("急救／医学须选择治疗者；稳定复查不替治疗者检定。")
        if self.cooperative_first_aid and (self.method != "first_aid" or self.pushed):
            raise ValueError("同时协作仅用于急救，不能与推动混用。")
        return self


class KeeperSanityPeriodRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=300)
    period_confirmed: bool

    @field_validator("reason")
    @classmethod
    def normalize_period_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("sanity period reason must contain at least five characters")
        return value


class KeeperSanityConditionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    operation: Literal["confirm", "finish_bout", "recover"]
    reason: str = Field(min_length=5, max_length=300)
    condition_confirmed: bool
    source_prompt_id: str | None = None
    expected_condition_id: str | None = None
    kind: InsanityKind | None = None
    manifestation: str | None = Field(default=None, min_length=1, max_length=300)
    temporary_hours: int | None = Field(default=None, ge=1, le=10)
    game_day_confirmed: bool = False
    recovery_basis: RecoveryBasis | None = None
    elapsed_hours: float = Field(default=0, ge=0, le=8760, allow_inf_nan=False)
    safe_rest_confirmed: bool = False
    treatment_record_id: str | None = None


class KeeperSanityTreatmentRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    method: TreatmentMethod
    month: str
    month_confirmed: bool
    treatment_confirmed: bool
    reason: str = Field(min_length=5, max_length=300)
    therapist_id: str | None = Field(default=None, min_length=1, max_length=80)
    therapist_skill: int | None = Field(default=None, ge=1, le=99)
    difficulty: Literal["regular", "hard"] = "regular"
    dice_source: Literal["server", "table"] = "server"
    roll_total: int | None = Field(default=None, ge=1, le=100)
    effect_roll: int | None = Field(default=None, ge=1, le=6)
    recovery_roll: int | None = Field(default=None, ge=1, le=100)

    @model_validator(mode="after")
    def validate_treatment_input(self) -> "KeeperSanityTreatmentRequest":
        treatment_month_index(self.month)
        if (self.dice_source == "table") != (self.roll_total is not None):
            raise ValueError("桌面骰须输入出目；系统骰不能附带伪造结果。")
        if self.dice_source == "server" and (self.effect_roll is not None or self.recovery_roll is not None):
            raise ValueError("系统骰不能附带疗效骰或康复骰。")
        if self.method == "psychoanalysis":
            if not self.therapist_id or self.therapist_skill is None:
                raise ValueError("精神分析须提供稳定治疗者标识与技能值。")
        elif self.therapist_id is not None or self.therapist_skill is not None or self.difficulty != "regular":
            raise ValueError("护理表不使用精神分析技能或治疗者标识。")
        return self


class KeeperSanityTreatmentRulingRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=300)
    ruling_confirmed: bool


class KeeperCharacterStateAdjustmentRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    target_hit_points: int = Field(ge=0)
    target_magic_points: int = Field(ge=0)
    target_sanity: int = Field(ge=0, le=99)
    target_luck: int = Field(ge=0, le=99)
    add_status_effect: str | None = Field(default=None, min_length=1, max_length=120)
    remove_status_effect: str | None = Field(default=None, min_length=1, max_length=120)
    add_temporary_condition: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    remove_temporary_condition: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    reason: str = Field(min_length=5, max_length=300)
    adjustment_confirmed: bool

    @field_validator(
        "add_status_effect",
        "remove_status_effect",
        "add_temporary_condition",
        "remove_temporary_condition",
        "reason",
    )
    @classmethod
    def normalize_character_state_adjustment_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("character state adjustment text must not be blank")
        return normalized


class KeeperCharacterStateSnapshot(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    current_hit_points: int = Field(ge=0)
    max_hit_points: int = Field(ge=1)
    current_magic_points: int = Field(ge=0)
    max_magic_points: int = Field(ge=1)
    current_sanity: int = Field(ge=0, le=99)
    maximum_sanity: int = Field(ge=0, le=99)
    current_luck: int = Field(ge=0, le=99)
    status_effects: list[str] = Field(default_factory=list)
    temporary_conditions: list[str] = Field(default_factory=list)


class KeeperCharacterStateAdjustmentResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    target_actor_id: str = Field(min_length=1, max_length=80)
    target_display_name: str = Field(min_length=1, max_length=80)
    changed_fields: list[str] = Field(min_length=1)
    before: KeeperCharacterStateSnapshot
    after: KeeperCharacterStateSnapshot
    authoritative_event: SessionEvent


class KeeperInventoryAdjustmentRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    operation: InventoryAdjustmentOperation
    item_name: str = Field(min_length=1, max_length=120)
    destination_actor_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
    )
    reason: str = Field(min_length=5, max_length=300)
    adjustment_confirmed: bool

    @field_validator("item_name", "destination_actor_id", "reason")
    @classmethod
    def normalize_inventory_adjustment_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("inventory adjustment text must not be blank")
        return normalized


class KeeperWeaponTransferRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    weapon_kind: Literal["firearm", "melee"]
    weapon_id: str = Field(min_length=1, max_length=120)
    destination_actor_id: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=5, max_length=300)
    transfer_confirmed: bool

    @field_validator("weapon_id", "destination_actor_id", "reason", mode="before")
    @classmethod
    def normalize_transfer_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class KeeperCombatWeaponTransferRequest(KeeperWeaponTransferRequest):
    source_actor_id: str = Field(min_length=1, max_length=80)
    combat_action_actor_id: str = Field(min_length=1, max_length=80)
    reach_confirmed: bool
    full_action_confirmed: bool

    @field_validator("source_actor_id", "combat_action_actor_id", mode="before")
    @classmethod
    def normalize_combat_transfer_actor(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class KeeperWeaponTransferResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    source_actor_id: str
    destination_actor_id: str
    weapon_kind: Literal["firearm", "melee"]
    source_weapon_id: str
    destination_weapon_id: str
    weapon_name: str
    destination_skill_value: int
    weapon_state: SessionWeaponState | None = None
    authoritative_event: SessionEvent
    combat_action_consumed: bool = False
    combat_action_actor_id: str | None = None
    combat_round_number: int | None = None


class KeeperInventorySnapshot(BaseModel):
    actor_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=80)
    inventory: list[str] = Field(default_factory=list)


class KeeperInventoryAdjustmentResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    operation: InventoryAdjustmentOperation
    item_name: str = Field(min_length=1, max_length=120)
    affected_actor_ids: list[str] = Field(min_length=1, max_length=2)
    primary_before: KeeperInventorySnapshot
    primary_after: KeeperInventorySnapshot
    destination_before: KeeperInventorySnapshot | None = None
    destination_after: KeeperInventorySnapshot | None = None
    authoritative_event: SessionEvent


class KeeperScenarioResolutionRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    conclusion_id: str = Field(min_length=1, max_length=120)
    public_epilogue: str = Field(min_length=1, max_length=1200)
    personal_epilogues: PersonalEpilogues = Field(default_factory=dict, exclude_if=lambda value: not value)
    keeper_note: str | None = Field(default=None, min_length=1, max_length=1200)
    override_reason: str | None = Field(default=None, min_length=5, max_length=600)
    resolution_confirmed: bool
    override_confirmed: bool = False

    @field_validator(
        "conclusion_id",
        "public_epilogue",
        "keeper_note",
        "override_reason",
    )
    @classmethod
    def normalize_scenario_resolution_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("scenario resolution text must not be blank")
        return normalized


class KeeperScenarioResolutionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    resolution: ScenarioResolutionRecord
    authoritative_event: SessionEvent


class KeeperClueRevealRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    reveal_confirmed: bool


class KeeperClueDiscoveryResolutionRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    rule_check_receipt_action_id: str | None = Field(default=None, min_length=1, max_length=120)
    no_check_required_confirmed: bool = Field(default=False, strict=True)
    no_check_reason: str | None = Field(default=None, min_length=1, max_length=300)
    outcome: ClueDiscoveryOutcomeKind
    result_narration: str = Field(min_length=1, max_length=600)
    resolution_confirmed: bool
    audience_expansion_confirmed: bool = False
    recipient_actor_ids: list[str] = Field(default_factory=list, max_length=4, exclude_if=lambda value: not value)

    @field_validator(
        "source_player_action_id",
        "rule_check_receipt_action_id",
        "no_check_reason",
        "result_narration",
    )
    @classmethod
    def normalize_keeper_clue_discovery_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("clue discovery resolution text must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_discovery_evidence(self) -> "KeeperClueDiscoveryResolutionRequest":
        if self.no_check_required_confirmed:
            if self.rule_check_receipt_action_id is not None or self.no_check_reason is None:
                raise ValueError("无需检定必须填写 Keeper 理由，且不能附带检定回执。")
        elif self.rule_check_receipt_action_id is None or self.no_check_reason is not None:
            raise ValueError("请提供最终检定回执，或明确确认无需检定并填写理由。")
        if self.outcome == ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS:
            recipients = self.recipient_actor_ids
            if (not 2 <= len(recipients) <= 4 or len(set(recipients)) != len(recipients)
                    or any(not actor.strip() or actor != actor.strip() or len(actor) > 80 for actor in recipients)):
                raise ValueError("指定接收者须为 2–4 名不重复的调查员，并包含本次行动者。")
        elif self.recipient_actor_ids:
            raise ValueError("只有“仅指定调查员可见”可以填写接收者；其他结果请清空选择。")
        return self


class KeeperClueDiscoveryResolutionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    clue_id: str
    clue_title: str
    source_actor_id: str
    source_actor_name: str
    check_kind: str
    check_label: str
    effective_roll_total: int | None = Field(default=None, ge=1, le=100)
    effective_outcome: str
    success: bool | None
    outcome: ClueDiscoveryOutcomeKind
    clue_state: ScenarioClue
    authoritative_event: SessionEvent


class KeeperNpcCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    target_scene_id: str | None = Field(default=None, min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=120)
    initial_attitude: str = Field(min_length=1, max_length=120)
    keeper_motivation: str = Field(min_length=1, max_length=300)
    keeper_fear: str | None = Field(default=None, max_length=300)
    introduce_now: bool = False
    introduction_confirmed: bool = False
    public_note: str | None = Field(default=None, max_length=300)
    registration_confirmed: bool
    combat_profile: NpcCombatPreparation | None = None
    combat_profile_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator("target_scene_id")
    @classmethod
    def normalize_target_scene_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("NPC 所在地点不能留空。")
        return normalized

    @field_validator(
        "name", "role", "initial_attitude", "keeper_motivation", "keeper_fear", "public_note"
    )
    @classmethod
    def normalize_npc_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("NPC 信息不能留空。")
        return normalized

    @model_validator(mode="after")
    def validate_introduction_boundary(self) -> "KeeperNpcCreateRequest":
        if self.combat_profile_confirmed != (self.combat_profile is not None):
            raise ValueError("NPC 战斗资料必须单独核对确认；不配置时不要勾选。")
        if self.introduce_now != self.introduction_confirmed:
            raise ValueError("公开介绍 NPC 需要单独确认。")
        if self.introduce_now != (self.public_note is not None):
            raise ValueError("公开介绍 NPC 时须填写公开安全说明；隐藏登记时不要填写。")
        return self


class KeeperNpcCreateResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    npc_id: str
    scene_id: str
    name: str
    introduced_to_investigators: bool
    receipt_event_id: str
    language_preference: LanguagePreference


class KeeperNpcRelocationRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    target_scene_id: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=1, max_length=300)
    relocation_confirmed: bool
    departure_note: str | None = Field(default=None, min_length=1, max_length=300)
    arrival_note: str | None = Field(default=None, min_length=1, max_length=300)
    witness_notes_confirmed: bool = False
    schedule_id: str | None = Field(default=None, pattern=r"^npc-schedule-[0-9a-f]{32}$", exclude_if=lambda value: value is None)
    arrival_listener_id: str | None = Field(default=None, min_length=1, max_length=80)
    arrival_words: str | None = Field(default=None, min_length=1, max_length=600)
    arrival_conversation_confirmed: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_witness_notes(self) -> "KeeperNpcRelocationRequest":
        if bool(self.departure_note or self.arrival_note) != self.witness_notes_confirmed:
            raise ValueError("目击说明须单独确认；没有说明时不要勾选公开确认。")
        if self.arrival_listener_id or self.arrival_words or self.arrival_conversation_confirmed:
            if not (self.schedule_id and self.arrival_listener_id and self.arrival_words
                    and self.arrival_conversation_confirmed):
                raise ValueError("到场单独交谈须执行日程、选定一人、写下原话并单独确认。")
            if any(note and conversation_text(self.arrival_words) == conversation_text(note)
                   for note in (self.departure_note, self.arrival_note)):
                raise ValueError("请勿将单独交谈的原话同时填入目击说明。")
        return self


class KeeperNpcRelocationResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    npc_id: str
    npc_state: NpcRuntimeState
    language_preference: LanguagePreference


class KeeperNpcScheduleRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    npc_id: str = Field(min_length=1, max_length=160)
    expected_origin_scene_id: str | None = Field(max_length=160)
    target_scene_id: str = Field(min_length=1, max_length=160)
    game_day: int = Field(ge=1, le=9999, strict=True)
    hour: int = Field(ge=0, le=23, strict=True)
    minute: int = Field(ge=0, le=59, strict=True)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)
    registration_confirmed: bool = Field(strict=True)


class KeeperNpcScheduleCancelRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    reason: str = Field(min_length=1, max_length=300)
    cancellation_confirmed: bool = Field(strict=True)


class KeeperNpcScheduleResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    schedule: NpcScheduleEntry
    language_preference: LanguagePreference


class KeeperTimedPlotRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    decision: Literal["narrate", "skip"]
    text: str = Field(min_length=1, max_length=1200)
    confirmed: bool = Field(strict=True)
    recipient_actor_id: RecipientId | None = None
    expected_track_value: TrackValue | None = None
    expected_shared_value: TrackValue | None = None
    recall_revision: MemoryId | None = None


class KeeperNextTimedPlotRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    advance_confirmed: bool = Field(strict=True)
    keep_pending_actions_confirmed: bool = Field(default=False, strict=True)


class KeeperTimedPlotResponse(BaseModel):
    session_id: str
    state_version: int
    entry: TimedPlotEntry


class KeeperNpcInvestigationStartRequest(NpcInvestigationSpec, KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1, strict=True)
    confirmed: bool = Field(strict=True)


class KeeperNpcInvestigationDecisionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    confirmed: bool = Field(strict=True)


class KeeperNpcDispatchRequest(KeeperNpcInvestigationDecisionRequest):
    plan_ids: tuple[Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$")], ...] = Field(
        min_length=1, max_length=ROW_LIMITS["npc"],
    )


class KeeperCompanionRuleRequest(KeeperNpcInvestigationDecisionRequest):
    rule: CompanionRestRule | Literal["off"]


class KeeperCompanionCareRequest(KeeperNpcInvestigationDecisionRequest):
    npc_id: str = Field(min_length=1, max_length=160)
    evidence_id: str | None = Field(default=None, min_length=1, max_length=160)
    choice: CareChoice
    reason: str = Field(default="", max_length=300)


class KeeperNpcInvestigationReasonRequest(KeeperNpcInvestigationDecisionRequest):
    reason: str = Field(min_length=1, max_length=300)


class KeeperNpcMidwayRequest(KeeperNpcInvestigationDecisionRequest):
    recipient_actor_ids: list[str] = Field(min_length=1, max_length=4)
    message: str = Field(min_length=1, max_length=400)
    contact_confirmed: bool = Field(strict=True)


class KeeperMidwayReplyRequest(KeeperNpcInvestigationDecisionRequest):
    revision: str = Field(strict=True, pattern=r"^reply-[a-f0-9]{32}$")
    decision: Literal["missed", "delivered", "helped"]
    feedback: str = Field(strict=True, min_length=1, max_length=400)


class KeeperSeekRequest(KeeperNpcInvestigationDecisionRequest):
    recipient: str = Field(min_length=1, max_length=80)
    interval: int = Field(ge=0, le=1440, strict=True)
    alone: bool = Field(strict=True)
    start: int = Field(ge=0, lt=1440, strict=True)
    end: int = Field(ge=0, lt=1440, strict=True)


class KeeperLeaveLetterRequest(KeeperNpcInvestigationDecisionRequest):
    scene_id: str = Field(min_length=1, max_length=160)
    recipient: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=600)
    enclose_clue: bool = Field(default=False, strict=True)


class KeeperInviteRequest(KeeperLeaveLetterRequest):
    arrival_confirmed: bool = Field(strict=True)
    record_statement: bool = Field(default=False, strict=True)


class KeeperNpcInvestigationReportRequest(KeeperNpcInvestigationDecisionRequest):
    delivery: ReportDelivery
    meeting_scene_id: str | None = Field(default=None, min_length=1, max_length=160)
    arrival_confirmed: bool = Field(default=False, strict=True)
    record_statement: bool = Field(default=False, strict=True)
    recipient_actor_ids: list[str] = Field(min_length=1, max_length=4)
    narration: str = Field(min_length=1, max_length=1200)
    share_linked_clue: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_meeting(self) -> Self:
        if self.record_statement and len(self.narration) > 600:
            raise ValueError("记为证言时请只填同伴原话，最多 600 字；较长叙述请取消勾选。")
        if self.delivery == "rendezvous":
            if not self.meeting_scene_id or not self.arrival_confirmed:
                raise ValueError("请指定碰面地点，并单独确认同伴知道去向、已经赶到。")
        elif self.meeting_scene_id or self.arrival_confirmed:
            raise ValueError("只有选择同伴赶来碰面时，才能确认到场。")
        return self


class KeeperNpcInvestigationResponse(BaseModel):
    session_id: str
    state_version: int
    task: NpcInvestigation


class KeeperCarryNpcAttitudeRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")

    expected_state_version: int = Field(ge=1, strict=True)
    investigator_id: str = Field(min_length=1, max_length=80)
    source_session_id: str = Field(min_length=9, max_length=80, pattern=r"^session-[A-Za-z0-9._-]+$")
    carry_confirmed: bool = Field(strict=True)


class KeeperPersonalNpcAttitudeRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    investigator_id: str = Field(min_length=1, max_length=80)
    stance: str | None = Field(default=None, min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=300)
    reset_to_general: bool = Field(default=False, strict=True)
    confirmed: bool = Field(strict=True)

    @model_validator(mode="after")
    def require_one_change(self) -> Self:
        if self.reset_to_general != (self.stance is None):
            raise ValueError("请填写对本人的态度，或留空并勾选恢复一般态度。")
        return self


class KeeperNpcAttitudeRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    stance: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=300)
    adjustment_confirmed: bool
    public_note: str | None = Field(default=None, min_length=1, max_length=300)
    witness_note_confirmed: bool = False

    @model_validator(mode="after")
    def validate_witness_note(self) -> "KeeperNpcAttitudeRequest":
        if (self.public_note is not None) != self.witness_note_confirmed:
            raise ValueError("现场说明须单独确认；没有说明时不要勾选公开确认。")
        return self


class KeeperNpcAttitudeResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    npc_id: str
    npc_state: NpcRuntimeState
    language_preference: LanguagePreference


class KeeperNpcStateRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    stance: str = Field(min_length=1, max_length=120)
    known_to_investigators: bool
    present_in_current_scene: bool
    public_note: str | None = Field(default=None, min_length=1, max_length=300)
    update_confirmed: bool
    campaign_memory_source_session_id: str | None = Field(
        default=None,
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    campaign_reentry_confirmed: bool = False

    @field_validator("stance", "public_note")
    @classmethod
    def normalize_keeper_npc_state_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("NPC state text must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_public_note_boundary(self) -> "KeeperNpcStateRequest":
        if self.known_to_investigators and self.public_note is None:
            raise ValueError("public NPC state updates require a public-safe note")
        if not self.known_to_investigators and self.public_note is not None:
            raise ValueError("hidden NPC state updates cannot include a public note")
        if bool(self.campaign_memory_source_session_id) != self.campaign_reentry_confirmed:
            raise ValueError(
                "campaign NPC reentry requires both source memory and explicit confirmation"
            )
        return self


class KeeperNpcStateResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    npc_state: NpcRuntimeState
    authoritative_event: SessionEvent


class KeeperCampaignNpcRecallRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    source_session_id: str = Field(
        min_length=9, max_length=80, pattern=r"^session-[A-Za-z0-9._-]+$"
    )
    recall_confirmed: bool
    physical_state_review_confirmed: bool = False


class KeeperNpcHealthRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1)
    hit_points: int = Field(ge=0, le=99)
    kind: NpcHealthRulingKind
    reason: str = Field(min_length=5, max_length=300)
    ruling_confirmed: bool
    survival_confirmed: bool = False

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        return " ".join(value.split()) if isinstance(value, str) else value


class WitnessedEncounter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    peer_npc_id: str = Field(min_length=1, max_length=120)
    manner: Literal["familiar", "stranger"]
    witnesses: list[str] = Field(min_length=1, max_length=4)
    confirmed: bool


class KeeperNpcConversationRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1)
    kind: NpcConversationKind
    text: str = Field(min_length=1, max_length=600)
    publish_to_witnesses: bool = False
    private_listener_id: str | None = Field(default=None, min_length=1, max_length=80, strict=True)
    approach_plan_id: str | None = Field(default=None, min_length=1, max_length=160, strict=True)
    investigation_plan_id: str | None = Field(default=None, min_length=1, max_length=160)
    record_confirmed: bool
    recognition: RecognitionBeat | None = None
    recognition_confirmed: bool = Field(default=False, strict=True)
    encounter: WitnessedEncounter | None = None

    _normalize_text = field_validator("text")(conversation_text)


class KeeperNpcConversationFollowUpRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1)
    status: NpcConversationStatus
    note: str = Field(min_length=1, max_length=600)
    follow_up_confirmed: bool

    _normalize_note = field_validator("note")(conversation_text)


class KeeperNpcDialogueResolutionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1)
    source_player_action_id: str = Field(min_length=1, max_length=80)
    kind: NpcConversationKind
    text: str = Field(min_length=1, max_length=600)
    dialogue_confirmed: bool
    restore_recognition: bool = Field(default=False, strict=True)
    reunite_npcs: bool = Field(default=False, strict=True)
    pledge_decision: Literal["accept", "fulfilled", "broken", "closed"] | None = None
    pledge_stance: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"\S")
    pledge_stance_confirmed: bool = Field(default=False, strict=True)
    clue_seen: bool = Field(default=False, strict=True)
    # Omitted: ordinary dialogue. Empty: the Keeper explicitly chose not to take the job.
    favor_plan_id: str | None = Field(default=None, max_length=160, strict=True, exclude_if=lambda v: v is None)
    investigation_plan_id: str | None = Field(default=None, min_length=1, max_length=160)

    _normalize_text = field_validator("text")(conversation_text)

    @model_validator(mode="after")
    def confirm_pledge_stance(self) -> Self:
        if bool(self.pledge_stance) != self.pledge_stance_confirmed or (
            self.pledge_stance and self.pledge_decision not in {"fulfilled", "broken", "closed"}
        ):
            raise ValueError("调整个人态度时，请一并裁定原约定、填写新态度并单独确认。")
        return self


class InvestigatorNpcConversationShareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    target_actor_ids: list[str] = Field(min_length=1, max_length=8)
    share_confirmed: bool


class KeeperNpcConversationShareDecisionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")
    expected_state_version: int = Field(ge=1)
    approved: bool
    decision_confirmed: bool


class KeeperLocationStateRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    access_state: LocationAccessState
    keeper_condition: str = Field(min_length=1, max_length=600)
    known_to_investigators: bool
    public_summary: str | None = Field(default=None, min_length=1, max_length=400)
    update_confirmed: bool
    campaign_memory_source_session_id: str | None = Field(
        default=None,
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    campaign_reentry_confirmed: bool = False

    @field_validator("keeper_condition", "public_summary")
    @classmethod
    def normalize_keeper_location_state_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("location state text must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_public_and_campaign_boundaries(self) -> "KeeperLocationStateRequest":
        if self.known_to_investigators != (self.public_summary is not None):
            raise ValueError(
                "public location state requires a public summary, and hidden state forbids it"
            )
        if bool(self.campaign_memory_source_session_id) != self.campaign_reentry_confirmed:
            raise ValueError(
                "campaign location reentry requires both source memory and explicit confirmation"
            )
        return self


class KeeperLocationStateResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    scene_id: str
    scene_title: str
    location_state: SessionLocationState
    authoritative_event: SessionEvent


class KeeperCampaignThreadContinuationRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    source_session_id: str = Field(
        min_length=9,
        max_length=80,
        pattern=r"^session-[A-Za-z0-9._-]+$",
    )
    source_objective_id: str = Field(min_length=1, max_length=160)
    public_note: str | None = Field(default=None, min_length=1, max_length=300)
    continuation_confirmed: bool

    @field_validator("source_objective_id", "public_note")
    @classmethod
    def normalize_campaign_thread_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("campaign thread continuation text must not be blank")
        return normalized


class KeeperCampaignThreadContinuationResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    continuation: CampaignThreadContinuationRecord
    prompt: QueuedKPPrompt
    authoritative_event: SessionEvent


class KeeperNpcSocialResolutionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")

    expected_state_version: int = Field(ge=1)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    rule_check_receipt_action_id: str = Field(min_length=1, max_length=120)
    outcome: NpcSocialOutcomeKind
    stance_scope: Literal["personal", "general"] | None = None
    stance: str = Field(min_length=1, max_length=120)
    public_response: str = Field(min_length=1, max_length=600)
    resolution_confirmed: bool

    @field_validator(
        "source_player_action_id",
        "rule_check_receipt_action_id",
        "stance",
        "public_response",
    )
    @classmethod
    def normalize_keeper_npc_social_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("NPC social resolution text must not be blank")
        return normalized


class KeeperNpcSocialResolutionResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    npc_id: str
    npc_name: str
    source_actor_id: str
    source_actor_name: str
    check_label: str
    check_mode: NpcSocialCheckMode
    effective_roll_total: int = Field(ge=1, le=100)
    effective_outcome: str
    success: bool
    outcome: NpcSocialOutcomeKind
    stance_scope: Literal["personal", "general"]
    effective_stance: str
    npc_state: NpcRuntimeState
    authoritative_event: SessionEvent


class KeeperPurchaseRequest(KeeperLiveControlRequest):
    actor_id: str = Field(min_length=1, max_length=80)
    item_name: str = Field(min_length=1, max_length=120)
    price_cents: int = Field(ge=0)
    consistent_with_living_standard: bool = False
    add_to_inventory: bool = True
    expected_state_version: int | None = Field(default=None, ge=1)

    @field_validator("item_name")
    @classmethod
    def normalize_item_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("购买项目不能为空。")
        return normalized


class KeeperPurchaseResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    actor_id: str
    purchase: InvestigatorPurchaseRecord
    financial_state: SessionInvestigatorFinancialState


class UpdateSessionLifecycleRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    target_status: SessionStatus
    expected_state_version: int | None = Field(default=None, ge=1)
    language_preference: LanguagePreference | None = None
    opening_ties: CaseTieDistribution | None = Field(default=None, exclude_if=lambda value: value is None)


class KeeperParticipantAttendanceRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    actor_id: str = Field(min_length=1, max_length=80)
    status: ParticipantAttendanceStatus
    keeper_npc_sweep_defense_proxy_enabled: bool = False
    absence_reason: str | None = Field(default=None, min_length=1, max_length=240)
    expected_state_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None

    @field_validator("absence_reason", mode="before")
    @classmethod
    def normalize_absence_reason(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip()
            return normalized or None
        return value

    @model_validator(mode="after")
    def validate_attendance_request(self) -> "KeeperParticipantAttendanceRequest":
        if self.status == ParticipantAttendanceStatus.ABSENT:
            if self.absence_reason is None:
                raise ValueError("标记缺席时必须填写 Keeper 可见原因。")
            return self
        if self.keeper_npc_sweep_defense_proxy_enabled:
            raise ValueError("在场调查员不能开启 NPC 扫射防御代管。")
        if self.absence_reason is not None:
            raise ValueError("标记在场时不能同时提交缺席原因。")
        return self


class KeeperParticipantAttendanceResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    attendance: ParticipantAttendanceState


class KeeperLiveControlResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    target_id: str = Field(min_length=1)
    target_type: str = Field(min_length=1)
    receipt_event_id: str | None = Field(default=None, min_length=1, max_length=120, exclude_if=lambda value: value is None)


class RollbackRequest(BaseModel):
    target_version: int = Field(ge=1)
    language_preference: LanguagePreference | None = None


class RollbackResponse(BaseModel):
    message: str
    session_id: str
    state_version: int
    language_preference: LanguagePreference
    current_view: InvestigatorView


class SessionImportWarning(BaseModel):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    ref: str | None = None
    source_id: str | None = None


class SessionImportResponse(BaseModel):
    original_session_id: str
    new_session_id: str
    state_version: int
    warnings: list[SessionImportWarning] = Field(default_factory=list)


class SessionCheckpointSummary(BaseModel):
    checkpoint_id: str = Field(min_length=1)
    source_session_id: str = Field(min_length=1)
    source_session_version: int = Field(ge=1)
    label: str = Field(min_length=1, max_length=80)
    note: str | None = None
    created_at: datetime
    created_by: str | None = None


class SessionCheckpoint(SessionCheckpointSummary):
    snapshot_payload: dict[str, Any]


class CreateCheckpointRequest(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    note: str | None = None
    operator_id: str | None = Field(default=None, min_length=1, max_length=80)
    language_preference: LanguagePreference | None = None

    @field_validator("label")
    @classmethod
    def _normalize_label(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("label must not be empty")
        return normalized

    @field_validator("note")
    @classmethod
    def _normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class CreateCheckpointResponse(BaseModel):
    message: str
    session_id: str
    checkpoint: SessionCheckpointSummary


class UpdateCheckpointRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    note: str | None = None
    operator_id: str | None = Field(default=None, min_length=1, max_length=80)
    language_preference: LanguagePreference | None = None

    @field_validator("label")
    @classmethod
    def _normalize_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("label must not be empty")
        return normalized

    @field_validator("note")
    @classmethod
    def _normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class UpdateCheckpointResponse(BaseModel):
    message: str
    session_id: str
    checkpoint: SessionCheckpointSummary


class ListCheckpointsResponse(BaseModel):
    session_id: str
    checkpoints: list[SessionCheckpointSummary] = Field(default_factory=list)


class RestoreCheckpointRequest(BaseModel):
    language_preference: LanguagePreference | None = None


class RestoreCheckpointResponse(BaseModel):
    checkpoint_id: str
    source_session_id: str
    new_session_id: str
    state_version: int
    warnings: list[SessionImportWarning] = Field(default_factory=list)


class DeleteCheckpointResponse(BaseModel):
    message: str
    session_id: str
    checkpoint_id: str


class SessionCheckpointExportPayload(BaseModel):
    format_version: int = Field(default=1, ge=1)
    exported_at: datetime
    checkpoint: SessionCheckpoint

    @field_validator("format_version")
    @classmethod
    def _validate_format_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("unsupported checkpoint export format_version")
        return value


class ImportCheckpointResponse(BaseModel):
    message: str
    checkpoint: SessionCheckpointSummary
    original_checkpoint_id: str = Field(min_length=1)


SessionEvent.model_rebuild()
DraftAction.model_rebuild()
ReviewedAction.model_rebuild()
AuthoritativeAction.model_rebuild()
BeatCondition.model_rebuild()
BeatConsequence.model_rebuild()
SessionCharacterState.model_rebuild()
SessionState.model_rebuild()
InvestigatorView.model_rebuild()
