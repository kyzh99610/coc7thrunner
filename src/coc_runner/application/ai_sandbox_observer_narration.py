from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any


JsonObject = dict[str, Any]

SPECTATOR_READABLE = "spectator-readable"
SPECTATOR_BASIC = "spectator-basic"
SPECTATOR_TOO_MECHANICAL = "spectator-too-mechanical"
SPECTATOR_NEEDS_NARRATION_HARDENING = "spectator-needs-narration-hardening"

FORBIDDEN_OBSERVER_NARRATION_MARKERS = (
    "raw_context",
    "raw_provider_body",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)


def build_observer_narration(run_payload: Mapping[str, Any]) -> JsonObject:
    round_beats = _round_observer_beats(run_payload)
    investigator_actions = _highlighted_investigator_actions(run_payload)
    npc_moments = _highlighted_npc_claim_moments(run_payload)
    clue_moments = _highlighted_clue_graph_moments(run_payload)
    next_hook = _next_scene_hook(run_payload, round_beats)
    label = _spectator_readability_label(
        round_beats=round_beats,
        investigator_actions=investigator_actions,
        npc_moments=npc_moments,
        clue_moments=clue_moments,
        next_hook=next_hook,
    )
    summary_zh = _summary_zh(
        run_payload,
        label=label,
        round_beats=round_beats,
        npc_moments=npc_moments,
        clue_moments=clue_moments,
        next_hook=next_hook,
    )
    summary = _summary_en(
        run_payload,
        label=label,
        round_beats=round_beats,
        npc_moments=npc_moments,
        clue_moments=clue_moments,
        next_hook=next_hook,
    )
    return {
        "observer_narration_summary": summary,
        "observer_narration_summary_zh": summary_zh,
        "round_observer_beats": round_beats,
        "highlighted_investigator_actions": investigator_actions,
        "highlighted_npc_claim_moments": npc_moments,
        "highlighted_clue_graph_moments": clue_moments,
        "next_scene_hook": next_hook,
        "spectator_readability_label": label,
        "public_safe": True,
        "not_authoritative": True,
    }


