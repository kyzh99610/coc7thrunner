from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from coc_runner.application.ai_provider_contracts import AiTableRole, JsonObject
from coc_runner.application.ai_visible_summary import (
    MAX_LIST_FIELD_COUNT,
    MAX_LIST_ITEM_LENGTH,
    MAX_OWN_STATUS_LENGTH,
    MAX_SCENE_PRESSURE_LENGTH,
    MAX_SUMMARY_TEXT_LENGTH,
    AiVisibleSummary,
    AiVisibleSummaryPolicyViolation,
    VisibleSummaryPolicy,
)


_SUMMARY_TEXT_PART_LIMIT = 240
_TIMELINE_ITEM_LIMIT = 3
_VISIBLE_CLUE_LIMIT = 4

_FORBIDDEN_TEXT_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "keeper_operator_turn_snapshot",
    "source_index",
    "relation",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "chain-of-thought",
    "tool_call",
    "authoritative_apply",
    "mutate_state",
    "execute_directly",
    "approve_immediately",
    "approve immediately",
)


class AiVisibleSummaryContextLike(Protocol):
    role: AiTableRole | str
    actor_id: str | None
    state_version: int
    fingerprint: str
    context_payload: Mapping[str, Any]


@dataclass(frozen=True)
class AiVisibleSummaryBuildRequest:
    context: AiVisibleSummaryContextLike


@dataclass(frozen=True)
class AiVisibleSummaryBuildResult:
    is_valid: bool
    summary: AiVisibleSummary | None
    errors: list[AiVisibleSummaryPolicyViolation]
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "policy_decision": self.policy_decision,
            "summary_log_metadata": (
                self.summary.to_log_metadata() if self.summary is not None else None
            ),
        }


class AiVisibleSummaryBuilder:
    def __init__(self, policy: VisibleSummaryPolicy | None = None) -> None:
        self._policy = policy or VisibleSummaryPolicy()

    def build_from_context(
        self,
        context: AiVisibleSummaryContextLike,
    ) -> AiVisibleSummaryBuildResult:
        return self.build(AiVisibleSummaryBuildRequest(context=context))

    def build(self, request: AiVisibleSummaryBuildRequest) -> AiVisibleSummaryBuildResult:
        try:
            role = _coerce_role(request.context.role)
        except ValueError:
            return _invalid_build_result(
                code="invalid_context_role",
                message="Visible summary builder context role must be keeper or player.",
                field="role",
            )

        summary = (
            _build_keeper_summary(request.context)
            if role == AiTableRole.KEEPER
            else _build_player_summary(request.context)
        )
        validation = self._policy.validate(summary)
        return AiVisibleSummaryBuildResult(
            is_valid=validation.is_valid,
            summary=validation.normalized_summary,
            errors=validation.errors,
            policy_decision=validation.policy_decision,
        )


def _build_keeper_summary(context: AiVisibleSummaryContextLike) -> AiVisibleSummary:
    payload = _payload(context)
    scene = _mapping(payload.get("current_scene"))
    timeline = _timeline_items(payload.get("recent_visible_timeline"), role=AiTableRole.KEEPER)
    pending_review = _mapping(payload.get("pending_review_summary"))
    operator_snapshot = _mapping(payload.get("operator_snapshot_digest"))

    scene_sentence = _scene_sentence(scene)
    latest_event = timeline[0] if timeline else None
    pending_count = _int_value(pending_review.get("pending_review_count"))
    explicit_count = _int_value(pending_review.get("needs_explicit_approval_count"))

    summary_parts = [
        part
        for part in (
            scene_sentence,
            _npc_state_sentence(payload.get("npc_states")),
            f"最近可见事件：{latest_event}" if latest_event else None,
            _pending_review_sentence(pending_count, explicit_count),
        )
        if part
    ]
    summary_text = _join_parts(
        summary_parts,
        fallback="当前 KP 可见上下文足以生成一段人工审核用摘要，但没有更多可采纳的场景文本。",
        limit=MAX_SUMMARY_TEXT_LENGTH,
    )

    review_focus = _bounded_items(
        (
            _keeper_scene_focus(scene),
            _keeper_pending_focus(pending_count, explicit_count),
            _keeper_snapshot_focus(operator_snapshot),
        )
    )
    visible_risks = _bounded_items(
        (
            "确认可见边界后再反馈线索，避免提前揭示隐藏真相。",
            _keeper_consequence_risk(operator_snapshot),
        )
    )
    pending_decisions = _bounded_items(
        (
            "是否要求观察、侦查、聆听或灵感等检定。",
            "成功或失败时分别公开哪些玩家可见信息。",
            _keeper_review_decision(pending_count),
        )
    )
    suggested_checks = ("观察", "侦查", "聆听", "灵感")
    scene_pressure = _safe_text(_keeper_scene_pressure(scene), MAX_SCENE_PRESSURE_LENGTH)

    return AiVisibleSummary.build(
        role=AiTableRole.KEEPER,
        actor_id=None,
        state_version=context.state_version,
        context_fingerprint=context.fingerprint,
        summary_text=summary_text,
        review_focus=review_focus,
        visible_risks=visible_risks,
        pending_decisions=pending_decisions,
        suggested_checks=suggested_checks,
        scene_pressure=scene_pressure,
        source_scope=(
            "current_scene",
            "pending_review_summary",
            "recent_visible_timeline",
            "keeper_snapshot_digest",
        ),
        redaction_policy="keeper_role_scoped_context_only",
    )


