from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_provider_json_contract import (
    extract_provider_json_contract,
    provider_json_contract_for_request,
)


JsonObject = dict[str, Any]

SUPPORTED_LOCAL_PROVIDER_PRESETS = (
    "openai-compatible-chat",
    "ollama-generate",
    "llama-cpp-completion",
)

_DEFAULT_MODEL = "local-ai-sandbox"
_DEFAULT_N_PREDICT = 700

_FORBIDDEN_MARKERS = (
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
)


class AiSandboxLocalProviderPresetErrorCode(StrEnum):
    UNSUPPORTED_PRESET = "unsupported_preset"
    MISSING_RESPONSE_FIELD = "missing_response_field"
    INVALID_JSON = "invalid_json"
    UNSAFE_MARKER = "safety_stop"
    INVALID_OUTPUT = "invalid_output"


@dataclass(frozen=True)
class AiSandboxLocalProviderPresetTextResult:
    ok: bool
    text: str = ""
    error_code: str = ""


@dataclass(frozen=True)
class AiSandboxLocalProviderPresetJsonResult:
    ok: bool
    payload: Mapping[str, Any] | None = None
    error_code: str = ""
    diagnostics: Mapping[str, Any] | None = None


def validate_local_provider_preset(preset: str | None) -> str | None:
    normalized = str(preset or "").strip()
    if not normalized:
        return None
    if normalized not in SUPPORTED_LOCAL_PROVIDER_PRESETS:
        raise ValueError("unsupported_preset")
    return normalized


def local_provider_request_shape(preset: str | None) -> str:
    normalized = validate_local_provider_preset(preset)
    if normalized is None:
        return "project-safe-json"
    if normalized == "openai-compatible-chat":
        return "openai-compatible-chat.messages"
    if normalized == "ollama-generate":
        return "ollama-generate.prompt"
    return "llama-cpp-completion.prompt"


def local_provider_response_shape(preset: str | None) -> str:
    normalized = validate_local_provider_preset(preset)
    if normalized is None:
        return "project-safe-json.safe_payload"
    if normalized == "openai-compatible-chat":
        return "openai-compatible-chat.choices[0].message.content"
    if normalized == "ollama-generate":
        return "ollama-generate.response"
    return "llama-cpp-completion.content"


def build_local_provider_request(
    *,
    preset: str,
    request_type: str,
    request_payload: Mapping[str, Any],
    model: str = _DEFAULT_MODEL,
    provider_model: str | None = None,
    n_predict: int = _DEFAULT_N_PREDICT,
) -> JsonObject:
    normalized = validate_local_provider_preset(preset)
    if normalized is None:
        raise ValueError("unsupported_preset")
    model_name = _normalize_provider_model(provider_model or model)
    prompt = _prompt_for_request(
        request_type=request_type,
        request_payload=request_payload,
    )
    if normalized == "openai-compatible-chat":
        return {
            "model": model_name,
            "messages": (
                {
                    "role": "system",
                    "content": (
                        "You are an AI Sandbox local provider adapter. Return sanitized "
                        "JSON only. Do not include private notes or authoritative actions."
                    ),
                },
                {"role": "user", "content": prompt},
            ),
            "stream": False,
        }
    if normalized == "ollama-generate":
        return {
            "model": model_name,
            "prompt": prompt,
            "format": "json",
            "options": {
                "num_predict": int(n_predict),
                "temperature": 0,
            },
            "keep_alive": 0,
            "stream": False,
        }
    return {
        "prompt": prompt,
        "n_predict": int(n_predict),
        "stream": False,
    }


def extract_local_provider_text(
    *,
    preset: str,
    response_json: Mapping[str, Any],
) -> AiSandboxLocalProviderPresetTextResult:
    normalized = validate_local_provider_preset(preset)
    if normalized is None:
        return AiSandboxLocalProviderPresetTextResult(
            ok=False,
            error_code=AiSandboxLocalProviderPresetErrorCode.UNSUPPORTED_PRESET.value,
        )
    if normalized == "openai-compatible-chat":
        text = _openai_message_content(response_json)
    elif normalized == "ollama-generate":
        text = response_json.get("response")
    else:
        text = response_json.get("content")
    if not isinstance(text, str) or not text.strip():
        return AiSandboxLocalProviderPresetTextResult(
            ok=False,
            error_code=AiSandboxLocalProviderPresetErrorCode.MISSING_RESPONSE_FIELD.value,
        )
    if _contains_forbidden_marker(text):
        return AiSandboxLocalProviderPresetTextResult(
            ok=False,
            error_code=AiSandboxLocalProviderPresetErrorCode.UNSAFE_MARKER.value,
        )
    return AiSandboxLocalProviderPresetTextResult(ok=True, text=text.strip())


