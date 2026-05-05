from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Callable, Protocol
from urllib import error as urllib_error
from urllib import request as urllib_request
from urllib.parse import urlparse

from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import (
    KPDraftRequest,
    PlayerActionRequest,
    PlayerActionResponse,
    ViewerRole,
    VisibilityScope,
)


JsonObject = dict[str, Any]


class AiTableRole(StrEnum):
    KEEPER = "keeper"
    PLAYER = "player"


class AiTurnMode(StrEnum):
    DRY_RUN = "dry_run"
    ENQUEUE_REVIEW = "enqueue_review"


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


class AiAgentProviderKind(StrEnum):
    FAKE = "fake"
    PROVIDER = "provider"
    DISABLED_LLM = "disabled_llm"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class AiAgentDescriptor:
    provider_kind: AiAgentProviderKind
    role: AiTableRole
    source_name: str
    is_enabled: bool


class DisabledAiProviderError(ValueError):
    def __init__(
        self,
        *,
        code: str,
        message: str,
        requested_agent: str,
        provider_kind: AiAgentProviderKind,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.requested_agent = requested_agent
        self.provider_kind = provider_kind

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "requested_agent": self.requested_agent,
            "provider_kind": self.provider_kind.value,
        }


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


@dataclass(frozen=True)
class LocalAiProviderSettings:
    enabled: bool = False
    base_url: str | None = None
    provider_name: str = "local_mock"
    endpoint_path: str = "/generate"
    timeout_seconds: float | None = None
    allow_network: bool = False


