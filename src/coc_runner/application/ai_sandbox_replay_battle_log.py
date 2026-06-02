from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint


JsonObject = dict[str, Any]


@dataclass(frozen=True)
class AiSandboxBattleLogTurnSummary:
    event_id: str
    round_index: int
    actor_id: str
    turn_readable_summary: str
    turn_readable_summary_zh: str

    def to_payload(self) -> JsonObject:
        return {
            "event_id": self.event_id,
            "round_index": self.round_index,
            "actor_id": self.actor_id,
            "turn_readable_summary": self.turn_readable_summary,
            "turn_readable_summary_zh": self.turn_readable_summary_zh,
        }


@dataclass(frozen=True)
class AiSandboxBattleLogRoundSummary:
    round_index: int
    round_battle_log_summary: str
    round_battle_log_summary_zh: str
    round_key_actions: tuple[str, ...]
    round_clue_or_pressure_shift: str
    round_next_hook: str
    round_next_hook_zh: str
    battle_log_profile: str

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "round_battle_log_summary": self.round_battle_log_summary,
            "round_battle_log_summary_zh": self.round_battle_log_summary_zh,
            "round_key_actions": list(self.round_key_actions),
            "round_clue_or_pressure_shift": self.round_clue_or_pressure_shift,
            "round_next_hook": self.round_next_hook,
            "round_next_hook_zh": self.round_next_hook_zh,
            "battle_log_profile": self.battle_log_profile,
        }


