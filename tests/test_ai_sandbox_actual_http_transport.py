from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application import ai_sandbox_actual_http_transport
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
    AiSandboxActualHttpTransportConfig,
    is_localhost_url,
    validate_actual_http_transport_config,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientAdapter,
    AiSandboxLiveDryRunClientInput,
    AiSandboxLiveDryRunTransportError,
    AiSandboxLiveDryRunTransportTimeout,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


RAW_MARKERS = (
    "raw_provider_envelope",
    "raw_model_output",
    "AI_PLAYER_SECRET_MARKER",
    "private_notes",
)


def test_posts_json_to_fake_local_http_server_and_returns_parsed_json_body() -> None:
    with _fake_server(status=200, body=_json_bytes({"ok": True, "value": 7})) as server:
        response = AiSandboxActualHttpTransport().post_json(
            server.url,
            {"session_id": "session-http-transport", "dry_run_only": True},
            5,
        )

    assert response.status_code == 200
    assert response.json_body == {"ok": True, "value": 7}
    assert response.text_body is None
    assert response.error_code is None
    assert server.call_count == 1
    assert json.loads(server.requests[0]["body"])["session_id"] == "session-http-transport"


def test_sends_json_headers_to_fake_local_http_server() -> None:
    with _fake_server(status=200, body=_json_bytes({"ok": True})) as server:
        AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    headers = server.requests[0]["headers"]
    assert headers["content-type"] == "application/json"
    assert headers["accept"] == "application/json"


def test_uses_explicit_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_urlopen(request: object, timeout: object) -> _FakeResponse:
        captured["timeout"] = timeout
        return _FakeResponse(200, _json_bytes({"ok": True}))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    AiSandboxActualHttpTransport().post_json(
        "http://127.0.0.1:11500/generate",
        {"ok": True},
        17,
    )

    assert captured["timeout"] == 17


def test_rejects_non_localhost_url() -> None:
    with pytest.raises(AiSandboxLiveDryRunTransportError) as exc:
        AiSandboxActualHttpTransport().post_json(
            "https://example.com/generate",
            {"ok": True},
            5,
        )

    assert exc.value.code == "non_localhost_base_url"
    assert is_localhost_url("http://127.0.0.1:11500/generate") is True
    assert is_localhost_url("https://example.com/generate") is False


def test_rejects_missing_timeout() -> None:
    with pytest.raises(AiSandboxLiveDryRunTransportError) as exc:
        AiSandboxActualHttpTransport().post_json(
            "http://127.0.0.1:11500/generate",
            {"ok": True},
            None,  # type: ignore[arg-type]
        )

    assert exc.value.code == "invalid_timeout_seconds"


def test_rejects_timeout_too_high() -> None:
    with pytest.raises(AiSandboxLiveDryRunTransportError) as exc:
        validate_actual_http_transport_config(
            url="http://127.0.0.1:11500/generate",
            timeout_seconds=121,
        )

    assert exc.value.code == "invalid_timeout_seconds"


def test_no_retry_fake_handler_call_count_exactly_one() -> None:
    with _fake_server(status=500, body=b"raw_provider_envelope private_notes") as server:
        response = AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    assert response.status_code == 500
    assert response.error_code == "provider_error"
    assert server.call_count == 1


def test_http_500_with_unsafe_raw_body_maps_provider_error_without_body() -> None:
    raw_body = b"raw_provider_envelope raw_model_output private_notes"
    with _fake_server(status=500, body=raw_body) as server:
        response = AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    assert response.status_code == 500
    assert response.error_code == "provider_error"
    _assert_no_raw_markers(response)


def test_http_404_maps_provider_error_without_body() -> None:
    with _fake_server(status=404, body=b"AI_PLAYER_SECRET_MARKER") as server:
        response = AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    assert response.status_code == 404
    assert response.error_code == "provider_error"
    _assert_no_raw_markers(response)


def test_invalid_json_maps_invalid_json_without_raw_body() -> None:
    with _fake_server(status=200, body=b"not json raw_provider_envelope") as server:
        response = AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    assert response.status_code == 200
    assert response.json_body is None
    assert response.error_code == "invalid_json"
    _assert_no_raw_markers(response)


def test_oversized_body_maps_response_too_large_without_body() -> None:
    with _fake_server(status=200, body=b"x" * 10) as server:
        response = AiSandboxActualHttpTransport(
            AiSandboxActualHttpTransportConfig(max_response_bytes=4)
        ).post_json(server.url, {"ok": True}, 5)

    assert response.status_code == 599
    assert response.error_code == "response_too_large"
    assert response.json_body is None
    _assert_no_raw_markers(response)


