from __future__ import annotations

import dataclasses
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application import (
    ai_sandbox_bounded_demo_single_shot_execution,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    prepare_bounded_demo_investigator_request,
)
from coc_runner.application.ai_sandbox_bounded_demo_single_shot_execution import (
    SingleShotExecutionAuthorization,
    SingleShotExecutionError,
    build_dev_only_single_shot_execution_adapter_contract,
    execute_dev_only_bounded_demo_request_once,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunHttpResponse,
)


SANITIZED_PRIOR_CONTEXT = (
    "公开安全 AI 草稿摘要（需 Keeper 审查）：港口的晨曦被海雾轻笼，钟声异常悠扬，"
    "却在午夜时分戛然而止。失踪事件频发，线索模糊不清，一切迹象都指向一个谜团笼罩的港湾。"
)
SAFE_MODEL_TEXT = (
    "海雾仍遮住钟楼细节，居民证言需要继续核对。"
    "【AI 草稿｜非正式状态｜需 Keeper 审查】"
)


class FakeTransport:
    def __init__(
        self,
        response: object | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.response = response or _response()
        self.error = error
        self.calls: list[tuple[str, dict[str, Any], int]] = []

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        self.calls.append((url, payload, timeout_seconds))
        if self.error is not None:
            raise self.error
        return self.response  # type: ignore[return-value]


def _prepared(*, variant: str | None = None):
    return prepare_bounded_demo_investigator_request(
        sanitized_prior_context=SANITIZED_PRIOR_CONTEXT,
        selected_model="qwen2.5:1.5b",
        variant=variant,
    )


def _authorization(
    *,
    network_authorized: bool = True,
    budget: int = 1,
) -> SingleShotExecutionAuthorization:
    return SingleShotExecutionAuthorization(
        network_authorized=network_authorized,
        initial_call_budget=budget,
    )


def _response(
    text: str = SAFE_MODEL_TEXT,
    **overrides: object,
) -> AiSandboxLiveDryRunHttpResponse:
    payload: dict[str, object] = {
        "status_code": 200,
        "json_body": {"response": text, "done": True},
        "text_body": "raw transport text must never enter the result",
        "elapsed_ms": 12,
        "error_code": None,
    }
    payload.update(overrides)
    return AiSandboxLiveDryRunHttpResponse(**payload)


def _execute(
    *,
    prepared=None,
    authorization: SingleShotExecutionAuthorization | None = None,
    transport: object | None = None,
    timeout_seconds: int = 15,
    max_response_text_chars: int = 4096,
):
    selected_transport = FakeTransport() if transport is None else transport
    result = execute_dev_only_bounded_demo_request_once(
        prepared_request=prepared or _prepared(),
        authorization=authorization or _authorization(),
        transport=selected_transport,  # type: ignore[arg-type]
        timeout_seconds=timeout_seconds,
        max_response_text_chars=max_response_text_chars,
    )
    return result, selected_transport


def test_fake_transport_is_invoked_exactly_once_for_default_guardrailed() -> None:
    authorization = _authorization()
    result, transport = _execute(authorization=authorization)

    assert len(transport.calls) == 1
    assert result.selected_variant == "guardrailed"
    assert result.call_count == 1
    assert result.transport_invocation_count == 1
    assert authorization.consumed is True
    assert authorization.remaining_call_budget == 0
    assert authorization.consumed_prompt_sha256 == result.prompt_sha256


def test_explicit_baseline_prepared_request_can_execute_once() -> None:
    result, transport = _execute(prepared=_prepared(variant="baseline"))

    assert len(transport.calls) == 1
    assert result.selected_variant == "baseline"
    assert result.selected_prompt_file == (
        "bounded_demo_investigator_response_user_prompt.txt"
    )


def test_network_authorization_false_rejects_before_transport() -> None:
    transport = FakeTransport()
    authorization = _authorization(network_authorized=False)

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(authorization=authorization, transport=transport)

    assert exc_info.value.code == "network_authorization_required"
    assert transport.calls == []
    assert authorization.consumed is False


@pytest.mark.parametrize("budget", [0, 2])
def test_budget_must_be_exactly_one(budget: int) -> None:
    transport = FakeTransport()
    authorization = _authorization(budget=budget)

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(authorization=authorization, transport=transport)

    assert exc_info.value.code == "invalid_call_budget"
    assert transport.calls == []
    assert authorization.consumed is False


def test_reused_authorization_rejects_second_execution() -> None:
    transport = FakeTransport()
    authorization = _authorization()

    _execute(authorization=authorization, transport=transport)
    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(authorization=authorization, transport=transport)

    assert exc_info.value.code == "authorization_already_consumed"
    assert len(transport.calls) == 1
    assert authorization.remaining_call_budget == 0


def test_authorization_budget_is_consumed_atomically_under_competition() -> None:
    transport = FakeTransport()
    authorization = _authorization()

    def attempt() -> str:
        try:
            _execute(authorization=authorization, transport=transport)
        except SingleShotExecutionError as exc:
            return exc.code
        return "completed"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))

    assert sorted(outcomes) == ["authorization_already_consumed", "completed"]
    assert len(transport.calls) == 1
    assert authorization.remaining_call_budget == 0


