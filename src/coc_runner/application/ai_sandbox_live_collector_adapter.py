from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_dry_run_collector import AiSandboxDryRunCollector
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientResult,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveDryRunStatus,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "keeper_operator_turn_snapshot",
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
_REJECTED_DRY_RUN_STATUS_CODES = {
    AiSandboxLiveDryRunStatus.PROVIDER_ERROR: "provider_error",
    AiSandboxLiveDryRunStatus.TIMEOUT: "timeout",
    AiSandboxLiveDryRunStatus.VALIDATION_REJECTED: "validation_rejected",
    AiSandboxLiveDryRunStatus.SAFETY_STOP: "safety_stop",
}


class AiSandboxLiveCollectorViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxLiveCollectorViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxLiveCollectorViolationSeverity = (
        AiSandboxLiveCollectorViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxLiveCollectorValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxLiveCollectorViolation, ...]
    warnings: tuple[AiSandboxLiveCollectorViolation, ...] = ()
    policy_decision: str = "reject"

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxLiveCollectorInput:
    session_id: str
    actor_id: str
    role: AiSandboxActorRole | str
    round_index: int
    dry_run_status: AiSandboxLiveDryRunStatus | str
    sanitized_result: Mapping[str, Any]
    provider_error_code: str | None = None
    state_version: int | None = None
    context_fingerprint: str | None = None
    summary_fingerprint: str | None = None
    synthetic_memory_fingerprint: str | None = None
    elapsed_ms: int | None = None
    proposal_fingerprint: str | None = None

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        actor_id: str,
        role: AiSandboxActorRole | str,
        round_index: int,
        dry_run_status: AiSandboxLiveDryRunStatus | str,
        sanitized_result: Mapping[str, Any],
        provider_error_code: str | None = None,
        state_version: int | None = None,
        context_fingerprint: str | None = None,
        summary_fingerprint: str | None = None,
        synthetic_memory_fingerprint: str | None = None,
        elapsed_ms: int | None = None,
        proposal_fingerprint: str | None = None,
    ) -> "AiSandboxLiveCollectorInput":
        return cls(
            session_id=_normalize_text(session_id),
            actor_id=_normalize_text(actor_id),
            role=role,
            round_index=int(round_index),
            dry_run_status=dry_run_status,
            sanitized_result=sanitized_result,
            provider_error_code=_normalize_optional_text(provider_error_code),
            state_version=state_version,
            context_fingerprint=_normalize_optional_text(context_fingerprint),
            summary_fingerprint=_normalize_optional_text(summary_fingerprint),
            synthetic_memory_fingerprint=_normalize_optional_text(
                synthetic_memory_fingerprint
            ),
            elapsed_ms=elapsed_ms,
            proposal_fingerprint=_normalize_optional_text(proposal_fingerprint),
        )

    @classmethod
    def from_dry_run_result(
        cls,
        result: AiSandboxLiveDryRunClientResult,
        *,
        session_id: str,
        actor_id: str,
        role: AiSandboxActorRole | str,
        round_index: int,
    ) -> "AiSandboxLiveCollectorInput":
        return cls.build(
            session_id=session_id,
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            dry_run_status=result.status,
            sanitized_result=result.sanitized_result,
            provider_error_code=result.provider_error_code,
            state_version=result.state_version,
            context_fingerprint=result.context_fingerprint,
            summary_fingerprint=result.summary_fingerprint,
            synthetic_memory_fingerprint=result.synthetic_memory_fingerprint,
            elapsed_ms=result.elapsed_ms,
            proposal_fingerprint=result.proposal_fingerprint,
        )


