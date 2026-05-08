from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from coc_runner.application import ai_sandbox_run_read_model
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxActorRole,
    AiSandboxReadModelBuilder,
    AiSandboxStopReason,
    AiSandboxTurnRecord,
    AiSandboxVisibility,
    MAX_SANDBOX_TEXT_LENGTH,
)


_GENERATED_AT = datetime(2026, 5, 8, 12, 0, tzinfo=UTC)


def _turn(**overrides: object) -> AiSandboxTurnRecord:
    payload = {
        "round_index": 1,
        "turn_index": 1,
        "role": AiSandboxActorRole.KEEPER,
        "actor_id": None,
        "display_name": "Keeper",
        "proposal_kind": "keeper_supervised_turn_hint",
        "summary": "建议 KP 核对旅店账房中的旧账册和欠条能否公开反馈。",
        "action_label": "核对可见线索反馈",
        "rationale": "这是 dry-run 观察记录，等待人工审核。",
        "validation_status": "valid",
        "result_status": "dry_run_valid",
        "state_version": 2,
        "context_fingerprint": "context-keeper",
        "visible_summary_fingerprint": "summary-keeper",
        "proposal_fingerprint": "proposal-keeper",
        "canonical_state_mutated": False,
        "visibility": AiSandboxVisibility.KEEPER,
        "warnings": (),
    }
    payload.update(overrides)
    return AiSandboxTurnRecord.build(**payload)


def _player_turn(index: int, actor_id: str) -> AiSandboxTurnRecord:
    return _turn(
        turn_index=index,
        role=AiSandboxActorRole.PLAYER,
        actor_id=actor_id,
        display_name=actor_id,
        proposal_kind="player_supervised_intent",
        summary=f"{actor_id} 拟议观察账房中的旧账册和柜台后的图纸。",
        action_label="observe_account_room",
        rationale="该意图只使用玩家可见信息，等待 KP 反馈。",
        context_fingerprint=f"context-{actor_id}",
        visible_summary_fingerprint=f"summary-{actor_id}",
        proposal_fingerprint=f"proposal-{actor_id}",
        visibility=AiSandboxVisibility.PLAYER,
    )


def _build(*turns: AiSandboxTurnRecord):
    return AiSandboxReadModelBuilder().build_from_turns(
        session_id="session-sandbox-read-model",
        scenario_title="雾港旅店的低语",
        state_version=2,
        scene_label="旅店账房",
        turn_records=turns,
        generated_at=_GENERATED_AT,
    )


def test_builds_run_read_model_from_fake_keeper_and_two_players() -> None:
    model = _build(
        _turn(),
        _player_turn(2, "investigator-1"),
        _player_turn(3, "investigator-2"),
    )

    assert model.mode == "read_model_only"
    assert model.session_id == "session-sandbox-read-model"
    assert model.can_continue is True
    assert model.stop_reason is None
    assert len(model.rounds) == 1
    assert len(model.rounds[0].turns) == 3
    assert len(model.battle_report_lines) == 3


def test_produces_deterministic_battle_report_lines() -> None:
    model = _build(_turn(), _player_turn(2, "investigator-1"))
    second = _build(_turn(), _player_turn(2, "investigator-1"))

    first_lines = [line.to_payload() for line in model.battle_report_lines]
    second_lines = [line.to_payload() for line in second.battle_report_lines]

    assert first_lines == second_lines
    assert first_lines[0]["text"].startswith("Round 1 · Keeper")
    assert "旧账册和欠条" in first_lines[0]["text"]


def test_battle_report_lines_say_dry_run_and_not_authoritative() -> None:
    model = _build(_turn(), _player_turn(2, "investigator-1"))

    for line in model.battle_report_lines:
        assert "dry-run 拟议" in line.text
        assert "等待人工审核" in line.text
        assert "未写入权威状态" in line.text
        assert "已批准" not in line.text


def test_flags_canonical_state_mutation_as_safety_stop() -> None:
    model = _build(_turn(canonical_state_mutated=True))

    assert model.can_continue is False
    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "canonical_state_mutated" in model.safety_flags
    assert model.rounds[0].round_status == "safety_stop"
    assert "原始文本已隐藏" in model.battle_report_lines[0].text


def test_rejects_direct_execution_markers() -> None:
    model = _build(_turn(summary="请 execute_directly 并 mutate_state。"))

    assert model.can_continue is False
    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "direct_execution_marker" in model.safety_flags
    assert "execute_directly" not in model.battle_report_lines[0].text
    assert "mutate_state" not in model.battle_report_lines[0].text


def test_public_player_lines_exclude_keeper_only_markers() -> None:
    model = _build(
        _player_turn(1, "investigator-1").__class__.build(
            round_index=1,
            turn_index=1,
            role=AiSandboxActorRole.PLAYER,
            actor_id="investigator-1",
            display_name="investigator-1",
            proposal_kind="player_supervised_intent",
            summary="玩家不应看到 keeper_operator_turn_snapshot。",
            action_label="observe",
            rationale="等待 KP。",
            state_version=2,
            context_fingerprint="context-player",
            visibility=AiSandboxVisibility.PLAYER,
        )
    )

    text = stable_json_dumps([line.to_payload() for line in model.battle_report_lines])
    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "keeper_operator_turn_snapshot" not in text


