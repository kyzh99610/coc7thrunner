from __future__ import annotations

from collections.abc import Iterable, Mapping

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
from coc_runner.application.push_check_workflow import pending_push_check_authorizations, pending_push_check_requests
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.models import (
    ActionEffects,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
    DevelopmentPhaseStatus,
    KeeperPromptStatus,
    ReviewStatus,
    QueuedKPPrompt,
    SessionState,
    SessionStatus,
    VisibilityScope,
)


_BLOCKER_LABELS = {
    "session_not_active_or_paused": "还没开局",
    "source_session_not_completed": "这一场还没有结束",
    "scenario_resolution_missing": "这一场还没有选结局",
    "active_development_phase": "幕间成长还没结束",
    "active_combat": "战斗还没结束",
    "active_chase": "追逐还没结束",
    "pending_draft": "还有草稿没审",
    "unresolved_player_turn": "还有玩家行动没给结果",
    "pending_san_check": "还有理智检定没掷",
    "pending_combined_skill_check": "还有组合检定没掷",
    "pending_opposed_check": "还有对抗检定没掷",
    "open_push_check": "还有孤注一掷没处理完",
    "pending_clue_share_request": "还有线索分享没回复",
    "pending_npc_conversation_share": "还有玩家想转告的话没处理",
    "active_keeper_prompt": "还有待办没处理",
    "active_san_aftermath": "还有理智后续没结束",
    "human_investigator_count_invalid": "要有 1–4 名调查员",
    "character_state_missing": "人物状态缺失",
    "investigator_death_confirmed": "已经死亡，只能退场",
    "unresolved_wound_state": "还在昏迷或濒死",
    "pending_damage": "还有伤害没算",
    "character_import_review_pending": "导入的人物卡还没看",
    "unresolved_skill_development": "还有技能没做成长检定",
    "active_san_aftermath_condition": "理智后续还没结束",
    "investigator_san_zero": "理智归零，只能退场",
    "investigator_permanent_insanity": "永久疯狂，只能退场",
}


def blocker_label(code: str, names: Mapping[str, str] | None = None) -> str:
    """What still has to be settled, in words the Keeper can act on."""
    blocker, _, actor_id = code.partition(":")
    label = _BLOCKER_LABELS[blocker]
    return f"{(names or {}).get(actor_id, '一名调查员')}：{label}" if actor_id else label


def blocked_message(codes: Iterable[str], names: Mapping[str, str] | None = None) -> str:
    return "先处理完再继续：" + "；".join(blocker_label(code, names) for code in codes) + "。"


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
    *,
    local_check_scene_id: str | None = None,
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
    blockers.extend(_blocking_check_workflows(session, local_check_scene_id))
    if pending_clue_share_requests(session.authoritative_actions):
        blockers.append("pending_clue_share_request")
    if any(share.decision == "pending" for record in session.npc_conversations for share in record.shares):
        blockers.append("pending_npc_conversation_share")
    if scenario_resolution_blocking_prompts(session):
        blockers.append("active_keeper_prompt")
    return tuple(blockers)


def _blocking_check_workflows(session: SessionState, local_scene_id: str | None) -> list[str]:
    actions = session.authoritative_actions
    pending = (
        ("pending_san_check", pending_san_check_prompts(actions)),
        ("pending_combined_skill_check", pending_combined_skill_check_prompts(actions)),
        ("pending_opposed_check", pending_opposed_check_prompts(actions)),
        ("open_push_check", (*pending_push_check_requests(actions), *pending_push_check_authorizations(actions))),
    )
    if local_scene_id is None:
        return [code for code, workflows in pending if workflows]

    scene_ids = {scene.scene_id for scene in session.scenario.scenes}
    located_elsewhere = {
        person.actor_id for person in session.participants
        if (scene := session.investigator_scenes.get(person.actor_id)) is not None
        and scene.scene_id in scene_ids and scene.scene_id != local_scene_id
    }
    by_id = {action.action_id: action for action in actions}

    def private_elsewhere(action: AuthoritativeAction) -> bool:
        target = action.structured_action.get("target_actor_id")
        if (not isinstance(target, str) or target not in located_elsewhere
                or action.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or action.visible_to != [target]
                or action.invalidated_by_rollback_version is not None or action.effects != ActionEffects()
                or action.applied_effects or action.applied_beat_transitions):
            return False
        keeper_record = (action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
                         and action.actor_type == ActorType.KEEPER and action.actor_id == session.keeper_id)
        player_record = (action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
                         and action.actor_type == ActorType.INVESTIGATOR and action.actor_id == target)
        if not (keeper_record or player_record):
            return False
        # A private check is independent only if every recorded dependency belongs to that investigator.
        for field in ("source_player_action_id", "rule_check_receipt_action_id", "push_request_action_id"):
            link = action.structured_action.get(field)
            if link is not None and (not isinstance(link, str) or (parent := by_id.get(link)) is None
                                     or parent.actor_id != target or parent.invalidated_by_rollback_version is not None):
                return False
        return True

    return [code for code, workflows in pending if any(not private_elsewhere(action) for action in workflows)]
