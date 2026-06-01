from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Mapping, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_actual_http_transport import is_localhost_url
from coc_runner.application.ai_sandbox_display_locale import display_locale_payload
from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint
from coc_runner.application.ai_sandbox_local_provider_preset import (
    local_provider_request_shape,
    local_provider_response_shape,
    validate_local_provider_preset,
)


JsonObject = dict[str, Any]

PLAN_ID = "local-provider-operator-gated-startup-plan"
DEFAULT_PROVIDER_PRESET = "openai-compatible-chat"
RECOMMENDED_SMOKE_OUTPUT_DIR = "build-artifacts\\local-model-baseline\\phase40a"

OPERATOR_ACKS = {
    "operator_ack_start_command_reviewed": "--operator-ack-start-command-reviewed",
    "operator_ack_model_safe": "--operator-ack-model-safe",
    "operator_ack_localhost_only": "--operator-ack-localhost-only",
    "operator_ack_raw_body_never_persisted": "--operator-ack-raw-body-never-persisted",
    "no_db_write": "--no-db-write",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
}

MANUAL_SMOKE_ACK_FLAGS = (
    "--localhost-provider-ack",
    "--shim-model-already-running-ack",
    "--operator-verified-endpoint-ack",
    "--raw-body-never-persisted-ack",
    "--no-process-manager",
    "--no-retry",
    "--no-db-write",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)

NO_GO_CONDITIONS = (
    "Do not guess endpoint",
    "Do not auto-start model",
    "Do not use non-localhost provider",
    "Do not persist raw provider body",
    "Do not start background services",
    "No port scanning",
    "No DB write",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
)

FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build an artifact-only local provider operator-gated startup plan. "
            "It records an operator-supplied endpoint and start command as text "
            "only, then emits a fail-closed readiness artifact."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--base-url")
    parser.add_argument("--operator-provided-start-command")
    for flag in OPERATOR_ACKS.values():
        parser.add_argument(flag, action="store_true")
    return parser


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    invalid = _invalid_args(args)
    if invalid is not None:
        _write_json(err, _failure_payload(invalid))
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = build_startup_plan_payload(
        provider_preset=str(args.provider_preset),
        base_url=args.base_url,
        operator_start_command=args.operator_provided_start_command,
        acknowledgements={key: bool(getattr(args, key)) for key in OPERATOR_ACKS},
    )
    html_text = render_startup_plan_html(payload)
    markdown_text = render_startup_plan_markdown(payload)
    unsafe = _forbidden_text_hit(
        html_text,
        markdown_text,
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )
    if unsafe is not None:
        _write_json(err, _failure_payload(unsafe))
        return 2

    paths = _plan_paths(output_dir)
    paths["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    paths["markdown"].write_text(markdown_text, encoding="utf-8")
    paths["html"].write_text(html_text, encoding="utf-8")
    _write_json(
        out,
        {
            "ok": True,
            "plan_id": payload["plan_id"],
            "json_path": str(paths["json"]),
            "markdown_path": str(paths["markdown"]),
            "html_path": str(paths["html"]),
            "readiness_status": payload["readiness_status"],
            "commands_are_copy_only": True,
            "exec_bound": False,
            "process_started": False,
            "provider_called": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
        },
    )
    return 0


def main() -> int:
    return run()


def build_startup_plan_payload(
    *,
    provider_preset: str,
    base_url: str | None,
    operator_start_command: str | None,
    acknowledgements: Mapping[str, bool],
) -> JsonObject:
    preset = validate_local_provider_preset(provider_preset) or DEFAULT_PROVIDER_PRESET
    readiness_status = _readiness_status(
        base_url=base_url,
        operator_start_command=operator_start_command,
        acknowledgements=acknowledgements,
    )
    missing_requirements = _missing_requirements(
        base_url=base_url,
        operator_start_command=operator_start_command,
        acknowledgements=acknowledgements,
    )
    payload: JsonObject = {
        "plan_id": PLAN_ID,
        **display_locale_payload("zh-CN"),
        "provider_preset": preset,
        "provider_request_shape": local_provider_request_shape(preset),
        "provider_response_shape": local_provider_response_shape(preset),
        "base_url": str(base_url or ""),
        "base_url_is_localhost": bool(base_url and is_localhost_url(str(base_url))),
        "readiness_status": readiness_status,
        "missing_requirements": missing_requirements,
        "operator_start_command_provided": bool(
            str(operator_start_command or "").strip()
        ),
        "operator_start_command_reviewed": bool(
            acknowledgements.get("operator_ack_start_command_reviewed")
        ),
        "operator_start_command_text": str(operator_start_command or ""),
        "operator_acks": {
            key: bool(acknowledgements.get(key)) for key in OPERATOR_ACKS
        },
        "commands_are_copy_only": True,
        "exec_bound": False,
        "mutation_callback_bound": False,
        "process_started": False,
        "provider_called": False,
        "probe_performed": False,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "startup_command_template": str(operator_start_command or ""),
        "manual_smoke_command_template": _manual_smoke_command_template(
            base_url=str(base_url or "http://127.0.0.1:<PORT>/<ENDPOINT>"),
            provider_preset=preset,
        ),
        "no_go_conditions": list(NO_GO_CONDITIONS),
        "recommended_next_action": _recommended_next_action(readiness_status),
    }
    payload["plan_fingerprint"] = stable_fingerprint(payload)
    return payload


def render_startup_plan_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Local Provider Operator-Gated Startup Plan",
        "",
        "## 本地 provider operator-gated 启动计划",
        "",
        f"- readiness_status: `{payload.get('readiness_status')}`",
        f"- provider_preset: `{payload.get('provider_preset')}`",
        f"- base_url: `{payload.get('base_url')}`",
        "- commands_are_copy_only=true",
        "- exec_bound=false",
        "- process_started=false",
        "- provider_called=false",
        "- raw_provider_body_persisted=false",
        "",
        "## Operator-provided start command",
        f"`{payload.get('operator_start_command_text')}`",
        "",
        "## Manual smoke command template",
        f"`{payload.get('manual_smoke_command_template')}`",
        "",
        "## No-Go conditions",
    ]
    lines.extend(f"- {item}" for item in payload.get("no_go_conditions") or ())
    lines.extend(
        (
            "",
            "## Safety flags",
            "- db_written=false",
            "- review_enqueued=false",
            "- canonical_state_mutated=false",
            "- table_loop_used=false",
            "- behavior_memory_updated=false",
            "",
        )
    )
    return "\n".join(lines)


