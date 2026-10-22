from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import unquote, urlsplit

from coc_runner.application.combined_skill_check_workflow import (
    rebasable_combined_skill_check_action_count,
)
from coc_runner.application.opposed_check_workflow import (
    rebasable_opposed_check_action_count,
)
from coc_runner.application.san_check_workflow import (
    rebasable_san_check_action_count,
)
from coc_runner.application.luck_spend_workflow import (
    rebasable_luck_spend_action_count,
)
from coc_runner.application.push_check_workflow import (
    effective_rule_check_receipt,
    has_open_push_check_workflow,
    rebasable_push_check_action_count,
)
from coc_runner.application.player_turn_resolution import inspect_player_turn, resolved_player_action_ids
from coc_runner.application.source_check_workflow import require_source_checks_finished
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.action_audience import default_draft_audience
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.player_declaration import is_keeper_declaration_author
from coc_runner.domain.models import (
    ActionEffects,
    AuthoritativeAction,
    AuthoritativeActionSource,
    ClueProgressState,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    ClueStateEffect,
    KPDraftRequest,
    ParticipantKind,
    ReviewStatus,
    SceneTransitionEffect,
    SessionStatus,
    SessionState,
    VisibilityScope,
)


FOG_HARBOR_SCENARIO_ID = "scenario.fog_harbor_bells"
FOG_HARBOR_CORE_CLUE_IDS = (
    "clue.fog_harbor_footprints",
    "clue.fog_harbor_unsent_message",
    "clue.fog_harbor_missing_ledger_page",
    "clue.fog_harbor_tide_mechanism",
    "clue.fog_harbor_cave_signal",
    "clue.fog_harbor_smuggling_manifest",
)
DEMO_DRAFT_ACTION_TYPE = "fog_harbor_supervised_outcome"
RULE_CHECK_RECEIPT_ACTION_TYPE = DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE


@dataclass(frozen=True, slots=True)
class DemoTurnDraftPlan:
    source_action_ids: tuple[str, ...]
    source_actor_ids: tuple[str, ...]
    round_number: int
    revision_number: int
    clue_id: str | None
    clue_title: str
    npc_id: str | None
    request: KPDraftRequest

    @property
    def source_action_id(self) -> str:
        """Keep the legacy primary-source accessor for single-player callers."""

        return self.source_action_ids[0]


@dataclass(frozen=True, slots=True)
class DemoRoundActionBatch:
    round_number: int
    source_actions: tuple[AuthoritativeAction, ...]
    rule_check_receipts: tuple[AuthoritativeAction, ...]
    submitted_actor_ids: tuple[str, ...]
    waiting_actor_ids: tuple[str, ...]
    pending_draft: bool

    @property
    def source_action_ids(self) -> tuple[str, ...]:
        return tuple(action.action_id for action in self.source_actions)


def require_demo_state_version(
    session: SessionState,
    expected_state_version: str | int | None,
) -> None:
    """Reject stale or incomplete writes before the demo state is mutated."""

    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        return
    try:
        if expected_state_version is None:
            raise TypeError
        expected = int(expected_state_version)
    except (TypeError, ValueError) as exc:
        raise ConflictError("demo_play_loop_state_version_required") from exc
    if expected != session.state_version:
        raise ConflictError("demo_play_loop_stale_state")


def require_fog_harbor_investigator_turn_open(
    session: SessionState,
    *,
    actor_id: str,
) -> None:
    """Allow each human investigator one declaration in the current round."""

    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        return
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("demo_play_loop_requires_active_session")
    human_actor_ids = {
        participant.actor_id
        for participant in session.participants
        if participant.kind == ParticipantKind.HUMAN
    }
    if actor_id not in human_actor_ids:
        raise ValueError("demo_play_loop_actor_not_human_investigator")
    batch = inspect_fog_harbor_demo_round(session)
    if batch.pending_draft:
        raise ConflictError("demo_play_loop_action_waiting_for_keeper")
    if actor_id in batch.submitted_actor_ids:
        raise ConflictError("demo_play_loop_actor_already_submitted_this_round")


