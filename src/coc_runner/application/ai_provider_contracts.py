from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


JsonObject = dict[str, Any]


class AiTableRole(StrEnum):
    KEEPER = "keeper"
    PLAYER = "player"


@dataclass(frozen=True)
class AiModelTurnRequest:
    role: AiTableRole
    actor_id: str | None
    state_version: int
    context_fingerprint: str
    context_summary: JsonObject
    expected_output_schema_version: str = "ai_turn_proposal.v1"

    @classmethod
    def from_context(cls, context: "AiTurnContext") -> "AiModelTurnRequest":
        return cls(
            role=context.role,
            actor_id=context.actor_id,
            state_version=context.state_version,
            context_fingerprint=context.fingerprint,
            context_summary={
                "identity": context.context_payload.get("identity"),
                "current_scene": context.context_payload.get("current_scene"),
                "recent_visible_event_count": len(context.recent_visible_timeline),
            },
        )

    def to_payload(self) -> JsonObject:
        return {
            "role": self.role.value,
            "actor_id": self.actor_id,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "context_summary": self.context_summary,
            "expected_output_schema_version": self.expected_output_schema_version,
        }


@dataclass(frozen=True)
class AiRawModelOutput:
    provider_name: str
    role: AiTableRole
    source_marker: str = "scripted"
    raw_json: JsonObject | None = None
    raw_text: str | None = None


@dataclass(frozen=True)
class AiProviderRawResponse:
    provider_name: str
    raw_json: JsonObject | None = None
    raw_text: str | None = None
    response_id: str | None = None
    role: AiTableRole | None = None


class AiProviderTransport(Protocol):
    def complete_turn(self, envelope: "AiProviderRequestEnvelope") -> AiProviderRawResponse:
        ...


class AiTurnProviderAdapter(Protocol):
    provider_name: str
    provider_family: str

    def complete_turn(self, envelope: "AiProviderRequestEnvelope") -> AiRawModelOutput:
        ...


def stable_json_dumps(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def stable_fingerprint(value: Any) -> str:
    return hashlib.sha256(stable_json_dumps(value).encode("utf-8")).hexdigest()[:16]