class LocalProviderConfigurationError(ValueError):
    def __init__(self, *, code: str, message: str, field: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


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
    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiProviderRawResponse:
        ...


@dataclass(frozen=True)
class LocalHttpTurnRequest:
    url: str
    method: str
    headers: dict[str, str]
    body: JsonObject
    timeout_seconds: float | None
    envelope_fingerprint: str
    provider_name: str

    def to_payload(self) -> JsonObject:
        return {
            "url": self.url,
            "method": self.method,
            "headers": dict(self.headers),
            "body": self.body,
            "timeout_seconds": self.timeout_seconds,
            "envelope_fingerprint": self.envelope_fingerprint,
            "provider_name": self.provider_name,
        }


@dataclass(frozen=True)
class LocalHttpTurnResponse:
    status_code: int
    provider_name: str
    body_json: JsonObject | None = None
    body_text: str | None = None


class LocalHttpClient(Protocol):
    def post_json(self, request: LocalHttpTurnRequest) -> LocalHttpTurnResponse:
        ...


_LOCAL_HTTP_DEFAULT_TIMEOUT_SECONDS = 5.0
_LOCAL_HTTP_MAX_TIMEOUT_SECONDS = 15.0
_LOCAL_HTTP_MAX_RESPONSE_BYTES = 4000


class LocalhostHttpClient:
    """Explicit manual localhost-only client; never constructed by production routes."""

    def __init__(
        self,
        *,
        url_opener: Callable[..., Any] | None = None,
        default_timeout_seconds: float = _LOCAL_HTTP_DEFAULT_TIMEOUT_SECONDS,
        max_timeout_seconds: float = _LOCAL_HTTP_MAX_TIMEOUT_SECONDS,
        max_response_bytes: int = _LOCAL_HTTP_MAX_RESPONSE_BYTES,
    ) -> None:
        self._url_opener = url_opener or urllib_request.urlopen
        self._default_timeout_seconds = default_timeout_seconds
        self._max_timeout_seconds = max_timeout_seconds
        self._max_response_bytes = max_response_bytes

    def post_json(self, request: LocalHttpTurnRequest) -> LocalHttpTurnResponse:
        _validate_localhost_http_url(
            request.url,
            code="local_http_request_url_not_localhost",
            message="Local HTTP request URL must be an explicit localhost HTTP URL.",
            field="url",
        )
        if request.method.upper() != "POST":
            raise LocalProviderConfigurationError(
                code="local_http_method_not_supported",
                message="Local HTTP transport only supports POST requests.",
                field="method",
            )
        body_bytes = stable_json_dumps(request.body).encode("utf-8")
        timeout = self._bounded_timeout(request.timeout_seconds)
        http_request = urllib_request.Request(
            request.url,
            data=body_bytes,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            opened = self._url_opener(http_request, timeout=timeout)
        except urllib_error.HTTPError as exc:
            return LocalHttpTurnResponse(
                status_code=int(exc.code),
                provider_name=request.provider_name,
                body_text=None,
            )
        response = None
        try:
            response = opened.__enter__() if hasattr(opened, "__enter__") else opened
            status_code = int(
                getattr(response, "status", getattr(response, "code", 200))
            )
            raw_body = response.read(self._max_response_bytes + 1)
        finally:
            if hasattr(opened, "__exit__"):
                opened.__exit__(None, None, None)
            elif response is not None and hasattr(response, "close"):
                response.close()
        if len(raw_body) > self._max_response_bytes:
            provider_error = _provider_failure(
                AiProviderErrorCode.PROVIDER_OVERSIZED_OUTPUT,
                provider_name=request.provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="local_http_response",
                provider_error=provider_error,
            )
        return LocalHttpTurnResponse(
            status_code=status_code,
            provider_name=request.provider_name,
            body_text=raw_body.decode("utf-8", errors="replace"),
        )

    def _bounded_timeout(self, requested_timeout: float | None) -> float:
        timeout = (
            requested_timeout
            if requested_timeout is not None
            else self._default_timeout_seconds
        )
        if timeout <= 0:
            timeout = self._default_timeout_seconds
        return min(float(timeout), float(self._max_timeout_seconds))


class AiTurnProviderAdapter(Protocol):
    provider_name: str
    provider_family: str

    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiRawModelOutput:
        ...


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


class AiModelOutputAdapter:
    _MAX_RAW_TEXT_LENGTH = 4000
    _ALLOWED_RAW_FIELDS = frozenset(
        {"kind", "summary", "action", "rationale", "review_required"}
    )

    def to_turn_proposal(
        self,
        *,
        context: "AiTurnContext",
        raw_output: AiRawModelOutput,
    ) -> "AiTurnProposal":
        if raw_output.role != context.role:
            raise AiModelOutputAdapterError(
                code="model_output_role_mismatch",
                message="Raw model output role does not match the AI turn context.",
                field="role",
            )
        payload = self._decode_payload(raw_output)
        unknown_fields = sorted(set(payload) - self._ALLOWED_RAW_FIELDS)
        if unknown_fields:
            raise AiModelOutputAdapterError(
                code="unknown_model_output_field",
                message="Raw model output contains an unsupported top-level field.",
                field="raw_output",
            )
        for field in ("kind", "summary", "action", "rationale", "review_required"):
            if field not in payload:
                raise AiModelOutputAdapterError(
                    code="missing_model_output_field",
                    message="Raw model output is missing a required field.",
                    field=field,
                )
        if not isinstance(payload["action"], dict):
            raise AiModelOutputAdapterError(
                code="invalid_model_output_action",
                message="Raw model output action must be an object.",
                field="action",
            )
        review_required = payload["review_required"]
        structured_action_payload = dict(payload["action"])
        structured_action_payload["source"] = _raw_output_source(raw_output)
        structured_action_payload["supervision"] = (
            "review_required" if review_required is True else str(review_required)
        )
        return AiTurnProposal.build(
            role=context.role,
            actor_id=context.actor_id if context.role == AiTableRole.PLAYER else None,
            proposal_kind=payload["kind"],
            summary=payload["summary"],
            action_text=payload["summary"],
            structured_action_payload=structured_action_payload,
            rationale_summary=payload["rationale"],
        )

    @staticmethod
    def _decode_payload(raw_output: AiRawModelOutput) -> JsonObject:
        if raw_output.raw_json is not None:
            if not isinstance(raw_output.raw_json, dict):
                raise AiModelOutputAdapterError(
                    code="invalid_model_output_json",
                    message="Raw model JSON output must be an object.",
                    field="raw_json",
                )
            return raw_output.raw_json
        if raw_output.raw_text is None:
            raise AiModelOutputAdapterError(
                code="missing_model_output",
                message="Raw model output must include raw_json or raw_text.",
                field="raw_output",
            )
        if len(raw_output.raw_text) > AiModelOutputAdapter._MAX_RAW_TEXT_LENGTH:
            raise AiModelOutputAdapterError(
                code="model_output_too_large",
                message="Raw model text output exceeds the maximum allowed size.",
                field="raw_text",
            )
        try:
            decoded = json.loads(raw_output.raw_text)
        except json.JSONDecodeError as exc:
            raise AiModelOutputAdapterError(
                code="invalid_model_output_json",
                message="Raw model text output is not valid JSON.",
                field="raw_text",
            ) from exc
        if not isinstance(decoded, dict):
            raise AiModelOutputAdapterError(
                code="invalid_model_output_json",
                message="Raw model text output must decode to an object.",
                field="raw_text",
            )
        return decoded


def _raw_output_source(raw_output: AiRawModelOutput) -> str:
    if raw_output.source_marker == "scripted":
        return "scripted_model_harness"
    return raw_output.source_marker


class OpenAiLikeTurnAdapter:
    def __init__(
        self,
        transport: AiProviderTransport,
        *,
        provider_name: str = "openai_like_mock",
        provider_family: str = "openai_like",
    ) -> None:
        self._transport = transport
        self.provider_name = provider_name
        self.provider_family = provider_family

    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiRawModelOutput:
        try:
            response = self._transport.complete_turn(envelope)
        except AiModelOutputAdapterError:
            raise
        except Exception as exc:
            provider_error = _provider_failure_from_exception(
                exc,
                provider_name=self.provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_transport",
                provider_error=provider_error,
            ) from exc
        provider_name = (
            response.provider_name
            if isinstance(response.provider_name, str) and response.provider_name.strip()
            else self.provider_name
        )
        if response.raw_json is None and (
            response.raw_text is None or not response.raw_text.strip()
        ):
            provider_error = _provider_failure(
                AiProviderErrorCode.PROVIDER_EMPTY_OUTPUT,
                provider_name=provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_output",
                provider_error=provider_error,
            )
        if _provider_response_is_refusal(response):
            provider_error = _provider_failure(
                AiProviderErrorCode.PROVIDER_REFUSED,
                provider_name=provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_output",
                provider_error=provider_error,
            )
        return AiRawModelOutput(
            provider_name=provider_name,
            role=response.role or envelope.role,
            source_marker=self.provider_name,
            raw_json=response.raw_json,
            raw_text=response.raw_text,
        )


class LocalProviderTurnAdapter(OpenAiLikeTurnAdapter):
    def __init__(
        self,
        transport: AiProviderTransport,
        *,
        settings: LocalAiProviderSettings | None = None,
        provider_name: str | None = None,
        provider_family: str = "local_provider",
    ) -> None:
        self.settings = settings or LocalAiProviderSettings()
        selected_provider_name = provider_name or self.settings.provider_name
        if not selected_provider_name.strip():
            selected_provider_name = "local_mock"
        super().__init__(
            transport,
            provider_name=selected_provider_name,
            provider_family=provider_family,
        )


class LocalHttpProviderTransport:
    def __init__(
        self,
        client: LocalHttpClient,
        *,
        settings: LocalAiProviderSettings,
    ) -> None:
        self._client = client
        self._settings = settings
        validate_local_provider_base_url(settings)

    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiProviderRawResponse:
        request = build_local_http_turn_request(envelope=envelope, settings=self._settings)
        try:
            response = self._client.post_json(request)
        except AiModelOutputAdapterError:
            raise
        except Exception as exc:
            provider_error = _provider_failure_from_exception(
                exc,
                provider_name=self._settings.provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="local_http_transport",
                provider_error=provider_error,
            ) from exc
        provider_name = (
            response.provider_name
            if isinstance(response.provider_name, str) and response.provider_name.strip()
            else self._settings.provider_name
        )
        if response.status_code < 200 or response.status_code >= 300:
            code = (
                AiProviderErrorCode.PROVIDER_REFUSED
                if 400 <= response.status_code < 500
                else AiProviderErrorCode.PROVIDER_TRANSPORT_ERROR
            )
            provider_error = _provider_failure(code, provider_name=provider_name)
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="local_http_status",
                provider_error=provider_error,
            )
        return AiProviderRawResponse(
            provider_name=provider_name,
            raw_json=response.body_json,
            raw_text=response.body_text,
            role=envelope.role,
        )


class ScriptedAiModelHarness:
    def __init__(self, outputs: list[AiRawModelOutput]) -> None:
        self._outputs = list(outputs)
        self.requests: list[AiModelTurnRequest] = []

    def generate(self, request: AiModelTurnRequest) -> AiRawModelOutput:
        self.requests.append(request)
        if not self._outputs:
            raise AiModelOutputAdapterError(
                code="scripted_model_output_missing",
                message="Scripted model harness has no output configured.",
                field="scripted_outputs",
            )
        return self._outputs.pop(0)


class ScriptedAiModelAgent:
    def __init__(
        self,
        harness: ScriptedAiModelHarness,
        *,
        output_adapter: AiModelOutputAdapter | None = None,
    ) -> None:
        self._harness = harness
        self._output_adapter = output_adapter or AiModelOutputAdapter()

    def propose_next_action(self, context: "AiTurnContext") -> "AiTurnProposal":
        request = AiModelTurnRequest.from_context(context)
        raw_output = self._harness.generate(request)
        return self._output_adapter.to_turn_proposal(
            context=context,
            raw_output=raw_output,
        )


class ProviderModelAgent:
    def __init__(
        self,
        provider_adapter: AiTurnProviderAdapter,
        *,
        output_adapter: AiModelOutputAdapter | None = None,
        envelope_builder: AiProviderRequestEnvelopeBuilder | None = None,
    ) -> None:
        self._provider_adapter = provider_adapter
        self._output_adapter = output_adapter or AiModelOutputAdapter()
        self._envelope_builder = envelope_builder or AiProviderRequestEnvelopeBuilder()

    @property
    def provider_name(self) -> str:
        return self._provider_adapter.provider_name

    def propose_next_action(self, context: "AiTurnContext") -> "AiTurnProposal":
        request = AiModelTurnRequest.from_context(context)
        envelope = self._envelope_builder.build(
            context=context,
            request=request,
            provider_family=self._provider_adapter.provider_family,
        )
        raw_output = self._provider_adapter.complete_turn(envelope)
        return self._output_adapter.to_turn_proposal(
            context=context,
            raw_output=raw_output,
        )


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


def validate_local_provider_base_url(settings: LocalAiProviderSettings) -> str | None:
    if not settings.enabled:
        return None
    base_url = (settings.base_url or "").strip()
    if not base_url:
        raise LocalProviderConfigurationError(
            code="local_provider_base_url_required",
            message="Local provider base_url is required when local provider is enabled.",
            field="base_url",
        )
    _validate_localhost_http_url(
        base_url,
        code="local_provider_url_not_localhost",
        message="Local provider base_url must be an explicit localhost HTTP URL.",
        field="base_url",
    )
    return base_url.rstrip("/")


def _validate_localhost_http_url(
    url: str,
    *,
    code: str,
    message: str,
    field: str,
) -> None:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "http" or host not in {"localhost", "127.0.0.1", "::1"}:
        raise LocalProviderConfigurationError(
            code=code,
            message=message,
            field=field,
        )


def build_local_http_turn_request(
    *,
    envelope: AiProviderRequestEnvelope,
    settings: LocalAiProviderSettings,
) -> LocalHttpTurnRequest:
    base_url = validate_local_provider_base_url(settings)
    if base_url is None:
        raise LocalProviderConfigurationError(
            code="local_provider_disabled",
            message="Local HTTP turn requests require explicitly enabled local settings.",
            field="enabled",
        )
    endpoint_path = (settings.endpoint_path or "/generate").strip() or "/generate"
    if not endpoint_path.startswith("/"):
        endpoint_path = f"/{endpoint_path}"
    body: JsonObject = {
        "schema_version": "local_http_turn_request.v1",
        "provider_family": envelope.provider_family,
        "source": envelope.source,
        "role": envelope.role.value,
        "actor_id": envelope.actor_id,
        "state_version": envelope.state_version,
        "context_fingerprint": envelope.context_fingerprint,
        "expected_output_schema_version": envelope.expected_output_schema_version,
        "allowed_proposal_kinds": list(envelope.allowed_proposal_kinds),
        "sanitized_context": envelope.sanitized_context,
        "safety_rules": list(envelope.safety_rules),
        "envelope_fingerprint": envelope.envelope_fingerprint,
    }
    return LocalHttpTurnRequest(
        url=f"{base_url}{endpoint_path}",
        method="POST",
        headers={"content-type": "application/json"},
        body=body,
        timeout_seconds=settings.timeout_seconds,
        envelope_fingerprint=envelope.envelope_fingerprint,
        provider_name=settings.provider_name,
    )


def create_manual_local_provider_agent(
    *,
    settings: LocalAiProviderSettings,
    http_client: LocalHttpClient,
) -> ProviderModelAgent:
    validate_local_provider_base_url(settings)
    if not settings.enabled:
        raise LocalProviderConfigurationError(
            code="local_provider_disabled",
            message="Manual local provider agents require explicitly enabled settings.",
            field="enabled",
        )
    if not settings.allow_network:
        raise LocalProviderConfigurationError(
            code="local_provider_network_opt_in_required",
            message="Manual localhost provider agents require explicit network opt-in.",
            field="allow_network",
        )
    return ProviderModelAgent(
        LocalProviderTurnAdapter(
            LocalHttpProviderTransport(http_client, settings=settings),
            settings=settings,
            provider_family="local_http",
        )
    )


def describe_local_provider_status(
    settings: LocalAiProviderSettings,
    *,
    live_client_configured: bool = False,
) -> JsonObject:
    base_url_present = bool((settings.base_url or "").strip())
    base_url_localhost_valid = False
    validation_code: str | None = None
    try:
        base_url_localhost_valid = validate_local_provider_base_url(settings) is not None
    except LocalProviderConfigurationError as exc:
        validation_code = exc.code
    return {
        "enabled": settings.enabled,
        "base_url_present": base_url_present,
        "base_url_localhost_valid": base_url_localhost_valid,
        "live_client_configured": bool(live_client_configured),
        "allow_network": settings.allow_network,
        "production_http_exposed": False,
        "validation_code": validation_code,
    }


@dataclass(frozen=True)
class AiTurnContext:
    session_id: str
    state_version: int
    role: AiTableRole
    actor_id: str | None
    role_scoped_projection_payload: JsonObject
    keeper_operator_turn_snapshot: JsonObject | None
    recent_visible_timeline: list[JsonObject]
    pending_review_summary: JsonObject | None
    context_payload: JsonObject
    fingerprint: str

    def to_payload(self) -> JsonObject:
        payload: JsonObject = {
            "identity": {
                "session_id": self.session_id,
                "state_version": self.state_version,
                "role": self.role.value,
                "actor_id": self.actor_id,
            },
            "role_scoped_projection_payload": self.role_scoped_projection_payload,
            "recent_visible_timeline": self.recent_visible_timeline,
            "context_payload": self.context_payload,
            "fingerprint": self.fingerprint,
        }
        if self.role == AiTableRole.KEEPER and self.keeper_operator_turn_snapshot is not None:
            payload["keeper_operator_turn_snapshot"] = self.keeper_operator_turn_snapshot
        if self.pending_review_summary is not None:
            payload["pending_review_summary"] = self.pending_review_summary
        return payload

    def to_stable_json(self) -> str:
        return stable_json_dumps(self.to_payload())


@dataclass(frozen=True)
class AiTurnProposal:
    role: AiTableRole
    actor_id: str | None
    proposal_kind: str
    summary: str
    action_text: str
    structured_action_payload: JsonObject
    rationale_summary: str
    fingerprint: str

    @classmethod
    def build(
        cls,
        *,
        role: AiTableRole,
        actor_id: str | None,
        proposal_kind: str,
        summary: str,
        action_text: str,
        structured_action_payload: JsonObject,
        rationale_summary: str,
    ) -> "AiTurnProposal":
        fingerprint_payload = {
            "role": role.value,
            "actor_id": actor_id,
            "proposal_kind": proposal_kind,
            "summary": summary,
            "action_text": action_text,
            "structured_action_payload": structured_action_payload,
            "rationale_summary": rationale_summary,
        }
        return cls(
            role=role,
            actor_id=actor_id,
            proposal_kind=proposal_kind,
            summary=summary,
            action_text=action_text,
            structured_action_payload=structured_action_payload,
            rationale_summary=rationale_summary,
            fingerprint=stable_fingerprint(fingerprint_payload),
        )

    def to_payload(self) -> JsonObject:
        return {
            "role": self.role.value,
            "actor_id": self.actor_id,
            "proposal_kind": self.proposal_kind,
            "summary": self.summary,
            "action_text": self.action_text,
            "structured_action_payload": self.structured_action_payload,
            "rationale_summary": self.rationale_summary,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class AiProposalPolicyViolation:
    code: str
    message: str
    field: str | None = None

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
        }


@dataclass(frozen=True)
class AiProposalValidationResult:
    is_valid: bool
    errors: list[AiProposalPolicyViolation]
    normalized_proposal: AiTurnProposal | None
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "policy_decision": self.policy_decision,
        }


