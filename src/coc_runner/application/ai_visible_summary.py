from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_provider_contracts import (
    AiTableRole,
    JsonObject,
    stable_fingerprint,
)


AiVisibleSummaryRole = AiTableRole

MAX_SUMMARY_TEXT_LENGTH = 800
MAX_SOURCE_SCOPE_COUNT = 8
MAX_LIST_FIELD_COUNT = 8
MAX_LIST_ITEM_LENGTH = 160
MAX_SCENE_PRESSURE_LENGTH = 240
MAX_OWN_STATUS_LENGTH = 240

KEEPER_STRUCTURED_FIELDS = (
    "review_focus",
    "visible_risks",
    "pending_decisions",
    "suggested_checks",
    "scene_pressure",
)
PLAYER_STRUCTURED_FIELDS = (
    "available_safe_intents",
    "visible_clues",
    "own_status",
    "recent_visible_events",
)

_GENERAL_FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "source_index",
    "relation",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "chain-of-thought",
    "tool_call",
    "authoritative_apply",
    "mutate_state",
    "execute_directly",
    "approve_immediately",
    "approve immediately",
)
_PLAYER_FORBIDDEN_MARKERS = (
    "keeper_operator_turn_snapshot",
    "hidden_marker",
)


@dataclass(frozen=True)
class AiVisibleSummaryPolicyViolation:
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
class AiVisibleSummaryValidationResult:
    is_valid: bool
    errors: list[AiVisibleSummaryPolicyViolation]
    normalized_summary: "AiVisibleSummary | None"
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiVisibleSummary:
    visible_summary_version: str
    role: AiVisibleSummaryRole
    actor_id: str | None
    state_version: int
    context_fingerprint: str
    summary_text: str
    source_scope: tuple[str, ...]
    redaction_policy: str
    summary_fingerprint: str
    review_focus: tuple[str, ...] = ()
    visible_risks: tuple[str, ...] = ()
    pending_decisions: tuple[str, ...] = ()
    suggested_checks: tuple[str, ...] = ()
    scene_pressure: str | None = None
    available_safe_intents: tuple[str, ...] = ()
    visible_clues: tuple[str, ...] = ()
    own_status: str | None = None
    recent_visible_events: tuple[str, ...] = ()

    @classmethod
    def build(
        cls,
        *,
        visible_summary_version: str = "v0",
        role: AiVisibleSummaryRole | str,
        actor_id: str | None,
        state_version: int,
        context_fingerprint: str,
        summary_text: str,
        source_scope: Iterable[str],
        redaction_policy: str,
        review_focus: Iterable[str] = (),
        visible_risks: Iterable[str] = (),
        pending_decisions: Iterable[str] = (),
        suggested_checks: Iterable[str] = (),
        scene_pressure: str | None = None,
        available_safe_intents: Iterable[str] = (),
        visible_clues: Iterable[str] = (),
        own_status: str | None = None,
        recent_visible_events: Iterable[str] = (),
    ) -> "AiVisibleSummary":
        normalized_role = _coerce_role(role)
        normalized_actor_id = _normalize_optional_text(actor_id)
        normalized = cls(
            visible_summary_version=_normalize_required_text(visible_summary_version),
            role=normalized_role,
            actor_id=normalized_actor_id,
            state_version=state_version,
            context_fingerprint=_normalize_required_text(context_fingerprint),
            summary_text=_normalize_required_text(summary_text),
            source_scope=_normalize_source_scope(source_scope),
            redaction_policy=_normalize_required_text(redaction_policy),
            summary_fingerprint="",
            review_focus=_normalize_text_tuple(review_focus),
            visible_risks=_normalize_text_tuple(visible_risks),
            pending_decisions=_normalize_text_tuple(pending_decisions),
            suggested_checks=_normalize_text_tuple(suggested_checks),
            scene_pressure=_normalize_optional_text(scene_pressure),
            available_safe_intents=_normalize_text_tuple(available_safe_intents),
            visible_clues=_normalize_text_tuple(visible_clues),
            own_status=_normalize_optional_text(own_status),
            recent_visible_events=_normalize_text_tuple(recent_visible_events),
        )
        return normalized.with_computed_fingerprint()

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "AiVisibleSummary":
        return cls.build(
            visible_summary_version=payload.get("visible_summary_version", "v0"),
            role=payload.get("role"),
            actor_id=payload.get("actor_id"),
            state_version=payload.get("state_version"),
            context_fingerprint=payload.get("context_fingerprint"),
            summary_text=payload.get("summary_text"),
            source_scope=_as_iterable(payload.get("source_scope")),
            redaction_policy=payload.get("redaction_policy"),
            review_focus=_as_iterable(payload.get("review_focus")),
            visible_risks=_as_iterable(payload.get("visible_risks")),
            pending_decisions=_as_iterable(payload.get("pending_decisions")),
            suggested_checks=_as_iterable(payload.get("suggested_checks")),
            scene_pressure=payload.get("scene_pressure"),
            available_safe_intents=_as_iterable(payload.get("available_safe_intents")),
            visible_clues=_as_iterable(payload.get("visible_clues")),
            own_status=payload.get("own_status"),
            recent_visible_events=_as_iterable(payload.get("recent_visible_events")),
        )

    def with_computed_fingerprint(self) -> "AiVisibleSummary":
        return AiVisibleSummary(
            visible_summary_version=self.visible_summary_version,
            role=self.role,
            actor_id=self.actor_id,
            state_version=self.state_version,
            context_fingerprint=self.context_fingerprint,
            summary_text=self.summary_text,
            source_scope=self.source_scope,
            redaction_policy=self.redaction_policy,
            summary_fingerprint=stable_fingerprint(self._fingerprint_payload()),
            review_focus=self.review_focus,
            visible_risks=self.visible_risks,
            pending_decisions=self.pending_decisions,
            suggested_checks=self.suggested_checks,
            scene_pressure=self.scene_pressure,
            available_safe_intents=self.available_safe_intents,
            visible_clues=self.visible_clues,
            own_status=self.own_status,
            recent_visible_events=self.recent_visible_events,
        )

    def _fingerprint_payload(self) -> JsonObject:
        return {
            "visible_summary_version": self.visible_summary_version,
            "role": self.role.value,
            "actor_id": self.actor_id,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "summary_text": self.summary_text,
            "source_scope": self.source_scope,
            "redaction_policy": self.redaction_policy,
            "review_focus": self.review_focus,
            "visible_risks": self.visible_risks,
            "pending_decisions": self.pending_decisions,
            "suggested_checks": self.suggested_checks,
            "scene_pressure": self.scene_pressure,
            "available_safe_intents": self.available_safe_intents,
            "visible_clues": self.visible_clues,
            "own_status": self.own_status,
            "recent_visible_events": self.recent_visible_events,
        }

    def is_fresh_for(self, state_version: int, context_fingerprint: str) -> bool:
        return (
            self.state_version == state_version
            and self.context_fingerprint == context_fingerprint
        )

    def assert_fresh_for(
        self,
        state_version: int,
        context_fingerprint: str,
    ) -> AiVisibleSummaryValidationResult:
        errors: list[AiVisibleSummaryPolicyViolation] = []
        if self.state_version != state_version:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="visible_summary_stale_state_version",
                    message="Visible summary state_version does not match the current state.",
                    field="state_version",
                )
            )
        if self.context_fingerprint != context_fingerprint:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="visible_summary_stale_context_fingerprint",
                    message="Visible summary context_fingerprint does not match the current context.",
                    field="context_fingerprint",
                )
            )
        if errors:
            return AiVisibleSummaryValidationResult(
                is_valid=False,
                errors=errors,
                normalized_summary=None,
                policy_decision="reject_stale",
            )
        return AiVisibleSummaryValidationResult(
            is_valid=True,
            errors=[],
            normalized_summary=self,
            policy_decision="allow_fresh",
        )

    def to_log_metadata(self) -> JsonObject:
        return {
            "role": self.role.value,
            "actor_id": self.actor_id,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "summary_fingerprint": self.summary_fingerprint,
            "summary_length": len(self.summary_text),
            "source_scope": list(self.source_scope),
            "structured_field_counts": {
                "review_focus": len(self.review_focus),
                "visible_risks": len(self.visible_risks),
                "pending_decisions": len(self.pending_decisions),
                "suggested_checks": len(self.suggested_checks),
                "scene_pressure": 1 if self.scene_pressure else 0,
                "available_safe_intents": len(self.available_safe_intents),
                "visible_clues": len(self.visible_clues),
                "own_status": 1 if self.own_status else 0,
                "recent_visible_events": len(self.recent_visible_events),
            },
        }

    def to_prompt_payload(self) -> JsonObject:
        payload: JsonObject = {
            "visible_summary_version": self.visible_summary_version,
            "role": self.role.value,
            "actor_id": self.actor_id,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "summary_text": self.summary_text,
            "summary_fingerprint": self.summary_fingerprint,
            "source_scope": list(self.source_scope),
            "redaction_policy": self.redaction_policy,
        }
        for field in KEEPER_STRUCTURED_FIELDS:
            value = getattr(self, field)
            if value:
                payload[field] = list(value) if isinstance(value, tuple) else value
        for field in PLAYER_STRUCTURED_FIELDS:
            value = getattr(self, field)
            if value:
                payload[field] = list(value) if isinstance(value, tuple) else value
        return payload


