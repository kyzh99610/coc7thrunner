from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any


JsonObject = dict[str, Any]

SPECTATOR_READABLE = "spectator-readable"
SPECTATOR_BASIC = "spectator-basic"
SPECTATOR_TOO_MECHANICAL = "spectator-too-mechanical"
SPECTATOR_NEEDS_NARRATION_HARDENING = "spectator-needs-narration-hardening"
SPECTATOR_PROSE_RICH = "spectator-prose-rich"
SPECTATOR_PROSE_READABLE = "spectator-readable"
SPECTATOR_TEMPLATE_LIGHT = "spectator-template-light"
SPECTATOR_TOO_TEMPLATE = "spectator-too-template"

TEMPLATE_PHRASES = (
    "简短公开原因",
    "简短公开总结",
    "brief public reason",
    "brief public summary",
    "Reason chain:",
    "行动原因：",
    "KP 回应原因：",
)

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
    prose_summary_zh = _observer_prose_summary_zh(
        run_payload,
        round_beats=round_beats,
        investigator_actions=investigator_actions,
        npc_moments=npc_moments,
        clue_moments=clue_moments,
        next_hook=next_hook,
    )
    prose_summary = _observer_prose_summary_en(
        run_payload,
        round_beats=round_beats,
        investigator_actions=investigator_actions,
        npc_moments=npc_moments,
        clue_moments=clue_moments,
        next_hook=next_hook,
    )
    prose_quality = spectator_prose_quality_label(
        "\n".join((prose_summary_zh, prose_summary)),
        has_public_context=bool(investigator_actions and (npc_moments or clue_moments)),
    )
    return {
        "observer_narration_summary": summary,
        "observer_narration_summary_zh": summary_zh,
        "observer_prose_summary": prose_summary,
        "observer_prose_summary_zh": prose_summary_zh,
        "round_observer_beats": round_beats,
        "highlighted_investigator_actions": investigator_actions,
        "highlighted_npc_claim_moments": npc_moments,
        "highlighted_clue_graph_moments": clue_moments,
        "next_scene_hook": next_hook,
        "spectator_readability_label": label,
        "spectator_prose_quality_label": prose_quality,
        "public_safe": True,
        "not_authoritative": True,
    }


def detect_template_phrases(text: Any) -> tuple[str, ...]:
    rendered = str(text or "")
    hits = [phrase for phrase in TEMPLATE_PHRASES if phrase in rendered]
    repeated_clue_phrases = (
        "线索推进，线索推进",
        "线索推进、线索推进",
        "线索推进。线索推进",
    )
    if any(phrase in rendered for phrase in repeated_clue_phrases):
        hits.append("repeated_线索推进")
    return tuple(dict.fromkeys(hits))


def polish_public_action_reason(
    reason: Any,
    *,
    actor: str = "",
    action: str = "",
    scene_context: str = "",
) -> str:
    clean_reason = _remove_template_phrases(_safe_text(reason))
    if clean_reason and not detect_template_phrases(clean_reason):
        return clean_reason
    actor_text = _safe_text(actor) or "调查员"
    action_text = _safe_text(action) or "继续调查"
    context = _safe_text(scene_context) or "证词、现场物证和公开线索"
    return f"{actor_text} 选择{action_text}，把{context}放到同一条公开线索链里核对。"


def build_scene_recap_sentence(
    beat: Mapping[str, Any],
    npc_claims: Sequence[Mapping[str, Any]] = (),
    clue_moments: Sequence[Mapping[str, Any]] = (),
) -> str:
    mapping = _mapping(beat)
    round_index = _int(mapping.get("round_index"))
    key_actions = [
        _safe_text(item)
        for item in _list(mapping.get("key_actions"))
        if _safe_text(item)
    ][:3]
    action_text = "、".join(key_actions) if key_actions else "调查员的追问"
    npc_context = _npc_context(npc_claims)
    clue_context = _clue_context(clue_moments)
    prefix = f"第 {round_index} 轮" if round_index else "这一轮"
    sentence = (
        f"{prefix}里，{action_text}把{npc_context}和{clue_context}并排摆到观众面前。"
    )
    return _polish_public_text(sentence)


def build_next_hook_from_public_questions(open_questions: Sequence[Any]) -> str:
    for item in open_questions:
        if isinstance(item, Mapping):
            text = _safe_text(
                item.get("question_zh")
                or item.get("question")
                or item.get("summary_zh")
                or item.get("summary")
            )
        else:
            text = _safe_text(item)
        if text:
            return f"下一幕继续围绕这个公开问题推进：{_polish_public_text(text)}"
    return "下一幕继续追问关键证词，并把尚未闭合的公开线索关系补上。"


