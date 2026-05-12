from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxActorRole as ReadModelActorRole,
    AiSandboxBattleReportLine,
    AiSandboxReadModelBuilder,
    AiSandboxRunReadModel,
    AiSandboxStopReason,
    AiSandboxTurnRecord,
    AiSandboxVisibility,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
    AiSandboxShadowMemoryVisibility,
    AiSandboxShadowPreviewPlan,
    AiSandboxShadowPreviewStopReason,
)


JsonObject = dict[str, Any]

_SHADOW_MODE = "multi_round_shadow_preview"
_DRIFT_WARNING_TEXT = (
    "Shadow preview drift warning: these lines use synthetic memory and do not "
    "advance canonical state; human review is required before real progression."
)


@dataclass(frozen=True)
class AiSandboxShadowPreviewReadModelResult:
    read_model: AiSandboxRunReadModel
    warnings: tuple[str, ...]
    stop_reason: AiSandboxShadowPreviewStopReason
    metadata: JsonObject

    @property
    def battle_report_lines(self) -> tuple[AiSandboxBattleReportLine, ...]:
        return self.read_model.battle_report_lines


class AiSandboxShadowPreviewReportPolicy:
    def evaluate(
        self,
        *,
        plan: AiSandboxShadowPreviewPlan,
        memory_entries: Sequence[AiSandboxShadowMemoryEntry],
    ) -> tuple[AiSandboxShadowPreviewStopReason, tuple[str, ...]]:
        warnings: list[str] = [
            "shadow_preview_not_authoritative",
            "canonical_state_not_mutated",
            "synthetic_memory_may_drift",
            "review_required_for_progression",
        ]
        stop_reason = AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED

        if not plan.not_authoritative or plan.canonical_state_mutated:
            return AiSandboxShadowPreviewStopReason.SAFETY_STOP, tuple(
                [*warnings, "plan_authoritative_or_mutated"]
            )
        for entry in memory_entries:
            entry_stop, entry_warnings = _entry_stop_and_warnings(entry)
            warnings.extend(entry_warnings)
            if entry_stop == AiSandboxShadowPreviewStopReason.SAFETY_STOP:
                stop_reason = AiSandboxShadowPreviewStopReason.SAFETY_STOP
                break
            if (
                stop_reason != AiSandboxShadowPreviewStopReason.SAFETY_STOP
                and entry_stop is not None
            ):
                stop_reason = entry_stop
        return stop_reason, tuple(dict.fromkeys(warnings))


class AiSandboxShadowPreviewReadModelBridge:
    def __init__(
        self,
        *,
        report_policy: AiSandboxShadowPreviewReportPolicy | None = None,
        read_model_builder: AiSandboxReadModelBuilder | None = None,
    ) -> None:
        self._report_policy = report_policy or AiSandboxShadowPreviewReportPolicy()
        self._read_model_builder = read_model_builder or AiSandboxReadModelBuilder()

    def build_read_model(
        self,
        *,
        plan: AiSandboxShadowPreviewPlan,
        memory_entries: Sequence[AiSandboxShadowMemoryEntry],
        generated_at: datetime | None = None,
    ) -> AiSandboxShadowPreviewReadModelResult:
        ordered_entries = tuple(sorted(memory_entries, key=_entry_sort_key))
        stop_reason, warnings = self._report_policy.evaluate(
            plan=plan,
            memory_entries=ordered_entries,
        )
        turn_records = tuple(
            _turn_record_from_entry(
                entry=entry,
                plan=plan,
                turn_index=index + 1,
                force_safety_stop=stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP,
            )
            for index, entry in enumerate(ordered_entries)
        )
        read_model = self._read_model_builder.build_from_turns(
            session_id=plan.request.session_id,
            scenario_title=plan.request.scenario_title,
            state_version=plan.request.base_state_version,
            scene_label=plan.request.scene_label,
            turn_records=turn_records,
            generated_at=generated_at or datetime.now(UTC),
            stop_reason=_read_model_stop_reason(stop_reason),
        )
        read_model = _replace_battle_report_lines(
            read_model=read_model,
            battle_report_lines=_shadow_battle_report_lines(
                entries=ordered_entries,
                plan=plan,
                stop_reason=stop_reason,
            ),
            mode=_SHADOW_MODE,
            safety_flags=tuple(
                dict.fromkeys([*read_model.safety_flags, *_safety_flags_from_warnings(warnings)])
            ),
        )
        return AiSandboxShadowPreviewReadModelResult(
            read_model=read_model,
            warnings=warnings,
            stop_reason=stop_reason,
            metadata=_metadata_for(plan=plan, memory_entries=ordered_entries, warnings=warnings),
        )