def test_connection_refused_maps_endpoint_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request: object, timeout: object) -> object:
        raise urllib.error.URLError(ConnectionRefusedError("refused raw_model_output"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    response = AiSandboxActualHttpTransport().post_json(
        "http://127.0.0.1:11500/generate",
        {"ok": True},
        5,
    )

    assert response.status_code == 0
    assert response.error_code == "endpoint_unavailable"
    _assert_no_raw_markers(response)


def test_simulated_timeout_maps_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request: object, timeout: object) -> object:
        raise socket.timeout("timed out raw_provider_envelope")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(AiSandboxLiveDryRunTransportTimeout):
        AiSandboxActualHttpTransport().post_json(
            "http://127.0.0.1:11500/generate",
            {"ok": True},
            5,
        )


@pytest.mark.parametrize("marker", RAW_MARKERS)
def test_invalid_raw_body_markers_do_not_escape(marker: str) -> None:
    with _fake_server(status=200, body=f"not-json {marker}".encode("utf-8")) as server:
        response = AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    assert response.error_code == "invalid_json"
    assert response.text_body is None
    _assert_no_raw_markers(response)


def test_response_object_does_not_populate_raw_text_from_actual_transport() -> None:
    with _fake_server(status=200, body=_json_bytes({"ok": True})) as server:
        response = AiSandboxActualHttpTransport().post_json(server.url, {"ok": True}, 5)

    assert response.text_body is None
    assert not hasattr(response, "raw_body")
    assert not hasattr(response, "raw_text")


def test_actual_transport_success_can_be_consumed_by_dry_run_client_adapter() -> None:
    with _fake_server(status=200, body=_json_bytes(_realish_success_response())) as server:
        result = AiSandboxLiveDryRunClientAdapter(
            AiSandboxActualHttpTransport()
        ).run_dry_run(_request(server.url))

    assert result.status == AiSandboxLiveDryRunStatus.COMPLETED
    assert result.sanitized_result["proposal"]["kind"] == "keeper_prompt"
    _assert_no_raw_markers(result.to_log_metadata())


def test_actual_transport_invalid_json_maps_safely_through_adapter() -> None:
    with _fake_server(status=200, body=b"not json raw_provider_envelope") as server:
        result = AiSandboxLiveDryRunClientAdapter(
            AiSandboxActualHttpTransport()
        ).run_dry_run(_request(server.url))

    assert result.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
    assert result.provider_error_code == "invalid_json_response"
    _assert_no_raw_markers(result.to_log_metadata())


def test_actual_transport_unsafe_json_maps_safety_stop_through_adapter() -> None:
    with _fake_server(
        status=200,
        body=_json_bytes({"proposal": {"summary": "raw_model_output"}}),
    ) as server:
        result = AiSandboxLiveDryRunClientAdapter(
            AiSandboxActualHttpTransport()
        ).run_dry_run(_request(server.url))

    assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
    _assert_no_raw_markers(result.to_log_metadata())


def test_actual_transport_source_has_no_retry_loop() -> None:
    source = _source_text()

    assert "for attempt" not in source
    assert "while " not in source
    assert ".retry" not in source.casefold()


def test_actual_transport_source_has_no_process_provider_or_model_startup_imports() -> None:
    source = _source_text()
    lowered = source.casefold()

    forbidden = (
        "subprocess",
        "popen",
        "local_provider_generate_shim",
        "providermodelagent",
        "aimodeloutputadapter",
        "llama",
        "ollama",
        "process_manager",
    )
    for marker in forbidden:
        assert marker not in lowered


def test_actual_transport_source_has_no_db_review_table_loop_api_or_ui_imports() -> None:
    source = _source_text()
    lowered = source.casefold()

    forbidden = (
        "sqlite",
        "sessionservice",
        "repository",
        "review",
        "approve",
        "table_loop",
        "fastapi",
        "from coc_runner.api",
        "electron",
    )
    for marker in forbidden:
        assert marker not in lowered


def _request(base_url: str) -> AiSandboxLiveDryRunClientInput:
    return AiSandboxLiveDryRunClientInput.build(
        session_id="session-actual-http-transport",
        actor_id="keeper",
        role=AiSandboxActorRole.KEEPER,
        round_index=1,
        base_url=base_url,
        timeout_seconds=5,
        allow_localhost_provider=True,
        dry_run_only=True,
        no_auto_approve=True,
        no_table_loop=True,
        visible_summary_ref=AiSandboxLiveVisibleSummaryRef(
            actor_id="keeper",
            role=AiSandboxActorRole.KEEPER,
            round_index=1,
            state_version=1,
            context_fingerprint="ctx-actual-http-transport",
            summary_fingerprint="summary-actual-http-transport",
            synthetic_memory_fingerprint="memory-actual-http-transport",
            log_metadata={},
        ),
        synthetic_memory_fingerprint="memory-actual-http-transport",
    )


def _realish_success_response() -> dict[str, Any]:
    return {
        "result_status": "dry_run_valid",
        "proposal": {
            "kind": "keeper_prompt",
            "summary": "Keeper proposes a cautious prompt.",
            "rationale": "Non-authoritative dry-run proposal.",
            "actions": [{"label": "Describe visible room details"}],
        },
        "validation": {"is_valid": True, "warnings": []},
        "trace": {
            "result_status": "dry_run_valid",
            "state_version_before": 1,
            "state_version_after": 1,
            "canonical_state_mutated": False,
            "context_fingerprint": "ctx-actual-http-transport",
        },
        "provider_error": None,
        "canonical_state_mutated": False,
    }


@contextmanager
def _fake_server(*, status: int, body: bytes) -> Iterator[_ServerState]:
    state = _ServerState()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(length).decode("utf-8")
            state.requests.append(
                {
                    "body": request_body,
                    "headers": {
                        key.casefold(): value
                        for key, value in self.headers.items()
                    },
                }
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_port}/generate"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _ServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)


class _FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body

    def read(self, size: int = -1) -> bytes:
        return self._body if size < 0 else self._body[:size]

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


def _assert_no_raw_markers(*values: object) -> None:
    text = stable_json_dumps(values).casefold()
    for marker in RAW_MARKERS:
        assert marker.casefold() not in text


def _source_text() -> str:
    return Path(ai_sandbox_actual_http_transport.__file__).read_text(encoding="utf-8")
