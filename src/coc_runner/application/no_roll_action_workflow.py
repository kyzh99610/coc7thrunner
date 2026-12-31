from __future__ import annotations

from typing import Any

from coc_runner.application.check_prompt_workflow import (
    pending_check_prompts, require_no_unresolved_chase_task, unresolved_combat_check_sources,
)
from coc_runner.application.combined_skill_check_workflow import pending_combined_skill_check_prompts
from coc_runner.application.opposed_check_workflow import pending_opposed_check_prompts
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.chase_investigation import chase_action_point_pool
from coc_runner.domain.chase_time_action import (
    NO_ROLL_CHASE_TASK, KeeperChaseNoRollActionRequest, plan_no_roll_chase_action,
)
from coc_runner.domain.combat_time_action import (
    NO_ROLL_COMBAT_TASK, KeeperCombatNoRollActionRequest, plan_no_roll_combat_action,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState


NoRollActionRequest = KeeperChaseNoRollActionRequest | KeeperCombatNoRollActionRequest


def consume_no_roll_action(session: SessionState, request: NoRollActionRequest) -> dict[str, Any]:
    """Modify only the loaded state; the caller saves it atomically with the outcome."""
    if len(request.source_player_action_ids) != 1:
        raise ValueError("无骰操作要关联一条待处理的玩家行动。")
    batch = inspect_player_turn(session)
    source = next((a for a in batch.source_actions if a.action_id == request.source_player_action_ids[0]), None)
    if source is None:
        raise ConflictError("这条行动已经处理过了，请重新选。")
    if source.action_id in {*batch.pending_draft_source_ids, *batch.rule_check_source_ids}:
        raise ConflictError("这条行动已经有草稿或检定了，请先处理。")
    if (any(p.structured_action.get("source_player_action_id") == source.action_id for p in pending_check_prompts(session))
            or pending_combined_skill_check_prompts(session.authoritative_actions, target_actor_id=source.actor_id)
            or pending_opposed_check_prompts(session.authoritative_actions, target_actor_id=source.actor_id)):
        raise ConflictError("这位调查员还有要掷的检定，先处理或取消。")
    if isinstance(request, KeeperChaseNoRollActionRequest):
        require_no_unresolved_chase_task(session)
        chase_slot = plan_no_roll_chase_action(session, actor_id=source.actor_id,
            chase_id=request.chase_id, cost=request.chase_action_point_cost)
        assert session.chase_context is not None
        chase_action_point_pool(session.chase_context, source.actor_id).movement_actions_remaining = chase_slot["action_points_after"]
        return {NO_ROLL_CHASE_TASK: True, "chase_action_context": chase_slot, "chase_action_consumed": True}
    if unresolved_combat_check_sources(session):
        raise ConflictError("战斗里还有行动没有结果，先处理它。")
    combat_slot = plan_no_roll_combat_action(session, actor_id=source.actor_id, request=request)
    assert session.combat_context is not None
    session.combat_context.current_turn_action_recorded = True
    return {NO_ROLL_COMBAT_TASK: True, "combat_action_context": combat_slot, "combat_action_consumed": True}