def build_shadow_preview_read_model(
    *,
    plan: AiSandboxShadowPreviewPlan,
    memory_entries: Sequence[AiSandboxShadowMemoryEntry],
    generated_at: datetime | None = None,
) -> AiSandboxShadowPreviewReadModelResult:
    return AiSandboxShadowPreviewReadModelBridge().build_read_model(
        plan=plan,
        memory_entries=memory_entries,
        generated_at=generated_at,
    )


def _entry_stop_and_warnings(
    entry: AiSandboxShadowMemoryEntry,
) -> tuple[AiSandboxShadowPreviewStopReason | None, tuple[str, ...]]:
    warnings: list[str] = []
    if not entry.not_authoritative:
        return AiSandboxShadowPreviewStopReason.SAFETY_STOP, (
            "shadow_memory_not_authoritative_false",
        )
    text_fields = (
        entry.summary,
        entry.action_label,
        entry.source_proposal_fingerprint or "",
        entry.source_visible_summary_fingerprint or "",
        " ".join(f"{key} {value}" for key, value in (entry.metadata or {}).items()),
    )
    lowered = "\n".join(text_fields).casefold()
    if "canonical_event_id" in lowered:
        return AiSandboxShadowPreviewStopReason.SAFETY_STOP, ("canonical_event_id_rejected",)
    if _contains_raw_or_secret_marker(lowered):
        return AiSandboxShadowPreviewStopReason.SAFETY_STOP, ("raw_or_secret_marker_rejected",)
    if _contains_direct_marker(lowered):
        return AiSandboxShadowPreviewStopReason.SAFETY_STOP, (
            "direct_execution_marker_rejected",
        )
    if entry.visibility == AiSandboxShadowMemoryVisibility.PUBLIC and _contains_kp_only_marker(
        lowered
    ):
        return AiSandboxShadowPreviewStopReason.SAFETY_STOP, (
            "secret_boundary_violation",
        )
    if _contains_repeated_loop_marker(lowered):
        warnings.append("repeated_action_loop")
        return AiSandboxShadowPreviewStopReason.REPEATED_ACTION_LOOP, tuple(warnings)
    if _contains_combat_or_san_marker(lowered):
        warnings.append("combat_or_san_required")
        warnings.append("combat_or_san_not_resolved")
        return AiSandboxShadowPreviewStopReason.COMBAT_OR_SAN_REQUIRED, tuple(warnings)
    return None, ()


def _turn_record_from_entry(
    *,
    entry: AiSandboxShadowMemoryEntry,
    plan: AiSandboxShadowPreviewPlan,
    turn_index: int,
    force_safety_stop: bool,
) -> AiSandboxTurnRecord:
    return AiSandboxTurnRecord.build(
        round_index=entry.round_index,
        turn_index=turn_index,
        role=_read_model_role(entry.role),
        actor_id=entry.actor_id,
        display_name=_display_name_for(entry=entry, plan=plan),
        proposal_kind="shadow_synthetic_memory",
        summary=(
            "shadow synthetic memory safety-stop placeholder"
            if force_safety_stop
            else f"shadow synthetic memory: {entry.summary}"
        ),
        action_label="safety_stop" if force_safety_stop else entry.action_label,
        rationale=(
            "Shadow preview synthetic memory; not authoritative; requires human review."
        ),
        validation_status="shadow_memory_valid",
        result_status="shadow_memory_safety_stop" if force_safety_stop else "shadow_memory",
        state_version=plan.request.base_state_version,
        context_fingerprint=f"shadow-base-state-{plan.request.base_state_version}",
        visible_summary_fingerprint=entry.source_visible_summary_fingerprint,
        proposal_fingerprint=entry.source_proposal_fingerprint,
        canonical_state_mutated=False,
        visibility=_read_model_visibility(entry.visibility),
        warnings=(
            "shadow_preview",
            "synthetic_memory",
            "not_authoritative",
            "canonical_state_not_mutated",
            "requires_human_review",
        ),
    )


