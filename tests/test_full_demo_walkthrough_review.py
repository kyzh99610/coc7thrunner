from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_full_demo_walkthrough_milestone_closure,
    build_full_demo_walkthrough_milestone_closure_smoke_summary,
    build_full_demo_walkthrough_review_plan,
    build_full_demo_walkthrough_review_plan_smoke_summary,
    build_full_demo_walkthrough_review_report,
    build_full_demo_walkthrough_review_smoke_summary,
    render_full_demo_walkthrough_milestone_closure_markdown,
    render_full_demo_walkthrough_review_markdown,
    render_full_demo_walkthrough_review_plan_markdown,
)


def test_full_demo_walkthrough_plan_covers_three_perspectives_and_15_surfaces() -> None:
    plan = build_full_demo_walkthrough_review_plan()
    smoke = build_full_demo_walkthrough_review_plan_smoke_summary()
    markdown = render_full_demo_walkthrough_review_plan_markdown(smoke)

    assert plan["full_demo_walkthrough_review_plan_present"] is True
    assert plan["plan_status"] == "ready_for_read_only_full_demo_walkthrough"
    assert plan["scenario_title"] == "雾港钟声"
    assert plan["perspectives"] == ["keeper", "investigator", "shared_public"]
    assert len(plan["walkthrough_surfaces"]) == 15
    for surface in (
        "launcher",
        "first_playable",
        "scenario_scaffold",
        "public_clue_graph",
        "keeper_only_clues",
        "public_npc_claims",
        "keeper_only_claims",
        "manual_review_checklist",
        "keeper_review_card",
        "investigator_workspace",
        "recap_review",
    ):
        assert surface in plan["walkthrough_surfaces"]
    assert "keeper_only_boundary_preserved" in plan["review_goals"]
    assert "draft_not_canonical_boundary_visible" in plan["review_goals"]
    assert "no_state_writing_required" in plan["review_goals"]
    assert plan["viewport_matrix"] == ["desktop_1280x720", "narrow_390x844"]
    assert plan["provider_budget"] == 0
    assert plan["state_writing_allowed"] is False
    assert plan["canonical_mutation_allowed"] is False
    assert plan["review_enqueue_allowed"] is False
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "plan_status=ready_for_read_only_full_demo_walkthrough" in markdown


def test_full_demo_walkthrough_report_contract_is_read_only_and_safe() -> None:
    report = build_full_demo_walkthrough_review_report()
    smoke = build_full_demo_walkthrough_review_smoke_summary()
    markdown = render_full_demo_walkthrough_review_markdown(smoke)

    assert report["full_demo_walkthrough_review_present"] is True
    assert report["review_status"] == "completed_read_only_full_demo_walkthrough"
    assert report["scenario_title"] == "雾港钟声"
    assert report["exe_launched"] is True
    assert report["browser_opened_from_launcher"] is True
    assert report["surfaces_checked_count"] == 15
    assert report["screenshots_captured"] == 12
    assert report["keeper_perspective_checked"] is True
    assert report["investigator_perspective_checked"] is True
    assert report["shared_public_perspective_checked"] is True
    assert report["public_hook_readable"] is True
    assert report["opening_scene_readable"] is True
    assert report["known_locations_readable"] is True
    assert report["known_npcs_readable"] is True
    assert report["public_clues_readable"] is True
    assert report["keeper_only_clues_marked"] is True
    assert report["public_npc_claims_readable"] is True
    assert report["keeper_only_claims_marked"] is True
    assert report["manual_review_checklist_visible"] is True
    assert report["keeper_review_boundary_visible"] is True
    assert report["investigator_keeper_secret_leak_found"] is False
    assert report["draft_not_canonical_boundary_visible"] is True
    assert report["state_writing_action_triggered"] is False
    assert report["desktop_overflow"] is False
    assert report["narrow_overflow"] is False
    assert report["console_warnings_errors"] == 0
    assert report["external_resources_loaded"] is False
    assert report["layout_issues_found"] == []
    assert report["safe_visual_fixes_applied"] == 0
    assert report["provider_call_made"] is False
    assert report["production_db_touched"] is False
    assert report["canonical_state_mutated"] is False
    assert report["review_enqueued"] is False
    assert report["table_loop_used"] is False
    assert report["cleanup_completed"] is True
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "review_status=completed_read_only_full_demo_walkthrough" in markdown


def test_full_demo_walkthrough_entry_surfaces_are_visible_and_non_executing(
    client: TestClient,
) -> None:
    first_playable = client.get("/app/first-playable")
    scenario = client.get("/app/scenario-scaffold")

    assert first_playable.status_code == 200
    assert scenario.status_code == 200
    assert "首次可玩路径" in first_playable.text
    assert "人工监督 Demo Checklist" in first_playable.text
    assert "原创场景 scaffold：雾港钟声" in scenario.text
    assert "公开引子 / Public hook" in scenario.text
    assert "Keeper-only secret summary" in scenario.text
    assert "NPC 证言记忆草图" in scenario.text
    assert "场景 scaffold 人工审查清单" in scenario.text
    assert scenario.text.count("<form") == 0
    assert scenario.text.count("<button") == 0
    assert "https://" not in scenario.text


def test_full_demo_walkthrough_milestone_closure_is_safe() -> None:
    closure = build_full_demo_walkthrough_milestone_closure()
    smoke = build_full_demo_walkthrough_milestone_closure_smoke_summary()
    markdown = render_full_demo_walkthrough_milestone_closure_markdown(smoke)

    assert closure["full_demo_walkthrough_milestone_closure_present"] is True
    assert closure["milestone_status"] == "closed_read_only_full_demo_walkthrough"
    assert closure["scenario_title"] == "雾港钟声"
    assert closure["walkthrough_completed"] is True
    assert closure["exe_entrypoint_verified"] is True
    assert closure["keeper_perspective_verified"] is True
    assert closure["investigator_perspective_verified"] is True
    assert closure["shared_public_perspective_verified"] is True
    assert closure["surfaces_checked_count"] == 15
    assert closure["screenshots_captured"] == 12
    assert closure["content_flow_understandable"] is True
    assert closure["public_content_readable"] is True
    assert closure["keeper_only_boundary_verified"] is True
    assert closure["investigator_keeper_secret_leak_found"] is False
    assert closure["manual_review_checklist_verified"] is True
    assert closure["keeper_review_boundary_verified"] is True
    assert closure["draft_not_canonical_boundary_verified"] is True
    assert closure["state_writing_action_triggered"] is False
    assert closure["layout_issues_remaining"] == 0
    assert closure["desktop_overflow"] is False
    assert closure["narrow_overflow"] is False
    assert closure["console_warnings_errors"] == 0
    assert closure["external_resources_loaded"] is False
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert "production_campaign_state" in closure["not_ready_for"]
    assert "m5_executor_implementation" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_read_only_full_demo_walkthrough" in markdown
