from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coc_runner.application import ai_sandbox_live_visible_summary_adapter
from coc_runner.application.ai_provider_contracts import AiTableRole, JsonObject, stable_json_dumps
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveSyntheticMemoryDigest,
)
from coc_runner.application.ai_sandbox_live_visible_summary_adapter import (
    AiSandboxLiveSyntheticMemoryDigestRef,
    AiSandboxLiveVisibleSummaryAdapter,
    AiSandboxLiveVisibleSummaryInput,
    AiSandboxLiveVisibleSummaryPolicy,
)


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
            "scene_id": "scene.fog_hotel_accounting_room",
            "title": "雾港旅店账房",
            "summary": "账房潮湿安静，柜台后散落着未整理的收据。",
            "phase": "investigation",
        },
        "recent_visible_timeline": [
            {
                "event_id": "event-1",
                "visibility_scope": "public",
                "text": "调查员进入账房并观察柜台。",
            }
        ],
        "pending_review_summary": {
            "pending_review_count": 1,
            "needs_explicit_approval_count": 1,
        },
        "operator_snapshot_digest": {
            "pending_review_count": 1,
            "unresolved_consequence_count": 1,
            "suggested_operator_next_actions": ["inspect_visible_boundary"],
        },
    }
    payload = {
        "session_id": "session-visible-adapter",
        "role": AiTableRole.KEEPER,
        "actor_id": None,
        "state_version": 7,
        "fingerprint": "keeper-context-fp",
        "context_payload": context_payload,
    }
    payload.update(overrides)
    return FakeAiTurnContext(**payload)


def _player_context(**overrides: object) -> FakeAiTurnContext:
    context_payload: JsonObject = {
        "current_scene": {
            "scene_id": "scene.fog_hotel_accounting_room",
            "title": "雾港旅店账房",
            "summary": "你站在账房门口，能看到潮湿柜台和几张散落收据。",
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
                "text": "调查员进入账房。",
            }
        ],
        "visible_clues": [
            {
                "title": "散落收据",
                "text": "几张收据被水汽打湿，但仍能辨认日期。",
            }
        ],
    }
    payload = {
        "session_id": "session-visible-adapter",
        "role": AiTableRole.PLAYER,
        "actor_id": "investigator-1",
        "state_version": 7,
        "fingerprint": "player-context-fp",
        "context_payload": context_payload,
    }
    payload.update(overrides)
    return FakeAiTurnContext(**payload)


def _digest(**overrides: object) -> AiSandboxLiveSyntheticMemoryDigestRef:
    payload = {
        "memory_fingerprint": "memory-fp-1",
        "visible_public_count": 2,
        "keeper_only_count": 1,
        "actor_private_count": 1,
        "character_count": 120,
        "budget_remaining": 8,
        "drift_risk_level": "low",
        "log_metadata": {"source": "synthetic-memory-digest"},
    }
    payload.update(overrides)
    return AiSandboxLiveSyntheticMemoryDigestRef(**payload)


def _request(**overrides: object) -> AiSandboxLiveVisibleSummaryInput:
    payload = {
        "session_id": "session-visible-adapter",
        "actor_id": "investigator-1",
        "role": "player",
        "round_index": 1,
        "base_state_version": 7,
        "context_like": _player_context(),
        "synthetic_memory_digest": _digest(),
        "expected_context_fingerprint": "player-context-fp",
    }
    payload.update(overrides)
    return AiSandboxLiveVisibleSummaryInput.build(**payload)


def _keeper_request(**overrides: object) -> AiSandboxLiveVisibleSummaryInput:
    payload = {
        "session_id": "session-visible-adapter",
        "actor_id": "keeper",
        "role": "keeper",
        "round_index": 1,
        "base_state_version": 7,
        "context_like": _keeper_context(),
        "synthetic_memory_digest": _digest(),
        "expected_context_fingerprint": "keeper-context-fp",
    }
    payload.update(overrides)
    return AiSandboxLiveVisibleSummaryInput.build(**payload)


def _export(request: AiSandboxLiveVisibleSummaryInput | None = None):
    return AiSandboxLiveVisibleSummaryAdapter().export_visible_summary(
        request or _request()
    )


def _codes(result) -> set[str]:
    return {error.code for error in result.validation.errors}


def _serialized(value: object) -> str:
    return stable_json_dumps(value).casefold()


def test_valid_keeper_context_like_fixture_exports_visible_summary_ref() -> None:
    result = _export(_keeper_request())

    assert result.ok is True
    assert result.visible_summary_ref is not None
    assert result.visible_summary_ref.role.value == "keeper"
    assert result.visible_summary_ref.actor_id == "keeper"
    assert result.summary is not None
    assert result.summary.review_focus


def test_valid_player_context_like_fixture_exports_visible_summary_ref() -> None:
    result = _export()

    assert result.ok is True
    assert result.visible_summary_ref is not None
    assert result.visible_summary_ref.role.value == "player"
    assert result.visible_summary_ref.actor_id == "investigator-1"
    assert result.summary is not None
    assert result.summary.available_safe_intents == ("observe", "ask", "inspect", "move")


