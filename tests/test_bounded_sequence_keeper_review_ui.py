from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_bounded_sequence_keeper_review_fixture,
    build_bounded_sequence_keeper_review_ui_milestone_closure,
    build_bounded_sequence_keeper_review_ui_milestone_closure_smoke_summary,
    build_bounded_sequence_keeper_review_ui_plan,
    build_bounded_sequence_keeper_review_ui_plan_smoke_summary,
    build_bounded_sequence_keeper_review_ui_smoke_summary,
    render_bounded_sequence_keeper_review_ui_milestone_closure_markdown,
    render_bounded_sequence_keeper_review_ui_plan_markdown,
    render_bounded_sequence_keeper_review_ui_smoke_markdown,
)


def test_bounded_sequence_keeper_review_ui_plan_is_read_only_and_locked() -> None:
    plan = build_bounded_sequence_keeper_review_ui_plan()
    smoke = build_bounded_sequence_keeper_review_ui_plan_smoke_summary()
    markdown = render_bounded_sequence_keeper_review_ui_plan_markdown(smoke)

    assert plan["bounded_sequence_keeper_review_ui_plan_present"] is True
    assert plan["plan_id"] == "bounded_sequence_keeper_review_ui_plan_v1"
    assert plan["plan_status"] == "ready_for_read_only_keeper_sequence_review"
    assert plan["scenario_title"] == "雾港钟声"
    assert plan["route"] == "/app/bounded-sequence-review"
    assert plan["source_milestone"] == (
        "closed_after_three_explicit_supervised_local_provider_calls"
    )
    assert plan["sequence_call_count"] == 3
    assert plan["review_sections"] == [
        "sequence_summary",
        "call_1_opening_atmosphere",
        "call_2_investigator_response",
        "call_3_keeper_revision",
        "sanitized_context_handoff",
        "continuity_evaluation",
        "constraint_warnings",
        "keeper_review_boundary",
        "provider_budget_reset",
        "safety_summary",
    ]
    assert plan["display_policy"] == {
        "raw_provider_body_visible": False,
        "raw_provider_body_read_from_disk": False,
        "sanitized_summary_visible": True,
        "sanitized_excerpt_visible": True,
        "warning_metadata_visible": True,
        "output_auto_approved": False,
        "keeper_review_required": True,
    }
    assert plan["interaction_policy"] == {
        "read_only": True,
        "forms_allowed": False,
        "approve_button_allowed": False,
        "reject_button_allowed": False,
        "provider_button_allowed": False,
        "state_writing_action_allowed": False,
        "details_expand_collapse_allowed": True,
    }
    assert plan["provider_budget"] == 0
    assert plan["provider_call_allowed_now"] is False
    assert plan["provider_startup_allowed_now"] is False
    assert plan["production_db_write_allowed"] is False
    assert plan["canonical_mutation_allowed"] is False
    assert plan["review_enqueue_allowed"] is False
    assert plan["table_loop_allowed"] is False
    assert plan["m5_executor_allowed"] is False
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "plan_status=ready_for_read_only_keeper_sequence_review" in markdown
    assert "raw_provider_body_read_from_disk=false" in markdown
    assert "forms_allowed=false" in markdown


def test_bounded_sequence_fixture_is_deterministic_original_sanitized_copy() -> None:
    first = build_bounded_sequence_keeper_review_fixture()
    second = build_bounded_sequence_keeper_review_fixture()
    serialized = json.dumps(first, ensure_ascii=False)

    assert first == second
    assert first["scenario_title"] == "雾港钟声"
    assert len(first["calls"]) == 3
    assert [call["purpose"] for call in first["calls"]] == [
        "opening_atmosphere_draft",
        "investigator_facing_response_draft",
        "keeper_revision_and_continuity_draft",
    ]
    assert first["evaluation"]["minimal_continuity_supported"] is True
    assert first["budget"] == {
        "initial": 3,
        "used": 3,
        "remaining": 0,
        "provider_call_allowed_now": False,
        "new_phase_scoped_authorization_required": True,
    }
    assert "raw_provider_envelope" not in serialized
    assert "raw_model_output" not in serialized
    assert "raw_provider_body" not in serialized
    assert "session_json" not in serialized
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized


