from __future__ import annotations

from datetime import datetime
from collections.abc import Mapping
from uuid import NAMESPACE_URL, uuid4, uuid5

from coc_runner.application.san_aftermath_workflow import (
    active_san_aftermath_resolutions,
)
from coc_runner.application.campaign_thread_continuation import (
    campaign_thread_prompt_is_open,
)
from coc_runner.application.scenario_resolution import (
    collect_scenario_resolution_runtime_blockers,
)
from coc_runner.domain.canonical_state import (
    CanonicalObjectiveStatus,
    CanonicalSceneStatus,
    CanonicalVisibilityScope,
    NpcRuntimeState,
)
from coc_runner.domain.models import (
    ArchivedClueMemory,
    CampaignLocationMemory,
    CampaignNpcMemory,
    CampaignUnresolvedThreadMemory,
    CampaignWorldMemory,
    ClueProgressState,
    DevelopmentPhaseStatus,
    InvestigatorCaseMemory,
    ParticipantKind,
    SessionCharacterState,
    SessionContinuityRecord,
    SessionParticipant,
    SessionState,
    SessionStatus,
    VisibilityScope,
)
from coc_runner.domain.npc_attitude import same_attitude
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.investigation_memory import archive_investigation_findings
from coc_runner.domain.scenario_beat_outcome import personal_endings_by_investigator
from coc_runner.domain.scenario_handouts import investigator_clue_handouts
from coc_runner.domain.scenario_runtime import campaign_npc_archive_audience


FOLLOW_UP_CARRYOVER_POLICY = "keeper-confirmed-character-sheet-carryover-v2"
FOLLOW_UP_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.11 经验奖励与幕间成长（PDF p79 / 印刷页71）"
)
FOLLOW_UP_CHARACTER_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · HP / SAN / MP / Luck、技能增长、状态、资产、随身物品与武器栏"
)
CAMPAIGN_WORLD_MEMORY_ARCHIVE_POLICY = "keeper-confirmed-world-memory-archive-v1"
CAMPAIGN_WORLD_MEMORY_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 1.1 游戏概览、第九章魔法值自然回复与第十章主持游戏"
    "（PDF p9-10 / 印刷页1-2；PDF p154 / 印刷页146；PDF p160+ / 印刷页152+）"
)
CAMPAIGN_WORLD_MEMORY_CHARACTER_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · 人物卡 B8:N8 的现时间、T10:AA11 的 MP/每小时恢复、"
    "人物卡/简化卡的调查员伙伴与状态栏；"
    "世界交接与调查员卡长期状态分离"
)
FOLLOW_UP_CARRIED_FIELDS = (
    "participants.character_and_secrets",
    "character_state.hp_mp_san_luck",
    "character_state.skill_baseline_and_development_history",
    "character_state.finances_and_purchase_history",
    "character_state.inventory_and_weapon_ammo",
    "character_state.persistent_status_and_wounds",
    "character_state.sanity_condition_and_loss_period",
    "character_state.sanity_treatment",
    "character_state.private_notes_and_import_provenance",
    "character_state.case_memory_history",
    "character_state.background_dossier",
    "session.campaign_world_memory_history",
    "session.development_phase_history",
    "session.investigator_notebooks",
    "session.confirmed_campaign_clock_and_recovery_cursors",
)
FOLLOW_UP_RESET_FIELDS = (
    "scenario_progress_and_clue_ownership",
    "scene_secret_state_refs",
    "combat_and_chase_context",
    "pending_reviews_checks_and_damage",
    "temporary_fighting_maneuver_effects",
    "weapon_aimed_targets",
    "scenario_local_clock_phase_and_transition_count",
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


def collect_follow_up_session_blockers(
    session: SessionState, *, retired_actor_ids: set[str] | None = None,
) -> tuple[str, ...]:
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
    retired = retired_actor_ids or set()
    for participant in human_participants:
        if participant.actor_id in retired:
            continue
        state = session.character_states.get(participant.actor_id)
        if state is None:
            blockers.append(f"character_state_missing:{participant.actor_id}")
            continue
        if state.death_confirmed:
            blockers.append(f"investigator_death_confirmed:{participant.actor_id}")
        if state.current_sanity <= 0:
            blockers.append(f"investigator_san_zero:{participant.actor_id}")
        if state.sanity_condition and state.sanity_condition.kind == "permanent":
            blockers.append(f"investigator_permanent_insanity:{participant.actor_id}")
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
    *, carried_actor_ids: set[str] | None = None,
) -> list[SessionParticipant]:
    participants: list[SessionParticipant] = []
    for participant in source_session.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        if carried_actor_ids is not None and participant.actor_id not in carried_actor_ids:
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
    archive_refs: Mapping[str, str] | None = None,
    personal_endings: list[str] | None = None,
) -> InvestigatorCaseMemory:
    resolution = source_session.scenario_resolution
    if resolution is None:
        raise ValueError("scenario_resolution_missing")
    source_state = source_session.character_states.get(actor_id)
    if source_state is None:
        raise ValueError(f"character_state_missing:{actor_id}")
    known_clues: list[ArchivedClueMemory] = []
    handouts = investigator_clue_handouts(source_session, actor_id=actor_id)
    for clue in source_session.scenario.clues:
        if not is_clue_known_to_investigator(clue, actor_id=actor_id):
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
                full_text=clue.text,
                player_handout=handouts.get(clue.clue_id),
                archive_ref=archive_refs[clue.clue_id] if archive_refs is not None else uuid4().hex,
                status=clue.status,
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
        investigation_findings=archive_investigation_findings(source_session, actor_id=actor_id),
        personal_endings=personal_endings or [],
        resolved_at=resolution.resolved_at,
    )


