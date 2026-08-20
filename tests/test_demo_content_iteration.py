from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_demo_content_iteration_milestone_closure,
    build_demo_content_iteration_milestone_closure_smoke_summary,
    build_demo_content_iteration_plan,
    build_demo_content_iteration_plan_smoke_summary,
    build_demo_content_iteration_report,
    build_demo_content_iteration_smoke_summary,
    build_demo_content_iteration_ui_smoke_summary,
    build_original_scenario_scaffold_contract,
    render_demo_content_iteration_markdown,
    render_demo_content_iteration_milestone_closure_markdown,
    render_demo_content_iteration_plan_markdown,
    render_demo_content_iteration_ui_markdown,
)


def test_demo_content_iteration_plan_is_original_read_only_and_zero_budget() -> None:
    plan = build_demo_content_iteration_plan()
    smoke = build_demo_content_iteration_plan_smoke_summary()
    markdown = render_demo_content_iteration_plan_markdown(smoke)

    assert plan["demo_content_iteration_plan_present"] is True
    assert plan["plan_status"] == "ready_for_original_demo_content_iteration"
    assert plan["content_policy"] == "original_demo_placeholder_content_only"
    assert plan["copyright_safe"] is True
    assert plan["language_default"] == "zh_CN"
    assert "scenario_scaffold_manual_review" in plan["source_tracks"]
    assert "improve_public_hook_readability" in plan["iteration_goals"]
    assert "preserve_keeper_only_boundaries" in plan["iteration_goals"]
    assert "original_copy" in plan["allowed_changes"]
    assert "copyrighted_scenario_text" in plan["forbidden_changes"]
    assert "licensed_stat_blocks" in plan["forbidden_changes"]
    assert "provider_call" in plan["forbidden_changes"]
    assert plan["provider_budget"] == 0
    assert plan["provider_call_allowed_now"] is False
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "plan_status=ready_for_original_demo_content_iteration" in markdown


def test_original_demo_content_is_polished_and_keeps_visibility_boundary() -> None:
    scaffold = build_original_scenario_scaffold_contract()
    public_content = scaffold["public_player_content"]
    keeper_content = scaffold["keeper_only_content"]
    player_text = " ".join(
        [
            str(public_content["public_hook"]),
            str(public_content["opening_scene"]),
            *[str(item) for item in public_content["known_locations"]],
            *[str(item) for item in public_content["known_npcs"]],
            *[str(item) for item in public_content["public_clue_seeds"]],
        ]
    )

    assert scaffold["scenario_title"] == "雾港钟声"
    assert scaffold["content_policy"] == "original_placeholder_content_only"
    assert scaffold["copyright_safe"] is True
    assert scaffold["language_default"] == "zh_CN"
    assert "旧钟已经停摆二十年" in public_content["public_hook"]
    assert "末班渡船" in public_content["opening_scene"]
    assert len(public_content["known_locations"]) >= 3
    assert len(public_content["known_npcs"]) >= 3
    assert len(public_content["public_clue_seeds"]) >= 3
    assert len(keeper_content["hidden_clues"]) >= 5
    assert len(keeper_content["hidden_locations"]) == 2
    assert len(keeper_content["timeline_truth"]) >= 5
    assert len(keeper_content["failure_states"]) >= 3
    assert len(keeper_content["review_notes"]) >= 3
    assert "Keeper Only" in keeper_content["keeper_secret"]
    assert "潮洞机械" not in player_text
    assert "退潮潮洞" not in player_text
    assert any("受潮货签" in item for item in keeper_content["hidden_clues"])
    assert len(scaffold["resolution_paths"]) == 3
    assert scaffold["visibility_boundaries"][
        "player_visible_never_contains_keeper_secret"
    ] is True
    assert scaffold["integration_hooks"]["clue_graph_hooks_present"] is True
    assert scaffold["integration_hooks"]["npc_claim_memory_hooks_present"] is True
    assert scaffold["integration_hooks"]["keeper_review_gate_present"] is True


