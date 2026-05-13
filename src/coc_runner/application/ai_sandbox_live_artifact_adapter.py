from __future__ import annotations

import html
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
)


JsonObject = dict[str, Any]

_ARTIFACT_SCHEMA_VERSION = "live_shadow_loop_artifact.v1"
_DEFAULT_TITLE = "AI Sandbox Live Shadow Loop Preview"

_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "raw_transport_body",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
)
_DIRECT_OR_AUTONOMOUS_MARKERS = (
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "autonomous campaign",
    "production ai enabled",
    "auto approve enabled",
)
_TABLE_LOOP_MARKERS = (
    "table_loop",
    "table-loop",
    "table loop",
)
_SAFE_BOUNDARY_PHRASES = (
    "no_auto_approve",
    "no auto approve",
    "no-auto-approve",
    "no_table_loop",
    "no table-loop",
    "no table loop",
    "no-table-loop",
)


class AiSandboxLiveArtifactViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxLiveArtifactViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxLiveArtifactViolationSeverity = (
        AiSandboxLiveArtifactViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxLiveArtifactValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxLiveArtifactViolation, ...]
    warnings: tuple[AiSandboxLiveArtifactViolation, ...] = ()
    policy_decision: str = "reject"

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxLiveArtifactBundle:
    output_dir: Path
    read_model_json: Path
    preview_markdown: Path
    report_html: Path
    run_summary_markdown: Path
    smoke_placeholder_json: Path

    @classmethod
    def for_output_dir(cls, output_dir: Path | str) -> "AiSandboxLiveArtifactBundle":
        root = Path(output_dir)
        return cls(
            output_dir=root,
            read_model_json=root / "live-shadow-loop-read-model.json",
            preview_markdown=root / "live-shadow-loop-preview.md",
            report_html=root / "live-shadow-loop-report.html",
            run_summary_markdown=root / "live-shadow-loop-run-summary.md",
            smoke_placeholder_json=root / "live-shadow-loop-smoke-placeholder.json",
        )

    def files(self) -> JsonObject:
        return {
            "read_model_json": str(self.read_model_json),
            "preview_markdown": str(self.preview_markdown),
            "report_html": str(self.report_html),
            "run_summary_markdown": str(self.run_summary_markdown),
            "smoke_placeholder_json": str(self.smoke_placeholder_json),
        }


@dataclass(frozen=True)
class AiSandboxLiveArtifactInput:
    session_id: str
    scenario_title: str
    scene_label: str
    base_state_version: int
    stop_reason: str
    rounds_completed: int
    max_rounds: int
    db_pre_snapshot_metadata: Mapping[str, Any] | None
    db_post_snapshot_metadata: Mapping[str, Any] | None
    db_unchanged: bool
    visible_summary_refs_metadata: Sequence[Mapping[str, Any]]
    dry_run_results_metadata: Sequence[Mapping[str, Any]]
    collected_proposals: Sequence[AiSandboxLiveCollectedProposal | Mapping[str, Any]]
    synthetic_memory_digest_metadata: Mapping[str, Any] | None
    output_dir: str
    title: str = _DEFAULT_TITLE
    request_flags: Mapping[str, bool] | None = None
    canonical_state_mutated: bool = False
    not_authoritative: bool = True
    requires_human_review: bool = True
    warnings: Sequence[str] = ()

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        scenario_title: str,
        scene_label: str,
        base_state_version: int,
        stop_reason: str,
        rounds_completed: int,
        max_rounds: int,
        db_pre_snapshot_metadata: Mapping[str, Any] | None,
        db_post_snapshot_metadata: Mapping[str, Any] | None,
        db_unchanged: bool,
        visible_summary_refs_metadata: Sequence[Mapping[str, Any]] = (),
        dry_run_results_metadata: Sequence[Mapping[str, Any]] = (),
        collected_proposals: Sequence[AiSandboxLiveCollectedProposal | Mapping[str, Any]] = (),
        synthetic_memory_digest_metadata: Mapping[str, Any] | None = None,
        output_dir: str,
        title: str = _DEFAULT_TITLE,
        request_flags: Mapping[str, bool] | None = None,
        canonical_state_mutated: bool = False,
        not_authoritative: bool = True,
        requires_human_review: bool = True,
        warnings: Sequence[str] = (),
    ) -> "AiSandboxLiveArtifactInput":
        return cls(
            session_id=_normalize_text(session_id),
            scenario_title=_normalize_text(scenario_title),
            scene_label=_normalize_text(scene_label),
            base_state_version=int(base_state_version),
            stop_reason=_normalize_text(stop_reason),
            rounds_completed=int(rounds_completed),
            max_rounds=int(max_rounds),
            db_pre_snapshot_metadata=db_pre_snapshot_metadata,
            db_post_snapshot_metadata=db_post_snapshot_metadata,
            db_unchanged=bool(db_unchanged),
            visible_summary_refs_metadata=tuple(visible_summary_refs_metadata),
            dry_run_results_metadata=tuple(dry_run_results_metadata),
            collected_proposals=tuple(collected_proposals),
            synthetic_memory_digest_metadata=synthetic_memory_digest_metadata,
            output_dir=_normalize_text(output_dir),
            title=_normalize_text(title) or _DEFAULT_TITLE,
            request_flags=dict(request_flags or {}),
            canonical_state_mutated=bool(canonical_state_mutated),
            not_authoritative=bool(not_authoritative),
            requires_human_review=bool(requires_human_review),
            warnings=tuple(_normalize_text(warning) for warning in warnings if _normalize_text(warning)),
        )


