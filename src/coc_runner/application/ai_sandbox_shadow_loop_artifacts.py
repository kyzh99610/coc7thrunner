from __future__ import annotations

import html
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowLoopArtifactManifest,
    AiSandboxShadowLoopRunResult,
)
from coc_runner.application.ai_sandbox_shadow_loop_service import (
    AiSandboxShadowLoopServiceResult,
    AiSandboxShadowLoopServiceTrace,
)


JsonObject = dict[str, Any]

_FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "production ai enabled",
    "autonomous campaign",
    "live autonomous",
    "autopilot",
    "auto approve enabled",
)


@dataclass(frozen=True)
class AiSandboxShadowLoopArtifactBundle:
    output_dir: Path
    read_model_json: Path
    preview_markdown: Path
    report_html: Path
    run_summary_markdown: Path
    smoke_placeholder_json: Path

    @classmethod
    def for_output_dir(cls, output_dir: Path | str) -> "AiSandboxShadowLoopArtifactBundle":
        root = Path(output_dir)
        return cls(
            output_dir=root,
            read_model_json=root / "shadow-loop-read-model.json",
            preview_markdown=root / "shadow-loop-preview.md",
            report_html=root / "shadow-loop-report.html",
            run_summary_markdown=root / "shadow-loop-run-summary.md",
            smoke_placeholder_json=root / "shadow-loop-smoke-placeholder.json",
        )


@dataclass(frozen=True)
class AiSandboxShadowLoopArtifactWriteResult:
    success: bool
    bundle: AiSandboxShadowLoopArtifactBundle
    file_sizes: Mapping[str, int]
    safety_scan_passed: bool
    warnings: tuple[str, ...]

    def to_payload(self) -> JsonObject:
        return {
            "success": self.success,
            "output_dir": str(self.bundle.output_dir),
            "files": {
                "read_model_json": str(self.bundle.read_model_json),
                "preview_markdown": str(self.bundle.preview_markdown),
                "report_html": str(self.bundle.report_html),
                "run_summary_markdown": str(self.bundle.run_summary_markdown),
                "smoke_placeholder_json": str(self.bundle.smoke_placeholder_json),
            },
            "file_sizes": dict(self.file_sizes),
            "safety_scan_passed": self.safety_scan_passed,
            "warnings": list(self.warnings),
        }


class AiSandboxShadowLoopArtifactPolicy:
    def scan_text(self, text: str) -> tuple[bool, tuple[str, ...]]:
        lowered = text.casefold()
        markers = tuple(marker for marker in _FORBIDDEN_MARKERS if marker in lowered)
        return not markers, markers

    def validate_bundle(
        self,
        *,
        bundle: AiSandboxShadowLoopArtifactBundle,
    ) -> tuple[bool, tuple[str, ...]]:
        try:
            root = bundle.output_dir.resolve()
            paths = (
                bundle.read_model_json,
                bundle.preview_markdown,
                bundle.report_html,
                bundle.run_summary_markdown,
                bundle.smoke_placeholder_json,
            )
            for path in paths:
                path.resolve().relative_to(root)
        except ValueError:
            return False, ("output_path_outside_output_dir",)
        return True, ()


