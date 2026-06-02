from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint


JsonObject = dict[str, Any]

PLAYER_ACTION_INTENTS = (
    "ask_npc",
    "inspect_scene",
    "inspect_object",
    "cross_check_clue",
    "move_to_location",
    "assist_ally",
    "research_archive",
    "test_hypothesis",
    "avoid_danger",
    "press_for_truth",
)

KEEPER_RESPONSE_TYPES = (
    "frame_scene",
    "answer_question",
    "reveal_clue",
    "complicate_clue",
    "shift_npc_reaction",
    "raise_pressure",
    "call_for_rule_cue",
    "close_round",
)

SCENE_PROGRESSION_TAGS = (
    "opening_hook",
    "testimony_collected",
    "object_examined",
    "evidence_linked",
    "location_changed",
    "npc_pressure_changed",
    "danger_escalated",
    "clue_progressed",
    "adjudication_needed",
    "round_stabilized",
)

PLAYER_ACTION_INTENT_ZH = {
    "ask_npc": "询问 NPC",
    "inspect_scene": "调查现场",
    "inspect_object": "检查物件",
    "cross_check_clue": "交叉验证线索",
    "move_to_location": "移动到地点",
    "assist_ally": "协助同伴",
    "research_archive": "查阅档案",
    "test_hypothesis": "验证假设",
    "avoid_danger": "规避危险",
    "press_for_truth": "追问真相",
}

KEEPER_RESPONSE_TYPE_ZH = {
    "frame_scene": "铺设场景",
    "answer_question": "回答问题",
    "reveal_clue": "揭示线索",
    "complicate_clue": "复杂化线索",
    "shift_npc_reaction": "改变 NPC 反应",
    "raise_pressure": "提升压力",
    "call_for_rule_cue": "触发规则提示",
    "close_round": "收束本轮",
}

SCENE_PROGRESSION_TAG_ZH = {
    "opening_hook": "开场钩子",
    "testimony_collected": "取得证词",
    "object_examined": "检查物件",
    "evidence_linked": "证据串联",
    "location_changed": "地点切换",
    "npc_pressure_changed": "NPC 压力变化",
    "danger_escalated": "危险升级",
    "clue_progressed": "线索推进",
    "adjudication_needed": "需要裁定",
    "round_stabilized": "本轮稳定",
}

ACTION_SEMANTIC_METADATA_KEYS = {
    "actor_role",
    "action_intent",
    "action_intent_zh",
    "keeper_response_type",
    "keeper_response_type_zh",
    "action_choice_reason",
    "action_choice_reason_zh",
    "keeper_response_reason",
    "keeper_response_reason_zh",
    "public_action_summary",
    "public_response_summary",
    "scene_progression_tag",
    "scene_progression_tag_zh",
    "action_semantics_not_authoritative",
    "has_action_semantics",
    "variant_action_profile_match",
    "previous_turn_link_present",
}

KEEPER_RESPONSE_BY_PLAYER_ACTION: Mapping[str, tuple[str, ...]] = {
    "ask_npc": ("answer_question", "shift_npc_reaction"),
    "inspect_scene": ("reveal_clue", "complicate_clue"),
    "inspect_object": ("reveal_clue", "complicate_clue"),
    "cross_check_clue": ("reveal_clue", "complicate_clue"),
    "move_to_location": ("frame_scene", "raise_pressure"),
    "assist_ally": ("answer_question", "close_round"),
    "research_archive": ("reveal_clue", "complicate_clue"),
    "test_hypothesis": ("complicate_clue", "reveal_clue"),
    "avoid_danger": ("raise_pressure", "close_round"),
    "press_for_truth": ("shift_npc_reaction", "raise_pressure"),
}

PLAYER_ACTION_BY_PREVIOUS_KP_RESPONSE: Mapping[str, tuple[str, ...]] = {
    "frame_scene": ("inspect_scene", "ask_npc", "move_to_location"),
    "answer_question": ("cross_check_clue", "press_for_truth", "ask_npc"),
    "reveal_clue": ("cross_check_clue", "inspect_object", "test_hypothesis"),
    "complicate_clue": ("test_hypothesis", "cross_check_clue", "research_archive"),
    "shift_npc_reaction": ("press_for_truth", "ask_npc"),
    "raise_pressure": ("avoid_danger", "move_to_location", "press_for_truth"),
    "call_for_rule_cue": ("test_hypothesis", "assist_ally", "avoid_danger"),
    "close_round": ("cross_check_clue", "inspect_scene", "move_to_location"),
}