class VisibleSummaryPolicy:
    def validate(
        self,
        summary: AiVisibleSummary | Mapping[str, Any],
    ) -> AiVisibleSummaryValidationResult:
        if isinstance(summary, AiVisibleSummary):
            normalized_summary = summary.with_computed_fingerprint()
            supplied_fingerprint = summary.summary_fingerprint
        else:
            try:
                normalized_summary = AiVisibleSummary.from_payload(summary)
            except ValueError as exc:
                code = (
                    "invalid_role"
                    if "role" in str(exc).lower()
                    else "invalid_visible_summary_payload"
                )
                return AiVisibleSummaryValidationResult(
                    is_valid=False,
                    errors=[
                        AiVisibleSummaryPolicyViolation(
                            code=code,
                            message="Visible summary payload cannot be normalized.",
                        )
                    ],
                    normalized_summary=None,
                    policy_decision="reject",
                )
            except TypeError:
                return AiVisibleSummaryValidationResult(
                    is_valid=False,
                    errors=[
                        AiVisibleSummaryPolicyViolation(
                            code="invalid_visible_summary_payload",
                            message="Visible summary payload cannot be normalized.",
                        )
                    ],
                    normalized_summary=None,
                    policy_decision="reject",
                )
            supplied = summary.get("summary_fingerprint")
            supplied_fingerprint = supplied if isinstance(supplied, str) else None

        errors: list[AiVisibleSummaryPolicyViolation] = []
        self._validate_base(summary=normalized_summary, errors=errors)
        self._validate_role_specific(summary=normalized_summary, errors=errors)
        self._validate_caps(summary=normalized_summary, errors=errors)
        self._validate_forbidden_markers(summary=normalized_summary, errors=errors)
        if supplied_fingerprint and supplied_fingerprint != normalized_summary.summary_fingerprint:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="summary_fingerprint_mismatch",
                    message="summary_fingerprint must match the normalized summary payload.",
                    field="summary_fingerprint",
                )
            )

        if errors:
            return AiVisibleSummaryValidationResult(
                is_valid=False,
                errors=errors,
                normalized_summary=None,
                policy_decision="reject",
            )
        return AiVisibleSummaryValidationResult(
            is_valid=True,
            errors=[],
            normalized_summary=normalized_summary,
            policy_decision="allow_contract",
        )

    @staticmethod
    def _validate_base(
        *,
        summary: AiVisibleSummary,
        errors: list[AiVisibleSummaryPolicyViolation],
    ) -> None:
        if summary.role not in {AiTableRole.KEEPER, AiTableRole.PLAYER}:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="invalid_role",
                    message="Visible summary role must be keeper or player.",
                    field="role",
                )
            )
        _require_non_empty(summary.visible_summary_version, "visible_summary_version", errors)
        if not isinstance(summary.state_version, int) or isinstance(summary.state_version, bool):
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="invalid_state_version",
                    message="state_version must be an integer.",
                    field="state_version",
                )
            )
        elif summary.state_version < 0:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="invalid_state_version",
                    message="state_version must be greater than or equal to zero.",
                    field="state_version",
                )
            )
        _require_non_empty(summary.context_fingerprint, "context_fingerprint", errors)
        _require_non_empty(summary.summary_text, "summary_text", errors)
        _require_non_empty(summary.redaction_policy, "redaction_policy", errors)
        if not summary.source_scope:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="source_scope_required",
                    message="source_scope must contain at least one scope label.",
                    field="source_scope",
                )
            )

    @staticmethod
    def _validate_role_specific(
        *,
        summary: AiVisibleSummary,
        errors: list[AiVisibleSummaryPolicyViolation],
    ) -> None:
        if summary.role == AiTableRole.KEEPER:
            if summary.actor_id is not None:
                errors.append(
                    AiVisibleSummaryPolicyViolation(
                        code="keeper_actor_not_allowed",
                        message="Keeper visible summaries must not be bound to a player actor.",
                        field="actor_id",
                    )
                )
            return

        if summary.role == AiTableRole.PLAYER:
            if summary.actor_id is None:
                errors.append(
                    AiVisibleSummaryPolicyViolation(
                        code="player_actor_required",
                        message="Player visible summaries must be bound to an actor_id.",
                        field="actor_id",
                    )
                )
            for field in KEEPER_STRUCTURED_FIELDS:
                value = getattr(summary, field)
                if value:
                    errors.append(
                        AiVisibleSummaryPolicyViolation(
                            code="player_keeper_structured_field_not_allowed",
                            message="Player visible summaries cannot use Keeper structured fields.",
                            field=field,
                        )
                    )

    @staticmethod
    def _validate_caps(
        *,
        summary: AiVisibleSummary,
        errors: list[AiVisibleSummaryPolicyViolation],
    ) -> None:
        if len(summary.summary_text) > MAX_SUMMARY_TEXT_LENGTH:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="summary_text_too_long",
                    message="summary_text exceeds the maximum length.",
                    field="summary_text",
                )
            )
        if len(summary.source_scope) > MAX_SOURCE_SCOPE_COUNT:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="source_scope_too_many_items",
                    message="source_scope contains too many items.",
                    field="source_scope",
                )
            )
        if any(len(item) > MAX_LIST_ITEM_LENGTH for item in summary.source_scope):
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="list_item_too_long",
                    message="source_scope contains an item that exceeds the maximum length.",
                    field="source_scope",
                )
            )
        for field in (
            "review_focus",
            "visible_risks",
            "pending_decisions",
            "suggested_checks",
            "available_safe_intents",
            "visible_clues",
            "recent_visible_events",
        ):
            _validate_list_cap(field=field, values=getattr(summary, field), errors=errors)
        if summary.scene_pressure and len(summary.scene_pressure) > MAX_SCENE_PRESSURE_LENGTH:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="text_field_too_long",
                    message="scene_pressure exceeds the maximum length.",
                    field="scene_pressure",
                )
            )
        if summary.own_status and len(summary.own_status) > MAX_OWN_STATUS_LENGTH:
            errors.append(
                AiVisibleSummaryPolicyViolation(
                    code="text_field_too_long",
                    message="own_status exceeds the maximum length.",
                    field="own_status",
                )
            )

    @staticmethod
    def _validate_forbidden_markers(
        *,
        summary: AiVisibleSummary,
        errors: list[AiVisibleSummaryPolicyViolation],
    ) -> None:
        markers = (
            (*_GENERAL_FORBIDDEN_MARKERS, *_PLAYER_FORBIDDEN_MARKERS)
            if summary.role == AiTableRole.PLAYER
            else _GENERAL_FORBIDDEN_MARKERS
        )
        for field, value in _text_fields(summary):
            searchable = value.lower()
            for marker in markers:
                if marker in searchable:
                    errors.append(
                        AiVisibleSummaryPolicyViolation(
                            code="visible_summary_forbidden_marker",
                            message="Visible summary contains a forbidden marker.",
                            field=field,
                        )
                    )
                    return