@dataclass(frozen=True)
class AiSandboxLiveCollectorResult:
    status: AiSandboxLiveDryRunStatus
    validation: AiSandboxLiveCollectorValidationResult
    collected_proposal: AiSandboxLiveCollectedProposal | None = None
    provider_error_code: str | None = None
    elapsed_ms: int | None = None
    proposal_fingerprint: str | None = None
    state_version: int | None = None
    context_fingerprint: str | None = None
    summary_fingerprint: str | None = None
    synthetic_memory_fingerprint: str | None = None
    canonical_state_mutated: bool = False
    not_authoritative: bool = True
    requires_human_review: bool = True
    log_metadata: Mapping[str, Any] | None = None

    @property
    def is_collected(self) -> bool:
        return self.status == AiSandboxLiveDryRunStatus.COMPLETED and self.collected_proposal is not None

    def to_log_metadata(self) -> JsonObject:
        return {
            "status": self.status.value,
            "provider_error_code": self.provider_error_code,
            "elapsed_ms": self.elapsed_ms,
            "proposal_fingerprint": self.proposal_fingerprint,
            "proposal_kind": (self.log_metadata or {}).get("proposal_kind"),
            "validation_status": (self.log_metadata or {}).get("validation_status"),
            "session_id": (self.log_metadata or {}).get("session_id"),
            "actor_id": (self.log_metadata or {}).get("actor_id"),
            "role": (self.log_metadata or {}).get("role"),
            "round_index": (self.log_metadata or {}).get("round_index"),
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "summary_fingerprint": self.summary_fingerprint,
            "synthetic_memory_fingerprint": self.synthetic_memory_fingerprint,
            "canonical_state_mutated": self.canonical_state_mutated,
            "not_authoritative": self.not_authoritative,
            "requires_human_review": self.requires_human_review,
            "warning_codes": tuple((self.log_metadata or {}).get("warning_codes", ())),
            "violation_codes": tuple(
                error.code for error in self.validation.errors
            ),
        }


class AiSandboxLiveCollectorPolicy:
    def validate_input(
        self,
        request: AiSandboxLiveCollectorInput,
    ) -> AiSandboxLiveCollectorValidationResult:
        errors: list[AiSandboxLiveCollectorViolation] = []
        role = _coerce_role_or_none(request.role)
        status = _coerce_status_or_none(request.dry_run_status)

        if not request.session_id:
            errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
        if not request.actor_id:
            errors.append(_error("missing_actor_id", "actor_id is required.", "actor_id"))
        if role is None:
            errors.append(_error("invalid_role", "role must be keeper or player.", "role"))
        if request.round_index < 1:
            errors.append(_error("invalid_round_index", "round_index must be at least 1.", "round_index"))
        if status is None:
            errors.append(
                _error(
                    "invalid_dry_run_status",
                    "dry_run_status must be a known live dry-run status.",
                    "dry_run_status",
                )
            )
        elif status != AiSandboxLiveDryRunStatus.COMPLETED:
            errors.append(
                _error(
                    _REJECTED_DRY_RUN_STATUS_CODES.get(status, "dry_run_not_completed"),
                    "Collector only accepts completed sanitized dry-run results.",
                    "dry_run_status",
                )
            )
        if not isinstance(request.sanitized_result, Mapping):
            errors.append(
                _error(
                    "missing_sanitized_result",
                    "sanitized_result must be a mapping.",
                    "sanitized_result",
                )
            )
        if request.state_version is None:
            errors.append(_error("missing_state_version", "state_version is required.", "state_version"))
        if not request.context_fingerprint:
            errors.append(
                _error(
                    "missing_context_fingerprint",
                    "context_fingerprint is required.",
                    "context_fingerprint",
                )
            )
        if not request.summary_fingerprint:
            errors.append(
                _error(
                    "missing_visible_summary_fingerprint",
                    "summary_fingerprint is required.",
                    "summary_fingerprint",
                )
            )
        if not request.synthetic_memory_fingerprint:
            errors.append(
                _error(
                    "missing_synthetic_memory_fingerprint",
                    "synthetic_memory_fingerprint is required.",
                    "synthetic_memory_fingerprint",
                )
            )

        if isinstance(request.sanitized_result, Mapping):
            errors.extend(_essential_response_shape_violations(request.sanitized_result))
            errors.extend(_scan_value_for_markers(request.sanitized_result, field="sanitized_result"))
            errors.extend(_canonical_mutation_violations(request.sanitized_result))

        if errors:
            status_for_result = status or AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
            if any(error.code in {"safety_marker_rejected", "direct_mutation_marker_rejected", "table_loop_marker_rejected"} for error in errors):
                status_for_result = AiSandboxLiveDryRunStatus.SAFETY_STOP
            return AiSandboxLiveCollectorValidationResult(
                is_valid=False,
                errors=tuple(errors),
                policy_decision=status_for_result.value,
            )

        return AiSandboxLiveCollectorValidationResult(
            is_valid=True,
            errors=(),
            warnings=(
                AiSandboxLiveCollectorViolation(
                    code="metadata_only_collection",
                    message=(
                        "Collector adapter emits proposal metadata only and "
                        "does not enqueue review or mutate canonical state."
                    ),
                    severity=AiSandboxLiveCollectorViolationSeverity.WARNING,
                ),
            ),
            policy_decision="allow_live_collector_input",
        )


