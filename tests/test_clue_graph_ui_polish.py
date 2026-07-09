from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_clue_graph_ui_milestone_closure,
    build_clue_graph_ui_milestone_closure_smoke_summary,
    build_clue_graph_ui_polish_plan,
    build_clue_graph_ui_polish_plan_smoke_summary,
    build_clue_graph_ui_polish_smoke_summary,
    build_next_track_after_scenario_scaffold,
    build_next_track_after_scenario_scaffold_smoke_summary,
    render_clue_graph_ui_milestone_closure_markdown,
    render_clue_graph_ui_polish_markdown,
    render_clue_graph_ui_polish_plan_markdown,
    render_next_track_after_scenario_scaffold_markdown,
)


def test_next_track_after_scenario_scaffold_selects_clue_graph_ui_polish() -> None:
    selector = build_next_track_after_scenario_scaffold()
    smoke = build_next_track_after_scenario_scaffold_smoke_summary()
    markdown = render_next_track_after_scenario_scaffold_markdown(smoke)

    assert selector["next_track_selector_after_scenario_scaffold_present"] is True
    assert selector["previous_track_completed"] == "scenario_content_scaffold"
    assert selector["previous_track_status"] == "closed_original_read_only_scenario_scaffold"
    assert selector["default_recommended_track"] == "clue_graph_ui_polish"
    assert "npc_memory_ui_polish" in selector["allowed_next_tracks"]
    assert "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
    assert "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
    assert "copyrighted_module_import" in selector["not_allowed_without_separate_explicit_phase"]
    assert "production_campaign_state" in selector["not_allowed_without_separate_explicit_phase"]
    assert "raw_provider_body_persistence" in selector["not_allowed_without_separate_explicit_phase"]
    assert selector["auto_proceed_selected_track"] == "clue_graph_ui_polish"
    assert selector["provider_budget_for_selected_track"] == 0
    assert selector["provider_call_allowed_now"] is False
    assert selector["m5_or_future_executor_work_authorized_now"] is False
    assert all(value is False for value in selector["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "auto_proceed_selected_track=clue_graph_ui_polish" in markdown


def test_clue_graph_ui_polish_plan_is_read_only_and_zero_provider_budget() -> None:
    plan = build_clue_graph_ui_polish_plan()
    smoke = build_clue_graph_ui_polish_plan_smoke_summary()
    markdown = render_clue_graph_ui_polish_plan_markdown(smoke)

    assert plan["clue_graph_ui_polish_plan_present"] is True
    assert plan["plan_status"] == "ready_for_read_only_clue_graph_ui_polish"
    assert plan["source_scenario_scaffold"] == "original_demo_scenario_scaffold_v1"
    assert "clarify_public_vs_hidden_clue_boundary" in plan["goals"]
    assert "show_keeper_only_clue_markers" in plan["goals"]
    assert "show_clue_to_npc_claim_hooks" in plan["goals"]
    assert "show_clue_to_location_hooks" in plan["goals"]
    assert "show_review_gate_before_canonical" in plan["goals"]
    assert plan["allowed_changes"] == [
        "copy",
        "layout",
        "read_only_status",
        "test_contracts",
    ]
    assert "provider_call" in plan["forbidden_changes"]
    assert "canonical_state_mutation" in plan["forbidden_changes"]
    assert "copyrighted_scenario_text" in plan["forbidden_changes"]
    assert plan["provider_budget"] == 0
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "plan_status=ready_for_read_only_clue_graph_ui_polish" in markdown


def test_clue_graph_read_only_ui_polish_is_visible_and_safe(
    client: TestClient,
) -> None:
    response = client.get("/app/scenario-scaffold")

    assert response.status_code == 200
    html = response.text
    smoke = build_clue_graph_ui_polish_smoke_summary(html)
    markdown = render_clue_graph_ui_polish_markdown(smoke)

    assert "线索关系草图" in html
    assert "公开线索" in html
    assert "Keeper Only 线索" in html
    assert "地点关联" in html
    assert "NPC 证言关联" in html
    assert "Review gate" in html
    assert "隐藏线索默认不进入玩家视图" in html
    assert "AI 或线索草稿不是 canonical" in html
    assert "需要 Keeper review" in html
    assert smoke["clue_graph_ui_polish_present"] is True
    assert smoke["polish_status"] == "closed_safe_read_only_clue_graph_ui_polish"
    assert smoke["route"] == "/app/scenario-scaffold"
    assert smoke["clue_graph_section_present"] is True
    assert smoke["public_clue_section_present"] is True
    assert smoke["keeper_only_clue_section_present"] is True
    assert smoke["location_hook_section_present"] is True
    assert smoke["npc_claim_hook_section_present"] is True
    assert smoke["review_gate_section_present"] is True
    assert smoke["hidden_clues_not_player_visible_by_default_copy_present"] is True
    assert smoke["ai_or_clue_draft_not_canonical_copy_present"] is True
    assert smoke["keeper_review_required_copy_present"] is True
    assert smoke["external_resource_count"] == 0
    assert smoke["form_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["copyright_safe"] is True
    assert smoke["provider_call_made"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "polish_status=closed_safe_read_only_clue_graph_ui_polish" in markdown


def test_clue_graph_ui_milestone_closure_is_safe() -> None:
    closure = build_clue_graph_ui_milestone_closure()
    smoke = build_clue_graph_ui_milestone_closure_smoke_summary()
    markdown = render_clue_graph_ui_milestone_closure_markdown(smoke)

    assert closure["clue_graph_ui_milestone_closure_present"] is True
    assert closure["milestone_status"] == "closed_read_only_clue_graph_ui_polish"
    assert closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
    assert closure["clue_graph_section_present"] is True
    assert closure["visual_qa_completed"] is True
    assert closure["public_hidden_clue_boundary_verified"] is True
    assert closure["keeper_only_clue_markers_visible"] is True
    assert closure["location_hooks_visible"] is True
    assert closure["npc_claim_hooks_visible"] is True
    assert closure["review_gate_visible"] is True
    assert closure["draft_not_canonical_boundary_visible"] is True
    assert closure["layout_issues_remaining"] == 0
    assert closure["console_warnings_errors"] == 0
    assert closure["external_resources_loaded"] is False
    assert closure["forms_count"] == 0
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["canonical_state_mutated"] is False
    assert "production_campaign_state" in closure["not_ready_for"]
    assert "m5_executor_implementation" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_read_only_clue_graph_ui_polish" in markdown
