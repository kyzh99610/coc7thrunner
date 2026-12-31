"""Shared, read-only interpretation of declarations and final check evidence."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from coc_runner.domain.clue_discovery import KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    COMPANION_RELIEF_RECEIPT,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
    ReviewStatus,
    SessionState,
)
from coc_runner.domain.npc_dialogue import KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE
from coc_runner.domain.player_declaration import is_keeper_declaration_author, withdrawn_player_action_ids


PLAYER_DECLARATION_ACTION_TYPE = "free_text_action"
KEEPER_NARRATION_ACTION_TYPE = "keeper_narration"
KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE = "keeper_supervised_npc_social_resolution"
KEEPER_SCENE_TRANSITION_ACTION_TYPE = "keeper_supervised_scene_transition"
KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE = (
    "keeper_supervised_group_skill_check_resolution"
)
CHECK_PROMPT = "keeper_ordinary_check_prompt"
CHECK_CANCEL = "keeper_ordinary_check_cancel"
CHECK_CALL = "keeper_check_call"
CHECK_CALL_CANCEL = "keeper_check_call_cancel"
LUCK_CHECK = "luck"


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


def linked_action_id(action: AuthoritativeAction, field: str) -> str:
    return str(action.structured_action.get(field) or "").strip()


def is_pushed_rule_check_receipt(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        == DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
        and bool(linked_action_id(action, "push_authorization_action_id"))
    )


def is_final_adjustment(action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.structured_action.get("type")
        in {DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT}
        and bool(linked_action_id(action, "rule_check_receipt_action_id"))
    )


def effective_rule_check_receipt(
    actions: Iterable[AuthoritativeAction],
    initial_receipt: AuthoritativeAction,
) -> AuthoritativeAction:
    replacement_receipts = [
        action
        for action in actions
        if (is_pushed_rule_check_receipt(action) or is_final_adjustment(action))
        and linked_action_id(action, "rule_check_receipt_action_id")
        == initial_receipt.action_id
    ]
    if len(replacement_receipts) > 1:
        raise ConflictError("rule_check_duplicate_resolution_receipt")
    return replacement_receipts[0] if replacement_receipts else initial_receipt
