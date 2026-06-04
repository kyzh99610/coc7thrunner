from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint


JsonObject = dict[str, Any]

NPC_CLAIM_MEMORY_VERSION = "1.0"
NPC_CLAIM_STATUSES = (
    "asserted",
    "repeated",
    "revised",
    "challenged",
    "supported",
    "possibly_contradicted",
    "unresolved",
)
NPC_CLAIM_STATUS_ZH = {
    "asserted": "已提出",
    "repeated": "重复说法",
    "revised": "修正说法",
    "challenged": "被质疑",
    "supported": "被线索支持",
    "possibly_contradicted": "可能矛盾",
    "unresolved": "未解决",
}
FORBIDDEN_NPC_MEMORY_MARKERS = (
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
class AiSandboxNamedNpcMemory:
    npc_id: str
    npc_display_name: str
    npc_role: str
    first_seen_round: int
    last_seen_round: int
    associated_location: str
    public_description: str
    claim_count: int = 0
    open_question_count: int = 0
    possible_contradiction_count: int = 0
    name_source: str = "scenario_npc_ref"
    public_safe: bool = True
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "npc_id": self.npc_id,
            "npc_display_name": self.npc_display_name,
            "npc_role": self.npc_role,
            "first_seen_round": self.first_seen_round,
            "last_seen_round": self.last_seen_round,
            "associated_location": self.associated_location,
            "public_description": self.public_description,
            "claim_count": self.claim_count,
            "open_question_count": self.open_question_count,
            "possible_contradiction_count": self.possible_contradiction_count,
            "name_source": self.name_source,
            "public_safe": True,
            "not_authoritative": True,
        }


@dataclass(frozen=True)
class AiSandboxNpcClaimMemoryThread:
    claim_id: str
    npc_id: str
    npc_display_name: str
    claim_summary: str
    claim_summary_zh: str
    claim_status: str
    source_round: int
    source_actor_id: str
    related_location: str = ""
    related_clue: str = ""
    related_open_question: str = ""
    supported_by_clue_ids: tuple[str, ...] = ()
    challenged_by_clue_ids: tuple[str, ...] = ()
    possible_contradiction_ids: tuple[str, ...] = ()
    confidence: str = "medium"
    public_safe: bool = True
    not_authoritative: bool = True

    def __post_init__(self) -> None:
        validate_npc_claim_status(self.claim_status)
        object.__setattr__(self, "public_safe", True)
        object.__setattr__(self, "not_authoritative", True)

    def to_payload(self) -> JsonObject:
        return {
            "claim_id": self.claim_id,
            "npc_id": self.npc_id,
            "npc_display_name": self.npc_display_name,
            "claim_summary": self.claim_summary,
            "claim_summary_zh": self.claim_summary_zh,
            "claim_status": self.claim_status,
            "claim_status_zh": NPC_CLAIM_STATUS_ZH[self.claim_status],
            "source_round": self.source_round,
            "source_actor_id": self.source_actor_id,
            "related_location": self.related_location,
            "related_clue": self.related_clue,
            "related_open_question": self.related_open_question,
            "supported_by_clue_ids": list(self.supported_by_clue_ids),
            "challenged_by_clue_ids": list(self.challenged_by_clue_ids),
            "possible_contradiction_ids": list(self.possible_contradiction_ids),
            "confidence": self.confidence,
            "public_safe": True,
            "not_authoritative": True,
        }


@dataclass(frozen=True)
class AiSandboxNpcPossibleContradiction:
    contradiction_id: str
    npc_id: str
    npc_display_name: str
    claim_id: str
    contradiction_summary: str
    contradiction_summary_zh: str
    source_round: int
    related_clue: str = ""
    public_safe: bool = True
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "contradiction_id": self.contradiction_id,
            "npc_id": self.npc_id,
            "npc_display_name": self.npc_display_name,
            "claim_id": self.claim_id,
            "contradiction_summary": self.contradiction_summary,
            "contradiction_summary_zh": self.contradiction_summary_zh,
            "source_round": self.source_round,
            "related_clue": self.related_clue,
            "public_safe": True,
            "not_authoritative": True,
        }


def validate_npc_claim_status(value: str) -> str:
    status = str(value or "").strip()
    if status not in NPC_CLAIM_STATUSES:
        raise ValueError(f"Unsupported NPC claim status: {value}")
    return status