class AiTurnAgent(Protocol):
    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        ...


@dataclass(frozen=True)
class AiTurnStepResult:
    context_metadata: JsonObject
    proposal: AiTurnProposal
    draft_action_id: str | None
    state_version_before: int
    state_version_after: int
    canonical_state_mutated: bool
    projection_rebuilt: bool
    validation: AiProposalValidationResult
    trace: "AiTurnLifecycleTrace"
    provider_error: AiProviderFailure | None = None

    def to_payload(self) -> JsonObject:
        return {
            "context_metadata": self.context_metadata,
            "proposal": self.proposal.to_payload(),
            "draft_action_id": self.draft_action_id,
            "state_version_before": self.state_version_before,
            "state_version_after": self.state_version_after,
            "canonical_state_mutated": self.canonical_state_mutated,
            "projection_rebuilt": self.projection_rebuilt,
            "validation": self.validation.to_payload(),
            "trace": self.trace.to_payload(),
            "provider_error": (
                self.provider_error.to_payload()
                if self.provider_error is not None
                else None
            ),
        }


@dataclass(frozen=True)
class AiTurnLifecycleTrace:
    session_id: str
    role: AiTableRole
    actor_id: str | None
    mode: AiTurnMode
    agent_source: str
    state_version_before: int
    context_fingerprint: str
    proposal_fingerprint: str | None
    validation_is_valid: bool
    validation_error_codes: list[str]
    draft_id: str | None
    review_item_id: str | None
    state_version_after: int
    canonical_state_mutated: bool
    requires_human_approval: bool
    authoritative_execution_invoked: bool
    result_status: str
    expected_state_version: int | None = None
    current_state_version: int | None = None
    stale_context: bool = False
    version_consistency: str = "unknown"
    rejection_reason: str | None = None
    provider_error: AiProviderFailure | None = None

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "role": self.role.value,
            "actor_id": self.actor_id,
            "mode": self.mode.value,
            "agent_source": self.agent_source,
            "state_version_before": self.state_version_before,
            "context_fingerprint": self.context_fingerprint,
            "proposal_fingerprint": self.proposal_fingerprint,
            "validation_is_valid": self.validation_is_valid,
            "validation_error_codes": list(self.validation_error_codes),
            "draft_id": self.draft_id,
            "review_item_id": self.review_item_id,
            "state_version_after": self.state_version_after,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_approval": self.requires_human_approval,
            "authoritative_execution_invoked": self.authoritative_execution_invoked,
            "result_status": self.result_status,
            "expected_state_version": self.expected_state_version,
            "current_state_version": self.current_state_version,
            "stale_context": self.stale_context,
            "version_consistency": self.version_consistency,
            "rejection_reason": self.rejection_reason,
            "provider_error": (
                self.provider_error.to_payload()
                if self.provider_error is not None
                else None
            ),
        }