def _round_observer_beats(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    rows = _list(run_payload.get("round_battle_logs"))
    beats: list[JsonObject] = []
    for row in rows[:5]:
        mapping = _mapping(row)
        round_index = _int(mapping.get("round_index"))
        beat_zh = _safe_text(mapping.get("round_battle_log_summary_zh"))
        beat = _safe_text(mapping.get("round_battle_log_summary"))
        key_actions = [
            _safe_text(item)
            for item in _list(mapping.get("round_key_actions"))
            if _safe_text(item)
        ][:5]
        next_hook = _safe_text(mapping.get("round_next_hook"))
        next_hook_zh = _safe_text(mapping.get("round_next_hook_zh"))
        if beat_zh or beat or key_actions:
            beats.append(
                {
                    "round_index": round_index,
                    "beat": beat,
                    "beat_zh": beat_zh,
                    "key_actions": key_actions,
                    "next_hook": next_hook,
                    "next_hook_zh": next_hook_zh,
                }
            )
    if beats:
        return beats
    return _timeline_fallback_beats(run_payload)


def _timeline_fallback_beats(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    grouped: dict[int, list[str]] = {}
    for event in _list(run_payload.get("timeline")):
        mapping = _mapping(event)
        round_index = _int(mapping.get("round_index"))
        summary = _safe_text(
            mapping.get("turn_readable_summary_zh")
            or mapping.get("turn_readable_summary")
            or mapping.get("public_action_summary")
            or mapping.get("public_response_summary")
        )
        if round_index and summary:
            grouped.setdefault(round_index, []).append(summary)
    return [
        {
            "round_index": round_index,
            "beat": " / ".join(items[:3]),
            "beat_zh": " / ".join(items[:3]),
            "key_actions": [],
            "next_hook": "",
            "next_hook_zh": "",
        }
        for round_index, items in sorted(grouped.items())[:5]
    ]


def _highlighted_investigator_actions(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    highlights: list[JsonObject] = []
    for event in _list(run_payload.get("timeline")):
        mapping = _mapping(event)
        if _safe_text(mapping.get("actor_role")) != "player":
            continue
        actor_id = _safe_text(mapping.get("actor_id"))
        action = _safe_text(mapping.get("action_intent"))
        action_zh = _safe_text(mapping.get("action_intent_zh"))
        summary = _safe_text(
            mapping.get("turn_readable_summary_zh")
            or mapping.get("public_action_summary")
            or mapping.get("turn_readable_summary")
        )
        if actor_id and (action or summary):
            highlights.append(
                {
                    "round_index": _int(mapping.get("round_index")),
                    "actor_id": actor_id,
                    "action_intent": action,
                    "action_intent_zh": action_zh,
                    "summary": summary,
                    "scene_progression_tag": _safe_text(
                        mapping.get("scene_progression_tag")
                    ),
                    "scene_progression_tag_zh": _safe_text(
                        mapping.get("scene_progression_tag_zh")
                    ),
                }
            )
        if len(highlights) >= 4:
            break
    return highlights


def _highlighted_npc_claim_moments(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    memory = _mapping(run_payload.get("npc_claim_memory"))
    moments: list[JsonObject] = []
    for claim in _list(memory.get("npc_claim_threads"))[:4]:
        mapping = _mapping(claim)
        summary = _safe_text(
            mapping.get("claim_summary_zh") or mapping.get("claim_summary")
        )
        npc_name = _safe_text(mapping.get("npc_display_name"))
        if summary or npc_name:
            moments.append(
                {
                    "round_index": _int(mapping.get("source_round")),
                    "npc_display_name": npc_name,
                    "claim_status": _safe_text(mapping.get("claim_status")),
                    "claim_status_zh": _safe_text(mapping.get("claim_status_zh")),
                    "summary": summary,
                    "related_clue": _safe_text(mapping.get("related_clue")),
                }
            )
    return moments


def _highlighted_clue_graph_moments(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    graph = _mapping(run_payload.get("clue_graph_consistency"))
    moments: list[JsonObject] = []
    for edge in _list(graph.get("clue_edges"))[:4]:
        mapping = _mapping(edge)
        summary = _safe_text(
            mapping.get("relation_summary_zh") or mapping.get("relation_summary")
        )
        relation_type = _safe_text(mapping.get("relation_type"))
        if summary or relation_type:
            moments.append(
                {
                    "round_index": _int(mapping.get("source_round")),
                    "relation_type": relation_type,
                    "summary": summary,
                    "from_clue_id": _safe_text(mapping.get("from_clue_id")),
                    "to_target_type": _safe_text(mapping.get("to_target_type")),
                }
            )
    if moments:
        return moments
    for node in _list(graph.get("clue_nodes"))[:3]:
        mapping = _mapping(node)
        label = _safe_text(
            mapping.get("clue_label_zh")
            or mapping.get("clue_label")
            or mapping.get("clue_id")
        )
        if label:
            moments.append(
                {
                    "round_index": _int(mapping.get("source_round")),
                    "relation_type": "clue_node",
                    "summary": label,
                    "from_clue_id": _safe_text(mapping.get("clue_id")),
                    "to_target_type": "clue",
                }
            )
    return moments


def _next_scene_hook(
    run_payload: Mapping[str, Any],
    round_beats: Sequence[Mapping[str, Any]],
) -> str:
    for beat in reversed(tuple(round_beats)):
        hook = _safe_text(beat.get("next_hook_zh") or beat.get("next_hook"))
        if hook:
            return hook
    battle_log = _mapping(run_payload.get("battle_log_summary"))
    for row in reversed(_list(battle_log.get("rounds"))):
        hook = _safe_text(
            _mapping(row).get("round_next_hook_zh")
            or _mapping(row).get("round_next_hook")
        )
        if hook:
            return hook
    return "下一幕继续追问关键证词，并把线索图中仍未解释的关系补上。"


def _spectator_readability_label(
    *,
    round_beats: Sequence[Any],
    investigator_actions: Sequence[Any],
    npc_moments: Sequence[Any],
    clue_moments: Sequence[Any],
    next_hook: str,
) -> str:
    score = 0
    if len(round_beats) >= 2:
        score += 2
    elif round_beats:
        score += 1
    if investigator_actions:
        score += 1
    if npc_moments:
        score += 1
    if clue_moments:
        score += 1
    if next_hook:
        score += 1
    if score >= 6:
        return SPECTATOR_READABLE
    if score >= 3:
        return SPECTATOR_BASIC
    if score >= 1:
        return SPECTATOR_TOO_MECHANICAL
    return SPECTATOR_NEEDS_NARRATION_HARDENING


def _summary_zh(
    run_payload: Mapping[str, Any],
    *,
    label: str,
    round_beats: Sequence[Mapping[str, Any]],
    npc_moments: Sequence[Mapping[str, Any]],
    clue_moments: Sequence[Mapping[str, Any]],
    next_hook: str,
) -> str:
    variant = _safe_text(run_payload.get("variant")) or "unknown-variant"
    rounds = len(round_beats)
    npc_name = _safe_text(npc_moments[0].get("npc_display_name")) if npc_moments else "关键 NPC"
    clue_relation = (
        _safe_text(clue_moments[0].get("relation_type")) if clue_moments else "线索关系"
    )
    return (
        f"这场 {variant} 塞博斗蛐蛐已有 {rounds} 个可读回合节拍；"
        f"调查员行动、{npc_name} 的说法追问、以及 {clue_relation} 线索推进都进入观战摘要。"
        f"下一幕悬念：{next_hook} 观战可读性={label}。"
    )


def _summary_en(
    run_payload: Mapping[str, Any],
    *,
    label: str,
    round_beats: Sequence[Mapping[str, Any]],
    npc_moments: Sequence[Mapping[str, Any]],
    clue_moments: Sequence[Mapping[str, Any]],
    next_hook: str,
) -> str:
    variant = _safe_text(run_payload.get("variant")) or "unknown-variant"
    rounds = len(round_beats)
    npc_name = _safe_text(npc_moments[0].get("npc_display_name")) if npc_moments else "a key NPC"
    clue_relation = (
        _safe_text(clue_moments[0].get("relation_type")) if clue_moments else "a clue relation"
    )
    return (
        f"{variant} has {rounds} spectator-readable round beats. Investigator actions, "
        f"{npc_name}'s claim pressure, and {clue_relation} clue movement are visible. "
        f"Next scene hook: {next_hook} Spectator readability={label}."
    )


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    try:
        return int(float(text)) if text else 0
    except ValueError:
        return 0


def _safe_text(value: Any) -> str:
    text = str(value or "").strip().replace("\r", " ").replace("\n", " ")
    text = " ".join(text.split())
    if _contains_forbidden_marker(text):
        return ""
    return text[:420]


def _contains_forbidden_marker(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    return any(marker in text for marker in FORBIDDEN_OBSERVER_NARRATION_MARKERS)
