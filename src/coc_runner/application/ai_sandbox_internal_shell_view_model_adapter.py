from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserItem,
    AiSandboxArtifactBrowserSourceMode,
    AiSandboxArtifactBrowserViewModel,
)
from coc_runner.application.ai_sandbox_display_locale import display_locale_payload
from coc_runner.application.ai_sandbox_m0_demo_command_manifest import (
    AiSandboxM0DemoCommandEntry,
    AiSandboxM0DemoCommandManifest,
    AiSandboxM0DemoCommandManifestPolicy,
    MANIFEST_ID,
    build_generated_full_auto_m0_demo_command_manifest,
    build_real_provider_manual_smoke_readiness,
)


JsonObject = dict[str, Any]


class AiSandboxInternalShellActionState(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    FUTURE_GATED = "future_gated"


class AiSandboxInternalShellAdapterViolationCode(StrEnum):
    MISSING_PROPS_ID = "missing_props_id"
    MISSING_HEADER_TITLE = "missing_header_title"
    MISSING_SAFETY_CARDS = "missing_safety_cards"
    MISSING_ARTIFACT_ROWS = "missing_artifact_rows"
    MISSING_BOUNDARY_COPY = "missing_boundary_copy"
    MISSING_DIAGNOSTICS = "missing_diagnostics"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DB_WRITE_REJECTED = "db_write_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    BEHAVIOR_MEMORY_UPDATE_REJECTED = "behavior_memory_update_rejected"
    DISABLED_ACTION_EXPLANATION_REQUIRED = "disabled_action_explanation_required"
    MUTATION_CALLBACK_REJECTED = "mutation_callback_rejected"
    FORBIDDEN_ACTION_ENABLED = "forbidden_action_enabled"
    ARTIFACT_ROW_FINGERPRINT_REQUIRED = "artifact_row_fingerprint_required"
    ARTIFACT_ROW_CANONICAL_MUTATION_REJECTED = "artifact_row_canonical_mutation_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    ACTION_MARKER_REJECTED = "action_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"


class AiSandboxInternalShellAdapterViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class AiSandboxInternalShellSafetyCardProps:
    card_id: str
    label: str
    detail: str
    status: str
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "card_id": self.card_id,
            "label": self.label,
            "detail": self.detail,
            "status": self.status,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxInternalShellModeCardProps:
    mode_id: str
    label: str
    badge: str
    description: str
    enabled: bool
    disabled_reason: str | None = None
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "mode_id": self.mode_id,
            "label": self.label,
            "badge": self.badge,
            "description": self.description,
            "enabled": self.enabled,
            "disabled_reason": self.disabled_reason,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxInternalShellActionProps:
    action_id: str
    label: str
    state: AiSandboxInternalShellActionState
    explanation: str
    metadata: Mapping[str, str] | None = None
    mutation_callback_bound: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "action_id": self.action_id,
            "label": self.label,
            "state": self.state.value,
            "explanation": self.explanation,
            "mutation_callback_bound": self.mutation_callback_bound,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxInternalShellM0DemoCardProps:
    card_id: str
    title: str
    subtitle: str
    status: str
    mode_badges: tuple[str, ...]
    capabilities: tuple[str, ...]
    path_labels: tuple[str, ...]
    command_labels: tuple[str, ...]
    command_copy_actions: tuple[AiSandboxM0DemoCommandEntry, ...]
    real_provider_readiness: Mapping[str, Any]
    disabled_actions: tuple[AiSandboxInternalShellActionProps, ...]
    boundary_copy: tuple[str, ...]
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "card_id": self.card_id,
            "title": self.title,
            "subtitle": self.subtitle,
            "status": self.status,
            "mode_badges": list(self.mode_badges),
            "capabilities": list(self.capabilities),
            "path_labels": list(self.path_labels),
            "command_labels": list(self.command_labels),
            "command_copy_actions": [
                action.to_payload() for action in self.command_copy_actions
            ],
            "real_provider_readiness": dict(self.real_provider_readiness),
            "disabled_actions": [
                action.to_payload() for action in self.disabled_actions
            ],
            "boundary_copy": list(self.boundary_copy),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxInternalShellArtifactRowProps:
    row_id: str
    artifact_id: str
    display_name: str
    artifact_kind: str
    source_mode: str
    safety_status: str
    path_fingerprint: str
    run_id: str | None = None
    content_fingerprint: str | None = None
    boundary_flags: tuple[str, ...] = ()
    action_states: Mapping[str, AiSandboxInternalShellActionState] | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "row_id": self.row_id,
            "artifact_id": self.artifact_id,
            "display_name": self.display_name,
            "artifact_kind": self.artifact_kind,
            "source_mode": self.source_mode,
            "safety_status": self.safety_status,
            "run_id": self.run_id,
            "path_fingerprint": self.path_fingerprint,
            "content_fingerprint": self.content_fingerprint,
            "boundary_flags": list(self.boundary_flags),
            "action_states": {
                key: state.value for key, state in (self.action_states or {}).items()
            },
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


@dataclass(frozen=True)
class AiSandboxInternalShellSectionProps:
    section_id: str
    title: str
    summary: str
    item_count: int
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "section_id": self.section_id,
            "title": self.title,
            "summary": self.summary,
            "item_count": self.item_count,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxInternalShellDiagnosticsProps:
    forbidden_marker_count: int
    misleading_wording_count: int
    source_visual_smoke_result: str
    screenshot_status: str
    artifact_fingerprint: str
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "forbidden_marker_count": self.forbidden_marker_count,
            "misleading_wording_count": self.misleading_wording_count,
            "source_visual_smoke_result": self.source_visual_smoke_result,
            "screenshot_status": self.screenshot_status,
            "artifact_fingerprint": self.artifact_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxInternalShellLandingProps:
    props_id: str
    header_title: str
    header_badges: tuple[str, ...]
    safety_cards: tuple[AiSandboxInternalShellSafetyCardProps, ...]
    mode_cards: tuple[AiSandboxInternalShellModeCardProps, ...]
    artifact_rows: tuple[AiSandboxInternalShellArtifactRowProps, ...]
    section_props: tuple[AiSandboxInternalShellSectionProps, ...]
    disabled_actions: tuple[AiSandboxInternalShellActionProps, ...]
    m0_demo_cards: tuple[AiSandboxInternalShellM0DemoCardProps, ...]
    diagnostics: AiSandboxInternalShellDiagnosticsProps | None
    boundary_copy: tuple[str, ...]
    props_fingerprint: str
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "props_id": self.props_id,
            "header_title": self.header_title,
            "header_badges": list(self.header_badges),
            "safety_cards": [card.to_payload() for card in self.safety_cards],
            "mode_cards": [card.to_payload() for card in self.mode_cards],
            "artifact_rows": [row.to_payload() for row in self.artifact_rows],
            "section_props": [section.to_payload() for section in self.section_props],
            "disabled_actions": [action.to_payload() for action in self.disabled_actions],
            "m0_demo_cards": [card.to_payload() for card in self.m0_demo_cards],
            "diagnostics": self.diagnostics.to_payload() if self.diagnostics else None,
            "boundary_copy": list(self.boundary_copy),
            "props_fingerprint": self.props_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


@dataclass(frozen=True)
class AiSandboxInternalShellAdapterViolation:
    code: AiSandboxInternalShellAdapterViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxInternalShellAdapterViolationSeverity = (
        AiSandboxInternalShellAdapterViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxInternalShellAdapterValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxInternalShellAdapterViolation, ...]
    warnings: tuple[AiSandboxInternalShellAdapterViolation, ...] = ()

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
        }