def test_non_local_endpoint_is_rejected_before_transport() -> None:
    transport = FakeTransport()
    prepared = dataclasses.replace(
        _prepared(),
        endpoint="https://example.com/api/generate",
    )

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(prepared=prepared, transport=transport)

    assert exc_info.value.code == "non_local_endpoint"
    assert transport.calls == []


def test_stream_true_is_rejected_before_transport() -> None:
    transport = FakeTransport()
    source = _prepared()
    prepared = dataclasses.replace(
        source,
        payload={**source.payload, "stream": True},
    )

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(prepared=prepared, transport=transport)

    assert exc_info.value.code == "stream_false_required"
    assert transport.calls == []


@pytest.mark.parametrize("timeout", [0, 121, True])
def test_timeout_must_be_positive_and_bounded(timeout: int) -> None:
    transport = FakeTransport()

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(transport=transport, timeout_seconds=timeout)

    assert exc_info.value.code == "invalid_timeout"
    assert transport.calls == []


def test_missing_transport_is_rejected_without_consuming_budget() -> None:
    authorization = _authorization()

    with pytest.raises(SingleShotExecutionError) as exc_info:
        execute_dev_only_bounded_demo_request_once(
            prepared_request=_prepared(),
            authorization=authorization,
            transport=None,
        )

    assert exc_info.value.code == "transport_required"
    assert authorization.consumed is False


def test_transport_exception_fails_closed_and_consumes_budget() -> None:
    authorization = _authorization()
    transport = FakeTransport(error=OSError("private transport detail"))

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(authorization=authorization, transport=transport)

    assert exc_info.value.code == "transport_error"
    assert "private transport detail" not in str(exc_info.value)
    assert len(transport.calls) == 1
    assert authorization.consumed is True
    assert authorization.remaining_call_budget == 0


@pytest.mark.parametrize(
    "response",
    [
        {"response": SAFE_MODEL_TEXT},
        _response(json_body=None),
        _response(json_body=[SAFE_MODEL_TEXT]),
    ],
)
def test_malformed_transport_response_fails_closed(response: object) -> None:
    authorization = _authorization()
    transport = FakeTransport(response=response)

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(authorization=authorization, transport=transport)

    assert exc_info.value.code == "malformed_response"
    assert len(transport.calls) == 1
    assert authorization.remaining_call_budget == 0


def test_missing_expected_ollama_response_text_fails_closed() -> None:
    transport = FakeTransport(response=_response(json_body={"done": True}))

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(transport=transport)

    assert exc_info.value.code == "missing_response_text"
    assert len(transport.calls) == 1


def test_provider_error_fails_closed_without_retry() -> None:
    transport = FakeTransport(
        response=_response(status_code=503, error_code="provider_error")
    )

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(transport=transport)

    assert exc_info.value.code == "provider_error"
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    ("response", "expected_code"),
    [
        (
            _response(
                status_code=200,
                json_body=None,
                error_code="invalid_json",
            ),
            "malformed_response",
        ),
        (
            _response(
                status_code=599,
                json_body=None,
                error_code="response_too_large",
            ),
            "response_too_large",
        ),
    ],
)
def test_safe_transport_error_codes_keep_specific_failure_semantics(
    response: AiSandboxLiveDryRunHttpResponse,
    expected_code: str,
) -> None:
    transport = FakeTransport(response=response)

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(transport=transport)

    assert exc_info.value.code == expected_code
    assert len(transport.calls) == 1


