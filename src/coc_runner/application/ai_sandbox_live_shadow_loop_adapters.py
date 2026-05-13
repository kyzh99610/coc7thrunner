from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

MAX_LIVE_SHADOW_LABEL_LENGTH = 160
MAX_LIVE_SHADOW_METADATA_ITEMS = 12
MAX_LIVE_SHADOW_METADATA_VALUE_LENGTH = 240
MAX_LIVE_SHADOW_PLAYERS = 4
MAX_LIVE_SHADOW_ROUNDS = 2
MIN_LIVE_SHADOW_TIMEOUT_SECONDS = 1
MAX_LIVE_SHADOW_TIMEOUT_SECONDS = 120
DEFAULT_LIVE_SHADOW_TIMEOUT_SECONDS = 15
DEFAULT_LIVE_SHADOW_OUTPUT_DIR = "build-artifacts/ai-sandbox-live-shadow-loop"


class AiSandboxLiveDryRunStatus(StrEnum):
    COMPLETED = "completed"
    PROVIDER_ERROR = "provider_error"
    TIMEOUT = "timeout"
    VALIDATION_REJECTED = "validation_rejected"
    SAFETY_STOP = "safety_stop"


class AiSandboxLiveShadowLoopViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxLiveShadowLoopViolationSeverity = (
        AiSandboxLiveShadowLoopViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxLiveShadowLoopViolation, ...]
    warnings: tuple[AiSandboxLiveShadowLoopViolation, ...]
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxLiveShadowLoopRequest:
    db_url: str
    session_id: str
    scenario_title: str
    scene_label: str
    base_state_version: int
    keeper_actor_id: str
    player_actor_ids: tuple[str, ...]
    max_rounds: int
    base_url: str
    timeout_seconds: int = DEFAULT_LIVE_SHADOW_TIMEOUT_SECONDS
    output_dir: str = DEFAULT_LIVE_SHADOW_OUTPUT_DIR
    shadow_preview_ack: bool = False
    drift_warning_ack: bool = False
    allow_localhost_provider: bool = False
    dry_run_only: bool = True
    no_auto_approve: bool = True
    no_table_loop: bool = True
    no_review_enqueue: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        db_url: str,
        session_id: str,
        scenario_title: str,
        scene_label: str = "",
        base_state_version: int,
        keeper_actor_id: str,
        player_actor_ids: Sequence[str],
        max_rounds: int,
        base_url: str,
        timeout_seconds: int = DEFAULT_LIVE_SHADOW_TIMEOUT_SECONDS,
        output_dir: str = DEFAULT_LIVE_SHADOW_OUTPUT_DIR,
        shadow_preview_ack: bool = False,
        drift_warning_ack: bool = False,
        allow_localhost_provider: bool = False,
        dry_run_only: bool = True,
        no_auto_approve: bool = True,
        no_table_loop: bool = True,
        no_review_enqueue: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxLiveShadowLoopRequest":
        return cls(
            db_url=_normalize_required_text(db_url, MAX_LIVE_SHADOW_METADATA_VALUE_LENGTH),
            session_id=_normalize_required_text(session_id, MAX_LIVE_SHADOW_LABEL_LENGTH),
            scenario_title=_normalize_required_text(
                scenario_title,
                MAX_LIVE_SHADOW_LABEL_LENGTH,
            ),
            scene_label=_normalize_required_text(scene_label, MAX_LIVE_SHADOW_LABEL_LENGTH),
            base_state_version=int(base_state_version),
            keeper_actor_id=_normalize_required_text(
                keeper_actor_id,
                MAX_LIVE_SHADOW_LABEL_LENGTH,
            ),
            player_actor_ids=tuple(
                _normalize_required_text(actor_id, MAX_LIVE_SHADOW_LABEL_LENGTH)
                for actor_id in player_actor_ids
            ),
            max_rounds=int(max_rounds),
            base_url=_normalize_required_text(
                base_url,
                MAX_LIVE_SHADOW_METADATA_VALUE_LENGTH,
            ),
            timeout_seconds=int(timeout_seconds),
            output_dir=_normalize_required_text(
                output_dir,
                MAX_LIVE_SHADOW_METADATA_VALUE_LENGTH,
            ),
            shadow_preview_ack=bool(shadow_preview_ack),
            drift_warning_ack=bool(drift_warning_ack),
            allow_localhost_provider=bool(allow_localhost_provider),
            dry_run_only=bool(dry_run_only),
            no_auto_approve=bool(no_auto_approve),
            no_table_loop=bool(no_table_loop),
            no_review_enqueue=bool(no_review_enqueue),
            metadata=_normalize_metadata(metadata or {}),
        )

    @property
    def actor_order(self) -> tuple[str, ...]:
        return (self.keeper_actor_id, *self.player_actor_ids)


