from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_provider_contracts import (
    AiTableRole,
    JsonObject,
    stable_fingerprint,
    stable_json_dumps,
)
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.clue_action_reference import clue_reference_payload
from coc_runner.domain.archived_clue_reference import archived_clue_reference_payload
from coc_runner.domain.npc_conversation import (
    VisibleNpcConversation, npc_conversation_context_lines, npc_conversation_reference_payload,
)


@dataclass(frozen=True)
class AiTurnContext:
    session_id: str
    state_version: int
    role: AiTableRole
    actor_id: str | None
    role_scoped_projection_payload: JsonObject
    keeper_operator_turn_snapshot: JsonObject | None
    recent_visible_timeline: list[JsonObject]
    pending_review_summary: JsonObject | None
    context_payload: JsonObject
    fingerprint: str

    def to_payload(self) -> JsonObject:
        payload: JsonObject = {
            "identity": {
                "session_id": self.session_id,
                "state_version": self.state_version,
                "role": self.role.value,
                "actor_id": self.actor_id,
            },
            "role_scoped_projection_payload": self.role_scoped_projection_payload,
            "recent_visible_timeline": self.recent_visible_timeline,
            "context_payload": self.context_payload,
            "fingerprint": self.fingerprint,
        }
        if self.role == AiTableRole.KEEPER and self.keeper_operator_turn_snapshot is not None:
            payload["keeper_operator_turn_snapshot"] = self.keeper_operator_turn_snapshot
        if self.pending_review_summary is not None:
            payload["pending_review_summary"] = self.pending_review_summary
        return payload

    def to_stable_json(self) -> str:
        return stable_json_dumps(self.to_payload())


class AiTurnContextBuilder:
    def __init__(self, session_service: SessionService) -> None:
        self._session_service = session_service

    def build_context(
        self,
        session_id: str,
        *,
        role: AiTableRole,
        actor_id: str | None = None,
    ) -> AiTurnContext:
        if role == AiTableRole.KEEPER:
            view = self._session_service.get_session_view(
                session_id,
                viewer_id=None,
                viewer_role=ViewerRole.KEEPER,
            )
            view_payload = view.model_dump(mode="json")
            return self._build_keeper_context(view_payload=view_payload)

        if actor_id is None:
            raise ValueError("actor_id is required for player AI context")
        view = self._session_service.get_session_view(
            session_id,
            viewer_id=actor_id,
            viewer_role=ViewerRole.INVESTIGATOR,
        )
        view_payload = view.model_dump(mode="json")
        return self._build_player_context(view_payload=view_payload)

    def _build_keeper_context(self, *, view_payload: JsonObject) -> AiTurnContext:
        canonical_projection = view_payload.get("canonical_projection") or {}
        keeper_snapshot = canonical_projection.get("keeper_operator_turn_snapshot")
        recent_visible_timeline = _recent_visible_timeline(view_payload)
        pending_review_summary = _pending_review_summary(view_payload)
        role_scoped_projection_payload: JsonObject = {
            "session_id": view_payload.get("session_id"),
            "viewer_role": view_payload.get("viewer_role"),
            "state_version": view_payload.get("state_version"),
            "current_scene": _scene_payload(view_payload),
            "participants": _participant_summaries(view_payload),
            "visible_draft_actions": _draft_summaries(view_payload),
            "keeper_workflow": _keeper_workflow_summary(view_payload),
            "canonical_projection_digest": _keeper_projection_digest(canonical_projection),
        }
        context_payload: JsonObject = {
            "identity": {
                "session_id": view_payload.get("session_id"),
                "state_version": view_payload.get("state_version"),
                "role": AiTableRole.KEEPER.value,
                "actor_id": None,
            },
            "current_scene": role_scoped_projection_payload["current_scene"],
            "participants": role_scoped_projection_payload["participants"],
            "recent_visible_timeline": recent_visible_timeline,
            "pending_review_summary": pending_review_summary,
            "operator_snapshot_digest": _keeper_snapshot_digest(keeper_snapshot),
        }
        _include_npc_context(context_payload, view_payload)
        if view_payload.get("campaign_settings") is not None:
            role_scoped_projection_payload["campaign_settings"] = view_payload["campaign_settings"]
            context_payload["campaign_settings"] = view_payload["campaign_settings"]
        fingerprint = stable_fingerprint(
            {
                "role": AiTableRole.KEEPER.value,
                "role_scoped_projection_payload": role_scoped_projection_payload,
                "keeper_operator_turn_snapshot": keeper_snapshot,
                "recent_visible_timeline": recent_visible_timeline,
                "pending_review_summary": pending_review_summary,
                "context_payload": context_payload,
            }
        )
        return AiTurnContext(
            session_id=str(view_payload["session_id"]),
            state_version=int(view_payload["state_version"]),
            role=AiTableRole.KEEPER,
            actor_id=None,
            role_scoped_projection_payload=role_scoped_projection_payload,
            keeper_operator_turn_snapshot=keeper_snapshot if isinstance(keeper_snapshot, dict) else None,
            recent_visible_timeline=recent_visible_timeline,
            pending_review_summary=pending_review_summary,
            context_payload=context_payload,
            fingerprint=fingerprint,
        )

    def _build_player_context(self, *, view_payload: JsonObject) -> AiTurnContext:
        actor_id = view_payload.get("viewer_id")
        recent_visible_timeline = _recent_visible_timeline(view_payload)
        role_scoped_projection_payload: JsonObject = {
            "session_id": view_payload.get("session_id"),
            "viewer_id": actor_id,
            "viewer_role": view_payload.get("viewer_role"),
            "state_version": view_payload.get("state_version"),
            "current_scene": _scene_payload(view_payload),
            "participants": _participant_summaries(view_payload),
            "own_character_state": _player_character_state(view_payload),
            "visible_events": recent_visible_timeline,
            "visible_draft_actions": _draft_summaries(view_payload),
        }
        context_payload: JsonObject = {
            "identity": {
                "session_id": view_payload.get("session_id"),
                "state_version": view_payload.get("state_version"),
                "role": AiTableRole.PLAYER.value,
                "actor_id": actor_id,
            },
            "current_scene": role_scoped_projection_payload["current_scene"],
            "own_character_state": role_scoped_projection_payload["own_character_state"],
            "recent_visible_timeline": recent_visible_timeline,
        }
        _include_npc_context(context_payload, view_payload)
        if view_payload.get("campaign_settings") is not None:
            role_scoped_projection_payload["campaign_settings"] = view_payload["campaign_settings"]
            context_payload["campaign_settings"] = view_payload["campaign_settings"]
        fingerprint = stable_fingerprint(
            {
                "role": AiTableRole.PLAYER.value,
                "role_scoped_projection_payload": role_scoped_projection_payload,
                "recent_visible_timeline": recent_visible_timeline,
                "context_payload": context_payload,
            }
        )
        return AiTurnContext(
            session_id=str(view_payload["session_id"]),
            state_version=int(view_payload["state_version"]),
            role=AiTableRole.PLAYER,
            actor_id=str(actor_id) if actor_id is not None else None,
            role_scoped_projection_payload=role_scoped_projection_payload,
            keeper_operator_turn_snapshot=None,
            recent_visible_timeline=recent_visible_timeline,
            pending_review_summary=None,
            context_payload=context_payload,
            fingerprint=fingerprint,
        )


