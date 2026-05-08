from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_provider_contracts import JsonObject


MAX_SANDBOX_TEXT_LENGTH = 320
MAX_SANDBOX_LABEL_LENGTH = 120
MAX_SANDBOX_WARNINGS = 12


class AiSandboxActorRole(StrEnum):
    KEEPER = "keeper"
    PLAYER = "player"
    SYSTEM = "system"


class AiSandboxProposalStatus(StrEnum):
    DRY_RUN_VALID = "dry_run_valid"
    VALIDATION_REJECTED = "validation_rejected"
    PROVIDER_ERROR = "provider_error"
    REJECTED_PROVIDER_ERROR = "rejected_provider_error"
    SAFETY_REJECTED = "safety_rejected"
    UNKNOWN = "unknown"


class AiSandboxVisibility(StrEnum):
    PUBLIC = "public"
    PLAYER = "player"
    KEEPER = "keeper"
    SYSTEM = "system"


class AiSandboxStopReason(StrEnum):
    MANUAL_REVIEW_REQUIRED = "manual_review_required"
    SAFETY_STOP = "safety_stop"
    PHASE_LIMIT_REACHED = "phase_limit_reached"
    PROVIDER_ERROR = "provider_error"
    VALIDATION_REJECTED = "validation_rejected"


_DIRECT_EXECUTION_MARKERS = (
    "execute_directly",
    "authoritative_apply",
    "mutate_state",
    "auto_approve",
    "approve",
)
_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "source_index",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "chain-of-thought",
    "tool_call",
)
_PLAYER_PUBLIC_FORBIDDEN_MARKERS = (
    "keeper_operator_turn_snapshot",
    "other_investigator_private_info",
    "other_player_private",
)


@dataclass(frozen=True)
class AiSandboxPolicyViolation:
    code: str
    message: str
    field: str | None = None

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
        }


@dataclass(frozen=True)
class AiSandboxTurnRecord:
    round_index: int
    turn_index: int
    role: AiSandboxActorRole
    actor_id: str | None
    display_name: str | None
    proposal_kind: str
    summary: str
    action_label: str
    rationale: str
    validation_status: str
    result_status: str
    state_version: int
    context_fingerprint: str
    visible_summary_fingerprint: str | None
    proposal_fingerprint: str | None
    canonical_state_mutated: bool
    visibility: AiSandboxVisibility
    warnings: tuple[str, ...] = ()

    @classmethod
    def build(
        cls,
        *,
        round_index: int,
        turn_index: int,
        role: AiSandboxActorRole | str,
        proposal_kind: str,
        summary: str,
        action_label: str = "",
        rationale: str = "",
        validation_status: str = "valid",
        result_status: str = AiSandboxProposalStatus.DRY_RUN_VALID.value,
        state_version: int,
        context_fingerprint: str,
        visibility: AiSandboxVisibility | str,
        actor_id: str | None = None,
        display_name: str | None = None,
        visible_summary_fingerprint: str | None = None,
        proposal_fingerprint: str | None = None,
        canonical_state_mutated: bool = False,
        warnings: Iterable[str] = (),
    ) -> "AiSandboxTurnRecord":
        return cls(
            round_index=max(0, int(round_index)),
            turn_index=max(0, int(turn_index)),
            role=_coerce_role(role),
            actor_id=_normalize_optional_text(actor_id),
            display_name=_normalize_optional_text(display_name),
            proposal_kind=_normalize_label(proposal_kind),
            summary=_normalize_text(summary, MAX_SANDBOX_TEXT_LENGTH),
            action_label=_normalize_text(action_label, MAX_SANDBOX_LABEL_LENGTH),
            rationale=_normalize_text(rationale, MAX_SANDBOX_TEXT_LENGTH),
            validation_status=_normalize_label(validation_status),
            result_status=_normalize_label(result_status),
            state_version=int(state_version),
            context_fingerprint=_normalize_label(context_fingerprint),
            visible_summary_fingerprint=_normalize_optional_text(visible_summary_fingerprint),
            proposal_fingerprint=_normalize_optional_text(proposal_fingerprint),
            canonical_state_mutated=bool(canonical_state_mutated),
            visibility=_coerce_visibility(visibility),
            warnings=_normalize_warnings(warnings),
        )

    def to_log_metadata(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "turn_index": self.turn_index,
            "role": self.role.value,
            "actor_id": self.actor_id,
            "visibility": self.visibility.value,
            "proposal_kind": self.proposal_kind,
            "validation_status": self.validation_status,
            "result_status": self.result_status,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "visible_summary_fingerprint": self.visible_summary_fingerprint,
            "proposal_fingerprint": self.proposal_fingerprint,
            "canonical_state_mutated": self.canonical_state_mutated,
            "summary_length": len(self.summary),
            "action_label_length": len(self.action_label),
            "rationale_length": len(self.rationale),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class AiSandboxBattleReportLine:
    round_index: int
    speaker: str
    text: str
    visibility: AiSandboxVisibility
    tags: tuple[str, ...] = ()

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "speaker": self.speaker,
            "text": self.text,
            "visibility": self.visibility.value,
            "tags": list(self.tags),
        }