@dataclass(frozen=True)
class AiSandboxLiveArtifactWriteResult:
    success: bool
    bundle: AiSandboxLiveArtifactBundle
    validation: AiSandboxLiveArtifactValidationResult
    file_sizes: Mapping[str, int]
    safety_scan_passed: bool
    warnings: tuple[str, ...]
    log_metadata: Mapping[str, Any]

    def to_payload(self) -> JsonObject:
        return {
            "success": self.success,
            "files": self.bundle.files(),
            "file_sizes": dict(self.file_sizes),
            "safety_scan_passed": self.safety_scan_passed,
            "warnings": list(self.warnings),
            "validation": self.validation.to_payload(),
            "log_metadata": dict(self.log_metadata),
        }


class AiSandboxLiveArtifactPolicy:
    def validate_input(
        self,
        request: AiSandboxLiveArtifactInput,
    ) -> AiSandboxLiveArtifactValidationResult:
        errors: list[AiSandboxLiveArtifactViolation] = []
        if not request.session_id:
            errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
        if not request.output_dir:
            errors.append(_error("missing_output_dir", "output_dir is required.", "output_dir"))
        elif _has_path_traversal(request.output_dir):
            errors.append(_error("unsafe_output_dir", "output_dir cannot include path traversal.", "output_dir"))
        if request.canonical_state_mutated:
            errors.append(
                _error(
                    "canonical_state_mutated",
                    "Live artifact input must remain canonical_state_mutated=false.",
                    "canonical_state_mutated",
                )
            )
        if not request.not_authoritative:
            errors.append(_error("not_authoritative_required", "not_authoritative must be true.", "not_authoritative"))
        if not request.requires_human_review:
            errors.append(
                _error(
                    "requires_human_review_required",
                    "requires_human_review must be true.",
                    "requires_human_review",
                )
            )
        _validate_request_flags(request.request_flags or {}, errors)
        if not request.stop_reason:
            errors.append(_error("missing_stop_reason", "stop_reason is required.", "stop_reason"))
        if request.db_unchanged and (
            not request.db_pre_snapshot_metadata or not request.db_post_snapshot_metadata
        ):
            errors.append(
                _error(
                    "missing_db_pre_post_metadata",
                    "DB pre/post metadata is required when db_unchanged is true.",
                    "db_pre_post",
                )
            )
        errors.extend(_scan_value_for_markers(_input_scan_payload(request), field="artifact_input"))

        if errors:
            return AiSandboxLiveArtifactValidationResult(
                is_valid=False,
                errors=tuple(errors),
                policy_decision="reject",
            )
        return AiSandboxLiveArtifactValidationResult(
            is_valid=True,
            errors=(),
            warnings=(
                AiSandboxLiveArtifactViolation(
                    code="artifact_only",
                    message="Live artifact adapter writes local artifacts only.",
                    severity=AiSandboxLiveArtifactViolationSeverity.WARNING,
                ),
            ),
            policy_decision="allow_live_artifact_write",
        )

    def validate_bundle(
        self,
        bundle: AiSandboxLiveArtifactBundle,
    ) -> AiSandboxLiveArtifactValidationResult:
        try:
            root = bundle.output_dir.resolve()
            for path in (
                bundle.read_model_json,
                bundle.preview_markdown,
                bundle.report_html,
                bundle.run_summary_markdown,
                bundle.smoke_placeholder_json,
            ):
                path.resolve().relative_to(root)
        except ValueError:
            return AiSandboxLiveArtifactValidationResult(
                is_valid=False,
                errors=(
                    _error(
                        "output_path_outside_output_dir",
                        "Artifact path must remain inside output_dir.",
                        "output_dir",
                    ),
                ),
                policy_decision="reject",
            )
        return AiSandboxLiveArtifactValidationResult(
            is_valid=True,
            errors=(),
            warnings=(),
            policy_decision="allow_bundle",
        )

    def scan_text(self, text: str) -> tuple[bool, tuple[str, ...]]:
        markers = tuple(
            dict.fromkeys(
                error.code
                for error in _scan_value_for_markers(
                    {"generated": text},
                    field="generated_text",
                )
            )
        )
        return not markers, markers