class AiSandboxInternalShellViewModelAdapter:
    def adapt(self, view_model: AiSandboxArtifactBrowserViewModel) -> AiSandboxInternalShellLandingProps:
        artifact_rows = tuple(_artifact_row_from_item(item) for item in view_model.items)
        props = AiSandboxInternalShellLandingProps(
            props_id=f"internal-shell-props-{view_model.view_id}",
            header_title="AI Sandbox",
            header_badges=(
                "AI 沙盒",
                "Sandbox only",
                "Artifacts only",
                "Not authoritative",
                "No canonical mutation",
            ),
            safety_cards=_safety_cards(),
            mode_cards=_mode_cards(),
            artifact_rows=artifact_rows,
            section_props=_section_props(len(view_model.items)),
            disabled_actions=_disabled_actions(),
            m0_demo_cards=_m0_demo_cards(),
            diagnostics=_diagnostics_from_view_model(view_model),
            boundary_copy=(
                "Sandbox only",
                "Artifacts only",
                "Not authoritative",
                "No canonical mutation",
                "No DB write",
                "No review enqueue",
                "No behavior memory update",
                "Requires human review",
                "Review handoff package is evidence only",
                "Disabled until explicit preflight",
                "not DraftAction",
                "not ReviewedAction",
            ),
            props_fingerprint="",
            metadata={
                "source_view_id": view_model.view_id,
                "source": "phase21g_component_view_model_adapter",
                "storage": "fingerprint_only",
                **display_locale_payload(),
            },
        )
        return replace(props, props_fingerprint=self.compute_props_fingerprint(props))

    def validate_props(
        self,
        props: AiSandboxInternalShellLandingProps,
    ) -> AiSandboxInternalShellAdapterValidationResult:
        errors: list[AiSandboxInternalShellAdapterViolation] = []
        _validate_required_props(props, errors)
        _validate_landing_boundary_flags(props, errors)
        _validate_actions(props.disabled_actions, errors)
        _validate_m0_demo_cards(props.m0_demo_cards, errors)
        _validate_artifact_rows(props.artifact_rows, errors)
        _validate_marker_fields(_props_marker_fields(props), errors)
        return AiSandboxInternalShellAdapterValidationResult(
            is_valid=not errors,
            violations=tuple(errors),
        )

    def compute_props_fingerprint(self, props: AiSandboxInternalShellLandingProps) -> str:
        payload = props.to_payload()
        payload["props_fingerprint"] = ""
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _artifact_row_from_item(item: AiSandboxArtifactBrowserItem) -> AiSandboxInternalShellArtifactRowProps:
    return AiSandboxInternalShellArtifactRowProps(
        row_id=f"row-{item.item_id}",
        artifact_id=item.artifact_id,
        display_name=item.display_name,
        artifact_kind=item.artifact_kind.value if item.artifact_kind else "",
        source_mode=item.source_mode.value if item.source_mode else "",
        safety_status=item.safety_status.value if item.safety_status else "",
        run_id=item.run_id,
        path_fingerprint=item.path_fingerprint,
        content_fingerprint=item.content_fingerprint,
        boundary_flags=(
            "not_authoritative",
            "no_canonical_mutation",
            "no_db_write",
            "no_review_enqueue",
            "no_table_loop",
            "no_behavior_memory_update",
        ),
        action_states={
            "view_metadata": AiSandboxInternalShellActionState.ENABLED,
            "open_report": AiSandboxInternalShellActionState.FUTURE_GATED,
            "enqueue_review": AiSandboxInternalShellActionState.DISABLED,
            "apply_canonical_mutation": AiSandboxInternalShellActionState.DISABLED,
        },
        metadata={
            "source_item_id": item.item_id,
            "source_manifest_id": item.source_manifest_id or "",
            "related_report_id": item.related_report_id or "",
            "related_replay_package_id": item.related_replay_package_id or "",
            "related_handoff_package_id": item.related_handoff_package_id or "",
        },
        not_authoritative=item.not_authoritative,
        canonical_state_mutated=item.canonical_state_mutated,
        db_written=item.db_written,
        review_enqueued=item.review_enqueued,
        table_loop_used=item.table_loop_used,
        behavior_memory_updated=item.behavior_memory_updated,
    )


