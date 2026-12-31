from __future__ import annotations

from coc_runner.domain.scenario_investigator_tracks import investigator_track_views

from coc_runner.domain.investigator_location import (
    investigator_scene, investigators_at_scene, present_investigators_at_scene,
)
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator
from coc_runner.domain.models import (
    AuthoritativeAction,
    BehaviorPrecedent,
    CharacterSecrets,
    ChaseContext,
    ClueProgressState,
    CombatContext,
    EventType,
    InvestigatorView,
    InvestigatorFollowUpEntry,
    ParticipantKind,
    SessionStatus,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
    KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
    KeeperPromptStatus,
    KeeperPromptPriority,
    KeeperWorkflowSummary,
    KeeperWorkflowState,
    ParticipantAttendanceState,
    ParticipantAttendanceStatus,
    ParticipantAttendanceView,
    QueuedKPPrompt,
    RuleGroundingSummary,
    ScenarioClue,
    SceneState,
    SessionCharacterState,
    SessionEvent,
    SessionParticipantSummary,
    SessionState,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.location_state import project_visible_location_state
from coc_runner.domain.npc_conversation import project_npc_conversations
from coc_runner.domain.clue_action_reference import clue_reference_payload
from coc_runner.domain.archived_clue_reference import archived_clue_reference_payload
from coc_runner.domain.notebook_evidence import available_notebook_evidence
from coc_runner.domain.san_int import san_int_opportunities
from coc_runner.domain.scenario_resolution import (
    build_public_scenario_resolution_view,
)
from coc_runner.domain.scenario_beat_outcome import (
    PRIVATE_BEAT_OUTCOME_KEYS,
    REMOTE_NARRATION_REBASE_KEY,
    PLAYER_DECLARATION_ROLE_PROOF,
)
from coc_runner.domain.scenario_pressure import PRESSURE_OUTCOME_KEYS
from coc_runner.domain.narration_npc_outcome import NARRATION_NPC_OUTCOME_KEY


PUBLIC_CURRENT_SCENE_REF = "scene.current-public-view"
_CLUE_SHARE_DECISIONS = (
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
    KEEPER_CLUE_SHARE_REJECTION_ACTION_TYPE,
)


def _character_state_without_archived_handouts(state: SessionCharacterState) -> SessionCharacterState:
    history = []
    for memory in state.case_memory_history:
        if any(clue.player_handout is not None for clue in memory.known_clues):
            clues = [clue if clue.player_handout is None else clue.model_copy(update={"player_handout": None})
                     for clue in memory.known_clues]
            memory = memory.model_copy(update={"known_clues": clues})
        history.append(memory)
    if all(projected is original for projected, original in zip(history, state.case_memory_history, strict=True)):
        return state
    return state.model_copy(update={"case_memory_history": history})


def project_investigator_follow_up(
    source: SessionState, child: SessionState, viewer_id: str,
) -> InvestigatorFollowUpEntry | None:
    """Expose a join destination, never credentials, only for the same carried character."""
    continuity = child.continuity
    resolution = source.scenario_resolution
    if (
        source.status != SessionStatus.COMPLETED or resolution is None or continuity is None
        or child.keeper_id != source.keeper_id
        or continuity.previous_session_id != source.session_id
        or continuity.previous_resolution_id != resolution.resolution_id
        or continuity.previous_session_version != source.state_version
        or viewer_id not in continuity.carried_actor_ids
    ):
        return None
    original = next((p for p in source.participants if p.actor_id == viewer_id), None)
    continued = next((p for p in child.participants if p.actor_id == viewer_id), None)
    if (
        original is None or continued is None
        or original.kind != ParticipantKind.HUMAN or continued.kind != ParticipantKind.HUMAN
        or original.character.id != continued.character.id
    ):
        return None
    return InvestigatorFollowUpEntry(
        session_id=child.session_id, actor_id=viewer_id,
        sequence_number=continuity.sequence_number,
        previous_browser_join_allowed=continuity.previous_browser_join_allowed,
    )


def _project_clue_for_investigator(clue: ScenarioClue) -> ScenarioClue:
    return clue.model_copy(
        deep=True,
        update={
            "core_clue_flag": False,
            "alternate_paths": [],
            "fail_forward_text": None,
            "discovery_triggers": [],
            "fail_forward_triggers": [],
        },
    )


def _is_visible_to_viewer(
    *,
    visibility_scope: VisibilityScope,
    visible_to: list[str],
    viewer_id: str | None,
    viewer_role: ViewerRole,
) -> bool:
    if visibility_scope == VisibilityScope.SYSTEM_INTERNAL:
        return False
    if viewer_role == ViewerRole.KEEPER:
        return True
    if visibility_scope == VisibilityScope.KP_ONLY:
        return False
    if visibility_scope == VisibilityScope.PUBLIC:
        return True
    if viewer_id is None:
        return False
    return viewer_id in visible_to


def is_visible_to_viewer(
    *,
    visibility_scope: VisibilityScope,
    visible_to: list[str],
    viewer_id: str | None,
    viewer_role: ViewerRole,
) -> bool:
    return _is_visible_to_viewer(
        visibility_scope=visibility_scope,
        visible_to=visible_to,
        viewer_id=viewer_id,
        viewer_role=viewer_role,
    )


def is_clue_known_to_investigator(clue: ScenarioClue, *, actor_id: str | None) -> bool:
    """Shared knowledge does not require independent discovery or ownership."""
    return clue.status != ClueProgressState.UNDISCOVERED and _is_visible_to_viewer(
        visibility_scope=clue.visibility_scope,
        visible_to=clue.visible_to,
        viewer_id=actor_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    )


def project_current_scene_for_viewer(
    session: SessionState,
    *,
    viewer_id: str | None,
    viewer_role: ViewerRole,
) -> SceneState:
    if viewer_role == ViewerRole.KEEPER:
        return session.current_scene.model_copy(deep=True)

    current_scene = session.investigator_scenes.get(viewer_id, session.current_scene)
    registered_scene = next(
        (
            scene
            for scene in session.scenario.scenes
            if scene.scene_id == current_scene.scene_id
        ),
        None,
    )
    if registered_scene is None or is_scene_known_to_investigator(registered_scene, viewer_id):
        return current_scene.model_copy(deep=True)

    if viewer_id in session.investigator_scenes and registered_scene.visibility_scope == VisibilityScope.PUBLIC:
        # Keeper disclosed this placement to the actor, not to the whole table.
        return current_scene.model_copy(update={"scene_id": PUBLIC_CURRENT_SCENE_REF}, deep=True)

    title = current_scene.title
    summary = current_scene.summary
    if title == registered_scene.title:
        title = "现在的地点"
    if summary == registered_scene.summary:
        summary = "主持人还没有描述这里。"
    return SceneState(
        scene_id=PUBLIC_CURRENT_SCENE_REF,
        title=title,
        summary=summary,
        phase="investigation",
    )


def _is_active_keeper_prompt(status: KeeperPromptStatus) -> bool:
    return status in {KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED}


def _effective_keeper_prompt_assignee(
    session: SessionState,
    prompt: QueuedKPPrompt,
) -> str | None:
    assigned_to = prompt.assigned_to.strip() if prompt.assigned_to is not None else ""
    if not assigned_to:
        return session.keeper_id
    if assigned_to == session.keeper_id:
        return assigned_to
    if assigned_to.startswith("keeper_"):
        return session.keeper_id
    return assigned_to


def normalize_keeper_prompt_for_keeper(
    session: SessionState,
    prompt: QueuedKPPrompt,
) -> QueuedKPPrompt:
    effective_assigned_to = _effective_keeper_prompt_assignee(session, prompt)
    if effective_assigned_to == prompt.assigned_to:
        return prompt.model_copy(deep=True)
    return prompt.model_copy(
        deep=True,
        update={"assigned_to": effective_assigned_to},
    )


def _priority_label(priority: KeeperPromptPriority) -> str:
    return {
        KeeperPromptPriority.LOW: "低",
        KeeperPromptPriority.MEDIUM: "中",
        KeeperPromptPriority.HIGH: "高",
    }[priority]


def _status_label(status: KeeperPromptStatus) -> str:
    return {
        KeeperPromptStatus.PENDING: "待处理",
        KeeperPromptStatus.ACKNOWLEDGED: "已确认",
        KeeperPromptStatus.DISMISSED: "已忽略",
        KeeperPromptStatus.COMPLETED: "已完成",
    }[status]


def _scene_label(session: SessionState, scene_id: str | None) -> str | None:
    if scene_id is None:
        return None
    scene = next((scene for scene in session.scenario.scenes if scene.scene_id == scene_id), None)
    if scene is None:
        return scene_id
    return f"{scene.title}（{scene_id}）"


def _beat_label(session: SessionState, beat_id: str | None) -> str | None:
    if beat_id is None:
        return None
    beat = next((beat for beat in session.scenario.beats if beat.beat_id == beat_id), None)
    if beat is None:
        return beat_id
    return f"{beat.title}（{beat_id}）"


def _build_prompt_lines(
    *,
    session: SessionState,
    active_prompts,
) -> list[str]:
    lines: list[str] = []
    for prompt in active_prompts:
        category = f" / {prompt.category}" if prompt.category else ""
        details: list[str] = []
        if prompt.assigned_to is not None:
            details.append(f"指派：{prompt.assigned_to}")
        if prompt.scene_id is not None:
            details.append(f"场景：{_scene_label(session, prompt.scene_id)}")
        if prompt.beat_id is not None:
            details.append(f"节点：{_beat_label(session, prompt.beat_id)}")
        if prompt.source_action_id is not None:
            details.append(f"动作：{prompt.source_action_id}")
        if prompt.trigger_reason is not None:
            details.append(f"原因：{prompt.trigger_reason}")
        if prompt.notes:
            details.append(f"备注：{' / '.join(prompt.notes)}")
        line = (
            f"{_priority_label(prompt.priority)}优先提示（{_status_label(prompt.status)}{category}）："
            f"{prompt.prompt_text}"
        )
        if details:
            line = f"{line}；" + "；".join(details)
        lines.append(line)
    return lines


def _build_objective_lines(
    *,
    session: SessionState,
    unresolved_objectives,
) -> list[str]:
    lines: list[str] = []
    for objective in unresolved_objectives:
        origin_label = "场景目标" if objective.origin.value == "scene" else "节点目标"
        details: list[str] = []
        if objective.scene_id is not None:
            details.append(f"场景：{_scene_label(session, objective.scene_id)}")
        if objective.beat_id is not None:
            details.append(f"节点：{_beat_label(session, objective.beat_id)}")
        if objective.source_action_id is not None:
            details.append(f"动作：{objective.source_action_id}")
        if objective.trigger_reason is not None:
            details.append(f"原因：{objective.trigger_reason}")
        line = f"待处理{origin_label}：{objective.text}"
        if details:
            line = f"{line}；" + "；".join(details)
        lines.append(line)
    return lines


def _build_completed_objective_lines(
    *,
    session: SessionState,
    recent_completed_objectives,
) -> list[str]:
    lines: list[str] = []
    for objective in recent_completed_objectives:
        details: list[str] = []
        if objective.scene_id is not None:
            details.append(f"场景：{_scene_label(session, objective.scene_id)}")
        if objective.beat_id is not None:
            details.append(f"节点：{_beat_label(session, objective.beat_id)}")
        if objective.source_action_id is not None:
            details.append(f"动作：{objective.source_action_id}")
        if objective.trigger_reason is not None:
            details.append(f"原因：{objective.trigger_reason}")
        line = f"最近完成目标：{objective.text}"
        if details:
            line = f"{line}；" + "；".join(details)
        lines.append(line)
    return lines


def _build_progression_lines(
    *,
    session: SessionState,
    recent_transitions,
) -> list[str]:
    lines: list[str] = []
    for transition in recent_transitions:
        details: list[str] = []
        beat_label = _beat_label(session, transition.beat_id)
        if beat_label is not None:
            details.append(f"节点：{beat_label}")
        if transition.trigger_action_id is not None:
            details.append(f"动作：{transition.trigger_action_id}")
        if transition.reason is not None:
            details.append(f"原因：{transition.reason}")
        line = f"最近推进：{transition.summary}"
        if details:
            line = f"{line}；" + "；".join(details)
        lines.append(line)
    return lines


def _build_keeper_summary_lines(
    *,
    prompt_lines: list[str],
    objective_lines: list[str],
    completed_objective_lines: list[str],
    progression_lines: list[str],
) -> list[str]:
    return [*prompt_lines, *objective_lines, *completed_objective_lines, *progression_lines]


def _sanitize_rules_grounding_for_investigator(
    rules_grounding: RuleGroundingSummary | None,
) -> RuleGroundingSummary | None:
    if rules_grounding is None:
        return None
    return rules_grounding.model_copy(
        deep=True,
        update={
            "review_summary": None,
            "human_review_recommended": False,
            "human_review_reason": None,
        },
    )


def _sanitize_rules_grounding_payload_for_investigator(
    payload: dict,
) -> dict:
    sanitized = dict(payload)
    sanitized.pop("review_summary", None)
    if "human_review_recommended" in sanitized:
        sanitized["human_review_recommended"] = False
    sanitized.pop("human_review_reason", None)
    return sanitized


def _sanitize_event_for_investigator(
    event: SessionEvent,
    viewer_id: str | None,
) -> SessionEvent:
    sanitized_event = event.model_copy(deep=True)
    reference = clue_reference_payload(sanitized_event.structured_payload)
    sanitized_event.structured_payload.pop("clue_reference", None)
    sanitized_event.structured_payload.update(reference)
    archived_reference = archived_clue_reference_payload(sanitized_event.structured_payload)
    sanitized_event.structured_payload.pop("archived_clue_reference", None)
    sanitized_event.structured_payload.update(archived_reference)
    if sanitized_event.structured_payload.get("type") in _CLUE_SHARE_DECISIONS:
        sanitized_event.structured_payload.pop("keeper_note", None)
    sanitized_event.structured_payload.pop(NARRATION_NPC_OUTCOME_KEY, None)
    sanitized_event.structured_payload.pop(PLAYER_DECLARATION_ROLE_PROOF, None)
    sanitized_event.structured_payload.pop(REMOTE_NARRATION_REBASE_KEY, None)
    if sanitized_event.structured_payload.get("control_type") == "investigator_scene_assignment":
        payload = sanitized_event.structured_payload
        source_ids = payload.pop("source_player_action_ids", None)
        source_actors = payload.pop("source_actor_ids", None)
        if (
            viewer_id and isinstance(source_ids, list) and isinstance(source_actors, list)
            and len(source_ids) == len(source_actors)
        ):
            own_sources = [source_id for source_id, actor_id in zip(source_ids, source_actors, strict=True)
                           if actor_id == viewer_id and isinstance(source_id, str)]
            if own_sources:
                payload["source_player_action_ids"] = own_sources
                payload["source_actor_ids"] = [viewer_id] * len(own_sources)
    if any(key in sanitized_event.structured_payload for key in PRIVATE_BEAT_OUTCOME_KEYS):
        for key in (
            *PRIVATE_BEAT_OUTCOME_KEYS,
            "applied_beat_transitions", "applied_effects", "execution_summary",
            *PRESSURE_OUTCOME_KEYS,
        ):
            sanitized_event.structured_payload.pop(key, None)
    if sanitized_event.event_type != EventType.REVIEWED_ACTION:
        sanitized_event.rules_grounding = _sanitize_rules_grounding_for_investigator(
            sanitized_event.rules_grounding
        )
        rules_grounding_payload = sanitized_event.structured_payload.get("rules_grounding")
        if isinstance(rules_grounding_payload, dict):
            sanitized_event.structured_payload["rules_grounding"] = (
                _sanitize_rules_grounding_payload_for_investigator(rules_grounding_payload)
            )
        return sanitized_event

    for key in (
        "authoritative_action_id",
        "source_type",
        "review_id",
        "draft_id",
        "review_status",
        "final_structured_action",
        "learn_from_final",
        "review_summary",
        "player_action_excerpt",
        "player_action_excerpts",
        "rule_check_receipts",
        "effects",
        "effect_contract_origin",
        "applied_effects",
        "applied_beat_transitions",
        "execution_summary",
        "applied_state_changes",
    ):
        sanitized_event.structured_payload.pop(key, None)
    rules_grounding_payload = sanitized_event.structured_payload.get("rules_grounding")
    if isinstance(rules_grounding_payload, dict):
        sanitized_event.structured_payload["rules_grounding"] = (
            _sanitize_rules_grounding_payload_for_investigator(rules_grounding_payload)
        )
    sanitized_event.rules_grounding = _sanitize_rules_grounding_for_investigator(
        sanitized_event.rules_grounding
    )
    return sanitized_event


def _sanitize_action_for_investigator(action: AuthoritativeAction) -> AuthoritativeAction:
    has_private_outcome = (
        NARRATION_NPC_OUTCOME_KEY in action.structured_action
        or any(key in action.structured_action for key in PRIVATE_BEAT_OUTCOME_KEYS)
    )
    is_clue_share_decision = action.structured_action.get("type") in _CLUE_SHARE_DECISIONS
    has_clue_reference = "clue_reference" in action.structured_action
    has_archived_reference = "archived_clue_reference" in action.structured_action
    if (not has_private_outcome and not is_clue_share_decision and not has_clue_reference and not has_archived_reference
            and not {PLAYER_DECLARATION_ROLE_PROOF, REMOTE_NARRATION_REBASE_KEY}.intersection(action.structured_action)):
        return action
    safe = action.model_copy(deep=True)
    if has_clue_reference:
        reference = clue_reference_payload(safe.structured_action)
        safe.structured_action.pop("clue_reference", None)
        safe.structured_action.update(reference)
    if has_archived_reference:
        archived_reference = archived_clue_reference_payload(safe.structured_action)
        safe.structured_action.pop("archived_clue_reference", None)
        safe.structured_action.update(archived_reference)
    if is_clue_share_decision:
        safe.structured_action.pop("keeper_note", None)
    safe.structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF, None)
    safe.structured_action.pop(REMOTE_NARRATION_REBASE_KEY, None)
    if not has_private_outcome:
        return safe
    safe.structured_action.pop(NARRATION_NPC_OUTCOME_KEY, None)
    for key in (*PRIVATE_BEAT_OUTCOME_KEYS, *PRESSURE_OUTCOME_KEYS):
        safe.structured_action.pop(key, None)
    safe.applied_beat_transitions = []
    safe.applied_effects = []
    safe.execution_summary = None
    return safe


