from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol
from urllib.parse import urlparse

from coc_runner.application.ai_provider_contracts import JsonObject, stable_fingerprint
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


MIN_DRY_RUN_TIMEOUT_SECONDS = 1
MAX_DRY_RUN_TIMEOUT_SECONDS = 120

_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
)
_DIRECT_OR_AUTONOMOUS_MARKERS = (
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "autonomous campaign",
    "production ai enabled",
    "auto approve enabled",
)
_TABLE_LOOP_MARKERS = (
    "table_loop",
    "table-loop",
    "table loop",
)
_SAFE_BOUNDARY_PHRASES = (
    "no_auto_approve",
    "no auto approve",
    "no-auto-approve",
    "no_table_loop",
    "no table-loop",
    "no table loop",
    "no-table-loop",
)


class AiSandboxLiveDryRunTransportTimeout(TimeoutError):
    pass


class AiSandboxLiveDryRunTransportError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class AiSandboxLiveDryRunClientViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxLiveDryRunClientViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxLiveDryRunClientViolationSeverity = (
        AiSandboxLiveDryRunClientViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxLiveDryRunClientValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxLiveDryRunClientViolation, ...]
    warnings: tuple[AiSandboxLiveDryRunClientViolation, ...] = ()
    policy_decision: str = "reject"

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxLiveDryRunHttpResponse:
    status_code: int
    json_body: Mapping[str, Any] | None = None
    text_body: str | None = None
    elapsed_ms: int | None = None
    error_code: str | None = None


class AiSandboxLiveDryRunTransport(Protocol):
    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        ...


@dataclass(frozen=True)
class AiSandboxLiveDryRunClientInput:
    session_id: str
    actor_id: str
    role: AiSandboxActorRole | str
    round_index: int
    base_url: str
    timeout_seconds: int
    allow_localhost_provider: bool
    dry_run_only: bool
    no_auto_approve: bool
    no_table_loop: bool
    visible_summary_ref: AiSandboxLiveVisibleSummaryRef | None
    visible_summary_payload: Mapping[str, Any] | None = None
    synthetic_memory_fingerprint: str | None = None

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        actor_id: str,
        role: AiSandboxActorRole | str,
        round_index: int,
        base_url: str,
        timeout_seconds: int,
        allow_localhost_provider: bool,
        dry_run_only: bool,
        no_auto_approve: bool,
        no_table_loop: bool,
        visible_summary_ref: AiSandboxLiveVisibleSummaryRef | None,
        visible_summary_payload: Mapping[str, Any] | None = None,
        synthetic_memory_fingerprint: str | None = None,
    ) -> "AiSandboxLiveDryRunClientInput":
        return cls(
            session_id=_normalize_text(session_id),
            actor_id=_normalize_text(actor_id),
            role=role,
            round_index=int(round_index),
            base_url=_normalize_text(base_url),
            timeout_seconds=int(timeout_seconds),
            allow_localhost_provider=bool(allow_localhost_provider),
            dry_run_only=bool(dry_run_only),
            no_auto_approve=bool(no_auto_approve),
            no_table_loop=bool(no_table_loop),
            visible_summary_ref=visible_summary_ref,
            visible_summary_payload=visible_summary_payload,
            synthetic_memory_fingerprint=_normalize_optional_text(
                synthetic_memory_fingerprint
            ),
        )


@dataclass(frozen=True)
class AiSandboxLiveDryRunClientResult:
    status: AiSandboxLiveDryRunStatus
    sanitized_result: Mapping[str, Any]
    validation: AiSandboxLiveDryRunClientValidationResult
    provider_error_code: str | None = None
    elapsed_ms: int | None = None
    proposal_fingerprint: str | None = None
    state_version: int | None = None
    context_fingerprint: str | None = None
    summary_fingerprint: str | None = None
    synthetic_memory_fingerprint: str | None = None
    log_metadata: Mapping[str, Any] | None = None

    def to_log_metadata(self) -> JsonObject:
        return {
            "status": self.status.value,
            "provider_error_code": self.provider_error_code,
            "elapsed_ms": self.elapsed_ms,
            "proposal_fingerprint": self.proposal_fingerprint,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "summary_fingerprint": self.summary_fingerprint,
            "synthetic_memory_fingerprint": self.synthetic_memory_fingerprint,
            "validation": self.validation.to_payload(),
            "metadata": dict(self.log_metadata or {}),
        }


