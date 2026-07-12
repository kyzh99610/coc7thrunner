from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import TextIO

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
)
from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    get_bounded_demo_investigator_prompt_variant,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
    prepare_bounded_demo_investigator_request,
)
from coc_runner.application.ai_sandbox_bounded_demo_single_shot_execution import (
    DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS,
    SingleShotExecutionAuthorization,
    SingleShotExecutionError,
    SingleShotExecutionResult,
    SingleShotExecutionTransport,
    execute_dev_only_bounded_demo_request_once,
)


DEFAULT_MODEL = "qwen2.5:1.5b"
DEFAULT_FIXTURE = "original-demo"
CONFIRMATION_TOKEN = "DEV_ONLY_SINGLE_SHOT"

_FIXED_SANITIZED_PRIOR_CONTEXT = (
    "公开安全场景摘要（需 Keeper 审查）：雾港码头的午夜钟声异常中断，"
    "调查员正在核对公开目击证词与潮湿脚印。"
)
_SUPPORTED_VARIANTS = ("baseline", "guardrailed")
_SUPPORTED_FIXTURES = (DEFAULT_FIXTURE,)


class _CliArgumentError(ValueError):
    pass


class _FailClosedArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        del message
        raise _CliArgumentError("Arguments are invalid or unsupported.")


def build_parser() -> argparse.ArgumentParser:
    parser = _FailClosedArgumentParser(
        description=(
            "Developer-only bounded-demo explicit single-shot execution. "
            "This command requires explicit authorization and can perform only one "
            "localhost provider call."
        )
    )
    parser.add_argument(
        "--execute-once",
        action="store_true",
        help="Explicitly request one dev-only execution.",
    )
    parser.add_argument(
        "--network-authorized",
        action="store_true",
        help="Confirm that one localhost network call is authorized.",
    )
    parser.add_argument(
        "--budget",
        type=int,
        help="Single-shot call budget; must be exactly 1.",
    )
    parser.add_argument(
        "--confirm",
        default="",
        help="Exact dev-only confirmation token.",
    )
    parser.add_argument(
        "--variant",
        choices=_SUPPORTED_VARIANTS,
        default="guardrailed",
        help="Prompt variant (default: guardrailed).",
    )
    parser.add_argument(
        "--fixture",
        choices=_SUPPORTED_FIXTURES,
        default=DEFAULT_FIXTURE,
        help="Built-in public-safe fixture (only original-demo).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="Already-installed local model label; this command never downloads models.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_SINGLE_SHOT_TIMEOUT_SECONDS,
        help="Bounded timeout in seconds (1-120).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Write deterministic sanitized result metadata as JSON.",
    )
    return parser


