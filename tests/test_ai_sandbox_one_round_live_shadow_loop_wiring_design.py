from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_one_round_live_shadow_loop_wiring_design.md")


def test_one_round_live_shadow_loop_wiring_design_exists() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "AI Sandbox One-Round Live Shadow Loop Wiring Design" in text
    assert "max_rounds=1" in text
    assert "one Keeper" in text
    assert "one Player" in text
    assert "localhost base_url" in text


def test_design_locks_db_artifact_and_process_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "DB pre-check" in text
    assert "DB post-check" in text
    assert "no process manager" in text
    assert "artifact-only" in text
    assert "no table-loop" in text
    assert "no review enqueue" in text


def test_design_covers_fail_closed_and_next_phase() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "db_mutation_detected" in text
    assert "collector_mismatch" in text
    assert "no raw provider output" in text
    assert "Phase 16I" in text
    assert "fake-adapter wiring tests" in text