def build_empty_npc_claim_memory() -> JsonObject:
    payload: JsonObject = {
        "npc_claim_memory_version": NPC_CLAIM_MEMORY_VERSION,
        "named_npcs": [],
        "npc_claim_threads": [],
        "possible_npc_contradictions": [],
        "npc_claim_updates_by_round": [],
        "npc_claim_context_included": False,
        "npc_claim_memory_public_safe": True,
        "not_authoritative": True,
        "named_npc_count": 0,
        "npc_claim_count_total": 0,
        "npc_claim_followup_count": 0,
        "npc_claim_possible_contradiction_count": 0,
    }
    payload["npc_claim_memory_fingerprint"] = stable_fingerprint(payload)
    return payload


def build_npc_claim_memory(
    timeline: Sequence[Any],
    *,
    continuity_ledger: Mapping[str, Any] | None = None,
    variant: str = "fog-hotel",
    scenario_npcs: Sequence[Any] = (),
) -> JsonObject:
    rows = tuple(_event_row(event) for event in timeline)
    ledger = _mapping(continuity_ledger)
    if not rows and not ledger:
        return build_empty_npc_claim_memory()

    named_npcs = _named_npcs_for(
        variant=_normalize_variant(variant),
        scenario_npcs=scenario_npcs,
    )
    claims, contradictions = _claim_threads_and_contradictions(
        rows=rows,
        ledger=ledger,
        named_npcs=named_npcs,
        variant=_normalize_variant(variant),
    )
    npc_payloads = _npc_payloads_with_counts(
        named_npcs=named_npcs,
        claims=claims,
        contradictions=contradictions,
        ledger=ledger,
        rows=rows,
    )
    updates = build_npc_claim_updates_by_round(
        rows,
        continuity_ledger=ledger,
        variant=_normalize_variant(variant),
        scenario_npcs=scenario_npcs,
    )
    payload: JsonObject = {
        "npc_claim_memory_version": NPC_CLAIM_MEMORY_VERSION,
        "named_npcs": npc_payloads,
        "npc_claim_threads": [claim.to_payload() for claim in claims],
        "possible_npc_contradictions": [
            contradiction.to_payload() for contradiction in contradictions
        ],
        "npc_claim_updates_by_round": updates,
        "npc_claim_context_included": bool(rows and claims),
        "npc_claim_memory_public_safe": True,
        "not_authoritative": True,
        "named_npc_count": len(npc_payloads),
        "npc_claim_count_total": len(claims),
        "npc_claim_followup_count": sum(
            1
            for claim in claims
            if claim.claim_status
            in {
                "repeated",
                "revised",
                "challenged",
                "supported",
                "possibly_contradicted",
            }
        ),
        "npc_claim_possible_contradiction_count": len(contradictions),
    }
    payload["npc_claim_memory_fingerprint"] = stable_fingerprint(payload)
    return _sanitize_payload(payload)


def build_npc_claim_updates_by_round(
    timeline: Sequence[Any],
    *,
    continuity_ledger: Mapping[str, Any] | None = None,
    variant: str = "fog-hotel",
    scenario_npcs: Sequence[Any] = (),
) -> list[JsonObject]:
    rows = tuple(_event_row(event) for event in timeline)
    rounds = sorted({_int(row.get("round_index")) for row in rows if _int(row.get("round_index"))})
    if not rounds:
        return []
    updates: list[JsonObject] = []
    for round_index in rounds:
        partial_rows = tuple(
            row for row in rows if _int(row.get("round_index")) <= round_index
        )
        partial_ledger = _partial_ledger_for_round(
            _mapping(continuity_ledger),
            round_index=round_index,
        )
        named_npcs = _named_npcs_for(
            variant=_normalize_variant(variant),
            scenario_npcs=scenario_npcs,
        )
        claims, contradictions = _claim_threads_and_contradictions(
            rows=partial_rows,
            ledger=partial_ledger,
            named_npcs=named_npcs,
            variant=_normalize_variant(variant),
        )
        updates.append(
            {
                "round_index": round_index,
                "named_npc_count": len(named_npcs),
                "npc_claim_count_total": len(claims),
                "npc_claim_followup_count": sum(
                    1
                    for claim in claims
                    if claim.claim_status
                    in {
                        "repeated",
                        "revised",
                        "challenged",
                        "supported",
                        "possibly_contradicted",
                    }
                ),
                "npc_claim_possible_contradiction_count": len(contradictions),
                "npc_claim_context_included": bool(partial_rows and claims),
                "npc_claim_memory_public_safe": True,
                "not_authoritative": True,
            }
        )
    return updates