def inspect_fog_harbor_demo_round(session: SessionState) -> DemoRoundActionBatch:
    """Return the unresolved human declarations for the next Keeper decision."""

    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        raise ValueError("demo_play_loop_requires_fog_harbor_scenario")
    reviewed_outcomes = [
        reviewed
        for reviewed in session.reviewed_actions
        if reviewed.review_status in {ReviewStatus.APPROVED, ReviewStatus.EDITED}
        and is_keeper_declaration_author(
            actor_id=reviewed.actor_id, actor_type=reviewed.actor_type, keeper_id=session.keeper_id,
        )
        and reviewed.final_structured_action.get("type") == DEMO_DRAFT_ACTION_TYPE
    ]
    resolved_source_ids = resolved_player_action_ids(session)
    source_actions = tuple(
        action
        for action in session.authoritative_actions
        if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.structured_action.get("type") == "free_text_action"
        and action.action_id not in resolved_source_ids
    )
    submitted_actor_ids = tuple(
        dict.fromkeys(action.actor_id for action in source_actions)
    )
    source_action_by_id = {action.action_id: action for action in source_actions}
    rule_check_receipts = tuple(
        action
        for action in session.authoritative_actions
        if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.structured_action.get("type") == RULE_CHECK_RECEIPT_ACTION_TYPE
        and str(action.structured_action.get("source_player_action_id") or "")
        in source_action_by_id
    )
    receipt_source_ids: set[str] = set()
    for receipt in rule_check_receipts:
        source_id = str(receipt.structured_action["source_player_action_id"])
        source_action = source_action_by_id[source_id]
        if receipt.actor_id != source_action.actor_id:
            raise ConflictError("demo_play_loop_rule_check_actor_mismatch")
        if source_id in receipt_source_ids:
            raise ConflictError("demo_play_loop_duplicate_rule_check_receipt")
        receipt_source_ids.add(source_id)
    waiting_actor_ids = inspect_player_turn(session).waiting_actor_ids
    round_number = len(reviewed_outcomes) + 1
    pending_draft = any(
        draft.review_status == ReviewStatus.PENDING
        and is_keeper_declaration_author(
            actor_id=draft.actor_id, actor_type=draft.actor_type, keeper_id=session.keeper_id,
        )
        and draft.structured_action.get("type") == DEMO_DRAFT_ACTION_TYPE
        and int(draft.structured_action.get("demo_round") or 0) == round_number
        for draft in session.draft_actions
    )
    return DemoRoundActionBatch(
        round_number=round_number,
        source_actions=source_actions,
        rule_check_receipts=rule_check_receipts,
        submitted_actor_ids=submitted_actor_ids,
        waiting_actor_ids=waiting_actor_ids,
        pending_draft=pending_draft,
    )


def build_fog_harbor_demo_round_token(session: SessionState) -> str:
    """Fingerprint the round version while excluding no-effect peer declarations."""

    batch = inspect_fog_harbor_demo_round(session)
    rebasable_declaration_count = sum(
        _is_rebasable_round_declaration(action) for action in batch.source_actions
    )
    rebasable_receipt_count = sum(
        _is_rebasable_rule_check_receipt(action)
        for action in batch.rule_check_receipts
    )
    rebasable_san_prompt_count = rebasable_san_check_action_count(
        session.authoritative_actions
    )
    rebasable_combined_skill_prompt_count = (
        rebasable_combined_skill_check_action_count(
            session.authoritative_actions
        )
    )
    rebasable_opposed_check_prompt_count = rebasable_opposed_check_action_count(
        session.authoritative_actions
    )
    rebasable_push_check_count = rebasable_push_check_action_count(
        session.authoritative_actions
    )
    rebasable_luck_spend_count = rebasable_luck_spend_action_count(
        session.authoritative_actions
    )
    normalized_state_version = (
        session.state_version
        - rebasable_declaration_count
        - rebasable_receipt_count
        - rebasable_san_prompt_count
        - rebasable_combined_skill_prompt_count
        - rebasable_opposed_check_prompt_count
        - rebasable_push_check_count
        - rebasable_luck_spend_count
    )
    payload = {
        "session_id": session.session_id,
        "round_number": batch.round_number,
        "normalized_state_version": normalized_state_version,
        "session_status": session.status.value,
    }
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]


