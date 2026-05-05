from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_provider_contracts import (
    AiProviderRawResponse,
    JsonObject,
)


class AiProviderErrorCode(StrEnum):
    PROVIDER_TRANSPORT_ERROR = "provider_transport_error"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_RATE_LIMITED = "provider_rate_limited"
    PROVIDER_REFUSED = "provider_refused"
    PROVIDER_EMPTY_OUTPUT = "provider_empty_output"
    PROVIDER_MALFORMED_OUTPUT = "provider_malformed_output"
    PROVIDER_OVERSIZED_OUTPUT = "provider_oversized_output"
    PROVIDER_ROLE_MISMATCH = "provider_role_mismatch"
    PROVIDER_DISALLOWED_CONTENT = "provider_disallowed_content"
    PROVIDER_UNKNOWN_ERROR = "provider_unknown_error"


@dataclass(frozen=True)
class AiProviderFailure:
    code: AiProviderErrorCode
    message: str
    provider_name: str
    retry_allowed: bool = False
    retry_after: int | None = None

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "provider_name": self.provider_name,
            "retry_allowed": self.retry_allowed,
            "retry_after": self.retry_after,
        }


class AiModelOutputAdapterError(ValueError):
    def __init__(
        self,
        *,
        code: str,
        message: str,
        field: str | None = None,
        provider_error: AiProviderFailure | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field
        self.provider_error = provider_error


def provider_failure(
    code: AiProviderErrorCode,
    *,
    provider_name: str,
) -> AiProviderFailure:
    messages = {
        AiProviderErrorCode.PROVIDER_TRANSPORT_ERROR: "Provider transport failed before producing a usable turn output.",
        AiProviderErrorCode.PROVIDER_TIMEOUT: "Provider transport timed out before producing a usable turn output.",
        AiProviderErrorCode.PROVIDER_RATE_LIMITED: "Provider transport reported rate limiting.",
        AiProviderErrorCode.PROVIDER_REFUSED: "Provider refused to produce a reviewable turn output.",
        AiProviderErrorCode.PROVIDER_EMPTY_OUTPUT: "Provider returned an empty turn output.",
        AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT: "Provider returned malformed turn output.",
        AiProviderErrorCode.PROVIDER_OVERSIZED_OUTPUT: "Provider returned oversized turn output.",
        AiProviderErrorCode.PROVIDER_ROLE_MISMATCH: "Provider output role did not match the requested AI role.",
        AiProviderErrorCode.PROVIDER_DISALLOWED_CONTENT: "Provider output contained disallowed content.",
        AiProviderErrorCode.PROVIDER_UNKNOWN_ERROR: "Provider failed with an unknown sanitized error.",
    }
    return AiProviderFailure(
        code=code,
        message=messages[code],
        provider_name=provider_name,
        retry_allowed=False,
        retry_after=None,
    )


def provider_failure_from_exception(
    exc: Exception,
    *,
    provider_name: str,
) -> AiProviderFailure:
    searchable = f"{exc.__class__.__name__} {str(exc)}".lower()
    if isinstance(exc, TimeoutError) or "timeout" in searchable or "timed out" in searchable:
        return provider_failure(
            AiProviderErrorCode.PROVIDER_TIMEOUT,
            provider_name=provider_name,
        )
    if "rate" in searchable and "limit" in searchable:
        return provider_failure(
            AiProviderErrorCode.PROVIDER_RATE_LIMITED,
            provider_name=provider_name,
        )
    return provider_failure(
        AiProviderErrorCode.PROVIDER_TRANSPORT_ERROR,
        provider_name=provider_name,
    )


def provider_response_is_refusal(response: AiProviderRawResponse) -> bool:
    if isinstance(response.raw_json, dict) and "refusal" in response.raw_json:
        return True
    if isinstance(response.raw_text, str):
        normalized = response.raw_text.strip().lower()
        return normalized.startswith("refusal") or '"refusal"' in normalized
    return False


def provider_failure_from_adapter_error(
    error: Any,
    *,
    is_provider_agent: bool,
    provider_name: str,
) -> AiProviderFailure | None:
    if not is_provider_agent:
        return None
    provider_error = getattr(error, "provider_error", None)
    if provider_error is not None:
        return provider_error
    code_map = {
        "invalid_model_output_json": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "missing_model_output": AiProviderErrorCode.PROVIDER_EMPTY_OUTPUT,
        "missing_model_output_field": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "unknown_model_output_field": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "invalid_model_output_action": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "model_output_too_large": AiProviderErrorCode.PROVIDER_OVERSIZED_OUTPUT,
        "model_output_role_mismatch": AiProviderErrorCode.PROVIDER_ROLE_MISMATCH,
    }
    mapped_code = code_map.get(
        getattr(error, "code", ""),
        AiProviderErrorCode.PROVIDER_UNKNOWN_ERROR,
    )
    return provider_failure(mapped_code, provider_name=provider_name)
