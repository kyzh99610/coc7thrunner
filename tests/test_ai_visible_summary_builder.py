from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coc_runner.application import ai_visible_summary_builder
from coc_runner.application.ai_provider_contracts import AiTableRole, JsonObject, stable_json_dumps
from coc_runner.application.ai_visible_summary import VisibleSummaryPolicy
from coc_runner.application.ai_visible_summary_builder import AiVisibleSummaryBuilder


@dataclass(frozen=True)
class FakeAiTurnContext:
    session_id: str
    role: AiTableRole
    actor_id: str | None
    state_version: int
    fingerprint: str
    context_payload: JsonObject


def _keeper_context(**overrides: object) -> FakeAiTurnContext:
    context_payload: JsonObject = {
        "current_scene": {
            "scene_id": "scene.old_house_foyer",
            "title": "旧宅门厅",
            "summary": "门厅潮湿阴冷，落灰书架旁有一扇半掩木门。",
            "phase": "investigation",
        },
        "recent_visible_timeline": [
            {
                "event_id": "event-1",
                "visibility_scope": "public",
                "text": "调查员进入旧宅门厅并观察潮湿足迹。",
            }
        ],
        "pending_review_summary": {
            "pending_review_count": 1,
            "pending_draft_ids": ["draft-1"],
            "needs_explicit_approval_count": 1,
        },
        "operator_snapshot_digest": {
            "pending_review_count": 1,
            "unresolved_consequence_count": 1,
            "suggested_operator_next_actions": ["inspect_keeper_visibility"],
        },
    }
    payload = {
        "session_id": "session-visible-summary-builder",
        "role": AiTableRole.KEEPER,
        "actor_id": None,
        "state_version": 7,
        "fingerprint": "keeper-context-v1",
        "context_payload": context_payload,
    }
    payload.update(overrides)
    return FakeAiTurnContext(**payload)


def _player_context(**overrides: object) -> FakeAiTurnContext:
    context_payload: JsonObject = {
        "current_scene": {
            "scene_id": "scene.old_house_foyer",
            "title": "旧宅门厅",
            "summary": "你站在门厅，能看到落灰书架、半掩木门和潮湿足迹。",
            "phase": "investigation",
        },
        "own_character_state": {
            "actor_id": "investigator-1",
            "current_hit_points": 10,
            "current_magic_points": 8,
            "current_sanity": 55,
            "temporary_conditions": ["紧张"],
            "status_effects": [],
            "heavy_wound_active": False,
            "is_unconscious": False,
            "is_dying": False,
        },
        "recent_visible_timeline": [
            {
                "event_id": "event-1",
                "visibility_scope": "public",
                "text": "调查员进入旧宅门厅。",
            },
            {
                "event_id": "event-secret",
                "visibility_scope": "keeper_only",
                "text": "keeper_operator_turn_snapshot 不应出现。",
            },
        ],
        "visible_clues": [
            {
                "title": "潮湿足迹",
                "text": "足迹从门口延伸到半掩木门附近。",
            }
        ],
    }
    payload = {
        "session_id": "session-visible-summary-builder",
        "role": AiTableRole.PLAYER,
        "actor_id": "investigator-1",
        "state_version": 7,
        "fingerprint": "player-context-v1",
        "context_payload": context_payload,
    }
    payload.update(overrides)
    return FakeAiTurnContext(**payload)


def _build(context: FakeAiTurnContext):
    result = AiVisibleSummaryBuilder().build_from_context(context)
    assert result.summary is not None
    return result


def test_keeper_builder_creates_valid_summary_from_minimal_context() -> None:
    result = _build(_keeper_context())

    assert result.is_valid is True
    assert result.summary.role == AiTableRole.KEEPER
    assert result.summary.actor_id is None
    assert "旧宅门厅" in result.summary.summary_text
    assert result.summary.redaction_policy == "keeper_role_scoped_context_only"


def test_keeper_builder_includes_structured_fields() -> None:
    summary = _build(_keeper_context()).summary

    assert summary.review_focus
    assert summary.visible_risks
    assert summary.pending_decisions
    assert summary.suggested_checks == ("观察", "侦查", "聆听", "灵感")
    assert summary.scene_pressure is not None


def test_keeper_builder_output_passes_visible_summary_policy() -> None:
    summary = _build(_keeper_context()).summary

    validation = VisibleSummaryPolicy().validate(summary)

    assert validation.is_valid is True
    assert validation.policy_decision == "allow_contract"


