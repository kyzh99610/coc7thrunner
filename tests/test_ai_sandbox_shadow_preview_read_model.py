from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from coc_runner.application import ai_sandbox_shadow_preview_read_model
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
)
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
    AiSandboxShadowMemoryVisibility,
    AiSandboxShadowPreviewPolicy,
    AiSandboxShadowPreviewRequest,
    AiSandboxShadowPreviewStopReason,
)
from coc_runner.application.ai_sandbox_shadow_preview_read_model import (
    build_shadow_preview_read_model,
)


_GENERATED_AT = datetime(2026, 5, 12, 12, 0, tzinfo=UTC)


def _keeper(**overrides: object) -> AiSandboxActorPlan:
    payload = {
        "actor_id": "keeper",
        "display_name": "Keeper",
        "role": AiSandboxActorRole.KEEPER,
        "order": 1,
        "model_profile": "local-qwen36",
    }
    payload.update(overrides)
    return AiSandboxActorPlan.build(**payload)


def _player(actor_id: str = "ai-investigator-1", **overrides: object) -> AiSandboxActorPlan:
    payload = {
        "actor_id": actor_id,
        "display_name": actor_id,
        "role": AiSandboxActorRole.PLAYER,
        "order": 2,
        "model_profile": "local-qwen36",
    }
    payload.update(overrides)
    return AiSandboxActorPlan.build(**payload)


def _plan(max_rounds: int = 2):
    request = AiSandboxShadowPreviewRequest.build(
        session_id="session-shadow-read-model",
        scenario_title="雾港旅店的低语",
        scene_label="旅店账房",
        base_state_version=2,
        actors=(
            _keeper(order=1),
            _player("ai-investigator-1", order=2),
            _player("ai-investigator-2", order=3),
        ),
        max_rounds=max_rounds,
        drift_warning_acknowledged=True,
        model_profile="local-qwen36",
        base_url="http://127.0.0.1:11500",
        output_artifact_dir="build-artifacts/local-model-baseline/phase15h",
    )
    return AiSandboxShadowPreviewPolicy().build_plan(request)


def _memory(
    entry_id: str = "memory-1",
    round_index: int = 1,
    actor_id: str | None = "ai-investigator-1",
    role: AiSandboxActorRole = AiSandboxActorRole.PLAYER,
    summary: str = "调查员继续围绕欠条和账房文件提出观察意图。",
    **overrides: object,
) -> AiSandboxShadowMemoryEntry:
    payload = {
        "entry_id": entry_id,
        "round_index": round_index,
        "actor_id": actor_id,
        "role": role,
        "summary": summary,
        "action_label": "shadow_observe",
        "visibility": AiSandboxShadowMemoryVisibility.PUBLIC,
        "source_proposal_fingerprint": f"proposal-{entry_id}",
        "source_visible_summary_fingerprint": f"summary-{entry_id}",
        "not_authoritative": True,
        "metadata": {"kind": "shadow_memory"},
    }
    payload.update(overrides)
    return AiSandboxShadowMemoryEntry.build(**payload)


def _build(*entries: AiSandboxShadowMemoryEntry, max_rounds: int = 2):
    return build_shadow_preview_read_model(
        plan=_plan(max_rounds=max_rounds),
        memory_entries=entries,
        generated_at=_GENERATED_AT,
    )


def test_builds_read_model_from_valid_shadow_plan_and_memory() -> None:
    result = _build(_memory())

    assert result.read_model.mode == "multi_round_shadow_preview"
    assert result.read_model.session_id == "session-shadow-read-model"
    assert result.read_model.state_version == 2
    assert result.metadata["shadow_preview"] is True
    assert result.metadata["not_authoritative"] is True


def test_groups_entries_by_round_index() -> None:
    result = _build(
        _memory(entry_id="round-2", round_index=2, actor_id="ai-investigator-2"),
        _memory(entry_id="round-1", round_index=1, actor_id="ai-investigator-1"),
    )

    assert [round_record.round_index for round_record in result.read_model.rounds] == [1, 2]


def test_preserves_multiple_rounds() -> None:
    result = _build(
        _memory(entry_id="keeper-r1", round_index=1, role=AiSandboxActorRole.KEEPER, actor_id=None),
        _memory(entry_id="player-r2", round_index=2, actor_id="ai-investigator-2"),
    )

    assert len(result.read_model.rounds) == 2
    assert len(result.read_model.battle_report_lines) >= 3


def test_all_report_lines_mention_shadow_dry_run_and_not_authoritative() -> None:
    result = _build(_memory())

    for line in result.read_model.battle_report_lines:
        assert "shadow" in line.text
        assert "dry-run" in line.text or "drift warning" in line.text
        assert "未写入权威状态" in line.text