@dataclass(frozen=True)
class AiSandboxReplayBattleLog:
    variant: str
    battle_log_profile: str
    battle_log_profile_zh: str
    rounds: tuple[AiSandboxBattleLogRoundSummary, ...]
    turns: tuple[AiSandboxBattleLogTurnSummary, ...]
    battle_log_fingerprint: str
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    @property
    def battle_log_summary_present(self) -> bool:
        return bool(self.rounds)

    @property
    def round_next_hook_present(self) -> bool:
        return any(bool(row.round_next_hook) for row in self.rounds)

    def to_payload(self) -> JsonObject:
        return {
            "variant": self.variant,
            "battle_log_profile": self.battle_log_profile,
            "battle_log_profile_zh": self.battle_log_profile_zh,
            "rounds": [row.to_payload() for row in self.rounds],
            "turns": [row.to_payload() for row in self.turns],
            "battle_log_summary_present": self.battle_log_summary_present,
            "round_next_hook_present": self.round_next_hook_present,
            "battle_log_fingerprint": self.battle_log_fingerprint,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


def build_replay_battle_log(
    timeline: Sequence[Any],
    *,
    variant: str = "fog-hotel",
    clue_progression_labels: Sequence[str] = (),
    rule_cue_labels: Sequence[str] = (),
) -> AiSandboxReplayBattleLog:
    """Build a public-safe readable battle log from synthetic timeline metadata."""

    normalized_variant = _normalize_variant(variant)
    rows = [_event_row(event) for event in timeline]
    turn_summaries = tuple(_turn_summary(row) for row in rows)

    rounds_by_index: dict[int, list[JsonObject]] = defaultdict(list)
    for row in rows:
        rounds_by_index[int(row.get("round_index", 0) or 0)].append(row)

    round_summaries = tuple(
        _round_summary(
            round_index=round_index,
            rows=tuple(rounds_by_index[round_index]),
            variant=normalized_variant,
            clue_progression_labels=clue_progression_labels,
            rule_cue_labels=rule_cue_labels,
        )
        for round_index in sorted(rounds_by_index)
        if round_index > 0
    )
    profile, profile_zh = _variant_profile(normalized_variant)
    fingerprint_payload = {
        "variant": normalized_variant,
        "rounds": [row.to_payload() for row in round_summaries],
        "turns": [row.to_payload() for row in turn_summaries],
    }
    return AiSandboxReplayBattleLog(
        variant=normalized_variant,
        battle_log_profile=profile,
        battle_log_profile_zh=profile_zh,
        rounds=round_summaries,
        turns=turn_summaries,
        battle_log_fingerprint=stable_fingerprint(fingerprint_payload),
    )


def annotate_timeline_with_turn_summaries(
    timeline: Sequence[Mapping[str, Any]],
    battle_log: AiSandboxReplayBattleLog,
) -> list[JsonObject]:
    by_event_id = {row.event_id: row for row in battle_log.turns}
    annotated: list[JsonObject] = []
    for event in timeline:
        row = dict(event)
        summary = by_event_id.get(str(row.get("event_id", "")))
        if summary is not None:
            row["turn_readable_summary"] = summary.turn_readable_summary
            row["turn_readable_summary_zh"] = summary.turn_readable_summary_zh
        annotated.append(row)
    return annotated


def _round_summary(
    *,
    round_index: int,
    rows: Sequence[Mapping[str, Any]],
    variant: str,
    clue_progression_labels: Sequence[str],
    rule_cue_labels: Sequence[str],
) -> AiSandboxBattleLogRoundSummary:
    profile, profile_zh = _variant_profile(variant)
    action_labels = [_semantic_label(row) for row in rows if _semantic_label(row)]
    keeper_labels = [_keeper_label(row) for row in rows if _keeper_label(row)]
    scene_tags = [_text(row.get("scene_progression_tag")) for row in rows if row.get("scene_progression_tag")]
    reason_labels = [_reason_label(row) for row in rows if _reason_label(row)]
    key_actions = tuple(action_labels[:4] or keeper_labels[:2] or ("frame_scene",))
    clue_shift = _clue_or_pressure_shift(
        variant=variant,
        clue_progression_labels=clue_progression_labels,
        rule_cue_labels=rule_cue_labels,
        scene_tags=scene_tags,
    )
    next_hook, next_hook_zh = _next_hook(variant)
    summary = (
        f"Round {round_index}: {profile}. Key actions: {', '.join(key_actions)}. "
        f"Keeper response: {', '.join(keeper_labels[:2]) or 'frame_scene'}. "
        f"Scene progression: {', '.join(scene_tags[:3]) or 'round_stabilized'}. "
        f"Reason chain: {reason_labels[0] if reason_labels else 'public-safe deterministic turn link'}."
    )
    summary_zh = (
        f"第 {round_index} 轮：{profile_zh}。关键行动：{', '.join(key_actions)}。"
        f"KP 回应：{', '.join(keeper_labels[:2]) or '铺设场景'}。"
        f"线索 / 压力变化：{clue_shift}。下一轮钩子：{next_hook_zh}"
    )
    return AiSandboxBattleLogRoundSummary(
        round_index=round_index,
        round_battle_log_summary=summary,
        round_battle_log_summary_zh=summary_zh,
        round_key_actions=key_actions,
        round_clue_or_pressure_shift=clue_shift,
        round_next_hook=next_hook,
        round_next_hook_zh=next_hook_zh,
        battle_log_profile=profile,
    )


def _turn_summary(row: Mapping[str, Any]) -> AiSandboxBattleLogTurnSummary:
    event_id = _text(row.get("event_id"))
    round_index = int(row.get("round_index", 0) or 0)
    actor_id = _text(row.get("actor_id")) or "unknown-actor"
    scene_tag = _text(row.get("scene_progression_tag")) or "round_stabilized"
    scene_tag_zh = _text(row.get("scene_progression_tag_zh")) or "本轮稳定"
    public_summary = _text(
        row.get("public_action_summary") or row.get("public_response_summary")
    )
    if row.get("action_intent"):
        action = _text(row.get("action_intent"))
        action_zh = _text(row.get("action_intent_zh")) or action
        reason = _text(row.get("action_choice_reason")) or "public-safe turn context"
        reason_zh = _text(row.get("action_choice_reason_zh")) or "承接公开回合上下文"
        return AiSandboxBattleLogTurnSummary(
            event_id=event_id,
            round_index=round_index,
            actor_id=actor_id,
            turn_readable_summary=(
                f"{actor_id} chose {action} because {reason}; "
                f"the scene moved through {scene_tag}. {public_summary}"
            ).strip(),
            turn_readable_summary_zh=(
                f"{actor_id} 选择{action_zh}，行动原因：{reason_zh}；"
                f"场景推进到{scene_tag_zh}。{public_summary}"
            ).strip(),
        )
    response = _text(row.get("keeper_response_type")) or "frame_scene"
    response_zh = _text(row.get("keeper_response_type_zh")) or "铺设场景"
    reason = _text(row.get("keeper_response_reason")) or "public-safe player action link"
    reason_zh = _text(row.get("keeper_response_reason_zh")) or "回应上一段公开行动"
    return AiSandboxBattleLogTurnSummary(
        event_id=event_id,
        round_index=round_index,
        actor_id=actor_id,
        turn_readable_summary=(
            f"KP responded with {response} because {reason}; "
            f"the scene moved through {scene_tag}. {public_summary}"
        ).strip(),
        turn_readable_summary_zh=(
            f"KP 以{response_zh}回应，KP 回应原因：{reason_zh}；"
            f"场景推进到{scene_tag_zh}。{public_summary}"
        ).strip(),
    )


def _event_row(event: Any) -> JsonObject:
    if isinstance(event, Mapping):
        metadata = dict(event.get("metadata") or {})
        row = {**metadata, **dict(event)}
        row.pop("metadata", None)
        return row
    metadata = dict(getattr(event, "metadata", {}) or {})
    event_kind = getattr(event, "event_kind", "")
    return {
        **metadata,
        "event_id": getattr(event, "event_id", ""),
        "round_index": getattr(event, "round_index", 0),
        "actor_id": getattr(event, "actor_id", ""),
        "event_kind": getattr(event_kind, "value", str(event_kind)),
        "summary_fingerprint": getattr(event, "summary_fingerprint", ""),
        "not_authoritative": getattr(event, "not_authoritative", True),
    }


def _semantic_label(row: Mapping[str, Any]) -> str:
    if row.get("action_intent"):
        return _text(row.get("action_intent"))
    return ""


def _keeper_label(row: Mapping[str, Any]) -> str:
    if row.get("keeper_response_type"):
        return _text(row.get("keeper_response_type"))
    return ""


def _reason_label(row: Mapping[str, Any]) -> str:
    return _text(row.get("action_choice_reason") or row.get("keeper_response_reason"))


def _clue_or_pressure_shift(
    *,
    variant: str,
    clue_progression_labels: Sequence[str],
    rule_cue_labels: Sequence[str],
    scene_tags: Sequence[str],
) -> str:
    public_labels = tuple(
        label
        for label in (
            *_string_items(clue_progression_labels),
            *_string_items(rule_cue_labels),
            *_string_items(scene_tags),
        )
        if label
    )
    suffix = f" Public labels: {', '.join(public_labels[:4])}." if public_labels else ""
    if variant == "locked-museum":
        return "Archive, object, and evidence links became easier to compare." + suffix
    if variant == "midnight-train":
        return "Movement, danger, and urgency escalated across the train." + suffix
    return "NPC testimony, witness pressure, and room evidence became more actionable." + suffix


def _next_hook(variant: str) -> tuple[str, str]:
    if variant == "locked-museum":
        return (
            "Cross-check the archive record against the object evidence before opening the next exhibit lead.",
            "继续把档案记录与展品物证交叉验证，再推进到下一个展柜线索。",
        )
    if variant == "midnight-train":
        return (
            "Follow the urgency into the next carriage and test passenger pressure before the deadline.",
            "趁午夜期限前进入下一节车厢，继续施压乘客关系与危险线索。",
        )
    return (
        "Press the next witness contradiction and compare it with the room evidence.",
        "继续追问下一处证词矛盾，并与房间物证交叉比对。",
    )


def _variant_profile(variant: str) -> tuple[str, str]:
    if variant == "locked-museum":
        return (
            "locked-museum archive/object/evidence battle-log profile",
            "locked-museum 档案 / 展品 / 物证链战报风格",
        )
    if variant == "midnight-train":
        return (
            "midnight-train movement/danger/urgency battle-log profile",
            "midnight-train 移动 / 危险 / 时间压力战报风格",
        )
    return (
        "fog-hotel NPC/testimony/social pressure battle-log profile",
        "fog-hotel NPC / 证词 / 社交压力战报风格",
    )


def _normalize_variant(value: str) -> str:
    variant = str(value or "").strip()
    if variant in {"locked-museum", "midnight-train"}:
        return variant
    return "fog-hotel"


def _string_items(value: Sequence[str] | Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(item.strip() for item in value.split(",") if item.strip())
    if isinstance(value, Sequence):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


def _text(value: Any) -> str:
    return str(value or "").strip()