class AiSandboxLiveArtifactAdapter:
    def __init__(
        self,
        *,
        policy: AiSandboxLiveArtifactPolicy | None = None,
    ) -> None:
        self._policy = policy or AiSandboxLiveArtifactPolicy()

    def write_artifacts(
        self,
        request: AiSandboxLiveArtifactInput,
    ) -> AiSandboxLiveArtifactWriteResult:
        bundle = AiSandboxLiveArtifactBundle.for_output_dir(request.output_dir or ".")
        bundle_validation = self._policy.validate_bundle(bundle)
        validation = self._policy.validate_input(request)
        if not bundle_validation.is_valid:
            return _result(
                request=request,
                bundle=bundle,
                validation=bundle_validation,
                success=False,
                safety_scan_passed=False,
                file_sizes={},
                warnings=_codes(bundle_validation),
            )
        if not validation.is_valid:
            validation_codes = _codes(validation)
            if "missing_output_dir" in validation_codes or "unsafe_output_dir" in validation_codes:
                return _result(
                    request=request,
                    bundle=bundle,
                    validation=validation,
                    success=False,
                    safety_scan_passed=False,
                    file_sizes={},
                    warnings=validation_codes,
                )
            file_sizes = _write_safe_failure_summary(
                bundle,
                validation_codes=validation_codes,
            )
            return _result(
                request=request,
                bundle=bundle,
                validation=validation,
                success=False,
                safety_scan_passed=False,
                file_sizes=file_sizes,
                warnings=validation_codes,
            )

        payload = _json_payload(request, bundle)
        markdown = _markdown_report(request)
        html_report = _html_report(request)
        run_summary = _run_summary(request)
        smoke_placeholder = _smoke_placeholder_payload(request, bundle)
        generated_text = "\n".join(
            (
                json.dumps(payload, ensure_ascii=False, sort_keys=True),
                markdown,
                html_report,
                run_summary,
                json.dumps(smoke_placeholder, ensure_ascii=False, sort_keys=True),
            )
        )
        scan_ok, scan_markers = self._policy.scan_text(generated_text)
        if not scan_ok:
            file_sizes = _write_safe_failure_summary(
                bundle,
                validation_codes=scan_markers,
            )
            return _result(
                request=request,
                bundle=bundle,
                validation=validation,
                success=False,
                safety_scan_passed=False,
                file_sizes=file_sizes,
                warnings=scan_markers,
            )

        bundle.output_dir.mkdir(parents=True, exist_ok=True)
        _write_json(bundle.read_model_json, payload)
        bundle.preview_markdown.write_text(markdown, encoding="utf-8")
        bundle.report_html.write_text(html_report, encoding="utf-8")
        bundle.run_summary_markdown.write_text(run_summary, encoding="utf-8")
        _write_json(bundle.smoke_placeholder_json, smoke_placeholder)
        return _result(
            request=request,
            bundle=bundle,
            validation=validation,
            success=True,
            safety_scan_passed=True,
            file_sizes=_file_sizes(bundle),
            warnings=tuple(request.warnings),
        )