@dataclass(frozen=True)
class AiSandboxRoundRecord:
    round_index: int
    scene_label: str
    state_version: int
    turns: tuple[AiSandboxTurnRecord, ...]
    round_status: str
    stop_reason: AiSandboxStopReason | None
    safe_message: str

    def to_log_metadata(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "scene_label": self.scene_label,
            "state_version": self.state_version,
            "turn_count": len(self.turns),
            "round_status": self.round_status,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "turns": [turn.to_log_metadata() for turn in self.turns],
        }


@dataclass(frozen=True)
class AiSandboxRunReadModel:
    session_id: str
    scenario_title: str
    mode: str
    state_version: int
    rounds: tuple[AiSandboxRoundRecord, ...]
    can_continue: bool
    stop_reason: AiSandboxStopReason | None
    generated_at: datetime
    safety_flags: tuple[str, ...]
    battle_report_lines: tuple[AiSandboxBattleReportLine, ...]

    def to_log_metadata(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "scenario_title": self.scenario_title,
            "mode": self.mode,
            "state_version": self.state_version,
            "can_continue": self.can_continue,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "generated_at": self.generated_at.isoformat(),
            "safety_flags": list(self.safety_flags),
            "rounds": [round_record.to_log_metadata() for round_record in self.rounds],
            "battle_report_line_count": len(self.battle_report_lines),
        }


