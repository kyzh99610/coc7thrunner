from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Mapping

from coc_runner.domain.action_audience import expands_source_action_audience

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.environmental_damage import environmental_damage_source_ids
from coc_runner.domain.clue_discovery import KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
from coc_runner.domain.player_declaration import is_keeper_declaration_author, withdrawn_player_action_ids
from coc_runner.domain.npc_dialogue import KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE
from coc_runner.domain.scenario_beat_outcome import REMOTE_NARRATION_REBASE_KEY
from coc_runner.domain.models import (
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    ParticipantKind,
    ParticipantAttendanceStatus,
    ReviewStatus,
    SessionStatus,
    SessionState,
    VisibilityScope,
)
from coc_runner.application.push_check_workflow import effective_rule_check_receipt
from coc_runner.application.san_check_workflow import rebasable_san_check_action_count
from coc_runner.application.combined_skill_check_workflow import rebasable_combined_skill_check_action_count
from coc_runner.application.opposed_check_workflow import rebasable_opposed_check_action_count


PLAYER_DECLARATION_ACTION_TYPE = "free_text_action"
KEEPER_NARRATION_ACTION_TYPE = "keeper_narration"
KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE = "keeper_supervised_npc_social_resolution"
KEEPER_SCENE_TRANSITION_ACTION_TYPE = "keeper_supervised_scene_transition"
KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE = (
    "keeper_supervised_group_skill_check_resolution"
)


@dataclass(frozen=True, slots=True)
class PlayerTurnBatch:
    source_actions: tuple[AuthoritativeAction, ...]
    rule_check_receipts: tuple[AuthoritativeAction, ...]
    submitted_actor_ids: tuple[str, ...]
    waiting_actor_ids: tuple[str, ...]
    pending_draft_source_ids: tuple[str, ...]

    @property
    def source_action_ids(self) -> tuple[str, ...]:
        return tuple(action.action_id for action in self.source_actions)

    @property
    def rule_check_source_ids(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                str(receipt.structured_action.get("source_player_action_id") or "")
                for receipt in self.rule_check_receipts
                if receipt.structured_action.get("source_player_action_id")
            )
        )


def extract_source_player_action_ids(
    structured_action: Mapping[str, object],
) -> tuple[str, ...]:
    raw_ids = structured_action.get("source_player_action_ids")
    if isinstance(raw_ids, list):
        normalized = tuple(
            dict.fromkeys(
                value
                for item in raw_ids
                if (value := str(item).strip())
            )
        )
        if normalized:
            return normalized
    legacy_id = str(structured_action.get("source_player_action_id") or "").strip()
    return (legacy_id,) if legacy_id else ()


def action_resolved_player_action_ids(action: AuthoritativeAction) -> tuple[str, ...]:
    if not is_keeper_declaration_author(actor_id=action.actor_id, actor_type=action.actor_type):
        return ()
    if action.source_type == AuthoritativeActionSource.REVIEWED_DRAFT:
        return extract_source_player_action_ids(action.structured_action)
    if (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.structured_action.get("type") in {
            KEEPER_NARRATION_ACTION_TYPE,
            KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
            KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
            KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
            KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE,
        }
        and action.structured_action.get("resolves_player_actions") is True
    ):
        return extract_source_player_action_ids(action.structured_action)
    return ()


def resolved_player_action_ids(session: SessionState) -> frozenset[str]:
    resolved = {
        source_id
        for reviewed in session.reviewed_actions
        if reviewed.review_status in {ReviewStatus.APPROVED, ReviewStatus.EDITED}
        and is_keeper_declaration_author(
            actor_id=reviewed.actor_id, actor_type=reviewed.actor_type, keeper_id=session.keeper_id,
        )
        for source_id in extract_source_player_action_ids(reviewed.final_structured_action)
    }
    resolved.update(
        source_id
        for action in session.authoritative_actions
        if action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and is_keeper_declaration_author(
            actor_id=action.actor_id, actor_type=action.actor_type, keeper_id=session.keeper_id,
        )
        for source_id in action_resolved_player_action_ids(action)
    )
    resolved.update(
        source_id
        for event in session.timeline
        if event.is_authoritative
        and is_keeper_declaration_author(
            actor_id=event.actor_id, actor_type=event.actor_type, keeper_id=session.keeper_id,
        )
        and event.structured_payload.get("type")
        == KEEPER_SCENE_TRANSITION_ACTION_TYPE
        and event.structured_payload.get("resolves_player_actions") is True
        for source_id in extract_source_player_action_ids(event.structured_payload)
    )
    return frozenset(resolved) | withdrawn_player_action_ids(session)