class AiSandboxShadowLoopArtifactRenderer:
    def __init__(
        self,
        *,
        policy: AiSandboxShadowLoopArtifactPolicy | None = None,
    ) -> None:
        self._policy = policy or AiSandboxShadowLoopArtifactPolicy()

    def write_service_result(
        self,
        *,
        service_result: AiSandboxShadowLoopServiceResult,
        output_dir: Path | str,
        title: str = "AI Sandbox Shadow Loop Preview",
    ) -> AiSandboxShadowLoopArtifactWriteResult:
        bundle = AiSandboxShadowLoopArtifactBundle.for_output_dir(output_dir)
        is_valid_bundle, bundle_warnings = self._policy.validate_bundle(bundle=bundle)
        if not is_valid_bundle:
            return AiSandboxShadowLoopArtifactWriteResult(
                success=False,
                bundle=bundle,
                file_sizes={},
                safety_scan_passed=False,
                warnings=bundle_warnings,
            )

        payload = _json_payload(service_result)
        markdown = _markdown_report(service_result=service_result, title=title)
        html_report = _html_report(service_result=service_result, title=title)
        run_summary = _run_summary(service_result=service_result)
        smoke_placeholder = _smoke_placeholder_payload(service_result)

        generated_text = "\n".join(
            (
                json.dumps(payload, ensure_ascii=False, sort_keys=True),
                markdown,
                html_report,
                run_summary,
                json.dumps(smoke_placeholder, ensure_ascii=False, sort_keys=True),
            )
        )
        scan_ok, scan_warnings = self._policy.scan_text(generated_text)
        bundle.output_dir.mkdir(parents=True, exist_ok=True)

        if not scan_ok:
            safe_summary = _safe_failure_summary(scan_warnings)
            bundle.run_summary_markdown.write_text(safe_summary, encoding="utf-8")
            return AiSandboxShadowLoopArtifactWriteResult(
                success=False,
                bundle=bundle,
                file_sizes={
                    "run_summary_markdown": bundle.run_summary_markdown.stat().st_size,
                },
                safety_scan_passed=False,
                warnings=scan_warnings,
            )

        _write_json(bundle.read_model_json, payload)
        bundle.preview_markdown.write_text(markdown, encoding="utf-8")
        bundle.report_html.write_text(html_report, encoding="utf-8")
        bundle.run_summary_markdown.write_text(run_summary, encoding="utf-8")
        _write_json(bundle.smoke_placeholder_json, smoke_placeholder)

        sizes = {
            "read_model_json": bundle.read_model_json.stat().st_size,
            "preview_markdown": bundle.preview_markdown.stat().st_size,
            "report_html": bundle.report_html.stat().st_size,
            "run_summary_markdown": bundle.run_summary_markdown.stat().st_size,
            "smoke_placeholder_json": bundle.smoke_placeholder_json.stat().st_size,
        }
        return AiSandboxShadowLoopArtifactWriteResult(
            success=True,
            bundle=bundle,
            file_sizes=sizes,
            safety_scan_passed=True,
            warnings=(),
        )


def _json_payload(service_result: AiSandboxShadowLoopServiceResult) -> JsonObject:
    run = service_result.run_result
    request = service_result.plan.request
    return {
        "scenario_title": request.scenario_title,
        "scene_label": request.scene_label,
        "base_state_version": request.base_state_version,
        "max_rounds": request.max_rounds,
        "rounds_completed": run.rounds_completed,
        "stop_reason": run.stop_reason.value,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "db_unchanged": run.db_unchanged,
        "actor_steps": [_actor_step_payload(step) for step in run.actor_steps],
        "artifact_manifest": _manifest_payload(run.artifact_manifest),
        "trace": _trace_summary(service_result.trace),
        "warnings": _warnings_for(service_result),
        "read_model_summary": _read_model_summary(service_result.read_model),
    }


def _actor_step_payload(step: Any) -> JsonObject:
    return {
        "round_index": step.round_index,
        "actor_id": step.actor_id,
        "role": step.role.value,
        "status": step.status.value,
        "stop_reason": step.stop_reason.value if step.stop_reason else None,
        "summary_fingerprint": step.summary_fingerprint,
        "proposal_fingerprint": step.proposal_fingerprint,
        "memory_entry_id": step.memory_entry_id,
        "warnings": list(step.warnings),
    }


def _manifest_payload(manifest: AiSandboxShadowLoopArtifactManifest) -> JsonObject:
    return {
        "output_dir": manifest.output_dir,
        "read_model_json": manifest.read_model_json,
        "preview_markdown": manifest.preview_markdown,
        "report_html": manifest.report_html,
        "smoke_json": manifest.smoke_json,
        "smoke_png": manifest.smoke_png,
        "run_summary_markdown": manifest.run_summary_markdown,
        "write_status": manifest.write_status,
    }


def _trace_summary(trace: AiSandboxShadowLoopServiceTrace) -> JsonObject:
    return {
        "events": list(trace.events),
        "stop_reason": trace.stop_reason.value,
        "port_call_counts": dict(trace.port_call_counts),
        "db_unchanged": trace.db_unchanged,
        "artifact_manifest_status": trace.artifact_manifest_status,
    }


def _read_model_summary(read_model: object | None) -> JsonObject:
    if isinstance(read_model, Mapping):
        return {
            str(key): value
            for key, value in read_model.items()
            if key in {"mode", "rounds", "memory_entry_count", "stop_reason"}
        }
    return {"available": read_model is not None}