class AiSandboxLiveDryRunClientPolicy:
    def validate_input(
        self,
        request: AiSandboxLiveDryRunClientInput,
    ) -> AiSandboxLiveDryRunClientValidationResult:
        errors: list[AiSandboxLiveDryRunClientViolation] = []
        role = _coerce_role_or_none(request.role)
        if not request.session_id:
            errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
        if not request.actor_id:
            errors.append(_error("missing_actor_id", "actor_id is required.", "actor_id"))
        if role is None:
            errors.append(_error("invalid_role", "role must be keeper or player.", "role"))
        if request.round_index < 1:
            errors.append(_error("invalid_round_index", "round_index must be at least 1.", "round_index"))
        if not _is_localhost_url(request.base_url):
            errors.append(
                _error(
                    "non_localhost_base_url",
                    "base_url must be an HTTP(S) localhost URL.",
                    "base_url",
                )
            )
        if not request.allow_localhost_provider:
            errors.append(
                _error(
                    "allow_localhost_provider_required",
                    "allow_localhost_provider must be true.",
                    "allow_localhost_provider",
                )
            )
        if not request.dry_run_only:
            errors.append(_error("dry_run_only_required", "dry_run_only must be true.", "dry_run_only"))
        if not request.no_auto_approve:
            errors.append(
                _error(
                    "no_auto_approve_required",
                    "no_auto_approve must be true.",
                    "no_auto_approve",
                )
            )
        if not request.no_table_loop:
            errors.append(_error("no_table_loop_required", "no_table_loop must be true.", "no_table_loop"))
        if (
            request.timeout_seconds < MIN_DRY_RUN_TIMEOUT_SECONDS
            or request.timeout_seconds > MAX_DRY_RUN_TIMEOUT_SECONDS
        ):
            errors.append(
                _error(
                    "invalid_timeout_seconds",
                    "timeout_seconds must be between 1 and 120.",
                    "timeout_seconds",
                )
            )
        errors.extend(_validate_visible_summary_ref(request.visible_summary_ref))

        synthetic_memory_fingerprint = _synthetic_memory_fingerprint(request)
        if not synthetic_memory_fingerprint:
            errors.append(
                _error(
                    "missing_synthetic_memory_fingerprint",
                    "synthetic_memory_fingerprint is required.",
                    "synthetic_memory_fingerprint",
                )
            )

        if request.visible_summary_payload is not None and role is not None:
            errors.extend(
                _scan_value_for_markers(
                    request.visible_summary_payload,
                    field="visible_summary_payload",
                )
            )

        if errors:
            return AiSandboxLiveDryRunClientValidationResult(
                is_valid=False,
                errors=tuple(errors),
                policy_decision="reject",
            )
        return AiSandboxLiveDryRunClientValidationResult(
            is_valid=True,
            errors=(),
            warnings=(
                AiSandboxLiveDryRunClientViolation(
                    code="injected_transport_only",
                    message=(
                        "Dry-run client adapter uses injected transport only and "
                        "does not manage model or shim processes."
                    ),
                    severity=AiSandboxLiveDryRunClientViolationSeverity.WARNING,
                ),
            ),
            policy_decision="allow_live_dry_run_client_input",
        )


class AiSandboxLiveDryRunClientAdapter:
    def __init__(
        self,
        transport: AiSandboxLiveDryRunTransport,
        *,
        policy: AiSandboxLiveDryRunClientPolicy | None = None,
    ) -> None:
        self._transport = transport
        self._policy = policy or AiSandboxLiveDryRunClientPolicy()

    def run_dry_run(
        self,
        request: AiSandboxLiveDryRunClientInput,
    ) -> AiSandboxLiveDryRunClientResult:
        validation = self._policy.validate_input(request)
        if not validation.is_valid:
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.VALIDATION_REJECTED,
                validation=validation,
                sanitized_result={},
                provider_error_code=validation.errors[0].code if validation.errors else None,
            )

        payload = build_dry_run_request_payload(request)
        request_scan = _scan_value_for_markers(payload, field="request_payload")
        if request_scan:
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.SAFETY_STOP,
                validation=_invalid("request_payload_unsafe", request_scan),
                sanitized_result={},
            )

        try:
            response = self._transport.post_json(
                request.base_url,
                payload,
                request.timeout_seconds,
            )
        except AiSandboxLiveDryRunTransportTimeout:
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.TIMEOUT,
                validation=validation,
                sanitized_result={},
                provider_error_code="transport_timeout",
            )
        except AiSandboxLiveDryRunTransportError as exc:
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.PROVIDER_ERROR,
                validation=validation,
                sanitized_result={},
                provider_error_code=exc.code,
            )
        except (OSError, TimeoutError):
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.PROVIDER_ERROR,
                validation=validation,
                sanitized_result={},
                provider_error_code="transport_error",
            )

        if response.status_code < 200 or response.status_code >= 300:
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.PROVIDER_ERROR,
                validation=validation,
                sanitized_result={},
                provider_error_code=response.error_code or f"http_status_{response.status_code}",
                elapsed_ms=response.elapsed_ms,
            )

        if response.json_body is None or not isinstance(response.json_body, Mapping):
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.VALIDATION_REJECTED,
                validation=validation,
                sanitized_result={},
                provider_error_code="invalid_json_response",
                elapsed_ms=response.elapsed_ms,
            )

        response_scan = _scan_value_for_markers(response.json_body, field="response_json")
        if response_scan:
            return _result(
                request=request,
                status=AiSandboxLiveDryRunStatus.SAFETY_STOP,
                validation=_invalid("response_payload_unsafe", response_scan),
                sanitized_result={},
                elapsed_ms=response.elapsed_ms,
            )

        sanitized = _sanitize_response(response.json_body)
        proposal_fingerprint = _proposal_fingerprint(sanitized)
        return _result(
            request=request,
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            validation=validation,
            sanitized_result=sanitized,
            elapsed_ms=response.elapsed_ms,
            proposal_fingerprint=proposal_fingerprint,
        )


