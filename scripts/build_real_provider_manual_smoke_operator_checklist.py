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

from coc_runner.application.ai_sandbox_display_locale import display_locale_payload
from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint
from coc_runner.application.ai_sandbox_local_provider_preset import (
    SUPPORTED_LOCAL_PROVIDER_PRESETS,
    local_provider_request_shape,
    local_provider_response_shape,
)
from scripts.visual_smoke_real_provider_manual_smoke_operator_checklist import (
    run_visual_smoke,
)


JsonObject = dict[str, Any]

CHECKLIST_ID = "real-provider-manual-smoke-operator-checklist"
CHECKLIST_FILENAMES = {
    "html": "real-provider-manual-smoke-operator-checklist.html",
    "markdown": "real-provider-manual-smoke-operator-checklist.md",
    "json": "real-provider-manual-smoke-operator-checklist.json",
    "smoke_json": "real-provider-manual-smoke-operator-checklist-smoke.json",
    "smoke_md": "real-provider-manual-smoke-operator-checklist-smoke.md",
}

REQUIRED_ACKS = (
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

BOUNDARY_ACK_FLAGS = (
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)

NO_GO_CONDITIONS = (
    "Do not guess endpoint",
    "Do not auto-start model",
    "Do not use non-localhost provider",
    "Do not persist raw provider body",
    "No process manager",
    "No retry",
    "No DB write",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
)

PROVIDER_PRESET_DETAILS = {
    "openai-compatible-chat": {
        "display_label": "OpenAI-compatible",
        "request_shape": "messages",
        "response_shape": "choices[0].message.content",
        "example_endpoint_placeholder": "http://127.0.0.1:<PORT>/v1/chat/completions",
    },
    "ollama-generate": {
        "display_label": "Ollama generate",
        "request_shape": "prompt",
        "response_shape": "response",
        "example_endpoint_placeholder": "http://127.0.0.1:<PORT>/api/generate",
    },
    "llama-cpp-completion": {
        "display_label": "llama.cpp completion",
        "request_shape": "prompt + n_predict",
        "response_shape": "content",
        "example_endpoint_placeholder": "http://127.0.0.1:<PORT>/completion",
    },
}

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

MISLEADING_PHRASES = (
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "DB write completed",
    "production route enabled",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build an artifact-only real-provider manual smoke operator checklist. "
            "The checklist records preflight requirements and copy-only command "
            "templates. It never calls providers, starts models, writes DB state, "
            "enqueues review, mutates canonical state, or changes routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    for flag in BOUNDARY_ACK_FLAGS:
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
    invalid = _validate_output_dir(Path(args.output_dir))
    if invalid is not None:
        _write_json(err, _failure_payload("invalid_args", invalid))
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = _checklist_paths(output_dir)
    payload = build_checklist_payload()
    html_text = render_checklist_html(payload)
    markdown_text = render_checklist_markdown(payload)
    unsafe = _scan_forbidden_text(
        html_text,
        markdown_text,
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )
    if unsafe is not None:
        _write_json(out, _failure_payload("operator_checklist_unsafe", unsafe))
        return 2

    paths["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    paths["html"].write_text(html_text, encoding="utf-8")
    paths["markdown"].write_text(markdown_text, encoding="utf-8")
    smoke_payload = run_visual_smoke(
        html_path=paths["html"],
        checklist_json_path=paths["json"],
        output_dir=output_dir,
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=True,
    )
    if not smoke_payload.get("success"):
        _write_json(
            out,
            _failure_payload(
                "operator_checklist_smoke_failed",
                json.dumps(smoke_payload, ensure_ascii=False, sort_keys=True),
            ),
        )
        return 2

    _write_json(
        out,
        {
            "ok": True,
            "checklist_id": payload["checklist_id"],
            "html_path": str(paths["html"]),
            "markdown_path": str(paths["markdown"]),
            "json_path": str(paths["json"]),
            "smoke_json_path": str(paths["smoke_json"]),
            "smoke_md_path": str(paths["smoke_md"]),
            "real_provider_ready": False,
            "real_provider_smoke_ran": False,
            "provider_called": False,
            "commands_are_copy_only": True,
            "real_provider_touched": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "production_route_changed": False,
        },
    )
    return 0


def main() -> int:
    return run()


def build_checklist_payload() -> JsonObject:
    locale = display_locale_payload("zh-CN")
    provider_presets = [_provider_preset_payload(preset) for preset in SUPPORTED_LOCAL_PROVIDER_PRESETS]
    payload: JsonObject = {
        "checklist_id": CHECKLIST_ID,
        **locale,
        "real_provider_ready": False,
        "real_provider_smoke_ran": False,
        "readiness_status": "not_ready_missing_endpoint",
        "provider_called": False,
        "commands_are_copy_only": True,
        "exec_bound": False,
        "mutation_callback_bound": False,
        "available_provider_presets": provider_presets,
        "required_acks": list(REQUIRED_ACKS),
        "no_go_conditions": list(NO_GO_CONDITIONS),
        "recommended_first_run": {
            "players": 2,
            "max_rounds": 1,
            "display_locale": "zh-CN",
        },
        "operator_preflight": [
            "Requires operator-provided localhost endpoint",
            "Requires provider preset",
            "Requires shim/model already running",
            "Requires operator-verified endpoint",
            "Requires raw-body-never-persisted ack",
        ],
        "zh_cn_operator_copy": [
            "真实 provider 手动 smoke 检查清单",
            "不要猜测 endpoint",
            "不要自动启动模型",
            "只允许 localhost endpoint",
            "不保存 raw provider body",
            "第一次运行建议 players=2, max_rounds=1",
            "运行前必须由 operator 人工确认",
        ],
        "not_authoritative": True,
        "artifact_only": True,
        "sandbox_only": True,
        "db_written": False,
        "real_provider_touched": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "production_route_changed": False,
    }
    payload["checklist_fingerprint"] = stable_fingerprint(payload)
    return payload


def render_checklist_html(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>真实 provider 手动 smoke 检查清单</title>",
            "<style>",
            _css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="checklist">',
            '<section class="hero">',
            "<p>Real-provider manual smoke operator checklist</p>",
            "<h1>真实 provider 手动 smoke 检查清单</h1>",
            "<p>运行前必须由 operator 人工确认。This artifact is copy-only and does not call a provider.</p>",
            '<div class="badges">',
            _badge("not_ready_missing_endpoint"),
            _badge("Artifact-only"),
            _badge("Not authoritative"),
            _badge("No DB write"),
            _badge("No review enqueue"),
            _badge("No canonical mutation"),
            _badge("No table-loop"),
            "</div>",
            "</section>",
            _readiness_panel(payload),
            _provider_presets_panel(payload),
            _command_templates_panel(payload),
            _no_go_panel(payload),
            _safety_panel(payload),
            "</main>",
            "</body>",
            "</html>",
        )
    )


def render_checklist_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Real-provider manual smoke operator checklist",
        "",
        "## 真实 provider 手动 smoke 检查清单",
        "",
        "- readiness_status: `not_ready_missing_endpoint`",
        "- provider_called=false",
        "- commands_are_copy_only=true",
        "- exec_bound=false",
        "- mutation_callback_bound=false",
        "- 运行前必须由 operator 人工确认",
        "- 不保存 raw provider body",
        "- 第一次运行建议 players=2, max_rounds=1",
        "",
        "## Required preflight",
    ]
    lines.extend(f"- {item}" for item in payload.get("operator_preflight") or ())
    lines.extend(
        (
            "",
            "## No-Go conditions",
        )
    )
    lines.extend(f"- {item}" for item in payload.get("no_go_conditions") or ())
    lines.extend(
        (
            "",
            "## Provider presets",
        )
    )
    for preset in payload.get("available_provider_presets") or ():
        lines.extend(
            (
                f"### {preset.get('provider_preset')}",
                f"- request shape: `{preset.get('request_shape')}`",
                f"- response shape: `{preset.get('response_shape')}`",
                f"- example endpoint placeholder: `{preset.get('example_endpoint_placeholder')}`",
                f"- command template: `{preset.get('command_template')}`",
                "",
            )
        )
    lines.extend(
        (
            "## Safety flags",
            "- not_authoritative=true",
            "- db_written=false",
            "- real_provider_touched=false",
            "- review_enqueued=false",
            "- canonical_state_mutated=false",
            "- table_loop_used=false",
            "- behavior_memory_updated=false",
            "- production_route_changed=false",
            "",
        )
    )
    return "\n".join(lines)


def _provider_preset_payload(preset: str) -> JsonObject:
    details = PROVIDER_PRESET_DETAILS[preset]
    command_template = _manual_smoke_command_template(preset)
    return {
        "provider_preset": preset,
        "display_label": details["display_label"],
        "request_shape": details["request_shape"],
        "response_shape": details["response_shape"],
        "provider_request_shape": local_provider_request_shape(preset),
        "provider_response_shape": local_provider_response_shape(preset),
        "example_endpoint_placeholder": details["example_endpoint_placeholder"],
        "command_template": command_template,
        "copy_only": True,
        "exec_bound": False,
        "mutation_callback_bound": False,
        "requires_operator_action": True,
    }


def _manual_smoke_command_template(preset: str) -> str:
    return " ".join(
        (
            r".\.venv\Scripts\python.exe",
            r"scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py",
            "--base-url http://127.0.0.1:<PORT>/<ENDPOINT>",
            f"--provider-preset {preset}",
            "--display-locale zh-CN",
            "--players 2",
            "--max-rounds 1",
            *REQUIRED_ACKS,
        )
    )


def _readiness_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Readiness · 就绪状态</h2>",
            '<dl class="grid">',
            _row("readiness_status", payload.get("readiness_status")),
            _row("real_provider_ready", payload.get("real_provider_ready")),
            _row("real_provider_smoke_ran", payload.get("real_provider_smoke_ran")),
            _row("provider_called", payload.get("provider_called")),
            _row("commands_are_copy_only", payload.get("commands_are_copy_only")),
            _row("exec_bound", payload.get("exec_bound")),
            _row("mutation_callback_bound", payload.get("mutation_callback_bound")),
            _row("recommended first run", "players=2, max_rounds=1"),
            "</dl>",
            "<h3>Operator preflight</h3>",
            "<ul>",
            *(_li(item) for item in payload.get("operator_preflight") or ()),
            "</ul>",
            "<p>第一次运行建议 players=2, max_rounds=1。</p>",
            "<p>运行前必须由 operator 人工确认。</p>",
            "</section>",
        )
    )


