from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint


JsonObject = dict[str, Any]

CLUE_GRAPH_VERSION = "1.0"
CLUE_TYPES = (
    "physical_evidence",
    "testimony",
    "document",
    "location_detail",
    "timeline_detail",
    "pressure_signal",
    "contradiction_marker",
    "open_question_link",
)
RELATION_TYPES = (
    "supports",
    "challenges",
    "depends_on",
    "unlocks",
    "reframes",
    "raises_question",
    "connects_location",
    "connects_npc_claim",
)
CLUE_TYPE_ZH = {
    "physical_evidence": "物证",
    "testimony": "证词",
    "document": "文档",
    "location_detail": "地点细节",
    "timeline_detail": "时间线细节",
    "pressure_signal": "压力信号",
    "contradiction_marker": "矛盾标记",
    "open_question_link": "未解问题关联",
}
FORBIDDEN_CLUE_GRAPH_MARKERS = (
    "raw_context",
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
    "kp-only truth raw",
    "player-private raw",
)


@dataclass(frozen=True)
class AiSandboxClueNode:
    clue_id: str
    clue_label: str
    clue_label_zh: str
    clue_type: str
    source_round: int
    source_actor_id: str
    related_location: str = ""
    related_npc_id: str = ""
    related_claim_id: str = ""
    supports_claim_ids: tuple[str, ...] = ()
    challenges_claim_ids: tuple[str, ...] = ()
    advances_open_question_ids: tuple[str, ...] = ()
    unlocks_clue_ids: tuple[str, ...] = ()
    confidence: str = "medium"
    public_safe: bool = True
    not_authoritative: bool = True

    def __post_init__(self) -> None:
        validate_clue_type(self.clue_type)
        object.__setattr__(self, "public_safe", True)
        object.__setattr__(self, "not_authoritative", True)

    def to_payload(self) -> JsonObject:
        return {
            "clue_id": self.clue_id,
            "clue_label": self.clue_label,
            "clue_label_zh": self.clue_label_zh,
            "clue_type": self.clue_type,
            "clue_type_zh": CLUE_TYPE_ZH[self.clue_type],
            "source_round": self.source_round,
            "source_actor_id": self.source_actor_id,
            "related_location": self.related_location,
            "related_npc_id": self.related_npc_id,
            "related_claim_id": self.related_claim_id,
            "supports_claim_ids": list(self.supports_claim_ids),
            "challenges_claim_ids": list(self.challenges_claim_ids),
            "advances_open_question_ids": list(self.advances_open_question_ids),
            "unlocks_clue_ids": list(self.unlocks_clue_ids),
            "confidence": self.confidence,
            "public_safe": True,
            "not_authoritative": True,
        }


@dataclass(frozen=True)
class AiSandboxClueEdge:
    edge_id: str
    from_clue_id: str
    to_target_id: str
    to_target_type: str
    relation_type: str
    relation_summary: str
    relation_summary_zh: str
    source_round: int
    public_safe: bool = True
    not_authoritative: bool = True

    def __post_init__(self) -> None:
        validate_relation_type(self.relation_type)
        object.__setattr__(self, "public_safe", True)
        object.__setattr__(self, "not_authoritative", True)

    def to_payload(self) -> JsonObject:
        return {
            "edge_id": self.edge_id,
            "from_clue_id": self.from_clue_id,
            "to_target_id": self.to_target_id,
            "to_target_type": self.to_target_type,
            "relation_type": self.relation_type,
            "relation_summary": self.relation_summary,
            "relation_summary_zh": self.relation_summary_zh,
            "source_round": self.source_round,
            "public_safe": True,
            "not_authoritative": True,
        }


def validate_clue_type(value: str) -> str:
    clue_type = str(value or "").strip()
    if clue_type not in CLUE_TYPES:
        raise ValueError(f"Unsupported clue type: {value}")
    return clue_type


def validate_relation_type(value: str) -> str:
    relation_type = str(value or "").strip()
    if relation_type not in RELATION_TYPES:
        raise ValueError(f"Unsupported clue relation type: {value}")
    return relation_type


def build_empty_clue_graph_consistency() -> JsonObject:
    payload: JsonObject = {
        "clue_graph_version": CLUE_GRAPH_VERSION,
        "clue_nodes": [],
        "clue_edges": [],
        "clue_graph_updates_by_round": [],
        "clue_graph_context_included": False,
        "clue_graph_public_safe": True,
        "not_authoritative": True,
        "clue_node_count": 0,
        "clue_edge_count": 0,
        "npc_claim_support_edge_count": 0,
        "npc_claim_challenge_edge_count": 0,
        "open_question_clue_link_count": 0,
        "orphan_clue_count": 0,
    }
    payload["clue_graph_fingerprint"] = stable_fingerprint(payload)
    return payload