def _include_npc_context(context: JsonObject, view: JsonObject) -> None:
    fields = (
        "npc_id", "name", "role", "known_to_investigators", "stance",
        "present_in_scene", "active_scene_id", "combat_status", "current_hit_points",
    )
    npcs = (view.get("canonical_projection") or {}).get("npcs") or []
    if npcs:
        context["npc_states"] = [
            {field: npc[field] for field in fields if field in npc}
            for npc in npcs if isinstance(npc, dict)
        ]
    records = [VisibleNpcConversation.model_validate(item) for item in view.get("visible_npc_conversations") or []]
    if records:
        context["npc_conversation_lines"] = npc_conversation_context_lines(records)


def _scene_payload(view_payload: JsonObject) -> JsonObject:
    scene = view_payload.get("current_scene") or {}
    return {
        "scene_id": scene.get("scene_id"),
        "title": scene.get("title"),
        "summary": scene.get("summary"),
        "phase": scene.get("phase"),
    }


def _participant_summaries(view_payload: JsonObject) -> list[JsonObject]:
    participants = view_payload.get("participants") or []
    summaries = [
        {
            "actor_id": participant.get("actor_id"),
            "display_name": participant.get("display_name"),
            "kind": participant.get("kind"),
        }
        for participant in participants
        if isinstance(participant, dict)
    ]
    return sorted(summaries, key=lambda item: str(item.get("actor_id") or ""))


def _recent_visible_timeline(view_payload: JsonObject, *, limit: int = 5) -> list[JsonObject]:
    events = [
        event
        for event in view_payload.get("visible_events") or []
        if isinstance(event, dict)
    ]
    recent_events = events[-limit:]
    return [
        {
            "event_id": event.get("event_id"),
            "event_type": event.get("event_type"),
            "actor_id": event.get("actor_id"),
            "actor_type": event.get("actor_type"),
            "visibility_scope": event.get("visibility_scope"),
            "text": event.get("text"),
            "is_authoritative": event.get("is_authoritative"),
            **npc_conversation_reference_payload(event.get("structured_payload") or {}),
            **clue_reference_payload(event.get("structured_payload") or {}),
            **archived_clue_reference_payload(event.get("structured_payload") or {}),
        }
        for event in recent_events
    ]


