from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from coc_runner.application.ai_provider_contracts import AiTableRole, JsonObject
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_visible_summary import AiVisibleSummary
from coc_runner.application.ai_visible_summary_builder import (
    AiVisibleSummaryBuilder,
    AiVisibleSummaryContextLike,
)


MAX_VISIBLE_SUMMARY_ADAPTER_METADATA_ITEMS = 16
MAX_VISIBLE_SUMMARY_ADAPTER_METADATA_VALUE_LENGTH = 240

_VISIBLE_SUMMARY_STALE = "visible_summary_stale"
_SECRET_BOUNDARY_VIOLATION = "secret_boundary_violation"

_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "source_index",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "chain-of-thought",
    "tool_call",
)
_PLAYER_SECRET_MARKERS = (
    "keeper_operator_turn_snapshot",
    "keeper_only_text",
    "keeper-only synthetic memory",
    "hidden_clue",
    "hidden clue",
    "hidden_marker",
)
_DIRECT_OR_AUTONOMOUS_MARKERS = (
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "approve_immediately",
    "approve immediately",
    "auto_approve",
    "auto approve enabled",
    "table-loop",
    "table_loop",
    "table loop",
    "autonomous",
)


class AiSandboxLiveVisibleSummaryViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxLiveVisibleSummaryViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxLiveVisibleSummaryViolationSeverity = (
        AiSandboxLiveVisibleSummaryViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxLiveVisibleSummaryValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxLiveVisibleSummaryViolation, ...]
    warnings: tuple[AiSandboxLiveVisibleSummaryViolation, ...] = ()
    policy_decision: str = "reject"

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxLiveSyntheticMemoryDigestRef:
    memory_fingerprint: str
    visible_public_count: int
    keeper_only_count: int
    actor_private_count: int
    character_count: int
    budget_remaining: int
    drift_risk_level: str
    log_metadata: Mapping[str, str] | None = None

    @classmethod
    def from_live_digest(
        cls,
        digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> "AiSandboxLiveSyntheticMemoryDigestRef":
        return cls(
            memory_fingerprint=digest.memory_fingerprint,
            visible_public_count=digest.visible_public_count,
            keeper_only_count=digest.keeper_only_count,
            actor_private_count=digest.actor_private_count,
            character_count=digest.character_count,
            budget_remaining=digest.budget_remaining,
            drift_risk_level=digest.drift_risk_level,
            log_metadata=digest.log_metadata,
        )

    def to_log_metadata(self) -> JsonObject:
        return {
            "memory_fingerprint": self.memory_fingerprint,
            "visible_public_count": self.visible_public_count,
            "keeper_only_count": self.keeper_only_count,
            "actor_private_count": self.actor_private_count,
            "character_count": self.character_count,
            "budget_remaining": self.budget_remaining,
            "drift_risk_level": self.drift_risk_level,
            "metadata": _normalize_metadata(self.log_metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxLiveVisibleSummaryInput:
    session_id: str
    actor_id: str
    role: AiSandboxActorRole | AiTableRole | str
    round_index: int
    base_state_version: int
    context_like: AiVisibleSummaryContextLike | None
    synthetic_memory_digest: (
        AiSandboxLiveSyntheticMemoryDigestRef | AiSandboxLiveSyntheticMemoryDigest | None
    )
    expected_context_fingerprint: str | None = None

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        actor_id: str,
        role: AiSandboxActorRole | AiTableRole | str,
        round_index: int,
        base_state_version: int,
        context_like: AiVisibleSummaryContextLike | None,
        synthetic_memory_digest: (
            AiSandboxLiveSyntheticMemoryDigestRef
            | AiSandboxLiveSyntheticMemoryDigest
            | None
        ),
        expected_context_fingerprint: str | None = None,
    ) -> "AiSandboxLiveVisibleSummaryInput":
        return cls(
            session_id=_normalize_text(session_id),
            actor_id=_normalize_text(actor_id),
            role=role,
            round_index=int(round_index),
            base_state_version=int(base_state_version),
            context_like=context_like,
            synthetic_memory_digest=synthetic_memory_digest,
            expected_context_fingerprint=_normalize_optional_text(
                expected_context_fingerprint
            ),
        )


@dataclass(frozen=True)
class AiSandboxLiveVisibleSummaryExportResult:
    ok: bool
    visible_summary_ref: AiSandboxLiveVisibleSummaryRef | None
    validation: AiSandboxLiveVisibleSummaryValidationResult
    summary: AiVisibleSummary | None = None
    source_scope: tuple[str, ...] = ()
    length: int = 0

    def to_log_metadata(self) -> JsonObject:
        if self.visible_summary_ref is None or self.summary is None:
            return {
                "ok": self.ok,
                "policy_decision": self.validation.policy_decision,
                "error_codes": [error.code for error in self.validation.errors],
            }
        return {
            "ok": self.ok,
            "session_id": (self.visible_summary_ref.log_metadata or {}).get(
                "session_id",
                "",
            ),
            "actor_id": self.visible_summary_ref.actor_id,
            "role": self.visible_summary_ref.role.value,
            "round_index": self.visible_summary_ref.round_index,
            "state_version": self.visible_summary_ref.state_version,
            "context_fingerprint": self.visible_summary_ref.context_fingerprint,
            "summary_fingerprint": self.visible_summary_ref.summary_fingerprint,
            "synthetic_memory_fingerprint": (
                self.visible_summary_ref.synthetic_memory_fingerprint
            ),
            "source_scope": list(self.source_scope),
            "length": self.length,
            "policy_decision": self.validation.policy_decision,
            "warning_codes": [warning.code for warning in self.validation.warnings],
        }

    def to_shim_visible_summary_payload(self) -> JsonObject:
        if self.summary is None or self.visible_summary_ref is None:
            return {
                "ok": False,
                "errors": [error.to_payload() for error in self.validation.errors],
            }
        payload = self.summary.to_prompt_payload()
        payload.update(
            {
                "session_id": (
                    self.visible_summary_ref.log_metadata or {}
                ).get("session_id", ""),
                "round_index": self.visible_summary_ref.round_index,
                "synthetic_memory_fingerprint": (
                    self.visible_summary_ref.synthetic_memory_fingerprint
                ),
                "source_scope": list(self.source_scope),
            }
        )
        return payload


class AiSandboxLiveVisibleSummaryContextInput(Protocol):
    role: AiTableRole | str
    actor_id: str | None
    state_version: int
    fingerprint: str
    context_payload: Mapping[str, Any]


class AiSandboxLiveVisibleSummaryPolicy:
    def validate_input(
        self,
        request: AiSandboxLiveVisibleSummaryInput,
    ) -> AiSandboxLiveVisibleSummaryValidationResult:
        errors: list[AiSandboxLiveVisibleSummaryViolation] = []
        role = _coerce_actor_role_or_none(request.role)

        if not request.session_id:
            errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
        if not request.actor_id:
            errors.append(_error("missing_actor_id", "actor_id is required.", "actor_id"))
        if role is None:
            errors.append(_error("invalid_role", "role must be keeper or player.", "role"))
        if request.round_index < 1:
            errors.append(
                _error("invalid_round_index", "round_index must be at least 1.", "round_index")
            )
        if request.base_state_version < 0:
            errors.append(
                _error(
                    "invalid_base_state_version",
                    "base_state_version must be non-negative.",
                    "base_state_version",
                )
            )
        if request.context_like is None:
            errors.append(
                _error("missing_context_like", "context_like is required.", "context_like")
            )
        digest = _coerce_digest_ref(request.synthetic_memory_digest)
        if digest is None or not digest.memory_fingerprint:
            errors.append(
                _error(
                    "missing_synthetic_memory_fingerprint",
                    "synthetic memory fingerprint is required.",
                    "synthetic_memory_digest",
                )
            )

        if request.context_like is not None and role is not None:
            errors.extend(_validate_context(request, role))
        if digest is not None and role is not None:
            errors.extend(_validate_digest(digest, role))

        if errors:
            return AiSandboxLiveVisibleSummaryValidationResult(
                is_valid=False,
                errors=tuple(errors),
                policy_decision="reject",
            )
        return AiSandboxLiveVisibleSummaryValidationResult(
            is_valid=True,
            errors=(),
            warnings=(
                AiSandboxLiveVisibleSummaryViolation(
                    code="visible_summary_live_adapter_scaffold",
                    message=(
                        "Visible summary adapter exports role-scoped metadata only; "
                        "it does not call providers or mutate canonical state."
                    ),
                    severity=AiSandboxLiveVisibleSummaryViolationSeverity.WARNING,
                ),
            ),
            policy_decision="allow_visible_summary_adapter_input",
        )


class AiSandboxLiveVisibleSummaryAdapter:
    def __init__(
        self,
        *,
        builder: AiVisibleSummaryBuilder | None = None,
        policy: AiSandboxLiveVisibleSummaryPolicy | None = None,
    ) -> None:
        self._builder = builder or AiVisibleSummaryBuilder()
        self._policy = policy or AiSandboxLiveVisibleSummaryPolicy()

    def export_visible_summary(
        self,
        request: AiSandboxLiveVisibleSummaryInput,
    ) -> AiSandboxLiveVisibleSummaryExportResult:
        input_validation = self._policy.validate_input(request)
        if not input_validation.is_valid or request.context_like is None:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=input_validation,
            )

        build_result = self._builder.build_from_context(request.context_like)
        if not build_result.is_valid or build_result.summary is None:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=_invalid_from_builder_errors(build_result.errors),
            )

        summary = build_result.summary
        context_fingerprint = _context_fingerprint(request.context_like)
        freshness = summary.assert_fresh_for(
            request.base_state_version,
            context_fingerprint,
        )
        if not freshness.is_valid:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=_stale_result(
                    expected_state_version=request.base_state_version,
                    actual_state_version=summary.state_version,
                    expected_context_fingerprint=context_fingerprint,
                    actual_context_fingerprint=summary.context_fingerprint,
                ),
            )

        output_scan_errors = _scan_summary_payload(
            summary=summary,
            role=_coerce_actor_role(request.role),
        )
        if output_scan_errors:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=AiSandboxLiveVisibleSummaryValidationResult(
                    is_valid=False,
                    errors=tuple(output_scan_errors),
                    policy_decision="reject_output_boundary",
                ),
            )

        digest = _coerce_digest_ref(request.synthetic_memory_digest)
        if digest is None:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=AiSandboxLiveVisibleSummaryValidationResult(
                    is_valid=False,
                    errors=(
                        _error(
                            "missing_synthetic_memory_fingerprint",
                            "synthetic memory fingerprint is required.",
                            "synthetic_memory_digest",
                        ),
                    ),
                    policy_decision="reject",
                ),
            )

        role = _coerce_actor_role(request.role)
        ref = AiSandboxLiveVisibleSummaryRef(
            actor_id=request.actor_id,
            role=role,
            round_index=request.round_index,
            state_version=summary.state_version,
            context_fingerprint=summary.context_fingerprint,
            summary_fingerprint=summary.summary_fingerprint,
            synthetic_memory_fingerprint=digest.memory_fingerprint,
            log_metadata=_build_log_metadata(
                request=request,
                summary=summary,
                digest=digest,
            ),
        )
        return AiSandboxLiveVisibleSummaryExportResult(
            ok=True,
            visible_summary_ref=ref,
            validation=input_validation,
            summary=summary,
            source_scope=summary.source_scope,
            length=len(summary.summary_text),
        )


