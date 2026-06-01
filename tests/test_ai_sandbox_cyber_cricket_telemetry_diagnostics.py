from __future__ import annotations

import json

import pytest

from coc_runner.application.ai_sandbox_cyber_cricket_telemetry_diagnostics import (
    build_cyber_cricket_telemetry_diagnostic_run,
)
from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    build_cyber_cricket_telemetry,
)


def test_needs_more_clues_diagnostic_label_and_score() -> None:
    happy = build_cyber_cricket_telemetry_diagnostic_run("demo-ready")
    diagnostic = build_cyber_cricket_telemetry_diagnostic_run("needs-more-clues")
    telemetry = diagnostic["cyber_cricket_telemetry"]

    assert telemetry["run_quality_label"] == "needs-more-clues"
    assert telemetry["run_quality_label_zh"] == "需要更多线索"
    assert telemetry["viewer_readiness_score"] < 100
    assert telemetry["viewer_readiness_score"] < happy["cyber_cricket_telemetry"]["viewer_readiness_score"]
    assert telemetry["clue_discovered_count"] == 0
    assert telemetry["clue_progression_present"] is False
    assert "weak or missing" in telemetry["viewer_readiness_explanation"]
    assert "Weak/missing clue progression" in telemetry["quality_label_reason"]
    assert telemetry["recommended_operator_attention"]


def test_stopped_for_adjudication_diagnostic_label_and_score() -> None:
    diagnostic = build_cyber_cricket_telemetry_diagnostic_run("stopped-for-adjudication")
    telemetry = diagnostic["cyber_cricket_telemetry"]

    assert telemetry["run_quality_label"] == "stopped-for-adjudication"
    assert telemetry["run_quality_label_zh"] == "需要 Keeper 裁定"
    assert telemetry["viewer_readiness_score"] < 100
    assert telemetry["stopped_for_rule_adjudication"] is True
    assert telemetry["canonical_state_mutated"] is False
    assert "Keeper adjudication" in telemetry["viewer_readiness_explanation"]
    assert "adjudicated by the Keeper" in telemetry["quality_label_reason"]


def test_needs_more_player_action_diagnostic_label() -> None:
    happy = build_cyber_cricket_telemetry_diagnostic_run("demo-ready")
    diagnostic = build_cyber_cricket_telemetry_diagnostic_run("needs-more-player-action")
    telemetry = diagnostic["cyber_cricket_telemetry"]

    assert telemetry["run_quality_label"] == "needs-more-player-action"
    assert telemetry["run_quality_label_zh"] == "需要更多玩家行动"
    assert telemetry["player_turn_count"] == 0
    assert telemetry["viewer_readiness_score"] < happy["cyber_cricket_telemetry"]["viewer_readiness_score"]
    assert "Player action" in telemetry["viewer_readiness_explanation"]
    assert "Too few player-facing actions" in telemetry["quality_label_reason"]


def test_demo_ready_diagnostic_explains_all_viewer_readiness_signals() -> None:
    telemetry = build_cyber_cricket_telemetry_diagnostic_run("demo-ready")[
        "cyber_cricket_telemetry"
    ]

    assert "Replayable timeline" in telemetry["viewer_readiness_explanation"]
    assert "clue progression" in telemetry["viewer_readiness_explanation"]
    assert "observer summary" in telemetry["viewer_readiness_explanation"]
    assert "rule cue summary" in telemetry["viewer_readiness_explanation"]
    assert telemetry["recommended_operator_attention"]


def test_label_priority_favors_adjudication_over_missing_clues() -> None:
    diagnostic = build_cyber_cricket_telemetry_diagnostic_run("stopped-for-adjudication")
    diagnostic["rule_cue_summary"]["clue_progression"] = {
        "discovered_clue_refs": [],
        "uncertain_clue_refs": [],
        "remaining_core_clue_count": "2",
    }

    telemetry = build_cyber_cricket_telemetry(diagnostic)

    assert telemetry["run_quality_label"] == "stopped-for-adjudication"


def test_diagnostic_score_and_label_are_deterministic() -> None:
    first = build_cyber_cricket_telemetry_diagnostic_run("needs-more-clues")[
        "cyber_cricket_telemetry"
    ]
    second = build_cyber_cricket_telemetry_diagnostic_run("needs-more-clues")[
        "cyber_cricket_telemetry"
    ]

    assert first["viewer_readiness_score"] == second["viewer_readiness_score"]
    assert first["run_quality_label"] == second["run_quality_label"]


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("not_authoritative", True),
        ("artifact_only", True),
        ("sandbox_only", True),
        ("db_written", False),
        ("review_enqueued", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_diagnostic_run_preserves_public_safe_boundaries(
    field: str,
    expected: object,
) -> None:
    payload = build_cyber_cricket_telemetry_diagnostic_run("needs-more-clues")

    assert payload[field] == expected
    if field in payload["cyber_cricket_telemetry"]:
        assert payload["cyber_cricket_telemetry"][field] == expected


def test_diagnostic_run_marks_raw_provider_body_not_persisted() -> None:
    payload = build_cyber_cricket_telemetry_diagnostic_run("needs-more-clues")

    assert payload["raw_provider_body_persisted"] is False


def test_diagnostic_examples_are_public_safe() -> None:
    text = json.dumps(
        [
            build_cyber_cricket_telemetry_diagnostic_run("needs-more-clues"),
            build_cyber_cricket_telemetry_diagnostic_run("stopped-for-adjudication"),
            build_cyber_cricket_telemetry_diagnostic_run("needs-more-player-action"),
        ],
        ensure_ascii=False,
        sort_keys=True,
    )

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in text


def test_rejects_unknown_diagnostic() -> None:
    with pytest.raises(ValueError):
        build_cyber_cricket_telemetry_diagnostic_run("always-perfect")