def build_compact_npc_claim_prompt_context(
    timeline: Sequence[Any],
    *,
    continuity_ledger: Mapping[str, Any] | None = None,
    variant: str = "fog-hotel",
    scenario_npcs: Sequence[Any] = (),
    max_bullets: int = 4,
) -> dict[str, str]:
    memory = build_npc_claim_memory(
        timeline,
        continuity_ledger=continuity_ledger,
        variant=variant,
        scenario_npcs=scenario_npcs,
    )
    claims = _list(memory.get("npc_claim_threads"))
    contradictions = _list(memory.get("possible_npc_contradictions"))
    bullets = _compact_memory_bullets(
        claims=claims,
        contradictions=contradictions,
        max_bullets=max(2, min(max_bullets, 4)),
    )
    if not bullets:
        return {
            "npc_claim_context_included": "false",
            "npc_claim_memory_public_safe": "true",
            "npc_claim_memory_version": NPC_CLAIM_MEMORY_VERSION,
        }
    return {
        "npc_claim_context_included": "true",
        "npc_claim_memory_public_safe": "true",
        "npc_claim_memory_version": NPC_CLAIM_MEMORY_VERSION,
        "named_npc_count": str(_int(memory.get("named_npc_count"))),
        "npc_claim_count_total": str(_int(memory.get("npc_claim_count_total"))),
        "npc_claim_followup_count": str(_int(memory.get("npc_claim_followup_count"))),
        "npc_claim_possible_contradiction_count": str(
            _int(memory.get("npc_claim_possible_contradiction_count"))
        ),
        "compact_npc_claim_context": " | ".join(bullets),
        "npc_claim_memory_instruction": (
            "Use named NPC claim memory to maintain continuity."
        ),
        "npc_claim_followup_instruction": (
            "If asking/pressing an NPC, refer to a previous public claim when relevant."
        ),
        "npc_claim_contradiction_boundary": (
            "Do not treat possible contradictions as confirmed truth."
        ),
        "npc_claim_secret_boundary": (
            "Do not invent hidden motives or secret identities."
        ),
        "npc_claim_advancement_instruction": (
            "Advance one NPC claim, open question, or clue thread if possible."
        ),
    }


def _claim_threads_and_contradictions(
    *,
    rows: Sequence[Mapping[str, Any]],
    ledger: Mapping[str, Any],
    named_npcs: Sequence[AiSandboxNamedNpcMemory],
    variant: str,
) -> tuple[tuple[AiSandboxNpcClaimMemoryThread, ...], tuple[AiSandboxNpcPossibleContradiction, ...]]:
    claims: list[AiSandboxNpcClaimMemoryThread] = []
    contradictions: list[AiSandboxNpcPossibleContradiction] = []
    for item in _list(ledger.get("npc_claims")):
        row = _round_row(rows, _int(_mapping(item).get("source_round")))
        claim = _claim_from_ledger_item(
            _mapping(item),
            row=row,
            named_npcs=named_npcs,
            variant=variant,
            existing_claim_count=len(claims),
        )
        if claim is not None:
            claims.append(claim)

    for row in rows:
        if not _timeline_has_npc_claim(row):
            continue
        if _has_claim_for_round(claims, _int(row.get("round_index"))):
            continue
        claim = _claim_from_timeline_row(
            row,
            named_npcs=named_npcs,
            variant=variant,
            existing_claim_count=len(claims),
        )
        if claim is not None:
            claims.append(claim)

    for item in _list(ledger.get("suspected_contradictions")):
        contradiction = _contradiction_from_ledger_item(
            _mapping(item),
            claims=claims,
            named_npcs=named_npcs,
            variant=variant,
        )
        if contradiction is not None:
            contradictions.append(contradiction)
            claims = _claims_with_contradiction(claims, contradiction)

    return _dedupe_claims(claims), _dedupe_contradictions(contradictions)