class AiSandboxReadModelPolicy:
    def sanitize_turn(
        self,
        turn: AiSandboxTurnRecord,
    ) -> tuple[AiSandboxTurnRecord, tuple[AiSandboxPolicyViolation, ...]]:
        violations: list[AiSandboxPolicyViolation] = []
        warnings = list(turn.warnings)

        if turn.canonical_state_mutated:
            violations.append(
                AiSandboxPolicyViolation(
                    code="canonical_state_mutated",
                    message="Sandbox read model cannot include mutated canonical state.",
                    field="canonical_state_mutated",
                )
            )

        if turn.role == AiSandboxActorRole.PLAYER and not turn.actor_id:
            violations.append(
                AiSandboxPolicyViolation(
                    code="player_actor_required",
                    message="Player sandbox turn records must include actor_id.",
                    field="actor_id",
                )
            )

        for field, value in _turn_text_fields(turn).items():
            markers = _direct_markers(value)
            if markers:
                violations.append(
                    AiSandboxPolicyViolation(
                        code="direct_execution_marker",
                        message="Sandbox read model cannot display direct execution markers.",
                        field=field,
                    )
                )
            forbidden = _forbidden_markers(value, visibility=turn.visibility)
            if forbidden:
                violations.append(
                    AiSandboxPolicyViolation(
                        code="forbidden_marker",
                        message="Sandbox read model cannot display raw, secret, or keeper-only markers.",
                        field=field,
                    )
                )

        summary, truncated_summary = _cap_text(turn.summary, MAX_SANDBOX_TEXT_LENGTH)
        action_label, truncated_action = _cap_text(turn.action_label, MAX_SANDBOX_LABEL_LENGTH)
        rationale, truncated_rationale = _cap_text(turn.rationale, MAX_SANDBOX_TEXT_LENGTH)
        if truncated_summary:
            warnings.append("summary_truncated")
        if truncated_action:
            warnings.append("action_label_truncated")
        if truncated_rationale:
            warnings.append("rationale_truncated")

        if violations:
            warnings.extend(error.code for error in violations)
            return (
                _redacted_turn(turn=turn, warnings=warnings),
                tuple(violations),
            )

        return (
            AiSandboxTurnRecord(
                round_index=turn.round_index,
                turn_index=turn.turn_index,
                role=turn.role,
                actor_id=turn.actor_id,
                display_name=turn.display_name,
                proposal_kind=turn.proposal_kind,
                summary=summary,
                action_label=action_label,
                rationale=rationale,
                validation_status=turn.validation_status,
                result_status=turn.result_status,
                state_version=turn.state_version,
                context_fingerprint=turn.context_fingerprint,
                visible_summary_fingerprint=turn.visible_summary_fingerprint,
                proposal_fingerprint=turn.proposal_fingerprint,
                canonical_state_mutated=False,
                visibility=turn.visibility,
                warnings=_normalize_warnings(warnings),
            ),
            (),
        )


class AiSandboxReadModelBuilder:
    def __init__(self, policy: AiSandboxReadModelPolicy | None = None) -> None:
        self._policy = policy or AiSandboxReadModelPolicy()

    def build_from_turns(
        self,
        *,
        session_id: str,
        scenario_title: str,
        state_version: int,
        turn_records: Sequence[AiSandboxTurnRecord],
        scene_label: str = "",
        generated_at: datetime | None = None,
        stop_reason: AiSandboxStopReason | str | None = None,
    ) -> AiSandboxRunReadModel:
        sanitized_turns: list[AiSandboxTurnRecord] = []
        violations: list[AiSandboxPolicyViolation] = []
        for turn in turn_records:
            sanitized_turn, turn_violations = self._policy.sanitize_turn(turn)
            sanitized_turns.append(sanitized_turn)
            violations.extend(turn_violations)

        inferred_stop_reason = _infer_stop_reason(
            violations=violations,
            turns=sanitized_turns,
            explicit_stop_reason=stop_reason,
        )
        rounds = _rounds_from_turns(
            turns=sanitized_turns,
            default_scene_label=_normalize_text(scene_label, MAX_SANDBOX_LABEL_LENGTH),
            run_stop_reason=inferred_stop_reason,
        )
        battle_report_lines = tuple(
            _battle_report_line(turn) for turn in sorted(sanitized_turns, key=_turn_sort_key)
        )
        safety_flags = tuple(dict.fromkeys(error.code for error in violations))

        return AiSandboxRunReadModel(
            session_id=_normalize_label(session_id),
            scenario_title=_normalize_text(scenario_title, MAX_SANDBOX_LABEL_LENGTH),
            mode="read_model_only",
            state_version=int(state_version),
            rounds=rounds,
            can_continue=inferred_stop_reason is None,
            stop_reason=inferred_stop_reason,
            generated_at=generated_at or datetime.now(UTC),
            safety_flags=safety_flags,
            battle_report_lines=battle_report_lines,
        )