class AiSandboxLiveCollectorAdapter:
    def __init__(
        self,
        *,
        policy: AiSandboxLiveCollectorPolicy | None = None,
        collector: AiSandboxDryRunCollector | None = None,
    ) -> None:
        self._policy = policy or AiSandboxLiveCollectorPolicy()
        self._collector = collector or AiSandboxDryRunCollector()

    def collect(
        self,
        request: AiSandboxLiveCollectorInput,
    ) -> AiSandboxLiveCollectorResult:
        validation = self._policy.validate_input(request)
        if not validation.is_valid:
            return _result(
                request=request,
                status=_result_status_from_validation(request, validation),
                validation=validation,
                collected_proposal=None,
            )

        dry_run_result = _collector_payload(request)
        collected = self._collector.collect_turn(
            dry_run_result,
            round_index=request.round_index,
            turn_index=1,
            display_name=request.actor_id,
        )
        turn = collected.turn
        proposal_fingerprint = _proposal_fingerprint(request, turn)
        warning_codes = tuple((*turn.warnings, *(issue.code for issue in collected.issues)))
        proposal = AiSandboxLiveCollectedProposal(
            actor_id=request.actor_id,
            role=_coerce_role(request.role),
            round_index=request.round_index,
            summary=turn.summary,
            action_label=turn.action_label,
            rationale_summary=turn.rationale,
            proposal_fingerprint=proposal_fingerprint,
            validation_status=turn.validation_status,
            warnings=warning_codes,
        )
        return _result(
            request=request,
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            validation=validation,
            collected_proposal=proposal,
            proposal_fingerprint=proposal_fingerprint,
            proposal_kind=turn.proposal_kind,
            validation_status=turn.validation_status,
            warning_codes=warning_codes,
        )


def _collector_payload(request: AiSandboxLiveCollectorInput) -> JsonObject:
    payload = dict(request.sanitized_result)
    payload.setdefault("session_id", request.session_id)
    payload.setdefault("actor_id", request.actor_id)
    payload.setdefault("role", _coerce_role(request.role).value)
    payload.setdefault("state_version_before", request.state_version)
    payload.setdefault("state_version_after", request.state_version)
    payload.setdefault("canonical_state_mutated", False)
    payload.setdefault("summary_fingerprint", request.summary_fingerprint)
    trace = dict(_mapping(payload.get("trace")))
    trace.setdefault("result_status", "dry_run_valid")
    trace.setdefault("context_fingerprint", request.context_fingerprint)
    trace.setdefault("visible_summary_fingerprint", request.summary_fingerprint)
    trace.setdefault("proposal_fingerprint", request.proposal_fingerprint)
    payload["trace"] = trace
    return payload


def _canonical_mutation_violations(
    payload: Mapping[str, Any],
) -> tuple[AiSandboxLiveCollectorViolation, ...]:
    errors: list[AiSandboxLiveCollectorViolation] = []
    trace = _mapping(payload.get("trace"))
    if payload.get("canonical_state_mutated") is True or trace.get("canonical_state_mutated") is True:
        errors.append(
            _error(
                "canonical_state_mutated",
                "Collector input cannot claim canonical state mutation.",
                "canonical_state_mutated",
            )
        )

    before = _first_int(
        payload.get("state_version_before"),
        trace.get("state_version_before"),
        payload.get("state_version"),
    )
    after = _first_int(
        payload.get("state_version_after"),
        trace.get("state_version_after"),
        payload.get("state_version"),
    )
    if before is not None and after is not None and before != after:
        errors.append(
            _error(
                "state_version_changed",
                "Collector input cannot advance state_version.",
                "state_version_after",
            )
        )

    for field in (
        "draft_count_delta",
        "reviewed_count_delta",
        "authoritative_count_delta",
        "draft_actions_added",
        "reviewed_actions_added",
        "authoritative_actions_added",
    ):
        value = payload.get(field)
        if isinstance(value, int) and value != 0:
            errors.append(
                _error(
                    "db_count_changed",
                    "Collector input cannot report draft/review/authoritative count changes.",
                    field,
                )
            )
    return tuple(errors)


