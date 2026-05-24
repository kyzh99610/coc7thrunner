from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_artifact_discovery_browser_adapter import (
    AiSandboxArtifactDiscoveryBrowserAdapter,
    AiSandboxDiscoveryBrowserAdapterResult,
)
from coc_runner.application.ai_sandbox_artifact_discovery_fixtures import (
    build_sample_discovery_result,
)
from coc_runner.application.ai_sandbox_internal_shell_view_model_adapter import (
    AiSandboxInternalShellLandingProps,
    AiSandboxInternalShellViewModelAdapter,
)


REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
    "discovery_only_ack": "--discovery-only-ack",
    "non_authoritative_ack": "--non-authoritative-ack",
    "no_filesystem_scan": "--no-filesystem-scan",
    "no_db_read": "--no-db-read",
    "no_db_write": "--no-db-write",
    "no_provider": "--no-provider",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
}

FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "AI_PLAYER_SECRET_MARKER",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)

MISLEADING_PHRASES = (
    "production UI route enabled",
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "filesystem scan completed",
    "artifact runtime loaded",
    "DB read completed",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only discovery-derived AI Sandbox internal shell static mock. "
            "Uses in-memory discovery fixtures and adapters only; it does not scan "
            "artifact directories, read production DB state, call providers, enqueue "
            "review, run table automation, or mutate canonical state."
        )
    )
    parser.add_argument("--sample", required=True, choices=("discovery-browser",))
    parser.add_argument("--output", required=True, help="Static HTML output path.")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--discovery-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-filesystem-scan", action="store_true")
    parser.add_argument("--no-db-read", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_discovery_internal_shell_static_mock(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    missing_ack = _missing_required_ack(args)
    if missing_ack:
        _write_error(
            errors,
            "discovery_internal_shell_static_mock_missing_ack",
            f"Missing required boundary acknowledgement: {missing_ack}",
            missing_ack,
        )
        return 2

    output_path = Path(args.output)
    unsafe_output_path = _validate_output_path(output_path)
    if unsafe_output_path is not None:
        _write_error(
            errors,
            "discovery_internal_shell_static_mock_invalid_output",
            unsafe_output_path,
            "output",
        )
        return 2

    discovery_result = build_sample_discovery_result()
    adapter_result = AiSandboxArtifactDiscoveryBrowserAdapter().adapt_result(discovery_result)
    if not adapter_result.validation.is_valid:
        _write_error(
            errors,
            "discovery_internal_shell_static_mock_adapter_invalid",
            "Discovery browser adapter result failed validation.",
            "adapter_result",
        )
        return 2

    props_adapter = AiSandboxInternalShellViewModelAdapter()
    shell_props = props_adapter.adapt(adapter_result.browser_view_model)
    props_validation = props_adapter.validate_props(shell_props)
    if not props_validation.is_valid:
        _write_error(
            errors,
            "discovery_internal_shell_static_mock_props_invalid",
            "Internal shell props failed validation.",
            "shell_props",
        )
        return 2

    unsafe_payload = _scan_payloads(discovery_result.to_payload(), adapter_result.to_payload(), shell_props.to_payload())
    if unsafe_payload is not None:
        _write_error(
            errors,
            "discovery_internal_shell_static_mock_payload_unsafe",
            unsafe_payload,
            "payload",
        )
        return 2

    html_text = render_discovery_internal_shell_static_mock_html(
        discovery_result=discovery_result.to_payload(),
        adapter_result=adapter_result,
        shell_props=shell_props,
    )
    unsafe_html = _scan_forbidden_text(html_text)
    if unsafe_html is not None:
        _write_error(
            errors,
            "discovery_internal_shell_static_mock_html_unsafe",
            unsafe_html,
            "html",
        )
        return 2

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "sample": args.sample,
            "output_path": str(output_path),
            "discovery_result_id": discovery_result.result_id,
            "discovery_result_fingerprint": discovery_result.result_fingerprint,
            "adapter_fingerprint": adapter_result.adapter_fingerprint,
            "browser_view_fingerprint": adapter_result.browser_view_model.view_fingerprint,
            "internal_shell_props_fingerprint": shell_props.props_fingerprint,
            "candidate_count": len(discovery_result.candidates),
            "manifest_candidate_count": len(discovery_result.manifest_candidates),
            "source_root_count": discovery_result.summary.source_root_count,
            "no_files_read": True,
            "no_db_read": True,
            "no_db_write": True,
            "no_provider_call": True,
            "canonical_state_mutated": False,
            "review_enqueued": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_discovery_internal_shell_static_mock(argv)


def render_discovery_internal_shell_static_mock_html(
    *,
    discovery_result: Mapping[str, Any],
    adapter_result: AiSandboxDiscoveryBrowserAdapterResult,
    shell_props: AiSandboxInternalShellLandingProps,
) -> str:
    groups = adapter_result.browser_view_model.groups
    items = adapter_result.browser_view_model.items
    rendered_groups = "\n".join(
        _render_group(group_id=group.group_id, title=group.label, badge=group.badge_copy, item_ids=group.item_ids, items=items)
        for group in groups
    )
    diagnostics = {
        "discovery result id": discovery_result["result_id"],
        "discovery result fingerprint": discovery_result["result_fingerprint"],
        "adapter fingerprint": adapter_result.adapter_fingerprint,
        "browser view fingerprint": adapter_result.browser_view_model.view_fingerprint,
        "internal shell props fingerprint": shell_props.props_fingerprint,
        "candidate count": discovery_result["summary"]["candidate_count"],
        "manifest candidate count": discovery_result["summary"]["manifest_candidate_count"],
        "source root count": discovery_result["summary"]["source_root_count"],
        "discovery_only=true": "true",
        "not_source_of_truth=true": "true",
        "no_files_read=true": str(adapter_result.no_files_read).casefold(),
        "no_db_read=true": str(adapter_result.no_db_read).casefold(),
        "no_provider_call=true": str(adapter_result.no_provider_call).casefold(),
    }
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>AI Sandbox Discovery Internal Shell Mock</title>",
        "<style>",
        _css(),
        "</style>",
        "</head>",
        "<body>",
        '<main class="shell">',
        '<section class="hero">',
        '<p class="eyebrow">Discovery-derived internal shell mock · Sandbox only</p>',
        f"<h1>{_e(shell_props.header_title)}</h1>",
        "<p class=\"hero-copy\">Discovery-derived internal shell mock for validating the "
        "in-memory discovery contract, browser adapter, and shell props chain.</p>",
        '<div class="badge-row">',
        *(_badge(badge) for badge in (*shell_props.header_badges, "Discovery only")),
        _badge("No filesystem scan"),
        _badge("No DB read"),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Safety Boundary Cards</h2>",
        '<div class="cards">',
        *(_card(card.label, card.detail) for card in shell_props.safety_cards),
        _card("No filesystem scan", "Uses static discovery fixtures only."),
        _card("No DB read", "No production persistence is consulted."),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Available Sandbox Modes</h2>",
        "<ul>",
        *(_li(card.label) for card in shell_props.mode_cards),
        "</ul>",
        "</section>",
        '<section class="panel">',
        "<h2>Artifact Browser</h2>",
        rendered_groups,
        "</section>",
        *(_render_section(section.title, section.summary) for section in shell_props.section_props if section.title != "Artifact Browser"),
        '<section class="panel diagnostics">',
        "<h2>Diagnostics / Safety Scan Panel</h2>",
        '<dl class="summary-list">',
        *(_row(label, value) for label, value in diagnostics.items()),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>Boundary Copy</h2>",
        "<ul>",
        *(_li(copy) for copy in (*shell_props.boundary_copy, "Discovery only", "No filesystem scan", "No DB read")),
        "</ul>",
        "</section>",
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts)


def _render_group(
    *,
    group_id: str,
    title: str,
    badge: str,
    item_ids: Sequence[str],
    items: Sequence[Any],
) -> str:
    group_items = [item for item in items if item.item_id in set(item_ids)]
    rows = "\n".join(_render_artifact_row(item) for item in group_items)
    return "\n".join(
        (
            '<section class="artifact-group">',
            f"<h3>{_e(title)}</h3>",
            f'<p class="group-badge">{_e(badge)}</p>',
            f'<p class="group-id">{_e(group_id)}</p>',
            '<div class="table-wrap">',
            "<table>",
            "<thead>",
            "<tr>",
            "<th>artifact id</th>",
            "<th>display name</th>",
            "<th>source mode</th>",
            "<th>artifact kind</th>",
            "<th>safety status</th>",
            "<th>run id</th>",
            "<th>path label</th>",
            "<th>path fingerprint</th>",
            "<th>content fingerprint</th>",
            "<th>boundary flags</th>",
            "</tr>",
            "</thead>",
            "<tbody>",
            rows,
            "</tbody>",
            "</table>",
            "</div>",
            "</section>",
        )
    )


def _render_artifact_row(item: Any) -> str:
    boundary_flags = "; ".join(
        (
            "not authoritative",
            "no canonical mutation",
            "no DB write",
            "no review enqueue",
            "no table-loop",
            "no behavior memory update",
        )
    )
    return "\n".join(
        (
            "<tr>",
            f"<td>{_e(item.artifact_id)}</td>",
            f"<td>{_e(item.display_name)}</td>",
            f"<td>{_e(item.source_mode.value if item.source_mode else '')}</td>",
            f"<td>{_e(item.artifact_kind.value if item.artifact_kind else '')}</td>",
            f"<td>{_e(item.safety_status.value if item.safety_status else '')}</td>",
            f"<td>{_e(item.run_id or '')}</td>",
            f"<td>{_e(item.path_label)}</td>",
            f"<td>{_e(item.path_fingerprint)}</td>",
            f"<td>{_e(item.content_fingerprint or '')}</td>",
            f"<td>{_e(boundary_flags)}</td>",
            "</tr>",
        )
    )


def _render_section(title: str, summary: str) -> str:
    return "\n".join(
        (
            '<section class="panel placeholder">',
            f"<h2>{_e(title)}</h2>",
            f"<p>{_e(_section_summary(title, summary))}</p>",
            "</section>",
        )
    )


def _section_summary(title: str, summary: str) -> str:
    additions = {
        "Run Launcher Placeholder": (
            " Fake full-auto launcher stays inert; Disabled until explicit preflight."
        ),
        "Run History / Replay Placeholder": " Replay/export refs only; no canonical session snapshot.",
        "Observer Report Viewer Placeholder": " Timeline and proposed consequence summaries only.",
        "Review Handoff Viewer Placeholder": (
            " Review handoff package is evidence only; not DraftAction; not ReviewedAction."
        ),
    }
    return f"{summary}{additions.get(title, '')}"


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_output_path(path: Path) -> str | None:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in path.parts:
        return "Output path traversal is forbidden."
    if _scan_forbidden_text(str(path)) is not None:
        return "Output path contains forbidden sandbox marker text."
    return None


def _scan_payloads(*payloads: Mapping[str, Any]) -> str | None:
    return _scan_forbidden_text(
        *(
            value
            for payload in payloads
            for value in _payload_string_values(payload)
        )
    )


def _payload_string_values(payload: Any) -> tuple[str, ...]:
    if isinstance(payload, str):
        return (payload,)
    if isinstance(payload, Mapping):
        return tuple(
            value
            for item in payload.values()
            for value in _payload_string_values(item)
        )
    if isinstance(payload, Sequence) and not isinstance(payload, (bytes, bytearray)):
        return tuple(value for item in payload for value in _payload_string_values(item))
    return ()


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_phrases("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    return None


def _strip_allowed_boundary_phrases(text: str) -> str:
    replacements = {
        "No filesystem scan": "filesystem-scan-not-run",
        "No DB read": "db-read-not-run",
        "No DB write": "db-write-not-run",
        "No provider required": "provider-not-required",
        "No canonical mutation": "canonical-not-mutated",
        "No review enqueue": "review-not-enqueued",
        "No table-loop": "table-loop-not-run",
        "No behavior memory update": "behavior-memory-not-updated",
        "no_canonical_mutation": "canonical-not-mutated-flag",
        "no_review_enqueue": "review-not-enqueued-flag",
        "no_table_loop": "table-loop-not-run-flag",
        "no_behavior_memory_update": "behavior-memory-not-updated-flag",
        "Not authoritative": "not-authoritative-boundary",
        "not DraftAction": "not-draft-action-boundary",
        "not ReviewedAction": "not-reviewed-action-boundary",
        "Disabled until explicit preflight": "future-gated-preflight",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _card(title: str, body: str) -> str:
    return f"<article><h3>{_e(title)}</h3><p>{_e(body)}</p></article>"


def _badge(text: str) -> str:
    return f'<span class="badge">{_e(text)}</span>'


def _li(text: str) -> str:
    return f"<li>{_e(text)}</li>"


def _row(label: str, value: Any) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>"


def _e(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(stream: TextIO, code: str, message: str, field: str | None = None) -> None:
    _write_json(stream, {"ok": False, "error": {"code": code, "message": message, "field": field}})


def _css() -> str:
    return """
:root {
  color: #20211d;
  background: #f4ead8;
  font-family: Cambria, Georgia, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 16% 8%, rgba(64, 104, 92, 0.24), transparent 26rem),
    radial-gradient(circle at 86% 18%, rgba(212, 132, 74, 0.24), transparent 24rem),
    linear-gradient(135deg, #fbf1dc 0%, #ead8bd 54%, #cab08a 100%);
}
.shell {
  max-width: 1240px;
  margin: 0 auto;
  padding: 42px 24px 72px;
}
.hero, .panel {
  background: rgba(255, 251, 241, 0.9);
  border: 1px solid rgba(66, 45, 31, 0.18);
  border-radius: 28px;
  box-shadow: 0 20px 56px rgba(56, 39, 27, 0.14);
}
.hero {
  padding: 38px;
  margin-bottom: 22px;
}
.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.16em;
  color: #6f4f30;
  font-size: 0.78rem;
}
h1, h2, h3 {
  color: #2a251f;
  margin: 0 0 12px;
}
h1 {
  font-size: clamp(2.5rem, 7vw, 6.2rem);
  line-height: 0.9;
}
.hero-copy {
  max-width: 780px;
  font-size: 1.1rem;
}
.badge-row, .cards {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.badge, .group-badge {
  display: inline-flex;
  border: 1px solid rgba(89, 87, 53, 0.26);
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(255, 244, 222, 0.76);
  color: #5a4e24;
  font-weight: 700;
}
.panel {
  padding: 24px;
  margin: 18px 0;
}
.cards article {
  flex: 1 1 190px;
  border: 1px solid rgba(66, 45, 31, 0.15);
  border-radius: 20px;
  padding: 16px;
  background: rgba(251, 246, 235, 0.92);
}
.artifact-group {
  margin-top: 24px;
  padding-top: 18px;
  border-top: 1px solid rgba(66, 45, 31, 0.16);
}
.group-id {
  color: #6f4f30;
  font-size: 0.85rem;
}
.table-wrap {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 12px;
  font-size: 0.86rem;
}
th, td {
  border-bottom: 1px solid rgba(66, 45, 31, 0.13);
  padding: 10px 8px;
  text-align: left;
  vertical-align: top;
}
th {
  color: #5a4e24;
  background: rgba(237, 222, 190, 0.62);
}
td {
  overflow-wrap: anywhere;
}
.summary-list {
  display: grid;
  grid-template-columns: minmax(190px, 300px) 1fr;
  gap: 8px 18px;
}
dt {
  font-weight: 700;
  color: #5a4e24;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
