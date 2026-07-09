from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_thunder_e2e_local_qa_plan,
    build_thunder_e2e_local_qa_plan_smoke_summary,
    render_thunder_e2e_local_qa_plan_markdown,
)


def test_thunder_e2e_local_qa_plan_is_scoped_and_safe() -> None:
    plan = build_thunder_e2e_local_qa_plan()
    smoke = build_thunder_e2e_local_qa_plan_smoke_summary()
    markdown = render_thunder_e2e_local_qa_plan_markdown(smoke)

    assert plan["thunder_e2e_local_qa_plan_present"] is True
    assert plan["plan_id"] == "thunder_e2e_local_qa_plan_v1"
    assert plan["plan_status"] == "ready_for_full_access_project_local_e2e"
    assert plan["auto_proceed_charter_active"] is True
    assert plan["computer_use_allowed"] is True
    assert plan["exe_launch_allowed"] is True
    assert plan["local_app_server_allowed"] is True
    assert plan["local_provider_allowed_when_phase_scoped"] is True
    assert plan["provider_call_budget_for_this_plan"] == 1
    assert plan["provider_scope"] == "single_supervised_local_provider_turn"
    assert plan["local_provider_only"] is True
    assert plan["already_installed_model_only"] is True
    assert plan["raw_provider_body_persisted"] is False
    assert plan["keeper_review_required"] is True
    assert plan["table_loop_allowed"] is False
    assert plan["m5_executor_allowed"] is False
    assert plan["background_provider_loop_allowed"] is False
    assert "provider_readiness" in plan["qa_routes"]
    assert "provider_authorization_status" in plan["qa_routes"]
    assert "desktop_1280x720" in plan["viewport_matrix"]
    assert "narrow_390x844" in plan["viewport_matrix"]
    assert "authorization_consumed_reset" in plan["checks"]
    assert "provider_preflight" in plan["checks"]
    assert "single_provider_turn" in plan["checks"]
    assert "provider_call_budget_exceeded" in plan["hard_stop_conditions"]
    assert "m5_executor_required" in plan["hard_stop_conditions"]
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_budget_for_this_plan=1" in markdown
    assert "authorization_consumed_reset" in markdown