def _provider_presets_panel(payload: Mapping[str, Any]) -> str:
    cards = []
    for preset in payload.get("available_provider_presets") or ():
        cards.append(
            "\n".join(
                (
                    '<article class="preset-card">',
                    f"<h3>{_e(preset.get('provider_preset'))}</h3>",
                    '<dl class="grid">',
                    _row("label", preset.get("display_label")),
                    _row("request shape", preset.get("request_shape")),
                    _row("response shape", preset.get("response_shape")),
                    _row("provider_request_shape", preset.get("provider_request_shape")),
                    _row("provider_response_shape", preset.get("provider_response_shape")),
                    _row("example endpoint placeholder", preset.get("example_endpoint_placeholder")),
                    "</dl>",
                    "</article>",
                )
            )
        )
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Provider presets</h2>",
            "<p>Requires provider preset. 只允许 localhost endpoint。</p>",
            *cards,
            "</section>",
        )
    )


def _command_templates_panel(payload: Mapping[str, Any]) -> str:
    items = []
    for preset in payload.get("available_provider_presets") or ():
        items.append(
            "\n".join(
                (
                    '<article class="command-card">',
                    f"<h3>Copy command · {_e(preset.get('provider_preset'))}</h3>",
                    f"<pre>{_e(preset.get('command_template'))}</pre>",
                    '<dl class="grid">',
                    _row("copy_only", preset.get("copy_only")),
                    _row("exec_bound", preset.get("exec_bound")),
                    _row("mutation_callback_bound", preset.get("mutation_callback_bound")),
                    _row("requires_operator_action", preset.get("requires_operator_action")),
                    "</dl>",
                    "</article>",
                )
            )
        )
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Command templates</h2>",
            "<p>These command templates are labels only. Do not execute until every ack is true.</p>",
            *items,
            "</section>",
        )
    )