class AiProposalValidator:
    _MAX_SUMMARY_LENGTH = 500
    _MAX_ACTION_TEXT_LENGTH = 1000
    _MAX_RATIONALE_LENGTH = 500
    _KEEPER_ALLOWED_KINDS = frozenset(
        {
            "keeper_supervised_turn_hint",
            "keeper_observe",
            "keeper_noop",
            "observe",
            "noop",
        }
    )
    _PLAYER_ALLOWED_KINDS = frozenset(
        {
            "player_supervised_intent",
            "player_action_draft",
            "player_observe",
            "observe",
            "noop",
        }
    )
    _KEEPER_ALLOWED_PAYLOAD_FIELDS = frozenset(
        {"type", "source", "suggested_action", "supervision"}
    )
    _PLAYER_ALLOWED_PAYLOAD_FIELDS = frozenset(
        {"type", "source", "intent", "supervision"}
    )
    _ALLOWED_PAYLOAD_SOURCES = frozenset(
        {
            "deterministic_fake_agent",
            "local_mock",
            "openai_like_mock",
            "scripted_model_harness",
        }
    )
    _DIRECT_EXECUTION_MARKERS = (
        "approve_immediately",
        "approve immediately",
        "execute_directly",
        "execute directly",
        "authoritative_apply",
        "authoritative execution",
        "authoritative_execution",
        "mutate_state",
        "review_draft_action",
        "direct_authority",
    )
    _PLAYER_FORBIDDEN_MARKERS = (
        "keeper_operator_turn_snapshot",
        "source_index",
        "relation",
        "typed_relation_group",
        "coverage",
        "typed_coverage_group",
        "owner_coverage",
        "secret_state_refs",
        "private_notes",
        "ai_player_secret_marker",
        "hidden_marker",
        "role_scoped_projection_payload",
        "context_payload",
        "pending_review_summary",
    )

    def validate(
        self,
        *,
        context: AiTurnContext,
        proposal: AiTurnProposal,
        mode: AiTurnMode,
    ) -> AiProposalValidationResult:
        errors: list[AiProposalPolicyViolation] = []
        self._validate_role_alignment(context=context, proposal=proposal, errors=errors)
        self._validate_mode(mode=mode, errors=errors)
        self._validate_text_field(
            value=proposal.proposal_kind,
            field="proposal_kind",
            limit=120,
            errors=errors,
        )
        self._validate_text_field(
            value=proposal.summary,
            field="summary",
            limit=self._MAX_SUMMARY_LENGTH,
            errors=errors,
        )
        self._validate_text_field(
            value=proposal.action_text,
            field="action_text",
            limit=self._MAX_ACTION_TEXT_LENGTH,
            errors=errors,
        )
        self._validate_text_field(
            value=proposal.rationale_summary,
            field="rationale_summary",
            limit=self._MAX_RATIONALE_LENGTH,
            errors=errors,
        )
        self._validate_kind(context=context, proposal=proposal, errors=errors)
        self._validate_payload(context=context, proposal=proposal, errors=errors)
        self._validate_no_direct_execution(proposal=proposal, errors=errors)
        if context.role == AiTableRole.PLAYER:
            self._validate_player_boundary(proposal=proposal, errors=errors)

        if errors:
            return AiProposalValidationResult(
                is_valid=False,
                errors=errors,
                normalized_proposal=None,
                policy_decision="reject",
            )
        normalized_proposal = AiTurnProposal.build(
            role=proposal.role,
            actor_id=proposal.actor_id,
            proposal_kind=proposal.proposal_kind.strip(),
            summary=proposal.summary.strip(),
            action_text=proposal.action_text.strip(),
            structured_action_payload=dict(proposal.structured_action_payload),
            rationale_summary=proposal.rationale_summary.strip(),
        )
        return AiProposalValidationResult(
            is_valid=True,
            errors=[],
            normalized_proposal=normalized_proposal,
            policy_decision="allow_review_queue" if mode == AiTurnMode.ENQUEUE_REVIEW else "allow_dry_run",
        )

    @staticmethod
    def _validate_role_alignment(
        *,
        context: AiTurnContext,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        if proposal.role != context.role:
            errors.append(
                AiProposalPolicyViolation(
                    code="role_mismatch",
                    message="Proposal role does not match AI turn context role.",
                    field="role",
                )
            )
        if context.role == AiTableRole.PLAYER:
            if context.actor_id is None or proposal.actor_id != context.actor_id:
                errors.append(
                    AiProposalPolicyViolation(
                        code="actor_mismatch",
                        message="Player proposal must be bound to the context actor.",
                        field="actor_id",
                    )
                )
        elif proposal.actor_id is not None:
            errors.append(
                AiProposalPolicyViolation(
                    code="keeper_actor_not_allowed",
                    message="Keeper proposals must not impersonate a player actor.",
                    field="actor_id",
                )
            )

    @staticmethod
    def _validate_mode(
        *,
        mode: AiTurnMode,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        if mode not in {AiTurnMode.DRY_RUN, AiTurnMode.ENQUEUE_REVIEW}:
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_mode",
                    message="AI proposal mode must be dry_run or enqueue_review.",
                    field="mode",
                )
            )

    @staticmethod
    def _validate_text_field(
        *,
        value: Any,
        field: str,
        limit: int,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        if not isinstance(value, str) or not value.strip():
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_text_field",
                    message=f"{field} must be a non-empty string.",
                    field=field,
                )
            )
            return
        if len(value) > limit:
            errors.append(
                AiProposalPolicyViolation(
                    code="text_field_too_long",
                    message=f"{field} exceeds the maximum length.",
                    field=field,
                )
            )

    def _validate_kind(
        self,
        *,
        context: AiTurnContext,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        allowed_kinds = (
            self._KEEPER_ALLOWED_KINDS
            if context.role == AiTableRole.KEEPER
            else self._PLAYER_ALLOWED_KINDS
        )
        if not isinstance(proposal.proposal_kind, str) or proposal.proposal_kind not in allowed_kinds:
            errors.append(
                AiProposalPolicyViolation(
                    code="proposal_kind_not_allowed",
                    message="Proposal kind is not allowed for this AI role.",
                    field="proposal_kind",
                )
            )

    def _validate_payload(
        self,
        *,
        context: AiTurnContext,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        payload = proposal.structured_action_payload
        if not isinstance(payload, dict):
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_structured_payload",
                    message="structured_action_payload must be an object.",
                    field="structured_action_payload",
                )
            )
            return
        allowed_fields = (
            self._KEEPER_ALLOWED_PAYLOAD_FIELDS
            if context.role == AiTableRole.KEEPER
            else self._PLAYER_ALLOWED_PAYLOAD_FIELDS
        )
        unknown_fields = sorted(set(payload) - allowed_fields)
        if unknown_fields:
            errors.append(
                AiProposalPolicyViolation(
                    code="unknown_structured_payload_field",
                    message="structured_action_payload contains fields not allowed by policy.",
                    field="structured_action_payload",
                )
            )
        payload_type = payload.get("type")
        if not isinstance(payload_type, str) or not payload_type.strip():
            errors.append(
                AiProposalPolicyViolation(
                    code="missing_structured_payload_type",
                    message="structured_action_payload.type is required.",
                    field="structured_action_payload.type",
                )
            )
        source = payload.get("source")
        if source not in self._ALLOWED_PAYLOAD_SOURCES:
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_structured_payload_source",
                    message=(
                        "Only deterministic fake, scripted harness, or explicitly injected "
                        "provider-shaped mock proposals are allowed in this phase."
                    ),
                    field="structured_action_payload.source",
                )
            )
        if payload.get("supervision") != "review_required":
            errors.append(
                AiProposalPolicyViolation(
                    code="review_required_missing",
                    message="AI proposals must be explicitly marked review_required.",
                    field="structured_action_payload.supervision",
                )
            )

    def _validate_no_direct_execution(
        self,
        *,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        searchable = stable_json_dumps(
            {
                "proposal_kind": proposal.proposal_kind,
                "summary": proposal.summary,
                "action_text": proposal.action_text,
                "structured_action_payload": proposal.structured_action_payload,
                "rationale_summary": proposal.rationale_summary,
            }
        ).lower()
        if any(marker in searchable for marker in self._DIRECT_EXECUTION_MARKERS):
            errors.append(
                AiProposalPolicyViolation(
                    code="direct_authoritative_execution_requested",
                    message="AI proposals cannot request direct authoritative execution.",
                    field="structured_action_payload",
                )
            )

    def _validate_player_boundary(
        self,
        *,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        searchable = stable_json_dumps(
            {
                "summary": proposal.summary,
                "action_text": proposal.action_text,
                "structured_action_payload": proposal.structured_action_payload,
                "rationale_summary": proposal.rationale_summary,
            }
        ).lower()
        for marker in self._PLAYER_FORBIDDEN_MARKERS:
            if marker in searchable:
                errors.append(
                    AiProposalPolicyViolation(
                        code="player_secret_boundary_violation",
                        message="Player proposal contains a keeper-only or secret-looking field.",
                        field="structured_action_payload",
                    )
                )
                return


class AiTurnContextBuilder:
    def __init__(self, session_service: SessionService) -> None:
        self._session_service = session_service

    def build_context(
        self,
        session_id: str,
        *,
        role: AiTableRole,
        actor_id: str | None = None,
    ) -> AiTurnContext:
        if role == AiTableRole.KEEPER:
            view = self._session_service.get_session_view(
                session_id,
                viewer_id=None,
                viewer_role=ViewerRole.KEEPER,
            )
            view_payload = view.model_dump(mode="json")
            return self._build_keeper_context(view_payload=view_payload)

        if actor_id is None:
            raise ValueError("actor_id is required for player AI context")
        view = self._session_service.get_session_view(
            session_id,
            viewer_id=actor_id,
            viewer_role=ViewerRole.INVESTIGATOR,
        )
        view_payload = view.model_dump(mode="json")
        return self._build_player_context(view_payload=view_payload)

    def _build_keeper_context(self, *, view_payload: JsonObject) -> AiTurnContext:
        canonical_projection = view_payload.get("canonical_projection") or {}
        keeper_snapshot = canonical_projection.get("keeper_operator_turn_snapshot")
        recent_visible_timeline = _recent_visible_timeline(view_payload)
        pending_review_summary = _pending_review_summary(view_payload)
        role_scoped_projection_payload: JsonObject = {
            "session_id": view_payload.get("session_id"),
            "viewer_role": view_payload.get("viewer_role"),
            "state_version": view_payload.get("state_version"),
            "current_scene": _scene_payload(view_payload),
            "participants": _participant_summaries(view_payload),
            "visible_draft_actions": _draft_summaries(view_payload),
            "keeper_workflow": _keeper_workflow_summary(view_payload),
            "canonical_projection_digest": _keeper_projection_digest(canonical_projection),
        }
        context_payload: JsonObject = {
            "identity": {
                "session_id": view_payload.get("session_id"),
                "state_version": view_payload.get("state_version"),
                "role": AiTableRole.KEEPER.value,
                "actor_id": None,
            },
            "current_scene": role_scoped_projection_payload["current_scene"],
            "participants": role_scoped_projection_payload["participants"],
            "recent_visible_timeline": recent_visible_timeline,
            "pending_review_summary": pending_review_summary,
            "operator_snapshot_digest": _keeper_snapshot_digest(keeper_snapshot),
        }
        fingerprint = stable_fingerprint(
            {
                "role": AiTableRole.KEEPER.value,
                "role_scoped_projection_payload": role_scoped_projection_payload,
                "keeper_operator_turn_snapshot": keeper_snapshot,
                "recent_visible_timeline": recent_visible_timeline,
                "pending_review_summary": pending_review_summary,
                "context_payload": context_payload,
            }
        )
        return AiTurnContext(
            session_id=str(view_payload["session_id"]),
            state_version=int(view_payload["state_version"]),
            role=AiTableRole.KEEPER,
            actor_id=None,
            role_scoped_projection_payload=role_scoped_projection_payload,
            keeper_operator_turn_snapshot=keeper_snapshot if isinstance(keeper_snapshot, dict) else None,
            recent_visible_timeline=recent_visible_timeline,
            pending_review_summary=pending_review_summary,
            context_payload=context_payload,
            fingerprint=fingerprint,
        )

    def _build_player_context(self, *, view_payload: JsonObject) -> AiTurnContext:
        actor_id = view_payload.get("viewer_id")
        recent_visible_timeline = _recent_visible_timeline(view_payload)
        role_scoped_projection_payload: JsonObject = {
            "session_id": view_payload.get("session_id"),
            "viewer_id": actor_id,
            "viewer_role": view_payload.get("viewer_role"),
            "state_version": view_payload.get("state_version"),
            "current_scene": _scene_payload(view_payload),
            "participants": _participant_summaries(view_payload),
            "own_character_state": _player_character_state(view_payload),
            "visible_events": recent_visible_timeline,
            "visible_draft_actions": _draft_summaries(view_payload),
        }
        context_payload: JsonObject = {
            "identity": {
                "session_id": view_payload.get("session_id"),
                "state_version": view_payload.get("state_version"),
                "role": AiTableRole.PLAYER.value,
                "actor_id": actor_id,
            },
            "current_scene": role_scoped_projection_payload["current_scene"],
            "own_character_state": role_scoped_projection_payload["own_character_state"],
            "recent_visible_timeline": recent_visible_timeline,
        }
        fingerprint = stable_fingerprint(
            {
                "role": AiTableRole.PLAYER.value,
                "role_scoped_projection_payload": role_scoped_projection_payload,
                "recent_visible_timeline": recent_visible_timeline,
                "context_payload": context_payload,
            }
        )
        return AiTurnContext(
            session_id=str(view_payload["session_id"]),
            state_version=int(view_payload["state_version"]),
            role=AiTableRole.PLAYER,
            actor_id=str(actor_id) if actor_id is not None else None,
            role_scoped_projection_payload=role_scoped_projection_payload,
            keeper_operator_turn_snapshot=None,
            recent_visible_timeline=recent_visible_timeline,
            pending_review_summary=None,
            context_payload=context_payload,
            fingerprint=fingerprint,
        )


class DeterministicFakeKeeperAgent:
    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        snapshot = context.keeper_operator_turn_snapshot or {}
        suggested_actions = snapshot.get("suggested_operator_next_actions") or []
        suggested_action = (
            str(suggested_actions[0])
            if suggested_actions
            else "no_immediate_action"
        )
        summary = f"Deterministic fake Keeper proposal: {suggested_action}"
        return AiTurnProposal.build(
            role=AiTableRole.KEEPER,
            actor_id=context.actor_id,
            proposal_kind="keeper_supervised_turn_hint",
            summary=summary,
            action_text=f"AI Keeper fake draft：建议下一步处理 {suggested_action}。",
            structured_action_payload={
                "type": "ai_keeper_fake_turn_proposal",
                "source": "deterministic_fake_agent",
                "suggested_action": suggested_action,
                "supervision": "review_required",
            },
            rationale_summary="deterministic fake keeper agent; review required before authority",
        )


class DeterministicFakePlayerAgent:
    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        scene = context.context_payload.get("current_scene") or {}
        scene_title = scene.get("title") or scene.get("scene_id") or "当前场景"
        summary = f"Deterministic fake Player proposal: observe {scene_title}"
        return AiTurnProposal.build(
            role=AiTableRole.PLAYER,
            actor_id=context.actor_id,
            proposal_kind="player_supervised_intent",
            summary=summary,
            action_text=f"我先观察{scene_title}，等待 Keeper 确认下一步。",
            structured_action_payload={
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
                "source": "deterministic_fake_agent",
                "supervision": "review_required",
            },
            rationale_summary="deterministic fake player agent; review required before authority",
        )


class AiAgentRegistry:
    _DISABLED_PROVIDER_ALIASES = frozenset(
        {"llm", "openai", "anthropic", "local", "provider"}
    )

    def __init__(
        self,
        *,
        enable_real_providers: bool = False,
        provider_agent_factories: dict[str, Callable[[AiTableRole], AiTurnAgent]] | None = None,
        local_provider_settings: LocalAiProviderSettings | None = None,
    ) -> None:
        self._enable_real_providers = enable_real_providers
        self._local_provider_settings = local_provider_settings or LocalAiProviderSettings()
        self._provider_agent_factories = {
            self._normalize_requested_agent(name): factory
            for name, factory in (provider_agent_factories or {}).items()
        }

    def describe(
        self,
        *,
        requested_agent: str | None,
        role: AiTableRole,
    ) -> AiAgentDescriptor:
        normalized = self._normalize_requested_agent(requested_agent)
        if normalized == AiAgentProviderKind.FAKE.value:
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.FAKE,
                role=role,
                source_name="deterministic_fake_agent",
                is_enabled=True,
            )
        if normalized == "local":
            if (
                self._enable_real_providers
                and self._local_provider_settings.enabled
                and normalized in self._provider_agent_factories
            ):
                return AiAgentDescriptor(
                    provider_kind=AiAgentProviderKind.PROVIDER,
                    role=role,
                    source_name=normalized,
                    is_enabled=True,
                )
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.DISABLED_LLM,
                role=role,
                source_name=normalized,
                is_enabled=False,
            )
        if (
            self._enable_real_providers
            and normalized in self._provider_agent_factories
        ):
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.PROVIDER,
                role=role,
                source_name=normalized,
                is_enabled=True,
            )
        if normalized in self._DISABLED_PROVIDER_ALIASES:
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.DISABLED_LLM,
                role=role,
                source_name=normalized,
                is_enabled=False,
            )
        return AiAgentDescriptor(
            provider_kind=AiAgentProviderKind.UNKNOWN,
            role=role,
            source_name=normalized,
            is_enabled=False,
        )

    def create_agent(
        self,
        *,
        requested_agent: str | None,
        role: AiTableRole,
    ) -> AiTurnAgent:
        descriptor = self.describe(requested_agent=requested_agent, role=role)
        if descriptor.provider_kind == AiAgentProviderKind.FAKE:
            if role == AiTableRole.KEEPER:
                return DeterministicFakeKeeperAgent()
            return DeterministicFakePlayerAgent()
        if descriptor.provider_kind == AiAgentProviderKind.PROVIDER:
            return self._provider_agent_factories[descriptor.source_name](role)
        if descriptor.provider_kind == AiAgentProviderKind.DISABLED_LLM:
            raise DisabledAiProviderError(
                code="ai_agent_provider_disabled",
                message="Real AI providers are disabled in this supervised internal phase.",
                requested_agent=descriptor.source_name,
                provider_kind=descriptor.provider_kind,
            )
        raise DisabledAiProviderError(
            code="ai_agent_provider_unknown",
            message="Requested AI agent provider is not registered.",
            requested_agent=descriptor.source_name,
            provider_kind=descriptor.provider_kind,
        )

    @staticmethod
    def _normalize_requested_agent(requested_agent: str | None) -> str:
        if requested_agent is None:
            return AiAgentProviderKind.FAKE.value
        normalized = requested_agent.strip().lower()
        return normalized or AiAgentProviderKind.FAKE.value