def resolve_fog_harbor_player_action_expected_version(
    session: SessionState,
    *,
    actor_id: str,
    expected_state_version: str | int | None,
    expected_round_token: str | None,
) -> int:
    """Safely rebase a stale player form when only peers submitted actions."""

    try:
        if expected_state_version is None:
            raise TypeError
        expected_version = int(expected_state_version)
    except (TypeError, ValueError) as exc:
        raise ConflictError("demo_play_loop_state_version_required") from exc
    if expected_version == session.state_version:
        require_fog_harbor_investigator_turn_open(session, actor_id=actor_id)
        return expected_version
    if expected_version > session.state_version:
        raise ConflictError("demo_play_loop_stale_state")
    normalized_token = str(expected_round_token or "").strip()
    if not normalized_token or normalized_token != build_fog_harbor_demo_round_token(session):
        raise ConflictError("demo_play_loop_stale_state")
    require_fog_harbor_investigator_turn_open(session, actor_id=actor_id)
    return session.state_version


def resolve_fog_harbor_rule_check_expected_version(
    session: SessionState,
    *,
    actor_id: str,
    expected_state_version: str | int | None,
    expected_round_token: str | None,
) -> tuple[int, str]:
    """Resolve a rule check against the actor's current declaration without rerolling stale state."""

    try:
        if expected_state_version is None:
            raise TypeError
        expected_version = int(expected_state_version)
    except (TypeError, ValueError) as exc:
        raise ConflictError("demo_play_loop_state_version_required") from exc

    source_action = _require_fog_harbor_rule_check_open(session, actor_id=actor_id)
    if expected_version == session.state_version:
        return expected_version, source_action.action_id
    if expected_version > session.state_version:
        raise ConflictError("demo_play_loop_stale_state")
    normalized_token = str(expected_round_token or "").strip()
    if not normalized_token or normalized_token != build_fog_harbor_demo_round_token(session):
        raise ConflictError("demo_play_loop_stale_state")
    source_action = _require_fog_harbor_rule_check_open(session, actor_id=actor_id)
    return session.state_version, source_action.action_id


def _require_fog_harbor_rule_check_open(
    session: SessionState,
    *,
    actor_id: str,
) -> AuthoritativeAction:
    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        raise ValueError("demo_play_loop_requires_fog_harbor_scenario")
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("demo_play_loop_requires_active_session")
    batch = inspect_fog_harbor_demo_round(session)
    if batch.pending_draft:
        raise ConflictError("demo_play_loop_rule_check_waiting_for_keeper")
    own_actions = [action for action in batch.source_actions if action.actor_id == actor_id]
    if not own_actions:
        raise ConflictError("demo_play_loop_rule_check_requires_action")
    if len(own_actions) != 1:
        raise ConflictError("player_turn_rule_check_ambiguous_action")
    source_action = own_actions[0]
    if any(
        receipt.structured_action.get("source_player_action_id") == source_action.action_id
        for receipt in batch.rule_check_receipts
    ):
        raise ConflictError("demo_play_loop_rule_check_already_recorded")
    return source_action


def require_isolated_demo_database(db_url: str, *, project_root: Path) -> Path:
    """Allow isolated demos and the explicit local campaign store, never production."""

    parsed = urlsplit(db_url)
    if parsed.scheme != "sqlite" or parsed.netloc not in {"", "localhost"}:
        raise ValueError("demo_play_loop_requires_project_local_sqlite")
    raw_path = unquote(parsed.path)
    if parsed.netloc == "localhost":
        raw_path = f"/{raw_path.lstrip('/')}"
    if raw_path.startswith("/./") or raw_path.startswith("/../"):
        raw_path = raw_path[1:]
    if raw_path.startswith(("/build-artifacts/", "/test-artifacts/")):
        raw_path = raw_path[1:]
    if raw_path.startswith("/") and len(raw_path) >= 3 and raw_path[2] == ":":
        raw_path = raw_path[1:]
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = project_root / candidate
    resolved = candidate.resolve()
    production_db = (project_root / "data" / "coc_runner.db").resolve()
    allowed_roots = (
        (project_root / "build-artifacts").resolve(),
        (project_root / "test-artifacts").resolve(),
    )
    campaign_db = project_root.resolve() / "local-data" / "campaigns.sqlite"
    safe_campaign = resolved == campaign_db and campaign_db.resolve() == campaign_db
    if resolved == production_db or not (safe_campaign or any(
        resolved == root or root in resolved.parents for root in allowed_roots
    )):
        raise ValueError("demo_play_loop_database_not_isolated")
    return resolved


