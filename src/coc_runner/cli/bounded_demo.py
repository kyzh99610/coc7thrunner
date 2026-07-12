from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TextIO

from coc_runner.application.ai_sandbox_bounded_demo_single_shot_execution import (
    DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS,
    SingleShotExecutionTransport,
)
from coc_runner.cli.ai_sandbox_bounded_demo_dry_run import (
    DEFAULT_FIXTURE,
    DEFAULT_MODEL,
    run_bounded_demo_dry_run,
)
from coc_runner.cli.ai_sandbox_bounded_demo_execute_once import (
    CONFIRMATION_TOKEN,
    run_bounded_demo_execute_once,
)


MODULE_COMMAND = (
    r".\.venv\Scripts\python.exe -m coc_runner.cli.bounded_demo"
)
INSPECT_COMMAND = f"{MODULE_COMMAND} inspect"
EXECUTE_COMMAND = (
    f"{MODULE_COMMAND} execute-once --authorize-localhost --budget 1 "
    f"--confirm {CONFIRMATION_TOKEN}"
)

EXIT_INTERNAL_ERROR = 1
EXIT_USAGE_ERROR = 2
EXIT_PROVIDER_ERROR = 3
EXIT_RESPONSE_REJECTED = 4

_SUPPORTED_VARIANTS = ("baseline", "guardrailed")
_SUPPORTED_FIXTURES = (DEFAULT_FIXTURE,)
_SAFE_MODEL_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


class _ArgumentFailure(ValueError):
    pass


class _ChineseArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        del message
        raise _ArgumentFailure("unsupported arguments")

    def format_help(self) -> str:
        return (
            super()
            .format_help()
            .replace("usage:", "用法:", 1)
            .replace("positional arguments:", "可用操作:")
            .replace("options:", "选项:")
        )


@dataclass(frozen=True, slots=True)
class OperatorErrorSpec:
    code: str
    title_zh: str
    reason_zh: str
    boundary_zh: str
    next_step_zh: str
    exit_code: int
    next_command: str | None = None


def _spec(
    code: str,
    title: str,
    reason: str,
    boundary: str,
    next_step: str,
    exit_code: int = EXIT_USAGE_ERROR,
    *,
    next_command: str | None = None,
) -> OperatorErrorSpec:
    return OperatorErrorSpec(
        code=code,
        title_zh=title,
        reason_zh=reason,
        boundary_zh=boundary,
        next_step_zh=next_step,
        exit_code=exit_code,
        next_command=next_command,
    )