def _draft_summaries(view_payload: JsonObject) -> list[JsonObject]:
    drafts = [
        draft
        for draft in view_payload.get("visible_draft_actions") or []
        if isinstance(draft, dict)
    ]
    summaries = [
        {
            "draft_id": draft.get("draft_id"),
            "actor_id": draft.get("actor_id"),
            "actor_type": draft.get("actor_type"),
            "review_status": draft.get("review_status"),
            "risk_level": draft.get("risk_level"),
            "requires_explicit_approval": draft.get("requires_explicit_approval"),
            "created_at_version": draft.get("created_at_version"),
        }
        for draft in drafts
    ]
    return sorted(
        summaries,
        key=lambda item: (
            int(item.get("created_at_version") or 0),
            str(item.get("draft_id") or ""),
        ),
    )


def _pending_review_summary(view_payload: JsonObject) -> JsonObject:
    draft_summaries = _draft_summaries(view_payload)
    pending_drafts = [
        draft
        for draft in draft_summaries
        if draft.get("review_status") == "pending"
    ]
    return {
        "pending_review_count": len(pending_drafts),
        "pending_draft_ids": sorted(
            str(draft.get("draft_id"))
            for draft in pending_drafts
            if draft.get("draft_id") is not None
        ),
        "needs_explicit_approval_count": sum(
            1 for draft in pending_drafts if draft.get("requires_explicit_approval") is True
        ),
    }


def _keeper_workflow_summary(view_payload: JsonObject) -> JsonObject:
    workflow = view_payload.get("keeper_workflow") or {}
    active_prompts = workflow.get("active_prompts") or []
    unresolved_objectives = workflow.get("unresolved_objectives") or []
    return {
        "active_prompt_ids": sorted(
            str(prompt.get("prompt_id"))
            for prompt in active_prompts
            if isinstance(prompt, dict) and prompt.get("prompt_id") is not None
        ),
        "unresolved_objective_ids": sorted(
            str(objective.get("objective_id"))
            for objective in unresolved_objectives
            if isinstance(objective, dict) and objective.get("objective_id") is not None
        ),
    }


def _keeper_projection_digest(canonical_projection: JsonObject) -> JsonObject:
    snapshot = canonical_projection.get("keeper_operator_turn_snapshot") or {}
    return {
        "active_scene_id": canonical_projection.get("active_scene_id"),
        "active_beat_id": canonical_projection.get("active_beat_id"),
        "snapshot_state_version": snapshot.get("state_version") if isinstance(snapshot, dict) else None,
        "top_source_index_keys": snapshot.get("top_source_index_keys", [])
        if isinstance(snapshot, dict)
        else [],
        "top_relation_keys": snapshot.get("top_relation_keys", [])
        if isinstance(snapshot, dict)
        else [],
        "top_coverage_keys": snapshot.get("top_coverage_keys", [])
        if isinstance(snapshot, dict)
        else [],
    }


def _keeper_snapshot_digest(snapshot: Any) -> JsonObject:
    if not isinstance(snapshot, dict):
        return {
            "suggested_operator_next_actions": ["no_immediate_action"],
            "pending_review_count": 0,
        }
    return {
        "state_version": snapshot.get("state_version"),
        "active_scene_id": snapshot.get("active_scene_id"),
        "active_beat_id": snapshot.get("active_beat_id"),
        "pending_review_count": snapshot.get("pending_review_count", 0),
        "unresolved_consequence_count": snapshot.get("unresolved_consequence_count", 0),
        "suggested_operator_next_actions": snapshot.get("suggested_operator_next_actions") or [],
    }


def _player_character_state(view_payload: JsonObject) -> JsonObject | None:
    character_state = view_payload.get("own_character_state")
    if not isinstance(character_state, dict):
        return None
    return {
        "actor_id": character_state.get("actor_id"),
        "current_hit_points": character_state.get("current_hit_points"),
        "current_magic_points": character_state.get("current_magic_points"),
        "current_sanity": character_state.get("current_sanity"),
        "inventory": character_state.get("inventory") or [],
        "status_effects": character_state.get("status_effects") or [],
        "temporary_conditions": character_state.get("temporary_conditions") or [],
        "heavy_wound_active": character_state.get("heavy_wound_active"),
        "is_unconscious": character_state.get("is_unconscious"),
        "is_dying": character_state.get("is_dying"),
        "is_stable": character_state.get("is_stable"),
    }