def build_dry_run_request_payload(
    request: AiSandboxLiveDryRunClientInput,
) -> JsonObject:
    ref = request.visible_summary_ref
    if ref is None:
        return {}
    visible_summary = {
        "state_version": ref.state_version,
        "context_fingerprint": ref.context_fingerprint,
        "summary_fingerprint": ref.summary_fingerprint,
        "synthetic_memory_fingerprint": _synthetic_memory_fingerprint(request),
        "source_scope": _source_scope(request),
        "log_metadata": _safe_visible_summary_log_metadata(ref.log_metadata or {}),
    }
    return {
        "session_id": request.session_id,
        "role": _coerce_role(request.role).value,
        "actor_id": request.actor_id,
        "round_index": request.round_index,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "visible_summary": visible_summary,
        "synthetic_memory_fingerprint": _synthetic_memory_fingerprint(request),
        "request_metadata": {
            "adapter": "live_dry_run_client",
            "context_included": False,
            "provider_text_persisted": False,
            "model_text_persisted": False,
        },
    }


def _validate_visible_summary_ref(
    ref: AiSandboxLiveVisibleSummaryRef | None,
) -> tuple[AiSandboxLiveDryRunClientViolation, ...]:
    errors: list[AiSandboxLiveDryRunClientViolation] = []
    if ref is None:
        return (
            _error(
                "missing_visible_summary_ref",
                "visible_summary_ref is required.",
                "visible_summary_ref",
            ),
        )
    if ref.state_version < 0:
        errors.append(
            _error(
                "missing_state_version",
                "visible summary state_version is required.",
                "visible_summary_ref.state_version",
            )
        )
    if not ref.context_fingerprint:
        errors.append(
            _error(
                "missing_context_fingerprint",
                "visible summary context_fingerprint is required.",
                "visible_summary_ref.context_fingerprint",
            )
        )
    if not ref.summary_fingerprint:
        errors.append(
            _error(
                "missing_visible_summary_fingerprint",
                "visible summary summary_fingerprint is required.",
                "visible_summary_ref.summary_fingerprint",
            )
        )
    return tuple(errors)


def _source_scope(request: AiSandboxLiveDryRunClientInput) -> list[str]:
    payload_scope = (
        request.visible_summary_payload.get("source_scope")
        if isinstance(request.visible_summary_payload, Mapping)
        else None
    )
    if isinstance(payload_scope, Sequence) and not isinstance(payload_scope, (str, bytes)):
        return [
            str(item)
            for item in payload_scope
            if isinstance(item, str) and item.strip()
        ][:8]
    ref = request.visible_summary_ref
    if ref and ref.log_metadata and isinstance(ref.log_metadata.get("source_scope"), str):
        return [
            item.strip()
            for item in str(ref.log_metadata["source_scope"]).split(",")
            if item.strip()
        ][:8]
    return []


def _safe_visible_summary_log_metadata(metadata: Mapping[str, Any]) -> JsonObject:
    allowed = {
        "session_id",
        "actor_id",
        "role",
        "round_index",
        "state_version",
        "context_fingerprint",
        "summary_fingerprint",
        "synthetic_memory_fingerprint",
        "summary_length",
        "source_scope",
    }
    return {
        str(key): str(value)
        for key, value in metadata.items()
        if str(key) in allowed
    }


def _sanitize_response(payload: Mapping[str, Any]) -> JsonObject:
    return {
        str(key): value
        for key, value in payload.items()
        if str(key)
        not in {
            "raw_response_text",
            "text_body",
            "raw_transport_body",
        }
    }