def _validate_context(
    request: AiSandboxLiveVisibleSummaryInput,
    role: AiSandboxActorRole,
) -> tuple[AiSandboxLiveVisibleSummaryViolation, ...]:
    errors: list[AiSandboxLiveVisibleSummaryViolation] = []
    context = request.context_like
    if context is None:
        return ()

    context_role = _coerce_actor_role_or_none(getattr(context, "role", None))
    if context_role != role:
        errors.append(_error("context_role_mismatch", "context role mismatch.", "role"))

    context_actor_id = _normalize_optional_text(getattr(context, "actor_id", None))
    if role == AiSandboxActorRole.PLAYER and context_actor_id != request.actor_id:
        errors.append(
            _error("actor_mismatch", "player context actor_id mismatch.", "actor_id")
        )
    if (
        role == AiSandboxActorRole.KEEPER
        and context_actor_id is not None
        and context_actor_id != request.actor_id
    ):
        errors.append(_error("actor_mismatch", "keeper context actor_id mismatch.", "actor_id"))

    state_version = getattr(context, "state_version", None)
    if state_version != request.base_state_version:
        errors.append(
            _error(
                _VISIBLE_SUMMARY_STALE,
                "context state_version does not match base_state_version.",
                "state_version",
            )
        )

    fingerprint = _context_fingerprint(context)
    if not fingerprint:
        errors.append(
            _error(
                "missing_context_fingerprint",
                "context fingerprint is required.",
                "context_fingerprint",
            )
        )
    if (
        request.expected_context_fingerprint is not None
        and fingerprint != request.expected_context_fingerprint
    ):
        errors.append(
            _error(
                _VISIBLE_SUMMARY_STALE,
                "context fingerprint does not match expected_context_fingerprint.",
                "context_fingerprint",
            )
        )

    payload = getattr(context, "context_payload", {})
    errors.extend(_scan_value_for_markers(payload, role=role, field="context_payload"))
    return tuple(errors)


