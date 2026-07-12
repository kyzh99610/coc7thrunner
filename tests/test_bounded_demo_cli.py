from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunHttpResponse,
)
from coc_runner.cli import ai_sandbox_bounded_demo_dry_run as legacy_inspect
from coc_runner.cli import ai_sandbox_bounded_demo_execute_once as legacy_execute
from coc_runner.cli import bounded_demo as cli


ROOT = Path(__file__).resolve().parents[1]
MODULE = "coc_runner.cli.bounded_demo"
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


def _execute_args(*extra: str) -> list[str]:
    return [
        "execute-once",
        "--authorize-localhost",
        "--budget",
        "1",
        "--confirm",
        "DEV_ONLY_SINGLE_SHOT",
        *extra,
    ]


def _run(
    *args: str,
    transport: object | None = None,
) -> tuple[int, str, str, object]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    selected_transport = transport or FakeTransport()
    exit_code = cli.run_bounded_demo_cli(
        list(args),
        stdout=stdout,
        stderr=stderr,
        transport=selected_transport,  # type: ignore[arg-type]
    )
    return exit_code, stdout.getvalue(), stderr.getvalue(), selected_transport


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
        timeout=30,
    )


def test_top_level_help_is_chinese_first_and_shows_short_commands() -> None:
    result = _subprocess("--help")

    assert result.returncode == 0
    assert result.stderr == ""
    assert "中文优先" in result.stdout
    assert "用法:" in result.stdout
    assert "可用操作:" in result.stdout
    assert "选项:" in result.stdout
    assert "显示帮助并退出" in result.stdout
    assert "show this help message" not in result.stdout
    assert "inspect" in result.stdout
    assert "execute-once" in result.stdout
    assert cli.INSPECT_COMMAND in result.stdout
    assert cli.EXECUTE_COMMAND in result.stdout
    assert "不会自动启动 Ollama" in result.stdout


@pytest.mark.parametrize(
    ("subcommand", "required_copy"),
    [
        ("inspect", "不会创建 transport"),
        ("execute-once", "预算恰好为 1"),
    ],
)
def test_subcommand_help_is_chinese_first(
    subcommand: str,
    required_copy: str,
) -> None:
    result = _subprocess(subcommand, "--help")

    assert result.returncode == 0
    assert result.stderr == ""
    assert required_copy in result.stdout
    assert "--variant" in result.stdout
    assert "--fixture" in result.stdout
    assert "--model" in result.stdout


def test_missing_command_returns_actionable_human_error() -> None:
    exit_code, stdout, stderr, transport = _run()

    assert exit_code == cli.EXIT_USAGE_ERROR
    assert stdout == ""
    assert "尚未选择操作" in stderr
    assert "发生了什么" in stderr
    assert "安全边界" in stderr
    assert "下一步" in stderr
    assert "bounded_demo_command_required" in stderr
    assert transport.calls == []  # type: ignore[attr-defined]


def test_inspect_human_output_is_chinese_and_network_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_execute(*args: object, **kwargs: object) -> int:
        raise AssertionError("inspect must not invoke execute delegate")

    monkeypatch.setattr(cli, "run_bounded_demo_execute_once", forbidden_execute)
    exit_code, stdout, stderr, transport = _run("inspect")

    assert exit_code == 0
    assert stderr == ""
    assert "Bounded Demo 检查完成" in stdout
    assert "状态：零网络" in stdout
    assert "当前 Prompt variant：guardrailed" in stdout
    assert "Prompt 内边界提示：" in stdout
    assert "执行安全边界：结果不自动批准，始终需要 Keeper 审查" in stdout
    assert "网络调用：0" in stdout
    assert "Provider budget 消费：0" in stdout
    assert f"{cli.EXECUTE_COMMAND} --variant guardrailed" in stdout
    assert transport.calls == []  # type: ignore[attr-defined]