_ERROR_SPECS: dict[str, OperatorErrorSpec] = {
    "missing_command": _spec(
        "bounded_demo_command_required",
        "尚未选择操作",
        "需要明确选择 inspect 或 execute-once。",
        "CLI 不会根据环境自动猜测是否应调用 provider。",
        f"先运行 `{INSPECT_COMMAND}`；查看全部选项可运行 `{MODULE_COMMAND} --help`。",
        next_command=INSPECT_COMMAND,
    ),
    "invalid_arguments": _spec(
        "bounded_demo_invalid_arguments",
        "命令参数无法识别",
        "参数缺失、格式错误，或包含本 CLI 不支持的选项。",
        "不接受任意 endpoint、prompt、context、stdin、output file、retry 或循环参数。",
        f"运行 `{MODULE_COMMAND} --help` 或对应子命令的 `--help`。",
        next_command=f"{MODULE_COMMAND} --help",
    ),
    "unsupported_variant": _spec(
        "bounded_demo_variant_unsupported",
        "不支持这个 prompt variant",
        "当前只保留 baseline 与 guardrailed 两个确定性 selector。",
        "未知 variant 会被拒绝，不会静默 fallback，也不会创建 transport。",
        f"运行 `{INSPECT_COMMAND} --variant guardrailed`。",
        next_command=f"{INSPECT_COMMAND} --variant guardrailed",
    ),
    "unsupported_fixture": _spec(
        "bounded_demo_fixture_unsupported",
        "不支持这个 fixture",
        "当前短入口只允许内置 original-demo 公开安全 fixture。",
        "CLI 不接受任意场景文件、context file 或 stdin。",
        f"运行 `{INSPECT_COMMAND} --fixture {DEFAULT_FIXTURE}`。",
        next_command=f"{INSPECT_COMMAND} --fixture {DEFAULT_FIXTURE}",
    ),
    "invalid_model": _spec(
        "bounded_demo_model_label_invalid",
        "模型标签格式无效",
        "模型标签必须是简短的本地 Ollama 标识，不得包含空白或控制字符。",
        "CLI 不会下载模型，也不会把无效标签传给 provider。",
        f"先运行 `{INSPECT_COMMAND} --model {DEFAULT_MODEL}`。",
        next_command=f"{INSPECT_COMMAND} --model {DEFAULT_MODEL}",
    ),
    "network_authorization_required": _spec(
        "bounded_demo_network_authorization_required",
        "尚未授权 localhost 调用",
        "execute-once 必须显式提供 --authorize-localhost。",
        "没有明确网络授权时，CLI 会在创建 transport 前停止。",
        f"确认本地服务后运行 `{EXECUTE_COMMAND}`。",
        next_command=EXECUTE_COMMAND,
    ),
    "invalid_call_budget": _spec(
        "bounded_demo_budget_must_equal_one",
        "调用预算必须恰好为 1",
        "execute-once 不接受缺失、0、负数或大于 1 的预算。",
        "预算不能默认、累计或隐式扩展；同一授权只允许一次调用。",
        f"使用 `--budget 1`，完整示例：`{EXECUTE_COMMAND}`。",
        next_command=EXECUTE_COMMAND,
    ),
    "confirmation_required": _spec(
        "bounded_demo_confirmation_required",
        "确认 token 缺失或不匹配",
        f"必须明确输入固定确认 token {CONFIRMATION_TOKEN}。",
        "CLI 不提供自动确认，也不会从环境变量或配置文件补全 token。",
        f"完整示例：`{EXECUTE_COMMAND}`。",
        next_command=EXECUTE_COMMAND,
    ),
    "invalid_timeout": _spec(
        "bounded_demo_timeout_invalid",
        "超时时间不在允许范围",
        "timeout 必须是 1 到 120 秒之间的整数。",
        "有界 timeout 不会转化为自动 retry。",
        f"运行 `{EXECUTE_COMMAND} --timeout {DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS}`。",
        next_command=(
            f"{EXECUTE_COMMAND} --timeout {DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS}"
        ),
    ),
    "prompt_missing": _spec(
        "bounded_demo_prompt_missing",
        "内置 prompt 文件缺失",
        "selector 找不到仓库内要求的 bounded-demo prompt。",
        "缺失 prompt 时必须 fail closed，不能使用隐藏 fallback 或内联替代。",
        "恢复仓库中的 prompt 文件后先重新运行 inspect。",
    ),
    "prompt_invalid_utf8": _spec(
        "bounded_demo_prompt_invalid_utf8",
        "内置 prompt 不是有效 UTF-8",
        "prompt 文件无法按项目约定安全读取。",
        "CLI 不会猜测编码，也不会发送损坏文本。",
        "将 prompt 恢复为 UTF-8 后先重新运行 inspect。",
    ),
    "preparation_failed": _spec(
        "bounded_demo_preparation_failed",
        "请求准备未通过",
        "固定 fixture、selector 或安全 payload 的一致性检查失败。",
        "准备失败不会调用 transport，也不会消费 provider budget。",
        f"先运行 `{INSPECT_COMMAND} --json` 查看公开安全 metadata。",
    ),
    "invalid_prepared_request": _spec(
        "bounded_demo_prepared_request_invalid",
        "准备结果不符合执行契约",
        "prompt、model 或 payload metadata 未通过一致性校验。",
        "执行器只接受由受限 preparation layer 产生的请求。",
        f"重新运行 `{INSPECT_COMMAND}`；不要手工构造请求。",
    ),
    "non_local_endpoint": _spec(
        "bounded_demo_non_local_endpoint_rejected",
        "拒绝非 localhost endpoint",
        "准备结果指向了本机之外的地址。",
        "bounded-demo execute-once 永远只允许 localhost Ollama。",
        "停止执行并检查本地配置；本 CLI 不接受 --endpoint 或 --url。",
    ),
    "stream_false_required": _spec(
        "bounded_demo_streaming_rejected",
        "拒绝流式 provider 请求",
        "固定执行契约要求 stream=false。",
        "单次响应必须在有界大小内完整校验后才能生成 sanitized result。",
        "重新运行 inspect；不要手工修改 prepared payload。",
    ),
    "unsafe_prepared_request": _spec(
        "bounded_demo_raw_private_marker_rejected",
        "请求包含 raw/private marker",
        "固定公开安全请求被安全扫描拒绝。",
        "raw context、private notes、session JSON 与 secret refs 不得进入 provider 请求。",
        "检查 fixture 与 prompt 来源；不要尝试绕过 marker 扫描。",
    ),
    "production_identifier_rejected": _spec(
        "bounded_demo_production_identifier_rejected",
        "请求包含 production/session 标识",
        "dev-only fixture 不允许携带真实 campaign 或 session identifier。",
        "bounded-demo 与 production campaign state 必须保持隔离。",
        f"回到固定 fixture，并重新运行 `{INSPECT_COMMAND}`。",
    ),
    "authorization_already_consumed": _spec(
        "bounded_demo_authorization_already_consumed",
        "这次授权已经消费",
        "single-shot authorization 不可复用。",
        "CLI 不会自动 retry，也不会使用旧授权发起第二次调用。",
        "如确需再次调用，必须由 operator 重新给予一次明确授权。",
    ),
    "transport_required": _spec(
        "bounded_demo_transport_unavailable",
        "执行 transport 不可用",
        "single-shot adapter 没有收到符合契约的 transport。",
        "inspect 不会创建 transport；execute 也不会切换到隐藏 fallback。",
        "停止执行并检查本地安装，不要改用外部 provider。",
    ),
    "transport_error": _spec(
        "bounded_demo_local_transport_failed",
        "localhost transport 调用失败",
        "本地连接异常、超时，或受控 transport 抛出了错误。",
        "失败后不会 retry、loop 或发起第二次调用；授权预算保持已消费状态。",
        "确认已安装的 Ollama 由 operator 启动且可用，再取得新的单次授权。",
        EXIT_PROVIDER_ERROR,
    ),
    "provider_error": _spec(
        "bounded_demo_local_provider_rejected",
        "本地 Ollama 不可用或拒绝了请求",
        "常见原因是服务未运行、模型标签不存在或 provider 返回非 200。",
        "CLI 不会自动启动、下载模型、重试或切换到外部 provider。",
        f"由 operator 检查 `ollama list` 与本地服务后，再使用模型 `{DEFAULT_MODEL}`。",
        EXIT_PROVIDER_ERROR,
    ),
    "malformed_response": _spec(
        "bounded_demo_response_malformed",
        "provider 响应结构无效",
        "响应不是预期 JSON object，或不符合 Ollama generate shape。",
        "无效正文不会输出或保存，也不会自动批准。",
        "检查本地 endpoint 是否为 Ollama generate；修复后需要新的单次授权。",
        EXIT_RESPONSE_REJECTED,
    ),
    "missing_response_text": _spec(
        "bounded_demo_response_text_missing",
        "provider 响应缺少文本",
        "JSON 中没有可安全提取的 response 字段。",
        "CLI 不会从 raw body 或未知字段猜测模型输出。",
        "检查本地 provider 协议；修复后需要新的单次授权。",
        EXIT_RESPONSE_REJECTED,
    ),
    "unsafe_response": _spec(
        "bounded_demo_response_unsafe",
        "provider 响应触发安全停止",
        "响应中检测到不允许公开输出的 raw/private marker。",
        "原始响应不会显示或持久化，结果不会自动批准。",
        "由 Keeper 检查 prompt 与 fixture；不要继续传播该响应。",
        EXIT_RESPONSE_REJECTED,
    ),
    "response_too_large": _spec(
        "bounded_demo_response_too_large",
        "provider 响应超过大小上限",
        "模型输出超出 single-shot sanitization 的有界长度。",
        "超长响应不会截断后冒充成功，也不会保存 raw body。",
        "缩短本地模型输出配置后，再取得新的单次授权。",
        EXIT_RESPONSE_REJECTED,
    ),
    "unexpected_failure": _spec(
        "bounded_demo_unexpected_failure",
        "CLI 遇到未预期错误",
        "安全编排层无法确认结果契约。",
        "命令已 fail closed；不会输出内部堆栈、raw body 或 rendered prompt。",
        "保留错误代码并运行相关测试；不要通过放宽安全检查绕过。",
        EXIT_INTERNAL_ERROR,
    ),
}


