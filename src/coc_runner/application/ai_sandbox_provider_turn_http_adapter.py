from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunTransportError,
    AiSandboxLiveDryRunTransportTimeout,
)
from coc_runner.application.ai_sandbox_provider_backed_one_round_service import (
    AiSandboxProviderBackedActorInput,
    AiSandboxProviderBackedActorOutput,
    AiSandboxProviderTurnPort,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
)


_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "raw provider body",
    "raw session_json",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "ai_player_secret_marker",
)
_DIRECT_OR_AUTONOMOUS_MARKERS = (
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "production ai enabled",
    "autonomous canonical",
    "canonical progression",
)


@dataclass(frozen=True)
class AiSandboxProviderTurnHttpAdapterConfig:
    base_url: str
    timeout_seconds: int


class AiSandboxProviderTurnHttpAdapter(AiSandboxProviderTurnPort):
    def __init__(
        self,
        config: AiSandboxProviderTurnHttpAdapterConfig,
        *,
        transport: AiSandboxActualHttpTransport | None = None,
    ) -> None:
        self._config = config
        self._transport = transport or AiSandboxActualHttpTransport()

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderBackedActorInput,
    ) -> AiSandboxProviderBackedActorOutput:
        payload = _request_payload(actor_input)
        try:
            response = self._transport.post_json(
                self._config.base_url,
                payload,
                self._config.timeout_seconds,
            )
        except AiSandboxLiveDryRunTransportTimeout:
            return _safe_failure_output(actor_input, "timeout")
        except AiSandboxLiveDryRunTransportError as exc:
            return _safe_failure_output(actor_input, _safe_status(exc.code))
        except (OSError, TimeoutError):
            return _safe_failure_output(actor_input, "endpoint_unavailable")

        if response.status_code < 200 or response.status_code >= 300:
            return _safe_failure_output(
                actor_input,
                _safe_status(response.error_code or "provider_error"),
            )
        if response.json_body is None:
            return _safe_failure_output(
                actor_input,
                _safe_status(response.error_code or "invalid_json"),
            )
        if _unsafe_markers(response.json_body):
            return _safe_failure_output(actor_input, "safety_stop")
        if not _has_required_success_fields(response.json_body):
            return _safe_failure_output(actor_input, "collector_mismatch")

        status = _safe_status(response.json_body.get("status") or "ok")
        if status != "ok":
            return _safe_failure_output(actor_input, status)

        return AiSandboxProviderBackedActorOutput.build(
            actor_id=actor_input.actor_id,
            role=actor_input.role,
            round_index=actor_input.round_index,
            status="ok",
            event_kind=_event_kind(
                response.json_body.get("event_kind"),
                actor_input.role,
            ),
            summary_fingerprint=str(response.json_body["summary_fingerprint"]),
            proposed_event_fingerprint=str(
                response.json_body["proposed_event_fingerprint"]
            ),
            validation_fingerprint=str(response.json_body["validation_fingerprint"]),
            stop_reason=_stop_reason(response.json_body.get("stop_reason")),
            metadata=_safe_metadata(response.json_body.get("metadata")),
            not_authoritative=True,
            canonical_state_mutated=False,
        )


def _request_payload(actor_input: AiSandboxProviderBackedActorInput) -> dict[str, Any]:
    return {
        "run_id": actor_input.run_id,
        "actor_id": actor_input.actor_id,
        "role": actor_input.role.value,
        "actor_order": actor_input.actor_order,
        "round_index": actor_input.round_index,
        "scenario_id": actor_input.scenario_id,
        "party_id": actor_input.party_id,
        "context_fingerprint": actor_input.context_fingerprint,
        "visible_context_summary_fingerprint": (
            actor_input.visible_context_summary_fingerprint
        ),
        "private_context_fingerprint": actor_input.private_context_fingerprint,
        "synthetic_state_fingerprint": actor_input.synthetic_state_fingerprint,
        "request_metadata": {
            "adapter": "provider_turn_http_adapter",
            "context_included": False,
            "provider_body_persisted": False,
            "dry_run_only": True,
            "not_authoritative": True,
        },
    }