def test_demo_content_iteration_report_closes_safe_copy_polish() -> None:
    report = build_demo_content_iteration_report()
    smoke = build_demo_content_iteration_smoke_summary()
    markdown = render_demo_content_iteration_markdown(smoke)

    assert report["demo_content_iteration_present"] is True
    assert report["iteration_status"] == "closed_original_read_only_demo_content_polish"
    assert report["scenario_title"] == "雾港钟声"
    assert report["original_content_only"] is True
    assert report["copyright_safe"] is True
    assert report["language_default"] == "zh_CN"
    assert report["public_hook_polished"] is True
    assert report["opening_scene_polished"] is True
    assert report["known_locations_polished"] is True
    assert report["known_npcs_polished"] is True
    assert report["clue_seeds_polished"] is True
    assert report["timeline_beats_polished"] is True
    assert report["keeper_secret_summary_polished"] is True
    assert report["failure_state_notes_polished"] is True
    assert report["review_notes_polished"] is True
    assert report["player_keeper_boundary_preserved"] is True
    assert report["keeper_only_markers_visible"] is True
    assert report["scaffold_not_campaign_state"] is True
    assert report["provider_call_made"] is False
    assert report["canonical_state_mutated"] is False
    assert report["review_enqueued"] is False
    assert report["table_loop_used"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "iteration_status=closed_original_read_only_demo_content_polish" in markdown


def test_demo_content_iteration_route_is_visible_read_only_and_public_safe(
    client: TestClient,
) -> None:
    response = client.get("/app/scenario-scaffold")

    assert response.status_code == 200
    html = response.text
    smoke = build_demo_content_iteration_ui_smoke_summary(html)
    markdown = render_demo_content_iteration_ui_markdown(smoke)

    assert "公开引子 / Public hook" in html
    assert "旧钟已经停摆二十年" in html
    assert "开场场景 / Opening scene" in html
    assert "末班渡船" in html
    assert "已知地点 / Known locations" in html
    assert "已知 NPC / Known NPCs" in html
    assert "公开线索种子 / Public clue seeds" in html
    assert "时间线 beats / Timeline truth" in html
    assert "Keeper-only secret summary" in html
    assert "停滞与失败状态说明 / Failure states" in html
    assert "人工审查说明 / Review notes" in html
    assert "结局路径" in html
    assert "Keeper confirmation required" in html
    assert "场景 scaffold 人工审查清单" in html
    assert "这是 scaffold，不是正式 campaign state" in html
    assert smoke["success"] is True
    assert smoke["keeper_secret_not_in_player_section"] is True
    assert smoke["manual_review_checklist_present"] is True
    assert smoke["form_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["provider_call_made"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["forbidden_hits"] == []
    assert "ui_status=closed_original_read_only_demo_content_polish" in markdown


def test_demo_content_iteration_milestone_closure_is_safe() -> None:
    closure = build_demo_content_iteration_milestone_closure()
    smoke = build_demo_content_iteration_milestone_closure_smoke_summary()
    markdown = render_demo_content_iteration_milestone_closure_markdown(smoke)

    assert closure["demo_content_iteration_milestone_closure_present"] is True
    assert closure["milestone_status"] == "closed_original_demo_content_iteration"
    assert closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
    assert closure["scenario_title"] == "雾港钟声"
    assert closure["original_content_only"] is True
    assert closure["copyright_safe"] is True
    assert closure["visual_qa_completed"] is True
    assert closure["public_hook_polished"] is True
    assert closure["opening_scene_polished"] is True
    assert closure["known_locations_polished"] is True
    assert closure["known_npcs_polished"] is True
    assert closure["clue_seeds_polished"] is True
    assert closure["timeline_beats_polished"] is True
    assert closure["manual_review_checklist_present"] is True
    assert closure["player_keeper_boundary_verified"] is True
    assert closure["scaffold_not_campaign_state_verified"] is True
    assert closure["layout_issues_remaining"] == 0
    assert closure["console_warnings_errors"] == 0
    assert closure["external_resources_loaded"] is False
    assert closure["forms_count"] == 0
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert "production_campaign_state" in closure["not_ready_for"]
    assert "m5_executor_implementation" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_original_demo_content_iteration" in markdown
