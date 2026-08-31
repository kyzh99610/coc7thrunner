from __future__ import annotations

from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from coc_runner.application.san_aftermath_workflow import (
    active_san_aftermath_resolutions,
)
from coc_runner.application.scenario_resolution import (
    collect_scenario_resolution_runtime_blockers,
)
from coc_runner.domain.models import (
    ArchivedClueMemory,
    ClueProgressState,
    DevelopmentPhaseStatus,
    InvestigatorCaseMemory,
    ParticipantKind,
    SessionCharacterState,
    SessionContinuityRecord,
    SessionParticipant,
    SessionState,
    SessionStatus,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.secrets import is_visible_to_viewer


FOLLOW_UP_CARRYOVER_POLICY = "keeper-confirmed-character-sheet-carryover-v1"
FOLLOW_UP_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.11 经验奖励与幕间成长（PDF p79 / 印刷页71）"
)
FOLLOW_UP_CHARACTER_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · HP / SAN / MP / Luck、技能增长、状态、资产、随身物品与武器栏"
)
FOLLOW_UP_CARRIED_FIELDS = (
    "participants.character_and_secrets",
    "character_state.hp_mp_san_luck",
    "character_state.skill_baseline_and_development_history",
    "character_state.finances_and_purchase_history",
    "character_state.inventory_and_weapon_ammo",
    "character_state.persistent_status_and_wounds",
    "character_state.private_notes_and_import_provenance",
    "character_state.case_memory_history",
    "session.development_phase_history",
)
FOLLOW_UP_RESET_FIELDS = (
    "scenario_progress_and_clue_ownership",
    "scene_secret_state_refs",
    "combat_and_chase_context",
    "pending_reviews_checks_and_damage",
    "temporary_fighting_maneuver_effects",
    "weapon_aimed_targets",
    "world_time_recovery_cursor",
    "canonical_world_state_and_behavior_memory",
)


def deterministic_follow_up_session_id(source_session: SessionState) -> str:
    token = uuid5(
        NAMESPACE_URL,
        f"coc7thrunner:follow-up:{source_session.session_id}:{source_session.state_version}",
    )
    return f"session-followup-{token.hex}"


def continuity_campaign_id(source_session: SessionState) -> str:
    if source_session.continuity is not None:
        return source_session.continuity.campaign_id
    token = uuid5(NAMESPACE_URL, f"coc7thrunner:campaign:{source_session.session_id}")
    return f"campaign-{token.hex}"


def continuity_sequence_number(source_session: SessionState) -> int:
    if source_session.continuity is not None:
        return source_session.continuity.sequence_number + 1
    return 2


def collect_follow_up_session_blockers(session: SessionState) -> tuple[str, ...]:
    blockers: list[str] = []
    if session.status != SessionStatus.COMPLETED:
        blockers.append("source_session_not_completed")
    if session.scenario_resolution is None:
        blockers.append("scenario_resolution_missing")
    blockers.extend(
        blocker
        for blocker in collect_scenario_resolution_runtime_blockers(session)
        if blocker != "session_not_active_or_paused"
    )
    if (
        session.active_development_phase is not None
        and session.active_development_phase.status == DevelopmentPhaseStatus.OPEN
    ):
        blockers.append("active_development_phase")
    if active_san_aftermath_resolutions(session.authoritative_actions):
        blockers.append("active_san_aftermath")

    human_participants = [
        participant
        for participant in session.participants
        if participant.kind == ParticipantKind.HUMAN
    ]
    if not 1 <= len(human_participants) <= 4:
        blockers.append("human_investigator_count_invalid")
    for participant in human_participants:
        state = session.character_states.get(participant.actor_id)
        if state is None:
            blockers.append(f"character_state_missing:{participant.actor_id}")
            continue
        if state.death_confirmed:
            blockers.append(f"investigator_death_confirmed:{participant.actor_id}")
        if state.is_unconscious or state.is_dying or state.rescue_window_open:
            blockers.append(f"unresolved_wound_state:{participant.actor_id}")
        if state.pending_damage_context is not None:
            blockers.append(f"pending_damage:{participant.actor_id}")
        if state.import_review_pending:
            blockers.append(f"character_import_review_pending:{participant.actor_id}")
        if state.skill_development_marks:
            blockers.append(f"unresolved_skill_development:{participant.actor_id}")
        if any(
            condition.startswith("理智后续：")
            for condition in state.temporary_conditions
        ):
            blockers.append(f"active_san_aftermath_condition:{participant.actor_id}")
    return tuple(dict.fromkeys(blockers))


def build_follow_up_participants(
    source_session: SessionState,
) -> list[SessionParticipant]:
    participants: list[SessionParticipant] = []
    for participant in source_session.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        source_state = source_session.character_states.get(participant.actor_id)
        if source_state is None:
            raise ValueError(f"character_state_missing:{participant.actor_id}")
        current_skills = {
            **{name: int(value) for name, value in participant.character.skills.items()},
            **{name: int(value) for name, value in source_state.skill_baseline.items()},
        }
        weapons = [
            weapon.model_copy(
                deep=True,
                update={
                    "card_skill_value": current_skills.get(
                        weapon.skill_name,
                        weapon.card_skill_value,
                    )
                },
            )
            for weapon in participant.character.weapons
        ]
        character = participant.character.model_copy(
            deep=True,
            update={
                "skills": current_skills,
                "weapons": weapons,
                "starting_luck": source_state.current_luck,
            },
        )
        participants.append(
            participant.model_copy(
                deep=True,
                update={"character": character},
            )
        )
    return participants