def extract_local_provider_json(
    *,
    preset: str,
    response_json: Mapping[str, Any],
    request_type: str | None = None,
    actor_id: str | None = None,
    actor_role: str | None = None,
) -> AiSandboxLocalProviderPresetJsonResult:
    text_result = extract_local_provider_text(
        preset=preset,
        response_json=response_json,
    )
    if not text_result.ok:
        return AiSandboxLocalProviderPresetJsonResult(
            ok=False,
            error_code=text_result.error_code,
        )
    if str(request_type or "").strip().casefold() in {"scenario", "party", "loop_turn"}:
        contract_result = extract_provider_json_contract(
            text=text_result.text,
            contract_stage=str(request_type),
            actor_id=actor_id,
            actor_role=actor_role,
        )
        diagnostics = contract_result.diagnostics.to_payload()
        if not contract_result.ok or contract_result.payload is None:
            return AiSandboxLocalProviderPresetJsonResult(
                ok=False,
                error_code=diagnostics["contract_error_code"],
                diagnostics=diagnostics,
            )
        return AiSandboxLocalProviderPresetJsonResult(
            ok=True,
            payload=dict(contract_result.payload),
            diagnostics=diagnostics,
        )
    try:
        parsed = json.loads(text_result.text)
    except json.JSONDecodeError:
        return AiSandboxLocalProviderPresetJsonResult(
            ok=False,
            error_code=AiSandboxLocalProviderPresetErrorCode.INVALID_JSON.value,
        )
    if not isinstance(parsed, Mapping):
        return AiSandboxLocalProviderPresetJsonResult(
            ok=False,
            error_code=AiSandboxLocalProviderPresetErrorCode.INVALID_OUTPUT.value,
        )
    if _contains_forbidden_marker(parsed):
        return AiSandboxLocalProviderPresetJsonResult(
            ok=False,
            error_code=AiSandboxLocalProviderPresetErrorCode.UNSAFE_MARKER.value,
        )
    return AiSandboxLocalProviderPresetJsonResult(ok=True, payload=dict(parsed))


def _prompt_for_request(
    *,
    request_type: str,
    request_payload: Mapping[str, Any],
) -> str:
    normalized_request_type = str(request_type).strip().casefold()
    if normalized_request_type == "loop_turn":
        return _compact_loop_turn_prompt(request_payload)
    if normalized_request_type in {"scenario", "party"}:
        return _compact_generation_prompt(
            request_type=normalized_request_type,
            request_payload=request_payload,
        )
    return json.dumps(
        {
            "request_type": str(request_type),
            "request_payload": dict(request_payload),
            "response_contract": _response_contract_for_request(
                request_type,
                request_payload=request_payload,
            ),
            "artifact_only": True,
            "not_authoritative": True,
            "raw_provider_body_persisted": False,
        },
        ensure_ascii=False,
        sort_keys=True,
    )


def _compact_generation_prompt(
    *,
    request_type: str,
    request_payload: Mapping[str, Any],
) -> str:
    contract = _response_contract_for_request(
        request_type,
        request_payload=request_payload,
    )
    example = contract.get("example") if isinstance(contract, Mapping) else {}
    request_context = request_payload.get("request_context")
    context = request_context if isinstance(request_context, Mapping) else {}
    variant = str(context.get("variant") or request_payload.get("variant") or "")
    seed = str(context.get("seed") or request_payload.get("seed") or "")
    players = str(context.get("players") or request_payload.get("players") or "")
    required = contract.get("required_safe_payload_keys") or ()
    return "\n".join(
        (
            "Return JSON only. No Markdown. No code fence. No explanation.",
            "Top-level keys must be exactly: status, safe_payload.",
            "Do not return request_type, request_payload, response_contract, or response_json_example.",
            "Do not wrap the answer in another object.",
            "Use every required safe_payload key listed below.",
            "If uncertain, fill short public-safe placeholder values instead of omitting keys.",
            "Do not include private notes, raw context, or authoritative actions.",
            f"REQUEST_TYPE={request_type}",
            f"REQUEST_VARIANT={variant}",
            f"REQUEST_SEED={seed}",
            f"REQUEST_PLAYERS={players}",
            "REQUIRED_SAFE_PAYLOAD_KEYS="
            + ", ".join(str(item) for item in required),
            "Return only one JSON object matching this example:",
            json.dumps(example, ensure_ascii=False, sort_keys=False),
        )
    )


