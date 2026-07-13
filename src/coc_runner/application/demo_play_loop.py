from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActionEffects,
    AuthoritativeAction,
    AuthoritativeActionSource,
    ClueProgressState,
    ClueStateEffect,
    KPDraftRequest,
    ReviewStatus,
    SceneTransitionEffect,
    SessionStatus,
    SessionState,
    VisibilityScope,
)


FOG_HARBOR_SCENARIO_ID = "scenario.fog_harbor_bells"
DEMO_DRAFT_ACTION_TYPE = "fog_harbor_supervised_outcome"


@dataclass(frozen=True, slots=True)
class DemoTurnDraftPlan:
    source_action_id: str
    round_number: int
    revision_number: int
    clue_id: str
    clue_title: str
    npc_id: str | None
    request: KPDraftRequest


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


def require_fog_harbor_investigator_turn_open(session: SessionState) -> None:
    """Allow one human declaration per supervised Fog Harbor round."""

    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        return
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("demo_play_loop_requires_active_session")
    if not any(
        clue.status == ClueProgressState.UNDISCOVERED
        for clue in session.scenario.clues
    ):
        raise ValueError("demo_play_loop_completed")

    source_action = _latest_human_player_action(session)
    if source_action is None:
        return
    resolved_source_ids = {
        str(reviewed.final_structured_action.get("source_player_action_id") or "")
        for reviewed in session.reviewed_actions
        if reviewed.review_status in {ReviewStatus.APPROVED, ReviewStatus.EDITED}
        and reviewed.final_structured_action.get("type") == DEMO_DRAFT_ACTION_TYPE
    }
    if source_action.action_id not in resolved_source_ids:
        raise ConflictError("demo_play_loop_action_waiting_for_keeper")


def require_isolated_demo_database(db_url: str, *, project_root: Path) -> Path:
    """Return the local DB path or fail closed outside project-local demo roots."""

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
    if resolved == production_db or not any(
        resolved == root or root in resolved.parents for root in allowed_roots
    ):
        raise ValueError("demo_play_loop_database_not_isolated")
    return resolved


def build_fog_harbor_demo_turn_draft(session: SessionState) -> DemoTurnDraftPlan:
    if session.scenario.scenario_id != FOG_HARBOR_SCENARIO_ID:
        raise ValueError("demo_play_loop_requires_fog_harbor_scenario")
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("demo_play_loop_requires_active_session")
    if not any(
        clue.status == ClueProgressState.UNDISCOVERED
        for clue in session.scenario.clues
    ):
        raise ValueError("demo_play_loop_no_unresolved_clue")

    source_action = _latest_human_player_action(session)
    if source_action is None:
        raise ValueError("demo_play_loop_requires_investigator_action")

    related_drafts = [
        draft
        for draft in session.draft_actions
        if draft.structured_action.get("type") == DEMO_DRAFT_ACTION_TYPE
        and draft.structured_action.get("source_player_action_id") == source_action.action_id
    ]
    if any(draft.review_status == ReviewStatus.PENDING for draft in related_drafts):
        raise ValueError("demo_play_loop_draft_already_pending")
    if any(
        draft.review_status in {ReviewStatus.APPROVED, ReviewStatus.EDITED}
        for draft in related_drafts
    ):
        raise ValueError("demo_play_loop_action_already_resolved")

    resolved_rounds = sum(
        reviewed.final_structured_action.get("type") == DEMO_DRAFT_ACTION_TYPE
        for reviewed in session.reviewed_actions
        if reviewed.review_status in {ReviewStatus.APPROVED, ReviewStatus.EDITED}
    )
    round_number = resolved_rounds + 1
    revision_number = len(related_drafts) + 1
    clue_id = _select_next_clue_id(session, source_action)
    clue = next(clue for clue in session.scenario.clues if clue.clue_id == clue_id)
    actor_id = source_action.actor_id
    npc_id, draft_text, scene_transition = _build_public_outcome(
        clue_id=clue_id,
        action_text=source_action.text,
        revision_number=revision_number,
    )
    effects = ActionEffects(
        clue_state_effects=[
            ClueStateEffect(
                clue_id=clue_id,
                status=ClueProgressState.SHARED_WITH_PARTY,
                add_discovered_by=[actor_id],
                add_owner_actor_ids=[actor_id],
                discovered_via=f"keeper_reviewed_demo_round_{round_number}",
                share_with_party=True,
            )
        ],
        scene_transitions=[scene_transition] if scene_transition is not None else [],
    )
    structured_action = {
        "type": DEMO_DRAFT_ACTION_TYPE,
        "source_player_action_id": source_action.action_id,
        "demo_round": round_number,
        "revision_number": revision_number,
        "clue_id": clue_id,
        "clue_title": clue.title,
        "npc_id": npc_id,
        "player_action_excerpt": source_action.text[:160],
        "output_auto_approved": False,
        "keeper_review_required": True,
    }
    if npc_id == "npc.fog_harbor.alan":
        structured_action["public_npc_claim"] = {
            "npc_id": npc_id,
            "claim": "阿岚确认第三夜的时间记录存在缺口，并同意让调查员核对柜台材料。",
            "continuity_status": "keeper_review_required",
        }

    return DemoTurnDraftPlan(
        source_action_id=source_action.action_id,
        round_number=round_number,
        revision_number=revision_number,
        clue_id=clue_id,
        clue_title=clue.title,
        npc_id=npc_id,
        request=KPDraftRequest(
            draft_text=draft_text,
            structured_action=structured_action,
            effects=effects,
            visibility_scope=VisibilityScope.PUBLIC,
            rationale_summary=(
                "基于最新 Investigator 行动准备的 deterministic demo 草稿；"
                "只有 Keeper 明确批准或编辑后才会应用线索与场景效果。"
            ),
        ),
    )