PLAYER_ACTION_BY_PREVIOUS_SCENE_TAG: Mapping[str, tuple[str, ...]] = {
    "opening_hook": ("inspect_scene", "ask_npc", "move_to_location"),
    "testimony_collected": ("press_for_truth", "cross_check_clue"),
    "object_examined": ("cross_check_clue", "test_hypothesis", "research_archive"),
    "evidence_linked": ("test_hypothesis", "cross_check_clue"),
    "location_changed": ("inspect_scene", "ask_npc", "avoid_danger"),
    "npc_pressure_changed": ("press_for_truth", "ask_npc"),
    "danger_escalated": ("avoid_danger", "move_to_location", "assist_ally"),
    "clue_progressed": ("cross_check_clue", "test_hypothesis", "inspect_object"),
    "adjudication_needed": ("assist_ally", "test_hypothesis"),
    "round_stabilized": ("cross_check_clue", "inspect_scene", "move_to_location"),
}


@dataclass(frozen=True)
class _VariantActionProfile:
    player_intents: tuple[str, ...]
    keeper_responses: tuple[str, ...]
    scene_tags: tuple[str, ...]


_VARIANT_PROFILES: Mapping[str, _VariantActionProfile] = {
    "fog-hotel": _VariantActionProfile(
        player_intents=(
            "ask_npc",
            "inspect_scene",
            "press_for_truth",
            "ask_npc",
            "inspect_scene",
            "cross_check_clue",
        ),
        keeper_responses=(
            "frame_scene",
            "answer_question",
            "shift_npc_reaction",
            "reveal_clue",
            "raise_pressure",
            "close_round",
        ),
        scene_tags=(
            "opening_hook",
            "testimony_collected",
            "npc_pressure_changed",
            "clue_progressed",
            "testimony_collected",
            "round_stabilized",
        ),
    ),
    "locked-museum": _VariantActionProfile(
        player_intents=(
            "inspect_object",
            "research_archive",
            "cross_check_clue",
            "test_hypothesis",
            "inspect_object",
            "assist_ally",
        ),
        keeper_responses=(
            "frame_scene",
            "answer_question",
            "complicate_clue",
            "call_for_rule_cue",
            "close_round",
            "reveal_clue",
        ),
        scene_tags=(
            "opening_hook",
            "object_examined",
            "evidence_linked",
            "clue_progressed",
            "object_examined",
            "round_stabilized",
        ),
    ),
    "midnight-train": _VariantActionProfile(
        player_intents=(
            "move_to_location",
            "ask_npc",
            "avoid_danger",
            "press_for_truth",
            "move_to_location",
            "assist_ally",
        ),
        keeper_responses=(
            "frame_scene",
            "raise_pressure",
            "shift_npc_reaction",
            "call_for_rule_cue",
            "answer_question",
            "close_round",
        ),
        scene_tags=(
            "opening_hook",
            "location_changed",
            "danger_escalated",
            "npc_pressure_changed",
            "clue_progressed",
            "round_stabilized",
        ),
    ),
}


def validate_action_intent(value: str) -> str:
    intent = str(value or "").strip()
    if intent not in PLAYER_ACTION_INTENTS:
        raise ValueError(f"Unsupported player action intent: {value}")
    return intent


def validate_keeper_response_type(value: str) -> str:
    response_type = str(value or "").strip()
    if response_type not in KEEPER_RESPONSE_TYPES:
        raise ValueError(f"Unsupported keeper response type: {value}")
    return response_type


def validate_scene_progression_tag(value: str) -> str:
    tag = str(value or "").strip()
    if tag not in SCENE_PROGRESSION_TAGS:
        raise ValueError(f"Unsupported scene progression tag: {value}")
    return tag