class SupervisedAiTurnLoopService:
    def __init__(
        self,
        session_service: SessionService,
        *,
        context_builder: AiTurnContextBuilder | None = None,
        proposal_validator: AiProposalValidator | None = None,
    ) -> None:
        self._session_service = session_service
        self._context_builder = context_builder or AiTurnContextBuilder(session_service)
        self._proposal_validator = proposal_validator or AiProposalValidator()

    def run_one_step(
        self,
        session_id: str,
        *,
        role: AiTableRole,
        actor_id: str | None = None,
        agent: AiTurnAgent | None = None,
        mode: AiTurnMode = AiTurnMode.DRY_RUN,
        expected_state_version: int | None = None,
    ) -> AiTurnStepResult:
        current_state_version = self._current_state_version(session_id)
        if (
            expected_state_version is not None
            and expected_state_version != current_state_version
        ):
            return _stale_context_result(
                session_id=session_id,
                role=role,
                actor_id=actor_id,
                mode=mode,
                agent_source=_agent_source(agent or self._default_agent(role)),
                expected_state_version=expected_state_version,
                current_state_version=current_state_version,
                context=None,
                proposal_fingerprint=None,
            )
        context = self._context_builder.build_context(
            session_id,
            role=role,
            actor_id=actor_id,
        )
        selected_agent = agent or self._default_agent(role)
        agent_source = _agent_source(selected_agent)
        try:
            proposal = selected_agent.propose_next_action(context)
        except AiModelOutputAdapterError as exc:
            provider_error = _provider_failure_from_adapter_error(
                exc,
                agent=selected_agent,
                provider_name=agent_source,
            )
            validation = _adapter_error_validation(
                exc,
                provider_error=provider_error,
            )
            rebuilt_context = self._context_builder.build_context(
                session_id,
                role=role,
                actor_id=actor_id,
            )
            rejected_proposal = _rejected_proposal(
                role=context.role,
                actor_id=context.actor_id,
                validation=validation,
            )
            return AiTurnStepResult(
                context_metadata=_context_metadata(context),
                proposal=rejected_proposal,
                draft_action_id=None,
                state_version_before=context.state_version,
                state_version_after=rebuilt_context.state_version,
                canonical_state_mutated=False,
                projection_rebuilt=True,
                validation=validation,
                trace=_build_lifecycle_trace(
                    context=context,
                    mode=mode,
                    agent_source=agent_source,
                    proposal_fingerprint=None,
                    validation=validation,
                    draft_action_id=None,
                    state_version_after=rebuilt_context.state_version,
                    canonical_state_mutated=False,
                    result_status=(
                        "rejected_provider_error"
                        if provider_error is not None
                        else "rejected_adapter"
                    ),
                    provider_error=provider_error,
                ),
                provider_error=provider_error,
            )
        agent_source = _agent_source(selected_agent, proposal=proposal)
        validation = self._proposal_validator.validate(
            context=context,
            proposal=proposal,
            mode=mode,
        )
        if not validation.is_valid or validation.normalized_proposal is None:
            rebuilt_context = self._context_builder.build_context(
                session_id,
                role=role,
                actor_id=actor_id,
            )
            rejected_proposal = _rejected_proposal(
                role=context.role,
                actor_id=context.actor_id,
                validation=validation,
            )
            return AiTurnStepResult(
                context_metadata=_context_metadata(context),
                proposal=rejected_proposal,
                draft_action_id=None,
                state_version_before=context.state_version,
                state_version_after=rebuilt_context.state_version,
                canonical_state_mutated=False,
                projection_rebuilt=True,
                validation=validation,
                trace=_build_lifecycle_trace(
                    context=context,
                    mode=mode,
                    agent_source=agent_source,
                    proposal_fingerprint=proposal.fingerprint,
                    validation=validation,
                    draft_action_id=None,
                    state_version_after=rebuilt_context.state_version,
                    canonical_state_mutated=False,
                    result_status="rejected_validation",
                ),
            )
        proposal = validation.normalized_proposal
        current_state_version = self._current_state_version(session_id)
        if current_state_version != context.state_version:
            return _stale_context_result(
                session_id=session_id,
                role=role,
                actor_id=actor_id,
                mode=mode,
                agent_source=agent_source,
                expected_state_version=context.state_version,
                current_state_version=current_state_version,
                context=context,
                proposal_fingerprint=proposal.fingerprint,
            )
        response: PlayerActionResponse | None = None
        if mode == AiTurnMode.ENQUEUE_REVIEW:
            response = self._enqueue_for_review(
                session_id=session_id,
                proposal=proposal,
                context=context,
                validation=validation,
                agent_source=agent_source,
            )

        rebuilt_context = self._context_builder.build_context(
            session_id,
            role=role,
            actor_id=actor_id,
        )
        draft_action_id = (
            response.draft_action.draft_id
            if response is not None and response.draft_action is not None
            else None
        )
        canonical_state_mutated = (
            response is not None
            and (response.authoritative_action is not None or response.authoritative_event is not None)
        )
        return AiTurnStepResult(
            context_metadata=_context_metadata(context),
            proposal=proposal,
            draft_action_id=draft_action_id,
            state_version_before=context.state_version,
            state_version_after=rebuilt_context.state_version,
            canonical_state_mutated=canonical_state_mutated,
            projection_rebuilt=True,
            validation=validation,
            trace=_build_lifecycle_trace(
                context=context,
                mode=mode,
                agent_source=agent_source,
                proposal_fingerprint=proposal.fingerprint,
                validation=validation,
                draft_action_id=draft_action_id,
                state_version_after=rebuilt_context.state_version,
                canonical_state_mutated=canonical_state_mutated,
                result_status=(
                    "enqueued_review"
                    if mode == AiTurnMode.ENQUEUE_REVIEW
                    else "dry_run_valid"
                ),
            ),
        )

    @staticmethod
    def _default_agent(role: AiTableRole) -> AiTurnAgent:
        if role == AiTableRole.KEEPER:
            return DeterministicFakeKeeperAgent()
        return DeterministicFakePlayerAgent()

    def _current_state_version(self, session_id: str) -> int:
        session = self._session_service.repository.get(session_id)
        if session is None:
            raise LookupError(f"Session {session_id} not found")
        return session.state_version

    def _enqueue_for_review(
        self,
        *,
        session_id: str,
        proposal: AiTurnProposal,
        context: AiTurnContext,
        validation: AiProposalValidationResult,
        agent_source: str,
    ) -> PlayerActionResponse:
        enqueue_trace = _build_lifecycle_trace(
            context=context,
            mode=AiTurnMode.ENQUEUE_REVIEW,
            agent_source=agent_source,
            proposal_fingerprint=proposal.fingerprint,
            validation=validation,
            draft_action_id=None,
            state_version_after=context.state_version + 1,
            canonical_state_mutated=False,
            result_status="enqueued_review",
        )
        structured_action = {
            **proposal.structured_action_payload,
            "ai_turn_proposal_fingerprint": proposal.fingerprint,
            "ai_provenance": _ai_review_provenance(enqueue_trace),
        }
        if proposal.role == AiTableRole.KEEPER:
            return self._session_service.submit_kp_draft(
                session_id,
                KPDraftRequest(
                    draft_text=proposal.action_text,
                    structured_action=structured_action,
                    visibility_scope=VisibilityScope.KP_ONLY,
                    rationale_summary=proposal.rationale_summary,
                ),
            )
        if proposal.actor_id is None:
            raise ValueError("actor_id is required to enqueue player AI proposal")
        return self._session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=proposal.actor_id,
                action_text=proposal.action_text,
                structured_action=structured_action,
                visibility_scope=VisibilityScope.PUBLIC,
                rationale_summary=proposal.rationale_summary,
            ),
        )


