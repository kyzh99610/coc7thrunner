from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from typing import Literal

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_activity import active_defense_block_reason
from coc_runner.domain.models import KeeperLiveControlRequest, SessionEvent, SessionState, SessionStatus


NPC_CANCELLATION_RECEIPT = 'keeper_pending_npc_attack_cancellation'
NPC_DECLARATIONS = {
    'melee': ('pending_npc_attack', 'keeper_npc_attack_declaration'),
    'firearm': ('pending_npc_attack', 'keeper_npc_attack_declaration'),
    'sweep': ('pending_npc_attack', 'keeper_npc_automatic_fire_sweep_declaration'),
    'maneuver': ('pending_npc_fighting_maneuver', 'keeper_npc_fighting_maneuver_declaration'),
}


class NpcAttackBinding(BaseModel):
    model_config = ConfigDict(extra='forbid')
    context_id: str = Field(min_length=1, max_length=120)
    attack_kind: Literal['melee', 'firearm', 'sweep', 'maneuver']
    npc_id: str = Field(min_length=1, max_length=120)
    target_actor_ids: list[str] = Field(min_length=1, max_length=4)
    round_number: int = Field(ge=1, strict=True)
    declared_at: AwareDatetime


class KeeperNpcAttackCancelRequest(NpcAttackBinding, KeeperLiveControlRequest):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expected_state_version: int = Field(ge=1)
    cancel_confirmed: bool
    reason: str = Field(min_length=5, max_length=300)


def npc_attack_cancellation_choices(session: SessionState) -> list[dict[str, object]]:
    combat = session.combat_context
    if combat is None or combat.status != 'active':
        return []
    choices: list[dict[str, object]] = []
    for field in ('pending_npc_attack', 'pending_npc_fighting_maneuver'):
        pending = getattr(combat, field)
        if (pending is None or pending.round_number != combat.round_number
                or combat.current_actor_id != pending.npc_id):
            continue
        targets = getattr(pending, 'sweep_targets', [])
        target_ids = [t.target_actor_id for t in targets] if targets else [pending.target_actor_id]
        kind = ('maneuver' if field == 'pending_npc_fighting_maneuver' else
                'sweep' if targets else 'firearm' if pending.attack_mode == 'firearm' else 'melee')
        if pending.created_at.utcoffset() is None:
            choices.append({'binding': None, 'npc_name': pending.npc_display_name,
                'availability_error': '原声明时间缺少时区，无法唯一核对；请先检查存档。没有猜测性撤回，也未修改原记录。'})
            continue
        binding = NpcAttackBinding(context_id=combat.started_at.isoformat(), attack_kind=kind,
            npc_id=pending.npc_id, target_actor_ids=target_ids,
            round_number=pending.round_number, declared_at=pending.created_at)
        choices.append({
            'binding': binding.model_dump(mode='json'), 'npc_name': pending.npc_display_name,
            'target_names': [t.target_display_name for t in targets] if targets else [pending.target_display_name],
            'blocked_reasons': [reason for actor in target_ids
                                if (reason := active_defense_block_reason(session, actor))],
            'recorded_response_count': sum(t.response_mode is not None for t in targets),
        })
    return choices


def validate_npc_attack_cancellation(
    session: SessionState, request: KeeperNpcAttackCancelRequest,
) -> tuple[str, SessionEvent]:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not request.cancel_confirmed:
        raise ValueError('请明确确认撤回进行中或暂停会话内尚未结算的 NPC 攻击。')
    binding = NpcAttackBinding.model_validate(request.model_dump(include=set(NpcAttackBinding.model_fields)))
    if sum(c['binding'] == binding.model_dump(mode='json') for c in npc_attack_cancellation_choices(session)) != 1:
        raise ConflictError('NPC 攻击声明或轮次已经变化；没有撤回其他声明。')
    combat = session.combat_context
    assert combat is not None
    if (combat.pending_investigator_npc_melee_attack or combat.pending_investigator_npc_fighting_maneuver
            or (combat.pending_npc_attack is not None and combat.pending_npc_fighting_maneuver is not None)):
        raise ConflictError('当前存在冲突的待执行声明，请先核对存档；没有猜测性撤回。')
    if any(s.pending_damage_context is not None for s in session.character_states.values()):
        raise ConflictError('请先结算已经产生的待处理伤害；本入口不能撤销旧伤害。')
    field, source_type = NPC_DECLARATIONS[request.attack_kind]
    pending = getattr(combat, field)
    sources = [event for event in session.timeline
        if event.actor_id == pending.declared_by_operator_id and event.created_at == request.declared_at
        and event.structured_payload.get('control_type') == source_type
        and event.structured_payload.get('npc_id') == request.npc_id
        and event.structured_payload.get('round_number') == request.round_number
        and (event.structured_payload.get('target_actor_ids') if request.attack_kind == 'sweep'
             else [event.structured_payload.get('target_actor_id')]) == request.target_actor_ids]
    if len(sources) != 1:
        raise ConflictError('无法唯一核对原始 NPC 声明；没有猜测性撤回。')
    return field, sources[0]