def _latest_human_player_action(session: SessionState) -> AuthoritativeAction | None:
    return next(
        (
            action
            for action in reversed(session.authoritative_actions)
            if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        ),
        None,
    )


def _select_next_clue_id(session: SessionState, source_action: AuthoritativeAction) -> str:
    undiscovered = {
        clue.clue_id
        for clue in session.scenario.clues
        if clue.status == ClueProgressState.UNDISCOVERED
    }
    action_text = source_action.text
    semantic_order: list[str] = []
    if any(token in action_text for token in ("阿岚", "柜员", "旅店", "短信", "证言")):
        semantic_order.extend(
            ["clue.fog_harbor_unsent_message", "clue.fog_harbor_missing_ledger_page"]
        )
    if any(token in action_text for token in ("账册", "登记", "复写", "缺页")):
        semantic_order.append("clue.fog_harbor_missing_ledger_page")
    if any(token in action_text for token in ("脚印", "码头", "钟楼", "石阶")):
        semantic_order.append("clue.fog_harbor_footprints")
    semantic_order.extend(
        [
            "clue.fog_harbor_footprints",
            "clue.fog_harbor_unsent_message",
            "clue.fog_harbor_missing_ledger_page",
        ]
    )
    for clue_id in semantic_order:
        if clue_id in undiscovered:
            return clue_id
    raise ValueError("demo_play_loop_no_unresolved_clue")


def _build_public_outcome(
    *,
    clue_id: str,
    action_text: str,
    revision_number: int,
) -> tuple[str | None, str, SceneTransitionEffect | None]:
    revision_copy = "Keeper 退回上一版后，重新整理结果：" if revision_number > 1 else ""
    if clue_id == "clue.fog_harbor_footprints":
        return (
            None,
            revision_copy
            + "沿着退潮后的石阶核对，调查员确认码头与钟楼方向的鞋印纹路一致；"
            "脚印在异常干燥的门槛前中断。这条公开事实把调查推进到旅店目击者与钟楼后门两条路线。",
            None,
        )
    if clue_id == "clue.fog_harbor_unsent_message":
        return (
            "npc.fog_harbor.alan",
            revision_copy
            + "阿岚先核对时间，再从柜台取出林守潮未寄出的短信。短信提到第三声钟响与退潮时刻，"
            "并要求收信人核对第三夜旅店记录；她承认自己保管过相关材料，但没有替调查员解释真相。",
            SceneTransitionEffect(scene_id="scene.fog_harbor_inn"),
        )
    return (
        "npc.fog_harbor.alan",
        revision_copy
        + "继续核对阿岚的说法与旅店账册后，调查员发现第三夜登记页被刻意撕去，"
        "蓝色复写纸仍留下午夜后来客的压痕。账册缺口与钟声时间能够交叉核对，但尚未指认幕后人物。",
        SceneTransitionEffect(scene_id="scene.fog_harbor_bell_tower"),
    )