def _context_metadata(context: AiTurnContext) -> JsonObject:
    return {
        "session_id": context.session_id,
        "state_version": context.state_version,
        "role": context.role.value,
        "actor_id": context.actor_id,
        "context_fingerprint": context.fingerprint,
        "operator_snapshot_available": context.keeper_operator_turn_snapshot is not None,
        "recent_visible_event_count": len(context.recent_visible_timeline),
        "pending_review_count": (
            context.pending_review_summary or {}
        ).get("pending_review_count", 0),
    }


def _stale_context_metadata(
    *,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
    current_state_version: int,
) -> JsonObject:
    return {
        "session_id": session_id,
        "state_version": current_state_version,
        "role": role.value,
        "actor_id": actor_id,
        "context_fingerprint": "stale_context_not_built",
        "operator_snapshot_available": False,
        "recent_visible_event_count": 0,
        "pending_review_count": 0,
    }


def _agent_source(
    agent: AiTurnAgent,
    *,
    proposal: AiTurnProposal | None = None,
) -> str:
    if proposal is not None:
        proposal_source = proposal.structured_action_payload.get("source")
        if proposal_source in AiProposalValidator._ALLOWED_PAYLOAD_SOURCES:
            return str(proposal_source)
    if isinstance(agent, ScriptedAiModelAgent):
        return "scripted_model_harness"
    if isinstance(agent, ProviderModelAgent):
        return agent.provider_name
    if isinstance(agent, (DeterministicFakeKeeperAgent, DeterministicFakePlayerAgent)):
        return "deterministic_fake_agent"
    return agent.__class__.__name__


