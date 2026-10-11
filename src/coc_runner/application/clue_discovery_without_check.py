from __future__ import annotations

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.combined_skill_check_workflow import (
    pending_combined_skill_check_prompts,
)
from coc_runner.application.opposed_check_workflow import pending_opposed_check_prompts
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.domain.clue_discovery import no_check_discovery_block_reason
from coc_runner.domain.models import AuthoritativeAction, SessionState


def clue_discovery_without_check_block_reason(
    session: SessionState, source: AuthoritativeAction,
) -> str | None:
    batch = inspect_player_turn(session)
    if source.action_id not in batch.source_action_ids:
        return "这条声明已裁定或撤回；请刷新页面。"
    if session.active_development_phase is not None:
        return "请先结束幕间成长，再裁定调查行动。"
    check_requested = (
        any(
            prompt.structured_action.get("source_player_action_id") == source.action_id
            for prompt in pending_check_prompts(session)
        )
        or bool(pending_combined_skill_check_prompts(
            session.authoritative_actions, target_actor_id=source.actor_id,
        ))
        or bool(pending_opposed_check_prompts(
            session.authoritative_actions, target_actor_id=source.actor_id,
        ))
        or bool(pending_san_check_prompts(
            session.authoritative_actions, target_actor_id=source.actor_id,
        ))
    )
    return no_check_discovery_block_reason(
        has_rule_evidence=source.action_id in batch.rule_check_source_ids,
        check_requested=check_requested,
        under_review=source.action_id in batch.pending_draft_source_ids,
    )