def build_fog_harbor_demo_turn_draft(
    session: SessionState,
    *,
    source_action_ids: tuple[str, ...] | None = None,
    visibility_scope: VisibilityScope | None = None,
) -> DemoTurnDraftPlan:
    if visibility_scope is not None and visibility_scope not in {VisibilityScope.PUBLIC, VisibilityScope.SHARED_SUBSET}:
        raise ValueError("demo_play_loop_invalid_result_visibility")
    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        raise ValueError("demo_play_loop_requires_fog_harbor_scenario")
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("demo_play_loop_requires_active_session")
    if not any(
        clue.status == ClueProgressState.UNDISCOVERED
        for clue in session.scenario.clues
    ):
        raise ValueError("demo_play_loop_no_unresolved_clue")
    if has_open_push_check_workflow(session.authoritative_actions):
        raise ConflictError("demo_play_loop_push_check_waiting_for_decision")

    batch = inspect_fog_harbor_demo_round(session)
    if not batch.source_actions:
        if _latest_human_player_action(session) is not None:
            raise ValueError("demo_play_loop_action_already_resolved")
        raise ValueError("demo_play_loop_requires_investigator_action")
    if source_action_ids is not None:
        selected_ids = set(source_action_ids)
        if (
            not selected_ids
            or len(selected_ids) != len(source_action_ids)
            or not selected_ids.issubset(batch.source_action_ids)
        ):
            raise ValueError("demo_play_loop_invalid_action_selection")
        selected_actions = tuple(
            action for action in batch.source_actions if action.action_id in selected_ids
        )
        batch = replace(
            batch,
            source_actions=selected_actions,
            submitted_actor_ids=tuple(action.actor_id for action in selected_actions),
            rule_check_receipts=tuple(
                receipt for receipt in batch.rule_check_receipts
                if receipt.structured_action.get("source_player_action_id") in selected_ids
            ),
        )
    # Old saves retain every declaration; automatic narration must not merge them.
    if len({action.actor_id for action in batch.source_actions}) != len(batch.source_actions):
        raise ConflictError("demo_play_loop_duplicate_actor_action_in_round")
    require_source_checks_finished(session, batch.source_action_ids)
    source_scene_ids = {
        investigator_scene(session, action.actor_id).scene_id
        for action in batch.source_actions
    }
    if len(source_scene_ids) != 1:
        raise ValueError("demo_play_loop_mixed_scene_selection")
    round_number = batch.round_number
    related_drafts = [
        draft
        for draft in session.draft_actions
        if draft.structured_action.get("type") == DEMO_DRAFT_ACTION_TYPE
        and is_keeper_declaration_author(
            actor_id=draft.actor_id, actor_type=draft.actor_type, keeper_id=session.keeper_id,
        )
        and int(draft.structured_action.get("demo_round") or 0) == round_number
    ]
    if any(draft.review_status == ReviewStatus.PENDING for draft in related_drafts):
        raise ValueError("demo_play_loop_draft_already_pending")
    revision_number = len(related_drafts) + 1
    clue_id = _select_next_clue_id(session, batch.source_actions)
    clue = next((clue for clue in session.scenario.clues if clue.clue_id == clue_id), None)
    source_actor_ids = batch.submitted_actor_ids
    source_action_ids = batch.source_action_ids
    if visibility_scope is None:
        result_scope, result_visible_to = default_draft_audience(
            batch.source_actions, [person.actor_id for person in session.participants],
        )
    else:
        result_visible_to = list(source_actor_ids) if visibility_scope == VisibilityScope.SHARED_SUBSET else []
        result_scope = (VisibilityScope.INVESTIGATOR_PRIVATE
                        if result_visible_to and len(result_visible_to) == 1 else visibility_scope)
    private_result = result_scope != VisibilityScope.PUBLIC
    review_notes = [
        "根据所选调查员声明整理的确定性叙事草稿；只有 Keeper 明确批准或编辑后，"
        "才会应用所列线索与场景效果。",
        "请核对取得线索的过程、信息范围和 NPC 是否在场；规则回执不自动产生叙事后果。",
    ]
    if revision_number > 1:
        review_notes.append(f"上一版已退回；这是第 {revision_number} 版，仍须重新审阅。")
    if clue_id is None:
        npc_id, scene_transition = None, None
        draft_text = "这次行动的具体结果尚未确认。"
        review_notes.append(
            "尚无可确认的线索发现或场景变化。请根据行动补充或修改叙事；本草稿不预设行动成功、"
            "不恢复角色数值，也不替调查员选择下一步。"
        )
    else:
        npc_id, draft_text, scene_transition = _build_public_outcome(clue_id=clue_id)
    npc_runtime = (
        session.canonical_state.npc_runtime.get(npc_id)
        if npc_id is not None and session.canonical_state is not None else None
    )
    has_remote_npc = (
        npc_runtime is not None and npc_runtime.active_scene_id is not None
        and npc_runtime.active_scene_id not in source_scene_ids
    )
    if session.investigator_scenes or has_remote_npc:
        scene_transition = None
        if clue is not None:
            location = investigator_scene(session, source_actor_ids[0])
            draft_text = f"在{location.title}，一条线索逐渐清晰：{clue.text}"
            review_notes.append("这是当前地点的候选发现；取得方式与代价由 Keeper 核对，不会移动全队或让远处 NPC 到场。")
        # Location links can suggest evidence, not materialize a distant NPC.
        if (
            npc_runtime is None or not npc_runtime.present_in_scene
            or npc_runtime.active_scene_id not in source_scene_ids
        ):
            npc_id = None
    names = {participant.actor_id: participant.display_name for participant in session.participants}
    draft_text = "、".join(names[actor_id] for actor_id in source_actor_ids) + "的行动：" + draft_text
    human_actor_ids = {
        participant.actor_id for participant in session.participants
        if participant.kind == ParticipantKind.HUMAN
    }
    if set(source_actor_ids) != human_actor_ids:
        scene_transition = None
        review_notes.append(
            "本草稿仅裁定所列来源声明，不代表其他调查员已经参与；"
            "未选声明继续等待处理。本草稿不会移动全队，地点切换请由 Keeper 单独确认。"
        )
    if private_result:
        scene_transition = None
    rule_check_summaries = [
        _rule_check_receipt_summary(
            effective_rule_check_receipt(
                session.authoritative_actions,
                receipt,
            )
        )
        for receipt in batch.rule_check_receipts
    ]
    failed_rule_check_count = sum(
        not bool(summary["success"])
        for summary in rule_check_summaries
    )
    if rule_check_summaries:
        if failed_rule_check_count and clue_id is not None:
            review_notes.append(
                "本轮规则检定未直接奏效；核心线索仍按 fail-forward 原则通过替代路径推进，"
                "不得把失败写成成功，代价或复杂化须由 Keeper 审查。"
            )
        else:
            review_notes.append(
                "本轮确定性规则检定已记录；检定只支持判断，不自动应用叙事后果。"
            )
    effects = ActionEffects(
        clue_state_effects=[
            ClueStateEffect(
                clue_id=clue_id,
                status=(ClueProgressState.PRIVATE_TO_ACTOR if private_result
                        else ClueProgressState.SHARED_WITH_PARTY),
                add_discovered_by=list(source_actor_ids),
                add_owner_actor_ids=list(source_actor_ids),
                discovered_via=f"keeper_reviewed_demo_round_{round_number}",
                share_with_party=not private_result,
                private_to_actor_ids=result_visible_to if private_result else [],
            )
        ] if clue_id is not None else [],
        scene_transitions=[scene_transition] if scene_transition is not None else [],
    )
    structured_action = {
        "type": DEMO_DRAFT_ACTION_TYPE,
        "source_player_action_id": source_action_ids[0],
        "source_player_action_ids": list(source_action_ids),
        "source_actor_ids": list(source_actor_ids),
        "demo_round": round_number,
        "revision_number": revision_number,
        "clue_id": clue_id,
        "clue_title": clue.title if clue is not None else "本轮行动待裁定",
        "npc_id": npc_id,
        "player_action_excerpt": batch.source_actions[0].text[:160],
        "player_action_excerpts": [
            {
                "actor_id": action.actor_id,
                "text": action.text[:160],
            }
            for action in batch.source_actions
        ],
        "party_action_count": len(batch.source_actions),
        "rule_check_receipt_count": len(rule_check_summaries),
        "failed_rule_check_count": failed_rule_check_count,
        "fail_forward_required": failed_rule_check_count > 0 and clue_id is not None,
        "rule_check_receipts": rule_check_summaries,
        "output_auto_approved": False,
        "keeper_review_required": True,
    }
    if npc_id == "npc.fog_harbor.alan":
        structured_action["public_npc_claim"] = {
            "npc_id": npc_id,
            "claim": "阿岚确认第三夜的时间记录存在缺口，并同意让调查员核对柜台材料。",
            "continuity_status": "keeper_review_required",
        }
    elif npc_id == "npc.fog_harbor.lin":
        structured_action["public_npc_claim"] = {
            "npc_id": npc_id,
            "claim": "林守潮确认钟声是退潮行动信号，并指出可公开核验的货签记录。",
            "continuity_status": "keeper_review_required",
        }

    return DemoTurnDraftPlan(
        source_action_ids=source_action_ids,
        source_actor_ids=source_actor_ids,
        round_number=round_number,
        revision_number=revision_number,
        clue_id=clue_id,
        clue_title=clue.title if clue is not None else "本轮行动待裁定",
        npc_id=npc_id,
        request=KPDraftRequest(
            draft_text=draft_text,
            structured_action=structured_action,
            effects=effects,
            visibility_scope=result_scope,
            visible_to=result_visible_to,
            rationale_summary="\n".join(review_notes),
        ),
    )