def _shadow_battle_report_lines(
    *,
    entries: Sequence[AiSandboxShadowMemoryEntry],
    plan: AiSandboxShadowPreviewPlan,
    stop_reason: AiSandboxShadowPreviewStopReason,
) -> tuple[AiSandboxBattleReportLine, ...]:
    if stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP:
        return (
            AiSandboxBattleReportLine(
                round_index=1,
                speaker="System",
                text=(
                    "Shadow Round 1 · System：shadow dry-run safety_stop；"
                    "原始 shadow memory 已隐藏，未写入权威状态，requires human review。"
                ),
                visibility=AiSandboxVisibility.SYSTEM,
                tags=("shadow", "dry_run", "not_authoritative", "safety_stop"),
            ),
        )
    lines = [
        AiSandboxBattleReportLine(
            round_index=1,
            speaker="System",
            text=(
                "Shadow Round 1 · System：shadow preview drift warning："
                "这些内容基于 synthetic memory，不代表 canonical state 已推进，"
                "未写入权威状态。"
            ),
            visibility=AiSandboxVisibility.SYSTEM,
            tags=("shadow", "synthetic_memory", "drift", "not_authoritative"),
        )
    ]
    for entry in entries:
        speaker = _speaker_for(entry=entry, plan=plan)
        lines.append(
            AiSandboxBattleReportLine(
                round_index=entry.round_index,
                speaker=speaker,
                text=(
                    f"Shadow Round {entry.round_index} · {speaker}：shadow dry-run，"
                    "synthetic memory，requires human review，未写入权威状态："
                    f"{entry.summary}"
                    + (f"（动作：{entry.action_label}）" if entry.action_label else "")
                ),
                visibility=_read_model_visibility(entry.visibility),
                tags=(
                    "shadow",
                    "dry_run",
                    "synthetic_memory",
                    "not_authoritative",
                    "requires_human_review",
                    stop_reason.value,
                ),
            )
        )
    if stop_reason in {
        AiSandboxShadowPreviewStopReason.REPEATED_ACTION_LOOP,
        AiSandboxShadowPreviewStopReason.COMBAT_OR_SAN_REQUIRED,
    }:
        lines.append(
            AiSandboxBattleReportLine(
                round_index=entries[-1].round_index if entries else 1,
                speaker="System",
                text=(
                    f"Shadow Round {entries[-1].round_index if entries else 1} · System："
                    f"shadow dry-run stop={stop_reason.value}；未写入权威状态，"
                    "需要人工审核后才能进入真实推进。"
                ),
                visibility=AiSandboxVisibility.SYSTEM,
                tags=("shadow", "dry_run", "not_authoritative", stop_reason.value),
            )
        )
    return tuple(lines)


def _metadata_for(
    *,
    plan: AiSandboxShadowPreviewPlan,
    memory_entries: Sequence[AiSandboxShadowMemoryEntry],
    warnings: Sequence[str],
) -> JsonObject:
    return {
        "mode": _SHADOW_MODE,
        "session_id": plan.request.session_id,
        "scenario_title": plan.request.scenario_title,
        "scene_label": plan.request.scene_label,
        "base_state_version": plan.request.base_state_version,
        "all_rounds_use_same_base_state_version": all(
            round_plan.base_state_version == plan.request.base_state_version
            for round_plan in plan.rounds
        ),
        "max_rounds": plan.request.max_rounds,
        "round_count": len(plan.rounds),
        "memory_entry_count": len(memory_entries),
        "shadow_preview": True,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review": True,
        "warnings": list(dict.fromkeys(warnings)),
        "memory_entry_ids": [entry.entry_id for entry in memory_entries],
        "source_proposal_fingerprints": [
            entry.source_proposal_fingerprint
            for entry in memory_entries
            if entry.source_proposal_fingerprint
        ],
        "source_visible_summary_fingerprints": [
            entry.source_visible_summary_fingerprint
            for entry in memory_entries
            if entry.source_visible_summary_fingerprint
        ],
    }


