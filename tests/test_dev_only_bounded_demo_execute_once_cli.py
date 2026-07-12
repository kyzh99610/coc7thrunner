from __future__ import annotations

import dataclasses
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION,
    prepare_bounded_demo_investigator_request,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunHttpResponse,
)
from coc_runner.cli import ai_sandbox_bounded_demo_dry_run as dry_run_cli
from coc_runner.cli import ai_sandbox_bounded_demo_execute_once as cli


ROOT = Path(__file__).resolve().parents[1]
MODULE = "coc_runner.cli.ai_sandbox_bounded_demo_execute_once"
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


def _response(
    text: str = SAFE_MODEL_TEXT,
    **overrides: object,
) -> AiSandboxLiveDryRunHttpResponse:
    payload: dict[str, object] = {
        "status_code": 200,
        "json_body": {"response": text, "done": True},
        "text_body": "raw transport body must never be displayed",
        "elapsed_ms": 8,
        "error_code": None,
    }
    payload.update(overrides)
    return AiSandboxLiveDryRunHttpResponse(**payload)


def _authorized_args(*extra: str) -> list[str]:
    return [
        "--execute-once",
        "--network-authorized",
        "--budget",
        "1",
        "--confirm",
        "DEV_ONLY_SINGLE_SHOT",
        "--fixture",
        "original-demo",
        *extra,
    ]


def _run(
    *args: str,
    transport: object | None = None,
) -> tuple[int, str, str, object]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    selected_transport = transport or FakeTransport()
    exit_code = cli.run_bounded_demo_execute_once(
        list(args),
        stdout=stdout,
        stderr=stderr,
        transport=selected_transport,  # type: ignore[arg-type]
    )
    return exit_code, stdout.getvalue(), stderr.getvalue(), selected_transport


def _success_json(
    *extra: str,
    transport: object | None = None,
) -> tuple[dict[str, object], object]:
    exit_code, stdout, stderr, selected_transport = _run(
        *_authorized_args(*extra, "--json"),
        transport=transport,
    )
    assert exit_code == 0
    assert stderr == ""
    payload = json.loads(stdout)
    assert isinstance(payload, dict)
    return payload, selected_transport


