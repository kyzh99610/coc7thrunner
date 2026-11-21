from __future__ import annotations

from contextlib import nullcontext
from threading import Lock
from typing import Any, Callable, ContextManager
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from coc_runner.application.local_llm_service import LocalLLMAssistantRequest, LocalLLMService
from coc_runner.application.keeper_turn_memory import (
    build_turn_clue_memory, build_turn_clue_reference_memory, build_turn_conversation_memory,
    build_turn_archived_clue_reference_memory,
)
from coc_runner.application.player_turn_resolution import PlayerTurnBatch, inspect_player_turn
from coc_runner.application.push_check_workflow import has_open_push_check_workflow
from coc_runner.application.session_service import SessionService
from coc_runner.application.source_check_workflow import require_source_checks_finished
from coc_runner.domain.check_difficulty import CheckDifficulty, difficulty_label
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    ActionEffects, AuthoritativeAction, AuthoritativeActionSource, KPDraftRequest,
    PlayerActionResponse, SessionState, SessionStatus, ViewerRole, VisibilityScope,
)
from coc_runner.domain.secrets import (
    is_visible_to_viewer, project_current_scene_for_viewer,
)


class _SelectedTurnDraftRequest(BaseModel):
    operator_id: str = Field(min_length=1, max_length=80)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(strict=True, ge=1, le=2**53 - 1)


class KeeperTurnDraftRequest(_SelectedTurnDraftRequest):
    authorize_local_generation: bool = Field(default=False, strict=True)


class KeeperOfflineTurnDraftRequest(_SelectedTurnDraftRequest):
    prepare_confirmed: bool = Field(default=False, strict=True)


class LocalTurnDraftUnavailable(ValueError):
    pass


def _select_turn(
    session: SessionState, request: _SelectedTurnDraftRequest,
) -> tuple[AuthoritativeAction, PlayerTurnBatch, VisibilityScope, list[str], list[str]]:
    if request.operator_id != session.keeper_id:
        raise PermissionError("只有本团主持人可以准备行动草稿。")
    if session.state_version != request.expected_state_version:
        raise ConflictError("桌面已变化；请刷新核对后重新选择声明，没有调用模型。")
    if session.status != SessionStatus.ACTIVE:
        raise ConflictError("只有进行中的会话可以准备行动草稿。")
    if session.combat_context and session.combat_context.status.value == "active":
        raise ConflictError("战斗中请使用专用行动与规则流程，不用叙事草稿代替结算。")
    if session.chase_context and session.chase_context.status.value in {"setup", "active", "awaiting_keeper_resolution"}:
        raise ConflictError("追逐尚未结束，请先处理专用流程。")
    batch = inspect_player_turn(session)
    source = next((action for action in batch.source_actions if action.action_id == request.source_player_action_id), None)
    if source is None:
        raise ConflictError("所选声明已处理或不属于当前待办。")
    if source.action_id in batch.pending_draft_source_ids:
        raise ConflictError("这条声明已有待审草稿，请先审查或退回。")
    require_source_checks_finished(session, [source.action_id])
    if has_open_push_check_workflow(session.authoritative_actions):
        raise ConflictError("推动检定尚有待确认结果，不能提前收束声明。")
    scope = source.visibility_scope
    actors = [participant.actor_id for participant in session.participants]
    visible_to = [] if scope == VisibilityScope.PUBLIC else [actor for actor in actors if actor in {source.actor_id, *source.visible_to}]
    audience = actors if scope == VisibilityScope.PUBLIC else visible_to
    if scope not in {VisibilityScope.PUBLIC, VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET} or not audience:
        raise ValueError("声明可见范围无法安全确定。")
    return source, batch, scope, visible_to, audience