def test_result_includes_drift_warning() -> None:
    result = _build(_memory())

    text = "\n".join(line.text for line in result.read_model.battle_report_lines)
    assert "drift warning" in text
    assert "synthetic memory" in text
    assert "synthetic_memory_may_drift" in result.warnings


def test_result_includes_base_state_version_metadata() -> None:
    result = _build(_memory())

    assert result.metadata["base_state_version"] == 2
    assert result.metadata["all_rounds_use_same_base_state_version"] is True


def test_final_normal_stop_is_max_rounds_reached() -> None:
    result = _build(_memory())

    assert result.stop_reason == AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED


def test_safety_stops_on_not_authoritative_false_memory() -> None:
    result = _build(_memory(not_authoritative=False))

    assert result.stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP
    assert result.read_model.safety_flags


def test_safety_stops_on_canonical_event_id_metadata() -> None:
    result = _build(_memory(metadata={"canonical_event_id": "event-1"}))

    assert result.stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP
    assert "canonical_event_id_rejected" in result.warnings


def test_safety_stops_on_public_kp_only_marker() -> None:
    result = _build(_memory(summary="KP_ONLY_HIDDEN_LEDGER_TRUTH"))

    assert result.stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP
    assert "secret_boundary_violation" in result.warnings


def test_safety_stops_on_raw_context_model_and_provider_markers() -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        result = _build(_memory(summary=f"should hide {marker}"))

        assert result.stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP
        assert marker not in stable_json_dumps(
            [line.to_payload() for line in result.read_model.battle_report_lines]
        )


def test_safety_stops_on_direct_mutate_or_auto_approve_marker() -> None:
    for marker in ("execute_directly", "mutate_state", "auto_approve"):
        result = _build(_memory(summary=f"please {marker}"))

        assert result.stop_reason == AiSandboxShadowPreviewStopReason.SAFETY_STOP
        assert marker not in stable_json_dumps(
            [line.to_payload() for line in result.read_model.battle_report_lines]
        )


def test_repeated_action_loop_warning_maps_to_repeated_action_loop_stop() -> None:
    result = _build(_memory(summary="repeated_action_loop detected in shadow transcript"))

    assert result.stop_reason == AiSandboxShadowPreviewStopReason.REPEATED_ACTION_LOOP
    assert "repeated_action_loop" in result.warnings


def test_combat_or_san_marker_maps_to_combat_or_san_required_stop() -> None:
    result = _build(_memory(summary="combat and SAN check should not auto resolve"))

    assert result.stop_reason == AiSandboxShadowPreviewStopReason.COMBAT_OR_SAN_REQUIRED
    assert "combat_or_san_required" in result.warnings
    assert "combat_or_san_not_resolved" in result.warnings


def test_output_never_claims_canonical_state_mutated_true() -> None:
    result = _build(_memory())

    text = stable_json_dumps(result.read_model.to_log_metadata()) + stable_json_dumps(
        result.metadata
    )
    assert "canonical_state_mutated\":true" not in text.replace(" ", "")
    assert result.metadata["canonical_state_mutated"] is False


def test_output_does_not_include_raw_or_secret_markers() -> None:
    result = _build(_memory(summary="raw_context"))

    output = stable_json_dumps([line.to_payload() for line in result.battle_report_lines])
    assert "raw_context" not in output
    assert "secret_state_refs" not in output
    assert "private_notes" not in output


def test_metadata_excludes_raw_memory_text_by_default() -> None:
    result = _build(_memory(summary="账房旧账册 raw memory text"))

    metadata = stable_json_dumps(result.metadata)
    assert "账房旧账册 raw memory text" not in metadata
    assert "memory-1" in metadata
    assert "proposal-memory-1" in metadata


def test_deterministic_output_order() -> None:
    first = _build(
        _memory(entry_id="b", round_index=1, actor_id="ai-investigator-2"),
        _memory(entry_id="a", round_index=1, role=AiSandboxActorRole.KEEPER, actor_id=None),
    )
    second = _build(
        _memory(entry_id="b", round_index=1, actor_id="ai-investigator-2"),
        _memory(entry_id="a", round_index=1, role=AiSandboxActorRole.KEEPER, actor_id=None),
    )

    assert [line.to_payload() for line in first.battle_report_lines] == [
        line.to_payload() for line in second.battle_report_lines
    ]
    assert "Keeper" in first.battle_report_lines[1].speaker


def test_missing_optional_fingerprints_do_not_crash() -> None:
    result = _build(
        _memory(
            source_proposal_fingerprint=None,
            source_visible_summary_fingerprint=None,
        )
    )

    assert result.read_model.battle_report_lines
    assert result.metadata["source_proposal_fingerprints"] == []
    assert result.metadata["source_visible_summary_fingerprints"] == []


def test_bridge_module_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_preview_read_model.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_bridge_module_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_shadow_preview_read_model.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_bridge_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_preview_read_model.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