def render_startup_plan_html(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>本地 provider operator-gated 启动计划</title>",
            "<style>",
            _css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="plan">',
            '<section class="hero">',
            "<p>Local Provider Operator-Gated Startup Plan</p>",
            "<h1>本地 provider operator-gated 启动计划</h1>",
            "<p>Commands are recorded as text only. Codex does not start the local provider in this phase.</p>",
            "</section>",
            '<section class="panel">',
            "<h2>Readiness</h2>",
            '<dl class="grid">',
            _row("readiness_status", payload.get("readiness_status")),
            _row("provider_preset", payload.get("provider_preset")),
            _row("provider_request_shape", payload.get("provider_request_shape")),
            _row("provider_response_shape", payload.get("provider_response_shape")),
            _row("base_url", payload.get("base_url")),
            _row("commands_are_copy_only", payload.get("commands_are_copy_only")),
            _row("exec_bound", payload.get("exec_bound")),
            _row("process_started", payload.get("process_started")),
            _row("provider_called", payload.get("provider_called")),
            "</dl>",
            "</section>",
            '<section class="panel">',
            "<h2>Operator start command text</h2>",
            f"<pre>{_e(payload.get('operator_start_command_text'))}</pre>",
            "<h2>Manual smoke command template</h2>",
            f"<pre>{_e(payload.get('manual_smoke_command_template'))}</pre>",
            "</section>",
            '<section class="panel">',
            "<h2>No-Go conditions</h2>",
            "<ul>",
            *(_li(item) for item in payload.get("no_go_conditions") or ()),
            "</ul>",
            "</section>",
            '<section class="panel">',
            "<h2>Safety flags</h2>",
            '<dl class="grid">',
            _row("raw_provider_body_persisted", payload.get("raw_provider_body_persisted")),
            _row("db_written", payload.get("db_written")),
            _row("review_enqueued", payload.get("review_enqueued")),
            _row("canonical_state_mutated", payload.get("canonical_state_mutated")),
            _row("table_loop_used", payload.get("table_loop_used")),
            _row("behavior_memory_updated", payload.get("behavior_memory_updated")),
            "</dl>",
            "</section>",
            "</main>",
            "</body>",
            "</html>",
        )
    )


def _manual_smoke_command_template(
    *,
    base_url: str,
    provider_preset: str,
) -> str:
    return " ".join(
        (
            r".\.venv\Scripts\python.exe",
            r"scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py",
            f"--base-url {base_url}",
            f"--provider-preset {provider_preset}",
            "--display-locale zh-CN",
            "--players 2",
            "--max-rounds 1",
            f"--output-dir {RECOMMENDED_SMOKE_OUTPUT_DIR}",
            *MANUAL_SMOKE_ACK_FLAGS,
        )
    )