def test_inspect_json_is_safe_and_deterministic() -> None:
    first = _run("inspect", "--json")
    second = _run("inspect", "--json")

    assert first[:3] == second[:3]
    assert first[0] == 0
    assert first[2] == ""
    payload = json.loads(first[1])
    assert payload["entrypoint"] == "bounded_demo"
    assert payload["operator_subcommand"] == "inspect"
    assert payload["selected_variant"] == "guardrailed"
    assert payload["provider_call_performed"] is False
    assert payload["transport_invocation_performed"] is False
    assert payload["provider_budget_consumed"] == 0
    assert payload["next_command"].startswith(cli.EXECUTE_COMMAND)
    assert "--variant guardrailed" in payload["next_command"]
    assert "--fixture original-demo" in payload["next_command"]
    assert "--model qwen2.5:1.5b" in payload["next_command"]
    assert payload["operator_next_step"] == payload["next_command"]
    assert payload["keeper_review_required"] is True
    assert payload["output_auto_approved"] is False
    assert payload["raw_provider_body_persisted"] is False
    assert payload["rendered_prompt_persisted"] is False
    assert '"prompt"' not in first[1]
    assert "http://" not in first[1]


def test_inspect_next_command_preserves_explicit_safe_selection() -> None:
    exit_code, stdout, stderr, transport = _run(
        "inspect",
        "--variant",
        "baseline",
        "--model",
        "qwen2.5:7b",
    )

    assert exit_code == 0
    assert stderr == ""
    assert "当前 Prompt variant：baseline" in stdout
    assert "默认 prompt：baseline" not in stdout
    assert "Keeper 审查=否" in stdout
    assert "执行安全边界：结果不自动批准，始终需要 Keeper 审查" in stdout
    assert (
        f"{cli.EXECUTE_COMMAND} --variant baseline "
        "--fixture original-demo --model qwen2.5:7b"
    ) in stdout
    assert transport.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("args", "error_code", "copy"),
    [
        (("inspect", "--variant", "unknown"), "variant_unsupported", "不支持这个 prompt variant"),
        (("inspect", "--fixture", "unknown"), "fixture_unsupported", "不支持这个 fixture"),
        (("inspect", "--model", "bad model"), "model_label_invalid", "模型标签格式无效"),
    ],
)
def test_inspect_expected_errors_are_specific_and_do_not_echo_values(
    args: tuple[str, ...],
    error_code: str,
    copy: str,
) -> None:
    exit_code, stdout, stderr, transport = _run(*args)

    assert exit_code == cli.EXIT_USAGE_ERROR
    assert stdout == ""
    assert error_code in stderr
    assert copy in stderr
    assert "unknown" not in stderr
    assert "bad model" not in stderr
    assert "Traceback" not in stderr
    assert transport.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("args", "error_code", "copy"),
    [
        (
            ("execute-once", "--budget", "1", "--confirm", "DEV_ONLY_SINGLE_SHOT"),
            "network_authorization_required",
            "尚未授权 localhost 调用",
        ),
        (
            (
                "execute-once",
                "--authorize-localhost",
                "--confirm",
                "DEV_ONLY_SINGLE_SHOT",
            ),
            "budget_must_equal_one",
            "调用预算必须恰好为 1",
        ),
        (
            (
                "execute-once",
                "--authorize-localhost",
                "--budget",
                "2",
                "--confirm",
                "DEV_ONLY_SINGLE_SHOT",
            ),
            "budget_must_equal_one",
            "调用预算必须恰好为 1",
        ),
        (
            (
                "execute-once",
                "--authorize-localhost",
                "--budget",
                "1",
            ),
            "confirmation_required",
            "确认 token 缺失或不匹配",
        ),
        (
            (*_execute_args(), "--timeout", "0"),
            "timeout_invalid",
            "超时时间不在允许范围",
        ),
        (
            (*_execute_args(), "--timeout", "abc"),
            "timeout_invalid",
            "超时时间不在允许范围",
        ),
    ],
)
def test_execute_preflight_errors_stop_before_transport(
    args: tuple[str, ...],
    error_code: str,
    copy: str,
) -> None:
    exit_code, stdout, stderr, transport = _run(*args)

    assert exit_code == cli.EXIT_USAGE_ERROR
    assert stdout == ""
    assert error_code in stderr
    assert copy in stderr
    assert "安全边界" in stderr
    assert "下一步" in stderr
    assert "可复制命令：" in stderr
    assert "Traceback" not in stderr
    assert transport.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "args",
    [
        ("inspect", "--endpoint", "secret-value"),
        ("inspect", "--context-file", "secret-value"),
        ("execute-once", "--output", "secret-value"),
        ("execute-once", "--retry", "3"),
        ("execute-once", "--background"),
    ],
)
def test_forbidden_options_fail_without_echo_or_transport(
    args: tuple[str, ...],
) -> None:
    exit_code, stdout, stderr, transport = _run(*args)

    assert exit_code == cli.EXIT_USAGE_ERROR
    assert stdout == ""
    assert "bounded_demo_invalid_arguments" in stderr
    assert "secret-value" not in stderr
    assert "Traceback" not in stderr
    assert transport.calls == []  # type: ignore[attr-defined]