def _validate_digest(
    digest: AiSandboxLiveSyntheticMemoryDigestRef,
    role: AiSandboxActorRole,
) -> tuple[AiSandboxLiveVisibleSummaryViolation, ...]:
    errors = list(
        _scan_value_for_markers(
            digest.to_log_metadata(),
            role=role,
            field="synthetic_memory_digest",
        )
    )
    if digest.character_count < 0 or digest.budget_remaining < 0:
        errors.append(
            _error(
                "invalid_synthetic_memory_digest",
                "synthetic memory digest counts must be non-negative.",
                "synthetic_memory_digest",
            )
        )
    return tuple(errors)


def _scan_summary_payload(
    *,
    summary: AiVisibleSummary,
    role: AiSandboxActorRole,
) -> tuple[AiSandboxLiveVisibleSummaryViolation, ...]:
    return tuple(
        _scan_value_for_markers(
            summary.to_prompt_payload(),
            role=role,
            field="visible_summary",
        )
    )


def _scan_value_for_markers(
    value: Any,
    *,
    role: AiSandboxActorRole,
    field: str,
) -> tuple[AiSandboxLiveVisibleSummaryViolation, ...]:
    for path, text in _iter_text(value, root=field):
        lowered = text.casefold()
        if any(marker in lowered for marker in _RAW_OR_SECRET_MARKERS):
            return (
                _error(
                    _SECRET_BOUNDARY_VIOLATION,
                    "Visible summary adapter input contains a raw or secret marker.",
                    path,
                ),
            )
        if role == AiSandboxActorRole.PLAYER and any(
            marker in lowered for marker in _PLAYER_SECRET_MARKERS
        ):
            return (
                _error(
                    _SECRET_BOUNDARY_VIOLATION,
                    "Player visible summary input contains Keeper-only or hidden markers.",
                    path,
                ),
            )
        if any(marker in lowered for marker in _DIRECT_OR_AUTONOMOUS_MARKERS):
            return (
                _error(
                    "direct_mutation_marker_rejected",
                    "Visible summary adapter input cannot request direct mutation.",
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


def _build_log_metadata(
    *,
    request: AiSandboxLiveVisibleSummaryInput,
    summary: AiVisibleSummary,
    digest: AiSandboxLiveSyntheticMemoryDigestRef,
) -> Mapping[str, str]:
    return {
        "session_id": request.session_id,
        "actor_id": request.actor_id,
        "role": _coerce_actor_role(request.role).value,
        "round_index": str(request.round_index),
        "state_version": str(summary.state_version),
        "context_fingerprint": summary.context_fingerprint,
        "summary_fingerprint": summary.summary_fingerprint,
        "synthetic_memory_fingerprint": digest.memory_fingerprint,
        "source_scope": ",".join(summary.source_scope),
        "summary_length": str(len(summary.summary_text)),
        "visible_public_count": str(digest.visible_public_count),
        "keeper_only_count": str(digest.keeper_only_count),
        "actor_private_count": str(digest.actor_private_count),
        "budget_remaining": str(digest.budget_remaining),
        "drift_risk_level": digest.drift_risk_level,
    }


def _invalid_from_builder_errors(errors: Sequence[Any]) -> AiSandboxLiveVisibleSummaryValidationResult:
    mapped = tuple(
        AiSandboxLiveVisibleSummaryViolation(
            code=getattr(error, "code", "visible_summary_build_rejected"),
            message="Visible summary builder rejected the context.",
            field=getattr(error, "field", None),
        )
        for error in errors
    )
    return AiSandboxLiveVisibleSummaryValidationResult(
        is_valid=False,
        errors=mapped
        or (
            _error(
                "visible_summary_build_rejected",
                "Visible summary builder rejected the context.",
                None,
            ),
        ),
        policy_decision="reject_builder_output",
    )


def _stale_result(
    *,
    expected_state_version: int,
    actual_state_version: int,
    expected_context_fingerprint: str,
    actual_context_fingerprint: str,
) -> AiSandboxLiveVisibleSummaryValidationResult:
    return AiSandboxLiveVisibleSummaryValidationResult(
        is_valid=False,
        errors=(
            _error(
                _VISIBLE_SUMMARY_STALE,
                "visible summary freshness check failed.",
                "visible_summary",
            ),
        ),
        warnings=(
            AiSandboxLiveVisibleSummaryViolation(
                code="visible_summary_stale_metadata",
                message=(
                    "Expected and actual state/fingerprint metadata are recorded "
                    "without raw context."
                ),
                field="visible_summary",
                severity=AiSandboxLiveVisibleSummaryViolationSeverity.WARNING,
            ),
        ),
        policy_decision="reject_stale_visible_summary",
    )


def _coerce_digest_ref(
    value: AiSandboxLiveSyntheticMemoryDigestRef | AiSandboxLiveSyntheticMemoryDigest | None,
) -> AiSandboxLiveSyntheticMemoryDigestRef | None:
    if value is None:
        return None
    if isinstance(value, AiSandboxLiveSyntheticMemoryDigestRef):
        return value
    if isinstance(value, AiSandboxLiveSyntheticMemoryDigest):
        return AiSandboxLiveSyntheticMemoryDigestRef.from_live_digest(value)
    return None


def _context_fingerprint(context: Any) -> str:
    value = getattr(context, "fingerprint", None)
    return _normalize_text(value)


def _coerce_actor_role(value: AiSandboxActorRole | AiTableRole | str) -> AiSandboxActorRole:
    role = _coerce_actor_role_or_none(value)
    if role is None:
        raise ValueError("role must be keeper or player")
    return role


def _coerce_actor_role_or_none(value: Any) -> AiSandboxActorRole | None:
    if isinstance(value, AiSandboxActorRole):
        return value
    if isinstance(value, AiTableRole):
        return AiSandboxActorRole(value.value)
    if isinstance(value, str):
        try:
            return AiSandboxActorRole(value)
        except ValueError:
            return None
    return None


def _normalize_metadata(value: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, raw_value in value.items():
        clean_key = _normalize_text(key)[:MAX_VISIBLE_SUMMARY_ADAPTER_METADATA_VALUE_LENGTH]
        if not clean_key:
            continue
        normalized[clean_key] = _normalize_text(raw_value)[
            :MAX_VISIBLE_SUMMARY_ADAPTER_METADATA_VALUE_LENGTH
        ]
        if len(normalized) >= MAX_VISIBLE_SUMMARY_ADAPTER_METADATA_ITEMS:
            break
    return normalized


def _normalize_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _normalize_optional_text(value: Any) -> str | None:
    text = _normalize_text(value)
    return text or None


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxLiveVisibleSummaryViolation:
    return AiSandboxLiveVisibleSummaryViolation(
        code=code,
        message=message,
        field=field,
    )