def _safety_cards() -> tuple[AiSandboxInternalShellSafetyCardProps, ...]:
    return (
        _safety_card("no-db-write", "No DB write", "Route props do not write persistence."),
        _safety_card("no-provider", "No provider required", "Initial render uses static fixtures."),
        _safety_card("no-review-enqueue", "No review enqueue", "Handoff remains evidence only."),
        _safety_card("no-auto-approve", "No auto approve", "Operator review remains required."),
        _safety_card("no-table-loop", "No table-loop", "No autonomous table loop runs."),
        _safety_card(
            "no-behavior-memory-update",
            "No behavior memory update",
            "Ignored outputs do not condition future behavior.",
        ),
        _safety_card(
            "requires-human-review",
            "Requires human review",
            "Canonical progression remains review-gated.",
        ),
    )


def _safety_card(
    card_id: str,
    label: str,
    detail: str,
) -> AiSandboxInternalShellSafetyCardProps:
    return AiSandboxInternalShellSafetyCardProps(
        card_id=card_id,
        label=label,
        detail=detail,
        status="safe_boundary",
        metadata={"kind": "safety_boundary"},
    )


def _mode_cards() -> tuple[AiSandboxInternalShellModeCardProps, ...]:
    return tuple(
        AiSandboxInternalShellModeCardProps(
            mode_id=mode.value,
            label=_MODE_LABELS[mode],
            badge=_MODE_BADGES[mode],
            description=_MODE_DESCRIPTIONS[mode],
            enabled=mode
            not in {
                AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER,
                AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED,
            },
            disabled_reason=(
                "Disabled until explicit preflight; this sandbox surface is artifact-only."
                if mode
                in {
                    AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER,
                    AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED,
                }
                else None
            ),
            metadata={"source_mode": mode.value},
        )
        for mode in AiSandboxArtifactBrowserSourceMode
    )


def _section_props(item_count: int) -> tuple[AiSandboxInternalShellSectionProps, ...]:
    section_specs = (
        ("available-sandbox-modes", "Available Sandbox Modes", "Mode cards and boundary badges."),
        ("artifact-browser", "Artifact Browser", "Fingerprint/ref-only artifact rows."),
        (
            "run-launcher-placeholder",
            "Run Launcher Placeholder",
            "Future launcher controls remain inert.",
        ),
        (
            "run-history-replay-placeholder",
            "Run History / Replay Placeholder",
            "Replay metadata is not a production session snapshot.",
        ),
        (
            "observer-report-viewer-placeholder",
            "Observer Report Viewer Placeholder",
            "Timeline and proposed consequence summaries only.",
        ),
        (
            "review-handoff-viewer-placeholder",
            "Review Handoff Viewer Placeholder",
            "Review handoff package is evidence only.",
        ),
        (
            "diagnostics-safety-panel",
            "Diagnostics / Safety Scan Panel",
            "Safety scan and visual smoke summaries.",
        ),
    )
    return tuple(
        AiSandboxInternalShellSectionProps(
            section_id=section_id,
            title=title,
            summary=summary,
            item_count=item_count if section_id == "artifact-browser" else 0,
            metadata={"surface": "internal_shell"},
        )
        for section_id, title, summary in section_specs
    )