def test_execute_fake_transport_succeeds_once_with_chinese_summary() -> None:
    exit_code, stdout, stderr, transport = _run(*_execute_args())

    assert exit_code == 0
    assert stderr == ""
    assert len(transport.calls) == 1  # type: ignore[attr-defined]
    assert "Bounded Demo 单次执行完成" in stdout
    assert "Provider 调用：1" in stdout
    assert "Transport 调用：1" in stdout
    assert "Boundary score：3 / 3" in stdout
    assert "Retry：0 · Loop：0 · 第二次调用：0" in stdout
    assert "Raw provider body：未输出、未保存" in stdout
    assert "结果状态：未自动批准，仍需 Keeper 审查" in stdout
    assert "raw transport body" not in stdout


def test_execute_json_preserves_sanitized_single_shot_contract() -> None:
    exit_code, stdout, stderr, transport = _run(
        *_execute_args("--json"),
    )

    assert exit_code == 0
    assert stderr == ""
    assert len(transport.calls) == 1  # type: ignore[attr-defined]
    payload = json.loads(stdout)
    assert payload["entrypoint"] == "bounded_demo"
    assert payload["operator_subcommand"] == "execute-once"
    assert payload["provider_call_count"] == 1
    assert payload["transport_invocation_count"] == 1
    assert payload["provider_calls_remaining"] == 0
    assert payload["authorization_consumed"] is True
    assert payload["boundary_score"] == 3
    assert payload["automatic_retry_used"] is False
    assert payload["generic_loop_used"] is False
    assert payload["second_call_made"] is False
    assert payload["raw_provider_body_output"] is False
    assert payload["raw_provider_body_persisted"] is False
    assert payload["rendered_prompt_output"] is False
    assert payload["rendered_prompt_persisted"] is False
    assert payload["output_auto_approved"] is False
    assert payload["keeper_review_required"] is True
    assert "raw transport body" not in stdout
    assert '"prompt"' not in stdout
    assert "http://" not in stdout


@pytest.mark.parametrize(
    ("response", "expected_code", "expected_exit", "expected_copy"),
    [
        (
            _response(json_body=None),
            "response_malformed",
            cli.EXIT_RESPONSE_REJECTED,
            "provider 响应结构无效",
        ),
        (
            _response(json_body={"done": True}),
            "response_text_missing",
            cli.EXIT_RESPONSE_REJECTED,
            "provider 响应缺少文本",
        ),
        (
            _response(text="raw_model_output must stop"),
            "response_unsafe",
            cli.EXIT_RESPONSE_REJECTED,
            "provider 响应触发安全停止",
        ),
        (
            _response(text=SAFE_MODEL_TEXT * 100),
            "response_too_large",
            cli.EXIT_RESPONSE_REJECTED,
            "provider 响应超过大小上限",
        ),
        (
            _response(status_code=404, error_code="provider_error"),
            "local_provider_rejected",
            cli.EXIT_PROVIDER_ERROR,
            "本地 Ollama 不可用或拒绝了请求",
        ),
        (
            _response(status_code=200, json_body=None, error_code="invalid_json"),
            "response_malformed",
            cli.EXIT_RESPONSE_REJECTED,
            "provider 响应结构无效",
        ),
        (
            _response(
                status_code=599,
                json_body=None,
                error_code="response_too_large",
            ),
            "response_too_large",
            cli.EXIT_RESPONSE_REJECTED,
            "provider 响应超过大小上限",
        ),
    ],
)
def test_provider_failures_have_chinese_guidance_and_stable_exit_codes(
    response: AiSandboxLiveDryRunHttpResponse,
    expected_code: str,
    expected_exit: int,
    expected_copy: str,
) -> None:
    transport = FakeTransport(response=response)
    exit_code, stdout, stderr, _ = _run(
        *_execute_args(),
        transport=transport,
    )

    assert exit_code == expected_exit
    assert stdout == ""
    assert expected_code in stderr
    assert expected_copy in stderr
    assert "安全边界" in stderr
    assert "下一步" in stderr
    assert "Traceback" not in stderr
    assert "raw transport body" not in stderr
    assert SAFE_MODEL_TEXT not in stderr
    assert len(transport.calls) == 1