def test_keeper_builder_binds_state_version_and_context_fingerprint() -> None:
    context = _keeper_context(state_version=9, fingerprint="keeper-fingerprint-9")
    summary = _build(context).summary

    assert summary.state_version == 9
    assert summary.context_fingerprint == "keeper-fingerprint-9"
    assert summary.is_fresh_for(9, "keeper-fingerprint-9") is True


def test_keeper_builder_summary_fingerprint_is_stable_for_equivalent_context() -> None:
    first = _build(_keeper_context()).summary
    second = _build(_keeper_context()).summary

    assert first.summary_fingerprint == second.summary_fingerprint


def test_keeper_builder_summary_fingerprint_changes_when_scene_changes() -> None:
    first = _build(_keeper_context()).summary
    changed_payload = dict(_keeper_context().context_payload)
    changed_payload["current_scene"] = {
        "scene_id": "scene.old_house_library",
        "title": "旧宅书房",
        "summary": "书房里堆着发霉书页和一盏将熄的煤油灯。",
        "phase": "investigation",
    }
    second = _build(_keeper_context(context_payload=changed_payload)).summary

    assert first.summary_fingerprint != second.summary_fingerprint


def test_keeper_builder_caps_long_timeline_and_pending_review_input() -> None:
    context_payload = dict(_keeper_context().context_payload)
    context_payload["recent_visible_timeline"] = [
        {
            "event_id": f"event-{index}",
            "visibility_scope": "public",
            "text": "很长的可见事件" * 60,
        }
        for index in range(20)
    ]
    context_payload["pending_review_summary"] = {
        "pending_review_count": 99,
        "pending_draft_ids": [f"draft-{index}" for index in range(30)],
        "needs_explicit_approval_count": 12,
    }

    summary = _build(_keeper_context(context_payload=context_payload)).summary

    assert len(summary.summary_text) <= 800
    assert len(summary.review_focus) <= 8
    assert "draft-29" not in stable_json_dumps(summary.to_prompt_payload())


def test_keeper_builder_redacts_forbidden_markers_from_extracted_text() -> None:
    context_payload = dict(_keeper_context().context_payload)
    context_payload["current_scene"] = {
        "title": "旧宅门厅",
        "summary": "raw_context source_index secret_state_refs 不应进入摘要。",
        "phase": "investigation",
    }

    summary = _build(_keeper_context(context_payload=context_payload)).summary
    payload_text = stable_json_dumps(summary.to_prompt_payload()).lower()

    assert "raw_context" not in payload_text
    assert "source_index" not in payload_text
    assert "secret_state_refs" not in payload_text


def test_keeper_builder_does_not_include_raw_executable_draft_payload() -> None:
    context_payload = dict(_keeper_context().context_payload)
    context_payload["visible_draft_actions"] = [
        {
            "draft_id": "draft-secret",
            "structured_action_payload": {
                "type": "mutate_state",
                "private_notes": "不要进入摘要",
            },
        }
    ]

    summary = _build(_keeper_context(context_payload=context_payload)).summary
    payload_text = stable_json_dumps(summary.to_prompt_payload()).lower()

    assert "draft-secret" not in payload_text
    assert "mutate_state" not in payload_text
    assert "private_notes" not in payload_text


def test_keeper_log_metadata_excludes_raw_summary_and_structured_text() -> None:
    summary = _build(_keeper_context()).summary

    metadata_text = stable_json_dumps(summary.to_log_metadata())

    assert summary.summary_text not in metadata_text
    assert summary.review_focus[0] not in metadata_text
    assert summary.visible_risks[0] not in metadata_text
    assert summary.pending_decisions[0] not in metadata_text
    assert summary.summary_fingerprint in metadata_text


def test_player_builder_creates_valid_summary_from_minimal_context() -> None:
    result = _build(_player_context())

    assert result.is_valid is True
    assert result.summary.role == AiTableRole.PLAYER
    assert result.summary.actor_id == "investigator-1"
    assert "旧宅门厅" in result.summary.summary_text
    assert result.summary.redaction_policy == "investigator_visible_context_only"


def test_player_builder_requires_actor_id() -> None:
    result = AiVisibleSummaryBuilder().build_from_context(_player_context(actor_id=None))

    assert result.is_valid is False
    assert result.summary is None
    assert any(error.code == "player_actor_required" for error in result.errors)


