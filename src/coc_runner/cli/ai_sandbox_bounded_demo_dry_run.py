from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import TextIO

from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    BoundedDemoInvestigatorPromptSelection,
    get_bounded_demo_investigator_prompt_variant,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
    BoundedDemoInvestigatorRequestPreparation,
    prepare_bounded_demo_investigator_request,
)


DEFAULT_MODEL = "qwen2.5:1.5b"
DEFAULT_FIXTURE = "original-demo"
ENDPOINT_CLASS = "localhost_ollama"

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
            "Developer-only bounded-demo request preparation inspection. "
            "This command is dry-run-only, network-free, and cannot execute a provider."
        )
    )
    parser.add_argument(
        "--variant",
        choices=_SUPPORTED_VARIANTS,
        default="guardrailed",
        help="Prompt variant to inspect (default: guardrailed).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="Model label recorded in safe preparation metadata.",
    )
    parser.add_argument(
        "--scenario",
        default=DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
        help="Public-safe scenario title recorded in metadata.",
    )
    parser.add_argument(
        "--fixture",
        choices=_SUPPORTED_FIXTURES,
        default=DEFAULT_FIXTURE,
        help="Built-in public-safe fixture (default: original-demo).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Write deterministic safe metadata as JSON.",
    )
    return parser


def run_bounded_demo_dry_run(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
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
            code="bounded_demo_dry_run_invalid_arguments",
            message="Arguments are invalid or unsupported.",
        )
        return 2

    try:
        selection = get_bounded_demo_investigator_prompt_variant(args.variant)
        prepared = prepare_bounded_demo_investigator_request(
            sanitized_prior_context=_FIXED_SANITIZED_PRIOR_CONTEXT,
            selected_model=args.model,
            scenario_title=args.scenario,
            variant=args.variant,
        )
        if prepared.selected_variant != selection.selected_variant:
            raise ValueError("selector and preparation variant mismatch")
        if prepared.payload.get("stream") is not False:
            raise ValueError("prepared request must be non-streaming")
    except FileNotFoundError:
        _write_error(
            errors,
            code="bounded_demo_dry_run_prompt_missing",
            message="Required bounded-demo prompt is unavailable.",
        )
        return 2
    except UnicodeError:
        _write_error(
            errors,
            code="bounded_demo_dry_run_prompt_invalid_utf8",
            message="Required bounded-demo prompt is not valid UTF-8.",
        )
        return 2
    except (OSError, ValueError):
        _write_error(
            errors,
            code="bounded_demo_dry_run_preparation_failed",
            message="Dry-run request preparation failed closed.",
        )
        return 2

    metadata = _build_safe_metadata(
        fixture=args.fixture,
        scenario_title=args.scenario,
        selection=selection,
        prepared=prepared,
    )
    if args.json:
        output.write(
            json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n"
        )
    else:
        output.write(_render_human_output(metadata))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_bounded_demo_dry_run(argv)


def _build_safe_metadata(
    *,
    fixture: str,
    scenario_title: str,
    selection: BoundedDemoInvestigatorPromptSelection,
    prepared: BoundedDemoInvestigatorRequestPreparation,
) -> dict[str, object]:
    return {
        "command": "bounded_demo_dry_run",
        "mode": "dry_run",
        "dev_only": True,
        "fixture": fixture,
        "scenario_title": scenario_title,
        "selected_variant": prepared.selected_variant,
        "prompt_file": prepared.prompt_file,
        "prompt_sha256": prepared.prompt_sha256,
        "model": prepared.model,
        "endpoint_class": ENDPOINT_CLASS,
        "stream": False,
        "boundary_requirements": {
            "ai_draft": selection.ai_draft_required,
            "keeper_review": selection.keeper_review_required,
            "noncanonical": selection.noncanonical_required,
        },
        "preparation_network_call_performed": False,
        "transport_invocation_performed": False,
        "provider_call_performed": False,
        "rendered_prompt_displayed": False,
        "rendered_prompt_persisted": False,
        "provider_budget_consumed": 0,
        "production_runtime": False,
    }


def _render_human_output(metadata: dict[str, object]) -> str:
    boundaries = metadata["boundary_requirements"]
    if not isinstance(boundaries, dict):
        raise TypeError("boundary requirements must be a mapping")
    lines = [
        "Dev-only bounded demo dry-run",
        "模式：仅准备检查（network-free）",
        f"Fixture: {metadata['fixture']}",
        f"Scenario: {metadata['scenario_title']}",
        f"Variant: {metadata['selected_variant']}",
        f"Prompt file: {metadata['prompt_file']}",
        f"Prompt SHA-256: {metadata['prompt_sha256']}",
        f"Model: {metadata['model']}",
        f"Endpoint class: {metadata['endpoint_class']}",
        "stream=false",
        (
            "Boundary requirements: "
            f"ai_draft={str(bool(boundaries['ai_draft'])).lower()}, "
            f"noncanonical={str(bool(boundaries['noncanonical'])).lower()}, "
            f"keeper_review={str(bool(boundaries['keeper_review'])).lower()}"
        ),
        "preparation_network_call_performed=false",
        "transport_invocation_performed=false",
        "provider_call_performed=false",
        "rendered_prompt_displayed=false",
        "rendered_prompt_persisted=false",
        "provider_budget_consumed=0",
        "production_runtime=false",
    ]
    return "\n".join(lines) + "\n"


def _write_error(
    stream: TextIO,
    *,
    code: str,
    message: str,
) -> None:
    stream.write(
        json.dumps(
            {
                "code": code,
                "dev_only": True,
                "message": message,
                "mode": "dry_run",
                "ok": False,
                "provider_call_performed": False,
                "transport_invocation_performed": False,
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