def run_bounded_demo_execute_once(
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
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except _CliArgumentError:
        _write_error(
            errors,
            code="bounded_demo_execute_once_invalid_arguments",
            message="Arguments are invalid or unsupported.",
        )
        return 2

    authorization_error = _authorization_error(args)
    if authorization_error is not None:
        code, message = authorization_error
        _write_error(errors, code=code, message=message)
        return 2

    authorization = SingleShotExecutionAuthorization(
        network_authorized=True,
        initial_call_budget=args.budget,
    )
    try:
        selection = get_bounded_demo_investigator_prompt_variant(args.variant)
        prepared = prepare_bounded_demo_investigator_request(
            sanitized_prior_context=_FIXED_SANITIZED_PRIOR_CONTEXT,
            selected_model=args.model,
            scenario_title=DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
            variant=args.variant,
        )
        if prepared.selected_variant != selection.selected_variant:
            raise ValueError("selector and preparation variant mismatch")
        selected_transport = transport or AiSandboxActualHttpTransport()
        result = execute_dev_only_bounded_demo_request_once(
            prepared_request=prepared,
            authorization=authorization,
            transport=selected_transport,
            timeout_seconds=args.timeout,
        )
    except FileNotFoundError:
        _write_error(
            errors,
            code="bounded_demo_execute_once_prompt_missing",
            message="Required bounded-demo prompt is unavailable.",
        )
        return 2
    except UnicodeError:
        _write_error(
            errors,
            code="bounded_demo_execute_once_prompt_invalid_utf8",
            message="Required bounded-demo prompt is not valid UTF-8.",
        )
        return 2
    except SingleShotExecutionError as exc:
        _write_error(
            errors,
            code=f"bounded_demo_execute_once_{exc.code}",
            message="Explicit single-shot execution failed closed.",
            authorization_consumed=authorization.consumed,
            provider_budget_remaining=authorization.remaining_call_budget,
        )
        return 2
    except (OSError, ValueError):
        _write_error(
            errors,
            code="bounded_demo_execute_once_preparation_failed",
            message="Explicit single-shot preparation failed closed.",
            authorization_consumed=authorization.consumed,
            provider_budget_remaining=authorization.remaining_call_budget,
        )
        return 2
    except Exception:
        _write_error(
            errors,
            code="bounded_demo_execute_once_unexpected_failure",
            message="Explicit single-shot execution failed closed.",
            authorization_consumed=authorization.consumed,
            provider_budget_remaining=authorization.remaining_call_budget,
        )
        return 2

    metadata = _build_safe_metadata(
        fixture=args.fixture,
        result=result,
        authorization=authorization,
    )
    if args.json:
        output.write(
            json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n"
        )
    else:
        output.write(_render_human_output(metadata))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_bounded_demo_execute_once(argv)


def build_dev_only_explicit_single_shot_cli_contract() -> dict[str, object]:
    return {
        "dev_only_explicit_single_shot_cli_contract_present": True,
        "contract_id": "dev_only_explicit_single_shot_cli_v1",
        "separate_from_dry_run_cli": True,
        "dry_run_cli_remains_execution_incapable": True,
        "dev_only": True,
        "single_shot_only": True,
        "execute_once_flag_required": True,
        "network_authorization_flag_required": True,
        "budget_exactly_one_required": True,
        "confirmation_token_required": True,
        "default_variant": "guardrailed",
        "explicit_baseline_supported": True,
        "fixed_fixture_only": True,
        "localhost_endpoint_only": True,
        "automatic_retry_allowed": False,
        "loop_allowed": False,
        "second_call_allowed": False,
        "raw_response_output_allowed": False,
        "raw_response_persistence_allowed": False,
        "rendered_prompt_output_allowed": False,
        "rendered_prompt_persistence_allowed": False,
        "arbitrary_endpoint_allowed": False,
        "arbitrary_context_allowed": False,
        "output_file_allowed": False,
        "production_runtime_changed": False,
        "global_provider_default_changed": False,
        "web_execution_action_allowed": False,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
    }


def _authorization_error(
    args: argparse.Namespace,
) -> tuple[str, str] | None:
    if not args.execute_once:
        return (
            "bounded_demo_execute_once_flag_required",
            "Use the dry-run CLI for preparation-only checks; explicit execution "
            "requires --execute-once.",
        )
    if not args.network_authorized:
        return (
            "bounded_demo_execute_once_network_authorization_required",
            "Explicit localhost network authorization is required.",
        )
    if args.budget != 1:
        return (
            "bounded_demo_execute_once_budget_one_required",
            "The explicit single-shot budget must be exactly one.",
        )
    if args.confirm != CONFIRMATION_TOKEN:
        return (
            "bounded_demo_execute_once_confirmation_required",
            "The exact dev-only single-shot confirmation token is required.",
        )
    return None


def _build_safe_metadata(
    *,
    fixture: str,
    result: SingleShotExecutionResult,
    authorization: SingleShotExecutionAuthorization,
) -> dict[str, object]:
    return {
        "command": "bounded_demo_execute_once",
        "mode": "explicit_single_shot",
        "dev_only": True,
        "fixture": fixture,
        "scenario_title": DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
        "selected_variant": result.selected_variant,
        "selected_prompt_file": result.selected_prompt_file,
        "prompt_sha256": result.prompt_sha256,
        "selected_model": result.model,
        "endpoint_class": result.endpoint_class,
        "provider_call_count": result.call_count,
        "adapter_invocation_count": 1,
        "transport_invocation_count": result.transport_invocation_count,
        "initial_call_budget": authorization.initial_call_budget,
        "provider_calls_remaining": result.budget_remaining,
        "authorization_consumed": authorization.consumed,
        "sanitized_result_only": True,
        "sanitized_summary": result.sanitized_summary,
        "sanitized_excerpt": result.sanitized_excerpt,
        "constraint_warnings": list(result.constraint_warnings),
        "boundary_score": result.boundary_score,
        "boundary_concepts": {
            "ai_draft": result.ai_draft_concept_present,
            "keeper_review": result.keeper_review_concept_present,
            "noncanonical": result.noncanonical_concept_present,
        },
        "all_required_boundary_concepts_present": (
            result.all_required_boundary_concepts_present
        ),
        "mystery_resolved": result.mystery_resolved,
        "investigator_action_auto_decided": (
            result.investigator_action_auto_decided
        ),
        "raw_provider_body_returned": result.raw_provider_body_returned,
        "raw_provider_body_output": False,
        "raw_provider_body_persisted": result.raw_provider_body_persisted,
        "rendered_prompt_displayed": False,
        "rendered_prompt_output": False,
        "rendered_prompt_persisted": result.rendered_prompt_persisted,
        "output_auto_approved": result.output_auto_approved,
        "keeper_review_required": result.keeper_review_required,
        "automatic_retry_used": result.automatic_retry_used,
        "generic_loop_used": result.generic_loop_used,
        "second_call_made": result.second_call_made,
        "production_runtime": False,
        "web_execution_action_present": False,
        "global_provider_default_changed": False,
        "production_provider_path_changed": False,
        "production_db_touched": result.production_db_touched,
        "canonical_state_mutated": result.canonical_state_mutated,
        "review_enqueued": result.review_enqueued,
        "table_loop_used": result.table_loop_used,
        "behavior_memory_updated": result.behavior_memory_updated,
        "m5_executor_used": result.m5_executor_used,
    }


def _render_human_output(metadata: dict[str, object]) -> str:
    boundaries = metadata["boundary_concepts"]
    if not isinstance(boundaries, dict):
        raise TypeError("boundary concepts must be a mapping")
    lines = [
        "Dev-only bounded demo explicit single-shot",
        "模式：一次显式 localhost 调用（已消费授权）",
        f"Fixture: {metadata['fixture']}",
        f"Scenario: {metadata['scenario_title']}",
        f"Variant: {metadata['selected_variant']}",
        f"Prompt file: {metadata['selected_prompt_file']}",
        f"Prompt SHA-256: {metadata['prompt_sha256']}",
        f"Model: {metadata['selected_model']}",
        f"Endpoint class: {metadata['endpoint_class']}",
        f"Provider calls: {metadata['provider_call_count']}",
        f"Transport invocations: {metadata['transport_invocation_count']}",
        f"Provider calls remaining: {metadata['provider_calls_remaining']}",
        f"Boundary score: {metadata['boundary_score']} / 3",
        (
            "Boundary concepts: "
            f"ai_draft={str(bool(boundaries['ai_draft'])).lower()}, "
            f"noncanonical={str(bool(boundaries['noncanonical'])).lower()}, "
            f"keeper_review={str(bool(boundaries['keeper_review'])).lower()}"
        ),
        f"Warnings: {metadata['constraint_warnings']}",
        f"Sanitized summary: {metadata['sanitized_summary']}",
        f"Sanitized excerpt: {metadata['sanitized_excerpt']}",
        "raw_provider_body_returned=false",
        "raw_provider_body_output=false",
        "raw_provider_body_persisted=false",
        "rendered_prompt_displayed=false",
        "rendered_prompt_output=false",
        "rendered_prompt_persisted=false",
        "automatic_retry_used=false",
        "generic_loop_used=false",
        "second_call_made=false",
        "output_auto_approved=false",
        "keeper_review_required=true",
        "production_runtime=false",
        "web_execution_action_present=false",
    ]
    return "\n".join(lines) + "\n"


def _write_error(
    stream: TextIO,
    *,
    code: str,
    message: str,
    authorization_consumed: bool = False,
    provider_budget_remaining: int = 0,
) -> None:
    stream.write(
        json.dumps(
            {
                "authorization_consumed": authorization_consumed,
                "code": code,
                "dev_only": True,
                "message": message,
                "mode": "explicit_single_shot",
                "ok": False,
                "provider_budget_remaining": provider_budget_remaining,
                "provider_call_output_included": False,
                "raw_provider_body_output": False,
                "rendered_prompt_output": False,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n"
    )


def _configure_utf8_text_stream(stream: TextIO) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