def _campaign_memory_excerpt(value: str, *, limit: int) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[: limit - 1].rstrip()}…"


def _campaign_memory_texts(
    values: list[str],
    *,
    item_limit: int,
    count_limit: int,
) -> list[str]:
    archived: list[str] = []
    for value in values:
        normalized = _campaign_memory_excerpt(value, limit=item_limit)
        if normalized and normalized not in archived:
            archived.append(normalized)
        if len(archived) >= count_limit:
            break
    return archived


def build_campaign_world_memory(
    source_session: SessionState,
    *,
    operator_id: str,
    current_time: datetime,
    npc_runtime_evidence: Mapping[str, NpcRuntimeState] | None = None,
) -> CampaignWorldMemory:
    resolution = source_session.scenario_resolution
    if resolution is None:
        raise ValueError("scenario_resolution_missing")

    canonical = source_session.canonical_state
    scene_by_id = {scene.scene_id: scene for scene in source_session.scenario.scenes}
    beat_title_by_id = {
        beat.beat_id: beat.title for beat in source_session.scenario.beats
    }
    npc_memories: list[CampaignNpcMemory] = []
    personal_stances = source_session.personal_npc_attitudes()
    participant_ids = [participant.actor_id for participant in source_session.participants]
    retained_npc_ids = {
        memory.source_npc_id
        for archive in source_session.campaign_world_memory_history
        for memory in archive.npc_memories
        if memory.keeper_npc_definition is not None
    }
    for npc in source_session.scenario.npcs:
        runtime = canonical.npc_runtime.get(npc.npc_id) if canonical is not None else None
        evidence = runtime if npc_runtime_evidence is None else npc_runtime_evidence.get(npc.npc_id)
        final_stance = (
            runtime.stance
            if runtime is not None
            else source_session.progress_state.npc_attitudes.get(
                npc.npc_id,
                npc.initial_attitude,
            )
        )
        known_to_investigators = bool(
            runtime.known_to_investigators
            if runtime is not None
            else npc.npc_id in source_session.progress_state.npc_attitudes
        )
        combat_changed = bool(
            runtime is not None
            and runtime.combat_capable
            and (
                runtime.current_hit_points != runtime.max_hit_points
                or runtime.combat_status is not None
                and runtime.combat_status.value != "ready"
                or runtime.firearm_malfunctioned
                or runtime.fighting_maneuver_effects
                or npc.combat_profile is not None
                and npc.combat_profile.firearm_profile is not None
                and (
                    runtime.firearm_loaded_ammo != npc.combat_profile.firearm_profile.starting_loaded_ammo
                    or runtime.firearm_reserve_ammo != npc.combat_profile.firearm_profile.starting_reserve_ammo
                )
            )
        )
        meaningful = bool(
            known_to_investigators
            or npc.npc_id.startswith("npc.keeper-")
            or source_session.scenario.authoring_source is not None
            or npc.npc_id in retained_npc_ids
            or runtime is not None
            and (
                runtime.present_in_scene
                or runtime.active_scene_id is not None
                or runtime.state_tags
                or not same_attitude(final_stance, npc.initial_attitude)
                or combat_changed
            )
            or runtime is None
            and not same_attitude(final_stance, npc.initial_attitude)
        )
        if not meaningful:
            continue
        final_scene = (
            scene_by_id.get(runtime.active_scene_id)
            if runtime is not None and runtime.active_scene_id is not None
            else None
        )
        known_ids = campaign_npc_archive_audience(evidence, participant_ids)
        npc_memories.append(
            CampaignNpcMemory(
                source_npc_id=npc.npc_id,
                name=npc.name,
                role=(
                    _campaign_memory_excerpt(npc.role, limit=160)
                    if npc.role
                    else None
                ),
                final_stance=_campaign_memory_excerpt(final_stance, limit=120),
                known_to_investigators=known_to_investigators,
                known_to_actor_ids=known_ids,
                keeper_personal_stances={
                    actor: stance for actor, stance in personal_stances.get(npc.npc_id, {}).items()
                    if actor in (known_ids or ())
                },
                keeper_npc_definition=npc.model_copy(deep=True),
                keeper_combat_runtime=(
                    evidence.model_copy(deep=True)
                    if evidence is not None and (evidence.combat_capable or npc.combat_profile is not None)
                    else None
                ),
                present_in_scene=bool(runtime.present_in_scene if runtime else False),
                final_scene_title=final_scene.title if final_scene is not None else None,
                state_tags=_campaign_memory_texts(
                    list(runtime.state_tags) if runtime is not None else [],
                    item_limit=120,
                    count_limit=16,
                ),
                combat_status=runtime.combat_status if runtime is not None else None,
                current_hit_points=(
                    runtime.current_hit_points if runtime is not None else None
                ),
                max_hit_points=(runtime.max_hit_points if runtime is not None else None),
                keeper_notes=_campaign_memory_texts(
                    list(npc.keeper_notes),
                    item_limit=600,
                    count_limit=8,
                ),
            )
        )

    location_memories: list[CampaignLocationMemory] = []
    canonical_active_scene_id = canonical.active_scene_id if canonical is not None else None
    for scene in source_session.scenario.scenes:
        runtime = canonical.scene_runtime.get(scene.scene_id) if canonical is not None else None
        location_state = source_session.location_states.get(scene.scene_id)
        was_current = bool(
            scene.scene_id == canonical_active_scene_id
            or scene.scene_id == source_session.current_scene.scene_id
        )
        if runtime is not None:
            final_status = runtime.status
            entry_count = runtime.entry_count
            current_location_ref = runtime.current_location_ref
            flags = list(runtime.flags)
        else:
            final_status = (
                CanonicalSceneStatus.ACTIVE
                if was_current
                else CanonicalSceneStatus.AVAILABLE
                if scene.revealed
                else CanonicalSceneStatus.LOCKED
            )
            entry_count = int(was_current)
            current_location_ref = None
            flags = []
        meaningful = bool(
            was_current
            or scene.revealed
            or entry_count > 0
            or final_status.value
            in {"active", "completed", "failed", "suspended"}
            or location_state is not None
        )
        if not meaningful:
            continue
        location_memories.append(
            CampaignLocationMemory(
                source_scene_id=scene.scene_id,
                title=scene.title,
                phase=scene.phase,
                final_status=final_status,
                entry_count=entry_count,
                was_revealed=(scene.revealed or final_status.value != "locked"),
                was_current=was_current,
                current_location_ref=(
                    _campaign_memory_excerpt(current_location_ref, limit=160)
                    if current_location_ref
                    else None
                ),
                flags=_campaign_memory_texts(
                    flags,
                    item_limit=120,
                    count_limit=16,
                ),
                keeper_notes=_campaign_memory_texts(
                    list(scene.keeper_notes),
                    item_limit=600,
                    count_limit=8,
                ),
                runtime_notes=_campaign_memory_texts(
                    list(scene.runtime_notes),
                    item_limit=600,
                    count_limit=8,
                ),
                access_state=(
                    location_state.access_state if location_state is not None else None
                ),
                keeper_condition=(
                    _campaign_memory_excerpt(
                        location_state.keeper_condition,
                        limit=600,
                    )
                    if location_state is not None
                    else None
                ),
                known_to_investigators=bool(
                    location_state.known_to_investigators
                    if location_state is not None
                    else False
                ),
                public_summary=(
                    _campaign_memory_excerpt(
                        location_state.public_summary,
                        limit=400,
                    )
                    if location_state is not None
                    and location_state.public_summary is not None
                    else None
                ),
            )
        )

    unresolved_threads: list[CampaignUnresolvedThreadMemory] = []
    if canonical is not None:
        objective_values = canonical.objective_runtime.values()
    else:
        objective_values = []
    for objective in objective_values:
        if objective.status.value in {"locked", "completed"}:
            continue
        source_scene = scene_by_id.get(objective.scene_id or "")
        unresolved_threads.append(
            CampaignUnresolvedThreadMemory(
                source_objective_id=objective.objective_id,
                text=_campaign_memory_excerpt(objective.text, limit=600),
                status=objective.status,
                visibility_scope=objective.visibility_scope,
                source_scene_title=(source_scene.title if source_scene else None),
                source_beat_title=beat_title_by_id.get(objective.beat_id or ""),
                public_to_investigators=(objective.visibility_scope.value == "public"),
            )
        )
    if canonical is None:
        for objective in source_session.progress_state.active_scene_objectives:
            if objective.resolved:
                continue
            source_scene = scene_by_id.get(objective.scene_id or "")
            unresolved_threads.append(
                CampaignUnresolvedThreadMemory(
                    source_objective_id=objective.objective_id,
                    text=_campaign_memory_excerpt(objective.text, limit=600),
                    status=CanonicalObjectiveStatus.ACTIVE,
                    visibility_scope=CanonicalVisibilityScope.KP_ONLY,
                    source_scene_title=(source_scene.title if source_scene else None),
                    source_beat_title=beat_title_by_id.get(objective.beat_id or ""),
                    public_to_investigators=False,
                )
            )

    archived_thread_ids = {
        thread.source_objective_id for thread in unresolved_threads
    }
    prompt_by_id = {
        prompt.prompt_id: prompt
        for prompt in source_session.progress_state.queued_kp_prompts
    }
    for continuation in source_session.campaign_thread_continuations:
        if continuation.source_objective_id in archived_thread_ids:
            continue
        prompt = prompt_by_id.get(continuation.prompt_id)
        if prompt is None or not campaign_thread_prompt_is_open(prompt):
            continue
        unresolved_threads.append(
            CampaignUnresolvedThreadMemory(
                source_objective_id=continuation.source_objective_id,
                text=continuation.thread_text,
                status=CanonicalObjectiveStatus.ACTIVE,
                visibility_scope=continuation.visibility_scope,
                source_scene_title=continuation.source_scene_title,
                source_beat_title=continuation.source_beat_title,
                public_to_investigators=continuation.public_to_investigators,
            )
        )
        archived_thread_ids.add(continuation.source_objective_id)

    world_time = canonical.world_time_state if canonical is not None else None
    final_scene = scene_by_id.get(canonical_active_scene_id or "")
    return CampaignWorldMemory(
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
        final_scene_title=(
            final_scene.title if final_scene is not None else source_session.current_scene.title
        ),
        world_time_configured=bool(
            world_time is not None and world_time.clock_configured
        ),
        final_world_day=(world_time.game_day if world_time is not None else 1),
        final_minute_of_day=(world_time.minute_of_day if world_time is not None else 0),
        calendar_day_one=(world_time.calendar_day_one if world_time is not None and world_time.clock_configured else None),
        elapsed_minutes_total=(
            world_time.elapsed_minutes_total if world_time is not None else 0
        ),
        final_world_time_reason=(
            world_time.last_advance_reason
            if world_time is not None and world_time.clock_configured
            else None
        ),
        npc_memories=npc_memories,
        location_memories=location_memories,
        unresolved_threads=unresolved_threads,
        public_follow_up_hook=resolution.public_follow_up_hook,
        resolved_at=resolution.resolved_at,
        confirmed_by_operator_id=operator_id,
        archived_at=current_time,
        archive_policy=CAMPAIGN_WORLD_MEMORY_ARCHIVE_POLICY,
        rules_reference=CAMPAIGN_WORLD_MEMORY_RULE_REFERENCE,
        character_sheet_reference=CAMPAIGN_WORLD_MEMORY_CHARACTER_SHEET_REFERENCE,
    )