def test_bounded_sequence_keeper_review_route_is_public_safe_and_read_only(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    smoke = build_bounded_sequence_keeper_review_ui_smoke_summary(html)
    markdown = render_bounded_sequence_keeper_review_ui_smoke_markdown(smoke)

    required_copy = (
        "三回合监督式 AI 草稿审查",
        "只读审查，不是正式 campaign state",
        "需要 Keeper 明确审查",
        "未自动批准",
        "raw provider body 未保存",
        "当前 provider budget：0",
        "当前不允许新的 provider call",
        "共 3 次独立本地调用",
        "无自动重试",
        "无自动循环",
        "无第四次调用",
        "上下文仅通过 sanitized summary 交接",
        "回合 1：开场氛围草稿",
        "purpose=",
        "opening_atmosphere_draft",
        "回合 2：调查员可见回应草稿",
        "investigator_facing_response_draft",
        "固定 Investigator action context",
        "模型正文未主动复述 draft/non-canonical 边界",
        "系统仍要求 Keeper 审查",
        "回合 3：Keeper 连续性修订草稿",
        "keeper_revision_and_continuity_draft",
        "continuity point present",
        "Keeper ambiguity present",
        "revision draft present",
        "minimal_continuity_supported=true",
        "scenario_identity_preserved=true",
        "roles_distinguishable=true",
        "investigator_action_auto_decided=false",
        "copyrighted_content_detected=false",
        "warnings_retained_honestly=true",
        "output_auto_approved=false",
        "keeper_review_required=true",
        "initial budget=3",
        "calls used=3",
        "remaining=0",
        "provider_call_allowed_now=false",
        "new phase-scoped authorization required for future calls",
    )
    for text in required_copy:
        assert text in html

    assert 'href="/app/bounded-sequence-review"' in html
    assert smoke["bounded_sequence_keeper_review_ui_present"] is True
    assert smoke["ui_status"] == "closed_read_only_bounded_sequence_keeper_review_ui"
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["chinese_first"] is True
    assert smoke["scenario_title_visible"] is True
    assert smoke["sequence_call_count_visible"] == 3
    assert smoke["call_1_card_present"] is True
    assert smoke["call_2_card_present"] is True
    assert smoke["call_3_card_present"] is True
    assert smoke["sanitized_context_handoff_visible"] is True
    assert smoke["raw_context_handoff_absent"] is True
    assert smoke["call_2_constraint_warning_visible"] is True
    assert smoke["system_keeper_review_enforcement_visible"] is True
    assert smoke["minimal_continuity_supported_visible"] is True
    assert smoke["output_auto_approved_false_visible"] is True
    assert smoke["keeper_review_required_visible"] is True
    assert smoke["raw_provider_body_not_persisted_visible"] is True
    assert smoke["no_retry_visible"] is True
    assert smoke["no_loop_visible"] is True
    assert smoke["no_fourth_call_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["provider_call_locked_visible"] is True
    assert smoke["form_count"] == 0
    assert smoke["approve_button_count"] == 0
    assert smoke["reject_button_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["raw_provider_body_visible"] is False
    assert smoke["provider_call_made"] is False
    assert smoke["provider_startup_performed"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["db_written"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["command_executed"] is False
    assert smoke["recovery_executed"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["exe_rebuilt"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "route=/app/bounded-sequence-review" in markdown
    assert "form_count=0" in markdown
    assert "provider_call_made=false" in markdown


def test_bounded_sequence_keeper_review_ui_closure_remains_non_authoritative() -> None:
    closure = build_bounded_sequence_keeper_review_ui_milestone_closure()
    smoke = build_bounded_sequence_keeper_review_ui_milestone_closure_smoke_summary()
    markdown = render_bounded_sequence_keeper_review_ui_milestone_closure_markdown(
        smoke
    )

    assert closure["bounded_sequence_keeper_review_ui_milestone_closure_present"] is True
    assert closure["milestone_id"] == (
        "bounded_sequence_keeper_review_ui_milestone_closure_v1"
    )
    assert closure["milestone_status"] == (
        "closed_read_only_bounded_sequence_keeper_review_ui"
    )
    assert closure["scenario_title"] == "雾港钟声"
    assert closure["route"] == "/app/bounded-sequence-review"
    assert closure["visual_qa_completed"] is True
    assert closure["three_calls_visible"] is True
    assert closure["call_2_warning_visible"] is True
    assert closure["sanitized_context_handoff_verified"] is True
    assert closure["raw_context_handoff_absent"] is True
    assert closure["raw_provider_body_visible"] is False
    assert closure["raw_provider_body_persisted"] is False
    assert closure["minimal_continuity_supported_visible"] is True
    assert closure["output_auto_approved"] is False
    assert closure["keeper_review_required"] is True
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["no_retry_verified"] is True
    assert closure["no_loop_verified"] is True
    assert closure["no_fourth_call_verified"] is True
    assert closure["forms_count"] == 0
    assert closure["console_warnings_errors"] == 0
    assert "manual_keeper_review_of_sanitized_sequence" in closure["ready_for"]
    assert "production_campaign_state" in closure["not_ready_for"]
    assert "distribution_release" in closure["not_ready_for"]
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_read_only_bounded_sequence_keeper_review_ui" in markdown
    assert "provider_budget=0" in markdown

