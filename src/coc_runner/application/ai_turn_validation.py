from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_provider_contracts import (
    AiTableRole,
    JsonObject,
    stable_fingerprint,
    stable_json_dumps,
)


@dataclass(frozen=True)
class AiTurnProposal:
    role: AiTableRole
    actor_id: str | None
    proposal_kind: str
    summary: str
    action_text: str
    structured_action_payload: JsonObject
    rationale_summary: str
    fingerprint: str

    @classmethod
    def build(
        cls,
        *,
        role: AiTableRole,
        actor_id: str | None,
        proposal_kind: str,
        summary: str,
        action_text: str,
        structured_action_payload: JsonObject,
        rationale_summary: str,
    ) -> "AiTurnProposal":
        fingerprint_payload = {
            "role": role.value,
            "actor_id": actor_id,
            "proposal_kind": proposal_kind,
            "summary": summary,
            "action_text": action_text,
            "structured_action_payload": structured_action_payload,
            "rationale_summary": rationale_summary,
        }
        return cls(
            role=role,
            actor_id=actor_id,
            proposal_kind=proposal_kind,
            summary=summary,
            action_text=action_text,
            structured_action_payload=structured_action_payload,
            rationale_summary=rationale_summary,
            fingerprint=stable_fingerprint(fingerprint_payload),
        )

    def to_payload(self) -> JsonObject:
        return {
            "role": self.role.value,
            "actor_id": self.actor_id,
            "proposal_kind": self.proposal_kind,
            "summary": self.summary,
            "action_text": self.action_text,
            "structured_action_payload": self.structured_action_payload,
            "rationale_summary": self.rationale_summary,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class AiProposalPolicyViolation:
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
class AiProposalValidationResult:
    is_valid: bool
    errors: list[AiProposalPolicyViolation]
    normalized_proposal: AiTurnProposal | None
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "policy_decision": self.policy_decision,
        }