def build_clue_graph_consistency(
    timeline: Sequence[Any],
    *,
    continuity_ledger: Mapping[str, Any] | None = None,
    npc_claim_memory: Mapping[str, Any] | None = None,
    variant: str = "fog-hotel",
    _include_updates: bool = True,
) -> JsonObject:
    rows = tuple(_event_row(event) for event in timeline)
    ledger = _mapping(continuity_ledger)
    npc_memory = _mapping(npc_claim_memory)
    if not rows and not ledger and not npc_memory:
        return build_empty_clue_graph_consistency()
    if _contains_forbidden_marker((rows, ledger, npc_memory)):
        return build_empty_clue_graph_consistency()
    nodes = _dedupe_nodes(
        (
            *_nodes_from_ledger(ledger, variant=_normalize_variant(variant)),
            *_nodes_from_timeline(rows, variant=_normalize_variant(variant)),
            *_nodes_from_open_questions(ledger, variant=_normalize_variant(variant)),
            *_nodes_from_contradictions(ledger, variant=_normalize_variant(variant)),
        )
    )
    edges = _dedupe_edges(
        (
            *_claim_edges(nodes, npc_memory),
            *_open_question_edges(nodes, ledger),
            *_dependency_edges(nodes),
        )
    )
    updates = (
        build_clue_graph_updates_by_round(
            rows,
            continuity_ledger=ledger,
            npc_claim_memory=npc_memory,
            variant=_normalize_variant(variant),
        )
        if _include_updates
        else []
    )
    payload: JsonObject = {
        "clue_graph_version": CLUE_GRAPH_VERSION,
        "clue_nodes": [node.to_payload() for node in nodes],
        "clue_edges": [edge.to_payload() for edge in edges],
        "clue_graph_updates_by_round": updates,
        "clue_graph_context_included": bool(nodes),
        "clue_graph_public_safe": True,
        "not_authoritative": True,
        "clue_node_count": len(nodes),
        "clue_edge_count": len(edges),
        "npc_claim_support_edge_count": sum(
            1 for edge in edges if edge.relation_type == "supports"
        ),
        "npc_claim_challenge_edge_count": sum(
            1 for edge in edges if edge.relation_type == "challenges"
        ),
        "open_question_clue_link_count": sum(
            1 for edge in edges if edge.relation_type == "raises_question"
        ),
        "orphan_clue_count": count_orphan_clues(nodes, edges),
    }
    payload["clue_graph_fingerprint"] = stable_fingerprint(payload)
    return _sanitize_payload(payload)


def build_clue_graph_updates_by_round(
    timeline: Sequence[Any],
    *,
    continuity_ledger: Mapping[str, Any] | None = None,
    npc_claim_memory: Mapping[str, Any] | None = None,
    variant: str = "fog-hotel",
) -> list[JsonObject]:
    rows = tuple(_event_row(event) for event in timeline)
    rounds = sorted({_int(row.get("round_index")) for row in rows if _int(row.get("round_index"))})
    updates: list[JsonObject] = []
    for round_index in rounds:
        partial_rows = tuple(row for row in rows if _int(row.get("round_index")) <= round_index)
        graph = build_clue_graph_consistency(
            partial_rows,
            continuity_ledger=_partial_by_round(_mapping(continuity_ledger), round_index),
            npc_claim_memory=_partial_npc_memory(_mapping(npc_claim_memory), round_index),
            variant=variant,
            _include_updates=False,
        )
        updates.append(
            {
                "round_index": round_index,
                "clue_node_count": graph["clue_node_count"],
                "clue_edge_count": graph["clue_edge_count"],
                "npc_claim_support_edge_count": graph["npc_claim_support_edge_count"],
                "npc_claim_challenge_edge_count": graph["npc_claim_challenge_edge_count"],
                "open_question_clue_link_count": graph["open_question_clue_link_count"],
                "orphan_clue_count": graph["orphan_clue_count"],
                "clue_graph_public_safe": True,
                "not_authoritative": True,
            }
        )
    return updates