def _subprocess(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    src_path = str(ROOT / "src")
    prior_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        src_path
        if not prior_pythonpath
        else os.pathsep.join((src_path, prior_pythonpath))
    )
    return subprocess.run(
        [sys.executable, "-m", MODULE, *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=20,
    )


def test_import_is_side_effect_free(capsys: pytest.CaptureFixture[str]) -> None:
    importlib.reload(cli)

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_default_guardrailed_invokes_fake_transport_exactly_once() -> None:
    payload, transport = _success_json()

    assert len(transport.calls) == 1  # type: ignore[attr-defined]
    assert payload["mode"] == "explicit_single_shot"
    assert payload["dev_only"] is True
    assert payload["fixture"] == "original-demo"
    assert payload["selected_variant"] == "guardrailed"
    assert payload["selected_prompt_file"] == (
        "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
    )
    assert payload["provider_call_count"] == 1
    assert payload["adapter_invocation_count"] == 1
    assert payload["transport_invocation_count"] == 1
    assert payload["provider_calls_remaining"] == 0
    assert payload["authorization_consumed"] is True


def test_explicit_baseline_executes_once_with_truthful_boundary_metadata() -> None:
    payload, transport = _success_json("--variant", "baseline")

    assert len(transport.calls) == 1  # type: ignore[attr-defined]
    assert payload["selected_variant"] == "baseline"
    assert payload["selected_prompt_file"] == (
        "bounded_demo_investigator_response_user_prompt.txt"
    )
    assert payload["provider_call_count"] == 1


@pytest.mark.parametrize(
    ("args", "error_code"),
    [
        (
            (
                "--network-authorized",
                "--budget",
                "1",
                "--confirm",
                "DEV_ONLY_SINGLE_SHOT",
            ),
            "flag_required",
        ),
        (
            (
                "--execute-once",
                "--budget",
                "1",
                "--confirm",
                "DEV_ONLY_SINGLE_SHOT",
            ),
            "network_authorization_required",
        ),
        (
            (
                "--execute-once",
                "--network-authorized",
                "--confirm",
                "DEV_ONLY_SINGLE_SHOT",
            ),
            "budget_one_required",
        ),
        (
            (
                "--execute-once",
                "--network-authorized",
                "--budget",
                "1",
            ),
            "confirmation_required",
        ),
    ],
)
def test_missing_authorization_rejects_before_transport(
    args: tuple[str, ...],
    error_code: str,
) -> None:
    transport = FakeTransport()
    exit_code, stdout, stderr, _ = _run(*args, transport=transport)

    assert exit_code == 2
    assert stdout == ""
    assert error_code in stderr
    assert "Traceback" not in stderr
    assert transport.calls == []


@pytest.mark.parametrize("budget", [0, 2])
def test_budget_other_than_one_rejects_before_transport(budget: int) -> None:
    transport = FakeTransport()
    exit_code, stdout, stderr, _ = _run(
        "--execute-once",
        "--network-authorized",
        "--budget",
        str(budget),
        "--confirm",
        "DEV_ONLY_SINGLE_SHOT",
        transport=transport,
    )

    assert exit_code == 2
    assert stdout == ""
    assert "budget_one_required" in stderr
    assert transport.calls == []


def test_confirmation_is_exact_and_case_sensitive() -> None:
    transport = FakeTransport()
    exit_code, _, stderr, _ = _run(
        "--execute-once",
        "--network-authorized",
        "--budget",
        "1",
        "--confirm",
        "dev_only_single_shot",
        transport=transport,
    )

    assert exit_code == 2
    assert "confirmation_required" in stderr
    assert transport.calls == []


@pytest.mark.parametrize(
    "args",
    [
        ("--fixture", "unknown"),
        ("--variant", "unknown"),
        ("--endpoint", "secret-value"),
        ("--url", "secret-value"),
        ("--prompt-file", "secret-value"),
        ("--context-file", "secret-value"),
        ("--output", "secret-value"),
        ("--retry", "1"),
        ("--count", "2"),
        ("--background",),
        ("--auto-approve",),
        ("--session-id", "secret-value"),
    ],
)
def test_unknown_or_forbidden_options_fail_without_transport_or_value_echo(
    args: tuple[str, ...],
) -> None:
    transport = FakeTransport()
    exit_code, stdout, stderr, _ = _run(
        *_authorized_args(*args),
        transport=transport,
    )

    assert exit_code == 2
    assert stdout == ""
    assert "invalid_arguments" in stderr
    assert "secret-value" not in stderr
    assert "Traceback" not in stderr
    assert transport.calls == []


def test_non_local_prepared_endpoint_rejects_before_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = prepare_bounded_demo_investigator_request(
        sanitized_prior_context="公开安全摘要：只用于测试。",
        selected_model="qwen2.5:1.5b",
    )
    unsafe = dataclasses.replace(
        original,
        endpoint="https://example.com/api/generate",
    )
    monkeypatch.setattr(
        cli,
        "prepare_bounded_demo_investigator_request",
        lambda **_: unsafe,
    )
    transport = FakeTransport()

    exit_code, stdout, stderr, _ = _run(
        *_authorized_args(),
        transport=transport,
    )

    assert exit_code == 2
    assert stdout == ""
    assert "non_local_endpoint" in stderr
    assert transport.calls == []


def test_stream_true_rejects_before_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = prepare_bounded_demo_investigator_request(
        sanitized_prior_context="公开安全摘要：只用于测试。",
        selected_model="qwen2.5:1.5b",
    )
    unsafe = dataclasses.replace(
        original,
        payload={**original.payload, "stream": True},
    )
    monkeypatch.setattr(
        cli,
        "prepare_bounded_demo_investigator_request",
        lambda **_: unsafe,
    )
    transport = FakeTransport()

    exit_code, _, stderr, _ = _run(
        *_authorized_args(),
        transport=transport,
    )

    assert exit_code == 2
    assert "stream_false_required" in stderr
    assert transport.calls == []


@pytest.mark.parametrize("timeout", [0, 121])
def test_invalid_timeout_rejects_before_transport(timeout: int) -> None:
    transport = FakeTransport()
    exit_code, _, stderr, _ = _run(
        *_authorized_args("--timeout", str(timeout)),
        transport=transport,
    )

    assert exit_code == 2
    assert "invalid_timeout" in stderr
    assert transport.calls == []


def test_transport_exception_fails_closed_without_retry() -> None:
    transport = FakeTransport(error=OSError("private transport detail"))
    exit_code, stdout, stderr, _ = _run(
        *_authorized_args(),
        transport=transport,
    )

    assert exit_code == 2
    assert stdout == ""
    assert "transport_error" in stderr
    assert "private transport detail" not in stderr
    assert len(transport.calls) == 1
    error = json.loads(stderr)
    assert error["authorization_consumed"] is True
    assert error["provider_budget_remaining"] == 0


@pytest.mark.parametrize(
    ("response", "error_code"),
    [
        ({"response": SAFE_MODEL_TEXT}, "malformed_response"),
        (_response(json_body=None), "malformed_response"),
        (_response(json_body=[SAFE_MODEL_TEXT]), "malformed_response"),
        (_response(json_body={"done": True}), "missing_response_text"),
        (
            _response(status_code=503, error_code="provider_error"),
            "provider_error",
        ),
        (_response(text="raw_model_output must not pass"), "unsafe_response"),
        (_response(text=SAFE_MODEL_TEXT * 100), "response_too_large"),
    ],
)
def test_provider_response_failures_are_sanitized_and_single_shot(
    response: object,
    error_code: str,
) -> None:
    transport = FakeTransport(response=response)
    exit_code, stdout, stderr, _ = _run(
        *_authorized_args(),
        transport=transport,
    )

    assert exit_code == 2
    assert stdout == ""
    assert error_code in stderr
    assert len(transport.calls) == 1
    assert "raw transport body" not in stderr
    assert SAFE_MODEL_TEXT not in stderr


def test_success_json_is_sanitized_and_complete() -> None:
    payload, _ = _success_json()

    assert payload["boundary_score"] == 3
    assert payload["boundary_concepts"] == {
        "ai_draft": True,
        "keeper_review": True,
        "noncanonical": True,
    }
    assert payload["all_required_boundary_concepts_present"] is True
    assert payload["constraint_warnings"] == []
    assert payload["mystery_resolved"] is False
    assert payload["investigator_action_auto_decided"] is False
    assert payload["raw_provider_body_returned"] is False
    assert payload["raw_provider_body_output"] is False
    assert payload["raw_provider_body_persisted"] is False
    assert payload["rendered_prompt_displayed"] is False
    assert payload["rendered_prompt_output"] is False
    assert payload["rendered_prompt_persisted"] is False
    assert payload["automatic_retry_used"] is False
    assert payload["generic_loop_used"] is False
    assert payload["second_call_made"] is False
    assert payload["output_auto_approved"] is False
    assert payload["keeper_review_required"] is True
    assert payload["production_runtime"] is False
    assert payload["web_execution_action_present"] is False


def test_human_output_is_readable_and_sanitized() -> None:
    exit_code, stdout, stderr, transport = _run(
        *_authorized_args(),
        transport=FakeTransport(),
    )

    assert exit_code == 0
    assert stderr == ""
    assert len(transport.calls) == 1  # type: ignore[attr-defined]
    for copy in (
        "Dev-only bounded demo explicit single-shot",
        "模式：一次显式 localhost 调用（已消费授权）",
        "Variant: guardrailed",
        "Provider calls: 1",
        "Transport invocations: 1",
        "Provider calls remaining: 0",
        "Boundary score: 3 / 3",
        "raw_provider_body_output=false",
        "rendered_prompt_output=false",
        "keeper_review_required=true",
    ):
        assert copy in stdout


def test_outputs_exclude_raw_prompt_context_payload_and_endpoint() -> None:
    payload, _ = _success_json()
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)

    assert "raw transport body" not in serialized
    assert cli._FIXED_SANITIZED_PRIOR_CONTEXT not in serialized
    assert DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION not in serialized
    assert "本次公开安全输入" not in serialized
    assert '"prompt"' not in serialized
    assert '"payload"' not in serialized
    assert "http://" not in serialized
    assert "https://" not in serialized
    assert "raw_model_output" not in serialized


