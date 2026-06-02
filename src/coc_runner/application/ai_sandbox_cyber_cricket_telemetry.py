from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


JsonObject = dict[str, Any]

RUN_QUALITY_LABELS = (
    "demo-ready",
    "needs-more-clues",
    "needs-more-player-action",
    "stopped-for-adjudication",
)

RUN_QUALITY_LABEL_ZH = {
    "demo-ready": "可展示 Demo",
    "needs-more-clues": "需要更多线索",
    "needs-more-player-action": "需要更多玩家行动",
    "stopped-for-adjudication": "需要 Keeper 裁定",
}

_DICE_STOP_REASONS = {"dice_required"}
_SAN_OR_COMBAT_STOP_REASONS = {"combat_or_san_required"}
_RULE_ADJUDICATION_STOP_REASONS = {
    "manual_review_required",
    "keeper_adjudication_needed",
}


def build_cyber_cricket_telemetry(
    run_payload: Mapping[str, Any],
    *,
    replay_viewer_generated: bool | None = None,
) -> JsonObject:
    """Build public-safe viewer telemetry from an artifact run payload."""

    timeline = _mapping_items(run_payload.get("timeline"))
    rule_cue_summary = _mapping_value(run_payload.get("rule_cue_summary"))
    clue_progression = _mapping_value(rule_cue_summary.get("clue_progression"))
    scenario_quality = _mapping_value(run_payload.get("scenario_quality_summary"))
    party_quality = _mapping_value(run_payload.get("party_quality_summary"))
    observer_summary = _mapping_value(run_payload.get("observer_summary"))
    action_semantics = _mapping_value(run_payload.get("action_semantics_summary"))
    battle_log_summary = _mapping_value(run_payload.get("battle_log_summary"))
    operator_replay_highlights = _mapping_items(
        run_payload.get("operator_replay_highlights")
    )
    operator_handoff_notes = _sequence_value(run_payload.get("operator_handoff_notes"))
    operator_attention_items = _sequence_value(
        run_payload.get("operator_attention_items")
    )
    stop_reason = str(run_payload.get("stop_reason") or "")

    round_count = _round_count(timeline)
    actor_turn_count = len(timeline)
    kp_turn_count = sum(1 for event in timeline if _is_kp_turn(event))
    player_turn_count = max(actor_turn_count - kp_turn_count, 0)
    rule_cue_types = _rule_cue_types(timeline, rule_cue_summary)
    clue_discovered_count = len(_sequence_value(clue_progression.get("discovered_clue_refs")))
    uncertain_clue_count = len(_sequence_value(clue_progression.get("uncertain_clue_refs")))
    npc_reaction_shift_count = _timeline_rule_cue_count(
        timeline,
        "npc_reaction_shift",
    )
    if npc_reaction_shift_count == 0 and "npc_reaction_shift" in rule_cue_types:
        npc_reaction_shift_count = 1

    has_opening_hook = bool(
        scenario_quality.get("opening_scene_summary")
        or run_payload.get("generated_scenario_public_premise")
    )
    has_party_motivation = _has_party_motivation(party_quality)
    has_rule_cues = _int_value(rule_cue_summary.get("cue_count")) > 0 or bool(rule_cue_types)
    has_clue_progression = clue_discovered_count > 0 or uncertain_clue_count > 0
    has_action_semantics = bool(
        action_semantics.get("has_action_semantics")
        or run_payload.get("has_action_semantics")
        or any(_turn_has_action_semantics(event) for event in timeline)
    )
    player_action_diversity_count = _int_value(
        action_semantics.get(
            "player_action_diversity_count",
            run_payload.get("player_action_diversity_count", 0),
        )
    )
    if player_action_diversity_count == 0:
        player_action_diversity_count = len(
            {
                str(event.get("action_intent"))
                for event in timeline
                if event.get("action_intent")
            }
        )
    scene_progression_count = _int_value(
        action_semantics.get(
            "scene_progression_count",
            run_payload.get("scene_progression_count", 0),
        )
    )
    if scene_progression_count == 0:
        scene_progression_count = len(
            {
                str(event.get("scene_progression_tag"))
                for event in timeline
                if event.get("scene_progression_tag")
            }
        )
    action_repetition_count = _int_value(
        action_semantics.get(
            "action_repetition_count",
            run_payload.get("action_repetition_count", 0),
        )
    )
    if action_repetition_count == 0:
        action_repetition_count = _action_repetition_count(timeline)
    action_diversity_score = _int_value(
        action_semantics.get(
            "action_diversity_score",
            run_payload.get("action_diversity_score", 0),
        )
    )
    if action_diversity_score == 0 and player_turn_count:
        action_diversity_score = round(
            (player_action_diversity_count / player_turn_count) * 100
        )
    action_coherence_score = _int_value(
        action_semantics.get(
            "action_coherence_score",
            run_payload.get("action_coherence_score", 0),
        )
    )
    variant_action_profile_match = bool(
        action_semantics.get("variant_action_profile_match")
        or run_payload.get("variant_action_profile_match")
        or (
            has_action_semantics
            and all(
                _bool_value(event.get("variant_action_profile_match"))
                for event in timeline
                if _turn_has_action_semantics(event)
            )
        )
    )
    previous_turn_link_present = bool(
        action_semantics.get("previous_turn_link_present")
        or run_payload.get("previous_turn_link_present")
        or any(
            _bool_value(event.get("previous_turn_link_present"))
            for event in timeline
        )
    )
    if action_coherence_score == 0 and has_action_semantics:
        semantic_turn_count = sum(1 for event in timeline if _turn_has_action_semantics(event))
        profile_match_count = sum(
            1
            for event in timeline
            if _bool_value(event.get("variant_action_profile_match"))
        )
        linked_count = sum(
            1 for event in timeline if _bool_value(event.get("previous_turn_link_present"))
        )
        action_coherence_score = (
            round(((profile_match_count + linked_count) / (semantic_turn_count * 2)) * 100)
            if semantic_turn_count
            else 0
        )
    has_replayable_timeline = round_count > 0 and actor_turn_count > 0
    observer_summary_present = bool(observer_summary.get("report_id"))
    replay_generated = (
        bool(replay_viewer_generated)
        if replay_viewer_generated is not None
        else bool(run_payload.get("replay_viewer_generated"))
    )
    battle_log_summary_present = bool(
        run_payload.get("battle_log_summary_present")
        or battle_log_summary.get("battle_log_summary_present")
        or run_payload.get("round_battle_logs")
    )
    round_next_hook_present = bool(
        run_payload.get("round_next_hook_present")
        or battle_log_summary.get("round_next_hook_present")
        or any(
            bool(_mapping_value(row).get("round_next_hook"))
            for row in _mapping_items(run_payload.get("round_battle_logs"))
        )
    )
    operator_highlights_present = bool(
        run_payload.get("operator_highlights_present")
        or operator_replay_highlights
    )
    handoff_notes_present = bool(
        run_payload.get("handoff_notes_present")
        or operator_handoff_notes
    )
    operator_attention_item_count = _int_value(
        run_payload.get("operator_attention_item_count")
    )
    if operator_attention_item_count == 0:
        operator_attention_item_count = len(operator_attention_items)

    stopped_for_dice = stop_reason in _DICE_STOP_REASONS
    stopped_for_san_or_combat = stop_reason in _SAN_OR_COMBAT_STOP_REASONS
    stopped_for_rule_adjudication = (
        stop_reason in _RULE_ADJUDICATION_STOP_REASONS
        or stopped_for_dice
        or stopped_for_san_or_combat
    )

    score = _viewer_readiness_score(
        has_opening_hook=has_opening_hook,
        has_party_motivation=has_party_motivation,
        has_rule_cues=has_rule_cues,
        has_clue_progression=has_clue_progression,
        has_replayable_timeline=has_replayable_timeline,
        observer_summary_present=observer_summary_present,
        stopped_for_rule_adjudication=stopped_for_rule_adjudication,
        player_turn_count=player_turn_count,
    )
    label = _run_quality_label(
        score=score,
        has_clue_progression=has_clue_progression,
        player_turn_count=player_turn_count,
        stopped_for_rule_adjudication=stopped_for_rule_adjudication,
    )
    explanation = _telemetry_explanation(label)

    return {
        "round_count": round_count,
        "actor_turn_count": actor_turn_count,
        "kp_turn_count": kp_turn_count,
        "player_turn_count": player_turn_count,
        "provider_call_count": _int_value(
            run_payload.get(
                "total_provider_call_count",
                run_payload.get("run_provider_call_count", 0),
            )
        ),
        "rule_cue_count": _int_value(rule_cue_summary.get("cue_count")),
        "clue_discovered_count": clue_discovered_count,
        "uncertain_clue_count": uncertain_clue_count,
        "npc_reaction_shift_count": npc_reaction_shift_count,
        "has_action_semantics": has_action_semantics,
        "player_action_diversity_count": player_action_diversity_count,
        "scene_progression_count": scene_progression_count,
        "action_repetition_count": action_repetition_count,
        "action_diversity_score": action_diversity_score,
        "action_coherence_score": action_coherence_score,
        "variant_action_profile_match": variant_action_profile_match,
        "previous_turn_link_present": previous_turn_link_present,
        "battle_log_summary_present": battle_log_summary_present,
        "round_next_hook_present": round_next_hook_present,
        "operator_highlights_present": operator_highlights_present,
        "handoff_notes_present": handoff_notes_present,
        "operator_attention_item_count": operator_attention_item_count,
        "stop_reason": stop_reason,
        "stopped_for_rule_adjudication": stopped_for_rule_adjudication,
        "stopped_for_dice": stopped_for_dice,
        "stopped_for_san_or_combat": stopped_for_san_or_combat,
        "clue_progression_present": has_clue_progression,
        "replay_viewer_generated": replay_generated,
        "observer_summary_present": observer_summary_present,
        "has_opening_hook": has_opening_hook,
        "has_party_motivation": has_party_motivation,
        "has_rule_cues": has_rule_cues,
        "has_clue_progression": has_clue_progression,
        "has_replayable_timeline": has_replayable_timeline,
        "viewer_readiness_score": score,
        "run_quality_label": label,
        "run_quality_label_zh": RUN_QUALITY_LABEL_ZH[label],
        "viewer_readiness_explanation": explanation["viewer_readiness_explanation"],
        "quality_label_reason": explanation["quality_label_reason"],
        "recommended_operator_attention": explanation["recommended_operator_attention"],
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _viewer_readiness_score(
    *,
    has_opening_hook: bool,
    has_party_motivation: bool,
    has_rule_cues: bool,
    has_clue_progression: bool,
    has_replayable_timeline: bool,
    observer_summary_present: bool,
    stopped_for_rule_adjudication: bool,
    player_turn_count: int,
) -> int:
    score = 0
    for flag in (
        has_opening_hook,
        has_party_motivation,
        has_rule_cues,
        has_clue_progression,
        has_replayable_timeline,
    ):
        if flag:
            score += 18
    if observer_summary_present:
        score += 10
    if stopped_for_rule_adjudication:
        score = min(score, 75)
    if player_turn_count < 1:
        score = min(score, 70)
    return max(0, min(100, score))


def _run_quality_label(
    *,
    score: int,
    has_clue_progression: bool,
    player_turn_count: int,
    stopped_for_rule_adjudication: bool,
) -> str:
    if stopped_for_rule_adjudication:
        return "stopped-for-adjudication"
    if not has_clue_progression:
        return "needs-more-clues"
    if player_turn_count < 1:
        return "needs-more-player-action"
    if score >= 75:
        return "demo-ready"
    return "needs-more-player-action"


def _telemetry_explanation(label: str) -> Mapping[str, str]:
    explanations: Mapping[str, Mapping[str, str]] = {
        "demo-ready": {
            "viewer_readiness_explanation": (
                "Replayable timeline present (时间线可回放); clue progression present "
                "(线索推进充足); observer summary present; rule cue summary present."
            ),
            "quality_label_reason": (
                "The run has enough public-safe timeline, clue progression, observer "
                "summary, and rule cue summary evidence to be demo-ready."
            ),
            "recommended_operator_attention": (
                "Human operator should still review the artifacts before handoff."
            ),
        },
        "needs-more-clues": {
            "viewer_readiness_explanation": (
                "The timeline has activity, but clue progression is weak or missing "
                "(需要补充线索)."
            ),
            "quality_label_reason": (
                "Weak/missing clue progression keeps the replay from being fully demo-ready."
            ),
            "recommended_operator_attention": (
                "Operator should add or inspect more public clues before handoff."
            ),
        },
        "stopped-for-adjudication": {
            "viewer_readiness_explanation": (
                "Keeper adjudication is required before handoff "
                "(需要 Keeper 裁定后再交接)."
            ),
            "quality_label_reason": (
                "The run stopped on a rule cue that should be adjudicated by the Keeper."
            ),
            "recommended_operator_attention": (
                "Resolve Keeper adjudication manually before handoff."
            ),
        },
        "needs-more-player-action": {
            "viewer_readiness_explanation": (
                "Player action is too weak or there are too few PL turns "
                "(需要更多玩家行动)."
            ),
            "quality_label_reason": (
                "Too few player-facing actions limits the replay's observer value."
            ),
            "recommended_operator_attention": (
                "Ask for more player action or run more PL turns before handoff."
            ),
        },
    }
    return explanations.get(label, explanations["needs-more-player-action"])


def _round_count(timeline: Sequence[Mapping[str, Any]]) -> int:
    rounds = [_int_value(event.get("round_index")) for event in timeline]
    return max(rounds, default=0)


def _is_kp_turn(event: Mapping[str, Any]) -> bool:
    actor_id = str(event.get("actor_id") or "").casefold()
    event_kind = str(event.get("event_kind") or "").casefold()
    return actor_id == "keeper" or event_kind.startswith("kp_")


def _rule_cue_types(
    timeline: Sequence[Mapping[str, Any]],
    rule_cue_summary: Mapping[str, Any],
) -> tuple[str, ...]:
    values: list[str] = []
    values.extend(_sequence_value(rule_cue_summary.get("cue_types")))
    for event in timeline:
        values.extend(_sequence_value(event.get("rule_cue_types")))
    return tuple(value for value in values if value)


def _timeline_rule_cue_count(
    timeline: Sequence[Mapping[str, Any]],
    cue_type: str,
) -> int:
    return sum(
        1
        for event in timeline
        if cue_type in _sequence_value(event.get("rule_cue_types"))
    )


def _turn_has_action_semantics(event: Mapping[str, Any]) -> bool:
    return bool(
        event.get("action_intent")
        or event.get("keeper_response_type")
        or event.get("scene_progression_tag")
    )


def _action_repetition_count(timeline: Sequence[Mapping[str, Any]]) -> int:
    last_by_actor: dict[str, str] = {}
    count = 0
    for event in timeline:
        actor_id = str(event.get("actor_id") or "")
        intent = str(event.get("action_intent") or "")
        if actor_id and intent and last_by_actor.get(actor_id) == intent:
            count += 1
        if actor_id and intent:
            last_by_actor[actor_id] = intent
    return count


def _has_party_motivation(party_quality: Mapping[str, Any]) -> bool:
    summaries = _mapping_items(party_quality.get("investigator_public_summaries"))
    return any(entry.get("motivation") for entry in summaries)


def _mapping_value(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _mapping_items(value: Any) -> tuple[Mapping[str, Any], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return ()
    return tuple(item for item in value if isinstance(item, Mapping))


def _sequence_value(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        parts = [str(item) for item in value]
    else:
        parts = [str(value)]
    return tuple(part.strip() for part in parts if part and part.strip())


def _int_value(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _bool_value(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().casefold() == "true"