def _m0_demo_cards() -> tuple[AiSandboxInternalShellM0DemoCardProps, ...]:
    command_manifest = build_generated_full_auto_m0_demo_command_manifest()
    readiness = command_manifest.real_provider_readiness
    locale_metadata = display_locale_payload()
    disabled_actions = (
        AiSandboxInternalShellActionProps(
            action_id="m0-open-local-file",
            label="Open local file",
            state=AiSandboxInternalShellActionState.FUTURE_GATED,
            explanation=(
                "Disabled / future-gated: open the generated index file manually "
                "from the explicit path label."
            ),
            metadata={"surface": "m0_demo_card"},
            mutation_callback_bound=False,
        ),
        AiSandboxInternalShellActionProps(
            action_id="m0-run-real-provider",
            label="Run real provider",
            state=AiSandboxInternalShellActionState.DISABLED,
            explanation="Disabled: requires explicit localhost endpoint and operator acks.",
            metadata={"surface": "m0_demo_card"},
            mutation_callback_bound=False,
        ),
        AiSandboxInternalShellActionProps(
            action_id="m0-enqueue-review",
            label="Enqueue review",
            state=AiSandboxInternalShellActionState.DISABLED,
            explanation="Disabled: the M0 demo is artifact-only evidence.",
            metadata={"surface": "m0_demo_card"},
            mutation_callback_bound=False,
        ),
        AiSandboxInternalShellActionProps(
            action_id="m0-apply-canonical-mutation",
            label="Apply canonical mutation",
            state=AiSandboxInternalShellActionState.DISABLED,
            explanation="Disabled: canonical changes require separate human review.",
            metadata={"surface": "m0_demo_card"},
            mutation_callback_bound=False,
        ),
    )
    return (
        AiSandboxInternalShellM0DemoCardProps(
            card_id="generated-full-auto-m0-demo",
            title="Generated Full-Auto M0 Demo",
            subtitle="Mock-provider cyber-cricket preview",
            status="Ready",
            mode_badges=(
                "Sandbox only",
                "Mock provider only",
                "Artifact-only",
                "Not authoritative",
            ),
            capabilities=(
                "Generated scenario: yes",
                "自动生成剧本",
                "Generated party: yes",
                "自动生成调查员队伍",
                "AI KP + AI PL multi-round run: yes",
                "HTML report: yes",
                "Visual smoke: yes",
                "Index / manifest: yes",
                "全自动 M0 塞博斗蛐蛐 Demo",
                "塞博斗蛐蛐预览",
                "Replay / Observer Viewer: yes",
                "回放 / 观察者视图",
                "CoC rule cue summary: yes",
                "CoC 规则提示",
                "Clue progression: yes",
                "线索推进",
                "Variant Gallery: yes",
                "变体画廊",
                "Seeded variant gallery: yes",
                "fog-hotel",
                "locked-museum",
                "midnight-train",
                "Cyber-cricket variant gallery",
                "Scenario premise comparison",
                "Replay viewer links",
                "Telemetry diagnostic gallery",
                "塞博斗蛐蛐可看性诊断",
                "Cyber-cricket telemetry diagnostic gallery",
                "viewer_readiness_score",
                "run_quality_label",
                "demo-ready",
                "needs-more-clues",
                "stopped-for-adjudication",
                "needs-more-player-action",
                "需要更多线索",
                "需要 Keeper 裁定",
                "需要更多玩家行动",
                "Real-provider manual smoke templates",
                "手动 smoke 命令模板",
                "Locale-aware command templates",
                "--display-locale zh-CN",
                "Real-provider readiness",
                "真实 provider 就绪状态",
                readiness.readiness_status,
                "OpenAI-compatible",
                "Ollama generate",
                "llama.cpp completion",
                "Requires operator-verified endpoint",
                "Raw provider body never persisted",
                "沙盒限定",
                "仅 artifact 输出",
                "非权威状态",
                "不写 DB",
                "不调用真实 provider",
                "不入队 review",
                "不修改 canonical state",
                "不调用 table-loop",
                "交接前需要人工审阅",
                "这是一个本地开发用预览，不会写入正式跑团状态。",
                "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。",
                "真实 provider smoke 只有在 operator 明确提供 localhost endpoint 和全部 ack 后才允许执行。",
                f"display_locale={locale_metadata['display_locale']}",
                f"language_preference={locale_metadata['language_preference']}",
                f"localized_copy_profile={locale_metadata['localized_copy_profile']}",
                "mock_provider",
                "not_authoritative",
                "canonical_state_mutated=false",
                "provider_preset",
                "variant_fingerprint",
                *readiness.missing_requirements,
                *readiness.available_provider_presets,
                f"players={readiness.suggested_players}",
                f"max_rounds={readiness.suggested_max_rounds}",
                *readiness.no_go,
            ),
            path_labels=(
                r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html",
                r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-manifest.json",
                r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.html",
                r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.md",
                r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer-smoke.json",
                r"Variant gallery index: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-index.html",
                r"Variant gallery manifest: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-manifest.json",
                r"Variant gallery visual smoke: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-smoke.json",
                r"Telemetry diagnostic gallery: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.html",
                r"Telemetry diagnostic gallery JSON: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.json",
                r"Telemetry diagnostic gallery smoke: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery-smoke.json",
            ),
            command_labels=(
                r"coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher",
                r"scripts\visual_smoke_generated_full_auto_m0_demo_bundle.py",
                r"scripts\build_generated_full_auto_variant_gallery.py",
                r"scripts\visual_smoke_generated_full_auto_variant_gallery.py",
                r"scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py",
                r"--display-locale zh-CN",
                r"http://127.0.0.1:<PORT>/<ENDPOINT>",
                r"Open telemetry diagnostic gallery path",
                r"Copy OpenAI-compatible manual smoke command",
                r"Copy Ollama generate manual smoke command",
                r"Copy llama.cpp completion manual smoke command",
            ),
            command_copy_actions=command_manifest.entries,
            real_provider_readiness=command_manifest.real_provider_readiness.to_payload(),
            disabled_actions=disabled_actions,
            boundary_copy=(
                "No DB write",
                "No real provider",
                "No review enqueue",
                "No canonical mutation",
                "No table-loop",
                "Requires human review for handoff",
            ),
            metadata={
                "source": "static_m0_demo_card",
                "runtime_artifact_read": "false",
                "production_route": "false",
                **locale_metadata,
                "command_manifest_id": command_manifest.manifest_id,
                "command_manifest_fingerprint": command_manifest.manifest_fingerprint,
            },
        ),
    )