def _readiness_status(
    *,
    base_url: str | None,
    operator_start_command: str | None,
    acknowledgements: Mapping[str, bool],
) -> str:
    if not str(operator_start_command or "").strip():
        return "not_ready_missing_startup_command"
    if not base_url:
        return "not_ready_missing_endpoint"
    missing_ack = _first_missing_ack(acknowledgements)
    if missing_ack is not None:
        return "not_ready_missing_ack"
    return "operator_gated_ready_to_run_plan"


def _missing_requirements(
    *,
    base_url: str | None,
    operator_start_command: str | None,
    acknowledgements: Mapping[str, bool],
) -> list[str]:
    missing: list[str] = []
    if not str(operator_start_command or "").strip():
        missing.append("operator-provided startup command")
    if not base_url:
        missing.append("operator-provided localhost endpoint")
    for key, flag in OPERATOR_ACKS.items():
        if not bool(acknowledgements.get(key)):
            missing.append(flag)
    return missing


def _first_missing_ack(acknowledgements: Mapping[str, bool]) -> str | None:
    for key, flag in OPERATOR_ACKS.items():
        if not bool(acknowledgements.get(key)):
            return flag
    return None


def _recommended_next_action(readiness_status: str) -> str:
    if readiness_status == "operator_gated_ready_to_run_plan":
        return "operator may review copied commands outside Codex, then explicitly request manual smoke"
    return "provide exact localhost endpoint, provider preset, reviewed start command text, and all acks"


def _invalid_args(args: argparse.Namespace) -> str | None:
    output_dir = Path(args.output_dir)
    normalized_output = str(output_dir).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized_output:
        return "production_db_path_forbidden"
    if ".." in output_dir.parts:
        return "output_traversal_forbidden"
    try:
        validate_local_provider_preset(args.provider_preset)
    except ValueError:
        return "unsupported_provider_preset"
    if args.base_url and not is_localhost_url(str(args.base_url)):
        return "non_localhost_base_url"
    unsafe = _forbidden_text_hit(
        str(args.base_url or ""),
        str(args.operator_provided_start_command or ""),
    )
    if unsafe is not None:
        return unsafe
    return None


def _plan_paths(output_dir: Path) -> dict[str, Path]:
    return {
        "json": output_dir / "local-provider-operator-gated-startup-plan.json",
        "markdown": output_dir / "local-provider-operator-gated-startup-plan.md",
        "html": output_dir / "local-provider-operator-gated-startup-plan.html",
    }


def _forbidden_text_hit(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden_marker:{marker}"
    if "<script" in normalized or "<img" in normalized:
        return "unsafe_html_marker"
    return None


def _strip_allowed_boundary_text(value: str) -> str:
    replacements = {
        "raw provider body": "provider body boundary copy",
        "raw-body-never-persisted": "provider-body-boundary-ack",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "--no-review-enqueue": "review-not-enqueued-flag",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "--no-canonical-mutation": "canonical-not-mutated-flag",
        "db_written": "db-boundary-field",
        "No DB write": "db-not-written",
        "--no-db-write": "db-not-written-flag",
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-used",
        "--no-table-loop": "table-loop-not-used-flag",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "raw_provider_body_persisted": "provider-body-persisted-boundary",
    }
    stripped = value
    for source, replacement in replacements.items():
        stripped = stripped.replace(source, replacement)
        stripped = stripped.replace(source.casefold(), replacement.casefold())
    return stripped


def _failure_payload(reason: str) -> JsonObject:
    return {
        "ok": False,
        "reason": reason,
        "process_started": False,
        "provider_called": False,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _row(label: str, value: object) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>"


def _li(value: object) -> str:
    return f"<li>{_e(value)}</li>"


def _e(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _css() -> str:
    return """
:root {
  color: #24140f;
  background: #f7ead7;
  font-family: Georgia, "Noto Serif SC", serif;
}
body {
  margin: 0;
}
.plan {
  max-width: 1080px;
  margin: 0 auto;
  padding: 32px;
}
.hero, .panel {
  background: #fff9ed;
  border: 1px solid #d6bd96;
  border-radius: 18px;
  margin: 18px 0;
  padding: 24px;
  box-shadow: 0 12px 30px rgba(68, 39, 20, 0.12);
}
.hero {
  background: linear-gradient(135deg, #fff1c9, #e7f1df);
}
.grid {
  display: grid;
  grid-template-columns: minmax(220px, 0.8fr) 1.4fr;
  gap: 8px 16px;
}
dt {
  font-weight: 700;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  background: #24140f;
  color: #fff9ed;
  border-radius: 12px;
  padding: 14px;
}
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