def _claim_from_ledger_item(
    item: Mapping[str, Any],
    *,
    row: Mapping[str, Any],
    named_npcs: Sequence[AiSandboxNamedNpcMemory],
    variant: str,
    existing_claim_count: int,
) -> AiSandboxNpcClaimMemoryThread | None:
    summary = _public_safe_text(item.get("summary"))
    if not summary:
        return None
    npc = _select_npc(
        named_npcs,
        " ".join(
            (
                _text(item.get("related_npc")),
                summary,
                _text(item.get("summary_zh")),
                _text(row.get("action_intent")),
            )
        ),
        variant=variant,
    )
    status = _claim_status_for(
        row=row,
        related_clue=_text(item.get("related_clue")),
        existing_claim_count=existing_claim_count,
    )
    related_clue = _public_safe_text(item.get("related_clue"))
    return AiSandboxNpcClaimMemoryThread(
        claim_id=_stable_id("npc-claim", npc.npc_id, item.get("item_id"), summary),
        npc_id=npc.npc_id,
        npc_display_name=npc.npc_display_name,
        claim_summary=summary,
        claim_summary_zh=_public_safe_text(item.get("summary_zh")) or summary,
        claim_status=status,
        source_round=_int(item.get("source_round")),
        source_actor_id=_public_safe_text(item.get("source_actor_id")) or "unknown",
        related_location=_public_safe_text(item.get("related_location"))
        or _variant_location_label(variant),
        related_clue=related_clue,
        related_open_question=_open_question_for_round(
            row=row,
            fallback=_variant_open_question_label(variant),
        ),
        supported_by_clue_ids=(related_clue,) if status == "supported" and related_clue else (),
        challenged_by_clue_ids=(related_clue,) if status == "challenged" and related_clue else (),
        confidence=_public_safe_text(item.get("confidence")) or "medium",
    )


def _claim_from_timeline_row(
    row: Mapping[str, Any],
    *,
    named_npcs: Sequence[AiSandboxNamedNpcMemory],
    variant: str,
    existing_claim_count: int,
) -> AiSandboxNpcClaimMemoryThread | None:
    summary = _timeline_summary(row) or _variant_claim_summary(variant)
    summary = _public_safe_text(summary)
    if not summary:
        return None
    npc = _select_npc(named_npcs, json_dumps(row), variant=variant)
    related_clue = _first_nonempty(
        _csv_values(row.get("discovered_clue_refs")),
        _csv_values(row.get("uncertain_clue_refs")),
        (_variant_clue_label(variant),),
    )
    status = _claim_status_for(
        row=row,
        related_clue=related_clue,
        existing_claim_count=existing_claim_count,
    )
    return AiSandboxNpcClaimMemoryThread(
        claim_id=_stable_id("npc-claim", npc.npc_id, row.get("event_id"), summary),
        npc_id=npc.npc_id,
        npc_display_name=npc.npc_display_name,
        claim_summary=summary,
        claim_summary_zh=_variant_claim_summary_zh(variant, _timeline_summary_zh(row)),
        claim_status=status,
        source_round=_int(row.get("round_index")),
        source_actor_id=_public_safe_text(row.get("actor_id")) or "unknown",
        related_location=_variant_location_label(variant),
        related_clue=related_clue,
        related_open_question=_variant_open_question_label(variant),
        supported_by_clue_ids=(related_clue,) if status == "supported" and related_clue else (),
        challenged_by_clue_ids=(related_clue,) if status == "challenged" and related_clue else (),
    )


def _contradiction_from_ledger_item(
    item: Mapping[str, Any],
    *,
    claims: Sequence[AiSandboxNpcClaimMemoryThread],
    named_npcs: Sequence[AiSandboxNamedNpcMemory],
    variant: str,
) -> AiSandboxNpcPossibleContradiction | None:
    summary = _public_safe_text(item.get("summary")) or _variant_possible_contradiction(
        variant
    )
    if not summary:
        return None
    npc = _select_npc(
        named_npcs,
        " ".join(
            (
                _text(item.get("related_npc")),
                summary,
                _text(item.get("summary_zh")),
            )
        ),
        variant=variant,
    )
    claim_id = _nearest_claim_id(claims, npc.npc_id) or _stable_id(
        "npc-claim",
        npc.npc_id,
        item.get("item_id"),
        "possible-contradiction",
    )
    contradiction_id = _stable_id(
        "npc-possible-contradiction",
        npc.npc_id,
        claim_id,
        item.get("item_id"),
        summary,
    )
    return AiSandboxNpcPossibleContradiction(
        contradiction_id=contradiction_id,
        npc_id=npc.npc_id,
        npc_display_name=npc.npc_display_name,
        claim_id=claim_id,
        contradiction_summary=_ensure_possible_wording(summary),
        contradiction_summary_zh=_ensure_possible_wording_zh(
            _public_safe_text(item.get("summary_zh"))
            or _variant_possible_contradiction_zh(variant)
        ),
        source_round=_int(item.get("source_round")),
        related_clue=_public_safe_text(item.get("related_clue"))
        or _variant_clue_label(variant),
    )


