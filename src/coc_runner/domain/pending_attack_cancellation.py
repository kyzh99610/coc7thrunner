from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.models import KeeperLiveControlRequest, SessionState, SessionStatus


CANCELLATION_RECEIPT = 'keeper_pending_attack_cancellation'
PENDING_ATTACK_FIELDS = {
    ('combat', 'melee'): ('pending_investigator_npc_melee_attack', 'investigator_npc_melee_attack_declaration'),
    ('combat', 'maneuver'): ('pending_investigator_npc_fighting_maneuver', 'investigator_npc_fighting_maneuver_declaration'),
    ('chase', 'melee'): ('pending_investigator_npc_melee_attack', 'investigator_chase_npc_melee_attack_declaration'),
    ('chase', 'firearm'): ('pending_investigator_npc_firearm_attack', 'investigator_chase_npc_firearm_attack_declaration'),
}


class PendingAttackBinding(BaseModel):
    model_config = ConfigDict(extra='forbid')
    context_kind: Literal['combat', 'chase']
    attack_kind: Literal['melee', 'maneuver', 'firearm']
    context_id: str = Field(min_length=1, max_length=120)
    actor_id: str = Field(min_length=1, max_length=80)
    target_npc_id: str = Field(min_length=1, max_length=120)
    round_number: int = Field(ge=1, strict=True)
    declared_at: AwareDatetime


class KeeperPendingAttackCancelRequest(PendingAttackBinding, KeeperLiveControlRequest):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expected_state_version: int = Field(ge=1)
    cancel_confirmed: bool
    reason: str = Field(min_length=5, max_length=300)


def pending_attack_choices(session: SessionState) -> list[dict[str, object]]:
    choices: list[dict[str, object]] = []
    for (context_kind, attack_kind), (field, _) in PENDING_ATTACK_FIELDS.items():
        context = session.combat_context if context_kind == 'combat' else session.chase_context
        statuses = {'active'} if context_kind == 'combat' else {'active', 'awaiting_keeper_resolution'}
        if context is None or context.status not in statuses:
            continue
        pending = getattr(context, field)
        if pending is None or pending.round_number != context.round_number:
            continue
        identity = context.started_at.isoformat() if context_kind == 'combat' else context.chase_id
        binding = PendingAttackBinding(context_kind=context_kind, attack_kind=attack_kind,
            context_id=identity, actor_id=pending.actor_id, target_npc_id=pending.target_npc_id,
            round_number=pending.round_number, declared_at=pending.created_at)
        choices.append({'binding': binding.model_dump(mode='json'), 'actor_name': pending.actor_display_name,
                        'target_name': pending.target_npc_display_name,
                        'blocked_reason': active_action_block_reason(session, pending.actor_id)})
    return choices


def validate_pending_attack_cancellation(session: SessionState, request: KeeperPendingAttackCancelRequest) -> str:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not request.cancel_confirmed:
        raise ValueError('请在进行中或暂停的会话明确确认撤回未掷骰声明。')
    binding = PendingAttackBinding.model_validate(request.model_dump(include=set(PendingAttackBinding.model_fields)))
    matches = [choice for choice in pending_attack_choices(session) if choice['binding'] == binding.model_dump(mode='json')]
    if len(matches) != 1:
        raise ConflictError('攻击声明或冲突轮次已经变化；没有撤回其他声明。')
    if any(s.pending_damage_context is not None for s in session.character_states.values()):
        raise ConflictError('请先结算已经产生的待处理伤害；撤回入口不撤销旧骰点或伤害。')
    field, source_type = PENDING_ATTACK_FIELDS[(request.context_kind, request.attack_kind)]
    sources = [e for e in session.timeline if e.actor_id == request.actor_id and e.created_at == request.declared_at
               and e.structured_payload.get('control_type') == source_type
               and e.structured_payload.get('target_npc_id') == request.target_npc_id]
    if len(sources) != 1:
        raise ConflictError('无法唯一核对原始未掷骰声明，请先检查存档；没有猜测性撤回。')
    return field