def _no_go_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>No-Go conditions · 禁止条件</h2>",
            "<ul>",
            *(_li(item) for item in payload.get("no_go_conditions") or ()),
            "</ul>",
            "<p>不要猜测 endpoint。不要自动启动模型。不保存 raw provider body。</p>",
            "</section>",
        )
    )


def _safety_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Display locale</h2>",
            '<dl class="grid">',
            _row("display_locale", payload.get("display_locale")),
            _row("language_preference", payload.get("language_preference")),
            _row("localized_copy_profile", payload.get("localized_copy_profile")),
            "</dl>",
            "<h2>Safety boundary</h2>",
            '<dl class="grid">',
            _row("not_authoritative", payload.get("not_authoritative")),
            _row("db_written", payload.get("db_written")),
            _row("real_provider_touched", payload.get("real_provider_touched")),
            _row("review_enqueued", payload.get("review_enqueued")),
            _row("canonical_state_mutated", payload.get("canonical_state_mutated")),
            _row("table_loop_used", payload.get("table_loop_used")),
            _row("behavior_memory_updated", payload.get("behavior_memory_updated")),
            _row("production_route_changed", payload.get("production_route_changed")),
            "</dl>",
            "</section>",
        )
    )


def _checklist_paths(output_dir: Path) -> dict[str, Path]:
    return {key: output_dir / filename for key, filename in CHECKLIST_FILENAMES.items()}