def _proposal_fingerprint(payload: Mapping[str, Any]) -> str:
    proposal = _mapping(payload.get("proposal"))
    trace = _mapping(payload.get("trace"))
    for value in (
        payload.get("proposal_fingerprint"),
        proposal.get("fingerprint"),
        trace.get("proposal_fingerprint"),
    ):
        text = _normalize_text(value)
        if text:
            return text
    return stable_fingerprint(payload)


def _result(
    *,
    request: AiSandboxLiveDryRunClientInput,
    status: AiSandboxLiveDryRunStatus,
    validation: AiSandboxLiveDryRunClientValidationResult,
    sanitized_result: Mapping[str, Any],
    provider_error_code: str | None = None,
    elapsed_ms: int | None = None,
    proposal_fingerprint: str | None = None,
) -> AiSandboxLiveDryRunClientResult:
    ref = request.visible_summary_ref
    return AiSandboxLiveDryRunClientResult(
        status=status,
        sanitized_result=sanitized_result,
        validation=validation,
        provider_error_code=provider_error_code,
        elapsed_ms=elapsed_ms,
        proposal_fingerprint=proposal_fingerprint,
        state_version=ref.state_version if ref else None,
        context_fingerprint=ref.context_fingerprint if ref else None,
        summary_fingerprint=ref.summary_fingerprint if ref else None,
        synthetic_memory_fingerprint=_synthetic_memory_fingerprint(request),
        log_metadata={
            "transport": "injected",
            "no_retry": True,
            "transport_text_persisted": False,
        },
    )


def _scan_value_for_markers(
    value: Any,
    *,
    field: str,
) -> tuple[AiSandboxLiveDryRunClientViolation, ...]:
    for path, text in _iter_text(value, root=field):
        lowered = _strip_safe_boundary_phrases(text.casefold())
        if any(marker in lowered for marker in _RAW_OR_SECRET_MARKERS):
            return (
                _error(
                    "safety_marker_rejected",
                    "Dry-run client payload contains raw or secret markers.",
                    field,
                ),
            )
        if any(marker in lowered for marker in _DIRECT_OR_AUTONOMOUS_MARKERS):
            return (
                _error(
                    "direct_mutation_marker_rejected",
                    "Dry-run client payload contains direct mutation or autonomous markers.",
                    field,
                ),
            )
        if any(marker in lowered for marker in _TABLE_LOOP_MARKERS):
            return (
                _error(
                    "table_loop_marker_rejected",
                    "Dry-run client payload contains table-loop markers.",
                    field,
                ),
            )
    return ()


def _strip_safe_boundary_phrases(value: str) -> str:
    normalized = value
    for phrase in _SAFE_BOUNDARY_PHRASES:
        normalized = normalized.replace(phrase, "")
    return normalized


def _iter_text(value: Any, *, root: str) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    _collect_text(value, root=root, items=items)
    return tuple(items)


def _collect_text(value: Any, *, root: str, items: list[tuple[str, str]]) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            path = f"{root}.{key_text}"
            items.append((path, key_text))
            _collect_text(nested, root=path, items=items)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, nested in enumerate(value):
            _collect_text(nested, root=f"{root}.{index}", items=items)
        return
    if isinstance(value, str):
        items.append((root, value))


def _invalid(
    decision: str,
    errors: tuple[AiSandboxLiveDryRunClientViolation, ...],
) -> AiSandboxLiveDryRunClientValidationResult:
    return AiSandboxLiveDryRunClientValidationResult(
        is_valid=False,
        errors=errors,
        policy_decision=decision,
    )


def _is_localhost_url(value: str) -> bool:
    parsed = urlparse(value)
    host = (parsed.hostname or "").casefold()
    return parsed.scheme in {"http", "https"} and host in {
        "127.0.0.1",
        "localhost",
        "::1",
    }


def _synthetic_memory_fingerprint(request: AiSandboxLiveDryRunClientInput) -> str:
    if request.synthetic_memory_fingerprint:
        return request.synthetic_memory_fingerprint
    if request.visible_summary_ref is not None:
        return request.visible_summary_ref.synthetic_memory_fingerprint
    return ""


def _coerce_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    role = _coerce_role_or_none(value)
    if role is None:
        raise ValueError("role must be keeper or player")
    return role


def _coerce_role_or_none(value: Any) -> AiSandboxActorRole | None:
    if isinstance(value, AiSandboxActorRole):
        return value
    if isinstance(value, str):
        try:
            return AiSandboxActorRole(value)
        except ValueError:
            return None
    return None


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _normalize_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _normalize_optional_text(value: Any) -> str | None:
    text = _normalize_text(value)
    return text or None


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxLiveDryRunClientViolation:
    return AiSandboxLiveDryRunClientViolation(
        code=code,
        message=message,
        field=field,
    )