def spectator_prose_quality_label(
    text: Any,
    *,
    has_public_context: bool = False,
) -> str:
    rendered = _safe_text(text)
    template_count = len(detect_template_phrases(rendered))
    if not rendered:
        return SPECTATOR_TOO_TEMPLATE
    if template_count >= 2:
        return SPECTATOR_TOO_TEMPLATE
    if template_count == 1:
        return SPECTATOR_TEMPLATE_LIGHT
    if has_public_context and len(rendered) >= 90:
        return SPECTATOR_PROSE_RICH
    if has_public_context:
        return SPECTATOR_PROSE_READABLE
    return SPECTATOR_TEMPLATE_LIGHT


def _round_observer_beats(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    rows = _list(run_payload.get("round_battle_logs"))
    beats: list[JsonObject] = []
    for row in rows[:5]:
        mapping = _mapping(row)
        round_index = _int(mapping.get("round_index"))
        beat_zh = _polish_public_text(
            _safe_text(mapping.get("round_battle_log_summary_zh"))
        )
        beat = _polish_public_text(_safe_text(mapping.get("round_battle_log_summary")))
        key_actions = [
            _safe_text(item)
            for item in _list(mapping.get("round_key_actions"))
            if _safe_text(item)
        ][:5]
        next_hook = _polish_public_text(_safe_text(mapping.get("round_next_hook")))
        next_hook_zh = _polish_public_text(
            _safe_text(mapping.get("round_next_hook_zh"))
        )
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
        summary = _polish_public_text(
            _safe_text(
            mapping.get("turn_readable_summary_zh")
            or mapping.get("turn_readable_summary")
            or mapping.get("public_action_summary")
            or mapping.get("public_response_summary")
            )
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
            action_label = action_zh or action
            scene_context = _safe_text(
                mapping.get("scene_progression_tag_zh")
                or mapping.get("scene_progression_tag")
            )
            highlights.append(
                {
                    "round_index": _int(mapping.get("round_index")),
                    "actor_id": actor_id,
                    "action_intent": action,
                    "action_intent_zh": action_zh,
                    "summary": _polished_action_summary(
                        summary,
                        actor=actor_id,
                        action=action_label,
                        scene_context=scene_context,
                    ),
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
                    "summary": _polished_npc_summary(
                        summary,
                        npc_name=npc_name,
                        claim_status=_safe_text(
                            mapping.get("claim_status_zh")
                            or mapping.get("claim_status")
                        ),
                        related_clue=_safe_text(mapping.get("related_clue")),
                    ),
                    "related_clue": _safe_text(mapping.get("related_clue")),
                }
            )
    return moments


def _highlighted_clue_graph_moments(run_payload: Mapping[str, Any]) -> list[JsonObject]:
    graph = _mapping(run_payload.get("clue_graph_consistency"))
    clue_labels = _clue_label_lookup(graph)
    moments: list[JsonObject] = []
    for edge in _list(graph.get("clue_edges"))[:4]:
        mapping = _mapping(edge)
        clue_id = _safe_text(mapping.get("from_clue_id"))
        clue_label = _safe_text(
            mapping.get("clue_label_zh")
            or mapping.get("clue_label")
            or clue_labels.get(clue_id)
        )
        summary = _safe_text(
            mapping.get("relation_summary_zh") or mapping.get("relation_summary")
        )
        relation_type = _safe_text(mapping.get("relation_type"))
        if summary or relation_type:
            moments.append(
                {
                    "round_index": _int(mapping.get("source_round")),
                    "relation_type": relation_type,
                    "summary": _polished_clue_summary(
                        summary,
                        relation_type=relation_type,
                        clue_id=clue_id,
                        clue_label=clue_label,
                    ),
                    "from_clue_id": clue_id,
                    "clue_label": clue_label,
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
                    "clue_label": label,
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
    clue_relation = _clue_context(clue_moments)
    hook_sentence = _scene_hook_sentence_zh(next_hook)
    return _polish_public_text(
        f"这场 {variant} 塞博斗蛐蛐已有 {rounds} 个可读回合节拍；"
        f"调查员行动、{npc_name}的说法追问、以及{clue_relation}都进入观战摘要。"
        f"{hook_sentence} 观战可读性={label}。"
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
    clue_relation = _safe_text(clue_moments[0].get("relation_type")) if clue_moments else "public clue links"
    return _polish_public_text(
        f"{variant} has {rounds} spectator-readable round beats. Investigator actions, "
        f"{npc_name}'s claim pressure, and {clue_relation} public clue links are visible. "
        f"Next scene hook: {next_hook} Spectator readability={label}."
    )


def _observer_prose_summary_zh(
    run_payload: Mapping[str, Any],
    *,
    round_beats: Sequence[Mapping[str, Any]],
    investigator_actions: Sequence[Mapping[str, Any]],
    npc_moments: Sequence[Mapping[str, Any]],
    clue_moments: Sequence[Mapping[str, Any]],
    next_hook: str,
) -> str:
    variant = _safe_text(run_payload.get("variant")) or "unknown-variant"
    first_actor = _safe_text(investigator_actions[0].get("actor_id")) if investigator_actions else "调查员"
    first_action = _safe_text(
        investigator_actions[0].get("action_intent_zh")
        or investigator_actions[0].get("action_intent")
    ) if investigator_actions else "追问公开线索"
    scene_recap = (
        build_scene_recap_sentence(round_beats[0], npc_moments, clue_moments)
        if round_beats
        else "本轮把证词、物证和公开线索放在同一个观察视角下。"
    )
    action_reason = polish_public_action_reason(
        "",
        actor=first_actor,
        action=first_action,
        scene_context=f"{_npc_context(npc_moments)}与{_clue_context(clue_moments)}",
    )
    return _join_public_sentences(
        f"{variant} 的观战回放更像一段公开调查记录：{scene_recap}",
        action_reason,
        _scene_hook_sentence_zh(next_hook),
    )


def _observer_prose_summary_en(
    run_payload: Mapping[str, Any],
    *,
    round_beats: Sequence[Mapping[str, Any]],
    investigator_actions: Sequence[Mapping[str, Any]],
    npc_moments: Sequence[Mapping[str, Any]],
    clue_moments: Sequence[Mapping[str, Any]],
    next_hook: str,
) -> str:
    variant = _safe_text(run_payload.get("variant")) or "unknown-variant"
    actor = _safe_text(investigator_actions[0].get("actor_id")) if investigator_actions else "the investigators"
    action = _safe_text(investigator_actions[0].get("action_intent")) if investigator_actions else "follow the public clues"
    npc_context = _npc_context(npc_moments)
    clue_context = _clue_context(clue_moments)
    return _join_public_sentences(
        f"{variant} now reads like a public investigation recap.",
        f"{actor} uses {action} to compare {npc_context} with {clue_context}.",
        f"Next scene hook: {next_hook}",
    )


def _polished_action_summary(
    summary: str,
    *,
    actor: str,
    action: str,
    scene_context: str,
) -> str:
    if detect_template_phrases(summary):
        return polish_public_action_reason(
            summary,
            actor=actor,
            action=action,
            scene_context=scene_context or "公开线索",
        )
    return _polish_public_text(summary)


def _polished_npc_summary(
    summary: str,
    *,
    npc_name: str,
    claim_status: str,
    related_clue: str,
) -> str:
    if detect_template_phrases(summary):
        npc = npc_name or "关键 NPC"
        status = claim_status or "待核实"
        clue = related_clue or "公开线索"
        return _polish_public_text(
            f"{npc}的说法处于{status}状态，需要继续和 {clue} 交叉核对。"
        )
    return _polish_public_text(summary)


def _polished_clue_summary(
    summary: str,
    *,
    relation_type: str,
    clue_id: str,
    clue_label: str = "",
) -> str:
    clue_text = clue_label or clue_id or "公开线索"
    relation = _relation_label_zh(relation_type)
    if detect_template_phrases(summary):
        return f"{clue_text}显示出{relation}关系，让证词与物证的公开连接更清楚。"
    if summary in {"公开线索推进或提出一个未解调查问题。", "公开线索关系支持 NPC 说法。", "公开线索关系挑战 NPC 说法。"}:
        return f"{clue_text}呈现{relation}关系，帮助观众判断证词和物证如何互相支撑或冲突。"
    return _polish_public_text(summary)


def _npc_context(npc_moments: Sequence[Mapping[str, Any]]) -> str:
    if not npc_moments:
        return "关键 NPC 的公开说法"
    npc = _safe_text(npc_moments[0].get("npc_display_name")) or "关键 NPC"
    status = _safe_text(
        npc_moments[0].get("claim_status_zh")
        or npc_moments[0].get("claim_status")
    )
    return f"{npc}的公开说法" + (f"（{status}）" if status else "")


def _clue_context(clue_moments: Sequence[Mapping[str, Any]]) -> str:
    if not clue_moments:
        return "公开线索关系"
    relation = _relation_label_zh(_safe_text(clue_moments[0].get("relation_type")))
    clue = _safe_text(
        clue_moments[0].get("clue_label")
        or clue_moments[0].get("clue_label_zh")
        or clue_moments[0].get("from_clue_id")
    ) or "公开线索"
    return f"{clue}的{relation}关系"


def _clue_label_lookup(graph: Mapping[str, Any]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for node in _list(graph.get("clue_nodes")):
        mapping = _mapping(node)
        clue_id = _safe_text(mapping.get("clue_id"))
        label = _safe_text(mapping.get("clue_label_zh") or mapping.get("clue_label"))
        if clue_id and label:
            labels[clue_id] = label
    return labels


def _relation_label_zh(relation_type: str) -> str:
    relation = _safe_text(relation_type)
    labels = {
        "supports_npc_claim": "支持证词",
        "challenges_npc_claim": "挑战证词",
        "supports": "支撑",
        "challenges": "挑战",
        "contradicts": "矛盾",
        "clue_node": "公开线索",
    }
    return labels.get(relation, relation or "关联")


def _scene_hook_sentence_zh(next_hook: str) -> str:
    hook = _polish_public_text(next_hook)
    if not hook:
        return "下一幕继续追问关键证词，并把尚未闭合的公开线索关系补上。"
    if "下一幕" in hook or "下一轮" in hook:
        return hook
    return f"下一幕悬念：{hook}"


def _remove_template_phrases(text: str) -> str:
    cleaned = text
    for phrase in TEMPLATE_PHRASES:
        cleaned = cleaned.replace(phrase, "")
    cleaned = cleaned.replace("线索推进，线索推进", "线索逐步变得可核对")
    cleaned = cleaned.replace("线索推进、线索推进", "线索逐步变得可核对")
    cleaned = cleaned.replace("线索推进。线索推进", "线索逐步变得可核对。")
    return _normalize_public_punctuation(" ".join(cleaned.split())).strip(" ；;，,。")


def _polish_public_text(text: str) -> str:
    polished = _remove_template_phrases(_safe_text(text))
    polished = polished.replace("场景推进到线索推进", "调查焦点转向可核对的公开线索")
    polished = polished.replace("线索推进都进入", "公开线索关系进入")
    polished = polished.replace("线索推进", "公开线索推进")
    while "公开公开" in polished:
        polished = polished.replace("公开公开", "公开")
    return _normalize_public_punctuation(polished)


def _join_public_sentences(*parts: str) -> str:
    cleaned = [_polish_public_text(part) for part in parts if _safe_text(part)]
    sentences = []
    for part in cleaned:
        stripped = part.strip(" ；;，,")
        if not stripped:
            continue
        if stripped.endswith(("。", "！", "？", ".", "!", "?")):
            sentences.append(stripped)
        else:
            sentences.append(f"{stripped}。")
    return _normalize_public_punctuation("".join(sentences))


def _normalize_public_punctuation(text: str) -> str:
    normalized = text
    replacements = {
        "，；": "，",
        "，;": "，",
        "；；": "；",
        ";;": ";",
        "。。": "。",
        ".。": "。",
        "。.": "。",
        "。，": "。",
        "，。": "。",
        "；。": "。",
        "；，": "，",
    }
    changed = True
    while changed:
        changed = False
        for old, new in replacements.items():
            if old in normalized:
                normalized = normalized.replace(old, new)
                changed = True
    normalized = normalized.replace(" 和", "和")
    normalized = normalized.replace("与clue", "与 clue")
    normalized = normalized.replace("和clue", "和 clue")
    normalized = normalized.replace("比对investigator", "比对。investigator")
    normalized = normalized.replace("。KP", "。 KP")
    normalized = _normalize_chinese_spacing(normalized)
    return _dedupe_scene_hook_sentences(normalized)


def _normalize_chinese_spacing(text: str) -> str:
    normalized = text
    normalized = re.sub(
        r"([\u3400-\u9fff])\s+的\s*([\u3400-\u9fffA-Za-z0-9])",
        r"\1的\2",
        normalized,
    )
    normalized = re.sub(
        r"([A-Za-z0-9_-])\s+的\s*([\u3400-\u9fff])",
        r"\1的\2",
        normalized,
    )
    normalized = re.sub(
        r"([\u3400-\u9fff])\s+(和|与|及|或|把|被|在|对|向|从|到|里|中)(?=[\u3400-\u9fff])",
        r"\1\2",
        normalized,
    )
    normalized = re.sub(
        r"([\u3400-\u9fff])\s+([，。！？；：、])",
        r"\1\2",
        normalized,
    )
    normalized = re.sub(
        r"([，。！？；：、])\s+([\u3400-\u9fff])",
        r"\1\2",
        normalized,
    )
    return normalized


def _dedupe_scene_hook_sentences(text: str) -> str:
    parts = re.split(r"(?<=[。！？.!?])", text)
    if len(parts) <= 1:
        return text
    seen_hook = False
    result: list[str] = []
    for part in parts:
        if not part:
            continue
        has_hook = "下一幕" in part or "下一轮" in part
        if has_hook and seen_hook:
            continue
        if has_hook:
            seen_hook = True
        result.append(part)
    return "".join(result)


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
