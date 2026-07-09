from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_scenario_content_scaffold_plan,
    build_scenario_content_scaffold_plan_smoke_summary,
    render_scenario_content_scaffold_plan_markdown,
)


def test_scenario_content_scaffold_plan_is_original_safe_and_review_gated() -> None:
    plan = build_scenario_content_scaffold_plan()
    smoke = build_scenario_content_scaffold_plan_smoke_summary()
    markdown = render_scenario_content_scaffold_plan_markdown(smoke)

    assert plan["scenario_content_scaffold_plan_present"] is True
    assert plan["plan_status"] == "ready_for_original_scenario_scaffold"
    assert plan["copyright_policy"] == (
        "original_placeholder_content_only_no_bundled_coc_scenario_text"
    )
    assert plan["language_default"] == "zh_CN"
    assert plan["supports_investigator_count"] == [1, 2, 3, 4]
    assert "public_hook" in plan["content_sections"]
    assert "keeper_secret" in plan["content_sections"]
    assert "npc_roster" in plan["content_sections"]
    assert "clue_seeds" in plan["content_sections"]
    assert "player_visible" in plan["visibility_boundaries"]
    assert "keeper_only" in plan["visibility_boundaries"]
    assert "public_hook" in plan["visibility_boundaries"]["player_visible"]
    assert "keeper_secret" in plan["visibility_boundaries"]["keeper_only"]
    assert "clue_graph" in plan["integration_hooks"]
    assert "npc_claim_memory" in plan["integration_hooks"]
    assert "keeper_review_gate" in plan["integration_hooks"]
    assert "copyrighted_scenario_text" in plan["forbidden_content"]
    assert plan["provider_budget"] == 0
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "language_default=zh_CN" in markdown
    assert "copyrighted_scenario_text" in markdown
