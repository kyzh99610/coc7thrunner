from __future__ import annotations

from coc_runner.application.campaign_thread_continuation import (
    CAMPAIGN_THREAD_CONTINUATION_CATEGORY,
)
from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.application.combined_skill_check_workflow import (
    pending_combined_skill_check_prompts,
)
from coc_runner.application.opposed_check_workflow import (
    pending_opposed_check_prompts,
)
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.push_check_workflow import has_open_push_check_workflow
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.models import (
    DevelopmentPhaseStatus,
    KeeperPromptStatus,
    ReviewStatus,
    QueuedKPPrompt,
    SessionState,
    SessionStatus,
)


def scenario_resolution_blocking_prompts(session: SessionState) -> tuple[QueuedKPPrompt, ...]:
    continuation_prompt_ids = {
        continuation.prompt_id for continuation in session.campaign_thread_continuations
    }
    return tuple(
        prompt for prompt in session.progress_state.queued_kp_prompts
        if prompt.status in {KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED}
        and not (
            prompt.category == CAMPAIGN_THREAD_CONTINUATION_CATEGORY
            and prompt.prompt_id in continuation_prompt_ids
        )
    )


def collect_scenario_resolution_runtime_blockers(
    session: SessionState,
) -> tuple[str, ...]:
    blockers: list[str] = []
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        blockers.append("session_not_active_or_paused")
    if (
        session.active_development_phase is not None
        and session.active_development_phase.status == DevelopmentPhaseStatus.OPEN
    ):
        blockers.append("active_development_phase")
    if (
        session.combat_context is not None
        and session.combat_context.status == CombatStatus.ACTIVE
    ):
        blockers.append("active_combat")
    if session.chase_context is not None and session.chase_context.status in {
        ChaseStatus.SETUP,
        ChaseStatus.ACTIVE,
        ChaseStatus.AWAITING_KEEPER_RESOLUTION,
    }:
        blockers.append("active_chase")
    if any(
        draft.review_status == ReviewStatus.PENDING
        for draft in session.draft_actions
    ):
        blockers.append("pending_draft")
    if inspect_player_turn(session).source_actions:
        blockers.append("unresolved_player_turn")
    if pending_san_check_prompts(session.authoritative_actions):
        blockers.append("pending_san_check")
    if pending_combined_skill_check_prompts(session.authoritative_actions):
        blockers.append("pending_combined_skill_check")
    if pending_opposed_check_prompts(session.authoritative_actions):
        blockers.append("pending_opposed_check")
    if has_open_push_check_workflow(session.authoritative_actions):
        blockers.append("open_push_check")
    if pending_clue_share_requests(session.authoritative_actions):
        blockers.append("pending_clue_share_request")
    if any(share.decision == "pending" for record in session.npc_conversations for share in record.shares):
        blockers.append("pending_npc_conversation_share")
    if scenario_resolution_blocking_prompts(session):
        blockers.append("active_keeper_prompt")
    return tuple(blockers)