def build_compact_clue_graph_prompt_context(
    timeline: Sequence[Any],
    *,
    continuity_ledger: Mapping[str, Any] | None = None,
    npc_claim_memory: Mapping[str, Any] | None = None,
    variant: str = "fog-hotel",
    max_bullets: int = 5,
) -> dict[str, str]:
    graph = build_clue_graph_consistency(
        timeline,
        continuity_ledger=continuity_ledger,
        npc_claim_memory=npc_claim_memory,
        variant=variant,
    )
    nodes = _list(graph.get("clue_nodes"))
    edges = _list(graph.get("clue_edges"))
    bullets = _compact_bullets(nodes, edges, max_bullets=max(3, min(max_bullets, 5)))
    if not bullets:
        return {
            "clue_graph_context_included": "false",
            "clue_graph_public_safe": "true",
            "clue_graph_version": CLUE_GRAPH_VERSION,
        }
    return {
        "clue_graph_context_included": "true",
        "clue_graph_public_safe": "true",
        "clue_graph_version": CLUE_GRAPH_VERSION,
        "clue_node_count": str(_int(graph.get("clue_node_count"))),
        "clue_edge_count": str(_int(graph.get("clue_edge_count"))),
        "orphan_clue_count": str(_int(graph.get("orphan_clue_count"))),
        "compact_clue_graph_context": " | ".join(bullets),
        "clue_graph_advancement_instruction": (
            "Use clue graph context to advance one unresolved clue or open question."
        ),
        "clue_graph_truth_boundary": "Do not invent hidden truth.",
        "clue_graph_hypothesis_boundary": (
            "Treat clue relations as public hypotheses, not canonical truth."
        ),
        "clue_graph_action_instruction": (
            "Prefer actions that connect, test, or reframe existing clues."
        ),
    }


def count_orphan_clues(
    nodes: Sequence[AiSandboxClueNode] | Sequence[Mapping[str, Any]],
    edges: Sequence[AiSandboxClueEdge] | Sequence[Mapping[str, Any]],
) -> int:
    node_ids = {_node_id(node) for node in nodes if _node_id(node)}
    linked = {
        clue_id
        for edge in edges
        for clue_id in (_edge_from(edge), _edge_to_if_clue(edge))
        if clue_id in node_ids
    }
    return len(node_ids - linked) if node_ids else 0


def _nodes_from_ledger(
    ledger: Mapping[str, Any],
    *,
    variant: str,
) -> tuple[AiSandboxClueNode, ...]:
    nodes: list[AiSandboxClueNode] = []
    for item in _list(ledger.get("clue_threads")):
        row = _mapping(item)
        nodes.append(
            _node(
                clue_type=_clue_type_from_text(row.get("summary"), variant=variant),
                label=_public_safe_text(row.get("summary"))
                or _variant_clue_label(variant),
                label_zh=_public_safe_text(row.get("summary_zh"))
                or _variant_clue_label_zh(variant),
                source_round=_int(row.get("source_round")),
                source_actor_id=_public_safe_text(row.get("source_actor_id")) or "ledger",
                related_location=_public_safe_text(row.get("related_location")),
                related_npc_id=_public_safe_text(row.get("related_npc")),
                seed=("ledger-clue", row.get("item_id"), row.get("summary")),
            )
        )
    return tuple(nodes)


def _nodes_from_timeline(
    rows: Sequence[Mapping[str, Any]],
    *,
    variant: str,
) -> tuple[AiSandboxClueNode, ...]:
    nodes: list[AiSandboxClueNode] = []
    for row in rows:
        for clue_ref in _clue_refs(row):
            nodes.append(
                _node(
                    clue_type=_clue_type_from_text(clue_ref, variant=variant),
                    label=clue_ref,
                    label_zh=_variant_clue_label_zh(variant),
                    source_round=_int(row.get("round_index")),
                    source_actor_id=_public_safe_text(row.get("actor_id")) or "timeline",
                    related_location=_variant_location_label(variant),
                    seed=("timeline-clue", row.get("event_id"), clue_ref),
                )
            )
    return tuple(nodes)


def _nodes_from_open_questions(
    ledger: Mapping[str, Any],
    *,
    variant: str,
) -> tuple[AiSandboxClueNode, ...]:
    nodes: list[AiSandboxClueNode] = []
    for item in _list(ledger.get("open_questions")):
        row = _mapping(item)
        nodes.append(
            _node(
                clue_type="open_question_link",
                label=_public_safe_text(row.get("summary"))
                or _variant_open_question_label(variant),
                label_zh=_public_safe_text(row.get("summary_zh"))
                or _variant_open_question_label_zh(variant),
                source_round=_int(row.get("source_round")),
                source_actor_id=_public_safe_text(row.get("source_actor_id")) or "ledger",
                seed=("open-question", row.get("item_id"), row.get("summary")),
            )
        )
    return tuple(nodes[:4])


