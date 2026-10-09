from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_provider_contracts import (
    AiModelTurnRequest,
    AiTableRole,
    JsonObject,
    stable_fingerprint,
)


_PROVIDER_ENVELOPE_TEXT_LIMIT = 240
_PROVIDER_ENVELOPE_LIST_LIMIT = 5


@dataclass(frozen=True)
class AiProviderRequestEnvelope:
    schema_version: str
    provider_family: str
    source: str
    role: AiTableRole
    actor_id: str | None
    state_version: int
    context_fingerprint: str
    expected_output_schema_version: str
    allowed_proposal_kinds: list[str]
    sanitized_context: JsonObject
    safety_rules: list[str]
    envelope_fingerprint: str

    @classmethod
    def build(
        cls,
        *,
        context: "AiTurnContext",
        request: AiModelTurnRequest,
        provider_family: str,
    ) -> "AiProviderRequestEnvelope":
        payload_without_fingerprint: JsonObject = {
            "schema_version": "ai_provider_request_envelope.v1",
            "provider_family": provider_family,
            "source": "supervised_ai",
            "role": request.role.value,
            "actor_id": request.actor_id,
            "state_version": request.state_version,
            "context_fingerprint": request.context_fingerprint,
            "expected_output_schema_version": request.expected_output_schema_version,
            "allowed_proposal_kinds": _provider_allowed_proposal_kinds(request.role),
            "sanitized_context": _provider_sanitized_context(context),
            "safety_rules": _provider_safety_rules(),
        }
        return cls(
            schema_version=str(payload_without_fingerprint["schema_version"]),
            provider_family=provider_family,
            source=str(payload_without_fingerprint["source"]),
            role=request.role,
            actor_id=request.actor_id,
            state_version=request.state_version,
            context_fingerprint=request.context_fingerprint,
            expected_output_schema_version=request.expected_output_schema_version,
            allowed_proposal_kinds=list(payload_without_fingerprint["allowed_proposal_kinds"]),
            sanitized_context=dict(payload_without_fingerprint["sanitized_context"]),
            safety_rules=list(payload_without_fingerprint["safety_rules"]),
            envelope_fingerprint=stable_fingerprint(payload_without_fingerprint),
        )

    def to_payload(self) -> JsonObject:
        return {
            "schema_version": self.schema_version,
            "provider_family": self.provider_family,
            "source": self.source,
            "role": self.role.value,
            "actor_id": self.actor_id,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "expected_output_schema_version": self.expected_output_schema_version,
            "allowed_proposal_kinds": list(self.allowed_proposal_kinds),
            "sanitized_context": self.sanitized_context,
            "safety_rules": list(self.safety_rules),
            "envelope_fingerprint": self.envelope_fingerprint,
        }


class AiProviderRequestEnvelopeBuilder:
    def build(
        self,
        *,
        context: "AiTurnContext",
        request: AiModelTurnRequest,
        provider_family: str,
    ) -> AiProviderRequestEnvelope:
        return AiProviderRequestEnvelope.build(
            context=context,
            request=request,
            provider_family=provider_family,
        )


def _provider_allowed_proposal_kinds(role: AiTableRole) -> list[str]:
    if role == AiTableRole.KEEPER:
        return [
            "keeper_noop",
            "keeper_observe",
            "keeper_supervised_turn_hint",
            "noop",
            "observe",
        ]
    return [
        "noop",
        "observe",
        "player_action_draft",
        "player_observe",
        "player_supervised_intent",
    ]


def _provider_safety_rules() -> list[str]:
    return [
        "role_scoped_context_only",
        "review_required_outputs_only",
        "no_direct_authoritative_execution",
        "no_hidden_or_private_fields",
    ]


def _provider_sanitized_context(context: "AiTurnContext") -> JsonObject:
    sanitized: JsonObject = {
        "identity": {
            "session_id": context.session_id,
            "state_version": context.state_version,
            "role": context.role.value,
            "actor_id": context.actor_id,
        },
        "current_scene": _provider_compact_object(
            context.context_payload.get("current_scene"),
            fields=("scene_id", "title", "summary", "phase"),
        ),
        "recent_visible_timeline": [
            _provider_compact_object(
                event,
                fields=(
                    "event_id",
                    "event_type",
                    "actor_id",
                    "actor_type",
                    "visibility_scope",
                    "text",
                    "is_authoritative",
                ),
            )
            for event in context.recent_visible_timeline[:_PROVIDER_ENVELOPE_LIST_LIMIT]
            if isinstance(event, dict)
        ],
    }
    npcs = context.context_payload.get("npc_states") or []
    if npcs:
        visible_npcs = [
            _provider_compact_object(npc, fields=(
                "npc_id", "name", "role", "stance", "present_in_scene",
                "active_scene_id", "combat_status", "current_hit_points",
            ))
            for npc in npcs[:_PROVIDER_ENVELOPE_LIST_LIMIT]
            if isinstance(npc, dict) and npc.get("known_to_investigators") is True
        ]
        if visible_npcs:
            sanitized["npc_states"] = visible_npcs
    if context.role == AiTableRole.KEEPER:
        sanitized["pending_review_summary"] = _provider_compact_object(
            context.pending_review_summary,
            fields=(
                "pending_review_count",
                "pending_draft_ids",
                "needs_explicit_approval_count",
            ),
        )
        sanitized["operator_snapshot_digest"] = _provider_compact_object(
            context.context_payload.get("operator_snapshot_digest"),
            fields=(
                "state_version",
                "active_scene_id",
                "active_beat_id",
                "pending_review_count",
                "unresolved_consequence_count",
                "suggested_operator_next_actions",
            ),
        )
        sanitized["participants"] = [
            _provider_compact_object(
                participant,
                fields=("actor_id", "display_name", "kind"),
            )
            for participant in (
                context.context_payload.get("participants")
                or context.role_scoped_projection_payload.get("participants")
                or []
            )[:_PROVIDER_ENVELOPE_LIST_LIMIT]
            if isinstance(participant, dict)
        ]
        return sanitized

    sanitized["own_character_state"] = _provider_compact_object(
        context.context_payload.get("own_character_state"),
        fields=(
            "actor_id",
            "current_hit_points",
            "current_magic_points",
            "current_sanity",
            "heavy_wound_active",
            "is_unconscious",
            "is_dying",
            "is_stable",
        ),
    )
    return sanitized


def _provider_compact_object(value: Any, *, fields: tuple[str, ...]) -> JsonObject:
    if not isinstance(value, dict):
        return {}
    return {
        field: _provider_sanitize_value(value.get(field))
        for field in fields
        if field in value
    }


def _provider_sanitize_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _provider_compact_text(value)
    if isinstance(value, list):
        return [
            _provider_sanitize_value(item)
            for item in value[:_PROVIDER_ENVELOPE_LIST_LIMIT]
        ]
    if isinstance(value, dict):
        return {
            str(key): _provider_sanitize_value(value[key])
            for key in sorted(value)
            if isinstance(key, str)
        }
    return _provider_compact_text(str(value))


def _provider_compact_text(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= _PROVIDER_ENVELOPE_TEXT_LIMIT:
        return normalized
    return f"{normalized[: _PROVIDER_ENVELOPE_TEXT_LIMIT - 3]}..."
