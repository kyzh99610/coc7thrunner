from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_provider_contracts import JsonObject, stable_json_dumps
from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxActorRole,
    AiSandboxReadModelBuilder,
    AiSandboxRunReadModel,
    AiSandboxStopReason,
    AiSandboxTurnRecord,
    AiSandboxVisibility,
)


_MISSING_VALUE = "missing"
_DRY_RUN_VALID_STATUSES = {"dry_run_valid"}
_SAFETY_COLLECTION_CODES = {"missing_summary_or_action"}


@dataclass(frozen=True)
class AiSandboxDryRunCollectionIssue:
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
class AiSandboxDryRunCollectionResult:
    turn: AiSandboxTurnRecord
    issues: tuple[AiSandboxDryRunCollectionIssue, ...]

    @property
    def has_safety_issue(self) -> bool:
        return any(issue.code in _SAFETY_COLLECTION_CODES for issue in self.issues)

    def to_payload(self) -> JsonObject:
        return {
            "turn_log_metadata": self.turn.to_log_metadata(),
            "issues": [issue.to_payload() for issue in self.issues],
            "has_safety_issue": self.has_safety_issue,
        }


class AiSandboxDryRunCollectorPolicy:
    def collect_turn(
        self,
        dry_run_result: Mapping[str, Any],
        *,
        round_index: int,
        turn_index: int,
        display_name: str | None = None,
    ) -> AiSandboxDryRunCollectionResult:
        role = _role(dry_run_result)
        actor_id = _optional_text(dry_run_result.get("actor_id"))
        proposal = _mapping(dry_run_result.get("proposal"))
        trace = _mapping(dry_run_result.get("trace"))
        validation = _mapping(dry_run_result.get("validation"))

        issues: list[AiSandboxDryRunCollectionIssue] = []
        proposal_kind = _first_text(
            proposal.get("kind"),
            proposal.get("proposal_kind"),
            dry_run_result.get("proposal_kind"),
            fallback="unknown_proposal",
        )
        summary = _first_text(proposal.get("summary"), dry_run_result.get("summary"))
        action_label = _action_label(proposal)
        rationale = _first_text(proposal.get("rationale"), dry_run_result.get("rationale"))
        if not summary and not action_label:
            issues.append(
                AiSandboxDryRunCollectionIssue(
                    code="missing_summary_or_action",
                    message="Dry-run result must include a proposal summary or action label.",
                    field="proposal",
                )
            )
            summary = "dry-run result omitted summary/action label; hidden from report."
            action_label = "missing_summary_or_action"

        context_fingerprint = _first_text(
            trace.get("context_fingerprint"),
            dry_run_result.get("context_fingerprint"),
            fallback=_MISSING_VALUE,
        )
        if context_fingerprint == _MISSING_VALUE:
            issues.append(
                AiSandboxDryRunCollectionIssue(
                    code="missing_context_fingerprint",
                    message="Dry-run result did not include context_fingerprint.",
                    field="context_fingerprint",
                )
            )

        proposal_fingerprint = _optional_text(
            _first_text(
                proposal.get("fingerprint"),
                trace.get("proposal_fingerprint"),
                dry_run_result.get("proposal_fingerprint"),
            )
        )
        if proposal_fingerprint is None:
            issues.append(
                AiSandboxDryRunCollectionIssue(
                    code="missing_proposal_fingerprint",
                    message="Dry-run result did not include proposal_fingerprint.",
                    field="proposal_fingerprint",
                )
            )

        visible_summary_fingerprint = _visible_summary_fingerprint(dry_run_result)
        if visible_summary_fingerprint is None:
            issues.append(
                AiSandboxDryRunCollectionIssue(
                    code="missing_visible_summary_fingerprint",
                    message="Dry-run result did not include visible_summary_fingerprint.",
                    field="visible_summary_fingerprint",
                )
            )

        validation_status = _validation_status(validation, trace)
        result_status = _first_text(
            trace.get("result_status"),
            dry_run_result.get("result_status"),
            fallback="unknown",
        )
        state_version = _state_version(dry_run_result, trace)
        canonical_state_mutated = bool(dry_run_result.get("canonical_state_mutated"))
        warnings = tuple(issue.code for issue in issues)

        turn = AiSandboxTurnRecord.build(
            round_index=round_index,
            turn_index=turn_index,
            role=role,
            actor_id=actor_id,
            display_name=display_name or actor_id,
            proposal_kind=proposal_kind,
            summary=summary,
            action_label=action_label,
            rationale=rationale,
            validation_status=validation_status,
            result_status=result_status,
            state_version=state_version,
            context_fingerprint=context_fingerprint,
            visible_summary_fingerprint=visible_summary_fingerprint,
            proposal_fingerprint=proposal_fingerprint,
            canonical_state_mutated=canonical_state_mutated,
            visibility=_default_visibility(role),
            warnings=warnings,
        )
        return AiSandboxDryRunCollectionResult(turn=turn, issues=tuple(issues))


