import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
    stable_fingerprint,
)


JsonObject = dict[str, Any]

_MAX_TEXT_LENGTH = 160
_MAX_METADATA_ITEMS = 16


class AiSandboxCocRuleCueType(StrEnum):
    DICE_REQUIRED = "dice_required"
    SAN_CHECK_SUGGESTED = "san_check_suggested"
    COMBAT_OR_CHASE_POSSIBLE = "combat_or_chase_possible"
    CLUE_DISCOVERED = "clue_discovered"
    CLUE_MISSED_OR_UNCERTAIN = "clue_missed_or_uncertain"
    NPC_REACTION_SHIFT = "npc_reaction_shift"
    KEEPER_ADJUDICATION_NEEDED = "keeper_adjudication_needed"


@dataclass(frozen=True)
class AiSandboxCocRuleCue:
    cue_id: str
    cue_type: AiSandboxCocRuleCueType
    actor_id: str
    round_index: int
    clue_refs: tuple[str, ...] = ()
    npc_refs: tuple[str, ...] = ()
    stop_reason: AiSandboxFullAutoStopReason | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    @classmethod
    def build(
        cls,
        *,
        cue_id: str,
        cue_type: AiSandboxCocRuleCueType | str,
        actor_id: str,
        round_index: int,
        clue_refs: Sequence[Any] = (),
        npc_refs: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxCocRuleCue":
        normalized_type = _coerce_cue_type(cue_type)
        return cls(
            cue_id=_text(cue_id),
            cue_type=normalized_type,
            actor_id=_text(actor_id),
            round_index=int(round_index),
            clue_refs=_text_tuple(clue_refs),
            npc_refs=_text_tuple(npc_refs),
            stop_reason=_stop_reason_for_cue_type(normalized_type),
            metadata=_metadata(metadata or {}),
            not_authoritative=True,
            canonical_state_mutated=False,
            db_written=False,
            review_enqueued=False,
            table_loop_used=False,
            behavior_memory_updated=False,
        )

    def to_payload(self) -> JsonObject:
        return {
            "cue_id": self.cue_id,
            "cue_type": self.cue_type.value,
            "actor_id": self.actor_id,
            "round_index": self.round_index,
            "clue_refs": list(self.clue_refs),
            "npc_refs": list(self.npc_refs),
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


@dataclass(frozen=True)
class AiSandboxCocClueProgressionSummary:
    discovered_clue_refs: tuple[str, ...]
    uncertain_clue_refs: tuple[str, ...]
    remaining_core_clue_count: int
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "discovered_clue_refs": list(self.discovered_clue_refs),
            "uncertain_clue_refs": list(self.uncertain_clue_refs),
            "remaining_core_clue_count": self.remaining_core_clue_count,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
        }


@dataclass(frozen=True)
class AiSandboxCocRuleCueSummary:
    cue_count: int
    cue_types: tuple[str, ...]
    clue_progression: AiSandboxCocClueProgressionSummary
    stop_reason: AiSandboxFullAutoStopReason | None = None
    rule_cue_fingerprint: str = ""
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    @classmethod
    def build(
        cls,
        *,
        cues: Sequence[AiSandboxCocRuleCue],
        discovered_clue_refs: Sequence[Any],
        uncertain_clue_refs: Sequence[Any],
        core_clue_refs: Sequence[Any] = (),
    ) -> "AiSandboxCocRuleCueSummary":
        discovered = _text_tuple(discovered_clue_refs)
        uncertain = _text_tuple(uncertain_clue_refs)
        core_refs = set(_text_tuple(core_clue_refs))
        stop_reason = stop_reason_for_rule_cues(cues)
        summary = cls(
            cue_count=len(cues),
            cue_types=tuple(dict.fromkeys(cue.cue_type.value for cue in cues)),
            clue_progression=AiSandboxCocClueProgressionSummary(
                discovered_clue_refs=discovered,
                uncertain_clue_refs=uncertain,
                remaining_core_clue_count=len(core_refs.difference(discovered)),
            ),
            stop_reason=stop_reason,
            rule_cue_fingerprint="",
        )
        return cls(
            cue_count=summary.cue_count,
            cue_types=summary.cue_types,
            clue_progression=summary.clue_progression,
            stop_reason=summary.stop_reason,
            rule_cue_fingerprint=stable_fingerprint(summary.to_payload()),
        )

    def to_payload(self) -> JsonObject:
        return {
            "cue_count": self.cue_count,
            "cue_types": list(self.cue_types),
            "clue_progression": self.clue_progression.to_payload(),
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "rule_cue_fingerprint": self.rule_cue_fingerprint,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


def build_rule_cues_from_metadata(
    *,
    metadata: Mapping[str, Any],
    actor_id: str,
    round_index: int,
) -> tuple[AiSandboxCocRuleCue, ...]:
    cue_types = _cue_types_from_metadata(metadata)
    cues: list[AiSandboxCocRuleCue] = []
    for index, cue_type in enumerate(cue_types, start=1):
        cues.append(
            AiSandboxCocRuleCue.build(
                cue_id=f"rule-cue-{round_index}-{actor_id}-{index}-{cue_type.value}",
                cue_type=cue_type,
                actor_id=actor_id,
                round_index=round_index,
                clue_refs=_clue_refs_for_cue(cue_type, metadata),
                npc_refs=_csv(metadata.get("npc_ref") or metadata.get("npc_refs")),
                metadata={"source": "provider_safe_rule_cue_metadata"},
            )
        )
    return tuple(cues)


def stop_reason_for_rule_cues(
    cues: Sequence[AiSandboxCocRuleCue],
) -> AiSandboxFullAutoStopReason | None:
    cue_types = {cue.cue_type for cue in cues}
    if AiSandboxCocRuleCueType.DICE_REQUIRED in cue_types:
        return AiSandboxFullAutoStopReason.DICE_REQUIRED
    if (
        AiSandboxCocRuleCueType.SAN_CHECK_SUGGESTED in cue_types
        or AiSandboxCocRuleCueType.COMBAT_OR_CHASE_POSSIBLE in cue_types
    ):
        return AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED
    if AiSandboxCocRuleCueType.KEEPER_ADJUDICATION_NEEDED in cue_types:
        return AiSandboxFullAutoStopReason.MANUAL_REVIEW_REQUIRED
    return None


def discovered_clue_refs_from_cues(
    cues: Sequence[AiSandboxCocRuleCue],
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            clue_ref
            for cue in cues
            if cue.cue_type == AiSandboxCocRuleCueType.CLUE_DISCOVERED
            for clue_ref in cue.clue_refs
        )
    )


def uncertain_clue_refs_from_cues(
    cues: Sequence[AiSandboxCocRuleCue],
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            clue_ref
            for cue in cues
            if cue.cue_type == AiSandboxCocRuleCueType.CLUE_MISSED_OR_UNCERTAIN
            for clue_ref in cue.clue_refs
        )
    )


