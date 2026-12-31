from __future__ import annotations

from contextlib import nullcontext
from threading import Lock
from typing import Any, Callable, ContextManager

from pydantic import BaseModel, Field

from coc_runner.application.local_llm_service import (
    LocalLLMAssistantPayload, LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable, NpcReplyPayload,
    require_this_computer,
)
from coc_runner.application.npc_voice import as_narration, npc_context, slips, voices_here
from coc_runner.application.keeper_turn_memory import (
    build_turn_clue_memory, build_turn_clue_reference_memory, build_turn_conversation_memory,
    build_turn_archived_clue_reference_memory,
)
from coc_runner.application.player_turn_resolution import (
    PlayerTurnBatch, extract_source_player_action_ids, inspect_player_turn,
)
from coc_runner.application.push_check_workflow import has_open_push_check_workflow
from coc_runner.application.session_service import SessionService
from coc_runner.application.source_check_workflow import require_source_checks_finished
from coc_runner.domain.check_difficulty import CheckDifficulty, difficulty_label
from coc_runner.domain.draft_review_context import draft_context_version_drift
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    ActionEffects, ActorType, AuthoritativeAction, AuthoritativeActionSource, KPDraftRequest,
    PlayerActionResponse, ReviewDecisionType, ReviewDraftRequest, ReviewDraftResponse, ReviewStatus,
    SessionState, SessionStatus, ViewerRole, VisibilityScope,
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
    npc_id: str | None = Field(default=None, min_length=1, max_length=120)


class KeeperOfflineTurnDraftRequest(_SelectedTurnDraftRequest):
    prepare_confirmed: bool = Field(default=False, strict=True)
    draft_text: str = Field(default="", max_length=2000)


def _select_turn(
    session: SessionState, request: _SelectedTurnDraftRequest, *, replacing_draft_id: str | None = None,
) -> tuple[AuthoritativeAction, PlayerTurnBatch, VisibilityScope, list[str], list[str]]:
    if request.operator_id != session.keeper_id:
        raise PermissionError("只有本团主持人可以准备行动草稿。")
    if session.state_version != request.expected_state_version:
        raise ConflictError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
    if session.status != SessionStatus.ACTIVE:
        raise ConflictError("本局进行中才能准备行动草稿。")
    if session.combat_context and session.combat_context.status.value == "active":
        raise ConflictError("战斗中请用战斗面板处理。")
    if session.chase_context and session.chase_context.status.value in {"setup", "active", "awaiting_keeper_resolution"}:
        raise ConflictError("追逐还没结束，请用追逐面板处理。")
    batch = inspect_player_turn(session)
    source = next((action for action in batch.source_actions if action.action_id == request.source_player_action_id), None)
    if source is None:
        raise ConflictError("这条行动已经处理过了，请重新选。")
    if source.action_id in batch.pending_draft_source_ids and (
        replacing_draft_id is None or any(
            draft.draft_id != replacing_draft_id and draft.review_status == ReviewStatus.PENDING
            and source.action_id in extract_source_player_action_ids(draft.structured_action)
            for draft in session.draft_actions
        )
    ):
        raise ConflictError("这条行动已经有一份草稿等你看，先处理它。")
    require_source_checks_finished(session, [source.action_id])
    if has_open_push_check_workflow(session.authoritative_actions):
        raise ConflictError("孤注一掷还没处理完，先处理它。")
    scope = source.visibility_scope
    actors = [participant.actor_id for participant in session.participants]
    visible_to = [] if scope == VisibilityScope.PUBLIC else [actor for actor in actors if actor in {source.actor_id, *source.visible_to}]
    audience = actors if scope == VisibilityScope.PUBLIC else visible_to
    if scope not in {VisibilityScope.PUBLIC, VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET} or not audience:
        raise ValueError("看不出这条行动该让谁知道，请自己写叙事来处理它。")
    return source, batch, scope, visible_to, audience


def _prepare_context(
    session: SessionState, request: KeeperTurnDraftRequest,
) -> tuple[dict[str, Any], VisibilityScope, list[str]]:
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

_OFFLINE_RATIONALE = (
    "这里只抄下了行动和检定结果。请补上实际发生了什么。"
)


def _offline_payload(source_id: str) -> dict[str, Any]:
    return {"type": "keeper_narration", "source_player_action_ids": [source_id],
            "resolves_player_actions": True, "offline_turn_draft": True,
            "keeper_review_required": True, "output_auto_approved": False}


def _offline_narration(
    session: SessionState, source: AuthoritativeAction, batch: PlayerTurnBatch, audience: list[str],
) -> str:
    name = next(person.display_name for person in session.participants if person.actor_id == source.actor_id)
    declaration = " ".join(source.text.split())
    excerpt = declaration if len(declaration) <= 300 else declaration[:300] + "…"
    lines = [f"{name}：{excerpt}"]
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
            raise ValueError("请确认要整理成草稿。")
        session = self.sessions.repository.get(session_id)
        if session is None:
            raise LookupError("没有找到这个团。")
        source, batch, scope, visible_to, audience = _select_turn(session, request)
        return self.sessions.submit_kp_draft(session_id, KPDraftRequest(
            expected_state_version=request.expected_state_version,
            draft_text=request.draft_text.strip() or _offline_narration(session, source, batch, audience),
            effects=ActionEffects(), visibility_scope=scope, visible_to=visible_to,
            structured_action=_offline_payload(source.action_id), rationale_summary=_OFFLINE_RATIONALE,
            language_preference=session.language_preference,
        ))

    def refresh_offline(
        self, session_id: str, draft_id: str, *, operator_id: str, expected_state_version: int, draft_text: str = "",
    ) -> ReviewDraftResponse:
        session = self.sessions.repository.get(session_id)
        if session is None:
            raise LookupError("没有找到这个团。")
        if session.keeper_id != operator_id:
            raise PermissionError("只有本团主持人可以重新整理草稿。")
        if expected_state_version != session.state_version:
            raise ConflictError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
        old = next((draft for draft in session.draft_actions if draft.draft_id == draft_id), None)
        if (old is None or old.actor_type != ActorType.KEEPER or old.actor_id != session.keeper_id
                or old.review_status != ReviewStatus.PENDING or old.invalidated_by_rollback_version is not None):
            raise ConflictError("这份草稿已经处理过了。")
        ids = extract_source_player_action_ids(old.structured_action)
        if len(ids) != 1 or old.structured_action != _offline_payload(ids[0]) or old.effects != ActionEffects():
            raise ConflictError("这份草稿不能重新整理，请退回后重写。")
        if draft_context_version_drift(session, old.created_at_version) <= self.sessions.MAX_REVIEW_VERSION_DRIFT:
            raise ConflictError("这份草稿还能用，不用重写。")
        source, batch, scope, visible_to, audience = _select_turn(session, _SelectedTurnDraftRequest(
            operator_id=operator_id, expected_state_version=expected_state_version, source_player_action_id=ids[0],
        ), replacing_draft_id=draft_id)
        if old.visibility_scope != scope or set(old.visible_to) != set(visible_to):
            raise ConflictError("能看到这条行动的人变了，请重新写草稿。")
        # Words the Keeper already changed are theirs; only an untouched draft is written afresh.
        edited = draft_text.strip() if draft_text.strip() != old.draft_text.strip() else ""
        # Swap the pending draft in one version-checked write; neither draft is approved here.
        regeneration = ReviewDraftRequest(
            reviewer_id=operator_id, expected_state_version=expected_state_version,
            decision=ReviewDecisionType.REGENERATE, regenerated_draft_text=edited or _offline_narration(session, source, batch, audience),
            regenerated_structured_action=_offline_payload(source.action_id), regenerated_effects=ActionEffects(),
            editor_notes=_OFFLINE_RATIONALE,
        )
        try:
            return self.sessions.review_draft_action(session_id, draft_id, regeneration)
        except ValueError as exc:
            # Another tab can finish the old draft before the review service rereads it.
            latest = self.sessions.repository.get(session_id)
            if latest is not None and latest.state_version != expected_state_version:
                raise ConflictError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。") from exc
            raise

    def prepare(
        self, session_id: str, request: KeeperTurnDraftRequest, llm: LocalLLMService,
        *, still_current: Callable[[], bool] | None = None,
        commit_guard: ContextManager[None] | None = None,
    ) -> PlayerActionResponse:
        with self._lock:
            if session_id in self._inflight:
                raise ConflictError("AI 正在写另一份草稿，请等它写完。")
            self._inflight.add(session_id)
        try:
            session = self.sessions.repository.get(session_id)
            if session is None:
                raise LookupError("没有找到这个团。")
            if not request.authorize_local_generation:
                raise ValueError("请确认要让本地模型起草。")
            if request.npc_id is not None:
                return self._prepare_reply(session, request, llm, still_current=still_current, commit_guard=commit_guard)
            context, scope, visible_to = _prepare_context(session, request)
            if still_current is not None and not still_current():
                raise ConflictError("模型设置刚刚变了，请再试一次。")
            require_this_computer(llm)
            result = llm.generate_assistant(LocalLLMAssistantRequest(
                workspace_key="keeper_player_turn_draft", task_key="respond_to_selected_action",
                task_label="回应调查员的行动", context=context,
                language_preference=session.language_preference,
            ))
            text = result.assistant.draft_text if isinstance(result.assistant, LocalLLMAssistantPayload) else None
            if not text or not text.strip() or len(text) > 1200:
                raise LocalTurnDraftUnavailable("模型这次没写出能用的草稿。桌面没有变化，可以自己写，或再试一次。")
            return self._keep(session, request, text.strip(), scope, visible_to, "本地 AI 写的草稿，改好再发。",
                              still_current=still_current, commit_guard=commit_guard)
        finally:
            with self._lock:
                self._inflight.discard(session_id)

    def _prepare_reply(
        self, session: SessionState, request: KeeperTurnDraftRequest, llm: LocalLLMService,
        *, still_current: Callable[[], bool] | None, commit_guard: ContextManager[None] | None,
    ) -> PlayerActionResponse:
        """What one person standing there says back."""
        source, _, _, _, audience = _select_turn(session, request)
        npc = next((npc for npc in voices_here(session, source.actor_id) if npc.npc_id == request.npc_id), None)
        if npc is None:
            raise ConflictError("这个人物不在说话的人身边，先让人物登场。")
        shared, scope, visible_to = _prepare_context(session, request)
        context = npc_context(session, source.actor_id, audience, npc) | {
            "asked": shared["source_action"], "they_know": shared["known_clues"],
            "rule_results": shared["final_rule_results"], "recently": shared["recent_approved_results"]}
        require_this_computer(llm)
        result = llm.generate_assistant(LocalLLMAssistantRequest(
            workspace_key="npc_reply", task_key="answer_in_character", task_label=f"替{npc.name}回话", context=context,
            language_preference=session.language_preference), NpcReplyPayload)
        reply = result.assistant
        if not isinstance(reply, NpcReplyPayload) or not reply.line.strip():
            raise LocalTurnDraftUnavailable("模型这次没写出能用的话。桌面没有变化，可以自己写，或再试一次。")
        text = as_narration(npc.name, reply)
        told = slips(session, audience, npc, text, source.text)
        notes = ([f"小心，这句话说漏了：{'、'.join(told)}。"] if told else []) + (
            [f"没说出口的：{reply.holding_back.strip()}"] if reply.holding_back.strip() else [])
        return self._keep(session, request, text, scope, visible_to, " ".join(notes) or "改好再发。", still_current=still_current,
                          commit_guard=commit_guard, npc_reply_id=npc.npc_id)

    def _keep(
        self, session: SessionState, request: KeeperTurnDraftRequest, text: str, scope: VisibilityScope, visible_to: list[str],
        rationale: str, *, still_current: Callable[[], bool] | None, commit_guard: ContextManager[None] | None, **more: str,
    ) -> PlayerActionResponse:
        """Persist only validated narrative, not the provider envelope or rendered prompt."""
        with commit_guard if commit_guard is not None else nullcontext():
            if still_current is not None and not still_current():
                raise ConflictError("等待期间换了模型设置，这次结果没有采用。")
            return self.sessions.submit_kp_draft(session.session_id, KPDraftRequest(
                expected_state_version=request.expected_state_version,
                draft_text=text, effects=ActionEffects(), visibility_scope=scope, visible_to=visible_to,
                structured_action={"type": "keeper_narration", "source_player_action_ids": [request.source_player_action_id],
                                   "resolves_player_actions": True, "local_turn_draft": True,
                                   "keeper_review_required": True, "output_auto_approved": False, **more},
                rationale_summary=rationale, language_preference=session.language_preference,
            ))