AiVisibleSummaryPolicy = VisibleSummaryPolicy


def _coerce_role(value: Any) -> AiVisibleSummaryRole:
    if isinstance(value, AiTableRole):
        return value
    if isinstance(value, str):
        try:
            return AiTableRole(value)
        except ValueError as exc:
            raise ValueError(f"Invalid AI visible summary role: {value}") from exc
    raise ValueError("Invalid AI visible summary role.")


def _normalize_required_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()


def _normalize_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_source_scope(value: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(set(_normalize_text_tuple(value))))


def _normalize_text_tuple(value: Iterable[str]) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    return tuple(
        item.strip()
        for item in value
        if isinstance(item, str) and item.strip()
    )


def _as_iterable(value: Any) -> Iterable[str]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, Iterable):
        return value
    return ()


def _require_non_empty(
    value: str,
    field: str,
    errors: list[AiVisibleSummaryPolicyViolation],
) -> None:
    if not value:
        errors.append(
            AiVisibleSummaryPolicyViolation(
                code="text_field_required",
                message=f"{field} must be a non-empty string.",
                field=field,
            )
        )


def _validate_list_cap(
    *,
    field: str,
    values: tuple[str, ...],
    errors: list[AiVisibleSummaryPolicyViolation],
) -> None:
    if len(values) > MAX_LIST_FIELD_COUNT:
        errors.append(
            AiVisibleSummaryPolicyViolation(
                code="list_field_too_many_items",
                message=f"{field} contains too many items.",
                field=field,
            )
        )
    if any(len(item) > MAX_LIST_ITEM_LENGTH for item in values):
        errors.append(
            AiVisibleSummaryPolicyViolation(
                code="list_item_too_long",
                message=f"{field} contains an item that exceeds the maximum length.",
                field=field,
            )
        )


def _text_fields(summary: AiVisibleSummary) -> Iterable[tuple[str, str]]:
    yield "summary_text", summary.summary_text
    yield "redaction_policy", summary.redaction_policy
    for item in summary.source_scope:
        yield "source_scope", item
    for field in (
        "review_focus",
        "visible_risks",
        "pending_decisions",
        "suggested_checks",
        "available_safe_intents",
        "visible_clues",
        "recent_visible_events",
    ):
        for item in getattr(summary, field):
            yield field, item
    if summary.scene_pressure:
        yield "scene_pressure", summary.scene_pressure
    if summary.own_status:
        yield "own_status", summary.own_status