def build_turn_action_semantics(
    *,
    actor_id: str,
    actor_role: str,
    actor_order: int,
    round_index: int,
    variant: str,
    prior_events: Sequence[Any] = (),
) -> JsonObject:
    """Build public-safe, non-authoritative turn semantics for mock gameplay."""

    role = _normalize_actor_role(actor_role)
    profile = _profile_for_variant(variant)
    prior_rows = [_event_metadata(event) for event in prior_events]
    index = max(0, (int(round_index) - 1) * 5 + int(actor_order))
    scene_tag = validate_scene_progression_tag(_pick(profile.scene_tags, index))
    payload: JsonObject = {
        "actor_id": str(actor_id),
        "actor_role": role,
        "scene_progression_tag": scene_tag,
        "scene_progression_tag_zh": SCENE_PROGRESSION_TAG_ZH[scene_tag],
        "not_authoritative": True,
    }
    if role == "keeper":
        response_type, linked_action = _choose_keeper_response(
            profile=profile,
            index=index,
            prior_rows=prior_rows,
        )
        response_zh = KEEPER_RESPONSE_TYPE_ZH[response_type]
        reason, reason_zh = _keeper_reason(response_type, linked_action)
        payload.update(
            {
                "keeper_response_type": response_type,
                "keeper_response_type_zh": response_zh,
                "keeper_response_reason": reason,
                "keeper_response_reason_zh": reason_zh,
                "public_response_summary": (
                    f"KP 以{response_zh}回应，"
                    f"推进为{SCENE_PROGRESSION_TAG_ZH[scene_tag]}。"
                ),
                "variant_action_profile_match": response_type in profile.keeper_responses,
                "previous_turn_link_present": bool(linked_action),
            }
        )
        return payload

    intent, linked_response, linked_scene = _choose_player_action(
        actor_id=str(actor_id),
        profile=profile,
        index=index,
        prior_rows=prior_rows,
    )
    intent_zh = PLAYER_ACTION_INTENT_ZH[intent]
    reason, reason_zh = _player_reason(
        intent=intent,
        linked_response=linked_response,
        linked_scene=linked_scene,
        variant=str(variant),
    )
    payload.update(
        {
            "action_intent": intent,
            "action_intent_zh": intent_zh,
            "action_choice_reason": reason,
            "action_choice_reason_zh": reason_zh,
            "public_action_summary": (
                f"{actor_id} 采取{intent_zh}，"
                f"推进为{SCENE_PROGRESSION_TAG_ZH[scene_tag]}。"
            ),
            "variant_action_profile_match": intent in profile.player_intents,
            "previous_turn_link_present": bool(linked_response or linked_scene),
        }
    )
    return payload


def turn_action_semantics_metadata(semantics: Mapping[str, Any]) -> Mapping[str, str]:
    metadata: dict[str, str] = {
        "actor_role": str(semantics.get("actor_role") or ""),
        "scene_progression_tag": str(semantics.get("scene_progression_tag") or ""),
        "scene_progression_tag_zh": str(semantics.get("scene_progression_tag_zh") or ""),
        "action_semantics_not_authoritative": "true",
        "has_action_semantics": "true",
    }
    if semantics.get("actor_role") == "keeper":
        metadata.update(
            {
                "keeper_response_type": str(
                    semantics.get("keeper_response_type") or ""
                ),
                "keeper_response_type_zh": str(
                    semantics.get("keeper_response_type_zh") or ""
                ),
                "keeper_response_reason": str(
                    semantics.get("keeper_response_reason") or ""
                ),
                "keeper_response_reason_zh": str(
                    semantics.get("keeper_response_reason_zh") or ""
                ),
                "public_response_summary": str(
                    semantics.get("public_response_summary") or ""
                ),
                "variant_action_profile_match": str(
                    bool(semantics.get("variant_action_profile_match"))
                ).lower(),
                "previous_turn_link_present": str(
                    bool(semantics.get("previous_turn_link_present"))
                ).lower(),
            }
        )
        return metadata
    metadata.update(
        {
            "action_intent": str(semantics.get("action_intent") or ""),
            "action_intent_zh": str(semantics.get("action_intent_zh") or ""),
            "action_choice_reason": str(
                semantics.get("action_choice_reason") or ""
            ),
            "action_choice_reason_zh": str(
                semantics.get("action_choice_reason_zh") or ""
            ),
            "public_action_summary": str(
                semantics.get("public_action_summary") or ""
            ),
            "variant_action_profile_match": str(
                bool(semantics.get("variant_action_profile_match"))
            ).lower(),
            "previous_turn_link_present": str(
                bool(semantics.get("previous_turn_link_present"))
            ).lower(),
        }
    )
    return metadata