def inspect_player_turn(session: SessionState) -> PlayerTurnBatch:
    human_actor_ids = tuple(
        participant.actor_id
        for participant in session.participants
        if participant.kind == ParticipantKind.HUMAN
    )
    human_actor_id_set = set(human_actor_ids)
    resolved_source_ids = resolved_player_action_ids(session)
    source_actions = tuple(
        action
        for action in session.authoritative_actions
        if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_id in human_actor_id_set
        and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE
        and action.action_id not in resolved_source_ids
    )
    source_action_by_id = {action.action_id: action for action in source_actions}
    initial_rule_check_receipts = tuple(
        action
        for action in session.authoritative_actions
        if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.structured_action.get("type")
        == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
        and (
            source_action := source_action_by_id.get(
                str(action.structured_action.get("source_player_action_id") or "")
            )
        )
        is not None
        and source_action.actor_id == action.actor_id
    )
    rule_check_receipts = tuple(
        effective_rule_check_receipt(session.authoritative_actions, receipt)
        for receipt in initial_rule_check_receipts
    )
    submitted_actor_ids = tuple(
        dict.fromkeys(action.actor_id for action in source_actions)
    )
    submitted_actor_id_set = set(submitted_actor_ids)
    waiting_actor_ids = tuple(
        actor_id for actor_id in human_actor_ids
        if actor_id not in submitted_actor_id_set
        and (
            session.participant_attendance.get(actor_id) is None
            or session.participant_attendance[actor_id].status != ParticipantAttendanceStatus.ABSENT
        )
    )
    source_action_id_set = set(source_action_by_id)
    pending_draft_source_ids = tuple(
        dict.fromkeys(
            source_id
            for draft in session.draft_actions
            if draft.review_status == ReviewStatus.PENDING
            and is_keeper_declaration_author(
                actor_id=draft.actor_id, actor_type=draft.actor_type, keeper_id=session.keeper_id,
            )
            for source_id in extract_source_player_action_ids(draft.structured_action)
            if source_id in source_action_id_set
        )
    )
    return PlayerTurnBatch(
        source_actions=source_actions,
        rule_check_receipts=rule_check_receipts,
        submitted_actor_ids=submitted_actor_ids,
        waiting_actor_ids=waiting_actor_ids,
        pending_draft_source_ids=pending_draft_source_ids,
    )


def finalized_rule_check_receipt_ids(session: SessionState) -> frozenset[str]:
    """An approved consequence closes adjustment of its original rule evidence."""
    resolved = resolved_player_action_ids(session) | environmental_damage_source_ids(session)
    return frozenset(
        action.action_id
        for action in session.authoritative_actions
        if action.structured_action.get("type") == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
        and action.structured_action.get("source_player_action_id") in resolved
    )


def require_rule_check_adjustment_open(session: SessionState, receipt_id: str) -> None:
    if receipt_id in finalized_rule_check_receipt_ids(session):
        raise ConflictError("rule_check_consequence_already_finalized")
    if receipt_id in pending_draft_rule_check_receipt_ids(session):
        raise ConflictError("rule_check_evidence_under_review")


def pending_draft_rule_check_receipt_ids(session: SessionState) -> frozenset[str]:
    sources = {
        source_id
        for draft in session.draft_actions
        if draft.review_status == ReviewStatus.PENDING
        and is_keeper_declaration_author(
            actor_id=draft.actor_id, actor_type=draft.actor_type, keeper_id=session.keeper_id,
        )
        for source_id in extract_source_player_action_ids(draft.structured_action)
    }
    return frozenset(
        action.action_id for action in session.authoritative_actions
        if action.structured_action.get("type") == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
        and action.structured_action.get("source_player_action_id") in sources
    )


def normalized_player_turn_version(session: SessionState) -> int:
    batch = inspect_player_turn(session)
    normalized_state_version = session.state_version - sum(
        _is_rebasable_turn_record(action)
        for action in (*batch.source_actions, *batch.rule_check_receipts)
    )
    # Prompt lifecycle records carry no effects; resolved receipts keep their
    # existing rebase rules, so actual character/world changes still invalidate.
    normalized_state_version -= (
        rebasable_san_check_action_count(session.authoritative_actions)
        + rebasable_combined_skill_check_action_count(session.authoritative_actions)
        + rebasable_opposed_check_action_count(session.authoritative_actions)
    )
    # Individual timed messages add validated private receipts, but do not
    # change turn eligibility, rules, positions, or any character state.
    normalized_state_version -= sum(len(entry.personal_receipts) for entry in session.timed_plot)
    return normalized_state_version


