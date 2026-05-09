from __future__ import annotations

from pathlib import Path


def test_ai_sandbox_scenario_runner_design_documents_runner_modes_and_boundaries() -> None:
    text = Path("docs/ai_sandbox_scenario_runner_design.md").read_text(
        encoding="utf-8"
    )

    for required in (
        "read_model_only",
        "single_round_live_preview",
        "multi_round_shadow_preview",
        "review_gated_sandbox",
        "autonomous_authoritative",
        "no auto approve",
        "No direct canonical mutation",
        "state_version",
        "context_fingerprint",
        "max_rounds_reached",
        "repeated_action_loop",
        "combat_or_san_required",
        "Phase 14B",
    ):
        assert required in text
