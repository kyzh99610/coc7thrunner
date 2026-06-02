from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint


JsonObject = dict[str, Any]

HIGHLIGHT_TYPES = (
    "opening_hook",
    "key_clue",
    "npc_pressure",
    "danger_escalation",
    "player_reasoning",
    "next_hook",
    "handoff_attention",
)

HIGHLIGHT_TYPE_ZH = {
    "opening_hook": "开场钩子",
    "key_clue": "关键线索",
    "npc_pressure": "NPC 压力",
    "danger_escalation": "危险升级",
    "player_reasoning": "玩家推理",
    "next_hook": "下一步钩子",
    "handoff_attention": "交接注意点",
}


@dataclass(frozen=True)
class AiSandboxReplayHighlightItem:
    highlight_type: str
    highlight_type_zh: str
    summary: str
    summary_zh: str
    source_round: int
    related_action_intent: str
    related_keeper_response_type: str
    related_scene_progression_tag: str
    public_safe: bool = True
    not_authoritative: bool = True

    def __post_init__(self) -> None:
        validate_highlight_type(self.highlight_type)
        object.__setattr__(self, "highlight_type_zh", HIGHLIGHT_TYPE_ZH[self.highlight_type])
        object.__setattr__(self, "public_safe", True)
        object.__setattr__(self, "not_authoritative", True)

    def to_payload(self) -> JsonObject:
        return {
            "highlight_type": self.highlight_type,
            "highlight_type_zh": self.highlight_type_zh,
            "summary": self.summary,
            "summary_zh": self.summary_zh,
            "source_round": self.source_round,
            "related_action_intent": self.related_action_intent,
            "related_keeper_response_type": self.related_keeper_response_type,
            "related_scene_progression_tag": self.related_scene_progression_tag,
            "public_safe": self.public_safe,
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxOperatorReplayHighlights:
    highlights: tuple[AiSandboxReplayHighlightItem, ...]
    handoff_notes: tuple[str, ...]
    handoff_notes_zh: tuple[str, ...]
    attention_items: tuple[str, ...]
    attention_items_zh: tuple[str, ...]
    highlights_fingerprint: str
    public_safe: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    @property
    def operator_highlights_present(self) -> bool:
        return bool(self.highlights)

    @property
    def handoff_notes_present(self) -> bool:
        return bool(self.handoff_notes)

    @property
    def operator_attention_item_count(self) -> int:
        return len(self.attention_items)

    def to_payload(self) -> JsonObject:
        return {
            "operator_replay_highlights": [
                highlight.to_payload() for highlight in self.highlights
            ],
            "operator_replay_highlights_zh": [
                highlight.summary_zh for highlight in self.highlights
            ],
            "operator_handoff_notes": list(self.handoff_notes),
            "operator_handoff_notes_zh": list(self.handoff_notes_zh),
            "operator_attention_items": list(self.attention_items),
            "operator_attention_items_zh": list(self.attention_items_zh),
            "operator_highlights_present": self.operator_highlights_present,
            "handoff_notes_present": self.handoff_notes_present,
            "operator_attention_item_count": self.operator_attention_item_count,
            "operator_highlights_fingerprint": self.highlights_fingerprint,
            "public_safe": self.public_safe,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


def validate_highlight_type(value: str) -> str:
    highlight_type = str(value or "").strip()
    if highlight_type not in HIGHLIGHT_TYPES:
        raise ValueError(f"Unsupported replay highlight type: {value}")
    return highlight_type


def build_operator_replay_highlights(
    *,
    variant: str,
    timeline: Sequence[Any],
    battle_log_summary: Mapping[str, Any] | None = None,
    round_battle_logs: Sequence[Any] = (),
    telemetry: Mapping[str, Any] | None = None,
) -> AiSandboxOperatorReplayHighlights:
    rows = [_mapping_row(row) for row in timeline]
    rounds = [_mapping_row(row) for row in round_battle_logs]
    battle_log = dict(battle_log_summary or {})
    telemetry_payload = dict(telemetry or {})
    variant_name = _normalize_variant(variant)
    highlights = _dedupe_highlights(
        (
            _opening_highlight(rows, rounds, variant_name),
            _variant_style_highlight(rows, rounds, variant_name),
            _player_reasoning_highlight(rows, variant_name),
            _next_hook_highlight(rows, rounds, battle_log, variant_name),
            _handoff_attention_highlight(rows, rounds, telemetry_payload, variant_name),
        )
    )
    if len(highlights) < 2:
        highlights = _fallback_highlights(variant_name)
    highlights = highlights[:5]
    handoff_notes = _handoff_notes(highlights, variant_name)
    handoff_notes_zh = _handoff_notes_zh(highlights, variant_name)
    attention_items = _attention_items(highlights, telemetry_payload)
    attention_items_zh = _attention_items_zh(highlights, telemetry_payload)
    fingerprint_payload = {
        "variant": variant_name,
        "highlights": [highlight.to_payload() for highlight in highlights],
        "handoff_notes": handoff_notes,
        "attention_items": attention_items,
    }
    return AiSandboxOperatorReplayHighlights(
        highlights=tuple(highlights),
        handoff_notes=tuple(handoff_notes),
        handoff_notes_zh=tuple(handoff_notes_zh),
        attention_items=tuple(attention_items),
        attention_items_zh=tuple(attention_items_zh),
        highlights_fingerprint=stable_fingerprint(fingerprint_payload),
    )


def _opening_highlight(
    rows: Sequence[Mapping[str, Any]],
    rounds: Sequence[Mapping[str, Any]],
    variant: str,
) -> AiSandboxReplayHighlightItem | None:
    row = _first_row(rows, scene_tag="opening_hook") or _first_row(rows)
    if row is None and not rounds:
        return None
    round_row = rounds[0] if rounds else {}
    profile, profile_zh = _variant_profile(variant)
    summary = (
        f"{profile} opening hook: "
        f"{_text(round_row.get('round_battle_log_summary')) or _readable_text(row)}"
    )
    summary_zh = (
        f"{profile_zh}开场钩子："
        f"{_text(round_row.get('round_battle_log_summary_zh')) or _readable_text_zh(row)}"
    )
    return _highlight(
        "opening_hook",
        summary,
        summary_zh,
        row or round_row,
    )


def _variant_style_highlight(
    rows: Sequence[Mapping[str, Any]],
    rounds: Sequence[Mapping[str, Any]],
    variant: str,
) -> AiSandboxReplayHighlightItem | None:
    if not rows and not rounds:
        return None
    highlight_type = {
        "locked-museum": "key_clue",
        "midnight-train": "danger_escalation",
    }.get(variant, "npc_pressure")
    row = (
        _first_row(rows, scene_tag=_variant_scene_tag(variant))
        or _first_player_row(rows)
        or _first_row(rows)
    )
    round_row = rounds[0] if rounds else {}
    profile, profile_zh = _variant_profile(variant)
    if variant == "locked-museum":
        summary = f"{profile}: archive, object, and evidence links are the main viewing thread."
        summary_zh = f"{profile_zh}：档案、展品、物证链是本局最值得看的线索路径。"
    elif variant == "midnight-train":
        summary = f"{profile}: movement, danger, and passenger urgency drive the replay."
        summary_zh = f"{profile_zh}：移动、危险与乘客时间压力推动回放节奏。"
    else:
        summary = f"{profile}: NPC testimony, witness pressure, and social contradiction carry the run."
        summary_zh = f"{profile_zh}：NPC 证词、目击压力与社交矛盾是本局看点。"
    return _highlight(highlight_type, summary, summary_zh, row or round_row)


def _player_reasoning_highlight(
    rows: Sequence[Mapping[str, Any]],
    variant: str,
) -> AiSandboxReplayHighlightItem | None:
    row = next(
        (
            item
            for item in rows
            if _text(item.get("action_choice_reason"))
            or _text(item.get("turn_readable_summary"))
        ),
        None,
    )
    if row is None:
        return None
    profile, profile_zh = _variant_profile(variant)
    action = _text(row.get("action_intent")) or "player-facing action"
    action_zh = _text(row.get("action_intent_zh")) or action
    reason = _text(row.get("action_choice_reason")) or _text(row.get("turn_readable_summary"))
    reason_zh = _text(row.get("action_choice_reason_zh")) or _text(
        row.get("turn_readable_summary_zh")
    )
    return _highlight(
        "player_reasoning",
        f"{profile}: player reasoning highlights {action} because {reason}.",
        f"{profile_zh}：玩家推理高亮为{action_zh}，原因是{reason_zh}。",
        row,
    )


def _next_hook_highlight(
    rows: Sequence[Mapping[str, Any]],
    rounds: Sequence[Mapping[str, Any]],
    battle_log: Mapping[str, Any],
    variant: str,
) -> AiSandboxReplayHighlightItem | None:
    round_row = next(
        (row for row in rounds if _text(row.get("round_next_hook"))),
        None,
    )
    if round_row is None:
        round_items = battle_log.get("rounds")
        if isinstance(round_items, Sequence) and not isinstance(round_items, str):
            round_row = next(
                (_mapping_row(row) for row in round_items if _mapping_row(row).get("round_next_hook")),
                None,
            )
    if round_row is None:
        return None
    profile, profile_zh = _variant_profile(variant)
    return _highlight(
        "next_hook",
        f"{profile}: next hook is {_text(round_row.get('round_next_hook'))}.",
        f"{profile_zh}：下一步钩子是{_text(round_row.get('round_next_hook_zh'))}。",
        _last_row(rows) or round_row,
    )


def _handoff_attention_highlight(
    rows: Sequence[Mapping[str, Any]],
    rounds: Sequence[Mapping[str, Any]],
    telemetry: Mapping[str, Any],
    variant: str,
) -> AiSandboxReplayHighlightItem:
    row = _last_row(rows) or (rounds[-1] if rounds else {})
    profile, profile_zh = _variant_profile(variant)
    quality = _text(telemetry.get("run_quality_label")) or "demo-ready"
    quality_zh = _text(telemetry.get("run_quality_label_zh")) or "可展示 Demo"
    return _highlight(
        "handoff_attention",
        f"{profile}: handoff should verify public highlights, rule cues, and next hook; run quality is {quality}.",
        f"{profile_zh}：交接时应核对公开高亮、规则提示和下一轮钩子；当前质量标签为{quality_zh}。",
        row,
    )


def _highlight(
    highlight_type: str,
    summary: str,
    summary_zh: str,
    row: Mapping[str, Any],
) -> AiSandboxReplayHighlightItem:
    validated = validate_highlight_type(highlight_type)
    return AiSandboxReplayHighlightItem(
        highlight_type=validated,
        highlight_type_zh=HIGHLIGHT_TYPE_ZH[validated],
        summary=summary.strip(),
        summary_zh=summary_zh.strip(),
        source_round=int(row.get("round_index", 1) or 1),
        related_action_intent=_text(row.get("action_intent")),
        related_keeper_response_type=_text(row.get("keeper_response_type")),
        related_scene_progression_tag=_text(row.get("scene_progression_tag")),
    )


def _dedupe_highlights(
    items: Sequence[AiSandboxReplayHighlightItem | None],
) -> list[AiSandboxReplayHighlightItem]:
    seen: set[str] = set()
    result: list[AiSandboxReplayHighlightItem] = []
    for item in items:
        if item is None or item.highlight_type in seen:
            continue
        seen.add(item.highlight_type)
        result.append(item)
    return result


def _fallback_highlights(variant: str) -> list[AiSandboxReplayHighlightItem]:
    profile, profile_zh = _variant_profile(variant)
    base_row = {"round_index": 1, "scene_progression_tag": "opening_hook"}
    return [
        _highlight(
            "opening_hook",
            f"{profile}: sparse replay still has a public-safe opening hook placeholder.",
            f"{profile_zh}：即使数据较少，也保留公开安全的开场钩子占位。",
            base_row,
        ),
        _highlight(
            "handoff_attention",
            f"{profile}: sparse replay requires operator review before handoff.",
            f"{profile_zh}：数据较少时，交接前需要 operator 人工审阅。",
            base_row,
        ),
    ]


def _handoff_notes(
    highlights: Sequence[AiSandboxReplayHighlightItem],
    variant: str,
) -> list[str]:
    profile, _ = _variant_profile(variant)
    return [
        f"Review {len(highlights)} public-safe replay highlights before handoff.",
        f"Confirm the {profile} next hook remains non-authoritative.",
    ]


def _handoff_notes_zh(
    highlights: Sequence[AiSandboxReplayHighlightItem],
    variant: str,
) -> list[str]:
    _, profile_zh = _variant_profile(variant)
    return [
        f"交接前先核对 {len(highlights)} 条公开安全回放高亮。",
        f"确认 {profile_zh} 的下一步钩子仍是非权威 artifact 摘要。",
    ]


def _attention_items(
    highlights: Sequence[AiSandboxReplayHighlightItem],
    telemetry: Mapping[str, Any],
) -> list[str]:
    quality = _text(telemetry.get("run_quality_label")) or "demo-ready"
    return [
        f"run_quality_label={quality}",
        f"operator_highlight_count={len(highlights)}",
        "requires_human_review_for_handoff=true",
    ]


def _attention_items_zh(
    highlights: Sequence[AiSandboxReplayHighlightItem],
    telemetry: Mapping[str, Any],
) -> list[str]:
    quality = _text(telemetry.get("run_quality_label_zh")) or "可展示 Demo"
    return [
        f"运行质量标签：{quality}",
        f"operator 高亮数量：{len(highlights)}",
        "交接前需要人工审阅。",
    ]


def _first_row(
    rows: Sequence[Mapping[str, Any]],
    *,
    scene_tag: str | None = None,
) -> Mapping[str, Any] | None:
    for row in rows:
        if scene_tag is None or row.get("scene_progression_tag") == scene_tag:
            return row
    return None


def _first_player_row(rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    return next((row for row in rows if row.get("action_intent")), None)


def _last_row(rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    return rows[-1] if rows else None


def _variant_scene_tag(variant: str) -> str:
    if variant == "locked-museum":
        return "object_examined"
    if variant == "midnight-train":
        return "danger_escalated"
    return "npc_pressure_changed"


def _variant_profile(variant: str) -> tuple[str, str]:
    if variant == "locked-museum":
        return (
            "locked-museum archive/object/evidence highlight profile",
            "locked-museum 档案 / 展品 / 物证链高亮风格",
        )
    if variant == "midnight-train":
        return (
            "midnight-train movement/danger/urgency highlight profile",
            "midnight-train 移动 / 危险 / 时间压力高亮风格",
        )
    return (
        "fog-hotel NPC/testimony/social pressure highlight profile",
        "fog-hotel NPC / 证词 / 社交压力高亮风格",
    )


def _normalize_variant(value: str) -> str:
    variant = str(value or "").strip()
    if variant in {"locked-museum", "midnight-train"}:
        return variant
    return "fog-hotel"


def _mapping_row(value: Any) -> JsonObject:
    if isinstance(value, Mapping):
        return dict(value)
    if hasattr(value, "to_payload"):
        payload = value.to_payload()
        if isinstance(payload, Mapping):
            return dict(payload)
    return {}


def _readable_text(row: Mapping[str, Any] | None) -> str:
    if row is None:
        return "public-safe replay opening"
    return _text(
        row.get("turn_readable_summary")
        or row.get("public_action_summary")
        or row.get("public_response_summary")
        or row.get("scene_progression_tag")
    )


def _readable_text_zh(row: Mapping[str, Any] | None) -> str:
    if row is None:
        return "公开安全的回放开场"
    return _text(
        row.get("turn_readable_summary_zh")
        or row.get("public_action_summary")
        or row.get("public_response_summary")
        or row.get("scene_progression_tag_zh")
    )


def _text(value: Any) -> str:
    return str(value or "").strip()
