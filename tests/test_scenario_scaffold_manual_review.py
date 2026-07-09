from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_next_track_after_npc_memory_ui,
    build_next_track_after_npc_memory_ui_smoke_summary,
    build_scenario_scaffold_manual_review_milestone_closure,
    build_scenario_scaffold_manual_review_milestone_closure_smoke_summary,
    build_scenario_scaffold_manual_review_plan,
    build_scenario_scaffold_manual_review_plan_smoke_summary,
    build_scenario_scaffold_manual_review_ui_smoke_summary,
    render_next_track_after_npc_memory_ui_markdown,
    render_scenario_scaffold_manual_review_milestone_closure_markdown,
    render_scenario_scaffold_manual_review_plan_markdown,
    render_scenario_scaffold_manual_review_ui_markdown,
)


def test_next_track_after_npc_memory_ui_selects_manual_review() -> None:
    selector = build_next_track_after_npc_memory_ui()
    smoke = build_next_track_after_npc_memory_ui_smoke_summary()
    markdown = render_next_track_after_npc_memory_ui_markdown(smoke)

    assert selector["next_track_selector_after_npc_memory_ui_present"] is True
    assert selector["previous_track_completed"] == "npc_memory_ui_polish"
    assert selector["previous_track_status"] == "closed_read_only_npc_memory_ui_polish"
    assert selector["default_recommended_track"] == "scenario_scaffold_manual_review"
    assert "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
    assert "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
    assert "production_campaign_state" in selector["not_allowed_without_separate_explicit_phase"]
    assert "raw_provider_body_persistence" in selector["not_allowed_without_separate_explicit_phase"]
    assert "copyrighted_module_import" in selector["not_allowed_without_separate_explicit_phase"]
    assert selector["auto_proceed_selected_track"] == "scenario_scaffold_manual_review"
    assert selector["provider_budget_for_selected_track"] == 0
    assert selector["provider_call_allowed_now"] is False
    assert selector["m5_or_future_executor_work_authorized_now"] is False
    assert all(value is False for value in selector["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "auto_proceed_selected_track=scenario_scaffold_manual_review" in markdown


def test_scenario_scaffold_manual_review_plan_is_read_only_and_zero_provider_budget() -> None:
    plan = build_scenario_scaffold_manual_review_plan()
    smoke = build_scenario_scaffold_manual_review_plan_smoke_summary()
    markdown = render_scenario_scaffold_manual_review_plan_markdown(smoke)

    assert plan["scenario_scaffold_manual_review_plan_present"] is True
    assert plan["plan_status"] == "ready_for_read_only_manual_review"
    assert "scenario_content_scaffold" in plan["source_tracks"]
    assert "clue_graph_ui_polish" in plan["source_tracks"]
    assert "npc_memory_ui_polish" in plan["source_tracks"]
    assert "kp_review_workflow_polish" in plan["source_tracks"]
    assert "copyright_safety" in plan["review_goals"]
    assert "player_keeper_visibility_boundary" in plan["review_goals"]
    assert "keeper_secret_not_player_visible" in plan["review_goals"]
    assert "clue_graph_hooks" in plan["review_goals"]
    assert "npc_claim_memory_hooks" in plan["review_goals"]
    assert "review_gate_before_canonical" in plan["review_goals"]
    assert "scaffold_not_campaign_state" in plan["review_goals"]
    assert "demo_readiness" in plan["review_goals"]
    assert "manual_review_checklist" in plan["allowed_changes"]
    assert "provider_call" in plan["forbidden_changes"]
    assert "canonical_state_mutation" in plan["forbidden_changes"]
    assert "copyrighted_scenario_text" in plan["forbidden_changes"]
    assert plan["provider_budget"] == 0
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "plan_status=ready_for_read_only_manual_review" in markdown


def test_scenario_scaffold_manual_review_checklist_ui_is_visible_and_safe(
    client: TestClient,
) -> None:
    response = client.get("/app/scenario-scaffold")

    assert response.status_code == 200
    html = response.text
    smoke = build_scenario_scaffold_manual_review_ui_smoke_summary(html)
    markdown = render_scenario_scaffold_manual_review_ui_markdown(smoke)

    assert "场景 scaffold 人工审查清单" in html
    assert "原创内容 / 无官方模组文本" in html
    assert "玩家可见与 Keeper Only 边界" in html
    assert "Keeper secret 不进入玩家可见区" in html
    assert "公开线索 vs hidden clue boundary" in html
    assert "NPC 公开证言 vs Keeper-only claim boundary" in html
    assert "Clue graph hooks present" in html
    assert "NPC claim memory hooks present" in html
    assert "Review gate before canonical" in html
    assert "AI/draft content not canonical" in html
    assert "Scaffold not production campaign state" in html
    assert "No provider budget currently active" in html
    assert smoke["scenario_scaffold_manual_review_ui_present"] is True
    assert smoke["ui_status"] == "closed_read_only_manual_review_checklist"
    assert smoke["route"] == "/app/scenario-scaffold"
    assert smoke["manual_review_checklist_present"] is True
    assert smoke["copyright_safety_item_present"] is True
    assert smoke["player_keeper_boundary_item_present"] is True
    assert smoke["keeper_secret_not_player_visible_item_present"] is True
    assert smoke["public_hidden_clue_boundary_item_present"] is True
    assert smoke["npc_claim_boundary_item_present"] is True
    assert smoke["clue_graph_hooks_item_present"] is True
    assert smoke["npc_claim_memory_hooks_item_present"] is True
    assert smoke["review_gate_before_canonical_item_present"] is True
    assert smoke["draft_not_canonical_item_present"] is True
    assert smoke["scaffold_not_production_state_item_present"] is True
    assert smoke["no_provider_budget_item_present"] is True
    assert smoke["form_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["provider_call_made"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "ui_status=closed_read_only_manual_review_checklist" in markdown


def test_scenario_scaffold_manual_review_milestone_closure_is_safe() -> None:
    closure = build_scenario_scaffold_manual_review_milestone_closure()
    smoke = build_scenario_scaffold_manual_review_milestone_closure_smoke_summary()
    markdown = render_scenario_scaffold_manual_review_milestone_closure_markdown(smoke)

    assert closure["scenario_scaffold_manual_review_milestone_closure_present"] is True
    assert closure["milestone_status"] == "closed_read_only_scenario_scaffold_manual_review"
    assert closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
    assert closure["manual_review_checklist_present"] is True
    assert closure["visual_qa_completed"] is True
    assert closure["copyright_safety_verified"] is True
    assert closure["player_keeper_boundary_verified"] is True
    assert closure["keeper_secret_not_player_visible_verified"] is True
    assert closure["public_hidden_clue_boundary_verified"] is True
    assert closure["npc_claim_boundary_verified"] is True
    assert closure["clue_graph_hooks_present"] is True
    assert closure["npc_claim_memory_hooks_present"] is True
    assert closure["review_gate_before_canonical_verified"] is True
    assert closure["scaffold_not_production_state_verified"] is True
    assert closure["no_provider_budget_verified"] is True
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
    assert "milestone_status=closed_read_only_scenario_scaffold_manual_review" in markdown
