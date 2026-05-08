from __future__ import annotations

from pathlib import Path

from coc_runner.application import ai_visible_summary
from coc_runner.application.ai_provider_contracts import AiTableRole, stable_json_dumps
from coc_runner.application.ai_visible_summary import (
    MAX_LIST_FIELD_COUNT,
    MAX_LIST_ITEM_LENGTH,
    MAX_SUMMARY_TEXT_LENGTH,
    AiVisibleSummary,
    VisibleSummaryPolicy,
)


def _keeper_summary(**overrides: object) -> AiVisibleSummary:
    payload = {
        "role": AiTableRole.KEEPER,
        "actor_id": None,
        "state_version": 3,
        "context_fingerprint": "keeper-context",
        "summary_text": "旧宅门厅潮湿阴冷，调查员正在入口处观察环境。",
        "source_scope": ("keeper_context_digest", "recent_visible_timeline"),
        "redaction_policy": "keeper_role_scoped_context_only",
    }
    payload.update(overrides)
    return AiVisibleSummary.build(**payload)


def _player_summary(**overrides: object) -> AiVisibleSummary:
    payload = {
        "role": AiTableRole.PLAYER,
        "actor_id": "investigator-1",
        "state_version": 3,
        "context_fingerprint": "player-context",
        "summary_text": "调查员站在门厅，能看到落灰书架和半掩木门。",
        "source_scope": ("player_visible_context", "recent_visible_timeline"),
        "redaction_policy": "investigator_visible_context_only",
    }
    payload.update(overrides)
    return AiVisibleSummary.build(**payload)


def _assert_invalid(summary: AiVisibleSummary, code: str) -> None:
    result = VisibleSummaryPolicy().validate(summary)
    assert result.is_valid is False
    assert any(error.code == code for error in result.errors)


def test_keeper_summary_contract_accepts_minimal_valid_summary() -> None:
    summary = _keeper_summary()

    result = VisibleSummaryPolicy().validate(summary)

    assert result.is_valid is True
    assert result.policy_decision == "allow_contract"
    assert result.normalized_summary is not None
    assert result.normalized_summary.role == AiTableRole.KEEPER
    assert result.normalized_summary.actor_id is None
    assert result.normalized_summary.summary_fingerprint == summary.summary_fingerprint


def test_keeper_structured_fields_are_accepted_and_normalized_to_tuples() -> None:
    summary = _keeper_summary(
        review_focus=["确认调查员能否安全观察落灰书架"],
        visible_risks=["不要提前揭示足迹来源"],
        pending_decisions=["是否要求侦查检定"],
        suggested_checks=["侦查", "聆听"],
        scene_pressure="门厅安静但潮湿，适合制造不安感。",
    )

    result = VisibleSummaryPolicy().validate(summary)

    assert result.is_valid is True
    assert summary.review_focus == ("确认调查员能否安全观察落灰书架",)
    assert summary.visible_risks == ("不要提前揭示足迹来源",)
    assert summary.pending_decisions == ("是否要求侦查检定",)
    assert summary.suggested_checks == ("侦查", "聆听")
    assert summary.scene_pressure == "门厅安静但潮湿，适合制造不安感。"


def test_player_summary_contract_accepts_minimal_valid_summary_with_actor() -> None:
    summary = _player_summary(
        available_safe_intents=["observe", "ask"],
        visible_clues=["落灰书架"],
        own_status="HP 10 / SAN 55，无重伤。",
        recent_visible_events=["调查员进入旧宅门厅。"],
    )

    result = VisibleSummaryPolicy().validate(summary)

    assert result.is_valid is True
    assert result.normalized_summary is not None
    assert result.normalized_summary.role == AiTableRole.PLAYER
    assert result.normalized_summary.actor_id == "investigator-1"


def test_player_summary_rejects_missing_actor_id() -> None:
    _assert_invalid(_player_summary(actor_id=None), "player_actor_required")


def test_player_summary_rejects_keeper_structured_fields() -> None:
    _assert_invalid(
        _player_summary(review_focus=["这是 Keeper-only 审核字段"]),
        "player_keeper_structured_field_not_allowed",
    )


def test_player_summary_rejects_keeper_operator_snapshot_marker() -> None:
    _assert_invalid(
        _player_summary(summary_text="包含 keeper_operator_turn_snapshot 的泄漏。"),
        "visible_summary_forbidden_marker",
    )


def test_player_summary_rejects_source_spine_and_secret_markers() -> None:
    markers = (
        "source_index",
        "relation",
        "typed_relation_group",
        "coverage",
        "typed_coverage_group",
        "owner_coverage",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
    )
    for marker in markers:
        _assert_invalid(
            _player_summary(summary_text=f"不应进入玩家摘要的 {marker}"),
            "visible_summary_forbidden_marker",
        )


def test_summary_length_cap_is_enforced() -> None:
    _assert_invalid(
        _keeper_summary(summary_text="长" * (MAX_SUMMARY_TEXT_LENGTH + 1)),
        "summary_text_too_long",
    )


def test_list_count_cap_is_enforced() -> None:
    _assert_invalid(
        _keeper_summary(
            review_focus=[f"检查项 {index}" for index in range(MAX_LIST_FIELD_COUNT + 1)]
        ),
        "list_field_too_many_items",
    )