def _stale_context_validation() -> AiProposalValidationResult:
    return AiProposalValidationResult(
        is_valid=False,
        errors=[
            AiProposalPolicyViolation(
                code="ai_stale_context",
                message="AI turn context state version does not match the current session state version.",
                field="expected_state_version",
            )
        ],
        normalized_proposal=None,
        policy_decision="reject_stale_context",
    )


def _stale_context_result(
    *,
    session_id: str,
    role: AiTableRole,
    actor_id: str | None,
    mode: AiTurnMode,
    agent_source: str,
    expected_state_version: int,
    current_state_version: int,
    context: AiTurnContext | None,
    proposal_fingerprint: str | None,
) -> AiTurnStepResult:
    validation = _stale_context_validation()
    rejected_proposal = _rejected_proposal(
        role=role,
        actor_id=actor_id,
        validation=validation,
    )
    context_fingerprint = (
        context.fingerprint if context is not None else "stale_context_not_built"
    )
    context_metadata = (
        _context_metadata(context)
        if context is not None
        else _stale_context_metadata(
            session_id=session_id,
            role=role,
            actor_id=actor_id,
            current_state_version=current_state_version,
        )
    )
    trace = AiTurnLifecycleTrace(
        session_id=session_id,
        role=role,
        actor_id=actor_id,
        mode=mode,
        agent_source=agent_source,
        state_version_before=(
            context.state_version if context is not None else current_state_version
        ),
        context_fingerprint=context_fingerprint,
        proposal_fingerprint=proposal_fingerprint,
        validation_is_valid=False,
        validation_error_codes=[error.code for error in validation.errors],
        draft_id=None,
        review_item_id=None,
        state_version_after=current_state_version,
        canonical_state_mutated=False,
        requires_human_approval=False,
        authoritative_execution_invoked=False,
        result_status="rejected_stale_context",
        expected_state_version=expected_state_version,
        current_state_version=current_state_version,
        stale_context=True,
        version_consistency="stale",
        rejection_reason="ai_stale_context",
    )
    return AiTurnStepResult(
        context_metadata=context_metadata,
        proposal=rejected_proposal,
        draft_action_id=None,
        state_version_before=trace.state_version_before,
        state_version_after=current_state_version,
        canonical_state_mutated=False,
        projection_rebuilt=False,
        validation=validation,
        trace=trace,
    )


def _build_lifecycle_trace(
    *,
    context: AiTurnContext,
    mode: AiTurnMode,
    agent_source: str,
    proposal_fingerprint: str | None,
    validation: AiProposalValidationResult,
    draft_action_id: str | None,
    state_version_after: int,
    canonical_state_mutated: bool,
    result_status: str,
    provider_error: AiProviderFailure | None = None,
) -> AiTurnLifecycleTrace:
    error_codes = [error.code for error in validation.errors]
    return AiTurnLifecycleTrace(
        session_id=context.session_id,
        role=context.role,
        actor_id=context.actor_id,
        mode=mode,
        agent_source=agent_source,
        state_version_before=context.state_version,
        context_fingerprint=context.fingerprint,
        proposal_fingerprint=proposal_fingerprint,
        validation_is_valid=validation.is_valid,
        validation_error_codes=error_codes,
        draft_id=draft_action_id,
        review_item_id=draft_action_id,
        state_version_after=state_version_after,
        canonical_state_mutated=canonical_state_mutated,
        requires_human_approval=mode == AiTurnMode.ENQUEUE_REVIEW and validation.is_valid,
        authoritative_execution_invoked=False,
        result_status=result_status,
        expected_state_version=context.state_version,
        current_state_version=state_version_after,
        stale_context=False,
        version_consistency="current",
        rejection_reason=(
            provider_error.code.value
            if provider_error is not None
            else error_codes[0] if error_codes else None
        ),
        provider_error=provider_error,
    )


def _ai_review_provenance(trace: AiTurnLifecycleTrace) -> JsonObject:
    return {
        "source": "supervised_ai",
        "agent_source": trace.agent_source,
        "role": trace.role.value,
        "actor_id": trace.actor_id,
        "mode": trace.mode.value,
        "context_fingerprint": trace.context_fingerprint,
        "proposal_fingerprint": trace.proposal_fingerprint,
        "validation_status": "valid" if trace.validation_is_valid else "invalid",
        "validation_error_codes": list(trace.validation_error_codes),
        "result_status": trace.result_status,
        "state_version_before": trace.state_version_before,
        "state_version_after": trace.state_version_after,
        "expected_state_version": trace.expected_state_version,
        "current_state_version": trace.current_state_version,
        "stale_context": trace.stale_context,
        "version_consistency": trace.version_consistency,
        "requires_human_approval": trace.requires_human_approval,
        "authoritative_execution_invoked": trace.authoritative_execution_invoked,
    }


_PROVIDER_ENVELOPE_TEXT_LIMIT = 240
_PROVIDER_ENVELOPE_LIST_LIMIT = 5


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