def build_parser() -> argparse.ArgumentParser:
    parser = _ChineseArgumentParser(
        prog=MODULE_COMMAND,
        add_help=False,
        description=(
            "中文优先的 bounded-demo operator CLI。inspect 永远零网络；"
            "execute-once 只有在显式 localhost 授权、一次预算和确认 token 齐全时才会调用一次。"
        ),
        epilog=(
            "示例：\n"
            f"  {INSPECT_COMMAND}\n"
            f"  {EXECUTE_COMMAND}\n\n"
            "旧模块入口继续兼容；本入口不会自动启动 Ollama、下载模型或保存 provider 原文。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_help_argument(parser)
    subparsers = parser.add_subparsers(dest="operator_command", metavar="操作")

    inspect = subparsers.add_parser(
        "inspect",
        help="零网络检查固定请求、默认 prompt 与安全 metadata",
        description=(
            "检查固定 original-demo 请求。不会创建 transport、不会调用或启动 Ollama，"
            "也不会消费 provider budget。"
        ),
        add_help=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_help_argument(inspect)
    _add_common_arguments(inspect)

    execute = subparsers.add_parser(
        "execute-once",
        help="凭显式授权对 localhost Ollama 执行恰好一次",
        description=(
            "执行固定 bounded-demo 请求一次。必须显式授权 localhost、预算恰好为 1，"
            f"并输入确认 token {CONFIRMATION_TOKEN}。"
        ),
        epilog=(
            "安全边界：无 retry、无 loop、无第二次调用；raw body 与 rendered prompt 均不输出、不保存。"
        ),
        add_help=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_help_argument(execute)
    _add_common_arguments(execute)
    execute.add_argument(
        "--authorize-localhost",
        action="store_true",
        help="明确授权本次命令调用 localhost Ollama 一次",
    )
    execute.add_argument(
        "--budget",
        type=int,
        help="本次调用预算，必须显式填写 1",
    )
    execute.add_argument(
        "--confirm",
        default="",
        help=f"确认 token，必须为 {CONFIRMATION_TOKEN}",
    )
    execute.add_argument(
        "--timeout",
        default=str(DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS),
        help="有界 timeout 秒数，范围 1-120；不会触发 retry",
    )
    return parser


def _add_help_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-h",
        "--help",
        action="help",
        help="显示帮助并退出",
    )


def _add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--variant",
        default="guardrailed",
        metavar="baseline|guardrailed",
        help="prompt variant；默认 guardrailed",
    )
    parser.add_argument(
        "--fixture",
        default=DEFAULT_FIXTURE,
        metavar="original-demo",
        help="固定公开安全 fixture；当前只支持 original-demo",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        metavar="MODEL",
        help=f"已安装的本地模型标签；默认 {DEFAULT_MODEL}，不会自动下载",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="输出稳定、公开安全的 JSON metadata",
    )


def run_bounded_demo_cli(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    transport: SingleShotExecutionTransport | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    _configure_utf8_text_stream(output)
    _configure_utf8_text_stream(errors)
    raw_args = list(argv) if argv is not None else list(sys.argv[1:])
    json_requested = "--json" in raw_args
    parser = build_parser()
    try:
        args = parser.parse_args(raw_args)
    except _ArgumentFailure:
        return _write_operator_error(
            errors,
            _ERROR_SPECS["invalid_arguments"],
            subcommand=_safe_subcommand(raw_args),
            as_json=json_requested,
        )

    if args.operator_command is None:
        return _write_operator_error(
            errors,
            _ERROR_SPECS["missing_command"],
            subcommand=None,
            as_json=json_requested,
        )

    validation_error = _validate_arguments(args)
    if validation_error is not None:
        return _write_operator_error(
            errors,
            validation_error,
            subcommand=args.operator_command,
            as_json=bool(args.json),
            next_command_override=_validation_next_command(
                args,
                validation_error,
            ),
        )

    try:
        if args.operator_command == "inspect":
            exit_code, payload = _run_inspect_delegate(args)
        else:
            exit_code, payload = _run_execute_delegate(args, transport=transport)
    except Exception:
        return _write_operator_error(
            errors,
            _ERROR_SPECS["unexpected_failure"],
            subcommand=args.operator_command,
            as_json=bool(args.json),
        )

    if exit_code != 0:
        return _write_operator_error(
            errors,
            _legacy_error_spec(payload),
            subcommand=args.operator_command,
            as_json=bool(args.json),
            legacy_metadata=payload,
        )

    safe_payload = _enrich_success_payload(
        payload,
        subcommand=args.operator_command,
    )
    if args.json:
        output.write(
            json.dumps(safe_payload, ensure_ascii=False, sort_keys=True) + "\n"
        )
    elif args.operator_command == "inspect":
        output.write(_render_inspect_success(safe_payload))
    else:
        output.write(_render_execute_success(safe_payload))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_bounded_demo_cli(argv)


def _validate_arguments(args: argparse.Namespace) -> OperatorErrorSpec | None:
    if args.variant not in _SUPPORTED_VARIANTS:
        return _ERROR_SPECS["unsupported_variant"]
    if args.fixture not in _SUPPORTED_FIXTURES:
        return _ERROR_SPECS["unsupported_fixture"]
    if not isinstance(args.model, str) or _SAFE_MODEL_LABEL.fullmatch(args.model) is None:
        return _ERROR_SPECS["invalid_model"]
    if args.operator_command != "execute-once":
        return None
    if not args.authorize_localhost:
        return _ERROR_SPECS["network_authorization_required"]
    if args.budget != 1:
        return _ERROR_SPECS["invalid_call_budget"]
    if args.confirm != CONFIRMATION_TOKEN:
        return _ERROR_SPECS["confirmation_required"]
    try:
        normalized_timeout = int(args.timeout)
    except (TypeError, ValueError):
        return _ERROR_SPECS["invalid_timeout"]
    if isinstance(args.timeout, bool) or not 1 <= normalized_timeout <= 120:
        return _ERROR_SPECS["invalid_timeout"]
    args.timeout = normalized_timeout
    return None


def _run_inspect_delegate(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    delegate_stdout = io.StringIO()
    delegate_stderr = io.StringIO()
    exit_code = run_bounded_demo_dry_run(
        [
            "--variant",
            args.variant,
            "--fixture",
            args.fixture,
            "--model",
            args.model,
            "--json",
        ],
        stdout=delegate_stdout,
        stderr=delegate_stderr,
    )
    return exit_code, _parse_delegate_payload(
        delegate_stdout if exit_code == 0 else delegate_stderr
    )


def _run_execute_delegate(
    args: argparse.Namespace,
    *,
    transport: SingleShotExecutionTransport | None,
) -> tuple[int, dict[str, object]]:
    delegate_stdout = io.StringIO()
    delegate_stderr = io.StringIO()
    exit_code = run_bounded_demo_execute_once(
        [
            "--execute-once",
            "--network-authorized",
            "--budget",
            "1",
            "--confirm",
            CONFIRMATION_TOKEN,
            "--variant",
            args.variant,
            "--fixture",
            args.fixture,
            "--model",
            args.model,
            "--timeout",
            str(args.timeout),
            "--json",
        ],
        stdout=delegate_stdout,
        stderr=delegate_stderr,
        transport=transport,
    )
    return exit_code, _parse_delegate_payload(
        delegate_stdout if exit_code == 0 else delegate_stderr
    )


def _parse_delegate_payload(stream: io.StringIO) -> dict[str, object]:
    parsed = json.loads(stream.getvalue())
    if not isinstance(parsed, dict):
        raise ValueError("delegate payload must be an object")
    return {str(key): value for key, value in parsed.items()}


def _enrich_success_payload(
    payload: Mapping[str, object],
    *,
    subcommand: str,
) -> dict[str, object]:
    enriched = dict(payload)
    next_command = (
        _build_execute_command(payload)
        if subcommand == "inspect"
        else None
    )
    enriched.update(
        {
            "entrypoint": "bounded_demo",
            "ok": True,
            "operator_subcommand": subcommand,
            "next_command": next_command,
            "operator_next_step": next_command
            or "在 /app/bounded-sequence-review 进行 Keeper 复核",
            "keeper_review_required": True,
            "output_auto_approved": False,
            "raw_provider_body_output": False,
            "raw_provider_body_persisted": False,
            "rendered_prompt_output": False,
            "rendered_prompt_persisted": False,
        }
    )
    return enriched


def _build_execute_command(metadata: Mapping[str, object]) -> str:
    return _build_execute_command_for_selection(
        variant=str(metadata["selected_variant"]),
        fixture=str(metadata["fixture"]),
        model=str(metadata["model"]),
    )


def _build_execute_command_for_selection(
    *,
    variant: str,
    fixture: str,
    model: str,
    timeout: int | None = None,
) -> str:
    timeout_parts = (
        ("--timeout", str(timeout))
        if timeout is not None
        else ()
    )
    return " ".join(
        (
            EXECUTE_COMMAND,
            "--variant",
            variant,
            "--fixture",
            fixture,
            "--model",
            model,
            *timeout_parts,
        )
    )


def _validation_next_command(
    args: argparse.Namespace,
    spec: OperatorErrorSpec,
) -> str | None:
    dynamic_specs = {
        _ERROR_SPECS["network_authorization_required"].code,
        _ERROR_SPECS["invalid_call_budget"].code,
        _ERROR_SPECS["confirmation_required"].code,
        _ERROR_SPECS["invalid_timeout"].code,
    }
    if spec.code not in dynamic_specs:
        return None
    timeout = (
        DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS
        if spec.code == _ERROR_SPECS["invalid_timeout"].code
        else None
    )
    return _build_execute_command_for_selection(
        variant=args.variant,
        fixture=args.fixture,
        model=args.model,
        timeout=timeout,
    )


def _legacy_error_spec(payload: Mapping[str, object]) -> OperatorErrorSpec:
    raw_code = str(payload.get("code") or "")
    for prefix in (
        "bounded_demo_execute_once_",
        "bounded_demo_dry_run_",
    ):
        if raw_code.startswith(prefix):
            raw_code = raw_code.removeprefix(prefix)
            break
    aliases = {
        "flag_required": "invalid_arguments",
        "budget_one_required": "invalid_call_budget",
        "confirmation_required": "confirmation_required",
        "network_authorization_required": "network_authorization_required",
        "prompt_missing": "prompt_missing",
        "prompt_invalid_utf8": "prompt_invalid_utf8",
        "preparation_failed": "preparation_failed",
    }
    return _ERROR_SPECS.get(
        aliases.get(raw_code, raw_code),
        _ERROR_SPECS["unexpected_failure"],
    )


def _write_operator_error(
    stream: TextIO,
    spec: OperatorErrorSpec,
    *,
    subcommand: str | None,
    as_json: bool,
    legacy_metadata: Mapping[str, object] | None = None,
    next_command_override: str | None = None,
) -> int:
    legacy = legacy_metadata or {}
    authorization_consumed = bool(legacy.get("authorization_consumed", False))
    remaining = legacy.get("provider_budget_remaining", 0)
    next_command = next_command_override or spec.next_command
    next_step = (
        "修正上述 preflight 条件后，使用下方命令重新运行。"
        if next_command_override is not None
        else spec.next_step_zh
    )
    payload = {
        "authorization_consumed": authorization_consumed,
        "dev_only": True,
        "entrypoint": "bounded_demo",
        "error_code": spec.code,
        "exit_code": spec.exit_code,
        "message_zh": spec.title_zh,
        "next_command": next_command,
        "next_step_zh": next_step,
        "ok": False,
        "operator_subcommand": subcommand,
        "provider_budget_remaining": remaining,
        "raw_provider_body_output": False,
        "raw_provider_body_persisted": False,
        "reason_zh": spec.reason_zh,
        "rendered_prompt_output": False,
        "rendered_prompt_persisted": False,
        "safety_boundary_zh": spec.boundary_zh,
        "traceback_included": False,
    }
    if as_json:
        stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        copy_command = (
            (f"可复制命令：{next_command}",)
            if next_command is not None
            else ()
        )
        stream.write(
            "\n".join(
                (
                    f"无法继续：{spec.title_zh}",
                    f"发生了什么：{spec.reason_zh}",
                    f"安全边界：{spec.boundary_zh}",
                    f"下一步：{next_step}",
                    *copy_command,
                    f"错误代码：{spec.code}",
                )
            )
            + "\n"
        )
    return spec.exit_code


def _render_inspect_success(metadata: Mapping[str, object]) -> str:
    boundaries = metadata.get("boundary_requirements")
    if not isinstance(boundaries, Mapping):
        raise TypeError("boundary requirements must be a mapping")
    return "\n".join(
        (
            "Bounded Demo 检查完成",
            "状态：零网络，仅准备检查",
            f"Fixture：{metadata['fixture']}",
            f"当前 Prompt variant：{metadata['selected_variant']}",
            f"Prompt 文件：{metadata['prompt_file']}",
            f"Prompt SHA-256：{metadata['prompt_sha256']}",
            f"本地模型标签：{metadata['model']}",
            (
                "Prompt 内边界提示："
                f"AI 草稿={_bool_text(boundaries.get('ai_draft'))}，"
                f"非正式状态={_bool_text(boundaries.get('noncanonical'))}，"
                f"Keeper 审查={_bool_text(boundaries.get('keeper_review'))}"
            ),
            "执行安全边界：结果不自动批准，始终需要 Keeper 审查",
            "网络调用：0 · Transport：0 · Provider budget 消费：0",
            "Rendered prompt：未显示、未保存",
            f"下一步命令：{metadata['next_command']}",
        )
    ) + "\n"


def _render_execute_success(metadata: Mapping[str, object]) -> str:
    warnings = metadata.get("constraint_warnings")
    warning_text = "无" if warnings == [] else str(warnings)
    return "\n".join(
        (
            "Bounded Demo 单次执行完成",
            "状态：localhost 单次调用已结束，授权已消费",
            f"Fixture：{metadata['fixture']}",
            f"Prompt variant：{metadata['selected_variant']}",
            f"本地模型：{metadata['selected_model']}",
            f"Provider 调用：{metadata['provider_call_count']}",
            f"Transport 调用：{metadata['transport_invocation_count']}",
            f"Boundary score：{metadata['boundary_score']} / 3",
            f"约束 warning：{warning_text}",
            f"Sanitized summary：{metadata['sanitized_summary']}",
            "Retry：0 · Loop：0 · 第二次调用：0",
            "Raw provider body：未输出、未保存",
            "Rendered prompt：未输出、未保存",
            "结果状态：未自动批准，仍需 Keeper 审查",
            "下一步：打开 `/app/bounded-sequence-review` 完成 Keeper 复核。",
        )
    ) + "\n"


def _safe_subcommand(args: Sequence[str]) -> str | None:
    if args and args[0] in {"inspect", "execute-once"}:
        return args[0]
    return None


def _bool_text(value: object) -> str:
    return "是" if bool(value) else "否"


def _configure_utf8_text_stream(stream: TextIO) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