def build_player_turn_token(session: SessionState, *, actor_id: str | None = None) -> str:
    normalized_state_version = normalized_player_turn_version(session)
    if actor_id is not None:
        for action in session.authoritative_actions:
            record = action.structured_action.get(REMOTE_NARRATION_REBASE_KEY)
            if (not isinstance(record, dict) or action.invalidated_by_rollback_version is not None
                    or action.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
                    or action.actor_type != ActorType.KEEPER or action.actor_id != session.keeper_id
                    or action.structured_action.get("type") != KEEPER_NARRATION_ACTION_TYPE
                    or action.visibility_scope not in {VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET}
                    or actor_id in action.visible_to):
                continue
            actors, discount = record.get("actor_ids"), record.get("discount")
            if isinstance(actors, list) and actor_id in actors and type(discount) is int and 1 <= discount <= 9:
                normalized_state_version -= discount
    payload = {
        "session_id": session.session_id,
        "normalized_state_version": normalized_state_version,
        "session_status": session.status.value,
        "current_scene_id": session.current_scene.scene_id,
    }
    if actor_id is not None:
        payload["actor_id"] = actor_id
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]


def _matches_player_turn_token(session: SessionState, actor_id: str, token: str | None) -> bool:
    normalized = str(token or "").strip()
    return bool(normalized) and normalized in {
        build_player_turn_token(session, actor_id=actor_id), build_player_turn_token(session),
    }


def resolve_player_action_expected_version(
    session: SessionState,
    *,
    actor_id: str,
    expected_state_version: str | int | None,
    expected_turn_token: str | None,
) -> int:
    expected_version = _parse_expected_version(expected_state_version)
    if expected_version == session.state_version:
        _require_player_declaration_open(session, actor_id=actor_id)
        return expected_version
    if expected_version > session.state_version:
        raise ConflictError("player_turn_stale_state")
    if not _matches_player_turn_token(session, actor_id, expected_turn_token):
        raise ConflictError("player_turn_stale_state")
    _require_player_declaration_open(session, actor_id=actor_id)
    return session.state_version


def resolve_player_rule_check_expected_version(
    session: SessionState,
    *,
    actor_id: str,
    expected_state_version: str | int | None,
    expected_turn_token: str | None,
) -> tuple[int, str]:
    expected_version = _parse_expected_version(expected_state_version)
    source_action = _require_player_rule_check_open(session, actor_id=actor_id)
    if expected_version == session.state_version:
        return expected_version, source_action.action_id
    if expected_version > session.state_version:
        raise ConflictError("player_turn_stale_state")
    if not _matches_player_turn_token(session, actor_id, expected_turn_token):
        raise ConflictError("player_turn_stale_state")
    source_action = _require_player_rule_check_open(session, actor_id=actor_id)
    return session.state_version, source_action.action_id


def _parse_expected_version(expected_state_version: str | int | None) -> int:
    try:
        if expected_state_version is None:
            raise TypeError
        return int(expected_state_version)
    except (TypeError, ValueError) as exc:
        raise ConflictError("player_turn_state_version_required") from exc


def _require_player_declaration_open(
    session: SessionState,
    *,
    actor_id: str,
) -> None:
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("player_turn_requires_active_session")
    human_actor_ids = {
        participant.actor_id
        for participant in session.participants
        if participant.kind == ParticipantKind.HUMAN
    }
    if actor_id not in human_actor_ids:
        raise ValueError("player_turn_actor_not_human_investigator")
    batch = inspect_player_turn(session)
    own_actions = [
        action for action in batch.source_actions if action.actor_id == actor_id
    ]
    if own_actions:
        raise ConflictError("player_turn_actor_already_submitted")


def _require_player_rule_check_open(
    session: SessionState,
    *,
    actor_id: str,
) -> AuthoritativeAction:
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("player_turn_requires_active_session")
    batch = inspect_player_turn(session)
    own_actions = [
        action for action in batch.source_actions if action.actor_id == actor_id
    ]
    if not own_actions:
        raise ConflictError("player_turn_rule_check_requires_action")
    if len(own_actions) != 1:
        raise ConflictError("player_turn_rule_check_ambiguous_action")
    source_action = own_actions[0]
    if source_action.action_id in set(batch.pending_draft_source_ids):
        raise ConflictError("player_turn_rule_check_waiting_for_keeper")
    if source_action.action_id in set(batch.rule_check_source_ids):
        raise ConflictError("player_turn_rule_check_already_recorded")
    return source_action


def _is_rebasable_turn_record(action: AuthoritativeAction) -> bool:
    if action.structured_action.get("development_mark_added") is True:
        return False
    effects = action.effects
    has_declared_effects = any(
        (
            effects.scene_transitions,
            effects.clue_state_effects,
            effects.character_stat_effects,
            effects.inventory_effects,
            effects.financial_effects,
            effects.visibility_effects,
            effects.status_effects,
            effects.location_state_effects,
        )
    )
    return not (
        has_declared_effects
        or action.applied_effects
        or action.applied_beat_transitions
    )
