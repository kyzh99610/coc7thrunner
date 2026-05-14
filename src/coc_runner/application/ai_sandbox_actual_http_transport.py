from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    MAX_DRY_RUN_TIMEOUT_SECONDS,
    MIN_DRY_RUN_TIMEOUT_SECONDS,
    AiSandboxLiveDryRunHttpResponse,
    AiSandboxLiveDryRunTransportError,
    AiSandboxLiveDryRunTransportTimeout,
)


DEFAULT_MAX_RESPONSE_BYTES = 256 * 1024


@dataclass(frozen=True)
class AiSandboxActualHttpTransportConfig:
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES


class AiSandboxActualHttpTransport:
    def __init__(
        self,
        config: AiSandboxActualHttpTransportConfig | None = None,
    ) -> None:
        self._config = config or AiSandboxActualHttpTransportConfig()

    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        _validate_url_and_timeout(url, timeout_seconds)
        started_at = time.monotonic()
        request = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                status_code = _status_code(response)
                raw_bytes = _read_limited(response, self._config.max_response_bytes)
                elapsed_ms = _elapsed_ms(started_at)
                if raw_bytes is None:
                    return _safe_response(
                        status_code=599,
                        error_code="response_too_large",
                        elapsed_ms=elapsed_ms,
                    )
                return _json_response(
                    status_code=status_code,
                    body=raw_bytes,
                    elapsed_ms=elapsed_ms,
                )
        except urllib.error.HTTPError as exc:
            _discard_http_error_body(exc, self._config.max_response_bytes)
            return _safe_response(
                status_code=int(exc.code),
                error_code="provider_error",
                elapsed_ms=_elapsed_ms(started_at),
            )
        except urllib.error.URLError as exc:
            if _is_timeout_reason(exc.reason):
                raise AiSandboxLiveDryRunTransportTimeout() from None
            return _safe_response(
                status_code=0,
                error_code="endpoint_unavailable",
                elapsed_ms=_elapsed_ms(started_at),
            )
        except (socket.timeout, TimeoutError):
            raise AiSandboxLiveDryRunTransportTimeout() from None
        except OSError as exc:
            if _is_timeout_reason(exc):
                raise AiSandboxLiveDryRunTransportTimeout() from None
            return _safe_response(
                status_code=0,
                error_code="endpoint_unavailable",
                elapsed_ms=_elapsed_ms(started_at),
            )


def is_localhost_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    return parsed.scheme in {"http", "https"} and host in {
        "127.0.0.1",
        "localhost",
        "::1",
    }


def validate_actual_http_transport_config(
    *,
    url: str,
    timeout_seconds: int,
) -> None:
    _validate_url_and_timeout(url, timeout_seconds)


def _validate_url_and_timeout(url: str, timeout_seconds: int) -> None:
    if not is_localhost_url(url):
        raise AiSandboxLiveDryRunTransportError(
            "non_localhost_base_url",
            "base_url must be an HTTP(S) localhost URL.",
        )
    if (
        not isinstance(timeout_seconds, int)
        or timeout_seconds < MIN_DRY_RUN_TIMEOUT_SECONDS
        or timeout_seconds > MAX_DRY_RUN_TIMEOUT_SECONDS
    ):
        raise AiSandboxLiveDryRunTransportError(
            "invalid_timeout_seconds",
            "timeout_seconds must be between 1 and 120.",
        )


def _status_code(response: Any) -> int:
    status = getattr(response, "status", None)
    if isinstance(status, int):
        return status
    return int(response.getcode())


def _read_limited(response: Any, max_response_bytes: int) -> bytes | None:
    raw_bytes = response.read(max_response_bytes + 1)
    if len(raw_bytes) > max_response_bytes:
        return None
    return raw_bytes


def _discard_http_error_body(
    exc: urllib.error.HTTPError,
    max_response_bytes: int,
) -> None:
    try:
        exc.read(max_response_bytes + 1)
    except Exception:
        return


def _json_response(
    *,
    status_code: int,
    body: bytes,
    elapsed_ms: int,
) -> AiSandboxLiveDryRunHttpResponse:
    try:
        decoded = body.decode("utf-8")
        parsed = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _safe_response(
            status_code=status_code,
            error_code="invalid_json",
            elapsed_ms=elapsed_ms,
        )
    if not isinstance(parsed, Mapping):
        return _safe_response(
            status_code=status_code,
            error_code="invalid_json",
            elapsed_ms=elapsed_ms,
        )
    return AiSandboxLiveDryRunHttpResponse(
        status_code=status_code,
        json_body=parsed,
        text_body=None,
        elapsed_ms=elapsed_ms,
        error_code=None,
    )


def _safe_response(
    *,
    status_code: int,
    error_code: str,
    elapsed_ms: int | None,
) -> AiSandboxLiveDryRunHttpResponse:
    return AiSandboxLiveDryRunHttpResponse(
        status_code=status_code,
        json_body=None,
        text_body=None,
        elapsed_ms=elapsed_ms,
        error_code=error_code,
    )


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.monotonic() - started_at) * 1000))


def _is_timeout_reason(reason: object) -> bool:
    return isinstance(reason, (socket.timeout, TimeoutError))
