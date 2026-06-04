from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint


JsonObject = dict[str, Any]

LEDGER_VERSION = "1.0"
LEDGER_ITEM_TYPES = (
    "public_fact",
    "npc_claim",
    "clue_thread",
    "open_question",
    "possible_contradiction",
    "location_thread",
    "pressure_thread",
    "next_priority",
)
LEDGER_ITEM_TYPE_ZH = {
    "public_fact": "公开事实",
    "npc_claim": "NPC 说法",
    "clue_thread": "线索线",
    "open_question": "未解问题",
    "possible_contradiction": "可能矛盾",
    "location_thread": "地点线",
    "pressure_thread": "压力线",
    "next_priority": "下一调查优先级",
}

FORBIDDEN_LEDGER_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "canonical_progression",
)


@dataclass(frozen=True)
class AiSandboxInvestigationLedgerItem:
    item_id: str
    item_type: str
    summary: str
    summary_zh: str
    source_round: int
    source_actor_id: str
    related_location: str = ""
    related_npc: str = ""
    related_clue: str = ""
    confidence: str = "medium"
    public_safe: bool = True
    not_authoritative: bool = True

    def __post_init__(self) -> None:
        validate_ledger_item_type(self.item_type)
        object.__setattr__(self, "public_safe", True)
        object.__setattr__(self, "not_authoritative", True)

    def to_payload(self) -> JsonObject:
        return {
            "item_id": self.item_id,
            "item_type": self.item_type,
            "item_type_zh": LEDGER_ITEM_TYPE_ZH[self.item_type],
            "summary": self.summary,
            "summary_zh": self.summary_zh,
            "source_round": self.source_round,
            "source_actor_id": self.source_actor_id,
            "related_location": self.related_location,
            "related_npc": self.related_npc,
            "related_clue": self.related_clue,
            "confidence": self.confidence,
            "public_safe": self.public_safe,
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxInvestigationContinuityLedger:
    ledger_version: str
    public_facts: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    npc_claims: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    clue_threads: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    open_questions: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    suspected_contradictions: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    location_threads: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    pressure_threads: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    next_investigation_priorities: tuple[AiSandboxInvestigationLedgerItem, ...] = ()
    last_round_summary: str = ""
    ledger_public_safe: bool = True
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        payload = {
            "ledger_version": self.ledger_version,
            "public_facts": _items_payload(self.public_facts),
            "npc_claims": _items_payload(self.npc_claims),
            "clue_threads": _items_payload(self.clue_threads),
            "open_questions": _items_payload(self.open_questions),
            "suspected_contradictions": _items_payload(self.suspected_contradictions),
            "location_threads": _items_payload(self.location_threads),
            "pressure_threads": _items_payload(self.pressure_threads),
            "last_round_summary": self.last_round_summary,
            "next_investigation_priorities": _items_payload(
                self.next_investigation_priorities
            ),
            "ledger_public_safe": True,
            "not_authoritative": True,
        }
        payload["ledger_item_counts"] = ledger_item_counts(payload)
        payload["open_question_count"] = len(self.open_questions)
        payload["possible_contradiction_count"] = len(self.suspected_contradictions)
        payload["clue_thread_count"] = len(self.clue_threads)
        payload["ledger_fingerprint"] = stable_fingerprint(payload)
        return payload


def validate_ledger_item_type(value: str) -> str:
    item_type = str(value or "").strip()
    if item_type not in LEDGER_ITEM_TYPES:
        raise ValueError(f"Unsupported investigation ledger item type: {value}")
    return item_type


def build_empty_investigation_continuity_ledger() -> JsonObject:
    return AiSandboxInvestigationContinuityLedger(
        ledger_version=LEDGER_VERSION,
    ).to_payload()


def build_investigation_continuity_ledger(
    timeline: Sequence[Any],
    *,
    variant: str = "fog-hotel",
) -> JsonObject:
    events = [_event_row(event) for event in timeline]
    items = _dedupe_items(
        [
            item
            for event in events
            for item in _items_from_event(event, variant=_normalize_variant(variant))
        ]
    )
    by_type = _items_by_type(items)
    last_round = max((_int(event.get("round_index")) for event in events), default=0)
    last_round_summary = _last_round_summary(events, last_round)
    ledger = AiSandboxInvestigationContinuityLedger(
        ledger_version=LEDGER_VERSION,
        public_facts=tuple(by_type["public_fact"][:6]),
        npc_claims=tuple(by_type["npc_claim"][:6]),
        clue_threads=tuple(by_type["clue_thread"][:8]),
        open_questions=tuple(by_type["open_question"][:6]),
        suspected_contradictions=tuple(by_type["possible_contradiction"][:4]),
        location_threads=tuple(by_type["location_thread"][:5]),
        pressure_threads=tuple(by_type["pressure_thread"][:5]),
        next_investigation_priorities=tuple(by_type["next_priority"][:5]),
        last_round_summary=last_round_summary,
    )
    return _sanitize_ledger_payload(ledger.to_payload())


def build_ledger_updates_by_round(
    timeline: Sequence[Any],
    *,
    variant: str = "fog-hotel",
) -> list[JsonObject]:
    rows = [_event_row(event) for event in timeline]
    rounds = sorted({_int(row.get("round_index")) for row in rows if _int(row.get("round_index"))})
    updates: list[JsonObject] = []
    for round_index in rounds:
        ledger = build_investigation_continuity_ledger(
            [row for row in rows if _int(row.get("round_index")) <= round_index],
            variant=variant,
        )
        counts = ledger_item_counts(ledger)
        updates.append(
            {
                "round_index": round_index,
                "ledger_item_counts": counts,
                "open_question_count": counts["open_question"],
                "possible_contradiction_count": counts["possible_contradiction"],
                "clue_thread_count": counts["clue_thread"],
                "ledger_public_safe": True,
                "not_authoritative": True,
            }
        )
    return updates


def ledger_item_counts(ledger_payload: Mapping[str, Any]) -> dict[str, int]:
    return {
        "public_fact": len(_list(ledger_payload.get("public_facts"))),
        "npc_claim": len(_list(ledger_payload.get("npc_claims"))),
        "clue_thread": len(_list(ledger_payload.get("clue_threads"))),
        "open_question": len(_list(ledger_payload.get("open_questions"))),
        "possible_contradiction": len(
            _list(ledger_payload.get("suspected_contradictions"))
        ),
        "location_thread": len(_list(ledger_payload.get("location_threads"))),
        "pressure_thread": len(_list(ledger_payload.get("pressure_threads"))),
        "next_priority": len(
            _list(ledger_payload.get("next_investigation_priorities"))
        ),
    }


def build_compact_ledger_prompt_context(
    timeline: Sequence[Any],
    *,
    variant: str = "fog-hotel",
    max_bullets: int = 5,
) -> dict[str, str]:
    ledger = build_investigation_continuity_ledger(timeline, variant=variant)
    bullets = _compact_bullets(ledger, max_bullets=max(3, min(max_bullets, 5)))
    if not bullets:
        return {
            "ledger_context_included": "false",
            "ledger_public_safe": "true",
        }
    return {
        "ledger_context_included": "true",
        "ledger_public_safe": "true",
        "known_public_facts": _join_bullets(ledger.get("public_facts"), 2),
        "npc_claims_to_consider": _join_bullets(ledger.get("npc_claims"), 2),
        "open_questions_to_advance": _join_bullets(ledger.get("open_questions"), 2),
        "possible_contradictions_to_check": _join_bullets(
            ledger.get("suspected_contradictions"),
            2,
        ),
        "next_investigation_priorities": _join_bullets(
            ledger.get("next_investigation_priorities"),
            2,
        ),
        "compact_ledger_context": " | ".join(bullets),
        "do_not_contradict_public_facts": "true",
        "advance_one_open_question_if_possible": "true",
        "public_ledger_instruction": (
            "Use the public ledger to maintain continuity, but do not invent hidden facts. "
            "If a contradiction appears, phrase it as possible, not confirmed. "
            "Advance one open question or clue thread if possible."
        ),
    }


def _items_from_event(
    event: Mapping[str, Any],
    *,
    variant: str,
) -> tuple[AiSandboxInvestigationLedgerItem, ...]:
    round_index = _int(event.get("round_index"))
    actor_id = _text(event.get("actor_id")) or "unknown"
    action = _text(event.get("action_intent"))
    keeper = _text(event.get("keeper_response_type"))
    scene = _text(event.get("scene_progression_tag"))
    readable = _summary_text(event)
    readable_zh = _summary_text_zh(event)
    items: list[AiSandboxInvestigationLedgerItem] = []
    if readable:
        items.append(
            _item(
                item_type="public_fact",
                summary=_truncate(readable),
                summary_zh=_truncate(readable_zh or readable),
                source_round=round_index,
                source_actor_id=actor_id,
                seed=f"{actor_id}:{scene}:fact",
            )
        )
    if _is_npc_claim(action, keeper, readable, variant):
        items.append(
            _item(
                item_type="npc_claim",
                summary=_variant_npc_summary(variant, readable),
                summary_zh=_variant_npc_summary_zh(variant, readable_zh or readable),
                source_round=round_index,
                source_actor_id=actor_id,
                related_npc=_variant_npc_label(variant),
                seed=f"{actor_id}:{round_index}:npc",
            )
        )
    if _is_clue_thread(action, keeper, scene, event, variant):
        items.append(
            _item(
                item_type="clue_thread",
                summary=_variant_clue_summary(variant, action, scene, event),
                summary_zh=_variant_clue_summary_zh(variant, action, scene, event),
                source_round=round_index,
                source_actor_id=actor_id,
                related_clue=_related_clue(event, variant),
                seed=f"{actor_id}:{round_index}:clue:{action}:{scene}",
            )
        )
    if _is_location_thread(action, scene, readable, variant):
        items.append(
            _item(
                item_type="location_thread",
                summary=_variant_location_summary(variant, action, scene),
                summary_zh=_variant_location_summary_zh(variant, action, scene),
                source_round=round_index,
                source_actor_id=actor_id,
                related_location=_variant_location_label(variant),
                seed=f"{actor_id}:{round_index}:location",
            )
        )
    if _is_pressure_thread(action, keeper, scene, readable, variant):
        items.append(
            _item(
                item_type="pressure_thread",
                summary=_variant_pressure_summary(variant, action, keeper, scene),
                summary_zh=_variant_pressure_summary_zh(variant, action, keeper, scene),
                source_round=round_index,
                source_actor_id=actor_id,
                seed=f"{actor_id}:{round_index}:pressure:{action}:{keeper}",
            )
        )
    if _should_track_open_question(action, keeper, scene, event):
        items.append(
            _item(
                item_type="open_question",
                summary=_variant_open_question(variant, action, keeper, scene),
                summary_zh=_variant_open_question_zh(variant, action, keeper, scene),
                source_round=round_index,
                source_actor_id=actor_id,
                seed=f"{actor_id}:{round_index}:question:{action}:{keeper}",
            )
        )
    if _is_possible_contradiction(action, keeper, readable, variant):
        items.append(
            _item(
                item_type="possible_contradiction",
                summary=_variant_possible_contradiction(variant),
                summary_zh=_variant_possible_contradiction_zh(variant),
                source_round=round_index,
                source_actor_id=actor_id,
                related_npc=_variant_npc_label(variant),
                seed=f"{actor_id}:{round_index}:possible-contradiction",
            )
        )
    if action or keeper:
        items.append(
            _item(
                item_type="next_priority",
                summary=_variant_next_priority(variant, action, keeper, scene),
                summary_zh=_variant_next_priority_zh(variant, action, keeper, scene),
                source_round=round_index,
                source_actor_id=actor_id,
                seed=f"{actor_id}:{round_index}:priority:{action}:{keeper}",
            )
        )
    return tuple(items)


def _item(
    *,
    item_type: str,
    summary: str,
    summary_zh: str,
    source_round: int,
    source_actor_id: str,
    seed: str,
    related_location: str = "",
    related_npc: str = "",
    related_clue: str = "",
) -> AiSandboxInvestigationLedgerItem:
    return AiSandboxInvestigationLedgerItem(
        item_id=f"ledger-{stable_fingerprint({'seed': seed})[:12]}",
        item_type=item_type,
        summary=_public_safe_text(summary),
        summary_zh=_public_safe_text(summary_zh),
        source_round=source_round,
        source_actor_id=_public_safe_text(source_actor_id),
        related_location=_public_safe_text(related_location),
        related_npc=_public_safe_text(related_npc),
        related_clue=_public_safe_text(related_clue),
    )


def _dedupe_items(
    items: Sequence[AiSandboxInvestigationLedgerItem],
) -> tuple[AiSandboxInvestigationLedgerItem, ...]:
    seen: set[tuple[str, str, str]] = set()
    deduped: list[AiSandboxInvestigationLedgerItem] = []
    for item in items:
        key = (item.item_type, item.summary, item.related_clue or item.related_npc)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return tuple(deduped)


def _items_by_type(
    items: Sequence[AiSandboxInvestigationLedgerItem],
) -> defaultdict[str, list[AiSandboxInvestigationLedgerItem]]:
    grouped: defaultdict[str, list[AiSandboxInvestigationLedgerItem]] = defaultdict(list)
    for item in items:
        grouped[item.item_type].append(item)
    return grouped


def _items_payload(items: Sequence[AiSandboxInvestigationLedgerItem]) -> list[JsonObject]:
    return [item.to_payload() for item in items]


def _sanitize_ledger_payload(payload: JsonObject) -> JsonObject:
    text = json_dumps(payload)
    if any(marker in text for marker in FORBIDDEN_LEDGER_MARKERS):
        return build_empty_investigation_continuity_ledger()
    return payload


def _compact_bullets(
    ledger: Mapping[str, Any],
    *,
    max_bullets: int,
) -> tuple[str, ...]:
    buckets = (
        ledger.get("public_facts"),
        ledger.get("npc_claims"),
        ledger.get("clue_threads"),
        ledger.get("open_questions"),
        ledger.get("suspected_contradictions"),
        ledger.get("next_investigation_priorities"),
    )
    bullets: list[str] = []
    for bucket in buckets:
        for item in _list(bucket):
            summary = _text(_mapping(item).get("summary"))
            if summary and summary not in bullets:
                bullets.append(_truncate(summary, limit=90))
            if len(bullets) >= max_bullets:
                return tuple(bullets)
    return tuple(bullets)


def _join_bullets(value: Any, limit: int) -> str:
    summaries = [
        _truncate(_text(_mapping(item).get("summary")), limit=90)
        for item in _list(value)[:limit]
        if _text(_mapping(item).get("summary"))
    ]
    return " | ".join(summaries)


def _last_round_summary(events: Sequence[Mapping[str, Any]], round_index: int) -> str:
    if round_index <= 0:
        return ""
    summaries = [
        _summary_text(event)
        for event in events
        if _int(event.get("round_index")) == round_index and _summary_text(event)
    ]
    return _truncate(" | ".join(summaries[:3]), limit=240)


def _event_row(event: Any) -> JsonObject:
    if isinstance(event, Mapping):
        metadata = dict(event.get("metadata") or {})
        row = {**metadata, **dict(event)}
        row.pop("metadata", None)
        return row
    metadata = dict(getattr(event, "metadata", {}) or {})
    return {
        **metadata,
        "event_id": getattr(event, "event_id", ""),
        "round_index": getattr(event, "round_index", 0),
        "actor_id": getattr(event, "actor_id", ""),
        "event_kind": getattr(getattr(event, "event_kind", ""), "value", ""),
        "not_authoritative": getattr(event, "not_authoritative", True),
    }


def _is_npc_claim(action: str, keeper: str, readable: str, variant: str) -> bool:
    text = f"{action} {keeper} {readable}".casefold()
    return (
        action in {"ask_npc", "press_for_truth"}
        or "npc" in text
        or "witness" in text
        or variant in {"fog-hotel", "midnight-train"} and action == "ask_npc"
    )


def _is_clue_thread(
    action: str,
    keeper: str,
    scene: str,
    event: Mapping[str, Any],
    variant: str,
) -> bool:
    clue_refs = _list(event.get("discovered_clue_refs")) + _list(
        event.get("uncertain_clue_refs")
    )
    text = f"{action} {keeper} {scene} {json_dumps(event)}".casefold()
    return bool(clue_refs) or any(
        token in text
        for token in (
            "clue",
            "evidence",
            "archive",
            "object",
            "exhibit",
            "ledger",
            "room",
            "ticket",
            "timetable",
        )
    ) or variant == "locked-museum" and action in {
        "inspect_object",
        "research_archive",
        "cross_check_clue",
        "test_hypothesis",
    } or variant == "fog-hotel" and action in {
        "ask_npc",
        "inspect_scene",
        "cross_check_clue",
        "press_for_truth",
    }


def _is_location_thread(
    action: str,
    scene: str,
    readable: str,
    variant: str,
) -> bool:
    text = f"{action} {scene} {readable}".casefold()
    return action == "move_to_location" or any(
        token in text for token in ("location", "carriage", "room", "exhibit")
    ) or variant == "midnight-train" and action in {"move_to_location", "avoid_danger"}


def _is_pressure_thread(
    action: str,
    keeper: str,
    scene: str,
    readable: str,
    variant: str,
) -> bool:
    text = f"{action} {keeper} {scene} {readable}".casefold()
    return keeper == "raise_pressure" or action in {"avoid_danger", "press_for_truth"} or any(
        token in text for token in ("pressure", "danger", "urgency", "deadline")
    ) or variant in {"fog-hotel", "midnight-train"} and scene == "pressure_escalated"


def _should_track_open_question(
    action: str,
    keeper: str,
    scene: str,
    event: Mapping[str, Any],
) -> bool:
    return bool(action or keeper or "clue" in scene or _summary_text(event))


def _is_possible_contradiction(
    action: str,
    keeper: str,
    readable: str,
    variant: str,
) -> bool:
    text = f"{action} {keeper} {readable}".casefold()
    return (
        "contradiction" in text
        or "cross_check" in action
        or action == "press_for_truth"
        or variant == "fog-hotel" and action in {"ask_npc", "press_for_truth"}
    )


def _variant_npc_summary(variant: str, readable: str) -> str:
    if variant == "midnight-train":
        return "Passenger or conductor claim should be checked against the timetable pressure."
    if variant == "fog-hotel":
        return "Witness or hotel staff claim should be compared with room and ledger evidence."
    return readable or "NPC-facing claim recorded for public-safe comparison."


def _variant_npc_summary_zh(variant: str, readable: str) -> str:
    if variant == "midnight-train":
        return "乘客或列车员说法需要和时刻表压力交叉核对。"
    if variant == "fog-hotel":
        return "目击者或旅店人员说法需要和房间、登记簿线索交叉核对。"
    return readable or "记录一条公开安全的 NPC 说法，用于后续比较。"


def _variant_clue_summary(
    variant: str,
    action: str,
    scene: str,
    event: Mapping[str, Any],
) -> str:
    if variant == "locked-museum":
        return "Archive, object, exhibit, or security evidence remains an active clue thread."
    if variant == "midnight-train":
        return "Ticket, carriage, conductor, timetable, or passenger clue remains active."
    refs = _list(event.get("discovered_clue_refs")) or _list(event.get("uncertain_clue_refs"))
    if refs:
        return f"Public clue reference remains active: {', '.join(map(str, refs[:2]))}."
    return f"Clue thread advanced through {action or scene or 'public scene context'}."


def _variant_clue_summary_zh(
    variant: str,
    action: str,
    scene: str,
    event: Mapping[str, Any],
) -> str:
    if variant == "locked-museum":
        return "档案、展品、物证或安保记录仍是活跃线索线。"
    if variant == "midnight-train":
        return "车票、车厢、列车员、时刻表或乘客传闻仍是活跃线索线。"
    refs = _list(event.get("discovered_clue_refs")) or _list(event.get("uncertain_clue_refs"))
    if refs:
        return f"公开线索引用仍需跟进：{', '.join(map(str, refs[:2]))}。"
    return f"线索线通过 {action or scene or '公开场景上下文'} 推进。"


def _variant_location_summary(variant: str, action: str, scene: str) -> str:
    if variant == "midnight-train":
        return "Train carriage movement remains part of the investigation thread."
    if variant == "locked-museum":
        return "Museum exhibit or archive location remains part of the evidence path."
    return "Hotel room, lobby, or fog-bound location remains part of the public thread."


def _variant_location_summary_zh(variant: str, action: str, scene: str) -> str:
    if variant == "midnight-train":
        return "车厢移动仍是调查线的一部分。"
    if variant == "locked-museum":
        return "博物馆展厅或档案位置仍是物证链的一部分。"
    return "旅店房间、大堂或雾中地点仍是公开调查线。"


def _variant_pressure_summary(
    variant: str,
    action: str,
    keeper: str,
    scene: str,
) -> str:
    if variant == "midnight-train":
        return "Deadline, passenger pressure, or danger remains unresolved."
    if variant == "fog-hotel":
        return "Claustrophobic witness or unnatural pressure remains unresolved."
    return "Puzzle pressure remains unresolved until the evidence chain is tested."


def _variant_pressure_summary_zh(
    variant: str,
    action: str,
    keeper: str,
    scene: str,
) -> str:
    if variant == "midnight-train":
        return "午夜期限、乘客压力或危险仍未解决。"
    if variant == "fog-hotel":
        return "封闭旅店中的证词压力或异常压力仍未解决。"
    return "谜题压力需要通过物证链验证后才算解决。"


def _variant_open_question(
    variant: str,
    action: str,
    keeper: str,
    scene: str,
) -> str:
    if variant == "locked-museum":
        return "Which archive, exhibit, security log, or mechanism should be tested next?"
    if variant == "midnight-train":
        return "Which passenger, carriage, ticket, or timetable pressure should be advanced next?"
    return "Which witness claim, guest ledger entry, or room evidence should be checked next?"


def _variant_open_question_zh(
    variant: str,
    action: str,
    keeper: str,
    scene: str,
) -> str:
    if variant == "locked-museum":
        return "下一步要验证哪条档案、展品、安保记录或机关线索？"
    if variant == "midnight-train":
        return "下一步要推进哪位乘客、哪节车厢、哪张车票或哪条时刻表压力？"
    return "下一步要核对哪条证词、登记簿记录或房间证据？"


def _variant_possible_contradiction(variant: str) -> str:
    if variant == "locked-museum":
        return "Possible contradiction between exhibit evidence and archive/security records."
    if variant == "midnight-train":
        return "Possible contradiction between passenger claim, ticket, carriage movement, or timetable."
    return "Possible contradiction between witness testimony, guest ledger, or room evidence."


def _variant_possible_contradiction_zh(variant: str) -> str:
    if variant == "locked-museum":
        return "展品证据与档案 / 安保记录之间可能存在矛盾。"
    if variant == "midnight-train":
        return "乘客说法、车票、车厢移动或时刻表之间可能存在矛盾。"
    return "目击证词、住客登记簿或房间证据之间可能存在矛盾。"


def _variant_next_priority(
    variant: str,
    action: str,
    keeper: str,
    scene: str,
) -> str:
    if variant == "locked-museum":
        return "Advance one evidence-chain clue before introducing a new exhibit beat."
    if variant == "midnight-train":
        return "Advance one passenger or carriage thread before the deadline pressure resets."
    return "Advance one witness, ledger, or room-evidence question before adding new fog pressure."


def _variant_next_priority_zh(
    variant: str,
    action: str,
    keeper: str,
    scene: str,
) -> str:
    if variant == "locked-museum":
        return "先推进一条物证链线索，再引入新的展品节拍。"
    if variant == "midnight-train":
        return "在期限压力重置前，先推进一条乘客或车厢线。"
    return "先推进一条证词、登记簿或房间证据问题，再增加新的雾中压力。"


def _related_clue(event: Mapping[str, Any], variant: str) -> str:
    refs = _list(event.get("discovered_clue_refs")) or _list(event.get("uncertain_clue_refs"))
    if refs:
        return _text(refs[0])
    return {
        "locked-museum": "archive-object-security",
        "midnight-train": "ticket-carriage-timetable",
    }.get(variant, "testimony-ledger-room")


def _variant_npc_label(variant: str) -> str:
    return {
        "locked-museum": "museum staff or guard",
        "midnight-train": "passenger or conductor",
    }.get(variant, "hotel witness")


def _variant_location_label(variant: str) -> str:
    return {
        "locked-museum": "museum exhibit/archive",
        "midnight-train": "moving train carriage",
    }.get(variant, "fog hotel")


def _summary_text(event: Mapping[str, Any]) -> str:
    return _text(
        event.get("turn_readable_summary")
        or event.get("public_action_summary")
        or event.get("public_response_summary")
    )


def _summary_text_zh(event: Mapping[str, Any]) -> str:
    return _text(
        event.get("turn_readable_summary_zh")
        or event.get("public_action_summary")
        or event.get("public_response_summary")
    )


def _normalize_variant(value: str) -> str:
    normalized = str(value or "fog-hotel").strip().casefold()
    return normalized if normalized in {"fog-hotel", "locked-museum", "midnight-train"} else "fog-hotel"


def _public_safe_text(value: Any) -> str:
    text = _truncate(_text(value), limit=180)
    lowered = text.casefold()
    if any(marker.casefold() in lowered for marker in FORBIDDEN_LEDGER_MARKERS):
        return ""
    return text


def _truncate(value: str, *, limit: int = 180) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def _text(value: Any) -> str:
    return str(value or "").strip()


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    text = str(value or "").strip()
    return int(text) if text.isdigit() else 0


def json_dumps(value: Any) -> str:
    return stable_json_dumps(value)


def stable_json_dumps(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