def _nodes_from_contradictions(
    ledger: Mapping[str, Any],
    *,
    variant: str,
) -> tuple[AiSandboxClueNode, ...]:
    nodes: list[AiSandboxClueNode] = []
    for item in _list(ledger.get("suspected_contradictions")):
        row = _mapping(item)
        nodes.append(
            _node(
                clue_type="contradiction_marker",
                label=_ensure_possible_wording(row.get("summary"))
                or _variant_contradiction_label(variant),
                label_zh=_public_safe_text(row.get("summary_zh"))
                or _variant_contradiction_label_zh(variant),
                source_round=_int(row.get("source_round")),
                source_actor_id=_public_safe_text(row.get("source_actor_id")) or "ledger",
                related_npc_id=_public_safe_text(row.get("related_npc")),
                seed=("contradiction", row.get("item_id"), row.get("summary")),
            )
        )
    return tuple(nodes[:4])


def _claim_edges(
    nodes: Sequence[AiSandboxClueNode],
    npc_memory: Mapping[str, Any],
) -> tuple[AiSandboxClueEdge, ...]:
    claims = [_mapping(item) for item in _list(npc_memory.get("npc_claim_threads"))]
    if not nodes or not claims:
        return ()
    edges: list[AiSandboxClueEdge] = []
    for index, claim in enumerate(claims[:6]):
        claim_id = _public_safe_text(claim.get("claim_id"))
        if not claim_id:
            continue
        node = nodes[index % len(nodes)]
        relation_type = (
            "challenges"
            if _text(claim.get("claim_status")) in {"challenged", "possibly_contradicted"}
            else "supports"
        )
        edges.append(
            _edge(
                from_clue_id=node.clue_id,
                to_target_id=claim_id,
                to_target_type="npc_claim",
                relation_type=relation_type,
                summary=(
                    "Public clue relation "
                    f"{relation_type} NPC claim by {claim.get('npc_display_name', 'NPC')}."
                ),
                summary_zh=(
                    "公开线索关系"
                    + ("挑战" if relation_type == "challenges" else "支持")
                    + " NPC 说法。"
                ),
                source_round=max(node.source_round, _int(claim.get("source_round"))),
            )
        )
    return tuple(edges)


def _open_question_edges(
    nodes: Sequence[AiSandboxClueNode],
    ledger: Mapping[str, Any],
) -> tuple[AiSandboxClueEdge, ...]:
    questions = [_mapping(item) for item in _list(ledger.get("open_questions"))]
    clue_nodes = [node for node in nodes if node.clue_type != "open_question_link"]
    if not clue_nodes or not questions:
        return ()
    edges: list[AiSandboxClueEdge] = []
    for index, question in enumerate(questions[:4]):
        node = clue_nodes[index % len(clue_nodes)]
        target_id = _public_safe_text(question.get("item_id")) or _stable_id(
            "open-question",
            question.get("summary"),
        )
        edges.append(
            _edge(
                from_clue_id=node.clue_id,
                to_target_id=target_id,
                to_target_type="open_question",
                relation_type="raises_question",
                summary="Public clue advances or raises an open investigation question.",
                summary_zh="公开线索推进或提出一个未解调查问题。",
                source_round=max(node.source_round, _int(question.get("source_round"))),
            )
        )
    return tuple(edges)


def _dependency_edges(nodes: Sequence[AiSandboxClueNode]) -> tuple[AiSandboxClueEdge, ...]:
    if len(nodes) < 2:
        return ()
    edges: list[AiSandboxClueEdge] = []
    ordered = sorted(nodes, key=lambda item: (item.source_round, item.clue_id))
    for previous, current in zip(ordered, ordered[1:4], strict=False):
        edges.append(
            _edge(
                from_clue_id=previous.clue_id,
                to_target_id=current.clue_id,
                to_target_type="clue",
                relation_type="depends_on",
                summary="Later clue should be interpreted against an earlier public clue.",
                summary_zh="后续线索需要和较早公开线索一起解释。",
                source_round=max(previous.source_round, current.source_round),
            )
        )
    return tuple(edges)