def _markdown_report(
    *,
    service_result: AiSandboxShadowLoopServiceResult,
    title: str,
) -> str:
    run = service_result.run_result
    request = service_result.plan.request
    lines = [
        f"# {_markdown_text(title)}",
        "",
        (
            "> Dev-only fake-port shadow loop artifact. Not authoritative. "
            "No DB write. No model call. No auto approve."
        ),
        "",
        f"- Scenario: {_markdown_text(request.scenario_title)}",
        f"- Scene: {_markdown_text(request.scene_label)}",
        f"- Base state version: {request.base_state_version}",
        f"- Max rounds: {request.max_rounds}",
        f"- Rounds completed: {run.rounds_completed}",
        f"- Stop reason: {run.stop_reason.value}",
        f"- DB unchanged: {str(run.db_unchanged).lower()}",
        "- canonical_state_mutated: false",
        "- not_authoritative: true",
        "- requires_human_review: true",
        "",
        "## Shadow Loop Trace",
        "",
    ]
    for round_index in sorted({step.round_index for step in run.actor_steps}):
        lines.append(f"### Round {round_index}")
        for step in [item for item in run.actor_steps if item.round_index == round_index]:
            lines.append(
                "- "
                f"{_markdown_text(step.actor_id)} "
                f"({step.role.value}) "
                f"status={step.status.value} "
                f"stop={step.stop_reason.value if step.stop_reason else 'none'} "
                "synthetic memory / not authoritative"
            )
        lines.append("")
    if not run.actor_steps:
        lines.append("- No actor steps were executed; safe failed summary only.")
        lines.append("")
    lines.extend(
        [
            "## Safety",
            "",
            "- fake-port: true",
            "- shadow loop: true",
            "- synthetic memory: true",
            "- not_authoritative: true",
            "- requires_human_review: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        ]
    )
    return "\n".join(lines)


def _html_report(
    *,
    service_result: AiSandboxShadowLoopServiceResult,
    title: str,
) -> str:
    run = service_result.run_result
    request = service_result.plan.request
    cards = (
        _summary_card("fake-port", "true"),
        _summary_card("not authoritative", "true"),
        _summary_card("no DB write", "true"),
        _summary_card("no model call", "true"),
        _summary_card("no auto approve", "true"),
        _summary_card("no table-loop", "true"),
        _summary_card("stop reason", run.stop_reason.value),
        _summary_card("rounds completed", str(run.rounds_completed)),
    )
    round_cards = "\n".join(_round_card(round_index, run.actor_steps) for round_index in sorted({step.round_index for step in run.actor_steps}))
    if not round_cards:
        round_cards = "<article class=\"round-card\"><h3>Safe summary</h3><p>No actor steps executed.</p></article>"
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{_e(title)}</title>",
            f"<style>{_CSS}</style>",
            "</head>",
            "<body>",
            '<main class="shell">',
            '<section class="hero">',
            "<p>Dev-only · fake-port · shadow loop artifact</p>",
            f"<h1>{_e(title)}</h1>",
            (
                "<strong>AI Sandbox Shadow Loop Preview</strong>"
                "<span>synthetic memory preview；not authoritative；"
                "no DB write；no model call；no auto approve；no table-loop。</span>"
            ),
            "</section>",
            '<section class="summary-grid">',
            *cards,
            "</section>",
            '<section class="panel">',
            "<h2>Scenario</h2>",
            f"<p>{_e(request.scenario_title)} · {_e(request.scene_label)}</p>",
            f"<p>Base state version: {_e(request.base_state_version)}</p>",
            "</section>",
            '<section class="panel safety">',
            "<h2>Safety</h2>",
            "<ul>",
            "<li>canonical_state_mutated=false</li>",
            "<li>not_authoritative=true</li>",
            "<li>requires_human_review=true</li>",
            "<li>Artifacts only under build-artifacts.</li>",
            "</ul>",
            "</section>",
            '<section class="panel">',
            "<h2>Shadow Loop Trace</h2>",
            round_cards,
            "</section>",
            '<details class="panel">',
            "<summary>Trace metadata (sanitized)</summary>",
            "<pre>",
            _e(json.dumps(_trace_summary(service_result.trace), ensure_ascii=False, sort_keys=True)),
            "</pre>",
            "</details>",
            "</main>",
            "</body>",
            "</html>",
            "",
        )
    )