def test_transport_exception_reports_local_failure_without_retry() -> None:
    transport = FakeTransport(error=OSError("private transport detail"))
    exit_code, stdout, stderr, _ = _run(
        *_execute_args(),
        transport=transport,
    )

    assert exit_code == cli.EXIT_PROVIDER_ERROR
    assert stdout == ""
    assert "bounded_demo_local_transport_failed" in stderr
    assert "不会 retry、loop 或发起第二次调用" in stderr
    assert "private transport detail" not in stderr
    assert len(transport.calls) == 1


def test_json_error_is_structured_safe_and_reports_consumed_authorization() -> None:
    transport = FakeTransport(error=TimeoutError("private timeout detail"))
    exit_code, stdout, stderr, _ = _run(
        *_execute_args("--json"),
        transport=transport,
    )

    assert exit_code == cli.EXIT_PROVIDER_ERROR
    assert stdout == ""
    payload = json.loads(stderr)
    assert payload["ok"] is False
    assert payload["error_code"] == "bounded_demo_local_transport_failed"
    assert payload["exit_code"] == cli.EXIT_PROVIDER_ERROR
    assert payload["authorization_consumed"] is True
    assert payload["provider_budget_remaining"] == 0
    assert payload["raw_provider_body_output"] is False
    assert payload["raw_provider_body_persisted"] is False
    assert payload["rendered_prompt_output"] is False
    assert payload["rendered_prompt_persisted"] is False
    assert payload["traceback_included"] is False
    assert payload["next_command"] is None
    assert "private timeout detail" not in stderr


def test_json_preflight_error_has_stable_copyable_next_command() -> None:
    exit_code, stdout, stderr, transport = _run(
        "execute-once",
        "--budget",
        "1",
        "--confirm",
        "DEV_ONLY_SINGLE_SHOT",
        "--variant",
        "baseline",
        "--model",
        "qwen2.5:7b",
        "--json",
    )

    assert exit_code == cli.EXIT_USAGE_ERROR
    assert stdout == ""
    payload = json.loads(stderr)
    assert payload["error_code"] == "bounded_demo_network_authorization_required"
    assert payload["next_command"].startswith(cli.EXECUTE_COMMAND)
    assert "--variant baseline" in payload["next_command"]
    assert "--fixture original-demo" in payload["next_command"]
    assert "--model qwen2.5:7b" in payload["next_command"]
    assert payload["next_step_zh"] == (
        "修正上述 preflight 条件后，使用下方命令重新运行。"
    )
    assert cli.EXECUTE_COMMAND not in payload["next_step_zh"]
    assert "`" not in payload["next_command"]
    assert transport.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("legacy_code", "expected_code", "expected_copy"),
    [
        ("bounded_demo_dry_run_prompt_missing", "prompt_missing", "内置 prompt 文件缺失"),
        ("bounded_demo_dry_run_prompt_invalid_utf8", "prompt_invalid_utf8", "内置 prompt 不是有效 UTF-8"),
        ("bounded_demo_execute_once_unsafe_prepared_request", "raw_private_marker_rejected", "请求包含 raw/private marker"),
    ],
)
def test_legacy_error_codes_map_to_operator_guidance(
    monkeypatch: pytest.MonkeyPatch,
    legacy_code: str,
    expected_code: str,
    expected_copy: str,
) -> None:
    def fake_delegate(
        argv: object,
        *,
        stdout: io.StringIO,
        stderr: io.StringIO,
        **kwargs: object,
    ) -> int:
        del argv, stdout, kwargs
        stderr.write(json.dumps({"code": legacy_code, "ok": False}))
        return 2

    if legacy_code.startswith("bounded_demo_dry_run"):
        monkeypatch.setattr(cli, "run_bounded_demo_dry_run", fake_delegate)
        args = ["inspect"]
    else:
        monkeypatch.setattr(cli, "run_bounded_demo_execute_once", fake_delegate)
        args = _execute_args()

    exit_code, stdout, stderr, transport = _run(*args)

    assert exit_code == cli.EXIT_USAGE_ERROR
    assert stdout == ""
    assert expected_code in stderr
    assert expected_copy in stderr
    assert transport.calls == []  # type: ignore[attr-defined]