def _json_payload(
    request: AiSandboxLiveArtifactInput,
    bundle: AiSandboxLiveArtifactBundle,
) -> JsonObject:
    return {
        "artifact_schema_version": _ARTIFACT_SCHEMA_VERSION,
        "title": request.title,
        "session_id": request.session_id,
        "scenario_title": request.scenario_title,
        "scene_label": request.scene_label,
        "base_state_version": request.base_state_version,
        "stop_reason": request.stop_reason,
        "rounds_completed": request.rounds_completed,
        "max_rounds": request.max_rounds,
        "db_unchanged": request.db_unchanged,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "request_flags": _request_flags_payload(request.request_flags or {}),
        "db_probe": {
            "pre": _safe_metadata(request.db_pre_snapshot_metadata or {}),
            "post": _safe_metadata(request.db_post_snapshot_metadata or {}),
        },
        "visible_summary_refs": [
            _safe_metadata(item) for item in request.visible_summary_refs_metadata
        ],
        "dry_run_results": [
            _safe_metadata(item) for item in request.dry_run_results_metadata
        ],
        "collected_proposals": [
            _proposal_payload(item) for item in request.collected_proposals
        ],
        "synthetic_memory_digest": _safe_metadata(
            request.synthetic_memory_digest_metadata or {}
        ),
        "artifact_files": _bundle_file_names(bundle),
        "warnings": list(request.warnings),
    }


def _markdown_report(request: AiSandboxLiveArtifactInput) -> str:
    lines = [
        f"# {_markdown_text(request.title)}",
        "",
        (
            "> Dev-only live-adapter artifact. Not authoritative. No DB write. "
            "No model call is performed by this artifact adapter. No auto approve. "
            "No table-loop."
        ),
        "",
        f"- Scenario: {_markdown_text(request.scenario_title)}",
        f"- Scene: {_markdown_text(request.scene_label)}",
        f"- Base state version: {request.base_state_version}",
        f"- Max rounds: {request.max_rounds}",
        f"- Rounds completed: {request.rounds_completed}",
        f"- Stop reason: {_markdown_text(request.stop_reason)}",
        f"- DB unchanged: {str(request.db_unchanged).lower()}",
        "- canonical_state_mutated: false",
        "- not_authoritative: true",
        "- requires_human_review: true",
        "",
        "## Collected Proposals",
        "",
    ]
    if not request.collected_proposals:
        lines.append("- No collected proposals.")
    for proposal in request.collected_proposals:
        payload = _proposal_payload(proposal)
        lines.append(
            "- "
            f"{_markdown_text(payload.get('actor_id', 'unknown'))} "
            f"({_markdown_text(payload.get('role', 'unknown'))}) "
            f"action={_markdown_text(payload.get('action_label', 'unknown'))} "
            f"fingerprint={_markdown_text(payload.get('proposal_fingerprint', 'missing'))}"
        )
        lines.append(f"  summary: {_markdown_text(payload.get('summary', ''))}")
    lines.extend(
        [
            "",
            "## DB Pre/Post",
            "",
            f"- pre: {_markdown_text(_compact_metadata(request.db_pre_snapshot_metadata or {}))}",
            f"- post: {_markdown_text(_compact_metadata(request.db_post_snapshot_metadata or {}))}",
            "",
            "## Safety",
            "",
            "- live-adapter: true",
            "- shadow loop: true",
            "- synthetic memory: true",
            "- not authoritative",
            "- requires human review",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        ]
    )
    return "\n".join(lines)