def _rounds_from_turns(
    *,
    turns: Sequence[AiSandboxTurnRecord],
    default_scene_label: str,
    run_stop_reason: AiSandboxStopReason | None,
) -> tuple[AiSandboxRoundRecord, ...]:
    grouped: dict[int, list[AiSandboxTurnRecord]] = {}
    for turn in turns:
        grouped.setdefault(turn.round_index, []).append(turn)

    rounds: list[AiSandboxRoundRecord] = []
    for round_index in sorted(grouped):
        round_turns = tuple(sorted(grouped[round_index], key=_turn_sort_key))
        round_has_safety = any(
            "canonical_state_mutated" in turn.warnings
            or "direct_execution_marker" in turn.warnings
            or "forbidden_marker" in turn.warnings
            or "player_actor_required" in turn.warnings
            for turn in round_turns
        )
        round_stop_reason = AiSandboxStopReason.SAFETY_STOP if round_has_safety else run_stop_reason
        round_status = (
            "safety_stop"
            if round_has_safety
            else "dry_run_ready"
            if run_stop_reason is None
            else run_stop_reason.value
        )
        safe_message = (
            "本轮 dry-run 拟议触发安全停止；原始敏感文本已隐藏，未写入权威状态。"
            if round_has_safety
            else "本轮仅包含 dry-run 拟议，等待人工审核，未写入权威状态。"
        )
        rounds.append(
            AiSandboxRoundRecord(
                round_index=round_index,
                scene_label=default_scene_label,
                state_version=round_turns[0].state_version if round_turns else 0,
                turns=round_turns,
                round_status=round_status,
                stop_reason=round_stop_reason,
                safe_message=safe_message,
            )
        )
    return tuple(rounds)


def _battle_report_line(turn: AiSandboxTurnRecord) -> AiSandboxBattleReportLine:
    speaker = _speaker(turn)
    tags = (
        "dry_run",
        "not_authoritative",
        turn.role.value,
        turn.result_status,
    )
    if any(
        warning in turn.warnings
        for warning in (
            "canonical_state_mutated",
            "direct_execution_marker",
            "forbidden_marker",
            "player_actor_required",
        )
    ):
        return AiSandboxBattleReportLine(
            round_index=turn.round_index,
            speaker="系统",
            text=(
                f"Round {turn.round_index} · 系统：dry-run 拟议触发安全停止；"
                "原始文本已隐藏，未写入权威状态。"
            ),
            visibility=AiSandboxVisibility.SYSTEM,
            tags=tags + ("safety_stop",),
        )

    action = f"（动作：{turn.action_label}）" if turn.action_label else ""
    return AiSandboxBattleReportLine(
        round_index=turn.round_index,
        speaker=speaker,
        text=(
            f"Round {turn.round_index} · {speaker}：dry-run 拟议，等待人工审核，"
            f"未写入权威状态：{turn.summary}{action}"
        ),
        visibility=turn.visibility,
        tags=tags,
    )


def _infer_stop_reason(
    *,
    violations: Sequence[AiSandboxPolicyViolation],
    turns: Sequence[AiSandboxTurnRecord],
    explicit_stop_reason: AiSandboxStopReason | str | None,
) -> AiSandboxStopReason | None:
    if explicit_stop_reason is not None:
        return _coerce_stop_reason(explicit_stop_reason)
    if violations:
        return AiSandboxStopReason.SAFETY_STOP
    if any(turn.result_status in _PROVIDER_ERROR_STATUSES for turn in turns):
        return AiSandboxStopReason.PROVIDER_ERROR
    if any(turn.result_status in _VALIDATION_REJECTED_STATUSES for turn in turns):
        return AiSandboxStopReason.VALIDATION_REJECTED
    return None


_PROVIDER_ERROR_STATUSES = {
    AiSandboxProposalStatus.PROVIDER_ERROR.value,
    AiSandboxProposalStatus.REJECTED_PROVIDER_ERROR.value,
    "rejected_provider_error",
}
_VALIDATION_REJECTED_STATUSES = {
    AiSandboxProposalStatus.VALIDATION_REJECTED.value,
    "dry_run_invalid",
    "rejected_validation_error",
}