def _project_combat_context_for_viewer(
    combat_context: CombatContext | None,
    *,
    viewer_id: str | None,
    viewer_role: ViewerRole,
) -> CombatContext | None:
    if combat_context is None:
        return None

    projected = combat_context.model_copy(deep=True)
    if viewer_role == ViewerRole.INVESTIGATOR:
        projected.departed_action_debts = {}
        # Whom the opposition could sweep together is the Keeper's plan until they fire.
        projected.sweep_transition_facts = [
            fact for fact in projected.sweep_transition_facts
            if fact.shooter_actor_id not in projected.selected_npc_ids
        ]
    pending_attack = projected.pending_npc_attack
    if (
        viewer_role != ViewerRole.INVESTIGATOR
        or viewer_id is None
        or pending_attack is None
        or not pending_attack.sweep_targets
    ):
        return projected

    pending_attack.sweep_targets = [
        target
        if target.target_actor_id == viewer_id
        else target.model_copy(
            update={
                "response_mode": None,
                "response_source": None,
                "proxy_operator_id": None,
                "dodge_target_value": None,
                "dodge_roll": None,
                "dive_for_cover_succeeded": False,
                "next_action_forfeited": False,
                "responded_at": None,
            }
        )
        for target in pending_attack.sweep_targets
    ]
    return projected