def _html_report(request: AiSandboxLiveArtifactInput) -> str:
    cards = (
        _summary_card("live-adapter", "true"),
        _summary_card("not authoritative", "true"),
        _summary_card("no DB write", "true"),
        _summary_card("no model call", "true"),
        _summary_card("no auto approve", "true"),
        _summary_card("no table-loop", "true"),
        _summary_card("DB unchanged", str(request.db_unchanged).lower()),
        _summary_card("stop reason", request.stop_reason),
    )
    proposals = "\n".join(_proposal_card(item) for item in request.collected_proposals)
    if not proposals:
        proposals = '<article class="proposal-card"><h3>No collected proposals</h3></article>'
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{_e(request.title)}</title>",
            f"<style>{_CSS}</style>",
            "</head>",
            "<body>",
            '<main class="shell">',
            '<section class="hero">',
            "<p>Dev-only · live-adapter · shadow loop artifact</p>",
            f"<h1>{_e(request.title)}</h1>",
            (
                "<strong>AI Sandbox Live Shadow Loop Preview</strong>"
                "<span>synthetic memory preview；not authoritative；"
                "no DB write；no model call；no auto approve；no table-loop；"
                "requires human review。</span>"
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
            '<section class="panel">',
            "<h2>Collected Proposals</h2>",
            proposals,
            "</section>",
            '<section class="panel">',
            "<h2>DB Pre/Post</h2>",
            "<ul>",
            f"<li>pre: {_e(_compact_metadata(request.db_pre_snapshot_metadata or {}))}</li>",
            f"<li>post: {_e(_compact_metadata(request.db_post_snapshot_metadata or {}))}</li>",
            "</ul>",
            "</section>",
            '<section class="panel safety">',
            "<h2>Safety</h2>",
            "<ul>",
            "<li>canonical_state_mutated=false</li>",
            "<li>not_authoritative=true</li>",
            "<li>requires_human_review=true</li>",
            "<li>No DraftAction or ReviewedAction is created by this adapter.</li>",
            "</ul>",
            "</section>",
            '<details class="panel">',
            "<summary>Sanitized metadata</summary>",
            "<ul>",
            f"<li>visible summary refs: {_e(len(request.visible_summary_refs_metadata))}</li>",
            f"<li>dry-run results: {_e(len(request.dry_run_results_metadata))}</li>",
            f"<li>warnings: {_e(', '.join(request.warnings) or 'none')}</li>",
            "</ul>",
            "</details>",
            "</main>",
            "</body>",
            "</html>",
            "",
        )
    )


def _proposal_card(proposal: AiSandboxLiveCollectedProposal | Mapping[str, Any]) -> str:
    payload = _proposal_payload(proposal)
    return (
        '<article class="proposal-card">'
        f"<h3>{_e(payload.get('actor_id', 'unknown'))}</h3>"
        f"<p><strong>Role:</strong> {_e(payload.get('role', 'unknown'))}</p>"
        f"<p><strong>Action:</strong> {_e(payload.get('action_label', 'unknown'))}</p>"
        f"<p>{_e(payload.get('summary', ''))}</p>"
        f"<p><code>{_e(payload.get('proposal_fingerprint', 'missing'))}</code></p>"
        "</article>"
    )


def _summary_card(label: str, value: Any) -> str:
    return (
        '<article class="summary-card">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(value)}</strong>"
        "</article>"
    )