def test_unsafe_response_marker_fails_closed() -> None:
    transport = FakeTransport(
        response=_response(text="raw_model_output must not pass")
    )

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(transport=transport)

    assert exc_info.value.code == "unsafe_response"
    assert len(transport.calls) == 1


def test_response_over_configured_bound_is_rejected_not_truncated() -> None:
    authorization = _authorization()
    transport = FakeTransport(response=_response(text=SAFE_MODEL_TEXT * 20))

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(
            authorization=authorization,
            transport=transport,
            max_response_text_chars=200,
        )

    assert exc_info.value.code == "response_too_large"
    assert len(transport.calls) == 1
    assert authorization.remaining_call_budget == 0


def test_production_identifier_key_is_rejected() -> None:
    source = _prepared()
    prepared = dataclasses.replace(
        source,
        payload={**source.payload, "session_id": "production-session"},
    )
    transport = FakeTransport()

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(prepared=prepared, transport=transport)

    assert exc_info.value.code == "production_identifier_rejected"
    assert transport.calls == []


def test_raw_private_marker_in_prepared_request_is_rejected() -> None:
    source = _prepared()
    prompt = f"{source.rendered_prompt}\nraw_context=private"
    prepared = dataclasses.replace(
        source,
        rendered_prompt=prompt,
        payload={**source.payload, "prompt": prompt},
    )
    transport = FakeTransport()

    with pytest.raises(SingleShotExecutionError) as exc_info:
        _execute(prepared=prepared, transport=transport)

    assert exc_info.value.code == "unsafe_prepared_request"
    assert transport.calls == []


def test_sanitized_result_is_frozen_and_excludes_raw_response() -> None:
    result, transport = _execute()
    metadata = result.as_metadata()

    assert len(transport.calls) == 1
    assert result.endpoint_class == "localhost_ollama"
    assert result.boundary_score == 3
    assert result.all_required_boundary_concepts_present is True
    assert result.constraint_warnings == ()
    assert result.raw_provider_body_returned is False
    assert result.raw_provider_body_persisted is False
    assert result.rendered_prompt_persisted is False
    assert result.output_auto_approved is False
    assert result.keeper_review_required is True
    assert result.budget_remaining == 0
    assert not hasattr(result, "raw_response")
    assert not hasattr(result, "response_json")
    assert "raw transport text" not in repr(result)
    assert "rendered_prompt" not in metadata
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.boundary_score = 0  # type: ignore[misc]


def test_adapter_contract_stays_dev_only_and_single_shot() -> None:
    contract = build_dev_only_single_shot_execution_adapter_contract()

    assert contract["contract_id"] == "dev_only_single_shot_execution_adapter_v1"
    assert contract["adapter_callable_required"] is True
    assert contract["prepared_request_required"] is True
    assert contract["explicit_network_authorization_required"] is True
    assert contract["initial_call_budget_required"] == 1
    assert contract["transport_injection_required"] is True
    assert contract["localhost_endpoint_only"] is True
    assert contract["stream_false_required"] is True
    assert contract["transport_invocation_count"] == 1
    assert contract["automatic_retry_allowed"] is False
    assert contract["generic_loop_allowed"] is False
    assert contract["second_execution_allowed"] is False
    assert contract["raw_response_returned"] is False
    assert contract["raw_response_persisted"] is False
    assert contract["sanitized_result_only"] is True
    assert contract["production_db_write_allowed"] is False
    assert contract["web_action_exposure_allowed"] is False
    assert contract["global_provider_default_changed"] is False
    assert contract["production_provider_path_changed"] is False


def test_adapter_source_has_one_transport_call_and_no_runtime_dependencies() -> None:
    source = Path(
        ai_sandbox_bounded_demo_single_shot_execution.__file__
    ).read_text(encoding="utf-8")

    assert source.count("transport.post_json(") == 1
    assert "while " not in source
    assert "import subprocess" not in source
    assert "Popen" not in source
    assert "FastAPI" not in source
    assert "SessionService" not in source
    assert "ReviewRepository" not in source
    assert "table_loop_service" not in source
    assert "data/coc_runner.db" not in source
    assert "command_executor" not in source