def _essential_response_shape_violations(
    payload: Mapping[str, Any],
) -> tuple[AiSandboxLiveCollectorViolation, ...]:
    errors: list[AiSandboxLiveCollectorViolation] = []
    proposal = _mapping(payload.get("proposal"))
    validation = _mapping(payload.get("validation"))
    trace = _mapping(payload.get("trace"))

    if not proposal:
        errors.append(
            _error(
                "missing_proposal",
                "Sanitized dry-run result must include proposal metadata.",
                "proposal",
            )
        )
    if not validation:
        errors.append(
            _error(
                "missing_validation",
                "Sanitized dry-run result must include validation metadata.",
                "validation",
            )
        )
    elif validation.get("is_valid") is not True:
        errors.append(
            _error(
                "validation_rejected",
                "Sanitized dry-run validation must be valid before collection.",
                "validation.is_valid",
            )
        )
    if not trace:
        errors.append(
            _error(
                "missing_trace",
                "Sanitized dry-run result must include trace metadata.",
                "trace",
            )
        )

    if "canonical_state_mutated" not in payload and "canonical_state_mutated" not in trace:
        errors.append(
            _error(
                "missing_canonical_state_mutated",
                "Sanitized dry-run result must state canonical_state_mutated=false.",
                "canonical_state_mutated",
            )
        )
    if (
        payload.get("state_version_before") is None
        and trace.get("state_version_before") is None
        and payload.get("state_version") is None
    ):
        errors.append(
            _error(
                "missing_state_version_before",
                "Sanitized dry-run result must include state_version_before.",
                "state_version_before",
            )
        )
    if (
        payload.get("state_version_after") is None
        and trace.get("state_version_after") is None
        and payload.get("state_version") is None
    ):
        errors.append(
            _error(
                "missing_state_version_after",
                "Sanitized dry-run result must include state_version_after.",
                "state_version_after",
            )
        )
    if not _first_text(trace.get("context_fingerprint"), payload.get("context_fingerprint")):
        errors.append(
            _error(
                "missing_trace_context_fingerprint",
                "Sanitized dry-run trace must include context_fingerprint.",
                "trace.context_fingerprint",
            )
        )
    return tuple(errors)


def _proposal_fingerprint(
    request: AiSandboxLiveCollectorInput,
    turn: Any,
) -> str:
    for value in (
        request.proposal_fingerprint,
        _mapping(request.sanitized_result.get("proposal")).get("fingerprint"),
        _mapping(request.sanitized_result.get("trace")).get("proposal_fingerprint"),
        request.sanitized_result.get("proposal_fingerprint"),
    ):
        text = _normalize_text(value)
        if text:
            return text
    return _stable_fingerprint(
        {
            "actor_id": request.actor_id,
            "role": _coerce_role(request.role).value,
            "round_index": request.round_index,
            "state_version": request.state_version,
            "context_fingerprint": request.context_fingerprint,
            "summary_fingerprint": request.summary_fingerprint,
            "synthetic_memory_fingerprint": request.synthetic_memory_fingerprint,
            "proposal_kind": turn.proposal_kind,
            "summary": turn.summary,
            "action_label": turn.action_label,
            "rationale_summary": turn.rationale,
        }
    )