def test_result_includes_state_context_summary_and_synthetic_memory_fingerprints() -> None:
    result = _export()
    assert result.visible_summary_ref is not None

    ref = result.visible_summary_ref
    assert ref.state_version == 7
    assert ref.context_fingerprint == "player-context-fp"
    assert ref.summary_fingerprint
    assert ref.synthetic_memory_fingerprint == "memory-fp-1"


def test_log_metadata_excludes_raw_summary_text() -> None:
    result = _export()
    assert result.summary is not None

    metadata_text = _serialized(result.to_log_metadata())

    assert "summary_text" not in metadata_text
    assert result.summary.summary_text.casefold() not in metadata_text


def test_log_metadata_excludes_raw_context() -> None:
    result = _export()

    metadata_text = _serialized(result.to_log_metadata())

    assert "context_payload" not in metadata_text
    assert "散落收据被水汽打湿" not in metadata_text


def test_missing_session_id_rejected() -> None:
    result = _export(_request(session_id=""))

    assert result.ok is False
    assert "missing_session_id" in _codes(result)


def test_missing_actor_id_rejected() -> None:
    result = _export(_request(actor_id=""))

    assert result.ok is False
    assert "missing_actor_id" in _codes(result)


def test_invalid_role_rejected() -> None:
    result = _export(_request(role="narrator"))

    assert result.ok is False
    assert "invalid_role" in _codes(result)


def test_round_index_zero_rejected() -> None:
    result = _export(_request(round_index=0))

    assert result.ok is False
    assert "invalid_round_index" in _codes(result)


def test_negative_base_state_version_rejected() -> None:
    result = _export(_request(base_state_version=-1))

    assert result.ok is False
    assert "invalid_base_state_version" in _codes(result)


def test_missing_context_like_rejected() -> None:
    result = _export(_request(context_like=None))

    assert result.ok is False
    assert "missing_context_like" in _codes(result)


def test_state_version_mismatch_returns_stale_violation() -> None:
    result = _export(_request(base_state_version=8))

    assert result.ok is False
    assert "visible_summary_stale" in _codes(result)


def test_expected_context_fingerprint_mismatch_returns_stale_violation() -> None:
    result = _export(_request(expected_context_fingerprint="different-context"))

    assert result.ok is False
    assert "visible_summary_stale" in _codes(result)


def test_missing_synthetic_memory_fingerprint_rejected_if_policy_requires_digest() -> None:
    result = _export(_request(synthetic_memory_digest=_digest(memory_fingerprint="")))

    assert result.ok is False
    assert "missing_synthetic_memory_fingerprint" in _codes(result)


def test_live_loop_synthetic_memory_digest_contract_can_be_used() -> None:
    live_digest = AiSandboxLiveSyntheticMemoryDigest(
        memory_fingerprint="live-memory-fp",
        visible_public_count=1,
        keeper_only_count=0,
        actor_private_count=1,
        character_count=50,
        budget_remaining=10,
        drift_risk_level="low",
    )

    result = _export(_request(synthetic_memory_digest=live_digest))

    assert result.ok is True
    assert result.visible_summary_ref is not None
    assert result.visible_summary_ref.synthetic_memory_fingerprint == "live-memory-fp"


def test_player_path_rejects_keeper_only_synthetic_memory_text_marker() -> None:
    result = _export(
        _request(
            synthetic_memory_digest=_digest(
                log_metadata={"keeper_only_text": "keeper-only synthetic memory leak"}
            )
        )
    )

    assert result.ok is False
    assert "secret_boundary_violation" in _codes(result)


def test_player_path_rejects_private_notes() -> None:
    payload = dict(_player_context().context_payload)
    payload["private_notes"] = "should not be player-visible"

    result = _export(_request(context_like=_player_context(context_payload=payload)))

    assert result.ok is False
    assert "secret_boundary_violation" in _codes(result)


def test_player_path_rejects_hidden_clue_or_secret_marker() -> None:
    payload = dict(_player_context().context_payload)
    payload["visible_clues"] = [
        {"title": "hidden_clue", "text": "AI_PLAYER_SECRET_MARKER"}
    ]

    result = _export(_request(context_like=_player_context(context_payload=payload)))

    assert result.ok is False
    assert "secret_boundary_violation" in _codes(result)


def test_raw_context_model_or_provider_markers_rejected() -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        payload = dict(_player_context().context_payload)
        payload["current_scene"] = {"summary": marker}

        result = _export(_request(context_like=_player_context(context_payload=payload)))

        assert result.ok is False
        assert "secret_boundary_violation" in _codes(result)