def test_unexpected_delegate_failure_is_fail_closed_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_delegate(*args: object, **kwargs: object) -> int:
        raise RuntimeError("private internal detail")

    monkeypatch.setattr(cli, "run_bounded_demo_dry_run", broken_delegate)
    exit_code, stdout, stderr, transport = _run("inspect")

    assert exit_code == cli.EXIT_INTERNAL_ERROR
    assert stdout == ""
    assert "bounded_demo_unexpected_failure" in stderr
    assert "private internal detail" not in stderr
    assert "Traceback" not in stderr
    assert transport.calls == []  # type: ignore[attr-defined]


def test_module_subprocess_inspect_is_network_free_and_chinese() -> None:
    result = _subprocess("inspect")

    assert result.returncode == 0
    assert result.stderr == ""
    assert "Bounded Demo 检查完成" in result.stdout
    assert "网络调用：0" in result.stdout
    assert "Rendered prompt：未显示、未保存" in result.stdout


def test_module_subprocess_expected_error_has_no_traceback() -> None:
    result = _subprocess(
        "execute-once",
        "--budget",
        "1",
        "--confirm",
        "DEV_ONLY_SINGLE_SHOT",
    )

    assert result.returncode == cli.EXIT_USAGE_ERROR
    assert result.stdout == ""
    assert "尚未授权 localhost 调用" in result.stderr
    assert "Traceback" not in result.stderr


def test_legacy_entrypoints_remain_compatible() -> None:
    inspect_stdout = io.StringIO()
    inspect_stderr = io.StringIO()
    assert legacy_inspect.run_bounded_demo_dry_run(
        ["--json"],
        stdout=inspect_stdout,
        stderr=inspect_stderr,
    ) == 0
    assert json.loads(inspect_stdout.getvalue())["mode"] == "dry_run"
    assert inspect_stderr.getvalue() == ""

    execute_stdout = io.StringIO()
    execute_stderr = io.StringIO()
    transport = FakeTransport()
    assert legacy_execute.run_bounded_demo_execute_once(
        [
            "--execute-once",
            "--network-authorized",
            "--budget",
            "1",
            "--confirm",
            "DEV_ONLY_SINGLE_SHOT",
            "--json",
        ],
        stdout=execute_stdout,
        stderr=execute_stderr,
        transport=transport,
    ) == 0
    assert json.loads(execute_stdout.getvalue())["provider_call_count"] == 1
    assert execute_stderr.getvalue() == ""
    assert len(transport.calls) == 1


def test_parser_exposes_no_arbitrary_input_or_retry_surface() -> None:
    parser = cli.build_parser()
    option_strings = {
        option
        for action in parser._actions  # noqa: SLF001
        for option in action.option_strings
    }
    subparser_action = next(
        action
        for action in parser._actions  # noqa: SLF001
        if isinstance(action, pytest.importorskip("argparse")._SubParsersAction)
    )
    for subparser in subparser_action.choices.values():
        option_strings.update(
            option
            for action in subparser._actions  # noqa: SLF001
            for option in action.option_strings
        )

    forbidden = {
        "--endpoint",
        "--url",
        "--prompt-file",
        "--context-file",
        "--stdin",
        "--output",
        "--retry",
        "--count",
        "--background",
        "--auto-approve",
        "--session-id",
        "--campaign-id",
    }
    assert forbidden.isdisjoint(option_strings)
    assert "--authorize-localhost" in option_strings
    assert "--budget" in option_strings
    assert "--confirm" in option_strings


def test_source_has_no_runtime_loop_or_production_dependency() -> None:
    source = Path(cli.__file__).read_text(encoding="utf-8")
    forbidden_markers = (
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

    assert all(marker not in source for marker in forbidden_markers)
    assert "run_bounded_demo_dry_run" in source
    assert "run_bounded_demo_execute_once" in source
    assert "AiSandboxActualHttpTransport" not in source


def test_readme_documents_short_commands_and_legacy_compatibility() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "## Inspect Or Execute The Bounded Demo" in readme
    assert "coc_runner.cli.bounded_demo inspect" in readme
    assert "coc_runner.cli.bounded_demo execute-once" in readme
    assert "--authorize-localhost" in readme
    assert "--budget 1" in readme
    assert "DEV_ONLY_SINGLE_SHOT" in readme
    assert "不会创建" in readme
    assert "不会自动启动 Ollama" in readme
    assert "`next_command`" in readme
    assert "原有 `ai_sandbox_bounded_demo_dry_run`" in readme