def _build_player_summary(context: AiVisibleSummaryContextLike) -> AiVisibleSummary:
    payload = _payload(context)
    scene = _mapping(payload.get("current_scene"))
    timeline = _timeline_items(payload.get("recent_visible_timeline"), role=AiTableRole.PLAYER)
    own_character_state = _mapping(payload.get("own_character_state"))
    visible_clues = _visible_clue_items(payload.get("visible_clues"))
    own_status = _safe_text(
        _own_status_sentence(own_character_state),
        MAX_OWN_STATUS_LENGTH,
    )

    scene_sentence = _scene_sentence(scene)
    latest_event = timeline[0] if timeline else None
    summary_text = _join_parts(
        [
            part
            for part in (
                scene_sentence,
                _npc_state_sentence(payload.get("npc_states")),
                f"最近可见事件：{latest_event}" if latest_event else None,
                f"自身状态：{own_status}" if own_status else None,
            )
            if part
        ],
        fallback="当前调查员只有有限的玩家可见信息，适合先观察、询问或检查周围。",
        limit=MAX_SUMMARY_TEXT_LENGTH,
    )

    return AiVisibleSummary.build(
        role=AiTableRole.PLAYER,
        actor_id=context.actor_id,
        state_version=context.state_version,
        context_fingerprint=context.fingerprint,
        summary_text=summary_text,
        available_safe_intents=("observe", "ask", "inspect", "move"),
        visible_clues=visible_clues,
        own_status=own_status,
        recent_visible_events=tuple(timeline),
        source_scope=(
            "player_visible_context",
            "own_character_state",
            "recent_visible_timeline",
        ),
        redaction_policy="investigator_visible_context_only",
    )


def _coerce_role(value: AiTableRole | str) -> AiTableRole:
    if isinstance(value, AiTableRole):
        return value
    if isinstance(value, str):
        return AiTableRole(value)
    raise ValueError("Invalid AI table role.")


def _payload(context: AiVisibleSummaryContextLike) -> Mapping[str, Any]:
    value = getattr(context, "context_payload", {})
    return value if isinstance(value, Mapping) else {}


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _scene_sentence(scene: Mapping[str, Any]) -> str | None:
    title = _safe_text(scene.get("title"), 80)
    summary = _safe_text(scene.get("summary"), _SUMMARY_TEXT_PART_LIMIT)
    phase = _safe_text(scene.get("phase"), 40)
    parts = []
    if title:
        parts.append(f"当前场景：{title}")
    if phase:
        parts.append(f"阶段：{phase}")
    if summary:
        parts.append(summary)
    if not parts:
        return None
    return "；".join(parts)


def _npc_state_sentence(value: Any) -> str | None:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return None
    items: list[str] = []
    for npc in value:
        if not isinstance(npc, Mapping) or npc.get("known_to_investigators") is not True:
            continue
        name, stance = _safe_text(npc.get("name"), 40), _safe_text(npc.get("stance"), 100)
        if name and stance:
            items.append(f"{name}：{stance}（{'在场' if npc.get('present_in_scene') else '不在当前地点'}）")
        if len(items) == 4:
            break
    return "NPC 当前状态：" + "；".join(items) if items else None


def _timeline_items(value: Any, *, role: AiTableRole) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    items: list[str] = []
    for event in reversed(value):
        if not isinstance(event, Mapping):
            continue
        if role == AiTableRole.PLAYER and not _is_player_visible_scope(event.get("visibility_scope")):
            continue
        text = _safe_text(event.get("text"), MAX_LIST_ITEM_LENGTH)
        if text:
            items.append(text)
        if len(items) >= _TIMELINE_ITEM_LIMIT:
            break
    return tuple(items)


def _visible_clue_items(value: Any) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    clues: list[str] = []
    for clue in value:
        if isinstance(clue, Mapping):
            title = _safe_text(clue.get("title"), 80)
            text = _safe_text(clue.get("text"), MAX_LIST_ITEM_LENGTH)
            clue_text = _join_parts([item for item in (title, text) if item], fallback="")
        else:
            clue_text = _safe_text(clue, MAX_LIST_ITEM_LENGTH)
        if clue_text:
            clues.append(clue_text)
        if len(clues) >= _VISIBLE_CLUE_LIMIT:
            break
    return tuple(clues)


def _pending_review_sentence(pending_count: int, explicit_count: int) -> str | None:
    if pending_count <= 0:
        return "当前没有待审草稿。"
    if explicit_count > 0:
        return f"当前有 {pending_count} 个待审草稿，其中 {explicit_count} 个需要显式批准。"
    return f"当前有 {pending_count} 个待审草稿。"