def _disabled_actions() -> tuple[AiSandboxInternalShellActionProps, ...]:
    specs = (
        (
            "start-real-provider-run",
            "Start real provider run",
            AiSandboxInternalShellActionState.FUTURE_GATED,
            "Disabled until explicit preflight; this sandbox surface is artifact-only.",
        ),
        (
            "enqueue-review",
            "Enqueue review",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because this package is evidence only and does not enqueue review.",
        ),
        (
            "approve-action",
            "Approve action",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because approval requires a separate human review flow.",
        ),
        (
            "apply-canonical-mutation",
            "Apply canonical mutation",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because canonical state mutates only after human review.",
        ),
        (
            "resume-production-session",
            "Resume production session",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because sandbox replay is not a production session resume.",
        ),
        (
            "update-behavior-memory",
            "Update behavior memory",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because sandbox outputs do not update behavior memory.",
        ),
        (
            "start-process-manager",
            "Start process manager",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because the internal shell route must not start processes.",
        ),
        (
            "open-production-db",
            "Open production DB",
            AiSandboxInternalShellActionState.DISABLED,
            "Disabled because this view uses artifact refs and never opens production DB.",
        ),
    )
    return tuple(
        AiSandboxInternalShellActionProps(
            action_id=action_id,
            label=label,
            state=state,
            explanation=explanation,
            metadata={"surface": "internal_shell_disabled_action"},
            mutation_callback_bound=False,
        )
        for action_id, label, state, explanation in specs
    )


def _validate_m0_demo_cards(
    cards: Sequence[AiSandboxInternalShellM0DemoCardProps],
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    for card in cards:
        _validate_actions(card.disabled_actions, errors)
        manifest = AiSandboxM0DemoCommandManifest(
            manifest_id=MANIFEST_ID,
            entries=card.command_copy_actions,
            manifest_fingerprint="",
            real_provider_readiness=build_real_provider_manual_smoke_readiness(),
        )
        validation = AiSandboxM0DemoCommandManifestPolicy().validate_manifest(manifest)
        for violation in validation.violations:
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.ACTION_MARKER_REJECTED,
                    f"M0 demo command-copy manifest is invalid: {violation.message}",
                    f"m0_demo_cards.{card.card_id}.{violation.field}",
                )
            )


def _diagnostics_from_view_model(
    view_model: AiSandboxArtifactBrowserViewModel,
) -> AiSandboxInternalShellDiagnosticsProps:
    return AiSandboxInternalShellDiagnosticsProps(
        forbidden_marker_count=sum(item.forbidden_marker_count for item in view_model.items),
        misleading_wording_count=sum(item.misleading_wording_count for item in view_model.items),
        source_visual_smoke_result="source checks passed",
        screenshot_status="optional screenshot preferred",
        artifact_fingerprint=view_model.view_fingerprint,
        metadata={"source_view_id": view_model.view_id},
    )


