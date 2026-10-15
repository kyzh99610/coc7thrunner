from __future__ import annotations

from collections.abc import Iterable

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.combined_skill_check_workflow import pending_combined_skill_check_prompts
from coc_runner.application.opposed_check_workflow import pending_opposed_check_prompts
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState


def pending_check_source_ids(session: SessionState) -> frozenset[str]:
    prompts = (
        *pending_check_prompts(session),
        *pending_combined_skill_check_prompts(session.authoritative_actions),
        *pending_opposed_check_prompts(session.authoritative_actions),
    )
    return frozenset(
        str(source_id)
        for prompt in prompts
        if (source_id := prompt.structured_action.get("source_player_action_id"))
    )


def require_source_checks_finished(session: SessionState, source_ids: Iterable[str]) -> None:
    selected = frozenset(source_ids)
    if selected and selected.intersection(pending_check_source_ids(session)):
        raise ConflictError(
            "所选行动仍有待执行检定；请先由调查员执行，或由 Keeper 明确取消未掷骰请求，再准备草稿或裁定结果。"
        )