def _safe_failure_output(
    actor_input: AiSandboxProviderBackedActorInput,
    status: str,
) -> AiSandboxProviderBackedActorOutput:
    safe_status = _safe_status(status)
    return AiSandboxProviderBackedActorOutput.build(
        actor_id=actor_input.actor_id,
        role=actor_input.role,
        round_index=actor_input.round_index,
        status=safe_status,
        event_kind=_default_event_kind(actor_input.role),
        summary_fingerprint=_fingerprint("summary", actor_input.actor_id, safe_status),
        proposed_event_fingerprint=_fingerprint(
            "proposal",
            actor_input.actor_id,
            safe_status,
        ),
        validation_fingerprint=_fingerprint(
            "validation",
            actor_input.actor_id,
            safe_status,
        ),
        metadata={
            "adapter": "provider_turn_http_adapter",
            "safe_failure": "true",
            "provider_body_persisted": "false",
        },
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _safe_status(value: Any) -> str:
    text = str(value or "").strip().casefold()
    allowed = {
        "ok",
        "provider_error",
        "endpoint_unavailable",
        "timeout",
        "invalid_json",
        "collector_mismatch",
        "safety_stop",
        "secret_boundary_violation",
        "visibility_violation",
        "repeated_action_loop",
        "combat_or_san_required",
        "dice_required",
    }
    if text == "response_too_large":
        return "provider_error"
    return text if text in allowed else "safety_stop"


def _event_kind(
    value: Any,
    role: AiSandboxActorRole,
) -> AiSandboxSyntheticEventKind:
    if isinstance(value, AiSandboxSyntheticEventKind):
        return value
    text = str(value or "").strip()
    if not text:
        return _default_event_kind(role)
    by_name = AiSandboxSyntheticEventKind.__members__.get(text.upper())
    if by_name is not None:
        return by_name
    try:
        return AiSandboxSyntheticEventKind(text.casefold())
    except ValueError:
        return _default_event_kind(role)


def _default_event_kind(role: AiSandboxActorRole) -> AiSandboxSyntheticEventKind:
    return (
        AiSandboxSyntheticEventKind.KP_NARRATION
        if role == AiSandboxActorRole.KEEPER
        else AiSandboxSyntheticEventKind.PLAYER_INTENT
    )


def _stop_reason(value: Any) -> AiSandboxFullAutoStopReason | None:
    if value in {None, ""}:
        return None
    text = str(value)
    try:
        return AiSandboxFullAutoStopReason(text)
    except ValueError:
        return AiSandboxFullAutoStopReason.SAFETY_STOP


def _has_required_success_fields(payload: Mapping[str, Any]) -> bool:
    return all(
        isinstance(payload.get(field), str) and str(payload.get(field)).strip()
        for field in (
            "summary_fingerprint",
            "proposed_event_fingerprint",
            "validation_fingerprint",
        )
    )


def _safe_metadata(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {"adapter": "provider_turn_http_adapter"}
    metadata: dict[str, str] = {"adapter": "provider_turn_http_adapter"}
    for key, item in list(value.items())[:12]:
        key_text = str(key).strip()
        item_text = str(item).strip()
        if key_text and item_text:
            metadata[key_text[:80]] = item_text[:160]
    metadata["provider_body_persisted"] = "false"
    return metadata


def _unsafe_markers(value: Any) -> bool:
    lowered = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).casefold()
    return any(marker in lowered for marker in (*_RAW_OR_SECRET_MARKERS, *_DIRECT_OR_AUTONOMOUS_MARKERS))


def _fingerprint(*parts: object) -> str:
    text = json.dumps([str(part) for part in parts], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]