def _latest_human_player_action(session: SessionState) -> AuthoritativeAction | None:
    return next(
        (
            action
            for action in reversed(session.authoritative_actions)
            if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
            and action.structured_action.get("type") == "free_text_action"
        ),
        None,
    )


def _rule_check_receipt_summary(receipt: AuthoritativeAction) -> dict[str, object]:
    payload = receipt.structured_action
    roll = payload.get("roll") if isinstance(payload.get("roll"), dict) else {}
    summary: dict[str, object] = {
        "receipt_action_id": receipt.action_id,
        "source_player_action_id": str(payload.get("source_player_action_id") or ""),
        "actor_id": receipt.actor_id,
        "check_kind": str(payload.get("check_kind") or ""),
        "check_label": str(payload.get("check_label") or ""),
        "target_value": int(payload.get("target_value") or 0),
        "roll_total": int(
            payload.get("effective_roll_total") or roll.get("total") or 0
        ),
        "outcome": str(
            payload.get("effective_outcome") or roll.get("outcome") or ""
        ),
        "success": bool(payload.get("success")),
        "pushed": bool(payload.get("pushed")),
        "fail_forward_required": bool(payload.get("fail_forward_required")),
    }
    luck_spent = int(payload.get("luck_spent") or 0)
    if luck_spent:
        summary["luck_spent"] = luck_spent
    if payload.get("combined_skill_check") is True:
        summary.update(
            {
                "combined_skill_check": True,
                "resolution_mode": str(payload.get("resolution_mode") or ""),
                "skill_results": [
                    {
                        "skill_name": str(item.get("skill_name") or ""),
                        "skill_value": int(item.get("skill_value") or 0),
                        "outcome": str(item.get("outcome") or ""),
                        "success": bool(item.get("success")),
                    }
                    for item in payload.get("skill_results") or []
                    if isinstance(item, dict)
                ],
                "single_roll_reused": bool(payload.get("single_roll_reused")),
                "roll_count": int(payload.get("roll_count") or 0),
            }
        )
    if payload.get("opposed_check") is True:
        opponent_roll = (
            payload.get("opponent_roll")
            if isinstance(payload.get("opponent_roll"), dict)
            else {}
        )
        summary.update(
            {
                "opposed_check": True,
                "actor_check_kind": str(payload.get("actor_check_kind") or ""),
                "opponent_label": str(payload.get("opponent_label") or ""),
                "opponent_target_value": int(
                    payload.get("opponent_target_value") or 0
                ),
                "opponent_roll_total": int(opponent_roll.get("total") or 0),
                "opponent_outcome": str(opponent_roll.get("outcome") or ""),
                "resolution": str(payload.get("resolution") or ""),
                "roll_count": int(payload.get("roll_count") or 0),
            }
        )
    return summary