def _prepare_context(
    session: SessionState, request: KeeperTurnDraftRequest,
) -> tuple[dict[str, Any], VisibilityScope, list[str]]:
    if not request.authorize_local_generation:
        raise ValueError("请明确确认本次单次本地模型请求。")
    source, batch, scope, visible_to, audience = _select_turn(session, request)
    location = project_current_scene_for_viewer(
        session, viewer_id=source.actor_id, viewer_role=ViewerRole.INVESTIGATOR,
    )
    shared_location = all(investigator_scene(session, actor).scene_id == location.scene_id for actor in audience)
    recent = [action.text[:1200] for action in session.authoritative_actions
              if action.source_type in {AuthoritativeActionSource.MANUAL_OPERATOR, AuthoritativeActionSource.REVIEWED_DRAFT}
              and action.invalidated_by_rollback_version is None
              and all(is_visible_to_viewer(visibility_scope=action.visibility_scope, visible_to=action.visible_to,
                                          viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR) for actor in audience)]
    checks = [receipt.structured_action for receipt in batch.rule_check_receipts
              if receipt.structured_action.get("source_player_action_id") == source.action_id]
    rule_results = [{key: payload.get(key) for key in (
        "check_label", "target_value", "difficulty", "success", "effective_roll_total", "effective_outcome",
    )} | {"roll_total": (payload.get("roll") or {}).get("total"),
         "outcome": (payload.get("roll") or {}).get("outcome")} for payload in checks]
    names = {participant.actor_id: participant.display_name for participant in session.participants}
    return {
        "source_action": {"actor": names[source.actor_id], "text": source.text[:4000],
                          **build_turn_clue_reference_memory(source),
                          **build_turn_archived_clue_reference_memory(source)},
        "scene": {"title": location.title} if shared_location else None,
        "known_clues": build_turn_clue_memory(session, source, audience),
        "final_rule_results": rule_results,
        "known_npc_conversations": build_turn_conversation_memory(session, source, audience),
        "recent_approved_results": recent[-6:],
        "result_audience": [names[actor] for actor in audience],
        "effects_allowed": False,
    }, scope, visible_to


_ROLL_LABELS = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
                "regular_success": "普通成功", "success": "普通成功", "failure": "失败", "fumble": "大失败"}


def _offline_narration(
    session: SessionState, source: AuthoritativeAction, batch: PlayerTurnBatch, audience: list[str],
) -> str:
    name = next(person.display_name for person in session.participants if person.actor_id == source.actor_id)
    declaration = " ".join(source.text.split())
    excerpt = declaration if len(declaration) <= 300 else declaration[:300] + "…"
    lines = [f"{name}的行动声明：{excerpt}"]
    for receipt in batch.rule_check_receipts:
        payload = receipt.structured_action
        if payload.get("source_player_action_id") != source.action_id or not all(
            is_visible_to_viewer(visibility_scope=receipt.visibility_scope, visible_to=receipt.visible_to,
                                 viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR) for actor in audience
        ):
            continue
        roll = payload.get("roll") or {}
        outcome = _ROLL_LABELS.get(str(payload.get("effective_outcome") or roll.get("outcome") or ""))
        total = payload.get("effective_roll_total") or roll.get("total")
        target = payload.get("target_value")
        if outcome and type(total) is int and type(target) is int:
            label = " ".join(str(payload.get("check_label") or "检定").split())[:80]
            required = payload.get("required_target")
            difficulty = payload.get("difficulty")
            success = payload.get("success")
            requirement = ""
            if type(required) is int and difficulty in tuple(CheckDifficulty) and type(success) is bool:
                result = "达到要求" if success else "未达到要求"
                requirement = f"；要求{difficulty_label(difficulty)} ≤ {required}，{result}"
            lines.append(f"{label}：{total}/{target}，{outcome}{requirement}。")
    return "\n".join(lines)[:1200]