def summarize_action_semantics(events: Sequence[Any]) -> JsonObject:
    rows = [_event_metadata(event) for event in events]
    action_distribution = Counter(
        row["action_intent"] for row in rows if row.get("action_intent")
    )
    keeper_distribution = Counter(
        row["keeper_response_type"] for row in rows if row.get("keeper_response_type")
    )
    scene_distribution = Counter(
        row["scene_progression_tag"] for row in rows if row.get("scene_progression_tag")
    )
    player_rows = [row for row in rows if row.get("action_intent")]
    repetition_count = _action_repetition_count(player_rows)
    player_action_count = len(player_rows)
    diversity_score = (
        round((len(action_distribution) / player_action_count) * 100)
        if player_action_count
        else 0
    )
    profile_match_count = sum(
        1
        for row in rows
        if _bool_metadata(row.get("variant_action_profile_match"))
    )
    linked_count = sum(
        1 for row in rows if _bool_metadata(row.get("previous_turn_link_present"))
    )
    semantic_turn_count = sum(
        1
        for row in rows
        if row.get("action_intent") or row.get("keeper_response_type")
    )
    coherence_score = (
        round(((profile_match_count + linked_count) / (semantic_turn_count * 2)) * 100)
        if semantic_turn_count
        else 0
    )
    payload: JsonObject = {
        "has_action_semantics": bool(
            action_distribution or keeper_distribution or scene_distribution
        ),
        "action_intent_distribution": dict(sorted(action_distribution.items())),
        "keeper_response_distribution": dict(sorted(keeper_distribution.items())),
        "scene_progression_distribution": dict(sorted(scene_distribution.items())),
        "player_action_diversity_count": len(action_distribution),
        "scene_progression_count": len(scene_distribution),
        "action_repetition_count": repetition_count,
        "action_diversity_score": diversity_score,
        "action_coherence_score": coherence_score,
        "variant_action_profile_match": profile_match_count == semantic_turn_count
        if semantic_turn_count
        else False,
        "previous_turn_link_present": linked_count > 0,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }
    payload["action_semantics_fingerprint"] = stable_fingerprint(payload)
    return payload


def top_distribution_labels(
    distribution: Mapping[str, Any],
    *,
    limit: int = 3,
) -> tuple[str, ...]:
    pairs = sorted(
        ((str(key), _int_value(value)) for key, value in distribution.items()),
        key=lambda item: (-item[1], item[0]),
    )
    return tuple(key for key, count in pairs[:limit] if count > 0)


def _normalize_actor_role(value: str) -> str:
    role = str(value or "").strip().casefold()
    if role in {"keeper", "kp"}:
        return "keeper"
    return "player"


def _profile_for_variant(variant: str) -> _VariantActionProfile:
    return _VARIANT_PROFILES.get(
        str(variant or "").strip().casefold(),
        _VARIANT_PROFILES["fog-hotel"],
    )


def _choose_player_action(
    *,
    actor_id: str,
    profile: _VariantActionProfile,
    index: int,
    prior_rows: Sequence[Mapping[str, Any]],
) -> tuple[str, str, str]:
    base = validate_action_intent(_pick(profile.player_intents, index))
    previous_actor_intent = _previous_actor_action(prior_rows, actor_id)
    previous_keeper = _previous_keeper_row(prior_rows)
    linked_response = str(previous_keeper.get("keeper_response_type") or "")
    linked_scene = str(previous_keeper.get("scene_progression_tag") or "")
    candidates = _linked_player_candidates(linked_response, linked_scene, profile)
    for candidate in (base, *candidates, *profile.player_intents):
        intent = validate_action_intent(candidate)
        if intent != previous_actor_intent:
            return intent, linked_response, linked_scene
    return base, linked_response, linked_scene