def test_direct_mutate_approve_or_table_loop_markers_rejected() -> None:
    for marker in ("execute_directly", "mutate_state", "approve_immediately", "table-loop"):
        payload = dict(_player_context().context_payload)
        payload["current_scene"] = {"summary": marker}

        result = _export(_request(context_like=_player_context(context_payload=payload)))

        assert result.ok is False
        assert "direct_mutation_marker_rejected" in _codes(result)


def test_keeper_path_can_include_keeper_review_focus_metadata_safely() -> None:
    result = _export(_keeper_request())

    assert result.ok is True
    assert result.summary is not None
    assert result.summary.review_focus
    assert result.summary.pending_decisions
    assert "review_focus" not in _serialized(result.to_log_metadata())


def test_player_output_excludes_keeper_structured_fields() -> None:
    result = _export()
    assert result.summary is not None

    payload = result.to_shim_visible_summary_payload()

    assert "review_focus" not in payload
    assert "visible_risks" not in payload
    assert "pending_decisions" not in payload
    assert "suggested_checks" not in payload
    assert "scene_pressure" not in payload


def test_synthetic_memory_digest_metadata_included_as_fingerprint_and_counts_only() -> None:
    result = _export()
    assert result.visible_summary_ref is not None

    metadata = result.visible_summary_ref.log_metadata or {}

    assert metadata["synthetic_memory_fingerprint"] == "memory-fp-1"
    assert metadata["visible_public_count"] == "2"
    assert metadata["keeper_only_count"] == "1"
    assert "raw_memory_text" not in _serialized(metadata)


def test_shim_compatible_json_dict_contains_expected_fingerprints() -> None:
    result = _export()
    assert result.visible_summary_ref is not None

    payload = result.to_shim_visible_summary_payload()

    assert payload["context_fingerprint"] == "player-context-fp"
    assert payload["summary_fingerprint"] == result.visible_summary_ref.summary_fingerprint
    assert payload["synthetic_memory_fingerprint"] == "memory-fp-1"
    assert payload["round_index"] == 1


def test_shim_compatible_json_dict_contains_no_raw_or_secret_markers() -> None:
    result = _export()

    payload_text = _serialized(result.to_shim_visible_summary_payload())

    for marker in (
        "raw_context",
        "raw_model_output",
        "raw_provider_envelope",
        "secret_state_refs",
        "private_notes",
        "ai_player_secret_marker",
        "keeper_operator_turn_snapshot",
    ):
        assert marker not in payload_text


def test_same_input_produces_deterministic_summary_fingerprint() -> None:
    first = _export()
    second = _export()
    assert first.visible_summary_ref is not None
    assert second.visible_summary_ref is not None

    assert first.visible_summary_ref.summary_fingerprint == second.visible_summary_ref.summary_fingerprint


def test_changing_visible_scene_changes_summary_fingerprint() -> None:
    first = _export()
    payload = dict(_player_context().context_payload)
    payload["current_scene"] = {
        "scene_id": "scene.fog_hotel_kitchen",
        "title": "雾港旅店厨房",
        "summary": "厨房里炉火将熄，水汽贴着窗户。",
        "phase": "investigation",
    }
    second = _export(_request(context_like=_player_context(context_payload=payload)))
    assert first.visible_summary_ref is not None
    assert second.visible_summary_ref is not None

    assert first.visible_summary_ref.summary_fingerprint != second.visible_summary_ref.summary_fingerprint


def test_changing_synthetic_memory_fingerprint_changes_adapter_result_metadata() -> None:
    first = _export()
    second = _export(_request(synthetic_memory_digest=_digest(memory_fingerprint="memory-fp-2")))
    assert first.visible_summary_ref is not None
    assert second.visible_summary_ref is not None

    assert first.visible_summary_ref.summary_fingerprint == second.visible_summary_ref.summary_fingerprint
    assert (
        first.visible_summary_ref.synthetic_memory_fingerprint
        != second.visible_summary_ref.synthetic_memory_fingerprint
    )


def test_invalid_result_metadata_excludes_raw_context_or_summary() -> None:
    payload = dict(_player_context().context_payload)
    payload["private_notes"] = "raw secret text"
    result = _export(_request(context_like=_player_context(context_payload=payload)))

    metadata_text = _serialized(result.to_log_metadata())

    assert "raw secret text" not in metadata_text
    assert "summary_text" not in metadata_text
    assert "context_payload" not in metadata_text


def test_policy_rejects_context_role_mismatch() -> None:
    request = _request(context_like=_keeper_context())

    result = AiSandboxLiveVisibleSummaryPolicy().validate_input(request)

    assert result.is_valid is False
    assert any(error.code == "context_role_mismatch" for error in result.errors)


def test_adapter_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_visible_summary_adapter.__file__).read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "repository" not in source.lower()
    assert "sqlite" not in source.lower()


def test_adapter_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_live_visible_summary_adapter.__file__).read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_adapter_has_no_api_table_loop_or_ui_import() -> None:
    source = Path(ai_sandbox_live_visible_summary_adapter.__file__).read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "electron" not in source.lower()