def test_list_item_length_cap_is_enforced() -> None:
    _assert_invalid(
        _keeper_summary(review_focus=["长" * (MAX_LIST_ITEM_LENGTH + 1)]),
        "list_item_too_long",
    )


def test_source_scope_item_length_cap_is_enforced() -> None:
    _assert_invalid(
        _keeper_summary(source_scope=["scope-" + "x" * MAX_LIST_ITEM_LENGTH]),
        "list_item_too_long",
    )


def test_summary_fingerprint_is_stable_across_equivalent_source_scope_ordering() -> None:
    first = _keeper_summary(source_scope=["recent_visible_timeline", "keeper_context_digest"])
    second = _keeper_summary(source_scope=["keeper_context_digest", "recent_visible_timeline"])

    assert first.source_scope == second.source_scope
    assert first.summary_fingerprint == second.summary_fingerprint


def test_summary_fingerprint_changes_when_summary_text_changes() -> None:
    first = _keeper_summary(summary_text="调查员站在旧宅门厅。")
    second = _keeper_summary(summary_text="调查员站在旧宅厨房。")

    assert first.summary_fingerprint != second.summary_fingerprint


def test_validate_payload_rejects_mismatched_summary_fingerprint() -> None:
    payload = _keeper_summary().to_prompt_payload()
    payload["summary_fingerprint"] = "wrong"

    result = VisibleSummaryPolicy().validate(payload)

    assert result.is_valid is False
    assert any(error.code == "summary_fingerprint_mismatch" for error in result.errors)


def test_validate_payload_rejects_invalid_role_without_runtime_imports() -> None:
    payload = _keeper_summary().to_prompt_payload()
    payload["role"] = "narrator"

    result = VisibleSummaryPolicy().validate(payload)

    assert result.is_valid is False
    assert any(error.code == "invalid_role" for error in result.errors)


def test_to_log_metadata_excludes_raw_summary_text() -> None:
    summary = _keeper_summary(summary_text="这段 raw summary 不应该进入日志 metadata。")

    metadata = summary.to_log_metadata()
    metadata_text = stable_json_dumps(metadata)

    assert "summary_text" not in metadata
    assert "这段 raw summary" not in metadata_text


def test_to_log_metadata_includes_fingerprint_length_scope_and_counts() -> None:
    summary = _keeper_summary(
        review_focus=["检查书架"],
        visible_risks=["不要泄露隐藏真相"],
        scene_pressure="潮湿门厅带来不安感。",
    )

    metadata = summary.to_log_metadata()

    assert metadata["summary_fingerprint"] == summary.summary_fingerprint
    assert metadata["summary_length"] == len(summary.summary_text)
    assert metadata["source_scope"] == list(summary.source_scope)
    assert metadata["structured_field_counts"]["review_focus"] == 1
    assert metadata["structured_field_counts"]["visible_risks"] == 1
    assert metadata["structured_field_counts"]["scene_pressure"] == 1


def test_is_fresh_for_matches_state_version_and_context_fingerprint() -> None:
    summary = _keeper_summary(state_version=7, context_fingerprint="ctx-7")

    assert summary.is_fresh_for(7, "ctx-7") is True
    assert summary.assert_fresh_for(7, "ctx-7").is_valid is True


def test_state_version_mismatch_is_stale() -> None:
    summary = _keeper_summary(state_version=7, context_fingerprint="ctx-7")

    result = summary.assert_fresh_for(8, "ctx-7")

    assert summary.is_fresh_for(8, "ctx-7") is False
    assert result.is_valid is False
    assert any(error.code == "visible_summary_stale_state_version" for error in result.errors)


def test_context_fingerprint_mismatch_is_stale() -> None:
    summary = _keeper_summary(state_version=7, context_fingerprint="ctx-7")

    result = summary.assert_fresh_for(7, "ctx-8")

    assert summary.is_fresh_for(7, "ctx-8") is False
    assert result.is_valid is False
    assert any(
        error.code == "visible_summary_stale_context_fingerprint"
        for error in result.errors
    )


def test_direct_execution_markers_are_rejected() -> None:
    markers = ("execute_directly", "authoritative_apply", "mutate_state", "tool_call")
    for marker in markers:
        _assert_invalid(
            _keeper_summary(summary_text=f"请 {marker} 推进权威状态。"),
            "visible_summary_forbidden_marker",
        )


def test_to_prompt_payload_contains_summary_but_does_not_send_anywhere() -> None:
    summary = _player_summary(summary_text="玩家可见：门厅里有潮湿足迹。")

    payload = summary.to_prompt_payload()

    assert payload["summary_text"] == "玩家可见：门厅里有潮湿足迹。"
    assert payload["summary_fingerprint"] == summary.summary_fingerprint
    assert payload["role"] == "player"


def test_contract_module_does_not_import_shim_runtime_or_database_paths() -> None:
    source = Path(ai_visible_summary.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_turn_loop_service" not in source
    assert "ai_provider_envelope" not in source
    assert "AiTurnContextBuilder" not in source
    assert "SessionService" not in source


def test_contract_module_does_not_import_production_routes_or_app_dependencies() -> None:
    source = Path(ai_visible_summary.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "TestClient" not in source
