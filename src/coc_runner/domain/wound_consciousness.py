from __future__ import annotations

from pydantic import ConfigDict, Field

from coc_runner.domain.check_difficulty import meets_difficulty
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.models import (
    KeeperLiveControlRequest, KeeperPromptStatus, QueuedKPPrompt, SessionState, SessionStatus,
)


WOUND_CONSCIOUSNESS_RECEIPT = 'keeper_wound_consciousness'
RULE_REFERENCE = 'COC7th核心规则书v1.2.1 PDF p102–103（重伤意识检定）；房规 8.3'


class KeeperWoundConsciousnessRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1)
    prompt_id: str = Field(min_length=1, max_length=120)
    check_confirmed: bool


def validate_consciousness_check(session: SessionState, actor_id: str, prompt_id: str) -> QueuedKPPrompt:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError('只能在进行中或暂停的会话处理重伤意识检定。')
    prompts = [p for p in session.progress_state.queued_kp_prompts if p.prompt_id == prompt_id]
    if len(prompts) != 1:
        raise ValueError('未找到唯一的伤势待办，请刷新并核对。')
    prompt = prompts[0]
    if (prompt.category != 'combat_follow_up' or prompt.combat_actor_id != actor_id
            or prompt.wound_consciousness_pending is not True
            or prompt.status not in {KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED}):
        raise ValueError('这条待办不是该调查员尚待处理的重伤意识检定；没有重新掷骰。')
    state = session.character_states.get(actor_id)
    if (state is None or not state.heavy_wound_active or state.current_hit_points <= 0
            or state.is_unconscious or state.is_dying or state.death_confirmed or state.rescue_window_open):
        raise ValueError('当前伤势不适用保持清醒检定，请由 Keeper 检查伤势或使用抢救流程。')
    if any(s.pending_damage_context is not None for s in session.character_states.values()):
        raise ValueError('请先结算待处理伤害，再核对本次重伤意识。')
    return prompt


def consciousness_after_check(outcome: RollOutcome) -> bool:
    """Return unconsciousness only; this check never heals or causes death."""
    return not meets_difficulty(outcome, 'regular')