class AiSandboxDryRunCollector:
    def __init__(
        self,
        *,
        collector_policy: AiSandboxDryRunCollectorPolicy | None = None,
        read_model_builder: AiSandboxReadModelBuilder | None = None,
    ) -> None:
        self._collector_policy = collector_policy or AiSandboxDryRunCollectorPolicy()
        self._read_model_builder = read_model_builder or AiSandboxReadModelBuilder()

    def collect_turn(
        self,
        dry_run_result: Mapping[str, Any],
        *,
        round_index: int = 1,
        turn_index: int = 1,
        display_name: str | None = None,
    ) -> AiSandboxDryRunCollectionResult:
        return self._collector_policy.collect_turn(
            dry_run_result,
            round_index=round_index,
            turn_index=turn_index,
            display_name=display_name,
        )

    def build_read_model_from_results(
        self,
        *,
        session_id: str,
        scenario_title: str,
        scene_label: str,
        state_version: int,
        dry_run_results: Sequence[Mapping[str, Any]],
        stop_reason: AiSandboxStopReason | str | None = None,
    ) -> AiSandboxRunReadModel:
        collected = tuple(
            self.collect_turn(
                dry_run_result,
                round_index=1,
                turn_index=index + 1,
            )
            for index, dry_run_result in enumerate(dry_run_results)
        )
        turns = tuple(result.turn for result in collected)
        collection_safety_stop = any(result.has_safety_issue for result in collected)

        inferred = self._read_model_builder.build_from_turns(
            session_id=session_id,
            scenario_title=scenario_title,
            state_version=state_version,
            scene_label=scene_label,
            turn_records=turns,
            stop_reason=stop_reason,
        )
        if inferred.stop_reason is not None:
            return inferred
        if collection_safety_stop:
            return self._read_model_builder.build_from_turns(
                session_id=session_id,
                scenario_title=scenario_title,
                state_version=state_version,
                scene_label=scene_label,
                turn_records=turns,
                stop_reason=AiSandboxStopReason.SAFETY_STOP,
            )
        if all(turn.result_status in _DRY_RUN_VALID_STATUSES for turn in turns):
            return self._read_model_builder.build_from_turns(
                session_id=session_id,
                scenario_title=scenario_title,
                state_version=state_version,
                scene_label=scene_label,
                turn_records=turns,
                stop_reason=AiSandboxStopReason.MANUAL_REVIEW_REQUIRED,
            )
        return inferred


def collect_dry_run_turn(
    dry_run_result: Mapping[str, Any],
    *,
    round_index: int = 1,
    turn_index: int = 1,
    display_name: str | None = None,
) -> AiSandboxDryRunCollectionResult:
    return AiSandboxDryRunCollector().collect_turn(
        dry_run_result,
        round_index=round_index,
        turn_index=turn_index,
        display_name=display_name,
    )


def build_sandbox_read_model_from_dry_runs(
    *,
    session_id: str,
    scenario_title: str,
    scene_label: str,
    state_version: int,
    dry_run_results: Sequence[Mapping[str, Any]],
    stop_reason: AiSandboxStopReason | str | None = None,
) -> AiSandboxRunReadModel:
    return AiSandboxDryRunCollector().build_read_model_from_results(
        session_id=session_id,
        scenario_title=scenario_title,
        scene_label=scene_label,
        state_version=state_version,
        dry_run_results=dry_run_results,
        stop_reason=stop_reason,
    )


def _role(payload: Mapping[str, Any]) -> AiSandboxActorRole:
    role = _first_text(payload.get("role"), _mapping(payload.get("trace")).get("role"))
    if role in {AiSandboxActorRole.KEEPER.value, AiSandboxActorRole.PLAYER.value}:
        return AiSandboxActorRole(role)
    return AiSandboxActorRole.SYSTEM


def _default_visibility(role: AiSandboxActorRole) -> AiSandboxVisibility:
    if role == AiSandboxActorRole.KEEPER:
        return AiSandboxVisibility.KEEPER
    if role == AiSandboxActorRole.PLAYER:
        return AiSandboxVisibility.PLAYER
    return AiSandboxVisibility.SYSTEM


def _validation_status(
    validation: Mapping[str, Any],
    trace: Mapping[str, Any],
) -> str:
    if "is_valid" in validation:
        return "valid" if validation.get("is_valid") is True else "invalid"
    return _first_text(trace.get("validation_status"), fallback="unknown")


def _state_version(
    payload: Mapping[str, Any],
    trace: Mapping[str, Any],
) -> int:
    for value in (
        payload.get("state_version_before"),
        trace.get("state_version_before"),
        payload.get("state_version"),
        payload.get("state_version_after"),
        trace.get("state_version_after"),
    ):
        if isinstance(value, int):
            return value
    return 0


def _visible_summary_fingerprint(payload: Mapping[str, Any]) -> str | None:
    trace = _mapping(payload.get("trace"))
    context_metadata = _mapping(payload.get("context_metadata"))
    visible_summary = _mapping(payload.get("visible_summary"))
    metadata_visible_summary = _mapping(context_metadata.get("visible_summary"))
    value = _first_text(
        payload.get("visible_summary_fingerprint"),
        payload.get("summary_fingerprint"),
        trace.get("visible_summary_fingerprint"),
        visible_summary.get("summary_fingerprint"),
        metadata_visible_summary.get("summary_fingerprint"),
    )
    return _optional_text(value)


def _action_label(proposal: Mapping[str, Any]) -> str:
    for field in ("action_label", "suggested_action", "intent"):
        value = _first_text(proposal.get(field))
        if value:
            return value
    action = proposal.get("action")
    if isinstance(action, Mapping):
        for field in ("label", "suggested_action", "intent", "type"):
            value = _first_text(action.get(field))
            if value:
                return value
        return stable_json_dumps(_sanitized_action_label_payload(action))[:120]
    return _first_text(action)


def _sanitized_action_label_payload(action: Mapping[str, Any]) -> JsonObject:
    return {
        str(key): str(value)
        for key, value in action.items()
        if key in {"type", "suggested_action", "intent", "label"}
    }


def _first_text(*values: Any, fallback: str = "") -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return fallback


def _optional_text(value: Any) -> str | None:
    text = _first_text(value)
    return text or None


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}