def _select_next_clue_id(
    session: SessionState,
    source_actions: tuple[AuthoritativeAction, ...],
) -> str | None:
    undiscovered = {
        clue.clue_id
        for clue in session.scenario.clues
        if clue.status == ClueProgressState.UNDISCOVERED
    }
    if session.investigator_scenes:
        source_scene_ids = {
            investigator_scene(session, action.actor_id).scene_id
            for action in source_actions
        }
        local_clue_ids = {
            clue_id for scene in session.scenario.scenes
            if scene.scene_id in source_scene_ids for clue_id in scene.linked_clue_ids
        }
        undiscovered.intersection_update(local_clue_ids)
    # A mentioned destination or refused action is not an investigation declaration.
    # Ambiguous clauses remain available verbatim for Keeper review instead.
    investigation_verbs = (
        "检查", "调查", "查看", "观察", "搜索", "搜查", "寻找", "追踪", "追查", "跟随",
        "核对", "询问", "追问", "问", "访问", "翻查", "翻阅", "阅读", "检视",
        "研究", "拆开", "回应", "救援", "确认", "比对", "辨认", "聆听",
    )
    action_text = "\n".join(
        clause
        for action in source_actions
        for clause in re.split(r"[，。；！？,;!?\n]", action.text)
        if any(
            verb in clause
            and not any(marker in clause[:clause.index(verb)] for marker in (
                "不", "未", "别", "拒绝", "放弃", "如果", "假如", "假设", "是否", "考虑",
            ))
            for verb in investigation_verbs
        )
    )
    semantic_order: list[str] = []
    if any(token in action_text for token in ("阿岚", "柜员", "旅店", "短信", "证言")):
        semantic_order.extend(
            ["clue.fog_harbor_unsent_message", "clue.fog_harbor_missing_ledger_page"]
        )
    if any(token in action_text for token in ("账册", "登记", "复写", "缺页")):
        if session.investigator_scenes and not any(
            token in action_text for token in ("短信", "证言", "柜员", "阿岚")
        ):
            # The inn is a location, not an instruction to question its witness.
            semantic_order = [clue for clue in semantic_order if clue != "clue.fog_harbor_unsent_message"]
        semantic_order.append("clue.fog_harbor_missing_ledger_page")
    if any(token in action_text for token in ("脚印", "码头", "钟楼", "石阶")):
        semantic_order.append("clue.fog_harbor_footprints")
    if any(
        token in action_text
        for token in ("机械", "铜销", "钢索", "刻度", "钟锤", "机关")
    ):
        if session.investigator_scenes and "脚印" not in action_text:
            # Incidental place names must not substitute for the explicit object.
            semantic_order = [clue for clue in semantic_order if clue != "clue.fog_harbor_footprints"]
        semantic_order.append("clue.fog_harbor_tide_mechanism")
    if any(
        token in action_text
        for token in ("潮洞", "敲击", "信号", "林守潮", "救援", "回应")
    ):
        semantic_order.append("clue.fog_harbor_cave_signal")
    if any(
        token in action_text
        for token in ("货签", "清单", "搬运", "走私", "暗号", "证据")
    ):
        semantic_order.append("clue.fog_harbor_smuggling_manifest")
    for clue_id in semantic_order:
        if clue_id in undiscovered:
            return clue_id
    return None


