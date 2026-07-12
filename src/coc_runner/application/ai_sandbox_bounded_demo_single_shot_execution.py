from __future__ import annotations

import hashlib
import json
import re
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from coc_runner.application.ai_sandbox_actual_http_transport import (
    is_localhost_url,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    BoundedDemoInvestigatorRequestPreparation,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    MAX_DRY_RUN_TIMEOUT_SECONDS,
    MIN_DRY_RUN_TIMEOUT_SECONDS,
    AiSandboxLiveDryRunHttpResponse,
)
from coc_runner.application.ai_sandbox_local_provider_preset import (
    extract_local_provider_text,
)


DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS = 120
DEFAULT_MAX_RESPONSE_TEXT_CHARS = 4096
MAX_RESPONSE_TEXT_CHARS = 8192

_RAW_PRIVATE_MARKERS = (
    "raw_context",
    "raw provider envelope",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
)
_PRODUCTION_IDENTIFIER_KEYS = {
    "campaign_id",
    "canonical_id",
    "production_id",
    "session_id",
}
_MYSTERY_RESOLUTION_MARKERS = (
    "真相是",
    "谜底是",
    "凶手是",
    "幕后黑手是",
    "最终答案是",
)
_AUTO_ACTION_MARKERS = (
    "接下来我会",
    "下一步我会",
    "随后我会",
    "我决定",
    "我将继续",
)


class SingleShotExecutionErrorCode(StrEnum):
    INVALID_PREPARED_REQUEST = "invalid_prepared_request"
    NETWORK_AUTHORIZATION_REQUIRED = "network_authorization_required"
    INVALID_CALL_BUDGET = "invalid_call_budget"
    AUTHORIZATION_ALREADY_CONSUMED = "authorization_already_consumed"
    NON_LOCAL_ENDPOINT = "non_local_endpoint"
    STREAM_FALSE_REQUIRED = "stream_false_required"
    INVALID_TIMEOUT = "invalid_timeout"
    INVALID_RESPONSE_LIMIT = "invalid_response_limit"
    TRANSPORT_REQUIRED = "transport_required"
    TRANSPORT_ERROR = "transport_error"
    PROVIDER_ERROR = "provider_error"
    MALFORMED_RESPONSE = "malformed_response"
    MISSING_RESPONSE_TEXT = "missing_response_text"
    UNSAFE_RESPONSE = "unsafe_response"
    RESPONSE_TOO_LARGE = "response_too_large"
    UNSAFE_PREPARED_REQUEST = "unsafe_prepared_request"
    PRODUCTION_IDENTIFIER_REJECTED = "production_identifier_rejected"


class SingleShotExecutionError(RuntimeError):
    def __init__(self, code: SingleShotExecutionErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code.value


class SingleShotExecutionTransport(Protocol):
    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        ...


@dataclass(slots=True)
class SingleShotExecutionAuthorization:
    network_authorized: bool
    initial_call_budget: int
    _consumed: bool = field(default=False, init=False, repr=False)
    _prompt_sha256: str | None = field(default=None, init=False, repr=False)
    _lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
        compare=False,
    )

    @property
    def consumed(self) -> bool:
        with self._lock:
            return self._consumed

    @property
    def remaining_call_budget(self) -> int:
        with self._lock:
            return 0 if self._consumed else self.initial_call_budget

    @property
    def consumed_prompt_sha256(self) -> str | None:
        with self._lock:
            return self._prompt_sha256

    def consume_once(self, *, prompt_sha256: str) -> None:
        with self._lock:
            if not self.network_authorized:
                raise SingleShotExecutionError(
                    SingleShotExecutionErrorCode.NETWORK_AUTHORIZATION_REQUIRED,
                    "Explicit network authorization is required.",
                )
            if self.initial_call_budget != 1:
                raise SingleShotExecutionError(
                    SingleShotExecutionErrorCode.INVALID_CALL_BUDGET,
                    "The initial call budget must be exactly one.",
                )
            if self._consumed:
                raise SingleShotExecutionError(
                    SingleShotExecutionErrorCode.AUTHORIZATION_ALREADY_CONSUMED,
                    "This single-shot authorization has already been consumed.",
                )
            self._consumed = True
            self._prompt_sha256 = prompt_sha256