def _validate_required_props(
    props: AiSandboxInternalShellLandingProps,
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    if not props.props_id:
        errors.append(_error(AiSandboxInternalShellAdapterViolationCode.MISSING_PROPS_ID, "props_id is required.", "props_id"))
    if not props.header_title:
        errors.append(_error(AiSandboxInternalShellAdapterViolationCode.MISSING_HEADER_TITLE, "header_title is required.", "header_title"))
    if not props.safety_cards:
        errors.append(_error(AiSandboxInternalShellAdapterViolationCode.MISSING_SAFETY_CARDS, "safety_cards are required.", "safety_cards"))
    if not props.artifact_rows:
        errors.append(_error(AiSandboxInternalShellAdapterViolationCode.MISSING_ARTIFACT_ROWS, "artifact_rows are required.", "artifact_rows"))
    if not props.boundary_copy:
        errors.append(_error(AiSandboxInternalShellAdapterViolationCode.MISSING_BOUNDARY_COPY, "boundary_copy is required.", "boundary_copy"))
    if props.diagnostics is None:
        errors.append(_error(AiSandboxInternalShellAdapterViolationCode.MISSING_DIAGNOSTICS, "diagnostics are required.", "diagnostics"))


def _validate_landing_boundary_flags(
    props: AiSandboxInternalShellLandingProps,
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    _validate_boundary_flags(
        not_authoritative=props.not_authoritative,
        canonical_state_mutated=props.canonical_state_mutated,
        db_written=props.db_written,
        review_enqueued=props.review_enqueued,
        table_loop_used=props.table_loop_used,
        behavior_memory_updated=props.behavior_memory_updated,
        field_prefix="",
        errors=errors,
    )


def _validate_artifact_rows(
    rows: Sequence[AiSandboxInternalShellArtifactRowProps],
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    for row in rows:
        if not row.path_fingerprint:
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.ARTIFACT_ROW_FINGERPRINT_REQUIRED,
                    "Artifact row path_fingerprint is required.",
                    f"artifact_rows.{row.row_id}.path_fingerprint",
                )
            )
        if row.canonical_state_mutated:
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.ARTIFACT_ROW_CANONICAL_MUTATION_REJECTED,
                    "Artifact row cannot represent canonical mutation.",
                    f"artifact_rows.{row.row_id}.canonical_state_mutated",
                )
            )
        _validate_boundary_flags(
            not_authoritative=row.not_authoritative,
            canonical_state_mutated=row.canonical_state_mutated,
            db_written=row.db_written,
            review_enqueued=row.review_enqueued,
            table_loop_used=row.table_loop_used,
            behavior_memory_updated=row.behavior_memory_updated,
            field_prefix=f"artifact_rows.{row.row_id}.",
            errors=errors,
        )


def _validate_boundary_flags(
    *,
    not_authoritative: bool,
    canonical_state_mutated: bool,
    db_written: bool,
    review_enqueued: bool,
    table_loop_used: bool,
    behavior_memory_updated: bool,
    field_prefix: str,
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    checks = (
        (
            not not_authoritative,
            AiSandboxInternalShellAdapterViolationCode.NOT_AUTHORITATIVE_REQUIRED,
            "Props must remain not_authoritative=True.",
            "not_authoritative",
        ),
        (
            canonical_state_mutated,
            AiSandboxInternalShellAdapterViolationCode.CANONICAL_MUTATION_REJECTED,
            "Props cannot represent canonical mutation.",
            "canonical_state_mutated",
        ),
        (
            db_written,
            AiSandboxInternalShellAdapterViolationCode.DB_WRITE_REJECTED,
            "Props cannot represent DB writes.",
            "db_written",
        ),
        (
            review_enqueued,
            AiSandboxInternalShellAdapterViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Props cannot represent review enqueue.",
            "review_enqueued",
        ),
        (
            table_loop_used,
            AiSandboxInternalShellAdapterViolationCode.TABLE_LOOP_REJECTED,
            "Props cannot represent table-loop usage.",
            "table_loop_used",
        ),
        (
            behavior_memory_updated,
            AiSandboxInternalShellAdapterViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
            "Props cannot represent behavior memory update.",
            "behavior_memory_updated",
        ),
    )
    for failed, code, message, field in checks:
        if failed:
            errors.append(_error(code, message, f"{field_prefix}{field}"))


def _validate_actions(
    actions: Sequence[AiSandboxInternalShellActionProps],
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    for action in actions:
        if action.state in {
            AiSandboxInternalShellActionState.DISABLED,
            AiSandboxInternalShellActionState.FUTURE_GATED,
        } and not action.explanation:
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.DISABLED_ACTION_EXPLANATION_REQUIRED,
                    "Disabled or future-gated actions require explanation copy.",
                    f"disabled_actions.{action.action_id}.explanation",
                )
            )
        if action.mutation_callback_bound:
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.MUTATION_CALLBACK_REJECTED,
                    "Internal shell action props cannot bind mutation callbacks.",
                    f"disabled_actions.{action.action_id}.mutation_callback_bound",
                )
            )
        if _forbidden_action_enabled(action):
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.FORBIDDEN_ACTION_ENABLED,
                    "Forbidden internal shell actions must not be enabled.",
                    f"disabled_actions.{action.action_id}.state",
                )
            )