def _choose_keeper_response(
    *,
    profile: _VariantActionProfile,
    index: int,
    prior_rows: Sequence[Mapping[str, Any]],
) -> tuple[str, str]:
    previous_player = _previous_player_row(prior_rows)
    linked_action = str(previous_player.get("action_intent") or "")
    for candidate in (
        *KEEPER_RESPONSE_BY_PLAYER_ACTION.get(linked_action, ()),
        _pick(profile.keeper_responses, index),
        *profile.keeper_responses,
    ):
        response_type = validate_keeper_response_type(candidate)
        if response_type in profile.keeper_responses or linked_action:
            return response_type, linked_action
    return validate_keeper_response_type(_pick(profile.keeper_responses, index)), ""


def _linked_player_candidates(
    keeper_response: str,
    scene_tag: str,
    profile: _VariantActionProfile,
) -> tuple[str, ...]:
    preferred = (
        *PLAYER_ACTION_BY_PREVIOUS_KP_RESPONSE.get(keeper_response, ()),
        *PLAYER_ACTION_BY_PREVIOUS_SCENE_TAG.get(scene_tag, ()),
        *profile.player_intents,
    )
    seen: set[str] = set()
    ordered: list[str] = []
    for candidate in preferred:
        if candidate in PLAYER_ACTION_INTENTS and candidate not in seen:
            seen.add(candidate)
            ordered.append(candidate)
    return tuple(ordered)


def _player_reason(
    *,
    intent: str,
    linked_response: str,
    linked_scene: str,
    variant: str,
) -> tuple[str, str]:
    if linked_response:
        return (
            f"Responds to prior KP response {linked_response} with {intent}.",
            f"承接上一段 KP 回应 {KEEPER_RESPONSE_TYPE_ZH.get(linked_response, linked_response)}，选择{PLAYER_ACTION_INTENT_ZH[intent]}。",
        )
    if linked_scene:
        return (
            f"Follows prior scene tag {linked_scene} with {intent}.",
            f"根据上一段场景推进 {SCENE_PROGRESSION_TAG_ZH.get(linked_scene, linked_scene)}，选择{PLAYER_ACTION_INTENT_ZH[intent]}。",
        )
    return (
        f"Uses {variant} action profile to start with {intent}.",
        f"按照 {variant} 的行动风格，选择{PLAYER_ACTION_INTENT_ZH[intent]}开局。",
    )


def _keeper_reason(response_type: str, linked_action: str) -> tuple[str, str]:
    if linked_action:
        return (
            f"Responds to prior PL action {linked_action} with {response_type}.",
            f"回应上一段 PL 行动 {PLAYER_ACTION_INTENT_ZH.get(linked_action, linked_action)}，选择{KEEPER_RESPONSE_TYPE_ZH[response_type]}。",
        )
    return (
        f"Frames the current round with {response_type}.",
        f"用{KEEPER_RESPONSE_TYPE_ZH[response_type]}铺开或收束当前回合。",
    )


def _previous_actor_action(
    prior_rows: Sequence[Mapping[str, Any]],
    actor_id: str,
) -> str:
    for row in reversed(prior_rows):
        if row.get("actor_id") == actor_id and row.get("action_intent"):
            return str(row["action_intent"])
    return ""


def _previous_keeper_row(prior_rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    for row in reversed(prior_rows):
        if row.get("actor_role") == "keeper" or row.get("keeper_response_type"):
            return row
    return {}


def _previous_player_row(prior_rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    for row in reversed(prior_rows):
        if row.get("actor_role") == "player" or row.get("action_intent"):
            return row
    return {}


def _action_repetition_count(player_rows: Sequence[Mapping[str, Any]]) -> int:
    last_by_actor: dict[str, str] = {}
    count = 0
    for row in player_rows:
        actor_id = str(row.get("actor_id") or "")
        intent = str(row.get("action_intent") or "")
        if actor_id and intent and last_by_actor.get(actor_id) == intent:
            count += 1
        if actor_id and intent:
            last_by_actor[actor_id] = intent
    return count


def _bool_metadata(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().casefold() == "true"


def _pick(values: tuple[str, ...], index: int) -> str:
    return values[index % len(values)]


def _event_metadata(event: Any) -> Mapping[str, Any]:
    if isinstance(event, Mapping):
        if isinstance(event.get("metadata"), Mapping):
            return {**event["metadata"], "actor_id": event.get("actor_id")}
        return event
    metadata = getattr(event, "metadata", None)
    if isinstance(metadata, Mapping):
        return {**metadata, "actor_id": getattr(event, "actor_id", None)}
    return {}


def _int_value(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