def _node(
    *,
    clue_type: str,
    label: str,
    label_zh: str,
    source_round: int,
    source_actor_id: str,
    seed: Sequence[Any],
    related_location: str = "",
    related_npc_id: str = "",
    related_claim_id: str = "",
) -> AiSandboxClueNode:
    return AiSandboxClueNode(
        clue_id=_stable_id("clue", *seed),
        clue_label=_public_safe_text(label) or "Public clue",
        clue_label_zh=_public_safe_text(label_zh) or "公开线索",
        clue_type=validate_clue_type(clue_type),
        source_round=source_round,
        source_actor_id=_public_safe_text(source_actor_id) or "unknown",
        related_location=_public_safe_text(related_location),
        related_npc_id=_public_safe_text(related_npc_id),
        related_claim_id=_public_safe_text(related_claim_id),
    )


def _edge(
    *,
    from_clue_id: str,
    to_target_id: str,
    to_target_type: str,
    relation_type: str,
    summary: str,
    summary_zh: str,
    source_round: int,
) -> AiSandboxClueEdge:
    return AiSandboxClueEdge(
        edge_id=_stable_id("clue-edge", from_clue_id, to_target_id, relation_type),
        from_clue_id=from_clue_id,
        to_target_id=_public_safe_text(to_target_id),
        to_target_type=_public_safe_text(to_target_type),
        relation_type=validate_relation_type(relation_type),
        relation_summary=_public_safe_text(summary),
        relation_summary_zh=_public_safe_text(summary_zh),
        source_round=source_round,
    )


def _dedupe_nodes(nodes: Sequence[AiSandboxClueNode]) -> tuple[AiSandboxClueNode, ...]:
    seen: set[tuple[str, str]] = set()
    deduped: list[AiSandboxClueNode] = []
    for node in nodes:
        key = (node.clue_type, node.clue_label)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(node)
    return tuple(deduped[:12])


def _dedupe_edges(edges: Sequence[AiSandboxClueEdge]) -> tuple[AiSandboxClueEdge, ...]:
    seen: set[tuple[str, str, str]] = set()
    deduped: list[AiSandboxClueEdge] = []
    for edge in edges:
        key = (edge.from_clue_id, edge.to_target_id, edge.relation_type)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(edge)
    return tuple(deduped[:16])


def _compact_bullets(
    nodes: Sequence[Any],
    edges: Sequence[Any],
    *,
    max_bullets: int,
) -> tuple[str, ...]:
    bullets: list[str] = []
    for node in nodes[:3]:
        row = _mapping(node)
        label = _text(row.get("clue_label"))
        clue_type = _text(row.get("clue_type"))
        if label:
            bullets.append(f"{clue_type}: {label}")
    for edge in edges[:2]:
        row = _mapping(edge)
        summary = _text(row.get("relation_summary"))
        if summary:
            bullets.append(summary)
    return tuple(bullets[:max_bullets])


def _partial_by_round(ledger: Mapping[str, Any], round_index: int) -> JsonObject:
    partial: JsonObject = {}
    for key, value in ledger.items():
        if isinstance(value, list):
            partial[key] = [
                item
                for item in value
                if _int(_mapping(item).get("source_round")) <= round_index
            ]
        else:
            partial[key] = value
    return partial


def _partial_npc_memory(memory: Mapping[str, Any], round_index: int) -> JsonObject:
    partial: JsonObject = {}
    for key, value in memory.items():
        if isinstance(value, list):
            partial[key] = [
                item
                for item in value
                if _int(
                    _mapping(item).get("source_round")
                    or _mapping(item).get("last_seen_round")
                    or _mapping(item).get("round_index")
                )
                <= round_index
            ]
        else:
            partial[key] = value
    return partial


def _sanitize_payload(payload: JsonObject) -> JsonObject:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).casefold()
    if any(marker.casefold() in text for marker in FORBIDDEN_CLUE_GRAPH_MARKERS):
        return build_empty_clue_graph_consistency()
    return payload


def _contains_forbidden_marker(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).casefold()
    return any(marker.casefold() in text for marker in FORBIDDEN_CLUE_GRAPH_MARKERS)


def _clue_type_from_text(value: Any, *, variant: str) -> str:
    text = _text(value).casefold()
    if any(token in text for token in ("ledger", "archive", "record", "document", "档案", "记录")):
        return "document"
    if any(token in text for token in ("witness", "testimony", "passenger", "conductor", "证词", "乘客")):
        return "testimony"
    if any(token in text for token in ("room", "carriage", "exhibit", "location", "地点", "车厢")):
        return "location_detail"
    if any(token in text for token in ("pressure", "deadline", "danger", "压力", "危险")):
        return "pressure_signal"
    if variant == "locked-museum":
        return "physical_evidence"
    if variant == "midnight-train":
        return "timeline_detail"
    return "testimony"