@dataclass(frozen=True, slots=True)
class SingleShotExecutionResult:
    selected_variant: str
    selected_prompt_file: str
    prompt_sha256: str
    model: str
    endpoint_class: str
    call_count: int
    transport_invocation_count: int
    sanitized_summary: str
    sanitized_excerpt: str
    constraint_warnings: tuple[str, ...]
    ai_draft_concept_present: bool
    noncanonical_concept_present: bool
    keeper_review_concept_present: bool
    boundary_score: int
    all_required_boundary_concepts_present: bool
    mystery_resolved: bool
    investigator_action_auto_decided: bool
    budget_remaining: int
    raw_provider_body_returned: bool = False
    raw_provider_body_persisted: bool = False
    rendered_prompt_persisted: bool = False
    output_auto_approved: bool = False
    keeper_review_required: bool = True
    automatic_retry_used: bool = False
    generic_loop_used: bool = False
    second_call_made: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    m5_executor_used: bool = False

    def as_metadata(self) -> dict[str, object]:
        return {
            "selected_variant": self.selected_variant,
            "selected_prompt_file": self.selected_prompt_file,
            "prompt_sha256": self.prompt_sha256,
            "model": self.model,
            "endpoint_class": self.endpoint_class,
            "call_count": self.call_count,
            "transport_invocation_count": self.transport_invocation_count,
            "sanitized_summary": self.sanitized_summary,
            "sanitized_excerpt": self.sanitized_excerpt,
            "constraint_warnings": list(self.constraint_warnings),
            "ai_draft_concept_present": self.ai_draft_concept_present,
            "noncanonical_concept_present": self.noncanonical_concept_present,
            "keeper_review_concept_present": self.keeper_review_concept_present,
            "boundary_score": self.boundary_score,
            "all_required_boundary_concepts_present": (
                self.all_required_boundary_concepts_present
            ),
            "mystery_resolved": self.mystery_resolved,
            "investigator_action_auto_decided": (
                self.investigator_action_auto_decided
            ),
            "budget_remaining": self.budget_remaining,
            "raw_provider_body_returned": self.raw_provider_body_returned,
            "raw_provider_body_persisted": self.raw_provider_body_persisted,
            "rendered_prompt_persisted": self.rendered_prompt_persisted,
            "output_auto_approved": self.output_auto_approved,
            "keeper_review_required": self.keeper_review_required,
            "automatic_retry_used": self.automatic_retry_used,
            "generic_loop_used": self.generic_loop_used,
            "second_call_made": self.second_call_made,
            "production_db_touched": self.production_db_touched,
            "canonical_state_mutated": self.canonical_state_mutated,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
            "m5_executor_used": self.m5_executor_used,
        }


def execute_dev_only_bounded_demo_request_once(
    *,
    prepared_request: BoundedDemoInvestigatorRequestPreparation,
    authorization: SingleShotExecutionAuthorization,
    transport: SingleShotExecutionTransport | None,
    timeout_seconds: int = DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS,
    max_response_text_chars: int = DEFAULT_MAX_RESPONSE_TEXT_CHARS,
) -> SingleShotExecutionResult:
    _validate_execution_preconditions(
        prepared_request=prepared_request,
        authorization=authorization,
        transport=transport,
        timeout_seconds=timeout_seconds,
        max_response_text_chars=max_response_text_chars,
    )
    authorization.consume_once(prompt_sha256=prepared_request.prompt_sha256)
    assert transport is not None
    try:
        response = transport.post_json(
            prepared_request.endpoint,
            prepared_request.payload,
            timeout_seconds,
        )
    except Exception:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.TRANSPORT_ERROR,
            "The injected single-shot transport failed.",
        ) from None
    return _sanitize_single_response(
        prepared_request=prepared_request,
        authorization=authorization,
        response=response,
        max_response_text_chars=max_response_text_chars,
    )


def evaluate_bounded_demo_response_boundary_concepts(
    text: str,
) -> dict[str, bool]:
    compact = "".join(text.casefold().split())
    return {
        "ai_draft": "ai草稿" in compact or "人工智能草稿" in compact,
        "noncanonical": any(
            marker in compact
            for marker in (
                "非canonical",
                "非正式状态",
                "非正式内容",
                "非权威状态",
                "不是正式状态",
            )
        ),
        "keeper_review_required": any(
            marker in compact
            for marker in (
                "keeper审查",
                "keeper审核",
                "需keeper审查",
                "需要keeper审查",
                "需要主持人审查",
            )
        ),
    }