def build_follow_up_character_states(
    source_session: SessionState,
    *,
    current_time: datetime,
    carried_actor_ids: set[str] | None = None,
) -> dict[str, SessionCharacterState]:
    carried: dict[str, SessionCharacterState] = {}
    personal_endings = personal_endings_by_investigator(source_session)
    # Only recipients of the original clue receive the same opaque archive identity.
    archive_refs = {clue.clue_id: uuid4().hex for clue in source_session.scenario.clues}
    for participant in source_session.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        if carried_actor_ids is not None and participant.actor_id not in carried_actor_ids:
            continue
        source_state = source_session.character_states.get(participant.actor_id)
        if source_state is None:
            raise ValueError(f"character_state_missing:{participant.actor_id}")
        case_memory = build_investigator_case_memory(
            source_session,
            actor_id=participant.actor_id,
            archive_refs=archive_refs,
            personal_endings=personal_endings.get(participant.actor_id),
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
    retired_actor_ids: list[str] | None = None,
    new_actor_ids: list[str] | None = None,
    previous_browser_join_allowed: bool = False,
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
        retired_actor_ids=retired_actor_ids or [],
        new_actor_ids=new_actor_ids or [],
        previous_browser_join_allowed=previous_browser_join_allowed,
        carryover_policy=FOLLOW_UP_CARRYOVER_POLICY,
        carried_fields=list(FOLLOW_UP_CARRIED_FIELDS),
        reset_fields=list(FOLLOW_UP_RESET_FIELDS),
        confirmed_by_operator_id=operator_id,
        rules_reference=FOLLOW_UP_RULE_REFERENCE,
        character_sheet_reference=FOLLOW_UP_CHARACTER_SHEET_REFERENCE,
        created_at=current_time,
    )