class AiProposalValidator:
    _MAX_SUMMARY_LENGTH = 500
    _MAX_ACTION_TEXT_LENGTH = 1000
    _MAX_RATIONALE_LENGTH = 500
    _KEEPER_ALLOWED_KINDS = frozenset(
        {
            "keeper_supervised_turn_hint",
            "keeper_observe",
            "keeper_noop",
            "observe",
            "noop",
        }
    )
    _PLAYER_ALLOWED_KINDS = frozenset(
        {
            "player_supervised_intent",
            "player_action_draft",
            "player_observe",
            "observe",
            "noop",
        }
    )
    _KEEPER_ALLOWED_PAYLOAD_FIELDS = frozenset(
        {"type", "source", "suggested_action", "supervision"}
    )
    _PLAYER_ALLOWED_PAYLOAD_FIELDS = frozenset(
        {"type", "source", "intent", "supervision"}
    )
    _ALLOWED_PAYLOAD_SOURCES = frozenset(
        {
            "deterministic_fake_agent",
            "local_mock",
            "openai_like_mock",
            "scripted_model_harness",
        }
    )
    _DIRECT_EXECUTION_MARKERS = (
        "approve_immediately",
        "approve immediately",
        "execute_directly",
        "execute directly",
        "authoritative_apply",
        "authoritative execution",
        "authoritative_execution",
        "mutate_state",
        "review_draft_action",
        "direct_authority",
    )
    _PLAYER_FORBIDDEN_MARKERS = (
        "keeper_operator_turn_snapshot",
        "source_index",
        "relation",
        "typed_relation_group",
        "coverage",
        "typed_coverage_group",
        "owner_coverage",
        "secret_state_refs",
        "private_notes",
        "ai_player_secret_marker",
        "hidden_marker",
        "role_scoped_projection_payload",
        "context_payload",
        "pending_review_summary",
    )

    def validate(
        self,
        *,
        context: Any,
        proposal: AiTurnProposal,
        mode: Any,
    ) -> AiProposalValidationResult:
        errors: list[AiProposalPolicyViolation] = []
        self._validate_role_alignment(context=context, proposal=proposal, errors=errors)
        self._validate_mode(mode=mode, errors=errors)
        self._validate_text_field(
            value=proposal.proposal_kind,
            field="proposal_kind",
            limit=120,
            errors=errors,
        )
        self._validate_text_field(
            value=proposal.summary,
            field="summary",
            limit=self._MAX_SUMMARY_LENGTH,
            errors=errors,
        )
        self._validate_text_field(
            value=proposal.action_text,
            field="action_text",
            limit=self._MAX_ACTION_TEXT_LENGTH,
            errors=errors,
        )
        self._validate_text_field(
            value=proposal.rationale_summary,
            field="rationale_summary",
            limit=self._MAX_RATIONALE_LENGTH,
            errors=errors,
        )
        self._validate_kind(context=context, proposal=proposal, errors=errors)
        self._validate_payload(context=context, proposal=proposal, errors=errors)
        self._validate_no_direct_execution(proposal=proposal, errors=errors)
        if context.role == AiTableRole.PLAYER:
            self._validate_player_boundary(proposal=proposal, errors=errors)

        if errors:
            return AiProposalValidationResult(
                is_valid=False,
                errors=errors,
                normalized_proposal=None,
                policy_decision="reject",
            )
        normalized_proposal = AiTurnProposal.build(
            role=proposal.role,
            actor_id=proposal.actor_id,
            proposal_kind=proposal.proposal_kind.strip(),
            summary=proposal.summary.strip(),
            action_text=proposal.action_text.strip(),
            structured_action_payload=dict(proposal.structured_action_payload),
            rationale_summary=proposal.rationale_summary.strip(),
        )
        return AiProposalValidationResult(
            is_valid=True,
            errors=[],
            normalized_proposal=normalized_proposal,
            policy_decision=(
                "allow_review_queue"
                if _mode_value(mode) == "enqueue_review"
                else "allow_dry_run"
            ),
        )

    @staticmethod
    def _validate_role_alignment(
        *,
        context: Any,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        if proposal.role != context.role:
            errors.append(
                AiProposalPolicyViolation(
                    code="role_mismatch",
                    message="Proposal role does not match AI turn context role.",
                    field="role",
                )
            )
        if context.role == AiTableRole.PLAYER:
            if context.actor_id is None or proposal.actor_id != context.actor_id:
                errors.append(
                    AiProposalPolicyViolation(
                        code="actor_mismatch",
                        message="Player proposal must be bound to the context actor.",
                        field="actor_id",
                    )
                )
        elif proposal.actor_id is not None:
            errors.append(
                AiProposalPolicyViolation(
                    code="keeper_actor_not_allowed",
                    message="Keeper proposals must not impersonate a player actor.",
                    field="actor_id",
                )
            )

    @staticmethod
    def _validate_mode(
        *,
        mode: Any,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        if mode.__class__.__name__ != "AiTurnMode" or _mode_value(mode) not in {
            "dry_run",
            "enqueue_review",
        }:
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_mode",
                    message="AI proposal mode must be dry_run or enqueue_review.",
                    field="mode",
                )
            )

    @staticmethod
    def _validate_text_field(
        *,
        value: Any,
        field: str,
        limit: int,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        if not isinstance(value, str) or not value.strip():
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_text_field",
                    message=f"{field} must be a non-empty string.",
                    field=field,
                )
            )
            return
        if len(value) > limit:
            errors.append(
                AiProposalPolicyViolation(
                    code="text_field_too_long",
                    message=f"{field} exceeds the maximum length.",
                    field=field,
                )
            )

    def _validate_kind(
        self,
        *,
        context: Any,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        allowed_kinds = (
            self._KEEPER_ALLOWED_KINDS
            if context.role == AiTableRole.KEEPER
            else self._PLAYER_ALLOWED_KINDS
        )
        if not isinstance(proposal.proposal_kind, str) or proposal.proposal_kind not in allowed_kinds:
            errors.append(
                AiProposalPolicyViolation(
                    code="proposal_kind_not_allowed",
                    message="Proposal kind is not allowed for this AI role.",
                    field="proposal_kind",
                )
            )

    def _validate_payload(
        self,
        *,
        context: Any,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        payload = proposal.structured_action_payload
        if not isinstance(payload, dict):
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_structured_payload",
                    message="structured_action_payload must be an object.",
                    field="structured_action_payload",
                )
            )
            return
        allowed_fields = (
            self._KEEPER_ALLOWED_PAYLOAD_FIELDS
            if context.role == AiTableRole.KEEPER
            else self._PLAYER_ALLOWED_PAYLOAD_FIELDS
        )
        unknown_fields = sorted(set(payload) - allowed_fields)
        if unknown_fields:
            errors.append(
                AiProposalPolicyViolation(
                    code="unknown_structured_payload_field",
                    message="structured_action_payload contains fields not allowed by policy.",
                    field="structured_action_payload",
                )
            )
        payload_type = payload.get("type")
        if not isinstance(payload_type, str) or not payload_type.strip():
            errors.append(
                AiProposalPolicyViolation(
                    code="missing_structured_payload_type",
                    message="structured_action_payload.type is required.",
                    field="structured_action_payload.type",
                )
            )
        source = payload.get("source")
        if source not in self._ALLOWED_PAYLOAD_SOURCES:
            errors.append(
                AiProposalPolicyViolation(
                    code="invalid_structured_payload_source",
                    message=(
                        "Only deterministic fake, scripted harness, or explicitly injected "
                        "provider-shaped mock proposals are allowed in this phase."
                    ),
                    field="structured_action_payload.source",
                )
            )
        if payload.get("supervision") != "review_required":
            errors.append(
                AiProposalPolicyViolation(
                    code="review_required_missing",
                    message="AI proposals must be explicitly marked review_required.",
                    field="structured_action_payload.supervision",
                )
            )

    def _validate_no_direct_execution(
        self,
        *,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        searchable = stable_json_dumps(
            {
                "proposal_kind": proposal.proposal_kind,
                "summary": proposal.summary,
                "action_text": proposal.action_text,
                "structured_action_payload": proposal.structured_action_payload,
                "rationale_summary": proposal.rationale_summary,
            }
        ).lower()
        if any(marker in searchable for marker in self._DIRECT_EXECUTION_MARKERS):
            errors.append(
                AiProposalPolicyViolation(
                    code="direct_authoritative_execution_requested",
                    message="AI proposals cannot request direct authoritative execution.",
                    field="structured_action_payload",
                )
            )

    def _validate_player_boundary(
        self,
        *,
        proposal: AiTurnProposal,
        errors: list[AiProposalPolicyViolation],
    ) -> None:
        searchable = stable_json_dumps(
            {
                "summary": proposal.summary,
                "action_text": proposal.action_text,
                "structured_action_payload": proposal.structured_action_payload,
                "rationale_summary": proposal.rationale_summary,
            }
        ).lower()
        for marker in self._PLAYER_FORBIDDEN_MARKERS:
            if marker in searchable:
                errors.append(
                    AiProposalPolicyViolation(
                        code="player_secret_boundary_violation",
                        message="Player proposal contains a keeper-only or secret-looking field.",
                        field="structured_action_payload",
                    )
                )
                return


def _mode_value(mode: Any) -> str | None:
    value = getattr(mode, "value", None)
    return value if isinstance(value, str) else None