def _run_summary(request: AiSandboxLiveArtifactInput) -> str:
    return "\n".join(
        (
            "# Live Shadow Loop Run Summary",
            "",
            f"- success: {request.stop_reason == 'max_rounds_reached'}",
            f"- stop_reason: {_markdown_text(request.stop_reason)}",
            f"- rounds_completed: {request.rounds_completed}",
            f"- db_unchanged: {str(request.db_unchanged).lower()}",
            "- live-adapter: true",
            "- canonical_state_mutated: false",
            "- not_authoritative: true",
            "- requires_human_review: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        )
    )


def _smoke_placeholder_payload(
    request: AiSandboxLiveArtifactInput,
    bundle: AiSandboxLiveArtifactBundle,
) -> JsonObject:
    return {
        "success": None,
        "kind": "live_shadow_loop_smoke_placeholder",
        "html_path": bundle.report_html.name,
        "stop_reason": request.stop_reason,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review": True,
    }


def _proposal_payload(proposal: AiSandboxLiveCollectedProposal | Mapping[str, Any]) -> JsonObject:
    if isinstance(proposal, AiSandboxLiveCollectedProposal):
        return {
            "actor_id": proposal.actor_id,
            "role": proposal.role.value,
            "round_index": proposal.round_index,
            "proposal_kind": "collected_proposal",
            "summary": proposal.summary,
            "action_label": proposal.action_label,
            "rationale_summary": proposal.rationale_summary,
            "proposal_fingerprint": proposal.proposal_fingerprint,
            "validation_status": proposal.validation_status,
            "warnings": list(proposal.warnings),
            "canonical_state_mutated": False,
            "not_authoritative": True,
            "requires_human_review": True,
        }
    return _safe_metadata(proposal)


def _request_flags_payload(flags: Mapping[str, bool]) -> JsonObject:
    return {
        "dry_run_only": bool(flags.get("dry_run_only")),
        "no_auto_approve": bool(flags.get("no_auto_approve")),
        "no_table_loop": bool(flags.get("no_table_loop")),
        "no_review_enqueue": bool(flags.get("no_review_enqueue")),
        "allow_localhost_provider": bool(flags.get("allow_localhost_provider")),
    }


def _bundle_file_names(bundle: AiSandboxLiveArtifactBundle) -> JsonObject:
    return {
        "read_model_json": bundle.read_model_json.name,
        "preview_markdown": bundle.preview_markdown.name,
        "report_html": bundle.report_html.name,
        "run_summary_markdown": bundle.run_summary_markdown.name,
        "smoke_placeholder_json": bundle.smoke_placeholder_json.name,
    }


def _validate_request_flags(
    flags: Mapping[str, bool],
    errors: list[AiSandboxLiveArtifactViolation],
) -> None:
    required_true = {
        "dry_run_only": "dry_run_only_required",
        "no_auto_approve": "no_auto_approve_required",
        "no_table_loop": "no_table_loop_required",
        "no_review_enqueue": "no_review_enqueue_required",
    }
    for flag, code in required_true.items():
        if not flags.get(flag):
            errors.append(_error(code, f"{flag} must be true.", f"request_flags.{flag}"))


def _input_scan_payload(request: AiSandboxLiveArtifactInput) -> JsonObject:
    return {
        "session_id": request.session_id,
        "scenario_title": request.scenario_title,
        "scene_label": request.scene_label,
        "stop_reason": request.stop_reason,
        "db_pre_snapshot_metadata": request.db_pre_snapshot_metadata,
        "db_post_snapshot_metadata": request.db_post_snapshot_metadata,
        "visible_summary_refs_metadata": list(request.visible_summary_refs_metadata),
        "dry_run_results_metadata": list(request.dry_run_results_metadata),
        "collected_proposals": [
            _proposal_payload(proposal) for proposal in request.collected_proposals
        ],
        "synthetic_memory_digest_metadata": request.synthetic_memory_digest_metadata,
        "warnings": list(request.warnings),
    }


def _scan_value_for_markers(
    value: Any,
    *,
    field: str,
) -> tuple[AiSandboxLiveArtifactViolation, ...]:
    for path, text in _iter_text(value, root=field):
        lowered = _strip_safe_boundary_phrases(text.casefold())
        if any(marker in lowered for marker in _RAW_OR_SECRET_MARKERS):
            return (
                _error(
                    "safety_marker_rejected",
                    "Artifact input contains raw or secret markers.",
                    path,
                ),
            )
        if any(marker in lowered for marker in _DIRECT_OR_AUTONOMOUS_MARKERS):
            return (
                _error(
                    "direct_mutation_marker_rejected",
                    "Artifact input contains direct mutation, approve, or autonomous markers.",
                    path,
                ),
            )
        if any(marker in lowered for marker in _TABLE_LOOP_MARKERS):
            return (
                _error(
                    "table_loop_marker_rejected",
                    "Artifact input contains table-loop markers.",
                    path,
                ),
            )
    return ()


def _iter_text(value: Any, *, root: str) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    _collect_text(value, root=root, items=items)
    return tuple(items)


def _collect_text(value: Any, *, root: str, items: list[tuple[str, str]]) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            path = f"{root}.{key_text}"
            items.append((path, key_text))
            _collect_text(nested, root=path, items=items)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, nested in enumerate(value):
            _collect_text(nested, root=f"{root}.{index}", items=items)
        return
    if isinstance(value, str):
        items.append((root, value))


def _strip_safe_boundary_phrases(value: str) -> str:
    normalized = value
    for phrase in _SAFE_BOUNDARY_PHRASES:
        normalized = normalized.replace(phrase, "")
    return normalized


def _write_safe_failure_summary(
    bundle: AiSandboxLiveArtifactBundle,
    *,
    validation_codes: Sequence[str],
) -> Mapping[str, int]:
    bundle.output_dir.mkdir(parents=True, exist_ok=True)
    bundle.run_summary_markdown.write_text(
        _safe_failure_summary(validation_codes),
        encoding="utf-8",
    )
    return {"run_summary_markdown": bundle.run_summary_markdown.stat().st_size}


def _safe_failure_summary(codes: Sequence[str]) -> str:
    safe_codes = sorted({str(code) for code in codes})
    return "\n".join(
        (
            "# Live Shadow Loop Artifact Safety Stop",
            "",
            "Unsafe marker scan or validation failed. Full artifacts were not written.",
            "",
            f"- issue_count: {len(safe_codes)}",
            "- canonical_state_mutated: false",
            "- not_authoritative: true",
            "- requires_human_review: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        )
    )


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _file_sizes(bundle: AiSandboxLiveArtifactBundle) -> Mapping[str, int]:
    return {
        "read_model_json": bundle.read_model_json.stat().st_size,
        "preview_markdown": bundle.preview_markdown.stat().st_size,
        "report_html": bundle.report_html.stat().st_size,
        "run_summary_markdown": bundle.run_summary_markdown.stat().st_size,
        "smoke_placeholder_json": bundle.smoke_placeholder_json.stat().st_size,
    }


def _result(
    *,
    request: AiSandboxLiveArtifactInput,
    bundle: AiSandboxLiveArtifactBundle,
    validation: AiSandboxLiveArtifactValidationResult,
    success: bool,
    safety_scan_passed: bool,
    file_sizes: Mapping[str, int],
    warnings: Sequence[str],
) -> AiSandboxLiveArtifactWriteResult:
    return AiSandboxLiveArtifactWriteResult(
        success=success,
        bundle=bundle,
        validation=validation,
        file_sizes=dict(file_sizes),
        safety_scan_passed=safety_scan_passed,
        warnings=tuple(warnings),
        log_metadata={
            "session_id": request.session_id,
            "stop_reason": request.stop_reason,
            "rounds_completed": request.rounds_completed,
            "db_unchanged": request.db_unchanged,
            "canonical_state_mutated": False,
            "not_authoritative": True,
            "requires_human_review": True,
            "file_count": len(file_sizes),
            "validation_codes": _codes(validation),
        },
    )


def _safe_metadata(metadata: Mapping[str, Any]) -> JsonObject:
    allowed: JsonObject = {}
    for key, value in metadata.items():
        text_key = str(key)
        if text_key in {
            "session_id",
            "actor_id",
            "role",
            "round_index",
            "state_version",
            "base_state_version",
            "draft_count",
            "reviewed_count",
            "authoritative_count",
            "fingerprint",
            "context_fingerprint",
            "summary_fingerprint",
            "synthetic_memory_fingerprint",
            "memory_fingerprint",
            "proposal_fingerprint",
            "proposal_kind",
            "action_label",
            "summary",
            "rationale_summary",
            "validation_status",
            "warnings",
            "elapsed_ms",
            "status",
            "canonical_state_mutated",
            "not_authoritative",
            "requires_human_review",
            "visible_public_count",
            "keeper_only_count",
            "actor_private_count",
            "character_count",
            "budget_remaining",
            "drift_risk_level",
        }:
            allowed[text_key] = value
    return allowed


def _compact_metadata(metadata: Mapping[str, Any]) -> str:
    safe = _safe_metadata(metadata)
    return ", ".join(f"{key}={safe[key]}" for key in sorted(safe)) or "missing"


def _codes(validation: AiSandboxLiveArtifactValidationResult) -> tuple[str, ...]:
    return tuple(error.code for error in validation.errors)


def _has_path_traversal(value: str) -> bool:
    return any(part == ".." for part in Path(value).parts)


def _markdown_text(value: Any) -> str:
    return str(value).replace("<", "&lt;").replace(">", "&gt;")


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _normalize_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxLiveArtifactViolation:
    return AiSandboxLiveArtifactViolation(
        code=code,
        message=message,
        field=field,
    )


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
.hero, .panel, .summary-card, .proposal-card {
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
.proposal-card { margin-top: 12px; padding: 16px; border-radius: 18px; }
li, p, pre, code { overflow-wrap: anywhere; }
@media (max-width: 840px) { .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 520px) { .summary-grid { grid-template-columns: 1fr; } }
"""