def _round_card(round_index: int, actor_steps: Sequence[Any]) -> str:
    lines = []
    for step in [item for item in actor_steps if item.round_index == round_index]:
        lines.append(
            "<li>"
            f"<strong>{_e(step.actor_id)}</strong> "
            f"<span>{_e(step.role.value)}</span> "
            f"<code>{_e(step.status.value)}</code> "
            "synthetic memory / not authoritative"
            "</li>"
        )
    return (
        '<article class="round-card">'
        f"<h3>Round {_e(round_index)}</h3>"
        f"<ul>{''.join(lines)}</ul>"
        "</article>"
    )


def _summary_card(label: str, value: str) -> str:
    return (
        '<article class="summary-card">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(value)}</strong>"
        "</article>"
    )


def _run_summary(service_result: AiSandboxShadowLoopServiceResult) -> str:
    run = service_result.run_result
    return "\n".join(
        (
            "# Shadow Loop Run Summary",
            "",
            f"- success: {run.stop_reason.value == 'max_rounds_reached'}",
            f"- stop_reason: {run.stop_reason.value}",
            f"- rounds_completed: {run.rounds_completed}",
            f"- db_unchanged: {str(run.db_unchanged).lower()}",
            "- fake-port: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        )
    )


def _smoke_placeholder_payload(service_result: AiSandboxShadowLoopServiceResult) -> JsonObject:
    return {
        "success": None,
        "kind": "shadow_loop_smoke_placeholder",
        "html_path": service_result.run_result.artifact_manifest.report_html,
        "stop_reason": service_result.run_result.stop_reason.value,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review": True,
    }


def _warnings_for(service_result: AiSandboxShadowLoopServiceResult) -> list[str]:
    warnings = ["fake_port_shadow_loop", "synthetic_memory_may_drift"]
    for step in service_result.run_result.actor_steps:
        warnings.extend(step.warnings)
    return list(dict.fromkeys(warnings))


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _safe_failure_summary(markers: Sequence[str]) -> str:
    return "\n".join(
        (
            "# Shadow Loop Artifact Safety Stop",
            "",
            "Unsafe marker scan failed. Full artifacts were not written.",
            "",
            f"- marker_count: {len(set(markers))}",
            "- canonical_state_mutated: false",
            "- not_authoritative: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "",
        )
    )


def _markdown_text(value: Any) -> str:
    return str(value).replace("<", "&lt;").replace(">", "&gt;")


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


_CSS = """
:root {
  --paper: #f5ecd8;
  --ink: #211915;
  --muted: #735f50;
  --line: #d0b78b;
  --panel: rgba(255, 252, 243, 0.94);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at 10% 10%, rgba(54, 91, 118, 0.22), transparent 28rem),
    linear-gradient(135deg, #f9f0dc 0%, #d8c097 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell { width: min(1120px, calc(100vw - 32px)); margin: 0 auto; padding: 30px 0 48px; }
.hero, .panel, .summary-card, .round-card {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 18px 52px rgba(61, 44, 21, 0.12);
}
.hero { padding: 28px; border-radius: 28px; }
.hero p { margin: 0 0 8px; color: var(--muted); font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; }
h1 { margin: 0 0 14px; font-size: clamp(2.1rem, 5vw, 4.4rem); line-height: 0.95; }
.hero strong, .hero span { display: block; line-height: 1.6; }
.summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin: 18px 0; }
.summary-card { min-width: 0; padding: 15px; border-radius: 18px; }
.summary-card span { display: block; color: var(--muted); font-weight: 800; font-size: 0.76rem; text-transform: uppercase; }
.summary-card strong { display: block; margin-top: 7px; overflow-wrap: anywhere; }
.panel { margin-top: 18px; padding: 20px; border-radius: 22px; }
.safety { border-color: rgba(42, 103, 62, 0.38); }
.round-card { margin-top: 12px; padding: 16px; border-radius: 18px; }
li, p, pre, code { overflow-wrap: anywhere; }
pre { white-space: pre-wrap; padding: 12px; border-radius: 14px; background: rgba(0, 0, 0, 0.06); }
@media (max-width: 840px) { .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 520px) { .summary-grid { grid-template-columns: 1fr; } }
"""