def _result(
    *,
    request: AiSandboxLiveCollectorInput,
    status: AiSandboxLiveDryRunStatus,
    validation: AiSandboxLiveCollectorValidationResult,
    collected_proposal: AiSandboxLiveCollectedProposal | None,
    proposal_fingerprint: str | None = None,
    proposal_kind: str | None = None,
    validation_status: str | None = None,
    warning_codes: tuple[str, ...] = (),
) -> AiSandboxLiveCollectorResult:
    return AiSandboxLiveCollectorResult(
        status=status,
        validation=validation,
        collected_proposal=collected_proposal,
        provider_error_code=request.provider_error_code,
        elapsed_ms=request.elapsed_ms,
        proposal_fingerprint=proposal_fingerprint,
        state_version=request.state_version,
        context_fingerprint=request.context_fingerprint,
        summary_fingerprint=request.summary_fingerprint,
        synthetic_memory_fingerprint=request.synthetic_memory_fingerprint,
        canonical_state_mutated=False,
        not_authoritative=True,
        requires_human_review=True,
        log_metadata={
            "session_id": request.session_id,
            "actor_id": request.actor_id,
            "role": _role_value_or_empty(request.role),
            "round_index": request.round_index,
            "proposal_kind": proposal_kind,
            "validation_status": validation_status,
            "warning_codes": warning_codes,
        },
    )


def _result_status_from_validation(
    request: AiSandboxLiveCollectorInput,
    validation: AiSandboxLiveCollectorValidationResult,
) -> AiSandboxLiveDryRunStatus:
    if any(
        error.code in {"safety_marker_rejected", "direct_mutation_marker_rejected", "table_loop_marker_rejected"}
        for error in validation.errors
    ):
        return AiSandboxLiveDryRunStatus.SAFETY_STOP
    status = _coerce_status_or_none(request.dry_run_status)
    if status in {
        AiSandboxLiveDryRunStatus.PROVIDER_ERROR,
        AiSandboxLiveDryRunStatus.TIMEOUT,
        AiSandboxLiveDryRunStatus.SAFETY_STOP,
    }:
        return status
    return AiSandboxLiveDryRunStatus.VALIDATION_REJECTED


def _scan_value_for_markers(
    value: Any,
    *,
    field: str,
) -> tuple[AiSandboxLiveCollectorViolation, ...]:
    for path, text in _iter_text(value, root=field):
        lowered = _strip_safe_boundary_phrases(text.casefold())
        if any(marker in lowered for marker in _RAW_OR_SECRET_MARKERS):
            return (
                _error(
                    "safety_marker_rejected",
                    "Collector input contains raw, secret, or private markers.",
                    field,
                ),
            )
        if any(marker in lowered for marker in _DIRECT_OR_AUTONOMOUS_MARKERS):
            return (
                _error(
                    "direct_mutation_marker_rejected",
                    "Collector input contains direct mutation, approve, or autonomous markers.",
                    field,
                ),
            )
        if any(marker in lowered for marker in _TABLE_LOOP_MARKERS):
            return (
                _error(
                    "table_loop_marker_rejected",
                    "Collector input contains table-loop markers.",
                    field,
                ),
            )
    return ()


def _strip_safe_boundary_phrases(value: str) -> str:
    normalized = value
    for phrase in _SAFE_BOUNDARY_PHRASES:
        normalized = normalized.replace(phrase, "")
    return normalized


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


def _stable_fingerprint(value: Any) -> str:
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]


def _coerce_status_or_none(value: AiSandboxLiveDryRunStatus | str) -> AiSandboxLiveDryRunStatus | None:
    if isinstance(value, AiSandboxLiveDryRunStatus):
        return value
    if isinstance(value, str):
        try:
            return AiSandboxLiveDryRunStatus(value)
        except ValueError:
            return None
    return None


def _coerce_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    role = _coerce_role_or_none(value)
    if role is None:
        raise ValueError("role must be keeper or player")
    return role


def _coerce_role_or_none(value: Any) -> AiSandboxActorRole | None:
    if isinstance(value, AiSandboxActorRole):
        return value
    if isinstance(value, str):
        try:
            return AiSandboxActorRole(value)
        except ValueError:
            return None
    return None


def _role_value_or_empty(value: Any) -> str:
    role = _coerce_role_or_none(value)
    return role.value if role else ""


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _first_int(*values: Any) -> int | None:
    for value in values:
        if isinstance(value, int):
            return value
    return None


def _first_text(*values: Any) -> str:
    for value in values:
        text = _normalize_text(value)
        if text:
            return text
    return ""


def _normalize_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _normalize_optional_text(value: Any) -> str | None:
    text = _normalize_text(value)
    return text or None


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxLiveCollectorViolation:
    return AiSandboxLiveCollectorViolation(
        code=code,
        message=message,
        field=field,
    )
