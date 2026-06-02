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
    "public_action_summary",
    "public_response_summary",
    "scene_progression_tag",
    "scene_progression_tag_zh",
    "action_semantics_not_authoritative",
    "has_action_semantics",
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
) -> JsonObject:
    """Build public-safe, non-authoritative turn semantics for mock gameplay."""

    role = _normalize_actor_role(actor_role)
    profile = _profile_for_variant(variant)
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
        response_type = validate_keeper_response_type(
            _pick(profile.keeper_responses, index)
        )
        payload.update(
            {
                "keeper_response_type": response_type,
                "keeper_response_type_zh": KEEPER_RESPONSE_TYPE_ZH[response_type],
                "public_response_summary": (
                    f"KP 以{KEEPER_RESPONSE_TYPE_ZH[response_type]}回应，"
                    f"推进为{SCENE_PROGRESSION_TAG_ZH[scene_tag]}。"
                ),
            }
        )
        return payload

    intent = validate_action_intent(_pick(profile.player_intents, index))
    payload.update(
        {
            "action_intent": intent,
            "action_intent_zh": PLAYER_ACTION_INTENT_ZH[intent],
            "public_action_summary": (
                f"{actor_id} 采取{PLAYER_ACTION_INTENT_ZH[intent]}，"
                f"推进为{SCENE_PROGRESSION_TAG_ZH[scene_tag]}。"
            ),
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
                "public_response_summary": str(
                    semantics.get("public_response_summary") or ""
                ),
            }
        )
        return metadata
    metadata.update(
        {
            "action_intent": str(semantics.get("action_intent") or ""),
            "action_intent_zh": str(semantics.get("action_intent_zh") or ""),
            "public_action_summary": str(
                semantics.get("public_action_summary") or ""
            ),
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
    payload: JsonObject = {
        "has_action_semantics": bool(
            action_distribution or keeper_distribution or scene_distribution
        ),
        "action_intent_distribution": dict(sorted(action_distribution.items())),
        "keeper_response_distribution": dict(sorted(keeper_distribution.items())),
        "scene_progression_distribution": dict(sorted(scene_distribution.items())),
        "player_action_diversity_count": len(action_distribution),
        "scene_progression_count": len(scene_distribution),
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


def _pick(values: tuple[str, ...], index: int) -> str:
    return values[index % len(values)]


def _event_metadata(event: Any) -> Mapping[str, Any]:
    if isinstance(event, Mapping):
        if isinstance(event.get("metadata"), Mapping):
            return event["metadata"]
        return event
    metadata = getattr(event, "metadata", None)
    return metadata if isinstance(metadata, Mapping) else {}


def _int_value(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