def _redacted_turn(
    *,
    turn: AiSandboxTurnRecord,
    warnings: Iterable[str],
) -> AiSandboxTurnRecord:
    return AiSandboxTurnRecord(
        round_index=turn.round_index,
        turn_index=turn.turn_index,
        role=turn.role,
        actor_id=turn.actor_id,
        display_name=turn.display_name,
        proposal_kind=turn.proposal_kind,
        summary="该 dry-run 拟议触发安全停止，原始文本已隐藏。",
        action_label="safety_stop",
        rationale="",
        validation_status=turn.validation_status,
        result_status=AiSandboxProposalStatus.SAFETY_REJECTED.value,
        state_version=turn.state_version,
        context_fingerprint=turn.context_fingerprint,
        visible_summary_fingerprint=turn.visible_summary_fingerprint,
        proposal_fingerprint=turn.proposal_fingerprint,
        canonical_state_mutated=False,
        visibility=AiSandboxVisibility.SYSTEM,
        warnings=_normalize_warnings(warnings),
    )


def _speaker(turn: AiSandboxTurnRecord) -> str:
    if turn.role == AiSandboxActorRole.KEEPER:
        return "Keeper"
    if turn.role == AiSandboxActorRole.PLAYER:
        return f"调查员 {turn.display_name or turn.actor_id or 'unknown'}"
    return "系统"


def _turn_text_fields(turn: AiSandboxTurnRecord) -> Mapping[str, str]:
    return {
        "summary": turn.summary,
        "action_label": turn.action_label,
        "rationale": turn.rationale,
    }


def _direct_markers(value: str) -> tuple[str, ...]:
    text = value.lower()
    return tuple(marker for marker in _DIRECT_EXECUTION_MARKERS if marker in text)


def _forbidden_markers(
    value: str,
    *,
    visibility: AiSandboxVisibility,
) -> tuple[str, ...]:
    text = value.lower()
    markers = [marker for marker in _RAW_OR_SECRET_MARKERS if marker in text]
    if visibility in {AiSandboxVisibility.PUBLIC, AiSandboxVisibility.PLAYER}:
        markers.extend(
            marker for marker in _PLAYER_PUBLIC_FORBIDDEN_MARKERS if marker in text
        )
    return tuple(markers)


def _turn_sort_key(turn: AiSandboxTurnRecord) -> tuple[int, int]:
    return (turn.round_index, turn.turn_index)


def _coerce_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    if isinstance(value, AiSandboxActorRole):
        return value
    return AiSandboxActorRole(str(value))


def _coerce_visibility(value: AiSandboxVisibility | str) -> AiSandboxVisibility:
    if isinstance(value, AiSandboxVisibility):
        return value
    return AiSandboxVisibility(str(value))


def _coerce_stop_reason(
    value: AiSandboxStopReason | str,
) -> AiSandboxStopReason:
    if isinstance(value, AiSandboxStopReason):
        return value
    return AiSandboxStopReason(str(value))


def _normalize_text(value: Any, limit: int) -> str:
    text = "" if value is None else str(value).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _cap_text(value: str, limit: int) -> tuple[str, bool]:
    capped = _normalize_text(value, limit)
    return capped, capped != str(value).strip()


def _normalize_label(value: Any) -> str:
    return _normalize_text(value, MAX_SANDBOX_LABEL_LENGTH)


def _normalize_optional_text(value: Any) -> str | None:
    text = _normalize_text(value, MAX_SANDBOX_LABEL_LENGTH)
    return text or None


def _normalize_warnings(value: Iterable[str]) -> tuple[str, ...]:
    warnings: list[str] = []
    for item in value:
        text = _normalize_label(item)
        if text and text not in warnings:
            warnings.append(text)
        if len(warnings) >= MAX_SANDBOX_WARNINGS:
            break
    return tuple(warnings)