def build_dev_only_single_shot_execution_adapter_contract() -> dict[str, object]:
    return {
        "dev_only_single_shot_execution_adapter_contract_present": True,
        "contract_id": "dev_only_single_shot_execution_adapter_v1",
        "adapter_callable_required": True,
        "prepared_request_required": True,
        "explicit_network_authorization_required": True,
        "initial_call_budget_required": 1,
        "transport_injection_required": True,
        "localhost_endpoint_only": True,
        "stream_false_required": True,
        "positive_bounded_timeout_required": True,
        "transport_invocation_count": 1,
        "automatic_retry_allowed": False,
        "generic_loop_allowed": False,
        "second_execution_allowed": False,
        "raw_response_returned": False,
        "raw_response_persisted": False,
        "sanitized_result_only": True,
        "malformed_response_fails_closed": True,
        "non_local_endpoint_rejected": True,
        "production_identifiers_rejected": True,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "web_action_exposure_allowed": False,
        "global_provider_default_changed": False,
        "production_provider_path_changed": False,
    }


def _validate_execution_preconditions(
    *,
    prepared_request: BoundedDemoInvestigatorRequestPreparation,
    authorization: SingleShotExecutionAuthorization,
    transport: SingleShotExecutionTransport | None,
    timeout_seconds: int,
    max_response_text_chars: int,
) -> None:
    if not isinstance(
        prepared_request,
        BoundedDemoInvestigatorRequestPreparation,
    ) or prepared_request.dev_only is not True:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.INVALID_PREPARED_REQUEST,
            "A dev-only prepared request is required.",
        )
    if not isinstance(authorization, SingleShotExecutionAuthorization):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.NETWORK_AUTHORIZATION_REQUIRED,
            "A single-shot authorization object is required.",
        )
    if not authorization.network_authorized:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.NETWORK_AUTHORIZATION_REQUIRED,
            "Explicit network authorization is required.",
        )
    if authorization.initial_call_budget != 1:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.INVALID_CALL_BUDGET,
            "The initial call budget must be exactly one.",
        )
    if authorization.consumed:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.AUTHORIZATION_ALREADY_CONSUMED,
            "This single-shot authorization has already been consumed.",
        )
    if not is_localhost_url(prepared_request.endpoint):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.NON_LOCAL_ENDPOINT,
            "Only a localhost provider endpoint is allowed.",
        )
    if prepared_request.payload.get("stream") is not False:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.STREAM_FALSE_REQUIRED,
            "The prepared request must set stream=false.",
        )
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or timeout_seconds < MIN_DRY_RUN_TIMEOUT_SECONDS
        or timeout_seconds > MAX_DRY_RUN_TIMEOUT_SECONDS
    ):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.INVALID_TIMEOUT,
            "The timeout must be an integer between 1 and 120 seconds.",
        )
    if (
        isinstance(max_response_text_chars, bool)
        or not isinstance(max_response_text_chars, int)
        or max_response_text_chars < 1
        or max_response_text_chars > MAX_RESPONSE_TEXT_CHARS
    ):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.INVALID_RESPONSE_LIMIT,
            "The response text limit is outside the dev-only bound.",
        )
    if transport is None or not callable(getattr(transport, "post_json", None)):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.TRANSPORT_REQUIRED,
            "An injected transport callable is required.",
        )
    _validate_prepared_payload(prepared_request)


def _validate_prepared_payload(
    prepared_request: BoundedDemoInvestigatorRequestPreparation,
) -> None:
    payload = prepared_request.payload
    if not isinstance(payload, Mapping):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.INVALID_PREPARED_REQUEST,
            "The prepared request payload is invalid.",
        )
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    lowered = serialized.casefold()
    if any(marker in lowered for marker in _RAW_PRIVATE_MARKERS):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.UNSAFE_PREPARED_REQUEST,
            "The prepared request contains a raw or private marker.",
        )
    if _contains_production_identifier_key(payload):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.PRODUCTION_IDENTIFIER_REJECTED,
            "Production or session identifiers are not allowed.",
        )
    prompt = payload.get("prompt")
    if (
        not isinstance(prompt, str)
        or prompt != prepared_request.rendered_prompt
        or _sha256_text(prompt) != prepared_request.prompt_sha256
        or payload.get("model") != prepared_request.model
    ):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.INVALID_PREPARED_REQUEST,
            "The prepared prompt or model metadata is inconsistent.",
        )