def _provider_failure(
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


def _provider_failure_from_exception(
    exc: Exception,
    *,
    provider_name: str,
) -> AiProviderFailure:
    searchable = f"{exc.__class__.__name__} {str(exc)}".lower()
    if isinstance(exc, TimeoutError) or "timeout" in searchable or "timed out" in searchable:
        return _provider_failure(
            AiProviderErrorCode.PROVIDER_TIMEOUT,
            provider_name=provider_name,
        )
    if "rate" in searchable and "limit" in searchable:
        return _provider_failure(
            AiProviderErrorCode.PROVIDER_RATE_LIMITED,
            provider_name=provider_name,
        )
    return _provider_failure(
        AiProviderErrorCode.PROVIDER_TRANSPORT_ERROR,
        provider_name=provider_name,
    )


def _provider_response_is_refusal(response: AiProviderRawResponse) -> bool:
    if isinstance(response.raw_json, dict) and "refusal" in response.raw_json:
        return True
    if isinstance(response.raw_text, str):
        normalized = response.raw_text.strip().lower()
        return normalized.startswith("refusal") or '"refusal"' in normalized
    return False


def _provider_failure_from_adapter_error(
    error: AiModelOutputAdapterError,
    *,
    agent: AiTurnAgent,
    provider_name: str,
) -> AiProviderFailure | None:
    if not isinstance(agent, ProviderModelAgent):
        return None
    if error.provider_error is not None:
        return error.provider_error
    code_map = {
        "invalid_model_output_json": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "missing_model_output": AiProviderErrorCode.PROVIDER_EMPTY_OUTPUT,
        "missing_model_output_field": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "unknown_model_output_field": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "invalid_model_output_action": AiProviderErrorCode.PROVIDER_MALFORMED_OUTPUT,
        "model_output_too_large": AiProviderErrorCode.PROVIDER_OVERSIZED_OUTPUT,
        "model_output_role_mismatch": AiProviderErrorCode.PROVIDER_ROLE_MISMATCH,
    }
    mapped_code = code_map.get(error.code, AiProviderErrorCode.PROVIDER_UNKNOWN_ERROR)
    return _provider_failure(mapped_code, provider_name=provider_name)


def _provider_sanitized_context(context: AiTurnContext) -> JsonObject:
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


def _scene_payload(view_payload: JsonObject) -> JsonObject:
    scene = view_payload.get("current_scene") or {}
    return {
        "scene_id": scene.get("scene_id"),
        "title": scene.get("title"),
        "summary": scene.get("summary"),
        "phase": scene.get("phase"),
    }


def _participant_summaries(view_payload: JsonObject) -> list[JsonObject]:
    participants = view_payload.get("participants") or []
    summaries = [
        {
            "actor_id": participant.get("actor_id"),
            "display_name": participant.get("display_name"),
            "kind": participant.get("kind"),
        }
        for participant in participants
        if isinstance(participant, dict)
    ]
    return sorted(summaries, key=lambda item: str(item.get("actor_id") or ""))


def _recent_visible_timeline(view_payload: JsonObject, *, limit: int = 5) -> list[JsonObject]:
    events = [
        event
        for event in view_payload.get("visible_events") or []
        if isinstance(event, dict)
    ]
    recent_events = events[-limit:]
    return [
        {
            "event_id": event.get("event_id"),
            "event_type": event.get("event_type"),
            "actor_id": event.get("actor_id"),
            "actor_type": event.get("actor_type"),
            "visibility_scope": event.get("visibility_scope"),
            "text": event.get("text"),
            "is_authoritative": event.get("is_authoritative"),
        }
        for event in recent_events
    ]


def _draft_summaries(view_payload: JsonObject) -> list[JsonObject]:
    drafts = [
        draft
        for draft in view_payload.get("visible_draft_actions") or []
        if isinstance(draft, dict)
    ]
    summaries = [
        {
            "draft_id": draft.get("draft_id"),
            "actor_id": draft.get("actor_id"),
            "actor_type": draft.get("actor_type"),
            "review_status": draft.get("review_status"),
            "risk_level": draft.get("risk_level"),
            "requires_explicit_approval": draft.get("requires_explicit_approval"),
            "created_at_version": draft.get("created_at_version"),
        }
        for draft in drafts
    ]
    return sorted(
        summaries,
        key=lambda item: (
            int(item.get("created_at_version") or 0),
            str(item.get("draft_id") or ""),
        ),
    )


def _pending_review_summary(view_payload: JsonObject) -> JsonObject:
    draft_summaries = _draft_summaries(view_payload)
    pending_drafts = [
        draft
        for draft in draft_summaries
        if draft.get("review_status") == "pending"
    ]
    return {
        "pending_review_count": len(pending_drafts),
        "pending_draft_ids": sorted(
            str(draft.get("draft_id"))
            for draft in pending_drafts
            if draft.get("draft_id") is not None
        ),
        "needs_explicit_approval_count": sum(
            1 for draft in pending_drafts if draft.get("requires_explicit_approval") is True
        ),
    }


def _keeper_workflow_summary(view_payload: JsonObject) -> JsonObject:
    workflow = view_payload.get("keeper_workflow") or {}
    active_prompts = workflow.get("active_prompts") or []
    unresolved_objectives = workflow.get("unresolved_objectives") or []
    return {
        "active_prompt_ids": sorted(
            str(prompt.get("prompt_id"))
            for prompt in active_prompts
            if isinstance(prompt, dict) and prompt.get("prompt_id") is not None
        ),
        "unresolved_objective_ids": sorted(
            str(objective.get("objective_id"))
            for objective in unresolved_objectives
            if isinstance(objective, dict) and objective.get("objective_id") is not None
        ),
    }


def _keeper_projection_digest(canonical_projection: JsonObject) -> JsonObject:
    snapshot = canonical_projection.get("keeper_operator_turn_snapshot") or {}
    return {
        "active_scene_id": canonical_projection.get("active_scene_id"),
        "active_beat_id": canonical_projection.get("active_beat_id"),
        "snapshot_state_version": snapshot.get("state_version") if isinstance(snapshot, dict) else None,
        "top_source_index_keys": snapshot.get("top_source_index_keys", [])
        if isinstance(snapshot, dict)
        else [],
        "top_relation_keys": snapshot.get("top_relation_keys", [])
        if isinstance(snapshot, dict)
        else [],
        "top_coverage_keys": snapshot.get("top_coverage_keys", [])
        if isinstance(snapshot, dict)
        else [],
    }


def _keeper_snapshot_digest(snapshot: Any) -> JsonObject:
    if not isinstance(snapshot, dict):
        return {
            "suggested_operator_next_actions": ["no_immediate_action"],
            "pending_review_count": 0,
        }
    return {
        "state_version": snapshot.get("state_version"),
        "active_scene_id": snapshot.get("active_scene_id"),
        "active_beat_id": snapshot.get("active_beat_id"),
        "pending_review_count": snapshot.get("pending_review_count", 0),
        "unresolved_consequence_count": snapshot.get("unresolved_consequence_count", 0),
        "suggested_operator_next_actions": snapshot.get("suggested_operator_next_actions") or [],
    }


def _player_character_state(view_payload: JsonObject) -> JsonObject | None:
    character_state = view_payload.get("own_character_state")
    if not isinstance(character_state, dict):
        return None
    return {
        "actor_id": character_state.get("actor_id"),
        "current_hit_points": character_state.get("current_hit_points"),
        "current_magic_points": character_state.get("current_magic_points"),
        "current_sanity": character_state.get("current_sanity"),
        "inventory": character_state.get("inventory") or [],
        "status_effects": character_state.get("status_effects") or [],
        "temporary_conditions": character_state.get("temporary_conditions") or [],
        "heavy_wound_active": character_state.get("heavy_wound_active"),
        "is_unconscious": character_state.get("is_unconscious"),
        "is_dying": character_state.get("is_dying"),
        "is_stable": character_state.get("is_stable"),
    }


def _rejected_proposal(
    *,
    role: AiTableRole,
    actor_id: str | None,
    validation: AiProposalValidationResult,
) -> AiTurnProposal:
    error_codes = [error.code for error in validation.errors]
    return AiTurnProposal.build(
        role=role,
        actor_id=actor_id if role == AiTableRole.PLAYER else None,
        proposal_kind="rejected_ai_proposal",
        summary="AI proposal rejected by policy gate.",
        action_text="AI proposal rejected by policy gate.",
        structured_action_payload={
            "type": "ai_proposal_rejected",
            "source": "ai_proposal_validator",
            "error_codes": error_codes,
        },
        rationale_summary="proposal failed deterministic AI role policy validation",
    )


def _adapter_error_validation(
    error: AiModelOutputAdapterError,
    *,
    provider_error: AiProviderFailure | None = None,
) -> AiProposalValidationResult:
    code = provider_error.code.value if provider_error is not None else error.code
    message = provider_error.message if provider_error is not None else error.message
    field = "provider_output" if provider_error is not None else error.field
    return AiProposalValidationResult(
        is_valid=False,
        errors=[
            AiProposalPolicyViolation(
                code=code,
                message=message,
                field=field,
            )
        ],
        normalized_proposal=None,
        policy_decision=(
            "reject_provider_error"
            if provider_error is not None
            else "reject_model_output"
        ),
    )