def _demo_source_action_ids(structured_action: dict[str, object]) -> tuple[str, ...]:
    raw_ids = structured_action.get("source_player_action_ids")
    if isinstance(raw_ids, list):
        normalized = tuple(
            value.strip()
            for item in raw_ids
            if (value := str(item).strip())
        )
        if normalized:
            return normalized
    legacy_id = str(structured_action.get("source_player_action_id") or "").strip()
    return (legacy_id,) if legacy_id else ()


def _is_rebasable_round_declaration(action: AuthoritativeAction) -> bool:
    if (
        action.source_type != AuthoritativeActionSource.HUMAN_PLAYER
        or action.structured_action.get("type") != "free_text_action"
    ):
        return False
    effects = action.effects
    has_declared_effects = any(
        (
            effects.scene_transitions,
            effects.clue_state_effects,
            effects.character_stat_effects,
            effects.inventory_effects,
            effects.visibility_effects,
            effects.status_effects,
            effects.location_state_effects,
        )
    )
    return not (
        has_declared_effects
        or action.applied_effects
        or action.applied_beat_transitions
    )


def _is_rebasable_rule_check_receipt(action: AuthoritativeAction) -> bool:
    if (
        action.source_type != AuthoritativeActionSource.HUMAN_PLAYER
        or action.structured_action.get("type") != RULE_CHECK_RECEIPT_ACTION_TYPE
        or not action.structured_action.get("source_player_action_id")
    ):
        return False
    effects = action.effects
    has_declared_effects = any(
        (
            effects.scene_transitions,
            effects.clue_state_effects,
            effects.character_stat_effects,
            effects.inventory_effects,
            effects.visibility_effects,
            effects.status_effects,
            effects.location_state_effects,
        )
    )
    return not (
        has_declared_effects
        or action.applied_effects
        or action.applied_beat_transitions
    )