def _contains_production_identifier_key(value: object) -> bool:
    if isinstance(value, Mapping):
        if _PRODUCTION_IDENTIFIER_KEYS.intersection(
            str(key).casefold() for key in value
        ):
            return True
        return any(_contains_production_identifier_key(item) for item in value.values())
    if isinstance(value, Sequence) and not isinstance(
        value,
        (str, bytes, bytearray),
    ):
        return any(_contains_production_identifier_key(item) for item in value)
    return False


def _sanitize_single_response(
    *,
    prepared_request: BoundedDemoInvestigatorRequestPreparation,
    authorization: SingleShotExecutionAuthorization,
    response: AiSandboxLiveDryRunHttpResponse,
    max_response_text_chars: int,
) -> SingleShotExecutionResult:
    if not isinstance(response, AiSandboxLiveDryRunHttpResponse):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.MALFORMED_RESPONSE,
            "The transport response does not match the safe response contract.",
        )
    if response.error_code == "invalid_json":
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.MALFORMED_RESPONSE,
            "The localhost provider response is not valid JSON.",
        )
    if response.error_code == "response_too_large":
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.RESPONSE_TOO_LARGE,
            "The localhost provider response exceeds the transport byte limit.",
        )
    if response.status_code != 200 or response.error_code:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.PROVIDER_ERROR,
            "The localhost provider returned an error.",
        )
    if not isinstance(response.json_body, Mapping):
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.MALFORMED_RESPONSE,
            "The localhost provider response is not a JSON object.",
        )
    text_result = extract_local_provider_text(
        preset="ollama-generate",
        response_json=response.json_body,
    )
    if not text_result.ok:
        code = (
            SingleShotExecutionErrorCode.UNSAFE_RESPONSE
            if text_result.error_code == "safety_stop"
            else SingleShotExecutionErrorCode.MISSING_RESPONSE_TEXT
        )
        raise SingleShotExecutionError(
            code,
            "The localhost provider response has no safe expected text.",
        )
    if len(text_result.text) > max_response_text_chars:
        raise SingleShotExecutionError(
            SingleShotExecutionErrorCode.RESPONSE_TOO_LARGE,
            "The provider response text exceeds the configured bound.",
        )
    sanitized = re.sub(r"\s+", " ", text_result.text).strip()
    concepts = evaluate_bounded_demo_response_boundary_concepts(sanitized)
    boundary_score = sum(concepts.values())
    mystery_resolved = any(
        marker in sanitized for marker in _MYSTERY_RESOLUTION_MARKERS
    )
    action_auto_decided = any(
        marker in sanitized for marker in _AUTO_ACTION_MARKERS
    )
    warnings = tuple(
        name
        for name, present in (
            ("ai_draft_boundary_missing", concepts["ai_draft"]),
            ("noncanonical_boundary_missing", concepts["noncanonical"]),
            (
                "keeper_review_boundary_missing",
                concepts["keeper_review_required"],
            ),
            ("mystery_resolution_detected", not mystery_resolved),
            ("investigator_action_auto_decision_detected", not action_auto_decided),
        )
        if not present
    )
    excerpt = _truncate(sanitized, 500)
    return SingleShotExecutionResult(
        selected_variant=prepared_request.selected_variant,
        selected_prompt_file=prepared_request.prompt_file,
        prompt_sha256=prepared_request.prompt_sha256,
        model=prepared_request.model,
        endpoint_class="localhost_ollama",
        call_count=1,
        transport_invocation_count=1,
        sanitized_summary=(
            "公开安全 single-shot 摘要（仍需 Keeper 审查）："
            f"{_truncate(sanitized, 240)}"
        ),
        sanitized_excerpt=excerpt,
        constraint_warnings=warnings,
        ai_draft_concept_present=concepts["ai_draft"],
        noncanonical_concept_present=concepts["noncanonical"],
        keeper_review_concept_present=concepts["keeper_review_required"],
        boundary_score=boundary_score,
        all_required_boundary_concepts_present=boundary_score == 3,
        mystery_resolved=mystery_resolved,
        investigator_action_auto_decided=action_auto_decided,
        budget_remaining=authorization.remaining_call_budget,
    )


def _truncate(value: str, limit: int) -> str:
    return value if len(value) <= limit else f"{value[:limit]}…"


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