def _compact_loop_turn_prompt(request_payload: Mapping[str, Any]) -> str:
    contract = _response_contract_for_request(
        "loop_turn",
        request_payload=request_payload,
    )
    example = contract.get("example") if isinstance(contract, Mapping) else {}
    role = str(request_payload.get("role") or request_payload.get("actor_role") or "")
    actor_id = str(request_payload.get("actor_id") or "")
    round_index = str(request_payload.get("round_index") or "")
    metadata = request_payload.get("metadata")
    variant = ""
    if isinstance(metadata, Mapping):
        variant = str(metadata.get("variant") or "")
    metadata_map = metadata if isinstance(metadata, Mapping) else {}
    round_strategy_hint = str(metadata_map.get("round_strategy_hint") or "")
    previous_action_context = str(metadata_map.get("previous_action_context") or "")
    next_hook_context = str(metadata_map.get("next_hook_context") or "")
    phase_options = str(metadata_map.get("phase_aware_action_option_list") or "")
    preferred_action = str(metadata_map.get("preferred_action_intent") or "")
    preferred_keeper_response = str(
        metadata_map.get("preferred_keeper_response_type") or ""
    )
    allowed_action = contract.get("allowed_action_intent") or ()
    allowed_keeper = contract.get("allowed_keeper_response_type") or ()
    allowed_scene = contract.get("allowed_scene_progression_tag") or ()
    enum_lines: list[str] = []
    if allowed_keeper:
        enum_lines.append(
            "keeper_response_type choose one: "
            + ", ".join(str(item) for item in allowed_keeper)
        )
    if allowed_action:
        enum_lines.append(
            "action_intent choose one: "
            + ", ".join(str(item) for item in allowed_action)
        )
    enum_lines.append(
        "scene_progression_tag choose one: "
        + ", ".join(str(item) for item in allowed_scene)
    )
    return "\n".join(
        (
            "Return JSON only. No Markdown. No code fence. No explanation.",
            "Use exactly this object shape. Use exactly these keys.",
            "Do not translate JSON keys. Only values may be Chinese.",
            "Do not include comments.",
            "Boolean must be true, not 'true'.",
            "If uncertain, use short safe public placeholder values.",
            f"REQUEST_TYPE=loop_turn",
            f"REQUEST_ACTOR_ID={actor_id}",
            f"REQUEST_ACTOR_ROLE={role}",
            f"REQUEST_ROUND_INDEX={round_index}",
            f"REQUEST_VARIANT={variant}",
            f"ROUND_STRATEGY_HINT={round_strategy_hint}",
            "ANTI_REPETITION_HINT=Do not repeat this actor's previous action_intent, "
            "keeper_response_type, or visible sentence. Advance the next hook.",
            f"PREVIOUS_ACTION_CONTEXT={previous_action_context}",
            f"NEXT_HOOK_CONTEXT={next_hook_context}",
            f"PHASE_AWARE_ACTION_OPTIONS_APPLIED={metadata_map.get('phase_aware_action_options') or ''}",
            f"PHASE_AWARE_ACTION_OPTION_LIST={phase_options}",
            f"PREFERRED_ACTION_INTENT={preferred_action}",
            f"PREFERRED_KEEPER_RESPONSE_TYPE={preferred_keeper_response}",
            *enum_lines,
            "Return only one JSON object matching this example:",
            json.dumps(example, ensure_ascii=False, sort_keys=False),
        )
    )


def _response_contract_for_request(
    request_type: str,
    *,
    request_payload: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    if request_type in {"scenario", "party", "loop_turn"}:
        return provider_json_contract_for_request(
            request_type,
            request_payload=request_payload,
        )
    return {
        "status": "ok|provider_error|invalid_output|safety_stop",
        "safe_summary": "public safe summary string",
        "event_kind": "KP_NARRATION|PLAYER_INTENT",
        "metadata": "object",
    }


def _openai_message_content(response_json: Mapping[str, Any]) -> str | None:
    choices = response_json.get("choices")
    if not isinstance(choices, Sequence) or isinstance(choices, (str, bytes, bytearray)):
        return None
    if not choices or not isinstance(choices[0], Mapping):
        return None
    message = choices[0].get("message")
    if not isinstance(message, Mapping):
        return None
    content = message.get("content")
    return content if isinstance(content, str) else None


def _contains_forbidden_marker(value: Any) -> bool:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    lowered = _strip_allowed_boundary_text(text).casefold()
    return any(marker.casefold() in lowered for marker in _FORBIDDEN_MARKERS)


def _normalize_provider_model(value: str | None) -> str:
    normalized = str(value or _DEFAULT_MODEL).strip()
    if not normalized:
        return _DEFAULT_MODEL
    if any(char in normalized for char in "\r\n\t"):
        raise ValueError("invalid_provider_model")
    if len(normalized) > 160:
        raise ValueError("invalid_provider_model")
    return normalized


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "raw_provider_body_persisted": "provider-body-persisted-boundary",
        "not_authoritative": "not-authoritative-boundary",
        "table_loop_used": "table-loop-boundary",
        "review_enqueued": "review-enqueued-boundary",
        "canonical_state_mutated": "canonical-state-boundary",
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