class KeeperTurnDraftService:
    def __init__(self, sessions: SessionService) -> None:
        self.sessions = sessions
        self._lock = Lock()
        self._inflight: set[str] = set()

    def prepare_offline(self, session_id: str, request: KeeperOfflineTurnDraftRequest) -> PlayerActionResponse:
        if not request.prepare_confirmed:
            raise ValueError("请明确确认整理为离线待审草稿。")
        session = self.sessions.repository.get(session_id)
        if session is None:
            raise LookupError("没有找到该会话。")
        source, batch, scope, visible_to, audience = _select_turn(session, request)
        return self.sessions.submit_kp_draft(session_id, KPDraftRequest(
            expected_state_version=request.expected_state_version,
            draft_text=_offline_narration(session, source, batch, audience), effects=ActionEffects(),
            visibility_scope=scope, visible_to=visible_to,
            structured_action={"type": "keeper_narration", "source_player_action_ids": [source.action_id],
                               "resolves_player_actions": True, "offline_turn_draft": True,
                               "keeper_review_required": True, "output_auto_approved": False},
            rationale_summary="离线稿只整理所选声明和接收人共同可见的检定结果。请补写实际后果，或退回继续处理。"
                              "不会发放线索、恢复数值、移动人物或改变可见人。",
            language_preference=session.language_preference,
        ))

    def prepare(
        self, session_id: str, request: KeeperTurnDraftRequest, llm: LocalLLMService,
        *, still_current: Callable[[], bool] | None = None,
        commit_guard: ContextManager[None] | None = None,
    ) -> PlayerActionResponse:
        with self._lock:
            if session_id in self._inflight:
                raise ConflictError("本团已有一次草稿请求进行中；没有重复调用模型。")
            self._inflight.add(session_id)
        try:
            session = self.sessions.repository.get(session_id)
            if session is None:
                raise LookupError("没有找到该会话。")
            context, scope, visible_to = _prepare_context(session, request)
            if still_current is not None and not still_current():
                raise ConflictError("本地模型设置已变化；请重新核对后再请求。")
            provider = getattr(llm, "provider", None)
            endpoint = urlsplit(str(getattr(provider, "base_url", "")))
            if (endpoint.scheme not in {"http", "https"} or endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}
                    or endpoint.username or endpoint.password or endpoint.fragment):
                raise LocalTurnDraftUnavailable("请配置已运行的 localhost 模型服务；不会调用外部 provider，也不会自动启动模型。")
            result = llm.generate_assistant(LocalLLMAssistantRequest(
                workspace_key="keeper_player_turn_draft", task_key="respond_to_selected_action",
                task_label="回应所选调查员声明的待审叙事", context=context,
                language_preference=session.language_preference,
            ))
            text = result.assistant.draft_text if result.status == "success" and result.assistant else None
            if not text or not text.strip() or len(text) > 1200:
                raise LocalTurnDraftUnavailable("本地模型未返回可用的短草稿。没有重试或改写桌面；可继续人工裁定。")
            # Persist only validated narrative, not the provider envelope or rendered prompt.
            with commit_guard if commit_guard is not None else nullcontext():
                if still_current is not None and not still_current():
                    raise ConflictError("等待期间本地模型已停用或切换，旧请求结果已丢弃，没有写入草稿。")
                return self.sessions.submit_kp_draft(session_id, KPDraftRequest(
                    expected_state_version=request.expected_state_version,
                    draft_text=text.strip(), effects=ActionEffects(), visibility_scope=scope, visible_to=visible_to,
                    structured_action={"type": "keeper_narration", "source_player_action_ids": [request.source_player_action_id],
                                       "resolves_player_actions": True, "local_turn_draft": True,
                                       "keeper_review_required": True, "output_auto_approved": False},
                    rationale_summary="本地模型单次叙事草稿；原声明接收范围固定，确定性回执不变。没有线索、数值、时钟或场景效果；请编辑、批准或退回。",
                    language_preference=session.language_preference,
                ))
        finally:
            with self._lock:
                self._inflight.discard(session_id)