@dataclass(frozen=True)
class AiSandboxLiveContextRef:
    session_id: str
    actor_id: str
    role: AiSandboxActorRole
    base_state_version: int
    context_fingerprint: str
    state_version: int
    log_metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxLiveVisibleSummaryRef:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    state_version: int
    context_fingerprint: str
    summary_fingerprint: str
    synthetic_memory_fingerprint: str
    log_metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxLiveDryRunRequest:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    base_url: str
    timeout_seconds: int
    visible_summary_fingerprint: str
    synthetic_memory_fingerprint: str
    dry_run_only: bool = True
    no_auto_approve: bool = True
    no_table_loop: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "dry_run_only", True)
        object.__setattr__(self, "no_auto_approve", True)
        object.__setattr__(self, "no_table_loop", True)


@dataclass(frozen=True)
class AiSandboxLiveDryRunResult:
    status: AiSandboxLiveDryRunStatus
    sanitized_result: Mapping[str, Any]
    provider_error_code: str | None = None
    elapsed_ms: int | None = None
    proposal_fingerprint: str | None = None


@dataclass(frozen=True)
class AiSandboxLiveCollectedProposal:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    summary: str
    action_label: str
    rationale_summary: str
    proposal_fingerprint: str
    validation_status: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiSandboxLiveSyntheticMemoryDigest:
    memory_fingerprint: str
    visible_public_count: int
    keeper_only_count: int
    actor_private_count: int
    character_count: int
    budget_remaining: int
    drift_risk_level: str
    log_metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxLiveDbProbeSnapshot:
    state_version: int
    draft_count: int
    reviewed_count: int
    authoritative_count: int
    fingerprint: str

    def unchanged_from(self, previous: "AiSandboxLiveDbProbeSnapshot") -> bool:
        return self == previous

    def to_payload(self) -> JsonObject:
        return {
            "state_version": self.state_version,
            "draft_count": self.draft_count,
            "reviewed_count": self.reviewed_count,
            "authoritative_count": self.authoritative_count,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class AiSandboxLiveArtifactWritePlan:
    output_dir: str
    read_model_json_path: str
    markdown_path: str
    html_path: str
    run_summary_path: str
    smoke_placeholder_path: str

    @classmethod
    def planned_for(cls, output_dir: str) -> "AiSandboxLiveArtifactWritePlan":
        normalized = _normalize_output_dir(output_dir)
        return cls(
            output_dir=normalized,
            read_model_json_path=f"{normalized}/live-shadow-loop-read-model.json",
            markdown_path=f"{normalized}/live-shadow-loop-preview.md",
            html_path=f"{normalized}/live-shadow-loop-report.html",
            run_summary_path=f"{normalized}/live-shadow-loop-run-summary.md",
            smoke_placeholder_path=f"{normalized}/live-shadow-loop-smoke-placeholder.json",
        )


@dataclass(frozen=True)
class AiSandboxLiveSafetyScanResult:
    is_safe: bool
    violation_codes: tuple[str, ...]
    marker_counts: Mapping[str, int]
    sanitized_summary: str


@runtime_checkable
class AiSandboxLiveContextLoaderAdapter(Protocol):
    def load_context(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
    ) -> AiSandboxLiveContextRef:
        ...


@runtime_checkable
class AiSandboxLiveVisibleSummaryAdapter(Protocol):
    def build_visible_summary(
        self,
        *,
        context: AiSandboxLiveContextRef,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryRef:
        ...


@runtime_checkable
class AiSandboxLiveDryRunClientAdapter(Protocol):
    def run_dry_run(
        self,
        *,
        request: AiSandboxLiveDryRunRequest,
    ) -> AiSandboxLiveDryRunResult:
        ...


@runtime_checkable
class AiSandboxLiveDryRunCollectorAdapter(Protocol):
    def collect(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: Mapping[str, Any],
    ) -> AiSandboxLiveCollectedProposal:
        ...


@runtime_checkable
class AiSandboxLiveSyntheticMemoryAdapter(Protocol):
    def digest_for_actor(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        ...

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        ...


@runtime_checkable
class AiSandboxLiveDbProbeAdapter(Protocol):
    def snapshot(self, *, session_id: str) -> AiSandboxLiveDbProbeSnapshot:
        ...


@runtime_checkable
class AiSandboxLiveArtifactWriterAdapter(Protocol):
    def plan_artifacts(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
    ) -> AiSandboxLiveArtifactWritePlan:
        ...


@runtime_checkable
class AiSandboxLiveSafetyScannerAdapter(Protocol):
    def scan_text(self, *, text: str, field: str) -> AiSandboxLiveSafetyScanResult:
        ...


class AiSandboxLiveShadowLoopPolicy:
    def validate_request(
        self,
        request: AiSandboxLiveShadowLoopRequest,
    ) -> AiSandboxLiveShadowLoopValidationResult:
        errors: list[AiSandboxLiveShadowLoopViolation] = []
        _validate_required_fields(request, errors)
        _validate_actor_policy(request, errors)
        _validate_round_policy(request, errors)
        _validate_base_url(request, errors)
        _validate_output_dir(request, errors)
        _validate_boolean_guards(request, errors)
        _validate_marker_fields(request, errors)
        warnings = (
            _warning(
                "live_shadow_loop_dev_only",
                "Live shadow loop adapters are dev-only contracts, not production runtime.",
            ),
            _warning(
                "synthetic_memory_may_drift",
                "Synthetic memory may drift from canonical state.",
            ),
            _warning(
                "review_required_for_progression",
                "Human review is required before real progression.",
            ),
        )
        if errors:
            return AiSandboxLiveShadowLoopValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=warnings,
                policy_decision="reject",
            )
        return AiSandboxLiveShadowLoopValidationResult(
            is_valid=True,
            errors=(),
            warnings=warnings,
            policy_decision="allow_live_adapter_contract",
        )


def _validate_required_fields(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    if not request.db_url:
        errors.append(_error("missing_db_url", "db_url is required.", "db_url"))
    if not request.session_id:
        errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
    if not request.keeper_actor_id:
        errors.append(
            _error("missing_keeper", "keeper_actor_id is required.", "keeper_actor_id")
        )
    if request.base_state_version < 0:
        errors.append(
            _error(
                "invalid_base_state_version",
                "base_state_version must be greater than or equal to zero.",
                "base_state_version",
            )
        )


def _validate_actor_policy(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    player_count = len(request.player_actor_ids)
    if player_count < 1 or player_count > MAX_LIVE_SHADOW_PLAYERS:
        errors.append(
            _error(
                "invalid_player_count",
                f"player_actor_ids must contain 1-{MAX_LIVE_SHADOW_PLAYERS} players.",
                "player_actor_ids",
            )
        )
    actor_ids = [request.keeper_actor_id, *request.player_actor_ids]
    if len(actor_ids) != len(set(actor_ids)):
        errors.append(_error("duplicate_actor_id", "Actor ids must be unique.", "actors"))


def _validate_round_policy(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    if request.max_rounds <= 0 or request.max_rounds > MAX_LIVE_SHADOW_ROUNDS:
        errors.append(
            _error(
                "invalid_max_rounds",
                f"max_rounds must be between 1 and {MAX_LIVE_SHADOW_ROUNDS}.",
                "max_rounds",
            )
        )
    if (
        request.timeout_seconds < MIN_LIVE_SHADOW_TIMEOUT_SECONDS
        or request.timeout_seconds > MAX_LIVE_SHADOW_TIMEOUT_SECONDS
    ):
        errors.append(
            _error(
                "invalid_timeout_seconds",
                "timeout_seconds must be between 1 and 120.",
                "timeout_seconds",
            )
        )


def _validate_base_url(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    if not request.base_url:
        errors.append(
            _error(
                "non_localhost_base_url",
                "base_url is required and must point to localhost.",
                "base_url",
            )
        )
        return
    parsed = urlparse(request.base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        errors.append(
            _error(
                "non_localhost_base_url",
                "base_url must be HTTP(S) localhost for live shadow loop adapters.",
                "base_url",
            )
        )


def _validate_output_dir(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    normalized = _normalize_output_dir(request.output_dir)
    if _unsafe_path(normalized) or not normalized.startswith("build-artifacts/"):
        errors.append(
            _error(
                "unsafe_output_dir",
                "output_dir must be relative and under build-artifacts.",
                "output_dir",
            )
        )


def _validate_boolean_guards(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    if not request.allow_localhost_provider:
        errors.append(
            _error(
                "allow_localhost_provider_required",
                "allow_localhost_provider must be true.",
                "allow_localhost_provider",
            )
        )
    if not request.shadow_preview_ack:
        errors.append(
            _error(
                "shadow_preview_not_acknowledged",
                "shadow_preview_ack must be true.",
                "shadow_preview_ack",
            )
        )
    if not request.drift_warning_ack:
        errors.append(
            _error(
                "drift_warning_not_acknowledged",
                "drift_warning_ack must be true.",
                "drift_warning_ack",
            )
        )
    if not request.dry_run_only:
        errors.append(_error("dry_run_only_required", "dry_run_only must be true.", "dry_run_only"))
    if not request.no_auto_approve:
        errors.append(
            _error(
                "no_auto_approve_required",
                "no_auto_approve must be true.",
                "no_auto_approve",
            )
        )
    if not request.no_table_loop:
        errors.append(_error("no_table_loop_required", "no_table_loop must be true.", "no_table_loop"))
    if not request.no_review_enqueue:
        errors.append(
            _error(
                "no_review_enqueue_required",
                "no_review_enqueue must be true.",
                "no_review_enqueue",
            )
        )


def _validate_marker_fields(
    request: AiSandboxLiveShadowLoopRequest,
    errors: list[AiSandboxLiveShadowLoopViolation],
) -> None:
    fields = {
        "db_url": request.db_url,
        "session_id": request.session_id,
        "scenario_title": request.scenario_title,
        "scene_label": request.scene_label,
        "keeper_actor_id": request.keeper_actor_id,
        "output_dir": request.output_dir,
        **{f"player_actor_ids.{index}": actor for index, actor in enumerate(request.player_actor_ids)},
        **{f"metadata.{key}": value for key, value in (request.metadata or {}).items()},
    }
    for field, value in fields.items():
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    "raw_marker_rejected",
                    "Live shadow loop adapter fields cannot contain raw or secret markers.",
                    field,
                )
            )
        if _contains_table_loop_marker(lowered):
            errors.append(
                _error(
                    "table_loop_marker_rejected",
                    "Live shadow loop adapter fields cannot request table-loop behavior.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    "authoritative_marker_rejected",
                    "Live shadow loop adapter fields cannot request autonomous or authoritative behavior.",
                    field,
                )
            )


def _normalize_output_dir(value: str) -> str:
    return _normalize_required_text(value, MAX_LIVE_SHADOW_METADATA_VALUE_LENGTH).replace(
        "\\",
        "/",
    ).rstrip("/")


def _unsafe_path(value: str) -> bool:
    return value.startswith("/") or ":" in value or ".." in value.split("/")


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
        )
    )


def _contains_table_loop_marker(value: str) -> bool:
    loop_word = "table" + "_loop"
    return any(marker in value for marker in ("table-loop", "table loop", loop_word))


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "autonomous",
            "authoritative",
            "canonical_state_mutated=true",
            "execute_directly",
            "mutate_state",
            "authoritative_apply",
            "auto_approve",
            "auto approve enabled",
        )
    )


def _normalize_required_text(value: Any, limit: int) -> str:
    text = "" if value is None else str(value).strip()
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}..."


def _normalize_metadata(value: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = _normalize_required_text(raw_key, MAX_LIVE_SHADOW_LABEL_LENGTH)
        if not key:
            continue
        normalized[key] = _normalize_required_text(
            raw_value,
            MAX_LIVE_SHADOW_METADATA_VALUE_LENGTH,
        )
        if len(normalized) >= MAX_LIVE_SHADOW_METADATA_ITEMS:
            break
    return normalized


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxLiveShadowLoopViolation:
    return AiSandboxLiveShadowLoopViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxLiveShadowLoopViolationSeverity.ERROR,
    )


def _warning(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxLiveShadowLoopViolation:
    return AiSandboxLiveShadowLoopViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxLiveShadowLoopViolationSeverity.WARNING,
    )