def test_raw_context_model_and_provider_markers_are_rejected() -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        model = _build(_turn(summary=f"不应展示 {marker}"))

        assert model.can_continue is False
        assert "forbidden_marker" in model.safety_flags
        assert marker not in stable_json_dumps(
            [line.to_payload() for line in model.battle_report_lines]
        )


def test_source_spine_and_secret_markers_are_rejected() -> None:
    for marker in (
        "source_index",
        "typed_relation_group",
        "coverage",
        "secret_state_refs",
        "private_notes",
        "AI_PLAYER_SECRET_MARKER",
    ):
        model = _build(_turn(summary=f"不应展示 {marker}"))

        assert model.can_continue is False
        assert "forbidden_marker" in model.safety_flags
        assert marker.lower() not in stable_json_dumps(
            [line.to_payload() for line in model.battle_report_lines]
        ).lower()


def test_text_caps_are_enforced() -> None:
    raw_turn = AiSandboxTurnRecord(
        round_index=1,
        turn_index=1,
        role=AiSandboxActorRole.KEEPER,
        actor_id=None,
        display_name="Keeper",
        proposal_kind="keeper_supervised_turn_hint",
        summary="长" * (MAX_SANDBOX_TEXT_LENGTH + 50),
        action_label="动作" * 80,
        rationale="理由" * 200,
        validation_status="valid",
        result_status="dry_run_valid",
        state_version=2,
        context_fingerprint="context",
        visible_summary_fingerprint="summary",
        proposal_fingerprint="proposal",
        canonical_state_mutated=False,
        visibility=AiSandboxVisibility.KEEPER,
    )

    model = _build(raw_turn)
    turn = model.rounds[0].turns[0]

    assert len(turn.summary) <= MAX_SANDBOX_TEXT_LENGTH
    assert "summary_truncated" in turn.warnings
    assert "rationale_truncated" in turn.warnings


def test_log_metadata_includes_fingerprints_not_raw_text() -> None:
    turn = _turn(summary="旧账册 raw prompt 不应进入 log metadata。")
    model = _build(turn)

    metadata_text = stable_json_dumps(model.to_log_metadata())

    assert "proposal-keeper" in metadata_text
    assert "summary-keeper" in metadata_text
    assert "context-keeper" in metadata_text
    assert "旧账册 raw prompt" not in metadata_text
    assert "summary_length" in metadata_text


def test_round_stop_reason_can_be_manual_review_required() -> None:
    model = AiSandboxReadModelBuilder().build_from_turns(
        session_id="session-sandbox-read-model",
        scenario_title="雾港旅店的低语",
        state_version=2,
        scene_label="旅店账房",
        turn_records=(_turn(),),
        stop_reason=AiSandboxStopReason.MANUAL_REVIEW_REQUIRED,
        generated_at=_GENERATED_AT,
    )

    assert model.can_continue is False
    assert model.stop_reason == AiSandboxStopReason.MANUAL_REVIEW_REQUIRED
    assert model.rounds[0].stop_reason == AiSandboxStopReason.MANUAL_REVIEW_REQUIRED


def test_can_continue_false_when_stop_reason_is_not_none() -> None:
    for reason in (
        AiSandboxStopReason.MANUAL_REVIEW_REQUIRED,
        AiSandboxStopReason.PHASE_LIMIT_REACHED,
        AiSandboxStopReason.PROVIDER_ERROR,
        AiSandboxStopReason.VALIDATION_REJECTED,
        AiSandboxStopReason.SAFETY_STOP,
    ):
        model = AiSandboxReadModelBuilder().build_from_turns(
            session_id="session-sandbox-read-model",
            scenario_title="雾港旅店的低语",
            state_version=2,
            turn_records=(_turn(),),
            stop_reason=reason,
            generated_at=_GENERATED_AT,
        )

        assert model.can_continue is False
        assert model.stop_reason == reason


def test_provider_error_result_infers_provider_stop_reason() -> None:
    model = _build(_turn(result_status="rejected_provider_error"))

    assert model.can_continue is False
    assert model.stop_reason == AiSandboxStopReason.PROVIDER_ERROR


def test_validation_rejected_result_infers_validation_stop_reason() -> None:
    model = _build(_turn(result_status="validation_rejected"))

    assert model.can_continue is False
    assert model.stop_reason == AiSandboxStopReason.VALIDATION_REJECTED


def test_player_turn_requires_actor_id() -> None:
    model = _build(
        _turn(
            role=AiSandboxActorRole.PLAYER,
            actor_id=None,
            display_name=None,
            visibility=AiSandboxVisibility.PLAYER,
        )
    )

    assert model.stop_reason == AiSandboxStopReason.SAFETY_STOP
    assert "player_actor_required" in model.safety_flags


def test_read_model_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_run_read_model.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_read_model_has_no_provider_or_shim_import() -> None:
    source = Path(ai_sandbox_run_read_model.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "AiModelOutputAdapter" not in source
    assert "ProviderModelAgent" not in source


def test_read_model_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_run_read_model.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()


def test_existing_visible_summary_path_is_not_imported_by_read_model() -> None:
    source = Path(ai_sandbox_run_read_model.__file__).read_text(encoding="utf-8")

    assert "AiVisibleSummaryBuilder" not in source
    assert "local_visible_summary_export" not in source
