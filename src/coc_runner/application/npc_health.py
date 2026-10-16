from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, KeeperNpcHealthRequest, SessionEvent, SessionStatus, VisibilityScope,
)
from coc_runner.domain.npc_health import (
    KIND_LABELS, NPC_HEALTH_RULING, RULE_REFERENCE, NpcHealthRulingRecord, plan_npc_health_ruling,
)
from coc_runner.domain.errors import ConflictError

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_keeper_npc_health(
    service: SessionService, session_id: str, npc_id: str, request: KeeperNpcHealthRequest,
) -> SessionEvent:
    loaded, language, _ = service._load_keeper_live_control_context(session_id, request)
    version = service._resolve_mutation_expected_version(loaded, request.expected_state_version, language=language)
    # Loading repairs some legacy projections; only the saved state is evidence for this ruling.
    session = service.repository.get(session_id)
    if session is None or session.state_version != version:
        raise ConflictError("人物状态已变化，请刷新后重新核对。")
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("只能在进行中或已暂停的会话里裁定 NPC 生命值。")
    if (session.combat_context and session.combat_context.status == "active"
            or session.chase_context and session.chase_context.status in {"setup", "active", "awaiting_keeper_resolution"}):
        raise ValueError("请先结算并结束战斗或追逐，再记录战后伤势、治疗或休养裁定。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("仍有待结算的伤害，请先处理，不能跨过未确定的后果。")
    npc = next((npc for npc in session.scenario.npcs if npc.npc_id == npc_id), None)
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if npc is None or npc.combat_profile is None or runtime is None:
        raise ValueError("NPC 缺少原始战斗资料或生命值记录，不能猜测初始生命值。")
    if runtime.npc_id != npc_id:
        raise ValueError("NPC 身份与伤势记录不一致，不能修改其他人物的生命值。")
    plan = plan_npc_health_ruling(runtime, maximum=npc.combat_profile.max_hit_points,
        hit_points=request.hit_points, kind=request.kind, ruling_confirmed=request.ruling_confirmed,
        survival_confirmed=request.survival_confirmed)
    now = datetime.now(timezone.utc)
    record = NpcHealthRulingRecord(
        npc_id=npc_id, npc_name=npc.name, operator_id=request.operator_id, kind=request.kind,
        hp_before=plan.hp_before, hp_after=plan.runtime.current_hit_points,
        max_hit_points=plan.runtime.max_hit_points, status_before=plan.status_before,
        status_after=plan.runtime.combat_status, reason=request.reason,
        survival_confirmed=request.survival_confirmed, recorded_at=now,
    )
    session.canonical_state.npc_runtime[npc_id] = plan.runtime
    event = SessionEvent(
        event_type=EventType.MANUAL_ACTION, actor_id=request.operator_id, actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY, visible_to=[], is_authoritative=True,
        text=f"{npc.name} · {KIND_LABELS[request.kind]}：生命值 {record.hp_before} → {record.hp_after}。{record.reason}",
        structured_payload={"control_type": NPC_HEALTH_RULING, "npc_id": npc_id,
            "record": record.model_dump(mode="json"), "rules_reference": RULE_REFERENCE},
        language_preference=language, created_at=now,
    )
    session.timeline.append(event)
    service._append_audit_log(session, action=AuditActionType.KEEPER_LIVE_CONTROL,
        actor_id=request.operator_id, subject_id=npc_id, current_time=now,
        details={"control_type": NPC_HEALTH_RULING, "record_id": record.record_id,
            "hp_before": record.hp_before, "hp_after": record.hp_after})
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason=NPC_HEALTH_RULING, language=language)
    return event
