from __future__ import annotations

from datetime import datetime, timezone

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.combined_skill_check_workflow import pending_combined_skill_check_prompts
from coc_runner.application.opposed_check_workflow import pending_opposed_check_prompts
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.domain.models import AuthoritativeAction, SessionState
from coc_runner.domain.player_declaration import declaration_withdrawal_block_reason
from coc_runner.domain.environmental_damage import environmental_damage_source_ids


def withdrawal_block_reason(
    session: SessionState, source: AuthoritativeAction, *, current_time: datetime | None = None,
) -> str | None:
    if source.action_id in environmental_damage_source_ids(session):
        return "这条声明已有 Keeper 确认的环境伤害后果，不能撤回后改口；请由 Keeper 继续裁定。"
    batch = inspect_player_turn(session)
    check_requested = (
        any(prompt.structured_action.get("source_player_action_id") == source.action_id
            for prompt in pending_check_prompts(session))
        or bool(pending_combined_skill_check_prompts(session.authoritative_actions, target_actor_id=source.actor_id))
        or bool(pending_opposed_check_prompts(session.authoritative_actions, target_actor_id=source.actor_id))
        or bool(pending_san_check_prompts(session.authoritative_actions, target_actor_id=source.actor_id))
    )
    return declaration_withdrawal_block_reason(
        session, source, pending_action_ids=batch.source_action_ids,
        has_rule_evidence=source.action_id in batch.rule_check_source_ids,
        under_review=source.action_id in batch.pending_draft_source_ids,
        check_requested=check_requested,
        current_time=current_time if current_time is not None else datetime.now(timezone.utc),
    )