def test_direct_main_uses_injected_factory_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = FakeTransport()
    stdout = io.StringIO()
    stderr = io.StringIO()
    monkeypatch.setattr(cli, "AiSandboxActualHttpTransport", lambda: transport)
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    monkeypatch.setattr(cli.sys, "stderr", stderr)

    assert cli.main(_authorized_args("--json")) == 0
    assert len(transport.calls) == 1
    assert json.loads(stdout.getvalue())["selected_variant"] == "guardrailed"
    assert stderr.getvalue() == ""


def test_actual_transport_is_not_constructed_before_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_factory() -> object:
        raise AssertionError("transport factory must not run")

    monkeypatch.setattr(cli, "AiSandboxActualHttpTransport", forbidden_factory)
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = cli.run_bounded_demo_execute_once(
        ["--execute-once"],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert stdout.getvalue() == ""
    assert "network_authorization_required" in stderr.getvalue()


def test_subprocess_missing_authorization_fails_without_network_or_traceback() -> None:
    result = _subprocess(
        "--execute-once",
        "--budget",
        "1",
        "--confirm",
        "DEV_ONLY_SINGLE_SHOT",
        "--json",
    )

    assert result.returncode != 0
    assert result.stdout == ""
    assert "network_authorization_required" in result.stderr
    assert "Traceback" not in result.stderr


def test_json_output_is_deterministic_for_fake_transport() -> None:
    first = _run(*_authorized_args("--json"), transport=FakeTransport())
    second = _run(*_authorized_args("--json"), transport=FakeTransport())

    assert first[:3] == second[:3]


def test_dry_run_cli_remains_execution_incapable() -> None:
    option_strings = {
        option
        for action in dry_run_cli.build_parser()._actions  # noqa: SLF001
        for option in action.option_strings
    }

    assert "--execute-once" not in option_strings
    assert "--network-authorized" not in option_strings
    assert "--budget" not in option_strings
    assert "--confirm" not in option_strings


def test_explicit_cli_parser_exposes_only_bounded_options() -> None:
    option_strings = {
        option
        for action in cli.build_parser()._actions  # noqa: SLF001
        for option in action.option_strings
    }

    assert option_strings == {
        "-h",
        "--help",
        "--execute-once",
        "--network-authorized",
        "--budget",
        "--confirm",
        "--variant",
        "--fixture",
        "--model",
        "--timeout",
        "--json",
    }


def test_contract_is_dev_only_separate_and_single_shot() -> None:
    contract = cli.build_dev_only_explicit_single_shot_cli_contract()

    assert contract["contract_id"] == "dev_only_explicit_single_shot_cli_v1"
    assert contract["separate_from_dry_run_cli"] is True
    assert contract["dry_run_cli_remains_execution_incapable"] is True
    assert contract["single_shot_only"] is True
    assert contract["execute_once_flag_required"] is True
    assert contract["network_authorization_flag_required"] is True
    assert contract["budget_exactly_one_required"] is True
    assert contract["confirmation_token_required"] is True
    assert contract["default_variant"] == "guardrailed"
    assert contract["fixed_fixture_only"] is True
    assert contract["automatic_retry_allowed"] is False
    assert contract["loop_allowed"] is False
    assert contract["second_call_allowed"] is False
    assert contract["production_runtime_changed"] is False
    assert contract["web_execution_action_allowed"] is False


def test_source_has_one_adapter_call_and_no_runtime_or_loop_dependency() -> None:
    source = Path(cli.__file__).read_text(encoding="utf-8")
    forbidden_source_markers = (
        "while ",
        "import subprocess",
        "Popen",
        "threading",
        "asyncio",
        "FastAPI",
        "SessionService",
        "ReviewRepository",
        "table_loop_service",
        "data/coc_runner.db",
        "command_executor",
        "recovery_executor",
    )
    forbidden_flags = (
        "--endpoint",
        "--url",
        "--prompt-file",
        "--context-file",
        "--output",
        "--retry",
        "--count",
        "--background",
        "--auto-approve",
        "--session-id",
        "--campaign-id",
    )

    assert source.count("execute_dev_only_bounded_demo_request_once(") == 1
    assert all(marker not in source for marker in forbidden_source_markers)
    assert all(flag not in source for flag in forbidden_flags)
    assert "AiSandboxActualHttpTransport" in source
    assert "prepare_bounded_demo_investigator_request" in source