def rule_cue_metadata(cues: Sequence[AiSandboxCocRuleCue]) -> Mapping[str, str]:
    if not cues:
        return {
            "rule_cue_count": "0",
            "rule_cue_types": "",
            "rule_cue_fingerprint": stable_fingerprint({"rule_cues": []}),
            "discovered_clue_refs": "",
            "uncertain_clue_refs": "",
        }
    cue_payloads = [cue.to_payload() for cue in cues]
    return {
        "rule_cue_count": str(len(cues)),
        "rule_cue_types": ",".join(dict.fromkeys(cue.cue_type.value for cue in cues)),
        "rule_cue_fingerprint": stable_fingerprint({"rule_cues": cue_payloads}),
        "discovered_clue_refs": ",".join(discovered_clue_refs_from_cues(cues)),
        "uncertain_clue_refs": ",".join(uncertain_clue_refs_from_cues(cues)),
        "stop_reason_from_rule_cue": (
            stop_reason_for_rule_cues(cues).value
            if stop_reason_for_rule_cues(cues)
            else ""
        ),
    }


def _cue_types_from_metadata(metadata: Mapping[str, Any]) -> tuple[AiSandboxCocRuleCueType, ...]:
    raw = metadata.get("rule_cue") or metadata.get("rule_cues") or metadata.get("coc_rule_cue")
    cue_types: list[AiSandboxCocRuleCueType] = []
    for value in _csv(raw):
        try:
            cue_types.append(AiSandboxCocRuleCueType(value))
        except ValueError:
            continue
    return tuple(dict.fromkeys(cue_types))


def _clue_refs_for_cue(
    cue_type: AiSandboxCocRuleCueType,
    metadata: Mapping[str, Any],
) -> tuple[str, ...]:
    if cue_type == AiSandboxCocRuleCueType.CLUE_DISCOVERED:
        return _csv(
            metadata.get("discovered_clue_refs")
            or metadata.get("discovered_clue_ref")
            or metadata.get("clue_refs")
            or metadata.get("clue_ref")
        )
    if cue_type == AiSandboxCocRuleCueType.CLUE_MISSED_OR_UNCERTAIN:
        return _csv(
            metadata.get("uncertain_clue_refs")
            or metadata.get("uncertain_clue_ref")
            or metadata.get("clue_refs")
            or metadata.get("clue_ref")
        )
    return _csv(metadata.get("clue_refs") or metadata.get("clue_ref"))


def _stop_reason_for_cue_type(
    cue_type: AiSandboxCocRuleCueType,
) -> AiSandboxFullAutoStopReason | None:
    return stop_reason_for_rule_cues(
        (
            AiSandboxCocRuleCue(
                cue_id="temporary",
                cue_type=cue_type,
                actor_id="temporary",
                round_index=0,
            ),
        )
    )


def _coerce_cue_type(value: AiSandboxCocRuleCueType | str) -> AiSandboxCocRuleCueType:
    if isinstance(value, AiSandboxCocRuleCueType):
        return value
    return AiSandboxCocRuleCueType(_text(value))


def _csv(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.replace(";", ",").split(",")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        parts = [str(item) for item in value]
    else:
        parts = [str(value)]
    return tuple(dict.fromkeys(_text(part) for part in parts if _text(part)))


def _text_tuple(values: Sequence[Any]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_text(value) for value in values if _text(value)))


def _metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    safe: dict[str, str] = {}
    for key, value in list(metadata.items())[:_MAX_METADATA_ITEMS]:
        text = f"{key} {value}"
        if _contains_forbidden_marker(text):
            continue
        safe[_text(key)] = _text(value)
    return safe


def _text(value: Any) -> str:
    return str(value or "").strip()[:_MAX_TEXT_LENGTH]


def _contains_forbidden_marker(payload: Any) -> bool:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True) if not isinstance(payload, str) else payload
    lowered = _strip_allowed_boundary_text(text).casefold()
    return any(
        marker in lowered
        for marker in (
            "raw_context",
            "raw_provider_envelope",
            "raw_model_output",
            "session_json",
            "private_notes",
            "secret_state_refs",
            "authoritative_apply",
            "enqueue_review",
            "approve_action",
            "table_loop",
            "production_ai_enabled",
            "autonomous_canonical",
            "canonical_progression",
            "data/coc_runner.db",
        )
    )


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "review_enqueued": "review-boundary-field",
        "canonical_state_mutated": "canonical-boundary-field",
        "db_written": "db-boundary-field",
        "behavior_memory_updated": "behavior-memory-boundary-field",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized
