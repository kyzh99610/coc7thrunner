from __future__ import annotations

from coc_runner.domain.action_audience import draft_result_audience_expands
from coc_runner.domain.models import ActionEffects, AuthoritativeAction, ScenarioClue

from coc_runner.api.web_live_table import is_keeper_speech, keeper_table, player_table
from coc_runner.api.web_keeper_page import (
    default_keeper_tab, render_agenda, render_keeper_entry, render_keeper_tool, render_next_step,
    render_party, urgent_actor_ids, waiting_sanity_count,
)
from coc_runner.api.web_keeper_review_receipt import (
    REVIEW_RECEIPT_RESULTS, review_receipt_audit_id, saved_review_receipt,
)
from coc_runner.api.web_environmental_damage import read_damage_form, damage_request, render_environmental_damage
from coc_runner.domain.environmental_damage import ENVIRONMENTAL_DAMAGE
from coc_runner.domain.npc_attitude import npc_attitude_text
from coc_runner.api.web_keeper_objectives import (
    read_objective_form, objective_request, objective_creation_request, render_keeper_objectives,
)
from coc_runner.api.web_session_record import render_record_downloads
from coc_runner.api.web_keeper_history import keeper_history_href, render_keeper_history, HistoryKind, HistoryScope
from coc_runner.api.web_recovery_receipts import RECOVERY_CONTROL_RECEIPTS, recovery_receipt_lines
from coc_runner.api.web_investigation_map import investigation_map_href, render_investigation_map
from coc_runner.api.web_personal_decision import decision_link, keeper_decision_context, render_decisions
from coc_runner.api.web_personal_memory import memory_cards, memory_link, read_memory_form
from coc_runner.domain.investigation_map import build_investigation_map
from coc_runner.domain.document_consultation import comparison_sources
from coc_runner.domain.personal_decision import ANSWER_TO
from coc_runner.api.web_keeper_conflict_guidance import keeper_conflict_guidance, render_keeper_conflict_guidance
from coc_runner.api.web_session_autosaves import autosaves_href, render_autosaves, render_unreadable_sessions
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.session_autosave import AutosaveRestoreRequest
from coc_runner.api.web_session_restore_copy import render_restore_copy_identity
from coc_runner.application.session_restore_copy import restore_session_copy
from coc_runner.domain.session_restore_copy import RestoreCopyConflict, RestoreCopyIdentity

from coc_runner.api.web_keeper_clue_correction import (
    clue_correction_href, read_clue_correction_form, render_clue_correction,
)
from coc_runner.domain.clue_correction import KeeperClueCorrectionRequest

from coc_runner.domain.chase_time_action import KeeperChaseNoRollActionRequest
from coc_runner.domain.combat_time_action import KeeperCombatNoRollActionRequest
from coc_runner.application.source_check_workflow import pending_check_source_ids

from coc_runner.application.investigator_card_export import build_investigator_card_export
from coc_runner.api.web_investigator_card import render_investigator_card
from coc_runner.api.web_character_background import (
    background_href, background_request, render_background_editor, render_own_background,
)

from coc_runner.api.web_weapon_transfer import (
    render_keeper_weapon_transfers, render_weapon_inventory, render_keeper_combat_weapon_transfers,
)
from coc_runner.domain.models import ClueProgressState, KeeperWeaponTransferRequest, KeeperCombatWeaponTransferRequest

from coc_runner.domain.first_aid import FIRST_AID_RECEIPT, first_aid_combat_action
from coc_runner.domain.wound_treatment import WOUND_TREATMENT_RECEIPT
from coc_runner.domain.models import KeeperWoundTreatmentRequest
from coc_runner.api.web_wound_treatment import (
    keeper_treatment_form, read_treatment_form, treatment_summary,
)
from coc_runner.api.web_wound_consciousness import render_wound_consciousness
from coc_runner.domain.investigator_activity import (
    active_action_block_reason, active_check_block_reason, active_defense_block_reason,
)
from coc_runner.domain.npc_attack_cancellation import KeeperNpcAttackCancelRequest, npc_attack_cancellation_choices
from coc_runner.api.web_npc_attack_cancellation import render_keeper_npc_attack_cancellations
from coc_runner.domain.unopposed_npc_attack import KeeperUnopposedNpcAttackRequest, unopposed_attack_choices
from coc_runner.api.web_unopposed_npc_attack import render_unopposed_npc_attacks
from coc_runner.domain.pending_attack_cancellation import KeeperPendingAttackCancelRequest, pending_attack_choices
from coc_runner.api.web_pending_attack_cancellation import render_keeper_pending_attack_cancellations
from coc_runner.domain.wound_consciousness import KeeperWoundConsciousnessRequest, WOUND_CONSCIOUSNESS_RECEIPT

from coc_runner.application.player_declaration_withdrawal import withdrawal_block_reason
from coc_runner.application.clue_discovery_without_check import clue_discovery_without_check_block_reason
from coc_runner.domain.player_declaration import (
    PLAYER_DECLARATION_WITHDRAWAL, PlayerDeclarationWithdrawalRequest,
)
from coc_runner.api.web_player_declaration import render_declaration_withdrawal, render_pending_declaration_conflict
from coc_runner.api.web_investigator_tracks import (
    render_keeper_investigator_tracks, render_keeper_shared_tracks, render_own_investigator_tracks,
)
from coc_runner.api.web_narration_tracks import (
    keeper_track_receipt, parse_track_settlement, render_narration_tracks,
)
from coc_runner.api.web_keeper_review_copy import (
    draft_effect_lines,
)
from coc_runner.api.web_keeper_narration_copy import (
    keeper_narration_validation_message, read_keeper_narration_form,
)
from coc_runner.api.web_keeper_ending_copy import (
    keeper_ending_validation_message,
    human_ending_recipients, personal_epilogues_from_form, read_keeper_ending_form,
    render_personal_epilogue_fields, render_saved_personal_epilogues,
)
from coc_runner.api.web_sanity_loss import render_keeper_sanity_periods, render_sanity_loss_summary
from coc_runner.domain.models import KeeperSanityConditionRequest, KeeperSanityPeriodRequest
from coc_runner.api.web_sanity_condition import render_keeper_sanity_conditions, render_sanity_condition
from coc_runner.api.web_campaign_roster import (
    parse_follow_up_roster, parse_previous_browser_join, render_follow_up_roster, render_follow_up_time_notice,
    roster_validation_copy,
)
from coc_runner.domain.secrets import project_investigator_follow_up
from coc_runner.api.web_sanity_treatment import render_keeper_sanity_treatments, render_sanity_treatment
from coc_runner.domain.models import KeeperSanityTreatmentRequest, KeeperSanityTreatmentRulingRequest
from coc_runner.domain.models import SanIntCheckRequest
from coc_runner.api.web_san_int import render_investigator_san_int, render_keeper_san_int

from coc_runner.domain.investigator_location import (
    investigator_scene, investigators_at_scene, player_declaration_audience, investigator_movement_blocker,
)
from coc_runner.domain.investigator_travel_request import (
    TRAVEL_REQUEST_KEY, KeeperGroupTravelConfirmationRequest, KeeperTravelConfirmationRequest, recorded_travel_request,
)
from coc_runner.api.web_investigator_travel_request import (
    read_group_travel_form, render_keeper_travel_requests, render_pending_travel_reference, render_travel_request_selector,
)
from coc_runner.domain.combat_withdrawal import combat_rescue_candidates
from coc_runner.api.web_combat_start import (
    combat_start_selection, read_combat_start_form,
)
from coc_runner.api.web_npc_health import render_keeper_npc_health
from coc_runner.api.web_npc_profile_revision import (
    npc_profile_href, profile_request, read_profile_form, render_keeper_npc_profile,
)
from coc_runner.api.web_keeper_npc_registration import (
    read_npc_registration_form, registration_error_copy, registration_profile, render_npc_registration,
)
from coc_runner.api.keeper_prompt_submission import read_keeper_prompt_form, keeper_prompt_version
from coc_runner.api.keeper_collaboration_queue import collaboration_queue_items, read_collaboration_queue_form
from coc_runner.api.web_keeper_prompt_queue import KeeperPromptQueueQuery, queue_href, queue_source_matches, render_keeper_prompt_queue
from coc_runner.domain.models import KeeperNpcHealthRequest
from coc_runner.domain.models import KeeperCombatArrivalRequest
from coc_runner.domain.models import KeeperChaseParticipantExitRequest
from coc_runner.api.web_combat import npc_condition_label, unanswered_attack
from coc_runner.api.web_investigator_combat import render_investigator_combat
from coc_runner.api.web_keeper_campaign import render_keeper_campaign_reference
from coc_runner.api.web_keeper_combat import render_keeper_combat
from coc_runner.api.web_keeper_chase import render_keeper_chase
from coc_runner.api.web_investigator_chase import render_investigator_chase
from coc_runner.api.web_npc_conversation import (
    render_private_addresses, private_listener_choices, render_npc_approaches,
    render_personal_pledges, render_pledge_selector,
    render_keeper_npc_conversations,
    render_visible_npc_conversations,
    render_npc_conversation_action_selector,
    render_npc_conversation_action_reference,
)
from coc_runner.domain.npc_conversation import npc_conversation_reference_payload
from coc_runner.domain.clue_action_reference import clue_reference_payload
from coc_runner.api.web_clue_reference import (
    comparison_clue_ids, render_clue_action_selector, render_keeper_clue_review,
)
from coc_runner.api.web_clue_handouts import render_clue_handout, render_received_inserts
from coc_runner.api.web_document_consultation import (
    consultation_link, keeper_citations, keeper_consultations, read_consultation, render_consultations,
)
from coc_runner.application.document_consultation import submit_consultation
from coc_runner.api.web_field_visit import investigator_visits, keeper_visits, read_field_form
from coc_runner.application.field_visit import record_field_visit
from coc_runner.api.web_scene_moments import investigator_moments, keeper_moments, read_sighting_form
from coc_runner.application.scene_moments import send_sighting
from coc_runner.application.handout_recovery import record_copy_change
from coc_runner.api.web_handout_recovery import investigator_recovery, keeper_recovery, read_copy_form
from coc_runner.domain.handout_recovery import missing_copies
from coc_runner.application.personal_memory import change_memory
from coc_runner.application.npc_investigation import propose_midway_reply
from coc_runner.api.web_handout_delivery import (
    investigator_reading_hints, read_delivery_form, read_handout_fields, read_study_form, read_study_check_form,
    personal_pair_notes, read_pair_form, read_reply_form, render_delivery_controls, render_reading_hints,
    render_pairing_notice, render_reading_invitations,
)
from coc_runner.application.handout_delivery import (
    arrange_reading, deliver_page, is_study_adjustment, reply_to_reading, request_study_check, study_page,
)
from coc_runner.api.web_case_ties import parse_opening_ties, render_investigator_opening, render_keeper_ties
from coc_runner.api.web_personal_npc_attitude import keeper_attitude_controls
from coc_runner.api.web_npc_recognition import LABELS as RECOGNITION_LABELS, keeper_recognition, personal_gaps
from coc_runner.api.web_npc_encounters import keeper_encounters
from coc_runner.domain.scenario_handouts import (
    authored_clue_handouts, investigator_clue_handouts, page_offers, received_pages,
)
from coc_runner.api.web_archived_clue_reference import (
    archived_clue_picker_page, archived_handout_text,
    render_archived_clue_reference, render_archived_clue_selector,
)
from coc_runner.domain.archived_clue_reference import archived_clue_reference_payload
from coc_runner.api.web_npc_conversation_submission import (
    WITNESS_FIELDS, read_npc_conversation_form,
)
from coc_runner.api.web_development_history import render_keeper_development_history
from coc_runner.domain.draft_review_context import draft_context_version_drift
from coc_runner.domain.investigator_notebook import InvestigatorNotebookRequest
from coc_runner.api.web_investigator_notebook import (
    read_notebook_evidence_form, render_investigator_notebook, render_keeper_notebooks,
)
from coc_runner.api.web_notebook_communication import read_notebook_share_form, share_version, render_keeper_notebook_shares
from coc_runner.domain.notebook_communication import ExcerptContent, NotebookShareRequest, NotebookShareDecision, NotebookShareWithdrawal
from coc_runner.domain.models import (
    InvestigatorNpcConversationShareRequest, KeeperNpcConversationShareDecisionRequest,
    KeeperNpcDialogueResolutionRequest,
)
from coc_runner.application.check_prompt_workflow import pending_check_prompts, unresolved_combat_check_sources
from coc_runner.application.check_prompt_workflow import relief_options, unresolved_chase_check_sources
from coc_runner.domain.chase_course import KeeperChaseObstacleRemovalRequest, KeeperChaseObstaclePlacementRequest
from coc_runner.domain.chase_quarry import KeeperQuarryChaseActionRequest, InvestigatorQuarryChaseActionRequest
from coc_runner.api.web_chase import quarry_form_parameters
from coc_runner.domain.models import KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest
from coc_runner.domain.companion_check import companion_candidates, relief_day, spent_relief
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS
from coc_runner.api.web_check_prompt import (
    COMPANION_FIELDS, parse_companion_spec, render_relief_choices,
    render_keeper_check_requests, render_investigator_check_requests, required_difficulty_copy,
    no_roll_action_cost_copy,
)
from coc_runner.api.web_investigator_next_action import (
    render_active_investigator_next_action, render_investigator_lifecycle_next_action,
)
from coc_runner.api.web_investigator_places import render_investigator_places

import json
import hashlib
import hmac
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from html import escape
from typing import Any, Literal, Mapping
from urllib.parse import quote, urlencode
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.ai_provenance_panel import ai_provenance_version_consistency
from coc_runner.api.dependencies import (
    get_knowledge_service,
    get_local_llm_service,
    get_session_service,
)
from coc_runner.api.json_file_upload import read_json_file_upload
from coc_runner.api.local_web_trust import (
    previous_session_role_for_join,
    session_role_from_request,
    has_local_keeper_access,
    set_session_role_cookie,
    session_role_cookie_value,
    clear_session_role_cookie,
)
from coc_runner.api.session_role_start import (
    prepare_session_role_start,
    reserve_restored_session_role,
)
from coc_runner.api.session_role_visibility import session_directories, visible_keeper_sessions
from coc_runner.api.web_session_directory import (
    investigator_directory_entry, keeper_directory_entry, render_campaign_directory,
)
from coc_runner.api.web_session_reentry import render_session_reentry
from coc_runner.api.web_scene_knowledge import (
    render_discovery_route_introductions,
    render_keeper_scene_entry_progress,
    render_keeper_scene_introductions,
)
from coc_runner.api.web_clue_share_scene import (
    clue_remote_contact_form_values, investigator_clue_share_scene_form_values, investigator_clue_share_scene_options,
    render_clue_remote_contact, render_clue_share_scene_choices, render_investigator_clue_share_scene_options,
    scene_introduction_form_values,
)
from coc_runner.domain.scene_knowledge import requested_scene_introduction_ids
from coc_runner.domain.scene_knowledge import KeeperSceneIntroductionRequest
from coc_runner.api.web_investigator_navigation import (
    investigator_href, render_investigator_sidebar,
    render_investigator_directory_sidebar, render_investigator_session_card,
    render_investigator_history, render_investigator_clues,
)
from coc_runner.api.web_world_memory import (
    location_access_label as _location_access_label,
    render_world_history_archive,
)
from coc_runner.api.web_case_memory import (
    render_case_memory_cards as _render_case_memory_cards,
    render_case_history_archive,
)
from coc_runner.application.session_continuity import deterministic_follow_up_session_id
from coc_runner.api.xlsx_file_upload import read_xlsx_file_upload
from coc_runner.api.campaign_setup import (
    build_setup_request, default_setup_form_values, list_imported_character_options,
    normalize_setup_form_values, setup_investigator_profiles,
)
from coc_runner.api.web_forms import normalize_form_text, read_form_payload
from coc_runner.api.web_campaign_settings import CAMPAIGN_FORM_FIELDS, render_campaign_settings
from coc_runner.application.push_check_workflow import push_allowed_for_result
from coc_runner.api.routes.character_sheet_review import router as character_sheet_review_router
from coc_runner.api.routes.setup_seat_card import router as setup_seat_card_router
from coc_runner.api.scenario_form import parse_draft, problems
from coc_runner.api.scenario_writer_access import writer_token
from coc_runner.api.setup_scenarios import SETUP_SCENARIOS, find_setup_scenario
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_workcopy import SavedScenarioWorkCopy
from coc_runner.api.web_library import render_library, render_note_editor, render_rule_search
from coc_runner.api.web_navigation import render_keeper_sidebar, status_label, status_pill
from coc_runner.api.web_session_home import render_home_actions, render_keeper_case_card
from coc_runner.api.web_session_lobby import (
    render_access_codes, render_delete_campaign, render_invites, render_lobby, render_public_events,
)
from coc_runner.api.web_setup_page import DRAFT_PREFIX, render_sample_start, render_setup_form, resolve_campaign_choices
from coc_runner.api.web_app_layout import PageTab, local_time, render_message_page, render_tabs, render_web_app_shell
from coc_runner.api.web_character_card import render_character_card
from coc_runner.api.web_investigator_results import render_investigator_result
from coc_runner.api.web_keeper_results import render_keeper_result
from coc_runner.api.web_investigator_page import (
    render_action_extras, render_inbox, render_investigator_head, render_known_clues, render_player_note, render_requested,
    render_scene_card, render_skill_table, render_vitals,
)
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import (
    build_player_turn_token, extract_source_player_action_ids, finalized_rule_check_receipt_ids,
    pending_draft_rule_check_receipt_ids, inspect_player_turn, resolve_player_action_expected_version,
    resolve_player_rule_check_expected_version,
)
from coc_runner.domain.turn_evidence import KEEPER_SCENE_TRANSITION_ACTION_TYPE
from coc_runner.application.scenario_resolution import (
    blocker_label,
    collect_scenario_resolution_runtime_blockers,
)
from coc_runner.application.session_continuity import collect_follow_up_session_blockers
from coc_runner.application.session_service import SessionService
from coc_runner.domain.combat import (
    CombatEndReason, CombatStatus, FightingManeuverEffect, NpcAttackMode, NpcCombatStatus,
)
from coc_runner.domain.automatic_fire import (
    FirearmFiringMode,
)
from coc_runner.domain.clue_discovery import ClueDiscoveryOutcomeKind, clue_discovery_available
from coc_runner.domain.character_creation import effective_investigator_skill_scores
from coc_runner.domain.development import cthulhu_mythos_skill_value
from coc_runner.domain.chase import (
    ChaseActionType,
    ChaseDirection,
    ChaseFirearmMode,
    ChaseObstacleKind,
    ChaseRulesProfile,
)
from coc_runner.domain.errors import ConflictError, StoredSessionUnreadable
from coc_runner.domain.investigator_finances import format_usd_cents
from coc_runner.domain.inventory_adjustment import InventoryAdjustmentOperation
from coc_runner.domain.group_skill_check import (
    GroupSkillCheckResolutionMode,
    GroupSkillCheckSkillMode,
)
from coc_runner.domain.combined_skill_check import CombinedSkillCheckResolutionMode
from coc_runner.domain.opposed_check import OpposedCheckReferenceKind
from coc_runner.domain.npc_social import (
    NpcSocialCheckMode,
    NpcSocialOutcomeKind,
    classify_npc_social_skill,
)
from coc_runner.domain.location_state import LocationAccessState
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.world_time import (
    MINUTES_PER_DAY,
    format_elapsed_minutes,
    format_world_time,
)
from coc_runner.api.web_npc_schedule import render_keeper_npc_schedule, render_npc_schedule_notice, npc_schedule_due_count
from coc_runner.api.web_timed_plot import (
    event_time_html, missing_timed_plot_reason, render_clock_checkpoint_hint, render_clock_plan_completion_notice,
    render_keeper_clock_plan, render_keeper_timed_plot, render_next_timed_plot_advance,
    render_timed_plot_notice, timed_plot_due_count,
)
from coc_runner.api.web_companion_care import pending_care_count
from coc_runner.api.web_npc_midway import midway_choices, personal_reply_controls, render_midway_letters, reply_blockers
from coc_runner.api.web_npc_letter import investigator_letters, keeper_letters
from coc_runner.api.web_npc_seek import investigator_visits_from_npcs, keeper_visit_controls
from coc_runner.application.npc_investigation import open_letter
from coc_runner.application.npc_seek import answer_visit
from coc_runner.domain.npc_investigation_breaks import resume_blocker
from coc_runner.domain.npc_agenda import next_priority_stop, next_searches
from coc_runner.domain.npc_arrival import scheduled_audiences
from coc_runner.domain.npc_investigation import joint_searches, next_joint_pause, partner_blocker
from coc_runner.domain.npc_approach import approach_cues, next_approach_pause
from coc_runner.api.web_npc_investigation import (
    departure_warnings,
    npc_investigation_attention, render_investigation_clock_hint, render_keeper_npc_investigations, render_npc_investigation_notice,
)
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, ClearSanAftermathRequest, CharacterAttributes,
    CloseDevelopmentPhaseRequest, CreateCheckpointRequest,
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE, DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE, DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE, EndCombatContextRequest,
    KeeperCombatWithdrawalRequest, InvestigatorAttributeCheckRequest,
    InvestigatorCombinedSkillCheckRequest, InvestigatorPromptedOpposedCheckRequest,
    InvestigatorChaseActionRequest, InvestigatorChaseNpcFirearmAttackRequest,
    InvestigatorChaseNpcMeleeAttackRequest, InvestigatorClueShareRequest, InvestigatorFirearmAimRequest,
    InvestigatorFirstAidRequest, InvestigatorNpcDefenseRequest,
    InvestigatorNpcFightingManeuverDefenseRequest, InvestigatorNpcFightingManeuverRequest,
    InvestigatorNpcFirearmResponseRequest, InvestigatorNpcFirearmAttackRequest,
    InvestigatorNpcAutomaticFireAttackRequest, AutomaticFireSweepTargetAllocation,
    InvestigatorNpcAutomaticFireSweepRequest, InvestigatorNpcAutomaticFireResponseRequest,
    InvestigatorNpcAutomaticFireSweepResponseRequest, InvestigatorNpcMeleeAttackRequest,
    InvestigatorFirearmReloadRequest, InvestigatorCompanionReliefRequest, InvestigatorLuckSpendRequest,
    InvestigatorLuckRecoveryRequest, InvestigatorPushCheckRequest,
    InvestigatorPushedCheckExecutionRequest, InvestigatorSanCheckRequest, InvestigatorSkillCheckRequest,
    InvestigatorSkillDevelopmentRequest, KEEPER_COMBINED_SKILL_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_COMBINED_SKILL_CHECK_PROMPT_CANCEL_ACTION_TYPE, KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_OPPOSED_CHECK_PROMPT_CANCEL_ACTION_TYPE, KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_CANCEL_ACTION_TYPE, KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE, KeeperClueDiscoveryResolutionRequest,
    KeeperCampaignThreadContinuationRequest, KeeperClueRevealRequest,
    KeeperCharacterStateAdjustmentRequest, KeeperInvestigatorTrackRequest, KeeperSharedTrackRequest,
    KeeperInventoryAdjustmentRequest, KeeperFollowUpSessionRequest, KeeperScenarioResolutionRequest,
    KeeperCombinedSkillCheckPromptCancelRequest, KeeperCombinedSkillCheckPromptRequest,
    KeeperOpposedCheckPromptCancelRequest, KeeperOpposedCheckPromptRequest,
    KeeperGroupSkillCheckResolutionRequest, KeeperLocationStateRequest, KeeperNpcCreateRequest,
    KeeperNpcRelocationRequest, KeeperNpcAttitudeRequest, KeeperCarryNpcAttitudeRequest,
    KeeperPersonalNpcAttitudeRequest, KeeperCampaignNpcRecallRequest, KeeperNpcConversationRequest,
    KeeperNpcConversationFollowUpRequest, KeeperNpcStateRequest, KeeperNpcAttackDeclarationRequest,
    KeeperNpcAutomaticFireSweepDeclarationRequest, KeeperNpcAutomaticFireSweepProxyResponseRequest,
    KeeperNpcAutomaticFireSweepTargetAllocation, KeeperNpcFightingManeuverDeclarationRequest,
    KeeperNpcMeleeDefenseRequest, KeeperNpcFightingManeuverDefenseRequest,
    KeeperNpcFightingManeuverEffectClearRequest, KeeperInvestigatorFightingManeuverEffectClearRequest,
    KeeperNpcFirearmAimRequest, KeeperNpcFirearmReloadRequest, KeeperNpcFirearmRepairRequest,
    KeeperCombatNpcDistanceRequest, KeeperCombatSweepTransitionRequest,
    KeeperNpcSocialResolutionRequest, KeeperPromptStatus, KeeperMagicPointRecoveryRequest,
    KeeperNarrationRequest, KeeperOutcomeReportRequest, KeeperCampaignWorldTimeAdoptRequest,
    KeeperClueCreateRequest, KeeperSceneCreateRequest, KeeperSceneTransitionRequest,
    KeeperInvestigatorSceneRequest, KeeperSceneFocusRequest, KeeperWorldTimeAdvanceRequest,
    KeeperWorldTimeInitializeRequest, KeeperWorldCalendarAnchorRequest, KeeperScenarioClockStartRequest,
    KeeperPurchaseRequest, KeeperParticipantAttendanceRequest,
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE, INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE, KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE, KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
    KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE, KeeperPushCheckDecisionRequest,
    KeeperClueShareDecisionRequest, KeeperChaseDecision, KeeperChaseDecisionRequest,
    KeeperChaseNpcFirearmResolutionRequest, KeeperChaseNpcMeleeDefenseRequest,
    KeeperPushCheckAuthorizationCancelRequest, KeeperSanCheckPromptCancelRequest,
    KeeperSanCheckPromptRequest, KeeperWoundResolution, KeeperWoundRecoveryRequest,
    KeeperWoundResolutionRequest, OpenDevelopmentPhaseRequest, ParticipantAttendanceStatus,
    ParticipantKind, PlayerActionRequest, ReviewDraftRequest, SessionState, SessionStatus,
    StartCombatContextRequest, StartChaseRequest, UpdateChaseStageRequest, UpdateCheckpointRequest,
    UpdateKeeperPromptRequest, UpdateSessionLifecycleRequest, VisibilityScope, ViewerRole,
)
from coc_runner.domain.scenario_beat_outcome import (
    investigator_personal_ending_choices,
)
from coc_runner.domain.scenario_resolution import (
    EXCLUDED_OUTCOME_BLOCKER_PREFIX,
    keeper_afterword_suggestions,
    keeper_ending_options,
)
from coc_runner.api.web_keeper_beat_outcomes import render_joint_progress, render_keeper_beat_outcome_fields
from coc_runner.api.web_simultaneous_narration import read_split_review, render_split_review, split_link
from coc_runner.domain.simultaneous_narration import narration_groups
from coc_runner.api.web_keeper_npc_outcome import render_keeper_npc_outcome_fields
from coc_runner.domain.models import KeeperNarrationNpcOutcome
from coc_runner.api.web_keeper_scenario_pressure import render_keeper_scenario_pressure
from knowledge.schemas import CharacterSheetImportRequest, KnowledgeSourceKind
from coc_runner.api.web_problems import explain
from coc_runner.error_details import build_structured_error_detail


router = APIRouter(prefix="/app", tags=["web-app"])
router.include_router(character_sheet_review_router)
router.include_router(setup_seat_card_router)

RESULT_MESSAGES: dict[str, str] = {
    "session-deleted": "删掉了。",
    "unopposed-attack-returned": "已回到主持台，看一眼最新战况。",
    "pending-attack-returned": "已回到主持台，看一眼最新战况。",
    "action-submitted": "已经交给主持人。",
    "rule-check-recorded": "掷骰结果记下了。",
    "draft-prepared": "草稿写好了，确认后才会发出去。",
    "review-approved": "草稿已经发出去了。",
    "review-edited": "改过的文字已经发出去了。",
    "review-rejected": "草稿已退回，没有发给任何人。",
    "check-requested": "已请调查员掷骰。",
    "check-cancelled": "检定取消了。",
    "notebook-share-updated": "已更新。",
    "notebook-share-decided": "处理好了。",
    "sanity-treatment-ruling-recorded": "治疗安排记下了。",
    "san-check-requested": "已请调查员做理智检定。",
    "san-check-cancelled": "理智检定取消了。",
    "san-check-resolved": "理智检定掷完了。",
    "combined-skill-check-requested": "已请调查员做组合检定。",
    "combined-skill-check-cancelled": "组合检定取消了。",
    "opposed-check-requested": "已请调查员做对抗检定。",
    "opposed-check-cancelled": "对抗检定取消了。",
    "push-check-requested": "已向主持人提出孤注一掷。",
    "push-check-authorized": "已同意孤注一掷，等调查员重掷。",
    "push-check-cancelled": "孤注一掷取消了。",
    "push-check-rejected": "没有同意孤注一掷。",
    "push-check-resolved": "孤注一掷掷完了。",
    "clue-share-requested": "已请主持人同意分享，同意后队友才看得到。",
    "clue-share-approved": "同意了，对方现在看得到这条线索。",
    "clue-share-rejected": "没有同意分享。",
    "luck-spent": "幸运花掉了。",
    "san-aftermath-resolved": "理智后续记下了，只有本人和主持人看得到。",
    "san-aftermath-cleared": "这个理智状态结束了。",
    "sanity-period-started": "理智损失从现在起重新累计。",
    "sanity-condition-recorded": "疯狂状态记下了。",
    "san-int-recorded": "智力检定已记录。",
    "scene-transitioned": "换到新场景了。",
    "group-skill-check-resolved": "多人检定的结果记下了。",
    "keeper-narration-recorded": "已经发出去了。",
    "split-results-recorded": "各组都收到了自己的结果。",
    "keeper-npc-state-recorded": "人物状态保存了。",
    "keeper-campaign-npc-recalled": "人物带回来了，伤势和装备照旧。还要安排在哪里出场。",
    "keeper-npc-health-recorded": "人物的生命值保存了。",
    "keeper-npc-attitude-recorded": "人物的态度保存了。",
    "keeper-personal-attitude-recorded": "对这位调查员的态度保存了。",
    "keeper-npc-relocated": "人物换地方了。",
    "npc-schedule-registered": "日程排好了。",
    "npc-schedule-cancelled": "日程取消了。",
    "npc-schedule-executed": "人物按日程换地方了。",
    "npc-schedule-addressed": "人物到场了，正等着和指定的调查员说话。",
    "timed-plot-narrated": "事件发布了。",
    "timed-plot-skipped": "这个事件跳过了。",
    "handout-delivered": "附页交出去了，对方在回顾里看得到。",
    "pairing-invited": "已邀请两人一起读。",
    "pairing-cancelled": "共读取消了。",
    "pairing-replied": "答复记下了。",
    "excerpt-updated": "处理好了。",
    "copy-updated": "原件记录更新了，只有当事人和主持人看得到。",
    "visit-updated": "现场复查更新了，只有当事人和主持人看得到。",
    "sighting-sent": "见闻送到了，只有选中的人看得到。",
    "study-completed": "查阅时间够了，可以要求检定。",
    "study-requested": "已请调查员做查阅检定。",
    "study-progress": "查阅时间记下了，剩下的以后再查。",
    "keeper-clock-plan-discarded": "剩下的计划不用了，时间没有变。",
    "npc-investigation-start": "查访安排好了。",
    "npc-investigation-rest-rule": "养伤的约定更新了。",
    "npc-investigation-care": "同伴的伤势记下了。",
    "npc-investigation-prepared": "按剧本安排好了查访，从现在的剧情时间算起。",
    "npc-investigation-prioritize": "这件事排到最前面了。",
    "npc-investigation-dispatch": "同伴都出发了。",
    "npc-investigation-unprioritize": "不再优先了，约定照旧。",
    "npc-investigation-roll": "骰点只有你看得到。接下来决定怎么回报。",
    "npc-investigation-cancel": "查访取消了。",
    "npc-investigation-withhold": "结果留在你这里，没有告诉任何人。",
    "npc-investigation-report": "回报送到了。",
    "npc-investigation-seal": "信封好了，收信人到场拆开才看得到。",
    "npc-investigation-recall": "信收回来了，可以重写或换个办法回报。",
    "letter-opened": "信拆开了，在你的回顾里随时能重看。",
    "npc-investigation-seek": "同伴去找人了，到时会提醒你。",
    "npc-investigation-invite": "同伴到了，等受邀的人决定要不要听。",
    "npc-investigation-dismiss": "不找人了。",
    "visit-listened": "听完了，在回顾里随时能重看。",
    "visit-declined": "这次先不谈。",
    "npc-investigation-midway": "中途来信送出去了，查访还在继续。",
    "npc-investigation-reply": "已私下告诉回信的人。",
    "npc-investigation-suspend": "查访暂停了，已花的时间会保留。",
    "npc-investigation-resume": "查访继续了，完成时间顺延。",
    "npc-conversation-recorded": "对话记下了。",
    "npc-dialogue-resolved": "人物的回答发出去了，调查员可以接着问。",
    "npc-conversation-followed-up": "跟进记下了。",
    "npc-conversation-share-requested": "已请主持人同意转述。",
    "npc-conversation-share-decided": "转述的事定下来了。",
    "keeper-clue-discovery-recorded": "线索结果保存了。",
    "keeper-clue-revealed": "线索已公开给全桌。",
    "keeper-location-state-recorded": "地点状况保存了。",
    "keeper-investigators-moved": "选中的调查员已经过去了。",
    "keeper-scene-focused": "换到另一组了。",
    "keeper-investigator-track-recorded": "个人计数更新了，只有本人看得到。",
    "keeper-shared-track-recorded": "全桌计数更新了。",
    "scenario-resolved": "本局结束了，接下来可以做幕间成长。",
}

KEEPER_CONTROL_RECEIPTS: dict[str, tuple[frozenset[str], str]] = {
    **RECOVERY_CONTROL_RECEIPTS,
    "keeper-environmental-damage-recorded": (frozenset({ENVIRONMENTAL_DAMAGE}), "伤害算好了"),
    "keeper-objective-registered": (frozenset({"objective_register"}), "新目标加好了"),
    "keeper-objective-completed": (frozenset({"objective_complete"}), "目标完成了"),
    "keeper-objective-reopened": (frozenset({"objective_reopen"}), "目标重新打开了"),
    "wound-consciousness-recorded": (
        frozenset({WOUND_CONSCIOUSNESS_RECEIPT}), "重伤后的体质检定记下了",
    ),
    "keeper-npc-registered": (
        frozenset({"keeper_npc_registered", "keeper_npc_introduced"}), "人物加好了",
    ),
    "keeper-lifecycle-updated": (
        frozenset({"session_lifecycle"}), "状态改好了",
    ),
    "keeper-development-opened": (
        frozenset({"investigator_development_phase_opened"}), "幕间成长开始了",
    ),
    "keeper-development-closed": (
        frozenset({"investigator_development_phase_closed"}), "幕间成长结束了",
    ),
    "keeper-npc-state-recorded": (
        frozenset({"update_npc_state", "adopt_campaign_npc_memory"}), "人物状态改好了",
    ),
    "keeper-clue-discovery-recorded": (
        frozenset({"resolve_clue_discovery"}), "线索的结果定了",
    ),
    "clue-share-approved": (
        frozenset({KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE}), "线索给出去了",
    ),
    "keeper-location-state-recorded": (
        frozenset({"update_location_state", "adopt_campaign_location_memory"}), "地点状况改好了",
    ),
    "keeper-time-initialized": (
        frozenset({"keeper_world_time_initialized"}), "剧情时间设好了",
    ),
    "keeper-time-advanced": (
        frozenset({"keeper_world_time_advanced"}), "剧情时间往前走了",
    ),
    "keeper-calendar-anchored": (
        frozenset({"keeper_world_calendar_anchored"}), "剧情日期设好了",
    ),
    "keeper-campaign-time-adopted": (
        frozenset({"keeper_campaign_world_time_adopted"}), "接着上一场的时间",
    ),
    "keeper-character-state-recorded": (
        frozenset({"adjust_character_state"}), "人物数值改好了",
    ),
}

KEEPER_COMBAT_RECEIPTS = {
    "npc-attack-declared": "npc_attack_declaration",
    "npc-melee-defense-resolved": "npc_melee_defense",
}

KEEPER_CHECKPOINT_NOTICE_COPY: dict[str, str] = {
    "autosave-restored": "已从自动存档恢复成一个新团，原来的团没有动。请把新的加入码发给玩家。",
    "restore-copy-reopened": "这份存档刚才已经恢复过，直接打开那个团。",
    "autosave-restored-with-warnings": "已从自动存档恢复成一个新团，原来的团没有动。有几处要检查，看下面的提示。",
    "checkpoint-created": "存档好了。",
    "checkpoint-imported": "备份导入好了。",
    "checkpoint-updated": "存档的名称和备注改好了。",
    "checkpoint-deleted": "存档删掉了。",
    "checkpoint-restored": "已从存档恢复成一个新团，原来的团没有动。请把新的加入码发给玩家。",
    "checkpoint-restored-with-warnings": "已从存档恢复成一个新团，原来的团没有动。有几处要检查，看下面的提示。",
}
def _redirect_with_result(
    path: str,
    *,
    result: str | None = None,
    fragment: str | None = None,
    receipt_action_id: str | None = None,
    receipt_event_id: str | None = None,
    receipt_review_audit_id: str | None = None,
) -> RedirectResponse:
    query = urlencode(
        {
            key: value
            for key, value in (
                ("done", result),
                ("receipt_action_id", receipt_action_id),
                ("receipt_event_id", receipt_event_id),
                ("receipt_review_audit_id", receipt_review_audit_id),
            )
            if value
        }
    )
    location = path + (f"?{query}" if query else "")
    if fragment:
        location += f"#{quote(fragment, safe='-')}"
    return RedirectResponse(url=location, status_code=status.HTTP_303_SEE_OTHER)


def _require_investigator_self_role(request: Request, session_id: str, viewer_id: str) -> None:
    access = request.app.state.session_role_access
    if access.is_protected(session_id) and session_role_from_request(request, access, session_id) != viewer_id:
        raise PermissionError('被追的调查员要自己行动，主持人不能代替。')


_INVESTIGATOR_RECEIPT_KINDS = {
    "action-submitted": "player_action", "rule-check-recorded": "rule_check",
    "san-check-resolved": "san_check", "chase-action-recorded": "chase_action",
    "luck-spent": "luck_spend", "push-check-requested": "push_check_request",
    "push-check-resolved": "pushed_check",
    "skill-development-recorded": "skill_development",
    "luck-recovery-recorded": "luck_recovery",
}


def _saved_gameplay_receipt(
    actions: list[dict[str, Any]], *, action_id: str | None, kind: str,
    state_version: int, actor_id: str | None = None,
) -> dict[str, Any] | None:
    # Receipt URLs select only persisted, already visibility-scoped actions.
    action = next((item for item in actions if item.get("action_id") == action_id), None)
    if action is None or action.get("invalidated_by_rollback_version") is not None:
        return None
    structured = action.get("structured_action") or {}
    if kind == "player_action":
        if (action.get("source_type") != "human_player" or action.get("actor_id") != actor_id
                or structured.get("type") != "free_text_action"):
            return None
        message = "已经交给主持人。"
    elif kind == "rule_check":
        check_kind = structured.get("check_kind")
        if (action.get("source_type") != "human_player" or action.get("actor_id") != actor_id
                or structured.get("type") not in {DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT}
                or check_kind not in {"skill", "attribute", "combined_skill", "opposed"}):
            return None
        if check_kind in {"combined_skill", "opposed"}:
            keys = (
                {"resolution_mode", "skill_results", "roll", "success"}
                if check_kind == "combined_skill" else
                {"actor_goal", "opponent_goal", "actor_check_label", "actor_target_value",
                 "opponent_label", "opponent_target_value", "roll", "opponent_roll", "resolution"}
            )
            return {"kind": f"{check_kind}_check", "payload": {
                **{key: structured.get(key) for key in keys | {"investigation_rule"}}, "historical_receipt": True,
                "message": "这次检定已保存。",
            }}
        return {"kind": f"{check_kind}_check", "payload": {
            "message": f"已完成{'技能' if check_kind == 'skill' else '属性'}检定。{action.get('text') or ''}",
            "historical_receipt": True,
            "state_version": state_version,
            f"{check_kind}_name": structured.get("check_label"),
            f"{check_kind}_value": structured.get("target_value"),
            "roll": structured.get("roll"), "success": structured.get("success"),
            **{key: structured[key] for key in ('difficulty', 'required_target', 'chase_action_context', 'chase_action_consumed',
                                               'investigation_rule', 'companion_choice', 'companion_result', 'relief_day')
               if key in structured},
        }}
    elif kind in {"luck_spend", "pushed_check", "push_check_request"}:
        expected_type = {
            "luck_spend": DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
            "pushed_check": DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
            "push_check_request": INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
        }[kind]
        if (action.get("source_type") != "human_player" or action.get("actor_id") != actor_id
                or structured.get("type") != expected_type):
            return None
        keys = {
            "luck_spend": {"check_label", "original_roll_total", "effective_roll_total",
                           "effective_outcome", "luck_spent", "previous_luck", "current_luck"},
            "pushed_check": {"check_label", "target_value", "roll", "success", "push_failure_consequence", "investigation_rule"},
            "push_check_request": {"check_label", "justification"},
        }[kind]
        return {"kind": kind, "payload": {
            **{key: structured.get(key) for key in keys}, "historical_receipt": True,
        }}
    elif kind in {"skill_development", "luck_recovery"}:
        expected_type = (
            DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE if kind == "skill_development"
            else DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE
        )
        if (action.get("source_type") != "human_player" or action.get("actor_id") != actor_id
                or structured.get("type") != expected_type):
            return None
        keys = (
            {"skill_name", "skill_before", "improvement_roll", "skill_after", "sanity_recovered"}
            if kind == "skill_development" else
            {"luck_before", "recovery_roll", "luck_after", "luck_recovered"}
        )
        return {"kind": kind, "payload": {
            "record": {key: structured.get(key) for key in keys},
            "message": str(action.get("text") or ""), "historical_receipt": True,
        }}
    elif kind == "san_check":
        if (action.get("source_type") != "human_player" or action.get("actor_id") != actor_id
                or structured.get("type") != DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE):
            return None
        keys = {"source_label", "previous_sanity", "current_sanity", "applied_sanity_loss", "roll", "success"}
        return {"kind": kind, "payload": {
            **{key: structured.get(key) for key in keys}, "historical_receipt": True,
            "message": "这次理智检定已保存。",
        }}
    elif kind == "chase_action":
        if (action.get('source_type') == 'human_player' and action.get('actor_id') == actor_id
                and structured.get('type') == 'deterministic_quarry_chase_movement_receipt'):
            return {'kind': 'quarry_chase_action', 'payload': _saved_quarry_receipt_payload(
                structured, message=str(action.get('text') or ''))}
        if (action.get("source_type") != "human_player" or action.get("actor_id") != actor_id
                or structured.get("type") not in {
                    DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE,
                    DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE,
                    DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE,
                }):
            return None
        keys = {"roll", "effective_success", "gap_before", "gap_after", "position_before", "position_after",
                "movement_actions_spent", "movement_actions_remaining", "movement_actions_forfeited",
                "delay_actions", "barrier_blocked"}
        speed = structured.get("type") == DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE
        return {"kind": kind, "payload": {
            **{key: structured.get(key) for key in keys}, "historical_receipt": True,
            "message": "这次追逐行动已保存。", "skill_name": structured.get("check_label"),
            "skill_value": structured.get("target_value"),
            "action_type": "speed_check" if speed else structured.get("action_type", "legacy_check"),
            "chase_context": {**(structured.get("saved_chase_display_state") or {}), "pursuers": [{
                "actor_id": actor_id, "movement_rate": structured.get("base_movement_rate"),
                "adjusted_movement_rate": structured.get("adjusted_movement_rate"),
            }]}, "viewer_id": actor_id,
        }}
    elif kind == "keeper_narration":
        if (action.get("source_type") != "manual_operator" or action.get("actor_type") != "keeper"
                or structured.get("type") != "keeper_narration"):
            return None
        count = len(structured.get("source_player_action_ids") or [])
        message = (
            f"处理了 {count} 条玩家行动。"
            if count else ""
        )
    else:
        return None
    return {"kind": kind, "payload": {
        "authoritative_action": action, "message": message, "state_version": state_version,
    }}


def _saved_scene_transition_receipt(
    events: list[dict[str, Any]], *, event_id: str,
) -> dict[str, Any] | None:
    event = next((item for item in events if item.get("event_id") == event_id), None)
    if (event is None or event.get("event_type") != "manual_action"
            or event.get("actor_type") != "keeper" or not event.get("is_authoritative")
            or (event.get("structured_payload") or {}).get("type") != KEEPER_SCENE_TRANSITION_ACTION_TYPE):
        return None
    return {"kind": "saved_scene_transition", "payload": {"message": event.get("text")}}


def _clue_discovery_check_summary(payload: dict[str, Any]) -> str:
    if payload.get("check_kind") == "no_check":
        return "不用检定，主持人直接给了结果。"
    return (
        f"{payload.get('check_label') or '检定'}：掷出 {payload.get('effective_roll_total') or '—'}，"
        f"{_roll_outcome_label(payload.get('effective_outcome'))}。"
    )


def _saved_keeper_control_receipt(
    events: list[dict[str, Any]], *, event_id: str, result: str,
) -> dict[str, Any] | None:
    expected = KEEPER_CONTROL_RECEIPTS.get(result)
    event = next((item for item in events if item.get("event_id") == event_id), None)
    if (expected is None or event is None or event.get("event_type") != "manual_action"
            or event.get("actor_type") != "keeper" or not event.get("is_authoritative")):
        return None
    payload = event.get("structured_payload") or {}
    control_type = payload.get("control_type")
    if result in {"clue-share-approved", "keeper-npc-registered"}:
        control_type = control_type or payload.get("type")
    if not isinstance(control_type, str) or control_type not in expected[0]:
        return None
    # Re-read this exact saved event, never reconstruct an old ruling from current state.
    lines = [str(event.get("text") or "")]
    if result in RECOVERY_CONTROL_RECEIPTS:
        recovery_lines = recovery_receipt_lines(payload, result=result)
        if recovery_lines is None:
            return None
        return {"kind": "saved_recovery", "payload": {"title": expected[1], "lines": [*lines, *recovery_lines]}}
    if result == "keeper-environmental-damage-recorded":
        lines = [str(payload.get("result_text") or event.get("text") or ""),
                 f"伤害骰 {payload.get('damage_expression')}。" if payload.get("damage_expression") else ""]
    if result in {"keeper-objective-completed", "keeper-objective-reopened", "keeper-objective-registered"}:
        lines.append(f"原因：{payload['reason']}" if payload.get("reason") else "")
    if result == "keeper-clue-discovery-recorded":
        lines.append(_clue_discovery_check_summary(payload))
    if result == "keeper-character-state-recorded":
        before, after = payload.get("before"), payload.get("after")
        fields = (("生命", "current_hit_points"), ("理智", "current_sanity"),
                  ("魔法", "current_magic_points"), ("幸运", "current_luck"))
        if not all(isinstance(value, dict) for value in (before, after)):
            return None
        if any(type(value.get(key)) is not int for value in (before, after) for _, key in fields):
            return None
        lines.append(" · ".join(
            f"{label} {before[key]} → {after[key]}" for label, key in fields if before[key] != after[key]))
    return {"kind": "saved_keeper_control", "payload": {"title": expected[1], "lines": lines}}


def _saved_attack_declaration_receipt(
    events: list[dict[str, Any]], *, event_id: str, actor_id: str,
) -> dict[str, Any] | None:
    # Use the original scoped event, never today's NPC profile or pending attack.
    event = next((item for item in events if item.get("event_id") == event_id), None)
    if (event is None or event.get("event_type") != "manual_action"
            or event.get("actor_type") != "investigator" or event.get("actor_id") != actor_id
            or not event.get("is_authoritative")):
        return None
    saved = event.get("structured_payload") or {}
    kind = {
        "investigator_npc_melee_attack_declaration": "npc_melee_attack_declaration",
        "investigator_npc_fighting_maneuver_declaration": "npc_fighting_maneuver_declaration",
        "investigator_chase_npc_melee_attack_declaration": "chase_npc_melee_attack_declaration",
        "investigator_chase_npc_firearm_attack_declaration": "chase_npc_firearm_attack_declaration",
    }.get(saved.get("control_type"))
    if kind is None:
        return None
    pending = {key: saved.get(key) for key in {
        "target_npc_display_name", "weapon_name", "attack_label", "attack_target_value",
        "effect_label", "subject_label", "actor_build", "penalty_dice",
        "skill_name", "skill_value", "firing_mode",
    }}
    pending["shot_count"] = saved.get("shots_requested")
    return {"kind": kind, "payload": {
        "message": f"当时写的：{event.get('text') or ''}", "historical_receipt": True,
        "pending_maneuver" if kind == "npc_fighting_maneuver_declaration" else "pending_attack": pending,
        "round_number": saved.get("round_number", saved.get("chase_round")),
        "movement_actions_spent": saved.get("movement_actions_spent"),
        "movement_actions_remaining": saved.get("movement_actions_remaining"),
    }}


def _saved_combat_receipt(
    events: list[dict[str, Any]], *, event_id: str, result: str,
    actor_id: str | None = None,
) -> dict[str, Any] | None:
    expected = {
        "npc-attack-declared": ("keeper", "keeper_npc_attack_declaration", "npc_attack_declaration"),
        "npc-melee-defense-resolved": ("keeper", "keeper_npc_melee_defense", "npc_melee_defense"),
        "npc-defense-resolved": ("investigator", "investigator_npc_defense", "npc_defense"),
    }.get(result)
    event = next((item for item in events if item.get("event_id") == event_id), None)
    if (expected is None or event is None or event.get("event_type") != "manual_action"
            or event.get("actor_type") != expected[0] or not event.get("is_authoritative")
            or (expected[0] == "investigator" and (not actor_id or event.get("actor_id") != actor_id))):
        return None
    saved = event.get("structured_payload") or {}
    if saved.get("control_type") != expected[1]:
        return None
    # Only saved public combat facts: never today's HP, NPC profile, or pending attack.
    payload = {key: saved.get(key) for key in {
        "attacker_actor_name", "target_npc_name", "npc_name", "weapon_name", "attack_label",
        "attack_target_value", "defense_mode", "defense_label", "defense_target_value",
        "attack_resolution", "final_damage", "damage_target_name", "target_condition_label",
        "counterattack_weapon_name", "counterattack_damage_expression",
        "damage_bonus_mode", "extreme_damage_applied", "impaling_extra_damage_applied",
    }}
    for key in ("roll", "defender_roll"):
        roll = saved.get(key) or {}
        if not isinstance(roll, dict):
            return None
        payload[key] = {field: roll.get(field) for field in ("total", "outcome")}
    payload.update(message=event.get("text"), historical_receipt=True)
    if expected[2] == "npc_attack_declaration":
        payload["pending_attack"] = {key: saved.get(key) for key in {
            "npc_display_name", "target_display_name", "attack_mode", "attack_label",
        }}
    return {"kind": expected[2], "payload": payload}


def _saved_npc_defense_receipt(
    events: list[dict[str, Any]], *, event_id: str, actor_id: str,
) -> dict[str, Any] | None:
    return _saved_combat_receipt(
        events, event_id=event_id, result="npc-defense-resolved", actor_id=actor_id,
    )


def _saved_first_aid_receipt(
    events: list[dict[str, Any]], *, event_id: str, actor_id: str,
) -> dict[str, Any] | None:
    event = next((item for item in events if item.get("event_id") == event_id), None)
    if (event is None or event.get("event_type") != "manual_action"
            or event.get("actor_type") != "investigator" or event.get("actor_id") != actor_id
            or not event.get("is_authoritative")):
        return None
    saved = event.get("structured_payload") or {}
    if saved.get("control_type") != FIRST_AID_RECEIPT:
        return None
    return {"kind": "first_aid", "payload": {
        **{key: saved.get(key) for key in {
            "target_actor_name", "skill_name", "skill_value", "roll", "success",
            "before_state_label", "after_state_label",
            "hp_before", "hp_after", "temporary_hit_point", "needs_medical_care",
            "combat_action_consumed", "combat_round_number",
        }},
        "historical_receipt": True, "message": "这次紧急急救结果已保存。",
    }}


_INVESTIGATOR_EVENT_RECEIPTS = {
    "attack-declared": _saved_attack_declaration_receipt,
    "first-aid-recorded": _saved_first_aid_receipt,
    "npc-defense-resolved": _saved_npc_defense_receipt,
}


def _saved_wound_treatment_receipt(events: list[dict[str, Any]], *, event_id: str) -> dict[str, Any] | None:
    event = next((e for e in events if e.get("event_id") == event_id), None)
    if (not event or event.get("actor_type") != "keeper" or event.get("event_type") != "manual_action"
            or not event.get("is_authoritative")):
        return None
    payload = event.get("structured_payload") or {}
    if payload.get("control_type") != WOUND_TREATMENT_RECEIPT:
        return None
    record = payload.get("record") or {}
    return {"kind": "saved_wound_treatment", "payload": {
        "target_actor_name": payload.get("target_actor_name"), "boundary": payload.get("boundary"),
        "record": {key: record.get(key) for key in {
            "method", "roll_total", "skill_value", "difficulty", "success", "healing_roll", "hp_before", "hp_after",
        }},
    }}


def _saved_quarry_receipt_payload(saved: dict[str, Any], *, message: str) -> dict[str, Any]:
    keys = {'position_before', 'position_after', 'movement_actions_spent', 'movement_actions_remaining',
            'movement_actions_forfeited', 'delay_actions', 'barrier_blocked', 'roll', 'skill_name', 'skill_value'}
    return {**{key: saved.get(key) for key in keys}, 'message': message, 'historical_receipt': True}


def _saved_conflict_control_receipt(events: list[dict[str, Any]], *, event_id: str) -> dict[str, Any] | None:
    event = next((item for item in events if item.get("event_id") == event_id), None)
    if (event is None or event.get("event_type") != "manual_action"
            or event.get("actor_type") != "keeper" or not event.get("is_authoritative")):
        return None
    saved = event.get("structured_payload") or {}
    if saved.get('control_type') == 'chase_obstacle_placed':
        obstacle = saved.get('obstacle') or {}
        return {'kind': 'chase_course_placement', 'payload': {
            'message': event.get('text'), 'position': obstacle.get('position'), 'historical_receipt': True}}
    if (saved.get('type') == 'deterministic_quarry_chase_movement_receipt'
            and saved.get('source_type') == 'manual_operator'):
        return {'kind': 'quarry_chase_action', 'payload': _saved_quarry_receipt_payload(
            saved, message=str(event.get('text') or ''))}
    if event.get('visibility_scope') != 'kp_only':
        return None
    kind = saved.get("kind")
    if (saved.get("type") != "keeper_conflict_control_receipt"
            or kind not in {"combat_start", "combat_advance", "combat_end", "chase_start", "chase_stage", "chase_decision"}):
        return None
    return {"kind": kind, "payload": {
        **saved, "message": event.get("text"), "historical_receipt": True,
    }}


def _rule_check_turn(
    session: Any, *, actor_id: str, expected_state_version: str | int | None, expected_player_turn_token: str | None,
) -> tuple[int | None, str | None]:
    """The version a player's roll must match, and the declared action it belongs to, if any."""
    if not any(action.actor_id == actor_id for action in inspect_player_turn(session).source_actions):
        return _parse_optional_state_version(expected_state_version), None
    return resolve_player_rule_check_expected_version(
        session, actor_id=actor_id, expected_state_version=expected_state_version,
        expected_turn_token=expected_player_turn_token,
    )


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
    finalized_receipts = finalized_rule_check_receipt_ids(session)
    blocked_receipts = finalized_receipts | pending_draft_rule_check_receipt_ids(session)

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
        "combat_investigation_pending": bool(
            unresolved_combat_check_sources(session).intersection(visible_action_ids)
        ),
        "chase_investigation_pending": bool(unresolved_chase_check_sources(session).intersection(visible_action_ids)),
        "turn_token": build_player_turn_token(session, actor_id=viewer_id),
        "blocked_rule_check_receipt_ids": [
            action.action_id for action in session.authoritative_actions
            if action.action_id in blocked_receipts and visible_to_viewer(action)
        ],
        "finalized_rule_check_receipt_ids": [
            action.action_id for action in session.authoritative_actions
            if action.action_id in finalized_receipts
            and visible_to_viewer(action)
        ],
        "ordinary_check_prompts": [
            p.model_dump(mode="json") for p in pending_check_prompts(session)
            if visible_to_viewer(p)
        ],
        **({
            "pending_check_source_ids": sorted(pending_check_source_ids(session)),
            "relief_day": relief_day(session),
            "relief_spent": sorted(spent_relief(session)),
        } if viewer_id is None else {
            "relief_choices": {
                rid: offer.model_dump(mode="json", include={"npc_name", "skill_value", "game_day", "dice_modifier"})
                for rid, offer in relief_options(session, batch, actor_id=viewer_id).items()
            },
        }),
        "pending_actions": [
            {
                "action_id": action.action_id,
                "actor_id": action.actor_id,
                "text": action.text,
                "created_at": action.created_at.isoformat(),
                "visibility_scope": action.visibility_scope.value,
                **({"visible_to": list(action.visible_to), "companion_candidates": companion_candidates(session, action)}
                   if viewer_id is None else {}),
                **npc_conversation_reference_payload(action.structured_action),
                **clue_reference_payload(action.structured_action),
                **archived_clue_reference_payload(action.structured_action),
                **({"observation_thread": session.observation_citations[action.action_id]}
                   if viewer_id == action.actor_id and action.action_id in session.observation_citations else {}),
                **({TRAVEL_REQUEST_KEY: travel} if (travel := recorded_travel_request(action.structured_action)) else {}),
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
        **({"waiting_actor_ids": list(batch.waiting_actor_ids)} if viewer_id is None else {}),
        "pending_draft_source_ids": list(pending_draft_source_ids),
        **({"no_check_discovery_source_ids": [
            action.action_id for action in batch.source_actions
            if clue_discovery_without_check_block_reason(session, action) is None
        ]} if viewer_id is None else {}),
        "own_pending_action_id": own_actions[-1].action_id if own_actions else None,
        "own_pending_action_count": len(own_actions),
        "withdrawal_options": {
            action.action_id: {"block_reason": withdrawal_block_reason(session, action)}
            for action in own_actions
        },
    }


def _selected_player_turn_resolution_source_ids(
    form: Mapping[str, str],
) -> list[str]:
    return [
        source_id
        for key, value in form.items()
        if key.startswith(PLAYER_TURN_RESOLUTION_FIELD_PREFIX)
        and normalize_form_text(value) == "true"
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
        and normalize_form_text(value) == "true"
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
        raise ValueError("价格请写数字，例如 12.50。")
    dollars, separator, cents = normalized.partition(".")
    cents = (cents + "00")[:2] if separator else "00"
    amount = int(dollars) * 100 + int(cents)
    if amount > 10_000_000_000:
        raise ValueError("价格太大了，请检查有没有多写零。")
    return amount

_status_label = status_label
_status_pill = status_pill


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
    scene_title = str(current_scene.get("title") or "未知场景")
    if str(current_scene.get("scene_id") or "").startswith("scene.keeper-"):
        return scene_title, None, None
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
        scene_title,
        str(beat_id) if beat_id is not None else None,
        str((beat or {}).get("title") or "") or None,
    )


def _detail_block(
    detail: dict[str, Any] | str | None,
    *,
    heading: str = "没有成功",
) -> str:
    if detail is None:
        return ""
    if isinstance(detail, str):
        return (
            '<section class="detail-error" role="alert">'
            f"<h2>{escape(heading)}</h2>"
            f"<p>{escape(detail)}</p>"
            "</section>"
        )
    errors = "".join(
        f"<li>{escape(str(error.get('message') or ''))}</li>"
        for error in detail.get("errors", [])
        if error.get("message")
    )
    return (
        '<section class="detail-error" role="alert">'
        f"<h2>{escape(heading)}</h2>"
        f"<p>{escape(str(detail.get('message') or '没有成功'))}</p>"
        f"{f'<ul>{errors}</ul>' if errors else ''}"
        "</section>"
    )


def _notice_block(notice: str | None) -> str:
    if not notice:
        return ""
    return f"""
      <section class="notice-panel success" data-flash>
        <p>{escape(notice)}</p>
      </section>
    """


def _render_cannot_open(
    exc: Exception, *, section: str = "sessions", title: str = "找不到这个团", status_code: int = 404,
) -> HTMLResponse:
    problem = explain(exc)
    said = str(problem.get("message") or "") if isinstance(problem, dict) else problem
    hint = "它可能已被删除，或者链接不完整。" if status_code == 404 else ""
    return render_web_app_shell(
        title=title, sidebar_html=_render_sidebar(active_section=section), status_code=status_code,
        body_html='<section class="page-head" role="alert" data-refusal>'
        f'<h1>{escape(title)}</h1><p class="summary">{escape(said)}{"" if said[-1:] in "。！？" else "。"}{hint}</p>'
        '<div class="toolbar"><a class="button-link" href="/app/sessions">我的团</a></div></section>',
    )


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


def _parse_opposed_check_reference(
    value: str,
) -> tuple[OpposedCheckReferenceKind, str]:
    kind_value, separator, check_name = value.partition(":")
    if not separator or not check_name.strip():
        raise ValueError("invalid opposed check reference")
    return OpposedCheckReferenceKind(kind_value), check_name.strip()


def _investigator_skill_options(
    participant: dict[str, Any] | None,
    own_character_state: dict[str, Any],
) -> list[tuple[str, int]]:
    character = (
        participant.get("character")
        if isinstance(participant, dict) and isinstance(participant.get("character"), dict)
        else {}
    )
    raw_attributes = character.get("attributes")
    attributes = (
        CharacterAttributes.model_validate(raw_attributes)
        if isinstance(raw_attributes, dict)
        else None
    )
    merged_skills = effective_investigator_skill_scores(
        attributes=attributes,
        listed_skills=character.get("skills") or {},
        current_skills=own_character_state.get("skill_baseline") or {},
    )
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
        if skill_name in {"急救", "医学"} and skill_value > 0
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


def _allowed_lifecycle_targets(
    current_status: Any,
    *,
    structured_resolution_required: bool = False,
) -> list[tuple[str, str]]:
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
    targets = transitions.get(normalized, [])
    if structured_resolution_required:
        return [
            target
            for target in targets
            if target[0] != SessionStatus.COMPLETED.value
        ]
    return targets


def _exception_status_code(exc: BaseException) -> int:
    if isinstance(exc, LookupError):
        return status.HTTP_404_NOT_FOUND
    if isinstance(exc, PermissionError):
        return status.HTTP_403_FORBIDDEN
    if isinstance(exc, (ConflictError, StoredSessionUnreadable)):
        return status.HTTP_409_CONFLICT
    return status.HTTP_400_BAD_REQUEST


def _page_action_toolbar(actions: list[tuple[str, str, str]]) -> str:
    action_links = "".join(
        f'<a class="button-link {escape(kind)}" href="{escape(href, quote=True)}">{escape(label)}</a>'
        for label, href, kind in actions
    )
    return f'<div class="toolbar">{action_links}</div>' if action_links else ""


def _page_head(
    *,
    eyebrow: str,
    title: str,
    summary: str,
    actions: list[tuple[str, str, str]] | None = None,
) -> str:
    return (
        '<section class="page-head">'
        + (f'<p class="eyebrow">{escape(eyebrow)}</p>' if eyebrow else "")
        + f"<h1>{escape(title)}</h1>"
        f"<p>{escape(summary)}</p>"
        f"{_page_action_toolbar(actions or [])}"
        "</section>"
    )


def _render_sidebar(
    *,
    active_section: str,
    session_snapshot: dict[str, Any] | None = None,
    active_viewer_id: str | None = None,
) -> str:
    if active_viewer_id and session_snapshot:
        return render_investigator_sidebar(
            session_id=str(session_snapshot.get("session_id") or ""),
            viewer_id=active_viewer_id, view=session_snapshot,
            active_section=active_section,
        )
    return render_keeper_sidebar(session_snapshot, active_section=active_section)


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
            f'生命 +{escape(str(recovery.get("hp_recovered") or 0))} · '
            f'{escape(str(recovery.get("hp_before") or 0))} → '
            f'{escape(str(recovery.get("hp_after") or 0))}</p>'
        )
    latest_mp_recovery = (state.get("magic_point_recovery_history") or [])[-1:]
    latest_mp_recovery_html = ""
    if latest_mp_recovery:
        recovery = latest_mp_recovery[0]
        latest_mp_recovery_html = (
            '<p class="helper">最近魔法值恢复：'
            f'{escape(str(recovery.get("elapsed_hours") or "—"))} 小时 · '
            f'魔法 +{escape(str(recovery.get("mp_recovered") or 0))} · '
            f'{escape(str(recovery.get("mp_before") or 0))} → '
            f'{escape(str(recovery.get("mp_after") or 0))}</p>'
        )
    return f"""
      <div class="metric-grid">
        <article class="metric">
          <p class="metric-label">生命</p>
          <strong>{escape(str(state.get('current_hit_points', '—')))}</strong>
          <span>/ {escape(str(hp_max if hp_max is not None else '—'))}</span>
        </article>
        <article class="metric">
          <p class="metric-label">理智</p>
          <strong>{escape(str(state.get('current_sanity', '—')))}</strong>
          <span>理智</span>
        </article>
        <article class="metric">
          <p class="metric-label">魔法</p>
          <strong>{escape(str(state.get('current_magic_points', '—')))}</strong>
          <span>/ {escape(str(mp_max if mp_max is not None else '—'))}</span>
        </article>
        <article class="metric">
          <p class="metric-label">幸运</p>
          <strong>{escape(str(state.get('current_luck', '—')))}</strong>
          <span>可以用；幕间恢复由主持人开启</span>
        </article>
      </div>
      <div class="pill-row">{''.join(status_tags)}</div>
      {latest_recovery_html}
      {treatment_summary(state)}
      {latest_mp_recovery_html}
      {render_weapon_inventory(character, state)}
    """


def _render_setup_page(
    *,
    form_values: dict[str, Any],
    imported_character_options: list[dict[str, Any]] | None = None,
    detail: dict[str, Any] | str | None = None,
    status_code: int = status.HTTP_200_OK,
    own_scenarios: Sequence[SavedScenarioWorkCopy] = (),
) -> HTMLResponse:
    start_request_id = normalize_form_text(
        str(form_values.get("start_request_id") or "")
    ) or uuid4().hex
    body = (
        _page_head(
            eyebrow="",
            title="开新团",
            summary="选剧本，写名字，点创建。",
        )
        + _detail_block(detail)
        + render_setup_form(
            form_values,
            start_request_id=start_request_id,
            profiles=setup_investigator_profiles(),
            imported_cards=imported_character_options or [],
            own_scenarios=own_scenarios,
        )
    )
    return render_web_app_shell(
        title="开新团",
        sidebar_html=_render_sidebar(active_section="setup"),
        body_html=body,
        status_code=status_code,
    )


def _render_sessions_page(
    *, sessions: list[SessionState],
    investigator_sessions: list[dict[str, str]] | None = None,
    keeper_actions: bool = True,
    unreadable_session_ids: list[str] | None = None,
    history_section: str = "", history_group: str = "", history_page: int = 1, notice: str | None = None,
) -> HTMLResponse:
    keeper_by_id = {session.session_id: session for session in sessions}
    sections = render_campaign_directory(
        [keeper_directory_entry(session) for session in sessions],
        lambda session_id: render_keeper_case_card(keeper_by_id[session_id].model_dump(mode="json")),
        heading="我主持的团", section_id="my-keeper-campaigns",
        history_section=history_section, history_group=history_group, history_page=history_page,
    )
    if investigator_sessions:
        investigator_by_id = {entry["session_id"]: entry for entry in investigator_sessions}
        sections = render_campaign_directory(
            [investigator_directory_entry(entry) for entry in investigator_sessions],
            lambda session_id: render_investigator_session_card(investigator_by_id[session_id]),
            heading="我参加的团", section_id="my-investigator-sessions",
            history_section=history_section, history_group=history_group, history_page=history_page,
        ) + sections
    has_cases = bool(sessions or investigator_sessions or unreadable_session_ids)
    actions = render_home_actions(can_host=keeper_actions, first_visit=not has_cases)
    groups = sorted({session.playtest_group for session in sessions if session.playtest_group})
    group_links = "".join(
        f'<a class="button-link ghost" href="/app/groups/{quote(group_name)}">{escape(group_name)}</a>'
        for group_name in groups
    )
    body = (
        _page_head(
            eyebrow="",
            title="我的团" if has_cases else "欢迎来到跑团桌",
            summary=(
                "接着上次的地方继续，或者开一个新团。" if has_cases
                else "在这台电脑上主持和游玩《克苏鲁的呼唤》第七版。规则和骰子交给它，故事由你来讲。"
            ),
        )
        + _notice_block(notice)
        + (render_unreadable_sessions(unreadable_session_ids or []) + sections + actions if has_cases else actions)
        + (f'<div class="toolbar" aria-label="按团查看"><span class="helper">按团查看：</span>{group_links}</div>' if groups else "")
    )
    return render_web_app_shell(
        title="我的团",
        sidebar_html=(
            _render_sidebar(active_section="sessions") if keeper_actions
            else render_investigator_directory_sidebar()
        ),
        body_html=body,
    )


def _render_group_page(*, group_name: str, sessions: list[dict[str, Any]]) -> HTMLResponse:
    cards = "".join(render_keeper_case_card(session) for session in sessions)
    body = _page_head(
        eyebrow="",
        title=group_name,
        summary=f"这个团名下有 {len(sessions)} 局。",
        actions=[
            ("在这个团里开新局", f"/app/setup?{urlencode({'playtest_group': group_name})}", ""),
            ("返回我的团", "/app/sessions", "ghost"),
        ],
    ) + (f'<div class="card-list">{cards}</div>' if cards else '<p class="empty">还没有开过局。</p>')
    return render_web_app_shell(
        title=group_name,
        sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body,
    )


def _render_keeper_next_step(session_id: str, snapshot: dict[str, Any]) -> str:
    """The panel for moments when the narration form is not the next thing to do."""
    base = f"/app/sessions/{escape(quote(session_id, safe=''), quote=True)}"
    status = str(snapshot.get("status") or SessionStatus.PLANNED.value)
    if status == SessionStatus.PLANNED.value:
        return render_next_step(
            "还没开场", "把加入链接发给玩家，翻一遍主持手册，人到齐了就开始。",
            f'<a class="button-link secondary" href="{base}">邀请玩家</a>'
            f'<a class="button-link ghost" href="{base}/keeper/module">打开主持手册</a>',
        )
    if status == SessionStatus.COMPLETED.value:
        if snapshot.get("follow_up_unavailable"):
            return render_next_step(
                "下一场的存档读不出来", "回顾还能看。先看看备份，别再另开一场续集。",
                '<a class="button-link secondary" href="#keeper-follow-up-session">查看恢复提示</a>',
            )
        if snapshot.get("follow_up_sessions"):
            return render_next_step(
                "下一场已经建好", "这一场的结局和人物卡已经定下，只能回看。",
                '<a class="button-link secondary" href="#keeper-follow-up-session">去下一场</a>'
                f'<a class="button-link ghost" href="{base}/recap">本局回顾</a>',
            )
        return render_next_step(
            "本局已结束", "可以一起看回顾、处理调查员成长，或者带着这队人开下一场。",
            f'<a class="button-link secondary" href="{base}/recap">本局回顾</a>'
            '<a class="button-link ghost" href="#keeper-development-phase">幕间成长</a>'
            + ('<a class="button-link ghost" href="#keeper-follow-up-session">开下一场</a>'
               if isinstance(snapshot.get("scenario_resolution"), dict) else ""),
        )
    guidance = keeper_conflict_guidance(snapshot, include_paused=True)
    if guidance is not None and (card := render_keeper_conflict_guidance(guidance)):
        return card
    if status == SessionStatus.PAUSED.value:
        turn = snapshot.get("player_turn_status") or {}
        saved = "；".join(
            f"{len(turn.get(key) or [])} {label}" for key, label in (
                ("pending_actions", "条行动等你处理"), ("pending_draft_source_ids", "条行动有草稿待审"),
                ("pending_check_source_ids", "条行动等玩家掷骰"),
            ) if turn.get(key)
        )
        return render_next_step(
            "本局暂停中", "进度都已保存。点上面的「恢复」继续。" + (f"还留着：{saved}。" if saved else ""),
        )
    return ""


def _render_keeper_page_head(
    *, session_id: str, snapshot: dict[str, Any], current_scene: str, beat_title: str | None, in_game_time: str,
) -> str:
    title = str((snapshot.get("scenario") or {}).get("title") or "未命名剧本")
    facts = [("地点", current_scene), ("时间", in_game_time), ("剧情", beat_title or "")]
    return (
        '<header class="page-head keeper-head"><div>'
        f'<p class="eyebrow">主持台</p><h1>{escape(title)} {_status_pill(snapshot.get("status"))}</h1>'
        '<p class="case-facts">' + "".join(
            f"<span>{label} <b>{escape(value)}</b></span>" for label, value in facts if value
        ) + "</p></div>"
        + _render_keeper_lifecycle_controls(session_id=session_id, snapshot=snapshot)
        + "</header>"
    )


def _render_keeper_checkpoints(
    *, session_id: str, checkpoints: list[dict[str, Any]], warnings: list[dict[str, Any]],
    invalidated: list[dict[str, Any]],
) -> str:
    base = f"/app/sessions/{escape(quote(session_id, safe=''), quote=True)}/keeper/checkpoints"
    warning_items = "".join(f"<li>{escape(str(item.get('message') or ''))}</li>" for item in warnings[:4])
    return f"""
      <section class="surface">
        <h2 id="keeper-checkpoints">存档</h2>
        <p>每次操作都会自动保存。想在关键时刻留一个能回来的点，就在这里起个名字。</p>
        <form class="form-stack" method="post" action="{base}/create">
          <label>存档名称
            <input type="text" name="label" maxlength="80" placeholder="例如：进地下档案室之前" required /></label>
          <details><summary>写一句备注</summary>
            <label>备注（只有主持人看得到）<textarea name="note" rows="2" maxlength="1000"></textarea></label></details>
          <div class="toolbar"><button class="button-button" type="submit">存一份</button>
            <a class="button-link ghost" href="{autosaves_href(session_id)}">自动存档</a></div>
        </form>
        <div class="card-list">{_render_keeper_checkpoint_cards(checkpoints, session_id=session_id)}</div>
        {f'<div class="notice-panel warn"><h3>导入时发现的问题</h3><ul>{warning_items}</ul></div>' if warning_items else ''}
        <details><summary>从备份文件找回存档</summary>
          <p>只接受从这个团导出的存档文件。导入会多出一份存档，不会改动现在的进度。</p>
          <form class="form-stack" method="post" enctype="multipart/form-data" action="{base}/import">
            <label>存档备份文件（最大 4 MB）
              <input type="file" name="checkpoint_file" accept=".json,application/json" required /></label>
            <button class="button-button secondary" type="submit">导入存档</button>
          </form>
        </details>
        <details><summary>导出完整数据</summary>
          <div class="toolbar">
            <a class="button-link ghost" download href="/sessions/{escape(session_id, quote=True)}/export">导出整个团</a>
            <a class="button-link ghost" download href="/sessions/{escape(session_id, quote=True)}/snapshot">导出现在的状态</a>
          </div>
        </details>
        {f'<details><summary>回到存档后作废的记录（{len(invalidated)}）</summary><div class="card-list">{_render_rollback_invalidation_history(invalidated)}</div></details>' if invalidated else ''}
      </section>
    """


def _render_event_cards(
    events: list[dict[str, Any]],
    *,
    empty_text: str,
    limit: int = 6,
) -> str:
    items = events[:limit]
    if not items:
        return f'<p class="empty">{escape(empty_text)}</p>'
    return '<ol class="event-list">' + "".join(
        f"<li><span>{escape(str(item.get('text') or '桌面有变化'))}</span>"
        f'<span class="helper">{event_time_html(item)}</span></li>'
        for item in items
    ) + "</ol>"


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


def _render_own_personal_endings(narrations: list[str]) -> str:
    if not narrations:
        return ""
    return (
        '<section class="surface" id="investigator-personal-endings"><h2>我的个人结局</h2>'
        + "".join(f'<p class="personal-epilogue-prose">{escape(text)}</p>' for text in narrations)
        + '</section>'
    )


def _render_public_scenario_resolution(payload: object, *, include_own_epilogue: bool = False) -> str:
    if not isinstance(payload, dict):
        return ""
    title = str(payload.get("conclusion_title") or "本局已结束")
    outcome = {
        "resolved": "真相大白", "partial": "留有余波", "failed": "没拦住", "abandoned": "中途离开",
    }.get(str(payload.get("outcome") or ""), "")
    epilogue = str(payload.get("public_epilogue") or "")
    follow_up = str(payload.get("public_follow_up_hook") or "").strip()
    personal = payload.get("own_personal_epilogue") if include_own_epilogue else None
    personal_html = (
        '<div class="list-card" id="investigator-personal-epilogue">'
        '<h3>我的个人尾声</h3><p class="helper">只有你和主持人看得到。</p>'
        f'<p class="personal-epilogue-prose">{escape(personal)}</p></div>'
        if isinstance(personal, str) and personal else ""
    )
    return f"""
      <section id="public-scenario-resolution" class="surface">
        <div class="surface-header">
          <h2>本局结局：{escape(title)}</h2>
          {f'<span class="tag success">{escape(outcome)}</span>' if outcome else ''}
        </div>
        <p class="preserve-lines">{escape(epilogue)}</p>
        {f'<p><strong>之后：</strong>{escape(follow_up)}</p>' if follow_up else ''}
        {personal_html}
      </section>
    """


def _render_public_campaign_continuity(snapshot: dict[str, Any]) -> str:
    continuity = snapshot.get("continuity")
    if not isinstance(continuity, dict):
        return ""
    previous_session_id = str(continuity.get("previous_session_id") or "").strip()
    scenario_title = str(continuity.get("previous_scenario_title") or "上一场调查").strip()
    conclusion = str(continuity.get("previous_conclusion_title") or "已收束").strip()
    epilogue = str(continuity.get("previous_public_epilogue") or "那一局没有留下公开的结局文字。").strip()
    hook = str(continuity.get("previous_public_follow_up_hook") or "").strip()
    sequence = continuity.get("sequence_number")
    link = (
        f'<p><a href="/app/sessions/{escape(quote(previous_session_id, safe=""), quote=True)}/recap">看上一场的回顾</a></p>'
        if previous_session_id else ""
    )
    return f"""
      <section id="public-campaign-continuity" class="surface">
        <div class="surface-header"><h2>前情：{escape(scenario_title)} · {escape(conclusion)}</h2>
          {f'<span class="tag">连续团第 {escape(str(sequence))} 场</span>' if sequence else ''}</div>
        <p class="preserve-lines">{escape(epilogue)}</p>
        {f'<p><strong>之后：</strong>{escape(hook)}</p>' if hook else ''}
        {link}
      </section>
    """


def _render_public_recap_human_surface(*, snapshot: dict[str, Any]) -> str:
    """The story as the whole table knows it, oldest first."""
    clues = _public_recap_items((snapshot.get("scenario") or {}).get("clues") or [])
    story = [
        f"<li><span>{escape(str(item.get('text') or '桌面有变化'))}</span>"
        f'<span class="helper">{event_time_html(item)}</span></li>'
        for item in _public_recap_items(snapshot.get("timeline") or [])
    ]
    recent = 30
    earlier = (
        f'<details><summary>更早的 {len(story) - recent} 件事</summary><ol class="event-list">{"".join(story[:-recent])}</ol></details>'
        if len(story) > recent else ""
    )
    clue_items = "".join(
        f"<li><strong>{escape(str(clue.get('title') or '线索'))}</strong><br>{escape(str(clue.get('text') or ''))}</li>"
        for clue in clues
    )
    return f"""
      {_render_public_scenario_resolution(snapshot.get('scenario_resolution'))}
      <div class="content-grid">
        <section id="session-public-recap" class="surface"><h2>发生过的事</h2>
          {earlier}
          {f'<ol class="event-list">{"".join(story[-recent:])}</ol>' if story else '<p class="empty">故事还没开始。</p>'}
        </section>
        <section id="session-public-clues" class="surface"><h2>大家都知道的线索</h2>
          {f'<ul class="clue-list">{clue_items}</ul>' if clue_items else '<p class="empty">还没有公开的线索。</p>'}
        </section>
      </div>
    """


def _render_session_overview_page(
    *, session_id: str, snapshot: dict[str, Any], role_codes: Mapping[str, str], problem: str = "", status_code: int = 200,
) -> HTMLResponse:
    participants = [item for item in snapshot.get("participants") or [] if isinstance(item, dict)]
    investigators = _human_investigators(participants, keeper_id=snapshot.get("keeper_id"))
    seats = [
        (str(item.get("actor_id") or ""), str(item.get("display_name") or "调查员"),
         str((item.get("character") or {}).get("occupation") or ""))
        for item in investigators
    ]
    scenario = snapshot.get("scenario") or {}
    title = str(scenario.get("title") or "未命名的团")
    keeper_href = f"/app/sessions/{session_id}/keeper"
    if snapshot.get("status") == SessionStatus.PLANNED.value:
        head = _page_head(
            eyebrow="准备开场", title=title,
            summary="三件事做完就能玩：请玩家入座、翻一遍手册、宣布开场。",
            actions=[("先看主持台", keeper_href, "ghost")],
        )
        body = head + render_lobby(
            session_id=session_id, snapshot=snapshot, seats=seats, codes=role_codes,
            start_form=_render_start_form(session_id=session_id, snapshot=snapshot),
        ) + render_campaign_settings(snapshot.get("campaign_settings"))
    else:
        by_id = _participant_map(participants)
        states = snapshot.get("character_states") or {}
        party = "".join(
            f"""
            <article class="list-card">
              <div class="list-head"><h3>{escape(name)}</h3><span class="helper">{escape(occupation)}</span></div>
              {_character_snapshot(by_id.get(actor_id), states.get(actor_id))}
              <div class="toolbar"><a class="button-link ghost" href="/app/sessions/{escape(session_id)}/investigator/{escape(actor_id)}">看看玩家页</a></div>
            </article>"""
            for actor_id, name, occupation in seats
        )
        clues = _public_recap_items(scenario.get("clues") or [])
        events = list(reversed(_public_recap_items(snapshot.get("timeline") or [])))
        scene = snapshot.get("current_scene") or {}
        completed = snapshot.get("status") == SessionStatus.COMPLETED.value
        body = (
            _page_head(
                eyebrow=_status_label(snapshot.get("status")), title=title,
                summary=f"现在在「{scene.get('title') or '未知场景'}」。" if not completed else "这一局已经结束。",
                actions=[
                    ("安排下一场", f"{keeper_href}#keeper-follow-up-session", "")
                    if completed and isinstance(snapshot.get("scenario_resolution"), dict)
                    else ("进入主持台", keeper_href, ""),
                    ("公开回顾", f"/app/sessions/{session_id}/recap", "ghost"),
                ],
            )
            + _render_public_scenario_resolution(snapshot.get("scenario_resolution"))
            + f"""
            <section class="surface" id="session-table-party"><h2>桌上的调查员</h2>
              <div class="surface-grid">{party}</div></section>
            <div class="content-grid">
              <section class="surface" id="session-visible-clues"><h2>大家都知道的线索</h2>
                <div class="card-list">{_render_clue_cards(clues) if clues else '<p class="empty">还没有公开的线索。</p>'}</div></section>
              <section class="surface" id="session-recent-events"><h2>最近发生</h2>{render_public_events(events)}</section>
            </div>"""
            + (
                f'<section class="surface" id="lobby-invite"><h2>邀请与重新入座</h2>{render_invites(session_id, seats, role_codes)}</section>'
                if role_codes and not completed else ""
            )
            + render_campaign_settings(snapshot.get("campaign_settings"))
        )
    body += render_delete_campaign(session_id, running=snapshot.get("status") in {"active", "paused"})
    response = render_web_app_shell(
        title=title,
        sidebar_html=_render_sidebar(active_section="sessions", session_snapshot=snapshot),
        body_html=_detail_block(problem or None, heading="没有删掉") + body,
        live=keeper_table(snapshot),
        status_code=status_code,
    )
    # Seat codes are shown here, so the page must never be cached or leaked as a referrer.
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def _render_prompt_cards(
    prompts: list[dict[str, Any]],
    *,
    snapshot: dict[str, Any],
    session_id: str,
    operator_id: str,
) -> str:
    cards: list[str] = []
    for prompt in prompts[:4]:
        prompt_id = str(prompt.get("prompt_id") or "prompt")
        sanity = prompt.get("category") == "san_aftermath"
        notes = "".join(f"<li>{escape(str(note))}</li>" for note in (prompt.get("notes") or [])[:3])
        buttons = (
            '<a class="button-link secondary" href="#keeper-san-aftermath">去处理</a>' if sanity
            else '<button class="button-button secondary" type="submit" name="status" value="completed">处理好了</button>'
        )
        cards.append(
            f"""
            <article class="keeper-prompt">
              <p>{escape(str(prompt.get('prompt_text') or '提醒'))}</p>
              {f'<ul class="meta-list helper">{notes}</ul>' if notes else ''}
              {render_wound_consciousness(session_id, snapshot, prompt)}
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/prompts/{escape(prompt_id)}/status">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
                <div class="toolbar">{buttons}
                  <button class="button-button ghost" type="submit" name="status" value="dismissed">这次不用</button></div>
                <details><summary>写一句备注</summary>
                  <label>备注<textarea name="note" rows="2" maxlength="4000"></textarea></label>
                  <button class="button-button ghost" type="submit" name="status" value="acknowledged">记下，稍后处理</button>
                </details>
              </form>
            </article>
            """
        )
    if not cards:
        return ""
    return (
        '<section class="surface" id="keeper-prompts"><div class="surface-header"><h2>剧本提醒</h2>'
        f'<a href="/app/sessions/{escape(session_id)}/keeper/prompts">全部 {len(prompts)} 条</a></div>'
        f'{"".join(cards)}</section>'
    )


def _render_draft_cards(
    drafts: list[dict[str, Any]],
    *,
    snapshot: dict[str, Any],
    session_id: str,
    reviewer_id: str,
    current_state_version: int | None = None,
) -> str:
    drafts = [draft for draft in drafts if str(draft.get("review_status") or "") == "pending"]
    if not drafts:
        return ""
    cards: list[str] = []
    context_session: SessionState | None = None
    has_context_neutral_records = bool(snapshot.get("investigator_notebooks")) or any(
        (item.get("details") or {}).get("control_type") == "session_lifecycle"
        and "saved_at_version" in item["details"]
        for item in snapshot.get("audit_log") or [] if isinstance(item, dict)
    )
    participant_names = {
        str(item.get("actor_id")): str(item.get("display_name") or item.get("actor_id"))
        for item in snapshot.get("participants", [])
        if isinstance(item, dict)
    }
    for draft in drafts[:4]:
        draft_id = str(draft.get("draft_id") or "draft")
        structured_action = draft.get("structured_action")
        structured = structured_action if isinstance(structured_action, dict) else {}
        is_public_result = draft.get("visibility_scope") == "public"
        result_audience = "全桌公开" if is_public_result else (
            "主持人和" + "、".join(
                participant_names[str(actor_id)] for actor_id in draft.get("visible_to", [])
                if str(actor_id) in participant_names
            ) if participant_names.keys() & set(draft.get("visible_to", [])) else "只有主持人看得到"
        )
        source_ids = set(extract_source_player_action_ids(structured))
        audience_sources = [AuthoritativeAction.model_validate(action)
                            for action in snapshot.get("authoritative_actions") or []
                            if action.get("action_id") in source_ids]
        requires_audience_confirmation = draft_result_audience_expands(
            audience_sources, result_scope=VisibilityScope(draft["visibility_scope"]),
            result_visible_to=draft.get("visible_to") or [],
            effects=ActionEffects.model_validate(draft.get("effects") or {}),
            investigator_ids=list(participant_names),
            clues=[ScenarioClue.model_validate(clue) for clue in (snapshot.get("scenario") or {}).get("clues", [])],
        )
        has_restricted_source = any(action.visibility_scope != VisibilityScope.PUBLIC for action in audience_sources)
        provenance = structured.get("ai_provenance")
        stale_ai = False
        if isinstance(provenance, dict):
            context_version = current_state_version
            provenance_version = provenance.get("state_version_after")
            if has_context_neutral_records and isinstance(provenance_version, int) and not isinstance(provenance_version, bool):
                if context_session is None:
                    context_session = SessionState.model_validate(snapshot)
                context_version = provenance_version + draft_context_version_drift(context_session, provenance_version)
            stale_ai = ai_provenance_version_consistency(provenance, current_state_version=context_version) == "stale"
        offline_draft = structured.get('offline_turn_draft') is True
        written_by_ai = isinstance(provenance, dict) or structured.get("local_turn_draft") is True
        offline_refresh = ''
        draft_version = draft.get('created_at_version')
        if (offline_draft and snapshot.get('status') == SessionStatus.ACTIVE.value
                and type(draft_version) is int and current_state_version is not None
                and current_state_version - draft_version > SessionService.MAX_REVIEW_VERSION_DRIFT):
            context_session = context_session or SessionState.model_validate(snapshot)
            if draft_context_version_drift(context_session, draft_version) > SessionService.MAX_REVIEW_VERSION_DRIFT:
                offline_refresh = (
                    '<p class="helper">写这份草稿之后变化太大，不能直接用了。可以重新整理一份，你改过的文字会带过去。</p>'
                    '<button class="button-button secondary" type="submit" name="decision" value="refresh-offline">'
                    '重新整理</button>'
                )
        sources = "".join(
            f'<li><strong>{escape(participant_names.get(action.actor_id or "", "调查员"))}</strong>：{escape(_excerpt(action.text, limit=160))}</li>'
            for action in audience_sources
        )
        effect_lines = draft_effect_lines(draft.get("effects") or {}, snapshot)
        consequences = (
            '<p><strong>采用后会同时：</strong></p><ul class="meta-list">'
            + "".join(f"<li>{escape(line)}</li>" for line in effect_lines) + "</ul>"
        ) if effect_lines else ""
        guidance = str(draft.get('rationale_summary') or '').strip()
        if not (offline_draft):
            guidance = ""
        confirmation = ''
        if requires_audience_confirmation or has_restricted_source:
            confirmation = (
                '<label class="checkbox-row"><input type="checkbox" name="audience_expansion_confirmed" value="true" /> '
                + ('让没听到原话的人也知道这个结果' if requires_audience_confirmation
                   else '原话是私下说的。要让更多人知道就勾选。')
                + '</label>'
            )
        cards.append(
            f"""
            <article class="ai-draft-review-card">
              <div class="list-head"><h3>{'AI 草稿' if written_by_ai else '待审草稿'}</h3>
                <span class="tag">{'谁能看到：' + escape(result_audience)}</span></div>
              {f'<ul class="meta-list helper">{sources}</ul>' if sources else ''}
              {'<p class="helper">这是给这位调查员的行动写的草稿。</p>' if draft.get("actor_type") == "investigator" else ''}
              {f'<aside class="draft-review-guidance">{consequences}{f"<p>{escape(guidance)}</p>" if guidance else ""}</aside>' if consequences or guidance else ''}
              {'<p class="notice warn">写这份草稿之后又有了变化。请对照现在的情况修改，或退回重写。</p>' if stale_ai else ''}
              <form class="keeper-review-form" data-draft-id="{escape(draft_id, quote=True)}" method="post" action="/app/sessions/{escape(session_id)}/draft-actions/{escape(draft_id)}/review">
                <input type="hidden" name="reviewer_id" value="{escape(reviewer_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(current_state_version if current_state_version is not None else ''))}" />
                <label>{'玩家将看到的文字' if is_public_result else '玩家会看到'}
                  <textarea name="final_text" rows="6" maxlength="4000" required>{escape(str(draft.get('draft_text') or ''))}</textarea>
                </label>
                {confirmation}
                <p class="helper" data-review-status role="status" aria-live="polite"></p>
                <div class="toolbar">
                  <button class="button-button" type="submit" name="decision" value="edit">采用，发给{'全桌' if is_public_result else '这些人'}</button>
                  <button class="button-button danger" type="submit" name="decision" value="reject">退回，不采用</button>
                  {offline_refresh}
                </div>
                <details><summary>更多</summary>
                  <label>审阅备注（只有主持人看得到）
                    <textarea name="editor_notes" rows="2" maxlength="1200"></textarea></label>
                  <div class="toolbar">
                    <button class="button-button ghost" type="button" data-review-reset>恢复草稿原文</button>
                  </div>
                </details>
              </form>
            </article>
            """
        )
    more = f'<p class="helper">还有 {len(drafts) - 4} 条，处理完这些后显示。</p>' if len(drafts) > 4 else ""
    return (
        '<section id="keeper-draft-review" class="surface"><div class="surface-header"><h2>审草稿</h2>'
        '<p>采用之后，玩家才看得到。</p></div>'
        f'{"".join(cards)}{more}</section>'
    )


def _render_wound_cards(
    *,
    character_states: dict[str, dict[str, Any]],
    participant_by_id: dict[str, dict[str, Any]],
    session_id: str,
    operator_id: str,
    state_version: int,
    recovery_blocked_reason: str | None,
    world_time: dict[str, Any],
    session_status: str,
    caregiver_blocked_actor_ids: list[str],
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
            action_toolbar = '<p class="meta-line">已经死亡。</p>'
        elif state.get("is_dying") or state.get("rescue_window_open"):
            action_toolbar = f"""
              <div class="inline-form-grid">
                <form method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/resolve">
                  <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                  <input type="hidden" name="resolution" value="{escape(KeeperWoundResolution.KEEP_RESCUE_WINDOW_OPEN.value)}" />
                  <button class="button-button ghost" type="submit">还来得及抢救</button>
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
            action_toolbar = '<p class="meta-line">现在没有危急伤势，可以直接记录休养。</p>'
        caregiver_options = ['<option value="">无额外医学照护</option>']
        for candidate_id, candidate in participant_by_id.items():
            medicine = dict(_investigator_skill_options(candidate, character_states.get(candidate_id) or {})).get("医学", 0)
            if medicine < 1:
                continue
            blocked = candidate_id in caregiver_blocked_actor_ids
            label = f'{candidate.get("display_name") or candidate_id}（医学 {medicine}'
            label += '；现在不能护理别人）' if blocked else '）'
            caregiver_options.append(
                f'<option value="{escape(candidate_id)}"{" disabled" if blocked else ""}>{escape(label)}</option>'
            )
        caregiver_option_html = "".join(caregiver_options)
        recovery_blocked = (
            state.get("death_confirmed")
            or (state.get("wound_treatment") or {}).get("needs_medical_care")
            or state.get("is_dying")
            or state.get("rescue_window_open")
            or (state.get("is_unconscious") and not state.get("is_stable"))
        )
        clock_configured = bool(world_time.get("clock_configured"))
        accounted_through = state.get(
            "wound_recovery_accounted_through_elapsed_minutes"
        )
        accounted_through = int(accounted_through) if accounted_through is not None else 0
        available_minutes = max(
            0,
            int(world_time.get("elapsed_minutes_total") or 0) - accounted_through,
        )
        available_days = min(30, available_minutes // MINUTES_PER_DAY)
        clock_field = (
            '<input type="hidden" name="use_world_clock" value="true" />'
            if clock_configured
            else '<input type="hidden" name="use_world_clock" value="false" />'
        )
        interval_copy = (
            f"时钟中有 {available_days} 天可以算进休养"
            if clock_configured
            else "没有设剧情时间，请自己填过了多久"
        )
        if recovery_blocked_reason is not None:
            recovery_form = f'<p class="meta-line">{escape(recovery_blocked_reason)}</p>'
        elif recovery_blocked:
            recovery_form = '<p class="meta-line">先处理急救和危急伤势，再休养。</p>'
        elif current_hit_points >= int(max_hit_points) and not state.get("heavy_wound_active"):
            recovery_form = '<p class="meta-line">生命是满的，不用休养。</p>'
        elif state.get("heavy_wound_active") and clock_configured and available_days < 7:
            recovery_form = (
                f'<p class="meta-line">重伤恢复要休养满 7 天，现在只有 {available_days} 天。</p>'
            )
        elif state.get("heavy_wound_active"):
            recovery_form = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/recover">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <input type="hidden" name="elapsed_days" value="7" />
                {clock_field}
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
                <p class="helper">只选这周真正在照顾伤者的调查员。</p>
                <p class="meta-line">{escape(interval_copy)}</p>
                <input type="hidden" name="elapsed_interval_confirmed" value="true" />
                <button class="button-button secondary" type="submit">进行每周重伤恢复检定</button>
              </form>
            """
        elif clock_configured and available_days < 1:
            recovery_form = (
                '<p class="meta-line">还没过满一天，先让剧情时间往前走。</p>'
            )
        else:
            max_days = available_days if clock_configured else 30
            recovery_form = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/wounds/{escape(actor_id)}/recover">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <input type="hidden" name="rest_quality" value="standard" />
                {clock_field}
                <label>已经过的休养天数
                  <input type="number" name="elapsed_days" value="1" min="1" max="{escape(str(max_days))}" required />
                </label>
                <p class="meta-line">{escape(interval_copy)}</p>
                <input type="hidden" name="elapsed_interval_confirmed" value="true" />
                <button class="button-button secondary" type="submit">记录普通伤势恢复</button>
              </form>
            """
        latest_recovery = (state.get("wound_recovery_history") or [])[-1:]
        latest_recovery_html = ""
        if latest_recovery:
            recovery = latest_recovery[0]
            clock_copy = " · 按剧情时间算" if recovery.get("world_clock_bound") else ""
            latest_recovery_html = (
                '<p class="meta-line">最近恢复：'
                f'{escape(str(recovery.get("elapsed_days") or "—"))} 天 · '
                f'生命 +{escape(str(recovery.get("hp_recovered") or 0))} · '
                f'{escape(str(recovery.get("hp_before") or 0))} → {escape(str(recovery.get("hp_after") or 0))}{clock_copy}</p>'
            )
        rows.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(name)}</h3>
                <span class="tag danger">{escape(str(state.get('current_hit_points', '—')))} 生命</span>
              </div>
              <p>{escape(' / '.join(flags) or '一般伤势')}</p>
              <p class="meta-line">生命 {escape(str(current_hit_points))} / {escape(str(max_hit_points))}</p>
              {latest_recovery_html}
              {action_toolbar}
              <p class="helper">“判定为稳定昏迷”是破例：不恢复生命。</p>
              {keeper_treatment_form(session_id=session_id, actor_id=actor_id, operator_id=operator_id,
                  state_version=state_version, state=state, participants=participant_by_id, world_time=world_time,
                  session_status=session_status)}
              <div class="divider"></div>
              <h4>休养</h4>
              {recovery_form}
            </article>
            """
        )
    return "".join(rows) if rows else '<p class="empty">没有人受伤。</p>'


def _keeper_wound_recovery_blocker(snapshot: dict[str, Any]) -> str | None:
    status = str(snapshot.get("status") or "")
    if status not in {"active", "paused"}:
        return "本局已结束。" if status == "completed" else "开场之后再用。"
    combat_context = snapshot.get("combat_context") or {}
    if combat_context.get("status") == "active":
        return "先结束战斗。"
    chase_context = snapshot.get("chase_context") or {}
    if chase_context.get("status") in {
        "setup",
        "active",
        "awaiting_keeper_resolution",
    }:
        return "先结束追逐。"
    if any(
        isinstance(state, dict) and state.get("pending_damage_context") is not None
        for state in (snapshot.get("character_states") or {}).values()
    ):
        return "先算完伤害。"
    return None


def _world_time_state(payload: dict[str, Any]) -> dict[str, Any]:
    canonical = payload.get("canonical_state") or payload.get("canonical_projection") or {}
    world_time = canonical.get("world_time_state") or {}
    return world_time if isinstance(world_time, dict) else {}


def _world_time_label(world_time: dict[str, Any]) -> str:
    if not world_time.get("clock_configured"):
        return "还没设置"
    day = int(world_time.get("game_day") or 1)
    return format_world_time(
        game_day=day,
        minute_of_day=int(world_time.get("minute_of_day") or 0),
        calendar_date=game_calendar_date(world_time.get("calendar_day_one"), day),
    )


def _render_keeper_world_time_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    schedule_values: Mapping[str, str] | None = None,
    timed_plot_values: Mapping[str, str] | None = None,
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    world_time = _world_time_state(snapshot)
    blocked_reason = _keeper_wound_recovery_blocker(snapshot)
    configured = bool(world_time.get("clock_configured"))
    current_label = _world_time_label(world_time)
    total_elapsed = int(world_time.get("elapsed_minutes_total") or 0)
    last_reason = str(world_time.get("last_advance_reason") or "还没有推进说明")
    pressure_html = ""
    if (snapshot.get("scenario") or {}).get("pressure_clock"):
        pressure_html = render_keeper_scenario_pressure(SessionState.model_validate(snapshot))
    campaign_history = [
        memory
        for memory in snapshot.get("campaign_world_memory_history") or []
        if isinstance(memory, dict)
    ]
    latest_memory = campaign_history[-1] if campaign_history else None
    if blocked_reason is not None:
        form_html = f'<p class="meta-line">{escape(blocked_reason)}</p>'
        if configured and snapshot.get("status") in {"active", "paused"} and snapshot.get("pending_clock_plan"):
            form_html += render_keeper_clock_plan(session_id, snapshot, operator_id=operator_id, advance_blocked=True)
    elif not configured:
        adoption_html = ""
        if latest_memory is not None and latest_memory.get("world_time_configured"):
            archived_day = int(latest_memory.get("final_world_day") or 1)
            archived_label = format_world_time(
                game_day=archived_day,
                minute_of_day=int(latest_memory.get("final_minute_of_day") or 0),
                calendar_date=game_calendar_date(latest_memory.get("calendar_day_one"), archived_day),
            )
            adoption_html = f"""
              <section class="subsection keeper-campaign-time-adoption">
                <h4>接着上一场结束的时间</h4>
                <p class="meta-line">{escape(str(latest_memory.get('scenario_title') or '上一场'))} · {escape(archived_label)} · 之前的记录 {escape(format_elapsed_minutes(int(latest_memory.get('elapsed_minutes_total') or 0)))}</p>
                <p class="helper">只接着用上一场结束时的时间。</p>
                <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/world-time/adopt-campaign">
                  <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                  <input type="hidden" name="source_session_id" value="{escape(str(latest_memory.get('source_session_id') or ''))}" />
                  <label>这段时间在做什么（全桌看得到）<input type="text" name="reason" value="接着上一场结束的时间" maxlength="200" required /></label>
                  <input type="hidden" name="adoption_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">接着上一场结束的时间</button>
                </form>
              </section>
            """
        elif latest_memory is not None:
            adoption_html = (
                '<p class="helper keeper-campaign-time-unavailable">'
                "上一场没有设剧情时间，请手动填。"
                "</p>"
            )
        draft = (snapshot.get("scenario") or {}).get("authoring_source") or {}
        suggestion = draft.get("suggested_opening_time") if latest_memory is None else None
        suggested_date = draft.get("suggested_opening_date") if latest_memory is None else None
        hour, minute = suggestion.split(":") if suggestion else ("08", "00")
        opening_notice = (f'<p class="helper">按剧本预填第 1 天 {escape(suggestion)}，可以改。</p>'
                          if suggestion else '')
        manual_form = f"""
          <section class="subsection">
            <h4>自己填现在的时间</h4>
            {opening_notice}
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/world-time/initialize">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <div class="field-grid compact">
              <label>游戏日<input type="number" name="game_day" value="1" min="1" max="9999" required /></label>
              <label>小时<input type="number" name="hour" value="{int(hour)}" min="0" max="23" required /></label>
              <label>分钟<input type="number" name="minute" value="{int(minute)}" min="0" max="59" required /></label>
            </div>
            <label>剧情里是哪一天（可选）<input type="date" name="calendar_date" value="{escape(suggested_date or '', quote=True)}" /></label>
            <p class="helper">全桌都能看到日期。不填就用“第几日”。</p>
            <label>这段时间在做什么（全桌看得到）<input type="text" name="reason" value="开场时间" maxlength="200" required /></label>
            <input type="hidden" name="time_position_confirmed" value="true" />
            <button class="button-button secondary" type="submit">设置游戏内时钟</button>
          </form>
          </section>
        """
        form_html = adoption_html + manual_form
    else:
        anchor_html = "" if world_time.get("calendar_day_one") else f"""
          <details class="subsection">
            <summary>补上日期</summary>
            <p class="helper">只能补一次。全桌会看到这个日期，之前的记录不变。</p>
            <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/world-time/calendar">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{state_version}" />
              <label>今天的日期<input type="date" name="calendar_date" required /></label>
              <input type="hidden" name="calendar_anchor_confirmed" value="true" />
              <button class="button-button secondary" type="submit">保存日期</button>
            </form>
          </details>
        """
        manual_advance = "" if snapshot.get("pending_clock_plan") else f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/world-time/advance">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <div class="field-grid compact">
              <label>小时<input type="number" name="elapsed_hours" value="0" min="0" max="168" required /></label>
              <label>分钟<input type="number" name="elapsed_minutes_remainder" value="0" min="0" max="59" required /></label>
            </div>
                        <label>这段时间在做什么（全桌看得到）<input type="text" name="reason" value="调查与移动" maxlength="200" required /></label>
            <input type="hidden" name="elapsed_interval_confirmed" value="true" />
            <button class="button-button secondary" type="submit">时间过去</button>
          </form>
          {render_next_timed_plot_advance(session_id, snapshot, operator_id=operator_id)}
        """
        form_html = (
            anchor_html + render_clock_checkpoint_hint(snapshot) + render_investigation_clock_hint(snapshot) + manual_advance
            + render_keeper_clock_plan(session_id, snapshot, operator_id=operator_id)
        )
    return f"""
      <article id="keeper-world-time" class="list-card">
        <div class="list-head"><h3>游戏内时钟</h3><span class="tag">{escape(current_label)}</span></div>
        <p class="meta-line">已经过去 {escape(format_elapsed_minutes(total_elapsed))} · {escape(last_reason)}</p>
        {form_html}
      </article>
      {pressure_html}
      {render_keeper_shared_tracks(session_id, snapshot, operator_id=operator_id)}
      {render_keeper_npc_schedule(session_id, snapshot, values=schedule_values, movement_blocker=blocked_reason)}
      {render_keeper_timed_plot(session_id, snapshot, operator_id=operator_id, values=timed_plot_values)}
    """


def _render_keeper_npc_travel_controls(snapshot: dict[str, Any]) -> str:
    scenario = snapshot.get("scenario") or {}
    runtime_by_id = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    scene_titles = {
        str(scene["scene_id"]): str(scene["title"])
        for scene in scenario.get("scenes") or []
    }
    current_scene_id = str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    choices: list[str] = []
    for npc in scenario.get("npcs") or []:
        npc_id = str(npc.get("npc_id") or "")
        runtime = runtime_by_id.get(npc_id) or {}
        if not runtime.get("known_to_investigators") or not runtime.get("present_in_scene"):
            continue
        location = str(runtime.get("active_scene_id") or current_scene_id)
        label = f"{npc.get('name') or npc_id} · {scene_titles.get(location, '现在的地点')}"
        if warning := snapshot.get("departure_warnings", {}).get(npc_id):
            label += f" · {warning}"
        choices.append(
            f'<label class="checkbox-row"><input type="checkbox" name="accompany_npc__{escape(npc_id, quote=True)}" value="true" />'
            f'{escape(label)}</label>'
        )
    if not choices:
        return ''
    return f"""
      <fieldset class="keeper-npc-travel"><legend>谁跟着一起走（不勾就留在原地）</legend>
        {''.join(choices)}
                <label class="checkbox-row"><input type="checkbox" name="npc_travel_confirmed" value="true" />勾选的人确实同行</label>
      </fieldset>
    """


def _selected_accompanying_npc_ids(form: dict[str, Any]) -> list[str]:
    return [key.removeprefix("accompany_npc__") for key, value in form.items()
            if key.startswith("accompany_npc__") and value == "true"]


@dataclass(frozen=True)
class _Destination:
    scene_id: str
    label: str
    private: bool
    locked: bool


def _destinations(snapshot: Mapping[str, Any]) -> list[_Destination]:
    gates = (snapshot.get("canonical_state") or {}).get("scene_gate_runtime") or {}
    places: list[_Destination] = []
    for scene in (snapshot.get("scenario") or {}).get("scenes") or []:
        scene_id = str(scene.get("scene_id") or "")
        opened = str((gates.get(scene_id) or {}).get("status") or ("available" if scene.get("revealed") else "locked")) == "available"
        note = ("" if opened else " · 你临时加的" if scene_id.startswith("scene.keeper-")
                else " · 还没开放，要看条件" if scene.get("entry_policy") == "clues" else " · 还没开放")
        places.append(_Destination(
            scene_id=scene_id, label=f'{scene.get("title") or scene_id}{note}',
            private=str(scene.get("visibility_scope") or "public") != "public", locked=not opened))
    return places


def _render_destination_details(places: Sequence[_Destination]) -> str:
    """Only what the chosen place needs: words for a hidden one, a decision for a closed one."""
    def when(chosen: list[str]) -> str:
        return f'data-when="target_scene_id={escape("|".join(chosen), quote=True)}"'

    private = [place.scene_id for place in places if place.private]
    locked = [place.scene_id for place in places if place.locked]
    words = f"""
            <div class="form-stack" {when(private)}>
              <p class="helper">玩家还不知道这个地方，写一下他们会看到什么。</p>
              <label>地点叫什么<input type="text" name="public_title" maxlength="120" placeholder="玩家看到的名字" /></label>
              <label>第一眼看到什么<textarea name="public_summary" maxlength="600" rows="3" placeholder="只写看得见、听得到的"></textarea></label>
            </div>""" if private else ""
    decision = f"""
            <label class="checkbox-row" {when(locked)}><input type="checkbox" name="keeper_override_confirmed" value="true" />
              这个地点还没开放，我决定现在就让他们进去</label>""" if locked else ""
    return words + decision


def _render_keeper_scene_transition_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    session = SessionState.model_validate(snapshot)
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    current_scene = snapshot.get("current_scene") or {}
    current_scene_id = str(current_scene.get("scene_id") or "")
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
            "先处理那份 AI 草稿。"
            if draft_pending
            else "换场景就是这次行动的结果"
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
        "<fieldset><legend>顺便了结这些行动（最多 4 条）</legend>"
        + "".join(pending_action_controls)
        + "</fieldset>"
        if pending_action_controls
        else ''
    )
    destinations = [place for place in _destinations(snapshot) if place.scene_id != current_scene_id]
    options = [f'<option value="{escape(place.scene_id, quote=True)}">{escape(place.label)}</option>' for place in destinations]

    if blocked_reason is not None:
        form_html = f'<p class="meta-line">{escape(blocked_reason)}</p>'
    elif not options:
        form_html = '<p class="empty">没有别的地点可以换。</p>'
    else:
        form_html = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/scene-transition">
            <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            {pending_actions_html}
            <label>去哪里
              <select name="target_scene_id" required>{''.join(options)}</select>
            </label>
            {_render_destination_details(destinations)}
            <label>怎么去的（全桌看得到）<input type="text" name="reason" value="调查员前往新的调查地点" maxlength="200" required /></label>
            {_render_keeper_npc_travel_controls(snapshot)}
            <input type="hidden" name="transition_confirmed" value="true" />
            <button class="button-button" type="submit">全队出发</button>
          </form>
        """
    create_form = ""
    if str(snapshot.get("status") or "") != SessionStatus.COMPLETED.value:
        create_form = f"""
          <details id="keeper-create-scene" class="web-shell-advanced">
            <summary>加一个剧本里没有的地点</summary>
            <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/scenes">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{state_version}" />
              <label>地点名称<input type="text" name="title" maxlength="120" required /></label>
              <label>第一眼看到什么<textarea name="summary" maxlength="600" rows="3" required></textarea></label>
              <label>场景类型
                <select name="phase">
                  <option value="investigation">调查</option>
                  <option value="social">社交</option>
                  <option value="danger">危险</option>
                  <option value="transition">过渡</option>
                </select>
              </label>
              <input type="hidden" name="creation_confirmed" value="true" />
              <button class="button-button secondary" type="submit">加入</button>
            </form>
            <p class="helper">加进来之后先锁着，玩家看不到，等你换场景时再开放。</p>
          </details>
        """
    return f"""
      <article id="keeper-scene-transition" class="list-card">
        <div class="list-head"><h3>场景切换</h3><span class="tag">{escape(str(current_scene.get('title') or '未知场景'))}</span></div>
        <p class="helper">全队一起走。还没处理的行动要先处理，或在下面勾选一起了结。只动几个人请用“分头走”。</p>
        {render_keeper_scene_entry_progress(session)}
        {form_html}
        {create_form}
        {_render_keeper_split_movement(session_id=session_id, snapshot=snapshot, session=session)}
      </article>
    """


def _render_keeper_split_movement(*, session_id: str, snapshot: dict[str, Any], session: SessionState) -> str:
    current = snapshot.get("current_scene") or {}
    placements = snapshot.get("investigator_scenes") or {}
    participants = snapshot.get("participants") or []
    actor_controls = ""
    for person in participants:
        actor_id = str(person["actor_id"])
        placement = placements.get(actor_id) or current
        blocker = investigator_movement_blocker(session, actor_ids=(actor_id,), target_scene_id=str(placement["scene_id"]))
        hint = (" · 先处理他的伤害" if blocker == "keeper_scene_transition_pending_damage"
                else " · 正在战斗或追逐" if blocker else "")
        actor_controls += (
            f'<label class="checkbox-row"><input type="checkbox" name="move_actor__{escape(actor_id, quote=True)}" '
            f'value="true" {"disabled" if blocker else ""} />'
            f'{escape(str(person.get("display_name") or actor_id))} · '
            f'{escape(str(placement.get("title") or "未指定"))}{hint}</label>'
        )
    destinations = _destinations(snapshot)
    options = ""
    for place in destinations:
        blocker = investigator_movement_blocker(session, actor_ids=(), target_scene_id=place.scene_id)
        options += (f'<option value="{escape(place.scene_id, quote=True)}" {"disabled" if blocker else ""}>'
                    f'{escape(place.label)}{" · 正在战斗或追逐" if blocker else ""}</option>')
    sources = "".join(
        f'<label class="checkbox-row"><input type="checkbox" name="resolve_player_action__{escape(str(action["action_id"]))}" value="true" />'
        f'{escape(str(action.get("text") or "行动"))}</label>'
        for action in (snapshot.get("player_turn_status") or {}).get("pending_actions") or []
    )
    focus_options = "".join(
        f'<option value="{escape(str(p["actor_id"]))}">{escape(str(p.get("display_name") or p["actor_id"]))} · '
        f'{escape(str((placements.get(p["actor_id"]) or current).get("title") or "未指定"))}</option>'
        for p in participants
    )
    requests = render_keeper_travel_requests(session, snapshot.get("player_turn_status") or {})
    apart = len({str((placements.get(p["actor_id"]) or current).get("scene_id")) for p in participants}) > 1
    if len(participants) < 2 and not requests:
        return ""
    return f"""
      <details id="keeper-split-movement"{" open" if requests or apart else ""}>
        <summary>分头走或重新会合</summary>
        <p class="helper">只移动勾选的人。他们还没处理的行动要先处理，或在下面勾选一起了结。</p>
        {requests}
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/investigator-movement">
          <input type="hidden" name="operator_id" value="{escape(_keeper_operator_id(snapshot))}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
          <fieldset><legend>谁走</legend>{actor_controls}</fieldset>
          <label>去哪里<select name="target_scene_id" required>{options}</select></label>
          {f"<fieldset><legend>顺便了结这些行动</legend>{sources}</fieldset>" if sources else ""}
          {_render_destination_details(destinations)}
          <label>怎么去的（只有走的人看得到）<input name="reason" required maxlength="200" /></label>
          {_render_keeper_npc_travel_controls(snapshot)}
          <input type="hidden" name="transition_confirmed" value="true" />
          <button class="button-button secondary" type="submit">让他们出发</button>
        </form>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/scene-focus">
          <h4>换到另一组</h4>
          <p class="helper">只切换你的画面，不移动任何人。战斗或追逐没结束时不能切。</p>
          <input type="hidden" name="operator_id" value="{escape(_keeper_operator_id(snapshot))}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
          <label>跟着谁<select name="actor_id" required>{focus_options}</select></label>
          <input type="hidden" name="focus_confirmed" value="true" />
          <button class="button-button secondary" type="submit">切过去</button>
        </form>
      </details>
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
    current_scene = snapshot.get("current_scene") or {}
    current_scene_id = str(current_scene.get("scene_id") or "")
    current_scene_title = str(current_scene.get("title") or "你正在主持的地点")
    investigator_scenes = snapshot.get("investigator_scenes") or {}

    receipt_controls: list[str] = []
    eligible_count = 0
    local_source_available = False
    for receipt in turn_status.get("rule_check_receipts") or []:
        if not isinstance(receipt, dict):
            continue
        structured = receipt.get("structured_action") or {}
        if (not isinstance(structured, dict) or structured.get("check_kind") != "skill"
                or structured.get("companion_result")):
            continue
        source_action_id = str(structured.get("source_player_action_id") or "")
        source_action = pending_action_by_id.get(source_action_id)
        if source_action is None or source_action.get("visibility_scope") not in {"public", "shared_subset"}:
            continue
        actor_id = str(source_action.get("actor_id") or "")
        actor_name = str(
            (participant_by_id.get(actor_id) or {}).get("display_name") or actor_id
        )
        actor_scene = investigator_scenes.get(actor_id) or current_scene
        actor_scene_id = str(actor_scene.get("scene_id") or "")
        actor_scene_title = str(actor_scene.get("title") or "未命名地点")
        receipt_action_id = str(receipt.get("action_id") or "")
        if not receipt_action_id:
            continue
        base_receipt_action_id = str(
            structured.get("rule_check_receipt_action_id") or receipt_action_id
        )
        disabled_reason = ""
        if source_action_id in pending_draft_source_ids:
            disabled_reason = "先处理那份 AI 草稿。"
        elif base_receipt_action_id in open_push_receipt_ids:
            disabled_reason = "先处理完孤注一掷。"
        elif actor_scene_id != current_scene_id:
            disabled_reason = (
                f"调查员在“{actor_scene_title}”，请先切到那一组。"
            )
        else:
            eligible_count += 1
            local_source_available |= source_action.get("visibility_scope") == "shared_subset"
        effective_total, effective_outcome = _effective_rule_check_display(structured)
        check_label = str(structured.get("check_label") or "技能")
        check_summary = (
            f"{check_label} {effective_total}/"
            f"{structured.get('target_value') or '—'} · "
            f"{_roll_outcome_label(effective_outcome)}{required_difficulty_copy(structured)}"
        )
        field_name = GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX + receipt_action_id
        disabled = " disabled" if disabled_reason else ""
        tag = (
            '<span class="tag warn">暂不可选</span>'
            if disabled_reason
            else '<span class="tag">已经掷过</span>'
        )
        helper = disabled_reason or (
            f"地点：{actor_scene_title}。选上之后，会和其他人的结果一起算。"
        )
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
        form_html = '<p class="meta-line">现在不能做多人检定。</p>'
    elif eligible_count < 2:
        form_html = (
            receipts_html
            + '<p class="empty">要有两位在同一地点的调查员，各自掷过一次技能检定。</p>'
        )
    else:
        form_html = f"""
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/group-skill-check-resolution">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
            <p class="meta-line">你在看的地点：{escape(current_scene_title)}。只有在这里的调查员能一起掷。</p>
            <fieldset><legend>选这里 2–4 个人的检定结果</legend>{receipts_html}</fieldset>
            <label>共同目标
              <input type="text" name="objective_label" maxlength="120" placeholder="例如：在档案库中找到失踪船员名册" required />
            </label>
            <label>技能配合方式
              <select name="skill_mode" required>
                <option value="{GroupSkillCheckSkillMode.SHARED_SKILL.value}">同技能协作（例如共同检索或侦查）</option>
                <option value="{GroupSkillCheckSkillMode.COMPLEMENTARY_SKILLS.value}">互补技能配合（例如魅惑与恐吓共同审讯）</option>
              </select>
            </label>
            <label>规则聚合方式
              <select name="resolution_mode" required>
                <option value="{GroupSkillCheckResolutionMode.ANY_SUCCESS.value}">有一人成功就行（研究、侦查、急救协作）</option>
                <option value="{GroupSkillCheckResolutionMode.ALL_SUCCEED.value}">每个人都要成功（比如一起潜行）</option>
              </select>
            </label>
            <label>结果叙事
              <textarea name="result_narration" maxlength="600" rows="3" placeholder="只写所选接收者可知的共同结果；失败时写清推进方式、时间、风险或信息代价。" required></textarea>
            </label>
            <label class="checkbox-row"><input type="checkbox" name="participants_only" value="true"{" checked" if local_source_available else ""} /> 只给参加的人看（有私下行动时要勾）</label>
            <input type="hidden" name="resolution_confirmed" value="true" />
            <button class="button-button secondary" type="submit">合并结果</button>
          </form>
        """
    if not receipt_controls:
        form_html = '<p class="empty">还没有能合并的检定结果。</p>'
    return f"""
      <article id="keeper-group-skill-check-resolution" class="list-card">
        <p>先让每个人各自掷完，再在这里合成一个结果，不会重掷。</p>
        <p class="meta-line">失败也要给出代价或新的机会。</p>
        {form_html}
      </article>
    """


def _render_keeper_narration_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    local_ai_ready: bool = False,
) -> str:
    """The one form a Keeper uses every round: pick declarations, write what happens."""
    if str(snapshot.get("status") or "") not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        return ""
    operator_id = _keeper_operator_id(snapshot)
    active = snapshot.get("status") == SessionStatus.ACTIVE.value
    scene_title_by_actor: dict[str, str] = {}
    beat_outcome_fields = npc_outcome_fields = track_fields = ""
    try:
        narration_session = SessionState.model_validate(snapshot)
        beat_outcome_fields = render_keeper_beat_outcome_fields(narration_session)
        npc_outcome_fields = render_keeper_npc_outcome_fields(narration_session)
        track_fields = render_narration_tracks(narration_session)
        if narration_session.investigator_scenes:
            scene_title_by_actor = {
                participant.actor_id: investigator_scene(narration_session, participant.actor_id).title
                for participant in narration_session.participants
            }
    except ValidationError:
        narration_session = None
    private_citations = keeper_citations(narration_session)
    private_citations.update(keeper_decision_context(narration_session))
    participants = [
        participant
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict) and str(participant.get("actor_id") or "") != operator_id
    ]
    participant_by_id = _participant_map(participants)
    turn_status = snapshot.get("player_turn_status") or {}
    pending_actions = [action for action in turn_status.get("pending_actions") or [] if isinstance(action, dict)]
    drafted = {str(source_id) for source_id in turn_status.get("pending_draft_source_ids") or []}
    awaiting_check = {str(source_id) for source_id in turn_status.get("pending_check_source_ids") or []}
    receipt_by_source_id = {
        str(receipt["structured_action"].get("source_player_action_id") or ""): receipt["structured_action"]
        for receipt in turn_status.get("rule_check_receipts") or []
        if isinstance(receipt, dict) and isinstance(receipt.get("structured_action"), dict)
        and receipt["structured_action"].get("source_player_action_id")
    }
    ready = [action for action in pending_actions if action.get("action_id") not in drafted | awaiting_check]
    choices: list[str] = []
    for action in pending_actions:
        action_id = str(action.get("action_id") or "")
        actor_id = str(action.get("actor_id") or "")
        if not action_id or not actor_id:
            continue
        name = str((participant_by_id.get(actor_id) or {}).get("display_name") or actor_id)
        structured = receipt_by_source_id.get(action_id)
        check_copy = ""
        if structured is not None:
            total, outcome = _effective_rule_check_display(structured)
            check_copy = (
                f'<span class="check-result"><strong>{escape(str(structured.get("check_label") or "检定"))}</strong> '
                f'{escape(str(total))}/{escape(str(structured.get("target_value") or "—"))} · {escape(_roll_outcome_label(outcome))}'
                + (escape(required_difficulty_copy(structured)) if structured.get("companion_result") else "")
                + "</span>"
            )
        blocked = action_id in drafted or action_id in awaiting_check
        note = (
            '有一份草稿在等你审，先处理草稿。' if action_id in drafted
            else '还在等这名玩家掷骰。' if action_id in awaiting_check
            else ''
        )
        private = action.get("visibility_scope") == VisibilityScope.INVESTIGATOR_PRIVATE.value
        tags = "".join(
            f'<span class="tag">{escape(label)}</span>'
            for label in (scene_title_by_actor.get(actor_id), "私下行动" if private else None) if label
        )
        choices.append(
            f"""
            <div class="declaration">
              <label class="checkbox-row">
                <input type="checkbox" name="{escape(PLAYER_TURN_RESOLUTION_FIELD_PREFIX + action_id, quote=True)}" value="true"{' disabled' if blocked else ''}{' checked' if len(ready) == 1 and not blocked else ''} />
                <span><strong>{escape(name)}</strong> {tags}
                  <span class="declaration-text">{escape(str(action.get('text') or ''))}</span>
                  {check_copy}{f'<span class="helper">{note}</span>' if note else ''}
                  {render_npc_conversation_action_reference(action)}</span>
              </label>
              {render_keeper_clue_review(action, narration_session)}
              {render_archived_clue_reference(action)}
              {private_citations.get(action_id, "")}
            </div>
            """
        )
    waiting = "、".join(
        str((participant_by_id.get(str(actor)) or {}).get("display_name") or actor)
        for actor in turn_status.get("waiting_actor_ids") or []
    )
    declarations = (
        '<fieldset class="declarations"><legend>玩家行动</legend>' + "".join(choices)
        + (f'<p class="helper">还没说话：{escape(waiting)}。可以等，也可以先处理已经说的。</p>' if waiting else "")
        + '<p class="helper">勾上的行动会随这段结果了结；没勾的留着。</p></fieldset>'
    ) if choices else (
        f'<p class="helper">{"正在等玩家行动" + ("：" + escape(waiting) if waiting else "") + "。" if active else "本局暂停中。"}'
        '你也可以先描述场景，或私下告诉某个人他注意到的事。</p>'
    )
    restricted = any(action.get("visibility_scope") != VisibilityScope.PUBLIC.value for action in pending_actions)
    default_public = not restricted
    recipients = [
        (str(person.get("actor_id")), str(person.get("display_name") or person.get("actor_id")))
        for person in participants if person.get("actor_id") and person.get("kind") != "keeper"
    ]
    path = f"/app/sessions/{escape(quote(session_id, safe=''), quote=True)}/keeper"
    drafting: list[str] = []
    if ready and active:
        if local_ai_ready:
            drafting.append(
                f'<button class="button-button ghost" type="submit" formaction="{path}/local-turn-draft" formnovalidate data-needs-one-declaration data-replaces-text>请本地 AI 起草</button>'
            )
        drafting.append(
            f'<button class="button-button ghost" type="submit" formaction="{path}/offline-turn-draft" formnovalidate data-needs-one-declaration>先存成草稿</button>'
        )
    side_effects = beat_outcome_fields + npc_outcome_fields + track_fields
    audience_consent = (
        '<label class="checkbox-row"><input type="checkbox" name="audience_expansion_confirmed" value="true" />'
        '有人没听到原话或不在场时：我同意让他们也知道这个结果</label>'
    )
    split_party = len(set(scene_title_by_actor.values())) > 1
    audience_check = audience_consent if restricted or split_party else ""
    if beat_outcome_fields.strip() and not audience_check:
        side_effects += audience_consent
    return f"""
      <section id="keeper-manual-narration" class="surface keeper-narration">
        <h2>{'处理玩家行动' if choices else '描述与叙述'}</h2>
        <form class="form-stack" method="post" action="{path}/narration">
          <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
          <input type="hidden" name="narration_confirmed" value="true" />
          {declarations}
          <label>{'结果是什么' if choices else '你要说什么'}
            <textarea name="narration_text" maxlength="2000" rows="5" placeholder="写调查员看到、听到、经历的事。" required></textarea>
          </label>
          <label>谁能看到
            <select name="visibility_scope" required>
              <option value="">请选择</option>
              <option value="public"{' selected' if default_public else ''}>全桌</option>
              <option value="investigator_private">只告诉一个人</option>
              <option value="shared_subset">告诉其中几个人</option>
              <option value="kp_only">只记给自己（不能了结玩家行动）</option>
            </select>
          </label>
          <label data-for-scope="investigator_private">告诉谁
            <select name="recipient_actor_id"><option value="">请选择</option>{''.join(f'<option value="{escape(actor_id, quote=True)}">{escape(name)}</option>' for actor_id, name in recipients)}</select>
          </label>
          <fieldset data-for-scope="shared_subset"><legend>告诉哪几位（2 人以上）</legend>
            {''.join(f'<label class="checkbox-row"><input type="checkbox" name="narration_recipient__{escape(actor_id, quote=True)}" value="true" />{escape(name)}</label>' for actor_id, name in recipients)}
          </fieldset>
          {audience_check}
          {f'<details><summary>同时更新剧情、人物或计数</summary>{side_effects}</details>' if side_effects.strip() else ''}
          <div class="toolbar">
            <button class="button-button" type="submit">发布这段叙述</button>
            {''.join(drafting)}
            <a class="button-link ghost" href="#keeper-check-requests">先要求检定</a>
          </div>
        </form>
      </section>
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
    handouts = snapshot.get("authored_clue_handouts") or {}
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
        "partially_understood": "知道一部分",
        "discovered": "有人发现了，还没告诉全桌",
        "private_to_actor": "只有个别玩家知道",
    }
    cards: list[str] = []
    for clue in revealable_clues:
        clue_id = str(clue.get("clue_id") or "")
        if not clue_id:
            continue
        title = str(clue.get("title") or clue_id)
        clue_text = str(clue.get("text") or "还没写内容。")
        status_value = str(clue.get("status") or "undiscovered")
        scene_titles = scene_titles_by_clue_id.get(clue_id) or []
        scene_copy = "、".join(dict.fromkeys(scene_titles)) or "没有指定场景"
        badges = [
            '<span class="tag success">在这里</span>' if clue_id in current_scene_clue_ids else "",
            "" if status_value == "undiscovered"
            else f'<span class="tag">{escape(status_labels.get(status_value, status_value))}</span>',
        ]
        if clue.get("core_clue_flag"):
            badges.append('<span class="tag warn">核心</span>')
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
                <summary>失败时怎么推进、还能从哪里找到</summary>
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
                <input type="hidden" name="reveal_confirmed" value="true" />
                <button class="button-button secondary" type="submit">公开给全桌</button>
              </form>
            """
        cards.append(
            render_keeper_entry(title, f"""
              <p>{escape(clue_text)}</p>
              {render_clue_handout(handouts.get(clue_id), keeper_preview=True)}
              {guidance}
              {controls}
            """, summary=scene_copy, tags="".join(badges), css="keeper-clue-reveal-card", data={"clue-id": clue_id})
        )
    cards_html = (
        "".join(cards)
        if cards
        else '<p class="empty">没有还没公开的线索了。</p>'
    )
    registration_controls = ""
    if session_status != SessionStatus.COMPLETED.value:
        preparation_scene_options = "".join(
            f'<option value="{escape(str(scene["scene_id"]), quote=True)}"'
            f'{" selected" if scene["scene_id"] == current_scene_id else ""}>'
            f'{escape(str(scene.get("title") or scene["scene_id"]))}'
            f'{" · 你正在主持的地点" if scene["scene_id"] == current_scene_id else ""}'
            f'{" · 还没公开" if not scene.get("revealed") else ""}</option>'
            for scene in scenario.get("scenes") or []
            if isinstance(scene, dict) and scene.get("scene_id")
        )
        registration_controls = f"""
          <details id="keeper-create-clue" class="web-shell-advanced">
            <summary>加一条剧本里没有的线索</summary>
            <p class="helper">地点不在列表里？<a href="#keeper-create-scene">先加一个地点</a>。</p>
            <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/clues">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
              <label>线索所在地点<select name="target_scene_id" required>{preparation_scene_options}</select></label>
              <label>线索标题<input name="title" maxlength="120" required /></label>
              <label>线索内容<textarea name="text" maxlength="600" rows="3" required></textarea></label>
              <label class="checkbox-row"><input type="checkbox" name="core_clue_flag" value="true" /> 这是核心线索（下面至少填一项，免得玩家卡住）</label>
              <label>还能怎么找到（每行一条，最多四条）<textarea name="alternate_paths" rows="3"></textarea></label>
              <label>检定失败也会知道的（可不填）<textarea name="fail_forward_text" maxlength="400" rows="2"></textarea></label>
              <input type="hidden" name="registration_confirmed" value="true" />
              <button class="button-button secondary" type="submit">加入</button>
            </form>
          </details>
        """
    correction_links = ''.join(
        f'<li><a href="{escape(clue_correction_href(session_id, str(clue["clue_id"])), quote=True)}">'
        f'{escape(str(clue.get("title") or clue["clue_id"]))} </a></li>'
        for clue in scenario.get("clues") or [] if clue.get("clue_id")
    )
    return f"""
      <article id="keeper-clue-reveal-control" class="list-card">
        <p class="helper">点开一条看全文。公开后全桌都看得到，剧情也可能往前走。</p>
        {registration_controls}
        <details><summary>改线索的文字</summary><p class="helper">已经公开的也能改，只有原来知道的人会看到新版本。</p><ul>{correction_links}</ul></details>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _clue_discovery_outcome_options(
    *,
    clue: dict[str, Any],
    check_succeeded: bool | None,
    source_scope: str = "public",
    original_group_available: bool = False,
    selected_recipients_available: bool = False,
) -> str:
    knows, sees = {
        "investigator_private": ("（原来只有他自己知道）", " · 只有他自己看得到"),
        "shared_subset": ("（原来只有这一组知道）", " · 只有这一组看得到"),
    }.get(source_scope, ("", " · 全桌看得到"))
    labels = {
        ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY: f"完整发现并公开给全桌{knows}",
        ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR: "全部查到，只有他自己知道",
        ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP: "全部查到，一起行动的人都知道",
        ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS: "完整发现，只给选中的人",
        ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD: f"部分信息，或失败时的出路{sees}",
        ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION: f"没有新发现（线索还在）{sees}",
    }
    outcomes = [
        ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY,
        ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR,
    ]
    if original_group_available:
        outcomes.append(ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP)
    if selected_recipients_available:
        outcomes.append(ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS)
    if clue.get("fail_forward_text") or clue.get("alternate_paths"):
        outcomes.append(ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD)
    if not (bool(clue.get("core_clue_flag")) and check_succeeded is False):
        outcomes.append(ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION)
    return '<option value="">请选择结果，以及谁能看到</option>' + "".join(
        f'<option value="{escape(outcome.value, quote=True)}"'
        f'>'
        f"{escape(labels[outcome])}</option>"
        for outcome in outcomes
    )


def _render_keeper_clue_discovery_resolution_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    push_check_workflow: dict[str, list[dict[str, Any]]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    handouts = snapshot.get("authored_clue_handouts") or {}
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

    cards: list[str] = []
    discovery_entries = [
        (pending_action_by_id.get(str((receipt.get("structured_action") or {}).get("source_player_action_id") or "")), receipt)
        for receipt in turn_status.get("rule_check_receipts") or []
        if isinstance(receipt, dict) and isinstance(receipt.get("structured_action"), dict)
    ]
    discovery_entries.extend(
        (pending_action_by_id[source_id], None)
        for source_id in turn_status.get("no_check_discovery_source_ids") or []
        if source_id in pending_action_by_id
    )
    for source_action, receipt in discovery_entries:
        structured = (receipt.get("structured_action") or {}) if receipt is not None else {}
        if receipt is not None and structured.get("check_kind") not in {
            "skill",
            "attribute",
            "combined_skill",
        }:
            continue
        source_action_id = str((source_action or {}).get("action_id") or "")
        if (
            source_action is None
            or source_action.get("visibility_scope") not in {"public", "shared_subset", "investigator_private"}
            or source_action_id in pending_draft_source_ids
        ):
            continue
        actor_id = str(source_action.get("actor_id") or "")
        actor_name = str(
            (participant_by_id.get(actor_id) or {}).get("display_name") or actor_id
        )
        actor_scene = (
            (snapshot.get("investigator_scenes") or {}).get(actor_id)
            or snapshot.get("current_scene")
            or {}
        )
        actor_scene_id = str(actor_scene.get("scene_id") or current_scene_id)
        actor_scene_clue_ids = {
            str(clue_id)
            for scene in scenario.get("scenes") or []
            if isinstance(scene, dict) and str(scene.get("scene_id") or "") == actor_scene_id
            for clue_id in scene.get("linked_clue_ids") or []
            if str(clue_id)
        }
        eligible_clues = sorted(
            (
                clue for clue in scenario.get("clues") or []
                if isinstance(clue, dict)
                and str(clue.get("clue_id") or "") in actor_scene_clue_ids
                and clue_discovery_available(
                    str(clue.get("status") or "undiscovered"),
                    actor_id=actor_id,
                    visibility_scope=clue.get("visibility_scope"),
                    visible_to=clue.get("visible_to") or [],
                )
            ),
            key=lambda clue: (
                not bool(clue.get("core_clue_flag")),
                str(clue.get("title") or clue.get("clue_id") or ""),
            ),
        )
        source_scope = str(source_action.get("visibility_scope") or "public")
        private_guidance = (
            '<p class="helper">这是私下的行动，结果只给本人。本人之后可以请你同意分享给队友。</p>'
            if source_action.get("visibility_scope") == "investigator_private" else ""
        )
        original_group_ids = list(dict.fromkeys(source_action.get("visible_to") or []))
        original_group_available = (
            source_action.get("visibility_scope") == "shared_subset"
            and len(original_group_ids) >= 2
            and actor_id in original_group_ids
            and all(member in participant_by_id for member in original_group_ids)
        )
        original_group_names = "、".join(
            str((participant_by_id.get(member) or {}).get("display_name") or member)
            for member in original_group_ids
        )
        group_guidance = (
            f'<p class="helper">一起行动的人：{escape(original_group_names)}。这些人都会得到这条线索。'
            '</p>'
            if original_group_available else ""
        )
        selected_recipients_available = len(participant_by_id) >= 2
        recipient_rows = "".join(
            '<label class="checkbox-line">'
            f'<input type="checkbox" name="discovery_recipient__{escape(member, quote=True)}" value="true"{" checked" if member == actor_id else ""} />'
            f'<span>{escape(str(person.get("display_name") or member))}'
            f'{"（行动的人，必选）" if member == actor_id else ""} · '
            f'{escape(str(((snapshot.get("investigator_scenes") or {}).get(member) or snapshot.get("current_scene") or {}).get("title") or "地点未记录"))}'
            '</span></label>'
            for member, person in participant_by_id.items()
        )
        recipient_controls = (
            f'<fieldset data-when="outcome={ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS.value}">'
            f'<legend>谁得到这条线索</legend>{recipient_rows}</fieldset>'
            if selected_recipients_available else ""
        )
        receipt_action_id = str(receipt.get("action_id") or "") if receipt is not None else ""
        base_receipt_action_id = str(
            structured.get("rule_check_receipt_action_id") or receipt_action_id
        )
        check_label = str(structured.get("check_label") or "检定")
        effective_total, effective_outcome = _effective_rule_check_display(structured)
        check_succeeded = bool(structured.get("success")) if receipt is not None else None
        if receipt is None:
            check_summary = "不用检定 · 主持人决定"
        elif structured.get("check_kind") == "combined_skill":
            mode_label = (
                "任一成功"
                if structured.get("resolution_mode")
                == CombinedSkillCheckResolutionMode.ANY_SUCCESS.value
                else "全部成功"
            )
            per_skill_summary = "；".join(
                f"{item.get('skill_name') or '技能'} {item.get('skill_value') or '—'}="
                f"{_roll_outcome_label(item.get('outcome'))}"
                for item in structured.get("skill_results") or []
                if isinstance(item, dict)
            )
            check_summary = (
                f"组合技能 · 一次掷骰 {effective_total} · {mode_label} · "
                f"{per_skill_summary or check_label}"
            )
        else:
            check_summary = (
                f"{check_label} {effective_total}/"
                f"{structured.get('target_value') or '—'} · "
                f"{_roll_outcome_label(effective_outcome)}{required_difficulty_copy(structured)}"
            )
        if base_receipt_action_id in open_push_receipt_ids:
            cards.append(
                f"""
                <article class="list-card keeper-clue-discovery-card">
                  <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag warn">等你处理的孤注一掷</span></div>
                  <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
                  <p class="helper">先处理完孤注一掷。</p>
                </article>
                """
            )
            continue

        target_forms: list[str] = []
        for clue in eligible_clues:
            clue_id = str(clue.get("clue_id") or "")
            clue_title = str(clue.get("title") or clue_id)
            clue_text = str(clue.get("text") or "还没写内容。")
            is_core = bool(clue.get("core_clue_flag"))
            fail_forward_text = str(clue.get("fail_forward_text") or "").strip()
            alternate_paths = [
                str(path).strip()
                for path in clue.get("alternate_paths") or []
                if str(path).strip()
            ]
            badges = (
                '<span class="tag warn">核心线索</span>'
                if is_core
                else '<span class="tag">可选线索</span>'
            )
            if is_core and check_succeeded is False:
                badges += '<span class="tag warn">掷失败了，也要给一点方向</span>'
            if clue.get("status") == "partially_understood":
                badges += '<span class="tag">有点眉目</span>'
            if clue.get("status") == "private_to_actor":
                badges += '<span class="tag">别人知道，他还不知道</span>'
            guidance_items = "".join(
                f"<li>{escape(path)}</li>" for path in alternate_paths[:4]
            )
            guidance = (
                f"""
                <details>
                  <summary>失败时怎么推进、还能从哪里找到</summary>
                  {f'<p>{escape(fail_forward_text)}</p>' if fail_forward_text else ''}
                  {f'<ul class="meta-list">{guidance_items}</ul>' if guidance_items else ''}
                </details>
                """
                if fail_forward_text or guidance_items
                else ""
            )
            no_check_controls = (
                '<p class="helper">不冒险、不考技能的调查可以直接给结果。</p>'
                '<label>为什么不用检定（可以不写）'
                '<input name="no_check_reason" maxlength="300" placeholder="例如：对方主动交出来的" /></label>'
                '<input type="hidden" name="no_check_required_confirmed" value="true" />'
                if receipt is None else ""
            )
            target_forms.append(
                f"""
                <details class="list-card"{" open" if len(eligible_clues) == 1 else ""}>
                <summary>{escape(clue_title)} {badges}</summary>
                <form class="form-stack keeper-clue-discovery-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/clues/{escape(clue_id, quote=True)}/discovery-resolution">
                  <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                  <input type="hidden" name="source_player_action_id" value="{escape(source_action_id, quote=True)}" />
                  <input type="hidden" name="rule_check_receipt_action_id" value="{escape(receipt_action_id, quote=True)}" />
                  <p>{escape(clue_text)}</p>
                  {render_clue_handout(handouts.get(clue_id), keeper_preview=True)}
                  {no_check_controls}
                  {guidance}
                  <label>给多少
                    <select name="outcome" required>{_clue_discovery_outcome_options(clue=clue, check_succeeded=check_succeeded, source_scope=source_scope, original_group_available=original_group_available, selected_recipients_available=selected_recipients_available)}</select>
                  </label>
                  {recipient_controls}
                  <label>他们看到了什么
                    <textarea name="result_narration" maxlength="600" rows="3" placeholder="完整发现会附上线索原文，这里可以留空。只给一部分时，写他看到、听到或拿到的。"></textarea>
                  </label>
                  <input type="hidden" name="audience_expansion_confirmed" value="true" />
                  <input type="hidden" name="resolution_confirmed" value="true" />
                  <button class="button-button" type="submit">给出线索</button>
                </form></details>
                """
            )
        target_html = (
            "".join(target_forms)
            if target_forms
            else '<p class="empty">这里没有这位调查员还不知道的线索了。直接写叙述就行。</p>'
        )
        adjudication_guidance = (
            "按调查方法决定查到多少，以后还能接着查。"
            if receipt is None else
            "这是核心线索，失败了也要给一点方向。"
        )
        cards.append(
            f"""
            <article class="list-card keeper-clue-discovery-card" data-source-action-id="{escape(source_action_id, quote=True)}">
              <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag">{'不用掷骰' if receipt is None else '已经掷过'}</span></div>
              <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
              <p class="meta-line">他在：{escape(str(actor_scene.get('title') or actor_scene_id))}</p>
              {private_guidance}
              {group_guidance}
              <div class="card-list">{target_html}</div>
            </article>
            """
        )

    if session_status not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        cards_html = '<p class="meta-line">现在不能处理调查结果。</p>'
    else:
        cards_html = "".join(cards) or (
            '<p class="empty">现在没有调查行动在等结果。</p>'
        )
    return f"""
      <article id="keeper-clue-discovery-resolution" class="list-card">
        <p class="helper">点开一条线索，决定给多少、给谁看。完整发现可能推进剧情或开放新地点。</p>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _npc_social_outcome_options(mode: NpcSocialCheckMode) -> str:
    labels = {
        NpcSocialOutcomeKind.NO_CHANGE: "态度不变，只记下反应",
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
            or source_action.get("visibility_scope") not in {"public", "shared_subset", "investigator_private"}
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
            f"{_roll_outcome_label(effective_outcome)}{required_difficulty_copy(structured)}"
        )
        actor_scene = (snapshot.get("investigator_scenes") or {}).get(actor_id) or snapshot.get("current_scene") or {}
        if str(actor_scene.get("scene_id") or "") != current_scene_id:
            cards.append(f"""
                <article class="list-card keeper-npc-social-card" data-source-action-id="{escape(source_action_id, quote=True)}">
                  <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag">另一组的互动</span></div>
                  <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
                  <p class="helper">这名调查员位于 {escape(str(actor_scene.get('title') or '未指定地点'))}。先换到那一组，再选人物。</p>
                  <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/scene-focus">
                    <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                    <input type="hidden" name="expected_state_version" value="{state_version}" />
                    <input type="hidden" name="actor_id" value="{escape(actor_id, quote=True)}" />
                    <button class="button-button secondary" type="submit" name="focus_confirmed" value="true">只看这名调查员</button>
                  </form>
                </article>
            """)
            continue
        if base_receipt_action_id in open_push_receipt_ids:
            cards.append(
                f"""
                <article class="list-card keeper-npc-social-card">
                  <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag warn">等你处理的孤注一掷</span></div>
                  <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
                  <p class="helper">先处理完孤注一掷。</p>
                </article>
                """
            )
            continue
        target_forms: list[str] = []
        for npc, runtime in eligible_npcs:
            npc_id = str(npc.get("npc_id") or "")
            if runtime.get("visibility_scope") == "shared_subset" and actor_id not in runtime.get("visible_to", []):
                continue
            if npc_id in {(structured.get("companion_result") or {}).get("npc_id"),
                          structured.get("initial_companion_id")}:
                continue
            npc_name = str(npc.get("name") or npc_id)
            general = str(runtime.get("stance") or npc.get("initial_attitude") or "neutral")
            personal = snapshot.get("personal_npc_attitudes", {}).get(npc_id, {}).get(actor_id)
            stance = personal or general
            history = f"之前对他：{escape(personal)}" if personal else "之前和对别人一样"
            if check_mode == NpcSocialCheckMode.INSIGHT:
                stance_control = (
                    f'<input type="hidden" name="stance" value="{escape(stance, quote=True)}" />'
                    f'<p class="helper">心理学只记录洞察；人物态度保持为 <strong>{escape(npc_attitude_text(stance))}</strong>。</p>'
                )
                mode_copy = "洞察"
            else:
                stance_control = f"""
                  <label>之后只对 {escape(actor_name)} 的态度
                    <input type="text" name="stance" value="{escape(npc_attitude_text(stance), quote=True)}" maxlength="120" required />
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
                  <input type="hidden" name="stance_scope" value="personal" />
                  <div class="list-head"><h5>目标：{escape(npc_name)}</h5><span class="tag">{escape(mode_copy)}</span></div>
                  <p class="helper">一般态度：{escape(general)} · {history}。个人态度只给当事人看，不改变一般态度。</p>
                  <label>结果
                    <select name="outcome" required>{_npc_social_outcome_options(check_mode)}</select>
                  </label>
                  {stance_control}
                  <label>人物的反应（在场的人看得到）
                    <textarea name="public_response" maxlength="600" rows="3" placeholder="只写人物此刻可见、可听的回应；不要写动机、秘密或私密标签。" required></textarea>
                  </label>
                  <input type="hidden" name="resolution_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">确认</button>
                </form>
                """
            )
        target_html = (
            "".join(target_forms)
            if target_forms
            else '<p class="empty">这里没有玩家认识的人物。</p>'
        )
        cards.append(
            f"""
            <article class="list-card keeper-npc-social-card" data-source-action-id="{escape(source_action_id, quote=True)}">
              <div class="list-head"><h4>{escape(actor_name)} · {escape(check_summary)}</h4><span class="tag">已经掷过</span></div>
              <p>{escape(_excerpt(source_action.get('text'), limit=220))}</p>
              <p class="helper">掷骰结果供你参考，对方怎么反应由你决定。</p>
              <div class="card-list">{target_html}</div>
            </article>
            """
        )

    if session_status not in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        cards_html = '<p class="meta-line">现在不能处理人物互动。</p>'
    else:
        cards_html = "".join(cards) or (
            '<p class="empty">现在没有社交行动在等结果。玩家做完取悦、话术、恐吓、说服或心理学检定后会出现在这里。</p>'
        )
    return f"""
      <article id="keeper-npc-social-resolution" class="list-card">
        <p>选一条玩家的行动和一个在场人物，决定对方怎么回应、态度变不变。</p>
        <p class="meta-line">取悦、话术、恐吓和说服可以争取合作；心理学只能看出端倪。</p>
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _render_keeper_location_state_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    location_states = snapshot.get("location_states") or {}
    history = [
        item
        for item in snapshot.get("campaign_world_memory_history") or []
        if isinstance(item, dict)
    ]
    latest_memory_by_scene: dict[str, tuple[str, dict[str, Any]]] = {}
    for campaign_memory in reversed(history):
        source_session_id = str(campaign_memory.get("source_session_id") or "")
        for memory in campaign_memory.get("location_memories") or []:
            if not isinstance(memory, dict):
                continue
            source_scene_id = str(memory.get("source_scene_id") or "")
            if source_scene_id and source_scene_id not in latest_memory_by_scene:
                latest_memory_by_scene[source_scene_id] = (
                    source_session_id,
                    memory,
                )

    cards: list[str] = []
    for scene in (snapshot.get("scenario") or {}).get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("scene_id") or "")
        if not scene_id:
            continue
        scene_title = str(scene.get("title") or scene_id)
        state = location_states.get(scene_id) or {}
        access_state = str(state.get("access_state") or LocationAccessState.UNKNOWN.value)
        keeper_condition = str(state.get("keeper_condition") or "")
        public_summary = str(state.get("public_summary") or "")
        known = bool(state.get("known_to_investigators"))
        can_publish = bool(
            scene.get("revealed")
            and str(scene.get("visibility_scope") or "public") == "public"
        )
        access_options = "".join(
            f'<option value="{escape(option.value, quote=True)}" '
            f'{"selected" if option.value == access_state else ""}>'
            f'{escape(_location_access_label(option.value))}</option>'
            for option in LocationAccessState
        )
        if known:
            known_control = """
              <input type="hidden" name="known_to_investigators" value="true" />
              <label class="checkbox-row"><input type="checkbox" checked disabled /> 玩家已经知道这个地点的状况</label>
            """
        elif can_publish:
            known_control = """
              <label class="checkbox-row"><input type="checkbox" name="known_to_investigators" value="true" /> 同时告诉玩家</label>
            """
        else:
            known_control = (
                '<p class="meta-line">玩家还不知道这个地点，状况先只记给你自己。</p>'
            )

        controls = '<p class="meta-line">开场之后、结束之前才能更新地点。</p>'
        if session_status in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
            controls = f"""
              <form class="form-stack keeper-location-state-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/locations/{escape(scene_id, quote=True)}/state">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <label>现在能进去吗
                  <select name="access_state" required>{access_options}</select>
                </label>
                <label>真实状况（只给主持人）
                  <textarea name="keeper_condition" maxlength="600" rows="3" placeholder="例如：后门上了锁，二楼有人守着。" required>{escape(keeper_condition)}</textarea>
                </label>
                {known_control}
                <label>玩家看到的说明（告诉玩家时必填）
                  <textarea name="public_summary" maxlength="400" rows="2" placeholder="只写他们看得见、听得到的。" {'required' if known else ''}>{escape(public_summary)}</textarea>
                </label>
                <input type="hidden" name="update_confirmed" value="true" />
                <button class="button-button secondary" type="submit">保存地点状况</button>
              </form>
            """

        adoption = ""
        archived = latest_memory_by_scene.get(scene_id)
        if not state and archived is not None:
            source_session_id, memory = archived
            memory_title = str(memory.get("title") or "")
            memory_condition = str(memory.get("keeper_condition") or "")
            memory_access = str(memory.get("access_state") or "")
            memory_known = bool(memory.get("known_to_investigators"))
            memory_public_summary = str(memory.get("public_summary") or "")
            structured = bool(memory_access and memory_condition)
            identity_matches = " ".join(memory_title.split()).casefold() == " ".join(
                scene_title.split()
            ).casefold()
            public_compatible = not memory_known or can_publish
            if (
                session_status in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}
                and structured
                and identity_matches
                and public_compatible
            ):
                public_fields = (
                    '<input type="hidden" name="known_to_investigators" value="true" />'
                    f'<input type="hidden" name="public_summary" value="{escape(memory_public_summary, quote=True)}" />'
                    if memory_known
                    else ""
                )
                adoption = f"""
                  <div class="notice-panel warn keeper-location-memory-adoption">
                    <strong>上一场结束时</strong>
                    <p>{escape(_location_access_label(memory_access))} · {escape(memory_condition)}</p>
                    <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/locations/{escape(scene_id, quote=True)}/state">
                      <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                      <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                      <input type="hidden" name="access_state" value="{escape(memory_access, quote=True)}" />
                      <input type="hidden" name="keeper_condition" value="{escape(memory_condition, quote=True)}" />
                      {public_fields}
                      <input type="hidden" name="campaign_memory_source_session_id" value="{escape(source_session_id, quote=True)}" />
                      <input type="hidden" name="update_confirmed" value="true" />
                      <input type="hidden" name="campaign_reentry_confirmed" value="true" />
                      <button class="button-button secondary" type="submit">沿用</button>
                    </form>
                  </div>
                """
            elif not structured:
                adoption = '<p class="meta-line">上一场只留下到访记录，请重新写一下现在的状况。</p>'

        cards.append(
            render_keeper_entry(
                scene_title, adoption + controls, css="keeper-location-state-card", data={"scene-id": scene_id},
                summary=_excerpt(keeper_condition, limit=60) if state else "还没记过",
                tags=(f'<span class="tag">{escape(_location_access_label(access_state))}</span>' if state else "")
                + ('<span class="tag success">玩家知道</span>' if known else ""),
                expanded=bool(adoption),
            )
        )
    return f"""
      <article id="keeper-location-state-control" class="list-card">
        <p>这里现在能不能进、是不是变了样。会带进下一场。</p>
        <div class="card-list">{''.join(cards) or '<p class="empty">这个剧本没有地点。</p>'}</div>
      </article>
    """


def _render_keeper_npc_state_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    registration_values: Mapping[str, str] | None = None,
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    scenario = snapshot.get("scenario") or {}
    current_scene = snapshot.get("current_scene") or {}
    current_scene_id = str(current_scene.get("scene_id") or "")
    canonical = snapshot.get("canonical_state") or {}
    runtime_by_id = canonical.get("npc_runtime") or {}
    participant_names = {
        str(participant.get("actor_id") or ""): str(
            participant.get("display_name") or participant.get("actor_id") or ""
        )
        for participant in snapshot.get("participants") or []
        if isinstance(participant, dict)
    }
    cards: list[str] = []
    for npc in scenario.get("npcs") or []:
        if not isinstance(npc, dict):
            continue
        npc_id = str(npc.get("npc_id") or "")
        if not npc_id:
            continue
        name = str(npc.get("name") or npc_id)
        role = str(npc.get("role") or "身份还没标注")
        runtime = runtime_by_id.get(npc_id) or {}
        stance = str(
            runtime.get("stance")
            or npc.get("initial_attitude")
            or "neutral"
        )
        known = bool(runtime.get("known_to_investigators"))
        locally_known = known and runtime.get("visibility_scope") == "shared_subset"
        known_to = (
            [
                participant_names.get(str(actor_id), str(actor_id))
                for actor_id in runtime.get("visible_to") or []
            ]
            if locally_known else []
        )
        present = bool(runtime.get("present_in_scene")) and (
            not runtime.get("active_scene_id")
            or str(runtime.get("active_scene_id")) == current_scene_id
        )
        if locally_known:
            visibility_badge = f'<span class="tag warn">{len(known_to)} 名玩家认识</span>'
        elif known:
            visibility_badge = '<span class="tag success">玩家认识</span>'
        else:
            visibility_badge = ""
        presence_badge = '<span class="tag success">在场</span>' if present else ""
        registered_scene = next(
            (scene for scene in scenario.get("scenes") or []
             if isinstance(scene, dict) and scene.get("scene_id") == runtime.get("active_scene_id")),
            None,
        )
        location_copy = (
            f'<p class="meta-line">在场地点：{escape(str(registered_scene.get("title") or registered_scene["scene_id"]))}</p>'
            if runtime.get("present_in_scene") and registered_scene else ""
        )
        if session_status not in {
            SessionStatus.ACTIVE.value,
            SessionStatus.PAUSED.value,
        }:
            controls = '<p class="meta-line">开场之后、结束之前才能更新人物。</p>'
        else:
            known_control = (
                """
                <input type="hidden" name="known_to_investigators" value="true" />
                <label class="checkbox-row"><input type="checkbox" checked disabled /> 玩家已经认识这个人</label>
                """
                if known
                else """
                <label class="checkbox-row"><input type="checkbox" name="known_to_investigators" value="true" /> 介绍给玩家</label>
                """
            )
            controls = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id, quote=True)}/state">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <label>现在的态度
                  <input type="text" name="stance" value="{escape(npc_attitude_text(stance), quote=True)}" maxlength="120" required />
                </label>
                {known_control}
                <label class="checkbox-row"><input type="checkbox" name="present_in_current_scene" value="true" {'checked' if present else ''} /> 现在就在这里</label>
                <label>玩家看到的说明（玩家认识他时必填）
                  <textarea name="public_note" maxlength="300" rows="2" placeholder="只写看得见的神态、言行，不写动机。" {'required' if known else ''}></textarea>
                </label>
                <input type="hidden" name="update_confirmed" value="true" />
                <button class="button-button secondary" type="submit">保存</button>
              </form>
            """
        if (session_status in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}
                and runtime.get("present_in_scene") and not present):
            controls = f"""
              <form class="form-stack keeper-npc-attitude" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id, quote=True)}/attitude">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{state_version}" />
                <p class="helper">这个人在别的地点，这里只改态度。</p>
                <label>对玩家的态度<input name="stance" value="{escape(npc_attitude_text(stance), quote=True)}" maxlength="120" required /></label>
                <label>为什么变了（只给主持人）<textarea name="reason" maxlength="300" rows="2" required></textarea></label>
                <label>旁边的人看到什么（有认识他的玩家在场时必填）<textarea name="public_note" maxlength="300" rows="2"></textarea></label>
                                <label class="checkbox-row"><input type="checkbox" name="witness_note_confirmed" value="true" /> 把这段说明发给在场的玩家</label>
                <input type="hidden" name="adjustment_confirmed" value="true" />
                <button class="button-button secondary" type="submit">保存态度</button>
              </form>
            """
        relocation_controls = ""
        if session_status != SessionStatus.COMPLETED.value:
            relocation_options = "".join(
                f'<option value="{escape(str(scene["scene_id"]), quote=True)}"'
                f'{" selected" if scene["scene_id"] == runtime.get("active_scene_id") else ""}>'
                f'{escape(str(scene.get("title") or scene["scene_id"]))}'
                f'{" · 还没公开" if not scene.get("revealed") else ""}</option>'
                for scene in scenario.get("scenes") or []
                if isinstance(scene, dict) and scene.get("scene_id")
            )
            witness_disabled = ' disabled' if session_status == SessionStatus.PLANNED.value else ''
            relocation_controls = f"""
              <details class="web-shell-advanced keeper-npc-relocation">
                <summary>让他去别的地方</summary>
                {escape(snapshot.get("departure_warnings", {}).get(npc_id, ""))}
                <p class="helper">只移动这个人物。没看见的调查员仍以为他在原处。</p>
                <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id, quote=True)}/location">
                  <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{state_version}" />
                  <label>去哪里<select name="target_scene_id" required>{relocation_options}</select></label>
                  <label>为什么（只给主持人）<textarea name="reason" maxlength="300" rows="2" required></textarea></label>
                  <label>离开时别人看到什么（可不填）<textarea name="departure_note" maxlength="300" rows="2"{witness_disabled}></textarea></label>
                  <label>到达时别人看到什么（可不填）<textarea name="arrival_note" maxlength="300" rows="2"{witness_disabled}></textarea></label>
                                    <label class="checkbox-row"><input type="checkbox" name="witness_notes_confirmed" value="true"{witness_disabled} /> 把上面的说明发给在场、认识他的玩家</label>
                  <input type="hidden" name="relocation_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">移动</button>
                </form>
              </details>
            """
        cards.append(
            render_keeper_entry(name, f"""
              {snapshot.get("personal_attitude_controls", {}).get(npc_id, "")}
              {location_copy}
              {f'<p class="meta-line">认识这个人的有：{escape("、".join(known_to))}。</p>' if locally_known else ''}
              {controls}
              {relocation_controls}
              <a class="button-link ghost" href="{escape(npc_profile_href(session_id, npc_id), quote=True)}">{'修正战斗资料' if npc.get('combat_profile') else '补齐战斗资料'}</a>
            """, summary=f"{role} · {npc_attitude_text(stance)}", tags=visibility_badge + presence_badge,
                css="keeper-npc-state-card", data={"npc-id": npc_id}, anchor=f"keeper-npc-card-{npc_id}",
                expanded=bool(snapshot.get("personal_attitude_controls", {}).get(npc_id)))
        )
    cards_html = "".join(cards) or '<p class="empty">这个剧本没有人物。</p>'
    registration_controls = render_npc_registration(session_id, snapshot, registration_values)
    return f"""
      <article id="keeper-npc-state-control" class="list-card">
        <p class="helper">队伍分开时，只有现在的地点的玩家会看到他登场。介绍过的人不能再藏回去，要撤回只能读档。</p>
        {registration_controls}
        <div class="card-list">{cards_html}</div>
      </article>
    """


def _render_keeper_character_state_adjustment_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_status = str(snapshot.get("status") or "")
    character_states = snapshot.get("character_states") or {}
    cards: list[str] = []
    for actor_id, participant in participant_by_id.items():
        if str(participant.get("kind") or "") != "human":
            continue
        state = character_states.get(actor_id) or {}
        character = participant.get("character") or {}
        attributes = character.get("attributes") or {}
        max_hit_points = int(
            character.get("max_hit_points")
            or (int(attributes.get("constitution") or 0) + int(attributes.get("size") or 0))
            // 10
            or 1
        )
        max_magic_points = int(
            character.get("max_magic_points")
            or int(attributes.get("power") or 0) // 5
            or 1
        )
        maximum_sanity = max(
            0,
            99
            - cthulhu_mythos_skill_value(
                {
                    str(name): int(value)
                    for name, value in (character.get("skills") or {}).items()
                }
            ),
        )
        current_hit_points = int(
            state.get("current_hit_points")
            if state.get("current_hit_points") is not None
            else max_hit_points
        )
        current_magic_points = int(
            state.get("current_magic_points")
            if state.get("current_magic_points") is not None
            else max_magic_points
        )
        current_sanity = int(
            state.get("current_sanity")
            if state.get("current_sanity") is not None
            else int(attributes.get("power") or 0)
        )
        current_luck = int(state.get("current_luck") or 0)
        status_effects = [
            str(value)
            for value in state.get("status_effects") or []
            if str(value).strip()
        ]
        temporary_conditions = [
            str(value)
            for value in state.get("temporary_conditions") or []
            if str(value).strip()
        ]
        state_labels = [
            *[f"常驻：{value}" for value in status_effects],
            *[f"临时：{value}" for value in temporary_conditions],
        ]
        state_copy = " · ".join(state_labels)
        wound_workflow_active = any(
            bool(state.get(field_name))
            for field_name in (
                "heavy_wound_active",
                "is_unconscious",
                "is_dying",
                "is_stable",
                "rescue_window_open",
                "death_confirmed",
            )
        )
        workflow_note = (
            '<p class="notice warn">伤势还没处理完，生命不能直接改。请用「伤势与治疗」。</p>'
            if wound_workflow_active
            else ""
        )
        if session_status not in {
            SessionStatus.ACTIVE.value,
            SessionStatus.PAUSED.value,
        }:
            controls = '<p class="meta-line">开场之后、结束之前才能改人物数值。</p>'
        else:
            controls = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/investigators/{escape(actor_id, quote=True)}/character-state">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <div class="form-grid compact-form-grid">
                  <label>生命（上限 {escape(str(max_hit_points))}）
                    <input type="number" name="target_hit_points" value="{escape(str(current_hit_points), quote=True)}" min="0" max="{escape(str(max_hit_points), quote=True)}" required />
                  </label>
                  <label>理智（上限 {escape(str(maximum_sanity))}）
                    <input type="number" name="target_sanity" value="{escape(str(current_sanity), quote=True)}" min="0" max="{escape(str(maximum_sanity), quote=True)}" required />
                  </label>
                  <label>魔法（上限 {escape(str(max_magic_points))}）
                    <input type="number" name="target_magic_points" value="{escape(str(current_magic_points), quote=True)}" min="0" max="{escape(str(max_magic_points), quote=True)}" required />
                  </label>
                  <label>幸运（0–99）
                    <input type="number" name="target_luck" value="{escape(str(current_luck), quote=True)}" min="0" max="99" required />
                  </label>
                </div>
                <div class="form-grid compact-form-grid">
                  <label>添加常驻状态（可选）
                    <input type="text" name="add_status_effect" maxlength="120" placeholder="例如：脚踝扭伤" />
                  </label>
                  <label>移除常驻状态（可选）
                    <input type="text" name="remove_status_effect" maxlength="120" placeholder="填写现有状态的完整名称" />
                  </label>
                  <label>添加临时状态（可选）
                    <input type="text" name="add_temporary_condition" maxlength="120" placeholder="例如：被雨水浸透" />
                  </label>
                  <label>移除临时状态（可选）
                    <input type="text" name="remove_temporary_condition" maxlength="120" placeholder="填写现有状态的完整名称" />
                  </label>
                </div>
                <label>为什么改（这位玩家看得到）
                  <textarea name="reason" minlength="5" maxlength="300" rows="2" required placeholder="例如：录入人物卡时生命少记了 1 点；按刚才说好的改。"></textarea>
                </label>
                <input type="hidden" name="adjustment_confirmed" value="true" />
                <button class="button-button secondary" type="submit">保存</button>
              </form>
            """
        cards.append(
            render_keeper_entry(str(participant.get("display_name") or actor_id), f"""
              {f'<p class="meta-line">{escape(state_copy)}</p>' if state_labels else ''}
              {workflow_note}
              {controls}
              <p><a href="{escape(investigator_href(session_id, actor_id), quote=True)}/character-card">打印人物卡</a> ·
              <a href="{escape(background_href(session_id, actor_id), quote=True)}">改人物背景</a></p>
            """, css="keeper-character-state-card", data={"actor-id": actor_id},
                summary=f"生命 {current_hit_points}/{max_hit_points} · 理智 {current_sanity}/{maximum_sanity}"
                        f" · 魔法 {current_magic_points}/{max_magic_points} · 幸运 {current_luck}")
        )
    cards_html = "".join(cards) or '<p class="empty">本局没有可修正的玩家。</p>'
    return f"""
      <article id="keeper-character-state-adjustment" class="list-card keeper-character-state-control">
        <p class="helper">只有你和本人看得到。有伤害或理智检定没处理完时，那项数值不能改。</p>
        <div class="card-list keeper-character-state-grid">{cards_html}</div>
      </article>
    """


def _render_keeper_inventory_adjustment_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    participant_by_id: dict[str, dict[str, Any]],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_completed = (
        str(snapshot.get("status") or "") == SessionStatus.COMPLETED.value
    )
    character_states = snapshot.get("character_states") or {}
    current_scene = snapshot.get("current_scene") or {}
    placements = snapshot.get("investigator_scenes") or {}
    human_participants = [
        (actor_id, participant)
        for actor_id, participant in participant_by_id.items()
        if str(participant.get("kind") or "") == "human"
    ]
    cards: list[str] = []
    for actor_id, participant in human_participants:
        display_name = str(participant.get("display_name") or actor_id)
        actor_scene = placements.get(actor_id) or current_scene
        actor_scene_id = str(actor_scene.get("scene_id") or "")
        actor_scene_title = str(actor_scene.get("title") or "未指定地点")
        state = character_states.get(actor_id) or {}
        inventory = [
            str(item)
            for item in state.get("inventory") or []
            if str(item).strip()
        ]
        inventory_html = "".join(
            f"<li>{escape(item)}</li>" for item in inventory
        )
        destination_options: list[str] = []
        for other_actor_id, other in human_participants:
            if other_actor_id == actor_id:
                continue
            other_scene = placements.get(other_actor_id) or current_scene
            same_scene = actor_scene_id == str(other_scene.get("scene_id") or "")
            other_name = str(other.get("display_name") or other_actor_id)
            location_note = "" if same_scene else " · 异地，需先汇合"
            destination_options.append(
                f'<option value="{escape(other_actor_id, quote=True)}"'
                f'{"" if same_scene else " disabled"}>'
                f"{escape(other_name + location_note)}</option>"
            )
        if session_completed:
            controls = '<p class="meta-line">本局已结束。</p>'
        else:
            controls = f"""
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/investigators/{escape(actor_id, quote=True)}/inventory">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <div class="form-grid compact-form-grid">
                  <label>怎么变
                    <select name="operation" required>
                      <option value="add">拿到</option>
                      <option value="remove">用掉或丢掉</option>
                      <option value="transfer">交给别人</option>
                    </select>
                  </label>
                  <label>物品名称
                    <input type="text" name="item_name" maxlength="120" required placeholder="例如：便携相机（胶卷 2 卷）" />
                  </label>
                  <label>交给谁（交给别人时选）
                    <select name="destination_actor_id">
                      <option value="">不适用</option>
                      {''.join(destination_options)}
                    </select>
                  </label>
                </div>
                <label>怎么回事（当事玩家看得到）
                  <textarea name="reason" minlength="5" maxlength="300" rows="2" required placeholder="例如：在码头储物柜拾取；使用后消耗；当面交给同伴保管。"></textarea>
                </label>
                <input type="hidden" name="adjustment_confirmed" value="true" />
                <button class="button-button secondary" type="submit">保存</button>
              </form>
            """
        cards.append(
            render_keeper_entry(display_name, f"""
              {f'<ul class="meta-list keeper-inventory-list">{inventory_html}</ul>' if inventory else ''}
              {controls}
            """, css="keeper-inventory-card", data={"actor-id": actor_id},
                summary=f"{actor_scene_title} · " + (f"{len(inventory)} 件物品" if inventory else "没有随身物品"))
        )
    cards_html = "".join(cards) or '<p class="empty">本局没有玩家。</p>'
    return f"""
      <article id="keeper-inventory-adjustment" class="list-card keeper-inventory-control">
        <p class="helper">同样的东西有好几件，请在名称里写明数量。两人在同一地点才能转交。</p>
        <div class="card-list keeper-inventory-grid">{cards_html}</div>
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
            clock_copy = " · 按剧情时间算" if recovery.get("world_clock_bound") else ""
            latest_html = (
                '<p class="meta-line">最近自然恢复：'
                f'{escape(str(recovery.get("elapsed_hours") or "—"))} 小时 · '
                f'魔法 +{escape(str(recovery.get("mp_recovered") or 0))} · '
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
            recovery_form = f'<p class="meta-line">{escape(recovery_blocked_reason)}</p>'
        elif emergency_state:
            recovery_form = '<p class="meta-line">请先处理急救和危急的伤势。</p>'
        elif current_mp >= natural_max:
            recovery_form = (
                '<p class="meta-line">魔法值是满的。</p>'
            )
        elif clock_configured and available_hours < 1:
            recovery_form = (
                '<p class="meta-line">还没过满一小时，先让剧情时间往前走。</p>'
            )
        else:
            clock_field = (
                '<input type="hidden" name="use_world_clock" value="true" />'
                if clock_configured
                else '<input type="hidden" name="use_world_clock" value="false" />'
            )
            max_hours = available_hours if clock_configured else 168
            interval_copy = (
                f"时钟中有 {available_hours} 小时可以算进恢复"
                if clock_configured
                else "没有设剧情时间，请自己填过了多久"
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
                <input type="hidden" name="elapsed_interval_confirmed" value="true" />
                <button class="button-button secondary" type="submit">记录魔法自然恢复</button>
              </form>
            """
        rows.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(actor_name)}</h3>
                <span class="tag">{escape(str(current_mp))} / {escape(str(natural_max))} 魔法</span>
              </div>
              <p class="meta-line">意志 {escape(str(power))}，每小时恢复 {escape(str(recovery_rate))} 点魔法</p>
              {latest_html}
              {recovery_form}
            </article>
            """
        )
    return "".join(rows) if rows else '<p class="empty">还没有调查员。</p>'


def _render_review_decision_feedback_panel(action_result: dict[str, Any] | None) -> str:
    if (action_result or {}).get("kind") != "draft_review":
        return ""
    payload = action_result.get("payload") or {}
    decision = str(action_result.get("decision") or "")
    tone, title, detail = {
        "approve": ("success", "草稿已经发出去了", "能看到的人都看到了。"),
        "edit": ("success", "改过的文字已经发出去了", "能看到的人都看到了。"),
        "reject": ("warn", "草稿已退回", "没有发给任何人，玩家的行动还在等你处理。"),
        "regenerate": ("warn", "已换成新的草稿", "看过之后再采用。"),
    }.get(decision, ("warn", "请审阅草稿", ""))
    notes = str(action_result.get("editor_notes") or "").strip()
    final_text = str(payload.get("final_text") or "") if payload.get("historical_receipt") else ""
    return (
        f'<section id="review-decision-feedback" class="notice-panel review-decision-feedback {tone}" role="status">'
        f"<h2>{escape(title)}</h2><p>{escape(detail)}</p>"
        + (f'<p class="preserve-lines" data-review-receipt-final>{escape(final_text)}</p>' if final_text else "")
        + (f'<p class="helper">你的备注：{escape(notes)}</p>' if notes else "")
        + "</section>"
    )


def _render_confirmed_ending(
    snapshot: dict[str, Any], resolution: dict[str, Any], *, allow_personal_epilogues: bool,
) -> str:
    follow_up = str(resolution.get("public_follow_up_hook") or "").strip()
    routes = resolution.get("satisfied_outcome_route_numbers") or []
    outcome_titles = {
        beat["beat_id"]: str(beat.get("title") or "")
        for beat in (snapshot.get("scenario") or {}).get("beats") or []
        if isinstance(beat, dict) and isinstance(beat.get("beat_id"), str)
    }
    excluded = "、".join(
        title for code in resolution.get("eligibility_blockers") or []
        if isinstance(code, str) and code.startswith(EXCLUDED_OUTCOME_BLOCKER_PREFIX)
        if (title := outcome_titles.get(code.removeprefix(EXCLUDED_OUTCOME_BLOCKER_PREFIX)))
    )
    reason = str(resolution.get("override_reason") or "").strip()
    private = [
        f"走通的路径：{'、'.join(map(str, routes))}" if routes else "",
        f"原本排除这个结局的结果：{excluded}" if excluded else "",
        f"为什么仍选这个结局：{reason}" if reason else "",
    ]
    notes = "".join(f"<li>{escape(line)}</li>" for line in private if line)
    guidance = (
        "下一场已经建好，这一场只能回看。成长请到下一场处理。"
        if snapshot.get("follow_up_sessions") or snapshot.get("follow_up_unavailable")
        else "要给调查员做成长，请打开「时间」里的「幕间成长」。"
    )
    epilogues = render_saved_personal_epilogues(
        resolution.get("personal_epilogues"), human_ending_recipients(snapshot),
    ) if allow_personal_epilogues else ""
    return f"""
      <article id="keeper-scenario-resolution" class="surface">
        <h2>本局结局：{escape(str(resolution.get('conclusion_title') or '已收束'))}</h2>
        <p class="preserve-lines">{escape(str(resolution.get('public_epilogue') or ''))}</p>
        {f'<p><strong>之后：</strong>{escape(follow_up)}</p>' if follow_up else ''}
        {f'<h3>只有主持人看得到</h3><ul class="meta-list">{notes}</ul>' if notes else ''}
        {epilogues}
        <p class="helper">{guidance}</p>
      </article>
    """


def _ending_missing_labels(session: SessionState, conclusion: Any, assessment: Any) -> list[str]:
    """What still stands between the table and this ending, in the Keeper's words."""
    beats = {beat.beat_id: beat.title for beat in session.scenario.beats}
    clues = {clue.clue_id: clue for clue in session.scenario.clues}
    plans = {plan.plan_id: plan.title for plan in session.scenario.timed_plot}
    entries = {entry.plan_id: entry for entry in session.timed_plot}
    clock = session.canonical_state.world_time_state if session.canonical_state else None

    def title(beat_id: str) -> str:
        return beats.get(beat_id, beat_id)

    labels = [
        f"剧情还没走到：{title(beat_id)}" for beat_id in assessment.missing_completed_beat_ids
        if beat_id not in assessment.missing_keeper_confirmed_beat_ids
    ]
    for clue_id in assessment.missing_discovered_clue_ids:
        clue = clues.get(clue_id)
        partial = clue is not None and clue.status == ClueProgressState.PARTIALLY_UNDERSTOOD
        labels.append(("只看懂了一部分：" if partial else "还没拿到线索：") + (clue.title if clue else clue_id))
    labels += [f"等你确认结果：{title(beat_id)}" for beat_id in assessment.missing_keeper_confirmed_beat_ids]
    labels += [
        f"定时事件「{plans[plan_id]}」：{missing_timed_plot_reason(entries.get(plan_id), clock)}"
        for plan_id in assessment.missing_narrated_timed_plot_ids
    ]
    labels += [
        f"路径 {index} 还缺：" + "、".join(title(beat_id) for beat_id in route)
        for index, route in enumerate(assessment.missing_alternative_outcome_routes, 1)
    ]
    labels += [f"和已经发生的结果冲突：{title(beat_id)}" for beat_id in assessment.confirmed_excluded_outcome_ids]
    if not assessment.clock_outcome_allowed:
        labels.append(
            "这个结局要求救援迟到，目前没有这样的结果" if conclusion.required_clock_outcome == "late"
            else "这个结局要看救援赶没赶上，请先确认"
        )
    if not assessment.current_scene_allowed:
        labels.append("现在的地点对不上")
    return labels


def _ending_readiness(assessment: Any) -> tuple[str, str]:
    if assessment.eligible:
        return "条件都满足", "success"
    if assessment.missing_simultaneous_outcomes:
        return "要分头同时揭晓", "warn"
    if assessment.missing_scene_player_consensus:
        return "在场的人还没说好", "warn"
    if assessment.missing_required_player_consensus:
        return "全队还没说好", "warn"
    if assessment.incomplete_fronts:
        return "分头的战果没齐", "warn"
    return "条件不全", "warn"


def _render_simultaneous_ending_note(session: SessionState, conclusion: Any, assessment: Any) -> str:
    keys = conclusion.simultaneous_beat_ids
    if not keys:
        return ""
    beats = {beat.beat_id: beat.title for beat in session.scenario.beats}
    if not assessment.missing_simultaneous_outcomes:
        tip = "已同时揭晓。"
    elif set(keys).intersection(session.progress_state.completed_beats):
        tip = "有的结果已经单独公布，不能再算成同时揭晓。请选别的结局。"
    elif sum(person.kind == ParticipantKind.HUMAN for person in session.participants) < len(keys):
        tip = f"需要至少 {len(keys)} 名玩家守在不同地点，这桌人数不够，请选别的结局。"
    else:
        href = f"/app/sessions/{escape(quote(session.session_id, safe=''))}/keeper/simultaneous-narration"
        tip = f'需要至少 {len(keys)} 名玩家守在不同地点。各组都说好之后，用<a href="{href}">分队同时揭晓</a>。'
    return f"<p><strong>{escape(' ＋ '.join(beats.get(key, key) for key in keys))}</strong>：{tip}</p>"


def _render_ending_option(
    session: SessionState, conclusion: Any, assessment: Any, *, investigators: Any,
    recommended: bool, disabled: bool, allow_personal_epilogues: bool,
) -> str:
    sid = escape(quote(session.session_id, safe=""), quote=True)
    label, tone = _ending_readiness(assessment)
    missing = "".join(f"<li>{escape(text)}</li>" for text in _ending_missing_labels(session, conclusion, assessment))
    links = ""
    if assessment.missing_narrated_timed_plot_ids:
        links += '<a class="button-link ghost" href="#keeper-timed-plot">去处理定时事件</a>'
    separate = set(assessment.missing_keeper_confirmed_beat_ids).difference(conclusion.simultaneous_beat_ids)
    if separate or assessment.missing_alternative_outcome_routes:
        links += '<a class="button-link ghost" href="#keeper-manual-narration">去记录剧情结果</a>'
    blocked = bool(
        assessment.missing_required_player_consensus or assessment.incomplete_fronts
        or assessment.missing_simultaneous_outcomes
    )
    exception = ""
    if assessment.missing_required_player_consensus and not assessment.missing_simultaneous_outcomes:
        exception = '<p class="helper">这个结局要玩家自己同意，主持人不能代答。可以继续玩，或选别的结局。</p>'
    elif assessment.incomplete_fronts:
        exception = '<p class="helper">不能替分头行动的人填战果。先把他们的部分玩完，或选别的结局。</p>'
    elif not assessment.eligible and not assessment.missing_simultaneous_outcomes:
        exception = """
          <label>条件不全，为什么仍选这个结局（只有主持人看得到）
            <textarea name="override_reason" rows="2" maxlength="600" required></textarea></label>
          <label class="checkbox-row"><input type="checkbox" name="override_confirmed" value="true" required />
            我知道条件不全，就这样收尾。</label>
        """
    if allow_personal_epilogues:
        personal = render_personal_epilogue_fields(
            investigators, keeper_afterword_suggestions(session, conclusion) if assessment.eligible else {},
        )
    else:
        personal = (
            '<p class="helper">这个团建得比较早，只能写公开尾声。想写个人尾声，先'
            f'<a href="/app/sessions/{sid}/access">建一份带玩家密码的备份</a>。</p>'
        )
    notes = "".join(f"<li>{escape(note)}</li>" for note in conclusion.keeper_notes)
    route_numbers = "、".join(map(str, assessment.satisfied_outcome_route_numbers))
    return f"""
      <details class="keeper-tool"{' open' if recommended else ''}>
        <summary><strong>{escape(conclusion.title)}</strong><span class="tag {tone}">{label}</span>
          {'<span class="helper">剧本推荐</span>' if recommended and conclusion.recommendation_priority else ''}</summary>
        <div class="keeper-tool-body">
          <form class="form-stack" method="post" action="/app/sessions/{sid}/keeper/scenario-resolution">
            <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{session.state_version}" />
            <input type="hidden" name="conclusion_id" value="{escape(conclusion.conclusion_id, quote=True)}" />
            {_render_simultaneous_ending_note(session, conclusion, assessment)}
            {f'<ul class="meta-list">{missing}</ul>' if missing else ''}
            {render_joint_progress(session, assessment.joint_progress)}
            {f'<p>走通的路径：{route_numbers}</p>' if route_numbers else ''}
            {f'<div class="toolbar">{links}</div>' if links else ''}
            {f'<details><summary>剧本备注（只给主持人）</summary><ul class="meta-list">{notes}</ul></details>' if notes else ''}
            <label>念给大家听的尾声
              <textarea name="public_epilogue" rows="5" maxlength="1200" required>{escape(conclusion.public_epilogue)}</textarea></label>
            {personal}
            <details><summary>写一句主持人备注</summary>
              <label>备注（只有主持人看得到）<textarea name="keeper_note" rows="2" maxlength="1200"></textarea></label></details>
            {exception}
            <label class="checkbox-row"><input type="checkbox" name="resolution_confirmed" value="true" required />
              就用这个结局，结束本局。</label>
            <button class="button-button danger" type="submit"{' disabled' if disabled or blocked else ''}>就用这个结局，结束本局</button>
          </form>
        </div>
      </details>
    """


def _render_keeper_scenario_resolution_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    allow_personal_epilogues: bool,
) -> str:
    if not (snapshot.get("scenario") or {}).get("conclusions"):
        return ""
    resolution = snapshot.get("scenario_resolution")
    if isinstance(resolution, dict):
        return _render_confirmed_ending(
            snapshot, resolution, allow_personal_epilogues=allow_personal_epilogues,
        )
    try:
        session = SessionState.model_validate(snapshot)
    except ValidationError:
        return """
          <article id="keeper-scenario-resolution" class="surface"><h2>本局结局</h2>
            <p>这局的数据有问题，暂时不能结束。请先从存档恢复。</p></article>
        """
    blockers = "".join(
        f"<li>{escape(blocker_label(code))}</li>"
        for code in collect_scenario_resolution_runtime_blockers(session)
    )
    clock_notice = render_clock_plan_completion_notice(snapshot)
    disabled = bool(blockers or clock_notice)
    options = keeper_ending_options(session)
    ranked = [item for item in options if item[1].eligible and item[0].recommendation_priority is not None]
    eligible = ranked or [item for item in options if item[1].eligible]
    first = eligible[0][0].conclusion_id if eligible and not disabled else None
    investigators = human_ending_recipients(snapshot)
    return f"""
      <article id="keeper-scenario-resolution" class="surface">
        <h2>选一个结局</h2>
        <p>由你决定故事怎么收尾。条件不全也能选，写明理由就行；要玩家自己同意的结局除外。</p>
        {f'<div class="notice-panel warn"><h2>先处理完这些才能结束</h2><ul>{blockers}</ul></div>' if blockers else ''}
        {clock_notice}
        {render_personal_pledges(session) if allow_personal_epilogues else ''}
        <div>{''.join(
            _render_ending_option(
                session, conclusion, assessment, investigators=investigators,
                recommended=conclusion.conclusion_id == first, disabled=disabled,
                allow_personal_epilogues=allow_personal_epilogues,
            ) for conclusion, assessment in options
        )}</div>
      </article>
    """


def _render_keeper_follow_up_session_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    form_values: Mapping[str, str] | None = None,
) -> str:
    values = dict(form_values or {})
    if snapshot.get("status") != SessionStatus.COMPLETED.value:
        return ""
    if not isinstance(snapshot.get("scenario_resolution"), dict):
        return ""

    def card(title: str, body: str) -> str:
        return f'<article id="keeper-follow-up-session" class="surface"><h2>{title}</h2>{body}</article>'

    if snapshot.get("follow_up_unavailable"):
        return card("下一场打不开了", (
            "<p>已经建过下一场，但它的数据读不出来。为免建出两份，这一场保持只读。"
            "请在启动器里恢复备份，再继续下一场。</p>"))
    follow_ups = snapshot.get("follow_up_sessions") or []
    if follow_ups:
        links = "".join(
            f'<a class="button-link" href="/app/sessions/{quote(str(item["session_id"]), safe="")}/keeper">继续下一场：{escape(str(item["title"]))}</a>'
            for item in follow_ups
        )
        return card("下一场已经建好", (
            f"<p>人物卡已经带过去了，这一场只能查看。</p><div class=\"toolbar\">{links}</div>"
            '<p class="helper">想重玩这一场，可以从存档另开一份，不影响下一场。</p>'))
    try:
        session = SessionState.model_validate(snapshot)
    except ValidationError:
        return card("接着玩下一场", "<p>这局的数据有问题，暂时不能建下一场。请先从存档恢复。</p>")

    names = {participant.actor_id: participant.display_name for participant in session.participants}
    blockers = collect_follow_up_session_blockers(session)
    global_blockers = collect_follow_up_session_blockers(
        session, retired_actor_ids={participant.actor_id for participant in session.participants
                                    if participant.kind == ParticipantKind.HUMAN},
    )
    blocker_html = "".join(
        f"<li>{escape(blocker_label(code, names))}</li>" for code in blockers
    )
    current_title = str((snapshot.get("scenario") or {}).get("title") or "")
    options_html = "".join(
        f'<option value="{item.template_id}"{" selected" if values.get("scenario_template") == item.template_id else ""}>'
        f"{escape(item.title)} · {escape(item.era_label)}</option>"
        for item in SETUP_SCENARIOS if item.title != current_title
    )
    notice = (
        f'<div class="notice-panel warn"><h3>先处理完这些</h3><ul>{blocker_html}</ul>'
        + ("" if global_blockers else "<p>也可以让这名调查员退场，再建下一场。</p>") + "</div>"
    ) if blockers else ""
    return card("接着玩下一场", f"""
        <p>选下一个剧本。调查员的人物卡、伤势、物品和成长都带过去；这个剧本的线索、人物和秘密不带。</p>
        {notice}
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/follow-up">
          <input type="hidden" name="operator_id" value="{escape(_keeper_operator_id(snapshot), quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0), quote=True)}" />
          <input type="hidden" name="carryover_confirmed" value="true" />
          <label>下一个剧本
            <select name="scenario_template" required>{options_html}</select>
          </label>
          <p class="helper">也可以<a href="/app/sessions/{quote(session_id, safe='')}/keeper/follow-up/scenario">自己写一个剧本</a>。</p>
          {render_follow_up_roster(session, imported_cards=snapshot.get('follow_up_character_options') or [], form_values=values)}
          {render_follow_up_time_notice(session)}
          <button class="button-button" type="submit"{" disabled" if global_blockers else ""}>创建下一场</button>
        </form>
    """)


def _render_start_form(*, session_id: str, snapshot: dict[str, Any]) -> str:
    return f"""
      <form id="keeper-start-session" method="post" action="/app/sessions/{escape(session_id)}/keeper/lifecycle">
        <input type="hidden" name="operator_id" value="{escape(_keeper_operator_id(snapshot), quote=True)}" />
        <input type="hidden" name="target_status" value="{SessionStatus.ACTIVE.value}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
        {render_keeper_ties(snapshot)}
        <button class="button-button large" type="submit">宣布开场</button>
      </form>"""


def _render_keeper_lifecycle_controls(*, session_id: str, snapshot: dict[str, Any]) -> str:
    """Start, pause, resume and end buttons for the page header."""
    planned = snapshot.get("status") == SessionStatus.PLANNED.value
    clock_plan_notice = render_clock_plan_completion_notice(snapshot)
    structured_resolution_required = bool((snapshot.get("scenario") or {}).get("conclusions"))
    ties = render_keeper_ties(snapshot)
    forms = "".join(
        f"""
        <form method="post" action="/app/sessions/{escape(quote(session_id, safe=''), quote=True)}/keeper/lifecycle">
          <input type="hidden" name="operator_id" value="{escape(_keeper_operator_id(snapshot), quote=True)}" />
          <input type="hidden" name="target_status" value="{escape(target_status)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(snapshot.get('state_version') or 0))}" />
          {ties if planned else ''}
          <button class="button-button {'' if target_status == SessionStatus.ACTIVE.value else 'danger' if target_status == SessionStatus.COMPLETED.value else 'ghost'}" type="submit">{escape(label)}</button>
        </form>
        """
        for target_status, label in _allowed_lifecycle_targets(
            snapshot.get("status"), structured_resolution_required=structured_resolution_required,
        )
        if not (clock_plan_notice and target_status == SessionStatus.COMPLETED.value)
    )
    if structured_resolution_required and snapshot.get("status") in {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}:
        forms += '<a class="button-link ghost" href="#keeper-tools-ending">进入结局</a>'
    return f'<div id="keeper-live-controls" class="toolbar">{forms}</div>' + (
        clock_plan_notice if not structured_resolution_required else ""
    )


def _render_keeper_participant_attendance_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
) -> str:
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    attendance_by_id = snapshot.get("participant_attendance") or {}
    cards: list[str] = []
    for participant in snapshot.get("participants") or []:
        if (
            not isinstance(participant, dict)
            or str(participant.get("kind") or "") != ParticipantKind.HUMAN.value
        ):
            continue
        actor_id = str(participant.get("actor_id") or "")
        if not actor_id:
            continue
        display_name = str(participant.get("display_name") or actor_id)
        attendance = attendance_by_id.get(actor_id) or {}
        status = str(
            attendance.get("status") or ParticipantAttendanceStatus.PRESENT.value
        )
        absent = status == ParticipantAttendanceStatus.ABSENT.value
        proxy_enabled = bool(
            attendance.get("keeper_npc_sweep_defense_proxy_enabled")
        )
        absence_reason = str(attendance.get("absence_reason") or "")
        status_copy = "暂时缺席" if absent else "在场"
        return_notice = ('<p class="notice">本人回来了，等你确认。</p>'
                         if absent and attendance.get("return_requested_at") else "")
        mark_present_form = (
            f"""
            <form method="post" action="/app/sessions/{escape(session_id)}/keeper/participants/{escape(actor_id)}/attendance">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
              <input type="hidden" name="status" value="present" />
              <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
              <button class="button-button secondary" type="submit">回来了</button>
            </form>
            """
            if absent
            else ""
        )
        cards.append(
            render_keeper_entry(display_name, f"""
              {return_notice}
              {mark_present_form}
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/participants/{escape(actor_id)}/attendance" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="status" value="absent" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <label>原因（只有你和本人看得到）
                  <input type="text" name="absence_reason" maxlength="240" value="{escape(absence_reason, quote=True)}" placeholder="例如：临时断线，预计稍后返回" required />
                </label>
                <label class="checkbox-row"><input type="checkbox" name="keeper_npc_sweep_defense_proxy_enabled" value="true"{' checked' if proxy_enabled else ''} /> 有人朝大家扫射时，由我替他决定怎么躲</label>
                <button class="button-button ghost" type="submit">标为暂时缺席</button>
              </form>
            """, summary=absence_reason if absent else "",
                tags=f'<span class="tag {"warn" if absent else ""}">{status_copy}</span>'
                + ('<span class="tag">扫射时由你代答</span>' if proxy_enabled else ""), expanded=absent)
        )
    return f"""
      <article id="keeper-participant-attendance" class="list-card keeper-attendance-control">
        <p class="helper">缺席的人不会被催行动，你也不能替他行动。</p>
        <div class="card-list keeper-attendance-grid">{''.join(cards) or '<p class="empty">还没有玩家。</p>'}</div>
      </article>
    """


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
            '<p class="empty">人物卡上没有信用评级，请主持人先补上。</p>'
        )
    elif str(snapshot.get("status") or "") == SessionStatus.COMPLETED.value:
        form_html = '<p class="empty">本局已结束。</p>'
    else:
        form_html = f"""
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/purchases" class="form-stack">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <label>目标调查员<select name="actor_id" required>{target_options}</select></label>
            <label>购买项目<input name="item_name" maxlength="120" required placeholder="例如：便携相机" /></label>
            <label>价格（美元）<input name="price_usd" inputmode="decimal" required value="0.00" placeholder="例如 12.50" /></label>
            <label class="checkbox-row"><input type="checkbox" name="consistent_with_living_standard" value="true" /> 在平时消费以内，不扣现金</label>
            <label class="checkbox-row"><input type="checkbox" name="add_to_inventory" value="true" checked /> 同时放进他的随身物品</label>
            <button class="button-button secondary" type="submit">确认购买</button>
          </form>
        """
    return f"""
      <article id="keeper-investigator-purchase" class="list-card">
        <div class="list-head">
          <h3>调查员财务与购买</h3>
          <span class="tag">主持人决定</span>
        </div>
        <ul class="meta-list">{summary_items or '<li>人物卡上没有写钱和资产。</li>'}</ul>
        {form_html}
        <p class="helper">符合生活水平的小额支出可以由你口头带过，不必逐笔记。</p>
        <p class="helper">现金不够时，由你决定能不能变卖东西、要多久。</p>
      </article>
    """


def _render_keeper_development_controls(*, session_id: str, snapshot: dict[str, Any]) -> str:
    history_html = render_keeper_development_history(snapshot)
    if snapshot.get("follow_up_sessions") or snapshot.get("follow_up_unavailable"):
        return f"""
          <article id="keeper-development-phase" class="list-card">
            <div class="list-head"><h3>幕间成长</h3><span class="tag">本场只读</span></div>
            <p>下一场已经开始，人物成长请到下一场处理。</p>
            {history_html}
          </article>
        """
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
            action_html = '<p class="empty">暂停或结束本局之后才能做成长。</p>'
        else:
            label_value = "" if history_html else "今晚玩到这里"
            open_label = "开启下一次幕间成长" if history_html else "开启幕间成长"
            action_html = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/development/open" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <label>这次是什么时候<input name="interval_label" maxlength="120" required value="{label_value}" placeholder="例如：下一章调查结束" /></label>
                <input type="hidden" name="interval_confirmed" value="true" />
                <label class="checkbox-row"><input type="checkbox" name="luck_recovery_enabled" value="true" /> 今天的聚会也结束了，让每位调查员恢复一次幸运（可选规则）</label>
                <button class="button-button secondary" type="submit">{open_label}</button>
              </form>
            """
        return f"""
          <article id="keeper-development-phase" class="list-card">
            <h3>幕间成长</h3>
            {history_html}
            <p>{f"有 {total_marks} 项技能可以做成长检定。" if total_marks else "目前没有打勾的技能。"}</p>
            {action_html}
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
            f"{escape(display_name)}：还有 {len(actor_marks)} 项技能要检定"
            + (("，恢复了幸运" if actor_id in luck_done else "，幸运还没恢复") if luck_recovery_enabled else "")
            + ""
            "</li>"
        )
    return f"""
      <article id="keeper-development-phase" class="list-card">
        <div class="list-head"><h3>幕间成长</h3><span class="tag success">进行中</span></div>
        <p><strong>{escape(str(phase.get('interval_label') or '没有写名字'))}</strong></p>
        <ul class="meta-list">{''.join(actor_rows) or '<li>没有调查员需要成长。</li>'}</ul>
        <form method="post" action="/app/sessions/{escape(session_id)}/keeper/development/close" class="form-stack">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
          <label class="checkbox-row"><input type="checkbox" name="skip_remaining_confirmed" value="true" /> 还没做的成长检定和幸运恢复都放弃</label>
          <button class="button-button secondary" type="submit">关闭幕间成长</button>
        </form>
        <p class="helper">关闭之后才能继续游戏。</p>
        {history_html}
      </article>
    """


def _combined_skill_modifier_display(
    *,
    bonus_dice: int,
    penalty_dice: int,
) -> str:
    if bonus_dice:
        return f"奖励骰 x{bonus_dice}"
    if penalty_dice:
        return f"惩罚骰 x{penalty_dice}"
    return "普通检定"


def _render_keeper_combined_skill_check_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    pending_prompts: list[dict[str, Any]],
    competing_prompts: list[dict[str, Any]],
) -> str:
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
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_active = str(snapshot.get("status") or "") == SessionStatus.ACTIVE.value
    turn_status = snapshot.get("player_turn_status") or {}
    pending_actions = [
        action
        for action in turn_status.get("pending_actions") or []
        if isinstance(action, dict) and action.get("action_id")
    ]
    receipted_source_ids = {
        str(
            (receipt.get("structured_action") or {}).get("source_player_action_id")
            or ""
        )
        for receipt in turn_status.get("rule_check_receipts") or []
        if isinstance(receipt, dict)
    }
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    all_rule_prompts = [*pending_prompts, *competing_prompts]
    pending_target_ids = {
        str(prompt.get("target_actor_id") or "") for prompt in all_rule_prompts
    }
    pending_source_ids = {
        str(prompt.get("source_player_action_id") or "")
        for prompt in all_rule_prompts
    }
    source_action_by_id = {
        str(action.get("action_id") or ""): action for action in pending_actions
    }

    request_cards: list[str] = []
    if session_active:
        for action in pending_actions:
            source_action_id = str(action.get("action_id") or "")
            target_actor_id = str(action.get("actor_id") or "")
            participant = participant_by_id.get(target_actor_id) or {}
            if (
                not source_action_id
                or not target_actor_id
                or source_action_id in receipted_source_ids
                or source_action_id in pending_draft_source_ids
                or source_action_id in pending_source_ids
                or target_actor_id in pending_target_ids
                or str(participant.get("kind") or "") != "human"
            ):
                continue
            skill_options = [
                item
                for item in _investigator_skill_options(
                    participant,
                    character_states.get(target_actor_id) or {},
                )
                if item[1] > 0
            ]
            if len(skill_options) < 2:
                continue

            def options_html(*, optional: bool) -> str:
                empty_option = (
                    '<option value="">不用第三项</option>'
                    if optional
                    else '<option value="" selected disabled>请明确选择技能</option>'
                )
                return empty_option + "".join(
                    f'<option value="{escape(skill_name, quote=True)}">'
                    f"{escape(skill_name)} ({escape(str(skill_value))})</option>"
                    for skill_name, skill_value in skill_options
                )

            target_name = str(
                participant.get("display_name") or target_actor_id or "调查员"
            )
            request_cards.append(
                f"""
                <form class="list-card form-stack keeper-combined-skill-prompt-form" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/combined-skill-check-prompts">
                  <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                  <input type="hidden" name="target_actor_id" value="{escape(target_actor_id, quote=True)}" />
                  <input type="hidden" name="source_player_action_id" value="{escape(source_action_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                  <div class="list-head"><h4>{escape(target_name)}</h4><span class="tag">待指定规则</span></div>
                  <p><strong>玩家写道：</strong>{escape(_excerpt(action.get('text'), limit=220))}</p>
                  <div class="field-grid">
                    <label>第一项技能<select name="skill_name_1" required>{options_html(optional=False)}</select></label>
                    <label>第二项技能<select name="skill_name_2" required>{options_html(optional=False)}</select></label>
                    <label>第三项技能（可选）<select name="skill_name_3">{options_html(optional=True)}</select></label>
                    <label>第四项技能（可选）<select name="skill_name_4">{options_html(optional=True)}</select></label>
                  </div>
                  <label>聚合方式
                    <select name="resolution_mode" required>
                      <option value="{CombinedSkillCheckResolutionMode.ANY_SUCCESS.value}">有一项成功就行</option>
                      <option value="{CombinedSkillCheckResolutionMode.ALL_SUCCEED.value}">每项都要成功</option>
                    </select>
                  </label>
                  <label>奖惩骰
                    <select name="dice_modifier">
                      <option value="normal">普通检定</option>
                      <option value="bonus_1">奖励骰 x1</option>
                      <option value="bonus_2">奖励骰 x2</option>
                      <option value="penalty_1">惩罚骰 x1</option>
                      <option value="penalty_2">惩罚骰 x2</option>
                    </select>
                  </label>
                  <p class="helper">提交后玩家只能按这里定好的条件掷一次。</p>
                  <button class="button-button secondary" type="submit">让他做组合检定</button>
                </form>
                """
            )
    pending_cards = []
    for prompt in pending_prompts:
        target_actor_id = str(prompt.get("target_actor_id") or "")
        target_name = str(
            (participant_by_id.get(target_actor_id) or {}).get("display_name")
            or target_actor_id
            or "调查员"
        )
        source_action_id = str(prompt.get("source_player_action_id") or "")
        source_action = source_action_by_id.get(source_action_id) or {}
        skill_summary = "、".join(
            f"{item.get('skill_name') or '技能'} {item.get('skill_value') or '—'}"
            for item in prompt.get("skill_results") or []
            if isinstance(item, dict)
        )
        mode_label = (
            "有一项成功就行"
            if prompt.get("resolution_mode")
            == CombinedSkillCheckResolutionMode.ANY_SUCCESS.value
            else "全部技能都须成功"
        )
        modifier_label = _combined_skill_modifier_display(
            bonus_dice=int(prompt.get("bonus_dice") or 0),
            penalty_dice=int(prompt.get("penalty_dice") or 0),
        )
        pending_cards.append(
            f"""
            <article class="list-card">
              <div class="list-head"><h4>{escape(target_name)}</h4><span class="tag warn">等玩家掷骰</span></div>
              <p><strong>玩家写道：</strong>{escape(_excerpt(source_action.get('text') or source_action_id, limit=220))}</p>
              <p><strong>锁定技能：</strong>{escape(skill_summary or '—')}</p>
              <p><strong>锁定方式：</strong>{escape(mode_label)} · {escape(modifier_label)} · 一起做 {escape(str(prompt.get('aggregate_target') or '—'))}</p>
              <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/combined-skill-check-prompts/{escape(str(prompt.get('action_id') or ''), quote=True)}/cancel">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <button class="button-button ghost" type="submit">取消这条请求</button>
              </form>
            </article>
            """
        )
    if not session_active:
        request_html = '<p class="empty">开场之后才能要求组合检定。</p>'
    else:
        request_html = "".join(request_cards) or (
            '<p class="empty">现在没有等检定的行动。</p>'
        )
    return f"""
      <article id="keeper-combined-skill-check-control" class="list-card">
        <div class="list-head">
          <div><h3>发起组合技能检定</h3></div>
          <span class="tag">{escape(str(len(pending_prompts)))} 条待执行</span>
        </div>
        <p>一次掷骰同时对照 2–4 项技能。</p>
        <div class="card-list">{request_html}</div>
        <div class="divider"></div>
        <h4>待执行请求</h4>
        <div class="card-list">{''.join(pending_cards) or '<p class="empty">没有等着掷的组合检定。</p>'}</div>
      </article>
    """


def _render_keeper_opposed_check_controls(
    *,
    session_id: str,
    snapshot: dict[str, Any],
    pending_prompts: list[dict[str, Any]],
    competing_prompts: list[dict[str, Any]],
) -> str:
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
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    session_active = str(snapshot.get("status") or "") == SessionStatus.ACTIVE.value
    turn_status = snapshot.get("player_turn_status") or {}
    pending_actions = [
        action
        for action in turn_status.get("pending_actions") or []
        if isinstance(action, dict) and action.get("action_id")
    ]
    receipted_source_ids = {
        str(
            (receipt.get("structured_action") or {}).get("source_player_action_id")
            or ""
        )
        for receipt in turn_status.get("rule_check_receipts") or []
        if isinstance(receipt, dict)
    }
    pending_draft_source_ids = {
        str(source_id)
        for source_id in turn_status.get("pending_draft_source_ids") or []
    }
    all_rule_prompts = [*pending_prompts, *competing_prompts]
    pending_target_ids = {
        str(prompt.get("target_actor_id") or "") for prompt in all_rule_prompts
    }
    pending_source_ids = {
        str(prompt.get("source_player_action_id") or "")
        for prompt in all_rule_prompts
    }
    source_action_by_id = {
        str(action.get("action_id") or ""): action for action in pending_actions
    }

    request_cards: list[str] = []
    if session_active:
        for action in pending_actions:
            source_action_id = str(action.get("action_id") or "")
            target_actor_id = str(action.get("actor_id") or "")
            participant = participant_by_id.get(target_actor_id) or {}
            if (
                not source_action_id
                or not target_actor_id
                or source_action_id in receipted_source_ids
                or source_action_id in pending_draft_source_ids
                or source_action_id in pending_source_ids
                or target_actor_id in pending_target_ids
                or str(participant.get("kind") or "") != "human"
            ):
                continue
            skill_options = [
                item
                for item in _investigator_skill_options(
                    participant,
                    character_states.get(target_actor_id) or {},
                )
                if item[1] > 0
            ]
            attribute_options = _investigator_attribute_options(participant)
            check_options = "".join(
                f'<option value="skill:{escape(skill_name, quote=True)}">'
                f"技能 · {escape(skill_name)} ({escape(str(skill_value))})</option>"
                for skill_name, skill_value in skill_options
            ) + "".join(
                f'<option value="attribute:{escape(attribute_name, quote=True)}">'
                f"属性 · {escape(label)} ({escape(str(attribute_value))})</option>"
                for attribute_name, label, attribute_value in attribute_options
            )
            if not check_options:
                continue
            target_name = str(
                participant.get("display_name") or target_actor_id or "调查员"
            )
            request_cards.append(
                f"""
                <form class="list-card form-stack keeper-opposed-check-prompt-form" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/opposed-check-prompts">
                  <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                  <input type="hidden" name="target_actor_id" value="{escape(target_actor_id, quote=True)}" />
                  <input type="hidden" name="source_player_action_id" value="{escape(source_action_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                  <div class="list-head"><h4>{escape(target_name)}</h4><span class="tag">待指定对抗</span></div>
                  <p><strong>调查员想做：</strong>{escape(_excerpt(action.get('text'), limit=220))}</p>
                  <label>调查员使用的技能或属性<select name="actor_check_ref" required><option value="" selected disabled>请明确选择技能或属性</option>{check_options}</select></label>
                  <div class="field-grid">
                    <label>对手用什么<input name="opponent_label" maxlength="80" required placeholder="例如：守卫的意志" /></label>
                    <label>对手的数值<input type="number" name="opponent_target_value" min="1" max="999" required value="50" /></label>
                  </div>
                  <label>对手想做什么<textarea name="opponent_goal" maxlength="300" required placeholder="例如：阻止调查员进入档案室"></textarea></label>
                  <div class="field-grid">
                    <label>调查员奖惩骰<select name="actor_dice_modifier">
                      <option value="normal">普通检定</option><option value="bonus_1">奖励骰 x1</option><option value="bonus_2">奖励骰 x2</option><option value="penalty_1">惩罚骰 x1</option><option value="penalty_2">惩罚骰 x2</option>
                    </select></label>
                    <label>对手奖惩骰<select name="opponent_dice_modifier">
                      <option value="normal">普通检定</option><option value="bonus_1">奖励骰 x1</option><option value="bonus_2">奖励骰 x2</option><option value="penalty_1">惩罚骰 x1</option><option value="penalty_2">惩罚骰 x2</option>
                    </select></label>
                  </div>
                  <p class="helper">发出后不能改。双方各掷一次，成功等级相同就比数值，还相同就是僵持。</p>
                  <button class="button-button secondary" type="submit">让他做对抗检定</button>
                </form>
                """
            )

    pending_cards: list[str] = []
    for prompt in pending_prompts:
        target_actor_id = str(prompt.get("target_actor_id") or "")
        target_name = str(
            (participant_by_id.get(target_actor_id) or {}).get("display_name")
            or target_actor_id
            or "调查员"
        )
        source_action_id = str(prompt.get("source_player_action_id") or "")
        source_action = source_action_by_id.get(source_action_id) or {}
        actor_modifier = _combined_skill_modifier_display(
            bonus_dice=int(prompt.get("actor_bonus_dice") or 0),
            penalty_dice=int(prompt.get("actor_penalty_dice") or 0),
        )
        opponent_modifier = _combined_skill_modifier_display(
            bonus_dice=int(prompt.get("opponent_bonus_dice") or 0),
            penalty_dice=int(prompt.get("opponent_penalty_dice") or 0),
        )
        pending_cards.append(
            f"""
            <article class="list-card">
              <div class="list-head"><h4>{escape(target_name)}</h4><span class="tag warn">等玩家掷骰</span></div>
              <p><strong>调查员想做：</strong>{escape(_excerpt(source_action.get('text') or prompt.get('actor_goal') or source_action_id, limit=220))}</p>
              <p><strong>对手目标：</strong>{escape(_excerpt(prompt.get('opponent_goal'), limit=220))}</p>
              <p><strong>锁定对抗：</strong>{escape(str(prompt.get('actor_check_label') or '—'))} {escape(str(prompt.get('actor_target_value') or '—'))}（{escape(actor_modifier)}） vs {escape(str(prompt.get('opponent_label') or '—'))} {escape(str(prompt.get('opponent_target_value') or '—'))}（{escape(opponent_modifier)}）</p>
              <form method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/opposed-check-prompts/{escape(str(prompt.get('action_id') or ''), quote=True)}/cancel">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
                <button class="button-button ghost" type="submit">取消这条请求</button>
              </form>
            </article>
            """
        )
    if not session_active:
        request_html = '<p class="empty">开场之后才能要求对抗检定。</p>'
    else:
        request_html = "".join(request_cards) or (
            '<p class="empty">现在没有等检定的行动。</p>'
        )
    return f"""
      <article id="keeper-opposed-check-control" class="list-card">
        <div class="list-head">
          <div><h3>发起对抗检定</h3></div>
          <span class="tag">{escape(str(len(pending_prompts)))} 条待执行</span>
        </div>
        <p>调查员和对手各掷一次，谁高谁赢。不能孤注一掷。</p>
        <div class="card-list">{request_html}</div>
        <div class="divider"></div>
        <h4>待执行请求</h4>
        <div class="card-list">{"".join(pending_cards) or '<p class="empty">没有等着掷的对抗检定。</p>'}</div>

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
            '<p class="empty">本局进行中才能做理智检定。先在页面顶部点「开始」。</p>'
        )
    elif not target_options:
        request_form = '<p class="empty">每个人都有一次检定还没掷。</p>'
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
            <p class="helper">发出后不能改。每人同时最多一次。</p>
            <button class="button-button secondary" type="submit">向调查员发起理智检定</button>
          </form>
        """
    pending_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str((participant_by_id.get(str(prompt.get('target_actor_id') or '')) or {}).get('display_name') or prompt.get('target_actor_id') or '调查员'))}</h4>
            <span class="tag warn">等玩家掷骰</span>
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
            <h3>发起理智检定</h3>
          </div>
          <span class="tag">{escape(str(len(pending_prompts)))} 条待执行</span>
        </div>
        <p>由你决定看到了什么、损失多少，玩家掷一次。</p>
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
            <span class="tag warn">等主持人决定</span>
          </div>
          <p><strong>失败检定：</strong>{escape(str((item.get('receipt') or {}).get('check_label') or '—'))} · {escape(str((item.get('receipt') or {}).get('roll_total') or '—'))}/{escape(str((item.get('receipt') or {}).get('target_value') or '—'))}</p>
          <p><strong>重试方式：</strong>{escape(str(item.get('justification') or '—'))}</p>
          <form method="post" action="/app/sessions/{escape(session_id)}/keeper/push-check-requests/{escape(str(item.get('action_id') or ''), quote=True)}/decision">
            <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <label>再次失败的后果<input type="text" name="failure_consequence" maxlength="300" placeholder="答应之前要说清，例如：惊动守卫并失去这条潜入路径" /></label>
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
            <span class="tag">已同意 · 等玩家掷骰</span>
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
            <h3>孤注一掷审批</h3>
          </div>
          <span class="tag">{escape(str(len(pending_requests) + len(pending_authorizations)))} 条进行中</span>
        </div>
        <p>同意前先说好：再失败会怎样。</p>
        <div class="card-list">{cards or '<p class="empty">没有等着处理的孤注一掷。</p>'}</div>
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
    handouts = snapshot.get("authored_clue_handouts") or {}
    cards: list[str] = []
    for item in pending_requests:
        source_actor_id = str(item.get("actor_id") or "")
        source_name = str(
            (participant_by_id.get(source_actor_id) or {}).get("display_name")
            or source_actor_id
            or "调查员"
        )
        unavailable = (source_actor_id, item.get("clue_id")) in snapshot.get("missing_originals", ())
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
              <label>主持人备注（可选）<input name="keeper_note" maxlength="300" placeholder="例如：确认这是桌上已经交换的信息" /></label>
              {render_clue_remote_contact(snapshot, source_actor_id=source_actor_id, target_actor_ids=list(item.get('target_actor_ids') or []))}
              {render_clue_share_scene_choices(snapshot, source_actor_id=source_actor_id, target_actor_ids=list(item.get('target_actor_ids') or []), requested_scene_ids=item.get('requested_scene_ids'))}
              <button class="button-button secondary" type="submit" name="decision" value="approve"{" disabled" if unavailable else ""}>{"请先找回原件" if unavailable else "批准定向分享"}</button>
            </form>
            <details><summary>拒绝这次分享</summary>
              <form method="post" action="/app/sessions/{escape(session_id)}/keeper/clue-share-requests/{escape(str(item.get('action_id') or ''), quote=True)}/decision" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{state_version}" />
                <label>主持人备注（可选）<input name="keeper_note" maxlength="300" /></label>
                <button class="button-button ghost" type="submit" name="decision" value="reject">拒绝分享</button>
              </form>
            </details>
            """
            if session_active
            else '<p class="empty">开场之后再处理。</p>'
        )
        cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h4>{escape(source_name)} · {escape(str(item.get('clue_title') or '未命名线索'))}</h4>
                <span class="tag warn">等你决定</span>
              </div>
              <p><strong>请求分享给：</strong>{escape('、'.join(target_names) or '未指定')}</p>
              <p><strong>调查员说明：</strong>{escape(str(item.get('share_note') or '未补充说明'))}</p>
              {render_clue_handout(handouts.get(item.get('clue_id')), keeper_preview=True)}
              <p class="helper">批准后对方才看得到这条线索。</p>
              {decision_form}
            </article>
            """
        )
    return f"""
      <article id="keeper-clue-share-control" class="list-card">
        <div class="list-head">
          <div>
            <h3>线索定向分享审批</h3>
          </div>
          <span class="tag">{escape(str(len(pending_requests)))} 条待决定</span>
        </div>
        <p>玩家想把线索告诉别人时，在这里批准。</p>
        <div class="card-list">{''.join(cards) or '<p class="empty">没有人想分享线索。</p>'}</div>
      </article>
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
    character_states: dict[str, Any] | None = None,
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
              <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/san-aftermath/{escape(prompt_id)}/resolve">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                <label>
                  主持人自定义表现
                  <input name="aftermath_label" maxlength="80" required placeholder="例如：偏执警觉" />
                </label>
                <label>
                  持续回合
                  <input type="number" name="duration_rounds" min="1" max="100" value="1" required />
                </label>
                <button class="button-button" type="submit">确认</button>
              </form>
            """
        prompt_cards.append(
            f"""
            <article class="list-card">
              <div class="list-head">
                <h3>{escape(target_name)} · 等你决定</h3>
                <span class="tag warn">理智 {escape(str(previous_sanity if previous_sanity is not None else '—'))} → {escape(str(current_sanity if current_sanity is not None else '—'))}</span>
              </div>
              <p><strong>来源：</strong>{escape(source_label)}</p>
              <p><strong>实际损失：</strong>{escape(str(loss_applied if loss_applied is not None else '—'))}</p>
              {render_sanity_loss_summary(prompt.get('san_loss_period'))}
              {render_keeper_san_int(session_id=session_id, prompt=prompt, operator_id=operator_id,
                  state_version=state_version, session_status=session_status, actions=authoritative_actions,
                  condition=((character_states or {}).get(str(prompt.get('san_actor_id'))) or {}).get('sanity_condition'))}
              <p class="helper">只算这次发作的时间。</p>
              <p class="helper">下面是几个参考表现，选一个或自己写。</p>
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
                <button class="button-button ghost" type="submit">结束</button>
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
              <p class="helper">只有你和主持人知道。</p>
              {clear_form}
            </article>
            """
        )

    return f"""
      <section id="keeper-san-aftermath" class="surface">
        <div class="surface-header">
          <div>
            <p class="helper">理智损失太大时，在这里决定这位调查员会怎样。</p>
          </div>

        </div>
        <div class="card-list">{''.join(prompt_cards) or '<p class="empty">现在没有要处理的。</p>'}</div>
        <div class="divider"></div>
        <h3>正在持续的</h3>
        <div class="card-list">{''.join(active_cards) or '<p class="empty">没有。</p>'}</div>
      </section>
    """


def _render_keeper_checkpoint_cards(checkpoints: list[dict[str, Any]], *, session_id: str) -> str:
    cards: list[str] = []
    for checkpoint in checkpoints:
        checkpoint_id = str(checkpoint.get("checkpoint_id") or "")
        label = str(checkpoint.get("label") or "没起名的存档")
        note = normalize_form_text(checkpoint.get("note"))
        path = f"/sessions/{escape(quote(session_id, safe=''), quote=True)}"
        here = f"/app{path}/keeper/checkpoints/{escape(quote(checkpoint_id, safe=''), quote=True)}"
        source_version = escape(str(checkpoint.get("source_session_version") or ""), quote=True)
        cards.append(f"""
            <article class="list-card" data-checkpoint-id="{escape(checkpoint_id, quote=True)}">
              <div class="list-head">
                <h3>{escape(label)}</h3>
                <span class="meta-line">{local_time(str(checkpoint.get("created_at") or ""))}</span>
              </div>
              {f"<p>{escape(_excerpt(note, limit=180))}</p>" if note else ""}
              <div class="toolbar">
                <form method="post" action="{here}/restore">
                  {render_restore_copy_identity(checkpoint_id)}
                  <input type="hidden" name="expected_source_version" value="{source_version}">
                  <input type="hidden" name="restore_as_new_session_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">从这里另开一个团</button>
                </form>
                <a class="button-link ghost" download href="{path}/checkpoints/{escape(quote(checkpoint_id, safe=''), quote=True)}/export">下载备份</a>
                <form method="post" action="{here}/delete">
                  <input type="hidden" name="delete_checkpoint_confirmed" value="true" />
                  <button class="button-button ghost" type="submit" data-confirm>删掉</button>
                </form>
              </div>
              <details class="web-shell-advanced">
                <summary>改名字和备注</summary>
                <form class="form-stack" method="post" action="{here}/update">
                  <label>名字<input type="text" name="label" maxlength="80" value="{escape(label, quote=True)}" required /></label>
                  <label>备注（可留空）<textarea name="note" rows="3" maxlength="1000">{escape(note or '')}</textarea></label>
                  <button class="button-button secondary" type="submit">保存</button>
                </form>
              </details>
            </article>""")
    if not cards:
        return '<p class="empty">还没有存档。公开重要线索或散场之前，可以存一个。</p>'
    if len(cards) <= 6:
        return "".join(cards)
    return (
        "".join(cards[:6])
        + f'<details class="web-shell-advanced"><summary>更早的存档（{len(cards) - 6}）</summary>'
        + f'<div class="card-list">{"".join(cards[6:])}</div></details>'
    )


def _render_rollback_invalidation_history(records: list[dict[str, Any]]) -> str:
    """What each return to an older save undid, newest first, in the words that were on the table."""
    cards: list[str] = []
    for record in reversed([record for record in records if isinstance(record, dict)][-5:]):
        undone = [
            _excerpt(action.get("text"), limit=96)
            for action in record.get("invalidated_authoritative_actions") or [] if isinstance(action, dict)
        ]
        drafts = len(record.get("invalidated_draft_actions") or [])
        lines = "".join(f"<li>{escape(text)}</li>" for text in undone[-8:])
        if len(undone) > 8:
            lines += f"<li>还有 {len(undone) - 8} 条，导出整个团能看全。</li>"
        if drafts:
            lines += f"<li>没用上的草稿 {drafts} 份。</li>"
        cards.append(f'''<article class="list-card"><h3>回到存档时撤销了这些</h3>
          <ul class="meta-list">{lines or "<li>没有撤销什么。</li>"}</ul></article>''')
    return "".join(cards)


def _render_keeper_workspace_page(
    *,
    session_id: str,
    split_navigation: str = "",
    follow_up_form_values: Mapping[str, str] | None = None,
    objective_form_values: Mapping[str, str] | None = None,
    environmental_damage_values: Mapping[str, str] | None = None,
    campaign_reference_feedback: bool = False,
    snapshot: dict[str, Any],
    keeper_view: dict[str, Any],
    checkpoints: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    san_aftermath_suggestions: dict[str, list[dict[str, Any]]],
    local_ai_ready: bool = False,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
    npc_registration_values: Mapping[str, str] | None = None,
    npc_schedule_values: Mapping[str, str] | None = None,
    timed_plot_values: Mapping[str, str] | None = None,
    npc_investigation_values: Mapping[str, str] | None = None,
) -> HTMLResponse:
    participants = [item for item in snapshot.get("participants") or [] if isinstance(item, dict)]
    participant_by_id = _participant_map(participants)
    character_states = {
        str(actor_id): state for actor_id, state in (snapshot.get("character_states") or {}).items()
        if isinstance(state, dict)
    }
    operator_id = _keeper_operator_id(snapshot)
    state_version = int(snapshot.get("state_version") or 0)
    pending_drafts = [
        draft for draft in keeper_view.get("visible_draft_actions") or []
        if isinstance(draft, dict) and draft.get("review_status") == "pending"
    ]
    actions = [item for item in keeper_view.get("visible_authoritative_actions") or [] if isinstance(item, dict)]
    san_prompts = _pending_san_check_prompt_payloads(actions)
    combined_prompts = _pending_combined_skill_check_prompt_payloads(actions)
    opposed_prompts = _pending_opposed_check_prompt_payloads(actions)
    push_workflow = _push_check_workflow_payloads(
        actions,
        finalized_receipt_ids=set((snapshot.get("player_turn_status") or {}).get("blocked_rule_check_receipt_ids") or []),
    )
    push_requests = len(push_workflow.get("pending_requests") or [])
    push_waiting = push_requests + len(push_workflow.get("pending_authorizations") or [])
    share_workflow = _clue_share_workflow_payloads(actions)
    share_requests = len(share_workflow.get("pending_requests") or [])
    prompts = [item for item in (keeper_view.get("keeper_workflow") or {}).get("active_prompts") or [] if isinstance(item, dict)]
    current_scene, _beat_id, beat_title = _scene_and_beat(snapshot)
    world_time = _world_time_state(snapshot)
    timed_plot_count = timed_plot_due_count(snapshot)
    schedule_count = npc_schedule_due_count(snapshot)
    investigation_count = npc_investigation_attention(snapshot)
    companion_pending = pending_care_count(snapshot)
    sanity_waiting = waiting_sanity_count(snapshot)
    urgent = urgent_actor_ids(snapshot)
    names = {actor_id: str(person.get("display_name") or actor_id) for actor_id, person in participant_by_id.items()}
    collaboration_count = sum(item["status"] == "pending" for item in collaboration_queue_items(snapshot))
    base = f"/app/sessions/{escape(quote(session_id, safe=''), quote=True)}"

    def section(key: str) -> str:
        return str(snapshot.get(key) or "")

    agenda = render_agenda([
        (f'<p>{escape("、".join(names.get(actor, actor) for actor in urgent))} 伤势危急。<a href="#keeper-tools-wounds">处理伤势</a></p>'
         if urgent else ""),
        f'<p>{sanity_waiting} 项理智后果等你决定。<a href="#keeper-san-aftermath">去处理</a></p>' if sanity_waiting else "",
        (f'<p>等玩家掷骰：{len(san_prompts) + len(combined_prompts) + len(opposed_prompts)} 项。<a href="#keeper-tools-checks">查看或取消</a></p>'
         if san_prompts or combined_prompts or opposed_prompts else ""),
        f'<p>{push_requests} 个孤注一掷的请求。<a href="#keeper-push-check-control">去决定</a></p>' if push_requests else "",
        (f'<p>{collaboration_count} 条玩家之间的转达等你审阅。<a href="{base}/keeper/prompts?source=collaboration">去审阅</a></p>'
         if collaboration_count else ""),
        render_npc_schedule_notice(snapshot), section("npc_approach_html"), section("npc_visit_notice"),
        render_timed_plot_notice(timed_plot_count),
        f'<p>{companion_pending} 位同伴受了伤。<a href="#keeper-companion-care">安排伤势与休息</a></p>' if companion_pending else "",
        section("pairing_notice_html"), section("consultations_notice_html"), section("visits_notice_html"),
        section("sightings_notice_html"), section("recovery_notice_html"), section("memory_link"),
        render_npc_investigation_notice(investigation_count, snapshot.get("npc_search_agenda", {})),
        split_navigation,
    ])
    tool = render_keeper_tool
    fighting = (snapshot.get("combat_context") or {}).get("status") == CombatStatus.ACTIVE.value
    chasing = (snapshot.get("chase_context") or {}).get("status") in {"setup", "active", "awaiting_keeper_resolution"}
    tabs = [
        PageTab("keeper-tools-investigation", "场景与线索", "".join((
            tool("换场景", _render_keeper_scene_transition_controls(session_id=session_id, snapshot=snapshot),
                 hint="全队或分队去另一个地点"),
            tool("给出线索", _render_keeper_clue_discovery_resolution_controls(
                session_id=session_id, snapshot=snapshot, push_check_workflow=push_workflow),
                 hint="把某个行动和线索连起来"),
            tool("直接公开线索", _render_keeper_clue_reveal_controls(session_id=session_id, snapshot=snapshot),
                 hint="不经检定，告诉全桌"),
            tool("介绍地点", render_keeper_scene_introductions(session_id, snapshot), hint="发第一眼看到的样子"),
            tool("地点状况", _render_keeper_location_state_controls(session_id=session_id, snapshot=snapshot),
                 hint="门锁了、灯灭了、东西搬走了"),
            tool("调查目标", render_keeper_objectives(snapshot, values=objective_form_values),
                 expanded=bool(objective_form_values), hint="改目标或标记完成"),
            tool("现场变化", section("sightings_html"), expanded=bool(snapshot.get("sightings_notice_html"))),
            tool("现场复查", section("visits_html"), expanded=bool(snapshot.get("visits_notice_html"))),
            tool("摘句求助", section("consultations_html"), expanded=bool(snapshot.get("consultations_notice_html"))),
            tool("找回遗失的原件", section("recovery_html"), expanded=bool(snapshot.get("recovery_notice_html"))),
            tool("给出材料", section("handout_delivery_html"), expanded=bool(snapshot.get("pairing_notice_html")),
                 hint="把信件、照片等交给指定的人"),
        ))),
        PageTab("keeper-tools-checks", "检定", "".join((
            f'<p class="helper">查规则：<a href="/app/rules">打开规则与资料</a></p>',
            tool("要求一次检定", render_keeper_check_requests(session_id, snapshot), expanded=True, hint="选玩家行动和技能"),
            tool("理智检定", _render_keeper_san_check_controls(session_id=session_id, snapshot=snapshot, pending_prompts=san_prompts),
                 count=len(san_prompts)),
            tool("孤注一掷", _render_keeper_push_check_controls(
                session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id, workflow=push_workflow),
                 count=push_waiting, hint="同意或拒绝玩家重掷"),
            tool("多人检定", _render_keeper_group_skill_check_controls(
                session_id=session_id, snapshot=snapshot, push_check_workflow=push_workflow)),
            tool("组合检定", _render_keeper_combined_skill_check_controls(
                session_id=session_id, snapshot=snapshot, pending_prompts=combined_prompts, competing_prompts=opposed_prompts),
                 count=len(combined_prompts)),
            tool("对抗检定", _render_keeper_opposed_check_controls(
                session_id=session_id, snapshot=snapshot, pending_prompts=opposed_prompts, competing_prompts=combined_prompts),
                 count=len(opposed_prompts)),
        )), len(san_prompts) + len(combined_prompts) + len(opposed_prompts) + push_waiting),
        PageTab("keeper-tools-npcs", "人物", "".join((
            tool("人物说的话与约定", render_keeper_npc_conversations(session_id, snapshot),
                 hint="记下证言，之后能翻出来"),
            tool("交涉结果", _render_keeper_npc_social_resolution_controls(
                session_id=session_id, snapshot=snapshot, push_check_workflow=push_workflow), hint="魅惑、说服、恐吓之后"),
            tool("态度、位置与登场", _render_keeper_npc_state_controls(
                session_id=session_id, snapshot=snapshot, registration_values=npc_registration_values),
                 expanded=bool(npc_registration_values)),
            tool("人物分头行动", render_keeper_npc_investigations(
                session_id, snapshot, operator_id=operator_id, values=npc_investigation_values),
                 count=investigation_count + companion_pending, expanded=bool(npc_investigation_values)),
            tool("人物生命值", render_keeper_npc_health(session_id, snapshot)),
            tool("玩家笔记", render_keeper_notebooks(session_id, snapshot)),
            tool("笔记转交", render_keeper_notebook_shares(session_id, snapshot)),
        )), investigation_count + companion_pending),
        PageTab("keeper-tools-party", "队伍", "".join((
            tool("出席与代管", _render_keeper_participant_attendance_controls(session_id=session_id, snapshot=snapshot),
                 hint="有人临时离开或回来"),
            tool("线索分享", _render_keeper_clue_share_controls(
                session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id, workflow=share_workflow),
                 count=share_requests),
            tool("随身物品", _render_keeper_inventory_adjustment_controls(
                session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id)),
            tool("武器交接", render_keeper_weapon_transfers(session_id, snapshot)),
            tool("花钱", _render_keeper_purchase_controls(
                session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id)),
            tool("剧本计数", render_keeper_investigator_tracks(session_id, snapshot, operator_id=operator_id)),
            tool("修正人物数值", _render_keeper_character_state_adjustment_controls(
                session_id=session_id, snapshot=snapshot, participant_by_id=participant_by_id), hint="记错了才用"),
        )), share_requests),
        PageTab("keeper-tools-combat", "战斗与追逐", "".join((
            "" if fighting else tool("开始战斗", render_keeper_combat(session_id, snapshot), expanded=True),
            tool("战斗中递武器", render_keeper_combat_weapon_transfers(session_id, snapshot)) if fighting else "",
            "" if chasing else tool("开始追逐", render_keeper_chase(session_id, snapshot)),
        ))),
        PageTab("keeper-tools-wounds", "伤势与理智", "".join((
            tool("伤势与治疗", '<div class="card-list">' + _render_wound_cards(
                character_states=character_states, participant_by_id=participant_by_id, session_id=session_id,
                operator_id=operator_id, state_version=state_version,
                recovery_blocked_reason=_keeper_wound_recovery_blocker(snapshot), world_time=world_time,
                session_status=str(snapshot.get("status") or ""),
                caregiver_blocked_actor_ids=snapshot.get("recovery_caregiver_blocked_actor_ids") or [],
            ) + "</div>", count=len(urgent), expanded=True),
            tool("事故伤害", render_environmental_damage(snapshot, environmental_damage_values),
                 expanded=bool(environmental_damage_values), hint="跌落、火烧、溺水"),
            tool("理智后果", _render_keeper_san_aftermath_workspace(
                session_id=session_id, operator_id=operator_id, state_version=state_version,
                session_status=str(snapshot.get('status') or ''),
                progress_state=keeper_view.get("progress_state") or {}, authoritative_actions=actions,
                suggestions_by_prompt_id=san_aftermath_suggestions, character_states=character_states,
            ), count=sanity_waiting, hint="临时疯狂与发作"),
            tool("疯狂状态与康复", render_keeper_sanity_conditions(snapshot=snapshot)),
            tool("一天内的理智损失", render_keeper_sanity_periods(session_id=session_id, snapshot=snapshot)),
            tool("疗养与恢复理智", render_keeper_sanity_treatments(snapshot=snapshot)),
            tool("恢复魔法值", '<div id="magic-point-recovery" class="card-list">' + _render_magic_point_recovery_cards(
                character_states=character_states, participant_by_id=participant_by_id, session_id=session_id,
                operator_id=operator_id, state_version=state_version,
                recovery_blocked_reason=_keeper_wound_recovery_blocker(snapshot), world_time=world_time,
            ) + "</div>"),
        )), len(urgent) + sanity_waiting),
        PageTab("keeper-tools-time", "时间", "".join((
            _render_keeper_world_time_controls(
                session_id=session_id, snapshot=snapshot, schedule_values=npc_schedule_values,
                timed_plot_values=timed_plot_values),
            tool("幕间成长", _render_keeper_development_controls(session_id=session_id, snapshot=snapshot),
                 expanded=snapshot.get("status") == SessionStatus.COMPLETED.value),
        )), timed_plot_count + schedule_count),
        PageTab("keeper-tools-ending", "结局", "".join((
            _render_keeper_scenario_resolution_controls(
                session_id=session_id, snapshot=snapshot,
                allow_personal_epilogues=snapshot.get("personal_epilogue_available") is True),
            _render_keeper_follow_up_session_controls(
                session_id=session_id, snapshot=snapshot, form_values=follow_up_form_values),
        ))),
        PageTab("keeper-tools-module", "剧本", (
            '<section class="surface"><h2>主持手册</h2><p>真相、每个地点的线索、人物的打算和提前准备好的旁白。</p>'
            f'<div class="toolbar"><a class="button-link secondary" href="{base}/keeper/module">打开主持手册</a>'
            f'<a class="button-link ghost" href="{base}/keeper/investigation-map">调查关系图</a>'
            f'<a class="button-link ghost" href="{keeper_history_href(session_id)}">完整记录</a></div></section>'
            + render_campaign_settings(snapshot.get("campaign_settings"))
            + render_keeper_campaign_reference(snapshot, expanded=campaign_reference_feedback)
        )),
        PageTab("keeper-tools-saves", "存档", _render_keeper_checkpoints(
            session_id=session_id, checkpoints=checkpoints, warnings=warnings,
            invalidated=[item for item in keeper_view.get("keeper_rollback_invalidation_history") or [] if isinstance(item, dict)],
        )),
    ]
    events = [event for event in reversed(list(keeper_view.get("visible_events") or [])) if isinstance(event, dict)]
    result_html = render_keeper_result(action_result)
    conflict = "".join((
        render_keeper_pending_attack_cancellations(session_id, snapshot),
        render_keeper_npc_attack_cancellations(session_id, snapshot),
        render_unopposed_npc_attacks(session_id, snapshot),
        f'<section class="surface"><h2>战斗</h2>{render_keeper_combat(session_id, snapshot)}</section>' if fighting else "",
        f'<section class="surface"><h2>追逐</h2>{render_keeper_chase(session_id, snapshot)}</section>' if chasing else "",
    ))
    body = (
        _render_keeper_page_head(
            session_id=session_id, snapshot=snapshot, current_scene=current_scene, beat_title=beat_title,
            in_game_time=_world_time_label(world_time) if world_time.get("clock_configured") else "",
        )
        + render_party(snapshot)
        + ("" if (action_result or {}).get("kind") == "draft_review" or result_html else _notice_block(notice))
        + _detail_block(detail, heading="没有完成")
        + result_html
        + _render_review_decision_feedback_panel(action_result)
        + '<div class="content-grid keeper-now"><div>'
        + _render_keeper_next_step(session_id, snapshot)
        + conflict
        + _render_draft_cards(
            pending_drafts, snapshot=snapshot, session_id=session_id, reviewer_id=operator_id,
            current_state_version=keeper_view.get('state_version'))
        + _render_keeper_narration_controls(
            session_id=session_id, snapshot=snapshot, local_ai_ready=local_ai_ready)
        + "</div><div>"
        + agenda
        + _render_prompt_cards(prompts, snapshot=snapshot, session_id=session_id, operator_id=operator_id)
        + '<section id="keeper-recent-table-events" class="surface"><div class="surface-header"><h2>最近发生</h2>'
        f'<a href="{keeper_history_href(session_id)}">完整记录</a></div>'
        + _render_event_cards(events, empty_text="开场之后，这里会留下最近的几件事。", limit=6)
        + "</section></div></div>"
        + render_tabs(tabs, group_id="keeper-tools", label="主持工具", default=default_keeper_tab(
            snapshot,
            pending_checks=bool(san_prompts or combined_prompts or opposed_prompts or push_waiting),
            npc_feedback=bool(npc_registration_values or npc_investigation_values),
            time_feedback=bool(npc_schedule_values or timed_plot_values),
            wound_feedback=bool(environmental_damage_values),
            reference_feedback=campaign_reference_feedback,
        ))
    )
    return render_web_app_shell(
        title=f"主持台 · {(snapshot.get('scenario') or {}).get('title') or '跑团'}",
        sidebar_html=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body_html=body,
        live=keeper_table(snapshot),
    )


def _render_clue_cards(clues: list[dict[str, Any]]) -> str:
    if not clues:
        return '<p class="empty">还没有线索。</p>'
    return "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h3>{escape(str(clue.get('title') or clue.get('clue_id') or '线索'))}</h3>
            <span class="tag">{escape(CLUE_STATUS_LABELS.get(clue.get('status'), '已知'))}</span>
          </div>
          <p>{escape(_excerpt(clue.get('text'), limit=140))}</p>
        </article>
        """
        for clue in clues[:6]
        if isinstance(clue, dict)
    )


def _render_private_notes(private_state: dict[str, Any], character_state: dict[str, Any]) -> str:
    lines = [
        *[str(item) for item in private_state.get("private_notes") or []],
        *[str(item) for item in character_state.get("private_notes") or []],
    ]
    if not lines:
        return ""
    notes = "".join(f'<p class="preserve-lines">{escape(line)}</p>' for line in dict.fromkeys(lines))
    return f'<section class="surface"><h2>人物卡上的备注</h2>{notes}</section>'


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


def _pending_combined_skill_check_prompt_payloads(
    actions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    actions_by_id = {
        str(action.get("action_id") or ""): action
        for action in actions
        if isinstance(action, dict) and action.get("action_id")
    }
    closed_prompt_ids: set[str] = set()
    for action in actions:
        if not isinstance(action, dict):
            continue
        structured = action.get("structured_action")
        if not isinstance(structured, dict):
            continue
        action_type = structured.get("type")
        if (
            action_type == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
            and structured.get("check_kind") == "combined_skill"
        ) or action_type == KEEPER_COMBINED_SKILL_CHECK_PROMPT_CANCEL_ACTION_TYPE:
            prompt_action_id = str(
                structured.get("combined_skill_prompt_action_id") or ""
            ).strip()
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
            or structured.get("type")
            != KEEPER_COMBINED_SKILL_CHECK_PROMPT_ACTION_TYPE
        ):
            continue
        skill_results = [
            {
                "skill_name": str(item.get("skill_name") or ""),
                "skill_value": int(item.get("skill_value") or 0),
            }
            for item in structured.get("skill_results") or []
            if isinstance(item, dict)
        ]
        pending.append(
            {
                "action_id": action_id,
                "target_actor_id": str(structured.get("target_actor_id") or ""),
                "source_player_action_id": str(
                    structured.get("source_player_action_id") or ""
                ),
                "source_action_text": str(
                    (
                        actions_by_id.get(
                            str(structured.get("source_player_action_id") or "")
                        )
                        or {}
                    ).get("text")
                    or ""
                ),
                "skill_results": skill_results,
                "resolution_mode": str(structured.get("resolution_mode") or ""),
                "aggregate_target": int(structured.get("aggregate_target") or 0),
                "bonus_dice": int(structured.get("bonus_dice") or 0),
                "penalty_dice": int(structured.get("penalty_dice") or 0),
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


def _pending_opposed_check_prompt_payloads(
    actions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    actions_by_id = {
        str(action.get("action_id") or ""): action
        for action in actions
        if isinstance(action, dict) and action.get("action_id")
    }
    closed_prompt_ids: set[str] = set()
    for action in actions:
        if not isinstance(action, dict):
            continue
        structured = action.get("structured_action")
        if not isinstance(structured, dict):
            continue
        action_type = structured.get("type")
        if (
            action_type == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
            and structured.get("check_kind") == "opposed"
        ) or action_type == KEEPER_OPPOSED_CHECK_PROMPT_CANCEL_ACTION_TYPE:
            prompt_action_id = str(
                structured.get("opposed_check_prompt_action_id") or ""
            ).strip()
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
            or structured.get("type") != KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE
        ):
            continue
        source_player_action_id = str(
            structured.get("source_player_action_id") or ""
        )
        pending.append(
            {
                "action_id": action_id,
                "target_actor_id": str(structured.get("target_actor_id") or ""),
                "source_player_action_id": source_player_action_id,
                "source_action_text": str(
                    (actions_by_id.get(source_player_action_id) or {}).get("text")
                    or ""
                ),
                "actor_goal": str(structured.get("actor_goal") or ""),
                "actor_check_kind": str(
                    structured.get("actor_check_kind") or ""
                ),
                "actor_check_name": str(
                    structured.get("actor_check_name") or ""
                ),
                "actor_check_label": str(
                    structured.get("actor_check_label") or ""
                ),
                "actor_target_value": int(
                    structured.get("actor_target_value") or 0
                ),
                "opponent_label": str(structured.get("opponent_label") or ""),
                "opponent_goal": str(structured.get("opponent_goal") or ""),
                "opponent_target_value": int(
                    structured.get("opponent_target_value") or 0
                ),
                "actor_bonus_dice": int(
                    structured.get("actor_bonus_dice") or 0
                ),
                "actor_penalty_dice": int(
                    structured.get("actor_penalty_dice") or 0
                ),
                "opponent_bonus_dice": int(
                    structured.get("opponent_bonus_dice") or 0
                ),
                "opponent_penalty_dice": int(
                    structured.get("opponent_penalty_dice") or 0
                ),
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
    *,
    finalized_receipt_ids: set[str] | None = None,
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
    adjusted_receipt_ids = {
        str(action["structured_action"].get("rule_check_receipt_action_id") or "")
        for action in actions_by_id.values()
        if isinstance(action.get("structured_action"), dict)
        and action["structured_action"].get("type")
        in {DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT}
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
        and receipt_id not in (finalized_receipt_ids or set())
        and receipt_id not in adjusted_receipt_ids
        and push_allowed_for_result(receipt["structured_action"])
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
            "requested_scene_ids": requested_scene_introduction_ids(structured),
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
    finalized_receipt_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    closed_receipt_ids: set[str] = set(finalized_receipt_ids or ())
    for action in actions:
        structured = action.get("structured_action")
        if not isinstance(structured, dict) or structured.get("type") not in {
            INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
            DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
            DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
            COMPANION_RELIEF_RECEIPT,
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
            or structured.get("companion_choice") == "delegate"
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
            or str(roll.get("outcome") or "") not in {
                "failure", "success", "hard_success", "extreme_success",
            }
        ):
            continue
        roll_total = int(roll.get("total") or 0)
        target_value = int(structured.get("required_target", structured.get("target_value")) or 0)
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
                "base_value": int(structured.get("target_value") or 0),
                "luck_cost": luck_cost,
                "current_luck": current_luck,
                "affordable": current_luck >= luck_cost,
            }
        )
    return opportunities


def _render_investigator_development_controls(
    *,
    session_id: str,
    viewer_id: str,
    view: dict[str, Any],
    own_character_state: dict[str, Any],
) -> str:
    phase = view.get("active_development_phase") or {}
    state_version = int(view.get("state_version") or 0)
    marks = [mark for mark in own_character_state.get("skill_development_marks") or [] if isinstance(mark, dict)]

    def shown(value: Any) -> str:
        return "—" if value is None else str(value)

    history = [
        f"{record.get('skill_name') or '技能'} {shown(record.get('skill_before'))} → {shown(record.get('skill_after'))}"
        + (f"，理智 +{record['sanity_recovered']}" if record.get("sanity_recovered") else "")
        for record in list(reversed(own_character_state.get("skill_development_history") or []))[:5]
    ] + [
        f"幸运 {shown(record.get('luck_before'))} → {shown(record.get('luck_after'))}"
        for record in list(reversed(own_character_state.get("luck_recovery_history") or []))[:3]
    ]
    history_html = (
        '<h3>最近的成长</h3><ul class="meta-list">' + "".join(f"<li>{escape(item)}</li>" for item in history) + "</ul>"
        if history else ""
    )
    if phase.get("status") != "open":
        names = "、".join(str(mark.get("skill_name") or "技能") for mark in marks)
        waiting = (
            f"<p>打了勾的技能：<strong>{escape(names)}</strong></p>" if names else "<p>还没有打勾的技能。</p>"
        )
        return (
            '<section id="investigator-development-phase">' + waiting
            + '<p class="helper">掷骰成功过的技能会打勾。等主持人开始幕间成长，就能试着提高它们。</p>'
            + history_html + "</section>"
        )
    if viewer_id not in {str(value) for value in phase.get("eligible_actor_ids") or []}:
        return '<section id="investigator-development-phase"><p>这次幕间成长没有你的份。</p></section>'
    base = f"/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/development"
    version = f'<input type="hidden" name="expected_state_version" value="{state_version}" />'
    forms = "".join(
        f"""
        <form method="post" action="{base}/skill" class="list-card form-stack">
          {version}<input type="hidden" name="skill_name" value="{escape(str(mark.get('skill_name') or ''), quote=True)}" />
          <h3>{escape(str(mark.get('skill_name') or '技能'))} {escape(shown(mark.get('marked_skill_value')))}</h3>
          <button class="button-button secondary" type="submit">掷成长骰</button>
        </form>
        """
        for mark in marks
    )
    luck_done = viewer_id in {str(value) for value in phase.get("luck_recovery_completed_actor_ids") or []}
    if phase.get("luck_recovery_enabled") and not luck_done:
        forms += f"""
          <form method="post" action="{base}/luck" class="list-card form-stack">{version}
            <h3>幸运 {escape(shown(own_character_state.get('current_luck')))}</h3>
            <p class="helper">掷出的数比现在的幸运高，就恢复 1D10 点。</p>
            <button class="button-button secondary" type="submit">掷幸运恢复</button>
          </form>
        """
    return (
        '<section id="investigator-development-phase">'
        f"<p>{escape(str(phase.get('interval_label') or '幕间成长'))}。掷出的数比技能高，技能就会提高。</p>"
        f'<div class="surface-grid">{forms}</div>'
        + ("" if forms else "<p>你的都做完了。</p>") + history_html + "</section>"
    )


def _render_investigator_skill_form(
    *,
    session_id: str,
    viewer_id: str,
    skill_options: list[tuple[str, int]],
    session_status: str,
    state_version: int,
    player_turn_token: str | None,
    block_reason: str | None,
) -> str:
    if not skill_options:
        return '<p class="empty">人物卡上还没有技能。</p>'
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
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <label>
          技能
          <select name="skill_name" required><option value="" selected disabled>请选择技能</option>{options}</select>
        </label>
        <label>
          奖惩骰（主持人说有才选）
          <select name="dice_modifier">
            <option value="normal">没有</option>
            <option value="bonus_1">1 个奖励骰</option>
            <option value="bonus_2">2 个奖励骰</option>
            <option value="penalty_1">1 个惩罚骰</option>
            <option value="penalty_2">2 个惩罚骰</option>
          </select>
        </label>
        <p class="helper">这次掷骰会记在你刚才的行动下。没有行动时，只有你和主持人看得到结果。</p>
        <button class="button-button secondary" type="submit">掷骰</button>
      </form>
    """


def _render_investigator_combined_skill_form(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    player_turn_token: str | None,
    block_reason: str | None,
    pending_prompt: dict[str, Any] | None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束。</p>'
    if session_status != SessionStatus.ACTIVE.value:
        return '<p class="empty">团在进行中才能做组合检定。</p>'
    if pending_prompt is None:
        return (
            '<p class="empty">现在没有组合检定。</p>'
        )
    if block_reason:
        return f'<p class="empty">{escape(block_reason)}</p>'
    prompt_action_id = escape(
        str(pending_prompt.get("action_id") or ""),
        quote=True,
    )
    source_text = escape(
        _excerpt(pending_prompt.get("source_action_text"), limit=220)
        or "你的行动"
    )
    skill_summary = "、".join(
        f"{item.get('skill_name') or '技能'} {item.get('skill_value') or '—'}"
        for item in pending_prompt.get("skill_results") or []
        if isinstance(item, dict)
    )
    mode_label = (
        "有一项成功就行"
        if pending_prompt.get("resolution_mode")
        == CombinedSkillCheckResolutionMode.ANY_SUCCESS.value
        else "每一项都要成功"
    )
    modifier_label = _combined_skill_modifier_display(
        bonus_dice=int(pending_prompt.get("bonus_dice") or 0),
        penalty_dice=int(pending_prompt.get("penalty_dice") or 0),
    )
    return f"""
      <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/combined-skill-check">
        <input type="hidden" name="combined_skill_prompt_action_id" value="{prompt_action_id}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
        {
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <p>你的行动：{source_text}</p>
        <p><strong>{escape(skill_summary or '—')}</strong></p>
        <p>{escape(mode_label)} · {escape(modifier_label)}</p>
        <p class="helper">只掷一次，用同一个数去比每项技能。</p>
        <button class="button-button secondary" type="submit">掷骰</button>
      </form>
    """


def _render_investigator_opposed_check_form(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    player_turn_token: str | None,
    block_reason: str | None,
    pending_prompt: dict[str, Any] | None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束。</p>'
    if session_status != SessionStatus.ACTIVE.value:
        return '<p class="empty">团在进行中才能做对抗检定。</p>'
    if pending_prompt is None:
        return (
            '<p class="empty">现在没有对抗检定。</p>'
        )
    if block_reason:
        return f'<p class="empty">{escape(block_reason)}</p>'
    prompt_action_id = escape(
        str(pending_prompt.get("action_id") or ""),
        quote=True,
    )
    actor_modifier = _combined_skill_modifier_display(
        bonus_dice=int(pending_prompt.get("actor_bonus_dice") or 0),
        penalty_dice=int(pending_prompt.get("actor_penalty_dice") or 0),
    )
    opponent_modifier = _combined_skill_modifier_display(
        bonus_dice=int(pending_prompt.get("opponent_bonus_dice") or 0),
        penalty_dice=int(pending_prompt.get("opponent_penalty_dice") or 0),
    )
    return f"""
      <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/opposed-check">
        <input type="hidden" name="opposed_check_prompt_action_id" value="{prompt_action_id}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version), quote=True)}" />
        {
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <p><strong>你的目标：</strong>{escape(_excerpt(pending_prompt.get('source_action_text') or pending_prompt.get('actor_goal'), limit=220) or '你的行动')}</p>
        <p><strong>对手目标：</strong>{escape(_excerpt(pending_prompt.get('opponent_goal'), limit=220) or '—')}</p>
        <p>{escape(str(pending_prompt.get('actor_check_label') or '—'))} {escape(str(pending_prompt.get('actor_target_value') or '—'))}（{escape(actor_modifier)}） vs {escape(str(pending_prompt.get('opponent_label') or '—'))} {escape(str(pending_prompt.get('opponent_target_value') or '—'))}（{escape(opponent_modifier)}）</p>
        <p class="helper">双方各掷一次，先比成功等级，再比数值。都一样就是僵持。不能孤注一掷。</p>
        <button class="button-button secondary" type="submit">掷骰</button>
      </form>
    """


def _render_investigator_attribute_form(
    *,
    session_id: str,
    viewer_id: str,
    attribute_options: list[tuple[str, str, int]],
    session_status: str,
    state_version: int,
    player_turn_token: str | None,
    block_reason: str | None,
) -> str:
    if not attribute_options:
        return '<p class="empty">人物卡上还没有属性。</p>'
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
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        <label>
          属性
          <select name="attribute_name">{options}</select>
        </label>
        <label>
          奖惩骰（主持人说有才选）
          <select name="dice_modifier">
            <option value="normal">没有</option>
            <option value="bonus_1">1 个奖励骰</option>
            <option value="bonus_2">2 个奖励骰</option>
            <option value="penalty_1">1 个惩罚骰</option>
            <option value="penalty_2">2 个惩罚骰</option>
          </select>
        </label>
        <p class="helper">这次掷骰会记在你刚才的行动下。没有行动时，只有你和主持人看得到结果。</p>
        <button class="button-button secondary" type="submit">掷骰</button>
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
                <button class="button-button secondary" type="submit">花 {escape(str(item.get('luck_cost') or 0))} 点幸运</button>
              </form>
            """
        elif not affordable:
            action_html = (
                '<p class="empty">幸运不够。</p>'
            )
        cards.append(
            f"""
            <article class="list-card">
              <h3>{escape(str(item.get('check_label') or '检定'))}差一点没过</h3>
              <p>掷出 {escape(str(item.get('roll_total') or '—'))}，需要 {escape(str(item.get('required_target') or item.get('target_value') or '—'))} 以下。
                花 {escape(str(item.get('luck_cost') or 0))} 点幸运就能通过，你现在有 {escape(str(current_luck))} 点。</p>
              <p class="helper">花了幸运，这次就不能再孤注一掷。</p>
              {action_html}
            </article>
            """
        )
    return f'<section id="investigator-luck-spend-control" class="card-list">{"".join(cards)}</section>' if cards else ""


def _render_investigator_push_check_controls(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    workflow: dict[str, list[dict[str, Any]]],
    block_reason: str | None = None,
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
    if session_status != SessionStatus.COMPLETED.value and not block_reason:
        request_cards = "".join(
            f"""
            <article class="list-card">
              <h3>{escape(str(item.get('check_label') or '检定'))}失败了，要再冒一次险吗？</h3>
              <p>换一种更危险的办法，可以请主持人允许你孤注一掷重掷一次。再失败，后果会更严重。</p>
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
          <h3>{escape(str((item.get('receipt') or {}).get('check_label') or '检定'))}：等主持人决定能不能孤注一掷</h3>
          <p>你说：{escape(str(item.get('justification') or '—'))}</p>
        </article>
        """
        for item in pending_requests
    )
    authorization_cards = "".join(
        f"""
        <article class="list-card">
          <h3>{escape(str((item.get('receipt') or {}).get('check_label') or '检定'))}：可以孤注一掷了</h3>
          <p><strong>如果再失败：</strong>{escape(str(item.get('failure_consequence') or '—'))}</p>
          <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/push-check-authorizations/{escape(str(item.get('authorization_action_id') or ''), quote=True)}/execute">
            <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
            <button class="button-button secondary" type="submit">孤注一掷</button>
          </form>
        </article>
        """
        for item in pending_authorizations
        if session_status != SessionStatus.COMPLETED.value and not block_reason
    )
    cards = request_cards + waiting_cards + authorization_cards
    return f'<section id="investigator-push-check-control" class="card-list">{cards}</section>' if cards.strip() else ""


def _render_investigator_clue_share_controls(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    participants: list[dict[str, Any]],
    visible_clues: list[dict[str, Any]],
    known_scenes: list[dict[str, Any]],
    workflow: dict[str, list[dict[str, Any]]],
    retry: InvestigatorClueShareRequest | None = None,
) -> str:
    participant_by_id = _participant_map(participants)
    viewer = participant_by_id.get(viewer_id) or {}
    human_requester = str(viewer.get("kind") or "") == "human"
    active = session_status == SessionStatus.ACTIVE.value
    scene_options = investigator_clue_share_scene_options(known_scenes)
    forms: list[str] = []
    if human_requester and active:
        for clue in visible_clues:
            clue_id = str(clue.get("clue_id") or "")
            if retry is not None and clue_id != retry.clue_id:
                continue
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
            target_ids = {str(participant.get("actor_id") or "") for participant in target_participants}
            selected_targets = set(retry.target_actor_ids) if retry is not None else set()
            selected_scenes = set(retry.requested_scene_introduction_ids or ()) if retry is not None else set()
            scope_changed = bool(selected_targets - target_ids or selected_scenes - scene_options.keys())
            if scope_changed:
                selected_targets.clear()
                selected_scenes.clear()
            retry_hint = (
                '<p class="notice">有人或地点变了，请重新勾选。</p>'
                if scope_changed else ""
            )
            scene_selector = render_investigator_clue_share_scene_options(scene_options, selected=selected_scenes)
            note = escape((retry.share_note or "") if retry is not None else "")
            target_controls = "".join(
                f"""
                <label class="checkbox-row">
                  <input type="checkbox" name="share_target__{escape(str(participant.get('actor_id') or ''), quote=True)}" value="true"{' checked' if participant.get('actor_id') in selected_targets else ''} />
                  <span>{escape(str(participant.get('display_name') or participant.get('actor_id') or '调查员'))}</span>
                </label>
                """
                for participant in target_participants
            )
            forms.append(
                f"""
                <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/clue-share-requests" class="list-card form-stack">
                  <input type="hidden" name="clue_id" value="{escape(clue_id, quote=True)}" />
                  <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
                  <h3>{escape(str(clue.get('title') or '未命名线索'))}</h3>
                  <p>{escape(_excerpt(clue.get('text'), limit=180))}</p>
                  {retry_hint}
                  <fieldset>
                    <legend>告诉谁</legend>
                    {target_controls}
                  </fieldset>
                  {scene_selector}
                  <label>怎么分享（可不写）<textarea name="share_note" rows="2" maxlength="300" placeholder="例如：我把账页摊在桌上，指出签名和潮痕。">{note}</textarea></label>
                  <button class="button-button secondary" type="submit">分享（主持人同意后对方才看到）</button>
                </form>
                """
            )

    def requested_places(item: dict[str, Any]) -> str:
        ids = item.get("requested_scene_ids")
        labels = [scene_options[ref] for ref in ids or [] if ref in scene_options]
        if labels:
            return '<p>顺便介绍地点：' + escape('、'.join(labels)) + '</p>'
        return ''

    pending_cards = "".join(
        f"""
        <article class="list-card">
          <div class="list-head">
            <h4>{escape(str(item.get('clue_title') or '未命名线索'))}</h4>
            <span class="tag warn">等主持人同意</span>
          </div>
          <p>分享给{escape('、'.join(str((participant_by_id.get(str(actor_id)) or {}).get('display_name') or actor_id) for actor_id in item.get('target_actor_ids') or []) or '未指定')}</p>
          {requested_places(item)}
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
            <span class="tag {'success' if item.get('decision') == 'approve' else 'warn'}">{'分享了' if item.get('decision') == 'approve' else '没有分享'}</span>
          </div>
          {f"<p>主持人：{escape(str(item.get('keeper_note')))}</p>" if item.get('keeper_note') else ''}
        </article>
        """
        for item in (workflow.get("decided_requests") or [])[-6:]
        if str(item.get("actor_id") or "") == viewer_id
        or viewer_id in {str(actor_id) for actor_id in item.get("target_actor_ids") or []}
    )
    if not human_requester:
        availability = '<p class="empty">由主持人来分享。</p>'
    elif not active:
        availability = '<p class="empty">开场之后才能分享。</p>'
    elif not forms:
        availability = '<p class="empty">你没有只有自己知道的线索。</p>'
    else:
        availability = "".join(forms)
    return f'<div id="investigator-clue-share-control" class="card-list">{availability}{pending_cards}{decision_cards}</div>'


def _render_clue_share_recheck(
    service: SessionService, request: Request, session_id: str, viewer_id: str,
    submission: InvestigatorClueShareRequest,
) -> HTMLResponse | None:
    access = request.app.state.session_role_access
    if session_role_from_request(request, access, session_id) != viewer_id:
        return None
    try:
        session, view = service.get_investigator_workspace(session_id, viewer_id=viewer_id)
    except StoredSessionUnreadable:
        raise
    except (LookupError, PermissionError, ValueError):
        return None
    if session_role_from_request(request, access, session_id) != viewer_id:
        return None
    payload = view.model_dump(mode="json")
    scenario = payload.get("scenario") or {}
    body = _page_head(
        eyebrow="玩家页",
        title="重新看线索分享",
        summary="情况有变，刚才没有发出去。看一眼再决定要不要分享。",
        actions=[("返回我的页面", investigator_href(session_id, viewer_id), "ghost")],
    )
    if (viewer_id, submission.clue_id) in missing_copies(session):
        body += "<p>请先找回这份原件，再分享完整资料。</p>"
    else:
        body += _render_investigator_clue_share_controls(
            session_id=session_id, viewer_id=viewer_id, session_status=payload["session_status"],
            state_version=payload["state_version"], participants=payload["participants"],
            visible_clues=scenario.get("clues") or [], known_scenes=scenario.get("scenes") or [],
            workflow={}, retry=submission,
        )
    response = render_web_app_shell(
        title="重新看线索分享",
        sidebar_html=render_investigator_sidebar(
            session_id=session_id, viewer_id=viewer_id, view=payload, active_section="investigator",
        ),
        body_html=body,
        status_code=status.HTTP_409_CONFLICT,
    )
    response.headers.update({"Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "same-origin"})
    return response


def _render_investigator_san_form(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    pending_prompt: dict[str, Any] | None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束。</p>'
    if session_status != SessionStatus.ACTIVE.value:
        return '<p class="empty">团在进行中才能做理智检定。</p>'
    if pending_prompt is None:
        return (
            '<p class="empty">现在没有理智检定。</p>'
        )
    source_label = escape(str(pending_prompt.get("source_label") or "未命名来源"))
    success_loss = escape(str(pending_prompt.get("success_loss") or "0"))
    failure_loss = escape(str(pending_prompt.get("failure_loss") or "0"))
    prompt_action_id = escape(str(pending_prompt.get("action_id") or ""), quote=True)
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/san-check">
        <input type="hidden" name="san_check_prompt_action_id" value="{prompt_action_id}" />
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
        <p>{source_label}</p>
        <p>成功损失 {success_loss} 点理智，失败损失 {failure_loss} 点。</p>
        <button class="button-button secondary" type="submit">掷理智检定</button>
      </form>
    """


def _render_investigator_first_aid_form(
    *,
    session_id: str,
    viewer_id: str,
    target_options: list[tuple[str, str]],
    skill_options: list[tuple[str, int]],
    session_status: str,
    state_version: int,
    combat_action: dict[str, Any] | None = None,
    block_reason: str | None = None,
) -> str:
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束。</p>'
    if block_reason:
        return f'<p class="helper">{escape(block_reason)} 你现在不能给别人急救，但队友可以救你。</p>'
    if not skill_options:
        return '<p class="empty">你的人物卡上没有急救或医学。</p>'
    if combat_action and combat_action.get("blocked_reason"):
        return f'<p class="helper">{escape(str(combat_action["blocked_reason"]))}</p>'
    if not target_options:
        return '<p class="empty">身边没有需要急救的同伴。</p>'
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
        <input type="hidden" name="expected_state_version" value="{state_version}">
        <div class="field-grid">
          <label>
            救谁
            <select name="first_aid_target_actor_id" required>{target_html}</select>
          </label>
          <label>
            用什么技能
            <select name="first_aid_skill_name" required>{skill_html}</select>
          </label>
        </div>
        <p class="helper">濒死的人只能先用急救。在战斗里急救会用掉这一轮。</p>
        <button class="button-button secondary" type="submit">急救</button>
      </form>
    """


def _own_turn(view: dict[str, Any], viewer_id: str) -> dict[str, Any]:
    """This player's unanswered action, the roll made for it, and whether the Keeper is writing the result."""
    turn = view.get("player_turn_status") or {}
    pending = [action for action in turn.get("pending_actions") or [] if isinstance(action, dict)]
    action = next((item for item in reversed(pending) if str(item.get("actor_id") or "") == viewer_id), None)
    action_id = str((action or {}).get("action_id") or turn.get("own_pending_action_id") or "")
    checks = [
        receipt["structured_action"] for receipt in turn.get("rule_check_receipts") or []
        if isinstance(receipt, dict) and isinstance(receipt.get("structured_action"), dict)
    ]
    return {
        "action": action, "action_id": action_id,
        "check": next((check for check in reversed(checks)
                       if action_id and str(check.get("source_player_action_id") or "") == action_id), None),
        "being_written": action_id in {str(item) for item in turn.get("pending_draft_source_ids") or []},
        "teammates": [item for item in pending if str(item.get("actor_id") or "") != viewer_id],
    }


def _action_block_reason(view: dict[str, Any], *, viewer_id: str) -> str | None:
    if (view.get("player_turn_status") or {}).get("own_pending_action_count", 0) > 1:
        return "你有几条行动都在等结果。请先和主持人说好先处理哪一条。"
    if ((view.get("participant_attendance") or {}).get(viewer_id) or {}).get("status") == "absent":
        return "你现在是缺席状态。请先让主持人恢复你的在场状态。"
    turn = _own_turn(view, viewer_id)
    if not turn["action_id"]:
        return None
    return "主持人正在写你这次行动的结果。" if turn["being_written"] else "你的行动已经交给主持人，等结果出来再写下一个。"


def _rule_check_block_reason(view: dict[str, Any], *, viewer_id: str) -> str | None:
    if view.get("active_check_block_reason"):
        return str(view["active_check_block_reason"])
    if (view.get("player_turn_status") or {}).get("own_pending_action_count", 0) > 1:
        return "你有好几条行动在等结果，先和主持人说好处理哪一条。"
    combat = view.get("combat_context") or {}
    if combat.get("status") == "active" and viewer_id in (combat.get("participant_actor_ids") or []):
        return "战斗中想做别的事，先写下来。轮到你时，主持人会告诉你要不要掷骰。"
    chase = view.get('chase_context') or {}
    if (chase.get('rules_profile') == 'positioned_coc7'
            and chase.get('status') in {'setup', 'active', 'awaiting_keeper_resolution'}
            and viewer_id not in (chase.get('withdrawn_actor_ids') or [])
            and (chase.get('quarry_id') == viewer_id or any(e.get('actor_id') == viewer_id for e in chase.get('pursuers') or []))):
        return "追逐中想做别的事，先写下来。轮到你时，主持人会告诉你要花几个行动点、要不要掷骰。"
    if any(p["structured_action"].get("target_actor_id") == viewer_id
           for p in (view.get("player_turn_status") or {}).get("ordinary_check_prompts") or []):
        return "主持人已经指定了要掷什么，请用上面的“掷骰”。"
    turn = _own_turn(view, viewer_id)
    if turn["being_written"]:
        return "主持人正在写结果，不用再掷了。"
    if turn["check"] is not None:
        return "已经掷过了，等主持人说结果。"
    return None


def _render_investigator_free_action_form(
    *,
    session_id: str,
    viewer_id: str,
    session_status: str,
    state_version: int,
    player_turn_token: str | None,
    block_reason: str | None,
    npc_conversations: list[dict[str, Any]] | None = None,
    present_npcs: list[dict[str, Any]] | None = None,
    clues: list[dict[str, Any]] | None = None,
    case_history: list[dict[str, Any]] | None = None,
    archived_clue_key: str | None = None,
    private_action: bool = False,
    draft_text: str = "",
    own_seat: bool = False,
    known_travel_scenes: list[dict[str, Any]] | None = None,
    current_scene_id: str = "",
) -> str:
    if session_status == SessionStatus.PLANNED.value:
        return (
            '<p class="empty">还没开场，等主持人开始。</p>'
        )
    if session_status == SessionStatus.COMPLETED.value:
        return '<p class="empty">本局已结束。</p>'
    if session_status == SessionStatus.PAUSED.value:
        return '<p class="empty">本局暂停中，等主持人继续。</p>'
    if block_reason:
        return f'<p class="empty">{escape(block_reason)}</p>'
    return f"""
      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/action" class="form-stack">
        <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
        {
            f'<input type="hidden" name="expected_player_turn_token" value="{escape(player_turn_token, quote=True)}" />'
            if player_turn_token
            else ''
        }
        {render_private_addresses(npc_conversations or [], present={n["npc_id"] for n in (present_npcs or []) if n.get("present_in_scene")})}
        <label>
          <strong>写下你的行动</strong>
          <textarea id="investigator-action-text" name="action_text" rows="4" maxlength="1200" required placeholder="例如：我蹲下来顺着湿脚印检查石阶，看它在哪里断掉。">{escape(draft_text)}</textarea>
        </label>
        {render_action_extras([
            render_travel_request_selector(known_travel_scenes or [], current_scene_id=current_scene_id),
            render_npc_conversation_action_selector(npc_conversations or []),
            render_clue_action_selector(clues or [], npcs=present_npcs or []),
            render_archived_clue_selector(
                case_history or [], archive_href=investigator_href(session_id, viewer_id) + '/case-history',
                selected_key=archived_clue_key),
            render_pledge_selector(present_npcs or []) if own_seat else '',
        ], expanded=archived_clue_key is not None)}
        <label class="checkbox-line">
          <input type="checkbox" name="private_action" value="true"{' checked' if private_action else ''} />
          只让主持人知道（不勾选时，同一地点的队友也看得到）
        </label>
        <button class="button-button" type="submit">交给主持人</button>
      </form>
    """


def _render_investigator_turn_status(
    view: dict[str, Any],
    *,
    viewer_id: str,
) -> str:
    session_status = str(view.get("session_status") or view.get("status") or SessionStatus.PLANNED.value)
    if session_status != SessionStatus.ACTIVE.value:
        return render_investigator_lifecycle_next_action(
            viewer_id=viewer_id, view=view, card_id="investigator-turn-status",
        )
    conflict_html = render_pending_declaration_conflict(view, viewer_id)
    if conflict_html:
        return conflict_html
    events = [
        event
        for event in view.get("visible_events") or []
        if isinstance(event, dict)
    ]
    turn = _own_turn(view, viewer_id)
    own_rule_check_copy = ""
    if rule_payload := turn["check"]:
        effective_total, effective_outcome = _effective_rule_check_display(rule_payload)
        own_rule_check_copy = (
            f'<p><strong>{escape(str(rule_payload.get("check_label") or "检定"))}</strong> '
            f'{escape(str(effective_total))}/{escape(str(rule_payload.get("target_value") or "—"))} · '
            f'{escape(_roll_outcome_label(effective_outcome))}{escape(required_difficulty_copy(rule_payload))}</p>'
        )
    if (own_current_action := turn["action"]) is not None:
        citation = ""
        if thread := own_current_action.get("observation_thread"):
            url = investigator_href(str(view["session_id"]), viewer_id) + "/consultations#" + thread
            citation = f'<p><a href="{escape(url)}">看你引用的对照记录</a></p>'
        return render_player_note(
            "investigator-turn-status",
            "主持人正在写结果" if turn["being_written"] else "主持人收到你的行动了",
            str(own_current_action.get("text") or ""),
            render_pending_travel_reference(own_current_action) + citation + own_rule_check_copy,
        )
    own_declaration_ids = {
        str((event.get("structured_payload") or {}).get("authoritative_action_id") or "")
        for event in events if event.get("event_type") == "player_action" and event.get("actor_id") == viewer_id
        and (event.get("structured_payload") or {}).get("type") == "free_text_action"
    } - {""}
    said: list[dict[str, Any]] = []
    # Everything the Keeper has said since this player last wrote something, newest last.
    for event in reversed(events):
        payload = event.get("structured_payload") or {}
        if (event.get("actor_id") == viewer_id and payload.get("type") == PLAYER_DECLARATION_WITHDRAWAL
                and payload.get("source_player_action_id") in own_declaration_ids):
            if not said:
                return render_player_note("investigator-turn-status", "行动已撤回", "可以重新写一个。")
            break
        if str(payload.get("authoritative_action_id") or "") in own_declaration_ids or len(said) == 3:
            break
        if is_keeper_speech(event):
            said.insert(0, event)
    names = _participant_map([item for item in view.get("participants") or [] if isinstance(item, dict)])
    teammates = "、".join(dict.fromkeys(
        str((names.get(str(event.get("actor_id") or "")) or {}).get("display_name") or "队友")
        for event in turn["teammates"]
    ))
    teammate_note = f'<p class="helper">{escape(teammates)}已经行动了，等你。</p>' if teammates else ""
    if not said:
        return f'<div id="investigator-turn-status">{teammate_note}</div>' if teammate_note else ""
    words = "".join(
        f'<p class="preserve-lines">{escape(str(event.get("text") or ""))}</p>'
        + (f'<p class="helper">{escape(cost)}</p>'
           if (cost := no_roll_action_cost_copy(event.get("structured_payload") or {})) else "")
        for event in said
    )
    return render_player_note("investigator-turn-status", "主持人说", "", words + teammate_note, tone="success")


def _render_investigator_inventory_summary(own_character_state: dict[str, Any]) -> str:
    inventory = [str(item) for item in own_character_state.get("inventory") or [] if str(item).strip()]
    items = "".join(f"<li>{escape(item)}</li>" for item in inventory)
    return f"""
      <section id="investigator-inventory-summary" class="surface">
        <h2>随身物品</h2>
        {f'<ul class="meta-list">{items}</ul>' if items else '<p class="empty">身上没有带东西。</p>'}
        <p class="helper">想拿、用、丢或给别人什么，写在行动里。</p>
      </section>
    """


def _render_investigator_case_memory(
    own_character_state: dict[str, Any],
    *, archive_href: str | None = None,
) -> str:
    history = [
        memory
        for memory in own_character_state.get("case_memory_history") or []
        if isinstance(memory, dict)
    ]
    if not history:
        return ""
    return f"""
      <article id="investigator-case-memory" class="investigator-first-turn-card">
        <p>只有你自己当时知道的事。</p>
        <div class="card-list">{_render_case_memory_cards(history, limit=8, include_source_recap_link=False)}</div>
        {f'<a class="button-link ghost" href="{escape(archive_href, quote=True)}">查看全部往期案件（{len(history)} 场）</a>' if archive_href else ''}
      </article>
    """


def _render_investigator_financial_summary(own_character_state: dict[str, Any]) -> str:
    finance = own_character_state.get("financial_state")
    if not isinstance(finance, dict):
        return """
          <section id="investigator-financial-summary" class="surface"><h2>钱和财产</h2>
            <p>主持人还没看过你的信用评级。</p></section>
        """
    purchases = [item for item in finance.get("purchase_history") or [] if isinstance(item, dict)]
    purchase_items = "".join(
        f"<li>{escape(str(item.get('item_name') or '一件东西'))} · "
        f"{escape(format_usd_cents(int(item.get('price_cents') or 0)))}"
        f"{'（日常开销，没扣现金）' if item.get('resolution') == 'within_living_standard' else ''}</li>"
        for item in reversed(purchases[-5:])
    )
    assets = format_usd_cents(
        int(finance.get("other_assets_cents") or 0), open_ended=bool(finance.get("other_assets_open_ended")),
    )
    facts = "".join(f"<span>{label} <b>{escape(str(value))}</b></span>" for label, value in (
        ("现金", format_usd_cents(int(finance.get("current_cash_cents") or 0))),
        ("其他资产", assets),
        ("平时消费", format_usd_cents(int(finance.get("spending_level_cents") or 0))),
        ("信用评级", finance.get("credit_rating") or 0),
    ))
    return f"""
      <section id="investigator-financial-summary" class="surface">
        <h2>钱和财产</h2>
        <p class="case-facts">{facts}</p>
        {f'<h3>最近买的</h3><ul class="meta-list">{purchase_items}</ul>' if purchase_items else ''}
        <p class="helper">想买东西就告诉主持人。</p>
      </section>
    """


def _render_investigator_known_npcs(view: dict[str, Any]) -> str:
    canonical = view.get("canonical_projection") or {}
    gaps = personal_gaps(view.get("visible_npc_conversations") or [])
    known_npcs = [
        npc
        for npc in canonical.get("npcs") or []
        if isinstance(npc, dict) and npc.get("known_to_investigators")
    ]
    cards = []
    for npc in known_npcs:
        gap = gaps.get(npc.get("npc_id"))
        recognition = (f'<p><strong>{RECOGNITION_LABELS[gap["recognition"]["kind"]]}</strong> · '
                       '只有你和主持人知道。</p>') if gap else ""
        name = str(npc.get("name") or "没有名字的人物")
        role = str(npc.get("role") or "")
        stance = str(npc.get("stance") or "态度还不明确")
        personal = (
            '<p class="meta-line" style="overflow-wrap:anywhere"><strong>对你的态度</strong> · '
            f'{escape(npc["personal_stance"])}</p>'
        ) if npc.get("personal_stance") else ""
        presence = '<span class="tag success">就在这里</span>' if npc.get("present_in_scene") else ""
        last_seen_title = npc.get("last_seen_scene_title")
        last_seen = (
            f'<p class="meta-line">上次见到是在{escape(str(last_seen_title))}</p>'
            if not npc.get("present_in_scene") and last_seen_title
            else ""
        )
        combat_condition = (
            f'<p class="meta-line">看上去：{escape(npc_condition_label(npc.get("combat_status")))}</p>'
            if npc.get("combat_capable") and npc.get("combat_status") in {NpcCombatStatus.WOUNDED.value, NpcCombatStatus.DEFEATED.value}
            else ""
        )
        maneuver_effects = [
            effect
            for effect in npc.get("fighting_maneuver_effects") or []
            if isinstance(effect, dict)
        ]
        maneuver_condition = ""
        if maneuver_effects:
            effect_items = "".join(
                "<li>"
                f"{escape(str(effect.get('effect_label') or effect.get('effect') or '战技状态'))}"
                + (
                    f" · {escape(str(effect.get('subject_label')))}"
                    if effect.get("subject_label")
                    else ""
                )
                + (
                    " · 下一次近战骰有 1 个惩罚骰"
                    if int(effect.get("next_melee_penalty_dice_remaining") or 0)
                    else ""
                )
                + "</li>"
                for effect in maneuver_effects
            )
            maneuver_condition = (
                f'<ul class="meta-list">{effect_items}</ul>'
            )
        cards.append(
            f"""
            <article class="list-card investigator-known-npc-card">
              <div class="list-head"><h3>{escape(name)}</h3>{presence}</div>
              <p>{escape(role)}</p>
              <p class="meta-line">态度：{escape(npc_attitude_text(stance))}</p>
              {recognition}
              {personal}
              {last_seen}
              {combat_condition}
              {maneuver_condition}
            </article>
            """
        )
    return (
        ("".join(cards) or '<p class="empty">还没有见过什么人。</p>')
        + render_visible_npc_conversations(view.get("visible_npc_conversations") or [], view=view)
    )


def _render_investigator_attendance_status(*, session_id: str, viewer_id: str, view: dict[str, Any]) -> str:
    attendance = (view.get("participant_attendance") or {}).get(viewer_id) or {}
    if attendance.get("status") != ParticipantAttendanceStatus.ABSENT.value:
        return ""
    proxy_copy = (
        "<p>你不在时，如果有人用扫射攻击你，主持人可以替你决定要不要卧倒。别的都不会替你做。</p>"
        if attendance.get("keeper_npc_sweep_defense_proxy_enabled") else ""
    )
    if view.get("session_status") not in {"active", "paused"}:
        return_status = ""
    elif attendance.get("return_requested_at"):
        return_status = '<p role="status">已经告诉主持人你回来了，等主持人让你归队。</p>'
    elif view.get("attendance_reporting_allowed"):
        href = investigator_href(session_id, viewer_id) + "/attendance-return"
        return_status = f'<div class="toolbar"><a class="button-link" href="{escape(href, quote=True)}">我回来了</a></div>'
    else:
        return_status = "<p>回来后请告诉主持人。</p>"
    return f"""
      <section id="investigator-attendance" class="notice-panel warn">
        <h2>你现在是暂时缺席</h2>
        <p>原因：{escape(str(attendance.get("absence_reason") or "没有写"))}</p>
        {proxy_copy}{return_status}
      </section>
    """


def _render_investigator_location_states(view: dict[str, Any]) -> str:
    states = [
        item
        for item in view.get("visible_location_states") or []
        if isinstance(item, dict)
    ]
    if not states:
        return ""
    cards = "".join(
        f"""
        <article class="list-card investigator-location-state" data-scene-id="{escape(str(state.get('scene_id') or ''), quote=True)}">
          <div class="list-head">
            <h3>{escape(str(state.get('scene_title') or '已知地点'))}</h3>
            <span class="tag success">{escape(_location_access_label(state.get('access_state')))}</span>
          </div>
          <p>{escape(str(state.get('public_summary') or ''))}</p>
        </article>
        """
        for state in states
    )
    return f"""
      <section id="investigator-known-location-states" class="surface">
        <h2>这些地方的情况</h2>
        <div class="card-list">{cards}</div>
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
    notebook_draft: dict[str, str] | None = None,
    notebook_edit_id: str | None = None,
    withdrawal_draft_reason: str | None = None,
    action_draft_text: str | None = None,
    action_draft_private: bool = False,
    archived_clue_key: str | None = None,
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
    rollable_skill_options = [
        (name, value) for name, value in skill_options if value > 0
    ]
    attribute_options = _investigator_attribute_options(participant)
    first_aid_target_options = _investigator_target_options(participants)
    if "first_aid_target_actor_ids" in view:
        first_aid_target_options = [(actor_id, name) for actor_id, name in first_aid_target_options
                                    if actor_id in view["first_aid_target_actor_ids"]]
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
    pending_combined_skill_check_prompt = next(
        (
            prompt
            for prompt in _pending_combined_skill_check_prompt_payloads(
                visible_authoritative_actions
            )
            if prompt.get("target_actor_id") == viewer_id
        ),
        None,
    )
    pending_opposed_check_prompt = next(
        (
            prompt
            for prompt in _pending_opposed_check_prompt_payloads(
                visible_authoritative_actions
            )
            if prompt.get("target_actor_id") == viewer_id
        ),
        None,
    )
    push_check_workflow = _push_check_workflow_payloads(
        visible_authoritative_actions,
        finalized_receipt_ids=set((view.get("player_turn_status") or {}).get("blocked_rule_check_receipt_ids") or []),
    )
    clue_share_workflow = _clue_share_workflow_payloads(
        visible_authoritative_actions
    )
    current_luck = int(own_character_state.get("current_luck") or 0)
    luck_spend_opportunities = _luck_spend_workflow_payloads(
        visible_authoritative_actions,
        current_luck=current_luck,
        finalized_receipt_ids=set((view.get("player_turn_status") or {}).get("blocked_rule_check_receipt_ids") or []),
    )
    state_version = int(view.get("state_version") or 0)
    href = investigator_href(session_id, viewer_id)
    character = participant.get("character") or {}
    turn_tokens = {
        "player_turn_token": str((view.get("player_turn_status") or {}).get("turn_token") or "") or None,
    }
    action_block_reason = _action_block_reason(view, viewer_id=viewer_id)
    check_form = {
        "session_id": session_id, "viewer_id": viewer_id, "session_status": session_status,
        "state_version": state_version, **turn_tokens,
        "block_reason": {
            SessionStatus.PLANNED.value: "开场之后才能掷骰。",
            SessionStatus.PAUSED.value: "主持人继续之后才能掷骰。",
            SessionStatus.COMPLETED.value: "本局已结束。",
        }.get(session_status) or _rule_check_block_reason(view, viewer_id=viewer_id),
    }
    active = session_status == SessionStatus.ACTIVE.value
    sanity_phase = (own_character_state.get("sanity_condition") or {}).get("phase")
    fighting = combat_context.get("status") == CombatStatus.ACTIVE.value
    chasing = (view.get("chase_context") or {}).get("status") in {"setup", "active", "awaiting_keeper_resolution"}
    visible_events = [event for event in reversed(list(view.get("visible_events") or [])) if isinstance(event, dict)]
    known_npcs = _render_investigator_known_npcs(view)
    world_time = _world_time_state(view)

    def tool(title: str, body_html: str, **options: Any) -> str:
        return render_keeper_tool(title, body_html, **options)

    def own_check(anchor: str, title: str, body_html: str) -> str:
        return f'<article id="{anchor}" class="list-card"><h3>{title}</h3>{body_html}</article>'

    # Rolls the Keeper asked for, and second chances after a failed one.
    requested = [
        render_investigator_check_requests(session_id, viewer_id, view),
        own_check("investigator-sanity-check", "理智检定", _render_investigator_san_form(
            session_id=session_id, viewer_id=viewer_id, session_status=session_status,
            state_version=state_version, pending_prompt=pending_san_check_prompt,
        )) if pending_san_check_prompt is not None and sanity_phase != "bout" else "",
        own_check("investigator-combined-check", "组合技能检定", _render_investigator_combined_skill_form(
            **check_form, pending_prompt=pending_combined_skill_check_prompt,
        )) if pending_combined_skill_check_prompt is not None else "",
        own_check("investigator-opposed-check", "对抗检定", _render_investigator_opposed_check_form(
            **check_form, pending_prompt=pending_opposed_check_prompt,
        )) if pending_opposed_check_prompt is not None else "",
        render_investigator_san_int(session_id=session_id, actor_id=viewer_id, view=view),
        render_relief_choices(session_id, viewer_id, view),
        _render_investigator_luck_spend_controls(
            session_id=session_id, viewer_id=viewer_id, session_status=session_status,
            state_version=state_version, current_luck=current_luck, opportunities=luck_spend_opportunities,
        ),
        _render_investigator_push_check_controls(
            session_id=session_id, viewer_id=viewer_id, session_status=session_status,
            state_version=state_version, workflow=push_check_workflow,
            block_reason=view.get("active_check_block_reason"),
        ),
    ]
    asked = [
        (f"ask:{index}", text) for index, text in enumerate(
            ("主持人请你掷骰", "请做理智检定", "请做组合检定", "请做对抗检定", "请做智力检定")) if requested[index].strip()
    ] + [
        (f"turn:{kind}:{state.get('round_number') or state.get('current_round') or ''}", f"{label}轮到你了")
        for kind, label, state, mine in (
            ("combat", "战斗", combat_context, "current_actor_id"),
            ("chase", "追逐", view.get("chase_context") or {}, "current_turn_actor_id"),
        ) if state.get("status") == "active" and state.get(mine) == viewer_id
    ]
    if attacked := unanswered_attack(combat_context, viewer_id):
        asked.append((f"attacked:{attacked.get('created_at') or combat_context.get('round_number')}",
                      f"{attacked.get('npc_display_name') or '对方'}在攻击你"))
    result_html = render_investigator_result(action_result)
    # A running fight or chase sits above everything else: someone may be waiting for an answer.
    held = bool(own_character_state.get("fighting_maneuver_effects"))
    conflict = (
        '<section id="investigator-combat-controls" class="surface keeper-next-step"><h2>战斗</h2>' + render_investigator_combat(
            session_id=session_id, viewer_id=viewer_id, view=view, participant=participant, own_state=own_character_state,
            skills=dict(_investigator_skill_options(participant, own_character_state))) + "</section>"
        if fighting or held else "") + (render_investigator_chase(
            session_id=session_id, viewer_id=viewer_id, view=view, participant=participant,
            skill_options=rollable_skill_options, session_status=session_status) if chasing else "")
    fallen = view.get("fallen_teammates") or []
    can_rescue = bool(
        active and fallen and first_aid_skill_options and not view.get("active_check_block_reason")
        and not (view.get("first_aid_combat_action") or {}).get("blocked_reason"))
    now = (
        (
            render_investigator_head(
                name=viewer_name, occupation=str(character.get("occupation") or ""),
                scenario_title=str((view.get("scenario") or {}).get("title") or ""),
                scene_title=str(current_scene.get("title") or ""),
                time_label=_world_time_label(world_time) if world_time.get("clock_configured") else "",
                session_status=session_status,
            )
            + ("" if result_html else _notice_block(notice))
            + _detail_block(detail, heading="没有完成")
            + result_html
            + _render_investigator_attendance_status(session_id=session_id, viewer_id=viewer_id, view=view)
            + _render_public_scenario_resolution(view.get("scenario_resolution"), include_own_epilogue=True)
            + _render_own_personal_endings(view.get("own_personal_endings") or [])
        )
        + '<div class="content-grid keeper-now"><div>'
        + (
            render_investigator_opening(view)
            + render_scene_card(current_scene)
            + _render_investigator_turn_status(view, viewer_id=viewer_id)
            + render_active_investigator_next_action(viewer_id=viewer_id, view=view)
        )
        + render_requested(requested)
        + conflict
        + (render_player_note("investigator-first-aid-hint", "队友需要急救", extra_html=(
            f'<p>{escape("、".join(fallen))}倒下了。</p>'
            '<div class="toolbar"><a class="button-link" href="#investigator-first-aid">去急救</a></div>'), tone="warn")
           if can_rescue else "")
        + '<section id="investigator-action-tools" class="surface keeper-narration">'
        '<div id="investigator-free-action"><h2>你要做什么</h2>'
        + _render_investigator_free_action_form(
            session_id=session_id, viewer_id=viewer_id, session_status=session_status,
            state_version=state_version, **turn_tokens, block_reason=action_block_reason,
            npc_conversations=view.get("visible_npc_conversations") or [],
            present_npcs=(view.get("canonical_projection") or {}).get("npcs") or [],
            clues=visible_clues, case_history=own_character_state.get("case_memory_history") or [],
            archived_clue_key=archived_clue_key, private_action=action_draft_private, draft_text=action_draft_text or "",
            own_seat=bool(view.get("attendance_reporting_allowed")),
            known_travel_scenes=(view.get("scenario") or {}).get("scenes") or [],
            current_scene_id=str(current_scene.get("scene_id") or ""),
        )
        + "</div>"
        + render_declaration_withdrawal(session_id, viewer_id, view, draft_reason=withdrawal_draft_reason)
        + "</section></div><div>"
        + render_vitals(
            participant, own_character_state, extra_html=render_own_investigator_tracks(view))
        + render_inbox([
            (f'<a class="button-link secondary" href="{escape(href)}/recap#investigator-inserts">'
             f'阅读收到的资料（{view["insert_count"]}）</a>' if view.get("insert_count") else ""),
            view.get("reading_invitations_html", ""), view.get("decision_link", ""), view.get("memory_link", ""),
            view.get("sightings_html", ""), view.get("letters_html", ""), view.get("companion_visits_html", ""),
            view.get("visits_html", ""), view.get("consultation_link", ""), view.get("recovery_html", ""),
            render_reading_hints(view.get("reading_hints", [])), render_midway_letters(view),
        ])
        + (
            '<section id="investigator-recent-visible-events" class="surface"><div class="surface-header">'
            f'<h2>最近发生</h2><a href="{escape(href)}/recap">完整回顾</a></div>'
            + _render_event_cards(visible_events, empty_text="开场之后，这里会留下最近的几件事。", limit=5) + "</section>"
        )
        + "</div></div>"
    )
    marks = len(own_character_state.get("skill_development_marks") or [])
    developing = (view.get("active_development_phase") or {}).get("status") == "open"
    tabs = [
        PageTab("investigator-tools-clues", "线索", (
            render_known_clues(
                visible_clues, recap_href=href + "/recap", handouts=view.get("own_clue_handouts"))
            + tool("把线索分享给队友", _render_investigator_clue_share_controls(
                session_id=session_id, viewer_id=viewer_id, session_status=session_status,
                state_version=state_version, participants=participants,
                visible_clues=[c for c in visible_clues if c.get("clue_id") not in view.get("missing_originals", ())],
                known_scenes=list((view.get("scenario") or {}).get("scenes") or []), workflow=clue_share_workflow,
            ))
            + tool("以前的经历", _render_investigator_case_memory(
                own_character_state, archive_href=href + "/case-history"))
        )),
        PageTab("investigator-tools-world", "人物与地点", (
            (
                f'<section id="investigator-known-npcs" class="surface"><h2>见过的人</h2><div class="card-list">{known_npcs}</div></section>')
            + (
                _render_investigator_location_states(view)
                + render_investigator_places(view, can_plan=active and action_block_reason is None))
        )),
        PageTab("investigator-tools-checks", "检定", (
            '<section id="investigator-own-checks" class="surface"><h2>自己掷骰</h2>'
            + (f'<p class="empty">{escape(str(check_form["block_reason"]))}</p>' if check_form["block_reason"] else (
                "<p>先写你要做什么，再按需要掷骰。大多数时候等主持人开口就行。</p>"
                '<div class="surface-grid"><article class="list-card"><h3>技能检定</h3>'
                + _render_investigator_skill_form(**check_form, skill_options=rollable_skill_options)
                + '</article><article class="list-card"><h3>属性检定</h3>'
                + _render_investigator_attribute_form(**check_form, attribute_options=attribute_options)
                + "</article></div>"))
            + "</section>"
            + '<section id="investigator-first-aid" class="surface"><h2>给队友急救</h2>'
            + _render_investigator_first_aid_form(
                session_id=session_id, viewer_id=viewer_id, target_options=first_aid_target_options,
                skill_options=first_aid_skill_options, session_status=session_status, state_version=state_version,
                combat_action=view.get("first_aid_combat_action"), block_reason=view.get("active_check_block_reason"))
            + "</section>"
            + '<section id="investigator-sanity" class="surface"><h2>理智</h2>'
            + render_sanity_condition(own_character_state.get("sanity_condition"))
            + render_sanity_loss_summary(own_character_state.get("sanity_loss_period"))
            + render_sanity_treatment(own_character_state.get("sanity_treatment")) + "</section>"
        ), 1 if can_rescue else 0),
        PageTab("investigator-tools-sheet", "人物卡", (
            '<section class="surface"><div class="surface-header"><h2>技能与属性</h2>'
            f'<a class="button-link ghost" href="{escape(href)}/character-card">打印或保存人物卡</a></div>'
            + render_skill_table(attribute_options, skill_options)
            + "</section>"
            + (
                '<div class="sheet-belongings"><section class="surface">'
                + render_weapon_inventory(character, own_character_state) + "</section>"
                + _render_investigator_inventory_summary(own_character_state)
                + _render_investigator_financial_summary(own_character_state) + "</div>"
                + render_own_background(view)
                + _render_private_notes(own_private_state, own_character_state))
            + tool("幕间成长", _render_investigator_development_controls(
                session_id=session_id, viewer_id=viewer_id, view=view, own_character_state=own_character_state,
            ), expanded=developing, hint=f"{marks} 项技能打了勾" if marks else "")
            + tool("开团时的约定", render_campaign_settings(view.get("campaign_settings")))
        ), marks if developing else 0),
        PageTab("investigator-tools-notes", "笔记", render_investigator_notebook(
            session_id, viewer_id, view, draft=notebook_draft, edit_note_id=notebook_edit_id)),
    ]
    body = now + render_tabs(
        tabs, group_id="investigator-tools", label="我的资料",
        default=("investigator-tools-notes" if notebook_draft is not None or notebook_edit_id else
                 "investigator-tools-sheet" if developing else "investigator-tools-clues"),
    )
    return render_web_app_shell(
        title=f"{viewer_name} · {(view.get('scenario') or {}).get('title') or '我的团'}",
        sidebar_html=_render_sidebar(
            active_section="investigator",
            session_snapshot=sidebar_snapshot,
            active_viewer_id=viewer_id,
        ),
        body_html=body,
        live=player_table(session_id, viewer_id, view, requested=asked),
    )


def _render_knowledge_index_page(
    *,
    sources: list[dict[str, Any]],
    detail: dict[str, Any] | str | None = None,
    note_values: dict[str, str] | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    body = (
        _page_head(eyebrow="", title="人物卡与资料", summary="所有团共用。人物卡开团时可以直接选用，资料只有主持人看得到。")
        + _detail_block(detail, heading="没有保存")
        + render_library(
            sources, upload_action="/app/knowledge/import-character-sheet-file", note_values=note_values,
        )
    )
    return render_web_app_shell(
        title="人物卡与资料", sidebar_html=_render_sidebar(active_section="knowledge"),
        body_html=body, status_code=status_code,
    )


def _render_app_knowledge_detail_from_service(
    *,
    knowledge_service: KnowledgeService,
    source_id: str,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    back = [("返回人物卡与资料", "/app/knowledge", "ghost")]
    try:
        source = knowledge_service.get_source(source_id)
    except LookupError as exc:
        title, status_code = "找不到这份资料", status.HTTP_404_NOT_FOUND
        body = _page_head(eyebrow="", title=title, summary="它可能不在这份存档里。", actions=back) + _detail_block(
            explain(exc))
    else:
        is_card = source.source_kind == KnowledgeSourceKind.CHARACTER_SHEET
        title = source.source_title_zh or "未命名资料"
        body = (
            _page_head(eyebrow="", title=title, summary="", actions=back)
            + (f'<p class="notice success" role="status">{escape(notice)}</p>' if notice else "")
            + _detail_block(detail)
            + (render_character_card(source) if is_card else render_note_editor(source.model_dump(mode="json")))
        )
    return render_web_app_shell(
        title=title, sidebar_html=_render_sidebar(active_section="knowledge"),
        body_html=body, status_code=status_code,
    )


def _render_recap_page(*, session_id: str, snapshot: dict[str, Any]) -> HTMLResponse:
    title = str((snapshot.get("scenario") or {}).get("title") or "未命名的团")
    body = (
        _page_head(
            eyebrow="公开回顾",
            title=title,
            summary="只写全桌都知道的事，可以放心投屏或念给大家听。私下的经过不会出现在这里。",
            actions=[
                ("回到主持台", f"/app/sessions/{session_id}/keeper", "secondary"),
                ("完整记录（只有主持人看得到）", keeper_history_href(session_id), "ghost"),
            ],
        )
        + _render_public_campaign_continuity(snapshot)
        + _render_public_recap_human_surface(snapshot=snapshot)
        + render_record_downloads(session_id)
    )
    return render_web_app_shell(
        title=f"{title} · 回顾",
        sidebar_html=_render_sidebar(active_section="recap", session_snapshot=snapshot),
        body_html=body,
    )


def _render_app_keeper_from_service(
    *,
    service: SessionService,
    session_id: str,
    follow_up_form_values: Mapping[str, str] | None = None,
    objective_form_values: Mapping[str, str] | None = None,
    environmental_damage_values: Mapping[str, str] | None = None,
    campaign_reference_feedback: bool = False,
    local_llm_service: LocalLLMService | None = None,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
    status_code: int = status.HTTP_200_OK,
    receipt_action_id: str | None = None,
    receipt_event_id: str | None = None,
    receipt_event_kind: str = "scene_transition",
    receipt_review_audit_id: str | None = None,
    npc_registration_values: Mapping[str, str] | None = None,
    npc_schedule_values: Mapping[str, str] | None = None,
    timed_plot_values: Mapping[str, str] | None = None,
    npc_investigation_values: Mapping[str, str] | None = None,
) -> HTMLResponse:
    try:
        session, keeper_view, checkpoints, warnings = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        return _render_cannot_open(exc, section="keeper", title="打不开主持台")
    snapshot = session.model_dump(mode="json")
    snapshot["personal_epilogue_available"] = service.can_deliver_personal_epilogues(session_id)
    snapshot["personal_npc_attitudes"] = session.personal_npc_attitudes()
    snapshot["personal_attitude_controls"] = keeper_attitude_controls(session)
    if service.has_role_isolation(session_id):
        snapshot["recognition_controls"] = keeper_recognition(session)
        snapshot["encounter_controls"] = keeper_encounters(session)
    snapshot["private_listener_choices"] = private_listener_choices(session)
    cues = approach_cues(session)
    snapshot["npc_approach_html"] = render_npc_approaches(session, cues)
    snapshot["npc_approach_pause"] = next_approach_pause(cues)
    snapshot["midway_choices"] = midway_choices(session)
    snapshot["midway_reply_blockers"] = reply_blockers(session)
    snapshot["departure_warnings"] = departure_warnings(session)
    snapshot["npc_partner_blockers"] = {
        p.plan_id: reason for p in session.scenario.npc_investigation_plans
        if p.partner_id and (reason := partner_blocker(session, p))
    }
    snapshot["active_partner_blockers"] = {
        t.task_id: reason for t in session.npc_investigations
        if t.status == "pending" and t.partner_id and (reason := partner_blocker(session, t))
    }
    snapshot["npc_search_agenda"] = {
        row.plan.plan_id: {"priority": row.priority, "reason": row.reason, "blocker": row.blocker}
        for row in next_searches(session)
    }
    if priority_stop := next_priority_stop(session):
        snapshot["npc_priority_stop"] = asdict(priority_stop)
    if joint_ids := joint_searches(session):
        snapshot["joint_search_ids"] = sorted(joint_ids)
        snapshot["joint_pause_minutes"] = next_joint_pause(session)
    snapshot["resume_blockers"] = {
        t.task_id: resume_blocker(session, t) for t in session.npc_investigations if t.status == "suspended"
    }
    snapshot["authored_clue_handouts"] = authored_clue_handouts(session.scenario)
    offers = page_offers(session)
    isolated = service.has_role_isolation(session_id)
    if isolated and (session.status != SessionStatus.COMPLETED or session.personal_memories):
        snapshot["memory_link"] = memory_link(session, f"/app/sessions/{quote(session_id, safe='')}/keeper")
    if session.npc_schedule:
        snapshot["schedule_audiences"] = scheduled_audiences(session, isolated=isolated)
    snapshot["handout_delivery_html"] = render_delivery_controls(session, protected=isolated, offers=offers)
    if isolated:
        snapshot["visits_notice_html"], snapshot["visits_html"] = keeper_visits(session)
        snapshot["sightings_notice_html"], snapshot["sightings_html"] = keeper_moments(session)
        snapshot["npc_letter_controls"] = keeper_letters(session, npc_investigation_values or {})
        snapshot.update(keeper_visit_controls(session, npc_investigation_values or {}))
    if isolated and session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        snapshot["pairing_notice_html"] = render_pairing_notice(offers)
        snapshot["recovery_notice_html"], snapshot["recovery_html"] = keeper_recovery(session)
        snapshot["missing_originals"] = list(missing_copies(session))
        snapshot["consultations_notice_html"], snapshot["consultations_html"] = keeper_consultations(session)
    snapshot["player_turn_status"] = _player_turn_status_payload(session)
    snapshot['pending_attack_cancellation_choices'] = pending_attack_choices(session)
    snapshot['npc_attack_cancellation_choices'] = npc_attack_cancellation_choices(session)
    snapshot['unopposed_npc_attack_choices'] = unopposed_attack_choices(session)
    snapshot['defense_blocked_actor_ids'] = [p.actor_id for p in session.participants
                                            if active_defense_block_reason(session, p.actor_id)]
    snapshot['recovery_caregiver_blocked_actor_ids'] = [p.actor_id for p in session.participants
                                                     if active_check_block_reason(session, p.actor_id)]
    if session.status == SessionStatus.COMPLETED:
        snapshot["follow_up_sessions"] = [
            {"session_id": child.session_id, "title": child.scenario.title}
            for child in service.list_follow_up_sessions(session_id)
        ]
        snapshot["follow_up_unavailable"] = not snapshot["follow_up_sessions"] and service.has_follow_up_session(session_id)
    snapshot["combat_rescue_actor_ids"] = list(combat_rescue_candidates(
        session, session.combat_context.current_actor_id or "",
    )) if session.combat_context is not None else []
    if receipt_action_id is not None:
        action_result = _saved_gameplay_receipt(
            [action.model_dump(mode="json") for action in keeper_view.visible_authoritative_actions],
            action_id=receipt_action_id, kind="keeper_narration", state_version=session.state_version,
        )
        if action_result is not None:
            action_result["payload"]["track_receipt"] = keeper_track_receipt(session, receipt_action_id)
        if action_result is None:
            notice = "这条记录已经不在了，以现在的状态为准。"
    if receipt_review_audit_id is not None:
        action_result = saved_review_receipt(session, receipt_review_audit_id)
        notice = (action_result["payload"]["message"] if action_result is not None else
                  "这条记录已经不在了，以现在的状态为准。")
    if receipt_event_id is not None:
        events = [event.model_dump(mode="json") for event in keeper_view.visible_events]
        if receipt_event_kind in KEEPER_COMBAT_RECEIPTS:
            action_result = _saved_combat_receipt(
                events, event_id=receipt_event_id, result=receipt_event_kind,
            )
        elif receipt_event_kind in KEEPER_CONTROL_RECEIPTS:
            action_result = _saved_keeper_control_receipt(
                events, event_id=receipt_event_id, result=receipt_event_kind,
            )
            if action_result is not None and receipt_event_kind in {"keeper-clue-discovery-recorded", "clue-share-approved"}:
                from_share = receipt_event_kind == "clue-share-approved"
                action_result["payload"]["clue_share_receipt"] = from_share
                action_result["payload"]["discovery_route_introductions_html"] = (
                    render_discovery_route_introductions(session, receipt_event_id, from_share=from_share)
                )
        else:
            receipt_builder = (_saved_wound_treatment_receipt if receipt_event_kind == "wound_treatment" else _saved_conflict_control_receipt
                               if receipt_event_kind == "conflict_control" else _saved_scene_transition_receipt)
            action_result = receipt_builder(events, event_id=receipt_event_id)
        if action_result is None:
            notice = "这条记录已经不在了，以现在的状态为准。"
    if session.status == SessionStatus.COMPLETED and service.knowledge_repository is not None:
        snapshot["follow_up_character_options"] = list_imported_character_options(
            KnowledgeService(service.knowledge_repository),
        )
    response = _render_keeper_workspace_page(
        session_id=session_id,
        split_navigation=split_link(session),
        follow_up_form_values=follow_up_form_values,
        objective_form_values=objective_form_values,
        environmental_damage_values=environmental_damage_values,
        campaign_reference_feedback=campaign_reference_feedback,
        snapshot=snapshot,
        keeper_view=keeper_view.model_dump(mode="json"),
        checkpoints=[checkpoint.model_dump(mode="json") for checkpoint in checkpoints],
        warnings=[warning.model_dump(mode="json") for warning in warnings],
        local_ai_ready=bool(local_llm_service is not None and local_llm_service.enabled),
        san_aftermath_suggestions=service.get_keeper_san_aftermath_suggestions(session=session),
        notice=notice,
        detail=detail,
        action_result=action_result,
        npc_registration_values=npc_registration_values,
        npc_schedule_values=npc_schedule_values,
        timed_plot_values=timed_plot_values,
        npc_investigation_values=npc_investigation_values,
    )
    if npc_schedule_values or timed_plot_values or npc_investigation_values:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "same-origin"
    response.status_code = status_code
    return response


def _render_app_recap_from_service(*, service: SessionService, session_id: str) -> HTMLResponse:
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        return _render_cannot_open(exc, section="recap")
    return _render_recap_page(session_id=session_id, snapshot=session.model_dump(mode="json"))


def _load_investigator_web_view(
    service: SessionService, session_id: str, viewer_id: str, *, include_clue_handouts: bool = False,
    include_case_archive: bool = False,
) -> dict[str, Any]:
    session, scoped_view = service.get_investigator_workspace(session_id, viewer_id=viewer_id)
    view = scoped_view.model_dump(mode="json")
    view["own_clue_handouts"] = investigator_clue_handouts(session, actor_id=viewer_id)
    if include_case_archive and (state := session.character_states.get(viewer_id)) is not None:
        view["own_case_archive"] = [memory.model_dump(mode="json") for memory in state.case_memory_history]
    if service.can_deliver_personal_epilogues(session_id):
        offers = page_offers(session, reader=viewer_id)
        if session.handout_changes:
            view["recovery_html"] = investigator_recovery(session, viewer_id)
            view["missing_originals"] = [key for actor, key in missing_copies(session) if actor == viewer_id]
        inserts = received_pages(session, actor_id=viewer_id)
        view["visits_html"], has_findings = investigator_visits(session, viewer_id)
        view["sightings_html"], view["sightings_recap"] = investigator_moments(session, viewer_id)
        view["consultation_link"] = consultation_link(
            session, viewer_id, investigator_href(session_id, viewer_id),
            observations=has_findings or bool(view["sightings_html"]) or any(page.observations for page in inserts.values()),
        )
        if link := decision_link(session, viewer_id, investigator_href(session_id, viewer_id)):
            view["decision_link"] = link
        if viewer_id in session.personal_memories:
            view["memory_link"] = memory_link(session, investigator_href(session_id, viewer_id), viewer_id)
        if session.npc_investigations:
            view["letters_html"], view["letters_recap"] = investigator_letters(session, viewer_id)
            view["companion_visits_html"], view["companion_visits_recap"] = investigator_visits_from_npcs(session, viewer_id)
            view["midway_reply_controls"] = personal_reply_controls(session, viewer_id, investigator_href(session_id, viewer_id))
        if invitations := render_reading_invitations(session, viewer_id, offers):
            view["reading_invitations_html"] = invitations
        if hints := investigator_reading_hints(session, viewer_id, offers):
            view["reading_hints"] = hints
        if inserts:
            view["insert_count"] = sum(len(item.observations) or 1 for item in inserts.values())
            if include_clue_handouts:
                view["received_inserts"] = inserts
                view["reading_pair_notes"] = personal_pair_notes(session, viewer_id, offers)
        view["own_personal_endings"] = [
            receipt.narration for (actor, _), receipt in investigator_personal_ending_choices(session).items()
            if actor == viewer_id
        ]
    view["active_check_block_reason"] = active_check_block_reason(session, viewer_id)
    view['active_action_block_reason'] = active_action_block_reason(session, viewer_id)
    view['active_defense_block_reason'] = active_defense_block_reason(session, viewer_id)
    view["player_turn_status"] = _player_turn_status_payload(session, viewer_id=viewer_id)
    here = investigator_scene(session, viewer_id).scene_id
    beside = [
        (person, session.character_states[person.actor_id]) for person in session.participants
        if person.actor_id != viewer_id and person.actor_id in session.character_states
        and investigator_scene(session, person.actor_id).scene_id == here
    ]
    view["first_aid_target_actor_ids"] = [
        person.actor_id for person, state in beside
        if not state.death_confirmed and (state.is_dying or state.current_hit_points < person.character.max_hit_points)
    ]
    # Anyone in the room can see that a teammate is on the floor.
    view["fallen_teammates"] = [
        person.display_name for person, state in beside
        if not state.death_confirmed and not state.is_stable and (state.is_dying or state.current_hit_points == 0)
    ]
    try:
        view["first_aid_combat_action"] = {"required": first_aid_combat_action(session, viewer_id)}
    except ValueError as exc:
        view["first_aid_combat_action"] = {"blocked_reason": str(exc)}
    own_state = session.character_states.get(viewer_id)
    if own_state is None:
        view["first_aid_combat_action"] = {"blocked_reason": "伤势记录缺了，请主持人检查存档。"}
    elif (own_state.current_hit_points == 0 or own_state.is_unconscious
            or own_state.is_dying or own_state.death_confirmed):
        view["first_aid_combat_action"] = {"blocked_reason": "你现在动不了，不能救人。"}
    return view


def _render_app_investigator_from_service(
    *,
    service: SessionService,
    session_id: str,
    viewer_id: str,
    notice: str | None = None,
    detail: dict[str, Any] | str | None = None,
    action_result: dict[str, Any] | None = None,
    status_code: int = status.HTTP_200_OK,
    notebook_draft: dict[str, str] | None = None,
    notebook_edit_id: str | None = None,
    withdrawal_draft_reason: str | None = None,
    action_draft_text: str | None = None,
    action_draft_private: bool = False,
    archived_clue_key: str | None = None,
    receipt_action_id: str | None = None,
    receipt_kind: str = "player_action",
    receipt_event_id: str | None = None,
    receipt_event_kind: str = "attack-declared",
    attendance_reporting_allowed: bool = False,
) -> HTMLResponse:
    try:
        view = _load_investigator_web_view(service, session_id, viewer_id)
    except StoredSessionUnreadable:
        raise
    except (LookupError, ValueError, PermissionError) as exc:
        return _render_cannot_open(exc, section="investigator", title="打不开调查员页", status_code=_exception_status_code(exc))
    if attendance_reporting_allowed:
        view["attendance_reporting_allowed"] = True
    if receipt_action_id is not None:
        action_result = _saved_gameplay_receipt(
            view.get("visible_authoritative_actions") or [], action_id=receipt_action_id,
            kind=receipt_kind, state_version=view["state_version"], actor_id=viewer_id,
        )
        if action_result is None:
            notice = "这条记录已经不在了，以现在的状态为准。"
    elif receipt_event_id is not None:
        action_result = _INVESTIGATOR_EVENT_RECEIPTS[receipt_event_kind](
            view.get("visible_events") or [], event_id=receipt_event_id, actor_id=viewer_id,
        )
        if action_result is None:
            notice = "这条记录已经不在了，以现在的状态为准。"
    response = _render_investigator_workspace_page(
        session_id=session_id,
        viewer_id=viewer_id,
        view=view,
        notice=notice,
        detail=detail,
        action_result=action_result,
        notebook_draft=notebook_draft,
        notebook_edit_id=notebook_edit_id,
        withdrawal_draft_reason=withdrawal_draft_reason,
        action_draft_text=action_draft_text,
        action_draft_private=action_draft_private,
        archived_clue_key=archived_clue_key,
    )
    response.status_code = status_code
    return response


@router.get("/", include_in_schema=False)
def web_app_root() -> RedirectResponse:
    return RedirectResponse(url="/app/sessions", status_code=status.HTTP_303_SEE_OTHER)


def _own_scenarios(request: Request) -> list[SavedScenarioWorkCopy]:
    token = writer_token(request)
    return request.app.state.scenario_workcopy_service.list(token) if token else []


def _own_scenario(request: Request, template_id: str) -> ScenarioAuthoringDraft | None:
    """A scenario written in this browser, chosen on the new-campaign page as ``draft:<id>``."""
    if not template_id.startswith(DRAFT_PREFIX):
        return None
    saved = request.app.state.scenario_workcopy_service.get(writer_token(request), template_id.removeprefix(DRAFT_PREFIX))
    try:
        return parse_draft(dict(saved.content.fields))
    except ValueError as exc:
        raise ValueError(f"《{saved.title}》还没写完：" + " ".join(item.text for item in problems(exc)[:3])) from exc


@router.get("/setup", response_class=HTMLResponse)
def web_app_setup(
    request: Request,
    playtest_group: str | None = None,
    investigator_1_source_id: str | None = None,
    scenario_template: str | None = None,
    sample: str | None = None,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    form_values = default_setup_form_values()
    form_values["scenario_template"] = SETUP_SCENARIOS[0].template_id
    selected_template = normalize_form_text(scenario_template) or ""
    own = _own_scenarios(request)
    if find_setup_scenario(selected_template) or selected_template in {f"{DRAFT_PREFIX}{item.draft_id}" for item in own}:
        form_values["scenario_template"] = selected_template
    if sample == "1":
        return render_web_app_shell(
            title="先试玩看看", sidebar_html=_render_sidebar(active_section="setup"),
            body_html=_page_head(eyebrow="", title="先试玩看看", summary="人物和剧本都替你准备好了。")
            + render_sample_start(start_request_id=uuid4().hex))
    normalized_group = normalize_form_text(playtest_group)
    if normalized_group:
        form_values["playtest_group"] = normalized_group
    selected_character_source = normalize_form_text(investigator_1_source_id)
    if selected_character_source:
        form_values["investigator_source_ids"][0] = selected_character_source
    return _render_setup_page(
        form_values=form_values,
        imported_character_options=list_imported_character_options(
            knowledge_service
        ),
        own_scenarios=own,
    )


@router.post("/setup", response_class=HTMLResponse)
async def web_app_create_session(
    request: Request,
    service: SessionService = Depends(get_session_service),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    raw_form = await read_form_payload(request, unique=CAMPAIGN_FORM_FIELDS)
    form = normalize_setup_form_values(raw_form)
    try:
        template_id = str(form.get("scenario_template") or "")
        chosen, written = find_setup_scenario(template_id), _own_scenario(request, template_id)
        era = chosen.era if chosen else written.suggested_campaign_era if written else None
        start_request = build_setup_request(
            resolve_campaign_choices(form, scenario_era=era),
            scenario=written.compile(str(form.get("start_request_id") or "")) if written else None,
        )
        start_request, protected = prepare_session_role_start(
            request=request, service=service, start_request=start_request
        )
        response = service.start_session(start_request)
        page = RedirectResponse(
            url=f"/app/sessions/{response.session_id}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
        if not protected:
            return page
        return set_session_role_cookie(
            page,
            access=request.app.state.session_role_access,
            request=request,
            session_id=response.session_id,
            role="keeper",
            secure=request.url.scheme == "https",
        )
    except (ValidationError, ConflictError, LookupError, PermissionError, ValueError) as exc:
        return _render_setup_page(
            own_scenarios=_own_scenarios(request),
            form_values=form,
            imported_character_options=list_imported_character_options(
                knowledge_service
            ),
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/sessions", response_class=HTMLResponse)
def web_app_sessions(
    request: Request,
    service: SessionService = Depends(get_session_service),
    history_section: str = "",
    history_group: str = "",
    history_page: int = 1,
    done: str = "",
) -> HTMLResponse:
    directories = session_directories(request, service)
    return _render_sessions_page(
        sessions=directories.keeper, unreadable_session_ids=directories.unreadable_keeper_ids,
        investigator_sessions=directories.investigator, keeper_actions=directories.keeper_actions,
        history_section=history_section, history_group=history_group, history_page=history_page,
        notice=RESULT_MESSAGES.get(done),
    )


@router.get("/groups/{group_name}", response_class=HTMLResponse)
def web_app_group(
    group_name: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    sessions = [
        session.model_dump(mode="json")
        for session in visible_keeper_sessions(request, service)
        if _group_label(session.playtest_group, empty_label="") == group_name
    ]
    return _render_group_page(group_name=group_name, sessions=sessions)


@router.post("/sessions/{session_id}/delete", response_class=HTMLResponse)
def web_app_delete_session(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    try:
        service.delete_session(session_id)
    except (LookupError, ConflictError) as exc:
        return web_app_session_overview(session_id, request, service, problem=str(explain(exc)),
                                        status_code=_exception_status_code(exc))
    return _redirect_with_result("/app/sessions", result="session-deleted")


@router.get("/sessions/{session_id}", response_class=HTMLResponse)
def session_overview(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    return web_app_session_overview(session_id, request, service)


def web_app_session_overview(
    session_id: str, request: Request, service: SessionService, *, problem: str = "", status_code: int = 200,
) -> HTMLResponse:
    try:
        snapshot = service.snapshot_session(session_id)
    except LookupError as exc:
        return _render_cannot_open(exc, section="sessions")
    access = request.app.state.session_role_access
    role_codes = {
        str(person.get("actor_id")): access.code_for(session_id, str(person.get("actor_id")))
        for person in snapshot.get("participants") or []
        if person.get("kind") == "human"
    } if access.is_protected(session_id) else {}
    return _render_session_overview_page(session_id=session_id, snapshot=snapshot, role_codes=role_codes,
                                         problem=problem, status_code=status_code)


def _render_session_reentry_page(*, invalid_code: bool = False) -> HTMLResponse:
    response = render_web_app_shell(
        title="用加入码入团",
        sidebar_html=render_investigator_directory_sidebar(),
        body_html=render_session_reentry(invalid_code=invalid_code)
        + '<p><a href="/app/">回到首页</a></p>',
        status_code=403 if invalid_code else 200,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.get("/join", response_class=HTMLResponse)
def web_app_session_reentry() -> HTMLResponse:
    return _render_session_reentry_page()


@router.post("/join", response_class=HTMLResponse)
async def web_app_session_reentry_submit(
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    code = str(form.get("code") or "").strip()
    access = request.app.state.session_role_access
    session_id = await run_in_threadpool(access.find_join_session, code)
    if session_id is None:
        return _render_session_reentry_page(invalid_code=True)
    response = await run_in_threadpool(_join_session_with_code, session_id, request, service, code)
    return response if response.status_code == 303 else _render_session_reentry_page(invalid_code=True)


def _render_session_join_page(
    session_id: str,
    *,
    invalid_code: bool = False,
    current_role: str | None = None,
    login_marker: str = "",
    left: bool = False,
    player_only: bool = False,
    can_continue: bool = False,
) -> HTMLResponse:
    join_href = f"/app/sessions/{quote(session_id, safe='')}/join"
    current_access = ""
    if current_role:
        destination = (
            f"/app/sessions/{quote(session_id, safe='')}/keeper"
            if current_role == "keeper"
            else f"/app/sessions/{quote(session_id, safe='')}/investigator/{quote(current_role, safe='')}"
        )
        current_access = f"""
          <section class="surface" id="current-session-role">
            <h2>你已经在这一团里{'（主持人）' if current_role == 'keeper' else ''}</h2>
            <a class="button-link" href="{escape(destination, quote=True)}">回到我的页面</a>
            <form method="post" action="{escape(join_href, quote=True)}" class="form-stack">
              <input type="hidden" name="intent" value="logout" />
              <input type="hidden" name="expected_role" value="{escape(current_role, quote=True)}" />
              <input type="hidden" name="login_marker" value="{escape(login_marker, quote=True)}" />
              <button class="button-button secondary" type="submit">退出</button>
            </form>
            <p class="helper">只退出这个浏览器，存档不受影响。</p>
          </section>
        """
    body = (
        _page_head(
            eyebrow="",
            title="入座",
            summary="向主持人要你自己的加入码。每位玩家用自己的设备或浏览器。",
            actions=[] if player_only else [("返回首页", "/app/", "ghost")],
        )
        + (
            '<p class="notice warn">加入码不对，或不是这个团的。请再问主持人。</p>'
            if invalid_code
            else ""
        )
        + ('<p class="notice">已退出。存档不受影响，用加入码可以再进来。</p>' if left else "")
        + current_access
        + f"""
        <section class="surface">
          <form method="post" action="{escape(join_href, quote=True)}" class="form-stack">
            <label>加入码
              <input name="code" type="password" autocomplete="off" minlength="64" maxlength="64" required />
            </label>
            <button class="button-button" type="submit">入座</button>
          </form>
          <p class="helper">{"如果浏览器提示证书不受信任，请不要输入加入码。" if player_only else "主持人自己的加入码不要发给玩家。"}</p>
        </section>
        """
    )
    if can_continue:
        body += f"""
          <section class="surface" id="continue-investigator-seat">
            <h2>继续我原来的调查员</h2>
            <p>你上一场的调查员可以直接接着玩这一场。</p>
            <form method="post" action="{escape(join_href, quote=True)}">
              <button class="button-button" name="intent" value="continue-previous" type="submit">进入我的下一场</button>
            </form>
          </section>
        """
    response = render_web_app_shell(
        title="入座",
        sidebar_html=render_investigator_directory_sidebar() if player_only else _render_sidebar(active_section="sessions"),
        body_html=body,
        status_code=status.HTTP_403_FORBIDDEN if invalid_code else status.HTTP_200_OK,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def _continuing_investigator_login(
    session_id: str, request: Request, service: SessionService,
) -> tuple[str, str] | None:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id):
        return None
    try:
        child = service.repository.get(session_id)
        continuity = child.continuity if child is not None else None
        if child is None or child.session_id != session_id or continuity is None or not continuity.previous_browser_join_allowed:
            return None
        previous = continuity.previous_session_id
        actor = previous_session_role_for_join(request, access, session_id=session_id, previous_session_id=previous)
        if actor is None or actor == "keeper" or actor not in continuity.carried_actor_ids:
            return None
        source = service.repository.get(previous)
        if (source is None or source.session_id != previous or session_id != deterministic_follow_up_session_id(source)
                or project_investigator_follow_up(source, child, actor) is None):
            return None
        # Rotation must not let an older browser obtain the replacement credential.
        issued_code = access.initial_code_for(session_id, actor)
        return (actor, issued_code) if access.verify_code(session_id, actor, issued_code) else None
    except (LookupError, StoredSessionUnreadable, ValueError):
        return None


@router.get("/sessions/{session_id}/join", response_class=HTMLResponse)
def web_app_session_join(
    session_id: str,
    request: Request,
    left: str | None = None,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id):
        return render_message_page("这个加入码用不了，请向主持人要一份新的。", status_code=404)
    role = session_role_from_request(request, access, session_id)
    player_only = getattr(request.state, "investigator_guest", False)
    marker = hashlib.sha256(session_role_cookie_value(request, session_id).encode()).hexdigest()
    return _render_session_join_page(session_id, current_role=None if player_only and role == "keeper" else role,
                                     login_marker=marker, left=left == "1", player_only=player_only,
                                     can_continue=_continuing_investigator_login(session_id, request, service) is not None)


@router.post("/sessions/{session_id}/join", response_class=HTMLResponse)
async def web_app_session_join_submit(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    player_only = getattr(request.state, "investigator_guest", False)
    if not access.is_protected(session_id):
        return render_message_page("这个加入码用不了，请向主持人要一份新的。", status_code=404)
    form = await read_form_payload(request)
    if form.get("intent") == "continue-previous":
        login = (await run_in_threadpool(_continuing_investigator_login, session_id, request, service)
                 if set(form) == {"intent"} else None)
        if login is None:
            return _render_session_join_page(session_id, invalid_code=True, player_only=player_only)
        actor, issued_code = login
        return set_session_role_cookie(
            RedirectResponse(investigator_href(session_id, actor), status_code=303),
            access=access, request=request, session_id=session_id, role=actor,
            secure=request.url.scheme == "https", issued_code=issued_code,
        )
    if form.get("intent") == "logout":
        role = session_role_from_request(request, access, session_id)
        marker = hashlib.sha256(session_role_cookie_value(request, session_id).encode()).hexdigest()
        submitted_marker = str(form.get("login_marker") or "")
        if not role or (player_only and role == "keeper") or form.get("expected_role") != role or not re.fullmatch(r"[0-9a-f]{64}", submitted_marker) or not hmac.compare_digest(marker, submitted_marker):
            return render_message_page("身份刚刚变了，没有退出。请刷新后再看。", status_code=409)
        response = RedirectResponse(f"/app/sessions/{quote(session_id, safe='')}/join?left=1", status_code=303)
        clear_session_role_cookie(response, request=request, access=access, session_id=session_id)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
    code = str(form.get("code") or "")[:129].strip()
    return await run_in_threadpool(_join_session_with_code, session_id, request, service, code)


def _join_session_with_code(
    session_id: str, request: Request, service: SessionService, code: str,
) -> Response:
    access = request.app.state.session_role_access
    player_only = getattr(request.state, "investigator_guest", False)
    recovering_unreadable_session = False
    try:
        snapshot = service.snapshot_session(session_id)
    except (LookupError, ValueError):
        if player_only or not access.verify_code(session_id, "keeper", code):
            return _render_session_join_page(session_id, invalid_code=True, player_only=player_only)
        role = "keeper"
        recovering_unreadable_session = True
    else:
        investigator_ids = [
            str(participant.get("actor_id"))
            for participant in snapshot.get("participants") or []
            if participant.get("kind") == "human"
        ]
        role = access.match_join_code(session_id, code, investigator_ids)
    if role is None or (player_only and role == "keeper"):
        return _render_session_join_page(session_id, invalid_code=True, player_only=player_only)
    destination = (
        f"/app/sessions/{quote(session_id, safe='')}/keeper"
        if role == "keeper"
        else f"/app/sessions/{quote(session_id, safe='')}/investigator/{quote(role, safe='')}"
    )
    if recovering_unreadable_session:
        destination = autosaves_href(session_id)
    return set_session_role_cookie(
        RedirectResponse(destination, status_code=status.HTTP_303_SEE_OTHER),
        access=access,
        request=request,
        session_id=session_id,
        role=role,
        secure=request.url.scheme == "https",
        issued_code=code,
    )


@router.get("/sessions/{session_id}/access", response_class=HTMLResponse)
def web_app_session_access(
    session_id: str,
    request: Request,
    protected_copy: str | None = None,
    access_updated: str | None = None,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    access = request.app.state.session_role_access
    try:
        snapshot = service.snapshot_session(session_id)
    except LookupError:
        return render_message_page("找不到这个团，它可能已经删掉了。", status_code=404)
    if not access.is_protected(session_id):
        can_copy = not access.protected_session_ids() or has_local_keeper_access(
            request, access
        )
        return _render_legacy_session_access_page(session_id, can_copy=can_copy)
    people = [("keeper", str(snapshot.get("keeper_name") or "主持人"))] + [
        (str(person.get("actor_id")), str(person.get("display_name") or "调查员"))
        for person in snapshot.get("participants") or [] if person.get("kind") == "human"
    ]
    body = (
        _page_head(
            eyebrow="", title="加入码", summary="每人一个，私下发给本人。换了设备或浏览器，用它就能回来。",
            actions=[("返回主持台", f"/app/sessions/{session_id}/keeper", "ghost")],
        )
        + (_notice_block("新的团建好了，以后用这个。原来的团还在。") if protected_copy == "1" else "")
        + (_notice_block("换好了，旧的加入码已经失效。") if access_updated == "1" else "")
        + render_access_codes(session_id, [(who, name, access.code_for(session_id, who)) for who, name in people])
    )
    response = render_web_app_shell(
        title="加入码",
        sidebar_html=_render_sidebar(active_section="keeper"),
        body_html=body,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.post("/sessions/{session_id}/access/rotate", response_class=HTMLResponse)
async def web_app_rotate_session_role(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    if session_role_from_request(request, access, session_id) != "keeper":
        return render_message_page("只有主持人能换加入码。", status_code=403)
    form = await read_form_payload(request)
    try:
        snapshot = service.snapshot_session(session_id)
    except LookupError:
        return render_message_page("找不到这个团，它可能已经删掉了。", status_code=404)
    roles = {"keeper", *(str(p.get("actor_id")) for p in snapshot.get("participants") or [] if p.get("kind") == "human")}
    role = form.get("role") or ""
    expected = form.get("expected_code") or ""
    if role not in roles or form.get("revoke_confirmed") != "true" or not re.fullmatch(r"[0-9a-f]{64}", expected):
        return render_message_page("加入码没有换。请回到邀请页，选好是谁的再换。", status_code=400)
    try:
        replacement = await run_in_threadpool(access.rotate_code, session_id, role, expected)
    except ValueError:
        return render_message_page("加入码刚刚已经换过了，没有再换一次。", status_code=409,
                                   links=(("看最新的加入码", f"/app/sessions/{quote(session_id, safe='')}/access"),))
    response = RedirectResponse(f"/app/sessions/{quote(session_id, safe='')}/access?access_updated=1", status_code=303, headers=headers)
    if role == "keeper":
        set_session_role_cookie(response, access=access, request=request, session_id=session_id, role=role,
                                secure=request.url.scheme == "https", issued_code=replacement)
    return response


def _render_legacy_session_access_page(
    session_id: str,
    *,
    can_copy: bool,
    error: str | None = None,
) -> HTMLResponse:
    copy_href = f"/app/sessions/{quote(session_id, safe='')}/access/protected-copy"
    warning = (
        '<p class="notice warn">请先用主持人的加入码打开你的团，再来复制。</p>'
        if not can_copy
        else ""
    )
    form = (
        f"""
        <form method="post" action="{escape(copy_href, quote=True)}" class="form-stack">
          <input type="hidden" name="copy_confirmed" value="true" />
          <button class="button-button" type="submit">复制成新团</button>
        </form>
        """
        if can_copy
        else ""
    )
    body = (
        _page_head(
            eyebrow="",
            title="这个旧团没有加入码",
            summary="这台电脑上的人都能直接打开它，包括主持人才能看的内容。",
            actions=[("返回主持台", f"/app/sessions/{session_id}/keeper", "ghost")],
        )
        + (f'<p class="notice warn">{escape(error)}</p>' if error else "")
        + f"""
        <section class="surface">
          <h2>复制成有加入码的新团</h2>
          <p>进度全部带过去，主持人和每位调查员各有一个加入码。原来的团不会动。</p>
          {warning}{form}
        </section>
        """
    )
    response = render_web_app_shell(
        title="这个旧团没有加入码",
        sidebar_html=_render_sidebar(active_section="keeper"),
        body_html=body,
        status_code=status.HTTP_400_BAD_REQUEST if error else status.HTTP_200_OK,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.post("/sessions/{session_id}/access/protected-copy", response_class=HTMLResponse)
async def web_app_legacy_session_protected_copy(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if access.is_protected(session_id):
        return RedirectResponse(
            f"/app/sessions/{quote(session_id, safe='')}/access",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if access.protected_session_ids() and not has_local_keeper_access(request, access):
        return render_message_page("请先用你主持的某个团的加入码进入。", status_code=403)
    try:
        snapshot = service.snapshot_session(session_id)
    except LookupError:
        return render_message_page("找不到这个团，它可能已经删掉了。", status_code=404)
    form = await read_form_payload(request)
    if normalize_form_text(form.get("copy_confirmed")) != "true":
        return _render_legacy_session_access_page(
            session_id,
            can_copy=True,
            error="请先勾选确认。",
        )
    try:
        new_session_id = reserve_restored_session_role(request)
        copied = service.import_session(snapshot, new_session_id=new_session_id)
    except (ValidationError, ConflictError, ValueError):
        return _render_legacy_session_access_page(
            session_id,
            can_copy=True,
            error="复制不了这个团，原来的团没有动。",
        )
    return set_session_role_cookie(
        RedirectResponse(
            f"/app/sessions/{quote(copied.new_session_id, safe='')}/access?protected_copy=1",
            status_code=status.HTTP_303_SEE_OTHER,
        ),
        access=access,
        request=request,
        session_id=copied.new_session_id,
        role="keeper",
        secure=request.url.scheme == "https",
    )


@router.get("/sessions/{session_id}/keeper", response_class=HTMLResponse)
def web_app_keeper_workspace(
    session_id: str,
    request: Request,
    done: str | None = None,
    save_result: str | None = None,
    follow_up_created: bool = False,
    receipt_action_id: str | None = Query(default=None, max_length=96),
    receipt_event_id: str | None = Query(default=None, max_length=96),
    receipt_review_audit_id: str | None = Query(default=None, max_length=96),
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    notice, detail = RESULT_MESSAGES.get(done or ""), None
    if done == "scenario-resolved":
        session = service.repository.get(session_id)
        if session is None or session.scenario_resolution is None:
            notice = "找不到这个结局了，可能读过档。"
    if done in set(REVIEW_RECEIPT_RESULTS.values()):
        notice = "没有找到这份草稿的记录，请看主持台上的最新草稿。"
    checkpoint_notice = KEEPER_CHECKPOINT_NOTICE_COPY.get(save_result or "")
    if checkpoint_notice:
        notice = " ".join(value for value in (notice, checkpoint_notice) if value)
    if follow_up_created:
        session = service.repository.get(session_id)
        if session is not None and session.continuity is not None and session.status == SessionStatus.PLANNED:
            notice = f"连续团第 {session.continuity.sequence_number} 场已创建；请由主持人开始新场次。"
    return _render_app_keeper_from_service(
        service=service,
        session_id=session_id,
        local_llm_service=local_llm_service,
        notice=notice,
        detail=detail,
        receipt_review_audit_id=(receipt_review_audit_id
                                if done in set(REVIEW_RECEIPT_RESULTS.values()) else None),
        receipt_action_id=receipt_action_id if done == "keeper-narration-recorded" else None,
        receipt_event_id=receipt_event_id if done in {"scene-transitioned", "conflict-control-recorded", "wound-treatment-recorded", *KEEPER_CONTROL_RECEIPTS, *KEEPER_COMBAT_RECEIPTS} else None,
        receipt_event_kind=(done if done in {*KEEPER_CONTROL_RECEIPTS, *KEEPER_COMBAT_RECEIPTS} else
                            "wound_treatment" if done == "wound-treatment-recorded" else
                            "conflict_control" if done == "conflict-control-recorded" else "scene_transition"),
    )


@router.post(
    "/sessions/{session_id}/keeper/checkpoints/create",
    response_class=HTMLResponse,
)
async def web_app_keeper_create_checkpoint(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        service.create_checkpoint(
            session_id,
            CreateCheckpointRequest(
                label=form.get("label", ""),
                note=normalize_form_text(form.get("note")),
                operator_id=session.keeper_id,
            ),
        )
        query = urlencode({"save_result": "checkpoint-created"})
        return RedirectResponse(
            url=(
                f"/app/sessions/{quote(session_id, safe='')}/keeper?{query}"
                "#keeper-checkpoints"
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/checkpoints/import",
    response_class=HTMLResponse,
)
async def web_app_keeper_import_checkpoint(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        service.get_keeper_workspace(session_id)
        upload = await read_json_file_upload(
            request,
            field_name="checkpoint_file",
        )
        checkpoint_payload = upload.payload.get("checkpoint")
        source_session_id = (
            checkpoint_payload.get("source_session_id")
            if isinstance(checkpoint_payload, dict)
            else None
        )
        if isinstance(source_session_id, str) and source_session_id != session_id:
            raise ValueError(
                build_structured_error_detail(
                    code="keeper_checkpoint_import_session_mismatch",
                    message="这个备份是另一个团的，没有导入。请到那个团里导入。",
                    scope="keeper_checkpoint_import",
                    session_id=session_id,
                    source_session_id=source_session_id,
                )
            )
        service.import_checkpoint(upload.payload)
        query = urlencode({"save_result": "checkpoint-imported"})
        return RedirectResponse(
            url=(
                f"/app/sessions/{quote(session_id, safe='')}/keeper?{query}"
                "#keeper-checkpoints"
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/checkpoints/{checkpoint_id}/update",
    response_class=HTMLResponse,
)
async def web_app_keeper_update_checkpoint(
    session_id: str,
    checkpoint_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        service.update_checkpoint(
            session_id,
            checkpoint_id,
            UpdateCheckpointRequest(
                label=form.get("label", ""),
                note=form.get("note", ""),
                operator_id=session.keeper_id,
            ),
        )
        query = urlencode({"save_result": "checkpoint-updated"})
        return RedirectResponse(
            url=(
                f"/app/sessions/{quote(session_id, safe='')}/keeper?{query}"
                "#keeper-checkpoints"
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/checkpoints/{checkpoint_id}/delete",
    response_class=HTMLResponse,
)
async def web_app_keeper_delete_checkpoint(
    session_id: str,
    checkpoint_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        if normalize_form_text(form.get("delete_checkpoint_confirmed")) != "true":
            raise ValueError(
                build_structured_error_detail(
                    code="keeper_checkpoint_delete_confirmation_required",
                    message="请先确认要删除这个存档。",
                    scope="keeper_checkpoint_delete",
                    session_id=session_id,
                    checkpoint_id=checkpoint_id,
                )
            )
        service.delete_checkpoint(session_id, checkpoint_id)
        query = urlencode({"save_result": "checkpoint-deleted"})
        return RedirectResponse(
            url=(
                f"/app/sessions/{quote(session_id, safe='')}/keeper?{query}"
                "#keeper-checkpoints"
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/checkpoints/{checkpoint_id}/restore",
    response_class=HTMLResponse,
)
async def web_app_keeper_restore_checkpoint(
    session_id: str,
    checkpoint_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        if (
            normalize_form_text(form.get("restore_as_new_session_confirmed"))
            != "true"
        ):
            raise ValueError(
                build_structured_error_detail(
                    code="keeper_checkpoint_restore_confirmation_required",
                    message="请先确认要恢复成一个新团。",
                    scope="keeper_checkpoint_restore",
                    session_id=session_id,
                    checkpoint_id=checkpoint_id,
                )
            )
        restored = restore_session_copy(service, request.app.state.session_role_access,
            session_id=session_id, source_kind='checkpoint', source_id=checkpoint_id,
            identity=RestoreCopyIdentity(restore_request_id=form.get('restore_request_id') or '',
                restore_source_id=form.get('restore_source_id') or '',
                expected_source_version=form.get('expected_source_version') or 0))
        response = restored.response
        save_result = ('restore-copy-reopened' if restored.reused else
                       'checkpoint-restored-with-warnings' if response.warnings else 'checkpoint-restored')
        query = urlencode({"save_result": save_result})
        return set_session_role_cookie(
            RedirectResponse(
                url=(
                    f"/app/sessions/{quote(response.new_session_id, safe='')}/keeper?{query}"
                    "#keeper-checkpoints"
                ),
                status_code=status.HTTP_303_SEE_OTHER,
            ),
            access=request.app.state.session_role_access,
            request=request,
            session_id=response.new_session_id,
            role="keeper",
            secure=request.url.scheme == "https",
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=("没有恢复成功，请重新打开存档再试。"
                    if isinstance(exc, ValidationError) else explain(exc)),
            status_code=_exception_status_code(exc),
        )


def _render_autosaves_response(
    service: SessionService, session_id: str, body: str, *, status_code: int = 200,
) -> HTMLResponse:
    try:
        snapshot = service.snapshot_session(session_id)
    except (LookupError, ValueError):
        snapshot = None
        body = '<p role="status" class="notice warn">这个团的记录读不出来，没有被改动。可以从下面的自动存档恢复。</p>' + body
    return render_web_app_shell(
        title="自动存档", sidebar_html=_render_sidebar(
            active_section="keeper", session_snapshot=snapshot,
        ), body_html=body, status_code=status_code,
    )


@router.get("/sessions/{session_id}/keeper/autosaves", response_class=HTMLResponse)
def web_app_keeper_autosaves(
    session_id: str,
    before: str | None = Query(default=None, min_length=1, max_length=80),
    selected: str | None = Query(default=None, min_length=1, max_length=80),
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    autosaves = SessionAutosaveService(service)
    try:
        page = autosaves.list_page(session_id, before=before)
        preview = autosaves.preview(session_id, selected) if selected else None
        body = render_autosaves(session_id, page, preview=preview)
        status_code = 200
    except (LookupError, ValueError) as exc:
        body = render_autosaves(session_id, error=str(exc))
        status_code = 404 if isinstance(exc, LookupError) else 400
    return _render_autosaves_response(service, session_id, body, status_code=status_code)


@router.post(
    "/sessions/{session_id}/keeper/autosaves/{snapshot_id}/restore",
    response_class=HTMLResponse,
)
async def web_app_keeper_restore_autosave(
    session_id: str, snapshot_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        restore_request = AutosaveRestoreRequest(
            expected_snapshot_version=form.get("expected_snapshot_version") or 0,
            restore_as_new_session_confirmed=form.get("restore_as_new_session_confirmed") == "true",
        )
        autosaves = SessionAutosaveService(service)
        autosaves.preview(session_id, snapshot_id, expected_version=restore_request.expected_snapshot_version)
        copied = restore_session_copy(service, request.app.state.session_role_access,
            session_id=session_id, source_kind='autosave', source_id=snapshot_id,
            identity=RestoreCopyIdentity(restore_request_id=form.get('restore_request_id') or '',
                restore_source_id=form.get('restore_source_id') or '',
                expected_source_version=restore_request.expected_snapshot_version))
        restored = copied.response
        result = ('restore-copy-reopened' if copied.reused else
                  'autosave-restored-with-warnings' if restored.warnings else 'autosave-restored')
        return set_session_role_cookie(
            RedirectResponse(
                f"/app/sessions/{quote(restored.new_session_id, safe='')}/keeper?save_result={result}#keeper-checkpoints",
                status_code=status.HTTP_303_SEE_OTHER,
            ), access=request.app.state.session_role_access, request=request,
            session_id=restored.new_session_id, role="keeper", secure=request.url.scheme == "https",
        )
    except (LookupError, ValueError, ConflictError) as exc:
        error = str(exc)
        if isinstance(exc, ValidationError):
            error = "请先选好存档再恢复。"
        elif isinstance(exc, ConflictError) and not isinstance(exc, RestoreCopyConflict):
            error = "没有恢复成功，原来的团没有动。请重新选一次。"
        return _render_autosaves_response(
            service, session_id, render_autosaves(session_id, error=error),
            status_code=404 if isinstance(exc, LookupError) else 409 if isinstance(exc, ConflictError) else 400,
        )


def _render_prompt_queue_from_service(
    service: SessionService, session_id: str, query: KeeperPromptQueueQuery, *,
    detail: dict[str, Any] | str | None = None, status_code: int = 200,
) -> HTMLResponse:
    try:
        session, view, _, _ = service.get_keeper_workspace(session_id)
    except LookupError as exc:
        return render_web_app_shell(title="待办不可用", sidebar_html=_render_sidebar(active_section="keeper"),
            body_html=_detail_block(explain(exc)), status_code=404)
    snapshot = session.model_dump(mode="json")
    snapshot["authored_clue_handouts"] = authored_clue_handouts(session.scenario)
    snapshot["missing_originals"] = list(missing_copies(session))
    payload = view.model_dump(mode="json")
    prompts = (payload.get('progress_state') or {}).get('queued_kp_prompts') or []
    prompts = [*prompts, *collaboration_queue_items(snapshot)]
    if query.prompt and sum(p['prompt_id'] == query.prompt and queue_source_matches(p, query) for p in prompts) != 1:
        detail, status_code = '没有找到这条待办，请回列表重新选。', 404
    read_only = session.status == SessionStatus.COMPLETED and service.has_follow_up_session(session_id)
    body = render_keeper_prompt_queue(session_id=session_id, snapshot=snapshot, keeper_view=payload,
        query=query, read_only=read_only, error_html=_detail_block(detail, heading='待办还没保存' if status_code != 404 else '待办不可用'))
    return render_web_app_shell(title='完整待办 - 主持人',
        sidebar_html=_render_sidebar(active_section='keeper', session_snapshot=snapshot), body_html=body, status_code=status_code)


@router.get("/sessions/{session_id}/keeper/prompts", response_class=HTMLResponse)
def web_app_keeper_prompt_queue(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    try:
        query = KeeperPromptQueueQuery.model_validate(dict(request.query_params))
    except ValidationError:
        return _render_prompt_queue_from_service(service, session_id, KeeperPromptQueueQuery(),
            detail='筛选条件不对，请重新选。', status_code=400)
    return _render_prompt_queue_from_service(service, session_id, query)


def _collaboration_queue_return(request: Request) -> KeeperPromptQueueQuery | None:
    if "return_to_queue" not in request.query_params:
        return None
    if request.query_params.get("return_to_queue") != "true" or len(request.query_params) != len(request.query_params.multi_items()):
        raise ValueError("没有保存，请重新打开这条交流。")
    return KeeperPromptQueueQuery.model_validate({key: value for key, value in request.query_params.items() if key != "return_to_queue"})


def _collaboration_queue_error(service: SessionService, session_id: str, query: KeeperPromptQueueQuery,
                                item_id: str, exc: Exception, form: Mapping[str, str]) -> HTMLResponse:
    detail = explain(exc)
    detail = dict(detail) if isinstance(detail, dict) else {"message": str(detail)}
    unsaved = form.get("text") or form.get("reason") or form.get("keeper_note")
    if unsaved:
        detail["errors"] = [{"message": "你刚才写的（没有保存，请自己复制）：" + unsaved}]
    return _render_prompt_queue_from_service(service, session_id, query.model_copy(update={"prompt": item_id}),
        detail=detail, status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/prompts/{prompt_id}/resolve")
async def web_app_keeper_prompt_queue_resolve(
    session_id: str, prompt_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    query = KeeperPromptQueueQuery()
    form: dict[str, str] = {}
    try:
        query = KeeperPromptQueueQuery.model_validate(dict(request.query_params))
        form = await read_keeper_prompt_form(request, allow_priority=True)
        note = normalize_form_text(form.get('note'))
        await run_in_threadpool(service.update_keeper_prompt_status, session_id, prompt_id, UpdateKeeperPromptRequest(
            operator_id=form.get('operator_id', ''), expected_state_version=keeper_prompt_version(form),
            status=form.get('status') or None, priority=form.get('priority') or None,
            add_notes=[note] if note else [], aftermath_label=form.get('aftermath_label') or None,
            duration_rounds=form.get('duration_rounds') or None,
        ))
        return RedirectResponse(queue_href(session_id, query, prompt=prompt_id) + '#keeper-prompt-detail', status_code=303)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_prompt_queue_from_service(service, session_id, query.model_copy(update={'prompt': prompt_id}),
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/prompts/{prompt_id}/status", response_class=HTMLResponse)
async def web_app_keeper_prompt_status(
    session_id: str,
    prompt_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form: dict[str, str] = {}
    try:
        form = await read_keeper_prompt_form(request)
        note = normalize_form_text(form.get("note")) or None
        response = service.update_keeper_prompt_status(
            session_id,
            prompt_id,
            UpdateKeeperPromptRequest(
                operator_id=form.get("operator_id", ""),
                expected_state_version=keeper_prompt_version(form),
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
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/draft-actions/{draft_id}/review", response_class=HTMLResponse)
async def web_app_keeper_draft_review(
    session_id: str,
    draft_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    final_text = normalize_form_text(form.get("final_text")) or None
    decision = form.get("decision") or ""
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        version = _parse_optional_state_version(form.get("expected_state_version"))
        if version is None:
            raise ValueError("页面不是最新的，没有保存。请再试一次。")
        if version != session.state_version:
            raise ConflictError("player_turn_stale_state")
        if decision == "refresh-offline":
            request.app.state.keeper_turn_draft_service.refresh_offline(
                session_id, draft_id, operator_id=form.get("reviewer_id") or "",
                expected_state_version=version, draft_text=final_text or "",
            )
            return _redirect_with_result(
                f"/app/sessions/{session_id}/keeper", result="draft-prepared", fragment="keeper-draft-review")
        if decision == "edit" and final_text is None:
            raise ValueError("正文不能是空的，草稿还没有处理。")
        draft = next((item for item in session.draft_actions if item.draft_id == draft_id), None)
        if draft is not None and final_text and decision in {"approve", "edit"}:
            decision = "approve" if final_text == draft.draft_text.strip() else "edit"
        response = service.review_draft_action(
            session_id,
            draft_id,
            ReviewDraftRequest(
                reviewer_id=form.get("reviewer_id", ""),
                decision=decision,
                expected_state_version=version,
                final_text=final_text,
                editor_notes=normalize_form_text(form.get("editor_notes")) or None,
                audience_expansion_confirmed=form.get("audience_expansion_confirmed") == "true",
            ),
        )
        saved_session = service.repository.get(session_id)
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result=REVIEW_RECEIPT_RESULTS.get(decision, "review-rejected"),
            receipt_review_audit_id=review_receipt_audit_id(
                saved_session, draft_id=draft_id, decision=decision, state_version=response.state_version,
            ) if saved_session is not None else None,
            fragment="review-decision-feedback",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/sessions/{session_id}/investigator/{viewer_id}", response_class=HTMLResponse)
def web_app_investigator_workspace(
    session_id: str,
    viewer_id: str,
    request: Request,
    notebook_edit_id: str | None = Query(default=None, max_length=80),
    archived_clue_key: str | None = Query(default=None, pattern=r"^[0-9a-f]{64}$"),
    done: str | None = None,
    receipt_action_id: str | None = Query(default=None, max_length=96),
    receipt_event_id: str | None = Query(default=None, max_length=96),
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    notice, detail = RESULT_MESSAGES.get(done or ""), None
    response = _render_app_investigator_from_service(
        service=service,
        session_id=session_id,
        viewer_id=viewer_id,
        notebook_edit_id=notebook_edit_id,
        archived_clue_key=archived_clue_key,
        notice=notice,
        detail=detail,
        receipt_action_id=receipt_action_id if done in _INVESTIGATOR_RECEIPT_KINDS else None,
        receipt_kind=_INVESTIGATOR_RECEIPT_KINDS.get(done or "", "player_action"),
        receipt_event_id=receipt_event_id if done in _INVESTIGATOR_EVENT_RECEIPTS else None,
        receipt_event_kind=done if done in _INVESTIGATOR_EVENT_RECEIPTS else "attack-declared",
        attendance_reporting_allowed=(session_role_from_request(request, request.app.state.session_role_access, session_id)
                                      == viewer_id),
    )
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.get("/sessions/{session_id}/keeper/investigators/{actor_id}/background", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/keeper/investigators/{actor_id}/background", response_class=HTMLResponse)
async def web_app_character_background(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form: dict[str, str] | None = None
    detail = ""
    response_status = 200
    try:
        if request.method == "POST":
            form = await read_form_payload(request)
            service.amend_character_background(session_id, actor_id, background_request(form))
            return RedirectResponse(background_href(session_id, actor_id) + "?saved=true", status_code=303)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        detail = (_detail_block(explain(exc))
            + '<p>没有保存。你写的内容还在下面。</p>'
            + f'<a href="{escape(background_href(session_id, actor_id), quote=True)}" target="_blank" rel="noopener">'
              '打开最新的往期案件</a>')
        response_status = _exception_status_code(exc)
    try:
        snapshot = service.snapshot_session(session_id)
        editor = render_background_editor(snapshot, actor_id, draft=form)
    except (LookupError, ValueError) as exc:
        return _history_archive_response(title="人物背景打不开", sidebar=_render_sidebar(active_section="keeper"),
            body=_detail_block(explain(exc)), status_code=_exception_status_code(exc))
    name = next(p["display_name"] for p in snapshot["participants"] if p["actor_id"] == actor_id)
    return _history_archive_response(
        title=f"{name} - 人物背景", sidebar=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body=_page_head(eyebrow="人物背景", title=f"{name} 的背景档案",
            summary="写他经历之后的变化。",
            actions=[("返回主持台", f"/app/sessions/{quote(session_id, safe='')}/keeper", "")])
            + detail + ('<p class="notice">背景修订已保存。</p>' if request.query_params.get("saved") == "true" and form is None else '')
            + editor, status_code=response_status,
    )


@router.get("/sessions/{session_id}/investigator/{viewer_id}/character-card")
@router.get("/sessions/{session_id}/investigator/{viewer_id}/character-card.json")
def web_app_investigator_character_card(
    request: Request, session_id: str, viewer_id: str,
    download: bool = False,
    service: SessionService = Depends(get_session_service),
) -> Response:
    headers = {
        "Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "same-origin",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    }
    try:
        view = service.get_session_view(session_id, viewer_id=viewer_id, viewer_role=ViewerRole.INVESTIGATOR)
        card = build_investigator_card_export(view)
    except (LookupError, ValueError, PermissionError) as exc:
        return render_message_page("打不开这张人物卡，请从自己的玩家页进入。", status_code=_exception_status_code(exc))
    file_key = hashlib.sha256(f"{session_id}:{viewer_id}".encode()).hexdigest()[:16]
    if request.url.path.endswith(".json"):
        headers["Content-Disposition"] = f'attachment; filename="investigator-{file_key}.json"'
        return Response(card.model_dump_json(indent=2), media_type="application/json", headers=headers)
    if download:
        headers["Content-Disposition"] = f'attachment; filename="investigator-{file_key}.html"'
    return HTMLResponse(render_investigator_card(card, offline=download), headers=headers)


def _history_archive_response(
    *, title: str, sidebar: str, body: str, status_code: int = 200,
) -> HTMLResponse:
    response = render_web_app_shell(title=title, sidebar_html=sidebar, body_html=body, status_code=status_code)
    response.headers.update({"Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "same-origin"})
    return response


@router.get("/sessions/{session_id}/investigator/{viewer_id}/attendance-return", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/investigator/{viewer_id}/attendance-return", response_class=HTMLResponse)
async def web_app_investigator_attendance_return(
    request: Request, session_id: str, viewer_id: str,
    service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有缺席的调查员本人能报到。", status_code=403)
    workspace = investigator_href(session_id, viewer_id)
    endpoint = workspace + "/attendance-return"
    detail = ""
    response_status = 200
    try:
        if request.method == "POST":
            form = await read_form_payload(request)
            if set(form) != {"absence_updated_at"} or len(form["absence_updated_at"]) > 64:
                raise ValueError("页面过期了，请重新打开。")
            try:
                absence_updated_at = datetime.fromisoformat(form["absence_updated_at"])
            except ValueError as exc:
                raise ValueError("这一页过期了，请重新打开。") from exc
            if absence_updated_at.utcoffset() is None:
                raise ValueError("这一页过期了，请重新打开。")
            service.request_investigator_return(session_id, viewer_id, absence_updated_at=absence_updated_at)
            return RedirectResponse(workspace + "#investigator-attendance", status_code=303, headers={"Cache-Control": "no-store"})
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        detail = _detail_block(explain(exc))
        response_status = _exception_status_code(exc)

    try:
        view = service.get_session_view(session_id, viewer_id=viewer_id, viewer_role=ViewerRole.INVESTIGATOR)
    except (LookupError, ValueError, PermissionError) as exc:
        return render_message_page("找不到你的位置，请用加入码重新进入。", status_code=_exception_status_code(exc))
    attendance = view.participant_attendance.get(viewer_id)
    if view.session_status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        content = '<p>这个团现在不用报到。</p>'
    elif attendance is None or attendance.status != ParticipantAttendanceStatus.ABSENT:
        content = '<p>你没有缺席。</p>'
    elif attendance.return_requested_at is not None:
        content = '<p>已经告诉主持人你回来了，等他确认。</p>'
    else:
        content = (
            f'<form method="post" action="{escape(endpoint, quote=True)}" class="form-stack">'
            f'<input type="hidden" name="absence_updated_at" value="{escape(attendance.updated_at.isoformat(), quote=True)}">'
            '<button type="submit" class="button-button">向主持人报到</button></form>'
        )
    return _history_archive_response(
        title="调查员报到", sidebar=render_investigator_directory_sidebar(), status_code=response_status,
        body=_page_head(eyebrow="调查员出席", title="我回来了",
                        summary="报到只通知主持人。",
                        actions=[("返回我的调查员", workspace + "#investigator-attendance", "ghost")])
             + detail + '<section class="surface">' + content + '</section>',
    )


@router.get("/sessions/{session_id}/keeper/investigation-map", response_class=HTMLResponse)
@router.get("/sessions/{session_id}/keeper/investigation-map.json", response_class=JSONResponse)
@router.get("/sessions/{session_id}/investigator/{viewer_id}/investigation-map", response_class=HTMLResponse)
@router.get("/sessions/{session_id}/investigator/{viewer_id}/investigation-map.json", response_class=JSONResponse)
def web_app_investigation_map(
    session_id: str, request: Request, viewer_id: str | None = None,
    q: str = Query(default="", max_length=120),
    focus: str = Query(default="", max_length=200),
    service: SessionService = Depends(get_session_service),
) -> Response:
    headers = {"Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "no-referrer"}
    try:
        if viewer_id is None:
            view = service.get_session_view(session_id, viewer_id=None, viewer_role=ViewerRole.KEEPER)
            graph = build_investigation_map(view)
        else:
            session, view = service.get_investigator_workspace(session_id, viewer_id=viewer_id)
            graph = build_investigation_map(view, comparisons=comparison_sources(session, viewer_id))
    except (LookupError, ValueError) as exc:
        return JSONResponse({"message": "打不开这个角色的资料，请从自己的团重新进入。"},
                            status_code=_exception_status_code(exc), headers=headers)
    if request.url.path.endswith(".json"):
        return JSONResponse(graph.model_dump(mode="json"), headers=headers)
    base = investigation_map_href(session_id, viewer_id)
    safe_view = view.model_dump(mode="json")
    safe_view["status"] = view.session_status.value
    sidebar = (
        render_investigator_sidebar(session_id=session_id, viewer_id=viewer_id, view=safe_view,
                                    active_section="investigation-map")
        if viewer_id is not None else _render_sidebar(active_section="keeper", session_snapshot=safe_view)
    )
    response = _history_archive_response(
        title=f"{graph.title} - 调查关系图", sidebar=sidebar,
        body=_page_head(eyebrow=graph.title, title="调查关系图", summary="",
                        actions=[("返回", base.removesuffix("/investigation-map"), "ghost")])
             + render_investigation_map(graph, base_href=base, query=q, focus=focus),
    )
    response.headers.update(headers)
    return response


@router.get("/sessions/{session_id}/keeper/history", response_class=HTMLResponse)
def web_app_keeper_history(
    session_id: str,
    q: str = Query(default="", max_length=120),
    actor_id: str = Query(default="", max_length=120),
    kind: HistoryKind = "all", scope: HistoryScope = "all",
    page: int = Query(default=1, ge=1, le=999999),
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    context = None
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        context = {
            "session_id": session.session_id, "keeper_id": session.keeper_id,
            "keeper_name": session.keeper_name, "status": session.status.value,
            "playtest_group": session.playtest_group, "scenario": {"title": session.scenario.title},
            "current_scene": session.current_scene.model_dump(mode="json"),
            "participants": [{"actor_id": person.actor_id, "display_name": person.display_name,
                              "kind": person.kind.value} for person in session.participants],
        }
        history = render_keeper_history(session, query=q, actor_id=actor_id, kind=kind, scope=scope, page=page)
    except (LookupError, ValueError) as exc:
        response = _history_archive_response(
            title="本局记录打不开", sidebar=_render_sidebar(active_section="recap", session_snapshot=context),
            body=_detail_block(explain(exc)) + _page_head(
                eyebrow="完整记录", title="打不开这份记录",
                summary="请检查筛选条件，或回到我的团。",
                actions=[("清除筛选", keeper_history_href(session_id), "ghost"), ("我的团", "/app/sessions", "")]),
            status_code=_exception_status_code(exc),
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
    response = _history_archive_response(
        title=f"{session.scenario.title} - 本局完整记录",
        sidebar=_render_sidebar(active_section="recap", session_snapshot=context),
        body=_page_head(
            eyebrow=session.scenario.title, title="完整记录",
            summary="这里有玩家还不知道的事，不要投屏。",
            actions=[("返回主持台", f"/app/sessions/{quote(session_id, safe='')}/keeper", ""),
                     ("公开回顾", f"/app/sessions/{quote(session_id, safe='')}/recap#session-public-recap", "ghost"),
                     ("操作记录", f"/app/sessions/{quote(session_id, safe='')}/recap#keeper-recap-internal-records", "ghost")])
            + history,
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/sessions/{session_id}/investigator/{viewer_id}/case-history", response_class=HTMLResponse)
def web_app_investigator_case_history(
    session_id: str, viewer_id: str, request: Request,
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1, le=999999),
    picker: bool = Query(default=False),
    reference_key: str | None = Query(default=None, pattern=r"^[a-f0-9]{64}$"),
    search_handouts: bool = Query(default=False),
    handout_key: str | None = Query(default=None, pattern=r"^[a-f0-9]{64}$"),
    service: SessionService = Depends(get_session_service),
) -> Response:
    headers = {"Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "no-referrer"}
    if picker:
        access = request.app.state.session_role_access
        role = session_role_from_request(request, access, session_id)
        if request.headers.get("sec-fetch-site") == "cross-site" or (
            access.is_protected(session_id) and role not in {"keeper", viewer_id}
        ):
            return JSONResponse({"message": "请用这位调查员的加入码进入。"}, status_code=403, headers=headers)
    if handout_key is not None and (not picker or reference_key is not None or search_handouts):
        return JSONResponse({"message": "请单独查看一份手稿。"}, status_code=400, headers=headers)
    try:
        view = _load_investigator_web_view(
            service, session_id, viewer_id, include_case_archive=not picker or search_handouts or handout_key is not None,
        )
    except (LookupError, ValueError, PermissionError) as exc:
        if picker:
            return JSONResponse({"message": "打不开这位调查员的往期案件。"}, status_code=_exception_status_code(exc),
                                headers=headers)
        return _history_archive_response(
            title="案件档案打不开", sidebar=render_investigator_directory_sidebar(),
            body=_page_head(eyebrow="往期案件", title="打不开往期案件",
                            summary="请从自己的团进入，或向主持人要加入码。",
                            actions=[("我的团", "/app/sessions", "ghost")]),
            status_code=_exception_status_code(exc),
        )
    workspace = investigator_href(session_id, viewer_id)
    own = next(person for person in view["participants"] if person["actor_id"] == viewer_id)
    archived = view.get("own_case_archive") or []
    if handout_key is not None:
        document = archived_handout_text(archived, handout_key)
        if document is None:
            return JSONResponse({"message": "这份手稿不在你的往期档案里。"}, status_code=404, headers=headers)
        return JSONResponse({"session_id": session_id, "viewer_id": viewer_id, "key": handout_key, "text": document},
                            headers=headers)
    if picker:
        history = archived if search_handouts else (view.get("own_character_state") or {}).get("case_memory_history") or []
        return JSONResponse({"session_id": session_id, "viewer_id": viewer_id,
                             **archived_clue_picker_page(history, q, page, reference_key=reference_key,
                                                         search_handouts=search_handouts)}, headers=headers)

    access = request.app.state.session_role_access

    def personal_source_recap(source_id: str) -> str | None:
        if source_id == session_id or re.fullmatch(r"session-[A-Za-z0-9._-]{1,72}", source_id) is None:
            return None
        try:
            # This only shows a link for an existing role. The original recap
            # independently validates whichever credential the click presents.
            if session_role_from_request(request, access, source_id, migrate_legacy=False) == viewer_id:
                return investigator_href(source_id, viewer_id) + "/recap"
        except ValueError:
            # An unreadable old credential must not hide the current archive.
            return None
        return None

    can_link_original = bool(archived and viewer_id != "keeper" and not getattr(request.state, "investigator_guest", False)
                             and session_role_from_request(request, access, session_id) == viewer_id)
    return _history_archive_response(
        title=f"{own['display_name']} - 往期案件",
        sidebar=render_investigator_sidebar(session_id=session_id, viewer_id=viewer_id, view=view, active_section="case-history"),
        body=_page_head(eyebrow=str(own["display_name"]), title="往期案件", summary="你在以前几场里知道的事都在这里。",
                        actions=[("继续调查", workspace, ""), ("本局回顾", workspace + "/recap", "ghost")])
             + render_case_history_archive(archived, base_href=workspace + "/case-history", query=q, page=page,
                                           action_workspace=workspace,
                                           personal_source_recap=personal_source_recap if can_link_original else None),
    )


@router.get("/sessions/{session_id}/keeper/case-history", response_class=HTMLResponse)
def web_app_keeper_case_history(
    session_id: str, actor_id: str | None = Query(default=None, max_length=80),
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1, le=999999),
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    try:
        snapshot = service.snapshot_session(session_id)
        people = _human_investigators(snapshot["participants"], keeper_id=snapshot.get("keeper_id"))
        options = [(str(person["actor_id"]), str(person["display_name"])) for person in people]
        if actor_id is not None and actor_id not in {key for key, _ in options}:
            raise ValueError("请选择本局调查员。")
        selected = actor_id if actor_id is not None else options[0][0] if options else None
        history = ((snapshot.get("character_states") or {}).get(selected) or {}).get("case_memory_history") or []
    except (LookupError, ValueError) as exc:
        return _history_archive_response(
            title="案件档案打不开", sidebar=_render_sidebar(active_section="keeper"),
            body=_page_head(eyebrow="往期案件", title="打不开往期案件",
                            summary="请从主持台重新进入。",
                            actions=[("我的团", "/app/sessions", "ghost")]),
            status_code=_exception_status_code(exc),
        )
    base = f"/app/sessions/{quote(session_id, safe='')}/keeper"
    return _history_archive_response(
        title="主持人 - 往期案件",
        sidebar=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body=_page_head(eyebrow="主持", title="调查员往期案件",
                        summary="每位调查员记得的不一样，标着“个人记忆”的别当成全队都知道。",
                        actions=[("返回主持台", base, "")])
             + render_case_history_archive(history, base_href=base + "/case-history", query=q, page=page,
                                           actor_options=options, selected_actor_id=selected),
    )


@router.get("/sessions/{session_id}/keeper/world-history", response_class=HTMLResponse)
def web_app_keeper_world_history(
    session_id: str,
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1, le=999999),
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    try:
        snapshot = service.snapshot_session(session_id)
    except LookupError as exc:
        return _history_archive_response(
            title="上一场留下的内容打不开", sidebar=_render_sidebar(active_section="keeper"),
            body=_page_head(eyebrow="前几场的世界", title="打不开这些记录",
                            summary="请从主持台重新进入。",
                            actions=[("我的团", "/app/sessions", "ghost")]),
            status_code=_exception_status_code(exc),
        )
    base = f"/app/sessions/{quote(session_id, safe='')}/keeper"
    return _history_archive_response(
        title="上一场留下的事",
        sidebar=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body=_page_head(eyebrow="主持", title="前几场留下的人和事",
                        summary="以前各场结束时的人物、地点和没解决的事。",
                        actions=[("返回主持台", base + "#keeper-campaign-world-memory", "")])
             + render_world_history_archive(snapshot.get("campaign_world_memory_history") or [],
                                            base_href=base + "/world-history", query=q, page=page),
    )


@router.get("/sessions/{session_id}/investigator/{viewer_id}/recap", response_class=HTMLResponse)
def web_app_investigator_recap(
    session_id: str,
    viewer_id: str,
    page: int = Query(default=1, ge=1, le=999999),
    q: str = Query(default="", max_length=120),
    clue_q: str = Query(default="", max_length=120),
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    try:
        view = _load_investigator_web_view(service, session_id, viewer_id, include_clue_handouts=True)
    except StoredSessionUnreadable:
        raise
    except (LookupError, ValueError, PermissionError) as exc:
        return render_web_app_shell(
            title="回顾打不开",
            sidebar_html=render_investigator_directory_sidebar(),
            body_html=_detail_block(explain(exc)) + _page_head(
                eyebrow="调查回顾", title="打不开回顾",
                summary="请从自己的团进入，或向主持人要加入码。",
                actions=[("我的团", "/app/sessions", "ghost")],
            ),
            status_code=_exception_status_code(exc),
        )
    workspace = investigator_href(session_id, viewer_id)
    own = next(participant for participant in view["participants"] if participant["actor_id"] == viewer_id)
    scene = view.get("current_scene") or {}
    clues = (view.get("scenario") or {}).get("clues") or []
    body = (
        _page_head(
            eyebrow=str(own["display_name"]),
            title="调查回顾",
            summary="你知道的线索、见过的人和发生过的事。",
            actions=[("继续调查", workspace, ""),
                     ("我的笔记", workspace + "#investigator-notebook", "ghost")],
        )
        + _render_public_scenario_resolution(view.get("scenario_resolution"), include_own_epilogue=True)
        + _render_own_personal_endings(view.get("own_personal_endings") or [])
        + f'<section class="surface"><h2>现在在{escape(str(scene.get("title") or "等待开场"))}</h2>'
          f'<p>{escape(str(scene.get("summary") or ""))}</p></section>'
        + view.get("sightings_recap", "")
        + view.get("letters_recap", "")
        + view.get("companion_visits_recap", "")
        + (render_received_inserts(view["received_inserts"], clues, view.get("reading_pair_notes"))
           if not clue_q and not q and view.get("received_inserts") else "")
        + view.get("visits_html", "")
        + view.get("consultation_link", "")
        + view.get("recovery_html", "")
        + render_investigator_clues(clues, recap_href=workspace + "/recap", query=clue_q,
                                    history_query=q, history_page=page, handouts=view.get("own_clue_handouts"))
        + _render_investigator_case_memory(view.get("own_character_state") or {}, archive_href=workspace + "/case-history")
        + _render_investigator_known_npcs({**view, "npc_conversation_share_targets": []})
        + render_investigator_history(session_id=session_id, viewer_id=viewer_id, view=view, page=page,
                                      query=q, clue_query=clue_q.strip())
        + render_record_downloads(session_id, actor_id=viewer_id)
    )
    response = render_web_app_shell(
        title=f"{own['display_name']} - 我的调查回顾",
        sidebar_html=render_investigator_sidebar(session_id=session_id, viewer_id=viewer_id, view=view, active_section="recap"),
        body_html=body,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/action",
    response_class=HTMLResponse,
)
async def web_app_investigator_action(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    try:
        form = await read_form_payload(request, reject_duplicates=True)
    except ValueError:
        return render_message_page("提交的内容不完整，没有保存。请返回重试。", status_code=400)
    action_text = normalize_form_text(form.get("action_text")) or ""
    conversation_record_id = normalize_form_text(form.get("npc_conversation_record_id")) or None
    pledge_to = normalize_form_text(form.get("pledge_to_npc_id")) or None
    favor_to = normalize_form_text(form.get("favor_to_npc_id")) or None
    show_to = normalize_form_text(form.get("show_to_npc_id")) or None
    clue_id = normalize_form_text(form.get("clue_id")) or None
    archived_clue_key = normalize_form_text(form.get("archived_clue_key")) or None
    travel_destination_scene_id = normalize_form_text(form.get("travel_destination_scene_id")) or None
    has_material = bool(favor_to or pledge_to or clue_id or show_to or conversation_record_id or archived_clue_key or
                        any(key.startswith("comparison_clue") and value for key, value in form.items()))
    private_choice = form.get("private_action")
    citing = "observation_thread" in form or "confirm_comparison" in form
    answering = ANSWER_TO in form or "confirm_answer" in form
    try:
        access = request.app.state.session_role_access
        protected = access.is_protected(session_id)
        authenticated_role = session_role_from_request(request, access, session_id) if protected else None
        if {"favor_plan_id", "favor_response", "favor_to", "investigation_plan_id"} & form.keys():
            raise ValueError("请写下请求，别替同伴安排或答复。")
        if favor_to and (not protected or authenticated_role != viewer_id):
            return render_message_page("只有调查员本人能提出委托。", status_code=403)
        if answering:
            if not protected or authenticated_role != viewer_id:
                return render_message_page("只有调查员本人能回应。", status_code=403)
            if (set(form) != {"action_text", "private_action", "expected_state_version", ANSWER_TO, "confirm_answer"}
                    or private_choice != "true" or form.get("confirm_answer") != "true"):
                raise ValueError("请重新选要回应的那段话。")
        if citing:
            if not protected or authenticated_role != viewer_id:
                return render_message_page("只有调查员本人能用这组对照。", status_code=403)
            if (set(form) != {"action_text", "private_action", "expected_state_version", "observation_thread", "confirm_comparison"}
                    or private_choice != "true" or form.get("confirm_comparison") != "true"):
                raise ValueError("这次只能引用这组对照，不能再加别的材料。")
        if show_to and protected and authenticated_role != viewer_id:
            raise PermissionError("要由玩家自己拿出来。")
        if travel_destination_scene_id is not None:
            if protected and authenticated_role != viewer_id:
                raise PermissionError("要由玩家自己申请。你可以直接在主持台移动他。")
        session, _, _, _ = service.get_keeper_workspace(session_id)
        expected_state_version = resolve_player_action_expected_version(
            session,
            actor_id=viewer_id,
            expected_state_version=form.get("expected_state_version"),
            expected_turn_token=form.get("expected_player_turn_token"),
        )
        if private_choice not in {None, "false", "true"}:
            raise ValueError("没有提交成功，请重新选择谁能看到。")
        if form.get("show_comparisons") not in {None, "true"}:
            raise ValueError("请重新选要给对方看的东西。")
        response = service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=viewer_id,
                action_text=action_text,
                expected_state_version=expected_state_version,
                structured_action={"type": "free_text_action"},
                npc_conversation_record_id=conversation_record_id,
                pledge_to_npc_id=pledge_to,
                favor_to_npc_id=favor_to,
                personal_answer_to=form.get(ANSWER_TO),
                observation_thread=form.get("observation_thread"),
                show_to_npc_id=show_to,
                show_comparisons=form.get("show_comparisons") == "true",
                clue_id=clue_id,
                comparison_clue_ids=comparison_clue_ids(form, clue_id),
                archived_clue_key=archived_clue_key,
                travel_destination_scene_id=travel_destination_scene_id,
                **player_declaration_audience(session, viewer_id, private_to_keeper=bool(favor_to or pledge_to) or private_choice == "true"),
            ),
            authenticated_investigator_id=viewer_id if authenticated_role == viewer_id else None,
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="action-submitted", fragment="investigator-turn-status",
            receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if answering:
            return _private_exchange_page(
                service, session_id, viewer_id, decisions=True, code=_exception_status_code(exc),
                error="回应没有送出去，请再试一次。", unsent=action_text,
            )
        if citing:
            return _private_exchange_page(
                service, session_id, viewer_id, code=_exception_status_code(exc),
                error="这次行动没有交上去，请再试一次。", unsent=action_text,
            )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
            action_draft_text=action_text,
            action_draft_private=has_material or travel_destination_scene_id is not None or private_choice not in {None, "false"},
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/action/withdraw", response_class=HTMLResponse)
async def web_app_investigator_withdraw_action(
    session_id: str, viewer_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        access = request.app.state.session_role_access
        role = session_role_from_request(request, access, session_id)
        if access.is_protected(session_id) and role is not None and role != viewer_id:
            raise PermissionError("只有本人可以撤回自己的行动。")
        service.withdraw_player_declaration(session_id, PlayerDeclarationWithdrawalRequest(
            actor_id=viewer_id,
            source_player_action_id=form.get("source_player_action_id") or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            reason=form.get("reason") or "",
            withdrawal_confirmed=form.get("withdrawal_confirmed") == "true",
        ))
        return RedirectResponse(f"/app/sessions/{session_id}/investigator/{viewer_id}#investigator-turn-status", status_code=303)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id,
            detail=explain(exc), status_code=_exception_status_code(exc),
            withdrawal_draft_reason=form.get("reason") or "",
        )


@router.post(
    "/sessions/{session_id}/keeper/scenario-resolution",
    response_class=HTMLResponse,
)
async def web_app_keeper_scenario_resolution(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        form = await read_keeper_ending_form(request)
        if personal_epilogues_from_form(form) and not service.can_deliver_personal_epilogues(session_id):
            raise ValueError("这个团没有给玩家发加入码，不能用私人内容。")
        version_text = (form.get("expected_state_version") or "").strip()
        if not version_text.isascii() or not version_text.isdecimal():
            raise ValueError("页面不是最新的，没有结束本局。请再看一眼主持台。")
        expected_version = int(version_text)
        service.resolve_keeper_scenario(
            session_id,
            KeeperScenarioResolutionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=expected_version,
                conclusion_id=(
                    normalize_form_text(form.get("conclusion_id")) or ""
                ),
                public_epilogue=(
                    normalize_form_text(form.get("public_epilogue")) or ""
                ),
                personal_epilogues=personal_epilogues_from_form(form),
                keeper_note=(
                    normalize_form_text(form.get("keeper_note")) or None
                ),
                override_reason=(
                    normalize_form_text(form.get("override_reason")) or None
                ),
                resolution_confirmed=(
                    normalize_form_text(form.get("resolution_confirmed"))
                    == "true"
                ),
                override_confirmed=(
                    normalize_form_text(form.get("override_confirmed"))
                    == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="scenario-resolved",
            fragment="keeper-scenario-resolution",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        response = _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=keeper_ending_validation_message(exc) if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "same-origin"
        return response


@router.post("/sessions/{session_id}/keeper/environmental-damage", response_class=HTMLResponse)
async def web_app_keeper_environmental_damage(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_damage_form(request)
        receipt = service.record_keeper_environmental_damage(session_id, damage_request(form))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-environmental-damage-recorded",
            receipt_event_id=receipt, fragment="keeper-environmental-damage",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            environmental_damage_values=form,
            notice="伤害没有保存。你写的字还在，请再提交一次。",
            detail=({"message": "请检查伤者、伤害和护甲。"}
                    if isinstance(exc, ValidationError) else explain(exc)),
            status_code=400 if isinstance(exc, ValidationError) else _exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/objectives", response_class=HTMLResponse)
async def web_app_keeper_objective_registration(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_objective_form(request, registration=True)
        response = service.create_keeper_objective(session_id, objective_creation_request(form))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-objective-registered",
            receipt_event_id=response.receipt_event_id, fragment="keeper-objectives",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            objective_form_values={**form, "operation": "register"},
            notice="目标没有保存。你写的字还在，请再提交一次。",
            detail=({"message": "请填写地点、目标和至少 5 个字的理由。"}
                    if isinstance(exc, ValidationError) else explain(exc)),
            status_code=400 if isinstance(exc, ValidationError) else _exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/objectives/{objective_id}/{operation}", response_class=HTMLResponse)
async def web_app_keeper_objective_control(
    session_id: str, objective_id: str, operation: Literal["complete", "reopen"], request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_objective_form(request)
        payload = objective_request(form)
        control = service.complete_keeper_objective if operation == "complete" else service.reopen_keeper_objective
        response = control(session_id, objective_id, payload)
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="keeper-objective-completed" if operation == "complete" else "keeper-objective-reopened",
            receipt_event_id=response.receipt_event_id, fragment="keeper-objectives",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            objective_form_values={**form, "objective_id": objective_id, "operation": operation},
            notice=("目标没有改成功。你写的字还在，请再提交一次。"
                    if form.get("reason", "").strip() else "目标没有改成功，请再试一次。"),
            detail=({"message": "请写至少 5 个字的理由。"}
                    if isinstance(exc, ValidationError) else explain(exc)),
            status_code=400 if isinstance(exc, ValidationError) else _exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/follow-up",
    response_class=HTMLResponse,
)
async def web_app_keeper_follow_up_session(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        source, _, _, _ = service.get_keeper_workspace(session_id)
        template_id = normalize_form_text(form.get("scenario_template")) or ""
        template = find_setup_scenario(template_id)
        if template is None:
            raise ValueError("没有这个剧本，请重新选。")
        source_session = service.repository.get(session_id)
        if source_session is None:
            raise LookupError(session_id)
        retirements, newcomers = parse_follow_up_roster(form, source_session)
        access = request.app.state.session_role_access
        access.reserve(deterministic_follow_up_session_id(source_session))
        response = service.start_follow_up_session(
            session_id,
            KeeperFollowUpSessionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                scenario=template.build(uuid5(NAMESPACE_URL, f"coc7thrunner:follow-up:{session_id}").hex),
                carryover_confirmed=(
                    normalize_form_text(form.get("carryover_confirmed")) == "true"
                ),
                retirements=retirements, new_participants=newcomers,
                roster_change_confirmed=bool(retirements or newcomers),
                previous_browser_join_allowed=parse_previous_browser_join(form),
            ),
        )
        if not access.is_protected(response.session_id):
            access.reserve(response.session_id)
        return set_session_role_cookie(
            RedirectResponse(
                f"/app/sessions/{quote(response.session_id, safe='')}/keeper?follow_up_created=true",
                status_code=status.HTTP_303_SEE_OTHER,
            ),
            access=access,
            request=request,
            session_id=response.session_id,
            role="keeper",
            secure=request.url.scheme == "https",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            follow_up_form_values=form,
            notice="下一场还没有建好。你选的名单和物品还在，请再提交一次。",
            detail=({"code": "keeper_follow_up_invalid", "scope": "keeper_follow_up", "message": roster_validation_copy(exc)}
                    if isinstance(exc, ValidationError) else explain(exc)),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/lifecycle", response_class=HTMLResponse)
async def web_app_keeper_lifecycle(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    try:
        form = await read_form_payload(request, reject_duplicates=True)
    except ValueError:
        return render_message_page("没有成功，请刷新后再试。", status_code=400)
    try:
        response = service.update_keeper_session_lifecycle(
            session_id,
            UpdateSessionLifecycleRequest(
                operator_id=form.get("operator_id", ""),
                target_status=form.get("target_status", ""),
                opening_ties=parse_opening_ties(form),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-lifecycle-updated",
            receipt_event_id=response.receipt_event_id, fragment="keeper-live-controls",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/participants/{actor_id}/attendance",
    response_class=HTMLResponse,
)
async def web_app_keeper_participant_attendance(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.update_keeper_participant_attendance(
            session_id,
            KeeperParticipantAttendanceRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                actor_id=actor_id,
                status=normalize_form_text(form.get("status")) or "",
                keeper_npc_sweep_defense_proxy_enabled=(
                    normalize_form_text(
                        form.get("keeper_npc_sweep_defense_proxy_enabled")
                    )
                    == "true"
                ),
                absence_reason=normalize_form_text(form.get("absence_reason")),
                expected_state_version=(
                    _parse_optional_state_version(form.get("expected_state_version"))
                    or 0
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "participant_attendance",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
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
    form = await read_form_payload(request)
    try:
        response = service.record_keeper_purchase(
            session_id,
            KeeperPurchaseRequest(
                operator_id=form.get("operator_id", ""),
                actor_id=form.get("actor_id", ""),
                item_name=form.get("item_name", ""),
                price_cents=_parse_usd_to_cents(form.get("price_usd")),
                consistent_with_living_standard=(
                    normalize_form_text(
                        form.get("consistent_with_living_standard")
                    )
                    == "true"
                ),
                add_to_inventory=(
                    normalize_form_text(form.get("add_to_inventory")) == "true"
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
            detail=explain(exc),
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
    form = await read_form_payload(request)
    try:
        response = service.open_investigator_development_phase(
            session_id,
            OpenDevelopmentPhaseRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                interval_label=normalize_form_text(form.get("interval_label")) or "",
                interval_confirmed=(
                    normalize_form_text(form.get("interval_confirmed")) == "true"
                ),
                luck_recovery_enabled=(
                    normalize_form_text(form.get("luck_recovery_enabled")) == "true"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-development-opened",
            receipt_event_id=response.receipt_event_id, fragment="keeper-development-phase",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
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
    form = await read_form_payload(request)
    try:
        response = service.close_investigator_development_phase(
            session_id,
            CloseDevelopmentPhaseRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                skip_remaining_confirmed=(
                    normalize_form_text(form.get("skip_remaining_confirmed")) == "true"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-development-closed",
            receipt_event_id=response.receipt_event_id, fragment="keeper-development-phase",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combined-skill-check-prompts",
    response_class=HTMLResponse,
)
async def web_app_keeper_combined_skill_check_prompt(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        skill_names = [
            skill_name
            for index in range(1, 5)
            if (
                skill_name := normalize_form_text(
                    form.get(f"skill_name_{index}")
                )
            )
        ]
        bonus_dice, penalty_dice = _parse_investigator_dice_modifier(
            normalize_form_text(form.get("dice_modifier")) or "normal"
        )
        service.request_investigator_combined_skill_check(
            session_id,
            KeeperCombinedSkillCheckPromptRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                target_actor_id=(
                    normalize_form_text(form.get("target_actor_id")) or ""
                ),
                source_player_action_id=(
                    normalize_form_text(form.get("source_player_action_id")) or ""
                ),
                skill_names=skill_names,
                resolution_mode=CombinedSkillCheckResolutionMode(
                    normalize_form_text(form.get("resolution_mode")) or ""
                ),
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="combined-skill-check-requested",
            fragment="keeper-combined-skill-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combined-skill-check-prompts/{prompt_action_id}/cancel",
    response_class=HTMLResponse,
)
async def web_app_keeper_combined_skill_check_prompt_cancel(
    session_id: str,
    prompt_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.cancel_investigator_combined_skill_check(
            session_id,
            prompt_action_id,
            KeeperCombinedSkillCheckPromptCancelRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="combined-skill-check-cancelled",
            fragment="keeper-combined-skill-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/opposed-check-prompts",
    response_class=HTMLResponse,
)
async def web_app_keeper_opposed_check_prompt(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        actor_check_kind, actor_check_name = _parse_opposed_check_reference(
            normalize_form_text(form.get("actor_check_ref")) or ""
        )
        actor_bonus_dice, actor_penalty_dice = (
            _parse_investigator_dice_modifier(
                normalize_form_text(form.get("actor_dice_modifier")) or "normal"
            )
        )
        opponent_bonus_dice, opponent_penalty_dice = (
            _parse_investigator_dice_modifier(
                normalize_form_text(form.get("opponent_dice_modifier"))
                or "normal"
            )
        )
        service.request_investigator_opposed_check_prompt(
            session_id,
            KeeperOpposedCheckPromptRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                target_actor_id=(
                    normalize_form_text(form.get("target_actor_id")) or ""
                ),
                source_player_action_id=(
                    normalize_form_text(form.get("source_player_action_id")) or ""
                ),
                actor_check_kind=actor_check_kind,
                actor_check_name=actor_check_name,
                opponent_label=(
                    normalize_form_text(form.get("opponent_label")) or ""
                ),
                opponent_goal=(
                    normalize_form_text(form.get("opponent_goal")) or ""
                ),
                opponent_target_value=int(
                    normalize_form_text(form.get("opponent_target_value")) or "0"
                ),
                actor_bonus_dice=actor_bonus_dice,
                actor_penalty_dice=actor_penalty_dice,
                opponent_bonus_dice=opponent_bonus_dice,
                opponent_penalty_dice=opponent_penalty_dice,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="opposed-check-requested",
            fragment="keeper-opposed-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/opposed-check-prompts/{prompt_action_id}/cancel",
    response_class=HTMLResponse,
)
async def web_app_keeper_opposed_check_prompt_cancel(
    session_id: str,
    prompt_action_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.cancel_investigator_opposed_check_prompt(
            session_id,
            prompt_action_id,
            KeeperOpposedCheckPromptCancelRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="opposed-check-cancelled",
            fragment="keeper-opposed-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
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
    form = await read_form_payload(request)
    try:
        service.request_investigator_san_check(
            session_id,
            KeeperSanCheckPromptRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                target_actor_id=(
                    normalize_form_text(form.get("target_actor_id")) or ""
                ),
                source_label=normalize_form_text(form.get("source_label")) or "",
                success_loss=normalize_form_text(form.get("success_loss")) or "",
                failure_loss=normalize_form_text(form.get("failure_loss")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="san-check-requested",
            fragment="keeper-san-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        service.cancel_investigator_san_check(
            session_id,
            prompt_action_id,
            KeeperSanCheckPromptCancelRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="san-check-cancelled",
            fragment="keeper-san-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/investigators/{actor_id}/sanity-period",
    response_class=HTMLResponse,
)
async def web_app_keeper_sanity_period(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.begin_keeper_sanity_period(
            session_id, actor_id,
            KeeperSanityPeriodRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(form.get("expected_state_version")),
                reason=normalize_form_text(form.get("reason")) or "",
                period_confirmed=form.get("period_confirmed") == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="sanity-period-started", fragment="keeper-sanity-periods",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id,
            detail=(
                "没有保存，请写好原因再试一次。"
                if isinstance(exc, ValidationError) else explain(exc)
            ),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/investigators/{actor_id}/sanity-condition", response_class=HTMLResponse)
async def web_app_keeper_sanity_condition(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.transition_keeper_sanity_condition(session_id, actor_id, KeeperSanityConditionRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=form.get("expected_state_version"),
            operation=form.get("operation"), reason=normalize_form_text(form.get("reason")) or "",
            condition_confirmed=form.get("condition_confirmed") == "true",
            expected_condition_id=normalize_form_text(form.get("expected_condition_id")) or None,
            source_prompt_id=normalize_form_text(form.get("source_prompt_id")) or None,
            kind=normalize_form_text(form.get("kind")) or None,
            manifestation=normalize_form_text(form.get("manifestation")) or None,
            temporary_hours=normalize_form_text(form.get("temporary_hours")) or None,
            game_day_confirmed=form.get("game_day_confirmed") == "true",
            recovery_basis=normalize_form_text(form.get("recovery_basis")) or None,
            elapsed_hours=form.get("elapsed_hours") or 0,
            safe_rest_confirmed=form.get("safe_rest_confirmed") == "true",
            treatment_record_id=normalize_form_text(form.get("treatment_record_id")) or None,
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="sanity-condition-recorded", fragment="keeper-sanity-conditions")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id,
            detail="请写好原因和状态，并勾选确认。" if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/investigators/{actor_id}/sanity-treatment", response_class=HTMLResponse)
async def web_app_keeper_sanity_treatment(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.record_keeper_sanity_treatment(session_id, actor_id, KeeperSanityTreatmentRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=form.get("expected_state_version"), method=form.get("method"),
            month=normalize_form_text(form.get("month")) or "", reason=normalize_form_text(form.get("reason")) or "",
            month_confirmed=form.get("month_confirmed") == "true", treatment_confirmed=form.get("treatment_confirmed") == "true",
            therapist_id=normalize_form_text(form.get("therapist_id")) or None,
            therapist_skill=normalize_form_text(form.get("therapist_skill")) or None,
            difficulty=form.get("difficulty") or "regular", dice_source=form.get("dice_source") or "server",
            roll_total=normalize_form_text(form.get("roll_total")) or None,
            effect_roll=normalize_form_text(form.get("effect_roll")) or None,
            recovery_roll=normalize_form_text(form.get("recovery_roll")) or None,
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="sanity-treatment-recorded", fragment="keeper-sanity-treatments")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id,
            detail="请检查年月、治疗的人和骰点。" if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/investigators/{actor_id}/sanity-treatment-ruling", response_class=HTMLResponse)
async def web_app_keeper_sanity_treatment_ruling(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.override_keeper_sanity_treatment_suspension(session_id, actor_id, KeeperSanityTreatmentRulingRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=form.get("expected_state_version"), reason=normalize_form_text(form.get("reason")) or "",
            ruling_confirmed=form.get("ruling_confirmed") == "true",
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="sanity-treatment-ruling-recorded", fragment="keeper-sanity-treatments")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail="没有保存，请再确认一次。" if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/san-aftermath/{prompt_id}/int-check", response_class=HTMLResponse)
async def web_app_keeper_san_int_check(
    session_id: str, prompt_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        if form.get("operator_id") != session.keeper_id:
            raise PermissionError("只有主持人能这样做。")
        service.perform_san_int_check(session_id, prompt_id, SanIntCheckRequest(
            actor_id=session.keeper_id, expected_state_version=form.get("expected_state_version"),
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="san-int-recorded", fragment="keeper-san-aftermath")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/san-aftermath/{prompt_id}/int-check", response_class=HTMLResponse)
async def web_app_investigator_san_int_check(
    session_id: str, viewer_id: str, prompt_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.perform_san_int_check(session_id, prompt_id, SanIntCheckRequest(
            actor_id=viewer_id, expected_state_version=form.get("expected_state_version"),
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/investigator/{viewer_id}", result="san-int-recorded", fragment="investigator-san-int")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id,
            detail=explain(exc), status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        expected_state_version = _parse_optional_state_version(
            form.get("expected_state_version")
        )
        if expected_state_version is None:
            raise ValueError("san_aftermath_state_conflict")
        service.update_keeper_prompt_status(
            session_id,
            prompt_id,
            UpdateKeeperPromptRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=expected_state_version,
                status=KeeperPromptStatus.COMPLETED,
                aftermath_label=normalize_form_text(
                    form.get("aftermath_label")
                ),
                duration_rounds=form.get("duration_rounds"),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="san-aftermath-resolved",
            fragment="keeper-san-aftermath",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        expected_state_version = _parse_optional_state_version(
            form.get("expected_state_version")
        )
        if expected_state_version is None:
            raise ValueError("san_aftermath_state_conflict")
        service.clear_keeper_san_aftermath(
            session_id,
            resolution_action_id,
            ClearSanAftermathRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=expected_state_version,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="san-aftermath-cleared",
            fragment="keeper-san-aftermath",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        decision = service.decide_investigator_pushed_check(
            session_id,
            KeeperPushCheckDecisionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                decision=normalize_form_text(form.get("decision")) or "",
                failure_consequence=normalize_form_text(
                    form.get("failure_consequence")
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
            push_request_action_id=push_request_action_id,
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result=(
                "push-check-authorized"
                if decision.decision.value == "approve"
                else "push-check-rejected"
            ),
            fragment="keeper-push-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form: dict[str, str] = {}
    queue_query: KeeperPromptQueueQuery | None = None
    try:
        queue_query = _collaboration_queue_return(request)
        form = await read_collaboration_queue_form(request, "clue_share") if queue_query else await read_form_payload(request)
        decision = service.decide_investigator_clue_share(
            session_id,
            KeeperClueShareDecisionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                decision=normalize_form_text(form.get("decision")) or "",
                keeper_note=normalize_form_text(form.get("keeper_note")),
                expected_state_version=keeper_prompt_version(form) if queue_query else _parse_optional_state_version(form.get("expected_state_version")),
                **clue_remote_contact_form_values(form),
                **scene_introduction_form_values(form),
            ),
            clue_share_request_action_id=clue_share_request_action_id,
        )
        if queue_query:
            return RedirectResponse(queue_href(session_id, queue_query, prompt=f"clue_share:{clue_share_request_action_id}") + '#keeper-prompt-detail', status_code=303)
        approved = decision.decision.value == "approve"
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="clue-share-approved" if approved else "clue-share-rejected",
            fragment="keeper-clue-share-receipt" if approved else "keeper-clue-share-control",
            receipt_event_id=decision.authoritative_event.event_id if approved else None,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if queue_query or "return_to_queue" in request.query_params:
            return _collaboration_queue_error(service, session_id, queue_query or KeeperPromptQueueQuery(source="collaboration"), f"clue_share:{clue_share_request_action_id}", exc, form)
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        service.cancel_investigator_pushed_check_authorization(
            session_id,
            KeeperPushCheckAuthorizationCancelRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
            push_authorization_action_id=authorization_action_id,
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper",
            result="push-check-cancelled",
            fragment="keeper-push-check-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post('/sessions/{session_id}/keeper/combat/unopposed-attack', response_class=HTMLResponse)
async def web_app_keeper_unopposed_attack(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.resolve_keeper_unopposed_npc_attack(session_id, KeeperUnopposedNpcAttackRequest.model_validate(dict(form)))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='unopposed-attack-returned',
                                   fragment='keeper-live-controls')
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post('/sessions/{session_id}/keeper/npc-conflict-action/cancel', response_class=HTMLResponse)
async def web_app_keeper_cancel_npc_attack(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        values: dict[str, Any] = dict(form)
        values['round_number'] = int(values.get('round_number') or 0)
        values['target_actor_ids'] = json.loads(str(values.get('target_actor_ids') or 'null'))
        service.cancel_keeper_npc_attack(session_id, KeeperNpcAttackCancelRequest.model_validate(values))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='pending-attack-returned',
                                   fragment='keeper-live-controls')
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post('/sessions/{session_id}/keeper/conflict-action/cancel', response_class=HTMLResponse)
async def web_app_keeper_cancel_pending_attack(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        values: dict[str, Any] = dict(form)
        values['round_number'] = int(values.get('round_number') or 0)
        service.cancel_keeper_pending_attack(session_id, KeeperPendingAttackCancelRequest.model_validate(values))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='pending-attack-returned',
                                   fragment='keeper-live-controls')
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/combat/start", response_class=HTMLResponse)
async def web_app_keeper_combat_start(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        form = await read_combat_start_form(request)
        session, _, _, _ = service.get_keeper_workspace(session_id)
        npc_actor_ids, pair_distances, legacy_distances = combat_start_selection(form, session)
        response = service.start_combat_context(
            session_id,
            StartCombatContextRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                starting_actor_id=(
                    normalize_form_text(form.get("starting_actor_id")) or None
                ),
                npc_actor_ids=npc_actor_ids,
                participant_npc_distance_feet=pair_distances,
                npc_distance_feet=legacy_distances,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-distance",
    response_class=HTMLResponse,
)
async def web_app_keeper_combat_npc_distance(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.set_keeper_combat_npc_distance(
            session_id,
            KeeperCombatNpcDistanceRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                participant_actor_id=(
                    normalize_form_text(form.get("participant_actor_id")) or ""
                ),
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                distance_feet=int(
                    normalize_form_text(form.get("distance_feet")) or "-1"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                distance_confirmed=(
                    normalize_form_text(form.get("distance_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "combat_npc_distance",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/sweep-transition",
    response_class=HTMLResponse,
)
async def web_app_keeper_combat_sweep_transition(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.set_keeper_combat_sweep_transition(
            session_id,
            KeeperCombatSweepTransitionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                shooter_actor_id=(
                    normalize_form_text(form.get("shooter_actor_id")) or ""
                ),
                first_target_actor_id=(
                    normalize_form_text(form.get("first_target_actor_id")) or ""
                ),
                second_target_actor_id=(
                    normalize_form_text(form.get("second_target_actor_id")) or ""
                ),
                distance_feet=int(
                    normalize_form_text(form.get("distance_feet")) or "-1"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                distance_confirmed=(
                    normalize_form_text(form.get("distance_confirmed")) == "true"
                ),
                within_sweep_arc_confirmed=(
                    normalize_form_text(form.get("within_sweep_arc_confirmed"))
                    == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "combat_sweep_transition",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-attack/declare",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_attack_declare(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.declare_keeper_npc_attack(
            session_id,
            KeeperNpcAttackDeclarationRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                target_actor_id=normalize_form_text(form.get("target_actor_id")) or "",
                attack_mode=(
                    normalize_form_text(form.get("attack_mode"))
                    or NpcAttackMode.MELEE.value
                ),
                shot_count=(
                    _parse_optional_state_version(form.get("shot_count")) or 1
                ),
                firing_mode=(
                    normalize_form_text(form.get("firing_mode"))
                    or FirearmFiringMode.DISCRETE.value
                ),
                automatic_rounds=_parse_optional_state_version(
                    form.get("automatic_rounds")
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                declaration_confirmed=(
                    normalize_form_text(form.get("declaration_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-attack-declared",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-automatic-fire-sweep/declare",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_automatic_fire_sweep_declare(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        targets: list[KeeperNpcAutomaticFireSweepTargetAllocation] = []
        for target_number in range(1, 5):
            target_actor_id = normalize_form_text(
                form.get(f"target_actor_id_{target_number}")
            )
            if not target_actor_id:
                continue
            targets.append(
                KeeperNpcAutomaticFireSweepTargetAllocation(
                    target_actor_id=target_actor_id,
                    rounds_to_fire=(
                        _parse_optional_state_version(
                            form.get(f"rounds_to_fire_{target_number}")
                        )
                        or 0
                    ),
                )
            )
        response = service.declare_keeper_npc_automatic_fire_sweep(
            session_id,
            KeeperNpcAutomaticFireSweepDeclarationRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                targets=targets,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                declaration_confirmed=(
                    normalize_form_text(form.get("declaration_confirmed"))
                    == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_automatic_fire_sweep_declaration",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-automatic-fire-sweep/proxy-response",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_automatic_fire_sweep_proxy_response(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_npc_automatic_fire_sweep_proxy_response(
            session_id,
            KeeperNpcAutomaticFireSweepProxyResponseRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                target_actor_id=(
                    normalize_form_text(form.get("target_actor_id")) or ""
                ),
                response_mode=normalize_form_text(form.get("response_mode")) or "",
                expected_state_version=(
                    _parse_optional_state_version(form.get("expected_state_version"))
                    or 0
                ),
                absence_and_proxy_confirmed=(
                    normalize_form_text(
                        form.get("absence_and_proxy_confirmed")
                    )
                    == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_automatic_fire_sweep_proxy_response",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-fighting-maneuver/declare",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_fighting_maneuver_declare(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        effect = FightingManeuverEffect(
            normalize_form_text(form.get("effect")) or ""
        )
        subject_label = normalize_form_text(form.get("subject_label")) or None
        if effect != FightingManeuverEffect.DISARM:
            subject_label = None
        response = service.declare_keeper_npc_fighting_maneuver(
            session_id,
            KeeperNpcFightingManeuverDeclarationRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                target_actor_id=(
                    normalize_form_text(form.get("target_actor_id")) or ""
                ),
                effect=effect,
                subject_label=subject_label,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                declaration_confirmed=(
                    normalize_form_text(form.get("declaration_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_fighting_maneuver_declaration",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-melee-defense",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_melee_defense(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_npc_melee_defense(
            session_id,
            KeeperNpcMeleeDefenseRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                defense_mode=normalize_form_text(form.get("defense_mode")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                response_confirmed=(
                    normalize_form_text(form.get("response_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-melee-defense-resolved",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-fighting-maneuver-defense",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_fighting_maneuver_defense(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_npc_fighting_maneuver_defense(
            session_id,
            KeeperNpcFightingManeuverDefenseRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                defense_mode=normalize_form_text(form.get("defense_mode")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                response_confirmed=(
                    normalize_form_text(form.get("response_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_fighting_maneuver_defense",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-fighting-maneuver-effect/clear",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_fighting_maneuver_effect_clear(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.clear_keeper_npc_fighting_maneuver_effect(
            session_id,
            KeeperNpcFightingManeuverEffectClearRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                effect_id=normalize_form_text(form.get("effect_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                removal_confirmed=(
                    normalize_form_text(form.get("removal_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_fighting_maneuver_effect_clear",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/investigator-fighting-maneuver-effect/clear",
    response_class=HTMLResponse,
)
async def web_app_keeper_investigator_fighting_maneuver_effect_clear(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.clear_keeper_investigator_fighting_maneuver_effect(
            session_id,
            KeeperInvestigatorFightingManeuverEffectClearRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                actor_id=normalize_form_text(form.get("actor_id")) or "",
                effect_id=normalize_form_text(form.get("effect_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                removal_confirmed=(
                    normalize_form_text(form.get("removal_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "investigator_fighting_maneuver_effect_clear",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-firearm/aim",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_firearm_aim(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.aim_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmAimRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                target_actor_id=(
                    normalize_form_text(form.get("target_actor_id")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                aim_confirmed=(
                    normalize_form_text(form.get("aim_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_firearm_aim",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-firearm/reload",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_firearm_reload(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.reload_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmReloadRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                reload_confirmed=(
                    normalize_form_text(form.get("reload_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_firearm_reload",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/npc-firearm/repair",
    response_class=HTMLResponse,
)
async def web_app_keeper_npc_firearm_repair(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.repair_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmRepairRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
                repair_confirmed=(
                    normalize_form_text(form.get("repair_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "npc_firearm_repair",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/combat/advance", response_class=HTMLResponse)
async def web_app_keeper_combat_advance(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/combat/end", response_class=HTMLResponse)
async def web_app_keeper_combat_end(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.end_combat_context(
            session_id,
            EndCombatContextRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                end_reason=CombatEndReason(
                    normalize_form_text(form.get("end_reason")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/combat/withdraw", response_class=HTMLResponse)
async def web_app_keeper_combat_withdraw(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        event = service.withdraw_keeper_combat_investigator(
            session_id, KeeperCombatWithdrawalRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                actor_ids=[normalize_form_text(form.get("actor_id")) or ""],
                assisted_actor_id=normalize_form_text(form.get("assisted_actor_id")) or None,
                rescue_confirmed=form.get("rescue_confirmed") == "true",
                target_scene_id=normalize_form_text(form.get("target_scene_id")) or "",
                reason=normalize_form_text(form.get("reason")) or "",
                public_title=normalize_form_text(form.get("public_title")) or None,
                public_summary=normalize_form_text(form.get("public_summary")) or None,
                source_player_action_ids=_selected_player_turn_resolution_source_ids(form),
                transition_confirmed=form.get("transition_confirmed") == "true",
                keeper_override_confirmed=form.get("keeper_override_confirmed") == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        detail = explain(exc)
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=detail, status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/combat/arrive", response_class=HTMLResponse)
async def web_app_keeper_combat_arrival(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        event = service.arrive_keeper_combat_investigator(session_id, KeeperCombatArrivalRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            actor_ids=[normalize_form_text(form.get("actor_id")) or ""],
            target_scene_id=normalize_form_text(form.get("target_scene_id")) or "",
            reason=normalize_form_text(form.get("reason")) or "",
            arrival_timing=normalize_form_text(form.get("arrival_timing")) or "next_round",
            tie_order_confirmed=form.get("tie_order_confirmed") == "true",
            tie_before_actor_id=normalize_form_text(form.get("tie_before_actor_id")) or None,
            npc_introductions_confirmed=form.get("npc_introductions_confirmed") == "true",
            npc_distance_feet={key.removeprefix("arrival_npc_distance__"): int(value)
                               for key, value in form.items() if key.startswith("arrival_npc_distance__")},
            public_title=normalize_form_text(form.get("public_title")) or None,
            public_summary=normalize_form_text(form.get("public_summary")) or None,
            source_player_action_ids=_selected_player_turn_resolution_source_ids(form),
            transition_confirmed=form.get("transition_confirmed") == "true",
            keeper_override_confirmed=form.get("keeper_override_confirmed") == "true",
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
                                   fragment="keeper-combat-arrivals", receipt_event_id=event.event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/chase/start", response_class=HTMLResponse)
async def web_app_keeper_chase_start(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        quarry_id = normalize_form_text(form.get("quarry_id")) or ""
        pursuer_actor_ids = [
            participant.actor_id
            for participant in session.participants
            if participant.kind.value == "human" and participant.actor_id != quarry_id
            and participant.actor_id in investigators_at_scene(session)
        ]
        if form.get("participant_selection") == "explicit":
            pursuer_actor_ids = [actor_id for actor_id in pursuer_actor_ids
                                 if form.get(f"chase_actor_{actor_id}") == "true"]
            if not pursuer_actor_ids:
                raise ValueError("请至少勾选一名在场的调查员。")
        response = service.start_chase_context(
            session_id,
            StartChaseRequest(
                direction=normalize_form_text(form.get("direction")) or ChaseDirection.PURSUIT.value,
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                quarry_id=quarry_id,
                quarry_movement_rate=form.get("quarry_movement_rate") or "",
                pursuer_actor_ids=pursuer_actor_ids,
                starting_lead=form.get("starting_lead") or "",
                escape_threshold=form.get("escape_threshold") or "",
                difficulty=normalize_form_text(form.get("difficulty")) or "regular",
                obstacle_label=normalize_form_text(form.get("obstacle_label")) or "",
                public_stage_goal=normalize_form_text(form.get("public_stage_goal")) or "追上目标",
                max_rounds=form.get("max_rounds") or "",
                rules_profile=(
                    normalize_form_text(form.get("rules_profile"))
                    or ChaseRulesProfile.LEGACY_GAP.value
                ),
                quarry_dexterity=form.get("quarry_dexterity") or 50,
                quarry_speed_check_adjustment=(
                    form.get("quarry_speed_check_adjustment") or 0
                ),
                obstacle_kind=(
                    normalize_form_text(form.get("obstacle_kind"))
                    or ChaseObstacleKind.HAZARD.value
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/chase/stage", response_class=HTMLResponse)
async def web_app_keeper_chase_stage(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.update_chase_stage(
            session_id,
            UpdateChaseStageRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                public_stage_goal=normalize_form_text(form.get("public_stage_goal")) or "",
                risk_node_label=normalize_form_text(form.get("risk_node_label")) or "",
                difficulty=normalize_form_text(form.get("difficulty")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post('/sessions/{session_id}/keeper/chase/obstacle/place', response_class=HTMLResponse)
async def web_app_keeper_chase_obstacle_place(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        event = service.place_keeper_chase_obstacle(session_id, KeeperChaseObstaclePlacementRequest(
            operator_id=str(form.get('operator_id') or ''), expected_state_version=int(form.get('expected_state_version') or 0),
            chase_id=str(form.get('chase_id') or ''), label=str(form.get('label') or ''),
            position=int(form.get('position') or 0), kind=str(form.get('kind') or 'hazard'),
            difficulty=str(form.get('difficulty') or 'regular'), placement_confirmed=form.get('placement_confirmed') == 'true'))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='conflict-control-recorded',
                                  fragment='keeper-chase-control', receipt_event_id=event.event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post('/sessions/{session_id}/keeper/chase/quarry/action', response_class=HTMLResponse)
async def web_app_keeper_quarry_chase_action(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        event = service.perform_quarry_chase_action(session_id, KeeperQuarryChaseActionRequest(
            **quarry_form_parameters(form, keeper=True), operator_id=str(form.get('operator_id') or ''),
            verified_target_value=int(form['verified_target_value']) if form.get('verified_target_value') else None,
            value_verified=form.get('value_verified') == 'true'))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='conflict-control-recorded',
                                  fragment='keeper-chase-control', receipt_event_id=event.event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post('/sessions/{session_id}/investigator/{viewer_id}/chase/quarry-action', response_class=HTMLResponse)
async def web_app_investigator_quarry_chase_action(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        _require_investigator_self_role(request, session_id, viewer_id)
        event = service.perform_quarry_chase_action(session_id, InvestigatorQuarryChaseActionRequest(
            **quarry_form_parameters(form, keeper=False), actor_id=viewer_id))
        return _redirect_with_result(f'/app/sessions/{session_id}/investigator/{viewer_id}', result='chase-action-recorded',
                                  fragment='investigator-action-tools', receipt_action_id=event.structured_payload['authoritative_action_id'])
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(service=service, session_id=session_id, viewer_id=viewer_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/chase/obstacle/remove", response_class=HTMLResponse)
async def web_app_keeper_chase_obstacle_remove(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        event = service.remove_keeper_chase_obstacle(session_id, KeeperChaseObstacleRemovalRequest(
            operator_id=normalize_form_text(form.get('operator_id')) or '',
            expected_state_version=int(form.get('expected_state_version') or 0),
            chase_id=normalize_form_text(form.get('chase_id')) or '',
            obstacle_id=normalize_form_text(form.get('obstacle_id')) or '',
            reason=normalize_form_text(form.get('reason')) or '',
            removal_confirmed=form.get('removal_confirmed') == 'true',
        ))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='conflict-control-recorded',
                                   fragment='keeper-chase-control', receipt_event_id=event.event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/chase/participant-exit", response_class=HTMLResponse)
async def web_app_keeper_chase_participant_exit(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        event = service.exit_keeper_chase_participant(session_id, KeeperChaseParticipantExitRequest(
            operator_id=normalize_form_text(form.get('operator_id')) or '',
            expected_state_version=int(form.get('expected_state_version') or 0),
            chase_id=normalize_form_text(form.get('chase_id')) or '',
            actor_id=normalize_form_text(form.get('actor_id')) or '',
            reason=normalize_form_text(form.get('reason')) or '',
            exit_confirmed=form.get('exit_confirmed') == 'true',
        ))
        return _redirect_with_result(f'/app/sessions/{session_id}/keeper', result='conflict-control-recorded',
                                   fragment='keeper-chase-control', receipt_event_id=event.event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/chase/decision", response_class=HTMLResponse)
async def web_app_keeper_chase_decision(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                decision=KeeperChaseDecision(
                    normalize_form_text(form.get("decision")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="conflict-control-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/chase/firearm-resolution",
    response_class=HTMLResponse,
)
async def web_app_keeper_chase_firearm_resolution(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_chase_npc_firearm_attack(
            session_id,
            KeeperChaseNpcFirearmResolutionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                distance_feet=form.get("distance_feet") or 0,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
                range_confirmed=(
                    normalize_form_text(form.get("range_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "chase_npc_firearm_resolution",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/chase/melee-defense",
    response_class=HTMLResponse,
)
async def web_app_keeper_chase_melee_defense(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_chase_npc_melee_defense(
            session_id,
            KeeperChaseNpcMeleeDefenseRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                npc_id=normalize_form_text(form.get("npc_id")) or "",
                defense_mode=normalize_form_text(form.get("defense_mode")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
                response_confirmed=(
                    normalize_form_text(form.get("response_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "chase_npc_melee_defense",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/wounds/{actor_id}/consciousness", response_class=HTMLResponse)
async def web_app_keeper_wound_consciousness(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        form = await read_form_payload(request)
        payload = dict(form)
        payload["check_confirmed"] = form.get("check_confirmed") == "true"
        event_id = service.record_keeper_wound_consciousness(
            session_id, actor_id, KeeperWoundConsciousnessRequest.model_validate(payload),
        )
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="wound-consciousness-recorded",
                                   receipt_event_id=event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
                                             detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/wounds/{actor_id}/resolve", response_class=HTMLResponse)
async def web_app_keeper_wound_resolution(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_wound_status(
            session_id,
            actor_id,
            KeeperWoundResolutionRequest(
                operator_id=form.get("operator_id", ""),
                resolution=normalize_form_text(form.get("resolution")) or "",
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
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/wounds/{actor_id}/recover", response_class=HTMLResponse)
async def web_app_keeper_wound_recovery(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.record_keeper_wound_recovery(
            session_id,
            actor_id,
            KeeperWoundRecoveryRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                elapsed_days=int(form.get("elapsed_days") or 0),
                rest_quality=normalize_form_text(form.get("rest_quality")) or "standard",
                medical_caregiver_actor_id=(
                    normalize_form_text(form.get("medical_caregiver_actor_id")) or None
                ),
                elapsed_interval_confirmed=(
                    normalize_form_text(form.get("elapsed_interval_confirmed")) == "true"
                ),
                use_world_clock=(
                    normalize_form_text(form.get("use_world_clock")) == "true"
                ),
            ),
        )
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="keeper-wound-recovery-recorded",
                                   receipt_event_id=response.authoritative_event.event_id,
                                   fragment="keeper-recovery-receipt")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/wounds/{actor_id}/treat", response_class=HTMLResponse)
async def web_app_keeper_wound_treatment(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_treatment_form(request)
        payload = {key: value for key, value in form.items() if value != ""}
        event_id = service.record_keeper_wound_treatment(
            session_id, actor_id, KeeperWoundTreatmentRequest.model_validate({
                **payload, "pushed": form.get("pushed") == "true",
                "timing_confirmed": form.get("timing_confirmed") == "true",
                "treatment_confirmed": form.get("treatment_confirmed") == "true",
            }),
        )
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="wound-treatment-recorded",
                                   receipt_event_id=event_id, fragment=f"wound-treatment-{actor_id}")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
                                             detail=explain(exc), status_code=_exception_status_code(exc))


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
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.record_keeper_magic_point_recovery(
            session_id,
            actor_id,
            KeeperMagicPointRecoveryRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                elapsed_hours=int(form.get("elapsed_hours") or 0),
                elapsed_interval_confirmed=(
                    normalize_form_text(form.get("elapsed_interval_confirmed")) == "true"
                ),
                use_world_clock=(
                    normalize_form_text(form.get("use_world_clock")) == "true"
                ),
            ),
        )
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="keeper-magic-point-recovery-recorded",
                                   receipt_event_id=response.authoritative_event.event_id,
                                   fragment="keeper-recovery-receipt")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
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
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.initialize_keeper_world_time(
            session_id,
            KeeperWorldTimeInitializeRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                game_day=int(form.get("game_day") or 0),
                hour=int(form.get("hour") or 0),
                minute=int(form.get("minute") or 0),
                calendar_date=normalize_form_text(form.get("calendar_date")) or None,
                reason=normalize_form_text(form.get("reason")) or "",
                time_position_confirmed=(
                    normalize_form_text(form.get("time_position_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-time-initialized",
            fragment="keeper-world-time", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/world-time/calendar", response_class=HTMLResponse)
async def web_app_keeper_world_calendar_anchor(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        result = service.anchor_keeper_world_calendar(session_id, KeeperWorldCalendarAnchorRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            calendar_date=normalize_form_text(form.get("calendar_date")) or "",
            calendar_anchor_confirmed=(normalize_form_text(form.get("calendar_anchor_confirmed")) == "true"),
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="keeper-calendar-anchored",
                                   fragment="keeper-world-time", receipt_event_id=result.authoritative_event.event_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
                                               detail=explain(exc), status_code=_exception_status_code(exc))


@router.post(
    "/sessions/{session_id}/keeper/world-time/adopt-campaign",
    response_class=HTMLResponse,
)
async def web_app_keeper_campaign_world_time_adopt(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.adopt_keeper_campaign_world_time(
            session_id,
            KeeperCampaignWorldTimeAdoptRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_session_id=(
                    normalize_form_text(form.get("source_session_id")) or ""
                ),
                reason=normalize_form_text(form.get("reason")) or "",
                adoption_confirmed=(
                    normalize_form_text(form.get("adoption_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-campaign-time-adopted",
            fragment="keeper-world-time", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/scenario-clock/start", response_class=HTMLResponse)
async def web_app_keeper_scenario_clock_start(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.start_keeper_scenario_clock(session_id, KeeperScenarioClockStartRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            deadline_minutes=int(form.get("deadline_minutes") or 0),
            reason=normalize_form_text(form.get("reason")) or "",
            clock_start_confirmed=form.get("clock_start_confirmed") == "true",
        ))
        return RedirectResponse(url=f"/app/sessions/{session_id}/keeper#keeper-scenario-pressure", status_code=303)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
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
) -> Response:
    form = await read_form_payload(request)
    try:
        elapsed_minutes = (
            int(form.get("elapsed_hours") or 0) * 60
            + int(form.get("elapsed_minutes_remainder") or 0)
        )
        response = service.advance_keeper_world_time(
            session_id,
            KeeperWorldTimeAdvanceRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                elapsed_minutes=elapsed_minutes,
                reason=normalize_form_text(form.get("reason")) or "",
                elapsed_interval_confirmed=(
                    normalize_form_text(form.get("elapsed_interval_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-time-advanced",
            fragment="keeper-world-time", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/clues",
    response_class=HTMLResponse,
)
async def web_app_keeper_create_clue(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    alternate_paths = normalize_form_text(form.get("alternate_paths")) or ""
    try:
        response = service.create_keeper_clue(
            session_id,
            KeeperClueCreateRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                target_scene_id=normalize_form_text(form.get("target_scene_id")) or None,
                title=normalize_form_text(form.get("title")) or "",
                text=normalize_form_text(form.get("text")) or "",
                core_clue_flag=(
                    normalize_form_text(form.get("core_clue_flag")) == "true"
                ),
                alternate_paths=[
                    path for path in alternate_paths.splitlines() if path.strip()
                ],
                fail_forward_text=(
                    normalize_form_text(form.get("fail_forward_text")) or None
                ),
                registration_confirmed=(
                    normalize_form_text(form.get("registration_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/clues/{clue_id}/handout")
async def web_app_keeper_deliver_handout(
    session_id: str, clue_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _submit_handout(session_id, clue_id, request, service, operation="deliver")


@router.post("/sessions/{session_id}/keeper/clues/{clue_id}/handout/study")
async def web_app_keeper_study_handout(
    session_id: str, clue_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _submit_handout(session_id, clue_id, request, service, operation="study")


@router.post("/sessions/{session_id}/keeper/clues/{clue_id}/handout/check")
async def web_app_keeper_request_study_check(
    session_id: str, clue_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _submit_handout(session_id, clue_id, request, service, operation="check")


@router.post("/sessions/{session_id}/keeper/clues/{clue_id}/handout/pair")
async def web_app_keeper_pair_readers(
    session_id: str, clue_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _submit_handout(session_id, clue_id, request, service, operation="pair")


@router.post("/sessions/{session_id}/investigator/{viewer_id}/answer-visit")
async def investigator_answer_visit(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有受邀的调查员能进入。", status_code=403)
    try:
        form = await read_handout_fields(request)
        if set(form) != {"invitation_id", "expected_state_version", "decision"}:
            raise ValueError("请亲自回应邀谈。")
        await run_in_threadpool(answer_visit, service, session_id, actor=viewer_id, invitation_id=form["invitation_id"],
                                version=keeper_prompt_version(form), decision=form["decision"])
    except (LookupError, PermissionError, ValueError, ConflictError) as exc:
        return await run_in_threadpool(
            _render_app_investigator_from_service, service=service, session_id=session_id, viewer_id=viewer_id,
            detail="没有送到。请刷新，看看他是不是还在这里。", status_code=_exception_status_code(exc),
        )
    heard = form["decision"] == "listen"
    return _redirect_with_result(investigator_href(session_id, viewer_id),
                               result="visit-listened" if heard else "visit-declined",
                               fragment="companion-visits" if heard else None)


@router.post("/sessions/{session_id}/investigator/{viewer_id}/open-letter")
async def investigator_open_letter(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有收件人能打开。", status_code=403)
    try:
        form = await read_handout_fields(request)
        if set(form) != {"letter_id", "expected_state_version", "confirmed"} or form["confirmed"] != "true":
            raise ValueError("请确认亲自领取留信。")
        await run_in_threadpool(open_letter, service, session_id, actor=viewer_id, letter_id=form["letter_id"],
                                version=keeper_prompt_version(form))
    except (LookupError, PermissionError, ValueError, ConflictError) as exc:
        return await run_in_threadpool(
            _render_app_investigator_from_service, service=service, session_id=session_id, viewer_id=viewer_id,
            detail="没有拆开。请刷新页面，你要在留信的地方才能取。", status_code=_exception_status_code(exc),
        )
    return _redirect_with_result(investigator_href(session_id, viewer_id), result="letter-opened", fragment="my-letters")


@router.post("/sessions/{session_id}/investigator/{viewer_id}/midway-reply")
async def investigator_midway_reply(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    headers = {"Cache-Control": "no-store"}
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有收信人能回信。", status_code=403)
    back = investigator_href(session_id, viewer_id) + "#midway-letters"
    words = ""
    try:
        form = await read_handout_fields(request)
        choice = form.get("choice")
        keys = {"letter_id", "revision", "expected_state_version", "choice", "confirmed"}
        if choice == "write":
            keys.add("words")
            words = form.get("words", "").replace("\r\n", "\n").replace("\r", "\n")
        if choice not in {"write", "withdraw"} or form.keys() != keys or form["confirmed"] != "true":
            raise ValueError("请重新打开那封信。")
        await run_in_threadpool(
            propose_midway_reply, service, session_id, actor=viewer_id, letter_id=form["letter_id"],
            version=keeper_prompt_version(form), revision=form["revision"], words=words if choice == "write" else None,
        )
    except (LookupError, PermissionError, ValueError, ConflictError) as exc:
        response = render_web_app_shell(
            title="回信未保存", sidebar_html="",
            body_html='<section class="surface"><h1>回信未保存</h1><p>情况变了，请再看一眼。</p>'
                      + (f'<label>还没发送的文字<textarea readonly>{escape(words)}</textarea></label>' if words else "")
                      + f'<a href="{escape(back)}">回到同伴来信</a></section>',
            status_code=_exception_status_code(exc),
        )
        response.headers.update(headers)
        return response
    return RedirectResponse(back, status_code=303, headers=headers)


def _memory_page(
    service: SessionService, session_id: str, viewer: str | None, url: str, error: str, code: int, unsent: str,
) -> HTMLResponse:
    if viewer is None:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        title = "私人伏笔"
        description = "每位玩家留下一件角色的小事，以后只会还给他自己一次。只问角色，不问玩家的真实生活。"
        sidebar = _render_sidebar(active_section="keeper", session_snapshot=session.model_dump(mode="json"))
    else:
        session, scoped = service.get_investigator_workspace(session_id, viewer_id=viewer)
        title = "我的私下回忆"
        description = "只写角色的经历。你可以不答；重现之前可修改或撤回。不影响行动或结局。"
        sidebar = render_investigator_sidebar(session_id=session_id, viewer_id=viewer,
                                              view=scoped.model_dump(mode="json"), active_section="recap")
    page = render_web_app_shell(
        title=title, sidebar_html=sidebar, status_code=code,
        body_html=_page_head(
            eyebrow="只有本人和主持人看得到", title=title, summary=description,
            actions=[("返回主持台" if viewer is None else "返回我的调查", url.removesuffix("/memories"), "")],
        ) + (_detail_block(error, heading="没有发送") if error else "")
        + (f'<label>还没发出去的文字（可以复制）<textarea readonly rows="4">{escape(unsent)}</textarea></label>'
           if unsent else "")
        + memory_cards(session, url, viewer),
    )
    page.headers["Cache-Control"] = "no-store"
    return page


async def _memory_exchange(
    request: Request, service: SessionService, session_id: str, viewer: str | None,
) -> Response:
    access = request.app.state.session_role_access
    role = "keeper" if viewer is None else viewer
    headers = {"Cache-Control": "no-store"}
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != role:
        return render_message_page("用你自己的身份才能看这一页。", status_code=403)
    base = (f"/app/sessions/{quote(session_id, safe='')}/keeper" if viewer is None
            else investigator_href(session_id, viewer))
    url = base + "/memories"
    error, code, unsent = "", 200, ""
    fields: dict[str, str] = {}
    if request.method == "POST":
        try:
            version, fields = await read_memory_form(request, viewer)
            await run_in_threadpool(change_memory, service, session_id, version=version, **fields)
            return RedirectResponse(url, status_code=303, headers=headers)
        except (LookupError, PermissionError, ValueError, ConflictError) as exc:
            error = ("请检查字数，并填写所有必填内容。" if isinstance(exc, ValidationError)
                     else explain(exc))
            code = _exception_status_code(exc)
            if code == 409:
                unsent = "\n".join(fields[k] for k in ("question", "subject", "detail", "narration") if k in fields)
    try:
        return await run_in_threadpool(_memory_page, service, session_id, viewer, url, error, code, unsent)
    except (LookupError, PermissionError, ValueError) as exc:
        return render_message_page("页面过期了，请从玩家页重新打开。", status_code=_exception_status_code(exc))


@router.get("/sessions/{session_id}/keeper/memories", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/keeper/memories", response_class=HTMLResponse)
async def keeper_private_memories(
    request: Request, session_id: str, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _memory_exchange(request, service, session_id, None)


@router.get("/sessions/{session_id}/investigator/{viewer_id}/memories", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/investigator/{viewer_id}/memories", response_class=HTMLResponse)
async def investigator_private_memory(
    request: Request, session_id: str, viewer_id: str, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _memory_exchange(request, service, session_id, viewer_id)


def _private_exchange_page(
    service: SessionService, session_id: str, viewer_id: str, *, error: str = "", code: int = 200,
    unsent: str = "", decisions: bool = False,
) -> HTMLResponse:
    try:
        session, scoped = service.get_investigator_workspace(session_id, viewer_id=viewer_id)
    except StoredSessionUnreadable:
        raise
    except (LookupError, PermissionError, ValueError) as exc:
        return render_message_page("页面过期了，请从玩家页重新打开。", status_code=_exception_status_code(exc))
    url = investigator_href(session_id, viewer_id)
    title = "我的个人抉择" if decisions else "摘句求助"
    summary = ("只有你和主持人看得到，可以晚点再答。"
               if decisions else "各从自己的资料里摘一句，或只说看法。每次都先经过主持人。")
    actions = [("返回我的调查", url, "")]
    if not decisions:
        actions.append(("看给出的内容", url + "#investigator-notebook-communications", "ghost"))
    response = render_web_app_shell(
        title=title,
        sidebar_html=render_investigator_sidebar(
            session_id=session_id, viewer_id=viewer_id, view=scoped.model_dump(mode="json"), active_section="recap",
        ),
        body_html=_page_head(
            eyebrow="私下遭遇" if decisions else "当面交流", title=title, summary=summary, actions=actions,
        ) + (_detail_block(error, heading="这次没有发送") if error else "")
        + (f'<label>没有交上去的行动<textarea readonly>{escape(unsent)}</textarea></label>' if unsent else "")
        + (render_decisions(session, viewer_id, url) if decisions else render_consultations(session, viewer_id)),
        status_code=code,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/sessions/{session_id}/investigator/{viewer_id}/personal-decisions", response_class=HTMLResponse)
def web_app_personal_decisions(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有调查员本人能看。", status_code=403)
    return _private_exchange_page(service, session_id, viewer_id, decisions=True)


@router.get("/sessions/{session_id}/investigator/{viewer_id}/consultations", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/investigator/{viewer_id}/consultations", response_class=HTMLResponse)
async def web_app_investigator_consultations(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有调查员本人能求助。", status_code=403)
    if request.method == "GET":
        return await run_in_threadpool(_private_exchange_page, service, session_id, viewer_id)
    try:
        step, version = await read_consultation(request, viewer_id, keeper=False)
        await run_in_threadpool(submit_consultation, service, session_id, step, version=version, keeper=False)
        return RedirectResponse(investigator_href(session_id, viewer_id) + "/consultations#my-consultations", status_code=303)
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        return await run_in_threadpool(
            _private_exchange_page, service, session_id, viewer_id, code=_exception_status_code(exc),
            error="请检查收件人、摘句和你的文字。" if isinstance(exc, ValidationError) else str(exc),
        )


@router.post("/sessions/{session_id}/keeper/consultations")
async def web_app_keeper_consultations(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != "keeper":
        return render_message_page("只有主持人能处理求助。", status_code=403)
    try:
        step, version = await read_consultation(request, "", keeper=True)
        await run_in_threadpool(submit_consultation, service, session_id, step, version=version, keeper=True)
        return _redirect_with_result(f"/app/sessions/{quote(session_id, safe='')}/keeper", result="excerpt-updated")
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        return await run_in_threadpool(
            _render_app_keeper_from_service, service=service, session_id=session_id,
            detail="请检查一下。" if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
        )


async def _record_private_check(
    request: Request, service: SessionService, session_id: str, player: str | None, *, section: str,
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != (player or "keeper"):
        return render_message_page("用你自己的身份才能处理。", status_code=403)
    try:
        if section == "sightings":
            sighting, operator, version = await read_sighting_form(request)
            await run_in_threadpool(send_sighting, service, session_id, operator=operator,
                                    version=version, **sighting.model_dump())
            result = "sighting-sent"
        elif section == "field-visits":
            form, operator, version = await read_field_form(request, player)
            await run_in_threadpool(record_field_visit, service, session_id, operator=operator,
                                    keeper=player is None, version=version, **form.model_dump())
            result = "visit-updated"
        else:
            change, operator, version = await read_copy_form(request, player)
            await run_in_threadpool(record_copy_change, service, session_id, change, operator=operator,
                                    keeper=player is None, version=version)
            result = "copy-updated"
        if player is not None:
            return _redirect_with_result(investigator_href(session_id, player), result=result, fragment=f"my-{section}")
        return _redirect_with_result(f"/app/sessions/{quote(session_id, safe='')}/keeper",
                                   result=result, fragment=f"keeper-{section}")
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        detail = "请检查出处、当事人和填写的文字。" if isinstance(exc, ValidationError) else explain(exc)
        if player is not None:
            return await run_in_threadpool(
                _render_app_investigator_from_service, service=service, session_id=session_id, viewer_id=player,
                detail=detail, status_code=_exception_status_code(exc),
            )
        return await run_in_threadpool(
            _render_app_keeper_from_service, service=service, session_id=session_id,
            detail=detail, status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/sightings")
async def web_app_keeper_send_sighting(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _record_private_check(request, service, session_id, None, section="sightings")


@router.post("/sessions/{session_id}/keeper/retrace")
async def web_app_keeper_retrace(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _record_private_check(request, service, session_id, None, section="retrace")


@router.post("/sessions/{session_id}/investigator/{viewer_id}/retrace")
async def web_app_investigator_retrace(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _record_private_check(request, service, session_id, viewer_id, section="retrace")


@router.post("/sessions/{session_id}/keeper/field-visits")
async def web_app_keeper_field_visit(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _record_private_check(request, service, session_id, None, section="field-visits")


@router.post("/sessions/{session_id}/investigator/{viewer_id}/field-visits")
async def web_app_investigator_field_visit(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    return await _record_private_check(request, service, session_id, viewer_id, section="field-visits")


@router.post("/sessions/{session_id}/investigator/{viewer_id}/reading-pairs/{invitation_id}")
async def web_app_investigator_pair_reply(
    session_id: str, viewer_id: str, invitation_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != viewer_id:
        return render_message_page("只有受邀的本人能答复。", status_code=403)
    try:
        choice, version = await read_reply_form(request)
        await run_in_threadpool(
            reply_to_reading, service, session_id, invitation_id, actor=viewer_id, choice=choice, version=version,
        )
        return _redirect_with_result(investigator_href(session_id, viewer_id), result="pairing-replied",
                                   fragment="investigator-live-reading")
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        return await run_in_threadpool(
            _render_app_investigator_from_service, service=service, session_id=session_id, viewer_id=viewer_id,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


async def _submit_handout(
    session_id: str, clue_id: str, request: Request, service: SessionService, *, operation: str,
) -> Response:
    try:
        if operation == "pair":
            decision = await read_pair_form(request)
            await run_in_threadpool(arrange_reading, service, session_id, clue_id, decision)
            result = {"invite": "pairing-invited", "cancel": "pairing-cancelled",
                      "deliver": "handout-delivered"}[getattr(decision, "choice", "invite")]
        elif operation == "check":
            check = await read_study_check_form(request)
            await run_in_threadpool(request_study_check, service, session_id, clue_id, check)
            result = "study-requested"
        elif operation == "study":
            interval = await read_study_form(request)
            finished = await run_in_threadpool(study_page, service, session_id, clue_id, interval)
            result = "study-completed" if finished else "study-progress"
        else:
            selection = await read_delivery_form(request)
            await run_in_threadpool(deliver_page, service, session_id, clue_id, selection)
            result = "handout-delivered"
        return _redirect_with_result(
            f"/app/sessions/{quote(session_id, safe='')}/keeper",
            result=result, fragment="keeper-handout-delivery",
        )
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        return await run_in_threadpool(
            _render_app_keeper_from_service, service=service, session_id=session_id,
            detail="附页没有交出去，请重新选收件人。" if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
        )


def _render_clue_correction_from_service(
    service: SessionService, session_id: str, clue_id: str, *, saved_event: str = "",
    detail: Any = None, status_code: int = 200, working_copy: Mapping[str, str] | None = None,
) -> HTMLResponse:
    snapshot = None
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        snapshot = session.model_dump(mode="json")
        body = render_clue_correction(session, clue_id, saved_event=saved_event, working_copy=working_copy)
    except LookupError as exc:
        body, detail, status_code = '', explain(exc), 404
    return render_web_app_shell(title="更正线索正文", sidebar_html=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body_html=_detail_block(detail, heading="没有保存" if working_copy else "现在不能改这条线索") + body, status_code=status_code)


@router.get("/sessions/{session_id}/keeper/clues/{clue_id}/correction", response_class=HTMLResponse)
def web_app_keeper_clue_correction(
    session_id: str, clue_id: str, saved_event: str = "", service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    return _render_clue_correction_from_service(service, session_id, clue_id, saved_event=saved_event)


@router.post("/sessions/{session_id}/keeper/clues/{clue_id}/correction")
async def web_app_keeper_clue_correction_submit(
    session_id: str, clue_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_clue_correction_form(request)
        event = service.correct_keeper_clue(session_id, clue_id, KeeperClueCorrectionRequest(
            operator_id=form.get("operator_id", ""), expected_state_version=keeper_prompt_version(form),
            text=form.get("text", ""), reason=form.get("reason", ""), correction_confirmed=True,
        ))
        return RedirectResponse(clue_correction_href(session_id, clue_id) + '?' + urlencode({'saved_event': event.event_id}), status_code=303)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_clue_correction_from_service(service, session_id, clue_id, detail=explain(exc),
            status_code=_exception_status_code(exc), working_copy=form or None)


@router.post(
    "/sessions/{session_id}/keeper/scenes",
    response_class=HTMLResponse,
)
async def web_app_keeper_create_scene(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.create_keeper_scene(
            session_id,
            KeeperSceneCreateRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                title=normalize_form_text(form.get("title")) or "",
                summary=normalize_form_text(form.get("summary")) or "",
                phase=normalize_form_text(form.get("phase")) or "investigation",
                creation_confirmed=(
                    normalize_form_text(form.get("creation_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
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
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.transition_keeper_scene(
            session_id,
            KeeperSceneTransitionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                target_scene_id=normalize_form_text(form.get("target_scene_id")) or "",
                reason=normalize_form_text(form.get("reason")) or "",
                public_title=normalize_form_text(form.get("public_title")) or None,
                public_summary=normalize_form_text(form.get("public_summary")) or None,
                source_player_action_ids=(
                    _selected_player_turn_resolution_source_ids(form)
                ),
                accompanying_npc_ids=_selected_accompanying_npc_ids(form),
                npc_travel_confirmed=form.get("npc_travel_confirmed") == "true",
                transition_confirmed=(
                    normalize_form_text(form.get("transition_confirmed")) == "true"
                ),
                keeper_override_confirmed=(
                    normalize_form_text(form.get("keeper_override_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="scene-transitioned",
            fragment="keeper-scene-transition",
            receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/scenes/{scene_id}/introduction", response_class=HTMLResponse)
async def web_app_keeper_scene_introduction(
    session_id: str, scene_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    source_discovery_event_id = normalize_form_text(form.get("source_discovery_event_id")) or None
    source_clue_share_event_id = normalize_form_text(form.get("source_clue_share_event_id")) or None
    try:
        service.introduce_keeper_scene(session_id, scene_id, KeeperSceneIntroductionRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            actor_ids=[key.removeprefix("introduce_actor__") for key, value in form.items()
                       if key.startswith("introduce_actor__") and value == "true"],
            introduction_confirmed=form.get("introduction_confirmed") == "true",
            travel_permission_confirmed=form.get("travel_permission_confirmed") == "true",
            source_discovery_event_id=source_discovery_event_id,
            source_clue_share_event_id=source_clue_share_event_id,
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-scene-introduced",
            fragment="keeper-scene-introductions",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
            receipt_event_id=source_discovery_event_id or source_clue_share_event_id,
            receipt_event_kind="keeper-clue-discovery-recorded" if source_discovery_event_id else "clue-share-approved",
        )


@router.post("/sessions/{session_id}/keeper/travel-request/confirm", response_class=HTMLResponse)
async def web_app_keeper_confirm_travel_request(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        if set(form) - {"operator_id", "expected_state_version", "source_player_action_id", "reason", "transition_confirmed"}:
            raise ValueError("按他们说的去，就不能再改人或地点。")
        service.confirm_investigator_travel_request(session_id, KeeperTravelConfirmationRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            source_player_action_id=normalize_form_text(form.get("source_player_action_id")) or "",
            reason=normalize_form_text(form.get("reason")) or "",
            confirmed=form.get("transition_confirmed") == "true",
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-investigators-moved",
            fragment="keeper-split-movement",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


def _render_group_travel_recheck(
    service: SessionService, request: Request, session_id: str, reason: str, conflict: ConflictError,
) -> HTMLResponse | None:
    access = request.app.state.session_role_access
    if session_role_from_request(request, access, session_id) != "keeper":
        return None
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
    except StoredSessionUnreadable:
        raise
    except LookupError:
        return None
    if session_role_from_request(request, access, session_id) != "keeper":
        return None
    body = _page_head(
        eyebrow="主持台",
        title="重新看抵达安排",
        summary="没有移动任何人。请重新勾选。",
        actions=[("返回主持台", f"/app/sessions/{quote(session_id, safe='')}/keeper#keeper-split-movement", "ghost")],
    ) + _detail_block(explain(conflict), heading="抵达未确认") + (
        '<section class="surface" id="keeper-travel-recheck">'
        '<h2>刚才填写的抵达说明</h2>'
        '<p>这段文字没有发给任何人。要用的话，先看看收件人对不对。</p>'
        f'<label>原说明（只读）<textarea readonly rows="3">{escape(reason)}</textarea></label>'
        '</section>'
    ) + (render_keeper_travel_requests(session, _player_turn_status_payload(session))
         or '<p>没有人说要去别处。</p>')
    response = render_web_app_shell(
        title="重新看抵达安排",
        sidebar_html=_render_sidebar(active_section="keeper", session_snapshot=session.model_dump(mode="json")),
        body_html=body,
        status_code=status.HTTP_409_CONFLICT,
    )
    response.headers.update({"Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "same-origin"})
    return response


@router.post("/sessions/{session_id}/keeper/travel-request/confirm-group", response_class=HTMLResponse)
async def web_app_keeper_confirm_group_travel_request(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        form = await read_group_travel_form(request)
        allowed = {"operator_id", "expected_state_version", "reason", "group_travel_confirmed", "arrival_mode"}
        sources = _selected_player_turn_resolution_source_ids(form)
        if set(form) - allowed - {PLAYER_TURN_RESOLUTION_FIELD_PREFIX + item for item in sources}:
            raise ValueError("一起去的时候，不能再改人或地点。")
        arrival_mode = form.get("arrival_mode", "together")
        if arrival_mode != "together" and arrival_mode != "regroup":
            raise ValueError("请选择同路抵达或分头会合。")
        submission = KeeperGroupTravelConfirmationRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            source_player_action_ids=sources,
            arrival_mode=arrival_mode,
            reason=normalize_form_text(form.get("reason")) or "",
            confirmed=form.get("group_travel_confirmed") == "true",
        )
        try:
            service.confirm_investigator_group_travel_request(session_id, submission)
        except ConflictError as exc:
            recheck = _render_group_travel_recheck(service, request, session_id, submission.reason, exc)
            if recheck is not None:
                return recheck
            raise
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-investigators-moved",
            fragment="keeper-split-movement",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/investigator-movement", response_class=HTMLResponse)
async def web_app_keeper_investigator_movement(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.move_keeper_investigators(
            session_id,
            KeeperInvestigatorSceneRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                actor_ids=[key.removeprefix("move_actor__") for key, value in form.items()
                           if key.startswith("move_actor__") and value == "true"],
                target_scene_id=normalize_form_text(form.get("target_scene_id")) or "",
                reason=normalize_form_text(form.get("reason")) or "",
                public_title=normalize_form_text(form.get("public_title")) or None,
                public_summary=normalize_form_text(form.get("public_summary")) or None,
                source_player_action_ids=_selected_player_turn_resolution_source_ids(form),
                accompanying_npc_ids=_selected_accompanying_npc_ids(form),
                npc_travel_confirmed=form.get("npc_travel_confirmed") == "true",
                transition_confirmed=form.get("transition_confirmed") == "true",
                keeper_override_confirmed=form.get("keeper_override_confirmed") == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-investigators-moved",
            fragment="keeper-split-movement",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/scene-focus", response_class=HTMLResponse)
async def web_app_keeper_scene_focus(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.focus_keeper_investigator_scene(session_id, KeeperSceneFocusRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            actor_id=normalize_form_text(form.get("actor_id")) or "",
            focus_confirmed=form.get("focus_confirmed") == "true",
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-scene-focused",
            fragment="keeper-split-movement",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        response = service.resolve_keeper_group_skill_check(
            session_id,
            KeeperGroupSkillCheckResolutionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                rule_check_receipt_action_ids=(
                    _selected_group_skill_check_receipt_ids(form)
                ),
                skill_mode=GroupSkillCheckSkillMode(
                    normalize_form_text(form.get("skill_mode"))
                    or GroupSkillCheckSkillMode.SHARED_SKILL.value
                ),
                participants_only=form.get("participants_only") == "true",
                resolution_mode=GroupSkillCheckResolutionMode(
                    normalize_form_text(form.get("resolution_mode")) or ""
                ),
                objective_label=(
                    normalize_form_text(form.get("objective_label")) or ""
                ),
                result_narration=(
                    normalize_form_text(form.get("result_narration")) or ""
                ),
                resolution_confirmed=(
                    normalize_form_text(form.get("resolution_confirmed")) == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=RESULT_MESSAGES["group-skill-check-resolved"],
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
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


def _no_roll_narration_fields(form: dict[str, Any]) -> dict[str, Any]:
    return {
        "operator_id": normalize_form_text(form.get("operator_id")) or "",
        "expected_state_version": int(form.get("expected_state_version") or 0),
        "source_player_action_ids": [normalize_form_text(form.get("source_player_action_id")) or ""],
        "narration_text": normalize_form_text(form.get("narration_text")) or "",
        "narration_confirmed": form.get("narration_confirmed") == "true",
        "visibility_scope": normalize_form_text(form.get("visibility_scope")) or "public",
        "recipient_actor_id": normalize_form_text(form.get("recipient_actor_id")) or None,
        "recipient_actor_ids": [str(key).removeprefix("narration_recipient__") for key, value in form.items()
                                if str(key).startswith("narration_recipient__") and value == "true"],
        "audience_expansion_confirmed": form.get("audience_expansion_confirmed") == "true",
    }


@router.post("/sessions/{session_id}/keeper/combat/no-roll-action", response_class=HTMLResponse)
async def web_app_combat_no_roll_action(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        result = service.record_combat_no_roll_action(session_id, KeeperCombatNoRollActionRequest(
            **_no_roll_narration_fields(form),
            combat_started_at=normalize_form_text(form.get("combat_started_at")) or "",
            combat_round_number=int(form.get("combat_round_number") or 0),
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="keeper-narration-recorded",
            fragment="keeper-check-requests", receipt_action_id=result.authoritative_action.action_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/chase/no-roll-action", response_class=HTMLResponse)
async def web_app_chase_no_roll_action(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        result = service.record_chase_no_roll_action(session_id, KeeperChaseNoRollActionRequest(
            **_no_roll_narration_fields(form),
            chase_id=normalize_form_text(form.get("chase_id")) or "",
            chase_action_point_cost=int(form.get("chase_action_point_cost") or 0),
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="keeper-narration-recorded",
            fragment="keeper-check-requests", receipt_action_id=result.authoritative_action.action_id)
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc), status_code=_exception_status_code(exc))


@router.get("/sessions/{session_id}/keeper/simultaneous-narration", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/keeper/simultaneous-narration", response_class=HTMLResponse)
async def web_app_simultaneous_narration(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    url = f"/app/sessions/{session_id}/keeper"
    title = "分队同时揭晓"
    heading = _page_head(
        eyebrow="同时揭晓", title=title,
        summary="每人一条行动。分开写，同时揭晓。",
        actions=[("回到主持台", f"{url}#keeper-manual-narration", "ghost"),
                 ("重新看现场", f"{url}/simultaneous-narration", "ghost")],
    )
    snapshot = None
    status_code = 200
    detail = ""
    form: dict[str, str] = {}
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        snapshot = session.model_dump(mode="json")
        turn = inspect_player_turn(session)
        groups = narration_groups(session, turn.source_actions)
        receipts = {}
        for receipt in turn.rule_check_receipts:
            info = receipt.structured_action
            total, outcome = _effective_rule_check_display(info)
            receipts[str(info.get("source_player_action_id"))] = (
                f"{info.get('check_label') or '检定'} {total}/{info.get('target_value') or '—'} · "
                f"{_roll_outcome_label(outcome)}"
            )
        preview = None
        if request.method == "POST":
            try:
                form = await read_form_payload(request, reject_duplicates=True)
                draft = read_split_review(session, groups, form)
                if form["intent"] != "edit":
                    publish = form["intent"] == "publish"
                    service.simultaneous_narration(session_id, draft, publish_confirmed=publish)
                    if publish:
                        return _redirect_with_result(url, result="split-results-recorded")
                    preview = draft
            except ValueError as exc:
                status_code = 400
                message = ("每组请填写 1 至 2000 字的结果。" if isinstance(exc, ValidationError) else
                           "表单重复或格式不正确，请重新检查。" if str(exc) == "duplicate_form_field" else
                           explain(exc))
                detail = _detail_block(message, heading="还没发送")
        content = render_split_review(
            session, groups, form, preview, receipts=receipts,
        )
    except (ConflictError, LookupError, PermissionError, StoredSessionUnreadable) as exc:
        status_code = _exception_status_code(exc)
        content = _detail_block(explain(exc), heading="没有发送")
        if isinstance(exc, ConflictError):
            # Never silently move stale text onto new recipients or a newer save.
            for i in range(4):
                if text := form.get(f"text_{i}"):
                    content += (f'<label>第 {i + 1} 组旧稿（只能复制）'
                                f'<textarea readonly>{escape(text[:2000])}</textarea></label>')
    response = render_web_app_shell(
        title=title, sidebar_html=_render_sidebar(active_section="keeper", session_snapshot=snapshot),
        body_html=heading + detail + content, status_code=status_code,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post(
    "/sessions/{session_id}/keeper/narration",
    response_class=HTMLResponse,
)
async def web_app_keeper_narration(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        form = await read_keeper_narration_form(request)
        if not normalize_form_text(form.get("visibility_scope")):
            raise ValueError("请先选谁能看到。")
        response = service.record_keeper_narration(
            session_id,
            KeeperNarrationRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                narration_text=normalize_form_text(form.get("narration_text")) or "",
                visibility_scope=(
                    normalize_form_text(form.get("visibility_scope")) or "public"
                ),
                recipient_actor_id=(
                    normalize_form_text(form.get("recipient_actor_id")) or None
                ),
                recipient_actor_ids=[
                    str(key).removeprefix("narration_recipient__")
                    for key, value in form.items()
                    if str(key).startswith("narration_recipient__") and value == "true"
                ],
                source_player_action_ids=(
                    _selected_player_turn_resolution_source_ids(form)
                ),
                narration_confirmed=(
                    normalize_form_text(form.get("narration_confirmed")) == "true"
                ),
                audience_expansion_confirmed=(
                    normalize_form_text(form.get("audience_expansion_confirmed")) == "true"
                ),
                confirmed_beat_id=normalize_form_text(form.get("confirmed_beat_id")) or None,
                beat_outcome_confirmed=(form.get("beat_outcome_confirmed") == "true"),
                track_settlement=parse_track_settlement(form),
                beat_outcome_report=(
                    KeeperOutcomeReportRequest(
                        receiver_actor_id=normalize_form_text(form.get("beat_report_receiver")) or "",
                        keeper_note=normalize_form_text(form.get("beat_report_note")) or "",
                        confirmed=form.get("beat_report_confirmed") == "true",
                    ) if any(form.get(key) for key in ("beat_report_receiver", "beat_report_note", "beat_report_confirmed")) else None
                ),
                beat_outcome_override_confirmed=(form.get("beat_outcome_override_confirmed") == "true"),
                beat_outcome_override_reason=normalize_form_text(form.get("beat_outcome_override_reason")) or None,
                npc_outcome=(
                    KeeperNarrationNpcOutcome(
                        npc_id=normalize_form_text(form.get("npc_outcome_id")) or "",
                        stance=normalize_form_text(form.get("npc_outcome_stance")) or None,
                        introduction_only=form.get("npc_introduction_only") == "true",
                        present_in_current_scene=form.get("npc_outcome_present") == "true",
                        update_confirmed=form.get("npc_outcome_confirmed") == "true",
                    )
                    if any(form.get(key) for key in (
                        "npc_outcome_id", "npc_outcome_stance", "npc_outcome_present", "npc_outcome_confirmed", "npc_introduction_only",
                    )) else None
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-narration-recorded",
            fragment="keeper-manual-narration", receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        response = _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=(keeper_narration_validation_message(exc) if isinstance(exc, ValidationError)
                    else explain(exc)),
            status_code=_exception_status_code(exc),
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "same-origin"
        return response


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
) -> Response:
    form = await read_form_payload(request)
    try:
        service.reveal_keeper_clue(
            session_id,
            clue_id,
            KeeperClueRevealRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                reveal_confirmed=(
                    normalize_form_text(form.get("reveal_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-clue-revealed",
            fragment="keeper-clue-reveal-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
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
) -> Response:
    form = await read_form_payload(request)
    try:
        outcome = normalize_form_text(form.get("outcome")) or ""
        if not outcome:
            raise ValueError("请选一下给多少。")
        session = service.repository.get(session_id)
        title = next((clue.title for clue in session.scenario.clues if clue.clue_id == clue_id), "") if session else ""
        narration = normalize_form_text(form.get("result_narration")) or {
            ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD: "",
            ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION: "没有新的发现。",
        }.get(outcome, f"找到了线索“{title}”。")
        if not narration:
            raise ValueError("只给一部分时，请写下他们看到了什么。")
        response = service.resolve_keeper_clue_discovery(
            session_id,
            clue_id,
            KeeperClueDiscoveryResolutionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_player_action_id=(
                    normalize_form_text(form.get("source_player_action_id")) or ""
                ),
                rule_check_receipt_action_id=(
                    normalize_form_text(form.get("rule_check_receipt_action_id"))
                    or None
                ),
                no_check_required_confirmed=form.get("no_check_required_confirmed") == "true",
                no_check_reason=(normalize_form_text(form.get("no_check_reason")) or "主持人决定不用检定。"
                                 if form.get("no_check_required_confirmed") == "true" else form.get("no_check_reason") or None),
                outcome=outcome,
                recipient_actor_ids=[
                    str(key).removeprefix("discovery_recipient__") for key, value in form.items()
                    if outcome == ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS
                    and str(key).startswith("discovery_recipient__") and value == "true"
                ],
                result_narration=narration,
                resolution_confirmed=(
                    normalize_form_text(form.get("resolution_confirmed")) == "true"
                ),
                # The chosen result already says who will see it.
                audience_expansion_confirmed=form.get("audience_expansion_confirmed") == "true" and outcome in {
                    ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY, ClueDiscoveryOutcomeKind.SHARED_WITH_SELECTED_INVESTIGATORS,
                },
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-clue-discovery-recorded",
            fragment="keeper-clue-discovery-resolution", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/shared-track", response_class=HTMLResponse)
async def web_app_keeper_set_shared_track(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    try:
        try:
            form = await read_form_payload(request, reject_duplicates=True)
            if form.get("public") not in {"true", "false"}:
                raise ValueError("missing scope")
            payload = KeeperSharedTrackRequest.model_validate({
                **form,
                "expected_state_version": int(form.get("expected_state_version") or "0"),
                "track_key": int(form.get("track_key") or "0"),
                "value": int(form.get("value") or "-1"),
                "public": form["public"] == "true", "confirmed": form.get("confirmed") == "true",
            })
        except ValueError as exc:
            raise ValueError("请检查计数、数值和原因。") from exc
        service.set_keeper_shared_track(session_id, payload)
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-shared-track-recorded", fragment="keeper-shared-tracks",
        )
    except (LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/investigator-track", response_class=HTMLResponse)
async def web_app_keeper_set_investigator_track(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.set_keeper_investigator_track(session_id, KeeperInvestigatorTrackRequest(
            operator_id=form.get("operator_id", ""), actor_id=form.get("actor_id", ""),
            expected_state_version=int(form.get("expected_state_version") or "0"),
            track_key=int(form.get("track_key") or "0"), value=int(form.get("value") or "-1"),
            reason=form.get("reason", ""), confirmed=form.get("confirmed") == "true",
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-investigator-track-recorded",
            fragment="keeper-investigator-tracks",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        detail = ("请检查调查员、数值和原因。"
                  if isinstance(exc, ValidationError) else explain(exc))
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=detail, status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/investigators/{actor_id}/character-state",
    response_class=HTMLResponse,
)
async def web_app_keeper_adjust_character_state(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.adjust_keeper_character_state(
            session_id,
            actor_id,
            KeeperCharacterStateAdjustmentRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                target_hit_points=int(form.get("target_hit_points") or 0),
                target_magic_points=int(form.get("target_magic_points") or 0),
                target_sanity=int(form.get("target_sanity") or 0),
                target_luck=int(form.get("target_luck") or 0),
                add_status_effect=(
                    normalize_form_text(form.get("add_status_effect")) or None
                ),
                remove_status_effect=(
                    normalize_form_text(form.get("remove_status_effect")) or None
                ),
                add_temporary_condition=(
                    normalize_form_text(form.get("add_temporary_condition"))
                    or None
                ),
                remove_temporary_condition=(
                    normalize_form_text(form.get("remove_temporary_condition"))
                    or None
                ),
                reason=normalize_form_text(form.get("reason")) or "",
                adjustment_confirmed=(
                    normalize_form_text(form.get("adjustment_confirmed")) == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-character-state-recorded",
            fragment="keeper-live-controls", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/investigators/{actor_id}/inventory",
    response_class=HTMLResponse,
)
async def web_app_keeper_adjust_inventory(
    session_id: str,
    actor_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.adjust_keeper_inventory(
            session_id,
            actor_id,
            KeeperInventoryAdjustmentRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                operation=InventoryAdjustmentOperation(
                    normalize_form_text(form.get("operation")) or ""
                ),
                item_name=normalize_form_text(form.get("item_name")) or "",
                destination_actor_id=(
                    normalize_form_text(form.get("destination_actor_id")) or None
                ),
                reason=normalize_form_text(form.get("reason")) or "",
                adjustment_confirmed=(
                    normalize_form_text(form.get("adjustment_confirmed"))
                    == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "keeper_inventory",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/investigators/{actor_id}/weapon-transfer",
    response_class=HTMLResponse,
)
async def web_app_keeper_transfer_weapon(
    session_id: str, actor_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        result = service.transfer_keeper_weapon(session_id, actor_id, KeeperWeaponTransferRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            weapon_kind=normalize_form_text(form.get("weapon_kind")) or "",
            weapon_id=normalize_form_text(form.get("weapon_id")) or "",
            destination_actor_id=normalize_form_text(form.get("destination_actor_id")) or "",
            reason=normalize_form_text(form.get("reason")) or "",
            transfer_confirmed=normalize_form_text(form.get("transfer_confirmed")) == "true",
        ))
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            notice=result.message,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/combat/weapon-transfer",
    response_class=HTMLResponse,
)
async def web_app_keeper_transfer_combat_weapon(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        result = service.transfer_keeper_combat_weapon(session_id, KeeperCombatWeaponTransferRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            source_actor_id=normalize_form_text(form.get("source_actor_id")) or "",
            combat_action_actor_id=normalize_form_text(form.get("combat_action_actor_id")) or "",
            weapon_kind=normalize_form_text(form.get("weapon_kind")) or "",
            weapon_id=normalize_form_text(form.get("weapon_id")) or "",
            destination_actor_id=normalize_form_text(form.get("destination_actor_id")) or "",
            reason=normalize_form_text(form.get("reason")) or "",
            transfer_confirmed=normalize_form_text(form.get("transfer_confirmed")) == "true",
            reach_confirmed=normalize_form_text(form.get("reach_confirmed")) == "true",
            full_action_confirmed=normalize_form_text(form.get("full_action_confirmed")) == "true",
        ))
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            notice=result.message,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/locations/{scene_id}/state",
    response_class=HTMLResponse,
)
async def web_app_keeper_update_location_state(
    session_id: str,
    scene_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.update_keeper_location_state(
            session_id,
            scene_id,
            KeeperLocationStateRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                access_state=LocationAccessState(
                    normalize_form_text(form.get("access_state")) or ""
                ),
                keeper_condition=(
                    normalize_form_text(form.get("keeper_condition")) or ""
                ),
                known_to_investigators=(
                    normalize_form_text(form.get("known_to_investigators"))
                    == "true"
                ),
                public_summary=(
                    normalize_form_text(form.get("public_summary")) or None
                ),
                update_confirmed=(
                    normalize_form_text(form.get("update_confirmed")) == "true"
                ),
                campaign_memory_source_session_id=(
                    normalize_form_text(
                        form.get("campaign_memory_source_session_id")
                    )
                    or None
                ),
                campaign_reentry_confirmed=(
                    normalize_form_text(form.get("campaign_reentry_confirmed"))
                    == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-location-state-recorded",
            fragment="keeper-location-state-control", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/keeper/npcs",
    response_class=HTMLResponse,
)
async def web_app_keeper_create_npc(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_npc_registration_form(request)
        profile = registration_profile(form)
        response = service.create_keeper_npc(
            session_id,
            KeeperNpcCreateRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                target_scene_id=normalize_form_text(form.get("target_scene_id")) or None,
                name=normalize_form_text(form.get("name")) or "",
                role=normalize_form_text(form.get("role")) or "",
                initial_attitude=normalize_form_text(form.get("initial_attitude")) or "",
                keeper_motivation=normalize_form_text(form.get("keeper_motivation")) or "",
                keeper_fear=normalize_form_text(form.get("keeper_fear")) or None,
                introduce_now=(
                    normalize_form_text(form.get("introduce_now")) == "true"
                ),
                introduction_confirmed=(
                    normalize_form_text(form.get("introduction_confirmed")) == "true"
                ),
                public_note=normalize_form_text(form.get("public_note")) or None,
                registration_confirmed=(
                    normalize_form_text(form.get("registration_confirmed")) == "true"
                ),
                combat_profile=profile,
                combat_profile_confirmed=form.get("npc_1_combat_enabled") == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-npc-registered",
            fragment="keeper-npc-state-control", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=registration_error_copy(exc) if isinstance(exc, ValidationError) else explain(exc),
            status_code=_exception_status_code(exc),
            npc_registration_values=form,
        )


@router.post(
    "/sessions/{session_id}/keeper/npcs/{npc_id}/recall",
    response_class=HTMLResponse,
)
async def web_app_keeper_recall_campaign_npc(
    session_id: str,
    npc_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.recall_keeper_campaign_npc(
            session_id, npc_id,
            KeeperCampaignNpcRecallRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_session_id=normalize_form_text(form.get("source_session_id")) or "",
                recall_confirmed=normalize_form_text(form.get("recall_confirmed")) == "true",
                physical_state_review_confirmed=normalize_form_text(form.get("physical_state_review_confirmed")) == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-campaign-npc-recalled",
            fragment="keeper-campaign-npc-reentry",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
            campaign_reference_feedback=True,
        )


@router.get("/sessions/{session_id}/keeper/npcs/{npc_id}/combat-profile", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/keeper/npcs/{npc_id}/combat-profile", response_class=HTMLResponse)
async def web_app_keeper_npc_profile(
    session_id: str, npc_id: str, request: Request,
    receipt_event_id: str | None = Query(default=None, max_length=96),
    service: SessionService = Depends(get_session_service),
) -> Response:
    access = request.app.state.session_role_access
    if access.is_protected(session_id) and session_role_from_request(request, access, session_id) != "keeper":
        return render_message_page("只有主持人能改战斗资料。", status_code=403)
    values = None
    sidebar_snapshot = None
    detail = ""
    response_status = 200
    try:
        if request.method == "POST":
            values = await read_profile_form(request)
            event = service.revise_keeper_npc_profile(session_id, npc_id, profile_request(values))
            return RedirectResponse(
                npc_profile_href(session_id, npc_id) + "?" + urlencode({"receipt_event_id": event.event_id}),
                status_code=303, headers={"Cache-Control": "no-store"},
            )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        message = (registration_error_copy(exc).replace("人物还没加上", "资料没有保存")
                   if isinstance(exc, ValidationError) else explain(exc))
        detail = _detail_block(message)
        response_status = _exception_status_code(exc)
    try:
        session = service.repository.get(session_id)
        if session is None:
            raise LookupError("这个团的存档打不开。")
        sidebar_snapshot = session.model_dump(mode="json")
        body = render_keeper_npc_profile(session, npc_id, values=values,
                                         receipt_event_id=receipt_event_id if request.method == "GET" else None)
    except (LookupError, ValueError) as exc:
        body = _detail_block(explain(exc))
        response_status = _exception_status_code(exc)
    response = _history_archive_response(title="人物战斗资料 · 只有主持人看得到",
        sidebar=_render_sidebar(active_section="keeper", session_snapshot=sidebar_snapshot),
        body=detail + body, status_code=response_status)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.post("/sessions/{session_id}/keeper/npcs/{npc_id}/health", response_class=HTMLResponse)
async def web_app_keeper_npc_health(
    session_id: str, npc_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.record_keeper_npc_health(session_id, npc_id, KeeperNpcHealthRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            hit_points=int(form.get("hit_points") or ""), kind=form.get("kind") or "",
            reason=form.get("reason") or "", ruling_confirmed=form.get("ruling_confirmed") == "true",
            survival_confirmed=form.get("survival_confirmed") == "true",
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="keeper-npc-health-recorded",
                                   fragment="keeper-npc-health")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/npc-conversations", response_class=HTMLResponse)
async def web_app_keeper_record_npc_conversation(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_npc_conversation_form(request, "record")
        if (form.get("recognition_change") or form.get("peer_npc_id")) and session_role_from_request(
            request, request.app.state.session_role_access, session_id
        ) != "keeper":
            return Response(status_code=403, headers={"Cache-Control": "no-store"})
        service.record_keeper_npc_conversation(
            session_id, normalize_form_text(form.get("npc_id")) or "",
            KeeperNpcConversationRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                kind=form.get("kind") or "", text=form.get("text") or "",
                publish_to_witnesses=form.get("publish_to_witnesses") == "true",
                private_listener_id=form.get("private_listener_id") or None,
                approach_plan_id=form.get("approach_plan_id") or None,
                recognition={"kind": form["recognition_change"], "memory_id": form["memory_record_id"]}
                if form.get("recognition_change") else None,
                recognition_confirmed=form.get("recognition_confirmed") == "true",
                encounter={
                    "peer_npc_id": form["peer_npc_id"], "manner": form["encounter_manner"],
                    "witnesses": [form[key] for key in WITNESS_FIELDS if key in form],
                    "confirmed": form["encounter_confirmed"] == "true",
                } if form.get("peer_npc_id") else None,
                investigation_plan_id=form.get("investigation_plan_id") or None,
                record_confirmed=form.get("record_confirmed") == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-conversation-recorded",
            fragment="keeper-npc-conversations",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/npc-dialogue-resolution", response_class=HTMLResponse)
async def web_app_keeper_resolve_npc_dialogue(
    session_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_npc_conversation_form(request, "reply")
        kind = form.get("kind") or ""
        if "favor_plan_id" in form:
            if "kind" in form:
                raise ValueError("委托只要选接不接，别的不用选。")
            kind = "promise" if form["favor_plan_id"] else "statement"
        if ("favor_plan_id" in form or kind in {"recognize", "reunite"}) and session_role_from_request(
            request, request.app.state.session_role_access, session_id
        ) != "keeper":
            return Response(status_code=403, headers={"Cache-Control": "no-store"})
        decision = kind if kind in {"accept", "fulfilled", "broken", "closed"} else None
        service.resolve_keeper_npc_dialogue(session_id, form.get("npc_id") or "", KeeperNpcDialogueResolutionRequest(
            operator_id=form.get("operator_id") or "", expected_state_version=int(form.get("expected_state_version") or 0),
            source_player_action_id=form.get("source_player_action_id") or "",
            investigation_plan_id=form.get("investigation_plan_id") or None,
            favor_plan_id=form.get("favor_plan_id"),
            clue_seen=form.get("clue_seen") == "true",
            kind=("promise" if decision == "accept" else "statement") if decision or kind in {"recognize", "reunite"} else kind,
            restore_recognition=kind == "recognize",
            reunite_npcs=kind == "reunite",
            pledge_stance=normalize_form_text(form.get("pledge_stance")) or None,
            pledge_stance_confirmed=form.get("pledge_stance_confirmed") == "true",
            pledge_decision=decision, text=form.get("text") or "", dialogue_confirmed=form.get("dialogue_confirmed") == "true",
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-dialogue-resolved",
            fragment="keeper-npc-conversations",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/investigator/{viewer_id}/notebook", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/investigator/{viewer_id}/notebook/{note_id}", response_class=HTMLResponse)
async def web_app_investigator_save_notebook(
    session_id: str, viewer_id: str, request: Request, note_id: str | None = None,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        access = request.app.state.session_role_access
        role = session_role_from_request(request, access, session_id)
        if access.is_protected(session_id) and role is not None and role != viewer_id:
            raise PermissionError("只能保存你自己角色的私人笔记。")
        service.save_investigator_notebook(session_id, InvestigatorNotebookRequest(
            actor_id=viewer_id, expected_state_version=int(form.get("expected_state_version") or 0),
            title=form.get("title") or "", text=form.get("text") or "", status=form.get("status") or "question",
            evidence_selections=read_notebook_evidence_form(form),
        ), note_id=note_id)
        return _render_app_investigator_from_service(service=service, session_id=session_id, viewer_id=viewer_id,
            notice="私人调查笔记已保存。")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(service=service, session_id=session_id, viewer_id=viewer_id,
            detail=explain(exc), status_code=_exception_status_code(exc),
            notebook_draft={"note_id": note_id or "", **{key: form.get(key) or "" for key in (
                "title", "text", "status", "evidence_form_present",
                *(f"evidence_{i}" for i in range(1, 5)), *(f"evidence_relation_{i}" for i in range(1, 5)),
            )}})


@router.post("/sessions/{session_id}/investigator/{viewer_id}/notebook-shares/{note_id}", response_class=HTMLResponse)
@router.post("/sessions/{session_id}/investigator/{viewer_id}/notebook-shares/{note_id}/withdraw", response_class=HTMLResponse)
async def web_app_investigator_notebook_share(
    session_id: str, viewer_id: str, note_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        access = request.app.state.session_role_access
        role = session_role_from_request(request, access, session_id)
        if access.is_protected(session_id) and role != viewer_id:
            raise PermissionError("只能分享自己的笔记，主持人不能代替。")
        withdrawing = request.url.path.endswith("/withdraw")
        form = await read_notebook_share_form(request, "withdraw" if withdrawing else "request")
        if withdrawing:
            service.withdraw_notebook_share(session_id, note_id, NotebookShareWithdrawal(
                actor_id=viewer_id, expected_state_version=share_version(form),
                withdrawal_confirmed=form.get("withdrawal_confirmed") == "true"))
        else:
            service.request_notebook_share(session_id, note_id, NotebookShareRequest(
                actor_id=viewer_id, expected_state_version=share_version(form), source_revision=share_version(form, "source_revision"),
                title=form.get("title", ""), text=form.get("text", ""),
                target_actor_ids=[key.removeprefix("share_target__") for key in form if key.startswith("share_target__")],
                share_confirmed=form.get("share_confirmed") == "true"))
        return _redirect_with_result(f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="notebook-share-updated", fragment="investigator-notebook-communications")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        detail = explain(exc)
        detail = dict(detail) if isinstance(detail, dict) else {"message": str(detail)}
        if form.get("text"):
            detail["errors"] = [{"message": "你刚才写的（没有保存，请自己复制）：" + form["text"]}]
        return _render_app_investigator_from_service(service=service, session_id=session_id, viewer_id=viewer_id,
            detail=detail, status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/notebook-shares/{share_id}/decision", response_class=HTMLResponse)
async def web_app_keeper_notebook_share_decision(
    session_id: str, share_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    queue_query: KeeperPromptQueueQuery | None = None
    try:
        queue_query = _collaboration_queue_return(request)
        form = await read_collaboration_queue_form(request, "notebook_share") if queue_query else await read_notebook_share_form(request, "decision")
        final = ExcerptContent(title=form.get("title", ""), text=form.get("text", "")) if form.get("decision") == "approve" else None
        if form.get("decision") == "reject" and ("title" in form or "text" in form):
            raise ValueError("不同意的话，不用写要给出的内容。")
        service.decide_notebook_share(session_id, share_id, NotebookShareDecision(
            operator_id=form.get("operator_id", ""), expected_state_version=share_version(form),
            decision=form.get("decision", ""), final=final, reason=form.get("reason", ""),
            decision_confirmed=form.get("decision_confirmed") == "true"))
        if queue_query:
            return RedirectResponse(queue_href(session_id, queue_query, prompt=f"notebook_share:{share_id}") + '#keeper-prompt-detail', status_code=303)
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="notebook-share-decided", fragment="keeper-notebook-shares")
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if queue_query or "return_to_queue" in request.query_params:
            return _collaboration_queue_error(service, session_id, queue_query or KeeperPromptQueueQuery(source="collaboration"), f"notebook_share:{share_id}", exc, form)
        detail = explain(exc)
        detail = dict(detail) if isinstance(detail, dict) else {"message": str(detail)}
        if form.get("text") or form.get("reason"):
            detail["errors"] = [{"message": "你刚才写的（没有保存，请自己复制）：" + (form.get("text") or form.get("reason", ""))}]
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=detail, status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/npc-conversations/{record_id}/follow-up", response_class=HTMLResponse)
async def web_app_keeper_follow_up_npc_conversation(
    session_id: str, record_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_npc_conversation_form(request, "follow_up")
        service.follow_up_keeper_npc_conversation(
            session_id, record_id,
            KeeperNpcConversationFollowUpRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                status=form.get("status") or "", note=form.get("note") or "",
                follow_up_confirmed=form.get("follow_up_confirmed") == "true",
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-conversation-followed-up",
            fragment="keeper-npc-conversations",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/npc-conversations/{record_id}/share", response_class=HTMLResponse)
async def web_app_investigator_npc_conversation_share(
    session_id: str, viewer_id: str, record_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.request_npc_conversation_share(session_id, record_id, InvestigatorNpcConversationShareRequest(
            actor_id=viewer_id, expected_state_version=int(form.get("expected_state_version") or 0),
            target_actor_ids=[key.removeprefix("share_target__") for key, value in form.items()
                              if key.startswith("share_target__") and value == "true"],
            share_confirmed=form.get("share_confirmed") == "true",
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="npc-conversation-share-requested", fragment="investigator-known-information",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(service=service, session_id=session_id, viewer_id=viewer_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/npc-conversations/{record_id}/shares/{share_id}/decision", response_class=HTMLResponse)
async def web_app_keeper_npc_conversation_share_decision(
    session_id: str, record_id: str, share_id: str, request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    queue_query: KeeperPromptQueueQuery | None = None
    try:
        queue_query = _collaboration_queue_return(request)
        form = await read_collaboration_queue_form(request, "npc_share") if queue_query else await read_form_payload(request)
        if form.get("decision") not in {"approve", "reject"}:
            raise ValueError("请选择批准或不批准转述。")
        service.decide_npc_conversation_share(session_id, record_id, share_id, KeeperNpcConversationShareDecisionRequest(
            operator_id=form.get("operator_id") or "", expected_state_version=keeper_prompt_version(form) if queue_query else int(form.get("expected_state_version") or 0),
            approved=form.get("decision") == "approve", decision_confirmed=form.get("decision_confirmed") == "true",
        ))
        if queue_query:
            return RedirectResponse(queue_href(session_id, queue_query, prompt=f"npc_share:{share_id}") + '#keeper-prompt-detail', status_code=303)
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-conversation-share-decided",
            fragment="keeper-npc-conversations",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if queue_query or "return_to_queue" in request.query_params:
            return _collaboration_queue_error(service, session_id, queue_query or KeeperPromptQueueQuery(source="collaboration"), f"npc_share:{share_id}", exc, form)
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post(
    "/sessions/{session_id}/keeper/npcs/{npc_id}/location",
    response_class=HTMLResponse,
)
async def web_app_keeper_relocate_npc(
    session_id: str,
    npc_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_form_payload(request, reject_duplicates=True)
        listener = normalize_form_text(form.get("arrival_listener_id")) or None
        service.relocate_keeper_npc(session_id, npc_id, KeeperNpcRelocationRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            target_scene_id=normalize_form_text(form.get("target_scene_id")) or "",
            reason=normalize_form_text(form.get("reason")) or "",
            departure_note=normalize_form_text(form.get("departure_note")) or None,
            arrival_note=normalize_form_text(form.get("arrival_note")) or None,
            witness_notes_confirmed=form.get("witness_notes_confirmed") == "true",
            relocation_confirmed=form.get("relocation_confirmed") == "true",
            schedule_id=normalize_form_text(form.get("schedule_id")) or None,
            arrival_listener_id=listener,
            arrival_words=normalize_form_text(form.get("arrival_words")) or None,
            arrival_conversation_confirmed=form.get("arrival_conversation_confirmed") == "true",
        ))
        result = "npc-schedule-executed" if form.get("schedule_id") else "keeper-npc-relocated"
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="npc-schedule-addressed" if listener else result,
            fragment="keeper-npc-schedule" if form.get("schedule_id") else "keeper-npc-state-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc),
            status_code=_exception_status_code(exc),
            npc_schedule_values={**form, "execute_schedule_id": form["schedule_id"]} if form.get("schedule_id") else None)


@router.post(
    "/sessions/{session_id}/keeper/npcs/{npc_id}/personal-attitude",
    response_class=HTMLResponse,
)
async def web_app_keeper_personal_npc_attitude(
    session_id: str,
    npc_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    try:
        form = await read_form_payload(request, reject_duplicates=True)
        change: KeeperCarryNpcAttitudeRequest | KeeperPersonalNpcAttitudeRequest
        version = int(form.get("expected_state_version") or 0)
        if "source_session_id" in form or "carry_confirmed" in form:
            change = KeeperCarryNpcAttitudeRequest.model_validate({
                **form, "expected_state_version": version, "carry_confirmed": form.get("carry_confirmed") == "true",
            })
        else:
            change = KeeperPersonalNpcAttitudeRequest(
                operator_id=form.get("operator_id", ""),
                expected_state_version=version,
                investigator_id=form.get("investigator_id", ""),
                stance=normalize_form_text(form.get("stance")) or None,
                reason=form.get("reason", ""),
                confirmed=form.get("confirmed") == "true",
                reset_to_general=form.get("reset_to_general") == "true",
            )
        service.adjust_personal_npc_attitude(session_id, npc_id, change)
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-personal-attitude-recorded",
            fragment="keeper-npc-state-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc),
            status_code=_exception_status_code(exc))


@router.post(
    "/sessions/{session_id}/keeper/npcs/{npc_id}/attitude",
    response_class=HTMLResponse,
)
async def web_app_keeper_adjust_npc_attitude(
    session_id: str,
    npc_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        service.adjust_keeper_npc_attitude(session_id, npc_id, KeeperNpcAttitudeRequest(
            operator_id=normalize_form_text(form.get("operator_id")) or "",
            expected_state_version=int(form.get("expected_state_version") or 0),
            stance=normalize_form_text(form.get("stance")) or "",
            reason=normalize_form_text(form.get("reason")) or "",
            public_note=normalize_form_text(form.get("public_note")) or None,
            witness_note_confirmed=form.get("witness_note_confirmed") == "true",
            adjustment_confirmed=form.get("adjustment_confirmed") == "true",
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-npc-attitude-recorded",
            fragment="keeper-npc-state-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            local_llm_service=local_llm_service, detail=explain(exc),
            status_code=_exception_status_code(exc))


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
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.update_keeper_npc_state(
            session_id,
            npc_id,
            KeeperNpcStateRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                stance=normalize_form_text(form.get("stance")) or "",
                known_to_investigators=(
                    normalize_form_text(form.get("known_to_investigators"))
                    == "true"
                ),
                present_in_current_scene=(
                    normalize_form_text(form.get("present_in_current_scene"))
                    == "true"
                ),
                public_note=normalize_form_text(form.get("public_note")) or None,
                update_confirmed=(
                    normalize_form_text(form.get("update_confirmed")) == "true"
                ),
                campaign_memory_source_session_id=(
                    normalize_form_text(
                        form.get("campaign_memory_source_session_id")
                    )
                    or None
                ),
                campaign_reentry_confirmed=(
                    normalize_form_text(form.get("campaign_reentry_confirmed"))
                    == "true"
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/keeper", result="keeper-npc-state-recorded",
            fragment="keeper-npc-state-control", receipt_event_id=response.authoritative_event.event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
            campaign_reference_feedback=bool(form.get("campaign_memory_source_session_id")),
        )


@router.post(
    "/sessions/{session_id}/keeper/campaign-threads/continue",
    response_class=HTMLResponse,
)
async def web_app_keeper_continue_campaign_thread(
    session_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
    local_llm_service: LocalLLMService = Depends(get_local_llm_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.continue_keeper_campaign_thread(
            session_id,
            KeeperCampaignThreadContinuationRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_session_id=(
                    normalize_form_text(form.get("source_session_id")) or ""
                ),
                source_objective_id=(
                    normalize_form_text(form.get("source_objective_id")) or ""
                ),
                public_note=normalize_form_text(form.get("public_note")) or None,
                continuation_confirmed=(
                    normalize_form_text(form.get("continuation_confirmed"))
                    == "true"
                ),
            ),
        )
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            notice=response.message,
            action_result={
                "kind": "keeper_campaign_thread_continuation",
                "payload": response.model_dump(mode="json"),
            },
            campaign_reference_feedback=True,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_keeper_from_service(
            service=service,
            session_id=session_id,
            local_llm_service=local_llm_service,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
            campaign_reference_feedback=True,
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
    try:
        form = await read_form_payload(request, reject_duplicates=True)
        response = service.resolve_keeper_npc_social_interaction(
            session_id,
            npc_id,
            KeeperNpcSocialResolutionRequest(
                operator_id=normalize_form_text(form.get("operator_id")) or "",
                expected_state_version=int(form.get("expected_state_version") or 0),
                source_player_action_id=(
                    normalize_form_text(form.get("source_player_action_id")) or ""
                ),
                rule_check_receipt_action_id=(
                    normalize_form_text(form.get("rule_check_receipt_action_id"))
                    or ""
                ),
                outcome=normalize_form_text(form.get("outcome")) or "",
                stance_scope=form.get("stance_scope"),
                stance=normalize_form_text(form.get("stance")) or "",
                public_response=(
                    normalize_form_text(form.get("public_response")) or ""
                ),
                resolution_confirmed=(
                    normalize_form_text(form.get("resolution_confirmed")) == "true"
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
            detail=explain(exc),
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
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id=viewer_id,
                action_type=(
                    normalize_form_text(form.get("action_type"))
                    or ChaseActionType.LEGACY_CHECK.value
                ),
                skill_name=normalize_form_text(form.get("skill_name")),
                positions_to_move=form.get("positions_to_move") or 1,
                cautious_action_points=form.get("cautious_action_points") or 0,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="chase-action-recorded",
            fragment="investigator-action-tools", receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        detail = explain(exc)
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=detail,
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/chase/firearm-attack",
    response_class=HTMLResponse,
)
async def web_app_investigator_chase_firearm_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.declare_investigator_chase_npc_firearm_attack(
            session_id,
            InvestigatorChaseNpcFirearmAttackRequest(
                actor_id=viewer_id,
                weapon_id=normalize_form_text(form.get("weapon_id")) or "",
                shot_count=form.get("shot_count") or 1,
                firing_mode=(
                    normalize_form_text(form.get("firing_mode"))
                    or ChaseFirearmMode.STOP_AND_SHOOT.value
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="attack-declared", fragment="investigator-action-tools",
            receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/chase/melee-attack",
    response_class=HTMLResponse,
)
async def web_app_investigator_chase_melee_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.declare_investigator_chase_npc_melee_attack(
            session_id,
            InvestigatorChaseNpcMeleeAttackRequest(
                actor_id=viewer_id,
                weapon_id=normalize_form_text(form.get("weapon_id")) or None,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="attack-declared", fragment="investigator-action-tools",
            receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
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
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_skill_development(
            session_id,
            InvestigatorSkillDevelopmentRequest(
                actor_id=viewer_id,
                skill_name=normalize_form_text(form.get("skill_name")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="skill-development-recorded",
            receipt_action_id=response.authoritative_action.action_id, fragment="investigator-development-phase",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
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
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_luck_recovery(
            session_id,
            InvestigatorLuckRecoveryRequest(
                actor_id=viewer_id,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="luck-recovery-recorded",
            receipt_action_id=response.authoritative_action.action_id, fragment="investigator-development-phase",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/keeper/check-prompts", response_class=HTMLResponse)
async def web_app_keeper_check_prompt(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    try:
        form = await read_form_payload(request, reject_duplicates=True)
        kind, name = str(form.get("check_selection") or "").split(":", 1)
        bonus, penalty = _parse_investigator_dice_modifier(str(form.get("dice_modifier") or "normal"))
        service.request_investigator_check(session_id, KeeperCheckPromptRequest(
            operator_id=str(form.get("operator_id") or ""), target_actor_id=str(form.get("target_actor_id") or ""),
            source_player_action_id=str(form.get("source_player_action_id") or ""),
            check_kind=kind, check_name=name, difficulty=str(form.get("difficulty") or "regular"),
            companion=parse_companion_spec(form),
            relief=parse_companion_spec(form, relief=True),
            bonus_dice=bonus, penalty_dice=penalty, expected_state_version=form.get("expected_state_version"),
            chase_action_point_cost=int(form.get('chase_action_point_cost') or 1),
        ))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="check-requested", fragment="keeper-check-requests")
    except (ValidationError, LookupError, ConflictError, PermissionError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/check-prompts/{prompt_id}/cancel", response_class=HTMLResponse)
async def web_app_keeper_check_prompt_cancel(
    session_id: str, prompt_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        service.cancel_investigator_check(session_id, prompt_id, KeeperCheckPromptCancelRequest(
            operator_id=str(form.get("operator_id") or ""), expected_state_version=form.get("expected_state_version")))
        return _redirect_with_result(f"/app/sessions/{session_id}/keeper", result="check-cancelled", fragment="keeper-check-requests")
    except (ValidationError, LookupError, ConflictError, PermissionError, ValueError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/investigator/{viewer_id}/requested-check", response_class=HTMLResponse)
async def web_app_investigator_requested_check(
    session_id: str, viewer_id: str, request: Request, service: SessionService = Depends(get_session_service),
) -> Response:
    form: dict[str, str] = {}
    try:
        form = await read_form_payload(request, reject_duplicates=True)
        if any(key in form for key in COMPANION_FIELDS):
            raise ValueError("check_prompt_parameters_locked")
        session, _, _, _ = service.get_keeper_workspace(session_id)
        # The Keeper request names an exact source; do not infer one from actor order.
        expected_version = _parse_optional_state_version(form.get("expected_state_version"))
        if expected_version != session.state_version or session.status != SessionStatus.ACTIVE:
            raise ConflictError("player_turn_stale_state")
        prompt = next((p for p in pending_check_prompts(session)
                       if p.action_id == form.get("check_prompt_action_id")
                       and p.structured_action["target_actor_id"] == viewer_id), None)
        if prompt is None:
            raise ConflictError("check_prompt_missing_or_closed")
        payload = prompt.structured_action
        if payload.get("companion_offer") or payload.get("relief_offer") or payload.get("study_clue_id"):
            _require_investigator_self_role(request, session_id, viewer_id)
        if not payload.get("companion_offer") and "companion_choice" in form:
            raise ValueError("companion_not_offered")
        if (payload.get('chase_action_context') and session.chase_context is not None
                and session.chase_context.quarry_id == viewer_id):
            _require_investigator_self_role(request, session_id, viewer_id)
        params = dict(actor_id=viewer_id, check_prompt_action_id=prompt.action_id,
                      source_player_action_id=payload["source_player_action_id"],
                      expected_state_version=expected_version,
                      bonus_dice=payload["bonus_dice"], penalty_dice=payload["penalty_dice"])
        if payload["check_kind"] == "skill":
            response = service.perform_investigator_skill_check(session_id, InvestigatorSkillCheckRequest(
                skill_name=payload["check_name"], companion_choice=form.get("companion_choice"), **params),
                authenticated_investigator_id=session_role_from_request(request, request.app.state.session_role_access, session_id))
        else:
            response = service.perform_investigator_attribute_check(session_id, InvestigatorAttributeCheckRequest(
                attribute_name=payload["check_name"], **params))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="rule-check-recorded",
            fragment="investigator-turn-status", receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, ConflictError, PermissionError, ValueError) as exc:
        return _render_app_investigator_from_service(service=service, session_id=session_id, viewer_id=viewer_id,
            detail={"message": "没有掷骰。情况变了，请刷新再看。"
                    + (" 同伴走开了或在忙的话，可以自己掷，或请主持人换人。"
                       if "companion_choice" in form else "")},
            status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/investigator/{viewer_id}/skill-check", response_class=HTMLResponse)
async def web_app_investigator_skill_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        expected_state_version, source_player_action_id = (
            _rule_check_turn(
                session,
                actor_id=viewer_id,
                expected_state_version=form.get("expected_state_version"),
                expected_player_turn_token=form.get("expected_player_turn_token"),
            )
        )
        bonus_dice, penalty_dice = _parse_investigator_dice_modifier(
            normalize_form_text(form.get("dice_modifier")) or "normal"
        )
        response = service.perform_investigator_skill_check(
            session_id,
            InvestigatorSkillCheckRequest(
                actor_id=viewer_id,
                skill_name=normalize_form_text(form.get("skill_name")) or "",
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                pushed=False,
                expected_state_version=expected_state_version,
                source_player_action_id=source_player_action_id,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="rule-check-recorded",
            fragment="investigator-turn-status", receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/combined-skill-check",
    response_class=HTMLResponse,
)
async def web_app_investigator_combined_skill_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        expected_state_version, _source_player_action_id = (
            _rule_check_turn(
                session,
                actor_id=viewer_id,
                expected_state_version=form.get("expected_state_version"),
                expected_player_turn_token=form.get("expected_player_turn_token"),
            )
        )
        combined_skill_prompt_action_id = normalize_form_text(
            form.get("combined_skill_prompt_action_id")
        )
        if not combined_skill_prompt_action_id:
            raise ValueError("combined_skill_prompt_not_found")
        combined_request = InvestigatorCombinedSkillCheckRequest(
            actor_id=viewer_id,
            combined_skill_prompt_action_id=combined_skill_prompt_action_id,
            expected_state_version=expected_state_version,
        )
        response = service.perform_investigator_combined_skill_check(
            session_id,
            combined_request,
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="rule-check-recorded", fragment="investigator-action-tools",
            receipt_action_id=response.authoritative_action.action_id if response.authoritative_action else None,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/opposed-check",
    response_class=HTMLResponse,
)
async def web_app_investigator_opposed_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        expected_state_version, _source_player_action_id = (
            _rule_check_turn(
                session,
                actor_id=viewer_id,
                expected_state_version=form.get("expected_state_version"),
                expected_player_turn_token=form.get("expected_player_turn_token"),
            )
        )
        opposed_check_prompt_action_id = normalize_form_text(
            form.get("opposed_check_prompt_action_id")
        )
        if not opposed_check_prompt_action_id:
            raise ValueError("opposed_check_prompt_not_found")
        response = service.perform_investigator_prompted_opposed_check(
            session_id,
            InvestigatorPromptedOpposedCheckRequest(
                actor_id=viewer_id,
                opposed_check_prompt_action_id=opposed_check_prompt_action_id,
                expected_state_version=expected_state_version,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="rule-check-recorded", fragment="investigator-action-tools",
            receipt_action_id=response.authoritative_action.action_id if response.authoritative_action else None,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/attribute-check", response_class=HTMLResponse)
async def web_app_investigator_attribute_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        expected_state_version, source_player_action_id = (
            _rule_check_turn(
                session,
                actor_id=viewer_id,
                expected_state_version=form.get("expected_state_version"),
                expected_player_turn_token=form.get("expected_player_turn_token"),
            )
        )
        bonus_dice, penalty_dice = _parse_investigator_dice_modifier(
            normalize_form_text(form.get("dice_modifier")) or "normal"
        )
        response = service.perform_investigator_attribute_check(
            session_id,
            InvestigatorAttributeCheckRequest(
                actor_id=viewer_id,
                attribute_name=normalize_form_text(form.get("attribute_name")) or "",
                bonus_dice=bonus_dice,
                penalty_dice=penalty_dice,
                pushed=False,
                expected_state_version=expected_state_version,
                source_player_action_id=source_player_action_id,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="rule-check-recorded",
            fragment="investigator-turn-status", receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/companion-relief",
    response_class=HTMLResponse,
)
async def web_app_investigator_companion_relief(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    try:
        _require_investigator_self_role(request, session_id, viewer_id)
        form = await read_form_payload(request, reject_duplicates=True)
        if (set(form) != {"expected_state_version", "rule_check_receipt_action_id", "confirmed"}
                or form["confirmed"] != "true"):
            raise ValueError("relief_confirmation_required")
        action = service.perform_companion_relief(session_id, InvestigatorCompanionReliefRequest(
            actor_id=viewer_id, rule_check_receipt_action_id=form["rule_check_receipt_action_id"],
            expected_state_version=int(form["expected_state_version"]), confirmed=True,
        ))
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="rule-check-recorded",
            fragment="investigator-turn-status", receipt_action_id=action.action_id,
        )
    except (ValidationError, LookupError, ConflictError, PermissionError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id, status_code=_exception_status_code(exc),
            detail={"message": "同伴没能帮上忙。看看同伴在不在场、今天是不是已经帮过了。"},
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
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        expected_state_version = _parse_optional_state_version(
            form.get("expected_state_version")
        )
        if expected_state_version is None:
            raise ValueError("luck_spend_state_conflict")
        if is_study_adjustment(session, str(form.get("rule_check_receipt_action_id") or "").strip()):
            _require_investigator_self_role(request, session_id, viewer_id)
        response = service.spend_investigator_luck(
            session_id,
            InvestigatorLuckSpendRequest(
                actor_id=viewer_id,
                rule_check_receipt_action_id=(
                    normalize_form_text(
                        form.get("rule_check_receipt_action_id")
                    )
                    or ""
                ),
                expected_state_version=expected_state_version,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="luck-spent",
            fragment="investigator-luck-spend-control",
            receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        if is_study_adjustment(session, str(form.get("rule_check_receipt_action_id") or "").strip()):
            _require_investigator_self_role(request, session_id, viewer_id)
        response = service.request_investigator_pushed_check(
            session_id,
            InvestigatorPushCheckRequest(
                actor_id=viewer_id,
                rule_check_receipt_action_id=(
                    normalize_form_text(
                        form.get("rule_check_receipt_action_id")
                    )
                    or ""
                ),
                justification=normalize_form_text(form.get("justification")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="push-check-requested",
            fragment="investigator-push-check-control",
            receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    submission = None
    target_actor_ids = [
        key.removeprefix("share_target__")
        for key, value in form.items()
        if key.startswith("share_target__")
        and normalize_form_text(value) in {"true", "on", "1"}
    ]
    try:
        submission = InvestigatorClueShareRequest(
            actor_id=viewer_id,
            clue_id=normalize_form_text(form.get("clue_id")) or "",
            target_actor_ids=target_actor_ids,
            requested_scene_introduction_ids=investigator_clue_share_scene_form_values(form),
            share_note=normalize_form_text(form.get("share_note")),
            expected_state_version=_parse_optional_state_version(form.get("expected_state_version")),
        )
        service.request_investigator_clue_share(session_id, submission)
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="clue-share-requested",
            fragment="investigator-clue-share-control",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        if isinstance(exc, ConflictError) and submission is not None:
            recheck = _render_clue_share_recheck(service, request, session_id, viewer_id, submission)
            if recheck is not None:
                return recheck
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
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
    form = await read_form_payload(request)
    try:
        session, _, _, _ = service.get_keeper_workspace(session_id)
        if is_study_adjustment(session, authorization_action_id):
            _require_investigator_self_role(request, session_id, viewer_id)
        response = service.perform_investigator_pushed_check(
            session_id,
            InvestigatorPushedCheckExecutionRequest(
                actor_id=viewer_id,
                push_authorization_action_id=authorization_action_id,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="push-check-resolved",
            fragment="investigator-push-check-control",
            receipt_action_id=response.authoritative_action.action_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/san-check", response_class=HTMLResponse)
async def web_app_investigator_san_check(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_san_check(
            session_id,
            InvestigatorSanCheckRequest(
                actor_id=viewer_id,
                san_check_prompt_action_id=(
                    normalize_form_text(form.get("san_check_prompt_action_id")) or ""
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                ),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="san-check-resolved",
            fragment="investigator-action-tools",
            receipt_action_id=response.authoritative_action.action_id if response.authoritative_action else None,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service, session_id=session_id, viewer_id=viewer_id, detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-melee-attack",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_melee_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.declare_investigator_npc_melee_attack(
            session_id,
            InvestigatorNpcMeleeAttackRequest(
                actor_id=viewer_id,
                target_npc_id=normalize_form_text(form.get("target_npc_id")) or "",
                weapon_id=(
                    normalize_form_text(form.get("melee_weapon_id")) or None
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="attack-declared", fragment="investigator-action-tools",
            receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-fighting-maneuver",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_fighting_maneuver(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        effect = FightingManeuverEffect(
            normalize_form_text(form.get("effect")) or ""
        )
        subject_label = normalize_form_text(form.get("subject_label")) or None
        if effect != FightingManeuverEffect.DISARM:
            subject_label = None
        response = service.declare_investigator_npc_fighting_maneuver(
            session_id,
            InvestigatorNpcFightingManeuverRequest(
                actor_id=viewer_id,
                target_npc_id=normalize_form_text(form.get("target_npc_id")) or "",
                effect=effect,
                subject_label=subject_label,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}",
            result="attack-declared", fragment="investigator-action-tools",
            receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/firearm-aim",
    response_class=HTMLResponse,
)
async def web_app_investigator_firearm_aim(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.aim_investigator_firearm(
            session_id,
            InvestigatorFirearmAimRequest(
                actor_id=viewer_id,
                target_npc_id=normalize_form_text(form.get("target_npc_id")) or "",
                weapon_id=normalize_form_text(form.get("weapon_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "firearm_aim",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-firearm-attack",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_firearm_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id=viewer_id,
                target_npc_id=normalize_form_text(form.get("target_npc_id")) or "",
                weapon_id=normalize_form_text(form.get("weapon_id")) or "",
                shot_count=int(normalize_form_text(form.get("shot_count")) or "1"),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_firearm_attack",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-automatic-fire",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_automatic_fire(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_npc_automatic_fire(
            session_id,
            InvestigatorNpcAutomaticFireAttackRequest(
                actor_id=viewer_id,
                target_npc_id=normalize_form_text(form.get("target_npc_id")) or "",
                weapon_id=normalize_form_text(form.get("weapon_id")) or "",
                firing_mode=normalize_form_text(form.get("firing_mode")) or "",
                rounds_to_fire=int(
                    normalize_form_text(form.get("rounds_to_fire")) or "0"
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_automatic_fire_attack",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-automatic-fire-sweep",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_automatic_fire_sweep(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        targets: list[AutomaticFireSweepTargetAllocation] = []
        for index in range(1, 9):
            target_npc_id = normalize_form_text(
                form.get(f"target_npc_id_{index}")
            )
            if target_npc_id is None:
                continue
            targets.append(
                AutomaticFireSweepTargetAllocation(
                    target_npc_id=target_npc_id,
                    rounds_to_fire=int(
                        normalize_form_text(form.get(f"rounds_to_fire_{index}"))
                        or "0"
                    ),
                )
            )
        response = service.perform_investigator_npc_automatic_fire_sweep(
            session_id,
            InvestigatorNpcAutomaticFireSweepRequest(
                actor_id=viewer_id,
                weapon_id=normalize_form_text(form.get("weapon_id")) or "",
                targets=targets,
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_automatic_fire_sweep",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/firearm-reload",
    response_class=HTMLResponse,
)
async def web_app_investigator_firearm_reload(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.reload_investigator_firearm(
            session_id,
            InvestigatorFirearmReloadRequest(
                actor_id=viewer_id,
                weapon_id=normalize_form_text(form.get("weapon_id")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "firearm_reload",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-defense",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_defense(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.resolve_investigator_npc_defense(
            session_id,
            InvestigatorNpcDefenseRequest(
                actor_id=viewer_id,
                defense_mode=normalize_form_text(form.get("defense_mode")) or "",
                counterattack_weapon_id=(
                    normalize_form_text(form.get("counterattack_weapon_id"))
                    or None
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="npc-defense-resolved",
            fragment="investigator-combat-controls", receipt_event_id=response.receipt_event_id,
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-fighting-maneuver-defense",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_fighting_maneuver_defense(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_investigator_npc_fighting_maneuver_defense(
            session_id,
            InvestigatorNpcFightingManeuverDefenseRequest(
                actor_id=viewer_id,
                defense_mode=normalize_form_text(form.get("defense_mode")) or "",
                counterattack_weapon_id=(
                    normalize_form_text(form.get("counterattack_weapon_id"))
                    or None
                ),
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_fighting_maneuver_response",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-firearm-response",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_firearm_response(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_investigator_npc_firearm_response(
            session_id,
            InvestigatorNpcFirearmResponseRequest(
                actor_id=viewer_id,
                response_mode=normalize_form_text(form.get("response_mode")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_firearm_response",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-automatic-fire-sweep-response",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_automatic_fire_sweep_response(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_investigator_npc_automatic_fire_sweep_response(
            session_id,
            InvestigatorNpcAutomaticFireSweepResponseRequest(
                actor_id=viewer_id,
                response_mode=normalize_form_text(form.get("response_mode")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        response_payload = response.model_dump(mode="json")
        for target in response_payload.get("target_results") or []:
            if (
                not isinstance(target, dict)
                or str(target.get("target_actor_id") or "") == viewer_id
            ):
                continue
            for private_field in (
                "response_mode",
                "response_source",
                "dive_for_cover_succeeded",
                "next_action_forfeited",
            ):
                target.pop(private_field, None)
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_automatic_fire_sweep_response",
                "payload": response_payload,
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post(
    "/sessions/{session_id}/investigator/{viewer_id}/npc-automatic-fire-response",
    response_class=HTMLResponse,
)
async def web_app_investigator_npc_automatic_fire_response(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    form = await read_form_payload(request)
    try:
        response = service.resolve_investigator_npc_automatic_fire_response(
            session_id,
            InvestigatorNpcAutomaticFireResponseRequest(
                actor_id=viewer_id,
                response_mode=normalize_form_text(form.get("response_mode")) or "",
                expected_state_version=_parse_optional_state_version(
                    form.get("expected_state_version")
                )
                or 0,
            ),
        )
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            notice=response.message,
            action_result={
                "kind": "npc_automatic_fire_response",
                "payload": response.model_dump(mode="json"),
            },
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/melee-attack", response_class=HTMLResponse)
async def web_app_investigator_melee_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    await read_form_payload(request)
    return _render_app_investigator_from_service(
        service=service,
        session_id=session_id,
        viewer_id=viewer_id,
        detail={
            "code": "legacy_manual_combat_disabled",
            "message": (
                "请等主持人开始战斗，再用人物卡上的武器攻击。"
            ),
        },
        status_code=status.HTTP_409_CONFLICT,
    )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/ranged-attack", response_class=HTMLResponse)
async def web_app_investigator_ranged_attack(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    await read_form_payload(request)
    return _render_app_investigator_from_service(
        service=service,
        session_id=session_id,
        viewer_id=viewer_id,
        detail={
            "code": "legacy_manual_combat_disabled",
            "message": "请等主持人开始战斗，再用人物卡上的武器攻击。",
        },
        status_code=status.HTTP_409_CONFLICT,
    )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/damage-resolution", response_class=HTMLResponse)
async def web_app_investigator_damage_resolution(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    await read_form_payload(request)
    return _render_app_investigator_from_service(
        service=service,
        session_id=session_id,
        viewer_id=viewer_id,
        detail={
            "code": "legacy_manual_combat_disabled",
            "message": "伤害会自动计算，不用手填。",
        },
        status_code=status.HTTP_409_CONFLICT,
    )


@router.post("/sessions/{session_id}/investigator/{viewer_id}/first-aid", response_class=HTMLResponse)
async def web_app_investigator_first_aid(
    session_id: str,
    viewer_id: str,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> Response:
    form = await read_form_payload(request)
    try:
        response = service.perform_investigator_first_aid(
            session_id,
            InvestigatorFirstAidRequest(
                actor_id=viewer_id,
                target_actor_id=normalize_form_text(form.get("first_aid_target_actor_id")) or "",
                skill_name=normalize_form_text(form.get("first_aid_skill_name")) or "",
                expected_state_version=form.get("expected_state_version"),
            ),
        )
        return _redirect_with_result(
            f"/app/sessions/{session_id}/investigator/{viewer_id}", result="first-aid-recorded",
            receipt_event_id=response.receipt_event_id, fragment="investigator-action-tools",
        )
    except (ValidationError, LookupError, PermissionError, ConflictError, ValueError) as exc:
        return _render_app_investigator_from_service(
            service=service,
            session_id=session_id,
            viewer_id=viewer_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/knowledge", response_class=HTMLResponse)
def web_app_knowledge_index(
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    return _render_knowledge_index_page(
        sources=[source.model_dump(mode="json") for source in knowledge_service.list_sources()],
    )


@router.get("/rules", response_class=HTMLResponse)
def web_app_rules(
    q: str = Query(default="", max_length=200),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    query = q.strip()
    matches = [
        (source.source_id, source.source_title_zh or "未命名资料", paragraph)
        for source, paragraph in knowledge_service.search_notes(query)
    ] if query else None
    return render_web_app_shell(
        title="查规则", sidebar_html=_render_sidebar(active_section="knowledge"),
        body_html=_page_head(
            eyebrow="", title="查规则", summary="", actions=[("人物卡与资料", "/app/knowledge", "ghost")],
        ) + render_rule_search(query, matches, notes=knowledge_service.count_notes()),
    )


@router.post("/knowledge/notes", response_class=HTMLResponse)
async def web_app_save_note(
    request: Request, knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    form = await read_form_payload(request)
    source_id = form.get("source_id") or None
    try:
        saved = await run_in_threadpool(
            knowledge_service.save_note, title=form.get("note_title", ""),
            kind=KnowledgeSourceKind(form.get("note_kind") or KnowledgeSourceKind.RULEBOOK),
            text=form.get("note_text", ""), source_id=source_id,
        )
    except (ValidationError, LookupError, ConflictError, ValueError) as exc:
        return _render_knowledge_index_page(
            sources=[source.model_dump(mode="json") for source in knowledge_service.list_sources()],
            detail=explain(exc), note_values=form, status_code=_exception_status_code(exc),
        )
    return RedirectResponse(f"/app/knowledge/{quote(saved.source_id)}?note=saved", status_code=303)


@router.post("/knowledge/import-character-sheet-file", response_class=HTMLResponse)
async def web_app_import_character_sheet_file(
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        upload = await read_xlsx_file_upload(request, field_name="character_sheet_file")
        result = await run_in_threadpool(
            knowledge_service.import_uploaded_character_sheet,
            filename=upload.filename, workbook_bytes=upload.content,
        )
    except (ValidationError, ConflictError, ValueError) as exc:
        return _render_knowledge_index_page(
            sources=[source.model_dump(mode="json") for source in knowledge_service.list_sources()],
            detail=explain(exc), status_code=_exception_status_code(exc),
        )
    outcome = "created" if result.created else "existing"
    return RedirectResponse(
        f"/app/knowledge/{quote(result.source.source_id)}?upload_result={outcome}", status_code=303,
    )


_KNOWLEDGE_NOTICES = {
    ("edit_result", "updated"): "人物卡已更新。以后开的团会用新版，已经开始的团不变。",
    ("edit_result", "unchanged"): "人物卡内容没有变化。",
    ("upload_result", "created"): "人物卡已读取。请主持人看一遍再使用。",
    ("upload_result", "existing"): "这份人物卡之前已经导入过，没有重复保存。",
    ("review_result", "confirmed"): "人物卡检查过了，可以使用了。已经开始的团不变。",
    ("note", "saved"): "资料已保存。",
}


@router.post("/knowledge/{source_id}/delete")
def web_app_delete_knowledge(
    source_id: str,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        knowledge_service.delete_source(source_id)
    except LookupError as exc:
        return _render_cannot_open(exc, section="knowledge", title="找不到这份资料")
    return RedirectResponse("/app/knowledge", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/knowledge/{source_id}", response_class=HTMLResponse)
def web_app_knowledge_detail(
    source_id: str,
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    return _render_app_knowledge_detail_from_service(
        knowledge_service=knowledge_service,
        source_id=source_id,
        notice=next(
            (_KNOWLEDGE_NOTICES[item] for item in request.query_params.items() if item in _KNOWLEDGE_NOTICES), None,
        ),
    )


@router.post(
    "/knowledge/{source_id}/import-character-sheet",
    response_class=HTMLResponse,
)
async def web_app_import_character_sheet(
    source_id: str,
    request: Request,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        result = knowledge_service.import_character_sheet(
            CharacterSheetImportRequest(source_id=source_id)
        )
        extraction = result.extraction
        review_suffix = (
            "请主持人看一遍后再使用。"
            if result.review.manual_review_required
            else ""
        )
        return _render_app_knowledge_detail_from_service(
            knowledge_service=knowledge_service,
            source_id=source_id,
            notice=(
                f"已读取 {extraction.investigator_name} 的人物卡，共 {len(extraction.skills)} 项技能。{review_suffix}"
            ),
        )
    except (ValidationError, LookupError, ValueError, ConflictError) as exc:
        return _render_app_knowledge_detail_from_service(
            knowledge_service=knowledge_service,
            source_id=source_id,
            detail=explain(exc),
            status_code=_exception_status_code(exc),
        )


@router.get("/sessions/{session_id}/recap", response_class=HTMLResponse)
def web_app_recap(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> HTMLResponse:
    return _render_app_recap_from_service(service=service, session_id=session_id)