def _claims_with_contradiction(
    claims: Sequence[AiSandboxNpcClaimMemoryThread],
    contradiction: AiSandboxNpcPossibleContradiction,
) -> list[AiSandboxNpcClaimMemoryThread]:
    updated: list[AiSandboxNpcClaimMemoryThread] = []
    matched = False
    for claim in claims:
        if claim.claim_id != contradiction.claim_id:
            updated.append(claim)
            continue
        matched = True
        updated.append(
            AiSandboxNpcClaimMemoryThread(
                claim_id=claim.claim_id,
                npc_id=claim.npc_id,
                npc_display_name=claim.npc_display_name,
                claim_summary=claim.claim_summary,
                claim_summary_zh=claim.claim_summary_zh,
                claim_status="possibly_contradicted",
                source_round=claim.source_round,
                source_actor_id=claim.source_actor_id,
                related_location=claim.related_location,
                related_clue=claim.related_clue,
                related_open_question=claim.related_open_question,
                supported_by_clue_ids=claim.supported_by_clue_ids,
                challenged_by_clue_ids=claim.challenged_by_clue_ids,
                possible_contradiction_ids=(
                    *claim.possible_contradiction_ids,
                    contradiction.contradiction_id,
                ),
                confidence=claim.confidence,
            )
        )
    if not matched:
        updated.append(
            AiSandboxNpcClaimMemoryThread(
                claim_id=contradiction.claim_id,
                npc_id=contradiction.npc_id,
                npc_display_name=contradiction.npc_display_name,
                claim_summary=contradiction.contradiction_summary,
                claim_summary_zh=contradiction.contradiction_summary_zh,
                claim_status="possibly_contradicted",
                source_round=contradiction.source_round,
                source_actor_id="ledger",
                related_location="",
                related_clue=contradiction.related_clue,
                related_open_question="",
                possible_contradiction_ids=(contradiction.contradiction_id,),
            )
        )
    return updated


def _named_npcs_for(
    *,
    variant: str,
    scenario_npcs: Sequence[Any],
) -> tuple[AiSandboxNamedNpcMemory, ...]:
    explicit = tuple(_named_npc_from_scenario_ref(ref, variant=variant) for ref in scenario_npcs)
    explicit = tuple(item for item in explicit if item is not None)
    return explicit or _fallback_named_npcs(variant)


def _named_npc_from_scenario_ref(
    ref: Any,
    *,
    variant: str,
) -> AiSandboxNamedNpcMemory | None:
    row = _object_payload(ref)
    npc_id = _public_safe_text(row.get("npc_id"))
    display_name = _public_safe_text(row.get("display_name"))
    if not npc_id or not display_name:
        return None
    metadata = _mapping(row.get("metadata"))
    relationship_tags = _csv_values(row.get("relationship_tags"))
    return AiSandboxNamedNpcMemory(
        npc_id=npc_id,
        npc_display_name=display_name,
        npc_role=_public_safe_text(metadata.get("public_role"))
        or ", ".join(relationship_tags[:2])
        or "public NPC",
        first_seen_round=1,
        last_seen_round=1,
        associated_location=_variant_location_label(variant),
        public_description=(
            f"Public scenario NPC ref: {display_name}; no private motivation exposed."
        ),
        name_source="scenario_npc_ref",
    )