def build_investigator_case_memory(
    source_session: SessionState,
    *,
    actor_id: str,
) -> InvestigatorCaseMemory:
    resolution = source_session.scenario_resolution
    if resolution is None:
        raise ValueError("scenario_resolution_missing")
    source_state = source_session.character_states.get(actor_id)
    if source_state is None:
        raise ValueError(f"character_state_missing:{actor_id}")
    owned_clue_ids = set(source_state.clue_ids)
    known_clues: list[ArchivedClueMemory] = []
    for clue in source_session.scenario.clues:
        if (
            clue.clue_id not in owned_clue_ids
            or clue.status == ClueProgressState.UNDISCOVERED
            or not is_visible_to_viewer(
                visibility_scope=clue.visibility_scope,
                visible_to=clue.visible_to,
                viewer_id=actor_id,
                viewer_role=ViewerRole.INVESTIGATOR,
            )
        ):
            continue
        normalized_text = " ".join(clue.text.split())
        summary = (
            normalized_text
            if len(normalized_text) <= 600
            else f"{normalized_text[:599].rstrip()}…"
        )
        known_clues.append(
            ArchivedClueMemory(
                title=clue.title,
                summary=summary,
                shared_with_party=(
                    clue.visibility_scope
                    in {VisibilityScope.PUBLIC, VisibilityScope.SHARED_CLUE}
                    and clue.status != ClueProgressState.PRIVATE_TO_ACTOR
                ),
            )
        )
    return InvestigatorCaseMemory(
        source_session_id=source_session.session_id,
        campaign_sequence_number=(
            source_session.continuity.sequence_number
            if source_session.continuity is not None
            else 1
        ),
        scenario_id=source_session.scenario.scenario_id,
        scenario_title=source_session.scenario.title,
        conclusion_title=resolution.conclusion_title,
        outcome=resolution.outcome,
        public_epilogue=resolution.public_epilogue,
        public_follow_up_hook=resolution.public_follow_up_hook,
        known_clues=known_clues,
        resolved_at=resolution.resolved_at,
    )


def build_follow_up_character_states(
    source_session: SessionState,
    *,
    current_time: datetime,
) -> dict[str, SessionCharacterState]:
    carried: dict[str, SessionCharacterState] = {}
    for participant in source_session.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        source_state = source_session.character_states.get(participant.actor_id)
        if source_state is None:
            raise ValueError(f"character_state_missing:{participant.actor_id}")
        case_memory = build_investigator_case_memory(
            source_session,
            actor_id=participant.actor_id,
        )
        weapon_states = {
            weapon_id: weapon_state.model_copy(
                deep=True,
                update={
                    "aimed_target_npc_id": None,
                    "last_updated_at": current_time,
                },
            )
            for weapon_id, weapon_state in source_state.weapon_states.items()
        }
        carried[participant.actor_id] = source_state.model_copy(
            deep=True,
            update={
                "weapon_states": weapon_states,
                "fighting_maneuver_effects": [],
                "clue_ids": [],
                "secret_state_refs": [],
                "pending_damage_context": None,
                "skill_development_marks": [],
                "case_memory_history": [
                    *source_state.case_memory_history,
                    case_memory,
                ],
                "magic_point_recovery_accounted_through_elapsed_minutes": None,
                "last_updated_at": current_time,
            },
        )
    return carried


def build_continuity_record(
    source_session: SessionState,
    *,
    operator_id: str,
    carried_actor_ids: list[str],
    current_time: datetime,
) -> SessionContinuityRecord:
    resolution = source_session.scenario_resolution
    if resolution is None:
        raise ValueError("scenario_resolution_missing")
    return SessionContinuityRecord(
        campaign_id=continuity_campaign_id(source_session),
        sequence_number=continuity_sequence_number(source_session),
        previous_session_id=source_session.session_id,
        previous_session_version=source_session.state_version,
        previous_scenario_id=source_session.scenario.scenario_id,
        previous_scenario_title=source_session.scenario.title,
        previous_resolution_id=resolution.resolution_id,
        previous_conclusion_title=resolution.conclusion_title,
        previous_outcome=resolution.outcome,
        previous_public_epilogue=resolution.public_epilogue,
        previous_public_follow_up_hook=resolution.public_follow_up_hook,
        carried_actor_ids=carried_actor_ids,
        carryover_policy=FOLLOW_UP_CARRYOVER_POLICY,
        carried_fields=list(FOLLOW_UP_CARRIED_FIELDS),
        reset_fields=list(FOLLOW_UP_RESET_FIELDS),
        confirmed_by_operator_id=operator_id,
        rules_reference=FOLLOW_UP_RULE_REFERENCE,
        character_sheet_reference=FOLLOW_UP_CHARACTER_SHEET_REFERENCE,
        created_at=current_time,
    )