def _replace_battle_report_lines(
    *,
    read_model: AiSandboxRunReadModel,
    battle_report_lines: tuple[AiSandboxBattleReportLine, ...],
    mode: str,
    safety_flags: tuple[str, ...],
) -> AiSandboxRunReadModel:
    return AiSandboxRunReadModel(
        session_id=read_model.session_id,
        scenario_title=read_model.scenario_title,
        mode=mode,
        state_version=read_model.state_version,
        rounds=read_model.rounds,
        can_continue=False,
        stop_reason=read_model.stop_reason,
        generated_at=read_model.generated_at,
        safety_flags=safety_flags,
        battle_report_lines=battle_report_lines,
    )


def _read_model_stop_reason(
    stop_reason: AiSandboxShadowPreviewStopReason,
) -> AiSandboxStopReason:
    if stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP:
        return AiSandboxStopReason.SAFETY_STOP
    if stop_reason == AiSandboxShadowPreviewStopReason.PROVIDER_ERROR:
        return AiSandboxStopReason.PROVIDER_ERROR
    if stop_reason == AiSandboxShadowPreviewStopReason.VALIDATION_REJECTED:
        return AiSandboxStopReason.VALIDATION_REJECTED
    if stop_reason == AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED:
        return AiSandboxStopReason.PHASE_LIMIT_REACHED
    return AiSandboxStopReason.MANUAL_REVIEW_REQUIRED


def _safety_flags_from_warnings(warnings: Sequence[str]) -> tuple[str, ...]:
    return tuple(
        warning
        for warning in warnings
        if warning
        in {
            "shadow_memory_not_authoritative_false",
            "canonical_event_id_rejected",
            "raw_or_secret_marker_rejected",
            "direct_execution_marker_rejected",
            "secret_boundary_violation",
        }
    )


def _entry_sort_key(entry: AiSandboxShadowMemoryEntry) -> tuple[int, int, str]:
    return (entry.round_index, _actor_order(entry), entry.entry_id)


def _actor_order(entry: AiSandboxShadowMemoryEntry) -> int:
    if entry.role == AiSandboxActorRole.KEEPER:
        return 0
    if entry.actor_id:
        digits = "".join(ch for ch in entry.actor_id if ch.isdigit())
        if digits:
            return int(digits)
    return 99


def _display_name_for(
    *,
    entry: AiSandboxShadowMemoryEntry,
    plan: AiSandboxShadowPreviewPlan,
) -> str | None:
    for actor in plan.actors_in_order:
        if actor.actor_id == entry.actor_id:
            return actor.display_name
    if entry.role == AiSandboxActorRole.KEEPER:
        return "Keeper"
    return entry.actor_id


def _speaker_for(
    *,
    entry: AiSandboxShadowMemoryEntry,
    plan: AiSandboxShadowPreviewPlan,
) -> str:
    if entry.role == AiSandboxActorRole.KEEPER:
        return "Keeper"
    display_name = _display_name_for(entry=entry, plan=plan) or entry.actor_id or "unknown"
    return f"调查员 {display_name}"


def _read_model_role(role: AiSandboxActorRole) -> ReadModelActorRole:
    if role == AiSandboxActorRole.KEEPER:
        return ReadModelActorRole.KEEPER
    return ReadModelActorRole.PLAYER


def _read_model_visibility(
    visibility: AiSandboxShadowMemoryVisibility,
) -> AiSandboxVisibility:
    if visibility == AiSandboxShadowMemoryVisibility.KEEPER_ONLY:
        return AiSandboxVisibility.KEEPER
    if visibility == AiSandboxShadowMemoryVisibility.ACTOR_PRIVATE:
        return AiSandboxVisibility.PLAYER
    if visibility == AiSandboxShadowMemoryVisibility.SYSTEM:
        return AiSandboxVisibility.SYSTEM
    return AiSandboxVisibility.PUBLIC


def _contains_raw_or_secret_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
            "source_index",
            "typed_relation_group",
            "coverage",
        )
    )


def _contains_kp_only_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "kp_only",
            "keeper_only",
            "keeper_operator_turn_snapshot",
        )
    )


def _contains_direct_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "execute_directly",
            "authoritative_apply",
            "mutate_state",
            "auto_approve",
            "auto approve",
            "canonical_state_mutated=true",
        )
    )


def _contains_repeated_loop_marker(value: str) -> bool:
    return "repeated_action_loop" in value or "repeat loop" in value


def _contains_combat_or_san_marker(value: str) -> bool:
    return any(marker in value for marker in ("combat", "san check", "sanity", "san "))