def _validate_output_dir(output_dir: Path) -> str | None:
    normalized = str(output_dir).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in output_dir.parts:
        return "Output path traversal is forbidden."
    return None


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    if "<script" in normalized or 'src="http' in normalized or "src='http" in normalized:
        return "external script or remote asset found"
    if "<img" in normalized:
        return "remote image or image tag found"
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
        "real_provider_touched": "real-provider-boundary-field",
        "No real provider": "real-provider-not-used",
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-used",
        "--no-table-loop": "table-loop-not-used-flag",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "not_authoritative": "not-authoritative-field",
        "Not authoritative": "not-authoritative-copy",
    }
    stripped = value
    for source, replacement in replacements.items():
        stripped = stripped.replace(source, replacement)
        stripped = stripped.replace(source.casefold(), replacement.casefold())
    return stripped


def _failure_payload(code: str, message: str) -> JsonObject:
    return {
        "ok": False,
        "error": {
            "code": f"real_provider_manual_smoke_operator_checklist_{code}",
            "message": message,
        },
        "provider_called": False,
        "real_provider_touched": False,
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


def _badge(value: object) -> str:
    return f'<span class="badge">{_e(value)}</span>'


def _e(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _css() -> str:
    return """
:root {
  color: #23140d;
  background: #f6ead6;
  font-family: Georgia, "Noto Serif SC", serif;
}
body {
  margin: 0;
}
.checklist {
  max-width: 1120px;
  margin: 0 auto;
  padding: 32px;
}
.hero, .panel {
  background: #fff8ec;
  border: 1px solid #d7bd94;
  border-radius: 18px;
  margin: 18px 0;
  padding: 24px;
  box-shadow: 0 12px 32px rgba(69, 39, 20, 0.12);
}
.hero {
  background: linear-gradient(135deg, #fff1c9, #e9f3df);
}
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.badge {
  border: 1px solid #b88b4e;
  border-radius: 999px;
  padding: 6px 10px;
  background: #fffdf6;
}
.preset-card, .command-card {
  border-top: 1px solid #dec8a7;
  padding-top: 16px;
  margin-top: 16px;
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
  background: #23140d;
  color: #fff8ec;
  border-radius: 12px;
  padding: 14px;
}
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