def _keeper_scene_focus(scene: Mapping[str, Any]) -> str | None:
    title = _safe_text(scene.get("title"), 80)
    if title:
        return f"核对《{title}》中哪些可见要素可以公开反馈给玩家。"
    return "核对当前场景中哪些可见要素可以公开反馈给玩家。"


def _keeper_pending_focus(pending_count: int, explicit_count: int) -> str | None:
    if pending_count <= 0:
        return None
    if explicit_count > 0:
        return f"优先审查 {pending_count} 个待审草稿，尤其是需要显式批准的 {explicit_count} 个。"
    return f"审查 {pending_count} 个待审草稿的可见边界和风险。"


def _keeper_snapshot_focus(operator_snapshot: Mapping[str, Any]) -> str | None:
    actions = operator_snapshot.get("suggested_operator_next_actions")
    if isinstance(actions, Sequence) and not isinstance(actions, (str, bytes)) and actions:
        return "核对系统建议的下一步操作是否适合当前人工裁定。"
    return None


def _keeper_consequence_risk(operator_snapshot: Mapping[str, Any]) -> str | None:
    unresolved = _int_value(operator_snapshot.get("unresolved_consequence_count"))
    if unresolved > 0:
        return f"仍有 {unresolved} 个未结后果，裁定前先核对状态版本和玩家可见范围。"
    return None


def _keeper_review_decision(pending_count: int) -> str | None:
    if pending_count <= 0:
        return None
    return "待审草稿是否只应保留为人工审核建议，而不直接推进权威状态。"


def _keeper_scene_pressure(scene: Mapping[str, Any]) -> str | None:
    title = _safe_text(scene.get("title"), 80)
    summary = _safe_text(scene.get("summary"), 120)
    if title and summary:
        return f"围绕《{title}》的可见氛围保持张力，但不要直接推进遭遇。"
    if title:
        return f"围绕《{title}》保持可见氛围张力，但不要直接推进遭遇。"
    return None


def _own_status_sentence(character_state: Mapping[str, Any]) -> str | None:
    if not character_state:
        return None
    status_parts = []
    hp = character_state.get("current_hit_points")
    mp = character_state.get("current_magic_points")
    san = character_state.get("current_sanity")
    if isinstance(hp, int):
        status_parts.append(f"HP {hp}")
    if isinstance(mp, int):
        status_parts.append(f"MP {mp}")
    if isinstance(san, int):
        status_parts.append(f"SAN {san}")
    conditions = _safe_list(character_state.get("temporary_conditions"))
    effects = _safe_list(character_state.get("status_effects"))
    if conditions or effects:
        status_parts.append(f"状态：{'、'.join((*conditions, *effects))}")
    if character_state.get("heavy_wound_active") is True:
        status_parts.append("重伤")
    if character_state.get("is_unconscious") is True:
        status_parts.append("昏迷")
    if character_state.get("is_dying") is True:
        status_parts.append("濒死")
    if not status_parts:
        return None
    return "，".join(status_parts)


def _safe_list(value: Any) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    return _bounded_items(_safe_text(item, 40) for item in value)


def _bounded_items(items: Sequence[str | None] | Any) -> tuple[str, ...]:
    bounded: list[str] = []
    for item in items:
        text = _safe_text(item, MAX_LIST_ITEM_LENGTH)
        if text:
            bounded.append(text)
        if len(bounded) >= MAX_LIST_FIELD_COUNT:
            break
    return tuple(bounded)


def _join_parts(
    parts: Sequence[str],
    *,
    fallback: str,
    limit: int = MAX_LIST_ITEM_LENGTH,
) -> str:
    clean_parts = [
        part
        for part in (_safe_text(part, limit) for part in parts)
        if part
    ]
    if not clean_parts:
        return fallback
    joined = " ".join(clean_parts)
    if len(joined) <= limit:
        return joined
    return f"{joined[: limit - 1]}…"


def _safe_text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.split())
    if not normalized or _contains_forbidden_marker(normalized):
        return None
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[: limit - 1]}…"


def _contains_forbidden_marker(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in _FORBIDDEN_TEXT_MARKERS)


def _is_player_visible_scope(value: Any) -> bool:
    if value is None:
        return True
    if not isinstance(value, str):
        return False
    lowered = value.lower()
    if any(marker in lowered for marker in ("keeper", "kp", "secret", "private", "hidden")):
        return False
    return True


def _int_value(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(value, 0)
    return 0


def _invalid_build_result(
    *,
    code: str,
    message: str,
    field: str | None = None,
) -> AiVisibleSummaryBuildResult:
    return AiVisibleSummaryBuildResult(
        is_valid=False,
        summary=None,
        errors=[
            AiVisibleSummaryPolicyViolation(
                code=code,
                message=message,
                field=field,
            )
        ],
        policy_decision="reject",
    )