def _fallback_named_npcs(variant: str) -> tuple[AiSandboxNamedNpcMemory, ...]:
    if variant == "locked-museum":
        return (
            _fallback_npc(
                "museum_archivist",
                "Museum archivist",
                "archive witness",
                "museum archive",
                "Public fallback NPC for archive and provenance questions.",
            ),
            _fallback_npc(
                "security_guard",
                "Security guard",
                "security witness",
                "museum security desk",
                "Public fallback NPC for security log and exhibit access questions.",
            ),
        )
    if variant == "midnight-train":
        return (
            _fallback_npc(
                "train_conductor",
                "Train conductor",
                "conductor witness",
                "midnight train",
                "Public fallback NPC for timetable and carriage movement questions.",
            ),
            _fallback_npc(
                "nervous_passenger",
                "Nervous passenger",
                "passenger witness",
                "passenger carriage",
                "Public fallback NPC for rumors, tickets, and passenger claims.",
            ),
        )
    return (
        _fallback_npc(
            "hotel_clerk",
            "Hotel clerk",
            "front desk witness",
            "fog hotel lobby",
            "Public fallback NPC for guest ledger and witness testimony questions.",
        ),
        _fallback_npc(
            "night_manager",
            "Night manager",
            "hotel staff witness",
            "fog hotel service hall",
            "Public fallback NPC for room evidence and staff timeline questions.",
        ),
    )


def _fallback_npc(
    npc_id: str,
    display_name: str,
    role: str,
    location: str,
    description: str,
) -> AiSandboxNamedNpcMemory:
    return AiSandboxNamedNpcMemory(
        npc_id=npc_id,
        npc_display_name=display_name,
        npc_role=role,
        first_seen_round=1,
        last_seen_round=1,
        associated_location=location,
        public_description=description,
        name_source="public_role_fallback",
    )