def test_player_builder_includes_safe_intents() -> None:
    summary = _build(_player_context()).summary

    assert summary.available_safe_intents == ("observe", "ask", "inspect", "move")


def test_player_builder_includes_own_status_from_character_state() -> None:
    summary = _build(_player_context()).summary

    assert summary.own_status is not None
    assert "HP 10" in summary.own_status
    assert "MP 8" in summary.own_status
    assert "SAN 55" in summary.own_status
    assert "紧张" in summary.own_status


def test_player_builder_includes_only_visible_timeline() -> None:
    summary = _build(_player_context()).summary

    assert summary.recent_visible_events == ("调查员进入旧宅门厅。",)
    assert "keeper_operator_turn_snapshot" not in stable_json_dumps(summary.to_prompt_payload())


def test_player_builder_excludes_keeper_snapshot() -> None:
    context_payload = dict(_player_context().context_payload)
    context_payload["keeper_operator_turn_snapshot"] = {
        "AI_PLAYER_SECRET_MARKER": "should not leak"
    }

    summary = _build(_player_context(context_payload=context_payload)).summary
    payload_text = stable_json_dumps(summary.to_prompt_payload())

    assert "keeper_operator_turn_snapshot" not in payload_text
    assert "AI_PLAYER_SECRET_MARKER" not in payload_text


def test_player_builder_excludes_source_spine_private_notes_and_secret_refs() -> None:
    context_payload = dict(_player_context().context_payload)
    context_payload.update(
        {
            "source_index": "do not leak",
            "relation": "do not leak",
            "typed_relation_group": "do not leak",
            "coverage": "do not leak",
            "typed_coverage_group": "do not leak",
            "owner_coverage": "do not leak",
            "private_notes": "do not leak",
            "secret_state_refs": "do not leak",
            "visible_clues": [
                {"title": "source_index", "text": "secret_state_refs"},
                {"title": "潮湿足迹", "text": "足迹延伸到半掩木门附近。"},
            ],
        }
    )

    summary = _build(_player_context(context_payload=context_payload)).summary
    payload_text = stable_json_dumps(summary.to_prompt_payload()).lower()

    for marker in (
        "source_index",
        "relation",
        "typed_relation_group",
        "coverage",
        "typed_coverage_group",
        "owner_coverage",
        "private_notes",
        "secret_state_refs",
    ):
        assert marker not in payload_text
    assert "潮湿足迹" in payload_text


def test_player_builder_output_passes_visible_summary_policy() -> None:
    summary = _build(_player_context()).summary

    validation = VisibleSummaryPolicy().validate(summary)

    assert validation.is_valid is True


def test_player_builder_binds_state_version_and_context_fingerprint() -> None:
    context = _player_context(state_version=12, fingerprint="player-fingerprint-12")
    summary = _build(context).summary

    assert summary.state_version == 12
    assert summary.context_fingerprint == "player-fingerprint-12"
    assert summary.is_fresh_for(12, "player-fingerprint-12") is True


def test_player_log_metadata_excludes_raw_summary_and_visible_clue_text() -> None:
    summary = _build(_player_context()).summary

    metadata_text = stable_json_dumps(summary.to_log_metadata())

    assert summary.summary_text not in metadata_text
    assert summary.visible_clues[0] not in metadata_text
    assert summary.recent_visible_events[0] not in metadata_text
    assert summary.summary_fingerprint in metadata_text


def test_builder_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_visible_summary_builder.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_builder_has_no_provider_adapter_dependency() -> None:
    source = Path(ai_visible_summary_builder.__file__).read_text(encoding="utf-8")

    assert "ai_provider_envelope" not in source
    assert "ai_turn_agents" not in source
    assert "AiModelOutputAdapter" not in source
    assert "ProviderModelAgent" not in source


def test_builder_does_not_import_shim() -> None:
    source = Path(ai_visible_summary_builder.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source


def test_builder_does_not_import_api_routes() -> None:
    source = Path(ai_visible_summary_builder.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()


def test_existing_compact_local_shim_path_is_unaffected() -> None:
    shim_path = Path(__file__).resolve().parents[1] / "scripts" / "local_provider_generate_shim.py"
    source = shim_path.read_text(encoding="utf-8")

    assert "AiVisibleSummaryBuilder" not in source
    assert "ai_visible_summary_builder" not in source
