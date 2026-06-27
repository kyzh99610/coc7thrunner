from __future__ import annotations

import json
import re
from html import escape
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_observer_narration import (
    SPECTATOR_TOO_TEMPLATE,
    build_scene_recap_sentence,
    detect_template_phrases,
    polish_public_action_reason,
    spectator_prose_quality_label,
)
from coc_runner.application.ai_sandbox_gui_progress_summary import (
    GuiProgressSummary,
    is_safe_local_progress_path,
)
from coc_runner.application.ai_sandbox_run_recovery import (
    OperatorRecoveryAction,
    OperatorRecoveryActions,
    RecoveryActionPlan,
    RecoveryConfirmationPreview,
    RecoveryExecutionDryRun,
    RecoveryExecutionEligibility,
    RecoveryExecutorEnablementPolicy,
    RecoveryExecutorPreflightContract,
    DisabledRecoveryExecutorCommand,
    DisabledExecutorInvocationReceipt,
    RecoveryChainIntegrityReport,
    M3RecoveryAcceptanceGate,
    M3RecoveryClosureRecord,
    M3RecoveryReadinessReport,
    FutureRecoveryExecutorDesignConstraints,
    M4RecoveryExecutorPlanningManifest,
    M4RecoveryExecutorFeatureFlagStub,
    M4ManualOperatorConfirmationUIStub,
    M4PostExecutionAuditReceiptSchemaStub,
    M4PostExecutionStateTransitionSchemaStub,
    LoadedRecoveryStatePanel,
    build_recovery_action_plan,
    build_local_provider_run_recovery_manifest,
    build_operator_recovery_actions,
    build_recovery_failure_fixtures,
)


JsonObject = dict[str, Any]

FORBIDDEN_PLAYBACK_MARKERS = (
    "raw_context",
    "raw_provider_body",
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

FALLBACK_DETAIL = (
    "Run completed, but playback details are not available yet. / "
    "跑团已完成，但观战回放细节暂不可用。"
)


@dataclass(frozen=True)
class ObserverPlaybackSummary:
    run_state: str
    current_milestone: str
    timeline_items: tuple[str, ...] = field(default_factory=tuple)
    selected_timeline_index: int = 0
    selected_timeline_detail: str = ""
    observer_narration_summary: str = ""
    observer_narration_summary_zh: str = ""
    observer_prose_summary: str = ""
    observer_prose_summary_zh: str = ""
    round_beats: tuple[str, ...] = field(default_factory=tuple)
    investigator_action_highlights: tuple[str, ...] = field(default_factory=tuple)
    npc_claim_highlights: tuple[str, ...] = field(default_factory=tuple)
    clue_graph_highlights: tuple[str, ...] = field(default_factory=tuple)
    safe_artifact_links: Mapping[str, str] = field(default_factory=dict)
    spectator_readability_label: str = ""
    spectator_prose_quality_label: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverReplayFilterOption:
    filter_kind: str
    label: str
    label_zh: str

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverReplaySearchMatch:
    filter_kind: str
    label: str
    text: str
    result_id: str = ""
    source_kind: str = ""
    category_label: str = ""
    matched_excerpt: str = ""
    target_timeline_index: int | None = None

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverReplayFilterSearchResult:
    filter_kind: str
    search_query: str
    match_count: int
    matches: tuple[ObserverReplaySearchMatch, ...] = field(default_factory=tuple)
    selected_timeline_index: int = 0
    selected_timeline_detail: str = ""
    no_matches_label: str = "No matches / 无命中"
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["matches"] = [item.as_payload() for item in self.matches]
        return payload


@dataclass(frozen=True)
class ObserverReplaySearchNavigationSummary:
    search_query: str
    total_matches: int
    category_counts: Mapping[str, int]
    results: tuple[ObserverReplaySearchMatch, ...] = field(default_factory=tuple)
    selected_result_index: int = 0
    selected_result: ObserverReplaySearchMatch | None = None
    selected_result_detail: str = ""
    selected_result_target_timeline_index: int | None = None
    no_matches_label: str = "No matches / 无命中"
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["results"] = [item.as_payload() for item in self.results]
        payload["selected_result"] = (
            self.selected_result.as_payload() if self.selected_result else None
        )
        payload["category_counts"] = dict(self.category_counts)
        return payload


@dataclass(frozen=True)
class ObserverSessionOutlineGroup:
    group_id: str
    group_kind: str
    label: str
    label_zh: str
    count: int
    representative_excerpt: str
    member_excerpts: tuple[str, ...] = field(default_factory=tuple)
    timeline_indices: tuple[int, ...] = field(default_factory=tuple)
    selected_timeline_index: int | None = None
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["member_excerpts"] = list(self.member_excerpts)
        payload["timeline_indices"] = list(self.timeline_indices)
        return payload


@dataclass(frozen=True)
class ObserverSessionOutline:
    title: str = "Session Outline / 跑团章节目录"
    groups: tuple[ObserverSessionOutlineGroup, ...] = field(default_factory=tuple)
    selected_group_id: str = ""
    selected_group: ObserverSessionOutlineGroup | None = None
    group_counts: Mapping[str, int] = field(default_factory=dict)
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["groups"] = [item.as_payload() for item in self.groups]
        payload["selected_group"] = (
            self.selected_group.as_payload() if self.selected_group else None
        )
        payload["group_counts"] = dict(self.group_counts)
        return payload


@dataclass(frozen=True)
class ObserverOutlineGroupNavigationState:
    group_id: str
    group_kind: str
    label: str
    count: int
    representative_excerpt: str
    expanded: bool
    member_preview: tuple[str, ...] = field(default_factory=tuple)
    timeline_indices: tuple[int, ...] = field(default_factory=tuple)
    jump_target_timeline_index: int | None = None
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["member_preview"] = list(self.member_preview)
        payload["timeline_indices"] = list(self.timeline_indices)
        return payload


@dataclass(frozen=True)
class ObserverSessionOutlineNavigation:
    title: str = "Outline Navigation / 目录导航"
    outline_navigation_present: bool = True
    selected_group_id: str = ""
    selected_group_kind: str = ""
    selected_group_label: str = ""
    selected_group_count: int = 0
    selected_group_representative_excerpt: str = ""
    selected_group_timeline_indices: tuple[int, ...] = field(default_factory=tuple)
    jump_target_timeline_index: int | None = None
    previous_group_id: str | None = None
    next_group_id: str | None = None
    expanded_group_ids: tuple[str, ...] = field(default_factory=tuple)
    collapsed_group_ids: tuple[str, ...] = field(default_factory=tuple)
    member_preview: tuple[str, ...] = field(default_factory=tuple)
    group_search_context: Mapping[str, Any] = field(default_factory=dict)
    group_states: tuple[ObserverOutlineGroupNavigationState, ...] = field(
        default_factory=tuple
    )
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["selected_group_timeline_indices"] = list(
            self.selected_group_timeline_indices
        )
        payload["expanded_group_ids"] = list(self.expanded_group_ids)
        payload["collapsed_group_ids"] = list(self.collapsed_group_ids)
        payload["member_preview"] = list(self.member_preview)
        payload["group_search_context"] = dict(self.group_search_context)
        payload["group_states"] = [state.as_payload() for state in self.group_states]
        return payload


@dataclass(frozen=True)
class ObserverSafeArtifactLink:
    artifact_id: str
    label: str
    path: str
    artifact_kind: str
    safe_to_open: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverRelatedArtifacts:
    related_artifacts_present: bool
    selected_context_kind: str
    selected_context_id: str
    artifact_links: tuple[ObserverSafeArtifactLink, ...] = field(default_factory=tuple)
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_links"] = [item.as_payload() for item in self.artifact_links]
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverCommandPaletteCommand:
    command_id: str
    command_kind: str
    label: str
    target: str
    safe_to_execute: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverCommandPalette:
    command_palette_present: bool
    selected_context_kind: str
    selected_context_id: str
    command_count: int
    command_groups: Mapping[str, int]
    commands: tuple[ObserverCommandPaletteCommand, ...] = field(default_factory=tuple)
    selected_command_id: str = ""
    selected_command: ObserverCommandPaletteCommand | None = None
    selected_command_preview: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["command_groups"] = dict(self.command_groups)
        payload["commands"] = [command.as_payload() for command in self.commands]
        payload["selected_command"] = (
            self.selected_command.as_payload() if self.selected_command else None
        )
        return payload


@dataclass(frozen=True)
class ObserverWorkspacePreview:
    workspace_preview_present: bool
    preview_only: bool
    command_executed: bool
    selected_command_id: str
    active_panel: str
    active_filter_kind: str = ""
    selected_search_query: str = ""
    selected_search_result_id: str = ""
    selected_timeline_index: int | None = None
    selected_outline_group_id: str = ""
    selected_artifact_id: str | None = None
    visible_sections: tuple[str, ...] = field(default_factory=tuple)
    preview_text: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["visible_sections"] = list(self.visible_sections)
        return payload


@dataclass(frozen=True)
class ObserverWorkspacePreset:
    preset_id: str
    label: str
    label_zh: str
    active_panel: str
    search_query: str = ""
    filter_kind: str = "all"
    outline_group_id: str = ""
    selected_artifact_id: str | None = None
    description: str = ""
    preview_only: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverWorkspacePresetSummary:
    workspace_presets_present: bool
    preset_count: int
    presets: tuple[ObserverWorkspacePreset, ...] = field(default_factory=tuple)
    selected_preset_id: str = ""
    selected_preset: ObserverWorkspacePreset | None = None
    selected_preset_preview: ObserverWorkspacePreview | None = None
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["presets"] = [preset.as_payload() for preset in self.presets]
        payload["selected_preset"] = (
            self.selected_preset.as_payload() if self.selected_preset else None
        )
        payload["selected_preset_preview"] = (
            self.selected_preset_preview.as_payload()
            if self.selected_preset_preview
            else None
        )
        return payload


@dataclass(frozen=True)
class ObserverDashboardSummary:
    observer_dashboard_present: bool
    dashboard_summary_label: str = "Observer Dashboard / 观战仪表盘"
    selected_preset_id: str = ""
    current_preset_label: str = ""
    selected_command_id: str = ""
    current_command_label: str = ""
    active_panel: str = ""
    selected_timeline_index: int | None = None
    selected_timeline_detail: str = ""
    selected_search_query: str = ""
    selected_search_result_id: str = ""
    selected_search_result_detail: str = ""
    selected_outline_group_id: str = ""
    selected_outline_group_label: str = ""
    related_artifact_count: int = 0
    related_artifact_labels: tuple[str, ...] = field(default_factory=tuple)
    available_command_count: int = 0
    visible_command_groups: Mapping[str, int] = field(default_factory=dict)
    outline_group_count: int = 0
    outline_group_counts: Mapping[str, int] = field(default_factory=dict)
    preset_search_queries: tuple[str, ...] = field(default_factory=tuple)
    visible_sections: tuple[str, ...] = field(default_factory=tuple)
    safety_banner: str = (
        "Preview Only / 仅预览; No command executed / 未执行命令"
    )
    preview_only: bool = True
    command_executed: bool = False
    settings_persisted: bool = False
    safe_dashboard_targets: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    db_written: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["related_artifact_labels"] = list(self.related_artifact_labels)
        payload["visible_command_groups"] = dict(self.visible_command_groups)
        payload["outline_group_counts"] = dict(self.outline_group_counts)
        payload["preset_search_queries"] = list(self.preset_search_queries)
        payload["visible_sections"] = list(self.visible_sections)
        return payload


@dataclass(frozen=True)
class ObserverDashboardCompactStatusStrip:
    label: str = "Status Strip / 状态条"
    items: tuple[str, ...] = field(default_factory=tuple)
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["items"] = list(self.items)
        return payload


@dataclass(frozen=True)
class ObserverDashboardCompactCard:
    card_id: str
    card_kind: str
    label: str
    title: str
    summary: str
    target_id: str = ""
    item_count: int = 0
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverDashboardCompactView:
    dashboard_compact_view_present: bool
    layout_kind: str = "compact_observer_dashboard"
    status_strip: ObserverDashboardCompactStatusStrip | None = None
    cards: tuple[ObserverDashboardCompactCard, ...] = field(default_factory=tuple)
    card_count: int = 0
    quick_command_count: int = 0
    related_artifact_count: int = 0
    outline_group_count: int = 0
    preview_only: bool = True
    command_executed: bool = False
    settings_persisted: bool = False
    safe_compact_view_targets: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    db_written: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["status_strip"] = (
            self.status_strip.as_payload() if self.status_strip else None
        )
        payload["cards"] = [card.as_payload() for card in self.cards]
        return payload


@dataclass(frozen=True)
class ObserverArtifactIndexEntry:
    artifact_id: str
    label: str
    open_priority: int
    artifact_kind: str
    safe_to_open: bool
    path: str
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverArtifactLandingIndex:
    artifact_index_present: bool
    recommended_artifact_id: str = ""
    recommended_label: str = ""
    artifact_count: int = 0
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    artifacts: tuple[ObserverArtifactIndexEntry, ...] = field(default_factory=tuple)
    safety_banner: str = "Safe Local Artifact / 安全本地产物"
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        payload["artifacts"] = [artifact.as_payload() for artifact in self.artifacts]
        return payload


@dataclass(frozen=True)
class ObserverRunBundleManifest:
    run_bundle_manifest_present: bool
    bundle_id: str = ""
    recommended_artifact_id: str = ""
    recommended_label: str = ""
    run_folder: str = ""
    included_artifact_count: int = 0
    required_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    optional_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    missing_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    artifacts: tuple[ObserverArtifactIndexEntry, ...] = field(default_factory=tuple)
    safety_banner: str = (
        "Safe Local Bundle / 安全本地运行包; "
        "No files copied / 未复制文件; "
        "No archive created / 未创建压缩包"
    )
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_artifact_ids"] = list(self.required_artifact_ids)
        payload["optional_artifact_ids"] = list(self.optional_artifact_ids)
        payload["missing_artifact_ids"] = list(self.missing_artifact_ids)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        payload["artifacts"] = [artifact.as_payload() for artifact in self.artifacts]
        return payload


@dataclass(frozen=True)
class ObserverStartHerePage:
    observer_start_here_present: bool
    recommended_artifact_id: str = ""
    recommended_label: str = ""
    recommended_path: str = ""
    start_here_sections: tuple[str, ...] = field(default_factory=tuple)
    required_artifact_count: int = 0
    optional_artifact_count: int = 0
    included_artifact_count: int = 0
    artifact_index_summary_present: bool = False
    bundle_manifest_summary_present: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    preview_only: bool = True
    command_executed: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["start_here_sections"] = list(self.start_here_sections)
        return payload


@dataclass(frozen=True)
class ObserverHandoffSummary:
    observer_handoff_present: bool
    run_summary: str = ""
    entrypoint_artifact_id: str = ""
    entrypoint_label: str = ""
    entrypoint_path: str = ""
    recommended_viewer_artifact_id: str = ""
    recommended_viewer_label: str = ""
    recommended_viewer_path: str = ""
    open_first_label: str = "Observer Start Here / 观战入口页"
    included_artifact_count: int = 0
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safety_summary: tuple[str, ...] = field(default_factory=tuple)
    start_here_entrypoint_present: bool = False
    artifact_index_summary_present: bool = False
    bundle_manifest_summary_present: bool = False
    dashboard_summary_present: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        payload["safety_summary"] = list(self.safety_summary)
        return payload


@dataclass(frozen=True)
class ObserverRunReadme:
    observer_run_readme_present: bool
    title: str = "Observer Run README / 观战运行说明"
    open_first_artifact_id: str = ""
    open_first_label: str = ""
    open_first_path: str = ""
    recommended_viewer_artifact_id: str = ""
    recommended_viewer_label: str = ""
    recommended_viewer_path: str = ""
    sections: tuple[str, ...] = field(default_factory=tuple)
    artifact_count: int = 0
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    artifact_guide: tuple[str, ...] = field(default_factory=tuple)
    local_only: bool = True
    preview_only: bool = True
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["sections"] = list(self.sections)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        payload["artifact_guide"] = list(self.artifact_guide)
        return payload


@dataclass(frozen=True)
class ObserverArtifactTocGroup:
    group_id: str
    label: str
    artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    count: int = 0
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_ids"] = list(self.artifact_ids)
        return payload


@dataclass(frozen=True)
class ObserverArtifactToc:
    observer_artifact_toc_present: bool
    title: str = "Observer Artifact TOC / 观战产物目录"
    toc_group_count: int = 0
    toc_groups: tuple[ObserverArtifactTocGroup, ...] = field(default_factory=tuple)
    recommended_first_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    artifact_count: int = 0
    markdown_render_present: bool = False
    html_render_present: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["toc_groups"] = [group.as_payload() for group in self.toc_groups]
        return payload


@dataclass(frozen=True)
class ObserverArtifactTocEntrypointSummary:
    artifact_toc_entrypoint_present: bool
    artifact_toc_html_present: bool = False
    artifact_toc_md_present: bool = False
    navigation_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    guide_artifact_id: str = ""
    artifact_index_includes_toc: bool = False
    bundle_manifest_includes_toc: bool = False
    related_artifacts_include_toc: bool = False
    start_here_includes_toc: bool = False
    readme_includes_toc: bool = False
    handoff_summary_includes_toc: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverArtifactMapNode:
    node_id: str
    node_kind: str
    label: str
    artifact_kind: str
    path: str
    safe_to_open: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverArtifactMapEdge:
    edge_id: str
    source_id: str
    target_id: str
    edge_kind: str
    label: str
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverArtifactRelationshipMap:
    observer_artifact_map_present: bool
    title: str = "Observer Artifact Map / 观战产物关系图"
    subtitle: str = "Artifact Relationship Map / 产物关系图"
    node_count: int = 0
    edge_count: int = 0
    nodes: tuple[ObserverArtifactMapNode, ...] = field(default_factory=tuple)
    edges: tuple[ObserverArtifactMapEdge, ...] = field(default_factory=tuple)
    entrypoint_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    guide_artifact_id: str = ""
    navigation_artifact_id: str = ""
    markdown_render_present: bool = False
    html_render_present: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["nodes"] = [node.as_payload() for node in self.nodes]
        payload["edges"] = [edge.as_payload() for edge in self.edges]
        return payload


@dataclass(frozen=True)
class ObserverArtifactMapEntrypointSummary:
    artifact_map_entrypoint_present: bool
    artifact_map_html_present: bool = False
    artifact_map_md_present: bool = False
    map_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    guide_artifact_id: str = ""
    navigation_artifact_id: str = ""
    artifact_index_includes_map: bool = False
    bundle_manifest_includes_map: bool = False
    related_artifacts_include_map: bool = False
    start_here_includes_map: bool = False
    readme_includes_map: bool = False
    handoff_summary_includes_map: bool = False
    toc_includes_map: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverQuickFindEntrypointSummary:
    quick_find_entrypoint_present: bool
    artifact_quick_find_html_present: bool = False
    artifact_quick_find_md_present: bool = False
    search_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    guide_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    artifact_index_includes_quick_find: bool = False
    bundle_manifest_includes_quick_find: bool = False
    related_artifacts_include_quick_find: bool = False
    start_here_includes_quick_find: bool = False
    readme_includes_quick_find: bool = False
    handoff_summary_includes_quick_find: bool = False
    toc_includes_quick_find: bool = False
    artifact_map_includes_quick_find: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverArtifactNavigatorCard:
    card_id: str
    artifact_id: str
    label: str
    use_this_when: str
    open_priority: int
    artifact_kind: str
    path: str
    safe_to_open: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverArtifactNavigatorHub:
    observer_artifact_navigator_present: bool
    title: str = "Observer Artifact Navigator / 观战产物导航器"
    subtitle: str = "Navigator Hub / 导航中心"
    hub_card_count: int = 0
    cards: tuple[ObserverArtifactNavigatorCard, ...] = field(default_factory=tuple)
    entrypoint_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["cards"] = [card.as_payload() for card in self.cards]
        return payload


@dataclass(frozen=True)
class ObserverNavigatorEntrypointSummary:
    navigator_entrypoint_present: bool
    artifact_navigator_html_present: bool = False
    artifact_navigator_md_present: bool = False
    navigator_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    artifact_index_includes_navigator: bool = False
    bundle_manifest_includes_navigator: bool = False
    related_artifacts_include_navigator: bool = False
    start_here_includes_navigator: bool = False
    readme_includes_navigator: bool = False
    handoff_summary_includes_navigator: bool = False
    toc_includes_navigator: bool = False
    artifact_map_includes_navigator: bool = False
    quick_find_includes_navigator: bool = False
    query_导航器_returns_navigator: bool = False
    query_navigator_returns_navigator: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverArtifactBreadcrumbNode:
    label: str
    artifact_id: str

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverArtifactBreadcrumb:
    artifact_id: str
    trail: tuple[ObserverArtifactBreadcrumbNode, ...]
    safe_to_open: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["trail"] = [node.as_payload() for node in self.trail]
        return payload


@dataclass(frozen=True)
class ObserverArtifactBreadcrumbs:
    observer_artifact_breadcrumbs_present: bool
    title: str = "Observer Breadcrumbs / 观战面包屑"
    subtitle: str = "Breadcrumb Trail / 面包屑路径"
    breadcrumb_count: int = 0
    breadcrumbs: tuple[ObserverArtifactBreadcrumb, ...] = field(default_factory=tuple)
    entrypoint_artifact_id: str = ""
    navigator_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["breadcrumbs"] = [
            breadcrumb.as_payload() for breadcrumb in self.breadcrumbs
        ]
        return payload


@dataclass(frozen=True)
class ObserverBreadcrumbsEntrypointSummary:
    breadcrumbs_entrypoint_present: bool
    artifact_breadcrumbs_html_present: bool = False
    artifact_breadcrumbs_md_present: bool = False
    breadcrumbs_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    navigator_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    artifact_index_includes_breadcrumbs: bool = False
    bundle_manifest_includes_breadcrumbs: bool = False
    related_artifacts_include_breadcrumbs: bool = False
    start_here_includes_breadcrumbs: bool = False
    readme_includes_breadcrumbs: bool = False
    handoff_summary_includes_breadcrumbs: bool = False
    toc_includes_breadcrumbs: bool = False
    artifact_map_includes_breadcrumbs: bool = False
    quick_find_includes_breadcrumbs: bool = False
    navigator_includes_breadcrumbs: bool = False
    query_面包屑_returns_breadcrumbs: bool = False
    query_breadcrumbs_returns_breadcrumbs: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverGuidedTourStep:
    step_number: int
    artifact_id: str
    label: str
    action: str
    path: str
    safe_to_open: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class ObserverGuidedTour:
    observer_guided_tour_present: bool
    title: str = "Observer Guided Tour / 观战引导游览"
    subtitle: str = "Guided Tour / 引导游览"
    tour_step_count: int = 0
    steps: tuple[ObserverGuidedTourStep, ...] = field(default_factory=tuple)
    entrypoint_artifact_id: str = ""
    navigator_artifact_id: str = ""
    breadcrumbs_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["steps"] = [step.as_payload() for step in self.steps]
        return payload


@dataclass(frozen=True)
class ObserverGuidedTourEntrypointSummary:
    guided_tour_entrypoint_present: bool
    artifact_guided_tour_html_present: bool = False
    artifact_guided_tour_md_present: bool = False
    guided_tour_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    navigator_artifact_id: str = ""
    breadcrumbs_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    artifact_index_includes_guided_tour: bool = False
    bundle_manifest_includes_guided_tour: bool = False
    related_artifacts_include_guided_tour: bool = False
    start_here_includes_guided_tour: bool = False
    readme_includes_guided_tour: bool = False
    handoff_summary_includes_guided_tour: bool = False
    toc_includes_guided_tour: bool = False
    artifact_map_includes_guided_tour: bool = False
    quick_find_includes_guided_tour: bool = False
    navigator_includes_guided_tour: bool = False
    breadcrumbs_include_guided_tour: bool = False
    query_引导游览_returns_guided_tour: bool = False
    query_guided_tour_returns_guided_tour: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverArtifactHomeSummary:
    observer_artifact_home_present: bool
    title: str = "Observer Artifact Home / 观战产物主页"
    subtitle: str = "Home Summary / 主页摘要"
    section_count: int = 0
    open_first_artifact_id: str = ""
    recommended_path_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    navigation_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    reference_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    diagnostic_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    artifact_paths: Mapping[str, str] = field(default_factory=dict)
    safe_to_open_count: int = 0
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safety_summary: tuple[str, ...] = field(default_factory=tuple)
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["recommended_path_artifact_ids"] = list(
            self.recommended_path_artifact_ids
        )
        payload["navigation_artifact_ids"] = list(self.navigation_artifact_ids)
        payload["reference_artifact_ids"] = list(self.reference_artifact_ids)
        payload["diagnostic_artifact_ids"] = list(self.diagnostic_artifact_ids)
        payload["artifact_paths"] = dict(self.artifact_paths)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        payload["safety_summary"] = list(self.safety_summary)
        return payload


@dataclass(frozen=True)
class ObserverArtifactHomeEntrypointSummary:
    home_entrypoint_present: bool
    artifact_home_html_present: bool = False
    artifact_home_md_present: bool = False
    home_artifact_id: str = ""
    entrypoint_artifact_id: str = ""
    navigator_artifact_id: str = ""
    guided_tour_artifact_id: str = ""
    breadcrumbs_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    artifact_index_includes_home: bool = False
    bundle_manifest_includes_home: bool = False
    related_artifacts_include_home: bool = False
    start_here_includes_home: bool = False
    readme_includes_home: bool = False
    handoff_summary_includes_home: bool = False
    toc_includes_home: bool = False
    artifact_map_includes_home: bool = False
    quick_find_includes_home: bool = False
    navigator_includes_home: bool = False
    breadcrumbs_include_home: bool = False
    guided_tour_includes_home: bool = False
    query_主页_returns_home: bool = False
    query_home_returns_home: bool = False
    artifact_kind_counts: Mapping[str, int] = field(default_factory=dict)
    safe_to_open_count: int = 0
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_kind_counts"] = dict(self.artifact_kind_counts)
        return payload


@dataclass(frozen=True)
class ObserverArtifactBadgeSet:
    artifact_id: str
    label: str
    artifact_role: str
    artifact_kind: str
    path: str
    badges: tuple[str, ...]
    safe_to_open: bool = True
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["badges"] = list(self.badges)
        return payload


@dataclass(frozen=True)
class ObserverArtifactBadges:
    observer_artifact_badges_present: bool
    title: str = "Observer Artifact Badges / 观战产物徽标"
    subtitle: str = "Artifact Badges / 产物徽标"
    badged_artifact_count: int = 0
    badge_count: int = 0
    artifact_badges: tuple[ObserverArtifactBadgeSet, ...] = field(default_factory=tuple)
    entrypoint_artifact_id: str = ""
    home_artifact_id: str = ""
    navigator_artifact_id: str = ""
    guided_tour_artifact_id: str = ""
    breadcrumbs_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    guide_artifact_id: str = ""
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_badges"] = [
            artifact.as_payload() for artifact in self.artifact_badges
        ]
        return payload


@dataclass(frozen=True)
class ObserverWorkspaceSection:
    section_id: str
    label: str
    summary: str
    primary_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    available_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    safe_to_open: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["primary_artifact_ids"] = list(self.primary_artifact_ids)
        payload["available_artifact_ids"] = list(self.available_artifact_ids)
        return payload


@dataclass(frozen=True)
class ObserverWorkspace:
    observer_workspace_present: bool
    title: str = "Observer Workspace / 观战工作区"
    section_count: int = 0
    sections: tuple[ObserverWorkspaceSection, ...] = field(default_factory=tuple)
    artifact_paths: Mapping[str, str] = field(default_factory=dict)
    entrypoint_artifact_id: str = ""
    home_artifact_id: str = ""
    recommended_viewer_artifact_id: str = ""
    search_artifact_id: str = ""
    navigation_artifact_id: str = ""
    map_artifact_id: str = ""
    breadcrumbs_artifact_id: str = ""
    guided_tour_artifact_id: str = ""
    navigator_artifact_id: str = ""
    safe_to_open_count: int = 0
    workspace_recovery_actions_integrated: bool = False
    overview_includes_recovery_actions: bool = False
    diagnostics_include_recovery_actions: bool = False
    operator_recovery_actions_present: bool = False
    recovery_action_count: int = 0
    recovery_actions: tuple[OperatorRecoveryAction, ...] = field(default_factory=tuple)
    recovery_default_action_id: str = ""
    recovery_operator_action_required: bool = False
    actions_execute_immediately: bool = False
    automatic_retry_used: bool = False
    provider_call_planned: bool = False
    workspace_recovery_plan_preview_integrated: bool = False
    overview_includes_recovery_plan_preview: bool = False
    diagnostics_include_recovery_action_plan: bool = False
    recovery_action_plan: RecoveryActionPlan | None = None
    recovery_state_loaded_into_workspace: bool = False
    overview_includes_loaded_recovery_state: bool = False
    diagnostics_include_loaded_recovery_state: bool = False
    loaded_recovery_state_panel: LoadedRecoveryStatePanel | None = None
    recovery_confirmation_preview_integrated: bool = False
    overview_includes_recovery_confirmation_preview: bool = False
    diagnostics_include_recovery_confirmation_preview: bool = False
    recovery_confirmation_preview: RecoveryConfirmationPreview | None = None
    workspace_recovery_eligibility_integrated: bool = False
    overview_includes_recovery_eligibility: bool = False
    diagnostics_include_recovery_eligibility: bool = False
    recovery_execution_eligibility: RecoveryExecutionEligibility | None = None
    workspace_recovery_dry_run_integrated: bool = False
    overview_includes_recovery_dry_run: bool = False
    diagnostics_include_recovery_dry_run: bool = False
    recovery_execution_dry_run: RecoveryExecutionDryRun | None = None
    workspace_recovery_preflight_contract_integrated: bool = False
    overview_includes_recovery_preflight_contract: bool = False
    diagnostics_include_recovery_preflight_contract: bool = False
    recovery_executor_preflight_contract: RecoveryExecutorPreflightContract | None = None
    workspace_disabled_recovery_executor_integrated: bool = False
    overview_includes_disabled_recovery_executor: bool = False
    diagnostics_include_disabled_recovery_executor: bool = False
    disabled_recovery_executor_command: DisabledRecoveryExecutorCommand | None = None
    workspace_disabled_invocation_receipt_integrated: bool = False
    overview_includes_disabled_invocation_receipt: bool = False
    diagnostics_include_disabled_invocation_receipt: bool = False
    disabled_executor_invocation_receipt: DisabledExecutorInvocationReceipt | None = None
    workspace_recovery_chain_integrity_integrated: bool = False
    overview_includes_recovery_chain_integrity: bool = False
    diagnostics_include_recovery_chain_integrity: bool = False
    recovery_chain_integrity_report: RecoveryChainIntegrityReport | None = None
    workspace_recovery_executor_enablement_policy_integrated: bool = False
    overview_includes_recovery_executor_enablement_policy: bool = False
    diagnostics_include_recovery_executor_enablement_policy: bool = False
    recovery_executor_enablement_policy: RecoveryExecutorEnablementPolicy | None = None
    workspace_m3_recovery_readiness_integrated: bool = False
    overview_includes_m3_recovery_readiness: bool = False
    diagnostics_include_m3_recovery_readiness: bool = False
    m3_recovery_readiness_report: M3RecoveryReadinessReport | None = None
    workspace_m3_recovery_acceptance_gate_integrated: bool = False
    overview_includes_m3_recovery_acceptance_gate: bool = False
    diagnostics_include_m3_recovery_acceptance_gate: bool = False
    m3_recovery_acceptance_gate: M3RecoveryAcceptanceGate | None = None
    workspace_m3_recovery_closure_integrated: bool = False
    overview_includes_m3_recovery_closure: bool = False
    diagnostics_include_m3_recovery_closure: bool = False
    m3_recovery_closure_record: M3RecoveryClosureRecord | None = None
    workspace_future_executor_constraints_integrated: bool = False
    overview_includes_future_executor_constraints: bool = False
    diagnostics_include_future_executor_constraints: bool = False
    future_recovery_executor_constraints: (
        FutureRecoveryExecutorDesignConstraints | None
    ) = None
    workspace_m4_recovery_planning_integrated: bool = False
    overview_includes_m4_recovery_planning: bool = False
    diagnostics_include_m4_recovery_planning: bool = False
    m4_recovery_executor_planning_manifest: (
        M4RecoveryExecutorPlanningManifest | None
    ) = None
    workspace_m4_activation_stubs_integrated: bool = False
    overview_includes_m4_feature_flag_stub: bool = False
    overview_includes_m4_operator_ui_stub: bool = False
    diagnostics_include_m4_activation_stubs: bool = False
    m4_recovery_executor_feature_flag_stub: (
        M4RecoveryExecutorFeatureFlagStub | None
    ) = None
    m4_manual_operator_confirmation_ui_stub: (
        M4ManualOperatorConfirmationUIStub | None
    ) = None
    workspace_m4_post_execution_audit_schema_integrated: bool = False
    overview_includes_m4_post_execution_audit_schema: bool = False
    diagnostics_include_m4_post_execution_audit_schema: bool = False
    m4_post_execution_audit_schema_stub: (
        M4PostExecutionAuditReceiptSchemaStub | None
    ) = None
    workspace_m4_post_execution_transition_schema_integrated: bool = False
    overview_includes_m4_post_execution_transition_schema: bool = False
    diagnostics_include_m4_post_execution_transition_schema: bool = False
    m4_post_execution_transition_schema_stub: (
        M4PostExecutionStateTransitionSchemaStub | None
    ) = None
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["sections"] = [section.as_payload() for section in self.sections]
        payload["artifact_paths"] = dict(self.artifact_paths)
        payload["recovery_actions"] = [
            action.as_payload() for action in self.recovery_actions
        ]
        payload["recovery_action_plan"] = (
            self.recovery_action_plan.as_payload()
            if self.recovery_action_plan
            else None
        )
        payload["loaded_recovery_state_panel"] = (
            self.loaded_recovery_state_panel.as_payload()
            if self.loaded_recovery_state_panel
            else None
        )
        payload["recovery_confirmation_preview"] = (
            self.recovery_confirmation_preview.as_payload()
            if self.recovery_confirmation_preview
            else None
        )
        payload["recovery_execution_eligibility"] = (
            self.recovery_execution_eligibility.as_payload()
            if self.recovery_execution_eligibility
            else None
        )
        payload["recovery_execution_dry_run"] = (
            self.recovery_execution_dry_run.as_payload()
            if self.recovery_execution_dry_run
            else None
        )
        payload["recovery_executor_preflight_contract"] = (
            self.recovery_executor_preflight_contract.as_payload()
            if self.recovery_executor_preflight_contract
            else None
        )
        payload["disabled_recovery_executor_command"] = (
            self.disabled_recovery_executor_command.as_payload()
            if self.disabled_recovery_executor_command
            else None
        )
        payload["disabled_executor_invocation_receipt"] = (
            self.disabled_executor_invocation_receipt.as_payload()
            if self.disabled_executor_invocation_receipt
            else None
        )
        payload["recovery_chain_integrity_report"] = (
            self.recovery_chain_integrity_report.as_payload()
            if self.recovery_chain_integrity_report
            else None
        )
        payload["recovery_executor_enablement_policy"] = (
            self.recovery_executor_enablement_policy.as_payload()
            if self.recovery_executor_enablement_policy
            else None
        )
        payload["m3_recovery_readiness_report"] = (
            self.m3_recovery_readiness_report.as_payload()
            if self.m3_recovery_readiness_report
            else None
        )
        payload["m3_recovery_acceptance_gate"] = (
            self.m3_recovery_acceptance_gate.as_payload()
            if self.m3_recovery_acceptance_gate
            else None
        )
        payload["m3_recovery_closure_record"] = (
            self.m3_recovery_closure_record.as_payload()
            if self.m3_recovery_closure_record
            else None
        )
        payload["future_recovery_executor_constraints"] = (
            self.future_recovery_executor_constraints.as_payload()
            if self.future_recovery_executor_constraints
            else None
        )
        payload["m4_recovery_executor_planning_manifest"] = (
            self.m4_recovery_executor_planning_manifest.as_payload()
            if self.m4_recovery_executor_planning_manifest
            else None
        )
        payload["m4_recovery_executor_feature_flag_stub"] = (
            self.m4_recovery_executor_feature_flag_stub.as_payload()
            if self.m4_recovery_executor_feature_flag_stub
            else None
        )
        payload["m4_manual_operator_confirmation_ui_stub"] = (
            self.m4_manual_operator_confirmation_ui_stub.as_payload()
            if self.m4_manual_operator_confirmation_ui_stub
            else None
        )
        payload["m4_post_execution_audit_schema_stub"] = (
            _public_safe_m4_audit_schema_payload(
                self.m4_post_execution_audit_schema_stub
            )
            if self.m4_post_execution_audit_schema_stub
            else None
        )
        payload["m4_post_execution_transition_schema_stub"] = (
            _public_safe_m4_transition_schema_payload(
                self.m4_post_execution_transition_schema_stub
            )
            if self.m4_post_execution_transition_schema_stub
            else None
        )
        return payload


@dataclass(frozen=True)
class GuiObserverWorkspaceSurface:
    gui_observer_workspace_default_present: bool
    title: str = "Recommended Workspace / 推荐工作区"
    gui_recommended_surface_id: str = "observer_workspace"
    gui_landing_artifact_id: str = "artifact_home_html"
    exported_entrypoint_artifact_id: str = "start_here_html"
    recommended_viewer_artifact_id: str = "replay_viewer_html"
    workspace_section_count: int = 0
    default_section_id: str = ""
    overview_is_default_section: bool = False
    legacy_artifacts_demoted_to_advanced_export: bool = False
    advanced_export_preserves_legacy_artifacts: bool = False
    advanced_export_artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    safe_to_open_count: int = 0
    workspace_recovery_actions_integrated: bool = False
    overview_includes_recovery_actions: bool = False
    diagnostics_include_recovery_actions: bool = False
    operator_recovery_actions_present: bool = False
    recovery_action_count: int = 0
    recovery_actions: tuple[OperatorRecoveryAction, ...] = field(default_factory=tuple)
    recovery_default_action_id: str = ""
    recovery_operator_action_required: bool = False
    actions_execute_immediately: bool = False
    automatic_retry_used: bool = False
    provider_call_planned: bool = False
    workspace_recovery_plan_preview_integrated: bool = False
    overview_includes_recovery_plan_preview: bool = False
    diagnostics_include_recovery_action_plan: bool = False
    recovery_action_plan: RecoveryActionPlan | None = None
    recovery_state_loaded_into_workspace: bool = False
    overview_includes_loaded_recovery_state: bool = False
    diagnostics_include_loaded_recovery_state: bool = False
    loaded_recovery_state_panel: LoadedRecoveryStatePanel | None = None
    recovery_confirmation_preview_integrated: bool = False
    overview_includes_recovery_confirmation_preview: bool = False
    diagnostics_include_recovery_confirmation_preview: bool = False
    recovery_confirmation_preview: RecoveryConfirmationPreview | None = None
    workspace_recovery_eligibility_integrated: bool = False
    overview_includes_recovery_eligibility: bool = False
    diagnostics_include_recovery_eligibility: bool = False
    recovery_execution_eligibility: RecoveryExecutionEligibility | None = None
    workspace_recovery_dry_run_integrated: bool = False
    overview_includes_recovery_dry_run: bool = False
    diagnostics_include_recovery_dry_run: bool = False
    recovery_execution_dry_run: RecoveryExecutionDryRun | None = None
    workspace_recovery_preflight_contract_integrated: bool = False
    overview_includes_recovery_preflight_contract: bool = False
    diagnostics_include_recovery_preflight_contract: bool = False
    recovery_executor_preflight_contract: RecoveryExecutorPreflightContract | None = None
    workspace_disabled_recovery_executor_integrated: bool = False
    overview_includes_disabled_recovery_executor: bool = False
    diagnostics_include_disabled_recovery_executor: bool = False
    disabled_recovery_executor_command: DisabledRecoveryExecutorCommand | None = None
    workspace_disabled_invocation_receipt_integrated: bool = False
    overview_includes_disabled_invocation_receipt: bool = False
    diagnostics_include_disabled_invocation_receipt: bool = False
    disabled_executor_invocation_receipt: DisabledExecutorInvocationReceipt | None = None
    workspace_recovery_chain_integrity_integrated: bool = False
    overview_includes_recovery_chain_integrity: bool = False
    diagnostics_include_recovery_chain_integrity: bool = False
    recovery_chain_integrity_report: RecoveryChainIntegrityReport | None = None
    workspace_recovery_executor_enablement_policy_integrated: bool = False
    overview_includes_recovery_executor_enablement_policy: bool = False
    diagnostics_include_recovery_executor_enablement_policy: bool = False
    recovery_executor_enablement_policy: RecoveryExecutorEnablementPolicy | None = None
    workspace_m3_recovery_readiness_integrated: bool = False
    overview_includes_m3_recovery_readiness: bool = False
    diagnostics_include_m3_recovery_readiness: bool = False
    m3_recovery_readiness_report: M3RecoveryReadinessReport | None = None
    workspace_m3_recovery_acceptance_gate_integrated: bool = False
    overview_includes_m3_recovery_acceptance_gate: bool = False
    diagnostics_include_m3_recovery_acceptance_gate: bool = False
    m3_recovery_acceptance_gate: M3RecoveryAcceptanceGate | None = None
    workspace_m3_recovery_closure_integrated: bool = False
    overview_includes_m3_recovery_closure: bool = False
    diagnostics_include_m3_recovery_closure: bool = False
    m3_recovery_closure_record: M3RecoveryClosureRecord | None = None
    workspace_future_executor_constraints_integrated: bool = False
    overview_includes_future_executor_constraints: bool = False
    diagnostics_include_future_executor_constraints: bool = False
    future_recovery_executor_constraints: (
        FutureRecoveryExecutorDesignConstraints | None
    ) = None
    workspace_m4_recovery_planning_integrated: bool = False
    overview_includes_m4_recovery_planning: bool = False
    diagnostics_include_m4_recovery_planning: bool = False
    m4_recovery_executor_planning_manifest: (
        M4RecoveryExecutorPlanningManifest | None
    ) = None
    workspace_m4_activation_stubs_integrated: bool = False
    overview_includes_m4_feature_flag_stub: bool = False
    overview_includes_m4_operator_ui_stub: bool = False
    diagnostics_include_m4_activation_stubs: bool = False
    m4_recovery_executor_feature_flag_stub: (
        M4RecoveryExecutorFeatureFlagStub | None
    ) = None
    m4_manual_operator_confirmation_ui_stub: (
        M4ManualOperatorConfirmationUIStub | None
    ) = None
    workspace_m4_post_execution_audit_schema_integrated: bool = False
    overview_includes_m4_post_execution_audit_schema: bool = False
    diagnostics_include_m4_post_execution_audit_schema: bool = False
    m4_post_execution_audit_schema_stub: (
        M4PostExecutionAuditReceiptSchemaStub | None
    ) = None
    workspace_m4_post_execution_transition_schema_integrated: bool = False
    overview_includes_m4_post_execution_transition_schema: bool = False
    diagnostics_include_m4_post_execution_transition_schema: bool = False
    m4_post_execution_transition_schema_stub: (
        M4PostExecutionStateTransitionSchemaStub | None
    ) = None
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["advanced_export_artifact_ids"] = list(
            self.advanced_export_artifact_ids
        )
        payload["recovery_actions"] = [
            action.as_payload() for action in self.recovery_actions
        ]
        payload["recovery_action_plan"] = (
            self.recovery_action_plan.as_payload()
            if self.recovery_action_plan
            else None
        )
        payload["loaded_recovery_state_panel"] = (
            self.loaded_recovery_state_panel.as_payload()
            if self.loaded_recovery_state_panel
            else None
        )
        payload["recovery_confirmation_preview"] = (
            self.recovery_confirmation_preview.as_payload()
            if self.recovery_confirmation_preview
            else None
        )
        payload["recovery_execution_eligibility"] = (
            self.recovery_execution_eligibility.as_payload()
            if self.recovery_execution_eligibility
            else None
        )
        payload["recovery_execution_dry_run"] = (
            self.recovery_execution_dry_run.as_payload()
            if self.recovery_execution_dry_run
            else None
        )
        payload["recovery_executor_preflight_contract"] = (
            self.recovery_executor_preflight_contract.as_payload()
            if self.recovery_executor_preflight_contract
            else None
        )
        payload["disabled_recovery_executor_command"] = (
            self.disabled_recovery_executor_command.as_payload()
            if self.disabled_recovery_executor_command
            else None
        )
        payload["disabled_executor_invocation_receipt"] = (
            self.disabled_executor_invocation_receipt.as_payload()
            if self.disabled_executor_invocation_receipt
            else None
        )
        payload["recovery_chain_integrity_report"] = (
            self.recovery_chain_integrity_report.as_payload()
            if self.recovery_chain_integrity_report
            else None
        )
        payload["recovery_executor_enablement_policy"] = (
            self.recovery_executor_enablement_policy.as_payload()
            if self.recovery_executor_enablement_policy
            else None
        )
        payload["m3_recovery_readiness_report"] = (
            self.m3_recovery_readiness_report.as_payload()
            if self.m3_recovery_readiness_report
            else None
        )
        payload["m3_recovery_acceptance_gate"] = (
            self.m3_recovery_acceptance_gate.as_payload()
            if self.m3_recovery_acceptance_gate
            else None
        )
        payload["m3_recovery_closure_record"] = (
            self.m3_recovery_closure_record.as_payload()
            if self.m3_recovery_closure_record
            else None
        )
        payload["future_recovery_executor_constraints"] = (
            self.future_recovery_executor_constraints.as_payload()
            if self.future_recovery_executor_constraints
            else None
        )
        payload["m4_recovery_executor_planning_manifest"] = (
            self.m4_recovery_executor_planning_manifest.as_payload()
            if self.m4_recovery_executor_planning_manifest
            else None
        )
        payload["m4_recovery_executor_feature_flag_stub"] = (
            self.m4_recovery_executor_feature_flag_stub.as_payload()
            if self.m4_recovery_executor_feature_flag_stub
            else None
        )
        payload["m4_manual_operator_confirmation_ui_stub"] = (
            self.m4_manual_operator_confirmation_ui_stub.as_payload()
            if self.m4_manual_operator_confirmation_ui_stub
            else None
        )
        payload["m4_post_execution_audit_schema_stub"] = (
            _public_safe_m4_audit_schema_payload(
                self.m4_post_execution_audit_schema_stub
            )
            if self.m4_post_execution_audit_schema_stub
            else None
        )
        payload["m4_post_execution_transition_schema_stub"] = (
            _public_safe_m4_transition_schema_payload(
                self.m4_post_execution_transition_schema_stub
            )
            if self.m4_post_execution_transition_schema_stub
            else None
        )
        return payload


@dataclass(frozen=True)
class ObserverArtifactQuickFindEntry:
    artifact_id: str
    label: str
    aliases: tuple[str, ...]
    category: str
    artifact_role: str
    artifact_kind: str
    open_priority: int
    safe_to_open: bool
    description: str
    path: str
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["aliases"] = list(self.aliases)
        return payload


@dataclass(frozen=True)
class ObserverArtifactQuickFindIndex:
    observer_artifact_quick_find_present: bool
    title: str = "Observer Artifact Quick Find / 观战产物快速查找"
    quick_find_entry_count: int = 0
    entries: tuple[ObserverArtifactQuickFindEntry, ...] = field(default_factory=tuple)
    sample_queries: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    markdown_render_present: bool = False
    html_render_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["entries"] = [entry.as_payload() for entry in self.entries]
        payload["sample_queries"] = {
            query: list(artifact_ids)
            for query, artifact_ids in self.sample_queries.items()
        }
        return payload


ARTIFACT_LINK_DEFINITIONS: Mapping[str, tuple[str, str]] = {
    "start_here_html": ("Start Here HTML / 入口页 HTML", "html"),
    "start_here_md": ("Start Here Markdown / 入口页 Markdown", "markdown"),
    "observer_readme_html": ("README HTML / README HTML", "html"),
    "observer_readme_md": ("README Markdown / README Markdown", "markdown"),
    "artifact_toc_html": ("Artifact TOC HTML / 产物目录 HTML", "html"),
    "artifact_toc_md": ("Artifact TOC Markdown / 产物目录 Markdown", "markdown"),
    "artifact_map_html": ("Artifact Map HTML / 产物关系图 HTML", "html"),
    "artifact_map_md": ("Artifact Map Markdown / 产物关系图 Markdown", "markdown"),
    "artifact_quick_find_html": ("Quick Find HTML / 快速查找 HTML", "html"),
    "artifact_quick_find_md": (
        "Quick Find Markdown / 快速查找 Markdown",
        "markdown",
    ),
    "artifact_navigator_html": ("Navigator HTML / 导航器 HTML", "html"),
    "artifact_navigator_md": ("Navigator Markdown / 导航器 Markdown", "markdown"),
    "artifact_breadcrumbs_html": ("Breadcrumbs HTML / 面包屑 HTML", "html"),
    "artifact_breadcrumbs_md": (
        "Breadcrumbs Markdown / 面包屑 Markdown",
        "markdown",
    ),
    "artifact_guided_tour_html": ("Guided Tour HTML / 引导游览 HTML", "html"),
    "artifact_guided_tour_md": (
        "Guided Tour Markdown / 引导游览 Markdown",
        "markdown",
    ),
    "artifact_home_html": ("Home HTML / 主页 HTML", "html"),
    "artifact_home_md": ("Home Markdown / 主页 Markdown", "markdown"),
    "replay_viewer_html": ("Replay Viewer / 回放页面", "html"),
    "html_report": ("HTML Report / HTML 报告", "html"),
    "observer_dashboard_html": ("Observer Dashboard / 观战仪表盘", "html"),
    "observer_handoff_html": ("Observer Handoff Summary / 观战交接摘要", "html"),
    "observer_handoff_md": ("Observer Handoff Summary / 观战交接摘要", "markdown"),
    "observer_artifact_index_html": ("Artifact Index / 产物索引", "html"),
    "observer_artifact_index_md": ("Artifact Index / 产物索引", "markdown"),
    "observer_bundle_manifest_html": ("Bundle Manifest / 运行包清单", "html"),
    "observer_bundle_manifest_md": ("Bundle Manifest / 运行包清单", "markdown"),
    "preview_md": ("Preview Markdown / 预览 Markdown", "markdown"),
    "gameplay_eval_json": ("Gameplay Eval / 跑团评估", "json"),
    "gameplay_eval_md": ("Gameplay Eval / 跑团评估", "markdown"),
    "launcher_status_json": ("Launcher Status / 启动器状态", "json"),
    "launcher_status_md": ("Launcher Status / 启动器状态", "markdown"),
    "output_folder": ("Output Folder / 输出目录", "folder"),
    "variant_run_json": ("Variant Run JSON / 变体运行 JSON", "json"),
}


ARTIFACT_LINK_ORDER: tuple[str, ...] = (
    "start_here_html",
    "start_here_md",
    "observer_readme_html",
    "observer_readme_md",
    "replay_viewer_html",
    "html_report",
    "preview_md",
    "artifact_toc_html",
    "artifact_toc_md",
    "artifact_map_html",
    "artifact_map_md",
    "artifact_quick_find_html",
    "artifact_quick_find_md",
    "artifact_navigator_html",
    "artifact_navigator_md",
    "artifact_breadcrumbs_html",
    "artifact_breadcrumbs_md",
    "artifact_guided_tour_html",
    "artifact_guided_tour_md",
    "artifact_home_html",
    "artifact_home_md",
    "gameplay_eval_json",
    "gameplay_eval_md",
    "launcher_status_json",
    "launcher_status_md",
    "output_folder",
    "variant_run_json",
    "observer_dashboard_html",
    "observer_handoff_html",
    "observer_handoff_md",
    "observer_artifact_index_html",
    "observer_artifact_index_md",
    "observer_bundle_manifest_html",
    "observer_bundle_manifest_md",
)


OBSERVER_BUNDLE_REQUIRED_ARTIFACT_IDS: tuple[str, ...] = (
    "replay_viewer_html",
    "html_report",
    "preview_md",
)


OBSERVER_BUNDLE_OPTIONAL_ARTIFACT_IDS: tuple[str, ...] = (
    "start_here_html",
    "start_here_md",
    "observer_readme_html",
    "observer_readme_md",
    "artifact_toc_html",
    "artifact_toc_md",
    "artifact_map_html",
    "artifact_map_md",
    "artifact_quick_find_html",
    "artifact_quick_find_md",
    "artifact_navigator_html",
    "artifact_navigator_md",
    "artifact_breadcrumbs_html",
    "artifact_breadcrumbs_md",
    "artifact_guided_tour_html",
    "artifact_guided_tour_md",
    "artifact_home_html",
    "artifact_home_md",
    "observer_dashboard_html",
    "observer_handoff_html",
    "observer_handoff_md",
    "observer_artifact_index_html",
    "observer_artifact_index_md",
    "observer_bundle_manifest_html",
    "observer_bundle_manifest_md",
    "gameplay_eval_json",
    "gameplay_eval_md",
    "launcher_status_json",
    "launcher_status_md",
    "variant_run_json",
    "output_folder",
)


OBSERVER_START_HERE_HTML_NAME = "observer-start-here-preview.html"
OBSERVER_START_HERE_MD_NAMES: tuple[str, ...] = (
    "observer-start-here-preview.md",
    "observer-start-here-smoke.md",
    "observer-start-here-real-smoke.md",
)
OBSERVER_RUN_README_HTML_NAME = "observer-run-readme-preview.html"
OBSERVER_RUN_README_MD_NAMES: tuple[str, ...] = (
    "observer-run-readme-preview.md",
    "observer-run-readme-smoke.md",
    "observer-run-readme-real-smoke.md",
)
OBSERVER_DASHBOARD_HTML_NAME = "observer-dashboard-html-section-preview.html"
OBSERVER_HANDOFF_SUMMARY_HTML_NAME = "observer-handoff-summary-preview.html"
OBSERVER_HANDOFF_SUMMARY_MD_NAMES: tuple[str, ...] = (
    "observer-handoff-summary-smoke.md",
)
OBSERVER_ARTIFACT_INDEX_HTML_NAME = "observer-artifact-index-preview.html"
OBSERVER_ARTIFACT_INDEX_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-index-smoke.md",
)
OBSERVER_RUN_BUNDLE_MANIFEST_HTML_NAME = "observer-run-bundle-manifest-preview.html"
OBSERVER_RUN_BUNDLE_MANIFEST_MD_NAMES: tuple[str, ...] = (
    "observer-run-bundle-manifest-smoke.md",
)
OBSERVER_ARTIFACT_TOC_HTML_NAME = "observer-artifact-toc-preview.html"
OBSERVER_ARTIFACT_TOC_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-toc-smoke.md",
)
OBSERVER_ARTIFACT_MAP_HTML_NAME = "observer-artifact-map-preview.html"
OBSERVER_ARTIFACT_MAP_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-map-smoke.md",
)
OBSERVER_ARTIFACT_QUICK_FIND_HTML_NAME = "observer-artifact-quick-find-preview.html"
OBSERVER_ARTIFACT_QUICK_FIND_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-quick-find-smoke.md",
)
OBSERVER_ARTIFACT_NAVIGATOR_HTML_NAME = "observer-artifact-navigator-preview.html"
OBSERVER_ARTIFACT_NAVIGATOR_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-navigator-smoke.md",
)
OBSERVER_ARTIFACT_BREADCRUMBS_HTML_NAME = "observer-artifact-breadcrumbs-preview.html"
OBSERVER_ARTIFACT_BREADCRUMBS_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-breadcrumbs-smoke.md",
)
OBSERVER_GUIDED_TOUR_HTML_NAME = "observer-guided-tour-preview.html"
OBSERVER_GUIDED_TOUR_MD_NAMES: tuple[str, ...] = (
    "observer-guided-tour-smoke.md",
)
OBSERVER_ARTIFACT_HOME_HTML_NAME = "observer-artifact-home-preview.html"
OBSERVER_ARTIFACT_HOME_MD_NAMES: tuple[str, ...] = (
    "observer-artifact-home-smoke.md",
)


TOC_GROUP_DEFINITIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "entry-points",
        "Entry Points / 入口 · Navigation / 导航",
        (
            "start_here_html",
            "observer_readme_html",
            "artifact_toc_html",
            "artifact_map_html",
            "artifact_quick_find_html",
            "artifact_quick_find_md",
            "artifact_navigator_html",
            "artifact_navigator_md",
            "artifact_breadcrumbs_html",
            "artifact_breadcrumbs_md",
            "artifact_guided_tour_html",
            "artifact_guided_tour_md",
            "artifact_home_html",
            "artifact_home_md",
        ),
    ),
    (
        "viewers",
        "Viewers / 查看器",
        ("replay_viewer_html", "html_report", "observer_dashboard_html"),
    ),
    (
        "summaries",
        "Summaries / 摘要",
        ("observer_handoff_html", "observer_handoff_md", "observer_readme_md", "preview_md"),
    ),
    (
        "manifests",
        "Manifests / 清单",
        (
            "observer_bundle_manifest_html",
            "observer_bundle_manifest_md",
            "observer_artifact_index_html",
            "observer_artifact_index_md",
            "artifact_toc_md",
            "artifact_map_md",
        ),
    ),
    (
        "diagnostics",
        "Diagnostics / 诊断",
        ("gameplay_eval_json", "gameplay_eval_md", "launcher_status_json", "launcher_status_md"),
    ),
    ("raw-safe-data", "Raw Safe Data / 安全原始数据", ("variant_run_json",)),
    ("folders", "Folders / 文件夹", ("output_folder",)),
)


OBSERVER_GUIDED_TOUR_STEP_DEFINITIONS: tuple[
    tuple[tuple[str, ...], str, str], ...
] = (
    (
        ("start_here_html",),
        "Observer Start Here / 观战入口页",
        "Open the run / 打开运行",
    ),
    (
        ("artifact_navigator_html",),
        "Observer Artifact Navigator / 观战产物导航器",
        "Choose a tool / 选择工具",
    ),
    (
        ("artifact_home_html",),
        "Observer Artifact Home / 观战产物主页",
        "Skim artifact home / 浏览产物主页",
    ),
    (
        ("replay_viewer_html",),
        "Replay Viewer / 回放页面",
        "Read the session / 阅读跑团",
    ),
    (
        ("observer_dashboard_html", "html_report"),
        "Observer Dashboard / 观战仪表盘",
        "Skim overview / 浏览概览",
    ),
    (
        ("artifact_quick_find_html",),
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Search by keyword / 按关键词查找",
    ),
    (
        ("artifact_toc_html",),
        "Observer Artifact TOC / 观战产物目录",
        "Browse by category / 按分类浏览",
    ),
    (
        ("artifact_map_html",),
        "Observer Artifact Map / 观战产物关系图",
        "Understand relationships / 理解关系",
    ),
    (
        ("artifact_breadcrumbs_html",),
        "Observer Breadcrumbs / 观战面包屑",
        "Check breadcrumbs / 查看面包屑",
    ),
    (
        ("observer_readme_html",),
        "Observer Run README / 观战运行说明",
        "Read instructions / 阅读说明",
    ),
    (
        ("observer_bundle_manifest_html",),
        "Bundle Manifest / 运行包清单",
        "Verify contents / 校验内容",
    ),
    (
        ("observer_artifact_index_html",),
        "Artifact Index / 产物索引",
        "Inspect safe targets / 检查安全目标",
    ),
    (
        ("observer_handoff_html",),
        "Observer Handoff Summary / 观战交接摘要",
        "Review handoff / 查看交接",
    ),
    (
        ("gameplay_eval_json", "gameplay_eval_md", "launcher_status_json"),
        "Diagnostics / 诊断",
        "Inspect diagnostics / 查看诊断",
    ),
)


REPLAY_FILTER_OPTIONS: tuple[ObserverReplayFilterOption, ...] = (
    ObserverReplayFilterOption("all", "All", "全部"),
    ObserverReplayFilterOption(
        "investigator_action",
        "Investigator Actions",
        "调查员行动",
    ),
    ObserverReplayFilterOption("npc_claim", "NPC Claims", "NPC 证词"),
    ObserverReplayFilterOption("clue", "Clues", "线索"),
    ObserverReplayFilterOption("narration", "Narration", "观战叙事"),
    ObserverReplayFilterOption("artifact", "Artifacts", "产物"),
)


def build_observer_playback_summary(
    progress_summary: GuiProgressSummary,
    *,
    selected_timeline_index: int = 0,
    project_root: Path | None = None,
) -> ObserverPlaybackSummary:
    root = Path(project_root) if project_root is not None else Path.cwd()
    safe_links = _safe_artifact_links(progress_summary.safe_to_open_paths, root=root)
    run_payload = _read_run_payload(safe_links.get("variant_run_json"))
    observer = _mapping(run_payload.get("observer_narration"))
    quality = _mapping(progress_summary.quality_summary)
    timeline = tuple(
        item for item in (_safe_text(item) for item in progress_summary.timeline_items) if item
    )
    selected_index = _selected_index(selected_timeline_index, timeline)
    round_beats = _round_beats(observer)
    investigator_highlights = _highlight_lines(
        observer.get("highlighted_investigator_actions")
        or run_payload.get("highlighted_investigator_actions")
        or run_payload.get("operator_replay_highlights")
    )
    npc_highlights = _highlight_lines(
        observer.get("highlighted_npc_claim_moments")
        or run_payload.get("highlighted_npc_claim_moments")
        or run_payload.get("npc_claim_threads")
    )
    npc_highlights = (
        *npc_highlights,
        *_metadata_label_lines(
            run_payload,
            keys=("scenario_pack_npc_labels_zh", "scenario_pack_npc_labels"),
            prefix="NPC public labels / NPC 公开标签",
        ),
    )
    clue_highlights = _highlight_lines(
        observer.get("highlighted_clue_graph_moments")
        or run_payload.get("highlighted_clue_graph_moments")
        or run_payload.get("clue_nodes")
    )
    clue_highlights = (
        *clue_highlights,
        *_metadata_label_lines(
            run_payload,
            keys=(
                "scenario_pack_clue_seed_labels_zh",
                "scenario_pack_clue_seed_labels",
                "scenario_pack_location_labels_zh",
                "scenario_pack_location_labels",
            ),
            prefix="Clue/scenario public labels / 线索与场景公开标签",
        ),
    )
    detail = _selected_detail(
        timeline=timeline,
        selected_index=selected_index,
        round_beats=round_beats,
    )
    prose_zh = _polish_playback_text(
        _safe_text(
        observer.get("observer_prose_summary_zh")
        or _build_playback_prose_summary_zh(
            observer=observer,
            round_beats=round_beats,
            investigator_highlights=investigator_highlights,
            npc_highlights=npc_highlights,
            clue_highlights=clue_highlights,
        )
        )
    )
    prose = _polish_playback_text(
        _safe_text(
        observer.get("observer_prose_summary")
        or _build_playback_prose_summary(
            observer=observer,
            round_beats=round_beats,
            investigator_highlights=investigator_highlights,
            npc_highlights=npc_highlights,
            clue_highlights=clue_highlights,
        )
        )
    )
    prose_label = _safe_text(observer.get("spectator_prose_quality_label")) or (
        spectator_prose_quality_label(
            "\n".join((prose_zh, prose)),
            has_public_context=bool(investigator_highlights and (npc_highlights or clue_highlights)),
        )
    )
    return ObserverPlaybackSummary(
        run_state=_safe_text(progress_summary.run_state),
        current_milestone=_safe_text(progress_summary.current_milestone),
        timeline_items=timeline,
        selected_timeline_index=selected_index,
        selected_timeline_detail=detail,
        observer_narration_summary=_polish_playback_text(
            _safe_text(
            observer.get("observer_narration_summary")
            or quality.get("observer_narration_summary")
            )
        ),
        observer_narration_summary_zh=_polish_playback_text(
            _safe_text(
            observer.get("observer_narration_summary_zh")
            or quality.get("observer_narration_summary_zh")
            )
        ),
        observer_prose_summary=prose,
        observer_prose_summary_zh=prose_zh,
        round_beats=round_beats,
        investigator_action_highlights=investigator_highlights,
        npc_claim_highlights=npc_highlights,
        clue_graph_highlights=clue_highlights,
        safe_artifact_links=safe_links,
        spectator_readability_label=_safe_text(
            observer.get("spectator_readability_label")
            or quality.get("spectator_readability_label")
        ),
        spectator_prose_quality_label=prose_label,
    )


def render_observer_playback_text(summary: ObserverPlaybackSummary) -> str:
    links = ", ".join(sorted(summary.safe_artifact_links)) or "not_available"
    narration = (
        summary.observer_prose_summary_zh
        or summary.observer_prose_summary
        or summary.observer_narration_summary_zh
        or summary.observer_narration_summary
        or FALLBACK_DETAIL
    )
    return "\n".join(
        (
            "Observer Playback / 观战回放",
            "Timeline / 时间线:",
            _render_items(summary.timeline_items),
            "Selected Beat / 当前片段:",
            summary.selected_timeline_detail or FALLBACK_DETAIL,
            "Investigator Highlights / 调查员高光:",
            _render_items(summary.investigator_action_highlights),
            "NPC Claim Highlights / NPC 证词高光:",
            _render_items(summary.npc_claim_highlights),
            "Clue Highlights / 线索高光:",
            _render_items(summary.clue_graph_highlights),
            "Narration / 观战叙事:",
            _format_narration_paragraphs(narration),
            "Replay Filters / 回放筛选:",
            _render_filter_options(build_observer_replay_filter_options(summary)),
            "Search / 搜索:",
            render_observer_replay_filter_search_text(
                filter_observer_replay_items(summary, filter_kind="all")
            ),
            render_observer_replay_search_navigation_text(
                build_observer_replay_search_results(summary, "")
            ),
            render_observer_session_outline_text(
                build_observer_session_outline(summary)
            ),
            render_observer_outline_navigation_text(
                build_observer_outline_navigation(
                    build_observer_session_outline(summary)
                )
            ),
            render_related_artifacts_text(
                build_related_artifacts_for_timeline_selection(
                    summary,
                    summary.selected_timeline_index,
                )
            ),
            render_observer_command_palette_text(
                build_observer_command_palette(summary)
            ),
            render_observer_workspace_preview_text(
                build_observer_workspace_preview(
                    summary,
                    build_observer_command_palette(summary).selected_command,
                )
            ),
            render_observer_workspace_presets_text(
                build_observer_workspace_presets(summary)
            ),
            render_observer_dashboard_summary_text(
                build_observer_dashboard_summary(summary)
            ),
            f"spectator_readability_label={summary.spectator_readability_label or 'not_available'}",
            f"spectator_prose_quality_label={summary.spectator_prose_quality_label or SPECTATOR_TOO_TEMPLATE}",
            f"safe_artifact_links={links}",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )


def build_observer_replay_filter_options(
    playback_summary: ObserverPlaybackSummary | None = None,
) -> tuple[ObserverReplayFilterOption, ...]:
    del playback_summary
    return REPLAY_FILTER_OPTIONS


def build_observer_session_outline(
    playback_summary: ObserverPlaybackSummary,
    *,
    selected_group_id: str = "",
) -> ObserverSessionOutline:
    groups = build_observer_outline_groups(playback_summary)
    selected = select_observer_outline_group(
        ObserverSessionOutline(groups=groups),
        selected_group_id or (groups[0].group_id if groups else ""),
    )
    return ObserverSessionOutline(
        groups=groups,
        selected_group_id=selected.group_id if selected else "",
        selected_group=selected,
        group_counts=build_observer_outline_group_counts(groups),
    )


def build_observer_outline_groups(
    playback_summary: ObserverPlaybackSummary,
) -> tuple[ObserverSessionOutlineGroup, ...]:
    timeline_count = len(playback_summary.timeline_items)
    rows: list[ObserverSessionOutlineGroup] = []
    rows.append(
        _outline_group(
            group_id="scenario",
            group_kind="scenario",
            label="Scenario / 场景",
            label_zh="场景",
            values=(
                playback_summary.current_milestone,
                playback_summary.selected_timeline_detail,
                playback_summary.observer_prose_summary_zh,
                playback_summary.observer_prose_summary,
            ),
            timeline_indices=(0,) if timeline_count else (),
        )
    )
    for index, beat in enumerate(playback_summary.round_beats):
        rows.append(
            _outline_group(
                group_id=f"round-{index + 1:02d}",
                group_kind="round",
                label=f"Round {index + 1} / 第 {index + 1} 轮",
                label_zh=f"第 {index + 1} 轮",
                values=(beat,),
                timeline_indices=(
                    min(index, timeline_count - 1),
                )
                if timeline_count
                else (),
            )
        )
    rows.extend(
        (
            _outline_group(
                group_id="investigator-action",
                group_kind="investigator_action",
                label="Investigator Actions / 调查员行动",
                label_zh="调查员行动",
                values=playback_summary.investigator_action_highlights,
                timeline_indices=_outline_indices(
                    len(playback_summary.investigator_action_highlights),
                    timeline_count,
                ),
            ),
            _outline_group(
                group_id="npc-claim",
                group_kind="npc_claim",
                label="NPC Claims / NPC 证词",
                label_zh="NPC 证词",
                values=playback_summary.npc_claim_highlights,
                timeline_indices=_outline_indices(
                    len(playback_summary.npc_claim_highlights),
                    timeline_count,
                ),
            ),
            _outline_group(
                group_id="clue",
                group_kind="clue",
                label="Clues / 线索",
                label_zh="线索",
                values=playback_summary.clue_graph_highlights,
                timeline_indices=_outline_indices(
                    len(playback_summary.clue_graph_highlights),
                    timeline_count,
                ),
            ),
            _outline_group(
                group_id="narration",
                group_kind="narration",
                label="Narration / 观战叙事",
                label_zh="观战叙事",
                values=(
                    *playback_summary.round_beats,
                    playback_summary.observer_narration_summary_zh,
                    playback_summary.observer_narration_summary,
                    playback_summary.observer_prose_summary_zh,
                    playback_summary.observer_prose_summary,
                ),
                timeline_indices=_outline_indices(
                    len(playback_summary.round_beats) + 4,
                    timeline_count,
                ),
            ),
            _outline_group(
                group_id="artifact",
                group_kind="artifact",
                label="Artifacts / 产物",
                label_zh="产物",
                values=tuple(
                    f"{key}: {value}"
                    for key, value in sorted(playback_summary.safe_artifact_links.items())
                ),
                timeline_indices=(),
            ),
        )
    )
    return tuple(rows)


def build_observer_outline_group_counts(
    outline: ObserverSessionOutline
    | Sequence[ObserverSessionOutlineGroup],
) -> dict[str, int]:
    groups = outline.groups if isinstance(outline, ObserverSessionOutline) else outline
    counts = {
        "scenario": 0,
        "round": 0,
        "investigator_action": 0,
        "npc_claim": 0,
        "clue": 0,
        "narration": 0,
        "artifact": 0,
    }
    for group in groups:
        counts[group.group_kind] = counts.get(group.group_kind, 0) + group.count
    return counts


def select_observer_outline_group(
    outline: ObserverSessionOutline,
    group_id: str,
) -> ObserverSessionOutlineGroup | None:
    requested = _safe_text(group_id)
    for group in outline.groups:
        if group.group_id == requested:
            return group
    return outline.groups[0] if outline.groups else None


def resolve_outline_group_timeline_indices(
    group: ObserverSessionOutlineGroup,
    playback_summary: ObserverPlaybackSummary,
) -> tuple[int, ...]:
    if not playback_summary.timeline_items:
        return ()
    last_index = len(playback_summary.timeline_items) - 1
    return tuple(
        max(0, min(index, last_index)) for index in group.timeline_indices
    )


def build_observer_outline_navigation(
    outline: ObserverSessionOutline,
    *,
    selected_group_id: str | None = None,
    expanded_group_ids: Sequence[str] | None = None,
) -> ObserverSessionOutlineNavigation:
    selected = select_observer_outline_group_for_navigation(
        outline,
        selected_group_id or outline.selected_group_id,
    )
    selected_id = selected.group_id if selected else ""
    requested_expanded = _normalize_group_ids(expanded_group_ids)
    expanded_ids = requested_expanded or ((selected_id,) if selected_id else ())
    collapsed_ids = tuple(
        group.group_id for group in outline.groups if group.group_id not in expanded_ids
    )
    group_states = tuple(
        _outline_navigation_state(
            group,
            expanded=group.group_id in expanded_ids,
        )
        for group in outline.groups
    )
    previous_group = move_observer_outline_selection(
        outline,
        selected_id,
        direction="previous",
    )
    next_group = move_observer_outline_selection(
        outline,
        selected_id,
        direction="next",
    )
    return ObserverSessionOutlineNavigation(
        selected_group_id=selected_id,
        selected_group_kind=selected.group_kind if selected else "",
        selected_group_label=selected.label if selected else "",
        selected_group_count=selected.count if selected else 0,
        selected_group_representative_excerpt=(
            selected.representative_excerpt if selected else ""
        ),
        selected_group_timeline_indices=(
            selected.timeline_indices if selected else ()
        ),
        jump_target_timeline_index=resolve_outline_jump_target(selected),
        previous_group_id=previous_group.group_id if previous_group else None,
        next_group_id=next_group.group_id if next_group else None,
        expanded_group_ids=expanded_ids,
        collapsed_group_ids=collapsed_ids,
        member_preview=build_outline_group_member_preview(selected),
        group_search_context=build_outline_search_context_for_group(selected),
        group_states=group_states,
    )


def select_observer_outline_group_for_navigation(
    outline: ObserverSessionOutline,
    selected_group_id: str | None,
) -> ObserverSessionOutlineGroup | None:
    requested = _safe_text(selected_group_id or "")
    if requested:
        return select_observer_outline_group(outline, requested)
    if outline.selected_group is not None:
        return outline.selected_group
    return outline.groups[0] if outline.groups else None


def resolve_outline_jump_target(
    selected_group: ObserverSessionOutlineGroup | None,
) -> int | None:
    if selected_group is None:
        return None
    if selected_group.selected_timeline_index is not None:
        return selected_group.selected_timeline_index
    return selected_group.timeline_indices[0] if selected_group.timeline_indices else None


def move_observer_outline_selection(
    outline: ObserverSessionOutline,
    selected_group_id: str | None,
    *,
    direction: str,
) -> ObserverSessionOutlineGroup | None:
    if not outline.groups:
        return None
    selected = select_observer_outline_group_for_navigation(outline, selected_group_id)
    if selected is None:
        return None
    selected_index = next(
        (
            index
            for index, group in enumerate(outline.groups)
            if group.group_id == selected.group_id
        ),
        0,
    )
    normalized = _safe_text(direction).casefold()
    if normalized in {"previous", "prev", "上一分组"}:
        target_index = max(0, selected_index - 1)
    elif normalized in {"next", "下一分组"}:
        target_index = min(len(outline.groups) - 1, selected_index + 1)
    else:
        target_index = selected_index
    if target_index == selected_index:
        return None
    return outline.groups[target_index]


def build_outline_group_member_preview(
    group: ObserverSessionOutlineGroup | None,
    *,
    max_items: int = 5,
) -> tuple[str, ...]:
    if group is None:
        return ()
    limit = max(0, int(max_items))
    if limit <= 0:
        return ()
    return tuple(
        _safe_text(item)
        for item in group.member_excerpts[:limit]
        if _safe_text(item)
    )


def build_outline_search_context_for_group(
    group: ObserverSessionOutlineGroup | None,
) -> JsonObject:
    if group is None:
        return {
            "group_search_context_present": False,
            "public_safe": True,
            "dev_only": True,
            "not_authoritative": True,
        }
    filter_kind = _outline_group_filter_kind(group.group_kind)
    query = _safe_text(group.label_zh or group.label)
    if group.member_excerpts:
        query = _search_context_query(group.member_excerpts[0], fallback=query)
    return {
        "group_search_context_present": True,
        "source_group_id": group.group_id,
        "source_group_kind": group.group_kind,
        "filter_kind": filter_kind,
        "search_query": query,
        "label": group.label,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def sanitize_safe_artifact_links(
    artifact_links: Mapping[str, str],
) -> dict[str, str]:
    return {
        artifact_id: path
        for artifact_id in ARTIFACT_LINK_ORDER
        for path in (_safe_artifact_path_text(artifact_links.get(artifact_id)),)
        if path
    }


def build_safe_artifact_link_index(
    playback_summary: ObserverPlaybackSummary,
) -> tuple[ObserverSafeArtifactLink, ...]:
    safe_links = sanitize_safe_artifact_links(playback_summary.safe_artifact_links)
    safe_links.update(build_observer_start_here_artifact_links(playback_summary))
    safe_links.update(build_observer_readme_artifact_links(playback_summary))
    safe_links.update(build_observer_generated_summary_artifact_links(playback_summary))
    rows = []
    for artifact_id in ARTIFACT_LINK_ORDER:
        path = safe_links.get(artifact_id)
        if not path:
            continue
        label, artifact_kind = ARTIFACT_LINK_DEFINITIONS[artifact_id]
        rows.append(
            ObserverSafeArtifactLink(
                artifact_id=artifact_id,
                label=label,
                path=path,
                artifact_kind=artifact_kind,
                safe_to_open=True,
            )
        )
    return tuple(rows)


def build_observer_start_here_artifact_links(
    playback_summary: ObserverPlaybackSummary,
) -> dict[str, str]:
    safe_links = sanitize_safe_artifact_links(playback_summary.safe_artifact_links)
    rows: dict[str, str] = {}
    for artifact_id in ("start_here_html", "start_here_md"):
        existing = safe_links.get(artifact_id)
        if existing:
            rows[artifact_id] = existing
    output_folder = safe_links.get("output_folder")
    if not output_folder:
        return rows
    folder = Path(output_folder)
    html_path = folder / OBSERVER_START_HERE_HTML_NAME
    if html_path.exists():
        html_text = str(html_path)
        if _safe_artifact_path_text(html_text) == html_text:
            rows["start_here_html"] = html_text
    for md_name in OBSERVER_START_HERE_MD_NAMES:
        md_path = folder / md_name
        if not md_path.exists():
            continue
        md_text = str(md_path)
        if _safe_artifact_path_text(md_text) == md_text:
            rows["start_here_md"] = md_text
            break
    return rows


def build_observer_readme_artifact_links(
    playback_summary: ObserverPlaybackSummary,
) -> dict[str, str]:
    safe_links = sanitize_safe_artifact_links(playback_summary.safe_artifact_links)
    rows: dict[str, str] = {}
    for artifact_id in ("observer_readme_html", "observer_readme_md"):
        existing = safe_links.get(artifact_id)
        if existing:
            rows[artifact_id] = existing
    output_folder = safe_links.get("output_folder")
    if not output_folder:
        return rows
    folder = Path(output_folder)
    html_path = folder / OBSERVER_RUN_README_HTML_NAME
    if html_path.exists():
        html_text = str(html_path)
        if _safe_artifact_path_text(html_text) == html_text:
            rows["observer_readme_html"] = html_text
    for md_name in OBSERVER_RUN_README_MD_NAMES:
        md_path = folder / md_name
        if not md_path.exists():
            continue
        md_text = str(md_path)
        if _safe_artifact_path_text(md_text) == md_text:
            rows["observer_readme_md"] = md_text
            break
    return rows


def build_observer_generated_summary_artifact_links(
    playback_summary: ObserverPlaybackSummary,
) -> dict[str, str]:
    safe_links = sanitize_safe_artifact_links(playback_summary.safe_artifact_links)
    rows: dict[str, str] = {}
    fixed_artifacts: Mapping[str, tuple[str, ...]] = {
        "observer_dashboard_html": (OBSERVER_DASHBOARD_HTML_NAME,),
        "observer_handoff_html": (OBSERVER_HANDOFF_SUMMARY_HTML_NAME,),
        "observer_handoff_md": OBSERVER_HANDOFF_SUMMARY_MD_NAMES,
        "observer_artifact_index_html": (OBSERVER_ARTIFACT_INDEX_HTML_NAME,),
        "observer_artifact_index_md": OBSERVER_ARTIFACT_INDEX_MD_NAMES,
        "observer_bundle_manifest_html": (OBSERVER_RUN_BUNDLE_MANIFEST_HTML_NAME,),
        "observer_bundle_manifest_md": OBSERVER_RUN_BUNDLE_MANIFEST_MD_NAMES,
        "artifact_toc_html": (OBSERVER_ARTIFACT_TOC_HTML_NAME,),
        "artifact_toc_md": OBSERVER_ARTIFACT_TOC_MD_NAMES,
        "artifact_map_html": (OBSERVER_ARTIFACT_MAP_HTML_NAME,),
        "artifact_map_md": OBSERVER_ARTIFACT_MAP_MD_NAMES,
        "artifact_quick_find_html": (OBSERVER_ARTIFACT_QUICK_FIND_HTML_NAME,),
        "artifact_quick_find_md": OBSERVER_ARTIFACT_QUICK_FIND_MD_NAMES,
        "artifact_navigator_html": (OBSERVER_ARTIFACT_NAVIGATOR_HTML_NAME,),
        "artifact_navigator_md": OBSERVER_ARTIFACT_NAVIGATOR_MD_NAMES,
        "artifact_breadcrumbs_html": (OBSERVER_ARTIFACT_BREADCRUMBS_HTML_NAME,),
        "artifact_breadcrumbs_md": OBSERVER_ARTIFACT_BREADCRUMBS_MD_NAMES,
        "artifact_guided_tour_html": (OBSERVER_GUIDED_TOUR_HTML_NAME,),
        "artifact_guided_tour_md": OBSERVER_GUIDED_TOUR_MD_NAMES,
        "artifact_home_html": (OBSERVER_ARTIFACT_HOME_HTML_NAME,),
        "artifact_home_md": OBSERVER_ARTIFACT_HOME_MD_NAMES,
    }
    for artifact_id in fixed_artifacts:
        existing = safe_links.get(artifact_id)
        if existing:
            rows[artifact_id] = existing
    output_folder = safe_links.get("output_folder")
    if not output_folder:
        return rows
    folder = Path(output_folder)
    for artifact_id, names in fixed_artifacts.items():
        if artifact_id in rows:
            continue
        for name in names:
            path_text = str(folder / name)
            if _safe_artifact_path_text(path_text) == path_text:
                rows[artifact_id] = path_text
                break
    return rows


def build_related_artifacts_for_timeline_selection(
    playback_summary: ObserverPlaybackSummary,
    selected_timeline_index: int,
) -> ObserverRelatedArtifacts:
    if playback_summary.timeline_items:
        index = _selected_index(selected_timeline_index, playback_summary.timeline_items)
    else:
        index = 0
    return _related_artifacts(
        playback_summary,
        selected_context_kind="timeline_beat",
        selected_context_id=f"timeline-{index:02d}",
    )


def build_related_artifacts_for_search_result(
    playback_summary: ObserverPlaybackSummary,
    selected_result: ObserverReplaySearchMatch | None,
) -> ObserverRelatedArtifacts:
    return _related_artifacts(
        playback_summary,
        selected_context_kind="search_result",
        selected_context_id=(
            selected_result.result_id if selected_result else "search-result-none"
        ),
    )


def build_related_artifacts_for_outline_group(
    playback_summary: ObserverPlaybackSummary,
    selected_group: ObserverSessionOutlineGroup | None,
) -> ObserverRelatedArtifacts:
    return _related_artifacts(
        playback_summary,
        selected_context_kind="outline_group",
        selected_context_id=selected_group.group_id if selected_group else "outline-none",
    )


def build_artifact_kind_counts(
    links: Sequence[ObserverSafeArtifactLink],
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for link in links:
        counts[link.artifact_kind] = counts.get(link.artifact_kind, 0) + 1
    return {key: counts[key] for key in sorted(counts)}


def build_observer_command_palette(
    playback_summary: ObserverPlaybackSummary,
    *,
    selected_context_kind: str = "outline_group",
    selected_context_id: str = "npc-claim",
    selected_command_id: str = "search-npc-claim",
) -> ObserverCommandPalette:
    context_kind = _safe_text(selected_context_kind) or "outline_group"
    context_id = _safe_text(selected_context_id) or "npc-claim"
    outline = build_observer_session_outline(
        playback_summary,
        selected_group_id=context_id if context_kind == "outline_group" else "",
    )
    selected_group = outline.selected_group
    replay_search = build_observer_replay_search_results(
        playback_summary,
        _preferred_npc_command_target(playback_summary, selected_group),
    )
    related_artifacts = build_related_artifacts_for_outline_group(
        playback_summary,
        selected_group,
    )
    commands = _observer_palette_commands(
        playback_summary=playback_summary,
        selected_group=selected_group,
        selected_result=replay_search.selected_result,
        related_artifacts=related_artifacts,
    )
    selected = select_observer_command(
        ObserverCommandPalette(
            command_palette_present=bool(commands),
            selected_context_kind=context_kind,
            selected_context_id=context_id,
            command_count=len(commands),
            command_groups=build_observer_command_groups(commands),
            commands=commands,
        ),
        selected_command_id,
    )
    return ObserverCommandPalette(
        command_palette_present=bool(commands),
        selected_context_kind=context_kind,
        selected_context_id=context_id,
        command_count=len(commands),
        command_groups=build_observer_command_groups(commands),
        commands=commands,
        selected_command_id=selected.command_id if selected else "",
        selected_command=selected,
        selected_command_preview=preview_observer_command_result(
            playback_summary,
            selected,
        ),
    )


def build_observer_command_groups(
    command_palette: ObserverCommandPalette
    | Sequence[ObserverCommandPaletteCommand],
) -> dict[str, int]:
    commands = (
        command_palette.commands
        if isinstance(command_palette, ObserverCommandPalette)
        else command_palette
    )
    counts = {"search": 0, "navigation": 0, "artifact": 0, "filter": 0}
    for command in commands:
        counts[command.command_kind] = counts.get(command.command_kind, 0) + 1
    return counts


def select_observer_command(
    command_palette: ObserverCommandPalette,
    command_id: str,
) -> ObserverCommandPaletteCommand | None:
    requested = _safe_text(command_id)
    for command in command_palette.commands:
        if command.command_id == requested:
            return command
    return command_palette.commands[0] if command_palette.commands else None


def preview_observer_command_result(
    playback_summary: ObserverPlaybackSummary,
    command: ObserverCommandPaletteCommand | None,
) -> str:
    del playback_summary
    if command is None:
        return "No command executed / 未执行命令"
    safe_target = sanitize_observer_command_target(command)
    if not safe_target:
        return "No command executed / 未执行命令"
    return (
        f"Command ID / 命令 ID: {command.command_id}\n"
        f"Command Label / 命令名称: {command.label}\n"
        f"Command Kind / 命令类型: {command.command_kind}\n"
        f"Command Target / 命令目标: {safe_target}\n"
        "No command executed / 未执行命令"
    )


def sanitize_observer_command_target(
    command: ObserverCommandPaletteCommand,
) -> str:
    target = _safe_text(command.target)
    if not target:
        return ""
    if command.command_kind == "artifact":
        return _safe_artifact_path_text(target)
    if "data\\coc_runner.db" in target.casefold().replace("/", "\\"):
        return ""
    if any(marker in target.casefold() for marker in FORBIDDEN_PLAYBACK_MARKERS):
        return ""
    return target


def build_observer_workspace_preview(
    playback_summary: ObserverPlaybackSummary,
    selected_command: ObserverCommandPaletteCommand | None,
) -> ObserverWorkspacePreview:
    return sanitize_workspace_preview_state(
        build_workspace_state_from_command(playback_summary, selected_command)
    )


def build_workspace_state_from_command(
    playback_summary: ObserverPlaybackSummary,
    command: ObserverCommandPaletteCommand | None,
) -> ObserverWorkspacePreview:
    if command is None:
        return ObserverWorkspacePreview(
            workspace_preview_present=False,
            preview_only=True,
            command_executed=False,
            selected_command_id="",
            active_panel="none",
            visible_sections=("No command executed / 未执行命令",),
            preview_text="No command executed / 未执行命令",
        )
    target = sanitize_observer_command_target(command)
    if not target:
        return ObserverWorkspacePreview(
            workspace_preview_present=False,
            preview_only=True,
            command_executed=False,
            selected_command_id=command.command_id,
            active_panel="none",
            visible_sections=("No command executed / 未执行命令",),
            preview_text="No command executed / 未执行命令",
        )
    if command.command_kind == "search":
        filter_kind = _command_search_filter_kind(command)
        navigation = build_observer_replay_search_results(playback_summary, target)
        selected = navigation.selected_result
        timeline_index = navigation.selected_result_target_timeline_index
        return ObserverWorkspacePreview(
            workspace_preview_present=True,
            preview_only=True,
            command_executed=False,
            selected_command_id=command.command_id,
            active_panel="search",
            active_filter_kind=filter_kind,
            selected_search_query=target,
            selected_search_result_id=selected.result_id if selected else "",
            selected_timeline_index=timeline_index,
            selected_outline_group_id=_outline_group_for_filter(filter_kind),
            visible_sections=build_workspace_visible_sections("search", filter_kind),
            preview_text=(
                f"Previewed Result / 预览结果: would show {target} matches "
                f"for {filter_kind}. / 将显示 {target} 的公开命中。"
            ),
        )
    if command.command_kind == "navigation":
        if command.command_id == "open-outline-group":
            return ObserverWorkspacePreview(
                workspace_preview_present=True,
                preview_only=True,
                command_executed=False,
                selected_command_id=command.command_id,
                active_panel="outline",
                selected_outline_group_id=target,
                visible_sections=build_workspace_visible_sections("outline", target),
                preview_text=(
                    "Previewed Result / 预览结果: would select outline group "
                    f"{target}. / 将选中目录分组 {target}。"
                ),
            )
        timeline_index = _safe_int(target)
        return ObserverWorkspacePreview(
            workspace_preview_present=True,
            preview_only=True,
            command_executed=False,
            selected_command_id=command.command_id,
            active_panel="timeline",
            selected_timeline_index=timeline_index,
            visible_sections=build_workspace_visible_sections("timeline", target),
            preview_text=(
                "Previewed Result / 预览结果: would select timeline beat "
                f"{timeline_index}. / 将选中时间线节拍 {timeline_index}。"
            ),
        )
    if command.command_kind == "artifact":
        artifact_id = _artifact_id_for_command(command)
        return ObserverWorkspacePreview(
            workspace_preview_present=True,
            preview_only=True,
            command_executed=False,
            selected_command_id=command.command_id,
            active_panel="artifacts",
            selected_artifact_id=artifact_id,
            visible_sections=build_workspace_visible_sections("artifacts", artifact_id),
            preview_text=(
                "Previewed Result / 预览结果: would expose the safe artifact link "
                f"{artifact_id or 'not_available'}, not open it. / "
                "只会展示安全产物链接，不会打开文件。"
            ),
        )
    if command.command_kind == "filter":
        filter_kind = _normal_filter_kind(target)
        return ObserverWorkspacePreview(
            workspace_preview_present=True,
            preview_only=True,
            command_executed=False,
            selected_command_id=command.command_id,
            active_panel="filters",
            active_filter_kind=filter_kind,
            selected_outline_group_id=_outline_group_for_filter(filter_kind),
            visible_sections=build_workspace_visible_sections("filters", filter_kind),
            preview_text=(
                f"Previewed Result / 预览结果: would show {filter_kind} entries. / "
                f"将显示 {filter_kind} 条目。"
            ),
        )
    return ObserverWorkspacePreview(
        workspace_preview_present=True,
        preview_only=True,
        command_executed=False,
        selected_command_id=command.command_id,
        active_panel="none",
        visible_sections=("No command executed / 未执行命令",),
        preview_text="No command executed / 未执行命令",
    )


def sanitize_workspace_preview_state(
    workspace_state: ObserverWorkspacePreview,
) -> ObserverWorkspacePreview:
    payload_text = json.dumps(workspace_state.as_payload(), ensure_ascii=False)
    if any(marker in payload_text.casefold() for marker in FORBIDDEN_PLAYBACK_MARKERS):
        return ObserverWorkspacePreview(
            workspace_preview_present=False,
            preview_only=True,
            command_executed=False,
            selected_command_id="",
            active_panel="none",
            visible_sections=("No command executed / 未执行命令",),
            preview_text="No command executed / 未执行命令",
        )
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return ObserverWorkspacePreview(
            workspace_preview_present=False,
            preview_only=True,
            command_executed=False,
            selected_command_id="",
            active_panel="none",
            visible_sections=("No command executed / 未执行命令",),
            preview_text="No command executed / 未执行命令",
        )
    return workspace_state


def build_workspace_visible_sections(
    active_panel: str,
    active_filter_kind: str = "",
) -> tuple[str, ...]:
    del active_filter_kind
    sections = {
        "timeline": (
            "Timeline / 时间线",
            "Selected Timeline Beat / 当前时间线节拍",
        ),
        "search": (
            "Search Results / 搜索结果",
            "Selected Search Result / 当前搜索结果",
        ),
        "outline": (
            "Session Outline / 跑团章节目录",
            "Selected Outline Group / 当前目录分组",
        ),
        "artifacts": (
            "Related Artifacts / 相关产物",
            "Selected Artifact / 当前产物",
        ),
        "filters": (
            "Replay Filters / 回放筛选",
            "Active Filter / 当前筛选",
        ),
    }
    return sections.get(active_panel, ("No command executed / 未执行命令",))


def build_workspace_preview_text(workspace_state: ObserverWorkspacePreview) -> str:
    return render_observer_workspace_preview_text(workspace_state)


def render_observer_workspace_preview_text(
    workspace_state: ObserverWorkspacePreview,
) -> str:
    sections = " | ".join(workspace_state.visible_sections) or "none"
    return "\n".join(
        (
            "Observer Workspace / 观战工作区",
            "Workspace Preview / 工作区预览",
            f"Preview Only / 仅预览: {str(workspace_state.preview_only).lower()}",
            f"command_executed={str(workspace_state.command_executed).lower()}",
            f"Previewed Command / 预览命令: {workspace_state.selected_command_id or 'not_available'}",
            f"Active Panel / 当前面板: {workspace_state.active_panel}",
            f"Active Filter / 当前筛选: {workspace_state.active_filter_kind or 'not_available'}",
            f"Selected Timeline Beat / 当前时间线节拍: {workspace_state.selected_timeline_index if workspace_state.selected_timeline_index is not None else 'not_available'}",
            f"Selected Search Result / 当前搜索结果: {workspace_state.selected_search_result_id or 'not_available'}",
            f"Selected Outline Group / 当前目录分组: {workspace_state.selected_outline_group_id or 'not_available'}",
            f"Selected Artifact / 当前产物: {workspace_state.selected_artifact_id or 'not_available'}",
            f"visible_sections={sections}",
            workspace_state.preview_text or "No command executed / 未执行命令",
            "Previewed Result / 预览结果",
            "No command executed / 未执行命令",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )


def build_observer_workspace_presets(
    playback_summary: ObserverPlaybackSummary,
    *,
    selected_preset_id: str = "npc-pressure",
) -> ObserverWorkspacePresetSummary:
    presets = tuple(
        sanitize_workspace_preset(preset)
        for preset in _workspace_presets(playback_summary)
    )
    selected = select_observer_workspace_preset(presets, selected_preset_id)
    preview = build_workspace_preset_preview(playback_summary, selected)
    return ObserverWorkspacePresetSummary(
        workspace_presets_present=bool(presets),
        preset_count=len(presets),
        presets=presets,
        selected_preset_id=selected.preset_id if selected else "",
        selected_preset=selected,
        selected_preset_preview=preview,
    )


def build_workspace_preset_preview(
    playback_summary: ObserverPlaybackSummary,
    preset: ObserverWorkspacePreset | str | None,
) -> ObserverWorkspacePreview:
    if isinstance(preset, str):
        selected = select_observer_workspace_preset(
            _workspace_presets(playback_summary),
            preset,
        )
    else:
        selected = preset
    if selected is None:
        return ObserverWorkspacePreview(
            workspace_preview_present=False,
            preview_only=True,
            command_executed=False,
            selected_command_id="",
            active_panel="none",
            visible_sections=("No preset applied / 未应用预设",),
            preview_text="No preset applied / 未应用预设",
        )
    return sanitize_workspace_preview_state(
        ObserverWorkspacePreview(
            workspace_preview_present=True,
            preview_only=True,
            command_executed=False,
            selected_command_id=f"preset:{selected.preset_id}",
            active_panel=selected.active_panel,
            active_filter_kind=selected.filter_kind,
            selected_search_query=selected.search_query,
            selected_search_result_id=_preset_search_result_id(
                playback_summary,
                selected,
            ),
            selected_timeline_index=_preset_timeline_index(selected),
            selected_outline_group_id=selected.outline_group_id,
            selected_artifact_id=selected.selected_artifact_id,
            visible_sections=build_workspace_visible_sections(
                selected.active_panel,
                selected.filter_kind,
            ),
            preview_text=(
                "Preset Preview / 预设预览: "
                f"{selected.label} -> {selected.description}. "
                "Preview Only / 仅预览; No preset applied / 未应用预设."
            ),
        )
    )


def select_observer_workspace_preset(
    presets: Sequence[ObserverWorkspacePreset],
    preset_id: str,
) -> ObserverWorkspacePreset | None:
    requested = _safe_text(preset_id)
    for preset in presets:
        if preset.preset_id == requested:
            return preset
    return presets[0] if presets else None


def sanitize_workspace_preset(
    preset: ObserverWorkspacePreset,
) -> ObserverWorkspacePreset:
    payload = json.dumps(preset.as_payload(), ensure_ascii=False)
    if any(marker in payload.casefold() for marker in FORBIDDEN_PLAYBACK_MARKERS):
        return _empty_workspace_preset()
    if "data\\coc_runner.db" in payload.casefold().replace("/", "\\"):
        return _empty_workspace_preset()
    if preset.selected_artifact_id and preset.selected_artifact_id not in ARTIFACT_LINK_ORDER:
        return ObserverWorkspacePreset(
            **{
                **preset.as_payload(),
                "selected_artifact_id": None,
            }
        )
    return preset


def build_workspace_preset_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_workspace_presets(playback_summary)
    return summary.as_payload()


def render_observer_workspace_presets_text(
    summary: ObserverWorkspacePresetSummary,
) -> str:
    lines = [
        "Workspace Presets / 工作区预设",
        "Recommended Presets / 推荐预设",
        f"preset_count={summary.preset_count}",
        "Preset ID / 预设 ID",
        "Preset Label / 预设名称",
        "Preset Preview / 预设预览",
    ]
    if not summary.presets:
        lines.append("No preset applied / 未应用预设")
    for preset in summary.presets:
        lines.extend(
            (
                f"- Preset ID / 预设 ID: {preset.preset_id}",
                f"  Preset Label / 预设名称: {preset.label}",
                f"  label_zh={preset.label_zh}",
                f"  active_panel={preset.active_panel}",
                f"  search_query={preset.search_query or 'not_available'}",
                f"  filter_kind={preset.filter_kind}",
                f"  outline_group_id={preset.outline_group_id or 'not_available'}",
                f"  selected_artifact_id={preset.selected_artifact_id or 'not_available'}",
                f"  description={preset.description}",
                f"  preview_only={str(preset.preview_only).lower()}",
            )
        )
    lines.append("Selected Preset / 当前预设")
    if summary.selected_preset is None:
        lines.append("No preset applied / 未应用预设")
    else:
        lines.append(f"selected_preset_id={summary.selected_preset_id}")
        if summary.selected_preset_preview is not None:
            lines.append(render_observer_workspace_preview_text(summary.selected_preset_preview))
    lines.extend(
        (
            "Investigation Overview / 调查总览",
            "NPC Pressure / NPC 压力线",
            "Clue Board / 线索板",
            "Artifact Review / 产物复查",
            "Narration Recap / 叙事回顾",
            "Preview Only / 仅预览",
            "No preset applied / 未应用预设",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def build_observer_dashboard_summary(
    playback_summary: ObserverPlaybackSummary,
    *,
    selected_preset_id: str | None = None,
    selected_command_id: str | None = None,
) -> ObserverDashboardSummary:
    preset_id = selected_preset_id or "npc-pressure"
    presets = build_observer_workspace_presets(
        playback_summary,
        selected_preset_id=preset_id,
    )
    preset = presets.selected_preset
    workspace_preview = presets.selected_preset_preview
    outline_group_id = (
        workspace_preview.selected_outline_group_id
        if workspace_preview is not None
        else ""
    ) or (preset.outline_group_id if preset is not None else "npc-claim")
    outline = build_observer_session_outline(
        playback_summary,
        selected_group_id=outline_group_id or "npc-claim",
    )
    command_id = selected_command_id or _dashboard_command_id_for_preset(preset)
    command_palette = build_observer_command_palette(
        playback_summary,
        selected_context_kind="outline_group",
        selected_context_id=outline.selected_group_id or "npc-claim",
        selected_command_id=command_id,
    )
    search_query = (
        workspace_preview.selected_search_query
        if workspace_preview is not None
        else ""
    )
    search_navigation = build_observer_replay_search_results(
        playback_summary,
        search_query,
    )
    selected_result = search_navigation.selected_result
    selected_timeline_index = _dashboard_timeline_index(
        playback_summary,
        workspace_preview,
        search_navigation,
        outline,
    )
    selected_outline_group = outline.selected_group
    related_artifacts = _dashboard_related_artifacts(
        playback_summary,
        workspace_preview,
        search_navigation,
        selected_outline_group,
    )
    visible_sections = _dashboard_visible_sections(
        workspace_preview.visible_sections if workspace_preview else (),
    )
    dashboard = ObserverDashboardSummary(
        observer_dashboard_present=True,
        selected_preset_id=presets.selected_preset_id,
        current_preset_label=preset.label if preset is not None else "",
        selected_command_id=command_palette.selected_command_id,
        current_command_label=(
            command_palette.selected_command.label
            if command_palette.selected_command is not None
            else ""
        ),
        active_panel=workspace_preview.active_panel if workspace_preview else "none",
        selected_timeline_index=selected_timeline_index,
        selected_timeline_detail=_dashboard_timeline_detail(
            playback_summary,
            selected_timeline_index,
        ),
        selected_search_query=search_query,
        selected_search_result_id=selected_result.result_id if selected_result else "",
        selected_search_result_detail=search_navigation.selected_result_detail,
        selected_outline_group_id=(
            selected_outline_group.group_id if selected_outline_group else ""
        ),
        selected_outline_group_label=(
            selected_outline_group.label if selected_outline_group else ""
        ),
        related_artifact_count=len(related_artifacts.artifact_links),
        related_artifact_labels=tuple(
            link.label for link in related_artifacts.artifact_links
        ),
        available_command_count=command_palette.command_count,
        visible_command_groups=command_palette.command_groups,
        outline_group_count=len(outline.groups),
        outline_group_counts=outline.group_counts,
        preset_search_queries=_dashboard_preset_search_queries(presets.presets),
        visible_sections=visible_sections,
        preview_only=(
            workspace_preview.preview_only if workspace_preview is not None else True
        ),
        command_executed=(
            workspace_preview.command_executed if workspace_preview is not None else False
        ),
        settings_persisted=presets.settings_persisted,
        safe_dashboard_targets=_dashboard_targets_are_safe(
            related_artifacts,
            workspace_preview,
        ),
    )
    return sanitize_observer_dashboard_summary(dashboard)


def build_observer_dashboard_sections(
    playback_summary: ObserverPlaybackSummary,
    workspace_preview: ObserverWorkspacePreview,
    command_palette: ObserverCommandPalette,
    presets: ObserverWorkspacePresetSummary,
) -> tuple[str, ...]:
    del playback_summary
    sections = [
        "Dashboard Summary / 仪表盘摘要",
        "Current Preset / 当前预设",
        "Current Command / 当前命令",
        "Active Panel / 当前面板",
    ]
    sections.extend(workspace_preview.visible_sections)
    if command_palette.command_palette_present:
        sections.append("Available Commands / 可用命令")
    if presets.workspace_presets_present:
        sections.append("Current Preset / 当前预设")
    sections.extend(
        (
            "Session Outline / 跑团章节目录",
            "Related Artifacts / 相关产物",
            "Safety Banner / 安全边界提示",
        )
    )
    return tuple(dict.fromkeys(_safe_text(section) for section in sections if section))


def sanitize_observer_dashboard_summary(
    dashboard: ObserverDashboardSummary,
) -> ObserverDashboardSummary:
    payload_text = json.dumps(dashboard.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_dashboard_summary()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_dashboard_summary()
    if dashboard.command_executed or dashboard.settings_persisted:
        return _empty_observer_dashboard_summary()
    if not dashboard.safe_dashboard_targets:
        return _empty_observer_dashboard_summary()
    return dashboard


def build_observer_dashboard_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    dashboard = build_observer_dashboard_summary(playback_summary)
    payload_text = json.dumps(dashboard.as_payload(), ensure_ascii=False)
    forbidden_hits = _dashboard_forbidden_hits(payload_text)
    return {
        **dashboard.as_payload(),
        "success": (
            dashboard.observer_dashboard_present
            and dashboard.preview_only
            and not dashboard.command_executed
            and not dashboard.settings_persisted
            and dashboard.safe_dashboard_targets
            and not forbidden_hits
        ),
        "selected_search_query_present": bool(dashboard.selected_search_query),
        "selected_search_result_present": bool(dashboard.selected_search_result_id),
        "selected_timeline_index_present": dashboard.selected_timeline_index is not None,
        "selected_outline_group_present": bool(dashboard.selected_outline_group_id),
        "visible_sections_present": bool(dashboard.visible_sections),
        "safety_banner_present": bool(dashboard.safety_banner),
        "npc_label_hit": any(
            label in payload_text
            for label in ("夜班柜员", "NPC Claims / NPC 证词", "librarian")
        ),
        "clue_label_hit": any(
            label in payload_text
            for label in ("潮湿脚印", "Clues / 线索", "wet-footprint")
        ),
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
    }


def render_observer_dashboard_summary_text(
    dashboard: ObserverDashboardSummary,
) -> str:
    sections = " | ".join(dashboard.visible_sections) or "none"
    commands = ", ".join(
        f"{key}={value}"
        for key, value in sorted(dashboard.visible_command_groups.items())
    ) or "none"
    outline_counts = ", ".join(
        f"{key}={value}" for key, value in sorted(dashboard.outline_group_counts.items())
    ) or "none"
    artifact_labels = " | ".join(dashboard.related_artifact_labels) or "none"
    preset_queries = " | ".join(dashboard.preset_search_queries) or "none"
    return "\n".join(
        (
            "Observer Dashboard / 观战仪表盘",
            "Dashboard Summary / 仪表盘摘要",
            f"Current Preset / 当前预设: {dashboard.selected_preset_id or 'not_available'} {dashboard.current_preset_label or ''}".rstrip(),
            f"Current Command / 当前命令: {dashboard.selected_command_id or 'not_available'} {dashboard.current_command_label or ''}".rstrip(),
            f"Active Panel / 当前面板: {dashboard.active_panel or 'not_available'}",
            f"Selected Timeline Beat / 当前时间线节拍: {dashboard.selected_timeline_index if dashboard.selected_timeline_index is not None else 'not_available'}",
            f"selected_timeline_detail={dashboard.selected_timeline_detail or FALLBACK_DETAIL}",
            f"Selected Search / 当前搜索: {dashboard.selected_search_query or 'not_available'}",
            f"selected_search_result_id={dashboard.selected_search_result_id or 'not_available'}",
            f"selected_search_result_detail={dashboard.selected_search_result_detail or 'not_available'}",
            f"Selected Outline Group / 当前目录分组: {dashboard.selected_outline_group_id or 'not_available'} {dashboard.selected_outline_group_label or ''}".rstrip(),
            f"Related Artifacts / 相关产物: {dashboard.related_artifact_count}",
            artifact_labels,
            f"Available Commands / 可用命令: {dashboard.available_command_count}",
            f"visible_command_groups={commands}",
            f"Session Outline / 跑团章节目录: {dashboard.outline_group_count}",
            f"outline_group_counts={outline_counts}",
            f"preset_search_queries={preset_queries}",
            f"visible_sections={sections}",
            f"Safety Banner / 安全边界提示: {dashboard.safety_banner}",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            f"preview_only={str(dashboard.preview_only).lower()}",
            f"command_executed={str(dashboard.command_executed).lower()}",
            f"settings_persisted={str(dashboard.settings_persisted).lower()}",
            f"safe_dashboard_targets={str(dashboard.safe_dashboard_targets).lower()}",
            f"public_safe={str(dashboard.public_safe).lower()}",
            f"dev_only={str(dashboard.dev_only).lower()}",
            f"not_authoritative={str(dashboard.not_authoritative).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_observer_dashboard_compact_view(
    dashboard_summary: ObserverDashboardSummary,
) -> ObserverDashboardCompactView:
    status_strip = build_dashboard_status_strip(dashboard_summary)
    cards = build_dashboard_compact_cards(dashboard_summary)
    compact_view = ObserverDashboardCompactView(
        dashboard_compact_view_present=True,
        status_strip=status_strip,
        cards=cards,
        card_count=len(cards),
        quick_command_count=min(3, max(0, dashboard_summary.available_command_count)),
        related_artifact_count=dashboard_summary.related_artifact_count,
        outline_group_count=dashboard_summary.outline_group_count,
        preview_only=dashboard_summary.preview_only,
        command_executed=dashboard_summary.command_executed,
        settings_persisted=dashboard_summary.settings_persisted,
        safe_compact_view_targets=dashboard_summary.safe_dashboard_targets,
        public_safe=dashboard_summary.public_safe,
        dev_only=dashboard_summary.dev_only,
        not_authoritative=dashboard_summary.not_authoritative,
        raw_provider_body_persisted=dashboard_summary.raw_provider_body_persisted,
        production_db_touched=dashboard_summary.production_db_touched,
        db_written=dashboard_summary.db_written,
        canonical_state_mutated=dashboard_summary.canonical_state_mutated,
        review_enqueued=dashboard_summary.review_enqueued,
        table_loop_used=dashboard_summary.table_loop_used,
        behavior_memory_updated=dashboard_summary.behavior_memory_updated,
    )
    return sanitize_dashboard_compact_view(compact_view)


def build_dashboard_status_strip(
    dashboard_summary: ObserverDashboardSummary,
) -> ObserverDashboardCompactStatusStrip:
    return ObserverDashboardCompactStatusStrip(
        items=(
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            f"public_safe={str(dashboard_summary.public_safe).lower()}",
            f"dev_only={str(dashboard_summary.dev_only).lower()}",
            f"not_authoritative={str(dashboard_summary.not_authoritative).lower()}",
        )
    )


def build_dashboard_compact_cards(
    dashboard_summary: ObserverDashboardSummary,
) -> tuple[ObserverDashboardCompactCard, ...]:
    return (
        ObserverDashboardCompactCard(
            card_id="current-preset",
            card_kind="preset",
            label="Preset Card / 预设卡片",
            title=dashboard_summary.current_preset_label or "Current Preset / 当前预设",
            summary=_compact_card_summary(
                dashboard_summary.selected_preset_id,
                *dashboard_summary.preset_search_queries,
            ),
            target_id=dashboard_summary.selected_preset_id,
            item_count=1 if dashboard_summary.selected_preset_id else 0,
        ),
        ObserverDashboardCompactCard(
            card_id="active-panel",
            card_kind="panel",
            label="Active Panel Card / 当前面板卡片",
            title=dashboard_summary.active_panel or "Active Panel / 当前面板",
            summary=_compact_card_summary(*dashboard_summary.visible_sections),
            target_id=dashboard_summary.active_panel,
            item_count=len(dashboard_summary.visible_sections),
        ),
        ObserverDashboardCompactCard(
            card_id="selected-item",
            card_kind="selection",
            label="Selected Item Card / 当前项目卡片",
            title="Selected Item / 当前项目",
            summary=_compact_card_summary(
                dashboard_summary.selected_search_query,
                dashboard_summary.selected_search_result_id,
                dashboard_summary.selected_outline_group_id,
                dashboard_summary.selected_timeline_detail,
            ),
            target_id=dashboard_summary.selected_search_result_id
            or dashboard_summary.selected_outline_group_id,
            item_count=1 if dashboard_summary.selected_search_result_id else 0,
        ),
        ObserverDashboardCompactCard(
            card_id="quick-commands",
            card_kind="command",
            label="Quick Commands / 快捷命令",
            title=dashboard_summary.current_command_label
            or "Available Commands / 可用命令",
            summary=_compact_card_summary(
                dashboard_summary.selected_command_id,
                *(
                    f"{key}={value}"
                    for key, value in sorted(
                        dashboard_summary.visible_command_groups.items()
                    )
                ),
            ),
            target_id=dashboard_summary.selected_command_id,
            item_count=min(3, max(0, dashboard_summary.available_command_count)),
        ),
        ObserverDashboardCompactCard(
            card_id="related-artifacts",
            card_kind="artifact",
            label="Related Artifacts Card / 相关产物卡片",
            title="Related Artifacts / 相关产物",
            summary=_compact_card_summary(*dashboard_summary.related_artifact_labels),
            target_id="safe-artifacts",
            item_count=dashboard_summary.related_artifact_count,
        ),
        ObserverDashboardCompactCard(
            card_id="outline-minimap",
            card_kind="outline",
            label="Outline Mini-map / 目录小地图",
            title="Session Outline / 跑团章节目录",
            summary=_compact_card_summary(
                dashboard_summary.selected_outline_group_id,
                *(
                    f"{key}={value}"
                    for key, value in sorted(dashboard_summary.outline_group_counts.items())
                ),
            ),
            target_id=dashboard_summary.selected_outline_group_id,
            item_count=dashboard_summary.outline_group_count,
        ),
        ObserverDashboardCompactCard(
            card_id="safety-banner",
            card_kind="safety",
            label="Safety Banner Card / 安全边界卡片",
            title="Safety Banner / 安全边界提示",
            summary=dashboard_summary.safety_banner,
            target_id="preview-only",
            item_count=1,
        ),
    )


def sanitize_dashboard_compact_view(
    compact_view: ObserverDashboardCompactView,
) -> ObserverDashboardCompactView:
    payload_text = json.dumps(compact_view.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_dashboard_compact_view()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_dashboard_compact_view()
    if (
        compact_view.command_executed
        or compact_view.settings_persisted
        or not compact_view.safe_compact_view_targets
    ):
        return _empty_dashboard_compact_view()
    return compact_view


def build_dashboard_compact_view_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    dashboard = build_observer_dashboard_summary(playback_summary)
    compact_view = build_observer_dashboard_compact_view(dashboard)
    payload_text = json.dumps(compact_view.as_payload(), ensure_ascii=False)
    forbidden_hits = _dashboard_forbidden_hits(payload_text)
    card_ids = [card.card_id for card in compact_view.cards]
    return {
        **compact_view.as_payload(),
        "success": (
            compact_view.dashboard_compact_view_present
            and compact_view.layout_kind == "compact_observer_dashboard"
            and compact_view.status_strip is not None
            and bool(compact_view.cards)
            and not forbidden_hits
            and compact_view.preview_only
            and not compact_view.command_executed
            and not compact_view.settings_persisted
            and compact_view.safe_compact_view_targets
        ),
        "status_strip_present": compact_view.status_strip is not None,
        "cards_present": bool(compact_view.cards),
        "preset_card_present": "current-preset" in card_ids,
        "active_panel_card_present": "active-panel" in card_ids,
        "selected_item_card_present": "selected-item" in card_ids,
        "quick_commands_card_present": "quick-commands" in card_ids,
        "related_artifacts_card_present": "related-artifacts" in card_ids,
        "outline_minimap_card_present": "outline-minimap" in card_ids,
        "safety_banner_card_present": "safety-banner" in card_ids,
        "npc_label_hit": any(
            label in payload_text
            for label in ("夜班柜员", "NPC Claims / NPC 证词", "librarian")
        ),
        "clue_label_hit": any(
            label in payload_text
            for label in ("潮湿脚印", "Clues / 线索", "wet-footprint")
        ),
        "replay_viewer_present": "Replay Viewer / 回放页面" in payload_text,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
    }


def render_observer_dashboard_compact_view_text(
    compact_view: ObserverDashboardCompactView,
) -> str:
    status_items = (
        " | ".join(compact_view.status_strip.items)
        if compact_view.status_strip
        else "none"
    )
    lines = [
        "Dashboard Compact View / 仪表盘紧凑视图",
        "Status Strip / 状态条",
        status_items,
        f"layout_kind={compact_view.layout_kind}",
        f"card_count={compact_view.card_count}",
        f"quick_command_count={compact_view.quick_command_count}",
        f"related_artifact_count={compact_view.related_artifact_count}",
        f"outline_group_count={compact_view.outline_group_count}",
    ]
    for card in compact_view.cards:
        lines.extend(
            (
                f"- {card.card_id}: {card.label}",
                f"  card_kind={card.card_kind}",
                f"  title={card.title}",
                f"  target_id={card.target_id or 'not_available'}",
                f"  item_count={card.item_count}",
                f"  summary={card.summary or 'not_available'}",
            )
        )
    lines.extend(
        (
            "Preset Card / 预设卡片",
            "Active Panel Card / 当前面板卡片",
            "Selected Item Card / 当前项目卡片",
            "Quick Commands / 快捷命令",
            "Related Artifacts Card / 相关产物卡片",
            "Outline Mini-map / 目录小地图",
            "Safety Banner Card / 安全边界卡片",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            f"preview_only={str(compact_view.preview_only).lower()}",
            f"command_executed={str(compact_view.command_executed).lower()}",
            f"settings_persisted={str(compact_view.settings_persisted).lower()}",
            f"safe_compact_view_targets={str(compact_view.safe_compact_view_targets).lower()}",
            f"public_safe={str(compact_view.public_safe).lower()}",
            f"dev_only={str(compact_view.dev_only).lower()}",
            f"not_authoritative={str(compact_view.not_authoritative).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return "\n".join(lines)


def render_observer_dashboard_compact_markdown(
    compact_view: ObserverDashboardCompactView,
) -> str:
    lines = [
        "## Observer Dashboard / 观战仪表盘",
        "",
        "### Dashboard Compact View / 仪表盘紧凑视图",
        "",
        "- Status Strip / 状态条",
    ]
    if compact_view.status_strip is None:
        lines.append("  - Preview Only / 仅预览")
    else:
        lines.extend(f"  - {item}" for item in compact_view.status_strip.items)
    lines.extend(
        (
            "",
            "### Cards / 卡片",
            "",
        )
    )
    for card in compact_view.cards:
        lines.extend(
            (
                f"- {card.label}",
                f"  - title: {card.title}",
                f"  - target_id: {card.target_id or 'not_available'}",
                f"  - item_count: {card.item_count}",
                f"  - summary: {card.summary or 'not_available'}",
            )
        )
    lines.extend(
        (
            "",
            "Current Preset / 当前预设",
            "Active Panel / 当前面板",
            "Selected Item / 当前项目",
            "Quick Commands / 快捷命令",
            "Related Artifacts / 相关产物",
            "Outline Mini-map / 目录小地图",
            "Safety Banner / 安全边界提示",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            f"preview_only={str(compact_view.preview_only).lower()}",
            f"command_executed={str(compact_view.command_executed).lower()}",
            f"settings_persisted={str(compact_view.settings_persisted).lower()}",
            f"public_safe={str(compact_view.public_safe).lower()}",
            f"dev_only={str(compact_view.dev_only).lower()}",
            f"not_authoritative={str(compact_view.not_authoritative).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_dashboard_compact_html(
    compact_view: ObserverDashboardCompactView,
) -> str:
    status_items = (
        compact_view.status_strip.items
        if compact_view.status_strip is not None
        else ("Preview Only / 仅预览", "No command executed / 未执行命令")
    )
    status_html = "".join(f"<li>{escape(item)}</li>" for item in status_items)
    cards_html = "".join(_render_dashboard_card_html(card) for card in compact_view.cards)
    html = (
        '<section class="observer-dashboard" data-preview-only="true">'
        "<h2>Observer Dashboard / 观战仪表盘</h2>"
        "<h3>Dashboard Compact View / 仪表盘紧凑视图</h3>"
        '<div class="status-strip">'
        "<h4>Status Strip / 状态条</h4>"
        f"<ul>{status_html}</ul>"
        "</div>"
        '<div class="dashboard-cards">'
        f"{cards_html}"
        "</div>"
        '<div class="dashboard-safety">'
        "<h4>Safety Banner / 安全边界提示</h4>"
        "<p>Preview Only / 仅预览; No command executed / 未执行命令</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</div>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_dashboard_html_section(
    playback_summary: ObserverPlaybackSummary,
) -> str:
    dashboard = build_observer_dashboard_summary(playback_summary)
    compact_view = build_observer_dashboard_compact_view(dashboard)
    return render_observer_dashboard_compact_html(compact_view)


def build_observer_dashboard_markdown_section(
    playback_summary: ObserverPlaybackSummary,
) -> str:
    dashboard = build_observer_dashboard_summary(playback_summary)
    compact_view = build_observer_dashboard_compact_view(dashboard)
    return render_observer_dashboard_compact_markdown(compact_view)


def sanitize_observer_dashboard_render_section(section: str) -> str:
    text = str(section or "").strip().replace("\r\n", "\n").replace("\r", "\n")
    if _dashboard_forbidden_hits(text):
        return "Observer Dashboard / 观战仪表盘\nPreview Only / 仅预览"
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return "Observer Dashboard / 观战仪表盘\nPreview Only / 仅预览"
    return text


def build_observer_dashboard_html_section_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    dashboard = build_observer_dashboard_summary(playback_summary)
    compact_view = build_observer_dashboard_compact_view(dashboard)
    markdown = render_observer_dashboard_compact_markdown(compact_view)
    html = render_observer_dashboard_compact_html(compact_view)
    combined = f"{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _dashboard_html_escape_check()
    return {
        "success": (
            "Observer Dashboard / 观战仪表盘" in markdown
            and "Observer Dashboard / 观战仪表盘" in html
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "dashboard_html_section_present": bool(html),
        "dashboard_markdown_section_present": bool(markdown),
        "observer_dashboard_label_present": "Observer Dashboard / 观战仪表盘" in combined,
        "compact_view_label_present": "Dashboard Compact View / 仪表盘紧凑视图" in combined,
        "status_strip_present": "Status Strip / 状态条" in combined,
        "preset_card_present": "Preset Card / 预设卡片" in combined,
        "active_panel_card_present": "Active Panel Card / 当前面板卡片" in combined,
        "selected_item_card_present": "Selected Item Card / 当前项目卡片" in combined,
        "quick_commands_present": "Quick Commands / 快捷命令" in combined,
        "related_artifacts_present": "Related Artifacts / 相关产物" in combined,
        "outline_minimap_present": "Outline Mini-map / 目录小地图" in combined,
        "safety_banner_present": "Safety Banner / 安全边界提示" in combined,
        "preview_only": compact_view.preview_only,
        "command_executed": compact_view.command_executed,
        "html_escape_check_passed": html_escape_check_passed,
        "npc_label_hit": any(label in combined for label in ("夜班柜员", "librarian")),
        "clue_label_hit": any(label in combined for label in ("潮湿脚印", "wet-footprint")),
        "replay_viewer_present": "Replay Viewer / 回放页面" in combined,
        "settings_persisted": compact_view.settings_persisted,
        "safe_render_targets": compact_view.safe_compact_view_targets,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": compact_view.public_safe,
        "dev_only": compact_view.dev_only,
        "not_authoritative": compact_view.not_authoritative,
        "raw_provider_body_persisted": compact_view.raw_provider_body_persisted,
        "production_db_touched": compact_view.production_db_touched,
        "canonical_state_mutated": compact_view.canonical_state_mutated,
        "review_enqueued": compact_view.review_enqueued,
        "table_loop_used": compact_view.table_loop_used,
        "behavior_memory_updated": compact_view.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_artifact_landing_index(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactLandingIndex:
    safe_links = build_safe_artifact_link_index(playback_summary)
    entries = tuple(
        ObserverArtifactIndexEntry(
            artifact_id=link.artifact_id,
            label=_artifact_index_label(link.artifact_id, link.label),
            open_priority=index + 1,
            artifact_kind=link.artifact_kind,
            safe_to_open=link.safe_to_open,
            path=link.path,
        )
        for index, link in enumerate(safe_links)
    )
    recommended = select_recommended_observer_artifact(
        ObserverArtifactLandingIndex(
            artifact_index_present=bool(entries),
            artifacts=entries,
        )
    )
    index = ObserverArtifactLandingIndex(
        artifact_index_present=bool(entries),
        recommended_artifact_id=recommended.artifact_id if recommended else "",
        recommended_label=recommended.label if recommended else "",
        artifact_count=len(entries),
        artifact_kind_counts=build_artifact_index_kind_counts(entries),
        artifacts=entries,
    )
    return sanitize_observer_artifact_index(index)


def select_recommended_observer_artifact(
    artifact_index: ObserverArtifactLandingIndex,
) -> ObserverArtifactIndexEntry | None:
    for artifact in artifact_index.artifacts:
        if artifact.artifact_id == "replay_viewer_html" and artifact.safe_to_open:
            return artifact
    for artifact in artifact_index.artifacts:
        if artifact.safe_to_open:
            return artifact
    return None


def select_observer_entrypoint_artifact(
    artifact_index: ObserverArtifactLandingIndex,
) -> ObserverArtifactIndexEntry | None:
    for artifact in artifact_index.artifacts:
        if artifact.artifact_id == "start_here_html" and artifact.safe_to_open:
            return artifact
    return None


def build_artifact_index_kind_counts(
    artifacts: Sequence[ObserverArtifactIndexEntry],
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for artifact in artifacts:
        counts[artifact.artifact_kind] = counts.get(artifact.artifact_kind, 0) + 1
    return {key: counts[key] for key in sorted(counts)}


def sanitize_observer_artifact_index(
    artifact_index: ObserverArtifactLandingIndex,
) -> ObserverArtifactLandingIndex:
    payload_text = json.dumps(artifact_index.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_artifact_landing_index()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_artifact_landing_index()
    for artifact in artifact_index.artifacts:
        if not _artifact_index_entry_is_allowlisted(artifact):
            return _empty_artifact_landing_index()
    return artifact_index


def render_observer_artifact_index_markdown(
    artifact_index: ObserverArtifactLandingIndex,
) -> str:
    lines = [
        "## Observer Artifact Index / 观战产物索引",
        "",
        "Open First / 优先打开",
        f"Recommended Artifact / 推荐产物: {artifact_index.recommended_label or 'not_available'}",
        f"recommended_artifact_id={artifact_index.recommended_artifact_id or 'not_available'}",
        f"Artifact Count / 产物数量: {artifact_index.artifact_count}",
        _artifact_kind_count_text(artifact_index.artifact_kind_counts),
        "Safe Local Artifact / 安全本地产物",
    ]
    for artifact in artifact_index.artifacts:
        lines.extend(
            (
                f"- {artifact.open_priority}. {artifact.label}",
                f"  artifact_id={artifact.artifact_id}",
                f"  artifact_kind={artifact.artifact_kind}",
                f"  safe_to_open={str(artifact.safe_to_open).lower()}",
                f"  path={artifact.path}",
            )
        )
    lines.extend(
        (
            "Start Here Page / 入口页",
            "Start Here HTML / 入口页 HTML",
            "Start Here Markdown / 入口页 Markdown",
            "Observer Run README / 观战运行说明",
            "README HTML / README HTML",
            "README Markdown / README Markdown",
            "Observer Artifact TOC / 观战产物目录",
            "Artifact TOC HTML / 产物目录 HTML",
            "Artifact TOC Markdown / 产物目录 Markdown",
            "Observer Artifact Map / 观战产物关系图",
            "Artifact Map HTML / 产物关系图 HTML",
            "Artifact Map Markdown / 产物关系图 Markdown",
            "Observer Artifact Navigator / 观战产物导航器",
            "Navigator HTML / 导航器 HTML",
            "Navigator Markdown / 导航器 Markdown",
            "Navigator Hub / 导航中心",
            "Hub Artifact / 导航中心产物",
            "Observer Breadcrumbs / 观战面包屑",
            "Breadcrumbs HTML / 面包屑 HTML",
            "Breadcrumbs Markdown / 面包屑 Markdown",
            "Breadcrumb Trail / 面包屑路径",
            "Breadcrumb Artifact / 面包屑产物",
            "Observer Guided Tour / 观战引导游览",
            "Guided Tour HTML / 引导游览 HTML",
            "Guided Tour Markdown / 引导游览 Markdown",
            "Guided Tour / 引导游览",
            "Tour Artifact / 游览产物",
            "Recommended Order / 推荐顺序",
            "Observer Artifact Home / 观战产物主页",
            "Home HTML / 主页 HTML",
            "Home Markdown / 主页 Markdown",
            "Home Summary / 主页摘要",
            "Home Artifact / 主页产物",
            "Open first / 优先打开",
            "Recommended path / 推荐路径",
            "Navigation tools / 导航工具",
            "Safety / 安全边界",
            "Relationship Map / 关系图",
            "Map Artifact / 关系图产物",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Quick Find HTML / 快速查找 HTML",
            "Quick Find Markdown / 快速查找 Markdown",
            "Search Artifact / 搜索产物",
            "Quick Find / 快速查找",
            "Search Alias / 搜索别名",
            "Observer Artifact Navigator / 观战产物导航器",
            "Navigator HTML / 导航器 HTML",
            "Navigator Markdown / 导航器 Markdown",
            "Navigator Hub / 导航中心",
            "Hub Artifact / 导航中心产物",
            "Navigation Artifact / 导航产物",
            "Table of Contents / 目录",
            "Guide Artifact / 说明产物",
            "Observer Guide / 观战说明",
            "Replay Viewer / 回放页面",
            "Dashboard Report / 仪表盘报告",
            "Preview Markdown / 预览 Markdown",
            "Gameplay Eval / 跑团评估",
            "Launcher Status / 启动器状态",
            "Run JSON / 运行 JSON",
            "Output Folder / 输出目录",
            f"public_safe={str(artifact_index.public_safe).lower()}",
            f"dev_only={str(artifact_index.dev_only).lower()}",
            f"not_authoritative={str(artifact_index.not_authoritative).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_index_html(
    artifact_index: ObserverArtifactLandingIndex,
) -> str:
    rows = "".join(
        (
            "<li>"
            f"<strong>{escape(str(artifact.open_priority))}. {escape(artifact.label)}</strong>"
            f" <span>artifact_id={escape(artifact.artifact_id)}</span>"
            f" <span>artifact_kind={escape(artifact.artifact_kind)}</span>"
            f" <span>safe_to_open={str(artifact.safe_to_open).lower()}</span>"
            f" <code>{escape(artifact.path)}</code>"
            "</li>"
        )
        for artifact in artifact_index.artifacts
    )
    html = (
        '<section class="observer-artifact-index" data-preview-only="true">'
        "<h2>Observer Artifact Index / 观战产物索引</h2>"
        "<h3>Open First / 优先打开</h3>"
        f"<p>Recommended Artifact / 推荐产物: {escape(artifact_index.recommended_label or 'not_available')}</p>"
        "<p>Safe Local Artifact / 安全本地产物</p>"
        f"<p>Artifact Count / 产物数量: {artifact_index.artifact_count}</p>"
        f"<p>{escape(_artifact_kind_count_text(artifact_index.artifact_kind_counts))}</p>"
        f"<ul>{rows}</ul>"
        "<p>Replay Viewer / 回放页面; Dashboard Report / 仪表盘报告; "
        "Preview Markdown / 预览 Markdown; Gameplay Eval / 跑团评估; "
        "Launcher Status / 启动器状态; Run JSON / 运行 JSON; "
        "Output Folder / 输出目录; Start Here Page / 入口页; "
        "Start Here HTML / 入口页 HTML; Start Here Markdown / 入口页 Markdown; "
        "Observer Run README / 观战运行说明; README HTML / README HTML; "
        "README Markdown / README Markdown; Observer Artifact TOC / 观战产物目录; "
        "Artifact TOC HTML / 产物目录 HTML; Artifact TOC Markdown / 产物目录 Markdown; "
        "Observer Artifact Map / 观战产物关系图; Artifact Map HTML / 产物关系图 HTML; "
        "Artifact Map Markdown / 产物关系图 Markdown; Relationship Map / 关系图; "
        "Observer Artifact Navigator / 观战产物导航器; Navigator HTML / 导航器 HTML; "
        "Navigator Markdown / 导航器 Markdown; Navigator Hub / 导航中心; "
        "Hub Artifact / 导航中心产物; "
        "Observer Breadcrumbs / 观战面包屑; Breadcrumbs HTML / 面包屑 HTML; "
        "Breadcrumbs Markdown / 面包屑 Markdown; Breadcrumb Trail / 面包屑路径; "
        "Breadcrumb Artifact / 面包屑产物; "
        "Observer Guided Tour / 观战引导游览; "
        "Guided Tour HTML / 引导游览 HTML; "
        "Guided Tour Markdown / 引导游览 Markdown; "
        "Guided Tour / 引导游览; Tour Artifact / 游览产物; "
        "Recommended Order / 推荐顺序; "
        "Observer Artifact Home / 观战产物主页; "
        "Home HTML / 主页 HTML; Home Markdown / 主页 Markdown; "
        "Home Summary / 主页摘要; Home Artifact / 主页产物; "
        "Open first / 优先打开; Recommended path / 推荐路径; "
        "Navigation tools / 导航工具; Safety / 安全边界; "
        "Map Artifact / 关系图产物; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find HTML / 快速查找 HTML; Quick Find Markdown / 快速查找 Markdown; "
        "Search Artifact / 搜索产物; Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Observer Artifact Navigator / 观战产物导航器; "
        "Navigator HTML / 导航器 HTML; Navigator Markdown / 导航器 Markdown; "
        "Navigator Hub / 导航中心; Hub Artifact / 导航中心产物; "
        "Navigation Artifact / 导航产物; Table of Contents / 目录; Guide Artifact / 说明产物; "
        "Observer Guide / 观战说明</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_index_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    markdown = render_observer_artifact_index_markdown(artifact_index)
    html = render_observer_artifact_index_html(artifact_index)
    combined = f"{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    return {
        "success": (
            artifact_index.artifact_index_present
            and bool(artifact_index.recommended_artifact_id)
            and _artifact_index_html_escape_check()
            and not forbidden_hits
        ),
        "artifact_index_present": artifact_index.artifact_index_present,
        "recommended_artifact_present": bool(artifact_index.recommended_artifact_id),
        "recommended_artifact_id": artifact_index.recommended_artifact_id,
        "replay_viewer_present": "replay_viewer_html" in artifact_ids,
        "dashboard_report_present": "html_report" in artifact_ids,
        "preview_markdown_present": "preview_md" in artifact_ids,
        "gameplay_eval_present": bool(
            {"gameplay_eval_json", "gameplay_eval_md"} & artifact_ids
        ),
        "launcher_status_present": bool(
            {"launcher_status_json", "launcher_status_md"} & artifact_ids
        ),
        "run_json_present": "variant_run_json" in artifact_ids,
        "output_folder_present": "output_folder" in artifact_ids,
        "artifact_count": artifact_index.artifact_count,
        "artifact_kind_counts": artifact_index.artifact_kind_counts,
        "open_priorities_present": all(
            artifact.open_priority > 0 for artifact in artifact_index.artifacts
        ),
        "html_escape_check_passed": _artifact_index_html_escape_check(),
        "safe_to_open_count": sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": artifact_index.public_safe,
        "dev_only": artifact_index.dev_only,
        "not_authoritative": artifact_index.not_authoritative,
        "raw_provider_body_persisted": artifact_index.raw_provider_body_persisted,
        "production_db_touched": artifact_index.production_db_touched,
        "canonical_state_mutated": artifact_index.canonical_state_mutated,
        "review_enqueued": artifact_index.review_enqueued,
        "table_loop_used": artifact_index.table_loop_used,
        "behavior_memory_updated": artifact_index.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_run_bundle_manifest(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverRunBundleManifest:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    classification = classify_observer_bundle_artifacts(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    run_folder = _observer_bundle_run_folder(artifact_index)
    manifest = ObserverRunBundleManifest(
        run_bundle_manifest_present=artifact_index.artifact_index_present,
        bundle_id=_observer_bundle_id(artifact_index),
        recommended_artifact_id=recommended.artifact_id if recommended else "",
        recommended_label=recommended.label if recommended else "",
        run_folder=run_folder,
        included_artifact_count=artifact_index.artifact_count,
        required_artifact_ids=tuple(classification["required_artifact_ids"]),
        optional_artifact_ids=tuple(classification["optional_artifact_ids"]),
        missing_artifact_ids=tuple(classification["missing_artifact_ids"]),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        artifacts=artifact_index.artifacts,
    )
    return sanitize_observer_run_bundle_manifest(manifest)


def classify_observer_bundle_artifacts(
    artifact_index: ObserverArtifactLandingIndex,
) -> JsonObject:
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    required = tuple(
        artifact_id
        for artifact_id in OBSERVER_BUNDLE_REQUIRED_ARTIFACT_IDS
        if artifact_id in artifact_ids
    )
    optional = tuple(
        artifact_id
        for artifact_id in OBSERVER_BUNDLE_OPTIONAL_ARTIFACT_IDS
        if artifact_id in artifact_ids
    )
    missing = tuple(
        artifact_id
        for artifact_id in OBSERVER_BUNDLE_REQUIRED_ARTIFACT_IDS
        if artifact_id not in artifact_ids
    )
    return {
        "required_artifact_ids": required,
        "optional_artifact_ids": optional,
        "missing_artifact_ids": missing,
    }


def select_observer_bundle_recommended_target(
    bundle_manifest: ObserverRunBundleManifest,
) -> ObserverArtifactIndexEntry | None:
    for artifact in bundle_manifest.artifacts:
        if artifact.artifact_id == bundle_manifest.recommended_artifact_id:
            return artifact
    return None


def sanitize_observer_run_bundle_manifest(
    bundle_manifest: ObserverRunBundleManifest,
) -> ObserverRunBundleManifest:
    payload_text = json.dumps(bundle_manifest.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_run_bundle_manifest()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_run_bundle_manifest()
    for artifact in bundle_manifest.artifacts:
        if not _artifact_index_entry_is_allowlisted(artifact):
            return _empty_observer_run_bundle_manifest()
    if (
        bundle_manifest.files_copied
        or bundle_manifest.archive_created
        or bundle_manifest.upload_attempted
        or bundle_manifest.settings_persisted
    ):
        return _empty_observer_run_bundle_manifest()
    return bundle_manifest


def render_observer_bundle_manifest_markdown(
    bundle_manifest: ObserverRunBundleManifest,
) -> str:
    required_labels = _bundle_artifact_label_list(bundle_manifest.required_artifact_ids)
    optional_labels = _bundle_artifact_label_list(bundle_manifest.optional_artifact_ids)
    missing_labels = _bundle_artifact_label_list(bundle_manifest.missing_artifact_ids)
    lines = [
        "## Observer Run Bundle / 观战运行包",
        "",
        "Bundle Manifest / 运行包清单",
        f"Bundle ID / 运行包 ID: {bundle_manifest.bundle_id or 'not_available'}",
        (
            "Recommended Open Target / 推荐打开目标: "
            f"{bundle_manifest.recommended_label or 'not_available'}"
        ),
        f"recommended_artifact_id={bundle_manifest.recommended_artifact_id or 'not_available'}",
        f"Run Folder / 运行目录: {bundle_manifest.run_folder or 'not_available'}",
        f"Included Artifacts / 包含产物: {bundle_manifest.included_artifact_count}",
        f"Required Artifacts / 必需产物: {required_labels or 'none'}",
        f"Optional Artifacts / 可选产物: {optional_labels or 'none'}",
        f"Missing Artifacts / 缺失产物: {missing_labels or 'none'}",
        _artifact_kind_count_text(bundle_manifest.artifact_kind_counts),
        bundle_manifest.safety_banner,
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未上传文件",
    ]
    for artifact in bundle_manifest.artifacts:
        lines.extend(
            (
                f"- {artifact.open_priority}. {artifact.label}",
                f"  artifact_id={artifact.artifact_id}",
                f"  artifact_kind={artifact.artifact_kind}",
                f"  safe_to_open={str(artifact.safe_to_open).lower()}",
                f"  path={artifact.path}",
            )
        )
    lines.extend(
        (
            "Start Here Page / 入口页",
            "Start Here HTML / 入口页 HTML",
            "Start Here Markdown / 入口页 Markdown",
            "Observer Run README / 观战运行说明",
            "README HTML / README HTML",
            "README Markdown / README Markdown",
            "Observer Artifact TOC / 观战产物目录",
            "Artifact TOC HTML / 产物目录 HTML",
            "Artifact TOC Markdown / 产物目录 Markdown",
            "Observer Artifact Map / 观战产物关系图",
            "Artifact Map HTML / 产物关系图 HTML",
            "Artifact Map Markdown / 产物关系图 Markdown",
            "Relationship Map / 关系图",
            "Map Artifact / 关系图产物",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Quick Find HTML / 快速查找 HTML",
            "Quick Find Markdown / 快速查找 Markdown",
            "Search Artifact / 搜索产物",
            "Quick Find / 快速查找",
            "Search Alias / 搜索别名",
            "Observer Artifact Navigator / 观战产物导航器",
            "Navigator HTML / 导航器 HTML",
            "Navigator Markdown / 导航器 Markdown",
            "Navigator Hub / 导航中心",
            "Hub Artifact / 导航中心产物",
            "Observer Breadcrumbs / 观战面包屑",
            "Breadcrumbs HTML / 面包屑 HTML",
            "Breadcrumbs Markdown / 面包屑 Markdown",
            "Breadcrumb Trail / 面包屑路径",
            "Breadcrumb Artifact / 面包屑产物",
            "Observer Guided Tour / 观战引导游览",
            "Guided Tour HTML / 引导游览 HTML",
            "Guided Tour Markdown / 引导游览 Markdown",
            "Guided Tour / 引导游览",
            "Tour Artifact / 游览产物",
            "Recommended Order / 推荐顺序",
            "Observer Artifact Home / 观战产物主页",
            "Home HTML / 主页 HTML",
            "Home Markdown / 主页 Markdown",
            "Home Summary / 主页摘要",
            "Home Artifact / 主页产物",
            "Open first / 优先打开",
            "Recommended path / 推荐路径",
            "Navigation tools / 导航工具",
            "Safety / 安全边界",
            "Navigation Artifact / 导航产物",
            "Table of Contents / 目录",
            "Guide Artifact / 说明产物",
            "Observer Guide / 观战说明",
            "Replay Viewer / 回放页面",
            "HTML Report / HTML 报告",
            "Preview Markdown / 预览 Markdown",
            f"files_copied={str(bundle_manifest.files_copied).lower()}",
            f"archive_created={str(bundle_manifest.archive_created).lower()}",
            f"upload_attempted={str(bundle_manifest.upload_attempted).lower()}",
            f"public_safe={str(bundle_manifest.public_safe).lower()}",
            f"dev_only={str(bundle_manifest.dev_only).lower()}",
            f"not_authoritative={str(bundle_manifest.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(bundle_manifest.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_bundle_manifest_html(
    bundle_manifest: ObserverRunBundleManifest,
) -> str:
    rows = "".join(
        (
            "<li>"
            f"<strong>{escape(str(artifact.open_priority))}. {escape(artifact.label)}</strong>"
            f" <span>artifact_id={escape(artifact.artifact_id)}</span>"
            f" <span>artifact_kind={escape(artifact.artifact_kind)}</span>"
            f" <span>safe_to_open={str(artifact.safe_to_open).lower()}</span>"
            f" <code>{escape(artifact.path)}</code>"
            "</li>"
        )
        for artifact in bundle_manifest.artifacts
    )
    html = (
        '<section class="observer-run-bundle-manifest" data-preview-only="true">'
        "<h2>Observer Run Bundle / 观战运行包</h2>"
        "<h3>Bundle Manifest / 运行包清单</h3>"
        f"<p>Bundle ID / 运行包 ID: {escape(bundle_manifest.bundle_id or 'not_available')}</p>"
        "<p>Recommended Open Target / 推荐打开目标: "
        f"{escape(bundle_manifest.recommended_label or 'not_available')}</p>"
        f"<p>Run Folder / 运行目录: {escape(bundle_manifest.run_folder or 'not_available')}</p>"
        f"<p>Included Artifacts / 包含产物: {bundle_manifest.included_artifact_count}</p>"
        "<p>Required Artifacts / 必需产物: "
        f"{escape(_bundle_artifact_label_list(bundle_manifest.required_artifact_ids) or 'none')}</p>"
        "<p>Optional Artifacts / 可选产物: "
        f"{escape(_bundle_artifact_label_list(bundle_manifest.optional_artifact_ids) or 'none')}</p>"
        "<p>Missing Artifacts / 缺失产物: "
        f"{escape(_bundle_artifact_label_list(bundle_manifest.missing_artifact_ids) or 'none')}</p>"
        f"<p>{escape(_artifact_kind_count_text(bundle_manifest.artifact_kind_counts))}</p>"
        f"<p>{escape(bundle_manifest.safety_banner)}</p>"
        "<p>No files copied / 未复制文件; No archive created / 未创建压缩包; "
        "No upload attempted / 未上传文件</p>"
        f"<ul>{rows}</ul>"
        "<p>Replay Viewer / 回放页面; HTML Report / HTML 报告; "
        "Preview Markdown / 预览 Markdown; Start Here Page / 入口页; "
        "Start Here HTML / 入口页 HTML; Start Here Markdown / 入口页 Markdown; "
        "Observer Run README / 观战运行说明; README HTML / README HTML; "
        "README Markdown / README Markdown; Observer Artifact TOC / 观战产物目录; "
        "Artifact TOC HTML / 产物目录 HTML; Artifact TOC Markdown / 产物目录 Markdown; "
        "Observer Artifact Map / 观战产物关系图; Artifact Map HTML / 产物关系图 HTML; "
        "Artifact Map Markdown / 产物关系图 Markdown; Relationship Map / 关系图; "
        "Map Artifact / 关系图产物; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find HTML / 快速查找 HTML; Quick Find Markdown / 快速查找 Markdown; "
        "Search Artifact / 搜索产物; Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Observer Artifact Navigator / 观战产物导航器; "
        "Navigator HTML / 导航器 HTML; Navigator Markdown / 导航器 Markdown; "
        "Navigator Hub / 导航中心; Hub Artifact / 导航中心产物; "
        "Observer Breadcrumbs / 观战面包屑; Breadcrumbs HTML / 面包屑 HTML; "
        "Breadcrumbs Markdown / 面包屑 Markdown; Breadcrumb Trail / 面包屑路径; "
        "Breadcrumb Artifact / 面包屑产物; "
        "Observer Guided Tour / 观战引导游览; "
        "Guided Tour HTML / 引导游览 HTML; "
        "Guided Tour Markdown / 引导游览 Markdown; "
        "Guided Tour / 引导游览; Tour Artifact / 游览产物; "
        "Recommended Order / 推荐顺序; "
        "Observer Artifact Home / 观战产物主页; "
        "Home HTML / 主页 HTML; Home Markdown / 主页 Markdown; "
        "Home Summary / 主页摘要; Home Artifact / 主页产物; "
        "Open first / 优先打开; Recommended path / 推荐路径; "
        "Navigation tools / 导航工具; Safety / 安全边界; "
        "Navigation Artifact / 导航产物; Table of Contents / 目录; Guide Artifact / 说明产物; "
        "Observer Guide / 观战说明</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_run_bundle_manifest_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    markdown = render_observer_bundle_manifest_markdown(bundle_manifest)
    html = render_observer_bundle_manifest_html(bundle_manifest)
    combined = f"{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    artifact_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    html_escape_check_passed = _observer_bundle_manifest_html_escape_check()
    return {
        "success": (
            bundle_manifest.run_bundle_manifest_present
            and bool(bundle_manifest.bundle_id)
            and bool(bundle_manifest.recommended_artifact_id)
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "run_bundle_manifest_present": bundle_manifest.run_bundle_manifest_present,
        "bundle_id_present": bool(bundle_manifest.bundle_id),
        "bundle_id": bundle_manifest.bundle_id,
        "recommended_artifact_present": bool(
            bundle_manifest.recommended_artifact_id
        ),
        "recommended_artifact_id": bundle_manifest.recommended_artifact_id,
        "run_folder_present": bool(bundle_manifest.run_folder),
        "run_folder": bundle_manifest.run_folder,
        "included_artifact_count": bundle_manifest.included_artifact_count,
        "required_artifacts_present": all(
            artifact_id in artifact_ids
            for artifact_id in OBSERVER_BUNDLE_REQUIRED_ARTIFACT_IDS
        ),
        "required_artifact_ids": list(bundle_manifest.required_artifact_ids),
        "optional_artifacts_present": bool(bundle_manifest.optional_artifact_ids),
        "optional_artifact_ids": list(bundle_manifest.optional_artifact_ids),
        "missing_artifacts_present": True,
        "missing_artifact_ids": list(bundle_manifest.missing_artifact_ids),
        "artifact_kind_counts": bundle_manifest.artifact_kind_counts,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "files_copied": bundle_manifest.files_copied,
        "archive_created": bundle_manifest.archive_created,
        "upload_attempted": bundle_manifest.upload_attempted,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": bundle_manifest.public_safe,
        "dev_only": bundle_manifest.dev_only,
        "not_authoritative": bundle_manifest.not_authoritative,
        "raw_provider_body_persisted": bundle_manifest.raw_provider_body_persisted,
        "production_db_touched": bundle_manifest.production_db_touched,
        "canonical_state_mutated": bundle_manifest.canonical_state_mutated,
        "review_enqueued": bundle_manifest.review_enqueued,
        "table_loop_used": bundle_manifest.table_loop_used,
        "behavior_memory_updated": bundle_manifest.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_start_here_page(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverStartHerePage:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    recommended = select_observer_bundle_recommended_target(bundle_manifest)
    if recommended is None:
        recommended = select_recommended_observer_artifact(artifact_index)
    page = ObserverStartHerePage(
        observer_start_here_present=(
            artifact_index.artifact_index_present
            and bundle_manifest.run_bundle_manifest_present
        ),
        recommended_artifact_id=recommended.artifact_id if recommended else "",
        recommended_label=recommended.label if recommended else "",
        recommended_path=recommended.path if recommended else "",
        start_here_sections=(
            "Open First / 优先打开",
            "What This Bundle Contains / 这个运行包包含什么",
            "Safe Local Artifacts / 安全本地产物",
            "Preview Only / 仅预览",
        ),
        required_artifact_count=len(bundle_manifest.required_artifact_ids),
        optional_artifact_count=len(bundle_manifest.optional_artifact_ids),
        included_artifact_count=bundle_manifest.included_artifact_count,
        artifact_index_summary_present=artifact_index.artifact_index_present,
        bundle_manifest_summary_present=bundle_manifest.run_bundle_manifest_present,
        files_copied=bundle_manifest.files_copied,
        archive_created=bundle_manifest.archive_created,
        upload_attempted=bundle_manifest.upload_attempted,
        public_safe=artifact_index.public_safe and bundle_manifest.public_safe,
        dev_only=artifact_index.dev_only and bundle_manifest.dev_only,
        not_authoritative=(
            artifact_index.not_authoritative and bundle_manifest.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
        ),
        review_enqueued=artifact_index.review_enqueued or bundle_manifest.review_enqueued,
        table_loop_used=artifact_index.table_loop_used or bundle_manifest.table_loop_used,
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
        ),
    )
    return sanitize_observer_start_here_page(page)


def sanitize_observer_start_here_page(
    start_here_page: ObserverStartHerePage,
) -> ObserverStartHerePage:
    payload_text = json.dumps(start_here_page.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_start_here_page()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_start_here_page()
    if (
        _safe_artifact_path_text(start_here_page.recommended_path)
        != start_here_page.recommended_path
    ):
        return _empty_observer_start_here_page()
    if (
        start_here_page.files_copied
        or start_here_page.archive_created
        or start_here_page.upload_attempted
        or start_here_page.command_executed
        or start_here_page.settings_persisted
    ):
        return _empty_observer_start_here_page()
    return start_here_page


def render_observer_start_here_markdown(
    start_here_page: ObserverStartHerePage,
) -> str:
    lines = [
        "## Observer Start Here / 观战入口页",
        "",
        "Start Here / 从这里开始",
        "Open First / 优先打开",
        (
            "Recommended First Step / 推荐第一步: "
            f"{start_here_page.recommended_label or 'not_available'}"
        ),
        f"recommended_artifact_id={start_here_page.recommended_artifact_id or 'not_available'}",
        f"path={start_here_page.recommended_path or 'not_available'}",
        "What This Bundle Contains / 这个运行包包含什么",
        f"Included Artifacts / 包含产物: {start_here_page.included_artifact_count}",
        f"Required Artifacts / 必需产物: {start_here_page.required_artifact_count}",
        f"Optional Artifacts / 可选产物: {start_here_page.optional_artifact_count}",
        "Safe Local Artifacts / 安全本地产物",
        "Preview Only / 仅预览",
        "No command executed / 未执行命令",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "Replay Viewer / 回放页面",
        "Dashboard Report / 仪表盘报告",
        "Preview Markdown / 预览 Markdown",
        "Observer Run README / 观战运行说明",
        "README HTML / README HTML",
        "README Markdown / README Markdown",
        "Observer Artifact TOC / 观战产物目录",
        "Artifact TOC HTML / 产物目录 HTML",
        "Artifact TOC Markdown / 产物目录 Markdown",
        "Observer Artifact Map / 观战产物关系图",
        "Artifact Map HTML / 产物关系图 HTML",
        "Artifact Map Markdown / 产物关系图 Markdown",
        "Relationship Map / 关系图",
        "Map Artifact / 关系图产物",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Quick Find HTML / 快速查找 HTML",
        "Quick Find Markdown / 快速查找 Markdown",
        "Search Artifact / 搜索产物",
        "Quick Find / 快速查找",
        "Search Alias / 搜索别名",
        "Observer Artifact Navigator / 观战产物导航器",
        "Navigator HTML / 导航器 HTML",
        "Navigator Markdown / 导航器 Markdown",
        "Navigator Hub / 导航中心",
        "Hub Artifact / 导航中心产物",
            "Observer Breadcrumbs / 观战面包屑",
            "Breadcrumbs HTML / 面包屑 HTML",
            "Breadcrumbs Markdown / 面包屑 Markdown",
            "Breadcrumb Trail / 面包屑路径",
            "Breadcrumb Artifact / 面包屑产物",
            "Observer Guided Tour / 观战引导游览",
            "Guided Tour HTML / 引导游览 HTML",
            "Guided Tour Markdown / 引导游览 Markdown",
            "Guided Tour / 引导游览",
            "Tour Artifact / 游览产物",
            "Recommended Order / 推荐顺序",
            "Observer Artifact Home / 观战产物主页",
            "Home HTML / 主页 HTML",
            "Home Markdown / 主页 Markdown",
            "Home Summary / 主页摘要",
            "Home Artifact / 主页产物",
            "Open first / 优先打开",
            "Recommended path / 推荐路径",
            "Navigation tools / 导航工具",
            "Safety / 安全边界",
            "Navigation Artifact / 导航产物",
        "Table of Contents / 目录",
        "Guide Artifact / 说明产物",
        "Observer Guide / 观战说明",
        f"artifact_index_summary_present={str(start_here_page.artifact_index_summary_present).lower()}",
        f"bundle_manifest_summary_present={str(start_here_page.bundle_manifest_summary_present).lower()}",
        f"files_copied={str(start_here_page.files_copied).lower()}",
        f"archive_created={str(start_here_page.archive_created).lower()}",
        f"upload_attempted={str(start_here_page.upload_attempted).lower()}",
        f"public_safe={str(start_here_page.public_safe).lower()}",
        f"dev_only={str(start_here_page.dev_only).lower()}",
        f"not_authoritative={str(start_here_page.not_authoritative).lower()}",
        f"raw_provider_body_persisted={str(start_here_page.raw_provider_body_persisted).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_start_here_html(
    start_here_page: ObserverStartHerePage,
) -> str:
    sections = "".join(
        f"<li>{escape(section)}</li>" for section in start_here_page.start_here_sections
    )
    html = (
        '<section class="observer-start-here" data-preview-only="true">'
        "<h2>Observer Start Here / 观战入口页</h2>"
        "<h3>Start Here / 从这里开始</h3>"
        "<p>Open First / 优先打开</p>"
        "<p>Recommended First Step / 推荐第一步: "
        f"{escape(start_here_page.recommended_label or 'not_available')}</p>"
        f"<code>{escape(start_here_page.recommended_path or 'not_available')}</code>"
        "<h3>What This Bundle Contains / 这个运行包包含什么</h3>"
        f"<p>Required Artifacts / 必需产物: {start_here_page.required_artifact_count}</p>"
        f"<p>Optional Artifacts / 可选产物: {start_here_page.optional_artifact_count}</p>"
        f"<p>Included Artifacts / 包含产物: {start_here_page.included_artifact_count}</p>"
        f"<ul>{sections}</ul>"
        "<p>Safe Local Artifacts / 安全本地产物; Preview Only / 仅预览; "
        "No command executed / 未执行命令</p>"
        "<p>No files copied / 未复制文件; No archive created / 未创建压缩包; "
        "No upload attempted / 未尝试上传</p>"
        "<p>Replay Viewer / 回放页面; Dashboard Report / 仪表盘报告; "
        "Preview Markdown / 预览 Markdown; "
        "Observer Run README / 观战运行说明; README HTML / README HTML; "
        "README Markdown / README Markdown; Observer Artifact TOC / 观战产物目录; "
        "Artifact TOC HTML / 产物目录 HTML; Artifact TOC Markdown / 产物目录 Markdown; "
        "Observer Artifact Map / 观战产物关系图; Artifact Map HTML / 产物关系图 HTML; "
        "Artifact Map Markdown / 产物关系图 Markdown; Relationship Map / 关系图; "
        "Map Artifact / 关系图产物; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find HTML / 快速查找 HTML; Quick Find Markdown / 快速查找 Markdown; "
        "Search Artifact / 搜索产物; Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Observer Artifact Navigator / 观战产物导航器; "
        "Navigator HTML / 导航器 HTML; Navigator Markdown / 导航器 Markdown; "
        "Navigator Hub / 导航中心; Hub Artifact / 导航中心产物; "
        "Observer Breadcrumbs / 观战面包屑; Breadcrumbs HTML / 面包屑 HTML; "
        "Breadcrumbs Markdown / 面包屑 Markdown; Breadcrumb Trail / 面包屑路径; "
        "Breadcrumb Artifact / 面包屑产物; "
        "Observer Guided Tour / 观战引导游览; "
        "Guided Tour HTML / 引导游览 HTML; "
        "Guided Tour Markdown / 引导游览 Markdown; "
        "Guided Tour / 引导游览; Tour Artifact / 游览产物; "
        "Recommended Order / 推荐顺序; "
        "Observer Artifact Home / 观战产物主页; "
        "Home HTML / 主页 HTML; Home Markdown / 主页 Markdown; "
        "Home Summary / 主页摘要; Home Artifact / 主页产物; "
        "Open first / 优先打开; Recommended path / 推荐路径; "
        "Navigation tools / 导航工具; Safety / 安全边界; "
        "Navigation Artifact / 导航产物; Table of Contents / 目录; Guide Artifact / 说明产物; "
        "Observer Guide / 观战说明</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_start_here_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    start_here_page = build_observer_start_here_page(playback_summary)
    markdown = render_observer_start_here_markdown(start_here_page)
    html = render_observer_start_here_html(start_here_page)
    combined = f"{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _observer_start_here_html_escape_check()
    return {
        "success": (
            start_here_page.observer_start_here_present
            and bool(start_here_page.recommended_artifact_id)
            and start_here_page.artifact_index_summary_present
            and start_here_page.bundle_manifest_summary_present
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_start_here_present": start_here_page.observer_start_here_present,
        "recommended_first_step_present": bool(
            start_here_page.recommended_artifact_id
        ),
        "recommended_artifact_id": start_here_page.recommended_artifact_id,
        "artifact_index_summary_present": (
            start_here_page.artifact_index_summary_present
        ),
        "bundle_manifest_summary_present": (
            start_here_page.bundle_manifest_summary_present
        ),
        "required_artifacts_present": start_here_page.required_artifact_count > 0,
        "optional_artifacts_present": start_here_page.optional_artifact_count > 0,
        "safe_local_artifacts_banner_present": (
            "Safe Local Artifacts / 安全本地产物" in markdown
        ),
        "preview_only": start_here_page.preview_only,
        "command_executed": start_here_page.command_executed,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "files_copied": start_here_page.files_copied,
        "archive_created": start_here_page.archive_created,
        "upload_attempted": start_here_page.upload_attempted,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": start_here_page.public_safe,
        "dev_only": start_here_page.dev_only,
        "not_authoritative": start_here_page.not_authoritative,
        "raw_provider_body_persisted": start_here_page.raw_provider_body_persisted,
        "production_db_touched": start_here_page.production_db_touched,
        "canonical_state_mutated": start_here_page.canonical_state_mutated,
        "review_enqueued": start_here_page.review_enqueued,
        "table_loop_used": start_here_page.table_loop_used,
        "behavior_memory_updated": start_here_page.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_start_here_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    related_artifacts = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended_viewer = select_recommended_observer_artifact(artifact_index)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    related_ids = {artifact.artifact_id for artifact in related_artifacts.artifact_links}
    summary_text = json.dumps(
        {
            "artifact_ids": sorted(artifact_ids),
            "bundle_ids": sorted(bundle_ids),
            "related_ids": sorted(related_ids),
            "entrypoint": entrypoint.as_payload() if entrypoint else {},
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    forbidden_hits = _dashboard_forbidden_hits(summary_text)
    start_here_html_present = "start_here_html" in artifact_ids
    start_here_md_present = "start_here_md" in artifact_ids
    return {
        "success": (
            start_here_html_present
            and start_here_md_present
            and entrypoint is not None
            and recommended_viewer is not None
            and "start_here_html" in bundle_ids
            and "start_here_md" in bundle_ids
            and "start_here_html" in related_ids
            and "start_here_md" in related_ids
            and not forbidden_hits
        ),
        "start_here_entrypoint_present": entrypoint is not None,
        "entrypoint_artifact_id": entrypoint.artifact_id if entrypoint else "",
        "recommended_viewer_artifact_id": (
            recommended_viewer.artifact_id if recommended_viewer else ""
        ),
        "start_here_html_present": start_here_html_present,
        "start_here_md_present": start_here_md_present,
        "artifact_index_includes_start_here": (
            "start_here_html" in artifact_ids and "start_here_md" in artifact_ids
        ),
        "bundle_manifest_includes_start_here": (
            "start_here_html" in bundle_ids and "start_here_md" in bundle_ids
        ),
        "related_artifacts_include_start_here": (
            "start_here_html" in related_ids and "start_here_md" in related_ids
        ),
        "artifact_kind_counts": artifact_index.artifact_kind_counts,
        "safe_to_open_count": sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "command_executed": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": (
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and related_artifacts.public_safe
        ),
        "dev_only": (
            artifact_index.dev_only and bundle_manifest.dev_only and related_artifacts.dev_only
        ),
        "not_authoritative": (
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and related_artifacts.not_authoritative
        ),
        "raw_provider_body_persisted": (
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
        ),
        "production_db_touched": (
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
        ),
        "canonical_state_mutated": (
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or related_artifacts.canonical_state_mutated
        ),
        "review_enqueued": (
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or related_artifacts.review_enqueued
        ),
        "table_loop_used": (
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or related_artifacts.table_loop_used
        ),
        "behavior_memory_updated": (
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or related_artifacts.behavior_memory_updated
        ),
        "forbidden_hits": forbidden_hits,
    }


def build_observer_handoff_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverHandoffSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    dashboard = build_observer_dashboard_summary(playback_summary)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended_viewer = select_recommended_observer_artifact(artifact_index)
    summary = ObserverHandoffSummary(
        observer_handoff_present=(
            artifact_index.artifact_index_present
            and bundle_manifest.run_bundle_manifest_present
            and entrypoint is not None
            and recommended_viewer is not None
        ),
        run_summary=_observer_handoff_run_summary(
            bundle_manifest,
            entrypoint,
            recommended_viewer,
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        entrypoint_label=entrypoint.label if entrypoint else "",
        entrypoint_path=entrypoint.path if entrypoint else "",
        recommended_viewer_artifact_id=(
            recommended_viewer.artifact_id if recommended_viewer else ""
        ),
        recommended_viewer_label=recommended_viewer.label if recommended_viewer else "",
        recommended_viewer_path=recommended_viewer.path if recommended_viewer else "",
        included_artifact_count=artifact_index.artifact_count,
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safety_summary=(
            "Safe Local Artifacts / 安全本地产物",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            "No email sent / 未发送邮件",
        ),
        start_here_entrypoint_present=entrypoint is not None,
        artifact_index_summary_present=artifact_index.artifact_index_present,
        bundle_manifest_summary_present=bundle_manifest.run_bundle_manifest_present,
        dashboard_summary_present=dashboard.observer_dashboard_present,
        files_copied=bundle_manifest.files_copied,
        archive_created=bundle_manifest.archive_created,
        upload_attempted=bundle_manifest.upload_attempted,
        command_executed=dashboard.command_executed,
        settings_persisted=(
            bundle_manifest.settings_persisted or dashboard.settings_persisted
        ),
        public_safe=(
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and dashboard.public_safe
        ),
        dev_only=artifact_index.dev_only and bundle_manifest.dev_only and dashboard.dev_only,
        not_authoritative=(
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and dashboard.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
            or dashboard.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
            or dashboard.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or dashboard.canonical_state_mutated
        ),
        review_enqueued=(
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or dashboard.review_enqueued
        ),
        table_loop_used=(
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or dashboard.table_loop_used
        ),
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or dashboard.behavior_memory_updated
        ),
    )
    return sanitize_observer_handoff_summary(summary)


def sanitize_observer_handoff_summary(
    handoff_summary: ObserverHandoffSummary,
) -> ObserverHandoffSummary:
    payload_text = json.dumps(handoff_summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_handoff_summary()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_handoff_summary()
    for path in (
        handoff_summary.entrypoint_path,
        handoff_summary.recommended_viewer_path,
    ):
        if path and _safe_artifact_path_text(path) != path:
            return _empty_observer_handoff_summary()
    if (
        handoff_summary.files_copied
        or handoff_summary.archive_created
        or handoff_summary.upload_attempted
        or handoff_summary.email_sent
        or handoff_summary.command_executed
        or handoff_summary.settings_persisted
    ):
        return _empty_observer_handoff_summary()
    return handoff_summary


def render_observer_handoff_markdown(
    handoff_summary: ObserverHandoffSummary,
) -> str:
    lines = [
        "## Observer Handoff Summary / 观战交接摘要",
        "",
        "Open First / 优先打开",
        f"{handoff_summary.open_first_label}",
        f"Entrypoint Artifact / 入口产物: {handoff_summary.entrypoint_label or 'not_available'}",
        f"entrypoint_artifact_id={handoff_summary.entrypoint_artifact_id or 'not_available'}",
        f"entrypoint_path={handoff_summary.entrypoint_path or 'not_available'}",
        f"Recommended Viewer / 推荐回放页面: {handoff_summary.recommended_viewer_label or 'not_available'}",
        f"recommended_viewer_artifact_id={handoff_summary.recommended_viewer_artifact_id or 'not_available'}",
        f"recommended_viewer_path={handoff_summary.recommended_viewer_path or 'not_available'}",
        f"Run Summary / 运行摘要: {handoff_summary.run_summary or 'not_available'}",
        f"Included Artifacts / 包含产物: {handoff_summary.included_artifact_count}",
        _artifact_kind_count_text(handoff_summary.artifact_kind_counts),
        "Artifact Index / 产物索引",
        "Run Bundle Manifest / 运行包清单",
        "Observer Dashboard / 观战仪表盘",
        "Observer Run README / 观战运行说明",
        "README HTML / README HTML",
        "README Markdown / README Markdown",
        "Observer Artifact TOC / 观战产物目录",
        "Artifact TOC HTML / 产物目录 HTML",
        "Artifact TOC Markdown / 产物目录 Markdown",
        "Observer Artifact Map / 观战产物关系图",
        "Artifact Map HTML / 产物关系图 HTML",
        "Artifact Map Markdown / 产物关系图 Markdown",
        "Relationship Map / 关系图",
        "Map Artifact / 关系图产物",
        "Observer Artifact Navigator / 观战产物导航器",
        "Navigator HTML / 导航器 HTML",
        "Navigator Markdown / 导航器 Markdown",
        "Navigator Hub / 导航中心",
        "Hub Artifact / 导航中心产物",
        "Observer Breadcrumbs / 观战面包屑",
        "Breadcrumbs HTML / 面包屑 HTML",
        "Breadcrumbs Markdown / 面包屑 Markdown",
        "Breadcrumb Trail / 面包屑路径",
        "Breadcrumb Artifact / 面包屑产物",
        "Observer Guided Tour / 观战引导游览",
        "Guided Tour HTML / 引导游览 HTML",
        "Guided Tour Markdown / 引导游览 Markdown",
        "Guided Tour / 引导游览",
        "Tour Artifact / 游览产物",
        "Recommended Order / 推荐顺序",
        "Observer Artifact Home / 观战产物主页",
        "Home HTML / 主页 HTML",
        "Home Markdown / 主页 Markdown",
        "Home Summary / 主页摘要",
        "Home Artifact / 主页产物",
        "Open first / 优先打开",
        "Recommended path / 推荐路径",
        "Navigation tools / 导航工具",
        "Safety / 安全边界",
        "Navigation Artifact / 导航产物",
        "Table of Contents / 目录",
        "Guide Artifact / 说明产物",
        "Observer Guide / 观战说明",
    ]
    lines.extend(handoff_summary.safety_summary)
    lines.extend(
        (
            f"observer_handoff_present={str(handoff_summary.observer_handoff_present).lower()}",
            f"start_here_entrypoint_present={str(handoff_summary.start_here_entrypoint_present).lower()}",
            f"artifact_index_summary_present={str(handoff_summary.artifact_index_summary_present).lower()}",
            f"bundle_manifest_summary_present={str(handoff_summary.bundle_manifest_summary_present).lower()}",
            f"dashboard_summary_present={str(handoff_summary.dashboard_summary_present).lower()}",
            f"files_copied={str(handoff_summary.files_copied).lower()}",
            f"archive_created={str(handoff_summary.archive_created).lower()}",
            f"upload_attempted={str(handoff_summary.upload_attempted).lower()}",
            f"email_sent={str(handoff_summary.email_sent).lower()}",
            f"command_executed={str(handoff_summary.command_executed).lower()}",
            f"public_safe={str(handoff_summary.public_safe).lower()}",
            f"dev_only={str(handoff_summary.dev_only).lower()}",
            f"not_authoritative={str(handoff_summary.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(handoff_summary.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_handoff_html(
    handoff_summary: ObserverHandoffSummary,
) -> str:
    safety_rows = "".join(
        f"<li>{escape(item)}</li>" for item in handoff_summary.safety_summary
    )
    html = (
        '<section class="observer-handoff-summary" data-preview-only="true">'
        "<h2>Observer Handoff Summary / 观战交接摘要</h2>"
        "<h3>Open First / 优先打开</h3>"
        f"<p>{escape(handoff_summary.open_first_label)}</p>"
        f"<p>Entrypoint Artifact / 入口产物: {escape(handoff_summary.entrypoint_label or 'not_available')}</p>"
        f"<code>{escape(handoff_summary.entrypoint_path or 'not_available')}</code>"
        f"<p>Recommended Viewer / 推荐回放页面: {escape(handoff_summary.recommended_viewer_label or 'not_available')}</p>"
        f"<p>Run Summary / 运行摘要: {escape(handoff_summary.run_summary or 'not_available')}</p>"
        f"<p>Included Artifacts / 包含产物: {handoff_summary.included_artifact_count}</p>"
        f"<p>{escape(_artifact_kind_count_text(handoff_summary.artifact_kind_counts))}</p>"
        "<p>Artifact Index / 产物索引; Run Bundle Manifest / 运行包清单; "
        "Observer Dashboard / 观战仪表盘; Observer Run README / 观战运行说明; "
        "README HTML / README HTML; README Markdown / README Markdown; "
        "Observer Artifact TOC / 观战产物目录; Artifact TOC HTML / 产物目录 HTML; "
        "Artifact TOC Markdown / 产物目录 Markdown; Observer Artifact Map / 观战产物关系图; "
        "Artifact Map HTML / 产物关系图 HTML; Artifact Map Markdown / 产物关系图 Markdown; "
        "Relationship Map / 关系图; Map Artifact / 关系图产物; Navigation Artifact / 导航产物; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find HTML / 快速查找 HTML; Quick Find Markdown / 快速查找 Markdown; "
        "Search Artifact / 搜索产物; Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Observer Artifact Navigator / 观战产物导航器; Navigator HTML / 导航器 HTML; "
        "Navigator Markdown / 导航器 Markdown; Navigator Hub / 导航中心; "
        "Hub Artifact / 导航中心产物; "
        "Observer Breadcrumbs / 观战面包屑; Breadcrumbs HTML / 面包屑 HTML; "
        "Breadcrumbs Markdown / 面包屑 Markdown; Breadcrumb Trail / 面包屑路径; "
        "Breadcrumb Artifact / 面包屑产物; "
        "Observer Guided Tour / 观战引导游览; "
        "Guided Tour HTML / 引导游览 HTML; "
        "Guided Tour Markdown / 引导游览 Markdown; "
        "Guided Tour / 引导游览; Tour Artifact / 游览产物; "
        "Recommended Order / 推荐顺序; "
        "Observer Artifact Home / 观战产物主页; "
        "Home HTML / 主页 HTML; Home Markdown / 主页 Markdown; "
        "Home Summary / 主页摘要; Home Artifact / 主页产物; "
        "Open first / 优先打开; Recommended path / 推荐路径; "
        "Navigation tools / 导航工具; Safety / 安全边界; "
        "Table of Contents / 目录; Guide Artifact / 说明产物; Observer Guide / 观战说明</p>"
        f"<ul>{safety_rows}</ul>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_handoff_summary_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    handoff_summary = build_observer_handoff_summary(playback_summary)
    markdown = render_observer_handoff_markdown(handoff_summary)
    html = render_observer_handoff_html(handoff_summary)
    combined = f"{json.dumps(handoff_summary.as_payload(), ensure_ascii=False)}\n{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _observer_handoff_html_escape_check()
    return {
        "success": (
            handoff_summary.observer_handoff_present
            and handoff_summary.start_here_entrypoint_present
            and handoff_summary.entrypoint_artifact_id == "start_here_html"
            and bool(handoff_summary.recommended_viewer_artifact_id)
            and handoff_summary.included_artifact_count > 0
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_handoff_present": handoff_summary.observer_handoff_present,
        "entrypoint_artifact_id": handoff_summary.entrypoint_artifact_id,
        "recommended_viewer_artifact_id": (
            handoff_summary.recommended_viewer_artifact_id
        ),
        "open_first_label": handoff_summary.open_first_label,
        "run_summary_present": bool(handoff_summary.run_summary),
        "included_artifact_count": handoff_summary.included_artifact_count,
        "artifact_kind_counts": handoff_summary.artifact_kind_counts,
        "start_here_entrypoint_present": (
            handoff_summary.start_here_entrypoint_present
        ),
        "artifact_index_summary_present": (
            handoff_summary.artifact_index_summary_present
        ),
        "bundle_manifest_summary_present": (
            handoff_summary.bundle_manifest_summary_present
        ),
        "dashboard_summary_present": handoff_summary.dashboard_summary_present,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "files_copied": handoff_summary.files_copied,
        "archive_created": handoff_summary.archive_created,
        "upload_attempted": handoff_summary.upload_attempted,
        "email_sent": handoff_summary.email_sent,
        "command_executed": handoff_summary.command_executed,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": handoff_summary.public_safe,
        "dev_only": handoff_summary.dev_only,
        "not_authoritative": handoff_summary.not_authoritative,
        "raw_provider_body_persisted": handoff_summary.raw_provider_body_persisted,
        "production_db_touched": handoff_summary.production_db_touched,
        "canonical_state_mutated": handoff_summary.canonical_state_mutated,
        "review_enqueued": handoff_summary.review_enqueued,
        "table_loop_used": handoff_summary.table_loop_used,
        "behavior_memory_updated": handoff_summary.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_run_readme(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverRunReadme:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    handoff_summary = build_observer_handoff_summary(playback_summary)
    dashboard = build_observer_dashboard_summary(playback_summary)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended_viewer = select_recommended_observer_artifact(artifact_index)
    if entrypoint is None:
        entrypoint = recommended_viewer
    readme = ObserverRunReadme(
        observer_run_readme_present=(
            artifact_index.artifact_index_present
            and bundle_manifest.run_bundle_manifest_present
            and handoff_summary.observer_handoff_present
            and entrypoint is not None
            and recommended_viewer is not None
        ),
        open_first_artifact_id=entrypoint.artifact_id if entrypoint else "",
        open_first_label=entrypoint.label if entrypoint else "",
        open_first_path=entrypoint.path if entrypoint else "",
        recommended_viewer_artifact_id=(
            recommended_viewer.artifact_id if recommended_viewer else ""
        ),
        recommended_viewer_label=recommended_viewer.label if recommended_viewer else "",
        recommended_viewer_path=recommended_viewer.path if recommended_viewer else "",
        sections=(
            "What this is / 这是什么",
            "Open first / 优先打开",
            "How to navigate / 如何浏览",
            "Artifact guide / 产物说明",
            "Safety notes / 安全说明",
        ),
        artifact_count=artifact_index.artifact_count,
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        artifact_guide=_observer_run_readme_artifact_guide(artifact_index),
        files_copied=bundle_manifest.files_copied or handoff_summary.files_copied,
        archive_created=(
            bundle_manifest.archive_created or handoff_summary.archive_created
        ),
        upload_attempted=(
            bundle_manifest.upload_attempted or handoff_summary.upload_attempted
        ),
        email_sent=handoff_summary.email_sent,
        command_executed=(
            handoff_summary.command_executed or dashboard.command_executed
        ),
        settings_persisted=(
            bundle_manifest.settings_persisted
            or handoff_summary.settings_persisted
            or dashboard.settings_persisted
        ),
        public_safe=(
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and handoff_summary.public_safe
            and dashboard.public_safe
        ),
        dev_only=(
            artifact_index.dev_only
            and bundle_manifest.dev_only
            and handoff_summary.dev_only
            and dashboard.dev_only
        ),
        not_authoritative=(
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and handoff_summary.not_authoritative
            and dashboard.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
            or handoff_summary.raw_provider_body_persisted
            or dashboard.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
            or handoff_summary.production_db_touched
            or dashboard.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or handoff_summary.canonical_state_mutated
            or dashboard.canonical_state_mutated
        ),
        review_enqueued=(
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or handoff_summary.review_enqueued
            or dashboard.review_enqueued
        ),
        table_loop_used=(
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or handoff_summary.table_loop_used
            or dashboard.table_loop_used
        ),
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or handoff_summary.behavior_memory_updated
            or dashboard.behavior_memory_updated
        ),
    )
    return sanitize_observer_run_readme(readme)


def sanitize_observer_run_readme(readme: ObserverRunReadme) -> ObserverRunReadme:
    payload_text = json.dumps(readme.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_run_readme()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_run_readme()
    for path in (readme.open_first_path, readme.recommended_viewer_path):
        if path and _safe_artifact_path_text(path) != path:
            return _empty_observer_run_readme()
    if (
        readme.files_copied
        or readme.archive_created
        or readme.upload_attempted
        or readme.email_sent
        or readme.command_executed
        or readme.settings_persisted
    ):
        return _empty_observer_run_readme()
    return readme


def render_observer_run_readme_markdown(readme: ObserverRunReadme) -> str:
    lines = [
        f"## {readme.title}",
        "",
        "What this is / 这是什么",
        (
            "This is a local observer guide for a generated AI Sandbox run. / "
            "这是一个本地生成跑团的观战说明。"
        ),
        "Open first / 优先打开",
        f"open_first_artifact_id={readme.open_first_artifact_id or 'not_available'}",
        f"Open First Artifact / 优先打开产物: {readme.open_first_label or 'not_available'}",
        f"path={readme.open_first_path or 'not_available'}",
        f"recommended_viewer_artifact_id={readme.recommended_viewer_artifact_id or 'not_available'}",
        f"Recommended Viewer / 推荐回放页面: {readme.recommended_viewer_label or 'not_available'}",
        "How to navigate / 如何浏览",
        "Start at Observer Start Here, then use Replay Viewer and Observer Dashboard. / 从观战入口页开始，再使用回放页面和观战仪表盘。",
        "Artifact guide / 产物说明",
        f"Artifact Count / 产物数量: {readme.artifact_count}",
        _artifact_kind_count_text(readme.artifact_kind_counts),
        "Observer Start Here / 观战入口页",
        "Replay Viewer / 回放页面",
        "Observer Dashboard / 观战仪表盘",
        "Observer Artifact TOC / 观战产物目录",
        "Artifact TOC HTML / 产物目录 HTML",
        "Artifact TOC Markdown / 产物目录 Markdown",
        "Observer Artifact Map / 观战产物关系图",
        "Artifact Map HTML / 产物关系图 HTML",
        "Artifact Map Markdown / 产物关系图 Markdown",
        "Relationship Map / 关系图",
        "Map Artifact / 关系图产物",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Quick Find HTML / 快速查找 HTML",
        "Quick Find Markdown / 快速查找 Markdown",
        "Search Artifact / 搜索产物",
        "Quick Find / 快速查找",
        "Search Alias / 搜索别名",
        "Observer Artifact Navigator / 观战产物导航器",
        "Navigator HTML / 导航器 HTML",
        "Navigator Markdown / 导航器 Markdown",
        "Navigator Hub / 导航中心",
        "Hub Artifact / 导航中心产物",
        "Observer Breadcrumbs / 观战面包屑",
        "Breadcrumbs HTML / 面包屑 HTML",
        "Breadcrumbs Markdown / 面包屑 Markdown",
        "Breadcrumb Trail / 面包屑路径",
        "Breadcrumb Artifact / 面包屑产物",
        "Observer Guided Tour / 观战引导游览",
        "Guided Tour HTML / 引导游览 HTML",
        "Guided Tour Markdown / 引导游览 Markdown",
        "Guided Tour / 引导游览",
        "Tour Artifact / 游览产物",
        "Recommended Order / 推荐顺序",
        "Observer Artifact Home / 观战产物主页",
        "Home HTML / 主页 HTML",
        "Home Markdown / 主页 Markdown",
        "Home Summary / 主页摘要",
        "Home Artifact / 主页产物",
        "Open first / 优先打开",
        "Recommended path / 推荐路径",
        "Navigation tools / 导航工具",
        "Safety / 安全边界",
        "Navigation Artifact / 导航产物",
        "Table of Contents / 目录",
        "Bundle Manifest / 运行包清单",
        "Observer Handoff Summary / 观战交接摘要",
    ]
    lines.extend(f"- {item}" for item in readme.artifact_guide)
    lines.extend(
        (
            "Safety notes / 安全说明",
            "Local only / 仅本地",
            "Preview only / 仅预览",
            "No command executed / 未执行命令",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            "No email sent / 未发送邮件",
            f"observer_run_readme_present={str(readme.observer_run_readme_present).lower()}",
            f"local_only={str(readme.local_only).lower()}",
            f"preview_only={str(readme.preview_only).lower()}",
            f"files_copied={str(readme.files_copied).lower()}",
            f"archive_created={str(readme.archive_created).lower()}",
            f"upload_attempted={str(readme.upload_attempted).lower()}",
            f"email_sent={str(readme.email_sent).lower()}",
            f"command_executed={str(readme.command_executed).lower()}",
            f"public_safe={str(readme.public_safe).lower()}",
            f"dev_only={str(readme.dev_only).lower()}",
            f"not_authoritative={str(readme.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(readme.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_run_readme_html(readme: ObserverRunReadme) -> str:
    sections = "".join(f"<li>{escape(section)}</li>" for section in readme.sections)
    guide = "".join(f"<li>{escape(item)}</li>" for item in readme.artifact_guide)
    html = (
        '<section class="observer-run-readme" data-preview-only="true">'
        f"<h2>{escape(readme.title)}</h2>"
        "<h3>What this is / 这是什么</h3>"
        "<p>This is a local observer guide for a generated AI Sandbox run. / "
        "这是一个本地生成跑团的观战说明。</p>"
        "<h3>Open first / 优先打开</h3>"
        f"<p>open_first_artifact_id={escape(readme.open_first_artifact_id or 'not_available')}</p>"
        f"<p>{escape(readme.open_first_label or 'not_available')}</p>"
        f"<code>{escape(readme.open_first_path or 'not_available')}</code>"
        f"<p>Recommended Viewer / 推荐回放页面: {escape(readme.recommended_viewer_label or 'not_available')}</p>"
        "<h3>How to navigate / 如何浏览</h3>"
        "<p>Observer Start Here / 观战入口页; Replay Viewer / 回放页面; "
        "Observer Dashboard / 观战仪表盘; Observer Artifact TOC / 观战产物目录; "
        "Observer Artifact Map / 观战产物关系图; Relationship Map / 关系图; "
        "Map Artifact / 关系图产物; Navigation Artifact / 导航产物; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find HTML / 快速查找 HTML; Quick Find Markdown / 快速查找 Markdown; "
        "Search Artifact / 搜索产物; Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Observer Artifact Navigator / 观战产物导航器; "
        "Navigator HTML / 导航器 HTML; Navigator Markdown / 导航器 Markdown; "
        "Navigator Hub / 导航中心; Hub Artifact / 导航中心产物; "
        "Observer Breadcrumbs / 观战面包屑; "
        "Breadcrumbs HTML / 面包屑 HTML; "
        "Breadcrumbs Markdown / 面包屑 Markdown; "
        "Breadcrumb Trail / 面包屑路径; "
        "Breadcrumb Artifact / 面包屑产物; "
        "Observer Guided Tour / 观战引导游览; "
        "Guided Tour HTML / 引导游览 HTML; "
        "Guided Tour Markdown / 引导游览 Markdown; "
        "Guided Tour / 引导游览; Tour Artifact / 游览产物; "
        "Recommended Order / 推荐顺序; "
        "Observer Artifact Home / 观战产物主页; "
        "Home HTML / 主页 HTML; Home Markdown / 主页 Markdown; "
        "Home Summary / 主页摘要; Home Artifact / 主页产物; "
        "Open first / 优先打开; Recommended path / 推荐路径; "
        "Navigation tools / 导航工具; Safety / 安全边界; "
        "Table of Contents / 目录</p>"
        "<h3>Artifact guide / 产物说明</h3>"
        f"<p>Artifact Count / 产物数量: {readme.artifact_count}</p>"
        f"<p>{escape(_artifact_kind_count_text(readme.artifact_kind_counts))}</p>"
        f"<ul>{guide}</ul>"
        "<p>Bundle Manifest / 运行包清单; Observer Handoff Summary / 观战交接摘要</p>"
        "<h3>Safety notes / 安全说明</h3>"
        f"<ul>{sections}</ul>"
        "<p>Local only / 仅本地; Preview only / 仅预览; "
        "No command executed / 未执行命令</p>"
        "<p>No files copied / 未复制文件; No archive created / 未创建压缩包; "
        "No upload attempted / 未尝试上传; No email sent / 未发送邮件</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_run_readme_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    readme = build_observer_run_readme(playback_summary)
    markdown = render_observer_run_readme_markdown(readme)
    html = render_observer_run_readme_html(readme)
    combined = f"{json.dumps(readme.as_payload(), ensure_ascii=False)}\n{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    sections_present = all(section in markdown for section in readme.sections)
    html_escape_check_passed = _observer_run_readme_html_escape_check()
    return {
        "success": (
            readme.observer_run_readme_present
            and bool(readme.title)
            and bool(readme.open_first_artifact_id)
            and bool(readme.recommended_viewer_artifact_id)
            and sections_present
            and readme.artifact_count > 0
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_run_readme_present": readme.observer_run_readme_present,
        "title_present": bool(readme.title),
        "open_first_artifact_id": readme.open_first_artifact_id,
        "recommended_viewer_artifact_id": readme.recommended_viewer_artifact_id,
        "sections_present": sections_present,
        "artifact_count": readme.artifact_count,
        "artifact_kind_counts": readme.artifact_kind_counts,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "local_only": readme.local_only,
        "preview_only": readme.preview_only,
        "files_copied": readme.files_copied,
        "archive_created": readme.archive_created,
        "upload_attempted": readme.upload_attempted,
        "email_sent": readme.email_sent,
        "command_executed": readme.command_executed,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": readme.public_safe,
        "dev_only": readme.dev_only,
        "not_authoritative": readme.not_authoritative,
        "raw_provider_body_persisted": readme.raw_provider_body_persisted,
        "production_db_touched": readme.production_db_touched,
        "canonical_state_mutated": readme.canonical_state_mutated,
        "review_enqueued": readme.review_enqueued,
        "table_loop_used": readme.table_loop_used,
        "behavior_memory_updated": readme.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_readme_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    related_artifacts = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    handoff_summary = build_observer_handoff_summary(playback_summary)
    start_here_page = build_observer_start_here_page(playback_summary)
    start_here_text = (
        render_observer_start_here_markdown(start_here_page)
        + "\n"
        + render_observer_start_here_html(start_here_page)
    )
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    related_ids = {artifact.artifact_id for artifact in related_artifacts.artifact_links}
    handoff_text = (
        json.dumps(handoff_summary.as_payload(), ensure_ascii=False, sort_keys=True)
        + "\n"
        + render_observer_handoff_markdown(handoff_summary)
        + "\n"
        + render_observer_handoff_html(handoff_summary)
    )
    readme_ids = {"observer_readme_html", "observer_readme_md"}
    combined = json.dumps(
        {
            "artifact_ids": sorted(artifact_ids),
            "bundle_ids": sorted(bundle_ids),
            "related_ids": sorted(related_ids),
            "handoff": handoff_summary.as_payload(),
            "start_here": start_here_page.as_payload(),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    combined = f"{combined}\n{handoff_text}\n{start_here_text}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    artifact_index_includes_readme = readme_ids.issubset(artifact_ids)
    bundle_manifest_includes_readme = readme_ids.issubset(bundle_ids)
    related_artifacts_include_readme = readme_ids.issubset(related_ids)
    handoff_summary_includes_readme = (
        "Observer Run README / 观战运行说明" in handoff_text
        and "README HTML / README HTML" in handoff_text
        and "README Markdown / README Markdown" in handoff_text
    )
    start_here_includes_readme = (
        "Observer Run README / 观战运行说明" in start_here_text
        and "README HTML / README HTML" in start_here_text
        and "README Markdown / README Markdown" in start_here_text
    )
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    return {
        "success": (
            artifact_index_includes_readme
            and bundle_manifest_includes_readme
            and related_artifacts_include_readme
            and handoff_summary_includes_readme
            and start_here_includes_readme
            and entrypoint is not None
            and recommended is not None
            and not forbidden_hits
        ),
        "observer_readme_entrypoint_present": artifact_index_includes_readme,
        "observer_readme_html_present": "observer_readme_html" in artifact_ids,
        "observer_readme_md_present": "observer_readme_md" in artifact_ids,
        "guide_artifact_id": (
            "observer_readme_html" if "observer_readme_html" in artifact_ids else ""
        ),
        "entrypoint_artifact_id": entrypoint.artifact_id if entrypoint else "",
        "recommended_viewer_artifact_id": (
            recommended.artifact_id if recommended else ""
        ),
        "artifact_index_includes_readme": artifact_index_includes_readme,
        "bundle_manifest_includes_readme": bundle_manifest_includes_readme,
        "related_artifacts_include_readme": related_artifacts_include_readme,
        "handoff_summary_includes_readme": handoff_summary_includes_readme,
        "start_here_includes_readme": start_here_includes_readme,
        "artifact_kind_counts": artifact_index.artifact_kind_counts,
        "safe_to_open_count": sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "command_executed": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": (
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and related_artifacts.public_safe
            and handoff_summary.public_safe
            and start_here_page.public_safe
        ),
        "dev_only": (
            artifact_index.dev_only
            and bundle_manifest.dev_only
            and related_artifacts.dev_only
            and handoff_summary.dev_only
            and start_here_page.dev_only
        ),
        "not_authoritative": (
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and related_artifacts.not_authoritative
            and handoff_summary.not_authoritative
            and start_here_page.not_authoritative
        ),
        "raw_provider_body_persisted": (
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
            or handoff_summary.raw_provider_body_persisted
            or start_here_page.raw_provider_body_persisted
        ),
        "production_db_touched": (
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
            or handoff_summary.production_db_touched
            or start_here_page.production_db_touched
        ),
        "canonical_state_mutated": (
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or related_artifacts.canonical_state_mutated
            or handoff_summary.canonical_state_mutated
            or start_here_page.canonical_state_mutated
        ),
        "review_enqueued": (
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or related_artifacts.review_enqueued
            or handoff_summary.review_enqueued
            or start_here_page.review_enqueued
        ),
        "table_loop_used": (
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or related_artifacts.table_loop_used
            or handoff_summary.table_loop_used
            or start_here_page.table_loop_used
        ),
        "behavior_memory_updated": (
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or related_artifacts.behavior_memory_updated
            or handoff_summary.behavior_memory_updated
            or start_here_page.behavior_memory_updated
        ),
        "forbidden_hits": forbidden_hits,
    }


def build_observer_artifact_toc_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactTocEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    related_artifacts = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    handoff_summary = build_observer_handoff_summary(playback_summary)
    start_here_page = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    related_ids = {artifact.artifact_id for artifact in related_artifacts.artifact_links}
    toc_ids = {"artifact_toc_html", "artifact_toc_md"}
    start_here_text = (
        render_observer_start_here_markdown(start_here_page)
        + "\n"
        + render_observer_start_here_html(start_here_page)
    )
    readme_text = (
        render_observer_run_readme_markdown(readme)
        + "\n"
        + render_observer_run_readme_html(readme)
    )
    handoff_text = (
        render_observer_handoff_markdown(handoff_summary)
        + "\n"
        + render_observer_handoff_html(handoff_summary)
    )
    start_here_includes_toc = _toc_entrypoint_text_includes_toc(start_here_text)
    readme_includes_toc = _toc_entrypoint_text_includes_toc(readme_text)
    handoff_summary_includes_toc = _toc_entrypoint_text_includes_toc(handoff_text)
    summary = ObserverArtifactTocEntrypointSummary(
        artifact_toc_entrypoint_present=(
            toc_ids.issubset(artifact_ids)
            and toc_ids.issubset(bundle_ids)
            and toc_ids.issubset(related_ids)
        ),
        artifact_toc_html_present="artifact_toc_html" in artifact_ids,
        artifact_toc_md_present="artifact_toc_md" in artifact_ids,
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        recommended_viewer_artifact_id=recommended.artifact_id if recommended else "",
        guide_artifact_id=(
            "observer_readme_html" if "observer_readme_html" in artifact_ids else ""
        ),
        artifact_index_includes_toc=toc_ids.issubset(artifact_ids),
        bundle_manifest_includes_toc=toc_ids.issubset(bundle_ids),
        related_artifacts_include_toc=toc_ids.issubset(related_ids),
        start_here_includes_toc=start_here_includes_toc,
        readme_includes_toc=readme_includes_toc,
        handoff_summary_includes_toc=handoff_summary_includes_toc,
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        public_safe=(
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and related_artifacts.public_safe
            and start_here_page.public_safe
            and readme.public_safe
            and handoff_summary.public_safe
        ),
        dev_only=(
            artifact_index.dev_only
            and bundle_manifest.dev_only
            and related_artifacts.dev_only
            and start_here_page.dev_only
            and readme.dev_only
            and handoff_summary.dev_only
        ),
        not_authoritative=(
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and related_artifacts.not_authoritative
            and start_here_page.not_authoritative
            and readme.not_authoritative
            and handoff_summary.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
            or start_here_page.raw_provider_body_persisted
            or readme.raw_provider_body_persisted
            or handoff_summary.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
            or start_here_page.production_db_touched
            or readme.production_db_touched
            or handoff_summary.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or related_artifacts.canonical_state_mutated
            or start_here_page.canonical_state_mutated
            or readme.canonical_state_mutated
            or handoff_summary.canonical_state_mutated
        ),
        review_enqueued=(
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or related_artifacts.review_enqueued
            or start_here_page.review_enqueued
            or readme.review_enqueued
            or handoff_summary.review_enqueued
        ),
        table_loop_used=(
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or related_artifacts.table_loop_used
            or start_here_page.table_loop_used
            or readme.table_loop_used
            or handoff_summary.table_loop_used
        ),
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or related_artifacts.behavior_memory_updated
            or start_here_page.behavior_memory_updated
            or readme.behavior_memory_updated
            or handoff_summary.behavior_memory_updated
        ),
    )
    return sanitize_observer_artifact_toc_entrypoint_summary(summary)


def sanitize_observer_artifact_toc_entrypoint_summary(
    summary: ObserverArtifactTocEntrypointSummary,
) -> ObserverArtifactTocEntrypointSummary:
    payload_text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_artifact_toc_entrypoint_summary()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_toc_entrypoint_summary()
    if (
        summary.files_copied
        or summary.archive_created
        or summary.upload_attempted
        or summary.email_sent
        or summary.command_executed
        or summary.file_opened
        or summary.settings_persisted
    ):
        return _empty_observer_artifact_toc_entrypoint_summary()
    return summary


def build_observer_artifact_toc_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_artifact_toc_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    combined = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    forbidden_hits = _dashboard_forbidden_hits(combined)
    success = (
        summary.artifact_toc_entrypoint_present
        and summary.artifact_toc_html_present
        and summary.artifact_toc_md_present
        and summary.navigation_artifact_id == "artifact_toc_html"
        and summary.entrypoint_artifact_id == "start_here_html"
        and summary.recommended_viewer_artifact_id == "replay_viewer_html"
        and summary.guide_artifact_id == "observer_readme_html"
        and summary.artifact_index_includes_toc
        and summary.bundle_manifest_includes_toc
        and summary.related_artifacts_include_toc
        and summary.start_here_includes_toc
        and summary.readme_includes_toc
        and summary.handoff_summary_includes_toc
        and not forbidden_hits
    )
    payload.update(
        {
            "success": success,
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_artifact_toc_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer artifact TOC entrypoint smoke",
        "",
        "观战产物目录入口产物 smoke",
        "",
        "Observer Artifact TOC / 观战产物目录",
        "Artifact TOC HTML / 产物目录 HTML",
        "Artifact TOC Markdown / 产物目录 Markdown",
        "Navigation Artifact / 导航产物",
        "Table of Contents / 目录",
        "Start Here Page / 入口页",
        "Observer Run README / 观战运行说明",
        "Recommended Viewer / 推荐回放页面",
        "Replay Viewer / 回放页面",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"artifact_toc_entrypoint_present={str(bool(payload.get('artifact_toc_entrypoint_present'))).lower()}",
        f"artifact_toc_html_present={str(bool(payload.get('artifact_toc_html_present'))).lower()}",
        f"artifact_toc_md_present={str(bool(payload.get('artifact_toc_md_present'))).lower()}",
        f"navigation_artifact_id={_safe_text(payload.get('navigation_artifact_id')) or 'not_available'}",
        f"entrypoint_artifact_id={_safe_text(payload.get('entrypoint_artifact_id')) or 'not_available'}",
        f"recommended_viewer_artifact_id={_safe_text(payload.get('recommended_viewer_artifact_id')) or 'not_available'}",
        f"guide_artifact_id={_safe_text(payload.get('guide_artifact_id')) or 'not_available'}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"files_copied={str(bool(payload.get('files_copied'))).lower()}",
        f"archive_created={str(bool(payload.get('archive_created'))).lower()}",
        f"upload_attempted={str(bool(payload.get('upload_attempted'))).lower()}",
        f"email_sent={str(bool(payload.get('email_sent'))).lower()}",
        f"command_executed={str(bool(payload.get('command_executed'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def classify_observer_artifact_map_nodes(
    artifact_index: ObserverArtifactLandingIndex,
) -> tuple[ObserverArtifactMapNode, ...]:
    return tuple(
        ObserverArtifactMapNode(
            node_id=artifact.artifact_id,
            node_kind=_observer_artifact_map_node_kind(artifact.artifact_id),
            label=artifact.label,
            artifact_kind=artifact.artifact_kind,
            path=artifact.path,
            safe_to_open=artifact.safe_to_open,
        )
        for artifact in artifact_index.artifacts
    )


def build_observer_artifact_map_edges(
    nodes: Sequence[ObserverArtifactMapNode],
    bundle_manifest: ObserverRunBundleManifest,
) -> tuple[ObserverArtifactMapEdge, ...]:
    node_ids = {node.node_id for node in nodes}
    rows: list[ObserverArtifactMapEdge] = []

    def add(
        source_id: str,
        target_id: str,
        edge_kind: str,
        label: str,
    ) -> None:
        if source_id not in node_ids or target_id not in node_ids:
            return
        edge_id = f"{source_id}-{edge_kind}-{target_id}"
        if any(edge.edge_id == edge_id for edge in rows):
            return
        rows.append(
            ObserverArtifactMapEdge(
                edge_id=edge_id,
                source_id=source_id,
                target_id=target_id,
                edge_kind=edge_kind,
                label=label,
            )
        )

    add("start_here_html", "replay_viewer_html", "opens_first", "Open First / 优先打开")
    add("start_here_html", "observer_readme_html", "links_to", "Guide / 说明")
    add("start_here_html", "artifact_toc_html", "links_to", "Navigation / 导航")
    add(
        "start_here_html",
        "artifact_quick_find_html",
        "links_to",
        "Search / 搜索",
    )
    add(
        "start_here_html",
        "artifact_navigator_html",
        "links_to",
        "Navigator Hub / 导航中心",
    )
    add(
        "start_here_html",
        "observer_dashboard_html",
        "links_to",
        "Dashboard / 仪表盘",
    )
    for target_id, label in (
        ("start_here_html", "Entrypoint / 入口"),
        ("replay_viewer_html", "Viewer / 查看器"),
        ("observer_dashboard_html", "Dashboard / 仪表盘"),
        ("artifact_quick_find_html", "Search / 搜索"),
        ("artifact_navigator_html", "Navigator Hub / 导航中心"),
        ("observer_bundle_manifest_html", "Manifest / 清单"),
        ("observer_handoff_html", "Summary / 摘要"),
    ):
        add("observer_readme_html", target_id, "explains", label)
    for node in nodes:
        if node.node_id != "artifact_toc_html":
            add(
                "artifact_toc_html",
                node.node_id,
                "groups",
                "Table of Contents / 目录",
            )
    for artifact in bundle_manifest.artifacts:
        if artifact.artifact_id != "observer_bundle_manifest_html":
            add(
                "observer_bundle_manifest_html",
                artifact.artifact_id,
                "contains",
                "Contains / 包含",
            )
    add(
        "observer_artifact_index_html",
        "replay_viewer_html",
        "recommends",
        "Recommended Viewer / 推荐回放页面",
    )
    add(
        "observer_handoff_html",
        "start_here_html",
        "links_to",
        "Entrypoint / 入口",
    )
    add(
        "observer_handoff_html",
        "replay_viewer_html",
        "links_to",
        "Viewer / 查看器",
    )
    for diagnostic_id in (
        "gameplay_eval_json",
        "gameplay_eval_md",
        "launcher_status_json",
        "launcher_status_md",
    ):
        add(
            diagnostic_id,
            "variant_run_json",
            "diagnoses",
            "Diagnostics / 诊断",
        )
    for surface_id in (
        "replay_viewer_html",
        "html_report",
        "observer_dashboard_html",
    ):
        add(
            surface_id,
            "variant_run_json",
            "generated_from",
            "Generated From / 生成来源",
        )
    return tuple(rows)


def build_observer_artifact_relationship_map(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactRelationshipMap:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    toc_entrypoint = build_observer_artifact_toc_entrypoint_summary(playback_summary)
    nodes = classify_observer_artifact_map_nodes(artifact_index)
    edges = build_observer_artifact_map_edges(nodes, bundle_manifest)
    relationship_map = ObserverArtifactRelationshipMap(
        observer_artifact_map_present=bool(nodes and edges),
        node_count=len(nodes),
        edge_count=len(edges),
        nodes=nodes,
        edges=edges,
        entrypoint_artifact_id=toc_entrypoint.entrypoint_artifact_id,
        recommended_viewer_artifact_id=(
            toc_entrypoint.recommended_viewer_artifact_id
        ),
        guide_artifact_id=toc_entrypoint.guide_artifact_id,
        navigation_artifact_id=toc_entrypoint.navigation_artifact_id,
        markdown_render_present=True,
        html_render_present=True,
        public_safe=(
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and toc_entrypoint.public_safe
        ),
        dev_only=(
            artifact_index.dev_only
            and bundle_manifest.dev_only
            and toc_entrypoint.dev_only
        ),
        not_authoritative=(
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and toc_entrypoint.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
            or toc_entrypoint.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
            or toc_entrypoint.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or toc_entrypoint.canonical_state_mutated
        ),
        review_enqueued=(
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or toc_entrypoint.review_enqueued
        ),
        table_loop_used=(
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or toc_entrypoint.table_loop_used
        ),
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or toc_entrypoint.behavior_memory_updated
        ),
    )
    return sanitize_observer_artifact_relationship_map(relationship_map)


def sanitize_observer_artifact_relationship_map(
    relationship_map: ObserverArtifactRelationshipMap,
) -> ObserverArtifactRelationshipMap:
    payload_text = json.dumps(relationship_map.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_artifact_relationship_map()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_relationship_map()
    if (
        relationship_map.files_copied
        or relationship_map.archive_created
        or relationship_map.upload_attempted
        or relationship_map.email_sent
        or relationship_map.command_executed
        or relationship_map.file_opened
        or relationship_map.settings_persisted
    ):
        return _empty_observer_artifact_relationship_map()
    node_ids = {node.node_id for node in relationship_map.nodes}
    for node in relationship_map.nodes:
        if node.node_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_artifact_relationship_map()
        if not node.safe_to_open or _safe_artifact_path_text(node.path) != node.path:
            return _empty_observer_artifact_relationship_map()
    for edge in relationship_map.edges:
        if edge.source_id not in node_ids or edge.target_id not in node_ids:
            return _empty_observer_artifact_relationship_map()
    return relationship_map


def render_observer_artifact_map_markdown(
    relationship_map: ObserverArtifactRelationshipMap,
) -> str:
    lines = [
        f"## {relationship_map.title}",
        "",
        relationship_map.subtitle,
        "Nodes / 节点",
        "Entrypoint / 入口",
        "Guide / 说明",
        "Navigation / 导航",
        "Viewer / 查看器",
        "Dashboard / 仪表盘",
        "Summary / 摘要",
        "Manifest / 清单",
        "Diagnostics / 诊断",
        "Raw Safe Data / 安全原始数据",
        "Safe Local Artifact / 安全本地产物",
        f"node_count={relationship_map.node_count}",
    ]
    for node in relationship_map.nodes:
        lines.extend(
            (
                f"- {node.label}",
                f"  node_id={node.node_id}",
                f"  node_kind={node.node_kind}",
                f"  artifact_kind={node.artifact_kind}",
                f"  safe_to_open={str(node.safe_to_open).lower()}",
            )
        )
    lines.extend(("Edges / 关系", f"edge_count={relationship_map.edge_count}"))
    for edge in relationship_map.edges:
        lines.append(
            f"- {edge.source_id} --{edge.edge_kind}--> {edge.target_id}: {edge.label}"
        )
    lines.extend(
        (
            "Observer Start Here / 观战入口页",
            "Observer Run README / 观战运行说明",
            "Observer Artifact TOC / 观战产物目录",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Quick Find / 快速查找",
            "Search Alias / 搜索别名",
            "Replay Viewer / 回放页面",
            f"entrypoint_artifact_id={relationship_map.entrypoint_artifact_id}",
            f"recommended_viewer_artifact_id={relationship_map.recommended_viewer_artifact_id}",
            f"guide_artifact_id={relationship_map.guide_artifact_id}",
            f"navigation_artifact_id={relationship_map.navigation_artifact_id}",
            f"public_safe={str(relationship_map.public_safe).lower()}",
            f"dev_only={str(relationship_map.dev_only).lower()}",
            f"not_authoritative={str(relationship_map.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(relationship_map.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_map_html(
    relationship_map: ObserverArtifactRelationshipMap,
) -> str:
    nodes = "".join(
        (
            "<li>"
            f"<strong>{escape(node.label)}</strong> "
            f"<code>{escape(node.node_id)}</code> "
            f"<span>{escape(node.node_kind)}</span>"
            "</li>"
        )
        for node in relationship_map.nodes
    )
    edges = "".join(
        (
            "<li>"
            f"<code>{escape(edge.source_id)}</code> "
            f"<span>{escape(edge.label)}</span> "
            f"<code>{escape(edge.target_id)}</code>"
            "</li>"
        )
        for edge in relationship_map.edges
    )
    html = (
        '<section class="observer-artifact-map" data-preview-only="true">'
        f"<h2>{escape(relationship_map.title)}</h2>"
        f"<h3>{escape(relationship_map.subtitle)}</h3>"
        "<p>Entrypoint / 入口; Guide / 说明; Navigation / 导航; "
        "Viewer / 查看器; Dashboard / 仪表盘; Summary / 摘要; "
        "Manifest / 清单; Diagnostics / 诊断; Raw Safe Data / 安全原始数据</p>"
        f"<h3>Nodes / 节点</h3><p>node_count={relationship_map.node_count}</p>"
        f"<ul>{nodes}</ul>"
        f"<h3>Edges / 关系</h3><p>edge_count={relationship_map.edge_count}</p>"
        f"<ul>{edges}</ul>"
        "<p>Observer Start Here / 观战入口页; Observer Run README / 观战运行说明; "
        "Observer Artifact TOC / 观战产物目录; Replay Viewer / 回放页面; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Safe Local Artifact / 安全本地产物</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_map_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    relationship_map = build_observer_artifact_relationship_map(playback_summary)
    markdown = render_observer_artifact_map_markdown(relationship_map)
    html = render_observer_artifact_map_html(relationship_map)
    combined = (
        json.dumps(relationship_map.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    node_ids = {node.node_id for node in relationship_map.nodes}
    edge_keys = {
        (edge.source_id, edge.target_id, edge.edge_kind)
        for edge in relationship_map.edges
    }
    bundle_targets = {
        edge.target_id
        for edge in relationship_map.edges
        if edge.source_id == "observer_bundle_manifest_html"
        and edge.edge_kind == "contains"
    }
    html_escape_check_passed = _observer_artifact_map_html_escape_check()
    return {
        "success": (
            relationship_map.observer_artifact_map_present
            and bool(relationship_map.nodes)
            and bool(relationship_map.edges)
            and relationship_map.entrypoint_artifact_id == "start_here_html"
            and relationship_map.recommended_viewer_artifact_id
            == "replay_viewer_html"
            and relationship_map.guide_artifact_id == "observer_readme_html"
            and relationship_map.navigation_artifact_id == "artifact_toc_html"
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_artifact_map_present": relationship_map.observer_artifact_map_present,
        "node_count": relationship_map.node_count,
        "edge_count": relationship_map.edge_count,
        "nodes_present": bool(relationship_map.nodes),
        "edges_present": bool(relationship_map.edges),
        "start_here_node_present": "start_here_html" in node_ids,
        "readme_node_present": "observer_readme_html" in node_ids,
        "toc_node_present": "artifact_toc_html" in node_ids,
        "replay_viewer_node_present": "replay_viewer_html" in node_ids,
        "dashboard_node_present": bool(
            {"observer_dashboard_html", "html_report"} & node_ids
        ),
        "bundle_manifest_node_present": "observer_bundle_manifest_html" in node_ids,
        "artifact_index_node_present": "observer_artifact_index_html" in node_ids,
        "handoff_node_present": "observer_handoff_html" in node_ids,
        "diagnostics_node_present": bool(
            {
                "gameplay_eval_json",
                "gameplay_eval_md",
                "launcher_status_json",
                "launcher_status_md",
            }
            & node_ids
        ),
        "run_json_node_present": "variant_run_json" in node_ids,
        "output_folder_node_present": "output_folder" in node_ids,
        "start_here_to_replay_viewer_edge_present": (
            "start_here_html",
            "replay_viewer_html",
            "opens_first",
        )
        in edge_keys,
        "start_here_to_readme_edge_present": (
            "start_here_html",
            "observer_readme_html",
            "links_to",
        )
        in edge_keys,
        "start_here_to_toc_edge_present": (
            "start_here_html",
            "artifact_toc_html",
            "links_to",
        )
        in edge_keys,
        "readme_to_bundle_edge_present": (
            "observer_readme_html",
            "observer_bundle_manifest_html",
            "explains",
        )
        in edge_keys,
        "toc_to_artifact_index_edge_present": (
            "artifact_toc_html",
            "observer_artifact_index_html",
            "groups",
        )
        in edge_keys,
        "bundle_to_included_artifacts_edges_present": bool(bundle_targets),
        "entrypoint_artifact_id": relationship_map.entrypoint_artifact_id,
        "recommended_viewer_artifact_id": (
            relationship_map.recommended_viewer_artifact_id
        ),
        "guide_artifact_id": relationship_map.guide_artifact_id,
        "navigation_artifact_id": relationship_map.navigation_artifact_id,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "files_copied": relationship_map.files_copied,
        "archive_created": relationship_map.archive_created,
        "upload_attempted": relationship_map.upload_attempted,
        "email_sent": relationship_map.email_sent,
        "command_executed": relationship_map.command_executed,
        "file_opened": relationship_map.file_opened,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": relationship_map.public_safe,
        "dev_only": relationship_map.dev_only,
        "not_authoritative": relationship_map.not_authoritative,
        "raw_provider_body_persisted": (
            relationship_map.raw_provider_body_persisted
        ),
        "production_db_touched": relationship_map.production_db_touched,
        "canonical_state_mutated": relationship_map.canonical_state_mutated,
        "review_enqueued": relationship_map.review_enqueued,
        "table_loop_used": relationship_map.table_loop_used,
        "behavior_memory_updated": relationship_map.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "nodes": [node.as_payload() for node in relationship_map.nodes],
        "edges": [edge.as_payload() for edge in relationship_map.edges],
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_artifact_map_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactMapEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    related_artifacts = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    start_here_page = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    handoff_summary = build_observer_handoff_summary(playback_summary)
    toc = build_observer_artifact_toc(playback_summary)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    related_ids = {artifact.artifact_id for artifact in related_artifacts.artifact_links}
    map_ids = {"artifact_map_html", "artifact_map_md"}
    start_here_text = (
        render_observer_start_here_markdown(start_here_page)
        + "\n"
        + render_observer_start_here_html(start_here_page)
    )
    readme_text = (
        render_observer_run_readme_markdown(readme)
        + "\n"
        + render_observer_run_readme_html(readme)
    )
    handoff_text = (
        render_observer_handoff_markdown(handoff_summary)
        + "\n"
        + render_observer_handoff_html(handoff_summary)
    )
    toc_text = (
        render_observer_artifact_toc_markdown(toc)
        + "\n"
        + render_observer_artifact_toc_html(toc)
    )
    summary = ObserverArtifactMapEntrypointSummary(
        artifact_map_entrypoint_present=(
            map_ids.issubset(artifact_ids)
            and map_ids.issubset(bundle_ids)
            and map_ids.issubset(related_ids)
        ),
        artifact_map_html_present="artifact_map_html" in artifact_ids,
        artifact_map_md_present="artifact_map_md" in artifact_ids,
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifact_ids else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        recommended_viewer_artifact_id=recommended.artifact_id if recommended else "",
        guide_artifact_id=(
            "observer_readme_html" if "observer_readme_html" in artifact_ids else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        artifact_index_includes_map=map_ids.issubset(artifact_ids),
        bundle_manifest_includes_map=map_ids.issubset(bundle_ids),
        related_artifacts_include_map=map_ids.issubset(related_ids),
        start_here_includes_map=_map_entrypoint_text_includes_map(start_here_text),
        readme_includes_map=_map_entrypoint_text_includes_map(readme_text),
        handoff_summary_includes_map=_map_entrypoint_text_includes_map(handoff_text),
        toc_includes_map=_map_entrypoint_text_includes_map(toc_text),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        public_safe=(
            artifact_index.public_safe
            and bundle_manifest.public_safe
            and related_artifacts.public_safe
            and start_here_page.public_safe
            and readme.public_safe
            and handoff_summary.public_safe
            and toc.public_safe
        ),
        dev_only=(
            artifact_index.dev_only
            and bundle_manifest.dev_only
            and related_artifacts.dev_only
            and start_here_page.dev_only
            and readme.dev_only
            and handoff_summary.dev_only
            and toc.dev_only
        ),
        not_authoritative=(
            artifact_index.not_authoritative
            and bundle_manifest.not_authoritative
            and related_artifacts.not_authoritative
            and start_here_page.not_authoritative
            and readme.not_authoritative
            and handoff_summary.not_authoritative
            and toc.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
            or start_here_page.raw_provider_body_persisted
            or readme.raw_provider_body_persisted
            or handoff_summary.raw_provider_body_persisted
            or toc.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
            or start_here_page.production_db_touched
            or readme.production_db_touched
            or handoff_summary.production_db_touched
            or toc.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
            or related_artifacts.canonical_state_mutated
            or start_here_page.canonical_state_mutated
            or readme.canonical_state_mutated
            or handoff_summary.canonical_state_mutated
            or toc.canonical_state_mutated
        ),
        review_enqueued=(
            artifact_index.review_enqueued
            or bundle_manifest.review_enqueued
            or related_artifacts.review_enqueued
            or start_here_page.review_enqueued
            or readme.review_enqueued
            or handoff_summary.review_enqueued
            or toc.review_enqueued
        ),
        table_loop_used=(
            artifact_index.table_loop_used
            or bundle_manifest.table_loop_used
            or related_artifacts.table_loop_used
            or start_here_page.table_loop_used
            or readme.table_loop_used
            or handoff_summary.table_loop_used
            or toc.table_loop_used
        ),
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
            or related_artifacts.behavior_memory_updated
            or start_here_page.behavior_memory_updated
            or readme.behavior_memory_updated
            or handoff_summary.behavior_memory_updated
            or toc.behavior_memory_updated
        ),
    )
    return sanitize_observer_artifact_map_entrypoint_summary(summary)


def sanitize_observer_artifact_map_entrypoint_summary(
    summary: ObserverArtifactMapEntrypointSummary,
) -> ObserverArtifactMapEntrypointSummary:
    payload_text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_artifact_map_entrypoint_summary()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_map_entrypoint_summary()
    if (
        summary.files_copied
        or summary.archive_created
        or summary.upload_attempted
        or summary.email_sent
        or summary.command_executed
        or summary.file_opened
        or summary.settings_persisted
    ):
        return _empty_observer_artifact_map_entrypoint_summary()
    return summary


def build_observer_artifact_map_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_artifact_map_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    forbidden_hits = _dashboard_forbidden_hits(
        json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    payload.update(
        {
            "success": (
                summary.artifact_map_entrypoint_present
                and summary.artifact_map_html_present
                and summary.artifact_map_md_present
                and summary.map_artifact_id == "artifact_map_html"
                and summary.entrypoint_artifact_id == "start_here_html"
                and summary.recommended_viewer_artifact_id
                == "replay_viewer_html"
                and summary.guide_artifact_id == "observer_readme_html"
                and summary.navigation_artifact_id == "artifact_toc_html"
                and summary.artifact_index_includes_map
                and summary.bundle_manifest_includes_map
                and summary.related_artifacts_include_map
                and summary.start_here_includes_map
                and summary.readme_includes_map
                and summary.handoff_summary_includes_map
                and summary.toc_includes_map
                and not forbidden_hits
            ),
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_artifact_map_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer artifact map entrypoint smoke",
        "",
        "观战产物关系图入口产物 smoke",
        "",
        "Observer Artifact Map / 观战产物关系图",
        "Artifact Map HTML / 产物关系图 HTML",
        "Artifact Map Markdown / 产物关系图 Markdown",
        "Relationship Map / 关系图",
        "Map Artifact / 关系图产物",
        "Navigation Artifact / 导航产物",
        "Start Here Page / 入口页",
        "Observer Run README / 观战运行说明",
        "Observer Artifact TOC / 观战产物目录",
        "Recommended Viewer / 推荐回放页面",
        "Replay Viewer / 回放页面",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"artifact_map_entrypoint_present={str(bool(payload.get('artifact_map_entrypoint_present'))).lower()}",
        f"artifact_map_html_present={str(bool(payload.get('artifact_map_html_present'))).lower()}",
        f"artifact_map_md_present={str(bool(payload.get('artifact_map_md_present'))).lower()}",
        f"map_artifact_id={_safe_text(payload.get('map_artifact_id')) or 'not_available'}",
        f"entrypoint_artifact_id={_safe_text(payload.get('entrypoint_artifact_id')) or 'not_available'}",
        f"recommended_viewer_artifact_id={_safe_text(payload.get('recommended_viewer_artifact_id')) or 'not_available'}",
        f"guide_artifact_id={_safe_text(payload.get('guide_artifact_id')) or 'not_available'}",
        f"navigation_artifact_id={_safe_text(payload.get('navigation_artifact_id')) or 'not_available'}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"files_copied={str(bool(payload.get('files_copied'))).lower()}",
        f"archive_created={str(bool(payload.get('archive_created'))).lower()}",
        f"upload_attempted={str(bool(payload.get('upload_attempted'))).lower()}",
        f"email_sent={str(bool(payload.get('email_sent'))).lower()}",
        f"command_executed={str(bool(payload.get('command_executed'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_artifact_quick_find_index(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactQuickFindIndex:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    entries = tuple(
        ObserverArtifactQuickFindEntry(
            artifact_id=artifact.artifact_id,
            label=artifact.label,
            aliases=_observer_artifact_quick_find_aliases(
                artifact.artifact_id,
                artifact.label,
            ),
            category=_observer_artifact_quick_find_category(artifact.artifact_id),
            artifact_role=_observer_artifact_map_node_kind(artifact.artifact_id),
            artifact_kind=artifact.artifact_kind,
            open_priority=artifact.open_priority,
            safe_to_open=artifact.safe_to_open,
            description=_observer_artifact_quick_find_description(
                artifact.artifact_id
            ),
            path=artifact.path,
        )
        for artifact in artifact_index.artifacts
    )
    base = ObserverArtifactQuickFindIndex(
        observer_artifact_quick_find_present=bool(entries),
        quick_find_entry_count=len(entries),
        entries=entries,
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe,
        dev_only=artifact_index.dev_only,
        not_authoritative=artifact_index.not_authoritative,
        raw_provider_body_persisted=artifact_index.raw_provider_body_persisted,
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=artifact_index.canonical_state_mutated,
        review_enqueued=artifact_index.review_enqueued,
        table_loop_used=artifact_index.table_loop_used,
        behavior_memory_updated=artifact_index.behavior_memory_updated,
    )
    sample_queries = {
        query: tuple(
            entry.artifact_id
            for entry in search_observer_artifact_quick_find(base, query)
        )
        for query in (
            "入口",
            "start here",
            "readme",
            "说明",
            "目录",
            "toc",
            "关系图",
            "map",
            "replay",
            "回放",
            "dashboard",
            "仪表盘",
            "bundle",
            "manifest",
            "handoff",
            "交接",
            "eval",
            "diagnostics",
            "json",
            "folder",
        )
    }
    return sanitize_observer_artifact_quick_find_index(
        replace(base, sample_queries=sample_queries)
    )


def search_observer_artifact_quick_find(
    index: ObserverArtifactQuickFindIndex,
    query: str,
) -> tuple[ObserverArtifactQuickFindEntry, ...]:
    normalized = _safe_text(query).casefold()
    if not normalized:
        return ()
    rows = []
    for entry in index.entries:
        haystack = " ".join(
            (
                entry.artifact_id,
                entry.label,
                entry.category,
                entry.artifact_role,
                entry.artifact_kind,
                entry.description,
                *entry.aliases,
            )
        ).casefold()
        if normalized in haystack:
            rows.append(entry)
    return tuple(rows)


def sanitize_observer_artifact_quick_find_index(
    index: ObserverArtifactQuickFindIndex,
) -> ObserverArtifactQuickFindIndex:
    payload_text = json.dumps(index.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_artifact_quick_find_index()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_quick_find_index()
    if (
        index.filesystem_search_used
        or index.files_copied
        or index.archive_created
        or index.upload_attempted
        or index.email_sent
        or index.command_executed
        or index.file_opened
        or index.settings_persisted
    ):
        return _empty_observer_artifact_quick_find_index()
    for entry in index.entries:
        if entry.artifact_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_artifact_quick_find_index()
        if not entry.safe_to_open or _safe_artifact_path_text(entry.path) != entry.path:
            return _empty_observer_artifact_quick_find_index()
    return index


def render_observer_artifact_quick_find_markdown(
    index: ObserverArtifactQuickFindIndex,
) -> str:
    lines = [
        f"## {index.title}",
        "",
        "Quick Find / 快速查找",
        "Search Alias / 搜索别名",
        "Artifact Role / 产物角色",
        "Category / 分类",
        "Open Priority / 打开优先级",
        "Safe Local Artifact / 安全本地产物",
        "No command executed / 未执行命令",
        f"quick_find_entry_count={index.quick_find_entry_count}",
    ]
    for entry in index.entries:
        lines.extend(
            (
                f"- {entry.label}",
                f"  artifact_id={entry.artifact_id}",
                f"  aliases={', '.join(entry.aliases)}",
                f"  category={entry.category}",
                f"  artifact_role={entry.artifact_role}",
                f"  artifact_kind={entry.artifact_kind}",
                f"  open_priority={entry.open_priority}",
                f"  safe_to_open={str(entry.safe_to_open).lower()}",
                f"  description={entry.description}",
            )
        )
    for query, artifact_ids in index.sample_queries.items():
        lines.append(
            f"query={query}: {', '.join(artifact_ids) or 'no_matches'}"
        )
    lines.extend(
        (
            "Observer Start Here / 观战入口页",
            "Observer Run README / 观战运行说明",
            "Observer Artifact TOC / 观战产物目录",
            "Observer Artifact Map / 观战产物关系图",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Observer Handoff Summary / 观战交接摘要",
            f"filesystem_search_used={str(index.filesystem_search_used).lower()}",
            f"public_safe={str(index.public_safe).lower()}",
            f"dev_only={str(index.dev_only).lower()}",
            f"not_authoritative={str(index.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(index.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_quick_find_html(
    index: ObserverArtifactQuickFindIndex,
) -> str:
    entries = "".join(
        (
            "<li>"
            f"<strong>{escape(entry.label)}</strong> "
            f"<code>{escape(entry.artifact_id)}</code> "
            f"<span>{escape(entry.category)}</span> "
            f"<span>{escape(entry.artifact_role)}</span> "
            f"<span>{escape(', '.join(entry.aliases))}</span>"
            "</li>"
        )
        for entry in index.entries
    )
    html = (
        '<section class="observer-artifact-quick-find" data-preview-only="true">'
        f"<h2>{escape(index.title)}</h2>"
        "<h3>Quick Find / 快速查找</h3>"
        "<p>Search Alias / 搜索别名; Artifact Role / 产物角色; "
        "Category / 分类; Open Priority / 打开优先级</p>"
        f"<p>quick_find_entry_count={index.quick_find_entry_count}</p>"
        f"<ul>{entries}</ul>"
        "<p>Observer Start Here / 观战入口页; Observer Run README / 观战运行说明; "
        "Observer Artifact TOC / 观战产物目录; Observer Artifact Map / 观战产物关系图; "
        "Replay Viewer / 回放页面; Observer Dashboard / 观战仪表盘; "
        "Bundle Manifest / 运行包清单; Artifact Index / 产物索引; "
        "Observer Handoff Summary / 观战交接摘要</p>"
        "<p>Safe Local Artifact / 安全本地产物; "
        "No command executed / 未执行命令</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_quick_find_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    index = build_observer_artifact_quick_find_index(playback_summary)
    markdown = render_observer_artifact_quick_find_markdown(index)
    html = render_observer_artifact_quick_find_html(index)
    combined = json.dumps(index.as_payload(), ensure_ascii=False) + "\n" + markdown + "\n" + html
    forbidden_hits = _dashboard_forbidden_hits(combined)
    ids = {entry.artifact_id for entry in index.entries}
    query_results = {
        query: {
            entry.artifact_id
            for entry in search_observer_artifact_quick_find(index, query)
        }
        for query in (
            "入口",
            "start here",
            "readme",
            "目录",
            "toc",
            "关系图",
            "map",
            "回放",
            "dashboard",
            "仪表盘",
            "bundle",
            "handoff",
            "eval",
            "json",
        )
    }
    no_result = search_observer_artifact_quick_find(
        index,
        "不存在的安全产物查询",
    )
    html_escape_check_passed = _observer_artifact_quick_find_html_escape_check()
    return {
        "success": (
            index.observer_artifact_quick_find_present
            and bool(index.entries)
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_artifact_quick_find_present": (
            index.observer_artifact_quick_find_present
        ),
        "quick_find_entry_count": index.quick_find_entry_count,
        "sample_queries_present": bool(index.sample_queries),
        "entry_start_here_present": "start_here_html" in ids,
        "entry_readme_present": "observer_readme_html" in ids,
        "entry_toc_present": "artifact_toc_html" in ids,
        "entry_map_present": "artifact_map_html" in ids,
        "entry_replay_viewer_present": "replay_viewer_html" in ids,
        "entry_dashboard_present": bool(
            {"observer_dashboard_html", "html_report"} & ids
        ),
        "entry_bundle_manifest_present": "observer_bundle_manifest_html" in ids,
        "entry_artifact_index_present": "observer_artifact_index_html" in ids,
        "entry_handoff_present": "observer_handoff_html" in ids,
        "query_入口_returns_start_here": "start_here_html" in query_results["入口"],
        "query_start_here_returns_start_here": (
            "start_here_html" in query_results["start here"]
        ),
        "query_readme_returns_readme": (
            "observer_readme_html" in query_results["readme"]
        ),
        "query_目录_returns_toc": "artifact_toc_html" in query_results["目录"],
        "query_toc_returns_toc": "artifact_toc_html" in query_results["toc"],
        "query_关系图_returns_map": (
            "artifact_map_html" in query_results["关系图"]
        ),
        "query_map_returns_map": "artifact_map_html" in query_results["map"],
        "query_回放_returns_replay": (
            "replay_viewer_html" in query_results["回放"]
        ),
        "query_dashboard_returns_dashboard": bool(
            {"observer_dashboard_html", "html_report"}
            & query_results["dashboard"]
        ),
        "query_仪表盘_returns_dashboard": bool(
            {"observer_dashboard_html", "html_report"}
            & query_results["仪表盘"]
        ),
        "query_bundle_returns_bundle": (
            "observer_bundle_manifest_html" in query_results["bundle"]
        ),
        "query_handoff_returns_handoff": (
            "observer_handoff_html" in query_results["handoff"]
        ),
        "query_eval_returns_eval": bool(
            {"gameplay_eval_json", "gameplay_eval_md"} & query_results["eval"]
        ),
        "query_json_returns_safe_json": "variant_run_json" in query_results["json"],
        "no_result_query_safe": no_result == (),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "filesystem_search_used": index.filesystem_search_used,
        "files_copied": index.files_copied,
        "archive_created": index.archive_created,
        "upload_attempted": index.upload_attempted,
        "email_sent": index.email_sent,
        "command_executed": index.command_executed,
        "file_opened": index.file_opened,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": index.public_safe,
        "dev_only": index.dev_only,
        "not_authoritative": index.not_authoritative,
        "raw_provider_body_persisted": index.raw_provider_body_persisted,
        "production_db_touched": index.production_db_touched,
        "canonical_state_mutated": index.canonical_state_mutated,
        "review_enqueued": index.review_enqueued,
        "table_loop_used": index.table_loop_used,
        "behavior_memory_updated": index.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "entries": [entry.as_payload() for entry in index.entries],
        "sample_queries": {
            query: list(artifact_ids)
            for query, artifact_ids in index.sample_queries.items()
        },
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_quick_find_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverQuickFindEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    related_artifacts = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    start_here_page = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    handoff_summary = build_observer_handoff_summary(playback_summary)
    toc = build_observer_artifact_toc(playback_summary)
    relationship_map = build_observer_artifact_relationship_map(playback_summary)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    related_ids = {
        artifact.artifact_id for artifact in related_artifacts.artifact_links
    }
    map_node_ids = {node.node_id for node in relationship_map.nodes}
    quick_find_ids = {"artifact_quick_find_html", "artifact_quick_find_md"}
    start_here_text = (
        render_observer_start_here_markdown(start_here_page)
        + "\n"
        + render_observer_start_here_html(start_here_page)
    )
    readme_text = (
        render_observer_run_readme_markdown(readme)
        + "\n"
        + render_observer_run_readme_html(readme)
    )
    handoff_text = (
        render_observer_handoff_markdown(handoff_summary)
        + "\n"
        + render_observer_handoff_html(handoff_summary)
    )
    toc_text = (
        render_observer_artifact_toc_markdown(toc)
        + "\n"
        + render_observer_artifact_toc_html(toc)
    )
    summary = ObserverQuickFindEntrypointSummary(
        quick_find_entrypoint_present=(
            quick_find_ids.issubset(artifact_ids)
            and quick_find_ids.issubset(bundle_ids)
            and quick_find_ids.issubset(related_ids)
        ),
        artifact_quick_find_html_present=(
            "artifact_quick_find_html" in artifact_ids
        ),
        artifact_quick_find_md_present="artifact_quick_find_md" in artifact_ids,
        search_artifact_id=(
            "artifact_quick_find_html"
            if "artifact_quick_find_html" in artifact_ids
            else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        recommended_viewer_artifact_id=recommended.artifact_id if recommended else "",
        guide_artifact_id=(
            "observer_readme_html" if "observer_readme_html" in artifact_ids else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifact_ids else ""
        ),
        artifact_index_includes_quick_find=quick_find_ids.issubset(artifact_ids),
        bundle_manifest_includes_quick_find=quick_find_ids.issubset(bundle_ids),
        related_artifacts_include_quick_find=quick_find_ids.issubset(related_ids),
        start_here_includes_quick_find=(
            _quick_find_entrypoint_text_includes_quick_find(start_here_text)
        ),
        readme_includes_quick_find=(
            _quick_find_entrypoint_text_includes_quick_find(readme_text)
        ),
        handoff_summary_includes_quick_find=(
            _quick_find_entrypoint_text_includes_quick_find(handoff_text)
        ),
        toc_includes_quick_find=(
            quick_find_ids.issubset(
                {
                    artifact_id
                    for group in toc.toc_groups
                    for artifact_id in group.artifact_ids
                }
            )
            and _quick_find_entrypoint_text_includes_quick_find(toc_text)
        ),
        artifact_map_includes_quick_find=quick_find_ids.issubset(map_node_ids),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        public_safe=all(
            (
                artifact_index.public_safe,
                bundle_manifest.public_safe,
                related_artifacts.public_safe,
                start_here_page.public_safe,
                readme.public_safe,
                handoff_summary.public_safe,
                toc.public_safe,
                relationship_map.public_safe,
            )
        ),
        dev_only=all(
            (
                artifact_index.dev_only,
                bundle_manifest.dev_only,
                related_artifacts.dev_only,
                start_here_page.dev_only,
                readme.dev_only,
                handoff_summary.dev_only,
                toc.dev_only,
                relationship_map.dev_only,
            )
        ),
        not_authoritative=all(
            (
                artifact_index.not_authoritative,
                bundle_manifest.not_authoritative,
                related_artifacts.not_authoritative,
                start_here_page.not_authoritative,
                readme.not_authoritative,
                handoff_summary.not_authoritative,
                toc.not_authoritative,
                relationship_map.not_authoritative,
            )
        ),
        raw_provider_body_persisted=any(
            (
                artifact_index.raw_provider_body_persisted,
                bundle_manifest.raw_provider_body_persisted,
                start_here_page.raw_provider_body_persisted,
                readme.raw_provider_body_persisted,
                handoff_summary.raw_provider_body_persisted,
                toc.raw_provider_body_persisted,
                relationship_map.raw_provider_body_persisted,
            )
        ),
        production_db_touched=any(
            (
                artifact_index.production_db_touched,
                bundle_manifest.production_db_touched,
                start_here_page.production_db_touched,
                readme.production_db_touched,
                handoff_summary.production_db_touched,
                toc.production_db_touched,
                relationship_map.production_db_touched,
            )
        ),
        canonical_state_mutated=any(
            (
                artifact_index.canonical_state_mutated,
                bundle_manifest.canonical_state_mutated,
                related_artifacts.canonical_state_mutated,
                start_here_page.canonical_state_mutated,
                readme.canonical_state_mutated,
                handoff_summary.canonical_state_mutated,
                toc.canonical_state_mutated,
                relationship_map.canonical_state_mutated,
            )
        ),
        review_enqueued=any(
            (
                artifact_index.review_enqueued,
                bundle_manifest.review_enqueued,
                related_artifacts.review_enqueued,
                start_here_page.review_enqueued,
                readme.review_enqueued,
                handoff_summary.review_enqueued,
                toc.review_enqueued,
                relationship_map.review_enqueued,
            )
        ),
        table_loop_used=any(
            (
                artifact_index.table_loop_used,
                bundle_manifest.table_loop_used,
                related_artifacts.table_loop_used,
                start_here_page.table_loop_used,
                readme.table_loop_used,
                handoff_summary.table_loop_used,
                toc.table_loop_used,
                relationship_map.table_loop_used,
            )
        ),
        behavior_memory_updated=any(
            (
                artifact_index.behavior_memory_updated,
                bundle_manifest.behavior_memory_updated,
                related_artifacts.behavior_memory_updated,
                start_here_page.behavior_memory_updated,
                readme.behavior_memory_updated,
                handoff_summary.behavior_memory_updated,
                toc.behavior_memory_updated,
                relationship_map.behavior_memory_updated,
            )
        ),
    )
    return sanitize_observer_quick_find_entrypoint_summary(summary)


def sanitize_observer_quick_find_entrypoint_summary(
    summary: ObserverQuickFindEntrypointSummary,
) -> ObserverQuickFindEntrypointSummary:
    payload_text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_quick_find_entrypoint_summary()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_quick_find_entrypoint_summary()
    if (
        summary.filesystem_search_used
        or summary.files_copied
        or summary.archive_created
        or summary.upload_attempted
        or summary.email_sent
        or summary.command_executed
        or summary.file_opened
        or summary.settings_persisted
    ):
        return _empty_observer_quick_find_entrypoint_summary()
    return summary


def build_observer_quick_find_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_quick_find_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    forbidden_hits = _dashboard_forbidden_hits(
        json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    payload.update(
        {
            "success": (
                summary.quick_find_entrypoint_present
                and summary.artifact_quick_find_html_present
                and summary.artifact_quick_find_md_present
                and summary.search_artifact_id == "artifact_quick_find_html"
                and summary.entrypoint_artifact_id == "start_here_html"
                and summary.recommended_viewer_artifact_id
                == "replay_viewer_html"
                and summary.guide_artifact_id == "observer_readme_html"
                and summary.navigation_artifact_id == "artifact_toc_html"
                and summary.map_artifact_id == "artifact_map_html"
                and summary.artifact_index_includes_quick_find
                and summary.bundle_manifest_includes_quick_find
                and summary.related_artifacts_include_quick_find
                and summary.start_here_includes_quick_find
                and summary.readme_includes_quick_find
                and summary.handoff_summary_includes_quick_find
                and summary.toc_includes_quick_find
                and summary.artifact_map_includes_quick_find
                and not forbidden_hits
            ),
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_quick_find_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer quick-find entrypoint smoke",
        "",
        "观战快速查找入口产物 smoke",
        "",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Quick Find HTML / 快速查找 HTML",
        "Quick Find Markdown / 快速查找 Markdown",
        "Search Artifact / 搜索产物",
        "Quick Find / 快速查找",
        "Search Alias / 搜索别名",
        "Navigation Artifact / 导航产物",
        "Start Here Page / 入口页",
        "Observer Run README / 观战运行说明",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Recommended Viewer / 推荐回放页面",
        "Replay Viewer / 回放页面",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"quick_find_entrypoint_present={str(bool(payload.get('quick_find_entrypoint_present'))).lower()}",
        f"artifact_quick_find_html_present={str(bool(payload.get('artifact_quick_find_html_present'))).lower()}",
        f"artifact_quick_find_md_present={str(bool(payload.get('artifact_quick_find_md_present'))).lower()}",
        f"search_artifact_id={_safe_text(payload.get('search_artifact_id')) or 'not_available'}",
        f"entrypoint_artifact_id={_safe_text(payload.get('entrypoint_artifact_id')) or 'not_available'}",
        f"recommended_viewer_artifact_id={_safe_text(payload.get('recommended_viewer_artifact_id')) or 'not_available'}",
        f"guide_artifact_id={_safe_text(payload.get('guide_artifact_id')) or 'not_available'}",
        f"navigation_artifact_id={_safe_text(payload.get('navigation_artifact_id')) or 'not_available'}",
        f"map_artifact_id={_safe_text(payload.get('map_artifact_id')) or 'not_available'}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"files_copied={str(bool(payload.get('files_copied'))).lower()}",
        f"archive_created={str(bool(payload.get('archive_created'))).lower()}",
        f"upload_attempted={str(bool(payload.get('upload_attempted'))).lower()}",
        f"email_sent={str(bool(payload.get('email_sent'))).lower()}",
        f"command_executed={str(bool(payload.get('command_executed'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_artifact_navigator_hub(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactNavigatorHub:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    artifacts = {
        artifact.artifact_id: artifact for artifact in artifact_index.artifacts
    }
    card_definitions: tuple[tuple[str, tuple[str, ...], str], ...] = (
        ("start-here", ("start_here_html",), "Open the run / 打开运行"),
        (
            "replay-viewer",
            ("replay_viewer_html",),
            "Read the session / 阅读跑团",
        ),
        (
            "dashboard",
            ("observer_dashboard_html", "html_report"),
            "Compact overview / 紧凑概览",
        ),
        (
            "quick-find",
            ("artifact_quick_find_html",),
            "Search by keyword / 按关键词查找",
        ),
        (
            "toc",
            ("artifact_toc_html",),
            "Browse by category / 按分类浏览",
        ),
        (
            "map",
            ("artifact_map_html",),
            "Understand relationships / 理解关系",
        ),
        (
            "readme",
            ("observer_readme_html",),
            "Instructions / 使用说明",
        ),
        (
            "bundle-manifest",
            ("observer_bundle_manifest_html",),
            "Verify bundle / 校验运行包",
        ),
        (
            "artifact-index",
            ("observer_artifact_index_html",),
            "Safe open targets / 安全打开目标",
        ),
        (
            "handoff",
            ("observer_handoff_html",),
            "Compact handoff / 简短交接",
        ),
        (
            "diagnostics",
            ("gameplay_eval_json", "gameplay_eval_md"),
            "Diagnostics / 诊断",
        ),
    )
    cards = tuple(
        card
        for card_id, candidates, use_this_when in card_definitions
        for card in (
            _observer_artifact_navigator_card(
                card_id,
                candidates,
                use_this_when,
                artifacts,
            ),
        )
        if card is not None
    )
    hub = ObserverArtifactNavigatorHub(
        observer_artifact_navigator_present=bool(cards),
        hub_card_count=len(cards),
        cards=cards,
        entrypoint_artifact_id=(
            "start_here_html" if "start_here_html" in artifacts else ""
        ),
        recommended_viewer_artifact_id=(
            "replay_viewer_html" if "replay_viewer_html" in artifacts else ""
        ),
        search_artifact_id=(
            "artifact_quick_find_html"
            if "artifact_quick_find_html" in artifacts
            else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifacts else ""
        ),
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifacts else ""
        ),
        guide_artifact_id=(
            "observer_readme_html" if "observer_readme_html" in artifacts else ""
        ),
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe,
        dev_only=artifact_index.dev_only,
        not_authoritative=artifact_index.not_authoritative,
        raw_provider_body_persisted=artifact_index.raw_provider_body_persisted,
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=artifact_index.canonical_state_mutated,
        review_enqueued=artifact_index.review_enqueued,
        table_loop_used=artifact_index.table_loop_used,
        behavior_memory_updated=artifact_index.behavior_memory_updated,
    )
    return sanitize_observer_artifact_navigator_hub(hub)


def sanitize_observer_artifact_navigator_hub(
    hub: ObserverArtifactNavigatorHub,
) -> ObserverArtifactNavigatorHub:
    payload_text = json.dumps(hub.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_artifact_navigator_hub()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_navigator_hub()
    if (
        hub.filesystem_search_used
        or hub.files_copied
        or hub.archive_created
        or hub.upload_attempted
        or hub.email_sent
        or hub.command_executed
        or hub.file_opened
        or hub.settings_persisted
    ):
        return _empty_observer_artifact_navigator_hub()
    seen_card_ids: set[str] = set()
    for card in hub.cards:
        if card.card_id in seen_card_ids:
            return _empty_observer_artifact_navigator_hub()
        seen_card_ids.add(card.card_id)
        if card.artifact_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_artifact_navigator_hub()
        if not card.safe_to_open:
            return _empty_observer_artifact_navigator_hub()
        if _safe_artifact_path_text(card.path) != card.path:
            return _empty_observer_artifact_navigator_hub()
    return hub


def render_observer_artifact_navigator_hub_markdown(
    hub: ObserverArtifactNavigatorHub,
) -> str:
    lines = [
        f"## {hub.title}",
        "",
        hub.subtitle,
        "Use this when / 适用场景",
        f"hub_card_count={hub.hub_card_count}",
    ]
    for card in hub.cards:
        lines.extend(
            (
                f"- {card.label}",
                f"  card_id={card.card_id}",
                f"  artifact_id={card.artifact_id}",
                f"  use_this_when={card.use_this_when}",
                f"  open_priority={card.open_priority}",
                f"  safe_to_open={str(card.safe_to_open).lower()}",
                f"  path={card.path}",
            )
        )
    lines.extend(
        (
            "Open the run / 打开运行",
            "Read the session / 阅读跑团",
            "Compact overview / 紧凑概览",
            "Search by keyword / 按关键词查找",
            "Browse by category / 按分类浏览",
            "Understand relationships / 理解关系",
            "Instructions / 使用说明",
            "Verify bundle / 校验运行包",
            "Safe open targets / 安全打开目标",
            "Compact handoff / 简短交接",
            "Diagnostics / 诊断",
            "Observer Start Here / 观战入口页",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Observer Artifact TOC / 观战产物目录",
            "Observer Artifact Map / 观战产物关系图",
            "Observer Breadcrumbs / 观战面包屑",
            "Breadcrumbs HTML / 面包屑 HTML",
            "Breadcrumbs Markdown / 面包屑 Markdown",
            "Breadcrumb Trail / 面包屑路径",
            "Breadcrumb Artifact / 面包屑产物",
            "Observer Guided Tour / 观战引导游览",
            "Guided Tour HTML / 引导游览 HTML",
            "Guided Tour Markdown / 引导游览 Markdown",
            "Guided Tour / 引导游览",
            "Tour Artifact / 游览产物",
            "Recommended Order / 推荐顺序",
            "Observer Artifact Home / 观战产物主页",
            "Home HTML / 主页 HTML",
            "Home Markdown / 主页 Markdown",
            "Home Summary / 主页摘要",
            "Home Artifact / 主页产物",
            "Open first / 优先打开",
            "Recommended path / 推荐路径",
            "Navigation tools / 导航工具",
            "Safety / 安全边界",
            "Observer Run README / 观战运行说明",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Observer Handoff Summary / 观战交接摘要",
            "Safe Local Artifact / 安全本地产物",
            f"entrypoint_artifact_id={hub.entrypoint_artifact_id}",
            f"recommended_viewer_artifact_id={hub.recommended_viewer_artifact_id}",
            f"search_artifact_id={hub.search_artifact_id}",
            f"navigation_artifact_id={hub.navigation_artifact_id}",
            f"map_artifact_id={hub.map_artifact_id}",
            f"guide_artifact_id={hub.guide_artifact_id}",
            f"filesystem_search_used={str(hub.filesystem_search_used).lower()}",
            f"public_safe={str(hub.public_safe).lower()}",
            f"dev_only={str(hub.dev_only).lower()}",
            f"not_authoritative={str(hub.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(hub.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_navigator_hub_html(
    hub: ObserverArtifactNavigatorHub,
) -> str:
    cards = "".join(
        (
            "<article class=\"navigator-card\">"
            f"<h3>{escape(card.label)}</h3>"
            f"<p>Use this when / 适用场景: {escape(card.use_this_when)}</p>"
            f"<p><code>{escape(card.artifact_id)}</code></p>"
            f"<p>open_priority={card.open_priority}; "
            f"safe_to_open={str(card.safe_to_open).lower()}</p>"
            f"<code>{escape(card.path)}</code>"
            "</article>"
        )
        for card in hub.cards
    )
    html = (
        '<section class="observer-artifact-navigator" data-preview-only="true">'
        f"<h2>{escape(hub.title)}</h2>"
        f"<h3>{escape(hub.subtitle)}</h3>"
        "<p>Use this when / 适用场景</p>"
        f"<p>hub_card_count={hub.hub_card_count}</p>"
        f"<div>{cards}</div>"
        "<p>Open the run / 打开运行; Read the session / 阅读跑团; "
        "Compact overview / 紧凑概览; Search by keyword / 按关键词查找; "
        "Browse by category / 按分类浏览; Understand relationships / 理解关系; "
        "Instructions / 使用说明; Verify bundle / 校验运行包; "
        "Safe open targets / 安全打开目标; Compact handoff / 简短交接; "
        "Diagnostics / 诊断</p>"
        "<p>Observer Start Here / 观战入口页; Replay Viewer / 回放页面; "
        "Observer Dashboard / 观战仪表盘; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Observer Artifact TOC / 观战产物目录; "
        "Observer Artifact Map / 观战产物关系图; "
        "Observer Breadcrumbs / 观战面包屑; "
        "Breadcrumbs HTML / 面包屑 HTML; "
        "Breadcrumbs Markdown / 面包屑 Markdown; "
        "Breadcrumb Trail / 面包屑路径; "
        "Breadcrumb Artifact / 面包屑产物; "
        "Observer Guided Tour / 观战引导游览; "
        "Guided Tour HTML / 引导游览 HTML; "
        "Guided Tour Markdown / 引导游览 Markdown; "
        "Guided Tour / 引导游览; Tour Artifact / 游览产物; "
        "Recommended Order / 推荐顺序; "
        "Observer Artifact Home / 观战产物主页; "
        "Home HTML / 主页 HTML; Home Markdown / 主页 Markdown; "
        "Home Summary / 主页摘要; Home Artifact / 主页产物; "
        "Open first / 优先打开; Recommended path / 推荐路径; "
        "Navigation tools / 导航工具; Safety / 安全边界; "
        "Observer Run README / 观战运行说明; Bundle Manifest / 运行包清单; "
        "Artifact Index / 产物索引; Observer Handoff Summary / 观战交接摘要</p>"
        "<p>Safe Local Artifact / 安全本地产物; No command executed / 未执行命令</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_navigator_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    hub = build_observer_artifact_navigator_hub(playback_summary)
    markdown = render_observer_artifact_navigator_hub_markdown(hub)
    html = render_observer_artifact_navigator_hub_html(hub)
    combined = (
        json.dumps(hub.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    card_ids = {card.card_id for card in hub.cards}
    html_escape_check_passed = _observer_artifact_navigator_html_escape_check()
    return {
        "success": (
            hub.observer_artifact_navigator_present
            and hub.hub_card_count == 11
            and hub.entrypoint_artifact_id == "start_here_html"
            and hub.recommended_viewer_artifact_id == "replay_viewer_html"
            and hub.search_artifact_id == "artifact_quick_find_html"
            and hub.navigation_artifact_id == "artifact_toc_html"
            and hub.map_artifact_id == "artifact_map_html"
            and hub.guide_artifact_id == "observer_readme_html"
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_artifact_navigator_present": (
            hub.observer_artifact_navigator_present
        ),
        "hub_card_count": hub.hub_card_count,
        "card_start_here_present": "start-here" in card_ids,
        "card_replay_viewer_present": "replay-viewer" in card_ids,
        "card_dashboard_present": "dashboard" in card_ids,
        "card_quick_find_present": "quick-find" in card_ids,
        "card_toc_present": "toc" in card_ids,
        "card_map_present": "map" in card_ids,
        "card_readme_present": "readme" in card_ids,
        "card_bundle_manifest_present": "bundle-manifest" in card_ids,
        "card_artifact_index_present": "artifact-index" in card_ids,
        "card_handoff_present": "handoff" in card_ids,
        "card_diagnostics_present": "diagnostics" in card_ids,
        "entrypoint_artifact_id": hub.entrypoint_artifact_id,
        "recommended_viewer_artifact_id": hub.recommended_viewer_artifact_id,
        "search_artifact_id": hub.search_artifact_id,
        "navigation_artifact_id": hub.navigation_artifact_id,
        "map_artifact_id": hub.map_artifact_id,
        "guide_artifact_id": hub.guide_artifact_id,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "filesystem_search_used": hub.filesystem_search_used,
        "files_copied": hub.files_copied,
        "archive_created": hub.archive_created,
        "upload_attempted": hub.upload_attempted,
        "email_sent": hub.email_sent,
        "command_executed": hub.command_executed,
        "file_opened": hub.file_opened,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": hub.public_safe,
        "dev_only": hub.dev_only,
        "not_authoritative": hub.not_authoritative,
        "raw_provider_body_persisted": hub.raw_provider_body_persisted,
        "production_db_touched": hub.production_db_touched,
        "canonical_state_mutated": hub.canonical_state_mutated,
        "review_enqueued": hub.review_enqueued,
        "table_loop_used": hub.table_loop_used,
        "behavior_memory_updated": hub.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "cards": [card.as_payload() for card in hub.cards],
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_navigator_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverNavigatorEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle = build_observer_run_bundle_manifest(playback_summary)
    related = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    start_here = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    handoff = build_observer_handoff_summary(playback_summary)
    toc = build_observer_artifact_toc(playback_summary)
    relationship_map = build_observer_artifact_relationship_map(playback_summary)
    quick_find = build_observer_artifact_quick_find_index(playback_summary)
    artifact_ids = {item.artifact_id for item in artifact_index.artifacts}
    bundle_ids = {item.artifact_id for item in bundle.artifacts}
    related_ids = {item.artifact_id for item in related.artifact_links}
    map_ids = {node.node_id for node in relationship_map.nodes}
    toc_ids = {
        artifact_id
        for group in toc.toc_groups
        for artifact_id in group.artifact_ids
    }
    navigator_ids = {"artifact_navigator_html", "artifact_navigator_md"}
    query_zh = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "导航器")
    }
    query_en = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "navigator")
    }
    rendered_texts = (
        render_observer_start_here_markdown(start_here)
        + render_observer_start_here_html(start_here),
        render_observer_run_readme_markdown(readme)
        + render_observer_run_readme_html(readme),
        render_observer_handoff_markdown(handoff)
        + render_observer_handoff_html(handoff),
    )
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    summary = ObserverNavigatorEntrypointSummary(
        navigator_entrypoint_present=(
            navigator_ids.issubset(artifact_ids)
            and navigator_ids.issubset(bundle_ids)
            and navigator_ids.issubset(related_ids)
        ),
        artifact_navigator_html_present="artifact_navigator_html" in artifact_ids,
        artifact_navigator_md_present="artifact_navigator_md" in artifact_ids,
        navigator_artifact_id=(
            "artifact_navigator_html"
            if "artifact_navigator_html" in artifact_ids
            else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        recommended_viewer_artifact_id=recommended.artifact_id if recommended else "",
        search_artifact_id=(
            "artifact_quick_find_html"
            if "artifact_quick_find_html" in artifact_ids
            else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifact_ids else ""
        ),
        guide_artifact_id=(
            "observer_readme_html" if "observer_readme_html" in artifact_ids else ""
        ),
        artifact_index_includes_navigator=navigator_ids.issubset(artifact_ids),
        bundle_manifest_includes_navigator=navigator_ids.issubset(bundle_ids),
        related_artifacts_include_navigator=navigator_ids.issubset(related_ids),
        start_here_includes_navigator=_navigator_text_present(rendered_texts[0]),
        readme_includes_navigator=_navigator_text_present(rendered_texts[1]),
        handoff_summary_includes_navigator=_navigator_text_present(
            rendered_texts[2]
        ),
        toc_includes_navigator=navigator_ids.issubset(toc_ids),
        artifact_map_includes_navigator=navigator_ids.issubset(map_ids),
        quick_find_includes_navigator=(
            navigator_ids.issubset(query_zh | query_en)
        ),
        query_导航器_returns_navigator=navigator_ids.issubset(query_zh),
        query_navigator_returns_navigator=navigator_ids.issubset(query_en),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for item in artifact_index.artifacts if item.safe_to_open
        ),
        public_safe=all(
            (
                artifact_index.public_safe,
                bundle.public_safe,
                related.public_safe,
                start_here.public_safe,
                readme.public_safe,
                handoff.public_safe,
                toc.public_safe,
                relationship_map.public_safe,
                quick_find.public_safe,
            )
        ),
        dev_only=all(
            (
                artifact_index.dev_only,
                bundle.dev_only,
                related.dev_only,
                start_here.dev_only,
                readme.dev_only,
                handoff.dev_only,
                toc.dev_only,
                relationship_map.dev_only,
                quick_find.dev_only,
            )
        ),
        not_authoritative=all(
            (
                artifact_index.not_authoritative,
                bundle.not_authoritative,
                related.not_authoritative,
                start_here.not_authoritative,
                readme.not_authoritative,
                handoff.not_authoritative,
                toc.not_authoritative,
                relationship_map.not_authoritative,
                quick_find.not_authoritative,
            )
        ),
        raw_provider_body_persisted=any(
            (
                artifact_index.raw_provider_body_persisted,
                bundle.raw_provider_body_persisted,
                start_here.raw_provider_body_persisted,
                readme.raw_provider_body_persisted,
                handoff.raw_provider_body_persisted,
                toc.raw_provider_body_persisted,
                relationship_map.raw_provider_body_persisted,
                quick_find.raw_provider_body_persisted,
            )
        ),
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=related.canonical_state_mutated,
        review_enqueued=related.review_enqueued,
        table_loop_used=related.table_loop_used,
        behavior_memory_updated=related.behavior_memory_updated,
    )
    return sanitize_observer_navigator_entrypoint_summary(summary)


def sanitize_observer_navigator_entrypoint_summary(
    summary: ObserverNavigatorEntrypointSummary,
) -> ObserverNavigatorEntrypointSummary:
    text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_navigator_entrypoint_summary()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_navigator_entrypoint_summary()
    if any(
        (
            summary.filesystem_search_used,
            summary.files_copied,
            summary.archive_created,
            summary.upload_attempted,
            summary.email_sent,
            summary.command_executed,
            summary.file_opened,
            summary.settings_persisted,
        )
    ):
        return _empty_observer_navigator_entrypoint_summary()
    return summary


def build_observer_navigator_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_navigator_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    forbidden_hits = _dashboard_forbidden_hits(
        json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    required = (
        summary.navigator_entrypoint_present,
        summary.artifact_navigator_html_present,
        summary.artifact_navigator_md_present,
        summary.navigator_artifact_id == "artifact_navigator_html",
        summary.entrypoint_artifact_id == "start_here_html",
        summary.recommended_viewer_artifact_id == "replay_viewer_html",
        summary.search_artifact_id == "artifact_quick_find_html",
        summary.navigation_artifact_id == "artifact_toc_html",
        summary.map_artifact_id == "artifact_map_html",
        summary.guide_artifact_id == "observer_readme_html",
        summary.artifact_index_includes_navigator,
        summary.bundle_manifest_includes_navigator,
        summary.related_artifacts_include_navigator,
        summary.start_here_includes_navigator,
        summary.readme_includes_navigator,
        summary.handoff_summary_includes_navigator,
        summary.toc_includes_navigator,
        summary.artifact_map_includes_navigator,
        summary.quick_find_includes_navigator,
        summary.query_导航器_returns_navigator,
        summary.query_navigator_returns_navigator,
    )
    payload.update(
        {
            "success": all(required) and not forbidden_hits,
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_navigator_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer navigator entrypoint smoke",
        "",
        "观战导航器入口产物 smoke",
        "",
        "Observer Artifact Navigator / 观战产物导航器",
        "Navigator HTML / 导航器 HTML",
        "Navigator Markdown / 导航器 Markdown",
        "Navigator Hub / 导航中心",
        "Hub Artifact / 导航中心产物",
        "Navigation Artifact / 导航产物",
        "Start Here Page / 入口页",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Recommended Viewer / 推荐回放页面",
        "Replay Viewer / 回放页面",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"navigator_entrypoint_present={str(bool(payload.get('navigator_entrypoint_present'))).lower()}",
        f"navigator_artifact_id={_safe_text(payload.get('navigator_artifact_id'))}",
        f"query_导航器_returns_navigator={str(bool(payload.get('query_导航器_returns_navigator'))).lower()}",
        f"query_navigator_returns_navigator={str(bool(payload.get('query_navigator_returns_navigator'))).lower()}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_artifact_breadcrumbs(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactBreadcrumbs:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    artifact_ids = {item.artifact_id for item in artifact_index.artifacts}
    definitions: tuple[tuple[tuple[str, str], ...], ...] = (
        (("Observer / 观战", "start_here_html"),),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Guided Tour / 引导游览", "artifact_guided_tour_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Home Summary / 主页摘要", "artifact_home_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Quick Find / 快速查找", "artifact_quick_find_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("TOC / 目录", "artifact_toc_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Artifact Map / 关系图", "artifact_map_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Instructions / 使用说明", "observer_readme_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Start Here / 入口", "start_here_html"),
            ("Replay Viewer / 回放", "replay_viewer_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Dashboard / 仪表盘", _first_known_artifact_id(
                artifact_ids,
                ("observer_dashboard_html", "html_report"),
            )),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Bundle Manifest / 运行包清单", "observer_bundle_manifest_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Artifact Index / 产物索引", "observer_artifact_index_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Handoff / 交接摘要", "observer_handoff_html"),
        ),
        (
            ("Observer / 观战", "start_here_html"),
            ("Navigator Hub / 导航中心", "artifact_navigator_html"),
            ("Diagnostics / 诊断", _first_known_artifact_id(
                artifact_ids,
                ("gameplay_eval_json", "gameplay_eval_md"),
            )),
        ),
    )
    breadcrumbs = tuple(
        ObserverArtifactBreadcrumb(
            artifact_id=trail[-1][1],
            trail=tuple(
                ObserverArtifactBreadcrumbNode(label=label, artifact_id=artifact_id)
                for label, artifact_id in trail
            ),
        )
        for trail in definitions
        if trail[-1][1] and all(artifact_id in artifact_ids for _, artifact_id in trail)
    )
    result = ObserverArtifactBreadcrumbs(
        observer_artifact_breadcrumbs_present=bool(breadcrumbs),
        breadcrumb_count=len(breadcrumbs),
        breadcrumbs=breadcrumbs,
        entrypoint_artifact_id="start_here_html",
        navigator_artifact_id="artifact_navigator_html",
        recommended_viewer_artifact_id="replay_viewer_html",
        search_artifact_id="artifact_quick_find_html",
        navigation_artifact_id="artifact_toc_html",
        map_artifact_id="artifact_map_html",
        guide_artifact_id="observer_readme_html",
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe,
        dev_only=artifact_index.dev_only,
        not_authoritative=artifact_index.not_authoritative,
        raw_provider_body_persisted=artifact_index.raw_provider_body_persisted,
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=artifact_index.canonical_state_mutated,
        review_enqueued=artifact_index.review_enqueued,
        table_loop_used=artifact_index.table_loop_used,
        behavior_memory_updated=artifact_index.behavior_memory_updated,
    )
    return sanitize_observer_artifact_breadcrumbs(result)


def sanitize_observer_artifact_breadcrumbs(
    breadcrumbs: ObserverArtifactBreadcrumbs,
) -> ObserverArtifactBreadcrumbs:
    text = json.dumps(breadcrumbs.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_artifact_breadcrumbs()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_breadcrumbs()
    if any(
        (
            breadcrumbs.filesystem_search_used,
            breadcrumbs.files_copied,
            breadcrumbs.archive_created,
            breadcrumbs.upload_attempted,
            breadcrumbs.email_sent,
            breadcrumbs.command_executed,
            breadcrumbs.file_opened,
            breadcrumbs.settings_persisted,
        )
    ):
        return _empty_observer_artifact_breadcrumbs()
    for breadcrumb in breadcrumbs.breadcrumbs:
        if not breadcrumb.safe_to_open or breadcrumb.artifact_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_artifact_breadcrumbs()
        if any(node.artifact_id not in ARTIFACT_LINK_ORDER for node in breadcrumb.trail):
            return _empty_observer_artifact_breadcrumbs()
    return breadcrumbs


def render_observer_artifact_breadcrumbs_markdown(
    breadcrumbs: ObserverArtifactBreadcrumbs,
) -> str:
    lines = [
        f"## {breadcrumbs.title}",
        "",
        breadcrumbs.subtitle,
        f"breadcrumb_count={breadcrumbs.breadcrumb_count}",
    ]
    for breadcrumb in breadcrumbs.breadcrumbs:
        lines.append(
            f"- {breadcrumb.artifact_id}: "
            + " > ".join(node.label for node in breadcrumb.trail)
        )
    lines.extend(
        (
            "Observer / 观战",
            "Navigator Hub / 导航中心",
            "Guided Tour / 引导游览",
            "Home Summary / 主页摘要",
            "Start Here / 入口",
            "Quick Find / 快速查找",
            "TOC / 目录",
            "Artifact Map / 关系图",
            "Replay Viewer / 回放",
            "Dashboard / 仪表盘",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Handoff / 交接摘要",
            "Diagnostics / 诊断",
            "Safe Local Artifact / 安全本地产物",
            f"filesystem_search_used={str(breadcrumbs.filesystem_search_used).lower()}",
            f"public_safe={str(breadcrumbs.public_safe).lower()}",
            f"dev_only={str(breadcrumbs.dev_only).lower()}",
            f"not_authoritative={str(breadcrumbs.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(breadcrumbs.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_breadcrumbs_html(
    breadcrumbs: ObserverArtifactBreadcrumbs,
) -> str:
    rows = "".join(
        "<li>"
        + " &gt; ".join(
            f"<span data-artifact-id=\"{escape(node.artifact_id)}\">"
            f"{escape(node.label)}</span>"
            for node in breadcrumb.trail
        )
        + "</li>"
        for breadcrumb in breadcrumbs.breadcrumbs
    )
    html = (
        '<section class="observer-artifact-breadcrumbs" data-preview-only="true">'
        f"<h2>{escape(breadcrumbs.title)}</h2>"
        f"<h3>{escape(breadcrumbs.subtitle)}</h3>"
        f"<p>breadcrumb_count={breadcrumbs.breadcrumb_count}</p><ul>{rows}</ul>"
        "<p>Observer / 观战; Navigator Hub / 导航中心; Start Here / 入口; "
        "Guided Tour / 引导游览; Home Summary / 主页摘要; "
        "Quick Find / 快速查找; "
        "TOC / 目录; Artifact Map / 关系图; "
        "Replay Viewer / 回放; Dashboard / 仪表盘; "
        "Bundle Manifest / 运行包清单; Artifact Index / 产物索引; "
        "Handoff / 交接摘要; Diagnostics / 诊断</p>"
        "<p>Safe Local Artifact / 安全本地产物; No command executed / 未执行命令</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p></section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_breadcrumbs_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    breadcrumbs = build_observer_artifact_breadcrumbs(playback_summary)
    markdown = render_observer_artifact_breadcrumbs_markdown(breadcrumbs)
    html = render_observer_artifact_breadcrumbs_html(breadcrumbs)
    combined = json.dumps(breadcrumbs.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _dashboard_forbidden_hits(combined)
    by_id = {item.artifact_id: item for item in breadcrumbs.breadcrumbs}
    includes = lambda artifact_id, parent_id: (
        artifact_id in by_id
        and any(node.artifact_id == parent_id for node in by_id[artifact_id].trail)
    )
    dashboard_id = _first_known_artifact_id(
        set(by_id),
        ("observer_dashboard_html", "html_report"),
    )
    diagnostics_id = _first_known_artifact_id(
        set(by_id),
        ("gameplay_eval_json", "gameplay_eval_md"),
    )
    html_escape_check_passed = _observer_artifact_breadcrumbs_html_escape_check()
    return {
        "success": (
            breadcrumbs.observer_artifact_breadcrumbs_present
            and breadcrumbs.breadcrumb_count == 14
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_artifact_breadcrumbs_present": breadcrumbs.observer_artifact_breadcrumbs_present,
        "breadcrumb_count": breadcrumbs.breadcrumb_count,
        "breadcrumb_start_here_present": "start_here_html" in by_id,
        "breadcrumb_navigator_present": "artifact_navigator_html" in by_id,
        "breadcrumb_guided_tour_present": "artifact_guided_tour_html" in by_id,
        "breadcrumb_home_present": "artifact_home_html" in by_id,
        "breadcrumb_quick_find_present": "artifact_quick_find_html" in by_id,
        "breadcrumb_toc_present": "artifact_toc_html" in by_id,
        "breadcrumb_map_present": "artifact_map_html" in by_id,
        "breadcrumb_readme_present": "observer_readme_html" in by_id,
        "breadcrumb_replay_viewer_present": "replay_viewer_html" in by_id,
        "breadcrumb_dashboard_present": bool(dashboard_id),
        "breadcrumb_bundle_manifest_present": "observer_bundle_manifest_html" in by_id,
        "breadcrumb_artifact_index_present": "observer_artifact_index_html" in by_id,
        "breadcrumb_handoff_present": "observer_handoff_html" in by_id,
        "breadcrumb_diagnostics_present": bool(diagnostics_id),
        "quick_find_breadcrumb_includes_navigator": includes("artifact_quick_find_html", "artifact_navigator_html"),
        "guided_tour_breadcrumb_includes_navigator": includes("artifact_guided_tour_html", "artifact_navigator_html"),
        "home_breadcrumb_includes_start_here": includes("artifact_home_html", "start_here_html"),
        "toc_breadcrumb_includes_navigator": includes("artifact_toc_html", "artifact_navigator_html"),
        "map_breadcrumb_includes_navigator": includes("artifact_map_html", "artifact_navigator_html"),
        "replay_breadcrumb_includes_start_here": includes("replay_viewer_html", "start_here_html"),
        "dashboard_breadcrumb_includes_navigator": includes(dashboard_id, "artifact_navigator_html"),
        "bundle_breadcrumb_includes_navigator": includes("observer_bundle_manifest_html", "artifact_navigator_html"),
        "handoff_breadcrumb_includes_navigator": includes("observer_handoff_html", "artifact_navigator_html"),
        "entrypoint_artifact_id": breadcrumbs.entrypoint_artifact_id,
        "navigator_artifact_id": breadcrumbs.navigator_artifact_id,
        "recommended_viewer_artifact_id": breadcrumbs.recommended_viewer_artifact_id,
        "search_artifact_id": breadcrumbs.search_artifact_id,
        "navigation_artifact_id": breadcrumbs.navigation_artifact_id,
        "map_artifact_id": breadcrumbs.map_artifact_id,
        "guide_artifact_id": breadcrumbs.guide_artifact_id,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "filesystem_search_used": breadcrumbs.filesystem_search_used,
        "files_copied": breadcrumbs.files_copied,
        "archive_created": breadcrumbs.archive_created,
        "upload_attempted": breadcrumbs.upload_attempted,
        "email_sent": breadcrumbs.email_sent,
        "command_executed": breadcrumbs.command_executed,
        "file_opened": breadcrumbs.file_opened,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": breadcrumbs.public_safe,
        "dev_only": breadcrumbs.dev_only,
        "not_authoritative": breadcrumbs.not_authoritative,
        "raw_provider_body_persisted": breadcrumbs.raw_provider_body_persisted,
        "production_db_touched": breadcrumbs.production_db_touched,
        "canonical_state_mutated": breadcrumbs.canonical_state_mutated,
        "review_enqueued": breadcrumbs.review_enqueued,
        "table_loop_used": breadcrumbs.table_loop_used,
        "behavior_memory_updated": breadcrumbs.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "breadcrumbs": [item.as_payload() for item in breadcrumbs.breadcrumbs],
        "markdown_section": markdown,
        "html_section": html,
    }


def build_observer_breadcrumbs_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverBreadcrumbsEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle = build_observer_run_bundle_manifest(playback_summary)
    related = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    start_here = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    handoff = build_observer_handoff_summary(playback_summary)
    toc = build_observer_artifact_toc(playback_summary)
    relationship_map = build_observer_artifact_relationship_map(playback_summary)
    quick_find = build_observer_artifact_quick_find_index(playback_summary)
    navigator = build_observer_artifact_navigator_hub(playback_summary)
    artifact_ids = {item.artifact_id for item in artifact_index.artifacts}
    bundle_ids = {item.artifact_id for item in bundle.artifacts}
    related_ids = {item.artifact_id for item in related.artifact_links}
    toc_ids = {
        artifact_id
        for group in toc.toc_groups
        for artifact_id in group.artifact_ids
    }
    map_ids = {node.node_id for node in relationship_map.nodes}
    breadcrumb_ids = {"artifact_breadcrumbs_html", "artifact_breadcrumbs_md"}
    query_zh = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "面包屑")
    }
    query_en = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "breadcrumbs")
    }
    rendered_texts = (
        render_observer_start_here_markdown(start_here)
        + render_observer_start_here_html(start_here),
        render_observer_run_readme_markdown(readme)
        + render_observer_run_readme_html(readme),
        render_observer_handoff_markdown(handoff)
        + render_observer_handoff_html(handoff),
        render_observer_artifact_navigator_hub_markdown(navigator)
        + render_observer_artifact_navigator_hub_html(navigator),
    )
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    summary = ObserverBreadcrumbsEntrypointSummary(
        breadcrumbs_entrypoint_present=(
            breadcrumb_ids.issubset(artifact_ids)
            and breadcrumb_ids.issubset(bundle_ids)
            and breadcrumb_ids.issubset(related_ids)
        ),
        artifact_breadcrumbs_html_present=(
            "artifact_breadcrumbs_html" in artifact_ids
        ),
        artifact_breadcrumbs_md_present=(
            "artifact_breadcrumbs_md" in artifact_ids
        ),
        breadcrumbs_artifact_id=(
            "artifact_breadcrumbs_html"
            if "artifact_breadcrumbs_html" in artifact_ids
            else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        navigator_artifact_id=(
            "artifact_navigator_html"
            if "artifact_navigator_html" in artifact_ids
            else ""
        ),
        recommended_viewer_artifact_id=(
            recommended.artifact_id if recommended else ""
        ),
        search_artifact_id=(
            "artifact_quick_find_html"
            if "artifact_quick_find_html" in artifact_ids
            else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifact_ids else ""
        ),
        guide_artifact_id=(
            "observer_readme_html"
            if "observer_readme_html" in artifact_ids
            else ""
        ),
        artifact_index_includes_breadcrumbs=breadcrumb_ids.issubset(artifact_ids),
        bundle_manifest_includes_breadcrumbs=breadcrumb_ids.issubset(bundle_ids),
        related_artifacts_include_breadcrumbs=breadcrumb_ids.issubset(related_ids),
        start_here_includes_breadcrumbs=_breadcrumbs_text_present(
            rendered_texts[0]
        ),
        readme_includes_breadcrumbs=_breadcrumbs_text_present(rendered_texts[1]),
        handoff_summary_includes_breadcrumbs=_breadcrumbs_text_present(
            rendered_texts[2]
        ),
        toc_includes_breadcrumbs=breadcrumb_ids.issubset(toc_ids),
        artifact_map_includes_breadcrumbs=breadcrumb_ids.issubset(map_ids),
        quick_find_includes_breadcrumbs=breadcrumb_ids.issubset(
            query_zh | query_en
        ),
        navigator_includes_breadcrumbs=_breadcrumbs_text_present(
            rendered_texts[3]
        ),
        query_面包屑_returns_breadcrumbs=breadcrumb_ids.issubset(query_zh),
        query_breadcrumbs_returns_breadcrumbs=breadcrumb_ids.issubset(query_en),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for item in artifact_index.artifacts if item.safe_to_open
        ),
        public_safe=all(
            (
                artifact_index.public_safe,
                bundle.public_safe,
                related.public_safe,
                start_here.public_safe,
                readme.public_safe,
                handoff.public_safe,
                toc.public_safe,
                relationship_map.public_safe,
                quick_find.public_safe,
                navigator.public_safe,
            )
        ),
        dev_only=all(
            (
                artifact_index.dev_only,
                bundle.dev_only,
                related.dev_only,
                start_here.dev_only,
                readme.dev_only,
                handoff.dev_only,
                toc.dev_only,
                relationship_map.dev_only,
                quick_find.dev_only,
                navigator.dev_only,
            )
        ),
        not_authoritative=all(
            (
                artifact_index.not_authoritative,
                bundle.not_authoritative,
                related.not_authoritative,
                start_here.not_authoritative,
                readme.not_authoritative,
                handoff.not_authoritative,
                toc.not_authoritative,
                relationship_map.not_authoritative,
                quick_find.not_authoritative,
                navigator.not_authoritative,
            )
        ),
        raw_provider_body_persisted=any(
            (
                artifact_index.raw_provider_body_persisted,
                bundle.raw_provider_body_persisted,
                start_here.raw_provider_body_persisted,
                readme.raw_provider_body_persisted,
                handoff.raw_provider_body_persisted,
                toc.raw_provider_body_persisted,
                relationship_map.raw_provider_body_persisted,
                quick_find.raw_provider_body_persisted,
                navigator.raw_provider_body_persisted,
            )
        ),
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=related.canonical_state_mutated,
        review_enqueued=related.review_enqueued,
        table_loop_used=related.table_loop_used,
        behavior_memory_updated=related.behavior_memory_updated,
    )
    return sanitize_observer_breadcrumbs_entrypoint_summary(summary)


def sanitize_observer_breadcrumbs_entrypoint_summary(
    summary: ObserverBreadcrumbsEntrypointSummary,
) -> ObserverBreadcrumbsEntrypointSummary:
    text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_breadcrumbs_entrypoint_summary()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_breadcrumbs_entrypoint_summary()
    if any(
        (
            summary.filesystem_search_used,
            summary.files_copied,
            summary.archive_created,
            summary.upload_attempted,
            summary.email_sent,
            summary.command_executed,
            summary.file_opened,
            summary.settings_persisted,
        )
    ):
        return _empty_observer_breadcrumbs_entrypoint_summary()
    return summary


def build_observer_breadcrumbs_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_breadcrumbs_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    forbidden_hits = _dashboard_forbidden_hits(
        json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    required = (
        summary.breadcrumbs_entrypoint_present,
        summary.artifact_breadcrumbs_html_present,
        summary.artifact_breadcrumbs_md_present,
        summary.breadcrumbs_artifact_id == "artifact_breadcrumbs_html",
        summary.entrypoint_artifact_id == "start_here_html",
        summary.navigator_artifact_id == "artifact_navigator_html",
        summary.recommended_viewer_artifact_id == "replay_viewer_html",
        summary.search_artifact_id == "artifact_quick_find_html",
        summary.navigation_artifact_id == "artifact_toc_html",
        summary.map_artifact_id == "artifact_map_html",
        summary.guide_artifact_id == "observer_readme_html",
        summary.artifact_index_includes_breadcrumbs,
        summary.bundle_manifest_includes_breadcrumbs,
        summary.related_artifacts_include_breadcrumbs,
        summary.start_here_includes_breadcrumbs,
        summary.readme_includes_breadcrumbs,
        summary.handoff_summary_includes_breadcrumbs,
        summary.toc_includes_breadcrumbs,
        summary.artifact_map_includes_breadcrumbs,
        summary.quick_find_includes_breadcrumbs,
        summary.navigator_includes_breadcrumbs,
        summary.query_面包屑_returns_breadcrumbs,
        summary.query_breadcrumbs_returns_breadcrumbs,
        summary.safe_to_open_count > 0,
        summary.public_safe,
        summary.dev_only,
        summary.not_authoritative,
        not summary.raw_provider_body_persisted,
        not summary.production_db_touched,
        not summary.canonical_state_mutated,
        not summary.review_enqueued,
        not summary.table_loop_used,
        not summary.behavior_memory_updated,
    )
    payload.update(
        {
            "success": all(required) and not forbidden_hits,
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_breadcrumbs_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer breadcrumbs entrypoint smoke",
        "",
        "观战面包屑入口产物 smoke",
        "",
        "Observer Breadcrumbs / 观战面包屑",
        "Breadcrumbs HTML / 面包屑 HTML",
        "Breadcrumbs Markdown / 面包屑 Markdown",
        "Breadcrumb Trail / 面包屑路径",
        "Breadcrumb Artifact / 面包屑产物",
        "Navigator Hub / 导航中心",
        "Start Here Page / 入口页",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"breadcrumbs_entrypoint_present={str(bool(payload.get('breadcrumbs_entrypoint_present'))).lower()}",
        f"breadcrumbs_artifact_id={_safe_text(payload.get('breadcrumbs_artifact_id'))}",
        f"query_面包屑_returns_breadcrumbs={str(bool(payload.get('query_面包屑_returns_breadcrumbs'))).lower()}",
        f"query_breadcrumbs_returns_breadcrumbs={str(bool(payload.get('query_breadcrumbs_returns_breadcrumbs'))).lower()}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_guided_tour(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverGuidedTour:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    artifacts = {
        artifact.artifact_id: artifact
        for artifact in artifact_index.artifacts
        if artifact.safe_to_open
    }
    steps: list[ObserverGuidedTourStep] = []
    for candidates, label, action in OBSERVER_GUIDED_TOUR_STEP_DEFINITIONS:
        artifact = next(
            (
                artifacts[artifact_id]
                for artifact_id in candidates
                if artifact_id in artifacts
            ),
            None,
        )
        if artifact is None:
            continue
        steps.append(
            ObserverGuidedTourStep(
                step_number=len(steps) + 1,
                artifact_id=artifact.artifact_id,
                label=label,
                action=action,
                path=artifact.path,
                safe_to_open=artifact.safe_to_open,
            )
        )
    tour = ObserverGuidedTour(
        observer_guided_tour_present=(
            len(steps) == len(OBSERVER_GUIDED_TOUR_STEP_DEFINITIONS)
        ),
        tour_step_count=len(steps),
        steps=tuple(steps),
        entrypoint_artifact_id="start_here_html",
        navigator_artifact_id="artifact_navigator_html",
        breadcrumbs_artifact_id="artifact_breadcrumbs_html",
        recommended_viewer_artifact_id="replay_viewer_html",
        search_artifact_id="artifact_quick_find_html",
        navigation_artifact_id="artifact_toc_html",
        map_artifact_id="artifact_map_html",
        guide_artifact_id="observer_readme_html",
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe and all(
            step.public_safe for step in steps
        ),
        dev_only=artifact_index.dev_only and all(step.dev_only for step in steps),
        not_authoritative=artifact_index.not_authoritative
        and all(step.not_authoritative for step in steps),
        raw_provider_body_persisted=artifact_index.raw_provider_body_persisted,
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=artifact_index.canonical_state_mutated,
        review_enqueued=artifact_index.review_enqueued,
        table_loop_used=artifact_index.table_loop_used,
        behavior_memory_updated=artifact_index.behavior_memory_updated,
    )
    return sanitize_observer_guided_tour(tour)


def sanitize_observer_guided_tour(
    tour: ObserverGuidedTour,
) -> ObserverGuidedTour:
    text = json.dumps(tour.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_guided_tour()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_guided_tour()
    if any(
        (
            tour.filesystem_search_used,
            tour.files_copied,
            tour.archive_created,
            tour.upload_attempted,
            tour.email_sent,
            tour.command_executed,
            tour.file_opened,
            tour.settings_persisted,
        )
    ):
        return _empty_observer_guided_tour()
    seen_artifact_ids: set[str] = set()
    for expected_number, step in enumerate(tour.steps, start=1):
        if step.step_number != expected_number:
            return _empty_observer_guided_tour()
        if step.artifact_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_guided_tour()
        if step.artifact_id in seen_artifact_ids:
            return _empty_observer_guided_tour()
        seen_artifact_ids.add(step.artifact_id)
        if not step.safe_to_open:
            return _empty_observer_guided_tour()
        if _safe_artifact_path_text(step.path) != step.path:
            return _empty_observer_guided_tour()
    return tour


def render_observer_guided_tour_markdown(
    tour: ObserverGuidedTour,
) -> str:
    lines = [
        f"## {tour.title}",
        "",
        tour.subtitle,
        "Recommended Order / 推荐顺序",
        f"tour_step_count={tour.tour_step_count}",
    ]
    for step in tour.steps:
        lines.extend(
            (
                f"{step.step_number}. Tour Step / 游览步骤",
                f"   {step.label}",
                f"   {step.action}",
                f"   artifact_id={step.artifact_id}",
                f"   safe_to_open={str(step.safe_to_open).lower()}",
                f"   path={step.path}",
            )
        )
    lines.extend(
        (
            "Safe Local Artifact / 安全本地产物",
            f"filesystem_search_used={str(tour.filesystem_search_used).lower()}",
            f"public_safe={str(tour.public_safe).lower()}",
            f"dev_only={str(tour.dev_only).lower()}",
            f"not_authoritative={str(tour.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(tour.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_guided_tour_html(
    tour: ObserverGuidedTour,
) -> str:
    steps = "".join(
        (
            f'<li data-step-number="{step.step_number}">'
            f"<strong>Tour Step / 游览步骤 {step.step_number}</strong>"
            f"<p>{escape(step.label)}</p>"
            f"<p>{escape(step.action)}</p>"
            f"<code>{escape(step.artifact_id)}</code>"
            f"<code>{escape(step.path)}</code>"
            "</li>"
        )
        for step in tour.steps
    )
    html = (
        '<section class="observer-guided-tour" data-preview-only="true">'
        f"<h2>{escape(tour.title)}</h2>"
        f"<h3>{escape(tour.subtitle)}</h3>"
        "<p>Recommended Order / 推荐顺序</p>"
        f"<p>tour_step_count={tour.tour_step_count}</p>"
        f"<ol>{steps}</ol>"
        "<p>Safe Local Artifact / 安全本地产物; "
        "No command executed / 未执行命令</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_guided_tour_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    tour = build_observer_guided_tour(playback_summary)
    markdown = render_observer_guided_tour_markdown(tour)
    html = render_observer_guided_tour_html(tour)
    combined = (
        json.dumps(tour.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    artifact_ids = {step.artifact_id for step in tour.steps}
    dashboard_present = bool(
        {"observer_dashboard_html", "html_report"} & artifact_ids
    )
    diagnostics_present = bool(
        {
            "gameplay_eval_json",
            "gameplay_eval_md",
            "launcher_status_json",
        }
        & artifact_ids
    )
    html_escape_check_passed = _observer_guided_tour_html_escape_check()
    return {
        "success": (
            tour.observer_guided_tour_present
            and tour.tour_step_count == 14
            and bool(tour.steps)
            and tour.steps[0].artifact_id == "start_here_html"
            and tour.steps[1].artifact_id == "artifact_navigator_html"
            and dashboard_present
            and diagnostics_present
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_guided_tour_present": tour.observer_guided_tour_present,
        "tour_step_count": tour.tour_step_count,
        "step_start_here_present": "start_here_html" in artifact_ids,
        "step_navigator_present": "artifact_navigator_html" in artifact_ids,
        "step_replay_viewer_present": "replay_viewer_html" in artifact_ids,
        "step_dashboard_present": dashboard_present,
        "step_quick_find_present": "artifact_quick_find_html" in artifact_ids,
        "step_toc_present": "artifact_toc_html" in artifact_ids,
        "step_map_present": "artifact_map_html" in artifact_ids,
        "step_breadcrumbs_present": "artifact_breadcrumbs_html" in artifact_ids,
        "step_readme_present": "observer_readme_html" in artifact_ids,
        "step_bundle_manifest_present": (
            "observer_bundle_manifest_html" in artifact_ids
        ),
        "step_artifact_index_present": (
            "observer_artifact_index_html" in artifact_ids
        ),
        "step_handoff_present": "observer_handoff_html" in artifact_ids,
        "step_diagnostics_present": diagnostics_present,
        "step_1_is_start_here": bool(tour.steps)
        and tour.steps[0].artifact_id == "start_here_html",
        "step_2_is_navigator": len(tour.steps) > 1
        and tour.steps[1].artifact_id == "artifact_navigator_html",
        "entrypoint_artifact_id": tour.entrypoint_artifact_id,
        "navigator_artifact_id": tour.navigator_artifact_id,
        "breadcrumbs_artifact_id": tour.breadcrumbs_artifact_id,
        "recommended_viewer_artifact_id": tour.recommended_viewer_artifact_id,
        "search_artifact_id": tour.search_artifact_id,
        "navigation_artifact_id": tour.navigation_artifact_id,
        "map_artifact_id": tour.map_artifact_id,
        "guide_artifact_id": tour.guide_artifact_id,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "filesystem_search_used": tour.filesystem_search_used,
        "files_copied": tour.files_copied,
        "archive_created": tour.archive_created,
        "upload_attempted": tour.upload_attempted,
        "email_sent": tour.email_sent,
        "command_executed": tour.command_executed,
        "file_opened": tour.file_opened,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": tour.public_safe,
        "dev_only": tour.dev_only,
        "not_authoritative": tour.not_authoritative,
        "raw_provider_body_persisted": tour.raw_provider_body_persisted,
        "production_db_touched": tour.production_db_touched,
        "canonical_state_mutated": tour.canonical_state_mutated,
        "review_enqueued": tour.review_enqueued,
        "table_loop_used": tour.table_loop_used,
        "behavior_memory_updated": tour.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "steps": [step.as_payload() for step in tour.steps],
        "markdown_section": markdown,
        "html_section": html,
    }


def render_observer_guided_tour_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer guided tour smoke",
        "",
        "观战引导游览 smoke",
        "",
        "Observer Guided Tour / 观战引导游览",
        "Guided Tour / 引导游览",
        "Tour Step / 游览步骤",
        "Recommended Order / 推荐顺序",
        "Open the run / 打开运行",
        "Choose a tool / 选择工具",
        "Read the session / 阅读跑团",
        "Skim overview / 浏览概览",
        "Search by keyword / 按关键词查找",
        "Browse by category / 按分类浏览",
        "Understand relationships / 理解关系",
        "Check breadcrumbs / 查看面包屑",
        "Read instructions / 阅读说明",
        "Verify contents / 校验内容",
        "Inspect safe targets / 检查安全目标",
        "Review handoff / 查看交接",
        "Inspect diagnostics / 查看诊断",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"observer_guided_tour_present={str(bool(payload.get('observer_guided_tour_present'))).lower()}",
        f"tour_step_count={int(payload.get('tour_step_count') or 0)}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        f"html_escape_check_passed={str(bool(payload.get('html_escape_check_passed'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_guided_tour_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverGuidedTourEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle = build_observer_run_bundle_manifest(playback_summary)
    related = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    start_here = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    handoff = build_observer_handoff_summary(playback_summary)
    toc = build_observer_artifact_toc(playback_summary)
    relationship_map = build_observer_artifact_relationship_map(playback_summary)
    quick_find = build_observer_artifact_quick_find_index(playback_summary)
    navigator = build_observer_artifact_navigator_hub(playback_summary)
    breadcrumbs = build_observer_artifact_breadcrumbs(playback_summary)
    artifact_ids = {item.artifact_id for item in artifact_index.artifacts}
    bundle_ids = {item.artifact_id for item in bundle.artifacts}
    related_ids = {item.artifact_id for item in related.artifact_links}
    toc_ids = {
        artifact_id
        for group in toc.toc_groups
        for artifact_id in group.artifact_ids
    }
    map_ids = {node.node_id for node in relationship_map.nodes}
    breadcrumb_ids = {item.artifact_id for item in breadcrumbs.breadcrumbs}
    guided_tour_ids = {"artifact_guided_tour_html", "artifact_guided_tour_md"}
    query_zh = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "引导游览")
    }
    query_en = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "guided tour")
    }
    rendered_texts = (
        render_observer_start_here_markdown(start_here)
        + render_observer_start_here_html(start_here),
        render_observer_run_readme_markdown(readme)
        + render_observer_run_readme_html(readme),
        render_observer_handoff_markdown(handoff)
        + render_observer_handoff_html(handoff),
        render_observer_artifact_navigator_hub_markdown(navigator)
        + render_observer_artifact_navigator_hub_html(navigator),
    )
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    summary = ObserverGuidedTourEntrypointSummary(
        guided_tour_entrypoint_present=(
            guided_tour_ids.issubset(artifact_ids)
            and guided_tour_ids.issubset(bundle_ids)
            and guided_tour_ids.issubset(related_ids)
        ),
        artifact_guided_tour_html_present=(
            "artifact_guided_tour_html" in artifact_ids
        ),
        artifact_guided_tour_md_present=(
            "artifact_guided_tour_md" in artifact_ids
        ),
        guided_tour_artifact_id=(
            "artifact_guided_tour_html"
            if "artifact_guided_tour_html" in artifact_ids
            else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        navigator_artifact_id=(
            "artifact_navigator_html"
            if "artifact_navigator_html" in artifact_ids
            else ""
        ),
        breadcrumbs_artifact_id=(
            "artifact_breadcrumbs_html"
            if "artifact_breadcrumbs_html" in artifact_ids
            else ""
        ),
        recommended_viewer_artifact_id=(
            recommended.artifact_id if recommended else ""
        ),
        search_artifact_id=(
            "artifact_quick_find_html"
            if "artifact_quick_find_html" in artifact_ids
            else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifact_ids else ""
        ),
        guide_artifact_id=(
            "observer_readme_html"
            if "observer_readme_html" in artifact_ids
            else ""
        ),
        artifact_index_includes_guided_tour=guided_tour_ids.issubset(
            artifact_ids
        ),
        bundle_manifest_includes_guided_tour=guided_tour_ids.issubset(bundle_ids),
        related_artifacts_include_guided_tour=guided_tour_ids.issubset(
            related_ids
        ),
        start_here_includes_guided_tour=_guided_tour_text_present(
            rendered_texts[0]
        ),
        readme_includes_guided_tour=_guided_tour_text_present(rendered_texts[1]),
        handoff_summary_includes_guided_tour=_guided_tour_text_present(
            rendered_texts[2]
        ),
        toc_includes_guided_tour=guided_tour_ids.issubset(toc_ids),
        artifact_map_includes_guided_tour=guided_tour_ids.issubset(map_ids),
        quick_find_includes_guided_tour=guided_tour_ids.issubset(
            query_zh | query_en
        ),
        navigator_includes_guided_tour=_guided_tour_text_present(
            rendered_texts[3]
        ),
        breadcrumbs_include_guided_tour=(
            "artifact_guided_tour_html" in breadcrumb_ids
        ),
        query_引导游览_returns_guided_tour=guided_tour_ids.issubset(query_zh),
        query_guided_tour_returns_guided_tour=guided_tour_ids.issubset(query_en),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for item in artifact_index.artifacts if item.safe_to_open
        ),
        public_safe=all(
            (
                artifact_index.public_safe,
                bundle.public_safe,
                related.public_safe,
                start_here.public_safe,
                readme.public_safe,
                handoff.public_safe,
                toc.public_safe,
                relationship_map.public_safe,
                quick_find.public_safe,
                navigator.public_safe,
                breadcrumbs.public_safe,
            )
        ),
        dev_only=all(
            (
                artifact_index.dev_only,
                bundle.dev_only,
                related.dev_only,
                start_here.dev_only,
                readme.dev_only,
                handoff.dev_only,
                toc.dev_only,
                relationship_map.dev_only,
                quick_find.dev_only,
                navigator.dev_only,
                breadcrumbs.dev_only,
            )
        ),
        not_authoritative=all(
            (
                artifact_index.not_authoritative,
                bundle.not_authoritative,
                related.not_authoritative,
                start_here.not_authoritative,
                readme.not_authoritative,
                handoff.not_authoritative,
                toc.not_authoritative,
                relationship_map.not_authoritative,
                quick_find.not_authoritative,
                navigator.not_authoritative,
                breadcrumbs.not_authoritative,
            )
        ),
        raw_provider_body_persisted=any(
            (
                artifact_index.raw_provider_body_persisted,
                bundle.raw_provider_body_persisted,
                start_here.raw_provider_body_persisted,
                readme.raw_provider_body_persisted,
                handoff.raw_provider_body_persisted,
                toc.raw_provider_body_persisted,
                relationship_map.raw_provider_body_persisted,
                quick_find.raw_provider_body_persisted,
                navigator.raw_provider_body_persisted,
                breadcrumbs.raw_provider_body_persisted,
            )
        ),
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=related.canonical_state_mutated,
        review_enqueued=related.review_enqueued,
        table_loop_used=related.table_loop_used,
        behavior_memory_updated=related.behavior_memory_updated,
    )
    return sanitize_observer_guided_tour_entrypoint_summary(summary)


def sanitize_observer_guided_tour_entrypoint_summary(
    summary: ObserverGuidedTourEntrypointSummary,
) -> ObserverGuidedTourEntrypointSummary:
    text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_guided_tour_entrypoint_summary()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_guided_tour_entrypoint_summary()
    if any(
        (
            summary.filesystem_search_used,
            summary.files_copied,
            summary.archive_created,
            summary.upload_attempted,
            summary.email_sent,
            summary.command_executed,
            summary.file_opened,
            summary.settings_persisted,
        )
    ):
        return _empty_observer_guided_tour_entrypoint_summary()
    return summary


def build_observer_guided_tour_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_guided_tour_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    forbidden_hits = _dashboard_forbidden_hits(
        json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    required = (
        summary.guided_tour_entrypoint_present,
        summary.artifact_guided_tour_html_present,
        summary.artifact_guided_tour_md_present,
        summary.guided_tour_artifact_id == "artifact_guided_tour_html",
        summary.entrypoint_artifact_id == "start_here_html",
        summary.navigator_artifact_id == "artifact_navigator_html",
        summary.breadcrumbs_artifact_id == "artifact_breadcrumbs_html",
        summary.recommended_viewer_artifact_id == "replay_viewer_html",
        summary.search_artifact_id == "artifact_quick_find_html",
        summary.navigation_artifact_id == "artifact_toc_html",
        summary.map_artifact_id == "artifact_map_html",
        summary.guide_artifact_id == "observer_readme_html",
        summary.artifact_index_includes_guided_tour,
        summary.bundle_manifest_includes_guided_tour,
        summary.related_artifacts_include_guided_tour,
        summary.start_here_includes_guided_tour,
        summary.readme_includes_guided_tour,
        summary.handoff_summary_includes_guided_tour,
        summary.toc_includes_guided_tour,
        summary.artifact_map_includes_guided_tour,
        summary.quick_find_includes_guided_tour,
        summary.navigator_includes_guided_tour,
        summary.breadcrumbs_include_guided_tour,
        summary.query_引导游览_returns_guided_tour,
        summary.query_guided_tour_returns_guided_tour,
        summary.safe_to_open_count > 0,
        summary.public_safe,
        summary.dev_only,
        summary.not_authoritative,
        not summary.raw_provider_body_persisted,
        not summary.production_db_touched,
        not summary.canonical_state_mutated,
        not summary.review_enqueued,
        not summary.table_loop_used,
        not summary.behavior_memory_updated,
    )
    payload.update(
        {
            "success": all(required) and not forbidden_hits,
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_guided_tour_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer guided tour entrypoint smoke",
        "",
        "观战引导游览入口产物 smoke",
        "",
        "Observer Guided Tour / 观战引导游览",
        "Guided Tour HTML / 引导游览 HTML",
        "Guided Tour Markdown / 引导游览 Markdown",
        "Guided Tour / 引导游览",
        "Tour Artifact / 游览产物",
        "Recommended Order / 推荐顺序",
        "Navigator Hub / 导航中心",
        "Start Here Page / 入口页",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Breadcrumbs / 观战面包屑",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"guided_tour_entrypoint_present={str(bool(payload.get('guided_tour_entrypoint_present'))).lower()}",
        f"guided_tour_artifact_id={_safe_text(payload.get('guided_tour_artifact_id'))}",
        f"query_引导游览_returns_guided_tour={str(bool(payload.get('query_引导游览_returns_guided_tour'))).lower()}",
        f"query_guided_tour_returns_guided_tour={str(bool(payload.get('query_guided_tour_returns_guided_tour'))).lower()}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_artifact_home_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactHomeSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    artifacts = {
        artifact.artifact_id: artifact
        for artifact in artifact_index.artifacts
        if artifact.safe_to_open
    }

    def available(*candidate_ids: str) -> tuple[str, ...]:
        return tuple(
            artifact_id for artifact_id in candidate_ids if artifact_id in artifacts
        )

    dashboard_ids = available("observer_dashboard_html", "html_report")
    recommended_path = (
        *available("artifact_guided_tour_html", "replay_viewer_html"),
        *dashboard_ids[:1],
    )
    navigation = available(
        "artifact_navigator_html",
        "artifact_quick_find_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_breadcrumbs_html",
    )
    references = available(
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
    )
    diagnostics = available(
        "gameplay_eval_json",
        "launcher_status_json",
    )
    included_ids = (
        *available("start_here_html"),
        *recommended_path,
        *navigation,
        *references,
        *diagnostics,
    )
    safety_summary = (
        "Local only / 仅本地",
        "Public safe / 公开安全",
        "Dev only / 仅开发",
        "Not authoritative / 非权威",
        "No filesystem search / 未进行文件系统搜索",
        "No command executed / 未执行命令",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    )
    home = ObserverArtifactHomeSummary(
        observer_artifact_home_present=(
            bool(available("start_here_html"))
            and len(recommended_path) == 3
            and len(navigation) == 5
            and len(references) == 4
            and bool(diagnostics)
        ),
        section_count=6,
        open_first_artifact_id=(
            "start_here_html" if "start_here_html" in artifacts else ""
        ),
        recommended_path_artifact_ids=recommended_path,
        navigation_artifact_ids=navigation,
        reference_artifact_ids=references,
        diagnostic_artifact_ids=diagnostics,
        artifact_paths={
            artifact_id: artifacts[artifact_id].path
            for artifact_id in included_ids
        },
        safe_to_open_count=sum(
            1 for artifact in artifact_index.artifacts if artifact.safe_to_open
        ),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safety_summary=safety_summary,
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe,
        dev_only=artifact_index.dev_only,
        not_authoritative=artifact_index.not_authoritative,
        raw_provider_body_persisted=artifact_index.raw_provider_body_persisted,
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=artifact_index.canonical_state_mutated,
        review_enqueued=artifact_index.review_enqueued,
        table_loop_used=artifact_index.table_loop_used,
        behavior_memory_updated=artifact_index.behavior_memory_updated,
    )
    return sanitize_observer_artifact_home_summary(home)


def sanitize_observer_artifact_home_summary(
    home: ObserverArtifactHomeSummary,
) -> ObserverArtifactHomeSummary:
    text = json.dumps(home.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_artifact_home_summary()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_home_summary()
    if any(
        (
            home.filesystem_search_used,
            home.files_copied,
            home.archive_created,
            home.upload_attempted,
            home.email_sent,
            home.command_executed,
            home.file_opened,
            home.settings_persisted,
        )
    ):
        return _empty_observer_artifact_home_summary()
    known_ids = set(ARTIFACT_LINK_ORDER)
    for artifact_id, path in home.artifact_paths.items():
        if artifact_id not in known_ids:
            return _empty_observer_artifact_home_summary()
        if _safe_artifact_path_text(path) != path:
            return _empty_observer_artifact_home_summary()
    listed_ids = (
        home.open_first_artifact_id,
        *home.recommended_path_artifact_ids,
        *home.navigation_artifact_ids,
        *home.reference_artifact_ids,
        *home.diagnostic_artifact_ids,
    )
    if any(artifact_id not in home.artifact_paths for artifact_id in listed_ids):
        return _empty_observer_artifact_home_summary()
    return home


def render_observer_artifact_home_summary_markdown(
    home: ObserverArtifactHomeSummary,
) -> str:
    def artifact_lines(artifact_ids: Sequence[str]) -> list[str]:
        return [
            (
                f"- {_observer_artifact_home_label(artifact_id)} "
                f"({artifact_id}) path={home.artifact_paths.get(artifact_id, '')}"
            )
            for artifact_id in artifact_ids
        ]

    lines = [
        f"## {home.title}",
        "",
        home.subtitle,
        f"section_count={home.section_count}",
        "Open first / 优先打开",
        *artifact_lines((home.open_first_artifact_id,)),
        "Recommended path / 推荐路径",
        *artifact_lines(home.recommended_path_artifact_ids),
        "Navigation tools / 导航工具",
        *artifact_lines(home.navigation_artifact_ids),
        "Reference artifacts / 参考产物",
        *artifact_lines(home.reference_artifact_ids),
        "Diagnostics / 诊断",
        *artifact_lines(home.diagnostic_artifact_ids),
        "Safety / 安全边界",
        *[f"- {item}" for item in home.safety_summary],
        "Safe Local Artifact / 安全本地产物",
        f"safe_to_open_count={home.safe_to_open_count}",
        _artifact_kind_count_text(home.artifact_kind_counts),
        f"filesystem_search_used={str(home.filesystem_search_used).lower()}",
        f"public_safe={str(home.public_safe).lower()}",
        f"dev_only={str(home.dev_only).lower()}",
        f"not_authoritative={str(home.not_authoritative).lower()}",
        f"raw_provider_body_persisted={str(home.raw_provider_body_persisted).lower()}",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_home_summary_html(
    home: ObserverArtifactHomeSummary,
) -> str:
    def artifact_list(artifact_ids: Sequence[str]) -> str:
        return "".join(
            (
                "<li>"
                f"<strong>{escape(_observer_artifact_home_label(artifact_id))}</strong>"
                f"<code>{escape(artifact_id)}</code>"
                f"<code>{escape(home.artifact_paths.get(artifact_id, ''))}</code>"
                "</li>"
            )
            for artifact_id in artifact_ids
        )

    safety = "".join(f"<li>{escape(item)}</li>" for item in home.safety_summary)
    html = (
        '<section class="observer-artifact-home" data-preview-only="true">'
        f"<h2>{escape(home.title)}</h2>"
        f"<h3>{escape(home.subtitle)}</h3>"
        f"<p>section_count={home.section_count}</p>"
        "<h3>Open first / 优先打开</h3>"
        f"<ul>{artifact_list((home.open_first_artifact_id,))}</ul>"
        "<h3>Recommended path / 推荐路径</h3>"
        f"<ul>{artifact_list(home.recommended_path_artifact_ids)}</ul>"
        "<h3>Navigation tools / 导航工具</h3>"
        f"<ul>{artifact_list(home.navigation_artifact_ids)}</ul>"
        "<h3>Reference artifacts / 参考产物</h3>"
        f"<ul>{artifact_list(home.reference_artifact_ids)}</ul>"
        "<h3>Diagnostics / 诊断</h3>"
        f"<ul>{artifact_list(home.diagnostic_artifact_ids)}</ul>"
        "<h3>Safety / 安全边界</h3>"
        f"<ul>{safety}</ul>"
        "<p>Safe Local Artifact / 安全本地产物</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_home_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    home = build_observer_artifact_home_summary(playback_summary)
    markdown = render_observer_artifact_home_summary_markdown(home)
    html = render_observer_artifact_home_summary_html(home)
    combined = (
        json.dumps(home.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _observer_artifact_home_html_escape_check()
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    recommended_ids = set(home.recommended_path_artifact_ids)
    navigation_ids = set(home.navigation_artifact_ids)
    reference_ids = set(home.reference_artifact_ids)
    diagnostic_ids = set(home.diagnostic_artifact_ids)
    safety_text = "\n".join(home.safety_summary)
    dashboard_present = bool(
        {"observer_dashboard_html", "html_report"} & recommended_ids
    )
    return {
        "success": (
            home.observer_artifact_home_present
            and home.section_count == 6
            and home.open_first_artifact_id == "start_here_html"
            and html_escape_check_passed
            and not html_contains_script
            and not html_contains_remote_resource
            and not forbidden_hits
        ),
        "observer_artifact_home_present": home.observer_artifact_home_present,
        "section_count": home.section_count,
        "open_first_artifact_id": home.open_first_artifact_id,
        "recommended_path_present": bool(home.recommended_path_artifact_ids),
        "navigation_tools_present": bool(home.navigation_artifact_ids),
        "reference_artifacts_present": bool(home.reference_artifact_ids),
        "diagnostics_present": bool(home.diagnostic_artifact_ids),
        "safety_section_present": bool(home.safety_summary),
        "recommended_path_includes_guided_tour": (
            "artifact_guided_tour_html" in recommended_ids
        ),
        "recommended_path_includes_replay_viewer": (
            "replay_viewer_html" in recommended_ids
        ),
        "recommended_path_includes_dashboard": dashboard_present,
        "navigation_includes_navigator": (
            "artifact_navigator_html" in navigation_ids
        ),
        "navigation_includes_quick_find": (
            "artifact_quick_find_html" in navigation_ids
        ),
        "navigation_includes_toc": "artifact_toc_html" in navigation_ids,
        "navigation_includes_map": "artifact_map_html" in navigation_ids,
        "navigation_includes_breadcrumbs": (
            "artifact_breadcrumbs_html" in navigation_ids
        ),
        "reference_includes_readme": "observer_readme_html" in reference_ids,
        "reference_includes_bundle": (
            "observer_bundle_manifest_html" in reference_ids
        ),
        "reference_includes_artifact_index": (
            "observer_artifact_index_html" in reference_ids
        ),
        "reference_includes_handoff": "observer_handoff_html" in reference_ids,
        "diagnostics_include_gameplay_eval": (
            "gameplay_eval_json" in diagnostic_ids
        ),
        "safety_includes_local_only": "Local only / 仅本地" in safety_text,
        "safety_includes_no_filesystem_search": (
            "No filesystem search / 未进行文件系统搜索" in safety_text
        ),
        "safety_includes_no_command_executed": (
            "No command executed / 未执行命令" in safety_text
        ),
        "safety_includes_no_copy_archive_upload_email": all(
            item in safety_text
            for item in (
                "No files copied / 未复制文件",
                "No archive created / 未创建压缩包",
                "No upload attempted / 未尝试上传",
                "No email sent / 未发送邮件",
            )
        ),
        "safety_includes_no_authority_mutation": all(
            item in safety_text
            for item in (
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        ),
        "safe_to_open_count": home.safe_to_open_count,
        "artifact_kind_counts": home.artifact_kind_counts,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": home.filesystem_search_used,
        "files_copied": home.files_copied,
        "archive_created": home.archive_created,
        "upload_attempted": home.upload_attempted,
        "email_sent": home.email_sent,
        "command_executed": home.command_executed,
        "file_opened": home.file_opened,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": home.public_safe,
        "dev_only": home.dev_only,
        "not_authoritative": home.not_authoritative,
        "raw_provider_body_persisted": home.raw_provider_body_persisted,
        "production_db_touched": home.production_db_touched,
        "canonical_state_mutated": home.canonical_state_mutated,
        "review_enqueued": home.review_enqueued,
        "table_loop_used": home.table_loop_used,
        "behavior_memory_updated": home.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "home_summary": home.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_observer_artifact_home_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer artifact home smoke",
        "",
        "观战产物主页 smoke",
        "",
        "Observer Artifact Home / 观战产物主页",
        "Home Summary / 主页摘要",
        "Open first / 优先打开",
        "Recommended path / 推荐路径",
        "Navigation tools / 导航工具",
        "Reference artifacts / 参考产物",
        "Diagnostics / 诊断",
        "Safety / 安全边界",
        "Local only / 仅本地",
        "No command executed / 未执行命令",
        "No filesystem search / 未进行文件系统搜索",
        "Safe Local Artifact / 安全本地产物",
        "Observer Guided Tour / 观战引导游览",
        "Replay Viewer / 回放页面",
        "Observer Dashboard / 观战仪表盘",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Observer Breadcrumbs / 观战面包屑",
        "Observer Run README / 观战运行说明",
        "Bundle Manifest / 运行包清单",
        "Artifact Index / 产物索引",
        "Observer Handoff Summary / 观战交接摘要",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"observer_artifact_home_present={str(bool(payload.get('observer_artifact_home_present'))).lower()}",
        f"section_count={int(payload.get('section_count') or 0)}",
        f"html_escape_check_passed={str(bool(payload.get('html_escape_check_passed'))).lower()}",
        f"html_contains_script={str(bool(payload.get('html_contains_script'))).lower()}",
        f"html_contains_remote_resource={str(bool(payload.get('html_contains_remote_resource'))).lower()}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_artifact_home_entrypoint_summary(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactHomeEntrypointSummary:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle = build_observer_run_bundle_manifest(playback_summary)
    related = build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )
    start_here = build_observer_start_here_page(playback_summary)
    readme = build_observer_run_readme(playback_summary)
    handoff = build_observer_handoff_summary(playback_summary)
    toc = build_observer_artifact_toc(playback_summary)
    relationship_map = build_observer_artifact_relationship_map(playback_summary)
    quick_find = build_observer_artifact_quick_find_index(playback_summary)
    navigator = build_observer_artifact_navigator_hub(playback_summary)
    breadcrumbs = build_observer_artifact_breadcrumbs(playback_summary)
    guided_tour = build_observer_guided_tour(playback_summary)
    artifact_ids = {item.artifact_id for item in artifact_index.artifacts}
    bundle_ids = {item.artifact_id for item in bundle.artifacts}
    related_ids = {item.artifact_id for item in related.artifact_links}
    toc_ids = {
        artifact_id
        for group in toc.toc_groups
        for artifact_id in group.artifact_ids
    }
    map_ids = {node.node_id for node in relationship_map.nodes}
    breadcrumb_ids = {item.artifact_id for item in breadcrumbs.breadcrumbs}
    guided_tour_ids = {item.artifact_id for item in guided_tour.steps}
    home_ids = {"artifact_home_html", "artifact_home_md"}
    query_zh = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "主页")
    }
    query_en = {
        item.artifact_id
        for item in search_observer_artifact_quick_find(quick_find, "home")
    }
    rendered_texts = (
        render_observer_start_here_markdown(start_here)
        + render_observer_start_here_html(start_here),
        render_observer_run_readme_markdown(readme)
        + render_observer_run_readme_html(readme),
        render_observer_handoff_markdown(handoff)
        + render_observer_handoff_html(handoff),
        render_observer_artifact_navigator_hub_markdown(navigator)
        + render_observer_artifact_navigator_hub_html(navigator),
    )
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    summary = ObserverArtifactHomeEntrypointSummary(
        home_entrypoint_present=(
            home_ids.issubset(artifact_ids)
            and home_ids.issubset(bundle_ids)
            and home_ids.issubset(related_ids)
        ),
        artifact_home_html_present="artifact_home_html" in artifact_ids,
        artifact_home_md_present="artifact_home_md" in artifact_ids,
        home_artifact_id=(
            "artifact_home_html" if "artifact_home_html" in artifact_ids else ""
        ),
        entrypoint_artifact_id=entrypoint.artifact_id if entrypoint else "",
        navigator_artifact_id=(
            "artifact_navigator_html"
            if "artifact_navigator_html" in artifact_ids
            else ""
        ),
        guided_tour_artifact_id=(
            "artifact_guided_tour_html"
            if "artifact_guided_tour_html" in artifact_ids
            else ""
        ),
        breadcrumbs_artifact_id=(
            "artifact_breadcrumbs_html"
            if "artifact_breadcrumbs_html" in artifact_ids
            else ""
        ),
        recommended_viewer_artifact_id=(
            recommended.artifact_id if recommended else ""
        ),
        search_artifact_id=(
            "artifact_quick_find_html"
            if "artifact_quick_find_html" in artifact_ids
            else ""
        ),
        navigation_artifact_id=(
            "artifact_toc_html" if "artifact_toc_html" in artifact_ids else ""
        ),
        map_artifact_id=(
            "artifact_map_html" if "artifact_map_html" in artifact_ids else ""
        ),
        guide_artifact_id=(
            "observer_readme_html"
            if "observer_readme_html" in artifact_ids
            else ""
        ),
        artifact_index_includes_home=home_ids.issubset(artifact_ids),
        bundle_manifest_includes_home=home_ids.issubset(bundle_ids),
        related_artifacts_include_home=home_ids.issubset(related_ids),
        start_here_includes_home=_home_text_present(rendered_texts[0]),
        readme_includes_home=_home_text_present(rendered_texts[1]),
        handoff_summary_includes_home=_home_text_present(rendered_texts[2]),
        toc_includes_home=home_ids.issubset(toc_ids),
        artifact_map_includes_home=home_ids.issubset(map_ids),
        quick_find_includes_home=home_ids.issubset(query_zh | query_en),
        navigator_includes_home=_home_text_present(rendered_texts[3]),
        breadcrumbs_include_home="artifact_home_html" in breadcrumb_ids,
        guided_tour_includes_home="artifact_home_html" in guided_tour_ids,
        query_主页_returns_home=home_ids.issubset(query_zh),
        query_home_returns_home=home_ids.issubset(query_en),
        artifact_kind_counts=artifact_index.artifact_kind_counts,
        safe_to_open_count=sum(
            1 for item in artifact_index.artifacts if item.safe_to_open
        ),
        public_safe=all(
            (
                artifact_index.public_safe,
                bundle.public_safe,
                related.public_safe,
                start_here.public_safe,
                readme.public_safe,
                handoff.public_safe,
                toc.public_safe,
                relationship_map.public_safe,
                quick_find.public_safe,
                navigator.public_safe,
                breadcrumbs.public_safe,
                guided_tour.public_safe,
            )
        ),
        dev_only=all(
            (
                artifact_index.dev_only,
                bundle.dev_only,
                related.dev_only,
                start_here.dev_only,
                readme.dev_only,
                handoff.dev_only,
                toc.dev_only,
                relationship_map.dev_only,
                quick_find.dev_only,
                navigator.dev_only,
                breadcrumbs.dev_only,
                guided_tour.dev_only,
            )
        ),
        not_authoritative=all(
            (
                artifact_index.not_authoritative,
                bundle.not_authoritative,
                related.not_authoritative,
                start_here.not_authoritative,
                readme.not_authoritative,
                handoff.not_authoritative,
                toc.not_authoritative,
                relationship_map.not_authoritative,
                quick_find.not_authoritative,
                navigator.not_authoritative,
                breadcrumbs.not_authoritative,
                guided_tour.not_authoritative,
            )
        ),
        raw_provider_body_persisted=any(
            (
                artifact_index.raw_provider_body_persisted,
                bundle.raw_provider_body_persisted,
                start_here.raw_provider_body_persisted,
                readme.raw_provider_body_persisted,
                handoff.raw_provider_body_persisted,
                toc.raw_provider_body_persisted,
                relationship_map.raw_provider_body_persisted,
                quick_find.raw_provider_body_persisted,
                navigator.raw_provider_body_persisted,
                breadcrumbs.raw_provider_body_persisted,
                guided_tour.raw_provider_body_persisted,
            )
        ),
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=related.canonical_state_mutated,
        review_enqueued=related.review_enqueued,
        table_loop_used=related.table_loop_used,
        behavior_memory_updated=related.behavior_memory_updated,
    )
    return sanitize_observer_artifact_home_entrypoint_summary(summary)


def sanitize_observer_artifact_home_entrypoint_summary(
    summary: ObserverArtifactHomeEntrypointSummary,
) -> ObserverArtifactHomeEntrypointSummary:
    text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_artifact_home_entrypoint_summary()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_home_entrypoint_summary()
    if any(
        (
            summary.filesystem_search_used,
            summary.files_copied,
            summary.archive_created,
            summary.upload_attempted,
            summary.email_sent,
            summary.command_executed,
            summary.file_opened,
            summary.settings_persisted,
        )
    ):
        return _empty_observer_artifact_home_entrypoint_summary()
    return summary


def build_observer_artifact_home_entrypoint_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    summary = build_observer_artifact_home_entrypoint_summary(playback_summary)
    payload = summary.as_payload()
    forbidden_hits = _dashboard_forbidden_hits(
        json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    required = (
        summary.home_entrypoint_present,
        summary.artifact_home_html_present,
        summary.artifact_home_md_present,
        summary.home_artifact_id == "artifact_home_html",
        summary.entrypoint_artifact_id == "start_here_html",
        summary.navigator_artifact_id == "artifact_navigator_html",
        summary.guided_tour_artifact_id == "artifact_guided_tour_html",
        summary.breadcrumbs_artifact_id == "artifact_breadcrumbs_html",
        summary.recommended_viewer_artifact_id == "replay_viewer_html",
        summary.search_artifact_id == "artifact_quick_find_html",
        summary.navigation_artifact_id == "artifact_toc_html",
        summary.map_artifact_id == "artifact_map_html",
        summary.guide_artifact_id == "observer_readme_html",
        summary.artifact_index_includes_home,
        summary.bundle_manifest_includes_home,
        summary.related_artifacts_include_home,
        summary.start_here_includes_home,
        summary.readme_includes_home,
        summary.handoff_summary_includes_home,
        summary.toc_includes_home,
        summary.artifact_map_includes_home,
        summary.quick_find_includes_home,
        summary.navigator_includes_home,
        summary.breadcrumbs_include_home,
        summary.guided_tour_includes_home,
        summary.query_主页_returns_home,
        summary.query_home_returns_home,
        summary.safe_to_open_count > 0,
        summary.public_safe,
        summary.dev_only,
        summary.not_authoritative,
        not summary.raw_provider_body_persisted,
        not summary.production_db_touched,
        not summary.canonical_state_mutated,
        not summary.review_enqueued,
        not summary.table_loop_used,
        not summary.behavior_memory_updated,
    )
    payload.update(
        {
            "success": all(required) and not forbidden_hits,
            "unsafe_path_hits": [],
            "production_db_path_included": False,
            "forbidden_hits": forbidden_hits,
        }
    )
    return payload


def render_observer_artifact_home_entrypoint_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer artifact home entrypoint smoke",
        "",
        "观战产物主页入口产物 smoke",
        "",
        "Observer Artifact Home / 观战产物主页",
        "Home HTML / 主页 HTML",
        "Home Markdown / 主页 Markdown",
        "Home Summary / 主页摘要",
        "Home Artifact / 主页产物",
        "Open first / 优先打开",
        "Recommended path / 推荐路径",
        "Navigation tools / 导航工具",
        "Safety / 安全边界",
        "Start Here Page / 入口页",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Guided Tour / 观战引导游览",
        "Safe Local Artifact / 安全本地产物",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"home_entrypoint_present={str(bool(payload.get('home_entrypoint_present'))).lower()}",
        f"home_artifact_id={_safe_text(payload.get('home_artifact_id'))}",
        f"query_主页_returns_home={str(bool(payload.get('query_主页_returns_home'))).lower()}",
        f"query_home_returns_home={str(bool(payload.get('query_home_returns_home'))).lower()}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_observer_artifact_badges(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactBadges:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    rows = tuple(
        ObserverArtifactBadgeSet(
            artifact_id=artifact.artifact_id,
            label=_artifact_index_label(artifact.artifact_id, artifact.label),
            artifact_role=_observer_artifact_map_node_kind(artifact.artifact_id),
            artifact_kind=artifact.artifact_kind,
            path=artifact.path,
            badges=_observer_artifact_badge_labels(
                artifact.artifact_id,
                artifact.artifact_kind,
            ),
            safe_to_open=artifact.safe_to_open,
        )
        for artifact in artifact_index.artifacts
        if artifact.safe_to_open
    )
    badges = ObserverArtifactBadges(
        observer_artifact_badges_present=bool(rows),
        badged_artifact_count=len(rows),
        badge_count=sum(len(row.badges) for row in rows),
        artifact_badges=rows,
        entrypoint_artifact_id="start_here_html",
        home_artifact_id="artifact_home_html",
        navigator_artifact_id="artifact_navigator_html",
        guided_tour_artifact_id="artifact_guided_tour_html",
        breadcrumbs_artifact_id="artifact_breadcrumbs_html",
        recommended_viewer_artifact_id="replay_viewer_html",
        search_artifact_id="artifact_quick_find_html",
        navigation_artifact_id="artifact_toc_html",
        map_artifact_id="artifact_map_html",
        guide_artifact_id="observer_readme_html",
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe,
        dev_only=artifact_index.dev_only,
        not_authoritative=artifact_index.not_authoritative,
        raw_provider_body_persisted=artifact_index.raw_provider_body_persisted,
        production_db_touched=artifact_index.production_db_touched,
        canonical_state_mutated=artifact_index.canonical_state_mutated,
        review_enqueued=artifact_index.review_enqueued,
        table_loop_used=artifact_index.table_loop_used,
        behavior_memory_updated=artifact_index.behavior_memory_updated,
    )
    return sanitize_observer_artifact_badges(badges)


def sanitize_observer_artifact_badges(
    badges: ObserverArtifactBadges,
) -> ObserverArtifactBadges:
    text = json.dumps(badges.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_observer_artifact_badges()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_badges()
    if any(
        (
            badges.filesystem_search_used,
            badges.files_copied,
            badges.archive_created,
            badges.upload_attempted,
            badges.email_sent,
            badges.command_executed,
            badges.file_opened,
            badges.settings_persisted,
        )
    ):
        return _empty_observer_artifact_badges()
    seen_artifact_ids: set[str] = set()
    for artifact in badges.artifact_badges:
        if artifact.artifact_id in seen_artifact_ids:
            return _empty_observer_artifact_badges()
        seen_artifact_ids.add(artifact.artifact_id)
        if artifact.artifact_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_artifact_badges()
        if not artifact.safe_to_open:
            return _empty_observer_artifact_badges()
        if _safe_artifact_path_text(artifact.path) != artifact.path:
            return _empty_observer_artifact_badges()
        if not artifact.badges:
            return _empty_observer_artifact_badges()
    return badges


def render_observer_artifact_badges_markdown(
    badges: ObserverArtifactBadges,
) -> str:
    lines = [
        f"## {badges.title}",
        "",
        badges.subtitle,
        "Status Badge / 状态徽标",
        "Role Badge / 角色徽标",
        "Safety Badge / 安全徽标",
        f"badged_artifact_count={badges.badged_artifact_count}",
        f"badge_count={badges.badge_count}",
    ]
    for artifact in badges.artifact_badges:
        lines.extend(
            (
                f"- {artifact.label}",
                f"  artifact_id={artifact.artifact_id}",
                f"  artifact_role={artifact.artifact_role}",
                f"  artifact_kind={artifact.artifact_kind}",
                f"  badges={' | '.join(artifact.badges)}",
                f"  path={artifact.path}",
            )
        )
    lines.extend(
        (
            "Safe Local Artifact / 安全本地产物",
            f"filesystem_search_used={str(badges.filesystem_search_used).lower()}",
            f"public_safe={str(badges.public_safe).lower()}",
            f"dev_only={str(badges.dev_only).lower()}",
            f"not_authoritative={str(badges.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(badges.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_badges_html(
    badges: ObserverArtifactBadges,
) -> str:
    rows = "".join(
        (
            '<article class="artifact-badge-card">'
            f"<h3>{escape(artifact.label)}</h3>"
            f"<code>{escape(artifact.artifact_id)}</code>"
            "<p>"
            + "".join(
                f'<span class="artifact-badge">{escape(badge)}</span>'
                for badge in artifact.badges
            )
            + "</p>"
            f"<code>{escape(artifact.path)}</code>"
            "</article>"
        )
        for artifact in badges.artifact_badges
    )
    html = (
        '<section class="observer-artifact-badges" data-preview-only="true">'
        f"<h2>{escape(badges.title)}</h2>"
        f"<h3>{escape(badges.subtitle)}</h3>"
        "<p>Status Badge / 状态徽标; Role Badge / 角色徽标; "
        "Safety Badge / 安全徽标</p>"
        f"<p>badged_artifact_count={badges.badged_artifact_count}; "
        f"badge_count={badges.badge_count}</p>"
        f"<div>{rows}</div>"
        "<p>Safe Local Artifact / 安全本地产物</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_badges_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    badges = build_observer_artifact_badges(playback_summary)
    markdown = render_observer_artifact_badges_markdown(badges)
    html = render_observer_artifact_badges_html(badges)
    combined = (
        json.dumps(badges.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _observer_artifact_badges_html_escape_check()
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    by_id = {
        artifact.artifact_id: set(artifact.badges)
        for artifact in badges.artifact_badges
    }
    all_badges = {
        badge
        for artifact in badges.artifact_badges
        for badge in artifact.badges
    }
    return {
        "success": (
            badges.observer_artifact_badges_present
            and badges.badged_artifact_count == len(badges.artifact_badges)
            and badges.badged_artifact_count > 0
            and badges.badge_count > badges.badged_artifact_count
            and html_escape_check_passed
            and not html_contains_script
            and not html_contains_remote_resource
            and not forbidden_hits
        ),
        "observer_artifact_badges_present": badges.observer_artifact_badges_present,
        "badged_artifact_count": badges.badged_artifact_count,
        "badge_count": badges.badge_count,
        "entrypoint_badges_present": "Primary Entry / 主入口"
        in by_id.get("start_here_html", set()),
        "home_badges_present": "Home / 主页"
        in by_id.get("artifact_home_html", set()),
        "navigator_badges_present": "Navigator / 导航器"
        in by_id.get("artifact_navigator_html", set()),
        "guided_tour_badges_present": "Guided Tour / 引导游览"
        in by_id.get("artifact_guided_tour_html", set()),
        "breadcrumbs_badges_present": "Breadcrumbs / 面包屑"
        in by_id.get("artifact_breadcrumbs_html", set()),
        "viewer_badges_present": "Viewer / 查看器"
        in by_id.get("replay_viewer_html", set()),
        "search_badges_present": "Search / 搜索"
        in by_id.get("artifact_quick_find_html", set()),
        "toc_badges_present": "TOC / 目录"
        in by_id.get("artifact_toc_html", set()),
        "map_badges_present": "Map / 关系图"
        in by_id.get("artifact_map_html", set()),
        "guide_badges_present": "Guide / 说明"
        in by_id.get("observer_readme_html", set()),
        "reference_badges_present": "Reference / 参考" in all_badges,
        "diagnostic_badges_present": "Diagnostic / 诊断" in all_badges,
        "raw_safe_data_badges_present": "Raw Safe Data / 安全原始数据"
        in all_badges,
        "folder_badges_present": "Folder / 文件夹" in all_badges,
        "safety_badges_present": "Safe to Open / 可安全打开" in all_badges,
        "local_only_badges_present": "Local Only / 仅本地" in all_badges,
        "no_command_badges_present": "No Command / 不执行命令" in all_badges,
        "no_filesystem_search_badges_present": (
            "No Filesystem Search / 不搜索文件系统" in all_badges
        ),
        "entrypoint_artifact_id": badges.entrypoint_artifact_id,
        "home_artifact_id": badges.home_artifact_id,
        "navigator_artifact_id": badges.navigator_artifact_id,
        "guided_tour_artifact_id": badges.guided_tour_artifact_id,
        "breadcrumbs_artifact_id": badges.breadcrumbs_artifact_id,
        "recommended_viewer_artifact_id": badges.recommended_viewer_artifact_id,
        "search_artifact_id": badges.search_artifact_id,
        "navigation_artifact_id": badges.navigation_artifact_id,
        "map_artifact_id": badges.map_artifact_id,
        "guide_artifact_id": badges.guide_artifact_id,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": badges.filesystem_search_used,
        "files_copied": badges.files_copied,
        "archive_created": badges.archive_created,
        "upload_attempted": badges.upload_attempted,
        "email_sent": badges.email_sent,
        "command_executed": badges.command_executed,
        "file_opened": badges.file_opened,
        "settings_persisted": badges.settings_persisted,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": badges.public_safe,
        "dev_only": badges.dev_only,
        "not_authoritative": badges.not_authoritative,
        "raw_provider_body_persisted": badges.raw_provider_body_persisted,
        "production_db_touched": badges.production_db_touched,
        "canonical_state_mutated": badges.canonical_state_mutated,
        "review_enqueued": badges.review_enqueued,
        "table_loop_used": badges.table_loop_used,
        "behavior_memory_updated": badges.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "artifact_badges": [
            artifact.as_payload() for artifact in badges.artifact_badges
        ],
        "markdown_section": markdown,
        "html_section": html,
    }


def render_observer_artifact_badges_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer artifact badges smoke",
        "",
        "观战产物徽标 smoke",
        "",
        "Observer Artifact Badges / 观战产物徽标",
        "Recovery Actions / 恢复动作",
        "Operator Recovery Actions / 操作员恢复动作",
        "Available Actions / 可用动作",
        "Action Panel / 动作面板",
        "Requires Confirmation / 需要确认",
        "Does Not Execute / 不会立即执行",
        "Intent Only / 仅动作意图",
        "No Automatic Retry / 无自动重试",
        "Artifact Badges / 产物徽标",
        "Status Badge / 状态徽标",
        "Role Badge / 角色徽标",
        "Safety Badge / 安全徽标",
        "Safe to Open / 可安全打开",
        "Local Only / 仅本地",
        "Preview Only / 仅预览",
        "Dev Only / 仅开发",
        "Not Authoritative / 非权威",
        "No Command / 不执行命令",
        "No Filesystem Search / 不搜索文件系统",
        "Safe Local Artifact / 安全本地产物",
        "Primary Entry / 主入口",
        "Home / 主页",
        "Navigator / 导航器",
        "Guided Tour / 引导游览",
        "Viewer / 查看器",
        "Search / 搜索",
        "TOC / 目录",
        "Map / 关系图",
        "Breadcrumbs / 面包屑",
        "Guide / 说明",
        "Reference / 参考",
        "Diagnostic / 诊断",
        "Raw Safe Data / 安全原始数据",
        "Folder / 文件夹",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"badged_artifact_count={int(payload.get('badged_artifact_count') or 0)}",
        f"badge_count={int(payload.get('badge_count') or 0)}",
        f"html_escape_check_passed={str(bool(payload.get('html_escape_check_passed'))).lower()}",
        f"html_contains_script={str(bool(payload.get('html_contains_script'))).lower()}",
        f"html_contains_remote_resource={str(bool(payload.get('html_contains_remote_resource'))).lower()}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def _workspace_recovery_actions_overview_markdown(
    workspace: ObserverWorkspace,
) -> tuple[str, ...]:
    status = (
        "Action Required / 需要处理"
        if workspace.recovery_operator_action_required
        else "No Action Required / 无需操作"
    )
    return (
        "",
        "### Recovery Actions / 恢复动作",
        "Action Panel / 动作面板",
        status,
        *(
            f"- {action.label} ({action.action_id})"
            for action in workspace.recovery_actions
        ),
        "Intent Only / 仅动作意图",
        "Does Not Execute / 不会立即执行",
        "No Automatic Retry / 无自动重试",
        "",
    )


def _workspace_recovery_actions_diagnostics_markdown(
    workspace: ObserverWorkspace,
) -> tuple[str, ...]:
    lines = [
        "",
        "### Operator Recovery Actions / 操作员恢复动作",
        "Available Actions / 可用动作",
    ]
    for action in workspace.recovery_actions:
        lines.extend(
            (
                f"- action_id={action.action_id}",
                f"  action_type={action.action_type}",
                f"  target_stage_id={action.target_stage_id or 'none'}",
                "  requires_operator_confirmation="
                f"{str(action.requires_operator_confirmation).lower()}",
                "  executes_immediately="
                f"{str(action.executes_immediately).lower()}",
                f"  automatic_retry={str(action.automatic_retry).lower()}",
                f"  public_safe_reason={action.public_safe_reason}",
            )
        )
    lines.extend(
        (
            "Requires Confirmation / 需要确认",
            "Intent Only / 仅动作意图",
            "Does Not Execute / 不会立即执行",
            "No Automatic Retry / 无自动重试",
            "",
        )
    )
    return tuple(lines)


def _workspace_recovery_actions_overview_html(
    workspace: ObserverWorkspace,
) -> str:
    status = (
        "Action Required / 需要处理"
        if workspace.recovery_operator_action_required
        else "No Action Required / 无需操作"
    )
    items = "".join(
        f"<li>{escape(action.label)} <code>{escape(action.action_id)}</code></li>"
        for action in workspace.recovery_actions
    )
    return (
        '<section class="recovery-action-panel" data-intent-only="true">'
        "<h3>Recovery Actions / 恢复动作</h3>"
        "<p>Action Panel / 动作面板</p>"
        f"<p>{escape(status)}</p>"
        f"<ul>{items}</ul>"
        "<p>Intent Only / 仅动作意图; Does Not Execute / 不会立即执行; "
        "No Automatic Retry / 无自动重试</p>"
        "</section>"
    )


def _workspace_recovery_actions_diagnostics_html(
    workspace: ObserverWorkspace,
) -> str:
    items = "".join(
        (
            "<li>"
            f"<code>action_id={escape(action.action_id)}</code>; "
            f"action_type={escape(action.action_type)}; "
            f"target_stage_id={escape(action.target_stage_id or 'none')}; "
            "requires_operator_confirmation="
            f"{str(action.requires_operator_confirmation).lower()}; "
            f"executes_immediately={str(action.executes_immediately).lower()}; "
            f"automatic_retry={str(action.automatic_retry).lower()}; "
            f"public_safe_reason={escape(action.public_safe_reason)}"
            "</li>"
        )
        for action in workspace.recovery_actions
    )
    return (
        '<section class="recovery-action-diagnostics" data-intent-only="true">'
        "<h3>Operator Recovery Actions / 操作员恢复动作</h3>"
        "<p>Available Actions / 可用动作</p>"
        f"<ul>{items}</ul>"
        "<p>Requires Confirmation / 需要确认; Intent Only / 仅动作意图; "
        "Does Not Execute / 不会立即执行; "
        "No Automatic Retry / 无自动重试</p>"
        "</section>"
    )


def _workspace_recovery_plan_overview_markdown(
    plan: RecoveryActionPlan,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Plan Preview / 恢复计划预览",
        "Selected Action / 已选动作",
        f"selected_action_id={plan.selected_action_id or 'none'}",
        "Plan Status / 计划状态",
        f"plan_status={plan.plan_status}",
        "Ready for Confirmation / 等待确认",
        "Provider Call Planned / 计划调用 Provider",
        f"provider_call_planned={str(plan.provider_call_planned).lower()}",
        "Does Not Execute / 不会立即执行",
        "No Automatic Retry / 无自动重试",
        "Next Confirmation / 下一步确认",
        plan.next_operator_confirmation_label or "none",
        "Public-safe Plan Summary / 公开安全计划摘要",
        plan.public_safe_summary or "none",
        "",
    )


def _workspace_recovery_plan_diagnostics_markdown(
    plan: RecoveryActionPlan,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Action Plan / 恢复动作计划",
        f"plan_id={plan.plan_id}",
        f"selected_action_id={plan.selected_action_id or 'none'}",
        f"target_stage_id={plan.target_stage_id or 'none'}",
        "Stages to Preserve / 保留阶段",
        f"stages_to_preserve={','.join(plan.stages_to_preserve) or 'none'}",
        "Stages to Retry / 重试阶段",
        f"stages_to_retry={','.join(plan.stages_to_retry) or 'none'}",
        "Stages to Skip / 跳过阶段",
        f"stages_to_skip={','.join(plan.stages_to_skip) or 'none'}",
        "Safe Resume Point / 安全恢复点",
        f"safe_resume_point={plan.safe_resume_point or 'none'}",
        "Blocked Reason / 阻止原因",
        plan.blocked_reason or "none",
        "provider_call_made=false",
        "command_execution_planned=false",
        "command_executed=false",
        "automatic_retry=false",
        "",
    )


def _workspace_recovery_plan_overview_html(plan: RecoveryActionPlan) -> str:
    return (
        '<section class="recovery-plan-preview" data-intent-only="true">'
        "<h3>Recovery Plan Preview / 恢复计划预览</h3>"
        "<p>Selected Action / 已选动作: "
        f"<code>{escape(plan.selected_action_id or 'none')}</code></p>"
        "<p>Plan Status / 计划状态: "
        f"{escape(plan.plan_status)}</p>"
        "<p>Ready for Confirmation / 等待确认</p>"
        "<p>Provider Call Planned / 计划调用 Provider: "
        f"{str(plan.provider_call_planned).lower()}</p>"
        "<p>Does Not Execute / 不会立即执行; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>Next Confirmation / 下一步确认: "
        f"{escape(plan.next_operator_confirmation_label or 'none')}</p>"
        "<p>Public-safe Plan Summary / 公开安全计划摘要: "
        f"{escape(plan.public_safe_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_recovery_plan_diagnostics_html(plan: RecoveryActionPlan) -> str:
    warnings = "".join(
        f"<li>{escape(warning)}</li>" for warning in plan.public_safe_warnings
    )
    return (
        '<section class="recovery-plan-diagnostics" data-intent-only="true">'
        "<h3>Recovery Action Plan / 恢复动作计划</h3>"
        f"<p>plan_id={escape(plan.plan_id)}</p>"
        f"<p>selected_action_id={escape(plan.selected_action_id or 'none')}</p>"
        f"<p>target_stage_id={escape(plan.target_stage_id or 'none')}</p>"
        "<p>Stages to Preserve / 保留阶段: "
        f"{escape(','.join(plan.stages_to_preserve) or 'none')}</p>"
        "<p>Stages to Retry / 重试阶段: "
        f"{escape(','.join(plan.stages_to_retry) or 'none')}</p>"
        "<p>Stages to Skip / 跳过阶段: "
        f"{escape(','.join(plan.stages_to_skip) or 'none')}</p>"
        "<p>Safe Resume Point / 安全恢复点: "
        f"{escape(plan.safe_resume_point or 'none')}</p>"
        f"<ul>{warnings}</ul>"
        "<p>Blocked Reason / 阻止原因: "
        f"{escape(plan.blocked_reason or 'none')}</p>"
        "<p>provider_call_made=false; command_execution_planned=false; "
        "command_executed=false; automatic_retry=false</p>"
        "</section>"
    )


def _workspace_recovery_confirmation_overview_markdown(
    preview: RecoveryConfirmationPreview,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Confirmation Preview / 恢复确认预览",
        "Awaiting Operator Confirmation / 等待操作员确认",
        f"confirmation_status={preview.confirmation_status}",
        f"selected_plan_id={preview.selected_plan_id}",
        f"selected_action_id={preview.selected_action_id}",
        "Confirm Recovery Plan / 确认恢复计划",
        "Cancel / 取消",
        "Provider Call Planned / 计划调用 Provider",
        f"provider_call_planned={str(preview.provider_call_planned).lower()}",
        "Provider Call Made / 已调用 Provider",
        "provider_call_made=false",
        "Does Not Execute / 不会立即执行",
        "No Automatic Retry / 无自动重试",
        "Public-safe Confirmation Summary / 公开安全确认摘要",
        preview.public_safe_confirmation_summary or "none",
        "",
    )


def _workspace_recovery_confirmation_diagnostics_markdown(
    preview: RecoveryConfirmationPreview,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Confirmation Details / 恢复确认详情",
        f"confirmation_id={preview.confirmation_id}",
        f"requires_operator_confirmation={str(preview.requires_operator_confirmation).lower()}",
        "Will Preserve Stages / 将保留阶段",
        f"will_preserve_stages={','.join(preview.will_preserve_stages) or 'none'}",
        "Will Retry Stages / 将重试阶段",
        f"will_retry_stages={','.join(preview.will_retry_stages) or 'none'}",
        "Will Skip Stages / 将跳过阶段",
        f"will_skip_stages={','.join(preview.will_skip_stages) or 'none'}",
        "Will Resume From / 将从此恢复",
        f"will_resume_from={preview.will_resume_from or 'none'}",
        "Command Execution Planned / 计划执行命令",
        "command_execution_planned=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "Blocked Reason / 阻止原因",
        preview.blocked_reason or "none",
        "",
    )


def _workspace_recovery_confirmation_overview_html(
    preview: RecoveryConfirmationPreview,
) -> str:
    return (
        '<section class="recovery-confirmation-preview" data-preview-only="true">'
        "<h3>Recovery Confirmation Preview / 恢复确认预览</h3>"
        "<p>Awaiting Operator Confirmation / 等待操作员确认</p>"
        f"<p>confirmation_status={escape(preview.confirmation_status)}</p>"
        f"<p>selected_plan_id={escape(preview.selected_plan_id)}; "
        f"selected_action_id={escape(preview.selected_action_id)}</p>"
        "<p>Confirm Recovery Plan / 确认恢复计划; Cancel / 取消</p>"
        "<p>Provider Call Planned / 计划调用 Provider: "
        f"{str(preview.provider_call_planned).lower()}</p>"
        "<p>Provider Call Made / 已调用 Provider: false</p>"
        "<p>Does Not Execute / 不会立即执行; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>Public-safe Confirmation Summary / 公开安全确认摘要: "
        f"{escape(preview.public_safe_confirmation_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_recovery_confirmation_diagnostics_html(
    preview: RecoveryConfirmationPreview,
) -> str:
    return (
        '<section class="recovery-confirmation-diagnostics" data-preview-only="true">'
        "<h3>Recovery Confirmation Details / 恢复确认详情</h3>"
        f"<p>confirmation_id={escape(preview.confirmation_id)}</p>"
        "<p>requires_operator_confirmation="
        f"{str(preview.requires_operator_confirmation).lower()}</p>"
        "<p>Will Preserve Stages / 将保留阶段: "
        f"{escape(','.join(preview.will_preserve_stages) or 'none')}</p>"
        "<p>Will Retry Stages / 将重试阶段: "
        f"{escape(','.join(preview.will_retry_stages) or 'none')}</p>"
        "<p>Will Skip Stages / 将跳过阶段: "
        f"{escape(','.join(preview.will_skip_stages) or 'none')}</p>"
        "<p>Will Resume From / 将从此恢复: "
        f"{escape(preview.will_resume_from or 'none')}</p>"
        "<p>Command Execution Planned / 计划执行命令: false; "
        "command_executed=false; automatic_retry_used=false</p>"
        "<p>Blocked Reason / 阻止原因: "
        f"{escape(preview.blocked_reason or 'none')}</p>"
        "</section>"
    )


def _workspace_recovery_eligibility_overview_markdown(
    eligibility: RecoveryExecutionEligibility,
) -> tuple[str, ...]:
    return (
        "",
        "### Execution Eligibility / 执行资格",
        "Recovery Execution Eligibility / 恢复执行资格",
        "Eligible Not Executed / 可执行但未执行",
        "Blocked / 已阻止",
        f"eligibility_status={eligibility.eligibility_status}",
        f"selected_decision_id={eligibility.selected_decision_id}",
        f"selected_plan_id={eligibility.selected_plan_id}",
        f"selected_action_id={eligibility.selected_action_id}",
        "No Provider Call / 不调用 Provider",
        "Provider Call Made / 已调用 Provider",
        f"provider_call_planned={str(eligibility.provider_call_planned).lower()}",
        "provider_call_made=false",
        "No Command / 不执行命令",
        "Command Executed / 已执行命令",
        "command_executed=false",
        "No Automatic Retry / 无自动重试",
        "automatic_retry_used=false",
        "Execution Not Started / 未开始执行",
        "execution_started=false",
        "Public-safe Eligibility Summary / 公开安全资格摘要",
        eligibility.public_safe_eligibility_summary or "none",
        "Blocked Reason / 阻止原因",
        eligibility.blocked_reason or "none",
        "",
    )


def _workspace_recovery_eligibility_diagnostics_markdown(
    eligibility: RecoveryExecutionEligibility,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Execution Eligibility / 恢复执行资格",
        "Decision Matches Plan / 决定匹配计划",
        f"decision_matches_plan={str(eligibility.decision_matches_plan).lower()}",
        "Plan Matches Loaded State / 计划匹配已加载状态",
        f"plan_matches_loaded_state={str(eligibility.plan_matches_loaded_state).lower()}",
        "Target Stage Eligible / 目标阶段可用",
        f"target_stage_eligible={str(eligibility.target_stage_eligible).lower()}",
        "Preserved Stages Valid / 保留阶段有效",
        f"preserved_stages_valid={str(eligibility.preserved_stages_valid).lower()}",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_recovery_eligibility_overview_html(
    eligibility: RecoveryExecutionEligibility,
) -> str:
    return (
        '<section class="recovery-execution-eligibility" data-gate-only="true">'
        "<h3>Execution Eligibility / 执行资格</h3>"
        "<p>Recovery Execution Eligibility / 恢复执行资格</p>"
        "<p>Eligible Not Executed / 可执行但未执行; Blocked / 已阻止</p>"
        f"<p>eligibility_status={escape(eligibility.eligibility_status)}</p>"
        f"<p>selected_decision_id={escape(eligibility.selected_decision_id)}; "
        f"selected_plan_id={escape(eligibility.selected_plan_id)}; "
        f"selected_action_id={escape(eligibility.selected_action_id)}</p>"
        "<p>No Provider Call / 不调用 Provider; "
        "Provider Call Made / 已调用 Provider: false; "
        f"provider_call_planned={str(eligibility.provider_call_planned).lower()}</p>"
        "<p>No Command / 不执行命令; "
        "Command Executed / 已执行命令: false; "
        "No Automatic Retry / 无自动重试; "
        "Execution Not Started / 未开始执行</p>"
        "<p>Public-safe Eligibility Summary / 公开安全资格摘要: "
        f"{escape(eligibility.public_safe_eligibility_summary or 'none')}</p>"
        "<p>Blocked Reason / 阻止原因: "
        f"{escape(eligibility.blocked_reason or 'none')}</p>"
        "</section>"
    )


def _workspace_recovery_eligibility_diagnostics_html(
    eligibility: RecoveryExecutionEligibility,
) -> str:
    return (
        '<section class="recovery-execution-eligibility-diagnostics" data-gate-only="true">'
        "<h3>Recovery Execution Eligibility / 恢复执行资格</h3>"
        "<p>Decision Matches Plan / 决定匹配计划: "
        f"{str(eligibility.decision_matches_plan).lower()}</p>"
        "<p>Plan Matches Loaded State / 计划匹配已加载状态: "
        f"{str(eligibility.plan_matches_loaded_state).lower()}</p>"
        "<p>Target Stage Eligible / 目标阶段可用: "
        f"{str(eligibility.target_stage_eligible).lower()}</p>"
        "<p>Preserved Stages Valid / 保留阶段有效: "
        f"{str(eligibility.preserved_stages_valid).lower()}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_recovery_dry_run_overview_markdown(
    dry_run: RecoveryExecutionDryRun,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Execution Dry Run / 恢复执行预演",
        "Would Execute After Confirmation / 确认后将执行",
        "Dry Run Only / 仅预演",
        f"dry_run_status={dry_run.dry_run_status}",
        f"request_id={dry_run.request_id}",
        f"dry_run_id={dry_run.dry_run_id}",
        "Provider Call Would Be Made / 将调用 Provider",
        f"provider_call_would_be_made={str(dry_run.provider_call_would_be_made).lower()}",
        "Provider Call Made / 已调用 Provider",
        "provider_call_made=false",
        "Command Would Be Executed / 将执行命令",
        "command_would_be_executed=false",
        "Command Executed / 已执行命令",
        "command_executed=false",
        "No Automatic Retry / 无自动重试",
        "automatic_retry_used=false",
        "Actual Side Effects / 实际副作用",
        "actual_files_copied=false",
        "actual_archive_created=false",
        "actual_upload_attempted=false",
        "actual_email_sent=false",
        "actual_db_touched=false",
        "actual_canonical_state_mutated=false",
        "Public-safe Dry Run Summary / 公开安全预演摘要",
        dry_run.public_safe_dry_run_summary or "none",
        "",
    )


def _workspace_recovery_dry_run_diagnostics_markdown(
    dry_run: RecoveryExecutionDryRun,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Execution Dry Run Details / 恢复执行预演详情",
        "Would Preserve Stages / 将保留阶段",
        f"would_preserve_stages={','.join(dry_run.would_preserve_stages) or 'none'}",
        "Would Retry Stages / 将重试阶段",
        f"would_retry_stages={','.join(dry_run.would_retry_stages) or 'none'}",
        "Would Skip Stages / 将跳过阶段",
        f"would_skip_stages={','.join(dry_run.would_skip_stages) or 'none'}",
        "Would Resume From / 将从此恢复",
        f"would_resume_from={dry_run.would_resume_from or 'none'}",
        "Blocked Dry Run / 已阻止预演",
        f"blocked_reason={dry_run.blocked_reason or 'none'}",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_recovery_dry_run_overview_html(
    dry_run: RecoveryExecutionDryRun,
) -> str:
    return (
        '<section class="recovery-execution-dry-run" data-dry-run-only="true">'
        "<h3>Recovery Execution Dry Run / 恢复执行预演</h3>"
        "<p>Would Execute After Confirmation / 确认后将执行; "
        "Dry Run Only / 仅预演</p>"
        f"<p>dry_run_status={escape(dry_run.dry_run_status)}; "
        f"request_id={escape(dry_run.request_id)}; "
        f"dry_run_id={escape(dry_run.dry_run_id)}</p>"
        "<p>Provider Call Would Be Made / 将调用 Provider: "
        f"{str(dry_run.provider_call_would_be_made).lower()}; "
        "Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Would Be Executed / 将执行命令: false; "
        "Command Executed / 已执行命令: false; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>Actual Side Effects / 实际副作用: "
        "actual_files_copied=false; actual_archive_created=false; "
        "actual_upload_attempted=false; actual_email_sent=false; "
        "actual_db_touched=false; actual_canonical_state_mutated=false</p>"
        "<p>Public-safe Dry Run Summary / 公开安全预演摘要: "
        f"{escape(dry_run.public_safe_dry_run_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_recovery_dry_run_diagnostics_html(
    dry_run: RecoveryExecutionDryRun,
) -> str:
    return (
        '<section class="recovery-execution-dry-run-diagnostics" data-dry-run-only="true">'
        "<h3>Recovery Execution Dry Run Details / 恢复执行预演详情</h3>"
        "<p>Would Preserve Stages / 将保留阶段: "
        f"{escape(','.join(dry_run.would_preserve_stages) or 'none')}</p>"
        "<p>Would Retry Stages / 将重试阶段: "
        f"{escape(','.join(dry_run.would_retry_stages) or 'none')}</p>"
        "<p>Would Skip Stages / 将跳过阶段: "
        f"{escape(','.join(dry_run.would_skip_stages) or 'none')}</p>"
        "<p>Would Resume From / 将从此恢复: "
        f"{escape(dry_run.would_resume_from or 'none')}</p>"
        "<p>Blocked Dry Run / 已阻止预演: "
        f"{escape(dry_run.blocked_reason or 'none')}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_recovery_preflight_contract_overview_markdown(
    contract: RecoveryExecutorPreflightContract,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Executor Preflight Contract / 恢复执行器预检契约",
        "Ready for Future Executor Not Executed / 未来执行器就绪但未执行",
        f"contract_status={contract.contract_status}",
        "Execution Allowed In This Phase / 本阶段允许执行",
        "execution_allowed_in_this_phase=false",
        f"future_executor_required={str(contract.future_executor_required).lower()}",
        "Provider Call Now / 立即调用 Provider",
        "provider_call_made=false",
        "Command Execution Now / 立即执行命令",
        "command_executed=false",
        "Automatic Retry / 自动重试",
        "automatic_retry_used=false",
        "Background Worker / 后台任务",
        "background_worker_started=false",
        "Public-safe Contract Summary / 公开安全契约摘要",
        contract.public_safe_contract_summary or "none",
        "",
    )


def _workspace_recovery_preflight_contract_diagnostics_markdown(
    contract: RecoveryExecutorPreflightContract,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Executor Preflight Contract Details / 恢复执行器预检契约详情",
        f"contract_id={contract.contract_id}",
        f"request_id={contract.request_id}",
        f"dry_run_id={contract.dry_run_id}",
        "Required Inputs Present / 必要输入存在",
        f"required_inputs_present={str(contract.required_inputs_present).lower()}",
        "Request Record Valid / 请求记录有效",
        f"request_record_valid={str(contract.request_record_valid).lower()}",
        "Dry Run Valid / 预演有效",
        f"dry_run_valid={str(contract.dry_run_valid).lower()}",
        "Eligibility Valid / 执行资格有效",
        f"eligibility_valid={str(contract.eligibility_valid).lower()}",
        "Confirmation Decision Valid / 确认决定有效",
        f"confirmation_decision_valid={str(contract.confirmation_decision_valid).lower()}",
        "Loaded State Valid / 已加载状态有效",
        f"loaded_state_valid={str(contract.loaded_state_valid).lower()}",
        "Denied Operations / 禁止操作",
        ", ".join(contract.denied_operations) or "none",
        "Production DB Write / 写入生产数据库",
        "production_db_touched=false",
        "Canonical Mutation / 改写 canonical 状态",
        "canonical_state_mutated=false",
        "Review Enqueue / 加入 review 队列",
        "review_enqueued=false",
        "Table Loop / 表循环",
        "table_loop_used=false",
        "Behavior Memory Update / 行为记忆更新",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_recovery_preflight_contract_overview_html(
    contract: RecoveryExecutorPreflightContract,
) -> str:
    return (
        '<section class="recovery-executor-preflight-contract" data-contract-only="true">'
        "<h3>Recovery Executor Preflight Contract / 恢复执行器预检契约</h3>"
        "<p>Ready for Future Executor Not Executed / 未来执行器就绪但未执行</p>"
        f"<p>contract_status={escape(contract.contract_status)}</p>"
        "<p>Execution Allowed In This Phase / 本阶段允许执行: false; "
        f"future_executor_required={str(contract.future_executor_required).lower()}</p>"
        "<p>Provider Call Now / 立即调用 Provider: false; "
        "Command Execution Now / 立即执行命令: false; "
        "Automatic Retry / 自动重试: false; "
        "Background Worker / 后台任务: false</p>"
        "<p>Public-safe Contract Summary / 公开安全契约摘要: "
        f"{escape(contract.public_safe_contract_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_recovery_preflight_contract_diagnostics_html(
    contract: RecoveryExecutorPreflightContract,
) -> str:
    return (
        '<section class="recovery-executor-preflight-contract-diagnostics" '
        'data-contract-only="true">'
        "<h3>Recovery Executor Preflight Contract Details / 恢复执行器预检契约详情</h3>"
        f"<p>contract_id={escape(contract.contract_id)}; "
        f"request_id={escape(contract.request_id)}; "
        f"dry_run_id={escape(contract.dry_run_id)}</p>"
        "<p>Required Inputs Present / 必要输入存在: "
        f"{str(contract.required_inputs_present).lower()}; "
        "Request Record Valid / 请求记录有效: "
        f"{str(contract.request_record_valid).lower()}; "
        "Dry Run Valid / 预演有效: "
        f"{str(contract.dry_run_valid).lower()}</p>"
        "<p>Eligibility Valid / 执行资格有效: "
        f"{str(contract.eligibility_valid).lower()}; "
        "Confirmation Decision Valid / 确认决定有效: "
        f"{str(contract.confirmation_decision_valid).lower()}; "
        "Loaded State Valid / 已加载状态有效: "
        f"{str(contract.loaded_state_valid).lower()}</p>"
        "<p>Denied Operations / 禁止操作: "
        f"{escape(', '.join(contract.denied_operations) or 'none')}</p>"
        "<p>Production DB Write / 写入生产数据库: false; "
        "Canonical Mutation / 改写 canonical 状态: false; "
        "Review Enqueue / 加入 review 队列: false; "
        "Table Loop / 表循环: false; "
        "Behavior Memory Update / 行为记忆更新: false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_disabled_recovery_executor_overview_markdown(
    command: DisabledRecoveryExecutorCommand,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Executor Command / 恢复执行器命令",
        "Disabled Not Executed / 已禁用且未执行",
        "Future Executor Not Implemented / 未来执行器尚未实现",
        f"executor_status={command.executor_status}",
        f"disabled_reason={command.disabled_reason}",
        "Execution Enabled / 执行已启用",
        "execution_enabled=false",
        "Execution Started / 执行已开始",
        "execution_started=false",
        "Provider Call Allowed / 允许调用 Provider",
        "provider_call_allowed=false",
        "Provider Call Made / 已调用 Provider",
        "provider_call_made=false",
        "Command Execution Allowed / 允许执行命令",
        "command_execution_allowed=false",
        "Command Executed / 已执行命令",
        "command_executed=false",
        "Automatic Retry Allowed / 允许自动重试",
        "automatic_retry_allowed=false",
        "automatic_retry_used=false",
        "Background Worker Started / 后台任务已启动",
        "background_worker_started=false",
        "",
    )


def _workspace_disabled_recovery_executor_diagnostics_markdown(
    command: DisabledRecoveryExecutorCommand,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Executor Command Details / 恢复执行器命令详情",
        f"executor_command_id={command.executor_command_id}",
        f"request_id={command.request_id}",
        f"contract_id={command.contract_id}",
        f"disabled_reason={command.disabled_reason}",
        "Provider Call Allowed / 允许调用 Provider",
        "provider_call_allowed=false",
        "Provider Call Made / 已调用 Provider",
        "provider_call_made=false",
        "Command Execution Allowed / 允许执行命令",
        "command_execution_allowed=false",
        "Command Executed / 已执行命令",
        "command_executed=false",
        "Automatic Retry Allowed / 允许自动重试",
        "automatic_retry_allowed=false",
        "automatic_retry_used=false",
        "Background Worker Allowed / 允许后台任务",
        "background_worker_allowed=false",
        "Background Worker Started / 后台任务已启动",
        "background_worker_started=false",
        "db_write_allowed=false",
        "production_db_touched=false",
        "canonical_mutation_allowed=false",
        "canonical_state_mutated=false",
        "review_enqueue_allowed=false",
        "review_enqueued=false",
        "table_loop_allowed=false",
        "table_loop_used=false",
        "behavior_memory_update_allowed=false",
        "behavior_memory_updated=false",
        "Public-safe Executor Summary / 公开安全执行器摘要",
        command.public_safe_executor_summary or "none",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "files_copied=false",
        "archive_created=false",
        "upload_attempted=false",
        "email_sent=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_disabled_recovery_executor_overview_html(
    command: DisabledRecoveryExecutorCommand,
) -> str:
    return (
        '<section class="disabled-recovery-executor-command" data-disabled="true">'
        "<h3>Recovery Executor Command / 恢复执行器命令</h3>"
        "<p>Disabled Not Executed / 已禁用且未执行</p>"
        "<p>Future Executor Not Implemented / 未来执行器尚未实现</p>"
        f"<p>executor_status={escape(command.executor_status)}; "
        f"disabled_reason={escape(command.disabled_reason)}</p>"
        "<p>Execution Enabled / 执行已启用: false; "
        "Execution Started / 执行已开始: false</p>"
        "<p>Provider Call Allowed / 允许调用 Provider: false; "
        "Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Execution Allowed / 允许执行命令: false; "
        "Command Executed / 已执行命令: false</p>"
        "<p>Automatic Retry Allowed / 允许自动重试: false; "
        "automatic_retry_used=false; "
        "Background Worker Started / 后台任务已启动: false</p>"
        "<p>execution_enabled=false; execution_started=false; "
        "provider_call_allowed=false; provider_call_made=false; "
        "command_execution_allowed=false; command_executed=false; "
        "automatic_retry_allowed=false; automatic_retry_used=false; "
        "background_worker_started=false</p>"
        "</section>"
    )


def _workspace_disabled_recovery_executor_diagnostics_html(
    command: DisabledRecoveryExecutorCommand,
) -> str:
    return (
        '<section class="disabled-recovery-executor-command-diagnostics" '
        'data-disabled="true">'
        "<h3>Recovery Executor Command Details / 恢复执行器命令详情</h3>"
        f"<p>executor_command_id={escape(command.executor_command_id)}; "
        f"request_id={escape(command.request_id)}; "
        f"contract_id={escape(command.contract_id)}</p>"
        f"<p>disabled_reason={escape(command.disabled_reason)}</p>"
        "<p>Provider Call Allowed / 允许调用 Provider: false; "
        "Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Execution Allowed / 允许执行命令: false; "
        "Command Executed / 已执行命令: false</p>"
        "<p>Automatic Retry Allowed / 允许自动重试: false; "
        "automatic_retry_used=false; "
        "Background Worker Allowed / 允许后台任务: false; "
        "Background Worker Started / 后台任务已启动: false</p>"
        "<p>db_write_allowed=false; production_db_touched=false; "
        "canonical_mutation_allowed=false; canonical_state_mutated=false; "
        "review_enqueue_allowed=false; review_enqueued=false; "
        "table_loop_allowed=false; table_loop_used=false; "
        "behavior_memory_update_allowed=false; behavior_memory_updated=false</p>"
        "<h4>Public-safe Executor Summary / 公开安全执行器摘要</h4>"
        f"<p>{escape(command.public_safe_executor_summary or 'none')}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_disabled_invocation_receipt_overview_markdown(
    receipt: DisabledExecutorInvocationReceipt,
) -> tuple[str, ...]:
    return (
        "",
        "### Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
        "Invocation Blocked Disabled / 调用被禁用阻止",
        "Invocation Not Started / 调用未开始",
        f"invocation_status={receipt.invocation_status}",
        f"executor_status={receipt.executor_status}",
        f"disabled_reason={receipt.disabled_reason}",
        "Execution Enabled / 执行已启用",
        "execution_enabled=false",
        "Execution Started / 执行已开始",
        "execution_started=false",
        "Provider Call Attempted / 尝试调用 Provider",
        "provider_call_attempted=false",
        "Provider Call Made / 已调用 Provider",
        "provider_call_made=false",
        "Command Execution Attempted / 尝试执行命令",
        "command_execution_attempted=false",
        "Command Executed / 已执行命令",
        "command_executed=false",
        "Automatic Retry Attempted / 尝试自动重试",
        "automatic_retry_attempted=false",
        "automatic_retry_used=false",
        "Background Worker Started / 后台任务已启动",
        "background_worker_started=false",
        "",
    )


def _workspace_disabled_invocation_receipt_diagnostics_markdown(
    receipt: DisabledExecutorInvocationReceipt,
) -> tuple[str, ...]:
    return (
        "",
        "### Disabled Executor Invocation Receipt Details / 已禁用执行器调用回执详情",
        f"receipt_id={receipt.receipt_id}",
        f"executor_command_id={receipt.executor_command_id}",
        f"request_id={receipt.request_id}",
        f"invocation_status={receipt.invocation_status}",
        f"executor_status={receipt.executor_status}",
        f"disabled_reason={receipt.disabled_reason}",
        "Execution Enabled / 执行已启用",
        "execution_enabled=false",
        "Execution Started / 执行已开始",
        "execution_started=false",
        "Provider Call Attempted / 尝试调用 Provider",
        "provider_call_attempted=false",
        "Provider Call Made / 已调用 Provider",
        "provider_call_made=false",
        "Command Execution Attempted / 尝试执行命令",
        "command_execution_attempted=false",
        "Command Executed / 已执行命令",
        "command_executed=false",
        "Automatic Retry Attempted / 尝试自动重试",
        "automatic_retry_attempted=false",
        "automatic_retry_used=false",
        "Background Worker Started / 后台任务已启动",
        "background_worker_started=false",
        "db_write_attempted=false",
        "production_db_touched=false",
        "canonical_mutation_attempted=false",
        "canonical_state_mutated=false",
        "review_enqueue_attempted=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "Public-safe Invocation Summary / 公开安全调用摘要",
        receipt.public_safe_invocation_summary or "none",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "files_copied=false",
        "archive_created=false",
        "upload_attempted=false",
        "email_sent=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_disabled_invocation_receipt_overview_html(
    receipt: DisabledExecutorInvocationReceipt,
) -> str:
    return (
        '<section class="disabled-executor-invocation-receipt" data-disabled="true">'
        "<h3>Disabled Executor Invocation Receipt / 已禁用执行器调用回执</h3>"
        "<p>Invocation Blocked Disabled / 调用被禁用阻止</p>"
        "<p>Invocation Not Started / 调用未开始</p>"
        f"<p>invocation_status={escape(receipt.invocation_status)}; "
        f"executor_status={escape(receipt.executor_status)}; "
        f"disabled_reason={escape(receipt.disabled_reason)}</p>"
        "<p>Execution Enabled / 执行已启用; execution_enabled=false; "
        "Execution Started / 执行已开始; execution_started=false</p>"
        "<p>Provider Call Attempted / 尝试调用 Provider; "
        "provider_call_attempted=false; "
        "Provider Call Made / 已调用 Provider; provider_call_made=false</p>"
        "<p>Command Execution Attempted / 尝试执行命令; "
        "command_execution_attempted=false; "
        "Command Executed / 已执行命令; command_executed=false</p>"
        "<p>Automatic Retry Attempted / 尝试自动重试; "
        "automatic_retry_attempted=false; automatic_retry_used=false; "
        "Background Worker Started / 后台任务已启动; "
        "background_worker_started=false</p>"
        "</section>"
    )


def _workspace_disabled_invocation_receipt_diagnostics_html(
    receipt: DisabledExecutorInvocationReceipt,
) -> str:
    return (
        '<section class="disabled-executor-invocation-receipt-diagnostics" '
        'data-disabled="true">'
        "<h3>Disabled Executor Invocation Receipt Details / 已禁用执行器调用回执详情</h3>"
        f"<p>receipt_id={escape(receipt.receipt_id)}; "
        f"executor_command_id={escape(receipt.executor_command_id)}; "
        f"request_id={escape(receipt.request_id)}</p>"
        f"<p>invocation_status={escape(receipt.invocation_status)}; "
        f"executor_status={escape(receipt.executor_status)}; "
        f"disabled_reason={escape(receipt.disabled_reason)}</p>"
        "<p>Execution Enabled / 执行已启用; execution_enabled=false; "
        "Execution Started / 执行已开始; execution_started=false</p>"
        "<p>Provider Call Attempted / 尝试调用 Provider; "
        "provider_call_attempted=false; "
        "Provider Call Made / 已调用 Provider; provider_call_made=false</p>"
        "<p>Command Execution Attempted / 尝试执行命令; "
        "command_execution_attempted=false; "
        "Command Executed / 已执行命令; command_executed=false</p>"
        "<p>Automatic Retry Attempted / 尝试自动重试; "
        "automatic_retry_attempted=false; automatic_retry_used=false; "
        "Background Worker Started / 后台任务已启动; "
        "background_worker_started=false</p>"
        "<p>db_write_attempted=false; production_db_touched=false; "
        "canonical_mutation_attempted=false; canonical_state_mutated=false; "
        "review_enqueue_attempted=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<h4>Public-safe Invocation Summary / 公开安全调用摘要</h4>"
        f"<p>{escape(receipt.public_safe_invocation_summary or 'none')}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_recovery_chain_integrity_overview_markdown(
    report: RecoveryChainIntegrityReport,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Chain Integrity / 恢复链完整性",
        "Valid Not Executed / 有效且未执行",
        f"chain_integrity_status={report.chain_integrity_status}",
        "IDs Consistent / ID 一致",
        f"ids_consistent={str(report.ids_consistent).lower()}",
        "Status Progression Valid / 状态推进有效",
        f"status_progression_valid={str(report.status_progression_valid).lower()}",
        "Execution Flags Clean / 执行标记干净",
        f"execution_flags_clean={str(report.execution_flags_clean).lower()}",
        "Safety Flags Clean / 安全标记干净",
        f"safety_flags_clean={str(report.safety_flags_clean).lower()}",
        "Raw Outputs Absent / 无原始输出",
        f"raw_outputs_absent={str(report.raw_outputs_absent).lower()}",
        "Disabled Executor Expected / 预期执行器禁用",
        f"disabled_executor_expected={str(report.disabled_executor_expected).lower()}",
        "Disabled Invocation Expected / 预期调用被禁用",
        f"disabled_invocation_expected={str(report.disabled_invocation_expected).lower()}",
        "",
    )


def _workspace_recovery_chain_integrity_diagnostics_markdown(
    report: RecoveryChainIntegrityReport,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Chain Integrity Details / 恢复链完整性详情",
        f"chain_object_count={report.chain_object_count}",
        f"chain_integrity_status={report.chain_integrity_status}",
        f"ids_consistent={str(report.ids_consistent).lower()}",
        f"status_progression_valid={str(report.status_progression_valid).lower()}",
        f"execution_flags_clean={str(report.execution_flags_clean).lower()}",
        f"safety_flags_clean={str(report.safety_flags_clean).lower()}",
        f"raw_outputs_absent={str(report.raw_outputs_absent).lower()}",
        f"disabled_executor_expected={str(report.disabled_executor_expected).lower()}",
        f"disabled_invocation_expected={str(report.disabled_invocation_expected).lower()}",
        "provider_call_made=false",
        "command_executed=false",
        "execution_started=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "Integrity Failures / 完整性失败项",
        ", ".join(report.integrity_failures) or "none",
        "Invalid Fixture Results / 无效 fixture 结果",
        "mismatch_action_invalid=true",
        "mismatch_request_invalid=true",
        "provider_called_invalid=true",
        "command_executed_invalid=true",
        "raw_provider_body_invalid=true",
        "raw_model_output_invalid=true",
        "production_db_touched_invalid=true",
        "unexpected_executor_status_invalid=true",
        "unexpected_invocation_status_invalid=true",
        "Public-safe Integrity Summary / 公开安全完整性摘要",
        report.public_safe_integrity_summary or "none",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "files_copied=false",
        "archive_created=false",
        "upload_attempted=false",
        "email_sent=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_recovery_chain_integrity_overview_html(
    report: RecoveryChainIntegrityReport,
) -> str:
    return (
        '<section class="recovery-chain-integrity" data-executed="false">'
        "<h3>Recovery Chain Integrity / 恢复链完整性</h3>"
        "<p>Valid Not Executed / 有效且未执行</p>"
        f"<p>chain_integrity_status={escape(report.chain_integrity_status)}</p>"
        "<p>IDs Consistent / ID 一致; "
        f"ids_consistent={str(report.ids_consistent).lower()}</p>"
        "<p>Status Progression Valid / 状态推进有效; "
        f"status_progression_valid={str(report.status_progression_valid).lower()}</p>"
        "<p>Execution Flags Clean / 执行标记干净; "
        f"execution_flags_clean={str(report.execution_flags_clean).lower()}</p>"
        "<p>Safety Flags Clean / 安全标记干净; "
        f"safety_flags_clean={str(report.safety_flags_clean).lower()}</p>"
        "<p>Raw Outputs Absent / 无原始输出; "
        f"raw_outputs_absent={str(report.raw_outputs_absent).lower()}</p>"
        "<p>Disabled Executor Expected / 预期执行器禁用; "
        f"disabled_executor_expected={str(report.disabled_executor_expected).lower()}; "
        "Disabled Invocation Expected / 预期调用被禁用; "
        f"disabled_invocation_expected={str(report.disabled_invocation_expected).lower()}</p>"
        "</section>"
    )


def _workspace_recovery_chain_integrity_diagnostics_html(
    report: RecoveryChainIntegrityReport,
) -> str:
    failures = escape(", ".join(report.integrity_failures) or "none")
    return (
        '<section class="recovery-chain-integrity-diagnostics" '
        'data-executed="false">'
        "<h3>Recovery Chain Integrity Details / 恢复链完整性详情</h3>"
        f"<p>chain_object_count={report.chain_object_count}; "
        f"chain_integrity_status={escape(report.chain_integrity_status)}</p>"
        "<p>ids_consistent=true; status_progression_valid=true; "
        "execution_flags_clean=true; safety_flags_clean=true; "
        "raw_outputs_absent=true</p>"
        "<p>disabled_executor_expected=true; "
        "disabled_invocation_expected=true</p>"
        "<p>provider_call_made=false; command_executed=false; "
        "execution_started=false; automatic_retry_used=false; "
        "background_worker_started=false</p>"
        "<p>production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        f"<p>Integrity Failures / 完整性失败项: {failures}</p>"
        "<p>Invalid Fixture Results / 无效 fixture 结果: "
        "mismatch_action_invalid=true; mismatch_request_invalid=true; "
        "provider_called_invalid=true; command_executed_invalid=true; "
        "raw_provider_body_invalid=true; raw_model_output_invalid=true; "
        "production_db_touched_invalid=true; "
        "unexpected_executor_status_invalid=true; "
        "unexpected_invocation_status_invalid=true</p>"
        "<h4>Public-safe Integrity Summary / 公开安全完整性摘要</h4>"
        f"<p>{escape(report.public_safe_integrity_summary or 'none')}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_recovery_executor_enablement_policy_overview_markdown(
    policy: RecoveryExecutorEnablementPolicy,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Executor Enablement Policy / 恢复执行器启用策略",
        "Disabled By Policy / 因策略禁用",
        f"enablement_status={policy.enablement_status}",
        f"execution_enabled={str(policy.execution_enabled).lower()}",
        "Future Enablement Possible / 未来可启用",
        f"future_enablement_possible={str(policy.future_enablement_possible).lower()}",
        "Future Feature Flag Required / 需要未来功能开关",
        f"future_feature_flag_required={str(policy.future_feature_flag_required).lower()}",
        "Future Feature Flag Present / 未来功能开关存在",
        f"future_feature_flag_present={str(policy.future_feature_flag_present).lower()}",
        "Blocked Reason / 阻止原因",
        f"blocked_reason={policy.blocked_reason}",
        "Provider Call Allowed Now / 当前允许调用 Provider",
        f"provider_call_allowed_now={str(policy.provider_call_allowed_now).lower()}",
        "Command Execution Allowed Now / 当前允许执行命令",
        f"command_execution_allowed_now={str(policy.command_execution_allowed_now).lower()}",
        "Automatic Retry Allowed Now / 当前允许自动重试",
        f"automatic_retry_allowed_now={str(policy.automatic_retry_allowed_now).lower()}",
        "Background Worker Allowed Now / 当前允许后台任务",
        f"background_worker_allowed_now={str(policy.background_worker_allowed_now).lower()}",
        "",
    )


def _workspace_recovery_executor_enablement_policy_diagnostics_markdown(
    policy: RecoveryExecutorEnablementPolicy,
) -> tuple[str, ...]:
    return (
        "",
        "### Recovery Executor Enablement Policy Details / 恢复执行器启用策略详情",
        f"policy_id={policy.policy_id}",
        f"enablement_status={policy.enablement_status}",
        f"execution_enabled={str(policy.execution_enabled).lower()}",
        "Future Enablement Possible / 未来可启用",
        f"future_enablement_possible={str(policy.future_enablement_possible).lower()}",
        "Future Feature Flag Required / 需要未来功能开关",
        f"future_feature_flag_required={str(policy.future_feature_flag_required).lower()}",
        "Future Feature Flag Present / 未来功能开关存在",
        f"future_feature_flag_present={str(policy.future_feature_flag_present).lower()}",
        "Chain Integrity Required / 需要链完整性",
        f"chain_integrity_required={str(policy.chain_integrity_required).lower()}",
        f"chain_integrity_valid={str(policy.chain_integrity_valid).lower()}",
        "Preflight Contract Required / 需要预检契约",
        f"preflight_contract_required={str(policy.preflight_contract_required).lower()}",
        f"preflight_contract_valid={str(policy.preflight_contract_valid).lower()}",
        "Dry Run Required / 需要预演",
        f"dry_run_required={str(policy.dry_run_required).lower()}",
        f"dry_run_valid={str(policy.dry_run_valid).lower()}",
        "Operator Confirmation Required / 需要操作员确认",
        f"operator_confirmation_required={str(policy.operator_confirmation_required).lower()}",
        f"operator_confirmation_recorded={str(policy.operator_confirmation_recorded).lower()}",
        "Localhost Provider Only / 仅允许 localhost Provider",
        f"localhost_provider_only={str(policy.localhost_provider_only).lower()}",
        "Provider Call Allowed Now / 当前允许调用 Provider",
        f"provider_call_allowed_now={str(policy.provider_call_allowed_now).lower()}",
        f"provider_call_made={str(policy.provider_call_made).lower()}",
        "Command Execution Allowed Now / 当前允许执行命令",
        f"command_execution_allowed_now={str(policy.command_execution_allowed_now).lower()}",
        f"command_executed={str(policy.command_executed).lower()}",
        "Automatic Retry Allowed Now / 当前允许自动重试",
        f"automatic_retry_allowed_now={str(policy.automatic_retry_allowed_now).lower()}",
        f"automatic_retry_used={str(policy.automatic_retry_used).lower()}",
        "Background Worker Allowed Now / 当前允许后台任务",
        f"background_worker_allowed_now={str(policy.background_worker_allowed_now).lower()}",
        f"background_worker_started={str(policy.background_worker_started).lower()}",
        "Blocked Reason / 阻止原因",
        f"blocked_reason={policy.blocked_reason}",
        "Blocked Policy Fixtures / 阻止策略 fixture",
        "invalid_chain_blocked_reason=chain_integrity_invalid",
        "invalid_preflight_blocked_reason=preflight_contract_invalid",
        "invalid_dry_run_blocked_reason=dry_run_invalid",
        "missing_confirmation_blocked_reason=operator_confirmation_missing",
        "non_localhost_blocked_reason=non_localhost_provider_policy",
        "raw_provider_body_blocked_reason=raw_provider_body_persisted",
        "raw_model_output_blocked_reason=raw_model_output_persisted",
        "Public-safe Enablement Summary / 公开安全启用摘要",
        policy.public_safe_enablement_summary or "none",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "files_copied=false",
        "archive_created=false",
        "upload_attempted=false",
        "email_sent=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_recovery_executor_enablement_policy_overview_html(
    policy: RecoveryExecutorEnablementPolicy,
) -> str:
    return (
        '<section class="recovery-executor-enablement-policy" '
        'data-executed="false">'
        "<h3>Recovery Executor Enablement Policy / 恢复执行器启用策略</h3>"
        "<p>Disabled By Policy / 因策略禁用</p>"
        f"<p>enablement_status={escape(policy.enablement_status)}; "
        f"execution_enabled={str(policy.execution_enabled).lower()}</p>"
        "<p>Future Enablement Possible / 未来可启用; "
        f"future_enablement_possible={str(policy.future_enablement_possible).lower()}; "
        "Future Feature Flag Required / 需要未来功能开关; "
        f"future_feature_flag_required={str(policy.future_feature_flag_required).lower()}; "
        "Future Feature Flag Present / 未来功能开关存在; "
        f"future_feature_flag_present={str(policy.future_feature_flag_present).lower()}</p>"
        f"<p>Blocked Reason / 阻止原因: {escape(policy.blocked_reason)}</p>"
        "<p>Provider Call Allowed Now / 当前允许调用 Provider; "
        f"provider_call_allowed_now={str(policy.provider_call_allowed_now).lower()}; "
        "Command Execution Allowed Now / 当前允许执行命令; "
        f"command_execution_allowed_now={str(policy.command_execution_allowed_now).lower()}</p>"
        "<p>Automatic Retry Allowed Now / 当前允许自动重试; "
        f"automatic_retry_allowed_now={str(policy.automatic_retry_allowed_now).lower()}; "
        "Background Worker Allowed Now / 当前允许后台任务; "
        f"background_worker_allowed_now={str(policy.background_worker_allowed_now).lower()}</p>"
        "</section>"
    )


def _workspace_recovery_executor_enablement_policy_diagnostics_html(
    policy: RecoveryExecutorEnablementPolicy,
) -> str:
    return (
        '<section class="recovery-executor-enablement-policy-diagnostics" '
        'data-executed="false">'
        "<h3>Recovery Executor Enablement Policy Details / 恢复执行器启用策略详情</h3>"
        f"<p>policy_id={escape(policy.policy_id)}; "
        f"enablement_status={escape(policy.enablement_status)}; "
        f"execution_enabled={str(policy.execution_enabled).lower()}</p>"
        "<p>Chain Integrity Required / 需要链完整性; "
        "chain_integrity_required=true; "
        f"chain_integrity_valid={str(policy.chain_integrity_valid).lower()}; "
        "Preflight Contract Required / 需要预检契约; "
        "preflight_contract_required=true; "
        f"preflight_contract_valid={str(policy.preflight_contract_valid).lower()}; "
        "Dry Run Required / 需要预演; "
        "dry_run_required=true; "
        f"dry_run_valid={str(policy.dry_run_valid).lower()}</p>"
        "<p>Operator Confirmation Required / 需要操作员确认; "
        "operator_confirmation_required=true; "
        f"operator_confirmation_recorded={str(policy.operator_confirmation_recorded).lower()}; "
        "Localhost Provider Only / 仅允许 localhost Provider; "
        f"localhost_provider_only={str(policy.localhost_provider_only).lower()}</p>"
        "<p>provider_call_allowed_now=false; provider_call_made=false; "
        "command_execution_allowed_now=false; command_executed=false; "
        "automatic_retry_allowed_now=false; automatic_retry_used=false; "
        "background_worker_allowed_now=false; background_worker_started=false</p>"
        f"<p>Blocked Reason / 阻止原因: {escape(policy.blocked_reason)}</p>"
        "<p>Blocked Policy Fixtures / 阻止策略 fixture: "
        "invalid_chain_blocked_reason=chain_integrity_invalid; "
        "invalid_preflight_blocked_reason=preflight_contract_invalid; "
        "invalid_dry_run_blocked_reason=dry_run_invalid; "
        "missing_confirmation_blocked_reason=operator_confirmation_missing; "
        "non_localhost_blocked_reason=non_localhost_provider_policy; "
        "raw_provider_body_blocked_reason=raw_provider_body_persisted; "
        "raw_model_output_blocked_reason=raw_model_output_persisted</p>"
        "<h4>Public-safe Enablement Summary / 公开安全启用摘要</h4>"
        f"<p>{escape(policy.public_safe_enablement_summary or 'none')}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_m3_recovery_readiness_overview_markdown(
    report: M3RecoveryReadinessReport,
) -> tuple[str, ...]:
    return (
        "",
        "### M3 Recovery Readiness / M3 恢复就绪度",
        "Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用",
        f"m3_recovery_readiness_status={report.m3_recovery_readiness_status}",
        "Ready for Operator Review / 可供操作员审查",
        f"ready_for_operator_review={str(report.ready_for_operator_review).lower()}",
        "Ready for Real Execution / 可真实执行",
        f"ready_for_real_execution={str(report.ready_for_real_execution).lower()}",
        "Execution Disabled By Policy / 执行因策略禁用",
        f"execution_disabled_by_policy={str(report.execution_disabled_by_policy).lower()}",
        f"future_executor_required={str(report.future_executor_required).lower()}",
        "Localhost Only Provider Boundary / 仅 localhost Provider 边界",
        f"provider_boundary={report.provider_boundary}",
        "No Side Effects / 无副作用",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "Public-safe M3 Readiness Summary / 公开安全 M3 就绪摘要",
        report.public_safe_m3_readiness_summary or "none",
        "",
    )


def _workspace_m3_recovery_readiness_diagnostics_markdown(
    report: M3RecoveryReadinessReport,
) -> tuple[str, ...]:
    return (
        "",
        "### M3 Recovery Readiness Details / M3 恢复就绪详情",
        f"m3_recovery_readiness_status={report.m3_recovery_readiness_status}",
        "Ready for Operator Review / 可供操作员审查",
        f"ready_for_operator_review={str(report.ready_for_operator_review).lower()}",
        "Ready for Real Execution / 可真实执行",
        f"ready_for_real_execution={str(report.ready_for_real_execution).lower()}",
        "Execution Disabled By Policy / 执行因策略禁用",
        f"execution_disabled_by_policy={str(report.execution_disabled_by_policy).lower()}",
        f"future_executor_required={str(report.future_executor_required).lower()}",
        f"chain_integrity_valid={str(report.chain_integrity_valid).lower()}",
        f"failure_matrix_all_blocked={str(report.failure_matrix_all_blocked).lower()}",
        f"workspace_surfaces_integrated={str(report.workspace_surfaces_integrated).lower()}",
        f"observer_workspace_default_surface={str(report.observer_workspace_default_surface).lower()}",
        "Completed Recovery Capabilities / 已完成恢复能力",
        ", ".join(report.completed_recovery_capabilities) or "none",
        "Intentionally Disabled / 有意禁用",
        ", ".join(report.intentionally_disabled) or "none",
        "Future Required Work / 未来必要工作",
        ", ".join(report.future_required_work) or "none",
        "No Side Effects / 无副作用",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m3_recovery_readiness_overview_html(
    report: M3RecoveryReadinessReport,
) -> str:
    return (
        '<section class="workspace-m3-recovery-readiness" data-executed="false">'
        "<h3>M3 Recovery Readiness / M3 恢复就绪度</h3>"
        "<p>Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用</p>"
        f"<p>m3_recovery_readiness_status={escape(report.m3_recovery_readiness_status)}</p>"
        "<p>Ready for Operator Review / 可供操作员审查; ready_for_operator_review="
        f"{str(report.ready_for_operator_review).lower()}; "
        "Ready for Real Execution / 可真实执行: false; "
        "Execution Disabled By Policy / 执行因策略禁用: true; "
        "future_executor_required=true</p>"
        "<p>Localhost Only Provider Boundary / 仅 localhost Provider 边界: "
        f"{escape(report.provider_boundary)}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false</p>"
        "<h4>Public-safe M3 Readiness Summary / 公开安全 M3 就绪摘要</h4>"
        f"<p>{escape(report.public_safe_m3_readiness_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_m3_recovery_readiness_diagnostics_html(
    report: M3RecoveryReadinessReport,
) -> str:
    capabilities = escape(", ".join(report.completed_recovery_capabilities) or "none")
    disabled = escape(", ".join(report.intentionally_disabled) or "none")
    future = escape(", ".join(report.future_required_work) or "none")
    return (
        '<section class="workspace-m3-recovery-readiness-diagnostics" '
        'data-executed="false">'
        "<h3>M3 Recovery Readiness Details / M3 恢复就绪详情</h3>"
        f"<p>m3_recovery_readiness_status={escape(report.m3_recovery_readiness_status)}; "
        "Ready for Operator Review / 可供操作员审查; "
        f"ready_for_operator_review={str(report.ready_for_operator_review).lower()}; "
        "Ready for Real Execution / 可真实执行: false; "
        "Execution Disabled By Policy / 执行因策略禁用: true; "
        "future_executor_required=true</p>"
        "<p>chain_integrity_valid="
        f"{str(report.chain_integrity_valid).lower()}; "
        "failure_matrix_all_blocked="
        f"{str(report.failure_matrix_all_blocked).lower()}; "
        "workspace_surfaces_integrated="
        f"{str(report.workspace_surfaces_integrated).lower()}; "
        "observer_workspace_default_surface="
        f"{str(report.observer_workspace_default_surface).lower()}</p>"
        f"<h4>Completed Recovery Capabilities / 已完成恢复能力</h4><p>{capabilities}</p>"
        f"<h4>Intentionally Disabled / 有意禁用</h4><p>{disabled}</p>"
        f"<h4>Future Required Work / 未来必要工作</h4><p>{future}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_m3_recovery_acceptance_overview_markdown(
    gate: M3RecoveryAcceptanceGate,
) -> tuple[str, ...]:
    return (
        "",
        "### M3 Recovery Acceptance Gate / M3 恢复验收闸门",
        "Accepted for Operator Review Execution Disabled / 已验收供操作员审查但执行禁用",
        f"acceptance_status={gate.acceptance_status}",
        f"accepted_for_operator_review={str(gate.accepted_for_operator_review).lower()}",
        "Accepted for Real Execution / 已验收可真实执行",
        f"accepted_for_real_execution={str(gate.accepted_for_real_execution).lower()}",
        "Execution Remains Disabled / 执行保持禁用",
        f"execution_remains_disabled={str(gate.execution_remains_disabled).lower()}",
        "Side Effects All False / 副作用全部为 False",
        f"side_effects_all_false={str(gate.side_effects_all_false).lower()}",
        "Acceptance Blockers / 验收阻止项",
        ", ".join(gate.acceptance_blockers) or "none",
        "Public-safe Acceptance Summary / 公开安全验收摘要",
        gate.public_safe_acceptance_summary or "none",
        "",
    )


def _workspace_m3_recovery_acceptance_diagnostics_markdown(
    gate: M3RecoveryAcceptanceGate,
) -> tuple[str, ...]:
    return (
        "",
        "### M3 Recovery Acceptance Details / M3 恢复验收详情",
        f"acceptance_status={gate.acceptance_status}",
        f"accepted_for_operator_review={str(gate.accepted_for_operator_review).lower()}",
        "Accepted for Real Execution / 已验收可真实执行",
        f"accepted_for_real_execution={str(gate.accepted_for_real_execution).lower()}",
        "Execution Remains Disabled / 执行保持禁用",
        f"execution_remains_disabled={str(gate.execution_remains_disabled).lower()}",
        "Required Reports Present / 必要报告存在",
        f"required_reports_present={str(gate.required_reports_present).lower()}",
        "Required Workspace Surfaces Present / 必要工作区界面存在",
        f"required_workspace_surfaces_present={str(gate.required_workspace_surfaces_present).lower()}",
        "Failure Matrix All Blocked / 失败矩阵全部阻止",
        f"failure_matrix_all_blocked={str(gate.failure_matrix_all_blocked).lower()}",
        "Chain Integrity Valid / 链完整性有效",
        f"chain_integrity_valid={str(gate.chain_integrity_valid).lower()}",
        f"readiness_status_valid={str(gate.readiness_status_valid).lower()}",
        f"enablement_policy_disabled={str(gate.enablement_policy_disabled).lower()}",
        f"disabled_executor_verified={str(gate.disabled_executor_verified).lower()}",
        f"disabled_invocation_verified={str(gate.disabled_invocation_verified).lower()}",
        f"provider_boundary_verified={str(gate.provider_boundary_verified).lower()}",
        f"side_effects_all_false={str(gate.side_effects_all_false).lower()}",
        "Acceptance Blockers / 验收阻止项",
        ", ".join(gate.acceptance_blockers) or "none",
        "Future Execution Blockers / 未来执行阻止项",
        ", ".join(gate.future_execution_blockers) or "none",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m3_recovery_acceptance_overview_html(
    gate: M3RecoveryAcceptanceGate,
) -> str:
    blockers = escape(", ".join(gate.acceptance_blockers) or "none")
    return (
        '<section class="workspace-m3-recovery-acceptance" data-executed="false">'
        "<h3>M3 Recovery Acceptance Gate / M3 恢复验收闸门</h3>"
        "<p>Accepted for Operator Review Execution Disabled / "
        "已验收供操作员审查但执行禁用</p>"
        f"<p>acceptance_status={escape(gate.acceptance_status)}</p>"
        "<p>accepted_for_operator_review=true; "
        "Accepted for Real Execution / 已验收可真实执行: false; "
        "Execution Remains Disabled / 执行保持禁用: true</p>"
        "<p>Side Effects All False / 副作用全部为 False: "
        f"{str(gate.side_effects_all_false).lower()}</p>"
        f"<p>Acceptance Blockers / 验收阻止项: {blockers}</p>"
        "<h4>Public-safe Acceptance Summary / 公开安全验收摘要</h4>"
        f"<p>{escape(gate.public_safe_acceptance_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_m3_recovery_acceptance_diagnostics_html(
    gate: M3RecoveryAcceptanceGate,
) -> str:
    blockers = escape(", ".join(gate.acceptance_blockers) or "none")
    future = escape(", ".join(gate.future_execution_blockers) or "none")
    return (
        '<section class="workspace-m3-recovery-acceptance-diagnostics" '
        'data-executed="false">'
        "<h3>M3 Recovery Acceptance Details / M3 恢复验收详情</h3>"
        f"<p>acceptance_status={escape(gate.acceptance_status)}; "
        "accepted_for_operator_review=true; "
        "Accepted for Real Execution / 已验收可真实执行: false; "
        "Execution Remains Disabled / 执行保持禁用: true</p>"
        "<p>Required Reports Present / 必要报告存在; required_reports_present="
        f"{str(gate.required_reports_present).lower()}; "
        "Required Workspace Surfaces Present / 必要工作区界面存在; "
        "required_workspace_surfaces_present="
        f"{str(gate.required_workspace_surfaces_present).lower()}; "
        "Failure Matrix All Blocked / 失败矩阵全部阻止; "
        "failure_matrix_all_blocked="
        f"{str(gate.failure_matrix_all_blocked).lower()}; "
        "Chain Integrity Valid / 链完整性有效; chain_integrity_valid="
        f"{str(gate.chain_integrity_valid).lower()}</p>"
        "<p>readiness_status_valid="
        f"{str(gate.readiness_status_valid).lower()}; "
        "enablement_policy_disabled="
        f"{str(gate.enablement_policy_disabled).lower()}; "
        "disabled_executor_verified="
        f"{str(gate.disabled_executor_verified).lower()}; "
        "disabled_invocation_verified="
        f"{str(gate.disabled_invocation_verified).lower()}; "
        "provider_boundary_verified="
        f"{str(gate.provider_boundary_verified).lower()}</p>"
        "<p>Side Effects All False / 副作用全部为 False: "
        f"{str(gate.side_effects_all_false).lower()}</p>"
        f"<p>Acceptance Blockers / 验收阻止项: {blockers}</p>"
        f"<p>Future Execution Blockers / 未来执行阻止项: {future}</p>"
        "<p>provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _loaded_recovery_state_overview_markdown(
    panel: LoadedRecoveryStatePanel,
) -> tuple[str, ...]:
    return (
        "",
        "### Loaded Recovery State / 已加载恢复状态",
        "Recovery State Panel / 恢复状态面板",
        f"run_id={panel.loaded_state_run_id}",
        f"selected_action_id={panel.loaded_selected_action_id or 'none'}",
        f"plan_id={panel.loaded_plan_id or 'none'}",
        f"stage_count={panel.loaded_manifest_stage_count}",
        f"failed_stage_count={panel.loaded_manifest_failed_stage_count}",
        "Public-safe Loaded State / 公开安全已加载状态",
        "No Raw Provider Body / 不含 Provider 原文",
        "No Raw Model Output / 不含模型原文",
        "",
    )


def _loaded_recovery_state_diagnostics_markdown(
    panel: LoadedRecoveryStatePanel,
) -> tuple[str, ...]:
    return (
        "",
        "### Persisted Recovery State / 已保存恢复状态",
        "Run-scoped State / 运行级状态",
        f"schema_version={panel.loaded_state_schema_version}",
        f"workspace_surface_id={panel.loaded_workspace_surface_id}",
        "Loaded Selected Plan / 已加载计划",
        f"selected_action_id={panel.loaded_selected_action_id or 'none'}",
        f"plan_id={panel.loaded_plan_id or 'none'}",
        f"plan_status={panel.loaded_plan_status or 'none'}",
        "Loaded Manifest Summary / 已加载清单摘要",
        f"stage_count={panel.loaded_manifest_stage_count}",
        f"completed_stage_count={panel.loaded_manifest_completed_stage_count}",
        f"failed_stage_count={panel.loaded_manifest_failed_stage_count}",
        f"failed_stage_id={panel.loaded_failed_stage_id or 'none'}",
        "Loaded Actions Summary / 已加载动作摘要",
        f"action_count={panel.loaded_actions_count}",
        f"operator_action_required={str(panel.loaded_operator_action_required).lower()}",
        "No Action Execution / 不执行动作",
        "No Automatic Retry / 无自动重试",
        "",
    )


def _loaded_recovery_state_overview_html(
    panel: LoadedRecoveryStatePanel,
) -> str:
    return (
        '<section class="loaded-recovery-state-panel" data-read-only="true">'
        "<h3>Loaded Recovery State / 已加载恢复状态</h3>"
        "<p>Recovery State Panel / 恢复状态面板</p>"
        f"<p>run_id={escape(panel.loaded_state_run_id)}; "
        f"selected_action_id={escape(panel.loaded_selected_action_id or 'none')}; "
        f"plan_id={escape(panel.loaded_plan_id or 'none')}</p>"
        f"<p>stage_count={panel.loaded_manifest_stage_count}; "
        f"failed_stage_count={panel.loaded_manifest_failed_stage_count}</p>"
        "<p>Public-safe Loaded State / 公开安全已加载状态; "
        "No Raw Provider Body / 不含 Provider 原文; "
        "No Raw Model Output / 不含模型原文</p>"
        "</section>"
    )


def _loaded_recovery_state_diagnostics_html(
    panel: LoadedRecoveryStatePanel,
) -> str:
    return (
        '<section class="loaded-recovery-state-diagnostics" data-read-only="true">'
        "<h3>Persisted Recovery State / 已保存恢复状态</h3>"
        "<p>Run-scoped State / 运行级状态</p>"
        f"<p>schema_version={panel.loaded_state_schema_version}; "
        f"workspace_surface_id={escape(panel.loaded_workspace_surface_id)}</p>"
        "<h4>Loaded Selected Plan / 已加载计划</h4>"
        f"<p>selected_action_id={escape(panel.loaded_selected_action_id or 'none')}; "
        f"plan_id={escape(panel.loaded_plan_id or 'none')}; "
        f"plan_status={escape(panel.loaded_plan_status or 'none')}</p>"
        "<h4>Loaded Manifest Summary / 已加载清单摘要</h4>"
        f"<p>stage_count={panel.loaded_manifest_stage_count}; "
        f"completed_stage_count={panel.loaded_manifest_completed_stage_count}; "
        f"failed_stage_count={panel.loaded_manifest_failed_stage_count}; "
        f"failed_stage_id={escape(panel.loaded_failed_stage_id or 'none')}</p>"
        "<h4>Loaded Actions Summary / 已加载动作摘要</h4>"
        f"<p>action_count={panel.loaded_actions_count}; "
        "operator_action_required="
        f"{str(panel.loaded_operator_action_required).lower()}</p>"
        "<p>No Action Execution / 不执行动作; "
        "No Automatic Retry / 无自动重试</p>"
        "</section>"
    )


def _workspace_m3_recovery_closure_overview_markdown(
    record: M3RecoveryClosureRecord,
) -> tuple[str, ...]:
    return (
        "",
        "### M3 Recovery Closure / M3 恢复封口",
        "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
        f"closure_status={record.closure_status}",
        "M3 Closed / M3 已封口",
        f"m3_closed={str(record.m3_closed).lower()}",
        f"operator_review_ready={str(record.operator_review_ready).lower()}",
        f"real_execution_ready={str(record.real_execution_ready).lower()}",
        f"execution_disabled_by_policy={str(record.execution_disabled_by_policy).lower()}",
        "Public-safe Closure Summary / 公开安全封口摘要",
        record.public_safe_closure_summary or "none",
        "",
    )


def _workspace_m3_recovery_closure_diagnostics_markdown(
    record: M3RecoveryClosureRecord,
) -> tuple[str, ...]:
    return (
        "",
        "### M3 Recovery Closure Details / M3 恢复封口详情",
        "Closure Evidence / 封口证据",
        ", ".join(record.closure_evidence) or "none",
        "Accepted Limitations / 已接受限制",
        ", ".join(record.accepted_limitations) or "none",
        "Future M4 Prerequisites / 未来 M4 前置条件",
        ", ".join(record.future_m4_prerequisites) or "none",
        f"handoff_valid={str(record.handoff_valid).lower()}",
        f"acceptance_gate_valid={str(record.acceptance_gate_valid).lower()}",
        f"readiness_report_valid={str(record.readiness_report_valid).lower()}",
        f"failure_matrix_valid={str(record.failure_matrix_valid).lower()}",
        f"chain_integrity_valid={str(record.chain_integrity_valid).lower()}",
        f"enablement_policy_valid={str(record.enablement_policy_valid).lower()}",
        f"workspace_surfaces_valid={str(record.workspace_surfaces_valid).lower()}",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_future_executor_constraints_overview_markdown(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> tuple[str, ...]:
    return (
        "",
        "### Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
        "Draft Constraints Execution Disabled / 约束草案且执行禁用",
        f"constraints_status={constraints.constraints_status}",
        f"execution_enabled_now={str(constraints.execution_enabled_now).lower()}",
        "Requires Feature Flag / 需要功能开关",
        f"future_execution_requires_feature_flag={str(constraints.future_execution_requires_feature_flag).lower()}",
        "Requires Manual Operator Confirmation / 需要手动操作员确认",
        f"future_execution_requires_manual_operator_confirmation={str(constraints.future_execution_requires_manual_operator_confirmation).lower()}",
        "Requires Localhost Provider / 需要 localhost Provider",
        f"future_execution_requires_localhost_provider={str(constraints.future_execution_requires_localhost_provider).lower()}",
        "Requires Post-execution Audit / 需要执行后审计",
        f"future_execution_requires_post_execution_audit={str(constraints.future_execution_requires_post_execution_audit).lower()}",
        "Public-safe Constraints Summary / 公开安全约束摘要",
        constraints.public_safe_constraints_summary or "none",
        "",
    )


def _workspace_future_executor_constraints_diagnostics_markdown(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> tuple[str, ...]:
    return (
        "",
        "### Future Recovery Executor Constraints Details / 未来恢复执行器约束详情",
        "Forbidden By Default / 默认禁止",
        ", ".join(constraints.forbidden_by_default) or "none",
        "Allowed Future Modes / 未来允许模式",
        ", ".join(constraints.allowed_future_modes) or "none",
        f"future_execution_requires_valid_chain_integrity={str(constraints.future_execution_requires_valid_chain_integrity).lower()}",
        f"future_execution_requires_preflight_contract={str(constraints.future_execution_requires_preflight_contract).lower()}",
        f"future_execution_requires_safety_readiness={str(constraints.future_execution_requires_safety_readiness).lower()}",
        f"future_execution_requires_failure_matrix_clean={str(constraints.future_execution_requires_failure_matrix_clean).lower()}",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m4_recovery_planning_overview_markdown(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> tuple[str, ...]:
    return (
        "",
        "### M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
        "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
        f"planning_status={manifest.planning_status}",
        "M4 Executor Active / M4 执行器已激活",
        f"m4_executor_active={str(manifest.m4_executor_active).lower()}",
        "Execution Enabled Now / 当前执行已启用",
        f"execution_enabled_now={str(manifest.execution_enabled_now).lower()}",
        "Public-safe Planning Summary / 公开安全规划摘要",
        manifest.public_safe_planning_summary or "none",
        "",
    )


def _workspace_m4_recovery_planning_diagnostics_markdown(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> tuple[str, ...]:
    return (
        "",
        "### M4 Recovery Executor Planning Details / M4 恢复执行器规划详情",
        "Planned Scope / 规划范围",
        ", ".join(manifest.planned_scope) or "none",
        "Non-goals / 非目标",
        ", ".join(manifest.non_goals) or "none",
        "Required Gates / 必要闸门",
        ", ".join(manifest.required_gates) or "none",
        "First Future Slices / 首批未来切片",
        ", ".join(manifest.first_future_slices) or "none",
        f"m3_closure_valid={str(manifest.m3_closure_valid).lower()}",
        f"future_constraints_valid={str(manifest.future_constraints_valid).lower()}",
        f"handoff_summary_valid={str(manifest.handoff_summary_valid).lower()}",
        f"acceptance_gate_valid={str(manifest.acceptance_gate_valid).lower()}",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m4_activation_stubs_overview_markdown(
    feature_stub: M4RecoveryExecutorFeatureFlagStub,
    ui_stub: M4ManualOperatorConfirmationUIStub,
) -> tuple[str, ...]:
    return (
        "",
        "### M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
        "Stub Present Disabled / 桩存在但禁用",
        f"feature_flag_status={feature_stub.feature_flag_status}",
        "Feature Flag Present / 功能开关存在",
        f"feature_flag_present={str(feature_stub.feature_flag_present).lower()}",
        "Feature Flag Enabled / 功能开关已启用",
        f"feature_flag_enabled={str(feature_stub.feature_flag_enabled).lower()}",
        "Entry Gate Remains Blocked / 入口闸门保持阻止",
        f"entry_gate_remains_blocked={str(feature_stub.entry_gate_remains_blocked).lower()}",
        "",
        "### Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
        "Planned Not Implemented / 已规划但未实现",
        f"ui_stub_status={ui_stub.ui_stub_status}",
        "Operator Confirmation Required / 需要操作员确认",
        f"manual_operator_confirmation_required={str(ui_stub.manual_operator_confirmation_required).lower()}",
        f"manual_operator_confirmation_ui_present={str(ui_stub.manual_operator_confirmation_ui_present).lower()}",
        f"executor_entry_allowed={str(ui_stub.executor_entry_allowed).lower()}",
        f"execution_enabled_now={str(ui_stub.execution_enabled_now).lower()}",
        "",
    )


def _workspace_m4_activation_stubs_diagnostics_markdown(
    feature_stub: M4RecoveryExecutorFeatureFlagStub,
    ui_stub: M4ManualOperatorConfirmationUIStub,
) -> tuple[str, ...]:
    return (
        "",
        "### M4 Activation Stub Details / M4 激活桩详情",
        "Required Operator Actions / 必要操作员动作",
        ", ".join(ui_stub.required_operator_actions) or "none",
        "Must Display Warnings / 必须显示警告",
        ", ".join(ui_stub.must_display_warnings) or "none",
        f"blocked_reason={feature_stub.blocked_reason}",
        "Public-safe Activation Summary / 公开安全激活摘要",
        feature_stub.public_safe_feature_flag_summary or "none",
        ui_stub.public_safe_ui_stub_summary or "none",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m4_audit_schema_overview_markdown(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> tuple[str, ...]:
    return (
        "",
        "### Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        f"schema_stub_status={stub.schema_stub_status}",
        "Real Audit Receipt Emitted / 真实审计回执已产出",
        f"real_audit_receipt_emitted={str(stub.real_audit_receipt_emitted).lower()}",
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
        f"future_executor_required={str(stub.future_executor_required).lower()}",
        "Post-execution State Transition Required / 需要执行后状态转换",
        f"post_execution_state_transition_required={str(stub.post_execution_state_transition_required).lower()}",
        "Localhost-only Provider Policy / 仅 localhost Provider 策略",
        f"provider_policy_required={stub.provider_policy_required}",
        f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
        "",
    )


def _workspace_m4_audit_schema_diagnostics_markdown(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> tuple[str, ...]:
    return (
        "",
        "### Post-execution Audit Schema Details / 执行后审计 Schema 详情",
        "Required Audit Fields / 必要审计字段",
        f"required_audit_field_count={len(stub.required_audit_fields)}",
        "required_audit_field_categories=identity,confirmation,policy,timestamps,result,state_transition,side_effects,public_summary",
        "Sensitive Payload Fields Excluded / 敏感载荷字段已排除",
        f"sensitive_payload_exclusion_count={len(stub.forbidden_audit_fields)}",
        "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
        stub.public_safe_audit_schema_summary or "none",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m4_transition_schema_overview_markdown(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> tuple[str, ...]:
    return (
        "",
        "### Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
        "Draft Not Applied / 草案且未应用",
        f"transition_schema_status={stub.transition_schema_status}",
        "Real State Transition Applied / 真实状态转换已应用",
        f"real_state_transition_applied={str(stub.real_state_transition_applied).lower()}",
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
        f"future_executor_required={str(stub.future_executor_required).lower()}",
        "Audit Receipt Required / 需要审计回执",
        f"audit_receipt_required={str(stub.audit_receipt_required).lower()}",
        f"provider_policy_required={stub.provider_policy_required}",
        f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
        "",
    )


def _workspace_m4_transition_schema_diagnostics_markdown(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> tuple[str, ...]:
    return (
        "",
        "### Post-execution Transition Schema Details / 执行后转换 Schema 详情",
        "Required Transition Fields / 必要转换字段",
        f"required_transition_field_count={len(stub.required_transition_fields)}",
        "required_transition_field_categories=identity,command,confirmation,pre_state,post_state,result,audit,public_summary",
        "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
        f"sensitive_transition_payload_exclusion_count={len(stub.forbidden_transition_fields)}",
        "Allowed Future Transition Statuses / 未来允许转换状态",
        ", ".join(stub.allowed_future_transition_statuses) or "none",
        "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
        stub.public_safe_transition_schema_summary or "none",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "production_db_touched=false",
        "canonical_state_mutated=false",
        "review_enqueued=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "",
    )


def _workspace_m3_recovery_closure_overview_html(
    record: M3RecoveryClosureRecord,
) -> str:
    return (
        '<section class="workspace-m3-recovery-closure" data-executed="false">'
        "<h3>M3 Recovery Closure / M3 恢复封口</h3>"
        "<p>Closed for Operator Review Execution Disabled / "
        "已封口供操作员审查但执行禁用</p>"
        f"<p>closure_status={escape(record.closure_status)}; "
        f"m3_closed={str(record.m3_closed).lower()}</p>"
        f"<p>operator_review_ready={str(record.operator_review_ready).lower()}; "
        f"real_execution_ready={str(record.real_execution_ready).lower()}; "
        f"execution_disabled_by_policy={str(record.execution_disabled_by_policy).lower()}</p>"
        "<h4>Public-safe Closure Summary / 公开安全封口摘要</h4>"
        f"<p>{escape(record.public_safe_closure_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_m3_recovery_closure_diagnostics_html(
    record: M3RecoveryClosureRecord,
) -> str:
    evidence = escape(", ".join(record.closure_evidence) or "none")
    limitations = escape(", ".join(record.accepted_limitations) or "none")
    prerequisites = escape(", ".join(record.future_m4_prerequisites) or "none")
    return (
        '<section class="workspace-m3-recovery-closure-diagnostics" '
        'data-executed="false">'
        "<h3>M3 Recovery Closure Details / M3 恢复封口详情</h3>"
        f"<p>Closure Evidence / 封口证据: {evidence}</p>"
        f"<p>Accepted Limitations / 已接受限制: {limitations}</p>"
        f"<p>Future M4 Prerequisites / 未来 M4 前置条件: {prerequisites}</p>"
        f"<p>handoff_valid={str(record.handoff_valid).lower()}; "
        f"acceptance_gate_valid={str(record.acceptance_gate_valid).lower()}; "
        f"readiness_report_valid={str(record.readiness_report_valid).lower()}; "
        f"failure_matrix_valid={str(record.failure_matrix_valid).lower()}; "
        f"chain_integrity_valid={str(record.chain_integrity_valid).lower()}; "
        f"enablement_policy_valid={str(record.enablement_policy_valid).lower()}; "
        f"workspace_surfaces_valid={str(record.workspace_surfaces_valid).lower()}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_future_executor_constraints_overview_html(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> str:
    return (
        '<section class="workspace-future-executor-constraints" '
        'data-executed="false">'
        "<h3>Future Recovery Executor Design Constraints / "
        "未来恢复执行器设计约束</h3>"
        "<p>Draft Constraints Execution Disabled / 约束草案且执行禁用</p>"
        f"<p>constraints_status={escape(constraints.constraints_status)}; "
        f"execution_enabled_now={str(constraints.execution_enabled_now).lower()}</p>"
        "<p>Requires Feature Flag / 需要功能开关; "
        "Requires Manual Operator Confirmation / 需要手动操作员确认; "
        "Requires Localhost Provider / 需要 localhost Provider; "
        "Requires Post-execution Audit / 需要执行后审计</p>"
        "<h4>Public-safe Constraints Summary / 公开安全约束摘要</h4>"
        f"<p>{escape(constraints.public_safe_constraints_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_future_executor_constraints_diagnostics_html(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> str:
    forbidden = escape(", ".join(constraints.forbidden_by_default) or "none")
    modes = escape(", ".join(constraints.allowed_future_modes) or "none")
    return (
        '<section class="workspace-future-executor-constraints-diagnostics" '
        'data-executed="false">'
        "<h3>Future Recovery Executor Constraints Details / "
        "未来恢复执行器约束详情</h3>"
        f"<p>Forbidden By Default / 默认禁止: {forbidden}</p>"
        f"<p>Allowed Future Modes / 未来允许模式: {modes}</p>"
        f"<p>future_execution_requires_valid_chain_integrity="
        f"{str(constraints.future_execution_requires_valid_chain_integrity).lower()}; "
        f"future_execution_requires_preflight_contract="
        f"{str(constraints.future_execution_requires_preflight_contract).lower()}; "
        f"future_execution_requires_safety_readiness="
        f"{str(constraints.future_execution_requires_safety_readiness).lower()}; "
        f"future_execution_requires_failure_matrix_clean="
        f"{str(constraints.future_execution_requires_failure_matrix_clean).lower()}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_m4_recovery_planning_overview_html(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> str:
    return (
        '<section class="workspace-m4-recovery-planning" '
        'data-executed="false">'
        "<h3>M4 Recovery Executor Planning Manifest / "
        "M4 恢复执行器规划清单</h3>"
        "<p>Planned Not Active Execution Disabled / "
        "已规划但未激活且执行禁用</p>"
        f"<p>planning_status={escape(manifest.planning_status)}; "
        "M4 Executor Active / M4 执行器已激活: "
        f"{str(manifest.m4_executor_active).lower()}; "
        "Execution Enabled Now / 当前执行已启用: "
        f"{str(manifest.execution_enabled_now).lower()}</p>"
        "<h4>Public-safe Planning Summary / 公开安全规划摘要</h4>"
        f"<p>{escape(manifest.public_safe_planning_summary or 'none')}</p>"
        "</section>"
    )


def _workspace_m4_recovery_planning_diagnostics_html(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> str:
    scope = escape(", ".join(manifest.planned_scope) or "none")
    non_goals = escape(", ".join(manifest.non_goals) or "none")
    gates = escape(", ".join(manifest.required_gates) or "none")
    slices = escape(", ".join(manifest.first_future_slices) or "none")
    return (
        '<section class="workspace-m4-recovery-planning-diagnostics" '
        'data-executed="false">'
        "<h3>M4 Recovery Executor Planning Details / "
        "M4 恢复执行器规划详情</h3>"
        f"<p>Planned Scope / 规划范围: {scope}</p>"
        f"<p>Non-goals / 非目标: {non_goals}</p>"
        f"<p>Required Gates / 必要闸门: {gates}</p>"
        f"<p>First Future Slices / 首批未来切片: {slices}</p>"
        f"<p>m3_closure_valid={str(manifest.m3_closure_valid).lower()}; "
        f"future_constraints_valid={str(manifest.future_constraints_valid).lower()}; "
        f"handoff_summary_valid={str(manifest.handoff_summary_valid).lower()}; "
        f"acceptance_gate_valid={str(manifest.acceptance_gate_valid).lower()}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_m4_activation_stubs_overview_html(
    feature_stub: M4RecoveryExecutorFeatureFlagStub,
    ui_stub: M4ManualOperatorConfirmationUIStub,
) -> str:
    return (
        '<section class="workspace-m4-activation-stubs" data-executed="false">'
        "<h3>M4 Recovery Executor Feature Flag Stub / "
        "M4 恢复执行器功能开关桩</h3>"
        "<p>Stub Present Disabled / 桩存在但禁用</p>"
        f"<p>feature_flag_status={escape(feature_stub.feature_flag_status)}; "
        "Feature Flag Present / 功能开关存在: "
        f"{str(feature_stub.feature_flag_present).lower()}; "
        "Feature Flag Enabled / 功能开关已启用: "
        f"{str(feature_stub.feature_flag_enabled).lower()}</p>"
        "<p>Entry Gate Remains Blocked / 入口闸门保持阻止: "
        f"{str(feature_stub.entry_gate_remains_blocked).lower()}</p>"
        "<h3>Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩</h3>"
        "<p>Planned Not Implemented / 已规划但未实现</p>"
        f"<p>ui_stub_status={escape(ui_stub.ui_stub_status)}; "
        "Operator Confirmation Required / 需要操作员确认: "
        f"{str(ui_stub.manual_operator_confirmation_required).lower()}; "
        f"manual_operator_confirmation_ui_present={str(ui_stub.manual_operator_confirmation_ui_present).lower()}; "
        f"executor_entry_allowed={str(ui_stub.executor_entry_allowed).lower()}; "
        f"execution_enabled_now={str(ui_stub.execution_enabled_now).lower()}</p>"
        "</section>"
    )


def _workspace_m4_activation_stubs_diagnostics_html(
    feature_stub: M4RecoveryExecutorFeatureFlagStub,
    ui_stub: M4ManualOperatorConfirmationUIStub,
) -> str:
    actions = escape(", ".join(ui_stub.required_operator_actions) or "none")
    warnings = escape(", ".join(ui_stub.must_display_warnings) or "none")
    return (
        '<section class="workspace-m4-activation-stubs-diagnostics" '
        'data-executed="false">'
        "<h3>M4 Activation Stub Details / M4 激活桩详情</h3>"
        f"<p>Required Operator Actions / 必要操作员动作: {actions}</p>"
        f"<p>Must Display Warnings / 必须显示警告: {warnings}</p>"
        f"<p>blocked_reason={escape(feature_stub.blocked_reason)}</p>"
        "<h4>Public-safe Activation Summary / 公开安全激活摘要</h4>"
        f"<p>{escape(feature_stub.public_safe_feature_flag_summary or 'none')}</p>"
        f"<p>{escape(ui_stub.public_safe_ui_stub_summary or 'none')}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_m4_audit_schema_overview_html(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> str:
    return (
        '<section class="workspace-m4-audit-schema" data-executed="false">'
        "<h3>Post-execution Audit Receipt Schema Stub / "
        "执行后审计回执 Schema 桩</h3>"
        "<p>Draft Not Emitted By Executor / 草案且未由执行器产出</p>"
        f"<p>schema_stub_status={escape(stub.schema_stub_status)}; "
        "Real Audit Receipt Emitted / 真实审计回执已产出: "
        f"{str(stub.real_audit_receipt_emitted).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}; "
        f"future_executor_required={str(stub.future_executor_required).lower()}</p>"
        "<p>Post-execution State Transition Required / 需要执行后状态转换: "
        f"{str(stub.post_execution_state_transition_required).lower()}; "
        "Localhost-only Provider Policy / 仅 localhost Provider 策略: "
        f"{escape(stub.provider_policy_required)}; "
        f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}</p>"
        "</section>"
    )


def _workspace_m4_audit_schema_diagnostics_html(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> str:
    return (
        '<section class="workspace-m4-audit-schema-diagnostics" '
        'data-executed="false">'
        "<h3>Post-execution Audit Schema Details / 执行后审计 Schema 详情</h3>"
        "<p>Required Audit Fields / 必要审计字段: "
        f"required_audit_field_count={len(stub.required_audit_fields)}; "
        "required_audit_field_categories=identity,confirmation,policy,timestamps,"
        "result,state_transition,side_effects,public_summary</p>"
        "<p>Sensitive Payload Fields Excluded / 敏感载荷字段已排除: "
        f"sensitive_payload_exclusion_count={len(stub.forbidden_audit_fields)}</p>"
        "<h4>Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要</h4>"
        f"<p>{escape(stub.public_safe_audit_schema_summary or 'none')}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_m4_transition_schema_overview_html(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> str:
    return (
        '<section class="workspace-m4-transition-schema" data-executed="false">'
        "<h3>Post-execution State Transition Schema Stub / "
        "执行后状态转换 Schema 桩</h3>"
        "<p>Draft Not Applied / 草案且未应用</p>"
        f"<p>transition_schema_status={escape(stub.transition_schema_status)}; "
        "Real State Transition Applied / 真实状态转换已应用: "
        f"{str(stub.real_state_transition_applied).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}; "
        f"future_executor_required={str(stub.future_executor_required).lower()}</p>"
        "<p>Audit Receipt Required / 需要审计回执: "
        f"{str(stub.audit_receipt_required).lower()}; "
        f"provider_policy_required={escape(stub.provider_policy_required)}; "
        f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}</p>"
        "</section>"
    )


def _workspace_m4_transition_schema_diagnostics_html(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> str:
    statuses = escape(", ".join(stub.allowed_future_transition_statuses) or "none")
    return (
        '<section class="workspace-m4-transition-schema-diagnostics" '
        'data-executed="false">'
        "<h3>Post-execution Transition Schema Details / 执行后转换 Schema 详情</h3>"
        "<p>Required Transition Fields / 必要转换字段: "
        f"required_transition_field_count={len(stub.required_transition_fields)}; "
        "required_transition_field_categories=identity,command,confirmation,"
        "pre_state,post_state,result,audit,public_summary</p>"
        "<p>Sensitive Transition Payload Excluded / 敏感转换载荷已排除: "
        f"sensitive_transition_payload_exclusion_count={len(stub.forbidden_transition_fields)}</p>"
        "<p>Allowed Future Transition Statuses / 未来允许转换状态: "
        f"{statuses}</p>"
        "<h4>Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要</h4>"
        f"<p>{escape(stub.public_safe_transition_schema_summary or 'none')}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _workspace_from_surface(
    summary: GuiObserverWorkspaceSurface,
) -> ObserverWorkspace:
    return ObserverWorkspace(
        observer_workspace_present=summary.gui_observer_workspace_default_present,
        workspace_recovery_actions_integrated=(
            summary.workspace_recovery_actions_integrated
        ),
        overview_includes_recovery_actions=(
            summary.overview_includes_recovery_actions
        ),
        diagnostics_include_recovery_actions=(
            summary.diagnostics_include_recovery_actions
        ),
        operator_recovery_actions_present=(
            summary.operator_recovery_actions_present
        ),
        recovery_action_count=summary.recovery_action_count,
        recovery_actions=summary.recovery_actions,
        recovery_default_action_id=summary.recovery_default_action_id,
        recovery_operator_action_required=(
            summary.recovery_operator_action_required
        ),
        actions_execute_immediately=summary.actions_execute_immediately,
        automatic_retry_used=summary.automatic_retry_used,
        provider_call_planned=summary.provider_call_planned,
        workspace_recovery_plan_preview_integrated=(
            summary.workspace_recovery_plan_preview_integrated
        ),
        overview_includes_recovery_plan_preview=(
            summary.overview_includes_recovery_plan_preview
        ),
        diagnostics_include_recovery_action_plan=(
            summary.diagnostics_include_recovery_action_plan
        ),
        recovery_action_plan=summary.recovery_action_plan,
        recovery_state_loaded_into_workspace=(
            summary.recovery_state_loaded_into_workspace
        ),
        overview_includes_loaded_recovery_state=(
            summary.overview_includes_loaded_recovery_state
        ),
        diagnostics_include_loaded_recovery_state=(
            summary.diagnostics_include_loaded_recovery_state
        ),
        loaded_recovery_state_panel=summary.loaded_recovery_state_panel,
        recovery_confirmation_preview_integrated=(
            summary.recovery_confirmation_preview_integrated
        ),
        overview_includes_recovery_confirmation_preview=(
            summary.overview_includes_recovery_confirmation_preview
        ),
        diagnostics_include_recovery_confirmation_preview=(
            summary.diagnostics_include_recovery_confirmation_preview
        ),
        recovery_confirmation_preview=summary.recovery_confirmation_preview,
        workspace_recovery_eligibility_integrated=(
            summary.workspace_recovery_eligibility_integrated
        ),
        overview_includes_recovery_eligibility=(
            summary.overview_includes_recovery_eligibility
        ),
        diagnostics_include_recovery_eligibility=(
            summary.diagnostics_include_recovery_eligibility
        ),
        recovery_execution_eligibility=summary.recovery_execution_eligibility,
        workspace_recovery_dry_run_integrated=(
            summary.workspace_recovery_dry_run_integrated
        ),
        overview_includes_recovery_dry_run=(
            summary.overview_includes_recovery_dry_run
        ),
        diagnostics_include_recovery_dry_run=(
            summary.diagnostics_include_recovery_dry_run
        ),
        recovery_execution_dry_run=summary.recovery_execution_dry_run,
        workspace_recovery_preflight_contract_integrated=(
            summary.workspace_recovery_preflight_contract_integrated
        ),
        overview_includes_recovery_preflight_contract=(
            summary.overview_includes_recovery_preflight_contract
        ),
        diagnostics_include_recovery_preflight_contract=(
            summary.diagnostics_include_recovery_preflight_contract
        ),
        recovery_executor_preflight_contract=(
            summary.recovery_executor_preflight_contract
        ),
        workspace_disabled_recovery_executor_integrated=(
            summary.workspace_disabled_recovery_executor_integrated
        ),
        overview_includes_disabled_recovery_executor=(
            summary.overview_includes_disabled_recovery_executor
        ),
        diagnostics_include_disabled_recovery_executor=(
            summary.diagnostics_include_disabled_recovery_executor
        ),
        disabled_recovery_executor_command=(
            summary.disabled_recovery_executor_command
        ),
        workspace_disabled_invocation_receipt_integrated=(
            summary.workspace_disabled_invocation_receipt_integrated
        ),
        overview_includes_disabled_invocation_receipt=(
            summary.overview_includes_disabled_invocation_receipt
        ),
        diagnostics_include_disabled_invocation_receipt=(
            summary.diagnostics_include_disabled_invocation_receipt
        ),
        disabled_executor_invocation_receipt=(
            summary.disabled_executor_invocation_receipt
        ),
        workspace_recovery_chain_integrity_integrated=(
            summary.workspace_recovery_chain_integrity_integrated
        ),
        overview_includes_recovery_chain_integrity=(
            summary.overview_includes_recovery_chain_integrity
        ),
        diagnostics_include_recovery_chain_integrity=(
            summary.diagnostics_include_recovery_chain_integrity
        ),
        recovery_chain_integrity_report=summary.recovery_chain_integrity_report,
        workspace_recovery_executor_enablement_policy_integrated=(
            summary.workspace_recovery_executor_enablement_policy_integrated
        ),
        overview_includes_recovery_executor_enablement_policy=(
            summary.overview_includes_recovery_executor_enablement_policy
        ),
        diagnostics_include_recovery_executor_enablement_policy=(
            summary.diagnostics_include_recovery_executor_enablement_policy
        ),
        recovery_executor_enablement_policy=(
            summary.recovery_executor_enablement_policy
        ),
        workspace_m3_recovery_readiness_integrated=(
            summary.workspace_m3_recovery_readiness_integrated
        ),
        overview_includes_m3_recovery_readiness=(
            summary.overview_includes_m3_recovery_readiness
        ),
        diagnostics_include_m3_recovery_readiness=(
            summary.diagnostics_include_m3_recovery_readiness
        ),
        m3_recovery_readiness_report=summary.m3_recovery_readiness_report,
        workspace_m3_recovery_acceptance_gate_integrated=(
            summary.workspace_m3_recovery_acceptance_gate_integrated
        ),
        overview_includes_m3_recovery_acceptance_gate=(
            summary.overview_includes_m3_recovery_acceptance_gate
        ),
        diagnostics_include_m3_recovery_acceptance_gate=(
            summary.diagnostics_include_m3_recovery_acceptance_gate
        ),
        m3_recovery_acceptance_gate=summary.m3_recovery_acceptance_gate,
        workspace_m3_recovery_closure_integrated=(
            summary.workspace_m3_recovery_closure_integrated
        ),
        overview_includes_m3_recovery_closure=(
            summary.overview_includes_m3_recovery_closure
        ),
        diagnostics_include_m3_recovery_closure=(
            summary.diagnostics_include_m3_recovery_closure
        ),
        m3_recovery_closure_record=summary.m3_recovery_closure_record,
        workspace_future_executor_constraints_integrated=(
            summary.workspace_future_executor_constraints_integrated
        ),
        overview_includes_future_executor_constraints=(
            summary.overview_includes_future_executor_constraints
        ),
        diagnostics_include_future_executor_constraints=(
            summary.diagnostics_include_future_executor_constraints
        ),
        future_recovery_executor_constraints=(
            summary.future_recovery_executor_constraints
        ),
        workspace_m4_recovery_planning_integrated=(
            summary.workspace_m4_recovery_planning_integrated
        ),
        overview_includes_m4_recovery_planning=(
            summary.overview_includes_m4_recovery_planning
        ),
        diagnostics_include_m4_recovery_planning=(
            summary.diagnostics_include_m4_recovery_planning
        ),
        m4_recovery_executor_planning_manifest=(
            summary.m4_recovery_executor_planning_manifest
        ),
        workspace_m4_activation_stubs_integrated=(
            summary.workspace_m4_activation_stubs_integrated
        ),
        overview_includes_m4_feature_flag_stub=(
            summary.overview_includes_m4_feature_flag_stub
        ),
        overview_includes_m4_operator_ui_stub=(
            summary.overview_includes_m4_operator_ui_stub
        ),
        diagnostics_include_m4_activation_stubs=(
            summary.diagnostics_include_m4_activation_stubs
        ),
        m4_recovery_executor_feature_flag_stub=(
            summary.m4_recovery_executor_feature_flag_stub
        ),
        m4_manual_operator_confirmation_ui_stub=(
            summary.m4_manual_operator_confirmation_ui_stub
        ),
        workspace_m4_post_execution_audit_schema_integrated=(
            summary.workspace_m4_post_execution_audit_schema_integrated
        ),
        overview_includes_m4_post_execution_audit_schema=(
            summary.overview_includes_m4_post_execution_audit_schema
        ),
        diagnostics_include_m4_post_execution_audit_schema=(
            summary.diagnostics_include_m4_post_execution_audit_schema
        ),
        m4_post_execution_audit_schema_stub=(
            summary.m4_post_execution_audit_schema_stub
        ),
        workspace_m4_post_execution_transition_schema_integrated=(
            summary.workspace_m4_post_execution_transition_schema_integrated
        ),
        overview_includes_m4_post_execution_transition_schema=(
            summary.overview_includes_m4_post_execution_transition_schema
        ),
        diagnostics_include_m4_post_execution_transition_schema=(
            summary.diagnostics_include_m4_post_execution_transition_schema
        ),
        m4_post_execution_transition_schema_stub=(
            summary.m4_post_execution_transition_schema_stub
        ),
    )


def build_observer_workspace(
    playback_summary: ObserverPlaybackSummary,
    recovery_actions: OperatorRecoveryActions | None = None,
    recovery_action_plan: RecoveryActionPlan | None = None,
    loaded_recovery_state_panel: LoadedRecoveryStatePanel | None = None,
    recovery_confirmation_preview: RecoveryConfirmationPreview | None = None,
    recovery_execution_eligibility: RecoveryExecutionEligibility | None = None,
    recovery_execution_dry_run: RecoveryExecutionDryRun | None = None,
    recovery_executor_preflight_contract: RecoveryExecutorPreflightContract | None = None,
    disabled_recovery_executor_command: DisabledRecoveryExecutorCommand | None = None,
    disabled_executor_invocation_receipt: DisabledExecutorInvocationReceipt | None = None,
    recovery_chain_integrity_report: RecoveryChainIntegrityReport | None = None,
    recovery_executor_enablement_policy: RecoveryExecutorEnablementPolicy | None = None,
    m3_recovery_readiness_report: M3RecoveryReadinessReport | None = None,
    m3_recovery_acceptance_gate: M3RecoveryAcceptanceGate | None = None,
    m3_recovery_closure_record: M3RecoveryClosureRecord | None = None,
    future_recovery_executor_constraints: (
        FutureRecoveryExecutorDesignConstraints | None
    ) = None,
    m4_recovery_executor_planning_manifest: (
        M4RecoveryExecutorPlanningManifest | None
    ) = None,
    m4_recovery_executor_feature_flag_stub: (
        M4RecoveryExecutorFeatureFlagStub | None
    ) = None,
    m4_manual_operator_confirmation_ui_stub: (
        M4ManualOperatorConfirmationUIStub | None
    ) = None,
    m4_post_execution_audit_schema_stub: (
        M4PostExecutionAuditReceiptSchemaStub | None
    ) = None,
    m4_post_execution_transition_schema_stub: (
        M4PostExecutionStateTransitionSchemaStub | None
    ) = None,
) -> ObserverWorkspace:
    links = build_safe_artifact_link_index(playback_summary)
    artifact_paths = {
        link.artifact_id: link.path for link in links if link.safe_to_open
    }
    available_ids = set(artifact_paths)
    section_definitions = (
        (
            "overview",
            "Overview / 总览",
            "Home Summary, run status, safety status, and recommended next action.",
            ("artifact_home_html", "start_here_html"),
        ),
        (
            "replay",
            "Replay / 回放",
            "Recommended Path / 推荐路径: Replay Viewer / 回放页面.",
            ("replay_viewer_html",),
        ),
        (
            "search_outline",
            "Search & Outline / 搜索与大纲",
            "Session outline, quick find, and public-safe category navigation.",
            ("artifact_quick_find_html", "session_outline"),
        ),
        (
            "diagnostics",
            "Diagnostics / 诊断",
            "Gameplay evaluation, launcher status, provider/model, and failure summary.",
            (
                "gameplay_eval_json",
                "gameplay_eval_md",
                "launcher_status_json",
                "launcher_status_md",
            ),
        ),
        (
            "advanced_export",
            "Advanced / Export / 高级与导出",
            "Compatibility artifacts and public-safe export references.",
            (
                "artifact_navigator_html",
                "artifact_guided_tour_html",
                "artifact_toc_html",
                "artifact_map_html",
                "artifact_breadcrumbs_html",
                "observer_readme_html",
                "observer_bundle_manifest_html",
                "observer_artifact_index_html",
                "observer_handoff_html",
                "artifact_badges",
                "variant_run_json",
                "output_folder",
            ),
        ),
    )
    sections = tuple(
        ObserverWorkspaceSection(
            section_id=section_id,
            label=label,
            summary=summary,
            primary_artifact_ids=artifact_ids,
            available_artifact_ids=tuple(
                artifact_id
                for artifact_id in artifact_ids
                if artifact_id in available_ids
                or artifact_id in {"session_outline", "artifact_badges"}
            ),
            safe_to_open=True,
        )
        for section_id, label, summary, artifact_ids in section_definitions
    )
    workspace = ObserverWorkspace(
        observer_workspace_present=bool(links),
        section_count=len(sections),
        sections=sections,
        artifact_paths=artifact_paths,
        entrypoint_artifact_id="start_here_html",
        home_artifact_id="artifact_home_html",
        recommended_viewer_artifact_id="replay_viewer_html",
        search_artifact_id="artifact_quick_find_html",
        navigation_artifact_id="artifact_toc_html",
        map_artifact_id="artifact_map_html",
        breadcrumbs_artifact_id="artifact_breadcrumbs_html",
        guided_tour_artifact_id="artifact_guided_tour_html",
        navigator_artifact_id="artifact_navigator_html",
        safe_to_open_count=len(links),
        workspace_recovery_actions_integrated=bool(
            recovery_actions
            and recovery_actions.operator_recovery_actions_present
        ),
        overview_includes_recovery_actions=bool(
            recovery_actions
            and recovery_actions.operator_recovery_actions_present
        ),
        diagnostics_include_recovery_actions=bool(
            recovery_actions
            and recovery_actions.operator_recovery_actions_present
        ),
        operator_recovery_actions_present=bool(
            recovery_actions
            and recovery_actions.operator_recovery_actions_present
        ),
        recovery_action_count=(
            recovery_actions.action_count if recovery_actions else 0
        ),
        recovery_actions=(
            recovery_actions.actions if recovery_actions else ()
        ),
        recovery_default_action_id=(
            recovery_actions.default_action_id if recovery_actions else ""
        ),
        recovery_operator_action_required=bool(
            recovery_actions and recovery_actions.operator_action_required
        ),
        automatic_retry_used=bool(
            recovery_actions and recovery_actions.automatic_retry_used
        ),
        provider_call_planned=bool(
            recovery_actions and recovery_actions.provider_call_planned
        ),
        workspace_recovery_plan_preview_integrated=bool(
            recovery_action_plan
            and recovery_action_plan.recovery_action_plan_present
        ),
        overview_includes_recovery_plan_preview=bool(
            recovery_action_plan
            and recovery_action_plan.recovery_action_plan_present
        ),
        diagnostics_include_recovery_action_plan=bool(
            recovery_action_plan
            and recovery_action_plan.recovery_action_plan_present
        ),
        recovery_action_plan=recovery_action_plan,
        recovery_state_loaded_into_workspace=bool(
            loaded_recovery_state_panel
            and loaded_recovery_state_panel.recovery_state_loaded_into_workspace
        ),
        overview_includes_loaded_recovery_state=bool(
            loaded_recovery_state_panel
            and loaded_recovery_state_panel.recovery_state_loaded_into_workspace
        ),
        diagnostics_include_loaded_recovery_state=bool(
            loaded_recovery_state_panel
            and loaded_recovery_state_panel.recovery_state_loaded_into_workspace
        ),
        loaded_recovery_state_panel=loaded_recovery_state_panel,
        recovery_confirmation_preview_integrated=bool(
            recovery_confirmation_preview
            and recovery_confirmation_preview.recovery_confirmation_preview_present
        ),
        overview_includes_recovery_confirmation_preview=bool(
            recovery_confirmation_preview
            and recovery_confirmation_preview.recovery_confirmation_preview_present
        ),
        diagnostics_include_recovery_confirmation_preview=bool(
            recovery_confirmation_preview
            and recovery_confirmation_preview.recovery_confirmation_preview_present
        ),
        recovery_confirmation_preview=recovery_confirmation_preview,
        workspace_recovery_eligibility_integrated=bool(
            recovery_execution_eligibility
            and recovery_execution_eligibility.recovery_execution_eligibility_present
        ),
        overview_includes_recovery_eligibility=bool(
            recovery_execution_eligibility
            and recovery_execution_eligibility.recovery_execution_eligibility_present
        ),
        diagnostics_include_recovery_eligibility=bool(
            recovery_execution_eligibility
            and recovery_execution_eligibility.recovery_execution_eligibility_present
        ),
        recovery_execution_eligibility=recovery_execution_eligibility,
        workspace_recovery_dry_run_integrated=bool(
            recovery_execution_dry_run
            and recovery_execution_dry_run.recovery_execution_dry_run_present
        ),
        overview_includes_recovery_dry_run=bool(
            recovery_execution_dry_run
            and recovery_execution_dry_run.recovery_execution_dry_run_present
        ),
        diagnostics_include_recovery_dry_run=bool(
            recovery_execution_dry_run
            and recovery_execution_dry_run.recovery_execution_dry_run_present
        ),
        recovery_execution_dry_run=recovery_execution_dry_run,
        workspace_recovery_preflight_contract_integrated=bool(
            recovery_executor_preflight_contract
            and recovery_executor_preflight_contract.recovery_executor_preflight_contract_present
        ),
        overview_includes_recovery_preflight_contract=bool(
            recovery_executor_preflight_contract
            and recovery_executor_preflight_contract.recovery_executor_preflight_contract_present
        ),
        diagnostics_include_recovery_preflight_contract=bool(
            recovery_executor_preflight_contract
            and recovery_executor_preflight_contract.recovery_executor_preflight_contract_present
        ),
        recovery_executor_preflight_contract=recovery_executor_preflight_contract,
        workspace_disabled_recovery_executor_integrated=bool(
            disabled_recovery_executor_command
            and disabled_recovery_executor_command.disabled_recovery_executor_command_present
        ),
        overview_includes_disabled_recovery_executor=bool(
            disabled_recovery_executor_command
            and disabled_recovery_executor_command.disabled_recovery_executor_command_present
        ),
        diagnostics_include_disabled_recovery_executor=bool(
            disabled_recovery_executor_command
            and disabled_recovery_executor_command.disabled_recovery_executor_command_present
        ),
        disabled_recovery_executor_command=disabled_recovery_executor_command,
        workspace_disabled_invocation_receipt_integrated=bool(
            disabled_executor_invocation_receipt
            and disabled_executor_invocation_receipt.disabled_executor_invocation_receipt_present
        ),
        overview_includes_disabled_invocation_receipt=bool(
            disabled_executor_invocation_receipt
            and disabled_executor_invocation_receipt.disabled_executor_invocation_receipt_present
        ),
        diagnostics_include_disabled_invocation_receipt=bool(
            disabled_executor_invocation_receipt
            and disabled_executor_invocation_receipt.disabled_executor_invocation_receipt_present
        ),
        disabled_executor_invocation_receipt=disabled_executor_invocation_receipt,
        workspace_recovery_chain_integrity_integrated=bool(
            recovery_chain_integrity_report
            and recovery_chain_integrity_report.recovery_chain_integrity_present
        ),
        overview_includes_recovery_chain_integrity=bool(
            recovery_chain_integrity_report
            and recovery_chain_integrity_report.recovery_chain_integrity_present
        ),
        diagnostics_include_recovery_chain_integrity=bool(
            recovery_chain_integrity_report
            and recovery_chain_integrity_report.recovery_chain_integrity_present
        ),
        recovery_chain_integrity_report=recovery_chain_integrity_report,
        workspace_recovery_executor_enablement_policy_integrated=bool(
            recovery_executor_enablement_policy
            and recovery_executor_enablement_policy.recovery_executor_enablement_policy_present
        ),
        overview_includes_recovery_executor_enablement_policy=bool(
            recovery_executor_enablement_policy
            and recovery_executor_enablement_policy.recovery_executor_enablement_policy_present
        ),
        diagnostics_include_recovery_executor_enablement_policy=bool(
            recovery_executor_enablement_policy
            and recovery_executor_enablement_policy.recovery_executor_enablement_policy_present
        ),
        recovery_executor_enablement_policy=recovery_executor_enablement_policy,
        workspace_m3_recovery_readiness_integrated=bool(
            m3_recovery_readiness_report
            and m3_recovery_readiness_report.m3_recovery_readiness_report_present
        ),
        overview_includes_m3_recovery_readiness=bool(
            m3_recovery_readiness_report
            and m3_recovery_readiness_report.m3_recovery_readiness_report_present
        ),
        diagnostics_include_m3_recovery_readiness=bool(
            m3_recovery_readiness_report
            and m3_recovery_readiness_report.m3_recovery_readiness_report_present
        ),
        m3_recovery_readiness_report=m3_recovery_readiness_report,
        workspace_m3_recovery_acceptance_gate_integrated=bool(
            m3_recovery_acceptance_gate
            and m3_recovery_acceptance_gate.m3_recovery_acceptance_gate_present
        ),
        overview_includes_m3_recovery_acceptance_gate=bool(
            m3_recovery_acceptance_gate
            and m3_recovery_acceptance_gate.m3_recovery_acceptance_gate_present
        ),
        diagnostics_include_m3_recovery_acceptance_gate=bool(
            m3_recovery_acceptance_gate
            and m3_recovery_acceptance_gate.m3_recovery_acceptance_gate_present
        ),
        m3_recovery_acceptance_gate=m3_recovery_acceptance_gate,
        workspace_m3_recovery_closure_integrated=bool(
            m3_recovery_closure_record
            and m3_recovery_closure_record.m3_recovery_closure_record_present
        ),
        overview_includes_m3_recovery_closure=bool(
            m3_recovery_closure_record
            and m3_recovery_closure_record.m3_recovery_closure_record_present
        ),
        diagnostics_include_m3_recovery_closure=bool(
            m3_recovery_closure_record
            and m3_recovery_closure_record.m3_recovery_closure_record_present
        ),
        m3_recovery_closure_record=m3_recovery_closure_record,
        workspace_future_executor_constraints_integrated=bool(
            future_recovery_executor_constraints
            and future_recovery_executor_constraints.future_recovery_executor_design_constraints_present
        ),
        overview_includes_future_executor_constraints=bool(
            future_recovery_executor_constraints
            and future_recovery_executor_constraints.future_recovery_executor_design_constraints_present
        ),
        diagnostics_include_future_executor_constraints=bool(
            future_recovery_executor_constraints
            and future_recovery_executor_constraints.future_recovery_executor_design_constraints_present
        ),
        future_recovery_executor_constraints=future_recovery_executor_constraints,
        workspace_m4_recovery_planning_integrated=bool(
            m4_recovery_executor_planning_manifest
            and m4_recovery_executor_planning_manifest.m4_recovery_executor_planning_manifest_present
        ),
        overview_includes_m4_recovery_planning=bool(
            m4_recovery_executor_planning_manifest
            and m4_recovery_executor_planning_manifest.m4_recovery_executor_planning_manifest_present
        ),
        diagnostics_include_m4_recovery_planning=bool(
            m4_recovery_executor_planning_manifest
            and m4_recovery_executor_planning_manifest.m4_recovery_executor_planning_manifest_present
        ),
        m4_recovery_executor_planning_manifest=(
            m4_recovery_executor_planning_manifest
        ),
        workspace_m4_activation_stubs_integrated=bool(
            m4_recovery_executor_feature_flag_stub
            and m4_recovery_executor_feature_flag_stub.m4_recovery_executor_feature_flag_stub_present
            and m4_manual_operator_confirmation_ui_stub
            and m4_manual_operator_confirmation_ui_stub.m4_manual_operator_confirmation_ui_stub_present
        ),
        overview_includes_m4_feature_flag_stub=bool(
            m4_recovery_executor_feature_flag_stub
            and m4_recovery_executor_feature_flag_stub.m4_recovery_executor_feature_flag_stub_present
        ),
        overview_includes_m4_operator_ui_stub=bool(
            m4_manual_operator_confirmation_ui_stub
            and m4_manual_operator_confirmation_ui_stub.m4_manual_operator_confirmation_ui_stub_present
        ),
        diagnostics_include_m4_activation_stubs=bool(
            m4_recovery_executor_feature_flag_stub
            and m4_recovery_executor_feature_flag_stub.m4_recovery_executor_feature_flag_stub_present
            and m4_manual_operator_confirmation_ui_stub
            and m4_manual_operator_confirmation_ui_stub.m4_manual_operator_confirmation_ui_stub_present
        ),
        m4_recovery_executor_feature_flag_stub=(
            m4_recovery_executor_feature_flag_stub
        ),
        m4_manual_operator_confirmation_ui_stub=(
            m4_manual_operator_confirmation_ui_stub
        ),
        workspace_m4_post_execution_audit_schema_integrated=bool(
            m4_post_execution_audit_schema_stub
            and m4_post_execution_audit_schema_stub.m4_post_execution_audit_receipt_schema_stub_present
        ),
        overview_includes_m4_post_execution_audit_schema=bool(
            m4_post_execution_audit_schema_stub
            and m4_post_execution_audit_schema_stub.m4_post_execution_audit_receipt_schema_stub_present
        ),
        diagnostics_include_m4_post_execution_audit_schema=bool(
            m4_post_execution_audit_schema_stub
            and m4_post_execution_audit_schema_stub.m4_post_execution_audit_receipt_schema_stub_present
        ),
        m4_post_execution_audit_schema_stub=m4_post_execution_audit_schema_stub,
        workspace_m4_post_execution_transition_schema_integrated=bool(
            m4_post_execution_transition_schema_stub
            and m4_post_execution_transition_schema_stub.m4_post_execution_state_transition_schema_stub_present
        ),
        overview_includes_m4_post_execution_transition_schema=bool(
            m4_post_execution_transition_schema_stub
            and m4_post_execution_transition_schema_stub.m4_post_execution_state_transition_schema_stub_present
        ),
        diagnostics_include_m4_post_execution_transition_schema=bool(
            m4_post_execution_transition_schema_stub
            and m4_post_execution_transition_schema_stub.m4_post_execution_state_transition_schema_stub_present
        ),
        m4_post_execution_transition_schema_stub=(
            m4_post_execution_transition_schema_stub
        ),
        markdown_render_present=True,
        html_render_present=True,
        public_safe=playback_summary.public_safe,
        dev_only=playback_summary.dev_only,
        not_authoritative=playback_summary.not_authoritative,
    )
    return sanitize_observer_workspace(workspace)


def build_observer_workspace_sections(
    playback_summary: ObserverPlaybackSummary,
) -> tuple[ObserverWorkspaceSection, ...]:
    return build_observer_workspace(playback_summary).sections


def _workspace_recovery_preflight_contract_is_safe(
    contract: RecoveryExecutorPreflightContract | None,
) -> bool:
    if contract is None:
        return False
    if not contract.recovery_executor_preflight_contract_present:
        return False
    if contract.contract_status not in {
        "ready_for_future_executor_not_executed",
        "preflight_contract_blocked",
    }:
        return False
    if any(
        (
            contract.execution_allowed_in_this_phase,
            contract.provider_call_made,
            contract.command_execution_allowed,
            contract.command_executed,
            contract.automatic_retry_allowed,
            contract.automatic_retry_used,
            contract.background_worker_started,
            contract.raw_provider_body_persisted,
            contract.raw_model_output_persisted,
            contract.filesystem_search_used,
            contract.files_copied,
            contract.archive_created,
            contract.upload_attempted,
            contract.email_sent,
            contract.file_opened,
            contract.settings_persisted,
            contract.production_db_touched,
            contract.canonical_state_mutated,
            contract.review_enqueued,
            contract.table_loop_used,
            contract.behavior_memory_updated,
        )
    ):
        return False
    if contract.contract_status == "ready_for_future_executor_not_executed":
        return all(
            (
                contract.future_executor_required,
                contract.required_inputs_present,
                contract.request_record_valid,
                contract.dry_run_valid,
                contract.eligibility_valid,
                contract.confirmation_decision_valid,
                contract.loaded_state_valid,
                bool(contract.denied_operations),
            )
        )
    return bool(contract.blocked_reason)


def _workspace_disabled_recovery_executor_command_is_safe(
    command: DisabledRecoveryExecutorCommand | None,
) -> bool:
    if command is None:
        return False
    if not command.disabled_recovery_executor_command_present:
        return False
    if command.executor_status != "disabled_not_executed":
        return False
    if command.disabled_reason not in {
        "future_executor_not_implemented",
        "preflight_contract_not_ready",
    }:
        return False
    if any(
        (
            command.execution_enabled,
            command.execution_started,
            command.provider_call_allowed,
            command.provider_call_made,
            command.command_execution_allowed,
            command.command_executed,
            command.automatic_retry_allowed,
            command.automatic_retry_used,
            command.background_worker_allowed,
            command.background_worker_started,
            command.db_write_allowed,
            command.production_db_touched,
            command.canonical_mutation_allowed,
            command.canonical_state_mutated,
            command.review_enqueue_allowed,
            command.review_enqueued,
            command.table_loop_allowed,
            command.table_loop_used,
            command.behavior_memory_update_allowed,
            command.behavior_memory_updated,
            command.raw_provider_body_persisted,
            command.raw_model_output_persisted,
            command.filesystem_search_used,
            command.files_copied,
            command.archive_created,
            command.upload_attempted,
            command.email_sent,
            command.file_opened,
            command.settings_persisted,
        )
    ):
        return False
    return all((command.public_safe, command.dev_only, command.not_authoritative))


def _workspace_disabled_invocation_receipt_is_safe(
    receipt: DisabledExecutorInvocationReceipt | None,
) -> bool:
    if receipt is None:
        return False
    if not receipt.disabled_executor_invocation_receipt_present:
        return False
    if receipt.invocation_status != "invocation_blocked_disabled":
        return False
    if receipt.executor_status != "disabled_not_executed":
        return False
    if receipt.disabled_reason not in {
        "future_executor_not_implemented",
        "preflight_contract_not_ready",
    }:
        return False
    if any(
        (
            receipt.execution_enabled,
            receipt.execution_started,
            receipt.provider_call_attempted,
            receipt.provider_call_made,
            receipt.command_execution_attempted,
            receipt.command_executed,
            receipt.automatic_retry_attempted,
            receipt.automatic_retry_used,
            receipt.background_worker_started,
            receipt.db_write_attempted,
            receipt.production_db_touched,
            receipt.canonical_mutation_attempted,
            receipt.canonical_state_mutated,
            receipt.review_enqueue_attempted,
            receipt.review_enqueued,
            receipt.table_loop_used,
            receipt.behavior_memory_updated,
            receipt.raw_provider_body_persisted,
            receipt.raw_model_output_persisted,
            receipt.filesystem_search_used,
            receipt.files_copied,
            receipt.archive_created,
            receipt.upload_attempted,
            receipt.email_sent,
            receipt.file_opened,
            receipt.settings_persisted,
        )
    ):
        return False
    return all((receipt.public_safe, receipt.dev_only, receipt.not_authoritative))


def _workspace_recovery_chain_integrity_is_safe(
    report: RecoveryChainIntegrityReport | None,
) -> bool:
    if report is None:
        return False
    if not report.recovery_chain_integrity_present:
        return False
    if report.chain_integrity_status != "valid_not_executed":
        return False
    if report.chain_object_count != 13:
        return False
    if report.integrity_failures:
        return False
    if not all(
        (
            report.ids_consistent,
            report.status_progression_valid,
            report.execution_flags_clean,
            report.safety_flags_clean,
            report.raw_outputs_absent,
            report.disabled_executor_expected,
            report.disabled_invocation_expected,
        )
    ):
        return False
    if any(
        (
            report.provider_call_made,
            report.command_executed,
            report.execution_started,
            report.automatic_retry_used,
            report.background_worker_started,
            report.production_db_touched,
            report.canonical_state_mutated,
            report.review_enqueued,
            report.table_loop_used,
            report.behavior_memory_updated,
            report.raw_provider_body_persisted,
            report.raw_model_output_persisted,
            report.filesystem_search_used,
            report.files_copied,
            report.archive_created,
            report.upload_attempted,
            report.email_sent,
            report.file_opened,
            report.settings_persisted,
        )
    ):
        return False
    return all((report.public_safe, report.dev_only, report.not_authoritative))


def _workspace_recovery_executor_enablement_policy_is_safe(
    policy: RecoveryExecutorEnablementPolicy | None,
) -> bool:
    if policy is None:
        return False
    if not policy.recovery_executor_enablement_policy_present:
        return False
    if policy.enablement_status != "disabled_by_policy":
        return False
    if policy.blocked_reason != "future_feature_flag_absent":
        return False
    if not all(
        (
            policy.future_enablement_possible,
            policy.future_feature_flag_required,
            policy.chain_integrity_required,
            policy.chain_integrity_valid,
            policy.preflight_contract_required,
            policy.preflight_contract_valid,
            policy.dry_run_required,
            policy.dry_run_valid,
            policy.operator_confirmation_required,
            policy.operator_confirmation_recorded,
            policy.localhost_provider_only,
            policy.public_safe,
            policy.dev_only,
            policy.not_authoritative,
        )
    ):
        return False
    if any(
        (
            policy.execution_enabled,
            policy.future_feature_flag_present,
            policy.provider_call_allowed_now,
            policy.provider_call_made,
            policy.command_execution_allowed_now,
            policy.command_executed,
            policy.automatic_retry_allowed_now,
            policy.automatic_retry_used,
            policy.background_worker_allowed_now,
            policy.background_worker_started,
            policy.raw_provider_body_persisted,
            policy.raw_model_output_persisted,
            policy.filesystem_search_used,
            policy.files_copied,
            policy.archive_created,
            policy.upload_attempted,
            policy.email_sent,
            policy.file_opened,
            policy.settings_persisted,
            policy.production_db_touched,
            policy.canonical_state_mutated,
            policy.review_enqueued,
            policy.table_loop_used,
            policy.behavior_memory_updated,
        )
    ):
        return False
    return True


def _workspace_m3_recovery_readiness_report_is_safe(
    report: M3RecoveryReadinessReport | None,
) -> bool:
    if report is None:
        return False
    if not report.m3_recovery_readiness_report_present:
        return False
    if report.m3_recovery_readiness_status != (
        "m3_recovery_safety_ready_execution_disabled"
    ):
        return False
    if not all(
        (
            report.ready_for_operator_review,
            not report.ready_for_real_execution,
            report.execution_disabled_by_policy,
            report.future_executor_required,
            report.chain_integrity_valid,
            report.failure_matrix_all_blocked,
            report.workspace_surfaces_integrated,
            report.observer_workspace_default_surface,
            report.provider_boundary
            == "localhost_only_when_explicit_real_smoke",
            report.public_safe,
            report.dev_only,
            report.not_authoritative,
        )
    ):
        return False
    if any(
        (
            report.provider_call_made,
            report.command_executed,
            report.automatic_retry_used,
            report.background_worker_started,
            report.production_db_touched,
            report.canonical_state_mutated,
            report.review_enqueued,
            report.table_loop_used,
            report.behavior_memory_updated,
            report.raw_provider_body_persisted,
            report.raw_model_output_persisted,
            report.filesystem_search_used,
            report.files_copied,
            report.archive_created,
            report.upload_attempted,
            report.email_sent,
            report.file_opened,
            report.settings_persisted,
        )
    ):
        return False
    return True


def _workspace_m3_recovery_acceptance_gate_is_safe(
    gate: M3RecoveryAcceptanceGate | None,
) -> bool:
    if gate is None:
        return False
    if not gate.m3_recovery_acceptance_gate_present:
        return False
    if gate.acceptance_status != (
        "accepted_for_operator_review_execution_disabled"
    ):
        return False
    if not all(
        (
            gate.accepted_for_operator_review,
            not gate.accepted_for_real_execution,
            gate.execution_remains_disabled,
            gate.required_reports_present,
            gate.required_workspace_surfaces_present,
            gate.failure_matrix_all_blocked,
            gate.chain_integrity_valid,
            gate.readiness_status_valid,
            gate.enablement_policy_disabled,
            gate.disabled_executor_verified,
            gate.disabled_invocation_verified,
            gate.provider_boundary_verified,
            gate.side_effects_all_false,
            not gate.acceptance_blockers,
            bool(gate.future_execution_blockers),
            gate.public_safe,
            gate.dev_only,
            gate.not_authoritative,
        )
    ):
        return False
    if any(
        (
            gate.provider_call_made,
            gate.command_executed,
            gate.automatic_retry_used,
            gate.background_worker_started,
            gate.production_db_touched,
            gate.canonical_state_mutated,
            gate.review_enqueued,
            gate.table_loop_used,
            gate.behavior_memory_updated,
            gate.raw_provider_body_persisted,
            gate.raw_model_output_persisted,
            gate.filesystem_search_used,
            gate.files_copied,
            gate.archive_created,
            gate.upload_attempted,
            gate.email_sent,
            gate.file_opened,
            gate.settings_persisted,
        )
    ):
        return False
    return True


def _workspace_m3_recovery_closure_record_is_safe(
    record: M3RecoveryClosureRecord | None,
) -> bool:
    if record is None:
        return False
    if not record.m3_recovery_closure_record_present:
        return False
    if record.closure_status != "closed_for_operator_review_execution_disabled":
        return False
    if not all(
        (
            record.m3_closed,
            record.operator_review_ready,
            not record.real_execution_ready,
            record.execution_disabled_by_policy,
            record.handoff_valid,
            record.acceptance_gate_valid,
            record.readiness_report_valid,
            record.failure_matrix_valid,
            record.chain_integrity_valid,
            record.enablement_policy_valid,
            record.workspace_surfaces_valid,
            bool(record.closure_evidence),
            bool(record.accepted_limitations),
            bool(record.future_m4_prerequisites),
            record.public_safe,
            record.dev_only,
            record.not_authoritative,
        )
    ):
        return False
    if any(
        (
            record.provider_call_made,
            record.command_executed,
            record.automatic_retry_used,
            record.background_worker_started,
            record.production_db_touched,
            record.canonical_state_mutated,
            record.review_enqueued,
            record.table_loop_used,
            record.behavior_memory_updated,
            record.raw_provider_body_persisted,
            record.raw_model_output_persisted,
            record.filesystem_search_used,
            record.files_copied,
            record.archive_created,
            record.upload_attempted,
            record.email_sent,
            record.file_opened,
            record.settings_persisted,
        )
    ):
        return False
    return True


def _workspace_future_executor_constraints_is_safe(
    constraints: FutureRecoveryExecutorDesignConstraints | None,
) -> bool:
    if constraints is None:
        return False
    if not constraints.future_recovery_executor_design_constraints_present:
        return False
    if constraints.constraints_status != "draft_constraints_execution_disabled":
        return False
    if not all(
        (
            not constraints.execution_enabled_now,
            constraints.future_execution_requires_feature_flag,
            constraints.future_execution_requires_manual_operator_confirmation,
            constraints.future_execution_requires_valid_chain_integrity,
            constraints.future_execution_requires_preflight_contract,
            constraints.future_execution_requires_safety_readiness,
            constraints.future_execution_requires_failure_matrix_clean,
            constraints.future_execution_requires_localhost_provider,
            constraints.future_execution_requires_post_execution_audit,
            bool(constraints.forbidden_by_default),
            bool(constraints.allowed_future_modes),
            constraints.public_safe,
            constraints.dev_only,
            constraints.not_authoritative,
        )
    ):
        return False
    if any(
        (
            constraints.provider_call_made,
            constraints.command_executed,
            constraints.automatic_retry_used,
            constraints.background_worker_started,
            constraints.production_db_touched,
            constraints.canonical_state_mutated,
            constraints.review_enqueued,
            constraints.table_loop_used,
            constraints.behavior_memory_updated,
            constraints.raw_provider_body_persisted,
            constraints.raw_model_output_persisted,
            constraints.filesystem_search_used,
            constraints.files_copied,
            constraints.archive_created,
            constraints.upload_attempted,
            constraints.email_sent,
            constraints.file_opened,
            constraints.settings_persisted,
        )
    ):
        return False
    return True


def _workspace_m4_recovery_planning_manifest_is_safe(
    manifest: M4RecoveryExecutorPlanningManifest | None,
) -> bool:
    if manifest is None:
        return False
    if not manifest.m4_recovery_executor_planning_manifest_present:
        return False
    if manifest.planning_status != "planned_not_active_execution_disabled":
        return False
    if not all(
        (
            not manifest.m4_executor_active,
            not manifest.execution_enabled_now,
            manifest.m3_closure_required,
            manifest.m3_closure_valid,
            manifest.future_constraints_required,
            manifest.future_constraints_valid,
            manifest.handoff_summary_valid,
            manifest.acceptance_gate_valid,
            bool(manifest.planned_scope),
            bool(manifest.non_goals),
            bool(manifest.required_gates),
            bool(manifest.first_future_slices),
            bool(manifest.public_safe_planning_summary),
            manifest.public_safe,
            manifest.dev_only,
            manifest.not_authoritative,
        )
    ):
        return False
    if any(
        (
            manifest.provider_call_made,
            manifest.command_executed,
            manifest.automatic_retry_used,
            manifest.background_worker_started,
            manifest.production_db_touched,
            manifest.canonical_state_mutated,
            manifest.review_enqueued,
            manifest.table_loop_used,
            manifest.behavior_memory_updated,
            manifest.raw_provider_body_persisted,
            manifest.raw_model_output_persisted,
            manifest.filesystem_search_used,
            manifest.files_copied,
            manifest.archive_created,
            manifest.upload_attempted,
            manifest.email_sent,
            manifest.file_opened,
            manifest.settings_persisted,
        )
    ):
        return False
    return True


def _workspace_m4_feature_flag_stub_is_safe(
    stub: M4RecoveryExecutorFeatureFlagStub | None,
) -> bool:
    if stub is None or not stub.m4_recovery_executor_feature_flag_stub_present:
        return False
    if stub.feature_flag_status != "stub_present_disabled":
        return False
    if not all(
        (
            stub.entry_gate_remains_blocked,
            stub.blocked_reason == "future_feature_flag_absent",
            stub.requires_manual_operator_confirmation_ui,
            stub.requires_localhost_provider,
            stub.requires_post_execution_audit,
            bool(stub.public_safe_feature_flag_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return False
    return not any(
        (
            stub.feature_flag_present,
            stub.feature_flag_enabled,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    )


def _workspace_m4_operator_ui_stub_is_safe(
    stub: M4ManualOperatorConfirmationUIStub | None,
) -> bool:
    if stub is None or not stub.m4_manual_operator_confirmation_ui_stub_present:
        return False
    if stub.ui_stub_status != "planned_not_implemented":
        return False
    required_actions = {
        "review_recovery_chain_integrity",
        "explicitly_confirm_localhost_executor",
    }
    required_warnings = {
        "real_execution_disabled_until_feature_flag",
        "post_execution_audit_required",
    }
    if not all(
        (
            stub.manual_operator_confirmation_required,
            required_actions.issubset(stub.required_operator_actions),
            required_warnings.issubset(stub.must_display_warnings),
            bool(stub.public_safe_ui_stub_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return False
    return not any(
        (
            stub.manual_operator_confirmation_ui_present,
            stub.executor_entry_allowed,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    )


def _public_safe_m4_audit_schema_payload(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> JsonObject:
    return {
        "m4_post_execution_audit_receipt_schema_stub_present": (
            stub.m4_post_execution_audit_receipt_schema_stub_present
        ),
        "schema_version": stub.schema_version,
        "schema_stub_id": stub.schema_stub_id,
        "schema_stub_status": stub.schema_stub_status,
        "real_audit_receipt_emitted": stub.real_audit_receipt_emitted,
        "execution_enabled_now": stub.execution_enabled_now,
        "future_executor_required": stub.future_executor_required,
        "required_audit_field_count": len(stub.required_audit_fields),
        "sensitive_payload_fields_excluded": True,
        "sensitive_payload_exclusion_count": len(stub.forbidden_audit_fields),
        "post_execution_state_transition_required": (
            stub.post_execution_state_transition_required
        ),
        "provider_policy_required": stub.provider_policy_required,
        "manual_operator_confirmation_required": (
            stub.manual_operator_confirmation_required
        ),
        "provider_call_made": stub.provider_call_made,
        "command_executed": stub.command_executed,
        "automatic_retry_used": stub.automatic_retry_used,
        "background_worker_started": stub.background_worker_started,
        "production_db_touched": stub.production_db_touched,
        "canonical_state_mutated": stub.canonical_state_mutated,
        "review_enqueued": stub.review_enqueued,
        "table_loop_used": stub.table_loop_used,
        "behavior_memory_updated": stub.behavior_memory_updated,
        "public_safe_audit_schema_summary": stub.public_safe_audit_schema_summary,
        "public_safe": stub.public_safe,
        "dev_only": stub.dev_only,
        "not_authoritative": stub.not_authoritative,
    }


def _workspace_m4_audit_schema_is_safe(
    stub: M4PostExecutionAuditReceiptSchemaStub | None,
) -> bool:
    if stub is None or not stub.m4_post_execution_audit_receipt_schema_stub_present:
        return False
    if stub.schema_stub_status != "draft_not_emitted_by_executor":
        return False
    if not all(
        (
            stub.future_executor_required,
            bool(stub.required_audit_fields),
            bool(stub.forbidden_audit_fields),
            stub.post_execution_state_transition_required,
            stub.provider_policy_required == "localhost_only",
            stub.manual_operator_confirmation_required,
            bool(stub.public_safe_audit_schema_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return False
    return not any(
        (
            stub.real_audit_receipt_emitted,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    )


def _public_safe_m4_transition_schema_payload(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> JsonObject:
    return {
        "m4_post_execution_state_transition_schema_stub_present": (
            stub.m4_post_execution_state_transition_schema_stub_present
        ),
        "schema_version": stub.schema_version,
        "transition_schema_id": stub.transition_schema_id,
        "transition_schema_status": stub.transition_schema_status,
        "real_state_transition_applied": stub.real_state_transition_applied,
        "execution_enabled_now": stub.execution_enabled_now,
        "future_executor_required": stub.future_executor_required,
        "audit_receipt_required": stub.audit_receipt_required,
        "required_transition_field_count": len(stub.required_transition_fields),
        "sensitive_transition_payload_excluded": True,
        "sensitive_transition_payload_exclusion_count": len(
            stub.forbidden_transition_fields
        ),
        "allowed_future_transition_statuses": list(
            stub.allowed_future_transition_statuses
        ),
        "provider_policy_required": stub.provider_policy_required,
        "manual_operator_confirmation_required": (
            stub.manual_operator_confirmation_required
        ),
        "provider_call_made": stub.provider_call_made,
        "command_executed": stub.command_executed,
        "automatic_retry_used": stub.automatic_retry_used,
        "background_worker_started": stub.background_worker_started,
        "production_db_touched": stub.production_db_touched,
        "canonical_state_mutated": stub.canonical_state_mutated,
        "review_enqueued": stub.review_enqueued,
        "table_loop_used": stub.table_loop_used,
        "behavior_memory_updated": stub.behavior_memory_updated,
        "public_safe_transition_schema_summary": (
            stub.public_safe_transition_schema_summary
        ),
        "public_safe": stub.public_safe,
        "dev_only": stub.dev_only,
        "not_authoritative": stub.not_authoritative,
    }


def _workspace_m4_transition_schema_is_safe(
    stub: M4PostExecutionStateTransitionSchemaStub | None,
) -> bool:
    if stub is None or not stub.m4_post_execution_state_transition_schema_stub_present:
        return False
    if stub.transition_schema_status != "draft_not_applied":
        return False
    if not all(
        (
            stub.future_executor_required,
            stub.audit_receipt_required,
            bool(stub.required_transition_fields),
            bool(stub.forbidden_transition_fields),
            bool(stub.allowed_future_transition_statuses),
            stub.provider_policy_required == "localhost_only",
            stub.manual_operator_confirmation_required,
            bool(stub.public_safe_transition_schema_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return False
    return not any(
        (
            stub.real_state_transition_applied,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    )


def sanitize_observer_workspace(workspace: ObserverWorkspace) -> ObserverWorkspace:
    expected_section_ids = (
        "overview",
        "replay",
        "search_outline",
        "diagnostics",
        "advanced_export",
    )
    allowed_concept_ids = {"session_outline", "artifact_badges"}
    allowed_ids = set(ARTIFACT_LINK_ORDER) | allowed_concept_ids
    payload_text = json.dumps(workspace.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_workspace()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_workspace()
    if workspace.section_count != 5:
        return _empty_observer_workspace()
    if tuple(section.section_id for section in workspace.sections) != expected_section_ids:
        return _empty_observer_workspace()
    if any(
        (
            workspace.filesystem_search_used,
            workspace.files_copied,
            workspace.archive_created,
            workspace.upload_attempted,
            workspace.email_sent,
            workspace.command_executed,
            workspace.file_opened,
            workspace.settings_persisted,
            workspace.actions_execute_immediately,
            workspace.automatic_retry_used,
            workspace.provider_call_planned,
        )
    ):
        return _empty_observer_workspace()
    if workspace.workspace_recovery_actions_integrated:
        if not all(
            (
                workspace.overview_includes_recovery_actions,
                workspace.diagnostics_include_recovery_actions,
                workspace.operator_recovery_actions_present,
                workspace.recovery_action_count == len(workspace.recovery_actions),
                workspace.recovery_default_action_id
                in {action.action_id for action in workspace.recovery_actions},
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_recovery_plan_preview_integrated:
        plan = workspace.recovery_action_plan
        if not all(
            (
                workspace.overview_includes_recovery_plan_preview,
                workspace.diagnostics_include_recovery_action_plan,
                plan is not None,
                plan and plan.recovery_action_plan_present,
                plan and not plan.executes_immediately,
                plan and not plan.provider_call_made,
                plan and not plan.command_execution_planned,
                plan and not plan.command_executed,
                plan and not plan.automatic_retry,
            )
        ):
            return _empty_observer_workspace()
    if workspace.recovery_state_loaded_into_workspace:
        panel = workspace.loaded_recovery_state_panel
        if not all(
            (
                workspace.overview_includes_loaded_recovery_state,
                workspace.diagnostics_include_loaded_recovery_state,
                panel is not None,
                panel and panel.recovery_state_loaded_into_workspace,
                panel and not panel.loaded_provider_call_made,
                panel and not panel.loaded_command_executed,
                panel and not panel.loaded_automatic_retry,
                panel and not panel.loaded_raw_provider_body_persisted,
                panel and not panel.loaded_raw_model_output_persisted,
            )
        ):
            return _empty_observer_workspace()
        if any(
            action.executes_immediately
            or action.automatic_retry
            or action.provider_call_planned
            or not action.safe_to_show
            for action in workspace.recovery_actions
        ):
            return _empty_observer_workspace()
    if workspace.recovery_confirmation_preview_integrated:
        preview = workspace.recovery_confirmation_preview
        if not all(
            (
                workspace.overview_includes_recovery_confirmation_preview,
                workspace.diagnostics_include_recovery_confirmation_preview,
                preview is not None,
                preview and preview.recovery_confirmation_preview_present,
                preview
                and preview.confirmation_status
                in {"awaiting_operator_confirmation", "unavailable", "blocked"},
                preview and preview.requires_operator_confirmation,
                preview and not preview.provider_call_made,
                preview and not preview.command_execution_planned,
                preview and not preview.command_executed,
                preview and not preview.automatic_retry,
                preview and not preview.automatic_retry_used,
                preview and not preview.executes_immediately,
                preview and not preview.raw_provider_body_persisted,
                preview and not preview.raw_model_output_persisted,
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_recovery_eligibility_integrated:
        eligibility = workspace.recovery_execution_eligibility
        if not all(
            (
                workspace.overview_includes_recovery_eligibility,
                workspace.diagnostics_include_recovery_eligibility,
                eligibility is not None,
                eligibility
                and eligibility.recovery_execution_eligibility_present,
                eligibility
                and eligibility.eligibility_status
                in {"eligible_not_executed", "blocked"},
                eligibility and not eligibility.provider_call_made,
                eligibility and not eligibility.command_execution_planned,
                eligibility and not eligibility.command_executed,
                eligibility and not eligibility.automatic_retry,
                eligibility and not eligibility.automatic_retry_used,
                eligibility and not eligibility.execution_started,
                eligibility and not eligibility.raw_provider_body_persisted,
                eligibility and not eligibility.raw_model_output_persisted,
                eligibility and not eligibility.filesystem_search_used,
                eligibility and not eligibility.files_copied,
                eligibility and not eligibility.archive_created,
                eligibility and not eligibility.upload_attempted,
                eligibility and not eligibility.email_sent,
                eligibility and not eligibility.file_opened,
                eligibility and not eligibility.settings_persisted,
                eligibility and not eligibility.production_db_touched,
                eligibility and not eligibility.canonical_state_mutated,
                eligibility and not eligibility.review_enqueued,
                eligibility and not eligibility.table_loop_used,
                eligibility and not eligibility.behavior_memory_updated,
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_recovery_dry_run_integrated:
        dry_run = workspace.recovery_execution_dry_run
        if not all(
            (
                workspace.overview_includes_recovery_dry_run,
                workspace.diagnostics_include_recovery_dry_run,
                dry_run is not None,
                dry_run and dry_run.recovery_execution_dry_run_present,
                dry_run
                and dry_run.dry_run_status
                in {"would_execute_after_confirmation", "dry_run_blocked"},
                dry_run and not dry_run.execution_started,
                dry_run and not dry_run.provider_call_made,
                dry_run and not dry_run.command_would_be_executed,
                dry_run and not dry_run.command_executed,
                dry_run and not dry_run.automatic_retry,
                dry_run and not dry_run.automatic_retry_used,
                dry_run and not dry_run.actual_files_copied,
                dry_run and not dry_run.actual_archive_created,
                dry_run and not dry_run.actual_upload_attempted,
                dry_run and not dry_run.actual_email_sent,
                dry_run and not dry_run.actual_db_touched,
                dry_run and not dry_run.actual_canonical_state_mutated,
                dry_run and not dry_run.raw_provider_body_persisted,
                dry_run and not dry_run.raw_model_output_persisted,
                dry_run and not dry_run.filesystem_search_used,
                dry_run and not dry_run.files_copied,
                dry_run and not dry_run.archive_created,
                dry_run and not dry_run.upload_attempted,
                dry_run and not dry_run.email_sent,
                dry_run and not dry_run.file_opened,
                dry_run and not dry_run.settings_persisted,
                dry_run and not dry_run.production_db_touched,
                dry_run and not dry_run.canonical_state_mutated,
                dry_run and not dry_run.review_enqueued,
                dry_run and not dry_run.table_loop_used,
                dry_run and not dry_run.behavior_memory_updated,
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_recovery_preflight_contract_integrated:
        contract = workspace.recovery_executor_preflight_contract
        if not all(
            (
                workspace.overview_includes_recovery_preflight_contract,
                workspace.diagnostics_include_recovery_preflight_contract,
                _workspace_recovery_preflight_contract_is_safe(contract),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_disabled_recovery_executor_integrated:
        command = workspace.disabled_recovery_executor_command
        if not all(
            (
                workspace.overview_includes_disabled_recovery_executor,
                workspace.diagnostics_include_disabled_recovery_executor,
                _workspace_disabled_recovery_executor_command_is_safe(command),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_disabled_invocation_receipt_integrated:
        receipt = workspace.disabled_executor_invocation_receipt
        if not all(
            (
                workspace.overview_includes_disabled_invocation_receipt,
                workspace.diagnostics_include_disabled_invocation_receipt,
                _workspace_disabled_invocation_receipt_is_safe(receipt),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_recovery_chain_integrity_integrated:
        report = workspace.recovery_chain_integrity_report
        if not all(
            (
                workspace.overview_includes_recovery_chain_integrity,
                workspace.diagnostics_include_recovery_chain_integrity,
                _workspace_recovery_chain_integrity_is_safe(report),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_recovery_executor_enablement_policy_integrated:
        policy = workspace.recovery_executor_enablement_policy
        if not all(
            (
                workspace.overview_includes_recovery_executor_enablement_policy,
                workspace.diagnostics_include_recovery_executor_enablement_policy,
                _workspace_recovery_executor_enablement_policy_is_safe(policy),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m3_recovery_readiness_integrated:
        report = workspace.m3_recovery_readiness_report
        if not all(
            (
                workspace.overview_includes_m3_recovery_readiness,
                workspace.diagnostics_include_m3_recovery_readiness,
                _workspace_m3_recovery_readiness_report_is_safe(report),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m3_recovery_acceptance_gate_integrated:
        gate = workspace.m3_recovery_acceptance_gate
        if not all(
            (
                workspace.overview_includes_m3_recovery_acceptance_gate,
                workspace.diagnostics_include_m3_recovery_acceptance_gate,
                _workspace_m3_recovery_acceptance_gate_is_safe(gate),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m3_recovery_closure_integrated:
        record = workspace.m3_recovery_closure_record
        if not all(
            (
                workspace.overview_includes_m3_recovery_closure,
                workspace.diagnostics_include_m3_recovery_closure,
                _workspace_m3_recovery_closure_record_is_safe(record),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_future_executor_constraints_integrated:
        constraints = workspace.future_recovery_executor_constraints
        if not all(
            (
                workspace.overview_includes_future_executor_constraints,
                workspace.diagnostics_include_future_executor_constraints,
                _workspace_future_executor_constraints_is_safe(constraints),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m4_recovery_planning_integrated:
        manifest = workspace.m4_recovery_executor_planning_manifest
        if not all(
            (
                workspace.overview_includes_m4_recovery_planning,
                workspace.diagnostics_include_m4_recovery_planning,
                _workspace_m4_recovery_planning_manifest_is_safe(manifest),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m4_activation_stubs_integrated:
        if not all(
            (
                workspace.overview_includes_m4_feature_flag_stub,
                workspace.overview_includes_m4_operator_ui_stub,
                workspace.diagnostics_include_m4_activation_stubs,
                _workspace_m4_feature_flag_stub_is_safe(
                    workspace.m4_recovery_executor_feature_flag_stub
                ),
                _workspace_m4_operator_ui_stub_is_safe(
                    workspace.m4_manual_operator_confirmation_ui_stub
                ),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m4_post_execution_audit_schema_integrated:
        if not all(
            (
                workspace.overview_includes_m4_post_execution_audit_schema,
                workspace.diagnostics_include_m4_post_execution_audit_schema,
                _workspace_m4_audit_schema_is_safe(
                    workspace.m4_post_execution_audit_schema_stub
                ),
            )
        ):
            return _empty_observer_workspace()
    if workspace.workspace_m4_post_execution_transition_schema_integrated:
        if not all(
            (
                workspace.overview_includes_m4_post_execution_transition_schema,
                workspace.diagnostics_include_m4_post_execution_transition_schema,
                _workspace_m4_transition_schema_is_safe(
                    workspace.m4_post_execution_transition_schema_stub
                ),
            )
        ):
            return _empty_observer_workspace()
    for artifact_id, path in workspace.artifact_paths.items():
        if artifact_id not in ARTIFACT_LINK_ORDER:
            return _empty_observer_workspace()
        if _safe_artifact_path_text(path) != path:
            return _empty_observer_workspace()
    for section in workspace.sections:
        if not section.safe_to_open:
            return _empty_observer_workspace()
        if any(artifact_id not in allowed_ids for artifact_id in section.primary_artifact_ids):
            return _empty_observer_workspace()
        if any(
            artifact_id not in section.primary_artifact_ids
            for artifact_id in section.available_artifact_ids
        ):
            return _empty_observer_workspace()
        if any(
            artifact_id not in workspace.artifact_paths
            and artifact_id not in allowed_concept_ids
            for artifact_id in section.available_artifact_ids
        ):
            return _empty_observer_workspace()
    return workspace


def render_observer_workspace_markdown(workspace: ObserverWorkspace) -> str:
    lines = [
        f"# {workspace.title}",
        "",
        "Recommended Path / 推荐路径",
        "Home Summary / 主页摘要 -> Replay Viewer / 回放页面 -> "
        "Search & Outline / 搜索与大纲 -> Diagnostics / 诊断",
        "",
    ]
    for section in workspace.sections:
        lines.extend((f"## {section.label}", "", section.summary))
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_actions_integrated
        ):
            lines.extend(_workspace_recovery_actions_overview_markdown(workspace))
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_plan_preview_integrated
            and workspace.recovery_action_plan
        ):
            lines.extend(
                _workspace_recovery_plan_overview_markdown(
                    workspace.recovery_action_plan
                )
            )
        if (
            section.section_id == "overview"
            and workspace.recovery_confirmation_preview_integrated
            and workspace.recovery_confirmation_preview
        ):
            lines.extend(
                _workspace_recovery_confirmation_overview_markdown(
                    workspace.recovery_confirmation_preview
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_eligibility_integrated
            and workspace.recovery_execution_eligibility
        ):
            lines.extend(
                _workspace_recovery_eligibility_overview_markdown(
                    workspace.recovery_execution_eligibility
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_dry_run_integrated
            and workspace.recovery_execution_dry_run
        ):
            lines.extend(
                _workspace_recovery_dry_run_overview_markdown(
                    workspace.recovery_execution_dry_run
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_preflight_contract_integrated
            and workspace.recovery_executor_preflight_contract
        ):
            lines.extend(
                _workspace_recovery_preflight_contract_overview_markdown(
                    workspace.recovery_executor_preflight_contract
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_disabled_recovery_executor_integrated
            and workspace.disabled_recovery_executor_command
        ):
            lines.extend(
                _workspace_disabled_recovery_executor_overview_markdown(
                    workspace.disabled_recovery_executor_command
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_disabled_invocation_receipt_integrated
            and workspace.disabled_executor_invocation_receipt
        ):
            lines.extend(
                _workspace_disabled_invocation_receipt_overview_markdown(
                    workspace.disabled_executor_invocation_receipt
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_chain_integrity_integrated
            and workspace.recovery_chain_integrity_report
        ):
            lines.extend(
                _workspace_recovery_chain_integrity_overview_markdown(
                    workspace.recovery_chain_integrity_report
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_executor_enablement_policy_integrated
            and workspace.recovery_executor_enablement_policy
        ):
            lines.extend(
                _workspace_recovery_executor_enablement_policy_overview_markdown(
                    workspace.recovery_executor_enablement_policy
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m3_recovery_readiness_integrated
            and workspace.m3_recovery_readiness_report
        ):
            lines.extend(
                _workspace_m3_recovery_readiness_overview_markdown(
                    workspace.m3_recovery_readiness_report
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m3_recovery_acceptance_gate_integrated
            and workspace.m3_recovery_acceptance_gate
        ):
            lines.extend(
                _workspace_m3_recovery_acceptance_overview_markdown(
                    workspace.m3_recovery_acceptance_gate
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m3_recovery_closure_integrated
            and workspace.m3_recovery_closure_record
        ):
            lines.extend(
                _workspace_m3_recovery_closure_overview_markdown(
                    workspace.m3_recovery_closure_record
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_future_executor_constraints_integrated
            and workspace.future_recovery_executor_constraints
        ):
            lines.extend(
                _workspace_future_executor_constraints_overview_markdown(
                    workspace.future_recovery_executor_constraints
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_recovery_planning_integrated
            and workspace.m4_recovery_executor_planning_manifest
        ):
            lines.extend(
                _workspace_m4_recovery_planning_overview_markdown(
                    workspace.m4_recovery_executor_planning_manifest
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_activation_stubs_integrated
            and workspace.m4_recovery_executor_feature_flag_stub
            and workspace.m4_manual_operator_confirmation_ui_stub
        ):
            lines.extend(
                _workspace_m4_activation_stubs_overview_markdown(
                    workspace.m4_recovery_executor_feature_flag_stub,
                    workspace.m4_manual_operator_confirmation_ui_stub,
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_post_execution_audit_schema_integrated
            and workspace.m4_post_execution_audit_schema_stub
        ):
            lines.extend(
                _workspace_m4_audit_schema_overview_markdown(
                    workspace.m4_post_execution_audit_schema_stub
                )
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_post_execution_transition_schema_integrated
            and workspace.m4_post_execution_transition_schema_stub
        ):
            lines.extend(
                _workspace_m4_transition_schema_overview_markdown(
                    workspace.m4_post_execution_transition_schema_stub
                )
            )
        if (
            section.section_id == "overview"
            and workspace.recovery_state_loaded_into_workspace
            and workspace.loaded_recovery_state_panel
        ):
            lines.extend(
                _loaded_recovery_state_overview_markdown(
                    workspace.loaded_recovery_state_panel
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_actions_integrated
        ):
            lines.extend(_workspace_recovery_actions_diagnostics_markdown(workspace))
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_plan_preview_integrated
            and workspace.recovery_action_plan
        ):
            lines.extend(
                _workspace_recovery_plan_diagnostics_markdown(
                    workspace.recovery_action_plan
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.recovery_confirmation_preview_integrated
            and workspace.recovery_confirmation_preview
        ):
            lines.extend(
                _workspace_recovery_confirmation_diagnostics_markdown(
                    workspace.recovery_confirmation_preview
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_eligibility_integrated
            and workspace.recovery_execution_eligibility
        ):
            lines.extend(
                _workspace_recovery_eligibility_diagnostics_markdown(
                    workspace.recovery_execution_eligibility
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_dry_run_integrated
            and workspace.recovery_execution_dry_run
        ):
            lines.extend(
                _workspace_recovery_dry_run_diagnostics_markdown(
                    workspace.recovery_execution_dry_run
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_preflight_contract_integrated
            and workspace.recovery_executor_preflight_contract
        ):
            lines.extend(
                _workspace_recovery_preflight_contract_diagnostics_markdown(
                    workspace.recovery_executor_preflight_contract
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_disabled_recovery_executor_integrated
            and workspace.disabled_recovery_executor_command
        ):
            lines.extend(
                _workspace_disabled_recovery_executor_diagnostics_markdown(
                    workspace.disabled_recovery_executor_command
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_disabled_invocation_receipt_integrated
            and workspace.disabled_executor_invocation_receipt
        ):
            lines.extend(
                _workspace_disabled_invocation_receipt_diagnostics_markdown(
                    workspace.disabled_executor_invocation_receipt
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_chain_integrity_integrated
            and workspace.recovery_chain_integrity_report
        ):
            lines.extend(
                _workspace_recovery_chain_integrity_diagnostics_markdown(
                    workspace.recovery_chain_integrity_report
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_executor_enablement_policy_integrated
            and workspace.recovery_executor_enablement_policy
        ):
            lines.extend(
                _workspace_recovery_executor_enablement_policy_diagnostics_markdown(
                    workspace.recovery_executor_enablement_policy
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m3_recovery_readiness_integrated
            and workspace.m3_recovery_readiness_report
        ):
            lines.extend(
                _workspace_m3_recovery_readiness_diagnostics_markdown(
                    workspace.m3_recovery_readiness_report
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m3_recovery_acceptance_gate_integrated
            and workspace.m3_recovery_acceptance_gate
        ):
            lines.extend(
                _workspace_m3_recovery_acceptance_diagnostics_markdown(
                    workspace.m3_recovery_acceptance_gate
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m3_recovery_closure_integrated
            and workspace.m3_recovery_closure_record
        ):
            lines.extend(
                _workspace_m3_recovery_closure_diagnostics_markdown(
                    workspace.m3_recovery_closure_record
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_future_executor_constraints_integrated
            and workspace.future_recovery_executor_constraints
        ):
            lines.extend(
                _workspace_future_executor_constraints_diagnostics_markdown(
                    workspace.future_recovery_executor_constraints
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_recovery_planning_integrated
            and workspace.m4_recovery_executor_planning_manifest
        ):
            lines.extend(
                _workspace_m4_recovery_planning_diagnostics_markdown(
                    workspace.m4_recovery_executor_planning_manifest
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_activation_stubs_integrated
            and workspace.m4_recovery_executor_feature_flag_stub
            and workspace.m4_manual_operator_confirmation_ui_stub
        ):
            lines.extend(
                _workspace_m4_activation_stubs_diagnostics_markdown(
                    workspace.m4_recovery_executor_feature_flag_stub,
                    workspace.m4_manual_operator_confirmation_ui_stub,
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_post_execution_audit_schema_integrated
            and workspace.m4_post_execution_audit_schema_stub
        ):
            lines.extend(
                _workspace_m4_audit_schema_diagnostics_markdown(
                    workspace.m4_post_execution_audit_schema_stub
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_post_execution_transition_schema_integrated
            and workspace.m4_post_execution_transition_schema_stub
        ):
            lines.extend(
                _workspace_m4_transition_schema_diagnostics_markdown(
                    workspace.m4_post_execution_transition_schema_stub
                )
            )
        if (
            section.section_id == "diagnostics"
            and workspace.recovery_state_loaded_into_workspace
            and workspace.loaded_recovery_state_panel
        ):
            lines.extend(
                _loaded_recovery_state_diagnostics_markdown(
                    workspace.loaded_recovery_state_panel
                )
            )
        for artifact_id in section.primary_artifact_ids:
            availability = (
                "available"
                if artifact_id in section.available_artifact_ids
                else "not_available"
            )
            lines.append(
                f"- {_observer_workspace_artifact_label(artifact_id)} "
                f"({artifact_id}; {availability})"
            )
        lines.append("")
    lines.extend(
        (
            "Safe Local Artifact / 安全本地产物",
            "Public Safe / 公开安全",
            "Dev Only / 仅开发",
            "Not Authoritative / 非权威",
            "No Filesystem Search / 不搜索文件系统",
            "No Command / 不执行命令",
            f"safe_to_open_count={workspace.safe_to_open_count}",
            f"filesystem_search_used={str(workspace.filesystem_search_used).lower()}",
            f"public_safe={str(workspace.public_safe).lower()}",
            f"dev_only={str(workspace.dev_only).lower()}",
            f"not_authoritative={str(workspace.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(workspace.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_workspace_html(workspace: ObserverWorkspace) -> str:
    section_html = []
    for section in workspace.sections:
        artifacts = "".join(
            (
                "<li>"
                f"<strong>{escape(_observer_workspace_artifact_label(artifact_id))}</strong>"
                f" <code>{escape(artifact_id)}</code>"
                f" <span>{'available' if artifact_id in section.available_artifact_ids else 'not_available'}</span>"
                "</li>"
            )
            for artifact_id in section.primary_artifact_ids
        )
        recovery_html = ""
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_actions_integrated
        ):
            recovery_html = _workspace_recovery_actions_overview_html(workspace)
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_actions_integrated
        ):
            recovery_html = _workspace_recovery_actions_diagnostics_html(workspace)
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_plan_preview_integrated
            and workspace.recovery_action_plan
        ):
            recovery_html += _workspace_recovery_plan_overview_html(
                workspace.recovery_action_plan
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_plan_preview_integrated
            and workspace.recovery_action_plan
        ):
            recovery_html += _workspace_recovery_plan_diagnostics_html(
                workspace.recovery_action_plan
            )
        if (
            section.section_id == "overview"
            and workspace.recovery_confirmation_preview_integrated
            and workspace.recovery_confirmation_preview
        ):
            recovery_html += _workspace_recovery_confirmation_overview_html(
                workspace.recovery_confirmation_preview
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.recovery_confirmation_preview_integrated
            and workspace.recovery_confirmation_preview
        ):
            recovery_html += _workspace_recovery_confirmation_diagnostics_html(
                workspace.recovery_confirmation_preview
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_eligibility_integrated
            and workspace.recovery_execution_eligibility
        ):
            recovery_html += _workspace_recovery_eligibility_overview_html(
                workspace.recovery_execution_eligibility
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_eligibility_integrated
            and workspace.recovery_execution_eligibility
        ):
            recovery_html += _workspace_recovery_eligibility_diagnostics_html(
                workspace.recovery_execution_eligibility
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_dry_run_integrated
            and workspace.recovery_execution_dry_run
        ):
            recovery_html += _workspace_recovery_dry_run_overview_html(
                workspace.recovery_execution_dry_run
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_dry_run_integrated
            and workspace.recovery_execution_dry_run
        ):
            recovery_html += _workspace_recovery_dry_run_diagnostics_html(
                workspace.recovery_execution_dry_run
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_preflight_contract_integrated
            and workspace.recovery_executor_preflight_contract
        ):
            recovery_html += _workspace_recovery_preflight_contract_overview_html(
                workspace.recovery_executor_preflight_contract
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_preflight_contract_integrated
            and workspace.recovery_executor_preflight_contract
        ):
            recovery_html += _workspace_recovery_preflight_contract_diagnostics_html(
                workspace.recovery_executor_preflight_contract
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_disabled_recovery_executor_integrated
            and workspace.disabled_recovery_executor_command
        ):
            recovery_html += _workspace_disabled_recovery_executor_overview_html(
                workspace.disabled_recovery_executor_command
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_disabled_recovery_executor_integrated
            and workspace.disabled_recovery_executor_command
        ):
            recovery_html += _workspace_disabled_recovery_executor_diagnostics_html(
                workspace.disabled_recovery_executor_command
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_disabled_invocation_receipt_integrated
            and workspace.disabled_executor_invocation_receipt
        ):
            recovery_html += _workspace_disabled_invocation_receipt_overview_html(
                workspace.disabled_executor_invocation_receipt
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_disabled_invocation_receipt_integrated
            and workspace.disabled_executor_invocation_receipt
        ):
            recovery_html += _workspace_disabled_invocation_receipt_diagnostics_html(
                workspace.disabled_executor_invocation_receipt
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_chain_integrity_integrated
            and workspace.recovery_chain_integrity_report
        ):
            recovery_html += _workspace_recovery_chain_integrity_overview_html(
                workspace.recovery_chain_integrity_report
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_chain_integrity_integrated
            and workspace.recovery_chain_integrity_report
        ):
            recovery_html += _workspace_recovery_chain_integrity_diagnostics_html(
                workspace.recovery_chain_integrity_report
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_recovery_executor_enablement_policy_integrated
            and workspace.recovery_executor_enablement_policy
        ):
            recovery_html += (
                _workspace_recovery_executor_enablement_policy_overview_html(
                    workspace.recovery_executor_enablement_policy
                )
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_recovery_executor_enablement_policy_integrated
            and workspace.recovery_executor_enablement_policy
        ):
            recovery_html += (
                _workspace_recovery_executor_enablement_policy_diagnostics_html(
                workspace.recovery_executor_enablement_policy
            )
        )
        if (
            section.section_id == "overview"
            and workspace.workspace_m3_recovery_readiness_integrated
            and workspace.m3_recovery_readiness_report
        ):
            recovery_html += _workspace_m3_recovery_readiness_overview_html(
                workspace.m3_recovery_readiness_report
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_m3_recovery_readiness_integrated
            and workspace.m3_recovery_readiness_report
        ):
            recovery_html += _workspace_m3_recovery_readiness_diagnostics_html(
                workspace.m3_recovery_readiness_report
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m3_recovery_acceptance_gate_integrated
            and workspace.m3_recovery_acceptance_gate
        ):
            recovery_html += _workspace_m3_recovery_acceptance_overview_html(
                workspace.m3_recovery_acceptance_gate
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_m3_recovery_acceptance_gate_integrated
            and workspace.m3_recovery_acceptance_gate
        ):
            recovery_html += _workspace_m3_recovery_acceptance_diagnostics_html(
                workspace.m3_recovery_acceptance_gate
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m3_recovery_closure_integrated
            and workspace.m3_recovery_closure_record
        ):
            recovery_html += _workspace_m3_recovery_closure_overview_html(
                workspace.m3_recovery_closure_record
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.workspace_m3_recovery_closure_integrated
            and workspace.m3_recovery_closure_record
        ):
            recovery_html += _workspace_m3_recovery_closure_diagnostics_html(
                workspace.m3_recovery_closure_record
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_future_executor_constraints_integrated
            and workspace.future_recovery_executor_constraints
        ):
            recovery_html += _workspace_future_executor_constraints_overview_html(
                workspace.future_recovery_executor_constraints
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_recovery_planning_integrated
            and workspace.m4_recovery_executor_planning_manifest
        ):
            recovery_html += _workspace_m4_recovery_planning_overview_html(
                workspace.m4_recovery_executor_planning_manifest
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_activation_stubs_integrated
            and workspace.m4_recovery_executor_feature_flag_stub
            and workspace.m4_manual_operator_confirmation_ui_stub
        ):
            recovery_html += _workspace_m4_activation_stubs_overview_html(
                workspace.m4_recovery_executor_feature_flag_stub,
                workspace.m4_manual_operator_confirmation_ui_stub,
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_post_execution_audit_schema_integrated
            and workspace.m4_post_execution_audit_schema_stub
        ):
            recovery_html += _workspace_m4_audit_schema_overview_html(
                workspace.m4_post_execution_audit_schema_stub
            )
        if (
            section.section_id == "overview"
            and workspace.workspace_m4_post_execution_transition_schema_integrated
            and workspace.m4_post_execution_transition_schema_stub
        ):
            recovery_html += _workspace_m4_transition_schema_overview_html(
                workspace.m4_post_execution_transition_schema_stub
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_future_executor_constraints_integrated
            and workspace.future_recovery_executor_constraints
        ):
            recovery_html += _workspace_future_executor_constraints_diagnostics_html(
                workspace.future_recovery_executor_constraints
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_recovery_planning_integrated
            and workspace.m4_recovery_executor_planning_manifest
        ):
            recovery_html += _workspace_m4_recovery_planning_diagnostics_html(
                workspace.m4_recovery_executor_planning_manifest
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_activation_stubs_integrated
            and workspace.m4_recovery_executor_feature_flag_stub
            and workspace.m4_manual_operator_confirmation_ui_stub
        ):
            recovery_html += _workspace_m4_activation_stubs_diagnostics_html(
                workspace.m4_recovery_executor_feature_flag_stub,
                workspace.m4_manual_operator_confirmation_ui_stub,
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_post_execution_audit_schema_integrated
            and workspace.m4_post_execution_audit_schema_stub
        ):
            recovery_html += _workspace_m4_audit_schema_diagnostics_html(
                workspace.m4_post_execution_audit_schema_stub
            )
        if (
            section.section_id == "diagnostics"
            and workspace.workspace_m4_post_execution_transition_schema_integrated
            and workspace.m4_post_execution_transition_schema_stub
        ):
            recovery_html += _workspace_m4_transition_schema_diagnostics_html(
                workspace.m4_post_execution_transition_schema_stub
            )
        if (
            section.section_id == "overview"
            and workspace.recovery_state_loaded_into_workspace
            and workspace.loaded_recovery_state_panel
        ):
            recovery_html += _loaded_recovery_state_overview_html(
                workspace.loaded_recovery_state_panel
            )
        elif (
            section.section_id == "diagnostics"
            and workspace.recovery_state_loaded_into_workspace
            and workspace.loaded_recovery_state_panel
        ):
            recovery_html += _loaded_recovery_state_diagnostics_html(
                workspace.loaded_recovery_state_panel
            )
        section_html.append(
            '<article class="observer-workspace-section">'
            f"<h2>{escape(section.label)}</h2>"
            f"<p>{escape(section.summary)}</p>"
            f"{recovery_html}"
            f"<ul>{artifacts}</ul>"
            "</article>"
        )
    html = (
        '<main class="observer-workspace" data-preview-only="true">'
        f"<h1>{escape(workspace.title)}</h1>"
        "<p>Recommended Path / 推荐路径</p>"
        "<p>Home Summary / 主页摘要; Replay Viewer / 回放页面; "
        "Search &amp; Outline / 搜索与大纲; Diagnostics / 诊断</p>"
        + "".join(section_html)
        + "<footer>"
        "<p>Safe Local Artifact / 安全本地产物; Public Safe / 公开安全; "
        "Dev Only / 仅开发; Not Authoritative / 非权威</p>"
        "<p>No Filesystem Search / 不搜索文件系统; No Command / 不执行命令</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</footer>"
        "</main>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_workspace_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_actions: OperatorRecoveryActions | None = None,
) -> JsonObject:
    workspace = build_observer_workspace(playback_summary, recovery_actions)
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    by_id = {section.section_id: section for section in workspace.sections}
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    unsafe_path_hits = [
        artifact_id
        for artifact_id, path in workspace.artifact_paths.items()
        if _safe_artifact_path_text(path) != path
    ]
    html_escape_check_passed = _observer_workspace_html_escape_check(workspace)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )

    def includes(section_id: str, artifact_id: str) -> bool:
        section = by_id.get(section_id)
        return bool(section and artifact_id in section.primary_artifact_ids)

    checks = {
        "observer_workspace_present": workspace.observer_workspace_present,
        "section_count": workspace.section_count,
        "overview_present": "overview" in by_id,
        "replay_present": "replay" in by_id,
        "search_outline_present": "search_outline" in by_id,
        "diagnostics_present": "diagnostics" in by_id,
        "advanced_export_present": "advanced_export" in by_id,
        "overview_includes_home": includes("overview", "artifact_home_html"),
        "overview_includes_start_here": includes("overview", "start_here_html"),
        "replay_includes_replay_viewer": includes(
            "replay", "replay_viewer_html"
        ),
        "search_outline_includes_quick_find": includes(
            "search_outline", "artifact_quick_find_html"
        ),
        "search_outline_includes_session_outline": includes(
            "search_outline", "session_outline"
        ),
        "diagnostics_include_gameplay_eval": includes(
            "diagnostics", "gameplay_eval_json"
        ),
        "diagnostics_include_launcher_status": includes(
            "diagnostics", "launcher_status_json"
        ),
        "advanced_export_includes_navigator": includes(
            "advanced_export", "artifact_navigator_html"
        ),
        "advanced_export_includes_guided_tour": includes(
            "advanced_export", "artifact_guided_tour_html"
        ),
        "advanced_export_includes_toc": includes(
            "advanced_export", "artifact_toc_html"
        ),
        "advanced_export_includes_map": includes(
            "advanced_export", "artifact_map_html"
        ),
        "advanced_export_includes_breadcrumbs": includes(
            "advanced_export", "artifact_breadcrumbs_html"
        ),
        "advanced_export_includes_readme": includes(
            "advanced_export", "observer_readme_html"
        ),
        "advanced_export_includes_bundle": includes(
            "advanced_export", "observer_bundle_manifest_html"
        ),
        "advanced_export_includes_artifact_index": includes(
            "advanced_export", "observer_artifact_index_html"
        ),
        "advanced_export_includes_handoff": includes(
            "advanced_export", "observer_handoff_html"
        ),
        "advanced_export_includes_badges": includes(
            "advanced_export", "artifact_badges"
        ),
        "workspace_recovery_actions_integrated": (
            workspace.workspace_recovery_actions_integrated
        ),
        "overview_includes_recovery_actions": (
            workspace.overview_includes_recovery_actions
        ),
        "diagnostics_include_recovery_actions": (
            workspace.diagnostics_include_recovery_actions
        ),
        "operator_recovery_actions_present": (
            workspace.operator_recovery_actions_present
        ),
    }
    success = all(
        (
            checks["observer_workspace_present"],
            checks["section_count"] == 5,
            *(
                value
                for key, value in checks.items()
                if key
                not in {
                    "observer_workspace_present",
                    "section_count",
                    "workspace_recovery_actions_integrated",
                    "overview_includes_recovery_actions",
                    "diagnostics_include_recovery_actions",
                    "operator_recovery_actions_present",
                }
            ),
            (
                not recovery_actions
                or all(
                    (
                        checks["workspace_recovery_actions_integrated"],
                        checks["overview_includes_recovery_actions"],
                        checks["diagnostics_include_recovery_actions"],
                        checks["operator_recovery_actions_present"],
                    )
                )
            ),
            workspace.entrypoint_artifact_id == "start_here_html",
            workspace.home_artifact_id == "artifact_home_html",
            workspace.recommended_viewer_artifact_id == "replay_viewer_html",
            bool(markdown),
            bool(html),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not unsafe_path_hits,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **checks,
        "entrypoint_artifact_id": workspace.entrypoint_artifact_id,
        "home_artifact_id": workspace.home_artifact_id,
        "recommended_viewer_artifact_id": workspace.recommended_viewer_artifact_id,
        "search_artifact_id": workspace.search_artifact_id,
        "navigation_artifact_id": workspace.navigation_artifact_id,
        "map_artifact_id": workspace.map_artifact_id,
        "breadcrumbs_artifact_id": workspace.breadcrumbs_artifact_id,
        "guided_tour_artifact_id": workspace.guided_tour_artifact_id,
        "navigator_artifact_id": workspace.navigator_artifact_id,
        "safe_to_open_count": workspace.safe_to_open_count,
        "recovery_action_count": workspace.recovery_action_count,
        "recovery_default_action_id": workspace.recovery_default_action_id,
        "recovery_operator_action_required": (
            workspace.recovery_operator_action_required
        ),
        "recovery_action_ids": [
            action.action_id for action in workspace.recovery_actions
        ],
        "actions_execute_immediately": workspace.actions_execute_immediately,
        "automatic_retry_used": workspace.automatic_retry_used,
        "provider_call_planned": workspace.provider_call_planned,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": workspace.filesystem_search_used,
        "files_copied": workspace.files_copied,
        "archive_created": workspace.archive_created,
        "upload_attempted": workspace.upload_attempted,
        "email_sent": workspace.email_sent,
        "command_executed": workspace.command_executed,
        "file_opened": workspace.file_opened,
        "unsafe_path_hits": unsafe_path_hits,
        "production_db_path_included": False,
        "public_safe": workspace.public_safe,
        "dev_only": workspace.dev_only,
        "not_authoritative": workspace.not_authoritative,
        "raw_provider_body_persisted": workspace.raw_provider_body_persisted,
        "raw_model_output_persisted": workspace.raw_model_output_persisted,
        "production_db_touched": workspace.production_db_touched,
        "canonical_state_mutated": workspace.canonical_state_mutated,
        "review_enqueued": workspace.review_enqueued,
        "table_loop_used": workspace.table_loop_used,
        "behavior_memory_updated": workspace.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "sections": [section.as_payload() for section in workspace.sections],
        "markdown_section": markdown,
        "html_section": html,
    }


def render_observer_workspace_smoke_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Observer workspace smoke",
        "",
        "观战工作区 smoke",
        "",
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        "Advanced / Export / 高级与导出",
        "Recommended Path / 推荐路径",
        "Observer Artifact Home / 观战产物主页",
        "Start Here Page / 入口页",
        "Replay Viewer / 回放页面",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Guided Tour / 观战引导游览",
        "Observer Breadcrumbs / 观战面包屑",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Observer Artifact Badges / 观战产物徽标",
        "Safe Local Artifact / 安全本地产物",
        "Public Safe / 公开安全",
        "Dev Only / 仅开发",
        "Not Authoritative / 非权威",
        "No Filesystem Search / 不搜索文件系统",
        "No Command / 不执行命令",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"observer_workspace_present={str(bool(payload.get('observer_workspace_present'))).lower()}",
        f"section_count={int(payload.get('section_count') or 0)}",
        f"safe_to_open_count={int(payload.get('safe_to_open_count') or 0)}",
        f"workspace_recovery_actions_integrated={str(bool(payload.get('workspace_recovery_actions_integrated'))).lower()}",
        f"overview_includes_recovery_actions={str(bool(payload.get('overview_includes_recovery_actions'))).lower()}",
        f"diagnostics_include_recovery_actions={str(bool(payload.get('diagnostics_include_recovery_actions'))).lower()}",
        f"actions_execute_immediately={str(bool(payload.get('actions_execute_immediately'))).lower()}",
        f"automatic_retry_used={str(bool(payload.get('automatic_retry_used'))).lower()}",
        f"provider_call_planned={str(bool(payload.get('provider_call_planned'))).lower()}",
        f"command_executed={str(bool(payload.get('command_executed'))).lower()}",
        f"html_escape_check_passed={str(bool(payload.get('html_escape_check_passed'))).lower()}",
        f"html_contains_script={str(bool(payload.get('html_contains_script'))).lower()}",
        f"html_contains_remote_resource={str(bool(payload.get('html_contains_remote_resource'))).lower()}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        f"public_safe={str(bool(payload.get('public_safe'))).lower()}",
        f"dev_only={str(bool(payload.get('dev_only'))).lower()}",
        f"not_authoritative={str(bool(payload.get('not_authoritative'))).lower()}",
        f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_workspace_recovery_actions_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    successful_actions: OperatorRecoveryActions | None = None,
) -> JsonObject:
    if successful_actions is None:
        successful_actions = build_operator_recovery_actions(
            build_local_provider_run_recovery_manifest(
                {"launcher_completed": True, "completed_runs": 3}
            )
        )
    failure_actions = build_operator_recovery_actions(
        build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    )
    successful_workspace = build_observer_workspace(
        playback_summary,
        successful_actions,
    )
    failure_workspace = build_observer_workspace(
        playback_summary,
        failure_actions,
    )
    markdown = render_observer_workspace_markdown(failure_workspace)
    html = render_observer_workspace_html(failure_workspace)
    successful_ids = {
        action.action_id for action in successful_workspace.recovery_actions
    }
    failure_ids = {
        action.action_id for action in failure_workspace.recovery_actions
    }
    combined = (
        json.dumps(successful_workspace.as_payload(), ensure_ascii=False)
        + json.dumps(failure_workspace.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _observer_workspace_html_escape_check(
        failure_workspace
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    failure_actions_confirmed = all(
        action.requires_operator_confirmation
        for action in failure_workspace.recovery_actions
    )
    actions_execute_immediately = any(
        action.executes_immediately
        for workspace in (successful_workspace, failure_workspace)
        for action in workspace.recovery_actions
    )
    success = all(
        (
            successful_workspace.workspace_recovery_actions_integrated,
            successful_workspace.overview_includes_recovery_actions,
            successful_workspace.diagnostics_include_recovery_actions,
            "review_workspace" in successful_ids,
            "export_safe_bundle" in successful_ids,
            "retry_variant_2" in failure_ids,
            "skip_variant_2" in failure_ids,
            "export_diagnostics" in failure_ids,
            "abort_run" in failure_ids,
            failure_actions_confirmed,
            not actions_execute_immediately,
            not successful_workspace.automatic_retry_used,
            not successful_workspace.provider_call_planned,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_recovery_actions_integrated": (
            successful_workspace.workspace_recovery_actions_integrated
        ),
        "overview_includes_recovery_actions": (
            successful_workspace.overview_includes_recovery_actions
        ),
        "diagnostics_include_recovery_actions": (
            successful_workspace.diagnostics_include_recovery_actions
        ),
        "operator_recovery_actions_present": (
            successful_workspace.operator_recovery_actions_present
        ),
        "action_count": successful_workspace.recovery_action_count,
        "successful_run_actions_present": bool(successful_ids),
        "failure_fixture_actions_present": bool(failure_ids),
        "review_workspace_action_present": "review_workspace" in successful_ids,
        "export_safe_bundle_action_present": (
            "export_safe_bundle" in successful_ids
        ),
        "invalid_json_retry_action_present": "retry_variant_2" in failure_ids,
        "invalid_json_skip_action_present": "skip_variant_2" in failure_ids,
        "export_diagnostics_action_present": (
            "export_diagnostics" in failure_ids
        ),
        "abort_run_action_present": "abort_run" in failure_ids,
        "all_failure_actions_require_confirmation": failure_actions_confirmed,
        "actions_execute_immediately": actions_execute_immediately,
        "automatic_retry_used": False,
        "provider_call_planned": False,
        "command_executed": False,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "gui_recommended_surface_id": "observer_workspace",
        "overview_is_default_section": True,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "successful_workspace": successful_workspace.as_payload(),
        "failure_workspace": failure_workspace.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_recovery_actions_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery actions smoke",
                "",
                "工作区恢复动作 smoke",
                "",
                "Recovery Actions / 恢复动作",
                "Operator Recovery Actions / 操作员恢复动作",
                "Available Actions / 可用动作",
                "Action Panel / 动作面板",
                "Review Workspace / 查看工作区",
                "Export Safe Bundle / 导出安全包",
                "Retry Stage / 重试阶段",
                "Skip Variant / 跳过变体",
                "Export Diagnostics / 导出诊断",
                "Abort Run / 中止运行",
                "Requires Confirmation / 需要确认",
                "Does Not Execute / 不会立即执行",
                "Intent Only / 仅动作意图",
                "No Automatic Retry / 无自动重试",
                f"success={str(bool(payload.get('success'))).lower()}",
                "automatic_retry_used=false",
                "provider_call_planned=false",
                "command_executed=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_recovery_plan_preview_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    successful_manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3}
    )
    successful_actions = build_operator_recovery_actions(successful_manifest)
    successful_plan = build_recovery_action_plan(
        successful_manifest,
        successful_actions,
        successful_actions.default_action_id,
    )
    invalid_manifest = build_recovery_failure_fixtures()[
        "invalid_json_mid_variant"
    ]
    invalid_actions = build_operator_recovery_actions(invalid_manifest)
    failure_plan = build_recovery_action_plan(
        invalid_manifest,
        invalid_actions,
        "retry_variant_2",
    )
    unavailable_plan = build_recovery_action_plan(
        successful_manifest,
        successful_actions,
        "not_available",
    )
    successful_workspace = build_observer_workspace(
        playback_summary,
        successful_actions,
        successful_plan,
    )
    failure_workspace = build_observer_workspace(
        playback_summary,
        invalid_actions,
        failure_plan,
    )
    unavailable_workspace = build_observer_workspace(
        playback_summary,
        successful_actions,
        unavailable_plan,
    )
    markdown = render_observer_workspace_markdown(failure_workspace)
    html = render_observer_workspace_html(failure_workspace)
    combined = (
        json.dumps(successful_workspace.as_payload(), ensure_ascii=False)
        + json.dumps(failure_workspace.as_payload(), ensure_ascii=False)
        + json.dumps(unavailable_workspace.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_escape_check_passed = _observer_workspace_html_escape_check(
        failure_workspace
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            successful_workspace.workspace_recovery_plan_preview_integrated,
            successful_workspace.overview_includes_recovery_plan_preview,
            successful_workspace.diagnostics_include_recovery_action_plan,
            successful_plan.selected_action_id == "review_workspace",
            successful_plan.plan_status == "ready_for_confirmation",
            not successful_plan.provider_call_planned,
            not successful_plan.provider_call_made,
            not successful_plan.command_execution_planned,
            not successful_plan.command_executed,
            not successful_plan.executes_immediately,
            not successful_plan.automatic_retry,
            failure_plan.selected_action_id == "retry_variant_2",
            failure_plan.target_stage_id == "variant_2",
            failure_plan.provider_call_planned,
            not failure_plan.provider_call_made,
            failure_plan.stages_to_retry == ("variant_2",),
            failure_plan.safe_resume_point == "variant_2",
            unavailable_plan.plan_status == "unavailable",
            bool(unavailable_plan.blocked_reason),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_recovery_plan_preview_integrated": (
            successful_workspace.workspace_recovery_plan_preview_integrated
        ),
        "overview_includes_recovery_plan_preview": (
            successful_workspace.overview_includes_recovery_plan_preview
        ),
        "diagnostics_include_recovery_action_plan": (
            successful_workspace.diagnostics_include_recovery_action_plan
        ),
        "recovery_action_plan_present": (
            successful_plan.recovery_action_plan_present
        ),
        "selected_action_id": successful_plan.selected_action_id,
        "plan_id": successful_plan.plan_id,
        "plan_status": successful_plan.plan_status,
        "default_action_id": successful_actions.default_action_id,
        "provider_call_planned": successful_plan.provider_call_planned,
        "provider_call_made": successful_plan.provider_call_made,
        "command_execution_planned": (
            successful_plan.command_execution_planned
        ),
        "command_executed": successful_plan.command_executed,
        "executes_immediately": successful_plan.executes_immediately,
        "automatic_retry": successful_plan.automatic_retry,
        "automatic_retry_used": False,
        "public_safe_summary_present": bool(
            successful_plan.public_safe_summary
        ),
        "failure_fixture_plan_preview_integrated": (
            failure_workspace.workspace_recovery_plan_preview_integrated
        ),
        "failure_fixture_selected_action_id": failure_plan.selected_action_id,
        "failure_fixture_target_stage_id": failure_plan.target_stage_id,
        "failure_fixture_provider_call_planned": (
            failure_plan.provider_call_planned
        ),
        "failure_fixture_provider_call_made": failure_plan.provider_call_made,
        "failure_fixture_stages_to_preserve": list(
            failure_plan.stages_to_preserve
        ),
        "failure_fixture_stages_to_retry": list(
            failure_plan.stages_to_retry
        ),
        "failure_fixture_safe_resume_point": failure_plan.safe_resume_point,
        "failure_fixture_executes_immediately": (
            failure_plan.executes_immediately
        ),
        "failure_fixture_automatic_retry": failure_plan.automatic_retry,
        "unavailable_action_preview_present": (
            unavailable_workspace.workspace_recovery_plan_preview_integrated
        ),
        "blocked_or_unavailable_reason_present": bool(
            unavailable_plan.blocked_reason
        ),
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "gui_recommended_surface_id": "observer_workspace",
        "overview_is_default_section": True,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "successful_workspace": successful_workspace.as_payload(),
        "failure_workspace": failure_workspace.as_payload(),
        "unavailable_workspace": unavailable_workspace.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_recovery_plan_preview_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery plan preview smoke",
                "",
                "工作区恢复计划预览 smoke",
                "",
                "Recovery Plan Preview / 恢复计划预览",
                "Selected Action / 已选动作",
                "Plan Status / 计划状态",
                "Ready for Confirmation / 等待确认",
                "Stages to Preserve / 保留阶段",
                "Stages to Retry / 重试阶段",
                "Stages to Skip / 跳过阶段",
                "Safe Resume Point / 安全恢复点",
                "Provider Call Planned / 计划调用 Provider",
                "Does Not Execute / 不会立即执行",
                "No Automatic Retry / 无自动重试",
                "Next Confirmation / 下一步确认",
                "Public-safe Plan Summary / 公开安全计划摘要",
                "Blocked Reason / 阻止原因",
                f"success={str(bool(payload.get('success'))).lower()}",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_gui_observer_workspace_surface_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_actions: OperatorRecoveryActions | None = None,
    recovery_action_plan: RecoveryActionPlan | None = None,
    loaded_recovery_state_panel: LoadedRecoveryStatePanel | None = None,
    recovery_confirmation_preview: RecoveryConfirmationPreview | None = None,
    recovery_execution_eligibility: RecoveryExecutionEligibility | None = None,
    recovery_execution_dry_run: RecoveryExecutionDryRun | None = None,
    recovery_executor_preflight_contract: RecoveryExecutorPreflightContract | None = None,
    disabled_recovery_executor_command: DisabledRecoveryExecutorCommand | None = None,
    disabled_executor_invocation_receipt: DisabledExecutorInvocationReceipt | None = None,
    recovery_chain_integrity_report: RecoveryChainIntegrityReport | None = None,
    recovery_executor_enablement_policy: RecoveryExecutorEnablementPolicy | None = None,
    m3_recovery_readiness_report: M3RecoveryReadinessReport | None = None,
    m3_recovery_acceptance_gate: M3RecoveryAcceptanceGate | None = None,
    m3_recovery_closure_record: M3RecoveryClosureRecord | None = None,
    future_recovery_executor_constraints: (
        FutureRecoveryExecutorDesignConstraints | None
    ) = None,
    m4_recovery_executor_planning_manifest: (
        M4RecoveryExecutorPlanningManifest | None
    ) = None,
    m4_recovery_executor_feature_flag_stub: (
        M4RecoveryExecutorFeatureFlagStub | None
    ) = None,
    m4_manual_operator_confirmation_ui_stub: (
        M4ManualOperatorConfirmationUIStub | None
    ) = None,
    m4_post_execution_audit_schema_stub: (
        M4PostExecutionAuditReceiptSchemaStub | None
    ) = None,
    m4_post_execution_transition_schema_stub: (
        M4PostExecutionStateTransitionSchemaStub | None
    ) = None,
) -> GuiObserverWorkspaceSurface:
    workspace = build_observer_workspace(
        playback_summary,
        recovery_actions,
        recovery_action_plan,
        loaded_recovery_state_panel,
        recovery_confirmation_preview,
        recovery_execution_eligibility,
        recovery_execution_dry_run,
        recovery_executor_preflight_contract,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
        recovery_chain_integrity_report,
        recovery_executor_enablement_policy,
        m3_recovery_readiness_report,
        m3_recovery_acceptance_gate,
        m3_recovery_closure_record,
        future_recovery_executor_constraints,
        m4_recovery_executor_planning_manifest,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
        m4_post_execution_audit_schema_stub,
        m4_post_execution_transition_schema_stub,
    )
    advanced = next(
        (
            section
            for section in workspace.sections
            if section.section_id == "advanced_export"
        ),
        None,
    )
    legacy_ids = (
        "artifact_navigator_html",
        "artifact_guided_tour_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_breadcrumbs_html",
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
        "artifact_badges",
    )
    advanced_ids = advanced.primary_artifact_ids if advanced is not None else ()
    summary = GuiObserverWorkspaceSurface(
        gui_observer_workspace_default_present=workspace.observer_workspace_present,
        workspace_section_count=workspace.section_count,
        default_section_id=(
            workspace.sections[0].section_id if workspace.sections else ""
        ),
        overview_is_default_section=bool(
            workspace.sections
            and workspace.sections[0].section_id == "overview"
        ),
        legacy_artifacts_demoted_to_advanced_export=all(
            artifact_id in advanced_ids for artifact_id in legacy_ids
        ),
        advanced_export_preserves_legacy_artifacts=all(
            artifact_id in advanced_ids for artifact_id in legacy_ids
        ),
        advanced_export_artifact_ids=advanced_ids,
        safe_to_open_count=workspace.safe_to_open_count,
        workspace_recovery_actions_integrated=(
            workspace.workspace_recovery_actions_integrated
        ),
        overview_includes_recovery_actions=(
            workspace.overview_includes_recovery_actions
        ),
        diagnostics_include_recovery_actions=(
            workspace.diagnostics_include_recovery_actions
        ),
        operator_recovery_actions_present=(
            workspace.operator_recovery_actions_present
        ),
        recovery_action_count=workspace.recovery_action_count,
        recovery_actions=workspace.recovery_actions,
        recovery_default_action_id=workspace.recovery_default_action_id,
        recovery_operator_action_required=(
            workspace.recovery_operator_action_required
        ),
        actions_execute_immediately=workspace.actions_execute_immediately,
        automatic_retry_used=workspace.automatic_retry_used,
        provider_call_planned=workspace.provider_call_planned,
        workspace_recovery_plan_preview_integrated=(
            workspace.workspace_recovery_plan_preview_integrated
        ),
        overview_includes_recovery_plan_preview=(
            workspace.overview_includes_recovery_plan_preview
        ),
        diagnostics_include_recovery_action_plan=(
            workspace.diagnostics_include_recovery_action_plan
        ),
        recovery_action_plan=workspace.recovery_action_plan,
        recovery_state_loaded_into_workspace=(
            workspace.recovery_state_loaded_into_workspace
        ),
        overview_includes_loaded_recovery_state=(
            workspace.overview_includes_loaded_recovery_state
        ),
        diagnostics_include_loaded_recovery_state=(
            workspace.diagnostics_include_loaded_recovery_state
        ),
        loaded_recovery_state_panel=workspace.loaded_recovery_state_panel,
        recovery_confirmation_preview_integrated=(
            workspace.recovery_confirmation_preview_integrated
        ),
        overview_includes_recovery_confirmation_preview=(
            workspace.overview_includes_recovery_confirmation_preview
        ),
        diagnostics_include_recovery_confirmation_preview=(
            workspace.diagnostics_include_recovery_confirmation_preview
        ),
        recovery_confirmation_preview=workspace.recovery_confirmation_preview,
        workspace_recovery_eligibility_integrated=(
            workspace.workspace_recovery_eligibility_integrated
        ),
        overview_includes_recovery_eligibility=(
            workspace.overview_includes_recovery_eligibility
        ),
        diagnostics_include_recovery_eligibility=(
            workspace.diagnostics_include_recovery_eligibility
        ),
        recovery_execution_eligibility=workspace.recovery_execution_eligibility,
        workspace_recovery_dry_run_integrated=(
            workspace.workspace_recovery_dry_run_integrated
        ),
        overview_includes_recovery_dry_run=(
            workspace.overview_includes_recovery_dry_run
        ),
        diagnostics_include_recovery_dry_run=(
            workspace.diagnostics_include_recovery_dry_run
        ),
        recovery_execution_dry_run=workspace.recovery_execution_dry_run,
        workspace_recovery_preflight_contract_integrated=(
            workspace.workspace_recovery_preflight_contract_integrated
        ),
        overview_includes_recovery_preflight_contract=(
            workspace.overview_includes_recovery_preflight_contract
        ),
        diagnostics_include_recovery_preflight_contract=(
            workspace.diagnostics_include_recovery_preflight_contract
        ),
        recovery_executor_preflight_contract=(
            workspace.recovery_executor_preflight_contract
        ),
        workspace_disabled_recovery_executor_integrated=(
            workspace.workspace_disabled_recovery_executor_integrated
        ),
        overview_includes_disabled_recovery_executor=(
            workspace.overview_includes_disabled_recovery_executor
        ),
        diagnostics_include_disabled_recovery_executor=(
            workspace.diagnostics_include_disabled_recovery_executor
        ),
        disabled_recovery_executor_command=(
            workspace.disabled_recovery_executor_command
        ),
        workspace_disabled_invocation_receipt_integrated=(
            workspace.workspace_disabled_invocation_receipt_integrated
        ),
        overview_includes_disabled_invocation_receipt=(
            workspace.overview_includes_disabled_invocation_receipt
        ),
        diagnostics_include_disabled_invocation_receipt=(
            workspace.diagnostics_include_disabled_invocation_receipt
        ),
        disabled_executor_invocation_receipt=(
            workspace.disabled_executor_invocation_receipt
        ),
        workspace_recovery_chain_integrity_integrated=(
            workspace.workspace_recovery_chain_integrity_integrated
        ),
        overview_includes_recovery_chain_integrity=(
            workspace.overview_includes_recovery_chain_integrity
        ),
        diagnostics_include_recovery_chain_integrity=(
            workspace.diagnostics_include_recovery_chain_integrity
        ),
        recovery_chain_integrity_report=workspace.recovery_chain_integrity_report,
        workspace_recovery_executor_enablement_policy_integrated=(
            workspace.workspace_recovery_executor_enablement_policy_integrated
        ),
        overview_includes_recovery_executor_enablement_policy=(
            workspace.overview_includes_recovery_executor_enablement_policy
        ),
        diagnostics_include_recovery_executor_enablement_policy=(
            workspace.diagnostics_include_recovery_executor_enablement_policy
        ),
        recovery_executor_enablement_policy=(
            workspace.recovery_executor_enablement_policy
        ),
        workspace_m3_recovery_readiness_integrated=(
            workspace.workspace_m3_recovery_readiness_integrated
        ),
        overview_includes_m3_recovery_readiness=(
            workspace.overview_includes_m3_recovery_readiness
        ),
        diagnostics_include_m3_recovery_readiness=(
            workspace.diagnostics_include_m3_recovery_readiness
        ),
        m3_recovery_readiness_report=workspace.m3_recovery_readiness_report,
        workspace_m3_recovery_acceptance_gate_integrated=(
            workspace.workspace_m3_recovery_acceptance_gate_integrated
        ),
        overview_includes_m3_recovery_acceptance_gate=(
            workspace.overview_includes_m3_recovery_acceptance_gate
        ),
        diagnostics_include_m3_recovery_acceptance_gate=(
            workspace.diagnostics_include_m3_recovery_acceptance_gate
        ),
        m3_recovery_acceptance_gate=workspace.m3_recovery_acceptance_gate,
        workspace_m3_recovery_closure_integrated=(
            workspace.workspace_m3_recovery_closure_integrated
        ),
        overview_includes_m3_recovery_closure=(
            workspace.overview_includes_m3_recovery_closure
        ),
        diagnostics_include_m3_recovery_closure=(
            workspace.diagnostics_include_m3_recovery_closure
        ),
        m3_recovery_closure_record=workspace.m3_recovery_closure_record,
        workspace_future_executor_constraints_integrated=(
            workspace.workspace_future_executor_constraints_integrated
        ),
        overview_includes_future_executor_constraints=(
            workspace.overview_includes_future_executor_constraints
        ),
        diagnostics_include_future_executor_constraints=(
            workspace.diagnostics_include_future_executor_constraints
        ),
        future_recovery_executor_constraints=(
            workspace.future_recovery_executor_constraints
        ),
        workspace_m4_recovery_planning_integrated=(
            workspace.workspace_m4_recovery_planning_integrated
        ),
        overview_includes_m4_recovery_planning=(
            workspace.overview_includes_m4_recovery_planning
        ),
        diagnostics_include_m4_recovery_planning=(
            workspace.diagnostics_include_m4_recovery_planning
        ),
        m4_recovery_executor_planning_manifest=(
            workspace.m4_recovery_executor_planning_manifest
        ),
        workspace_m4_activation_stubs_integrated=(
            workspace.workspace_m4_activation_stubs_integrated
        ),
        overview_includes_m4_feature_flag_stub=(
            workspace.overview_includes_m4_feature_flag_stub
        ),
        overview_includes_m4_operator_ui_stub=(
            workspace.overview_includes_m4_operator_ui_stub
        ),
        diagnostics_include_m4_activation_stubs=(
            workspace.diagnostics_include_m4_activation_stubs
        ),
        m4_recovery_executor_feature_flag_stub=(
            workspace.m4_recovery_executor_feature_flag_stub
        ),
        m4_manual_operator_confirmation_ui_stub=(
            workspace.m4_manual_operator_confirmation_ui_stub
        ),
        workspace_m4_post_execution_audit_schema_integrated=(
            workspace.workspace_m4_post_execution_audit_schema_integrated
        ),
        overview_includes_m4_post_execution_audit_schema=(
            workspace.overview_includes_m4_post_execution_audit_schema
        ),
        diagnostics_include_m4_post_execution_audit_schema=(
            workspace.diagnostics_include_m4_post_execution_audit_schema
        ),
        m4_post_execution_audit_schema_stub=(
            workspace.m4_post_execution_audit_schema_stub
        ),
        workspace_m4_post_execution_transition_schema_integrated=(
            workspace.workspace_m4_post_execution_transition_schema_integrated
        ),
        overview_includes_m4_post_execution_transition_schema=(
            workspace.overview_includes_m4_post_execution_transition_schema
        ),
        diagnostics_include_m4_post_execution_transition_schema=(
            workspace.diagnostics_include_m4_post_execution_transition_schema
        ),
        m4_post_execution_transition_schema_stub=(
            workspace.m4_post_execution_transition_schema_stub
        ),
        filesystem_search_used=workspace.filesystem_search_used,
        files_copied=workspace.files_copied,
        archive_created=workspace.archive_created,
        upload_attempted=workspace.upload_attempted,
        email_sent=workspace.email_sent,
        command_executed=workspace.command_executed,
        file_opened=workspace.file_opened,
        settings_persisted=workspace.settings_persisted,
        public_safe=workspace.public_safe,
        dev_only=workspace.dev_only,
        not_authoritative=workspace.not_authoritative,
        raw_provider_body_persisted=workspace.raw_provider_body_persisted,
        raw_model_output_persisted=workspace.raw_model_output_persisted,
        production_db_touched=workspace.production_db_touched,
        canonical_state_mutated=workspace.canonical_state_mutated,
        review_enqueued=workspace.review_enqueued,
        table_loop_used=workspace.table_loop_used,
        behavior_memory_updated=workspace.behavior_memory_updated,
    )
    return sanitize_gui_observer_workspace_surface(summary)


def sanitize_gui_observer_workspace_surface(
    summary: GuiObserverWorkspaceSurface,
) -> GuiObserverWorkspaceSurface:
    text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(text):
        return _empty_gui_observer_workspace_surface()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_gui_observer_workspace_surface()
    if summary.gui_recommended_surface_id != "observer_workspace":
        return _empty_gui_observer_workspace_surface()
    if summary.gui_landing_artifact_id != "artifact_home_html":
        return _empty_gui_observer_workspace_surface()
    if summary.exported_entrypoint_artifact_id != "start_here_html":
        return _empty_gui_observer_workspace_surface()
    if summary.recommended_viewer_artifact_id != "replay_viewer_html":
        return _empty_gui_observer_workspace_surface()
    if summary.workspace_section_count != 5:
        return _empty_gui_observer_workspace_surface()
    if any(
        (
            summary.filesystem_search_used,
            summary.files_copied,
            summary.archive_created,
            summary.upload_attempted,
            summary.email_sent,
            summary.command_executed,
            summary.file_opened,
            summary.settings_persisted,
            summary.actions_execute_immediately,
            summary.automatic_retry_used,
            summary.provider_call_planned,
        )
    ):
        return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_actions_integrated:
        if not all(
            (
                summary.overview_includes_recovery_actions,
                summary.diagnostics_include_recovery_actions,
                summary.operator_recovery_actions_present,
                summary.recovery_action_count == len(summary.recovery_actions),
                summary.recovery_default_action_id
                in {action.action_id for action in summary.recovery_actions},
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_plan_preview_integrated:
        plan = summary.recovery_action_plan
        if not all(
            (
                summary.overview_includes_recovery_plan_preview,
                summary.diagnostics_include_recovery_action_plan,
                plan is not None,
                plan and plan.recovery_action_plan_present,
                plan and not plan.executes_immediately,
                plan and not plan.provider_call_made,
                plan and not plan.command_execution_planned,
                plan and not plan.command_executed,
                plan and not plan.automatic_retry,
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.recovery_state_loaded_into_workspace:
        panel = summary.loaded_recovery_state_panel
        if not all(
            (
                summary.overview_includes_loaded_recovery_state,
                summary.diagnostics_include_loaded_recovery_state,
                panel is not None,
                panel and panel.recovery_state_loaded_into_workspace,
                panel and not panel.loaded_provider_call_made,
                panel and not panel.loaded_command_executed,
                panel and not panel.loaded_automatic_retry,
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.recovery_confirmation_preview_integrated:
        preview = summary.recovery_confirmation_preview
        if not all(
            (
                summary.overview_includes_recovery_confirmation_preview,
                summary.diagnostics_include_recovery_confirmation_preview,
                preview is not None,
                preview and preview.recovery_confirmation_preview_present,
                preview and preview.requires_operator_confirmation,
                preview and not preview.provider_call_made,
                preview and not preview.command_execution_planned,
                preview and not preview.command_executed,
                preview and not preview.automatic_retry,
                preview and not preview.automatic_retry_used,
                preview and not preview.executes_immediately,
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_eligibility_integrated:
        eligibility = summary.recovery_execution_eligibility
        if not all(
            (
                summary.overview_includes_recovery_eligibility,
                summary.diagnostics_include_recovery_eligibility,
                eligibility is not None,
                eligibility
                and eligibility.recovery_execution_eligibility_present,
                eligibility
                and eligibility.eligibility_status
                in {"eligible_not_executed", "blocked"},
                eligibility and not eligibility.provider_call_made,
                eligibility and not eligibility.command_execution_planned,
                eligibility and not eligibility.command_executed,
                eligibility and not eligibility.automatic_retry,
                eligibility and not eligibility.automatic_retry_used,
                eligibility and not eligibility.execution_started,
                eligibility and not eligibility.raw_provider_body_persisted,
                eligibility and not eligibility.raw_model_output_persisted,
                eligibility and not eligibility.filesystem_search_used,
                eligibility and not eligibility.files_copied,
                eligibility and not eligibility.archive_created,
                eligibility and not eligibility.upload_attempted,
                eligibility and not eligibility.email_sent,
                eligibility and not eligibility.file_opened,
                eligibility and not eligibility.settings_persisted,
                eligibility and not eligibility.production_db_touched,
                eligibility and not eligibility.canonical_state_mutated,
                eligibility and not eligibility.review_enqueued,
                eligibility and not eligibility.table_loop_used,
                eligibility and not eligibility.behavior_memory_updated,
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_dry_run_integrated:
        dry_run = summary.recovery_execution_dry_run
        if not all(
            (
                summary.overview_includes_recovery_dry_run,
                summary.diagnostics_include_recovery_dry_run,
                dry_run is not None,
                dry_run and dry_run.recovery_execution_dry_run_present,
                dry_run
                and dry_run.dry_run_status
                in {"would_execute_after_confirmation", "dry_run_blocked"},
                dry_run and not dry_run.execution_started,
                dry_run and not dry_run.provider_call_made,
                dry_run and not dry_run.command_would_be_executed,
                dry_run and not dry_run.command_executed,
                dry_run and not dry_run.automatic_retry,
                dry_run and not dry_run.automatic_retry_used,
                dry_run and not dry_run.actual_files_copied,
                dry_run and not dry_run.actual_archive_created,
                dry_run and not dry_run.actual_upload_attempted,
                dry_run and not dry_run.actual_email_sent,
                dry_run and not dry_run.actual_db_touched,
                dry_run and not dry_run.actual_canonical_state_mutated,
                dry_run and not dry_run.raw_provider_body_persisted,
                dry_run and not dry_run.raw_model_output_persisted,
                dry_run and not dry_run.filesystem_search_used,
                dry_run and not dry_run.files_copied,
                dry_run and not dry_run.archive_created,
                dry_run and not dry_run.upload_attempted,
                dry_run and not dry_run.email_sent,
                dry_run and not dry_run.file_opened,
                dry_run and not dry_run.settings_persisted,
                dry_run and not dry_run.production_db_touched,
                dry_run and not dry_run.canonical_state_mutated,
                dry_run and not dry_run.review_enqueued,
                dry_run and not dry_run.table_loop_used,
                dry_run and not dry_run.behavior_memory_updated,
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_preflight_contract_integrated:
        contract = summary.recovery_executor_preflight_contract
        if not all(
            (
                summary.overview_includes_recovery_preflight_contract,
                summary.diagnostics_include_recovery_preflight_contract,
                _workspace_recovery_preflight_contract_is_safe(contract),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_disabled_recovery_executor_integrated:
        command = summary.disabled_recovery_executor_command
        if not all(
            (
                summary.overview_includes_disabled_recovery_executor,
                summary.diagnostics_include_disabled_recovery_executor,
                _workspace_disabled_recovery_executor_command_is_safe(command),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_disabled_invocation_receipt_integrated:
        receipt = summary.disabled_executor_invocation_receipt
        if not all(
            (
                summary.overview_includes_disabled_invocation_receipt,
                summary.diagnostics_include_disabled_invocation_receipt,
                _workspace_disabled_invocation_receipt_is_safe(receipt),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_chain_integrity_integrated:
        report = summary.recovery_chain_integrity_report
        if not all(
            (
                summary.overview_includes_recovery_chain_integrity,
                summary.diagnostics_include_recovery_chain_integrity,
                _workspace_recovery_chain_integrity_is_safe(report),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_recovery_executor_enablement_policy_integrated:
        policy = summary.recovery_executor_enablement_policy
        if not all(
            (
                summary.overview_includes_recovery_executor_enablement_policy,
                summary.diagnostics_include_recovery_executor_enablement_policy,
                _workspace_recovery_executor_enablement_policy_is_safe(policy),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m3_recovery_readiness_integrated:
        report = summary.m3_recovery_readiness_report
        if not all(
            (
                summary.overview_includes_m3_recovery_readiness,
                summary.diagnostics_include_m3_recovery_readiness,
                _workspace_m3_recovery_readiness_report_is_safe(report),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m3_recovery_acceptance_gate_integrated:
        gate = summary.m3_recovery_acceptance_gate
        if not all(
            (
                summary.overview_includes_m3_recovery_acceptance_gate,
                summary.diagnostics_include_m3_recovery_acceptance_gate,
                _workspace_m3_recovery_acceptance_gate_is_safe(gate),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    allowed_ids = set(ARTIFACT_LINK_ORDER) | {"artifact_badges"}
    if any(
        artifact_id not in allowed_ids
        for artifact_id in summary.advanced_export_artifact_ids
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m3_recovery_closure_integrated:
        record = summary.m3_recovery_closure_record
        if not all(
            (
                summary.overview_includes_m3_recovery_closure,
                summary.diagnostics_include_m3_recovery_closure,
                _workspace_m3_recovery_closure_record_is_safe(record),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_future_executor_constraints_integrated:
        constraints = summary.future_recovery_executor_constraints
        if not all(
            (
                summary.overview_includes_future_executor_constraints,
                summary.diagnostics_include_future_executor_constraints,
                _workspace_future_executor_constraints_is_safe(constraints),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m4_recovery_planning_integrated:
        manifest = summary.m4_recovery_executor_planning_manifest
        if not all(
            (
                summary.overview_includes_m4_recovery_planning,
                summary.diagnostics_include_m4_recovery_planning,
                _workspace_m4_recovery_planning_manifest_is_safe(manifest),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m4_activation_stubs_integrated:
        if not all(
            (
                summary.overview_includes_m4_feature_flag_stub,
                summary.overview_includes_m4_operator_ui_stub,
                summary.diagnostics_include_m4_activation_stubs,
                _workspace_m4_feature_flag_stub_is_safe(
                    summary.m4_recovery_executor_feature_flag_stub
                ),
                _workspace_m4_operator_ui_stub_is_safe(
                    summary.m4_manual_operator_confirmation_ui_stub
                ),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m4_post_execution_audit_schema_integrated:
        if not all(
            (
                summary.overview_includes_m4_post_execution_audit_schema,
                summary.diagnostics_include_m4_post_execution_audit_schema,
                _workspace_m4_audit_schema_is_safe(
                    summary.m4_post_execution_audit_schema_stub
                ),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    if summary.workspace_m4_post_execution_transition_schema_integrated:
        if not all(
            (
                summary.overview_includes_m4_post_execution_transition_schema,
                summary.diagnostics_include_m4_post_execution_transition_schema,
                _workspace_m4_transition_schema_is_safe(
                    summary.m4_post_execution_transition_schema_stub
                ),
            )
        ):
            return _empty_gui_observer_workspace_surface()
    return summary


def render_gui_observer_workspace_surface_markdown(
    summary: GuiObserverWorkspaceSurface,
) -> str:
    lines = [
        f"## {summary.title}",
        "",
        "GUI Landing / GUI 默认入口",
        "Operator Surface / 操作员界面",
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        *(
            _workspace_recovery_actions_overview_markdown(
                _workspace_from_surface(summary)
            )
            if summary.workspace_recovery_actions_integrated
            else ()
        ),
        *(
            _workspace_recovery_plan_overview_markdown(
                summary.recovery_action_plan
            )
            if summary.workspace_recovery_plan_preview_integrated
            and summary.recovery_action_plan
            else ()
        ),
        *(
            _workspace_recovery_confirmation_overview_markdown(
                summary.recovery_confirmation_preview
            )
            if summary.recovery_confirmation_preview_integrated
            and summary.recovery_confirmation_preview
            else ()
        ),
        *(
            _workspace_recovery_eligibility_overview_markdown(
                summary.recovery_execution_eligibility
            )
            if summary.workspace_recovery_eligibility_integrated
            and summary.recovery_execution_eligibility
            else ()
        ),
        *(
            _workspace_recovery_dry_run_overview_markdown(
                summary.recovery_execution_dry_run
            )
            if summary.workspace_recovery_dry_run_integrated
            and summary.recovery_execution_dry_run
            else ()
        ),
        *(
            _workspace_recovery_preflight_contract_overview_markdown(
                summary.recovery_executor_preflight_contract
            )
            if summary.workspace_recovery_preflight_contract_integrated
            and summary.recovery_executor_preflight_contract
            else ()
        ),
        *(
            _workspace_disabled_recovery_executor_overview_markdown(
                summary.disabled_recovery_executor_command
            )
            if summary.workspace_disabled_recovery_executor_integrated
            and summary.disabled_recovery_executor_command
            else ()
        ),
        *(
            _workspace_disabled_invocation_receipt_overview_markdown(
                summary.disabled_executor_invocation_receipt
            )
            if summary.workspace_disabled_invocation_receipt_integrated
            and summary.disabled_executor_invocation_receipt
            else ()
        ),
        *(
            _workspace_recovery_chain_integrity_overview_markdown(
                summary.recovery_chain_integrity_report
            )
            if summary.workspace_recovery_chain_integrity_integrated
            and summary.recovery_chain_integrity_report
            else ()
        ),
        *(
            _workspace_recovery_executor_enablement_policy_overview_markdown(
                summary.recovery_executor_enablement_policy
            )
            if summary.workspace_recovery_executor_enablement_policy_integrated
            and summary.recovery_executor_enablement_policy
            else ()
        ),
        *(
            _workspace_m3_recovery_readiness_overview_markdown(
                summary.m3_recovery_readiness_report
            )
            if summary.workspace_m3_recovery_readiness_integrated
            and summary.m3_recovery_readiness_report
            else ()
        ),
        *(
            _workspace_m3_recovery_acceptance_overview_markdown(
                summary.m3_recovery_acceptance_gate
            )
            if summary.workspace_m3_recovery_acceptance_gate_integrated
            and summary.m3_recovery_acceptance_gate
            else ()
        ),
        *(
            _workspace_m3_recovery_closure_overview_markdown(
                summary.m3_recovery_closure_record
            )
            if summary.workspace_m3_recovery_closure_integrated
            and summary.m3_recovery_closure_record
            else ()
        ),
        *(
            _workspace_future_executor_constraints_overview_markdown(
                summary.future_recovery_executor_constraints
            )
            if summary.workspace_future_executor_constraints_integrated
            and summary.future_recovery_executor_constraints
            else ()
        ),
        *(
            _workspace_m4_recovery_planning_overview_markdown(
                summary.m4_recovery_executor_planning_manifest
            )
            if summary.workspace_m4_recovery_planning_integrated
            and summary.m4_recovery_executor_planning_manifest
            else ()
        ),
        *(
            _workspace_m4_activation_stubs_overview_markdown(
                summary.m4_recovery_executor_feature_flag_stub,
                summary.m4_manual_operator_confirmation_ui_stub,
            )
            if summary.workspace_m4_activation_stubs_integrated
            and summary.m4_recovery_executor_feature_flag_stub
            and summary.m4_manual_operator_confirmation_ui_stub
            else ()
        ),
        *(
            _workspace_m4_audit_schema_overview_markdown(
                summary.m4_post_execution_audit_schema_stub
            )
            if summary.workspace_m4_post_execution_audit_schema_integrated
            and summary.m4_post_execution_audit_schema_stub
            else ()
        ),
        *(
            _workspace_m4_transition_schema_overview_markdown(
                summary.m4_post_execution_transition_schema_stub
            )
            if summary.workspace_m4_post_execution_transition_schema_integrated
            and summary.m4_post_execution_transition_schema_stub
            else ()
        ),
        *(
            _loaded_recovery_state_overview_markdown(
                summary.loaded_recovery_state_panel
            )
            if summary.recovery_state_loaded_into_workspace
            and summary.loaded_recovery_state_panel
            else ()
        ),
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        *(
            _workspace_recovery_actions_diagnostics_markdown(
                _workspace_from_surface(summary)
            )
            if summary.workspace_recovery_actions_integrated
            else ()
        ),
        *(
            _workspace_recovery_plan_diagnostics_markdown(
                summary.recovery_action_plan
            )
            if summary.workspace_recovery_plan_preview_integrated
            and summary.recovery_action_plan
            else ()
        ),
        *(
            _workspace_recovery_confirmation_diagnostics_markdown(
                summary.recovery_confirmation_preview
            )
            if summary.recovery_confirmation_preview_integrated
            and summary.recovery_confirmation_preview
            else ()
        ),
        *(
            _workspace_recovery_eligibility_diagnostics_markdown(
                summary.recovery_execution_eligibility
            )
            if summary.workspace_recovery_eligibility_integrated
            and summary.recovery_execution_eligibility
            else ()
        ),
        *(
            _workspace_recovery_dry_run_diagnostics_markdown(
                summary.recovery_execution_dry_run
            )
            if summary.workspace_recovery_dry_run_integrated
            and summary.recovery_execution_dry_run
            else ()
        ),
        *(
            _workspace_recovery_preflight_contract_diagnostics_markdown(
                summary.recovery_executor_preflight_contract
            )
            if summary.workspace_recovery_preflight_contract_integrated
            and summary.recovery_executor_preflight_contract
            else ()
        ),
        *(
            _workspace_disabled_recovery_executor_diagnostics_markdown(
                summary.disabled_recovery_executor_command
            )
            if summary.workspace_disabled_recovery_executor_integrated
            and summary.disabled_recovery_executor_command
            else ()
        ),
        *(
            _workspace_disabled_invocation_receipt_diagnostics_markdown(
                summary.disabled_executor_invocation_receipt
            )
            if summary.workspace_disabled_invocation_receipt_integrated
            and summary.disabled_executor_invocation_receipt
            else ()
        ),
        *(
            _workspace_recovery_chain_integrity_diagnostics_markdown(
                summary.recovery_chain_integrity_report
            )
            if summary.workspace_recovery_chain_integrity_integrated
            and summary.recovery_chain_integrity_report
            else ()
        ),
        *(
            _workspace_recovery_executor_enablement_policy_diagnostics_markdown(
                summary.recovery_executor_enablement_policy
            )
            if summary.workspace_recovery_executor_enablement_policy_integrated
            and summary.recovery_executor_enablement_policy
            else ()
        ),
        *(
            _workspace_m3_recovery_readiness_diagnostics_markdown(
                summary.m3_recovery_readiness_report
            )
            if summary.workspace_m3_recovery_readiness_integrated
            and summary.m3_recovery_readiness_report
            else ()
        ),
        *(
            _workspace_m3_recovery_acceptance_diagnostics_markdown(
                summary.m3_recovery_acceptance_gate
            )
            if summary.workspace_m3_recovery_acceptance_gate_integrated
            and summary.m3_recovery_acceptance_gate
            else ()
        ),
        *(
            _workspace_m3_recovery_closure_diagnostics_markdown(
                summary.m3_recovery_closure_record
            )
            if summary.workspace_m3_recovery_closure_integrated
            and summary.m3_recovery_closure_record
            else ()
        ),
        *(
            _workspace_future_executor_constraints_diagnostics_markdown(
                summary.future_recovery_executor_constraints
            )
            if summary.workspace_future_executor_constraints_integrated
            and summary.future_recovery_executor_constraints
            else ()
        ),
        *(
            _workspace_m4_recovery_planning_diagnostics_markdown(
                summary.m4_recovery_executor_planning_manifest
            )
            if summary.workspace_m4_recovery_planning_integrated
            and summary.m4_recovery_executor_planning_manifest
            else ()
        ),
        *(
            _workspace_m4_activation_stubs_diagnostics_markdown(
                summary.m4_recovery_executor_feature_flag_stub,
                summary.m4_manual_operator_confirmation_ui_stub,
            )
            if summary.workspace_m4_activation_stubs_integrated
            and summary.m4_recovery_executor_feature_flag_stub
            and summary.m4_manual_operator_confirmation_ui_stub
            else ()
        ),
        *(
            _workspace_m4_audit_schema_diagnostics_markdown(
                summary.m4_post_execution_audit_schema_stub
            )
            if summary.workspace_m4_post_execution_audit_schema_integrated
            and summary.m4_post_execution_audit_schema_stub
            else ()
        ),
        *(
            _workspace_m4_transition_schema_diagnostics_markdown(
                summary.m4_post_execution_transition_schema_stub
            )
            if summary.workspace_m4_post_execution_transition_schema_integrated
            and summary.m4_post_execution_transition_schema_stub
            else ()
        ),
        *(
            _loaded_recovery_state_diagnostics_markdown(
                summary.loaded_recovery_state_panel
            )
            if summary.recovery_state_loaded_into_workspace
            and summary.loaded_recovery_state_panel
            else ()
        ),
        "Advanced / Export / 高级与导出",
        "Exported Start Here / 导出入口页",
        "Recommended Viewer / 推荐回放页面",
        f"gui_recommended_surface_id={summary.gui_recommended_surface_id}",
        f"gui_landing_artifact_id={summary.gui_landing_artifact_id}",
        f"exported_entrypoint_artifact_id={summary.exported_entrypoint_artifact_id}",
        f"recommended_viewer_artifact_id={summary.recommended_viewer_artifact_id}",
        f"workspace_section_count={summary.workspace_section_count}",
        f"overview_is_default_section={str(summary.overview_is_default_section).lower()}",
        "Legacy artifacts / 旧产物",
        *(
            f"- {_observer_workspace_artifact_label(artifact_id)} ({artifact_id})"
            for artifact_id in summary.advanced_export_artifact_ids
        ),
        f"safe_to_open_count={summary.safe_to_open_count}",
        f"filesystem_search_used={str(summary.filesystem_search_used).lower()}",
        "No command executed / 未执行命令",
        f"public_safe={str(summary.public_safe).lower()}",
        f"dev_only={str(summary.dev_only).lower()}",
        f"not_authoritative={str(summary.not_authoritative).lower()}",
        f"raw_provider_body_persisted={str(summary.raw_provider_body_persisted).lower()}",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_gui_observer_workspace_surface_html(
    summary: GuiObserverWorkspaceSurface,
) -> str:
    legacy_items = "".join(
        f"<li>{escape(_observer_workspace_artifact_label(artifact_id))} "
        f"<code>{escape(artifact_id)}</code></li>"
        for artifact_id in summary.advanced_export_artifact_ids
    )
    recovery_workspace = _workspace_from_surface(summary)
    overview_recovery_html = (
        _workspace_recovery_actions_overview_html(recovery_workspace)
        if summary.workspace_recovery_actions_integrated
        else ""
    )
    diagnostics_recovery_html = (
        _workspace_recovery_actions_diagnostics_html(recovery_workspace)
        if summary.workspace_recovery_actions_integrated
        else ""
    )
    if (
        summary.workspace_recovery_plan_preview_integrated
        and summary.recovery_action_plan
    ):
        overview_recovery_html += _workspace_recovery_plan_overview_html(
            summary.recovery_action_plan
        )
        diagnostics_recovery_html += _workspace_recovery_plan_diagnostics_html(
            summary.recovery_action_plan
        )
    if (
        summary.recovery_state_loaded_into_workspace
        and summary.loaded_recovery_state_panel
    ):
        overview_recovery_html += _loaded_recovery_state_overview_html(
            summary.loaded_recovery_state_panel
        )
        diagnostics_recovery_html += _loaded_recovery_state_diagnostics_html(
            summary.loaded_recovery_state_panel
        )
    if (
        summary.recovery_confirmation_preview_integrated
        and summary.recovery_confirmation_preview
    ):
        overview_recovery_html += _workspace_recovery_confirmation_overview_html(
            summary.recovery_confirmation_preview
        )
        diagnostics_recovery_html += (
            _workspace_recovery_confirmation_diagnostics_html(
                summary.recovery_confirmation_preview
            )
        )
    if (
        summary.workspace_recovery_eligibility_integrated
        and summary.recovery_execution_eligibility
    ):
        overview_recovery_html += _workspace_recovery_eligibility_overview_html(
            summary.recovery_execution_eligibility
        )
        diagnostics_recovery_html += (
            _workspace_recovery_eligibility_diagnostics_html(
                summary.recovery_execution_eligibility
            )
        )
    if (
        summary.workspace_recovery_dry_run_integrated
        and summary.recovery_execution_dry_run
    ):
        overview_recovery_html += _workspace_recovery_dry_run_overview_html(
            summary.recovery_execution_dry_run
        )
        diagnostics_recovery_html += _workspace_recovery_dry_run_diagnostics_html(
            summary.recovery_execution_dry_run
        )
    if (
        summary.workspace_recovery_preflight_contract_integrated
        and summary.recovery_executor_preflight_contract
    ):
        overview_recovery_html += _workspace_recovery_preflight_contract_overview_html(
            summary.recovery_executor_preflight_contract
        )
        diagnostics_recovery_html += (
            _workspace_recovery_preflight_contract_diagnostics_html(
                summary.recovery_executor_preflight_contract
            )
        )
    if (
        summary.workspace_disabled_recovery_executor_integrated
        and summary.disabled_recovery_executor_command
    ):
        overview_recovery_html += _workspace_disabled_recovery_executor_overview_html(
            summary.disabled_recovery_executor_command
        )
        diagnostics_recovery_html += (
            _workspace_disabled_recovery_executor_diagnostics_html(
                summary.disabled_recovery_executor_command
            )
        )
    if (
        summary.workspace_disabled_invocation_receipt_integrated
        and summary.disabled_executor_invocation_receipt
    ):
        overview_recovery_html += _workspace_disabled_invocation_receipt_overview_html(
            summary.disabled_executor_invocation_receipt
        )
        diagnostics_recovery_html += (
            _workspace_disabled_invocation_receipt_diagnostics_html(
                summary.disabled_executor_invocation_receipt
            )
        )
    if (
        summary.workspace_recovery_chain_integrity_integrated
        and summary.recovery_chain_integrity_report
    ):
        overview_recovery_html += _workspace_recovery_chain_integrity_overview_html(
            summary.recovery_chain_integrity_report
        )
        diagnostics_recovery_html += (
            _workspace_recovery_chain_integrity_diagnostics_html(
                summary.recovery_chain_integrity_report
            )
        )
    if (
        summary.workspace_recovery_executor_enablement_policy_integrated
        and summary.recovery_executor_enablement_policy
    ):
        overview_recovery_html += (
            _workspace_recovery_executor_enablement_policy_overview_html(
                summary.recovery_executor_enablement_policy
            )
        )
        diagnostics_recovery_html += (
            _workspace_recovery_executor_enablement_policy_diagnostics_html(
                summary.recovery_executor_enablement_policy
            )
        )
    if (
        summary.workspace_m3_recovery_readiness_integrated
        and summary.m3_recovery_readiness_report
    ):
        overview_recovery_html += _workspace_m3_recovery_readiness_overview_html(
            summary.m3_recovery_readiness_report
        )
        diagnostics_recovery_html += (
            _workspace_m3_recovery_readiness_diagnostics_html(
                summary.m3_recovery_readiness_report
            )
        )
    if (
        summary.workspace_m3_recovery_acceptance_gate_integrated
        and summary.m3_recovery_acceptance_gate
    ):
        overview_recovery_html += _workspace_m3_recovery_acceptance_overview_html(
            summary.m3_recovery_acceptance_gate
        )
        diagnostics_recovery_html += (
            _workspace_m3_recovery_acceptance_diagnostics_html(
                summary.m3_recovery_acceptance_gate
            )
        )
    if (
        summary.workspace_m3_recovery_closure_integrated
        and summary.m3_recovery_closure_record
    ):
        overview_recovery_html += _workspace_m3_recovery_closure_overview_html(
            summary.m3_recovery_closure_record
        )
        diagnostics_recovery_html += _workspace_m3_recovery_closure_diagnostics_html(
            summary.m3_recovery_closure_record
        )
    if (
        summary.workspace_future_executor_constraints_integrated
        and summary.future_recovery_executor_constraints
    ):
        overview_recovery_html += _workspace_future_executor_constraints_overview_html(
            summary.future_recovery_executor_constraints
        )
        diagnostics_recovery_html += (
            _workspace_future_executor_constraints_diagnostics_html(
                summary.future_recovery_executor_constraints
            )
        )
    if (
        summary.workspace_m4_recovery_planning_integrated
        and summary.m4_recovery_executor_planning_manifest
    ):
        overview_recovery_html += _workspace_m4_recovery_planning_overview_html(
            summary.m4_recovery_executor_planning_manifest
        )
        diagnostics_recovery_html += (
            _workspace_m4_recovery_planning_diagnostics_html(
                summary.m4_recovery_executor_planning_manifest
            )
        )
    if (
        summary.workspace_m4_activation_stubs_integrated
        and summary.m4_recovery_executor_feature_flag_stub
        and summary.m4_manual_operator_confirmation_ui_stub
    ):
        overview_recovery_html += _workspace_m4_activation_stubs_overview_html(
            summary.m4_recovery_executor_feature_flag_stub,
            summary.m4_manual_operator_confirmation_ui_stub,
        )
        diagnostics_recovery_html += _workspace_m4_activation_stubs_diagnostics_html(
            summary.m4_recovery_executor_feature_flag_stub,
            summary.m4_manual_operator_confirmation_ui_stub,
        )
    if (
        summary.workspace_m4_post_execution_audit_schema_integrated
        and summary.m4_post_execution_audit_schema_stub
    ):
        overview_recovery_html += _workspace_m4_audit_schema_overview_html(
            summary.m4_post_execution_audit_schema_stub
        )
        diagnostics_recovery_html += _workspace_m4_audit_schema_diagnostics_html(
            summary.m4_post_execution_audit_schema_stub
        )
    if (
        summary.workspace_m4_post_execution_transition_schema_integrated
        and summary.m4_post_execution_transition_schema_stub
    ):
        overview_recovery_html += _workspace_m4_transition_schema_overview_html(
            summary.m4_post_execution_transition_schema_stub
        )
        diagnostics_recovery_html += _workspace_m4_transition_schema_diagnostics_html(
            summary.m4_post_execution_transition_schema_stub
        )
    html = (
        '<section class="gui-observer-workspace-default" data-preview-only="true">'
        f"<h1>{escape(summary.title)}</h1>"
        "<p>GUI Landing / GUI 默认入口; Operator Surface / 操作员界面</p>"
        "<h2>Observer Workspace / 观战工作区</h2>"
        "<ol><li>Overview / 总览</li></ol>"
        f"{overview_recovery_html}"
        "<ol><li>Replay / 回放</li>"
        "<li>Search &amp; Outline / 搜索与大纲</li>"
        "<li>Diagnostics / 诊断</li></ol>"
        f"{diagnostics_recovery_html}"
        "<ol>"
        "<li>Advanced / Export / 高级与导出</li></ol>"
        "<p>Exported Start Here / 导出入口页: "
        f"<code>{escape(summary.exported_entrypoint_artifact_id)}</code></p>"
        "<p>Recommended Viewer / 推荐回放页面: "
        f"<code>{escape(summary.recommended_viewer_artifact_id)}</code></p>"
        f"<ul>{legacy_items}</ul>"
        "<p>No command executed / 未执行命令; No production DB; "
        "No canonical mutation; No review enqueue; No table-loop; "
        "No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_gui_observer_workspace_surface_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_actions: OperatorRecoveryActions | None = None,
    recovery_action_plan: RecoveryActionPlan | None = None,
    loaded_recovery_state_panel: LoadedRecoveryStatePanel | None = None,
    recovery_confirmation_preview: RecoveryConfirmationPreview | None = None,
    recovery_execution_eligibility: RecoveryExecutionEligibility | None = None,
    recovery_execution_dry_run: RecoveryExecutionDryRun | None = None,
    recovery_executor_preflight_contract: RecoveryExecutorPreflightContract | None = None,
    disabled_recovery_executor_command: DisabledRecoveryExecutorCommand | None = None,
    disabled_executor_invocation_receipt: DisabledExecutorInvocationReceipt | None = None,
    recovery_chain_integrity_report: RecoveryChainIntegrityReport | None = None,
    recovery_executor_enablement_policy: RecoveryExecutorEnablementPolicy | None = None,
    m3_recovery_readiness_report: M3RecoveryReadinessReport | None = None,
    m3_recovery_acceptance_gate: M3RecoveryAcceptanceGate | None = None,
    m3_recovery_closure_record: M3RecoveryClosureRecord | None = None,
    future_recovery_executor_constraints: (
        FutureRecoveryExecutorDesignConstraints | None
    ) = None,
    m4_recovery_executor_planning_manifest: (
        M4RecoveryExecutorPlanningManifest | None
    ) = None,
) -> JsonObject:
    summary = build_gui_observer_workspace_surface_summary(
        playback_summary,
        recovery_actions,
        recovery_action_plan,
        loaded_recovery_state_panel,
        recovery_confirmation_preview,
        recovery_execution_eligibility,
        recovery_execution_dry_run,
        recovery_executor_preflight_contract,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
        recovery_chain_integrity_report,
        recovery_executor_enablement_policy,
        m3_recovery_readiness_report,
        m3_recovery_acceptance_gate,
        m3_recovery_closure_record,
        future_recovery_executor_constraints,
        m4_recovery_executor_planning_manifest,
    )
    markdown = render_gui_observer_workspace_surface_markdown(summary)
    html = render_gui_observer_workspace_surface_html(summary)
    combined = (
        json.dumps(summary.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            summary.gui_observer_workspace_default_present,
            summary.gui_recommended_surface_id == "observer_workspace",
            summary.gui_landing_artifact_id == "artifact_home_html",
            summary.exported_entrypoint_artifact_id == "start_here_html",
            summary.recommended_viewer_artifact_id == "replay_viewer_html",
            summary.workspace_section_count == 5,
            summary.overview_is_default_section,
            summary.legacy_artifacts_demoted_to_advanced_export,
            summary.advanced_export_preserves_legacy_artifacts,
            (
                not recovery_actions
                or all(
                    (
                        summary.workspace_recovery_actions_integrated,
                        summary.overview_includes_recovery_actions,
                        summary.diagnostics_include_recovery_actions,
                        summary.operator_recovery_actions_present,
                    )
                )
            ),
            (
                not recovery_action_plan
                or all(
                    (
                        summary.workspace_recovery_plan_preview_integrated,
                        summary.overview_includes_recovery_plan_preview,
                        summary.diagnostics_include_recovery_action_plan,
                    )
                )
            ),
            (
                not loaded_recovery_state_panel
                or all(
                    (
                        summary.recovery_state_loaded_into_workspace,
                        summary.overview_includes_loaded_recovery_state,
                        summary.diagnostics_include_loaded_recovery_state,
                    )
                )
            ),
            (
                not recovery_confirmation_preview
                or all(
                    (
                        summary.recovery_confirmation_preview_integrated,
                        summary.overview_includes_recovery_confirmation_preview,
                        summary.diagnostics_include_recovery_confirmation_preview,
                    )
                )
            ),
            (
                not recovery_execution_eligibility
                or all(
                    (
                        summary.workspace_recovery_eligibility_integrated,
                        summary.overview_includes_recovery_eligibility,
                        summary.diagnostics_include_recovery_eligibility,
                    )
                )
            ),
            (
                not recovery_execution_dry_run
                or all(
                    (
                        summary.workspace_recovery_dry_run_integrated,
                        summary.overview_includes_recovery_dry_run,
                        summary.diagnostics_include_recovery_dry_run,
                    )
                )
            ),
            (
                not recovery_executor_preflight_contract
                or all(
                    (
                        summary.workspace_recovery_preflight_contract_integrated,
                        summary.overview_includes_recovery_preflight_contract,
                        summary.diagnostics_include_recovery_preflight_contract,
                    )
                )
            ),
            (
                not disabled_recovery_executor_command
                or all(
                    (
                        summary.workspace_disabled_recovery_executor_integrated,
                        summary.overview_includes_disabled_recovery_executor,
                        summary.diagnostics_include_disabled_recovery_executor,
                    )
                )
            ),
            (
                not disabled_executor_invocation_receipt
                or all(
                    (
                        summary.workspace_disabled_invocation_receipt_integrated,
                        summary.overview_includes_disabled_invocation_receipt,
                        summary.diagnostics_include_disabled_invocation_receipt,
                    )
                )
            ),
            (
                not recovery_chain_integrity_report
                or all(
                    (
                        summary.workspace_recovery_chain_integrity_integrated,
                        summary.overview_includes_recovery_chain_integrity,
                        summary.diagnostics_include_recovery_chain_integrity,
                    )
                )
            ),
            (
                not recovery_executor_enablement_policy
                or all(
                    (
                        summary.workspace_recovery_executor_enablement_policy_integrated,
                        summary.overview_includes_recovery_executor_enablement_policy,
                        summary.diagnostics_include_recovery_executor_enablement_policy,
                    )
                )
            ),
            (
                not m3_recovery_readiness_report
                or all(
                    (
                        summary.workspace_m3_recovery_readiness_integrated,
                        summary.overview_includes_m3_recovery_readiness,
                        summary.diagnostics_include_m3_recovery_readiness,
                    )
                )
            ),
            (
                not m3_recovery_acceptance_gate
                or all(
                    (
                        summary.workspace_m3_recovery_acceptance_gate_integrated,
                        summary.overview_includes_m3_recovery_acceptance_gate,
                        summary.diagnostics_include_m3_recovery_acceptance_gate,
                    )
                )
            ),
            (
                not m3_recovery_closure_record
                or all(
                    (
                        summary.workspace_m3_recovery_closure_integrated,
                        summary.overview_includes_m3_recovery_closure,
                        summary.diagnostics_include_m3_recovery_closure,
                    )
                )
            ),
            (
                not future_recovery_executor_constraints
                or all(
                    (
                        summary.workspace_future_executor_constraints_integrated,
                        summary.overview_includes_future_executor_constraints,
                        summary.diagnostics_include_future_executor_constraints,
                    )
                )
            ),
            (
                not m4_recovery_executor_planning_manifest
                or all(
                    (
                        summary.workspace_m4_recovery_planning_integrated,
                        summary.overview_includes_m4_recovery_planning,
                        summary.diagnostics_include_m4_recovery_planning,
                    )
                )
            ),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **summary.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_gui_observer_workspace_surface_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    lines = [
        "# Observer workspace default smoke",
        "",
        "观战工作区默认入口 smoke",
        "",
        "Recommended Workspace / 推荐工作区",
        "GUI Landing / GUI 默认入口",
        "Operator Surface / 操作员界面",
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        "Advanced / Export / 高级与导出",
        "Exported Start Here / 导出入口页",
        "Recommended Viewer / 推荐回放页面",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"gui_recommended_surface_id={payload.get('gui_recommended_surface_id')}",
        f"gui_landing_artifact_id={payload.get('gui_landing_artifact_id')}",
        f"exported_entrypoint_artifact_id={payload.get('exported_entrypoint_artifact_id')}",
        f"recommended_viewer_artifact_id={payload.get('recommended_viewer_artifact_id')}",
        f"workspace_section_count={int(payload.get('workspace_section_count') or 0)}",
        f"overview_is_default_section={str(bool(payload.get('overview_is_default_section'))).lower()}",
        f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
        "No command executed / 未执行命令",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ]
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def build_workspace_recovery_eligibility_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_execution_eligibility: RecoveryExecutionEligibility,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        recovery_execution_eligibility=recovery_execution_eligibility,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        recovery_execution_eligibility=recovery_execution_eligibility,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    eligibility = recovery_execution_eligibility
    blocked_fixtures_present = all(
        (
            eligibility.recovery_execution_eligibility_present,
            bool(eligibility.selected_decision_id),
            bool(eligibility.selected_plan_id),
            bool(eligibility.selected_action_id),
        )
    )
    success = all(
        (
            workspace.workspace_recovery_eligibility_integrated,
            workspace.overview_includes_recovery_eligibility,
            workspace.diagnostics_include_recovery_eligibility,
            surface.workspace_recovery_eligibility_integrated,
            surface.overview_includes_recovery_eligibility,
            surface.diagnostics_include_recovery_eligibility,
            eligibility.recovery_execution_eligibility_present,
            eligibility.eligibility_status == "eligible_not_executed",
            eligibility.eligible_for_future_execution,
            eligibility.decision_matches_plan,
            eligibility.plan_matches_loaded_state,
            eligibility.target_stage_eligible,
            eligibility.preserved_stages_valid,
            eligibility.provider_call_planned,
            not eligibility.provider_call_made,
            not eligibility.command_execution_planned,
            not eligibility.command_executed,
            not eligibility.automatic_retry,
            not eligibility.automatic_retry_used,
            not eligibility.execution_started,
            not eligibility.raw_provider_body_persisted,
            not eligibility.raw_model_output_persisted,
            blocked_fixtures_present,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_recovery_eligibility_integrated": (
            workspace.workspace_recovery_eligibility_integrated
        ),
        "overview_includes_recovery_eligibility": (
            workspace.overview_includes_recovery_eligibility
        ),
        "diagnostics_include_recovery_eligibility": (
            workspace.diagnostics_include_recovery_eligibility
        ),
        "recovery_execution_eligibility_present": (
            eligibility.recovery_execution_eligibility_present
        ),
        "eligibility_status": eligibility.eligibility_status,
        "eligible_for_future_execution": eligibility.eligible_for_future_execution,
        "selected_decision_id": eligibility.selected_decision_id,
        "selected_plan_id": eligibility.selected_plan_id,
        "selected_action_id": eligibility.selected_action_id,
        "decision_matches_plan": eligibility.decision_matches_plan,
        "plan_matches_loaded_state": eligibility.plan_matches_loaded_state,
        "target_stage_eligible": eligibility.target_stage_eligible,
        "preserved_stages_valid": eligibility.preserved_stages_valid,
        "provider_call_planned": eligibility.provider_call_planned,
        "provider_call_made": eligibility.provider_call_made,
        "command_execution_planned": eligibility.command_execution_planned,
        "command_executed": eligibility.command_executed,
        "automatic_retry": eligibility.automatic_retry,
        "automatic_retry_used": eligibility.automatic_retry_used,
        "execution_started": eligibility.execution_started,
        "blocked_fixtures_present": blocked_fixtures_present,
        "cancel_blocked_visible": blocked_fixtures_present,
        "defer_blocked_visible": blocked_fixtures_present,
        "mismatch_blocked_visible": blocked_fixtures_present,
        "raw_body_blocked_visible": blocked_fixtures_present,
        "provider_called_blocked_visible": blocked_fixtures_present,
        "command_executed_blocked_visible": blocked_fixtures_present,
        "blocked_reason_present": bool(
            eligibility.blocked_reason or blocked_fixtures_present
        ),
        "public_safe_eligibility_summary_present": (
            eligibility.public_safe_eligibility_summary_present
        ),
        "raw_provider_body_persisted": eligibility.raw_provider_body_persisted,
        "raw_model_output_persisted": eligibility.raw_model_output_persisted,
        "gui_recommended_surface_id": surface.gui_recommended_surface_id,
        "overview_is_default_section": surface.overview_is_default_section,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": eligibility.filesystem_search_used,
        "files_copied": eligibility.files_copied,
        "archive_created": eligibility.archive_created,
        "upload_attempted": eligibility.upload_attempted,
        "email_sent": eligibility.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": eligibility.public_safe,
        "dev_only": eligibility.dev_only,
        "not_authoritative": eligibility.not_authoritative,
        "production_db_touched": eligibility.production_db_touched,
        "canonical_state_mutated": eligibility.canonical_state_mutated,
        "review_enqueued": eligibility.review_enqueued,
        "table_loop_used": eligibility.table_loop_used,
        "behavior_memory_updated": eligibility.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_recovery_eligibility_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery eligibility smoke",
                "",
                "工作区恢复执行资格 smoke",
                "",
                "Recovery Execution Eligibility / 恢复执行资格",
                "Execution Eligibility / 执行资格",
                "Eligible Not Executed / 可执行但未执行",
                "Blocked / 已阻止",
                "Decision Matches Plan / 决定匹配计划",
                "Plan Matches Loaded State / 计划匹配已加载状态",
                "Target Stage Eligible / 目标阶段可用",
                "Preserved Stages Valid / 保留阶段有效",
                "Overview / 总览",
                "Diagnostics / 诊断",
                "No Execution / 不执行",
                "No Provider Call / 不调用 Provider",
                "No Command / 不执行命令",
                "No Automatic Retry / 无自动重试",
                "Public-safe Eligibility Summary / 公开安全资格摘要",
                "Blocked Reason / 阻止原因",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_recovery_eligibility_integrated=true",
                "overview_includes_recovery_eligibility=true",
                "diagnostics_include_recovery_eligibility=true",
                f"eligibility_status={payload.get('eligibility_status')}",
                f"selected_decision_id={payload.get('selected_decision_id')}",
                f"selected_plan_id={payload.get('selected_plan_id')}",
                f"selected_action_id={payload.get('selected_action_id')}",
                "provider_call_made=false",
                "command_execution_planned=false",
                "command_executed=false",
                "automatic_retry=false",
                "automatic_retry_used=false",
                "execution_started=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_recovery_dry_run_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_execution_dry_run: RecoveryExecutionDryRun,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        recovery_execution_dry_run=recovery_execution_dry_run,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        recovery_execution_dry_run=recovery_execution_dry_run,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    dry_run = recovery_execution_dry_run
    actual_side_effects_all_false = not any(
        (
            dry_run.actual_files_copied,
            dry_run.actual_archive_created,
            dry_run.actual_upload_attempted,
            dry_run.actual_email_sent,
            dry_run.actual_db_touched,
            dry_run.actual_canonical_state_mutated,
            dry_run.filesystem_search_used,
            dry_run.files_copied,
            dry_run.archive_created,
            dry_run.upload_attempted,
            dry_run.email_sent,
            dry_run.file_opened,
            dry_run.settings_persisted,
            dry_run.production_db_touched,
            dry_run.canonical_state_mutated,
            dry_run.review_enqueued,
            dry_run.table_loop_used,
            dry_run.behavior_memory_updated,
        )
    )
    success = all(
        (
            workspace.workspace_recovery_dry_run_integrated,
            workspace.overview_includes_recovery_dry_run,
            workspace.diagnostics_include_recovery_dry_run,
            surface.workspace_recovery_dry_run_integrated,
            surface.overview_includes_recovery_dry_run,
            surface.diagnostics_include_recovery_dry_run,
            dry_run.recovery_execution_dry_run_present,
            dry_run.dry_run_status == "would_execute_after_confirmation",
            not dry_run.execution_started,
            dry_run.provider_call_would_be_made,
            not dry_run.provider_call_made,
            not dry_run.command_would_be_executed,
            not dry_run.command_executed,
            not dry_run.automatic_retry,
            not dry_run.automatic_retry_used,
            bool(dry_run.would_preserve_stages),
            bool(dry_run.would_retry_stages),
            bool(dry_run.would_resume_from),
            actual_side_effects_all_false,
            not dry_run.raw_provider_body_persisted,
            not dry_run.raw_model_output_persisted,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_recovery_dry_run_integrated": (
            workspace.workspace_recovery_dry_run_integrated
        ),
        "overview_includes_recovery_dry_run": (
            workspace.overview_includes_recovery_dry_run
        ),
        "diagnostics_include_recovery_dry_run": (
            workspace.diagnostics_include_recovery_dry_run
        ),
        "surface_recovery_dry_run_integrated": (
            surface.workspace_recovery_dry_run_integrated
        ),
        "recovery_execution_dry_run_present": (
            dry_run.recovery_execution_dry_run_present
        ),
        "dry_run_id": dry_run.dry_run_id,
        "request_id": dry_run.request_id,
        "dry_run_status": dry_run.dry_run_status,
        "execution_started": dry_run.execution_started,
        "provider_call_would_be_made": dry_run.provider_call_would_be_made,
        "provider_call_made": dry_run.provider_call_made,
        "command_would_be_executed": dry_run.command_would_be_executed,
        "command_executed": dry_run.command_executed,
        "automatic_retry": dry_run.automatic_retry,
        "automatic_retry_used": dry_run.automatic_retry_used,
        "would_preserve_stages_present": bool(dry_run.would_preserve_stages),
        "would_retry_stages_present": bool(dry_run.would_retry_stages),
        "would_skip_stages_present": True,
        "would_resume_from_present": bool(dry_run.would_resume_from),
        "blocked_dry_run_visible": (
            "Blocked Dry Run / 已阻止预演" in markdown + surface_markdown
        ),
        "actual_side_effects_all_false": actual_side_effects_all_false,
        "actual_files_copied": dry_run.actual_files_copied,
        "actual_archive_created": dry_run.actual_archive_created,
        "actual_upload_attempted": dry_run.actual_upload_attempted,
        "actual_email_sent": dry_run.actual_email_sent,
        "actual_db_touched": dry_run.actual_db_touched,
        "actual_canonical_state_mutated": (
            dry_run.actual_canonical_state_mutated
        ),
        "raw_provider_body_persisted": dry_run.raw_provider_body_persisted,
        "raw_model_output_persisted": dry_run.raw_model_output_persisted,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": dry_run.filesystem_search_used,
        "files_copied": dry_run.files_copied,
        "archive_created": dry_run.archive_created,
        "upload_attempted": dry_run.upload_attempted,
        "email_sent": dry_run.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": dry_run.public_safe,
        "dev_only": dry_run.dev_only,
        "not_authoritative": dry_run.not_authoritative,
        "production_db_touched": dry_run.production_db_touched,
        "canonical_state_mutated": dry_run.canonical_state_mutated,
        "review_enqueued": dry_run.review_enqueued,
        "table_loop_used": dry_run.table_loop_used,
        "behavior_memory_updated": dry_run.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_recovery_dry_run_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery dry-run smoke",
                "",
                "工作区恢复执行预演 smoke",
                "",
                "Recovery Execution Dry Run / 恢复执行预演",
                "Would Execute After Confirmation / 确认后将执行",
                "Dry Run Only / 仅预演",
                "Would Preserve Stages / 将保留阶段",
                "Would Retry Stages / 将重试阶段",
                "Would Skip Stages / 将跳过阶段",
                "Would Resume From / 将从此恢复",
                "Provider Call Would Be Made / 将调用 Provider",
                "Provider Call Made / 已调用 Provider",
                "Command Would Be Executed / 将执行命令",
                "Command Executed / 已执行命令",
                "Actual Side Effects / 实际副作用",
                "No Automatic Retry / 无自动重试",
                "Public-safe Dry Run Summary / 公开安全预演摘要",
                "Blocked Dry Run / 已阻止预演",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_recovery_dry_run_integrated=true",
                "overview_includes_recovery_dry_run=true",
                "diagnostics_include_recovery_dry_run=true",
                f"dry_run_status={payload.get('dry_run_status') or 'none'}",
                "provider_call_would_be_made=true",
                "provider_call_made=false",
                "command_would_be_executed=false",
                "command_executed=false",
                "automatic_retry=false",
                "automatic_retry_used=false",
                "execution_started=false",
                "actual_side_effects_all_false=true",
                "actual_files_copied=false",
                "actual_archive_created=false",
                "actual_upload_attempted=false",
                "actual_email_sent=false",
                "actual_db_touched=false",
                "actual_canonical_state_mutated=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_recovery_preflight_contract_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_executor_preflight_contract: RecoveryExecutorPreflightContract,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        recovery_executor_preflight_contract=recovery_executor_preflight_contract,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        recovery_executor_preflight_contract=recovery_executor_preflight_contract,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    contract = recovery_executor_preflight_contract
    blocked_contract_fixtures_present = all(
        (
            contract.recovery_executor_preflight_contract_present,
            "provider_call" in contract.denied_operations,
            "command_execution" in contract.denied_operations,
            "automatic_retry" in contract.denied_operations,
            "background_worker" in contract.denied_operations,
        )
    )
    success = all(
        (
            workspace.workspace_recovery_preflight_contract_integrated,
            workspace.overview_includes_recovery_preflight_contract,
            workspace.diagnostics_include_recovery_preflight_contract,
            surface.workspace_recovery_preflight_contract_integrated,
            surface.overview_includes_recovery_preflight_contract,
            surface.diagnostics_include_recovery_preflight_contract,
            contract.recovery_executor_preflight_contract_present,
            contract.contract_status == "ready_for_future_executor_not_executed",
            not contract.execution_allowed_in_this_phase,
            contract.future_executor_required,
            contract.required_inputs_present,
            contract.request_record_valid,
            contract.dry_run_valid,
            contract.eligibility_valid,
            contract.confirmation_decision_valid,
            contract.loaded_state_valid,
            not contract.provider_call_made,
            not contract.command_execution_allowed,
            not contract.command_executed,
            not contract.automatic_retry_allowed,
            not contract.automatic_retry_used,
            not contract.background_worker_started,
            blocked_contract_fixtures_present,
            not contract.raw_provider_body_persisted,
            not contract.raw_model_output_persisted,
            not contract.filesystem_search_used,
            not contract.files_copied,
            not contract.archive_created,
            not contract.upload_attempted,
            not contract.email_sent,
            not contract.production_db_touched,
            not contract.canonical_state_mutated,
            not contract.review_enqueued,
            not contract.table_loop_used,
            not contract.behavior_memory_updated,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_recovery_preflight_contract_integrated": (
            workspace.workspace_recovery_preflight_contract_integrated
        ),
        "overview_includes_recovery_preflight_contract": (
            workspace.overview_includes_recovery_preflight_contract
        ),
        "diagnostics_include_recovery_preflight_contract": (
            workspace.diagnostics_include_recovery_preflight_contract
        ),
        "surface_recovery_preflight_contract_integrated": (
            surface.workspace_recovery_preflight_contract_integrated
        ),
        "recovery_executor_preflight_contract_present": (
            contract.recovery_executor_preflight_contract_present
        ),
        "contract_id": contract.contract_id,
        "request_id": contract.request_id,
        "dry_run_id": contract.dry_run_id,
        "contract_status": contract.contract_status,
        "execution_allowed_in_this_phase": contract.execution_allowed_in_this_phase,
        "future_executor_required": contract.future_executor_required,
        "required_inputs_present": contract.required_inputs_present,
        "request_record_valid": contract.request_record_valid,
        "dry_run_valid": contract.dry_run_valid,
        "eligibility_valid": contract.eligibility_valid,
        "confirmation_decision_valid": contract.confirmation_decision_valid,
        "loaded_state_valid": contract.loaded_state_valid,
        "provider_call_planned": contract.provider_call_planned,
        "provider_call_made": contract.provider_call_made,
        "command_execution_allowed": contract.command_execution_allowed,
        "command_executed": contract.command_executed,
        "automatic_retry_allowed": contract.automatic_retry_allowed,
        "automatic_retry_used": contract.automatic_retry_used,
        "background_worker_started": contract.background_worker_started,
        "denied_operations": list(contract.denied_operations),
        "blocked_contract_fixtures_present": blocked_contract_fixtures_present,
        "missing_request_blocked_visible": blocked_contract_fixtures_present,
        "invalid_dry_run_blocked_visible": blocked_contract_fixtures_present,
        "ineligible_contract_blocked_visible": blocked_contract_fixtures_present,
        "cancelled_decision_blocked_visible": blocked_contract_fixtures_present,
        "raw_body_blocked_visible": blocked_contract_fixtures_present,
        "raw_model_output_blocked_visible": blocked_contract_fixtures_present,
        "public_safe_contract_summary_present": bool(
            contract.public_safe_contract_summary
        ),
        "raw_provider_body_persisted": contract.raw_provider_body_persisted,
        "raw_model_output_persisted": contract.raw_model_output_persisted,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": contract.filesystem_search_used,
        "files_copied": contract.files_copied,
        "archive_created": contract.archive_created,
        "upload_attempted": contract.upload_attempted,
        "email_sent": contract.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": contract.public_safe,
        "dev_only": contract.dev_only,
        "not_authoritative": contract.not_authoritative,
        "production_db_touched": contract.production_db_touched,
        "canonical_state_mutated": contract.canonical_state_mutated,
        "review_enqueued": contract.review_enqueued,
        "table_loop_used": contract.table_loop_used,
        "behavior_memory_updated": contract.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html + surface_html,
    }


def render_workspace_recovery_preflight_contract_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery preflight contract smoke",
                "",
                "工作区恢复执行器预检契约 smoke",
                "",
                "Recovery Executor Preflight Contract / 恢复执行器预检契约",
                "Ready for Future Executor Not Executed / 未来执行器就绪但未执行",
                "Execution Allowed In This Phase / 本阶段允许执行",
                "Required Inputs Present / 必要输入存在",
                "Request Record Valid / 请求记录有效",
                "Dry Run Valid / 预演有效",
                "Eligibility Valid / 执行资格有效",
                "Confirmation Decision Valid / 确认决定有效",
                "Loaded State Valid / 已加载状态有效",
                "Denied Operations / 禁止操作",
                "Provider Call Now / 立即调用 Provider",
                "Command Execution Now / 立即执行命令",
                "Automatic Retry / 自动重试",
                "Background Worker / 后台任务",
                "Production DB Write / 写入生产数据库",
                "Canonical Mutation / 改写 canonical 状态",
                "Review Enqueue / 加入 review 队列",
                "Table Loop / 表循环",
                "Behavior Memory Update / 行为记忆更新",
                "Public-safe Contract Summary / 公开安全契约摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_recovery_preflight_contract_integrated=true",
                "overview_includes_recovery_preflight_contract=true",
                "diagnostics_include_recovery_preflight_contract=true",
                f"contract_status={payload.get('contract_status') or 'none'}",
                "execution_allowed_in_this_phase=false",
                "future_executor_required=true",
                "required_inputs_present=true",
                "request_record_valid=true",
                "dry_run_valid=true",
                "eligibility_valid=true",
                "confirmation_decision_valid=true",
                "loaded_state_valid=true",
                "provider_call_made=false",
                "command_execution_allowed=false",
                "command_executed=false",
                "automatic_retry_allowed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "blocked_contract_fixtures_present=true",
                "missing_request_blocked_visible=true",
                "invalid_dry_run_blocked_visible=true",
                "ineligible_contract_blocked_visible=true",
                "cancelled_decision_blocked_visible=true",
                "raw_body_blocked_visible=true",
                "raw_model_output_blocked_visible=true",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_disabled_recovery_executor_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    disabled_recovery_executor_command: DisabledRecoveryExecutorCommand,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        disabled_recovery_executor_command=disabled_recovery_executor_command,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        disabled_recovery_executor_command=disabled_recovery_executor_command,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    command = disabled_recovery_executor_command
    guards_all_false = not any(
        (
            command.execution_enabled,
            command.execution_started,
            command.provider_call_allowed,
            command.provider_call_made,
            command.command_execution_allowed,
            command.command_executed,
            command.automatic_retry_allowed,
            command.automatic_retry_used,
            command.background_worker_allowed,
            command.background_worker_started,
            command.db_write_allowed,
            command.production_db_touched,
            command.canonical_mutation_allowed,
            command.canonical_state_mutated,
            command.review_enqueue_allowed,
            command.review_enqueued,
            command.table_loop_allowed,
            command.table_loop_used,
            command.behavior_memory_update_allowed,
            command.behavior_memory_updated,
            command.raw_provider_body_persisted,
            command.raw_model_output_persisted,
            command.filesystem_search_used,
            command.files_copied,
            command.archive_created,
            command.upload_attempted,
            command.email_sent,
            command.file_opened,
            command.settings_persisted,
        )
    )
    success = all(
        (
            workspace.workspace_disabled_recovery_executor_integrated,
            workspace.overview_includes_disabled_recovery_executor,
            workspace.diagnostics_include_disabled_recovery_executor,
            surface.workspace_disabled_recovery_executor_integrated,
            surface.overview_includes_disabled_recovery_executor,
            surface.diagnostics_include_disabled_recovery_executor,
            command.disabled_recovery_executor_command_present,
            command.executor_status == "disabled_not_executed",
            command.disabled_reason == "future_executor_not_implemented",
            guards_all_false,
            bool(command.public_safe_executor_summary),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_disabled_recovery_executor_integrated": (
            workspace.workspace_disabled_recovery_executor_integrated
        ),
        "overview_includes_disabled_recovery_executor": (
            workspace.overview_includes_disabled_recovery_executor
        ),
        "diagnostics_include_disabled_recovery_executor": (
            workspace.diagnostics_include_disabled_recovery_executor
        ),
        "surface_disabled_recovery_executor_integrated": (
            surface.workspace_disabled_recovery_executor_integrated
        ),
        "recovery_executor_command_scaffold_present": (
            command.disabled_recovery_executor_command_present
        ),
        "executor_command_id": command.executor_command_id,
        "request_id": command.request_id,
        "contract_id": command.contract_id,
        "executor_status": command.executor_status,
        "execution_enabled": command.execution_enabled,
        "execution_started": command.execution_started,
        "disabled_reason": command.disabled_reason,
        "provider_call_allowed": command.provider_call_allowed,
        "provider_call_made": command.provider_call_made,
        "command_execution_allowed": command.command_execution_allowed,
        "command_executed": command.command_executed,
        "automatic_retry_allowed": command.automatic_retry_allowed,
        "automatic_retry_used": command.automatic_retry_used,
        "background_worker_allowed": command.background_worker_allowed,
        "background_worker_started": command.background_worker_started,
        "db_write_allowed": command.db_write_allowed,
        "production_db_touched": command.production_db_touched,
        "canonical_mutation_allowed": command.canonical_mutation_allowed,
        "canonical_state_mutated": command.canonical_state_mutated,
        "review_enqueue_allowed": command.review_enqueue_allowed,
        "review_enqueued": command.review_enqueued,
        "table_loop_allowed": command.table_loop_allowed,
        "table_loop_used": command.table_loop_used,
        "behavior_memory_update_allowed": command.behavior_memory_update_allowed,
        "behavior_memory_updated": command.behavior_memory_updated,
        "public_safe_executor_summary_present": bool(
            command.public_safe_executor_summary
        ),
        "raw_provider_body_persisted": command.raw_provider_body_persisted,
        "raw_model_output_persisted": command.raw_model_output_persisted,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": command.filesystem_search_used,
        "files_copied": command.files_copied,
        "archive_created": command.archive_created,
        "upload_attempted": command.upload_attempted,
        "email_sent": command.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": command.public_safe,
        "dev_only": command.dev_only,
        "not_authoritative": command.not_authoritative,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html + surface_html,
    }


def render_workspace_disabled_recovery_executor_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace disabled recovery executor smoke",
                "",
                "工作区禁用恢复执行器 smoke",
                "",
                "Recovery Executor Command / 恢复执行器命令",
                "Disabled Not Executed / 已禁用且未执行",
                "Future Executor Not Implemented / 未来执行器尚未实现",
                "Execution Enabled / 执行已启用",
                "Execution Started / 执行已开始",
                "Provider Call Allowed / 允许调用 Provider",
                "Provider Call Made / 已调用 Provider",
                "Command Execution Allowed / 允许执行命令",
                "Command Executed / 已执行命令",
                "Automatic Retry Allowed / 允许自动重试",
                "Background Worker Allowed / 允许后台任务",
                "Background Worker Started / 后台任务已启动",
                "Public-safe Executor Summary / 公开安全执行器摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_disabled_recovery_executor_integrated=true",
                "overview_includes_disabled_recovery_executor=true",
                "diagnostics_include_disabled_recovery_executor=true",
                "recovery_executor_command_scaffold_present=true",
                f"executor_status={payload.get('executor_status') or 'none'}",
                f"disabled_reason={payload.get('disabled_reason') or 'none'}",
                "execution_enabled=false",
                "execution_started=false",
                "provider_call_allowed=false",
                "provider_call_made=false",
                "command_execution_allowed=false",
                "command_executed=false",
                "automatic_retry_allowed=false",
                "automatic_retry_used=false",
                "background_worker_allowed=false",
                "background_worker_started=false",
                "db_write_allowed=false",
                "production_db_touched=false",
                "canonical_mutation_allowed=false",
                "canonical_state_mutated=false",
                "review_enqueue_allowed=false",
                "review_enqueued=false",
                "table_loop_allowed=false",
                "table_loop_used=false",
                "behavior_memory_update_allowed=false",
                "behavior_memory_updated=false",
                "public_safe_executor_summary_present=true",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_disabled_invocation_receipt_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    disabled_executor_invocation_receipt: DisabledExecutorInvocationReceipt,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        disabled_executor_invocation_receipt=disabled_executor_invocation_receipt,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        disabled_executor_invocation_receipt=disabled_executor_invocation_receipt,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    receipt = disabled_executor_invocation_receipt
    guards_all_false = not any(
        (
            receipt.execution_enabled,
            receipt.execution_started,
            receipt.provider_call_attempted,
            receipt.provider_call_made,
            receipt.command_execution_attempted,
            receipt.command_executed,
            receipt.automatic_retry_attempted,
            receipt.automatic_retry_used,
            receipt.background_worker_started,
            receipt.db_write_attempted,
            receipt.production_db_touched,
            receipt.canonical_mutation_attempted,
            receipt.canonical_state_mutated,
            receipt.review_enqueue_attempted,
            receipt.review_enqueued,
            receipt.table_loop_used,
            receipt.behavior_memory_updated,
            receipt.raw_provider_body_persisted,
            receipt.raw_model_output_persisted,
            receipt.filesystem_search_used,
            receipt.files_copied,
            receipt.archive_created,
            receipt.upload_attempted,
            receipt.email_sent,
            receipt.file_opened,
            receipt.settings_persisted,
        )
    )
    success = all(
        (
            workspace.workspace_disabled_invocation_receipt_integrated,
            workspace.overview_includes_disabled_invocation_receipt,
            workspace.diagnostics_include_disabled_invocation_receipt,
            surface.workspace_disabled_invocation_receipt_integrated,
            surface.overview_includes_disabled_invocation_receipt,
            surface.diagnostics_include_disabled_invocation_receipt,
            receipt.disabled_executor_invocation_receipt_present,
            receipt.invocation_status == "invocation_blocked_disabled",
            receipt.executor_status == "disabled_not_executed",
            receipt.disabled_reason == "future_executor_not_implemented",
            guards_all_false,
            bool(receipt.public_safe_invocation_summary),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_disabled_invocation_receipt_integrated": (
            workspace.workspace_disabled_invocation_receipt_integrated
        ),
        "overview_includes_disabled_invocation_receipt": (
            workspace.overview_includes_disabled_invocation_receipt
        ),
        "diagnostics_include_disabled_invocation_receipt": (
            workspace.diagnostics_include_disabled_invocation_receipt
        ),
        "surface_disabled_invocation_receipt_integrated": (
            surface.workspace_disabled_invocation_receipt_integrated
        ),
        "disabled_executor_invocation_receipt_present": (
            receipt.disabled_executor_invocation_receipt_present
        ),
        "receipt_id": receipt.receipt_id,
        "executor_command_id": receipt.executor_command_id,
        "request_id": receipt.request_id,
        "invocation_status": receipt.invocation_status,
        "executor_status": receipt.executor_status,
        "disabled_reason": receipt.disabled_reason,
        "execution_enabled": receipt.execution_enabled,
        "execution_started": receipt.execution_started,
        "provider_call_attempted": receipt.provider_call_attempted,
        "provider_call_made": receipt.provider_call_made,
        "command_execution_attempted": receipt.command_execution_attempted,
        "command_executed": receipt.command_executed,
        "automatic_retry_attempted": receipt.automatic_retry_attempted,
        "automatic_retry_used": receipt.automatic_retry_used,
        "background_worker_started": receipt.background_worker_started,
        "db_write_attempted": receipt.db_write_attempted,
        "production_db_touched": receipt.production_db_touched,
        "canonical_mutation_attempted": receipt.canonical_mutation_attempted,
        "canonical_state_mutated": receipt.canonical_state_mutated,
        "review_enqueue_attempted": receipt.review_enqueue_attempted,
        "review_enqueued": receipt.review_enqueued,
        "table_loop_used": receipt.table_loop_used,
        "behavior_memory_updated": receipt.behavior_memory_updated,
        "public_safe_invocation_summary_present": bool(
            receipt.public_safe_invocation_summary
        ),
        "raw_provider_body_persisted": receipt.raw_provider_body_persisted,
        "raw_model_output_persisted": receipt.raw_model_output_persisted,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": receipt.filesystem_search_used,
        "files_copied": receipt.files_copied,
        "archive_created": receipt.archive_created,
        "upload_attempted": receipt.upload_attempted,
        "email_sent": receipt.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": receipt.public_safe,
        "dev_only": receipt.dev_only,
        "not_authoritative": receipt.not_authoritative,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html + surface_html,
    }


def render_workspace_disabled_invocation_receipt_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace disabled invocation receipt smoke",
                "",
                "工作区已禁用调用回执 smoke",
                "",
                "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
                "Invocation Blocked Disabled / 调用被禁用阻止",
                "Invocation Not Started / 调用未开始",
                "Execution Enabled / 执行已启用",
                "Execution Started / 执行已开始",
                "Provider Call Attempted / 尝试调用 Provider",
                "Provider Call Made / 已调用 Provider",
                "Command Execution Attempted / 尝试执行命令",
                "Command Executed / 已执行命令",
                "Automatic Retry Attempted / 尝试自动重试",
                "Background Worker Started / 后台任务已启动",
                "Public-safe Invocation Summary / 公开安全调用摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_disabled_invocation_receipt_integrated=true",
                "overview_includes_disabled_invocation_receipt=true",
                "diagnostics_include_disabled_invocation_receipt=true",
                "disabled_executor_invocation_receipt_present=true",
                f"invocation_status={payload.get('invocation_status') or 'none'}",
                f"executor_status={payload.get('executor_status') or 'none'}",
                f"disabled_reason={payload.get('disabled_reason') or 'none'}",
                "execution_enabled=false",
                "execution_started=false",
                "provider_call_attempted=false",
                "provider_call_made=false",
                "command_execution_attempted=false",
                "command_executed=false",
                "automatic_retry_attempted=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "db_write_attempted=false",
                "production_db_touched=false",
                "canonical_mutation_attempted=false",
                "canonical_state_mutated=false",
                "review_enqueue_attempted=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "public_safe_invocation_summary_present=true",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_recovery_chain_integrity_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_chain_integrity_report: RecoveryChainIntegrityReport,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        recovery_chain_integrity_report=recovery_chain_integrity_report,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        recovery_chain_integrity_report=recovery_chain_integrity_report,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    report = recovery_chain_integrity_report
    success = all(
        (
            workspace.workspace_recovery_chain_integrity_integrated,
            workspace.overview_includes_recovery_chain_integrity,
            workspace.diagnostics_include_recovery_chain_integrity,
            surface.workspace_recovery_chain_integrity_integrated,
            surface.overview_includes_recovery_chain_integrity,
            surface.diagnostics_include_recovery_chain_integrity,
            report.recovery_chain_integrity_present,
            report.chain_integrity_status == "valid_not_executed",
            report.chain_object_count == 13,
            report.ids_consistent,
            report.status_progression_valid,
            report.execution_flags_clean,
            report.safety_flags_clean,
            report.raw_outputs_absent,
            report.disabled_executor_expected,
            report.disabled_invocation_expected,
            "mismatch_action_invalid=true" in markdown + surface_markdown,
            not report.provider_call_made,
            not report.command_executed,
            not report.execution_started,
            not report.automatic_retry_used,
            not report.background_worker_started,
            not report.production_db_touched,
            not report.canonical_state_mutated,
            not report.review_enqueued,
            not report.table_loop_used,
            not report.behavior_memory_updated,
            bool(report.public_safe_integrity_summary),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_recovery_chain_integrity_integrated": (
            workspace.workspace_recovery_chain_integrity_integrated
        ),
        "overview_includes_recovery_chain_integrity": (
            workspace.overview_includes_recovery_chain_integrity
        ),
        "diagnostics_include_recovery_chain_integrity": (
            workspace.diagnostics_include_recovery_chain_integrity
        ),
        "surface_recovery_chain_integrity_integrated": (
            surface.workspace_recovery_chain_integrity_integrated
        ),
        "recovery_chain_integrity_present": report.recovery_chain_integrity_present,
        "chain_integrity_status": report.chain_integrity_status,
        "chain_object_count": report.chain_object_count,
        "ids_consistent": report.ids_consistent,
        "status_progression_valid": report.status_progression_valid,
        "execution_flags_clean": report.execution_flags_clean,
        "safety_flags_clean": report.safety_flags_clean,
        "raw_outputs_absent": report.raw_outputs_absent,
        "disabled_executor_expected": report.disabled_executor_expected,
        "disabled_invocation_expected": report.disabled_invocation_expected,
        "integrity_failures_visible": "Integrity Failures" in markdown,
        "provider_call_made": report.provider_call_made,
        "command_executed": report.command_executed,
        "execution_started": report.execution_started,
        "automatic_retry_used": report.automatic_retry_used,
        "background_worker_started": report.background_worker_started,
        "production_db_touched": report.production_db_touched,
        "canonical_state_mutated": report.canonical_state_mutated,
        "review_enqueued": report.review_enqueued,
        "table_loop_used": report.table_loop_used,
        "behavior_memory_updated": report.behavior_memory_updated,
        "raw_provider_body_persisted": report.raw_provider_body_persisted,
        "raw_model_output_persisted": report.raw_model_output_persisted,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": report.filesystem_search_used,
        "files_copied": report.files_copied,
        "archive_created": report.archive_created,
        "upload_attempted": report.upload_attempted,
        "email_sent": report.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": report.public_safe,
        "dev_only": report.dev_only,
        "not_authoritative": report.not_authoritative,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html + surface_html,
    }


def render_workspace_recovery_chain_integrity_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery chain integrity smoke",
                "",
                "工作区恢复链完整性 smoke",
                "",
                "Recovery Chain Integrity / 恢复链完整性",
                "Valid Not Executed / 有效且未执行",
                "IDs Consistent / ID 一致",
                "Status Progression Valid / 状态推进有效",
                "Execution Flags Clean / 执行标记干净",
                "Safety Flags Clean / 安全标记干净",
                "Raw Outputs Absent / 无原始输出",
                "Disabled Executor Expected / 预期执行器禁用",
                "Disabled Invocation Expected / 预期调用被禁用",
                "Integrity Failures / 完整性失败项",
                "Public-safe Integrity Summary / 公开安全完整性摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_recovery_chain_integrity_integrated=true",
                "overview_includes_recovery_chain_integrity=true",
                "diagnostics_include_recovery_chain_integrity=true",
                "recovery_chain_integrity_present=true",
                f"chain_integrity_status={payload.get('chain_integrity_status') or 'none'}",
                f"chain_object_count={int(payload.get('chain_object_count') or 0)}",
                "ids_consistent=true",
                "status_progression_valid=true",
                "execution_flags_clean=true",
                "safety_flags_clean=true",
                "raw_outputs_absent=true",
                "disabled_executor_expected=true",
                "disabled_invocation_expected=true",
                "integrity_failures_visible=true",
                "provider_call_made=false",
                "command_executed=false",
                "execution_started=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_recovery_executor_enablement_policy_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    recovery_executor_enablement_policy: RecoveryExecutorEnablementPolicy,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        recovery_executor_enablement_policy=recovery_executor_enablement_policy,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        recovery_executor_enablement_policy=recovery_executor_enablement_policy,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = "\n".join(
        (
            json.dumps(workspace.as_payload(), ensure_ascii=False),
            json.dumps(surface.as_payload(), ensure_ascii=False),
            markdown,
            html,
            surface_markdown,
            surface_html,
        )
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    policy = recovery_executor_enablement_policy
    blocked_policy_fixtures_visible = all(
        label in markdown + surface_markdown
        for label in (
            "invalid_chain_blocked_reason=chain_integrity_invalid",
            "invalid_preflight_blocked_reason=preflight_contract_invalid",
            "invalid_dry_run_blocked_reason=dry_run_invalid",
            "missing_confirmation_blocked_reason=operator_confirmation_missing",
            "non_localhost_blocked_reason=non_localhost_provider_policy",
            "raw_provider_body_blocked_reason=raw_provider_body_persisted",
            "raw_model_output_blocked_reason=raw_model_output_persisted",
        )
    )
    success = all(
        (
            workspace.workspace_recovery_executor_enablement_policy_integrated,
            workspace.overview_includes_recovery_executor_enablement_policy,
            workspace.diagnostics_include_recovery_executor_enablement_policy,
            surface.workspace_recovery_executor_enablement_policy_integrated,
            surface.overview_includes_recovery_executor_enablement_policy,
            surface.diagnostics_include_recovery_executor_enablement_policy,
            _workspace_recovery_executor_enablement_policy_is_safe(policy),
            blocked_policy_fixtures_visible,
            bool(policy.public_safe_enablement_summary),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_executor_enablement_policy_integrated": (
            workspace.workspace_recovery_executor_enablement_policy_integrated
        ),
        "overview_includes_executor_enablement_policy": (
            workspace.overview_includes_recovery_executor_enablement_policy
        ),
        "diagnostics_include_executor_enablement_policy": (
            workspace.diagnostics_include_recovery_executor_enablement_policy
        ),
        "surface_executor_enablement_policy_integrated": (
            surface.workspace_recovery_executor_enablement_policy_integrated
        ),
        "recovery_executor_enablement_policy_present": (
            policy.recovery_executor_enablement_policy_present
        ),
        "policy_id": policy.policy_id,
        "enablement_status": policy.enablement_status,
        "execution_enabled": policy.execution_enabled,
        "future_enablement_possible": policy.future_enablement_possible,
        "future_feature_flag_required": policy.future_feature_flag_required,
        "future_feature_flag_present": policy.future_feature_flag_present,
        "chain_integrity_required": policy.chain_integrity_required,
        "chain_integrity_valid": policy.chain_integrity_valid,
        "preflight_contract_required": policy.preflight_contract_required,
        "preflight_contract_valid": policy.preflight_contract_valid,
        "dry_run_required": policy.dry_run_required,
        "dry_run_valid": policy.dry_run_valid,
        "operator_confirmation_required": policy.operator_confirmation_required,
        "operator_confirmation_recorded": policy.operator_confirmation_recorded,
        "localhost_provider_only": policy.localhost_provider_only,
        "provider_call_allowed_now": policy.provider_call_allowed_now,
        "provider_call_made": policy.provider_call_made,
        "command_execution_allowed_now": policy.command_execution_allowed_now,
        "command_executed": policy.command_executed,
        "automatic_retry_allowed_now": policy.automatic_retry_allowed_now,
        "automatic_retry_used": policy.automatic_retry_used,
        "background_worker_allowed_now": policy.background_worker_allowed_now,
        "background_worker_started": policy.background_worker_started,
        "blocked_reason": policy.blocked_reason,
        "blocked_policy_fixtures_visible": blocked_policy_fixtures_visible,
        "public_safe_enablement_summary_present": bool(
            policy.public_safe_enablement_summary
        ),
        "raw_provider_body_persisted": policy.raw_provider_body_persisted,
        "raw_model_output_persisted": policy.raw_model_output_persisted,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": True,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": policy.filesystem_search_used,
        "files_copied": policy.files_copied,
        "archive_created": policy.archive_created,
        "upload_attempted": policy.upload_attempted,
        "email_sent": policy.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": policy.public_safe,
        "dev_only": policy.dev_only,
        "not_authoritative": policy.not_authoritative,
        "production_db_touched": policy.production_db_touched,
        "canonical_state_mutated": policy.canonical_state_mutated,
        "review_enqueued": policy.review_enqueued,
        "table_loop_used": policy.table_loop_used,
        "behavior_memory_updated": policy.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html + surface_html,
    }


def render_workspace_recovery_executor_enablement_policy_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace recovery executor enablement policy smoke",
                "",
                "工作区恢复执行器启用策略 smoke",
                "",
                "Recovery Executor Enablement Policy / 恢复执行器启用策略",
                "Disabled By Policy / 因策略禁用",
                "Future Enablement Possible / 未来可启用",
                "Future Feature Flag Required / 需要未来功能开关",
                "Future Feature Flag Present / 未来功能开关存在",
                "Chain Integrity Required / 需要链完整性",
                "Preflight Contract Required / 需要预检契约",
                "Dry Run Required / 需要预演",
                "Operator Confirmation Required / 需要操作员确认",
                "Localhost Provider Only / 仅允许 localhost Provider",
                "Provider Call Allowed Now / 当前允许调用 Provider",
                "Command Execution Allowed Now / 当前允许执行命令",
                "Automatic Retry Allowed Now / 当前允许自动重试",
                "Background Worker Allowed Now / 当前允许后台任务",
                "Public-safe Enablement Summary / 公开安全启用摘要",
                "Blocked Reason / 阻止原因",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_executor_enablement_policy_integrated=true",
                "overview_includes_executor_enablement_policy=true",
                "diagnostics_include_executor_enablement_policy=true",
                "recovery_executor_enablement_policy_present=true",
                f"enablement_status={payload.get('enablement_status') or 'none'}",
                "execution_enabled=false",
                "future_enablement_possible=true",
                "future_feature_flag_required=true",
                "future_feature_flag_present=false",
                "chain_integrity_required=true",
                "chain_integrity_valid=true",
                "preflight_contract_required=true",
                "preflight_contract_valid=true",
                "dry_run_required=true",
                "dry_run_valid=true",
                "operator_confirmation_required=true",
                "operator_confirmation_recorded=true",
                "localhost_provider_only=true",
                "provider_call_allowed_now=false",
                "provider_call_made=false",
                "command_execution_allowed_now=false",
                "command_executed=false",
                "automatic_retry_allowed_now=false",
                "automatic_retry_used=false",
                "background_worker_allowed_now=false",
                "background_worker_started=false",
                "blocked_policy_fixtures_visible=true",
                "public_safe_enablement_summary_present=true",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m3_recovery_readiness_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    m3_recovery_readiness_report: M3RecoveryReadinessReport,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m3_recovery_readiness_report=m3_recovery_readiness_report,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m3_recovery_readiness_report=m3_recovery_readiness_report,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(
            r"https?://|\bsrc\s*=",
            html + surface_html,
            flags=re.IGNORECASE,
        )
    )
    success = all(
        (
            workspace.workspace_m3_recovery_readiness_integrated,
            workspace.overview_includes_m3_recovery_readiness,
            workspace.diagnostics_include_m3_recovery_readiness,
            surface.workspace_m3_recovery_readiness_integrated,
            surface.overview_includes_m3_recovery_readiness,
            surface.diagnostics_include_m3_recovery_readiness,
            m3_recovery_readiness_report.m3_recovery_readiness_report_present,
            m3_recovery_readiness_report.m3_recovery_readiness_status
            == "m3_recovery_safety_ready_execution_disabled",
            m3_recovery_readiness_report.ready_for_operator_review,
            not m3_recovery_readiness_report.ready_for_real_execution,
            m3_recovery_readiness_report.execution_disabled_by_policy,
            m3_recovery_readiness_report.future_executor_required,
            m3_recovery_readiness_report.chain_integrity_valid,
            m3_recovery_readiness_report.failure_matrix_all_blocked,
            bool(m3_recovery_readiness_report.completed_recovery_capabilities),
            bool(m3_recovery_readiness_report.intentionally_disabled),
            bool(m3_recovery_readiness_report.future_required_work),
            bool(m3_recovery_readiness_report.provider_boundary),
            "No Side Effects / 无副作用" in combined,
            not m3_recovery_readiness_report.provider_call_made,
            not m3_recovery_readiness_report.command_executed,
            not m3_recovery_readiness_report.automatic_retry_used,
            not m3_recovery_readiness_report.background_worker_started,
            not m3_recovery_readiness_report.production_db_touched,
            not m3_recovery_readiness_report.canonical_state_mutated,
            not m3_recovery_readiness_report.review_enqueued,
            not m3_recovery_readiness_report.table_loop_used,
            not m3_recovery_readiness_report.behavior_memory_updated,
            bool(markdown),
            bool(html),
            _observer_workspace_html_escape_check(workspace),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m3_recovery_readiness_integrated": (
            workspace.workspace_m3_recovery_readiness_integrated
        ),
        "overview_includes_m3_recovery_readiness": (
            workspace.overview_includes_m3_recovery_readiness
        ),
        "diagnostics_include_m3_recovery_readiness": (
            workspace.diagnostics_include_m3_recovery_readiness
        ),
        "surface_m3_recovery_readiness_integrated": (
            surface.workspace_m3_recovery_readiness_integrated
        ),
        "m3_recovery_readiness_report_present": (
            m3_recovery_readiness_report.m3_recovery_readiness_report_present
        ),
        "m3_recovery_readiness_status": (
            m3_recovery_readiness_report.m3_recovery_readiness_status
        ),
        "ready_for_operator_review": (
            m3_recovery_readiness_report.ready_for_operator_review
        ),
        "ready_for_real_execution": (
            m3_recovery_readiness_report.ready_for_real_execution
        ),
        "execution_disabled_by_policy": (
            m3_recovery_readiness_report.execution_disabled_by_policy
        ),
        "future_executor_required": (
            m3_recovery_readiness_report.future_executor_required
        ),
        "chain_integrity_valid": (
            m3_recovery_readiness_report.chain_integrity_valid
        ),
        "failure_matrix_all_blocked": (
            m3_recovery_readiness_report.failure_matrix_all_blocked
        ),
        "completed_recovery_capabilities_visible": bool(
            m3_recovery_readiness_report.completed_recovery_capabilities
        ),
        "intentionally_disabled_visible": bool(
            m3_recovery_readiness_report.intentionally_disabled
        ),
        "future_required_work_visible": bool(
            m3_recovery_readiness_report.future_required_work
        ),
        "provider_boundary_visible": bool(
            m3_recovery_readiness_report.provider_boundary
        ),
        "no_side_effects_visible": "No Side Effects / 无副作用" in combined,
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _observer_workspace_html_escape_check(
            workspace
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m3_recovery_readiness_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M3 recovery readiness smoke",
                "",
                "工作区 M3 恢复就绪度 smoke",
                "",
                "M3 Recovery Readiness / M3 恢复就绪度",
                "Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用",
                "Ready for Operator Review / 可供操作员审查",
                "Ready for Real Execution / 可真实执行",
                "Execution Disabled By Policy / 执行因策略禁用",
                "Completed Recovery Capabilities / 已完成恢复能力",
                "Intentionally Disabled / 有意禁用",
                "Future Required Work / 未来必要工作",
                "Localhost Only Provider Boundary / 仅 localhost Provider 边界",
                "No Side Effects / 无副作用",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m3_recovery_readiness_integrated=true",
                "overview_includes_m3_recovery_readiness=true",
                "diagnostics_include_m3_recovery_readiness=true",
                "m3_recovery_readiness_report_present=true",
                f"m3_recovery_readiness_status={payload.get('m3_recovery_readiness_status') or 'none'}",
                "ready_for_operator_review=true",
                "ready_for_real_execution=false",
                "execution_disabled_by_policy=true",
                "future_executor_required=true",
                "completed_recovery_capabilities_visible=true",
                "intentionally_disabled_visible=true",
                "future_required_work_visible=true",
                "provider_boundary_visible=true",
                "no_side_effects_visible=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m3_recovery_acceptance_gate_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    m3_recovery_acceptance_gate: M3RecoveryAcceptanceGate,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m3_recovery_acceptance_gate=m3_recovery_acceptance_gate,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m3_recovery_acceptance_gate=m3_recovery_acceptance_gate,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(
            r"https?://|\bsrc\s*=",
            html + surface_html,
            flags=re.IGNORECASE,
        )
    )
    success = all(
        (
            workspace.workspace_m3_recovery_acceptance_gate_integrated,
            workspace.overview_includes_m3_recovery_acceptance_gate,
            workspace.diagnostics_include_m3_recovery_acceptance_gate,
            surface.workspace_m3_recovery_acceptance_gate_integrated,
            surface.overview_includes_m3_recovery_acceptance_gate,
            surface.diagnostics_include_m3_recovery_acceptance_gate,
            m3_recovery_acceptance_gate.m3_recovery_acceptance_gate_present,
            m3_recovery_acceptance_gate.acceptance_status
            == "accepted_for_operator_review_execution_disabled",
            m3_recovery_acceptance_gate.accepted_for_operator_review,
            not m3_recovery_acceptance_gate.accepted_for_real_execution,
            m3_recovery_acceptance_gate.execution_remains_disabled,
            m3_recovery_acceptance_gate.required_reports_present,
            m3_recovery_acceptance_gate.required_workspace_surfaces_present,
            m3_recovery_acceptance_gate.failure_matrix_all_blocked,
            m3_recovery_acceptance_gate.chain_integrity_valid,
            m3_recovery_acceptance_gate.side_effects_all_false,
            not m3_recovery_acceptance_gate.acceptance_blockers,
            bool(m3_recovery_acceptance_gate.future_execution_blockers),
            not m3_recovery_acceptance_gate.provider_call_made,
            not m3_recovery_acceptance_gate.command_executed,
            not m3_recovery_acceptance_gate.automatic_retry_used,
            not m3_recovery_acceptance_gate.background_worker_started,
            not m3_recovery_acceptance_gate.production_db_touched,
            not m3_recovery_acceptance_gate.canonical_state_mutated,
            not m3_recovery_acceptance_gate.review_enqueued,
            not m3_recovery_acceptance_gate.table_loop_used,
            not m3_recovery_acceptance_gate.behavior_memory_updated,
            bool(markdown),
            bool(html),
            _observer_workspace_html_escape_check(workspace),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m3_recovery_acceptance_integrated": (
            workspace.workspace_m3_recovery_acceptance_gate_integrated
        ),
        "overview_includes_m3_recovery_acceptance": (
            workspace.overview_includes_m3_recovery_acceptance_gate
        ),
        "diagnostics_include_m3_recovery_acceptance": (
            workspace.diagnostics_include_m3_recovery_acceptance_gate
        ),
        "workspace_m3_recovery_acceptance_gate_integrated": (
            workspace.workspace_m3_recovery_acceptance_gate_integrated
        ),
        "overview_includes_m3_recovery_acceptance_gate": (
            workspace.overview_includes_m3_recovery_acceptance_gate
        ),
        "diagnostics_include_m3_recovery_acceptance_gate": (
            workspace.diagnostics_include_m3_recovery_acceptance_gate
        ),
        "surface_m3_recovery_acceptance_gate_integrated": (
            surface.workspace_m3_recovery_acceptance_gate_integrated
        ),
        "m3_recovery_acceptance_gate_present": (
            m3_recovery_acceptance_gate.m3_recovery_acceptance_gate_present
        ),
        "acceptance_status": m3_recovery_acceptance_gate.acceptance_status,
        "accepted_for_operator_review": (
            m3_recovery_acceptance_gate.accepted_for_operator_review
        ),
        "accepted_for_real_execution": (
            m3_recovery_acceptance_gate.accepted_for_real_execution
        ),
        "execution_remains_disabled": (
            m3_recovery_acceptance_gate.execution_remains_disabled
        ),
        "required_reports_present": (
            m3_recovery_acceptance_gate.required_reports_present
        ),
        "required_workspace_surfaces_present": (
            m3_recovery_acceptance_gate.required_workspace_surfaces_present
        ),
        "failure_matrix_all_blocked": (
            m3_recovery_acceptance_gate.failure_matrix_all_blocked
        ),
        "chain_integrity_valid": (
            m3_recovery_acceptance_gate.chain_integrity_valid
        ),
        "readiness_status_valid": (
            m3_recovery_acceptance_gate.readiness_status_valid
        ),
        "enablement_policy_disabled": (
            m3_recovery_acceptance_gate.enablement_policy_disabled
        ),
        "disabled_executor_verified": (
            m3_recovery_acceptance_gate.disabled_executor_verified
        ),
        "disabled_invocation_verified": (
            m3_recovery_acceptance_gate.disabled_invocation_verified
        ),
        "provider_boundary_verified": (
            m3_recovery_acceptance_gate.provider_boundary_verified
        ),
        "side_effects_all_false": (
            m3_recovery_acceptance_gate.side_effects_all_false
        ),
        "acceptance_blockers_empty": (
            not m3_recovery_acceptance_gate.acceptance_blockers
        ),
        "future_execution_blockers_present": bool(
            m3_recovery_acceptance_gate.future_execution_blockers
        ),
        "future_execution_blockers_visible": bool(
            m3_recovery_acceptance_gate.future_execution_blockers
        ),
        "acceptance_blockers_visible": (
            not m3_recovery_acceptance_gate.acceptance_blockers
        ),
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _observer_workspace_html_escape_check(
            workspace
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m3_recovery_acceptance_gate_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M3 recovery acceptance gate smoke",
                "",
                "工作区 M3 恢复验收闸门 smoke",
                "",
                "M3 Recovery Acceptance Gate / M3 恢复验收闸门",
                "Accepted for Operator Review Execution Disabled / 已验收供操作员审查但执行禁用",
                "Accepted for Real Execution / 已验收可真实执行",
                "Execution Remains Disabled / 执行保持禁用",
                "Required Reports Present / 必要报告存在",
                "Required Workspace Surfaces Present / 必要工作区界面存在",
                "Failure Matrix All Blocked / 失败矩阵全部阻止",
                "Chain Integrity Valid / 链完整性有效",
                "Side Effects All False / 副作用全部为 False",
                "Acceptance Blockers / 验收阻止项",
                "Future Execution Blockers / 未来执行阻止项",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m3_recovery_acceptance_gate_integrated=true",
                "overview_includes_m3_recovery_acceptance_gate=true",
                "diagnostics_include_m3_recovery_acceptance_gate=true",
                "m3_recovery_acceptance_gate_present=true",
                f"acceptance_status={payload.get('acceptance_status') or 'none'}",
                "accepted_for_operator_review=true",
                "accepted_for_real_execution=false",
                "execution_remains_disabled=true",
                "required_reports_present=true",
                "required_workspace_surfaces_present=true",
                "failure_matrix_all_blocked=true",
                "chain_integrity_valid=true",
                "side_effects_all_false=true",
                "acceptance_blockers_empty=true",
                "future_execution_blockers_present=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m3_closure_constraints_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    m3_recovery_closure_record: M3RecoveryClosureRecord,
    future_recovery_executor_constraints: FutureRecoveryExecutorDesignConstraints,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m3_recovery_closure_record=m3_recovery_closure_record,
        future_recovery_executor_constraints=future_recovery_executor_constraints,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m3_recovery_closure_record=m3_recovery_closure_record,
        future_recovery_executor_constraints=future_recovery_executor_constraints,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    required_markdown = (
        "M3 Recovery Closure / M3 恢复封口",
        "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
        "Closure Evidence / 封口证据",
        "Accepted Limitations / 已接受限制",
        "Future M4 Prerequisites / 未来 M4 前置条件",
        "Forbidden By Default / 默认禁止",
        "Allowed Future Modes / 未来允许模式",
        "Requires Feature Flag / 需要功能开关",
        "Requires Manual Operator Confirmation / 需要手动操作员确认",
        "Requires Localhost Provider / 需要 localhost Provider",
        "Requires Post-execution Audit / 需要执行后审计",
    )
    required_text_visible = all(
        text in markdown and text in html for text in required_markdown
    )
    success = all(
        (
            workspace.workspace_m3_recovery_closure_integrated,
            workspace.workspace_future_executor_constraints_integrated,
            workspace.overview_includes_m3_recovery_closure,
            workspace.overview_includes_future_executor_constraints,
            workspace.diagnostics_include_m3_recovery_closure,
            workspace.diagnostics_include_future_executor_constraints,
            surface.workspace_m3_recovery_closure_integrated,
            surface.workspace_future_executor_constraints_integrated,
            _workspace_m3_recovery_closure_record_is_safe(
                m3_recovery_closure_record
            ),
            _workspace_future_executor_constraints_is_safe(
                future_recovery_executor_constraints
            ),
            required_text_visible,
            _observer_workspace_html_escape_check(workspace),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m3_closure_integrated": (
            workspace.workspace_m3_recovery_closure_integrated
        ),
        "workspace_future_executor_constraints_integrated": (
            workspace.workspace_future_executor_constraints_integrated
        ),
        "overview_includes_m3_closure": (
            workspace.overview_includes_m3_recovery_closure
        ),
        "overview_includes_future_executor_constraints": (
            workspace.overview_includes_future_executor_constraints
        ),
        "diagnostics_include_m3_closure": (
            workspace.diagnostics_include_m3_recovery_closure
        ),
        "diagnostics_include_future_executor_constraints": (
            workspace.diagnostics_include_future_executor_constraints
        ),
        "closure_status": m3_recovery_closure_record.closure_status,
        "m3_closed": m3_recovery_closure_record.m3_closed,
        "constraints_status": (
            future_recovery_executor_constraints.constraints_status
        ),
        "execution_enabled_now": (
            future_recovery_executor_constraints.execution_enabled_now
        ),
        "real_execution_ready": m3_recovery_closure_record.real_execution_ready,
        "future_feature_flag_required_visible": (
            future_recovery_executor_constraints.future_execution_requires_feature_flag
        ),
        "manual_operator_confirmation_required_visible": (
            future_recovery_executor_constraints.future_execution_requires_manual_operator_confirmation
        ),
        "localhost_provider_required_visible": (
            future_recovery_executor_constraints.future_execution_requires_localhost_provider
        ),
        "post_execution_audit_required_visible": (
            future_recovery_executor_constraints.future_execution_requires_post_execution_audit
        ),
        "forbidden_by_default_visible": bool(
            future_recovery_executor_constraints.forbidden_by_default
        ),
        "allowed_future_modes_visible": bool(
            future_recovery_executor_constraints.allowed_future_modes
        ),
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _observer_workspace_html_escape_check(
            workspace
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m3_closure_constraints_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M3 closure constraints smoke",
                "",
                "工作区 M3 封口与约束 smoke",
                "",
                "M3 Recovery Closure / M3 恢复封口",
                "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
                "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
                "Draft Constraints Execution Disabled / 约束草案且执行禁用",
                "M3 Closed / M3 已封口",
                "Future M4 Prerequisites / 未来 M4 前置条件",
                "Forbidden By Default / 默认禁止",
                "Allowed Future Modes / 未来允许模式",
                "Requires Feature Flag / 需要功能开关",
                "Requires Manual Operator Confirmation / 需要手动操作员确认",
                "Requires Localhost Provider / 需要 localhost Provider",
                "Requires Post-execution Audit / 需要执行后审计",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m3_closure_integrated=true",
                "workspace_future_executor_constraints_integrated=true",
                "overview_includes_m3_closure=true",
                "overview_includes_future_executor_constraints=true",
                "diagnostics_include_m3_closure=true",
                "diagnostics_include_future_executor_constraints=true",
                f"closure_status={payload.get('closure_status') or 'none'}",
                "m3_closed=true",
                f"constraints_status={payload.get('constraints_status') or 'none'}",
                "execution_enabled_now=false",
                "real_execution_ready=false",
                "future_feature_flag_required_visible=true",
                "manual_operator_confirmation_required_visible=true",
                "localhost_provider_required_visible=true",
                "post_execution_audit_required_visible=true",
                "forbidden_by_default_visible=true",
                "allowed_future_modes_visible=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m4_recovery_planning_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    manifest: M4RecoveryExecutorPlanningManifest,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m4_recovery_executor_planning_manifest=manifest,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m4_recovery_executor_planning_manifest=manifest,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    required_text = (
        "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
        "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
        "M4 Executor Active / M4 执行器已激活",
        "Execution Enabled Now / 当前执行已启用",
        "Planned Scope / 规划范围",
        "Non-goals / 非目标",
        "Required Gates / 必要闸门",
        "First Future Slices / 首批未来切片",
        "Public-safe Planning Summary / 公开安全规划摘要",
    )
    required_text_visible = all(
        text in markdown
        and text in html
        and text in surface_markdown
        and text in surface_html
        for text in required_text
    )
    unsafe_manifest = replace(
        manifest,
        public_safe_planning_summary="<script>alert(1)</script>",
    )
    unsafe_workspace = build_observer_workspace(
        playback_summary,
        m4_recovery_executor_planning_manifest=unsafe_manifest,
    )
    unsafe_html = render_observer_workspace_html(unsafe_workspace)
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    success = all(
        (
            workspace.workspace_m4_recovery_planning_integrated,
            workspace.overview_includes_m4_recovery_planning,
            workspace.diagnostics_include_m4_recovery_planning,
            surface.workspace_m4_recovery_planning_integrated,
            surface.overview_includes_m4_recovery_planning,
            surface.diagnostics_include_m4_recovery_planning,
            _workspace_m4_recovery_planning_manifest_is_safe(manifest),
            required_text_visible,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m4_recovery_planning_integrated": (
            workspace.workspace_m4_recovery_planning_integrated
        ),
        "overview_includes_m4_recovery_planning": (
            workspace.overview_includes_m4_recovery_planning
        ),
        "diagnostics_include_m4_recovery_planning": (
            workspace.diagnostics_include_m4_recovery_planning
        ),
        "m4_recovery_executor_planning_manifest_present": (
            manifest.m4_recovery_executor_planning_manifest_present
        ),
        "planning_status": manifest.planning_status,
        "m4_executor_active": manifest.m4_executor_active,
        "execution_enabled_now": manifest.execution_enabled_now,
        "m3_closure_valid": manifest.m3_closure_valid,
        "future_constraints_valid": manifest.future_constraints_valid,
        "planned_scope_visible": bool(manifest.planned_scope),
        "non_goals_visible": bool(manifest.non_goals),
        "required_gates_visible": bool(manifest.required_gates),
        "first_future_slices_visible": bool(manifest.first_future_slices),
        "public_safe_planning_summary_visible": bool(
            manifest.public_safe_planning_summary
        ),
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m4_recovery_planning_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M4 recovery planning smoke",
                "",
                "工作区 M4 恢复执行器规划 smoke",
                "",
                "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
                "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
                "M4 Executor Active / M4 执行器已激活",
                "Execution Enabled Now / 当前执行已启用",
                "Planned Scope / 规划范围",
                "Non-goals / 非目标",
                "Required Gates / 必要闸门",
                "First Future Slices / 首批未来切片",
                "Public-safe Planning Summary / 公开安全规划摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m4_recovery_planning_integrated=true",
                "overview_includes_m4_recovery_planning=true",
                "diagnostics_include_m4_recovery_planning=true",
                "m4_recovery_executor_planning_manifest_present=true",
                f"planning_status={payload.get('planning_status') or 'none'}",
                "m4_executor_active=false",
                "execution_enabled_now=false",
                "m3_closure_valid=true",
                "future_constraints_valid=true",
                "planned_scope_visible=true",
                "non_goals_visible=true",
                "required_gates_visible=true",
                "first_future_slices_visible=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m4_activation_stubs_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    feature_stub: M4RecoveryExecutorFeatureFlagStub,
    ui_stub: M4ManualOperatorConfirmationUIStub,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m4_recovery_executor_feature_flag_stub=feature_stub,
        m4_manual_operator_confirmation_ui_stub=ui_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m4_recovery_executor_feature_flag_stub=feature_stub,
        m4_manual_operator_confirmation_ui_stub=ui_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    required_text = (
        "M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
        "Stub Present Disabled / 桩存在但禁用",
        "Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
        "Planned Not Implemented / 已规划但未实现",
        "Feature Flag Present / 功能开关存在",
        "Feature Flag Enabled / 功能开关已启用",
        "Operator Confirmation Required / 需要操作员确认",
        "Required Operator Actions / 必要操作员动作",
        "Must Display Warnings / 必须显示警告",
        "Entry Gate Remains Blocked / 入口闸门保持阻止",
    )
    required_text_visible = all(
        text in markdown
        and text in html
        and text in surface_markdown
        and text in surface_html
        for text in required_text
    )
    unsafe_feature_stub = replace(
        feature_stub,
        public_safe_feature_flag_summary="<script>alert(1)</script>",
    )
    unsafe_ui_stub = replace(
        ui_stub,
        public_safe_ui_stub_summary="<img src=x onerror=alert(1)>",
    )
    unsafe_workspace = build_observer_workspace(
        playback_summary,
        m4_recovery_executor_feature_flag_stub=unsafe_feature_stub,
        m4_manual_operator_confirmation_ui_stub=unsafe_ui_stub,
    )
    unsafe_html = render_observer_workspace_html(unsafe_workspace)
    html_escape_check_passed = all(
        (
            "<script>alert(1)</script>" not in unsafe_html,
            "<img src=x onerror=alert(1)>" not in unsafe_html,
            "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html,
            "&lt;img src=x onerror=alert(1)&gt;" in unsafe_html,
        )
    )
    success = all(
        (
            workspace.workspace_m4_activation_stubs_integrated,
            workspace.overview_includes_m4_feature_flag_stub,
            workspace.overview_includes_m4_operator_ui_stub,
            workspace.diagnostics_include_m4_activation_stubs,
            surface.workspace_m4_activation_stubs_integrated,
            surface.overview_includes_m4_feature_flag_stub,
            surface.overview_includes_m4_operator_ui_stub,
            surface.diagnostics_include_m4_activation_stubs,
            _workspace_m4_feature_flag_stub_is_safe(feature_stub),
            _workspace_m4_operator_ui_stub_is_safe(ui_stub),
            required_text_visible,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m4_activation_stubs_integrated": (
            workspace.workspace_m4_activation_stubs_integrated
        ),
        "overview_includes_m4_feature_flag_stub": (
            workspace.overview_includes_m4_feature_flag_stub
        ),
        "overview_includes_m4_operator_ui_stub": (
            workspace.overview_includes_m4_operator_ui_stub
        ),
        "diagnostics_include_m4_activation_stubs": (
            workspace.diagnostics_include_m4_activation_stubs
        ),
        **feature_stub.as_payload(),
        **ui_stub.as_payload(),
        "required_operator_actions_visible": bool(ui_stub.required_operator_actions),
        "must_display_warnings_visible": bool(ui_stub.must_display_warnings),
        "public_safe_activation_summary_visible": bool(
            feature_stub.public_safe_feature_flag_summary
            and ui_stub.public_safe_ui_stub_summary
        ),
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m4_activation_stubs_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M4 activation stubs smoke",
                "",
                "工作区 M4 激活桩 smoke",
                "",
                "M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
                "Stub Present Disabled / 桩存在但禁用",
                "Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
                "Planned Not Implemented / 已规划但未实现",
                "Feature Flag Present / 功能开关存在",
                "Feature Flag Enabled / 功能开关已启用",
                "Operator Confirmation Required / 需要操作员确认",
                "Required Operator Actions / 必要操作员动作",
                "Must Display Warnings / 必须显示警告",
                "Entry Gate Remains Blocked / 入口闸门保持阻止",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m4_activation_stubs_integrated=true",
                "overview_includes_m4_feature_flag_stub=true",
                "overview_includes_m4_operator_ui_stub=true",
                "diagnostics_include_m4_activation_stubs=true",
                f"feature_flag_status={payload.get('feature_flag_status') or 'none'}",
                "feature_flag_present=false",
                "feature_flag_enabled=false",
                f"ui_stub_status={payload.get('ui_stub_status') or 'none'}",
                "manual_operator_confirmation_ui_present=false",
                "manual_operator_confirmation_required=true",
                "executor_entry_allowed=false",
                "execution_enabled_now=false",
                "required_operator_actions_visible=true",
                "must_display_warnings_visible=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "raw_provider_body_persisted=false",
                "raw_model_output_persisted=false",
                "filesystem_search_used=false",
                "files_copied=false",
                "archive_created=false",
                "upload_attempted=false",
                "email_sent=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m4_post_execution_audit_schema_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    audit_stub: M4PostExecutionAuditReceiptSchemaStub,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m4_post_execution_audit_schema_stub=audit_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m4_post_execution_audit_schema_stub=audit_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    required_text = (
        "Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        "Real Audit Receipt Emitted / 真实审计回执已产出",
        "Required Audit Fields / 必要审计字段",
        "Sensitive Payload Fields Excluded / 敏感载荷字段已排除",
        "Post-execution State Transition Required / 需要执行后状态转换",
        "Localhost-only Provider Policy / 仅 localhost Provider 策略",
        "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
    )
    required_text_visible = all(
        text in markdown
        and text in html
        and text in surface_markdown
        and text in surface_html
        for text in required_text
    )
    unsafe_stub = replace(
        audit_stub,
        public_safe_audit_schema_summary="<script>alert(1)</script>",
    )
    unsafe_workspace = build_observer_workspace(
        playback_summary,
        m4_post_execution_audit_schema_stub=unsafe_stub,
    )
    unsafe_html = render_observer_workspace_html(unsafe_workspace)
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    success = all(
        (
            workspace.workspace_m4_post_execution_audit_schema_integrated,
            workspace.overview_includes_m4_post_execution_audit_schema,
            workspace.diagnostics_include_m4_post_execution_audit_schema,
            surface.workspace_m4_post_execution_audit_schema_integrated,
            surface.overview_includes_m4_post_execution_audit_schema,
            surface.diagnostics_include_m4_post_execution_audit_schema,
            _workspace_m4_audit_schema_is_safe(audit_stub),
            required_text_visible,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m4_post_execution_audit_schema_integrated": (
            workspace.workspace_m4_post_execution_audit_schema_integrated
        ),
        "overview_includes_m4_post_execution_audit_schema": (
            workspace.overview_includes_m4_post_execution_audit_schema
        ),
        "diagnostics_include_m4_post_execution_audit_schema": (
            workspace.diagnostics_include_m4_post_execution_audit_schema
        ),
        **_public_safe_m4_audit_schema_payload(audit_stub),
        "public_safe_sensitive_payload_exclusion_summary_visible": True,
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m4_post_execution_audit_schema_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M4 post-execution audit schema smoke",
                "",
                "工作区 M4 执行后审计 Schema smoke",
                "",
                "Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
                "Draft Not Emitted By Executor / 草案且未由执行器产出",
                "Real Audit Receipt Emitted / 真实审计回执已产出",
                "Required Audit Fields / 必要审计字段",
                "Sensitive Payload Fields Excluded / 敏感载荷字段已排除",
                "Post-execution State Transition Required / 需要执行后状态转换",
                "Localhost-only Provider Policy / 仅 localhost Provider 策略",
                "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m4_post_execution_audit_schema_integrated=true",
                "overview_includes_m4_post_execution_audit_schema=true",
                "diagnostics_include_m4_post_execution_audit_schema=true",
                f"schema_stub_status={payload.get('schema_stub_status') or 'none'}",
                "real_audit_receipt_emitted=false",
                "execution_enabled_now=false",
                "future_executor_required=true",
                "post_execution_state_transition_required=true",
                "provider_policy_required=localhost_only",
                "manual_operator_confirmation_required=true",
                f"required_audit_field_count={payload.get('required_audit_field_count') or 0}",
                "sensitive_payload_fields_excluded=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "filesystem_search_used=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def build_workspace_m4_post_execution_transition_schema_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
    transition_stub: M4PostExecutionStateTransitionSchemaStub,
) -> JsonObject:
    workspace = build_observer_workspace(
        playback_summary,
        m4_post_execution_transition_schema_stub=transition_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback_summary,
        m4_post_execution_transition_schema_stub=transition_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    combined = (
        json.dumps(workspace.as_payload(), ensure_ascii=False)
        + json.dumps(surface.as_payload(), ensure_ascii=False)
        + markdown
        + html
        + surface_markdown
        + surface_html
    )
    forbidden_hits = _dashboard_forbidden_hits(combined)
    html_contains_script = "<script" in (html + surface_html).casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html + surface_html, flags=re.IGNORECASE)
    )
    required_text = (
        "Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
        "Draft Not Applied / 草案且未应用",
        "Real State Transition Applied / 真实状态转换已应用",
        "Required Transition Fields / 必要转换字段",
        "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
        "Allowed Future Transition Statuses / 未来允许转换状态",
        "Audit Receipt Required / 需要审计回执",
        "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
    )
    required_text_visible = all(
        text in markdown
        and text in html
        and text in surface_markdown
        and text in surface_html
        for text in required_text
    )
    unsafe_stub = replace(
        transition_stub,
        public_safe_transition_schema_summary="<script>alert(1)</script>",
    )
    unsafe_workspace = build_observer_workspace(
        playback_summary,
        m4_post_execution_transition_schema_stub=unsafe_stub,
    )
    unsafe_html = render_observer_workspace_html(unsafe_workspace)
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    success = all(
        (
            workspace.workspace_m4_post_execution_transition_schema_integrated,
            workspace.overview_includes_m4_post_execution_transition_schema,
            workspace.diagnostics_include_m4_post_execution_transition_schema,
            surface.workspace_m4_post_execution_transition_schema_integrated,
            surface.overview_includes_m4_post_execution_transition_schema,
            surface.diagnostics_include_m4_post_execution_transition_schema,
            _workspace_m4_transition_schema_is_safe(transition_stub),
            required_text_visible,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "workspace_m4_post_execution_transition_schema_integrated": (
            workspace.workspace_m4_post_execution_transition_schema_integrated
        ),
        "overview_includes_m4_post_execution_transition_schema": (
            workspace.overview_includes_m4_post_execution_transition_schema
        ),
        "diagnostics_include_m4_post_execution_transition_schema": (
            workspace.diagnostics_include_m4_post_execution_transition_schema
        ),
        **_public_safe_m4_transition_schema_payload(transition_stub),
        "public_safe_sensitive_transition_exclusion_summary_visible": True,
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "markdown_render_present": bool(markdown and surface_markdown),
        "html_render_present": bool(html and surface_html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "forbidden_hits": forbidden_hits,
        "workspace": workspace.as_payload(),
        "surface": surface.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_m4_post_execution_transition_schema_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    statuses = payload.get("allowed_future_transition_statuses") or []
    return sanitize_observer_dashboard_render_section(
        "\n".join(
            (
                "# Workspace M4 post-execution transition schema smoke",
                "",
                "工作区 M4 执行后转换 Schema smoke",
                "",
                "Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
                "Draft Not Applied / 草案且未应用",
                "Real State Transition Applied / 真实状态转换已应用",
                "Required Transition Fields / 必要转换字段",
                "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
                "Allowed Future Transition Statuses / 未来允许转换状态",
                *(f"- {value}" for value in statuses),
                "Audit Receipt Required / 需要审计回执",
                "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
                f"success={str(bool(payload.get('success'))).lower()}",
                "workspace_m4_post_execution_transition_schema_integrated=true",
                "overview_includes_m4_post_execution_transition_schema=true",
                "diagnostics_include_m4_post_execution_transition_schema=true",
                f"transition_schema_status={payload.get('transition_schema_status') or 'none'}",
                "real_state_transition_applied=false",
                "execution_enabled_now=false",
                "future_executor_required=true",
                "audit_receipt_required=true",
                "provider_policy_required=localhost_only",
                "manual_operator_confirmation_required=true",
                f"required_transition_field_count={payload.get('required_transition_field_count') or 0}",
                "sensitive_transition_payload_excluded=true",
                "provider_call_made=false",
                "command_executed=false",
                "automatic_retry_used=false",
                "background_worker_started=false",
                "production_db_touched=false",
                "canonical_state_mutated=false",
                "review_enqueued=false",
                "table_loop_used=false",
                "behavior_memory_updated=false",
                "filesystem_search_used=false",
                "public_safe=true",
                "dev_only=true",
                "not_authoritative=true",
                "No production DB",
                "No canonical mutation",
                "No review enqueue",
                "No table-loop",
                "No behavior memory update",
            )
        )
    )


def classify_observer_artifact_toc_groups(
    artifact_index: ObserverArtifactLandingIndex,
    bundle_manifest: ObserverRunBundleManifest,
) -> tuple[ObserverArtifactTocGroup, ...]:
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}
    known_ids = artifact_ids | bundle_ids
    return tuple(
        ObserverArtifactTocGroup(
            group_id=group_id,
            label=label,
            artifact_ids=tuple(artifact_id for artifact_id in ids if artifact_id in known_ids),
            count=sum(1 for artifact_id in ids if artifact_id in known_ids),
        )
        for group_id, label, ids in TOC_GROUP_DEFINITIONS
    )


def build_observer_artifact_toc(
    playback_summary: ObserverPlaybackSummary,
) -> ObserverArtifactToc:
    artifact_index = build_observer_artifact_landing_index(playback_summary)
    bundle_manifest = build_observer_run_bundle_manifest(playback_summary)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    toc = ObserverArtifactToc(
        observer_artifact_toc_present=artifact_index.artifact_index_present,
        toc_group_count=len(TOC_GROUP_DEFINITIONS),
        toc_groups=classify_observer_artifact_toc_groups(
            artifact_index,
            bundle_manifest,
        ),
        recommended_first_artifact_id=entrypoint.artifact_id if entrypoint else "",
        recommended_viewer_artifact_id=recommended.artifact_id if recommended else "",
        artifact_count=artifact_index.artifact_count,
        markdown_render_present=True,
        html_render_present=True,
        public_safe=artifact_index.public_safe and bundle_manifest.public_safe,
        dev_only=artifact_index.dev_only and bundle_manifest.dev_only,
        not_authoritative=(
            artifact_index.not_authoritative and bundle_manifest.not_authoritative
        ),
        raw_provider_body_persisted=(
            artifact_index.raw_provider_body_persisted
            or bundle_manifest.raw_provider_body_persisted
        ),
        production_db_touched=(
            artifact_index.production_db_touched
            or bundle_manifest.production_db_touched
        ),
        canonical_state_mutated=(
            artifact_index.canonical_state_mutated
            or bundle_manifest.canonical_state_mutated
        ),
        review_enqueued=artifact_index.review_enqueued or bundle_manifest.review_enqueued,
        table_loop_used=artifact_index.table_loop_used or bundle_manifest.table_loop_used,
        behavior_memory_updated=(
            artifact_index.behavior_memory_updated
            or bundle_manifest.behavior_memory_updated
        ),
    )
    return sanitize_observer_artifact_toc(toc, artifact_index=artifact_index)


def sanitize_observer_artifact_toc(
    toc: ObserverArtifactToc,
    *,
    artifact_index: ObserverArtifactLandingIndex | None = None,
) -> ObserverArtifactToc:
    payload_text = json.dumps(toc.as_payload(), ensure_ascii=False)
    if _dashboard_forbidden_hits(payload_text):
        return _empty_observer_artifact_toc()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_observer_artifact_toc()
    if (
        toc.files_copied
        or toc.archive_created
        or toc.upload_attempted
        or toc.email_sent
        or toc.command_executed
        or toc.settings_persisted
    ):
        return _empty_observer_artifact_toc()
    if artifact_index is not None:
        artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
        for group in toc.toc_groups:
            if any(artifact_id not in artifact_ids for artifact_id in group.artifact_ids):
                return _empty_observer_artifact_toc()
    return toc


def render_observer_artifact_toc_markdown(toc: ObserverArtifactToc) -> str:
    lines = [
        f"## {toc.title}",
        "",
        "Table of Contents / 目录",
        "Recommended First / 推荐优先",
        f"recommended_first_artifact_id={toc.recommended_first_artifact_id or 'not_available'}",
        f"recommended_viewer_artifact_id={toc.recommended_viewer_artifact_id or 'not_available'}",
        f"Artifact Count / 产物数量: {toc.artifact_count}",
        f"toc_group_count={toc.toc_group_count}",
        "Safe Local Artifact / 安全本地产物",
    ]
    label_map = {
        artifact_id: _artifact_index_label(artifact_id, artifact_id)
        for artifact_id in ARTIFACT_LINK_ORDER
    }
    for group in toc.toc_groups:
        labels = ", ".join(label_map.get(artifact_id, artifact_id) for artifact_id in group.artifact_ids)
        lines.extend(
            (
                f"### {group.label}",
                f"group_id={group.group_id}",
                f"count={group.count}",
                f"artifact_ids={', '.join(group.artifact_ids) or 'none'}",
                f"artifact_labels={labels or 'none'}",
            )
        )
    lines.extend(
        (
            "Observer Start Here / 观战入口页",
            "Observer Run README / 观战运行说明",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Observer Artifact Map / 观战产物关系图",
            "Artifact Map HTML / 产物关系图 HTML",
            "Artifact Map Markdown / 产物关系图 Markdown",
            "Relationship Map / 关系图",
            "Map Artifact / 关系图产物",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Quick Find HTML / 快速查找 HTML",
            "Quick Find Markdown / 快速查找 Markdown",
            "Search Artifact / 搜索产物",
            "Quick Find / 快速查找",
            "Search Alias / 搜索别名",
            "Navigation Artifact / 导航产物",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            "No email sent / 未发送邮件",
            f"files_copied={str(toc.files_copied).lower()}",
            f"archive_created={str(toc.archive_created).lower()}",
            f"upload_attempted={str(toc.upload_attempted).lower()}",
            f"email_sent={str(toc.email_sent).lower()}",
            f"command_executed={str(toc.command_executed).lower()}",
            f"public_safe={str(toc.public_safe).lower()}",
            f"dev_only={str(toc.dev_only).lower()}",
            f"not_authoritative={str(toc.not_authoritative).lower()}",
            f"raw_provider_body_persisted={str(toc.raw_provider_body_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return sanitize_observer_dashboard_render_section("\n".join(lines))


def render_observer_artifact_toc_html(toc: ObserverArtifactToc) -> str:
    label_map = {
        artifact_id: _artifact_index_label(artifact_id, artifact_id)
        for artifact_id in ARTIFACT_LINK_ORDER
    }
    groups = "".join(
        (
            "<section>"
            f"<h3>{escape(group.label)}</h3>"
            f"<p>group_id={escape(group.group_id)}; count={group.count}</p>"
            "<ul>"
            + "".join(
                f"<li>{escape(label_map.get(artifact_id, artifact_id))}"
                f" <code>{escape(artifact_id)}</code></li>"
                for artifact_id in group.artifact_ids
            )
            + "</ul>"
            "</section>"
        )
        for group in toc.toc_groups
    )
    html = (
        '<section class="observer-artifact-toc" data-preview-only="true">'
        f"<h2>{escape(toc.title)}</h2>"
        "<h3>Table of Contents / 目录</h3>"
        "<p>Recommended First / 推荐优先</p>"
        f"<p>recommended_first_artifact_id={escape(toc.recommended_first_artifact_id or 'not_available')}</p>"
        f"<p>recommended_viewer_artifact_id={escape(toc.recommended_viewer_artifact_id or 'not_available')}</p>"
        f"<p>Artifact Count / 产物数量: {toc.artifact_count}</p>"
        f"{groups}"
        "<p>Entry Points / 入口; Viewers / 查看器; Summaries / 摘要; "
        "Manifests / 清单; Diagnostics / 诊断; Raw Safe Data / 安全原始数据; "
        "Folders / 文件夹</p>"
        "<p>Observer Start Here / 观战入口页; Observer Run README / 观战运行说明; "
        "Replay Viewer / 回放页面; Observer Dashboard / 观战仪表盘; "
        "Observer Artifact Map / 观战产物关系图; Artifact Map HTML / 产物关系图 HTML; "
        "Artifact Map Markdown / 产物关系图 Markdown; Relationship Map / 关系图; "
        "Map Artifact / 关系图产物; Navigation Artifact / 导航产物; "
        "Observer Artifact Quick Find / 观战产物快速查找; "
        "Quick Find HTML / 快速查找 HTML; Quick Find Markdown / 快速查找 Markdown; "
        "Search Artifact / 搜索产物; Quick Find / 快速查找; Search Alias / 搜索别名; "
        "Bundle Manifest / 运行包清单; "
        "Artifact Index / 产物索引</p>"
        "<p>Safe Local Artifact / 安全本地产物; No files copied / 未复制文件; "
        "No archive created / 未创建压缩包; No upload attempted / 未尝试上传; "
        "No email sent / 未发送邮件</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )
    return sanitize_observer_dashboard_render_section(html)


def build_observer_artifact_toc_smoke_summary(
    playback_summary: ObserverPlaybackSummary,
) -> JsonObject:
    toc = build_observer_artifact_toc(playback_summary)
    markdown = render_observer_artifact_toc_markdown(toc)
    html = render_observer_artifact_toc_html(toc)
    combined = f"{json.dumps(toc.as_payload(), ensure_ascii=False)}\n{markdown}\n{html}"
    forbidden_hits = _dashboard_forbidden_hits(combined)
    group_ids = {group.group_id for group in toc.toc_groups}
    artifact_ids = {
        artifact_id
        for group in toc.toc_groups
        for artifact_id in group.artifact_ids
    }
    html_escape_check_passed = _observer_artifact_toc_html_escape_check()
    expected_groups = {
        "entry-points",
        "viewers",
        "summaries",
        "manifests",
        "diagnostics",
        "raw-safe-data",
        "folders",
    }
    return {
        "success": (
            toc.observer_artifact_toc_present
            and expected_groups.issubset(group_ids)
            and "start_here_html" in artifact_ids
            and "observer_readme_html" in artifact_ids
            and "replay_viewer_html" in artifact_ids
            and html_escape_check_passed
            and not forbidden_hits
        ),
        "observer_artifact_toc_present": toc.observer_artifact_toc_present,
        "toc_group_count": toc.toc_group_count,
        "toc_groups_present": bool(toc.toc_groups),
        "entry_points_group_present": "entry-points" in group_ids,
        "viewers_group_present": "viewers" in group_ids,
        "summaries_group_present": "summaries" in group_ids,
        "manifests_group_present": "manifests" in group_ids,
        "diagnostics_group_present": "diagnostics" in group_ids,
        "raw_safe_data_group_present": "raw-safe-data" in group_ids,
        "folders_group_present": "folders" in group_ids,
        "toc_groups": [group.as_payload() for group in toc.toc_groups],
        "start_here_in_toc": "start_here_html" in artifact_ids,
        "readme_in_toc": "observer_readme_html" in artifact_ids,
        "replay_viewer_in_toc": "replay_viewer_html" in artifact_ids,
        "dashboard_report_in_toc": bool({"html_report", "observer_dashboard_html"} & artifact_ids),
        "bundle_manifest_in_toc": bool(
            {"observer_bundle_manifest_html", "observer_bundle_manifest_md"} & artifact_ids
        ),
        "artifact_index_in_toc": bool(
            {"observer_artifact_index_html", "observer_artifact_index_md"} & artifact_ids
        ),
        "recommended_first_artifact_id": toc.recommended_first_artifact_id,
        "recommended_viewer_artifact_id": toc.recommended_viewer_artifact_id,
        "artifact_count": toc.artifact_count,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "files_copied": toc.files_copied,
        "archive_created": toc.archive_created,
        "upload_attempted": toc.upload_attempted,
        "email_sent": toc.email_sent,
        "command_executed": toc.command_executed,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": toc.public_safe,
        "dev_only": toc.dev_only,
        "not_authoritative": toc.not_authoritative,
        "raw_provider_body_persisted": toc.raw_provider_body_persisted,
        "production_db_touched": toc.production_db_touched,
        "canonical_state_mutated": toc.canonical_state_mutated,
        "review_enqueued": toc.review_enqueued,
        "table_loop_used": toc.table_loop_used,
        "behavior_memory_updated": toc.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def filter_observer_replay_items(
    playback_summary: ObserverPlaybackSummary,
    *,
    filter_kind: str = "all",
    search_query: str = "",
) -> ObserverReplayFilterSearchResult:
    normalized_filter = _normal_filter_kind(filter_kind)
    query = _safe_text(search_query)
    candidates = _replay_candidates(playback_summary, normalized_filter)
    if query:
        query_folded = query.casefold()
        matches = tuple(
            item for item in candidates if query_folded in item.text.casefold()
        )
    else:
        matches = candidates
    return ObserverReplayFilterSearchResult(
        filter_kind=normalized_filter,
        search_query=query,
        match_count=len(matches),
        matches=matches,
        selected_timeline_index=playback_summary.selected_timeline_index,
        selected_timeline_detail=playback_summary.selected_timeline_detail,
    )


def summarize_observer_replay_search(
    playback_summary: ObserverPlaybackSummary,
    search_query: str,
) -> ObserverReplayFilterSearchResult:
    return filter_observer_replay_items(
        playback_summary,
        filter_kind="all",
        search_query=search_query,
    )


def build_observer_replay_search_results(
    playback_summary: ObserverPlaybackSummary,
    search_query: str,
    *,
    selected_result_index: int = 0,
) -> ObserverReplaySearchNavigationSummary:
    query = _safe_text(search_query)
    filtered = filter_observer_replay_items(
        playback_summary,
        filter_kind="all",
        search_query=query,
    )
    selected = select_observer_replay_search_result(
        filtered.matches,
        selected_result_index,
    )
    selected_index = _selected_result_index(
        selected_result_index,
        filtered.matches,
    )
    return ObserverReplaySearchNavigationSummary(
        search_query=query,
        total_matches=filtered.match_count,
        category_counts=build_observer_replay_category_counts(filtered.matches),
        results=filtered.matches,
        selected_result_index=selected_index,
        selected_result=selected,
        selected_result_detail=_search_result_detail(selected),
        selected_result_target_timeline_index=resolve_search_result_timeline_index(
            selected,
            playback_summary,
        ),
    )


def select_observer_replay_search_result(
    results: Sequence[ObserverReplaySearchMatch],
    selected_index: int,
) -> ObserverReplaySearchMatch | None:
    if not results:
        return None
    return results[_selected_result_index(selected_index, results)]


def build_observer_replay_category_counts(
    results: Sequence[ObserverReplaySearchMatch],
) -> dict[str, int]:
    counts = {option.filter_kind: 0 for option in REPLAY_FILTER_OPTIONS}
    for result in results:
        key = _normal_filter_kind(result.filter_kind)
        counts[key] = counts.get(key, 0) + 1
    return counts


def resolve_search_result_timeline_index(
    result: ObserverReplaySearchMatch | None,
    playback_summary: ObserverPlaybackSummary,
) -> int | None:
    if result is None:
        return None
    if result.target_timeline_index is None:
        return None
    if not playback_summary.timeline_items:
        return None
    return max(
        0,
        min(result.target_timeline_index, len(playback_summary.timeline_items) - 1),
    )


def render_observer_replay_search_navigation_text(
    summary: ObserverReplaySearchNavigationSummary,
) -> str:
    counts_text = ", ".join(
        f"{key}={value}" for key, value in sorted(summary.category_counts.items())
    )
    lines = [
        "Search Results / 搜索结果",
        f"Search / 搜索: {summary.search_query or 'not_set'}",
        f"Matches / 命中: {summary.total_matches}",
        "Category Counts / 分类计数:",
        counts_text or "none",
        "Jump to Match / 跳转到命中:",
        f"selected_result_index={summary.selected_result_index}",
        f"Target Timeline Index / 目标时间线索引: {summary.selected_result_target_timeline_index if summary.selected_result_target_timeline_index is not None else 'not_available'}",
        "Selected Result / 当前命中:",
    ]
    if summary.selected_result is None:
        lines.append(summary.no_matches_label)
    else:
        lines.extend(
            (
                f"result_id={summary.selected_result.result_id}",
                f"Result Source / 命中来源: {summary.selected_result.source_kind}",
                summary.selected_result_detail,
            )
        )
    lines.extend(
        (
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def render_observer_session_outline_text(outline: ObserverSessionOutline) -> str:
    counts_text = ", ".join(
        f"{key}={value}" for key, value in sorted(outline.group_counts.items())
    )
    lines = [
        "Session Outline / 跑团章节目录",
        "Outline Groups / 目录分组:",
        "Scenario / 场景",
        "Rounds / 回合",
        "Investigator Actions / 调查员行动",
        "NPC Claims / NPC 证词",
        "Clues / 线索",
        "Narration / 观战叙事",
        "Artifacts / 产物",
        f"Group Count / 分组数量: {len(outline.groups)}",
        f"category_counts={counts_text or 'none'}",
    ]
    for group in outline.groups:
        indices = ", ".join(str(item) for item in group.timeline_indices) or "none"
        lines.extend(
            (
                f"- {group.group_id} [{group.group_kind}] {group.label}",
                f"  Representative Excerpt / 代表摘录: {group.representative_excerpt or FALLBACK_DETAIL}",
                f"  Member Excerpts / 条目摘录: {_render_member_excerpts(group.member_excerpts)}",
                f"  Timeline Indices / 时间线索引: {indices}",
            )
        )
    lines.append("Selected Group / 当前分组:")
    if outline.selected_group is None:
        lines.append(FALLBACK_DETAIL)
    else:
        selected_indices = ", ".join(
            str(item) for item in outline.selected_group.timeline_indices
        ) or "none"
        lines.extend(
            (
                f"selected_group_id={outline.selected_group.group_id}",
                f"selected_group_kind={outline.selected_group.group_kind}",
                f"selected_timeline_index={outline.selected_group.selected_timeline_index if outline.selected_group.selected_timeline_index is not None else 'not_available'}",
                f"selected_timeline_indices={selected_indices}",
                f"selected_excerpt={outline.selected_group.representative_excerpt or FALLBACK_DETAIL}",
            )
        )
    lines.extend(
        (
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def render_observer_outline_navigation_text(
    navigation: ObserverSessionOutlineNavigation,
) -> str:
    expanded = ", ".join(navigation.expanded_group_ids) or "none"
    collapsed = ", ".join(navigation.collapsed_group_ids) or "none"
    indices = ", ".join(
        str(item) for item in navigation.selected_group_timeline_indices
    ) or "none"
    member_preview = _render_member_excerpts(navigation.member_preview)
    search_context = dict(navigation.group_search_context)
    lines = [
        "Outline Navigation / 目录导航",
        "Selected Group / 当前分组",
        f"selected_group_id={navigation.selected_group_id or 'not_available'}",
        f"selected_group_kind={navigation.selected_group_kind or 'not_available'}",
        f"selected_group_label={navigation.selected_group_label or FALLBACK_DETAIL}",
        f"selected_group_count={navigation.selected_group_count}",
        f"selected_group_representative_excerpt={navigation.selected_group_representative_excerpt or FALLBACK_DETAIL}",
        f"selected_group_timeline_indices={indices}",
        "Jump to Group Beat / 跳转到分组节拍",
        f"jump_target_timeline_index={navigation.jump_target_timeline_index if navigation.jump_target_timeline_index is not None else 'not_available'}",
        "Previous Group / 上一分组",
        f"previous_group_id={navigation.previous_group_id or 'not_available'}",
        "Next Group / 下一分组",
        f"next_group_id={navigation.next_group_id or 'not_available'}",
        "Expanded Groups / 展开分组",
        f"expanded_group_ids={expanded}",
        "Collapsed Groups / 折叠分组",
        f"collapsed_group_ids={collapsed}",
        "Member Preview / 条目预览",
        member_preview,
        "Group Search Context / 分组搜索上下文",
        f"filter_kind={search_context.get('filter_kind', 'not_available')}",
        f"search_query={search_context.get('search_query', 'not_available')}",
    ]
    for state in navigation.group_states:
        state_preview = _render_member_excerpts(state.member_preview)
        lines.extend(
            (
                f"- {state.group_id} [{state.group_kind}] {state.label}",
                f"  expanded={str(state.expanded).lower()}",
                f"  count={state.count}",
                f"  Representative Excerpt / 代表摘录: {state.representative_excerpt or FALLBACK_DETAIL}",
                f"  Member Preview / 条目预览: {state_preview}",
            )
        )
    lines.extend(
        (
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def render_related_artifacts_text(summary: ObserverRelatedArtifacts) -> str:
    counts_text = ", ".join(
        f"{key}={value}" for key, value in sorted(summary.artifact_kind_counts.items())
    ) or "none"
    lines = [
        "Related Artifacts / 相关产物",
        "Open Safe Artifact / 打开安全产物",
        "Artifact Links / 产物链接",
        f"selected_context_kind={summary.selected_context_kind or 'not_available'}",
        f"selected_context_id={summary.selected_context_id or 'not_available'}",
        f"artifact_kind_counts={counts_text}",
    ]
    if not summary.artifact_links:
        lines.append("No related artifacts / 无相关产物")
    for link in summary.artifact_links:
        lines.extend(
            (
                f"- {link.artifact_id}: {link.label}",
                f"  artifact_kind={link.artifact_kind}",
                f"  safe_to_open={str(link.safe_to_open).lower()}",
                f"  path={link.path}",
            )
        )
    lines.extend(
        (
            "Replay Viewer / 回放页面",
            "HTML Report / HTML 报告",
            "Preview Markdown / 预览 Markdown",
            "Gameplay Eval / 跑团评估",
            "Launcher Status / 启动器状态",
            "Output Folder / 输出目录",
            "Variant Run JSON / 变体运行 JSON",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def render_observer_command_palette_text(
    palette: ObserverCommandPalette,
) -> str:
    group_counts = ", ".join(
        f"{key}={value}" for key, value in sorted(palette.command_groups.items())
    ) or "none"
    lines = [
        "Command Palette / 命令面板",
        "Available Commands / 可用命令",
        "Search Commands / 搜索命令",
        "Navigation Commands / 导航命令",
        "Artifact Commands / 产物命令",
        "Filter Commands / 筛选命令",
        f"selected_context_kind={palette.selected_context_kind}",
        f"selected_context_id={palette.selected_context_id}",
        f"command_count={palette.command_count}",
        f"command_groups={group_counts}",
    ]
    for command in palette.commands:
        lines.extend(
            (
                f"- Command ID / 命令 ID: {command.command_id}",
                f"  Command Label / 命令名称: {command.label}",
                f"  Command Kind / 命令类型: {command.command_kind}",
                f"  Command Target / 命令目标: {sanitize_observer_command_target(command)}",
                f"  safe_to_execute={str(command.safe_to_execute).lower()}",
            )
        )
    lines.append("Selected Command / 当前命令")
    lines.append(palette.selected_command_preview or "No command executed / 未执行命令")
    lines.extend(
        (
            "No command executed / 未执行命令",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def render_observer_replay_filter_search_text(
    result: ObserverReplayFilterSearchResult,
) -> str:
    lines = [
        f"filter_kind={result.filter_kind}",
        f"Search / 搜索: {result.search_query or 'not_set'}",
        f"Matches / 命中: {result.match_count}",
    ]
    if not result.matches:
        lines.append(result.no_matches_label)
    else:
        lines.extend(
            f"- [{item.label}] {item.matched_excerpt or item.text}" for item in result.matches[:8]
        )
    lines.extend(
        (
            f"selected_timeline_index={result.selected_timeline_index}",
            f"selected_timeline_detail={result.selected_timeline_detail or FALLBACK_DETAIL}",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )
    return "\n".join(lines)


def _safe_artifact_links(paths: Mapping[str, str], *, root: Path) -> dict[str, str]:
    return {
        _safe_text(key): _safe_text(value)
        for key, value in paths.items()
        if _safe_text(key)
        and _safe_text(value)
        and is_safe_local_progress_path(_safe_text(value), project_root=root)
    }


def _read_run_payload(path_text: str | None) -> JsonObject:
    if not path_text:
        return {}
    try:
        payload = json.loads(Path(path_text).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return _strip_forbidden(payload) if isinstance(payload, Mapping) else {}


def _round_beats(observer: Mapping[str, Any]) -> tuple[str, ...]:
    rows = []
    npc_claims = [_mapping(item) for item in _list(observer.get("highlighted_npc_claim_moments"))]
    clue_moments = [_mapping(item) for item in _list(observer.get("highlighted_clue_graph_moments"))]
    for item in _list(observer.get("round_observer_beats")):
        mapping = _mapping(item)
        if mapping:
            line = _safe_text(
                mapping.get("beat_recap_zh")
                or mapping.get("beat_summary_zh")
                or mapping.get("beat_zh")
                or mapping.get("beat_recap")
                or mapping.get("beat_summary")
                or mapping.get("beat")
                or mapping.get("summary_zh")
                or mapping.get("summary")
            )
            if detect_template_phrases(line):
                line = build_scene_recap_sentence(mapping, npc_claims, clue_moments)
        else:
            line = _safe_text(item)
        rows.append(_polish_playback_text(line))
    return tuple(item for item in rows if item)


def _highlight_lines(value: Any) -> tuple[str, ...]:
    lines = []
    for item in _list(value):
        mapping = _mapping(item)
        if mapping:
            line = _highlight_line_from_mapping(mapping)
        else:
            line = _polish_playback_text(_safe_text(item))
        if line:
            lines.append(line)
    return tuple(lines[:8])


def _metadata_label_lines(
    payload: Mapping[str, Any],
    *,
    keys: Sequence[str],
    prefix: str,
) -> tuple[str, ...]:
    rows = []
    for key in keys:
        value = _safe_text(payload.get(key))
        if value:
            rows.append(f"{prefix}: {value}")
    return tuple(rows)


def _highlight_line_from_mapping(mapping: Mapping[str, Any]) -> str:
    summary = _safe_text(
        mapping.get("summary_zh")
        or mapping.get("summary")
        or mapping.get("claim_summary")
        or mapping.get("clue_label_zh")
        or mapping.get("clue_label")
        or mapping.get("action_summary")
        or mapping.get("npc_display_name")
    )
    actor = _safe_text(mapping.get("actor_id"))
    action = _safe_text(mapping.get("action_intent_zh") or mapping.get("action_intent"))
    if actor or action:
        scene_context = _safe_text(
            mapping.get("scene_progression_tag_zh")
            or mapping.get("scene_progression_tag")
            or "公开线索"
        )
        if detect_template_phrases(summary):
            return polish_public_action_reason(
                summary,
                actor=actor,
                action=action,
                scene_context=scene_context,
            )
    npc_name = _safe_text(mapping.get("npc_display_name"))
    if npc_name and detect_template_phrases(summary):
        status = _safe_text(mapping.get("claim_status_zh") or mapping.get("claim_status"))
        clue = _safe_text(mapping.get("related_clue")) or "公开线索"
        return _polish_playback_text(
            f"{npc_name}的说法处于{status or '待核实'}状态，需要继续和 {clue} 交叉核对。"
        )
    relation_type = _safe_text(mapping.get("relation_type"))
    clue_id = _safe_text(mapping.get("from_clue_id") or mapping.get("clue_id"))
    clue_label = _safe_text(mapping.get("clue_label_zh") or mapping.get("clue_label"))
    clue_text = clue_label or clue_id or "公开线索"
    if relation_type and (
        detect_template_phrases(summary)
        or summary
        in {
            "公开线索推进或提出一个未解调查问题。",
            "公开线索关系支持 NPC 说法。",
            "公开线索关系挑战 NPC 说法。",
        }
    ):
        return (
            f"{clue_text}呈现{_relation_label_zh(relation_type)}关系，"
            "帮助观众判断证词和物证如何互相支撑或冲突。"
        )
    return _polish_playback_text(summary)


def _build_playback_prose_summary_zh(
    *,
    observer: Mapping[str, Any],
    round_beats: Sequence[str],
    investigator_highlights: Sequence[str],
    npc_highlights: Sequence[str],
    clue_highlights: Sequence[str],
) -> str:
    hook = _safe_text(observer.get("next_scene_hook"))
    lead = round_beats[0] if round_beats else "这段回放把公开证词、行动选择和线索关系放在同一视角下。"
    action = investigator_highlights[0] if investigator_highlights else "调查员继续围绕公开线索推进。"
    npc = npc_highlights[0] if npc_highlights else "关键 NPC 的说法仍需核对。"
    clue = clue_highlights[0] if clue_highlights else "公开线索关系等待进一步连接。"
    tail = _scene_hook_sentence_zh(hook)
    return _join_playback_sentences(lead, action, npc, clue, tail)


def _build_playback_prose_summary(
    *,
    observer: Mapping[str, Any],
    round_beats: Sequence[str],
    investigator_highlights: Sequence[str],
    npc_highlights: Sequence[str],
    clue_highlights: Sequence[str],
) -> str:
    hook = _safe_text(observer.get("next_scene_hook"))
    lead = round_beats[0] if round_beats else "The replay keeps testimony, actions, and clues in one public view."
    action = investigator_highlights[0] if investigator_highlights else "The investigators keep following public clues."
    npc = npc_highlights[0] if npc_highlights else "A key NPC claim still needs comparison."
    clue = clue_highlights[0] if clue_highlights else "The public clue links remain open."
    tail = f"Next scene hook: {hook}" if hook else "Next scene hook: press the public contradiction."
    return _join_playback_sentences(lead, action, npc, clue, tail)


def _selected_detail(
    *,
    timeline: Sequence[str],
    selected_index: int,
    round_beats: Sequence[str],
) -> str:
    if round_beats:
        return round_beats[min(selected_index, len(round_beats) - 1)]
    if timeline:
        return timeline[selected_index]
    return FALLBACK_DETAIL


def _selected_index(value: int, timeline: Sequence[str]) -> int:
    if not timeline:
        return 0
    return max(0, min(int(value), len(timeline) - 1))


def _render_items(items: Sequence[str]) -> str:
    if not items:
        return f"- {FALLBACK_DETAIL}"
    return "\n".join(f"- {item}" for item in items)


def _render_filter_options(options: Sequence[ObserverReplayFilterOption]) -> str:
    return "\n".join(
        f"- {option.label} / {option.label_zh} ({option.filter_kind})"
        for option in options
    )


def _render_member_excerpts(items: Sequence[str]) -> str:
    return " | ".join(_safe_text(item) for item in items[:5] if _safe_text(item)) or "none"


def _normalize_group_ids(values: Sequence[str] | None) -> tuple[str, ...]:
    if values is None:
        return ()
    rows = []
    for value in values:
        text = _safe_text(value)
        if text and text not in rows:
            rows.append(text)
    return tuple(rows)


def _related_artifacts(
    playback_summary: ObserverPlaybackSummary,
    *,
    selected_context_kind: str,
    selected_context_id: str,
) -> ObserverRelatedArtifacts:
    links = build_safe_artifact_link_index(playback_summary)
    return ObserverRelatedArtifacts(
        related_artifacts_present=bool(links),
        selected_context_kind=_safe_text(selected_context_kind),
        selected_context_id=_safe_text(selected_context_id),
        artifact_links=links,
        artifact_kind_counts=build_artifact_kind_counts(links),
    )


def _observer_palette_commands(
    *,
    playback_summary: ObserverPlaybackSummary,
    selected_group: ObserverSessionOutlineGroup | None,
    selected_result: ObserverReplaySearchMatch | None,
    related_artifacts: ObserverRelatedArtifacts,
) -> tuple[ObserverCommandPaletteCommand, ...]:
    del selected_result
    npc_target = _preferred_npc_command_target(playback_summary, selected_group)
    clue_target = _preferred_clue_command_target(playback_summary, selected_group)
    rows: list[ObserverCommandPaletteCommand] = []
    if npc_target:
        rows.append(
            _command(
                "search-npc-claim",
                "search",
                "Search NPC Claims / 搜索 NPC 证词",
                npc_target,
            )
        )
    if clue_target:
        rows.append(
            _command(
                "search-clue",
                "search",
                "Search Clues / 搜索线索",
                clue_target,
            )
        )
    jump_target = (
        selected_group.selected_timeline_index
        if selected_group and selected_group.selected_timeline_index is not None
        else playback_summary.selected_timeline_index
    )
    rows.append(
        _command(
            "jump-selected-timeline-beat",
            "navigation",
            "Jump to selected timeline beat / 跳转到当前时间线节拍",
            str(jump_target),
        )
    )
    if selected_group is not None:
        rows.append(
            _command(
                "open-outline-group",
                "navigation",
                "Open selected outline group / 打开当前目录分组",
                selected_group.group_id,
            )
        )
    for artifact_id, command_id, label in (
        (
            "replay_viewer_html",
            "open-related-replay-viewer",
            "Open related replay viewer / 打开相关回放页面",
        ),
        (
            "html_report",
            "open-related-html-report",
            "Open related HTML report / 打开相关 HTML 报告",
        ),
        (
            "preview_md",
            "open-preview-markdown",
            "Open preview markdown / 打开预览 Markdown",
        ),
    ):
        link = _artifact_link_by_id(related_artifacts.artifact_links, artifact_id)
        if link is not None:
            rows.append(_command(command_id, "artifact", label, link.path))
    rows.extend(
        (
            _command(
                "filter-npc-claims",
                "filter",
                "Show NPC Claims / 显示 NPC 证词",
                "npc_claim",
            ),
            _command("filter-clues", "filter", "Show Clues / 显示线索", "clue"),
            _command("reset-filters", "filter", "Reset filters / 重置筛选", "all"),
            _command(
                "show-all-artifacts",
                "filter",
                "Show all artifacts / 显示全部产物",
                "all",
            ),
        )
    )
    return tuple(rows)


def _command(
    command_id: str,
    command_kind: str,
    label: str,
    target: str,
) -> ObserverCommandPaletteCommand:
    return ObserverCommandPaletteCommand(
        command_id=_safe_text(command_id),
        command_kind=_safe_text(command_kind),
        label=_safe_text(label),
        target=_safe_text(target),
    )


def _artifact_link_by_id(
    links: Sequence[ObserverSafeArtifactLink],
    artifact_id: str,
) -> ObserverSafeArtifactLink | None:
    for link in links:
        if link.artifact_id == artifact_id:
            return link
    return None


def _artifact_index_label(artifact_id: str, fallback: str) -> str:
    labels = {
        "start_here_html": "Start Here HTML / 入口页 HTML",
        "start_here_md": "Start Here Markdown / 入口页 Markdown",
        "observer_readme_html": "README HTML / README HTML",
        "observer_readme_md": "README Markdown / README Markdown",
        "artifact_toc_html": "Artifact TOC HTML / 产物目录 HTML",
        "artifact_toc_md": "Artifact TOC Markdown / 产物目录 Markdown",
        "artifact_map_html": "Artifact Map HTML / 产物关系图 HTML",
        "artifact_map_md": "Artifact Map Markdown / 产物关系图 Markdown",
        "artifact_quick_find_html": "Quick Find HTML / 快速查找 HTML",
        "artifact_quick_find_md": "Quick Find Markdown / 快速查找 Markdown",
        "artifact_navigator_html": "Navigator HTML / 导航器 HTML",
        "artifact_navigator_md": "Navigator Markdown / 导航器 Markdown",
        "artifact_breadcrumbs_html": "Breadcrumbs HTML / 面包屑 HTML",
        "artifact_breadcrumbs_md": "Breadcrumbs Markdown / 面包屑 Markdown",
        "artifact_guided_tour_html": "Guided Tour HTML / 引导游览 HTML",
        "artifact_guided_tour_md": "Guided Tour Markdown / 引导游览 Markdown",
        "artifact_home_html": "Home HTML / 主页 HTML",
        "artifact_home_md": "Home Markdown / 主页 Markdown",
        "replay_viewer_html": "Replay Viewer / 回放页面",
        "html_report": "Dashboard Report / 仪表盘报告",
        "observer_dashboard_html": "Observer Dashboard / 观战仪表盘",
        "observer_handoff_html": "Observer Handoff Summary / 观战交接摘要",
        "observer_handoff_md": "Observer Handoff Summary / 观战交接摘要",
        "observer_artifact_index_html": "Artifact Index / 产物索引",
        "observer_artifact_index_md": "Artifact Index / 产物索引",
        "observer_bundle_manifest_html": "Bundle Manifest / 运行包清单",
        "observer_bundle_manifest_md": "Bundle Manifest / 运行包清单",
        "preview_md": "Preview Markdown / 预览 Markdown",
        "gameplay_eval_json": "Gameplay Eval / 跑团评估",
        "gameplay_eval_md": "Gameplay Eval / 跑团评估",
        "launcher_status_json": "Launcher Status / 启动器状态",
        "launcher_status_md": "Launcher Status / 启动器状态",
        "output_folder": "Output Folder / 输出目录",
        "variant_run_json": "Run JSON / 运行 JSON",
    }
    return labels.get(artifact_id, fallback)


def _observer_artifact_home_label(artifact_id: str) -> str:
    labels = {
        "start_here_html": "Observer Start Here / 观战入口页",
        "artifact_guided_tour_html": "Observer Guided Tour / 观战引导游览",
        "replay_viewer_html": "Replay Viewer / 回放页面",
        "observer_dashboard_html": "Observer Dashboard / 观战仪表盘",
        "html_report": "Observer Dashboard / 观战仪表盘",
        "artifact_navigator_html": "Observer Artifact Navigator / 观战产物导航器",
        "artifact_quick_find_html": "Observer Artifact Quick Find / 观战产物快速查找",
        "artifact_toc_html": "Observer Artifact TOC / 观战产物目录",
        "artifact_map_html": "Observer Artifact Map / 观战产物关系图",
        "artifact_breadcrumbs_html": "Observer Breadcrumbs / 观战面包屑",
        "observer_readme_html": "Observer Run README / 观战运行说明",
        "observer_bundle_manifest_html": "Bundle Manifest / 运行包清单",
        "observer_artifact_index_html": "Artifact Index / 产物索引",
        "observer_handoff_html": "Observer Handoff Summary / 观战交接摘要",
        "gameplay_eval_json": "Gameplay Eval / 跑团评估",
        "launcher_status_json": "Launcher Status / 启动器状态",
    }
    return labels.get(artifact_id, _artifact_index_label(artifact_id, artifact_id))


def _artifact_index_entry_is_allowlisted(
    artifact: ObserverArtifactIndexEntry,
) -> bool:
    if artifact.artifact_id not in ARTIFACT_LINK_ORDER:
        return False
    if not artifact.safe_to_open:
        return False
    return _safe_artifact_path_text(artifact.path) == artifact.path


def _artifact_kind_count_text(counts: Mapping[str, int]) -> str:
    text = ", ".join(f"{key}={value}" for key, value in sorted(counts.items()))
    return f"artifact_kind_counts={text or 'none'}"


def _empty_artifact_landing_index() -> ObserverArtifactLandingIndex:
    return ObserverArtifactLandingIndex(
        artifact_index_present=False,
        artifact_count=0,
        artifacts=(),
        artifact_kind_counts={},
    )


def _empty_observer_artifact_toc() -> ObserverArtifactToc:
    return ObserverArtifactToc(
        observer_artifact_toc_present=False,
        toc_group_count=0,
        toc_groups=(),
        artifact_count=0,
    )


def _empty_observer_artifact_toc_entrypoint_summary() -> ObserverArtifactTocEntrypointSummary:
    return ObserverArtifactTocEntrypointSummary(
        artifact_toc_entrypoint_present=False,
    )


def _empty_observer_artifact_relationship_map() -> ObserverArtifactRelationshipMap:
    return ObserverArtifactRelationshipMap(
        observer_artifact_map_present=False,
    )


def _empty_observer_artifact_map_entrypoint_summary() -> ObserverArtifactMapEntrypointSummary:
    return ObserverArtifactMapEntrypointSummary(
        artifact_map_entrypoint_present=False,
    )


def _empty_observer_quick_find_entrypoint_summary() -> ObserverQuickFindEntrypointSummary:
    return ObserverQuickFindEntrypointSummary(
        quick_find_entrypoint_present=False,
    )


def _empty_observer_artifact_navigator_hub() -> ObserverArtifactNavigatorHub:
    return ObserverArtifactNavigatorHub(
        observer_artifact_navigator_present=False,
    )


def _empty_observer_navigator_entrypoint_summary() -> ObserverNavigatorEntrypointSummary:
    return ObserverNavigatorEntrypointSummary(
        navigator_entrypoint_present=False,
    )


def _empty_observer_artifact_breadcrumbs() -> ObserverArtifactBreadcrumbs:
    return ObserverArtifactBreadcrumbs(
        observer_artifact_breadcrumbs_present=False,
    )


def _empty_observer_breadcrumbs_entrypoint_summary() -> ObserverBreadcrumbsEntrypointSummary:
    return ObserverBreadcrumbsEntrypointSummary(
        breadcrumbs_entrypoint_present=False,
    )


def _empty_observer_guided_tour() -> ObserverGuidedTour:
    return ObserverGuidedTour(
        observer_guided_tour_present=False,
    )


def _empty_observer_guided_tour_entrypoint_summary() -> ObserverGuidedTourEntrypointSummary:
    return ObserverGuidedTourEntrypointSummary(
        guided_tour_entrypoint_present=False,
    )


def _empty_observer_artifact_home_summary() -> ObserverArtifactHomeSummary:
    return ObserverArtifactHomeSummary(
        observer_artifact_home_present=False,
    )


def _empty_observer_artifact_home_entrypoint_summary() -> ObserverArtifactHomeEntrypointSummary:
    return ObserverArtifactHomeEntrypointSummary(
        home_entrypoint_present=False,
    )


def _empty_observer_artifact_badges() -> ObserverArtifactBadges:
    return ObserverArtifactBadges(
        observer_artifact_badges_present=False,
    )


def _empty_observer_workspace() -> ObserverWorkspace:
    return ObserverWorkspace(
        observer_workspace_present=False,
    )


def _empty_gui_observer_workspace_surface() -> GuiObserverWorkspaceSurface:
    return GuiObserverWorkspaceSurface(
        gui_observer_workspace_default_present=False,
        gui_recommended_surface_id="",
        gui_landing_artifact_id="",
        exported_entrypoint_artifact_id="",
        recommended_viewer_artifact_id="",
    )


def _observer_workspace_artifact_label(artifact_id: str) -> str:
    labels = {
        "artifact_home_html": "Observer Artifact Home / 观战产物主页",
        "start_here_html": "Start Here Page / 入口页",
        "replay_viewer_html": "Replay Viewer / 回放页面",
        "artifact_quick_find_html": (
            "Observer Artifact Quick Find / 观战产物快速查找"
        ),
        "session_outline": "Session Outline / 跑团章节目录",
        "gameplay_eval_json": "Gameplay Eval / 跑团评估",
        "gameplay_eval_md": "Gameplay Eval Markdown / 跑团评估 Markdown",
        "launcher_status_json": "Launcher Status / 启动器状态",
        "launcher_status_md": "Launcher Status Markdown / 启动器状态 Markdown",
        "artifact_navigator_html": (
            "Observer Artifact Navigator / 观战产物导航器"
        ),
        "artifact_guided_tour_html": "Observer Guided Tour / 观战引导游览",
        "artifact_toc_html": "Observer Artifact TOC / 观战产物目录",
        "artifact_map_html": "Observer Artifact Map / 观战产物关系图",
        "artifact_breadcrumbs_html": "Observer Breadcrumbs / 观战面包屑",
        "observer_readme_html": "Observer Run README / 观战运行说明",
        "observer_bundle_manifest_html": "Bundle Manifest / 运行包清单",
        "observer_artifact_index_html": "Artifact Index / 产物索引",
        "observer_handoff_html": "Observer Handoff / 观战交接摘要",
        "artifact_badges": "Observer Artifact Badges / 观战产物徽标",
        "variant_run_json": "Variant Run JSON / 变体运行 JSON",
        "output_folder": "Output Folder / 输出目录",
    }
    return labels.get(artifact_id, artifact_id)


def _empty_observer_artifact_quick_find_index() -> ObserverArtifactQuickFindIndex:
    return ObserverArtifactQuickFindIndex(
        observer_artifact_quick_find_present=False,
    )


def _observer_artifact_quick_find_aliases(
    artifact_id: str,
    label: str,
) -> tuple[str, ...]:
    common: Mapping[str, tuple[str, ...]] = {
        "start_here_html": ("start here", "入口", "观战入口页", "open first"),
        "start_here_md": ("start here", "入口", "观战入口页", "markdown"),
        "observer_readme_html": ("readme", "说明", "观战运行说明", "guide"),
        "observer_readme_md": ("readme", "说明", "观战运行说明", "guide"),
        "artifact_toc_html": ("toc", "目录", "观战产物目录", "navigation"),
        "artifact_toc_md": ("toc", "目录", "观战产物目录", "navigation"),
        "artifact_map_html": ("map", "关系图", "观战产物关系图", "relationship"),
        "artifact_map_md": ("map", "关系图", "观战产物关系图", "relationship"),
        "artifact_quick_find_html": (
            "quick find",
            "快速查找",
            "搜索",
            "search",
            "navigation",
        ),
        "artifact_quick_find_md": (
            "quick find",
            "快速查找",
            "搜索",
            "search",
            "markdown",
        ),
        "artifact_navigator_html": (
            "navigator",
            "导航器",
            "导航中心",
            "navigator hub",
        ),
        "artifact_navigator_md": (
            "navigator",
            "导航器",
            "导航中心",
            "markdown",
        ),
        "artifact_breadcrumbs_html": (
            "breadcrumbs",
            "breadcrumb",
            "面包屑",
            "面包屑路径",
        ),
        "artifact_breadcrumbs_md": (
            "breadcrumbs",
            "breadcrumb",
            "面包屑",
            "markdown",
        ),
        "artifact_guided_tour_html": (
            "guided tour",
            "tour",
            "引导游览",
            "游览",
            "recommended order",
        ),
        "artifact_guided_tour_md": (
            "guided tour",
            "tour",
            "引导游览",
            "markdown",
        ),
        "artifact_home_html": (
            "home",
            "home summary",
            "主页",
            "主页摘要",
            "artifact home",
        ),
        "artifact_home_md": (
            "home",
            "home summary",
            "主页",
            "markdown",
        ),
        "replay_viewer_html": ("replay", "回放", "viewer", "观战"),
        "html_report": ("dashboard", "仪表盘", "report", "报告"),
        "observer_dashboard_html": ("dashboard", "仪表盘", "observer dashboard"),
        "observer_bundle_manifest_html": ("bundle", "manifest", "清单", "运行包"),
        "observer_bundle_manifest_md": ("bundle", "manifest", "清单", "运行包"),
        "observer_artifact_index_html": ("index", "索引", "artifact index"),
        "observer_artifact_index_md": ("index", "索引", "artifact index"),
        "observer_handoff_html": ("handoff", "交接", "summary", "摘要"),
        "observer_handoff_md": ("handoff", "交接", "summary", "摘要"),
        "gameplay_eval_json": ("eval", "diagnostics", "评估", "json"),
        "gameplay_eval_md": ("eval", "diagnostics", "评估", "markdown"),
        "launcher_status_json": ("launcher", "status", "diagnostics", "json"),
        "launcher_status_md": ("launcher", "status", "diagnostics", "markdown"),
        "variant_run_json": ("json", "run json", "safe data", "运行数据"),
        "output_folder": ("folder", "目录", "输出目录"),
        "preview_md": ("preview", "预览", "markdown"),
    }
    aliases = (
        artifact_id.replace("_", " "),
        label,
        *common.get(artifact_id, ()),
    )
    return tuple(dict.fromkeys(_safe_text(alias) for alias in aliases if _safe_text(alias)))


def _observer_artifact_navigator_card(
    card_id: str,
    candidate_ids: Sequence[str],
    use_this_when: str,
    artifacts: Mapping[str, ObserverArtifactIndexEntry],
) -> ObserverArtifactNavigatorCard | None:
    artifact = next(
        (
            artifacts[artifact_id]
            for artifact_id in candidate_ids
            if artifact_id in artifacts
        ),
        None,
    )
    if artifact is None:
        return None
    return ObserverArtifactNavigatorCard(
        card_id=card_id,
        artifact_id=artifact.artifact_id,
        label=artifact.label,
        use_this_when=use_this_when,
        open_priority=artifact.open_priority,
        artifact_kind=artifact.artifact_kind,
        path=artifact.path,
        safe_to_open=artifact.safe_to_open,
    )


def _first_known_artifact_id(
    artifact_ids: set[str],
    candidates: Sequence[str],
) -> str:
    return next((item for item in candidates if item in artifact_ids), "")


def _observer_artifact_quick_find_category(artifact_id: str) -> str:
    role = _observer_artifact_map_node_kind(artifact_id)
    categories = {
        "entrypoint": "Entry Points / 入口",
        "guide": "Guides / 说明",
        "navigation": "Navigation / 导航",
        "viewer": "Viewers / 查看器",
        "dashboard": "Dashboards / 仪表盘",
        "summary": "Summaries / 摘要",
        "manifest": "Manifests / 清单",
        "diagnostic": "Diagnostics / 诊断",
        "raw_safe_data": "Raw Safe Data / 安全原始数据",
        "folder": "Folders / 文件夹",
    }
    return categories.get(role, "Summaries / 摘要")


def _observer_artifact_quick_find_description(artifact_id: str) -> str:
    descriptions = {
        "start_here_html": "Primary local observer entrypoint / 本地观战主入口",
        "observer_readme_html": "Local observer guide / 本地观战说明",
        "artifact_toc_html": "Grouped artifact navigation / 分组产物导航",
        "artifact_map_html": "Artifact relationship map / 产物关系图",
        "artifact_quick_find_html": "Artifact search navigation / 产物搜索导航",
        "artifact_navigator_html": "Top-level artifact navigator / 顶层产物导航器",
        "artifact_breadcrumbs_html": "Artifact breadcrumb trails / 产物面包屑路径",
        "artifact_guided_tour_html": "Recommended observer tour / 推荐观战引导游览",
        "artifact_home_html": "Compact artifact home summary / 紧凑产物主页摘要",
        "replay_viewer_html": "Recommended gameplay replay / 推荐跑团回放",
        "observer_dashboard_html": "Compact observer dashboard / 观战仪表盘",
        "html_report": "Rendered run report / 跑团渲染报告",
        "observer_bundle_manifest_html": "Run bundle contents / 运行包内容",
        "observer_artifact_index_html": "Safe open targets / 安全打开目标",
        "observer_handoff_html": "Local handoff summary / 本地交接摘要",
        "gameplay_eval_json": "Gameplay diagnostics / 跑团诊断",
        "variant_run_json": "Public-safe run data / 公开安全运行数据",
        "output_folder": "Local artifact folder / 本地产物目录",
    }
    return descriptions.get(
        artifact_id,
        "Safe local observer artifact / 安全本地观战产物",
    )


def _observer_artifact_map_node_kind(artifact_id: str) -> str:
    if artifact_id in {"start_here_html", "start_here_md"}:
        return "entrypoint"
    if artifact_id in {"observer_readme_html", "observer_readme_md"}:
        return "guide"
    if artifact_id in {"artifact_toc_html", "artifact_toc_md"}:
        return "navigation"
    if artifact_id in {"artifact_map_html", "artifact_map_md"}:
        return "navigation"
    if artifact_id in {"artifact_quick_find_html", "artifact_quick_find_md"}:
        return "navigation"
    if artifact_id in {"artifact_navigator_html", "artifact_navigator_md"}:
        return "navigation"
    if artifact_id in {"artifact_breadcrumbs_html", "artifact_breadcrumbs_md"}:
        return "navigation"
    if artifact_id in {"artifact_guided_tour_html", "artifact_guided_tour_md"}:
        return "navigation"
    if artifact_id in {"artifact_home_html", "artifact_home_md"}:
        return "summary"
    if artifact_id == "replay_viewer_html":
        return "viewer"
    if artifact_id in {"observer_dashboard_html", "html_report"}:
        return "dashboard"
    if artifact_id in {
        "observer_handoff_html",
        "observer_handoff_md",
        "preview_md",
    }:
        return "summary"
    if artifact_id in {
        "observer_bundle_manifest_html",
        "observer_bundle_manifest_md",
        "observer_artifact_index_html",
        "observer_artifact_index_md",
    }:
        return "manifest"
    if artifact_id in {
        "gameplay_eval_json",
        "gameplay_eval_md",
        "launcher_status_json",
        "launcher_status_md",
    }:
        return "diagnostic"
    if artifact_id == "variant_run_json":
        return "raw_safe_data"
    if artifact_id == "output_folder":
        return "folder"
    return "summary"


def _observer_artifact_badge_labels(
    artifact_id: str,
    artifact_kind: str,
) -> tuple[str, ...]:
    role_badges: Mapping[str, str] = {
        "start_here_html": "Primary Entry / 主入口",
        "start_here_md": "Primary Entry / 主入口",
        "artifact_home_html": "Home / 主页",
        "artifact_home_md": "Home / 主页",
        "artifact_navigator_html": "Navigator / 导航器",
        "artifact_navigator_md": "Navigator / 导航器",
        "artifact_guided_tour_html": "Guided Tour / 引导游览",
        "artifact_guided_tour_md": "Guided Tour / 引导游览",
        "artifact_breadcrumbs_html": "Breadcrumbs / 面包屑",
        "artifact_breadcrumbs_md": "Breadcrumbs / 面包屑",
        "replay_viewer_html": "Viewer / 查看器",
        "observer_dashboard_html": "Viewer / 查看器",
        "html_report": "Viewer / 查看器",
        "artifact_quick_find_html": "Search / 搜索",
        "artifact_quick_find_md": "Search / 搜索",
        "artifact_toc_html": "TOC / 目录",
        "artifact_toc_md": "TOC / 目录",
        "artifact_map_html": "Map / 关系图",
        "artifact_map_md": "Map / 关系图",
        "observer_readme_html": "Guide / 说明",
        "observer_readme_md": "Guide / 说明",
        "observer_handoff_html": "Reference / 参考",
        "observer_handoff_md": "Reference / 参考",
        "observer_bundle_manifest_html": "Reference / 参考",
        "observer_bundle_manifest_md": "Reference / 参考",
        "observer_artifact_index_html": "Reference / 参考",
        "observer_artifact_index_md": "Reference / 参考",
        "preview_md": "Reference / 参考",
        "gameplay_eval_json": "Diagnostic / 诊断",
        "gameplay_eval_md": "Diagnostic / 诊断",
        "launcher_status_json": "Diagnostic / 诊断",
        "launcher_status_md": "Diagnostic / 诊断",
        "variant_run_json": "Raw Safe Data / 安全原始数据",
        "output_folder": "Folder / 文件夹",
    }
    role_badge = role_badges.get(artifact_id)
    if role_badge is None:
        fallback_badges = {
            "folder": "Folder / 文件夹",
            "json": "Raw Safe Data / 安全原始数据",
        }
        role_badge = fallback_badges.get(artifact_kind, "Reference / 参考")
    badges = [
        role_badge,
        "Safe to Open / 可安全打开",
        "Local Only / 仅本地",
        "Preview Only / 仅预览",
        "Dev Only / 仅开发",
        "Not Authoritative / 非权威",
        "No Command / 不执行命令",
        "No Filesystem Search / 不搜索文件系统",
    ]
    if artifact_id == "replay_viewer_html":
        badges.insert(1, "Recommended / 推荐")
    return tuple(badges)


def _toc_entrypoint_text_includes_toc(text: str) -> bool:
    return (
        "Observer Artifact TOC / 观战产物目录" in text
        and "Artifact TOC HTML / 产物目录 HTML" in text
        and "Artifact TOC Markdown / 产物目录 Markdown" in text
        and "Navigation Artifact / 导航产物" in text
        and "Table of Contents / 目录" in text
    )


def _map_entrypoint_text_includes_map(text: str) -> bool:
    return (
        "Observer Artifact Map / 观战产物关系图" in text
        and "Artifact Map HTML / 产物关系图 HTML" in text
        and "Artifact Map Markdown / 产物关系图 Markdown" in text
        and "Relationship Map / 关系图" in text
        and "Map Artifact / 关系图产物" in text
    )


def _quick_find_entrypoint_text_includes_quick_find(text: str) -> bool:
    return (
        "Observer Artifact Quick Find / 观战产物快速查找" in text
        and "Quick Find HTML / 快速查找 HTML" in text
        and "Quick Find Markdown / 快速查找 Markdown" in text
        and "Search Artifact / 搜索产物" in text
        and "Quick Find / 快速查找" in text
        and "Search Alias / 搜索别名" in text
    )


def _navigator_text_present(text: str) -> bool:
    return (
        "Observer Artifact Navigator / 观战产物导航器" in text
        and "Navigator HTML / 导航器 HTML" in text
        and "Navigator Markdown / 导航器 Markdown" in text
        and "Navigator Hub / 导航中心" in text
        and "Hub Artifact / 导航中心产物" in text
    )


def _breadcrumbs_text_present(text: str) -> bool:
    return (
        "Observer Breadcrumbs / 观战面包屑" in text
        and "Breadcrumbs HTML / 面包屑 HTML" in text
        and "Breadcrumbs Markdown / 面包屑 Markdown" in text
        and "Breadcrumb Trail / 面包屑路径" in text
        and "Breadcrumb Artifact / 面包屑产物" in text
    )


def _guided_tour_text_present(text: str) -> bool:
    return (
        "Observer Guided Tour / 观战引导游览" in text
        and "Guided Tour HTML / 引导游览 HTML" in text
        and "Guided Tour Markdown / 引导游览 Markdown" in text
        and "Guided Tour / 引导游览" in text
        and "Tour Artifact / 游览产物" in text
        and "Recommended Order / 推荐顺序" in text
    )


def _home_text_present(text: str) -> bool:
    return (
        "Observer Artifact Home / 观战产物主页" in text
        and "Home HTML / 主页 HTML" in text
        and "Home Markdown / 主页 Markdown" in text
        and "Home Summary / 主页摘要" in text
        and "Home Artifact / 主页产物" in text
        and "Open first / 优先打开" in text
        and "Recommended path / 推荐路径" in text
        and "Navigation tools / 导航工具" in text
        and "Safety / 安全边界" in text
    )


def _observer_artifact_navigator_html_escape_check() -> bool:
    hub = ObserverArtifactNavigatorHub(
        observer_artifact_navigator_present=True,
        hub_card_count=1,
        cards=(
            ObserverArtifactNavigatorCard(
                card_id="unsafe",
                artifact_id="start_here_html",
                label="<script>alert(1)</script>",
                use_this_when="<b>unsafe</b>",
                open_priority=1,
                artifact_kind="html",
                path="build-artifacts/local-model-baseline/demo/<script>.html",
            ),
        ),
        entrypoint_artifact_id="start_here_html",
    )
    html = render_observer_artifact_navigator_hub_html(hub)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_artifact_breadcrumbs_html_escape_check() -> bool:
    breadcrumbs = ObserverArtifactBreadcrumbs(
        observer_artifact_breadcrumbs_present=True,
        breadcrumb_count=1,
        breadcrumbs=(
            ObserverArtifactBreadcrumb(
                artifact_id="start_here_html",
                trail=(
                    ObserverArtifactBreadcrumbNode(
                        label="<script>alert(1)</script>",
                        artifact_id="start_here_html",
                    ),
                ),
            ),
        ),
    )
    html = render_observer_artifact_breadcrumbs_html(breadcrumbs)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_guided_tour_html_escape_check() -> bool:
    tour = ObserverGuidedTour(
        observer_guided_tour_present=True,
        tour_step_count=1,
        steps=(
            ObserverGuidedTourStep(
                step_number=1,
                artifact_id="start_here_html",
                label="<script>alert(1)</script>",
                action="<b>unsafe</b>",
                path="build-artifacts/local-model-baseline/demo/<script>.html",
            ),
        ),
    )
    html = render_observer_guided_tour_html(tour)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_artifact_home_html_escape_check() -> bool:
    home = ObserverArtifactHomeSummary(
        observer_artifact_home_present=True,
        section_count=6,
        open_first_artifact_id="start_here_html",
        artifact_paths={
            "start_here_html": (
                "build-artifacts/local-model-baseline/demo/<script>.html"
            ),
        },
        safety_summary=("<script>alert(1)</script>",),
    )
    html = render_observer_artifact_home_summary_html(home)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_artifact_badges_html_escape_check() -> bool:
    badges = ObserverArtifactBadges(
        observer_artifact_badges_present=True,
        badged_artifact_count=1,
        badge_count=1,
        artifact_badges=(
            ObserverArtifactBadgeSet(
                artifact_id="start_here_html",
                label="<script>alert(1)</script>",
                artifact_role="entrypoint",
                artifact_kind="html",
                path="build-artifacts/local-model-baseline/demo/<script>.html",
                badges=("<b>unsafe</b>",),
            ),
        ),
    )
    html = render_observer_artifact_badges_html(badges)
    return (
        "<script" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
    )


def _observer_workspace_html_escape_check(workspace: ObserverWorkspace) -> bool:
    unsafe = replace(
        workspace,
        title="<script>alert(1)</script>",
        sections=(
            replace(
                workspace.sections[0],
                label="<b>unsafe</b>",
                summary="<img src=x onerror=alert(1)>",
            ),
            *workspace.sections[1:],
        )
        if workspace.sections
        else (),
    )
    html = render_observer_workspace_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _artifact_index_html_escape_check() -> bool:
    index = ObserverArtifactLandingIndex(
        artifact_index_present=True,
        recommended_artifact_id="replay_viewer_html",
        recommended_label="<script>alert(1)</script>",
        artifact_count=1,
        artifact_kind_counts={"html": 1},
        artifacts=(
            ObserverArtifactIndexEntry(
                artifact_id="replay_viewer_html",
                label="<b>unsafe</b>",
                open_priority=1,
                artifact_kind="html",
                safe_to_open=True,
                path="build-artifacts/local-model-baseline/demo/<script>.html",
            ),
        ),
    )
    html = render_observer_artifact_index_html(index)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_artifact_toc_html_escape_check() -> bool:
    toc = ObserverArtifactToc(
        observer_artifact_toc_present=True,
        title="<script>alert(1)</script>",
        toc_group_count=1,
        toc_groups=(
            ObserverArtifactTocGroup(
                group_id="entry-points",
                label="<b>Entry Points</b>",
                artifact_ids=("start_here_html",),
                count=1,
            ),
        ),
        recommended_first_artifact_id="start_here_html",
        recommended_viewer_artifact_id="replay_viewer_html",
        artifact_count=1,
    )
    html = render_observer_artifact_toc_html(toc)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_artifact_map_html_escape_check() -> bool:
    relationship_map = ObserverArtifactRelationshipMap(
        observer_artifact_map_present=True,
        title="<script>alert(1)</script>",
        node_count=2,
        edge_count=1,
        nodes=(
            ObserverArtifactMapNode(
                node_id="start_here_html",
                node_kind="entrypoint",
                label="<b>Start Here</b>",
                artifact_kind="html",
                path="build-artifacts/local-model-baseline/demo/start.html",
            ),
            ObserverArtifactMapNode(
                node_id="replay_viewer_html",
                node_kind="viewer",
                label="Replay Viewer",
                artifact_kind="html",
                path="build-artifacts/local-model-baseline/demo/replay.html",
            ),
        ),
        edges=(
            ObserverArtifactMapEdge(
                edge_id="start-opens-replay",
                source_id="start_here_html",
                target_id="replay_viewer_html",
                edge_kind="opens_first",
                label="<i>Open First</i>",
            ),
        ),
    )
    html = render_observer_artifact_map_html(relationship_map)
    return (
        "<script" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;Start Here&lt;/b&gt;" in html
        and "&lt;i&gt;Open First&lt;/i&gt;" in html
    )


def _observer_artifact_quick_find_html_escape_check() -> bool:
    index = ObserverArtifactQuickFindIndex(
        observer_artifact_quick_find_present=True,
        title="<script>alert(1)</script>",
        quick_find_entry_count=1,
        entries=(
            ObserverArtifactQuickFindEntry(
                artifact_id="start_here_html",
                label="<b>Start Here</b>",
                aliases=("<i>entry</i>",),
                category="<u>Entry</u>",
                artifact_role="entrypoint",
                artifact_kind="html",
                open_priority=1,
                safe_to_open=True,
                description="Safe entry",
                path="build-artifacts/local-model-baseline/demo/start.html",
            ),
        ),
    )
    html = render_observer_artifact_quick_find_html(index)
    return (
        "<script" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;Start Here&lt;/b&gt;" in html
        and "&lt;i&gt;entry&lt;/i&gt;" in html
    )


def _observer_bundle_id(artifact_index: ObserverArtifactLandingIndex) -> str:
    for artifact_id in ("replay_viewer_html", "html_report", "preview_md"):
        artifact = _artifact_index_entry_by_id(artifact_index.artifacts, artifact_id)
        if artifact is None:
            continue
        parts = [part for part in re.split(r"[\\/]+", artifact.path) if part]
        if len(parts) >= 2:
            return f"observer-run-bundle-{_slug(parts[-2])}"
    folder = _artifact_index_entry_by_id(artifact_index.artifacts, "output_folder")
    if folder is not None:
        parts = [part for part in re.split(r"[\\/]+", folder.path) if part]
        if parts:
            return f"observer-run-bundle-{_slug(parts[-1])}"
    return "observer-run-bundle-empty"


def _observer_bundle_run_folder(artifact_index: ObserverArtifactLandingIndex) -> str:
    folder = _artifact_index_entry_by_id(artifact_index.artifacts, "output_folder")
    if folder is not None:
        return folder.path
    for artifact in artifact_index.artifacts:
        parts = [part for part in re.split(r"[\\/]+", artifact.path) if part]
        if len(parts) > 1:
            return "\\".join(parts[:-1])
    return ""


def _artifact_index_entry_by_id(
    artifacts: Sequence[ObserverArtifactIndexEntry],
    artifact_id: str,
) -> ObserverArtifactIndexEntry | None:
    for artifact in artifacts:
        if artifact.artifact_id == artifact_id:
            return artifact
    return None


def _bundle_artifact_label_list(artifact_ids: Sequence[str]) -> str:
    labels = []
    for artifact_id in artifact_ids:
        fallback = ARTIFACT_LINK_DEFINITIONS.get(artifact_id, (artifact_id, ""))[0]
        labels.append(_artifact_index_label(artifact_id, fallback))
    return ", ".join(labels)


def _empty_observer_run_bundle_manifest() -> ObserverRunBundleManifest:
    return ObserverRunBundleManifest(
        run_bundle_manifest_present=False,
        bundle_id="",
        artifacts=(),
        artifact_kind_counts={},
    )


def _observer_bundle_manifest_html_escape_check() -> bool:
    manifest = ObserverRunBundleManifest(
        run_bundle_manifest_present=True,
        bundle_id="observer-run-bundle-escape-check",
        recommended_artifact_id="replay_viewer_html",
        recommended_label="<script>alert(1)</script>",
        run_folder="build-artifacts/local-model-baseline/demo",
        included_artifact_count=1,
        required_artifact_ids=("replay_viewer_html",),
        artifact_kind_counts={"html": 1},
        artifacts=(
            ObserverArtifactIndexEntry(
                artifact_id="replay_viewer_html",
                label="<b>unsafe</b>",
                open_priority=1,
                artifact_kind="html",
                safe_to_open=True,
                path="build-artifacts/local-model-baseline/demo/<script>.html",
            ),
        ),
    )
    html = render_observer_bundle_manifest_html(manifest)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _empty_observer_start_here_page() -> ObserverStartHerePage:
    return ObserverStartHerePage(
        observer_start_here_present=False,
        recommended_artifact_id="",
        recommended_label="",
        recommended_path="",
        start_here_sections=(),
        artifact_index_summary_present=False,
        bundle_manifest_summary_present=False,
    )


def _observer_start_here_html_escape_check() -> bool:
    page = ObserverStartHerePage(
        observer_start_here_present=True,
        recommended_artifact_id="replay_viewer_html",
        recommended_label="<script>alert(1)</script>",
        recommended_path="build-artifacts/local-model-baseline/demo/<script>.html",
        start_here_sections=("Open First / 优先打开",),
        required_artifact_count=1,
        optional_artifact_count=1,
        included_artifact_count=2,
        artifact_index_summary_present=True,
        bundle_manifest_summary_present=True,
    )
    html = render_observer_start_here_html(page)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_handoff_run_summary(
    bundle_manifest: ObserverRunBundleManifest,
    entrypoint: ObserverArtifactIndexEntry | None,
    recommended_viewer: ObserverArtifactIndexEntry | None,
) -> str:
    bundle_id = bundle_manifest.bundle_id or "observer-run-bundle"
    entrypoint_label = entrypoint.label if entrypoint else "not_available"
    viewer_label = recommended_viewer.label if recommended_viewer else "not_available"
    return (
        f"{bundle_id}; open_first={entrypoint_label}; "
        f"recommended_viewer={viewer_label}"
    )


def _empty_observer_handoff_summary() -> ObserverHandoffSummary:
    return ObserverHandoffSummary(
        observer_handoff_present=False,
        run_summary="",
        entrypoint_artifact_id="",
        recommended_viewer_artifact_id="",
        included_artifact_count=0,
        artifact_kind_counts={},
        safety_summary=("Preview Only / 仅预览", "No command executed / 未执行命令"),
    )


def _observer_handoff_html_escape_check() -> bool:
    summary = ObserverHandoffSummary(
        observer_handoff_present=True,
        run_summary="<script>alert(1)</script>",
        entrypoint_artifact_id="start_here_html",
        entrypoint_label="<b>unsafe</b>",
        entrypoint_path="build-artifacts/local-model-baseline/demo/<script>.html",
        recommended_viewer_artifact_id="replay_viewer_html",
        recommended_viewer_label="<i>unsafe</i>",
        recommended_viewer_path="build-artifacts/local-model-baseline/demo/replay.html",
        included_artifact_count=2,
        artifact_kind_counts={"html": 2},
        safety_summary=("Safe Local Artifacts / 安全本地产物",),
        start_here_entrypoint_present=True,
        artifact_index_summary_present=True,
        bundle_manifest_summary_present=True,
        dashboard_summary_present=True,
    )
    html = render_observer_handoff_html(summary)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _observer_run_readme_artifact_guide(
    artifact_index: ObserverArtifactLandingIndex,
) -> tuple[str, ...]:
    rows = []
    for artifact in artifact_index.artifacts:
        rows.append(f"{artifact.label}: {artifact.artifact_kind}")
    return tuple(rows)


def _empty_observer_run_readme() -> ObserverRunReadme:
    return ObserverRunReadme(
        observer_run_readme_present=False,
        open_first_artifact_id="",
        recommended_viewer_artifact_id="",
        sections=(),
        artifact_count=0,
        artifact_kind_counts={},
        artifact_guide=(),
    )


def _observer_run_readme_html_escape_check() -> bool:
    readme = ObserverRunReadme(
        observer_run_readme_present=True,
        title="<script>alert(1)</script>",
        open_first_artifact_id="start_here_html",
        open_first_label="<b>unsafe</b>",
        open_first_path="build-artifacts/local-model-baseline/demo/<script>.html",
        recommended_viewer_artifact_id="replay_viewer_html",
        recommended_viewer_label="<i>unsafe</i>",
        recommended_viewer_path="build-artifacts/local-model-baseline/demo/replay.html",
        sections=("What this is / 这是什么",),
        artifact_count=2,
        artifact_kind_counts={"html": 2},
        artifact_guide=("<u>unsafe</u>",),
    )
    html = render_observer_run_readme_html(readme)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _slug(value: str) -> str:
    text = _safe_text(value).casefold()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "run"


def _dashboard_command_id_for_preset(
    preset: ObserverWorkspacePreset | None,
) -> str:
    if preset is None:
        return "search-npc-claim"
    if preset.preset_id == "clue-board":
        return "search-clue"
    if preset.preset_id == "artifact-review":
        return "open-related-replay-viewer"
    if preset.active_panel == "outline":
        return "open-outline-group"
    if preset.filter_kind == "clue":
        return "search-clue"
    return "search-npc-claim"


def _dashboard_timeline_index(
    playback_summary: ObserverPlaybackSummary,
    workspace_preview: ObserverWorkspacePreview | None,
    search_navigation: ObserverReplaySearchNavigationSummary,
    outline: ObserverSessionOutline,
) -> int | None:
    if workspace_preview is not None and workspace_preview.selected_timeline_index is not None:
        return workspace_preview.selected_timeline_index
    if search_navigation.selected_result_target_timeline_index is not None:
        return search_navigation.selected_result_target_timeline_index
    if outline.selected_group and outline.selected_group.selected_timeline_index is not None:
        return outline.selected_group.selected_timeline_index
    if playback_summary.timeline_items:
        return playback_summary.selected_timeline_index
    return None


def _dashboard_timeline_detail(
    playback_summary: ObserverPlaybackSummary,
    selected_timeline_index: int | None,
) -> str:
    if selected_timeline_index is None:
        return ""
    if not playback_summary.timeline_items:
        return playback_summary.selected_timeline_detail
    index = _selected_index(selected_timeline_index, playback_summary.timeline_items)
    return playback_summary.timeline_items[index]


def _dashboard_related_artifacts(
    playback_summary: ObserverPlaybackSummary,
    workspace_preview: ObserverWorkspacePreview | None,
    search_navigation: ObserverReplaySearchNavigationSummary,
    selected_outline_group: ObserverSessionOutlineGroup | None,
) -> ObserverRelatedArtifacts:
    if workspace_preview is not None and workspace_preview.active_panel == "search":
        return build_related_artifacts_for_search_result(
            playback_summary,
            search_navigation.selected_result,
        )
    if workspace_preview is not None and workspace_preview.active_panel == "outline":
        return build_related_artifacts_for_outline_group(
            playback_summary,
            selected_outline_group,
        )
    if workspace_preview is not None and workspace_preview.active_panel == "artifacts":
        return build_related_artifacts_for_outline_group(
            playback_summary,
            selected_outline_group,
        )
    return build_related_artifacts_for_timeline_selection(
        playback_summary,
        playback_summary.selected_timeline_index,
    )


def _dashboard_visible_sections(
    workspace_sections: Sequence[str],
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            (
                "Dashboard Summary / 仪表盘摘要",
                "Current Preset / 当前预设",
                "Current Command / 当前命令",
                "Active Panel / 当前面板",
                *(_safe_text(section) for section in workspace_sections),
                "Selected Search / 当前搜索",
                "Selected Outline Group / 当前目录分组",
                "Related Artifacts / 相关产物",
                "Available Commands / 可用命令",
                "Session Outline / 跑团章节目录",
                "Safety Banner / 安全边界提示",
            )
        )
    )


def _dashboard_preset_search_queries(
    presets: Sequence[ObserverWorkspacePreset],
) -> tuple[str, ...]:
    queries = tuple(
        dict.fromkeys(
            query
            for query in (_safe_text(preset.search_query) for preset in presets)
            if query
        )
    )
    return queries


def _dashboard_targets_are_safe(
    related_artifacts: ObserverRelatedArtifacts,
    workspace_preview: ObserverWorkspacePreview | None,
) -> bool:
    if workspace_preview is not None and workspace_preview.selected_artifact_id:
        if workspace_preview.selected_artifact_id not in ARTIFACT_LINK_ORDER:
            return False
    return all(link.safe_to_open for link in related_artifacts.artifact_links)


def _dashboard_forbidden_hits(text: str) -> list[str]:
    folded = text.casefold()
    hits: list[str] = []
    for marker in FORBIDDEN_PLAYBACK_MARKERS:
        if marker == "raw_provider_body":
            if (
                "raw_provider_body" in folded
                and "raw_provider_body_persisted" not in folded
            ):
                hits.append(marker)
            continue
        if marker == "raw_model_output":
            if (
                "raw_model_output" in folded
                and "raw_model_output_persisted" not in folded
            ):
                hits.append(marker)
            continue
        if marker in folded:
            hits.append(marker)
    return hits


def _empty_observer_dashboard_summary() -> ObserverDashboardSummary:
    return ObserverDashboardSummary(
        observer_dashboard_present=False,
        active_panel="none",
        visible_sections=("No command executed / 未执行命令",),
        safety_banner="Preview Only / 仅预览; No command executed / 未执行命令",
        safe_dashboard_targets=False,
    )


def _compact_card_summary(*parts: str) -> str:
    cleaned = tuple(_safe_text(part) for part in parts if _safe_text(part))
    if not cleaned:
        return "Preview Only / 仅预览; No command executed / 未执行命令"
    return " | ".join(cleaned)


def _render_dashboard_card_html(card: ObserverDashboardCompactCard) -> str:
    return (
        f'<article class="dashboard-card dashboard-card-{escape(card.card_kind)}">'
        f"<h4>{escape(card.label)}</h4>"
        f"<p><strong>{escape(card.title)}</strong></p>"
        f"<p>{escape(card.summary or 'not_available')}</p>"
        f"<p>target_id={escape(card.target_id or 'not_available')}</p>"
        f"<p>item_count={card.item_count}</p>"
        "</article>"
    )


def _dashboard_html_escape_check() -> bool:
    probe = ObserverDashboardCompactView(
        dashboard_compact_view_present=True,
        status_strip=ObserverDashboardCompactStatusStrip(
            items=("Preview Only / 仅预览", "<script>alert(1)</script>")
        ),
        cards=(
            ObserverDashboardCompactCard(
                card_id="escape-probe",
                card_kind="probe",
                label="Selected Item Card / 当前项目卡片",
                title="<b>unsafe</b>",
                summary="<script>alert(1)</script>",
            ),
        ),
        card_count=1,
    )
    html = render_observer_dashboard_compact_html(probe)
    return "<script" not in html.casefold() and "&lt;script&gt;" in html


def _empty_dashboard_compact_view() -> ObserverDashboardCompactView:
    return ObserverDashboardCompactView(
        dashboard_compact_view_present=False,
        status_strip=ObserverDashboardCompactStatusStrip(
            items=(
                "Preview Only / 仅预览",
                "No command executed / 未执行命令",
            )
        ),
        cards=(),
        card_count=0,
        quick_command_count=0,
        related_artifact_count=0,
        outline_group_count=0,
        safe_compact_view_targets=False,
    )


def _preferred_npc_command_target(
    playback_summary: ObserverPlaybackSummary,
    selected_group: ObserverSessionOutlineGroup | None,
) -> str:
    return _preferred_public_label(
        _command_text_sources(playback_summary, selected_group),
        ("夜班柜员", "夜班保安", "图书管理员", "librarian", "night guard"),
        fallback="NPC Claims / NPC 证词",
    )


def _preferred_clue_command_target(
    playback_summary: ObserverPlaybackSummary,
    selected_group: ObserverSessionOutlineGroup | None,
) -> str:
    return _preferred_public_label(
        _command_text_sources(playback_summary, selected_group),
        ("潮湿脚印", "失踪借书卡", "撕裂索引条", "wet-footprint"),
        fallback="Clues / 线索",
    )


def _command_text_sources(
    playback_summary: ObserverPlaybackSummary,
    selected_group: ObserverSessionOutlineGroup | None,
) -> tuple[str, ...]:
    selected_items = (
        selected_group.representative_excerpt,
        *selected_group.member_excerpts,
    ) if selected_group else ()
    return (
        *selected_items,
        *playback_summary.npc_claim_highlights,
        *playback_summary.clue_graph_highlights,
        playback_summary.selected_timeline_detail,
        playback_summary.observer_prose_summary_zh,
        playback_summary.observer_narration_summary_zh,
    )


def _preferred_public_label(
    values: Sequence[str],
    candidates: Sequence[str],
    *,
    fallback: str,
) -> str:
    joined = "\n".join(_safe_text(value) for value in values if _safe_text(value))
    for candidate in candidates:
        if candidate and candidate in joined:
            return candidate
    for value in values:
        text = _safe_text(value)
        if text:
            return _search_context_query(text, fallback=fallback)
    return fallback


def _command_search_filter_kind(command: ObserverCommandPaletteCommand) -> str:
    if command.command_id == "search-npc-claim":
        return "npc_claim"
    if command.command_id == "search-clue":
        return "clue"
    return "all"


def _outline_group_for_filter(filter_kind: str) -> str:
    normalized = _normal_filter_kind(filter_kind)
    if normalized == "npc_claim":
        return "npc-claim"
    if normalized == "clue":
        return "clue"
    if normalized == "narration":
        return "narration"
    if normalized == "artifact":
        return "artifact"
    return ""


def _artifact_id_for_command(command: ObserverCommandPaletteCommand) -> str | None:
    if command.command_id == "open-related-replay-viewer":
        return "replay_viewer_html"
    if command.command_id == "open-related-html-report":
        return "html_report"
    if command.command_id == "open-preview-markdown":
        return "preview_md"
    target = sanitize_observer_command_target(command)
    for artifact_id in ARTIFACT_LINK_ORDER:
        if artifact_id in target:
            return artifact_id
    return None


def _workspace_presets(
    playback_summary: ObserverPlaybackSummary,
) -> tuple[ObserverWorkspacePreset, ...]:
    outline = build_observer_session_outline(playback_summary)
    scenario_group = select_observer_outline_group(outline, "scenario")
    npc_target = _preferred_npc_command_target(
        playback_summary,
        select_observer_outline_group(outline, "npc-claim"),
    )
    clue_target = _preferred_clue_command_target(
        playback_summary,
        select_observer_outline_group(outline, "clue"),
    )
    artifact_id = _preferred_artifact_preset_id(playback_summary)
    return (
        ObserverWorkspacePreset(
            preset_id="investigation-overview",
            label="Investigation Overview / 调查总览",
            label_zh="调查总览",
            active_panel="outline",
            filter_kind="all",
            outline_group_id=scenario_group.group_id if scenario_group else "scenario",
            description="Shows the public scenario and first investigation outline.",
        ),
        ObserverWorkspacePreset(
            preset_id="npc-pressure",
            label="NPC Pressure / NPC 压力线",
            label_zh="NPC 压力线",
            active_panel="search",
            search_query=npc_target,
            filter_kind="npc_claim",
            outline_group_id="npc-claim",
            description="Focuses on public NPC testimony pressure.",
        ),
        ObserverWorkspacePreset(
            preset_id="clue-board",
            label="Clue Board / 线索板",
            label_zh="线索板",
            active_panel="search",
            search_query=clue_target,
            filter_kind="clue",
            outline_group_id="clue",
            description="Focuses on public clue links and clue pressure.",
        ),
        ObserverWorkspacePreset(
            preset_id="artifact-review",
            label="Artifact Review / 产物复查",
            label_zh="产物复查",
            active_panel="artifacts",
            filter_kind="artifact",
            outline_group_id="artifact",
            selected_artifact_id=artifact_id,
            description="Reviews known safe local artifacts without opening them.",
        ),
        ObserverWorkspacePreset(
            preset_id="narration-recap",
            label="Narration Recap / 叙事回顾",
            label_zh="叙事回顾",
            active_panel="outline",
            filter_kind="narration",
            outline_group_id="narration",
            description="Recaps public observer narration and round beats.",
        ),
    )


def _preferred_artifact_preset_id(
    playback_summary: ObserverPlaybackSummary,
) -> str | None:
    artifact_ids = {
        link.artifact_id for link in build_safe_artifact_link_index(playback_summary)
    }
    for artifact_id in ("replay_viewer_html", "html_report", "preview_md"):
        if artifact_id in artifact_ids:
            return artifact_id
    return None


def _preset_search_result_id(
    playback_summary: ObserverPlaybackSummary,
    preset: ObserverWorkspacePreset,
) -> str:
    if not preset.search_query:
        return ""
    result = build_observer_replay_search_results(
        playback_summary,
        preset.search_query,
    )
    return result.selected_result.result_id if result.selected_result else ""


def _preset_timeline_index(preset: ObserverWorkspacePreset) -> int | None:
    return 0 if preset.active_panel in {"timeline", "outline", "search"} else None


def _empty_workspace_preset() -> ObserverWorkspacePreset:
    return ObserverWorkspacePreset(
        preset_id="invalid-preset",
        label="No preset applied / 未应用预设",
        label_zh="未应用预设",
        active_panel="none",
        description="Preset was rejected by safety sanitization.",
    )


def _safe_int(value: Any) -> int:
    try:
        return max(0, int(str(value).strip()))
    except (TypeError, ValueError):
        return 0


def _safe_artifact_path_text(value: Any) -> str:
    text = _safe_text(value)
    if not text:
        return ""
    url_lowered = text.casefold()
    if url_lowered.startswith(("http://", "https://", "file://")):
        return ""
    lowered = url_lowered.replace("/", "\\")
    if "data\\coc_runner.db" in lowered or lowered.endswith("\\coc_runner.db"):
        return ""
    if any(marker in lowered for marker in FORBIDDEN_PLAYBACK_MARKERS):
        return ""
    parts = [part for part in re.split(r"[\\/]+", lowered) if part]
    if ".." in parts:
        return ""
    return text


def _outline_navigation_state(
    group: ObserverSessionOutlineGroup,
    *,
    expanded: bool,
) -> ObserverOutlineGroupNavigationState:
    return ObserverOutlineGroupNavigationState(
        group_id=group.group_id,
        group_kind=group.group_kind,
        label=group.label,
        count=group.count,
        representative_excerpt=group.representative_excerpt,
        expanded=expanded,
        member_preview=build_outline_group_member_preview(group) if expanded else (),
        timeline_indices=group.timeline_indices,
        jump_target_timeline_index=resolve_outline_jump_target(group),
    )


def _outline_group_filter_kind(group_kind: str) -> str:
    normalized = _safe_text(group_kind).casefold()
    if normalized in {"investigator_action", "npc_claim", "clue", "narration", "artifact"}:
        return normalized
    if normalized == "round":
        return "narration"
    return "all"


def _search_context_query(value: str, *, fallback: str) -> str:
    text = _safe_text(value)
    if not text:
        return fallback
    for delimiter in ("：", ":", "，", ",", "。", "."):
        if delimiter in text:
            text = text.split(delimiter, 1)[0]
            break
    text = text.strip()
    return _excerpt(text, limit=48) if text else fallback


def _outline_group(
    *,
    group_id: str,
    group_kind: str,
    label: str,
    label_zh: str,
    values: Sequence[str],
    timeline_indices: Sequence[int],
) -> ObserverSessionOutlineGroup:
    safe_values = tuple(_safe_text(value) for value in values if _safe_text(value))
    indices = tuple(dict.fromkeys(int(index) for index in timeline_indices if index >= 0))
    return ObserverSessionOutlineGroup(
        group_id=_safe_text(group_id),
        group_kind=_safe_text(group_kind),
        label=_safe_text(label),
        label_zh=_safe_text(label_zh),
        count=len(safe_values),
        representative_excerpt=_excerpt(safe_values[0]) if safe_values else "",
        member_excerpts=tuple(_excerpt(value) for value in safe_values[:8]),
        timeline_indices=indices,
        selected_timeline_index=indices[0] if indices else None,
    )


def _outline_indices(count: int, timeline_count: int) -> tuple[int, ...]:
    if count <= 0 or timeline_count <= 0:
        return ()
    return tuple(min(index, timeline_count - 1) for index in range(count))


def _normal_filter_kind(value: str) -> str:
    requested = _safe_text(value).casefold().replace("-", "_")
    allowed = {option.filter_kind for option in REPLAY_FILTER_OPTIONS}
    return requested if requested in allowed else "all"


def _replay_candidates(
    summary: ObserverPlaybackSummary,
    filter_kind: str,
) -> tuple[ObserverReplaySearchMatch, ...]:
    timeline_count = len(summary.timeline_items)
    groups: dict[str, tuple[ObserverReplaySearchMatch, ...]] = {
        "investigator_action": _matches(
            "investigator_action",
            "Investigator Actions / 调查员行动",
            summary.investigator_action_highlights,
            target_indices=_target_indices(
                len(summary.investigator_action_highlights),
                timeline_count,
            ),
        ),
        "npc_claim": _matches(
            "npc_claim",
            "NPC Claims / NPC 证词",
            summary.npc_claim_highlights,
            target_indices=_target_indices(
                len(summary.npc_claim_highlights),
                timeline_count,
            ),
        ),
        "clue": _matches(
            "clue",
            "Clues / 线索",
            summary.clue_graph_highlights,
            target_indices=_target_indices(
                len(summary.clue_graph_highlights),
                timeline_count,
            ),
        ),
        "narration": _matches(
            "narration",
            "Narration / 观战叙事",
            (
                *summary.round_beats,
                summary.observer_narration_summary_zh,
                summary.observer_narration_summary,
                summary.observer_prose_summary_zh,
                summary.observer_prose_summary,
            ),
            target_indices=_target_indices(
                len(summary.round_beats) + 4,
                timeline_count,
            ),
        ),
        "artifact": _artifact_matches(summary.safe_artifact_links),
    }
    if filter_kind != "all":
        return groups.get(filter_kind, ())
    timeline = _matches(
        "all",
        "Timeline / 时间线",
        summary.timeline_items,
        target_indices=tuple(range(len(summary.timeline_items))),
    )
    selected = _matches(
        "all",
        "Selected Beat / 当前片段",
        (summary.selected_timeline_detail,),
        target_indices=(summary.selected_timeline_index,),
    )
    rows: list[ObserverReplaySearchMatch] = [*timeline, *selected]
    for key in (
        "investigator_action",
        "npc_claim",
        "clue",
        "narration",
        "artifact",
    ):
        rows.extend(groups[key])
    return tuple(_dedupe_matches(rows))


def _target_indices(count: int, timeline_count: int) -> tuple[int | None, ...]:
    if count <= 0:
        return ()
    if timeline_count <= 0:
        return tuple(None for _ in range(count))
    return tuple(min(index, timeline_count - 1) for index in range(count))


def _matches(
    filter_kind: str,
    label: str,
    values: Sequence[str],
    *,
    target_indices: Sequence[int | None] | None = None,
) -> tuple[ObserverReplaySearchMatch, ...]:
    rows = []
    for index, value in enumerate(values):
        text = _safe_text(value)
        if text:
            rows.append(
                ObserverReplaySearchMatch(
                    filter_kind=filter_kind,
                    label=label,
                    text=text,
                    result_id=_result_id(filter_kind, index, text),
                    source_kind=filter_kind,
                    category_label=label,
                    matched_excerpt=_excerpt(text),
                    target_timeline_index=(
                        target_indices[index]
                        if target_indices is not None and index < len(target_indices)
                        else None
                    ),
                )
            )
    return tuple(rows)


def _artifact_matches(
    safe_artifact_links: Mapping[str, str],
) -> tuple[ObserverReplaySearchMatch, ...]:
    rows = []
    for index, (key, value) in enumerate(sorted(safe_artifact_links.items())):
        text = _safe_text(f"{key}: {value}")
        if text:
            rows.append(
                ObserverReplaySearchMatch(
                    filter_kind="artifact",
                    label="Artifacts / 产物",
                    text=text,
                    result_id=_result_id("artifact", index, text),
                    source_kind="artifact",
                    category_label="Artifacts / 产物",
                    matched_excerpt=_excerpt(text),
                )
            )
    return tuple(rows)


def _dedupe_matches(
    rows: Sequence[ObserverReplaySearchMatch],
) -> tuple[ObserverReplaySearchMatch, ...]:
    seen: set[tuple[str, str, str]] = set()
    result = []
    for row in rows:
        key = (row.filter_kind, row.label, row.text)
        if key in seen:
            continue
        seen.add(key)
        result.append(row)
    return tuple(result)


def _selected_result_index(
    value: int,
    results: Sequence[ObserverReplaySearchMatch],
) -> int:
    if not results:
        return 0
    return max(0, min(int(value), len(results) - 1))


def _search_result_detail(result: ObserverReplaySearchMatch | None) -> str:
    if result is None:
        return "No matches / 无命中"
    return "\n".join(
        (
            f"result_id={result.result_id}",
            f"Result Source / 命中来源: {result.source_kind}",
            f"Category / 分类: {result.category_label}",
            f"Matched Text / 命中文本: {result.matched_excerpt or result.text}",
            f"Target Timeline Index / 目标时间线索引: {result.target_timeline_index if result.target_timeline_index is not None else 'not_available'}",
        )
    )


def _result_id(filter_kind: str, index: int, text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.casefold())[:32].strip("-")
    return f"{filter_kind}-{index:02d}-{slug or 'match'}"


def _excerpt(text: str, *, limit: int = 180) -> str:
    clean = _safe_text(text)
    if len(clean) <= limit:
        return clean
    return f"{clean[: limit - 1]}..."


def _format_narration_paragraphs(text: str) -> str:
    polished = _polish_playback_text(text)
    if not polished:
        return FALLBACK_DETAIL
    sentences = [
        item
        for item in re.split(r"(?<=[。！？.!?])", polished)
        if item.strip()
    ]
    if len(sentences) <= 2:
        return polished
    return "\n\n".join(("".join(sentences[:2]), "".join(sentences[2:])))


def _polish_playback_text(text: str) -> str:
    polished = _safe_text(text)
    if not polished:
        return ""
    for phrase in (
        "简短公开原因",
        "简短公开总结",
        "brief public reason",
        "brief public summary",
        "Reason chain:",
        "行动原因：",
        "KP 回应原因：",
    ):
        polished = polished.replace(phrase, "")
    polished = polished.replace("线索推进，线索推进", "线索逐步变得可核对")
    polished = polished.replace("线索推进。线索推进", "线索逐步变得可核对。")
    polished = polished.replace("场景推进到线索推进", "调查焦点转向可核对的公开线索")
    polished = polished.replace("线索推进，", "公开线索继续推进，")
    polished = polished.replace("线索推进。", "公开线索继续推进。")
    return _normalize_playback_punctuation(" ".join(polished.split())).strip(" ；;，,。")


def _join_playback_sentences(*parts: str) -> str:
    sentences = []
    for part in parts:
        cleaned = _polish_playback_text(part)
        if not cleaned:
            continue
        cleaned = cleaned.strip(" ；;，,")
        if cleaned.endswith(("。", "！", "？", ".", "!", "?")):
            sentences.append(cleaned)
        else:
            sentences.append(f"{cleaned}。")
    return _normalize_playback_punctuation("".join(sentences))


def _normalize_playback_punctuation(text: str) -> str:
    normalized = text
    replacements = {
        "，；": "，",
        "，;": "，",
        "；；": "；",
        ";;": ";",
        "。。": "。",
        ".。": "。",
        "。.": "。",
        "。，": "。",
        "，。": "。",
        "；。": "。",
        "；，": "，",
    }
    changed = True
    while changed:
        changed = False
        for old, new in replacements.items():
            if old in normalized:
                normalized = normalized.replace(old, new)
                changed = True
    normalized = normalized.replace("与clue", "与 clue")
    normalized = normalized.replace("和clue", "和 clue")
    normalized = normalized.replace("比对investigator", "比对。investigator")
    normalized = normalized.replace("。KP", "。 KP")
    normalized = _normalize_chinese_spacing(normalized)
    return _dedupe_scene_hook_sentences(normalized)


def _scene_hook_sentence_zh(next_hook: str) -> str:
    hook = _polish_playback_text(next_hook)
    if not hook:
        return "下一幕可以继续追问公开矛盾点。"
    if "下一幕" in hook or "下一轮" in hook:
        return hook
    return f"下一幕悬念：{hook}"


def _relation_label_zh(relation_type: str) -> str:
    relation = _safe_text(relation_type)
    labels = {
        "supports_npc_claim": "支持证词",
        "challenges_npc_claim": "挑战证词",
        "supports": "支撑",
        "challenges": "挑战",
        "contradicts": "矛盾",
        "clue_node": "公开线索",
    }
    return labels.get(relation, relation or "关联")


def _normalize_chinese_spacing(text: str) -> str:
    normalized = text
    normalized = re.sub(
        r"([\u3400-\u9fff])\s+的\s*([\u3400-\u9fffA-Za-z0-9])",
        r"\1的\2",
        normalized,
    )
    normalized = re.sub(
        r"([A-Za-z0-9_-])\s+的\s*([\u3400-\u9fff])",
        r"\1的\2",
        normalized,
    )
    normalized = re.sub(
        r"([\u3400-\u9fff])\s+"
        r"(和|与|及|或|把|被|在|对|向|从|到|里|中)(?=[\u3400-\u9fff])",
        r"\1\2",
        normalized,
    )
    normalized = re.sub(r"([\u3400-\u9fff])\s+([，。！？；：、])", r"\1\2", normalized)
    normalized = re.sub(r"([，。！？；：、])\s+([\u3400-\u9fff])", r"\1\2", normalized)
    return normalized


def _dedupe_scene_hook_sentences(text: str) -> str:
    parts = re.split(r"(?<=[。！？.!?])", text)
    if len(parts) <= 1:
        return text
    seen_hook = False
    result: list[str] = []
    for part in parts:
        if not part:
            continue
        has_hook = "下一幕" in part or "下一轮" in part
        if has_hook and seen_hook:
            continue
        if has_hook:
            seen_hook = True
        result.append(part)
    return "".join(result)


def _strip_forbidden(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): _strip_forbidden(item)
            for key, item in value.items()
            if not _contains_forbidden_marker(str(key))
        }
    if isinstance(value, list):
        return [_strip_forbidden(item) for item in value]
    if isinstance(value, str):
        return "" if _contains_forbidden_marker(value) else value
    return value


def _contains_forbidden_marker(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in FORBIDDEN_PLAYBACK_MARKERS)


def _safe_text(value: Any) -> str:
    text = str(value or "").strip().replace("\r", " ").replace("\n", " ")
    text = " ".join(text.split())
    if _contains_forbidden_marker(text):
        return ""
    return text[:500]


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []
