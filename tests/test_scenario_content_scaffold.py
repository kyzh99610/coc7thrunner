from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_original_scenario_scaffold_contract,
    build_original_scenario_scaffold_contract_smoke_summary,
    build_scenario_scaffold_milestone_closure,
    build_scenario_scaffold_milestone_closure_smoke_summary,
    build_scenario_scaffold_read_only_ui_smoke_summary,
    build_scenario_content_scaffold_plan,
    build_scenario_content_scaffold_plan_smoke_summary,
    render_original_scenario_scaffold_contract_markdown,
    render_scenario_scaffold_milestone_closure_markdown,
    render_scenario_scaffold_read_only_ui_markdown,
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


def test_original_scenario_scaffold_contract_is_safe_and_deterministic() -> None:
    contract = build_original_scenario_scaffold_contract()
    smoke = build_original_scenario_scaffold_contract_smoke_summary()
    markdown = render_original_scenario_scaffold_contract_markdown(smoke)

    assert contract["scenario_scaffold_contract_present"] is True
    assert contract["scenario_title"] == "雾港钟声"
    assert contract["content_policy"] == "original_placeholder_content_only"
    assert contract["copyright_safe"] is True
    assert contract["language_default"] == "zh_CN"
    assert contract["investigator_count_supported"] == [1, 2, 3, 4]
    assert contract["scenario_overview"]["public_summary_present"] is True
    assert contract["scenario_overview"]["keeper_secret_present"] is True
    assert "public_hook" in contract["public_player_sections"]
    assert "opening_scene" in contract["public_player_sections"]
    assert "hidden_clues" in contract["keeper_only_sections"]
    assert "hidden_locations" in contract["keeper_only_sections"]
    assert "npc_private_claims" in contract["keeper_only_sections"]
    assert "resolution_paths" in contract["keeper_only_sections"]
    assert contract["scaffold_entities"]["npc_count"] == 4
    assert contract["scaffold_entities"]["location_count"] == 5
    assert contract["scaffold_entities"]["clue_seed_count"] == 8
    assert contract["scaffold_entities"]["timeline_beat_count"] == 10
    assert contract["scaffold_entities"]["resolution_path_count"] == 3
    assert {item["outcome"] for item in contract["resolution_paths"]} == {
        "resolved",
        "partial",
        "abandoned",
    }
    assert contract["visibility_boundaries"][
        "player_visible_never_contains_keeper_secret"
    ] is True
    assert contract["visibility_boundaries"][
        "hidden_clues_not_player_visible_by_default"
    ] is True
    assert contract["integration_hooks"]["clue_graph_hooks_present"] is True
    assert contract["integration_hooks"]["npc_claim_memory_hooks_present"] is True
    assert contract["integration_hooks"]["keeper_review_gate_present"] is True
    assert contract["integration_hooks"][
        "ai_draft_not_canonical_boundary_present"
    ] is True
    assert contract["provider_budget"] == 0
    assert all(value is False for value in contract["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "scenario_title=雾港钟声" in markdown
    assert "content_policy=original_placeholder_content_only" in markdown


def test_scenario_scaffold_read_only_route_is_public_safe(client: TestClient) -> None:
    response = client.get("/app/scenario-scaffold")

    assert response.status_code == 200
    html = response.text
    smoke = build_scenario_scaffold_read_only_ui_smoke_summary(html)
    markdown = render_scenario_scaffold_read_only_ui_markdown(smoke)

    assert "原创场景 scaffold：雾港钟声" in html
    assert "原创占位内容，不包含官方模组文本" in html
    assert "这是 scaffold，不是正式 campaign state" in html
    assert "玩家可见" in html
    assert "Keeper Only" in html
    assert "线索种子" in html
    assert "NPC 记忆 hooks" in html
    assert "Review gate notes" in html
    assert "结局路径" in html
    assert "钟声止于退潮" in html
    assert "人已归来，钟声未解" in html
    assert "雾中撤离" in html
    assert "系统不得按轮数自动结案" in html
    assert "COC7th核心规则书v1.2.1.pdf" in html
    assert "COC七版规则空白卡.xlsx" in html
    assert smoke["scenario_scaffold_read_only_ui_present"] is True
    assert smoke["ui_status"] == "read_only_original_scenario_scaffold_visible"
    assert smoke["chinese_first"] is True
    assert smoke["copyright_safety_copy_visible"] is True
    assert smoke["scaffold_not_campaign_state_copy_visible"] is True
    assert smoke["player_visible_section_present"] is True
    assert smoke["keeper_only_section_present"] is True
    assert smoke["clue_seed_section_present"] is True
    assert smoke["npc_memory_hook_section_present"] is True
    assert smoke["review_gate_notes_present"] is True
    assert smoke["form_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["keeper_only_markers_visible"] is True
    assert smoke["player_sections_do_not_include_keeper_secret"] is True
    assert smoke["provider_call_made"] is False
    assert smoke["db_written"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "route=/app/scenario-scaffold" in markdown


def test_scenario_scaffold_milestone_closure_is_safe() -> None:
    closure = build_scenario_scaffold_milestone_closure()
    smoke = build_scenario_scaffold_milestone_closure_smoke_summary()
    markdown = render_scenario_scaffold_milestone_closure_markdown(smoke)

    assert closure["scenario_scaffold_milestone_closure_present"] is True
    assert closure["milestone_status"] == "closed_original_read_only_scenario_scaffold"
    assert closure["original_placeholder_content_only"] is True
    assert closure["copyright_safe"] is True
    assert closure["read_only_ui_present"] is True
    assert closure["visual_qa_completed"] is True
    assert closure["route"] == "/app/scenario-scaffold"
    assert closure["supports_investigator_count"] == [1, 2, 3, 4]
    assert closure["player_keeper_visibility_boundary_verified"] is True
    assert closure["keeper_secret_not_in_player_section"] is True
    assert closure["clue_graph_hooks_present"] is True
    assert closure["npc_claim_memory_hooks_present"] is True
    assert closure["keeper_review_gate_present"] is True
    assert closure["scaffold_not_campaign_state"] is True
    assert closure["forms_count"] == 0
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["canonical_state_mutated"] is False
    assert "copyrighted_module_import" in closure["not_ready_for"]
    assert "m5_executor_implementation" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_original_read_only_scenario_scaffold" in markdown