def _project_chase_context_for_viewer(chase: ChaseContext | None, viewer_role: ViewerRole) -> ChaseContext | None:
    if chase is None:
        return None
    projected = chase.model_copy(deep=True)
    if viewer_role != ViewerRole.KEEPER and chase.quarry_kind == 'npc':
        projected.quarry_action_history = [record.model_copy(update={
            'obstacle_id': None, 'obstacle_kind': None, 'skill_name': None,
            'skill_value': None, 'roll': None, 'effective_success': None})
                                          for record in projected.quarry_action_history]
    return projected


def filter_session_for_viewer(
    session: SessionState,
    *,
    viewer_id: str | None,
    viewer_role: ViewerRole,
) -> InvestigatorView:
    if viewer_role == ViewerRole.INVESTIGATOR and viewer_id is None:
        raise ValueError("viewer_id is required for investigator views")

    visible_events = [
        event
        for event in session.timeline
        if _is_visible_to_viewer(
            visibility_scope=event.visibility_scope,
            visible_to=event.visible_to,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
    ]
    if viewer_role == ViewerRole.KEEPER:
        visible_draft_actions = [
            draft
            for draft in session.draft_actions
            if _is_visible_to_viewer(
                visibility_scope=draft.visibility_scope,
                visible_to=draft.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            )
        ]
        visible_reviewed_actions = [
            reviewed
            for reviewed in session.reviewed_actions
            if _is_visible_to_viewer(
                visibility_scope=reviewed.visibility_scope,
                visible_to=reviewed.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            )
        ]
        visible_authoritative_actions = [
            action
            for action in session.authoritative_actions
            if _is_visible_to_viewer(
                visibility_scope=action.visibility_scope,
                visible_to=action.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            )
        ]
    else:
        visible_events = [_sanitize_event_for_investigator(event, viewer_id) for event in visible_events]
        visible_draft_actions = []
        visible_reviewed_actions = []
        visible_authoritative_actions = [
            _sanitize_action_for_investigator(action)
            for action in session.authoritative_actions
            if action.review_id is None
            and action.draft_id is None
            and _is_visible_to_viewer(
                visibility_scope=action.visibility_scope,
                visible_to=action.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            )
        ]
    visible_clues = [
        clue if viewer_role == ViewerRole.KEEPER else _project_clue_for_investigator(clue)
        for clue in session.scenario.clues
        if (
            _is_visible_to_viewer(
                visibility_scope=clue.visibility_scope,
                visible_to=clue.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            )
            if viewer_role == ViewerRole.KEEPER
            else is_clue_known_to_investigator(clue, actor_id=viewer_id)
        )
    ]
    visible_clue_ids = {clue.clue_id for clue in visible_clues}
    visible_scenes = [
        scene
        for scene in session.scenario.scenes
        if is_scene_known_to_investigator(scene, viewer_id)
    ]

    participant_summaries = [
        SessionParticipantSummary(
            actor_id=participant.actor_id,
            display_name=participant.display_name,
            kind=participant.kind,
            character=(
                participant.character
                if viewer_role == ViewerRole.KEEPER
                or participant.actor_id == viewer_id
                else participant.character.model_copy(update={
                    "notes": None, "weapons": [], "melee_weapons": [],
                })
            ),
        )
        for participant in session.participants
    ]
    participant_attendance: dict[str, ParticipantAttendanceView] = {}
    human_actor_ids = {
        participant.actor_id
        for participant in session.participants
        if participant.kind.value == "human"
    }
    for participant in session.participants:
        if participant.actor_id not in human_actor_ids:
            continue
        attendance = session.participant_attendance.get(participant.actor_id)
        if attendance is None:
            attendance = ParticipantAttendanceState(
                actor_id=participant.actor_id,
                status=ParticipantAttendanceStatus.PRESENT,
                updated_by_operator_id=session.keeper_id,
                updated_at=session.created_at,
            )
        participant_attendance[participant.actor_id] = ParticipantAttendanceView(
            actor_id=participant.actor_id,
            status=attendance.status,
            keeper_npc_sweep_defense_proxy_enabled=(
                attendance.keeper_npc_sweep_defense_proxy_enabled
            ),
            absence_reason=(
                attendance.absence_reason
                if viewer_role == ViewerRole.KEEPER
                or participant.actor_id == viewer_id
                else None
            ),
            updated_at=attendance.updated_at,
            return_requested_at=(attendance.return_requested_at if viewer_role == ViewerRole.KEEPER
                                 or participant.actor_id == viewer_id else None),
        )

    own_private_state = None
    own_character_state = None
    visible_private_state_by_actor: dict[str, CharacterSecrets] = {}
    visible_character_states_by_actor: dict[str, SessionCharacterState] = {}
    behavior_memory_by_actor: dict[str, list[BehaviorPrecedent]] = {}
    keeper_workflow = None
    keeper_progress_state = None
    if viewer_role == ViewerRole.KEEPER:
        visible_private_state_by_actor = {
            participant.actor_id: participant.secrets for participant in session.participants
        }
        visible_character_states_by_actor = {
            actor: _character_state_without_archived_handouts(state)
            for actor, state in session.character_states.items()
        }
        behavior_memory_by_actor = session.behavior_memory
        keeper_progress_state = session.progress_state.model_copy(deep=True)
        keeper_progress_state.queued_kp_prompts = [
            normalize_keeper_prompt_for_keeper(session, prompt)
            for prompt in session.progress_state.queued_kp_prompts
        ]
        active_prompts = [
            prompt.model_copy(deep=True)
            for prompt in keeper_progress_state.queued_kp_prompts
            if _is_active_keeper_prompt(prompt.status)
        ]
        unresolved_objectives = [
            objective.model_copy(deep=True)
            for objective in keeper_progress_state.active_scene_objectives
            if not objective.resolved
        ]
        recent_completed_objectives = [
            objective.model_copy(deep=True)
            for objective in reversed(keeper_progress_state.completed_objective_history[-5:])
        ]
        recent_transitions = [
            transition.model_copy(deep=True)
            for transition in reversed(keeper_progress_state.transition_history[-5:])
        ]
        prompt_lines = _build_prompt_lines(
            session=session,
            active_prompts=active_prompts,
        )
        objective_lines = _build_objective_lines(
            session=session,
            unresolved_objectives=unresolved_objectives,
        )
        completed_objective_lines = _build_completed_objective_lines(
            session=session,
            recent_completed_objectives=recent_completed_objectives,
        )
        progression_lines = _build_progression_lines(
            session=session,
            recent_transitions=recent_transitions,
        )
        keeper_workflow = KeeperWorkflowState(
            active_prompts=active_prompts,
            unresolved_objectives=unresolved_objectives,
            summary=KeeperWorkflowSummary(
                active_prompt_count=len(active_prompts),
                unresolved_objective_count=len(unresolved_objectives),
                recently_completed_objectives=recent_completed_objectives,
                recent_beat_transitions=recent_transitions,
                prompt_lines=prompt_lines,
                objective_lines=objective_lines,
                completed_objective_lines=completed_objective_lines,
                progression_lines=progression_lines,
                summary_lines=_build_keeper_summary_lines(
                    prompt_lines=prompt_lines,
                    objective_lines=objective_lines,
                    completed_objective_lines=completed_objective_lines,
                    progression_lines=progression_lines,
                ),
            ),
        )
    elif viewer_id is not None:
        for participant in session.participants:
            if participant.actor_id == viewer_id:
                own_private_state = participant.secrets
                break
        if (state := session.character_states.get(viewer_id)) is not None:
            own_character_state = _character_state_without_archived_handouts(state)

    active_development_phase = None
    if session.active_development_phase is not None:
        active_development_phase = session.active_development_phase.model_copy(deep=True)
        if viewer_role == ViewerRole.INVESTIGATOR:
            active_development_phase.luck_recovery_completed_actor_ids = [
                actor_id
                for actor_id in active_development_phase.luck_recovery_completed_actor_ids
                if actor_id == viewer_id
            ]

    visible_location_states = [
        projected
        for state in sorted(
            session.location_states.values(),
            key=lambda item: (item.updated_at, item.scene_id),
        )
        if (projected := project_visible_location_state(state)) is not None
    ]
    def can_observe_conflict(context: CombatContext | ChaseContext | None) -> bool:
        if context is None:
            return False
        if viewer_role == ViewerRole.KEEPER:
            return True
        if context.observer_actor_ids is not None:
            return viewer_id in context.observer_actor_ids
        # Older saves have no recorded witnesses; retain their location-based policy.
        return not session.investigator_scenes or viewer_id in investigators_at_scene(session)

    own_tie = None
    if viewer_role == ViewerRole.INVESTIGATOR and viewer_id in human_actor_ids and session.scenario.authoring_source:
        key = session.case_tie_keys.get(viewer_id)
        own_tie = next((tie.brief() for tie in session.scenario.authoring_source.case_ties if tie.key == key), None)

    return InvestigatorView(
        session_id=session.session_id,
        session_status=session.status,
        playtest_group=session.playtest_group,
        viewer_id=viewer_id,
        viewer_role=viewer_role,
        keeper_name=session.keeper_name,
        language_preference=session.language_preference,
        campaign_settings=session.campaign_settings,
        scenario=session.scenario.model_copy(
            update={
                "pressure_clock": session.scenario.pressure_clock if viewer_role == ViewerRole.KEEPER else None,
                "authoring_source": session.scenario.authoring_source if viewer_role == ViewerRole.KEEPER else None,
                "npc_schedule": session.scenario.npc_schedule if viewer_role == ViewerRole.KEEPER else [],
                "timed_plot": session.scenario.timed_plot if viewer_role == ViewerRole.KEEPER else [],
                "npc_investigation_plans": session.scenario.npc_investigation_plans if viewer_role == ViewerRole.KEEPER else [],
                "clues": visible_clues,
                "beats": session.scenario.beats if viewer_role == ViewerRole.KEEPER else [],
                "scenes": (
                    session.scenario.scenes
                    if viewer_role == ViewerRole.KEEPER
                    else [
                        scene.model_copy(
                            update={
                                "linked_clue_ids": [
                                    clue_id for clue_id in scene.linked_clue_ids if clue_id in visible_clue_ids
                                ],
                                "scene_objectives": [],
                                "known_to_actor_ids": None,
                                "entry_policy": "keeper",
                                "entry_clue_ids": [],
                                "entry_clue_routes": [],
                                "keeper_notes": [],
                                "runtime_notes": [],
                                "suggestion_hooks": [],
                            }
                        )
                        for scene in visible_scenes
                    ]
                ),
                "start_scene_id": (
                    session.scenario.start_scene_id
                    if viewer_role == ViewerRole.KEEPER
                    or session.scenario.start_scene_id in {scene.scene_id for scene in visible_scenes}
                    else None
                ),
                "npcs": session.scenario.npcs if viewer_role == ViewerRole.KEEPER else [],
                "conclusions": (
                    session.scenario.conclusions
                    if viewer_role == ViewerRole.KEEPER
                    else []
                ),
            }
        ),
        current_scene=project_current_scene_for_viewer(
            session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        ),
        participants=participant_summaries,
        participant_attendance=participant_attendance,
        visible_events=visible_events,
        visible_npc_conversations=project_npc_conversations(
            session.npc_conversations, keeper=viewer_role == ViewerRole.KEEPER,
            viewer_id=viewer_id,
        ),
        visible_investigator_notebooks={
            actor: [entry.model_copy(deep=True) for entry in entries]
            for actor, entries in session.investigator_notebooks.items()
            if viewer_role == ViewerRole.KEEPER or (viewer_role == ViewerRole.INVESTIGATOR and viewer_id == actor)
        },
        notebook_evidence_options=(
            available_notebook_evidence(session, viewer_id)
            if viewer_role == ViewerRole.INVESTIGATOR and viewer_id in human_actor_ids else []
        ),
        visible_notebook_shares=[record.model_copy(deep=True) for record in session.notebook_share_requests
            if viewer_role == ViewerRole.KEEPER or (viewer_role == ViewerRole.INVESTIGATOR and record.actor_id == viewer_id)],
        visible_notebook_communications=list({item.share_id: item.model_copy(deep=True)
            for actor, entries in session.notebook_communications.items() for item in entries
            if viewer_role == ViewerRole.KEEPER or (viewer_role == ViewerRole.INVESTIGATOR and actor == viewer_id)}.values()),
        notebook_share_targets=(
            [actor for actor in present_investigators_at_scene(session, investigator_scene(session, viewer_id).scene_id)
             if actor != viewer_id]
            if viewer_role == ViewerRole.INVESTIGATOR and viewer_id is not None
            and viewer_id in present_investigators_at_scene(session, investigator_scene(session, viewer_id).scene_id)
            else []
        ),
        npc_conversation_share_targets=(
            [actor for actor in present_investigators_at_scene(session, investigator_scene(session, viewer_id).scene_id)
             if actor != viewer_id]
            if viewer_role == ViewerRole.INVESTIGATOR and viewer_id is not None
            and project_npc_conversations(session.npc_conversations, keeper=False, viewer_id=viewer_id)
            and (viewer_id not in session.participant_attendance
                 or session.participant_attendance[viewer_id].status == ParticipantAttendanceStatus.PRESENT)
            else []
        ),
        visible_draft_actions=visible_draft_actions,
        visible_reviewed_actions=visible_reviewed_actions,
        visible_authoritative_actions=visible_authoritative_actions,
        keeper_rollback_invalidation_history=(
            [
                record.model_copy(deep=True)
                for record in session.rollback_invalidation_history
            ]
            if viewer_role == ViewerRole.KEEPER
            else []
        ),
        own_private_state=own_private_state,
        own_character_state=own_character_state,
        own_case_tie=own_tie,
        public_shared_tracks=investigator_track_views(
            [spec for spec in session.scenario.authoring_source.shared_tracks if spec.public],
            session.shared_track_values,
        ) if session.scenario.authoring_source else [],
        own_investigator_tracks=investigator_track_views(
            session.scenario.authoring_source.investigator_tracks,
            session.investigator_track_values.get(viewer_id, {}),
        ) if (viewer_role == ViewerRole.INVESTIGATOR and viewer_id in human_actor_ids
              and session.scenario.authoring_source is not None) else [],
        own_san_int_opportunities=(
            san_int_opportunities(session, viewer_id)
            if viewer_role == ViewerRole.INVESTIGATOR and viewer_id is not None else []
        ),
        visible_private_state_by_actor=visible_private_state_by_actor,
        visible_character_states_by_actor=visible_character_states_by_actor,
        combat_context=_project_combat_context_for_viewer(
            session.combat_context if can_observe_conflict(session.combat_context) else None,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        ),
        chase_context=_project_chase_context_for_viewer(session.chase_context, viewer_role)
        if session.chase_context is not None and can_observe_conflict(session.chase_context)
        else None,
        active_development_phase=active_development_phase,
        scenario_resolution=build_public_scenario_resolution_view(
            session.scenario_resolution, investigator_id=viewer_id if viewer_role == ViewerRole.INVESTIGATOR else None,
        ),
        continuity=(
            session.continuity.model_copy(deep=True)
            if session.continuity is not None
            else None
        ),
        keeper_campaign_world_memory_history=(
            [
                memory.model_copy(deep=True)
                for memory in session.campaign_world_memory_history
            ]
            if viewer_role == ViewerRole.KEEPER
            else []
        ),
        keeper_campaign_thread_continuations=(
            [
                continuation.model_copy(deep=True)
                for continuation in session.campaign_thread_continuations
            ]
            if viewer_role == ViewerRole.KEEPER
            else []
        ),
        keeper_location_states=(
            {
                scene_id: state.model_copy(deep=True)
                for scene_id, state in session.location_states.items()
            }
            if viewer_role == ViewerRole.KEEPER
            else {}
        ),
        visible_location_states=visible_location_states,
        behavior_memory_by_actor=behavior_memory_by_actor,
        progress_state=keeper_progress_state if viewer_role == ViewerRole.KEEPER else None,
        keeper_workflow=keeper_workflow,
        state_version=session.state_version,
        updated_at=session.updated_at,
    )
