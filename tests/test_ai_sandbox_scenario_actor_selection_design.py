from __future__ import annotations

from pathlib import Path


def test_ai_sandbox_scenario_actor_selection_design_documents_boundaries() -> None:
    text = Path("docs/ai_sandbox_scenario_actor_selection_design.md").read_text(
        encoding="utf-8"
    )

    for required in (
        "AiInvestigatorPlan",
        "AiSandboxScenarioPlan",
        "AiSandboxPartyPlan",
        "public premise",
        "KP-only premise",
        "1-4",
        "stable actor IDs",
        "no DB write",
        "no auto approve",
        "not canonical actors",
        "Phase 14E",
    ):
        assert required in text