def _clue_refs(row: Mapping[str, Any]) -> tuple[str, ...]:
    refs = (
        *_csv_values(row.get("discovered_clue_refs")),
        *_csv_values(row.get("uncertain_clue_refs")),
    )
    return tuple(dict.fromkeys(ref for ref in refs if ref))


def _ensure_possible_wording(value: Any) -> str:
    text = _public_safe_text(value)
    if not text:
        return "Possible contradiction marker."
    if "possible" in text.casefold():
        return text
    return f"Possible contradiction: {text}"


def _variant_clue_label(variant: str) -> str:
    return {
        "locked-museum": "archive, exhibit, or security clue",
        "midnight-train": "ticket, carriage, or timetable clue",
    }.get(variant, "testimony, ledger, or room clue")


def _variant_clue_label_zh(variant: str) -> str:
    return {
        "locked-museum": "档案、展品或安保线索",
        "midnight-train": "车票、车厢或时刻表线索",
    }.get(variant, "证词、登记簿或房间线索")


def _variant_open_question_label(variant: str) -> str:
    return {
        "locked-museum": "Which archive, exhibit, security log, or mechanism should be tested next?",
        "midnight-train": "Which passenger, carriage, ticket, or timetable pressure should be advanced next?",
    }.get(
        variant,
        "Which witness claim, guest ledger entry, or room evidence should be checked next?",
    )


def _variant_open_question_label_zh(variant: str) -> str:
    return {
        "locked-museum": "下一步要验证哪条档案、展品、安保记录或机关线索？",
        "midnight-train": "下一步要推进哪位乘客、哪节车厢、哪张车票或哪条时刻表压力？",
    }.get(variant, "下一步要核对哪条证词、登记簿记录或房间证据？")


def _variant_contradiction_label(variant: str) -> str:
    return {
        "locked-museum": "Possible contradiction between exhibit and archive/security evidence.",
        "midnight-train": "Possible contradiction between passenger claim and timetable evidence.",
    }.get(variant, "Possible contradiction between witness testimony and ledger evidence.")


def _variant_contradiction_label_zh(variant: str) -> str:
    return {
        "locked-museum": "展品与档案 / 安保物证之间可能存在矛盾。",
        "midnight-train": "乘客说法与时刻表物证之间可能存在矛盾。",
    }.get(variant, "目击证词与登记簿证据之间可能存在矛盾。")


def _variant_location_label(variant: str) -> str:
    return {
        "locked-museum": "museum exhibit/archive",
        "midnight-train": "moving train carriage",
    }.get(variant, "fog hotel")


def _node_id(value: Any) -> str:
    if isinstance(value, AiSandboxClueNode):
        return value.clue_id
    return _public_safe_text(_mapping(value).get("clue_id"))


def _edge_from(value: Any) -> str:
    if isinstance(value, AiSandboxClueEdge):
        return value.from_clue_id
    return _public_safe_text(_mapping(value).get("from_clue_id"))


def _edge_to_if_clue(value: Any) -> str:
    if isinstance(value, AiSandboxClueEdge):
        return value.to_target_id if value.to_target_type == "clue" else ""
    row = _mapping(value)
    return _public_safe_text(row.get("to_target_id")) if row.get("to_target_type") == "clue" else ""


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
        "not_authoritative": getattr(event, "not_authoritative", True),
    }


def _stable_id(*parts: Any) -> str:
    prefix = _text(parts[0]) or "clue"
    return f"{prefix}-{stable_fingerprint({'parts': [str(part) for part in parts]})[:12]}"


def _normalize_variant(value: str) -> str:
    normalized = str(value or "fog-hotel").strip().casefold()
    return (
        normalized
        if normalized in {"fog-hotel", "locked-museum", "midnight-train"}
        else "fog-hotel"
    )


def _public_safe_text(value: Any, *, limit: int = 180) -> str:
    text = " ".join(str(value or "").split())[:limit]
    lowered = text.casefold()
    if any(marker.casefold() in lowered for marker in FORBIDDEN_CLUE_GRAPH_MARKERS):
        return ""
    return text


def _csv_values(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        parts = [str(item) for item in value]
    else:
        parts = [str(value)]
    return tuple(dict.fromkeys(_public_safe_text(part) for part in parts if _public_safe_text(part)))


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
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    return int(text) if text else 0