def _build_public_outcome(
    *,
    clue_id: str,
) -> tuple[str | None, str, SceneTransitionEffect | None]:
    if clue_id == "clue.fog_harbor_footprints":
        return (
            None,
            "沿着退潮后的石阶核对，调查员确认码头与钟楼方向的鞋印纹路一致；"
            "脚印在异常干燥的门槛前中断。旅店目击者与钟楼后门，留下了两个待查的方向。",
            None,
        )
    if clue_id == "clue.fog_harbor_unsent_message":
        return (
            "npc.fog_harbor.alan",
            "阿岚先核对时间，再从柜台取出林守潮未寄出的短信。短信提到第三声钟响与退潮时刻，"
            "并要求收信人核对第三夜旅店记录；她承认自己保管过相关材料，但没有替调查员解释真相。",
            SceneTransitionEffect(scene_id="scene.fog_harbor_inn"),
        )
    if clue_id == "clue.fog_harbor_missing_ledger_page":
        return (
            "npc.fog_harbor.alan",
            "继续核对阿岚的说法与旅店账册后，调查员发现第三夜登记页被刻意撕去，"
            "蓝色复写纸仍留下午夜后来客的压痕。账册缺口与钟声时间能够交叉核对，但尚未指认幕后人物。",
            None,
        )
    if clue_id == "clue.fog_harbor_tide_mechanism":
        return (
            "npc.fog_harbor.zhou",
            "调查员在钟锤下找到新换过的铜销与通往礁岸的细钢索。"
            "周伯确认刻度盘把第三声钟响对准最低潮前二十分钟；钟声是人为信号，而非停摆机械的余响。",
            SceneTransitionEffect(scene_id="scene.fog_harbor_tower_mechanism"),
        )
    if clue_id == "clue.fog_harbor_cave_signal":
        return (
            "npc.fog_harbor.lin",
            "沿钢索抵达礁岸后，调查员听见潮洞内重复三短一长的敲击。"
            "回应短信背面的记号后，林守潮点亮信号灯；他仍活着，但涨潮窗口正在收窄。",
            SceneTransitionEffect(scene_id="scene.fog_harbor_tide_cave"),
        )
    if clue_id == "clue.fog_harbor_smuggling_manifest":
        return (
            "npc.fog_harbor.lin",
            "在林守潮指认下，调查员拆开受潮货签夹层，保全了旅店登记缩写、"
            "搬运日期与收货暗号。三处记录相互印证，留下了一条能够继续核验的证据链。",
            SceneTransitionEffect(scene_id="scene.fog_harbor_tide_cave"),
        )
    raise ValueError("demo_play_loop_unknown_clue")