def _forbidden_action_enabled(action: AiSandboxInternalShellActionProps) -> bool:
    forbidden_labels = {
        "start real provider run",
        "enqueue review",
        "approve action",
        "apply canonical mutation",
        "update behavior memory",
        "open production db",
    }
    return action.label.casefold() in forbidden_labels and action.state == AiSandboxInternalShellActionState.ENABLED


def _props_marker_fields(props: AiSandboxInternalShellLandingProps) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("props_id", props.props_id),
        ("header_title", props.header_title),
        ("header_badges", " ".join(props.header_badges)),
        ("boundary_copy", " ".join(props.boundary_copy)),
        ("metadata", _metadata_text(props.metadata or {})),
    ]
    for card in props.safety_cards:
        fields.extend(
            (
                (f"safety_cards.{card.card_id}.label", card.label),
                (f"safety_cards.{card.card_id}.detail", card.detail),
                (f"safety_cards.{card.card_id}.status", card.status),
                (f"safety_cards.{card.card_id}.metadata", _metadata_text(card.metadata or {})),
            )
        )
    for mode in props.mode_cards:
        fields.extend(
            (
                (f"mode_cards.{mode.mode_id}.label", mode.label),
                (f"mode_cards.{mode.mode_id}.badge", mode.badge),
                (f"mode_cards.{mode.mode_id}.description", mode.description),
                (f"mode_cards.{mode.mode_id}.disabled_reason", mode.disabled_reason or ""),
                (f"mode_cards.{mode.mode_id}.metadata", _metadata_text(mode.metadata or {})),
            )
        )
    for row in props.artifact_rows:
        fields.extend(
            (
                (f"artifact_rows.{row.row_id}.artifact_id", row.artifact_id),
                (f"artifact_rows.{row.row_id}.display_name", row.display_name),
                (f"artifact_rows.{row.row_id}.artifact_kind", row.artifact_kind),
                (f"artifact_rows.{row.row_id}.source_mode", row.source_mode),
                (f"artifact_rows.{row.row_id}.safety_status", row.safety_status),
                (f"artifact_rows.{row.row_id}.run_id", row.run_id or ""),
                (f"artifact_rows.{row.row_id}.path_fingerprint", row.path_fingerprint),
                (f"artifact_rows.{row.row_id}.content_fingerprint", row.content_fingerprint or ""),
                (f"artifact_rows.{row.row_id}.boundary_flags", " ".join(row.boundary_flags)),
                (f"artifact_rows.{row.row_id}.metadata", _metadata_text(row.metadata or {})),
            )
        )
    for section in props.section_props:
        fields.extend(
            (
                (f"section_props.{section.section_id}.title", section.title),
                (f"section_props.{section.section_id}.summary", section.summary),
                (f"section_props.{section.section_id}.metadata", _metadata_text(section.metadata or {})),
            )
        )
    for action in props.disabled_actions:
        fields.extend(
            (
                (f"disabled_actions.{action.action_id}.label", action.label),
                (f"disabled_actions.{action.action_id}.explanation", action.explanation),
                (f"disabled_actions.{action.action_id}.metadata", _metadata_text(action.metadata or {})),
            )
        )
    for card in props.m0_demo_cards:
        fields.extend(
            (
                (f"m0_demo_cards.{card.card_id}.title", card.title),
                (f"m0_demo_cards.{card.card_id}.subtitle", card.subtitle),
                (f"m0_demo_cards.{card.card_id}.status", card.status),
                (f"m0_demo_cards.{card.card_id}.mode_badges", " ".join(card.mode_badges)),
                (f"m0_demo_cards.{card.card_id}.capabilities", " ".join(card.capabilities)),
                (f"m0_demo_cards.{card.card_id}.path_labels", " ".join(card.path_labels)),
                (f"m0_demo_cards.{card.card_id}.command_labels", " ".join(card.command_labels)),
                (
                    f"m0_demo_cards.{card.card_id}.real_provider_readiness",
                    _metadata_text(card.real_provider_readiness),
                ),
                (
                    f"m0_demo_cards.{card.card_id}.command_copy_actions",
                    " ".join(
                        " ".join(
                            (
                                action.command_id,
                                action.label,
                                action.command_text,
                                action.description,
                            )
                        )
                        for action in card.command_copy_actions
                    ),
                ),
                (f"m0_demo_cards.{card.card_id}.boundary_copy", " ".join(card.boundary_copy)),
                (f"m0_demo_cards.{card.card_id}.metadata", _metadata_text(card.metadata or {})),
            )
        )
        for action in card.disabled_actions:
            fields.extend(
                (
                    (f"m0_demo_cards.{card.card_id}.actions.{action.action_id}.label", action.label),
                    (
                        f"m0_demo_cards.{card.card_id}.actions.{action.action_id}.explanation",
                        action.explanation,
                    ),
                    (
                        f"m0_demo_cards.{card.card_id}.actions.{action.action_id}.metadata",
                        _metadata_text(action.metadata or {}),
                    ),
                )
            )
    if props.diagnostics:
        fields.extend(
            (
                ("diagnostics.source_visual_smoke_result", props.diagnostics.source_visual_smoke_result),
                ("diagnostics.screenshot_status", props.diagnostics.screenshot_status),
                ("diagnostics.artifact_fingerprint", props.diagnostics.artifact_fingerprint),
                ("diagnostics.metadata", _metadata_text(props.diagnostics.metadata or {})),
            )
        )
    return tuple(fields)


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxInternalShellAdapterViolation],
) -> None:
    for field, value in fields:
        lowered = _strip_allowed_boundary_phrases(value).casefold()
        if any(marker in lowered for marker in _RAW_MARKERS):
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if any(marker.casefold() in lowered for marker in _SECRET_MARKERS):
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.SECRET_MARKER_REJECTED,
                    "Private and secret markers are forbidden.",
                    field,
                )
            )
        if any(marker in lowered for marker in _ACTION_MARKERS):
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.ACTION_MARKER_REJECTED,
                    "Authoritative, review, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if any(marker in lowered for marker in _PRODUCTION_MARKERS):
            errors.append(
                _error(
                    AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production, provider-start, or canonical progression markers are forbidden.",
                    field,
                )
            )


