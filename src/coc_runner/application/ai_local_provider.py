from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol
from urllib import error as urllib_error
from urllib import request as urllib_request
from urllib.parse import urlparse

from coc_runner.application.ai_provider_contracts import (
    AiProviderRawResponse,
    AiProviderTransport,
    AiRawModelOutput,
    JsonObject,
    stable_json_dumps,
)
from coc_runner.application.ai_provider_envelope import AiProviderRequestEnvelope
from coc_runner.application.ai_provider_errors import (
    AiModelOutputAdapterError,
    AiProviderErrorCode,
    provider_failure,
    provider_failure_from_exception,
    provider_response_is_refusal,
)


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
            provider_error = provider_failure(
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


class LocalProviderTurnAdapter:
    def __init__(
        self,
        transport: AiProviderTransport,
        *,
        settings: LocalAiProviderSettings | None = None,
        provider_name: str | None = None,
        provider_family: str = "local_provider",
    ) -> None:
        self._transport = transport
        self.settings = settings or LocalAiProviderSettings()
        selected_provider_name = provider_name or self.settings.provider_name
        if not selected_provider_name.strip():
            selected_provider_name = "local_mock"
        self.provider_name = selected_provider_name
        self.provider_family = provider_family

    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiRawModelOutput:
        try:
            response = self._transport.complete_turn(envelope)
        except AiModelOutputAdapterError:
            raise
        except Exception as exc:
            provider_error = provider_failure_from_exception(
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
            provider_error = provider_failure(
                AiProviderErrorCode.PROVIDER_EMPTY_OUTPUT,
                provider_name=provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_output",
                provider_error=provider_error,
            )
        if provider_response_is_refusal(response):
            provider_error = provider_failure(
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
            provider_error = provider_failure_from_exception(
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
            provider_error = provider_failure(code, provider_name=provider_name)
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
) -> Any:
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
    from coc_runner.application.ai_turn_agents import ProviderModelAgent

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