def _npc_payloads_with_counts(
    *,
    named_npcs: Sequence[AiSandboxNamedNpcMemory],
    claims: Sequence[AiSandboxNpcClaimMemoryThread],
    contradictions: Sequence[AiSandboxNpcPossibleContradiction],
    ledger: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> list[JsonObject]:
    open_questions = _list(ledger.get("open_questions"))
    max_round = max((_int(row.get("round_index")) for row in rows), default=1)
    payloads: list[JsonObject] = []
    for npc in named_npcs:
        npc_claims = [claim for claim in claims if claim.npc_id == npc.npc_id]
        npc_contradictions = [
            contradiction
            for contradiction in contradictions
            if contradiction.npc_id == npc.npc_id
        ]
        payloads.append(
            AiSandboxNamedNpcMemory(
                npc_id=npc.npc_id,
                npc_display_name=npc.npc_display_name,
                npc_role=npc.npc_role,
                first_seen_round=min(
                    [claim.source_round for claim in npc_claims] or [npc.first_seen_round]
                ),
                last_seen_round=max(
                    [claim.source_round for claim in npc_claims] or [max_round]
                ),
                associated_location=npc.associated_location,
                public_description=npc.public_description,
                claim_count=len(npc_claims),
                open_question_count=len(open_questions) if npc_claims else 0,
                possible_contradiction_count=len(npc_contradictions),
                name_source=npc.name_source,
            ).to_payload()
        )
    return payloads


def _partial_ledger_for_round(
    ledger: Mapping[str, Any],
    *,
    round_index: int,
) -> JsonObject:
    if not ledger:
        return {}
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


def _claim_status_for(
    *,
    row: Mapping[str, Any],
    related_clue: str,
    existing_claim_count: int,
) -> str:
    action = _text(row.get("action_intent"))
    keeper = _text(row.get("keeper_response_type"))
    scene = _text(row.get("scene_progression_tag"))
    text = f"{action} {keeper} {scene} {json_dumps(row)}".casefold()
    if "revise" in text or "correct" in text:
        return "revised"
    if (
        action in {"press_for_truth", "cross_check_clue", "test_hypothesis"}
        or "contradiction" in text
    ):
        return "challenged"
    if related_clue and (
        action in {"inspect_scene", "inspect_object", "research_archive"}
        or "clue" in scene
    ):
        return "supported"
    if existing_claim_count > 0:
        return "repeated"
    return "asserted"


def _timeline_has_npc_claim(row: Mapping[str, Any]) -> bool:
    action = _text(row.get("action_intent"))
    text = json_dumps(row).casefold()
    return action in {"ask_npc", "press_for_truth"} or any(
        token in text for token in ("npc", "witness", "passenger", "conductor", "guard")
    )


def _has_claim_for_round(
    claims: Sequence[AiSandboxNpcClaimMemoryThread],
    round_index: int,
) -> bool:
    return any(claim.source_round == round_index for claim in claims)


def _round_row(
    rows: Sequence[Mapping[str, Any]],
    round_index: int,
) -> Mapping[str, Any]:
    for row in rows:
        if _int(row.get("round_index")) == round_index:
            return row
    return {}


def _select_npc(
    named_npcs: Sequence[AiSandboxNamedNpcMemory],
    text: str,
    *,
    variant: str,
) -> AiSandboxNamedNpcMemory:
    normalized = text.casefold()
    for npc in named_npcs:
        candidate = " ".join(
            (
                npc.npc_id,
                npc.npc_display_name,
                npc.npc_role,
                npc.associated_location,
            )
        ).casefold()
        if any(token and token in candidate for token in _important_tokens(normalized)):
            return npc
    preferred = _preferred_fallback_npc_id(normalized, variant)
    for npc in named_npcs:
        if npc.npc_id == preferred:
            return npc
    return named_npcs[0]


def _important_tokens(text: str) -> tuple[str, ...]:
    return tuple(
        token
        for token in (
            "clerk",
            "manager",
            "witness",
            "hotel",
            "archivist",
            "archive",
            "curator",
            "guard",
            "security",
            "museum",
            "conductor",
            "passenger",
            "porter",
            "train",
        )
        if token in text
    )


def _preferred_fallback_npc_id(text: str, variant: str) -> str:
    if variant == "locked-museum":
        if "security" in text or "guard" in text:
            return "security_guard"
        return "museum_archivist"
    if variant == "midnight-train":
        if "passenger" in text or "rumor" in text:
            return "nervous_passenger"
        return "train_conductor"
    if "manager" in text or "room" in text:
        return "night_manager"
    return "hotel_clerk"


def _dedupe_claims(
    claims: Sequence[AiSandboxNpcClaimMemoryThread],
) -> tuple[AiSandboxNpcClaimMemoryThread, ...]:
    seen: set[tuple[str, str, int]] = set()
    deduped: list[AiSandboxNpcClaimMemoryThread] = []
    for claim in claims:
        key = (claim.npc_id, claim.claim_summary, claim.source_round)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(claim)
    return tuple(deduped[:8])


def _dedupe_contradictions(
    contradictions: Sequence[AiSandboxNpcPossibleContradiction],
) -> tuple[AiSandboxNpcPossibleContradiction, ...]:
    seen: set[tuple[str, str, int]] = set()
    deduped: list[AiSandboxNpcPossibleContradiction] = []
    for contradiction in contradictions:
        key = (
            contradiction.npc_id,
            contradiction.contradiction_summary,
            contradiction.source_round,
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(contradiction)
    return tuple(deduped[:6])


def _nearest_claim_id(
    claims: Sequence[AiSandboxNpcClaimMemoryThread],
    npc_id: str,
) -> str:
    for claim in reversed(claims):
        if claim.npc_id == npc_id:
            return claim.claim_id
    return ""


def _compact_memory_bullets(
    *,
    claims: Sequence[Any],
    contradictions: Sequence[Any],
    max_bullets: int,
) -> tuple[str, ...]:
    bullets: list[str] = []
    for claim in claims:
        row = _mapping(claim)
        display = _text(row.get("npc_display_name"))
        summary = _text(row.get("claim_summary"))
        status = _text(row.get("claim_status"))
        if display and summary:
            bullets.append(f"{display}: {summary} ({status})")
        if len(bullets) >= max_bullets:
            return tuple(bullets)
    for contradiction in contradictions:
        row = _mapping(contradiction)
        display = _text(row.get("npc_display_name"))
        summary = _text(row.get("contradiction_summary"))
        if display and summary:
            bullets.append(f"{display}: {summary}")
        if len(bullets) >= max_bullets:
            return tuple(bullets)
    return tuple(bullets)


def _sanitize_payload(payload: JsonObject) -> JsonObject:
    text = json_dumps(payload).casefold()
    if any(marker.casefold() in text for marker in FORBIDDEN_NPC_MEMORY_MARKERS):
        return build_empty_npc_claim_memory()
    return payload


def _object_payload(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    to_payload = getattr(value, "to_payload", None)
    if callable(to_payload):
        payload = to_payload()
        if isinstance(payload, Mapping):
            return payload
    return {
        "npc_id": getattr(value, "npc_id", ""),
        "display_name": getattr(value, "display_name", ""),
        "relationship_tags": getattr(value, "relationship_tags", ()),
        "metadata": getattr(value, "metadata", {}),
    }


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


def _timeline_summary(row: Mapping[str, Any]) -> str:
    return _text(
        row.get("turn_readable_summary")
        or row.get("public_action_summary")
        or row.get("public_response_summary")
    )


def _timeline_summary_zh(row: Mapping[str, Any]) -> str:
    return _text(
        row.get("turn_readable_summary_zh")
        or row.get("public_action_summary_zh")
        or row.get("public_response_summary_zh")
        or row.get("public_action_summary")
        or row.get("public_response_summary")
    )


def _open_question_for_round(row: Mapping[str, Any], *, fallback: str) -> str:
    return _public_safe_text(row.get("related_open_question")) or fallback


def _first_nonempty(*groups: Sequence[str]) -> str:
    for group in groups:
        for item in group:
            if item:
                return item
    return ""


def _stable_id(*parts: Any) -> str:
    prefix = _text(parts[0]) or "npc-memory"
    return f"{prefix}-{stable_fingerprint({'parts': [str(part) for part in parts]})[:12]}"


def _ensure_possible_wording(value: str) -> str:
    text = _public_safe_text(value)
    if not text:
        return "Possible contradiction in an NPC public claim."
    if "possible" in text.casefold():
        return text
    return f"Possible contradiction: {text}"


def _ensure_possible_wording_zh(value: str) -> str:
    text = _public_safe_text(value)
    if not text:
        return "NPC 公开说法中可能存在矛盾。"
    if "可能" in text:
        return text
    return f"可能矛盾：{text}"


def _variant_claim_summary(variant: str) -> str:
    return {
        "locked-museum": "Museum staff claim should be checked against archive, exhibit, and security records.",
        "midnight-train": "Passenger or conductor claim should be checked against ticket, carriage, and timetable evidence.",
    }.get(
        variant,
        "Hotel witness claim should be checked against testimony, guest ledger, and room evidence.",
    )


def _variant_claim_summary_zh(variant: str, fallback: str) -> str:
    if fallback:
        return _public_safe_text(fallback)
    return {
        "locked-museum": "博物馆人员说法需要和档案、展品、安保记录交叉核对。",
        "midnight-train": "乘客或列车员说法需要和车票、车厢、时刻表交叉核对。",
    }.get(variant, "旅店目击者说法需要和证词、登记簿、房间证据交叉核对。")


def _variant_possible_contradiction(variant: str) -> str:
    return {
        "locked-museum": "Possible contradiction between museum staff claim and archive/security evidence.",
        "midnight-train": "Possible contradiction between passenger or conductor claim and timetable evidence.",
    }.get(
        variant,
        "Possible contradiction between hotel witness claim and ledger or room evidence.",
    )


def _variant_possible_contradiction_zh(variant: str) -> str:
    return {
        "locked-museum": "博物馆人员说法与档案 / 安保物证之间可能存在矛盾。",
        "midnight-train": "乘客或列车员说法与时刻表物证之间可能存在矛盾。",
    }.get(variant, "旅店目击者说法与登记簿或房间证据之间可能存在矛盾。")


def _variant_location_label(variant: str) -> str:
    return {
        "locked-museum": "museum exhibit/archive",
        "midnight-train": "moving train carriage",
    }.get(variant, "fog hotel")


def _variant_clue_label(variant: str) -> str:
    return {
        "locked-museum": "archive-security-exhibit",
        "midnight-train": "ticket-carriage-timetable",
    }.get(variant, "testimony-ledger-room")


def _variant_open_question_label(variant: str) -> str:
    return {
        "locked-museum": "Which archive, exhibit, security log, or mechanism should be tested next?",
        "midnight-train": "Which passenger, carriage, ticket, or timetable pressure should be advanced next?",
    }.get(
        variant,
        "Which witness claim, guest ledger entry, or room evidence should be checked next?",
    )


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
    if any(marker.casefold() in lowered for marker in FORBIDDEN_NPC_MEMORY_MARKERS):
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


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
