from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_provider_contracts import JsonObject
from coc_runner.application.ai_sandbox_dry_run_collector import (
    build_sandbox_read_model_from_dry_runs,
)
from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxRunReadModel,
    AiSandboxStopReason,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only AI sandbox battle-report preview from sanitized dry-run JSON files. "
            "This command does not call models, read/write DB state, enqueue review, approve, "
            "or run table-loop automation."
        )
    )
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--scenario-title", required=True)
    parser.add_argument("--scene-label", default="")
    parser.add_argument("--state-version", type=int, required=True)
    parser.add_argument(
        "--input",
        action="append",
        default=[],
        help="Path to a sanitized manual dry-run JSON result. Repeat for multiple turns.",
    )
    parser.add_argument("--output", help="Optional markdown preview output path.")
    parser.add_argument("--json-output", help="Optional sanitized JSON read model output path.")
    return parser


def run_ai_sandbox_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.input:
        _write_error(errors, code="sandbox_preview_input_required", message="At least one --input file is required.")
        return 2

    dry_run_results: list[JsonObject] = []
    for raw_path in args.input:
        try:
            dry_run_results.append(_read_json_file(Path(raw_path)))
        except OSError as exc:
            _write_error(
                errors,
                code="sandbox_preview_input_read_failed",
                message=str(exc),
                field="input",
            )
            return 2
        except json.JSONDecodeError:
            _write_error(
                errors,
                code="sandbox_preview_input_invalid_json",
                message="Input file is not valid JSON.",
                field="input",
            )
            return 2
        except TypeError:
            _write_error(
                errors,
                code="sandbox_preview_input_not_object",
                message="Input JSON must be an object.",
                field="input",
            )
            return 2

    read_model = build_sandbox_read_model_from_dry_runs(
        session_id=args.session_id,
        scenario_title=args.scenario_title,
        scene_label=args.scene_label,
        state_version=args.state_version,
        dry_run_results=dry_run_results,
    )
    markdown = render_markdown_preview(read_model)
    output.write(render_stdout_preview(read_model))
    output.write("\n")

    if args.output:
        _write_text(Path(args.output), markdown)
    if args.json_output:
        _write_text(
            Path(args.json_output),
            json.dumps(_read_model_payload(read_model), ensure_ascii=False, indent=2, sort_keys=True)
            + "\n",
        )

    return 1 if read_model.stop_reason == AiSandboxStopReason.SAFETY_STOP else 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_preview(argv)


def render_stdout_preview(read_model: AiSandboxRunReadModel) -> str:
    lines = [
        f"Session: {read_model.session_id}",
        f"Scenario: {read_model.scenario_title}",
        f"State version: {read_model.state_version}",
        f"Stop reason: {read_model.stop_reason.value if read_model.stop_reason else None}",
        f"Can continue: {str(read_model.can_continue).lower()}",
        "",
        "Battle Report:",
    ]
    lines.extend(line.text for line in read_model.battle_report_lines)
    return "\n".join(lines)


def render_markdown_preview(read_model: AiSandboxRunReadModel) -> str:
    scene_label = _scene_label(read_model)
    lines = [
        "# AI Sandbox Dry-Run Preview",
        "",
        f"- Session: `{read_model.session_id}`",
        f"- Scenario: `{read_model.scenario_title}`",
        f"- Scene: `{scene_label}`",
        f"- State version: `{read_model.state_version}`",
        f"- Stop reason: `{read_model.stop_reason.value if read_model.stop_reason else None}`",
        f"- Can continue: `{str(read_model.can_continue).lower()}`",
        "",
        "## Battle Report",
        "",
    ]
    lines.extend(line.text for line in read_model.battle_report_lines)
    lines.append("")
    return "\n".join(lines)


def _read_model_payload(read_model: AiSandboxRunReadModel) -> JsonObject:
    return {
        "session_id": read_model.session_id,
        "scenario_title": read_model.scenario_title,
        "mode": read_model.mode,
        "state_version": read_model.state_version,
        "can_continue": read_model.can_continue,
        "stop_reason": read_model.stop_reason.value if read_model.stop_reason else None,
        "generated_at": read_model.generated_at.isoformat(),
        "safety_flags": list(read_model.safety_flags),
        "rounds": [round_record.to_log_metadata() for round_record in read_model.rounds],
        "battle_report_lines": [
            line.to_payload() for line in read_model.battle_report_lines
        ],
    }


def _read_json_file(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("Input JSON must be an object.")
    return payload


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_error(
    stream: TextIO,
    *,
    code: str,
    message: str,
    field: str | None = None,
) -> None:
    stream.write(
        json.dumps(
            {
                "ok": False,
                "code": code,
                "message": message,
                "field": field,
                "mode": "read_model_only",
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n"
    )


def _scene_label(read_model: AiSandboxRunReadModel) -> str:
    if read_model.rounds:
        return read_model.rounds[0].scene_label
    return ""


if __name__ == "__main__":
    raise SystemExit(main())