def _strip_allowed_boundary_phrases(value: str) -> str:
    stripped = value
    for phrase in _ALLOWED_BOUNDARY_PHRASES:
        stripped = stripped.replace(phrase, "")
        stripped = stripped.replace(phrase.casefold(), "")
    return stripped


def _metadata_text(metadata: Mapping[str, Any]) -> str:
    return " ".join(f"{key} {value}" for key, value in metadata.items())


def _error(
    code: AiSandboxInternalShellAdapterViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxInternalShellAdapterViolation:
    return AiSandboxInternalShellAdapterViolation(code=code, message=message, field=field)


_MODE_LABELS: Mapping[AiSandboxArtifactBrowserSourceMode, str] = {
    AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO: "Fake full-auto sandbox",
    AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED: (
        "Provider-backed one-round mocked"
    ),
    AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER: (
        "Provider real-mode fake-server evidence"
    ),
    AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED: (
        "Manual provider smoke optional/skipped"
    ),
    AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW: "Review handoff preview",
    AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE: "Replay/export package",
    AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT: "Visual smoke reports",
}

_MODE_BADGES: Mapping[AiSandboxArtifactBrowserSourceMode, str] = {
    AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO: "Ready artifact source",
    AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED: (
        "Provider-shaped evidence"
    ),
    AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER: (
        "Fake-server transport evidence"
    ),
    AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED: "Optional evidence",
    AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW: "Review-ready evidence only",
    AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE: "Replay/export metadata",
    AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT: "Source check only",
}

_MODE_DESCRIPTIONS: Mapping[AiSandboxArtifactBrowserSourceMode, str] = {
    AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO: "Deterministic fake full-auto artifacts.",
    AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED: (
        "Provider-shaped mocked one-round artifacts."
    ),
    AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER: (
        "Fake-server transport evidence only."
    ),
    AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED: (
        "Optional manual provider smoke was skipped or remains optional."
    ),
    AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW: (
        "Review-ready evidence/ref preview only."
    ),
    AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE: (
        "Replay/export metadata and fingerprints."
    ),
    AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT: (
        "Source and screenshot smoke report artifacts."
    ),
}

_RAW_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
)

_SECRET_MARKERS = (
    "private_notes",
    "secret_state_refs",
    "AI_PLAYER_SECRET_MARKER",
)

_ACTION_MARKERS = (
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
)

_PRODUCTION_MARKERS = (
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
    "production ui route enabled",
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
)

_ALLOWED_BOUNDARY_PHRASES = (
    "No review enqueue",
    "No canonical mutation",
    "No behavior memory update",
    "Not authoritative",
    "Disabled until explicit preflight",
    "not DraftAction",
    "not ReviewedAction",
    "no_review_enqueue",
    "no_table_loop",
    "no_canonical_mutation",
    "no_behavior_memory_update",
)
